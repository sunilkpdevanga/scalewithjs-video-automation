"""Manual --topic must force every slug the system itself emits.

Regression: forcing the approved preview topic failed with
"Unknown topic slug" for both the evergreen base slug
(ev-deterministic-time-control) and its full variant
(ev-deterministic-time-control-core-advanced-production), because
get_topic only knew curated/curiosity/demo slugs.
"""
import unittest
from datetime import date

from scalewithtech import pipeline
from scalewithtech.topics import get_topic, resolve_manual_topic

DAY = date(2027, 1, 1)


class TestEvergreenManualSlugs(unittest.TestCase):
    def test_base_slug_resolves(self):
        topic, angle = resolve_manual_topic("ev-deterministic-time-control")
        self.assertEqual(topic.origin, "evergreen")
        self.assertEqual(topic.content_kind, "coding")
        self.assertIn("Deterministic Time Control", topic.title)
        self.assertEqual(angle, "core")

    def test_full_variant_slug_resolves_exactly(self):
        slug = "ev-deterministic-time-control-core-advanced-production"
        topic, angle = resolve_manual_topic(slug)
        self.assertEqual(topic.slug, slug)
        self.assertEqual(angle, "core")
        self.assertIn("Advanced", topic.title)

    def test_partial_and_bare_slugs_resolve(self):
        topic, angle = resolve_manual_topic(
            "ev-deterministic-time-control-myth-busting")
        self.assertEqual(angle, "myth-busting")
        topic, angle = resolve_manual_topic("deterministic-time-control")
        self.assertEqual(topic.origin, "evergreen")

    def test_encoded_angle_wins_in_pipeline(self):
        candidates = pipeline._candidates(
            "short", DAY, 0,
            "ev-deterministic-time-control-comparison-advanced-testing",
            "auto")
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].angle, "comparison")
        self.assertEqual(
            candidates[0].topic.slug,
            "ev-deterministic-time-control-comparison-advanced-testing")

    def test_unknown_evergreen_slug_still_rejected(self):
        with self.assertRaises(KeyError):
            get_topic("ev-no-such-concept-xyz")
        with self.assertRaises(KeyError):
            get_topic("ev-deterministic-time-control-bogus-angle")


class TestCuriosityManualSlugs(unittest.TestCase):
    def test_curiosity_forms_resolve(self):
        for slug, angle in (
                ("curiosity-phone-camera-bump", "core"),
                ("curiosity-phone-camera-bump-core", "core"),
                ("phone-camera-bump", "core"),
                ("curiosity-phone-camera-bump-comparison", "comparison")):
            topic, resolved = resolve_manual_topic(slug)
            self.assertEqual(topic.content_kind, "curiosity", slug)
            self.assertEqual(resolved, angle, slug)

    def test_curiosity_angle_wins_in_pipeline(self):
        candidates = pipeline._candidates(
            "short", DAY, 0, "curiosity-phone-camera-bump-comparison",
            "auto")
        self.assertEqual(candidates[0].angle, "comparison")
        self.assertEqual(candidates[0].content_kind, "curiosity")


if __name__ == "__main__":
    unittest.main()
