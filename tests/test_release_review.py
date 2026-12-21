"""Source-only contract tests: no native installation or actual user state."""
from contextlib import contextmanager
from dataclasses import replace
from hashlib import sha256
import unittest

from freya.storage.release_review import (
    ActiveHead, ReleaseIdentity, StateSeal, RehearsalPlan, StageObservation,
    RehearsalTrace, ReviewPins, ReviewDenied, inspect_rehearsal,
)


def h(value):
    return sha256(value.encode("ascii")).hexdigest()


def example():
    old = ReleaseIdentity((1, 0, 0), (1, 0), 1, h("old-artifact"),
                          h("old-manifest"), h("old-schema"))
    new = ReleaseIdentity((1, 1, 0), (1, 1), 2, h("new-artifact"),
                          h("new-manifest"), h("new-schema"))
    head = ActiveHead(7, old.identity(), h("older-head"))
    seal = StateSeal(*(h(x) for x in ("logical", "audit", "policy",
                                     "deletions", "task-receipts", "capacity")))
    plan = RehearsalPlan(h("fixture"), old, new, head, seal, h("runner"),
                         h("isolation"), h("compat-suite"))
    trace = make_trace(plan)
    return plan, trace


def make_trace(plan, *, snapshots=None, states=None):
    prior = plan.active.identity()
    steps = []
    for i, phase in enumerate(("baseline", "upgraded", "rolled-back")):
        release = plan.candidate if i == 1 else plan.baseline
        step = StageObservation(
            plan.identity(), phase, plan.active.generation+i, prior,
            release.identity(), (snapshots or [h("db0"), h("db1"), h("db2")])[i],
            (states or [plan.expected]*3)[i], 0, "complete",
            h(phase+"-integrity"), h(phase+"-compatibility"), h(phase+"-isolation"),
        )
        steps.append(step)
        prior = step.identity()
    return RehearsalTrace(tuple(steps))


def pin(plan, trace):
    # Synthetic independent witness; real caller must use retained authority.
    return ReviewPins(plan.identity(), trace.identity(), plan.active.identity(),
                      plan.expected.policy, 1)


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.plan, self.trace = example()
        self.pins = pin(self.plan, self.trace)

    def inspect(self, *, plan=None, trace=None, retained=None, live=None, observe=None):
        trace = self.trace if trace is None else trace
        @contextmanager
        def read(_):
            yield trace
        return inspect_rehearsal(self.plan if plan is None else plan,
                                retained=retained or (lambda: self.pins),
                                live=live or (lambda: True), observe=observe or read)

    def test_complete_roundtrip_only_emits_review_packet(self):
        result = self.inspect()
        self.assertEqual(result.status, "rehearsal-reviewed-not-authorized")
        self.assertEqual(result.trace, self.trace.identity())
        self.assertEqual(result.plan, self.plan.identity())
        self.assertFalse(hasattr(result, "execute"))
        self.assertFalse(hasattr(result, "permission"))
        self.assertEqual(self.plan.active.generation, 7)

    def test_rollback_is_new_generation_not_rewound_lineage(self):
        stages = self.trace.stages
        self.assertEqual([x.generation for x in stages], [7, 8, 9])
        self.assertEqual(stages[-1].release, stages[0].release)
        self.assertEqual(stages[-1].previous, stages[1].identity())
        self.inspect()

    def test_no_schema_change_allowed_if_pinned_equal(self):
        new = replace(self.plan.candidate, schema_revision=1,
                      schema=self.plan.baseline.schema)
        plan = replace(self.plan, candidate=new)
        trace = make_trace(plan)
        self.assertEqual(self.inspect(plan=plan, trace=trace,
                          retained=lambda: pin(plan, trace)).status,
                         "rehearsal-reviewed-not-authorized")

    def test_bad_release_contracts(self):
        old, new = self.plan.baseline, self.plan.candidate
        for broken in (old, replace(new, version=(0, 9, 9)),
                       replace(new, contract=(2, 0)),
                       replace(new, contract=(1, 0), version=(1, 0, 0)),
                       replace(new, schema_revision=0),
                       replace(new, schema_revision=1),
                       replace(new, schema=old.schema),
                       replace(new, artifact=old.artifact),
                       replace(new, schema_revision=True),
                       replace(new, version=(1, True, 0))):
            with self.subTest(broken=broken), self.assertRaises(ReviewDenied):
                self.inspect(plan=replace(self.plan, candidate=broken))

    def test_noncanonical_version(self):
        with self.assertRaises(ReviewDenied):
            self.inspect(plan=replace(self.plan, candidate=replace(
                self.plan.candidate, version=[1, 2, 3])))

    def test_head_must_bind_baseline(self):
        with self.assertRaises(ReviewDenied):
            self.inspect(plan=replace(self.plan, active=replace(
                self.plan.active, release=self.plan.candidate.identity())))

    def test_generation_overflow(self):
        with self.assertRaises(ReviewDenied):
            self.inspect(plan=replace(self.plan, active=replace(
                self.plan.active, generation=2**63-2)))

    def test_wrong_plan_pin(self):
        with self.assertRaises(ReviewDenied):
            self.inspect(retained=lambda: replace(self.pins, plan=h("other")))

    def test_wrong_trace_pin(self):
        with self.assertRaises(ReviewDenied):
            self.inspect(retained=lambda: replace(self.pins, trace=h("other")))

    def test_wrong_active_head(self):
        with self.assertRaises(ReviewDenied):
            self.inspect(retained=lambda: replace(self.pins, active=h("other")))

    def test_wrong_policy(self):
        with self.assertRaises(ReviewDenied):
            self.inspect(retained=lambda: replace(self.pins, policy=h("other")))

    def test_missing_pin(self):
        with self.assertRaises(ReviewDenied):
            self.inspect(retained=lambda: None)

    def test_nonliteral_authority(self):
        for grant in (1, None, False, "yes"):
            with self.subTest(grant=grant), self.assertRaises(ReviewDenied):
                self.inspect(live=lambda: grant)

    def test_grant_revoked_while_observed(self):
        grants = iter([True, True, False])
        with self.assertRaises(ReviewDenied):
            self.inspect(live=lambda: next(grants))

    def test_retained_witness_moves_during_review(self):
        reads = iter([self.pins, replace(self.pins, epoch=2)])
        with self.assertRaises(ReviewDenied):
            self.inspect(retained=lambda: next(reads))

    def test_retained_witness_moves_after_lock_exit(self):
        current = [self.pins]
        @contextmanager
        def observe(_):
            yield self.trace
            current[0] = replace(self.pins, epoch=2)
        with self.assertRaises(ReviewDenied):
            self.inspect(observe=observe, retained=lambda: current[0])

    def test_observer_error(self):
        def fault(_):
            raise RuntimeError("untrusted error")
        with self.assertRaisesRegex(ReviewDenied, "^Release rehearsal evidence unavailable"):
            self.inspect(observe=fault)

    def test_suppressed_inner_exception_cannot_pass(self):
        @contextmanager
        def observe(_):
            try:
                yield RehearsalTrace(self.trace.stages[:2])
            except ReviewDenied:
                pass
        with self.assertRaises(ReviewDenied):
            self.inspect(observe=observe)

    def reject_trace(self, trace):
        # Pin the presented bytes independently: structural/invariant defects
        # must fail even if the external witness matches the presented trace.
        with self.assertRaises(ReviewDenied):
            self.inspect(trace=trace, retained=lambda: pin(self.plan, trace))

    def test_missing_stage(self):
        self.reject_trace(RehearsalTrace(self.trace.stages[:2]))

    def test_extra_stage(self):
        self.reject_trace(RehearsalTrace(self.trace.stages+(self.trace.stages[-1],)))

    def test_reordered_stages(self):
        self.reject_trace(RehearsalTrace(self.trace.stages[::-1]))

    def test_duplicate_stage(self):
        a,b,c = self.trace.stages
        self.reject_trace(RehearsalTrace((a,b,b)))

    def test_invalid_stage_fields(self):
        a,b,c = self.trace.stages
        for fields in ({"plan": h("other")}, {"phase": "rolled-back"},
                       {"generation": 7}, {"previous": h("fork")},
                       {"release": a.release}, {"unresolved": 1},
                       {"unresolved": False}, {"outcome": "interrupted"},
                       {"outcome": "unknown"}, {"snapshot": "bad"},
                       {"integrity": ""}, {"compatibility": None},
                       {"isolation": ""}):
            with self.subTest(fields=fields):
                self.reject_trace(RehearsalTrace((a,replace(b,**fields),c)))

    def test_wrong_rollback_artifact_and_parent(self):
        a,b,c = self.trace.stages
        for fields in ({"release": b.release}, {"previous": a.identity()},
                       {"generation": 7}):
            with self.subTest(fields=fields):
                self.reject_trace(RehearsalTrace((a,b,replace(c,**fields))))

    def test_every_protected_component_must_survive(self):
        for key in ("logical", "audit", "policy", "deletions", "tasks", "capacity"):
            changed = replace(self.plan.expected, **{key: h("changed")})
            with self.subTest(component=key):
                self.reject_trace(make_trace(self.plan, states=[
                    self.plan.expected, changed, self.plan.expected]))
                self.reject_trace(make_trace(self.plan, states=[
                    self.plan.expected, self.plan.expected, changed]))

    def test_snapshot_changed_after_pin(self):
        self.reject_trace(RehearsalTrace((self.trace.stages[0],self.trace.stages[1],
                            replace(self.trace.stages[2],unresolved=1))))
        changed = make_trace(self.plan, snapshots=[h("db0"),h("db1"),h("other")])
        with self.assertRaises(ReviewDenied):
            self.inspect(trace=changed)

    def test_reused_stage_proof_denied(self):
        a,b,c = self.trace.stages
        self.reject_trace(RehearsalTrace((a,b,replace(c,integrity=a.integrity))))

    def test_same_stage_proof_in_multiple_roles_denied(self):
        a,b,c = self.trace.stages
        self.reject_trace(RehearsalTrace((a,b,replace(c,compatibility=c.integrity))))

    def test_stale_report_after_policy_rotation(self):
        changed = replace(self.plan, expected=replace(self.plan.expected, policy=h("new policy")))
        with self.assertRaises(ReviewDenied):
            self.inspect(plan=changed)

    def test_mutated_witness_between_read_and_grant_recheck(self):
        witness = self.pins
        reads = [0]
        def live():
            reads[0] += 1
            if reads[0] == 2:
                object.__setattr__(witness, "epoch", 2)
            return True
        with self.assertRaises(ReviewDenied):
            self.inspect(live=live)

    def test_mutation_of_observation_after_custody_exit(self):
        @contextmanager
        def observe(_):
            yield self.trace
            object.__setattr__(self.trace.stages[-1], "snapshot", h("changed"))
        with self.assertRaises(ReviewDenied):
            self.inspect(observe=observe)

    def test_incompatible_minor_version_regression(self):
        old = replace(self.plan.baseline, contract=(1, 2))
        plan = replace(self.plan, baseline=old, active=replace(self.plan.active,
                       release=old.identity()))
        with self.assertRaises(ReviewDenied):
            self.inspect(plan=plan)
