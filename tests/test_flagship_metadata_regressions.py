"""Flagship metadata/publishing package regressions.

Covers: gated flagship_package in build_metadata (playlist plan
mirroring youtube.playlist_titles_for, exact AI disclosure,
synthetic-media / not-made-for-kids flags, selectable English
captions), Long end-screen + approval-gated promo Short plans,
Short Instagram cover spec, Instagram caption + SEO validation
helpers, the aggregate flagship gate, and youtube.build_insert_body
rejecting wrong supplied flags while preserving legacy defaults.
"""

import copy
import json
import unittest
from datetime import date

from scalewithtech import metadata as meta
from scalewithtech import youtube
from scalewithtech.script import build_long, build_short
from scalewithtech.topics import all_topics

DAY = date(2027, 1, 2)
CHAPTERS = [(0.0, "Introduction"), (60.0, "The problem"),
            (180.0, "The mechanism"), (360.0, "Code before and after"),
            (540.0, "Mistake and fix"), (720.0, "Exercise and recap")]


def failed_names(report):
    return {c["name"] for c in report["checks"] if not c["ok"]}


class FlagshipMetadataBase(unittest.TestCase):
    def setUp(self):
        self.topic = all_topics()[0]
        self.short = meta.build_metadata(
            build_short(self.topic), self.topic, DAY,
            mechanism_kind="typed_code")
        self.long = meta.build_metadata(
            build_long(self.topic), self.topic, DAY, chapters=CHAPTERS)


class TestShortPackage(FlagshipMetadataBase):
    def test_package_fields_and_gate_ready(self):
        package = self.short["flagship_package"]
        self.assertTrue(package["flagship_default"])
        self.assertTrue(package["metadata_ready"], package)
        self.assertEqual(package["gate_status"], "ready")
        self.assertEqual(package["blocking_reasons"], [])
        self.assertEqual(package["playlist_titles"],
                         ["Shorts | ScaleWithTech"])
        self.assertEqual(self.short["playlist_titles"],
                         package["playlist_titles"])
        self.assertEqual(package["playlist_plan"]["primary"],
                         "Shorts | ScaleWithTech")
        self.assertEqual(package["ai_disclosure"], meta.AI_DISCLOSURE)
        self.assertIn(meta.AI_DISCLOSURE, self.short["description"])
        self.assertIs(package["contains_synthetic_media"], True)
        self.assertIs(package["self_declared_made_for_kids"], False)
        self.assertEqual(package["audience"], "not_made_for_kids")
        self.assertIs(self.short["contains_synthetic_media"], True)
        self.assertIs(self.short["self_declared_made_for_kids"], False)
        self.assertEqual(package["captions"]["language"], "en")
        self.assertIs(package["captions"]["selectable"], True)
        self.assertIsNone(package["end_screen"])
        self.assertIsNone(package["promo_short"])
        json.dumps(self.short)  # upload-metadata.json must serialise

    def test_instagram_cover_spec(self):
        cover = self.short["flagship_package"]["instagram_cover"]
        self.assertEqual(cover, self.short["instagram_cover"])
        self.assertEqual(cover["path"], "reel-cover.jpg")
        self.assertEqual((cover["width"], cover["height"]), (2160, 3840))
        self.assertEqual(cover["dimensions"], "2160x3840")
        self.assertEqual(cover["thumbnail_text"],
                         self.short["thumbnail_text"])
        self.assertLessEqual(len(cover["thumbnail_text"].split()), 5)
        self.assertEqual(cover["mechanism_kind"], "typed_code")
        safe = cover["safe_crop"]
        self.assertEqual(safe["grid_1x1_crop_px"], [0, 840, 2160, 3000])
        self.assertEqual(safe["feed_4x5_crop_px"], [0, 570, 2160, 3270])
        kx0, ky0, kx1, ky1 = safe["key_box_px"]
        self.assertGreaterEqual(ky0, safe["grid_1x1_crop_px"][1])
        self.assertLessEqual(ky1, safe["grid_1x1_crop_px"][3])
        self.assertLessEqual(kx1, int(2160 * 0.80))

    def test_aggregate_gate_passes(self):
        report = meta.validate_flagship_metadata(self.short)
        self.assertTrue(report["passed"], report["blocking_reasons"])


class TestLongPackage(FlagshipMetadataBase):
    def test_end_screen_plan(self):
        package = self.long["flagship_package"]
        self.assertTrue(package["metadata_ready"], package)
        self.assertIsNone(package["instagram_cover"])
        end_screen = package["end_screen"]
        self.assertEqual(end_screen, self.long["end_screen"])
        kinds = [e["kind"] for e in end_screen["elements"]]
        self.assertEqual(kinds, ["next_lesson", "subscribe",
                                 "playlist_series",
                                 "website_instagram"])
        by_kind = {e["kind"]: e for e in end_screen["elements"]}
        self.assertEqual(by_kind["subscribe"]["target"], "@ScaleWithTech")
        self.assertEqual(by_kind["playlist_series"]["target"],
                         "JavaScript | ScaleWithTech")
        self.assertEqual(
            by_kind["website_instagram"]["target"]["website"],
            "https://scalewithtech.pages.dev")
        self.assertEqual(
            by_kind["website_instagram"]["target"]["instagram"],
            "@scalewithtech.daily")
        # No invented next-video id.
        self.assertTrue(
            by_kind["next_lesson"]["target"]["resolve_at_publish"])

    def test_promo_short_awaiting_approval(self):
        promo = self.long["flagship_package"]["promo_short"]
        self.assertEqual(promo["status"], "awaiting_approval")
        self.assertIs(promo["eligible"], False)
        self.assertIs(promo["approved"], False)
        self.assertEqual(promo["source_topic_slug"], self.topic.slug)
        self.assertEqual(promo["source_title"], self.long["title"])
        self.assertTrue(promo["title"].endswith("#Shorts"))
        self.assertTrue(promo["hook"])
        self.assertEqual(promo["thumbnail_text"],
                         self.long["thumbnail_text"])
        self.assertIn("Comment 1, 2 or 3", promo["comment_question"])
        self.assertIn("(1)", promo["comment_question"])
        self.assertEqual(promo["instagram_cover"]["path"],
                         "reel-cover.jpg")
        plan = promo["instagram_caption_plan"]
        self.assertEqual(plan["caption_path"], "instagram-caption.txt")
        self.assertIsNone(plan["marker"])
        self.assertEqual(plan["marker_status"], "mint_on_approval")
        self.assertTrue(plan["draft_validation"]["passed"],
                        plan["draft_validation"]["blocking_reasons"])
        gate = self.long["flagship_package"]["publish_gate"]
        self.assertTrue(gate["metadata_ready"])
        self.assertFalse(gate["promo_short_eligible"])
        report = meta.validate_flagship_metadata(self.long)
        self.assertTrue(report["passed"], report["blocking_reasons"])

    def test_promo_approval_unlocks_copy_only(self):
        approved = meta.with_promo_short_approval(
            json.loads(json.dumps(self.long)))
        self.assertEqual(approved["promo_short"]["status"], "eligible")
        self.assertIs(approved["promo_short"]["eligible"], True)
        self.assertEqual(
            approved["flagship_package"]["promo_short"]["status"],
            "eligible")
        self.assertTrue(
            approved["flagship_package"]["publish_gate"]
            ["promo_short_eligible"])
        self.assertTrue(
            meta.validate_flagship_metadata(approved)["passed"])
        # Original untouched.
        self.assertEqual(self.long["promo_short"]["status"],
                         "awaiting_approval")
        with self.assertRaises(ValueError):
            meta.with_promo_short_approval(self.short)

    def test_approved_flag_at_build_time(self):
        data = meta.build_metadata(build_long(self.topic), self.topic,
                                   DAY, chapters=CHAPTERS, approved=True)
        self.assertEqual(data["promo_short"]["status"], "eligible")
        self.assertIs(data["promo_short"]["eligible"], True)

    def test_long_without_chapters_is_blocked(self):
        data = meta.build_metadata(build_long(self.topic), self.topic, DAY)
        package = data["flagship_package"]
        self.assertFalse(package["metadata_ready"])
        self.assertEqual(package["gate_status"], "blocked")
        self.assertTrue(any("seo_description_chapters" in reason
                            for reason in package["blocking_reasons"]))
        self.assertFalse(meta.validate_flagship_metadata(data)["passed"])

    def test_chapter_count_bounds(self):
        for chapters in (CHAPTERS[:4],
                         CHAPTERS + [(780.0, "Extra one"),
                                     (840.0, "Extra two"),
                                     (900.0, "Extra three")]):
            data = meta.build_metadata(build_long(self.topic), self.topic,
                                       DAY, chapters=chapters)
            self.assertIn("seo_description_chapters",
                          failed_names(meta.validate_seo_metadata(data)),
                          chapters)

    def test_build_flagship_package_convenience(self):
        package = meta.build_flagship_metadata_package(
            build_long(self.topic), self.topic, DAY, chapters=CHAPTERS)
        self.assertEqual(package["format"], "long")
        self.assertTrue(package["metadata_ready"])


class TestPlaylistMirror(unittest.TestCase):
    def test_single_source_of_truth(self):
        self.assertIs(youtube.playlist_titles_for,
                      meta.playlist_titles_for)
        self.assertIs(youtube.PLAYLIST_BY_CATEGORY,
                      meta.PLAYLIST_BY_CATEGORY)

    def test_all_categories_formats_and_demo(self):
        for category in list(meta.PLAYLIST_BY_CATEGORY) + ["Rust", None]:
            for fmt in ("short", "long"):
                for demo in (False, True):
                    self.assertEqual(
                        meta.playlist_titles_for(fmt, category, demo),
                        youtube.playlist_titles_for(fmt, category, demo))


class TestInstagramCaptionValidation(FlagshipMetadataBase):
    def test_built_caption_passes(self):
        report = meta.validate_instagram_caption(
            self.short["instagram_caption"],
            marker=self.short["marker"])
        self.assertTrue(report["passed"], report["blocking_reasons"])

    def test_failures(self):
        caption = self.short["instagram_caption"]
        marker = self.short["marker"]
        cases = {
            "instagram_caption_duplicate_marker":
                caption.replace(marker, "swt-short-other-20270102-s0-core"),
            "instagram_caption_hashtags":
                caption + "\n#One #Two #Three #Four #Five #Six",
            "instagram_caption_comment_options":
                caption.replace("(1)", "one").replace("(2)", "two")
                       .replace("(3)", "three"),
            "instagram_caption_youtube_subscribe":
                caption.replace("@ScaleWithTech", "@SomeoneElse"),
            "instagram_caption_instagram_handle":
                caption.replace("@scalewithtech.daily", "@elsewhere"),
            "instagram_caption_website":
                caption.replace("scalewithtech.pages.dev", "example.com"),
            "instagram_caption_length": caption + "x" * 2200,
            "instagram_caption_hook_first_line":
                "#Coding\n" + caption,
        }
        for expected, mutated in cases.items():
            report = meta.validate_instagram_caption(mutated,
                                                     marker=marker)
            self.assertFalse(report["passed"], expected)
            self.assertIn(expected, failed_names(report), expected)

    def test_expected_hook_and_draft_marker(self):
        caption = self.short["instagram_caption"]
        report = meta.validate_instagram_caption(
            caption, marker=self.short["marker"],
            expected_hook="A completely different hook line here")
        self.assertIn("instagram_caption_hook_first_line",
                      failed_names(report))
        draft = caption.replace(f"\n\n— {self.short['marker']}", "")
        self.assertFalse(meta.validate_instagram_caption(draft)["passed"])
        self.assertTrue(meta.validate_instagram_caption(
            draft, require_marker=False)["passed"])


class TestSeoValidation(FlagshipMetadataBase):
    def test_built_metadata_passes_both_formats(self):
        for data in (self.short, self.long):
            report = meta.validate_seo_metadata(data)
            self.assertTrue(report["passed"], report["blocking_reasons"])

    def test_failures(self):
        def mutated(**changes):
            data = copy.deepcopy(self.short)
            data.update(changes)
            return data

        desc = self.short["description"]
        cases = {
            "seo_title_length": mutated(title="T" * 101),
            "seo_title_shorts": mutated(
                title=self.short["title"].replace(" #Shorts", "")),
            "seo_description_ai_disclosure": mutated(
                description=desc.replace(meta.AI_DISCLOSURE, "AI helped.")),
            "seo_description_website": mutated(
                description=desc.replace("scalewithtech.pages.dev",
                                         "example.com")),
            "seo_description_instagram": mutated(
                description=desc.replace("@scalewithtech.daily",
                                         "@elsewhere")),
            "seo_description_subscribe": mutated(
                description=desc.replace("@ScaleWithTech", "@Elsewhere")),
            "seo_description_series_playlist": mutated(
                description=desc.replace("Shorts | ScaleWithTech",
                                         "some playlist")),
            "seo_description_bullets": mutated(
                description=desc.replace("You will learn:", "Learn:")),
            "seo_description_hook": mutated(
                description="Hi.\n" + desc),
            "seo_description_hashtags": mutated(
                description=desc + "\n#A #B #C #D #E #F"),
            "seo_tags_marker": mutated(tags=[
                t for t in self.short["tags"]
                if t != self.short["marker"]]),
            "seo_tags_topic": mutated(tags=[
                t for t in self.short["tags"]
                if t != self.short["topic_tag"]]),
            "seo_tags_limits": mutated(
                tags=self.short["tags"] + ["x" * 100] * 3),
            "seo_thumbnail_text": mutated(
                thumbnail_text="ONE TWO THREE FOUR FIVE SIX"),
        }
        for expected, data in cases.items():
            report = meta.validate_seo_metadata(data)
            self.assertFalse(report["passed"], expected)
            self.assertIn(expected, failed_names(report), expected)

    def test_thumbnail_must_differ_from_title(self):
        data = copy.deepcopy(self.short)
        data["thumbnail_text"] = "Closures"
        data["title"] = "Closures #Shorts"
        self.assertIn("seo_thumbnail_text",
                      failed_names(meta.validate_seo_metadata(data)))

    def test_chapters_param_cross_checked(self):
        report = meta.validate_seo_metadata(
            self.long, chapters=[(0.0, "Introduction"),
                                 (60.0, "Not in description"),
                                 (120.0, "Mechanism"), (180.0, "Code"),
                                 (240.0, "Fix")])
        self.assertIn("seo_description_chapters", failed_names(report))


class TestFlagshipGateTampering(FlagshipMetadataBase):
    def test_legacy_metadata_fails_flagship_gate(self):
        legacy = {"format": "short", "title": "Old #Shorts",
                  "description": "Old description.", "tags": []}
        report = meta.validate_flagship_metadata(legacy)
        self.assertFalse(report["passed"])
        self.assertIn("flagship_package_present", failed_names(report))

    def test_tampered_fields_fail(self):
        cases = {}
        data = copy.deepcopy(self.short)
        data["flagship_package"]["contains_synthetic_media"] = False
        cases["flagship_contains_synthetic_media"] = data
        data = copy.deepcopy(self.short)
        data["self_declared_made_for_kids"] = True
        cases["flagship_self_declared_made_for_kids"] = data
        data = copy.deepcopy(self.short)
        data["audience"] = "made_for_kids"
        cases["flagship_audience"] = data
        data = copy.deepcopy(self.short)
        data["flagship_package"]["playlist_titles"] = ["Wrong | List"]
        cases["flagship_playlist_plan"] = data
        data = copy.deepcopy(self.short)
        data["flagship_package"]["instagram_cover"]["width"] = 1080
        cases["flagship_instagram_cover"] = data
        data = copy.deepcopy(self.long)
        data["flagship_package"]["end_screen"]["elements"] = [
            e for e in data["flagship_package"]["end_screen"]["elements"]
            if e["kind"] != "next_lesson"]
        data["end_screen"] = data["flagship_package"]["end_screen"]
        cases["flagship_end_screen"] = data
        data = copy.deepcopy(self.long)
        # Eligible without approval must never pass.
        data["flagship_package"]["promo_short"]["eligible"] = True
        data["flagship_package"]["promo_short"]["status"] = "eligible"
        data["promo_short"] = data["flagship_package"]["promo_short"]
        cases["flagship_promo_short"] = data
        for expected, mutated in cases.items():
            report = meta.validate_flagship_metadata(mutated)
            self.assertFalse(report["passed"], expected)
            self.assertIn(expected, failed_names(report), expected)


class TestYouTubeInsertBodyFlags(FlagshipMetadataBase):
    def test_legacy_defaults_preserved(self):
        body = youtube.build_insert_body(
            {"title": "T" * 150, "description": "D", "tags": ["a"],
             "category_id": "28"}, "private")
        self.assertEqual(len(body["snippet"]["title"]), 100)
        self.assertIs(body["status"]["selfDeclaredMadeForKids"], False)
        self.assertIs(body["status"]["containsSyntheticMedia"], True)

    def test_flagship_metadata_accepted(self):
        for data in (self.short, self.long):
            body = youtube.build_insert_body(data, "public")
            self.assertIs(body["status"]["containsSyntheticMedia"], True)
            self.assertIs(body["status"]["selfDeclaredMadeForKids"],
                          False)

    def test_wrong_supplied_flags_rejected(self):
        base = {"title": "Title", "description": "Description",
                "tags": []}
        bad_variants = [
            {"contains_synthetic_media": False},
            {"containsSyntheticMedia": False},
            {"self_declared_made_for_kids": True},
            {"selfDeclaredMadeForKids": True},
            {"contains_synthetic_media": "yes"},
            {"self_declared_made_for_kids": 0},
            {"audience": "made_for_kids"},
            {"flagship_package": {"contains_synthetic_media": False}},
            {"contains_synthetic_media": True,
             "flagship_package": {"contains_synthetic_media": False}},
            {"ai_disclosure": "Produced with AI."},
            {"ai_disclosure": meta.AI_DISCLOSURE},  # not in description
        ]
        for variant in bad_variants:
            with self.assertRaises(youtube.YouTubeError, msg=str(variant)):
                youtube.build_insert_body({**base, **variant}, "private")

    def test_playlist_plan_mismatch_rejected(self):
        data = copy.deepcopy(self.long)
        data["flagship_package"]["playlist_titles"] = ["Wrong | List"]
        with self.assertRaises(youtube.YouTubeError):
            youtube.build_insert_body(data, "public")

    def test_validate_insert_metadata_returns_flags(self):
        flags = youtube.validate_insert_metadata(self.long)
        self.assertEqual(flags, {
            "contains_synthetic_media": True,
            "self_declared_made_for_kids": False,
            "audience": "not_made_for_kids"})


if __name__ == "__main__":
    unittest.main()
