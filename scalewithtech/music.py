"""Premium original music engine (free synthesis only, no samples).

Every video gets a composed stereo bed, not a drone: a seeded chord
progression (Am-F-C-G family and synthwave variants), warm detuned pads,
a driving synth bass line, a bright pluck arpeggio with ping-pong delay,
driving kick/hat/clap rhythm, risers into the payoff and an outro sting
that resolves on the tonic. The house feel is lively neon synthwave
(energetic like the reference Short): Shorts are punchiest (132-140 BPM,
four-on-the-floor kick, 16th-note hats + arpeggio, claps, octave
sparkle); long-form is lively but calm (112-122 BPM, four-on-the-floor
kick at lower gain, 8th-note hats, accented 16th-note arpeggio,
pad-forward). Liveliness comes from tempo/density/brightness, not bed
volume — the mixer still keeps it modest under ducked narration.

Brand consistency with per-video uniqueness: the house sound (minor-key
synthwave palette, same instruments) is fixed, while the video seed picks
the key, progression, tempo and patterns — same seed reproduces the same
track, different videos sound like siblings, not copies.

Seamlessness: music is rendered as 4-bar loops whose delay/reverb tails
wrap around the loop boundary (circular), then loops are sequenced with
an energy arc (intro / main / lift / breakdown) and streamed to disk in
chunks, so a 10-minute long-form bed never needs a huge in-memory array.
The bed is soft-clipped and peak-normalised well below clipping; final
loudness is handled by the mixer's loudnorm + sidechain ducking (tts.py).
"""

from __future__ import annotations

import hashlib
import math
import wave
from dataclasses import dataclass, field
from pathlib import Path

SAMPLE_RATE = 48000

# (name, root offsets in semitones from tonic, chord qualities)
_PROGRESSIONS: tuple[tuple[str, tuple[int, ...], tuple[str, ...]], ...] = (
    ("i-VI-III-VII", (0, -4, 3, -2), ("min", "maj", "maj", "maj")),  # Am F C G
    ("i-VII-VI-VII", (0, -2, -4, -2), ("min", "maj", "maj", "maj")),  # synthwave
    ("i-iv-VI-V", (0, 5, -4, 7), ("min", "min", "maj", "maj")),      # dramatic
    ("VI-III-VII-i", (-4, 3, -2, 0), ("maj", "maj", "maj", "min")),   # lift-first
)
_QUALITIES = {"maj": (0, 4, 7, 14), "min": (0, 3, 7, 14)}
# Tonic choices (MIDI): A, C, D, E, F, G minor family — bass-friendly keys.
_TONICS = (45, 48, 50, 52, 53, 55)
_TONIC_NAMES = {45: "A", 48: "C", 50: "D", 52: "E", 53: "F", 55: "G"}
_ARP_PATTERNS = (
    (0, 1, 2, 3, 2, 1, 2, 3),
    (0, 2, 1, 3, 0, 2, 3, 1),
    (3, 2, 1, 2, 3, 1, 2, 0),
    (0, 1, 3, 2, 0, 3, 1, 2),
)
_BASS_PATTERNS = (
    ((0, 0), (2, 0), (3, 12), (4, 0), (6, 0), (8, 0), (10, 0),
     (11, 12), (12, 0), (14, 7), (15, 12)),
    ((0, 0), (2, 0), (3, 0), (6, 12), (8, 0), (10, 0), (11, 0),
     (14, 10), (15, 12)),
    ((0, 0), (2, 12), (4, 0), (6, 0), (7, 7), (8, 0), (10, 12),
     (12, 0), (14, 0), (15, 7)),
)

# Lively house tempos: Short drives hardest, long stays calm-but-moving.
SHORT_BPM_RANGE = (132.0, 140.0)
LONG_BPM_RANGE = (112.0, 122.0)


@dataclass(frozen=True)
class MusicPlan:
    seed: str
    fmt: str
    tonic_midi: int
    progression: str
    roots: tuple[int, ...]
    qualities: tuple[str, ...]
    bpm: float
    arp_pattern: int
    bass_pattern: int

    @property
    def bar_seconds(self) -> float:
        return 4 * 60.0 / self.bpm

    @property
    def loop_seconds(self) -> float:
        return 4 * self.bar_seconds

    def to_dict(self) -> dict:
        return {
            "seed": self.seed, "format": self.fmt,
            "key": f"{_TONIC_NAMES.get(self.tonic_midi, '?')} minor",
            "progression": self.progression, "bpm": round(self.bpm, 1),
            "arp_pattern": self.arp_pattern,
            "bass_pattern": self.bass_pattern,
        }


def plan_for_seed(seed: str | None, fmt: str = "long") -> MusicPlan:
    seed = seed or "scalewithtech|default"
    digest = hashlib.sha256(f"music|{fmt}|{seed}".encode()).digest()
    name, roots, qualities = _PROGRESSIONS[digest[1] % len(_PROGRESSIONS)]
    if fmt == "short":
        bpm = SHORT_BPM_RANGE[0] + digest[2] % 9    # 132-140, driving
    else:
        bpm = LONG_BPM_RANGE[0] + digest[2] % 11    # 112-122, lively calm
    return MusicPlan(
        seed=seed, fmt=fmt, tonic_midi=_TONICS[digest[0] % len(_TONICS)],
        progression=name, roots=roots, qualities=qualities, bpm=bpm,
        arp_pattern=digest[3] % len(_ARP_PATTERNS),
        bass_pattern=digest[4] % len(_BASS_PATTERNS))


def _freq(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def _add(buf, start: int, signal, gain: float = 1.0, pan: float = 0.0):
    """Add a mono signal into a stereo buffer, wrapping at loop edges."""
    import numpy as np

    n = len(buf)
    if n == 0 or len(signal) == 0:
        return
    left = gain * math.cos((pan + 1) * math.pi / 4)
    right = gain * math.sin((pan + 1) * math.pi / 4)
    idx = (start + np.arange(len(signal))) % n
    np.add.at(buf[:, 0], idx, signal * left)
    np.add.at(buf[:, 1], idx, signal * right)


def _pluck(freq: float, seconds: float, rate: int, bright: float = 1.0):
    import numpy as np

    t = np.arange(int(seconds * rate)) / rate
    # Bright neon pluck: stronger upper harmonics + a short pick transient
    # so the arp sparkles and cuts through as rhythm, not just melody.
    tone = (np.sin(2 * np.pi * freq * t)
            + 0.62 * bright * np.sin(4 * np.pi * freq * t)
            + 0.34 * bright * np.sin(6 * np.pi * freq * t)
            + 0.16 * bright * np.sin(8 * np.pi * freq * t)
            + 0.30 * bright * np.sin(10 * np.pi * freq * t)
            * np.exp(-t * 90))
    return tone * np.exp(-t * (6.0 if seconds < 0.5 else 2.8))


def _kick(rate: int, gain: float = 1.0):
    import numpy as np

    t = np.arange(int(0.24 * rate)) / rate
    phase = 2 * np.pi * (46 * t + 84 * (1 - np.exp(-t * 60)) / 60)
    # Punchier pitch drop + beater click for a driving four-on-the-floor.
    click = 0.35 * np.sin(2 * np.pi * 1800 * t) * np.exp(-t * 220)
    return gain * (np.sin(phase) * np.exp(-t * 15) + click)


def _noise(rate: int, seconds: float, seed: int):
    import numpy as np

    rng = np.random.default_rng(seed)
    return rng.standard_normal(int(seconds * rate))


def _hat(rate: int, open_hat: bool = False):
    import numpy as np

    raw = _noise(rate, 0.18 if open_hat else 0.055, 11)
    bright = np.diff(raw, prepend=0.0)  # crude high-pass
    bright = np.diff(bright, prepend=0.0)  # brighter still: neon sizzle
    t = np.arange(len(bright)) / rate
    # Second difference boosts HF a lot; keep gain low so hats sizzle
    # rather than crackle (peak-normalisation would squash the bed).
    return bright * np.exp(-t * (34 if open_hat else 110)) * 0.22


def _clap(rate: int):
    import numpy as np

    raw = _noise(rate, 0.22, 23)
    band = np.diff(raw, prepend=0.0)
    band = np.convolve(band, np.ones(24) / 24, mode="same")
    t = np.arange(len(band)) / rate
    bursts = sum(np.exp(-np.maximum(t - k * 0.016, 0) * 85)
                 * (t >= k * 0.016) for k in range(4))
    return band * bursts * 2.8


def render_loop(plan: MusicPlan, energy: int = 1):
    """One seamless 4-bar stereo loop. energy: 0 intro, 1 main, 2 lift,
    3 breakdown."""
    import numpy as np

    rate = SAMPLE_RATE
    bar = plan.bar_seconds
    total = int(round(plan.loop_seconds * rate))
    buf = np.zeros((total, 2), dtype=np.float64)
    arp_bus = np.zeros((total, 2), dtype=np.float64)
    short = plan.fmt == "short"
    step = bar / 16  # 16th note

    for bar_i, (offset, quality) in enumerate(zip(plan.roots, plan.qualities)):
        root = plan.tonic_midi + offset
        tones = [root + 12 + iv for iv in _QUALITIES[quality]]
        bar_start = int(bar_i * bar * rate)

        # --- Pad: detuned harmonic stack, breathing envelope per bar ---
        pad_len = int(bar * rate)
        t = np.arange(pad_len) / rate
        env = np.minimum(1.0, np.minimum(t / (0.22 * bar),
                                         (bar - t) / (0.22 * bar)))
        env = env ** 1.5
        # Pad steps back a touch so bass/arp/drums carry the energy.
        pad_gain = 0.072 if short else 0.092
        if energy == 3:
            pad_gain *= 1.25
        for tone in tones:
            for detune, pan in ((-7, -0.55), (7, 0.55)):
                f = _freq(tone) * 2 ** (detune / 1200)
                sig = (np.sin(2 * np.pi * f * t)
                       + 0.40 * np.sin(4 * np.pi * f * t)
                       + 0.16 * np.sin(6 * np.pi * f * t)) * env
                _add(buf, bar_start, sig, pad_gain / len(tones), pan)
        # Sub root under the pad.
        sub = np.sin(2 * np.pi * _freq(root - 12) * t) * env
        _add(buf, bar_start, sub, 0.05)

        # --- Bass line: driving, syncopated octave hops in both formats
        # (long keeps the full pattern now, just softer/rounder). ---
        if energy != 3:
            pattern = _BASS_PATTERNS[plan.bass_pattern]
            for step_i, octave in pattern:
                start = bar_start + int(step_i * step * rate)
                dur = step * (1.7 if short else 2.6)
                bt = np.arange(int(dur * rate)) / rate
                f = _freq(root - 12 + octave)
                sig = (np.sin(2 * np.pi * f * bt)
                       + 0.55 * np.sin(4 * np.pi * f * bt)
                       + 0.22 * np.sin(6 * np.pi * f * bt)) \
                    * np.exp(-bt * 6.5) * np.minimum(1, bt / 0.006)
                _add(buf, start, sig, 0.24 if short else 0.20)

        # --- Bright pluck arpeggio (own bus for ping-pong delay).
        # 16ths in both formats; long accents downbeats and ghosts the
        # off-16ths so it stays lively without getting frantic. ---
        if energy != 0:
            pattern = _ARP_PATTERNS[plan.arp_pattern]
            steps = 16
            if energy == 3:
                steps //= 2
            pool = tones + [tones[0] + 12, tones[2] + 12]
            for s in range(steps):
                idx = pattern[(s + bar_i * 3) % len(pattern)]
                midi = pool[idx % len(pool)]
                if energy == 2 and s % 4 == 2:
                    midi += 12  # octave sparkle on the lift
                start = bar_start + int(s * (bar / steps) * rate)
                sig = _pluck(_freq(midi), 0.34 if short else 0.5, rate,
                             bright=1.35 if short else 1.2)
                pan = -0.65 if s % 2 == 0 else 0.65
                gain = 0.14 if short else 0.115
                if not short and steps == 16 and s % 2 == 1:
                    gain *= 0.55  # ghosted off-16ths (calm long-form)
                if energy == 2:
                    gain *= 1.12
                _add(arp_bus, start, sig, gain, pan)

        # --- Lead sparkle motif: lift loops, plus a softer answer phrase
        # on main loops so the hook keeps moving. ---
        if (energy == 2 and bar_i in (1, 3)) or (energy == 1 and bar_i == 3):
            scale = (0, 3, 7, 10, 12, 15)
            motif = (4, 3, 2, 3) if bar_i == 1 else (2, 3, 4, 5)
            for k, deg in enumerate(motif):
                midi = plan.tonic_midi + 24 + scale[deg % len(scale)]
                start = bar_start + int(k * bar / 4 * rate)
                _add(arp_bus, start, _pluck(_freq(midi), 0.7, rate, 1.0),
                     0.09 if energy == 2 else 0.065,
                     0.25 if k % 2 else -0.25)

        # --- Rhythm: driving in both formats. Short = four-on-the-floor
        # + claps + 16th hats; long = four-on-the-floor (softer) + claps
        # + 8th hats. Breakdown keeps a sparse pulse, never dead air. ---
        if energy == 3:
            for s in (0, 8):
                _add(buf, bar_start + int(s * step * rate),
                     _kick(rate), 0.34 if short else 0.28)
            for s in (2, 6, 10, 14):
                _add(buf, bar_start + int(s * step * rate),
                     _hat(rate), 0.045, 0.3 if s % 4 else -0.3)
        else:
            kick_steps = (0, 8) if energy == 0 else (0, 4, 8, 12)
            for s in kick_steps:
                _add(buf, bar_start + int(s * step * rate),
                     _kick(rate), 0.62 if short else 0.48)
            if energy >= 1:
                for s in (4, 12):
                    _add(buf, bar_start + int(s * step * rate),
                         _clap(rate), 0.20 if short else 0.14)
                if energy == 2 and bar_i == 3:  # fill into next loop
                    for s in (14, 15):
                        _add(buf, bar_start + int(s * step * rate),
                             _clap(rate), 0.11 if short else 0.08)
            if energy > 0:
                hat_steps = range(16) if short else range(0, 16, 2)
                for s in hat_steps:
                    if s % 4 == 2:
                        accent = 0.095 if short else 0.08  # offbeat lift
                    elif s % 2 == 0:
                        accent = 0.055
                    else:
                        accent = 0.032  # ghosted 16ths (Short only)
                    if energy == 2:
                        accent *= 1.15
                    _add(buf, bar_start + int(s * step * rate),
                         _hat(rate, open_hat=(s == 14 and energy >= 1)),
                         accent, 0.3 if s % 4 else -0.3)

    # Ping-pong delay on the arp bus, wrapped for a seamless loop:
    # dotted-eighth taps bouncing between channels, low-passed by a
    # short moving average.
    delay = int(0.75 * 60 / plan.bpm * rate)
    wet = np.zeros_like(arp_bus)
    src = arp_bus
    for tap, gain in ((1, 0.38), (2, 0.22), (3, 0.12)):
        rolled = np.roll(src[:, ::-1], delay * tap, axis=0)  # swap L/R
        wet += rolled * gain
    kernel = np.ones(48) / 48
    for ch in (0, 1):
        wet[:, ch] = np.convolve(
            np.concatenate([wet[-47:, ch], wet[:, ch]]), kernel,
            mode="valid")[:total]
    buf += arp_bus + wet
    return buf


# Energy arc across successive 4-bar loops. Short opens on the lift (hook
# energy from frame one); long opens on main — lively immediately, calm
# breakdowns still give the narration breathing room.
_SEQUENCES = {
    "short": (2, 1, 2, 2, 1, 2, 2, 2),
    "long": (1, 1, 2, 3, 1, 2, 1, 3, 1, 2, 2, 3),
}


def _riser(plan: MusicPlan, seconds: float):
    import numpy as np

    rate = SAMPLE_RATE
    t = np.arange(int(seconds * rate)) / rate
    sweep = np.sin(2 * np.pi * _freq(plan.tonic_midi + 12)
                   * (t + 1.3 * t * t / seconds))
    octave = np.sin(2 * np.pi * _freq(plan.tonic_midi + 24)
                    * (t + 1.3 * t * t / seconds))
    noise = np.diff(_noise(rate, seconds, 37), prepend=0.0)
    noise = np.convolve(noise, np.ones(32) / 32, mode="same")
    env = (t / seconds) ** 1.7
    mono = (0.20 * sweep + 0.10 * octave + 0.65 * noise) * env
    stereo = np.column_stack([mono, mono])
    # Accelerating arp ticks climbing to the payoff (neon countdown feel).
    ticks = 8
    for k in range(ticks):
        at = seconds * (k / ticks) ** 1.35
        midi = plan.tonic_midi + 24 + (0, 3, 7, 10, 12, 15, 19, 24)[k]
        _add(stereo, int(at * rate),
             _pluck(_freq(midi), 0.22, rate, bright=1.3),
             0.05 + 0.012 * k, -0.5 + k / (ticks - 1))
    return stereo


def _outro_sting(plan: MusicPlan, seconds: float):
    import numpy as np

    rate = SAMPLE_RATE
    total = int(seconds * rate)
    buf = np.zeros((total, 2), dtype=np.float64)
    tones = [plan.tonic_midi + 12 + iv for iv in _QUALITIES["min"]]
    for k, midi in enumerate(tones + [plan.tonic_midi + 24]):
        start = int(k * 0.11 * rate)
        _add(buf, start, _pluck(_freq(midi), seconds, rate, 1.1),
             0.18, -0.4 + 0.2 * k)
    t = np.arange(total) / rate
    sub = np.sin(2 * np.pi * _freq(plan.tonic_midi - 12) * t) \
        * np.exp(-t * 2.6)
    buf[:, 0] += sub * 0.20
    buf[:, 1] += sub * 0.20
    return buf


def synth_music_bed(dst: Path, seconds: float, fmt: str = "long",
                    seed: str | None = None,
                    payoff_at: float | None = None) -> Path:
    """Stream a composed stereo bed of ``seconds`` to a 16-bit WAV."""
    import numpy as np

    plan = plan_for_seed(seed, fmt)
    rate = SAMPLE_RATE
    total = max(int(round(seconds * rate)), rate)
    loops = {e: render_loop(plan, e) for e in (0, 1, 2, 3)}
    # Soft-clip then peak-normalise across variants: no clipping, with
    # headroom for riser/sting stacking; mixer volume + ducking sets the
    # final level under narration.
    peak = max(float(np.max(np.abs(np.tanh(v * 1.15)))) for v in loops.values())
    master = 0.55 / peak if peak else 1.0
    loops = {e: np.tanh(v * 1.15) * master for e, v in loops.items()}
    sequence = _SEQUENCES.get(fmt, _SEQUENCES["long"])
    loop_len = len(loops[1])

    # Main riser into the payoff, plus a softer mid riser on longer beds
    # so energy keeps renewing instead of one swell per video.
    payoff = payoff_at if payoff_at is not None else seconds * 0.72
    riser_seconds = 1.8 if fmt == "short" else 1.6
    risers = [(int(max(0.0, payoff - riser_seconds) * rate),
               _riser(plan, riser_seconds) * master * 0.85)]
    if seconds >= 24 and payoff > seconds * 0.55:
        mid_at = seconds * 0.38
        risers.append((int(max(0.0, mid_at - 1.2) * rate),
                       _riser(plan, 1.2) * master * 0.55))
    sting_seconds = min(1.6, seconds * 0.25)
    sting = _outro_sting(plan, sting_seconds) * master * 0.8
    sting_start = total - len(sting)

    dst.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    loop_i = 0
    with wave.open(str(dst), "wb") as handle:
        handle.setnchannels(2)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        while written < total:
            chunk = loops[sequence[loop_i % len(sequence)]].copy()
            loop_i += 1
            take = min(loop_len, total - written)
            chunk = chunk[:take]
            pos = written
            # Risers (payoff + optional mid).
            for riser_start, riser in risers:
                lo = max(pos, riser_start)
                hi = min(pos + take, riser_start + len(riser))
                if hi > lo:
                    chunk[lo - pos:hi - pos] += riser[lo - riser_start:
                                                      hi - riser_start]
            # Outro: bed ducks away, sting resolves on the tonic.
            lo = max(pos, sting_start)
            hi = min(pos + take, total)
            if hi > lo:
                seg = slice(lo - pos, hi - pos)
                fade = np.linspace(1.0, 0.18, hi - lo)[:, None]
                chunk[seg] = chunk[seg] * fade + sting[lo - sting_start:
                                                       hi - sting_start]
            # Gentle head/tail fades (hook keeps its energy: 80ms only).
            head = min(int(0.08 * rate), take) if pos == 0 else 0
            if head:
                chunk[:head] *= np.linspace(0, 1, head)[:, None]
            tail_start = total - int(0.18 * rate)
            lo = max(pos, tail_start)
            if pos + take > lo:
                n = pos + take - lo
                chunk[lo - pos:] *= np.linspace(1, 0, n)[:, None]
            pcm = (np.clip(chunk, -0.98, 0.98) * 32767).astype(np.int16)
            handle.writeframes(pcm.tobytes())
            written += take
    return dst
