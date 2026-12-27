import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from PIL import Image

from hosted_render import sample_offsets,expand_sequence,camera_direction
from world_plates import native_settings


class HostedRenderTests(unittest.TestCase):
    def test_dashboard_json_roundtrip_and_tamper_detection(self):
        from hosted_render import verify_worlds
        world={"episode":{"adaptive":True,"entities":[{"dashboard":[(12,"Sending"),(36,"Received")]}]}}
        stored=json.loads(json.dumps(world))
        verify_worlds(world,stored)
        for changed in (13,True,"12"):
            stored["episode"]["entities"][0]["dashboard"][0][0]=changed
            with self.assertRaisesRegex(ValueError,"manifest differs"):
                verify_worlds(world,stored)
        with self.assertRaises(ValueError):
            verify_worlds(world,{})

    def setUp(self):
        self.shots=[dict(first=0,stop=15),dict(first=15,stop=30)]
        self.world=dict(actions=[dict(frame=5,end=9)],entities=[dict(first_frame=0),dict(first_frame=15)])

    def test_action_appearance_and_shot_boundaries_are_native(self):
        native=set(sample_offsets(self.shots,self.world,2))
        self.assertTrue(set(range(4,11))<=native)
        self.assertTrue({0,1,14,15,16,29}<=native)
        self.assertLess(len(native),30)
        for i in set(range(30))-native:
            self.assertTrue({i-1,i+1}<=native)
        self.assertEqual(sample_offsets(self.shots,None,2),list(range(30)))

    def test_native_frames_are_preserved_and_gaps_are_bounded(self):
        expected=sample_offsets(self.shots,self.world,2)
        with TemporaryDirectory() as root:
            root=Path(root)
            for i in expected:
                Image.new("RGB",(8,8),(i*5,20,80)).save(root/f"frame-{i:06d}.png")
            report=expand_sequence(root,self.shots,self.world,2,root/"report.json")
            self.assertEqual(report["native_frames"],len(expected))
            self.assertEqual(report["native_frames"]+report["interpolated_frames"],30)
            for i in range(30):
                with Image.open(root/f"frame-{i:06d}.png") as frame:
                    self.assertEqual(frame.getpixel((0,0)),(i*5,20,80))
            self.assertTrue(set(range(4,11)).isdisjoint(report["interpolated_offsets"]))

    def test_missing_native_sample_fails_closed(self):
        with TemporaryDirectory() as root:
            root=Path(root)
            with self.assertRaisesRegex(ValueError,"manifest"):
                expand_sequence(root,self.shots,self.world,2,root/"report.json")

    def test_cpu_profile_and_composition(self):
        with patch.dict("os.environ",{"SCALEWORLD_RENDER_PROFILE":"hosted"},clear=True):
            settings=native_settings()
            self.assertEqual(settings["device"],"CPU")
            self.assertEqual(settings["quiet_stride"],1)
            self.assertEqual(settings["width"],1080)
            self.assertTrue(settings["denoise"])
            self.assertEqual(settings["quality_contract"],"native-hd-v1")
        with patch.dict("os.environ",{"SCALEWORLD_RENDER_PROFILE":"hosted","SCALEWORLD_CYCLES_DEVICE":"GPU"},clear=True):
            with self.assertRaisesRegex(ValueError,"CPU"): native_settings()
        self.assertNotEqual(camera_direction("detail","silicon",0,.5,False),
                            camera_direction("establish","rack",0,.5,False))
        # A wide composition is chosen when several physical entities must be visible.
        self.assertEqual(camera_direction("tracking","rack",0,.5,True)["height"],.26)

    def test_recompute_native_sampling_from_manifest(self):
        from hosted_render import verify_evidence
        shots=[dict(first=0,stop=15,subject="rack",continuity_id="episode"),
               dict(first=15,stop=30,subject="handset",continuity_id="episode")]
        with TemporaryDirectory() as root:
            root=Path(root)
            (root/"renderer.json").write_text(json.dumps(dict(visual_backend="native",native=dict(profile="hosted",device="CPU",quiet_stride=2))))
            (root/"motion.json").write_text(json.dumps(shots))
            (root/"entity-worlds.json").write_text(json.dumps({"episode":self.world}))
            expected=sample_offsets(shots,self.world,2)
            for i in expected:
                Image.new("RGB",(8,8)).save(root/f"frame-{i:06d}.png")
            path=root/"native-samples-0000.json"
            expand_sequence(root,shots,self.world,2,path)
            self.assertEqual(len(verify_evidence(root)),1)
            report=json.loads(path.read_text());report["native_offsets"].remove(5)
            path.write_text(json.dumps(report))
            with self.assertRaises(ValueError):verify_evidence(root)

    def test_workflows_only_use_github_hosted_runners(self):
        for path in Path(".github/workflows").glob("*.yml"):
            with self.subTest(path=path):
                contents=path.read_text()
                self.assertNotIn("runs-on: [self-hosted",contents)
                self.assertNotIn("runs-on: ${{ inputs.runner",contents)
                self.assertNotIn("SCALEWORLD_CYCLES_DEVICE: GPU",contents)
                self.assertNotIn("SCALEWORLD_WAN_CHECKPOINT:",contents)
        self.assertIn("SCALEWORLD_RENDER_PROFILE: hosted",
                      Path(".github/workflows/autonomous.yml").read_text())

if __name__=="__main__": unittest.main()
