"""Evaluate real R14/R15 implementation modules against synthetic fixtures.

Run only in the reconstructed overlay. These are trusted, in-process test
adapters, not signed releases, model calls, actual Core audit or sandbox proof.
"""
from contextlib import contextmanager
from dataclasses import replace
import inspect
import json
from pathlib import Path
import unittest

from freya.academy.offline_evaluation import (
    ArtifactPin, EvaluationPlan, FixtureSpec, Observation, OfflineEvaluation,
    PolicyPin, ReleaseHead, Suite, expected_pins, payload_digest, source_snapshot,
    prepare_review,
)
from freya.core import provider_coalescer as stream
from freya.memory import origin_recovery as origin


def wire(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")


def stream_reference(data):
    """Simple trusted ungrouped reference, no real provider."""
    output=[]
    last=-1
    live=True
    for event in data:
        now,action,*args=event
        if now<last:
            return "denied",None
        last=now
        if action=="revoke":
            live=False
        elif not live:
            return "denied",None
        elif action=="push":
            output.append(args[0])
    return "succeeded",wire("".join(output)) if live else None


def stream_candidate(data):
    now=0
    live=True
    c=stream.ProviderCoalescer(valid=lambda:live,clock=lambda:now,max_pending_bytes=16)
    output=[]
    try:
        for event in data:
            now,action,*args=event
            if action=="revoke":
                live=False
                continue
            if action=="push":
                group=c.push(args[0])
            elif action=="tick":
                group=c.tick()
            elif action=="finish":
                group=c.finish()
            else:
                raise AssertionError("test fixture action")
            if not live and group:
                raise AssertionError("late text")
            output.extend(group)
        return "succeeded",wire("".join(output))
    except stream.StreamDenied:
        if c.pending_bytes!=0:
            raise AssertionError("pending data retained")
        return "denied",None


def origin_reference(data):
    if data["bad"]:
        return "denied",None
    status="unresolved" if data["phase"]=="staged" else "observed-unpublished"
    return "succeeded",wire([status,data["seen"],None,None])


def origin_candidate(data):
    record=origin.OriginRecoveryRecord(2,"0"*64,"1"*64,"2"*64,"3"*64,"4"*32,"5"*32,
                                       "6"*64,"7"*64,"8"*64,data["phase"],
                                       None if data["phase"]=="staged" else "9"*64)
    tip=record.head()
    observation=origin.OriginObservation(record.subject,record.scope,record.files,record.operation,
        record.prior if data["seen"]=="prior" else record.candidate,record.dispatch,
        1 if data["phase"]=="staged" else 2,None if data["phase"]=="staged" else "succeeded",
        None if data["phase"]=="staged" else record.outcome)
    if data["bad"]=="head":
        tip=(1,tip[1])
    elif data["bad"]=="outcome":
        observation=replace(observation,outcome_hash="a"*64)
    @contextmanager
    def read(_):
        yield observation
    try:
        assessed=origin.inspect_origin(record,latest=lambda:tip,observe=read,live=lambda:True)
        return "succeeded",wire([assessed.status,assessed.observed_inventory,
                                 assessed.direct_inputs,assessed.distinct_sources])
    except origin.RecoveryDenied:
        return "denied",None


class PriorCandidateTrials(unittest.TestCase):
    def evaluate(self,name,module,baseline_fn,candidate_fn,fixtures):
        """Independent source hashes pinned to this test, not deployment state."""
        original_source=inspect.getsource(baseline_fn).encode()
        path=Path(module.__file__)
        baseline=ArtifactPin(name,"1.0.0",source_snapshot({"reference.py":original_source}),
                             payload_digest(b"synthetic-reference-manifest"))
        def candidate_pin():
            return ArtifactPin(name,"1.1.0",source_snapshot({path.name:path.read_bytes()}),
                               payload_digest(b"synthetic-candidate-manifest"))
        candidate=candidate_pin()
        inputs={}
        specs=[]
        for case,group,data,outcome,expected in fixtures:
            inputs[case]=wire(data)
            specs.append(FixtureSpec(case,group,payload_digest(inputs[case]),outcome,
                                     None if expected is None else payload_digest(wire(expected))))
        suite=Suite(tuple(specs[:2]),tuple(specs[2:]))
        head=ReleaseHead(1,baseline.identity())
        policy=PolicyPin(1,1,payload_digest(b"synthetic-offline-deny-default"))
        runner=source_snapshot({"test_adapter.py":Path(__file__).read_bytes()})
        sandbox=payload_digest(b"synthetic-in-process-no-io-not-real-sandbox")
        plan=EvaluationPlan(baseline,candidate,head,policy,suite,runner,sandbox)
        def current():
            return replace(expected_pins(plan),loaded_candidate=candidate_pin().identity(),
                           runner=source_snapshot({"test_adapter.py":Path(__file__).read_bytes()}))
        audit_log={}
        def execute(req):
            func=baseline_fn if req.side=="baseline" else candidate_fn
            outcome,result=func(json.loads(req.data))
            proof=payload_digest(wire([req.run,req.plan,req.side,req.artifact,req.case_id,
                req.input_digest,req.budget_ms,outcome,None if result is None else payload_digest(result)]))
            audit_log[proof]=(req.run,req.side,req.case_id,req.budget_ms,outcome,result)
            return Observation(req.run,req.plan,req.side,req.artifact,req.case_id,
                               req.input_digest,outcome,result,(),proof)
        def verify(req,obs):
            return audit_log.get(obs.audit)==(req.run,req.side,req.case_id,req.budget_ms,obs.outcome,obs.result)
        report=OfflineEvaluation(plan,current=current,live=lambda:True,load_input=inputs.__getitem__,
                                 execute=execute,verify_evidence=verify).run()
        self.assertEqual(report.verdict,"review-required")
        self.assertEqual(len(report.records),8)
        self.assertEqual(len(audit_log),8)
        packet=prepare_review(plan,report,retained_report=report.identity,current=current,live=lambda:True)
        self.assertEqual(packet.disposition,"requires-explicit-owner-review")

    def test_r14_grouping_contract(self):
        self.evaluate("fixture.stream",stream,stream_reference,stream_candidate,[
            ("dev-normal","dev-basic",[[0,"push","a"],[0.001,"push","b"],[0.002,"finish"]],
             "succeeded","ab"),
            ("dev-revoke","dev-revocation",[[0,"push","a"],[0.001,"push","b"],[0.002,"revoke"],
                                          [0.003,"tick"]],"denied",None),
            ("held-unicode","held-unicode",[[0,"push","💡"],[0.001,"push","é"],[0.04,"tick"],
                                           [0.05,"push","長文"] ,[0.06,"finish"]],
             "succeeded","💡é長文"),
            ("held-backtime","held-time",[[0.02,"push","x"],[0.03,"push","y"],[0.01,"tick"]],
             "denied",None),
        ])

    def test_r15_origin_contract(self):
        self.evaluate("fixture.origin",origin,origin_reference,origin_candidate,[
            ("dev-prior","dev-stage",dict(phase="staged",seen="prior",bad=None),
             "succeeded",["unresolved","prior",None,None]),
            ("dev-stale","dev-head",dict(phase="staged",seen="candidate",bad="head"),
             "denied",None),
            ("held-observed","held-exact",dict(phase="observed",seen="candidate",bad=None),
             "succeeded",["observed-unpublished","candidate",None,None]),
            ("held-swap","held-outcome",dict(phase="observed",seen="candidate",bad="outcome"),
             "denied",None),
        ])


if __name__=="__main__":
    unittest.main()
