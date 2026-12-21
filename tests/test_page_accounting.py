"""Single-operation page trials using R13 Capacity and R14 AnchorStore.

Private temporary fixture only. The host reserves once before the read, holds
the original witnessed tip in memory, and checks the exact open charge before
allowing reads. No worker is launched. The tests exercise the base ledger,
with synthetic availability and grant data. Native telemetry, independent
physical retention, broker dispatch and RecoveryCapacity remain untested.
"""
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import sqlite3
import tempfile
import unittest

from freya.storage.page_reader import (
    PageReply, ReadDenied, ReplicaUnavailable, make_plan, read_pages, workload_identity,
)
from freya.tasks.anchor_store import AnchorStore
from freya.tasks.capacity import Capacity, CapacityError, Resources


LIMIT = Resources(2, 128, 0, 2)
DEMAND = Resources(1, 8, 0, 1)
ZERO = Resources(0, 0, 0, 0)
TASK, ATTEMPT, OPERATION = ("a" * 32, "b" * 32, "c" * 32)
PRIMARY, RESERVE = ("1" * 32, "2" * 32)
PAGE_SIZE = 1024
DATA = b"A" * PAGE_SIZE + b"B" * PAGE_SIZE + b"C" * PAGE_SIZE
ORDER = (0, 1, 1, 2)


def fixture_plan(generation):
    return make_plan(DATA, generation=generation, page_size=PAGE_SIZE,
                     replicas=(PRIMARY, RESERVE), cache_bytes=2 * PAGE_SIZE,
                     timeout_ms=5000)


class PageAccountingTrials(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        self.path = base / "fixture" / "capacity.db"
        self.free = LIMIT
        self.cap = Capacity(self.path, LIMIT, lambda: self.free)
        self.addCleanup(self.cap.close)
        self.tip = None
        self.store = AnchorStore(
            base / "custody", protected_root=self.path.parent,
            read_tip=lambda: self.tip, advance_tip=self.advance, initialize=True)
        self.addCleanup(self.store.close)
        self.plan = fixture_plan(1)
        self.workload = workload_identity(self.plan, ORDER)
        self.allowed = True
        self.calls = []

    def advance(self, old, new):
        if self.tip != old:
            return False
        self.tip = new
        return True

    @staticmethod
    def pin(plan):
        return {"plan": plan.identity(), "workload": workload_identity(plan, ORDER),
                "task": TASK, "attempt": ATTEMPT,
                "operation": OPERATION, "demand": list(DEMAND._values())}

    def rows(self):
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
            return db.execute(
                "SELECT operation_id,task_id,attempt_id,cpu,ram,vram,disk,pid,closed "
                "FROM reservation").fetchall()

    def charge_open(self):
        return self.rows() == [(OPERATION, TASK, ATTEMPT, *DEMAND._values(), None, 0)]

    def live(self):
        return self.allowed and self.charge_open()

    def current(self):
        tip, state = self.store.read()
        if tip != self.original_tip or state != self.pin(self.plan):
            return None
        return state["plan"]

    def admit(self):
        # The trusted fixture owner alone knows the operation has no spawn.
        self.lease = self.cap.reserve(TASK, ATTEMPT, OPERATION, DEMAND)
        self.original_tip = self.store.publish(self.tip, self.pin(self.plan))
        self.assertTrue(self.charge_open())

    def read(self, responder):
        def fetch(request):
            self.calls.append((request.replica, request.index))
            return responder(request)
        return read_pages(self.plan, ORDER, fetch=fetch, expected_workload=self.workload,
                          current=self.current, live=self.live)

    @staticmethod
    def reply(request):
        offset = request.index * PAGE_SIZE
        return PageReply(request, DATA[offset:offset + PAGE_SIZE])

    def assert_fenced_after_restart(self):
        self.assertTrue(self.charge_open())
        self.assertEqual(self.cap.held(), DEMAND)
        self.cap.close()
        with closing(Capacity(self.path, LIMIT, lambda: LIMIT)) as reopened:
            self.assertEqual(reopened.held(), DEMAND)
            # Plenty of residual capacity, but the original lease was lost.
            with self.assertRaises(CapacityError):
                reopened.reserve("d" * 32, "e" * 32, "f" * 32, DEMAND)
            self.assertTrue(self.charge_open())

    def test_failover_and_cache_hit_share_one_charge(self):
        self.admit()
        before = self.path.read_bytes()

        def fetch(request):
            if request.replica == PRIMARY and request.index == 1:
                raise ReplicaUnavailable()
            return self.reply(request)

        report = self.read(fetch)
        self.assertEqual(report.digest, sha256(
            b"A" * PAGE_SIZE + b"B" * (PAGE_SIZE * 2) + b"C" * PAGE_SIZE).hexdigest())
        self.assertEqual(self.calls, [(PRIMARY, 0), (PRIMARY, 1),
                                      (RESERVE, 1), (RESERVE, 2)])
        self.assertEqual((report.attempts, report.failovers, report.cache_hits),
                         (4, 1, 1))
        self.assertEqual(self.tip, self.original_tip)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertTrue(self.charge_open())
        # Only the owner closes this successful, known no-spawn fixture.
        self.lease.abandon()
        self.assertEqual(self.cap.held(), ZERO)
        with self.assertRaises(CapacityError):
            self.cap.reserve(TASK, ATTEMPT, OPERATION, DEMAND)

    def test_insufficient_capacity_prevents_admission_and_plan_publication(self):
        before = self.tip
        self.free = Resources(2, 7, 0, 2)
        with self.assertRaises(CapacityError):
            self.admit()
        self.assertEqual(self.store.read()[0], before)
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.cap.held(), ZERO)

    def test_missing_current_charge_blocks_even_a_retained_plan(self):
        self.admit()
        self.lease.abandon()
        self.assertEqual(self.current(), self.plan.identity())
        with self.assertRaises(ReadDenied):
            self.read(self.reply)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.cap.held(), ZERO)

    def test_all_unavailable_keeps_exact_open_charge_after_restart(self):
        self.admit()

        def offline(_):
            raise ReplicaUnavailable()

        with self.assertRaises(ReadDenied):
            self.read(offline)
        self.assertEqual(self.calls, [(PRIMARY, 0), (RESERVE, 0)])
        self.assert_fenced_after_restart()

    def test_revocation_at_failover_prevents_second_source(self):
        self.admit()

        def veto(_):
            self.allowed = False
            raise ReplicaUnavailable()

        with self.assertRaises(ReadDenied):
            self.read(veto)
        self.assertEqual(self.calls, [(PRIMARY, 0)])
        self.assert_fenced_after_restart()

    def test_plan_replaced_during_last_read_blocks_result(self):
        self.admit()

        def change(request):
            if request.index == 2:
                self.store.publish(self.tip, self.pin(fixture_plan(2)))
            return self.reply(request)

        with self.assertRaises(ReadDenied):
            self.read(change)
        self.assertEqual(self.calls, [(PRIMARY, 0), (PRIMARY, 1), (PRIMARY, 2)])
        self.assertEqual(self.store.read()[1], self.pin(fixture_plan(2)))
        self.assert_fenced_after_restart()

    def test_same_plan_after_witness_change_cannot_resume_old_attempt(self):
        self.admit()
        self.store.publish(self.tip, self.pin(fixture_plan(2)))
        self.store.publish(self.tip, self.pin(self.plan))
        self.assertNotEqual(self.tip, self.original_tip)
        with self.assertRaises(ReadDenied):
            self.read(self.reply)
        self.assertEqual(self.calls, [])
        self.assert_fenced_after_restart()

    def test_loss_of_external_tip_on_read_refuses_without_fallback(self):
        self.admit()

        def lose(request):
            self.tip = None
            return self.reply(request)

        with self.assertRaises(ReadDenied):
            self.read(lose)
        self.assertEqual(self.calls, [(PRIMARY, 0)])
        self.assert_fenced_after_restart()

    def test_late_custody_change_withholds_report_and_keeps_reservation(self):
        self.admit()
        seen = []

        def witness():
            seen.append(self.tip)
            # Two witness reads after fetch, then two around the final scan.
            if len(seen) == 4:
                journal = self.store._file
                journal.seek(0, 2)
                journal.write(b'{"interrupted":')
            return self.tip

        def fetch(request):
            if request.index == 2:
                self.store._read_tip = witness
            return self.reply(request)

        with self.assertRaises(ReadDenied):
            self.read(fetch)
        self.assertEqual(len(seen), 4)
        self.assertEqual(self.calls, [(PRIMARY, 0), (PRIMARY, 1), (PRIMARY, 2)])
        self.assert_fenced_after_restart()
