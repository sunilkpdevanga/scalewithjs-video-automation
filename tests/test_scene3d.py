"""Procedural 3D tech scenes: mapping, camera, determinism, fallback.

The 3D world is a pure function of (seed, t, progress) so chunk-
parallel rendering stays byte-stable; any failure falls back to the
2D living background and never sinks a render (docs/ENGINE.md §10).
"""

import os
import unittest
from unittest import mock

import numpy as np
from PIL import ImageChops

from scalewithtech import scene3d, visuals
from scalewithtech.config import FormatSpec, variant_for_seed
from scalewithtech.models import Scene, Topic

VARIANT = variant_for_seed("scene3d-test")
SMALL_SHORT = FormatSpec("short", 540, 960, 15, 0, 0, (0, 0))
SMALL_LONG = FormatSpec("long", 960, 540, 12, 0, 0, (0, 0))


def topic(category="Databases", slug="cursor-pagination", title="t"):
    return Topic(slug=slug, category=category, title=title, hook="",
                 points=(), code="", language="javascript",
                 misconception="", fact="", sources=(), tags=())


class TestWorldMapping(unittest.TestCase):
    def test_category_mapping_covers_all_pillars(self):
        pillars = ["JavaScript", "TypeScript", "React", "Next.js",
                   "Node.js", "Backend", "Databases", "APIs", "Security",
                   "Testing", "Browser & Performance", "DevOps & Cloud",
                   "System Design", "AI Engineering", "Career",
                   "Tech Facts"]
        for cat in pillars:
            kind = scene3d.world_kind_for(
                topic(category=cat, slug="plain-topic", title="Plain"),
                Scene("hook", "STOP.", "n"))
            self.assertIsNotNone(kind, cat)

    def test_keyword_mapping_beats_category(self):
        cases = [("cache-strategy", "cache"), ("job-queue-basics", "queue"),
                 ("jwt-auth", "security"), ("docker-deploy", "cloud"),
                 ("sql-index", "database"), ("api-gateway", "server"),
                 ("react-render", "browser"),
                 ("load-balancing", "network")]
        for slug, expected in cases:
            kind = scene3d.world_kind_for(
                topic(category="Backend", slug=slug, title=slug),
                Scene("diagram", "A concrete case", "n"))
            self.assertEqual(kind, expected, slug)

    def test_text_dense_kinds_stay_2d(self):
        for kind in ("code", "demo_code", "demo_output", "recap",
                     "pitfall", "exercise", "roadmap"):
            self.assertIsNone(scene3d.world_kind_for(
                topic(), Scene(kind, "h", "n")), kind)

    def test_key_kinds_get_worlds_both_formats(self):
        for kind in ("hook", "chapter", "diagram", "point", "fact",
                     "cta"):
            self.assertIsNotNone(scene3d.world_kind_for(
                topic(), Scene(kind, "h", "n")), kind)

    def test_env_kill_switch(self):
        with mock.patch.dict(os.environ, {"SWT_NO_3D": "1"}):
            self.assertIsNone(scene3d.world_kind_for(
                topic(), Scene("hook", "STOP.", "n")))


class TestCameraAndLighting(unittest.TestCase):
    def setUp(self):
        self.world = scene3d.make_world(
            topic(), Scene("hook", "STOP.", "n"), 0, VARIANT)

    def test_camera_orbits_and_pushes_in(self):
        eye0, _ = self.world.camera(0.0, 8.0, aspect=0.5625)
        eye1, _ = self.world.camera(4.0, 8.0, aspect=0.5625)
        eye2, _ = self.world.camera(8.0, 8.0, aspect=0.5625)
        # Angle changes (orbit) and radius shrinks (push-in).
        ang = lambda e: np.arctan2(e[0], e[2])
        self.assertGreater(abs(ang(eye2) - ang(eye0)), 0.25)
        radius = lambda e: float(np.hypot(e[0], e[2]))
        self.assertLess(radius(eye2), radius(eye0) - 1.0)
        self.assertNotAlmostEqual(float(eye1[1]), float(eye0[1]),
                                  places=2)

    def test_lighting_arc_day_sunset_night(self):
        day = scene3d.lighting_at(0.05)
        sunset = scene3d.lighting_at(0.68)
        night = scene3d.lighting_at(0.97)
        # Horizon warms at sunset, sky darkens + emissive rises at night.
        self.assertGreater(sunset["horizon"][0], day["horizon"][0] + 80)
        self.assertLess(sum(night["sky_top"]), sum(day["sky_top"]))
        self.assertGreater(night["emissive"], day["emissive"] * 2)
        self.assertEqual(scene3d.lighting_at(-1)["sky_top"],
                         scene3d.lighting_at(0)["sky_top"])
        self.assertEqual(scene3d.lighting_at(2)["sky_top"],
                         scene3d.lighting_at(1)["sky_top"])


class TestRenderDeterminismAndMotion(unittest.TestCase):
    def test_same_seed_same_frame_different_seed_differs(self):
        scene = Scene("hook", "STOP.", "n")
        a = scene3d.make_world(topic(), scene, 0, VARIANT)
        b = scene3d.make_world(topic(), scene, 0, VARIANT)
        c = scene3d.make_world(topic(), scene, 0,
                               variant_for_seed("another-video"))
        fa = a.render(540, 960, 2.0, 8.0, 0.2)
        fb = b.render(540, 960, 2.0, 8.0, 0.2)
        fc = c.render(540, 960, 2.0, 8.0, 0.2)
        self.assertEqual(fa.tobytes(), fb.tobytes())
        self.assertNotEqual(fa.tobytes(), fc.tobytes())

    def test_every_world_moves_and_is_not_blank(self):
        cases = [("Databases", "cursor-pagination"),
                 ("Security", "jwt-auth"),
                 ("System Design", "load-balancing"),
                 ("React", "dom-render"), ("Backend", "api-design"),
                 ("JavaScript", "closures"), ("DevOps & Cloud", "docker"),
                 ("Backend", "cache-strategy"),
                 ("Backend", "job-queue"), ("Tech Facts", "tower-fact")]
        for cat, slug in cases:
            world = scene3d.make_world(
                topic(category=cat, slug=slug, title=slug),
                Scene("hook", "STOP.", "n"), 0, VARIANT)
            f1 = world.render(540, 960, 3.0, 8.0, 0.4)
            f2 = world.render(540, 960, 3.5, 8.0, 0.41)
            diff = ImageChops.difference(f1.convert("L"),
                                         f2.convert("L"))
            changed = sum(diff.histogram()[7:]) / (540 * 960)
            self.assertGreater(changed, 0.02,
                               f"{world.kind} stagnant")
            self.assertGreater(len(set(list(f1.convert('L').getdata())[::997])),
                               12, f"{world.kind} looks blank")


class TestAnimatorIntegrationAndFallback(unittest.TestCase):
    def test_animator_uses_world_and_keeps_text_layer(self):
        scene = Scene("hook", "WRONG.", "n",
                      body="Offset pagination can skip rows silently",
                      bullets=("1 · Problem", "2 · Fix", "3 · Index"))
        for spec in (SMALL_SHORT, SMALL_LONG):
            animator = visuals.make_animator(scene, spec, topic(), 0, 9,
                                             7.0, VARIANT)
            self.assertEqual(animator.world_kind, "database")
            frame = animator.frame(3.0, global_t=3.0, progress=0.1,
                                   caption_text="Offset pagination",
                                   caption_progress=0.5)
            self.assertEqual(frame.size, (spec.width, spec.height))

    def test_code_scene_has_no_world(self):
        animator = visuals.make_animator(
            Scene("code", "Fix", "n", code="const a = 1;"),
            SMALL_SHORT, topic(), 3, 9, 7.0, VARIANT)
        self.assertIsNone(animator.world)

    def test_render_failure_falls_back_to_2d(self):
        animator = visuals.make_animator(
            Scene("hook", "WRONG.", "n", body="b"), SMALL_SHORT,
            topic(), 0, 9, 7.0, VARIANT)
        self.assertIsNotNone(animator.world)
        with mock.patch.object(animator.world, "render",
                               side_effect=RuntimeError("boom")):
            frame = animator.frame(2.0, global_t=2.0, progress=0.1)
        self.assertEqual(frame.size, (540, 960))
        self.assertIsNone(animator.world)  # disabled after failure
        frame2 = animator.frame(2.5, global_t=2.5, progress=0.12)
        self.assertEqual(frame2.size, (540, 960))

    def test_make_world_failure_falls_back(self):
        with mock.patch.object(scene3d, "make_world",
                               side_effect=RuntimeError("boom")):
            animator = visuals.make_animator(
                Scene("hook", "WRONG.", "n", body="b"), SMALL_LONG,
                topic(), 0, 9, 7.0, VARIANT)
        self.assertIsNone(animator.world)
        self.assertEqual(
            animator.frame(2.0, progress=0.1).size, (960, 540))


if __name__ == "__main__":
    unittest.main()
