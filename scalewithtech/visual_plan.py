"""Flagship cinematic visual plan + motion-density QA (pure stdlib).

User invariant (2027-01-01): flagship cinematic animation is the
DEFAULT for every Short and long-form video. Every scene carries a
topic mechanism animation (UI mock / diagram / typed code / terminal
output / count-up / calendar / comment-choice story) on top of the
ambient layers (parallax background, foreground chips, cinematic
beat, kinetic type, progress/captions). A scene that is only heading
+ body/bullets text is a text slide and fails QA, however pretty the
typography is.

This module is the shared contract: visuals.py renders to it,
quality.py / script.py enforce it, tests pin it. Beat cadence lives
here so renderer and QA can never drift apart.
"""

from __future__ import annotations

import math
import re

# Cinematic beat: a new visual event every 2-4 seconds, both formats.
# Shorts punchier; long-form calmer (calm pacing invariant) but still
# inside the flagship window.
FLAGSHIP_BEAT_INTERVAL = {"short": 2.8, "long": 3.6}
FLAGSHIP_BEAT_OFFSET = 0.15
FLAGSHIP_MAX_BEAT_GAP = 4.0
# Motion density floor: beat events alone give 0.357/s (Short) and
# 0.278/s (long); mechanism stages + kinetic reveals sit on top.
FLAGSHIP_MIN_EVENTS_PER_SECOND = {"short": 0.30, "long": 0.22}
# Ambient + mechanism layers every scene must carry.
FLAGSHIP_MOTION_LAYERS = (
    "parallax_background",   # depth glass cards, orbs, particles
    "foreground_chips",      # near-plane syntax chips, frame-cropped
    "cinematic_beat",        # sweep + ring every beat interval
    "kinetic_type",          # slam/word reveals, accent sweep
    "mechanism_animation",   # topic UI mock / diagram / typed code
    "progress_captions",     # glowing progress + karaoke captions
)

# Scene kind -> mechanism animation the renderer must show. Kinds not
# listed here have no flagship mechanism and fail QA as text slides.
MECHANISM_BY_KIND = {
    "hook": "ui_mock_story",
    "point": "ui_mock_story",
    "fact": "ui_mock_story",
    "pitfall": "ui_mock_story",
    "chapter": "ui_mock_story",
    "diagram": "mechanism_diagram",
    "recap": "mechanism_recap",
    "roadmap": "mechanism_path",
    "exercise": "streak_calendar",
    "code": "typed_code",
    "demo_code": "typed_code",
    "demo_output": "terminal_output",
    "cta": "comment_choice_story",
}

# Narration pace used only to estimate scene duration for density.
_WORDS_PER_MINUTE = {"short": 137.0, "long": 140.0}


def _field(scene, name, default=""):
    if isinstance(scene, dict):
        return scene.get(name, default)
    return getattr(scene, name, default)


def beat_interval(fmt: str) -> float:
    return FLAGSHIP_BEAT_INTERVAL["short" if fmt == "short" else "long"]


def beat_events(duration: float, fmt: str) -> list[float]:
    interval = beat_interval(fmt)
    events, t = [], FLAGSHIP_BEAT_OFFSET
    while t < max(duration, 0.0):
        events.append(round(t, 3))
        t += interval
    return events


def estimated_scene_seconds(scene, fmt: str) -> float:
    words = len(str(_field(scene, "narration", "") or "").split())
    seconds = words / _WORDS_PER_MINUTE[
        "short" if fmt == "short" else "long"] * 60.0
    # Inter-scene breathing gap (calm long-form pacing).
    return max(seconds + (0.35 if fmt == "short" else 0.65), 1.0)


def _mechanism_labels(scene) -> list[str]:
    labels = []
    for bullet in (_field(scene, "bullets", ()) or ()):
        text = re.sub(r"^\d+\s*[·.)]\s*", "", str(bullet)).strip()
        if text and not re.fullmatch(r"\d+\s*/\s*\d+", text) \
                and text not in ("bad_code", "fix_code"):
            labels.append(text)
    if labels:
        return labels
    for name in ("body", "heading", "chapter"):
        text = str(_field(scene, name, "") or "").strip()
        if text and text not in ("bad_code", "fix_code"):
            return [text]
    return []


def scene_visual_plan(scene, fmt: str = "short",
                      duration: float | None = None) -> dict:
    """Flagship plan for one scene; text_slide=True fails QA."""
    kind = str(_field(scene, "kind", "") or "")
    mechanism = MECHANISM_BY_KIND.get(kind, "")
    seconds = duration if duration is not None else \
        estimated_scene_seconds(scene, fmt)
    beats = beat_events(seconds, fmt)
    labels = _mechanism_labels(scene)
    reasons: list[str] = []
    if not mechanism:
        reasons.append(f"scene kind {kind or 'unknown'!r} has no "
                       "flagship mechanism animation (text slide)")
    if kind in ("code", "demo_code"):
        code_lines = [ln for ln in str(_field(scene, "code", "") or "")
                      .splitlines() if ln.strip()]
        if len(code_lines) < 1:
            reasons.append("code scene without typed code lines "
                           "(text slide)")
    elif kind == "demo_output":
        if not (_field(scene, "output", ()) or
                _field(scene, "code", "")):
            reasons.append("demo_output scene without terminal/browser "
                           "output (text slide)")
    elif mechanism and not labels:
        reasons.append(f"{kind} scene has no mechanism labels/body "
                       "to animate (text slide)")
    # Mechanism stages (input -> mechanism -> result) + kinetic word
    # reveals are visual events on top of the beat cadence.
    mechanism_stages = 3 if mechanism else 0
    kinetic_events = min(
        len(str(_field(scene, "heading", "") or "").split()) + 2, 6)
    events = len(beats) + mechanism_stages + kinetic_events
    density = events / seconds if seconds else 0.0
    return {
        "kind": kind,
        "mechanism": mechanism,
        "labels": labels,
        "seconds": round(seconds, 2),
        "beat_interval": beat_interval(fmt),
        "beat_events": beats,
        "motion_events": events,
        "events_per_second": round(density, 3),
        "motion_layers": list(FLAGSHIP_MOTION_LAYERS),
        "text_slide": bool(reasons),
        "reasons": reasons,
    }


def flagship_visual_reasons(scenes, fmt: str = "short") -> list[str]:
    """QA reasons a script is not flagship cinematic by default.

    Every scene: mechanism animation present, no text slides, beat
    gap inside 2-4s, motion density above the format floor.
    """
    reasons: list[str] = []
    scene_list = list(scenes or [])
    if not scene_list:
        return ["no scenes to animate"]
    interval = beat_interval(fmt)
    if interval > FLAGSHIP_MAX_BEAT_GAP:
        reasons.append(f"beat interval {interval}s exceeds flagship "
                       f"{FLAGSHIP_MAX_BEAT_GAP}s max gap")
    floor = FLAGSHIP_MIN_EVENTS_PER_SECOND[
        "short" if fmt == "short" else "long"]
    for i, scene in enumerate(scene_list):
        plan = scene_visual_plan(scene, fmt)
        for reason in plan["reasons"]:
            reasons.append(f"scene {i + 1} ({plan['kind']}): {reason}")
        if plan["events_per_second"] < floor:
            reasons.append(
                f"scene {i + 1} ({plan['kind']}): motion density "
                f"{plan['events_per_second']}/s below flagship "
                f"{floor}/s floor")
        # A long scene must keep landing beats, not settle static.
        expected_beats = math.floor(
            (plan["seconds"] - FLAGSHIP_BEAT_OFFSET) / interval) + 1 \
            if plan["seconds"] > FLAGSHIP_BEAT_OFFSET else 0
        if len(plan["beat_events"]) < expected_beats:
            reasons.append(
                f"scene {i + 1} ({plan['kind']}): "
                f"{len(plan['beat_events'])} beat events, expected "
                f">={expected_beats} at {interval}s cadence")
    return list(dict.fromkeys(reasons))


def flagship_visual_summary(scenes, fmt: str = "short") -> dict:
    plans = [scene_visual_plan(scene, fmt) for scene in (scenes or [])]
    return {
        "format": fmt,
        "beat_interval": beat_interval(fmt),
        "scenes": len(plans),
        "mechanisms": [plan["mechanism"] for plan in plans],
        "text_slides": sum(1 for plan in plans if plan["text_slide"]),
        "min_events_per_second": min(
            (plan["events_per_second"] for plan in plans), default=0.0),
        "motion_layers": list(FLAGSHIP_MOTION_LAYERS),
        "plans": plans,
    }
