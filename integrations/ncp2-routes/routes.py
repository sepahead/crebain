"""Run or replay the opt-in local NCP 2 routed simulation. No command comes from the plan."""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from route_plan import (  # noqa: E402
    BODY,
    HERE,
    LAG_US,
    REDUCER,
    SOURCE,
    Plan,
    encode,
    equal,
    load,
    ncp,
    require,
    sdk,
    topo,
)
from exchange import Node, Reducer, feedback  # noqa: E402


def sessions(plan):
    for i, k in enumerate(plan.kernels):
        yield f"source-{i}", k, SOURCE, ncp.IMPLEMENTATION
    for i, w in enumerate(plan.worlds):
        yield f"reducer-{i}", w, REDUCER, ncp.IMPLEMENTATION
        yield f"world-{i}", w, BODY, f"ncp-rust/{sdk.RUST_VERSION}"


def manifest(plan, run):
    return {
        "version": 1,
        "run": run,
        "plan": plan.identity,
        "ncp_commit": sdk.native_pin(),
        "sessions": {key: [owner, contract.identity, impl] for key, owner, contract, impl in sessions(plan)},
    }


def serial_step(plan, run, tick, kernels, worlds):
    """Reconstruct the complete application sequence independently of the worker scheduler."""
    results = []
    values = {}
    for k, node in kernels.items():
        stamp = topo.Stamp(run, tick, plan.dt, k, LAG_US)
        receipt = node.advance(stamp, ())
        require(isinstance(receipt, topo.Receipt), f"invalid source {k} at tick {tick}: {node.note}")
        results.append(topo.Outcome(stamp, receipt))
        for port, count in receipt.counts:
            values[k, port] = stamp, receipt.identity, count
    for w, node in worlds.items():
        inputs = tuple(topo.Contribution(r, *values[r.kernel, r.port]) for r in plan.routes if r.world == w)
        stamp = topo.Stamp(run, tick, plan.dt, w)
        receipt = node.advance(stamp, inputs)
        require(isinstance(receipt, topo.Receipt), f"invalid world {w} at tick {tick}: {node.note}")
        results.append(topo.Outcome(stamp, receipt))
    return topo.Report(tuple(results))


def simulate(plan, run, clients, journal, *, replay):
    kernels = {k: Node(plan, k, clients[k, SOURCE.identity]) for k in plan.kernels}
    worlds = {w: Node(plan, w, clients[w, BODY.identity], clients[w, REDUCER.identity]) for w in plan.worlds}
    nodes = {**kernels, **worlds}
    versions = {node.version for node in kernels.values()}
    require(len(versions) == 1, "mixed NEST versions")
    with ExitStack() as stack:
        if not replay:
            graph = stack.enter_context(
                topo.Topology(
                    run,
                    plan.dt,
                    plan.routes,
                    [topo.Owner(k, node.advance, lag_us=LAG_US) for k, node in kernels.items()],
                    [topo.Owner(w, node.advance) for w, node in worlds.items()],
                    workers=plan.workers,
                )
            )
        for tick in range(1, plan.steps + 1):
            previous = {w: node.current for w, node in worlds.items()}
            for k, node in kernels.items():
                node.feedback = feedback(plan, k, previous)
            report = serial_step(plan, run, tick, kernels, worlds) if replay else graph.step(tick)
            require(
                list(nodes) == [o.stamp.owner for o in report.outcomes], "missing or unordered owner results"
            )
            rows = []
            for outcome in report.outcomes:
                owner, result = outcome.stamp.owner, outcome.result
                status = "ok" if isinstance(result, topo.Receipt) else result.name if result else "skipped"
                rows.append(
                    {"owner": owner, "status": status, "evidence": nodes[owner].note if result else None}
                )
            line = encode({"tick": tick, "owners": rows}) + "\n"
            if replay:
                require(journal.readline(len(line) + 1) == line, f"journal mismatch at tick {tick}")
            else:
                journal.write(line)
                journal.flush()
            require(report.complete, f"incomplete tick {tick}; no further steps, see ticks.jsonl")
            for node in worlds.values():
                node.current = node.pending
        if replay:
            require(not journal.read(1), "extra tick evidence")
    for node in nodes.values():
        node.finish()
    return {
        "run": run,
        "nest": versions.pop(),
        "ticks": plan.steps,
        "completed_us": plan.steps * plan.dt - LAG_US,
        "unread_us": LAG_US,
        "routed_counts": len(plan.routes) * plan.steps,
        "worlds": {w: node.current.body["observation"] for w, node in worlds.items()},
    }


class Replay:
    """One verified, complete, no-retry client transcript for this local profile."""

    def __init__(self, path, run, contract, impl):
        require(path.stat().st_size <= 16 * 1024**2, "oversized transcript")
        report = ncp.verify_transcript(path)
        require(
            report.ok and report.closed and report.chain_ok and len(report.sessions) == 1,
            "incomplete transcript",
        )
        require(
            report.header and report.header["implementation"] == ncp.IMPLEMENTATION, "unexpected recorder SDK"
        )
        (session,) = report.sessions.values()
        require(session.role == "client" and session.complete and not session.repeats, "wrong client history")
        self.session = session.session
        self.records = iter(ncp.transcript.read(path).records)
        request, response = self.exchange("open")
        require(
            request["run"] == run
            and request["contract"] == response.body["contract"] == contract.identity
            and response.body["implementation"] == impl,
            "wrong run, contract or SDK",
        )

    def exchange(self, op):
        sent, received = next(self.records), next(self.records)
        require(
            (sent.kind, received.kind) == (ncp.transcript.SENT, ncp.transcript.RECEIVED), "record direction"
        )
        req, rep = (ncp.decode(row.frame, ncp.DEFAULT_BOUND) for row in (sent, received))
        require(
            req.message["op"] == op
            and rep.message["outcome"] == "ok"
            and rep.message["request"] == req.identity
            and not req.arrays
            and not rep.arrays,
            f"unexpected exchange: {op}",
        )
        return req.message["body"], ncp.Result(rep.message["body"], rep.identity, [], req.identity)

    def call(self, op, body):
        request, result = self.exchange(op)
        equal(request, body, f"wrong {op} input or provenance")
        return result

    def close(self):
        self.exchange("close")
        require(next(self.records, None) is None, "extra exchanges")


def verify(out):
    plan = Plan(load(out / "plan.json"))
    header = load(out / "manifest.json")
    run = header["run"]
    require(ncp.messages.is_session(run), "invalid run identity")
    equal(header, manifest(plan, run), "wrong manifest")
    clients = {
        (owner, contract.identity): Replay(out / f"{key}.ncpt", run, contract, impl)
        for key, owner, contract, impl in sessions(plan)
    }
    require(len({c.session for c in clients.values()}) == len(clients), "duplicate session")
    with (out / "ticks.jsonl").open(encoding="utf-8") as journal:
        summary = simulate(plan, run, clients, journal, replay=True)
    for client in clients.values():
        client.close()
    equal(load(out / "closed.json"), {"run": run, "sessions": len(clients)}, "missing cleanup evidence")
    return summary


def run(plan, out, body, interpreter):
    require(
        interpreter.is_absolute() and interpreter.is_file(), "select a trusted absolute PyNEST interpreter path"
    )
    run_id = str(uuid.uuid4())
    out.mkdir()
    (out / "plan.json").write_text(encode(plan.data))
    (out / "manifest.json").write_text(encode(manifest(plan, run_id)))
    clients, children, services = {}, [], []
    with ExitStack() as stack:
        pool = stack.enter_context(ThreadPoolExecutor(max_workers=len(plan.worlds)))
        for key, owner, contract, impl in sessions(plan):
            tap = stack.enter_context(ncp.Tap(out / f"{key}.ncpt", recorder="crebain-routes-v1"))
            if contract is REDUCER:
                local, service = ncp.channel_pair(capacity=1)
                services.append(
                    pool.submit(ncp.serve_channel, ncp.Owner(REDUCER, Reducer(plan, owner)), service)
                )
                channel = ncp.TappedChannel(local, tap)
            else:
                cmd = (
                    [str(body)] if contract is BODY else [str(interpreter), "-I", "-B", str(HERE / "spikes.py")]
                )
                home = stack.enter_context(tempfile.TemporaryDirectory())
                env = {
                    "HOME": home,
                    "PATH": os.defpath,
                    "LANG": "C",
                    "OMP_NUM_THREADS": "1",
                    "OPENBLAS_NUM_THREADS": "1",
                    "PYNEST_QUIET": "1",
                    "CREBAIN_NCP_PYTHON": os.environ["CREBAIN_NCP_PYTHON"],
                }
                channel = ncp.spawn(cmd, env=env, tap=tap)
                children.append(channel)
            stack.callback(channel.close)
            client = ncp.Client(channel, contract, run=run_id, retries=0, timeout=30)
            opened = client.open()
            require(opened["implementation"] == impl, "wrong session implementation")
            clients[owner, contract.identity] = stack.enter_context(client)
        with (out / "ticks.jsonl").open("x", encoding="utf-8") as journal:
            live = simulate(plan, run_id, clients, journal, replay=False)
    require(all(child.returncode == 0 for child in children), "child cleanup failed")
    require(all(f.result() == "closed" for f in services), "reducer cleanup failed")
    (out / "closed.json").write_text(encode({"run": run_id, "sessions": len(clients)}))
    equal(verify(out), live, "replay differs from live run")
    return live


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="op", required=True)
    start = commands.add_parser("run")
    start.add_argument("plan", type=Path)
    start.add_argument("out", type=Path)
    commands.add_parser("verify").add_argument("out", type=Path)
    args = parser.parse_args()
    if args.op == "verify":
        return verify(args.out)
    plan = Plan(load(args.plan))
    from check import build  # native checker from ncp2-nest-controller

    os.environ["CARGO_NET_OFFLINE"] = "true"
    return run(plan, args.out, build() / "crebain-ncp-simulation", Path(os.environ["CREBAIN_NEST_PYTHON"]))


if __name__ == "__main__":
    print(encode(main()))
