"""Independent local review inbox. No execution, filesystem export or network.

A task has one immutable slot. Its attempt high-water mark is advanced before
the journal commits a launch. If the journal ever falls behind, stop. The
payload and receipt are atomically committed in this separate database.
"""
import hashlib
import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path


def fingerprint(*fields):
    return hashlib.sha256(json.dumps(fields, separators=(',', ':')).encode()).hexdigest()


def receipt(operation, evidence, body):
    return fingerprint(operation, evidence, hashlib.sha256(body).hexdigest())


class ReviewInbox:
    def __init__(self, path, journal, *, existing=False):
        self.path = Path(path).absolute()
        if (self.path.resolve() != self.path or self.path.is_relative_to(journal.resolve().parent)
                or self.path.is_symlink() or self.path.suffix.lower() not in ('.db', '.sqlite')):
            raise ValueError('Use a dedicated sibling inbox outside the journal root.')
        if not existing:
            self.path.parent.mkdir(exist_ok=True, parents=True)
        if not existing and not self.path.exists():
            with self.path.open('xb'):
                pass
            with self._open() as db:
                db.execute("""
                    CREATE TABLE review_entry(
                        task_id TEXT PRIMARY KEY, origin TEXT NOT NULL,
                        generation INTEGER NOT NULL DEFAULT 0,
                        attempt_id TEXT NOT NULL DEFAULT '', terminal TEXT,
                        operation_id TEXT UNIQUE, evidence TEXT,
                        body BLOB, receipt TEXT
                    )
                """)
        with self._open() as db:
            db.execute('SELECT task_id, origin, generation, attempt_id, terminal, operation_id, '
                       'evidence, body, receipt FROM review_entry LIMIT 0')

    @contextmanager
    def _open(self):
        if (self.path.resolve() != self.path or not self.path.is_file()
                or self.path.stat().st_nlink != 1):
            raise PermissionError('Review storage unavailable.')
        with closing(sqlite3.connect(self.path.as_uri() + '?mode=rw', uri=True)) as db:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA synchronous=FULL')
            db.execute('PRAGMA trusted_schema=OFF')
            with db:
                yield db

    def create(self, task_id, origin):
        with self._open() as db:
            db.execute('INSERT INTO review_entry(task_id,origin) VALUES(?,?)', (task_id, origin))

    def read(self, task_id):
        with self._open() as db:
            return db.execute('SELECT * FROM review_entry WHERE task_id=?', (task_id,)).fetchone()

    def enable_drafts(self):
        with self._open() as db:
            db.execute('CREATE TABLE IF NOT EXISTS draft_witness (task_id TEXT PRIMARY KEY, '
                       'operation_id TEXT UNIQUE NOT NULL, proof TEXT)')

    def mark_request(self, t, operation):
        with self._open() as db:
            db.execute('INSERT INTO draft_witness VALUES(?,?,NULL)', (t, operation))

    def mark_reply(self, t, operation, proof):
        with self._open() as db:
            self._one(db.execute('UPDATE draft_witness SET proof=? WHERE task_id=? '
                                 'AND operation_id=? AND proof IS NULL', (proof, t, operation)))

    def witness(self, t):
        with self._open() as db:
            return db.execute('SELECT operation_id,proof FROM draft_witness WHERE task_id=?',
                              (t,)).fetchone()

    @staticmethod
    def _one(result):
        if result.rowcount != 1:
            raise PermissionError('Review slot unavailable.')

    def advance(self, task_id, origin, previous, generation, attempt):
        with self._open() as db:
            self._one(db.execute(
                'UPDATE review_entry SET generation=?,attempt_id=? WHERE task_id=? AND origin=? '
                'AND generation=? AND attempt_id=? AND terminal IS NULL AND operation_id IS NULL',
                (generation, attempt, task_id, origin, generation - 1, previous)))

    def terminate(self, task_id, origin, attempt, state, validate):
        with self._open() as db:
            self._one(db.execute(
                'UPDATE review_entry SET terminal=? WHERE task_id=? AND origin=? '
                'AND attempt_id=? AND terminal IS NULL AND operation_id IS NULL',
                (state, task_id, origin, attempt)))
            validate()

    def reserve(self, task_id, origin, attempt, operation, evidence):
        with self._open() as db:
            self._one(db.execute(
                'UPDATE review_entry SET operation_id=?, evidence=? WHERE task_id=? AND origin=? '
                "AND attempt_id=? AND terminal='done' AND operation_id IS NULL "
                'AND body IS NULL AND receipt IS NULL',
                (operation, evidence, task_id, origin, attempt)))

    def retain(self, task_id, operation, evidence, body, validate):
        with self._open() as db:
            self._one(db.execute(
                'UPDATE review_entry SET body=?,receipt=? WHERE task_id=? AND operation_id=? '
                'AND evidence=? AND body IS NULL AND receipt IS NULL',
                (body, receipt(operation, evidence, body), task_id, operation, evidence)))
            validate()
