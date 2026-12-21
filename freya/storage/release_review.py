"""Read-only upgrade/rollback rehearsal evidence contract.

A trusted host independently pins the plan before the rehearsal and the
complete observed trace afterwards. The latest retained witness must be
outside the restored/inspected trust domain, monotonic and authenticated by
the existing authority. The observer holds native read-only custody and
verifies actual artifact bytes, manifests, schema, receipts, compatibility,
containment and complete protected state. Do not derive independent pins
from the evidence being inspected. Digest matching is not signature
verification, process isolation, durable custody or a trusted observer.

Only an inert disposable rehearsal, with no outstanding/unknown effects and
an exactly preserved logical-state projection, is supported. The three
generation labels represent hypothetical lineage: rollback restores the
baseline artifact, not the old authority generation. This module never
performs migration, restore, release, signing, promotion, dispatch or
authorization. It does not replace Core, native storage recovery, Academy,
or the durable anchor.
"""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import re

VERSION = "freya.release.rehearsal.v1"
_LIMIT = 2**63


class ReviewDenied(PermissionError):
    pass


def _need(condition):
    if not condition:
        raise ReviewDenied("Release rehearsal evidence unavailable.")


def _hex(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _integer(value, minimum=0):
    return type(value) is int and minimum <= value < _LIMIT


def _version(value, length):
    return type(value) is tuple and len(value) == length and all(
        _integer(x) and x < 10**9 for x in value)


def _digest(domain, obj):
    raw = json.dumps(asdict(obj), sort_keys=True, separators=(",", ":"),
                     allow_nan=False).encode("ascii")
    return sha256((VERSION+":"+domain+"\0").encode("ascii")+raw).hexdigest()


@dataclass(frozen=True, slots=True)
class ReleaseIdentity:
    version: tuple[int, int, int]
    contract: tuple[int, int]
    schema_revision: int
    artifact: str
    manifest: str
    schema: str

    def identity(self):
        _need(type(self) is ReleaseIdentity and _version(self.version, 3)
              and _version(self.contract, 2) and _integer(self.schema_revision, 1)
              and all(_hex(x) for x in (self.artifact, self.manifest, self.schema)))
        return _digest("release", self)


@dataclass(frozen=True, slots=True)
class ActiveHead:
    generation: int
    release: str
    previous: str

    def identity(self):
        _need(type(self) is ActiveHead and _integer(self.generation, 1)
              and _hex(self.release) and _hex(self.previous))
        return _digest("accepted-head", self)


@dataclass(frozen=True, slots=True)
class StateSeal:
    # The trusted observer must independently verify complete logical
    # projections, including deletions, pending receipts, grant epoch and
    # reservation state. A supplied digest alone cannot establish coverage.
    logical: str
    audit: str
    policy: str
    deletions: str
    tasks: str
    capacity: str

    def identity(self):
        _need(type(self) is StateSeal and all(_hex(x) for x in (
            self.logical, self.audit, self.policy, self.deletions,
            self.tasks, self.capacity)))
        return _digest("protected-state", self)


@dataclass(frozen=True, slots=True)
class RehearsalPlan:
    fixture: str
    baseline: ReleaseIdentity
    candidate: ReleaseIdentity
    active: ActiveHead
    expected: StateSeal
    runner: str
    isolation: str
    compatibility_suite: str

    def identity(self):
        _need(type(self) is RehearsalPlan and type(self.baseline) is ReleaseIdentity
              and type(self.candidate) is ReleaseIdentity
              and type(self.active) is ActiveHead and type(self.expected) is StateSeal
              and all(_hex(x) for x in (self.fixture, self.runner, self.isolation,
                                        self.compatibility_suite)))
        old, new = self.baseline, self.candidate
        old_id, new_id = old.identity(), new.identity()
        self.active.identity()
        self.expected.identity()
        # Restrict this review contract to a compatible-major forward change.
        # Numeric compatibility is necessary, not sufficient: actual baseline
        # and candidate client tests are required in the observed receipts.
        _need(self.active.release == old_id and self.active.generation < _LIMIT-2
              and old_id != new_id and old.artifact != new.artifact
              and new.version > old.version and old.contract[0] == new.contract[0]
              and new.contract[1] >= old.contract[1]
              and new.schema_revision >= old.schema_revision
              and ((new.schema_revision == old.schema_revision) ==
                   (new.schema == old.schema)))
        return _digest("plan", self)


@dataclass(frozen=True, slots=True)
class StageObservation:
    plan: str
    phase: str
    generation: int
    previous: str
    release: str
    snapshot: str
    state: StateSeal
    unresolved: int
    outcome: str
    integrity: str
    compatibility: str
    isolation: str

    def identity(self):
        _need(type(self) is StageObservation and type(self.state) is StateSeal
              and type(self.phase) is str and self.phase in
              ("baseline", "upgraded", "rolled-back")
              and _integer(self.generation, 1) and _integer(self.unresolved)
              and type(self.outcome) is str and self.outcome in
              ("complete", "interrupted", "unknown", "failed")
              and all(_hex(x) for x in (self.plan, self.previous, self.release,
                                        self.snapshot, self.integrity,
                                        self.compatibility, self.isolation)))
        self.state.identity()
        return _digest("stage", self)


@dataclass(frozen=True, slots=True)
class RehearsalTrace:
    stages: tuple[StageObservation, ...]

    def identity(self):
        _need(type(self) is RehearsalTrace and type(self.stages) is tuple
              and len(self.stages) == 3)
        for stage in self.stages:
            _need(type(stage) is StageObservation)
            stage.identity()
        return _digest("trace", self)

    def validate(self, plan):
        trace_id = self.identity()
        plan_id = plan.identity()
        expected = plan.expected.identity()
        prior = plan.active.identity()
        receipts = set()
        for i, (stage, phase) in enumerate(zip(self.stages,
                ("baseline", "upgraded", "rolled-back"), strict=True)):
            release = plan.candidate if i == 1 else plan.baseline
            _need(stage.plan == plan_id and stage.phase == phase
                  and stage.generation == plan.active.generation+i
                  and stage.previous == prior and stage.release == release.identity()
                  and stage.state.identity() == expected and stage.unresolved == 0
                  and stage.outcome == "complete")
            for receipt in (stage.integrity, stage.compatibility, stage.isolation):
                _need(receipt not in receipts)
                receipts.add(receipt)
            prior = stage.identity()
        _need(self.identity() == trace_id and plan.identity() == plan_id)
        return trace_id


@dataclass(frozen=True, slots=True)
class ReviewPins:
    # Externally retained latest exact plan and observed trace, bound to the
    # currently accepted release, current policy and independent review epoch.
    plan: str
    trace: str
    active: str
    policy: str
    epoch: int

    def identity(self):
        _need(type(self) is ReviewPins and _integer(self.epoch, 1)
              and all(_hex(x) for x in (self.plan, self.trace, self.active,
                                        self.policy)))
        return _digest("witness", self)


@dataclass(frozen=True, slots=True)
class ReviewPacket:
    plan: str
    trace: str
    witness: str
    status: str = "rehearsal-reviewed-not-authorized"


def inspect_rehearsal(plan, *, retained, observe, live):
    """Inspect one complete rehearsal; return non-authorizing review evidence.

    All callbacks must come from the trusted existing host. retained() reads
    the independently authenticated latest witness (not the rehearsal store).
    observe(plan) is a read-only, locked context manager yielding verified
    observations, with actual receipt and artifact validation performed by
    the adapter. live() revalidates the scoped grant. These are not interfaces
    for arbitrary requesters. Recheck the exact pins and grant before,
    within and after observation. The packet is historical evidence only;
    any later consumer must independently revalidate the complete current
    authority and perform separate explicitly approved promotion.
    """
    try:
        _need(type(plan) is RehearsalPlan and all(callable(x) for x in
              (retained, observe, live)))
        plan_id = plan.identity()
        active = plan.active.identity()
        policy = plan.expected.policy
        def current():
            _need(live() is True and plan.identity() == plan_id)
            pins = retained()
            _need(type(pins) is ReviewPins and pins.plan == plan_id
                  and pins.active == active and pins.policy == policy)
            fingerprint, trace_id = pins.identity(), pins.trace
            _need(live() is True and plan.identity() == plan_id
                  and pins.identity() == fingerprint and pins.trace == trace_id)
            return fingerprint, trace_id
        initial = current()
        packet = None
        trace = None
        with observe(plan) as observed:
            _need(type(observed) is RehearsalTrace
                  and observed.validate(plan) == initial[1])
            _need(current() == initial and observed.validate(plan) == initial[1])
            trace = observed
            packet = ReviewPacket(plan_id, initial[1], initial[0])
        _need(packet is not None and trace is not None and current() == initial
              and trace.validate(plan) == initial[1])
        return packet
    except Exception:
        raise ReviewDenied("Release rehearsal evidence unavailable.") from None
