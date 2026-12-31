"""End-to-end pipeline: topic -> script -> voice -> render -> QA -> publish.

Dual-platform: a public Short publishes to YouTube Shorts AND Instagram
Reels (@scalewithtech.daily, instagram.py); the two outcomes are
independent and both are reported in result.json / the job summary.

Owner email notifications (notify.py, Gmail SMTP): one mail after
generation completes, a second with the YouTube link (plus Instagram
status) after publishing. Fail-soft — email can never fail a run.

Topic selection order (never runs out of content):
1. Manual --topic override (never silently changed).
2. Trending topics from free public sources (trending.py), scored and
   brand-safety filtered; any failure falls through to backup.
3. Evergreen backup (evergreen.py): curated seeds interleaved with a
   combinatorial virtual catalogue of tens of thousands of episodes.

Uniqueness: when publishing is intended and YouTube credentials are
available, recent uploads are fetched once (quota-aware cap) and candidates
are checked before generation — a repeat advances to the next candidate.
The upload-time gate re-checks marker/fingerprint/topic/title similarity
and refuses repeats. Every video also gets a deterministic visual variant
seeded by format+slug+date+slot+angle.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from . import (demos, evergreen, instagram, llm, metadata as metadata_mod, music as music_mod,
               notify, quality, render, script as script_mod, trending, tts, visuals)
from .captions import build_captions, to_srt
from .config import FORMATS, scene_gap_seconds, variant_for_seed, variant_seed
from .models import Topic
from .topics import get_topic, rotation_pick

log = logging.getLogger(__name__)

MAX_CANDIDATE_ATTEMPTS = 10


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


@dataclass
class Candidate:
    topic: Topic
    angle: str
    cycle: int
    source_kind: str  # manual | trending | curated | evergreen


def _candidates(fmt: str, on: date, slot: int, topic_slug: str | None,
                source: str, trending_fetcher=None) -> list[Candidate]:
    """Ordered candidate episodes for this run (best first)."""
    if topic_slug:
        pick = rotation_pick(fmt, on, slot=slot)
        return [Candidate(get_topic(topic_slug), pick.angle, pick.cycle, "manual")]

    candidates: list[Candidate] = []
    if fmt == "long" and source in ("auto", "backup") \
            and demos.is_demo_day(on):
        # Every third long-form day is a coding demo (write code from
        # scratch, run it, read output). Other days stay trending-
        # first; uniqueness advance can still fall through to the
        # trending/backup candidates appended below.
        for attempt in range(3):
            demo, cycle = demos.demo_pick(on, attempt=attempt)
            candidates.append(Candidate(
                demo.topic(), "core", cycle, "coding-demo"))
    if source in ("auto", "trending"):
        for topic in trending.trending_topics(fetcher=trending_fetcher):
            candidates.append(Candidate(topic, "core", 0, "trending"))
            if len(candidates) >= 5:
                break
    # Backup always appended: trending failure/repeat can never stall a job.
    for attempt in range(MAX_CANDIDATE_ATTEMPTS):
        pick = evergreen.backup_pick(fmt, on, slot=slot, attempt=attempt)
        candidates.append(Candidate(pick.topic, pick.angle, pick.cycle,
                                    pick.source_kind))
    return candidates


def _provisional_metadata(candidate: Candidate, fmt: str, on: date, slot: int):
    script = script_mod.build_script(candidate.topic, fmt,
                                     angle=candidate.angle, cycle=candidate.cycle)
    meta = metadata_mod.build_metadata(script, candidate.topic, on, slot=slot)
    return script, meta


def _select_candidate(candidates: list[Candidate], fmt: str, on: date, slot: int,
                      uploads: list[dict] | None, manual: bool,
                      allow_repeat: bool) -> tuple[Candidate, dict]:
    """Pick the first candidate that passes uniqueness vs uploaded videos."""
    from .youtube import check_uniqueness

    report: dict = {"checked_uploads": len(uploads) if uploads else 0,
                    "attempts": [], "advanced": False}
    if not uploads:
        report["note"] = ("no upload history available for pre-check; "
                          "upload-time gate still applies")
        return candidates[0], report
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
            return candidate, report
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
        trending_fetcher=None) -> dict:
    spec = FORMATS[fmt]
    if source not in ("auto", "trending", "backup"):
        raise ValueError(f"Invalid source: {source!r} (auto|trending|backup)")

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
                log.info("Uniqueness pre-check: %d recent uploads fetched",
                         len(uploads))
            except Exception as exc:  # noqa: BLE001 - gate re-checks at upload
                log.warning("Upload-history pre-check unavailable (%s); "
                            "proceeding, upload-time gate still applies",
                            type(exc).__name__)
        else:
            log.info("No YOUTUBE_OAUTH_JSON; skipping uniqueness pre-check, "
                     "upload-time gate still applies")

    candidates = _candidates(fmt, on, slot, topic_slug, source,
                             trending_fetcher=trending_fetcher)
    candidate, uniqueness_report = _select_candidate(
        candidates, fmt, on, slot, uploads,
        manual=bool(topic_slug), allow_repeat=allow_repeat)
    topic, angle, cycle = candidate.topic, candidate.angle, candidate.cycle
    log.info("Format=%s date=%s slot=%d source=%s topic=%s (%s) angle=%s cycle=%d",
             fmt, on, slot, candidate.source_kind, topic.slug, topic.category,
             angle, cycle)

    variant = variant_for_seed(variant_seed(fmt, topic.slug, on.isoformat(),
                                            slot, angle))
    visuals.set_active_variant(variant)
    log.info("Visual variant: palette=%s pattern=%s progress=%s",
             variant.palette.name, variant.pattern, variant.progress_style)

    script = (llm.maybe_llm_script(topic, fmt, angle=angle, cycle=cycle)
              if use_llm and topic.origin != "coding-demo" else None) \
        or script_mod.build_script(topic, fmt, angle=angle, cycle=cycle)
    if max_scenes:
        script.scenes = script.scenes[:max_scenes]
    script_qa = script_mod.qa_script(script, topic)
    # Premium content gates (filler, repeats, truncated bullets, code
    # presence, hook) merged into script_qa so the publish gate and
    # qa-report.json see one verdict. Technical = long-form teaching a
    # code topic (facts/career episodes legitimately have no code scene).
    technical = fmt == "long" and topic.category not in ("Tech Facts",
                                                         "Career")
    content_qa = quality.qa_script_content(script, fmt=fmt,
                                           technical=technical)
    script_qa = {**script_qa,
                 "checks": script_qa["checks"] + content_qa["checks"],
                 "passed": script_qa["passed"] and content_qa["passed"],
                 "warnings": content_qa["warnings"]}
    log.info("Script source=%s words=%d qa_passed=%s",
             script.source, script.word_count, script_qa["passed"])
    for check in script_qa["checks"]:
        if not check["ok"]:
            log.warning("Script QA: %s — %s", check["name"], check["detail"])

    out_dir.mkdir(parents=True, exist_ok=True)
    meta = metadata_mod.build_metadata(script, topic, on, slot=slot)
    meta["variant"] = variant.to_dict()
    (out_dir / "script.json").write_text(
        json.dumps({"topic": topic.slug, "script": script.to_dict(),
                    "qa": script_qa}, indent=2), encoding="utf-8")
    (out_dir / "upload-metadata.json").write_text(
        json.dumps(meta, indent=2), encoding="utf-8")

    result: dict = {"format": fmt, "date": on.isoformat(), "slot": slot,
                    "topic": topic.slug, "category": topic.category,
                    "topic_origin": topic.origin,
                    "topic_source": candidate.source_kind,
                    "source_name": topic.source_name,
                    "source_url": topic.source_url,
                    "angle": angle, "cycle": cycle,
                    "lesson_format": script.lesson_format,
                    "duration_tier": script.duration_tier,
                    "fingerprint": meta["fingerprint"],
                    "marker": meta["marker"],
                    "variant": variant.to_dict(),
                    "uniqueness": uniqueness_report,
                    "title": meta["title"], "script_source": script.source,
                    "word_count": script.word_count, "script_qa": script_qa,
                    "published": None,
                    # Dual-platform status, always present for the summary.
                    "youtube": {"status": "not_published",
                                "visibility": publish},
                    "instagram": {"platform": "instagram",
                                  "status": "skipped",
                                  "reason": "not attempted yet"},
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
        result["playlists"] = {"status": "skipped", "playlists": [],
                               "reason": "dry run"}
        for event in result["email_notifications"].values():
            event["reason"] = "dry run (no video generated)"
        log.info("Dry run: script + metadata written to %s", out_dir)
        (out_dir / "result.json").write_text(
            json.dumps(result, indent=2, default=str), encoding="utf-8")
        return result

    workdir = out_dir / "work"
    # Energetic house voice unless a different voice was explicitly chosen
    # (voice=None or the legacy CLI default resolves in tts.voice_profile).
    profile = tts.voice_profile(fmt, voice)
    scene_paths, durations, engine = tts.synthesize_scenes(
        script.scenes, workdir / "audio", fmt, voice=profile.voice,
        silent=silent)
    result["voice_engine"] = engine
    result["voice"] = profile.voice
    gap = scene_gap_seconds(fmt)  # calm long-form breathing room
    captions = build_captions(script.scenes, durations, gap=gap, fmt=fmt)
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
        "voice": profile.voice, "voice_engine": engine,
        "rate": profile.rate, "pitch": profile.pitch,
        "volume": profile.volume, "music": bool(music),
        "music_ducking": bool(music),
        "music_plan": (music_mod.plan_for_seed(variant.seed, fmt).to_dict()
                       if music else None),
        "sfx_events": len(sfx_events),
        "sfx_kinds": sfx_kinds,
    }

    chapters = render.chapter_markers(script.scenes, durations) \
        if fmt == "long" else None
    if chapters:
        meta = metadata_mod.build_metadata(script, topic, on,
                                           chapters=chapters, slot=slot)
        meta["variant"] = variant.to_dict()
        (out_dir / "upload-metadata.json").write_text(
            json.dumps(meta, indent=2), encoding="utf-8")
        result["title"] = meta["title"]

    thumbnail_path = out_dir / "thumbnail.jpg"
    visuals.render_thumbnail(topic, spec, meta.get("thumbnail_text") or script.title,
                             variant=variant).save(thumbnail_path, "JPEG", quality=90)
    # Growth assets: pinned comment for YouTube, Reels package for Instagram.
    (out_dir / "pinned-comment.txt").write_text(meta["pinned_comment"] + "\n",
                                                encoding="utf-8")
    if fmt == "short":
        (out_dir / "instagram-caption.txt").write_text(
            meta["instagram_caption"] + "\n", encoding="utf-8")
        # The 9:16 Short master is the Reel; its cover doubles as reel cover.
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
                                duration_tier=script.duration_tier)
    result["video_qa"] = video_qa
    result["video"] = str(video_path)
    result["thumbnail"] = str(thumbnail_path)
    (out_dir / "qa-report.json").write_text(
        json.dumps({"script": script_qa, "video": video_qa}, indent=2),
        encoding="utf-8")
    log.info("Rendered %s (%.1fs, %.1f MB, QA passed=%s)", video_path,
             video_qa.get("duration_seconds", 0), video_qa.get("size_mb", 0),
             video_qa["passed"])
    for check in video_qa["checks"]:
        if not check["ok"]:
            log.warning("Video QA: %s — %s", check["name"], check["detail"])

    def _write_result() -> None:
        (out_dir / "result.json").write_text(
            json.dumps(result, indent=2, default=str), encoding="utf-8")

    # Owner email #1: generation complete (render + QA done), sent
    # before publishing so it arrives even if publishing then defers,
    # is refused, or the QA gate below stops the run. Fail-soft.
    result["email_notifications"]["generated"] = notify.notify_generated(result)
    log.info("Email (generated): %s — %s",
             result["email_notifications"]["generated"].get("status"),
             result["email_notifications"]["generated"].get("reason", ""))
    _write_result()

    if publish:
        if preview or silent:
            raise ValueError("Refusing to publish a preview/silent render")
        if not script_qa["passed"] or not video_qa["passed"]:
            raise RuntimeError("Quality gates failed; artifact kept, nothing "
                               "published. See qa-report.json")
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
    result["instagram"] = instagram_step(
        fmt, publish, result["youtube"]["status"], video_path, meta)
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
