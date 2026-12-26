"""Original bounded component motion channels applied to arbitrary physical assets."""
import copy,unittest
from adaptive_storyboard import validate_recipe,compile_episode
from test_actor_direction import case_recipe
from test_adaptive_storyboard import sample
from entity_world import compile_world
from visual_recovery import assign_cuts
from custom_motion import amount_at

def recipe():
    r=case_recipe();r.pop("hinge")
    r["motions"]=[[3,4,0,2,28,0,0,0]]
    return r

class CustomMotionTests(unittest.TestCase):
    def test_validated_groups_and_invalid_motion_rejected(self):
        parts=validate_recipe(recipe());self.assertEqual([i for i,p in enumerate(parts) if p.get("motions")],[3,4])
        for motions in ([[0,4,0,2,28,0,0,0]],[[3,4,0,3,28,0,0,0]],
                        [[3,4,0,2,500,0,0,0]],[[3,4,1,2,90,99,99,99]],
                        [[3,4,0,2,28,0,0,0],[3,3,0,2,28,0,0,0]]):
            with self.subTest(motions=motions),self.assertRaises(ValueError):
                validate_recipe(dict(recipe(),motions=motions))
    def test_state_replayed_on_narration_clock(self):
        def infer(prompt,seed,schema):
            if "entities" in schema["properties"]:return {"entities":[{"name":"sensor case","role":"custom"}]}
            return recipe()
        plan=assign_cuts(compile_episode(sample(["The sensor case opens","The sensor case closes"]),{},infer))
        w=compile_world(plan,24)["episode"];a,b=w["actions"]
        part=next(e for e in w["entities"] if e["kind"]=="custom")["recipe"][3]
        ch=part["motions"][0]
        self.assertEqual(amount_at(ch,w["actions"],a["frame"]-1),0.)
        self.assertGreater(amount_at(ch,w["actions"],a["end"]),.02)
        self.assertEqual(amount_at(ch,w["actions"],b["end"]),0.)
        self.assertEqual(amount_at(ch,w["actions"],a["frame"]),0.)
        self.assertEqual(amount_at(ch,copy.deepcopy(w["actions"]),a["end"]),ch["amount"])
    def test_spin_and_spread_are_independent_state_channels(self):
        events=[dict(kind="rotate",frame=5,end=15),dict(kind="disassemble",frame=20,end=30),dict(kind="assemble",frame=40,end=50)]
        spin=dict(mode="spin",amount=120);spread=dict(mode="spread",amount=.3)
        self.assertEqual(amount_at(spin,events,30),120)
        self.assertAlmostEqual(amount_at(spread,events,30),.3)
        self.assertEqual(amount_at(spread,events,50),0.)
if __name__=="__main__":unittest.main()
