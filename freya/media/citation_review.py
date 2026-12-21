"""Opt-in, offline quotation review for trusted hosts with media read access.

The host keeps a review for one authorized session and one catalog record. A
caller supplies only a proposed verbatim excerpt. A revision is never a grant.
This does not authenticate the recording, infer facts, fetch URLs or run tools.
Any intervening catalog write invalidates a pin, including an identical import.
There is deliberately no reconstruction from caller-supplied state.
"""
from dataclasses import dataclass, field
from hashlib import sha256
import json
import math
import re
import secrets
import stat
import threading
from typing import Callable

from .store import MAX_SECONDS, MAX_SEGMENTS, MAX_SEGMENT_TEXT, MediaStore, PROVIDERS


_DENIED = "Transcript quotation unavailable."
_MAX_QUOTE = 16
_FIELDS = {"media_id", "revision", "kind", "segments"}
_LINE = {"artifact_id", "start_ms", "end_ms", "text"}


def _require(ok):
    if not ok:
        raise PermissionError(_DENIED)


def _text(value, limit):
    _require(type(value) is str and 0 < len(value) <= limit
             and value == value.strip() and "\0" not in value)
    value.encode("utf8")
    return value


def _milliseconds(value):
    # Do not round a fabricated timestamp to a nearby valid boundary.
    _require(type(value) in (int, float) and math.isfinite(value)
             and 0 <= value <= MAX_SECONDS)
    ms = round(value * 1000)
    _require(ms / 1000 == value)
    return ms


@dataclass(frozen=True, slots=True)
class SpeechSegment:
    artifact_id: str
    start_ms: int
    end_ms: int
    text: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class TranscriptQuote:
    media_id: str
    revision: str
    segments: tuple[SpeechSegment, ...]
    kind: str = field(default="verbatim", init=False)
    evidence: str = field(default="speech", init=False)
    trust: str = field(default="untrusted-source", init=False)


def _mapping(obj, fields):
    _require(type(obj) is dict and len(obj) == len(fields))
    data = obj.copy()
    _require(all(type(k) is str for k in data) and data.keys() == fields)
    return data


def _requested(obj, media_id, revision):
    data = _mapping(obj, _FIELDS)
    _require(type(data["media_id"]) is str and data["media_id"] == media_id)
    _require(type(data["revision"]) is str and data["revision"] == revision)
    _require(type(data["kind"]) is str and data["kind"] == "verbatim")
    items = data["segments"]
    _require(type(items) is list and 1 <= len(items) <= _MAX_QUOTE)
    result = []
    # Bound the snapshot as well as the initial shape check.
    for item in items[:_MAX_QUOTE + 1]:
        line = _mapping(item, _LINE)
        ref = _text(line["artifact_id"], 26)
        _require(re.fullmatch(r"speech:[1-9][0-9]{0,18}", ref))
        start, end = line["start_ms"], line["end_ms"]
        _require(type(start) is int and type(end) is int
                 and 0 <= start < end <= MAX_SECONDS * 1000)
        _require(not result or start >= result[-1].end_ms)
        result.append(SpeechSegment(ref, start, end, _text(line["text"], MAX_SEGMENT_TEXT)))
    _require(1 <= len(result) <= _MAX_QUOTE)
    return tuple(result)


def _hash_row(digest, values):
    # JSON arrays preserve boundaries and distinguish numbers from text.
    digest.update(json.dumps(values, ensure_ascii=False, allow_nan=False,
                             separators=(",", ":")).encode("utf8") + b"\n")


def _sample(tx, media_id, nonce, wanted):
    source = tx.execute(
        "SELECT media_id, provider, source_ref, source_type, source_url, acquisition,"
        " created_at, title, creator, kind, media_type, root, relative, size, modified_ns, fingerprint,"
        " trust, duration FROM main.media WHERE media_id=? AND NOT EXISTS"
        " (SELECT 1 FROM main.media_tombstone WHERE media_id=?)", (media_id, media_id)
    ).fetchone()
    _require(source and source["trust"] == "untrusted-source"
             and source["provider"] in PROVIDERS and source["source_type"] == "media")
    _text(source["source_ref"], 2000)
    duration = source["duration"]
    last_ms = _milliseconds(MAX_SECONDS if duration is None else duration)
    digest = sha256(b"freya.transcript-quote.v1\0" + nonce)
    _hash_row(digest, tuple(source))
    selected = []
    count = 0
    for row in tx.execute(
        "SELECT segment_id, start, end, text, origin, evidence FROM main.media_segment"
        " WHERE media_id=? ORDER BY start, segment_id LIMIT ?", (media_id, MAX_SEGMENTS + 1)
    ):
        count += 1
        ident, start, end, text, origin, evidence = row
        _require(count <= MAX_SEGMENTS and type(ident) is int and ident > 0
                 and evidence == "speech")
        _text(origin, 120)
        begin, finish = _milliseconds(start), _milliseconds(end)
        _require(begin < finish <= last_ms)
        ref = f"speech:{ident}"
        line = SpeechSegment(ref, begin, finish, _text(text, MAX_SEGMENT_TEXT))
        _hash_row(digest, tuple(row))
        # Once the first ID matches, take consecutive rows, in source order.
        # IDs on their own can be reused by SQLite after transcript replacement.
        if len(selected) < len(wanted) and (selected or ref == wanted[0].artifact_id):
            selected.append(line)
    _require(count)
    return digest.hexdigest(), tuple(selected)


class TranscriptReview:
    """Trusted host helper. The callback must check the original live read grant.

    The callback is local, read-only and bound to one subject and session. Never
    give this object to requesters. Keep the revision in this host and open a new
    review on every grant change. Returned quotes remain untrusted speech.
    """

    def __init__(self, store: MediaStore, media_id: str, *, allowed: Callable[[str], bool]):
        _require(type(store) is MediaStore and type(media_id) is str
                 and re.fullmatch("[0-9a-f]{32}", media_id) and callable(allowed))
        self._store = store
        self._connection = store._connection
        self._media_id = media_id
        self._allowed = allowed
        self._nonce = secrets.token_bytes(32)
        self._lock = threading.Lock()
        self._closed = False
        self._pin, _ = self._observe(())

    @property
    def revision(self):
        return self._pin[1]

    def _stamp(self, tx):
        # Both counters are relative to this exact open catalog connection.
        # total_changes sees local writes, data_version sees other connections.
        _require(self._connection is self._store._connection and self._connection.in_transaction)
        path = self._store.path
        identity = None
        if str(path) != ":memory:":
            info = path.lstat()
            _require(stat.S_ISREG(info.st_mode) and info.st_ino)
            identity = (info.st_dev, info.st_ino)
        return (identity, tx.execute("SELECT total_changes()").fetchone()[0],
                tx.execute("PRAGMA main.data_version").fetchone()[0])

    def _observe(self, wanted):
        try:
            _require(not self._closed and self._allowed(self._media_id) is True)
            # Use the native lock and BEGIN IMMEDIATE. No UPDATE, import, FTS
            # snippet, summary, owner note or external lookup participates.
            with self._store.transaction() as tx:
                before = self._stamp(tx)
                revision, selected = _sample(tx, self._media_id, self._nonce, wanted)
                _require(self._allowed(self._media_id) is True and self._stamp(tx) == before)
            return (before, revision), selected
        except Exception:
            self._closed = True
            raise PermissionError(_DENIED) from None

    def verify(self, request: dict) -> TranscriptQuote:
        """Accept an exact quote and return freshly read source rows.

        Request keys are media_id, revision, kind ("verbatim") and segments.
        Each of the 1-16 consecutive timed segments must include artifact_id
        ("speech:N" as returned by media.recall), integer start_ms and end_ms,
        and the complete text. Search excerpts alone usually do not qualify.
        A new host session needs a fresh review even for unchanged source text.
        """
        _require(self._lock.acquire(blocking=False))
        try:
            proposal = _requested(request, self._media_id, self.revision)
            observed, selected = self._observe(proposal)
            if observed != self._pin:
                self._closed = True
                raise PermissionError(_DENIED)
            _require(selected == proposal)
            return TranscriptQuote(self._media_id, self.revision, selected)
        except Exception:
            raise PermissionError(_DENIED) from None
        finally:
            self._lock.release()
