# Native NCP simulation

The `crebain-ncp-simulation` package carries the CREBAIN simulation kernel over NCP 2.
It has three programs:

- `crebain-ncp-simulation` owns one world of one to three simulated drones: one `crebain.body` session on its standard input and output.
- `crebain-ncp-controller` is the reference controller: one `crebain.controller` session that proposes accelerations with a fixed proportional-derivative law.
- `crebain-ncp-loop` is the host. It runs N controllers and K worlds in a closed loop, writes one transcript for each session, and checks the transcripts afterwards.

The programs open no network listener and supply no physical command authority.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/diagrams/native-ncp-simulation-dark.svg">
  <img alt="NCP 2 closed loop of controllers and worlds" src="../assets/diagrams/native-ncp-simulation.svg">
</picture>

Text alternative: The loop host runs controller programs and world programs, each with its own NCP 2 session over a pipe pair.
In each step, every controller receives the latest observation and state digest of its drones and returns accelerations.
Every world then applies the accelerations of its controllers, names their response identities and the state that they answered, and declines actions computed from another state.
Every session writes a transcript, and an offline check confirms each link of the chain.

## Build and pin

The package has a separate workspace and lockfile.
It uses the NCP 2 Rust core, package `sepahead-ncp-core` (library `ncp`), version `=2.0.0-rc.8`, at the immutable NCP revision `52716db0f7448b1caf7ddc1bb9ddd788d34f69a0`, which implements revision 8 of the NCP 2 specification.
Its lockfile resolves that same public Git revision and version.
The package does not permit a sibling path or a patch override.

<!-- ncp2-pin: 2.0.0-rc.8 52716db0f7448b1caf7ddc1bb9ddd788d34f69a0 -->

```bash
cargo build --locked --release \
  --manifest-path src-tauri/crates/ncp-simulation/Cargo.toml
```

NCP 2 owns the framing, the request and response identities, the order of requests, and the kept response that answers a repeated request, so each request runs at most once.
The two contracts are exact JSON documents in [`contracts`](../src-tauri/crates/ncp-simulation/contracts): `crebain.body.v1.json` and `crebain.controller.v1.json`.
A session opens only with the SHA-256 identity of its contract's exact bytes.
The [kernel document](NATIVE_SIMULATION_KERNEL.md) defines the reused numerical implementation.

## The world: `crebain.body`

`prepare` admits one to three drones with sorted, unique identifiers, a step of 1 to 1000 integral milliseconds, and 1 to 1024 planned steps.
It takes three ENU position components, three velocity components, and three positive visual sensor variances for each drone.
An optional frozen schedule holds at most 256 rows sorted by `(step, drone_id)`.
Each row fixes, for one drone at one step, a sensor offset of at most 50 meters per component, the sensor's availability, and the actuator's availability.
Steps without a row admit the sensor and the actuator without an offset.
No step accepts a fault or environment override.
The world declines a request with non-finite numbers or negative zero.

The kernel runs every session with the same run label, `crebain.ncp2-body`.
Equal inputs therefore give equal state digests in every run; the NCP session identifier distinguishes the runs.

Every `prepare` and `step` result holds the kernel's frame, its Kalman innovation diagnostics, and an observation.
The observation gives, for each drone, the filter's estimated position and velocity when its sensor was admitted and its estimate is available.
Otherwise it gives `false` and zeros for that drone.
The frame keeps the true positions, the proposed and applied accelerations, and saturation separately.

A `step` names the next step, the state digest of the observation that its actions were computed from, three accelerations for each drone, and its proposals.
Each proposal names the identity of one controller response and the drones that it moves.
Every drone is in exactly one proposal, and no response identity appears twice.
A step whose state digest is not the world's current state digest is declined.
`finish` requires the complete planned step count and returns the kernel's finish record with its cleanup status.
After `finish`, the session accepts no further operation.

A declined request never runs and changes nothing, and the same session goes on (NCP 2, outcome `declined`, rule 7.3.12).
A failure after admission ends the session with `owner_failure` and clears the world.

## The controllers: `crebain.controller`

`prepare` gives a controller one to three drones of one world, the step length, one target position for each drone, and the controller's own parameters.
Each `step` gives the world's observation of exactly those drones, with the step index and the state digest.
The result echoes the step index, the digest, and the drones, and proposes three finite accelerations of at most 50 m/s² for each drone, without negative zero.

The reference controller proposes `a = kp (target - position) - kd velocity` for each axis, limited to `max_acceleration_mps2`, and zero for a drone without an estimate.
Its defaults are `kp` 1.0, `kd` 2.0, and a limit of 5 m/s².
The [NEST controller](../integrations/ncp2-nest-controller/README.md) implements the same contract with a spiking network.

## The closed loop

`crebain-ncp-loop run CONFIG.json OUT_DIR` reads one JSON configuration:

| Member | Meaning |
| --- | --- |
| `tick_ms`, `steps` | The step length in milliseconds and the number of steps. |
| `body_command` | The world program and its arguments. |
| `worlds` | For each world, its drones in identifier order, each with `id`, `initial_position_m`, optional `initial_velocity_mps`, `sensor_variance_m2`, and `target_m`, and an optional `schedule`. |
| `controllers` | For each controller, its `command`, the index of its `world`, its sorted `drone_ids`, and its `parameters`. |

Every drone has exactly one controller, and every controller flies drones of one world.
One world can have several controllers, so N controllers can fly M drones in K worlds.
A program name without a path is looked up next to `crebain-ncp-loop` first.

In each step, the host first sends every controller its observation, and the controllers work at the same time.
It then sends every world its accelerations and proposals.
The host keeps the declared order. Reproducible results also require deterministic controllers and worlds.
A failed exchange can follow a start. Do not retry an uncertain step in another session.

Each transcript records a request before the host sends it, so it holds every request that a world or a controller may have executed.
The output directory receives one transcript for each session (`world-K.ncpt`, `controller-N.ncpt`), `manifest.json`, `trajectory.jsonl` with the true and the estimated positions of each step, and `summary.json` with the final distance of each drone from its target.

`crebain-ncp-loop verify OUT_DIR` checks the transcripts with the NCP 2 transcript verifier and then checks the whole chain.
Every controller request must equal the world's previous observation of its drones.
Every world step must name the state of that observation, and its accelerations must equal the named responses' accelerations bit for bit.
Every controller response must be applied exactly once, and every world must finish from its last state.
The transcripts are not signed. The check finds damaged and inconsistent records, not a complete and consistent forgery of every file.

## Verification

```bash
bun run check:ncp-coherence
bun run validate:ncp-simulation
```

The offline coherence check joins the native manifest, lock version, exact Git source, and documentation marker.
It also checks the NEST controller's SDK selection with local fixtures. Use Python 3.11 or later.
For actual controller and world sessions, run the [NEST check](../integrations/ncp2-nest-controller/README.md#run-it).
That check requires the same NCP commit for the Python SDK and Rust core.
It separately checks the wire-1.0 dependency pins of the application (the untagged 1.0.0-rc.1 candidate).
The native aggregate checks formatting, release compilation, all-target tests, doctests, strict Clippy, and Rust documentation.
Both `validate:all` and the existing Rust CI job invoke this aggregate.
The existing supply-chain job separately audits this package with `src-tauri/deny.toml`, which admits Git sources only from the NCP repository.

The tests run the actual kernel:

- one, two, and three drones through the world match direct kernel execution frame for frame, innovations included;
- the frozen schedule drops sensors and holds actuators exactly as the kernel does, and a dropped sensor hides the estimate;
- invalid preparations and steps are declined without a change, each followed by a valid request as a positive control;
- a repeated request frame gets the kept response and advances the world once;
- the world program answers anything but an NCP frame with `bad_frame` and takes no arguments;
- the reference law, its limits, and the checks of controller results;
- closed loops of one controller with one drone and of three controllers with five drones in two worlds, which reach their targets, verify, and repeat identically;
- a changed transcript byte, a wrong manifest, or a missing transcript fails the check, and a bad assignment fails before any program starts.

The optional [NEST check](../integrations/ncp2-nest-controller/README.md) runs the loop with spiking networks in NEST.
These tests do not establish physical drones, physical safety, calibrated estimation, control performance beyond the stated runs, or installed interoperability with Engram.

The previous native body used the NCP 1 local SDK (`ncp-local` 1.0.1) with the profile `crebain.local-kinematic-kalman.v1`; the Git history keeps it.

## Optional routed simulation

Use the [routed host](../integrations/ncp2-routes/routes.py) to combine counts from individual neurons or populations.
It uses the NCP 2 topology scheduler and the same Rust `crebain.body` simulator.
It has a separate plan, reducer, record format and verifier. It does not change `crebain-ncp-loop`.

Select the [pinned SDK and NEST interpreter](../integrations/ncp2-nest-controller/README.md#run-it).
Give both variables absolute paths. Build the native binaries as above before this offline run.
Use a new output directory for each run.

```sh
export CREBAIN_NCP_PYTHON="$NCP_CHECKOUT/python"
export CREBAIN_NEST_PYTHON="$PYTHON_WITH_NEST"
r=integrations/ncp2-routes
python3 -I -B "$r/routes.py" run "$r/examples/many-to-many.json" routed-run
python3 -I -B "$r/routes.py" verify routed-run
python3 -I -B "$r/test_routes.py"
```

### Select a plan

| Example | What it exercises |
| --- | --- |
| [One to one](../integrations/ncp2-routes/examples/one-to-one.json) | Two neurons and their population drive two named axes on one drone. |
| [One to many](../integrations/ncp2-routes/examples/one-to-many.json) | One kernel supplies three drones across two worlds. |
| [Many to one](../integrations/ncp2-routes/examples/many-to-one.json) | Two kernels contribute to one drone, including the same part. |
| [Many to many](../integrations/ncp2-routes/examples/many-to-many.json) | Two kernels, three networks and two worlds. Two networks share one kernel. |

Edit the version 1 JSON plan. It contains data only, not commands, import paths or devices.
Use 1–64 steps of 2–20 ms each. Select 1–4 scheduler workers and 1–128 routes.
Give each kernel and world a unique NCP name. The plan supports up to four of each.

- One private process owns each kernel. Only its main thread calls PyNEST.
  Declare 1–16 populations per kernel and at most 64 neurons in total per kernel.
  Each integer in `currents_pa` sets one neuron's bias in picoamperes, from 0 to 2000.
- Each world has one body session and 1–3 drones in sorted ID order.
  Set `start_m` in east, north, up order, with integer coordinates from −1000 to 1000 m.
  Assign each part a unique name and a distinct drone and axis pair.
  Parts name acceleration channels, not articulated mechanics. Unassigned axes receive zero intent.
- A route selects a kernel, network, population and zero-based neuron index. Use `null` for the population total.
  Name one destination world and part. Each declared population and part needs a route.
  A neuron and its whole population are separate contributions if both appear in the plan.
- Set `feedback` to `null` or select one world and part.
  The source adds `round(-20 * v)` pA to each bias, limited to ±100 pA, with ties to even.
  Here `v` is the selected estimated velocity component in m/s from the last complete observation.
  The first input uses the prepared state. No extra feedback or drain step follows the last tick.

### Check what moved

The [source contract](../integrations/ncp2-routes/spikes.v1.json) uses independent `iaf_psc_alpha` cells with a 0.1 ms grid and 1 ms recorder delay.
The source records the native sender IDs in population order and reports sorted spike times and senders.
At simulated time `T` in microseconds, the completed interval is `(max(0, T - tick_us - 1000), T - 1000]`.
Events after that interval wait for the next step. The last 1 ms remains unread.

Each world gets one [local reduction](../integrations/ncp2-routes/reducer.v1.json) after all source replies pass.
For each route in declaration order, add `gain * count` to the part's sum, starting at zero.
`gain` is an integer from −5000 to 5000 in mm/s² per spike. Clamp after each addition to ±5000 mm/s².
Convert to m/s². Supply one proposal response identity for all drones and advance the body once.

For example, a first window of `(0, 19000]` µs with neuron counts `[0, 3]` gives a population total of 3.
The one-to-one plan proposes `[3, 0.75, 0]` m/s². Swapping the neurons preserves the total but changes the first axis to −0.3 m/s².
This synthetic policy does not model a flight controller, a real robot or an Engram network.

The host saves the plan, run manifest, per-session transcripts and `ticks.jsonl` in owner order.
The record separates proposed response identity, accepted intent, reported output, saturation and observation.
The host checks child cleanup and records `closed.json` before replay. Replay needs the same SDK and contracts but does not run NEST.
It checks source windows, sender identities, feedback links, ordered reductions and body receipts.
This checks internal consistency, not the authenticity of unsigned records or an independent physics calculation.

If any outcome is missing or unusable, stop. Peers in the same wave can already have advanced.
An `UNKNOWN` outcome does not permit retry. An incomplete directory is diagnostic evidence, not a checkpoint.
A new run does not undo an old start. There is no distributed rollback or physical authority.

### Export complete rows for analysis

Use [the offline reader](../integrations/ncp2-routes/export_rows.py) on a finished routed run.
This is a way to answer one question. Which recorded spikes contributed to a particular request and what did the simulated body report?
The reader accepts complete recordings only. The original files remain necessary for verification.
It never runs a controller, a body or NEST.

#### Why the step matters

Consider the [many-to-many example](../integrations/ncp2-routes/examples/many-to-many.json).
Both worlds have a part named `wrist`. In the east world it is the eastward acceleration channel of drone `alpha`.
Two routes in the west world use the same drive neuron that contributes to this channel.
They do not supply independent measurements.

These are the first three steps observed with both supported NEST versions.
A spike is a recorded firing event. The brake count sums the two brake neurons.
Drive neuron 0 is silent here. Each of the two drive columns counts the spikes of drive neuron 1.

| Step | Brake count | East drive count | West drive count | East request in m/s² |
| --- | ---: | ---: | ---: | ---: |
| 1 | 3 | 3 | 3 | 0 |
| 2 | 5 | 4 | 4 | −1 |
| 3 | 5 | 3 | 3 | −2 |

For these steps the request in meters per second squared is the east drive count minus the brake count.
For example, step 2 gives −5000, then −5000, then −1000 mm/s² after the three ordered additions.
In general, use every route and limit the sum after each addition.

Try two separate edits on paper. At step 2, replace both drive counts with their values from step 1.
At step 3, replace only the request with its value from step 2.
Without the step or an indication of the edit, both rows now read `5, 3, 3, −1`.
No reader of just these four values can always choose the correct request.
These edits are constructed examples. No such fault was observed on the live route.

The [pid-rs recovery test](https://github.com/sepahead/pid-rs/blob/ffb2168bca9fc6683349d9621639403dee51800f/reading/decisions.md#when-can-the-target-survive-a-false-reading)
informed the export design. Two explanations can conflict if they agree on all the fields that must remain correct under both explanations.
For arbitrary replacement of one allowed group, check each pair of surviving sets, including a set paired with itself.
For a restriction to earlier values, also check that each replacement actually exists, as above.
The practical response here is to preserve the complete record and check it again.
The reader needs no information estimate, additional command code or change to NCP.

#### Create and check a table

Use the same `CREBAIN_NCP_PYTHON` selection as for replay. Use Python 3.11 or later.
Keep the recording and the program files stable. Use trusted local directories.
Give a new output name outside the recording. Do not discard the original.

```sh
r=integrations/ncp2-routes
python3 -I -B "$r/export_rows.py" export routed-run parts.jsonl
python3 -I -B "$r/export_rows.py" check routed-run parts.jsonl
```

Success prints a single summary with the identifiers, source files, row count, contribution count and table digest.
Each input file has a byte length and a SHA-256 digest. For stronger checks, save the summary separately when creating the table.
Both commands accept `--run`, `--plan` and `--recording-sha256` to require the respective values of `run`, `plan` and `recording_sha256` from a trusted source.
A different complete run can follow the same plan. The plan digest alone cannot distinguish it.

The reader copies `plan.json`, `manifest.json`, `closed.json`, `ticks.jsonl` and exactly the required `.ncpt` files to a private directory.
It rejects links in place of those files. Unrelated analysis files are outside the check.
The reader replays the copy through closure. It uses the same bytes for the table.
It compares the entire file on `check`, including types, field order, spaces and the last newline.
The source digest also changes if only the spacing in the input plan changes.
A digest can detect changed bytes given a trusted reference and collision resistance.
The check does not authenticate unsigned files, detect a consistent replacement of all untrusted evidence, or certify real physics.

On failure, do not use a partial recording or an earlier table as a replacement.
The reader writes a complete temporary file, flushes it and creates a hard link at the new name.
An existing destination or a file system without hard links makes publication fail.
After any interrupted command, check any resulting file before use. There is no guarantee of survival across a system failure.

#### Read one row

Each line holds one JavaScript Object Notation (JSON) object in the format `crebain.routed-part.v1`.
Keep the original file for comparisons. Data analysis can use a separate copy.
Rows follow increasing step number, then world and part in plan order.
The key within a recording is `tick`, `world` and `part` together. Check `run`, `plan` and `recording_sha256` before combining data.
The four-step example has five parts and ten routes. This gives 20 rows and 40 contributions.

| Fields | Meaning |
| --- | --- |
| `format`, `run`, `plan`, `nest`, `ncp_commit`, `recording_sha256` | Format, run identifier, normalized plan digest, recorded NEST version, protocol source revision and digest of the source file list. |
| `tick`, `window_start_us`, `window_end_us`, `body_end_us` | Step from 1, source interval open on the left and closed on the right, and end of the body step. Times are simulated microseconds. |
| `world`, `part`, `drone`, `axis` | Destination in this plan. The axes `x`, `y` and `z` mean east, north and up. |
| `inputs` | All contributions to this part in route order, including observed zeros. Never fill a gap with the preceding value. |
| `proposal`, `body_request`, `body_response`, `receipt`, `state_after` | Reduction response, body exchange, frame receipt and resulting state identities. A resulting state was unavailable when the request was made. |
| `requested_mps2`, `applied_mps2`, `drone_saturated` | Requested component, recorded actuator output component, both in m/s², and the speed limit flag for the entire drone. |

Each input identifies the zero-based `route_index` in the full plan, `kernel`, `network`, `population`, `neuron` and `source_response`.
A `null` neuron selects the whole population. A neuron and its population may both contribute.
Multiply `spikes` by `gain_mmps2_per_spike`. Add this to the previous sum for this part, starting from zero.
`clipped` states whether limiting that addition changed the value. `sum_mmps2` gives the result after limiting.
A clipped sum does not mean that the drone reached its speed limit.

The reader also checks one property specific to routed plan version 1.
Each drone starts from rest. There are no scheduled actuator faults.
The maximum time is 64 steps of 0.020 s. Each acceleration component has magnitude at most 5 m/s².
Thus each speed component has magnitude at most 6.4 m/s. The speed is at most √3 times this value, below 11.1 m/s.
This leaves a large margin below the [kernel limit](../src-tauri/crates/managed-simulation/src/contract.rs) of 100 m/s.
Without saturation the [kernel](../src-tauri/crates/managed-simulation/src/simulation.rs) returns the request unchanged.
The reader requires equal vectors on all axes and a false flag for every drone.
Do not apply this test to other profiles with different initial speeds, faults or durations.

#### Cost and test scope

For each step, count one row per declared part and one input per route.
The limits give 2,304 rows and 8,192 contributions. There are at most 12 transcripts of 16 MiB each.
The three small JSON inputs can use up to 64 KiB each. The journal budget is 64 KiB per planned step.
The table limit is 16 MiB. Allow space for the private copy, table and decoded records.
These bounds do not set a maximum for process memory or elapsed time.
The check is offline and has no real-time deadline.

Run [the export tests](../integrations/ncp2-routes/test_export.py) with both interpreters selected as for the route tests.

```sh
python3 -I -B integrations/ncp2-routes/test_export.py
python3 -O -I -B integrations/ncp2-routes/test_export.py
```

The checks recount events by sender and compare every row with the reducer and body transcripts.
They cover all four example topologies, the shortest interval and a 64-step case with 128 routes.
They also challenge missing and mixed sessions, edits, publication failure and a competing writer.
One test changes a decoded actuator output and the corresponding journal entry together.
Agreement with the journal alone can accept this constructed mistake. The additional speed check rejects it.
This test changes decoded data inside the test process. It does not show a failure of transmission or a live failure.
