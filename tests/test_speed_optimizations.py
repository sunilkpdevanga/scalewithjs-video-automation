"""Speed-optimisation guards: single-encode long-form, parallel TTS,
cached Short overlays, single-pass QA, lean workflows."""

import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from scalewithtech import quality, tts, visuals
from scalewithtech.captions import Caption, slice_captions
from scalewithtech.config import SHORT, FormatSpec
from scalewithtech.models import Scene

ROOT = Path(__file__).resolve().parents[1]


class TestSliceCaptions(unittest.TestCase):
    def test_rebase_clamp_and_drop(self):
        captions = [Caption(0.0, 5.0, "before", 0),
                     Caption(8.0, 12.0, "straddles start", 1),
                     Caption(13.0, 15.0, "inside", 1),
                     Caption(19.0, 25.0, "straddles end", 2),
                     Caption(30.0, 32.0, "after", 3)]
        sliced = slice_captions(captions, 10.0, 20.0)
        self.assertEqual([c.text for c in sliced],
                         ["straddles start", "inside", "straddles end"])
        self.assertEqual((sliced[0].start, sliced[0].end), (0.0, 2.0))
        self.assertEqual((sliced[1].start, sliced[1].end), (3.0, 5.0))
        self.assertEqual((sliced[2].start, sliced[2].end), (9.0, 10.0))

    def test_empty_slice(self):
        self.assertEqual(slice_captions([Caption(0, 1, "x", 0)], 5.0, 9.0), [])


class TestCachedOverlays(unittest.TestCase):
    def test_caption_overlay_geometry(self):
        result = visuals.caption_overlay(SHORT, "Hello premium world", 1.0)
        self.assertIsNotNone(result)
        overlay, (x, y) = result
        self.assertEqual(overlay.mode, "RGBA")
        # Sample22: pill hugs the phrase, centred in the union-safe
        # span instead of a full-width wall starting at the margin.
        zone = visuals.safe_zone(SHORT)
        self.assertGreaterEqual(x, zone["caption_left"])
        self.assertLessEqual(x + overlay.width, zone["caption_right"])
        centre = x + overlay.width / 2
        span_centre = (zone["caption_left"] + zone["caption_right"]) / 2
        self.assertAlmostEqual(centre, span_centre, delta=2)
        self.assertEqual(y + overlay.height, int(SHORT.height * 0.765))
        self.assertIsNone(visuals.caption_overlay(SHORT, "", 1.0))

    def test_progress_strip(self):
        strip = visuals.progress_strip(SHORT)
        self.assertEqual(strip.size, (SHORT.width, 16))  # 8 design units x 2.0 at 4K


class TestSinglePassQa(unittest.TestCase):
    def test_one_downsampled_decode(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "video.mp4"
            path.write_bytes(b"\0" * 200_000)
            info = {"streams": [
                        {"codec_type": "video", "codec_name": "h264",
                         "width": 2160, "height": 3840,
                         "avg_frame_rate": "30/1"},
                        {"codec_type": "audio", "codec_name": "aac"}],
                    "format": {"duration": "54"}}
            stderr = "mean_volume: -16.0 dB\nmax_volume: -1.0 dB\n"
            with mock.patch.object(quality, "probe", return_value=info), \
                    mock.patch.object(quality, "_ffmpeg_stderr",
                                      return_value=stderr) as decode:
                report = quality.qa_video(path, SHORT, [Caption(0, 40, "x", 0)])
            self.assertEqual(decode.call_count, 1)
            args = " ".join(decode.call_args[0][0])
            self.assertIn("scale=320:-2", args)
            self.assertIn("blackdetect", args)
            self.assertIn("volumedetect", args)
            self.assertTrue(report["passed"])


class TestParallelTts(unittest.TestCase):
    def test_order_preserved_and_parallel(self):
        scenes = [Scene(kind="point", heading=f"H{i}", narration=f"Scene {i}.")
                  for i in range(6)]
        active = 0
        peak = 0
        voices = []
        lock = threading.Lock()

        def fake_scene(text, dst, voice, rate, silent=False, skip_edge=False,
                       edge_dead=None, pitch=None, volume=None, **kwargs):
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak, active)
                voices.append(voice)
            time.sleep(0.05 * (6 - int(text.split()[1].rstrip("."))))
            with lock:
                active -= 1
            dst.write_bytes(b"wav")
            return "edge-tts"

        # Isolate from the workflow env (SWT_VOICE=kokoro) and the
        # Kokoro default: this test covers the parallel edge-tts path,
        # so pin Eric explicitly. Without this, a runner with Kokoro
        # installed synthesizes for real and returns engine "kokoro",
        # bypassing the fake entirely.
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict(os.environ, {}, clear=False), \
                mock.patch.object(tts, "synthesize_scene", fake_scene), \
                mock.patch.object(tts, "probe_duration",
                                  side_effect=lambda p: float(p.name[6:8]) + 1):
            os.environ.pop("SWT_VOICE", None)
            paths, durations, engine = tts.synthesize_scenes(
                scenes, Path(tmp), "short", voice="eric")
        self.assertEqual(voices, ["en-US-EricNeural"] * 6)
        self.assertEqual([p.name for p in paths],
                         [f"scene-{i:02d}.wav" for i in range(6)])
        self.assertEqual(durations, [1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
        self.assertEqual(engine, "edge-tts")
        self.assertGreater(peak, 1)

    def test_edge_dead_skips_edge_attempts(self):
        event = threading.Event()
        event.set()
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "scene.wav"
            with mock.patch.object(
                    tts, "_edge_tts",
                    side_effect=AssertionError("edge must not be called")), \
                    mock.patch.object(
                        tts, "_espeak",
                        side_effect=lambda text, out: tts._silence(out, 1.0)):
                engine = tts.synthesize_scene("Hello there.", dst, "v", "+9%",
                                              edge_dead=event)
            self.assertEqual(engine, "espeak-ng")
            self.assertTrue(dst.exists())


class TestWorkflowSpeed(unittest.TestCase):
    def test_exactly_two_lean_workflows(self):
        workflows = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
        self.assertEqual([w.name for w in workflows],
                         ["long-form.yml", "shorts.yml"])
        for workflow in workflows:
            text = workflow.read_text(encoding="utf-8")
            self.assertIn("compression-level: 0", text)
            self.assertIn("pip install -q", text)
            self.assertNotIn("fonts-noto-core", text)
            self.assertNotIn("install -y -qq ffmpeg espeak-ng", text)
            self.assertIn("missing=()", text)

    def test_schedules_unchanged(self):
        shorts = (ROOT / ".github/workflows/shorts.yml").read_text(encoding="utf-8")
        long = (ROOT / ".github/workflows/long-form.yml").read_text(encoding="utf-8")
        for cron in ('"30 2 * * *"', '"30 7 * * *"', '"30 13 * * *"'):
            self.assertIn(cron, shorts)
        self.assertIn('"0 14 * * 1,3,5,0"', long)


class TestRenderSettings(unittest.TestCase):
    def test_single_encode_and_encoder_settings(self):
        source = (ROOT / "scalewithtech" / "render.py").read_text(encoding="utf-8")
        # Highest quality: native 4K, veryfast crf16, no size cap;
        # chunk-sharded process pool, stream-copy mux.
        self.assertIn('ENCODER_PRESET = "veryfast"', source)
        self.assertIn('ENCODER_CRF = "16"', source)
        self.assertIn('"-c:v", "copy"', source)
        self.assertIn("ProcessPoolExecutor", source)
        self.assertIn("min(16, (os.cpu_count() or 4) + 2)", source)
        self.assertIn('"-threads", "1"', source)
        self.assertIn("quality=95", source)
        self.assertNotIn("video-noaudio", source)
        # No maxrate on the 4K master chunk encode; the Instagram
        # derivative is the only capped encode (Meta 25Mbps spec).
        chunk = source.split("def _render_chunk")[1].split(
            "# Backwards-compatible")[0]
        self.assertNotIn("-maxrate", chunk)
        self.assertIn("INSTAGRAM_MAXRATE", source)


if __name__ == "__main__":
    unittest.main()


class TestParallel4K(unittest.TestCase):
    def test_workers_formula_and_cap(self):
        import os
        from unittest import mock
        from scalewithtech import render
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(render.render_workers(),
                             min(16, (os.cpu_count() or 4) + 2))
        with mock.patch.dict(os.environ, {"SWT_RENDER_WORKERS": "40"}):
            self.assertEqual(render.render_workers(), 40)
        with mock.patch.dict(os.environ, {"SWT_RENDER_WORKERS": "99"}):
            self.assertEqual(render.render_workers(), 40)

    def test_native_4k_specs_and_no_size_cap(self):
        from scalewithtech.config import LONG, SHORT
        self.assertEqual((SHORT.width, SHORT.height), (2160, 3840))
        self.assertEqual((LONG.width, LONG.height), (3840, 2160))
        quality_src = (ROOT / "scalewithtech" / "quality.py").read_text(
            encoding="utf-8")
        self.assertIn('add("file_size", True', quality_src)
