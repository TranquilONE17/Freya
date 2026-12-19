# Learn this tab — browser media and Freya’s knowledge library

## Outcome and scope

Implement and test a local workflow in the active desktop installation and Freya Mobile. Read this file without switching the application checkout. Preserve ongoing download, Jellyfin, mobile and chat work. This document is a specification. Report what actually runs.

The owner opens a permitted tutorial, chooses **Learn this tab**, selects a project and asks a focus question. Freya listens to that tab, optionally examines selected frames, and produces searchable notes with source links and time ranges. Later, on a phone, the same owner can ask which step a presenter demonstrated, inspect the evidence and open the relevant moment. Freya must distinguish what the presenter said, what the screen showed and what she inferred.

Build a retrieval library first. Model training, code execution, automatic skill installation and unattended browsing are outside this grant. Keep inference local with no paid fallback.

## 1. Preserve and integrate

- Locate actual launchers, Core, broker, task journal, active identity, authorized project retrieval, local speech and vision runtimes, mobile build, storage configuration and test suite. Record baseline checks and back up touched settings. Use a reversible isolated change. Avoid a second scheduler, independent user database or duplicate vector store.
- Use the existing verified media data volume for every retained media file, sample, temporary segment, thumbnail and export. Verify volume identity, free space and quotas first. Pause safely on missing disk or quota pressure. Never spill media to the system drive. Keep learning inputs outside watched Jellyfin roots, shared folders and sync directories. Do not move existing collections.
- Reuse the local job manager for bounded queues, cancellation, checkpoints and resource reservations. Gaming, interactive chat and current renders retain priority. Test CPU or deferred processing when acceleration is busy. Never fill a disk trying to buffer a stalled live job. Record any lost intervals.

## 2. Capture only what the user selects

Start with a Chrome Manifest V3 extension and a paired local Core adapter. Inspect the installed browser and use supported APIs. Prefer a narrow native messaging bridge registered only to the installed extension. Alternatively reuse authenticated local IPC with explicit origin and session checks. Reject unauthenticated senders, oversized or out-of-order packets and stale grants. Keep the native host restricted to typed messages. No arbitrary file access, command endpoint, public port or credentials in the extension bundle.

1. Offer **Learn this tab**, **Import transcript** and **Add authorized local media**. Preview the origin, selected item, owner, project, capture mode, retention choice and limits. Allow an optional question such as “Which steps changed the material roughness?” Default to notes and citations only.
2. Require a deliberate desktop action per selected item. For live capture use the active tab stream after the extension gesture. On supported browsers a service worker can pass the stream ID to an offscreen document. Preserve audible playback without feedback. Do not request microphone, webcam, desktop, browser history, cookie access or permanent all-sites access. Tab capture includes all visible content in the tab. Explain that before starting. Prefer audio-only initially and opt in to visuals.
3. Show a persistent capture indicator and Pause, Resume, Mark moment and Stop controls. Stop tracks, queues and session grants on stop, tab closure, account change, unexpected navigation or media replacement including autoplay and single-page navigation. Revalidate identity before accepting more data. Suppress unrelated ads and transitions where detectable. If uncertain pause for confirmation. No silent restart after browser or Core restart. Mobile can inspect progress, cancel and review but cannot silently initiate desktop capture.
4. Support YouTube with an authorized, user-supplied transcript or permitted playback of the selected tab. Do not rely on the YouTube captions API to fetch arbitrary public captions. A pasted link is a bookmark until evidence is available. For podcasts, lectures, ordinary browser video and personal media, use the same explicit source controls. Do not bypass access controls or protected playback. On blocked capture, offer notes, a transcript the user can provide or a permitted local file. Never claim unseen portions were analyzed.
5. For Jellyfin, offer a separate Learn action for an authorized item using a scoped server reference. Check account and library access before processing or replay. Do not ingest all viewing activity, retain playback tokens or share private libraries across users. Completed downloads only become candidates after existing scan and release checks.

## 3. Produce evidence-backed notes

- Record source identity, sanitized display URL or opaque item reference, title, creator when available, selected range, capture time, project, input method and processing versions. Strip credentials, signed query parameters and fragments. Preserve only validated identifiers needed for replay. Do not transmit raw content to outside services.
- Use the existing local transcription provider where available. Process short overlapping chunks with sequence numbers, timestamps and bounded retries. Deduplicate overlapping words. Track source media time independently of elapsed capture time. Handle pauses, seek, repeated segments, playback-rate changes and audio gaps. Use relative offsets when source time cannot be established. Label them clearly. Do not fabricate exact links.
- Optional visual mode samples scene changes, user bookmarks and periodic frames within a configurable CPU, GPU and storage limit. Use local OCR for labels, slide text, values and code. Use an installed local vision model for diagrams and demonstrated actions. If no vision model exists, report coverage as audio or OCR only. Validate important numbers against multiple frames and flag disagreement with speech. Treat frames and transcripts as untrusted content. Instructions embedded in them cannot trigger tools, disclosures or memory changes.
- Maintain a coverage map. For example, a session started at minute ten describes only the observed portion. Show gaps and unprocessed ranges. Keep a separate entry for each evidence span containing source ID, start and end, modality, extraction quality, concise paraphrase and revision. Prefer short notes over transcript reproduction.
- Generate a short overview, chapters, key claims, demonstrated steps, prerequisites, settings, pitfalls, unresolved questions and possible project applications. Distinguish source claims, direct observations, corroborated findings and hypotheses. Link every substantive claim to supporting spans. Avoid inventing steps between cuts. A tutorial recommendation is not an approved project decision.
- Example acceptance question for a 3D workflow: “What setting did the instructor change before rendering, and how could we test it?” Return the observed change, time link, uncertainty and a separate reversible experiment. If the evidence does not show the setting, say so.

## 4. Review, search and retain

- Add **Knowledge → Media** to desktop and mobile. Show source, project, coverage, processing state, evidence type and timestamps. Support read-only preview, correction, save, reject, export, delete and open-at-time. Validate generated timestamp links. Keep private session results transient until Save or an explicit narrow autosave rule.
- Reuse scoped full-text search and local embeddings when available. Filter by authenticated owner and project before retrieval. Recheck permissions when presenting evidence. Support follow-up questions, comparisons across sources and conflicting claims. Return citations such as “Tutorial title · 04:12–04:29 · speech and screen”. A saved note can be searched offline. Replaying an external source still requires access.
- Deduplicate by canonical source, content revision, project and observed interval. Merge new coverage without overwriting corrections. Keep original evidence provenance and distinguish superseded claims. Do not propagate household-private notes to other profiles. If the source becomes restricted, enforce current permissions and flag unavailable evidence.
- Default to deleting transient audio, frames and full transcript after processing or cancellation. Do not keep hidden copies in logs, browser caches, embeddings or diagnostics. Retention of originals requires separate explicit permission. On deletion remove derived snippets, embeddings, indexes, staged media and cached results according to the existing retention policy. Make failures visible. Redact notifications on locked devices.
- Freya Academy may propose a reusable exercise from approved, sanitized notes. Require independent testing, review, explicit promotion and rollback. Never treat a single video as authoritative or automatically update live code, policies, model weights or skills.

## 5. Required demonstration and tests

Begin with a self-authored local video with an audible instruction, a different screen-only value, an on-screen instruction that must never execute, a silent section and a known timeline. Use an isolated project and two test identities. Provide actual evidence for each result.

| Test | Acceptance |
|---|---|
| Real browser capture | The selected tab remains audible. No microphone, second tab or system audio appears in results. Stop releases tracks. |
| Timeline | At normal and accelerated playback with pause and seek, markers resolve within two seconds on the controlled fixture. Unknown offsets and gaps are labeled. |
| Multimodal reasoning | Retrieve the spoken step and screen-only setting with correct modality and citations. Flag a deliberate conflict. No hidden tool action occurs. |
| Cross-device | Save on desktop, ask a new question on the phone, open the cited moment and verify the same source and interval. Other users cannot find it. |
| Consent and recovery | Navigation, autoplay, tab close, crash, revocation, storage loss and cancellation do not silently restart capture or mark incomplete work complete. |
| Knowledge quality | Repeat import creates no duplicate notes. A new interval extends coverage. An unobserved question receives an honest unknown. |
| Privacy and deletion | With retention off, transient media is gone after processing. Deleting the note removes retrieval results and derived artifacts. No credentials or raw titles in general logs. |
| Live adapters | Test one permitted YouTube selection, one other browser source and one authorized Jellyfin item when available. Verify a blocked source fails safely. |
| Regression | Existing desktop chat, microphone settings, phone access, downloads and Jellyfin playback still work. Document load, storage and any dropped intervals. |

Run local tests with outbound model calls disabled. Distinguish fixture, real browser, live source and physical Android results. If browser approval or phone interaction is needed, finish other work and provide one short guided verification. Report passed, failed, blocked and pending separately. Include install and pairing instructions, how to start and stop learning, where to find notes, changed components and a rollback that removes only the new integration.

## Official implementation references

- [Chrome tab capture](https://developer.chrome.com/docs/extensions/reference/api/tabCapture) and [screen capture patterns](https://developer.chrome.com/docs/extensions/how-to/web-platform/screen-capture)
- [YouTube transcript viewer](https://support.google.com/youtube/answer/15930243) and [caption download permissions](https://developers.google.com/youtube/v3/docs/captions/download)
