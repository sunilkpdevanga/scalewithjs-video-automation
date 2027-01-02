import unittest
from collections import Counter
from datetime import date, timedelta

from scalewithtech import catalogue30k as cat
from scalewithtech import pipeline
from scalewithtech.catalogue30k_data import CANONICAL_SHA256
from scalewithtech.topics import content_kind_for


class TestCatalogue30k(unittest.TestCase):
    def test_counts_exact(self):
        counts = cat.validate_counts()
        self.assertEqual(counts["total"], 30000)
        self.assertEqual(counts["tech"], 21000)
        self.assertEqual(counts["generic"], 9000)
        self.assertEqual(counts["tech_share"], 0.7)
        self.assertEqual(counts["start"], "2027-01-02")
        self.assertEqual(counts["end"], "2054-05-19")

    def test_exact_reconstruction_sha(self):
        self.assertEqual(cat.canonical_sha256(), CANONICAL_SHA256)

    def test_date_slot_selection_and_mix_blocks(self):
        first = cat.entry_for(date(2027, 1, 2), 0)
        self.assertEqual(first.topic,
                         "JavaScript: closures with real code (Level 1)")
        self.assertEqual(cat.entry_for(date(2027, 1, 2), 2).kind,
                         "curiosity")
        self.assertIsNone(cat.entry_for(date(2027, 1, 1), 0))
        for days in (10, 100, 1000):
            kinds = Counter(cat.entry_at(i).kind
                            for i in range(days * 3))
            self.assertEqual(kinds["coding"], days * 21 // 10)
            self.assertEqual(kinds["curiosity"], days * 9 // 10)
        self.assertEqual(content_kind_for("short", date(2027, 1, 2), 2),
                         "curiosity")

    def test_levels_deepen_and_angles_cycle(self):
        levels = [cat.entry_at(i).level for i in range(30000)
                  if cat.entry_at(i).base.startswith("Why Battery")]
        self.assertEqual(levels, list(range(1, 251)))
        angles = [cat.entry_at(i).angle for i in range(20)]
        self.assertEqual(angles[:10], angles[10:])

    def test_qa_gate_all_rows_sampled(self):
        for i in range(0, 30000, 13):
            self.assertEqual(cat.qa_gate(cat.entry_at(i)), [])

    def test_anchor_heads_scheduled_pool(self):
        for slot in range(3):
            candidates = pipeline._candidates(
                "short", date(2027, 1, 2), slot, None, "backup")
            self.assertEqual(len(candidates), 200)
            self.assertEqual(candidates[0].source_kind, "catalogue30k")
            self.assertTrue(all(
                c.content_kind == candidates[0].content_kind
                for c in candidates))

    def test_trending_boost_similar_and_better_only(self):
        entry = cat.entry_for(date(2027, 1, 2), 0)
        self.assertGreater(cat.trending_boost(
            "JavaScript closures capture variables", 90, entry), 1.0)
        self.assertEqual(cat.trending_boost(
            "JavaScript closures capture variables", 70, entry), 1.0)
        self.assertEqual(cat.trending_boost(
            "unrelated gardening tips weekly", 95, entry), 1.0)

    def test_ungrounded_anchor_rejected_not_filler(self):
        # CSS bases have no authored lesson in the coding catalogue.
        entry = next(cat.entry_at(i) for i in range(30000)
                     if cat.entry_at(i).category == "CSS")
        self.assertIsNone(cat.grounded_topic(entry))


if __name__ == "__main__":
    unittest.main()
