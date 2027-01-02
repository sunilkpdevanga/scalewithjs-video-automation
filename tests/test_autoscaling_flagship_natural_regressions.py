"""Autoscaling 4.5/10 + flagship + natural-teaching regressions.

User direction 2027-01-01: grammar QA for first frame/hooks and
relative clauses; topic-specific autoscaling mechanism (CPU flat,
queue rising, instances scaling, scale-in delay); ban template
filler; complete trap/recap; concrete Comment 1/2/3; no fake
Tests/App mock; flagship cinematic default with enforced visual
motion density and mechanism animation every scene; natural
face-to-face teaching in both formats, Short 50-75s hard <80s.
"""
from __future__ import annotations

import unittest

from scalewithtech import quality, script, teaching_qa, topics, visual_plan
from scalewithtech.config import SHORT
from scalewithtech.models import Scene
from scalewithtech.visuals import ui_mock_kind


def autoscaling_topic():
    topic, angle = topics.resolve_manual_topic(
        "ev-autoscaling-signal-choices-performance-"
        "intermediate-interview-prep")
    return topic, angle or "core"


class TestAutoscalingTeaching(unittest.TestCase):
    def test_hook_grammar_rejects_stranded_relative_clause(self):
        bad = ("Scaling on CPU alone for I/O bound services whose "
               "is safe.")
        self.assertTrue(teaching_qa.hook_grammar_reasons(bad))
        good = ("Scaling on CPU alone for I/O bound services is safe.")
        self.assertFalse(teaching_qa.hook_grammar_reasons(good))

    def test_template_filler_banned(self):
        for text in (
                "Choose it when correctness matters more.",
                "Take the simpler path otherwise.",
                "The measured cost buys nothing here."):
            self.assertTrue(teaching_qa.generic_filler_hits(text), text)

    def test_label_fragments_and_predicate_adjectives(self):
        self.assertTrue(teaching_qa.label_fragment_reasons(
            "Test with empty"))
        self.assertTrue(teaching_qa.label_fragment_reasons(
            "Keys of another"))
        self.assertTrue(teaching_qa.label_fragment_reasons(
            "Needs careful"))
        self.assertFalse(teaching_qa.label_fragment_reasons(
            "URL versioning is explicit"))

    def test_comment_choices_concrete(self):
        bad = [Scene(kind="cta", heading="Subscribe",
                     narration="Comment 1 flapping, 2 Autoscaling, "
                               "3 Choices. Subscribe on YouTube.")]
        self.assertTrue(teaching_qa.comment_choice_reasons(bad))
        good = [Scene(kind="cta", heading="Subscribe",
                      narration="Comment 1 Queue, 2 Latency, "
                                "3 Cooldown. Subscribe on YouTube.")]
        self.assertFalse(teaching_qa.comment_choice_reasons(good))

    def test_autoscaling_short_complete_and_qa_passes(self):
        topic, angle = autoscaling_topic()
        short = script.build_short(topic, angle=angle)
        report = script.qa_script(short, topic)
        self.assertTrue(report["passed"],
                        [c for c in report["checks"] if not c["ok"]])
        narration = short.narration.lower()
        self.assertIn("scaling on cpu alone", narration)
        self.assertNotIn("whose is safe", narration)
        self.assertIn("queue", narration)
        self.assertIn("cooldown", narration)
        self.assertIn("comment 1 queue, 2 latency, 3 cooldown",
                      narration)
        self.assertFalse(teaching_qa.generic_filler_hits(
            short.narration))

    def test_autoscaling_visual_is_mechanism_not_fake_app(self):
        topic, angle = autoscaling_topic()
        short = script.build_short(topic, angle=angle)
        kinds = [ui_mock_kind(scene, topic) for scene in short.scenes]
        self.assertIn("autoscale", kinds)
        self.assertNotIn("tests", kinds)
        self.assertNotIn("app", kinds)

    def test_generic_test_app_words_do_not_fake_mock(self):
        scene = Scene(kind="diagram", heading="Mechanism",
                      body="Input becomes output through the app test",
                      narration="Watch the mechanism change the result.")
        self.assertEqual(ui_mock_kind(scene), "diagram")


class TestFlagshipVisualMotion(unittest.TestCase):
    def test_contract_pinned(self):
        self.assertEqual(visual_plan.FLAGSHIP_BEAT_INTERVAL,
                         {"short": 2.8, "long": 3.6})
        self.assertEqual(visual_plan.FLAGSHIP_MIN_EVENTS_PER_SECOND,
                         {"short": 0.30, "long": 0.22})
        self.assertEqual(visual_plan.FLAGSHIP_MAX_BEAT_GAP, 4.0)

    def test_every_scene_kind_has_mechanism(self):
        for kind, mechanism in visual_plan.MECHANISM_BY_KIND.items():
            scene = Scene(
                kind=kind, heading="Mechanism step",
                body="Input mechanism result",
                bullets=("Input step", "Mechanism step", "Result step"),
                narration="Watch the mechanism change the result "
                          "because each step matters here.",
                code="const value = transform(input);",
                output=("result ready",))
            plan = visual_plan.scene_visual_plan(scene, "short")
            self.assertEqual(plan["mechanism"], mechanism, kind)
            self.assertFalse(plan["text_slide"], (kind, plan))

    def test_unknown_text_slide_fails(self):
        scene = Scene(kind="slide", heading="Title only",
                      body="Static text", narration="Read this slide.")
        self.assertTrue(visual_plan.flagship_visual_reasons(
            [scene], "short"))

    def test_catalogue_flagship_audit(self):
        for topic in topics.all_topics()[:20]:
            for fmt, builder in (("short", script.build_short),
                                 ("long", script.build_long)):
                built = builder(topic)
                self.assertFalse(
                    visual_plan.flagship_visual_reasons(
                        built.scenes, fmt),
                    (topic.slug, fmt))


class TestNaturalTeaching(unittest.TestCase):
    def test_short_duration_band(self):
        self.assertFalse(quality.duration_check(44.9, SHORT)["ok"])
        self.assertTrue(quality.duration_check(65, SHORT)["ok"])
        warn = quality.duration_check(78, SHORT)
        self.assertTrue(warn["ok"])
        self.assertEqual(warn.get("level"), "warn")
        self.assertFalse(quality.duration_check(80, SHORT)["ok"])

    def test_autoscaling_natural_flow(self):
        topic, angle = autoscaling_topic()
        short = script.build_short(topic, angle=angle)
        self.assertTrue(115 <= short.word_count <= 170)
        self.assertTrue(50 <= short.estimated_seconds() < 80)
        self.assertFalse(teaching_qa.natural_teaching_reasons(
            short.scenes, "short"))

    def test_long_natural_flow_breathable(self):
        topic, angle = autoscaling_topic()
        long = script.build_long(topic, angle=angle)
        self.assertFalse(teaching_qa.natural_teaching_reasons(
            long.scenes, "long"))


if __name__ == "__main__":
    unittest.main()
