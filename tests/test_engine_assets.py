"""Tests for scalewithtech.engine_assets — filesystem + mocked ffprobe only."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scalewithtech import engine_assets
from scalewithtech.engine_assets import (
    ASSET_SPECS,
    asset_path,
    available_assets,
    default_assets_dir,
    discover_assets,
    validate_asset,
)

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
MP4_BYTES = b"\x00\x00\x00\x18ftypisom" + b"\x00" * 64


def probe_json(*, codec="h264", width=1080, height=1920, duration="2.5"):
    return json.dumps(
        {
            "streams": [
                {
                    "codec_type": "video",
                    "codec_name": codec,
                    "width": width,
                    "height": height,
                    "duration": duration,
                }
            ],
            "format": {"duration": duration},
        }
    )


def fake_run(stdout, returncode=0):
    def _run(*args, **kwargs):
        return subprocess.CompletedProcess(args[0], returncode, stdout=stdout, stderr="")

    return _run


class EngineAssetsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, data):
        path = self.root / name
        path.write_bytes(data)
        return path

    # -- discovery / fallback -------------------------------------------------
    def test_empty_dir_all_none(self):
        found = discover_assets(self.root, ffprobe="/usr/bin/ffprobe")
        self.assertEqual(set(found), set(ASSET_SPECS))
        self.assertTrue(all(v is None for v in found.values()))
        self.assertEqual(available_assets(self.root, ffprobe="ffprobe"), {})

    def test_missing_dir_all_none_no_raise(self):
        found = discover_assets(self.root / "nope", ffprobe="ffprobe")
        self.assertTrue(all(v is None for v in found.values()))

    def test_unknown_slot_raises_keyerror(self):
        with self.assertRaises(KeyError):
            asset_path("splash", self.root)

    # -- ffprobe validation ---------------------------------------------------
    def test_valid_intro_via_ffprobe(self):
        self.write("intro.mp4", MP4_BYTES)
        with mock.patch.object(engine_assets.subprocess, "run", fake_run(probe_json())):
            asset = discover_assets(self.root, ffprobe="ffprobe")["intro"]
        self.assertIsNotNone(asset)
        self.assertEqual((asset.width, asset.height), (1080, 1920))
        self.assertEqual(asset.duration_s, 2.5)
        self.assertEqual(asset.codec, "h264")
        self.assertTrue(asset.is_portrait)
        self.assertEqual(asset.validated_by, "ffprobe")

    def test_overlong_intro_rejected(self):
        self.write("intro.mp4", MP4_BYTES)
        with mock.patch.object(
            engine_assets.subprocess, "run", fake_run(probe_json(duration="42"))
        ):
            self.assertIsNone(asset_path("intro", self.root, ffprobe="ffprobe"))

    def test_zero_duration_rejected(self):
        self.write("outro.mp4", MP4_BYTES)
        with mock.patch.object(
            engine_assets.subprocess, "run", fake_run(probe_json(duration="0"))
        ):
            self.assertIsNone(asset_path("outro", self.root, ffprobe="ffprobe"))

    def test_ffprobe_failure_rejected(self):
        self.write("intro.mp4", b"not a video at all")
        with mock.patch.object(engine_assets.subprocess, "run", fake_run("", 1)):
            self.assertIsNone(asset_path("intro", self.root, ffprobe="ffprobe"))

    def test_no_video_stream_rejected(self):
        self.write("logo.png", PNG_BYTES)
        audio_only = json.dumps({"streams": [{"codec_type": "audio"}], "format": {}})
        with mock.patch.object(engine_assets.subprocess, "run", fake_run(audio_only)):
            self.assertIsNone(asset_path("logo", self.root, ffprobe="ffprobe"))

    def test_invalid_first_name_falls_through_to_alternate(self):
        self.write("background-loop.mp4", b"junk")
        self.write("background.mp4", MP4_BYTES)
        calls = {"n": 0}

        def run(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                return subprocess.CompletedProcess(args[0], 1, stdout="", stderr="")
            return subprocess.CompletedProcess(
                args[0], 0, stdout=probe_json(duration="12"), stderr=""
            )

        with mock.patch.object(engine_assets.subprocess, "run", run):
            path = asset_path("background_loop", self.root, ffprobe="ffprobe")
        self.assertEqual(path, self.root / "background.mp4")

    def test_empty_file_rejected_without_probe(self):
        self.write("intro.mp4", b"")
        with mock.patch.object(engine_assets.subprocess, "run") as run:
            self.assertIsNone(asset_path("intro", self.root, ffprobe="ffprobe"))
        run.assert_not_called()

    def test_image_logo_via_ffprobe(self):
        self.write("logo.png", PNG_BYTES)
        with mock.patch.object(
            engine_assets.subprocess,
            "run",
            fake_run(probe_json(codec="png", width=1024, height=1024, duration="0.04")),
        ):
            asset = discover_assets(self.root, ffprobe="ffprobe")["logo"]
        self.assertIsNotNone(asset)
        self.assertEqual(asset.kind, "image")
        self.assertIsNone(asset.duration_s)  # images carry no duration contract

    # -- no-ffprobe magic fallback --------------------------------------------
    def test_magic_fallback_when_ffprobe_missing(self):
        self.write("intro.mp4", MP4_BYTES)
        self.write("logo.png", PNG_BYTES)
        with mock.patch.object(engine_assets.shutil, "which", return_value=None):
            found = discover_assets(self.root)
        self.assertEqual(found["intro"].validated_by, "magic")
        self.assertIsNotNone(found["logo"])
        self.assertIsNone(found["outro"])

    def test_magic_fallback_rejects_wrong_bytes(self):
        self.write("intro.mp4", PNG_BYTES)  # png bytes in an .mp4 slot
        with mock.patch.object(engine_assets.shutil, "which", return_value=None):
            self.assertIsNone(asset_path("intro", self.root))

    # -- env override -----------------------------------------------------------
    def test_env_dir_override(self):
        self.write("logo.png", PNG_BYTES)
        with mock.patch.dict(os.environ, {engine_assets.ENV_ASSETS_DIR: str(self.root)}):
            self.assertEqual(default_assets_dir(), self.root)
            with mock.patch.object(engine_assets.shutil, "which", return_value=None):
                self.assertEqual(asset_path("logo"), self.root / "logo.png")

    def test_validate_asset_direct(self):
        path = self.write("outro.mp4", MP4_BYTES)
        with mock.patch.object(engine_assets.subprocess, "run", fake_run(probe_json())):
            asset = validate_asset(ASSET_SPECS["outro"], path, ffprobe="ffprobe")
        self.assertEqual(asset.name, "outro")


if __name__ == "__main__":
    unittest.main()
