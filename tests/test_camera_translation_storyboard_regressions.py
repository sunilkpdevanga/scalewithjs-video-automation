"""Camera Translation 4/10 review regressions (2027-01-02).

Dashboard thumbnail "Today 99%", no sign->translation demo, no
visible captions, truncated description "into one seamless", no
hook. Default now: real-time step-by-step mechanism storyboard
(phone scans sign -> OCR boxes -> characters -> translate ->
morph in place -> offline pack), mechanism thumbnail, always-
visible burned captions, complete description, strong demo hook,
comment question. Physical mechanisms generally storyboard;
generic dashboard/App mocks are QA-rejected for them.
"""

import unittest
from datetime import date

from PIL import Image

from scalewithtech import storyboard, visuals
from scalewithtech.config import FORMATS
from scalewithtech.metadata import build_metadata, thumbnail_text
from scalewithtech.models import Scene
from scalewithtech.quality import qa_script_content
from scalewithtech.script import build_script, qa_script
from scalewithtech.topics import resolve_manual_topic


def _camera():
    topic, angle = resolve_manual_topic(
        "curiosity-translate-camera-text")
    return topic, angle


class TestCameraStoryboard(unittest.TestCase):
    def test_storyboard_steps_ordered(self):
        topic, _ = _camera()
        board = storyboard.storyboard_for(topic)
        self.assertEqual(board["kind"], "camera_ocr")
        self.assertEqual(
            [s["id"] for s in board["steps"]],
            ["scan_sign", "detect_boxes", "read_characters",
             "translate_meaning", "morph_in_place",
             "offline_pack"])

    def test_every_scene_routes_to_camera_not_dashboard(self):
        topic, angle = _camera()
        script = build_script(topic, "short", angle=angle)
        for scene in script.scenes:
            if scene.kind == "cta":
                continue
            self.assertEqual(
                visuals.ui_mock_kind(scene, topic), "camera_ocr",
                scene.kind)
        self.assertNotIn("phone", visuals.UI_MOCK_KINDS[:2])

    def test_drawer_animates_steps(self):
        frames = []
        for t in (0.4, 2.4, 4.4, 6.4, 7.6):
            img = Image.new("RGB", (1080, 900), (10, 10, 16))
            visuals.draw_ui_mock(
                img, (20, 20, 1060, 880), "camera_ocr", t, 8.0,
                1.0, None, labels=("OCR boxes find words",))
            frames.append(img.tobytes())
        # Real-time animation: every sampled beat differs.
        self.assertEqual(len(set(frames)), len(frames))

    def test_script_hook_steps_offline_comment(self):
        topic, angle = _camera()
        script = build_script(topic, "short", angle=angle)
        narration = script.narration
        self.assertIn("Watch sign rewrite itself",
                      script.scenes[0].narration)
        for needle in ("OCR boxes", "letters become characters",
                       "Translation models", "morphs in place",
                       "offline packs"):
            self.assertIn(needle, narration)
        cta = script.scenes[-1].narration
        self.assertIn("What surprised?", cta)
        self.assertIn("Comment 1 for OCR boxes", cta)
        self.assertIn("2 for meaning translation", cta)
        self.assertIn("3 for offline pack", cta)
        self.assertNotIn("into one seamless.", narration)
        self.assertNotIn("oCR", narration)
        self.assertTrue(qa_script(script, topic)["passed"])

    def test_description_complete_and_thumbnail_mechanism(self):
        topic, angle = _camera()
        script = build_script(topic, "short", angle=angle)
        meta = build_metadata(script, topic, date(2027, 1, 2))
        self.assertNotIn("into one seamless.\n",
                         meta["description"])
        self.assertIn("into one seamless feature.",
                      meta["description"])
        self.assertEqual(thumbnail_text(script, topic),
                         "SIGN REWRITES ITSELF")
        for fmt in ("short", "long"):
            thumb = visuals.render_thumbnail(
                topic, FORMATS[fmt], meta["thumbnail_text"])
            self.assertEqual(thumb.info.get("cover_mechanism"),
                             "camera_ocr", fmt)
            self.assertIn("mechanism:camera_ocr",
                          thumb.info.get("cover_elements", ()))

    def test_qa_rejects_generic_dashboard_and_missing_step(self):
        topic, angle = _camera()
        script = build_script(topic, "short", angle=angle)
        reasons = storyboard.storyboard_reasons(
            topic, script.scenes,
            mock_kinds=["phone"] * len(script.scenes))
        self.assertTrue(any("generic dashboard" in r
                            for r in reasons))
        stripped = [Scene(kind=s.kind, heading=s.heading,
                          narration="Something happens here today.",
                          body='', bullets=())
                    for s in script.scenes]
        reasons = storyboard.storyboard_reasons(topic, stripped)
        self.assertTrue(any("offline_pack" in r for r in reasons))
        qa = qa_script_content(script, fmt="short", topic=topic)
        check = next(c for c in qa["checks"]
                     if c["name"] == "mechanism_storyboard")
        self.assertTrue(check["ok"], check["detail"])


class TestPhysicalGeneralisation(unittest.TestCase):
    def test_face_unlock_physical_username_keeps_signup(self):
        face, _ = resolve_manual_topic(
            "curiosity-face-unlock-works-dark")
        scene = Scene(kind="hook", heading="HOW?",
                      narration="Face unlock in the dark.")
        self.assertEqual(visuals.ui_mock_kind(scene, face),
                         "physical")
        board = storyboard.storyboard_for(face)
        self.assertGreaterEqual(len(board["steps"]), 4)
        user, _ = resolve_manual_topic(
            "curiosity-username-already-taken")
        self.assertNotEqual(
            visuals.ui_mock_kind(
                Scene(kind="hook", heading="WHY?",
                      narration="Username already taken."), user),
            "phone")

    def test_physical_drawer_animates(self):
        frames = []
        for t in (0.5, 3.0, 6.0):
            img = Image.new("RGB", (1080, 700), (10, 10, 16))
            visuals.draw_ui_mock(
                img, (20, 20, 1060, 680), "physical", t, 8.0, 1.0,
                None, labels=("Infrared dots projected",
                              "Depth map measured",
                              "Template matches owner"))
            frames.append(img.tobytes())
        self.assertEqual(len(set(frames)), len(frames))


class TestCaptionsAlwaysVisible(unittest.TestCase):
    def test_duplicate_caption_still_drawn(self):
        topic, angle = _camera()
        script = build_script(topic, "short", angle=angle)
        scene = script.scenes[1]
        animator = visuals.make_animator(
            scene, FORMATS["short"], topic, 1,
            len(script.scenes), 8.0)
        caption = scene.body  # exact duplicate of on-screen text
        self.assertTrue(
            visuals.caption_duplicates_card(caption, scene))
        with_caption = animator.frame(
            4.0, caption_text=caption, caption_progress=0.5)
        without = animator.frame(4.0, caption_text="")
        self.assertNotEqual(with_caption.tobytes(),
                            without.tobytes())


if __name__ == "__main__":
    unittest.main()
