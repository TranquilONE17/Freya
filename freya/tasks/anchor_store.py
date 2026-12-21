"""Opt-in durable custody journal, outside the restored case's storage.

The launcher MUST own an independent monotonic compare-and-swap witness,
retain it through authority loss, and fence former supervisors. No witness
can be derived from this journal. A common rollback of both trust domains
is outside this design. An unacknowledged/torn suffix is intentionally not
repaired, truncated or adopted. No production activation is performed here.
"""
from dataclasses import dataclass
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import threading
import uuid


class AnchorUnavailable(PermissionError):
    """No verified current authority, so keep all reservations fenced."""


def _require(condition):
    if not condition:
        raise AnchorUnavailable("Independent authority unavailable.")


_MAX_LINE = 32768
_MAX_HISTORY = 16 * 1024 * 1024
_ZERO = "0" * 64


@dataclass(frozen=True, slots=True)
class Tip:
    store: str
    generation: int
    digest: str

    def __post_init__(self):
        _require(type(self.store) is str and re.fullmatch("[0-9a-f]{32}", self.store)
                 and type(self.generation) is int and self.generation >= 0
                 and type(self.digest) is str and re.fullmatch("[0-9a-f]{64}", self.digest))


def _encode(value):
    try:
        data = (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
                + "\n").encode("ascii")
        _require(0 < len(data) <= _MAX_LINE)
        return data
    except (TypeError, ValueError, RecursionError):
        raise AnchorUnavailable("Invalid authority record.") from None


def _decode(data):
    try:
        value = json.loads(data)
    except (ValueError, RecursionError):
        raise AnchorUnavailable("Invalid authority record.") from None
    _require(_encode(value) == data)
    return value


def _identity(path, directory=False):
    info = path.lstat()
    _require((stat.S_ISDIR(info.st_mode) if directory else
              stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
             and info.st_ino > 0
             and not getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
             and path.resolve(strict=True) == path)
    return info.st_dev, info.st_ino


def _lock(file):
    if os.name == "nt":
        import msvcrt
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def _sync_directory(path):
    # POSIX creation durability. Windows creation durability still requires
    # independent workstation qualification; never promise power-loss safety.
    if os.name != "nt":
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


class AnchorStore:
    """Bounded, append-only single writer with exact independently pinned tip.

    read_tip() returns Tip or None only on explicit first provisioning.
    advance_tip(expected, proposed) commits a durable, monotonic external CAS
    and returns exactly True on success. These trusted callbacks must not be
    sourced from the journal or an untrusted caller. The host supplies the common
    root of the entire restored set as protected_root, disjoint from custody.
    They are never invoked
    with a user-selected path. Reopen always needs an exact external Tip.
    """

    def __init__(self, directory, *, protected_root, read_tip, advance_tip, initialize=False):
        self._file = None
        self._mutex = threading.Lock()
        self._poisoned = False
        self._read_tip = read_tip
        self._advance_tip = advance_tip
        try:
            _require(type(initialize) is bool and callable(read_tip) and callable(advance_tip))
            self._root = Path(directory).absolute()
            _require(self._root.resolve() == self._root and not self._root.drive.startswith("\\"))
            protected = Path(protected_root).absolute()
            _require(protected.resolve() == protected and
                     not protected.is_relative_to(self._root) and
                     not self._root.is_relative_to(protected))
            if os.name == "nt":
                import ctypes
                _require(ctypes.windll.kernel32.GetDriveTypeW(self._root.anchor) == 3
                         and ctypes.windll.kernel32.GetDriveTypeW(protected.anchor) == 3)
            self._path = self._root / "authority.jsonl"
            if initialize:
                _require(read_tip() is None)
                self._root.mkdir(mode=0o700, exist_ok=False)
                self._file = self._path.open("xb+", buffering=0)
            else:
                _require(type(read_tip()) is Tip)
                _identity(self._root, True)
                _identity(self._path)
                self._file = self._path.open("rb+", buffering=0)
            _lock(self._file)
            self._ids, self._revision = self._observe()
            if initialize:
                _sync_directory(self._root)
                _sync_directory(self._root.parent)
                self._append(None, {"epoch": 0, "pin": None}, store=uuid.uuid4().hex)
            self._tip, self._state = self._scan()
            self._confirm(self._tip)
        except BaseException:
            self.close()
            raise

    def _observe(self):
        _require(self._file is not None and not self._file.closed)
        root, journal = _identity(self._root, True), _identity(self._path)
        fd = os.fstat(self._file.fileno())
        _require(journal == (fd.st_dev, fd.st_ino))
        return (root, journal), (fd.st_size, fd.st_mtime_ns, fd.st_ctime_ns)

    def _unchanged(self):
        _require(self._observe() == (self._ids, self._revision))

    def _confirm(self, expected):
        # A witness read can block. The scanned descriptor and the journal
        # named by the launcher must still agree when the answer arrives.
        observed = self._read_tip()
        _require(type(observed) is type(expected) and observed == expected)
        self._unchanged()

    def _scan(self):
        self._unchanged()
        self._file.seek(0)
        # Read from the locked descriptor. Discard all read-ahead on every
        # validation so even an in-place rewrite must pass a new full scan.
        reader = io.BufferedReader(self._file, buffer_size=65536)
        try:
            return self._scan_lines(reader)
        finally:
            reader.detach()

    def _scan_lines(self, reader):
        tip = state = None
        total = 0
        while True:
            line = reader.readline(_MAX_LINE + 1)
            if not line:
                break
            total += len(line)
            _require(total <= _MAX_HISTORY and len(line) <= _MAX_LINE)
            record = _decode(line)
            _require(type(record) is dict and set(record) == {"store","generation","previous","state"}
                     and type(record["state"]) is dict)
            nxt = Tip(record["store"], record["generation"], hashlib.sha256(line).hexdigest())
            if tip is None:
                _require(nxt.generation == 0 and record["previous"] == _ZERO
                         and record["state"] == {"epoch": 0, "pin": None}
                         and type(record["state"]["epoch"]) is int)
            else:
                _require(nxt.store == tip.store and nxt.generation == tip.generation + 1
                         and record["previous"] == tip.digest)
            tip, state = nxt, record["state"]
        self._unchanged()
        _require(tip is not None and total == self._revision[0])
        return tip, state

    def _append(self, expected, state, *, store=None):
        if expected is not None:
            store = expected.store
        line = _encode({"store": store, "generation": 0 if expected is None else expected.generation+1,
                        "previous": _ZERO if expected is None else expected.digest, "state": state})
        proposed = Tip(store, 0 if expected is None else expected.generation+1,
                       hashlib.sha256(line).hexdigest())
        self._confirm(expected)
        self._file.seek(0, os.SEEK_END)
        size = self._revision[0]
        _require(self._file.tell() == size and size + len(line) <= _MAX_HISTORY)
        _require(self._file.write(line) == len(line))
        os.fsync(self._file.fileno())
        ids, revision = self._observe()
        _require(ids == self._ids and revision[0] == size + len(line))
        self._revision = revision
        _require(self._scan()[0] == proposed)
        self._confirm(expected)
        _require(self._advance_tip(expected, proposed) is True)
        self._confirm(proposed)
        _require(self._scan()[0] == proposed)
        return proposed

    def _current(self):
        _require(not self._poisoned)
        try:
            self._confirm(self._tip)
            tip, state = self._scan()
            _require(tip == self._tip)
            self._confirm(tip)
            return tip, state
        except BaseException:
            self._poisoned = True
            raise

    def read(self):
        with self._mutex:
            return self._current()

    def publish(self, expected, state):
        """Publish exactly one successor, or poison this writer on uncertainty."""
        with self._mutex:
            tip, _ = self._current()
            _require(type(expected) is Tip and expected == tip and type(state) is dict)
            # Copy via strict JSON before touching durable state.
            snapshot = _decode(_encode(state))
            # JSON silently stringifies numeric keys, even inside nested jobs.
            _require(snapshot == state)
            state = snapshot
            try:
                proposed = self._append(tip, state)
                self._tip, self._state = proposed, state
                return self._current()[0]
            except BaseException:
                self._poisoned = True
                raise

    def close(self):
        with self._mutex:
            self._poisoned = True
            if self._file is not None:
                self._file.close()
                self._file = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
