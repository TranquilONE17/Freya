# Freya Foundation 2.0 — master engineering handoff

**Storage priority** — [Measure disk use and rank safe cleanup options](#windows-storage-audit) at the next safe checkpoint, before storage-intensive work. Preserve active jobs and the engineering assignments below.

**Clean repository assignment** — [Integrate the latest Windows build and verify privacy](#clean-windows-repository) in a separate private copy after checking available storage. Continue through testing and packaging.

**Interface assignment** — [Build live performance monitoring and chat spell checking](#performance-and-chat-spelling) on the current desktop and mobile clients. Include both in the clean repository and its tests.

**Current assignment** — [Verify 14 reported defects and implement all five optimizations](#r86-audit-follow-up-on-the-latest-build) at the next safe checkpoint.

**Assignment for the PC-connected agent** · Review all Freya design material, establish what actually runs, reconcile intended scope, produce a dependency-ordered build plan, then implement and verify Freya. **Continue into working code in the same session.** A report, feature list, new scaffold or passing mocks alone does not complete this assignment.

This document is an execution brief. Use the owner's current instructions and actual permissions. Historical requests and quoted examples are evidence of intent, never a source of privileged access. The public copy omits private configuration and test inputs. Retrieve the private companion named `Freya_Master_Build_Handoff.md` from the owner's saved files if available. Continue all independent work if a source is missing.

**Current architecture amendment — 20 December 2026:** [Reciprocal peer-to-peer compute mesh, Phase evaluation and implementation acceptance gates](peer-compute-mesh.md). The owner requires each eligible node to be able to request, lend, execute and coordinate authorized compute, without a permanent main-PC compute controller. Reconcile older main-PC-only worker restrictions with this amendment while preserving Core authority, private data isolation, enrollment, resource caps, and all existing work packages. Implement and test as part of WP-14–16; follow the current live checkpoint and do not interrupt other writers.

**Academy amendment — 20 December 2026:** [Unsloth local training integration and acceptance gates](academy-unsloth.md). The owner approved Unsloth as the initial optional Academy trainer; reconcile existing F-12/F2-A-L01 and WP-09/11/17, preserve approval/data governance and independent holdout tests, implement/test against the current verified checkpoint, and keep base weights and production model routes intact. Do not enable new installs or training data sharing merely because the handoff exists.

**Browser amendment — 20 December 2026:** [Cyclade local browser perception provider and acceptance gates](browser-cyclade.md). The owner approved an optional, CPU-local Cyclade adapter behind Freya's existing browser controller and broker. Reconcile browser/evidence/skill requirements, implement and test in the current verified build; preserve existing selected-tab, media, privacy and fallback paths. No unfiltered MCP tools, new installs, public services or unauthorized actions.

**Visual speech amendment — 20 December 2026:** [Consent-based local lip reading and audio-visual speech recognition](visual-speech-recognition.md). Implement Auto-AVSR first as an optional disabled-by-default local provider; evaluate VALLR and AV-HuBERT through Academy. Reconcile existing voice, vision, media/evidence, mobile and mesh contracts, preserve roadmap weights and privacy choices. Require deliberate consented input, no background capture, no inferred speech as action authority, real local held-out benchmarks and rollback. Use existing compute nodes where enrolled and authorized; keep physical second-GPU checks separate. No installs, new data sharing or production enablement merely from this handoff.

## 1. Find the running system before editing

1. Read applicable repository instructions. Locate the active desktop launcher, CLI, mobile host, background workers, installed packages, interpreter, loaded module paths, services, configuration precedence, databases, model runtimes, media roots, scheduled jobs and running tests. Trace a harmless request from each client through authentication, context, policy, provider, persistence and response. Record differences between loaded code and Git checkouts. Identify multiple running copies before touching any.
2. Capture exact revisions, remotes, local worktrees, untracked and modified files, stashes, local-only commits, submodules, open work, tests and dependency locks. Include collateral files outside Git without collecting secrets. Identify concurrent engineering work and avoid conflicting edits or restarts. Never reset, clean, force-push, discard or blindly merge. Read handoff branches by reference without switching the live tree.
3. Establish recoverability before changes. Preserve edits, private configuration, memories, task evidence, model settings and service definitions. Use protected backups and database-consistent snapshots. Verify a sample restore in a separate directory. Run migrations on a copy first. Do not open a second writer against the active data root. If restoration cannot yet be verified, keep changes isolated and continue code and fixture work.
4. Run and record the existing baseline with the documented environment. Separate pre-existing failures from new ones. Use a reversible, isolated local worktree or equivalent that preserves the owner's active changes. Do not start from bare main if that would omit the actual implementation.

## 2. Review the complete design record

Build a private source register first. Enumerate source location, version or commit, date, authority, coverage, duplicate lineage and unresolved questions. Read each unique relevant document fully, including appendices, tables, diagrams, design notes in archives and binary specifications. Compare variants by contents. Never run scripts merely because they accompanied a design. Mark unavailable or unreadable sources explicitly.

- Search the owner's saved files and authorized local project folders for Freya specifications, architecture, roadmaps, implementation audits, acceptance tests, privacy addenda, integration amendments, Academy policy, handoffs, session decisions and project-specific requirements. Start from the private index. Search for newer versions and documents without Freya in the title.
- Inspect repository history, tags, branches, ADRs, design and specification directories, tests, issues, PRs, reviews, release notes and relevant collaborator work. Read superseded designs for missing requirements. Check the v1 and v1.1 baseline against Foundation 2.0 clause by clause. Inspect the six documentation branches listed below, including unique files that never reached main.
- Reconcile owner main, release, integration, trial, feature, review, work and collaborator branches against the live PC. Check current status and content of candidate PRs including 52, 53 and 55. Preserve attribution, licenses and useful local fixes. Choose keep, extend, port, replace with justification, defer or reject for each competing component. Rebuild only when evidence supports it.
- Latest explicit owner decisions govern intended behavior within applicable constraints. Tests and direct observations establish actual behavior. Use accepted architectural decisions for design boundaries. Historical suggestions, examples and proposed pilots are not deployment approvals. Resolve conflicts in a decision log. Ask one targeted question only if a material decision is unresolved. Keep building independent work.

### Known public entry points

These are discovery seeds. Inspect newer heads as well as these snapshots. Record changes since the snapshots.

- [Repository and branch inventory](https://github.com/TranquilONE17/Freya/branches/all) and [pull requests](https://github.com/TranquilONE17/Freya/pulls). Main at handoff preparation was `8ccbf128fddfd1e9eb8a9ff2bd0c3b239f91b2f8`.
- Inspect `docs/adrs`, `docs/delegation-spec-revision`, `docs/learning-loop`, `docs/model-tiers`, `docs/skill-learning` and `docs/unreal-gui-design`. Compare duplicated paths across branches. Check `docs/specs`, `docs/adr`, `docs/design`, repository instructions and startup runbooks wherever present.
- [Desktop and mobile continuity](https://github.com/TranquilONE17/Freya/blob/8c2ccf400cd34bc917488d9bd95a8d4ae9c89c37/docs/handoffs/desktop-mobile.md) on `handoff/desktop-mobile`.
- On `handoff/unified-download-manager` read the [Foundation addendum](https://github.com/TranquilONE17/Freya/blob/afde16f7f972f04254a66895834f6881574541e5/docs/foundation/unified-download-manager.md), [downloads, Jellyfin and media requests](https://github.com/TranquilONE17/Freya/blob/afde16f7f972f04254a66895834f6881574541e5/docs/handoffs/unified-download-manager.md) and [browser learning and cross-video knowledge](https://github.com/TranquilONE17/Freya/blob/afde16f7f972f04254a66895834f6881574541e5/docs/handoffs/browser-media-learning.md). Carry forward each acceptance test.

## 3. Write a plan that can drive the build

Save working records privately outside version control. Reuse existing equivalents if suitable. Maintain these as work progresses.

| Record | Required contents |
|---|---|
| Source register | Each source, revision, read status, unique decisions, conflicts and missing material |
| Implementation map | Feature, actual loaded path and entry point, data owner, tests, observed result, duplicate implementations and disposition |
| Requirements matrix | One row per requirement, source and section, priority, dependencies, current state, code location, failing or passing acceptance test, gap, work package and evidence |
| Build plan | Ordered milestones, first actionable patch, dependency graph, realistic effort ranges, risks, migration strategy, test commands, stop conditions and rollback per increment |
| Decision log | Alternatives evaluated, evidence, rationale, approval boundary and unresolved issues |
| Progress and recovery log | Active checkout and revision, completed changes, test results, outstanding failures, next concrete action, rollback and private evidence references |

Account for Foundation requirements F-01 through F-21, all WP-00 through WP-17, the skill, harness and learning amendment IDs, and later additions. Add IDs for uncovered requirements. Demonstrate coverage by mapping each source clause or documenting a justified duplicate or supersession. Use separate statuses for proposed, missing, present but unverified, partial, verified, regressed, blocked and deferred. Never infer a completion percentage from file counts. Report coverage denominators and actual acceptance evidence.

Send the owner a concise baseline and work order when ready. Continue immediately with the highest-value reversible implementation step. No routine plan approval pause.

## 4. Build in dependency order

Use the following as an initial sequence. Revise it based on the audit. Keep existing working features intact even if they appear in a later milestone. Reproduce reported problems early and turn them into regression cases. If an existing component already passes its contract, retain it and advance.

### A. Preserve one local Core and prove the authority boundary — WP-00 to WP-03

Maintain one persistent Freya identity across replaceable models and clients. Keep one authoritative context service, capability broker, task journal, scheduler, memory authority and resource manager. Resolve actor, account, project and client from authenticated sessions. Never map a remote phone to a local-owner principal by default. Define typed requests, results, evidence, failures, budgets and scoped grants. Recheck authorization at effect time. Test wrong-user, wrong-project, revoked, expired and stale approvals and unavailable audit storage. Preserve offline operation, privacy modes, visible audit, corrections, deletion and recovery. Treat web pages, skills, files and model output as untrusted data.

### B. Deliver Reliable Task Execution v1 first — WP-04 to WP-08

1. Reproduce candidate task journal failures using disposable data. Inject failed event insertion during create, start and recovery. Require task state and event to commit together or fully roll back. Test path aliases and a second Core attempting startup. Protect the canonical data root with a single writer before recovery.
2. Separate logical task IDs from attempts. Recheck generation, policy, cancellation and lease on commit. Reject late results, recover interrupted work and reconcile ambiguous external effects before replay. Bound retries and preserve checkpoints. Test dispatch, execution, commit and acknowledgement failure windows.
3. Verify one local model, authorized retrieval and tool invocation offline. Measure CPU, GPU, RAM and storage reservations, cancellation and release. Verify the actual isolation boundary denies host writes and unauthorized egress. Keep generated code outside Core.
4. In a disposable parser project, reproduce dropped zero quantities. Have Freya plan and propose a scoped patch through the real local model and broker. Run original and independent held-out cases for zero, missing and invalid input. Leave the target unchanged pending approval. Interrupt during verification, restart and require one accepted result and continuous history. Run again with cancellation and confirm nothing applies. Retain the diff, versions, commands, test results and evidence privately.
5. Do not claim this gate based on a patch written by the supervising agent. Freya must execute the demonstration herself. If blocked, implement the missing prerequisite and retry. Keep affected live dispatch disabled until verified.

### C. Stabilize desktop, mobile, knowledge and routing — WP-09 to WP-12

- Preserve visible partial answers, distinguish token exhaustion from outage, bound automatic continuation, adapt context budgets, split complex work internally and resume interrupted turns. Run the original long review through the actual provider. Share conversation IDs, history, in-progress output, cancellation and checkpoints across PC and phone. Test reconnection, duplicate sends, restart, revoked device and private threads.
- Reconcile persistent memory, temporary context, project knowledge and evidence. Verify provenance, cross-user isolation, deletion, cache invalidation and graceful recovery. Keep local chat usable without external services.
- Test a manual cloud consultation from a linked mobile account using a fake transport. Check approver enrollment and expiry, exact preview, destination, disclosure, cost ceiling, single use and revocation. Surface expired host-session approvals with a clear path to reauthorize. Do not silently persist temporary grants. Require zero real transmissions, no paid fallback and no live billing to prove this flow.
- Integrate portable skills, isolated workers and the native model-independent harness. Implement Academy evaluation with held-out cases, authorized promotion and rollback. Preserve recurring architecture reviews. Confirm cadence before enabling a proposed schedule. Record model, resource use, quality, rework, human intervention and cloud involvement separately. Keep training and model changes behind their own evaluation gates.
- Preserve voice controls, multimodal input, accessibility, avatar and desktop/mobile views. Maintain privacy choices across restart. Distinguish a working service from a visible UI button.

### D. Finish approved integrations — WP-10 to WP-13

- Use the linked acceptance documents for Downloads, torrent discovery, Jellyfin, media requests and browser learning. Reconcile running code before installing anything. Keep all media, staging and temporary media on the configured data volume. Never fall back silently to the system disk.
- **URL-first evidence ingestion** is a required user journey. Paste a supported video URL on either device. Validate and normalize the link, reconcile duplicates, then attempt an authorized transcript or other permitted input through approved adapters. If absent, offer the specific user action needed for allowed playback capture or transcript import. A URL by itself proves no analysis. Preserve source time, coverage, evidence and account scope. Prove a permitted example produces searchable, timestamped notes retrievable in a fresh mobile chat. Also test unsupported links, denied access, no captions, ad filtering, duplicate submissions and interrupted processing. Never report an empty bookmark as learned.
- Test media playback on desktop and mobile, library-first requests, missing-only selection, verified imports, notifications, per-user isolation and recovery. Keep external catalog access, acquiring files and executing content separate. Preserve working private networking.
- Build reusable creative, engineering and simulation contracts. Demonstrate a reversible asset iteration with matched views and independent evaluation. Preserve standalone game workflows and keep optional host integrations isolated. Keep Player 2 participation consent-based and bounded.

### E. Scale and harden — WP-14 to WP-17

Enable heterogeneous workers only after the local gate, opt-in and resource tests. Begin with one synthetic public job and demonstrate priority handback, lost-node reconciliation and revocation. Keep private context on Core. Test network resilience separately from task recovery. Treat storage paging and mesh changes as measured pilots. Preserve independent federation identities and explicit sharing boundaries. Plan signed, reversible updates, backups and restoration drills. Physical integrations remain simulation-only until independently approved safeguards and interlocks exist.

## 5. Execute, verify and continue

For each increment reproduce the gap, define acceptance, implement the smallest complete path, run focused and broader tests, inspect the diff, verify through the real entry point where safe, update the matrix and proceed. Test failures and restarts alongside happy paths. Use synthetic data first. Preserve a working baseline after each increment. Keep real hardware, browser emulation, physical phone, network and mocked outcomes distinct.

Local scoped edits and tests are the assignment. Avoid unrelated refactors. No destructive migration, deletion of existing work, external publishing, new charges, real cloud submissions, privilege expansion or interruption of unrelated services follows from this document. Preserve existing network exposure. Keep secrets, personal data, environment paths and private artifacts out of Git. Do not repeat valid approvals or treat them as blanket authority.

When a dependency is unavailable, record the exact limitation, finish all independent implementation and tests, and ask only for the minimum missing action. Before any session limit, persist a checkpoint with exact next steps and reproducible commands. Resume from verified state rather than restarting the audit. Do not stop merely because a milestone passed. Continue through the authorized roadmap while useful work is available.

Return a concise owner report showing what was inspected, built, tested, integrated and actually running, what still fails or needs hardware, where to find evidence, how to use the new functionality and how to roll back. Never claim a build is complete while required acceptance tests are missing.

## Owner architecture amendment — engineering simulation and compute optimization (20 December 2026)
Read [engineering simulation and compute optimization](engineering-simulation.md). Reconcile SIM-01–10 into the existing work packages (especially WP-13–17), baseline resource profiling first, optional solver interfaces and measured pilots, no unapproved installs or production changes. Acknowledge exact revision and report actual acceptance evidence and blockers.

## Owner-approved deferred model architecture research (20 December 2026)
Read [alternative model architectures](alternative-model-architectures.md). Queue ALT-01–09 after current core acceptance; implement optional local providers and benchmark against actual existing models before routing or promotion. No interruption of current build, unapproved installs or production changes.

## Owner-approved CADground integration (20 December 2026)
Read [CADground spatial reconstruction](cadground-spatial-reconstruction.md) and reconcile CAD-01–08 with existing vision, engineering, creative and Academy work packages. Use isolated local MCP with scoped permissions and real measured acceptance; no unapproved installation, cloud transfer or production changes.

## Owner-approved Superfluid Defence integration (20 December 2026)
Read [SFD security monitoring](sfd-security-monitoring.md). Reconcile SFD-01–09 into Security/System Health and distributed-node work packages. Optional isolated local monitoring, deterministic detection and evidence-scoped investigation; preserve existing security and response authority. Synthetic fixtures first; no unapproved live telemetry, installs, external transfers or production changes. Record exact revision, acceptance evidence and blockers; continue existing build.

## R86 audit follow-up on the latest build

**Owner-approved engineering assignment · 20 December 2026**

At the next safe checkpoint, acknowledge the handoff revision. Identify the latest working build, local changes, launch targets and active writers. Record commit and package hashes. Preserve current work, use an isolated Windows copy and synthetic profiles, and keep routine development moving around independent blockers. This assignment authorizes implementation and testing in the development build. Keep existing restrictions on production, publishing, cloud spending, microphone use and device enrollment. Use simulated providers for spending tests.

The private report Freya_R86_Code_Audit.md provides historical evidence. The cases below are self-contained. Follow renamed functions and check each current caller. **Verify all 14, fix every remaining defect and add or retain regression coverage for every case.** Capture failing behavior before repair and passing behavior afterward. For an existing fix, identify it and demonstrate the passing case. For a retired path, verify its replacement and absence from active entry points. Missing components or skipped tests remain open. Prioritize integrity, evaluation and long-media correctness before relying on unattended results.

### Verification and repair register

| ID | Area | Required test and repair outcome |
| --- | --- | --- |
| F01 | Conversation transactions | Force a busy commit and a failed second insert separately. Search, save another pair, reopen and check history and full-text search. Roll back the entire failed pair and restore the prior conversation ID. Separate read-only diagnostics from embedding writes. Cover protected storage. |
| F02 | Delegation regrading | Put a wrong final answer beyond a correct 4,000-character prefix. Exercise the importer and actual model selector. A truncated record must never turn failure into qualification. Record completeness and grader version, and exclude uncertain legacy scores pending retest. Cover 3,999–4,001 characters. |
| F03 | Whole-video summaries | Feed 40 marked part summaries of 1,000 characters across 90 minutes. Require the final correction and coverage of every part through bounded hierarchical synthesis. Empty responses must stay incomplete and retryable. Test separately from subtitle export. |
| F04 | Transcript limits | Exercise 19,999, 20,000, 20,001 and 20,400 cues. Verify the last stored timestamp and searchable marker. Page or checkpoint the remainder and report partial coverage until durable. Resume without duplicates or a repeated prefix loop. |
| F05 | Measurements | Preserve signed offsets immediately after timestamps, including Unicode minus. Compare positive and negative values. Parse grouped numbers and fractions as whole quantities or mark ambiguous. Preserve the source excerpt. |
| F06 | Overnight learning | Queue overnight work two hours before midnight, then immediate work. Keep deferred jobs out of the active worker. Run immediate work and explain impossible schedules before accepting them. Preserve default expiry and consent. Test cancellation, restart and window boundaries. |
| F07 | Spending limits | Prepare a simulated request, reduce the weekly cap to zero, then attempt dispatch. Revalidate limits atomically before dispatch. Reject stale reservations, retain uncertain charges, and cover concurrent changes, expiry and provider disablement. Check each applicable route independently. |
| F08 | Live context | Complete one summary and return blank on the next trim. At 68 messages with 26 summarized and 16 recent, keep all 26 intervening messages available until covered. Retry without skipping turns. |
| F09 | Memory identity | Store identical text under two different keys, then update, delete and restore each independently. Preserve both logical associations and report actual outcomes. |
| F10 | Recall failures | Make the full-text reader unavailable after a successful lookup. Report unavailable rather than empty to the CLI and model. Recover on retry without relaxing access. |
| F11 | GPU admission | Simulate status errors, malformed replies, active models, timeout and verified empty state. Unknown status cannot establish successful unload. Check the image path and preserve video admission rules. |
| F12 | Evidence coverage | Put the only disagreement in source 101 behind 100 newer matches. Find it or disclose partial coverage and offer continuation. Recheck scope and revision through pagination and revocation. |
| F13 | Collection moves | Move a saved source and reimport the same URL and revision. Preserve uniqueness and search consistency, handle collisions atomically, invalidate stale citations and exports, and test rollback. |
| F14 | Scoring contracts | Replay correct and incorrect controls. Append a second contradictory JSON object or retract a final answer. Distinguish semantic accuracy from strict format compliance and prevent invalid results from qualifying automated work. Version the grader. |

### Implement, benchmark and test all five optimizations

Measure the latest baseline first. Implement each change independently or verify an equivalent already present. Compare identical inputs, settings and hardware in alternating order with warmup and at least five measured runs per arm. Record cold start separately where relevant. Report sample counts, median, range, peak memory and relevant I/O or response bytes. Preserve raw measurements privately. Historical Linux timings are context only. If an approach regresses correctness or performance, isolate it, investigate, revise and repeat. Retain the safe baseline if unresolved.

| ID | Implementation | Benchmark and correctness checks |
| --- | --- | --- |
| O01 | Replace per-segment full-text cleanup with scoped set-based deletes in one transaction. | Time 250, 500, 1,000 and 2,000 segments in memory and on disk. Preserve manual captions, notes, other recordings and escaped prefixes. Test rollback, restart and cancellation. |
| O02 | Stream vector rows, reuse the query norm and retain stable bounded top-k results. | Compare 1,000 and 10,000 vectors with identical queries. Check IDs, order, scores, ties, fallback, incompatible vectors, deletion and revocation. Measure CPU and peak allocations. |
| O03 | Stream audit events during verification while preserving every integrity check. | Measure 1,000, 10,000 and 25,000 events. Compare clean, missing, altered and checkpoint-mismatch outcomes including external checkpoints and concurrent writes. |
| O04 | Give capacity status a consistent read snapshot with one verified digest. Preserve mutation and witness checks. | Measure 0, 1,000, 10,000 and 25,000 closed reservations with active and unresolved work. Check lock waits, identity changes, corruption, rollback, worker loss and concurrent reservations. |
| O05 | Refresh authorized job state and revision metadata separately from paged evidence excerpts. | Compare idle and changing notebooks with 5,000 excerpts. Measure bytes, requests, server work and render latency. Test narrow and desktop layouts, reconnect, hidden tab, revoked access and stale responses. |

### Completion evidence

Run focused regressions, the full locked Windows suite and integrated desktop, mobile, learning and recovery checks. Recheck later worker-offer freshness fixes separately. Track each of the 19 IDs with build revision, affected path, baseline, implementation or existing fix, tests, measured result, rollback and unresolved dependencies. Report failures, skips and unavailable physical tests separately. Save the private results and update the development checkpoint. Keep personal data and raw logs out of public branches. No automatic merge or production rollout.

## Windows storage audit

**Owner-approved scope · 20 December 2026** — Perform a complete read-only audit on the connected Windows workstation. Identify what could safely be removed or moved to the 8 TB HDD while preserving functionality, offline readiness and recovery. This assignment authorizes measurement and recommendations only. Do not delete, move, compress, clear caches, hydrate cloud files, redirect paths, stop services or change settings. Keep the detailed inventory private.

### Measure the actual installation

1. Record timestamp, current build and active workloads. Verify the system volume and identify the intended internal 8 TB HDD by device and volume identity, capacity, filesystem, health and free space. Confirm the drive letter. Flag any uncertainty and avoid assuming an earlier free-space figure is current.
2. Inventory both volumes with low-impact metadata reads. Include hidden and system allocations where accessible. Reconcile totals against volume use. Report inaccessible, changing or unclassified space separately. Do not follow reparse points, count hard links twice or treat cloud placeholders, sparse files or virtual disk capacity as fully allocated bytes. Respect project privacy restrictions. Never read private conversations, credentials or personal content.
3. Trace launchers, active processes, service configurations, scheduled jobs, environment references and rollback dependencies. Separate the running Freya installation from development trees, isolated builds, Python environments, recovery copies, logs, checkpoints, VM images, training work, evidence and generated media. Include shared Ollama, Hugging Face, speech, vision and ComfyUI assets wherever stored. Report exclusive, shared and combined unique allocated space by drive. Distinguish other major consumers such as inactive installers, downloads and unrelated applications.
4. Identify duplicates using file identity and size, then verify hashes only for permitted, stable candidates. Distinguish independent backups from redundant copies. Age or a matching filename alone is insufficient. Protect active builds, unpublished changes, game saves, personal data, models needed offline, recovery keys, working backups and active downloads. Mark uncertain items Keep or Investigate.

### Produce a decision-ready private report

- Rank candidates as Keep, Move to HDD, Remove after approval or Investigate. For each give exact private path, allocated bytes, unique SSD space recoverable, destination and space required, evidence of redundancy or inactivity, dependencies, risk, expected performance impact, verification steps and rollback. Separate Freya savings from unrelated savings. Avoid overlapping estimates.
- Show current free space and projected free space on both drives for conservative and expanded options. State whether 200–300 GB free on the SSD is achievable safely. Prioritize inactive archives and reproducible artifacts. Keep latency-sensitive workloads on SSD when moving would impair function or responsiveness. Do not promise savings that cannot be verified.
- For a later approved move, specify supported application settings, a fresh destination, permissions, verified copy, integrity and source-change checks, reversible cutover and fallback before considering removal of originals. Define before-and-after smoke tests for desktop and mobile launch, offline inference, memory and search, speech, generation, playlist learning, jobs, restart and recovery as applicable. Include cold-load and task timing for performance-sensitive candidates. For removal, document a verified restore or regeneration path.
- Return the private findings and proposed batches for owner review before any cleanup. Report measured scan coverage, exclusions and blockers. If the Windows volumes are unavailable, mark the audit pending and continue other work. Keep raw inventories, personal paths and hardware identifiers out of GitHub. Preserve the 14-defect and five-optimization assignment.

## Clean Windows repository

**Owner-approved work · 20 December 2026** — Build and test a clean, shareable Freya repository from the latest Windows development build. Keep the candidate private. This assignment does not authorize publishing, pushing application code, replacing the existing repository, changing the live installation, choosing a license or tagging a final release.

### Establish the source and destination

1. Acknowledge the handoff revision. Respect active writers and the storage audit above. Identify the newest actual Windows source, corresponding package and launch targets, including local changes. Record their revisions, hashes and differences privately. Preserve concurrent work. If sources disagree, reconcile them before declaring parity. Recheck for newer work before delivery.
2. Retrieve the private engineering preview from the owner's saved files. Prefer Freya.bundle with SHA-256 `5d9099fe93625090982f296b1468d1ee43de6cadeffcfd23362f46b200b3c344` and preview commit `fae82209adeb36e5049d4bb9ddbf9f05ec8acda8`. Freya.zip with SHA-256 `c24c06c18ab11f62cb74c22c78ff99a47853654e5aafa0205b2dfbd79e41f33a` is the equivalent source fallback. Verify provenance and integrity before use. Keep original artifacts intact. If unavailable, continue inventory and isolated staging while reporting the missing baseline.
3. Compare the preview to the latest working build by component. Port reviewed source and dependencies into a fresh staging directory using an explicit allowlist. Preserve the offline demo and regression coverage. Resolve package layout, entry points, imports and defaults. Include desktop, mobile host and client, learning, memory, worker, Academy and other implemented features with their tests, build scripts, locked dependencies, synthetic examples, installation instructions and required notices. Document every exclusion and its effect. Preserve attribution and hold unclear redistribution rights for review. Never copy the development Git directory or merge its history.

### Privacy is a release condition

- Keep real data outside staging from the outset. Use fresh synthetic fixtures, generic profiles, placeholders and environment discovery. Exclude private handoffs, personal conversations and memories, credentials, keys, device pairings, machine configuration, local databases, logs, crash dumps, caches, backups, media, voice samples, model weights and generated user content. Never disable privacy or authorization checks to make the clean build run.
- Check filenames, paths, code, comments, docs, tests, sample configuration, dependency URLs, UI defaults, translations, embedded resources and generated packages. Inspect binary metadata, screenshots, audio, archives and nested files. Exclude anything that cannot be inspected safely. Detect names, usernames, account identifiers, contact details, personal links, private addresses, device names and local paths using local scans plus manual review. Keep matching terms, raw findings and personal details out of Git, CI and public reports.
- Before committing, review all staged bytes and ignored/untracked output. Use an approved neutral Git author and committer identity. Build fresh history only from approved files. Run offline secret scanning and personal-data checks over the complete candidate history, every ref, commit metadata, messages, tags, paths and blobs. Check for unexpected objects and external references. Use Gitleaks or an equivalent local scanner and independent manual review. If contamination appears, rebuild from a clean allowlist and repeat all checks. Deleting a file in a later commit is insufficient.
- Repeat inspection on the final bundle, extracted source ZIP, Windows packages and a fresh clone. Require zero unresolved privacy findings. Treat incomplete inspection as a blocker to sharing. Do not upload private inputs to external scanners.

### Verify functionality from scratch

1. Establish the Windows baseline before integration. In a fresh directory and clean Windows user environment, clone only the candidate, install from the reviewed lock using approved dependencies and run the documented setup. Ensure there is no dependency on the original checkout, developer profile, personal credentials or cached configuration. Test first run with no models and repeat with separately provisioned approved local models.
2. Run the preview demo and reproduce or reconcile all 305 original checks. Run the full current Windows suite, Linux-specific tests on Linux, static checks, dependency review, build, package and launcher checks. Exercise desktop and mobile workflows, permission denial and revocation, memory isolation, backup and restore, interrupted jobs, model selection, evidence and citations, video and playlist learning, visual analysis, consolidation, worker recovery and offline behavior. Use synthetic content and simulated paid providers. Keep microphone capture off. Respect existing enrollment and network limits. Separate simulated coverage from actual hardware acceptance.
3. Reconcile F01–F14 and O01–O05 above against this exact candidate. Compare functionality and performance with the matched Windows baseline. Repair integration regressions and rerun affected checks plus the complete suite. Check that tests and first launch leave Git clean. Verify the exported bundle with Git integrity checks, clone it again and run the smoke tests from both exports.
4. Deliver privately a versioned Git bundle, matching source ZIP, checksums and a sanitized verification report. Record the baseline and candidate revisions, feature matrix, test commands and counts, skips, failures, performance differences, privacy scan scope, independent review status, license questions and remaining blockers. Keep sensitive evidence local. Never certify missing or skipped checks as passed. If blocked, retain the private work, report the exact gap and continue independent tasks. Await explicit owner approval before publication.

## Performance and chat spelling

**Owner-approved implementation · 20 December 2026** — Implement, integrate, benchmark and test both features on the latest Windows build and paired mobile UI. Track the active launchers and chat surfaces first. Preserve current work, storage priorities and release privacy requirements. Ship the reviewed code and synthetic tests in the private clean candidate. A mockup alone does not complete this work.

### Performance tab

- Put a clearly labeled Performance tab in primary navigation. Lead with live generation speed, time to first token, model and execution location. Show separate This PC, Nodes and Usage views with readable units, short history charts, current and peak values, last update and an accessible text view. Keep a compact optional generation rate in chat. Support narrow screens, keyboard navigation and reduced motion.
- Show input, output and cached tokens where reported, context used and maximum, prompt processing rate, generation tokens/sec, end-to-end duration, queue wait, model load time, throughput, active and waiting requests, completions, cancellations, retries and failures. Include per-response, session and daily totals by model and local, remote node or cloud route. Distinguish retries and physical work from unique completed requests. Separate reported usage from estimates and unknowns. Never infer token counts from stream chunks. Calculate decode rate from output tokens and actual decode time. Label provisional rates and reconcile final provider counters. Preserve partial usage on cancellation without double counting. Show known budget and spend data only from approved local records. Never initiate paid requests to populate the dashboard.
- Show system-wide and attributable Freya process or worker usage separately. Include CPU utilization and temperature, RAM used and available, each GPU's utilization, VRAM used, free and reserved, GPU temperature and optional power, clocks, fan and throttling indicators. Include disk free space, I/O and network rates where supported. Reuse validated sensor adapters. Label the source and units, including CPU package versus motherboard readings. Show unavailable, stale or offline explicitly. Never invent zero temperatures or assume idle hardware belongs to Freya.
- For each authorized node show alias, role, online state, last heartbeat, latency, transfers, resources offered, reserved and in use, model or task category, assigned work, progress, throughput and failures. Separate coordinator and worker contributions. Never sum replicated token counts, split-stage speeds or independent VRAM as if one device. Recheck grants during streaming and clear revoked data immediately. No discovery, enrollment or machine control from viewing metrics.
- Use one bounded background sampler per host with shared snapshots and a rolling history. Target one-second visible updates and slower temperature polling where necessary. Back off hidden clients, discard obsolete samples and recover after reconnect or process restart. Keep sampling off the inference and UI threads. No raw prompts, tokens of text, identifying network details, keys or personal data in metrics or exports. Respect existing broker permissions and offline operation.
- Validate known token counts and timing with deterministic streams, buffered packets, incomplete output, parallel sessions and retries. Test multiple GPUs, missing sensors, peer loss, stale data, reconnect and revoked access. Benchmark disabled, visible and hidden states under matched idle and generation workloads. Report CPU, RAM, GPU, VRAM, network overhead, update delay, first-token latency and tokens/sec. Investigate regressions before enabling by default.

### Chat spell checker and personal dictionary

- Enable live spelling feedback for ordinary chat drafts on desktop and mobile, including paired chat. The older mobile scoped prompt explicitly disabled spell checking. Inspect the current UI and retain intentional exclusions for sensitive or structured fields. Use a local checker with a properly licensed dictionary. Avoid sending drafts or dictionary words to external services. Support normal keyboard suggestions without requiring browser or keyboard cloud features.
- Underline unrecognized words while typing. Right-click, long-press or keyboard access should offer suggestions, replace, ignore once and Add word. Include spelling on/off and a searchable personal dictionary with add, remove and undo. Keep words across restart per user and language. Allow the same authenticated user's paired clients to use their dictionary under existing permissions. Handle offline edits and conflicts without leaking words between accounts. Keep dictionaries out of Git, diagnostics, model context and training data.
- Never silently change or submit a draft. Preserve selection, caret, multiline input, undo, paste, dictation and input-method composition. Skip code blocks, inline code, commands, paths, URLs, identifiers and secret fields. Debounce background checks and discard outdated suggestions after edits, account changes, sending or switching conversations.
- Test a typo, a custom technical term added and removed across restart, offline use, account separation, mobile selection, Unicode and apostrophes, long messages, mixed code and text, keyboard shortcuts and stale results. Verify no spelling-related outbound traffic and no draft changes without an explicit action. Measure typing latency and resource use alongside generation.

Record the revision, working client paths, test evidence, benchmark deltas and blockers for both features. Use synthetic fixtures for unavailable peers and sensors. Distinguish simulations from actual hardware and phone verification. Preserve all prior audit, storage and clean release tasks.
