import json, tempfile, unittest, wave
from pathlib import Path
from PIL import ImageChops
from editorial_sync import align, spoken, sound_cues, verify
from mechanism_visual import select,build,apply,render
from visual_recovery import repair_plan
from world_plates import motion_plan
from entity_world import compile_world

def fixture(text,step=.31):
    words=[(i*step,(i+1)*step,w) for i,w in enumerate(text.split())]
    duration=words[-1][1]
    cues=[(0,duration,words)]
    initial=[dict(start=0,end=duration,at=0,shot="architecture",topology="story",
        label="The mechanism",detail="Technology",color="FFE363",theme="midnight teal",
        props=[["Problem","phone"],["Mechanism","server"],["Outcome","phone"]],active_prop="Problem")]
    events=align(initial,cues,duration)
    for i,e in enumerate(events):e["scene_id"]=f"scene-{i:03d}"
    return cues,events,duration

class EditorialTests(unittest.TestCase):
    def test_exact_clock_and_bounded_cuts(self):
        cues,events,duration=fixture("The mobile device sends a request to the server and the server returns the response to the device after the database reads a record")
        self.assertEqual([tuple(w) for e in events for w in e["spoken"]],spoken(cues))
        self.assertEqual(events[-1]["end"],duration)
        self.assertTrue(all(a["end"]==b["start"] for a,b in zip(events,events[1:])))
        self.assertTrue(all(e["end"]-e["start"]<=4.1 for e in events))
        self.assertTrue(all(e["start"] in {t for _,t in spoken(cues)} for e in events))
        self.assertFalse(any(e["spoken"][0][0]=="device" and spoken(cues)[next(i for i,x in enumerate(spoken(cues)) if x==tuple(e["spoken"][0]))-1][0]=="mobile" for e in events[1:]))
    def test_native_transfer_not_generic_phone(self):
        _,events,_=fixture("The phone sends a request to the server",.27)
        select(events,{})
        self.assertTrue(events[0]["editorial_native"])
        plan=list(motion_plan(events));world=compile_world(plan,24)["episode"]
        self.assertEqual({e["kind"] for e in world["entities"]},{"phone","server"})
        self.assertEqual(world["actions"][0]["frame"],__import__("math").ceil(.54*24))
        self.assertEqual(world["actions"][0]["actor"],"phone")
        self.assertEqual(world["actions"][0]["target"],"server")
    def test_diagram_focus_changes_real_pixels(self):
        _,events,_=fixture("The resolver maps the IP address to the host name",.23)
        select(events,{})
        e=events[0];apply(e,build(e));self.assertEqual(e["topology"],"mechanism")
        self.assertFalse(ImageChops.difference(render(e,.15),render(e,1.65)).getbbox() is None)
        self.assertIn("host name",[x["id"] for x in e["mechanism"]["nodes"]])
    def test_native_mapping_has_distinct_entities_and_timed_association(self):
        _,events,_=fixture("The resolver maps IP address to host name",.23)
        select(events,{})
        self.assertTrue(events[0]["editorial_native"])
        world=compile_world(list(motion_plan(events)),24)["episode"]
        self.assertTrue({"resolver","address","hostname"}<={e["kind"] for e in world["entities"]})
        a=world["actions"][0]
        self.assertEqual((a["actor"],a["target"]),("address","hostname"))
        self.assertEqual(a["frame"],__import__("math").ceil(.46*24))
    def test_mixed_cues_and_tampered_report(self):
        import numpy as np
        from soundtrack import mix
        _,events,duration=fixture("The phone sends a request to the server and the database stores the result",.26)
        select(events,{})
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            with wave.open(str(out/"voice.wav"),"wb") as w:
                w.setparams((1,2,48000,0,"NONE",""))
                w.writeframes((np.sin(np.arange(round(duration*48000))*.04)*1200).astype("<i2").tobytes())
            mix(out,[0,duration],events)
            proof=verify(out,events)
            self.assertTrue(proof["sound_cues"])
            self.assertLessEqual(proof["max_audio_to_frame_ms"],1000/24+.1)
            for cue in proof["sound_cues"]:
                self.assertIn([cue["word"],cue["at"]],next(e for e in events if e["scene_id"]==cue["event_id"])["spoken"])
            proof["sound_cues"][0]["audio_sample"]+=48000
            (out/"editorial-sync.json").write_text(json.dumps(proof))
            with self.assertRaisesRegex(ValueError,"clock mismatch"):verify(out,events)
    def test_repair_preserves_sound_timeline(self):
        _,events,_=fixture("The phone sends a request to the server and the server returns a response",.22)
        select(events,{})
        prior=sound_cues(events)
        changed,_=repair_plan(events,[dict(event_id=events[0]["scene_id"],review_required=True)],1)
        self.assertEqual(sound_cues(changed),prior)
    def test_negated_actions_have_no_sound_accent(self):
        _,events,_=fixture("The phone does not send a request to the server",.25)
        self.assertFalse(any(c["word"]=="send" for c in sound_cues(events)))

if __name__=="__main__":unittest.main()
