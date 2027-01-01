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
from scalewithtech.teaching_qa import cta_reasons, generic_filler_hits

CLEAN_SHORT_CTA = ("Comment 1, 2 or 3. Subscribe on YouTube. "
                   "scalewithtech.page.dev. "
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
        wrong_order = ("Comment 1, 2 or 3. Instagram: "
                       "scalewithtech.daily. Subscribe on YouTube. "
                       "scalewithtech.page.dev.")
        self.assertTrue(cta_reasons(wrong_order))


class TestGeneratedCtas(unittest.TestCase):
    def test_sample18_short_rebuilt_clean_in_word_band(self):
        topic = rate_limiting_topic()
        script = build_short(topic, "interview")
        self.assertNotIn("myth checked", script.narration.lower())
        self.assertEqual(script.scenes[-1].narration, CLEAN_SHORT_CTA)
        self.assertTrue(112 <= script.word_count <= 118,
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


if __name__ == "__main__":
    unittest.main()
