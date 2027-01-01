"""Kokoro-82M house voice: pure ``am_echo``, free and offline.

User chose preview C (final-C-echo-088.mp3) on 2027-01-01 for BOTH
Short and Long, exactly the same voice: pure Kokoro ``am_echo``
(no blend), auditioned at speed 0.88 = 167 wpm, F0 ~111Hz.
Apache-2.0 code+weights, ONNX int8 model, CPU synthesis on GitHub
runners. Calibration measured 2027-01-01 after Short run 16 (CDN,
118 words at speed 0.82 rendered 78.53s, QA fail): the 47-word
audition pace (167 wpm at 0.88) does NOT transfer to real scripts --
longer technical words plus ~0.47s padding per separate segment
call. Breath groups are now merged to >=7 words (prosody.py) and
the same CDN script synthesised locally at speed 1.0 = 55.4s total.
Run 17 then measured 116 words at speed 1.06 = 48.67s, so
Shorts first slowed to 0.98 (~146 speech-wpm). Sample22 then
asked for slightly slower still, both formats: Short 0.94
(~140 speech-wpm; 100-112 words estimates ~46-52s, tight
42-55s target, hard <60s, no 50s floor) and Long 0.96
(~142 speech-wpm),
same voice. Delivery is expressive, never one flat
scene-long call: prosody.plan_narration segments each scene into
breath groups voiced at scene-type speeds (hook deliberate, points
energetic, trap serious, payoff warm) with planned pauses between
them (user feedback 2027-01-01: uploaded Short had "no expression").
Any failure here raises, and tts.synthesize_scenes falls back to the
whole edge-tts batch so a video never mixes voices.
"""

from __future__ import annotations

import logging
import os
import threading
import urllib.request
import wave
from pathlib import Path

log = logging.getLogger(__name__)

VOICE = "am_echo"  # preview C, user-chosen 2027-01-01, both formats
BLEND = ((VOICE, 1.0),)  # pure voice, kept for result metadata compat
HOUSE_VOICE_NAME = "kokoro:am_echo"
SPEEDS = {"short": 0.94, "long": 0.96}
LANG = "en-us"
MODEL_FILE = "kokoro-v1.0.int8.onnx"
VOICES_FILE = "voices-v1.0.bin"
RELEASE = ("https://github.com/thewh1teagle/kokoro-onnx/releases/"
           "download/model-files-v1.0")
MODEL_URL = f"{RELEASE}/{MODEL_FILE}"
VOICES_URL = f"{RELEASE}/{VOICES_FILE}"
# Pinned digests of the release assets (verified against the local
# prototype download, voice-libs/REPORT.md).
SHA256 = {
    MODEL_FILE: "6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb",
    VOICES_FILE: "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}

_lock = threading.Lock()
_engine = None
_house_style = None


def cache_dir() -> Path:
    return Path(os.environ.get(
        "SWT_KOKORO_DIR",
        Path.home() / ".cache" / "scalewithtech" / "kokoro")).expanduser()


def model_paths() -> tuple[Path, Path]:
    directory = cache_dir()
    return (Path(os.environ.get("SWT_KOKORO_MODEL", directory / MODEL_FILE)),
            Path(os.environ.get("SWT_KOKORO_VOICES", directory / VOICES_FILE)))


def _download(url: str, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(dst.suffix + ".part")
    log.info("Downloading Kokoro asset %s", dst.name)
    with urllib.request.urlopen(url, timeout=180) as response, \
            open(tmp, "wb") as handle:
        while chunk := response.read(1 << 20):
            handle.write(chunk)
    tmp.replace(dst)


def ensure_model() -> tuple[Path, Path]:
    """Model+voices on disk, downloading the pinned release if absent.

    Workflows restore these from actions/cache and pre-download with a
    sha256 check; this is the local/first-run path. Raises on failure
    so the caller can fall back to edge-tts.
    """
    model, voices = model_paths()
    for path, url in ((model, MODEL_URL), (voices, VOICES_URL)):
        if not path.exists() or path.stat().st_size == 0:
            _download(url, path)
    return model, voices


def blend_style(voices_path: Path):
    """House style vector: pure am_echo (preview C), unblended."""
    import numpy as np

    with np.load(voices_path) as data:
        style = None
        for name, weight in BLEND:
            vector = data[name].astype("float32") * weight
            style = vector if style is None else style + vector
    return style


def _load():
    """Process-wide Kokoro engine + house style (loaded once)."""
    global _engine, _house_style
    with _lock:
        if _engine is None:
            from kokoro_onnx import Kokoro  # lazy: optional at runtime

            model, voices = ensure_model()
            _house_style = blend_style(voices)
            _engine = Kokoro(str(model), str(voices))
            log.info("Kokoro house voice loaded (%s)", HOUSE_VOICE_NAME)
        return _engine, _house_style


def _trim_silence(audio, sample_rate: int):
    """Trim engine head/tail silence so planned pauses are exact.

    Kokoro pads segments with variable silence; keeping it would
    double-count punctuation pauses and drift captions. Keep 30ms
    of air either side so consonants are never clipped.
    """
    import numpy as np

    if audio.size == 0:
        return audio
    peak = float(np.max(np.abs(audio))) or 1.0
    loud = np.flatnonzero(np.abs(audio) > peak * 0.02)
    if loud.size == 0:
        return audio
    keep = int(0.03 * sample_rate)
    start = max(int(loud[0]) - keep, 0)
    end = min(int(loud[-1]) + keep + 1, audio.size)
    return audio[start:end]


def _fade(audio, sample_rate: int, seconds: float = 0.008):
    """Tiny edge fades so segment joins never click."""
    import numpy as np

    n = min(int(seconds * sample_rate), audio.size // 2)
    if n <= 1:
        return audio
    ramp = np.linspace(0.0, 1.0, n, dtype="float32")
    audio = audio.copy()
    audio[:n] *= ramp
    audio[-n:] *= ramp[::-1]
    return audio


def synthesize_segments(segments, dst_wav: Path, fmt: str = "long",
                        engine=None, style=None,
                        prepare=None) -> list[dict]:
    """Expressive scene: one Kokoro call per breath-group segment.

    Each segment is synthesised at base speed x its prosody factor,
    gain-shaped, silence-trimmed, then concatenated with exactly the
    planned pause. Returns exact segment timings (speech start/end
    relative to the scene, pauses excluded) for caption alignment.
    ``prepare`` maps caption-safe segment text to spoken text
    (pronunciation cleanup); identity by default.
    """
    if engine is None:
        engine, style = _load()
    import numpy as np

    base = SPEEDS.get(fmt, SPEEDS["long"])
    chunks: list = []
    timings: list[dict] = []
    cursor = 0.0
    sample_rate = 24000
    for index, seg in enumerate(segments):
        spoken = prepare(seg.text) if prepare else seg.text
        samples, sample_rate = engine.create(
            spoken, voice=style,
            speed=round(base * seg.speed_factor, 4), lang=LANG)
        audio = np.asarray(samples, dtype="float32").reshape(-1)
        if audio.size == 0 or not np.isfinite(audio).all():
            raise RuntimeError("Kokoro produced empty/invalid audio")
        audio = _fade(_trim_silence(audio, int(sample_rate))
                      * float(seg.gain), int(sample_rate))
        duration = audio.size / float(sample_rate)
        timings.append({"text": seg.text,
                        "start": round(cursor, 3),
                        "end": round(cursor + duration, 3),
                        "pause_after": seg.pause_after,
                        "boundary": seg.boundary,
                        "emphasis": seg.emphasis,
                        "speed_factor": seg.speed_factor})
        chunks.append(audio)
        cursor += duration
        if index < len(segments) - 1 and seg.pause_after > 0:
            silence = np.zeros(int(seg.pause_after * sample_rate),
                               dtype="float32")
            chunks.append(silence)
            cursor += seg.pause_after
    audio = np.concatenate(chunks) if chunks else np.zeros(0, "float32")
    if audio.size == 0:
        raise RuntimeError("Kokoro produced empty/invalid audio")
    pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(str(dst_wav), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(int(sample_rate))
        handle.writeframes(pcm.tobytes())
    return timings


def synthesize(text: str, dst_wav: Path, fmt: str = "long",
               engine=None, style=None, scene_kind: str | None = None,
               prepare=None) -> list[dict]:
    """One scene of house-voice narration as a 24kHz mono WAV.

    With ``scene_kind`` the scene is voiced expressively
    segment-by-segment (prosody.plan_narration); without it, a single
    base-speed call (legacy/test path). ``engine``/``style`` are
    injectable for tests (fake Kokoro). Raises on any failure; the
    caller owns the edge-tts fallback. Returns segment timings.
    """
    if scene_kind is not None:
        from .prosody import plan_narration

        return synthesize_segments(
            plan_narration(text, fmt, scene_kind), dst_wav, fmt=fmt,
            engine=engine, style=style, prepare=prepare)
    if engine is None:
        engine, style = _load()
    samples, sample_rate = engine.create(
        text, voice=style, speed=SPEEDS.get(fmt, SPEEDS["long"]),
        lang=LANG)
    import numpy as np

    audio = np.asarray(samples, dtype="float32").reshape(-1)
    if audio.size == 0 or not np.isfinite(audio).all():
        raise RuntimeError("Kokoro produced empty/invalid audio")
    pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(str(dst_wav), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(int(sample_rate))
        handle.writeframes(pcm.tobytes())
    return [{"text": text, "start": 0.0,
             "end": round(audio.size / float(sample_rate), 3),
             "pause_after": 0.0, "boundary": "none",
             "emphasis": False, "speed_factor": 1.0}]
