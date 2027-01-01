"""4K-only contract: master sizes, encode settings, safe-zone scale,
thumbnail/cover sizes, Instagram derivative spec, QA resolution gate."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scalewithtech import pipeline, quality, render, visuals
from scalewithtech.captions import Caption
from scalewithtech.config import (COVER_SIZE, INSTAGRAM_MAX_FILE_MB,
                                  INSTAGRAM_MAX_VIDEO_BITRATE_MBPS,
                                  INSTAGRAM_MAX_WIDTH, INSTAGRAM_REEL_SIZE,
                                  LONG, SHORT, THUMBNAIL_SIZES,
                                  centre_crop_bounds, cover_key_box,
                                  design_scale)

ROOT = Path(__file__).resolve().parents[1]


class Test4KSpecs(unittest.TestCase):
    def test_masters_are_always_4k(self):
        self.assertEqual((SHORT.width, SHORT.height, SHORT.fps),
                         (2160, 3840, 30))
        self.assertEqual((LONG.width, LONG.height, LONG.fps),
                         (3840, 2160, 24))

    def test_design_scale_is_exactly_two(self):
        # visuals design in 1080 units; at 4K every pixel constant
        # must be multiplied by 2.0 (see config.DESIGN_BASE note).
        self.assertEqual(design_scale(SHORT), 2.0)
        self.assertEqual(design_scale(LONG), 2.0)

    def test_thumbnail_and_cover_sizes_match_masters(self):
        self.assertEqual(THUMBNAIL_SIZES["short"], (2160, 3840))
        self.assertEqual(THUMBNAIL_SIZES["long"], (3840, 2160))
        self.assertEqual(COVER_SIZE, (2160, 3840))

    def test_safe_zones_scale_with_master(self):
        # Fraction geometry is resolution-independent; pixel values
        # at 4K are exactly 1.5x the old 1440x2560 ones.
        kx0, ky0, kx1, ky1 = cover_key_box(SHORT.width, SHORT.height)
        self.assertEqual((kx0, kx1), (int(2160 * 0.07), int(2160 * 0.80)))
        for ratio in ((1, 1), (4, 5)):
            cx0, cy0, cx1, cy1 = centre_crop_bounds(
                SHORT.width, SHORT.height, *ratio)
            self.assertGreaterEqual(ky0, cy0)
            self.assertLessEqual(ky1, cy1)
            self.assertGreaterEqual(kx0, cx0)
            self.assertLessEqual(kx1, cx1)
        self.assertEqual(centre_crop_bounds(2160, 3840, 1, 1),
                         (0, 840, 2160, 3000))
        self.assertEqual(centre_crop_bounds(2160, 3840, 4, 5),
                         (0, 570, 2160, 3270))

    def test_instagram_derivative_spec_constants(self):
        self.assertEqual(INSTAGRAM_REEL_SIZE, (1080, 1920))
        self.assertLessEqual(INSTAGRAM_REEL_SIZE[0], INSTAGRAM_MAX_WIDTH)
        self.assertEqual(INSTAGRAM_MAX_VIDEO_BITRATE_MBPS, 25.0)
        self.assertEqual(INSTAGRAM_MAX_FILE_MB, 300.0)
        # The master itself is out of Instagram spec — that is why
        # the derivative exists; never shrink the master for IG.
        self.assertGreater(SHORT.width, INSTAGRAM_MAX_WIDTH)


class Test4KEncodeSettings(unittest.TestCase):
    def test_encoder_constants(self):
        self.assertEqual(render.ENCODER_PRESET, "veryfast")
        self.assertEqual(render.ENCODER_CRF, "16")
        self.assertEqual(render.ENCODER_LEVEL, "5.1")
        self.assertEqual(render.AUDIO_BITRATE, "384k")
        self.assertEqual(render.CHUNK_SECONDS, {"short": 2.5, "long": 5.0})
        # Derivative ceiling stays under Meta's 25Mbps cap.
        self.assertLessEqual(int(render.INSTAGRAM_MAXRATE.rstrip("M")), 25)

    def test_no_maxrate_on_master_encode(self):
        source = (ROOT / "scalewithtech" / "render.py").read_text(
            encoding="utf-8")
        chunk = source.split("def _render_chunk")[1].split(
            "# Backwards-compatible")[0]
        self.assertNotIn("-maxrate", chunk)

    def test_preview_is_exactly_half_size(self):
        preview = render._preview_spec(SHORT, True)
        self.assertEqual((preview.width, preview.height), (1080, 1920))
        preview = render._preview_spec(LONG, True)
        self.assertEqual((preview.width, preview.height), (1920, 1080))
        self.assertIs(render._preview_spec(SHORT, False), SHORT)


def _probe_info(width, height, fps="30/1", duration="54"):
    return {"streams": [
                {"codec_type": "video", "codec_name": "h264",
                 "width": width, "height": height,
                 "avg_frame_rate": fps},
                {"codec_type": "audio", "codec_name": "aac"}],
            "format": {"duration": duration}}


class Test4KQualityGates(unittest.TestCase):
    def _qa(self, width, height, preview=False, fps="30/1"):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "video.mp4"
            path.write_bytes(b"\0" * 2_000_000)
            stderr = "mean_volume: -16.0 dB\nmax_volume: -1.0 dB\n"
            with mock.patch.object(
                    quality, "probe",
                    return_value=_probe_info(width, height, fps)), \
                    mock.patch.object(quality, "_ffmpeg_stderr",
                                      return_value=stderr):
                return quality.qa_video(
                    path, SHORT, [Caption(0, 40, "x", 0)],
                    preview=preview)

    def test_4k_master_passes_resolution_and_fps(self):
        report = self._qa(2160, 3840)
        checks = {c["name"]: c for c in report["checks"]}
        self.assertTrue(checks["resolution"]["ok"])
        self.assertTrue(checks["frame_rate"]["ok"])

    def test_old_1440p_master_now_fails(self):
        report = self._qa(1440, 2560)
        checks = {c["name"]: c for c in report["checks"]}
        self.assertFalse(checks["resolution"]["ok"])
        self.assertFalse(report["passed"])

    def test_preview_must_be_exactly_half(self):
        self.assertTrue({c["name"]: c for c in
                         self._qa(1080, 1920, preview=True)["checks"]}
                        ["resolution"]["ok"])
        self.assertFalse({c["name"]: c for c in
                          self._qa(2160, 3840, preview=True)["checks"]}
                         ["resolution"]["ok"])

    def test_wrong_fps_fails(self):
        report = self._qa(2160, 3840, fps="24/1")
        checks = {c["name"]: c for c in report["checks"]}
        self.assertFalse(checks["frame_rate"]["ok"])

    def test_thumbnail_gate(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp) / "thumbnail.jpg"
            Image.new("RGB", (3840, 2160), (8, 8, 8)).save(
                good, "JPEG", quality=90)
            self.assertTrue(quality.qa_thumbnail(good, LONG)["passed"])
            stale = Path(tmp) / "stale.jpg"
            Image.new("RGB", (1280, 720), (8, 8, 8)).save(
                stale, "JPEG", quality=90)
            self.assertFalse(quality.qa_thumbnail(stale, LONG)["passed"])
            cover = Path(tmp) / "reel-cover.jpg"
            Image.new("RGB", (2160, 3840), (8, 8, 8)).save(
                cover, "JPEG", quality=90)
            self.assertTrue(quality.qa_thumbnail(cover, SHORT)["passed"])

    def test_instagram_derivative_gate(self):
        info = {"streams": [
                    {"codec_type": "video", "codec_name": "h264",
                     "width": 1080, "height": 1920,
                     "bit_rate": "12000000"},
                    {"codec_type": "audio", "codec_name": "aac",
                     "bit_rate": "128000"}],
                "format": {"duration": "55"}}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "instagram-reel.mp4"
            path.write_bytes(b"\0" * 1_000_000)
            with mock.patch.object(quality, "probe", return_value=info):
                self.assertTrue(
                    quality.qa_instagram_derivative(path)["passed"])
            # The 4K master itself must fail this gate.
            master = dict(info)
            master["streams"] = [dict(info["streams"][0], width=2160,
                                      height=3840,
                                      bit_rate="40000000"),
                                 info["streams"][1]]
            with mock.patch.object(quality, "probe", return_value=master):
                self.assertFalse(
                    quality.qa_instagram_derivative(path)["passed"])


class Test4KWorkflows(unittest.TestCase):
    def test_timeouts_sized_for_4k(self):
        shorts = (ROOT / ".github/workflows/shorts.yml").read_text(
            encoding="utf-8")
        long = (ROOT / ".github/workflows/long-form.yml").read_text(
            encoding="utf-8")
        self.assertIn("timeout-minutes: 60", shorts)
        self.assertIn("timeout-minutes: 240", long)
        self.assertIn("2160x3840", shorts)
        self.assertIn("3840x2160", long)
        self.assertIn("output/short/instagram-reel.mp4", shorts)


class TestThumbnailIntegration(unittest.TestCase):
    def test_render_thumbnail_consumes_thumbnail_sizes(self):
        from scalewithtech.topics import all_topics
        topic = all_topics()[0]
        self.assertEqual(
            visuals.render_thumbnail(topic, SHORT, "Stop Skipping Rows").size,
            THUMBNAIL_SIZES["short"])
        self.assertEqual(
            visuals.render_thumbnail(topic, LONG, "Stop Skipping Rows").size,
            THUMBNAIL_SIZES["long"])

    def test_spec_scale_and_progress_strip_half_size(self):
        # 2.0 at 4K, 1.0 at half-size preview, both formats; bare
        # pixel constants (progress strip) scale with it, never half.
        self.assertEqual(visuals.spec_scale(SHORT), 2.0)
        self.assertEqual(visuals.spec_scale(LONG), 2.0)
        self.assertEqual(visuals.progress_strip_height(SHORT), 16)
        self.assertEqual(visuals.progress_strip_height(LONG), 16)
        self.assertEqual(visuals.progress_strip(SHORT).height, 16)
        preview = render._preview_spec(SHORT, True)
        self.assertEqual(visuals.spec_scale(preview), 1.0)
        self.assertEqual(visuals.progress_strip_height(preview), 8)

    def test_save_thumbnail_jpeg_steps_quality_never_shrinks(self):
        from PIL import Image
        import random
        rng = random.Random(7)
        noisy = Image.frombytes(
            "RGB", (2160, 3840),
            bytes(rng.randrange(256) for _ in range(2160 * 3840 * 3)))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "thumbnail.jpg"
            info = pipeline.save_thumbnail_jpeg(noisy, path)
            self.assertEqual((info["width"], info["height"]), (2160, 3840))
            self.assertLess(info["jpeg_quality"], 90)
            self.assertTrue(path.exists())


class TestInstagramDerivativeStep(unittest.TestCase):
    def test_renders_derivative_after_qa_and_reports_metadata(self):
        calls = []
        def fake_render(master, out):
            calls.append((master, out))
            out.write_bytes(b"\0" * 1000)
            return out
        def fake_qa(path):
            return {"passed": True, "checks": [], "width": 1080,
                    "height": 1920, "size_mb": 12.0,
                    "duration_seconds": 54.0}
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            result = pipeline.instagram_derivative_step(
                "short", out_dir / "video.mp4", out_dir,
                renderer=fake_render, qa=fake_qa)
            self.assertEqual(result["status"], "rendered")
            self.assertEqual(Path(result["path"]).name,
                             "instagram-reel.mp4")
            self.assertEqual((result["width"], result["height"]),
                             (1080, 1920))
            self.assertEqual(calls[0][1].name, "instagram-reel.mp4")

    def test_skips_long_preview_and_failed_qa(self):
        def boom(*a):
            raise AssertionError("must not render")
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            for kwargs in ({"fmt": "long"}, {"fmt": "short",
                                             "preview": True},
                           {"fmt": "short", "video_qa_passed": False}):
                fmt = kwargs.pop("fmt")
                result = pipeline.instagram_derivative_step(
                    fmt, out_dir / "video.mp4", out_dir,
                    renderer=boom, **kwargs)
                self.assertEqual(result["status"], "skipped", kwargs)
                self.assertIsNone(result["path"])

    def test_derivative_failure_never_raises_or_substitutes_master(self):
        def boom(master, out):
            raise RuntimeError("ffmpeg died")
        with tempfile.TemporaryDirectory() as tmp:
            result = pipeline.instagram_derivative_step(
                "short", Path(tmp) / "video.mp4", Path(tmp),
                renderer=boom)
            self.assertEqual(result["status"], "failed")
            self.assertIsNone(result["path"])
            self.assertIn("ffmpeg died", result["reason"])


class TestCliTopicsCuriosity(unittest.TestCase):
    def test_topics_lists_curiosity_catalogue(self):
        import contextlib
        import io
        from scalewithtech import cli
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            self.assertEqual(cli.main(["topics"]), 0)
        out = buffer.getvalue()
        self.assertIn("curiosity-phone-camera-bump", out)
        self.assertIn("Tech Curiosity", out)
        self.assertIn("144 tech-curiosity topics", out)


if __name__ == "__main__":
    unittest.main()
