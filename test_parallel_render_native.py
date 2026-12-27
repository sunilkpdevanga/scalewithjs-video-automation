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
        from world_plates import motion_plan,_render_groups,native_settings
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
            plan=list(motion_plan(events))
            config=native_settings()
            config["quiet_stride"]=1
            folder=Path(temp);sparse=folder/"sparse";sparse.mkdir()
            rows=_render_groups(plan,sparse,src,sparse/"world",24,{},None,False,config,partition=(0,20))
            self.assertEqual(len(rows),1)
            track=json.loads((sparse/"track.json").read_text())
            self.assertIsNotNone(track["native_pose_schedule"])
            trace=Path(track["entity_trace"])
            pixels=Path(track["native_render"]["directory"])
            dense=folder/"dense";dense.mkdir()
            track["native_pose_schedule"]=None
            track["native_render"]["directory"]=str(dense)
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
            print(f"Native equivalence: {len(files)} identical pixel frames, {len(a)} matching action/joint trace entries",flush=True)


if __name__=="__main__":unittest.main()
