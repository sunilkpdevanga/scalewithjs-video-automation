import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from parallel_render import configuration,digest,frame_paths,merge,has_world
from frame_partition import worker_count,worker_matrix,matrix_outputs,partition_offsets,native_pose_schedule,action_checkpoints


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

    def worker(self,index,offsets=None,count=4):
        folder=self.shards/f"worker-{index}"
        folder.mkdir(exist_ok=True)
        rows=[dict(group=0,offsets=self.offsets[index::count] if offsets is None else offsets)]
        if rows[0]["offsets"]:
            rows[0]["recovery"]=dict(attempts=1,process_attempts=1,reused_frames=0,native_frames=len(rows[0]["offsets"]))
        files={}
        for name in frame_paths(rows):
            path=folder/name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(name.encode())
            files[name]=digest(path)
        report=dict(index=index,count=count,groups=rows,frames=files,traces={},seconds=1.2,
                    retried_groups=0,reused_native_frames=0,**self.config)
        path=folder/f"shard-{index}.json"
        path.write_text(json.dumps(report))
        return path

    def test_offline_worker_materials_are_verified_before_fanout(self):
        from parallel_render import pack_worker_input
        import hashlib
        state={"records":{},"events":[]}
        (self.out/"prepared-state.json").write_text(json.dumps(state))
        target=self.root/"native-input"
        with self.assertRaises(ValueError):
            pack_worker_input(self.out,target,require_skin=True)
        self.assertFalse(target.exists())
        skins=self.out/"skin-textures"
        skins.mkdir()
        sample=skins/"actor.jpg"
        sample.write_bytes(b"verified")
        (skins/"unrelated.txt").write_text("excluded")
        item=dict(file=sample.name,sha256=hashlib.sha256(sample.read_bytes()).hexdigest(),bytes=8)
        with patch("skin_texture.manifest",return_value=[item]):
            pack_worker_input(self.out,target,require_skin=True)
            copies=list((target/"skin-textures").iterdir())
            self.assertEqual([p.name for p in copies],[sample.name])
            self.assertEqual(copies[0].read_bytes(),sample.read_bytes())
            sample.write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                pack_worker_input(self.out,self.root/"bad",require_skin=True)
            sample.unlink()
            sample.symlink_to(copies[0])
            with self.assertRaises(ValueError):
                pack_worker_input(self.out,self.root/"link",require_skin=True)

    def test_four_disjoint_worker_outputs_merge_in_original_order(self):
        for i in range(4):
            self.worker(i)
        stats=merge(self.out,self.shards,4)
        self.assertEqual(stats["workers"],4)
        self.assertEqual(stats["native_frames"],len(self.offsets))
        folder=self.out/"world-plates"/"native-group-0000"
        self.assertEqual([int(p.stem.split("-")[-1]) for p in sorted(folder.glob("*.png"))],self.offsets)

    def test_twenty_workers_including_empty_partitions_merge(self):
        for i in range(20):
            self.worker(i,count=20)
        stats=merge(self.out,self.shards,20)
        self.assertEqual(stats["workers"],20)
        self.assertEqual(stats["native_frames"],len(self.offsets))

    def test_worker_matrix_and_exact_partition(self):
        self.assertEqual(worker_matrix(20),{"worker":list(range(20))})
        self.assertEqual(json.loads(matrix_outputs("20").splitlines()[1].split("=",1)[1]),worker_matrix(20))
        offsets=list(range(1061))
        partitions=[partition_offsets(offsets,i,20) for i in range(20)]
        self.assertEqual(sorted(sum(partitions,[])),offsets)
        self.assertLessEqual(max(map(len,partitions)),54)
        for value in (0,21,"0","21","01","20.0",True,None):
            with self.assertRaises(ValueError):worker_count(value)
        with self.assertRaises(ValueError):partition_offsets(offsets,20,20)

    def test_sparse_absolute_poses_keep_pixels_boundaries_and_trace(self):
        shots=[dict(first=10,stop=30),dict(first=40,stop=70)]
        action=dict(frame=18,end=27,walk_vector=[1,0,0])
        world=dict(adaptive=True,actions=[action])
        for worker in range(20):
            indices=partition_offsets(list(range(50)),worker,20)
            rows=native_pose_schedule(shots,world,indices,include_trace=worker==0)
            assigned=[10+i if i<20 else 40+i-20 for i in indices]
            expected=set(assigned)|{10,29,40,69}
            if worker==0:expected|=action_checkpoints(action)
            self.assertEqual(set(sum(rows,[])),expected)
        with self.assertRaises(ValueError):native_pose_schedule(shots,world,[50])
        with self.assertRaises(ValueError):native_pose_schedule(shots,world,[0,0])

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

    def test_checkpoint_tampered_summary_blocks_merge(self):
        for i in range(4):
            path=self.worker(i)
            if i==0:
                report=json.loads(path.read_text())
                report["groups"][0]["recovery"]["reused_frames"]=1
                path.write_text(json.dumps(report))
        with self.assertRaisesRegex(ValueError,"checkpoint recovery"):
            merge(self.out,self.shards,4)

    def test_valid_recovered_frames_counted_in_parallel_performance(self):
        for i in range(4):
            path=self.worker(i)
            if i==0:
                report=json.loads(path.read_text())
                report["groups"][0]["recovery"].update(attempts=2,process_attempts=2,reused_frames=1)
                report.update(retried_groups=1,reused_native_frames=1)
                path.write_text(json.dumps(report))
        stats=merge(self.out,self.shards,4)
        self.assertEqual(stats["retried_groups"],1)
        self.assertEqual(stats["reused_native_frames"],1)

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

    def test_fallback_requires_prepared_or_rejected_candidate_identity(self):
        workflow=Path(".github/workflows/cinematic-attempt.yml").read_text()
        caller=Path(".github/workflows/autonomous.yml").read_text()
        fallback=caller.split("  fallback:\n",1)[1].split("  publish:\n",1)[0]
        condition=next(line for line in fallback.splitlines() if line.strip().startswith("if:"))
        for guard in ("needs.primary.outputs.fallback_eligible == 'true'",
                      "needs.primary.outputs.slot != ''",
                      "needs.primary.outputs.catalog_id != ''",
                      "needs.primary.outputs.artifact == ''"):
            self.assertIn(guard,condition)
        self.assertNotIn("needs.primary.result == 'failure'",condition)
        self.assertNotIn("Recover original identity if failed workflow outputs are missing",workflow)
        plan=workflow.split("      - name: Prepare single narrated timeline",1)[1].split("      - name: Bind failed preflight",1)[0]
        self.assertEqual(plan.count('echo "fallback_eligible=true"'),2)
        self.assertLess(plan.index('echo "rejected=true"'),plan.index('echo "fallback_eligible=true"'))
        self.assertLess(plan.index('echo "ready=true"'),plan.rindex('echo "fallback_eligible=true"'))
        self.assertIn("value: ${{ jobs.prepare.outputs.fallback_eligible }}",workflow)
        self.assertIn("fallback_eligible: ${{ steps.plan.outputs.fallback_eligible }}",workflow)

    def test_workflow_uses_configurable_cpu_workers_and_gates_publication(self):
        workflow=Path(".github/workflows/cinematic-attempt.yml").read_text()
        caller=Path(".github/workflows/autonomous.yml").read_text()
        self.assertIn("fromJSON(needs.prepare.outputs.worker_matrix",workflow)
        self.assertIn("max-parallel: 20",workflow)
        self.assertIn("SCALEWORLD_RENDER_WORKERS",workflow)
        self.assertEqual(workflow.count('--count "${{ needs.prepare.outputs.worker_count }}"'),2)
        self.assertIn("parallel_render.py shard",workflow)
        self.assertIn("parallel_render.py finish",workflow)
        self.assertIn("needs.world.result == 'success'",workflow)
        self.assertIn("needs.primary.result == 'success'",caller)
        self.assertIn("needs.fallback.result == 'success'",caller)
        self.assertIn("SCALEWORLD_RENDER_PROFILE: hosted",workflow)
        self.assertIn("validate_only:",caller)
        self.assertIn("!(github.event_name == 'workflow_dispatch' && inputs.validate_only)",caller)

if __name__=="__main__":unittest.main()
