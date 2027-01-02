"""Generalized flagship gate + deterministic self-review loop.

One gate for every Short and Long, any topic/source. Eight criteria;
any applicable failure rejects the video as ``needs_improvement``:

1. Hook in the first frame / first 2s, bold <=5-word thumbnail hook;
   Short = precious-viewers line then hook with no delay, Long = the
   full exact intro.
2. Real code / demo / mechanism proof; no text slides, no generic mock.
3. Premium cinematic motion (visual_plan + storyboard + freeze /
   motion-density video QA); no repeated labels, caption duplication
   or crowded frames.
4. Zero filler, fake metrics, truncation or fragments.
5. Exact intro/outro with a meaningful labelled comment question.
6. Watermark/brand, 4K master + thumbnail, SEO title/description/
   tags, playlist plan, AI disclosure, not-made-for-kids.
7. House voice (Kokoro am_echo) and captions that exactly match the
   narration, plus a selectable English caption track plan.
8. User approval before YouTube + Instagram publish; a Long's promo
   Short only after approval.

The latest format checklist is gated item-by-item on top: Short
30-45s / one idea / three beats / loop; Long 5-8 chapters, roadmap,
code typing, before/after, mistake, fix, exercise, mid-video hook,
end screen, thumbnail, promo-Short-after-approval; SEO / playlist /
AI disclosure / not-made-for-kids; Instagram cover + caption.

State distinction (important): ``ready_for_user_review`` requires
every applicable non-approval checklist item to pass on the rendered
(post-render) artifact. Preview generation with publishing off does
not require approval to generate, and approval pending does not block
review-readiness; ``publish_ready`` additionally requires approval.
``needs_improvement`` carries remediation reasons and must not be
sent as a ready preview/email or published to YouTube/Instagram.

Instagram delivery is the one scoped exception: a failed Reel
derivative/encode blocks Instagram only (``instagram_publish_ready``)
and never fails an otherwise gate-passing YouTube publish. The IG
cover/caption *package* is still a review-blocking checklist item.

Existing validators are reused, never re-implemented weaker:
metadata.validate_flagship_metadata, quality.qa_script_content /
qa_video check reports, visual_plan.flagship_visual_reasons,
storyboard.storyboard_reasons and teaching_qa intro/outro, comment,
repeated-label, caption-duplication and recap reasons. No video IDs
are invented; an end screen in ``planned_not_api_applied`` state is
an acceptable plan, never claimed as applied.
"""

from __future__ import annotations

import os
import re

from . import metadata as metadata_mod
from . import quality, storyboard, teaching_qa, visual_plan
from .config import FORMATS, THUMBNAIL_SIZES

MAX_REPAIR_PASSES = 2

CRITERIA = (
    (1, "hook_first_frame",
     "Hook in first frame/2s, bold <=5-word thumbnail, exact intro timing"),
    (2, "real_code_demo_mechanism",
     "Real code/demo/mechanism, no text slides or generic mock"),
    (3, "premium_cinematic_motion",
     "Premium cinematic motion, no repeated labels/caption duplication/crowd"),
    (4, "zero_filler_fake_truncation",
     "Zero filler, fake metrics, truncation or fragments"),
    (5, "exact_intro_outro_comment",
     "Exact intro/outro and meaningful labelled comment question"),
    (6, "watermark_4k_seo_playlist_disclosure",
     "Watermark, 4K, SEO, playlist, AI disclosure, not-made-for-kids"),
    (7, "house_voice_captions",
     "House voice, captions exactly match narration, selectable English captions"),
    (8, "approval_before_publish",
     "User approval before YouTube+Instagram publish; promo Short after approval"),
)

_HOUSE_VOICES = {"kokoro:am_echo", "am_echo"}
_GENERIC_MECHANISMS = {"generic", "generic_mock", "generic-mock",
                       "text_slide", "text-slide", "dashboard",
                       "app_mock", "placeholder"}
_TRUTHY = {"true", "1", "yes", "on"}


# ---------------------------------------------------------------------------
# Small plain-dict/object accessors (gate is testable without models)
# ---------------------------------------------------------------------------

def _get(obj, name, default=None):
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _scenes(script) -> list:
    if script is None:
        return []
    scenes = _get(script, "scenes", []) or []
    return list(scenes)


def _narration(script, scenes) -> str:
    if scenes:
        return " ".join(str(_get(s, "narration", "") or "").strip()
                        for s in scenes).strip()
    return str(_get(script, "narration", "") or "")


def _words(text) -> list[str]:
    return re.findall(r"[a-z0-9]+", str(text or "").lower())


def _norm(text) -> str:
    return " ".join(_words(text))


def _fmt_of(fmt, script, metadata) -> str:
    for value in (fmt, _get(script, "format"), _get(metadata, "format")):
        if value in ("short", "long"):
            return str(value)
    return "short"


def _check_map(*reports) -> dict[str, list[dict]]:
    """name -> checks, merging script/content/video QA reports."""
    merged: dict[str, list[dict]] = {}
    for report in reports:
        if not isinstance(report, dict):
            continue
        for check in report.get("checks") or []:
            if isinstance(check, dict) and check.get("name"):
                merged.setdefault(str(check["name"]), []).append(check)
    return merged


def _failed(check_map, names) -> list[str]:
    reasons = []
    for name in names:
        for check in check_map.get(name, []):
            if not check.get("ok"):
                reasons.append(f"{name}: {check.get('detail', 'failed')}")
    return list(dict.fromkeys(reasons))


def _any_failed(check_map) -> list[str]:
    reasons = []
    for name, checks in check_map.items():
        for check in checks:
            if not check.get("ok"):
                reasons.append(f"{name}: {check.get('detail', 'failed')}")
    return list(dict.fromkeys(reasons))


# ---------------------------------------------------------------------------
# Approval derivation (no workflow edits)
# ---------------------------------------------------------------------------

def _pause_publishing(env: dict) -> bool:
    return str(env.get("PAUSE_PUBLISHING") or "").strip().lower() in _TRUTHY


def derive_approval(publish=None, env: dict | None = None,
                    explicit=None) -> dict:
    """Derive user approval for this exact run without workflow edits.

    - Manual workflow run with the publish tick: the workflow only
      passes ``--publish`` when ticked, so publish + workflow_dispatch
      is approval for that exact run (PAUSE_PUBLISHING only pauses
      scheduled publishing, never a manual tick).
    - Scheduled publish counts as approval only when PAUSE_PUBLISHING
      is not true, i.e. the user has resumed automatic publishing.
      While paused, a scheduled publish request is blocked here even
      if something passes it through.
    - Local CLI ``--publish`` (no GitHub event) is explicit approval.
    - Publishing off (preview/artifact): approval is pending, which
      blocks publish_ready but never generation or review-readiness.
    """
    env = os.environ if env is None else env
    event = str(env.get("GITHUB_EVENT_NAME") or "").strip()
    pause = _pause_publishing(env)
    base = {"publish_requested": bool(publish),
            "visibility": publish if isinstance(publish, str) else None,
            "event_name": event or None,
            "pause_publishing": pause}
    if explicit is not None:
        if isinstance(explicit, dict) and "approved" in explicit:
            approved = bool(explicit.get("approved"))
            return {**base, "approved": approved,
                    "status": "approved" if approved else "pending",
                    "source": str(explicit.get("source") or "explicit"),
                    "reason": str(explicit.get("reason") or
                                  ("explicit user approval" if approved
                                   else "approval pending"))}
        approved = bool(explicit)
        return {**base, "approved": approved,
                "status": "approved" if approved else "pending",
                "source": "explicit",
                "reason": ("explicit user approval" if approved
                           else "approval pending")}
    if not publish:
        return {**base, "approved": False, "status": "pending",
                "source": "preview_no_publish",
                "reason": "publishing not requested; user approval is "
                          "still required before YouTube/Instagram "
                          "publish (generation/preview may proceed)"}
    if event == "workflow_dispatch":
        return {**base, "approved": True, "status": "approved",
                "source": "manual_workflow_publish_tick",
                "reason": "manual workflow publish tick approves this "
                          "exact run"}
    if event == "schedule":
        if pause:
            return {**base, "approved": False, "status": "paused",
                    "source": "scheduled_paused",
                    "reason": "PAUSE_PUBLISHING=true: automatic "
                              "publishing is paused and scheduled "
                              "runs are not approved to publish"}
        return {**base, "approved": True, "status": "approved",
                "source": "scheduled_resumed",
                "reason": "scheduled publish with PAUSE_PUBLISHING "
                          "not true (user resumed automatic publishing)"}
    if event or str(env.get("GITHUB_ACTIONS") or "").lower() in _TRUTHY:
        return {**base, "approved": False, "status": "pending",
                "source": "unknown_github_event",
                "reason": f"publish requested from GitHub event "
                          f"{event or 'unknown'!r}; only a manual "
                          "publish tick or a resumed schedule approves"}
    return {**base, "approved": True, "status": "approved",
            "source": "local_cli_publish",
            "reason": "local CLI --publish is explicit approval for "
                      "this run"}


def _normalise_approval(approval_context, publish, env) -> dict:
    if isinstance(approval_context, dict) and \
            "approved" in approval_context and \
            "source" in approval_context:
        # Already a derive_approval() result; trust its verdict but
        # refresh the publish/pause facts it was derived under.
        derived = derive_approval(publish, env=env,
                                  explicit=approval_context)
        derived["event_name"] = approval_context.get(
            "event_name", derived["event_name"])
        derived["pause_publishing"] = approval_context.get(
            "pause_publishing", derived["pause_publishing"])
        return derived
    return derive_approval(publish, env=env, explicit=approval_context)


# ---------------------------------------------------------------------------
# Gate evaluation
# ---------------------------------------------------------------------------

class _GateBuilder:
    def __init__(self, fmt: str, stage: str):
        self.fmt = fmt
        self.stage = stage
        self.items: list[dict] = []

    def add(self, item_id, criterion, label, status, detail,
            remediation="", blocking_scope="review", applicable=True):
        """status: pass | fail | pending | not_applicable."""
        if not applicable:
            status = "not_applicable"
        self.items.append({
            "id": item_id, "criterion": criterion, "label": label,
            "status": status, "ok": status in ("pass", "not_applicable"),
            "applicable": bool(applicable),
            "blocking_scope": blocking_scope if applicable else "none",
            "detail": detail,
            "remediation": remediation if status in ("fail", "pending")
            else "",
        })

    def reasons(self, item_id, criterion, label, reasons, pass_detail,
                remediation, blocking_scope="review", applicable=True):
        reasons = [r for r in (reasons or []) if r]
        self.add(item_id, criterion, label,
                 "fail" if reasons else "pass",
                 "; ".join(reasons[:4]) if reasons else pass_detail,
                 remediation, blocking_scope, applicable)


def _caption_entries(captions) -> list[dict]:
    entries = []
    for cap in captions or []:
        if isinstance(cap, str):
            entries.append({"start": None, "end": None, "text": cap})
        else:
            entries.append({
                "start": _get(cap, "start"), "end": _get(cap, "end"),
                "text": str(_get(cap, "text", "") or "")})
    return entries


def _voice_reasons(voice, fmt, stage, silent) -> list[str]:
    if silent:
        return ["silent render has no house voice"]
    if voice is None:
        return (["house voice not reported for rendered video"]
                if stage == "post_render" else [])
    if isinstance(voice, str):
        voice = {"voice": voice}
    choice = _get(voice, "choice") or _get(voice, "voice_choice")
    name = _get(voice, "voice") or _get(voice, "name")
    engine = _get(voice, "engine") or _get(voice, "voice_engine")
    kokoro_voice = _get(voice, "kokoro_voice")
    blend = _get(voice, "blend") or _get(voice, "kokoro_blend")
    speed = _get(voice, "kokoro_speed") or _get(voice, "speed")
    reasons = []
    if _get(voice, "silent"):
        reasons.append("silent voice")
    if choice and str(choice) != "kokoro":
        reasons.append(f"voice choice {choice!r} is not the house "
                       "Kokoro voice")
    if name and str(name) not in _HOUSE_VOICES:
        reasons.append(f"voice {name!r} is not house am_echo")
    if kokoro_voice and str(kokoro_voice) != "am_echo":
        reasons.append(f"Kokoro voice {kokoro_voice!r} is not am_echo")
    if blend:
        pairs = blend.items() if isinstance(blend, dict) else blend
        try:
            blend_map = {str(k): float(v) for k, v in pairs}
        except (TypeError, ValueError):
            blend_map = {}
        if blend_map != {"am_echo": 1.0}:
            reasons.append(f"voice blend {blend_map} is not pure am_echo")
    if engine and str(engine) != "kokoro":
        reasons.append(f"voice engine {engine!r} is not Kokoro house "
                       "voice (fallback/audition voices never publish)")
    if stage == "post_render" and not engine:
        reasons.append("rendered voice engine not reported; house "
                       "Kokoro am_echo must be verified post-render")
    expected_speed = 0.92 if fmt == "short" else 0.95
    if speed is not None:
        try:
            if abs(float(speed) - expected_speed) > 0.001:
                reasons.append(
                    f"Kokoro speed {speed} != house {expected_speed} "
                    f"for {fmt}")
        except (TypeError, ValueError):
            reasons.append(f"Kokoro speed {speed!r} is not numeric")
    if not (choice or name or engine or kokoro_voice):
        reasons.append("house voice not identified")
    return reasons


def evaluate_flagship_gate(*, fmt: str | None = None, script=None,
                           topic=None, metadata: dict | None = None,
                           chapters=None, video_qa: dict | None = None,
                           thumbnail_qa: dict | None = None,
                           thumbnail: dict | None = None,
                           captions=None, voice=None,
                           script_qa: dict | None = None,
                           content_qa: dict | None = None,
                           approval_context=None, publish=None,
                           env: dict | None = None,
                           instagram_package: dict | None = None,
                           mechanism_kind: str | None = None,
                           mock_kinds=None, stage: str = "post_render",
                           preview: bool = False,
                           silent: bool = False) -> dict:
    """Evaluate the 8-criterion flagship gate over plain data.

    ``stage="pre_render"`` gates script + metadata package only;
    rendered-artifact items are ``pending`` (they block
    ready_for_user_review, not ``pre_render_passed``).
    ``stage="post_render"`` (default) requires the rendered evidence:
    video QA, thumbnail, captions, voice engine, real Long chapters
    and (Short) the Instagram derivative package.
    """
    if stage not in ("pre_render", "post_render"):
        raise ValueError(f"stage must be pre_render|post_render, "
                         f"got {stage!r}")
    fmt = _fmt_of(fmt, script, metadata)
    post = stage == "post_render"
    scenes = _scenes(script)
    kinds = [str(_get(s, "kind", "") or "") for s in scenes]
    narration = _narration(script, scenes)
    title = str(_get(script, "title", "") or
                (metadata or {}).get("title") or "")
    content_kind = str(_get(topic, "content_kind", "") or
                       (metadata or {}).get("content_kind") or "coding")
    category = str(_get(topic, "category", "") or
                   (metadata or {}).get("category") or "")
    curiosity = content_kind == "curiosity"
    approval = _normalise_approval(approval_context, publish, env)
    gate = _GateBuilder(fmt, stage)

    # --- Reuse existing validators -------------------------------------
    if content_qa is None and scenes:
        # Always recompute content QA: a supplied script_qa report
        # must never hide filler/fake-metric/fragment failures.
        technical = (fmt == "long" and not curiosity
                     and category not in ("Tech Facts", "Career"))
        content_qa = quality.qa_script_content(
            script, fmt=fmt, technical=technical,
            lesson_has_code=bool(str(_get(topic, "code", "") or "")
                                 .strip()),
            topic=topic, title=title or None,
            category=category or None)
    qa_checks = _check_map(script_qa, content_qa)
    video_checks = _check_map(video_qa)

    metadata_validation = None
    meta_checks: dict[str, list[dict]] = {}
    if metadata is not None:
        metadata_validation = metadata_mod.validate_flagship_metadata(
            metadata, chapters=chapters if fmt == "long" else None)
        meta_checks = _check_map(metadata_validation)
    package = (metadata or {}).get("flagship_package") or {}
    if not isinstance(package, dict):
        package = {}

    structure_reasons: list[str] = []
    if script is not None and hasattr(script, "estimated_seconds"):
        try:
            from . import script as script_mod
            structure_reasons = list(
                script_mod.flagship_structure_reasons(script, topic))
        except Exception:  # noqa: BLE001 - own checks below still gate
            structure_reasons = []

    # --- Criterion 1: hook first frame/2s ------------------------------
    intro_outro = teaching_qa.intro_outro_exact_reasons(scenes, fmt) \
        if scenes else ["no scenes"]
    intro_reasons = [r for r in intro_outro
                     if "intro" in r or "hook" in r]
    first = scenes[0] if scenes else None
    first_frame_reasons = list(intro_reasons)
    if not first or kinds[:1] != ["hook"]:
        first_frame_reasons.append("first scene is not the hook scene")
    elif not (str(_get(first, "heading", "") or "").strip()
              or str(_get(first, "body", "") or "").strip()
              or (_get(first, "bullets", ()) or ())):
        first_frame_reasons.append(
            "hook has no on-screen heading/body in the first frame")
    first_frame_reasons += _failed(
        qa_checks, ["strong_hook", "hook_quality", "hook_grammar_clear",
                    "hook_no_third_preview", "open_loop", "has_hook"])
    caption_entries = _caption_entries(captions)
    if caption_entries and caption_entries[0]["start"] is not None:
        try:
            if float(caption_entries[0]["start"]) > 2.0:
                first_frame_reasons.append(
                    "first caption/hook starts after 2s")
        except (TypeError, ValueError):
            first_frame_reasons.append("first caption start not numeric")
    gate.reasons(
        "hook_first_frame_2s", 1,
        "Hook in first frame/2s; Short precious line then hook, "
        "Long full exact intro",
        list(dict.fromkeys(first_frame_reasons)),
        "hook scene first with on-screen hook; intro timing exact",
        "Open with the exact intro and the hook sentence immediately "
        "after it; put the hook on screen in frame one.")

    thumb_text = str((thumbnail or {}).get("text")
                     or (thumbnail or {}).get("thumbnail_text")
                     or (metadata or {}).get("thumbnail_text") or "")
    cover_words = (thumbnail or {}).get("cover_words")
    thumb_reasons = []
    if not 1 <= len(thumb_text.split()) <= 5:
        thumb_reasons.append(
            f"thumbnail hook {thumb_text!r} must be 1-5 bold words")
    if cover_words is not None:
        try:
            if int(cover_words) > 5:
                thumb_reasons.append(
                    f"rendered cover hook has {cover_words} words (>5)")
        except (TypeError, ValueError):
            thumb_reasons.append("rendered cover word count not numeric")
    thumb_reasons += _failed(meta_checks, ["seo_thumbnail_text"])
    gate.reasons(
        "thumbnail_hook_le5_bold", 1,
        "Bold thumbnail hook <=5 words, distinct from title",
        list(dict.fromkeys(thumb_reasons)),
        f"thumbnail hook {thumb_text!r} (<=5 words)",
        "Shorten the thumbnail hook to at most five bold words, "
        "distinct from the title.")

    # Title once, in the first frame only.
    title_reasons = []
    if title:
        title_norm = _norm(title.replace("#Shorts", ""))
        for index, scene in enumerate(scenes):
            on_screen = [_get(scene, "heading", ""),
                         _get(scene, "body", "")]
            on_screen += list(_get(scene, "bullets", ()) or ())
            hits = sum(1 for text in on_screen
                       if _norm(text) == title_norm and title_norm)
            if index == 0 and hits > 1:
                title_reasons.append(
                    "title repeated inside the first frame")
            if index > 0 and hits:
                title_reasons.append(
                    f"title repeated on screen in scene {index + 1}")
    gate.reasons(
        "title_once_first_frame", 1, "Title shown once, first frame only",
        title_reasons, "title not repeated after the first frame",
        "Show the title once in frame one; later scenes teach, "
        "they do not restate the title.")

    # --- Criterion 2: real code/demo/mechanism -------------------------
    proof_kinds = [k for k in kinds
                   if k in ("code", "demo_code", "demo_output",
                            "diagram")]
    code_scenes = [s for s in scenes
                   if str(_get(s, "kind", "")) in ("code", "demo_code")
                   and len([ln for ln in str(_get(s, "code", "") or "")
                            .splitlines() if ln.strip()]) >= 2]
    proof_reasons = []
    if fmt == "long" and not curiosity \
            and category not in ("Tech Facts", "Career"):
        if not code_scenes:
            proof_reasons.append(
                "long coding lesson has no real code-typing scene")
    elif not proof_kinds:
        proof_reasons.append("no real code/demo/mechanism proof scene")
    if curiosity and "diagram" not in kinds \
            and "demo_output" not in kinds:
        proof_reasons.append(
            "curiosity lesson has no mechanism diagram/demo scene")
    proof_reasons += _failed(
        qa_checks, ["relevant_code_or_visual", "code_example_required",
                    "relevant_code_only", "code_syntax_complete",
                    "code_syntax", "named_api_in_code",
                    "long_code_scene_required", "curiosity_diagram_visual",
                    "curiosity_no_forced_code", "demo_structure"])
    gate.reasons(
        "real_code_demo_mechanism", 2,
        "Real relevant code/demo/mechanism proof scene",
        list(dict.fromkeys(proof_reasons)),
        f"proof scenes: {', '.join(proof_kinds)}",
        "Show the topic's real code, demo output or mechanism; "
        "generic placeholder code never counts.")

    visual_reasons = visual_plan.flagship_visual_reasons(scenes, fmt) \
        if scenes else ["no scenes to animate"]
    text_slide_reasons = [r for r in visual_reasons
                          if "text slide" in r
                          or "no flagship mechanism" in r]
    board = storyboard.storyboard_for(topic) if topic is not None else None
    mech = str(mechanism_kind or (thumbnail or {}).get("cover_mechanism")
               or (package.get("instagram_cover") or {}).get(
                   "mechanism_kind") or "")
    generic_reasons = []
    if mech.lower() in _GENERIC_MECHANISMS or \
            mech in storyboard.GENERIC_MOCK_KINDS and board:
        generic_reasons.append(
            f"mechanism_kind {mech!r} is a generic mock for this topic")
    if mock_kinds and board:
        generic_reasons += storyboard.storyboard_reasons(
            topic, scenes, mock_kinds=mock_kinds)
    if mock_kinds:
        generic_reasons += storyboard.visual_variety_reasons(
            topic, scenes, mock_kinds)
    generic_reasons += _failed(qa_checks, ["visual_variety"])
    gate.reasons(
        "no_text_slides_generic_mock", 2,
        "No text slides, no generic mock",
        list(dict.fromkeys(text_slide_reasons + generic_reasons)),
        "every scene carries a topic mechanism animation",
        "Replace text-only/generic-mock scenes with the topic's own "
        "mechanism animation, typed code or demo.")

    # --- Criterion 3: premium cinematic motion -------------------------
    motion_reasons = [r for r in visual_reasons
                      if r not in text_slide_reasons]
    motion_reasons += _failed(qa_checks, ["flagship_visual_motion"])
    gate.reasons(
        "flagship_visual_plan_motion", 3,
        "Flagship visual plan: mechanism + beat cadence + motion density",
        list(dict.fromkeys(motion_reasons)),
        "visual plan motion density and beat cadence pass",
        "Add mechanism stages/kinetic reveals so every scene keeps "
        "moving at flagship density.")

    board_reasons = storyboard.storyboard_reasons(topic, scenes) \
        if topic is not None else []
    board_reasons += _failed(qa_checks, ["mechanism_storyboard"])
    gate.reasons(
        "mechanism_storyboard", 3,
        "Topic mechanism storyboard beats narrated/shown",
        list(dict.fromkeys(board_reasons)),
        (f"{board['kind']} storyboard complete" if board
         else "no physical storyboard required; code/diagram mechanism"),
        "Narrate and show every storyboard step in order.")

    if post:
        freeze_reasons = _failed(
            video_checks,
            ["no_frozen_sections", "flagship_motion_density",
             "no_long_black_frames"])
        if video_qa is None:
            freeze_reasons.append("video QA (freeze/motion) not reported")
        gate.reasons(
            "freeze_motion_video_qa", 3,
            "Rendered freeze/motion-density/black-frame QA",
            freeze_reasons, "no frozen/static sections in the render",
            "Re-render with continuous premium motion; no scene may "
            "sit still beyond the flagship freeze limit.")
    else:
        gate.add("freeze_motion_video_qa", 3,
                 "Rendered freeze/motion-density/black-frame QA",
                 "pending", "verified post-render",
                 "Render, then freeze/motion QA must pass.")

    crowd_reasons = []
    crowd_reasons += teaching_qa.repeated_label_reasons(scenes)
    crowd_reasons += teaching_qa.caption_body_duplication_reasons(scenes)
    crowd_reasons += teaching_qa.recap_repeat_reasons(scenes)
    crowd_reasons += _failed(qa_checks, ["checklist_voice_screen_match"])
    for index, scene in enumerate(scenes):
        bullets = list(_get(scene, "bullets", ()) or ())
        on_screen_words = len(" ".join(
            [str(_get(scene, "heading", "") or ""),
             str(_get(scene, "body", "") or "")]
            + [str(b) for b in bullets]).split())
        if len(bullets) > 8:
            crowd_reasons.append(
                f"scene {index + 1} crowds {len(bullets)} bullets "
                "on screen (max 8)")
        if on_screen_words > 45:
            crowd_reasons.append(
                f"scene {index + 1} crowds {on_screen_words} "
                "on-screen words (max 45)")
    gate.reasons(
        "no_repeated_labels_caption_duplication_crowd", 3,
        "No repeated labels, caption duplication or crowded frames",
        list(dict.fromkeys(crowd_reasons)),
        "labels rotate, body does not duplicate captions, frames uncrowded",
        "Rotate on-screen labels per scene, shorten body panels "
        "below the captions, and un-crowd the frame.")

    # --- Criterion 4: zero filler/fake/truncation ----------------------
    filler_reasons = _failed(qa_checks, [
        "no_generic_filler", "no_banned_phrases", "no_junk_text",
        "no_repeated_sentences", "teaching_density",
        "semantic_completeness",
        "natural_teaching_flow", "title_promise_delivered",
        "complete_numbered_points", "points_in_order",
        "no_wrong_domain_claims", "no_wrong_domain_filler",
        "curiosity_tradeoff_taught", "curiosity_bridge_to_coding",
        "curiosity_question_title", "searchable_pain_title",
        "numbered_beats", "payoff_scene", "scene_count",
        "scene_narration", "word_count", "estimated_duration",
        "title_length", "no_first_person_title", "hook_word",
        "varied_sentence_length"])
    gate.reasons(
        "zero_filler", 4, "Zero filler; complete dense natural teaching",
        filler_reasons, "no filler; teaching is complete and grounded",
        "Cut generic filler and teach the topic's concrete mechanism "
        "in complete natural sentences.")

    fake_reasons = _failed(qa_checks, ["no_fake_metrics"])
    if scenes:
        filler_reasons += teaching_qa.semantic_completeness_reasons(
            scenes)
        fake_reasons += teaching_qa.fake_metric_reasons(scenes)
    gate.reasons(
        "zero_fake_metrics", 4, "Zero fake/invented metrics",
        list(dict.fromkeys(fake_reasons)), "no invented metrics",
        "Remove invented metric bars/numbers; show the real "
        "mechanism instead.")

    truncation_reasons = _failed(qa_checks, [
        "no_truncated_bullets", "no_narration_fragments",
        "no_fragment_sentences"])
    if scenes:
        truncation_reasons += [
            r for r in teaching_qa.narration_fragment_reasons(scenes)
            if not r.startswith("fake metric:")]
    gate.reasons(
        "zero_truncation_fragments", 4,
        "Zero truncation or sentence/label fragments",
        list(dict.fromkeys(truncation_reasons)),
        "every sentence, label and bullet is complete",
        "Complete every truncated sentence/label; never cut at a "
        "word cap mid-phrase.")

    # Any other script/content QA failure also rejects (any-fail rule),
    # including checks added by script QA after this gate was written.
    gate.reasons(
        "script_content_qa_all", 4,
        "All script/content QA checks pass",
        _any_failed(qa_checks) if qa_checks else
        (["script QA not reported"] if post and not scenes else []),
        "script/content QA passed",
        "Fix every failing script/content QA check; QA-passed is "
        "necessary, never sufficient on its own.")

    # --- Format checklist structure (mapped into criteria) -------------
    duration_seconds = None
    if video_qa and video_qa.get("duration_seconds") is not None:
        try:
            duration_seconds = float(video_qa["duration_seconds"])
        except (TypeError, ValueError):
            duration_seconds = None
    estimated = None
    if script is not None and hasattr(script, "estimated_seconds"):
        try:
            estimated = float(script.estimated_seconds())
        except Exception:  # noqa: BLE001
            estimated = None

    if fmt == "short":
        structure = [r for r in structure_reasons]
        beats_reasons = []
        if kinds.count("point") != 3:
            beats_reasons.append(
                f"short needs exactly 3 beats, found "
                f"{kinds.count('point')}")
        extra = [k for k in kinds if k in
                 ("fact", "pitfall", "chapter", "roadmap", "exercise")]
        if extra:
            beats_reasons.append(
                f"extra teaching scenes break one-idea structure: "
                f"{', '.join(extra)}")
        gate.reasons(
            "short_one_idea_three_beats", 4,
            "Short: one idea, exactly three beats",
            list(dict.fromkeys(beats_reasons + [
                r for r in structure if "3 beats" in r
                or "one-idea" in r])),
            "one idea taught in three beats",
            "Teach one idea in exactly three complete beats.")
        loop_reasons = []
        if kinds.count("recap") != 1:
            loop_reasons.append(
                f"short needs exactly one loop/recap scene, found "
                f"{kinds.count('recap')}")
        if kinds and kinds[-1] != "cta":
            loop_reasons.append("short must end with the exact outro")
        gate.reasons(
            "short_loop", 4, "Short: brief loop back to the hook",
            loop_reasons, "one brief loop/recap before the outro",
            "End the teaching with one brief loop that echoes the "
            "hook/application, then the exact outro.")
        actual = duration_seconds if post else estimated
        duration_reasons = []
        if actual is None:
            duration_reasons.append("short duration not reported")
        elif not 30.0 <= actual <= 45.0:
            duration_reasons.append(
                f"short {'rendered' if post else 'estimated'} "
                f"{actual:.1f}s outside flagship 30-45s band")
        if post:
            duration_reasons += _failed(video_checks, ["duration"])
        gate.reasons(
            "short_duration_30_45", 4, "Short duration 30-45s",
            list(dict.fromkeys(duration_reasons)),
            f"short duration {actual:.1f}s in 30-45s band"
            if actual else "short duration in band",
            "Fit 30-45s by concise complete scripting; never rush "
            "the narration.")
    else:
        chapter_labels: list[str] = []
        chapter_starts: list[float] = []
        for chapter in chapters or []:
            if isinstance(chapter, dict):
                start, label = chapter.get("start"), chapter.get("label")
            else:
                try:
                    start, label = chapter
                except (TypeError, ValueError):
                    continue
            try:
                chapter_starts.append(float(start))
            except (TypeError, ValueError):
                pass
            if label:
                chapter_labels.append(str(label))
        scene_chapters = list(dict.fromkeys(
            str(_get(s, "chapter", "") or "") for s in scenes
            if str(_get(s, "chapter", "") or "").strip()))
        effective_labels = chapter_labels or scene_chapters
        chapter_reasons = []
        if not 5 <= len(effective_labels) <= 8:
            chapter_reasons.append(
                f"long needs 5-8 chapters, found "
                f"{len(effective_labels)}: {', '.join(effective_labels)}")
        if post:
            if not chapters:
                chapter_reasons.append(
                    "real Long chapter timestamps not supplied")
            elif chapter_starts[:1] != [0.0] or \
                    chapter_starts != sorted(chapter_starts) or \
                    len(set(chapter_starts)) != len(chapter_starts):
                chapter_reasons.append(
                    "Long chapters must start at 0:00 and increase")
            chapter_reasons += _failed(
                meta_checks, ["seo_description_chapters"])
        gate.reasons(
            "long_chapters_5_8", 6, "Long: 5-8 real chapters",
            list(dict.fromkeys(chapter_reasons)),
            f"{len(effective_labels)} chapters"
            + (" with real timestamps" if post and chapters
               else " planned; real timestamps verified post-render"),
            "Structure the Long into 5-8 chapters and pass the real "
            "chapter timestamps into the metadata.")

        roadmap_scenes = [s for s in scenes
                          if str(_get(s, "kind", "")) == "roadmap"]
        roadmap_reasons = []
        if not any(k == "roadmap" for k in kinds[:3]):
            roadmap_reasons.append("long roadmap missing near the start")
        for scene in roadmap_scenes:
            bullets = [str(b) for b in (_get(scene, "bullets", ()) or ())]
            if bullets and not 5 <= len(bullets) <= 8:
                roadmap_reasons.append(
                    f"roadmap lists {len(bullets)} chapters (need 5-8)")
        # A roadmap is required here; any stale no-roadmap script-QA
        # check still rejects via script_content_qa_all until fixed.
        gate.reasons(
            "long_roadmap", 4, "Long: roadmap near the start",
            roadmap_reasons, "roadmap of the 5-8 chapters up front",
            "Add an early roadmap scene listing the chapter path.")

        typing_reasons = []
        if not curiosity and category not in ("Tech Facts", "Career") \
                and not code_scenes:
            typing_reasons.append("long has no code-typing scene")
        demo_code = [s for s in scenes
                     if str(_get(s, "kind", "")) == "demo_code"]
        if demo_code and not all(
                len(str(_get(b, "code", "") or "")) >
                len(str(_get(a, "code", "") or ""))
                for a, b in zip(demo_code, demo_code[1:])):
            typing_reasons.append(
                "demo code does not grow cumulatively while typing")
        gate.reasons(
            "long_code_typing", 2, "Long: code typing on screen",
            typing_reasons,
            f"{len(code_scenes)} code-typing scene(s)"
            if code_scenes else "mechanism diagram typing equivalent",
            "Type the real code on screen, line by line.")

        text_all = " ".join(
            f"{_get(s, 'heading', '')} {_get(s, 'narration', '')} "
            f"{_get(s, 'body', '')}" for s in scenes).lower()
        before_after_reasons = []
        has_before = any(w in text_all for w in
                         ("mistake", "bad:", "bad code", "trap",
                          "pitfall", "before"))
        has_after = any(w in text_all for w in
                        ("fix", "choosing well", "rescue", "after",
                         "not spam"))
        if not has_before:
            before_after_reasons.append("long mistake/before scene missing")
        if not has_after:
            before_after_reasons.append("long fix/after scene missing")
        has_fix_code = any(
            "fix" in str(_get(s, "heading", "") or "").lower()
            or "fix_code" in [str(b) for b in
                              (_get(s, "bullets", ()) or ())]
            for s in code_scenes)
        if not curiosity and len(code_scenes) < 2 \
                and "demo_output" not in kinds \
                and not ("pitfall" in kinds and has_fix_code):
            before_after_reasons.append(
                "long before/after needs two code states, a demo "
                "output, or a mistake scene plus fix code proving "
                "the fix")
        gate.reasons(
            "long_before_after_mistake_fix", 2,
            "Long: before/after with mistake and fix",
            before_after_reasons,
            "mistake shown, then the fix proven",
            "Show the mistaken before state, then type/run the fix.")

        exercise_reasons = [] if "exercise" in kinds else \
            ["long exercise scene missing"]
        rehook_index = next(
            (i for i, s in enumerate(scenes)
             if str(_get(s, "chapter", "")) == "Re-hook"
             or "still with me" in str(
                 _get(s, "heading", "") or "").lower()), None)
        if rehook_index is None:
            exercise_reasons.append("long mid-video hook missing")
        else:
            total_words = sum(len(str(_get(s, "narration", "") or "")
                                  .split()) for s in scenes) or 1
            before_words = sum(
                len(str(_get(s, "narration", "") or "").split())
                for s in scenes[:rehook_index])
            if not 0.30 <= before_words / total_words <= 0.70:
                exercise_reasons.append(
                    f"mid-video hook at "
                    f"{before_words / total_words:.0%} of narration, "
                    "outside the middle")
        exercise_reasons += _failed(qa_checks, ["mid_video_rehook",
                                                "next_video_tease"])
        gate.reasons(
            "long_exercise_mid_hook", 4,
            "Long: exercise and mid-video hook",
            list(dict.fromkeys(exercise_reasons)),
            "exercise present; mid-video hook re-opens the loop",
            "Add a concrete exercise and a mid-video re-hook.")

        if post:
            gate.reasons(
                "long_duration_band", 4, "Long duration in tier band",
                _failed(video_checks, ["duration"])
                + ([] if duration_seconds is not None
                   else ["long duration not reported"]),
                f"long duration {duration_seconds}s in band",
                "Land the Long in its duration band with substance, "
                "never filler padding.")

    if structure_reasons:
        gate.reasons(
            "flagship_structure", 4,
            "Flagship checklist structure (script finaliser contract)",
            structure_reasons, "flagship structure complete",
            "Finalise the script into the flagship checklist "
            "structure before rendering.")

    # --- Criterion 5: exact intro/outro + comment question -------------
    outro_reasons = [r for r in intro_outro if r not in intro_reasons]
    outro_reasons += teaching_qa.cta_reasons(
        str(_get(scenes[-1], "narration", "") or "") if scenes else "",
        fmt)
    outro_reasons += teaching_qa.comment_choice_reasons(scenes)
    outro_reasons += _failed(qa_checks, [
        "intro_outro_exact_standard", "outro_subscribe_website",
        "cta_choice", "clean_cta_ending", "short_cta_links_on_screen",
        "warm_intro"])
    gate.reasons(
        "exact_intro_outro_comment_question", 5,
        "Exact intro/outro; meaningful labelled Comment 1/2/3 question",
        list(dict.fromkeys(outro_reasons)),
        "comment question, labelled 1/2/3, exact spoken outro; "
        "website/Instagram on screen + metadata",
        "Use the exact standard outro with a real comment question "
        "and concrete labelled choices.")

    # --- Criterion 6: watermark/4K/SEO/playlist/disclosure/kids --------
    spec = FORMATS[fmt]
    if post:
        watermark_reasons = []
        elements = [str(e).lower() for e in
                    ((thumbnail or {}).get("cover_elements") or ())]
        if not ((thumbnail or {}).get("watermark") is True
                or any(e in ("brand", "header", "watermark", "logo")
                       or e.startswith("brand") for e in elements)):
            watermark_reasons.append(
                "no brand watermark/header evidence on the rendered "
                "thumbnail/cover")
        gate.reasons(
            "watermark_brand", 6, "ScaleWithTech watermark/brand present",
            watermark_reasons, "brand watermark/header on cover",
            "Render the ScaleWithTech brand watermark/header on the "
            "cover and frames.")
        fourk_reasons = []
        if preview:
            fourk_reasons.append(
                "preview render is half-size, not the 4K master")
        if video_qa is None:
            fourk_reasons.append("video QA (4K resolution) not reported")
        else:
            if (video_qa.get("width"), video_qa.get("height")) != \
                    (spec.width, spec.height):
                fourk_reasons.append(
                    f"master {video_qa.get('width')}x"
                    f"{video_qa.get('height')} is not 4K "
                    f"{spec.width}x{spec.height}")
            fourk_reasons += _failed(video_checks, ["resolution",
                                                    "frame_rate",
                                                    "video_codec",
                                                    "audio_stream",
                                                    "file_exists"])
        thumb_dims = None
        if thumbnail_qa and thumbnail_qa.get("width"):
            thumb_dims = (thumbnail_qa.get("width"),
                          thumbnail_qa.get("height"))
        elif thumbnail and thumbnail.get("width"):
            thumb_dims = (thumbnail.get("width"), thumbnail.get("height"))
        if thumb_dims != THUMBNAIL_SIZES[fmt]:
            fourk_reasons.append(
                f"thumbnail/cover {thumb_dims} is not "
                f"{THUMBNAIL_SIZES[fmt]}")
        if thumbnail_qa is not None:
            fourk_reasons += _failed(_check_map(thumbnail_qa),
                                     ["thumbnail_resolution",
                                      "thumbnail_exists",
                                      "thumbnail_readable",
                                      "thumbnail_file_size"])
        elif thumbnail is None:
            fourk_reasons.append("thumbnail QA not reported")
        gate.reasons(
            "master_thumbnail_4k", 6,
            f"4K master {spec.width}x{spec.height} and 4K thumbnail",
            list(dict.fromkeys(fourk_reasons)),
            f"4K master and thumbnail at {spec.width}x{spec.height}",
            "Render the exact 4K master and 4K thumbnail; previews "
            "are never publishable.")
        gate.reasons(
            "video_qa_all", 3, "All rendered video QA checks pass",
            _any_failed(video_checks) if video_qa is not None
            else ["video QA not reported"],
            "video QA passed",
            "Fix every failing rendered-video QA check.")
    else:
        gate.add("watermark_brand", 6,
                 "ScaleWithTech watermark/brand present", "pending",
                 "verified on the rendered cover/frames",
                 "Render with the brand watermark/header.")
        gate.add("master_thumbnail_4k", 6,
                 f"4K master {spec.width}x{spec.height} and 4K thumbnail",
                 "pending", "verified post-render",
                 "Render the exact 4K master and thumbnail.")
        gate.add("video_qa_all", 3, "All rendered video QA checks pass",
                 "pending", "verified post-render",
                 "Rendered video QA must pass in full.")

    def meta_item(item_id, label, names, remediation,
                  criterion=6, applicable=True):
        if metadata is None:
            gate.add(item_id, criterion, label,
                     "fail" if post else "pending",
                     "metadata package not supplied",
                     remediation, applicable=applicable)
            return
        reasons = _failed(meta_checks, names)
        if not post and fmt == "long" and not chapters:
            # Real chapter timestamps exist only after TTS durations;
            # the planned 5-8 chapters gate above, timestamps post.
            reasons = [r for r in reasons
                       if not r.startswith("seo_description_chapters")]
        gate.reasons(item_id, criterion, label, reasons,
                     f"{label}: pass", remediation,
                     applicable=applicable)

    meta_item("metadata_flagship_package",
              "Flagship metadata package present and default",
              ["flagship_package_present", "flagship_default"],
              "Build metadata through build_metadata so the gated "
              "flagship package is embedded.")
    meta_item("seo_title_description_tags",
              "SEO title/description/tags/thumbnail text",
              [n for n in meta_checks if n.startswith("seo_")],
              "Fix SEO title, description hook/bullets/chapters, "
              "tags and thumbnail text to the validator contract.")
    meta_item("playlist_plan", "Category playlist plan",
              ["flagship_playlist_plan",
               "seo_description_series_playlist"],
              "Plan the exact category playlist(s) from "
              "playlist_titles_for in package and description.")
    meta_item("ai_disclosure_synthetic",
              "Exact AI disclosure and synthetic-media flag",
              ["flagship_ai_disclosure",
               "flagship_contains_synthetic_media",
               "seo_description_ai_disclosure"],
              "Carry the exact AI disclosure in package and "
              "description with contains_synthetic_media=True.")
    meta_item("not_made_for_kids", "Not made for kids audience",
              ["flagship_self_declared_made_for_kids",
               "flagship_audience"],
              "Set self_declared_made_for_kids=False and audience="
              "not_made_for_kids.")
    if fmt == "long":
        end_screen = package.get("end_screen") or \
            (metadata or {}).get("end_screen") or {}
        end_reasons = _failed(meta_checks, ["flagship_end_screen"])
        if isinstance(end_screen, dict) and end_screen:
            status = str(end_screen.get("status") or "")
            if status not in ("planned_not_api_applied", "applied"):
                end_reasons.append(
                    f"end screen status {status!r} must be "
                    "planned_not_api_applied (the API cannot apply "
                    "it) or applied with evidence")
        gate.reasons(
            "long_end_screen_plan", 6,
            "Long end screen plan (next lesson/subscribe/playlist/"
            "website-Instagram)",
            list(dict.fromkeys(end_reasons)),
            "end screen planned_not_api_applied; not claimed applied",
            "Plan next lesson, subscribe, playlist/series and "
            "website/Instagram end-screen elements; never invent a "
            "next-video ID.")
    else:
        gate.add("long_end_screen_plan", 6, "Long end screen plan",
                 "not_applicable", "Shorts have no end screen",
                 applicable=False)

    # Instagram cover/caption package (Short) / promo plan (Long).
    ig_package = instagram_package or {}
    if fmt == "short":
        cover_reasons = _failed(meta_checks, ["flagship_instagram_cover"])
        cover = ig_package.get("cover") or package.get(
            "instagram_cover") or (metadata or {}).get(
                "instagram_cover") or {}
        if post and ig_package and not (
                ig_package.get("cover_path")
                or (isinstance(cover, dict) and cover.get("path"))):
            cover_reasons.append("Instagram reel cover file not planned")
        gate.reasons(
            "instagram_cover", 6,
            "Instagram cover spec (safe crops, <=5-word hook)",
            list(dict.fromkeys(cover_reasons)),
            "IG cover reel-cover.jpg with safe-crop boxes",
            "Ship the 2160x3840 reel cover with key content inside "
            "the grid/feed safe crops.")
        caption_reasons = _failed(
            meta_checks,
            [n for n in meta_checks
             if n.startswith("instagram_caption_")])
        ig_caption = ig_package.get("caption") or \
            (metadata or {}).get("instagram_caption")
        if ig_caption:
            validation = metadata_mod.validate_instagram_caption(
                str(ig_caption),
                marker=str((metadata or {}).get("marker") or "") or None)
            caption_reasons += validation["blocking_reasons"]
        gate.reasons(
            "instagram_caption", 6,
            "Instagram caption (hook, comment question, handles, "
            "hashtags, marker)",
            list(dict.fromkeys(caption_reasons)),
            "IG caption passes the caption validator",
            "Fix the IG caption: hook first, Comment 1/2/3 question, "
            "handles, website, <=5 hashtags, duplicate marker.")
    else:
        gate.add("instagram_cover", 6, "Instagram cover spec",
                 "not_applicable",
                 "Long is YouTube-only; its promo Short carries the "
                 "IG cover plan", applicable=False)
        gate.add("instagram_caption", 6, "Instagram caption",
                 "not_applicable",
                 "Long is YouTube-only; its promo Short carries the "
                 "IG caption plan", applicable=False)

    # --- Criterion 7: house voice + captions ---------------------------
    gate.reasons(
        "house_voice_am_echo", 7,
        "House voice: pure Kokoro am_echo, same both formats",
        _voice_reasons(voice, fmt, stage, silent),
        "pure Kokoro am_echo house voice",
        "Use exactly the house Kokoro am_echo voice; audition/"
        "fallback/silent voices never pass the flagship gate.")

    if caption_entries or post:
        caption_reasons = []
        if not caption_entries:
            caption_reasons.append("captions not supplied for the render")
        else:
            caption_words = _words(" ".join(
                e["text"] for e in caption_entries))
            narration_words = _words(narration)
            if caption_words != narration_words:
                caption_reasons.append(
                    "caption text does not exactly match narration "
                    f"({len(caption_words)} caption words vs "
                    f"{len(narration_words)} narration words)")
            starts = [e["start"] for e in caption_entries
                      if e["start"] is not None]
            ends = [e["end"] for e in caption_entries
                    if e["end"] is not None]
            if len(starts) == len(caption_entries):
                if starts != sorted(starts):
                    caption_reasons.append("caption starts not monotonic")
                for entry in caption_entries:
                    try:
                        if float(entry["end"]) <= float(entry["start"]):
                            caption_reasons.append(
                                "caption with non-positive duration")
                            break
                    except (TypeError, ValueError):
                        caption_reasons.append(
                            "caption timing not numeric")
                        break
            if duration_seconds and ends:
                try:
                    if max(float(e) for e in ends) > \
                            duration_seconds + 1.0:
                        caption_reasons.append(
                            "captions run past the video duration")
                except (TypeError, ValueError):
                    pass
            caption_reasons += _failed(video_checks,
                                       ["caption_coverage"])
        gate.reasons(
            "captions_exactly_match_narration", 7,
            "Burned/SRT captions exactly match narration",
            list(dict.fromkeys(caption_reasons)),
            "caption words exactly match narration, timed in order",
            "Regenerate captions from the exact narration text; "
            "no paraphrase, omission or drift.")
    else:
        gate.add("captions_exactly_match_narration", 7,
                 "Burned/SRT captions exactly match narration",
                 "pending", "verified against rendered captions",
                 "Captions must be derived from the exact narration.")

    meta_item("selectable_english_captions",
              "Selectable English caption track plan",
              ["flagship_captions"],
              "Plan/upload the selectable English (en) SRT caption "
              "track, not burned-only captions.", criterion=7)
    # --- Criterion 8: approval + promo + IG delivery -------------------
    gate.add(
        "user_approval_before_publish", 8,
        "User approval before YouTube + Instagram publish",
        "pass" if approval["approved"] else "pending",
        approval["reason"],
        "Wait for user approval (manual publish tick, resumed "
        "schedule, or local --publish) before publishing.",
        blocking_scope="publish")

    promo = package.get("promo_short") or \
        (metadata or {}).get("promo_short") or {}
    if fmt == "long":
        promo_reasons = _failed(meta_checks, ["flagship_promo_short"])
        if isinstance(promo, dict) and promo.get("eligible") is True \
                and not approval["approved"]:
            promo_reasons.append(
                "promo Short is eligible without user approval")
        gate.reasons(
            "promo_short_after_approval", 8,
            "Long promo Short only after approval",
            list(dict.fromkeys(promo_reasons)),
            (f"promo Short {promo.get('status')}, eligible="
             f"{promo.get('eligible')}"),
            "Keep the promo Short awaiting_approval until the Long "
            "is approved; mint its marker only then.")
    else:
        gate.add("promo_short_after_approval", 8,
                 "Long promo Short only after approval",
                 "not_applicable", "Shorts are not promo Shorts",
                 applicable=False)

    if fmt == "short":
        derivative = ig_package.get("derivative") or {}
        if not post:
            gate.add("instagram_derivative_delivery", 8,
                     "Instagram 1080x1920 derivative + cover + caption "
                     "delivery", "pending",
                     "derivative encoded from the 4K master post-render",
                     "Encode and QA the 1080x1920 Reel derivative; "
                     "never send the 4K master to Instagram.",
                     blocking_scope="instagram")
        else:
            derivative_reasons = []
            status = str(derivative.get("status") or "")
            if status != "rendered":
                derivative_reasons.append(
                    f"Instagram derivative {status or 'missing'}: "
                    f"{derivative.get('reason', 'not rendered')}")
            qa = derivative.get("qa") or {}
            if qa and not qa.get("passed"):
                derivative_reasons.append(
                    "Instagram derivative failed spec QA")
            if derivative.get("width") not in (None, 1080) or \
                    derivative.get("height") not in (None, 1920):
                derivative_reasons.append(
                    "Instagram derivative is not 1080x1920")
            gate.reasons(
                "instagram_derivative_delivery", 8,
                "Instagram 1080x1920 derivative + cover + caption "
                "delivery",
                derivative_reasons,
                "1080x1920 Reel derivative rendered and QA-passed",
                "Fix the Reel derivative; this blocks Instagram "
                "only, never an otherwise passing YouTube publish.",
                blocking_scope="instagram")
    else:
        gate.add("instagram_derivative_delivery", 8,
                 "Instagram derivative delivery", "not_applicable",
                 "Long-form is YouTube-only", applicable=False)

    # --- Aggregate ------------------------------------------------------
    items = gate.items
    review_items = [i for i in items if i["applicable"]
                    and i["blocking_scope"] == "review"]
    review_failures = [i for i in review_items if i["status"] == "fail"]
    review_pending = [i for i in review_items
                      if i["status"] == "pending"]
    pre_render_passed = not review_failures
    ready = post and pre_render_passed and not review_pending
    publish_ready = bool(ready and approval["approved"])
    ig_items = [i for i in items if i["applicable"]
                and i["blocking_scope"] == "instagram"]
    ig_blocked = [i for i in ig_items if i["status"] != "pass"]
    instagram_publish_ready = bool(
        fmt == "short" and publish_ready and not ig_blocked)

    if ready:
        state = "ready_for_user_review"
    elif not post and pre_render_passed:
        state = "pre_render_passed"
    else:
        state = "needs_improvement"

    def reason_lines(selected):
        return [f"{i['id']}: {i['detail']}" for i in selected]

    # Pre-render pending items are not failures: they block
    # ready_for_user_review (post-render evidence) but not
    # pre_render_passed, so they are reported separately.
    blocking = reason_lines(
        review_failures + (review_pending if post else []))
    pending_reasons = reason_lines(review_pending)
    publish_blocking = reason_lines(review_failures + review_pending)
    if not approval["approved"]:
        publish_blocking.append(
            f"user_approval_before_publish: {approval['reason']}")
    remediation = [{
        "item": i["id"], "criterion": i["criterion"],
        "status": i["status"], "reason": i["detail"],
        "remediation": i["remediation"],
        "blocking_scope": i["blocking_scope"],
    } for i in items if i["applicable"] and i["status"] in
        ("fail", "pending")]

    criteria = []
    for number, criterion_id, label in CRITERIA:
        own = [i for i in items if i["criterion"] == number
               and i["applicable"]]
        if any(i["status"] == "fail" and
               i["blocking_scope"] == "review" for i in own):
            status = "fail"
        elif any(i["status"] in ("fail", "pending") for i in own):
            status = "pending"
        else:
            status = "pass"
        criteria.append({
            "id": number, "name": criterion_id, "label": label,
            "status": status, "ok": status == "pass",
            "reasons": [f"{i['id']}: {i['detail']}" for i in own
                        if i["status"] in ("fail", "pending")],
            "items": [i["id"] for i in own],
        })

    promo_state = {
        "applicable": fmt == "long",
        "status": (promo.get("status") if isinstance(promo, dict)
                   else None),
        "eligible": bool(isinstance(promo, dict)
                         and promo.get("eligible")),
        "awaiting_approval": bool(
            fmt == "long" and isinstance(promo, dict)
            and promo.get("status") == "awaiting_approval"
            and promo.get("eligible") is not True),
    }
    end_screen = package.get("end_screen") or \
        (metadata or {}).get("end_screen") or {}
    return {
        "format": fmt,
        "stage": stage,
        "state": state,
        "passed": ready,
        "pre_render_passed": pre_render_passed,
        "ready_for_user_review": ready,
        "publish_ready": publish_ready,
        "youtube_publish_ready": publish_ready,
        "instagram_publish_ready": instagram_publish_ready,
        "needs_improvement": state == "needs_improvement",
        "criteria": criteria,
        "checklist": items,
        "blocking_reasons": blocking,
        "pending_reasons": pending_reasons,
        "publish_blocking_reasons": publish_blocking,
        "instagram_blocking_reasons": reason_lines(ig_blocked),
        "remediation_reasons": blocking,
        "remediation": remediation,
        "approval": approval,
        "promo_short": promo_state,
        "end_screen": {
            "applicable": fmt == "long",
            "status": (end_screen.get("status")
                       if isinstance(end_screen, dict) else None),
            "applied": bool(isinstance(end_screen, dict)
                            and end_screen.get("status") == "applied"),
        },
        "metadata_validation": metadata_validation,
        "mechanism_kind": mech or None,
        "distinction": (
            "ready_for_user_review = every applicable non-approval "
            "checklist item passes on the rendered artifact; "
            "publish_ready additionally requires user approval. "
            "Preview generation publish-off needs no approval to "
            "generate."),
    }


# ---------------------------------------------------------------------------
# Deterministic self-review / repair loop
# ---------------------------------------------------------------------------

def script_signature(script) -> tuple:
    """Content signature used to detect a no-op repair pass."""
    scenes = _scenes(script)
    return (
        str(_get(script, "format", "") or ""),
        str(_get(script, "title", "") or ""),
        str(_get(script, "narration", "") or "")
        if not scenes else "",
        tuple((str(_get(s, "kind", "") or ""),
               str(_get(s, "heading", "") or ""),
               str(_get(s, "narration", "") or ""),
               str(_get(s, "body", "") or ""),
               tuple(str(b) for b in (_get(s, "bullets", ()) or ())),
               str(_get(s, "code", "") or ""))
              for s in scenes),
    )


def run_self_review(initial_script, *, evaluate, repair=None,
                    fallback=None, max_repair_passes=MAX_REPAIR_PASSES,
                    repair_first=False, initial_label="initial",
                    fallback_label="fallback_curated") -> dict:
    """Bounded deterministic self-review loop.

    ``evaluate(script)`` returns a payload dict carrying ``gate``
    (a pre-render evaluate_flagship_gate result) plus anything the
    caller needs (metadata, script QA...). ``repair(script)`` returns
    a repaired script (pipeline: script.finalise_flagship_script).
    ``fallback()`` returns a curated script, used only when the
    initial script still fails after bounded repair passes; the
    fallback gets its own bounded repair passes. Never loops forever:
    at most ``1 + max_repair_passes`` evaluations per script source,
    and a repair that changes nothing stops that source early.
    """
    history: list[dict] = []

    def review(script, label, first_repair):
        current = script
        action = f"{label}_finalise" if first_repair else label
        if first_repair and repair is not None:
            repaired = repair(current)
            if repaired is not None:
                current = repaired
        payload = evaluate(current)
        gate = payload.get("gate") or payload
        history.append({
            "source": label, "action": action, "pass": 0,
            "pre_render_passed": bool(gate.get("pre_render_passed")),
            "state": gate.get("state"),
            "blocking_reasons": list(
                gate.get("blocking_reasons") or [])[:8],
        })
        passes = 0
        while not gate.get("pre_render_passed") \
                and repair is not None and passes < max_repair_passes:
            before = script_signature(current)
            repaired = repair(current)
            passes += 1
            if repaired is None or \
                    script_signature(repaired) == before:
                history.append({
                    "source": label, "action": "repair_no_change",
                    "pass": passes, "pre_render_passed": False,
                    "state": gate.get("state"),
                    "blocking_reasons": list(
                        gate.get("blocking_reasons") or [])[:8],
                })
                break
            current = repaired
            payload = evaluate(current)
            gate = payload.get("gate") or payload
            history.append({
                "source": label, "action": "repair_finalise",
                "pass": passes,
                "pre_render_passed": bool(
                    gate.get("pre_render_passed")),
                "state": gate.get("state"),
                "blocking_reasons": list(
                    gate.get("blocking_reasons") or [])[:8],
            })
        return current, payload, gate

    script, payload, gate = review(initial_script, initial_label,
                                   repair_first)
    used_fallback = False
    if not gate.get("pre_render_passed") and fallback is not None:
        fallback_script = fallback()
        if fallback_script is not None:
            used_fallback = True
            script, payload, gate = review(
                fallback_script, fallback_label, False)
    return {"script": script, "payload": payload, "gate": gate,
            "history": history, "used_fallback": used_fallback,
            "pre_render_passed": bool(gate.get("pre_render_passed"))}
