"""Long Mapped Types review (4/10, 2027-01-01) regressions.

Zero code in a TypeScript long, fake Live-results % bars, wrong-domain
runtime filler for a compile-time topic, fragment/repeated sentences,
off-standard greeting/outro, and a padded ~9-minute standard long must
all be unshippable in the shared engine.
"""
import unittest
from datetime import date

from scalewithtech import pipeline, quality, visuals
from scalewithtech.config import LONG
from scalewithtech.models import Scene
from scalewithtech.script import build_long, build_short, qa_script
from scalewithtech.teaching_qa import (cta_reasons,
                                       narration_fragment_reasons,
                                       wrong_domain_reasons)
from scalewithtech.topics import resolve_manual_topic

SLUG = "ev-mapped-type-transformations-common-mistake-beginner-performance"
BANNED = ("traffic", "timeout", "tenant", "rollback", "cpu",
          "security review", "live results")


class MappedTypesLongTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.topic, cls.angle = resolve_manual_topic(SLUG)
        cls.script = build_long(cls.topic, angle=cls.angle)

    def test_real_code_before_after_partial_readonly_remap(self):
        code_scenes = [s for s in self.script.scenes if s.code]
        self.assertGreaterEqual(len(code_scenes), 2)  # bad + fix
        code = "\n".join(s.code for s in code_scenes)
        for needle in ("Partial<", "Readonly<", "keyof", " as ",
                       "userName", "name"):
            self.assertIn(needle, code)
        narration = self.script.narration.lower()
        for needle in ("partial", "readonly", "userName".lower()):
            self.assertIn(needle, narration)

    def test_no_wrong_domain_or_fake_metrics(self):
        text = self.script.narration.lower()
        for word in BANNED:
            self.assertNotIn(word, text)
        self.assertEqual(wrong_domain_reasons(
            self.script.title, self.topic.category, self.topic.tags,
            self.script.narration), [])

    def test_standard_greeting_and_outro(self):
        self.assertTrue(self.script.scenes[0].narration.startswith(
            "Hi precious viewers"))
        outro = self.script.scenes[-1].narration
        self.assertIn("Thank you precious viewers for watching.", outro)
        self.assertIn("Subscribe to ScaleWithTech for daily tech insights and interesting real-time facts.", outro)
        self.assertEqual(cta_reasons(outro, "long"), [])

    def test_denser_standard_long_and_qa(self):
        self.assertEqual(self.script.duration_tier, "standard")
        self.assertTrue(300 <= self.script.estimated_seconds() <= 450,
                        self.script.estimated_seconds())
        qa = qa_script(self.script, self.topic)
        self.assertTrue(qa["passed"],
                        [c for c in qa["checks"] if not c["ok"]])

    def test_no_fragment_sentences(self):
        self.assertEqual(
            narration_fragment_reasons(self.script.scenes), [])


class GateTests(unittest.TestCase):
    def test_wrong_domain_gate_catches_runtime_filler(self):
        reasons = wrong_domain_reasons(
            "Mapped Type Transformations", "TypeScript", (),
            "Under real traffic, timeouts and tenant rollback burn CPU.")
        self.assertTrue(reasons)

    def test_wrong_domain_gate_allows_compile_time_negation(self):
        reasons = wrong_domain_reasons(
            "Mapped Type Transformations", "TypeScript", (),
            "Mapped types are compile-time only and never run at runtime.")
        self.assertEqual(reasons, [])

    def test_fragment_gate_catches_truncated_recap(self):
        scenes = [Scene(kind="recap", heading="Checklist",
                        narration="1: Mapped types iterate over keys "
                                  "of another.")]
        self.assertTrue(narration_fragment_reasons(scenes))

    def test_cta_requires_standard_subscribe(self):
        bad = ("Which first? Comment 1 for a, 2 for b, or 3 for c. "
               "Subscribe on YouTube. scalewithtech.pages.dev. "
               "Instagram: scalewithtech.daily. "
               "See you in the next one.")
        self.assertTrue(cta_reasons(bad, "long"))

    def test_duration_bands(self):
        self.assertTrue(quality.duration_check(360, LONG, "standard")["ok"])
        self.assertFalse(quality.duration_check(555, LONG, "standard")["ok"])
        self.assertTrue(quality.duration_check(
            420, LONG, "standard", lesson_format="coding-demo")["ok"])
        self.assertFalse(quality.duration_check(
            677, LONG, "standard", lesson_format="coding-demo")["ok"])
        self.assertTrue(quality.duration_check(900, LONG, "deep")["ok"])


class VisualTests(unittest.TestCase):
    def test_greeting_chip_standard(self):
        self.assertEqual(visuals.GREETING_HOOK, "Hi precious viewers")
        self.assertEqual(visuals.GREETING_OUTRO,
                         "Thank you precious viewers")

    def test_no_fake_chart_for_generic_speed_scene(self):
        scene = Scene(kind="point", heading="Performance and speed",
                      body="data traffic latency",
                      narration="Speed matters here.")
        self.assertNotEqual(visuals.ui_mock_kind(scene), "chart")

    def test_transform_mock_for_mapped_types(self):
        scene = Scene(kind="point", heading="1. Remap the key",
                      body="Partial and Readonly transform properties",
                      narration="Rename name to userName with a mapped type.")
        self.assertEqual(visuals.ui_mock_kind(scene), "transform")


class PoolTests(unittest.TestCase):
    def test_long_pool_is_code_backed(self):
        candidates = pipeline._candidates(
            "long", date(2027, 1, 2), 0, None, "backup")
        self.assertTrue(candidates)
        for candidate in candidates[:20]:
            self.assertTrue(
                pipeline._long_code_backed(candidate.topic),
                candidate.topic.slug)

    def test_short_greeting_standard(self):
        topic, angle = resolve_manual_topic(SLUG)
        script = build_short(topic, angle=angle)
        self.assertTrue(script.scenes[0].narration.startswith(
            "Hi precious viewers"))

    def test_short_defaults(self):
        from scalewithtech.metadata import build_metadata
        from datetime import date as _date
        topic, angle = resolve_manual_topic(SLUG)
        script = build_short(topic, angle=angle)
        self.assertTrue(30 <= script.estimated_seconds() <= 45,
                        script.estimated_seconds())
        self.assertTrue(any(s.code for s in script.scenes))
        cta = script.scenes[-1].narration
        self.assertIn("Subscribe to ScaleWithTech", cta)
        self.assertTrue(cta.rstrip().endswith(
            "See you in the next video."), cta)
        meta = build_metadata(script, topic, _date(2027, 1, 1))
        self.assertLessEqual(meta["description"].count("#"), 5)
        self.assertLessEqual(len(meta["instagram_hashtags"]), 5)
        self.assertTrue(meta["captions_selectable"])
        self.assertLessEqual(len(meta["thumbnail_text"].split()), 5)
        qa = qa_script(script, topic)
        self.assertTrue(qa["passed"],
                        [c for c in qa["checks"] if not c["ok"]])

    def test_mechanism_mocks(self):
        for heading, kind in (("Debounce search input", "debounce"),
                              ("setTimeout countdown timer", "timer"),
                              ("Unit test assert results", "test")):
            scene = Scene(kind="point", heading=heading, body=heading,
                          narration=heading)
            self.assertEqual(visuals.ui_mock_kind(scene), kind, heading)


if __name__ == "__main__":
    unittest.main()
