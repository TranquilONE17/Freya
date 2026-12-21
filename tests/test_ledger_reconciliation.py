"""Synthetic, sequential stale-copy and transaction-boundary checks."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from freya.memory.deletion_ledger import DeletionLedger, StorageQuarantined
from test_partition_ledger import provision, forget


class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.original = provision(Path(temp.name).resolve(), "local")
        db, self.path, _, self.first = self.original
        self.copy = db.with_name("copy.db")
        self.conn = self.enterContext(closing(sqlite3.connect(self.copy)))
        with closing(sqlite3.connect(db)) as src:
            src.backup(self.conn)
        self.second, = self.conn.execute("SELECT artifact_id FROM memories WHERE id=2").fetchone()
        self.log = self.enterContext(closing(DeletionLedger.open(self.path, self.conn)))

    def assertClosed(self):
        self.assertTrue(self.log.quarantined)
        for conn in (self.conn, self.log.connection):
            with self.assertRaises(sqlite3.ProgrammingError):
                conn.execute("SELECT 1")

    def assertReconciles(self, head):
        with closing(sqlite3.connect(self.copy)) as db, closing(DeletionLedger.open(self.path, db)) as log:
            self.assertEqual(log.head(), head)
            self.assertEqual(db.execute("SELECT id FROM memories").fetchall(), [(2,)] if head == 1 else [])
            self.assertEqual(db.execute("SELECT * FROM memory_history").fetchall(), [])
            self.assertEqual(db.execute("SELECT value FROM storage_meta WHERE key='ledger_seq'").fetchone(),
                             (str(head),))

    def test_stale_copy_cannot_skip_a_prior_deletion(self):
        forget(self.original)
        with self.assertRaises(StorageQuarantined):
            self.log.forget(self.conn, [(self.second, "memory")])
        self.assertClosed()
        self.assertReconciles(1)

    def test_stale_connection_cannot_be_handed_to_new_consumer(self):
        forget(self.original)
        with self.assertRaises(StorageQuarantined):
            self.log.check_source(self.conn)
        self.assertClosed()
        self.assertReconciles(1)

    def test_change_while_collecting_input_refused_before_append(self):
        def pending():
            forget(self.original)
            yield self.second, "memory"
        with self.assertRaises(StorageQuarantined):
            self.log.forget(self.conn, pending())
        self.assertClosed()
        self.assertReconciles(1)

    def test_advance_between_ledger_commit_and_purge_requires_full_replay(self):
        record = self.log._record

        def interleave(*args):
            head = record(*args)
            with closing(sqlite3.connect(self.original[0])) as db, closing(DeletionLedger.open(self.path, db)) as log:
                log.forget(db, [(self.first, "memory")])
            return head

        with patch.object(self.log, "_record", interleave), self.assertRaises(StorageQuarantined):
            self.log.forget(self.conn, [(self.second, "memory")])
        self.assertClosed()
        self.assertReconciles(2)

    def test_restore_checks_hold_both_write_reservations(self):
        self.log.close()
        verify = DeletionLedger._verify
        locked = []
        def probe(log, conn):
            rows = verify(log, conn)
            for path in (self.copy, self.path):
                with closing(sqlite3.connect(path, timeout=0)) as other:
                    try:
                        other.execute("BEGIN IMMEDIATE")
                    except sqlite3.OperationalError as error:
                        if error.sqlite_errorcode != sqlite3.SQLITE_BUSY:
                            raise
                        locked.append(path)
            return rows
        with patch.object(DeletionLedger, "_verify", probe), closing(DeletionLedger.open(self.path, self.conn)) as log:
            self.assertEqual(locked, [self.copy, self.path])
            self.assertFalse(log.connection.in_transaction)
            self.assertFalse(self.conn.in_transaction)

    def test_repeated_and_fresh_deletions_on_one_handle(self):
        for key, head in ((self.first, 1), (self.first, 1), (self.second, 2)):
            self.log.forget(self.conn, [(key, "memory")])
            self.log.check_source(self.conn)
            self.assertEqual(self.log.head(), head)
        self.assertReconciles(2)

    def test_data_version_change_without_head_advance_requires_reopen(self):
        with closing(sqlite3.connect(self.path)) as other, other:
            other.execute("INSERT INTO ledger_meta VALUES ('fixture', 'changed')")
        with self.assertRaises(StorageQuarantined):
            self.log.check_source(self.conn)
        self.assertClosed()

    def test_memory_marker_change_requires_reopen(self):
        with self.conn:
            self.conn.execute("UPDATE storage_meta SET value='1' WHERE key='ledger_seq'")
        with self.assertRaises(StorageQuarantined):
            self.log.forget(self.conn, [(self.first, "memory")])
        self.assertClosed()
        with closing(sqlite3.connect(self.path)) as ledger:
            self.assertEqual(ledger.execute("SELECT COUNT(*) FROM tombstone").fetchone(), (0,))

    def test_wrong_handle_does_not_close_the_approved_handle(self):
        with closing(sqlite3.connect(self.original[0])) as other:
            with self.assertRaises(StorageQuarantined):
                self.log.check_source(other)
            self.assertEqual(other.execute("SELECT 1").fetchone(), (1,))
        self.log.check_source(self.conn)

    def test_protected_open_does_not_rollback_the_callers_transaction(self):
        self.log.close()
        self.conn.execute("UPDATE memories SET content='pending' WHERE id=2")
        with self.assertRaises(StorageQuarantined):
            DeletionLedger.open(self.path, self.conn)
        self.assertTrue(self.conn.in_transaction)
        self.assertEqual(self.conn.execute("SELECT content FROM memories WHERE id=2").fetchone(), ("pending",))
        self.conn.rollback()

    def test_failed_verify_releases_both_reservations(self):
        self.log.close()
        with self.conn:
            self.conn.execute("UPDATE storage_meta SET value='bad' WHERE key='store_id'")
        with self.assertRaises(StorageQuarantined):
            DeletionLedger.open(self.path, self.conn)
        self.assertFalse(self.conn.in_transaction)
        for path in (self.copy, self.path):
            with closing(sqlite3.connect(path, timeout=0)) as other:
                other.execute("BEGIN IMMEDIATE")

    def test_bad_batch_does_not_poison_the_next_open(self):
        for bad in (("broken", "memory"), (self.first, "wrong")):
            with self.assertRaises(sqlite3.IntegrityError):
                self.log.forget(self.conn, [(self.second, "memory"), bad])
            self.assertEqual(self.log.head(), 0)
        self.log.forget(self.conn, [(self.first, "memory")])
        self.assertReconciles(1)

    def test_silent_extra_record_cannot_advance_the_applied_marker(self):
        self.log.connection.execute(
            "CREATE TEMP TRIGGER extra AFTER INSERT ON tombstone WHEN NEW.seq=1 BEGIN "
            "INSERT INTO tombstone (artifact_id,kind,deleted_at) VALUES "
            f"('{self.first}', 'memory', 'fixture'); END"
        )
        with self.assertRaises(sqlite3.IntegrityError):
            self.log.forget(self.conn, [(self.second, "memory")])
        self.assertEqual(self.log.head(), 0)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM memories").fetchone(), (2,))

    def test_write_refusal_before_log_commit_preserves_connection(self):
        self.log.connection.execute(
            "CREATE TEMP TRIGGER refuse BEFORE INSERT ON tombstone BEGIN "
            "SELECT RAISE(ABORT, 'fixture refusal'); END"
        )
        with self.assertRaises(sqlite3.IntegrityError):
            self.log.forget(self.conn, [(self.first, "memory")])
        self.log.check_source(self.conn)
        self.assertEqual(self.log.head(), 0)
        self.assertFalse(self.log.connection.in_transaction)

    def test_memory_failure_after_log_commit_is_replayed(self):
        self.conn.execute(
            "CREATE TEMP TRIGGER refuse BEFORE DELETE ON memories BEGIN SELECT RAISE(IGNORE); END"
        )
        with self.assertRaises(StorageQuarantined):
            self.log.forget(self.conn, [(self.first, "memory")])
        self.assertClosed()
        self.assertReconciles(1)
