"""Admission accounting for one trusted Core and one local trial ledger.

A reservation is durable before spawn. Only the same in-process lease can
confirm exit or attest that launch never occurred. Never infer an exit from
elapsed time, a PID lookup, a restart or the absence of a process handle.
This does not constrain the OS, manage process trees or grant authority.
"""
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import RLock


class CapacityError(RuntimeError):
    """Admission refused, lease no longer usable or worker state uncertain."""


@dataclass(frozen=True, slots=True)
class Resources:
    """CPU slots and whole MiB. A zero limit disables that resource."""
    cpu: int
    ram_mib: int
    vram_mib: int
    disk_mib: int

    def _values(self):
        return self.cpu, self.ram_mib, self.vram_mib, self.disk_mib

    def __post_init__(self):
        if any(type(n) is not int or not 0 <= n < 2**63 for n in self._values()):
            raise ValueError("Expected nonnegative integer resource counts.")


_SCHEMA = """CREATE TABLE reservation (
    operation_id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    attempt_id TEXT NOT NULL,
    cpu INTEGER NOT NULL CHECK(cpu >= 0),
    ram INTEGER NOT NULL CHECK(ram >= 0),
    vram INTEGER NOT NULL CHECK(vram >= 0),
    disk INTEGER NOT NULL CHECK(disk >= 0),
    pid INTEGER CHECK(pid > 0),
    closed INTEGER NOT NULL DEFAULT 0 CHECK(closed IN (0, 1)),
    CHECK(cpu > 0 OR ram > 0 OR vram > 0 OR disk > 0)
) STRICT"""
_ID = re.compile("[0-9a-f]{32}")
_UNSTARTED = object()


def _record(db, sql, args):
    if db.execute(sql, args).rowcount != 1:
        raise CapacityError("A capacity change was not recorded.")


class _Lease:
    def __init__(self, owner, row):
        self._owner = owner
        self._row = row
        self._worker = _UNSTARTED
        self._uncertain = False

    def attach(self, process):
        """Bind exactly once, immediately after Popen returns."""
        self._owner._attach(self, process)

    def release(self):
        """Confirm the bound process exited before returning its capacity."""
        self._owner._finish(self, started=True)

    def abandon(self):
        """Core attests there was no spawn. Never use after a spawn attempt of unknown outcome."""
        self._owner._finish(self, started=False)

    def exited(self):
        """A completed operation needs both the original handle and a durable release."""
        with self._owner._lock, self._owner._write() as (db, rows):
            return (self._row[-1] is not None and self._row[0] not in rows
                    and self._poll() is not None and db.execute(
                        "SELECT 1 FROM reservation WHERE operation_id=? AND task_id=? "
                        "AND attempt_id=? AND pid=? AND closed=1",
                        (*self._row[:3], self._row[-1])).fetchone() is not None)

    def _poll(self):
        try:
            pid = self._worker.pid
            if type(pid) is not int or pid != self._row[-1]:
                raise ValueError
            code = self._worker.poll()
            if code is not None and type(code) is not int:
                raise ValueError
            return code
        except Exception as exc:
            self._uncertain = True
            raise CapacityError("Worker status is unknown.") from exc


class Capacity:
    """Persist charges in a dedicated file. Never reuse an operation ID."""

    def __init__(self, path, limits, available, *, _create=None):
        if type(limits) is not Resources or not callable(available):
            raise ValueError("Capacity needs explicit limits and a telemetry callback.")
        self._limits = limits
        self._available = available
        self._lock = RLock()
        self._live = {}
        self._db = None
        self._path = path = Path(path).absolute()
        if path.drive.startswith("\\") or path.resolve() != path or path.is_symlink():
            raise CapacityError("A dedicated local capacity file is required.")
        path.parent.mkdir(parents=True, exist_ok=True)
        new = not path.exists()
        if _create is not None and new is not _create:
            raise CapacityError("Capacity store provisioning mismatch.")
        if new:
            path.open("xb").close()
        self._identity = self._file()
        try:
            db = self._db = sqlite3.connect(
                path.as_uri() + "?mode=rw", uri=True, isolation_level=None, check_same_thread=False
            )
            db.execute("PRAGMA synchronous=FULL")
            db.execute("PRAGMA trusted_schema=OFF")
            self._prepare_storage(db, new)
            if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise CapacityError("Damaged capacity ledger.")
            self.held()
        except BaseException as exc:
            self.close()
            if isinstance(exc, sqlite3.Error):
                raise CapacityError("Capacity storage unavailable.") from exc
            raise

    def _prepare_storage(self, db, new):
        if new:
            db.execute(_SCHEMA)

    def _verify_schema(self, db):
        schema = db.execute("SELECT sql FROM sqlite_schema WHERE sql IS NOT NULL").fetchall()
        if schema != [(_SCHEMA,)]:
            raise CapacityError("Unexpected capacity ledger schema.")

    def _file(self):
        try:
            info = self._path.stat()
            if (self._path.is_file() and self._path.resolve() == self._path
                    and info.st_nlink == 1):
                return info.st_dev, info.st_ino
        except OSError:
            pass
        raise CapacityError("Capacity file unavailable.")

    @contextmanager
    def _write(self):
        db = self._db
        if db is None or db.in_transaction or self._file() != self._identity:
            raise CapacityError("Capacity ledger unavailable.")
        try:
            db.execute("BEGIN IMMEDIATE")
            self._verify_schema(db)
            rows = db.execute("SELECT operation_id, task_id, attempt_id, cpu, ram, vram, disk, pid "
                              "FROM reservation WHERE closed = 0").fetchall()
            active = {row[0]: row for row in rows}
            if any(active.get(op) != lease._row for op, lease in self._live.items()):
                raise CapacityError("A live charge changed unexpectedly.")
            yield db, active
            db.execute("COMMIT")
        except sqlite3.Error as exc:
            raise CapacityError("Capacity storage failed.") from exc
        finally:
            if db.in_transaction:
                db.rollback()

    @staticmethod
    def _total(rows):
        return Resources(*(sum(row[i] for row in rows.values()) for i in range(3, 7)))

    def held(self):
        """Include unresolved charges, also after a restart."""
        with self._lock, self._write() as (_, rows):
            return self._total(rows)

    def reserve(self, task_id, attempt_id, operation_id, demand):
        ids = operation_id, task_id, attempt_id
        if any(type(i) is not str or not _ID.fullmatch(i) for i in ids):
            raise CapacityError("Invalid reservation identity.")
        if type(demand) is not Resources or not any(demand._values()):
            raise CapacityError("Invalid resource demand.")
        with self._lock:
            with self._write() as (db, rows):
                if rows.keys() != self._live.keys():
                    raise CapacityError("Unreconciled charges. Admission quarantined.")
                for lease in self._live.values():
                    # No worker handle may mean a launch of unknown outcome.
                    # Serialize that gap, even if there is spare headroom.
                    if lease._uncertain or lease._worker is _UNSTARTED:
                        raise CapacityError("Worker status is unknown.")
                    lease._poll()
                if db.execute(
                    "SELECT 1 FROM reservation WHERE operation_id=?1 "
                    "OR (task_id=?2 AND closed=0) "
                    "OR (attempt_id=?3 AND (closed=0 OR task_id<>?2))", ids
                ).fetchone():
                    raise CapacityError("Duplicate operation, active task or conflicting attempt.")
                try:
                    free = self._available()
                except Exception as exc:
                    raise CapacityError("Telemetry unavailable.") from exc
                if type(free) is not Resources:
                    raise CapacityError("Telemetry unavailable.")
                # Treat the snapshot as a conservative ceiling, even when the
                # first admitted worker has not yet consumed its reservation.
                for need, used, limit, observed in zip(
                    demand._values(), self._total(rows)._values(),
                    self._limits._values(), free._values()
                ):
                    if need and used + need > min(limit, observed):
                        raise CapacityError("Insufficient capacity.")
                row = (*ids, *demand._values(), None)
                _record(db, "INSERT INTO reservation VALUES (?,?,?,?,?,?,?,?,0)", row)
                lease = _Lease(self, row)
            self._live[operation_id] = lease
            return lease

    def _check(self, lease, rows):
        op = lease._row[0]
        if self._live.get(op) is not lease or rows.get(op) != lease._row:
            raise CapacityError("This lease is not active.")
        return op

    def _attach(self, lease, process):
        with self._lock:
            # A failed attachment cannot turn a possible spawn into a
            # successful no-spawn attestation, even if storage failed.
            if lease._worker is not _UNSTARTED:
                raise CapacityError("Worker already bound.")
            lease._worker = process
            lease._uncertain = True
            with self._write() as (db, rows):
                op = self._check(lease, rows)
                try:
                    pid = process.pid
                except Exception as exc:
                    raise CapacityError("Worker identity unavailable.") from exc
                if type(pid) is not int or not 0 < pid < 2**63:
                    raise CapacityError("Invalid worker identity.")
                if any(row[-1] == pid for row in rows.values()):
                    raise CapacityError("Worker already bound.")
                _record(db, "UPDATE reservation SET pid=? WHERE operation_id=?", (pid, op))
            lease._row = (*lease._row[:-1], pid)
            if lease._poll() is not None:
                raise CapacityError("Worker exited before attachment.")
            lease._uncertain = False

    def _finish(self, lease, started):
        with self._lock:
            with self._write() as (db, rows):
                op = self._check(lease, rows)
                if started:
                    if lease._row[-1] is None or lease._poll() is None:
                        raise CapacityError("Worker exit is not confirmed.")
                elif lease._uncertain or lease._worker is not _UNSTARTED:
                    raise CapacityError("A possible launch cannot be abandoned.")
                _record(db, "UPDATE reservation SET closed=1 WHERE operation_id=?", (op,))
            del self._live[op]

    def close(self):
        """Never terminate a process or free a charge on close."""
        with self._lock:
            if self._db is not None:
                if self._db.in_transaction:
                    raise CapacityError("Capacity is busy.")
                self._db.close()
                self._db = None
