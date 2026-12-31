"""Text-to-speech with graceful degradation.

Primary: edge-tts (free Microsoft neural voices, no API key).
Fallback: espeak-ng (offline, robotic but dependable).
Last resort / test mode: generated silence of the estimated duration, so a
voice outage can never break the whole pipeline.
"""

from __future__ import annotations

import asyncio
import logging
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .config import DEFAULT_VOICE
from .models import Scene
from .script import clean_narration

log = logging.getLogger(__name__)
SCENE_GAP_SECONDS = 0.25


def probe_duration(path: Path) -> float:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, timeout=60)
    try:
        return float(proc.stdout.strip())
    except ValueError:
        return 0.0


def _run(cmd: list[str], timeout: int = 300) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed: {(proc.stderr or '')[-400:]}")


def _to_wav(src: Path, dst: Path) -> None:
    _run(["ffmpeg", "-y", "-v", "error", "-i", str(src),
          "-ar", "48000", "-ac", "1", str(dst)])


def _edge_tts(text: str, dst_mp3: Path, voice: str, rate: str) -> None:
    import edge_tts  # imported lazily; optional at runtime

    async def _synth() -> None:
        communicate = edge_tts.Communicate(text, voice, rate=rate)
        await communicate.save(str(dst_mp3))

    asyncio.run(_synth())


def _espeak(text: str, dst_wav: Path) -> None:
    binary = shutil.which("espeak-ng") or shutil.which("espeak")
    if not binary:
        raise RuntimeError("espeak-ng not installed")
    _run([binary, "-v", "en-us", "-s", "168", "-p", "42", "-w", str(dst_wav), text],
         timeout=120)


def _silence(dst_wav: Path, seconds: float) -> None:
    _run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
          "-i", "anullsrc=r=48000:cl=mono", "-t", f"{seconds:.2f}", str(dst_wav)])


def estimate_seconds(text: str, words_per_minute: float = 152.0) -> float:
    return max(1.6, len(text.split()) / words_per_minute * 60)


def synthesize_scene(text: str, dst_wav: Path, voice: str, rate: str,
                     silent: bool = False, skip_edge: bool = False,
                     edge_dead: threading.Event | None = None) -> str:
    """Synthesize one scene; returns which engine was used."""
    spoken = clean_narration(text)
    if silent:
        _silence(dst_wav, estimate_seconds(spoken))
        return "silent"
    last_error: Exception | None = None
    for attempt in range(0 if skip_edge else 3):
        if edge_dead is not None and edge_dead.is_set():
            break  # another scene proved edge-tts is down; don't retry
        try:
            mp3 = dst_wav.with_suffix(".mp3")
            _edge_tts(spoken, mp3, voice, rate)
            _to_wav(mp3, dst_wav)
            mp3.unlink(missing_ok=True)
            if probe_duration(dst_wav) > 0.3:
                return "edge-tts"
            raise RuntimeError("edge-tts produced empty audio")
        except Exception as exc:  # noqa: BLE001 - degradation is the point
            last_error = exc
            log.warning("edge-tts attempt %d failed (%s)", attempt + 1, type(exc).__name__)
            time.sleep(2 * (attempt + 1))
    try:
        _espeak(spoken, dst_wav)
        _to_wav(dst_wav, dst_wav.with_suffix(".norm.wav"))
        dst_wav.with_suffix(".norm.wav").replace(dst_wav)
        log.warning("Fell back to espeak-ng voice")
        return "espeak-ng"
    except Exception as exc:  # noqa: BLE001
        log.error("All TTS engines failed (%s / %s); using silence",
                  type(last_error).__name__ if last_error else "-", type(exc).__name__)
        _silence(dst_wav, estimate_seconds(spoken))
        return "silent-fallback"


def synthesize_scenes(scenes: list[Scene], workdir: Path, fmt: str,
                      voice: str = DEFAULT_VOICE, silent: bool = False
                      ) -> tuple[list[Path], list[float], str]:
    """Synthesize all scenes in parallel (network-bound edge-tts).

    Order and durations are preserved by index. A shared edge_dead event
    means one edge-tts outage costs at most one scene's retries, not
    every scene's.
    """
    workdir.mkdir(parents=True, exist_ok=True)
    rate = "+9%" if fmt == "short" else "+2%"
    edge_dead = threading.Event()
    lock = threading.Lock()
    results: list[tuple[Path, float, str] | None] = [None] * len(scenes)

    def work(i: int, scene: Scene) -> None:
        dst = workdir / f"scene-{i:02d}.wav"
        engine = synthesize_scene(scene.narration, dst, voice, rate,
                                  silent=silent, skip_edge=edge_dead.is_set(),
                                  edge_dead=edge_dead)
        if engine != "edge-tts" and not silent:
            with lock:
                edge_dead.set()
        results[i] = (dst, probe_duration(dst), engine)
        log.info("Scene %d/%d voiced (%.1fs)", i + 1, len(scenes), results[i][1])

    workers = min(6, max(len(scenes), 1))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(work, i, scene) for i, scene in enumerate(scenes)]
        for future in as_completed(futures):
            future.result()
    paths = [r[0] for r in results if r is not None]
    durations = [r[1] for r in results if r is not None]
    engines = {r[2] for r in results if r is not None}
    return paths, durations, "+".join(sorted(engines))


def concat_audio(paths: list[Path], dst: Path, gap: float = SCENE_GAP_SECONDS) -> Path:
    """Concatenate scene WAVs with short silence gaps between scenes."""
    workdir = dst.parent
    gap_file = workdir / "gap.wav"
    _silence(gap_file, gap)
    listing = workdir / "concat.txt"
    lines: list[str] = []
    for i, path in enumerate(paths):
        if i:
            lines.append(f"file '{gap_file.resolve()}'")
        lines.append(f"file '{path.resolve()}'")
    listing.write_text("\n".join(lines) + "\n", encoding="utf-8")
    _run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
          "-i", str(listing), "-ar", "48000", "-ac", "1", str(dst)])
    return dst


def synth_music_bed(dst: Path, seconds: float) -> Path:
    """Generate a subtle ambient pad (original synthesis, no copyright)."""
    import numpy as np
    import wave

    rate = 48000
    total = int(seconds * rate)
    audio = np.zeros(total, dtype=np.float64)
    # Am - F - C - G roots with soft fifth/octave harmonics, 4s per chord.
    chords = [(110.0, 164.8, 261.6), (87.3, 130.8, 220.0),
              (130.8, 196.0, 261.6), (98.0, 146.8, 246.9)]
    chord_len = 4 * rate
    t = np.arange(chord_len) / rate
    envelope = np.minimum(1.0, np.minimum(t / 0.8, (4 - t) / 0.8))
    for start in range(0, total, chord_len):
        chord = chords[(start // chord_len) % len(chords)]
        segment = np.zeros(chord_len)
        for freq in chord:
            segment += np.sin(2 * np.pi * freq * t) + 0.35 * np.sin(4 * np.pi * freq * t)
        segment *= envelope / (len(chord) * 1.35)
        end = min(start + chord_len, total)
        audio[start:end] += segment[: end - start]
    fade = min(int(1.5 * rate), total)
    if fade:
        audio[:fade] *= np.linspace(0, 1, fade)
        audio[-fade:] *= np.linspace(1, 0, fade)
    pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16)
    with wave.open(str(dst), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(pcm.tobytes())
    return dst


def mix_final_audio(voice_wav: Path, dst: Path, music: bool = True) -> Path:
    """Mix optional music bed under voice and loudness-normalise for YouTube."""
    duration = probe_duration(voice_wav)
    if music:
        bed = dst.parent / "music-bed.wav"
        synth_music_bed(bed, duration + 1)
        filter_complex = (
            "[1:a]volume=0.055[music];"
            "[0:a][music]amix=inputs=2:duration=first:dropout_transition=2[mixed];"
            "[mixed]loudnorm=I=-14:TP=-1.5:LRA=11[out]"
        )
        _run(["ffmpeg", "-y", "-v", "error", "-i", str(voice_wav), "-i", str(bed),
              "-filter_complex", filter_complex, "-map", "[out]",
              "-ar", "48000", "-ac", "2", str(dst)], timeout=600)
    else:
        _run(["ffmpeg", "-y", "-v", "error", "-i", str(voice_wav),
              "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
              "-ar", "48000", "-ac", "2", str(dst)], timeout=600)
    return dst
