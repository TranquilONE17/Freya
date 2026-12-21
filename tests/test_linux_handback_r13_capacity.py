"""Real pidfd exit plus the original R13 Capacity over disposable SQLite.

This is the actual base Capacity class, NOT native RecoveryCapacity, full
broker, real telemetry, real machine or durable external custody. The
launcher retains synthetic dispatch, resolution and accounting heads.
"""
from contextlib import closing,contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from freya.tasks.capacity import Capacity,CapacityError,Resources
from freya.tasks.linux_handback import LinuxHandback,WorkerBinding
from freya.tasks.handback_accounting import ChargeObservation,inspect_charge


LIMIT=Resources(2,256,0,2)
NEED=Resources(1,64,0,1)
ZERO=Resources(0,0,0,0)
LINUX=sys.platform=="linux" and hasattr(os,"pidfd_open") and hasattr(signal,"pidfd_send_signal")


def digest(value):
    return sha256(json.dumps(value,separators=(",",":")).encode()).hexdigest()


@unittest.skipUnless(LINUX,"Linux pidfd laboratory only")
class NativeBaseCapacityTrials(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"fixture-charge.db"
        self.cap=Capacity(self.path,LIMIT,lambda:LIMIT)
        self.addCleanup(self.cap.close)
        self.binding=WorkerBinding(*[c*32 for c in "abcde"],1,NEED._values())
        b=self.binding
        self.lease=self.cap.reserve(b.task,b.attempt,b.dispatch,NEED)
        self.proc=subprocess.Popen([sys.executable,"-I","-S","-B","-c",
                                     "import sys;sys.stdin.buffer.read()"],
            stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            env={},close_fds=True)
        self.addCleanup(self.cleanup_worker)
        self.lease.attach(self.proc)
        self.probe=LinuxHandback(self.proc,b)
        self.addCleanup(self.probe.close)
        self.receipt=None
        self.exit_pin=None
        self.resolution=None
        self.head=None
        self.outcome="unknown-outcome"
        self.generation=1

    def cleanup_worker(self):
        if self.proc.poll() is None:
            self.proc.kill()
        self.proc.wait(timeout=2)
        self.proc.stdin.close()

    def interrupt(self):
        self.assertEqual(self.cap.held(),NEED)
        self.probe.priority(1,True)
        self.probe.priority(2,False)
        self.receipt=self.probe.collect()
        self.exit_pin=self.receipt.digest()
        self.assertEqual(self.receipt.returncode,-signal.SIGKILL)
        self.assertEqual(self.cap.held(),NEED)
        self.assertFalse(self.lease.exited())
        print(f"R13 base Capacity synthetic handback latency_ms={self.receipt.observed_stop_ns/1e6:.3f}")

    @contextmanager
    def observe(self,b):
        with closing(sqlite3.connect(self.path.as_uri()+"?mode=ro",uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(),[("ok",)])
            rows=db.execute("SELECT * FROM reservation").fetchall()
            self.assertEqual(len(rows),1)
            row,=rows
            self.assertEqual(row[:3],(b.dispatch,b.task,b.attempt))
            self.assertEqual(row[3:7],b.resources)
            self.assertEqual(row[7],self.proc.pid)
            # Directly sampled native reservation; synthetic audit/receipt
            # pins are separately retained by the trusted test launcher.
            yield ChargeObservation(self.generation,b.digest(),digest(row),row[3:7],1,
                                    self.outcome,bool(row[8]),self.exit_pin,self.resolution)
            self.assertEqual(db.execute("SELECT * FROM reservation").fetchall(),rows)

    def retain(self):
        # Synthetic launcher acknowledgement. Native external custody is not
        # proven here, and no restored charge row may create a real authority.
        with self.observe(self.binding) as observation:
            self.head=observation.head()

    def assess(self):
        before=self.path.read_bytes()
        answer=inspect_charge(self.binding,self.receipt,observe=self.observe,latest=lambda:self.head,
            retained_exit=lambda:self.exit_pin,retained_resolution=lambda:self.resolution,live=lambda:True)
        self.assertEqual(self.path.read_bytes(),before)
        return answer

    def test_exit_observer_does_not_release_native_charge(self):
        self.interrupt()
        self.retain()
        self.assertEqual(self.assess().status,"exit-observed-charge-held")
        self.assertEqual(self.cap.held(),NEED)
        self.cap.close()
        # The original base class retains unresolved charge after reopen.
        with closing(Capacity(self.path,LIMIT,lambda:LIMIT)) as reopened:
            self.assertEqual(reopened.held(),NEED)
            with self.assertRaises(CapacityError):
                reopened.reserve("f"*32,"0"*32,"1"*32,NEED)

    def test_explicit_owner_release_after_synthetic_resolution_only(self):
        self.interrupt()
        self.retain()
        self.assertEqual(self.assess().status,"exit-observed-charge-held")
        # The fixed synthetic child has no effects. The test launcher
        # separately acknowledges its known failure; this is not production.
        self.outcome="failed-known"
        self.resolution=digest(["synthetic-no-effect",self.exit_pin,self.binding.digest()])
        self.lease.release() # existing native owner operation, not classifier
        self.assertTrue(self.lease.exited())
        self.assertEqual(self.cap.held(),ZERO)
        self.generation+=1
        self.retain()
        self.assertEqual(self.assess().status,"verified-closure-observed")
        with self.assertRaises(CapacityError):
            self.cap.reserve(self.binding.task,self.binding.attempt,self.binding.dispatch,NEED)


if __name__=="__main__":
    unittest.main()
