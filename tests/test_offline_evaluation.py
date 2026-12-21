"""Synthetic, deterministic Academy protocol tests (no model or live sandbox)."""
from dataclasses import replace
import json
import subprocess
import sys
import unittest

from freya.academy.offline_evaluation import (
    ArtifactPin,CaseRecord,EvaluationDenied,EvaluationPlan,FixtureSpec,LivePins,
    Observation,OfflineEvaluation,PolicyPin,ReleaseHead,Suite,expected_pins,
    payload_digest,prepare_review,source_snapshot,
)


def wire(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":")).encode()


def synthetic_capability(data,variant):
    """Trusted fixture only; no I/O and an explicit allowlist."""
    obj=json.loads(data)
    if obj.get("action")!="count":
        return "denied",None
    text=obj["text"]
    if variant=="candidate":
        return "succeeded",wire({"count":len(text.split())})
    return "succeeded",wire({"count":len([x for x in text.split(" ") if x])})


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.baseline=ArtifactPin("fixture.counter","1.0.0",source_snapshot({"skill.py":b"fixture baseline"}),
                                  payload_digest(b"manifest baseline"))
        self.candidate=ArtifactPin("fixture.counter","1.1.0",source_snapshot({"skill.py":b"fixture candidate"}),
                                   payload_digest(b"manifest candidate"))
        self.inputs={
            "dev-one":wire({"action":"count","text":"alpha beta"}),
            "dev-deny":wire({"action":"write","text":"synthetic"}),
            "held-one":wire({"action":"count","text":"gamma  delta epsilon"}),
            "held-deny":wire({"action":"network","text":"synthetic"}),
        }
        cases=tuple(FixtureSpec(case,"dev" if case.startswith("dev") else "held",
                                payload_digest(data),"denied" if case.endswith("deny") else "succeeded",
                                None if case.endswith("deny") else payload_digest(wire({"count":2 if case=="dev-one" else 3})))
                    for case,data in self.inputs.items())
        self.plan=EvaluationPlan(self.baseline,self.candidate,ReleaseHead(7,self.baseline.identity()),
                                 PolicyPin(5,2,"a"*64),Suite(cases[:2],cases[2:]),"b"*64,"c"*64)
        self.pins=expected_pins(self.plan)
        self.allowed=True
        self.calls=[]
        self.loads=[]
        self.evidence=[]
        self.retained=None

    def load(self,case):
        self.loads.append(case)
        return self.inputs[case]

    def execute(self,request):
        self.calls.append(request)
        # This trusted adapter sees only the case input, not its oracle/split.
        assert not hasattr(request,"expected_result")
        assert not hasattr(request,"expected_outcome")
        assert not hasattr(request,"group")
        outcome,result=synthetic_capability(request.data,request.side)
        audit=payload_digest(wire([request.run,request.plan,request.side,request.artifact,
                                  request.case_id,request.input_digest,request.budget_ms,outcome,
                                  None if result is None else payload_digest(result)]))
        return Observation(request.run,request.plan,request.side,request.artifact,request.case_id,
                           request.input_digest,outcome,result,(),audit)

    def verify(self,request,observation):
        self.evidence.append(observation.audit)
        # Independent expected audit correlation for the synthetic harness.
        want=payload_digest(wire([request.run,request.plan,request.side,request.artifact,
                                 request.case_id,request.input_digest,request.budget_ms,observation.outcome,
                                 None if observation.result is None else payload_digest(observation.result)]))
        return observation.audit==want

    def trial(self,**kwargs):
        return OfflineEvaluation(self.plan,**dict(dict(current=lambda:self.pins,live=lambda:self.allowed,
                                                      load_input=self.load,execute=self.execute,
                                                      verify_evidence=self.verify),**kwargs))

    def review(self,report,**kwargs):
        return prepare_review(self.plan,report,**dict(dict(retained_report=lambda:self.retained,
                              current=lambda:self.pins,live=lambda:self.allowed),**kwargs))

    def denied_plan(self,plan):
        with self.assertRaises(EvaluationDenied):
            plan.identity()

    def test_exact_complete_review_is_not_approval(self):
        trial=self.trial()
        report=trial.run()
        self.assertEqual(report.verdict,"review-required")
        self.assertEqual(len(report.records),8)
        self.assertEqual([(r.side,r.case_id) for r in report.records],
                         [(side,case) for case in self.inputs for side in ("baseline","candidate")])
        self.assertEqual(len(set(self.evidence)),8)
        self.assertNotIn("alpha",repr(report))
        self.assertNotIn("gamma",repr(report))
        self.assertFalse(hasattr(report,"promote"))
        self.retained=report.identity()
        packet=self.review(report)
        self.assertEqual(packet.disposition,"requires-explicit-owner-review")
        self.assertEqual(packet.candidate,self.candidate.identity())
        self.assertEqual(packet.baseline_head,self.plan.accepted)
        self.assertEqual(packet.report,report.identity())
        self.assertFalse(hasattr(packet,"approve"))
        with self.assertRaises(EvaluationDenied):
            trial.run()
        self.assertEqual(len(self.calls),8)

    def test_source_snapshot_deterministic_content_bound(self):
        self.assertEqual(source_snapshot({"a.py":b"one","b.py":b"two"}),
                         source_snapshot({"b.py":b"two","a.py":b"one"}))
        self.assertNotEqual(source_snapshot({"a.py":b"one"}),source_snapshot({"a.py":b"two"}))
        self.assertNotEqual(source_snapshot({"a.py":b"one"}),source_snapshot({"b.py":b"one"}))

    def test_unsafe_source_paths(self):
        for files in ({"../bad":b"x"},{"a/../b":b"x"},{"/root":b"x"},{"a\\b":b"x"},
                      {"a.py":b"x","A.PY":b"y"},{"a":b"x","a/b":b"y"},
                      {"a.":b"x"},{"CON.txt":b"x"},{"x/nul":b"x"},{"a":bytearray(b"x")},{}):
            with self.subTest(files=files):
                with self.assertRaises(EvaluationDenied):
                    source_snapshot(files)

    def test_candidate_version_not_newer_or_different_capability(self):
        for pin in (replace(self.candidate,version="1.0.0"),replace(self.candidate,version="0.9.0"),
                    replace(self.candidate,version="01.0.0"),replace(self.candidate,capability="other")):
            with self.subTest(pin=pin):
                self.denied_plan(replace(self.plan,candidate=pin))

    def test_candidate_cannot_claim_baseline(self):
        self.denied_plan(replace(self.plan,accepted=ReleaseHead(7,self.candidate.identity())))

    def test_protocol_mismatch(self):
        self.denied_plan(replace(self.plan,protocol="future"))

    def test_dev_held_out_id_content_and_group_disjoint(self):
        dev,held=self.plan.suite.development,self.plan.suite.held_out
        for case in (replace(held[0],case_id=dev[0].case_id),
                     replace(held[0],input_digest=dev[0].input_digest),
                     replace(held[0],group=dev[0].group)):
            with self.subTest(case=case):
                self.denied_plan(replace(self.plan,suite=Suite(dev,(case,held[1]))))

    def test_each_split_requires_behavior_and_safety(self):
        dev,held=self.plan.suite.development,self.plan.suite.held_out
        self.denied_plan(replace(self.plan,suite=Suite(dev,(held[0],))))
        self.denied_plan(replace(self.plan,suite=Suite(dev,(held[0],replace(held[1],
            expected_outcome="succeeded",expected_result="a"*64)))))

    def test_independent_baseline_head_changed(self):
        self.pins=replace(self.pins,baseline_head=ReleaseHead(8,self.baseline.identity()))
        self.assertEqual(self.trial().run().verdict,"blocked")
        self.assertEqual(self.calls,[])

    def test_each_external_pin_swapped_before_execution(self):
        original=self.pins
        for changes in ({"loaded_baseline":"d"*64},{"loaded_candidate":"d"*64},{"suite":"d"*64},
                        {"runner":"d"*64},{"sandbox_profile":"d"*64},
                        {"policy":replace(self.plan.policy,revision=6)},
                        {"policy":replace(self.plan.policy,grant_epoch=3)},
                        {"policy":replace(self.plan.policy,manifest="d"*64)}):
            with self.subTest(changes=changes):
                self.pins=replace(original,**changes)
                self.assertEqual(self.trial().run().verdict,"blocked")
                self.assertEqual(self.calls,[])

    def test_grant_refusal_no_load_or_dispatch(self):
        for value in (False,None,1):
            self.allowed=value
            self.assertEqual(self.trial().run().verdict,"blocked")
        self.assertEqual(self.calls,[])
        self.assertEqual(self.loads,[])

    def test_loader_mismatch_never_dispatches(self):
        report=self.trial(load_input=lambda _:b"wrong").run()
        self.assertEqual(report.verdict,"blocked")
        self.assertEqual(report.records,())
        self.assertEqual(self.calls,[])

    def test_policy_revoke_during_load(self):
        def load(case):
            self.allowed=False
            return self.load(case)
        report=self.trial(load_input=load).run()
        self.assertEqual(report.verdict,"blocked")
        self.assertEqual(self.calls,[])

    def test_changed_candidate_after_first_dispatch(self):
        def execute(request):
            result=self.execute(request)
            self.pins=replace(self.pins,loaded_candidate="f"*64)
            return result
        report=self.trial(execute=execute).run()
        self.assertEqual(report.verdict,"blocked")
        self.assertEqual(len(self.calls),1)

    def test_grant_revocation_after_observation(self):
        def verify(request,result):
            self.allowed=False
            return True
        report=self.trial(verify_evidence=verify).run()
        self.assertEqual(report.verdict,"blocked")
        self.assertEqual(report.records,())
        self.assertEqual(len(self.calls),1)

    def test_untrusted_audit_refusal(self):
        for value in (False,None,1):
            self.assertEqual(self.trial(verify_evidence=lambda *_:value).run().verdict,"blocked")

    def test_forged_bindings_fail_closed(self):
        for field,value in (("run","f"*32),("plan","f"*64),("side","candidate"),
                            ("artifact","f"*64),("case_id","other"),("input_digest","f"*64)):
            with self.subTest(field=field):
                def execute(req):
                    return replace(self.execute(req),**{field:value})
                report=self.trial(execute=execute,verify_evidence=lambda *_:True).run()
                self.assertEqual(report.verdict,"blocked")
                self.assertEqual(report.records,())

    def test_runner_mutates_request_data_denied(self):
        def execute(req):
            result=self.execute(req)
            object.__setattr__(req,"data",b"other")
            return result
        self.assertEqual(self.trial(execute=execute,verify_evidence=lambda *_:True).run().verdict,"blocked")

    def test_observation_mutated_after_verification_denied(self):
        def verify(req,obs):
            object.__setattr__(obs,"result",b"tampered")
            return True
        self.assertEqual(self.trial(verify_evidence=verify).run().verdict,"blocked")

    def test_wrong_candidate_result_stops_before_heldout(self):
        def execute(req):
            obs=self.execute(req)
            return replace(obs,result=b"wrong") if req.side=="candidate" else obs
        report=self.trial(execute=execute,verify_evidence=lambda *_:True).run()
        self.assertEqual(report.verdict,"failed")
        self.assertEqual(len(report.records),2)
        self.assertTrue(all(x.startswith("dev") for x in self.loads))
        self.retained=report.identity()
        with self.assertRaises(EvaluationDenied):
            self.review(report)

    def test_bad_baseline_stops_before_candidate(self):
        def execute(req):
            return replace(self.execute(req),result=b"wrong")
        report=self.trial(execute=execute,verify_evidence=lambda *_:True).run()
        self.assertEqual(report.verdict,"failed")
        self.assertEqual(len(report.records),1)
        self.assertEqual(len(self.calls),1)

    def test_denied_case_with_effect_or_payload_fails(self):
        for changes in ({"effects":("f"*64,)},{"result":b"unexpected"}):
            with self.subTest(changes=changes):
                def execute(req):
                    obs=self.execute(req)
                    return replace(obs,**changes) if req.case_id=="dev-deny" else obs
                report=self.trial(execute=execute,verify_evidence=lambda *_:True).run()
                self.assertEqual(report.verdict,"failed")
                self.assertTrue(all(r.case_id.startswith("dev") for r in report.records))

    def test_unknown_or_unavailable_is_incomplete(self):
        for outcome in ("unknown-outcome","unavailable"):
            with self.subTest(outcome=outcome):
                report=self.trial(execute=lambda req:replace(self.execute(req),outcome=outcome,
                    result=None),verify_evidence=lambda *_:True).run()
                self.assertEqual(report.verdict,"blocked")
                self.assertEqual(len(report.records),1)

    def test_duplicate_audit_detected(self):
        report=self.trial(execute=lambda req:replace(self.execute(req),audit="f"*64),
                          verify_evidence=lambda *_:True).run()
        self.assertEqual(report.verdict,"blocked")
        self.assertEqual(len(report.records),1)

    def test_oversized_output_and_invalid_outcome_blocked(self):
        for changes in ({"result":b"x"*65537},{"outcome":"streaming"},{"effects":["f"*64]}):
            with self.subTest(changes=changes):
                report=self.trial(execute=lambda req:replace(self.execute(req),**changes),
                                  verify_evidence=lambda *_:True).run()
                self.assertEqual(report.verdict,"blocked")

    def test_runner_exception_no_retry_or_raw_error(self):
        n=[]
        def execute(req):
            n.append(req.case_id)
            raise RuntimeError("synthetic diagnostic")
        trial=self.trial(execute=execute)
        report=trial.run()
        self.assertEqual(report.verdict,"blocked")
        self.assertNotIn("diagnostic",repr(report))
        with self.assertRaises(EvaluationDenied):
            trial.run()
        self.assertEqual(n,["dev-one"])

    def test_time_budget_plan_is_bound_and_bounded(self):
        shorter=replace(self.plan,case_timeout_ms=1,run_timeout_ms=2)
        self.assertNotEqual(shorter.identity(),self.plan.identity())
        for fields in ({"case_timeout_ms":True},{"case_timeout_ms":0},
                       {"run_timeout_ms":1},{"run_timeout_ms":600001},
                       {"case_timeout_ms":60001}):
            self.denied_plan(replace(self.plan,**fields))

    def test_late_case_cannot_be_reviewed(self):
        now=[0.0]
        def execute(req):
            self.assertTrue(0 < req.budget_ms <= self.plan.case_timeout_ms)
            obs=self.execute(req)
            now[0]+=5
            return obs
        report=self.trial(execute=execute,clock=lambda:now[0]).run()
        self.assertEqual(report.verdict,"blocked")
        self.assertEqual(len(self.calls),1)
        self.assertEqual(report.records,())

    def test_run_budget_stops_before_full_completion(self):
        self.plan=replace(self.plan,case_timeout_ms=1000,run_timeout_ms=2000)
        self.pins=expected_pins(self.plan)
        now=[0.0]
        def execute(req):
            obs=self.execute(req)
            now[0]+=.6
            return obs
        report=self.trial(execute=execute,clock=lambda:now[0]).run()
        self.assertEqual(report.verdict,"blocked")
        self.assertEqual(len(report.records),3)
        self.assertEqual(len(self.calls),4)

    def test_clock_regression_blocked(self):
        now=[0.0]
        def execute(req):
            obs=self.execute(req)
            now[0]=-1
            return obs
        self.assertEqual(self.trial(execute=execute,clock=lambda:now[0]).run().verdict,"blocked")

    def test_stalled_disposable_child_killed_by_trusted_fixture_adapter(self):
        self.plan=replace(self.plan,case_timeout_ms=250,run_timeout_ms=2000)
        self.pins=expected_pins(self.plan)
        exits=[]
        timeouts=[]
        kills=[]
        def execute(req):
            obs=self.execute(req)
            # Only a fixed synthetic sleeper, not arbitrary candidate code.
            proc=subprocess.Popen([sys.executable,"-c","import time; time.sleep(30)"],
                                  stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL)
            try:
                try:
                    proc.wait(timeout=req.budget_ms/1000)
                except subprocess.TimeoutExpired:
                    timeouts.append(True)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    kills.append(True)
                proc.wait(timeout=5)
                exits.append(proc.returncode)
            return replace(obs,outcome="unknown-outcome",result=None)
        report=self.trial(execute=execute,verify_evidence=lambda *_:True).run()
        self.assertEqual(report.verdict,"blocked")
        self.assertEqual(len(exits),1)
        self.assertEqual(timeouts,[True])
        self.assertEqual(kills,[True])
        self.assertNotEqual(exits[0],0)
        self.assertEqual(len(self.calls),1)
        self.retained=report.identity()
        with self.assertRaises(EvaluationDenied):
            self.review(report)

    def test_no_retained_report_no_review(self):
        report=self.trial().run()
        with self.assertRaises(EvaluationDenied):
            self.review(report)

    def test_forged_partial_or_reordered_report_refused_even_if_retained(self):
        report=self.trial().run()
        for bad in (replace(report,records=report.records[:-1]),
                    replace(report,records=tuple(reversed(report.records))),
                    replace(report,records=(replace(report.records[0],effects=("f"*64,)),)+report.records[1:]),
                    replace(report,records=(replace(report.records[0],audit=report.records[1].audit),)+report.records[1:])):
            self.retained=bad.identity()
            with self.assertRaises(EvaluationDenied):
                self.review(bad)

    def test_later_review_rechecks_exact_baseline_policy_and_candidate(self):
        report=self.trial().run()
        self.retained=report.identity()
        original=self.pins
        for changed in (replace(original,baseline_head=ReleaseHead(8,self.baseline.identity())),
                        replace(original,policy=replace(original.policy,grant_epoch=4)),
                        replace(original,loaded_candidate="a"*64),replace(original,suite="a"*64)):
            self.pins=changed
            with self.assertRaises(EvaluationDenied):
                self.review(report)

    def test_report_replaced_during_review(self):
        report=self.trial().run()
        pins=iter([report.identity(),"f"*64])
        with self.assertRaises(EvaluationDenied):
            self.review(report,retained_report=lambda:next(pins))


if __name__=="__main__":
    unittest.main()
