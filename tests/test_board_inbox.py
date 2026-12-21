"""Replay and transaction tests with a disposable R13 ReviewInbox.

Only the synthetic host fixture below coordinates the observer and inbox.
The host retains an independent expected receipt in process memory. These
trials use no editor process, real design, native broker or durable grant.
"""
from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path
import sqlite3
import tempfile
import unittest

from freya.engineering.board_review import (
    ProjectPin, Observation, BoardDenied, inspect_board, board_digest,
)
from freya.tasks.receipts import ReviewInbox, receipt


BOARD = (b'(kicad_pcb (version 20260101) (net 1 "GND") '
         b'(footprint "R" (pad "1" (net 1))) (segment (net 1)))')
FILES = {"fixture.kicad_pcb": BOARD}
COUNTS = (1, 1, 1, 1)
TASK, ATTEMPT, OPERATION = ("a" * 32, "b" * 32, "c" * 32)
TOOL = sha256(b"synthetic-inspector").hexdigest()
AUDIT = sha256(b"fixture-inspection-1").hexdigest()


class BoardInboxTrials(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        self.path = base / "review" / "inbox.sqlite"
        self.journal = base / "journal" / "fixture.db"
        self.journal.parent.mkdir()
        self.inbox = ReviewInbox(self.path, self.journal)
        self.project = board_digest(FILES)
        self.pin = ProjectPin(TASK, ATTEMPT, OPERATION, 1, TOOL, self.project)
        self.origin = self.pin.identity()
        self.observation = Observation(self.origin, self.project, self.project,
                                       COUNTS, "succeeded", 0, AUDIT)
        self.expected_observation = self.observation.identity()
        self.retained = self.expected_observation
        self.allowed = True
        self.after = FILES.copy()
        self.calls = 0
        self.uncertain = False
        self.inbox.create(TASK, self.origin)
        self.inbox.advance(TASK, self.origin, "", 1, ATTEMPT)

    @contextmanager
    def observe(self, pin):
        self.calls += 1
        if pin.identity() != self.origin:
            raise PermissionError("Fixture identity changed.")
        record = self.observation
        if self.uncertain:
            record = Observation(self.origin, self.project, self.project,
                                 COUNTS, "unknown", 0, AUDIT)
        yield FILES.copy(), self.after.copy(), record

    def validate(self):
        # ReviewInbox.validate expects an exception to abort its transaction.
        if (self.allowed is not True or self.pin.identity() != self.origin
                or self.retained != self.expected_observation
                or self.observation.identity() != self.expected_observation
                or board_digest(self.after) != self.project):
            raise PermissionError("Fixture review withheld.")

    def prepare(self):
        summary = inspect_board(
            self.pin, current=lambda: self.pin.identity(), live=lambda: self.allowed,
            retained=lambda: self.retained, observe=self.observe)
        self.assertEqual(summary.counts, COUNTS)
        self.evidence = summary.evidence
        self.body = summary.body()
        self.expected_receipt = receipt(OPERATION, self.evidence, self.body)
        self.inbox.terminate(TASK, self.origin, ATTEMPT, "done", self.validate)
        self.inbox.reserve(TASK, self.origin, ATTEMPT, OPERATION, self.evidence)

    def commit(self, validate):
        self.inbox.retain(TASK, OPERATION, self.evidence, self.body, validate)

    def readback(self):
        self.validate()
        reopened = ReviewInbox(self.path, self.journal, existing=True)
        row = reopened.read(TASK)
        if (row is None or row["origin"] != self.origin or row["generation"] != 1
                or row["attempt_id"] != ATTEMPT or row["terminal"] != "done"
                or row["operation_id"] != OPERATION or row["evidence"] != self.evidence
                or type(row["body"]) is not bytes
                or row["receipt"] != self.expected_receipt
                or receipt(OPERATION, self.evidence, row["body"]) != self.expected_receipt):
            raise PermissionError("Receipt unavailable.")
        self.validate()
        return row["body"]

    def test_one_summary_one_immutable_slot(self):
        self.prepare()
        self.commit(self.validate)
        self.assertEqual(self.readback(), self.body)
        self.assertNotIn(BOARD, self.body)
        with self.assertRaises(PermissionError):
            self.commit(self.validate)
        self.assertEqual(self.calls, 1)
        self.assertEqual(self.readback(), self.body)

    def test_lost_reply_after_commit_uses_only_reopened_receipt(self):
        self.prepare()
        def lose_reply():
            self.commit(self.validate)
            raise ConnectionError("Synthetic lost acknowledgement.")
        with self.assertRaises(ConnectionError):
            lose_reply()
        self.assertEqual(self.readback(), self.body)
        self.assertEqual(self.calls, 1)

    def test_revocation_in_commit_callback_rolls_back_payload_and_keeps_fence(self):
        self.prepare()
        def revoke():
            self.allowed = False
            self.validate()
        with self.assertRaises(PermissionError):
            self.commit(revoke)
        self.assertFalse(self.allowed)
        row = ReviewInbox(self.path, self.journal, existing=True).read(TASK)
        self.assertEqual((row["operation_id"], row["evidence"]),
                         (OPERATION, self.evidence))
        self.assertIsNone(row["body"])
        self.assertIsNone(row["receipt"])
        with self.assertRaises(PermissionError):
            self.inbox.reserve(TASK, self.origin, ATTEMPT, "d" * 32, self.evidence)
        self.assertEqual(self.calls, 1)

    def test_changed_board_never_reaches_inbox(self):
        self.after = {"fixture.kicad_pcb": BOARD.replace(b"GND", b"VCC")}
        with self.assertRaises(BoardDenied):
            self.prepare()
        row = self.inbox.read(TASK)
        self.assertIsNone(row["operation_id"])
        self.assertIsNone(row["body"])
        self.assertIsNone(row["receipt"])
        self.assertEqual(self.calls, 1)

    def test_uncertain_outcome_never_reaches_inbox(self):
        self.uncertain = True
        with self.assertRaises(BoardDenied):
            self.prepare()
        row = self.inbox.read(TASK)
        self.assertIsNone(row["operation_id"])
        self.assertIsNone(row["receipt"])

    def test_wrong_independent_observation_pin_withholds_summary(self):
        self.retained = sha256(b"unrelated-observation").hexdigest()
        with self.assertRaises(BoardDenied):
            self.prepare()
        self.assertIsNone(self.inbox.read(TASK)["operation_id"])

    def test_readback_requires_live_grant_and_retained_evidence(self):
        self.prepare()
        self.commit(self.validate)
        self.allowed = False
        with self.assertRaises(PermissionError):
            self.readback()
        self.allowed = True
        self.retained = None
        with self.assertRaises(PermissionError):
            self.readback()
        self.assertEqual(self.calls, 1)

    def test_changed_body_and_recomputed_local_receipt_still_withheld(self):
        self.prepare()
        self.commit(self.validate)
        altered = self.body + b" "
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE review_entry SET body=?,receipt=? WHERE task_id=?",
                       (altered, receipt(OPERATION, self.evidence, altered), TASK))
        with self.assertRaises(PermissionError):
            self.readback()
        self.assertEqual(self.calls, 1)
