"""R13 protected-open replay with two synthetic local stores and R22 review.

The fixture directly pins a mapping of two independently generated local
row IDs to one share. It sends no data and exercises no network protocol.
"""
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import sqlite3
import tempfile
import unittest

from freya.memory.deletion_ledger import DeletionLedger, initialize_protection
from freya.memory.partition_review import Share, Side, ReviewDenied, assess


VALUE = "synthetic-partition-fixture"
SCHEMA = """
CREATE TABLE memories(id INTEGER PRIMARY KEY, content TEXT);
CREATE TABLE memory_history(history_id INTEGER PRIMARY KEY, memory_id INTEGER, content TEXT);
CREATE TABLE conversation(id INTEGER PRIMARY KEY, summary TEXT, summarized_turns INTEGER);
CREATE TABLE conversation_turn(id INTEGER PRIMARY KEY, conversation_id INTEGER, content TEXT);
CREATE VIRTUAL TABLE conversation_search USING fts5(content);
"""


def provision(root, name):
    folder = root / name
    folder.mkdir()
    db = folder / "fixture.db"
    ledger = root / (name + "-ledger.db")
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.executescript(SCHEMA)
        conn.execute("INSERT INTO memories VALUES (1, ?)", (VALUE,))
        conn.execute("INSERT INTO memories VALUES (2, 'keep')")
        conn.execute("INSERT INTO memory_history VALUES (1, 1, 'synthetic-old')")
    owner = initialize_protection(db, ledger, root / (name + "-initial.db"))
    with closing(sqlite3.connect(db)) as conn, closing(DeletionLedger.open(ledger, conn)):
        artifact, = conn.execute("SELECT artifact_id FROM memories WHERE id=1").fetchone()
    return db, ledger, owner, artifact


def forget(store):
    db, ledger, _, artifact = store
    with closing(sqlite3.connect(db)) as conn, closing(DeletionLedger.open(ledger, conn)) as log:
        log.forget(conn, [(artifact, "memory")])
        row, = log.connection.execute("SELECT seq,artifact_id,kind FROM tombstone").fetchall()
        if row != (log.head(), artifact, "memory"):
            raise AssertionError("Expected exactly the pinned local memory tombstone")
        return row[0]


class PartitionLedgerTrials(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.a = provision(root, "sender")
        self.b = provision(root, "recipient")
        self.share = Share("a" * 32, self.a[2], self.b[2], self.a[3], 1)
        self.key = self.share.identity()
        self.sender = Side(self.a[2], self.key, 1, "consent", 0)
        self.receiver = Side(self.b[2], self.key, 1, "consent", 0)

    def status(self, observed=None):
        return assess(self.share, source=lambda: observed or self.sender,
                      recipient=lambda: self.receiver,
                      latest=lambda: (self.sender.head(), self.receiver.head()),
                      live=lambda: True)

    def test_older_protected_copy_replays_tombstone_and_blocks_stale_consent(self):
        self.assertEqual(self.status(), "mutual-consent-observed")
        db, ledger, owner, _ = self.a
        snapshot = db.with_name("restored.db")
        with closing(sqlite3.connect(db)) as src, closing(sqlite3.connect(snapshot)) as target:
            src.backup(target)
        stale = self.sender
        seq = forget(self.a)
        self.sender = Side(owner, self.key, 2, "delete", seq)
        with closing(sqlite3.connect(snapshot)) as conn, closing(DeletionLedger.open(ledger, conn)) as log:
            self.assertEqual(log.head(), seq)
            self.assertEqual(conn.execute("SELECT id,content FROM memories").fetchall(), [(2, "keep")])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM memory_history").fetchone(), (0,))
        self.assertEqual(self.status(), "deletion-pending")
        with self.assertRaises(ReviewDenied):
            self.status(stale)

    def test_separate_local_deletions_required_before_both_observed(self):
        self.assertNotEqual(self.a[3], self.b[3])
        self.sender = Side(self.a[2], self.key, 2, "delete", forget(self.a))
        self.assertEqual(self.status(), "deletion-pending")
        with closing(sqlite3.connect(self.b[0])) as conn, closing(DeletionLedger.open(self.b[1], conn)) as log:
            self.assertEqual(log.head(), 0)
            self.assertEqual(conn.execute("SELECT content FROM memories WHERE id=1").fetchone(), (VALUE,))
        self.receiver = Side(self.b[2], self.key, 2, "delete", forget(self.b))
        self.assertEqual(self.status(), "deletion-observed")
        for _, path, _, _ in (self.a, self.b):
            raw = path.read_bytes()
            for content in (VALUE.encode(), b"synthetic-old"):
                self.assertNotIn(content, raw)
                self.assertNotIn(sha256(content).hexdigest().encode(), raw)
                self.assertNotIn(sha256(content).digest(), raw)

    def test_recipient_deletion_alone_also_blocks_review(self):
        self.receiver = Side(self.b[2], self.key, 2, "delete", forget(self.b))
        self.assertEqual(self.status(), "deletion-pending")
