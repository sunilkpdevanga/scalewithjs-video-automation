"""Sample23 regression: hook must not preview point 3 before point 1.

The hook ended "...already taken? Third: new names collide." —
point 3 was spoken before points 1 and 2, so the numbering taught
nothing about order. QA now bans any later-point preview in
narration before the first point scene (`hook_no_third_preview`,
also inside `teaching_density` so script QA enforces it too) and
requires numbered point scenes to run 1, 2, 3, ... in scene order
(`points_in_order`). Ordinary ordinal language ("third-party",
"one third of requests", "the third request") is not a preview.
"""
import unittest
from dataclasses import replace

from scalewithtech.models import Scene
from scalewithtech.quality import qa_script_content
from scalewithtech.teaching_qa import (hook_point_order_reasons,
                                       hook_preview_reasons,
                                       points_order_reasons,
                                       teaching_density_reasons)


def clean_scenes():
    return [
        Scene("hook", "WHY?",
              "Hi precious viewers. Why is every username "
              "already taken?",
              bullets=("1 · Millions registered first",
                       "2 · Names stay reserved",
                       "3 · New names collide")),
        Scene("point", "1. Millions registered first",
              "One. Millions of people registered common "
              "usernames before you ever tried signing up.",
              bullets=("1 / 3",)),
        Scene("point", "2. Names stay reserved",
              "Two. Platforms keep reserved usernames locked "
              "even after accounts close or go inactive.",
              bullets=("2 / 3",)),
        Scene("point", "3. New names collide",
              "Three. Adding numbers to a taken username still "
              "collides with existing reserved names.",
              bullets=("3 / 3",)),
        Scene("diagram", "See it happen",
              "Watch the order because millions registered first, "
              "then names stay reserved for you.",
              body="Millions registered first then names reserved",
              bullets=("Millions registered first",
                       "Names stay reserved",
                       "New names collide")),
        Scene("recap", "Recap",
              "Choose a distinct username, then check "
              "availability before building your profile."),
        Scene("cta", "Subscribe to ScaleWithTech",
              "What surprised? Comment 1 for millions registered, "
              "2 for reserved names, or 3 for name collisions. "
              "Thank you precious viewers for watching. Subscribe "
              "to ScaleWithTech for daily tech insights and "
              "interesting real-time facts. See you in the next "
              "video.",
              body="scalewithtech.pages.dev · Instagram: "
                   "scalewithtech.daily"),
    ]


def with_hook(narration):
    scenes = clean_scenes()
    scenes[0] = replace(scenes[0], narration=narration)
    return scenes


def check_named(report, name):
    return next(c for c in report["checks"] if c["name"] == name)


class TestSample23HookPreviewBan(unittest.TestCase):
    def test_sample23_hook_rejected_by_both_qa_gates(self):
        scenes = with_hook(
            "Hi precious viewers. Why is every username "
            "already taken? Third: new names collide.")
        self.assertTrue(hook_preview_reasons(scenes))
        # Script QA path: teaching_density carries the ban.
        self.assertTrue(any("sample23" in reason for reason in
                            teaching_density_reasons(scenes,
                                                     "short")))
        # Video/content QA path: named check fails, report fails.
        report = qa_script_content(scenes=scenes, fmt="short")
        self.assertFalse(report["passed"])
        self.assertFalse(
            check_named(report, "hook_no_third_preview")["ok"])
        self.assertTrue(check_named(report, "points_in_order")["ok"])

    def test_preview_variants_rejected(self):
        for narration in (
                "MYTH. Closures copy values. Wrong. Third "
                "(comparison): use closures for private state.",
                "Stop. The third point is where production breaks.",
                "Stop. Point three breaks production tonight.",
                "Stop. Number three breaks production tonight.",
                "Stop. Second: check the cache before shipping.",
                "Stop. Wrong. Third, new names collide anyway.",
                "Stop. The third one is the trap to avoid."):
            self.assertTrue(
                hook_preview_reasons(with_hook(narration)),
                narration)

    def test_clean_hook_passes_full_content_qa(self):
        scenes = clean_scenes()
        self.assertEqual(hook_point_order_reasons(scenes), [])
        report = qa_script_content(scenes=scenes, fmt="short")
        self.assertTrue(report["passed"],
                        [c for c in report["checks"] if not c["ok"]])
        self.assertTrue(
            check_named(report, "hook_no_third_preview")["ok"])
        self.assertTrue(check_named(report, "points_in_order")["ok"])

    def test_ordinary_ordinals_are_not_previews(self):
        for narration in (
                "Stop. Third-party cookies break this login flow "
                "in production.",
                "Stop. One third of requests hit a stale cache "
                "entry today.",
                "Stop. The third request fails when the cache "
                "entry expires.",
                "Stop. Three checks decide whether this cache "
                "stays fresh."):
            self.assertEqual(
                hook_preview_reasons(with_hook(narration)), [],
                narration)


class TestPointsOrder(unittest.TestCase):
    def test_points_out_of_order_rejected(self):
        scenes = clean_scenes()
        scenes[2], scenes[3] = scenes[3], scenes[2]  # 1, 3, 2
        reasons = points_order_reasons(scenes)
        self.assertTrue(any("out of order" in r for r in reasons),
                        reasons)
        report = qa_script_content(scenes=scenes, fmt="short")
        self.assertFalse(check_named(report, "points_in_order")["ok"])

    def test_points_must_start_at_one(self):
        scenes = clean_scenes()[2:4]  # points 2, 3 only
        self.assertTrue(points_order_reasons(scenes))

    def test_heading_narration_number_mismatch_rejected(self):
        scenes = clean_scenes()
        scenes[2] = replace(
            scenes[2],
            narration="Three. Platforms keep reserved usernames "
                      "locked even after accounts close.")
        reasons = points_order_reasons(scenes)
        self.assertTrue(any("conflicting" in r for r in reasons),
                        reasons)

    def test_unnumbered_points_are_not_an_order_failure(self):
        scenes = [Scene("point", "Capture",
                        "A closure captures the variable itself, "
                        "not a snapshot of its value.")]
        self.assertEqual(points_order_reasons(scenes), [])


if __name__ == "__main__":
    unittest.main()
