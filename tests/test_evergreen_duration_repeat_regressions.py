"""Evergreen Short audit regressions: duration + repeated hook beat.

The 200-attempt evergreen sample (Short + Long = 400 scripts)
had 16 Short failures: 12 estimated-duration over the flagship
30-45s band and 4 repeated near-duplicate sentences where the
hook false-belief restated beat 3 ("Cloning values ... is safe"
-> "Avoid cloning values ..."). Root causes: duration fitting
used scene-level similarity (diluted by intro/lead words) so it
swapped consequence beats back to the shorter hook restatement,
and several authored beats/hooks had no complete shorter
candidate form. These tests pin the audit sample and the
specific slugs.
"""

import unittest
from datetime import date

from scalewithtech.evergreen import evergreen_pick
from scalewithtech.quality import qa_script_content
from scalewithtech.script import build_script, qa_script


def _failures(script, topic):
    reasons = []
    for report in (qa_script(script, topic),
                   qa_script_content(script, topic=topic)):
        for check in report.get("checks", []):
            if not check.get("ok", True):
                reasons.append(
                    f"{check['name']}: {check.get('detail')}")
    return reasons


class TestEvergreenShortAudit(unittest.TestCase):
    def test_200_attempt_evergreen_shorts_pass_qa(self):
        failures = []
        for attempt in range(200):
            pick = evergreen_pick("short", date(2027, 1, 2), 0,
                                  attempt)
            script = build_script(pick.topic, "short", pick.angle,
                                  pick.cycle)
            reasons = _failures(script, pick.topic)
            if reasons:
                failures.append(
                    (attempt, pick.topic.slug, reasons))
        self.assertEqual(failures, [])

    def test_repeated_hook_beat_slugs(self):
        # Hook belief must not be restated as beat 3.
        for attempt in (61, 103, 107, 171):
            pick = evergreen_pick("short", date(2027, 1, 2), 0,
                                  attempt)
            script = build_script(pick.topic, "short", pick.angle,
                                  pick.cycle)
            reasons = _failures(script, pick.topic)
            self.assertEqual(
                [r for r in reasons
                 if "repeated" in r or "fragment" in r], [],
                f"{pick.topic.slug}: {reasons}")

    def test_visual_variety_slugs(self):
        # Sample39 visual-variety QA: React StrictMode must not
        # summon the settings mock via bare "mode"; web-font
        # loading legitimately stages in the browser.
        for attempt in (16, 163):
            pick = evergreen_pick("short", date(2027, 1, 2), 0,
                                  attempt)
            script = build_script(pick.topic, "short", pick.angle,
                                  pick.cycle)
            reasons = _failures(script, pick.topic)
            self.assertEqual(
                [r for r in reasons if "visual_variety" in r], [],
                f"{pick.topic.slug}: {reasons}")

    def test_duration_slugs_inside_flagship_band(self):
        for attempt in (9, 18, 50, 52, 61, 72, 79, 82, 88, 99,
                        127, 143):
            pick = evergreen_pick("short", date(2027, 1, 2), 0,
                                  attempt)
            script = build_script(pick.topic, "short", pick.angle,
                                  pick.cycle)
            self.assertLessEqual(
                script.estimated_seconds(), 45.0,
                f"{pick.topic.slug} estimated "
                f"{script.estimated_seconds():.1f}s")
            self.assertGreaterEqual(script.estimated_seconds(),
                                    30.0)


if __name__ == "__main__":
    unittest.main()
