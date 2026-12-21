"""Synthetic reservations in private temporary directories."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from freya.mobile.phone_billing import OfflineCredits, money, preview_body, MAX_INTEGER


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.ledger = OfflineCredits(2000, 1500, 2, 1)

    def test_preview_is_read_only(self):
        self.assertEqual(self.ledger.quote("é"), 516)
        self.assertIs(preview_body("example")["store"], False)
        self.assertEqual(self.ledger.credit_state(self.root), "available")
        self.assertFalse(list(self.root.iterdir()))
        self.assertFalse(hasattr(self.ledger, "send"))

    def test_reopen_and_confirm_exactly_once(self):
        self.ledger.reserve(self.root, "one", 1200)
        new = OfflineCredits(2000, 1500, 2, 1)
        self.assertEqual(new.credit_state(self.root), "held")
        for key, amount in [("two", 1200), ("one", 1199)]:
            with self.assertRaises(ValueError):
                new.confirm(self.root, key, amount)
        with self.assertRaises(ValueError):
            new.reserve(self.root, "two", 1)
        new.confirm(self.root, "one", 1200)
        with self.assertRaises(ValueError):
            new.confirm(self.root, "one", 1200)
        self.assertEqual(new.credit_state(self.root, 801), "insufficient")
        self.assertEqual(new.credit_state(self.root, 800), "available")
        with self.assertRaises(ValueError):
            new.reserve(self.root, "two", 801)

    def test_invalid_amounts(self):
        for value in [False, True, 0, -1, 2.0, "2", MAX_INTEGER + 1]:
            with self.assertRaises(ValueError):
                money(value)
        with self.assertRaises(ValueError):
            self.ledger.reserve(self.root, "one", 1501)

    def test_concurrent_reservation(self):
        def attempt(key):
            try:
                self.ledger.reserve(self.root, key, 100)
                return True
            except ValueError:
                return False
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(sum(pool.map(attempt, "abcd")), 1)

    def test_unreadable_state_fails_closed(self):
        (self.root / "offline-credits.sqlite").write_bytes(b"damaged" * 50)
        self.assertEqual(self.ledger.credit_state(self.root), "unavailable")
