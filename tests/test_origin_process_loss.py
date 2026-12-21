"""Real subprocess loss over two disposable SQLite files.

This is a synthetic observer/retention harness, not the native Core schema.
The launcher holds the staged/observed authority head independently.
"""
from contextlib import closing, contextmanager
from dataclasses import replace
import hashlib
import json
import multiprocessing as mp
from pathlib import Path
import sqlite3
import tempfile
import unittest

from freya.memory.origin_recovery import OriginRecoveryRecord,OriginObservation,inspect_origin


OP="6"*32
TICKET="7"*32
SUBJECT="1"*64
SCOPE="2"*64


def digest(value):
    return hashlib.sha256(json.dumps(value,separators=(",",":")).encode()).hexdigest()


def files_pin(paths):
    return digest([(p.stat().st_dev,p.stat().st_ino) for p in paths])


def child_writer(memory,control,cut,pipe):
    # The launcher already retained the intent + dispatch independently.
    # Each phase commits before sending the test cut.
    with closing(sqlite3.connect(memory)) as db, closing(sqlite3.connect(control)) as audit:
        for c in (db,audit):
            c.execute("PRAGMA synchronous=FULL")
        if cut!="prior":
            db.execute("INSERT INTO facts VALUES(?,?)",("synthetic-derived","fixture"))
            db.commit()
        if cut in ("audit","observed"):
            audit.execute("INSERT INTO events VALUES(?,?,?)",(OP,"succeeded",digest([OP,"succeeded"])))
            audit.commit()
        pipe.send(("cut",cut))
        pipe.recv()


class LossTrials(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.paths=tuple(Path(tmp.name)/n for n in ("memory.db","control.db"))
        with closing(sqlite3.connect(self.paths[0])) as db:
            db.execute("CREATE TABLE facts(id TEXT PRIMARY KEY, content TEXT)")
            db.execute("INSERT INTO facts VALUES('synthetic-original','fixture')")
            db.commit()
        with closing(sqlite3.connect(self.paths[1])) as db:
            db.execute("CREATE TABLE events(operation TEXT, kind TEXT, hash TEXT)")
            db.execute("INSERT INTO events VALUES(?,?,?)",(OP,"dispatch",digest([OP,"dispatch"])))
            db.commit()
        prior=[["synthetic-original","fixture"]]
        candidate=[["synthetic-derived","fixture"],*prior]
        self.record=OriginRecoveryRecord(1,"0"*64,SUBJECT,SCOPE,files_pin(self.paths),TICKET,OP,
                                         digest(prior),digest(candidate),digest([OP,"dispatch"]),"staged")
        self.tip=self.record.head()

    @contextmanager
    def read(self,record):
        original_pin=files_pin(self.paths)
        with closing(sqlite3.connect(self.paths[0].as_uri()+"?mode=ro",uri=True)) as db, \
             closing(sqlite3.connect(self.paths[1].as_uri()+"?mode=ro",uri=True)) as audit:
            for c in (db,audit):
                c.execute("PRAGMA query_only=ON")
                c.execute("BEGIN")
                assert c.execute("PRAGMA integrity_check").fetchall()==[("ok",)]
            rows=db.execute("SELECT id,content FROM facts ORDER BY id").fetchall()
            events=audit.execute("SELECT kind,hash FROM events WHERE operation=? ORDER BY rowid",(OP,)).fetchall()
            assert 1<=len(events)<=2 and events[0][0]=="dispatch"
            assert events[0][1]==digest([OP,"dispatch"])
            if len(events)==2:
                assert events[1][1]==digest([OP,events[1][0]])
            yield OriginObservation(SUBJECT,SCOPE,original_pin,OP,digest(rows),events[0][1],
                                    len(events),*(events[1] if len(events)==2 else (None,None)))
            assert files_pin(self.paths)==original_pin

    def cut(self,phase,expected,observed):
        ctx=mp.get_context("spawn")
        parent,child=ctx.Pipe()
        process=ctx.Process(target=child_writer,args=(*map(str,self.paths),phase,child))
        process.start()
        child.close()
        try:
            self.assertTrue(parent.poll(10))
            self.assertEqual(parent.recv(),("cut",phase))
            if phase=="observed":
                # Synthetic independent acknowledgement before process loss.
                # The real R13 writer integration is intentionally not claimed.
                self.record=replace(self.record,generation=2,previous=self.tip[1],
                                    phase="observed",outcome=digest([OP,"succeeded"]))
                self.tip=self.record.head()
        finally:
            if process.is_alive():
                process.kill()
            process.join(timeout=10)
            parent.close()
        self.assertFalse(process.is_alive())
        self.assertNotEqual(process.exitcode,0)
        before=[p.read_bytes() for p in self.paths]
        assessment=inspect_origin(self.record,latest=lambda:self.tip,observe=self.read,live=lambda:True)
        self.assertEqual((assessment.status,assessment.observed_inventory),(expected,observed))
        self.assertIsNone(assessment.direct_inputs)
        self.assertIsNone(assessment.distinct_sources)
        self.assertEqual([p.read_bytes() for p in self.paths],before)

    def test_kill_before_candidate_commit(self):
        self.cut("prior","unresolved","prior")

    def test_kill_after_candidate_commit_before_outcome(self):
        self.cut("candidate","unresolved","candidate")

    def test_kill_after_audit_success_before_independent_ack(self):
        self.cut("audit","unresolved","candidate")

    def test_kill_after_independent_observation_before_publish(self):
        self.cut("observed","observed-unpublished","candidate")


if __name__=="__main__":
    unittest.main()
