"""Actual Linux subprocess and pidfd observer, all fixed synthetic programs."""
from dataclasses import replace
from hashlib import sha256
import os
import signal
import statistics
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import patch

from freya.tasks.linux_handback import LinuxHandback,WorkerBinding,HandbackDenied


LINUX=sys.platform=="linux" and hasattr(os,"pidfd_open") and hasattr(signal,"pidfd_send_signal")
PROGRAM="import sys; sys.stdin.buffer.read(); sys.stdout.buffer.write(b'fixture')"
EXPECTED=sha256(b"fixture").hexdigest()


@unittest.skipUnless(LINUX,"Linux pidfd required; native Windows acceptance separate")
class HandbackTests(unittest.TestCase):
    def setUp(self):
        self.binding=WorkerBinding(*[c*32 for c in "abcde"],1,(1,64,0,1))
        self.process=subprocess.Popen([sys.executable,"-I","-S","-B","-c",PROGRAM],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            env={},close_fds=True)
        self.addCleanup(self.cleanup_worker)

    def cleanup_worker(self):
        if self.process.poll() is None:
            self.process.kill() # only this test's owned child
        self.process.wait(timeout=3)
        self.process.stdin.close()
        self.process.stdout.close()

    def probe(self,**kwargs):
        h=LinuxHandback(self.process,self.binding,**kwargs)
        self.addCleanup(h.close)
        return h

    def normal(self,h):
        self.process.stdin.close()
        receipt=h.collect()
        self.assertEqual(receipt.returncode,0)
        return receipt,self.process.stdout.read()

    def test_real_blocked_pipe_priority_pulse_wakes_collector(self):
        h=self.probe(stop_budget=1)
        answers=[]
        started=threading.Event()
        def collect():
            started.set()
            try:
                answers.append(h.collect())
            except Exception as exc:
                answers.append(exc)
        collector=threading.Thread(target=collect)
        collector.start()
        try:
            self.assertTrue(started.wait(1))
            self.assertIsNone(self.process.poll())
            h.priority(1,True)
            h.priority(2,False)
            collector.join(3)
            self.assertFalse(collector.is_alive())
            receipt,=answers
            self.assertEqual(receipt.returncode,-signal.SIGKILL)
            self.assertEqual(receipt.binding,self.binding.digest())
            self.assertEqual(receipt.pulse_sequence,1)
            self.assertIsNotNone(receipt.observed_stop_ns)
            self.assertLessEqual(receipt.observed_stop_ns,1_000_000_000)
            print(f"synthetic pidfd wake latency_ms={receipt.observed_stop_ns/1e6:.3f}")
            with self.assertRaises(HandbackDenied):
                h.review_result(receipt,b"fixture",EXPECTED,live=lambda:True,verify=lambda *_:True)
        finally:
            if collector.is_alive():
                self.process.kill()
                collector.join(3)

    def test_one_veto_signal_and_no_resume_or_repeat(self):
        h=self.probe()
        real=signal.pidfd_send_signal
        with patch("freya.tasks.linux_handback.signal.pidfd_send_signal",wraps=real) as send:
            h.priority(1,True)
            h.priority(2,False)
            h.priority(3,True)
            self.assertEqual(send.call_count,1)
            self.assertEqual(send.call_args.args[1],signal.SIGKILL)
        x=h.collect()
        self.assertEqual(x.pulse_sequence,1)
        with self.assertRaises(HandbackDenied):
            h.priority(3,False)
        with self.assertRaises(HandbackDenied):
            h.collect()

    def test_nonliteral_false_is_veto(self):
        h=self.probe()
        h.priority(1,0)
        h.priority(2,False)
        self.assertEqual(h.collect().returncode,-signal.SIGKILL)

    def test_normal_exit_exact_review_once(self):
        h=self.probe()
        h.priority(1,False)
        r,out=self.normal(h)
        self.assertEqual(r.pulse_sequence,None)
        self.assertEqual(h.review_result(r,out,EXPECTED,live=lambda:True,verify=lambda *_:True),EXPECTED)
        with self.assertRaises(HandbackDenied):
            h.review_result(r,out,EXPECTED,live=lambda:True,verify=lambda *_:True)

    def test_equal_reconstructed_receipt_not_local_evidence(self):
        h=self.probe()
        r,out=self.normal(h)
        with self.assertRaises(HandbackDenied):
            h.review_result(replace(r),out,EXPECTED,live=lambda:True,verify=lambda *_:True)

    def test_late_priority_after_normal_exit_refuses_result(self):
        h=self.probe()
        r,out=self.normal(h)
        h.priority(1,True)
        h.priority(2,False)
        with self.assertRaises(HandbackDenied):
            h.review_result(r,out,EXPECTED,live=lambda:True,verify=lambda *_:True)

    def test_priority_during_verifier_refuses_result(self):
        h=self.probe()
        r,out=self.normal(h)
        def verify(*_):
            h.priority(1,True)
            h.priority(2,False)
            return True
        with self.assertRaises(HandbackDenied):
            h.review_result(r,out,EXPECTED,live=lambda:True,verify=verify)

    def test_revoked_grant_refuses_result(self):
        h=self.probe()
        r,out=self.normal(h)
        with self.assertRaises(HandbackDenied):
            h.review_result(r,out,EXPECTED,live=lambda:False,verify=lambda *_:True)

    def test_digest_mismatch_refuses_result(self):
        h=self.probe()
        r,out=self.normal(h)
        with self.assertRaises(HandbackDenied):
            h.review_result(r,b"different",EXPECTED,live=lambda:True,verify=lambda *_:True)

    def test_receipt_mutation_refuses_result(self):
        h=self.probe()
        r,out=self.normal(h)
        object.__setattr__(r,"proof","f"*64)
        with self.assertRaises(HandbackDenied):
            h.review_result(r,out,EXPECTED,live=lambda:True,verify=lambda *_:True)

    def test_observer_loss_is_not_exit_proof(self):
        h=self.probe()
        # Deliberate fault in this exact owned observer, never an external PID.
        h._observer.kill()
        h._observer.wait(timeout=2)
        self.assertIsNone(self.process.poll())
        h.priority(1,True)
        self.process.wait(timeout=2)
        with self.assertRaises(HandbackDenied):
            h.collect()

    def test_pending_exit_timeout_does_not_kill_or_retry(self):
        h=self.probe()
        with self.assertRaises(HandbackDenied):
            h.collect(timeout=.05)
        self.assertIsNone(self.process.poll())
        h.priority(1,True)
        with self.assertRaises(HandbackDenied):
            h.collect()

    def test_stop_budget_miss_uncertain_even_after_exit(self):
        h=self.probe(stop_budget=.001)
        h.priority(1,True)
        self.process.wait(timeout=2)
        time.sleep(.015)
        with self.assertRaises(HandbackDenied):
            h.collect()

    def test_close_observer_does_not_kill_worker(self):
        h=self.probe()
        h.close()
        self.assertIsNone(self.process.poll())
        with self.assertRaises(HandbackDenied):
            h.priority(1,True)

    def test_already_reaped_worker_not_adopted(self):
        self.process.stdin.close()
        self.process.wait(timeout=2)
        with self.assertRaises(HandbackDenied):
            self.probe()

    def test_signal_failure_does_not_fallback_to_pid_kill(self):
        h=self.probe()
        with patch("freya.tasks.linux_handback.signal.pidfd_send_signal",side_effect=OSError("fixture")):
            with self.assertRaises(HandbackDenied):
                h.priority(1,True)
        self.assertIsNone(self.process.poll())
        with self.assertRaises(HandbackDenied):
            h.collect()

    def test_forged_observer_wire_refused(self):
        h=self.probe()
        h.priority(1,True)
        # Private test injection, not a production input channel.
        h._buffer=b'{"event":"exit","nonce":"forged"}\n'
        with self.assertRaises(HandbackDenied):
            h.collect()

    def test_repeated_real_handback_observer_and_owner_latency(self):
        observed=[]
        collected=[]
        # Fixed, serial, synthetic blocked-pipe children only.
        for i in range(6):
            base=100+i*5
            binding=WorkerBinding(*(f"{base+j:032x}" for j in range(5)),i+1,self.binding.resources)
            p=subprocess.Popen([sys.executable,"-I","-S","-B","-c",PROGRAM],
                stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                env={},close_fds=True)
            try:
                with LinuxHandback(p,binding,stop_budget=1) as h:
                    start=time.monotonic_ns()
                    h.priority(1,True)
                    r=h.collect()
                    collected.append((time.monotonic_ns()-start)/1e6)
                    observed.append(r.observed_stop_ns/1e6)
                    self.assertEqual(r.returncode,-signal.SIGKILL)
                    self.assertEqual(r.binding,binding.digest())
            finally:
                if p.poll() is None:
                    p.kill()
                p.wait(timeout=2)
                p.stdin.close()
        self.assertEqual(len(observed),6)
        self.assertTrue(all(0<=x<=1000 for x in observed))
        print("six synthetic wake trials observer_ms min/median/max={:.3f}/{:.3f}/{:.3f}; "
              "owner_collection_ms min/median/max={:.3f}/{:.3f}/{:.3f}".format(
              min(observed),statistics.median(observed),max(observed),
              min(collected),statistics.median(collected),max(collected)))

    def test_wrong_binding_and_resource_shape_refused(self):
        for b in (replace(self.binding,task="bad"),replace(self.binding,resources=(1,0,0,True)),
                  replace(self.binding,resources=(0,0,0,0)),replace(self.binding,generation=True)):
            with self.subTest(binding=repr(b)):
                with self.assertRaises(HandbackDenied):
                    LinuxHandback(self.process,b)
        self.assertIsNone(self.process.poll())


if __name__=="__main__":
    unittest.main()
