"""Premium animation + strict layout guards (Worker B redesign).

Covers: auto-fit text never exceeding its box, caption pill inside the
safe zone clear of content/footer, animation state actually changing
over time (pixel diffs), push/wipe transitions, code line reveal
progressing, bullet layout with no truncation markers, counters,
animated background, and thumbnail fit.
"""

import unittest

from PIL import Image, ImageChops

from scalewithtech import visuals
from scalewithtech.config import LONG, SHORT, FormatSpec, variant_for_seed
from scalewithtech.models import Scene, Topic

TOPIC = Topic(
    slug="javascript-event-loop", category="JavaScript",
    title="The Event Loop: Why Promises Beat setTimeout",
    hook="Why does a promise beat a timer?",
    points=("JavaScript runs one piece of code at a time.",),
    code="console.log('start');\nPromise.resolve().then(run);\nconsole.log('end');",
    language="javascript", misconception="Timers run immediately.",
    fact="The HTML standard defines the event loop.", sources=(), tags=())

SMALL_SHORT = FormatSpec("short", 540, 960, 15, 0, 0, (0, 0))
SMALL_LONG = FormatSpec("long", 960, 540, 12, 0, 0, (0, 0))
VARIANT = variant_for_seed("short|javascript-event-loop|2027-01-01|s0|core")


def _diff(a: Image.Image, b: Image.Image) -> int:
    """Number of pixels that differ at all between two same-size frames."""
    diff = ImageChops.difference(a.convert("L"), b.convert("L"))
    return sum(1 for v in diff.getdata() if v > 6)


def _animator(scene, spec=SMALL_SHORT, duration=8.0, index=0, total=6):
    return visuals.make_animator(scene, spec, TOPIC, index, total, duration,
                                 VARIANT)


class TestTextFit(unittest.TestCase):
    def test_long_string_never_exceeds_box(self):
        text = ("An extraordinarily long heading about asynchronous "
                "JavaScript execution semantics and microtask scheduling "
                "that would previously overflow the bottom of the frame "
                "and clip against the caption pill and footer area")
        for box_w, box_h in [(928, 640), (540, 300), (1690, 220), (400, 500)]:
            fit = visuals.fit_text(text, box_w, box_h, 98, 36)
            self.assertLessEqual(fit["width"], box_w + 1)
            self.assertLessEqual(fit["height"], box_h)
            # Full text present, nothing truncated.
            self.assertEqual(" ".join(fit["lines"]).split(), text.split())

    def test_unbreakable_word_is_broken_not_clipped(self):
        word = "Supercalifragilisticexpialidocious" * 3
        fit = visuals.fit_text(word, 300, 400, 64, 30)
        self.assertLessEqual(fit["width"], 301)
        self.assertEqual("".join(fit["lines"]), word)

    def test_no_ellipsis_ever_added(self):
        fit = visuals.fit_text("word " * 80, 500, 300, 72, 30)
        self.assertNotIn("…", " ".join(fit["lines"]))
        self.assertNotIn("...", " ".join(fit["lines"]))


class TestCaptionSafeZone(unittest.TestCase):
    def test_pill_within_safe_zone_and_clear_of_footer(self):
        for spec in (SHORT, LONG, SMALL_SHORT, SMALL_LONG):
            zone = visuals.safe_zone(spec)
            scale = visuals.spec_scale(spec)
            for text in ("Hello premium world",
                         "When the stack empties microtasks run first always",
                         "A very long caption phrase that must shrink to fit"):
                x, y, w, h = visuals.caption_bounds(spec, text, scale, VARIANT)
                self.assertGreaterEqual(x, 0)
                self.assertLessEqual(x + w, spec.width)
                # Below the content box, above the footer.
                self.assertGreater(y, zone["content"][3])
                # Shorts: 0.765 (above IG bottom zone); long: 0.90.
                self.assertEqual(y + h, zone["caption_bottom"])
                self.assertLess(y + h, zone["footer_y"] - int(20 * scale))

    def test_caption_overlay_legacy_geometry(self):
        # Sample22: pill hugs the phrase (not a full-width wall),
        # centred inside the union-safe caption span.
        overlay, (x, y) = visuals.caption_overlay(SHORT, "Hello premium world", 1.0)
        zone = visuals.safe_zone(SHORT)
        self.assertGreaterEqual(x, zone["caption_left"])
        self.assertLessEqual(x + overlay.width, zone["caption_right"])
        self.assertLess(overlay.width,
                        zone["caption_right"] - zone["caption_left"])
        self.assertEqual(y + overlay.height, int(SHORT.height * 0.765))


class TestAnimationMoves(unittest.TestCase):
    SCENES = [
        Scene("hook", "The Event Loop: Why Promises Beat setTimeout", "n",
              bullets=("3 key ideas", "Real code", "The trap")),
        Scene("point", "Key idea 1", "n",
              body="JavaScript runs one piece of code at a time on a "
                   "single call stack.", bullets=("1 / 3",)),
        Scene("roadmap", "What we will cover", "n",
              bullets=("First idea here", "Second idea follows",
                       "Third idea lands", "Fourth idea closes")),
        Scene("diagram", "The mental model", "n",
              bullets=("Call stack", "Microtask queue", "Task queue",
                       "Render step")),
        Scene("code", "See it in code", "n", code=TOPIC.code),
        Scene("recap", "Best-practice checklist", "n",
              bullets=("Drain microtasks first", "Keep tasks small",
                       "Measure before optimising")),
        Scene("cta", "ScaleWithTech", "n", body="Tech, explained clearly."),
    ]

    def test_every_scene_kind_animates(self):
        for i, scene in enumerate(self.SCENES):
            for spec in (SMALL_SHORT, SMALL_LONG):
                animator = _animator(scene, spec, index=i)
                early = animator.frame(0.1, global_t=0.1)
                mid = animator.frame(4.0, global_t=4.0)
                late = animator.frame(7.9, global_t=7.9)
                self.assertGreater(_diff(early, mid), 2000,
                                   f"{scene.kind} {spec.name} early->mid")
                # Still alive late: background/pulse/flow keep moving.
                self.assertGreater(_diff(mid, late), 200,
                                   f"{scene.kind} {spec.name} mid->late")

    def test_background_moves_between_frames(self):
        scene = self.SCENES[1]
        animator = _animator(scene)
        a = animator.frame(6.0, global_t=6.0)
        b = animator.frame(6.5, global_t=6.5)
        self.assertGreater(_diff(a, b), 100)

    def test_bullets_reveal_one_by_one(self):
        animator = _animator(self.SCENES[2], duration=10.0)
        frames = [animator.frame(t, global_t=t) for t in (0.2, 3.0, 6.0, 9.5)]
        for earlier, later in zip(frames, frames[1:]):
            self.assertGreater(_diff(earlier, later), 1000)

    def test_code_reveal_progresses(self):
        animator = _animator(self.SCENES[4], duration=9.0)
        counts = [animator.code_visible_count(t) for t in (0.1, 2.0, 4.0, 8.9)]
        self.assertEqual(counts, sorted(counts))
        self.assertLess(counts[0], counts[-1])
        self.assertEqual(counts[-1], len(TOPIC.code.splitlines()))
        early = animator.frame(0.5, global_t=0.5)
        late = animator.frame(8.9, global_t=8.9)
        self.assertGreater(_diff(early, late), 1000)

    def test_counter_counts_up(self):
        stat = visuals.extract_stat("Drains 100% of the microtask queue")
        self.assertIsNotNone(stat)
        self.assertEqual(stat["value"], 100.0)
        values = [visuals.count_up_value(stat, p) for p in (0, 0.25, 0.6, 1.0)]
        self.assertEqual(values, sorted(values))
        self.assertEqual(values[0], 0.0)
        self.assertEqual(values[-1], 100.0)
        # Years and fractions are not stats.
        self.assertIsNone(visuals.extract_stat("Standardised in 2015"))
        self.assertIsNone(visuals.extract_stat("1 / 3"))


class TestTransitions(unittest.TestCase):
    def test_push_and_wipe_frames_differ(self):
        prev = _animator(Scene("hook", "First scene heading here", "n"),
                         index=0).frame(8.0, global_t=8.0)
        curr = _animator(Scene("point", "Key idea", "n",
                               body="Second scene body text arrives."),
                         index=1).frame(8.0, global_t=16.0)
        for direction in ("push-left", "push-right", "push-up", "wipe"):
            start = visuals.transition_frame(prev, curr, 0.0, direction, VARIANT)
            mid = visuals.transition_frame(prev, curr, 0.5, direction, VARIANT)
            end = visuals.transition_frame(prev, curr, 1.0, direction, VARIANT)
            self.assertEqual(_diff(start, prev), 0)
            self.assertEqual(_diff(end, curr), 0)
            self.assertGreater(_diff(mid, prev), 2000, direction)
            self.assertGreater(_diff(mid, curr), 2000, direction)
            quarter = visuals.transition_frame(prev, curr, 0.25, direction, VARIANT)
            self.assertGreater(_diff(quarter, mid), 1000, direction)


class TestBulletLayout(unittest.TestCase):
    def test_no_truncation_and_fits_box(self):
        bullets = (
            "A closure is a function bundled with references to variables "
            "from its lexical scope, captured by reference not by value",
            "Each call to the outer function creates a fresh set of "
            "captured variables that stay alive as long as needed",
            "Captured variables are captured by reference, so later "
            "changes are visible inside the closure when it runs",
            "Closures power private state, callbacks, currying, and "
            "factory functions across everyday JavaScript codebases",
        )
        for spec in (SHORT, LONG):
            zone = visuals.safe_zone(spec)
            box = (zone["content"][0], zone["content"][1] + 200,
                   zone["content"][2], zone["content"][3])
            cards = visuals.layout_bullets(bullets, box, zone["scale"],
                                           check=True)
            self.assertEqual(len(cards), len(bullets))
            for card, original in zip(cards, bullets):
                joined = " ".join(card["lines"])
                self.assertEqual(joined.split(), original.split())
                self.assertNotIn("…", joined)
                self.assertNotIn("...", joined)
                self.assertGreaterEqual(card["y"], box[1])
                self.assertLessEqual(card["y"] + card["h"], box[3] + 1)
                self.assertLessEqual(card["x"] + card["w"], box[2] + 1)


class TestThumbnailAndBase(unittest.TestCase):
    def test_thumbnail_sizes_and_fit(self):
        long_title = ("Understanding Asynchronous JavaScript Execution "
                      "Semantics In Extremely Deep Detail: The Complete Guide")
        self.assertEqual(
            visuals.render_thumbnail(TOPIC, SHORT, long_title, VARIANT).size,
            (2160, 3840))
        self.assertEqual(
            visuals.render_thumbnail(TOPIC, LONG, long_title, VARIANT).size,
            (3840, 2160))

    def test_scene_base_settled_and_sized(self):
        for spec in (SHORT, LONG):
            image = visuals.render_scene_base(
                Scene("point", "Key idea", "n",
                      body="A body that fits inside the safe zone."),
                spec, TOPIC, 0, 6, variant=VARIANT)
            self.assertEqual(image.size, (spec.width, spec.height))

    def test_easing_curves(self):
        self.assertEqual(visuals.ease_out_cubic(0), 0.0)
        self.assertEqual(visuals.ease_out_cubic(1), 1.0)
        self.assertGreater(visuals.ease_out_cubic(0.5), 0.5)  # fast start
        self.assertGreater(visuals.ease_out_back(0.8), 1.0)   # overshoot pop


if __name__ == "__main__":
    unittest.main()


class TestPreviewDefectFixes(unittest.TestCase):
    def test_cover_title_no_dangling_stopword(self):
        self.assertEqual(
            visuals.cover_title("Cursor Pagination Beats OFFSET at Scale"),
            "Cursor Pagination Beats OFFSET")
        self.assertEqual(visuals.cover_title("STOP SKIPPING ROWS"),
                         "STOP SKIPPING ROWS")
        self.assertNotIn(
            visuals.cover_title("One Two Three Four at Five Six")
            .split()[-1].lower(), {"at", "the", "and", "of"})

    def test_kinetic_word_gap_never_reads_joined(self):
        elements, fit = visuals.kinetic_elements(
            "Promise reactions and queueMicrotask callbacks are microtasks.",
            (0, 0, 800, 400), 72, 36, 1.0, VARIANT, 0.0, 1.0)
        by_line = {}
        for el in elements:
            by_line.setdefault(round(el["word_y"]), []).append(el)
        for line in by_line.values():
            line.sort(key=lambda e: e["word_x"])
            for a, b in zip(line, line[1:]):
                gap = b["word_x"] - (a["word_x"] + a["word_w"])
                self.assertGreaterEqual(gap, fit["size"] * 0.40)

    def test_dense_pitfall_becomes_sentence_cards(self):
        scene = Scene(
            kind="pitfall", heading="The trap",
            narration="trap",
            body=("Sorting by created_at alone makes ties ambiguous, so "
                  "rows can repeat or vanish. Letting clients build cursors "
                  "by hand invites tampering. Page numbers hide the cost of "
                  "counting ever-larger offsets."))
        animator = _animator(scene)
        # Sentence cards are bullet-card sprites, not one kinetic block.
        self.assertGreaterEqual(len(animator.elements), 3)
        frame = animator.frame(7.5)
        self.assertEqual(frame.size, (SMALL_SHORT.width, SMALL_SHORT.height))
