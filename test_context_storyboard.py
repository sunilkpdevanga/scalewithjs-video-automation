import unittest
from context_storyboard import validate, validate_actions, plan

class ContextStoryboardTests(unittest.TestCase):
    def test_context_pairs(self):
        examples=[("smart glasses","wearable"),("camera","optics"),
                  ("personal data","privacy"),("court ruling","legal"),
                  ("product sales","retail"),("smartphone","handset"),
                  ("database","storage"),("server","rack"),
                  ("router","network"),("ai model","inference")]
        for first,a in examples:
            for second,b in examples:
                with self.subTest(first=first,second=second):
                    tokens=(first+" then "+second).split()
                    words=[(w,i*.3) for i,w in enumerate(tokens)]
                    j=len(first.split())+1
                    rows=[dict(index=0,scene=a,evidence=first),
                          dict(index=j,scene=b,evidence=second)]
                    result=validate(rows,words,0,len(tokens)*.3)
                    self.assertEqual([r["scene"] for r in result],[a,b])
                    self.assertEqual(result[1]["at"],j*.3)

    def test_unrelated_scene_rejected(self):
        with self.assertRaises(ValueError):
            validate([dict(index=0,scene="legal",evidence="court")],
                     [("smartphone",0)],0,1)

    def test_uncovered_opening_rejected(self):
        with self.assertRaises(ValueError):
            validate([dict(index=1,scene="legal",evidence="court")],
                     [("the",0),("court",.3)],0,1)

    def test_action_storyboard_is_word_timed_and_grounded(self):
        words=[(w,i*.2) for i,w in enumerate("You open the smartphone and tap the heart".split())]
        actions=validate_actions([dict(index=5,kind="tap",target="heart")],words)
        self.assertEqual(actions[0]["at"],words[5][1])
        self.assertEqual(actions[0]["object_id"],"heart")
        with self.assertRaises(ValueError):
            validate_actions([dict(index=5,kind="tap",target="database")],words)
        with self.assertRaises(ValueError):
            validate_actions([dict(index=5,kind="scan",target="heart")],words)

    def test_local_ai_action_target_flows_into_storyboard_plan(self):
        words=[(w,i*.2) for i,w in enumerate("You open the smartphone and tap the heart".split())]
        event=dict(spoken=words,start=0,end=2)

        def infer(prompt,limit,schema):
            self.assertIn("actions",schema["properties"])
            return {
                "shots":[dict(index=0,scene="handset",evidence="smartphone")],
                "actions":[dict(index=5,kind="tap",target="heart")],
            }

        scenes,actions=plan(event,infer)
        self.assertEqual(scenes[0]["scene"],"handset")
        self.assertEqual(actions[0]["at"],words[5][1])
        self.assertEqual(actions[0]["target"],"heart")


    def test_compact_batch_preserves_grounded_scene_changes(self):
        from context_storyboard import apply
        words=[(w,i*.2) for i,w in enumerate("smartphone is the subject of this example and then database stores information".split())]
        event=dict(shot="real_world",spoken=words,start=0,end=3)
        def infer(prompt,limit,schema):
            import json
            batch=json.loads(prompt[prompt.index("["):])
            choice=next(c["choice"] for c in batch[0]["choices"] if c["scene"]=="handset")
            return dict(scenes=[dict(event=0,choice=choice,camera="establish")])
        apply([event],infer)
        self.assertEqual(event["context_plan"][0]["scene"],"handset")
        self.assertTrue(any(c["scene"]=="storage" for c in event["context_plan"][1:]))


    def test_compact_batch_recovers_after_inference_timeout(self):
        from context_storyboard import apply
        words=[(w,i*.2) for i,w in enumerate("smartphone is the subject of this example and then database stores information".split())]
        event=dict(shot="real_world",spoken=words,start=0,end=3)
        def infer(*args):
            raise TimeoutError("local model unavailable")
        apply([event],infer)
        self.assertEqual(event["context_plan"][0]["scene"],"handset")
        self.assertTrue(any(c["scene"]=="storage" for c in event["context_plan"][1:]))

    def test_compact_recovery_has_grounded_assets_and_environment(self):
        from context_storyboard import apply
        words=[(w,i*.2) for i,w in enumerate("smartphone sends data to the server".split())]
        event=dict(shot="real_world",spoken=words,start=0,end=2)
        def infer(*args):
            raise TimeoutError("local model unavailable")
        apply([event],infer)
        shot=event["context_plan"][0]
        self.assertIn("smartphone",shot["objects"])
        self.assertIn("server",shot["objects"])
        self.assertIn(shot["environment"],{"workbench","network lab","operations center"})
        self.assertTrue(all(spec["name"] in shot["objects"] for spec in shot["entity_specs"]))
