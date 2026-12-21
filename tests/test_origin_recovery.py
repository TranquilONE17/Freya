"""Synthetic evidence classifier trials. No native origin authority here."""
from contextlib import contextmanager
from dataclasses import replace
import unittest

from freya.memory.origin_recovery import (
    OriginRecoveryRecord, OriginObservation, RecoveryDenied, inspect_origin,
)


class OriginTrials(unittest.TestCase):
    def setUp(self):
        self.record=OriginRecoveryRecord(1,"0"*64,"1"*64,"2"*64,"3"*64,
                                         "4"*32,"5"*32,"6"*64,"7"*64,"8"*64,"staged")
        self.tip=self.record.head()
        self.observation=OriginObservation(self.record.subject,self.record.scope,self.record.files,
                                           self.record.operation,self.record.candidate,
                                           self.record.dispatch,1,None,None)
        self.valid=True
        self.calls=0

    @contextmanager
    def observe(self,record):
        self.calls+=1
        yield self.observation

    def inspect(self, **kwargs):
        return inspect_origin(self.record,**dict(dict(latest=lambda:self.tip,observe=self.observe,
                                                       live=lambda:self.valid),**kwargs))

    def deny(self,**kwargs):
        with self.assertRaisesRegex(RecoveryDenied,"^Origin recovery evidence unavailable\\.$"):
            self.inspect(**kwargs)

    def phase(self,phase):
        self.record=replace(self.record,phase=phase,outcome="9"*64)
        self.tip=self.record.head()
        self.observation=replace(self.observation,event_count=2,outcome_state="succeeded",
                                 outcome_hash="9"*64)

    def test_pending_candidate_never_adopted(self):
        a=self.inspect()
        self.assertEqual((a.status,a.observed_inventory),("unresolved","candidate"))
        self.assertIsNone(a.direct_inputs)
        self.assertIsNone(a.distinct_sources)

    def test_pending_prior_is_not_proof_of_no_effect(self):
        self.observation=replace(self.observation,inventory=self.record.prior)
        self.assertEqual(self.inspect().status,"unresolved")

    def test_success_on_disk_alone_is_unresolved(self):
        self.observation=replace(self.observation,event_count=2,outcome_state="succeeded",
                                 outcome_hash="9"*64)
        self.assertEqual(self.inspect().status,"unresolved")

    def test_unknown_outcome_remains_unresolved(self):
        self.observation=replace(self.observation,event_count=2,outcome_state="unknown-outcome",
                                 outcome_hash="9"*64)
        self.assertEqual(self.inspect().status,"unresolved")

    def test_confirmed_observation_is_not_publication(self):
        self.phase("observed")
        self.assertEqual(self.inspect().status,"observed-unpublished")

    def test_previous_publication_requires_exact_outcome(self):
        self.phase("published")
        self.assertEqual(self.inspect().status,"published-observed")
        self.observation=replace(self.observation,outcome_hash="a"*64)
        self.deny()

    def test_prior_restored_after_observation_denied(self):
        self.phase("observed")
        self.observation=replace(self.observation,inventory=self.record.prior)
        self.deny()

    def test_observed_outcome_not_independently_matched(self):
        self.phase("observed")
        for obs in (replace(self.observation,event_count=1,outcome_state=None,outcome_hash=None),
                    replace(self.observation,outcome_state="unknown-outcome")):
            with self.subTest(obs=repr(obs)):
                self.observation=obs
                self.deny()

    def test_no_witness_no_native_observation(self):
        self.tip=None
        self.deny()
        self.assertEqual(self.calls,0)

    def test_same_generation_fork_denied(self):
        self.tip=replace(self.record,candidate="f"*64).head()
        self.deny()
        self.assertEqual(self.calls,0)

    def test_older_generation_denied(self):
        self.tip=(0,self.tip[1])
        self.deny()

    def test_cross_domain_each_field_denied(self):
        original=self.observation
        for field,value in (("subject","a"*64),("scope","a"*64),("files","a"*64),
                            ("operation","b"*32),("dispatch","a"*64),("inventory","a"*64)):
            with self.subTest(field=field):
                self.observation=replace(original,**{field:value})
                self.deny()

    def test_bad_event_shapes_denied(self):
        original=self.observation
        for changes in ({"event_count":True},{"event_count":3},{"event_count":0},
                        {"event_count":2},{"outcome_state":"succeeded"},
                        {"event_count":2,"outcome_state":"denied","outcome_hash":"9"*64}):
            with self.subTest(changes=changes):
                self.observation=replace(original,**changes)
                self.deny()

    def test_update_during_read_denied(self):
        @contextmanager
        def changed(_):
            self.tip=(2,"a"*64)
            yield self.observation
        self.deny(observe=changed)

    def test_update_during_exit_denied(self):
        @contextmanager
        def changed(_):
            yield self.observation
            self.tip=(2,"f"*64)
        self.deny(observe=changed)

    def test_revoke_during_exit_denied(self):
        @contextmanager
        def changed(_):
            yield self.observation
            self.valid=False
        self.deny(observe=changed)

    def test_native_integrity_failure_on_exit_denied(self):
        @contextmanager
        def changed(_):
            yield self.observation
            raise ValueError("synthetic private data")
        self.deny(observe=changed)

    def test_wrong_record_shape_denied(self):
        for record in (replace(self.record,generation=True),
                       replace(self.record,candidate=self.record.prior),
                       replace(self.record,phase="published"),
                       replace(self.record,phase="staged",outcome="9"*64)):
            with self.subTest(record=repr(record)):
                self.record=record
                self.deny()

    def test_revocation_before_read_denied(self):
        self.valid=False
        self.deny()
        self.assertEqual(self.calls,0)


if __name__=="__main__":
    unittest.main()
