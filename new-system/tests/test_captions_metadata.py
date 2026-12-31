import unittest
from datetime import date

from scalewithtech import metadata as meta
from scalewithtech.captions import build_captions, caption_coverage, split_phrases, to_ass, to_srt
from scalewithtech.models import Scene
from scalewithtech.script import build_long, build_short
from scalewithtech.topics import all_topics


class TestCaptions(unittest.TestCase):
    def test_split_phrases_bounds(self):
        text = ("This is a fairly long sentence that should be split into readable "
                "caption phrases, because nobody can read a whole paragraph at once.")
        phrases = split_phrases(text)
        self.assertGreater(len(phrases), 1)
        for phrase in phrases:
            self.assertLessEqual(len(phrase.split()), 8)

    def test_build_captions_timing(self):
        scenes = [Scene(kind="hook", heading="H", narration="One two three. Four five six."),
                  Scene(kind="point", heading="P", narration="Seven eight nine ten.")]
        captions = build_captions(scenes, [4.0, 2.0])
        self.assertTrue(captions)
        self.assertAlmostEqual(captions[0].start, 0.0)
        for earlier, later in zip(captions, captions[1:]):
            self.assertLessEqual(earlier.end, later.start + 0.001)
        self.assertGreater(caption_coverage(captions, 6.25), 0.8)

    def test_srt_and_ass_formats(self):
        scenes = [Scene(kind="hook", heading="H", narration="Hello brave new world.")]
        captions = build_captions(scenes, [2.0])
        srt = to_srt(captions)
        self.assertIn("00:00:00,000 -->", srt)
        self.assertIn("Hello", srt)
        ass = to_ass(captions, 1920, 1080, 54)
        self.assertIn("[Events]", ass)
        self.assertIn("Dialogue:", ass)
        self.assertIn("\\k", ass)


class TestMetadata(unittest.TestCase):
    def setUp(self):
        self.topic = all_topics()[0]
        self.day = date(2026, 12, 31)

    def test_marker_format(self):
        self.assertEqual(meta.marker_tag("short", "event-loop", self.day),
                         "swt-short-event-loop-20261231-s0-core")
        self.assertEqual(meta.marker_tag("short", "event-loop", self.day, slot=2),
                         "swt-short-event-loop-20261231-s2-core")

    def test_short_metadata_limits(self):
        script = build_short(self.topic)
        data = meta.build_metadata(script, self.topic, self.day)
        self.assertLessEqual(len(data["title"]), 100)
        self.assertIn("#Shorts", data["title"])
        self.assertLessEqual(len(data["description"]), 4900)
        self.assertIn(data["marker"], data["tags"])
        self.assertLessEqual(sum(len(t) + 1 for t in data["tags"]), 500)
        self.assertIn("AI assistance", data["description"])

    def test_growth_fields(self):
        script = build_short(self.topic)
        data = meta.build_metadata(script, self.topic, self.day)
        self.assertTrue(data["series"])
        self.assertEqual(data["youtube_handle"], "@ScaleWithTech")
        self.assertEqual(data["instagram_handle"], "@scalewithtech.daily")
        self.assertIn("comment", data["pinned_comment"].lower())
        self.assertIn("@ScaleWithTech", data["instagram_caption"])
        self.assertIn("#", data["instagram_caption"])
        self.assertIn(data["series"], data["description"])
        self.assertTrue(data["community_post"])

    def test_long_metadata_chapters(self):
        script = build_long(self.topic)
        chapters = [(0.0, "Introduction"), (65.0, "Part 1"), (600.0, "Recap")]
        data = meta.build_metadata(script, self.topic, self.day, chapters=chapters)
        self.assertIn("0:00 Introduction", data["description"])
        self.assertIn("1:05 Part 1", data["description"])
        self.assertIn("10:00 Recap", data["description"])
        for url in self.topic.sources:
            self.assertIn(url, data["description"])


if __name__ == "__main__":
    unittest.main()
