"""One kernel per private stdio process. Only this process's main thread calls PyNEST."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from route_plan import LAG_US, SOURCE, fields, integer, ncp, populations, require, sdk  # noqa: E402


def microseconds(value):
    require(type(value) in (int, float) and math.isfinite(value), "bad NEST time")
    us = round(value * 1000)
    require(abs(us - value * 1000) < 1e-6 and us % 100 == 0, "off-grid NEST time")
    return us


class Spikes:
    def __init__(self):
        self.kernel = None
        self.tick = 0
        self.finished = False

    def validate(self, request):
        body = request.body
        try:
            require(not self.finished and not request.arrays, "finished or unexpected arrays")
            if request.op == "prepare":
                require(self.kernel is None, "already prepared")
                fields(body, "kernel steps tick_us plan")
                populations(body["kernel"])
                integer(body["steps"], 1, 64)
                require(integer(body["tick_us"], 2000, 20000) % 1000 == 0, "non-integral ms")
                require(ncp.messages.is_identity(body["plan"]), "plan identity")
            elif request.op == "step":
                require(self.kernel is not None and self.tick < self.steps, "not prepared or at horizon")
                fields(body, "tick feedback")
                integer(body["tick"], self.tick + 1, self.tick + 1)
                if self.kernel["feedback"] is None:
                    require(body["feedback"] is None, "unexpected feedback")
                else:
                    fields(body["feedback"], "response add_pa")
                    require(ncp.messages.is_identity(body["feedback"]["response"]), "feedback response")
                    integer(body["feedback"]["add_pa"], -100, 100)
            else:
                fields(body, "steps")
                require(self.kernel is not None and self.tick == self.steps, "incomplete run")
                integer(body["steps"], self.steps, self.steps)
        except (ValueError, KeyError, TypeError) as error:
            raise ncp.Declined("invalid source input or clock") from error

    def execute(self, request):
        if request.op == "prepare":
            return self.prepare(request.body)
        if request.op == "finish":
            self.finished = True
            return {"steps": self.tick, "unread_us": LAG_US}
        return self.advance(request.body)

    def prepare(self, body):
        import nest  # after serve_stdio redirects native diagnostics

        require(nest.__version__ in sdk.NEST_VERSIONS, "unsupported PyNEST")
        self.kernel, self.dt, self.steps = body["kernel"], body["tick_us"], body["steps"]
        nest.verbosity = nest.VerbosityLevel.WARNING
        nest.ResetKernel()
        nest.SetKernelStatus({"resolution": 0.1, "local_num_threads": 1, "rng_seed": 1})
        self.nest = nest
        self.groups = []
        self.pending = []
        self.recorder = nest.Create("spike_recorder")
        for currents in populations(self.kernel).values():
            nodes = nest.Create("iaf_psc_alpha", len(currents))
            nest.Connect(nodes, self.recorder)
            self.groups.append((nodes, currents))
        ids = [nodes.tolist() for nodes, _ in self.groups]
        self.members = {gid for group in ids for gid in group}
        require(microseconds(nest.GetKernelStatus("biological_time")) == 0, "nonzero start")
        require(
            microseconds(nest.GetKernelStatus("resolution")) == 100
            and nest.GetKernelStatus("local_num_threads") == 1,
            "wrong NEST resolution or thread count",
        )
        links = nest.GetConnections().get(["source", "target", "delay"])
        columns = [
            v if isinstance(v, (list, tuple)) else [v]
            for v in (links["source"], links["target"], links["delay"])
        ]
        (recorder,) = self.recorder.tolist()
        require(
            sorted(zip(*columns, strict=True)) == [(gid, recorder, 1.0) for gid in sorted(self.members)],
            "unexpected NEST recorder connections",
        )
        return {"kernel": self.kernel["id"], "nest": nest.__version__, "ids": ids}

    def advance(self, body):
        offset = body["feedback"]["add_pa"] if body["feedback"] else 0
        for nodes, currents in self.groups:
            values = [float(pa + offset) for pa in currents]
            nodes.set(I_e=values)
            installed = nodes.get("I_e")
            actual = list(installed) if isinstance(installed, (list, tuple)) else [installed]
            require(actual == values, "per-neuron current mismatch")
        self.nest.Simulate(self.dt / 1000)
        self.tick += 1
        now = microseconds(self.nest.GetKernelStatus("biological_time"))
        require(
            now == self.tick * self.dt and microseconds(self.nest.GetKernelStatus("min_delay")) == LAG_US,
            "wrong kernel clock or delay",
        )
        end = now - LAG_US
        start = max(0, end - self.dt)
        size = integer(self.recorder.get("n_events"), 0, len(self.members) * (self.dt // 100 + 11))
        events = self.recorder.get("events")
        times, senders = events["times"].tolist(), events["senders"].tolist()
        require(len(times) == len(senders) == size, "recorder shape")
        combined = self.pending + [(microseconds(t), gid) for t, gid in zip(times, senders, strict=True)]
        require(
            all(start < t <= now and type(gid) is int and gid in self.members for t, gid in combined),
            "wrong sender or event window",
        )
        require(len(set(combined)) == len(combined), "duplicate event")
        self.recorder.set(n_events=0)
        require(self.recorder.get("n_events") == 0, "recorder did not clear")
        self.pending = [(t, gid) for t, gid in combined if t > end]
        return {
            "kernel": self.kernel["id"],
            "tick": self.tick,
            "executed_us": now,
            "start_us": start,
            "end_us": end,
            "events": [[t, gid] for t, gid in sorted(combined) if t <= end],
        }


if __name__ == "__main__":
    ncp.serve_stdio(ncp.Owner(SOURCE, Spikes()))
