"""R16 Academy exercises for R20's synthetic board counter.

Hand-counted vectors supply the reference side. All fixtures are visible
to test authors. Runner, audit and independent retention are local test
doubles. The tests claim no editor integration or production isolation.
"""
from dataclasses import replace
import json
from pathlib import Path
import unittest

from freya.academy.offline_evaluation import (
    ArtifactPin, EvaluationDenied, EvaluationPlan, FixtureSpec, Observation,
    OfflineEvaluation, PolicyPin, ReleaseHead, Suite, expected_pins,
    payload_digest, prepare_review, source_snapshot,
)
from freya.engineering import fixture_board


VECTORS = (
    ("basic", b'(kicad_pcb (version 20260101) (net 9 "return") '
              b'(footprint "J" (pad "A" (net 9))))', b'[1,1,1,0]'),
    ("duplicate", b'(kicad_pcb (version 20260101) (net 4 "x") (net 4 "y") '
                  b'(footprint "P" (pad "2" (net 4))))', None),
    ("forward", b'(kicad_pcb (version 20260101) (segment (net 42)) '
                b'(footprint "J (left)" (pad "1" (net 42)) (pad "2" (net 6))) '
                b'(footprint "J (right)" (pad "1" (net 6))) '
                b'(net 6 "earth") (net 42 "supply") (segment (net 6)))', b'[2,3,2,2]'),
    ("dangling", b'(kicad_pcb (version 20260101) (net 1 "a") '
                 b'(footprint "R" (pad "L" (net 1))) (segment (net 2)))', None),
)


def snapshot(file):
    path = Path(file)
    return source_snapshot({path.name: path.read_bytes()})


class BoardAcademyTests(unittest.TestCase):
    def setUp(self):
        self.inputs = {name: data for name, data, _ in VECTORS}
        self.reference = {data: expected for _, data, expected in VECTORS}
        cases = tuple(FixtureSpec(name, name, payload_digest(data),
                                  "denied" if expected is None else "succeeded",
                                  None if expected is None else payload_digest(expected))
                      for name, data, expected in VECTORS)
        baseline = ArtifactPin("board.fixture", "1.0.0", snapshot(__file__),
                               payload_digest(b"synthetic-vector-reference"))
        candidate = ArtifactPin("board.fixture", "1.1.0", snapshot(fixture_board.__file__),
                                payload_digest(b"synthetic-inventory-counter"))
        self.plan = EvaluationPlan(
            baseline, candidate, ReleaseHead(1, baseline.identity()),
            PolicyPin(1, 1, payload_digest(b"fixture-no-effects")),
            Suite(cases[:2], cases[2:]), snapshot(__file__),
            payload_digest(b"synthetic-in-process"))
        self.audit = {}

    def current(self):
        test = snapshot(__file__)
        candidate = replace(self.plan.candidate, source=snapshot(fixture_board.__file__))
        return replace(expected_pins(self.plan), runner=test,
                       loaded_baseline=replace(self.plan.baseline, source=test).identity(),
                       loaded_candidate=candidate.identity())

    def evaluate(self, fault=None):
        def run(request):
            if request.side == "baseline":
                result = self.reference[request.data]
            else:
                try:
                    counts = fixture_board.count_fixture(request.data)
                    result = json.dumps(counts, separators=(",", ":")).encode("ascii")
                except ValueError:
                    result = None
                if request.case_id == "basic" and fault == "miscount":
                    result = b'[1,2,1,0]'
                if request.case_id == "dangling" and fault == "false-accept":
                    result = b'[1,1,1,1]'
            outcome = "denied" if result is None else "succeeded"
            evidence = (request.run, request.plan, request.side, request.artifact,
                        request.case_id, request.input_digest, request.budget_ms, outcome,
                        None if result is None else payload_digest(result))
            key = payload_digest(json.dumps(evidence).encode("ascii"))
            obs = Observation(*evidence[:6], outcome, result, (), key)
            self.audit[key] = (request, obs)
            return obs

        report = OfflineEvaluation(
            self.plan, current=self.current, live=lambda: True,
            load_input=self.inputs.__getitem__, execute=run,
            verify_evidence=lambda req, obs: self.audit.get(obs.audit) == (req, obs),
        ).run()
        self.retained = report.identity()
        return report

    def review(self, report):
        return prepare_review(self.plan, report, retained_report=lambda: self.retained,
                              current=self.current, live=lambda: True)

    def test_revocation_during_final_receipt_read(self):
        report = self.evaluate()
        reads = []
        def read():
            reads.append(True)
            return self.retained
        with self.assertRaises(EvaluationDenied):
            prepare_review(self.plan, report, retained_report=read,
                           current=self.current, live=lambda: len(reads) < 2)

    def test_counter_matches_hand_counted_pairs(self):
        report = self.evaluate()
        self.assertEqual(report.verdict, "review-required")
        self.assertEqual(len(report.records), 8)
        self.assertEqual(len(self.audit), 8)
        self.assertEqual(self.review(report).disposition, "requires-explicit-owner-review")

    def test_first_regression_stops_before_other_inputs(self):
        report = self.evaluate("miscount")
        self.assertEqual(report.verdict, "failed")
        self.assertEqual([r.case_id for r in report.records], ["basic", "basic"])
        with self.assertRaises(EvaluationDenied):
            self.review(report)

    def test_false_accept_on_last_vector_prevents_review(self):
        report = self.evaluate("false-accept")
        self.assertEqual(report.verdict, "failed")
        self.assertEqual(len(report.records), 8)
        with self.assertRaises(EvaluationDenied):
            self.review(report)

    def test_audit_substitution_disagrees_with_retained_digest(self):
        report = self.evaluate()
        self.assertEqual(report.verdict, "review-required")
        last = replace(report.records[-1], audit=payload_digest(b"substitution"))
        changed = replace(report, records=report.records[:-1]+(last,))
        with self.assertRaises(EvaluationDenied):
            self.review(changed)
