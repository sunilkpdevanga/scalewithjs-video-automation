"""Exact flagship intro/outro checklist (2027-01-02).

Long: full exact intro. Short: precious line, hook immediately.
Both: comment question + labelled Comment 1/2/3 BEFORE the exact
spoken outro. Website/Instagram on screen + metadata, not spoken.
"""
import unittest
from datetime import date

from scalewithtech import metadata, script, teaching_qa, topics
from scalewithtech.models import Scene

LONG_INTRO = (
    "Hi precious viewers, welcome to ScaleWithTech, where you will "
    "get daily tech insights, JavaScript, frameworks, AI tools, and "
    "interesting real-time facts to help you grow faster.")
OUTRO = (
    "Thank you precious viewers for watching. Subscribe to "
    "ScaleWithTech for daily tech insights and interesting "
    "real-time facts. See you in the next video.")


class TestExactIntroOutro(unittest.TestCase):
    def test_constants_exact(self):
        self.assertEqual(teaching_qa.STANDARD_INTRO_LONG, LONG_INTRO)
        self.assertEqual(teaching_qa.STANDARD_INTRO_SHORT,
                         "Hi precious viewers.")
        self.assertEqual(teaching_qa.STANDARD_OUTRO, OUTRO)
        self.assertEqual(script.WARM_INTRO_LONG, LONG_INTRO + " ")
        self.assertEqual(script.WARM_INTRO, "Hi precious viewers. ")

    def test_standard_outro_comment_before_exact_outro(self):
        text = teaching_qa.standard_outro(
            ["checking Junk", "verifying sender", "reporting spam"],
            question="What first?")
        self.assertEqual(
            text,
            "What first? Comment 1 for checking Junk, 2 for "
            "verifying sender, or 3 for reporting spam. " + OUTRO)
        self.assertEqual(teaching_qa.cta_reasons(text), [])
        self.assertNotIn("scalewithtech.pages.dev", text)
        self.assertNotIn("scalewithtech.daily", text)

    def test_old_outro_and_spoken_links_rejected(self):
        old = ("Thank you, precious viewers. Which first? Comment 1 "
               "for a, 2 for b, or 3 for c. Subscribe on YouTube. "
               "scalewithtech.pages.dev. Instagram: "
               "scalewithtech.daily. See you in the next one.")
        self.assertTrue(teaching_qa.cta_reasons(old))
        spoken_links = (
            "What first? Comment 1 for a, 2 for b, or 3 for c. "
            "scalewithtech.pages.dev. " + OUTRO)
        self.assertTrue(teaching_qa.cta_reasons(spoken_links))
        self.assertTrue(teaching_qa.cta_reasons(OUTRO + " Extra."))

    def test_generated_short_hook_no_delay_links_on_screen(self):
        topic = topics.get_topic("curiosity-spam-filter-catches-junk")
        short = script.build_short(topic)
        hook = short.scenes[0].narration
        self.assertTrue(hook.startswith("Hi precious viewers. "))
        self.assertNotIn("welcome to ScaleWithTech", hook)
        self.assertTrue(short.scenes[-1].narration.endswith(OUTRO))
        self.assertIn("scalewithtech.pages.dev",
                      short.scenes[-1].body)
        self.assertIn("scalewithtech.daily", short.scenes[-1].body)
        self.assertEqual(
            teaching_qa.intro_outro_exact_reasons(
                short.scenes, "short"), [])
        self.assertTrue(30 <= short.estimated_seconds() <= 45)

    def test_generated_long_full_intro_links_on_screen_metadata(self):
        topic = topics.get_topic("curiosity-spam-filter-catches-junk")
        long = script.build_long(topic)
        self.assertTrue(long.scenes[0].narration.startswith(
            LONG_INTRO + " "))
        self.assertTrue(long.scenes[-1].narration.endswith(OUTRO))
        self.assertIn("scalewithtech.pages.dev",
                      long.scenes[-1].body)
        self.assertIn("scalewithtech.daily", long.scenes[-1].body)
        self.assertEqual(
            teaching_qa.intro_outro_exact_reasons(
                long.scenes, "long"), [])
        meta = metadata.build_metadata(long, topic, date(2027, 1, 2))
        self.assertIn("https://scalewithtech.pages.dev",
                      meta["description"])
        self.assertIn("@scalewithtech.daily", meta["description"])

    def test_short_welcome_delay_and_long_short_intro_rejected(self):
        cta = Scene(kind="cta", heading="Outro", narration=(
            "What first? Comment 1 for a, 2 for b, or 3 for c. "
            + OUTRO))
        delayed = [Scene(kind="hook", heading="STOP.", narration=(
            "Hi precious viewers. Welcome to ScaleWithTech. "
            "Why did email land in Junk?")), cta]
        self.assertTrue(teaching_qa.intro_outro_exact_reasons(
            delayed, "short"))
        short_intro_long = [
            Scene(kind="hook", heading="STOP.", narration=(
                "Hi precious viewers, welcome to ScaleWithTech. "
                "Why did email land in Junk?")), cta]
        self.assertTrue(teaching_qa.intro_outro_exact_reasons(
            short_intro_long, "long"))


if __name__ == "__main__":
    unittest.main()
