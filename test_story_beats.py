import unittest
from unittest.mock import patch
import numpy as np

from story_beats import cues, state
from story_audit import inspect_video


class StoryTests(unittest.TestCase):
    def test_direction(self):
        from test_adaptive_storyboard import sample
        from adaptive_storyboard import compile_episode, validate_events
        from world_plates import motion_plan
        from entity_world import compile_world
        from cinematic_finish import world_camera
        lines=['The customer holds the phone','She taps the phone','The phone sends a payment',
               'The data transfer fails','The transaction reversal starts',
               'The service retries the request','The payment succeeds']
        events=compile_episode(sample(lines),{})
        validate_events(events)
        shots=list(motion_plan(events))
        world=next(iter(compile_world(shots,24).values()))
        self.assertEqual(shots[1]['gesture']['actor'],'customer')
        self.assertTrue(shots[1]['gesture']['contact'])
        entities={e['id']:e for e in world['entities']}
        for shot,view,status in zip(shots[3:],['route','handset']*2,['error','undo','retry','done']):
            frame=shot['stop']-2
            self.assertEqual(shot['operation_view'],view)
            self.assertEqual(world_camera(world,shot,frame,'test')['entities'],[shot['operation_focus']])
            op=entities[shot['operation_focus']]['operation']
            self.assertEqual(state(op,frame)[0],status)

    def test_timing_and_seek(self):
        track=cues([('sends',.21),('fails',1),('reversal',2),('retries',3),('confirmed',4)],24)
        op=dict(track=track,fps=24)
        self.assertEqual(state(op,130),('done',1.,2))
        self.assertEqual(state(op,5)[0],'ready')
        self.assertEqual(state(op,6)[0],'send')
        self.assertGreater(state(op,48)[1],state(op,58)[1])
        self.assertEqual(state(op,24)[1],state(op,47)[1])
        self.assertFalse(cues([('never',1),('fails',2)],24))

    def test_pixels(self):
        def result(values):
            data=np.broadcast_to(np.array(values,dtype=np.uint8)[:,None,None,None],(48,32,32,3))
            with patch('story_audit.subprocess.check_output',return_value=data.tobytes()):
                return inspect_video('sample.mp4',12)
        self.assertTrue(result([100]*48)['rejected'])
        self.assertTrue(result([20,210]*24)['rejected'])
        self.assertFalse(result([5*i for i in range(48)])['rejected'])
