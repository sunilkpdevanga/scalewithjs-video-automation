"""Pre-publish quality gates for rendered video and its script.

The gates here are the ones that would have caught the rejected sample
(flat, filler-heavy narration over static scenes): generic-filler/banned
phrases, repeated sentences, truncated bullets, missing code in a
technical long-form video, a weak hook, wrong duration, a fallback voice
engine at publish time, black frames and long frozen/static sections, and
caption coverage.

Report shape is backward compatible: ``{"passed": bool, "checks":
[{"name", "ok", "detail"}, ...], "duration_seconds", "width", "height",
"size_mb"}``. Checks may carry an extra ``"level": "warn"`` when they pass
but deserve attention (e.g. a 59s Short); warnings are also listed under
``"warnings"``. Existing consumers that read name/ok/detail are unaffected.

Speed: black-frame, freeze and volume analysis share ONE downsampled
(320px, 2fps) decode pass, as before.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections import Counter
from pathlib import Path

from .captions import Caption, caption_coverage
from .config import (INSTAGRAM_MAX_FILE_MB,
                     INSTAGRAM_MAX_VIDEO_BITRATE_MBPS,
                     INSTAGRAM_MAX_WIDTH, INSTAGRAM_REEL_SIZE,
                     THUMBNAIL_HARD_MAX_BYTES, THUMBNAIL_SIZES,
                     THUMBNAIL_TARGET_MAX_BYTES, FormatSpec)
from . import storyboard, visual_plan
from .teaching_qa import (checklist_voice_screen_reasons,
                          code_relevance_reasons, code_syntax_reasons,
                          content_words, cta_reasons, fake_metric_reasons,
                          generic_filler_hits,
                          hook_grammar_reasons,
                          hook_preview_reasons,
                          caption_body_duplication_reasons,
                          intro_outro_exact_reasons,
                          label_fragment_reasons,
                          narration_fragment_reasons,
                          natural_teaching_reasons,
                          point_fragment_reasons,
                          points_order_reasons,
                          recap_repeat_reasons,
                          repeated_label_reasons,
                          semantic_completeness_reasons,
                          teaching_density_reasons,
                          title_promise_reasons,
                          wrong_domain_reasons)

# ---------------------------------------------------------------------------
# Content gates (pure text/scene checks; no ffmpeg, unit-testable)
# ---------------------------------------------------------------------------

# Egregious filler: a single hit fails. These are the phrases that make a
# script sound machine-generated and generic.
BANNED_PHRASES = (
    "in today's fast-paced world",
    "in todays fast-paced world",
    "delve into",
    "game-changer",
    "game changer",
    "revolutionize",
    "unlock the power",
    "as an ai",
    "without further ado",
    "in the ever-evolving",
    "ever-evolving landscape",
    "in conclusion, it is important to note",
    "it is important to note that",
    "needless to say",
    "at the end of the day, it",
)

# Softer filler: one can slip into a good script; two or more means the
# script is padded and fails.
FILLER_PHRASES = (
    "when it comes to",
    "in this video, we will explore",
    "in this video we will explore",
    "let's dive in",
    "lets dive in",
    "dive deep into",
    "cutting-edge",
    "state-of-the-art",
    "seamlessly integrate",
    "robust and scalable",
    "take it to the next level",
    "leverage the power",
    "harness the power",
    "in the world of",
    "plays a crucial role",
    "plays a vital role",
    "it goes without saying",
    "furthermore, it is worth noting",
    "moreover, it is worth noting",
    "welcome back to the channel",
    "smash that like button",
    "in today's digital age",
    "rapidly evolving",
    "transform the way",
    "empower developers",
)

# Scenes whose job is to restate earlier points; exact repeats there are
# structure, not filler, so they are excluded from the repetition gate.
_RECAP_KINDS = {"roadmap", "recap", "checklist"}

_STAKES_WORDS = (
    "stop", "never", "mistake", "wrong", "trap", "cost", "costs", "break",
    "breaks", "broken", "fail", "fails", "failure", "secret", "warning",
    "avoid", "lose", "losing", "slow", "slower", "faster", "hidden",
    "nobody", "everyone", "most developers", "interview", "production",
    "bug", "crash", "danger", "risk", "before you", "test", "surpris",
    "actually", "nobody tells", "quietly", "silently", "expensive",
    "waste", "painful", "hard way", "backwards", "myth", "lie",
    "stale", "staleness", "traps", "leak", "leaks", "duplicate",
    "corrupt", "vulnerable", "attack", "stolen", "breach",
    "downtime", "outage", "race", "deadlock", "abuse",
)

# Flagship checklist duration: Short 30-45s, one idea, 3 beats,
# loop. Outside the band rejects; fit by concise scripting, never
# by rushing narration.
SHORT_TARGET = (30.0, 45.0)
SHORT_HARD_MAX = 45.0
SHORT_HARD_MIN = 30.0
# Long-form bands by lesson format x duration tier. Natural
# no-rush teaching with NO filler padding (user direction): a
# complete standard lesson lands from its own grounded
# material; forcing thin lessons to an arbitrary runtime floor
# reintroduced generic elaboration templates. Deep lessons add
# worked trace/trade-off/failure scenes; coding
# demos show code from scratch plus real output. Flagship
# checklist: every demo Long lands 5-8 minutes, no padding,
# whatever its tier.
LONG_TARGET = (200.0, 480.0)        # standard lesson, grounded
LONG_DEMO_TARGET = (300.0, 480.0)   # coding-demo, flagship 5-8 min
LONG_DEEP_TARGET = (225.0, 900.0)   # deep lesson, grounded depth
LONG_DEEP_DEMO_TARGET = (300.0, 480.0)  # deep demo, same 5-8 min
LONG_DEEP = LONG_DEEP_TARGET
LONG_DEMO = LONG_DEMO_TARGET


def _check(name: str, ok: bool, detail: str, warn: bool = False) -> dict:
    entry = {"name": name, "ok": bool(ok), "detail": detail}
    if warn and ok:
        entry["level"] = "warn"
    return entry


def _normalise_sentence(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", "", text.lower()).strip()


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", (text or "").strip())
    return [p.strip() for p in parts if p.strip()]


def find_filler(text: str) -> tuple[list[str], list[str]]:
    """Return (banned hits, filler hits) found in script text."""
    lowered = (text or "").lower()
    banned = [p for p in BANNED_PHRASES if p in lowered]
    filler = [p for p in FILLER_PHRASES if p in lowered]
    return banned, filler


def find_repeated_sentences(text: str) -> list[tuple[str, int]]:
    """Sentences (>=6 words) repeated verbatim, worst first."""
    counts = Counter(
        norm for norm in (_normalise_sentence(s) for s in split_sentences(text))
        if len(norm.split()) >= 6)
    return sorted(((s, n) for s, n in counts.items() if n >= 2),
                  key=lambda item: -item[1])


def _scene_field(scene, name: str, default=""):
    if isinstance(scene, dict):
        return scene.get(name, default)
    return getattr(scene, name, default)


def _scenes_of(script) -> list:
    if script is None:
        return []
    if isinstance(script, dict):
        return list(script.get("scenes") or [])
    return list(getattr(script, "scenes", []) or [])


def _text_of(script, scenes: list, script_text: str | None) -> str:
    if script_text:
        return script_text
    if isinstance(script, str):
        return script
    if scenes:
        return " ".join(str(_scene_field(s, "narration", "")) for s in scenes)
    if script is not None:
        return str(getattr(script, "narration", "") or "")
    return ""


def _topic_info(script, topic, title, category, tags):
    """(title, category, tags) from explicit kwargs, a topic
    object/dict, or fields on the script object/dict (including a
    nested topic dict). Missing pieces come back empty."""
    sources = [topic, script]
    if isinstance(script, dict) and isinstance(
            script.get("topic"), dict):
        sources.append(script["topic"])

    def pick(name, override):
        if override:
            return override
        for source in sources:
            if source is None:
                continue
            value = (source.get(name) if isinstance(source, dict)
                     else getattr(source, name, None))
            if value:
                return value
        return override

    resolved_title = pick("title", title) or ""
    resolved_category = pick("category", category) or ""
    resolved_tags = pick("tags", tags)
    if isinstance(resolved_tags, str):
        resolved_tags = [t.strip() for t in resolved_tags.split(",")
                         if t.strip()]
    return (str(resolved_title), str(resolved_category),
            list(resolved_tags or ()))


def qa_script_content(script=None, *, script_text: str | None = None,
                      scenes: list | None = None, fmt: str | None = None,
                      technical: bool = False,
                      lesson_has_code: bool = False,
                      lesson_format: str | None = None,
                      title: str | None = None,
                      category: str | None = None,
                      tags=None, topic=None) -> dict:
    """Content gates over a script (object, dict, scenes, or raw text).

    Returns {"passed", "checks", "warnings"} in the same check shape as
    qa_video, so pipeline can merge or store it directly.

    Optional lesson_format/title/category/tags/topic are backward
    compatible additions: title/category/tags (or the same fields
    on script/topic) feed the wrong-domain gate; lesson_format is
    accepted for pipeline wiring symmetry with qa_video.
    """
    if fmt is None:
        fmt = (script.get("format") if isinstance(script, dict)
               else getattr(script, "format", None)) or "short"
    title, category, tags = _topic_info(
        script, topic, title, category, tags)
    if lesson_format is None:
        lesson_format = (
            script.get("lesson_format") if isinstance(script, dict)
            else getattr(script, "lesson_format", None)) or "standard"
    scene_list = scenes if scenes is not None else _scenes_of(script)
    text = _text_of(script, scene_list, script_text)
    checks: list[dict] = []

    # (a) Generic filler / banned phrases.
    banned, filler = find_filler(text)
    generic = generic_filler_hits(text)
    filler_ok = not banned and not generic and len(filler) < 2
    found = banned + filler + generic
    checks.append(_check(
        "no_generic_filler", filler_ok,
        ("found: " + ", ".join(found)) if found else "clean",
        warn=bool(filler) and filler_ok))

    # (b) Repeated sentences. Recap/roadmap scenes restate points by
    # design, so when scenes are known they are excluded; raw text gets
    # the stricter reading (a sentence 3+ times, or 2+ distinct repeats).
    if scene_list:
        body_text = " ".join(
            str(_scene_field(s, "narration", ""))
            for s in scene_list
            if str(_scene_field(s, "kind", "")) not in _RECAP_KINDS)
        repeats = find_repeated_sentences(body_text)
        repeated_ok = not repeats
    else:
        repeats = find_repeated_sentences(text)
        repeated_ok = not (any(n >= 3 for _, n in repeats)
                           or len(repeats) >= 2)
    checks.append(_check(
        "no_repeated_sentences", repeated_ok,
        "; ".join(f"{n}x '{s[:60]}'" for s, n in repeats[:3])
        or "no verbatim repeats"))

    # (c) Truncated bullets / on-screen text ending in "...".
    truncated: list[str] = []
    for scene in scene_list:
        candidates = list(_scene_field(scene, "bullets", ()) or ())
        candidates += [str(_scene_field(scene, "body", "") or ""),
                       str(_scene_field(scene, "heading", "") or "")]
        for item in candidates:
            item = str(item).strip()
            if item.endswith("...") or item.endswith("…"):
                truncated.append(item[:60])
        for item in list(_scene_field(scene, "bullets", ()) or ()):
            item = str(item).strip()
            if re.match(r"^\d+\s*[·.)]", item) and \
                    label_fragment_reasons(item):
                truncated.append(item[:60])
    if not scene_list:
        for line in (text or "").splitlines():
            if line.strip().endswith(("...", "…")):
                truncated.append(line.strip()[:60])
    checks.append(_check(
        "no_truncated_bullets", not truncated,
        ("truncated: " + "; ".join(truncated[:3])) if truncated
        else "no truncated on-screen text"))

    # (d) Technical long-form REQUIRES a real code scene, whether
    # or not the lesson catalogue flagged lesson_has_code: a
    # diagram/point visual alone does not teach code. Generic
    # placeholder code still fails relevant_code_only below.
    # Curiosity/facts episodes arrive with technical=False (caller
    # decides) and keep the no-code path.
    if fmt == "long" and technical:
        has_code = any(
            str(_scene_field(s, "kind", "")) in ("code", "demo_code")
            and len([ln for ln in str(_scene_field(s, "code", "") or "")
                     .splitlines() if ln.strip()]) >= 2
            for s in scene_list)
        checks.append(_check(
            "relevant_code_or_visual", has_code,
            "relevant code scene present" if has_code
            else "technical long-form has no code scene "
                 "(visual alone is not enough)"))

    if lesson_has_code:
        has_code_scene = any(
            str(_scene_field(s, "kind", "")) in ("code", "demo_code")
            and len([ln for ln in str(_scene_field(s, "code", "") or "")
                     .splitlines() if ln.strip()]) >= 2
            for s in scene_list)
        checks.append(_check(
            "code_example_required", has_code_scene,
            "relevant code example shown" if has_code_scene else
            "lesson has code but no code scene was generated"))

    # (e) Hook: first scene exists, is short, and carries stakes / a
    # number / a question.
    if scene_list:
        first = scene_list[0]
        hook_text = str(_scene_field(first, "narration", "") or "")
        hook_kind = str(_scene_field(first, "kind", "") or "")
    else:
        hook_text = split_sentences(text)[0] if split_sentences(text) else ""
        hook_kind = "hook" if hook_text else ""
    hook_words = len(hook_text.split())
    word_limit = 45 if fmt == "short" else 90
    lowered_hook = hook_text.lower()
    has_stakes = (bool(re.search(r"\d", hook_text)) or "?" in hook_text
                  or any(w in lowered_hook for w in _STAKES_WORDS))
    hook_ok = bool(hook_text) and hook_words <= word_limit and has_stakes
    if scene_list and hook_kind and hook_kind != "hook":
        hook_ok = False
    if scene_list:
        grammar = hook_grammar_reasons(hook_text) + \
            hook_grammar_reasons(str(_scene_field(
                scene_list[0], "body", "") or ""))
        checks.append(_check(
            "hook_grammar_clear", not grammar,
            "; ".join(grammar) or "hook reads clearly"))
    checks.append(_check(
        "strong_hook", hook_ok,
        f"first scene kind={hook_kind or 'none'}, {hook_words} words "
        f"(limit {word_limit}), stakes/number/question={has_stakes}"))
    # (e2) Sample23 hook-order ban: no later-point preview
    # ("Third: ...") in hook narration before point 1, and the
    # numbered point scenes run 1, 2, 3, ... in scene order.
    # teaching_density enforces the same ban for script QA.
    if scene_list:
        preview = hook_preview_reasons(scene_list)
        checks.append(_check(
            "hook_no_third_preview", not preview,
            "; ".join(preview)
            or "hook previews no later point before point 1"))
        order = points_order_reasons(scene_list)
        checks.append(_check(
            "points_in_order", not order,
            "; ".join(order)
            or "numbered points run in order from point 1"))

    # (j) Teaching quality: complete numbered points, title promise,
    # relevant code only, Subscribe+website outro, dense Shorts.
    if scene_list:
        # title/category/tags already resolved from kwargs, topic,
        # or script fields by _topic_info above.
        angle = str(getattr(script, "angle", "") or
                    (script.get("angle", "") if isinstance(script, dict)
                     else ""))
        topic_terms = content_words(
            title + " " + " ".join(
                str(_scene_field(s, "heading", "")) for s in scene_list))
        point_scenes = [s for s in scene_list
                        if str(_scene_field(s, "kind", "")) == "point"]
        if point_scenes:
            fragment_reasons = []
            for scene in point_scenes[:4]:
                body = re.sub(
                    r"^(?:one|two|three|four|five)[.:]\s+", "",
                    str(_scene_field(scene, "narration", "") or ""),
                    flags=re.IGNORECASE)
                opening = split_sentences(body)[0] if body else ""
                reasons = point_fragment_reasons(opening, topic_terms)
                if reasons:
                    fragment_reasons.append(
                        f"{_scene_field(scene, 'heading', '')}: "
                        f"{', '.join(reasons)}")
            checks.append(_check(
                "complete_numbered_points", not fragment_reasons,
                "; ".join(fragment_reasons[:3])
                or "complete teaching points"))
        if title:
            promise = title_promise_reasons(title, text, angle)
            checks.append(_check(
                "title_promise_delivered", not promise,
                "; ".join(promise) or "title promise taught"))
        relevance = []
        for scene in scene_list:
            code = str(_scene_field(scene, "code", "") or "")
            if code:
                relevance += code_relevance_reasons(code, topic_terms)
        syntax = []
        demo_code = [scene for scene in scene_list
                     if str(_scene_field(scene, "kind", ""))
                     == "demo_code"
                     and str(_scene_field(scene, "code", "") or "").strip()]
        for scene in scene_list:
            if str(_scene_field(scene, "kind", "")) == "demo_code" \
                    and scene is not (demo_code[-1] if demo_code else None):
                continue  # cumulative typing, final file is gated
            code = str(_scene_field(scene, "code", "") or "")
            if code.strip():
                syntax += code_syntax_reasons(
                    code, str(_scene_field(scene, "language", "") or ""))
        checks.append(_check(
            "code_syntax_complete", not syntax,
            "; ".join(sorted(set(syntax)))
            or "code braces/parens balanced and complete"))
        checklist = checklist_voice_screen_reasons(scene_list)
        checks.append(_check(
            "checklist_voice_screen_match", not checklist,
            "; ".join(checklist)
            or "checklist voice count matches screen"))
        intro_outro = intro_outro_exact_reasons(scene_list, fmt)
        checks.append(_check(
            "intro_outro_exact_standard", not intro_outro,
            "; ".join(intro_outro)
            or "exact standard intro/outro"))
        checks.append(_check(
            "relevant_code_only", not relevance,
            "; ".join(sorted(set(relevance)))
            or "code relevant or absent"))
        outro = str(_scene_field(scene_list[-1], "narration", "") or "")
        outro_reasons = cta_reasons(outro, fmt)
        checks.append(_check(
            "outro_subscribe_website", not outro_reasons,
            "; ".join(outro_reasons)
            or "Subscribe + website outro"))
        density = teaching_density_reasons(scene_list, fmt)
        checks.append(_check(
            "teaching_density", not density,
            "; ".join(density) or "dense concrete teaching"))
        semantic = semantic_completeness_reasons(scene_list)
        checks.append(_check(
            "semantic_completeness", not semantic,
            "; ".join(semantic[:3])
            or "subjects, mechanisms and labels complete"))
        repeated_labels = repeated_label_reasons(scene_list)
        checks.append(_check(
            "no_repeated_labels", not repeated_labels,
            "; ".join(repeated_labels[:3])
            or "labels not held across scenes"))
        caption_dup = caption_body_duplication_reasons(scene_list)
        checks.append(_check(
            "no_caption_body_duplication", not caption_dup,
            "; ".join(caption_dup[:3])
            or "body panel does not repeat captions"))
        recap_repeat = recap_repeat_reasons(scene_list)
        checks.append(_check(
            "no_recap_repeat", not recap_repeat,
            "; ".join(recap_repeat[:3])
            or "recap does not re-list labels"))
        natural = natural_teaching_reasons(scene_list, fmt)
        checks.append(_check(
            "natural_teaching_flow", not natural,
            "; ".join(natural[:3])
            or "face-to-face example, causal points, application"))
        # Flagship cinematic default: mechanism animation in every
        # scene, beat cadence + motion density, no text slides.
        board_reasons = storyboard.storyboard_reasons(
            topic, scene_list) if topic is not None else []
        board = storyboard.storyboard_for(topic) \
            if topic is not None else None
        checks.append(_check(
            "mechanism_storyboard", not board_reasons,
            "; ".join(board_reasons[:3]) or
            (f"{board['kind']} storyboard, "
             f"{len(board['steps'])} step-by-step beats"
             if board else
             "no physical mechanism storyboard needed")))
        # Visual variety (sample39): the renderer's own per-scene
        # mock kinds must not be one unrelated generic dashboard
        # (users-database "Saved") behind every beat.
        variety = []
        if topic is not None and scene_list:
            from types import SimpleNamespace

            from . import visuals as _visuals
            mock_kinds = []
            for scene in scene_list:
                probe = scene if not isinstance(scene, dict) else \
                    SimpleNamespace(
                        kind=_scene_field(scene, "kind", ""),
                        heading=_scene_field(scene, "heading", ""),
                        body=_scene_field(scene, "body", ""),
                        chapter=_scene_field(scene, "chapter", ""),
                        bullets=tuple(
                            _scene_field(scene, "bullets", ()) or ()),
                        narration=_scene_field(
                            scene, "narration", ""))
                mock_kinds.append(
                    _visuals.ui_mock_kind(probe, topic))
            variety = storyboard.visual_variety_reasons(
                topic, scene_list, mock_kinds)
        checks.append(_check(
            "visual_variety", not variety,
            "; ".join(variety[:3]) or
            "mechanism visuals vary / stage the topic mechanism"))
        flagship = visual_plan.flagship_visual_reasons(scene_list, fmt)
        summary = visual_plan.flagship_visual_summary(scene_list, fmt)
        checks.append(_check(
            "flagship_visual_motion", not flagship,
            "; ".join(flagship[:3]) or
            f"{summary['scenes']} scenes, beat "
            f"{summary['beat_interval']}s, min density "
            f"{summary['min_events_per_second']}/s, "
            f"{summary['text_slides']} text slides"))

    # (k) Wrong-domain / fragment / fake-metric gates. Explicit
    # checks here (teaching_density_reasons enforces the same set
    # when called with title/category/tags); raw text without
    # scenes is checked as one narration block.
    fragment_scenes = scene_list or (
        [{"kind": "body", "narration": text}] if text else [])
    if fragment_scenes:
        wrong_domain = wrong_domain_reasons(
            title, category, tags, text)
        checks.append(_check(
            "no_wrong_domain_claims", not wrong_domain,
            "; ".join(wrong_domain[:3])
            or "no wrong-domain runtime claims"))
        fake_metrics = fake_metric_reasons(fragment_scenes)
        fragments = [r for r in narration_fragment_reasons(
            fragment_scenes)
            if not r.startswith("fake metric:")]
        checks.append(_check(
            "no_narration_fragments", not fragments,
            "; ".join(fragments[:3])
            or "no dangling, truncated, or repeated narration"))
        checks.append(_check(
            "no_fake_metrics", not fake_metrics,
            "; ".join(fake_metrics[:3])
            or "no invented metrics"))

    return {"passed": all(c["ok"] for c in checks), "checks": checks,
            "warnings": [c["name"] for c in checks
                         if c.get("level") == "warn"]}


def duration_check(duration: float, spec: FormatSpec,
                   duration_tier: str = "standard",
                   lesson_format: str = "standard") -> dict:
    """(f) Duration gate for the format (non-preview renders).

    Long-form band by tier x lesson format: demos (any tier)
    LONG_DEMO_TARGET (300-480s, flagship checklist 5-8 min, no
    padding); deep lesson LONG_DEEP_TARGET (225-900s); standard
    LONG_TARGET (200-480s)."""
    if spec.is_short:
        low, high = SHORT_TARGET
        if not (SHORT_HARD_MIN <= duration <= SHORT_HARD_MAX):
            return _check(
                "duration", False,
                f"{duration:.1f}s outside flagship Short "
                f"{low:.0f}-{high:.0f}s band (one idea, 3 beats, "
                "loop; do not rush narration to fit)")
        return _check("duration", True,
                      f"{duration:.1f}s (flagship target "
                      f"{low:.0f}-{high:.0f}s)")
    tier = str(duration_tier or "standard").lower()
    fmt_name = str(lesson_format or "standard").lower()
    is_demo = "demo" in fmt_name
    if tier == "deep" and is_demo:
        low, high = LONG_DEEP_DEMO_TARGET
        band = "deep demo"
    elif tier == "deep":
        low, high = LONG_DEEP_TARGET
        band = "deep"
    elif is_demo:
        low, high = LONG_DEMO_TARGET
        band = "coding-demo"
    else:
        low, high = LONG_TARGET
        band = "standard"
    return _check("duration", low <= duration <= high,
                  f"{duration:.1f}s ({band} target {low / 60:g}-"
                  f"{high / 60:g} min)")


def voice_engine_check(voice_engine: str | None, publishing: bool,
                       silent: bool = False) -> dict | None:
    """(g) Only the Kokoro house voice or neural edge-tts may publish.

    Returns None when there is nothing to gate (local render, no engine
    reported) so back-compatible calls keep their old check list.
    """
    if publishing:
        ok = voice_engine in ("kokoro", "edge-tts") and not silent
        return _check(
            "voice_engine", ok,
            f"engine={voice_engine or 'unknown'}"
            + ("" if ok else " — publishing requires kokoro/edge-tts, not a "
                              "fallback/silent voice"))
    if voice_engine is None:
        return None
    ok = voice_engine in ("kokoro", "edge-tts")
    return _check("voice_engine", True,
                  f"engine={voice_engine}"
                  + ("" if ok else " (fallback voice; would fail at "
                                    "publish)"),
                  warn=not ok)


# ---------------------------------------------------------------------------
# Video gates (ffprobe + one downsampled decode)
# ---------------------------------------------------------------------------

def probe(path: Path) -> dict:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format",
         "-of", "json", str(path)], capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {(proc.stderr or '')[-400:]}")
    return json.loads(proc.stdout)


def _ffmpeg_stderr(args: list[str], timeout: int = 900) -> str:
    proc = subprocess.run(["ffmpeg", "-v", "info", *args],
                          capture_output=True, text=True, timeout=timeout)
    return proc.stderr or ""


def parse_black_duration(stderr: str) -> float:
    total = 0.0
    for match in re.finditer(r"black_duration:([0-9.]+)", stderr):
        total += float(match.group(1))
    return total


def parse_freeze_durations(stderr: str,
                           total_duration: float | None = None) -> list[float]:
    """Freeze lengths (seconds) reported by ffmpeg freezedetect.

    freezedetect only emits freeze_duration when motion resumes; a freeze
    that runs to the end of the video leaves an unmatched freeze_start,
    which is closed against ``total_duration`` when provided.
    """
    durations: list[float] = []
    open_start: float | None = None
    for match in re.finditer(r"freeze_(start|duration):\s*([0-9.]+)", stderr):
        kind, value = match.group(1), float(match.group(2))
        if kind == "start":
            open_start = value
        else:
            durations.append(value)
            open_start = None
    if open_start is not None and total_duration:
        durations.append(max(0.0, total_duration - open_start))
    return durations


def parse_volume(stderr: str) -> tuple[float | None, float | None]:
    mean = re.search(r"mean_volume:\s*(-?[0-9.]+) dB", stderr)
    peak = re.search(r"max_volume:\s*(-?[0-9.]+) dB", stderr)
    return (float(mean.group(1)) if mean else None,
            float(peak.group(1)) if peak else None)


def _stream_fps(video: dict) -> float | None:
    for key in ("avg_frame_rate", "r_frame_rate"):
        raw = str(video.get(key) or "")
        if "/" in raw:
            num, _, den = raw.partition("/")
            try:
                if float(den):
                    return round(float(num) / float(den), 3)
            except ValueError:
                continue
    return None


def qa_thumbnail(path: Path, spec: FormatSpec) -> dict:
    """Thumbnail/cover gate: exact 4K canvas, mobile-safe JPEG size.

    Canvas must equal config.THUMBNAIL_SIZES (2160x3840 Short cover,
    3840x2160 long thumbnail). Over the 2MB mobile target warns
    (desktop/API accept 50MB); over 50MB fails. visuals owns the
    drawing; this gate is the contract it must satisfy.
    """
    checks: list[dict] = []
    expected = THUMBNAIL_SIZES[spec.name]
    if not path.exists():
        checks.append(_check("thumbnail_exists", False, str(path)))
        return {"passed": False, "checks": checks, "warnings": []}
    size_bytes = path.stat().st_size
    try:
        from PIL import Image
        with Image.open(path) as image:
            actual = image.size
    except Exception as exc:  # unreadable image is a hard fail
        checks.append(_check("thumbnail_readable", False, str(exc)))
        return {"passed": False, "checks": checks, "warnings": []}
    checks.append(_check(
        "thumbnail_resolution", actual == expected,
        f"{actual[0]}x{actual[1]} (expected {expected[0]}x{expected[1]})"))
    checks.append(_check(
        "thumbnail_file_size", size_bytes <= THUMBNAIL_HARD_MAX_BYTES,
        f"{size_bytes / 1e6:.2f} MB (target <= "
        f"{THUMBNAIL_TARGET_MAX_BYTES / 1e6:.0f} MB mobile-safe, "
        f"hard max {THUMBNAIL_HARD_MAX_BYTES // 1_000_000} MB)",
        warn=size_bytes > THUMBNAIL_TARGET_MAX_BYTES))
    return {"passed": all(c["ok"] for c in checks), "checks": checks,
            "warnings": [c["name"] for c in checks
                         if c.get("level") == "warn"],
            "width": actual[0], "height": actual[1],
            "size_mb": round(size_bytes / (1024 * 1024), 2)}


def qa_instagram_derivative(path: Path) -> dict:
    """Reel derivative gate against Meta's Graph API spec.

    The 2160x3840 master itself is out of spec for Instagram
    (1920px max width, 25Mbps, 300MB, 128kbps audio); this checks
    the 1080x1920 derivative render.render_instagram_derivative
    produces from it. All limits are hard fails here — unlike the
    master, an out-of-spec Reel simply gets rejected by Meta.
    """
    checks: list[dict] = []
    if not path.exists():
        checks.append(_check("instagram_file_exists", False, str(path)))
        return {"passed": False, "checks": checks, "warnings": []}
    size_mb = path.stat().st_size / (1024 * 1024)
    info = probe(path)
    streams = info.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
    duration = float(info.get("format", {}).get("duration", 0) or 0)
    width, height = int(video.get("width", 0)), int(video.get("height", 0))
    video_mbps = int(video.get("bit_rate", 0) or 0) / 1e6
    audio_kbps = int(audio.get("bit_rate", 0) or 0) / 1000
    checks.append(_check(
        "instagram_resolution",
        (width, height) == INSTAGRAM_REEL_SIZE
        and width <= INSTAGRAM_MAX_WIDTH,
        f"{width}x{height} (expected {INSTAGRAM_REEL_SIZE[0]}x"
        f"{INSTAGRAM_REEL_SIZE[1]}, max width {INSTAGRAM_MAX_WIDTH})"))
    checks.append(_check(
        "instagram_file_size", size_mb <= INSTAGRAM_MAX_FILE_MB,
        f"{size_mb:.1f} MB (max {INSTAGRAM_MAX_FILE_MB:.0f} MB)"))
    checks.append(_check(
        "instagram_video_bitrate",
        0 < video_mbps <= INSTAGRAM_MAX_VIDEO_BITRATE_MBPS,
        f"{video_mbps:.1f} Mbps (max "
        f"{INSTAGRAM_MAX_VIDEO_BITRATE_MBPS:.0f} Mbps)"))
    checks.append(_check(
        "instagram_audio", bool(audio) and audio_kbps <= 160,
        f"{audio.get('codec_name', 'missing')} {audio_kbps:.0f} kbps "
        f"(spec 128 kbps AAC)"))
    checks.append(_check(
        "instagram_duration", 3 <= duration <= 900,
        f"{duration:.1f}s (spec 3s-15min)"))
    return {"passed": all(c["ok"] for c in checks), "checks": checks,
            "warnings": [c["name"] for c in checks
                         if c.get("level") == "warn"],
            "duration_seconds": round(duration, 2), "width": width,
            "height": height, "size_mb": round(size_mb, 2)}


def qa_video(path: Path, spec: FormatSpec, captions: list[Caption],
             preview: bool = False, silent: bool = False, *,
             script=None, script_text: str | None = None,
             scenes: list | None = None, voice_engine: str | None = None,
             publishing: bool = False,
             technical: bool = False,
             duration_tier: str = "standard",
             lesson_format: str | None = None,
             lesson_has_code: bool = False,
             title: str | None = None,
             category: str | None = None,
             tags=None, topic=None) -> dict:
    if lesson_format is None:
        lesson_format = (
            script.get("lesson_format") if isinstance(script, dict)
            else getattr(script, "lesson_format", None)) or "standard"
    checks: list[dict] = []

    def add(name: str, ok: bool, detail: str, warn: bool = False) -> None:
        checks.append(_check(name, ok, detail, warn=warn))

    size_mb = path.stat().st_size / (1024 * 1024) if path.exists() else 0.0
    add("file_exists", path.exists() and size_mb > 0.05, f"{size_mb:.2f} MB")
    if not path.exists():
        return {"passed": False, "checks": checks, "warnings": []}

    info = probe(path)
    streams = info.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
    duration = float(info.get("format", {}).get("duration", 0) or 0)
    width, height = int(video.get("width", 0)), int(video.get("height", 0))

    if preview:
        # Exact half size: a preview must never be mistaken for (or
        # pass QA as) the 4K master, and vice versa.
        add("resolution",
            (width, height) == (spec.width // 2, spec.height // 2),
            f"{width}x{height} (preview, expected "
            f"{spec.width // 2}x{spec.height // 2})")
        add("duration", duration >= 3, f"{duration:.1f}s (preview)")
    else:
        # 4K-only invariant: publish masters are exactly
        # 2160x3840 (Short) / 3840x2160 (long). Anything else —
        # including the old 1440p-class sizes — fails QA outright.
        add("resolution", (width, height) == (spec.width, spec.height),
            f"{width}x{height} (expected 4K master "
            f"{spec.width}x{spec.height})")
        checks.append(duration_check(
            duration, spec, duration_tier,
            lesson_format=lesson_format))
        fps = _stream_fps(video)
        add("frame_rate", fps is not None and abs(fps - spec.fps) < 0.6,
            f"{fps} fps (expected {spec.fps})")
    add("video_codec", video.get("codec_name") == "h264", str(video.get("codec_name")))
    add("audio_stream", bool(audio), str(audio.get("codec_name", "missing")))

    # One downsampled decode pass for black-frame, freeze and volume
    # checks (was two full-resolution decodes of the whole video). 2fps is
    # plenty to catch multi-second black/frozen sections.
    video_chain = ("scale=320:-2,fps=2,blackdetect=d=1.0:pix_th=0.10,"
                   "freezedetect=n=0.001:d=2")
    if audio:
        filter_complex = (f"[0:v]{video_chain}[v];"
                          "[0:a]volumedetect[a]")
        qa_args = ["-i", str(path), "-filter_complex", filter_complex,
                   "-map", "[v]", "-map", "[a]", "-f", "null", "-"]
    else:
        qa_args = ["-i", str(path), "-vf", video_chain,
                   "-an", "-f", "null", "-"]
    qa_stderr = _ffmpeg_stderr(qa_args)
    black = parse_black_duration(qa_stderr)
    add("no_long_black_frames", black <= max(2.0, duration * 0.05),
        f"{black:.1f}s black")

    # (h) Frozen/static sections: one long freeze, or most of the runtime
    # frozen, means the visuals are not actually animated.
    freezes = parse_freeze_durations(qa_stderr, total_duration=duration)
    longest_freeze = max(freezes, default=0.0)
    total_freeze = sum(freezes)
    # Flagship motion-density bar: ambient parallax + foreground +
    # beat (2.8s Short / 3.6s long) + mechanism animation means no
    # scene may sit still. freezedetect runs at d=2s; a freeze
    # beyond 3.0s (or >5% of runtime) is a text-slide hold and fails.
    freeze_ok = (longest_freeze <= 3.0
                 and (duration <= 0 or total_freeze <= duration * 0.05))
    add("no_frozen_sections", freeze_ok,
        f"longest freeze {longest_freeze:.1f}s, total {total_freeze:.1f}s "
        f"of {duration:.1f}s (max allowed 3.0s / 5%)",
        warn=freeze_ok and longest_freeze > 2.0)
    add("flagship_motion_density", freeze_ok,
        f"beat {visual_plan.beat_interval(spec.name)}s, longest "
        f"freeze {longest_freeze:.1f}s, frozen "
        f"{(100 * total_freeze / duration if duration else 0):.1f}% "
        f"of runtime (flagship max 3.0s / 5%)",
        warn=freeze_ok and longest_freeze > 2.0)

    mean_db, peak_db = parse_volume(qa_stderr)
    if silent:
        add("audio_level", True, "silent test mode")
    else:
        add("audio_level",
            mean_db is not None and -32 <= mean_db <= -8 and (peak_db or 0) <= 0.5,
            f"mean {mean_db} dB, peak {peak_db} dB")

    # (i) Caption coverage.
    coverage = caption_coverage(captions, duration)
    add("caption_coverage", coverage >= 0.55, f"{coverage:.0%} of runtime captioned")
    # Highest quality/size by user direction: size is reported,
    # never a failure (4K masters are deliberately large). Warnings
    # flag the practical ceilings instead: a Short master over
    # Instagram's 300MB API cap is expected (the Reel derivative is
    # the IG file, see qa_instagram_derivative), and a long master
    # over ~1.5GB endangers the GitHub artifact quota (500MB
    # included on Free plans, shared account-wide).
    size_warn = size_mb > (INSTAGRAM_MAX_FILE_MB if spec.is_short
                           else 1500.0)
    add("file_size", True, f"{size_mb:.1f} MB (no cap)", warn=size_warn)
    bitrate_mbps = (size_mb * 8 / duration) if duration > 0 else 0.0
    add("video_bitrate", True,
        f"~{bitrate_mbps:.1f} Mbps average (crf16 4K master)",
        warn=0 < bitrate_mbps < 5.0)

    # (g) Voice engine gate.
    engine_check = voice_engine_check(voice_engine, publishing, silent)
    if engine_check is not None:
        checks.append(engine_check)

    # (a)-(e) Script content gates, when the caller provides the script.
    if script is not None or script_text is not None or scenes is not None:
        content = qa_script_content(
            script, script_text=script_text, scenes=scenes,
            fmt=spec.name, technical=technical,
            lesson_has_code=lesson_has_code,
            lesson_format=lesson_format, title=title,
            category=category, tags=tags, topic=topic)
        checks.extend(content["checks"])

    return {"passed": all(c["ok"] for c in checks), "checks": checks,
            "warnings": [c["name"] for c in checks
                         if c.get("level") == "warn"],
            "duration_seconds": round(duration, 2), "width": width,
            "height": height, "size_mb": round(size_mb, 2)}
