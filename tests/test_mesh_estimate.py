import unittest

from freya.tasks.mesh_estimate import preview


class MemoryTests(unittest.TestCase):
    def test_boundary(self):
        self.assertIn("0 MiB spare", preview(11000, 3000, 16000, reserve_mib=2000))
        short = preview(11000, 3000, 15999, reserve_mib=2000, clips=2)
        self.assertIn("1 MiB short", short)
        self.assertIn("separate grants", short)
        self.assertIn("Each must fit", short)

    def test_bad_budget(self):
        for args in [(True, 3000, 20000), (1, 1, -1), (1, 0, 0), (1, 2.5, 3)]:
            with self.assertRaises(ValueError):
                preview(*args)
        for count in [0, 65, False]:
            with self.assertRaises(ValueError):
                preview(1, 1, 0, clips=count)
