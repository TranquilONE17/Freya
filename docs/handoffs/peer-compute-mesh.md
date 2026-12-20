# Freya Foundation 2.0 — reciprocal compute mesh
**Owner-approved architectural direction, 20 December 2026. Implementation and acceptance handoff; not a claim of deployed functionality.**
Read alongside [the master build handoff](freya-master-build.md). This updates existing distributed-compute requirements, not the rest of the roadmap.

## Architectural decision
Every Freya compute node shall implement the ability to request, offer, execute and coordinate authorized computational work. Local policy or hardware capability may disable particular roles. There is no permanent main-PC compute controller. A node may be a consumer, provider and coordinator at the same time, for different tasks. For any given task there is one authoritative task owner and one valid coordinator lease/generation at a time. Compute coordination can move between eligible peers; account authority, personal identity, memory, durable effects and permissions do not move with it. A hardware-only node is not automatically a Freya identity or an account principal.

- Example: A requests B and C for model inference; B concurrently requests A for a separate allowed job. C can originate its own permitted compute request. A goes offline: tasks owned by B/C that do not require A continue. A's unavailable authoritative tasks wait, recover from an agreed checkpoint, or are reassigned only under an explicitly authorized and fenced recovery contract. Do not assume every job can live-migrate.
- Separate Freya identities discover and voluntarily exchange compute under bilateral grants; no implicit identity, data, credentials, tools or policy sharing. Discovery is automatic; enrollment/sharing are opt-in. No public sharing by default.
- Lightweight workers may coordinate bounded pure-compute plans under a signed delegation or originate requests through an authenticated permitted principal. They cannot create human approvals, call unrelated capabilities, expand grants, access Core data, or dispatch arbitrary host commands.
- Keep private-only workloads entirely local. Approved remote computation exposes data to the executing peer; encryption in transit does not alter that. Don't forward private memory or context by default.
- Existing Core, typed contracts, scheduler, resource manager, journal, broker, client interfaces, local-first model routing and independent federation remain. Extend them rather than introducing a second scheduler or database. Compute mesh is not consensus for personal memory or a global shared filesystem.

## Requirements reconciliation
The older draft [worker-node proposal (PR #55)](https://github.com/TranquilONE17/Freya/pull/55), head 4ebecac6b40a92f6550b2d593594d5cf4ccf11e1, distinguishes hardware-only workers from independent Freya peers (NEW-DB), limits workers to main-PC assignments (NEW-DI), excludes split inference until separately decided (NEW-DE) and defaults to background model roles (NEW-DK).
Amend the compute-only portions of NEW-DB/DI to allow reciprocal requests and delegated coordination; preserve human authority constraints, key binding, enrollment, opt-in roles, revocation and default privacy. Add explicitly allowed sharding role under existing enrollment policy (NEW-DE); do not enable it merely by discovery. Keep foreground/interactive work private and local by default unless a permitted route is explicitly authorized. Reconcile final IDs with canonical F2-A-H08, F-11, DIST/SEC/CAP requirements and WP-03/04/06/07/14/15/16/17; do not invent a competing numbering system or remove any previous acceptance requirement. This is an approved direction to implement and test, not authorization to enroll third-party hardware or expose a public service.

## Required contracts
Reuse existing names/types where possible. Version any changes; preserve migration compatibility.
| Contract | Required properties |
|---|---|
| Node identity / enrollment | Stable key-bound node ID separate from Freya identity, owner/domain, explicit roles, supported runtimes/hardware/OS, revocable grants; unknown or stale peers refused |
| Resource offer | Signed short-lived nonce-bound offer; measured free CPU/GPU/VRAM/RAM/storage, model/runtime compatibility, bandwidth/latency hints, foreground reserve; unknown capacity is not available |
| Job request | Task owner, task ID, immutable workload/input/model digests, data class, allowed participants/operations, output limit/deadline, grant/policy revision, idempotency class |
| Coordinator delegation | Signed owner grant, task and generation, allowed participants/subtasks, lease/expiry and revocation, bounded delegation depth and budgets; no authority escalation |
| Resource lease | Lender-local atomic admission/reservation, owner workload preemption, unique reservation, TTL renewal, quotas, cancellation and handback |
| Result receipt | Task/attempt/generation, assigned worker key, input/output digests, status and evidence; verify identity, bytes and independent correctness. A signature alone does not prove correct computation |
| Task journal | One authoritative logical task, atomic state and event, accepted result at most once, reject stale generations, durable cancellation and uncertainty holds; computation may repeat but consequential effects must be reconciled |

Network recovery is distinct from task recovery. Use authenticated transport, explicit private membership, rate limits and bounded queues. No fixed small cluster limit; test practical limits. Keep independent local scheduling when a route fails. If a job requires a disconnected GPU, stop or replan with truthful route labels; no silent privacy-changing fallback. Local owner can stop lending immediately.

## Phase reuse strategy
Candidate upstream: https://github.com/msitarzewski/phase . Review [architecture](https://phasebased.net/help/architecture-and-crates.html), [trusted-circle sharding](https://phasebased.net/help/trusted-circle-sharding.html), [security](https://phasebased.net/security.html), [PLASM](https://phasebased.net/help/plasm.html).
Review of selected crate interfaces (not full source/security audit or runtime validation) suggests:
| Component | Disposition |
|---|---|
| phase-net | Evaluate peer discovery, encrypted links, capability advertisements and relays behind existing FAMN interface; keep private reachability rules and explicit enrollment |
| phase-identity | Bind compatible transport key to Freya enrollment; retain Freya account/federation identity, protected storage and revocation |
| phase-manifest / phase-receipt / phase-protocol | Map existing signed requests and result contracts, streamed outputs/cancellation; validate canonical bytes and replay/fencing |
| phase-artifact-server | Compare content-addressed, ranged transfers to existing durable resume; private authentication even for hashed blobs |
| LUCID | Priority optional sidecar for local and trusted sharded inference; compare with current Ollama/llama.cpp and EXO where supported |
| PLASM | Optional pure WASM backend after containment tests; do not replace general language/VM isolation |
| LUMEN | Optional diffusion provider, not replacement for ComfyUI or other creative tools; qualify on relevant OS first |
Pin exact upstream source and signed release, inspect dependency graph and licenses (Phase substrate/PLASM Apache-2.0; lucidd/lumend manifests AGPL-3.0-or-later at reviewed upstream). Confirm obligations before source reuse or distribution; prefer isolated provider adapter as initial engineering boundary, not a claim this resolves all licensing questions. Default disabled, no public pool, no unapproved charges. Phase is not required for independent Freya execution. Do not copy its desktop UI.

## Execute this handoff
1. **Reconcile live implementation first.** Find current verified local checkpoint, active processes and writer, baseline manifests/tests, existing registry/scheduler/worker/transport/lease code, and earlier PRs #52/#53/#55. Preserve original profile, changes and working clients; do not restart or duplicate the current development job. Do not start from public main if incomplete. Read private audit named Freya_Phase_Integration_Audit.md in owner's saved files if available; private content must stay private.
2. Add failing conformance fixtures for reciprocal compute requests and per-job coordinator delegation using existing broker/journal contracts. Test both directions and simultaneous work, explicit refusal of authority escalation. Implement minimal complete path on isolated review tree. Extend resource manager/transport behind stable adapter; keep feature off until gates pass. A new standalone prototype does not complete the assignment.
3. Test single-host logical nodes and separate keys first, using synthetic artifacts and no paid or public services. Benchmark baseline existing local path and disabled Phase adapter against same fixtures. If available and authorized, isolated single-host LUCID sidecar with pinning and no public sharing; no production settings changes.
4. Enroll a second physical computer only with explicit local owner consent and measured limits. Run independent synthetic jobs A→B and B→A and simultaneous A/B requests; demonstrate borrower can coordinate eligible helpers without taking account authority. Run real foreground load on lender and verify preemption and memory release. Test fallback and revocation. Then add a third logical/physical node for coordinator reassignment. If hardware is unavailable, finish logical tests and leave physical gate explicitly open.
5. Test mixed GPU/CPU support and distributed single-model inference with pinned runtime on authorized trusted hardware. Test model fully local vs split, context overhead, helper missing, mismatched runtime, memory pressure, disconnected GPU, stale offers and helper rejoin. Use wired/private network first. No promise that combined physical VRAM is all usable or faster. Benchmark matched model, prompts, context, seeds where applicable, cold/warm, latency, decode throughput, memory, bytes, cancellation and foreground impact; record all failed trials. Keep independent workloads as fallback where allowed.
6. Test real artifact transfer integrity/resume, storage quotas and multi-host failure; pure WASM jobs and optional image pipeline under separate grants. Validate separate Freya installations under independently held keys and policies; mutually authorized compute without private context crossing. Test node rotation, partitions and host-loss recovery. Measure larger logical fleet (e.g. 3, 10, 50, 100) including admission and discovery limits; no claim unlimited scale.
7. Run focused regressions then full available suite, real entry points, recovery, cancellation, rollback and existing desktop/mobile acceptance. Record actual artifacts, test results and exact next action in private checkpoint. Continue to remaining existing roadmap items; don't mark package complete on mocks alone.

## Acceptance matrix
| Gate | Required demonstration |
|---|---|
| MESH-01 Discover not enroll | Unknown peer and network neighbor never authorized; key-bound, role-specific offer approved once; duplicate/stale/replayed offers refused |
| MESH-02 Reciprocal | A coordinates B, B coordinates A, both simultaneously; third eligible node can request or coordinate. Non-coordinator core can remain offline for a task not requiring it |
| MESH-03 Delegation | No role escalation, unauthorized helper, expired lease, wrong identity, private-only input, recursive delegation past budget, or remote invocation of unrelated tools |
| MESH-04 Local priority | Actual competing GPU/CPU load releases/preserves owner resources within measured declared bounds; cancel/revoke propagates to subjobs |
| MESH-05 Coordination failure | Lose coordinator/link/worker; independent jobs continue. New valid coordinator generation fenced; old/late/duplicate results cannot be accepted. Unknown external outcomes held, not retried blindly |
| MESH-06 Split model | Matched local and distributed runs, truthful route, no missing helper execution unless explicitly replanned; quantify usable capacity, throughput and reliability |
| MESH-07 Integrity | Bad signature/wrong peer/input digest/corrupt transfer/partial output rejected; compute correctness independently checked; isolated storage and cache |
| MESH-08 Federation | Two identities with distinct keys, stores, permissions and policies exchange only approved data/compute; no memory, credential or permission bleed; revoke/rotate/leave tested |
| MESH-09 Scale and availability | Dynamic add/remove, resource caps, backpressure, partitions and measured fleet size, no central compute dependency for unrelated tasks |
| MESH-10 Regression / rollback | Existing offline chat, memory, phone, broker, task lifecycle, resource guardrails, creative integrations and restoration remain intact; disable adapter without migration/data loss |

Acceptance evidence must say simulated, separate-process, real physical host, or owner-confirmed; never conflate them. Keep private profiles and addresses out of Git. No new paid APIs, public compute, microphone activation, destructive migrations, broad permission changes or production deployment follows from this handoff.
