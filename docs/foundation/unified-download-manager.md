# Freya Foundation 2.0 — Unified download manager

**Status** · Adopted scope for planning. Implementation and deployment require local verification. This addendum leaves Reliable Task Execution v1 as the first release milestone.

[PC implementation and acceptance handoff](../handoffs/unified-download-manager.md)

## User outcome

Start a download from an authorized source on desktop or mobile, inspect its size and destination, approve the transfer, then monitor or pause it from either device. A phone disconnect leaves the PC in charge. A completed transfer becomes available for use only after verification and scanning. Downloading a model grants no permission to load it.

## Where it fits

| Existing work | Download responsibility | Evidence to proceed |
|---|---|---|
| WP-00/01 · Inventory and governance | Identify existing downloaders, roots, provider terms, secret storage and local changes. Document reuse decisions. | Reversible integration plan and baseline |
| WP-02/03 · Contracts and policy | Add typed capabilities to the existing broker. Scope operations by owner, project, source, destination, byte allowance and expiry. | Denial, isolation, revocation and audit tests |
| WP-04 · Persistent kernel | One Core task per transfer, with attempts, cancellation, checkpoints and reconciliation. | Restart and duplicate-delivery tests |
| WP-06/07 · Resources and isolation | Reserve storage, enforce bandwidth and foreground priority, isolate staging and scan files. | Disk pressure, path containment and quarantine tests |
| WP-08/09 · Reliability and evaluation | Keep transfer fixtures offline until the local reliability gate passes. | Fault suite and existing regression checks |
| WP-10 · Integrations | HTTP(S), GitHub Releases, Hugging Face models and datasets, and optional qBittorrent. | Provider-specific acceptance and permission review |
| WP-12 · Clients | Desktop, mobile and chat share queue, history, events, notifications and controls. | Cross-device tests, including physical-device status |
| WP-13/17 · Consumers | Supply verified artifacts to asset, model and update workflows. | Separate approval before import, execution, installation or activation |

## Authority and data flow

1. The authenticated client submits a typed intent. Core assigns identity and resolves a configured destination alias. Treat pasted links, file names, torrent metadata and remote descriptions as untrusted data.
2. The broker checks permission to inspect the source before network access. For a magnet, obtaining metadata can participate in a swarm. Explain that separately before discovery.
3. Show a preview with source, version, selected files, known size or hard ceiling, free space after reservation, destination, availability of integrity evidence, license status and any upload exposure. Record the approved scope. Default to no external traffic until permitted.
4. The existing scheduler reserves capacity and dispatches the provider. Keep the sole writable task ledger on Core. Providers report observations and maintain their own protocol state. A client may disconnect without cancelling a transfer.
5. Verify bytes against available evidence, scan in isolated staging, then publish a validated artifact to an approved local destination. Return the artifact ID and a private completion event. Record retention and cleanup separately.

## Proposed contracts

Adapt names to the live registry. Keep policy outside the language model.

| Capability | Scope |
|---|---|
| downloads.preview | Parse an intent locally. Resolve remote metadata only with an authorized route. |
| downloads.submit | Bind a preview, immutable selection, scope, budget and idempotency key to one logical job. |
| downloads.list / inspect / history | Return only the principal’s permitted records, including evidence and last-contact time. |
| downloads.pause / resume / cancel | Validate job revision and grant. Cancel stops activity and retains bytes pending a cleanup decision. |
| downloads.configure | Update limits, schedules, route requirements or seeding policy within an authorized scope. |
| downloads.remove / purge | Removing history and deleting bytes are separate actions. Require explicit confirmation of exact deletion targets. |

Keep a stable job ID, owner, project, source kind, pinned identity, safe display name, selection digest, destination alias, byte reservation, policy revision, timestamps, attempt generation, provider reference, checkpoint, last event sequence, scan and verification evidence. Store sensitive source material only in protected local storage. Keep durable events free of credentials, signed URLs, magnet strings, tracker passkeys and raw peer lists.

## State and recovery

- Primary path runs from preview through approval, queue, transfer, verification, scan and ready. Block, pause, interrupt, fail, cancel or quarantine explicitly. Distinguish lack of evidence from a successful check.
- Track torrent sharing separately as disabled, waiting, sharing or stopped. A ready artifact is compatible with a stopped sharing session. Never infer that a closed client stopped an external engine.
- Persist changes and their event together. After an uncertain submit, reconcile the provider using stable identity before retrying. Reject late results from obsolete attempts. Recover at the last trustworthy boundary.
- A user pause survives idle scheduling, network restoration and restart. A change in source, file selection, destination, network scope or approved ceiling requires revalidation before continuation.
- Keep optional adapters independently disableable. Core chat, ordinary local tasks and unrelated downloads remain usable during a provider outage.

## Torrent discovery and safety assessment

Discovery is a permanent part of the unified download manager. Keep it independently switchable and usable with a local catalog while the transfer engine is offline. Desktop, mobile and chat use the same scoped results. Browsing a listing never grants permission to download, announce to trackers, contact peers or upload data.

| Question | Evidence to display | What remains uncertain |
|---|---|---|
| Who published this? | Catalog origin, publisher identity, release reference and independently verified signature when available | An uploader name or source approval alone cannot authenticate the payload |
| Is it available? | Source-reported seeds, leechers, observation time and trend window | Counts can be stale, duplicated or manipulated |
| What has actually been checked? | Separate metadata findings, digest comparison, signature result, scanner outcome and timestamps | Unchecked content stays unknown. A clean scan is limited to the checks performed |

Show distribution and commercial-use terms separately. Do not combine these dimensions into a single safety score. A popular listing with conflicting evidence stays blocked. An official release with no availability data can still appear with availability marked unknown.

- **WP-03/10** · Register reviewed sources and enforce separate grants for catalog queries, source administration, peer metadata discovery, transfer and external reputation lookups.
- **WP-04/06/12** · Refresh allowed catalogs through Core with explicit network budgets and scoped caches. Share normalized results and filter state across authorized clients. Revalidate the selected item when creating a job.
- **WP-09/11** · Academy evaluates ranking and warnings against labeled fixtures. Verified outcomes can propose changes. Review, regression tests and rollback precede activation. Popularity, comments and model predictions cannot grant trust.

## Jellyfin media integration

**Foundation decision** · Jellyfin is the media server for Freya’s desktop and mobile clients. Support existing local collections independently of new downloads. A user can search an allowed library, start playback on the PC, resume on a phone and return to the PC with the same playback position. Keep Reliable Task Execution v1 as the first milestone.

| Work package | Responsibility | Acceptance evidence |
|---|---|---|
| WP-02/03 | Core checks the signed-in actor, linked Jellyfin user, permitted operation and library. | A restricted user cannot discover or play another user’s private items. |
| WP-04/06 | Track import attempts and storage reservations. Coordinate transcoding with foreground work. | Recovery creates one library copy, preserves the source and respects resource limits. |
| WP-07/10 | Validate media in staging. Use a version-compatible Jellyfin adapter for browsing, playback and indexing. | Unverified bytes never enter a watched root. Library playback works with downloads disabled. |
| WP-12 | Add Media to desktop and Freya Mobile, with search, Continue Watching, recent items, favorites and playback. | Physical phone and desktop share progress through the same Jellyfin account. |
| WP-09/11 | Keep synthetic regression tests for user isolation, import recovery and playback continuity. | Review failures without retaining private titles, viewing history or media in Academy data. |

### Ownership and permissions

Jellyfin owns catalog identities, library access, streams, user playback progress and watched state. Core owns Freya identity, permission checks, download evidence, import policy, attempts and notifications. Clients render the authorized view. Never infer account links from matching names. Separate browse, play, remote control, import and administration grants. Neither downloading media nor linking an account authorizes file deletion.

### Contract between Downloads and Media

A committed, scan-cleared media artifact can become an import candidate. Carry an opaque artifact ID, owner, approved target library, content digest, selection and evidence revision. The importing service resolves trusted local paths. Never send raw paths to mobile. Require explicit import approval or an existing scoped rule. Check who can see the destination before committing. Keep personal recordings private by default.

Track transfer completion, import and playback independently. Import states include awaiting review, staging, published, indexing, available, blocked and retryable failure. Use an idempotency key scoped to server, library and artifact version, with a per-file manifest. Confirm the item is visible to the intended user and has a playable media source before offering Play. Index failures must not trigger another download. Removing a download must leave the library copy intact.

### Availability

The Media view remains independent of torrent support. A disconnected server yields an explicit unavailable state while chat and downloads continue. Keep existing private access and require a separate verified media route for remote playback. Third-party metadata queries, remote playback control and new household account links require their own permissions.

### Library-first movie and television requests

**User outcome** · One natural-language request starts on desktop or Freya Mobile. Check the requesting user’s Jellyfin library first. If the requested content is playable, offer Play or Resume immediately. Otherwise, search permitted sources for only the missing items, acquire an eligible match under the applicable authorization, import it and send a single actionable notification when the requested scope is playable.

- **WP-02/03** · Bind title, release year or stable provider ID, edition, season and episode scope to the authenticated user. Enforce household restrictions, acquisition rights, approved sources, storage, quality, language, upload and spending limits. Resolve material ambiguities before dispatch.
- **WP-04/10** · Core owns the request and all child transfer references. Jellyfin is authoritative for user-visible availability. An optional catalog or request service can enrich matching. Avoid a second independent acquisition queue. Distinguish missing, inaccessible, unresolved and temporarily offline.
- **WP-06/12** · Expose shared request progress and cancellation across desktop, mobile and chat. Reuse existing scan, import, storage, seeding and notification controls. A transfer finishing is an intermediate event. Never mark a partial season complete.
- **WP-09/11** · Verify library hits cause zero external searches. Test ambiguous matches, duplicate requests, incomplete seasons, delivery retries and permissions using synthetic media. Keep viewing interests out of training and public logs.

## Browser media learning and the knowledge library

Adopt **Learn this tab** as an optional local knowledge source. [Implementation and acceptance handoff](../handoffs/browser-media-learning.md). One selected browser item, supplied transcript or authorized Jellyfin item yields project-scoped notes with timestamped evidence. Search the saved notes from desktop and mobile. Playback alone never grants permission to ingest media.

- **WP-02/03/07** · Bind each capture to the user, item, project, modalities, time limit and retention choice. Treat external media as untrusted evidence. Stop on source change. Keep microphone access separate.
- **WP-04/06/10** · Use Core jobs for local transcription, optional OCR and visual interpretation. Bound resource use and record coverage gaps. Keep temporary media on the configured media volume, outside watched roots. Do not persist original footage by default.
- **WP-05/12** · Reuse the existing scoped retrieval layer. Preserve source and time ranges, corrections, conflicting claims and deletion semantics. A new mobile conversation should retrieve the same authorized evidence with a working replay link.
- **WP-09/11** · Evaluate against known spoken and screen-only facts. A saved note is evidence for retrieval. Training, executing instructions and promoting a skill each require separate authority.

Ad awareness is part of the capture contract. Distinguish platform ad breaks, embedded sponsorships and ordinary content. Surface detection state, exclude ad material from default retrieval and Academy, hold ambiguity for review and preserve original timestamps. Resume only on the same authorized item. Test missed ads and false positives separately.

### Local speech, automatic ad skipping and cross-video knowledge

**Adopted scope** · [Implementation and evaluation](../handoffs/browser-media-learning.md#cross-video-knowledge). The knowledge library retrieves evidence across authorized sources and proposes project workflows. No model training is implied.

- **WP-02/03** · Separate capture, local analysis, knowledge retention, library synthesis and player control. Enable automatic skipping as an explicit preference for supported players during a selected learning session. When enabled, activate the player's own eligible Skip Ad control without asking again for each ad. Otherwise wait. Keep filtering independent of skipping.
- **WP-04/06/10** · One bounded local pipeline supports Watch with me, Study, Background, Audio only and Overnight. Reuse speech inference without opening the microphone. Compare available captions, independent speech recognition, acoustic events, OCR and visual demonstrations on the source timeline. Benchmark candidates on the actual hardware before selecting defaults.
- **WP-05/12** · Add project-scoped collections, search, compare and synthesis on desktop and mobile. Preserve evidence spans and dependency links back to source revisions. Report disagreements and gaps. Deduplicate derivative uploads before counting support. Recompute or withhold derived results after deletion, reclassification or permission changes.
- **WP-09/11** · Independently test numerical accuracy, temporal alignment, speaker separation, unsupported claims and ad control decisions. Require a reversible experiment and review before a proposed technique becomes an active skill. Record comparative results without exporting private media.

## Delivery order

Begin with deterministic fixtures and a single direct download. Prove restart, containment, verification and cross-client progress. Add pinned release and dataset adapters. Introduce torrent control behind an independent switch after authentication, outbound routing, stopping and seeding limits are tested. Enable each real provider only within its approved scope. Reuse the Academy regression suite for future provider upgrades.

Bring up Jellyfin first against an isolated test library, then approved existing folders, then the verified download import path. Validate physical-device playback before declaring remote streaming operational.
