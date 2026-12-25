"""Deterministic regression tests; no secrets, downloads or paid services."""
import copy, json, math, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw,ImageChops
from director import tokens
from mechanism_visual import build,select,render,apply
from semantic_plan import cuts_for
from rendered_semantics import evaluate_image,score_prompts
from visual_recovery import (repair_plan,rejected,preflight,recover_and_audit,
                             SemanticFailure,MAX_ATTEMPTS)

def event(text,index=0,start=0,prop="phone"):
    spoken=[[w,start+.1+i*.17] for i,w in enumerate(tokens(text))]
    return dict(scene_id=f"scene-{index:03d}",start=start,end=start+max(2,len(spoken)*.2),
        at=start,shot="real_world",prop=prop,spoken=spoken,label="Technology",
        detail="Mechanism",color="FFE363",theme="midnight teal")

def row(e,fail=True,reason="narration_mismatch"):
    return dict(event_id=e["scene_id"],review_required=fail,reason=reason)

class RecoveryTests(unittest.TestCase):
    def test_reported_dns_failure_is_not_generic_phone(self):
        samples=["local dns in mobile data can resolve this issue by ensuring",
          "that each ip address points to a single unique host name",
          "the goal is to provide a consistent and reliable",
          "mapping between ip addresses and host names to avoid conflicts",
          "a mobile device that uses dns",
          "to resolve ip addresses to host names",
          "the mobile device decides to implement",
          "a local dns to handle the mapping process locally"]
        events=[event(text,i,i*4) for i,text in enumerate(samples)]
        select(events,{})
        self.assertTrue(all(e["topology"]=="mechanism" for e in events))
        self.assertIn("ip address",[n["id"] for n in events[1]["mechanism"]["nodes"]])
        self.assertIn("host name",[n["id"] for n in events[3]["mechanism"]["nodes"]])
        self.assertEqual(len(cuts_for(events)),len(events))

    def test_cross_domain_dynamic_composition_and_word_timing(self):
        lines=[
            ("database records data in memory","storage"),
            ("processor sends data to memory","processor"),
            ("motor rotates gear and wheel","mechanical"),
            ("patient uses wearable to measure heart rate","health"),
            ("payment sends request to bank","payment"),
            ("authentication verifies identity with certificate","security"),
            ("battery charges the power supply","energy"),
            ("request routing connects client to server","server")]
        for text,role in lines:
            with self.subTest(text=text):
                e=event(text);v=build(e)
                self.assertIn(role,{n["role"] for n in v["nodes"]})
                self.assertTrue(v["actions"])
                self.assertTrue(all(a["at"] in {t for _,t in e["spoken"]} for a in v["actions"]))
                apply(e,v);a,b=render(e,e["start"]),render(e,e["end"]-.01)
                self.assertTrue(ImageChops.difference(a,b).getbbox())

    def test_no_invented_transfer_for_negated_narration(self):
        e=event("the device does not send data to server")
        v=build(e)
        self.assertFalse(any(a["directed"] for a in v["actions"]))
        self.assertTrue(set(n["evidence"] for n in v["nodes"])<=set(
            ["device","data","server"]))

    def test_repair_addresses_only_rejected_scenes(self):
        a=event("the device resolves ip address to host name")
        b=event("the database stores a record",1,4)
        revised,changed=repair_plan([a,b],[row(a),row(b,False)],1)
        self.assertEqual([c["event_id"] for c in changed],[a["scene_id"]])
        self.assertEqual(revised[1],b)
        self.assertEqual(revised[0]["start"],a["start"])
        self.assertEqual(revised[0]["spoken"],a["spoken"])
        self.assertEqual(revised[0]["theme"],a["theme"])
        self.assertEqual(revised[0]["topology"],"mechanism")
        self.assertEqual(a["shot"],"real_world")

    def test_semantic_gate_preserves_mismatch_and_distinguishes_blank(self):
        e=event("the dns resolver maps ip address to host name")
        apply(e,build(e));shot=cuts_for([e])[0]
        image=render(e,e["start"]+.5)
        # Controlled scorer tests decision logic only, never represented as real CLIP.
        passed=evaluate_image(image,shot,model=lambda *_:[28,27,17,15,13])
        self.assertFalse(passed["review_required"])
        self.assertIn("technical system diagram",passed["prompts"][0])
        mismatch=evaluate_image(image,shot,model=lambda *_:[28,12,17,15,13])
        self.assertTrue(mismatch["review_required"])
        empty=evaluate_image(Image.new("RGB",(540,960),"gray"),shot,model=lambda *_:[28,27,17,15,13])
        self.assertEqual(empty["reason"],"blank_visual_region")
        self.assertTrue(empty["review_required"])
        self.assertTrue(rejected([row(e)]*3+[dict(row(e,False),event_id="other")]*12))
        self.assertTrue(rejected([row(e,reason="blank_visual_region")]+[row(e,False)]*99))
        self.assertFalse(rejected([row(e,False)]*3))

    def test_preview_samples_cover_actual_action_and_joint_pose(self):
        from rendered_semantics import preview_samples
        from cinematic_assets import joint_angles
        shot=dict(first=0,stop=48,actions=[dict(at=.5,kind="send",target="server",object_id="server")])
        samples=preview_samples(shot)
        self.assertIn((11,shot["actions"][0],"before"),samples)
        self.assertIn((19,shot["actions"][0],"after"),samples)
        self.assertTrue(all(0<=f<48 for f,_,_ in samples))
        action=dict(frame=10,end=30)
        self.assertEqual(joint_angles(10,action,"right","arm"),(0,0))
        self.assertNotEqual(joint_angles(20,action,"right","arm"),(0,0))
        self.assertAlmostEqual(joint_angles(30,action,"right","arm")[1],0)

    def test_preflight_recovers_and_never_changes_audio(self):
        with tempfile.TemporaryDirectory() as path:
            out=Path(path)
            a=event("the dns server maps ip address to host name")
            state=dict(events=[a],records={})
            def preview(out,state,deadline):
                fixed=state["events"][0]["shot"]=="architecture"
                return [row(a,not fixed)]*3
            (out/"voice.wav").write_bytes(b"unchanged")
            preflight(out,state,preview=preview)
            self.assertEqual(state["events"][0]["shot"],"architecture")
            self.assertEqual((out/"voice.wav").read_bytes(),b"unchanged")
            log=json.loads((out/"visual-recovery.json").read_text())
            self.assertEqual(log["preflight"],"passed")
            self.assertEqual(len(log["attempts"]),1)

    def test_master_recovery_pass_and_exhaustion(self):
        for succeeds in (True,False):
            with self.subTest(succeeds=succeeds),tempfile.TemporaryDirectory() as path:
                out=Path(path);a=event("the resolver maps ip address to host name")
                (out/"prepared-state.json").write_text("{}")
                (out/"direction.json").write_text(json.dumps([a]))
                (out/"short.mp4").write_bytes(b"original")
                calls=[]
                def patch_video(out,state,events,changed,deadline):
                    calls.append(changed)
                    (out/"direction.json").write_text(json.dumps(events))
                    (out/"short.mp4").write_bytes(b"replacement"+bytes([len(calls)]))
                def audit(out):
                    if not succeeds or not calls:raise SemanticFailure([row(a)]*3)
                if succeeds:
                    log=recover_and_audit(out,audit=audit,patch=patch_video)
                    self.assertEqual(log["result"],"passed")
                    self.assertEqual(len(calls),1)
                else:
                    with self.assertRaises(SemanticFailure):
                        recover_and_audit(out,audit=audit,patch=patch_video)
                    self.assertEqual(len(calls),MAX_ATTEMPTS)
                    self.assertEqual(json.loads((out/"visual-recovery.json").read_text())["result"],"rejected")

    def test_asset_inventory_and_technical_failures_do_not_get_bypassed(self):
        e=event("a device maps data to a server")
        e["cuts"]=[dict(subject="media:train")]
        self.assertFalse(repair_plan([e],[row(e)],1)[1])
        with tempfile.TemporaryDirectory() as path:
            out=Path(path)
            (out/"prepared-state.json").write_text("{}")
            (out/"direction.json").write_text("[]")
            (out/"short.mp4").write_bytes(b"bad")
            with self.assertRaisesRegex(ValueError,"invalid digest"):
                recover_and_audit(out,audit=lambda _: (_ for _ in ()).throw(ValueError("invalid digest")),
                                  patch=lambda *a: self.fail("technical audit must never be bypassed"))

if __name__=="__main__":unittest.main()
