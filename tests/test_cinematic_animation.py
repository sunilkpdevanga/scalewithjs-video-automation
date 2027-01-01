"""Flagship cinematic animation regressions (docs/ENGINE.md section 11).

Beat cadence 2-4s both formats, glass material exact-size contract,
slam/ghost entrances, foreground depth layer, typed code, punch
transitions with exact endpoints, 3D floating panels + beat ring +
camera roll/focal, resolution-agnostic rendering (incl. a 4K-class
spec), and settled-hold motion (freeze QA guard) at fine time steps.
"""

import unittest

from PIL import Image, ImageChops

from scalewithtech import scene3d, visuals
from scalewithtech.config import FormatSpec, variant_for_seed
from scalewithtech.models import Scene, Topic

TOPIC = Topic(
    slug="clean-code-habits", category="JavaScript",
    title="Stop Coding Like It's 2015", hook="STOP",
    points=(), code="const data = fetchUsers();\nconst temp = true;\n"
                    "const userProfile = fetchUsers();",
    language="javascript", misconception="", fact="", sources=(),
    tags=())
VARIANT = variant_for_seed("short|clean-code|2027-01-01|s0|core")
SMALL_SHORT = FormatSpec("short", 540, 960, 15, 0, 0, (0, 0))
SMALL_LONG = FormatSpec("long", 960, 540, 12, 0, 0, (0, 0))
UHD_SHORT = FormatSpec("short", 2160, 3840, 30, 0, 0, (0, 0))
UHD_LONG = FormatSpec("long", 3840, 2160, 24, 0, 0, (0, 0))


def _diff(a, b):
    diff = ImageChops.difference(a.convert("L"), b.convert("L"))
    hist = diff.histogram()
    return sum(hist[7:]) / (a.width * a.height)


class TestBeatCadence(unittest.TestCase):
    def test_beats_every_2_to_4_seconds_both_formats(self):
        for is_short in (True, False):
            interval = visuals.beat_interval(is_short)
            self.assertGreaterEqual(interval, 2.0)
            self.assertLessEqual(interval, 4.0)
            events = visuals.beat_events(30.0, is_short)
            gaps = [b - a for a, b in zip(events, events[1:])]
            self.assertTrue(all(2.0 <= g <= 4.0 for g in gaps))
            # Long-form beats slower than Shorts (calm pacing).
        self.assertGreater(visuals.beat_interval(False),
                           visuals.beat_interval(True))

    def test_beat_phase_and_overlay_changes_frame(self):
        idx, since = visuals.beat_phase(0.15, True)
        self.assertEqual((idx, round(since, 3)), (0, 0.0))
        idx, since = visuals.beat_phase(3.05, True)
        self.assertEqual(idx, 1)
        self.assertAlmostEqual(since, 0.10, places=2)
        scene = Scene("recap", "Your 3 moves", "n",
                      bullets=("Name things", "Handle errors", "Ship small"))
        animator = visuals.make_animator(scene, SMALL_SHORT, TOPIC, 3, 5,
                                         8.0, VARIANT)
        on_beat = animator.frame(3.25, global_t=3.25)   # beat 2.95 + .3
        off_beat = animator.frame(4.60, global_t=4.60)  # between beats
        self.assertGreater(_diff(on_beat, off_beat), 0.01)


class TestGlassMaterial(unittest.TestCase):
    def test_exact_size_and_face_inset(self):
        for w, h in [(600, 160), (300, 300), (120, 64)]:
            sprite = visuals.glass_panel_sprite(w, h, 1.0, VARIANT)
            self.assertEqual(sprite.size, (w, h))
            face = sprite.info["glass_face"]
            self.assertLess(face[2], w)
            self.assertLess(face[3], h)
            # Rim light: top edge brighter than the panel body centre.
            self.assertGreater(sum(sprite.getpixel((w // 2, 2))[:3]),
                               sum(sprite.getpixel((w // 2, h // 2))[:3]))

    def test_code_panel_width_contract_kept(self):
        zone = visuals.safe_zone(SMALL_SHORT)
        x0, _y0, x1, y1 = zone["content"]
        prep = visuals.prepare_code(TOPIC.code, (x0, 300, x1, y1), 0.5,
                                    VARIANT, "naming.js")
        self.assertEqual(prep["panel_x"] + prep["panel"].width, x1)
        self.assertIn("reflection", prep)


class TestKineticAndDepth(unittest.TestCase):
    def test_slam_entrance_settles_to_exact_sprite(self):
        sprite = Image.new("RGBA", (200, 80), (255, 214, 0, 255))
        el = {"sprite": sprite, "x": 100, "y": 100, "start": 0.0,
              "dur": 0.55, "mode": "slam", "dist": 30}
        early = Image.new("RGB", (540, 960), (0, 0, 0))
        visuals.draw_element(early, el, 0.10)
        settled = Image.new("RGB", (540, 960), (0, 0, 0))
        visuals.draw_element(settled, el, 0.60)
        # Slam starts oversize: more lit pixels early than settled.
        lit = lambda im: sum(1 for v in im.convert("L").getdata() if v > 40)
        self.assertGreater(lit(early), lit(settled))

    def test_foreground_chips_exist_and_move(self):
        for spec in (SMALL_SHORT, SMALL_LONG):
            chips = visuals._foreground_chips(spec, VARIANT)
            self.assertEqual(len(chips), 2)
            a = Image.new("RGB", (spec.width, spec.height), (0, 0, 0))
            b = a.copy()
            visuals.draw_foreground(a, spec, VARIANT, 1.0)
            visuals.draw_foreground(b, spec, VARIANT, 2.0)
            self.assertGreater(_diff(a, b), 0.0005)

    def test_background_depth_layers(self):
        cards = visuals._glass_cards(VARIANT, 720, 1280)
        depths = [c["depth"] for c in cards]
        self.assertGreaterEqual(len(cards), 5)
        self.assertLess(min(depths), 0.4)
        self.assertGreater(max(depths), 0.8)


class TestCodeTyping(unittest.TestCase):
    def test_code_types_in_and_completes(self):
        scene = Scene("code", "1 · Name things", "n", code=TOPIC.code)
        animator = visuals.make_animator(scene, SMALL_SHORT, TOPIC, 2, 5,
                                         8.0, VARIANT)
        mid = animator.frame(2.2, global_t=2.2)
        late = animator.frame(7.9, global_t=7.9)
        self.assertGreater(_diff(mid, late), 0.005)
        self.assertEqual(animator.code_visible_count(7.9), 3)


class TestTransitions(unittest.TestCase):
    def test_punch_transition_endpoints_exact(self):
        prev = Image.new("RGB", (540, 960), (200, 0, 0))
        curr = Image.new("RGB", (540, 960), (0, 0, 200))
        for direction in ("push-left", "push-right", "push-up", "wipe"):
            start = visuals.transition_frame(prev, curr, 0.0, direction,
                                             VARIANT, spec=SMALL_SHORT)
            end = visuals.transition_frame(prev, curr, 1.0, direction,
                                           VARIANT, spec=SMALL_SHORT)
            mid = visuals.transition_frame(prev, curr, 0.5, direction,
                                           VARIANT, spec=SMALL_SHORT)
            self.assertEqual(_diff(start, prev), 0.0)
            self.assertEqual(_diff(end, curr), 0.0)
            self.assertGreater(_diff(mid, prev), 0.05, direction)


class TestScene3dCinematic(unittest.TestCase):
    def setUp(self):
        self.world = scene3d.make_world(
            TOPIC, Scene("hook", "STOP", "n"), 0, VARIANT)

    def test_floating_panels_and_beat_ring(self):
        self.assertGreaterEqual(len(self.world._panels), 4)
        faces, lines, glows = self.world._dynamic(1.0)
        self.assertTrue(faces and lines and glows)
        self.assertIsNotNone(self.world.beat_ring(0.30, True))
        self.assertIsNone(self.world.beat_ring(2.00, True))
        # Long interval differs (calm pacing), same offset.
        self.assertIsNotNone(self.world.beat_ring(0.30, False))

    def test_camera_roll_and_focal_punch(self):
        self.assertNotAlmostEqual(self.world.roll_at(1.0),
                                  self.world.roll_at(3.0), places=3)
        self.assertLess(self.world.focal_scale_at(0.0, 8.0),
                        self.world.focal_scale_at(8.0, 8.0))
        a = self.world.render(540, 960, 2.0, 8.0, 0.4)
        b = self.world.render(540, 960, 2.5, 8.0, 0.4)
        self.assertGreater(_diff(a, b), 0.01)


class TestResolutionAgnostic(unittest.TestCase):
    def test_uhd_specs_render_same_scenes(self):
        # 4K coming separately: animation must not assume 1440p-class.
        scene = Scene("point", "1. Name things", "n",
                      body="Name things for intent.", bullets=("1 / 3",))
        for spec in (UHD_SHORT, UHD_LONG):
            animator = visuals.make_animator(scene, spec, TOPIC, 1, 5,
                                             8.0, VARIANT)
            frame = animator.frame(3.2, global_t=3.2, progress=0.4)
            self.assertEqual(frame.size, (spec.width, spec.height))


class TestFreezeGuard(unittest.TestCase):
    def test_settled_hold_moves_at_quarter_second_steps(self):
        scenes = [
            Scene("hook", "STOP", "n", body="coding like it's 2015"),
            Scene("recap", "Your 3 moves", "n",
                  bullets=("Name things", "Handle errors", "Ship small")),
            Scene("code", "1 · Name things", "n", code=TOPIC.code),
            Scene("cta", "ScaleWithTech", "n", body="daily tech insights"),
        ]
        for spec in (SMALL_SHORT, SMALL_LONG):
            for i, scene in enumerate(scenes):
                animator = visuals.make_animator(scene, spec, TOPIC, i,
                                                 len(scenes), 10.0, VARIANT)
                f1 = animator.frame(8.0, global_t=108.0, progress=0.8)
                f2 = animator.frame(8.25, global_t=108.25, progress=0.81)
                self.assertGreater(
                    _diff(f1, f2), 0.004,
                    f"{spec.name} {scene.kind} stagnant at 0.25s step")


if __name__ == "__main__":
    unittest.main()
