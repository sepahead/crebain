# Changelog

All notable changes to CREBAIN are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project aims to
follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

This project is a research prototype. Capability statuses are tracked in the
README and treated as unverified until measured on target hardware.

## [Unreleased]

### Added

- [Export and check](docs/NATIVE_NCP_SIMULATION.md#export-complete-rows-for-analysis) a complete table from a routed simulation.
  This optional offline reader preserves run, plan, step and source identities. It checks every ordered contribution.
  It also rejects an impossible speed limit flag or a changed actuator output for routed plan version 1.
  The live simulation, message format and historical recordings are unchanged.

### Changed

- Pin the native simulation to `sepahead-ncp-core` `2.0.0-rc.8` at `52716db0f7448b1caf7ddc1bb9ddd788d34f69a0`.
  The Python controller uses the matching `2.0.0rc8` sources. The separate desktop wire did not change.
- Add optional, local NCP 2 routes for named neuron and population counts. Combine the contributions
  before advancing each simulated body. A missing required reply stops further steps.
- The NCP 2 NEST controller now checks its Python SDK against the native Cargo pin.
  The loop check uses the actual Cargo artifacts and verifies opening identities and NEST versions.
  The supported PyNEST versions are 3.10.0 and 3.11.0.

- `src-tauri/crates/ncp-simulation` moves its NCP 2 core pin from `sepahead-ncp-core` `2.0.0` at
  `2e24ef5` (specification revision 4) to `2.0.0-rc.7` at `51de40f4ba00d39da3d9f55898903bb7bde256dd`
  (specification revision 7). `scripts/check-ncp-coherence.sh` accepts exact `=MAJOR.MINOR.PATCH`
  or `=MAJOR.MINOR.PATCH-rc.N` pins for the native NCP 2 core.

### Security

- `src-tauri/Cargo.lock` moves `quinn-udp` from 0.5.14 to 0.5.16 for RUSTSEC-2026-0538 (a receive
  loop that can spin after a truncated datagram on Apple and some BSD targets). Only its version
  and checksum change; cargo 1.91.1 accepts the lock with `--locked`.
- RUSTSEC-2026-0429 (`zip::ZipArchive::extract` and a symlink entry with a large declared size)
  joins the three `zip` advisories that `src-tauri/deny.toml` already ignores: `zip` 7.2.0 reaches
  the graph only through `candle-core` 0.9.2, which never calls `ZipArchive::extract`, and the fix,
  `zip` 9.0.0, has no `candle-core` release that accepts it.
- An exact override raises the lint-only transitive `minimatch` from 10.2.5 to 11.0.1
  (GHSA-g3hv-75wg-m249); it adds `@isaacs/nonrecursive-glob-match` 1.1.0. ESLint runs unchanged.
  `bun.nix` is regenerated, and the Phase 0 baseline records the new digests.
- `src-tauri/Cargo.lock` moves `tokio` from 1.53.1 to 1.54.1 for RUSTSEC-2026-0386
  (`AsyncFd` constructors violate I/O safety). Only tokio's version and checksum change;
  the Phase 0 baseline records the new lockfile digest.
- `happy-dom` moves from ^20.11.1 to ^21.0.4 (GHSA-834v-8h66-3h79, import alias code
  execution) and an exact override raises the lint-only transitive `zod` from 4.4.3 to 4.6.7
  (GHSA-mrhx-c7xc-m3w5). `bun audit` reports no vulnerabilities; the 85 test files pass under
  happy-dom 21.

### Added

- Added an opt-in [routed simulation](docs/NATIVE_NCP_SIMULATION.md#optional-routed-simulation)
  with PyNEST sender IDs, named simulation channels, one writer per kernel or world, and offline replay.
  The existing NCP 2 closed-loop CLI and body contract are unchanged.

- Added `agent-index.json`, a machine-readable index of the gates, generated,
  frozen, and shared artifacts, and ecosystem relations in `AGENTS.md`.
  `scripts/check_agent_index.py` fails when a named path or script is missing, a
  gate identifier repeats, or a machine-specific path appears; `bun run validate`
  runs it through `check:agent-index`.
- Added five accessible figures: the three native sensor models with units and
  worked numbers, checkpointed sibling branches, one tracker cycle with its ellipse
  gate, the drone fixture's shared-exclusion atoms, and the atoms of a degraded
  acoustic sensor against the proved support-change bound. Their text is drawn as
  outlines, so they need no external font or data URL.
- Added a deterministic three-sensor drone study fixture for offline Galadriel
  research. It binds external ENU truth, ordered pre-fusion visual, radar, and
  acoustic symbols, fresh fusion-engine episodes, and complete frozen-prior
  receipts. The checked manifest selects categorical MGW shared-exclusions
  PID2 as primary and PID3 as exploratory. It requires continuous KSG/Ehrlich
  abstention, makes no inferential claim from repeated rows, and cannot grant
  Haldir or plant authority. Two accessible publication diagrams, a
  twenty-lens review, method comparison, evidence ladder, and cross-repository
  checklist document the boundary.
- Added the feature-gated `crebain-ncp-headless` perception runner. `self-check`
  reads no runner configuration and opens no Zenoh session. `validate` checks
  the bounded strict client configuration and opens no Zenoh session. The explicit
  `run` accepts only the strict secure-client configuration posture. It requires
  `NCP_ZENOH_CONFIG` plus a compatible NCP wire-0.8 responder. It validates one
  bounded configuration snapshot and passes that same snapshot to Zenoh. This
  posture does not attest TLS, an ACL, or peer identity.
  It performs a bounded open, 1–4,096 steps, and close lifecycle in a separate
  process. Lifecycle queries accept one reply of at most 1 MiB. The shared
  client retains and verifies the exact server-issued session generation.
  The default `engram/ncp` realm does not establish current Engram compatibility.
  Current Engram native wire 1.0 is incompatible, and no translator or live
  CREBAIN-to-Engram loop exists.
- Added the Engram restricted host embedding. The `engram.host.v1` bridge
  sends bounded readiness and read-only status from an `engramHost=1` frame.
  The document-lifetime latch disables native backend, detection, fusion,
  telemetry, artifact exchange, simulation, scene mutation, and NCP paths.
  Engram continues bounded health challenges and a native-IPC accessibility
  probe after readiness.

### Changed

- Moved the native simulation, its closed loop, and the NEST controller to revision 4 of the NCP 2
  specification: the Rust core `sepahead-ncp-core` 2.0.0 at NCP commit
  `2e24ef5b89feb3f1e4f4972e290201d93e2d0a8d` and the matching Python SDK. Revision 4 binds the responses that name no request to the
  owner's chain, fences earlier sessions of the lockstep profile, and states transcript
  verification exactly; the simulation and the controller need no change.
- Moved the native simulation, its closed loop, and the NEST controller to revision 3 of the NCP 2
  specification: the Rust core `sepahead-ncp-core` 2.0.0 at NCP commit
  `9f58e7a0bebfde8033abad64e07999d77e8b315f` and the matching Python SDK. A request that breaks a rule of
  the world or the controller is now declined: it is kept, it never runs, and the session goes on.
  The owner's `open` response carries a nonce, and a rejection of any request but `open` ends the
  session with the request possibly executed. The host's channels now own their child processes.
- Moved the native simulation from the NCP 1 local SDK (`ncp-local` 1.0.1) to NCP 2: the
  Rust core `sepahead-ncp-core` 2.0.0 at NCP commit `3b51a1b41f729e2a7d9d1978a77e81958e62e8b7`,
  whose transcripts record each request before it is sent.
  `crebain-ncp-simulation` now owns one `crebain.body` world of one to three drones; it rejects
  actions computed from another state and keeps the frozen schedule of sensor dropouts and
  actuator holds. `crebain-ncp-controller` is a reference controller, and `crebain-ncp-loop`
  runs N controllers and K worlds in a closed loop, writes a transcript for each session, and
  checks afterwards that every applied action came from the controller response that the step
  names, computed from the observation that the world reported. The two contracts are exact
  JSON documents in `src-tauri/crates/ncp-simulation/contracts`. The NCP coherence check and its
  self-test now join the NCP 2 pin, and the native guide and its diagram describe the loop.
- Added a NEST controller, `integrations/ncp2-nest-controller`: a spiking network of
  integrate-and-fire populations that flies drones through the same loop, with the optional gate
  `bun run validate:ncp2-nest`. In its runs, one network brought one drone, and three networks
  brought five drones in two worlds, to within 0.03 m of their targets in 600 steps of 20 ms,
  and every transcript passed the check.
- Moved the native body to the released `ncp-local` 1.0.1 SDK at commit
  `99e9adce147fe5bc770d2dcfe5f21cbd2274efeb`, the NCP tag `sdk-v1.0.1`, in its
  manifest, lockfile, README entry, and native guide. The SDK patch release keeps
  every byte on the wire and every public interface and is faster. The two
  construction integrations keep their pinned September SDK sources and evidence.
- Rewrote the agent contract. `AGENTS.md` gains an authority-and-workflow section: agents may
  commit, push, and merge to `main` after the applicable complete gate. `CLAUDE.md` imports it.
- Moved the optional NCP integration from tag `v0.8.0` (wire 0.8) to the
  untagged NCP 1.0.0-rc.1 candidate at commit
  `2819dae3b6338bb1df6d105ebb5b7433936a993d` (wire 1.0, compact contract hash
  `163acc57d8a62b66`) in both Cargo manifests, `Cargo.lock`, `package.json`,
  `bun.lock`, `bun.nix`, and the flake's cargo source hash. `.ncp-consumer` now uses revision rows, and the
  coherence check and its self-test bind exact revisions instead of tags.
- The Galadriel observation and producer-monitor envelopes now use schema 2.0
  with `ncp_version` 1.0. Their shapes are unchanged, and the golden bytes match
  Galadriel byte for byte.
- Active commands now carry an authority lease bound to the session generation:
  the native sanitizer keeps the incoming lease, and the dev browser harness
  copies a bounded lease. Sensor publication and command subscription bind to
  the client's live session.
- The feature-neuron lifecycle (headless `run`, `FeatureNeuronClient::open`)
  now fails closed before any request leaves the peer. Wire 1.0 lifecycle
  mutations need an identity claim, a security profile and digest, operation
  contexts, an authority lease, and receipt verification, which CREBAIN does not
  implement yet, and the pinned `ncp-zenoh` has no production-secure identity
  binding. `self-check` and `validate` report `"lifecycle": "unavailable"`, and
  a compile-time check flags a future pin that adds that binding.
- The `engram.host.v1` handshake still declares the retired extension wire 0.8.
  It carries no NCP traffic and moves only in a coordinated update with Engram's
  copy of the shared vector.

- Moved native detector and Galadriel initialization out of Tauri setup. Their
  explicit states keep diagnostics and non-inference IPC responsive during
  model, configuration, and transport startup.
- Added fail-fast native detector admission. One job and at most 64 MiB of
  admitted frame data can occupy the blocking inference boundary.
- Added single-flight sensor-fusion admission. Concurrent batches now fail
  fast instead of retaining decoded inputs on blocking workers.
- Added schema-specific Zenoh telemetry limits, shared work admission, callback
  panic isolation, and typed subscription ownership across both transports.
- Made scene save and load use one cross-language contract corpus. Current
  schemas fail closed, while supported legacy inputs migrate deterministically.
- Made scene restore transactional. CREBAIN retains the prior cameras, drones,
  assets, splat, selection, and simulation state until the replacement commits.
- Serialized sensor-fusion algorithm maintenance ahead of later measurement
  batches and hardened simulation clocks and numeric input handling.
- Added a responsive desktop layout with bounded side and center rails. The
  minimum window and 200% UI scale remain keyboard-scrollable without panel
  overlap or invisible free-layout tab stops.
- Added an exhaustive tracked-Markdown visual coverage manifest and fail-closed
  verifier. Active technical documents use accessible shared SVGs. Legal,
  frozen, historical, generated, vendored, and machine-consumed records have
  explicit exemptions.
- Corrected the Engram integration README parser bounds. The 128-node,
  32-entry, four-level, and 1,024-character limits belong to Engram's generic
  traversal. CREBAIN accepts a fixed primitive schema and measures the 8 KiB
  limit on the envelope that it normalizes locally.
- Corrected the documented peer-budget threshold to more than 32 expected-peer
  messages in the rolling one-second window, which matches the enforced
  condition.
- Corrected the Engram integration README boundary wording. The local-window
  capability policy is the primary boundary on supported Tauri targets only, and
  the host command probe is an unattested peer report and a diagnostic canary.
- Updated React to 19.2.8, Vite React plugin to 6.0.5, ESLint to 10.8.0,
  Playwright to 1.62.1, and related development tools to compatible releases.
- Updated the direct Rust `base64` dependency to 0.23.0.
- Updated CodeQL to 4.37.5 and OpenSSF Scorecard to 2.4.4 by immutable commit.

### Fixed

- Fixed label overflow and a label drawn over an arrow in four diagrams. The
  steady rotor allocation figure now names generic font fallbacks, moves the
  torque-plateau label off the cap line, and separates the model rows; its PDF is
  rebuilt from the corrected SVG with embedded DejaVu fonts.
- Made the persistent inference runtime own packaged CoreML model discovery,
  loading, warmup, and failure state. An early frame can no longer race a
  separate startup loader into selecting the wrong fallback backend.
- Prevented Three.js resource disposal while an object remains attached after
  failed removal or synchronous reparenting. Suspended drone finalization now
  also reclaims an exact retained physics body.
- Prevented a concurrent Galadriel shutdown from leaving a late startup runtime
  installed or opening a transport after shutdown won.
- Deferred optional Galadriel JSONL file opening to the first active frame. The
  frame pipeline now marks that summary degraded if archive setup fails.
- Prevented normal detector initialization from starting the continuous camera
  loop. Manual detector tests and benchmarks now pause that loop.
- Reconciled ambiguous native subscriptions after declaration errors and
  rejected conflicting topic kinds before a backend can replace ownership.
- Fenced queued native telemetry with exact lifecycle and subscription IDs.
  Late non-camera events and stale unsubscribe calls cannot enter or remove a
  reopened topic.
- Removed duplicate namespace application from the multi-drone ROS launch file.
  Each include now passes one namespace to `single_drone.launch`, and validation
  rejects nested duplicates.
- Failed safely when UI scale storage is unavailable.
- Normalized non-finite UI scale inputs.

### Removed

- Removed inert Rust dependency surfaces.

### Security

- Updated `quinn-proto` to 0.11.19 (RUSTSEC-2026-0338 to -0342), `rustls` to
  0.23.46 (RUSTSEC-2026-0346 to -0349), `rustls-webpki` to 0.103.16
  (RUSTSEC-2026-0382), and `webpki-roots` and `webpki-root-certs` to 1.0.10
  (RUSTSEC-2026-0381 and -0383) in `src-tauri/Cargo.lock`. All updates are
  semver-compatible, and `cargo deny check advisories` passes. The inert vendored
  lock snapshot is unchanged.
- Updated Vite to 8.3.5 and Vitest, `@vitest/ui`, and `@vitest/coverage-istanbul` to
  4.1.12. This fixes GHSA-9jrq-w75r-8gcw, GHSA-rq7h-c2jc-7f22, and GHSA-vfpm-58rq-9qcg
  in Vite, GHSA-698v-4r3x-3vcv, GHSA-r825-w8mm-5pxw, and GHSA-587h-7wmj-h5pm in its
  bundled `launch-editor`, and GHSA-qxg6-89mg-rqv8 and GHSA-xp26-3454-mjgp in
  `@vitest/mocker`. The exact `picomatch` and `postcss` overrides move to 4.0.7 and
  8.5.31, the minimum versions that Vite 8.3.5 accepts. Vite 8.3 no longer installs
  `esbuild`, which the configured `build.minify: 'esbuild'` needs, so `esbuild` 0.27.2,
  the version the lockfile resolved before, is now an exact development dependency.
  `bun audit` reports no
  vulnerabilities; `bun.lock`, `bun.nix`, and the pinned configuration digests are
  regenerated.
- Recorded RUSTSEC-2026-0367, -0368, and -0369 in `src-tauri/deny.toml`. They affect
  `ZipArchive::extract` and `ZipStreamReader::extract` in `zip` 7.2.0, which reaches the
  graph only through `candle-core` 0.9.2. Candle opens archives and writes `.npz` files
  but never calls these functions. The fix is `zip` 9.0.0, and no `candle-core` release
  accepts it. The exceptions end when one does.
- Added an exact `source-map-js` 1.2.2 override. This fixes GHSA-68fv-2mgg-jv7q
  in the postcss, Tailwind CSS, and magicast build toolchain; `bun audit`
  reports no vulnerabilities.
- Bumped the exact `brace-expansion` override from 5.0.9 to 5.0.12. This fixes
  GHSA-qhr7-859c-m2p7, GHSA-6j4f-fj2g-mc7p, and GHSA-q2hr-2g5m-vwhr in the
  eslint and typescript-eslint development toolchain; `bun audit` reports no
  vulnerabilities.

- Updated the `brace-expansion` override to 5.0.9 after the advisory range
  changed to include 5.0.7.
- Added narrow Dependabot limits for incompatible production-vendor,
  TypeScript, Candle, and safetensors upgrades.
- Excluded byte-exact vendor compatibility overlays from Dependabot scans.
- Documented scanner alerts for build-only `rand` and the inert vendored
  `quinn-proto` lock snapshot.

## [0.9.0] - 2026-07-16

Research-only prerelease. This release is a research prototype with no
operational, deployment, vehicle-authority, model-accuracy, or cross-repository
1.0 claim. It has no DOI or Zenodo record; those may be added after review.

Open-source readiness, evidence, and quality hardening.

### Added

- **Exact production renderer-vendor boundary.** Production builds now pin and
  pre-transform Spark 0.1.10, Rapier 0.19.3, and Three 0.182.0, leaving zero
  vendor `fetch` references and guarding Three's remaining local image
  assignment. Spark/Rapier retain digest-bound embedded-byte WebAssembly
  initialization and Spark retains its byte-fed scene path. Three keeps
  product-validated bufferView and canonical PNG/JPEG data-image GLB textures
  on a local `TextureLoader` path while other loader/manifest URI paths fail
  closed. `bun run check:production-vendors` binds package/module/payload/AST
  shapes, adversarial mutations, and the local byte/texture runtimes; the build
  report also records exact vendor-module membership for finalized-chunk checks.
- **Unwired single-reference-instant apply-check observation candidate.** The
  candidate loads one generation-checked coherent health snapshot first. It then
  mints a private plant-monotonic reference instant and computes health ages
  before command receipt age relative to that same instant. The retained
  observation records the command's strict requested-lifetime relation
  (equality is outside), neutral lifecycle state/generation, and all eight
  profile-bound health-age relations from one check. Exact profile or
  command/lifecycle generation mismatch precedes the health load.
  Missing/poisoned/wrong-generation health and health clock regression precede
  command clock regression, followed by health-policy mismatch.
  Success is evidence only and can still contain an expired command, any
  `PlantState` including `Emergency` or `Shutdown`, stale ages, and
  unknown/unavailable health. The result has no direct boolean accessor or
  `From` conversion to `bool` and supplies no aggregate/authorizing verdict,
  permit, authorization token, command content, velocity, action, output
  revocation, safe action, adapter operation, I/O, or runtime wiring, although
  callers can compare its facts. It can become stale immediately and is not a
  write-adjacent atomic transaction. The command carries no `VehicleIdentity`
  or `LocalFrameInstanceIdentity`, so profile/generation equality can compose
  it with health from another declared vehicle/frame instance and supplies no
  HAZ-005/HAZ-013 evidence. The observation is remintable and not content-bound:
  the same retained IDs/TTL can describe copyable commands with different
  velocity, so IDs must never pair it to a command as a checked token. This is
  partial CB-029/CTL-005/HAZ-003/HAZ-006 component evidence only. CTL-003,
  `TEST-PLANT-LOCAL-TTL`, and `TEST-ATOMIC-STATE-STALENESS` remain planned, and
  CREBAIN remains L0.
- **Profile-neutral plant frame conventions.** The dependency-free plant
  package and JavaScript verifier independently evaluate one digest-bound
  32-case m/s corpus for identity, ENU↔NED, and FLU↔FRD velocity-axis
  conventions. Every local↔body route fails with `AttitudeRequired`. The
  shared number encoding is a restricted canonical shortest-round-trip decimal;
  matching-hash underflow/rounding aliases fail closed. The
  component is not connected to admission and does not select a profile or
  prove same frame-instance/origin/datum/body-point identity, or cover attitude,
  yaw/quaternions, points/translation, covariance, Three.js, time, apply-time
  enforcement, or live FCU interpretation.
- **Inactive plant contract-v1 candidate.** The isolated zero-dependency plant
  package now has closed profile/action/frame/unit types, fixed-width nonzero
  identities, distinct producer and plant-local time domains, and fail-closed
  validation for the draft L1 instantaneous velocity and TTL limits. Non-velocity actions,
  wrong version/profile/session/frame/unit, zero or oversized lifetime,
  nonfinite values, and vectors outside the instantaneous speed limits are rejected by stable typed
  reasons. The profile and canonical local frame remain unapproved; there is no
  serializer, ingress, anti-replay state, watchdog, health gate, adapter, or
  action path.
- **Content-identified native detector microbenchmark.** A release-command Rust
  example records bounded single-fixture `DetectorRuntime::detect` samples,
  nearest-rank latency summaries, a separately scoped evidence-loop wall time,
  model/fixture digests, the recorded ONNX Runtime loading mode, a digest for an
  explicitly configured Linux `ORT_DYLIB_PATH`, forced
  MLX-profiling/TensorRT-cache controls, and an optional p95 gate bound to a
  caller-supplied trusted baseline digest. Reports redact local paths and
  environment values, refuse overwrite, preserve a failing comparison, and
  carry their claim/sensitivity limits. The harness has logic tests but no
  repository-approved model, target run, baseline, threshold, or numeric
  result.
- **Serialized Tauri IPC negative-boundary coverage.** The production command
  handler is now reusable with Tauri's mock runtime, so tests pass JSON invoke
  requests through the real handler dispatch and argument deserializer instead
  of calling command functions directly. The suite covers scene traversal,
  outside-root, extension, missing, malformed, invalid-UTF-8, and 10 MiB limits;
  detector and fusion type/range rejection before runtime use; and every
  topic-bearing transport command rejecting invalid ROS names before connection
  lookup. Transport subscription handlers are runtime-generic solely so the
  same production handler list can be exercised; their product behavior and
  registered surface are unchanged.
- **Non-consuming retained plant snapshot mechanics.** The isolated plant
  foundation can atomically replace one whole `Arc`-backed value together with
  a caller-supplied lifecycle generation and exact per-register sequence.
  Repeated loads do not consume or deep-clone the value; previously loaded
  handles keep their prior allocation after replacement; poisoning, closure,
  and counter exhaustion fail closed; and concurrency/adversarial-destructor
  tests cover coherent commits. This generic API remains disconnected storage
  mechanics and by itself does not prevent interior mutation exposed by `T` or
  validate generation freshness/order.
- **Inactive typed vehicle-health snapshot contract.** The canonical kernel
  health path now validates a closed immutable in-memory report against an
  exact candidate profile, vehicle/source/stream-epoch identity, runtime
  generation, local-frame instance, source sequence that is strictly increasing
  within one publisher instance,
  local frame, SI units, plant-local observation times, finite vectors, and
  bounded battery fraction. Its sealed channel retains coherent state and
  exposes exact ages without a healthy/safe verdict. Source identities are
  declared rather than authenticated; no FCU collector, approved freshness
  policy, durable exclusive epoch/channel ownership, authorizing
  immediately-before-write consumer/governor, failsafe, or adapter exists. This is
  partial CB-030/CTL-005/HAZ-006 component evidence only.
- **Inactive profile-bound captured-read health-age classifier.** A separate
  dependency-free component consumes one coherent observed health commit,
  rejects zero limits and exact-profile mismatch, and compares receipt plus all
  seven observation ages against named exclusive limits. Only an age strictly
  below its limit is within it; equality is outside. The assessment keeps the
  exact observation and policy together and exposes no boolean or aggregate
  fresh/healthy/safe/eligible/authorized result. Limits are caller-proposed and
  unapproved, recent unknown/unavailable state remains non-nominal, the draft
  ODD's inclusive `<=200 ms` position/velocity condition is not implemented,
  and the classifier itself reads no clock. The separate apply-check observation
  still provides no active-monitor integration, authorizing
  immediately-before-write governor, or adapter.
  HAZ-006 and CTL-005 remain partial and CREBAIN remains L0.
- **Inactive safe-action situation-dispatch candidate.** A separate plant-side
  vocabulary distinguishes output inhibit, profile-defined physical Hold,
  controlled Land, RTL, and guarded ground-disarm requests from untrusted
  command ingress. Candidate policies copy borrowed rows into a fixed 255-slot
  table without heap allocation and bind it to an exact `ProfileIdentity`; zero
  situation codes, empty/oversized/duplicate proposals, profile mismatch, and
  unmapped codes fail without a default. The opaque code is caller-asserted,
  the profile identity does not content-bind the supplied rows, and there is no
  state/trigger classifier, health or time input, action conversion, runtime
  consumer or deadline-monitor coupling, governor, adapter, or FCU effect. This is partial
  structural CB-028 mechanics only; CTL-007 remains planned and HAZ-007 open.
- **Unwired receipt-anchored active command deadline monitor candidate.** A
  validated command can mint a ticket whose immutable deadline is exactly its
  opaque plant receipt time plus a nonzero caller-proposed local TTL no greater
  than the requested TTL. The ticket itself is non-cloneable, but the copyable
  candidate can mint another, so ownership is per monitor rather than global
  admission. One named worker owns one active slot and no queue. A replacement
  must carry the same exact profile, session, and generation with a strictly
  greater sequence; current clock/deadline failure wins before replacement,
  shutdown, or a caller-reported generation mismatch, and a newer sequence with
  an older receipt terminalizes the monitor. Exact/late deadline detection,
  poison, worker panic, shutdown, and reported mismatch produce sticky terminal
  evidence; synchronization failure omits an exact active-key claim. Worker-start
  failure retains the initial key and any precomputed terminal reason. The component is unwired and does not
  authenticate admission, autonomously observe lifecycle rotation, revoke an
  output, select/apply a safe action, qualify suspend behavior, reserve scheduler
  capacity, or prove wake/effect latency. CB-027 and HAZ-003 remain partial;
  CTL-003 and `TEST-PLANT-LOCAL-TTL` remain planned.
- **Passive plant-local monotonic expiry mechanics.** The isolated zero-dependency
  plant foundation can classify one immutable, generation-bound local interval;
  zero TTL or an unrepresentable deadline, clock regression, generation rotation, and the
  exact deadline fail closed. It has no command payload, refresh, timer,
  safe-action selection, adapter hook, or I/O and is not an active watchdog.
- **Opt-in Galadriel live evidence producer.** A binary compiled with the
  off-by-default `ncp` feature can, only when
  `CREBAIN_GALADRIEL_ENABLE=1` and an explicit key-safe
  `CREBAIN_GALADRIEL_EPOCH` is supplied, start a managed producer that writes frozen
  sidecar and producer-monitor envelopes to the exact `galadriel-pid` and
  `galadriel-monitor` named-perception keys. Enabled startup fails closed on a
  missing/malformed epoch, strict canonical registry mismatch, conflicting
  immutable content-identifier or projection-algorithm-version digests,
  selected frame/context mismatch, actual
  effective-fusion-config digest mismatch, actual running-executable digest
  mismatch, malformed queue/heartbeat policy, or secure-mode Zenoh open error.
  Fusion processing now builds one deterministic frozen-prior ledger with
  explicit outcomes/misses/frame summaries. Active initialization is a
  readiness-only check over the startup-loaded immutable config; later config
  calls cannot replace that engine. Strict exact-time/channel-monotonic rules
  prevent duplicate, out-of-order, or mixed-old inputs from claiming v1, while
  bounded renderer/native admission preserves the newest inputs and reports
  malformed, buffer, registry-trim, and active-track-capacity loss as sticky
  degraded/truncated frame state. Position, velocity, covariance, metadata,
  string, batch, and live-track limits bound filter work; sparse finite-edge
  assignment and an all-infinite short circuit bound component behavior. Four
  bounded drop-new lanes expose loss, sticky degradation, periodic heartbeats,
  five-second put bounds, and finite task shutdown. Active JSONL copies use a separate capacity-16 drop-new
  archive worker. The first active frame opens a configured sink under the frame
  pipeline. Batches are validated and serialized before writing. Admission or
  writer failure degrades the epoch, and writer failure stops that worker. A
  blocked writer can outlive its two-second shutdown wait. Common projection is
  identity-only: the source frame
  must already equal the registry's canonical ENU frame and the transform chain
  must be empty. Component tests pin codecs/routes, ordering, drops, degradation,
  heartbeat admission, sequence exhaustion, and task ownership. They do not
  prove TLS/mTLS identities, ACLs, a deployed Galadriel tap/assembler, receiver
  delivery/deadlines, router/receiver payload limits, combined-load timing,
  calibration, PID actuation, or authority. Numeric upstream/cluster loss is not
  yet carried by the frozen wire summary. Default release artifacts still omit
  the `ncp` feature. All default and NCP Rust package acceptance scripts now use
  the locked dependency graph.
- **Galadriel-oriented local innovation JSONL.** `update_track` can emit a minimal
  observation after an associated measurement actually corrects a Kalman-family
  filter (`FusionConfig.emit_innovations`). `CREBAIN_PID_JSONL=<trusted-path>`
  enables best-effort local JSONL append at fusion initialization. Repository
  tests cover local serialization/parsing and basic NIS consistency; they do not
  claim live Galadriel correlation, PID actuation, NCP, ACL, or versioned-stream
  interoperability. This local sink remains separate from the new live producer.
  Track birth and skipped updates emit nothing; Particle and IMM are excluded
  because they have no single compatible innovation covariance. Without an
  active producer, the blocking fusion job still waits for synchronous local
  append/flush after releasing the fusion lock.

### Removed
- **Production-unreachable inference prototypes.** Removed the unrendered browser
  camera-feed/worker detector chain, its browser ONNX and placeholder Moondream
  implementations, exclusive tests and benchmark workflow, unused React hooks,
  `comlink`/`onnxruntime-web`, and unbuilt Swift CoreML packages. The active
  Tauri `useDetectionLoop` path and native CoreML/ONNX backends remain.

### Fixed
- **NCP action timeout warnings omit external session identifiers.** The timeout
  warning records only the stop/abort condition, so a caller-provided identifier
  is not copied into that log entry.
- **Patch-level Rust lock maintenance.** Updated `anyhow` to 1.0.103, `memmap2`
  to 0.9.11, `rand` 0.8 to 0.8.6, and `rand` 0.9 to 0.9.3. A fresh audit reports
  no vulnerability advisories, while still reporting the transitive `glib`
  0.18 and `rand` 0.7.3 unsoundness warnings inherited through Tauri's GTK3 and
  legacy `phf` chains; neither has an in-chain patch available without an
  upstream dependency migration, so both remain tracked rather than hidden.
- **Declared Rust MSRV matches the locked graph.** The manifest and contributor
  guide now require Rust 1.89 because the existing locked `nalgebra`/`wide`
  dependency path no longer compiles on 1.88; development and CI remain pinned
  to 1.91.1.
- **Native provider identities no longer survive failed registration.** Generic
  ONNX TensorRT/CUDA/CoreML attempts now require execution-provider
  registration to succeed before assigning that provider label, while retaining
  ordered fallback to the next provider or CPU. The label records selected
  session configuration, not exclusive accelerator graph placement. Exact
  CoreML benchmark initialization is serialized against normal singleton
  initialization so a concurrent different model cannot win unnoticed.
- **Passive inference diagnostics no longer wait behind backend initialization.**
  Runtime snapshots use a nonblocking lock attempt and report an explicit
  `busy` state while provider discovery, model loading, or warmup owns the
  runtime state. A deterministic barrier test covers the initialization race.
- **Local lateral control now follows the documented +Z-forward/+X-right body
  frame.** Positive logical roll is a right bank, the FL/FR/RL/RR motor fields
  now match their physical rotor positions and diagonal spin pairs, and attitude
  feedback uses the same sign convention. Motion-level regressions prove that a
  right-bank target accelerates toward local +X and that hands-off lateral
  braking reduces +X drift instead of reinforcing it.
- **Unit-correct "lowest-noise" selection across modalities.** The birth-representative
  and first-update orderings summed each measurement's raw covariance triple, comparing
  radar's `[m², rad², rad²]` against Cartesian `[m², m², m²]` — radar's tiny rad² terms
  made it look near-noiseless and win seeding/linearization slots over genuinely tighter
  sensors. Both sites now compare the **Cartesian R trace**. And the degenerate-geometry
  fallback in `measurement_r_cartesian` (singular polar Jacobian at/near the origin) no
  longer installs the raw polar diagonal as Cartesian — it falls back to isotropic range
  variance with a warning. Regression tests cover both (a 100 m radar with tight angular
  variances must lose the seed to a 0.5 m² visual; an origin radar return gets isotropic
  m² fallback).
- **Multi-second dropouts are now fully integrated by prediction.** The predict step
  clamped `dt` to 1 s while advancing the clock by the whole gap, so a 5 s dropout moved
  the state only 1 s with no covariance inflation for the remainder — the next
  association then gated against a mis-timed, overconfident prior (a real re-acquisition
  hazard after 1–2 s occlusions). Prediction now integrates the whole gap in ≤1 s
  substeps (exactly equivalent for ≤1 s gaps; the CV transition composes exactly and Q
  accumulates per substep), capped at 60 s — beyond which a coasting track's covariance
  has inflated toward the divergence gate anyway, and the cap bounds work under
  wall-clock jumps. Regression test: one 2 s dropout and two explicit 1 s coasts produce
  identical post-gap state and covariance.
- **Skipped updates no longer count as track hits.** A frame whose every associated
  measurement update was skipped (non-positive-definite innovation covariance) previously
  still refreshed `last_update_ms`, reset `missed_detections`, and boosted confidence — a
  track could stay Confirmed on "hits" that never corrected its state. `update_track` now
  withholds hit credit and the frame registers as a miss in the lifecycle pass.
- **`clear()` resets the predict clock** (`last_predict_ms`): a stale value made any
  post-clear replay whose timestamps were at or before the old wall-clock see `dt = 0` on
  every frame — no prediction, frozen covariances, mis-sized gates — until timestamps
  caught up. Regression test replays an earlier-timestamp stream after a clear.
- **Scene and asset restoration is bounded and completion-aware.** Browser and
  native scene reads enforce the 10 MiB ceiling before parsing, migration precedes
  strict schema validation, native saves replace atomically, and restore now
  cancels stale work; any ordinary nested failure rolls back all partial objects
  and applied UI settings, leaves physics paused, and cannot let an older
  generation clear or commit newer work. Splat, self-contained GLB,
  embedded texture, aggregate-scene, and floor-image byte/pixel/time budgets are
  enforced during streaming and parsing. Direct dropped string sources and
  restored sources now share the same explicit relative/HTTPS/HTTP-loopback,
  credential, control-character, and supported-format policy before any fetch.
- **ROS camera boundaries are consistent across native rosbridge and Zenoh
  transports.** Camera subscriptions carry an explicit raw/compressed schema,
  validate bounded base64/CDR data and CameraInfo matrices, and inspect PNG/JPEG
  headers. Native ingress uses one process-wide 384 MiB weighted drop-new
  envelope, readiness events carry only canonical nonzero-u64 decimal strings
  for the delivery ID, subscription ID, and lifecycle generation, and one frame per topic is pulled and
  acknowledged without releasing its immutable permit early. The renderer
  serializes each full pull/listener/acknowledgement cycle and retains at most
  one prevalidated small descriptor pending without pulling it early.
  Event-listener registration and native declaration share one 12-second setup
  bound with late-handle cleanup; 10/8/4-second
  pull/listener/acknowledgement deadlines fit inside the 30-second monotonic
  native delivery lease. Lost readiness or acknowledgement expires atomically
  and triggers bounded exact undeclaration; a cleanup failure retains
  quarantine for explicit retry, and lifecycle rotation or reopen fences stale
  cleanup. Non-settling listeners are quarantined without removing healthy
  peers, and failed/stale setup, malformed readiness, late/duplicate
  acknowledgement, and explicit reopen use exact identities and fail closed. A
  proven unsubscribe or lifecycle rotation releases an untaken matching frame,
  while an in-flight frame remains reserved until exact acknowledgement or
  expiry. Browser decoding is latest-pending and single-flight with generation
  fencing and a two-worker stale/current bound. The former renderer/native
  Gazebo mutation surfaces, fixed bundled drone model, and unsafe XML bypass are
  removed; ROS launch/service files remain reference definitions rather than product
  commands.
- **The optional NCP action receiver now enforces fail-safe output continuously.**
  Wire-valid commands feed a bounded 50 Hz `CommandPlant`; sequence, TTL, horizon,
  unit, and speed failures HOLD at zero, and stop/close emits a final HOLD. The
  feature and Tauri commands remain off/unregistered, so this is not a live
  product loop.
- **Optional NCP boundaries now fail closed on the published wire-0.8 contract.**
  The native bridge caps command payloads, retains only bounded actuator data,
  latches a minimal raw ESTOP, serializes start/open/close per session, drops
  dedicated subscriber handles, and delegates lifecycle reply validation to the
  SDK's typed `ZenohNcpClient`. The Vite-dev harness validates complete active
  frames, preserves additive modes without granting them actuation authority,
  isolates sequence/deadline state per drone, derives motion from local elapsed
  time, applies HOLD on malformed calls, and clears buffered freshness on reset.

### Changed
- **Re-pinned NCP to `v0.8.0` and adopted stream/source identity plus session
  fencing.** Cargo and npm manifests and lockfiles resolve the immutable release;
  post-open frames carry their own stream position, correlation-only source
  identity, session ID, and server-issued generation. The development ingress and
  native adapter validate those wire-0.8 identities through the canonical SDK.
- **Historical NCP 0.7 repin:** re-pinned to `v0.7.1` and adopted the complete
  typed reply contract.
  The `v0.7.1` SDK is a wire-identical patch over `v0.7.0`; Cargo and npm
  manifests plus both lockfiles now resolve the immutable patch release
  commit. Native lifecycle RPCs use `ZenohNcpClient`, typed/versioned error frames
  are bound to request and session identity, forward enum values stay lossless but
  cannot actuate, and the TypeScript guard delegates complete message validation
  to the canonical SDK. Wire `0.6` peers are rejected fail closed.
- **SPD covariance solves use Cholesky instead of explicit inversion** at the six
  innovation/association sites (KF, EKF, UKF gains; IMM likelihoods; association gate;
  measurement clustering): cheaper, better conditioned, and failure is a principled
  positive-definiteness guard rather than a hard-singularity-only one. The
  polar→Cartesian Jacobian inverse (non-SPD) correctly keeps `try_inverse`.

- **Re-pinned NCP to `v0.6.0` (wire `0.5` → `0.6`, the enforcement cut) and adopted
  the SDK's version/boundary/safety helpers.** Wire 0.6 is a semantic break with an
  unchanged serialization (`CONTRACT_HASH` still `24e8e6e31e1dec8a`): every success
  and data-plane message must carry a compatible `ncp_version` (v0.6 error replies
  remain unversioned), and `sensor_frame`/`command_frame` must stamp `seq >= 1` (the
  `seq == 0` escape hatch is gone). Bumped `ncp-core`/
  `ncp-zenoh` (Cargo.toml + Cargo.lock) and the npm dependency (package.json +
  bun.lock), and **renamed the npm scope `@sepehrmn/ncp` → `@sepahead/ncp`** to
  complete the org rename (all `src/**` imports updated).
  - `src/neuro/versionGuard.ts` now delegates to the SDK's `checkVersion`
    (major/minor compatibility, shared with every peer) instead of a bespoke exact
    string compare, and applies the SDK's `assertScientificBoundary` to inbound
    replies — CREBAIN now refuses a frame claiming calibrated / non-simulation
    status (it previously never enforced the boundary). New vitest coverage for the
    0.5-rejected and boundary-violation cases; the `NCP_VERSION` pin assertion → `0.6`.
  - The DEV-only `__ncpDrone` bridge (`useDroneController.ts`) now delegates its
    safety-critical decision to the SDK's `ActionBuffer` — `seq >= 1` discipline,
    the `ttl_ms` deadline, the active-mode allowlist, and a **latching ESTOP**
    (with an explicit `reset()`) — keeping only CREBAIN's kinematic velocity/dt
    clamps and altitude floor on top.
  - The native Rust command tap (`src-tauri/src/ncp/mod.rs`) now accepts frames
    through `ncp_core::decode_validated`, dropping a version-less / incompatible /
    unstamped non-ESTOP frame with a diagnostic instead of actuating on it. A
    recognizable ESTOP deliberately latches first and is reduced to a minimal
    payload.
  - Native connection now defaults to the SDK's secure config path:
    `NCP_ZENOH_CONFIG` is required or connect fails closed. An explicit
    `quiet_development` mode remains available for unauthenticated local work;
    loading either config is not proof that deployment TLS/ACL policy is sound.

- Re-pinned NCP to `v0.5.0` (wire `0.4` -> `0.5`, the stable-wire cut: the command/sim `mode` strings are now proto enums (`Mode`/`SimMode`), `CONTRACT_HASH` recomputed). Bumped `ncp-core`/`ncp-zenoh` (Cargo.toml + Cargo.lock) and `@sepehrmn/ncp` (package.json + bun.lock); the reply-`ncp_version` guard now speaks `0.5`.

- Re-pinned NCP to `v0.4.0` (wire `0.3` -> `0.4`, the decoupling+robustness release: consumer-neutral proto package, advisory contract handshake, additive-is-non-breaking). The reply-`ncp_version` guard now speaks `0.4`; feature compilation, clippy, and local neuro contract tests passed (no live Engram loop was claimed).

- Re-pinned NCP to `v0.3.0` (wire `0.2` → `0.3`): the symmetric contract-hash
  handshake. Bumped `ncp-core`/`ncp-zenoh` (Cargo.toml + Cargo.lock) and
  `@sepehrmn/ncp` (package.json + bun.lock), and the reply-`ncp_version` guard now
  speaks `0.3` (`@sepehrmn/ncp` exports `NCP_VERSION = "0.3"`). A `0.2` NCP peer is
  now fail-closed rejected.
- Renamed the Rust crate `app` → `crebain` (lib `crebain_lib`).
- Replaced `lazy_static` with `std::sync::LazyLock`; made rosbridge mutex locking
  panic/poison tolerant.
- Began decomposing `CrebainViewer` (extracted `HeaderBar` and `DetectionPanel`);
  added a typed three.js traversal/disposal helper and removed duplicated logic.
- Corrected repository URLs and metadata; fixed the stale `index.html` title.
- Bumped `rustls-webpki` to a patched release.

### Added

- Sensor fusion — **sliding-window M-of-N track confirmation** (default 3-of-5) plus a
  position-covariance-volume deletion guard, replacing the prior age-based confirmation
  and consecutive-miss-only deletion. Each track carries a `hit_history` bitmask of its
  last `N` association opportunities; new `FusionConfig` fields `confirmation_window`
  (N) and `max_position_cov_volume` are `#[serde(default)]` so existing configs
  deserialize unchanged. `max_missed_detections` is now interpreted as misses *within
  the window* (must be ≤ `confirmation_window`).
- Sensor fusion — **CV + Coordinated-Turn IMM**: the IMM's second mode is now a real
  coordinated-turn model (fixed turn-rate magnitude `OMEGA_CT ≈ 0.3 rad/s`, degenerating
  exactly to constant-velocity below a small `|ω·dt|` guard), replacing the prior
  two-constant-velocity bank, so the filter tracks turning targets with lower position
  error. Both IMM modes now apply the same per-measurement `R` for scoring and update.
- ESLint (typescript-eslint type-checked + react-hooks) and Prettier, wired into
  `bun run validate`; `.editorconfig`.
- Frontend coverage via `@vitest/coverage-istanbul` with regression-ratchet
  thresholds; an initial-bundle size budget guard (`bun run check:bundle`).
- `rust-toolchain.toml` pinning the toolchain; enforced `cargo fmt` and the
  `clippy::undocumented_unsafe_blocks` lint.
- AppHandle-backed IPC integration tests (Tauri mock runtime) and a
  constant-velocity fusion tracking scenario; render smoke tests for the viewer
  panels.
- CI hardening (least-privilege permissions, concurrency, rust-cache, bundle and
  coverage gates) plus new workflows: CodeQL, OpenSSF Scorecard, supply-chain
  audit (cargo-deny + bun audit), tag-triggered Tauri release, Nix flake check,
  and ROS-definition validation.
- Supply-chain policy via `src-tauri/deny.toml` (advisories/licenses/bans/
  sources), enforced in CI. Dependabot opens weekly grouped update PRs for Bun,
  Cargo, and GitHub Actions; human review and supply-chain gates remain required
  before merge.
- Governance: `CODEOWNERS`, structured issue forms, `SUPPORT.md`, `CHANGELOG.md`,
  `CITATION.cff`, and a committed `flake.lock`.
- NCP TypeScript peer (`src/neuro`): local contract tests for the re-exported
  `@sepahead/ncp` surface and a thin `guardReplyVersion` transport wrapper. On the
  current wire it applies the SDK's compatibility rule plus scientific-boundary
  checks before a success reply reaches `NeuroSimClient`. The directory remains
  unimported by the product runtime.
- NCP native bridge: feature-gated tests cover the pinned SDK compatibility rule,
  malformed/kind-mismatched control replies, required result fields, and session
  identity. Incompatible or malformed replies are rejected rather than coerced.
- `docs/SENSOR_FUSION.md`: a full sensor-fusion design reference (estimation math,
  the per-modality coordinate/covariance contract, data association and gating,
  multi-sensor fusion semantics, track lifecycle, tuning, validation metrics, and
  known limitations), with an expanded and corrected README section.

### Fixed

- **Transport events could never reach the frontend.** Generated event names used
  `.` and `%XX` escapes, which Tauri 2 rejects (`IllegalEventName`) on every emit;
  the scheme is now `crebain:transport:` + `_XX` hex escaping on both the Rust and
  TypeScript sides.
- **CDR encapsulation endianness.** Decoders read the endianness flag from byte 0
  instead of byte 1 of the RTPS representation identifier (byte-swapping every real
  little-endian ROS 2 message); encoders emitted an invalid identifier. Both now
  follow the spec (`[0x00, 0x01, 0x00, 0x00]` for CDR_LE).
- **Sensor fusion:** true per-frame association-opportunity counting for M-of-N
  window deletion (intermittent clutter tracks are now deleted); radar measurement
  clustering uses Jacobian-converted Cartesian covariances; non-increasing
  timestamps no longer trigger phantom predictions; measurement covariances must be
  strictly positive and radar ranges non-negative; class-gated assignment with
  track class refresh; EKF polar Jacobian clamped at the origin.
- **CoreML FFI:** autorelease pools around init/detect (long-lived worker threads
  no longer accumulate autoreleased ObjC objects); nil-checks on `VNCoreMLRequest`;
  failed model init is no longer cached forever, so model-path fallbacks work.
- **MLX:** BatchNorm now runs in inference mode (it was mutating running stats on
  every frame); BF16 weights convert instead of being silently dropped.
- **ROS bridge (TS):** reconnect no longer leaks sockets or clobbers live
  connections; pending service calls reject on close; ImageBitmaps are closed
  (previously leaked ~30/s per camera); TF cache is indexed by header stamps so
  sim-time lookups work; guidance controller no longer commands from the origin
  after a config change, separates measured from commanded velocity for the D-term,
  and clamps dt after outages.
- **Rust transport:** rosbridge disconnect actually closes the socket and aborts
  its tasks (previous Arc-cycle leaked them); zenoh disconnect closes the session
  and operations are gated on connection state; transport commands time out instead
  of blocking the command surface forever; fusion IPC recovers from lock poisoning.
- **Physics:** Rapier user forces are reset each step (they accumulated unboundedly,
  causing runaway acceleration); rotor torque was scaled by thrust twice; disarmed
  drones now fall instead of freezing mid-air; all PID integrals are clamped and
  reset on disarm.
- **Detection (browser):** worker messages are serialized (concurrent `detect`
  threw "Session already started"); ONNX sessions are released on dispose; the 5+C
  output layout read class scores off by one; NMS is per-class; scenario-fixture
  camera yaws were inverted (the expected triangulation point was behind both
  cameras) and the cheirality gate now rejects both-behind intersections.
- **Keyboard collisions:** `P` toggled the performance panel *and* splat
  performance mode (with a full splat reload) — splat mode moved to `M`; object
  Z-rotation moved off `U`/`O` (fusion panel / file-open); viewer navigation and
  `R` are suppressed while a drone is selected.
- **Interception:** PARALLEL intercepts now close the along-track gap instead of
  hanging missions; lead-pursuit guards a division by zero.
- **Scene files:** version migration runs before strict validation (older saves
  were rejected before migration could run).
- Licensing metadata unified to `MIT OR Apache-2.0` (package.json said MIT-only,
  ros/package.xml said Proprietary, flake.nix said MIT-only); `nix build` no longer
  references a nonexistent `zig-detector` component and installs the correct
  binary; the version-coherence guard now also checks `tauri.conf.json` and runs on
  tag pushes; CI pins the Rust toolchain from `rust-toolchain.toml`.
- **Sensor fusion — radar/lidar coordinate frame.** Radar measurements are now kept
  in native polar `[range, azimuth, elevation]` end-to-end (consumed by the EKF
  polar model), and lidar is treated as a Cartesian centroid. Previously the
  TypeScript bridge converted both to Cartesian while the Rust core re-interpreted
  them as polar — a double conversion that corrupted every radar and lidar track on
  the default EKF path. Radar measurement noise is now specified in polar units.
- **Sensor fusion — covariance numerical stability.** The KF and EKF covariance
  updates use the Joseph stabilized form `(I−KH)P(I−KH)ᵀ + KRKᵀ`, and the UKF
  symmetrizes its covariance after each update, keeping `P` symmetric and
  positive-semidefinite under round-off (preventing the UKF Cholesky failures the
  diagonal fallback was masking).
- **Sensor fusion — ROS timestamp deserialization.** Per-measurement `timestamp_ms`
  is rounded to an integer at the bridge; a sub-millisecond ROS nanosecond remainder
  (the common case) previously produced a fractional value that failed `u64`
  deserialization and rejected the entire fusion batch.
- **Sensor fusion — IMM likelihood normalizer** corrected to the 3-D
  multivariate-Gaussian form `√((2π)³·det S)` (was the 1-D form).
- **Sensor fusion — coasting velocity spike.** The browser multi-camera tracker now
  records the predicted position during coasting, so velocity on re-acquisition is no
  longer inflated by dividing a multi-frame displacement by a single-frame `dt`.
- **Sensor fusion — χ²-calibrated association gate.** Association now gates on the
  squared Mahalanobis distance against a χ²(3) threshold (default `11.345` ≈ 99 %
  gate) instead of a non-squared distance versus a magic `10.0`; the singular-
  covariance fallback is squared and normalized to the same scale. Defaults updated
  across the Rust core and the TS config sites.
- **Sensor fusion — track-birth velocity prior.** A track born from a single
  position-only measurement now seeds a wide velocity prior (σ_v ≈ 20 m/s, Bar-Shalom
  single-point initiation) instead of an over-confident σ_v ≈ 3 m/s. Previously a
  genuinely moving target could fall outside the (correctly tightened) χ²(3) gate on
  its second frame and fragment into a duplicate track.
- **Sensor fusion — radar association frame consistency.** The association gate now
  expresses radar's polar measurement noise in the Cartesian gate frame via the
  polar→Cartesian Jacobian (`R_cart = J⁻¹ R J⁻ᵀ`) rather than adding polar
  `[m², rad², rad²]` directly to a Cartesian position covariance, which had badly
  under-estimated cross-range uncertainty (an angular σ at range R spans ≈ R·σ).
- **Sensor fusion — unified threat formula.** `calculate_threat_level` (Rust) and
  `getThreatLevel` (TS) now share one graduated 1–4 formula over a shared label
  mapping (`map_to_detection_class` mirrors `mapToDetectionClass`): drone threat
  graduates 2 → 3 → 4 with confidence and unknowns escalate to 3 above 0.7
  confidence, removing the engines' prior divergence in both the formula and the
  label bucketing.
- **Docs.** Corrected the README threat-level scale (1–4, no level 0), the track
  state-machine transitions (to match the Rust implementation), and the association
  threshold description (a unitless Mahalanobis distance, not meters).

### Removed

- Unused `core-graphics` and `core-foundation` Rust dependencies.

## [0.4.0] - 2026-06-13

Stabilization baseline.

### Added

- Backend IPC and transport boundary hardening: native detection ingress, scene
  path/JSON validation and schema migration, sensor-fusion config/measurement
  validation, ROSBridge graph/service validation, and Zenoh CDR/topic/payload
  validation.
- Experimental MLX YOLOv8 safetensors forward pass (opt-in) with DFL
  postprocessing; rosbridge WebSocket fallback transport.
- Release-readiness artifacts: acceptance matrix, model contracts, manual smoke
  checklist, release evidence log, and the security threat model.

## 0.3.0 - 2025

- Sensor fusion engine (KF/EKF/UKF/PF/IMM), guidance controller, and interception
  system; ROS/Gazebo and Zenoh transport paths.

## 0.2.0 - 2025

- Multi-camera surveillance, ML detection pipeline with platform-native backends,
  and drone physics simulation.

## 0.1.0 - 2025

- Initial Tauri + React + Three.js prototype with Gaussian Splatting scene
  rendering.

[Unreleased]: https://github.com/sepahead/crebain/compare/v0.9.0...HEAD
[0.9.0]: https://github.com/sepahead/crebain/releases/tag/v0.9.0
[0.4.0]: https://github.com/sepahead/crebain/commit/8ceea521b452df6cbd3b16f04fd244c79b08f1d0
