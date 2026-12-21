"""Versioned, opt-in in-process quotation display. No production registration.

A trusted host constructs one review, one live identity/scope/grant check and
one private local channel per display attempt. The binding is a correlation
label, NOT a permission or credential. Use TranscriptReview.verify as verify
and verify_now on the same original catalog and session. Both transport and
render callbacks belong to the trusted application, never to model output.

The last verification occurs synchronously at the display boundary. The
renderer must display plain text immediately, not HTML/Markdown, and not
cache, retry, execute or asynchronously redisplay the result. This module
does not provide remote authentication or atomicity with a GUI event loop.
"""
from dataclasses import dataclass, field
from hashlib import sha256
import json
import math
import re
import secrets
import threading
import time
import unicodedata

VERSION = "freya.citation.display.v1"
_MAX_WIRE = 262144
_DENIAL = "Quotation display unavailable."
_LABELS = {"kind": "verbatim", "evidence": "speech", "trust": "untrusted-source"}
_BIDI = {"LRE", "RLE", "LRO", "RLO", "PDF", "LRI", "RLI", "FSI", "PDI"}


class DisplayDenied(PermissionError):
    pass


def _require(ok):
    if not ok:
        raise DisplayDenied(_DENIAL)


def _hex(value, length):
    return type(value) is str and re.fullmatch("[0-9a-f]{%d}" % length, value) is not None


def _shape(obj, names):
    _require(type(obj) is dict and obj.keys() == set(names.split()))
    return obj


def _wire(obj):
    data = json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")
    _require(0 < len(data) <= _MAX_WIRE)
    return data


def _parse(raw):
    _require(type(raw) is bytes and 0 < len(raw) <= _MAX_WIRE)
    value = json.loads(raw.decode("utf-8"))
    _require(_wire(value) == raw)
    return value


def _quote(obj):
    q = _shape(obj, "media_id revision kind segments")
    _require(_hex(q["media_id"], 32) and _hex(q["revision"], 64)
             and q["kind"] == "verbatim")
    items = q["segments"]
    _require(type(items) is list and 1 <= len(items) <= 16)
    seen = set()
    previous = 0
    for row in items:
        row = _shape(row, "artifact_id start_ms end_ms text")
        ref, start, end, text = (row[k] for k in ("artifact_id","start_ms","end_ms","text"))
        _require(type(ref) is str and re.fullmatch(r"speech:[1-9][0-9]{0,18}", ref)
                 and ref not in seen and type(start) is int and type(end) is int
                 and previous <= start < end <= 2**53-1)
        _require(type(text) is str and 0 < len(text) <= 2000 and text == text.strip())
        # Fail closed for control and directional formatting instead of
        # changing the exact words or embedding active markup in a renderer.
        _require(all((unicodedata.category(c) != "Cc" or c in "\n\t")
                     and unicodedata.bidirectional(c) not in _BIDI for c in text))
        text.encode("utf-8")
        seen.add(ref)
        previous = end
    return q


def _snapshot(proposal):
    return _wire(_quote(_parse(_wire(proposal))))


def _commit(binding, nonce, proposal):
    return sha256(b"freya-citation-display-v1\0" + binding.encode("ascii")
                  + nonce.encode("ascii") + proposal).hexdigest()


@dataclass(frozen=True, slots=True)
class DisplayLine:
    artifact_id: str
    start_ms: int
    end_ms: int
    text: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class PlainQuotation:
    media_id: str
    revision: str
    segments: tuple[DisplayLine, ...]
    kind: str = field(default="verbatim", init=False)
    evidence: str = field(default="speech", init=False)
    trust: str = field(default="untrusted-source", init=False)


def _verified(verify, proposal):
    # Accept only exact native rows and labels, never a model-supplied
    # "verified" flag, display formatting, summary or inferred assertion.
    wanted = _parse(proposal)
    actual = verify(_parse(proposal))
    _require(all(getattr(actual, k) == v for k, v in _LABELS.items()))
    result = {"media_id":actual.media_id,"revision":actual.revision,"kind":actual.kind,
              "segments":[{"artifact_id":r.artifact_id,"start_ms":r.start_ms,
                           "end_ms":r.end_ms,"text":r.text} for r in actual.segments]}
    _require(_snapshot(result) == proposal)
    return PlainQuotation(wanted["media_id"], wanted["revision"],
                          tuple(DisplayLine(**r) for r in wanted["segments"]))


def _time(clock):
    value = clock()
    _require(type(value) in (float,int) and math.isfinite(value))
    return value


def _ttl(ttl):
    _require(type(ttl) in (int,float) and math.isfinite(ttl) and 0 < ttl <= 30)
    return ttl


class CitationDisplayHost:
    """One single-use binding; receipt without text followed by native quote."""
    def __init__(self, *, binding, verify, live, clock=time.monotonic, ttl=15):
        _require(_hex(binding,64) and callable(verify) and callable(live) and callable(clock))
        self._binding, self._verify, self._live, self._clock = binding,verify,live,clock
        self._ttl = _ttl(ttl)
        self._lock = threading.Lock()
        self._closed = False
        self._offer = None

    def close(self):
        """Trusted owner discards an outstanding preview on disconnect."""
        _require(self._lock.acquire(blocking=False))
        try:
            self._offer = None
            self._closed = True
        finally:
            self._lock.release()

    def exchange(self, raw):
        _require(self._lock.acquire(blocking=False))
        try:
            _require(not self._closed and self._live() is True)
            request = _parse(raw)
            _require(type(request) is dict and request.get("version") == VERSION
                     and request.get("binding") == self._binding
                     and _hex(request.get("nonce"),32))
            nonce = request["nonce"]
            common = dict(version=VERSION,binding=self._binding,nonce=nonce)
            now = _time(self._clock)
            if request.get("action") == "prepare":
                _shape(request,"version binding nonce action quote")
                _require(self._offer is None)
                proposal = _snapshot(request["quote"])
                ticket = secrets.token_hex(32)
                commitment = _commit(self._binding,nonce,proposal)
                _verified(self._verify,proposal)
                _require(self._live() is True and now <= _time(self._clock) < now+self._ttl)
                self._offer = (nonce,ticket,commitment,proposal,now,now+self._ttl)
                return _wire(dict(common,action="prepared",ticket=ticket,commitment=commitment))
            _shape(request,"version binding nonce action ticket commitment")
            _require(request["action"] == "consume" and self._offer is not None)
            old_nonce,ticket,commitment,proposal,issued,expires = self._offer
            self._offer = None
            self._closed = True  # consume once even if verification fails
            _require(nonce == old_nonce and request["ticket"] == ticket
                     and request["commitment"] == commitment and issued <= now < expires)
            _verified(self._verify,proposal)
            _require(self._live() is True and now <= _time(self._clock) < expires)
            return _wire(dict(common,action="display",ticket=ticket,commitment=commitment,
                              quote=_parse(proposal),evidence="speech",trust="untrusted-source"))
        except BaseException as exc:
            self._offer = None
            self._closed = True
            if not isinstance(exc,Exception):
                raise
            raise DisplayDenied(_DENIAL) from None
        finally:
            self._lock.release()


class CitationDisplayClient:
    """Trusted versioned client: parse both replies and recheck before render."""
    def __init__(self, *, binding, exchange, verify_now, live, clock=time.monotonic, ttl=15):
        _require(_hex(binding,64) and all(callable(x) for x in (exchange,verify_now,live,clock)))
        self._binding,self._exchange,self._verify_now,self._live,self._clock = (
            binding,exchange,verify_now,live,clock)
        self._ttl = _ttl(ttl)
        self._lock = threading.Lock()
        self._used = False

    def display(self, proposal, show):
        """Invoke the trusted plain-text renderer once, never return cached text."""
        _require(self._lock.acquire(blocking=False))
        try:
            _require(not self._used and callable(show))
            self._used = True
            _require(self._live() is True)
            now = _time(self._clock)
            snapshot = _snapshot(proposal)
            nonce = secrets.token_hex(16)
            commitment = _commit(self._binding,nonce,snapshot)
            common = dict(version=VERSION,binding=self._binding,nonce=nonce)
            def gate():
                _require(self._live() is True and now <= _time(self._clock) < now+self._ttl)
            def reply(msg, fields, action):
                value = _shape(_parse(self._exchange(_wire(msg))),fields)
                _require(all(value[k] == v for k,v in common.items())
                         and value["action"] == action and value["commitment"] == commitment
                         and _hex(value["ticket"],64))
                return value
            first = reply(dict(common,action="prepare",quote=_parse(snapshot)),
                          "version binding nonce action ticket commitment","prepared")
            gate()
            second = reply(dict(common,action="consume",ticket=first["ticket"],commitment=commitment),
                           "version binding nonce action ticket commitment quote evidence trust","display")
            _require(second["ticket"] == first["ticket"] and second["evidence"] == "speech"
                     and second["trust"] == "untrusted-source"
                     and _snapshot(second["quote"]) == snapshot)
            gate()
            # The native verifier must itself recheck the original grant
            # while sampling the source. Do not call an application gate
            # after the last source observation: a misbehaving gate could
            # alter the catalog before display.
            quotation = _verified(self._verify_now,snapshot)
            _require(now <= _time(self._clock) < now+self._ttl)
            show(quotation)
        except Exception:
            raise DisplayDenied(_DENIAL) from None
        finally:
            self._lock.release()


def display_transcript(review, proposal, show, *, live, ttl=15):
    """Wire the native R13 verifier into one private in-process display.

    Both checks use the exact same host-retained TranscriptReview. The caller
    supplies the original current owner/session/scope gate and a synchronous
    plain-text renderer. No endpoint registration or separate client grants.
    """
    from .citation_review import TranscriptReview
    _require(type(review) is TranscriptReview)
    binding = secrets.token_hex(32)
    host = CitationDisplayHost(binding=binding, verify=review.verify, live=live, ttl=ttl)
    try:
        client = CitationDisplayClient(binding=binding, exchange=host.exchange,
                                       verify_now=review.verify, live=live, ttl=ttl)
        client.display(proposal, show)
    finally:
        host.close()
