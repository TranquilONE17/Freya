"""Cross-candidate trials on disposable SQLite files and actual R14 AnchorStore.

This is a deliberately small *synthetic* schema roundtrip, not Freya's native
migration or recovery code. The independent CAS witness is process-memory
only and the isolation/compatibility observations cover just fixture scope.
"""
from contextlib import closing, contextmanager
from dataclasses import asdict, replace
from hashlib import sha256
import json
import multiprocessing as mp
from pathlib import Path
import sqlite3
import tempfile
import unittest

from freya.storage.release_review import (
    ActiveHead, ReleaseIdentity, StateSeal, RehearsalPlan, StageObservation,
    RehearsalTrace, ReviewPins, ReviewDenied, inspect_rehearsal,
)
from freya.tasks.anchor_store import AnchorStore, AnchorUnavailable


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def file_digest(path):
    return sha256(path.read_bytes()).hexdigest()


OLD = "CREATE TABLE notes(id INTEGER PRIMARY KEY, value TEXT NOT NULL)"
NEW = "CREATE TABLE notes(id INTEGER PRIMARY KEY, value TEXT NOT NULL, tag TEXT NOT NULL DEFAULT 'fixture')"
GUARD = "CREATE TABLE guard(key TEXT PRIMARY KEY, value TEXT NOT NULL)"
TASK = "CREATE TABLE operation(id INTEGER PRIMARY KEY, outcome TEXT NOT NULL)"


def schema(db):
    # Full table-column projection for this tiny controlled fixture only.
    return digest([(name, db.execute(f"PRAGMA table_info({name})").fetchall())
                   for name in ("notes", "guard", "operation")])


def expected_schema(notes):
    with closing(sqlite3.connect(":memory:")) as db:
        for ddl in (notes, GUARD, TASK):
            db.execute(ddl)
        return schema(db)


def seal(db):
    logical = db.execute("SELECT id,value FROM notes ORDER BY id").fetchall()
    guards = dict(db.execute("SELECT key,value FROM guard"))
    ops = db.execute("SELECT id,outcome FROM operation ORDER BY id").fetchall()
    return StateSeal(digest(logical), digest(guards["audit"]),
                     digest(guards["policy"]), digest(guards["deletions"]),
                     digest(ops), digest(guards["capacity"]))


def read_snapshot(path):
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ReviewDenied("fixture integrity failed")
        return schema(db), seal(db), db.execute(
            "SELECT count(*) FROM operation WHERE outcome != 'known-no-effect'").fetchone()[0]


def partial_upgrade(source, destination, pipe):
    # Actual child-owned disposable SQLite work. It never touches any
    # application path or independent authority and cannot publish evidence.
    try:
        with closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True)) as old:
            with closing(sqlite3.connect(destination)) as new:
                old.backup(new)
                with new:
                    new.execute("ALTER TABLE notes ADD COLUMN tag TEXT NOT NULL DEFAULT 'fixture'")
        pipe.send("fixture-upgrade-committed")
        pipe.recv()
    finally:
        pipe.close()


class Witness:
    def __init__(self):
        self.tip = None

    def read(self):
        return self.tip

    def advance(self, old, new):
        if self.tip != old:
            return False
        self.tip = new
        return True


class RoundtripTrials(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.fixture = self.root/"fixture"
        self.fixture.mkdir()
        self.paths = tuple(self.fixture/name for name in
                           ("baseline.db","upgraded.db","rolled-back.db"))
        with closing(sqlite3.connect(self.paths[0])) as db:
            with db:
                for ddl in (OLD, GUARD, TASK):
                    db.execute(ddl)
                db.executemany("INSERT INTO notes VALUES (?,?)", [(1,"alpha"),(2,"beta")])
                db.executemany("INSERT INTO guard VALUES (?,?)",
                               [(key,"fixture-"+key) for key in
                                ("audit","policy","deletions","capacity")])
                db.execute("INSERT INTO operation VALUES (1,'known-no-effect')")
        state = read_snapshot(self.paths[0])[1]
        old = ReleaseIdentity((1,0,0),(1,0),1,digest("artifact-one"),
                              digest("manifest-one"),expected_schema(OLD))
        new = ReleaseIdentity((1,1,0),(1,1),2,digest("artifact-two"),
                              digest("manifest-two"),expected_schema(NEW))
        self.plan = RehearsalPlan(digest("fixture"),old,new,
            ActiveHead(4, old.identity(),digest("prior-head")), state,
            digest("runner"),digest("fixture-isolation"),digest("fixture-compatibility"))
        self.witness = Witness()
        self.store = self.open(initialize=True)
        self.addCleanup(self.store.close)
        tip,_ = self.store.read()
        # Publish the precise plan before producing upgrade/rollback evidence.
        self.store.publish(tip, {"phase":"planned", "plan":self.plan.identity(),
                                 "active":self.plan.active.identity()})
        # Capture the rollback fixture without opening a second reader on
        # the Windows byte-range lock. Reopen against the retained witness.
        retained = self.store.read()
        self.store.close()
        self.planned = (self.root/"authority"/"authority.jsonl").read_bytes()
        self.store = self.open()
        self.addCleanup(self.store.close)
        self.assertEqual(self.store.read(), retained)
        self.execute_fixture()

    def open(self, **kwargs):
        return AnchorStore(self.root/"authority", protected_root=self.fixture,
                           read_tip=self.witness.read, advance_tip=self.witness.advance,
                           **kwargs)

    def execute_fixture(self):
        self.copy(self.paths[0], self.paths[1])
        with closing(sqlite3.connect(self.paths[1])) as db:
            with db:
                db.execute("ALTER TABLE notes ADD COLUMN tag TEXT NOT NULL DEFAULT 'fixture'")
        self.copy(self.paths[1], self.paths[2])
        with closing(sqlite3.connect(self.paths[2])) as db:
            with db:
                db.execute("ALTER TABLE notes DROP COLUMN tag")

    @staticmethod
    def copy(source, dest):
        with closing(sqlite3.connect(source.as_uri()+"?mode=ro", uri=True)) as old:
            with closing(sqlite3.connect(dest)) as new:
                old.backup(new)

    def observe_trace(self):
        prior = self.plan.active.identity()
        stages = []
        for i,(phase,path) in enumerate(zip(("baseline","upgraded","rolled-back"),
                                           self.paths,strict=True)):
            release = self.plan.candidate if i==1 else self.plan.baseline
            snapshot = file_digest(path)
            schema_pin, state, unresolved = read_snapshot(path)
            if schema_pin != release.schema:
                raise ReviewDenied("fixture schema mismatch")
            # Actually run the fixture's old query at every stage; the new
            # query is applicable only on the upgraded schema.
            with closing(sqlite3.connect(path.as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
                legacy = db.execute("SELECT id,value FROM notes ORDER BY id").fetchall()
                new = db.execute("SELECT id,value,tag FROM notes ORDER BY id").fetchall() if i==1 else []
                if i==1 and any(row[2]!="fixture" for row in new):
                    raise ReviewDenied("fixture compatibility mismatch")
            if file_digest(path)!=snapshot:
                raise ReviewDenied("fixture changed during observation")
            stage = StageObservation(self.plan.identity(),phase,self.plan.active.generation+i,
                prior,release.identity(),snapshot,state,unresolved,"complete",
                digest((phase,"integrity",snapshot,schema_pin)),
                digest((phase,"compat",legacy,new)),
                digest((phase,"fixture-only",self.plan.fixture,snapshot)))
            stages.append(stage)
            prior = stage.identity()
        return RehearsalTrace(tuple(stages))

    def retain(self, trace):
        tip, prior = self.store.read()
        self.assertEqual(prior["phase"], "planned")
        self.assertEqual(prior["plan"], self.plan.identity())
        pins = ReviewPins(self.plan.identity(), trace.identity(), self.plan.active.identity(),
                          self.plan.expected.policy, tip.generation+1)
        return self.store.publish(tip, {"phase":"observed", "pins":asdict(pins)})

    def pins(self):
        tip,state=self.store.read()
        if state.get("phase") != "observed" or state["pins"]["epoch"] != tip.generation:
            raise ReviewDenied("fixture witness unavailable")
        return ReviewPins(**state["pins"])

    def review(self):
        # Fixture runs are serialized, files closed to writers while reading.
        @contextmanager
        def observe(_):
            yield self.observe_trace()
        return inspect_rehearsal(self.plan,retained=self.pins,observe=observe,live=lambda:True)

    def test_real_disposable_roundtrip_and_reopen_retained_pins(self):
        trace = self.observe_trace()
        self.retain(trace)
        self.assertNotEqual(trace.stages[0].snapshot, trace.stages[1].snapshot)
        self.assertEqual([x.state for x in trace.stages],[self.plan.expected]*3)
        self.store.close()
        with self.open() as reopened:
            self.store = reopened
            self.assertEqual(self.review().trace,trace.identity())

    def test_last_witness_cannot_certify_changed_journal(self):
        trace = self.observe_trace()
        prior = self.retain(trace)
        seen = []

        def confirm():
            seen.append(prior)
            if len(seen) == 2:
                journal = self.store._file
                journal.seek(0, 2)
                journal.write(b'{"interrupted":')
            return self.witness.tip

        @contextmanager
        def observe(_):
            yield self.observe_trace()
            self.store._read_tip = confirm

        with self.assertRaises(ReviewDenied):
            inspect_rehearsal(self.plan, retained=self.pins, observe=observe, live=lambda: True)
        self.assertEqual(len(seen), 2)
        self.assertEqual(self.witness.tip, prior)
        with self.assertRaises(AnchorUnavailable):
            self.store.read()

    def test_copied_database_rollback_does_not_rewind_authority(self):
        trace=self.observe_trace()
        tip=self.retain(trace)
        self.store.close()
        (self.root/"authority"/"authority.jsonl").write_bytes(self.planned)
        self.assertEqual(self.witness.tip,tip)
        with self.assertRaises(AnchorUnavailable):
            self.open()

    def test_corruption_after_independent_observation(self):
        self.retain(self.observe_trace())
        with closing(sqlite3.connect(self.paths[2])) as db:
            with db:
                db.execute("UPDATE notes SET value='tampered' WHERE id=1")
        with self.assertRaises(ReviewDenied):
            self.review()

    def test_independent_witness_to_unknown_effect_does_not_qualify(self):
        with closing(sqlite3.connect(self.paths[1])) as db:
            with db:
                db.execute("UPDATE operation SET outcome='unknown' WHERE id=1")
        self.retain(self.observe_trace())
        with self.assertRaises(ReviewDenied):
            self.review()

    def test_deletion_state_regression_with_recomputed_witness(self):
        with closing(sqlite3.connect(self.paths[2])) as db:
            with db:
                db.execute("UPDATE guard SET value='older' WHERE key='deletions'")
        self.retain(self.observe_trace())
        with self.assertRaises(ReviewDenied):
            self.review()

    def test_incompatible_schema_after_observation(self):
        self.retain(self.observe_trace())
        with closing(sqlite3.connect(self.paths[1])) as db:
            with db:
                db.execute("ALTER TABLE notes ADD COLUMN unexpected INTEGER")
        with self.assertRaises(ReviewDenied):
            self.review()

    def test_interrupted_fixture_never_has_complete_trace(self):
        self.paths[2].unlink()
        with self.assertRaises((sqlite3.OperationalError, FileNotFoundError)):
            self.observe_trace()
        with self.assertRaises(ReviewDenied):
            self.review()

    def test_observed_pins_become_stale_after_release_head_changes(self):
        tip=self.retain(self.observe_trace())
        current=self.pins()
        changed=replace(current, active=digest("new-accepted-head"), epoch=tip.generation+1)
        self.store.publish(tip,{"phase":"observed", "pins":asdict(changed)})
        with self.assertRaises(ReviewDenied):
            self.review()

    def test_child_lost_after_commit_before_rollback(self):
        self.paths[1].unlink()
        self.paths[2].unlink()
        ctx = mp.get_context("spawn")
        receiver, sender = ctx.Pipe()
        worker = ctx.Process(target=partial_upgrade,
                             args=(self.paths[0], self.paths[1], sender))
        try:
            worker.start()
            sender.close()
            self.assertTrue(receiver.poll(10))
            self.assertEqual(receiver.recv(), "fixture-upgrade-committed")
            worker.kill()
            worker.join(5)
            self.assertFalse(worker.is_alive())
            self.assertEqual(read_snapshot(self.paths[1])[0], self.plan.candidate.schema)
            self.assertFalse(self.paths[2].exists())
            self.assertEqual(self.store.read()[1]["phase"], "planned")
            with self.assertRaises(ReviewDenied):
                self.review()
        finally:
            receiver.close()
            sender.close()
            if worker.pid is not None:
                if worker.is_alive():
                    worker.kill()
                worker.join(5)
                worker.close()
