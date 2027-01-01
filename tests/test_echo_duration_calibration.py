"""am_echo duration calibration regression (Short run 16, 2027-01-01).

CDN Short: 118 words at speed 0.82 rendered 78.53s (QA fail) while
the estimate said 52.9s. Root cause measured locally: each separate
Kokoro segment call adds ~0.47s padding (25 segments = 79.7s raw vs
61.0s whole-scene), and the 47-word audition pace does not transfer
to technical scripts. Fix: merge breath groups to >=7 words (Short)
and recalibrate speeds/estimates from real synthesis (merged CDN
script at speed 1.0 = 55.4s total; Short 1.06, Long 1.0).
"""

from __future__ import annotations

import unittest

from scalewithtech import prosody, script, topics, tts_kokoro


class TestEchoDurationCalibration(unittest.TestCase):
    def test_speeds_recalibrated_same_voice(self):
        self.assertEqual(tts_kokoro.VOICE, "am_echo")
        self.assertEqual(tts_kokoro.SPEEDS, {"short": 1.06, "long": 1.0})

    def test_tiny_segments_merged(self):
        plan = prosody.plan_narration(
            "MYTH. A CDN does make uncacheable dynamic pages fast by "
            "magic. Wrong. A CDN caches content near users, cutting "
            "latency. Third decides.", "short", "hook")
        self.assertLessEqual(len(plan), 2)
        for seg in plan:
            self.assertGreaterEqual(len(seg.text.split()), 7)

    def test_emphasis_keeps_own_segment(self):
        plan = prosody.plan_narration(
            "Cache the result **every time** and measure before you "
            "change anything at all today.", "short", "point")
        self.assertTrue(any(seg.emphasis for seg in plan))

    def test_cdn_short_estimate_in_band(self):
        short = script.build_short(
            topics.get_topic("system-design-cdn-edge-caching"))
        self.assertTrue(112 <= short.word_count <= 118)
        self.assertTrue(50 <= short.estimated_seconds() <= 57,
                        short.estimated_seconds())

    def test_long_estimate_in_tier(self):
        long = script.build_long(
            topics.get_topic("system-design-cdn-edge-caching"))
        self.assertTrue(480 <= long.estimated_seconds() <= 900,
                        long.estimated_seconds())


if __name__ == "__main__":
    unittest.main()
