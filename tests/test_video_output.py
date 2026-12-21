"""Disposable offline checks. Never start the real decoders or ComfyUI."""
import hashlib
import io
import json
from pathlib import Path
from types import SimpleNamespace

import unittest
from contextlib import ExitStack
from tempfile import TemporaryDirectory
from unittest.mock import patch

from freya.image import video_output as video


def _box(tag, body):
    return (8 + len(body)).to_bytes(4, "big") + tag + body


def _clip(data=b"frames"):
    return (_box(b"ftyp", b"isom\0\0\0\0") + _box(b"mdat", data)
            + _box(b"moov", b"index"))


def make_draft(self, tmp_path, stack):
    source_root = tmp_path / "outputs"
    folder = source_root / "freya"
    folder.mkdir(parents=True)
    dest = tmp_path / "clips"
    dest.mkdir()
    job_id = "ab" * 16
    source = folder / f"wan_{job_id}_00001_.mp4"
    source.write_bytes(_clip())
    duration = "2.041667"
    stream = dict(codec_type="video", codec_name="h264", width=640, height=384,
                  duration=duration, avg_frame_rate="24/1", nb_frames="49")
    report = {"streams": [stream], "format": dict(format_name="mov,mp4", duration=duration)}
    calls = []
    options = dict(source=source, source_root=source_root, destination=dest,
                   job_id=job_id, width=640, height=384, fps=24, frames=49,
                   ffmpeg=tmp_path / "ffmpeg.exe", ffprobe=tmp_path / "ffprobe.exe")
    state = SimpleNamespace(options=options, source=source, dest=dest,
                            final=dest / (job_id + ".mp4"), report=report,
                            stream=stream, frames=bytes(range(49)), calls=calls)

    def fake(binary, args, *, limit, timeout, stopped):
        calls.append((binary, args))
        self.assertTrue(args[args.index("-protocol_whitelist") + 1] == "file")
        self.assertTrue(args[args.index("-enable_drefs") + 1] == "0")
        self.assertTrue(Path(args[args.index("-i") + 1]).parent == dest)
        if binary == options["ffprobe"]:
            return json.dumps(report).encode()
        self.assertTrue(binary == options["ffmpeg"] and "-xerror" in args)
        self.assertTrue(args[args.index("-frames:v") + 1] == "50")
        self.assertTrue(args[args.index("-fps_mode") + 1] == "passthrough")
        self.assertTrue(args[-1] == "pipe:1" and limit == 50)
        return state.frames

    stack.enter_context(patch.object(video, "_binary", lambda path, name: path))
    stack.enter_context(patch.object(video, "_run", fake))
    return state


class OfflineTests(unittest.TestCase):
    def test_publish_only_after_decoding_and_recover_pre_receipt_crash(self):
        stack = self.enterContext(ExitStack())
        tmp_path = Path(self.enterContext(TemporaryDirectory())).resolve()
        draft = make_draft(self, tmp_path, stack)
        result = video.deliver_video(**draft.options)
        self.assertTrue(result == dict(filename=draft.final.name, sha256=hashlib.sha256(_clip()).hexdigest(),
                              size=len(_clip()), width=640, height=384, fps=24, frames=49,
                              duration=2.041667))
        self.assertTrue(len(draft.calls) == 2)
        info = draft.final.stat()
        self.assertTrue(result == video.deliver_video(**draft.options))
        self.assertTrue(draft.final.stat().st_ino == info.st_ino)
        self.assertTrue(draft.final.stat().st_mtime_ns == info.st_mtime_ns)
        self.assertTrue(draft.source.read_bytes() == draft.final.read_bytes() == _clip())
        self.assertTrue(list(draft.dest.iterdir()) == [draft.final])

    def test_conflict_is_never_overwritten(self):
        stack = self.enterContext(ExitStack())
        tmp_path = Path(self.enterContext(TemporaryDirectory())).resolve()
        draft = make_draft(self, tmp_path, stack)
        draft.final.write_bytes(_clip(b"second"))
        with self.assertRaises(video.VideoOutputError):
            video.deliver_video(**draft.options)
        self.assertTrue(draft.final.read_bytes() == _clip(b"second"))
        self.assertTrue(not draft.calls)

    def test_concurrent_publish_reuses_only_identical_bytes(self):
        for same in [True, False]:
            with self.subTest(case=(same)), ExitStack() as stack:
                tmp_path = Path(stack.enter_context(TemporaryDirectory())).resolve()
                draft = make_draft(self, tmp_path, stack)
                publish = video._publish
                winner = _clip() if same else _clip(b"second")

                def race(stage, final):
                    final.write_bytes(winner)
                    publish(stage, final)

                stack.enter_context(patch.object(video, "_publish", race))
                if same:
                    self.assertTrue(video.deliver_video(**draft.options)["filename"] == draft.final.name)
                else:
                    with self.assertRaises(video.VideoOutputError):
                        video.deliver_video(**draft.options)
                self.assertTrue(draft.final.read_bytes() == winner)
                self.assertTrue(list(draft.dest.iterdir()) == [draft.final])

    def test_producer_or_priority_change_keeps_job_unpublished(self):
        for change in ['missing', 'empty', 'growing', 'cancel']:
            with self.subTest(case=(change)), ExitStack() as stack:
                tmp_path = Path(stack.enter_context(TemporaryDirectory())).resolve()
                draft = make_draft(self, tmp_path, stack)
                expected = video.VideoPending
                if change == "missing":
                    draft.source.unlink()
                elif change == "empty":
                    draft.source.write_bytes(b"")
                elif change == "growing":
                    def mutate(*args, **kwargs):
                        draft.source.write_bytes(_clip(b"updated"))
                        return 49 / 24
                    stack.enter_context(patch.object(video, "_decode", mutate))
                else:
                    expected = video.VideoStopped
                    draft.options["stopped"] = lambda: bool(draft.calls)
                with self.assertRaises(expected):
                    video.deliver_video(**draft.options)
                self.assertTrue(not list(draft.dest.iterdir()))

    def test_incomplete_or_wrong_container_never_starts_decoder(self):
        for data in [b'unknown', _clip()[:-1], _clip() + b'trailing', _box(b'ftyp', b'isom0000') + _box(b'mdat', b'ok'), _clip().replace(b'isom', b'qt  ')]:
            with self.subTest(case=(data)), ExitStack() as stack:
                tmp_path = Path(stack.enter_context(TemporaryDirectory())).resolve()
                draft = make_draft(self, tmp_path, stack)
                draft.source.write_bytes(data)
                with self.assertRaises(video.VideoOutputError):
                    video.deliver_video(**draft.options)
                self.assertTrue(not draft.calls and not list(draft.dest.iterdir()))

    def test_wrong_stream_rejected(self):
        for field,value in [('codec_type', 'audio'), ('codec_name', 'vp9'), ('width', 320), ('height', 720), ('avg_frame_rate', '24000/1001'), ('avg_frame_rate', '0/0'), ('duration', 'nan'), ('duration', '1.5'), ('nb_frames', '48')]:
            with self.subTest(case=(field,value)), ExitStack() as stack:
                tmp_path = Path(stack.enter_context(TemporaryDirectory())).resolve()
                draft = make_draft(self, tmp_path, stack)
                draft.stream[field] = value
                with self.assertRaises(video.VideoOutputError):
                    video.deliver_video(**draft.options)
                self.assertTrue(not list(draft.dest.iterdir()))

    def test_decode_must_match_expected_frames_and_timeline(self):
        for problem in ['extra-track', 'container-duration', 'short', 'long']:
            with self.subTest(case=(problem)), ExitStack() as stack:
                tmp_path = Path(stack.enter_context(TemporaryDirectory())).resolve()
                draft = make_draft(self, tmp_path, stack)
                if problem == "extra-track":
                    draft.report["streams"].append({"codec_type": "audio"})
                elif problem == "container-duration":
                    draft.report["format"]["duration"] = "3"
                else:
                    draft.frames = bytes(48 if problem == "short" else 50)
                with self.assertRaises(video.VideoOutputError):
                    video.deliver_video(**draft.options)
                self.assertTrue(not list(draft.dest.iterdir()))

    def test_unsafe_request_never_runs_decoder(self):
        for field,value in [('job_id', '../another'), ('job_id', 'c' * 31), ('fps', True), ('width', 8192), ('height', -1), ('frames', 0), ('frames', 601), ('source', Path('relative.mp4'))]:
            with self.subTest(case=(field,value)), ExitStack() as stack:
                tmp_path = Path(stack.enter_context(TemporaryDirectory())).resolve()
                draft = make_draft(self, tmp_path, stack)
                draft.options[field] = value
                with self.assertRaises(video.VideoOutputError):
                    video.deliver_video(**draft.options)
                self.assertTrue(not list(draft.dest.iterdir()) and not draft.calls)

    def test_outside_source_and_partial_names_are_denied(self):
        stack = self.enterContext(ExitStack())
        tmp_path = Path(self.enterContext(TemporaryDirectory())).resolve()
        draft = make_draft(self, tmp_path, stack)
        for file in (tmp_path / "outside.mp4", draft.source.with_name("clip.part.mp4")):
            file.write_bytes(_clip())
            with self.assertRaises(video.VideoOutputError):
                video.deliver_video(**{**draft.options, "source": file})
        self.assertTrue(not draft.calls and not list(draft.dest.iterdir()))

    def test_decoder_path_never_searches_environment(self):
        stack = self.enterContext(ExitStack())
        tmp_path = Path(self.enterContext(TemporaryDirectory())).resolve()
        with self.assertRaises(video.VideoOutputError):
            video._binary(Path("ffprobe"), "ffprobe")
        with self.assertRaises(video.VideoOutputError):
            video._binary(tmp_path / "different.exe", "ffprobe")

    def test_decoder_failures_are_bounded_and_stop_only_the_owned_child(self):
        for case in ['cancel', 'limit', 'timeout', 'nonzero']:
            with self.subTest(case=(case)), ExitStack() as stack:
                tmp_path = Path(stack.enter_context(TemporaryDirectory())).resolve()
                check = self.assertTrue
                class Process:
                    def __init__(self, command, **kwargs):
                        check(command == [str(tmp_path / "ffmpeg.exe"), "-nostdin"])
                        check("PATH" not in kwargs["env"])
                        self.stdout = io.BytesIO(b"abc" if case == "limit" else b"")
                        self.returncode = 2 if case == "nonzero" else None
                        children.append(self)

                    def __enter__(self):
                        return self

                    def __exit__(self, *_):
                        self.stdout.close()

                    def poll(self):
                        return self.returncode

                    def kill(self):
                        self.returncode = -1

                    def wait(self, timeout):
                        return self.returncode

                children = []
                stack.enter_context(patch.object(video.subprocess, "Popen", Process))
                expected = video.VideoStopped if case == "cancel" else video.VideoOutputError
                with self.assertRaises(expected):
                    video._run(tmp_path / "ffmpeg.exe", ["-nostdin"], limit=2,
                               timeout=0 if case == "timeout" else 2,
                               stopped=lambda: bool(children) and case == "cancel")
                self.assertTrue(len(children) == 1)
                self.assertTrue(children[0].returncode == (2 if case == "nonzero" else -1))
