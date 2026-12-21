"""Validate a local Wan draft before publishing a single immutable job result.

The broker supplies trusted roots and explicit, approved decoder paths. The
provider binds the source to its own completed prompt in ComfyUI history.
No path from a prompt, remote URL, or PATH search selects a decoder.
"""
from __future__ import annotations

from collections.abc import Callable
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import time


class VideoOutputError(RuntimeError):
    """The clip cannot be delivered safely."""


class VideoPending(VideoOutputError):
    """Check the same submitted job again, without submitting another one."""


class VideoStopped(VideoOutputError):
    """Delivery stopped. The producer and unrelated work are untouched."""


MAX_BYTES = 256 * 1024 * 1024
MAX_PIXELS = 1920 * 1080
_BLOCK = 1024 * 1024
_REPARSE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


def _require(condition):
    if not condition:
        raise VideoOutputError("The local video did not pass verification.")


def _check_stop(stopped):
    if stopped() is not False:
        raise VideoStopped("Video delivery stopped.")


def _local(path: Path):
    _require(isinstance(path, Path) and path.is_absolute() and len(path.parts) > 1)
    _require(not str(path).startswith(("\\\\", "//")))
    for part in path.parts[1:]:
        _require(part not in (".", "..") and ":" not in part and not part.endswith((" ", ".")))
        _require(all(ord(c) >= 32 for c in part))
        if os.name == "nt":
            _require(not Path(part).is_reserved())


def _info(path: Path, *, folder=False):
    _local(path)
    for node in (*reversed(path.parents), path):
        info = node.lstat()
        _require(not stat.S_ISLNK(info.st_mode)
                 and not getattr(info, "st_file_attributes", 0) & _REPARSE)
    _require(path.resolve(strict=True) == path)
    if folder:
        _require(stat.S_ISDIR(info.st_mode))
    else:
        _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
    return info


def _identity(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _binary(path, name):
    _local(path)
    _require(path.name.lower() == name + (".exe" if os.name == "nt" else ""))
    _require(_info(path).st_size > 0 and os.access(path, os.X_OK))
    return path


def _run(binary, args, *, limit, timeout, stopped):
    """Bound decoder output even if a malformed header creates many streams."""
    _check_stop(stopped)
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR") if k in os.environ}
    deadline = time.monotonic() + timeout
    with subprocess.Popen(
        [str(binary), *args], cwd=binary.parent, env=env,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        close_fds=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as process:
        output = []

        def collect():
            try:
                output.append(process.stdout.read(limit + 1))
            except OSError:
                output.append(None)

        reader = threading.Thread(target=collect, daemon=True)
        reader.start()
        try:
            while reader.is_alive() or process.poll() is None:
                _check_stop(stopped)
                if time.monotonic() >= deadline:
                    raise VideoOutputError("Video verification timed out.")
                if output:
                    _require(output[0] is not None and len(output[0]) <= limit)
                time.sleep(0.04)
            _check_stop(stopped)
            _require(process.returncode == 0 and output and output[0] is not None
                     and len(output[0]) <= limit)
            return output[0]
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=3)
            reader.join(timeout=1)


def _mp4(path, size):
    """Reject incomplete boxes and renamed non-MP4 containers before decoding."""
    found = set()
    with path.open("rb") as f:
        for index in range(256):
            pos = f.tell()
            if pos == size:
                break
            header = f.read(8)
            _require(len(header) == 8)
            length = int.from_bytes(header[:4], "big")
            box = header[4:]
            if length == 1:
                extended = f.read(8)
                _require(len(extended) == 8)
                length = int.from_bytes(extended, "big")
            _require(f.tell() - pos <= length <= size - pos)
            if index == 0:
                _require(box == b"ftyp" and length >= f.tell() - pos + 8)
                _require(f.read(4) in (b"isom", b"iso2", b"iso4", b"iso5", b"iso6",
                                       b"mp41", b"mp42", b"avc1"))
            if box in (b"ftyp", b"moov"):
                _require(box not in found)
            found.add(box)
            f.seek(pos + length)
        _require(f.tell() == size and {b"moov", b"mdat"} <= found)


def _decode(path, *, width, height, fps, frames, ffprobe, ffmpeg, stopped):
    common = ["-v", "error", "-max_alloc", "67108864", "-threads", "1",
              "-max_pixels", str(MAX_PIXELS), "-protocol_whitelist", "file",
              "-codec_whitelist", "h264", "-f", "mov", "-enable_drefs", "0"]
    probe = _run(ffprobe, [
        *common, "-show_entries",
        "format=format_name,duration:stream=codec_type,codec_name,width,height,avg_frame_rate,duration,nb_frames",
        "-of", "json", "-i", str(path),
    ], limit=32768, timeout=15, stopped=stopped)
    try:
        report = json.loads(probe)
        streams = report["streams"]
        _require(type(streams) is list and len(streams) == 1)
        stream = streams[0]
        fmt = report["format"]
        _require("mp4" in fmt["format_name"].split(","))
        _require(stream["codec_type"] == "video" and stream["codec_name"] == "h264")
        _require((stream["width"], stream["height"]) == (width, height))
        _require(Fraction(stream["avg_frame_rate"]) == fps)
        _require(stream.get("nb_frames", str(frames)) == str(frames))
        duration = float(stream["duration"])
        for seconds in (duration, float(fmt["duration"])):
            _require(abs(seconds * fps - frames) <= 0.25)
    except (AttributeError, ValueError, KeyError, IndexError, TypeError, ArithmeticError):
        raise VideoOutputError("Missing or invalid video metadata.") from None

    # One raw gray pixel per decoded frame. Passthrough prevents a timestamp
    # gap from being filled with duplicate frames. Decode one extra to detect
    # content beyond the requested end even if the header claims otherwise.
    pixels = _run(ffmpeg, [
        "-nostdin", "-xerror", "-err_detect", "explode", "-filter_threads", "1",
        *common, "-i", str(path), "-map", "0:v:0", "-an", "-sn", "-dn",
        "-vf", "scale=1:1,format=gray", "-fps_mode", "passthrough",
        "-frames:v", str(frames + 1), "-threads:v", "1", "-f", "rawvideo", "pipe:1",
    ], limit=frames + 1, timeout=60, stopped=stopped)
    _require(len(pixels) == frames)
    return duration


def _hash_copy(path, expected, stopped, target=None):
    digest = hashlib.sha256()
    remaining = expected.st_size
    with path.open("rb") as f:
        if _identity(os.fstat(f.fileno())) != _identity(expected):
            raise VideoPending("The video changed before verification.")
        while remaining:
            _check_stop(stopped)
            data = f.read(min(_BLOCK, remaining))
            if not data:
                raise VideoPending("The video is still being written.")
            if target is not None:
                _require(target.write(data) == len(data))
            digest.update(data)
            remaining -= len(data)
        if f.read(1) or _identity(_info(path)) != _identity(expected):
            raise VideoPending("The video changed during verification.")
    return digest.hexdigest()


def _publish(stage, final):
    # On Windows rename refuses an existing target. On POSIX use link for
    # create-if-absent rather than a rename that would overwrite the winner.
    if os.name == "nt":
        os.rename(stage, final)
    else:
        os.link(stage, final, follow_symlinks=False)
        stage.unlink()


def deliver_video(*, source: Path, source_root: Path, destination: Path, job_id: str,
                  width: int, height: int, fps: int, frames: int,
                  ffmpeg: Path, ffprobe: Path, stopped: Callable[[], bool] = lambda: False) -> dict:
    """Copy a stable producer file once and return metadata only after full decode."""
    _check_stop(stopped)
    _require(type(job_id) is str and re.fullmatch("[0-9a-f]{32}", job_id))
    _require(all(type(v) is int for v in (width, height, fps, frames)))
    _require(0 < width <= 1920 and 0 < height <= 1920 and width * height <= MAX_PIXELS)
    _require(1 <= fps <= 60 and 2 <= frames <= 600)
    _local(source)
    _local(source_root)
    _local(destination)
    _require(source_root != destination and source.is_relative_to(source_root))
    _require(source.suffix.lower() == ".mp4" and not source.name.startswith("."))
    _require(not {".tmp", ".part", ".partial", ".download", ".crdownload"} &
             {suffix.lower() for suffix in source.suffixes})
    final = destination / (job_id + ".mp4")
    _require(final != source)
    stage = staged_id = None
    try:
        _info(source_root, folder=True)
        folder = _info(destination, folder=True)
        ffmpeg = _binary(ffmpeg, "ffmpeg")
        ffprobe = _binary(ffprobe, "ffprobe")
        try:
            original = _info(source)
        except (FileNotFoundError, PermissionError):
            raise VideoPending("The submitted video is not available yet.") from None
        if original.st_size == 0:
            raise VideoPending("The video output is empty.")
        _require(original.st_size <= MAX_BYTES)
        try:
            existing = _info(final)
        except FileNotFoundError:
            existing = None
        if existing:
            _require(existing.st_size == original.st_size)
            digest = _hash_copy(source, original, stopped)
            _require(_hash_copy(final, existing, stopped) == digest)
            candidate = final
            info = existing
        else:
            _require(shutil.disk_usage(destination).free >= original.st_size + 64 * _BLOCK)
            with tempfile.NamedTemporaryFile(
                    dir=destination, prefix=".freya-", suffix=".part", delete=False) as tmp:
                stage = Path(tmp.name)
                identity = os.fstat(tmp.fileno())
                staged_id = identity.st_dev, identity.st_ino
                digest = _hash_copy(source, original, stopped, tmp)
                tmp.flush()
                os.fsync(tmp.fileno())
            candidate = stage
            info = _info(candidate)
            _require((info.st_dev, info.st_ino) == staged_id)
        _require(info.st_size == original.st_size)
        _mp4(candidate, info.st_size)
        duration = _decode(candidate, width=width, height=height, fps=fps, frames=frames,
                           ffmpeg=ffmpeg, ffprobe=ffprobe, stopped=stopped)
        _require(_hash_copy(candidate, info, stopped) == digest)
        if _identity(_info(source)) != _identity(original):
            raise VideoPending("The producer changed its video during decoding.")
        here = _info(destination, folder=True)
        _require((here.st_dev, here.st_ino) == (folder.st_dev, folder.st_ino))
        _check_stop(stopped)
        if stage is not None:
            try:
                _publish(stage, final)
                stage = None
                _require(_identity(_info(final)) == _identity(info))
            except FileExistsError:
                # A concurrent job may already have published exactly these bytes.
                winner = _info(final)
                _require(winner.st_size == original.st_size
                         and _hash_copy(final, winner, stopped) == digest)
        return dict(filename=final.name, sha256=digest, size=original.st_size,
                    width=width, height=height, fps=fps, frames=frames, duration=duration)
    except VideoOutputError:
        raise
    except (OSError, subprocess.SubprocessError, RuntimeError):
        raise VideoOutputError("Local video delivery could not be completed.") from None
    finally:
        # Only remove this invocation's own incomplete copy.
        if stage is not None and staged_id is not None:
            try:
                abandoned = _info(stage)
                if (abandoned.st_dev, abandoned.st_ino) == staged_id:
                    stage.unlink()
            except FileNotFoundError:
                pass
