# Freya desktop handoff · R67 verified, R68 underway

**20 December 2026 · For the next agent with access to the original Windows development workspace**

Continue Freya toward a fully testable local deployment. First identify the latest verified build and any work already running. Then implement and verify the next unfinished item below. Preserve the working test desktop throughout.

This is a public snapshot. It contains instructions only. The application under test, local build history, private design sources and test profiles are separate. The [Foundation 2.0 master handoff](https://github.com/TranquilONE17/Freya/blob/e307debd0f9cf57af6845eb526ec60e21f06dc55/docs/handoffs/freya-master-build.md) covers the broader scope and links to desktop, mobile and media requirements. Use the current owner's instructions and local evidence for decisions.

**20 December 2026 — architecture update:** Read the [reciprocal compute mesh implementation handoff](https://github.com/TranquilONE17/Freya/blob/handoff/foundation-build/docs/handoffs/peer-compute-mesh.md) and [current master handoff](https://github.com/TranquilONE17/Freya/blob/handoff/foundation-build/docs/handoffs/freya-master-build.md). The owner approved reciprocal compute requests and authorized per-task coordination on any eligible enrolled node; preserve Core authority and implement/test the amendment in existing WP-14–16 after reconciling the newest verified local checkpoint. This pointer does not authorize a restart, duplicate writer, production deployment or public sharing.

**20 December 2026 — Academy update:** Read the [Unsloth local training handoff](https://github.com/TranquilONE17/Freya/blob/handoff/foundation-build/docs/handoffs/academy-unsloth.md), incorporate TRAIN-01 through TRAIN-10 into current WP-09/11/17 acceptance, and use the latest verified checkpoint. Keep the existing mesh amendment and full roadmap; isolated local training and explicit promotion only. No duplicate writer or production changes.

**20 December 2026 — browser update:** Read the [Cyclade browser handoff](https://github.com/TranquilONE17/Freya/blob/handoff/foundation-build/docs/handoffs/browser-cyclade.md); implement/test BROW-01 through BROW-10 with existing browser/evidence pathways and current checkpoint. Preserve reciprocal mesh and Academy Unsloth work, existing user-facing features, privacy and permission gates; no duplicate writer or production changes.

## Start here

1. In the original development workspace, find `work/STATUS.md` beside `work/sequence/`. Read the latest status entries, the newest matching `R<N>.verified.json`, and the corresponding build notes. At this snapshot the relevant files are `work/r67-build/NEXT.md`, `work/r67-build/README.md`, `work/r67-build/accept.py` and `work/r68-build/previous/`. Read the applicable project guides before editing. The Git default branch alone does not reproduce this build.
2. **Check for another writer.** During this handoff the R67 regression logs were advancing under R68. Compare recent log timestamps and terminal results, check running jobs where visible, and look for newer checkpoints. A quiet log or empty process list alone does not establish that work stopped. If another build is active, leave its files and processes alone. Review completed evidence or prepare independent test cases outside its tree. Do not launch a duplicate run.
3. If R68 is still the next release, inspect the local verifier and run `python -I -B work/sequence/advance.py 68 check` from the workspace root using the existing project interpreter. The final `check` argument matters. The read-only check returned `Intact R67` during handoff. If the release has advanced, follow the newer status and verify its parent instead. Preserve mismatched files for diagnosis.
4. Only after confirming exclusive ownership, resume in a fresh disposable review tree. Preserve previous increments, manifests, logs, uncommitted work and installations. Check for existing R68 changes before drafting any. Reuse the local regression scripts after inspecting their paths. Keep separate logs for reruns. Never count progress dots or an empty summary as a pass.

If only GitHub is available, review the linked design and prepare tests or review findings against the available code. Report the missing workspace explicitly. A GitHub checkout cannot certify the Windows installation. An authorized agent with access to the owner's saved files can look up `Freya_R67_Desktop_Recovery.zip` for the desktop source and verification material. It omits the runtime, models and full build workspace. Never extract over an existing installation or profile.

## Evidence at handoff

| Area | Observed result | Remaining limit |
|---|---|---|
| Windows desktop | Separate R67 test installation with a 276-file application manifest. Local Qwen 27B, persistent conversation history and memory. A saved synthetic fact was recalled after a new process started. | The four exposed tools cover CPU, RAM, GPU and conversation recall. Only the RAM tool was exercised in the recorded live chat. No execution grants. |
| Desktop checks | Window opened and closed cleanly. A second writer and a cloud request were refused. 442 focused and 303 portable checks passed, with 26 skips combined. | These 745 passes are separate from the full regression. The R66 estimate of 75.5% was carried forward without rescoring. |
| Full R67 regression | During R68 preparation, 106 mobile tests and 176 helper tests passed. Core shard 1 reported 957 passes and four skips. Shard 3 reported 963 passes and one skip. | Check the final logs for all shards, new cases and failures before reporting a total. Automated mobile coverage leaves physical phone acceptance open. |
| Recovery | Six synthetic correction/removal trials with abrupt writer and observer exits blocked 48 restore attempts. A third process retained the receipt. | Single-machine rehearsal. Five older uncertain deliveries remain held. Never automatically resend them, free reservations or infer delivery from matching content. |

## Next work in priority order

### 1. Find the cause of desktop latency

Start with the review copies of `FreyaLocal/tools/local_desktop.py`, `FreyaLocal/tools/windows_chat.py`, `FreyaLocal/tests/test_desktop_r67.py` and the disposable harness in `work/r67-build/live.py`. Earlier end-to-end measurements included about 91 seconds for a first turn, 9 seconds for a later RAM question and 76 seconds for recall after restart. These different prompts cannot establish a speedup or isolate model loading.

- Record service startup, model loading, first visible text, generation completion, tool time, memory extraction, embeddings and final persistence separately. Use a monotonic clock. Keep unavailable measurements explicitly unknown and avoid adding overlapping intervals.
- Compare installed local candidates against the current model with identical synthetic prompts, context limits, tool definitions and fresh profiles. Repeat cold and warm runs. Check exact recall after restart, actual tool invocation, prompt cancellation, a usable next turn and clean shutdown. Record failures as well as timing. Keep the existing default until the results justify a change.
- Run real inference only with the test desktop closed and GPU idle. Leave an occupied GPU or an existing server alone. Continue with deterministic instrumentation tests or recovery work while waiting.

### 2. Survive loss of every receipt holder

Extend the rehearsal in `work/r67-build/recovery.py`. Use disposable, separately stored receipts bound to a verified owner and operation. Terminate the writer, verifier and any in-memory receipt holder. Reopen from a new process. Test stale, missing, mismatched, rolled-back and revoked evidence alongside a valid case. Refuse uncertain operations, prevent duplicate application and preserve unrelated records. Distinguish same-host testing from independently enrolled hardware.

### 3. Prove a scoped desktop task

Prepare one reversible fixture task through the existing Core task journal, policy, audit and isolated worker. Show a preview, require an explicit scoped owner decision before execution, verify the output independently and exercise refusal, cancellation, lost replies, restart and rollback. Keep execution disabled in the installed desktop. If authorization is unavailable, continue the isolated denial and recovery tests.

## Boundaries and completion record

Keep test profiles isolated. Leave personal data, conversations, credentials, private design files, policy rules, shipped migrations and installed profiles untouched. Keep the microphone, paid calls, external publishing, remote devices, service changes and production activation outside this work. No new downloads or dependency installs. Use synthetic inputs and sanitized measurements.

Before handing off again, save a private record of the exact source changes, verification commands, passes, skips, failures, measurements and rollback steps. Update the local status only as the sole writer. Record which build was tested, which is installed, any remaining jobs and the next runnable step. Keep independent hardware recovery, backup restoration, physical phone and voice acceptance, billing safeguards and rollout checks open until directly demonstrated.
