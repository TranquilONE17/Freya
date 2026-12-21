import io
import unittest
from contextlib import redirect_stdout
from freya.__main__ import demo


class DemoTests(unittest.TestCase):
    def test_only_one_quote_and_verified_log(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            demo()
        self.assertEqual(buffer.getvalue().splitlines(), [
            "Before permission: denied",
            "Workshop lesson [00:12–00:15]  Check the bearing width twice.",
            "After revocation: denied",
            "Audit verified: 4 events",
        ])
