"""Sample23 generation: hooks carry stakes, never a point-3 preview.

Every builder (coding short/long, curiosity short/long, trending,
evergreen, coding-demo long) opens greeting + question/myth +
stakes, then teaches points in order 1, 2, 3. Word bands are the
same bands the old point-3 preview lived in: Shorts 100-112 words,
long-form inside its QA band, with authored fact padding only when
a Short would otherwise fall below the floor.
"""
import re
import unittest
from datetime import date, datetime, timezone

from scalewithtech import trending
from scalewithtech.demos import DEMOS
from scalewithtech.evergreen import evergreen_pick
from scalewithtech.script import build_script, qa_script
from scalewithtech.teaching_qa import hook_preview_reasons
from scalewithtech.topics import all_curiosity_topics, all_topics

PREVIEW_RE = re.compile(
    r"\b(?:second|third|fourth|fifth)(?:\s*\([^)]*\))?\s*[:.,]"
    r"|\bpoint\s+(?:two|three|four|five|[2-9])\b"
    r"|\bnumber\s+(?:two|three|four|five)\b", re.IGNORECASE)


def trending_topic():
    candidate = trending.Candidate(
        title="I lost 86 of my 1,000 rows to cursor pagination",
        summary="AI disclosure: this article was written with Claude.",
        url="https://dev.to/example/post", source="dev.to",
        published_at=datetime(2026, 12, 31, 9, 0,
                              tzinfo=timezone.utc),
        engagement=300, tags=("database", "pagination"))
    topic = trending.topic_from_candidate(candidate)
    assert topic is not None
    return topic


class TestHookStakesGeneration(unittest.TestCase):
    def assert_hook_clean(self, script, topic):
        hook = script.scenes[0]
        self.assertEqual(hook.kind, "hook")
        self.assertIn("hi precious viewers", hook.narration.lower())
        self.assertNotIn("third:", hook.narration.lower())
        self.assertIsNone(PREVIEW_RE.search(hook.narration),
                          hook.narration)
        self.assertEqual(hook_preview_reasons(script.scenes), [])
        # Points taught in order, starting at 1.
        points = [sc for sc in script.scenes if sc.kind == "point"]
        if points:
            numbers = [int(sc.heading.split(".", 1)[0])
                       for sc in points[:3]]
            self.assertEqual(numbers, [1, 2, 3][:len(numbers)])
        qa = qa_script(script, topic)
        self.assertTrue(qa["passed"],
                        (topic.slug, script.format,
                         [c for c in qa["checks"] if not c["ok"]]))

    def test_coding_short_and_long_hooks(self):
        topic = all_topics()[0]
        short = build_script(topic, "short")
        self.assertTrue(115 <= short.word_count <= 170,
                        short.word_count)
        self.assertIn("wrong.", short.scenes[0].narration.lower())
        self.assert_hook_clean(short, topic)
        self.assert_hook_clean(build_script(topic, "long"), topic)

    def test_curiosity_short_and_long_hooks(self):
        topic = all_curiosity_topics()[0]
        short = build_script(topic, "short")
        self.assertTrue(115 <= short.word_count <= 170,
                        short.word_count)
        self.assertIn("?", short.scenes[0].narration)
        self.assert_hook_clean(short, topic)
        self.assert_hook_clean(build_script(topic, "long"), topic)

    def test_trending_and_evergreen_hooks(self):
        topic = trending_topic()
        self.assertEqual(topic.origin, "trending")
        for fmt in ("short", "long"):
            script = build_script(topic, fmt)
            if fmt == "short":
                self.assertTrue(115 <= script.word_count <= 170)
            self.assert_hook_clean(script, topic)
        pick = evergreen_pick("short", date(2027, 1, 1), slot=0)
        script = build_script(pick.topic, "short",
                              angle=pick.angle, cycle=pick.cycle)
        self.assertTrue(115 <= script.word_count <= 170,
                        script.word_count)
        self.assert_hook_clean(script, pick.topic)

    def test_demo_long_hook_has_no_later_step_preview(self):
        topic = DEMOS[0].topic()
        script = build_script(topic, "long")
        self.assertEqual(script.lesson_format, "coding-demo")
        self.assertNotIn("stay for",
                         script.scenes[0].narration.lower())
        self.assert_hook_clean(script, topic)
        steps = [sc for sc in script.scenes
                 if sc.kind == "demo_code"]
        numbers = [int(sc.heading.split(".", 1)[0])
                   for sc in steps[:3]]
        self.assertEqual(numbers, [1, 2, 3])

    def test_angle_hook_varies_without_preview_tag(self):
        topic = all_topics()[0]
        core = build_script(topic, "short", angle="core")
        interview = build_script(topic, "short", angle="interview",
                                 cycle=1)
        self.assertNotEqual(core.scenes[0].narration,
                            interview.scenes[0].narration)
        for script in (core, interview):
            self.assertNotIn("third", script.scenes[0].narration
                             .lower().split("wrong.")[-1])
            self.assertTrue(115 <= script.word_count <= 170)


if __name__ == "__main__":
    unittest.main()
