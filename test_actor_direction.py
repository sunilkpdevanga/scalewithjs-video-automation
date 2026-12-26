import unittest
from test_adaptive_storyboard import sample,compile_episode,assign_cuts,compile_world
from cinematic_finish import world_camera


class Direction(unittest.TestCase):
    def test_verb_owns_target_and_result(self):
        for line,actor,target in [
            ("A scientist carefully scans the chip","scientist","chip"),
            ("A developer quickly taps the phone","developer","phone"),
            ("An engineer carefully checks the server","engineer","server")]:
            shots=assign_cuts(compile_episode(sample([line]),{}))
            world=compile_world(shots,24)["episode"]
            a=world["actions"][0]
            self.assertEqual((a["actor"],a["target"]),(actor,target))
            def camera(frame):
                return world_camera(world,shots[0],frame,"midnight teal")
            self.assertEqual(camera(0)["entities"],[actor])
            self.assertEqual(camera(a["frame"])["entities"],[actor])
            self.assertEqual(camera(shots[0]["stop"]-1)["entities"],[target])
            self.assertEqual(camera(a["end"]-1)["entities"],[target])

    def test_review_tracks_cut(self):
        from rendered_semantics import score_prompts
        line="A scientist carefully scans the chip"
        shots=assign_cuts(compile_episode(sample([line]),{}))
        compile_world(shots,24)
        cut=shots[0]["gesture"]["cut"]
        self.assertIn("scientist",score_prompts(shots[0],line,frame=cut-1)[0])
        self.assertIn("chip",score_prompts(shots[0],line,frame=cut)[0])


def case_recipe():
    return dict(components=[
        [0,0,0,0,0,90,60,14,0,0,0],
        [1,1,0,28,8,6,6,80,0,90,0],
        [0,7,0,-29,0,12,5,8,0,0,0],
        [0,1,0,0,10,90,60,6,0,0,0],
        [0,3,0,0,14,75,45,3,0,0,0],
    ],hinge=[3,4,0,28,8,0,-85])


class Mechanisms(unittest.TestCase):
    def test_hinge(self):
        from adaptive_storyboard import validate_recipe
        recipe=case_recipe()
        self.assertEqual([i for i,p in enumerate(validate_recipe(recipe)) if "hinge" in p],[3,4])
        for invalid in ([0,4,0,28,8,0,-85],[3,4,0,99,99,0,-85],[3,4,0,28,8,9,-85],[]):
            with self.assertRaises(ValueError):
                validate_recipe(dict(recipe,hinge=invalid))

    def test_clock(self):
        def infer(prompt,seed,schema):
            if "entities" in schema["properties"]:
                return {"entities":[{"name":"sensor case","role":"custom"}]}
            return case_recipe()
        shots=assign_cuts(compile_episode(sample(["The sensor case opens","The sensor case closes"]),{},infer))
        world=compile_world(shots,24)["episode"]
        self.assertEqual([(a["target"],a["kind"]) for a in world["actions"]],[("sensor case","open"),("sensor case","close")])
