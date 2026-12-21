"""Offline mobile quote and reservation ledger only. No transport or billing."""
from contextlib import closing
from dataclasses import dataclass
import sqlite3



MODEL = 'gpt-5.4-mini'
OUTPUT_LIMIT = 512
MAX_INTEGER = (1 << 53) - 1


def preview_body(brief):
    """One public, text-only request shape for the display and the mock receiver."""
    return dict(input=brief, model=MODEL, max_output_tokens=OUTPUT_LIMIT,
                store=False, reasoning={'effort': 'none'})


def money(value):
    """Positive whole millionths of one USD, exactly representable by the client."""
    if type(value) is not int or not 0 < value <= MAX_INTEGER:
        raise ValueError('Invalid offline credit amount')
    return value


@dataclass(frozen=True, eq=False)
class OfflineCredits:
    """Synthetic prices for isolated fixtures, never a quote from a provider.

    Charge the entire approved amount to the simulated budget, including the
    output allowance. An interrupted operation leaves its reservation in place.
    A replacement host must inspect that state before any further attempts.
    """
    budget: int
    per_request: int
    input_byte: int
    output_token: int

    def __post_init__(self):
        for amount in (self.budget, self.per_request, self.input_byte, self.output_token):
            money(amount)

    def quote(self, brief):
        return money(len(brief.encode('utf-8')) * self.input_byte + OUTPUT_LIMIT * self.output_token)

    def credit_state(self, root, amount=1):
        """Advisory read only. Actual admission still uses an immediate transaction."""
        path = root / 'offline-credits.sqlite'
        try:
            if money(amount) > min(self.per_request, self.budget):
                return 'insufficient'
            if not path.exists():
                return 'available'
            with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro',
                                         uri=True, timeout=0)) as db:
                used, held = db.execute(
                    'SELECT coalesce(sum(amount),0), max(pending) FROM charges').fetchone()
            if held:
                return 'held'
            return 'available' if used + amount <= self.budget else 'insufficient'
        except (ValueError, OSError, sqlite3.Error):
            return 'unavailable'

    def reserve(self, root, operation, amount):
        if money(amount) > self.per_request:
            raise ValueError('Request exceeds offline limit')
        with closing(sqlite3.connect(root / 'offline-credits.sqlite')) as db, db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE TABLE IF NOT EXISTS charges('
                       'id TEXT PRIMARY KEY, amount INTEGER NOT NULL CHECK(amount>0), '
                       'pending INTEGER NOT NULL CHECK(pending IN (0,1)))')
            used, held = db.execute('SELECT coalesce(sum(amount),0), max(pending) FROM charges').fetchone()
            if held or used + amount > self.budget:
                raise ValueError('Held or depleted offline budget')
            db.execute('INSERT INTO charges VALUES(?,?,1)', (operation, amount))

    def confirm(self, root, operation, amount):
        with closing(sqlite3.connect(root / 'offline-credits.sqlite')) as db, db:
            count = db.execute('UPDATE charges SET pending=0 WHERE id=? AND amount=? AND pending=1',
                               (operation, amount)).rowcount
            if count != 1:
                raise ValueError('Offline reservation unavailable')
