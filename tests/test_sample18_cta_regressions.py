"""Regressions for sample18: CTA ended "Myth checked."

The loop slogan existed only because QA required the hook word in
the last scene. Word count must come from meaningful teaching; the
comment question comes before the exact spoken outro, nothing
after that; website/Instagram stay on screen + metadata.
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

CLEAN_SHORT_CTA = ("Which first? Comment 1 for checking Junk, "
                   "2 for verifying sender, or 3 for reporting "
                   "spam. Thank you precious viewers for watching. "
                   "Subscribe to ScaleWithTech for daily tech "
                   "insights and interesting real-time facts. "
                   "See you in the next video.")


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
        self.assertIn("comment 1 ",
                      script.scenes[-1].narration.lower())
        self.assertIn("hi precious viewers",
                      script.scenes[0].narration.lower())
        self.assertTrue(62 <= script.word_count <= 98,
                        script.word_count)
        qa = qa_script(script, topic)
        self.assertTrue(qa["passed"],
                        [c for c in qa["checks"] if not c["ok"]])
        names = {c["name"] for c in qa["checks"]}
        self.assertIn("clean_cta_ending", names)
        self.assertNotIn("loopable_ending", names)

    def test_long_and_demo_end_on_see_you_next(self):
        topic = rate_limiting_topic()
        long_script = build_long(topic, "interview")
        self.assertTrue(long_script.scenes[-1].narration.rstrip()
                        .endswith("See you in the next video."))
        self.assertNotIn("guessing. start checking",
                         long_script.narration.lower())
        demo = demos.get_demo("demo-website-authentication")
        demo_script = build_demo_long(demo.topic())
        self.assertTrue(demo_script.scenes[-1].narration.rstrip()
                        .endswith("See you in the next video."))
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
        self.assertLessEqual(len(recap.narration.split()), 36)
        self.assertLessEqual(recap.narration.count("."), 2)
        self.assertIn("hi precious viewers",
                      script.scenes[0].narration.lower())
        cta = script.scenes[-1].narration.lower()
        self.assertIn("thank you", cta)
        self.assertIn("comment 1 ", cta)
        self.assertIn("2 ", cta)
        self.assertIn("3 ", cta)
        self.assertIn("scalewithtech.pages.dev", script.scenes[-1].body)
        self.assertTrue(62 <= script.word_count <= 98)
        self.assertTrue(30 <= script.estimated_seconds() <= 45)

    def test_short_duration_gate_flagship_30_45(self):
        self.assertFalse(duration_check(29.9, SHORT)["ok"])
        self.assertTrue(duration_check(30, SHORT)["ok"])
        self.assertTrue(duration_check(38, SHORT)["ok"])
        self.assertTrue(duration_check(45, SHORT)["ok"])
        self.assertFalse(duration_check(45.1, SHORT)["ok"])


if __name__ == "__main__":
    unittest.main()
