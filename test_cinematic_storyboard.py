import math
import unittest
from unittest.mock import patch
from director import tokens
from world_plates import motion_plan, native_settings
from rendered_semantics import flags,action_samples
from tech_scenes import persistent_clock


def event(text,start=0,interval=.3,prop="wearable",scope="episode"):
    spoken=[(word,start+index*interval) for index,word in enumerate(tokens(text))]
    return dict(shot="real_world",prop=prop,at=start,start=start,
                end=start+len(spoken)*interval,spoken=spoken,continuity_id=scope)


class CinematicStoryboardTests(unittest.TestCase):
    def test_context_cuts_override_repeated_product_storyboard(self):
        e=event("Smart glasses collect personal data and a court order could halt sales")
        e["context_plan"]=[dict(index=0,at=0,scene="wearable",evidence="smart glasses")]
        plan=list(motion_plan([e]))
        self.assertEqual([s["subject"] for s in plan],["wearable","privacy","legal","retail"])
        for shot in plan[1:]:
            self.assertEqual(shot["first"], math.ceil(shot["at"]*24))
        self.assertEqual(sum(s["stop"]-s["first"] for s in plan),math.ceil(e["end"]*24))
        self.assertEqual([s["stop"] for s in plan[:-1]],[s["first"] for s in plan[1:]])

    def test_context_after_gap_restores_identity_and_state(self):
        a=event("The database records data",prop="storage")
        b=event("Smart glasses capture images",start=3,prop="wearable")
        c=event("The database returns data",start=6,prop="storage")
        plan=list(motion_plan([a,b,c]))
        self.assertEqual(plan[-1]["scene_origin"],0)
        self.assertEqual(plan[-1]["state_before"]["database"]["state"],"recorded")
        self.assertEqual(plan[-1]["state_after"]["database"]["interactions"],2)

    def test_independent_episodes_do_not_share_state(self):
        a=event("The database records data",prop="storage",scope="a")
        b=event("The database returns data",start=3,prop="storage",scope="b")
        plan=list(motion_plan([a,b]))
        self.assertEqual(plan[-1]["state_before"],{})
        self.assertEqual(plan[-1]["scene_origin"],72)

    def test_transfer_does_not_restart_on_next_sentence(self):
        a=event("The database writes data",prop="storage")
        b=event("The database remains ready",start=a["end"],prop="storage")
        plan=list(motion_plan([a,b]))
        self.assertEqual(persistent_clock(plan,plan[-1],3,24),(1,-1))

    def test_narration_must_win_independently(self):
        self.assertTrue(flags([28,12,18,15])["review_required"])
        self.assertFalse(flags([28,23,18,15])["review_required"])
        samples=action_samples(dict(first=0,stop=48,actions=[dict(at=.5,kind="scan",object_id="face")]),
                               0,24,True)
        self.assertTrue(any(s.get("phase")=="after" for s in samples))

    def test_native_config_is_bounded(self):
        with patch.dict("os.environ",{"SCALEWORLD_NATIVE_WIDTH":"1080","SCALEWORLD_NATIVE_SAMPLES":"16"}):
            self.assertEqual(native_settings()["height"],1920)
        with patch.dict("os.environ",{"SCALEWORLD_NATIVE_WIDTH":"9999"}):
            self.assertRaises(ValueError,native_settings)

    def test_full_regression_routes_every_script(self):
        from regression_100 import build_case,full_events
        cases=[build_case(i) for i in range(100)]
        events=list(full_events(cases))
        plan=list(motion_plan(events,4))
        self.assertEqual({s["continuity_id"] for s in plan},{c["event"]["continuity_id"] for c in cases})
        self.assertGreater(len(plan),100)
        self.assertTrue(all(not s["subject"].startswith("media:") for s in plan))


if __name__=="__main__":
    unittest.main()
