"""Caching Long 7/10 conditional-fail regressions.

Opening visual matches topic (cache mechanism, no UNIQUE, no
debounce/app), generic handover/second-year/feedback filler banned,
complete valid code syntax, checklist voice/screen count match,
exact standard intro/outro, natural no-rush teaching without
filler padding.
"""
import unittest

from scalewithtech import quality, script, topics, visuals
from scalewithtech.models import Scene
from scalewithtech.teaching_qa import (
    checklist_voice_screen_reasons, code_syntax_reasons,
    generic_filler_hits, intro_outro_exact_reasons)


def caching_long(slug="system-design-cdn-edge-caching"):
    topic, angle = topics.resolve_manual_topic(slug)
    return topic, script.build_long(topic, angle=angle or "core")


class TestCachingVisual(unittest.TestCase):
    def test_opening_and_scenes_use_cache_mechanism(self):
        for slug in ("system-design-cdn-edge-caching",
                     "ev-caching-layer-strategies-core-beginner-performance"):
            topic, long = caching_long(slug)
            kinds = [visuals.ui_mock_kind(scene, topic)
                     for scene in long.scenes]
            self.assertEqual(kinds[0], "cache", slug)
            self.assertNotIn("debounce", kinds, slug)
            self.assertNotIn("phone", kinds, slug)
            self.assertNotIn("database", kinds, slug)

    def test_stampede_coalescing_is_not_debounce(self):
        topic, long = caching_long(
            "ev-caching-layer-strategies-core-beginner-performance")
        stampede = next(s for s in long.scenes
                        if "stampede" in s.narration.lower())
        self.assertEqual(visuals.ui_mock_kind(stampede, topic), "cache")

    def test_database_mock_unique_only_when_unique_story(self):
        from PIL import Image
        from scalewithtech.config import variant_for_seed
        from scalewithtech.visuals import draw_ui_mock
        VARIANT = variant_for_seed("cache|test")
        # Routing: generic database scene is database, cache scene
        # never routes there; UNIQUE text is gated in the drawer by
        # unique/constraint wording (see _mock_database).
        scene = Scene(kind="point", heading="1. Query the table",
                      body="database index query rows",
                      narration="Query the table by index.")
        self.assertEqual(visuals.ui_mock_kind(scene), "database")
        img = Image.new("RGB", (860, 520), (8, 8, 12))
        draw_ui_mock(img, (20, 20, 840, 500), "cache", 3.2, 6.0, 1.0,
                     VARIANT, labels=("Check cache first",
                                      "Fill on miss",
                                      "Invalidate on write"), stage=3,
                     scene_text="cache ttl invalidation")
        self.assertNotEqual(img.tobytes(),
                            Image.new("RGB", (860, 520),
                                      (8, 8, 12)).tobytes())


class TestNoGenericFiller(unittest.TestCase):
    def test_handover_second_year_feedback_banned(self):
        text = ("Code that states its assumption survives handover. "
                "Consider the second year, not the second week. "
                "Look for the missing feedback loop.")
        self.assertTrue(generic_filler_hits(text))

    def test_caching_long_has_no_generic_filler(self):
        for slug in ("system-design-cdn-edge-caching",
                     "ev-caching-layer-strategies-core-beginner-performance"):
            _, long = caching_long(slug)
            self.assertEqual(generic_filler_hits(long.narration), [],
                             slug)
            self.assertNotIn("handover", long.narration.lower())
            self.assertNotIn("second year", long.narration.lower())
            self.assertNotIn("feedback loop", long.narration.lower())


class TestCodeSyntaxComplete(unittest.TestCase):
    def test_unbalanced_braces_parens_rejected(self):
        self.assertTrue(code_syntax_reasons(
            "function f() { return 1;", "javascript"))
        self.assertTrue(code_syntax_reasons(
            "const x = (1 + 2;", "javascript"))
        self.assertTrue(code_syntax_reasons(
            "const a = [1,", "javascript"))
        self.assertTrue(code_syntax_reasons(
            'const s = "unterminated;', "javascript"))
        self.assertFalse(script.check_code_syntax(
            "function f() { return 1;", "javascript")[0])

    def test_complete_code_passes_all_languages(self):
        self.assertEqual(code_syntax_reasons(
            "async function getProduct(cache, db, id) {\n"
            "  const key = `product:${id}`;\n"
            "  const hit = await cache.get(key);\n"
            "  if (hit) return JSON.parse(hit);\n"
            "  return db.products.findById(id);\n}", "javascript"), [])
        self.assertTrue(script.check_code_syntax(
            "type A = { x: string };", "typescript")[0])
        self.assertTrue(script.check_code_syntax(
            "SELECT id FROM users WHERE id = 1;", "sql")[0])
        self.assertFalse(script.check_code_syntax(
            "def f(:\n    pass", "python")[0])

    def test_caching_code_scenes_complete(self):
        topic, long = caching_long()
        for scene in long.scenes:
            if scene.code.strip():
                ok, detail = script.check_code_syntax(
                    scene.code, scene.language)
                self.assertTrue(ok, (scene.heading, detail))


class TestChecklistAndIntroOutro(unittest.TestCase):
    def test_checklist_voice_screen_count_match(self):
        topic, long = caching_long()
        recap = next(s for s in long.scenes if s.kind == "recap")
        self.assertEqual(len(recap.bullets), 4)
        self.assertEqual(checklist_voice_screen_reasons(long.scenes), [])
        # Renderer shows every bullet, not the CTA cap of 3.
        from scalewithtech.config import FormatSpec
        spec = FormatSpec("long", 960, 540, 24, 430, 3200, (200, 1200))
        anim = visuals.SceneAnimator(recap, spec, topic, 12,
                                     len(long.scenes), 10.0)
        self.assertEqual(len(anim.recap_layout["labels"]), 4)

    def test_checklist_mismatch_rejected(self):
        scene = Scene(
            kind="recap", heading="Best-practice checklist",
            bullets=("One check", "Two check", "Three check",
                     "Four check"),
            narration="Steal this checklist. 1: One check. "
                      "2: Two check. 3: Three check.")
        self.assertTrue(checklist_voice_screen_reasons([scene]))

    def test_exact_standard_intro_outro(self):
        topic, long = caching_long()
        self.assertTrue(long.scenes[0].narration.startswith(
            "Hi precious viewers, welcome to ScaleWithTech, where you will get daily tech insights, JavaScript, frameworks, AI tools, and interesting real-time facts to help you grow faster."))
        self.assertTrue(long.scenes[-1].narration.rstrip().endswith(
            "Thank you precious viewers for watching. Subscribe to ScaleWithTech for daily tech insights and interesting real-time facts. See you in the next video."))
        self.assertIn("scalewithtech.pages.dev",
                      long.scenes[-1].body)
        self.assertIn("scalewithtech.daily",
                      long.scenes[-1].body)
        self.assertEqual(
            intro_outro_exact_reasons(long.scenes, "long"), [])
        qa = script.qa_script(long, topic)
        self.assertTrue(qa["passed"],
                        [c for c in qa["checks"] if not c["ok"]])
        report = quality.qa_script_content(
            long, fmt="long", technical=True, lesson_has_code=True,
            title=long.title, topic=topic)
        self.assertTrue(report["passed"],
                        [c for c in report["checks"] if not c["ok"]])


if __name__ == "__main__":
    unittest.main()
