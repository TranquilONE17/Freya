"""Offline classification contract for an interrupted *tracked* origin write.

This is a read-only, opt-in host-side contract. The authority record is not
inferred from rows, restored files, an audit outcome, or a client-supplied
digest. A separately retained latest() must name the exact generation and
hash of that record, including after the observed read transaction exits.
Do not wire this to a production writer until that retention and process
handoff are qualified. No automatic adoption, repair, replay, publication,
deletion, promotion or training, including when an old publication is found.
"""
from dataclasses import asdict, dataclass
import hashlib
import json
import re


class RecoveryDenied(PermissionError):
    pass


def _require(ok):
    if not ok:
        raise RecoveryDenied("Origin recovery evidence unavailable.")


def _hex(value,n=64):
    return type(value) is str and re.fullmatch("[0-9a-f]{%d}" % n,value) is not None


def _digest(value):
    wire=json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode("ascii")
    return hashlib.sha256(b"freya-origin-recovery-v1\0"+wire).hexdigest()


@dataclass(frozen=True, slots=True, repr=False)
class OriginRecoveryRecord:
    """Retained from the original writer by a separate trusted authority.

    subject, scope and files are independently bound digests (not paths).
    prior and candidate are exact validated inventory/checkpoint pins.
    dispatch and outcome are exact audited event hashes. 'observed' requires
    the authority to have independently observed the successful outcome;
    'published' requires independent recording of publication completion.
    """
    generation: int
    previous: str
    subject: str
    scope: str
    files: str
    ticket: str
    operation: str
    prior: str
    candidate: str
    dispatch: str
    phase: str
    outcome: str | None = None

    def head(self):
        _require(type(self) is OriginRecoveryRecord and type(self.generation) is int
                 and 0 < self.generation < 2**63
                 and all(_hex(x) for x in (self.previous,self.subject,self.scope,self.files,
                                          self.prior,self.candidate,self.dispatch))
                 and self.prior != self.candidate
                 and _hex(self.ticket,32) and _hex(self.operation,32))
        _require(self.phase in ("staged","observed","published")
                 and type(self.phase) is str
                 and (self.outcome is None if self.phase=="staged" else _hex(self.outcome)))
        return self.generation,_digest(asdict(self))


@dataclass(frozen=True, slots=True, repr=False)
class OriginObservation:
    """Produced ONLY by a trusted native read-only verifier.

    It must independently validate the exact file identities, scoped rows,
    complete inventory coverage, checkpoint, prior receipt chain, tombstones,
    audit integrity and original authorization/dispatch identity under locks.
    A row, caller-provided flag or unverified digest is not this proof.
    event_count is the count for the exact operation; no duplicate events.
    """
    subject: str
    scope: str
    files: str
    operation: str
    inventory: str
    dispatch: str
    event_count: int
    outcome_state: str | None
    outcome_hash: str | None


@dataclass(frozen=True, slots=True)
class OriginRecoveryAssessment:
    status: str
    observed_inventory: str
    # These are deliberately always absent: this recovery contract never
    # supplies provenance counts or grants any follow-up action.
    direct_inputs: None = None
    distinct_sources: None = None


def _assess(record, observation):
    _require(type(observation) is OriginObservation)
    _require(all(type(x) is str for x in (observation.subject, observation.scope,
                                         observation.files, observation.operation,
                                         observation.dispatch, observation.inventory))
             and (observation.subject,observation.scope,observation.files,observation.operation,
                  observation.dispatch)==(record.subject,record.scope,record.files,
                                           record.operation,record.dispatch)
             and observation.inventory in (record.prior,record.candidate))
    _require(type(observation.event_count) is int and observation.event_count in (1,2))
    if observation.event_count==1:
        _require(observation.outcome_state is None and observation.outcome_hash is None)
    else:
        _require(type(observation.outcome_state) is str
                 and observation.outcome_state in ("unknown-outcome","succeeded")
                 and _hex(observation.outcome_hash))
    observed="candidate" if observation.inventory==record.candidate else "prior"
    if record.phase=="staged":
        # Even a succeeded audit row is not proof of independently retained
        # effect or publication. Seeing the prior is not proof of non-effect.
        return OriginRecoveryAssessment("unresolved",observed)
    _require(observed=="candidate" and observation.event_count==2
             and observation.outcome_state=="succeeded"
             and observation.outcome_hash==record.outcome)
    return OriginRecoveryAssessment(
        "published-observed" if record.phase=="published" else "observed-unpublished",observed)


def inspect_origin(record, *, latest, observe, live):
    """Return a bounded assessment; fail closed without an independent head.

    latest is a trusted read-only exact-tip callback outside the restored
    set. observe(record) is a trusted context manager with read transactions
    and independent native verification. live is the current owner/grant
    gate. The caller serializes against writers and retains all uncertainty
    fences. No file is opened or mutated by this classifier.
    """
    try:
        _require(type(record) is OriginRecoveryRecord and all(callable(x) for x in (latest,observe,live)))
        head=record.head()
        snapshot=OriginRecoveryRecord(**asdict(record))
        def check():
            _require(live() is True and record.head()==head and snapshot.head()==head)
            current=latest()
            _require(type(current) is tuple and len(current)==2
                     and type(current[0]) is int and type(current[1]) is str and current==head)
        check()
        with observe(snapshot) as observation:
            check()
            assessment=_assess(snapshot,observation)
            check()
        check()
        return assessment
    except Exception:
        raise RecoveryDenied("Origin recovery evidence unavailable.") from None
