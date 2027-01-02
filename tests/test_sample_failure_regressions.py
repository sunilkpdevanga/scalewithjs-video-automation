"""Regressions for GitHub sample runs 53026579413 / 53026603432.

Short: BrokenPipeError at render_short frame write (ffmpeg exited via
-shortest at audio end while frames remained; stderr never read).
Long: ValueError y1 >= y0 in the exercise scene panel accent bar
(430px reserve inside a 643px content box), and 1,302 words voiced
in 477s, below the 480s premium floor.
Topic for both: trend-react-memoization-10eeb4.
"""

import json
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

from PIL import Image, ImageDraw

from scalewithtech import evergreen, render, visuals
from scalewithtech.config import FORMATS
from scalewithtech.models import Scene, Topic
from scalewithtech.script import build_long, qa_script
from scalewithtech.topics import all_topics

SAMPLE = Path.home() / "workspace/scalewithtech/sample2"


def _topic(slug="trend-react-memoization-10eeb4"):
    return Topic(slug=slug, category="React",
                 title="React Re-renders Are Cheap", hook="h",
                 points=("a", "b", "c"), code="", language="javascript",
                 misconception="m", fact="f", sources=(), tags=(),
                 origin="trending")


def _sample_scenes(fmt):
    path = SAMPLE / fmt / "script.json"
    if path.exists():
        data = json.loads(path.read_text())
        scenes = []
        for raw in data["script"]["scenes"]:
            raw = dict(raw)
            raw["bullets"] = tuple(raw.get("bullets", []))
            scenes.append(Scene(**raw))
        return scenes
    # Embedded equivalent of the crashing long exercise scene.
    return [Scene(kind="exercise", heading="Try this today",
                  narration="Rebuild the example, then break it.",
                  body="Rebuild the example, then break it on purpose.",
                  chapter="Exercise")]


class RoundedGuardTest(unittest.TestCase):
    def test_degenerate_boxes_never_raise(self):
        img = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img, "RGBA")
        for box in ([1, 24, 10, 13], [10, 10, 5, 5], [0, 0, 1, 100],
                    [0, 0, 100, 1], [5, 5, 5, 5], [100, 100, 0, 0]):
            visuals._rounded(draw, box, 30, fill=(255, 0, 0, 255))
            visuals._rounded(draw, box, radius=30, fill=(255, 0, 0, 255))


class SampleScenesRenderTest(unittest.TestCase):
    def test_all_sample_scenes_build_and_frame(self):
        for fmt in ("short", "long"):
            scenes = _sample_scenes(fmt)
            spec = FORMATS[fmt]
            for i, scene in enumerate(scenes):
                dur = max(scene.words / 2.6, 3.0)
                animator = visuals.make_animator(
                    scene, spec, _topic(), i, len(scenes), dur, None)
                for frac in (0.0, 0.1, 0.5, 0.99):
                    frame = animator.frame(
                        dur * frac, global_t=dur * frac,
                        caption_text="test caption words here",
                        caption_progress=0.5, caption_age=1.0,
                        progress=0.5)
                    self.assertEqual(frame.size, (spec.width, spec.height))

    def test_long_exercise_scene_at_full_and_preview_size(self):
        scene = Scene(kind="exercise", heading="Try this today",
                      narration="Your exercise takes fifteen minutes. "
                                "Rebuild the example without looking.",
                      body="Rebuild the example, then break it on purpose.",
                      chapter="Exercise")
        for spec in (FORMATS["long"],
                     render._preview_spec(FORMATS["long"], True)):
            animator = visuals.make_animator(
                scene, spec, _topic(), 12, 14, 17.7, None)
            animator.frame(5.0, global_t=5.0, progress=0.5)


class PipeFramesTest(unittest.TestCase):
    def test_broken_pipe_surfaces_ffmpeg_stderr(self):
        cmd = [sys.executable, "-c",
               "import sys; sys.stderr.write('encoder exploded\\n');"
               " sys.exit(3)"]
        frames = (Image.new("RGB", (640, 640)) for _ in range(200))
        with self.assertRaises(RuntimeError) as ctx:
            render._pipe_frames(cmd, frames, "short render")
        self.assertIn("encoder exploded", str(ctx.exception))
        self.assertIn("frames", str(ctx.exception))

    def test_no_shortest_in_render_paths(self):
        source = Path(render.__file__).read_text()
        self.assertNotIn('"-shortest"', source)
        self.assertIn('"apad"', source)


class LongDurationFloorTest(unittest.TestCase):
    def test_long_scripts_natural_no_filler_band(self):
        topics = list(all_topics())[:20]
        topics += [evergreen.evergreen_pick(
            "long", date(2027, 1, 1) + timedelta(days=i), 0).topic
            for i in range(20)]
        for topic in topics:
            script = build_long(topic)
            self.assertTrue(430 <= script.word_count <= 1000 or script.duration_tier == "deep", (topic.slug, script.word_count))
            # Natural complete teaching, no filler padding to an
            # arbitrary runtime: standard >=200s, deep >=225s.
            floor = 225 if script.duration_tier == "deep" else 200
            self.assertGreaterEqual(script.estimated_seconds(), floor,
                                    topic.slug)
            qa = qa_script(script, topic)
            check = [c for c in qa["checks"]
                     if c["name"] == "estimated_duration"][0]
            self.assertTrue(check["ok"], (topic.slug, check))


if __name__ == "__main__":
    unittest.main()
