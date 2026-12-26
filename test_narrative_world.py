"""Deterministic continuous staging, physical scale, and narrated state changes."""
import copy
import unittest
from adaptive_storyboard import compile_episode
from visual_recovery import assign_cuts
from test_adaptive_storyboard import sample
from entity_world import compile_world,snapshot
from cinematic_finish import world_camera
from narrative_world import contact_point,position

def episode(*lines):
    events=compile_episode(sample(lines),{})
    shots=assign_cuts(events)
    return events,shots,compile_world(shots,24)["episode"]

class NarrativeWorld(unittest.TestCase):
    def test_continuous_road_and_persisted_position(self):
        _,shots,w=episode("The vehicle drives along the road","The vehicle brakes")
        self.assertEqual(w["story_set"]["kind"],"road")
        a,b=w["actions"]
        car=next(e for e in w["entities"] if e["id"]==a["target"])
        self.assertEqual(position(w,car,a["frame"]),position(w,car,a["frame"]-1))
        self.assertGreater(position(w,car,a["end"])[0]-car["position"][0],1.0)
        self.assertGreaterEqual(position(w,car,b["frame"])[0],position(w,car,a["frame"])[0])
        self.assertEqual(snapshot(w,b["end"])[car["id"]]["position"],list(position(w,car,b["end"])))
        self.assertEqual(position(w,car,b["end"]+100),position(w,car,b["end"]))
        self.assertNotEqual(world_camera(w,shots[0],a["frame"],"midnight teal")["target"],
                            world_camera(w,shots[0],a["end"],"midnight teal")["target"])
    def test_handled_object_and_interaction_coverage(self):
        events,shots,w=episode("A developer carefully taps the phone","The phone opens the dashboard")
        a=w["actions"][0]
        phone=next(e for e in w["entities"] if e["id"]==a["target"])
        actor=next(e for e in w["entities"] if e["id"]==a["actor"])
        self.assertTrue(a["contact"])
        self.assertEqual(phone["handled_by"],actor["id"])
        self.assertLess(phone["physical_scale"],.3)
        self.assertEqual(position(w,phone,0),position(w,phone,shots[-1]["stop"]))
        self.assertGreater(contact_point(w,phone,a["frame"],"tap")[2],.96)
        self.assertEqual(world_camera(w,shots[0],0,"midnight teal")["entities"],[actor["id"]])
        self.assertEqual(set(world_camera(w,shots[0],a["frame"]+2,"midnight teal")["entities"]),{actor["id"],phone["id"]})
        from semantic_plan import cuts_for
        reviewed=cuts_for(events)
        self.assertEqual(reviewed[0]["gesture"],shots[0]["gesture"])
    def test_install_at_word_onset_and_hold(self):
        _,_,w=episode("The engineer installs the chip","The chip processes data")
        a=w["actions"][0]
        e=next(e for e in w["entities"] if e["id"]==a["target"])
        self.assertEqual(a["kind"],"install")
        self.assertFalse(snapshot(w,a["frame"]-1)[e["id"]]["visible"])
        self.assertTrue(snapshot(w,a["frame"])[e["id"]]["visible"])
        self.assertGreater(position(w,e,a["frame"])[2],position(w,e,a["end"])[2])
        self.assertEqual(position(w,e,a["end"]+80),position(w,e,a["end"]))
    def test_network_does_not_become_road_or_phone(self):
        _,_,w=episode("The DNS resolver maps the hostname","The server sends a response")
        self.assertNotEqual(w["story_set"]["kind"],"road")
        self.assertNotIn("phone",{e["kind"] for e in w["entities"]})
        self.assertTrue(all(not e.get("physical_scale") for e in w["entities"]))
    def test_named_device_interface_stays_on_same_device(self):
        _,shots,w=episode("A developer carefully taps the phone","The phone opens the dashboard")
        cue=shots[1]["display_cue"]
        self.assertEqual(cue["view"],"dashboard")
        self.assertEqual(shots[1]["display_id"],"phone")
        from native_screen import prompt,evaluate
        phone=next(e for e in w["entities"] if e["id"]=="phone")
        self.assertIn("dashboard",prompt(shots[1],shots[1]["stop"]-1))
        self.assertEqual(evaluate(phone,shots[1]["stop"]-1)[2][1],"done")
        self.assertEqual(world_camera(w,shots[1],shots[1]["stop"]-1,"midnight teal")["entities"],["phone"])
    def test_theme_changes_physical_accents_not_skin(self):
        from visual_theme import recolor
        a,b="midnight teal","warm copper";rgb=(.2,.3,.4)
        self.assertNotEqual(recolor(a,"Automotive painted enamel",rgb),recolor(b,"Automotive painted enamel",rgb))
        self.assertNotEqual(recolor(a,"Adaptive teal.001",rgb),recolor(b,"Adaptive teal.001",rgb))
        self.assertEqual(recolor(a,"Human skin warm neutral",rgb),rgb)
    def test_replay_and_plan_determinism(self):
        e,shots,w=episode("The vehicle drives along the road","The vehicle brakes")
        other=compile_world(copy.deepcopy(shots),24)["episode"]
        self.assertEqual(w,other)
        self.assertEqual(snapshot(w,35),snapshot(other,35))

if __name__=="__main__":unittest.main()
