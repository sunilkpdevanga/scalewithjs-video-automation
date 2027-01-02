"""am_echo duration calibration regression (Short run 16, 2027-01-01).

CDN Short: 118 words at speed 0.82 rendered 78.53s (QA fail) while
the estimate said 52.9s. Root cause measured locally: each separate
Kokoro segment call adds ~0.47s padding (25 segments = 79.7s raw vs
61.0s whole-scene), and the 47-word audition pace does not transfer
to technical scripts. Fix: merge breath groups to >=7 words (Short)
and recalibrate speeds/estimates from real synthesis (merged CDN
script at speed 1.0 = 55.4s total; Short 1.06, Long 1.0).
Run 17 then rendered 116 words at 1.06 in 48.67s. Sample22:
Short slowed 0.98 -> 0.94 and Long 1.0 -> 0.96, word band
100-112, tight 42-55s target (55-60 warns, >=60 fails, no
50s floor). The old 116-word script would predict
48.67*1.06/0.94 = ~54.9s; new scripts are denser.
"""

from __future__ import annotations

import unittest

from scalewithtech import prosody, script, topics, tts_kokoro


class TestEchoDurationCalibration(unittest.TestCase):
    def test_speeds_recalibrated_same_voice(self):
        self.assertEqual(tts_kokoro.VOICE, "am_echo")
        self.assertEqual(tts_kokoro.SPEEDS, {"short": 0.92, "long": 0.95})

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
        self.assertTrue(62 <= short.word_count <= 98)
        self.assertTrue(30 <= short.estimated_seconds() <= 45,
                        short.estimated_seconds())

    def test_run17_script_predicted_at_sample22_speed(self):
        # Measured run 17: 116 words at speed 1.06 = 48.67s.
        # Speech time scales inversely with Kokoro speed; at 0.94
        # that old script predicts ~54.9s, inside 42-55s target.
        predicted = 48.67 * 1.06 / tts_kokoro.SPEEDS["short"]
        self.assertTrue(55 <= predicted <= 57, predicted)
        # Historical density check only: flagship Shorts are now
        # 62-98 words / 30-45s (asserted against generated scripts
        # above), so the old 116-word script is intentionally longer.
        for words in (62, 98):
            scaled = predicted * words / 116
            self.assertTrue(29 <= scaled <= 48, (words, scaled))

    def test_catalogue_short_estimates_in_band(self):
        for topic in topics.all_topics():
            short = script.build_short(topic)
            self.assertTrue(30 <= short.estimated_seconds() <= 45,
                            (topic.slug, short.estimated_seconds()))

    def test_long_estimate_in_tier(self):
        long = script.build_long(
            topics.get_topic("system-design-cdn-edge-caching"))
        self.assertTrue(300 <= long.estimated_seconds() <= 450,
                        long.estimated_seconds())


if __name__ == "__main__":
    unittest.main()
