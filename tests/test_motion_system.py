"""Motion-system regressions: no stagnant scenes, either format.

Settled-hold frames (after entrances) 0.5s apart must differ
visibly for every scene kind; the background-loop blend contract and
freeze-QA thresholds are pinned so future engine work preserves the
motion bar (docs/ENGINE.md section 9).
"""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import ImageChops

from scalewithtech import quality, render, visuals
from scalewithtech.captions import Caption
from scalewithtech.config import LONG, SHORT, FormatSpec, variant_for_seed
from scalewithtech.models import Scene, Topic

TOPIC = Topic(slug="react-memoization", category="React", title="t",
              hook="", points=(), code="const a = 1;\nconst b = 2;",
              language="javascript", misconception="", fact="",
              sources=(), tags=())
VARIANT = variant_for_seed("motion-test")
SMALL_SHORT = FormatSpec("short", 540, 960, 15, 0, 0, (0, 0))
SMALL_LONG = FormatSpec("long", 960, 540, 12, 0, 0, (0, 0))
SCENES = [
    Scene("hook", "STOP.", "n", body="React Re-renders Are Cheap",
          bullets=("1 · useMemo caches", "2 · React.memo skips",
                   "3 · The React Compiler")),
    Scene("point", "1. useMemo caches", "n",
          body="useMemo caches a computed value between renders.",
          bullets=("1 / 3",)),
    Scene("chapter", "The problem", "n",
          bullets=("Inline props defeating React.memo",
                   "Memoizing trivial computations")),
    Scene("diagram", "A concrete case", "n",
          bullets=("The setup", "The change", "The outcome")),
    Scene("code", "✓ Fix: the mechanism", "n",
          code="const a = 1;\nconst b = 2;\nconst c = 3;",
          bullets=("fix_code",)),
    Scene("pitfall", "Pitfalls that bite", "n",
          bullets=("Inline props defeating React.memo",
                   "Comparison costs for nothing")),
    Scene("recap", "Best-practice checklist", "n",
          bullets=("Profile first", "Stable prop identities",
                   "Memoize expensive derivations")),
    Scene("exercise", "Try this today", "n",
          body="Rebuild the example, then break it on purpose."),
    Scene("cta", "ScaleWithTech Daily", "n",
          body="Tech, explained clearly.",
          bullets=("1 · useMemo caches", "2 · React.memo skips",
                   "3 · The React Compiler")),
]


def _changed_fraction(a, b) -> float:
    diff = ImageChops.difference(a.convert("L"), b.convert("L"))
    hist = diff.histogram()
    return sum(hist[7:]) / (a.width * a.height)


class TestContinuousMotion(unittest.TestCase):
    def test_settled_hold_moves_every_scene_kind(self):
        for spec in (SMALL_SHORT, SMALL_LONG):
            for i, scene in enumerate(SCENES):
                animator = visuals.make_animator(
                    scene, spec, TOPIC, i, len(SCENES), 10.0, VARIANT)
                f1 = animator.frame(8.0, global_t=108.0, progress=0.8)
                f2 = animator.frame(8.5, global_t=108.5, progress=0.81)
                self.assertGreater(
                    _changed_fraction(f1, f2), 0.02,
                    f"{spec.name} {scene.kind} stagnant in settled hold")


class TestBackgroundLoopBlend(unittest.TestCase):
    def test_blend_filter_contract(self):
        filt = render._blend_filter(1080, 1920, 30)
        self.assertIn("blend=all_mode=screen", filt)
        self.assertIn("shortest=1", filt)       # framesync guard
        self.assertIn("settb=AVTB", filt)
        self.assertIn("crop=1080:1920", filt)

    def test_loop_asset_resolves_or_falls_back(self):
        # Present in repo: resolves; env kill-switch: procedural only.
        with mock.patch.dict("os.environ", {"SWT_NO_BG_LOOP": "1"}):
            self.assertIsNone(render._background_loop())


class TestFreezeQaThresholds(unittest.TestCase):
    def _qa(self, stderr):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "video.mp4"
            path.write_bytes(b"\0" * 200_000)
            info = {"streams": [
                        {"codec_type": "video", "codec_name": "h264",
                         "width": 1080, "height": 1920},
                        {"codec_type": "audio", "codec_name": "aac"}],
                    "format": {"duration": "50"}}
            with mock.patch.object(quality, "probe", return_value=info), \
                    mock.patch.object(quality, "_ffmpeg_stderr",
                                      return_value=stderr) as decode:
                report = quality.qa_video(
                    path, SHORT, [Caption(0, 40, "x", 0)])
            return report, decode

    def test_freeze_over_4s_fails(self):
        stderr = ("mean_volume: -16.0 dB\nmax_volume: -1.0 dB\n"
                  "[freezedetect] lavfi.freezedetect.freeze_duration: 5.0\n")
        report, decode = self._qa(stderr)
        check = [c for c in report["checks"]
                 if c["name"] == "no_frozen_sections"][0]
        self.assertFalse(check["ok"])
        self.assertIn("freezedetect=n=0.001:d=2",
                      " ".join(decode.call_args[0][0]))

    def test_no_freeze_passes(self):
        report, _ = self._qa("mean_volume: -16.0 dB\nmax_volume: -1.0 dB\n")
        check = [c for c in report["checks"]
                 if c["name"] == "no_frozen_sections"][0]
        self.assertTrue(check["ok"])


if __name__ == "__main__":
    unittest.main()
