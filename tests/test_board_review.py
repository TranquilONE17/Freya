"""Read-only inventory evidence tests with generated inputs."""
from contextlib import contextmanager
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from freya.engineering.board_review import (
    ProjectPin, Observation, BoardDenied, inspect_board, board_digest,
)

BOARD = (b'(kicad_pcb (version 20260101) (net 2 "Never echo this") '
         b'(footprint "R" (pad "A" (net 2))) (segment (net 2)))')
NAME = "fixture.kicad_pcb"


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.files = {NAME:BOARD}
        self.after = self.files.copy()
        self.digest = board_digest(self.files)
        self.pin = ProjectPin("1"*32,"2"*32,"3"*32,1,"4"*64,self.digest)
        self.expected = self.pin.identity()
        self.record = Observation(self.expected,self.digest,self.digest,
                                  (1,1,1,1),"succeeded",0,"5"*64)
        self.witness = self.record.identity()
        self.allowed = True
        self.calls = 0

    @contextmanager
    def observe(self, pin):
        self.calls += 1
        yield self.files, self.after, self.record

    def read(self, **overrides):
        opts = dict(live=lambda:self.allowed, retained=lambda:self.witness,
                    current=lambda:self.expected, observe=self.observe)
        opts.update(overrides)
        return inspect_board(self.pin, **opts)

    def test_summary_excludes_board_and_component_text(self):
        summary = self.read()
        self.assertEqual(json.loads(summary.body()),dict(footprints=1,pads=1,nets=1,segments=1))
        self.assertNotIn(b"Never echo",summary.body())
        self.assertNotIn(NAME.encode(),summary.body())
        self.assertEqual(len(summary.evidence),64)
        self.assertEqual(self.calls,1)

    def test_wrong_tool_task_attempt_or_epoch_rejected_before_observation(self):
        original = self.pin
        for key,value in (("task","9"*32),("attempt","8"*32),("operation","7"*32),
                          ("tool","6"*64),("epoch",2),("project","5"*64)):
            with self.subTest(key=key), self.assertRaises(BoardDenied):
                self.pin=replace(original,**{key:value})
                self.read()
        self.assertEqual(self.calls,0)

    def test_outcome_or_effect_cannot_be_explained_away_by_matching_digest(self):
        original = self.record
        for field,value in (("outcome","cancelled"),("outcome","timeout"),
                            ("outcome","unknown"),("effects",1),("counts",(2,1,1,1)),
                            ("after","a"*64),("before","b"*64),("pin","c"*64)):
            self.record=replace(original,**{field:value})
            self.witness=self.record.identity()
            with self.subTest(field=field),self.assertRaises(BoardDenied):
                self.read()

    def test_untrusted_shapes_denied(self):
        for kw in (dict(effects=False),dict(counts=(True,1,1,1)),
                   dict(counts=[1,1,1,1]),dict(counts=(1,1,1,1,1)),
                   dict(audit=None),dict(audit="audit"),dict(outcome="ok")):
            with self.assertRaises(BoardDenied):
                replace(self.record,**kw).identity()

    def test_sidecar_and_filename_substitution(self):
        for files in ({},{NAME:BOARD,"autosave":b""},{"../"+NAME:BOARD},
                      {NAME.upper():BOARD},{NAME:bytearray(BOARD)}):
            self.after=files
            with self.assertRaises(BoardDenied):
                self.read()

    def test_grant_rechecked_after_observer(self):
        @contextmanager
        def observed(_):
            yield self.files,self.after,self.record
            self.allowed=False
        with self.assertRaises(BoardDenied):
            self.read(observe=observed)

    def test_witness_changes_under_lock(self):
        @contextmanager
        def observed(_):
            self.witness="9"*64
            yield self.files,self.after,self.record
        with self.assertRaises(BoardDenied):
            self.read(observe=observed)

    def test_missing_witness_stops_before_observation(self):
        self.witness=None
        with self.assertRaises(BoardDenied):
            self.read()
        self.assertEqual(self.calls,0)

    def test_malformed_fixture_with_matching_digests(self):
        self.files={NAME:BOARD.replace(b'(net 2)',b'(net 3)')}
        self.after=self.files.copy()
        h=board_digest(self.files)
        self.pin=replace(self.pin,project=h)
        self.expected=self.pin.identity()
        self.record=replace(self.record,pin=self.expected,before=h,after=h)
        self.witness=self.record.identity()
        with self.assertRaises(BoardDenied):
            self.read()

    def test_change_at_lock_exit(self):
        @contextmanager
        def observed(_):
            yield self.files,self.after,self.record
            self.after[NAME]=BOARD+b" "
        with self.assertRaises(BoardDenied):
            self.read(observe=observed)

    def test_redact_observer_failure(self):
        def broken(_):
            raise OSError("sensitive path")
        with self.assertRaises(BoardDenied) as error:
            self.read(observe=broken)
        self.assertNotIn("sensitive",str(error.exception))

    def test_access_must_be_literal_true(self):
        for value in (None,1,"granted",False):
            with self.assertRaises(BoardDenied):
                self.read(live=lambda:value)
        self.assertEqual(self.calls,0)

    def test_separate_disposable_copy_detects_edit_or_added_file(self):
        with TemporaryDirectory() as name:
            root=Path(name)
            original=root/"original"
            original.write_bytes(BOARD)
            work=root/"copy"
            work.mkdir()
            copy=work/NAME
            copy.write_bytes(original.read_bytes())
            def snapshot():
                return {f.name:f.read_bytes() for f in work.iterdir()}
            self.files=snapshot()
            self.after=snapshot()
            self.read()
            copy.write_bytes(BOARD.replace(b"Never",b"Other"))
            self.after=snapshot()
            with self.assertRaises(BoardDenied):
                self.read()
            copy.write_bytes(BOARD)
            (work/"autosave").write_bytes(b"changed")
            self.after=snapshot()
            with self.assertRaises(BoardDenied):
                self.read()
            self.assertEqual(sha256(original.read_bytes()).digest(),sha256(BOARD).digest())

    def test_suppression_during_failed_observation_is_denied(self):
        @contextmanager
        def suppress(_):
            try:
                yield self.files,{},self.record
            except BoardDenied:
                pass
        with self.assertRaises(BoardDenied):
            self.read(observe=suppress)
