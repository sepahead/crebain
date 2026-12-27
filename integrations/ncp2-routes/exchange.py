"""Shared application checks for live calls and offline transcript replay."""

import math
from collections import Counter

from route_plan import LAG_US, array, equal, fields, integer, ncp, require, sdk, topo


def members(pops, body, kernel):
    fields(body, "kernel nest ids")
    require(body["kernel"] == kernel and body["nest"] in sdk.NEST_VERSIONS, "wrong source or NEST runtime")
    result = {}
    for key, gids in zip(pops, body["ids"], strict=True):
        size = len(pops[key])
        array(gids, size, size)
        require(gids == sorted(gids), "neuron indices out of order")
        for i, gid in enumerate(gids):
            integer(gid, 1, 2**32 - 1)
            require(gid not in result, "repeated neuron identity")
            result[gid] = topo.Port(*key, i)
    return result


def counts(stamp, body, roster, ports):
    events = body["events"]
    equal(
        body,
        {
            "kernel": stamp.owner,
            "tick": stamp.tick,
            "executed_us": stamp.tick * stamp.tick_us,
            "start_us": stamp.start_us,
            "end_us": stamp.end_us,
            "events": events,
        },
        "wrong source or time window",
    )
    totals = Counter()
    last = (0, 0)
    for event in array(events, 0, len(roster) * (stamp.tick_us // 100)):
        t, gid = array(event, 2, 2)
        integer(t, stamp.start_us + 1, stamp.end_us)
        require(t % 100 == 0 and type(gid) is int and gid in roster and (t, gid) > last, "bad source event")
        last = t, gid
        cell = roster[gid]
        totals[cell] += 1
        totals[topo.Port(cell.network, cell.population)] += 1
    return tuple((p, totals[p]) for p in ports)


def feedback(plan, kernel, previous):
    link = plan.kernels[kernel]["feedback"]
    if link is None:
        return None
    w = link["world"]
    slot = plan.parts[w][link["part"]]
    velocity = previous[w].body["observation"]["velocity_mps"][slot]
    return {"response": previous[w].identity, "add_pa": max(-100, min(100, round(-20 * velocity)))}


def mix(plan, w, body):
    fields(body, "plan world tick previous state rows")
    require(body["plan"] == plan.identity and body["world"] == w, "wrong reducer plan or world")
    integer(body["tick"], 1, plan.steps)
    require(all(ncp.messages.is_identity(body[k]) for k in ("previous", "state")), "wrong state link")
    sums = [0] * (3 * len(plan.worlds[w]["drones"]))
    for edge, row in zip(plan.inputs[w], body["rows"], strict=True):
        source, count = array(row, 2, 2)
        require(ncp.messages.is_identity(source), "missing source receipt")
        integer(count, 0, 64 * (plan.dt // 100))
        i = plan.parts[w][edge.part]
        sums[i] = max(-5000, min(5000, sums[i] + count * plan.weights[edge]))
    return {
        "world": w,
        "tick": body["tick"],
        "state": body["state"],
        "acceleration_mps2": [s / 1000 for s in sums],
    }


class Reducer:
    def __init__(self, plan, w):
        self.plan, self.w = plan, w

    def validate(self, request):
        try:
            require(not request.arrays, "unexpected arrays")
            mix(self.plan, self.w, request.body)
        except (ValueError, TypeError, KeyError) as error:
            raise ncp.Declined("invalid reducer inputs") from error

    def execute(self, request):
        return mix(self.plan, self.w, request.body)


def vector(values, n):
    require(all(type(x) in (int, float) and math.isfinite(x) for x in array(values, n, n)), "nonfinite vector")


def frame(response, ids, tick, request=None):
    data = response.body["frame"]
    obs = response.body["observation"]
    n = len(ids)
    integer(data["tick_index"], tick, tick)
    require(
        data["drone_ids"] == ids
        and data["outcome"] == "succeeded"
        and data["authority"] == "simulator-only"
        and data["terminal"] is False
        and ncp.messages.is_identity(data["state_digest"]),
        "wrong simulation frame",
    )
    require(ncp.messages.is_identity(data["receipt_digest"]), "missing body receipt digest")
    equal(data["fault_codes"], ["none"] * n, "unexpected fault in simulation-only profile")
    for key in ("sensor_input_admitted", "fused_estimate_available"):
        equal(data[key], [True] * n, "missing observation")
    for key in ("fused_position_m", "fused_velocity_mps"):
        vector(data[key], 3 * n)
    equal(
        obs,
        {
            "tick_index": tick,
            "drone_ids": ids,
            "state_digest": data["state_digest"],
            "estimate_available": [True] * n,
            "position_m": data["fused_position_m"],
            "velocity_mps": data["fused_velocity_mps"],
        },
        "observation differs from frame",
    )
    if request is not None:
        require(data["prior_state_digest"] == request["source_state_digest"], "wrong prior state")
        equal(
            data["actuator_intent_acceleration_mps2"],
            request["actuator_intent_acceleration_mps2"],
            "intent mismatch",
        )
        vector(data["actuator_output_acceleration_mps2"], 3 * n)
        require(
            all(type(v) is bool for v in array(data["actuator_saturated"], n, n)), "invalid saturation evidence"
        )
    return data


class Node:
    """One effectful NCP session. Any reducer is separate and has no simulator state."""

    def __init__(self, plan, name, client, reducer=None):
        self.plan, self.name, self.client, self.reducer = plan, name, client, reducer
        self.note = {}
        if reducer is None:
            result = client.call("prepare", plan.source_request(name))
            self.roster = members(plan.pops[name], result.body, name)
            self.version = result.body["nest"]
        else:
            request = plan.world_request(name)
            self.ids = request["drone_ids"]
            self.current = client.call("prepare", request)
            frame(self.current, self.ids, 0)

    def advance(self, stamp, inputs):
        self.note = {"stage": "inputs"}
        try:
            if self.reducer is None:
                request = {"tick": stamp.tick, "feedback": self.feedback}
            else:
                request = self.proposal(stamp, inputs)
            self.note["stage"] = "step"
            result = self.client.call("step", request)
            self.note.update(stage="result", request=result.request, response=result.identity)
            if self.reducer is None:
                values = counts(stamp, result.body, self.roster, self.plan.ports[self.name])
                self.note.update(window=[stamp.start_us, stamp.end_us], counts=[n for _, n in values])
                return topo.Receipt(stamp, result.identity, values)
            data = frame(result, self.ids, stamp.tick, request)
            self.note.update(
                receipt=data["receipt_digest"],
                intent=data["actuator_intent_acceleration_mps2"],
                applied=data["actuator_output_acceleration_mps2"],
                saturated=data["actuator_saturated"],
                observation=result.body["observation"],
            )
            self.pending = result  # publish only after the entire wave and ordered record succeed
            return topo.Receipt(stamp, result.identity)
        except Exception as error:
            self.note["error"] = type(error).__name__
            if isinstance(error, ncp.Ended):
                self.note.update(code=error.code, request=error.request, executed=error.executed.value)
            if self.note["stage"] == "inputs":
                return topo.Failure.NOT_STARTED  # no body step issued, even if the pure reduction failed
            if self.note["stage"] == "result":
                return topo.Failure.STARTED_WITHOUT_OUTPUT
            if isinstance(error, ncp.Ended):
                return topo.Failure.from_execution(error.executed)
            if isinstance(error, ncp.Declined):
                return topo.Failure.NOT_STARTED
            return topo.Failure.UNKNOWN

    def proposal(self, stamp, inputs):
        previous = self.current.body["observation"]
        require(stamp.tick == previous["tick_index"] + 1, "stale observation")
        rows = []
        for item, edge in zip(inputs, self.plan.inputs[self.name], strict=True):
            require(
                item.route == edge
                and item.source == topo.Stamp(stamp.run, stamp.tick, self.plan.dt, edge.kernel, LAG_US),
                "stale contribution",
            )
            rows.append([item.identity, item.count])
        query = {
            "plan": self.plan.identity,
            "world": self.name,
            "tick": stamp.tick,
            "previous": self.current.identity,
            "state": previous["state_digest"],
            "rows": rows,
        }
        proposal = self.reducer.call("mix", query)
        self.note["proposal"] = proposal.identity
        equal(proposal.body, mix(self.plan, self.name, query), "wrong reduction")
        return {
            "tick_index": stamp.tick,
            "source_state_digest": previous["state_digest"],
            "actuator_intent_acceleration_mps2": proposal.body["acceleration_mps2"],
            "proposals": [{"response": proposal.identity, "drone_ids": self.ids}],
        }

    def finish(self):
        n = self.plan.steps
        if self.reducer is None:
            result = self.client.call("finish", {"steps": n})
            equal(result.body, {"steps": n, "unread_us": LAG_US}, "wrong source horizon")
        else:
            result = self.client.call("finish", {"completed_steps": n})
            f = result.body["finish"]
            integer(result.body["completed_steps"], n, n)
            integer(f["tick_index"], n, n)
            integer(f["step_count"], n, n)
            require(
                f["terminal"] is True
                and f["cleaned_up"] is True
                and f["outcome"] == "succeeded"
                and f["drone_ids"] == self.ids
                and f["state_digest"] == self.current.body["frame"]["state_digest"],
                "incomplete world terminal",
            )
