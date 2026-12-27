import math
import unittest

from architecture import TAGS
from episode_generator import NAMES
from regression_100 import SCRIPT_COUNT, build_case
from world_plates import motion_plan


class Regression100Tests(unittest.TestCase):
    def test_device_transfer_timing_and_palette_contrast(self):
        from native_screen import dashboard_cues,dashboard_state
        from visual_theme import PALETTES,recolor
        cues=dashboard_cues([dict(entity_ids=["p"],words=[("sends",1),("receives",3)])],"p",24)
        self.assertEqual(dashboard_state(cues,23),("Apps",1))
        self.assertEqual(dashboard_state(cues,40),("Sending",.5))
        self.assertEqual(dashboard_state(cues,72),("Received",0))
        for theme in PALETTES:
            graphite=recolor(theme,"Graphite body",(.025,.035,.05))
            titanium=recolor(theme,"Satin titanium",(.33,.4,.48))
            self.assertLess(max(graphite)*4,min(titanium))

    def test_one_hundred_distinct_compiled_and_directed_scripts(self):
        scripts = set()
        topologies = set()
        cases = []
        for index in range(SCRIPT_COUNT):
            with self.subTest(index=index):
                case = build_case(index)
                scripts.add(case["script"])
                topologies.add(case["topology"])
                self.assertEqual(case["event"]["shot"], "real_world")
                self.assertIn(case["event"]["phrase"].casefold(), case["narration"].casefold())
                self.assertTrue(any(tag in case["narration"].casefold()
                                    for tag in TAGS[case["topology"]]))
                cases.append(case)
        self.assertEqual(len(scripts), SCRIPT_COUNT)
        self.assertEqual(topologies, set(NAMES))
        shots = list(motion_plan([case["event"] for case in cases]))
        for case in cases:
            start = math.ceil(case["event"]["start"] * 24)
            end = math.ceil(case["event"]["end"] * 24)
            cuts = [shot for shot in shots if start <= shot["first"] < end]
            self.assertTrue(cuts)
            self.assertTrue(all(shot["words"] for shot in cuts))

    def test_request_sender_precedes_service_and_queue_is_not_chat(self):
        from regression_100 import representative_events
        from entity_world import compile_world
        from rendered_semantics import score_prompts
        cases=[build_case(i) for i in (0,1,24,32,72)]
        plan=list(motion_plan(list(representative_events(cases))))
        compile_world(plan,24)
        self.assertEqual([s["primary_entity"] for s in plan],["phone","phone","chip","database","ai model"])
        self.assertNotIn("display_id",plan[0])
        self.assertIn("semantic_queue",[r["kind"] for r in plan[0]["adaptive_entities"]])
        self.assertIn("processor",score_prompts(plan[2],cases[2]["narration"])[1])

    def test_phone_transfer_keeps_screen_in_view_before_receiver(self):
        from regression_100 import representative_events
        from entity_world import compile_world
        from cinematic_finish import world_camera
        for i in (0,3,5,21,23,80,87):
            plan=list(motion_plan(list(representative_events([build_case(i)]))))
            world=next(iter(compile_world(plan,24).values()))
            shot=plan[0]
            frame=(shot["first"]+shot["stop"])//2
            self.assertEqual(world_camera(world,shot,frame,"warm copper")["entities"],
                             [shot["primary_entity"]],i)

    def test_generated_visual_starts_on_its_spoken_trigger(self):
        case = build_case(0)
        event = case["event"]
        self.assertGreaterEqual(event["at"], event["start"])
        self.assertTrue(any(tag in case["narration"].casefold()
                            for tag in TAGS[case["topology"]]))
