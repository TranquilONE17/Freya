"""Opt-in local Studio snapshots. No model, queue, permissions or dispatch.

Only the desktop's Save action calls save(). The profile holds readable
prompts, settings and optional image references, never copied media or grants.
A checksum detects corruption, not authority. Recheck an image and request
fresh authorization through VideoService before every render.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import unicodedata
from uuid import uuid4

import stat
from dataclasses import dataclass, asdict
from freya.image.video_output import VideoOutputError, _identity, _info
SECRET = re.compile(r"(?i)(?:\bsk-[a-z0-9_-]{8,}|\bbearer\s+\S+|\b(?:password|api[_-]?key)\s*[:=])")
MODEL_ID = "wan2.2_ti2v_5B_fp16.safetensors"
WORKFLOW_REVISION = "freya-wan22-ti2v-v1"
class VideoError(RuntimeError):
    """The operation is unavailable or its outcome cannot be trusted."""


def _require(ok, message="Unexpected response from local video service."):
    if not ok:
        raise VideoError(message)


def _local(path):
    # Check the spelling before resolving to avoid probing UNC shares or
    # accepting a redirected root, junction, ADS, linked file or device.
    _require(path.is_absolute() and len(path.parts) > 1 and ".." not in path.parts and
             not str(path).startswith(("\\\\", "//")) and
             (os.name != "nt" or (len(path.drive) == 2 and
                                  all(":" not in part and not Path(part).is_reserved()
                                      and not part.endswith((".", " "))
                                      for part in path.parts[1:]))),
             "Local video path required.")
    try:
        for part in (*reversed(path.parents), path):
            info = part.lstat()
            attrs = getattr(info, "st_file_attributes", 0)
            _require(not (attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT)
                     and not stat.S_ISLNK(info.st_mode), "Redirected video path.")
        _require(path.resolve(strict=True) == path, "Redirected video path.")
        return info
    except (OSError, ValueError, RuntimeError) as exc:
        if isinstance(exc, VideoError):
            raise
        raise VideoError("Local video path unavailable.") from None


def checked_directory(path: Path) -> Path:
    """Shared launch and request guard. Directory creation is never implicit."""
    _require(stat.S_ISDIR(_local(path).st_mode), "Video directory unavailable.")
    return path


@dataclass(frozen=True)
class Clip:
    prompt: str
    seed: int
    width: int = 640
    height: int = 384
    frames: int = 49
    fps: int = 24
    image: str | None = None
    image_sha256: str | None = None

    def __post_init__(self):
        if (type(self.prompt) is not str or not self.prompt.strip() or len(self.prompt) > 2048
                or re.search(r"[\x00\ud800-\udfff]", self.prompt)
                or any(type(n) is not int for n in (self.seed, self.width, self.height, self.frames, self.fps))
                or not 0 <= self.seed < 2**64 or self.frames not in (49, 81)
                or (self.width, self.height) not in ((640, 384), (1280, 720)) or self.fps != 24):
            raise ValueError("Enter a description, a valid seed and a supported clip size.")
        if self.image is not None or self.image_sha256 is not None:
            if (type(self.image) is not str or type(self.image_sha256) is not str
                    or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}\.(?:png|jpe?g|webp)", self.image)
                    or re.fullmatch(r"(?i)(?:con|prn|aux|nul|com\d|lpt\d)\..+", self.image)
                    or not re.fullmatch("[0-9a-f]{64}", self.image_sha256)):
                raise ValueError("Select an approved input image and its digest.")

    def fingerprint(self):
        payload = [MODEL_ID, WORKFLOW_REVISION, asdict(self)]
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()




_FOLDER = "studio-storyboards"
_ID = re.compile(r"[a-f0-9]{32}")
_FIELDS = ("prompt", "seed", "width", "height", "frames", "fps", "image", "image_sha256")
_MAX_BYTES = 640 * 1024
_SENSITIVE = re.compile(
    r"(?i)(?:\b(?:password|passcode|passwd|secret|api[ _-]?key|token|"
    r"access[ _-]?token|refresh[ _-]?token|client[ _-]?secret|authorization|"
    r"cookie|private[ _-]?key)\b[\"']?\s*(?:[:=]|\bis\b)|"
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----|"
    r"\b(?:gh[pousr]_|github_pat_|sk-|xox[baprs]-)[\w-]{8,}|"
    r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|\beyJ[\w-]+\.[\w-]+\.[\w-]+|"
    r"\b\w+://[^/\s:@]+:[^/\s@]+@)"
)


def _audit(chat):
    audit = getattr(getattr(chat, "plane", None), "audit", None)
    if getattr(audit, "integrity_ok", None) is not True:
        raise RuntimeError("A verified test profile is required for Studio.")


def _folder(chat, *, create=False):
    _audit(chat)
    profile = getattr(chat, "profile", None)
    if not isinstance(profile, Path):
        raise RuntimeError("A local test profile is required for Studio.")
    root = checked_directory(profile) / _FOLDER
    try:
        if create:
            root.mkdir(mode=0o700, exist_ok=True)
        else:
            root.lstat()
        return checked_directory(root)
    except FileNotFoundError:
        if not create:
            return None
    except OSError:
        pass
    raise RuntimeError("The storyboard folder is unavailable.")


def _safe_text(value):
    normalized = unicodedata.normalize("NFKC", value)
    if (any(not c.isprintable() and c not in "\n\r\t" for c in normalized)
            or SECRET.search(normalized) or _SENSITIVE.search(normalized)):
        raise ValueError("Remove credentials and hidden characters before saving.")


def _validate(title, clips):
    if (type(title) is not str or len(title) > 100 or not title.strip()
            or not title.isprintable()):
        raise ValueError("Enter a storyboard title of 1 to 100 printable characters.")
    _safe_text(title)
    if type(clips) is not tuple or not 1 <= len(clips) <= 64:
        raise ValueError("A storyboard needs 1 to 64 clips.")
    for clip in clips:
        if type(clip) is not Clip:
            raise ValueError("Use only Studio clips in a storyboard.")
        # Revalidate even a previously constructed object. Persist only recipe
        # fields, never runtime extensions, request IDs or render receipts.
        Clip(**{field: getattr(clip, field) for field in _FIELDS})
        _safe_text(clip.prompt)
        if clip.image is not None:
            _safe_text(clip.image)
    return title.strip(), clips


def _encode(book_id, title, clips):
    def encode(data):
        return json.dumps(data, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False).encode("utf-8")

    record = {"version": 1, "id": book_id, "title": title,
              "clips": [{key: getattr(clip, key) for key in _FIELDS} for clip in clips]}
    record["checksum"] = hashlib.sha256(encode(record)).hexdigest()
    data = encode(record)
    if len(data) > _MAX_BYTES:
        raise ValueError("This storyboard is too large.")
    return data


def save(chat, title: str, clips: tuple[Clip, ...]) -> str:
    """Save a new immutable snapshot. Never update or overwrite a previous ID."""
    _audit(chat)
    book_id = uuid4().hex
    data = _encode(book_id, *_validate(title, clips))
    root = _folder(chat, create=True)
    path = root / (book_id + ".json")
    # Exclusive creation is the no-replace operation. A partial file from a
    # crash cannot pass the canonical checksum check or appear in listing().
    try:
        _audit(chat)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
        with os.fdopen(os.open(path, flags, 0o600), "wb") as stream:
            if not os.path.samestat(_info(path), os.fstat(stream.fileno())):
                raise RuntimeError("Storyboard location changed.")
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            if not os.path.samestat(_info(path), os.fstat(stream.fileno())):
                raise RuntimeError("Storyboard location changed.")
        if _read(root, book_id)[1:] != (title.strip(), clips):
            raise RuntimeError("Saved storyboard changed.")
    except (OSError, VideoOutputError, ValueError):
        raise RuntimeError("Could not save a new storyboard in this profile.") from None
    return book_id


def _read(root, book_id):
    try:
        path = root / (book_id + ".json")
        info = _info(path)
        if not 0 < info.st_size <= _MAX_BYTES:
            raise ValueError
        with path.open("rb") as stream:
            if _identity(info) != _identity(os.fstat(stream.fileno())):
                raise ValueError
            data = stream.read(_MAX_BYTES + 1)
            if len(data) != info.st_size or _identity(info) != _identity(_info(path)):
                raise ValueError
        record = json.loads(data.decode("utf-8"))
        if type(record) is not dict or type(record.get("clips")) is not list:
            raise ValueError
        rows = record["clips"]
        if not 1 <= len(rows) <= 64 or any(type(row) is not dict or row.keys() != set(_FIELDS)
                                          for row in rows):
            raise ValueError
        title, clips = _validate(record["title"], tuple(Clip(**row) for row in rows))
        # Canonical bytes reject duplicate keys, extra fields, different IDs,
        # unsupported versions, truncation and altered content.
        if data != _encode(book_id, title, clips):
            raise ValueError
        return info.st_mtime_ns, title, clips
    except (OSError, VideoOutputError, ValueError, KeyError, TypeError, RecursionError):
        raise ValueError("This storyboard is unavailable or invalid.") from None


def load(chat, book_id: str) -> tuple[str, tuple[Clip, ...]]:
    """Read only a local recipe, without opening any referenced image."""
    if type(book_id) is not str or not _ID.fullmatch(book_id):
        raise ValueError("Select a saved storyboard.")
    root = _folder(chat)
    if root is None:
        raise ValueError("No saved storyboards in this profile.")
    _, title, clips = _read(root, book_id)
    _audit(chat)
    return title, clips


def listing(chat) -> list[tuple[str, str]]:
    """Read valid snapshots newest first. Ignore incomplete or unrelated entries."""
    root = _folder(chat)
    if root is None:
        return []
    entries = []
    try:
        for path in root.iterdir():
            if path.suffix != ".json" or not _ID.fullmatch(path.stem):
                continue
            try:
                modified, title, _ = _read(root, path.stem)
            except ValueError:
                continue
            entries.append((modified, path.stem, title))
    except OSError:
        raise RuntimeError("Could not list saved storyboards.") from None
    _audit(chat)
    return [(ident, title) for _, ident, title in sorted(entries, reverse=True)]
