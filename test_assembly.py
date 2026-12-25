import unittest
from unittest.mock import patch
from pathlib import Path
import tempfile, hashlib, shutil, subprocess
import assembly
import subject_media as sm


class ModelTests(unittest.TestCase):
    def test_bad_geometry(self):
        for field,value in [("size",[0,0,0]),("center",[0,float("nan"),0]),("shape","script")]:
            recipe=assembly.turbine()
            recipe["parts"][0][field]=value
            self.assertRaises(ValueError,assembly.validate,recipe)

    @patch("assembly.create",side_effect=ValueError("Wrong object"))
    @patch("subject_media.resolve",side_effect=ValueError("Missing asset"))
    def test_rejected(self,resolve,create):
        self.assertRaises(ValueError,sm.prepare,[dict(subject="media:desk lamp")],Path("test"))
        create.assert_called_once()
        resolve.assert_called_once()

    @patch("episode_generator.model_json")
    def test_novel_object(self,model):
        model.return_value=dict(axis="Z",pivot=[0,0,130],action="spin",
            parts=[[1,2,0,0,5,80,80,10,0,0,0,0],[2,0,0,0,60,50,50,100,0,0,0,0],
                   [1,6,0,0,115,40,40,10,0,0,0,0],[0,3,0,0,130,20,32,20,0,0,0,1]])
        model.return_value=assembly.decode(model.return_value)
        for p in model.return_value["parts"]:
            for k in ("center","size"):
                p[k]=[v*100 for v in p[k]]
        model.return_value["pivot"]=[0,0,130]
        assembly.design("radar tower",[dict(words=[["flashes",1.2]])])
        self.assertIn("radar tower",model.call_args.args[0])
        self.assertIn("flashes",model.call_args.args[0])

    @unittest.skipUnless(all(shutil.which(x) for x in ["blender","ffmpeg","g++","ffprobe"]),"Needs renderer")
    def test_two_insertions(self):
        from world_plates import render_world_clip,motion_plan
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            folder=out/"world-plates"
            key="media:wind turbine"
            events=[dict(start=i,end=i+.5,at=i,shot="real_world",prop=key,
                         spoken=[["wind",i],["turbine",i+.2]],subjects=["wind turbine"]) for i in (0,2)]
            plan=list(motion_plan(events))
            for event,cut in zip(events,plan):
                event["cuts"]=[cut]
            recipe=assembly.turbine()
            bake=assembly.build("wind turbine",plan,folder,recipe)
            record=dict(term="wind turbine",recipe=recipe,score=25,file=bake.name,frames=24,
                        sha256=hashlib.sha256(bake.read_bytes()).hexdigest())
            records={key:record}
            topic=dict(visual_sources=records,description=sm.attribution(records))
            sm.audit_sources(topic,events)
            render_world_clip(out,events,records=records,renderer="legacy")
            # Check actual decoded images as well as the Blender transforms.
            decoded=subprocess.check_output(["ffmpeg","-v","error","-i",out/"real-world.mp4",
                "-vf","crop=1080:1080:0:420,scale=90:90","-pix_fmt","gray","-f","rawvideo","-"])
            self.assertEqual(len(decoded),24*8100)
            self.assertGreater(max(decoded)-min(decoded),100)
            self.assertGreater(sum(abs(a-b)>15 for a,b in zip(decoded[:8100],decoded[-8100:])),80)
            record["frames"]=23
            self.assertRaises(ValueError,sm.audit_sources,topic,events)

    def test_reusable_mechanisms(self):
        for subject,action in [("task lamp","swing"),("propeller plane","spin"),("wind turbines","spin")]:
            recipe=assembly.validate(assembly.design(subject,[]))
            self.assertEqual(recipe["action"],action)
        self.assertRaises(ValueError,assembly.decode,dict(parts=[[77]*12]))

    def test_vertical_profiles(self):
        for name in ("floor lamp","bedside lamp","lighthouse"):
            rig=assembly.validate(assembly.design(name,[]))
            self.assertIn(rig["action"],("swing","spin"))
