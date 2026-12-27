"""Version 1 of the local routed-simulation plan. No executable paths in the plan."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ncp2-nest-controller"))
import sdk_source as sdk  # noqa: E402
from sdk_source import require  # noqa: E402

ncp = sdk.load_sdk()
# The SDK intentionally does not import this optional module at package initialization.
# Read its checked source even if another interpreter left timestamp-based caches.
with tempfile.TemporaryDirectory() as cache:
    previous_prefix = sys.pycache_prefix
    try:
        sys.pycache_prefix = cache
        from ncp import topology as topo
    finally:
        sys.pycache_prefix = previous_prefix

LAG_US = 1_000
BODY = ncp.Contract.from_bytes((sdk.CRATE / "contracts/crebain.body.v1.json").read_bytes())
SOURCE = ncp.Contract.from_bytes((HERE / "spikes.v1.json").read_bytes())
REDUCER = ncp.Contract.from_bytes((HERE / "reducer.v1.json").read_bytes())


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def equal(actual, expected, label):
    # Python equates True and 1, or 1 and 1.0. The records distinguish these values.
    require(encode(actual) == encode(expected), label)


def load(path, limit=65536):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), "duplicate JSON name")
        return obj

    with path.open("rb") as f:
        data = f.read(limit + 1)
    require(len(data) <= limit, "oversized record")
    value = json.loads(data, object_pairs_hook=unique)
    encode(value)  # rejects nonfinite numbers, including overflowing exponents
    return value


def fields(obj, names):
    require(type(obj) is dict and obj.keys() == set(names.split()), f"expected fields: {names}")


def integer(value, lo, hi):
    require(type(value) is int and lo <= value <= hi, f"expected integer in {lo}..{hi}")
    return value


def array(value, lo, hi):
    require(type(value) is list and lo <= len(value) <= hi, f"expected array of length {lo}..{hi}")
    return value


def name(value):
    require(ncp.messages.is_name(value), "invalid identifier")
    return value


def roster(rows, maximum):
    for row in array(rows, 1, maximum):
        require(type(row) is dict and "id" in row, "missing owner or drone ID")
    result = {name(row["id"]): row for row in rows}
    require(len(result) == len(rows), "duplicate owner or drone")
    return result


def populations(kernel):
    fields(kernel, "id feedback populations")
    name(kernel["id"])
    result = {}
    for pop in array(kernel["populations"], 1, 16):
        fields(pop, "network name currents_pa")
        key = name(pop["network"]), name(pop["name"])
        require(key not in result, "duplicate population")
        result[key] = [integer(pa, 0, 2000) for pa in array(pop["currents_pa"], 1, 64)]
    require(sum(map(len, result.values())) <= 64, "more than 64 neurons per kernel")
    if kernel["feedback"] is not None:
        fields(kernel["feedback"], "world part")
        name(kernel["feedback"]["world"])
        name(kernel["feedback"]["part"])
    return result


def parts(world):
    fields(world, "id drones parts")
    drones = roster(world["drones"], 3)
    require(list(drones) == sorted(drones), "declare drones in sorted order")
    for drone in drones.values():
        fields(drone, "id start_m")
        for x in array(drone["start_m"], 3, 3):
            integer(x, -1000, 1000)
    indices = {}
    for part in array(world["parts"], 1, 9):
        fields(part, "name drone axis")
        axis = part["axis"]
        require(axis in ("x", "y", "z"), "part needs one ENU axis")
        index = 3 * list(drones).index(part["drone"]) + "xyz".index(axis)
        require(
            index not in indices.values() and name(part["name"]) not in indices, "duplicate or aliased part"
        )
        indices[name(part["name"])] = index
    require({i // 3 for i in indices.values()} == set(range(len(drones))), "unassigned drone")
    return indices


class Plan:
    def __init__(self, data):
        fields(data, "version steps tick_ms workers kernels worlds routes")
        integer(data["version"], 1, 1)
        self.steps = integer(data["steps"], 1, 64)
        self.dt = integer(data["tick_ms"], 2, 20) * 1000
        self.workers = integer(data["workers"], 1, 4)
        self.kernels = roster(data["kernels"], 4)
        self.worlds = roster(data["worlds"], 4)
        require(not self.kernels.keys() & self.worlds.keys(), "an owner cannot be both kernel and world")
        self.pops = {k: populations(row) for k, row in self.kernels.items()}
        self.parts = {w: parts(row) for w, row in self.worlds.items()}
        for kernel in self.kernels.values():
            f = kernel["feedback"]
            if f is not None:
                require(
                    f["world"] in self.parts and f["part"] in self.parts[f["world"]], "unknown feedback part"
                )
        self.weights = {}
        for row in array(data["routes"], 1, 128):
            fields(row, "kernel network population neuron world part gain")
            k, w, part = name(row["kernel"]), name(row["world"]), name(row["part"])
            key = name(row["network"]), name(row["population"])
            require(k in self.pops and key in self.pops[k] and w in self.parts, "unknown source or destination")
            size = len(self.pops[k][key])
            neuron = row["neuron"]
            if neuron is not None:
                integer(neuron, 0, size - 1)
            port = topo.Port(row["network"], row["population"], neuron)
            edge = topo.Route(k, port, w, part)
            require(part in self.parts[w] and edge not in self.weights, "unknown part or duplicate route")
            self.weights[edge] = integer(row["gain"], -5000, 5000)
        self.routes = list(self.weights)
        self.inputs = {w: [r for r in self.routes if r.world == w] for w in self.worlds}
        self.ports = {
            k: list(dict.fromkeys(r.port for r in self.routes if r.kernel == k)) for k in self.kernels
        }
        for k, ports in self.ports.items():
            require({(p.network, p.population) for p in ports} == set(self.pops[k]), "unrouted population")
        for w, routes in self.inputs.items():
            require({r.part for r in routes} == set(self.parts[w]), "unrouted part")
        self.data = data
        self.identity = hashlib.sha256(encode(data).encode()).hexdigest()

    def world_request(self, w):
        drones = self.worlds[w]["drones"]
        return {
            "drone_ids": [d["id"] for d in drones],
            "tick_ms": self.dt // 1000,
            "planned_steps": self.steps,
            "initial_position_m": [x for d in drones for x in d["start_m"]],
            "initial_velocity_mps": [0.0] * (3 * len(drones)),
            "sensor_variance_m2": [0.04] * (3 * len(drones)),
        }

    def source_request(self, k):
        return {"kernel": self.kernels[k], "steps": self.steps, "tick_us": self.dt, "plan": self.identity}
