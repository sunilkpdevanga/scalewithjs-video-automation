"""Expressive narration planning shared by Shorts and long-form.

User feedback 2027-01-01 (published Short UDxoj0Q9toQ): narration had
"no expression" and must sound realistic, with pauses and expression,
in BOTH formats. The old path sent each whole scene to Kokoro in one
call at one fixed speed, which is exactly how you get a monotone.

This module is the shared fix. It turns raw scene narration into
breath-group segments with:

- sentence/clause segmentation (commas, semicolons, colons, full
  stops, questions, exclamations, ellipses, em-dashes, [pause] beats);
- a natural pause after every segment, sized by boundary type;
- emphasis handling (**word** becomes its own slower, slightly
  louder segment with a beat either side; negations, numbers and
  ALL-CAPS hook words also slow down);
- scene-type delivery: hook deliberate, points energetic, trap
  (pitfall) serious, payoff/CTA warm, code careful, long-form always
  calmer than Shorts;
- deterministic micro-variation of speed/gain between segments so
  consecutive clauses never share an identical delivery;
- breathing pauses inside over-long clauses.

Kokoro synthesises segment-by-segment at ``base_speed * speed_factor``
and concatenates with the planned silence, returning exact segment
timings for captions. The edge-tts fallback uses the same plan to
shape punctuation/pauses plus per-scene rate/pitch (edge-tts accepts
no SSML, so punctuation is its prosody channel).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Pause after a segment, by boundary punctuation. Long-form breathes
# a little longer (calm pacing invariant); Shorts stay punchy but
# still pause like a person, not a metronome.
PAUSES: dict[str, dict[str, float]] = {
    "short": {"comma": 0.10, "semicolon": 0.16, "colon": 0.18,
              "period": 0.26, "question": 0.32, "exclamation": 0.28,
              "ellipsis": 0.48, "dash": 0.16, "breath": 0.14,
              "emphasis": 0.18, "beat": 0.45, "none": 0.08},
    "long": {"comma": 0.12, "semicolon": 0.20, "colon": 0.22,
             "period": 0.34, "question": 0.40, "exclamation": 0.34,
             "ellipsis": 0.60, "dash": 0.22, "breath": 0.20,
             "emphasis": 0.24, "beat": 0.60, "none": 0.10},
}

# Scene-type delivery multipliers on the format base speed
# (Kokoro am_echo short 1.06 / long 1.0 — same voice both). Hook deliberate,
# points energetic, trap serious, payoff warm; long-form gentler.
SCENE_SPEED: dict[str, dict[str, float]] = {
    "short": {"hook": 0.94, "point": 1.04, "code": 0.97,
              "diagram": 1.01, "fact": 1.02, "pitfall": 0.92,
              "chapter": 0.97, "recap": 0.99, "cta": 0.95,
              "exercise": 0.98, "roadmap": 1.00, "demo_code": 0.95,
              "demo_output": 1.01},
    "long": {"hook": 1.0, "point": 1.02, "code": 0.98,
             "diagram": 1.00, "fact": 1.01, "pitfall": 0.94,
             "chapter": 0.97, "recap": 0.99, "cta": 1.0,
             "exercise": 0.98, "roadmap": 1.00, "demo_code": 1.0,
             "demo_output": 1.00},
}
SCENE_GAIN: dict[str, float] = {
    "hook": 1.03, "point": 1.01, "pitfall": 0.98, "cta": 0.99,
    "recap": 1.00, "fact": 1.01,
}
# Deterministic micro-variation: neighbouring clauses differ slightly,
# like a human, but the same script always renders identically.
_MICRO_SPEED = (1.000, 1.015, 0.990, 1.010, 0.985, 1.005)
_MICRO_GAIN = (1.000, 1.010, 0.995, 1.008, 0.992, 1.004)

MAX_BREATH_WORDS = {"short": 13, "long": 16}
_NEGATIONS = {"never", "not", "no", "stop", "wrong", "don't", "dont",
              "can't", "cannot", "avoid", "breaks", "silently"}
_BREATH_WORDS = {"and", "but", "so", "because", "while", "which",
                 "then", "before", "after", "when", "if", "instead"}


@dataclass(frozen=True)
class Segment:
    text: str                 # original words (caption-safe)
    pause_after: float        # seconds of silence after speech
    speed_factor: float       # multiplier on format base speed
    gain: float = 1.0
    emphasis: bool = False
    boundary: str = "none"    # comma|period|question|...


def _protect(text: str) -> tuple[str, list[str]]:
    """Hide decimals/abbreviations/identifiers from sentence splitting."""
    protected: list[str] = []

    def stash(match: re.Match) -> str:
        protected.append(match.group(0))
        return f"\ue000{len(protected) - 1}\ue001"

    text = re.sub(r"\b(?:e\.g|i\.e|etc|vs|Mr|Dr|approx)\.", stash, text)
    text = re.sub(r"\d+\.\d+", stash, text)                 # 3.5
    text = re.sub(r"\b[A-Za-z]+(?:\.[A-Za-z]+)+\b", stash, text)  # Node.js
    return text, protected


def _restore(text: str, protected: list[str]) -> str:
    for i, value in enumerate(protected):
        text = text.replace(f"\ue000{i}\ue001", value)
    return text


_BOUNDARY = {",": "comma", ";": "semicolon", ":": "colon",
             ".": "period", "?": "question", "!": "exclamation",
             "—": "dash", "–": "dash"}


def _clauses(text: str) -> list[tuple[str, str]]:
    """Split into (clause, boundary) on punctuation, keeping the mark."""
    text, protected = _protect(text)
    parts: list[tuple[str, str]] = []
    # Ellipsis first so "..." is one beat, not three full stops.
    tokens = re.split(r"(\.\.\.|[.!?;:,\u2014\u2013])", text)
    buf = ""
    for token in tokens:
        if token in _BOUNDARY or token == "...":
            boundary = "ellipsis" if token == "..." else _BOUNDARY[token]
            clause = (buf + token).strip()
            if clause.strip(" .!?;:,—–"):
                parts.append((_restore(clause, protected), boundary))
            buf = ""
        else:
            buf += token
    tail = _restore(buf.strip(), protected)
    if tail:
        parts.append((tail, "none"))
    return parts


def _merge_short(parts: list[tuple[str, str, bool]]
                 ) -> list[tuple[str, str, bool]]:
    """Merge <3-word non-terminal clauses into the next clause.

    Tiny fragments synthesised alone sound choppy; terminal marks,
    beats and emphasis segments keep their own delivery.
    """
    merged: list[tuple[str, str, bool]] = []
    carry = ""
    for text, boundary, emphasis in parts:
        text = f"{carry} {text}".strip() if carry else text
        carry = ""
        if (len(text.split()) < 3 and not emphasis
                and boundary in ("comma", "semicolon", "colon", "dash")):
            carry = text
            continue
        merged.append((text, boundary, emphasis))
    if carry:
        if merged:
            text, boundary, emphasis = merged[-1]
            merged[-1] = (f"{text} {carry}".strip(), boundary, emphasis)
        else:
            merged.append((carry, "none", False))
    return merged


def _breath_split(text: str, boundary: str, emphasis: bool,
                  max_words: int) -> list[tuple[str, str, bool]]:
    """Split an over-long clause at a natural breath point."""
    words = text.split()
    if emphasis or len(words) <= max_words:
        return [(text, boundary, emphasis)]
    # Prefer a conjunction/comma-less hinge in the middle stretch.
    lo, hi = 5, len(words) - 4
    split = None
    for i in range(lo, max(lo, hi)):
        if words[i].strip(",;:").lower() in _BREATH_WORDS:
            split = i
            break
    if split is None:
        split = len(words) // 2
    left = " ".join(words[:split]).rstrip(",;:")
    right = " ".join(words[split:])
    return (_breath_split(left, "breath", False, max_words)
            + _breath_split(right, boundary, False, max_words))


def _emphasis_chunks(text: str) -> list[tuple[str, bool, bool]]:
    """(chunk, is_emphasis, beat_after) splitting **marks** and [pause]."""
    chunks: list[tuple[str, bool, bool]] = []
    pattern = re.compile(
        r"\*\*(.+?)\*\*|__(.+?)__|(?<![\w*])\*([^*\n]+?)\*(?![\w*])"
        r"|\[(?:pause|beat)\]", re.I)
    pos = 0
    for match in pattern.finditer(text):
        if match.start() > pos:
            chunks.append((text[pos:match.start()], False, False))
        inner = next((g for g in match.groups() if g), None)
        if inner is None:  # [pause] / [beat]
            if chunks:
                chunk, emph, _ = chunks[-1]
                chunks[-1] = (chunk, emph, True)
            else:
                chunks.append(("", False, True))
        else:
            chunks.append((inner.strip(), True, False))
        pos = match.end()
    if pos < len(text):
        chunks.append((text[pos:], False, False))
    return [(c, e, b) for c, e, b in chunks if c.strip() or b]


# Measured 2027-01-01 (Short run 16, CDN, am_echo 0.82): 118 words
# estimated 52.9s but rendered 78.53s. Local synthesis of the same
# script: 25 breath-group segments = 79.7s raw speech vs 61.0s for
# whole scenes at the same speed -- each separate Kokoro call adds
# ~0.47s of prosodic padding even after silence trimming. Tiny
# segments ("MYTH.", "One.", "Wrong.") are therefore merged into
# neighbouring clauses until the group carries enough words; the
# punctuation stays in the text, so Kokoro still pauses inside the
# group, and emphasis/beat segments keep their own delivery.
MIN_SEGMENT_WORDS = {"short": 7, "long": 10}
MAX_SEGMENT_WORDS = {"short": 16, "long": 22}


def _merge_breath_groups(pieces, fmt):
    min_words = MIN_SEGMENT_WORDS.get(fmt, 10)
    max_words = MAX_SEGMENT_WORDS.get(fmt, 22)
    merged: list[tuple[str, str, bool]] = []
    buf_text, buf_boundary = "", "none"
    def flush():
        nonlocal buf_text, buf_boundary
        if buf_text.strip():
            merged.append((buf_text.strip(), buf_boundary, False))
        buf_text, buf_boundary = "", "none"
    for text, boundary, emphasis in pieces:
        if emphasis:
            flush()
            merged.append((text, boundary, emphasis))
            continue
        if boundary in ("beat", "ellipsis"):
            # The beat ends this group; keep its long pause.
            buf_text = f"{buf_text} {text}".strip()
            buf_boundary = boundary
            flush()
            continue
        candidate = f"{buf_text} {text}".strip()
        if buf_text and len(candidate.split()) > max_words:
            flush()
            candidate = text
        buf_text, buf_boundary = candidate, boundary
        if len(buf_text.split()) >= min_words:
            flush()
    flush()
    # A short tail group merges into the previous plain group.
    if len(merged) >= 2:
        text, boundary, emphasis = merged[-1]
        ptext, pboundary, pemph = merged[-2]
        if (not emphasis and not pemph
                and boundary not in ("beat", "ellipsis")
                and pboundary not in ("beat", "ellipsis")
                and len(text.split()) < min_words
                and len(ptext.split()) + len(text.split()) <= max_words):
            merged[-2] = (f"{ptext} {text}".strip(), boundary, False)
            merged.pop()
    return merged


def plan_narration(text: str, fmt: str = "long",
                   scene_kind: str = "point") -> list[Segment]:
    """Expressive segment plan for one scene's narration."""
    fmt = fmt if fmt in PAUSES else "long"
    pauses = PAUSES[fmt]
    scene_speed = SCENE_SPEED[fmt].get(scene_kind, 1.0)
    scene_gain = SCENE_GAIN.get(scene_kind, 1.0)
    max_words = MAX_BREATH_WORDS[fmt]

    raw: list[tuple[str, str, bool]] = []
    for chunk, emphasis, beat in _emphasis_chunks(text or ""):
        if emphasis and len(chunk.split()) <= 7:
            raw.append((chunk, "emphasis", True))
        elif chunk.strip():
            for clause, boundary in _clauses(chunk):
                raw.append((clause, boundary, emphasis))
        if beat and raw:
            clause, _, emph = raw[-1]
            raw[-1] = (clause, "beat", emph)
    raw = _merge_short(raw)
    pieces: list[tuple[str, str, bool]] = []
    for clause, boundary, emphasis in raw:
        pieces.extend(_breath_split(clause, boundary, emphasis, max_words))
    pieces = _merge_breath_groups(pieces, fmt)
    if not pieces:
        pieces = [((text or "").strip() or "Scale With Tech.", "period",
                   False)]

    segments: list[Segment] = []
    for i, (clause, boundary, emphasis) in enumerate(pieces):
        words = clause.split()
        lowered = {w.strip(".,!?;:—–\"'").lower() for w in words}
        factor = scene_speed * _MICRO_SPEED[i % len(_MICRO_SPEED)]
        gain = scene_gain * _MICRO_GAIN[i % len(_MICRO_GAIN)]
        if emphasis:
            factor *= 0.92          # lean on the emphasised words
            gain *= 1.05
        if boundary == "question":
            factor *= 0.97          # let the question land
        elif boundary == "exclamation":
            factor *= 1.03 if fmt == "short" else 1.01
        elif boundary == "ellipsis":
            factor *= 0.92          # suspense beat
        if lowered & _NEGATIONS:
            factor *= 0.96         # warnings are delivered seriously
            gain *= 1.02
        if any(w.isupper() and len(w.strip(".,!?")) > 2 for w in words):
            factor *= 0.95          # hook shout-words: deliberate
            gain *= 1.03
        if any(any(ch.isdigit() for ch in w) for w in words):
            factor *= 0.97          # numbers need a touch more room
        if scene_kind == "hook" and i == 0:
            factor *= 0.96         # opening line lands, not rushes
        if scene_kind in ("cta", "recap") and i == len(pieces) - 1:
            factor *= 0.96         # warm sign-off slows slightly
        # Stacked modifiers must never turn deliberate into dragging
        # (or energetic into rushed): clamp the final delivery.
        factor = min(max(factor, 0.86), 1.08)
        gain = min(max(gain, 0.95), 1.08)
        pause = pauses.get(boundary, pauses["none"])
        if emphasis:
            pause = max(pause, pauses["emphasis"])
        if i == len(pieces) - 1:
            pause = min(pause, 0.12 if fmt == "short" else 0.18)
        segments.append(Segment(
            text=re.sub(r"\s+", " ", clause).strip(),
            pause_after=round(pause, 3),
            speed_factor=round(factor, 4),
            gain=round(gain, 4),
            emphasis=emphasis, boundary=boundary))
    return segments


def edge_text(segments: list[Segment]) -> str:
    """Punctuation-shaped text for edge-tts (its only prosody channel).

    Emphasis gets em-dash beats, long pauses become ellipses, and
    breath splits become commas — so the fallback pauses in the same
    places Kokoro does instead of reading one flat paragraph.
    """
    out: list[str] = []
    for seg in segments:
        text = seg.text.strip()
        if seg.emphasis:
            text = f"— {text.strip('.,!?;:')} —"
        elif seg.boundary == "breath" and not text.endswith((",", ";")):
            text += ","
        out.append(text)
        if seg.boundary in ("beat", "ellipsis") and not text.endswith("..."):
            out.append("...")
    return re.sub(r"\s+", " ", " ".join(out)).strip()


def edge_rate_pitch_delta(fmt: str, scene_kind: str) -> tuple[int, int]:
    """Per-scene (rate %, pitch Hz) deltas for the edge-tts fallback."""
    table = {"hook": (-4, 1), "point": (3 if fmt == "short" else 2, 1),
             "code": (-2, 0), "diagram": (1, 0), "fact": (2, 1),
             "pitfall": (-4, -2), "chapter": (-2, 0), "recap": (-1, 0),
             "cta": (-2, 1), "exercise": (-1, 0), "demo_code": (-3, 0),
             "demo_output": (1, 1)}
    return table.get(scene_kind, (0, 0))


def estimate_timings(segments: list[Segment],
                     duration: float) -> list[dict]:
    """Segment timings estimated inside a measured scene duration.

    Used when the engine voices the whole scene at once (edge-tts /
    espeak / silence): speech spans are weighted by words/speed and
    the planned pauses are carved out, so captions still stop during
    pauses instead of drifting across them.
    """
    if not segments or duration <= 0:
        return []
    pause_total = sum(s.pause_after for s in segments[:-1])
    speech = max(duration - pause_total, duration * 0.5)
    weights = [max(len(s.text.split()), 1) / max(s.speed_factor, 0.5)
               for s in segments]
    total = sum(weights) or 1.0
    timings, cursor = [], 0.0
    for seg, weight in zip(segments, weights):
        span = speech * weight / total
        timings.append({"text": seg.text, "start": round(cursor, 3),
                        "end": round(min(cursor + span, duration), 3),
                        "pause_after": seg.pause_after,
                        "boundary": seg.boundary,
                        "emphasis": seg.emphasis})
        cursor += span + seg.pause_after
    return timings


def plan_summary(scenes, fmt: str,
                 timings: list[list[dict]] | None = None) -> dict:
    """result.json summary proving expressive delivery was applied."""
    plans = [plan_narration(s.narration, fmt, s.kind) for s in scenes]
    flat = [seg for plan in plans for seg in plan]
    return {
        "segments": len(flat),
        "planned_pause_seconds": round(
            sum(s.pause_after for s in flat), 2),
        "emphasis_segments": sum(1 for s in flat if s.emphasis),
        "scene_speed_factors": {
            kind: SCENE_SPEED.get(fmt, {}).get(kind, 1.0)
            for kind in sorted({s.kind for s in scenes})},
        "caption_segment_timings": bool(timings and any(timings)),
    }
