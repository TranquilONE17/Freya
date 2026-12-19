# Implement Freya’s unified download manager

Read the [Foundation 2.0 addendum](../foundation/unified-download-manager.md) first. This handoff is for the engineering session with access to the Windows installation. Implement the working feature, test it, and report actual results. The branch contains documentation only. Read it without switching the active checkout.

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

## Implementation references

Verify behavior against the installed versions.

- [HTTP range and conditional requests](https://www.rfc-editor.org/rfc/rfc9110.html)
- [GitHub release assets](https://docs.github.com/en/rest/releases/assets)
- [Hugging Face Hub downloads](https://huggingface.co/docs/huggingface_hub/guides/download)
- [qBittorrent WebUI API](https://github.com/qbittorrent/qBittorrent/wiki/WebUI-API-%28qBittorrent-5.0%29)
- [Microsoft Defender command-line reference](https://learn.microsoft.com/en-us/defender-endpoint/command-line-arguments-microsoft-defender-antivirus)
