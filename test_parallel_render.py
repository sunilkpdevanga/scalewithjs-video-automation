import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from parallel_render import configuration,digest,frame_paths,merge,has_world


class DistributedRenderTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.out=self.root/"output"
        self.out.mkdir()
        self.shards=self.root/"shards"
        self.shards.mkdir()
        state=dict(events=[dict(shot="real_world")])
        (self.out/"prepared-state.json").write_text(json.dumps(state))
        self.env=patch.dict("os.environ",{"SCALEWORLD_RENDER_PROFILE":"hosted","SCALEWORLD_CYCLES_DEVICE":"CPU"},clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.config=configuration(self.out)
        self.offsets=[0,1,2,4,6,8,9,10,11]

    def worker(self,index,offsets=None):
        folder=self.shards/f"worker-{index}"
        folder.mkdir(exist_ok=True)
        rows=[dict(group=0,offsets=self.offsets[index::4] if offsets is None else offsets)]
        files={}
        for name in frame_paths(rows):
            path=folder/name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(name.encode())
            files[name]=digest(path)
        report=dict(index=index,count=4,groups=rows,frames=files,traces={},seconds=1.2,**self.config)
        path=folder/f"shard-{index}.json"
        path.write_text(json.dumps(report))
        return path

    def test_four_disjoint_worker_outputs_merge_in_original_order(self):
        for i in range(4):
            self.worker(i)
        stats=merge(self.out,self.shards,4)
        self.assertEqual(stats["workers"],4)
        self.assertEqual(stats["native_frames"],len(self.offsets))
        folder=self.out/"world-plates"/"native-group-0000"
        self.assertEqual([int(p.stem.split("-")[-1]) for p in sorted(folder.glob("*.png"))],self.offsets)

    def test_worker_reserves_time_for_audit(self):
        from datetime import datetime,timezone,timedelta
        from parallel_render import worker_seconds
        start=datetime(2026,12,27,14,30,tzinfo=timezone.utc)
        slot="2026-12-27-20-manual-123"
        self.assertEqual(worker_seconds(slot,start),6000)
        self.assertEqual(worker_seconds(slot,start+timedelta(hours=3)),900)
        with self.assertRaises(ValueError):worker_seconds(slot,start+timedelta(hours=3,minutes=15))
        with self.assertRaises(ValueError):worker_seconds("",start)
        with self.assertRaises(ValueError):worker_seconds(slot,start-timedelta(seconds=1))

    def test_missing_worker_fails(self):
        for i in range(3):
            self.worker(i)
        with self.assertRaisesRegex(ValueError,"Missing distributed render worker"):
            merge(self.out,self.shards,4)

    def test_duplicate_frame_fails(self):
        self.worker(0)
        self.worker(1,[0,1,8])
        self.worker(2)
        self.worker(3)
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            merge(self.out,self.shards,4)

    def test_tampered_frame_fails(self):
        for i in range(4):
            self.worker(i)
        (self.shards/"worker-0"/"native-group-0000"/"frame-000000.png").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"changed"):
            merge(self.out,self.shards,4)

    def test_wrong_state_fails(self):
        for i in range(4):
            self.worker(i)
        (self.out/"prepared-state.json").write_text("{}")
        with self.assertRaisesRegex(ValueError,"Inconsistent"):
            merge(self.out,self.shards,4)

    def test_invalid_frame_path_rejected(self):
        with self.assertRaises(ValueError):
            frame_paths([dict(group="../escape",offsets=[0])])
        self.assertFalse(has_world(dict(events=[dict(shot="architecture")])))

    def test_workflow_uses_four_cpu_workers_and_gates_publication(self):
        workflow=Path(".github/workflows/cinematic-attempt.yml").read_text()
        caller=Path(".github/workflows/autonomous.yml").read_text()
        self.assertIn("worker: [0, 1, 2, 3]",workflow)
        self.assertIn("max-parallel: 4",workflow)
        self.assertIn("parallel_render.py shard",workflow)
        self.assertIn("parallel_render.py finish",workflow)
        self.assertIn("needs.world.result == 'success'",workflow)
        self.assertIn("needs.primary.result == 'success'",caller)
        self.assertIn("needs.fallback.result == 'success'",caller)
        self.assertIn("SCALEWORLD_RENDER_PROFILE: hosted",workflow)
        self.assertIn("validate_only:",caller)
        self.assertIn("!(github.event_name == 'workflow_dispatch' && inputs.validate_only)",caller)

if __name__=="__main__":unittest.main()
