"""Deterministic offline failover and page cache checks."""
from dataclasses import replace
from hashlib import sha256
import unittest
from unittest.mock import patch

from freya.storage.page_reader import (
    PageReply, ReadDenied, ReplicaUnavailable, make_plan, read_pages, workload_identity,
)

A, B, C = ("a"*32, "b"*32, "c"*32)
SOURCE = b"0"*1024 + b"1"*1024 + b"2"*1024 + b"tail"


class PageTests(unittest.TestCase):
    def setUp(self):
        self.plan = make_plan(SOURCE, generation=4, page_size=1024,
                              replicas=(A, B), cache_bytes=2048, timeout_ms=5000)
        self.pin = self.plan.identity()
        self.calls = []
        self.grant = True

    def fetch(self, request):
        self.calls.append(request)
        offset = request.index * 1024
        return PageReply(request, SOURCE[offset:offset+1024])

    def read(self, order=(0,1,0,2,3), **kw):
        opts = dict(fetch=self.fetch, expected_workload=workload_identity(self.plan, order),
                    live=lambda: self.grant, current=lambda: self.pin)
        opts.update(kw)
        return read_pages(self.plan, order, **opts)

    def test_order_duplicates_and_short_final_page(self):
        result = self.read()
        expected = SOURCE[:2048]+SOURCE[:1024]+SOURCE[2048:]
        self.assertEqual(result.digest, sha256(expected).hexdigest())
        self.assertEqual(result.bytes_read,len(expected))
        self.assertEqual(result.source_bytes,len(SOURCE))
        self.assertEqual(result.attempts,4)
        self.assertEqual(result.cache_hits,1)
        self.assertEqual(result.peak_cache_bytes,2048)
        self.assertFalse(hasattr(result,"data"))

    def test_lru_evicts_least_recently_read(self):
        self.read((0,1,0,2,0,1))
        self.assertEqual([r.index for r in self.calls],[0,1,2,1])

    def test_cache_is_local_to_one_call(self):
        self.read((0,0))
        self.read((0,0))
        self.assertEqual(len(self.calls),2)
        self.assertNotEqual(self.calls[0].run,self.calls[1].run)

    def test_cache_can_be_disabled(self):
        self.plan = replace(self.plan,cache_bytes=0)
        self.pin = self.plan.identity()
        result = self.read((0,0))
        self.assertEqual((result.cache_hits,result.peak_cache_bytes,result.attempts),(0,0,2))

    def test_bounded_cache_with_tail(self):
        self.plan = replace(self.plan,cache_bytes=4)
        self.pin = self.plan.identity()
        result = self.read((0,3,0,3))
        self.assertEqual(result.peak_cache_bytes,4)
        self.assertEqual(result.cache_hits,1)

    def test_single_failure_retires_replica_for_remaining_reads(self):
        def fetch(req):
            resp = self.fetch(req)
            if req.replica == A and req.index == 1:
                raise ReplicaUnavailable()
            return resp
        result = self.read(fetch=fetch)
        self.assertEqual([(x.replica,x.index) for x in self.calls],
                         [(A,0),(A,1),(B,1),(B,2),(B,3)])
        self.assertEqual((result.failovers,result.attempts),(1,5))
        self.assertEqual(result.digest,
                         sha256(SOURCE[:2048]+SOURCE[:1024]+SOURCE[2048:]).hexdigest())

    def test_three_routes_two_failures(self):
        self.plan=replace(self.plan, replicas=(A,B,C))
        self.pin=self.plan.identity()
        def fetch(req):
            if req.replica!=C:
                raise ReplicaUnavailable()
            return self.fetch(req)
        result=self.read((3,),fetch=fetch)
        self.assertEqual((result.failovers,result.attempts),(2,3))

    def test_all_replicas_unavailable(self):
        def fetch(req):
            self.calls.append(req)
            raise ReplicaUnavailable()
        with self.assertRaises(ReadDenied):
            self.read(fetch=fetch)
        self.assertEqual(len(self.calls),2)

    def test_other_errors_cannot_trigger_retry(self):
        for exc in (RuntimeError("private detail"),TimeoutError(),PermissionError(),
                    ConnectionError(),OSError()):
            self.calls.clear()
            def fetch(req):
                self.calls.append(req)
                raise exc
            with self.assertRaises(ReadDenied) as error:
                self.read(fetch=fetch)
            self.assertNotIn("private detail",str(error.exception))
            self.assertEqual(len(self.calls),1)

    def test_invalid_bytes_never_fail_over(self):
        for invalid in (b"", b"z"*1024,b"0"*1023,b"0"*1025,bytearray(b"0"*1024),None):
            self.calls.clear()
            def fetch(req):
                self.calls.append(req)
                return PageReply(req,invalid)
            with self.assertRaises(ReadDenied):
                self.read(fetch=fetch)
            self.assertEqual(len(self.calls),1)

    def test_short_tail_must_match_exact_length(self):
        with self.assertRaises(ReadDenied):
            self.read((3,),fetch=lambda req:PageReply(req,b"tail\0"))

    def test_request_binding_cannot_be_substituted(self):
        for k,v in dict(generation=3, index=False, replica=B, sequence=True,
                        run="0"*32, plan="0"*64, timeout_ms=0).items():
            with self.subTest(field=k), self.assertRaises(ReadDenied):
                self.read((0,),fetch=lambda r:PageReply(replace(r,**{k:v}),SOURCE[:1024]))

    def test_replayed_reply_from_prior_run(self):
        self.read((0,))
        saved=self.calls[0]
        with self.assertRaises(ReadDenied):
            self.read((0,),fetch=lambda r: self.fetch(saved))

    def test_mutated_request_fails(self):
        def fetch(req):
            object.__setattr__(req,"generation",3)
            return self.fetch(req)
        with self.assertRaises(ReadDenied):
            self.read((0,),fetch=fetch)

    def test_bad_indexes_rejected_before_any_fetch(self):
        for order in ((),[1],(0,True),(0,-1),(1,4),(0,1.0),(1,)*1025):
            with self.subTest(size=len(order)),self.assertRaises(ReadDenied):
                self.read(order)
        self.assertFalse(self.calls)

    def test_invalid_plan(self):
        for kwargs in (dict(generation=False),dict(generation=0),dict(page_size=0),
                       dict(page_size=1023),dict(replicas=()),dict(replicas=(A,A)),
                       dict(replicas=(A,"path")),dict(cache_bytes=-1),
                       dict(timeout_ms=True),dict(timeout_ms=0),dict(pages=()),
                       dict(pages=(None,)*4),dict(size=0)):
            with self.subTest(fields=kwargs),self.assertRaises(ReadDenied):
                replace(self.plan,**kwargs).identity()

    def test_plan_identity_includes_order_and_generation(self):
        self.assertNotEqual(replace(self.plan,replicas=(B,A)).identity(),self.pin)
        self.assertNotEqual(replace(self.plan,generation=5).identity(),self.pin)

    def test_unknown_grant_is_denial(self):
        for grant in (1,False,None,"ok"):
            with self.assertRaises(ReadDenied):
                self.read(live=lambda:grant)
        self.assertFalse(self.calls)

    def test_missing_stale_or_forked_pin(self):
        for pin in (None, self.pin.upper(), replace(self.plan,generation=5).identity()):
            with self.assertRaises(ReadDenied):
                self.read(current=lambda:pin)
        self.assertFalse(self.calls)

    def test_revoked_after_fetch(self):
        def fetch(req):
            self.grant=False
            return self.fetch(req)
        with self.assertRaises(ReadDenied):
            self.read((0,),fetch=fetch)

    def test_revoked_between_attempts_stops_failover(self):
        def fetch(req):
            self.calls.append(req)
            self.grant=False
            raise ReplicaUnavailable()
        with self.assertRaises(ReadDenied):
            self.read(fetch=fetch)
        self.assertEqual(len(self.calls),1)

    def test_stale_version_after_first_page(self):
        def fetch(req):
            self.pin=replace(self.plan,generation=5).identity()
            return self.fetch(req)
        with self.assertRaises(ReadDenied):
            self.read(fetch=fetch)
        self.assertEqual(len(self.calls),1)

    def test_read_deadline_enforced_on_late_success(self):
        now=[10]
        def fetch(req):
            now[0]+=5_000_000_000
            return self.fetch(req)
        with patch("freya.storage.page_reader.monotonic_ns",side_effect=lambda:now[0]):
            with self.assertRaises(ReadDenied):
                self.read((0,),fetch=fetch)

    def test_deadline_cannot_reset_on_failover(self):
        now=[10]
        def fetch(req):
            resp=self.fetch(req)
            now[0]+=3_000_000_000
            if req.replica==A:
                raise ReplicaUnavailable()
            return resp
        with patch("freya.storage.page_reader.monotonic_ns",side_effect=lambda:now[0]):
            with self.assertRaises(ReadDenied):
                self.read((0,),fetch=fetch)
        self.assertEqual([r.timeout_ms for r in self.calls],[5000,2000])

    def test_changed_order_cannot_reuse_workload(self):
        original = workload_identity(self.plan, (0,1,1))
        for altered in ((1,0,1),(0,1),(0,1,1,1)):
            with self.assertRaises(ReadDenied):
                self.read(altered,expected_workload=original)
        self.assertFalse(self.calls)

    def test_missing_workload_pin(self):
        with self.assertRaises(ReadDenied):
            self.read(expected_workload=None)
        self.assertFalse(self.calls)

    def test_end_of_read_revocation_after_cache_hit(self):
        calls = [0]
        def current():
            calls[0] += 1
            # Before and after the first fetch, the cached page, final check.
            return self.pin if calls[0]<4 else None
        with self.assertRaises(ReadDenied):
            self.read((0,0),current=current)
        self.assertEqual(len(self.calls),1)

    def test_total_transfer_bound(self):
        plan=make_plan(b"x"*65536, generation=1, page_size=65536,
                       replicas=(A,), cache_bytes=0, timeout_ms=1000)
        with self.assertRaises(ReadDenied):
            workload_identity(plan,(0,)*257)

    def test_oversize_and_non_byte_source_refused(self):
        for source in (bytearray(SOURCE), b"", b"x"*(4*1024*1024+1)):
            with self.assertRaises(ReadDenied):
                make_plan(source, generation=1, page_size=4096, replicas=(A,),
                          cache_bytes=0,timeout_ms=5000)

    def test_identical_bytes_from_another_page_are_not_interchangeable(self):
        self.plan=make_plan(b"x"*2048,generation=7,page_size=1024,replicas=(A,),
                            cache_bytes=0,timeout_ms=1000)
        self.pin=self.plan.identity()
        with self.assertRaises(ReadDenied):
            self.read((1,),fetch=lambda r:PageReply(replace(r,index=0),b"x"*1024))

    def test_malformed_reply_is_never_a_retry(self):
        def fetch(req):
            self.calls.append(req)
            return None
        with self.assertRaises(ReadDenied):
            self.read(fetch=fetch)
        self.assertEqual(len(self.calls),1)
