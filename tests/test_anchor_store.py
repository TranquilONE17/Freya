"""Synthetic process-death trials. No Core, user profiles or live devices."""
import multiprocessing as mp
import os
from pathlib import Path
import tempfile
import unittest

from freya.tasks.anchor_store import AnchorStore, AnchorUnavailable, Tip, _encode


class Witness:
    def __init__(self):
        self.tip = None
        self.refuse = False

    def read(self):
        return self.tip

    def advance(self, expected, proposed):
        if self.refuse or self.tip != expected:
            return False
        self.tip = proposed
        return True


def writer_child(path, pipe, phase):
    """RPC witness stays in the test launcher, outside the killed process."""
    def read():
        pipe.send(("read",))
        return pipe.recv()

    def advance(expected, proposed):
        pipe.send(("advance", expected, proposed))
        answer = pipe.recv()
        if phase == "after-witness":
            pipe.send(("cut",))
            pipe.recv()
        return answer

    with AnchorStore(path, protected_root=Path(path).parent/"case", read_tip=read, advance_tip=advance) as store:
        tip, _ = store.read()
        if phase == "before-append":
            pipe.send(("cut",))
            pipe.recv()
        if phase in ("torn", "after-flush"):
            # Fault injection on actual journal write/flush in child only.
            if phase == "torn":
                store._file.seek(0, os.SEEK_END)
                store._file.write(b'{"incomplete":')
                os.fsync(store._file.fileno())
                pipe.send(("cut",))
                pipe.recv()
            real_fsync = os.fsync
            def stop_after_flush(fd):
                real_fsync(fd)
                pipe.send(("cut",))
                pipe.recv()
            os.fsync = stop_after_flush
        store.publish(tip, {"epoch": 1, "pin": {"rev": 0, "pending": True}})
        pipe.send(("cut",))
        pipe.recv()


class AnchorTrials(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "authority"
        self.w = Witness()
        self.store = self.open(initialize=True)
        self.addCleanup(self.store.close)

    def open(self, **kwargs):
        return AnchorStore(self.path, protected_root=self.path.parent/"case", read_tip=self.w.read, advance_tip=self.w.advance, **kwargs)

    def publish(self, state=None):
        t, _ = self.store.read()
        return self.store.publish(t, state or {"epoch": 1, "pin": {"rev": 0}})

    def denied(self):
        self.store.close()
        with self.assertRaises((AnchorUnavailable, OSError)):
            self.open()

    def snapshot(self):
        # Windows enforces the first-byte lock even on another local reader.
        # Copy only after the writer closes, then verify the independent tip.
        retained = self.store.read()
        self.store.close()
        data = (self.path/"authority.jsonl").read_bytes()
        self.store = self.open()
        self.addCleanup(self.store.close)
        self.assertEqual(self.store.read(), retained)
        return data

    def test_reject_lossy_key_before_commit(self):
        before = self.store.read()
        with self.assertRaises(AnchorUnavailable):
            self.publish({"jobs": [{7: "pending"}]})
        self.assertEqual(self.store.read(), before)
        self.assertEqual(self.publish({"jobs": [{"7": "pending"}]}).generation, 1)

    def test_genesis_and_restart(self):
        before, state = self.store.read()
        self.assertEqual(state, {"epoch": 0, "pin": None})
        tip = self.publish()
        self.assertEqual(tip.generation, before.generation+1)
        self.store.close()
        with self.open() as new:
            self.assertEqual(new.read(), (tip, {"epoch": 1, "pin": {"rev": 0}}))

    def test_restore_domain_overlap_denied(self):
        self.store.close()
        with self.assertRaises(AnchorUnavailable):
            AnchorStore(self.path, protected_root=self.path.parent,
                        read_tip=self.w.read, advance_tip=self.w.advance)

    def test_original_witness_is_mandatory(self):
        self.store.close()
        self.w.tip = None
        with self.assertRaises(AnchorUnavailable):
            self.open()
        with self.assertRaises(FileExistsError):
            self.open(initialize=True)

    def test_rollback_in_place(self):
        original = self.snapshot()
        self.publish()
        self.store.close()
        (self.path/"authority.jsonl").write_bytes(original)
        self.denied()

    def test_same_generation_fork(self):
        genesis = self.snapshot()
        first, _ = self.store.read()
        self.publish()
        fork = _encode({"store":first.store,"generation":1,"previous":first.digest,
                        "state":{"epoch":1,"pin":{"rev":99}}})
        self.store.close()
        (self.path/"authority.jsonl").write_bytes(genesis+fork)
        self.denied()

    def test_untrusted_valid_suffix(self):
        t = self.publish()
        suffix = _encode({"store":t.store,"generation":t.generation+1,
                          "previous":t.digest,"state":{"epoch":2,"pin":None}})
        self.store.close()
        with (self.path/"authority.jsonl").open("ab") as f:
            f.write(suffix)
        self.denied()

    def test_torn_suffix(self):
        self.store.close()
        with (self.path/"authority.jsonl").open("ab") as f:
            f.write(b'{"bad":')
        self.denied()

    def test_refused_witness_leaves_poison(self):
        self.w.refuse = True
        with self.assertRaises(AnchorUnavailable):
            self.publish()
        with self.assertRaises(AnchorUnavailable):
            self.store.read()
        self.denied()

    def test_witness_change_invalidates_live_reader(self):
        self.w.tip = Tip(self.w.tip.store, 9, "a"*64)
        with self.assertRaises(AnchorUnavailable):
            self.store.read()

    def _torn_suffix_during_witness(self, on_call):
        # The journal changes while a witness response is outstanding.
        # Use the fixture descriptor so this also works with Windows locks.
        calls = 0
        def observe():
            nonlocal calls
            calls += 1
            if calls == on_call:
                journal = self.store._file
                journal.seek(0, os.SEEK_END)
                journal.write(b'{"cut":')
                os.fsync(journal.fileno())
            return self.w.read()
        self.store._read_tip = observe

    def test_read_cannot_return_a_snapshot_changed_during_confirmation(self):
        self._torn_suffix_during_witness(2)
        with self.assertRaises(AnchorUnavailable):
            self.store.read()
        self.store._read_tip = self.w.read
        with self.assertRaises(AnchorUnavailable):
            self.store.read()

    def test_publish_never_extends_an_interrupted_tail(self):
        prior = self.w.tip
        size = os.fstat(self.store._file.fileno()).st_size
        self._torn_suffix_during_witness(3)
        with self.assertRaises(AnchorUnavailable):
            self.store.publish(prior, {"epoch": 1})
        self.assertEqual(self.w.tip, prior)
        self.assertEqual(os.fstat(self.store._file.fileno()).st_size, size + len(b'{"cut":'))
        self.denied()

    def test_changed_flush_cannot_advance_independent_tip(self):
        prior = self.w.tip
        self._torn_suffix_during_witness(4)
        with self.assertRaises(AnchorUnavailable):
            self.store.publish(prior, {"epoch": 1})
        self.assertEqual(self.w.tip, prior)
        self.denied()

    def test_non_tip_witness_result_disables_reader(self):
        from unittest.mock import ANY
        self.store._read_tip = lambda: ANY
        with self.assertRaises(AnchorUnavailable):
            self.store.read()
        self.store._read_tip = self.w.read
        with self.assertRaises(AnchorUnavailable):
            self.store.read()

    def test_stale_expected_cannot_publish(self):
        prior, _ = self.store.read()
        current = self.publish()
        with self.assertRaises(AnchorUnavailable):
            self.store.publish(prior, {"epoch":99})
        self.assertEqual(self.store.read()[0], current)

    def test_second_writer_denied(self):
        with self.assertRaises((OSError, AnchorUnavailable)):
            self.open()

    def test_inode_swap_denied(self):
        original = self.snapshot()
        p = self.path/"authority.jsonl"
        other = self.path/"old"
        try:
            p.rename(other)
        except PermissionError as exc:
            if os.name != "nt" or exc.winerror != 32:
                raise
            # Windows denied the actual swap. Also exercise the store's own
            # identity check by directing its lookup to an identical copy.
            self.assertTrue(p.is_file())
            self.assertFalse(other.exists())
            self.store.read()
            other.write_bytes(original)
            self.assertFalse(p.samefile(other))
            self.store._path = other
        else:
            p.write_bytes(original)
        with self.assertRaises(AnchorUnavailable):
            self.store.read()

    @unittest.skipIf(os.name == "nt", "symlink privilege varies")
    def test_symlink_denied(self):
        self.store.close()
        p = self.path/"authority.jsonl"
        p.rename(self.path/"old")
        p.symlink_to(self.path/"old")
        self.denied()

    def test_hardlink_denied(self):
        self.store.close()
        try:
            os.link(self.path/"authority.jsonl", self.path/"second")
        except PermissionError as exc:
            if os.name != "nt" or exc.winerror != 5:
                raise
            self.skipTest("Windows denied creation of the hard-link fixture")
        self.denied()

    def test_unserializable_input_no_write(self):
        prior, _ = self.store.read()
        with self.assertRaises(AnchorUnavailable):
            self.store.publish(prior, {"invalid":float("nan")})
        self.assertEqual(self.store.read()[0], prior)

    def _death(self, phase, recover, generation):
        self.store.close()
        ctx = mp.get_context("spawn")
        parent, child = ctx.Pipe()
        p = ctx.Process(target=writer_child, args=(str(self.path),child,phase))
        p.start()
        child.close()
        try:
            while True:
                self.assertTrue(parent.poll(10), "child did not reach requested cut")
                message = parent.recv()
                if message[0] == "read":
                    parent.send(self.w.read())
                elif message[0] == "advance":
                    parent.send(self.w.advance(*message[1:]))
                elif message == ("cut",):
                    break
                else:
                    self.fail(message)
        finally:
            if p.is_alive():
                p.kill()
            p.join(10)
            parent.close()
        self.assertIsNotNone(p.exitcode)
        self.assertNotEqual(p.exitcode,0)
        self.assertFalse(p.is_alive())
        self.assertEqual(self.w.tip.generation, generation)
        before = (self.path/"authority.jsonl").read_bytes()
        if recover:
            with self.open() as new:
                tip, state = new.read()
                self.assertEqual(tip.generation,generation)
                if generation:
                    self.assertIs(state["pin"]["pending"],True)
                else:
                    self.assertIsNone(state["pin"])
        else:
            self.denied()
        self.assertEqual((self.path/"authority.jsonl").read_bytes(),before)

    def test_kill_before_append(self):
        self._death("before-append",True,0)

    def test_kill_after_torn_write(self):
        self._death("torn",False,0)

    def test_kill_after_fsync_before_witness(self):
        self._death("after-flush",False,0)

    def test_kill_after_witness_before_reply(self):
        self._death("after-witness",True,1)

    def test_kill_after_publish_before_supervisor_reply(self):
        self._death("after-reply",True,1)


if __name__ == "__main__":
    unittest.main()
