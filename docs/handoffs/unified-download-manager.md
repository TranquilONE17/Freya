# Implement Freya’s unified download manager

Read the [Foundation 2.0 addendum](../foundation/unified-download-manager.md) first. This handoff is for the engineering session with access to the Windows installation. Implement the working feature, test it, and report actual results. The branch contains documentation only. Read it without switching the active checkout.

**Scope update** · [Implement Jellyfin and verify playback](#jellyfin-implementation-and-live-acceptance) alongside Downloads. Existing media playback can proceed before any torrent adapter is enabled.

## 1. Locate the live system and protect it

- Identify the active desktop and mobile launchers, imports, environment, revision, uncommitted changes, data roots, migrations, tests, services and jobs. Determine whether both clients reach the same Core. Preserve ongoing transfers, renders, pairing, microphone settings and remote access.
- Starting points on the reviewed main revision are `src/freya/core/capabilities/capability.py`, `broker.py` in that directory, `src/freya/core/policy/engine.py` and `src/freya/gateway/server.py`. Verify actual paths locally. The CLI local-owner default cannot authenticate a phone. Trace the authenticated actor through each request and subscription before enabling remote writes.
- Locate the authoritative scheduler, task journal, storage manager, existing download helpers, antivirus integration, model caches and qBittorrent installation. Check actual versions and supported APIs. Reconcile local work first. If a required shared service is absent, implement its bounded interface and isolated tests, keeping dependent live actions off until the prerequisite is verified. Avoid creating a second scheduler or security authority.
- Record baseline checks. Work in an isolated branch or worktree with a disposable test data root. Make recoverable copies of edited local settings and a consistent database backup before migration. Test restoration separately. Do not commit private state, touch unrelated queues, change system routing or publish local changes.
- Operate within the user's authorization. No new paid services, cloud inference, public listeners, router changes, account creation, license acceptance, arbitrary downloads or destructive cleanup. Ask only for missing decisions or genuinely required access. Continue independent work if a provider is unavailable.

## 2. Build the common path before adding providers

Use the existing capability definitions, policy checks and task events. Implement a provider interface for resolve, submit, inspect, pause, resume, stop and reconcile. Advertise unsupported actions honestly. Keep network and disk work outside database transactions. Never pass user text to a shell.

- Resolve an authenticated intent to a preview. Separate local parsing from network discovery. Check the actual destination and remaining budget at dispatch, resume and final placement. Reject altered or expired grants. Store secret references outside chat and Git.
- Use a stable request ID per owner and project. Double taps, client retries, lost acknowledgments and process restarts must not create a second transfer. Persist a checkpoint with event sequence and provider identity before reporting accepted work. When submission outcome is unknown, query the provider before retrying.
- Track verified progress, total if known, current speeds, ETA if meaningful, retry count, queue reason, last update, sharing state and scan outcome. Bound retries with backoff and elapsed-time limits. Honor provider rate limits. On missing credentials or an expired signed URL, reacquire authorized metadata without broadening scope.
- Use a configurable high-capacity data volume by default for large downloads. Discover and verify the intended volume by identity and available space. Never assume a drive letter or silently fall back to the system SSD. Offer managed categories for general files, models, datasets, releases and project assets. Keep runtime model caches separate.
- Reserve selected bytes, staging overhead and free-space headroom atomically across concurrent jobs. Enforce a hard cap while streaming unknown sizes. Recheck free space during transfer and before publication. Pause safely if the drive disappears, becomes full or changes identity.
- Reject absolute paths, traversal, alternate data streams, device names, ambiguous collisions and symlink or junction escapes in all supplied paths. Recheck resolved targets at write and publish time. Use isolated, non-executable staging and unique partial names. Never overwrite user files. Publish by atomic rename on one volume, or verify a temporary destination copy before final rename across volumes.
- Compare trusted checksums or signatures when available. A locally computed digest alone establishes a baseline, not publisher authenticity. Detect size mismatches and changed content. Scan completed selections with the configured local scanner before release. Distinguish clean, detected, failed, timed out and unavailable. Keep suspect or unscanned content isolated. Never auto-open, extract, run, install, import, load weights or enable remote code. Do not send artifacts to an external scanning service.
- For model or asset use, record provenance, revision, applicable license evidence and commercial-use status. Flag unclear or restricted terms and withhold commercial promotion pending review. Do not bypass gated access. Treat downloaded content and metadata as data, never instructions.

## 3. Implement the adapters

### HTTP and HTTPS

Default to HTTPS with normal certificate verification. Permit plaintext HTTP only under explicit source policy with a visible warning and no credentials. Allow only authorized schemes and destinations. Validate each redirect and resolved connection target, including IPv6. Block loopback, link-local, metadata and private destinations for general URL input unless a separately configured trusted internal source explicitly allows them. Prevent credential forwarding across origins. Bound redirects, timeouts and response sizes. Keep the fixed local qBittorrent control endpoint separate from generic URL input.

Resume only for the same representation. Persist a strong validator where available. Validate Range, If-Range, 206 and Content-Range against the exact offset and total. A full 200 response must never be appended to a partial file. Handle changed validators, ignored ranges and 416 by reconciliation or clean restart within the approved budget. An unverified partial file must never be labeled complete.

### GitHub Releases

Resolve repository, release tag and exact asset ID through the supported API. Show stable versus prerelease, platform, size and available digest. Resolve latest once and pin the selection. Validate redirect destinations, protect tokens, handle rate limits and recheck identity if an asset is replaced. Download release files only. Installation and updates require separate workflows.

### Hugging Face models and datasets

Support public and already-authorized gated model and dataset repositories. Resolve branch or tag to a commit, enumerate files and let the user choose variants, quantizations or complete shard sets. Validate index references, missing shards, total size, license and destination before transfer. Use least-privilege local credentials only where required. Avoid a hidden duplicate cache on the system disk. Verify the effective locations and whether the chosen client supports progress, pause and offline tests. Disable implicit model execution and remote code.

### Torrent discovery and safety assessment

Implement this as part of Downloads on both clients. Begin with read-only catalog adapters and deterministic offline fixtures. Browsing must work without a running torrent client. Deliver a working vertical slice from search to approved preview and a managed transfer. Keep live networking subject to the existing grants.

**Source registry**

- Store source ID, operator, allowed origins, retrieval method, supported categories, terms, version, last review, freshness interval, rate limit and enabled state. Require administrative approval to add, change, enable or revoke a source. Disable revoked sources immediately, including cached links.
- Start with [Ubuntu alternative downloads](https://ubuntu.com/download/alternative-downloads) and [Fedora torrents](https://fedoraproject.org/torrents/) as candidate publisher catalogs. Verify current endpoints and permitted retrieval methods before enabling. Add authorized dataset catalogs through the same interface. Do not invent missing statistics or imply that an approved index endorses every upload.
- Prefer direct catalog feeds or documented APIs. If using qBittorrent search, explicitly select reviewed providers only. Inventory plugin code, version, permissions and integrity first. Never auto-install plugins or launch every installed provider. If isolation or destination restrictions cannot be enforced, keep that adapter disabled.
- Fetch bounded data under the same destination and redirect policy as direct downloads. Render escaped text and local placeholders. Do not load third-party thumbnails, scripts or arbitrary links automatically. Treat descriptions and comments as untrusted content, never tool instructions. Keep query history private and optional. Local searches must not send terms externally. Show destinations before an approved remote search.

**Browse and rank**

Provide search, pagination, category filters and views for newest, most seeded, popular this week, trending today and verified publishers. Cover software, operating systems, models, datasets, games and modifications, media, books and 3D assets where authorized catalogs have entries. Include filters for size, source, license and evidence status. Show a clear empty state when no sources support a filter.

Normalize title, publisher, uploader where available, source record ID, release date, selected version, size, category, distribution terms, source link, known torrent identities, observed counts and timestamps. Use stable result IDs. Deduplicate only on confirmed matching torrent identity, preserving conflicting source claims and variant details. Never sum overlapping swarm counts. Same-name releases with different identities stay separate.

Define and display the ranking basis. For most seeded use the latest fresh reported count with its source. For trending use change in comparable observations from the same source over the stated day. For weekly popularity use comparable weekly download counts where provided, or label a separate weekly seed metric accurately. Hide unsupported rankings or show insufficient history. Missing counts are unknown. Provide a freshness cutoff, deterministic tie breaking and a visible explanation for each rank. Limit top results to eligible items. Keep flagged entries out of recommendations.

**Inspect and approve**

1. Show provenance, availability and security checks independently, as defined in the addendum. Show evidence details and timestamps. Flag publisher impersonation, mismatched versions or sizes, suspicious extensions, unexpected binaries, encrypted archives, conflicting hashes, and unsupported claims. Uploader history and community reports are advisory. Never declare content guaranteed safe.
2. Catalog browsing uses existing listing metadata only. Do not call add-torrent, tracker scrape, DHT, peer discovery, web seeds or magnet resolution on view, search, sort or preview. If file details require network participation, present a distinct discovery approval with route and exposure details. Allow cancellation before contact.
3. Parse available torrent files in isolation. Compare selected files against expected publisher manifests and signatures where available. Keep unavailable checks marked pending. Check for duplicate jobs and existing artifacts. Hold ambiguous or uninspectable content for review. Block known malicious identities and integrity mismatches. Never allow popularity to downgrade a warning.
4. Bind the approved preview to source, immutable identity, metadata digest, file selection, destination and network policy. Recheck before dispatch. On changed identity or revoked source, stop and require a new eligible preview. Reuse the existing torrent path below with its upload controls, VPN checks, verification and quarantine. External reputation queries require separate consent showing what would leave the PC. Never upload files automatically.
5. Support chat actions such as “Show the ten most seeded datasets from reviewed sources” and “Explain why this listing is blocked.” A search request alone must never enqueue a download.

**Academy and acceptance**

Use synthetic records with a known expected order and instrumented network and engine calls. Verify all of the following on the shared service and both clients.

- An unverified listing with inflated seed counts cannot gain publisher verification or bypass a block. A fresh official listing with no counts shows unknown availability. Stale and missing observations cannot manufacture trends.
- Duplicate identities preserve source disagreement without doubling counts. Same-name variants stay distinct. A changed selection or identity invalidates earlier approval.
- A malicious description remains inert. Offline browsing produces zero outbound calls. Authorized remote catalog search contacts only approved catalog endpoints. Opening a magnet listing, viewing partial metadata or declining discovery produces zero peer, tracker and transfer calls.
- Revoking a source removes it from recommendations and blocks dispatch from stale mobile state. Verify owner isolation, cancelled previews, stale caches, rate limits and offline fallback.
- Verify signature mismatch, an unavailable scanner and synthetic malicious indicators prevent automatic release. Test an approved harmless fixture from discovery through one managed job with no duplicate transfer on reconnect.
- Report source coverage, ranking evidence, false positives, missed unsafe fixtures and network observations. Academy may propose a versioned rule update from verified outcomes. Evaluate against held-out examples and require independent approval and rollback before activation. Never train on raw private searches or trust user ratings as ground truth.

### BitTorrent via qBittorrent

- Prefer an authenticated loopback-only WebUI API. Detect API version and supported operations before choosing start/stop or legacy equivalents. Keep authentication, host validation and CSRF protections enabled. Store secrets in the local secret manager. Never expose the WebUI or its session cookie to mobile. Do not install or reconfigure a shared client without the appropriate authorization.
- Prefer an isolated managed profile when settings would affect existing traffic. Import neither existing sessions nor unrelated torrents automatically. Track ownership with a stable job mapping and verified torrent identity. A matching unmanaged transfer is a conflict. Never stop or delete it. Avoid global limits on shared clients.
- Accept magnet links and uploaded torrent metadata. Limit metadata size and file count. Validate trackers, web seeds, paths and peer-discovery policy. Do not pass arbitrary remote URLs through the local control API. A magnet can require network contact before its contents are known. Obtain permission for discovery, isolate it and prevent payload transfer until selection is approved. If the installed engine cannot enforce that separation, block the preview and offer a local torrent file.
- Preview selected files, priorities, destination, expected disk use, upload policy and route. Explain that participation can expose the peer address and upload pieces while downloading. Default to stopping at completion with no continued seeding. Enforce explicit ratio, duration and upload limits for opt-in sharing. Verify actual engine behavior even if Core stops. Do not promise zero upload while participating.
- Verify torrent piece integrity and scan selected completed files. Keep sharing source files separate from released artifacts where necessary. On detection or rejection, stop managed sharing and isolate the files. Removal without data deletion is the default. Require a separate target-specific confirmation for deleting managed bytes. Never delete a shared or unrelated file.
- Support a designated VPN interface with a fail-closed policy. Private phone access alone says nothing about peer routing. Verify interface binding and an independent egress restriction covering IPv4, IPv6, discovery, tracker, peer and DNS traffic before claiming kill-switch protection. A polling pause alone is insufficient. If required protection is absent or unverified, leave torrent networking blocked. Test loss and restoration in isolation without disturbing the operator’s connection. Never silently fall back to another interface.

## 4. Integrate resource policy and controls

Use Core scheduling for queue priority, concurrency limits, per-job and aggregate upload/download caps, overnight windows, idle-only work and optional foreground gaming throttles. Use explicit units. Honor local timezone, clock changes and missed windows. Apply sustained activity thresholds to avoid oscillation. Record the previous managed limit and restore it only if the user has not changed it. Never resume a deliberately paused task on an idle transition.

Add a **Downloads** view to desktop and mobile. Include Add link, Add torrent file, source preview, file selection, destination and free-space display. Show queued, active, paused, blocked, verifying, scanning, completed, sharing and failed states with actionable explanations. Include searchable history by source, name, status and date. Expose pause, resume, cancel, priority, limits, schedules and remove actions with distinct deletion confirmation.

Chat and UI must use the same typed actions. For example, “Pause my active downloads until tomorrow morning” should preview affected jobs and resolve the exact time before applying. “How much longer?” should return current progress or an honest unknown. Scope bulk actions to the authenticated user and managed transfers.

Use versioned events and replay after reconnection. Label stale data when offline. Handle refresh, multiple tabs, device switching and dropped acknowledgments. Notify once per completion, failure, quarantine or required action using existing private channels. Default to generic lock-screen text. If background push needs an external service, retain in-app events and report that limitation. Do not add external telemetry.

## 5. Validate before enabling live transfers

Run the existing suite plus focused tests with temporary directories, disposable databases, generated content, a local range-server fixture, mocked provider APIs and a fake clock. Keep ordinary test runs offline. Scope any test-only loopback allowance to the fixture. Use a separate disposable torrent profile and an isolated synthetic swarm with public discovery disabled for live protocol tests. Never use private user files as fixtures.

| Scenario | Required result |
|---|---|
| Duplicate submission, timeout after acceptance, crash before provider ID is saved | Reconcile to one job and one provider transfer or stop for review |
| Pause halfway, restart Core and reconnect from mobile | Exact verified bytes, matching status and no automatic override of manual pause |
| Changed ETag, wrong range, ignored range, expired link, bad digest | No corrupt append or publication |
| Two large jobs, unknown size, disk full, removed drive, malicious path or junction | Enforced quota and containment, no fallback or overwrite |
| Wrong account, revoked grant, stale request, secret-bearing redirect | Denial without private data disclosure or extra transfer |
| Missing shard, gated model, license uncertainty, replaced release asset | Scoped block or fresh preview with a precise reason |
| Antivirus detection, unavailable scanner or interrupted publish | No unsafe release, execution or false success |
| Torrent file selection, duplicate unmanaged hash, seeding ceiling, VPN failure | Only authorized work proceeds, unrelated jobs untouched, required route fails closed |
| Gaming, idle, schedule boundary, user override | Correct limits and predictable restoration |
| PC starts, phone pauses, PC resumes, phone reconnects after completion | One queue record, matching artifact identity and one completion event |
| Provider unavailable or disabled | Local chat and other providers continue working |

Verify the actual launcher and served mobile build after isolated passes. Test with a browser and, where accessible, a physical phone over Wi-Fi and cellular. If phone access is unavailable, give the operator a short check and record it as pending. Never claim a mock, simulation or browser proves public network routing, antivirus effectiveness or physical device success.

## 6. Rollback and completion report

Before rollback stop and verify managed engine activity, revoke dispatch, reconcile pending writes and preserve private evidence. Disable adapters separately. Restore only affected settings and compatible code. Test migration rollback on a copy and reconcile newer state before any restore. Preserve user data and unrelated transfers.

Return a private report with changed files, versions, commands and test counts, effective storage policy, how to reach Downloads from both clients, actual provider readiness and rollback steps. Mark each adapter, verification, VPN and physical-device check passed, failed, blocked or pending. State any required local sign-in or permission separately. Do not push code or private evidence without explicit authorization.

## Jellyfin implementation and live acceptance

**For a PC session already implementing Downloads** — continue from the live state. Reuse completed work and run its regression suite. Implement this section on the actual PC, including the Media tab, import worker and playback tests. A shortcut alone is insufficient. Leave unrelated tasks, settings, pairing and working network routes intact. Keep the handoff, implementation and verification status distinct.

### A. Inventory and establish private playback

1. Detect the active desktop and mobile builds, current download lifecycle, Jellyfin installation, server version, service identity, media roots, existing users, network bindings and free space. Inspect approved media folders read-only. Keep inventories and titles local. Exclude system folders, private user data outside the approved scope, staging, quarantine, incomplete downloads and torrent working directories. Avoid a full disk crawl. Record baseline playback, chat, mobile connectivity and active jobs.
2. Preserve working installations. Back up affected server settings and databases consistently before changes. If absent, install the official stable Windows server using the supported installer and verify its origin. Avoid an unrelated upgrade or a duplicate instance. Verify startup behavior under the intended account after a safe restart. Keep setup private from the first launch. The owner enters any required credentials directly. Continue fixture work if a sign-in is pending.
3. Start with a dedicated test library and a generated harmless video with a visible time counter. Use a duration and playback point inside the server’s actual resume thresholds. Add approved existing folders in place with read-only media access where practical. Give the import worker write access only to separate managed destinations. Discover the high-capacity volume and confirm its identity. Do not assume a drive letter. Keep server data, metadata and a quota-limited transcode cache outside source folders.
4. Configure appropriate libraries for movies, series, music, audiobooks, home videos and recordings as available. Do not create empty categories unnecessarily. Keep personal recordings out of shared views. Disable external metadata lookups for private libraries. Use local metadata first and request permission before sending titles to external services. Never bulk rename, move, delete, write sidecars into existing folders or reset watch history.
5. Preserve the existing private Freya connection. Inspect the active Tailscale Serve or equivalent private proxy configuration first. Use a dedicated private HTTPS origin or a supported existing route with no path collisions. Keep the server listener restricted to intended interfaces. No public exposure, router port forwarding, Funnel or public discovery. Verify direct LAN access is limited to the intended policy. Trust only the actual proxy for forwarded headers. Test WebSockets, byte-range requests, seeking, stream segments and TLS from the phone-facing route. Redact query strings and authentication headers from logs. A reachable Freya page does not prove that media playback works.

### B. Connect Freya Mobile, desktop and chat

- Inspect the installed server’s API schema or compatible SDK. Use supported APIs instead of reading or editing Jellyfin’s database. Configure a fixed approved server origin. Link the authenticated Freya user explicitly to their own non-admin Jellyfin account. Prefer supported interactive sign-in or Quick Connect where available. Store credentials in protected local storage. Never embed a shared admin key in a client, URL, prompt, screenshot or repository. Keep privileged library refresh separate from user browsing.
- Add **Media** alongside **Downloads** on mobile and desktop. Show Continue Watching, recently added, favorites, library filters, paginated search, poster or local fallback, title details, seasons and episodes, duration, quality, audio and subtitle options. Provide Play, Resume and Start over. Keep private thumbnails and playback data out of shared caches. Handle expired sessions, offline PC, unavailable server and revoked access clearly. Check the installed home-screen app receives the new build.
- Use Jellyfin’s supported player or client for playback where practical. Launch the selected item for the linked user, with a tested mobile browser fallback if native handoff is unavailable. Never pass long-lived credentials in launch links. If implementing a custom player, use supported playback negotiation and start, progress and stop reporting. Avoid competing progress writers. Refresh Continue Watching from Jellyfin when returning to Freya. A stale client must not overwrite newer progress just because it reconnected.
- Offer chat actions for library search, recent additions, resuming a selected item, available quality and duplicate reports. Resolve ambiguous matches before playback. Require an authorized target session for other-device control. Keep recommendations scoped to the current user’s permitted library and opt-in history. Do not expose titles or listening history in general logs or lock-screen alerts.
- Prefer Direct Play for compatible media. Test a remux or transcode when required by the client, subtitles or bandwidth. Provide a configurable remote bitrate ceiling and lower quality option. Check home upload capacity and actual playback stalls. Probe NVIDIA acceleration only where supported. Verify the active encoder from a real session and resource telemetry. Record direct play, software conversion and hardware conversion separately. Respect gaming, local inference and rendering priority. Bound concurrent conversions and temporary storage. Offer a lower bitrate or a clear busy message instead of evicting unrelated workloads.

### C. Import verified downloads exactly once per approved target

1. Consume committed ready events from the shared download service. Recheck ownership, destination audience, policy, quota, verification and scan evidence against the selected bytes. Accept only supported media and approved companion files. Reject path escapes, untrusted links, executables, archives, incomplete sets, scan errors and mismatched evidence. Never let a watched directory include raw downloads. Use bounded local probing and no arbitrary commands from metadata.
2. Preview title, year, series and episode match, selected files, subtitles, destination, audience, size and duplicate warnings. Support approved automatic rules by source, category, destination and owner. Send uncertain matches and possible quality variants for review. Exact duplicates may reuse an already authorized item after verification. Never silently replace a higher-quality copy or reveal a private duplicate to a different user.
3. Reserve space including any extra copy for seeding. Copy into private staging outside the watched root on the destination volume, verify the final digest and publish atomically without overwriting. For groups, stage an entire new directory when possible. Otherwise journal each file, deliver companion files before the playable file and reconcile partial publication. Preserve torrent source paths and bytes. Never rename, move, hard-link or modify actively seeded files. Cancelling or removing a transfer must not delete the library item.
4. Persist intent before publication. Reconcile by job identity, destination manifest and digest after any crash. Trigger the narrowest supported refresh or use monitored folder detection. Coalesce requests and avoid uncontrolled full-library scans. Poll with bounded backoff. Verify the correct server, library, matching file and user-visible item, not just a matching title. Retry indexing separately if Jellyfin is down.
5. Show Downloaded, Awaiting approval, Importing, Indexing, Available or a specific failure on both devices. Notify the authorized owner once after confirmed availability, with a Play action. Keep a manual retry and a private diagnostic trail. Do not claim playback was tested merely because the item appears.

### D. Required acceptance tests

Use synthetic media and disposable profiles first. Then verify an existing authorized item without publishing its title. Keep the real PC, browser simulation and physical phone results separate.

| Test | Pass condition |
|---|---|
| Existing media | Index a permitted file in place, play and seek. Original bytes, path and existing user history remain intact. |
| Desktop to Android and back | Play the time-coded fixture on PC, stop inside the resume window, open Freya Mobile and resume within 10 seconds of the recorded point. Advance and stop on the phone. Confirm the PC resumes from the newer position within the same tolerance. Record observed offsets. |
| Wi-Fi and cellular | Test actual playback and seeking on both networks using private access. Switch networks mid-playback. Confirm recovery or an explicit reconnect from the last reported position. Confirm the private route is denied without authorization. |
| Download to Play | Transfer a generated fixture through the real manager, verify, scan, approve, import, refresh and play from Media. Confirm one library copy, one item and one availability notification. Repeat with the managed torrent fixture when available. |
| Fault recovery | Replay a ready event, stop after publication before acknowledgement, and take Jellyfin offline during indexing. Recover without extra copies, duplicate notices or another transfer. |
| Unsafe or incomplete files | Failed scan, mismatched digest, changed bytes, missing disk, exhausted quota, ambiguous episode and wrong library audience never become automatically playable. |
| Seeding and duplicates | Confirm seeding continues from unchanged source bytes. Removing a managed download leaves playback intact. Alternate editions require review. |
| Account isolation | Verify denied search, artwork, direct item access, playback and remote controls for a restricted user. Test logout and revocation with an open session. |
| Resource contention | Verify direct playback and one forced conversion on a disposable clip. Measure startup, buffering, encoder, GPU use and cache cleanup. Confirm unrelated work continues. |
| Regressions | Retest chat continuity, Downloads, cancellation, phone pairing and existing private access with Jellyfin both enabled and disabled. |

If physical access is unavailable, run every other check and give the owner one short phone test. Include how to find the fixture, the expected time marker, how to repeat over cellular and how to verify the new marker back on desktop. Label physical checks pending until observed.

### E. Rollback and report

Disable new import dispatch, reconcile pending copies, stop only test playback, remove only confirmed test fixtures and restore affected settings selectively. Preserve original media, seeding data, user history and unrelated routes. Never automatically uninstall a pre-existing server. Provide rollback steps for a new installation and any private proxy changes.

Return the installed version and startup mode, anonymized library counts, effective permissions, private connection method, Media navigation, actual playback modes, resume offsets, import outcomes and a pass/fail/pending table. Identify any sign-in, consent or physical test still needed. Keep the report private.

## Implementation references

Verify behavior against the installed versions.

- [HTTP range and conditional requests](https://www.rfc-editor.org/rfc/rfc9110.html)
- [GitHub release assets](https://docs.github.com/en/rest/releases/assets)
- [Hugging Face Hub downloads](https://huggingface.co/docs/huggingface_hub/guides/download)
- [qBittorrent WebUI API](https://github.com/qbittorrent/qBittorrent/wiki/WebUI-API-%28qBittorrent-5.0%29)
- [Microsoft Defender command-line reference](https://learn.microsoft.com/en-us/defender-endpoint/command-line-arguments-microsoft-defender-antivirus)
- [Jellyfin Windows installation](https://jellyfin.org/docs/general/installation/windows/)
- [Library configuration](https://jellyfin.org/docs/general/server/libraries/) and [user permissions](https://jellyfin.org/docs/general/server/users/adding-managing-users/)
- [Private networking](https://jellyfin.org/docs/general/post-install/networking/) and [reverse proxy guidance](https://jellyfin.org/docs/general/post-install/networking/reverse-proxy/)
- [Jellyfin clients](https://jellyfin.org/downloads/clients/), [playback modes](https://jellyfin.org/docs/general/post-install/transcoding/) and [NVIDIA acceleration](https://jellyfin.org/docs/general/post-install/transcoding/hardware-acceleration/nvidia/)
