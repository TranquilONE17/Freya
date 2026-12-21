"""One cooperating task Core per physical directory on local disks."""
import os
import threading
from pathlib import Path


class WriterBusy(RuntimeError):
    pass


class RootWriter:
    """Keep the descriptor open. Never remove a lock file on release.

    A persistent filename is harmless after a crash. The OS owns the lock.
    """
    def __init__(self, directory, *, expected_lock=None):
        root = self.root = Path(directory).resolve(strict=expected_lock is not None)
        if os.name == "nt" and root.drive.startswith("\\\\"):
            raise WriterBusy("The task writer requires a local disk.")
        if expected_lock is None:
            root.mkdir(parents=True, exist_ok=True)
        elif root != Path(directory):
            raise WriterBusy("The original directory is unavailable.")
        path = root / ".freya-task-writer.lock"
        if path.is_symlink() or path.is_junction():
            raise WriterBusy("Invalid writer lock.")
        create = os.O_CREAT if expected_lock is None else 0
        fd = os.open(path, create | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
        try:
            opened = os.fstat(fd)
            if opened.st_nlink != 1 or (expected_lock is not None and
                    (opened.st_dev, opened.st_ino) != expected_lock):
                raise WriterBusy("Invalid writer lock.")
            if os.name == "nt":
                import msvcrt
                # Windows supports locking a region beyond EOF.
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BaseException as exc:
            os.close(fd)
            if isinstance(exc, OSError):
                raise WriterBusy("Another task writer is active or locking failed.") from exc
            raise
        self._fd = fd
        self._guard = threading.Lock()
        self._claimed = False

    def lock_identity(self):
        """Compare the held descriptor with the lock still named by this directory."""
        with self._guard:
            if self._fd is None:
                raise WriterBusy("Writer is closed.")
            opened = os.fstat(self._fd)
            named = (self.root / ".freya-task-writer.lock").lstat()
            if (opened.st_nlink != 1 or not os.path.samestat(opened, named)
                    or getattr(named, "st_reparse_tag", 0)):
                raise WriterBusy("Writer lock changed.")
            return opened.st_dev, opened.st_ino

    def claim(self, root):
        with self._guard:
            if self._claimed or self._fd is None or self.root != root:
                raise WriterBusy("Invalid or unavailable writer.")
            self._claimed = True

    def close(self):
        with self._guard:
            if self._fd is not None:
                fd, self._fd = self._fd, None
                os.close(fd)
