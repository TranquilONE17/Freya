"""Integration checks using a disposable SQLite catalog."""
from contextlib import closing
import json
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

from freya.media.citation_display import (CitationDisplayClient,CitationDisplayHost,
                                          DisplayDenied,display_transcript)
from freya.media.citation_review import TranscriptReview
from freya.media.store import MediaStore


class NativeDisplayTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store=MediaStore(Path(tmp.name)/"synthetic-catalog.db")
        self.addCleanup(self.store.close)
        media=self.store.add_media("local","synthetic-display","Synthetic","audio","synthetic",
                                   duration=12,fingerprint="fixture",size=100,modified_ns=15)
        self.key=media["media_id"]
        self.rows=[(0.001,0.998,"Literal <tag>."),(1,2.002,"Synthetic sample.")]
        self.store.add_segments(self.key,self.rows,"synthetic-caption")
        self.live=True
        self.review=TranscriptReview(self.store,self.key,allowed=lambda k:self.live and k==self.key)
        self.request=dict(media_id=self.key,revision=self.review.revision,kind="verbatim",
                          segments=[dict(artifact_id="speech:"+str(r["id"]),
                                         start_ms=round(r["start"]*1000),
                                         end_ms=round(r["end"]*1000),text=r["text"])
                                    for r in self.store.segments(self.key)])
        self.shown=[]

    def test_native_display_wiring(self):
        before=self.store._connection.total_changes
        display_transcript(self.review,self.request,self.shown.append,live=lambda:self.live)
        self.assertEqual(self.shown[0].segments[0].text,self.rows[0][2])
        self.assertEqual(self.shown[0].trust,"untrusted-source")
        self.assertEqual(self.store._connection.total_changes,before)

    def intercepted(self,callback):
        binding="a"*64
        host=CitationDisplayHost(binding=binding,verify=self.review.verify,live=lambda:self.live)
        def exchange(raw):
            response=host.exchange(raw)
            callback(json.loads(raw)["action"])
            return response
        client=CitationDisplayClient(binding=binding,exchange=exchange,
                                     verify_now=self.review.verify,live=lambda:self.live)
        try:
            client.display(self.request,self.shown.append)
        finally:
            host.close()

    def test_exact_same_reimport_after_consume_denied(self):
        def replace(action):
            if action=="consume":
                with closing(MediaStore(self.store.path)) as writer:
                    writer.replace_transcript(self.key,self.rows,"synthetic-caption")
        with self.assertRaises(DisplayDenied):
            self.intercepted(replace)
        self.assertEqual(self.shown,[])

    def test_uncited_row_changed_before_consume_denied(self):
        self.request["segments"]=self.request["segments"][:1]
        def replace(action):
            if action=="prepare":
                self.store.replace_transcript(self.key,[self.rows[0],(1,2.002,"changed")],"synthetic-caption")
        with self.assertRaises(DisplayDenied):
            self.intercepted(replace)
        self.assertEqual(self.shown,[])

    def test_scope_revoked_after_reply_denied(self):
        def revoke(action):
            if action=="consume":
                self.live=False
        with self.assertRaises(DisplayDenied):
            self.intercepted(revoke)
        self.assertEqual(self.shown,[])

    def test_native_wrong_timestamps_denied(self):
        self.request["segments"][0]["start_ms"]+=1
        with self.assertRaises(DisplayDenied):
            display_transcript(self.review,self.request,self.shown.append,live=lambda:self.live)
        self.assertEqual(self.shown,[])


if __name__=="__main__":
    unittest.main()
