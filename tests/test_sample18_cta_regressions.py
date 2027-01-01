"""Regressions for sample18: CTA ended "Myth checked."

The loop slogan existed only because QA required the hook word in
the last scene. Word count must come from meaningful teaching; the
CTA ends Subscribe -> website -> Instagram, nothing after.
"""

import unittest

from scalewithtech import demos
from scalewithtech.evergreen import _topic_for, all_concepts
from scalewithtech.script import (build_demo_long, build_long,
                                  build_short, qa_script)
from scalewithtech.config import SHORT
from scalewithtech.quality import duration_check
from scalewithtech.teaching_qa import (cta_reasons, generic_filler_hits,
                                       teaching_density_reasons)
from scalewithtech.topics import all_curiosity_topics

CLEAN_SHORT_CTA = ("Thank you for watching. Comment 1 for the "
                   "first beat, 2 for the second beat, or 3 for "
                   "the third beat. Subscribe on YouTube. "
                   "scalewithtech.pages.dev. "
                   "Instagram: scalewithtech.daily.")


def rate_limiting_topic():
    for concept in all_concepts():
        if concept.name == "Rate Limiting Abuse":
            return _topic_for(concept, "interview", "beginner",
                              "interview-prep")
    raise AssertionError("Rate Limiting Abuse concept missing")


class TestLoopPaddingBanned(unittest.TestCase):
    def test_sample18_cta_rejected(self):
        old = CLEAN_SHORT_CTA + " Myth checked."
        self.assertTrue(cta_reasons(old))
        self.assertTrue(generic_filler_hits(old))

    def test_similar_loop_slogans_rejected(self):
        for slogan in ("Myth busted.", "Case closed.",
                       "Lesson learned.", "Now you know.",
                       "Stop guessing. Start checking."):
            text = CLEAN_SHORT_CTA + " " + slogan
            self.assertTrue(cta_reasons(text), slogan)
            self.assertTrue(generic_filler_hits(text), slogan)

    def test_clean_cta_accepted_and_ordered(self):
        self.assertEqual(cta_reasons(CLEAN_SHORT_CTA), [])
        wrong_order = ("Thank you. Comment 1 for a, 2 for b, "
                       "or 3 for c. Instagram: "
                       "scalewithtech.daily. Subscribe on YouTube. "
                       "scalewithtech.pages.dev.")
        self.assertTrue(cta_reasons(wrong_order))


class TestGeneratedCtas(unittest.TestCase):
    def test_sample18_short_rebuilt_clean_in_word_band(self):
        topic = rate_limiting_topic()
        script = build_short(topic, "interview")
        self.assertNotIn("myth checked", script.narration.lower())
        self.assertEqual(
            cta_reasons(script.scenes[-1].narration, "short"), [])
        self.assertIn("thank you",
                      script.scenes[-1].narration.lower())
        self.assertIn("comment 1 for",
                      script.scenes[-1].narration.lower())
        self.assertIn("my precious viewers",
                      script.scenes[0].narration.lower())
        self.assertTrue(100 <= script.word_count <= 112,
                        script.word_count)
        qa = qa_script(script, topic)
        self.assertTrue(qa["passed"],
                        [c for c in qa["checks"] if not c["ok"]])
        names = {c["name"] for c in qa["checks"]}
        self.assertIn("clean_cta_ending", names)
        self.assertNotIn("loopable_ending", names)

    def test_long_and_demo_end_on_instagram(self):
        topic = rate_limiting_topic()
        long_script = build_long(topic, "interview")
        self.assertTrue(long_script.scenes[-1].narration.rstrip()
                        .endswith("scalewithtech.daily."))
        self.assertNotIn("guessing. start checking",
                         long_script.narration.lower())
        demo = demos.get_demo("demo-website-authentication")
        demo_script = build_demo_long(demo.topic())
        self.assertTrue(demo_script.scenes[-1].narration.rstrip()
                        .endswith("scalewithtech.daily."))
        self.assertEqual(
            cta_reasons(demo_script.scenes[-1].narration, "long"), [])


class TestSample22ScriptFixes(unittest.TestCase):
    def test_username_point3_grounded_not_attackers(self):
        topic = next(t for t in all_curiosity_topics()
                     if "username" in t.slug)
        script = build_short(topic)
        point3 = [s for s in script.scenes if s.kind == "point"][2]
        self.assertIn("colliding", point3.narration.lower())
        self.assertNotIn("attacker", script.narration.lower())
        self.assertTrue(qa_script(script, topic)["passed"],
                        [c for c in qa_script(script, topic)["checks"]
                         if not c["ok"]])

    def test_stretched_attacker_point_rejected_by_qa(self):
        topic = next(t for t in all_curiosity_topics()
                     if "username" in t.slug)
        script = build_short(topic)
        point3 = [s for s in script.scenes if s.kind == "point"][2]
        point3.narration = ("Three. Adding numbers works, but "
                            "predictable patterns make accounts easier "
                            "for attackers to guess or target.")
        reasons = teaching_density_reasons(script.scenes, "short")
        self.assertTrue(any("stretched" in r for r in reasons),
                        reasons)

    def test_short_recap_brief_labelled_cta_warm_outro(self):
        topic = next(t for t in all_curiosity_topics()
                     if "username" in t.slug)
        script = build_short(topic)
        recap = next(s for s in script.scenes if s.kind == "recap")
        self.assertLessEqual(len(recap.narration.split()), 16)
        self.assertEqual(recap.narration.count("."), 1)
        self.assertIn("my precious viewers",
                      script.scenes[0].narration.lower())
        cta = script.scenes[-1].narration.lower()
        self.assertIn("thank you", cta)
        self.assertIn("comment 1 for", cta)
        self.assertIn("2 for", cta)
        self.assertIn("3 for", cta)
        self.assertIn("scalewithtech.pages.dev", cta)
        self.assertTrue(100 <= script.word_count <= 112)
        self.assertTrue(42 <= script.estimated_seconds() <= 55)

    def test_short_duration_gate_42_55_warn_55_60_fail_60(self):
        self.assertTrue(duration_check(42, SHORT)["ok"])
        self.assertTrue(duration_check(44.27, SHORT)["ok"])
        self.assertTrue(duration_check(55, SHORT)["ok"])
        warn = duration_check(58, SHORT)
        self.assertTrue(warn["ok"])
        self.assertEqual(warn.get("level"), "warn")
        self.assertFalse(duration_check(60, SHORT)["ok"])
        self.assertFalse(duration_check(41.9, SHORT)["ok"])


if __name__ == "__main__":
    unittest.main()
