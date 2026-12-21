"""Small paired measurements on two generated local files. No device probes."""
from hashlib import sha256
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
import unittest

from freya.storage.page_reader import (PageReply, ReadDenied, ReplicaUnavailable,
    make_plan, read_pages, workload_identity)


FIRST, SECOND = ("d"*32,"e"*32)
PAGE = 4096
DATA = b"".join(bytes([n])*PAGE for n in range(16))
ORDER = tuple(i for offset in range(0,16,4)
              for _ in range(4) for i in range(offset,offset+4))
ANSWER = sha256(b"".join(bytes([i])*PAGE for i in ORDER)).hexdigest()


class FileTrials(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.files={FIRST:Path(temp.name)/"first",SECOND:Path(temp.name)/"second"}
        for path in self.files.values():
            path.write_bytes(DATA)

    def measure(self, cache, *, lost=False):
        plan=make_plan(DATA,generation=9,page_size=PAGE,replicas=(FIRST,SECOND),
                       cache_bytes=cache,timeout_ms=4000)
        retained=plan.identity()
        workload=workload_identity(plan, ORDER)
        handles={key:path.open("rb",buffering=0) for key,path in self.files.items()}
        try:
            def fetch(request):
                handle=handles[request.replica]
                if lost and request.replica==FIRST and request.index==6:
                    handle.close()
                    raise ReplicaUnavailable()
                handle.seek(request.index*PAGE)
                return PageReply(request,handle.read(PAGE))
            return read_pages(plan,ORDER,fetch=fetch,current=lambda:retained,
                              live=lambda:True,expected_workload=workload)
        finally:
            for handle in handles.values():
                handle.close()

    def test_paired_cache_trials_with_one_interruption(self):
        rows={0:[], 4*PAGE:[]}
        for trial in range(10):
            for budget in ((0,4*PAGE) if trial%2==0 else (4*PAGE,0)):
                result=self.measure(budget, lost=True)
                self.assertEqual(result.digest,ANSWER)
                self.assertEqual(result.bytes_read,64*PAGE)
                self.assertEqual(result.failovers,1)
                self.assertEqual(result.source_bytes,(16 if budget else 64)*PAGE)
                self.assertEqual(result.cache_hits,48 if budget else 0)
                self.assertEqual(result.peak_cache_bytes,budget)
                self.assertEqual(result.attempts,17 if budget else 65)
                rows[budget].append(result.elapsed_ns)
        for cache,times in rows.items():
            print(f"fixture cache_bytes={cache} samples={len(times)} "
                  f"min/median/max_ms={min(times)/1e6:.3f}/{median(times)/1e6:.3f}/{max(times)/1e6:.3f} "
                  f"source_bytes={(16 if cache else 64)*PAGE} logical_bytes={64*PAGE}")

    def test_corrupt_secondary_refused(self):
        self.files[SECOND].write_bytes(DATA[:6*PAGE]+b"?"*(10*PAGE))
        with self.assertRaises(ReadDenied):
            self.measure(4*PAGE,lost=True)

    def test_truncated_secondary_refused(self):
        self.files[SECOND].write_bytes(DATA[:6*PAGE+33])
        with self.assertRaises(ReadDenied):
            self.measure(4*PAGE,lost=True)

    def test_no_failure_and_one_switch_yield_same_digest(self):
        intact=self.measure(0)
        failover=self.measure(0,lost=True)
        self.assertEqual((intact.failovers,failover.failovers),(0,1))
        self.assertEqual(intact.digest,failover.digest)
        self.assertEqual(intact.workload,failover.workload)
        self.assertNotEqual(intact.run,failover.run)
