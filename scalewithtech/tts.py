"""Text-to-speech, music bed, sound effects and final audio mix.

Primary voice: edge-tts (free Microsoft neural voices, no API key).
Fallback: espeak-ng (offline, robotic but dependable).
Last resort / test mode: generated silence of the estimated duration, so a
voice outage can never break the whole pipeline.

Narration energy (the rejected sample sounded flat, so this is deliberate):
the default voice is en-US-GuyNeural — a bright, presenter-style voice —
spoken faster and a little higher for Shorts (+14% rate, +10Hz pitch) and
energetic but clear for long-form (+6%, +5Hz). edge-tts does not accept
arbitrary SSML (the library escapes the text into its own SSML), so emphasis
is expressed through prosody the voice *does* honour: punctuation pauses
(em-dashes around **emphasised** words, ellipses for beats) plus the
rate/pitch/volume parameters of ``edge_tts.Communicate``.

Music is an original synthesized pad + soft pulse (no copyrighted audio),
ducked under the voice with an ffmpeg sidechain compressor so it swells in
the pauses and dips while someone is speaking. Sound effects (whoosh on
scene transitions, pop on reveals, riser into the payoff, soft impact on
the hook) are synthesized with ffmpeg lavfi sources. Every audio extra is
fail-soft: if SFX or ducking fails, the mix degrades to plainer audio and
the render still happens. Loudness normalisation (-14 LUFS) is retained.
"""

from __future__ import annotations

import asyncio
import logging
import re
import shutil
import subprocess
import threading
import time
import wave
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from .config import DEFAULT_VOICE
from .models import Scene

log = logging.getLogger(__name__)
SCENE_GAP_SECONDS = 0.25
SAMPLE_RATE = 48000


# ---------------------------------------------------------------------------
# Voice profiles
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class VoiceProfile:
    voice: str
    rate: str    # edge-tts prosody rate, e.g. "+14%"
    pitch: str   # edge-tts prosody pitch, e.g. "+10Hz"
    volume: str  # edge-tts prosody volume, e.g. "+5%"


# Shorts: fast and punchy. Long-form: energetic but clear enough to follow
# a code walkthrough for ten minutes.
VOICE_PROFILES: dict[str, VoiceProfile] = {
    "short": VoiceProfile("en-US-GuyNeural", rate="+14%", pitch="+10Hz",
                          volume="+6%"),
    "long": VoiceProfile("en-US-GuyNeural", rate="+6%", pitch="+5Hz",
                         volume="+4%"),
}
ENERGETIC_VOICE = VOICE_PROFILES["short"].voice


def voice_profile(fmt: str, voice: str | None = None) -> VoiceProfile:
    """Resolve the profile for a format.

    ``voice=None`` or the legacy config default (en-US-AndrewNeural, which
    the CLI passes when the user did not choose a voice) means "use the
    energetic house voice". An explicitly chosen different voice is kept,
    but still gets the format's energetic rate/pitch.
    """
    base = VOICE_PROFILES.get(fmt, VOICE_PROFILES["long"])
    if voice and voice != DEFAULT_VOICE:
        return VoiceProfile(voice, base.rate, base.pitch, base.volume)
    return base


def resolve_voice(fmt: str, voice: str | None = None) -> str:
    return voice_profile(fmt, voice).voice


def _rate_percent(rate: str) -> float:
    try:
        return float(rate.strip().rstrip("%"))
    except (ValueError, AttributeError):
        return 0.0


def _pitch_for(voice: str, rate: str) -> str:
    """Pitch matching a rate, so synthesize_scene keeps its old signature
    (the parallel-TTS caller passes only voice+rate)."""
    for profile in VOICE_PROFILES.values():
        if profile.voice == voice and profile.rate == rate:
            return profile.pitch
    return "+10Hz" if _rate_percent(rate) >= 10 else "+5Hz"


def _volume_for(voice: str, rate: str) -> str:
    for profile in VOICE_PROFILES.values():
        if profile.voice == voice and profile.rate == rate:
            return profile.volume
    return "+5%"


# ---------------------------------------------------------------------------
# Narration preparation: emphasis pauses + tech pronunciation
# ---------------------------------------------------------------------------

# Words a neural voice reads badly, mapped to how they should sound.
# Applied before camelCase splitting; brand names are placeholder-protected
# so "JavaScript" never becomes "Java Script".
_PRONUNCIATION: dict[str, str] = {
    "Node.js": "Node J S", "Next.js": "Next J S", "Nuxt.js": "Nuxt J S",
    "Vue.js": "View J S", "Three.js": "Three J S", "D3.js": "D 3 J S",
    "JavaScript": "JavaScript", "TypeScript": "TypeScript",
    "ScaleWithTech": "Scale With Tech", "GitHub": "GitHub",
    "PostgreSQL": "Postgres Q L", "MySQL": "My Sequel",
    "MongoDB": "Mongo D B", "GraphQL": "Graph Q L", "OAuth": "O Auth",
    "nginx": "Engine X", "Kubernetes": "Kubernetes", "DevOps": "Dev Ops",
    "WebSocket": "Web Socket", "WebSockets": "Web Sockets",
    "localhost": "local host", "frontend": "front end",
    "backend": "back end", "fullstack": "full stack",
    "async": "a-sync", "await": "await", "JSON": "jay-son",
    "API": "A P I", "APIs": "A P Is", "URL": "U R L", "URLs": "U R Ls",
    "HTTP": "H T T P", "HTTPS": "H T T P S", "SQL": "sequel",
    "NoSQL": "no sequel", "HTML": "H T M L", "CSS": "C S S",
    "DOM": "D O M", "UI": "U I", "UX": "U X", "AI": "A I",
    "ML": "M L", "CPU": "C P U", "GPU": "G P U", "npm": "N P M",
    "pnpm": "P N P M", "JWT": "J W T", "SDK": "S D K", "CLI": "C L I",
    "IDE": "I D E", "CRUD": "crud", "REST": "rest", "JSX": "J S X",
    "TSX": "T S X", "ESLint": "E S Lint", "Vite": "Veet",
    "webpack": "web pack", "useEffect": "use effect",
    "useState": "use state", "useMemo": "use memo",
    "console.log": "console dot log", "C++": "C plus plus",
    "C#": "C sharp", ".env": "dot env", "e.g.": "for example",
    "i.e.": "that is", "etc.": "etcetera",
}
# Longest keys first so "Node.js" wins over any shorter overlapping key.
_PRONUNCIATION_RE = re.compile(
    r"(?<![A-Za-z0-9_])(" + "|".join(
        re.escape(k) for k in sorted(_PRONUNCIATION, key=len, reverse=True))
    + r")(?![A-Za-z0-9_])")

_SYMBOL_SPEECH = (
    ("?.", " optional chaining "), ("??", " nullish coalescing "),
    ("=>", " arrow "), ("===", " strictly equals "),
    ("!==", " not strictly equals "), ("&&", " and "), ("||", " or "),
)


def _emphasis_pauses(text: str) -> str:
    """Turn emphasis markers into pauses the voice honours.

    **word** / *word* / __word__ become "— word —" (a beat either side),
    [pause]/[beat] become an ellipsis beat, and shouty punctuation is
    collapsed to a single mark (edge-tts reads "!!" no louder, just odd).
    """
    text = re.sub(r"\[(?:pause|beat)\]", " ... ", text, flags=re.I)
    text = re.sub(r"\*\*(.+?)\*\*", r" — \1 — ", text)
    text = re.sub(r"__(.+?)__", r" — \1 — ", text)
    text = re.sub(r"(?<![\w*])\*([^*\n]+?)\*(?![\w*])", r" — \1 — ", text)
    text = re.sub(r"!{2,}", "!", text)
    # Note: "??" is nullish coalescing in code narration, never collapsed.
    return text


def prepare_narration(text: str) -> str:
    """Make script text sound energetic and correct when spoken.

    Emphasis markers become pauses, tech terms get spoken forms, camelCase
    and snake_case identifiers are split into words, and symbols are
    expanded. Captions keep the original text; only the voice hears this.
    """
    spoken = _emphasis_pauses(text or "")
    for old, new in _SYMBOL_SPEECH:
        spoken = spoken.replace(old, new)
    # Protect pronunciation replacements from the identifier splitting below.
    protected: list[str] = []

    def stash(match: re.Match) -> str:
        protected.append(_PRONUNCIATION[match.group(1)])
        return f"\ue000{len(protected) - 1}\ue001"

    spoken = _PRONUNCIATION_RE.sub(stash, spoken)
    spoken = re.sub(r"(\d+(?:\.\d+)?)\s*ms\b", r"\1 milliseconds", spoken)
    spoken = re.sub(r"(\d+(?:\.\d+)?)x\b", r"\1 times", spoken)
    spoken = re.sub(r"(\d)%", r"\1 percent", spoken)
    # Identifiers: snake_case -> words, camelCase -> words.
    spoken = re.sub(r"(?<=[a-z0-9])_(?=[a-z0-9])", " ", spoken)
    spoken = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", spoken)
    spoken = re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", " ", spoken)
    # Symbols voices read badly (kept local so tts does not depend on the
    # script module's internals).
    for old, new in (("`", ""), ("*", ""), ("#", " number "),
                     ("_", " "), ("<", " less than "), (">", " greater than ")):
        spoken = spoken.replace(old, new)
    spoken = re.sub(r"\s+", " ", spoken)
    for i, replacement in enumerate(protected):
        spoken = spoken.replace(f"\ue000{i}\ue001", replacement)
    # A semicolon is a weak pause; a full stop gives the line more punch.
    spoken = re.sub(r";\s+(?=[A-Z])", ". ", spoken)
    spoken = re.sub(r"\s+([,.!?])", r"\1", spoken)
    spoken = re.sub(r"\.\s*\.\.\.", "...", spoken)   # ". [pause]" -> one beat
    spoken = re.sub(r"\.{4,}", "...", spoken)
    spoken = re.sub(r"(—)\s*—", r"\1", spoken)
    return re.sub(r"\s+", " ", spoken).strip()


# ---------------------------------------------------------------------------
# Synthesis engines
# ---------------------------------------------------------------------------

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
          "-ar", str(SAMPLE_RATE), "-ac", "1", str(dst)])


def _edge_tts(text: str, dst_mp3: Path, voice: str, rate: str,
              pitch: str = "+0Hz", volume: str = "+0%") -> None:
    import edge_tts  # imported lazily; optional at runtime

    async def _synth() -> None:
        try:
            communicate = edge_tts.Communicate(
                text, voice, rate=rate, pitch=pitch, volume=volume)
        except TypeError:  # very old edge-tts without pitch/volume
            communicate = edge_tts.Communicate(text, voice, rate=rate)
        await communicate.save(str(dst_mp3))

    asyncio.run(_synth())


def _espeak(text: str, dst_wav: Path) -> None:
    binary = shutil.which("espeak-ng") or shutil.which("espeak")
    if not binary:
        raise RuntimeError("espeak-ng not installed")
    # Faster + higher than the old flat defaults; still only a fallback.
    _run([binary, "-v", "en-us", "-s", "178", "-p", "52", "-a", "115",
          "-w", str(dst_wav), text], timeout=120)


def _silence(dst_wav: Path, seconds: float) -> None:
    _run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
          "-i", f"anullsrc=r={SAMPLE_RATE}:cl=mono", "-t", f"{seconds:.2f}",
          str(dst_wav)])


def estimate_seconds(text: str, words_per_minute: float = 165.0) -> float:
    return max(1.6, len(text.split()) / words_per_minute * 60)


def synthesize_scene(text: str, dst_wav: Path, voice: str, rate: str,
                     silent: bool = False, skip_edge: bool = False,
                     edge_dead: threading.Event | None = None,
                     pitch: str | None = None,
                     volume: str | None = None) -> str:
    """Synthesize one scene; returns which engine was used."""
    spoken = prepare_narration(text)
    pitch = pitch or _pitch_for(voice, rate)
    volume = volume or _volume_for(voice, rate)
    wpm = 165.0 * (1 + _rate_percent(rate) / 100)
    if silent:
        _silence(dst_wav, estimate_seconds(spoken, wpm))
        return "silent"
    last_error: Exception | None = None
    for attempt in range(0 if skip_edge else 3):
        if edge_dead is not None and edge_dead.is_set():
            break  # another scene proved edge-tts is down; don't retry
        try:
            mp3 = dst_wav.with_suffix(".mp3")
            _edge_tts(spoken, mp3, voice, rate, pitch=pitch, volume=volume)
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
        _silence(dst_wav, estimate_seconds(spoken, wpm))
        return "silent-fallback"


def synthesize_scenes(scenes: list[Scene], workdir: Path, fmt: str,
                      voice: str | None = None, silent: bool = False
                      ) -> tuple[list[Path], list[float], str]:
    """Synthesize all scenes in parallel (network-bound edge-tts).

    Order and durations are preserved by index. A shared edge_dead event
    means one edge-tts outage costs at most one scene's retries, not
    every scene's.
    """
    workdir.mkdir(parents=True, exist_ok=True)
    profile = voice_profile(fmt, voice)
    edge_dead = threading.Event()
    lock = threading.Lock()
    results: list[tuple[Path, float, str] | None] = [None] * len(scenes)

    def work(i: int, scene: Scene) -> None:
        dst = workdir / f"scene-{i:02d}.wav"
        engine = synthesize_scene(scene.narration, dst, profile.voice,
                                  profile.rate, silent=silent,
                                  skip_edge=edge_dead.is_set(),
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
          "-i", str(listing), "-ar", str(SAMPLE_RATE), "-ac", "1", str(dst)])
    return dst


def scene_starts(durations: list[float],
                 gap: float = SCENE_GAP_SECONDS) -> list[float]:
    """Start time of each scene in the concatenated voice track."""
    starts, cursor = [], 0.0
    for duration in durations:
        starts.append(cursor)
        cursor += duration + gap
    return starts


# ---------------------------------------------------------------------------
# Music bed (original synthesis) + ducking
# ---------------------------------------------------------------------------

def synth_music_bed(dst: Path, seconds: float, fmt: str = "long") -> Path:
    """Generate an energetic ambient pad with a soft pulse.

    Original synthesis (Am-F-C-G roots, fifth/octave harmonics, gentle
    120/128 BPM sine pulse) — no copyrighted audio, no credits.
    """
    import numpy as np

    rate = SAMPLE_RATE
    total = max(int(seconds * rate), rate)
    audio = np.zeros(total, dtype=np.float64)
    chords = [(110.0, 164.8, 261.6), (87.3, 130.8, 220.0),
              (130.8, 196.0, 261.6), (98.0, 146.8, 246.9)]
    chord_len = 4 * rate
    t = np.arange(chord_len) / rate
    envelope = np.minimum(1.0, np.minimum(t / 0.8, (4 - t) / 0.8))
    for start in range(0, total, chord_len):
        chord = chords[(start // chord_len) % len(chords)]
        segment = np.zeros(chord_len)
        for freq in chord:
            segment += np.sin(2 * np.pi * freq * t) \
                + 0.35 * np.sin(4 * np.pi * freq * t)
        # Sparkle: soft high fifth, adds lift without masking speech.
        segment += 0.12 * np.sin(2 * np.pi * chord[0] * 6 * t)
        segment *= envelope / (len(chord) * 1.35)
        end = min(start + chord_len, total)
        audio[start:end] += segment[: end - start]
    # Soft pulse on the beat: low sine thump with fast decay.
    bpm = 128.0 if fmt == "short" else 118.0
    beat = int(60.0 / bpm * rate)
    pulse_len = min(int(0.16 * rate), beat)
    pt = np.arange(pulse_len) / rate
    pulse = 0.22 * np.sin(2 * np.pi * 65.0 * pt) * np.exp(-pt * 22)
    for start in range(0, total - pulse_len, beat):
        audio[start:start + pulse_len] += pulse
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


# Music level before ducking. The sidechain pulls it well under the voice
# while speech is present; in pauses it rises back to this level.
MUSIC_VOLUME = 0.16
SFX_VOLUME = 0.9
LOUDNORM = "loudnorm=I=-14:TP=-1.5:LRA=11"


def build_mix_filter(music: bool = True, sfx: bool = False,
                     duck: bool = True) -> str:
    """ffmpeg filter graph: voice + (ducked music) + (SFX stem) -> loudnorm.

    Input 0 is always the voice; input 1 the music bed when ``music``;
    the SFX stem is the next input when ``sfx``. With ``duck`` the voice is
    split and used as the sidechain key for a compressor on the music, so
    the bed dips under speech and swells back in the gaps.
    """
    parts: list[str] = []
    labels = ["[voice]"]
    next_input = 1
    if music and duck:
        parts.append("[0:a]asplit=2[voice][sidechain]")
        parts.append(f"[1:a]aresample={SAMPLE_RATE},volume={MUSIC_VOLUME}[music]")
        parts.append(
            "[music][sidechain]sidechaincompress="
            "threshold=0.03:ratio=10:attack=8:release=400:makeup=1[ducked]")
        labels.append("[ducked]")
        next_input = 2
    elif music:
        parts.append("[0:a]anull[voice]")
        parts.append(f"[1:a]aresample={SAMPLE_RATE},"
                      f"volume={MUSIC_VOLUME * 0.4:.3f}[ducked]")
        labels.append("[ducked]")
        next_input = 2
    else:
        parts.append("[0:a]anull[voice]")
    if sfx:
        parts.append(f"[{next_input}:a]aresample={SAMPLE_RATE},"
                      f"volume={SFX_VOLUME}[sfx]")
        labels.append("[sfx]")
    if len(labels) == 1:
        parts.append(f"[voice]{LOUDNORM}[out]")
    else:
        parts.append(
            "".join(labels)
            + f"amix=inputs={len(labels)}:duration=first:"
              "dropout_transition=0:normalize=0[mixed]")
        parts.append(f"[mixed]{LOUDNORM}[out]")
    return ";".join(parts)


# ---------------------------------------------------------------------------
# Sound effects (ffmpeg-synthesized, fail-soft)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SfxEvent:
    at: float      # seconds into the final audio
    kind: str      # whoosh | pop | riser | impact
    gain: float = 1.0


SFX_GAINS = {"whoosh": 0.14, "pop": 0.11, "riser": 0.09, "impact": 0.18}
MAX_SFX_EVENTS = 40


def plan_sfx_events(scenes: list[Scene], durations: list[float],
                    gap: float = SCENE_GAP_SECONDS) -> list[SfxEvent]:
    """Place tasteful SFX from scene timings.

    Soft impact on the hook, a whoosh into every scene transition, a pop
    when a code/bullet scene reveals, and a riser into the payoff scene
    (pitfall/recap/cta). Reveal timing inside a scene is approximated from
    the scene duration — exact bullet timing lives in the renderer.
    """
    if not scenes or not durations:
        return []
    starts = scene_starts(durations, gap)
    events: list[SfxEvent] = [SfxEvent(0.03, "impact")]
    payoff_kinds = ("pitfall", "fact", "recap", "cta")
    payoff_start: float | None = None
    for i, (scene, start, duration) in enumerate(
            zip(scenes, starts, durations)):
        if i > 0:
            events.append(SfxEvent(max(0.05, start - 0.14), "whoosh"))
        if scene.kind == "code" and getattr(scene, "code", ""):
            events.append(SfxEvent(start + 0.35, "pop"))
        elif scene.bullets and scene.kind in ("point", "diagram", "roadmap",
                                              "recap", "hook"):
            count = min(len(scene.bullets), 4)
            step = min(1.1, max(0.45, duration / (count + 1)))
            for k in range(count):
                events.append(SfxEvent(start + 0.4 + k * step, "pop",
                                       gain=0.8))
        if i > 0 and scene.kind in payoff_kinds and payoff_start is None:
            payoff_start = start
    if payoff_start is not None and payoff_start > 1.2:
        events.append(SfxEvent(payoff_start - 0.95, "riser"))
    events.sort(key=lambda e: e.at)
    return events[:MAX_SFX_EVENTS]


def sfx_command(kind: str, dst: Path) -> list[str]:
    """ffmpeg command synthesizing one SFX clip (no external audio)."""
    if kind == "whoosh":
        source = (f"anoisesrc=color=pink:duration=0.45:"
                  f"sample_rate={SAMPLE_RATE}:seed=7")
        filters = ("highpass=f=350,lowpass=f=4200,"
                   "afade=t=in:d=0.14,afade=t=out:st=0.28:d=0.17,volume=0.8")
    elif kind == "pop":
        # Short sine blip with a falling pitch: a soft UI pop.
        source = (f"aevalsrc=0.7*sin(2*PI*(720*t-2600*t*t)):"
                  f"s={SAMPLE_RATE}:d=0.11")
        filters = "afade=t=out:st=0.04:d=0.07,volume=0.8"
    elif kind == "riser":
        # Rising sine sweep into the payoff, kept quiet.
        source = (f"aevalsrc=0.45*sin(2*PI*(300*t+520*t*t)):"
                  f"s={SAMPLE_RATE}:d=0.95")
        filters = "afade=t=in:d=0.25,afade=t=out:st=0.78:d=0.17,volume=0.7"
    elif kind == "impact":
        source = (f"aevalsrc=0.8*sin(2*PI*82*t)*exp(-9*t):"
                  f"s={SAMPLE_RATE}:d=0.4")
        filters = "afade=t=out:st=0.28:d=0.12,volume=0.9"
    else:
        raise ValueError(f"Unknown SFX kind: {kind!r}")
    return ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", source,
            "-af", filters, "-ar", str(SAMPLE_RATE), "-ac", "1", str(dst)]


def synth_sfx(kind: str, dst: Path) -> Path:
    _run(sfx_command(kind, dst), timeout=60)
    return dst


def build_sfx_track(events: list[SfxEvent], dst: Path,
                    total_seconds: float) -> Path | None:
    """Render all SFX events into one stem WAV. Fail-soft: None on error."""
    if not events or total_seconds <= 0:
        return None
    try:
        import numpy as np

        workdir = dst.parent / "sfx"
        workdir.mkdir(parents=True, exist_ok=True)
        clips: dict[str, object] = {}
        for kind in {e.kind for e in events}:
            clip_path = workdir / f"{kind}.wav"
            synth_sfx(kind, clip_path)
            with wave.open(str(clip_path), "rb") as handle:
                frames = handle.readframes(handle.getnframes())
                channels = handle.getnchannels()
            samples = np.frombuffer(frames, dtype=np.int16).astype(np.float64)
            if channels > 1:
                samples = samples.reshape(-1, channels).mean(axis=1)
            clips[kind] = samples / 32768.0
        total = int((total_seconds + 0.5) * SAMPLE_RATE)
        stem = np.zeros(total, dtype=np.float64)
        for event in events:
            clip = clips.get(event.kind)
            if clip is None:
                continue
            gain = SFX_GAINS.get(event.kind, 0.1) * event.gain
            start = max(0, int(event.at * SAMPLE_RATE))
            end = min(total, start + len(clip))
            if end > start:
                stem[start:end] += clip[: end - start] * gain
        pcm = (np.clip(stem, -1, 1) * 32767).astype(np.int16)
        with wave.open(str(dst), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(SAMPLE_RATE)
            handle.writeframes(pcm.tobytes())
        return dst
    except Exception as exc:  # noqa: BLE001 - SFX must never break a render
        log.warning("SFX track failed (%s); continuing without SFX",
                    type(exc).__name__)
        return None


# ---------------------------------------------------------------------------
# Final mix
# ---------------------------------------------------------------------------

def mix_final_audio(voice_wav: Path, dst: Path, music: bool = True,
                    fmt: str = "long",
                    sfx_events: list[SfxEvent] | None = None) -> Path:
    """Mix ducked music + SFX under voice and loudness-normalise.

    Degrades in steps (ducked -> plain low music -> voice only) so an
    audio-extra failure can never break the render.
    """
    duration = probe_duration(voice_wav)
    sfx_path: Path | None = None
    if sfx_events:
        sfx_path = build_sfx_track(sfx_events, dst.parent / "sfx-track.wav",
                                   duration)
    bed: Path | None = None
    if music:
        try:
            bed = synth_music_bed(dst.parent / "music-bed.wav",
                                  duration + 1, fmt=fmt)
        except Exception as exc:  # noqa: BLE001
            log.warning("Music bed failed (%s); voice only", type(exc).__name__)
            bed = None

    def attempt(use_music: bool, use_sfx: bool, duck: bool) -> None:
        inputs = ["-i", str(voice_wav)]
        if use_music and bed is not None:
            inputs += ["-i", str(bed)]
        if use_sfx and sfx_path is not None:
            inputs += ["-i", str(sfx_path)]
        graph = build_mix_filter(music=bool(use_music and bed is not None),
                                 sfx=bool(use_sfx and sfx_path is not None),
                                 duck=duck)
        _run(["ffmpeg", "-y", "-v", "error", *inputs,
              "-filter_complex", graph, "-map", "[out]",
              "-ar", str(SAMPLE_RATE), "-ac", "2", str(dst)], timeout=600)

    for use_music, use_sfx, duck in ((True, True, True),
                                     (True, False, False),
                                     (False, False, False)):
        try:
            attempt(use_music, use_sfx, duck)
            return dst
        except Exception as exc:  # noqa: BLE001
            log.warning("Audio mix step music=%s sfx=%s duck=%s failed (%s)",
                        use_music, use_sfx, duck, type(exc).__name__)
    raise RuntimeError("Final audio mix failed even for voice-only audio")
