"""Expressive narration regression (user feedback 2027-01-01).

Uploaded Short UDxoj0Q9toQ had "no expression in narration"; fix is
shared Short+long: breath-group segmentation, natural pauses,
emphasis, scene-type speeds, caption timings through pauses, and
the same plan shaping the edge-tts fallback. Blend unchanged.
"""

from __future__ import annotations

import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

import numpy as np

from scalewithtech import prosody, tts, tts_kokoro
from scalewithtech.captions import build_captions
from scalewithtech.models import Scene

ROOT = Path(__file__).resolve().parents[1]


class TestSegmentationAndPauses(unittest.TestCase):
    def test_all_boundary_pauses_sized_by_type(self):
        plan = prosody.plan_narration(
            "Wait for it and listen very carefully to this now, "
            "listen very carefully to every single word now; "
            "this matters a lot to every caller in production: "
            "is this really true for your system today? "
            "Yes indeed it is absolutely true today! "
            "Hold on a moment and think about this... "
            "then go ahead with the fix — right now today.", "short", "point")
        by_boundary = {s.boundary: s.pause_after for s in plan}
        self.assertLess(by_boundary["comma"], by_boundary["semicolon"])
        self.assertLess(by_boundary["semicolon"], by_boundary["colon"])
        self.assertLess(by_boundary["question"], by_boundary["ellipsis"])
        self.assertGreater(by_boundary["exclamation"], 0.25)
        # Long-form breathes longer than Shorts at the same boundary.
        long_plan = prosody.plan_narration(
            "Wait for it and listen very carefully to this now, "
            "listen very carefully to every single word now; "
            "this matters a lot to every caller in production: "
            "is this really true for your system today?",
            "long", "point")
        long_by = {s.boundary: s.pause_after for s in long_plan}
        self.assertGreater(long_by["colon"], by_boundary["colon"])

    def test_period_pause_and_beat_marker(self):
        plan = prosody.plan_narration(
            "Stop. This breaks production. [pause] Here is the fix.",
            "short", "hook")
        # Tiny clauses merge into one breath group ending at the beat.
        self.assertEqual(plan[0].boundary, "beat")
        self.assertGreaterEqual(plan[0].pause_after, 0.45)
        self.assertIn("beat", [s.boundary for s in plan])
        beat = next(s for s in plan if s.boundary == "beat")
        self.assertGreaterEqual(beat.pause_after, 0.45)

    def test_long_clause_gets_breathing_pause(self):
        plan = prosody.plan_narration(
            "The trap is sharing one loop variable across every "
            "callback you register inside the loop because each "
            "callback reads the same binding later when it finally "
            "runs in production.", "short", "pitfall")
        self.assertGreater(len(plan), 1)
        self.assertTrue(all(len(s.text.split()) <= 14 for s in plan))

    def test_identifiers_and_decimals_not_split(self):
        plan = prosody.plan_narration(
            "Node.js waits 3.5 seconds, then Next.js renders.",
            "long", "point")
        joined = " ".join(s.text for s in plan)
        self.assertIn("Node.js", joined)
        self.assertIn("3.5", joined)
        self.assertIn("Next.js", joined)


class TestExpression(unittest.TestCase):
    def test_scene_type_speeds_hook_point_trap_payoff(self):
        text = "Generic constraints stop bad types at the door today."
        speeds = {}
        for kind in ("hook", "point", "pitfall", "cta"):
            plan = prosody.plan_narration(text, "short", kind)
            speeds[kind] = plan[0].speed_factor
        self.assertLess(speeds["hook"], speeds["point"])     # deliberate
        self.assertLess(speeds["pitfall"], speeds["point"])  # serious
        self.assertLess(speeds["cta"], speeds["point"])      # warm
        # Long-form is calmer: smaller spread than Shorts.
        long_hook = prosody.plan_narration(text, "long", "hook")[0]
        long_point = prosody.plan_narration(text, "long", "point")[0]
        self.assertLess(long_point.speed_factor - long_hook.speed_factor,
                        speeds["point"] - speeds["hook"] + 0.001)

    def test_emphasis_segment_slower_louder_with_beat(self):
        plan = prosody.plan_narration(
            "You should **never** skip this check in production.",
            "short", "point")
        emph = [s for s in plan if s.emphasis]
        self.assertEqual(len(emph), 1)
        self.assertEqual(emph[0].text, "never")
        self.assertLess(emph[0].speed_factor,
                        max(s.speed_factor for s in plan))
        self.assertGreater(emph[0].gain, 1.0)
        self.assertGreaterEqual(emph[0].pause_after, 0.18)

    def test_negation_number_and_shout_word_slow_down(self):
        plain = prosody.plan_narration(
            "This pattern keeps values safe for every caller today.",
            "short", "point")[0]
        serious = prosody.plan_narration(
            "WRONG. This never keeps 3 values safe for callers.",
            "short", "hook")
        self.assertLess(serious[0].speed_factor, plain.speed_factor)
        self.assertTrue(all(0.86 <= s.speed_factor <= 1.08
                            for s in serious))

    def test_micro_variation_not_monotone_but_deterministic(self):
        text = ("First check the input values very carefully today. "
                "Then validate the shape of every incoming request. "
                "Next store the result in the database safely now. "
                "Finally return it safely to the waiting caller.")
        a = prosody.plan_narration(text, "long", "point")
        b = prosody.plan_narration(text, "long", "point")
        self.assertEqual(a, b)
        self.assertGreater(len({s.speed_factor for s in a}), 1)


class FakeKokoro:
    def __init__(self):
        self.calls = []

    def create(self, text, voice=None, speed=1.0, lang="en-us"):
        self.calls.append({"text": text, "speed": speed})
        # 0.4s tone padded with 0.2s silence either side: trimming
        # must remove the padding so pauses stay exact.
        tone = np.full(9600, 0.2, dtype="float32")
        pad = np.zeros(4800, dtype="float32")
        return np.concatenate([pad, tone, pad]), 24000


class TestKokoroExpressiveSynthesis(unittest.TestCase):
    def test_segment_calls_speeds_pauses_and_timings(self):
        fake = FakeKokoro()
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "scene.wav"
            timings = tts_kokoro.synthesize(
                "WRONG. Generic constraints stop bad types at the door, "
                "they check every caller before the function runs! "
                "That is why production stays safe every single day.",
                dst, fmt="short",
                engine=fake, style="STYLE", scene_kind="hook",
                prepare=tts.prepare_narration)
            with wave.open(str(dst), "rb") as handle:
                duration = handle.getnframes() / handle.getframerate()
        self.assertGreaterEqual(len(fake.calls), 3)
        speeds = [c["speed"] for c in fake.calls]
        self.assertGreater(len(set(speeds)), 1)          # not monotone
        self.assertTrue(all(s < tts_kokoro.SPEEDS["short"] * 1.05
                            for s in speeds))            # hook deliberate
        # Timings: speech spans exclude pauses, in order, no overlap.
        for prev, nxt in zip(timings, timings[1:]):
            self.assertAlmostEqual(nxt["start"] - prev["end"],
                                   prev["pause_after"], delta=0.02)
        self.assertAlmostEqual(duration, timings[-1]["end"], delta=0.05)
        self.assertEqual(tts_kokoro.BLEND, (("am_echo", 1.0),))

    def test_scenes_with_timings_point_energetic(self):
        fake = FakeKokoro()
        scenes = [Scene(kind="hook", heading="H",
                        narration="Stop. This bug breaks production."),
                  Scene(kind="point", heading="P",
                        narration="First, check the input; then "
                                  "validate every field carefully.")]
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(tts_kokoro, "_load",
                                  return_value=(fake, "STYLE")):
            paths, durations, engine, timings = \
                tts.synthesize_scenes_with_timings(
                    scenes, Path(tmp), "short")
        self.assertEqual(engine, "kokoro")
        self.assertEqual(len(timings), 2)
        self.assertTrue(all(timings))
        hook_factors = [t["speed_factor"] for t in timings[0]]
        point_factors = [t["speed_factor"] for t in timings[1]]
        self.assertTrue(all(f < 1.0 for f in hook_factors))
        self.assertGreater(max(point_factors), max(hook_factors))


class TestCaptionTimingThroughPauses(unittest.TestCase):
    def test_captions_stop_during_pause(self):
        scene = Scene(kind="hook", heading="H",
                      narration="Stop right there. Now watch the fix "
                                "work in production today.")
        timings = [[{"text": "Stop right there.", "start": 0.0,
                     "end": 1.0, "pause_after": 0.45},
                    {"text": "Now watch the fix work in production "
                             "today.", "start": 1.45, "end": 3.45,
                     "pause_after": 0.12}]]
        captions = build_captions([scene], [3.45], gap=0.25,
                                  fmt="short", segment_timings=timings)
        self.assertTrue(captions)
        for cap in captions:
            self.assertFalse(cap.start < 1.45 and cap.end > 1.0,
                             f"caption crosses pause: {cap}")
        self.assertLessEqual(captions[0].end, 1.0)
        self.assertGreaterEqual(captions[-1].start, 1.45)


class TestEdgeFallbackProsody(unittest.TestCase):
    def test_edge_text_shaping(self):
        plan = prosody.plan_narration(
            "You should **never** skip this. [pause] Check it first.",
            "short", "pitfall")
        text = prosody.edge_text(plan)
        self.assertIn("— never —", text)
        self.assertIn("...", text)

    def test_edge_scene_rate_pitch_deltas(self):
        hook = prosody.edge_rate_pitch_delta("short", "hook")
        point = prosody.edge_rate_pitch_delta("short", "point")
        trap = prosody.edge_rate_pitch_delta("long", "pitfall")
        self.assertLess(hook[0], point[0])
        self.assertLess(trap[0], 0)
        self.assertLess(trap[1], 0)  # serious = lower pitch

    def test_synthesize_scene_applies_plan_to_edge(self):
        seen = {}

        def fake_edge(text, dst, voice, rate, pitch="+0Hz",
                      volume="+0%"):
            seen.update(text=text, rate=rate, pitch=pitch)
            dst.write_bytes(b"mp3")

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(tts, "_edge_tts", fake_edge), \
                mock.patch.object(tts, "_to_wav",
                                  lambda s, d: Path(d).write_bytes(b"w")), \
                mock.patch.object(tts, "probe_duration",
                                  return_value=2.0):
            engine = tts.synthesize_scene(
                "Stop. You should **never** ship this trap.",
                Path(tmp) / "s.wav", "en-US-EricNeural", "+14%",
                pitch="-4Hz", volume="+3%", fmt="short",
                scene_kind="pitfall")
        self.assertEqual(engine, "edge-tts")
        self.assertIn("— never —", seen["text"])
        self.assertEqual(seen["rate"], "+10%")   # trap: slower
        self.assertEqual(seen["pitch"], "-6Hz")  # trap: more serious


class TestDocsInvariant(unittest.TestCase):
    def test_engine_doc_records_expressive_invariant(self):
        doc = (ROOT / "docs" / "ENGINE.md").read_text(encoding="utf-8")
        self.assertIn("Expressive narration", doc)
        self.assertIn("UDxoj0Q9toQ", doc)


if __name__ == "__main__":
    unittest.main()
