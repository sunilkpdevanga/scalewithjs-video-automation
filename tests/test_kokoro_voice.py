"""Kokoro house voice: pure am_echo, speeds, fake engine, fallback.

No network/model: a fake Kokoro engine is injected; the real model is
only exercised in GitHub runs (actions/cache + pinned download).
"""

from __future__ import annotations

import os
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

import numpy as np

from scalewithtech import quality, tts, tts_kokoro
from scalewithtech.models import Scene

ROOT = Path(__file__).resolve().parents[1]


class FakeKokoro:
    """Records create() calls; returns 0.5s of quiet tone at 24kHz."""

    def __init__(self, fail: bool = False):
        self.calls = []
        self.fail = fail

    def create(self, text, voice=None, speed=1.0, lang="en-us"):
        self.calls.append({"text": text, "voice": voice,
                           "speed": speed, "lang": lang})
        if self.fail:
            raise RuntimeError("fake kokoro boom")
        return np.full(12000, 0.1, dtype="float32"), 24000


def scenes(n=3):
    return [Scene(kind="point", heading=f"H{i}",
                  narration=f"Scene {i} explains Node.js clearly.")
            for i in range(n)]


class TestKokoroBlendAndSpeeds(unittest.TestCase):
    def test_pure_echo_voice_and_speeds(self):
        # Preview C user-chosen both formats: pure am_echo, no blend.
        self.assertEqual(tts_kokoro.VOICE, "am_echo")
        self.assertEqual(tts_kokoro.BLEND, (("am_echo", 1.0),))
        self.assertEqual(tts_kokoro.HOUSE_VOICE_NAME, "kokoro:am_echo")
        self.assertEqual(tts_kokoro.SPEEDS, {"short": 0.92, "long": 0.95})

    def test_blend_style_is_weighted_sum(self):
        with tempfile.TemporaryDirectory() as tmp:
            voices = Path(tmp) / "voices.bin"
            with open(voices, "wb") as handle:
                np.savez(handle,
                     am_echo=np.full((2, 1, 3), 0.7, dtype="float32"),
                     am_onyx=np.full((2, 1, 3), 1.0, dtype="float32"))
            style = tts_kokoro.blend_style(voices)
            self.assertTrue(np.allclose(style, 0.7))  # pure echo

    def test_synthesize_uses_speed_and_writes_wav(self):
        fake = FakeKokoro()
        with tempfile.TemporaryDirectory() as tmp:
            for fmt, speed in (("short", 0.92), ("long", 0.95)):
                dst = Path(tmp) / f"{fmt}.wav"
                tts_kokoro.synthesize("Hello world.", dst, fmt=fmt,
                                      engine=fake, style="STYLE")
                with wave.open(str(dst), "rb") as handle:
                    self.assertEqual(handle.getframerate(), 24000)
                    self.assertGreater(handle.getnframes(), 0)
            self.assertEqual([c["speed"] for c in fake.calls], [0.92, 0.95])
            self.assertTrue(all(c["voice"] == "STYLE" for c in fake.calls))
            self.assertTrue(all(c["lang"] == "en-us" for c in fake.calls))

    def test_synthesize_rejects_empty_audio(self):
        class Empty(FakeKokoro):
            def create(self, *a, **k):
                return np.array([], dtype="float32"), 24000
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(RuntimeError):
                tts_kokoro.synthesize("Hi.", Path(tmp) / "x.wav",
                                      engine=Empty(), style=None)


class TestKokoroPipeline(unittest.TestCase):
    def setUp(self):
        os.environ.pop("SWT_VOICE", None)

    def test_scenes_voiced_by_kokoro_with_pronunciation_cleanup(self):
        fake = FakeKokoro()
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(tts_kokoro, "_load",
                                  return_value=(fake, "STYLE")):
            paths, durations, engine = tts.synthesize_scenes(
                scenes(), Path(tmp), "short")
            self.assertEqual(engine, "kokoro")
            self.assertEqual(len(paths), 3)
            self.assertTrue(all(d > 0.3 for d in durations))
            self.assertTrue(all(p.exists() for p in paths))
        # Pronunciation cleanup reaches Kokoro; point scenes are
        # energetic (base 0.94 x prosody factor > 1, expressive).
        self.assertTrue(all("Node J S" in c["text"] for c in fake.calls))
        self.assertTrue(all(c["speed"] >= 0.85 for c in fake.calls))

    def test_any_kokoro_failure_falls_back_to_edge_batch(self):
        fake = FakeKokoro(fail=True)
        seen = {}

        def fake_scene(text, dst, voice, rate, silent=False,
                       skip_edge=False, edge_dead=None, pitch=None,
                       volume=None, **kwargs):
            seen.update(voice=voice, rate=rate)
            dst.write_bytes(b"wav")
            return "edge-tts"

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(tts_kokoro, "_load",
                                  return_value=(fake, "STYLE")), \
                mock.patch.object(tts, "synthesize_scene", fake_scene), \
                mock.patch.object(tts, "probe_duration", return_value=1.0):
            paths, durations, engine = tts.synthesize_scenes(
                scenes(2), Path(tmp), "long")
        self.assertEqual(engine, "edge-tts")
        self.assertEqual(len(paths), 2)
        # Whole batch is Eric calm, never mixed with Kokoro.
        self.assertEqual(seen, {"voice": "en-US-EricNeural",
                                "rate": "+3%"})

    def test_model_load_failure_also_falls_back(self):
        def fake_scene(text, dst, voice, rate, **kwargs):
            dst.write_bytes(b"wav")
            return "edge-tts"

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(tts_kokoro, "_load",
                                  side_effect=OSError("no model")), \
                mock.patch.object(tts, "synthesize_scene", fake_scene), \
                mock.patch.object(tts, "probe_duration", return_value=1.0):
            _, _, engine = tts.synthesize_scenes(
                scenes(1), Path(tmp), "short")
        self.assertEqual(engine, "edge-tts")

    def test_edge_audition_bypasses_kokoro(self):
        def fake_scene(text, dst, voice, rate, **kwargs):
            dst.write_bytes(b"wav")
            return "edge-tts"

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(tts_kokoro, "_load") as load, \
                mock.patch.object(tts, "synthesize_scene", fake_scene), \
                mock.patch.object(tts, "probe_duration", return_value=1.0):
            _, _, engine = tts.synthesize_scenes(
                scenes(1), Path(tmp), "short", voice="andrew")
        load.assert_not_called()
        self.assertEqual(engine, "edge-tts")

    def test_qa_publishing_accepts_kokoro_and_edge_only(self):
        for engine in ("kokoro", "edge-tts"):
            self.assertTrue(quality.voice_engine_check(
                engine, publishing=True)["ok"], engine)
        for engine in ("espeak-ng", "silent-fallback", "kokoro+espeak-ng",
                       None):
            self.assertFalse(quality.voice_engine_check(
                engine, publishing=True)["ok"], engine)


class TestKokoroWorkflows(unittest.TestCase):
    def test_both_workflows_cache_and_download_model(self):
        for name in ("shorts.yml", "long-form.yml"):
            text = (ROOT / ".github" / "workflows" / name).read_text(
                encoding="utf-8")
            self.assertIn("actions/cache@v4", text, name)
            self.assertIn("~/.cache/scalewithtech/kokoro", text, name)
            self.assertIn("kokoro-v1.0.int8.onnx", text, name)
            self.assertIn("voices-v1.0.bin", text, name)
            self.assertIn(tts_kokoro.SHA256["kokoro-v1.0.int8.onnx"],
                          text, name)
            self.assertIn(tts_kokoro.SHA256["voices-v1.0.bin"], text, name)
            self.assertIn("continue-on-error: true", text, name)
        workflows = sorted(p.name for p in
                           (ROOT / ".github" / "workflows").glob("*.yml"))
        self.assertEqual(workflows, ["long-form.yml", "shorts.yml"])
        self.assertIn("kokoro-onnx", (ROOT / "requirements.txt").read_text())


if __name__ == "__main__":
    unittest.main()
