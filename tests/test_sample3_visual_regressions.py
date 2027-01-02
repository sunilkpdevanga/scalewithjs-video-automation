"""Sample3 visual-defect regressions.

GitHub sample3 frames showed: category chip overlapping the hook
title, recap/hook chips cut mid-phrase ("useMemo caches a"), an empty
code editor at scene start, the long-form re-hook pill over body
text, and problem bullets ending mid-phrase at the card's right edge.
"""

import unittest

from scalewithtech import script as script_mod
from scalewithtech import visuals
from scalewithtech.config import LONG, SHORT, variant_for_seed
from scalewithtech.models import Scene, Topic

TOPIC = Topic(
    slug="trend-react-memoization-10eeb4", category="React",
    title="React Re-renders Are Cheap. Unnecessary Work Inside Them Is Not",
    hook="Memoizing everything can make React slower, not faster.",
    points=(
        "useMemo caches a computed value between renders and recomputes "
        "only when its dependencies change by Object.is comparison.",
        "React.memo skips re-rendering a component when props are "
        "shallowly equal, which only helps if props keep stable "
        "identities.",
        "The React Compiler automates much of this memoization for you.",
    ),
    code="const total = useMemo(() => sum(items), [items]);",
    language="javascript", misconception="Memoize everything.",
    fact="Re-renders are cheap.", sources=(), tags=())
VARIANT = variant_for_seed("short|trend-react-memoization-10eeb4|2027-01-01|s0|core")
HOOK = Scene(
    "hook", "STOP.", "n",
    body="React Re-renders Are Cheap. Unnecessary Work Inside Them Is Not",
    bullets=("1 · useMemo caches a", "2 · React.memo skips re-rendering",
             "3 · The React Compiler"))


def _animator(scene, spec, duration=8.0, index=0, total=9):
    return visuals.make_animator(scene, spec, TOPIC, index, total,
                                 duration, VARIANT)


class TestChipLabelsComplete(unittest.TestCase):
    def test_chip_label_never_cut_mid_phrase(self):
        labels = [script_mod._chip_label(p) for p in TOPIC.points]
        self.assertEqual(labels, ["useMemo caches a computed value between renders",
                                  "React.memo skips re-rendering a component",
                                  "The React Compiler automates much of this memoization"])

    def test_bullet_never_ends_on_dangling_word(self):
        cases = [
            ("Inline object or array props defeating React.memo on "
             "every render", 8),
            ("Memoizing trivial computations and paying comparison "
             "costs for nothing", 8),
            ("useMemo caches a computed value between renders", 6),
        ]
        for text, limit in cases:
            out = script_mod._bullet(text, limit)
            self.assertNotIn(out.split()[-1].lower(),
                             script_mod.DANGLING_ENDINGS, out)

    def test_generated_scripts_have_complete_chips(self):
        for builder in (script_mod.build_short, script_mod.build_long):
            built = builder(TOPIC)
            for scene in built.scenes:
                for bullet in scene.bullets:
                    if "/" in bullet or bullet in ("bad_code", "fix_code"):
                        continue
                    self.assertNotIn(
                        bullet.split()[-1].strip(".,;:").lower(),
                        script_mod.DANGLING_ENDINGS,
                        f"{builder.__name__} {scene.kind}: {bullet}")
            report = script_mod.qa_script(built, TOPIC)
            check = [c for c in report["checks"]
                     if c["name"] == "no_truncated_bullets"][0]
            self.assertTrue(check["ok"], check)

    def test_render_time_label_cleaning(self):
        # Defence in depth for already-generated scripts (sample3).
        self.assertEqual(visuals.complete_label("1 · useMemo caches a"),
                         "1 · useMemo caches")
        self.assertEqual(
            visuals.complete_label(
                "Inline object props defeating React.memo on"),
            "Inline object props defeating React.memo")


class TestHookChipGeometry(unittest.TestCase):
    def test_category_chip_never_overlaps_title_or_roadmap(self):
        for spec in (SHORT, LONG):
            animator = _animator(HOOK, spec)
            layout = animator.hook_layout
            chip = layout["category_chip"]
            if chip is not None:
                self.assertGreaterEqual(chip[1], layout["title_bottom"])
                self.assertLessEqual(chip[3], layout["roadmap_y"])
            if layout.get("equalizer_y") is not None:
                self.assertGreater(layout["equalizer_y"],
                                   layout["title_bottom"])


class TestCodePrefilled(unittest.TestCase):
    def test_first_code_line_visible_at_scene_start(self):
        scene = Scene("code", "✓ Fix: the mechanism", "n",
                      code="const a = 1;\nconst b = 2;\nconst c = 3;",
                      bullets=("fix_code",))
        for spec in (SHORT, LONG):
            animator = _animator(scene, spec)
            self.assertGreaterEqual(animator.code_visible_count(0.0), 1)
            self.assertLess(animator._code["lines"][0]["start"], 0)


class TestRehookGeometry(unittest.TestCase):
    def test_rehook_pill_clear_of_content(self):
        scene = Scene(
            "point", "2. React.memo skips re-rendering", "n",
            body="React.memo skips re-rendering a component when props "
                 "are shallowly equal, which only helps if props keep "
                 "stable identities.",
            bullets=("2 / 3",))
        animator = _animator(scene, LONG, duration=40.0, index=6, total=14)
        rect = animator.rehook_rect
        content = visuals.safe_zone(LONG)["content"]
        # Entirely above the content box: cannot cover heading/body.
        self.assertLessEqual(rect[3], content[1])
        self.assertGreaterEqual(rect[0], 0)
        self.assertLessEqual(rect[2], LONG.width)


class TestBulletRightEdge(unittest.TestCase):
    def test_problem_bullets_fit_with_right_padding(self):
        bullets = (
            "Inline object or array props defeating React.memo on",
            "Memoizing trivial computations and paying comparison "
            "costs for",
        )
        zone = visuals.safe_zone(LONG)
        box = (zone["content"][0], zone["content"][1] + 220,
               zone["content"][2], zone["content"][3])
        cards = visuals.layout_bullets(bullets, box, zone["scale"])
        self.assertEqual(len(cards), 2)
        for card in cards:
            # Cleaned label, no dangling ending.
            self.assertNotIn(card["text"].split()[-1].lower(),
                             visuals._DANGLING_ENDINGS, card["text"])
            fnt = visuals.font("regular", card["font_size"])
            for line in card["lines"]:
                right = card["x"] + card["text_x"] + visuals._text_w(line, fnt)
                self.assertLessEqual(right, card["x"] + card["w"] - 40)


if __name__ == "__main__":
    unittest.main()


class TestRoundedDegenerate(unittest.TestCase):
    def test_tiny_boxes_never_crash(self):
        from PIL import Image, ImageDraw
        img = Image.new("RGBA", (60, 60))
        draw = ImageDraw.Draw(img, "RGBA")
        for w in range(0, 30):
            for h in range(0, 30):
                visuals._rounded(draw, [5, 5, 5 + w, 5 + h], 12,
                                 fill=(255, 0, 0, 255))
