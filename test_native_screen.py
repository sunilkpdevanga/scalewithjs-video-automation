import unittest
from test_actions import CASES
from test_adaptive_storyboard import sample, compile_episode, assign_cuts, compile_world
from native_screen import evaluate


def cases():
    yield ["You like a photo on your smartphone","The heart lights up instantly"],"light"
    for starts,ends in CASES.values():
        for start in starts:
            for end,expected in ends.items():
                yield ["On your phone you "+start,end],expected


def prepare(lines):
    plan=assign_cuts(compile_episode(sample(lines),{}))
    world=compile_world(plan,24)["episode"]
    return next(e for e in world["entities"] if e["id"]=="phone"),plan


class Screens(unittest.TestCase):
    def test_pay_button_and_uncertain_retry(self):
        from device_actions import device_story
        def shot(line,start=0):
            return dict(shot="real_world",spoken=list(zip(line.split(),range(start,start+20))))
        result=device_story([shot("your phone freezes just after you tap pay"),
                             shot("the shop sees no confirmation so should you tap again",8),
                             shot("a timed out request can hide a completed payment"),
                             shot("should you tap again")],{})
        self.assertEqual(result[0]["family"],"checkout")
        self.assertEqual(result[0]["beats"],[("press",6)])
        self.assertEqual(result[1]["beats"],[("busy",12)])
        self.assertEqual(set(result),{0,1})
        self.assertEqual(result[1]["pending_since"],result[0]["at"])
        self.assertFalse(device_story([shot("you pay attention to the phone")],{}))

    def test_dashboard_respects_spoken_clock_and_device(self):
        from native_screen import dashboard_state,dashboard_cues
        plan=[dict(entity_ids=["handset"],words=[("privacy",.5),("storage",1.01)]),
              dict(entity_ids=["other"],words=[("apps",2)])]
        cues=dashboard_cues(plan,"handset",24)
        self.assertEqual(cues,[(12,"Privacy"),(25,"Storage")])
        self.assertEqual(dashboard_state(cues,50),("Storage",1))
        self.assertEqual(dashboard_state(cues,24),("Privacy",1))
        self.assertEqual(dashboard_state(cues,25),("Storage",0))
        self.assertEqual(dashboard_state(cues,11),("Apps",1))


    def test_notifications_use_existing_handset(self):
        from adaptive_storyboard import bind_device_views
        from native_screen import dashboard_cues
        phone=dict(id="p",name="iphone",kind="phone")
        event=dict(adaptive_entities=[dict(kind="semantic_layer",name="notifications",
            anchor="notifications",at=2,index=0)],spoken=[("notifications",2)])
        bind_device_views([event])
        self.assertEqual(event["adaptive_entities"][0]["kind"],"semantic_layer")
        bind_device_views([dict(adaptive_entities=[phone]),event])
        self.assertEqual(event["native_primary"],"p")
        self.assertEqual(dashboard_cues([dict(entity_ids=["p"],words=event["spoken"])],"p",24),
                         [(48,"Notifications")])

    def test_results(self):
        for lines,expected in cases():
            with self.subTest(lines=lines):
                e,p=prepare(lines)
                self.assertEqual([s.get("display_id") for s in p],["phone"]*2)
                cue,t,pose=evaluate(e,p[-1]["stop"]-1)
                self.assertEqual(pose[0 if expected=="light" else 1],expected)

    def test_light_on_spoken_frame(self):
        import math
        from rendered_semantics import action_samples
        e,plan=prepare(next(cases())[0])
        shot=plan[-1]
        f=math.ceil(24*shot["display_cue"]["at"])
        self.assertFalse(evaluate(e,f-1)[2][4])
        self.assertTrue(evaluate(e,f)[2][4])
        self.assertIn(f,{x["frame"] for x in action_samples(shot,shot["first"],24)})

    def test_carry_until_outcome(self):
        import math
        e,plan=prepare(["On your phone you tap pay at checkout","The bank declined it"])
        f=math.ceil(plan[-1]["display_cue"]["at"]*24)
        self.assertEqual(evaluate(e,f-1)[2][1],"busy")
        self.assertEqual(evaluate(e,f)[2][1],"error")

    def test_master_and_hosted_frames(self):
        from semantic_plan import cuts_for
        from hosted_render import sample_offsets
        from native_screen import checkpoints
        events=compile_episode(sample(next(cases())[0]),{})
        assign_cuts(events)
        shots=cuts_for(events)
        world=compile_world(shots,24)["episode"]
        frames=sample_offsets(shots,world,2)
        for shot in shots:
            self.assertTrue(checkpoints(shot))
            for f in checkpoints(shot):
                self.assertTrue(set(range(f-1,f+7)).issubset(frames))

    def test_software_lifecycle_from_rejected_narration(self):
        import math
        from native_screen import checkpoints,prompt
        from rendered_semantics import preview_samples
        lines=["Why do Android phones sometimes","crash when updating",
               "They can get stuck in an update loop rebooting endlessly",
               "The Android phones restart","It triggers an endless reboot loop"]
        events=compile_episode(sample(lines),{"title":"Android phones"})
        shots=assign_cuts(events)
        world=compile_world(shots,24)["episode"]
        e=next(e for e in world["entities"] if e["kind"]=="phone")
        self.assertEqual([s.get("display_id") for s in shots[1:]],[e["id"]]*4)
        crash,loop,_,last=shots[1:]
        for s in (crash,loop,last):
            self.assertTrue(checkpoints(s))
            for action,t in s["display_cue"]["beats"]:
                f=math.ceil(t*24)
                self.assertEqual(evaluate(e,f)[2][1],action)
                self.assertIn(f,checkpoints(s))
                self.assertIn(f,{sample[0] for sample in preview_samples(s)})
        f=math.ceil(crash["display_cue"]["at"]*24)
        self.assertEqual(evaluate(e,f-1)[2][1],"idle")
        self.assertEqual(evaluate(e,crash["stop"]-1)[2][1],"crashed")
        self.assertIn("red error cross",prompt(crash,f))
        self.assertIn("resetting progress bar",prompt(last,last["stop"]-1))

    def test_lifecycle_scoped_to_device_not_transfer(self):
        from native_screen import bind
        from lifecycle_screen import beats
        self.assertEqual(beats([("not",.1),("restarting",.5)]),[])
        self.assertEqual(beats([("can",.1),("t",.2),("update",.3),("system",.5)]),[])
        self.assertEqual(beats([("updates",.2),("contact",.5)]),[])
        entities={"phone":dict(id="phone",kind="phone"),"file":dict(id="file",kind="semantic_record")}
        shot=dict(first=0,stop=90,entity_ids=["file","phone"],words=[("update",.2),("file",.6),("sent",1.0)])
        bind([shot],entities,24)
        self.assertNotEqual(shot.get("display_cue",{}).get("family"),"lifecycle")
        payment=dict(first=0,stop=144,entity_ids=["phone"],
            words=list(zip("your phone freezes just after you tap pay".split(),[i*.5 for i in range(8)])))
        bind([payment],{"phone":dict(id="phone",kind="phone")},24)
        self.assertEqual(payment["display_cue"]["family"],"checkout")

    def test_native_lifecycle_recipes_across_device_types(self):
        for device in ("phone","tablet","laptop"):
            from native_screen import bind
            entities={device:dict(id=device,kind=device)}
            shots=[dict(first=0,stop=72,entity_ids=[device],words=[("firmware",.1),("updating",.5),("crashed",1.5)]),
                   dict(first=72,stop=144,entity_ids=[device],words=[("restarting",3.5),("recovered",4.5)])]
            bind(shots,entities,24)
            e=entities[device]
            self.assertEqual(evaluate(e,12)[2][1],"updating")
            self.assertEqual(evaluate(e,36)[2][1],"crashed")
            self.assertEqual(evaluate(e,83)[2][1],"crashed")
            self.assertEqual(evaluate(e,84)[2][1],"restarting")
            self.assertEqual(evaluate(e,108)[2][1],"recovered")

    def test_reboot_loop_resets_real_progress_mesh(self):
        from lifecycle_screen import animate
        from types import SimpleNamespace
        class Object(dict):
            def __init__(self):
                super().__init__(part="LifeProgress");self.name="LifeProgress"
                self.scale=SimpleNamespace(x=1)
                self.location=SimpleNamespace(x=0,y=0)
        def fraction(t):
            obj=Object()
            animate(obj,None,("lifecycle","loop",t,None))
            return obj.scale.x,obj.location.x
        near_end=fraction(.90)
        after_reset=fraction(1.05)
        self.assertGreater(near_end[0],.8)
        self.assertLess(after_reset[0],.15)
        self.assertLess(after_reset[1],near_end[1])
