"""Protected reply delivery for a single UI consumer and a cancellable worker.

The caller owns admission, the writer lock, ledger reconciliation and widgets.
Supply the worker's original position before handing the turn to this consumer.
Never derive a replacement position from the current ledger at display time.
"""
from pathlib import Path
import stat
import threading
from typing import NamedTuple


class Unavailable(RuntimeError):
    """A required protected path was not safe to use."""


class Stopped(Exception):
    """No further tool or exchange may be started for the cancelled turn."""


def _identity(path, *, directory=False):
    info = path.lstat()
    if (getattr(info, "st_reparse_tag", 0) or not info.st_ino
            or (not stat.S_ISDIR(info.st_mode) if directory else
                not stat.S_ISREG(info.st_mode) or info.st_nlink != 1)):
        raise Unavailable("Profile identity could not be verified.")
    return info.st_dev, info.st_ino


class ProtectionLost(RuntimeError):
    """Terminate this worker. A retry must start with a fresh protected open."""


class ProtectedProfile(NamedTuple):
    """Explicit opt-in for an already protected, disposable test profile."""
    profile: Path
    identities: tuple

    @property
    def ledger(self):
        return self.profile.parent / "ledger" / "tombstones.db"

    @classmethod
    def capture(cls, profile):
        root = profile.parent
        folder = root / "ledger"
        try:
            if (not profile.is_absolute() or profile.name != "profile"
                    or profile.drive.startswith("\\") or profile.resolve(strict=True) != profile
                    or folder.resolve(strict=True) != folder):
                raise ProtectionLost()
            paths = (root, profile, folder, profile / "memory.db", folder / "tombstones.db")
            identities = tuple(_identity(path, directory=i < 3) for i, path in enumerate(paths))
            if len(set(identities)) != len(paths):
                raise ProtectionLost()
            return cls(profile, identities)
        except (OSError, Unavailable, ValueError) as exc:
            raise ProtectionLost() from exc

    def verify(self, profile):
        if self.profile != profile or self.capture(profile) != self:
            raise ProtectionLost()

    def verify_delivery(self, profile, revision):
        """Recheck a queued result on Tk without sharing a worker connection."""
        from freya.memory.deletion_ledger import StorageQuarantined, verify_reply_position
        self.verify(profile)
        try:
            verify_reply_position(self.ledger, revision)
        except StorageQuarantined as exc:
            raise ProtectionLost() from exc
        self.verify(profile)


class Turn:
    def __init__(self):
        self.lock = threading.Lock()
        self.cancelled = False
        self.committed = False
        self.save_unconfirmed = False
        self.revision = None
        self.allowed = None

    def cancel(self):
        with self.lock:
            if self.committed:
                return False
            self.cancelled = True
            return True

    def _validate(self):
        if self.committed:
            return
        if self.cancelled or (self.allowed is not None and not self.allowed()):
            self.cancelled = True
            raise Stopped()

    def check(self):
        with self.lock:
            self._validate()

    def commit(self):
        with self.lock:
            self._validate()
            self.committed = True


class ReplySession:
    """Run UI operations on the consumer thread. Stop and commit share the turn lock."""

    def __init__(self, protection, clear_views, clear_excerpt, *, initial_revision=None):
        self.protection = protection
        self.idle_revision = initial_revision
        self.profile = protection.profile
        self.clear_views = clear_views
        self.clear_excerpt = clear_excerpt
        self.turn = None
        self.closing = self.protection_lost = False

    def check_idle(self):
        """Poll from the UI timer and recheck before consuming a draft."""
        if self.closing or self.protection_lost or self.turn is not None:
            return False
        if self.idle_revision is not None:
            try:
                self.protection.verify_delivery(self.profile, self.idle_revision)
            except ProtectionLost:
                self.protection_lost = True
                self._invalidate()
                return False
        return True

    def begin(self):
        if not self.check_idle():
            raise Unavailable("Reopen a closed session or wait for the current reply.")
        self.turn = Turn()
        return self.turn

    def stop(self):
        return self.turn is not None and self.turn.cancel()

    def _invalidate(self):
        self.stop()
        self.turn = None
        self.clear_views()

    def close(self):
        if not self.closing:
            self.closing = True
            self._invalidate()

    def _current(self, turn):
        if self.closing or self.protection_lost or turn is None or turn is not self.turn:
            return False
        try:
            self.protection.verify_delivery(self.profile, turn.revision)
        except ProtectionLost:
            self.protection_lost = True
            self._invalidate()
            return False
        return True

    def deliver(self, turn, text, render):
        if not self._current(turn) or turn.cancelled:
            return False
        render(text)
        return True

    def finish(self, turn):
        # Check deletion before cancellation. Even an accepted Stop must clear
        # earlier visible content if protected memory changed in the meantime.
        if not self._current(turn):
            return False
        if turn.cancelled:
            self.clear_excerpt(turn)
        self.idle_revision = turn.revision
        self.turn = None
        return True
