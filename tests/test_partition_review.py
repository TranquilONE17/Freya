"""Synthetic independent owners with no communication or payload."""
from dataclasses import replace
from itertools import product
import unittest

from freya.memory.partition_review import Share, Side, assess, ReviewDenied


class PartitionTests(unittest.TestCase):
    def setUp(self):
        self.share = Share("a"*32, "b"*32, "c"*32, "d"*32, 4)
        self.left = Side(self.share.source,self.share.identity(),2,"consent",0)
        self.right = Side(self.share.recipient,self.share.identity(),6,"consent",0)
        self.pins = self.left.head(), self.right.head()

    def review(self, **kw):
        opts = dict(source=lambda:self.left, recipient=lambda:self.right,
                    latest=lambda:self.pins, live=lambda:True)
        opts.update(kw)
        return assess(self.share,**opts)

    def test_all_decision_pairs(self):
        for a,b in product(("consent","revoke","delete"),repeat=2):
            self.left=replace(self.left,decision=a,tombstone=5 if a=="delete" else 0)
            self.right=replace(self.right,decision=b,tombstone=11 if b=="delete" else 0)
            self.pins=self.left.head(),self.right.head()
            verdict=self.review()
            if a==b=="delete":
                self.assertEqual(verdict,"deletion-observed")
            elif "delete" in (a,b):
                self.assertEqual(verdict,"deletion-pending")
            elif "revoke" in (a,b):
                self.assertEqual(verdict,"revoked")
            else:
                self.assertEqual(verdict,"mutual-consent-observed")

    def test_missing_either_authority_blocks_even_with_retained_heads(self):
        for k in ("source","recipient","latest"):
            with self.assertRaises(ReviewDenied):
                self.review(**{k:lambda:None})

    def test_partition_then_newer_revocation_and_stale_reconnect(self):
        old = self.left
        updated = replace(old,sequence=3,decision="revoke")
        self.pins=updated.head(),self.right.head()
        def offline():
            raise TimeoutError("disconnected")
        with self.assertRaises(ReviewDenied):
            self.review(source=offline)
        with self.assertRaises(ReviewDenied):
            self.review()
        self.left=updated
        self.assertEqual(self.review(),"revoked")

    def test_same_sequence_fork(self):
        self.right=replace(self.right,decision="revoke")
        with self.assertRaises(ReviewDenied):
            self.review()

    def test_adjacent_share_cannot_reuse_consent(self):
        old=self.share
        for field,value in (("scope","f"*32),("artifact","1"*32),("version",5)):
            self.share=replace(old,**{field:value})
            with self.assertRaises(ReviewDenied):
                self.review()

    def test_self_share_is_out_of_scope(self):
        with self.assertRaises(ReviewDenied):
            replace(self.share,recipient=self.share.source).identity()

    def test_swapped_owners_with_matching_pins(self):
        self.left,self.right=self.right,self.left
        self.pins=self.left.head(),self.right.head()
        with self.assertRaises(ReviewDenied):
            self.review()

    def test_invalid_deletion_proof(self):
        for decision,idx in (("consent",2),("delete",0),("delete",True),
                             ("revoke",1),("unknown",0)):
            with self.assertRaises(ReviewDenied):
                replace(self.left,decision=decision,tombstone=idx).head()

    def test_retained_generation_cannot_be_boolean(self):
        self.left=replace(self.left,sequence=1)
        self.pins=(True,self.left.head()[1]),self.right.head()
        with self.assertRaises(ReviewDenied):
            self.review()

    def test_during_review_owner_moves(self):
        def moving():
            self.pins=self.left.head(),replace(self.right,sequence=7).head()
            return self.right
        with self.assertRaises(ReviewDenied):
            self.review(recipient=moving)

    def test_denied_permission(self):
        for value in (False,1,None):
            with self.assertRaises(ReviewDenied):
                self.review(live=lambda:value)

    def test_after_deletion_old_grant_cannot_be_restored(self):
        deleted = replace(self.right,sequence=7,tombstone=100,decision="delete")
        self.pins=self.left.head(),deleted.head()
        self.assertEqual(self.review(recipient=lambda:deleted),"deletion-pending")
        with self.assertRaises(ReviewDenied):
            self.review()

    def test_receiver_changes_between_samples(self):
        samples=iter([self.right,replace(self.right,sequence=7)])
        with self.assertRaises(ReviewDenied):
            self.review(recipient=lambda:next(samples))

    def test_only_withdrawal_or_deletion_advances_existing_share(self):
        from freya.memory.partition_review import successor
        for a,b in product(("consent","revoke","delete"),repeat=2):
            old=replace(self.left,decision=a,tombstone=5 if a=="delete" else 0)
            new=replace(self.left,sequence=3,decision=b,tombstone=7 if b=="delete" else 0)
            if (a,b) in (("consent","revoke"),("consent","delete"),("revoke","delete")):
                self.assertEqual(successor(self.share,old,new,prior_head=old.head()),new.head())
            else:
                with self.assertRaises(ReviewDenied):
                    successor(self.share,old,new,prior_head=old.head())

    def test_cross_owner_and_nonconsecutive_transition_denied(self):
        from freya.memory.partition_review import successor
        for field,value in (("authority",self.right.authority),("sequence",4),
                            ("sequence",2),("share","f"*64)):
            new=replace(self.left,sequence=3,decision="revoke")
            with self.assertRaises(ReviewDenied):
                successor(self.share,self.left,replace(new,**{field:value}),
                          prior_head=self.left.head())

    def test_stale_or_forked_parent_transition_denied(self):
        from freya.memory.partition_review import successor
        new=replace(self.left,sequence=3,decision="delete",tombstone=1)
        with self.assertRaises(ReviewDenied):
            successor(self.share,self.left,new,prior_head=(2,"0"*64))
