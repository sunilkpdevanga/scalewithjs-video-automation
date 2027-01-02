"""Spam Short 5.5/10 visual regressions (2027-01-02).

Repeated labels / text slides, no real email, score or Junk
split. The renderer now shows the authored mechanism: email
arrives -> sender/authentication/links/wording chips light ->
EXAMPLE score climbs to 92% -> flies into Junk (Inbox separate)
-> OTP misclassified -> Not spam rescue + retrain. Cover /
thumbnail shows that mechanism, never a dashboard.
"""

import inspect
import unittest

from PIL import Image

from scalewithtech import storyboard, visuals
from scalewithtech.config import FORMATS
from scalewithtech.models import Scene
from scalewithtech.topics import resolve_manual_topic


def _spam():
    topic, _angle = resolve_manual_topic(
        "curiosity-spam-filter-catches-junk")
    return topic


def _frame(t, stage=0, size=(1080, 760), scale=1.0):
    img = Image.new("RGB", size, (10, 10, 16))
    visuals.draw_ui_mock(
        img, (16, 16, size[0] - 16, size[1] - 16), "spam_filter",
        t, 8.0, scale, None,
        labels=("Email signals light up",
                "Spam score decides folder",
                "OTP rescued from Junk"),
        stage=stage, scene_text="spam filter email inbox junk")
    return img


class TestSpamRouting(unittest.TestCase):
    def test_storyboard_and_mock_kind_registered(self):
        board = storyboard.storyboard_for(_spam())
        self.assertEqual(board["kind"], "spam_filter")
        self.assertEqual(
            [s["id"] for s in board["steps"]],
            ["email_arrives", "signals_light", "score_meter",
             "flies_to_junk", "otp_misclassified",
             "rescue_retrain"])
        self.assertIn("spam_filter", visuals.UI_MOCK_KINDS)
        self.assertIn("spam_filter", visuals._MOCK_DRAWERS)
        params = inspect.signature(
            visuals._mock_spam_filter).parameters
        self.assertIn("scene_text", params)

    def test_every_scene_routes_to_spam_not_generic(self):
        topic = _spam()
        # Headings full of generic-mock bait: email/inbox (chat),
        # 92% score (chart), phone/screen (phone dashboard).
        for heading in ("92% SPAM? JUNK!", "Check your inbox email",
                        "Score 92 percent on your phone screen",
                        "OTP code in the junk folder"):
            scene = Scene(kind="point", heading=heading,
                          narration=heading)
            self.assertEqual(
                visuals.ui_mock_kind(scene, topic), "spam_filter",
                heading)
        scene = Scene(kind="hook",
                      heading="How the spam filter scores email",
                      narration="How the spam filter scores email")
        self.assertEqual(visuals.ui_mock_kind(scene), "spam_filter")

    def test_other_topics_not_hijacked(self):
        camera, _ = resolve_manual_topic(
            "curiosity-translate-camera-text")
        scene = Scene(kind="hook", heading="SIGN REWRITES ITSELF",
                      narration="Camera translation OCR.")
        self.assertEqual(
            visuals.ui_mock_kind(scene, camera), "camera_ocr")
        user, _ = resolve_manual_topic(
            "curiosity-username-already-taken")
        self.assertNotEqual(
            visuals.ui_mock_kind(
                Scene(kind="hook", heading="WHY?",
                      narration="Username already taken."), user),
            "spam_filter")


class TestSpamAnimation(unittest.TestCase):
    def test_beats_animate_and_settled_hold_moves(self):
        frames = [_frame(t).tobytes()
                  for t in (0.5, 1.8, 3.0, 3.65, 4.6, 5.6, 7.4)]
        self.assertEqual(len(set(frames)), len(frames))
        # Settled hold (p complete) still moves: scan/pulse/dots.
        self.assertNotEqual(_frame(7.4, stage=3).tobytes(),
                            _frame(7.9, stage=3).tobytes())
        self.assertNotEqual(_frame(7.4, stage=1).tobytes(),
                            _frame(7.9, stage=1).tobytes())

    def test_point_stages_emphasise_their_pair(self):
        # Stage 0 settled == stage 3 settled (both end rescued);
        # the three point stages hold three distinct pair states.
        settled = [_frame(7.4, stage=s).tobytes()
                   for s in (1, 2, 3)]
        self.assertEqual(len(set(settled)), len(settled))

    def test_real_email_card_and_junk_split_render(self):
        # Mid-flight / in-Junk frame: a light email card and red
        # Junk accents are actually on screen, not text slides.
        img = _frame(4.4)
        pixels = list(img.getdata())
        light_card = sum(1 for r, g, b in pixels
                         if r > 220 and g > 210 and b > 190)
        red = sum(1 for r, g, b in pixels
                  if r > 180 and g < 110 and b < 110)
        self.assertGreater(light_card, 800)
        self.assertGreater(red, 200)

    def test_wide_and_shallow_boxes_render(self):
        for size, scale in (((1690, 460), 1.0), ((1690, 230), 1.0),
                            ((730, 690), 1.0), ((790, 330), 1.0)):
            img = _frame(3.65, size=size, scale=scale)
            self.assertEqual(img.size, size)
            self.assertGreater(len(set(img.getdata())), 40)


class TestSpamStageLabels(unittest.TestCase):
    """Flagship declutter: each beat shows only its own labels.

    No persistent header/chips/folders/buttons/numbered strip at
    full strength in every stage (crowded-dashboard review)."""

    def test_label_groups_are_stage_specific(self):
        groups = visuals._spam_visible_groups
        # Arrival: hero email alone.
        self.assertEqual(groups(0.05), ("email",))
        # Signals beat: chips only — no meter, folders or buttons.
        self.assertEqual(groups(0.25), ("email", "signals"))
        # Stage 1 settled (q=0.335) must not show a stray meter.
        self.assertNotIn("score", groups(0.335))
        self.assertNotIn("folders", groups(0.335))
        # Score beat: meter joins, folders not yet, chips still lit.
        self.assertIn("score", groups(0.42))
        self.assertIn("signals", groups(0.42))
        # Flight: chips have left, Inbox/Junk split is present.
        self.assertNotIn("signals", groups(0.58))
        self.assertIn("folders", groups(0.58))
        self.assertNotIn("rescue", groups(0.58))
        # OTP misclassified: no rescue buttons yet.
        self.assertIn("otp", groups(0.80))
        self.assertNotIn("rescue", groups(0.80))
        self.assertNotIn("signals", groups(0.80))
        # Rescue: Not spam/retrain appear, chips stay gone.
        self.assertIn("rescue", groups(0.95))
        self.assertNotIn("signals", groups(0.95))

    def test_settled_stage2_hold_moves(self):
        self.assertNotEqual(_frame(7.4, stage=2).tobytes(),
                            _frame(7.9, stage=2).tobytes())


class TestSpamCover(unittest.TestCase):
    def test_cover_and_thumbnail_show_mechanism(self):
        topic = _spam()
        for fmt in ("short", "long"):
            thumb = visuals.render_thumbnail(
                topic, FORMATS[fmt],
                storyboard.SPAM_FILTER_THUMBNAIL)
            self.assertEqual(thumb.info.get("cover_mechanism"),
                             "spam_filter", fmt)
            self.assertIn("mechanism:spam_filter",
                          thumb.info.get("cover_elements", ()))
            self.assertEqual(thumb.info.get("cover_hook"),
                             "92% SPAM? JUNK!")
            self.assertLessEqual(thumb.info.get("cover_words"), 5)
            # Dedicated cover mechanism: only the three readable
            # labels, in a large box (not a small dashboard).
            self.assertEqual(
                thumb.info.get("cover_mechanism_labels"),
                ("EXAMPLE 92%", "Inbox", "Junk"))
            bx0, by0, bx1, by1 = thumb.info["cover_mechanism_box"]
            self.assertGreater((bx1 - bx0) / thumb.width, 0.40)
            self.assertGreater((by1 - by0) / thumb.height, 0.25)
            self.assertGreater(len(set(
                thumb.resize((180, 180)).getdata())), 40)


if __name__ == "__main__":
    unittest.main()
