"""Content mix: 70% coding / 30% generic curiosity (Shorts),
mostly-coding long-form with a 12.5% curiosity bridge.

The ratio is deterministic per date+slot (topics.content_kind_for),
never random drift: pool draws, manual-rerun rotation and uniqueness
advances operate within the slot's kind.
"""

import unittest
from collections import Counter
from dataclasses import replace
from datetime import date, timedelta

from scalewithtech import demos, evergreen, metadata as meta, pipeline
from scalewithtech.script import build_script, qa_script
from scalewithtech.topics import (
    CODING_CATEGORIES, CURIOSITY_ANGLES, EPOCH, all_curiosity_topics,
    all_topics, coding_topics, content_kind_for, content_mix_counts,
    curiosity_catalogue_size, curiosity_pick, get_topic,
    validate_curiosity_catalogue,
)


class TestDeterministicRatio(unittest.TestCase):
    def test_shorts_exact_70_30_over_simulated_days(self):
        # 10 days = 30 slots = exactly 21 coding / 9 curiosity;
        # 100 days = 300 slots = exactly 210 / 90. Any aligned
        # 10-slot block is 7/3 by construction.
        for days, coding, curiosity in ((10, 21, 9), (30, 63, 27),
                                        (100, 210, 90), (730, 1533, 657)):
            counts = content_mix_counts("short", EPOCH, days)
            self.assertEqual(counts["coding"], coding, days)
            self.assertEqual(counts["curiosity"], curiosity, days)
            self.assertEqual(counts["coding_share"], 0.7, days)
            self.assertEqual(counts["curiosity_share"], 0.3, days)
        # A year is within one slot of exact (365d is not a whole
        # number of 10-slot blocks).
        year = content_mix_counts("short", EPOCH, 365)
        self.assertEqual((year["coding"], year["curiosity"]), (767, 328))
        self.assertAlmostEqual(year["curiosity_share"], 0.3, delta=0.001)

    def test_shorts_pattern_spread_not_clustered(self):
        # Nine of ten days: exactly one curiosity Short, slot
        # rotating; one all-coding day per block.
        per_day = []
        for i in range(10):
            day = EPOCH + timedelta(days=i)
            kinds = [content_kind_for("short", day, slot)
                     for slot in range(3)]
            per_day.append(kinds)
        # Catalogue30k governs from 2027-01-02: still at most one
        # curiosity Short per day, one all-coding day in ten.
        self.assertEqual([k.count("curiosity") for k in per_day],
                         [1, 1, 1, 1, 0, 1, 1, 1, 1, 1])
        curiosity_slots = [k.index("curiosity") for k in per_day
                           if "curiosity" in k]
        self.assertEqual(curiosity_slots, [2, 1, 2, 2, 0, 0, 0, 1, 1])

    def test_long_mostly_coding_occasional_curiosity(self):
        # 3 curiosity per 24 days = 12.5% (inside 10-15%).
        for days, coding, curiosity in ((24, 21, 3), (240, 210, 30),
                                        (720, 630, 90)):
            counts = content_mix_counts("long", EPOCH, days)
            self.assertEqual(counts["coding"], coding, days)
            self.assertEqual(counts["curiosity"], curiosity, days)
            self.assertTrue(0.10 <= counts["curiosity_share"] <= 0.15)
        year = content_mix_counts("long", EPOCH, 365)
        self.assertTrue(0.10 <= year["curiosity_share"] <= 0.15, year)

    def test_long_curiosity_never_on_demo_day(self):
        for i in range(720):
            day = EPOCH + timedelta(days=i)
            if demos.is_demo_day(day):
                self.assertEqual(content_kind_for("long", day), "coding",
                                 day)

    def test_long_ratio_exact_on_publish_cadence(self):
        # Mon/Wed/Fri/Sun publishing: exact 12.5% over the 168-day
        # lcm of the 24-day mix block and the week.
        for days in (168, 728):
            kinds = [content_kind_for("long", EPOCH + timedelta(days=i))
                     for i in range(days)
                     if (EPOCH + timedelta(days=i)).weekday()
                     in (0, 2, 4, 6)]
            share = kinds.count("curiosity") / len(kinds)
            self.assertEqual(share, 0.125, (days, len(kinds)))

    def test_slot_kind_is_pure_function_of_date_and_slot(self):
        day = date(2027, 3, 14)
        for slot in range(3):
            self.assertEqual(content_kind_for("short", day, slot),
                             content_kind_for("short", day, slot))


class TestSelectionHonoursMix(unittest.TestCase):
    """Pipeline heads follow the slot kind; pools are single-kind."""

    def test_shorts_heads_exact_ratio_100_days_backup(self):
        heads = []
        for i in range(100):
            day = EPOCH + timedelta(days=i)
            for slot in range(3):
                candidates = pipeline._candidates(
                    "short", day, slot, None, "backup")
                self.assertEqual(len(candidates), 200)
                self.assertTrue(all(
                    c.content_kind == candidates[0].content_kind
                    for c in candidates))
                self.assertEqual(candidates[0].content_kind,
                                 content_kind_for("short", day, slot))
                heads.append(candidates[0])
        self.assertEqual(Counter(h.content_kind for h in heads),
                         {"coding": 210, "curiosity": 90})
        # Coding heads are genuinely coding categories.
        for head in heads:
            if head.content_kind == "coding":
                self.assertIn(head.topic.category, CODING_CATEGORIES)
            else:
                self.assertIn(head.source_kind, ("curiosity", "catalogue30k"))
                self.assertTrue(head.topic.title.endswith("?"))

    def test_long_heads_ratio_and_demo_days(self):
        heads = []
        for i in range(240):
            day = EPOCH + timedelta(days=i)
            candidates = pipeline._candidates("long", day, 0, None,
                                              "backup")
            self.assertGreaterEqual(len(candidates), 200)
            if demos.is_demo_day(day):
                self.assertEqual(candidates[0].source_kind,
                                 "coding-demo")
            self.assertEqual(candidates[0].content_kind,
                             content_kind_for("long", day))
            heads.append(candidates[0])
        self.assertEqual(Counter(h.content_kind for h in heads),
                         {"coding": 210, "curiosity": 30})

    def test_curiosity_slot_never_fetches_trending(self):
        def exploding_fetcher():
            raise AssertionError("trending fetched on curiosity slot")

        day = EPOCH  # slot 2 is curiosity
        self.assertEqual(content_kind_for("short", day, 2), "curiosity")
        candidates = pipeline._candidates(
            "short", day, 2, None, "auto",
            trending_fetcher=exploding_fetcher)
        self.assertEqual(len(candidates), 200)
        self.assertTrue(all(c.content_kind == "curiosity"
                            for c in candidates))

    def test_manual_rotation_stays_within_kind(self):
        for slot, kind in ((0, "coding"), (2, "curiosity")):
            heads = set()
            for offset in range(6):
                candidates = pipeline._candidates(
                    "short", EPOCH, slot, None, "backup",
                    rotation_offset=offset)
                self.assertEqual(candidates[0].content_kind, kind)
                heads.add(candidates[0].topic.slug)
            self.assertEqual(len(heads), 6)  # reruns still differ

    def test_explicit_trending_source_forces_coding(self):
        candidates = pipeline._candidates(
            "short", EPOCH, 2, None, "trending",
            trending_fetcher=lambda: [])
        self.assertTrue(all(c.content_kind == "coding"
                            for c in candidates))

    def test_manual_topic_overrides_kind(self):
        candidates = pipeline._candidates(
            "short", EPOCH, 0, "curiosity-phone-camera-bump", "auto")
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].content_kind, "curiosity")
        self.assertIn(candidates[0].angle, CURIOSITY_ANGLES)


class TestCuriosityCatalogue(unittest.TestCase):
    def test_catalogue_large_and_valid(self):
        size = curiosity_catalogue_size()
        self.assertGreaterEqual(size["entries"], 144)
        self.assertGreaterEqual(size["domains"], 12)
        self.assertEqual(size["combinations"],
                         size["entries"] * len(CURIOSITY_ANGLES))
        self.assertEqual(validate_curiosity_catalogue(), [])
        topics = all_curiosity_topics()
        self.assertEqual(len({t.slug for t in topics}), len(topics))
        self.assertEqual(len({t.title for t in topics}), len(topics))
        for topic in topics:
            self.assertEqual(topic.content_kind, "curiosity")
            self.assertEqual(topic.code, "")  # never forced code
            self.assertEqual(len(topic.diagram), 3)
            self.assertTrue(topic.tradeoff and topic.bridge)

    def test_catalogue_covers_everyday_domains(self):
        domains = Counter(t.domain for t in all_curiosity_topics())
        for domain in ("Phone Cameras", "Battery & Charging",
                       "Wi-Fi & Mobile Data", "Apps & Accounts",
                       "Screens & Streaming", "Computers & Files",
                       "Smart Home & Wearables",
                       "Maps, Travel & Payments", "AI in Everyday Life",
                       "Privacy & Safety", "Audio, Calls & Messaging",
                       "Internet Basics"):
            self.assertGreaterEqual(domains[domain], 12, domain)

    def test_phone_camera_bump_example(self):
        topic = get_topic("curiosity-phone-camera-bump")
        self.assertEqual(topic.title,
                         "Why Does Your Phone Camera Stick Out?")
        self.assertIn("choose", topic.tradeoff.lower())
        self.assertIn("code", topic.bridge.lower())

    def test_curiosity_rotation_no_repeat_until_cycle(self):
        picks = [curiosity_pick("short", EPOCH + timedelta(days=i // 3),
                                slot=i % 3, attempt=0)
                 for i in range(3 * 170)]
        curiosity = [p for i, p in enumerate(picks)
                     if content_kind_for(
                         "short", EPOCH + timedelta(days=i // 3),
                         i % 3) == "curiosity"]
        first_cycle = curiosity[:144]
        self.assertEqual(len({p.topic.slug for p in first_cycle}), 144)
        self.assertTrue(all(p.angle == "core" for p in first_cycle))
        # Entry 145 returns with the next angle, not a repeat.
        self.assertEqual(curiosity[144].angle, CURIOSITY_ANGLES[1])

    def test_coding_catalogues_exclude_non_coding(self):
        self.assertTrue(all(t.category in CODING_CATEGORIES
                            for t in coding_topics()))
        self.assertLess(len(coding_topics()), len(all_topics()))
        self.assertTrue(all(c.category in CODING_CATEGORIES
                            for c in evergreen.coding_concepts()))
        self.assertEqual(evergreen.virtual_catalogue_size(),
                         320 * 10 * 3 * 6)


class TestCuriosityScripts(unittest.TestCase):
    def test_all_curiosity_shorts_and_longs_pass_qa(self):
        failures = []
        for topic in all_curiosity_topics():
            for fmt in ("short", "long"):
                script = build_script(topic, fmt)
                qa = qa_script(script, topic)
                if not qa["passed"]:
                    failures.append((topic.slug, fmt,
                                     [c["name"] for c in qa["checks"]
                                      if not c["ok"]]))
        self.assertEqual(failures, [])

    def test_curiosity_angles_pass_qa_sample(self):
        for topic in all_curiosity_topics()[::17]:
            for angle in CURIOSITY_ANGLES:
                variant = replace(
                    topic,
                    slug=topic.slug + (f"-{angle}"
                                       if angle != "core" else ""))
                for fmt in ("short", "long"):
                    script = build_script(variant, fmt, angle=angle)
                    qa = qa_script(script, variant)
                    self.assertTrue(qa["passed"],
                                    (topic.slug, angle, fmt, qa))

    def test_short_structure_diagram_tradeoff_bridge_no_code(self):
        topic = get_topic("curiosity-phone-camera-bump")
        script = build_script(topic, "short")
        kinds = [s.kind for s in script.scenes]
        self.assertEqual(kinds[0], "hook")
        self.assertEqual(kinds.count("point"), 3)
        self.assertIn("diagram", kinds)
        self.assertNotIn("code", kinds)
        self.assertTrue(62 <= script.word_count <= 98)
        narration = script.narration.lower()
        self.assertGreaterEqual(narration.count("choose "), 2)
        self.assertIn("code", narration)  # bridge to coding
        self.assertTrue(script.title.endswith("?"))

    def test_long_structure_bridge_and_no_code(self):
        topic = get_topic("curiosity-wifi-slow-far-router")
        script = build_script(topic, "long")
        kinds = [s.kind for s in script.scenes]
        self.assertNotIn("code", kinds)
        self.assertGreaterEqual(kinds.count("diagram"), 2)
        self.assertGreaterEqual(kinds.count("point"), 4)
        self.assertTrue(430 <= script.word_count <= 1000)
        self.assertIn("bridge to coding",
                      " ".join(s.chapter.lower()
                               for s in script.scenes))

    def test_metadata_curiosity_series_and_tags(self):
        topic = get_topic("curiosity-phone-camera-bump")
        script = build_script(topic, "long")
        data = meta.build_metadata(script, topic, EPOCH)
        self.assertEqual(data["content_kind"], "curiosity")
        self.assertEqual(data["series"], "Tech Curiosity, Explained")
        self.assertIn("tech explained", data["tags"])
        self.assertNotIn("javascript", data["tags"])
        self.assertIn("Bridge to coding:", data["description"])
        self.assertTrue(data["thumbnail_text"])
        self.assertNotIn("WHY WHY", data["thumbnail_text"])
        short = build_script(topic, "short")
        caption = meta.instagram_caption(short, topic)
        self.assertLessEqual(caption.count("#"), 5)


if __name__ == "__main__":
    unittest.main()
