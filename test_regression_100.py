import math
import unittest

from architecture import TAGS
from episode_generator import NAMES
from regression_100 import SCRIPT_COUNT, build_case
from world_plates import motion_plan


class Regression100Tests(unittest.TestCase):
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

    def test_generated_visual_starts_on_its_spoken_trigger(self):
        case = build_case(0)
        event = case["event"]
        self.assertGreaterEqual(event["at"], event["start"])
        self.assertTrue(any(tag in case["narration"].casefold()
                            for tag in TAGS[case["topology"]]))
