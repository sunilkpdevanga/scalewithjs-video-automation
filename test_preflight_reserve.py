import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from preflight_reserve import prepare,REJECTED,MAX_CANDIDATES,TOTAL_SECONDS

class ReserveTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.original=os.getcwd()
        os.chdir(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(os.chdir,self.original)
        self.env=patch.dict(os.environ,{"CATALOG_AUTHORED_ONLY":"true"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.slot="2026-12-28-08"
        self.ids=["cat-0000001","cat-0000002","cat-0000003","cat-0000004"]
        self.write_candidate(self.ids[1])

    def write_candidate(self,cid):
        Path("candidate.json").write_text(json.dumps(dict(catalog_id=cid,
            slot=self.slot,narration_source="authored_catalog",topic_source="catalog_random")))

    def test_retry_only_rejected_candidate_and_preserve_identity(self):
        seen=[]
        def generate(slot,excluded,mode):
            self.assertEqual(slot,self.slot)
            self.assertEqual(mode,"random")
            self.assertEqual(excluded,[self.ids[0],self.ids[1]])
            self.write_candidate(self.ids[2])
        def run(seconds):
            self.assertLessEqual(seconds,720)
            cid=json.loads(Path("candidate.json").read_text())["catalog_id"]
            seen.append(cid)
            out=Path("output");out.mkdir()
            if len(seen)==1:
                (out/"semantic-preview.json").write_text("[]")
                return REJECTED
            (out/"prepared-state.json").write_text(json.dumps(dict(topic=dict(catalog_id=cid,slot=self.slot))))
            return 0
        status,candidate=prepare(self.slot,[self.ids[0]],run=run,generate=generate,eligible=lambda:True)
        self.assertEqual(status,0)
        self.assertEqual(candidate["catalog_id"],self.ids[2])
        self.assertEqual(seen,self.ids[1:3])
        self.assertTrue((Path("rejected-preflights")/self.ids[1]/"semantic-preview.json").exists())

    def test_technical_error_is_not_swallowed(self):
        status,candidate=prepare(self.slot,[self.ids[0]],run=lambda _:1,
            generate=lambda *a,**k:self.fail("Technical error must not be retried"),eligible=lambda:True)
        self.assertEqual((status,candidate),(1,None))

    def test_timeout_uses_remaining_pool_and_excludes_failed_topic(self):
        now=[0]
        limits=[]
        def run(seconds):
            limits.append(seconds)
            now[0]+=seconds
            return 124
        def generate(slot,excluded,mode):
            self.assertIn(self.ids[1],excluded)
            self.write_candidate(self.ids[2])
        result=prepare(self.slot,[self.ids[0]],run=run,generate=generate,
                       clock=lambda:now[0],eligible=lambda:True)
        self.assertEqual(result,(REJECTED,None))
        self.assertEqual(limits,[720,465])

    def test_program_error_stops_immediately(self):
        self.assertEqual(prepare(self.slot,[],run=lambda _:1,eligible=lambda:True,
            generate=lambda *a,**k:self.fail("unexpected retry")),(1,None))

    def test_exhaustion_is_bounded(self):
        tried=[]
        def run(seconds):
            tried.append(json.loads(Path("candidate.json").read_text())["catalog_id"])
            return REJECTED
        def generate(slot,excluded,mode):
            self.write_candidate(next(cid for cid in self.ids if cid not in excluded))
        status,candidate=prepare(self.slot,[self.ids[0]],run=run,generate=generate,eligible=lambda:True)
        self.assertEqual((status,candidate),(REJECTED,None))
        self.assertEqual(len(tried),MAX_CANDIDATES)
        self.assertEqual(len(set(tried)),MAX_CANDIDATES)

    def test_deadline_prevents_another_render(self):
        times=[0]
        def run(seconds):
            times[0]=TOTAL_SECONDS
            return REJECTED
        status,candidate=prepare(self.slot,[self.ids[0]],run=run,clock=lambda:times[0],
            generate=lambda *a,**k:self.fail("Out of budget"),eligible=lambda:True)
        self.assertEqual((status,candidate),(REJECTED,None))

    def test_repeated_or_mismatched_candidate_fails_closed(self):
        self.write_candidate(self.ids[0])
        with self.assertRaisesRegex(ValueError,"repeated"):
            prepare(self.slot,[self.ids[0]],run=lambda _:self.fail("Rejected ID rendered"),
                generate=lambda *a,**k:None,eligible=lambda:True)

if __name__=="__main__":unittest.main()
