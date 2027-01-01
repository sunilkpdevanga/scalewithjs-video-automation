"""am_echo duration calibration regression (Short run 16, 2027-01-01).

CDN Short: 118 words at speed 0.82 rendered 78.53s (QA fail) while
the estimate said 52.9s. Root cause measured locally: each separate
Kokoro segment call adds ~0.47s padding (25 segments = 79.7s raw vs
61.0s whole-scene), and the 47-word audition pace does not transfer
to technical scripts. Fix: merge breath groups to >=7 words (Short)
and recalibrate speeds/estimates from real synthesis (merged CDN
script at speed 1.0 = 55.4s total; Short 1.06, Long 1.0).
Run 17 then rendered 116 words at 1.06 in 48.67s (below the
50s floor): Short slowed to 0.98, predicting 48.67*1.06/0.98
= ~52.6s for that script (pauses fixed, so ~52.5s).
"""

from __future__ import annotations

import unittest

from scalewithtech import prosody, script, topics, tts_kokoro


class TestEchoDurationCalibration(unittest.TestCase):
    def test_speeds_recalibrated_same_voice(self):
        self.assertEqual(tts_kokoro.VOICE, "am_echo")
        self.assertEqual(tts_kokoro.SPEEDS, {"short": 0.98, "long": 1.0})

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

    def test_run17_script_predicted_52_to_55(self):
        # Measured run 17: 116 words at speed 1.06 = 48.67s.
        # Speech time scales inversely with Kokoro speed.
        predicted = 48.67 * 1.06 / tts_kokoro.SPEEDS["short"]
        self.assertTrue(52 <= predicted <= 55, predicted)
        # Whole 112-118 word band stays above the 50s floor.
        for words in (112, 118):
            scaled = predicted * words / 116
            self.assertTrue(50 <= scaled <= 57, (words, scaled))

    def test_catalogue_short_estimates_in_band(self):
        for topic in topics.all_topics():
            short = script.build_short(topic)
            self.assertTrue(50 <= short.estimated_seconds() <= 57,
                            (topic.slug, short.estimated_seconds()))

    def test_long_estimate_in_tier(self):
        long = script.build_long(
            topics.get_topic("system-design-cdn-edge-caching"))
        self.assertTrue(480 <= long.estimated_seconds() <= 900,
                        long.estimated_seconds())


if __name__ == "__main__":
    unittest.main()
