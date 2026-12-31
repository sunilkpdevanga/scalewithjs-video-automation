"""Caption timing, SRT and ASS generation.

Captions are derived from the narration text and the measured duration of
each scene's audio, split into short readable phrases. This keeps captions
honest (they always match what is spoken) without needing a speech
recognition model.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .models import Scene

MAX_PHRASE_CHARS = 44
MAX_PHRASE_WORDS = 8


@dataclass
class Caption:
    start: float
    end: float
    text: str
    scene_index: int


def split_phrases(text: str, max_words: int = MAX_PHRASE_WORDS) -> list[str]:
    """Split narration into caption-sized phrases on natural boundaries."""
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    phrases: list[str] = []
    for sentence in sentences:
        words = sentence.split()
        current: list[str] = []
        for word in words:
            candidate = " ".join([*current, word])
            if current and (len(candidate) > MAX_PHRASE_CHARS or len(current) >= max_words):
                phrases.append(" ".join(current))
                current = [word]
            else:
                current.append(word)
            if word.endswith((",", ";", ":")) and len(current) >= 4:
                phrases.append(" ".join(current))
                current = []
        if current:
            phrases.append(" ".join(current))
    return [p.strip() for p in phrases if p.strip()]


def _word_weight(word: str) -> float:
    """Relative spoken duration of one word (length + pause marks)."""
    clean = re.sub(r"[^A-Za-z0-9]", "", word)
    weight = 2.2 + len(clean) * 0.62
    if word.endswith("..."):
        weight += 4.5  # ellipsis suspense beat
    elif word.endswith((",", ";", ":")):
        weight += 1.6
    elif word.endswith((".", "!", "?")):
        weight += 3.2
    if word.endswith(("—", "–")):
        weight += 1.8  # em-dash emphasis beat
    if word.isupper() and len(clean) > 1:
        weight += 1.0  # spelled-out acronyms take longer
    return weight


def _phrase_weight(phrase: str) -> float:
    return sum(_word_weight(w) for w in phrase.split()) or 1.0


def build_captions(scenes: list[Scene], scene_durations: list[float],
                   gap: float = 0.25, fmt: str = "short",
                   segment_timings: list[list[dict]] | None = None
                   ) -> list[Caption]:
    """Allocate each scene's measured audio duration across phrases.

    Calm long-form pacing: 6-word phrases; Shorts 5-word phrases.
    When expressive segment timings are supplied (Kokoro exact,
    edge-tts estimated from the same prosody plan), phrases are
    allocated inside each segment's speech span only — captions end
    before a pause and resume after it, so karaoke tracks the
    expressive delivery instead of drifting across silences.
    Without timings, phrase spans are weighted by spoken-word length
    plus punctuation pauses (not raw character count).
    """
    from .config import CAPTION_MAX_WORDS_BY_FORMAT
    max_words = CAPTION_MAX_WORDS_BY_FORMAT.get(fmt, MAX_PHRASE_WORDS)
    captions: list[Caption] = []
    cursor = 0.0
    for index, (scene, duration) in enumerate(zip(scenes, scene_durations)):
        timings = (segment_timings[index]
                   if segment_timings and index < len(segment_timings)
                   else None)
        if timings:
            for seg in timings:
                phrases = split_phrases(seg["text"], max_words)
                if not phrases:
                    continue
                weights = [_phrase_weight(p) for p in phrases]
                total = sum(weights) or 1.0
                span_total = max(seg["end"] - seg["start"], 0.05)
                seg_cursor = cursor + seg["start"]
                for phrase, weight in zip(phrases, weights):
                    span = span_total * weight / total
                    captions.append(Caption(
                        seg_cursor,
                        min(seg_cursor + span, cursor + seg["end"]),
                        phrase, index))
                    seg_cursor += span
            cursor += duration + gap
            continue
        phrases = split_phrases(scene.narration, max_words)
        if not phrases:
            cursor += duration + gap
            continue
        weights = [_phrase_weight(p) for p in phrases]
        total = sum(weights)
        scene_cursor = cursor
        for phrase, weight in zip(phrases, weights):
            span = duration * weight / total
            captions.append(Caption(scene_cursor, scene_cursor + span, phrase, index))
            scene_cursor += span
        cursor += duration + gap
    return captions


def slice_captions(captions: list[Caption], start: float, end: float) -> list[Caption]:
    """Captions overlapping [start, end), re-based to start at 0 and clamped.

    Lets long-form burn ASS captions during each segment's only encode
    instead of re-encoding the whole video afterwards.
    """
    sliced: list[Caption] = []
    for cap in captions:
        if cap.end <= start or cap.start >= end:
            continue
        new_start = max(cap.start, start) - start
        new_end = min(cap.end, end) - start
        if new_end > new_start:
            sliced.append(Caption(new_start, new_end, cap.text, cap.scene_index))
    return sliced


def _srt_time(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _ass_time(seconds: float) -> str:
    cs = int(round(seconds * 100))
    h, cs = divmod(cs, 360_000)
    m, cs = divmod(cs, 6_000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def to_srt(captions: list[Caption]) -> str:
    blocks = []
    for i, cap in enumerate(captions, 1):
        blocks.append(f"{i}\n{_srt_time(cap.start)} --> {_srt_time(cap.end)}\n{cap.text}\n")
    return "\n".join(blocks)


def caption_at(captions: list[Caption], t: float) -> Caption | None:
    """The caption active at time t, or None (captions are time-ordered)."""
    for cap in captions:
        if cap.start <= t < cap.end:
            return cap
        if cap.start > t:
            break
    return None


def to_ass(captions: list[Caption], width: int, height: int, font_size: int) -> str:
    """ASS karaoke captions in a semi-transparent pill (BorderStyle 3 =
    opaque box) pinned above the footer: bottom edge at 90% of height,
    8% side margins — the same safe zone as the Pillow caption pill."""
    margin_x = int(width * 0.08)
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: SWT,DejaVu Sans,{font_size},&H00FFFFFF,&H002DD4FF,&HCC0A0F20,&H30040810,-1,0,0,0,100,100,0,0,3,14,0,2,{margin_x},{margin_x},{int(height * 0.10)},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    for cap in captions:
        words = cap.text.split()
        span_cs = max(int(round((cap.end - cap.start) * 100)), len(words))
        weights = [_word_weight(w) for w in words]
        total_w = sum(weights) or 1.0
        karaoke = "".join(
            f"{{\\k{max(int(round(span_cs * w / total_w)), 1)}}}{word} "
            for word, w in zip(words, weights)).strip()
        lines.append(
            f"Dialogue: 0,{_ass_time(cap.start)},{_ass_time(cap.end)},SWT,,0,0,0,,{karaoke}"
        )
    return header + "\n".join(lines) + "\n"


def caption_coverage(captions: list[Caption], total_duration: float) -> float:
    if total_duration <= 0:
        return 0.0
    covered = sum(max(c.end - c.start, 0.0) for c in captions)
    return min(covered / total_duration, 1.0)
