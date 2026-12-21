"""Offline, fixed-query review of previously collected synthetic PCB evidence.

The existing host must provide a current task/attempt/operation, grant epoch,
trusted tool identity, isolated original/copy observations and a separately
retained audit outcome. The caller checks scope, cancellation, side effects,
full file coverage and custody. Nothing here opens a project, runs an editor,
dispatches a command, trusts a proposed script or decides on a retry.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
import re

from .fixture_board import count_fixture

_NAME = "fixture.kicad_pcb"
_QUERY = "freya.synthetic.pcb.inventory.v1"
_LABELS = ("footprints", "pads", "nets", "segments")


class BoardDenied(PermissionError):
    """The host must withhold results and preserve any pending operation."""


def _check(test):
    if not test:
        raise BoardDenied("Board inventory evidence unavailable.")


def _hex(value, size=64):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{%d}" % size, value) is not None


def _hash(domain, *values):
    raw = json.dumps((_QUERY, domain, values), separators=(",", ":")).encode("ascii")
    return sha256(raw).hexdigest()


def _counts(counts):
    _check(type(counts) is tuple and len(counts) == len(_LABELS)
           and all(type(x) is int and 0 <= x <= 65536 for x in counts))


def board_digest(files):
    """Seal the entire supported one-file fixture. Reject every extra entry."""
    _check(type(files) is dict and len(files) == 1)
    name, data = next(iter(files.items()))
    _check(type(name) is str and name == _NAME and type(data) is bytes
           and 0 < len(data) <= 65536)
    return _hash("project", name, len(data), sha256(data).hexdigest())


@dataclass(frozen=True, slots=True)
class ProjectPin:
    task: str
    attempt: str
    operation: str
    epoch: int
    tool: str
    project: str

    def identity(self):
        _check(type(self) is ProjectPin and type(self.epoch) is int and 0 < self.epoch < 2**63
               and all(_hex(x, 32) for x in (self.task, self.attempt, self.operation))
               and _hex(self.tool) and _hex(self.project))
        return _hash("pin", self.task, self.attempt, self.operation, self.epoch,
                     self.tool, self.project, _LABELS)


@dataclass(frozen=True, slots=True)
class Observation:
    pin: str
    before: str
    after: str
    counts: tuple[int, int, int, int]
    outcome: str
    effects: int
    audit: str

    def identity(self):
        _check(type(self) is Observation and all(_hex(x) for x in
               (self.pin, self.before, self.after, self.audit))
               and type(self.effects) is int and 0 <= self.effects < 2**63
               and type(self.outcome) is str and self.outcome in
               ("succeeded", "unknown", "cancelled", "timeout", "failed"))
        _counts(self.counts)
        return _hash("observation", self.pin, self.before, self.after,
                     self.counts, self.outcome, self.effects, self.audit)


@dataclass(frozen=True, slots=True)
class BoardSummary:
    counts: tuple[int, int, int, int]
    evidence: str

    def body(self):
        _counts(self.counts)
        return json.dumps(dict(zip(_LABELS, self.counts, strict=True)),
                          separators=(",", ":")).encode("ascii")


def inspect_board(pin, *, current, live, retained, observe):
    """Compare one already witnessed result to the complete before/after copy.

    Only trusted existing authority supplies callbacks. The observer yields
    two bounded snapshots and an observation under read-only custody. Before
    and after hashes cannot detect transient writes undone between snapshots.
    The independent audit must track those effects and pending work too.
    A caller must revalidate at retention and before any later display.
    """
    try:
        _check(type(pin) is ProjectPin and all(callable(fn) for fn in
               (current, live, retained, observe)))
        identity = pin.identity()

        def witness():
            _check(live() is True)
            latest = current()
            proof = retained()
            _check(_hex(latest) and latest == identity and _hex(proof)
                   and live() is True and pin.identity() == identity)
            return proof

        proof = witness()
        summary = None
        with observe(pin) as item:
            _check(type(item) is tuple and len(item) == 3)
            before, after, record = item

            def validate():
                _check(type(record) is Observation and record.identity() == proof
                       and record.pin == identity and record.outcome == "succeeded"
                       and record.effects == 0 and record.before == record.after == pin.project
                       and board_digest(before) == pin.project and board_digest(after) == pin.project)

            validate()
            counts = count_fixture(before[_NAME])
            _check(record.counts == counts and witness() == proof)
            validate()
            summary = BoardSummary(counts, _hash("review", identity, proof, counts))
        _check(summary is not None and witness() == proof)
        validate()
        return summary
    except Exception:
        raise BoardDenied("Board inventory evidence unavailable.") from None
