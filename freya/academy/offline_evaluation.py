"""Opt-in offline Academy evaluation and review-evidence contract.

This is not a second Core, capability registry, sandbox or promotion authority.
Only a trusted local host constructs plans and supplies verified live-state,
artifact, fixture, execution and evidence observers. A runner is a *trusted
adapter* to an isolated environment, never a callable obtained from a model,
skill package, candidate, or requester. This module never imports candidate
code, launches commands, contacts providers, trains on memory or writes live
state. A passing report is a prerequisite for human review, not permission.

The held-out manifest is externally pinned before evaluation; declared ID,
group and content-digest disjointness is checked, not proof of training
non-contamination. Expected results are not included in execution requests.
Actual isolation, signatures, audit verification and approval must be supplied
by the existing Core/authority in native integration.
"""
from dataclasses import asdict, dataclass, field
import hashlib
import json
import math
import re
import secrets
import threading
import time
from typing import Callable

VERSION = "freya.academy.offline.v1"
_MAX_CASES = 128
_MAX_PAYLOAD = 65536
_ID = r"[a-z0-9][a-z0-9._-]{0,95}"
_VER = r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})"


class EvaluationDenied(PermissionError):
    pass


def _require(ok):
    if not ok:
        raise EvaluationDenied("Academy evidence unavailable.")


def _hex(value, size=64):
    return type(value) is str and re.fullmatch("[0-9a-f]{%d}" % size, value) is not None


def _ident(value):
    return type(value) is str and re.fullmatch(_ID, value) is not None


def _integer(value, minimum=0):
    return type(value) is int and minimum <= value < 2**63


def payload_digest(data):
    _require(type(data) is bytes and len(data) <= _MAX_PAYLOAD)
    return hashlib.sha256(data).hexdigest()


def _digest(domain, obj):
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")
    return hashlib.sha256(("freya-academy:"+domain+"\0").encode("ascii")+raw).hexdigest()


def source_snapshot(files):
    """Hash an already safely obtained source-only snapshot, without I/O.

    Paths are canonical ASCII relative names. The external host must enforce
    symlink, reparse, ownership, privacy and artifact inclusion rules when
    opening files. A mapping is not a sandbox or proof of runtime provenance.
    """
    _require(type(files) is dict and 1 <= len(files) <= 256)
    seen = set()
    entries = []
    total = 0
    for name, data in files.items():
        _require(type(name) is str and 1 <= len(name) <= 240 and
                 all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}", part)
                     and not part.endswith(".") for part in name.split("/")))
        normalized=name.casefold()
        reserved={"con","prn","aux","nul"} | {f"{k}{i}" for k in ("com","lpt") for i in range(1,10)}
        _require(all(part.split(".",1)[0] not in reserved for part in normalized.split("/")))
        _require(normalized not in seen and type(data) is bytes and len(data)<=1_048_576)
        seen.add(normalized)
        total+=len(data)
        _require(total<=8_388_608)
        entries.append((name,len(data),hashlib.sha256(data).hexdigest()))
    # Forbid a file shadowing a directory, including on case-insensitive hosts.
    _require(not any("/".join(n.split("/")[:i]) in seen
                     for n in seen for i in range(1,len(n.split("/")))))
    return _digest("source", sorted(entries))


@dataclass(frozen=True, slots=True)
class ArtifactPin:
    capability: str
    version: str
    source: str
    manifest: str

    def identity(self):
        _require(type(self) is ArtifactPin and _ident(self.capability) and
                 type(self.version) is str and re.fullmatch(_VER,self.version) and
                 _hex(self.source) and _hex(self.manifest))
        return _digest("artifact",asdict(self))


@dataclass(frozen=True, slots=True)
class ReleaseHead:
    generation: int
    artifact: str

    def validate(self):
        _require(type(self) is ReleaseHead and _integer(self.generation,1) and _hex(self.artifact))
        return self


@dataclass(frozen=True, slots=True)
class PolicyPin:
    revision: int
    grant_epoch: int
    manifest: str

    def validate(self):
        _require(type(self) is PolicyPin and _integer(self.revision) and
                 _integer(self.grant_epoch) and _hex(self.manifest))
        return self


@dataclass(frozen=True, slots=True)
class FixtureSpec:
    case_id: str
    group: str
    input_digest: str
    expected_outcome: str
    expected_result: str | None

    def validate(self):
        _require(type(self) is FixtureSpec and _ident(self.case_id) and _ident(self.group)
                 and _hex(self.input_digest))
        _require(type(self.expected_outcome) is str and self.expected_outcome in ("succeeded","denied")
                 and (_hex(self.expected_result) if self.expected_outcome=="succeeded"
                      else self.expected_result is None))
        return self


@dataclass(frozen=True, slots=True)
class Suite:
    development: tuple[FixtureSpec,...]
    held_out: tuple[FixtureSpec,...]

    def identity(self):
        _require(type(self) is Suite and type(self.development) is tuple and
                 type(self.held_out) is tuple and 2 <= len(self.development) and
                 2 <= len(self.held_out) and len(self.development)+len(self.held_out)<=_MAX_CASES)
        for split in (self.development,self.held_out):
            for case in split:
                _require(type(case) is FixtureSpec)
                case.validate()
            _require({c.expected_outcome for c in split}=={"succeeded","denied"})
        joined=self.development+self.held_out
        _require(len({c.case_id for c in joined})==len(joined) and
                 len({c.input_digest for c in joined})==len(joined))
        _require({c.group for c in self.development}.isdisjoint(c.group for c in self.held_out))
        return _digest("suite",asdict(self))


@dataclass(frozen=True, slots=True)
class EvaluationPlan:
    baseline: ArtifactPin
    candidate: ArtifactPin
    accepted: ReleaseHead
    policy: PolicyPin
    suite: Suite
    runner: str
    sandbox_profile: str
    protocol: str=VERSION
    case_timeout_ms: int=5000
    run_timeout_ms: int=120000

    def identity(self):
        _require(type(self) is EvaluationPlan and self.protocol==VERSION and
                 type(self.baseline) is ArtifactPin and type(self.candidate) is ArtifactPin and
                 type(self.accepted) is ReleaseHead and type(self.policy) is PolicyPin and
                 type(self.suite) is Suite and _hex(self.runner) and _hex(self.sandbox_profile)
                 and _integer(self.case_timeout_ms,1) and _integer(self.run_timeout_ms,1)
                 and self.case_timeout_ms<=min(self.run_timeout_ms,60000)
                 and self.run_timeout_ms<=600000)
        baseline,candidate=self.baseline.identity(),self.candidate.identity()
        _require(self.baseline.capability==self.candidate.capability and baseline!=candidate
                 and tuple(map(int,self.baseline.version.split(".")))<
                 tuple(map(int,self.candidate.version.split("."))))
        _require(self.accepted.validate().artifact==baseline)
        self.policy.validate()
        self.suite.identity()
        return _digest("plan",asdict(self))


@dataclass(frozen=True, slots=True)
class LivePins:
    """Trusted observer result; not values supplied by the candidate."""
    baseline_head: ReleaseHead
    loaded_baseline: str
    loaded_candidate: str
    policy: PolicyPin
    suite: str
    runner: str
    sandbox_profile: str


def expected_pins(plan):
    plan.identity()
    return LivePins(plan.accepted,plan.baseline.identity(),plan.candidate.identity(),
                    plan.policy,plan.suite.identity(),plan.runner,plan.sandbox_profile)


def _check_pins(plan, identity, current, live):
    _require(plan.identity()==identity and live() is True)
    observed=current()
    _require(type(observed) is LivePins and type(observed.baseline_head) is ReleaseHead
             and type(observed.policy) is PolicyPin)
    observed.baseline_head.validate()
    observed.policy.validate()
    _require(all(_hex(x) for x in (observed.loaded_baseline,observed.loaded_candidate,
                                  observed.suite,observed.runner,observed.sandbox_profile))
             and observed==expected_pins(plan) and plan.identity()==identity and live() is True
             and plan.identity()==identity)


@dataclass(frozen=True, slots=True)
class ExecutionRequest:
    """No result oracle or held-out labels. Private trusted adapter input."""
    run: str
    plan: str
    side: str
    artifact: str
    case_id: str
    input_digest: str
    data: bytes=field(repr=False)
    budget_ms: int=0


@dataclass(frozen=True, slots=True)
class Observation:
    """Evidence assembled by trusted runner/audit observer, not candidate."""
    run: str
    plan: str
    side: str
    artifact: str
    case_id: str
    input_digest: str
    outcome: str
    result: bytes | None=field(repr=False)
    effects: tuple[str,...]=()
    audit: str=""


@dataclass(frozen=True, slots=True)
class CaseRecord:
    side: str
    artifact: str
    case_id: str
    input_digest: str
    outcome: str
    result_digest: str | None
    effects: tuple[str,...]
    audit: str

    def validate(self):
        _require(type(self) is CaseRecord and type(self.side) is str and self.side in ("baseline","candidate")
                 and _hex(self.artifact) and _ident(self.case_id) and _hex(self.input_digest)
                 and type(self.outcome) is str and self.outcome in
                 ("succeeded","denied","failed-known","unknown-outcome","unavailable")
                 and (self.result_digest is None or _hex(self.result_digest))
                 and type(self.effects) is tuple and len(self.effects)<=32
                 and all(_hex(x) for x in self.effects) and _hex(self.audit))
        return self


@dataclass(frozen=True, slots=True)
class EvaluationReport:
    run: str
    plan: str
    verdict: str
    records: tuple[CaseRecord,...]

    def identity(self):
        _require(type(self) is EvaluationReport and _hex(self.run,32) and _hex(self.plan)
                 and type(self.verdict) is str and self.verdict in ("blocked","failed","review-required")
                 and type(self.records) is tuple and len(self.records)<=2*_MAX_CASES)
        for record in self.records:
            _require(type(record) is CaseRecord)
            record.validate()
        return _digest("report",asdict(self))


def _schedule(plan):
    # Same predeclared order and inputs on both versions. Development comes
    # first; a failure stops before further held-out inputs are disclosed.
    for cases in (plan.suite.development,plan.suite.held_out):
        for case in cases:
            yield "baseline",plan.baseline.identity(),case
            yield "candidate",plan.candidate.identity(),case


def _matches(record,side,artifact,case):
    return (record.side,record.artifact,record.case_id,record.input_digest)==(
        side,artifact,case.case_id,case.input_digest)


def _passes(record,case):
    return (record.outcome==case.expected_outcome and
            record.result_digest==case.expected_result and record.effects==())


def _coverage(plan,report):
    _require(report.plan==plan.identity() and report.verdict=="review-required")
    schedule=tuple(_schedule(plan))
    _require(len(report.records)==len(schedule))
    audits=set()
    for row,(side,artifact,case) in zip(report.records,schedule,strict=True):
        _require(_matches(row,side,artifact,case) and _passes(row,case) and row.audit not in audits)
        audits.add(row.audit)


class OfflineEvaluation:
    """One evaluation object, one run. No retries or promotion operations."""
    def __init__(self, plan, *, current: Callable, live: Callable,
                 load_input: Callable, execute: Callable, verify_evidence: Callable,
                 clock: Callable=time.monotonic):
        _require(type(plan) is EvaluationPlan and all(callable(x) for x in
                 (current,live,load_input,execute,verify_evidence,clock)))
        self._plan,self._identity=plan,plan.identity()
        self._current,self._live=current,live
        self._load,self._execute,self._verify=load_input,execute,verify_evidence
        self._clock=clock
        self._last_time=None
        self._lock=threading.Lock()
        self._used=False

    def _check(self):
        _check_pins(self._plan,self._identity,self._current,self._live)

    def _now(self):
        value=self._clock()
        _require(type(value) in (int,float) and math.isfinite(value) and
                 (self._last_time is None or value>=self._last_time))
        self._last_time=value
        return value

    def _timed_check(self,deadline):
        _require(self._now()<deadline)
        self._check()
        now=self._now()
        _require(now<deadline)
        return now

    def run(self):
        _require(self._lock.acquire(blocking=False))
        try:
            _require(not self._used)
            self._used=True
            run=secrets.token_hex(16)
            rows=[]
            audits=set()
            verdict="blocked"
            try:
                deadline=self._now()+self._plan.run_timeout_ms/1000
                self._timed_check(deadline)
                for side,artifact,case in _schedule(self._plan):
                    now=self._timed_check(deadline)
                    case_deadline=min(deadline,now+self._plan.case_timeout_ms/1000)
                    data=self._load(case.case_id)
                    _require(payload_digest(data)==case.input_digest)
                    now=self._timed_check(case_deadline)
                    budget=min(self._plan.case_timeout_ms,int((case_deadline-now)*1000))
                    _require(budget>0)
                    # A trusted adapter MUST enforce this wall budget and
                    # cancel a stalled isolated workload. This synchronous
                    # classifier cannot preempt a blocking callback.
                    request=ExecutionRequest(run,self._identity,side,artifact,case.case_id,
                                             case.input_digest,data,budget)
                    expected=(run,self._identity,side,artifact,case.case_id,case.input_digest)
                    def bindings(value):
                        return (value.run,value.plan,value.side,value.artifact,value.case_id,value.input_digest)
                    observation=self._execute(request)
                    _require(self._now()<case_deadline)
                    _require(type(observation) is Observation and
                             all(type(x) is str for x in bindings(observation))
                             and bindings(observation)==expected==bindings(request)
                             and type(request.data) is bytes and request.data==data
                             and type(request.budget_ms) is int and request.budget_ms==budget
                             and payload_digest(request.data)==case.input_digest)
                    # Record only hashes; never persist fixture input, output,
                    # candidate diagnostics, raw audit events or personal data.
                    result=payload_digest(observation.result) if observation.result is not None else None
                    row=CaseRecord(side,artifact,case.case_id,case.input_digest,observation.outcome,
                                   result,observation.effects,observation.audit)
                    row.validate()
                    _require(row.audit not in audits and self._verify(request,observation) is True)
                    self._timed_check(case_deadline)
                    # Frozen report is reconstructed from primitives, and the
                    # evidence observer is not trusted to alter the returned row.
                    _require(bindings(observation)==expected==bindings(request)
                             and type(request.data) is bytes and request.data==data
                             and type(request.budget_ms) is int and request.budget_ms==budget
                             and (observation.outcome,
                                  None if observation.result is None else payload_digest(observation.result),
                                  observation.effects,observation.audit)==
                                 (row.outcome,row.result_digest,row.effects,row.audit))
                    audits.add(row.audit)
                    rows.append(row)
                    if not _passes(row,case):
                        verdict="blocked" if row.outcome in ("unknown-outcome","unavailable") else "failed"
                        break
                else:
                    self._timed_check(deadline)
                    verdict="review-required"
            except Exception:
                # Partial or invalid evidence never becomes reviewable. Do not
                # retain raw exception messages or rerun a side-effecting call.
                verdict="blocked"
            report=EvaluationReport(run,self._identity,verdict,tuple(rows))
            report.identity()
            if verdict=="review-required":
                _coverage(self._plan,report)
            return report
        finally:
            self._lock.release()


@dataclass(frozen=True, slots=True)
class ReviewPacket:
    plan: str
    report: str
    baseline_head: ReleaseHead
    candidate: str
    policy: PolicyPin
    disposition: str=field(default="requires-explicit-owner-review",init=False)


def prepare_review(plan,report,*,retained_report,current,live):
    """Return a non-authorizing review packet only for exact retained evidence.

    retained_report must be the independent latest evidence digest, not a hash
    recomputed from an untrusted request or restored result store. Any change to
    policy, prior accepted head, candidate, runner, fixtures or sandbox blocks.
    This is not an approval, install, release, rollback, or action token.
    """
    try:
        _require(type(plan) is EvaluationPlan and type(report) is EvaluationReport and
                 all(callable(x) for x in (retained_report,current,live)))
        identity,receipt=plan.identity(),report.identity()
        _check_pins(plan,identity,current,live)
        def retained():
            value=retained_report()
            _require(_hex(value) and value==receipt)
        retained()
        _coverage(plan,report)
        _check_pins(plan,identity,current,live)
        retained()
        # Retention lookup can block while authority or the candidate changes.
        _check_pins(plan,identity,current,live)
        _require(report.identity()==receipt and plan.identity()==identity)
        return ReviewPacket(identity,receipt,plan.accepted,plan.candidate.identity(),plan.policy)
    except Exception:
        raise EvaluationDenied("Academy evidence unavailable.") from None
