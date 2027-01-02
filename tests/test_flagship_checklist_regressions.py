"""Flagship checklist regressions (user direction 2027-01-02).

Default gate: any checklist fail rejects. Short intro is only the
precious line with hook immediately after; Long intro is full exact;
comment question -> labelled Comment 1/2/3 -> exact spoken outro;
website/Instagram on screen + metadata only. Spam Short must storyboard email/signals/example 92% score/Junk
flight/OTP misclassification/rescue, with no repeated labels, text
slides, caption duplication, crowd, or recap repeat.
"""
from __future__ import annotations

import unittest

from scalewithtech import quality, script, storyboard, teaching_qa, topics
from scalewithtech.models import Scene


def spam_topic():
    return topics.get_topic("curiosity-spam-filter-catches-junk")


class TestSpamStoryboard(unittest.TestCase):
    def test_spam_storyboard_six_ordered_steps(self):
        board = storyboard.storyboard_for(spam_topic())
        self.assertEqual(board["kind"], "spam_filter")
        self.assertEqual(
            [step["id"] for step in board["steps"]],
            ["email_arrives", "signals_light", "score_meter",
             "flies_to_junk", "otp_misclassified", "rescue_retrain"])
        text = " ".join(step["label"] for step in board["steps"])
        for needle in ("email arrives", "signals light up",
                       "92 percent", "Junk", "OTP", "Not spam"):
            self.assertIn(needle, text)
        self.assertEqual(board["thumbnail_text"], "92% SPAM? JUNK!")

    def test_generic_dashboard_mock_rejected_for_spam(self):
        reasons = storyboard.storyboard_reasons(
            spam_topic(), [], mock_kinds=["dashboard"])
        self.assertTrue(reasons)


class TestSpamShortChecklist(unittest.TestCase):
    def test_spam_short_exact_intro_outro_and_structure(self):
        topic = spam_topic()
        short = script.build_short(topic)
        self.assertEqual(script.flagship_structure_reasons(short, topic),
                         [])
        self.assertTrue(30 <= short.estimated_seconds() <= 45,
                        short.estimated_seconds())
        hook = short.scenes[0].narration
        self.assertTrue(hook.startswith("Hi precious viewers. "))
        self.assertNotIn("welcome", hook.lower())
        self.assertEqual(
            [s.kind for s in short.scenes].count("point"), 3)
        narration = short.narration
        for needle in ("signals light up", "ninety-two percent",
                       "flies to Junk", "OTP", "Not spam"):
            self.assertIn(needle, narration)
        cta = short.scenes[-1].narration
        self.assertTrue(cta.startswith("What first? "))
        self.assertIn("Comment 1 for checking Junk", cta)
        self.assertIn("2 for verifying sender", cta)
        self.assertIn("3 for reporting spam", cta)
        self.assertTrue(cta.endswith("Thank you precious viewers for watching. Subscribe to ScaleWithTech for daily tech insights and interesting real-time facts. See you in the next video."), cta)
        self.assertIn("scalewithtech.pages.dev",
                      short.scenes[-1].body)
        self.assertIn("scalewithtech.daily",
                      short.scenes[-1].body)

    def test_old_spam_cta_rejected(self):
        old = ("Thank you, precious viewers. Comment 1 Message, "
               "2 Model, 3 Folder. Subscribe on YouTube.")
        self.assertTrue(teaching_qa.cta_reasons(old, "short"))


class TestRepetitionGates(unittest.TestCase):
    def test_repeated_label_set_rejected(self):
        labels = ("Message features scored", "Model predicts junk",
                  "Folder decided")
        scenes = [Scene(kind="point", heading=f"{i}. Point",
                        bullets=labels,
                        narration=f"Point {i} teaches the mechanism.")
                  for i in (1, 2, 3)]
        self.assertTrue(teaching_qa.repeated_label_reasons(scenes))

    def test_caption_body_duplication_rejected(self):
        body = ("Sender reputation authentication links and wording "
                "signals light up together before scoring")
        scenes = [Scene(
            kind="point", heading="Signals light up", body=body,
            narration=("Signals light up. Sender reputation "
                       "authentication links and wording signals "
                       "light up together before scoring."))]
        self.assertTrue(
            teaching_qa.caption_body_duplication_reasons(scenes))

    def test_recap_repeat_rejected(self):
        scenes = [Scene(
            kind="recap", heading="Recap",
            bullets=("Email signals", "Spam score", "OTP rescue"),
            narration=("Email signals, spam score, and OTP rescue. "
                       "Email signals, spam score, and OTP rescue."))]
        self.assertTrue(teaching_qa.recap_repeat_reasons(scenes))


class TestLongChecklist(unittest.TestCase):
    def test_spam_long_full_intro_roadmap_chapters_end_screen(self):
        topic = spam_topic()
        long = script.build_long(topic)
        self.assertEqual(script.flagship_structure_reasons(long, topic),
                         [])
        self.assertTrue(long.scenes[0].narration.startswith(
            "Hi precious viewers, welcome to ScaleWithTech, where you will get daily tech insights, JavaScript, frameworks, AI tools, and interesting real-time facts to help you grow faster."))
        kinds = [s.kind for s in long.scenes]
        self.assertIn("roadmap", kinds)
        self.assertIn("exercise", kinds)
        chapters = {s.chapter for s in long.scenes if s.chapter}
        self.assertTrue(5 <= len(chapters) <= 8, chapters)
        cta = long.scenes[-1]
        self.assertIn("Next lesson", cta.body)
        self.assertTrue(cta.narration.rstrip().endswith(
            "See you in the next video."))


class TestCatalogueAuditRegressions(unittest.TestCase):
    def test_content_qa_derives_long_format_from_script(self):
        topic = spam_topic()
        long = script.build_long(topic)
        report = quality.qa_script_content(long, topic=topic)
        failed = [c["name"] for c in report["checks"] if not c["ok"]]
        self.assertNotIn("intro_outro_exact_standard", failed)
        self.assertNotIn("teaching_density", failed)

    def test_complete_point_false_positives_stay_complete(self):
        for sentence in (
                "Tests that share mutable state fail depending on "
                "execution order.",
                "Downloads and bookmarks created during the session "
                "usually remain after closing it.",
                "REST leans on HTTP caching, status codes, and "
                "simple tooling.",
                "Proper mute stops audio capture or transmission "
                "before it leaves your device.",
                "Developers profile systems instead of guessing."):
            self.assertEqual(
                teaching_qa.point_fragment_reasons(sentence), [],
                sentence)

    def test_cap_comment_labels_distinct_and_meaningful(self):
        topic = topics.get_topic(
            "system-design-cap-theorem-tradeoffs")
        short = script.build_short(topic)
        labels = [b.split("·", 1)[-1].strip().lower()
                  for b in short.scenes[-1].bullets]
        self.assertEqual(len(set(labels)), 3, labels)
        self.assertNotIn("mechanism step", labels)

    def test_curiosity_angle_short_stays_in_flagship_band(self):
        for slug, angle in (
                ("curiosity-usb-drive-eject-warning", "myth-busting"),
                ("curiosity-phone-hot-while-charging", "real-world"),
                ("curiosity-spam-filter-catches-junk", "myth-busting")):
            topic = topics.get_topic(slug)
            short = script.build_script(topic, "short", angle=angle)
            self.assertTrue(
                30 <= short.estimated_seconds() <= 45,
                (slug, angle, short.estimated_seconds()))
            self.assertEqual(
                script.flagship_structure_reasons(short, topic), [])


if __name__ == "__main__":
    unittest.main()
