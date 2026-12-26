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
