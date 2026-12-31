"""Manual voice audition support (user: generated Eric != liked Muse
"C" deep-warm preview voice; exact preview voice has no GitHub API, so
audition closest free edge-tts voices). Default remains Eric.
"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scalewithtech import cli, tts
from scalewithtech.models import Scene

ROOT = Path(__file__).resolve().parents[1]
CHOICES = ("eric", "andrew", "brian", "guy", "christopher")


def pitch_hz(profile):
    return int(profile.pitch.replace("Hz", ""))


class TestAuditionProfiles(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {}, clear=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("SWT_VOICE", None)

    def test_all_candidates_both_formats_deep_warm_pitch(self):
        self.assertEqual(tuple(tts.AUDITION_VOICES), CHOICES)
        for choice in CHOICES:
            for fmt in ("short", "long"):
                profile = tts.voice_profile(fmt, choice)
                self.assertEqual(profile.choice, choice)
                self.assertEqual(profile.voice, tts.AUDITION_VOICES[choice])
                self.assertTrue(profile.voice.endswith("Neural"))
                # Deep-warm tuning band required by the user brief.
                self.assertGreaterEqual(pitch_hz(profile), -6, (choice, fmt))
                self.assertLessEqual(pitch_hz(profile), -4, (choice, fmt))
            short = tts.voice_profile("short", choice)
            long = tts.voice_profile("long", choice)
            # Shorts brisk (BrainBite), long calm — for every candidate.
            self.assertGreaterEqual(int(short.rate.strip("%+")), 10, choice)
            self.assertLessEqual(int(long.rate.strip("%+")), 3, choice)
            self.assertEqual(short.volume, "+3%")
            self.assertEqual(long.volume, "+2%")

    def test_default_is_kokoro_blend(self):
        self.assertEqual(tts.DEFAULT_VOICE_CHOICE, "kokoro")
        for fmt in ("short", "long"):
            self.assertEqual(tts.voice_profile(fmt).voice,
                             "kokoro:am_onyx60+am_michael40")
            self.assertEqual(tts.voice_profile(fmt, "").choice, "kokoro")
            self.assertEqual(
                tts.voice_profile(fmt, "en-US-EricNeural").choice, "eric")

    def test_full_names_and_case_normalised(self):
        self.assertEqual(
            tts.voice_profile("short", "en-US-AndrewNeural").choice,
            "andrew")
        self.assertEqual(tts.voice_profile("long", "BRIAN").choice, "brian")
        self.assertEqual(
            tts.voice_profile("short", "ChristopherNeural").choice,
            "christopher")
        self.assertIsNone(tts.normalize_voice_choice("ryan"))
        self.assertIsNone(tts.normalize_voice_choice(None))

    def test_env_override_and_cli_precedence(self):
        with mock.patch.dict(os.environ, {"SWT_VOICE": "brian"}):
            self.assertEqual(tts.voice_profile("short").choice, "brian")
            self.assertEqual(tts.voice_profile("long").voice,
                             "en-US-BrianNeural")
            # Explicit choice beats env, including forcing eric.
            self.assertEqual(tts.voice_profile("short", "eric").choice,
                             "eric")
            self.assertEqual(tts.voice_profile("short", "guy").choice,
                             "guy")

    def test_unknown_voice_fails_fast_custom_neural_kept(self):
        with self.assertRaises(ValueError):
            tts.voice_profile("short", "deepwarm")
        with mock.patch.dict(os.environ, {"SWT_VOICE": "nope"}):
            with self.assertRaises(ValueError):
                tts.voice_profile("long")
        custom = tts.voice_profile("short", "en-GB-RyanNeural")
        self.assertEqual(custom.voice, "en-GB-RyanNeural")
        self.assertEqual(custom.choice, "custom")
        self.assertEqual(custom.pitch, "-4Hz")

    def test_cli_voice_flag_default_none_for_env(self):
        parser = cli.build_parser()
        args = parser.parse_args(["short"])
        self.assertIsNone(args.voice)  # env/default resolution in tts
        args = parser.parse_args(["long", "--voice", "andrew"])
        self.assertEqual(args.voice, "andrew")
        with mock.patch.dict(os.environ, {"SWT_VOICE": "guy"}):
            self.assertEqual(tts.voice_profile("long", args.voice).choice,
                             "andrew")

    def test_synthesize_scenes_passes_audition_pitch_volume(self):
        seen = {}

        def fake_scene(text, dst, voice, rate, silent=False,
                       skip_edge=False, edge_dead=None, pitch=None,
                       volume=None, **kwargs):
            seen.update(voice=voice, rate=rate, pitch=pitch, volume=volume)
            dst.write_bytes(b"wav")
            return "edge-tts"

        scenes = [Scene(kind="point", heading="H", narration="Hello.")]
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(tts, "synthesize_scene", fake_scene), \
                mock.patch.object(tts, "probe_duration", return_value=1.0):
            tts.synthesize_scenes(scenes, Path(tmp), "short", voice="brian")
        self.assertEqual(seen, {"voice": "en-US-BrianNeural",
                                "rate": "+10%", "pitch": "-6Hz",
                                "volume": "+3%"})


class TestWorkflowVoiceChoice(unittest.TestCase):
    def test_both_workflows_offer_voice_audition(self):
        for name in ("shorts.yml", "long-form.yml"):
            text = (ROOT / ".github" / "workflows" / name).read_text(
                encoding="utf-8")
            self.assertIn("      voice:\n", text, name)
            self.assertIn(
                "options: [kokoro, eric, andrew, brian, guy, christopher]",
                text, name)
            self.assertIn("default: kokoro", text, name)
            # Scheduled runs (no inputs) must default to kokoro.
            self.assertIn("SWT_VOICE: ${{ inputs.voice || 'kokoro' }}",
                          text, name)
            self.assertIn("voice_choice", text, name)


if __name__ == "__main__":
    unittest.main()
