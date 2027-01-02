"""Sample39 self-review FAIL regressions (2027-01-02).

"Why Can Deleted Files Sometimes Be Recovered?" rendered the
generic users-database "Saved" mock in every scene because the
word "index" matched database keywords — text slides, no file,
index pointer, blocks, delete, overwrite or recovery scan ever
shown. The lesson now has an authored deleted-files storyboard,
the database mock is banned unless it is a database topic/scene,
and visual-variety QA rejects one unrelated generic dashboard
mock filling (nearly) every visual scene.
"""

import inspect
import unittest

from PIL import Image

from scalewithtech import quality, script as script_mod
from scalewithtech import storyboard, visuals
from scalewithtech.config import FORMATS
from scalewithtech.models import Scene
from scalewithtech.topics import resolve_manual_topic


def _topic():
    topic, _angle = resolve_manual_topic(
        "curiosity-deleted-files-recoverable")
    return topic


def _frame(t, stage=0, size=(1080, 760), scale=1.0):
    img = Image.new("RGB", size, (10, 10, 16))
    visuals.draw_ui_mock(
        img, (16, 16, size[0] - 16, size[1] - 16),
        "deleted_files", t, 8.0, scale, None, stage=stage,
        scene_text="deleted files index pointer blocks recovery")
    return img


class TestDeletedFilesRouting(unittest.TestCase):
    def test_storyboard_and_mock_kind_registered(self):
        board = storyboard.storyboard_for(_topic())
        self.assertEqual(board["kind"], "deleted_files")
        self.assertEqual(
            [s["id"] for s in board["steps"]],
            ["file_blocks", "index_pointer", "delete_pointer",
             "blocks_remain", "recovery_scan", "overwrite_gone"])
        self.assertIn("deleted_files", visuals.UI_MOCK_KINDS)
        self.assertIn("deleted_files", visuals._MOCK_DRAWERS)
        params = inspect.signature(
            visuals._mock_deleted_files).parameters
        self.assertIn("scene_text", params)

    def test_every_scene_routes_to_deleted_files_not_database(self):
        topic = _topic()
        # Headings full of database-mock bait from sample39.
        for heading in (
                "1. Deletion removes index entry pointing to data",
                "2. Space is marked reusable",
                "Index entry removed",
                "Data lingers unindexed",
                "Overwrite destroys recovery"):
            scene = Scene(kind="point", heading=heading,
                          narration=heading)
            self.assertEqual(
                visuals.ui_mock_kind(scene, topic),
                "deleted_files", heading)
        scene = Scene(
            kind="hook",
            heading="Why can deleted files be recovered?",
            narration="Why can deleted files be recovered?")
        self.assertEqual(
            visuals.ui_mock_kind(scene), "deleted_files")

    def test_script_narrates_mechanism_and_passes_qa(self):
        topic = _topic()
        for fmt in ("short", "long"):
            script = script_mod.build_script(topic, fmt)
            kinds = [visuals.ui_mock_kind(s, topic)
                     for s in script.scenes]
            self.assertNotIn("database", kinds, fmt)
            self.assertTrue(
                script_mod.qa_script(script, topic)["passed"], fmt)
            content = quality.qa_script_content(
                script, fmt=fmt, topic=topic)
            self.assertTrue(content["passed"], fmt)
            variety = [c for c in content["checks"]
                       if c["name"] == "visual_variety"]
            self.assertTrue(variety and variety[0]["ok"], fmt)
        short = script_mod.build_script(topic, "short")
        narration = " ".join(
            s.narration for s in short.scenes).lower()
        for word in ("pointer", "blocks", "recovery scan",
                     "overwrite"):
            self.assertIn(word, narration)


class TestDatabaseMockBan(unittest.TestCase):
    def test_index_word_alone_never_summons_database(self):
        # File-system index / storage / identity wording in a
        # non-database lesson must not render users/Saved.
        for heading in ("Index entry pointing to data",
                        "Storage space is marked reusable",
                        "Identity record stays reserved"):
            scene = Scene(kind="point", heading=heading,
                          narration=heading)
            self.assertNotEqual(
                visuals.ui_mock_kind(scene), "database", heading)

    def test_real_database_topic_and_scene_still_database(self):
        topic, _ = resolve_manual_topic(
            "databases-indexes-btree-lookups")
        self.assertTrue(storyboard.is_database_topic(topic))
        scene = Scene(kind="point",
                      heading="Database index query rows",
                      narration="Database index query rows")
        self.assertEqual(visuals.ui_mock_kind(scene), "database")
        self.assertEqual(
            visuals.ui_mock_kind(scene, topic), "database")
        self.assertFalse(storyboard.is_database_topic(_topic()))


class TestVisualVarietyQA(unittest.TestCase):
    def test_sample39_database_everywhere_fails(self):
        topic = _topic()
        scenes = [Scene(kind="point", heading=f"{i}", narration="x")
                  for i in range(6)]
        reasons = storyboard.visual_variety_reasons(
            topic, scenes, ["database"] * 6)
        self.assertTrue(any("database mock dominates" in r
                            for r in reasons), reasons)
        self.assertTrue(any("visual variety" in r
                            for r in reasons), reasons)

    def test_unrelated_generic_dashboard_everywhere_fails(self):
        topic = _topic()
        scenes = [Scene(kind="point", heading=f"{i}", narration="x")
                  for i in range(6)]
        reasons = storyboard.visual_variety_reasons(
            topic, scenes, ["phone"] * 6)
        self.assertTrue(reasons)

    def test_authored_mechanism_and_relevant_mock_pass(self):
        topic = _topic()
        scenes = [Scene(kind="point", heading=f"{i}", narration="x")
                  for i in range(6)]
        self.assertEqual(
            storyboard.visual_variety_reasons(
                topic, scenes, ["deleted_files"] * 6), [])
        browser, _ = resolve_manual_topic(
            "curiosity-website-loads-from-server")
        self.assertEqual(
            storyboard.visual_variety_reasons(
                browser, scenes, ["browser"] * 6), [])
        # One honest database scene inside another lesson passes.
        self.assertEqual(
            storyboard.visual_variety_reasons(
                topic, scenes,
                ["diagram", "database", "diagram", "diagram",
                 "diagram", "diagram"]), [])


class TestDeletedFilesAnimation(unittest.TestCase):
    def test_beats_animate_and_settled_hold_moves(self):
        frames = [_frame(t).tobytes()
                  for t in (0.5, 1.8, 3.0, 4.2, 5.4, 7.4)]
        self.assertEqual(len(set(frames)), len(frames))
        for stage in (1, 2, 3):
            self.assertNotEqual(
                _frame(7.4, stage=stage).tobytes(),
                _frame(7.9, stage=stage).tobytes(), stage)

    def test_point_stages_hold_distinct_beats(self):
        settled = [_frame(7.4, stage=s).tobytes()
                   for s in (1, 2, 3)]
        self.assertEqual(len(set(settled)), len(settled))
        groups = visuals._deleted_visible_groups
        self.assertIn("index", groups(0.30))
        self.assertNotIn("scan", groups(0.38))
        self.assertIn("scan", groups(0.60))
        self.assertNotIn("new_file", groups(0.68))
        self.assertIn("gone", groups(0.95))

    def test_blocks_and_scan_render_not_text_slide(self):
        # Amber marks the FREE blocks before the scan; green marks
        # FOUND blocks during it. Sample each beat separately: at
        # the scan beat the only amber-ish pixels came from the
        # variant palette's violet slot, so a single-frame amber
        # assertion passed or failed with test order / palette.
        free_pixels = list(_frame(2.8).getdata())
        amber = sum(1 for r, g, b in free_pixels
                    if r > 170 and g > 120 and b < 90)
        scan_pixels = list(_frame(4.6).getdata())
        green = sum(1 for r, g, b in scan_pixels
                    if g > 140 and r < 120 and b < 140)
        self.assertGreater(green, 200)
        self.assertGreater(amber, 100)

    def test_wide_and_shallow_boxes_render(self):
        for size in ((1690, 460), (1690, 230), (730, 690),
                     (790, 330)):
            img = _frame(3.65, size=size)
            self.assertEqual(img.size, size)
            self.assertGreater(len(set(img.getdata())), 40)

    def test_cover_and_thumbnail_show_mechanism(self):
        topic = _topic()
        for fmt in ("short", "long"):
            thumb = visuals.render_thumbnail(
                topic, FORMATS[fmt],
                storyboard.DELETED_FILE_THUMBNAIL)
            self.assertEqual(thumb.info.get("cover_mechanism"),
                             "deleted_files", fmt)
            self.assertIn("mechanism:deleted_files",
                          thumb.info.get("cover_elements", ()))
            self.assertLessEqual(thumb.info.get("cover_words"), 5)


if __name__ == "__main__":
    unittest.main()
