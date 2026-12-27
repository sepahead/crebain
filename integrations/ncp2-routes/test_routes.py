"""Opt-in simulation checks. A real NEST interpreter and the built Rust body are required."""

import json
import os
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import routes  # noqa: E402
from check import build  # noqa: E402
from exchange import counts, members, mix  # noqa: E402
from route_plan import HERE, LAG_US, Plan, load, ncp, topo  # noqa: E402


def example(case):
    return load(HERE / "examples" / f"{case}.json")


def ticks(out):
    return [json.loads(row) for row in (out / "ticks.jsonl").read_text().splitlines()]


def decoded(path):
    return [ncp.decode(record.frame, ncp.DEFAULT_BOUND) for record in ncp.transcript.read(path).records]


class PlanTests(unittest.TestCase):
    def test_shapes_before_start(self):
        plan = example("one-to-one")
        Plan(plan)
        for field, value in [
            ("workers", True),
            ("workers", 5),
            ("steps", 0),
            ("tick_ms", 1),
            ("version", 0),
            ("command", ["not configurable"]),
            ("routes", []),
        ]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                Plan({**plan, field: value})
        for field in ["kernels", "worlds", "routes"]:
            with self.assertRaises(ValueError):
                Plan({**plan, field: plan[field] * 2})
        alias = deepcopy(plan)
        alias["worlds"][0]["parts"][1]["axis"] = "x"
        with self.assertRaisesRegex(ValueError, "aliased part"):
            Plan(alias)
        for index in [True, -1, 2, 0.0]:
            bad = deepcopy(plan)
            bad["routes"][0]["neuron"] = index
            with self.assertRaises(ValueError):
                Plan(bad)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text('{"steps":2,"steps":3}')
            with self.assertRaisesRegex(ValueError, "duplicate"):
                load(path)

    def test_source_identity_order_and_boundary(self):
        plan = Plan(example("one-to-one"))
        data = {"kernel": "ka", "ids": [[7, 9]], "nest": "3.11.0"}
        roster = members(plan.pops["ka"], data, "ka")
        with self.assertRaises(ValueError):
            members(plan.pops["ka"], {**data, "ids": [[7, 7]]}, "ka")
        s = topo.Stamp("test", 2, plan.dt, "ka", LAG_US)
        body = {
            "tick": 2,
            "executed_us": 40000,
            "start_us": 19000,
            "end_us": 39000,
            "kernel": "ka",
            "events": [[19100, 9], [39000, 7]],
        }
        self.assertEqual([n for _, n in counts(s, body, roster, plan.ports["ka"])], [1, 1, 2])
        for row in [[19000, 9], [39100, 9], [19101, 9], [19100, 1], [19100, 9.0], [39000, 7]]:
            with self.assertRaises(ValueError):
                counts(s, {**body, "events": [row, [39000, 7]]}, roster, plan.ports["ka"])

    def test_order_is_not_an_unordered_sum(self):
        data = example("many-to-one")
        plan = Plan(data)
        body = {
            "plan": plan.identity,
            "world": "east",
            "tick": 1,
            "previous": "a" * 64,
            "state": "b" * 64,
            "rows": [["c" * 64, 10] for _ in plan.inputs["east"]],
        }
        forward = mix(plan, "east", body)["acceleration_mps2"]
        other = Plan({**data, "routes": list(reversed(data["routes"]))})
        backward = mix(other, "east", {**body, "plan": other.identity})["acceleration_mps2"]
        self.assertEqual((forward[0], backward[0]), (5.0, -5.0))
        with self.assertRaises(ValueError):
            mix(plan, "east", {**body, "rows": body["rows"][:-1]})


class Simulations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["CARGO_NET_OFFLINE"] = "true"
        cls.body = build() / "crebain-ncp-simulation"
        cls.interpreter = Path(os.environ["CREBAIN_NEST_PYTHON"])

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def play(self, case, **overrides):
        plan = Plan({**example(case), **overrides})
        out = self.root / case
        result = routes.run(plan, out, self.body, self.interpreter)
        self.assertEqual(result, routes.verify(out))
        self.assertEqual(result["ticks"], plan.steps)
        self.assertEqual(result["routed_counts"], len(plan.routes) * plan.steps)
        self.assertEqual(result["completed_us"], plan.dt * plan.steps - LAG_US)
        self.assertEqual(set(result["worlds"]), set(plan.worlds))
        self.assertEqual(len(list(out.glob("*.ncpt"))), len(plan.kernels) + 2 * len(plan.worlds))
        self.check_reference(plan.data, out)
        print(
            case,
            result["nest"],
            result["routed_counts"],
            "counts; final states:",
            [v["state_digest"] for v in result["worlds"].values()],
        )
        return out

    def check_reference(self, data, out):
        # Independent scalar oracle. Rebuild each edge directly from its sender train rather
        # than reusing the scheduler, the count table or the reducer's part-index map.
        sources = {k["id"]: decoded(out / f"source-{i}.ncpt") for i, k in enumerate(data["kernels"])}
        for i, world in enumerate(data["worlds"]):
            mixes = decoded(out / f"reducer-{i}.ncpt")
            body = decoded(out / f"world-{i}.ncpt")
            for tick in range(1, data["steps"] + 1):
                commands = {p["name"]: 0 for p in world["parts"]}
                expected = []
                for edge in data["routes"]:
                    if edge["world"] != world["id"]:
                        continue
                    k = next(k for k in data["kernels"] if k["id"] == edge["kernel"])
                    pop = next(
                        j
                        for j, p in enumerate(k["populations"])
                        if (p["network"], p["name"]) == (edge["network"], edge["population"])
                    )
                    source = sources[k["id"]]
                    gids = source[3].message["body"]["ids"][pop]
                    if edge["neuron"] is not None:
                        gids = [gids[edge["neuron"]]]
                    response = source[3 + 2 * tick]
                    count = sum(gid in gids for _, gid in response.message["body"]["events"])
                    expected.append([response.identity, count])
                    part = edge["part"]
                    commands[part] = min(5000, max(-5000, commands[part] + count * edge["gain"]))
                self.assertEqual(mixes[2 * tick].message["body"]["rows"], expected)
                vector = []
                for drone in world["drones"]:
                    for axis in "xyz":
                        vector.append(
                            sum(
                                commands[p["name"]]
                                for p in world["parts"]
                                if p["drone"] == drone["id"] and p["axis"] == axis
                            )
                            / 1000
                        )
                self.assertEqual(
                    body[2 + 2 * tick].message["body"]["actuator_intent_acceleration_mps2"], vector
                )
                self.assertEqual(
                    body[3 + 2 * tick].message["body"]["frame"]["actuator_intent_acceleration_mps2"], vector
                )

    def test_four_configurations_and_serial_workers(self):
        one = self.play("one-to-one")
        first = ticks(one)[0]["owners"]
        silent, active, population = first[0]["evidence"]["counts"]
        self.assertEqual(silent, 0)
        self.assertGreater(active, 0)
        self.assertEqual(active, population)
        self.assertEqual(first[1]["evidence"]["intent"], [min(active, 5), active * 0.25, 0.0])
        self.play("one-to-many")
        self.play("many-to-one")
        parallel = self.play("many-to-many")
        self.root = self.root / "serial"
        self.root.mkdir()
        serial = self.play("many-to-many", workers=1)

        def visible(path):
            return [
                [
                    (
                        owner["owner"],
                        {
                            k: v
                            for k, v in owner["evidence"].items()
                            if k not in ("request", "response", "proposal")
                        },
                    )
                    for owner in row["owners"]
                ]
                for row in ticks(path)
            ]

        self.assertEqual(visible(parallel), visible(serial))
        for i in range(2):

            def events(path, i=i):
                return [r.message["body"] for r in decoded(path / f"source-{i}.ncpt")[5:-4:2]]

            self.assertEqual(len(events(serial)), 4)
            self.assertEqual(events(parallel), events(serial))

    def test_minimum_window_single_cell_and_no_feedback(self):
        data = example("one-to-one")
        data["kernels"][0]["feedback"] = None
        data["kernels"][0]["populations"][0]["currents_pa"] = [0]
        del data["routes"][1]
        data.update(steps=1, tick_ms=2)
        out = self.play("one-to-one", **data)
        evidence = ticks(out)[0]["owners"][0]["evidence"]
        self.assertEqual(evidence["window"], [0, 1000])
        self.assertEqual(evidence["counts"], [0, 0])

    def test_bad_reducer_response_is_not_a_world_application(self):
        out = self.root / "proposal"
        original = ncp.Client.call

        def malformed(client, op, body):
            reply = original(client, op, body)
            if op == "mix":
                reply.body["state"] = "stale"
            return reply

        with (
            patch.object(ncp.Client, "call", malformed),
            self.assertRaisesRegex(ValueError, "incomplete tick 1"),
        ):
            routes.run(Plan(example("one-to-one")), out, self.body, self.interpreter)
        world = ticks(out)[0]["owners"][-1]
        self.assertEqual(world["status"], "NOT_STARTED")
        self.assertIn("proposal", world["evidence"])
        self.assertNotIn("applied", world["evidence"])
        self.assertEqual([r.message["op"] for r in decoded(out / "world-0.ncpt")[::2]], ["open", "prepare"])

    def test_same_total_wrong_neuron_is_not_the_same_action(self):
        out = self.play("one-to-one", steps=2)
        original = routes.Replay.call
        ids = decoded(out / "source-0.ncpt")[3].message["body"]["ids"][0]
        changed = []

        def swapped(client, op, body):
            reply = original(client, op, body)
            if op == "step" and "events" in reply.body:
                # Simulate a wrong decoded sender-to-channel association after frame verification.
                for event in reply.body["events"]:
                    changed.append(event[1])
                    event[1] = ids[1 - ids.index(event[1])]
            return reply

        with patch.object(routes.Replay, "call", swapped), self.assertRaisesRegex(ValueError, "invalid world"):
            routes.verify(out)
        self.assertTrue(changed)
        self.assertEqual(set(changed), {ids[1]})
        journal = out / "ticks.jsonl"
        journal.write_text(journal.read_text().splitlines()[0] + "\n")
        with self.assertRaisesRegex(ValueError, "journal mismatch at tick 2"):
            routes.verify(out)

    def test_stale_source_after_a_confirmed_start_blocks_all_bodies(self):
        out = self.root / "stale"
        original = ncp.Client.call

        def stale(client, op, body):
            reply = original(client, op, body)
            if op == "step" and "events" in reply.body:
                reply.body["tick"] = 0
            return reply

        with patch.object(ncp.Client, "call", stale), self.assertRaisesRegex(ValueError, "incomplete tick 1"):
            routes.run(Plan(example("one-to-many")), out, self.body, self.interpreter)
        self.assertEqual(
            [o["status"] for o in ticks(out)[0]["owners"]], ["STARTED_WITHOUT_OUTPUT", "skipped", "skipped"]
        )
        for path in out.glob("world-*.ncpt"):
            self.assertEqual([r.message["op"] for r in decoded(path)[::2]], ["open", "prepare"])

    def test_hidden_world_receipt_stops_without_retry_or_next_feedback(self):
        out = self.root / "lost"
        original = ncp.spawn
        hidden = []
        worlds = []

        def spawn(cmd, **kwargs):
            channel = original(cmd, **kwargs)
            if cmd == [str(self.body)]:
                worlds.append(channel)
                if len(worlds) == 2:
                    receive = channel.receive

                    def lose(bound, timeout=None):
                        data = receive(bound, timeout)
                        reply = ncp.decode(data, bound).message
                        if reply["body"].get("observation", {}).get("tick_index") == 2:
                            hidden.append(reply["request"])
                            raise TimeoutError("reply was recorded but not delivered")
                        return data

                    channel.receive = lose
            return channel

        with patch.object(ncp, "spawn", spawn), self.assertRaisesRegex(ValueError, "incomplete tick 2"):
            routes.run(Plan(example("many-to-many")), out, self.body, self.interpreter)
        records = ticks(out)
        self.assertEqual(len(records), 2)
        owners = records[-1]["owners"]
        self.assertEqual([o["status"] for o in owners], ["ok", "ok", "ok", "UNKNOWN"])
        lost = owners[-1]["evidence"]
        self.assertEqual(hidden, [lost["request"]])
        self.assertNotIn("applied", lost)
        self.assertIn("applied", owners[-2]["evidence"])
        for path in out.glob("*.ncpt"):
            ops = [r.message["op"] for r in decoded(path)[::2]]
            self.assertEqual(
                ops, ["open", "mix", "mix"] if "reducer" in path.name else ["open", "prepare", "step", "step"]
            )
        self.assertFalse((out / "closed.json").exists())
        with self.assertRaises(ValueError):
            routes.verify(out)


if __name__ == "__main__":
    unittest.main()
