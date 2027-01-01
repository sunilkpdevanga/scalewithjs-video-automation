import unittest
from pathlib import Path

from scalewithtech import quality, visuals, youtube
from scalewithtech.config import LONG, SHORT, FormatSpec
from scalewithtech.models import Scene
from scalewithtech.script import build_long, build_short
from scalewithtech.topics import all_topics

ROOT = Path(__file__).resolve().parents[1]


class TestVisuals(unittest.TestCase):
    def test_scene_bases_render(self):
        topic = all_topics()[0]
        small_short = FormatSpec("short", 540, 960, 15, 0, 0, (0, 0))
        script = build_short(topic)
        for i, scene in enumerate(script.scenes):
            image = visuals.render_scene_base(scene, small_short, topic, i, len(script.scenes))
            self.assertEqual(image.size, (540, 960))

    def test_long_scene_and_thumbnail(self):
        topic = all_topics()[0]
        script = build_long(topic)
        image = visuals.render_scene_base(script.scenes[1], LONG, topic, 1, len(script.scenes))
        self.assertEqual(image.size, (3840, 2160))  # 4K long master
        thumb = visuals.render_thumbnail(topic, LONG, script.title)
        self.assertEqual(thumb.size, (3840, 2160))  # 4K thumbnail
        cover = visuals.render_thumbnail(topic, SHORT, script.title)
        self.assertEqual(cover.size, (2160, 3840))  # 4K cover

    def test_code_scene(self):
        topic = all_topics()[0]
        scene = Scene(kind="code", heading="Code", narration="Look at this.",
                      code="const answer = 42;\nconsole.log(answer);")
        image = visuals.render_scene_base(scene, SHORT, topic, 0, 1)
        self.assertEqual(image.size, (2160, 3840))  # 4K Short master


class TestQualityParsing(unittest.TestCase):
    def test_parse_black_duration(self):
        stderr = "[blackdetect] black_start:0 black_end:1.5 black_duration:1.5\n" \
                 "[blackdetect] black_start:9 black_end:9.5 black_duration:0.5"
        self.assertAlmostEqual(quality.parse_black_duration(stderr), 2.0)
        self.assertEqual(quality.parse_black_duration("nothing"), 0.0)

    def test_parse_volume(self):
        stderr = "[Parsed_volumedetect] mean_volume: -18.2 dB\nmax_volume: -1.4 dB"
        mean, peak = quality.parse_volume(stderr)
        self.assertAlmostEqual(mean, -18.2)
        self.assertAlmostEqual(peak, -1.4)
        self.assertEqual(quality.parse_volume(""), (None, None))


class TestYouTubeLogic(unittest.TestCase):
    def test_find_duplicate(self):
        uploads = [{"video_id": "abc", "tags": ["javascript"]},
                   {"video_id": "xyz", "tags": ["swt-short-event-loop-20261231"]}]
        self.assertEqual(
            youtube.find_duplicate(uploads, "swt-short-event-loop-20261231"), "xyz")
        self.assertIsNone(youtube.find_duplicate(uploads, "swt-short-other-20261231"))
        self.assertIsNone(youtube.find_duplicate([], "anything"))

    def test_insert_body(self):
        metadata = {"title": "T" * 150, "description": "D", "tags": ["a"],
                    "category_id": "28"}
        body = youtube.build_insert_body(metadata, "private")
        self.assertEqual(len(body["snippet"]["title"]), 100)
        self.assertEqual(body["status"]["privacyStatus"], "private")
        self.assertFalse(body["status"]["selfDeclaredMadeForKids"])
        self.assertTrue(body["status"]["containsSyntheticMedia"])
        with self.assertRaises(youtube.YouTubeError):
            youtube.build_insert_body(metadata, "everyone")


class TestQuotaHandling(unittest.TestCase):
    def test_is_quota_error(self):
        class FakeHttpError(Exception):
            content = b'{"error": {"errors": [{"reason": "quotaExceeded"}]}}'
        self.assertTrue(youtube.is_quota_error(FakeHttpError()))
        self.assertTrue(youtube.is_quota_error(Exception("uploadLimitExceeded")))
        self.assertFalse(youtube.is_quota_error(Exception("network timeout")))


class TestWorkflows(unittest.TestCase):
    def test_exactly_two_workflows_with_schedules(self):
        workflows = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
        self.assertEqual([w.name for w in workflows], ["long-form.yml", "shorts.yml"])
        shorts = (ROOT / ".github" / "workflows" / "shorts.yml").read_text()
        long_form = (ROOT / ".github" / "workflows" / "long-form.yml").read_text()
        for cron in ('cron: "30 2 * * *"', 'cron: "30 7 * * *"',
                     'cron: "30 13 * * *"'):  # 08:00/13:00/19:00 IST
            self.assertIn(cron, shorts)
        self.assertIn('cron: "0 14 * * 1,3,5,0"', long_form)  # 19:30 IST Mon/Wed/Fri/Sun
        self.assertIn("--slot", shorts)
        for text in (shorts, long_form):
            self.assertIn("workflow_dispatch", text)
            self.assertIn("YOUTUBE_OAUTH_JSON", text)
            self.assertIn("PAUSE_PUBLISHING", text)
            self.assertNotIn("pull_request:", text)
            # Zero paid credits: workflows must never pass LLM keys.
            self.assertNotIn("OPENAI_API_KEY", text)
            self.assertNotIn("GEMINI_API_KEY", text)
            self.assertIn("--source", text)


if __name__ == "__main__":
    unittest.main()
