"""Sample37 self-review FAIL regressions.

Notification System Design shipped generic hook, fragment points,
"Picture order route events", loop "Watch systems events" and
comment "that couples". The fix is authored lesson + storyboard,
meaning-preserving compression, semantic labels and semantic QA.
"""

import unittest

from scalewithtech import quality, script, storyboard, teaching_qa, topics, visuals
from scalewithtech.teaching_qa import consequence_clause


def notification(angle="career"):
    return topics.resolve_manual_topic(
        f"ev-notification-system-design-{angle}-advanced-production")


class Sample37NotificationTests(unittest.TestCase):
    def test_short_all_angles_semantic_and_mechanism(self):
        for angle in ("core", "career", "comparison", "security",
                      "performance", "interview", "real-world",
                      "common-mistake", "checklist", "myth-busting"):
            topic, resolved = notification(angle)
            built = script.build_short(topic, angle=resolved)
            narration = " ".join(s.narration for s in built.scenes)
            self.assertNotIn("Reviewers spot hidden", narration)
            self.assertNotIn("Picture order", narration)
            self.assertNotIn("Watch systems events", narration)
            self.assertNotIn("that couples", narration.lower())
            for term in ("queue", "push", "email", "SMS", "Dedupe",
                         "cap sends per user", "backoff", "DLQ"):
                self.assertIn(term, narration, (angle, narration))
            self.assertEqual(
                teaching_qa.semantic_completeness_reasons(built.scenes), [])
            self.assertTrue(script.qa_script(built, topic)["passed"],
                            script.qa_script(built, topic))
            self.assertTrue(
                quality.qa_script_content(built, topic=topic)["passed"])
            labels = [b.split("·", 1)[1].strip().lower()
                      for b in built.scenes[-1].bullets]
            self.assertEqual(labels, ["queueing events",
                                      "deduping duplicates",
                                      "capping notifications"])
            code = "\n".join(s.code for s in built.scenes if s.code)
            for term in ("queue.publish", "eventId", "seen",
                         "allow", "retryOrDeadLetter"):
                self.assertIn(term, code)

    def test_long_has_bad_fix_code_and_semantic_qa(self):
        topic, angle = notification()
        built = script.build_long(topic, angle=angle)
        code = "\n".join(s.code for s in built.scenes if s.code)
        self.assertIn("mailer.sendReceipt", code)
        self.assertIn("queue.publish", code)
        self.assertIn("retryOrDeadLetter", code)
        self.assertEqual(
            teaching_qa.semantic_completeness_reasons(built.scenes), [])
        self.assertTrue(script.qa_script(built, topic)["passed"])

    def test_storyboard_and_visual_route_not_chat(self):
        topic, angle = notification()
        board = storyboard.storyboard_for(topic)
        self.assertEqual(board["kind"], "notification_system")
        self.assertGreaterEqual(len(board["steps"]), 6)
        built = script.build_short(topic, angle=angle)
        self.assertEqual(storyboard.storyboard_reasons(topic, built.scenes), [])
        kinds = [visuals.ui_mock_kind(scene, topic) for scene in built.scenes]
        self.assertTrue(all(k == "notification_system" for k in kinds), kinds)
        self.assertIn("notification_system", visuals.UI_MOCK_KINDS)

    def test_semantic_qa_rejects_exact_sample37_lines(self):
        scenes = [
            {"kind": "hook", "heading": "STOP", "narration":
             "Hi precious viewers. Reviewers spot hidden "
             "Notification System Design assumptions."},
            {"kind": "point", "heading": "1", "narration":
             "One. Notification systems route events through channels."},
            {"kind": "point", "heading": "2", "narration":
             "Two. Deduplication and rate caps prevent notification storms."},
            {"kind": "point", "heading": "3", "narration":
             "Three. Prove Notification System Design under failure it prevents."},
            {"kind": "diagram", "heading": "Diagram", "narration":
             "Picture order route events through channels like push."},
            {"kind": "recap", "heading": "Loop", "narration":
             "Watch systems events after you deploy.",
             "bullets": ("1 · Systems events", "2 · Rate storms",
                         "3 · That couples")},
            {"kind": "cta", "heading": "Outro", "narration":
             "Which first? Comment 1 for systems events, 2 for rate "
             "storms, or 3 for that couples."},
        ]
        reasons = teaching_qa.semantic_completeness_reasons(scenes)
        joined = " | ".join(reasons)
        for term in ("generic angle hook", "unnamed channels",
                     "meta proof", "picturing", "noun pile",
                     "pronoun fragment"):
            self.assertIn(term, joined, reasons)

    def test_consequence_keeps_explicit_subject(self):
        self.assertEqual(
            consequence_clause(
                "Sending notifications synchronously inside user "
                "requests, coupling core actions to flaky external "
                "providers"),
            "Sending notifications synchronously couples core "
            "actions to flaky external providers.")

    def test_semantic_labels(self):
        for bad in ("systems events", "rate storms", "that couples",
                    "sending capping"):
            self.assertTrue(teaching_qa.semantic_label_reasons(bad), bad)
        for good in ("queueing events", "deduping duplicates",
                     "capping notifications", "queue depth",
                     "dead-letter queue"):
            self.assertEqual(teaching_qa.semantic_label_reasons(good), [], good)


if __name__ == "__main__":
    unittest.main()
