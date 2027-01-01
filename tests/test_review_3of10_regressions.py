"""Regressions for the UDxoj0Q9toQ 3/10 review.

The published Short had fragment points 2/3, a comparison title that
never taught the decision, generic unrelated code, no website CTA,
and a Follow outro. These invariants must hold for every future
Short and Long, not only for performance-test-types.
"""

import unittest

from scalewithtech.evergreen import all_concepts, _topic_for
from scalewithtech.metadata import build_metadata
from scalewithtech.script import build_long, build_short, qa_script
from scalewithtech.teaching_qa import (
    code_relevance_reasons, cta_reasons, point_fragment_reasons,
    title_promise_reasons)
from scalewithtech.topics import all_topics
from datetime import date


def performance_topic():
    for concept in all_concepts():
        if concept.name == "Performance Test Types":
            return _topic_for(concept, "comparison", "intermediate",
                              "career")
    raise AssertionError("performance-test-types concept missing")


class TestFragmentQa(unittest.TestCase):
    def test_old_fragment_points_rejected(self):
        for fragment in (
                "Two. In Testing work, the test of Performance Test.",
                "Three. The trade-off with Performance Test Types "
                "is deliberate.",
                "One. Load, stress, and soak tests measure behavior."):
            self.assertTrue(point_fragment_reasons(fragment), fragment)

    def test_complete_decision_points_accepted(self):
        for point in (
                "Choose load when proving the expected peak stays "
                "inside your latency budget.",
                "Choose stress when finding the breaking point beyond "
                "capacity matters most.",
                "Choose soak when sustained hours must expose leaks, "
                "exhaustion, and drift."):
            self.assertEqual(point_fragment_reasons(point), [], point)


class TestPerformanceLessonCorrected(unittest.TestCase):
    def test_short_teaches_load_stress_soak_decision(self):
        topic = performance_topic()
        script = build_short(topic, "comparison")
        text = script.narration.lower()
        self.assertIn("expected peak", text)
        self.assertIn("beyond capacity", text)
        self.assertIn("sustained hours", text)
        self.assertIn("comment 1, 2 or 3", text)
        self.assertIn("subscribe on youtube", text)
        self.assertIn("scalewithtech.page.dev", text)
        self.assertIn("instagram: scalewithtech.daily", text)
        self.assertTrue(112 <= script.word_count <= 118,
                        script.word_count)
        self.assertGreaterEqual(script.estimated_seconds(), 50)
        self.assertTrue(qa_script(script, topic)["passed"],
                        qa_script(script, topic)["checks"])
        code = "\n".join(s.code for s in script.scenes if s.code)
        self.assertNotIn('parse("")', code)
        if code:
            self.assertTrue(
                any(word in code.lower()
                    for word in ("load", "stress", "soak", "profile")),
                code)

    def test_long_teaches_decision_and_subscribe_outro(self):
        topic = performance_topic()
        script = build_long(topic, "comparison")
        text = script.narration.lower()
        for phrase in ("expected peak", "beyond capacity",
                       "sustained hours", "subscribe",
                       "scalewithtech.page.dev",
                       "instagram: scalewithtech.daily"):
            self.assertIn(phrase, text)
        self.assertTrue(qa_script(script, topic)["passed"],
                        [c for c in qa_script(script, topic)["checks"]
                         if not c["ok"]])


class TestTitlePromiseAndCode(unittest.TestCase):
    def test_comparison_title_without_criteria_rejected(self):
        reasons = title_promise_reasons(
            "Performance Test Types: What to Choose and When",
            "Load tests measure behaviour under traffic.",
            "comparison")
        self.assertTrue(reasons)

    def test_generic_code_rejected(self):
        self.assertTrue(code_relevance_reasons(
            'test("rejects empty input", () => { '
            'expect(() => parse("")).toThrow(); });'))

    def test_follow_outro_rejected(self):
        self.assertTrue(cta_reasons(
            "Comment 1, 2 or 3. Follow ScaleWithTech Daily."))
        self.assertEqual(cta_reasons(
            "Comment 1, 2 or 3. Subscribe on YouTube. "
            "scalewithtech.page.dev. Instagram: scalewithtech.daily."),
            [])


class TestCatalogueSample(unittest.TestCase):
    def test_curated_sample_all_angles_pass(self):
        from scalewithtech.config import ANGLE_IDS
        for topic in all_topics()[::17]:
            for angle in ANGLE_IDS:
                for builder in (build_short, build_long):
                    script = builder(topic, angle)
                    qa = qa_script(script, topic)
                    self.assertTrue(
                        qa["passed"],
                        (topic.slug, angle, script.format,
                         [c for c in qa["checks"] if not c["ok"]]))

    def test_metadata_subscribe_website_primary(self):
        topic = performance_topic()
        data = build_metadata(build_short(topic, "comparison"), topic,
                              date(2027, 1, 1), slot=0)
        self.assertIn("Subscribe", data["description"])
        self.assertIn("scalewithtech.page.dev", data["description"])
        self.assertIn("Subscribe on YouTube",
                      data["instagram_caption"])
        self.assertIn("scalewithtech.page.dev",
                      data["instagram_caption"])


if __name__ == "__main__":
    unittest.main()
