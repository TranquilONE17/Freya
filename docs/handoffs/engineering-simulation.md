# Freya — Engineering simulation and compute optimization
Owner-approved architecture amendment, 20 December 2026. Implementation/test handoff, not deployed capability.

Read [master handoff](freya-master-build.md) and [peer mesh](peer-compute-mesh.md). Reconcile existing creative/engineering contracts (WP-13), resource management and WP-14–17, without parallel authority, scheduler or roadmap weight inflation. Inspect latest consolidated build before editing.

## Approved direction
- Profile CPU-bound and GPU-bound workloads, identify avoidable serialization, measure throughput, latency, memory and responsiveness before/after. Use bounded pools, backpressure, cancellation, resource reservations, CPU affinity only when proven beneficial, and avoid oversubscription across libraries. Preserve gaming/interactive priority and thermal limits.
- Add optional disabled-by-default engineering simulation adapters behind existing broker, scheduler, task journal, skill registry and artifact/evidence interfaces. Typed job inputs include units, coordinate frames, geometry, materials, boundary conditions, solver/version, tolerances, seeds and budgets; outputs include provenance, convergence, warnings, uncertainty and reproducible artifacts. Never represent approximate simulations as certified engineering.
- Evaluate official upstream PhysX 5 (rigid body/contact), NVIDIA Warp (CPU/GPU numerical kernels), PyBullet and MuJoCo (robotics), Project Chrono (vehicle dynamics), OpenFOAM (CFD), CalculiX (FEA). Prefer minimal complementary adapters; avoid overlapping dependency stacks. Verify current license including binaries, compatibility, integrity and transitive dependencies before enabling. UnhobbleX is a legacy game patch: reference for profiling only, no injection or core dependency.
- Connect blueprint/IFC, photogrammetry, Blender/Unreal asset workflows and Academy using explicit immutable inputs, unit validation, isolated outputs and human-approved promotion. Simulation only; no physical actuation or safety-critical design approval.
- Route jobs to enrolled nodes according to measured capabilities, availability, data permissions and transport overhead. Test independent parallel jobs separately from distributed single-solver execution. Do not assume VRAM pooling or speedups; CPU fallback only if suitable and explicitly reported.
- No paid API, public uploads, unapproved installs, system/service changes, production cutover or private data in Git. Use isolated disposable fixtures, preserve existing work and security controls; continue independent work when hardware/dependencies unavailable.

## Acceptance gates
SIM-01 profile representative existing speech/media/model/creative workloads; record bottlenecks and baseline, no fabricated gains.
SIM-02 bounded parallel execution: cancellation, failure, resource release, restart, correctness parity, responsive desktop, no duplicate results.
SIM-03 typed solver contract: schema/unit validation, input limits, sandbox and denied effects; unavailable backend returns truthful status.
SIM-04 PhysX or PyBullet deterministic simple rigid-body/contact fixture, tolerances and repeatability; evaluate overlap before adding both.
SIM-05 Warp CPU/GPU compare numerical reference and runtime/memory; optional GPU unavailable path.
SIM-06 MuJoCo and Chrono candidate fixtures (simple joint and suspension respectively); compare trusted analytic or published reference; log license and tradeoffs.
SIM-07 OpenFOAM and CalculiX candidate fixtures (simple flow and elastic beam respectively); document mesh convergence, residuals, units and limitations.
SIM-08 artifact round-trip from authorized blueprint/3D input; preserve source, compare outputs and verify rollback, Academy evidence with provenance.
SIM-09 peer scheduling: capability match, contention, offline/revoked node, late result fencing, audit, priority handback; use synthetic data and actual enrolled devices only when authorized. No 5080 dependency for independent tests.
SIM-10 full regression plus isolated actual entry-point smoke tests, performance comparisons, per-adapter evidence (mock vs real), failure/recovery and opt-in rollback.

Sequence: audit and contract first, minimal solver and Warp pilot next, remaining specialist pilots after dependency approval. Record all gates in work/ACCEPTANCE.md and next work list; report exact handoff revision, actual code/tests, measured results, blockers and next checkpoint. No blanket installation approval or acceptance based solely on mocked tests.
