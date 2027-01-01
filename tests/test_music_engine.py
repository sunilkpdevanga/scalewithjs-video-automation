"""Premium music engine: composition, determinism, levels, seamlessness."""

import hashlib
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

from scalewithtech import music, tts


def _read(path: Path):
    with wave.open(str(path), "rb") as handle:
        frames = handle.readframes(handle.getnframes())
        channels, rate = handle.getnchannels(), handle.getframerate()
    samples = np.frombuffer(frames, dtype=np.int16).astype(np.float64) / 32768
    return samples.reshape(-1, channels), rate


class TestMusicPlan(unittest.TestCase):
    def test_deterministic_and_seed_varied(self):
        a = music.plan_for_seed("short|topic|2027-01-01|s0|core", "short")
        b = music.plan_for_seed("short|topic|2027-01-01|s0|core", "short")
        self.assertEqual(a, b)
        plans = {music.plan_for_seed(f"seed-{i}", "short").to_dict()["key"]
                 + str(music.plan_for_seed(f"seed-{i}", "short").bpm)
                 + music.plan_for_seed(f"seed-{i}", "short").progression
                 for i in range(40)}
        self.assertGreater(len(plans), 8)  # real per-video variation

    def test_format_tempo_energy(self):
        # Lively house tempos: Short drives hardest, long lively-but-calm.
        self.assertEqual(music.SHORT_BPM_RANGE, (132.0, 140.0))
        self.assertEqual(music.LONG_BPM_RANGE, (112.0, 122.0))
        for i in range(30):
            short = music.plan_for_seed(f"s{i}", "short")
            long = music.plan_for_seed(f"s{i}", "long")
            self.assertTrue(132 <= short.bpm <= 140)
            self.assertTrue(112 <= long.bpm <= 122)
            self.assertGreater(short.bpm, long.bpm)

    def test_lively_arrangement(self):
        # Short opens on the lift; long opens on main (no sleepy intro).
        self.assertEqual(music._SEQUENCES["short"][0], 2)
        self.assertEqual(music._SEQUENCES["long"][0], 1)
        self.assertGreaterEqual(music._SEQUENCES["short"].count(2), 4)
        # Bright/driving, not a drone: main loops carry real high-frequency
        # rhythm/arp energy (hats, claps, bright pluck) in both formats.
        for fmt, floor in (("short", 0.010), ("long", 0.007)):
            plan = music.plan_for_seed("preview|lively", fmt)
            for energy in (1, 2):
                loop = music.render_loop(plan, energy)
                hf = float(np.sqrt(np.mean(np.diff(loop.mean(1)) ** 2)))
                self.assertGreater(hf, floor, f"{fmt} energy {energy}")
                rms = float(np.sqrt(np.mean(loop ** 2)))
                self.assertGreater(rms, 0.10, f"{fmt} energy {energy}")


class TestMusicBed(unittest.TestCase):
    def test_duration_stereo_levels_no_clipping(self):
        with tempfile.TemporaryDirectory() as tmp:
            for fmt in ("short", "long"):
                dst = Path(tmp) / f"{fmt}.wav"
                music.synth_music_bed(dst, 12.0, fmt=fmt, seed=f"t|{fmt}",
                                      payoff_at=9.0)
                samples, rate = _read(dst)
                self.assertEqual(rate, 48000)
                self.assertEqual(samples.shape[1], 2)
                self.assertAlmostEqual(len(samples) / rate, 12.0, delta=0.05)
                peak = float(np.max(np.abs(samples)))
                rms = float(np.sqrt(np.mean(samples ** 2)))
                self.assertLessEqual(peak, 0.72)          # ~-3 dBFS ceiling
                self.assertGreater(peak, 0.4)             # actually present
                self.assertTrue(0.05 < rms < 0.25)        # healthy, not hot
                self.assertFalse(np.any(np.abs(samples) >= 0.999))

    def test_same_seed_identical_different_seed_differs(self):
        with tempfile.TemporaryDirectory() as tmp:
            digests = []
            for name, seed in (("a", "same"), ("b", "same"), ("c", "other")):
                dst = Path(tmp) / f"{name}.wav"
                music.synth_music_bed(dst, 6.0, fmt="short", seed=seed)
                digests.append(hashlib.sha256(dst.read_bytes()).hexdigest())
            self.assertEqual(digests[0], digests[1])
            self.assertNotEqual(digests[0], digests[2])

    def test_loop_is_seamless(self):
        plan = music.plan_for_seed("loop", "short")
        for energy in (0, 1, 2, 3):
            loop = music.render_loop(plan, energy)
            # Wrap-around rendering: no click at the boundary — the jump
            # across the seam is no larger than ordinary sample steps.
            seam = float(np.max(np.abs(loop[0] - loop[-1])))
            steps = float(np.percentile(np.abs(np.diff(loop, axis=0)), 99.9))
            self.assertLess(seam, max(steps * 3, 0.05), f"energy {energy}")

    def test_riser_and_outro_present(self):
        with tempfile.TemporaryDirectory() as tmp:
            with_riser = Path(tmp) / "r.wav"
            music.synth_music_bed(with_riser, 16.0, fmt="short", seed="x",
                                  payoff_at=10.0)
            samples, rate = _read(with_riser)
            def rms(a, b):
                seg = samples[int(a * rate):int(b * rate)]
                return float(np.sqrt(np.mean(seg ** 2)))
            # Riser window (8.6-10s) swells vs an earlier equal window.
            self.assertGreater(rms(9.2, 10.0), rms(4.0, 4.8) * 0.9)
            # Outro sting resolves then fades to near silence at the end.
            self.assertGreater(rms(14.6, 15.2), 0.02)
            self.assertLess(rms(15.85, 16.0), 0.02)

    def test_tts_wrapper_and_ducking_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = tts.synth_music_bed(Path(tmp) / "bed.wav", 4.0, fmt="long",
                                      seed="wrap")
            samples, _ = _read(dst)
            self.assertEqual(samples.shape[1], 2)
        graph = tts.build_mix_filter(music=True, sfx=True, duck=True,
                                     fmt="short")
        self.assertIn("sidechaincompress=threshold=0.02:ratio=12", graph)
        self.assertIn("equalizer=f=2600", graph)
        self.assertIn(f"volume={tts.MUSIC_VOLUMES['short']}", graph)
        # User choice: lively bed, still background, narration dominant.
        # Modest bump only — never overpowering (ducking on top of this).
        self.assertEqual(tts.MUSIC_VOLUMES, {"short": 0.12, "long": 0.09})
        self.assertEqual(tts.MUSIC_VOLUME, 0.09)
        self.assertLessEqual(max(tts.MUSIC_VOLUMES.values()), 0.12)


if __name__ == "__main__":
    unittest.main()
