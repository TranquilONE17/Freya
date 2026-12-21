"""Studio snapshots under disposable profile roots only."""
import hashlib
import json
import os
from pathlib import Path
import re
from types import SimpleNamespace

import unittest
from contextlib import ExitStack
from tempfile import TemporaryDirectory
from unittest.mock import patch

from freya.image import studio_book as books
from freya.image.studio_book import Clip


def make_chat(tmp_path):
    folder = tmp_path / "profile"
    folder.mkdir()
    audit = SimpleNamespace(integrity_ok=True)
    return SimpleNamespace(profile=folder, plane=SimpleNamespace(audit=audit))


def snapshot(chat, book_id):
    return chat.profile / "studio-storyboards" / (book_id + ".json")


SCENE = Clip("Orchard after rain", 40)
CLIPS = (SCENE, Clip("Fade into twilight", 41, width=1280, height=720, frames=81,
                     image="approved.png", image_sha256="a" * 64))


class OfflineTests(unittest.TestCase):
    def test_no_read_side_effects_and_reopen_without_images_or_grants(self):
        tmp_path = Path(self.enterContext(TemporaryDirectory())).resolve()
        chat = make_chat(tmp_path)
        self.assertTrue(books.listing(chat) == [])
        with self.assertRaises(ValueError):
            books.load(chat, "b" * 32)
        self.assertTrue(not list(chat.profile.iterdir()))
        identifier = books.save(chat, "  Orchard at dusk  ", CLIPS)
        self.assertTrue(re.fullmatch("[a-f0-9]{32}", identifier))
        reopened = SimpleNamespace(profile=chat.profile, plane=chat.plane)
        self.assertTrue(books.listing(reopened) == [(identifier, "Orchard at dusk")])
        self.assertTrue(books.load(reopened, identifier) == ("Orchard at dusk", CLIPS))
        record = json.loads(snapshot(chat, identifier).read_text(encoding="utf-8"))
        self.assertTrue(set(record) == {"version", "id", "title", "clips", "checksum"})
        self.assertTrue(set(record["clips"][1]) == {"prompt", "seed", "width", "height", "frames",
                                          "fps", "image", "image_sha256"})
        self.assertTrue(not (chat.profile / "approved.png").exists())

    def test_snapshots_are_new_immutable_and_profile_scoped(self):
        tmp_path = Path(self.enterContext(TemporaryDirectory())).resolve()
        chat = make_chat(tmp_path)
        first = books.save(chat, "Original", (SCENE,))
        file = snapshot(chat, first)
        original = file.read_bytes()
        os.utime(file, (1_700_000_000, 1_700_000_000))
        second = books.save(chat, "Revision", CLIPS)
        self.assertTrue(second != first)
        self.assertTrue(books.listing(chat) == [(second, "Revision"), (first, "Original")])
        self.enterContext(patch.object(books, "uuid4", lambda: SimpleNamespace(hex=first)))
        with self.assertRaises(RuntimeError):
            books.save(chat, "Overwrite", CLIPS)
        self.assertTrue(file.read_bytes() == original)
        other = tmp_path / "another"
        other.mkdir()
        chat.profile = other
        self.assertTrue(books.listing(chat) == [])
        with self.assertRaises(ValueError):
            books.load(chat, first)

    def test_sixty_four_ordered_clips_including_full_utf8(self):
        tmp_path = Path(self.enterContext(TemporaryDirectory())).resolve()
        chat = make_chat(tmp_path)
        clips = tuple(Clip("\U0001f331" * 2048, n) for n in range(64))
        identifier = books.save(chat, "Evening", clips)
        self.assertTrue(books.load(chat, identifier) == ("Evening", clips))

    def test_only_supported_clip_tuples(self):
        for bad in [(), (SCENE,) * 65, [SCENE], (dict(prompt='x', seed=0),)]:
            with self.subTest(case=(bad)), ExitStack() as stack:
                tmp_path = Path(stack.enter_context(TemporaryDirectory())).resolve()
                chat = make_chat(tmp_path)
                with self.assertRaises(ValueError):
                    books.save(chat, "Invalid", bad)
                self.assertTrue(not list(chat.profile.iterdir()))

    def test_title_validation_before_write(self):
        for title in ['', '   ', 'x' * 101, 'two\nlines', 'hidden\u202econtrol']:
            with self.subTest(case=(title)), ExitStack() as stack:
                tmp_path = Path(stack.enter_context(TemporaryDirectory())).resolve()
                chat = make_chat(tmp_path)
                with self.assertRaises(ValueError):
                    books.save(chat, title, CLIPS)
                self.assertTrue(not list(chat.profile.iterdir()))

    def test_likely_credentials_rejected_without_echo(self):
        for text in ['API_KEY=example', 'Bearer only-for-testing', 'passcode is 123456', 'https://fixture:example@invalid.test', 'password: fixture', 'access_token = fixture', 'ｐａｓｓｗｏｒｄ=fixture', '-----BEGIN PRIVATE KEY-----']:
            with self.subTest(case=(text)), ExitStack() as stack:
                tmp_path = Path(stack.enter_context(TemporaryDirectory())).resolve()
                chat = make_chat(tmp_path)
                for title, clips in [(text, CLIPS), ("Draft", (Clip(text, 0),))]:
                    with self.assertRaises(ValueError) as exc:
                        books.save(chat, title, clips)
                    self.assertTrue(text not in str(exc.exception))
                self.assertTrue(not list(chat.profile.iterdir()))

    def test_integrity_required_even_for_listing(self):
        for bad in [None, 'false', False, 1]:
            with self.subTest(case=(bad)), ExitStack() as stack:
                tmp_path = Path(stack.enter_context(TemporaryDirectory())).resolve()
                chat = make_chat(tmp_path)
                identifier = books.save(chat, "Draft", CLIPS)
                chat.plane.audit.integrity_ok = bad
                with self.assertRaises(RuntimeError):
                    books.listing(chat)
                with self.assertRaises(RuntimeError):
                    books.load(chat, identifier)
                with self.assertRaises(RuntimeError):
                    books.save(chat, "Another", CLIPS)

    def test_reject_traversal_links_truncation_oversize_and_moved_ids(self):
        tmp_path = Path(self.enterContext(TemporaryDirectory())).resolve()
        chat = make_chat(tmp_path)
        first = books.save(chat, "Original", CLIPS)
        good = snapshot(chat, first)
        damaged_id = "f" * 32
        damaged = snapshot(chat, damaged_id)
        for invalid in ("../" + first, first + ".json", "A" * 32, r"C:\elsewhere", None):
            with self.assertRaises(ValueError):
                books.load(chat, invalid)
        for data in (b"", b"{}", b"{", b" " * (books._MAX_BYTES + 1), good.read_bytes()):
            damaged.write_bytes(data)
            with self.assertRaises(ValueError):
                books.load(chat, damaged_id)
            self.assertTrue(books.listing(chat) == [(first, "Original")])
        # A single linked file must never be promoted into a trusted snapshot.
        alias = good.with_suffix(".alias")
        try:
            os.link(good, alias)
        except OSError:
            self.skipTest("Fixture filesystem does not support hardlinks.")
        with self.assertRaises(ValueError):
            books.load(chat, first)
        self.assertTrue(books.listing(chat) == [])

    def test_revalidate_loaded_clip_even_when_checksum_is_recomputed(self):
        tmp_path = Path(self.enterContext(TemporaryDirectory())).resolve()
        chat = make_chat(tmp_path)
        identifier = books.save(chat, "Initial", CLIPS)
        path = snapshot(chat, identifier)
        original = path.read_bytes()

        def canonical(obj):
            return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                              separators=(",", ":")).encode("utf-8")

        for patch in ({"prompt": "Bearer example"}, {"seed": False}, {"frames": 50},
                      {"grant": True}, {"image": "../ref.png", "image_sha256": "a" * 64}):
            record = json.loads(original)
            record.pop("checksum")
            record["clips"][0].update(patch)
            record["checksum"] = hashlib.sha256(canonical(record)).hexdigest()
            path.write_bytes(canonical(record))
            self.assertTrue(books.listing(chat) == [])
            with self.assertRaises(ValueError):
                books.load(chat, identifier)
        path.write_bytes(original.replace(b'"version":1', b'"version":1,"version":1'))
        with self.assertRaises(ValueError):
            books.load(chat, identifier)

    def test_directory_redirect_is_never_followed(self):
        tmp_path = Path(self.enterContext(TemporaryDirectory())).resolve()
        chat = make_chat(tmp_path)
        outside = tmp_path / "outside"
        outside.mkdir()
        try:
            (chat.profile / "studio-storyboards").symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("Fixture filesystem disallows creating a directory symlink.")
        with self.assertRaises(RuntimeError):
            books.listing(chat)
        with self.assertRaises(RuntimeError):
            books.save(chat, "Redirect", CLIPS)
        self.assertTrue(not list(outside.iterdir()))
