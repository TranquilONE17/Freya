"""Observe one synthetic sharing relationship across independent owners.

The host owns both verified local observations and the separate authenticated
latest heads. The caller must serialize reads against changes or provide a
stable review snapshot, enforce expiry, latch revocations, and ensure a
tombstone remains terminal for this artifact across all later generations.
A digest of the restored record cannot establish freshness. There is no
transport, content access, grant, physical erasure or delivery in this module.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
import re


class ReviewDenied(PermissionError):
    pass


def _need(ok):
    if not ok:
        raise ReviewDenied("Sharing evidence unavailable.")


def _hex(value, size=32):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{%d}" % size,value) is not None


def _index(value, minimum=1):
    return type(value) is int and minimum <= value < 2**63


def _hash(label, *fields):
    raw=json.dumps(("freya.partition.v1",label,*fields),separators=(",",":")).encode("ascii")
    return sha256(raw).hexdigest()


@dataclass(frozen=True, slots=True, repr=False)
class Share:
    """Opaque IDs only. The artifact identifier must be random, never content."""
    scope: str
    source: str
    recipient: str
    artifact: str
    version: int

    def identity(self):
        _need(type(self) is Share and _index(self.version)
              and all(_hex(x) for x in (self.scope,self.source,self.recipient,self.artifact))
              and self.source != self.recipient)
        return _hash("share",self.scope,self.source,self.recipient,self.artifact,self.version)


@dataclass(frozen=True, slots=True, repr=False)
class Side:
    authority: str
    share: str
    sequence: int
    decision: str
    tombstone: int

    def head(self):
        _need(type(self) is Side and _hex(self.authority) and _hex(self.share,64)
              and _index(self.sequence) and type(self.decision) is str
              and self.decision in ("consent","revoke","delete")
              and _index(self.tombstone,0)
              and ((self.decision=="delete") == (self.tombstone>0)))
        return self.sequence,_hash("side",self.authority,self.share,self.sequence,
                                   self.decision,self.tombstone)


def assess(share, *, source, recipient, latest, live):
    """Return a historical classification. A partition withholds any verdict.

    Trusted adapters attest scope, actual policy and exact artifact tombstones
    for their own owner. Each owner has a separate sequence space. Comparing
    their numeric watermarks to each other would be meaningless.
    """
    try:
        _need(type(share) is Share and all(callable(f) for f in
              (source,recipient,latest,live)))
        identity=share.identity()

        def pins():
            _need(live() is True)
            pair=latest()
            _need(type(pair) is tuple and len(pair)==2)
            for head in pair:
                _need(type(head) is tuple and len(head)==2 and _index(head[0])
                      and _hex(head[1],64))
            _need(live() is True and share.identity()==identity)
            return pair

        expected=pins()

        def observe():
            states=[]
            for owner,reader,head in zip((share.source,share.recipient),
                                         (source,recipient),expected,strict=True):
                _need(live() is True)
                record=reader()
                _need(type(record) is Side and record.head()==head
                      and record.authority==owner and record.share==identity)
                states.append(record.decision)
            _need(pins()==expected)
            return tuple(states)

        pair=observe()
        _need(observe()==pair)
        if pair==("delete","delete"):
            return "deletion-observed"
        if "delete" in pair:
            return "deletion-pending"
        if "revoke" in pair:
            return "revoked"
        return "mutual-consent-observed"
    except Exception:
        raise ReviewDenied("Sharing evidence unavailable.") from None


def successor(share, previous, proposed, *, prior_head):
    """Validate a single same-share transition before the owner commits it.

    The local owner must compare and swap the exact previous head under its
    own custody and retain deletion history when evaluating any new share.
    A revoked relationship requires a fresh explicit sharing decision with
    a new identity. An existing deletion cannot be superseded here.
    """
    _need(type(share) is Share and type(previous) is Side and type(proposed) is Side)
    identity = share.identity()
    prior = previous.head()
    after = proposed.head()
    _need(type(prior_head) is tuple and len(prior_head) == 2
          and _index(prior_head[0]) and _hex(prior_head[1], 64)
          and prior_head == prior and previous.share == proposed.share == identity
          and previous.authority == proposed.authority
          and previous.authority in (share.source, share.recipient)
          and proposed.sequence == previous.sequence + 1)
    _need((previous.decision, proposed.decision) in
          (("consent", "revoke"), ("consent", "delete"), ("revoke", "delete")))
    return after
