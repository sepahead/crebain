"""Export or check one offline table from a complete routed simulation.

All callers must supply stable local paths. Only the replayed source is authoritative.
This program never starts a simulator. It has no live controller or transport role.
"""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
import tempfile
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import routes  # noqa: E402
from route_plan import LAG_US, Plan, encode, equal, load, require  # noqa: E402

MIB = 1024**2
TABLE_LIMIT = 16 * MIB


def regular(path):
    require(stat.S_ISREG(path.lstat().st_mode), f"expected a regular file: {path.name}")


def snapshot(recording, work):
    """Use the same private bytes for both transcript reads, replay and projection."""

    files = {}

    def take(name, limit):
        src = recording / name
        regular(src)
        with src.open("rb") as stream:
            data = stream.read(limit + 1)
        require(len(data) <= limit, f"oversized {name}")
        with (work / name).open("xb") as copy:
            require(copy.write(data) == len(data), "short source copy")
        files[name] = {"bytes": len(data), "sha256": sha256(data).hexdigest()}

    for filename in ("plan.json", "manifest.json", "closed.json"):
        take(filename, 65536)
    plan = Plan(load(work / "plan.json"))
    take("ticks.jsonl", plan.steps * 65536)
    sessions = {key + ".ncpt" for key, *_ in routes.sessions(plan)}
    require(
        {p.name for p in recording.iterdir() if p.name.endswith(".ncpt")} == sessions,
        "missing or extra transcript",
    )
    for name in sorted(sessions):
        take(name, 16 * MIB)
    return plan, files


def by_part(plan, evidence, window):
    """Port order is per kernel. Reduction order is per part in the original route list."""
    counts = {}
    for kernel, ports in plan.ports.items():
        source = evidence[kernel]
        equal(source["window"], window, "wrong completed window")
        counts[kernel] = dict(zip(ports, source["counts"], strict=True))

    groups = {}
    for index, edge in enumerate(plan.routes):
        port = edge.port
        count = counts[edge.kernel][port]
        gain = plan.weights[edge]
        inputs = groups.setdefault((edge.world, edge.part), [])
        prior = inputs[-1]["sum_mmps2"] if inputs else 0
        value = prior + gain * count
        inputs.append(
            {
                "route_index": index,
                "kernel": edge.kernel,
                "network": port.network,
                "population": port.population,
                "neuron": port.neuron,
                "source_response": evidence[edge.kernel]["response"],
                "spikes": count,
                "gain_mmps2_per_spike": gain,
                "clipped": abs(value) > 5000,
                "sum_mmps2": min(5000, max(-5000, value)),
            }
        )
    return groups


def part_rows(plan, header, step, tick):
    equal(step["tick"], tick, "wrong journal step")
    expected = [*plan.kernels, *plan.worlds]
    owners = step["owners"]
    require([r["owner"] for r in owners] == expected, "missing or unordered owner")
    require(all(r["status"] == "ok" for r in owners), "incomplete journal")
    evidence = {r["owner"]: r["evidence"] for r in owners}
    end = tick * plan.dt - LAG_US
    window = [max(0, end - plan.dt), end]
    groups = by_part(plan, evidence, window)
    for world, spec in plan.worlds.items():
        result = evidence[world]
        # Version 1 starts from rest without actuator faults. Even 64 steps at
        # 20 ms with 5 m/s² on every axis give speed below 11.1 m/s (limit 100).
        # Check all axes, including unassigned ones. This is specific to this plan type.
        equal(result["saturated"], [False] * len(spec["drones"]), "impossible drone saturation")
        equal(result["applied"], result["intent"], "unexpected applied acceleration")
        for part in spec["parts"]:
            name = part["name"]
            i = plan.parts[world][name]
            inputs = groups.pop((world, name))
            intent = result["intent"][i]
            equal(inputs[-1]["sum_mmps2"] / 1000, intent, "requested acceleration differs from route sum")
            yield {
                **header,
                "tick": tick,
                "window_start_us": window[0],
                "window_end_us": window[1],
                "body_end_us": tick * plan.dt,
                "world": world,
                "part": name,
                "drone": part["drone"],
                "axis": part["axis"],
                "inputs": inputs,
                "proposal": result["proposal"],
                "body_request": result["request"],
                "body_response": result["response"],
                "receipt": result["receipt"],
                "state_after": result["observation"]["state_digest"],
                "requested_mps2": intent,
                "applied_mps2": result["applied"][i],
                "drone_saturated": result["saturated"][i // 3],
            }
    require(not groups, "unused routes")


def table(recording, *, expected_run=None, expected_plan=None, expected_inputs=None):
    """Return complete canonical bytes only after successful replay through closure."""
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        plan, files = snapshot(recording, work)
        inputs = sha256(encode(files).encode("ascii")).hexdigest()
        require(expected_inputs is None or expected_inputs == inputs, "unexpected recording bytes")
        summary = routes.verify(work)
        run = summary["run"]
        require(expected_run is None or expected_run == run, "unexpected run")
        require(expected_plan is None or expected_plan == plan.identity, "unexpected plan")
        header = {
            "format": "crebain.routed-part.v1",
            "plan": plan.identity,
            "recording_sha256": inputs,
            "run": run,
            "nest": summary["nest"],
            "ncp_commit": load(work / "manifest.json")["ncp_commit"],
        }
        output = bytearray()
        rows = count = 0
        with (work / "ticks.jsonl").open(encoding="utf-8") as journal:
            for tick in range(1, plan.steps + 1):
                step = json.loads(journal.readline())
                for row in part_rows(plan, header, step, tick):
                    line = encode(row).encode("ascii") + b"\n"
                    require(len(output) + len(line) <= TABLE_LIMIT, "oversized table")
                    output.extend(line)
                    rows += 1
                    count += len(row["inputs"])
            require(not journal.read(1), "extra journal data")
        require(rows == plan.steps * sum(map(len, plan.parts.values())) > 0, "incomplete part table")
        require(count == summary["routed_counts"] > 0, "incomplete route table")
    return bytes(output), {
        **header,
        "files": files,
        "ticks": plan.steps,
        "rows": rows,
        "contributions": count,
        "sha256": sha256(output).hexdigest(),
    }


def publish(path, data):
    # Link only a fully written file. Existing files stay untouched, even if another
    # writer creates the destination while we prepare it. No replace fallback.
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        ready = Path(folder) / "complete"
        with ready.open("xb") as stream:
            require(stream.write(data) == len(data), "short write")
            stream.flush()
            os.fsync(stream.fileno())
        os.link(ready, path)


def process(operation, recording, path, *, expected_run=None, expected_plan=None, expected_inputs=None):
    require(operation in ("export", "check"), "expected export or check")
    require(not path.resolve().is_relative_to(recording.resolve()), "keep the table outside the recording")
    data, info = table(
        recording, expected_run=expected_run, expected_plan=expected_plan, expected_inputs=expected_inputs
    )
    if operation == "export":
        publish(path, data)
    else:
        regular(path)
        with path.open("rb") as stream:
            require(stream.read(len(data) + 1) == data, "table differs from verified recording")
    return info


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("operation", choices=("export", "check"))
    p.add_argument("recording", type=Path, help="completed run directory")
    p.add_argument("path", type=Path, help="new output for export, existing table for check")
    p.add_argument("--run", help="require this run identifier from a trusted record")
    p.add_argument("--plan", help="require this plan digest from a trusted record")
    p.add_argument("--recording-sha256", help="require this digest of the source file list")
    a = p.parse_args()
    return process(
        a.operation,
        a.recording,
        a.path,
        expected_run=a.run,
        expected_plan=a.plan,
        expected_inputs=a.recording_sha256,
    )


if __name__ == "__main__":
    print(encode(main()))
