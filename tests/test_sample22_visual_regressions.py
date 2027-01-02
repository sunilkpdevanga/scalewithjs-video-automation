"""Sample22 review regressions (visuals side only).

Title burned once on the first frame, animated UI-mock visual story
(signup phone -> Taken, database/identity cards, keyword-matched
generic mocks), captions not duplicating on-screen text, brief recap,
Comment 1/2/3 meanings labelled, scalewithtech.pages.dev on screen,
precious-viewers greeting chip, 42-55s Short pacing (reveals land
early, no filler holds). Safe zones / 4K geometry unchanged.
"""
import unittest

from PIL import Image

from scalewithtech import visuals
from scalewithtech.config import LONG, SHORT, FormatSpec, variant_for_seed
from scalewithtech.models import Scene, Topic

VARIANT = variant_for_seed("short|sample22|2027-01-01|s0|core")
PREVIEW = FormatSpec("short", 1080, 1920, 30, 0, 0, (0, 0))
SMALL_LONG = FormatSpec("long", 1280, 720, 24, 0, 0, (0, 0))

USERNAME = Topic(
    slug="curiosity-username-already-taken", category="Tech Curiosity",
    title="Why Is Every Username Already Taken?",
    hook="Even invented usernames collide with strangers.",
    points=(), code="", language="javascript", misconception="",
    fact="", sources=(), tags=("usernames", "online accounts"),
    origin="curiosity", content_kind="curiosity",
    diagram=("Millions registered first", "Names stay reserved",
             "New names collide"), domain="Apps & Accounts")
LABELS = ("1 · Millions registered", "2 · Names stay reserved",
          "3 · New names collide")


def animator(scene, spec=PREVIEW, topic=USERNAME, index=0, duration=6.0):
    return visuals.make_animator(scene, spec, topic, index, 8, duration,
                                 VARIANT)


class TestHookTitleOnce(unittest.TestCase):
    def test_title_once_body_duplicate_suppressed(self):
        scene = Scene("hook", "WHY?",
                      "Hello precious viewers. Why Is Every Username "
                      "Already Taken? Invented usernames still collide.",
                      body="Why Is Every Username Already Taken?",
                      bullets=LABELS)
        anim = animator(scene)
        layout = anim.hook_layout
        self.assertEqual(layout["title_count"], 1)
        self.assertEqual(layout["lesson_title"],
                         "Why Is Every Username Already Taken?")
        self.assertTrue(layout["heading_in_title"])
        self.assertFalse(layout["body_shown"])
        self.assertIn("precious viewers", layout["greeting"].lower())
        self.assertEqual(anim.ui_mock["kind"], "signup")
        frame = anim.frame(0.0, global_t=0.0, progress=0.0,
                           caption_text="Why Is Every Username Already")
        self.assertEqual(frame.size, (1080, 1920))

    def test_coding_hook_keeps_slam_and_false_belief(self):
        topic = Topic(slug="x", category="JavaScript",
                      title="useMemo Caching", hook="", points=(),
                      code="", language="javascript", misconception="",
                      fact="", sources=(), tags=())
        scene = Scene("hook", "MYTH.", "MYTH. Wrap everything. Wrong.",
                      body="False belief: wrap everything in useMemo")
        anim = animator(scene, topic=topic)
        self.assertFalse(anim.hook_layout["heading_in_title"])
        self.assertTrue(anim.hook_layout["body_shown"])
        self.assertEqual(anim.hook_layout["title_count"], 1)
        self.assertIsNotNone(anim.ui_mock)

    def test_text_duplicates(self):
        self.assertTrue(visuals.text_duplicates(
            "Why Is Every Username Already Taken?",
            "why is every username already taken"))
        self.assertTrue(visuals.text_duplicates(
            "Millions registered first → Names stay reserved",
            "Millions registered first Names stay reserved"))
        self.assertFalse(visuals.text_duplicates(
            "False belief: wrap everything", "useMemo Caching"))


class TestUiMocks(unittest.TestCase):
    def test_keyword_kinds(self):
        cases = [
            ("username already taken on signup", "signup"),
            ("database index query rows", "database"),
            ("browser search results", "browser"),
            ("streaming quality speed chart", "diagram"),
            ("chat message notification", "chat"),
            ("settings toggle permission", "settings"),
            ("phone camera screen", "phone"),
            ("something entirely neutral", "diagram"),
        ]
        for text, kind in cases:
            scene = Scene("point", "1. Idea", text, body=text)
            self.assertEqual(visuals.ui_mock_kind(scene, None), kind, text)

    def test_point_and_diagram_carry_mock(self):
        point = Scene("point", "1. Millions registered", "One. Popular.",
                      body="Popular services host enormous user bases.",
                      bullets=("1 / 3",), chapter="1. Millions registered")
        anim = animator(point, index=1)
        self.assertEqual(anim.ui_mock["kind"], "signup")
        self.assertEqual(anim.ui_mock["stage"], 1)
        zone = visuals.safe_zone(PREVIEW)
        box = anim.ui_mock["box"]
        self.assertGreaterEqual(box[0], zone["content"][0])
        self.assertLessEqual(box[2], zone["content"][2])
        self.assertLessEqual(box[3], zone["content"][3])

        diagram = Scene("diagram", "See it simply", "Choose a phrase.",
                        body="Millions registered first → Names stay "
                             "reserved → New names collide",
                        bullets=("Millions registered first",
                                 "Names stay reserved",
                                 "New names collide"))
        anim = animator(diagram, index=4)
        # Mechanism scene: database/identity cards, not the phone again.
        self.assertEqual(anim.ui_mock["kind"], "database")
        self.assertEqual(anim.frame(4.0).size, (1080, 1920))

    def test_every_mock_animates(self):
        for kind in visuals.UI_MOCK_KINDS:
            frames = []
            for t in (0.4, 3.2):
                img = Image.new("RGB", (860, 520), (8, 8, 12))
                visuals.draw_ui_mock(img, (20, 20, 840, 500), kind, t,
                                     6.0, 1.0, VARIANT,
                                     labels=("First label", "Second label",
                                             "Third label"), stage=3)
                frames.append(img)
            self.assertNotEqual(frames[0].tobytes(), frames[1].tobytes(),
                                kind)


class TestCaptionsNotCrowded(unittest.TestCase):
    def test_title_caption_suppressed_via_extra_visible(self):
        scene = Scene("hook", "WHY?", "Why Is Every Username Taken?",
                      body="", bullets=LABELS)
        self.assertTrue(visuals.caption_duplicates_card(
            "Why Is Every Username Already",
            scene, extra_visible=USERNAME.title))
        self.assertTrue(visuals.caption_duplicates_card(
            "Millions registered", scene))
        self.assertFalse(visuals.caption_duplicates_card(
            "Attackers guess predictable patterns easily", scene,
            extra_visible=USERNAME.title))

    def test_partial_overlap_suppressed_new_info_shows(self):
        scene = Scene("point", "1. Millions registered", "n",
                      body="Popular services host enormous user bases",
                      bullets=("1 / 3",))
        self.assertTrue(visuals.caption_duplicates_card(
            "Popular services host enormous", scene))
        self.assertFalse(visuals.caption_duplicates_card(
            "Number three breaks production tonight", scene))

    def test_caption_pill_hugs_phrase_inside_safe_zone(self):
        zone = visuals.safe_zone(SHORT)
        x, y, w, h = visuals.caption_bounds(
            SHORT, "Hello precious viewers", visuals.spec_scale(SHORT),
            VARIANT)
        self.assertLess(w, zone["caption_right"] - zone["caption_left"])
        self.assertGreaterEqual(x, zone["caption_left"])
        self.assertLessEqual(x + w, zone["caption_right"])
        self.assertLessEqual(y + h, zone["caption_bottom"])


class TestBriefRecap(unittest.TestCase):
    def test_compact_takeaway_plus_small_labels(self):
        scene = Scene(
            "recap", "Recap",
            "Developers enforce uniqueness with database constraints, "
            "because two identical identities would break trust "
            "instantly. Remember: millions registered.",
            bullets=LABELS)
        anim = animator(scene, index=6, duration=5.0)
        layout = anim.recap_layout
        self.assertTrue(layout["compact"])
        self.assertIn("uniqueness", layout["takeaway"])
        self.assertEqual(layout["labels"],
                         ["Millions registered", "Names stay reserved",
                          "New names collide"])
        scale = anim.scale
        for row in layout["rows"]:
            self.assertLessEqual(row[3] - row[1], 92 * scale + 1)
            self.assertLessEqual(row[3], anim.content[3])
        # Brief pacing: every recap element lands inside ~1.5s.
        self.assertLess(max(el["start"] for el in anim.elements), 1.6)
        self.assertEqual(anim.frame(3.0).size, (1080, 1920))


class TestCtaLabelsWebsiteGreeting(unittest.TestCase):
    def test_comment_meanings_labelled_pages_dev(self):
        scene = Scene("cta", "Subscribe to ScaleWithTech",
                      "Comment 1, 2 or 3. Subscribe on YouTube. "
                      "scalewithtech.pages.dev.",
                      body="scalewithtech.pages.dev", bullets=LABELS)
        anim = animator(scene, index=7, duration=6.0)
        layout = anim.cta_layout
        self.assertEqual(visuals.DISPLAY_WEBSITE,
                         "scalewithtech.pages.dev")
        self.assertEqual(layout["website"], "scalewithtech.pages.dev")
        self.assertEqual(layout["labels"],
                         ["Millions registered", "Names stay reserved",
                          "New names collide"])
        self.assertEqual(len(layout["rows"]), 3)
        self.assertLessEqual(layout["rows"][-1][3], layout["handle_y"])
        self.assertLessEqual(layout["handle_y"] + 84 * anim.scale,
                             anim.content[3] + 1)
        self.assertIn("precious viewers", layout["greeting"].lower())
        self.assertLess(layout["comment_start"], 2.5)
        self.assertEqual(anim.frame(5.0, progress=1.0).size, (1080, 1920))

    def test_greeting_defaults_and_mirror(self):
        plain = Scene("hook", "WHY?", "Why is it taken?")
        self.assertEqual(visuals.greeting_text(plain),
                         visuals.GREETING_HOOK)
        self.assertEqual(visuals.greeting_text(plain, outro=True),
                         visuals.GREETING_OUTRO)
        said = Scene("cta", "Subscribe",
                     "Thank you precious viewers, subscribe now.")
        self.assertIn("precious viewers",
                      visuals.greeting_text(said, outro=True).lower())


class TestPacingAndFormats(unittest.TestCase):
    def test_short_reveals_land_early_no_filler_stretch(self):
        scene = Scene("recap", "Recap", "Remember the mechanism.",
                      bullets=LABELS)
        anim = animator(scene, duration=7.0)
        # 42-55s Short: staggered items finish by ~2.3s even in a 7s
        # scene; the mock story / narration carries the rest.
        self.assertLessEqual(anim._spread(2, 3, base=0.55), 2.3)

    def test_long_scenes_render_with_mocks(self):
        scenes = [
            Scene("hook", "WHY?", "Why Is Every Username Already Taken?",
                  body="Why Is Every Username Already Taken?",
                  bullets=LABELS),
            Scene("point", "1. Millions registered", "One. Popular.",
                  body="Popular services host enormous user bases.",
                  bullets=("1 / 3",), chapter="1. Millions registered"),
            Scene("diagram", "See it simply", "Choose a phrase.",
                  bullets=("Millions registered first",
                           "Names stay reserved", "New names collide")),
            Scene("recap", "Recap", "Remember: names stay reserved "
                  "because uniqueness protects identity.", bullets=LABELS),
            Scene("cta", "Subscribe", "Comment 1, 2 or 3.",
                  bullets=LABELS),
        ]
        for i, scene in enumerate(scenes):
            anim = animator(scene, spec=SMALL_LONG, index=i, duration=9.0)
            self.assertEqual(anim.frame(4.0).size, (1280, 720), scene.kind)

    def test_4k_geometry_unchanged(self):
        self.assertEqual((SHORT.width, SHORT.height), (2160, 3840))
        self.assertEqual((LONG.width, LONG.height), (3840, 2160))
        self.assertEqual(visuals.spec_scale(SHORT), 2.0)
        zone = visuals.safe_zone(SHORT)
        self.assertEqual(zone["content"][2], int(SHORT.width * 0.80))


if __name__ == "__main__":
    unittest.main()
