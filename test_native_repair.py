"""Regression gates: exact native scope, actual encoded frames and evidence."""
import copy, json, subprocess, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
from adaptive_storyboard import compile_episode
from cinematic_policy import require
from entity_world import compile_world
from native_repair import validate_transition,plan_for,verify,fingerprint,digest,POLICY,audio_hash
from rendered_semantics import extract_frames
from test_adaptive_storyboard import sample
from test_visual_recovery import row
from visual_recovery import assign_cuts,repair_plan

class NativeRepairTests(unittest.TestCase):
    def setUp(self):
        self.events=compile_episode(sample(["The database writes a record","The motor rotates a gear"]),{})
        self.base=json.loads(json.dumps(assign_cuts(self.events)))
        self.worlds=compile_world(copy.deepcopy(self.base),24)
        self.revised,self.changes=repair_plan(self.events,[row(self.events[0])],1,native_first=True)
        self.final=json.loads(json.dumps(assign_cuts(self.revised)))
        require(self.revised)
        self.ids=[self.changes[0]["event_id"]]

    def test_native_repair_scope_and_distinct_presentation(self):
        validate_transition(self.base,self.final,self.ids)
        self.assertEqual(self.base[1],self.final[1])
        self.assertEqual(self.base[0]["adaptive_entities"],self.final[0]["adaptive_entities"])
        self.assertEqual(self.base[0]["actions"],self.final[0]["actions"])
        self.assertNotEqual(self.base[0].get("native_variant"),self.final[0].get("native_variant"))
        for field,value,index in [("words",[],0),("actions",[],0),("camera","tampered",1)]:
            bad=copy.deepcopy(self.final);bad[index][field]=value
            with self.assertRaises(ValueError):validate_transition(self.base,bad,self.ids)

    def test_repair_replays_dashboard_clock_and_rejects_edits(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            folder=out/"world-plates"
            folder.mkdir()
            (folder/"motion.json").write_text(json.dumps(self.base))
            original=copy.deepcopy(self.worlds)
            actor=next(iter(original.values()))["entities"][0]
            actor["dashboard"]=[(12,"Sending"),(36,"Received")]
            (folder/"entity-worlds.json").write_text(json.dumps(original))
            with patch("entity_world.compile_world",return_value=original):
                plan_for(out,self.revised,self.changes)
                actor["dashboard"][1]=(38,"Received")
                with self.assertRaisesRegex(ValueError,"persistent world"):
                    plan_for(out,self.revised,self.changes)

    def test_persistent_graph_and_exact_native_clock(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);folder=out/"world-plates";folder.mkdir()
            (folder/"motion.json").write_text(json.dumps(self.base))
            (folder/"entity-worlds.json").write_text(json.dumps(self.worlds))
            before,after,worlds,new=plan_for(out,self.revised,self.changes)
            self.assertEqual(before,self.base);self.assertEqual(after,self.final)
            self.assertEqual(worlds,self.worlds)
            self.assertEqual(new[self.ids[0]]["first"],self.changes[0]["first"])
            bad=copy.deepcopy(self.worlds);next(iter(bad.values()))["entities"][0]["name"]="wrong"
            (folder/"entity-worlds.json").write_text(json.dumps(bad))
            with self.assertRaises(ValueError):plan_for(out,self.revised,self.changes)

    def test_ledger_rejects_missing_frames_bad_hash_and_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);folder=out/"world-plates";folder.mkdir()
            (out/"short.mp4").write_bytes(b"test fixture")
            config=dict(width=180,height=320);shot=self.final[0];n=shot["stop"]-shot["first"]
            row0=dict(event_id=self.ids[0],first=shot["first"],stop=shot["stop"],native_frames=n,native_size=[180,320],
                frames_sha256=["c"*64]*n,clip_sha256="d"*64,shot_sha256=fingerprint(shot))
            ledger=dict(policy=POLICY,base_plan=self.base,world_sha256=fingerprint(self.worlds),config=config,
                original_master_sha256="a"*64,attempts=[dict(plan=self.final,scenes=[row0],input_sha256="a"*64,
                    output_sha256=digest(out/"short.mp4"),audio_packets_sha256="b"*64)])
            file=folder/"native-repairs.json"
            with patch("native_repair.audio_hash",return_value="b"*64):
                file.write_text(json.dumps(ledger));self.assertEqual(verify(folder,self.final,self.worlds,config),self.base)
                for key,value in [("frames_sha256",["c"*64]),("shot_sha256","e"*64),("native_size",[540,960])]:
                    bad=copy.deepcopy(ledger);bad["attempts"][0]["scenes"][0][key]=value
                    file.write_text(json.dumps(bad))
                    with self.assertRaises(ValueError):verify(folder,self.final,self.worlds,config)
            file.write_text(json.dumps(ledger))
            with patch("native_repair.audio_hash",return_value="f"*64),self.assertRaises(ValueError):
                verify(folder,self.final,self.worlds,config)

    def test_real_encoded_frame_indices_and_audio_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);video=out/"clip.mp4"
            colours=[(255,0,0),(0,255,0),(0,0,255),(255,255,0),(0,255,255),(255,0,255)]
            pixels=b"".join(bytes(c)*64*64 for c in colours)
            subprocess.run(["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s","64x64","-r","24","-i","pipe:0",
                "-f","lavfi","-i","sine=frequency=440:duration=0.25","-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",
                "-frames:v","6",str(video)],input=pixels,check=True)
            images=extract_frames(video,[3,0,5,3])
            self.assertEqual(set(images),{0,3,5})
            for n,im in images.items():
                self.assertLess(max(abs(x-y) for x,y in zip(im.getpixel((100,200)),colours[n])),10)
            self.assertEqual(len(audio_hash(video,time.monotonic()+10)),64)
            with self.assertRaises(ValueError):extract_frames(video,[6])

if __name__=="__main__":unittest.main()
