"""Opt-in local Blender equivalence check; no publishing or network.

Run SCALEWORLD_TEST_NATIVE_PARTITION=1 python -m unittest test_parallel_render_native.
The low-resolution diagnostic is only a sparse/dense equivalence proof,
not certification of full-HD production quality or hosted elapsed time.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


@unittest.skipUnless(os.environ.get("SCALEWORLD_TEST_NATIVE_PARTITION")=="1" and shutil.which("blender"),
                     "Opt-in local Blender diagnostic")
class NativePartitionTests(unittest.TestCase):
    def test_sparse_and_dense_assigned_pixels_and_human_traces_match(self):
        from PIL import Image,ImageChops
        from test_visual_recovery import event
        from adaptive_storyboard import compile_episode
        from visual_recovery import assign_cuts
        from world_plates import native_settings
        from parallel_render import render_partition,pack_worker_input
        src=Path(__file__).resolve().parent
        env=dict(SCALEWORLD_LOCAL_DIAGNOSTIC="1",SCALEWORLD_RENDER_PROFILE="hosted",
                 SCALEWORLD_NATIVE_WIDTH="180",SCALEWORLD_NATIVE_SAMPLES="2",
                 SCALEWORLD_NATIVE_ENGINE="CYCLES",SCALEWORLD_CYCLES_DENOISE="0",
                 GITHUB_ACTIONS="false")
        with TemporaryDirectory() as temp,patch.dict(os.environ,env):
            events=[]
            for i,line in enumerate(["The technician taps the phone screen",
                                     "The technician walks toward the server"]):
                e=event(line,i,i*1.5)
                e.update(end=(i+1)*1.5,editorial=True,continuity_id="episode")
                events.append(e)
            events=compile_episode(events,{"title":"Technician and device"})
            assign_cuts(events)
            config=native_settings()
            config["quiet_stride"]=1
            folder=Path(temp);prepared=folder/"prepared";prepared.mkdir();worker=folder/"worker"
            (prepared/"prepared-state.json").write_text(json.dumps(dict(events=events,records={},visual_backend="native")))
            (prepared/"closing.wav").write_bytes(b"not a worker input")
            pack_worker_input(prepared,worker)
            self.assertFalse((worker/"closing.wav").exists())
            with patch("world_plates.native_settings",return_value=config):
                report=render_partition(worker,0,20)
            rows=report["groups"]
            self.assertEqual(report["retried_groups"],0)
            self.assertEqual(report["reused_native_frames"],0)
            self.assertEqual(len(rows),1)
            sparse=worker/"world-plates"
            self.assertEqual(rows[0]["recovery"],dict(attempts=1,process_attempts=1,reused_frames=0,native_frames=4))
            sparse_path=sparse/"track.json"
            track=json.loads(sparse_path.read_text())
            self.assertIsNotNone(track["native_pose_schedule"])
            trace=Path(track["entity_trace"])
            pixels=Path(track["native_render"]["directory"])
            dense=folder/"dense";dense.mkdir()
            track["native_pose_schedule"]=None
            track["native_render"]["directory"]=str(dense)
            track["native_render"]["checkpoint"]=False
            track["entity_trace"]=str(folder/"dense-trace.json")
            path=folder/"dense.json";path.write_text(json.dumps(track))
            subprocess.run(["blender","-b","-t","2","--python-exit-code","1","--python",
                            str(src/"real_world_scene.py"),"--","entity_world",str(path),
                            str(folder/"dense.bin")],check=True,timeout=180)
            files=sorted(pixels.glob("*.png"))
            self.assertEqual(len(files),4)
            self.assertEqual([p.name for p in files],sorted(p.name for p in dense.glob("*.png")))
            for p in files:
                with Image.open(p) as a,Image.open(dense/p.name) as b:
                    self.assertIsNone(ImageChops.difference(a.convert("RGB"),b.convert("RGB")).getbbox(),p.name)
            a,b=json.loads(trace.read_text()),json.loads((folder/"dense-trace.json").read_text())
            self.assertTrue(a)
            self.assertEqual(a,b)
            # Simulate interruption before the final frame was committed. The
            # first three are actual Blender PNGs with their original ledger
            # entries. The retry must regenerate the last and recompute traces.
            from native_checkpoint import FrameCheckpoint
            from parallel_render import digest
            sparse_track=json.loads(sparse_path.read_text())
            checkpoint=FrameCheckpoint(sparse_track)
            first_hashes={p.name:digest(p) for p in files}
            last=files[-1]
            checkpoint.data["frames"].pop(str(int(last.stem.split("-")[-1])))
            checkpoint.save()
            last.write_bytes(b"interrupted")
            subprocess.run(["blender","-b","-t","2","--python-exit-code","1","--python",
                            str(src/"real_world_scene.py"),"--","entity_world",str(sparse_path),
                            str(sparse/"recovered.bin")],check=True,timeout=180)
            self.assertEqual(FrameCheckpoint(sparse_track).complete(),
                             dict(attempts=2,reused_frames=3,native_frames=4))
            # The reused files must be byte-identical. A newly rendered PNG
            # can carry different Blender metadata, so compare its decoded
            # pixels to the clean dense reference and verify the new digest.
            for p in files[:-1]:
                self.assertEqual(digest(p),first_hashes[p.name],p.name)
            with Image.open(last) as x,Image.open(dense/last.name) as y:
                self.assertIsNone(ImageChops.difference(x.convert("RGB"),y.convert("RGB")).getbbox())
            self.assertEqual(FrameCheckpoint(sparse_track).data["frames"][str(int(last.stem.split("-")[-1]))],digest(last))
            self.assertEqual(json.loads(trace.read_text()),a)
            print(f"Native equivalence: {len(files)} identical pixel frames, {len(a)} matching action/joint trace entries; "
                  "3 verified frames reused and interrupted frame regenerated",flush=True)


if __name__=="__main__":unittest.main()
