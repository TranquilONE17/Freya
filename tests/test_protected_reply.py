"""Offline reply acceptance with synthetic records, a real ledger and one writer."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest

from freya.memory.deletion_ledger import (
    DeletionLedger, StorageQuarantined, checked_read, verify_reply_position,
)
from freya.tasks.writer import RootWriter, WriterBusy
from test_partition_ledger import provision


class ProtectedReplyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.session = root / "session"
        self.writer = self.enterContext(closing(RootWriter(self.session)))
        self.writer.claim(self.session)
        self.path, self.ledger, _, self.item = provision(root, "case")
        self.db = self.enterContext(closing(sqlite3.connect(self.path)))
        self.log = self.enterContext(closing(DeletionLedger.open(self.ledger, self.db)))
        self.original = self.log.store_id, self.log.check_source(self.db)
        self.store = SimpleNamespace(connection=self.db, ledger=self.log)

    def delete(self):
        self.log.forget(self.db, [(self.item, "memory")])

    def test_stable_read_and_repeat_delivery(self):
        @checked_read
        def count(store):
            return store.connection.execute("SELECT count(*) FROM memories").fetchone()
        self.assertEqual(count(self.store), (2,))
        for _ in range(2):
            verify_reply_position(self.ledger, self.original)

    def test_same_connection_delete_during_read_discards_materialized_result(self):
        @checked_read
        def read(store):
            rows = store.connection.execute("SELECT * FROM memories").fetchall()
            self.delete()
            return rows
        with self.assertRaises(StorageQuarantined):
            read(self.store)
        self.assertEqual(self.log.check_source(self.db), 1)

    def test_delete_after_display_before_completion(self):
        verify_reply_position(self.ledger, self.original)
        self.delete()
        with self.assertRaises(StorageQuarantined):
            verify_reply_position(self.ledger, self.original)
        verify_reply_position(self.ledger, (self.log.store_id, 1))

    def test_locked_ledger_refuses_completion(self):
        with closing(sqlite3.connect(self.ledger)) as lock:
            lock.execute("BEGIN EXCLUSIVE")
            with self.assertRaises(StorageQuarantined):
                verify_reply_position(self.ledger, self.original)
            lock.rollback()
        verify_reply_position(self.ledger, self.original)

    def test_missing_ledger_is_not_recreated(self):
        path = self.ledger.with_name("absent.db")
        with self.assertRaises(StorageQuarantined):
            verify_reply_position(path, self.original)
        self.assertFalse(path.exists())

    def test_untrusted_positions_fail_closed(self):
        for position in (None, ("other", 0), (self.log.store_id, False),
                         ("", 0), (self.log.store_id, 1), (self.log.store_id, -1)):
            with self.assertRaises(StorageQuarantined):
                verify_reply_position(self.ledger, position)

    def test_interrupted_purge_discards_answer_and_replays_on_reopen(self):
        self.db.execute("CREATE TEMP TRIGGER hold BEFORE DELETE ON memories "
                        "BEGIN SELECT RAISE(ABORT, 'fixture'); END")
        with self.assertRaises(StorageQuarantined):
            self.delete()
        with self.assertRaises(StorageQuarantined):
            verify_reply_position(self.ledger, self.original)
        with self.assertRaises(sqlite3.ProgrammingError):
            self.log.check_read(self.db)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM memories").fetchone(), (2,))
            with closing(DeletionLedger.open(self.ledger, db)) as log:
                self.assertEqual(db.execute("SELECT id FROM memories").fetchall(), [(2,)])
                verify_reply_position(self.ledger, (log.store_id, log.check_source(db)))

    def test_only_one_writer_then_reopen_under_original_identity(self):
        key = self.writer.lock_identity()
        with self.assertRaises(WriterBusy):
            RootWriter(self.session)
        with self.assertRaises(WriterBusy):
            self.writer.claim(self.session)
        self.writer.close()
        with closing(RootWriter(self.session, expected_lock=key)) as successor:
            successor.claim(self.session)
            self.assertEqual(successor.lock_identity(), key)
            verify_reply_position(self.ledger, self.original)

    def test_wrong_writer_identity_denied_without_leaking_lock(self):
        dev, ino = self.writer.lock_identity()
        self.writer.close()
        with self.assertRaises(WriterBusy):
            RootWriter(self.session, expected_lock=(dev, ino + 1))
        with closing(RootWriter(self.session)) as successor:
            self.assertEqual(successor.lock_identity(), (dev, ino))
