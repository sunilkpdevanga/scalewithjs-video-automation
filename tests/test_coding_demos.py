"""Coding-demo long-form: catalogue, verified output, rotation, tiers,
calm pacing invariants."""

import shutil
import subprocess
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from scalewithtech import demos, metadata as metadata_mod, pipeline, visuals
from scalewithtech.captions import build_captions, split_phrases
from scalewithtech.config import (FORMATS, REVEAL_SPAN_BY_FORMAT,
                                  scene_gap_seconds, transition_seconds)
from scalewithtech.models import Scene
from scalewithtech.quality import duration_check, qa_script_content
from scalewithtech.script import (build_demo_long, build_long,
                                  build_script, duration_tier_for,
                                  qa_script)
from scalewithtech.topics import get_topic

NODE = shutil.which("node")


class CatalogueTests(unittest.TestCase):
    def test_at_least_16_demos_including_requested_topics(self):
        slugs = {d.slug for d in demos.all_demos()}
        self.assertGreaterEqual(len(slugs), 16)
        for required in ("demo-website-authentication",
                         "demo-session-storage-explained",
                         "demo-jwt-from-scratch",
                         "demo-password-hashing",
                         "demo-fetch-api-crud",
                         "demo-form-validation",
                         "demo-debounce-search",
                         "demo-localstorage-todo",
                         "demo-express-rest-api",
                         "demo-react-hooks-state-effect",
                         "demo-array-methods-pipeline",
                         "demo-async-await-parallel",
                         "demo-error-handling-patterns",
                         "demo-file-upload-validation",
                         "demo-pagination-api",
                         "demo-search-filter-ui",
                         "demo-dark-mode-toggle"):
            self.assertIn(required, slugs)

    def test_demo_shape(self):
        for demo in demos.all_demos():
            self.assertGreaterEqual(len(demo.blocks), 3, demo.slug)
            self.assertGreaterEqual(len(demo.edges), 2, demo.slug)
            self.assertTrue(demo.output, demo.slug)
            self.assertLessEqual(len(demo.title), 100, demo.slug)
            self.assertLessEqual(len(demo.thumbnail.split()), 5, demo.slug)
            for block in demo.blocks:
                for line in block.code.splitlines():
                    self.assertLessEqual(len(line), 72,
                                         f"{demo.slug}: {line!r}")

    @unittest.skipUnless(NODE, "node not available")
    def test_shown_code_actually_produces_shown_output(self):
        """Accuracy contract: stdout of the shown code (plus harness
        stubs and edge snippets) equals the on-screen output exactly."""
        for demo in demos.all_demos():
            code = (demo.runnable_js + "\n"
                    + "\n".join(e.code for e in demo.edges) + "\n")
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "demo.mjs"
                path.write_text(code, encoding="utf-8")
                proc = subprocess.run([NODE, str(path)],
                                      capture_output=True, text=True,
                                      timeout=30)
            self.assertEqual(proc.returncode, 0,
                             f"{demo.slug}: {proc.stderr[-400:]}")
            got = tuple(proc.stdout.strip().splitlines())
            self.assertEqual(got, demo.expected_stdout, demo.slug)


class DemoScriptTests(unittest.TestCase):
    def test_every_demo_script_passes_qa_and_tier_band(self):
        for demo in demos.all_demos():
            topic = demo.topic()
            script = build_demo_long(topic)
            qa = qa_script(script, topic)
            self.assertTrue(qa["passed"],
                            f"{demo.slug}: "
                            f"{[c for c in qa['checks'] if not c['ok']]}")
            minutes = script.estimated_seconds() / 60
            if script.duration_tier == "deep":
                self.assertGreaterEqual(minutes, 11.0, demo.slug)
                self.assertLessEqual(minutes, 20.0, demo.slug)
            else:
                self.assertGreaterEqual(minutes, 8.8, demo.slug)
                self.assertLessEqual(minutes, 14.5, demo.slug)  # am_echo 1.0
            kinds = [s.kind for s in script.scenes]
            self.assertGreaterEqual(kinds.count("demo_code"), 3)
            self.assertGreaterEqual(kinds.count("demo_output"), 3)
            self.assertEqual(script.lesson_format, "coding-demo")

    def test_code_written_cumulatively_from_scratch(self):
        demo = demos.get_demo("demo-website-authentication")
        script = build_demo_long(demo.topic())
        code_scenes = [s for s in script.scenes if s.kind == "demo_code"]
        self.assertEqual(code_scenes[0].code, demo.blocks[0].code)
        self.assertEqual(code_scenes[-1].code, demo.full_code)
        for prev, cur in zip(code_scenes, code_scenes[1:]):
            self.assertTrue(cur.code.startswith(prev.code))
            self.assertGreater(cur.highlight_from, 0)
        run = next(s for s in script.scenes
                   if s.kind == "demo_output" and s.output == demo.output)
        self.assertEqual(run.output_kind, demo.output_kind)

    def test_warm_subscribe_cta_not_pushy(self):
        for demo in demos.all_demos():
            script = build_demo_long(demo.topic())
            last = script.scenes[-1].narration.lower()
            self.assertIn("thank you precious viewers for watching", last)
            self.assertIn("subscribe to scalewithtech", last)
            self.assertIn("next lesson", last)

    def test_build_script_routes_demo_topics(self):
        topic = get_topic("demo-session-storage-explained")
        script = build_script(topic, "long")
        self.assertEqual(script.lesson_format, "coding-demo")
        short = build_script(topic, "short")
        self.assertEqual(short.format, "short")

    def test_metadata_demo_series_and_thumbnail(self):
        demo = demos.get_demo("demo-website-authentication")
        topic = demo.topic()
        script = build_demo_long(topic)
        meta = metadata_mod.build_metadata(script, topic, date(2027, 1, 2))
        self.assertEqual(meta["series"], "Build It Live")
        self.assertEqual(meta["thumbnail_text"], demo.thumbnail)
        self.assertIn("coding demo", meta["tags"])
        self.assertEqual(meta["lesson_format"], "coding-demo")
        self.assertEqual(meta["duration_tier"], "deep")
        self.assertIn("Build It Live", meta["description"])

    def test_content_qa_accepts_demo_code(self):
        demo = demos.get_demo("demo-jwt-from-scratch")
        script = build_demo_long(demo.topic())
        qa = qa_script_content(script, fmt="long", technical=True)
        self.assertTrue(qa["passed"], qa["checks"])


class RotationTests(unittest.TestCase):
    def test_every_third_long_day_is_a_demo(self):
        demo_days = [date(2027, 1, 1) + timedelta(days=i)
                     for i in range(30)
                     if demos.is_demo_day(date(2027, 1, 1)
                                           + timedelta(days=i))]
        self.assertEqual(len(demo_days), 10)

    def test_pipeline_candidates_demo_day_vs_trending_day(self):
        demo_day = next(date(2027, 1, 1) + timedelta(days=i)
                        for i in range(7)
                        if demos.is_demo_day(date(2027, 1, 1)
                                              + timedelta(days=i)))
        candidates = pipeline._candidates("long", demo_day, 0, None,
                                          "backup")
        self.assertEqual(candidates[0].source_kind, "coding-demo")
        self.assertTrue(candidates[0].topic.slug.startswith("demo-"))
        # Backup still appended after demos (uniqueness fall-through).
        self.assertGreater(len(candidates), 3)
        normal_day = demo_day + timedelta(days=1)
        candidates = pipeline._candidates("long", normal_day, 0, None,
                                          "backup")
        self.assertNotEqual(candidates[0].source_kind, "coding-demo")
        # Shorts never become demos; explicit trending source neither.
        shorts = pipeline._candidates("short", demo_day, 0, None,
                                      "backup")
        self.assertNotEqual(shorts[0].source_kind, "coding-demo")

    def test_demo_pick_rotates_without_repeats(self):
        seen = [demos.demo_pick(date(2027, 1, 2) + timedelta(days=3 * i))[0].slug
                for i in range(len(demos.DEMOS))]
        self.assertEqual(len(set(seen)), len(demos.DEMOS))
        lesson, cycle = demos.demo_pick(
            date(2027, 1, 2) + timedelta(days=3 * len(demos.DEMOS)))
        self.assertEqual(cycle, 1)


class TieredDurationTests(unittest.TestCase):
    def test_deep_standard_lesson_is_longer(self):
        deep_topic = next(
            t for t in [get_topic(s) for s in
                        ("backend-cursor-pagination",
                         "security-sql-injection-parameterized-queries",
                         "databases-n-plus-one-queries")]
            if duration_tier_for(t) == "deep")
        script = build_long(deep_topic)
        self.assertEqual(script.duration_tier, "deep")
        self.assertGreaterEqual(script.estimated_seconds(), 300)
        self.assertLessEqual(script.estimated_seconds(), 1200)
        self.assertTrue(qa_script(script, deep_topic)["passed"])

    def test_duration_check_tiers(self):
        spec = FORMATS["long"]
        self.assertTrue(duration_check(360, spec, "standard")["ok"])
        self.assertFalse(duration_check(555, spec, "standard")["ok"])
        self.assertTrue(duration_check(677, spec, "standard", lesson_format="coding-demo")["ok"])
        self.assertFalse(duration_check(901, spec, "standard", lesson_format="coding-demo")["ok"])
        self.assertTrue(duration_check(900, spec, "deep")["ok"])
        self.assertFalse(duration_check(901, spec, "deep")["ok"])
        self.assertTrue(duration_check(420, spec, "deep")["ok"])
        self.assertFalse(duration_check(224, spec, "deep")["ok"])
        self.assertTrue(duration_check(
            1200, spec, "deep", lesson_format="coding-demo")["ok"])
        self.assertFalse(duration_check(
            1260, spec, "deep", lesson_format="coding-demo")["ok"])
        self.assertTrue(duration_check(200, spec, "standard")["ok"])
        self.assertFalse(duration_check(199, spec, "standard")["ok"])


class CalmPacingTests(unittest.TestCase):
    def test_long_form_is_calmer_than_shorts(self):
        self.assertGreater(scene_gap_seconds("long"),
                           scene_gap_seconds("short"))
        self.assertGreater(transition_seconds("long"),
                           transition_seconds("short"))
        self.assertLess(REVEAL_SPAN_BY_FORMAT["long"],
                        REVEAL_SPAN_BY_FORMAT["short"])

    def test_caption_phrase_limits_by_format(self):
        text = " ".join(["word"] * 24) + "."
        scene = Scene(kind="point", heading="H", narration=text)
        long_caps = build_captions([scene], [12.0], gap=0.65, fmt="long")
        short_caps = build_captions([scene], [12.0], gap=0.25,
                                    fmt="short")
        self.assertTrue(all(len(c.text.split()) <= 6
                            for c in long_caps))
        # Shorts now use 5-word phrases (less text wall / tighter sync).
        self.assertTrue(all(len(c.text.split()) <= 5
                            for c in short_caps))
        self.assertEqual(len(split_phrases(text, 6)), 4)

    def test_demo_scenes_render_and_type(self):
        demo = demos.get_demo("demo-website-authentication")
        topic = demo.topic()
        script = build_demo_long(topic)
        spec = FORMATS["long"]
        for i, scene in enumerate(script.scenes):
            animator = visuals.make_animator(
                scene, spec, topic, i, len(script.scenes), 30.0)
            early = animator.frame(1.0)
            settled = animator.frame(25.0)
            self.assertEqual(early.size, (3840, 2160))  # 4K long master
            self.assertNotEqual(early.tobytes(), settled.tobytes(),
                                scene.kind)
        # Typing: fewer code lines visible early than settled.
        code_scene = next(s for s in script.scenes
                          if s.kind == "demo_code"
                          and s.highlight_from > 0)
        animator = visuals.make_animator(code_scene, spec, topic, 4,
                                         len(script.scenes), 30.0)
        self.assertLess(animator.code_visible_count(0.5),
                        animator.code_visible_count(25.0))
        # Output lines arrive gradually, then hold.
        out_scene = next(s for s in script.scenes
                         if s.kind == "demo_output" and not s.code)
        animator = visuals.make_animator(out_scene, spec, topic, 8,
                                         len(script.scenes), 30.0)
        starts = [ln["start"] for ln in animator._demo_output["lines"]]
        self.assertEqual(starts, sorted(starts))
        self.assertLess(max(starts), 30.0 * 0.6)


if __name__ == "__main__":
    unittest.main()
