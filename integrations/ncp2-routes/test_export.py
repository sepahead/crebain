"""Test the routed table against real NEST and body recordings, including failed exports."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import export_rows as export  # noqa: E402
import test_routes as reference  # noqa: E402
from route_plan import HERE, Plan, encode  # noqa: E402
from routes import Replay, run, verify  # noqa: E402


def largest():
    """Exercise all 36 destination slots, 128 routes and 64 steps. Include fan-out and overlap."""
    kernels, worlds, edges = [], [], []
    names = ["a", "b", "c"]
    for i in range(4):
        kernels.append(
            {
                "id": f"k{i}",
                "feedback": None,
                "populations": [{"network": "drive", "name": "box", "currents_pa": [0, 1200] * 32}],
            }
        )
        worlds.append(
            {
                "id": f"w{i}",
                "drones": [{"id": d, "start_m": [0, 0, j]} for j, d in enumerate(names)],
                "parts": [{"drone": d, "axis": a, "name": d + a} for d in reversed(names) for a in "zyx"],
            }
        )
    for i in range(128):
        group, dest = divmod(i, 36)
        world, slot = divmod(dest, 9)
        edges.append(
            {
                "kernel": kernels[(i + group) % 4]["id"],
                "network": "drive",
                "population": "box",
                "neuron": [None, 0, 63, 1][group],
                "world": worlds[world]["id"],
                "part": worlds[world]["parts"][slot]["name"],
                "gain": [5000, 0, -5000, 2000][group],
            }
        )
    return dict(version=1, steps=64, tick_ms=20, workers=4, kernels=kernels, worlds=worlds, routes=edges)


def check_rows(test, recording, table, meta):
    """Rebuild expected rows from the plan, senders, reducer and world frames, without the journal."""
    spec = json.loads((recording / "plan.json").read_bytes())
    header = json.loads((recording / "manifest.json").read_bytes())
    data = iter(table.splitlines(keepends=True))
    files = {}
    names = ["plan.json", "manifest.json", "closed.json", "ticks.jsonl"]
    names += [f"source-{i}.ncpt" for i in range(len(spec["kernels"]))]
    names += [f"{owner}-{i}.ncpt" for i in range(len(spec["worlds"])) for owner in ("world", "reducer")]
    for name in names:
        raw = (recording / name).read_bytes()
        files[name] = {"bytes": len(raw), "sha256": sha256(raw).hexdigest()}
    test.assertEqual(meta["files"], files)
    test.assertEqual(meta["recording_sha256"], sha256(encode(files).encode()).hexdigest())
    test.assertEqual(meta["sha256"], sha256(table).hexdigest())
    sources = {
        k["id"]: (k, reference.decoded(recording / f"source-{i}.ncpt")) for i, k in enumerate(spec["kernels"])
    }
    mixes = [reference.decoded(recording / f"reducer-{i}.ncpt") for i in range(len(spec["worlds"]))]
    bodies = [reference.decoded(recording / f"world-{i}.ncpt") for i in range(len(spec["worlds"]))]
    seen = contributions = clips = 0
    for tick in range(1, spec["steps"] + 1):
        end = 1000 * tick * spec["tick_ms"]
        for w, world in enumerate(spec["worlds"]):
            mix = mixes[w][2 * tick + 1]
            request, answer = bodies[w][2 + 2 * tick : 4 + 2 * tick]
            frame = answer.message["body"]["frame"]
            for part in world["parts"]:
                drone = frame["drone_ids"].index(part["drone"])
                component = 3 * drone + "xyz".index(part["axis"])
                inputs, total = [], 0
                for number, r in enumerate(spec["routes"]):
                    if (r["part"], r["world"]) != (part["name"], world["id"]):
                        continue
                    kernel, src = sources[r["kernel"]]
                    pop = next(
                        j
                        for j, p in enumerate(kernel["populations"])
                        if (p["network"], p["name"]) == (r["network"], r["population"])
                    )
                    gids = src[3].message["body"]["ids"][pop]
                    if r["neuron"] is not None:
                        gids = [gids[r["neuron"]]]
                    response = src[3 + 2 * tick]
                    events = response.message["body"]["events"]
                    count = sum(g in gids for _, g in events)
                    addition = total + count * r["gain"]
                    total = sorted([-5000, addition, 5000])[1]
                    clips += int(addition != total)
                    inputs.append(
                        {
                            **{k: r[k] for k in ("kernel", "network", "population", "neuron")},
                            "route_index": number,
                            "spikes": count,
                            "source_response": response.identity,
                            "gain_mmps2_per_spike": r["gain"],
                            "sum_mmps2": total,
                            "clipped": total != addition,
                        }
                    )
                intent = frame["actuator_intent_acceleration_mps2"][component]
                test.assertEqual(total / 1000, intent)
                row = {
                    "format": "crebain.routed-part.v1",
                    "run": header["run"],
                    "plan": header["plan"],
                    "nest": next(iter(sources.values()))[1][3].message["body"]["nest"],
                    "ncp_commit": header["ncp_commit"],
                    "recording_sha256": meta["recording_sha256"],
                    "tick": tick,
                    "body_end_us": end,
                    "window_end_us": end - 1000,
                    "window_start_us": max(0, end - 1000 * (1 + spec["tick_ms"])),
                    "world": world["id"],
                    "part": part["name"],
                    "axis": part["axis"],
                    "drone": part["drone"],
                    "inputs": inputs,
                    "proposal": mix.identity,
                    "body_request": request.identity,
                    "body_response": answer.identity,
                    "receipt": frame["receipt_digest"],
                    "state_after": frame["state_digest"],
                    "requested_mps2": intent,
                    "applied_mps2": frame["actuator_output_acceleration_mps2"][component],
                    "drone_saturated": frame["actuator_saturated"][drone],
                }
                test.assertEqual(next(data), (encode(row) + "\n").encode())
                seen += 1
                contributions += len(inputs)
    test.assertIsNone(next(data, None))
    test.assertEqual(seen, meta["rows"])
    test.assertEqual(contributions, meta["contributions"])
    test.assertEqual(contributions, spec["steps"] * len(spec["routes"]))
    return seen, contributions, clips


class ExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["CARGO_NET_OFFLINE"] = "true"
        cls.body = reference.build() / "crebain-ncp-simulation"
        cls.engine = Path(os.environ["CREBAIN_NEST_PYTHON"])
        root = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        cls.original = root / "record"
        run(Plan(reference.example("many-to-many")), cls.original, cls.body, cls.engine)
        cls.other = root / "same-plan"
        run(Plan(reference.example("many-to-many")), cls.other, cls.body, cls.engine)

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.rec = Path(shutil.copytree(self.original, self.root / "copy"))
        self.path = self.root / "rows.jsonl"

    def confirmed(self, recording, name):
        path = self.root / name
        info = export.process("export", recording, path)
        self.assertEqual(info, export.process("check", recording, path))
        return check_rows(self, recording, path.read_bytes(), info)

    def test_topologies(self):
        self.assertEqual(self.confirmed(self.rec, "four")[0:2], (20, 40))
        for name in ("one-to-one", "one-to-many", "many-to-one"):
            recording = self.root / name
            run(Plan(reference.example(name)), recording, self.body, self.engine)
            self.confirmed(recording, name + ".jsonl")
        spec = reference.example("one-to-one")
        spec.update(steps=1, workers=1, tick_ms=2)
        out = self.root / "short"
        run(Plan(spec), out, self.body, self.engine)
        self.assertEqual(self.confirmed(out, "short.jsonl"), (2, 3, 0))
        first = json.loads((self.root / "short.jsonl").read_bytes().splitlines()[0])
        self.assertEqual(first["window_end_us"], 1000)
        self.assertEqual([s["spikes"] for s in first["inputs"]], [0, 0])

    def test_large(self):
        out = self.root / "maximum"
        run(Plan(largest()), out, self.body, self.engine)
        rows, n, clips = self.confirmed(out, "maximum.jsonl")
        self.assertEqual((rows, n), (2304, 8192))
        self.assertGreater(clips, 0)

    def test_cli(self):
        def cli(op, *options):
            cmd = [sys.executable, "-I", "-B"]
            if not __debug__:
                cmd.append("-O")
            cmd.extend([HERE / "export_rows.py", op, self.rec, self.path, *options])
            return json.loads(subprocess.check_output(cmd, timeout=30))

        info = cli("export")
        self.assertEqual(
            info,
            cli(
                "check",
                "--run",
                info["run"],
                "--plan",
                info["plan"],
                "--recording-sha256",
                info["recording_sha256"],
            ),
        )
        check_rows(self, self.rec, self.path.read_bytes(), info)
        for k in ("run", "plan", "inputs"):
            with self.assertRaisesRegex(ValueError, "unexpected"):
                export.process("check", self.rec, self.path, **{"expected_" + k: "wrong"})
            self.assertEqual(info, export.process("check", self.rec, self.path))

    def test_mixed_recording(self):
        other = self.other / "source-0.ncpt"
        self.assertEqual((self.rec / "plan.json").read_bytes(), (self.other / "plan.json").read_bytes())
        session = self.rec / other.name
        for name, why, changed in [
            (other.name, "wrong run", other.read_bytes()),
            ("ticks.jsonl", "journal mismatch", b""),
            ("closed.json", "missing cleanup", b"{}"),
            ("manifest.json", "wrong manifest", (self.other / "manifest.json").read_bytes()),
            ("plan.json", "duplicate JSON", b'{"v":1,"v":2}'),
            ("plan.json", "oversized", b" " * 65537),
            ("plan.json", "missing or extra transcript", encode(reference.example("one-to-one")).encode()),
            (
                "plan.json",
                "wrong manifest",
                encode({**reference.example("many-to-many"), "workers": 1}).encode(),
            ),
            ("ticks.jsonl", "extra tick", (self.rec / "ticks.jsonl").read_bytes() + b"x"),
        ]:
            if name == "manifest.json":
                old = json.loads(changed)
                old["plan"] = "0" * 64
                changed = encode(old).encode()
            file = self.rec / name
            before = file.read_bytes()
            self.assertNotEqual(before, changed)
            file.write_bytes(changed)
            with self.subTest(path=name, reason=why), self.assertRaisesRegex(ValueError, why):
                export.process("export", self.rec, self.path)
            self.assertFalse(self.path.exists())
            file.write_bytes(before)
            self.assertEqual(export.table(self.rec)[1]["ticks"], 4)
        spare = self.rec / "another.ncpt"
        session.rename(spare)
        with self.assertRaisesRegex(ValueError, "missing or extra transcript"):
            export.table(self.rec)
        spare.rename(session)
        self.assertEqual(export.table(self.rec)[1]["ticks"], 4)
        session.unlink()
        session.symlink_to(other)
        with self.assertRaisesRegex(ValueError, "regular file"):
            export.table(self.rec)
        session.unlink()
        shutil.copyfile(self.original / session.name, session)
        self.confirmed(self.rec, "restored")

    def test_saved_edits(self):
        canonical, meta = export.table(self.rec)
        other, again = export.table(self.other)
        self.assertEqual(again["plan"], meta["plan"])
        self.assertNotEqual(again["run"], meta["run"])
        entries = canonical.splitlines(keepends=True)
        rows = [json.loads(v) for v in entries]
        self.assertEqual(rows[0]["part"], rows[2]["part"])
        self.assertNotEqual(rows[0]["world"], rows[2]["world"])
        edits = {
            "empty": b"",
            "missing newline": canonical[:-1],
            "added whitespace": canonical + b" ",
            "other run": other,
            "old step": b"".join(entries[:5] + entries[:1] + entries[6:]),
            "other world": b"".join([entries[2], *entries[1:]]),
            "incomplete": b"".join(entries[:-1]),
            "extra": canonical + entries[0],
            "swapped": b"".join([entries[1], entries[0], *entries[2:]]),
        }

        def modify(field, value, index=None):
            row = deepcopy(rows[0])
            target = row if index is None else row["inputs"][index]
            target[field] = value
            edits[field] = (encode(row) + "\n").encode() + b"".join(entries[1:])

        modify("applied_mps2", -1.0)
        modify("requested_mps2", rows[5]["requested_mps2"])
        modify("drone_saturated", 0)
        modify("tick", True)
        modify("window_end_us", 20000)
        modify("inputs", rows[0]["inputs"][::-1])
        modify("source_response", rows[5]["inputs"][0]["source_response"], 0)
        modify("spikes", False, 1)
        modify("route_index", 7, 0)
        modify("neuron", 0, 0)
        for key, wrong in edits.items():
            self.assertNotEqual(canonical, wrong)
            self.path.write_bytes(wrong)
            with self.subTest(name=key), self.assertRaisesRegex(ValueError, "table differs"):
                export.process("check", self.rec, self.path)
            self.path.write_bytes(canonical)
            self.assertEqual(export.process("check", self.rec, self.path), meta)

    def test_bound_bytes(self):
        meta = export.process("export", self.rec, self.path)
        for name, edit in (
            ("plan.json", lambda b: b + b" "),
            ("ticks.jsonl", lambda b: b.replace(b"\n", b"\r\n")),
        ):
            src = self.rec / name
            before = src.read_bytes()
            src.write_bytes(edit(before))
            self.assertNotEqual(src.read_bytes(), before)
            self.assertEqual(verify(self.rec)["run"], meta["run"])
            with self.assertRaisesRegex(ValueError, "table differs"):
                export.process("check", self.rec, self.path)
            src.write_bytes(before)
            self.assertEqual(export.process("check", self.rec, self.path), meta)

    def test_wrong_report_after_decoding(self):
        # Simulate a mistaken decoded result AND the same mistake in the journal.
        # Frames in the transcript have not changed. A journal comparison alone can pass.
        original = Replay.call
        journal = self.rec / "ticks.jsonl"
        base = journal.read_bytes()
        for cell, name, raw, value, why in (
            (0, "applied", "actuator_output_acceleration_mps2", 0.25, "unexpected applied"),
            (2, "applied", "actuator_output_acceleration_mps2", -0.5, "unexpected applied"),
            (0, "saturated", "actuator_saturated", True, "impossible drone saturation"),
        ):
            records = reference.ticks(self.rec)
            world = next(r["evidence"] for r in records[0]["owners"] if r["owner"] == "east")
            self.assertNotEqual(world[name][cell], value)
            world[name][cell] = value
            journal.write_bytes("".join(encode(r) + "\n" for r in records).encode())
            self.assertNotEqual(base, journal.read_bytes())
            mutations = []

            def changed(client, op, body, k=cell, field=raw, replacement=value, log=mutations):
                reply = original(client, op, body)
                frame = reply.body.get("frame")
                if frame and frame["tick_index"] == 1 and frame["drone_ids"] == ["alpha"]:
                    frame[field][k] = replacement
                    log.append(reply.identity)
                return reply

            with patch.object(Replay, "call", changed):
                self.assertEqual(verify(self.rec)["ticks"], 4)
                with self.assertRaisesRegex(ValueError, why):
                    export.process("export", self.rec, self.path)
            self.assertFalse(self.path.exists())
            self.assertEqual(mutations, [world["response"]] * 2)
            journal.write_bytes(base)
            self.assertEqual(export.table(self.rec)[1]["ticks"], 4)

    def test_publication(self):
        with self.assertRaisesRegex(ValueError, "outside the recording"):
            export.process("export", self.rec, self.rec / "in-place")
        with patch.object(export, "TABLE_LIMIT", 40), self.assertRaisesRegex(ValueError, "oversized table"):
            export.process("export", self.rec, self.path)
        self.assertFalse(self.path.exists())
        with (
            patch.object(os, "fsync", side_effect=OSError("test failure")),
            self.assertRaisesRegex(OSError, "test failure"),
        ):
            export.process("export", self.rec, self.path)
        self.assertFalse(self.path.exists())
        real_link = os.link

        def competing(src, dst):
            self.assertGreater(src.stat().st_size, 0)
            dst.write_bytes(b"other writer")
            real_link(src, dst)

        with patch.object(os, "link", competing), self.assertRaises(FileExistsError):
            export.process("export", self.rec, self.path)
        self.assertEqual(self.path.read_bytes(), b"other writer")
        self.assertEqual(set(self.root.iterdir()), {self.rec, self.path})
        self.path.unlink()
        self.confirmed(self.rec, self.path.name)
        before = self.path.read_bytes()
        with self.assertRaises(FileExistsError):
            export.process("export", self.other, self.path)
        self.assertEqual(self.path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
