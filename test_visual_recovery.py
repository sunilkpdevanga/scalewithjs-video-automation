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
    def test_story_probe_repairs_only_repeat_and_rechecks_master(self):
        from story_audit import gate
        from visual_recovery import probe
        events=[event("the resolver maps ip address to host name",i,i*2) for i in range(2)]
        bad=dict(rejected=True,repeated=13,idle_seconds=0,shots=[dict(mid=4),dict(mid=12,repeat_of=0)])
        good=dict(bad,rejected=False,repeated=0,shots=[])
        with tempfile.TemporaryDirectory() as directory:
            out=Path(directory)
            for name,data in [("direction",events),("prepared-state",{}),("semantic-master",[row(events[0],False)])]:
                (out/(name+".json")).write_text(json.dumps(data))
            (out/"short.mp4").write_bytes(b"master")
            def audit(path):
                gate(path,events)
            def replace(path,state,revised,changed,deadline):
                self.assertEqual([c["event_id"] for c in changed],["scene-001"])
                (path/"short.mp4").write_bytes(b"corrected")
            with patch("story_audit.inspect_video",side_effect=[bad,bad,good]) as inspect, patch("audit_video.audit",audit):
                self.assertEqual(probe(out),75)
                self.assertEqual(recover_and_audit(out,audit=audit,patch=replace)["result"],"passed")
                self.assertEqual(inspect.call_count,3)
            with patch("story_audit.inspect_video",return_value=dict(bad,idle_seconds=12)), patch("audit_video.audit",audit):
                with self.assertRaisesRegex(ValueError,"idle story"):
                    probe(out)

    def test_release_checks_each_repair_budget(self):
        from youtube_stage import valid_repair_budget
        attempts=[dict(stage=s) for s in ("preflight","master") for _ in range(3)]
        self.assertTrue(valid_repair_budget(attempts))
        for stage in ("master","preflight","unknown"):
            self.assertFalse(valid_repair_budget(attempts+[dict(stage=stage)]))

    def test_clip_cannot_exhaust_master_encode_budget(self):
        from unittest.mock import patch
        from visual_recovery import native_clip_deadline
        with patch("visual_recovery.time.monotonic",return_value=100):
            self.assertEqual(native_clip_deadline(1000),820)
            self.assertEqual(native_clip_deadline(200),170)
            self.assertEqual(native_clip_deadline(99),99)

    def test_minimal_repairs_keep_global_limit(self):
        from visual_recovery import repair_targets
        rows=[dict(event_id=i,review_required=j==0) for i in range(6) for j in range(4)]
        self.assertEqual(repair_targets(rows),set())
        rows[1]["review_required"]=True
        self.assertEqual(repair_targets(rows),{0})
        rows[2]["review_required"]=True
        rows[4]["reason"]="blank_visual_region"
        rows[8]["visual_backend"]="wan"
        rows[12].update(reason="blank_visual_region",diagnostic_only=True)
        self.assertEqual(repair_targets(rows),{0,1,2})

    def test_native_recovery_rotates_grounded_focus(self):
        e=event("phone sends data to server")
        e.update(adaptive=True,prop="adaptive",native_primary="phone",
                 native_camera="establish",adaptive_actions=[],
                 adaptive_entities=[
                     dict(id="phone",name="phone",kind="phone",at=.1),
                     dict(id="server",name="server",kind="server",at=.6)])
        failed=[dict(row(e),frame=3)]
        with patch("grounded_recovery.revise",return_value=set()):
            first,_=repair_plan([e],failed,1,native_first=True,pre_render=True)
            second,_=repair_plan(first,failed,2,native_first=True,pre_render=True)
        self.assertEqual(first[0]["native_primary"],"phone")
        self.assertEqual(second[0]["native_primary"],"server")
        self.assertEqual(second[0]["spoken"],e["spoken"])

    def test_same_mesh_new_camera_gets_a_real_preview(self):
        e=event("phone")
        e.update(adaptive=True,prop="adaptive",native_primary="phone",
                 native_camera="tracking",adaptive_actions=[],
                 adaptive_entities=[dict(id="phone",name="phone",kind="phone",at=.1)])
        state=dict(events=[e],records={},cinematic_policy=True)
        cameras=[]
        def preview(out,state,deadline):
            current=state["events"][0]
            self.assertEqual(current["adaptive_entities"],e["adaptive_entities"])
            cameras.append(current["native_camera"])
            return [dict(row(e,cameras[-1]!="detail"),frame=f) for f in (4,12,20)]
        with tempfile.TemporaryDirectory() as directory, \
                patch("grounded_recovery.revise",return_value=set()), \
                patch("grounded_recovery.reconnect",return_value=set()), \
                patch("grounded_recovery.restore_context",return_value=set()), \
                patch("cinematic_policy.require"),patch("visual_recovery.assign_cuts"):
            preflight(Path(directory),state,preview=preview)
        self.assertEqual(cameras,["tracking","establish","detail"])

    def test_preflight_preserves_clean_scenes_and_skips_repeated_plan(self):
        from visual_recovery import plan_signature
        a=event("phone sends data",0,0)
        b=event("server stores record",1,4)
        state=dict(events=[a,b],records={})
        calls=[]
        def preview(out,state,deadline):
            mode=state["events"][0].get("native_variant")
            calls.append(mode)
            if mode=="regression":
                return [row(a,False)]*3+[row(b)]*3
            if mode=="fixed":
                return [row(a,False)]*3+[row(b,False)]*3
            return [row(a)]*3+[row(b,False)]*3
        def repair(events,failed,attempt,**kwargs):
            self.assertEqual(events[1],b)
            revised=copy.deepcopy(events)
            revised[0]["native_variant"]="regression" if attempt<3 else "fixed"
            revised[0]["correction_attempt"]=attempt
            return revised,[dict(event_id=a["scene_id"])]
        with tempfile.TemporaryDirectory() as directory, \
                patch("visual_recovery.repair_plan",side_effect=repair), \
                patch("visual_recovery.assign_cuts"):
            out=Path(directory)
            preflight(out,state,preview=preview)
            self.assertEqual(calls,[None,"regression","fixed"])
            self.assertEqual(state["events"][1],b)
            log=json.loads((out/"visual-recovery.json").read_text())
            self.assertEqual(log["attempts"][1]["skipped"],"repeated_or_unchanged_plan")
            self.assertEqual(log["preflight"],"passed")
        self.assertEqual(plan_signature([a]),plan_signature([dict(a,correction_attempt=3)]))

    def test_master_budget_is_independent_of_preflight(self):
        from visual_recovery import stage_attempts
        with tempfile.TemporaryDirectory() as directory:
            out=Path(directory)
            a=event("the resolver maps ip address to host name")
            (out/"prepared-state.json").write_text("{}")
            (out/"direction.json").write_text(json.dumps([a]))
            (out/"short.mp4").write_bytes(b"original")
            log=dict(attempts=[dict(stage="preflight",attempt=i,scenes=[]) for i in range(1,4)])
            (out/"visual-recovery.json").write_text(json.dumps(log))
            calls=[]
            def patch_video(out,state,events,changed,deadline):
                calls.append(changed)
                (out/"short.mp4").write_bytes(b"replacement")
            def audit(out):
                if not calls:raise SemanticFailure([row(a)]*3)
            result=recover_and_audit(out,audit=audit,patch=patch_video)
            self.assertEqual(stage_attempts(result,"preflight"),3)
            self.assertEqual(stage_attempts(result,"master"),1)
            self.assertEqual(result["attempts"][-1]["attempt"],1)
            self.assertEqual(result["result"],"passed")

    def test_classifier_cache_requires_identical_inputs(self):
        from visual_recovery import preview_verdict
        image=Image.new("RGB",(4,4))
        cache={}
        with patch("rendered_semantics.evaluate_image",return_value={"review_required":True}) as score:
            def check(text="tap",f=3):
                return preview_verdict(image,{"spoken":text},None,f,cache)
            check()["review_required"]=False
            self.assertTrue(check()["review_required"])
            check("swipe")
            check(f=4)
            image.putpixel((0,0),(255,0,0))
            check()
            self.assertEqual(score.call_count,4)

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

    def test_preview_schedule_preserves_absolute_motion_evidence(self):
        from world_plates import preview_schedule
        from rendered_semantics import preview_samples
        shots=[dict(first=0,stop=100,actions=[dict(at=1.2,kind="send",object_id="server")]),dict(first=100,stop=200)]
        world=dict(actions=[dict(frame=100,end=180,grasp=True)])
        rows=preview_schedule(shots,world,24)
        for shot,frames in zip(shots,rows):
            self.assertEqual(frames,sorted(set(frames)))
            self.assertEqual((frames[0],frames[-1]),(shot["first"],shot["stop"]-1))
            self.assertTrue({f for f,_,_ in preview_samples(shot)}.issubset(frames))
        self.assertTrue({100,110,120,130,140,150,160,170,180}.issubset(rows[1]))
        self.assertLess(sum(map(len,rows)),40)

    def test_full_preview_retry_budget_and_hard_stop(self):
        with tempfile.TemporaryDirectory() as path, patch("visual_recovery.time.monotonic") as clock:
            clock.return_value=0
            a=event("the dns server maps ip address to host name")
            deadlines=[]
            def preview(out,state,deadline):
                deadlines.append(deadline)
                clock.return_value+=196
                return [row(a,len(deadlines)==1)]*3
            preflight(Path(path),dict(events=[a]),preview=preview)
            self.assertEqual(deadlines,[1200,1200])
            with self.assertRaises(TimeoutError):
                preflight(Path(path),dict(events=[a]),preview=preview,seconds=100)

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

    def test_production_cli_catches_imported_semantic_failure(self):
        # GitHub invokes visual_recovery.py as __main__, whereas audit_video
        # imports the recovery module. This used to create two distinct
        # SemanticFailure classes, skipping recovery entirely.
        import runpy,sys,types
        from rendered_semantics import SemanticFailure as AuditFailure
        self.assertIs(AuditFailure,SemanticFailure)
        with tempfile.TemporaryDirectory() as path:
            out=Path(path);e=event("the device resolves a host name")
            (out/"prepared-state.json").write_text("{}")
            (out/"direction.json").write_text(json.dumps([e]))
            (out/"short.mp4").write_bytes(b"rejected")
            passed=[]
            def audit(_):
                passed.append(True)
                raise AuditFailure([row(e)]*3)
            with patch.dict(sys.modules,{"audit_video":types.SimpleNamespace(audit=audit)}), \
                 patch.object(sys,"argv",["visual_recovery.py","--out",str(out)]), \
                 patch("mechanism_visual.build",return_value=None), self.assertRaises(AuditFailure):
                runpy.run_path(str(Path(__file__).with_name("visual_recovery.py")),run_name="__main__")
            log=json.loads((out/"visual-recovery.json").read_text())
            self.assertEqual(log["result"],"rejected")
            self.assertEqual(log["failure_reason"],"no_grounded_safe_replacement")
            self.assertEqual(len(passed),1)

    def test_public_wifi_failed_clauses_use_grounded_context_not_phone(self):
        lines=[
            "public wi fi and suddenly your internet cuts out",
            "how does your device know when",
            "to reconnect and what state changes occur",
            "when you resume an interrupted operation your device must",
            "quickly negotiate a new link with the",
            "wi fi access point",
            "the wi fi access point responds with a new",
            "link negotiation request",
            "your device sends its network configuration"]
        events=[event(line,i,i*4,prop="media:wi fi") for i,line in enumerate(lines)]
        for e in events:e["editorial"]=True
        revised,changed=repair_plan(events,[row(events[i]) for i in (1,3,7)],2)
        self.assertEqual({r["event_id"] for r in changed},{events[i]["scene_id"] for i in (1,3,7)})
        self.assertTrue(all(revised[i]["topology"]=="mechanism" for i in (1,3,7)))
        self.assertIn("request",{n["id"] for n in revised[7]["mechanism"]["nodes"]})
        from mechanism_visual import mentions
        self.assertEqual({m["id"] for m in mentions(event("wi fi access point and access point")["spoken"])},{"access point"})
        self.assertIn("Resume",{a["label"] for a in revised[3]["mechanism"]["actions"]})
        select(events,{})
        self.assertTrue(all(events[i]["shot"]=="architecture" for i in (1,3,7)))
        self.assertEqual(events[5]["shot"],"real_world")
        prompts=score_prompts(next(c for c in cuts_for(events) if c["event_id"]==events[1]["scene_id"]),
                             lines[1])
        self.assertIn("public wi fi",prompts[1])
        self.assertIn(lines[1],prompts[1])
        self.assertIn("blank",prompts[2])
        # Session state is a reusable concept, beyond Wi-Fi.
        for text in ("the database resumes an interrupted operation",
                     "the payment resumes an interrupted operation",
                     "the application resumes an interrupted operation"):
            v=build(event(text))
            self.assertIn("state",{n["role"] for n in v["nodes"]})
            self.assertIn("Resume",{a["label"] for a in v["actions"]})

    def test_preview_positions_match_master_and_cpu_cost_is_bounded(self):
        from rendered_semantics import preview_samples,action_samples
        from world_plates import preview_settings,native_settings
        shot=dict(first=101,stop=149,actions=[])
        self.assertEqual({f for f,_,_ in preview_samples(shot)},
                         {r["frame"] for r in action_samples(shot,shot["first"],24,multi=True)})
        with patch.dict("os.environ",{"SCALEWORLD_RENDER_PROFILE":"hosted",
                                      "SCALEWORLD_NATIVE_ENGINE":"EEVEE","SCALEWORLD_NATIVE_SAMPLES":"12"}):
            config=preview_settings()
            self.assertEqual(native_settings()["engine"],"EEVEE")
            self.assertEqual(config["engine"],"CYCLES")
            self.assertEqual(config["samples"],6)
            self.assertEqual((config["width"],config["height"]),(180,320))
            self.assertEqual(config["device"],"CPU")

    def test_real_master_patch_preserves_frame_and_audio_packet_clock(self):
        import hashlib,shutil,subprocess,time
        from visual_recovery import media_clock,patch_master
        from master import graphics
        if not all(shutil.which(cmd) for cmd in ("ffmpeg","ffprobe")):
            self.skipTest("Requires FFmpeg")
        with tempfile.TemporaryDirectory() as path:
            out=Path(path);v=out/"short.mp4"
            # Short synthetic source, two disjoint odd-length replacement ranges.
            subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i",
                "testsrc2=size=1080x1920:rate=24:duration=3.125","-f","lavfi","-i",
                "sine=frequency=330:sample_rate=48000:duration=3.125","-c:v","libx264",
                "-threads","2","-preset","ultrafast","-pix_fmt","yuv420p","-c:a","aac",v],check=True)
            a=event("device sends data",0,.5);a["end"]=29/24
            b=event("server reads record",1,43/24);b["end"]=60/24
            for e in (a,b):apply(e,build(e,attempt=1))
            events=[a,b]
            changed=[dict(event_id=e["scene_id"],first=math.ceil(e["start"]*24),stop=math.ceil(e["end"]*24)) for e in events]
            graphics(out,[0,3.125],[(0,3.125,[(0,.5,"Example")])],events)
            (out/"direction.json").write_text(json.dumps(events))
            (out/"review.json").write_text("{}")
            deadline=time.monotonic()+120
            before=media_clock(v,deadline)
            def audio_hash():
                return subprocess.check_output(["ffmpeg","-v","error","-i",v,"-map","0:a:0",
                    "-c:a","copy","-f","hash","-hash","sha256","-"])
            audio=audio_hash()
            # The fixture is shorter than a real episode; only skip the
            # episode-length/full quality verifier, not FFmpeg or clock checks.
            with patch("render.verify",side_effect=lambda out:hashlib.sha256(v.read_bytes()).hexdigest()), \
                 patch("thumbnail_optimizer.select"):
                patch_master(out,{},events,changed,deadline)
            self.assertEqual(media_clock(v,deadline),before)
            self.assertEqual(int(before[0]["nb_frames"]),75)
            self.assertEqual(audio_hash(),audio)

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



class NativeRetryTests(unittest.TestCase):
    def test_local_narration_does_not_borrow_server(self):
        words=[["energy",3],["usage",3.3]]
        shot=dict(subject="adaptive",first=72,words=words,context_words=[["api",0],["server",.2]]+words,
                  adaptive_entities=[dict(id="x",name="battery",kind="semantic_energy",at=3)],native_primary="x")
        prompts=score_prompts(shot,"energy usage",frame=77)
        self.assertIn("energy usage",prompts[1])
        self.assertNotIn("server",prompts[1])
        self.assertNotIn("battery",prompts[1])
        self.assertIn("blank",prompts[2])

    def test_recording_camera_keeps_actor_during_repair(self):
        e=event("security cameras can record")
        e.update(adaptive=True,native_primary="camera",adaptive_actions=[dict(kind="record",actor="camera")],
                 adaptive_entities=[dict(id="camera",kind="camera",name="security cameras",at=.1),
                                    dict(id="record",kind="semantic_record",name="record",at=.6)])
        fixed,_=repair_plan([e],[dict(row(e),frame=15)],1,native_first=True,pre_render=True)
        self.assertEqual(fixed[0]["native_primary"],"camera")
        self.assertEqual(fixed[0]["adaptive_actions"],e["adaptive_actions"])

    def test_single_subject_last_retry_avoids_repeat_macro(self):
        e=event("the phone lights up")
        e.update(adaptive=True,native_primary="phone",native_camera="detail",
                 adaptive_entities=[dict(id="phone",kind="phone",name="phone",at=.1)])
        fixed,_=repair_plan([e],[dict(row(e),frame=15)],3,native_first=True,pre_render=True)
        self.assertEqual(fixed[0]["native_variant"],"action")
        self.assertEqual(fixed[0]["native_camera"],"tracking")

    def test_preview_cache_invalidates_camera_and_world(self):
        from world_plates import preview_keys
        shots=[dict(first=i,stop=i+24,camera="tracking",actions=[]) for i in (0,24)]
        def keys(world):
            return preview_keys(shots,world,24,dict(samples=12),[])
        old=keys({"layout":"studio"})
        shots[1]["camera"]="detail"
        new=keys({"layout":"studio"})
        self.assertEqual(new[12],old[12])
        self.assertNotEqual(new[36],old[36])
        self.assertNotEqual(new[12],keys({"layout":"office"})[12])

    def test_timeout_records_failed_pass_without_publishing(self):
        def timed_out(out,state,deadline):
            raise __import__("subprocess").TimeoutExpired(["blender"],90)
        with tempfile.TemporaryDirectory() as path:
            with self.assertRaises(__import__("subprocess").TimeoutExpired):
                preflight(Path(path),dict(events=[]),preview=timed_out)
            report=json.loads((Path(path)/"visual-recovery.json").read_text())
            self.assertEqual(report["preflight"],"failed")
            self.assertEqual(report["failure"]["type"],"TimeoutExpired")

if __name__=="__main__":unittest.main()



class PacketClockTests(unittest.TestCase):
    def test_copy_preserves_partial_aac_packet_hidden_by_edit_list(self):
        import subprocess, time
        from visual_recovery import media_clock, original_audio_input, raw_audio_hash
        from native_repair import audio_hash
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/"original.mp4"
            dst=Path(d)/"muxed.mp4"
            deadline=time.monotonic()+30
            # 96 AAC frames plus the same 16-sample tail as run 52801837456.
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=s=64x64:r=24:d=2.1",
                "-f","lavfi","-i","sine=frequency=330:sample_rate=48000",
                "-af","atrim=end_sample=98320","-c:a","aac","-c:v","libx264",src],check=True)
            subprocess.run(["ffmpeg","-v","error","-i",src,*original_audio_input(src,deadline),
                "-map","0:v","-map","1:a:0","-c","copy",dst],check=True)
            for measure in (media_clock,raw_audio_hash,audio_hash):
                self.assertEqual(measure(src,deadline),measure(dst,deadline))


class SharedSamplingTests(unittest.TestCase):
    def test_all_actions_and_colliding_phases_match_master(self):
        from rendered_semantics import preview_samples,action_samples
        shot=dict(first=794,stop=883,actions=[
            dict(at=35.81854,kind="confirm",object_id="delivery"),
            dict(at=36.2,kind="send",object_id="phone")],
            display_cue=dict(family="chat",at=34.5,fps=24))
        preview=preview_samples(shot)
        master=action_samples(shot,794,24,include_after=True,include_before=True,multi=True)
        expected=[(s["frame"],s["action"],s.get("phase","onset" if s["action"] else "midpoint"))
                  for s in master]
        self.assertCountEqual(preview,expected)
        self.assertEqual({phase for f,_,phase in preview if f==860},{"late","onset"})
        self.assertEqual(sum(phase=="after" for _,_,phase in preview),2)
        self.assertIn((828,None,"display"),preview)

    def test_no_motion_and_blank_frames_remain_blocking(self):
        from rendered_semantics import check_motion
        action=dict(at=.5,kind="send",object_id="phone")
        img=Image.new("RGB",(80,120),"blue")
        prior={}
        before=dict(reason="blank_visual_region")
        check_motion(img,action,"before",prior,before)
        self.assertTrue(before["review_required"])
        after=dict(reason="pass",review_required=False)
        self.assertEqual(check_motion(img,action,"after",prior,after),0)
        self.assertEqual(after["reason"],"no_visible_action_change")
        self.assertTrue(after["review_required"])

    def test_recheck_combined_plan_without_copying_shared_edits(self):
        a,b,c=[dict(event("phone sends data",i,3*i),adaptive=True) for i in range(3)]
        state=dict(events=[a,b,c])
        calls=[]
        def preview(out,state,deadline):
            x,y,z=state["events"]
            calls.append((x.get("native_camera"),y.get("native_camera"),z.get("detail")))
            return [row(x,not x.get("native_camera"))]*3+[row(y,not y.get("native_camera"))]*3+[row(z,z!=c)]*3
        def repair(events,failed,attempt,**kwargs):
            revised=copy.deepcopy(events)
            if attempt==1:
                revised[0]["native_camera"]="detail"
                revised[2]["detail"]="unwanted change"
            else:
                self.assertEqual({r["event_id"] for r in failed},{b["scene_id"]})
                self.assertEqual(revised[2],c)
                revised[1]["native_camera"]="tracking"
            return revised,[dict(event_id=r["event_id"]) for r in failed]
        with tempfile.TemporaryDirectory() as d,patch("visual_recovery.repair_plan",side_effect=repair),patch("visual_recovery.assign_cuts"):
            preflight(Path(d),state,preview=preview)
        self.assertEqual(len(calls),3)
        self.assertEqual(calls[-1],("detail","tracking",c["detail"]))


class RenderedVerifierTests(unittest.TestCase):
    def test_openclip_scores_are_relative_and_do_not_bypass_negative_prompts(self):
        from rendered_semantics import VISUAL_MODEL
        img=Image.effect_noise((224,398),64).convert("RGB")
        shot=dict(subject="phone",words=[("phone",0)])
        self.assertTrue(VISUAL_MODEL.startswith("open_clip:"))
        for winner,expected in [(-8,False),(-2,True),(-1,True)]:
            with patch("rendered_semantics.score_frame",side_effect=lambda image,prompts:
                    [-1,-2]+[winner]*(len(prompts)-2)) as score:
                result=evaluate_image(img,shot)
                self.assertEqual(result["visual_model"],VISUAL_MODEL)
                self.assertEqual(result["review_required"],expected)
                score.assert_called_once()
        with patch("rendered_semantics.score_frame",side_effect=OSError("missing weights")):
            with self.assertRaises(OSError):
                evaluate_image(img,shot)
