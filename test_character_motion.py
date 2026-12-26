"""Narration-driven physical choreography, no Blender or network needed."""
import math
import unittest
from character_motion import gait,grasp,walk_offset
from test_narrative_world import episode
from narrative_world import position,contact_point
from cinematic_finish import world_camera
from entity_world import snapshot
from human_actor import appearance

class CharacterMotionTests(unittest.TestCase):
    def story(self):
        return episode("The engineer walks to the phone","The engineer lifts the phone",
                       "The engineer places the phone on the desk")
    def test_word_clock_and_fixed_support(self):
        _,shots,w=self.story()
        a=next(a for a in w["actions"] if a["kind"]=="walk")
        e=next(e for e in w["entities"] if e["id"]==a["actor"])
        self.assertEqual(a["frame"],math.ceil(a["at"]*24))
        self.assertEqual(position(w,e,a["frame"]-1),position(w,e,a["frame"]))
        self.assertGreater(math.dist(position(w,e,a["end"]),position(w,e,a["frame"])),.35)
        self.assertEqual(position(w,e,a["end"]),position(w,e,shots[-1]["stop"]))
        mid=(a["frame"]+a["end"])//2
        self.assertEqual(world_camera(w,shots[0],mid,"midnight teal")["style"],"walk_tracking")
        # Root moves while the first stance foot's world position is fixed.
        yaw=e["yaw"];c,s=math.cos(yaw),math.sin(yaw)
        def planted(f,side):
            x,y=walk_offset(w,e,f);dx,dy,z=gait(w,e,f)["feet"][side]
            return x+c*dx-s*dy,y+s*dx+c*dy,z
        for f in range(a["frame"],mid+1):
            self.assertLess(math.dist(planted(f,"r"),planted(a["frame"],"r")),1e-6)
        for f in range(mid,a["end"]+1):
            self.assertLess(math.dist(planted(f,"l"),planted(mid,"l")),1e-6)
    def test_handheld_state_replays_and_releases(self):
        _,shots,w=self.story()
        lift=next(a for a in w["actions"] if a["kind"]=="lift")
        place=next(a for a in w["actions"] if a["kind"]=="place")
        e=next(e for e in w["entities"] if e["id"]==lift["target"])
        base=position(w,e,lift["frame"]-1)
        self.assertEqual(position(w,e,lift["frame"]),base)
        lifted=position(w,e,lift["end"])
        self.assertGreater(lifted[2]-base[2],.20)
        self.assertEqual(position(w,e,place["frame"]-1),lifted)
        self.assertEqual(grasp(w,e,place["frame"]-1)["engagement"],1.)
        self.assertEqual(position(w,e,place["end"]),base)
        self.assertEqual(grasp(w,e,place["end"])["engagement"],0.)
        self.assertEqual(snapshot(w,place["end"])[e["id"]]["position"],list(base))
        self.assertEqual(position(w,e,lift["frame"]-1),base)
        self.assertEqual(world_camera(w,shots[1],lift["end"]-1,"midnight teal")["style"],"grasp_interaction")
        self.assertEqual(set(world_camera(w,shots[1],lift["end"]-1,"midnight teal")["entities"]),{lift["target"],lift["actor"]})
    def test_explicit_physical_verbs_not_metaphors_or_negation(self):
        for texts in [("The engineer walks through a process","The server processes data"),
                      ("The engineer does not lift the chip","The chip stores data"),
                      ("The price rises","The bank places an order")]:
            _,_,w=episode(*texts)
            self.assertFalse(any(a["kind"] in {"walk","lift","place"} for a in w["actions"]))
    def test_lift_chip_not_only_phone(self):
        _,_,w=episode("The technician lifts the chip","The technician places the chip")
        a=next(a for a in w["actions"] if a["kind"]=="lift")
        e=next(e for e in w["entities"] if e["id"]=="chip")
        self.assertTrue(a["grasp"])
        self.assertGreater(contact_point(w,e,a["end"],"hold")[2],1.12)
    def test_placement_without_prior_grasp_never_lifts_previous_shot(self):
        _,_,w=episode("The phone displays data","The engineer places the phone on the desk")
        a=next(a for a in w["actions"] if a["kind"]=="place")
        e=next(e for e in w["entities"] if e["id"]=="phone")
        self.assertFalse(e.get("initial_grasp",False))
        self.assertEqual(grasp(w,e,a["frame"]-1)["lift"],0.)
        self.assertEqual(grasp(w,e,a["frame"])["lift"],0.)
        self.assertEqual(grasp(w,e,a["end"])["lift"],0.)
    def test_appearance_is_stable_and_varied(self):
        names=("engineer","developer","technician","researcher","customer","person")
        self.assertEqual(appearance(names[0]),appearance(names[0]))
        self.assertGreater(len({appearance(n)["shirt"] for n in names}),2)
        self.assertGreater(len({appearance(n)["skin"] for n in names}),2)

if __name__=="__main__":unittest.main()
