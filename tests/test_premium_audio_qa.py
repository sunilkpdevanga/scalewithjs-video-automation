"""Premium narration/audio + QA gates (Worker C).

No network: edge-tts is never called; ffmpeg synthesis is local and
skipped when ffmpeg is unavailable.
"""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scalewithtech import quality, tts
from scalewithtech.captions import Caption
from scalewithtech.config import DEFAULT_VOICE, LONG, SHORT
from scalewithtech.models import Scene

HAS_FFMPEG = shutil.which("ffmpeg") is not None


def check_named(report, name):
    return next(c for c in report["checks"] if c["name"] == name)


def good_long_scenes():
    return [
        Scene(kind="hook", heading="Closures",
              narration="Stop. This one closure bug breaks 3 production "
                        "features, and most developers write it weekly."),
        Scene(kind="point", heading="Capture",
              narration="A closure captures the variable itself, not a "
                        "snapshot of its value at creation time.",
              bullets=("Captures the variable", "Reads the latest value")),
        Scene(kind="code", heading="Code", language="javascript",
              code="function counter() {\n  let n = 0;\n"
                   "  return () => ++n;\n}",
              narration="Watch the counter keep its own private count "
                        "between calls, with no global state anywhere."),
        Scene(kind="pitfall", heading="Trap",
              narration="The trap is sharing one loop variable across "
                        "every callback you register inside the loop."),
        Scene(kind="cta", heading="Recap",
              narration="Try rebuilding the counter from memory today, "
                        "then break it on purpose and observe the result. "
                        "Thank you, precious viewers. Comment 1 for "
                        "capture, 2 for latest value, or 3 for the trap. "
                        "Subscribe on YouTube. scalewithtech.pages.dev. "
                        "Instagram: scalewithtech.daily."),
    ]


class TestVoiceProfiles(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict("os.environ", {}, clear=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        import os
        os.environ.pop("SWT_VOICE", None)

    def test_house_voice_is_preview_c_echo(self):
        # User-chosen preview C: pure Kokoro am_echo, exactly same
        # voice both formats; Short brisk, long calm.
        short = tts.voice_profile("short")
        long = tts.voice_profile("long")
        self.assertEqual(DEFAULT_VOICE, "kokoro:am_echo")
        self.assertEqual(short.voice, DEFAULT_VOICE)
        self.assertEqual(long.voice, DEFAULT_VOICE)
        self.assertEqual((short.rate, short.pitch, short.volume),
                         ("-6%", "-4Hz", "+3%"))  # Kokoro speed 0.94
        self.assertEqual((long.rate, long.pitch, long.volume),
                         ("-4%", "-4Hz", "+2%"))  # Kokoro speed 0.96
        self.assertEqual(short.choice, "kokoro")
        self.assertEqual(long.choice, "kokoro")

    def test_config_default_resolves_to_house_voice(self):
        # CLI passes the config default when the user chose nothing.
        self.assertEqual(tts.resolve_voice("short", DEFAULT_VOICE),
                         DEFAULT_VOICE)
        self.assertEqual(tts.resolve_voice("long", None), DEFAULT_VOICE)
        # Explicit Eric still honoured as an audition choice.
        self.assertEqual(tts.resolve_voice("short", "en-US-EricNeural"),
                         "en-US-EricNeural")

    def test_explicit_voice_kept_with_subtle_prosody(self):
        profile = tts.voice_profile("short", "en-GB-RyanNeural")
        self.assertEqual(profile.voice, "en-GB-RyanNeural")
        self.assertEqual(profile.rate, tts.VOICE_PROFILES["short"].rate)


class TestNarrationPrep(unittest.TestCase):
    def test_emphasis_markers_become_pauses(self):
        spoken = tts.prepare_narration("This is **never** safe. [pause] Wait!")
        self.assertIn("— never —", spoken)
        self.assertIn("...", spoken)
        self.assertNotIn("*", spoken)
        self.assertNotIn("[pause]", spoken)

    def test_tech_pronunciation(self):
        spoken = tts.prepare_narration(
            "Node.js calls the API, parses JSON in 100ms, and useEffect "
            "reads fetchUserData from PostgreSQL.")
        for expected in ("Node J S", "A P I", "jay-son", "100 milliseconds",
                         "use effect", "fetch User Data", "Postgres Q L"):
            self.assertIn(expected, spoken)

    def test_brand_names_not_split(self):
        spoken = tts.prepare_narration(
            "ScaleWithTech teaches JavaScript and TypeScript.")
        self.assertIn("Scale With Tech", spoken)
        self.assertIn("JavaScript", spoken)
        self.assertIn("TypeScript", spoken)

    def test_code_symbols_spoken(self):
        spoken = tts.prepare_narration("a?.b ?? c === d && e")
        self.assertIn("optional chaining", spoken)
        self.assertIn("nullish coalescing", spoken)
        self.assertIn("strictly equals", spoken)


class TestDuckingGraph(unittest.TestCase):
    def test_sidechain_ducking_graph(self):
        graph = tts.build_mix_filter(music=True, sfx=True, duck=True)
        self.assertIn("asplit=2[voice][sidechain]", graph)
        self.assertIn("[music][sidechain]sidechaincompress=", graph)
        self.assertIn("threshold=0.02", graph)
        self.assertIn("release=350", graph)
        self.assertIn("[2:a]", graph)  # SFX stem is the third input
        self.assertIn("amix=inputs=3", graph)
        self.assertIn("loudnorm=I=-14", graph)

    def test_plain_graphs(self):
        no_duck = tts.build_mix_filter(music=True, sfx=False, duck=False)
        self.assertNotIn("sidechaincompress", no_duck)
        self.assertIn("amix=inputs=2", no_duck)
        voice_only = tts.build_mix_filter(music=False, sfx=False)
        self.assertNotIn("amix", voice_only)
        self.assertIn("loudnorm", voice_only)


class TestSfx(unittest.TestCase):
    def test_plan_events_from_scene_timings(self):
        scenes = good_long_scenes()
        durations = [5.0, 8.0, 9.0, 7.0, 6.0]
        events = tts.plan_sfx_events(scenes, durations)
        kinds = [e.kind for e in events]
        self.assertIn("impact", kinds)
        self.assertIn("whoosh", kinds)   # transitions
        self.assertIn("pop", kinds)      # bullet/code reveals
        self.assertIn("riser", kinds)    # into the pitfall payoff
        self.assertEqual(events, sorted(events, key=lambda e: e.at))
        self.assertLessEqual(len(events), tts.MAX_SFX_EVENTS)
        total = sum(durations) + tts.SCENE_GAP_SECONDS * len(durations)
        self.assertTrue(all(0 <= e.at <= total for e in events))

    def test_sfx_commands_are_synthesized(self):
        for kind in ("whoosh", "pop", "riser", "impact"):
            cmd = tts.sfx_command(kind, Path("/tmp/x.wav"))
            joined = " ".join(cmd)
            self.assertEqual(cmd[0], "ffmpeg")
            self.assertIn("lavfi", joined)
            self.assertTrue("anoisesrc" in joined or "aevalsrc" in joined)
        with self.assertRaises(ValueError):
            tts.sfx_command("airhorn", Path("/tmp/x.wav"))

    def test_sfx_track_fail_soft(self):
        events = [tts.SfxEvent(0.1, "whoosh")]
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(tts, "synth_sfx",
                                  side_effect=RuntimeError("no ffmpeg")):
            result = tts.build_sfx_track(events, Path(tmp) / "sfx.wav", 5.0)
        self.assertIsNone(result)
        self.assertIsNone(tts.build_sfx_track([], Path("/tmp/x.wav"), 5.0))

    @unittest.skipUnless(HAS_FFMPEG, "ffmpeg required")
    def test_sfx_track_and_ducked_mix_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            voice = tmp / "voice.wav"
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                 "sine=frequency=220:duration=3:sample_rate=48000",
                 str(voice)], check=True)
            events = [tts.SfxEvent(0.03, "impact"),
                      tts.SfxEvent(1.0, "whoosh"),
                      tts.SfxEvent(2.0, "pop")]
            stem = tts.build_sfx_track(events, tmp / "sfx-track.wav", 3.0)
            self.assertIsNotNone(stem)
            self.assertGreater(tts.probe_duration(stem), 3.0)
            out = tts.mix_final_audio(voice, tmp / "final.wav", music=True,
                                      fmt="short", sfx_events=events)
            self.assertTrue(out.exists())
            self.assertAlmostEqual(tts.probe_duration(out), 3.0, delta=0.3)

    @unittest.skipUnless(HAS_FFMPEG, "ffmpeg required")
    def test_mix_survives_sfx_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            voice = tmp / "voice.wav"
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                 "sine=frequency=220:duration=2:sample_rate=48000",
                 str(voice)], check=True)
            with mock.patch.object(tts, "synth_sfx",
                                   side_effect=RuntimeError("boom")):
                out = tts.mix_final_audio(
                    voice, tmp / "final.wav", music=True, fmt="long",
                    sfx_events=[tts.SfxEvent(0.5, "whoosh")])
            self.assertTrue(out.exists())


class TestContentQaGates(unittest.TestCase):
    def test_filler_script_fails(self):
        text = ("In today's fast-paced world, we delve into JavaScript. "
                "Without further ado, let's unlock the power of closures "
                "when it comes to modern development.")
        report = quality.qa_script_content(script_text=text, fmt="short")
        self.assertFalse(report["passed"])
        self.assertFalse(check_named(report, "no_generic_filler")["ok"])

    def test_two_soft_fillers_fail_one_warns(self):
        two = ("When it comes to closures, this plays a crucial role in "
               "your code and it breaks 2 things in production today.")
        report = quality.qa_script_content(script_text=two, fmt="short")
        self.assertFalse(check_named(report, "no_generic_filler")["ok"])

    def test_repeated_sentences_fail(self):
        sentence = "Closures capture variables from the surrounding scope."
        scenes = [Scene(kind="hook", heading="H",
                        narration="Stop. This bug breaks 3 features."),
                  Scene(kind="point", heading="P",
                        narration=sentence + " " + sentence),
                  Scene(kind="point", heading="P2",
                        narration=sentence + " Now watch it happen live.")]
        report = quality.qa_script_content(scenes=scenes, fmt="short")
        self.assertFalse(check_named(report, "no_repeated_sentences")["ok"])
        # Raw text: same sentence three times also fails.
        report = quality.qa_script_content(
            script_text=" ".join([sentence] * 3), fmt="short")
        self.assertFalse(check_named(report, "no_repeated_sentences")["ok"])

    def test_recap_restatement_is_not_a_repeat(self):
        point = "Closures capture variables from the surrounding scope."
        scenes = [Scene(kind="hook", heading="H",
                        narration="Stop. This bug breaks 3 features."),
                  Scene(kind="point", heading="P", narration=point),
                  Scene(kind="recap", heading="R", narration=point)]
        report = quality.qa_script_content(scenes=scenes, fmt="short")
        self.assertTrue(check_named(report, "no_repeated_sentences")["ok"])

    def test_truncated_bullet_fails(self):
        scenes = good_long_scenes()
        scenes[1] = Scene(kind="point", heading="Capture",
                          narration=scenes[1].narration,
                          bullets=("Captures the variable and keeps it "
                                   "alive for as long as...",))
        report = quality.qa_script_content(scenes=scenes, fmt="long",
                                           technical=True)
        self.assertFalse(check_named(report, "no_truncated_bullets")["ok"])

    def test_missing_code_in_technical_long_fails(self):
        scenes = [s for s in good_long_scenes()
                  if s.kind not in ("code", "diagram", "point")]
        report = quality.qa_script_content(scenes=scenes, fmt="long",
                                           technical=True)
        self.assertFalse(
            check_named(report, "relevant_code_or_visual")["ok"])
        # Non-technical long-form is not required to show code.
        report = quality.qa_script_content(scenes=scenes, fmt="long",
                                           technical=False)
        self.assertNotIn("relevant_code_or_visual",
                         [c["name"] for c in report["checks"]])

    def test_weak_or_missing_hook_fails(self):
        weak = [Scene(kind="hook", heading="H",
                      narration="Welcome to this video about JavaScript "
                                "and some things we will look at together."),
                Scene(kind="point", heading="P",
                      narration="Closures capture variables from scope.")]
        report = quality.qa_script_content(scenes=weak, fmt="short")
        self.assertFalse(check_named(report, "strong_hook")["ok"])
        no_hook = [Scene(kind="point", heading="P",
                         narration="Stop. This bug breaks 3 features.")]
        report = quality.qa_script_content(scenes=no_hook, fmt="short")
        self.assertFalse(check_named(report, "strong_hook")["ok"])
        empty = quality.qa_script_content(scenes=[], fmt="short")
        self.assertFalse(check_named(empty, "strong_hook")["ok"])

    def test_good_script_passes(self):
        report = quality.qa_script_content(
            scenes=good_long_scenes(), fmt="long", technical=True)
        self.assertTrue(report["passed"],
                        [c for c in report["checks"] if not c["ok"]])


class TestDurationAndVoiceGates(unittest.TestCase):
    def test_short_duration_targets(self):
        # Tight 42-55 target, 55-60 warns, >=60 hard-fails, no 50 floor.
        self.assertTrue(quality.duration_check(42, SHORT)["ok"])
        self.assertTrue(quality.duration_check(44.27, SHORT)["ok"])
        self.assertTrue(quality.duration_check(49.9, SHORT)["ok"])
        self.assertTrue(quality.duration_check(54, SHORT)["ok"])
        self.assertTrue(quality.duration_check(55, SHORT)["ok"])
        warn = quality.duration_check(58, SHORT)
        self.assertTrue(warn["ok"])
        self.assertEqual(warn.get("level"), "warn")
        self.assertTrue(quality.duration_check(59, SHORT)["ok"])
        self.assertFalse(quality.duration_check(60, SHORT)["ok"])
        self.assertFalse(quality.duration_check(60.5, SHORT)["ok"])
        self.assertTrue(quality.duration_check(41.9, SHORT)["ok"])
        self.assertFalse(quality.duration_check(34.9, SHORT)["ok"])

    def test_long_duration_targets(self):
        self.assertTrue(quality.duration_check(360, LONG)["ok"])
        self.assertFalse(quality.duration_check(299, LONG)["ok"])
        self.assertTrue(quality.duration_check(450, LONG)["ok"])
        self.assertFalse(quality.duration_check(451, LONG)["ok"])

    def test_voice_engine_publish_gate(self):
        self.assertTrue(quality.voice_engine_check(
            "edge-tts", publishing=True)["ok"])
        self.assertTrue(quality.voice_engine_check(
            "kokoro", publishing=True)["ok"])
        for engine in ("espeak-ng", "silent", "silent-fallback",
                       "edge-tts+espeak-ng", None):
            self.assertFalse(quality.voice_engine_check(
                engine, publishing=True)["ok"], engine)
        # Local render with a fallback voice warns but does not fail.
        local = quality.voice_engine_check("espeak-ng", publishing=False)
        self.assertTrue(local["ok"])
        self.assertEqual(local.get("level"), "warn")
        self.assertIsNone(quality.voice_engine_check(None, publishing=False))


class TestVideoQaIntegration(unittest.TestCase):
    def _qa(self, duration="54", stderr="mean_volume: -16.0 dB\n"
                                        "max_volume: -1.0 dB\n", **kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "video.mp4"
            path.write_bytes(b"\0" * 200_000)
            info = {"streams": [
                        {"codec_type": "video", "codec_name": "h264",
                         "width": 2160, "height": 3840,
                         "avg_frame_rate": "30/1"},
                        {"codec_type": "audio", "codec_name": "aac"}],
                    "format": {"duration": duration}}
            with mock.patch.object(quality, "probe", return_value=info), \
                    mock.patch.object(quality, "_ffmpeg_stderr",
                                      return_value=stderr) as decode:
                report = quality.qa_video(
                    path, SHORT, [Caption(0, 40, "x", 0)], **kwargs)
            return report, decode

    def test_single_decode_with_freeze_and_black_detect(self):
        report, decode = self._qa()
        self.assertTrue(report["passed"],
                        [c for c in report["checks"] if not c["ok"]])
        self.assertEqual(decode.call_count, 1)
        args = " ".join(decode.call_args[0][0])
        self.assertIn("scale=320:-2", args)
        self.assertIn("blackdetect", args)
        self.assertIn("freezedetect", args)
        self.assertIn("volumedetect", args)
        # Caption coverage gate retained.
        self.assertTrue(check_named(report, "caption_coverage")["ok"])

    def test_frozen_section_fails(self):
        stderr = ("mean_volume: -16.0 dB\nmax_volume: -1.0 dB\n"
                  "[freezedetect] lavfi.freezedetect.freeze_duration: 45.0\n")
        report, _ = self._qa(stderr=stderr)
        self.assertFalse(check_named(report, "no_frozen_sections")["ok"])
        self.assertFalse(report["passed"])

    def test_short_over_60_fails_and_espeak_publish_fails(self):
        report, _ = self._qa(duration="65", voice_engine="espeak-ng",
                             publishing=True)
        self.assertFalse(check_named(report, "duration")["ok"])
        self.assertFalse(check_named(report, "voice_engine")["ok"])
        self.assertFalse(report["passed"])

    def test_freeze_to_eof_parsed_from_open_start(self):
        # freezedetect emits no freeze_duration when the freeze runs to
        # the end of the video; the open freeze_start must be closed
        # against the total duration.
        stderr = "lavfi.freezedetect.freeze_start: 5\n"
        self.assertEqual(
            quality.parse_freeze_durations(stderr, total_duration=50.0),
            [45.0])
        closed = ("freeze_start: 5\nfreeze_end: 17\nfreeze_duration: 12\n")
        self.assertEqual(
            quality.parse_freeze_durations(closed, total_duration=50.0),
            [12.0])

    def test_script_content_wired_into_video_qa(self):
        report, _ = self._qa(
            script_text="In today's fast-paced world we delve into code.")
        self.assertFalse(check_named(report, "no_generic_filler")["ok"])
        self.assertFalse(report["passed"])


if __name__ == "__main__":
    unittest.main()


class TestBrainBiteCaptions(unittest.TestCase):
    def test_short_captions_large_bold(self):
        # BrainBite reference: large bold captions, current word highlighted.
        from scalewithtech import visuals
        from scalewithtech.config import FORMATS
        lay = visuals.caption_layout(
            FORMATS["short"], "Number three breaks production", 1.0)
        self.assertGreaterEqual(lay["font_size"], 60)
