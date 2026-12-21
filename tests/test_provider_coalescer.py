import unittest

from freya.core.provider_coalescer import ProviderCoalescer, StreamDenied


class GroupTrials(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.valid = True
        self.c = ProviderCoalescer(valid=lambda:self.valid, clock=lambda:self.now,
                                   max_pending_bytes=8, max_delay=0.025)

    def test_exact_deadline_at_nonzero_time(self):
        self.now = 1.0
        self.c.push("first")
        self.c.push("queued")
        self.now = self.c.flush_deadline
        self.assertEqual(self.c.tick(), ("queued",))
        self.assertIsNone(self.c.flush_deadline)

    def test_older_arrival_shortens_remaining_wait(self):
        self.now = 1.0
        self.c.push("first")
        self.c.push("a")
        self.assertEqual(self.c.push("b", received_at=0.95), ("ab",))

    def test_small_fragments_group_without_changing_text(self):
        output = []
        for i, s in enumerate("abcdefgh"):
            self.now = i*.001
            output.extend(self.c.push(s))
            self.assertLessEqual(self.c.pending_bytes,8)
        output.extend(self.c.finish())
        self.assertEqual(output,["a","bcdefgh"])

    def test_heartbeat_flushes_stalled_pending(self):
        self.assertEqual(self.c.push("a"),("a",))
        self.assertEqual(self.c.push("b"),())
        self.now=.026
        self.assertEqual(self.c.tick(),("b",))
        self.assertEqual(self.c.tick(),())

    def test_oversized_fragment_order(self):
        self.assertEqual(self.c.push("a"),("a",))
        self.c.push("b")
        self.assertEqual(self.c.push("0123456789"),("b","0123456789"))
        self.assertEqual(self.c.pending_bytes,0)

    def test_utf8_limit(self):
        self.c.push("a")
        self.c.push("💡")
        self.assertEqual(self.c.pending_bytes,4)
        self.assertEqual(self.c.push("💡"),("💡💡",))

    def test_revocation_discards_pending(self):
        self.c.push("a")
        self.c.push("private fixture")
        self.c.push("b")
        self.valid=False
        with self.assertRaises(StreamDenied):
            self.c.finish()
        self.assertEqual(self.c.pending_bytes,0)
        self.valid=True
        with self.assertRaises(StreamDenied):
            self.c.push("c")

    def test_second_validation_refusal(self):
        checks=iter([True,True,True,True,True,False])
        c=ProviderCoalescer(valid=lambda:next(checks),clock=lambda:self.now)
        self.assertEqual(c.push("a"),("a",))
        self.assertEqual(c.push("b"),())
        with self.assertRaises(StreamDenied):
            c.finish()
        self.assertEqual(c.pending_bytes,0)

    def test_callback_exception_poisons(self):
        def valid():
            if self.valid:
                return True
            raise RuntimeError("synthetic callback fault")
        c=ProviderCoalescer(valid=valid,clock=lambda:self.now)
        c.push("a")
        c.push("b")
        self.valid=False
        with self.assertRaises(RuntimeError):
            c.tick()
        self.assertEqual(c.pending_bytes,0)
        self.valid=True
        with self.assertRaises(StreamDenied):
            c.finish()

    def test_cancel_and_no_reuse(self):
        self.c.push("a")
        self.c.push("b")
        self.c.cancel()
        self.assertEqual(self.c.pending_bytes,0)
        with self.assertRaises(StreamDenied):
            self.c.finish()

    def test_reentrant_callback_denied(self):
        def invalid():
            c.tick()
            return True
        c=ProviderCoalescer(valid=invalid, clock=lambda:self.now)
        with self.assertRaises(StreamDenied):
            c.push("a")

    def test_clock_regression(self):
        self.now=1
        self.c.push("a")
        self.c.push("b")
        self.now=.5
        with self.assertRaises(StreamDenied):
            self.c.tick()
        self.assertEqual(self.c.pending_bytes,0)

    def test_boundary_equivalence(self):
        original="a💡bcédef"
        for cut in range(1,len(original)):
            c=ProviderCoalescer(valid=lambda:True, clock=lambda:self.now,max_pending_bytes=4)
            groups=c.push(original[:cut])+c.push(original[cut:])+c.finish()
            self.assertEqual("".join(groups),original)
            self.assertEqual(c.pending_bytes,0)

    def test_invalid_fragment_denied(self):
        self.c.push("a")
        self.c.push("b")
        with self.assertRaises(StreamDenied):
            self.c.push(b"bad")
        self.assertEqual(self.c.pending_bytes,0)


if __name__=="__main__":
    unittest.main()
