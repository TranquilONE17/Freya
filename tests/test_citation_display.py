"""Protocol test double backed by a real disposable SQLite catalog.

Not the native MediaStore or broker. Integration tests are separate.
"""
import json
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest

from freya.media.citation_display import (
    CitationDisplayClient, CitationDisplayHost, DisplayDenied, VERSION, _wire,
)


class Catalog:
    def __init__(self,path):
        self.db=sqlite3.connect(path)
        self.db.execute("CREATE TABLE source(id TEXT PRIMARY KEY, revision TEXT NOT NULL)")
        self.db.execute("CREATE TABLE caption(id INTEGER PRIMARY KEY, start_ms INT, end_ms INT, text TEXT)")
        self.key="a"*32
        self.revision="b"*64
        self.db.execute("INSERT INTO source VALUES(?,?)",(self.key,self.revision))
        self.db.executemany("INSERT INTO caption VALUES(?,?,?,?)",
                            [(1,0,123,"Synthetic <b>literal</b>."),(2,125,250,"Gauge: 20 °C.")])
        self.db.commit()
        self.pin=self.db.total_changes
        self.calls=0

    def proposal(self):
        return dict(media_id=self.key,revision=self.revision,kind="verbatim",segments=[
            dict(artifact_id=f"speech:{i}", start_ms=a,end_ms=b,text=t)
            for i,a,b,t in self.db.execute("SELECT * FROM caption ORDER BY id")])

    def verify(self,request):
        self.calls+=1
        if self.db.total_changes!=self.pin or self.proposal()!=request:
            raise PermissionError("test fixture mismatch")
        return SimpleNamespace(media_id=self.key,revision=self.revision,kind="verbatim",
                               evidence="speech",trust="untrusted-source",
                               segments=tuple(SimpleNamespace(**x) for x in request["segments"]))

    def modify(self, *, same=False):
        self.db.execute("UPDATE caption SET text=? WHERE id=2",
                        ("Gauge: 20 °C." if same else "Updated.",))
        self.db.commit()


class DisplayTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.catalog=Catalog(Path(self.tmp.name)/"synthetic.db")
        self.addCleanup(self.catalog.db.close)
        self.proposal=self.catalog.proposal()
        self.allowed=True
        self.now=0.0
        self.binding="c"*64
        self.host=CitationDisplayHost(binding=self.binding,verify=self.catalog.verify,
                                      live=lambda:self.allowed,clock=lambda:self.now)
        self.shown=[]
        self.rounds=[]

    def client(self, intercept=None, *, binding=None, verify_now=None):
        def exchange(raw):
            request=json.loads(raw)
            self.rounds.append(request["action"])
            if intercept:
                return intercept(raw,request)
            return self.host.exchange(raw)
        return CitationDisplayClient(binding=binding or self.binding,exchange=exchange,
                                     verify_now=verify_now or self.catalog.verify,
                                     live=lambda:self.allowed,clock=lambda:self.now)

    def deny(self, client, proposal=None):
        with self.assertRaisesRegex(DisplayDenied,"^Quotation display unavailable\\.$"):
            client.display(self.proposal if proposal is None else proposal,self.shown.append)
        self.assertEqual(self.shown,[])

    def test_exact_display_and_no_text_in_preview(self):
        def inspect(raw,request):
            response=self.host.exchange(raw)
            if request["action"]=="prepare":
                self.assertNotIn(b"quote",response)
                self.assertNotIn(b"Synthetic",response)
            return response
        c=self.client(inspect)
        self.assertIsNone(c.display(self.proposal,self.shown.append))
        self.assertEqual(self.rounds,["prepare","consume"])
        self.assertEqual(self.catalog.calls,3)
        self.assertEqual(len(self.shown),1)
        q=self.shown[0]
        self.assertEqual(q.trust,"untrusted-source")
        self.assertEqual(q.segments[0].text,"Synthetic <b>literal</b>.")
        self.assertNotIn("Synthetic",repr(q))
        self.assertEqual(self.catalog.db.total_changes,self.catalog.pin)
        with self.assertRaises(DisplayDenied):
            c.display(self.proposal,self.shown.append)
        self.assertEqual(len(self.shown),1)

    def test_change_between_preview_and_consume(self):
        def intercept(raw,request):
            reply=self.host.exchange(raw)
            if request["action"]=="prepare":
                self.catalog.modify()
            return reply
        self.deny(self.client(intercept))

    def test_change_after_consume_reply_before_display(self):
        for same in (True,False):
            with self.subTest(same=same):
                # Rebuild the disposable connection's retained pin for each case.
                self.catalog.pin=self.catalog.db.total_changes
                self.proposal=self.catalog.proposal()
                self.host=CitationDisplayHost(binding=self.binding,verify=self.catalog.verify,
                                              live=lambda:self.allowed,clock=lambda:self.now)
                def intercept(raw,request):
                    reply=self.host.exchange(raw)
                    if request["action"]=="consume":
                        self.catalog.modify(same=same)
                    return reply
                self.deny(self.client(intercept))

    def test_revoked_after_reply(self):
        def intercept(raw,request):
            reply=self.host.exchange(raw)
            if request["action"]=="consume":
                self.allowed=False
            return reply
        self.deny(self.client(intercept))

    def test_expired_before_consume(self):
        def intercept(raw,request):
            reply=self.host.exchange(raw)
            if request["action"]=="prepare":
                self.now=15
            return reply
        self.deny(self.client(intercept))

    def test_clock_regression_denied(self):
        def intercept(raw,request):
            reply=self.host.exchange(raw)
            if request["action"]=="prepare":
                self.now=-1
            return reply
        self.deny(self.client(intercept))

    def test_wrong_session_binding(self):
        self.deny(self.client(binding="d"*64))
        self.assertEqual(self.catalog.calls,0)

    def test_version_mismatch(self):
        def intercept(raw,request):
            value=json.loads(self.host.exchange(raw))
            value["version"]="future"
            return _wire(value)
        self.deny(self.client(intercept))

    def test_malformed_quote_shapes(self):
        for change in ({"kind":"summary"},{"extra":True},{"revision":"0"*64},
                       {"segments":[]},{"segments":list(reversed(self.proposal["segments"]))},
                       {"segments":[dict(self.proposal["segments"][0],start_ms=True)]},
                       {"segments":[dict(self.proposal["segments"][0],text="bad\u202e")]},
                       {"segments":[dict(self.proposal["segments"][0],text="bad\x1b")]},
                       {"segments":[dict(self.proposal["segments"][0],end_ms=122)]}):
            with self.subTest(change=change):
                self.host=CitationDisplayHost(binding=self.binding,verify=self.catalog.verify,
                                              live=lambda:self.allowed,clock=lambda:self.now)
                self.deny(self.client(),dict(self.proposal,**change))

    def test_reply_tampering_each_bound_field(self):
        for field,value in (("ticket","d"*64),("binding","d"*64),("nonce","d"*32),
                            ("commitment","d"*64),("trust","verified"),("evidence","inference"),
                            ("quote",dict(self.proposal,segments=self.proposal["segments"][:1])),
                            ("debug","extra")):
            with self.subTest(field=field):
                self.host=CitationDisplayHost(binding=self.binding,verify=self.catalog.verify,
                                              live=lambda:self.allowed,clock=lambda:self.now)
                def intercept(raw,request):
                    reply=json.loads(self.host.exchange(raw))
                    if request["action"]=="consume":
                        reply[field]=value
                    return _wire(reply)
                self.deny(self.client(intercept))

    def test_noncanonical_and_duplicate_keys(self):
        for raw in (b"{}",b'{"version":"x","version":"y"}',b'\xff',b' '*262145):
            with self.subTest(raw_len=len(raw)):
                host=CitationDisplayHost(binding=self.binding,verify=self.catalog.verify,
                                         live=lambda:self.allowed)
                with self.assertRaises(DisplayDenied):
                    host.exchange(raw)

    def test_forged_receipt_or_retry_poison(self):
        request=dict(version=VERSION,binding=self.binding,nonce="c"*32,action="prepare",
                     quote=self.proposal)
        prepared=json.loads(self.host.exchange(_wire(request)))
        consume=dict(version=VERSION,binding=self.binding,nonce=request["nonce"],
                     action="consume",ticket="f"*64,commitment=prepared["commitment"])
        with self.assertRaises(DisplayDenied):
            self.host.exchange(_wire(consume))
        consume["ticket"]=prepared["ticket"]
        with self.assertRaises(DisplayDenied):
            self.host.exchange(_wire(consume))

    def test_close_discards_pending_preview(self):
        request=dict(version=VERSION,binding=self.binding,nonce="e"*32,action="prepare",
                     quote=self.proposal)
        receipt=json.loads(self.host.exchange(_wire(request)))
        self.host.close()
        self.assertIsNone(self.host._offer)
        receipt["action"]="consume"
        with self.assertRaises(DisplayDenied):
            self.host.exchange(_wire(receipt))

    def test_successful_consume_cannot_repeat(self):
        request=dict(version=VERSION,binding=self.binding,nonce="e"*32,action="prepare",
                     quote=self.proposal)
        receipt=json.loads(self.host.exchange(_wire(request)))
        del receipt["action"]
        consume=_wire(dict(receipt,action="consume"))
        self.host.exchange(consume)
        with self.assertRaises(DisplayDenied):
            self.host.exchange(consume)

    def test_final_application_gate_cannot_leave_stale_quote(self):
        count=[]
        def live():
            count.append(1)
            if len(count)==3:
                self.catalog.modify(same=True)
            return True
        c=CitationDisplayClient(binding=self.binding,exchange=self.host.exchange,
                                verify_now=self.catalog.verify,live=live,clock=lambda:self.now)
        self.deny(c)
        self.assertEqual(len(count),3)

    def test_callback_output_mismatch(self):
        def bad(q):
            answer=self.catalog.verify(q)
            answer.segments[0].text="injected"
            return answer
        self.deny(self.client(verify_now=bad))

    def test_caller_mutation_after_snapshot_has_no_effect(self):
        def intercept(raw,request):
            reply=self.host.exchange(raw)
            if request["action"]=="prepare":
                self.proposal["segments"][0]["text"]="fabricated"
            return reply
        self.client(intercept).display(self.proposal,self.shown.append)
        self.assertEqual(self.shown[0].segments[0].text,"Synthetic <b>literal</b>.")

    def test_failure_of_final_verifier_no_display(self):
        def fail(_):
            raise RuntimeError("untrusted diagnostic")
        self.deny(self.client(verify_now=fail))

    def test_renderer_failure_no_automatic_retry(self):
        n=[]
        def fail(_):
            n.append(1)
            raise RuntimeError("fixture")
        c=self.client()
        for _ in range(2):
            with self.assertRaises(DisplayDenied):
                c.display(self.proposal,fail)
        self.assertEqual(n,[1])


if __name__=="__main__":
    unittest.main()
