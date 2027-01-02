"""End-to-end pipeline: topic -> script -> voice -> render -> QA -> publish.

Dual-platform: a public Short publishes to YouTube Shorts AND Instagram
Reels (@scalewithtech.daily, instagram.py); the two outcomes are
independent and both are reported in result.json / the job summary.

Owner email notifications (notify.py, Gmail SMTP): one mail after
generation completes, a second with the YouTube link (plus Instagram
status) after publishing. Fail-soft — email can never fail a run.

Flagship gate (flagship_gate.py): every script is finalised and
self-reviewed pre-render (bounded repair passes; LLM scripts fall
back to curated), then the rendered artifact is gated post-render
against the 8 criteria + Short/Long checklist. Only
ready_for_user_review artifacts are emailed as ready;
publish_ready additionally requires derived user approval (manual
publish tick / resumed schedule / local --publish; the
PAUSE_PUBLISHING pause is never lifted here). Any gate/approval
fail keeps the artifact in needs_improvement with remediation
reasons and blocks YouTube + Instagram; an Instagram derivative
failure alone blocks Instagram only.

Topic selection (never runs out of content): the content mix is
decided first, deterministically by date+slot (topics.content_kind_for):
Shorts/Reels exactly 70% JS/frameworks/coding + 30% generic tech
curiosity (one rotating slot on nine of every ten days), long-form mostly
coding with 12.5% curiosity bridge episodes (never on coding-demo
days). No random drift: pool draws, manual-rerun rotation and the
uniqueness advance all operate within the slot's kind.

Coding slots: a quality pool of 200 candidates is curated per run —
scored trending topics from free public sources (trending.py, wide
fetch across HN/dev.to/GitHub/RSS, brand-safety filtered, deduped),
topped up with evergreen/curated backup (evergreen.py) when trending
is thin — then ordered by quality-weighted random selection.
Curiosity slots: a 200-candidate pool from the generic catalogue
(curiosity_data.py, 144 entries x 6 angles) in deterministic
permutation order; trending is not fetched. Scheduled slots seed
the draw by date+slot (reproducible); manual reruns rotate within
the kind by run number so the same video never regenerates and the
ratio never changes. Manual --topic and explicit --source trending
override the slot kind deliberately.

Uniqueness: ONLY published/uploaded YouTube videos count as duplicates
(user clarification 2027-01-01). Generated-but-unpublished samples/
artifacts are never excluded and no generated-history registry is kept;
manual rotation (not exclusion) is what varies publish-off reruns. When
publishing is intended and YouTube credentials are available, channel
uploads are fetched once (quota-aware cap) and candidates are checked
before generation — a repeat of an uploaded video advances to the next
candidate.
The upload-time gate re-checks marker/fingerprint/topic/title similarity
and refuses repeats. Every video also gets a deterministic visual variant
seeded by format+slug+date+slot+angle.

Manual reruns rotate: scheduled slots stay deterministic (date+slot),
but a manual workflow_dispatch run offsets the candidate pool by
GITHUB_RUN_NUMBER (+ run attempt), so pressing "Run workflow" again
generates a different topic/video instead of re-rendering the same
trending pick (uniqueness only ever compared against *published*
videos, so publish-off samples used to repeat forever). An explicit
--topic stays exact; only its visual/music seed varies by run.
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import random
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from . import (catalogue30k, demos, evergreen, flagship_gate, instagram, llm, metadata as metadata_mod, music as music_mod,
               notify, prosody, quality, render, script as script_mod, storyboard, trending, tts, visuals)
from .captions import build_captions, to_srt
from .config import (FORMATS, THUMBNAIL_JPEG_QUALITY,
                     THUMBNAIL_TARGET_MAX_BYTES, scene_gap_seconds,
                     variant_for_seed, variant_seed)
from .models import Topic
from .topics import (CURIOSITY_ANGLES, content_kind_for, curiosity_pick,
                     is_coding_topic, resolve_manual_topic, rotation_pick)

log = logging.getLogger(__name__)

MAX_CANDIDATE_ATTEMPTS = 10
POOL_TARGET = trending.POOL_TARGET  # 200 quality candidates per run


def instagram_step(fmt: str, publish: str | None, youtube_status: str,
                   video_path: Path, meta: dict, publisher=None,
                   env: dict | None = None) -> dict:
    """Dual-platform decision + attempt for one Short. Never raises.

    Policy: Instagram publishes only alongside a PUBLIC YouTube release.
    Private/unlisted/manual-preview runs skip Instagram (a Reel cannot be
    private, so previewing on YouTube must not leak to Instagram). A
    YouTube quota deferral does not block Instagram (platforms are
    independent; the marker duplicate guard prevents a double-post when
    YouTube later succeeds), but a YouTube uniqueness refusal does —
    that episode was judged a repeat. Instagram failure is reported in
    the result/summary and never fails the run or YouTube.
    """
    if fmt != "short":
        return {"platform": "instagram", "status": "skipped",
                "reason": "long-form is YouTube-only; Reels get the Short"}
    if not publish:
        return {"platform": "instagram", "status": "skipped",
                "reason": "publishing not requested (artifact/preview only)"}
    if publish != "public":
        return {"platform": "instagram", "status": "skipped",
                "reason": f"YouTube visibility is {publish!r}; Instagram "
                          "publishes only alongside a public YouTube "
                          "release (Reels have no private mode)"}
    if youtube_status == "duplicate_refused":
        return {"platform": "instagram", "status": "skipped",
                "reason": "YouTube uniqueness gate refused this episode "
                          "as a repeat; Instagram held too"}
    env = os.environ if env is None else env
    cover_url = (env.get("IG_COVER_URL") or "").strip() or None
    publish_reel = publisher or instagram.publish_reel
    try:
        return publish_reel(video_path, meta.get("instagram_caption", ""),
                            meta.get("marker", ""), env=env,
                            cover_url=cover_url)
    except Exception as exc:  # noqa: BLE001 - IG must never fail the run
        log.error("Instagram step failed unexpectedly: %s", exc)
        return {"platform": "instagram", "status": "failed",
                "reason": f"unexpected Instagram error "
                          f"({type(exc).__name__}: {exc})"}


def save_thumbnail_jpeg(image, path: Path) -> dict:
    """Save a 4K cover/thumbnail JPEG at <=2MB (mobile-safe).

    Canvas is never shrunk (config.THUMBNAIL_SIZES); JPEG quality
    steps down from THUMBNAIL_JPEG_QUALITY until the file fits the
    target (desktop/API accept 50MB, mobile 2MB, IG cover 8MB).
    Returns result metadata for result.json.
    """
    quality = THUMBNAIL_JPEG_QUALITY
    data = b""
    while True:
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=quality)
        data = buffer.getvalue()
        if len(data) <= THUMBNAIL_TARGET_MAX_BYTES or quality <= 40:
            break
        quality -= 5
    path.write_bytes(data)
    return {"path": str(path), "width": image.width,
            "height": image.height, "bytes": len(data),
            "size_mb": round(len(data) / (1024 * 1024), 2),
            "jpeg_quality": quality}


def instagram_derivative_step(fmt: str, video_path: Path, out_dir: Path,
                              *, preview: bool = False,
                              video_qa_passed: bool = True,
                              renderer=None, qa=None) -> dict:
    """Render output instagram-reel.mp4 from the 4K Short master.

    Runs after qa_video on the master: Instagram's Graph API cannot
    take the 2160x3840 master (1920px/25Mbps/300MB/128kbps caps), so
    the Reel file is render.render_instagram_derivative's 1080x1920
    encode, gated by quality.qa_instagram_derivative. YouTube always
    keeps the master. Never raises: a derivative failure is reported
    in result metadata and blocks only Instagram (the master must
    never be passed to the IG step as a fallback).
    """
    if fmt != "short":
        return {"status": "skipped", "path": None,
                "reason": "long-form is YouTube-only; Reels get the Short"}
    if preview:
        return {"status": "skipped", "path": None,
                "reason": "preview render (half-size) is never published; "
                          "derivative is made from the 4K master only"}
    if not video_qa_passed:
        return {"status": "skipped", "path": None,
                "reason": "master video QA failed; derivative not rendered"}
    out = out_dir / "instagram-reel.mp4"
    render_derivative = renderer or render.render_instagram_derivative
    qa_derivative = qa or quality.qa_instagram_derivative
    try:
        render_derivative(video_path, out)
        report = qa_derivative(out)
    except Exception as exc:  # noqa: BLE001 - IG must never fail the run
        log.error("Instagram derivative failed: %s", exc)
        return {"status": "failed", "path": None,
                "reason": f"derivative render/QA failed "
                          f"({type(exc).__name__}: {exc})"}
    result = {"status": "rendered" if report.get("passed") else "failed",
              "path": str(out) if report.get("passed") else None,
              "qa": report,
              "width": report.get("width"), "height": report.get("height"),
              "size_mb": report.get("size_mb"),
              "duration_seconds": report.get("duration_seconds")}
    if not report.get("passed"):
        result["reason"] = ("derivative failed Instagram spec QA; "
                            "master not substituted (out of Meta spec)")
    return result


def playlist_step(fmt: str, publish: str | None, youtube_status: str,
                  video_id: str | None, category: str | None,
                  is_coding_demo: bool = False, adder=None,
                  env: dict | None = None) -> dict:
    """File a published video into its category playlist(s). Never raises.

    Policy: only a successful PUBLIC YouTube release is filed (a
    private/unlisted preview must not surface in a public playlist).
    Long-form goes to its category playlist (coding demos also to
    "Coding Demos"); Shorts go to "Shorts". Playlists are created on
    first use. Failure is reported in result.json / summary / publish
    email and never fails the publish.
    """
    if not publish:
        return {"status": "skipped", "playlists": [],
                "reason": "publishing not requested (artifact/preview only)"}
    if publish != "public":
        return {"status": "skipped", "playlists": [],
                "reason": f"YouTube visibility is {publish!r}; playlists "
                          "are public, so only public releases are filed"}
    if youtube_status != "published" or not video_id:
        return {"status": "skipped", "playlists": [],
                "reason": f"YouTube publishing did not succeed "
                          f"(status: {youtube_status})"}
    add = adder
    if add is None:
        from .youtube import add_video_to_playlists as add
    try:
        return add(video_id, fmt, category=category,
                   is_coding_demo=is_coding_demo, env=env)
    except Exception as exc:  # noqa: BLE001 - playlists never fail a run
        log.error("Playlist step failed unexpectedly: %s", exc)
        return {"status": "failed", "playlists": [],
                "reason": f"unexpected playlist error "
                          f"({type(exc).__name__}: {exc})"}


def _mechanism_kind_for(script, topic) -> str:
    """Cover/proof mechanism kind the renderer actually draws.

    Storyboard topics (camera OCR, spam filter, physical mechanisms)
    carry their authored kind; otherwise the proof scene decides:
    typed code, terminal output or mechanism diagram. Passed into
    metadata.build_metadata so the IG cover/promo package names the
    same mechanism the thumbnail draws.
    """
    board = storyboard.storyboard_for(topic)
    if board:
        return str(board.get("thumbnail_kind") or board.get("kind") or "")
    kinds = [scene.kind for scene in script.scenes]
    if any(scene.kind in ("code", "demo_code") and scene.code.strip()
           for scene in script.scenes):
        return "typed_code"
    if "demo_output" in kinds:
        return "terminal_output"
    if "diagram" in kinds:
        return "mechanism_diagram"
    return ""


def _script_qa_bundle(script, topic, fmt: str, content_kind: str):
    """Script QA + premium content gates merged into one verdict.

    Returns (script_qa, technical, lesson_has_code). Technical =
    long-form teaching a code topic (facts/career/curiosity episodes
    legitimately have no code scene).
    """
    script_qa = script_mod.qa_script(script, topic)
    curiosity = content_kind == "curiosity"
    technical = (fmt == "long" and not curiosity
                 and topic.category not in ("Tech Facts", "Career"))
    canonical = None if curiosity else script_mod.canonical_for_text(
        " ".join([topic.title, topic.slug.replace("-", " "),
                  *topic.points, *topic.tags]),
        title_text=topic.title,
        require_title=topic.origin in {"curated", "evergreen"})
    lesson_has_code = bool(topic.code.strip()) or bool(
        canonical is not None and canonical.code.strip())
    content_qa = quality.qa_script_content(
        script, fmt=fmt, technical=technical,
        lesson_has_code=lesson_has_code, topic=topic)
    merged = {**script_qa,
              "checks": script_qa["checks"] + content_qa["checks"],
              "passed": script_qa["passed"] and content_qa["passed"],
              "warnings": content_qa["warnings"]}
    return merged, technical, lesson_has_code


def _planned_voice(profile, fmt: str) -> dict:
    return {"choice": profile.choice, "voice": profile.voice,
            "kokoro_voice": (tts.tts_kokoro.VOICE
                             if profile.choice == "kokoro" else None),
            "kokoro_speed": (tts.tts_kokoro.SPEEDS.get(fmt)
                             if profile.choice == "kokoro" else None)}


def _flagship_pre_render(script, topic, fmt: str, on: date, slot: int,
                         content_kind: str, approval: dict,
                         profile) -> dict:
    """One self-review evaluation: script QA + metadata + pre gate.

    Metadata is built with the real mechanism_kind and
    approved=False always: a Long promo Short stays
    awaiting_approval until the rendered Long passes the gate, is
    approved and actually publishes (see run()).
    """
    script_qa, technical, lesson_has_code = _script_qa_bundle(
        script, topic, fmt, content_kind)
    mechanism_kind = _mechanism_kind_for(script, topic)
    meta = metadata_mod.build_metadata(
        script, topic, on, slot=slot, mechanism_kind=mechanism_kind,
        approved=False)
    gate = flagship_gate.evaluate_flagship_gate(
        fmt=fmt, script=script, topic=topic, metadata=meta,
        script_qa=script_qa, approval_context=approval,
        voice=_planned_voice(profile, fmt),
        mechanism_kind=mechanism_kind, stage="pre_render")
    return {"gate": gate, "metadata": meta, "script_qa": script_qa,
            "technical": technical, "lesson_has_code": lesson_has_code,
            "mechanism_kind": mechanism_kind}


def _flagship_self_review(initial_script, topic, fmt: str, on: date,
                          slot: int, content_kind: str,
                          approval: dict, profile, *,
                          is_llm: bool, fallback_factory=None,
                          allow_repair: bool = True) -> dict:
    """Finalise + bounded self-review/repair, curated fallback for LLM.

    LLM scripts are finalised via script.finalise_flagship_script
    (when available) before the first pre-render gate, then repaired
    in bounded deterministic passes; an LLM script that still fails
    falls back to the curated build_script. Curated scripts get the
    same bounded repair passes. The result is never silently
    upgraded: a script that still fails renders as an artifact in
    needs_improvement state and cannot be sent ready or published.
    """
    finalise = getattr(script_mod, "finalise_flagship_script", None)
    repair = (lambda script: finalise(script, topic)) \
        if allow_repair and finalise is not None else None
    return flagship_gate.run_self_review(
        initial_script,
        evaluate=lambda script: _flagship_pre_render(
            script, topic, fmt, on, slot, content_kind, approval,
            profile),
        repair=repair,
        fallback=fallback_factory if is_llm else None,
        repair_first=is_llm,
        initial_label="llm" if is_llm else "curated")


@dataclass
class Candidate:
    topic: Topic
    angle: str
    cycle: int
    source_kind: str  # manual | trending | curated | evergreen | coding-demo | curiosity
    score: float = 0.0    # trending score, or pseudo-score for backup
    weight: float = 1.0   # quality weight for the random draw
    pool_rank: int = 0    # rank in the curated pool before the draw
    content_kind: str = "coding"  # coding | curiosity (70/30 mix)


def manual_run_offset(env: dict | None = None) -> int:
    """Candidate offset for manual reruns; 0 for scheduled/local runs.

    Only ``workflow_dispatch`` rotates: scheduled slots must stay
    deterministic per date+slot (and distinct across slots). The
    offset is GITHUB_RUN_NUMBER plus run attempt, so both a fresh
    dispatch and a re-run attempt of the same run move to a new
    candidate. Missing/garbage values mean no rotation.
    """
    env = os.environ if env is None else env
    if (env.get("GITHUB_EVENT_NAME") or "").strip() != "workflow_dispatch":
        return 0
    try:
        run_number = int(env.get("GITHUB_RUN_NUMBER") or 0)
        attempt = int(env.get("GITHUB_RUN_ATTEMPT") or 1)
    except (TypeError, ValueError):
        return 0
    if run_number <= 0:
        return 0
    return run_number + max(attempt - 1, 0)


def _dedupe_pool(candidates: list[Candidate]) -> list[Candidate]:
    """Drop slug/title duplicates, keeping the highest-quality first."""
    seen_slugs: set[str] = set()
    seen_titles: set[str] = set()
    pool: list[Candidate] = []
    for candidate in candidates:
        title_key = " ".join(candidate.topic.title.lower().split())
        if candidate.topic.slug in seen_slugs or title_key in seen_titles:
            continue
        seen_slugs.add(candidate.topic.slug)
        seen_titles.add(title_key)
        pool.append(candidate)
    return pool


def _weighted_order(pool: list[Candidate], seed: str) -> list[Candidate]:
    """Quality-weighted random order (Efraimidis-Spirakis sampling).

    Each candidate draws key u**(1/weight); sorting by key descending
    samples without replacement with probability proportional to
    weight, and the tail stays as uniqueness fallbacks. Seeded, so a
    scheduled slot reproduces its draw exactly.
    """
    rng = random.Random(
        int.from_bytes(hashlib.sha256(seed.encode()).digest()[:8], "big"))
    keyed = []
    for candidate in pool:
        weight = max(candidate.weight, 0.01)
        keyed.append((rng.random() ** (1.0 / weight), candidate))
    keyed.sort(key=lambda item: item[0], reverse=True)
    return [candidate for _key, candidate in keyed]


def _rotate_candidates(candidates: list[Candidate],
                       offset: int) -> list[Candidate]:
    """Rotate a drawn order so consecutive manual runs differ.

    Weighted-random alone can re-pick the same head by chance; the
    run-number rotation over the drawn pool guarantees the next
    manual rerun starts from a different candidate (the exact bug:
    one trending winner regenerating forever on publish-off runs).
    """
    if not candidates or not offset:
        return candidates
    shift = offset % len(candidates)
    return candidates[shift:] + candidates[:shift]


def _long_code_backed(topic: Topic) -> bool:
    """Long coding lessons must show real relevant code (Mapped Types
    4/10 review: a TypeScript long with zero code is unshippable).
    The automatic long pool therefore only draws topics carrying
    topic code or a canonical lesson with code; codeless concepts
    remain Short-eligible and manual long runs fail script QA
    honestly instead of padding with generic runtime filler."""
    if getattr(topic, "content_kind", "coding") == "curiosity":
        return True
    if topic.category in ("Tech Facts", "Career"):
        return True
    if topic.code.strip():
        return True
    canonical = script_mod.canonical_for_text(
        " ".join([topic.title, topic.slug.replace("-", " "),
                  *topic.points, *topic.tags]),
        title_text=topic.title,
        require_title=topic.origin in {"curated", "evergreen"})
    return bool(canonical is not None and canonical.code.strip())


def _catalogue_anchor(fmt: str, on: date, slot: int):
    """30k catalogue anchor Candidate for a Short slot, or None.

    None when outside the catalogue range or the anchor fails its
    QA gate / cannot ground in an authored lesson (fall through
    the pool, never filler)."""
    if fmt != "short":
        return None
    entry = catalogue30k.entry_for(on, slot)
    if entry is None:
        return None
    anchored = catalogue30k.anchor_candidate(entry)
    if anchored is None:
        log.info("Catalogue30k anchor %s QA/grounding rejected; "
                 "pool fall-through", entry.topic)
        return None
    topic, angle, cycle = anchored
    return Candidate(topic, angle, cycle, "catalogue30k", score=88.0,
                     weight=120.0, pool_rank=1,
                     content_kind=entry.kind)


def _candidates(fmt: str, on: date, slot: int, topic_slug: str | None,
                source: str, trending_fetcher=None,
                rotation_offset: int = 0) -> list[Candidate]:
    """200-candidate pool for the slot's content kind, in draw order.

    Slot kind first (deterministic 70/30 mix, topics.py): curiosity
    slots pool the generic catalogue; coding slots pool scored
    trending topics (up to POOL_TARGET) topped up with
    evergreen/curated backup to POOL_TARGET only when trending falls
    short. Draw seed: date+slot for scheduled reproducibility;
    manual reruns rotate within the kind by run number
    (rotation_offset), guaranteeing a different head without ever
    changing the ratio. Coding-demo days keep demos first (rotated
    on manual reruns) with the coding pool as uniqueness
    fall-through. A manual --topic is always the only candidate,
    never randomised away; explicit source="trending" forces a
    coding slot deliberately.
    """
    if topic_slug:
        pick = rotation_pick(fmt, on, slot=slot)
        # Evergreen base/full-variant and curiosity slugs resolve
        # here; an angle encoded in the slug wins over the day's
        # rotation angle so the forced episode is the one named.
        topic, encoded_angle = resolve_manual_topic(topic_slug)
        angle = encoded_angle or pick.angle
        if getattr(topic, "content_kind", "coding") == "curiosity" \
                and angle not in CURIOSITY_ANGLES:
            angle = "core"
        return [Candidate(topic, angle, pick.cycle,
                          "manual", score=100.0, weight=1.0, pool_rank=1,
                          content_kind=getattr(topic, "content_kind",
                                               "coding"))]

    slot_kind = ("coding" if source == "trending"
                 else content_kind_for(fmt, on, slot))
    if slot_kind == "curiosity":
        # Generic pool: deterministic catalogue permutation, 200
        # candidates for uniqueness fall-through. Trending is not
        # fetched on curiosity slots.
        pool = []
        for attempt in range(POOL_TARGET):
            pick = curiosity_pick(fmt, on, slot=slot, attempt=attempt)
            pool.append(Candidate(
                pick.topic, pick.angle, pick.cycle, "curiosity",
                score=76.0, weight=1.0, pool_rank=attempt + 1,
                content_kind="curiosity"))
        # Dedupe by slug only: returning entries share the question
        # title and differ by angle suffix in the script title.
        seen: set[str] = set()
        deduped = []
        for candidate in pool:
            if candidate.topic.slug not in seen:
                seen.add(candidate.topic.slug)
                deduped.append(candidate)
        pool = deduped
        anchor = _catalogue_anchor(fmt, on, slot)
        if anchor is not None:
            pool = [anchor] + [c for c in pool
                               if c.topic.slug != anchor.topic.slug]
            pool = pool[:POOL_TARGET]
        log.info("Topic pool: %d curiosity candidate(s) "
                 "(deterministic 30%% Shorts / 12.5%% long mix slot)",
                 len(pool))
        return _rotate_candidates(pool, rotation_offset)

    demo_candidates: list[Candidate] = []
    if fmt == "long" and source in ("auto", "backup") \
            and demos.is_demo_day(on):
        # Every third long-form day is a coding demo (write code from
        # scratch, run it, read output). Demos stay first; the pool
        # below is the uniqueness fall-through.
        for attempt in range(3):
            demo, cycle = demos.demo_pick(on, attempt=attempt)
            demo_candidates.append(Candidate(
                demo.topic(), "core", cycle, "coding-demo",
                score=92.0, weight=80.0, pool_rank=attempt + 1,
                content_kind="coding"))

    pool: list[Candidate] = []
    if source in ("auto", "trending"):
        for entry in trending.trending_pool(fetcher=trending_fetcher,
                                            limit=POOL_TARGET):
            if not is_coding_topic(entry.topic):
                continue  # coding pool only; ratio is slot-decided
            if fmt == "long" and not _long_code_backed(entry.topic):
                continue  # long coding = real code on screen, always
            pool.append(Candidate(
                entry.topic, "core", 0, "trending", score=entry.score,
                # Quality weight: a 100-pt trending topic draws ~8x an
                # evergreen top-up, a threshold 68-pt one ~1.3x.
                weight=max(2.0, (entry.score - 60.0) * 2.0)
                * catalogue30k.trending_boost(
                    f"{entry.topic.category} {entry.topic.title} "
                    f"{' '.join(entry.topic.tags)}", entry.score,
                    catalogue30k.entry_for(on, slot)
                    if fmt == "short" else None),
                pool_rank=entry.rank, content_kind="coding"))
    trending_count = len(pool)
    # Top up to 200 with evergreen/curated backup only when
    # trending < 200 after quality gate: the draw always
    # has a full pool, and trending failure can never stall a job.
    attempt = 0
    attempt_cap = POOL_TARGET * (40 if fmt == "long" else 4)
    while len(_dedupe_pool(pool)) < POOL_TARGET and attempt < attempt_cap:
        pick = evergreen.backup_pick(fmt, on, slot=slot, attempt=attempt)
        attempt += 1
        if fmt == "long" and not _long_code_backed(pick.topic):
            continue
        if pick.source_kind == "curated":
            score, weight = 76.0, 24.0
        else:
            score, weight = 70.0, 12.0
        pool.append(Candidate(pick.topic, pick.angle, pick.cycle,
                              pick.source_kind, score=score,
                              weight=weight,
                              pool_rank=len(pool) + 1,
                              content_kind="coding"))
    pool = _dedupe_pool(pool)[:POOL_TARGET]
    for rank, candidate in enumerate(pool, start=1):
        if candidate.source_kind != "trending":
            candidate.pool_rank = rank
    log.info("Topic pool: %d candidate(s) (%d trending, %d backup top-up), "
             "target %d", len(pool), trending_count,
             len(pool) - trending_count, POOL_TARGET)

    seed = f"{fmt}|{on.isoformat()}|s{slot}|{source}"
    ordered = _rotate_candidates(_weighted_order(pool, seed),
                                 rotation_offset)
    anchor = _catalogue_anchor(fmt, on, slot) if fmt == "short" else None
    if anchor is not None and not rotation_offset:
        # Scheduled slot: catalogue anchor heads the pool, unless a
        # recent trending topic is similar to the anchor AND better
        # (score >= 88, similarity >= 0.5) — then the weighted
        # draw head stands. Uniqueness vs published videos still
        # advances past repeats; ungrounded anchors never reach here.
        entry = catalogue30k.entry_for(on, slot)
        better = [c for c in ordered if c.source_kind == "trending"
                  and c.score >= 88 and entry is not None
                  and catalogue30k.similarity(
                      f"{c.topic.category} {c.topic.title}", entry) >= 0.5]
        if better:
            log.info("Catalogue30k anchor displaced by similar-and-"
                     "better trending: %s (%.0f)", better[0].topic.slug,
                     better[0].score)
        else:
            ordered = ([anchor] + [c for c in ordered
                                   if c.topic.slug != anchor.topic.slug]
                       )[:POOL_TARGET]
    if demo_candidates:
        return _rotate_candidates(demo_candidates, rotation_offset) + ordered
    return ordered


def _provisional_metadata(candidate: Candidate, fmt: str, on: date, slot: int):
    script = script_mod.build_script(candidate.topic, fmt,
                                     angle=candidate.angle, cycle=candidate.cycle)
    meta = metadata_mod.build_metadata(
        script, candidate.topic, on, slot=slot,
        mechanism_kind=_mechanism_kind_for(script, candidate.topic),
        approved=False)
    return script, meta


def _select_candidate(candidates: list[Candidate], fmt: str, on: date, slot: int,
                      uploads: list[dict] | None, manual: bool,
                      allow_repeat: bool) -> tuple[Candidate, dict]:
    """Pick the first candidate that passes uniqueness vs uploaded videos."""
    from .youtube import check_uniqueness

    report: dict = {"checked_uploads": len(uploads) if uploads else 0,
                    "attempts": [], "advanced": False,
                    "pool_size": len(candidates)}

    def _selected(candidate: Candidate) -> Candidate:
        report["selected"] = {
            "topic": candidate.topic.slug,
            "source": candidate.source_kind,
            "content_kind": candidate.content_kind,
            "pool_rank": candidate.pool_rank,
            "score": candidate.score}
        log.info("Topic pool selected: %s (%s, pool rank %d/%d, "
                 "score %.0f)", candidate.topic.slug,
                 candidate.source_kind, candidate.pool_rank,
                 len(candidates), candidate.score)
        return candidate

    if not uploads:
        report["note"] = ("no upload history available for pre-check; "
                          "upload-time gate still applies")
        return _selected(candidates[0]), report
    for index, candidate in enumerate(candidates):
        _script, meta = _provisional_metadata(candidate, fmt, on, slot)
        verdict = check_uniqueness(uploads, meta)
        report["attempts"].append({
            "topic": candidate.topic.slug, "source": candidate.source_kind,
            "unique": verdict["unique"],
            "reasons": [r["code"] for r in verdict["reasons"]]})
        if verdict["unique"] or allow_repeat:
            report["advanced"] = index > 0
            if index > 0:
                log.info("Uniqueness pre-check advanced past %d repeat "
                         "candidate(s) to %s", index, candidate.topic.slug)
            return _selected(candidate), report
        log.info("Candidate %s (%s) already uploaded (%s); advancing",
                 candidate.topic.slug, candidate.source_kind,
                 [r["code"] for r in verdict["reasons"]])
        if manual:
            reasons = "; ".join(
                f"{r['code']}: {r['detail']} (video {r.get('video_id')})"
                for r in verdict["reasons"])
            raise ValueError(
                f"Topic {candidate.topic.slug!r} was already uploaded in "
                f"this format: {reasons}. Choose another --topic, or pass "
                "--allow-repeat to publish it again deliberately.")
    raise RuntimeError(
        "Every candidate failed the uniqueness check against uploaded "
        "videos; nothing generated. Try again next slot or pick a --topic.")


def run(fmt: str, on: date, out_dir: Path, topic_slug: str | None = None,
        publish: str | None = None, preview: bool = False, silent: bool = False,
        music: bool = True, voice: str | None = None, dry_run: bool = False,
        max_scenes: int | None = None, use_llm: bool = True, slot: int = 0,
        allow_repeat: bool = False, source: str = "auto",
        trending_fetcher=None, rotation_offset: int | None = None) -> dict:
    spec = FORMATS[fmt]
    # Resolve voice first (explicit > SWT_VOICE env > Kokoro default) so
    # an invalid audition choice fails fast, before any generation.
    profile = tts.voice_profile(fmt, voice)
    log.info("Voice: %s (%s, rate %s, pitch %s)", profile.choice,
             profile.voice, profile.rate, profile.pitch)
    if source not in ("auto", "trending", "backup"):
        raise ValueError(f"Invalid source: {source!r} (auto|trending|backup)")
    # Approval for this exact run, derived without workflow edits:
    # manual publish tick / resumed schedule / local --publish.
    # Publish-off preview generation needs no approval to generate;
    # publish_ready (flagship_gate) additionally requires it. The
    # PAUSE_PUBLISHING pause is never lifted here.
    approval = flagship_gate.derive_approval(publish, env=os.environ)
    log.info("Approval: %s (%s) — %s", approval["status"],
             approval["source"], approval["reason"])

    # Fetch upload history once, only when publishing is intended.
    uploads: list[dict] | None = None
    channel_id: str | None = None
    youtube_token_health: dict | None = None
    if publish and not dry_run:
        # Zero-manual token upkeep: refresh-token health is checked and
        # reported; only a revoked token warns (re-authorise once,
        # docs/SETUP.md). Never blocks rendering or Instagram.
        try:
            from .youtube import token_health as _yt_token_health
            youtube_token_health = _yt_token_health()
            if youtube_token_health.get("warning"):
                log.warning("YouTube token: %s",
                            youtube_token_health["warning"])
        except Exception as exc:  # noqa: BLE001 - advisory only
            log.warning("YouTube token health check unavailable (%s)",
                        type(exc).__name__)
        if os.environ.get("YOUTUBE_OAUTH_JSON"):
            try:
                from .youtube import fetch_channel_uploads
                channel_id, uploads = fetch_channel_uploads()
                log.info("Uniqueness pre-check: %d published/uploaded videos fetched",
                         len(uploads))
            except Exception as exc:  # noqa: BLE001 - gate re-checks at upload
                log.warning("Upload-history pre-check unavailable (%s); "
                            "proceeding, upload-time gate still applies",
                            type(exc).__name__)
        else:
            log.info("No YOUTUBE_OAUTH_JSON; skipping uniqueness pre-check, "
                     "upload-time gate still applies")

    # Manual dispatch rotates by run number; scheduled stays
    # deterministic. An explicit rotation_offset (CLI/tests) wins.
    if rotation_offset is None:
        rotation_offset = manual_run_offset()
    candidates = _candidates(fmt, on, slot, topic_slug, source,
                             trending_fetcher=trending_fetcher,
                             rotation_offset=rotation_offset)
    candidate, uniqueness_report = _select_candidate(
        candidates, fmt, on, slot, uploads,
        manual=bool(topic_slug), allow_repeat=allow_repeat)
    topic, angle, cycle = candidate.topic, candidate.angle, candidate.cycle
    log.info("Format=%s date=%s slot=%d source=%s topic=%s (%s) angle=%s cycle=%d",
             fmt, on, slot, candidate.source_kind, topic.slug, topic.category,
             angle, cycle)

    seed = variant_seed(fmt, topic.slug, on.isoformat(), slot, angle)
    if rotation_offset:
        # Manual rerun: same exact --topic still gets a fresh visual/
        # music seed; auto topics already differ via candidate rotation.
        seed = f"{seed}|run{rotation_offset}"
    variant = variant_for_seed(seed)
    visuals.set_active_variant(variant)
    log.info("Visual variant: palette=%s pattern=%s progress=%s",
             variant.palette.name, variant.pattern, variant.progress_style)

    llm_script = (llm.maybe_llm_script(topic, fmt, angle=angle,
                                       cycle=cycle)
                  if use_llm and topic.origin not in ("coding-demo",
                                                      "curiosity")
                  else None)
    is_llm = llm_script is not None
    initial_script = llm_script or script_mod.build_script(
        topic, fmt, angle=angle, cycle=cycle)
    if max_scenes:
        # Dev truncation: gate honestly records needs_improvement;
        # repair must not silently un-truncate the requested render.
        initial_script.scenes = initial_script.scenes[:max_scenes]
    review = _flagship_self_review(
        initial_script, topic, fmt, on, slot, candidate.content_kind,
        approval, profile, is_llm=is_llm,
        fallback_factory=(lambda: script_mod.build_script(
            topic, fmt, angle=angle, cycle=cycle)) if is_llm else None,
        allow_repair=not max_scenes)
    script = review["script"]
    payload = review["payload"]
    script_qa = payload["script_qa"]
    technical = payload["technical"]
    mechanism_kind = payload["mechanism_kind"]
    pre_render_gate = review["gate"]
    self_review_history = review["history"]
    log.info("Script source=%s words=%d qa_passed=%s "
             "flagship_pre_render=%s used_fallback=%s",
             script.source, script.word_count, script_qa["passed"],
             pre_render_gate["state"], review["used_fallback"])
    for entry in self_review_history:
        log.info("Self-review %s/%s pass %d: pre_render_passed=%s %s",
                 entry["source"], entry["action"], entry["pass"],
                 entry["pre_render_passed"],
                 "; ".join(entry["blocking_reasons"][:2]))
    for check in script_qa["checks"]:
        if not check["ok"]:
            log.warning("Script QA: %s — %s", check["name"], check["detail"])
    if not pre_render_gate["pre_render_passed"]:
        log.warning("Flagship pre-render gate needs_improvement: %s",
                    "; ".join(pre_render_gate["blocking_reasons"][:4]))

    out_dir.mkdir(parents=True, exist_ok=True)
    meta = payload["metadata"]
    meta["variant"] = variant.to_dict()
    (out_dir / "script.json").write_text(
        json.dumps({"topic": topic.slug, "script": script.to_dict(),
                    "qa": script_qa,
                    "flagship_gate_pre_render": pre_render_gate,
                    "self_review": self_review_history}, indent=2),
        encoding="utf-8")
    (out_dir / "upload-metadata.json").write_text(
        json.dumps(meta, indent=2), encoding="utf-8")

    result: dict = {"format": fmt, "date": on.isoformat(), "slot": slot,
                    "topic": topic.slug, "category": topic.category,
                    "topic_origin": topic.origin,
                    "topic_source": candidate.source_kind,
                    "content_kind": candidate.content_kind,
                    "domain": getattr(topic, "domain", ""),
                    "source_name": topic.source_name,
                    "source_url": topic.source_url,
                    "angle": angle, "cycle": cycle,
                    "rotation_offset": rotation_offset,
                    "topic_pool": {
                        "content_kind": candidate.content_kind,
                        "pool_size": uniqueness_report.get("pool_size"),
                        "selected_rank": (uniqueness_report.get("selected")
                                          or {}).get("pool_rank"),
                        "selected_score": (uniqueness_report.get("selected")
                                           or {}).get("score")},
                    "lesson_format": script.lesson_format,
                    "duration_tier": script.duration_tier,
                    "fingerprint": meta["fingerprint"],
                    "marker": meta["marker"],
                    "variant": variant.to_dict(),
                    "uniqueness": uniqueness_report,
                    "title": meta["title"], "script_source": script.source,
                    "word_count": script.word_count, "script_qa": script_qa,
                    # Flagship gate + approval state: pre-render gate
                    # here, replaced by the post-render gate after
                    # rendering. ready_for_user_review requires every
                    # non-approval item; publish_ready adds approval.
                    "flagship_gate": pre_render_gate,
                    "flagship_state": pre_render_gate["state"],
                    "ready_for_user_review":
                        pre_render_gate["ready_for_user_review"],
                    "publish_ready": pre_render_gate["publish_ready"],
                    "approval": approval,
                    "self_review": self_review_history,
                    "mechanism_kind": mechanism_kind,
                    "promo_short": meta.get("promo_short"),
                    "voice": profile.voice, "voice_choice": profile.choice,
                    "published": None,
                    # Dual-platform status, always present for the summary.
                    "youtube": {"status": "not_published",
                                "visibility": publish},
                    "instagram": {"platform": "instagram",
                                  "status": "skipped",
                                  "reason": "not attempted yet"},
                    # 1080x1920 Reel derivative of the 4K Short
                    # master (instagram_derivative_step, after QA);
                    # this path, never the master, goes to IG.
                    "instagram_derivative": {
                        "status": "skipped", "path": None,
                        "reason": "not attempted yet"},
                    "thumbnail_qa": None,
                    # Automatic category playlist filing (youtube.py);
                    # filled in after a successful public publish.
                    "playlists": {"status": "skipped", "playlists": [],
                                  "reason": "not attempted yet"},
                    # Owner email notifications (notify.py); filled in
                    # after generation / after publishing. Always
                    # present so the summary can report both.
                    "email_notifications": {
                        "generated": {"event": "generated",
                                      "status": "skipped",
                                      "reason": "not attempted yet"},
                        "published": {"event": "published",
                                      "status": "skipped",
                                      "reason": "not attempted yet"}},
                    "youtube_token_health": youtube_token_health}
    if dry_run:
        result["instagram"] = {"platform": "instagram", "status": "skipped",
                               "reason": "dry run"}
        result["instagram_derivative"] = {"status": "skipped",
                                          "path": None,
                                          "reason": "dry run"}
        result["playlists"] = {"status": "skipped", "playlists": [],
                               "reason": "dry run"}
        for event in result["email_notifications"].values():
            event["reason"] = "dry run (no video generated)"
        log.info("Dry run: script + metadata written to %s", out_dir)
        (out_dir / "result.json").write_text(
            json.dumps(result, indent=2, default=str), encoding="utf-8")
        return result

    workdir = out_dir / "work"
    # Expressive narration (prosody.py): breath-group segments,
    # planned pauses, scene-type speeds — exact segment timings
    # keep captions aligned through the pauses.
    scene_paths, durations, engine, segment_timings = \
        tts.synthesize_scenes_with_timings(
            script.scenes, workdir / "audio", fmt, profile=profile,
            silent=silent)
    result["voice_engine"] = engine
    result["voice"] = profile.voice
    result["voice_choice"] = profile.choice
    gap = scene_gap_seconds(fmt)  # calm long-form breathing room
    captions = build_captions(script.scenes, durations, gap=gap, fmt=fmt,
                              segment_timings=segment_timings)
    captions_path = out_dir / "captions.srt"
    captions_path.write_text(to_srt(captions), encoding="utf-8")

    voice_wav = tts.concat_audio(scene_paths, workdir / "voice.wav", gap=gap)
    # SFX from scene timings + sidechain-ducked music; both fail-soft
    # inside mix_final_audio, so they can never break the render.
    sfx_events = tts.plan_sfx_events(script.scenes, durations, gap=gap)
    # Music riser lands on the payoff scene; seed = visual variant seed so
    # each video's track is unique but reproducible.
    starts = tts.scene_starts(durations, gap)
    payoff_at = next((starts[i] for i, sc in enumerate(script.scenes)
                      if i > 0 and sc.kind in ("pitfall", "fact", "recap",
                                               "cta")), None)
    final_audio = tts.mix_final_audio(voice_wav, workdir / "final-audio.wav",
                                      music=music, fmt=fmt,
                                      sfx_events=sfx_events,
                                      seed=variant.seed, payoff_at=payoff_at)
    sfx_kinds: dict[str, int] = {}
    for event in sfx_events:
        sfx_kinds[event.kind] = sfx_kinds.get(event.kind, 0) + 1
    result["audio"] = {
        "voice": profile.voice, "voice_choice": profile.choice,
        "voice_engine": engine,
        "rate": profile.rate, "pitch": profile.pitch,
        "kokoro_speed": (tts.tts_kokoro.SPEEDS.get(fmt)
                         if profile.choice == "kokoro" else None),
        "kokoro_voice": (tts.tts_kokoro.VOICE
                         if profile.choice == "kokoro" else None),
        "kokoro_blend": (dict(tts.tts_kokoro.BLEND)
                         if profile.choice == "kokoro" else None),
        "volume": profile.volume, "music": bool(music),
        "music_ducking": bool(music),
        "music_plan": (music_mod.plan_for_seed(variant.seed, fmt).to_dict()
                       if music else None),
        "sfx_events": len(sfx_events),
        "sfx_kinds": sfx_kinds,
        # Expressive prosody proof (segments/pauses/scene speeds).
        "prosody": prosody.plan_summary(script.scenes, fmt,
                                        segment_timings),
    }

    chapters = render.chapter_markers(script.scenes, durations) \
        if fmt == "long" else None
    if chapters:
        # Real Long chapters (measured TTS timings) + mechanism kind
        # into the final metadata; promo stays awaiting approval
        # until the gate passes, approval holds and YouTube publishes.
        meta = metadata_mod.build_metadata(
            script, topic, on, chapters=chapters, slot=slot,
            mechanism_kind=mechanism_kind, approved=False)
        meta["variant"] = variant.to_dict()
        (out_dir / "upload-metadata.json").write_text(
            json.dumps(meta, indent=2), encoding="utf-8")
        result["title"] = meta["title"]
        result["chapters"] = [[start, label] for start, label in chapters]
        result["promo_short"] = meta.get("promo_short")

    thumbnail_path = out_dir / "thumbnail.jpg"
    # 4K cover/thumbnail (config.THUMBNAIL_SIZES via visuals), JPEG
    # quality stepped down to the <=2MB mobile-safe target.
    thumbnail_image = visuals.render_thumbnail(
        topic, spec, meta.get("thumbnail_text") or script.title,
        variant=variant)
    thumbnail_info = save_thumbnail_jpeg(thumbnail_image, thumbnail_path)
    # Cover evidence for the flagship gate: bold hook words, brand
    # watermark/header element and mechanism actually drawn.
    for key in ("cover_hook", "cover_words", "cover_font_size",
                "cover_mechanism"):
        if thumbnail_image.info.get(key) is not None:
            thumbnail_info[key] = thumbnail_image.info[key]
    if thumbnail_image.info.get("cover_elements") is not None:
        thumbnail_info["cover_elements"] = list(
            thumbnail_image.info["cover_elements"])
    thumbnail_info["thumbnail_text"] = meta.get("thumbnail_text")
    thumbnail_qa = quality.qa_thumbnail(thumbnail_path, spec)
    result["thumbnail"] = str(thumbnail_path)
    result["thumbnail_info"] = thumbnail_info
    result["thumbnail_qa"] = thumbnail_qa
    if not thumbnail_qa["passed"]:
        log.warning("Thumbnail QA failed: %s", thumbnail_qa["checks"])
    # Growth assets: pinned comment for YouTube, Reels package for Instagram.
    (out_dir / "pinned-comment.txt").write_text(meta["pinned_comment"] + "\n",
                                                encoding="utf-8")
    if fmt == "short":
        (out_dir / "instagram-caption.txt").write_text(
            meta["instagram_caption"] + "\n", encoding="utf-8")
        # 2160x3840 cover doubles as the Reel cover (<=2MB JPEG).
        (out_dir / "reel-cover.jpg").write_bytes(thumbnail_path.read_bytes())

    video_path = out_dir / "video.mp4"
    render.render_video(script.scenes, durations, captions, topic, spec,
                        final_audio, video_path, workdir / "render",
                        preview=preview, variant=variant)

    video_qa = quality.qa_video(video_path, spec, captions,
                                preview=preview, silent=silent,
                                script=script, voice_engine=engine,
                                publishing=bool(publish),
                                technical=technical,
                                duration_tier=script.duration_tier,
                                lesson_format=script.lesson_format)
    result["video_qa"] = video_qa
    result["video"] = str(video_path)
    result["thumbnail"] = str(thumbnail_path)
    # Instagram derivative AFTER master QA: 1080x1920 instagram-reel.mp4
    # encoded from the 4K master, spec-QA'd, recorded in result.json;
    # the IG step below receives this path, never the master.
    result["instagram_derivative"] = instagram_derivative_step(
        fmt, video_path, out_dir, preview=preview,
        video_qa_passed=bool(video_qa["passed"]))
    log.info("Instagram derivative: %s — %s",
             result["instagram_derivative"].get("status"),
             result["instagram_derivative"].get("path")
             or result["instagram_derivative"].get("reason", ""))
    # Post-render flagship gate: video QA, thumbnail, exact captions,
    # house voice engine, real chapters, metadata package, IG
    # derivative/cover/caption and approval. Any applicable fail =
    # needs_improvement (artifact kept, not sent ready, not published
    # to YouTube or Instagram). IG derivative failure alone blocks
    # Instagram only and never fails a gate-passing YouTube publish.
    gate = flagship_gate.evaluate_flagship_gate(
        fmt=fmt, script=script, topic=topic, metadata=meta,
        chapters=chapters, video_qa=video_qa,
        thumbnail_qa=thumbnail_qa, thumbnail=thumbnail_info,
        captions=captions, script_qa=script_qa,
        approval_context=approval,
        voice={"choice": profile.choice, "voice": profile.voice,
               "engine": engine,
               "kokoro_voice": result["audio"].get("kokoro_voice"),
               "kokoro_blend": result["audio"].get("kokoro_blend"),
               "kokoro_speed": result["audio"].get("kokoro_speed")},
        instagram_package={
            "caption": meta.get("instagram_caption"),
            "cover": meta.get("instagram_cover"),
            "cover_path": ("reel-cover.jpg" if fmt == "short"
                           else None),
            "captions_path": "captions.srt",
            "derivative": result["instagram_derivative"]},
        mechanism_kind=mechanism_kind, stage="post_render",
        preview=preview, silent=silent)
    gate["self_review"] = self_review_history
    gate["pre_render_state"] = pre_render_gate["state"]
    result["flagship_gate"] = gate
    result["flagship_state"] = gate["state"]
    result["ready_for_user_review"] = gate["ready_for_user_review"]
    result["publish_ready"] = gate["publish_ready"]
    result["approval"] = gate["approval"]
    result["promo_short"] = meta.get("promo_short")
    log.info("Flagship gate: state=%s ready_for_user_review=%s "
             "publish_ready=%s instagram_publish_ready=%s",
             gate["state"], gate["ready_for_user_review"],
             gate["publish_ready"], gate["instagram_publish_ready"])
    for reason in gate["blocking_reasons"]:
        log.warning("Flagship gate needs_improvement: %s", reason)
    if not gate["approval"]["approved"]:
        log.info("Flagship gate approval pending: %s",
                 gate["approval"]["reason"])

    def _write_qa_report() -> None:
        (out_dir / "qa-report.json").write_text(
            json.dumps({"script": script_qa, "video": video_qa,
                        "thumbnail": thumbnail_qa,
                        "instagram_derivative":
                            result["instagram_derivative"].get("qa"),
                        "flagship_gate": result["flagship_gate"],
                        "approval": result["approval"],
                        "self_review": self_review_history,
                        "metadata_validation":
                            gate.get("metadata_validation")},
                       indent=2, default=str),
            encoding="utf-8")

    _write_qa_report()
    log.info("Rendered %s (%.1fs, %.1f MB, QA passed=%s)", video_path,
             video_qa.get("duration_seconds", 0), video_qa.get("size_mb", 0),
             video_qa["passed"])
    for check in video_qa["checks"]:
        if not check["ok"]:
            log.warning("Video QA: %s — %s", check["name"], check["detail"])

    def _write_result() -> None:
        (out_dir / "result.json").write_text(
            json.dumps(result, indent=2, default=str), encoding="utf-8")

    # Owner email #1: generation complete AND ready for user review.
    # A needs_improvement artifact is never emailed/previewed as
    # ready; its remediation reasons live in result.json/qa-report.
    # Sent before publishing so it arrives even if publishing then
    # defers or is refused. Fail-soft.
    if gate["ready_for_user_review"]:
        result["email_notifications"]["generated"] = notify.notify_generated(result)
    else:
        result["email_notifications"]["generated"] = {
            "event": "generated", "status": "skipped",
            "reason": "flagship gate needs_improvement; not sent as "
                      "ready for review: "
                      + "; ".join(gate["blocking_reasons"][:3])}
    log.info("Email (generated): %s — %s",
             result["email_notifications"]["generated"].get("status"),
             result["email_notifications"]["generated"].get("reason", ""))
    _write_result()

    if publish:
        if preview or silent:
            result["youtube"] = {
                "status": "blocked_flagship_gate", "visibility": publish,
                "error": "preview/silent render is never publishable"}
            result["instagram"] = {
                "platform": "instagram", "status": "skipped",
                "reason": "flagship gate blocked publishing "
                          "(preview/silent render)"}
            result["playlists"] = {
                "status": "skipped", "playlists": [],
                "reason": "flagship gate blocked publishing"}
            result["email_notifications"]["published"] = {
                "event": "published", "status": "skipped",
                "reason": "flagship gate blocked publishing "
                          "(preview/silent render)"}
            _write_result()
            raise ValueError("Refusing to publish a preview/silent render")
        if not gate["publish_ready"]:
            # Any gate/approval fail blocks YouTube AND Instagram;
            # the artifact and remediation reasons are kept.
            reasons = gate["publish_blocking_reasons"]
            result["publish_error"] = (
                "Flagship gate blocked publishing: "
                + "; ".join(reasons[:4]))
            result["youtube"] = {
                "status": "blocked_flagship_gate", "visibility": publish,
                "error": result["publish_error"]}
            result["instagram"] = {
                "platform": "instagram", "status": "skipped",
                "reason": "flagship gate/approval blocked publishing; "
                          "Instagram held with YouTube"}
            result["playlists"] = {
                "status": "skipped", "playlists": [],
                "reason": "flagship gate blocked publishing"}
            result["email_notifications"]["published"] = {
                "event": "published", "status": "skipped",
                "reason": "flagship gate blocked publishing"}
            _write_result()
            raise RuntimeError(
                "Flagship gate failed; artifact kept, nothing "
                "published to YouTube or Instagram. "
                "See qa-report.json: " + "; ".join(reasons[:4]))
        from .youtube import (YouTubeDuplicateError, YouTubeError,
                              YouTubeQuotaError, upload_video)

        try:
            result["published"] = upload_video(
                video_path, thumbnail_path, captions_path, meta, publish,
                uploads=uploads, channel_id=channel_id, script=script,
                allow_repeat=allow_repeat)
            result["youtube"] = {
                "status": "published", "visibility": publish,
                "url": result["published"].get("url"),
                "video_id": result["published"].get("video_id"),
                "duplicate": bool(result["published"].get("duplicate"))}
            log.info("Published: %s", result["published"]["url"])
        except YouTubeQuotaError as exc:
            # Quota/upload-limit: keep the artifact, never retry-insert blindly.
            result["publish_error"] = str(exc)
            result["youtube"] = {"status": "quota_deferred",
                                 "visibility": publish, "error": str(exc)}
            log.error("Publishing deferred (quota/limit): %s", exc)
        except YouTubeDuplicateError as exc:
            # Uniqueness gate refused: artifact kept, clear summary, no retry.
            result["publish_error"] = str(exc)
            result["youtube"] = {"status": "duplicate_refused",
                                 "visibility": publish, "error": str(exc)}
            result["uniqueness"]["upload_gate_reasons"] = exc.reasons
            log.error("Publishing refused (uniqueness): %s", exc)
        except YouTubeError as exc:
            # Auth revoked / API error: artifact kept, clear summary,
            # Instagram step below still runs (platforms independent).
            result["publish_error"] = str(exc)
            result["youtube"] = {"status": "auth_failed",
                                 "visibility": publish, "error": str(exc)}
            log.error("YouTube publishing failed: %s", exc)

    # Promo Short unlock: only after the Long passed the flagship
    # gate, approval held and YouTube actually published. Until this
    # moment the stored plan is awaiting_approval/eligible=False.
    if fmt == "long" and result["youtube"]["status"] == "published" \
            and gate["publish_ready"]:
        try:
            meta = metadata_mod.with_promo_short_approval(meta, True)
            meta["variant"] = variant.to_dict()
            (out_dir / "upload-metadata.json").write_text(
                json.dumps(meta, indent=2), encoding="utf-8")
            result["promo_short"] = meta.get("promo_short")
            result["flagship_gate"]["promo_short"] = {
                "applicable": True, "status": "eligible",
                "eligible": True, "awaiting_approval": False,
                "unlocked_after_publish": True}
            for item in result["flagship_gate"].get("checklist", []):
                if item.get("id") == "promo_short_after_approval":
                    item["detail"] = ("promo Short eligible after "
                                      "approved Long publish")
            _write_qa_report()
            log.info("Promo Short unlocked after approved Long publish")
        except ValueError as exc:
            log.warning("Promo Short unlock skipped: %s", exc)

    # Automatic playlists: file the published video by category so
    # the channel is never scattered (JavaScript in one list, React
    # in another, coding demos in theirs, Shorts in theirs). Runs
    # before the publish email so the mail can carry playlist links;
    # fail-soft, never affects the publish itself.
    result["playlists"] = playlist_step(
        fmt, publish, result["youtube"]["status"],
        result["youtube"].get("video_id"), topic.category,
        is_coding_demo=(topic.origin == "coding-demo"
                        or candidate.source_kind == "coding-demo"
                        or topic.slug.startswith("demo-")))
    log.info("Playlists: %s — %s", result["playlists"].get("status"),
             ", ".join(f"{e.get('title')}: {e.get('status')}"
                       for e in result["playlists"].get("playlists", []))
             or result["playlists"].get("reason", ""))

    # Dual-platform: Shorts also go to Instagram Reels. Independent of
    # the YouTube outcome above (see instagram_step policy); its result
    # lands in result.json + the job summary and can never fail the run.
    derivative_path = result["instagram_derivative"].get("path")
    if fmt == "short" and publish == "public" and not derivative_path \
            and result["youtube"]["status"] != "duplicate_refused":
        # Never substitute the 4K master: it is out of Meta spec and
        # would be rejected (or worse, silently mangled).
        result["instagram"] = {
            "platform": "instagram", "status": "failed",
            "reason": "Instagram derivative unavailable: "
                      + str(result["instagram_derivative"].get(
                          "reason", "not rendered"))}
    else:
        result["instagram"] = instagram_step(
            fmt, publish, result["youtube"]["status"],
            Path(derivative_path) if derivative_path else video_path, meta)
    log.info("Instagram: %s — %s", result["instagram"].get("status"),
             result["instagram"].get("reason", ""))

    # Owner email #2: YouTube published, with the video link and the
    # Instagram status/permalink. Sent after the Instagram step so
    # both platforms are final; skipped (with reason) when publishing
    # was not requested or did not succeed. Fail-soft.
    if result["youtube"]["status"] == "published":
        result["email_notifications"]["published"] = \
            notify.notify_published(result)
    else:
        result["email_notifications"]["published"] = {
            "event": "published", "status": "skipped",
            "reason": "YouTube publishing not requested"
            if not publish else
            f"YouTube publishing did not succeed "
            f"(status: {result['youtube']['status']})"}
    log.info("Email (published): %s — %s",
             result["email_notifications"]["published"].get("status"),
             result["email_notifications"]["published"].get("reason", ""))
    _write_result()
    return result
