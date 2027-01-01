"""Regressions from user frame review + Kokoro run #10 (44.27s)."""
import unittest

from PIL import Image

from scalewithtech import captions as captions_mod
from scalewithtech import quality, render, tts_kokoro, visuals
from scalewithtech.config import SHORT, variant_for_seed
from scalewithtech.models import Scene, Topic
from scalewithtech.script import build_short, qa_script
from scalewithtech.topics import all_topics

VARIANT = variant_for_seed("short|review|2027-01-01|s0|core")
TOPIC = Topic(
    slug="ev-deadlock-detection-handling", category="Databases",
    title="Deadlock Detection Handling",
    hook="Deadlocks abort one transaction to break the cycle.",
    points=(
        "A transaction groups statements so they commit together or "
        "roll back together.",
        "Isolation levels decide what concurrent transactions can see.",
        "Deadlocks are normal under contention and need whole retries.",
    ),
    code="BEGIN;\nUPDATE accounts SET balance = balance - 100 WHERE id = 1;\n"
         "UPDATE accounts SET balance = balance + 100 WHERE id = 2;\nCOMMIT;",
    language="sql",
    misconception="Two separate database writes are one safe transfer.",
    fact="MVCC lets readers see a consistent snapshot.",
    sources=(), tags=("transactions", "deadlock detection"))


class TestDurationCalibration(unittest.TestCase):
    def test_kokoro_speed_and_word_band_land_42_to_55(self):
        self.assertEqual(tts_kokoro.SPEEDS["short"], 0.94)
        for topic in all_topics():
            script = build_short(topic)
            self.assertTrue(100 <= script.word_count <= 112,
                            (topic.slug, script.word_count))
            self.assertTrue(42 <= script.estimated_seconds() <= 55,
                            (topic.slug, script.estimated_seconds()))
            self.assertTrue(qa_script(script, topic)["passed"], topic.slug)
        # Tight 42-55 target, 55-60 warns, >=60 hard-fails, no 50 floor.
        self.assertTrue(quality.duration_check(42, SHORT)["ok"])
        self.assertTrue(quality.duration_check(44.27, SHORT)["ok"])
        self.assertTrue(quality.duration_check(49.9, SHORT)["ok"])
        self.assertTrue(quality.duration_check(55, SHORT)["ok"])
        warn = quality.duration_check(58, SHORT)
        self.assertTrue(warn["ok"])
        self.assertEqual(warn.get("level"), "warn")
        self.assertFalse(quality.duration_check(60, SHORT)["ok"])
        self.assertFalse(quality.duration_check(41.9, SHORT)["ok"])


class TestMythHookAndFilenames(unittest.TestCase):
    def test_hook_states_false_belief_first(self):
        script = build_short(TOPIC)
        hook = script.scenes[0]
        self.assertEqual(hook.heading, "MYTH.")
        self.assertTrue(hook.narration.startswith(
            "My precious viewers. MYTH. "))
        self.assertIn("Wrong.", hook.narration)
        self.assertTrue(hook.body.startswith("False belief: "))
        self.assertLessEqual(len(hook.narration.split(".")[2].split()), 11)

    def test_code_filename_matches_lesson_not_slug(self):
        script = build_short(TOPIC)
        names = [s.filename for s in script.scenes if s.kind == "code"]
        self.assertIn("transactions.sql", names)
        self.assertNotIn("deadlock-detection.sql", names)

    def test_recap_labels_complete_and_bodies_short(self):
        script = build_short(TOPIC)
        recap = next(s for s in script.scenes if s.kind == "recap")
        self.assertTrue(all(len(b.split()) >= 4 for b in recap.bullets))
        for scene in script.scenes:
            if scene.kind in ("point", "pitfall", "fact"):
                self.assertLessEqual(len(scene.body.split()), 12,
                                     (scene.kind, scene.body))


class TestCaptions(unittest.TestCase):
    def test_duplicate_caption_suppressed_only_when_card_same(self):
        scene = Scene("point", "1. Atomicity",
                      "One. A transaction groups statements together.",
                      body="A transaction groups statements together",
                      bullets=("1 / 3",))
        self.assertTrue(visuals.caption_duplicates_card(
            "A transaction groups statements", scene))
        self.assertFalse(visuals.caption_duplicates_card(
            "Number three breaks production", scene))

    def test_chunk_caption_clock_not_scene_clock(self):
        caps = [captions_mod.Caption(0.0, 2.0, "chunk words", 0)]
        text, progress, _ = render._caption_at(caps, 1.0)
        self.assertEqual(text, "chunk words")
        self.assertAlmostEqual(progress, 0.5)
        # Weighted phrase timing: punctuation/long words get more span.
        self.assertGreater(captions_mod._phrase_weight("extraordinary."),
                           captions_mod._phrase_weight("a cat"))


class TestVisuals(unittest.TestCase):
    def test_transition_single_header(self):
        prev = Image.new("RGB", (SHORT.width, SHORT.height), (200, 0, 0))
        curr = Image.new("RGB", (SHORT.width, SHORT.height), (0, 0, 200))
        mid = visuals.transition_frame(prev, curr, 0.5, "push-left",
                                       VARIANT, spec=SHORT)
        self.assertEqual(mid.getpixel((10, 10)), (0, 0, 200))
        self.assertEqual(mid.getpixel((SHORT.width - 10, 10)), (0, 0, 200))

    def test_chip_sprite_readable_floor_and_two_lines(self):
        sprite = visuals._chip_sprite(
            "ScaleWithTech Daily", 760, 96, 1.0, VARIANT)
        self.assertGreaterEqual(sprite.info["font_size"], 27)
        self.assertLessEqual(len(sprite.info["lines"]), 2)

    def test_outro_tagline_complete(self):
        script = build_short(TOPIC)
        cta = script.scenes[-1]
        self.assertEqual(cta.body, "scalewithtech.pages.dev")
        self.assertIn("Subscribe", cta.heading)
        animator = visuals.make_animator(cta, SHORT, TOPIC, 8, 9, 6.0,
                                         VARIANT)
        frame = animator.frame(5.0, progress=1.0)
        self.assertEqual(frame.size, (SHORT.width, SHORT.height))

    def test_minus_sign_operator_tokenised(self):
        match = [m for m in visuals._TOKEN_RE.finditer("balance - 100")
                 if m.group(5)]
        self.assertEqual([m.group(5) for m in match], ["-"])


if __name__ == "__main__":
    unittest.main()
