"""Synthetic independent-head classifier cases; no native ledger changes."""
from contextlib import contextmanager
from dataclasses import replace
import unittest

from freya.tasks.linux_handback import WorkerBinding,ExitReceipt,HandbackDenied
from freya.tasks.handback_accounting import ChargeObservation,inspect_charge


class ChargeTrials(unittest.TestCase):
    def setUp(self):
        self.binding=WorkerBinding(*[c*32 for c in "abcde"],3,(1,128,0,2))
        self.receipt=ExitReceipt(self.binding.digest(),"f"*32,1,2,3,-9,10,30,1,20,"1"*64)
        self.exit_pin=self.receipt.digest()
        self.resolution=None
        self.record=ChargeObservation(4,self.binding.digest(),"2"*64,self.binding.resources,1,
                                      "unknown-outcome",False,self.exit_pin,None)
        self.tip=self.record.head()
        self.valid=True
        self.calls=0

    @contextmanager
    def observe(self,_):
        self.calls+=1
        yield self.record

    def inspect(self,**kwargs):
        return inspect_charge(self.binding,self.receipt,**dict(dict(
            observe=self.observe,latest=lambda:self.tip,retained_exit=lambda:self.exit_pin,
            retained_resolution=lambda:self.resolution,live=lambda:self.valid),**kwargs))

    def deny(self,**kwargs):
        with self.assertRaises(HandbackDenied):
            self.inspect(**kwargs)

    def update(self,**kwargs):
        self.record=replace(self.record,**kwargs)
        self.tip=self.record.head()

    def test_exit_is_not_effect_resolution_or_capacity_return(self):
        a=self.inspect()
        self.assertEqual(a.status,"exit-observed-charge-held")
        self.assertTrue(a.exit_verified)
        self.assertFalse(a.resolution_verified)
        self.assertEqual(a.resources,self.binding.resources)
        self.assertFalse(hasattr(a,"release"))

    def test_missing_exit_held(self):
        self.receipt=None
        self.exit_pin=None
        self.update(exit_digest=None)
        a=self.inspect()
        self.assertEqual(a.status,"exit-unverified-charge-held")
        self.assertFalse(a.exit_verified)

    def test_disk_success_not_independent_resolution(self):
        self.update(outcome="succeeded",resolution="3"*64,closed=True)
        a=self.inspect()
        self.assertEqual(a.status,"inconsistent-closed")
        self.assertFalse(a.resolution_verified)

    def test_closed_but_unknown_outcome_inconsistent(self):
        self.resolution="3"*64
        self.update(resolution=self.resolution,closed=True)
        self.assertEqual(self.inspect().status,"inconsistent-closed")

    def test_exact_verified_prior_closure_observed_only(self):
        self.resolution="3"*64
        self.update(outcome="failed-known",resolution=self.resolution,closed=True)
        a=self.inspect()
        self.assertEqual(a.status,"verified-closure-observed")
        self.assertTrue(a.resolution_verified)
        self.assertFalse(hasattr(a,"admit"))

    def test_resolved_but_open_stays_held(self):
        self.resolution="3"*64
        self.update(outcome="succeeded",resolution=self.resolution)
        self.assertEqual(self.inspect().status,"exit-observed-charge-held")

    def test_wrong_resolution_pin_inconsistent(self):
        self.resolution="4"*64
        self.update(outcome="succeeded",resolution="3"*64,closed=True)
        self.assertEqual(self.inspect().status,"inconsistent-closed")

    def test_closed_without_exit_inconsistent(self):
        self.receipt=None
        self.exit_pin=None
        self.resolution="3"*64
        self.update(exit_digest=None,outcome="succeeded",resolution=self.resolution,closed=True)
        self.assertEqual(self.inspect().status,"inconsistent-closed")

    def test_swapped_binding_refused(self):
        self.update(binding="a"*64)
        self.deny()

    def test_swapped_reservation_vector_refused(self):
        self.update(resources=(2,128,0,2))
        self.deny()

    def test_swapped_receipt_refused(self):
        self.receipt=replace(self.receipt,proof="f"*64)
        self.deny()
        self.assertEqual(self.calls,0)

    def test_missing_independent_exit_refused(self):
        self.exit_pin=None
        self.deny()
        self.assertEqual(self.calls,0)

    def test_missing_or_rollback_head_refused(self):
        for head in (None,(self.tip[0]-1,self.tip[1]),(self.tip[0],"f"*64)):
            self.tip=head
            self.deny()

    def test_duplicate_dispatch_refused(self):
        self.record=replace(self.record,dispatch_count=2)
        self.deny()

    def test_changed_head_after_read_exit_refused(self):
        @contextmanager
        def observe(_):
            yield self.record
            self.tip=(self.tip[0]+1,"f"*64)
        self.deny(observe=observe)

    def test_changed_resolution_during_observation_refused(self):
        @contextmanager
        def observe(_):
            self.resolution="3"*64
            yield self.record
        self.deny(observe=observe)

    def test_revoked_after_context_exit_refused(self):
        @contextmanager
        def observe(_):
            yield self.record
            self.valid=False
        self.deny(observe=observe)

    def test_native_verification_exception_withheld(self):
        @contextmanager
        def observe(_):
            yield self.record
            raise RuntimeError("synthetic private diagnostic")
        with self.assertRaisesRegex(HandbackDenied,"^Independent handback evidence unavailable\\.$"):
            self.inspect(observe=observe)


if __name__=="__main__":
    unittest.main()
