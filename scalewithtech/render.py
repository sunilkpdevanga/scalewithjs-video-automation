"""Video rendering — fully animated, Pillow frames piped to ffmpeg.

Shorts (1440x2560@30) and long-form (2560x1440@24) both render real
animated frames (visuals.SceneAnimator): kinetic type, staggered cards,
animated diagrams/code, counters, living background, karaoke caption
pills, glowing progress, and push/wipe transitions between scenes.
No static slides, no slow-zoom filler.

Highest quality (user direction 2027-01-01): native 1440p-class
masters (Short 1440x2560, long 2560x1440) so YouTube serves the
1440p VP9 tier; file size is deliberately not capped. Encode is
libx264 veryfast crf17 (measured locally: faster/medium crf16 cost
~2x the encode time for no visible gain on this dark neon content;
superfast crf16 bloated bitrate ~2x).

Speed on free 4-vCPU GitHub runners: both formats shard scenes into
~4-6s chunks rendered+encoded in parallel by a process pool of
min(40, cpu*4) workers (16 on the standard runner), each ffmpeg
pinned to 1 thread; concat + audio mux is stream copy (single
encode). Honest limit: 16-40 workers on 4 vCPU do not linearly
speed up — they hide Pillow/ffmpeg/IO stalls and balance chunk
sizes; total CPU is the bound. SWT_RENDER_WORKERS overrides,
SWT_RENDER_POOL=thread forces threads.
- Preview renders at half resolution / reduced fps with identical
  layout proportions (animators are built at preview size directly).
"""

from __future__ import annotations

import logging
import math
import os
import subprocess
import threading
from concurrent.futures import (ProcessPoolExecutor, ThreadPoolExecutor,
                                as_completed)
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path

from . import visuals
from .captions import Caption, slice_captions
from .config import (FormatSpec, Variant, scene_gap_seconds,
                     transition_direction, transition_seconds)
from .models import Scene, Topic
from .tts import SCENE_GAP_SECONDS, probe_duration

log = logging.getLogger(__name__)


def _background_loop() -> Path | None:
    """Muse-generated moving background loop, if present/valid.

    Composited as a low-opacity screen blend over the procedural
    frames in ffmpeg (one extra decode, no extra encode). Missing or
    invalid asset -> procedural living background only. Disable with
    SWT_NO_BG_LOOP=1."""
    if os.environ.get("SWT_NO_BG_LOOP") == "1":
        return None
    try:
        from .engine_assets import asset_path
        return asset_path("background_loop")
    except Exception:  # never fail a render over a brand asset
        return None


def _blend_filter(width: int, height: int, fps: int,
                  loop_index: int = 1, opacity: float = 0.11) -> str:
    """ffmpeg filter: scale/crop the loop to frame, screen-blend it
    over the piped frames at low opacity (moving light streams)."""
    # settb/setpts + shortest: blend framesync against a piped raw
    # stream otherwise buffers/thrashes (long segments crawled).
    # Blend in yuv420p (cheaper than rgb24, same screen look).
    return (f"[{loop_index}:v]scale={width}:{height}:"
            f"force_original_aspect_ratio=increase,"
            f"crop={width}:{height},fps={fps},settb=AVTB,"
            f"setpts=N/({fps}*TB),format=yuv420p[bg];"
            f"[0:v]settb=AVTB,setpts=N/({fps}*TB),format=yuv420p[fg];"
            f"[fg][bg]blend=all_mode=screen:all_opacity={opacity}:"
            f"shortest=1,format=yuv420p[vout]")


def _ffmpeg(cmd: list[str], timeout: int = 3600) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {(proc.stderr or '')[-800:]}")


def _pipe_frames(cmd: list[str], frames, label: str) -> int:
    """Pipe raw frames to ffmpeg; surface the real ffmpeg error.

    GitHub run 53026579413 died with a bare BrokenPipeError: ffmpeg had
    already exited (``-shortest`` ended encoding when the audio stream
    finished, while Python still had ~0.5s of frames to write) and its
    stderr was never read. Drain stderr on a thread (a full stderr
    pipe can also deadlock/block ffmpeg), catch BrokenPipeError, and
    fail with ffmpeg's own message + frames delivered.
    """
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE)
    assert proc.stdin is not None
    stderr_chunks: list[bytes] = []

    def _drain() -> None:
        if proc.stderr is not None:
            stderr_chunks.append(proc.stderr.read() or b"")

    drain = threading.Thread(target=_drain, daemon=True)
    drain.start()
    written = 0
    broken = False
    try:
        for frame in frames:
            try:
                proc.stdin.write(frame.tobytes())
            except (BrokenPipeError, OSError):
                broken = True
                break
            written += 1
    finally:
        try:
            proc.stdin.close()
        except (BrokenPipeError, OSError):
            broken = True
    returncode = proc.wait()
    drain.join(timeout=10)
    if proc.stderr is not None:
        proc.stderr.close()
    stderr = b"".join(stderr_chunks).decode(errors="replace")
    if broken or returncode != 0:
        raise RuntimeError(
            f"ffmpeg {label} failed after {written} frames "
            f"(exit {returncode}): {stderr[-800:] or 'no stderr'}")
    return written


def _scene_starts(durations: list[float],
                  gap: float = SCENE_GAP_SECONDS) -> list[float]:
    starts, cursor = [], 0.0
    for duration in durations:
        starts.append(cursor)
        cursor += duration + gap
    return starts


def _preview_spec(spec: FormatSpec, preview: bool) -> FormatSpec:
    if not preview:
        return spec
    fps = 15 if spec.is_short else 12
    return FormatSpec(spec.name, spec.width // 2, spec.height // 2, fps,
                      0, 0, (0, 0))


def make_scene_renderer(scene: Scene, spec: FormatSpec, topic: Topic,
                        index: int, total: int, duration: float,
                        variant: Variant | None = None):
    """Scene-render interface — the plug-in point for an animation engine.

    Returns a renderer object with one method:

        frame(t, global_t=None, caption_text="", caption_progress=0.0,
              caption_age=9.0, progress=None) -> PIL.Image (RGB, spec size)

    where t is seconds into the scene. The built-in implementation is
    the procedural Pillow animator (visuals.SceneAnimator), which also
    owns safe-zone layout, caption pills and thumbnails, and serves as
    the fallback when no external engine (Manim / Motion Canvas / GSAP)
    is available. An engine layer can replace this factory (or wrap the
    returned renderer) without touching segment encoding, transitions,
    captions timing, or the parallel/single-encode pipeline below.
    """
    return visuals.make_animator(scene, spec, topic, index, total, duration,
                                 variant)


def _caption_at(captions: list[Caption], t: float):
    """(text, progress, age) for the caption active at local time t."""
    for cap in captions:
        if cap.start <= t < cap.end:
            span = max(cap.end - cap.start, 0.01)
            return cap.text, (t - cap.start) / span, t - cap.start
        if cap.start > t:
            break
    return "", 0.0, 9.0


def _scene_frame(animator, t: float, global_t: float, captions, progress,
                 prev_frame, direction: str, variant, fmt: str = "short",
                 caption_t: float | None = None, spec=None):
    # Captions are sliced/re-based to the CHUNK start, while t is
    # scene-local. Looking captions up with scene time made every
    # chunk after the first show stale/no captions (karaoke lag).
    text, cap_progress, cap_age = _caption_at(
        captions, t if caption_t is None else caption_t)
    frame = animator.frame(t, global_t=global_t, caption_text=text,
                           caption_progress=cap_progress, caption_age=cap_age,
                           progress=progress)
    # Gentle long-form transitions (0.75s) vs punchy Shorts (0.45s).
    trans = transition_seconds(fmt)
    if prev_frame is not None and t < trans:
        frame = visuals.transition_frame(prev_frame, frame,
                                         t / trans, direction, variant,
                                         spec=spec)
    return frame


# Highest-quality encode (see module docstring): native 1440p-class,
# veryfast crf17, no maxrate/size cap.
ENCODER_PRESET = "veryfast"
ENCODER_CRF = "17"
CHUNK_SECONDS = {"short": 4.0, "long": 6.0}


def render_workers() -> int:
    """Parallel chunk workers: min(40, cpu*4), env-overridable.

    The user asked for 20-40 workers; on the 4-vCPU GitHub runner
    that is 16 by default (40 would mostly oversubscribe). Workers
    hide stalls and balance chunks; CPU remains the bound.
    """
    raw = os.environ.get("SWT_RENDER_WORKERS", "").strip()
    if raw:
        try:
            return max(1, min(40, int(raw)))
        except ValueError:
            pass
    return min(40, (os.cpu_count() or 4) * 4)


def _chunk_jobs(scenes, durations, captions, topic, spec, variant,
                workdir: Path, stills: bool = False) -> tuple[list, float]:
    gap = scene_gap_seconds(spec.name)
    starts = _scene_starts(durations, gap)
    total = starts[-1] + durations[-1] if durations else 0.0
    chunk_len = CHUNK_SECONDS.get(spec.name, 6.0)
    jobs: list[dict] = []
    for i, (scene, duration) in enumerate(zip(scenes, durations)):
        scene_seconds = duration + (gap if i + 1 < len(scenes) else 0.0)
        offset = 0.0
        part = 0
        while offset < scene_seconds - 1e-9:
            seconds = min(chunk_len, scene_seconds - offset)
            start = starts[i] + offset
            jobs.append({
                "scene": scene,
                "prev_scene": scenes[i - 1] if i and part == 0 else None,
                "prev_duration": durations[i - 1] if i else 0.0,
                "spec": spec, "topic": topic, "index": i,
                "total": len(scenes), "duration": duration,
                "chunk_offset": offset, "chunk_seconds": seconds,
                "start": start, "scene_start": starts[i],
                "total_duration": max(total, 0.1),
                "captions": slice_captions(captions, start,
                                           start + seconds),
                "variant": variant,
                "direction": transition_direction(i, variant),
                "still": (workdir / f"still-{i:02d}.jpg"
                          if stills and offset + seconds
                          >= scene_seconds - 1e-9 else None),
                "segment": workdir / f"segment-{len(jobs):04d}.mp4",
            })
            offset += seconds
            part += 1
    return jobs, total


def _render_chunk(job: dict) -> Path:
    """Render + encode one chunk (the video's only encode for it)."""
    if job["variant"] is not None:
        visuals.set_active_variant(job["variant"])
    spec: FormatSpec = job["spec"]
    animator = make_scene_renderer(job["scene"], spec, job["topic"],
                                   job["index"], job["total"],
                                   job["duration"], job["variant"])
    if job.get("still") is not None:
        settled = animator.frame(
            job["duration"],
            global_t=job["scene_start"] + job["duration"],
            progress=(job["scene_start"] + job["duration"])
            / job["total_duration"])
        settled.save(job["still"], quality=95)
    prev_frame = None
    if job["prev_scene"] is not None:
        prev_animator = make_scene_renderer(
            job["prev_scene"], spec, job["topic"], job["index"] - 1,
            job["total"], job["prev_duration"], job["variant"])
        prev_frame = prev_animator.frame(
            job["prev_duration"], global_t=job["scene_start"],
            progress=job["scene_start"] / job["total_duration"])
    fps = spec.fps
    frame_count = max(math.ceil(job["chunk_seconds"] * fps), 1)
    loop = _background_loop()
    cmd = ["ffmpeg", "-y", "-v", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{spec.width}x{spec.height}", "-r", str(fps), "-i", "-"]
    if loop is not None:
        # Offset into the loop by chunk start so chunks join into one
        # continuous background motion across the concat.
        cmd += ["-stream_loop", "-1", "-ss", f"{job['start'] % 10:.3f}",
                "-i", str(loop),
                "-filter_complex",
                _blend_filter(spec.width, spec.height, fps),
                "-map", "[vout]"]
    cmd += ["-c:v", "libx264", "-preset", ENCODER_PRESET,
            "-crf", ENCODER_CRF, "-threads", "1",
            "-pix_fmt", "yuv420p", "-profile:v", "high",
            "-level", "5.1", "-r", str(fps), str(job["segment"])]

    def frames():
        for frame_no in range(frame_count):
            t = frame_no / fps
            local_t = job["chunk_offset"] + t
            global_t = job["start"] + t
            yield _scene_frame(
                animator, local_t, global_t, job["captions"],
                min(global_t / job["total_duration"], 1.0),
                prev_frame, job["direction"], job["variant"], spec.name,
                caption_t=t, spec=spec)

    _pipe_frames(cmd, frames(),
                 f"{spec.name} chunk scene {job['index']}")
    return job["segment"]


# Backwards-compatible alias (long-form segment = chunk).
_render_long_segment = _render_chunk


def _run_chunk_jobs(jobs: list[dict], label: str) -> None:
    workers = min(render_workers(), max(len(jobs), 1))
    pool_cls = (ThreadPoolExecutor
                if os.environ.get("SWT_RENDER_POOL") == "thread"
                else ProcessPoolExecutor)
    log.info("%s: %d chunks, %d workers (%s)", label, len(jobs),
             workers, pool_cls.__name__)
    try:
        with pool_cls(max_workers=workers) as pool:
            futures = [pool.submit(_render_chunk, job) for job in jobs]
            done = 0
            for future in as_completed(futures):
                future.result()  # propagate the first failure
                done += 1
                if done % 10 == 0 or done == len(jobs):
                    log.info("%s chunks %d/%d rendered", label, done,
                             len(jobs))
    except (BrokenProcessPool, OSError, RuntimeError) as exc:
        if pool_cls is ThreadPoolExecutor:
            raise
        # Process pool unavailable (restricted sandbox): threads still
        # parallelise ffmpeg encodes; Pillow partly releases the GIL.
        log.warning("process pool failed (%s); retrying with threads",
                    exc)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(_render_chunk, job) for job in jobs]
            for future in as_completed(futures):
                future.result()


def _concat_mux(jobs: list[dict], audio: Path, out: Path,
                workdir: Path, total: float) -> Path:
    listing = workdir / "segments.txt"
    listing.write_text("".join(f"file '{job['segment'].name}'\n"
                               for job in jobs), encoding="utf-8")
    # Concat + audio mux in one pass, video stream copied (no
    # re-encode). Audio padded (apad) and capped with -t, never
    # -shortest (BrokenPipeError, GitHub run 53026579413).
    _ffmpeg(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
             "-i", str(listing), "-i", str(audio),
             "-map", "0:v", "-map", "1:a",
             "-c:v", "copy", "-filter:a", "apad",
             "-c:a", "aac", "-b:a", "256k", "-ar", "48000",
             "-t", f"{total:.3f}",
             "-movflags", "+faststart", str(out)], timeout=3600)
    return out


def render_short(scenes: list[Scene], durations: list[float],
                 captions: list[Caption], topic: Topic,
                 spec: FormatSpec, audio: Path, out: Path,
                 preview: bool = False,
                 variant: Variant | None = None) -> Path:
    if variant is not None:
        visuals.set_active_variant(variant)
    render_spec = _preview_spec(spec, preview)
    workdir = out.parent / f".segments-{out.stem}"
    workdir.mkdir(parents=True, exist_ok=True)
    try:
        jobs, total = _chunk_jobs(scenes, durations, captions, topic,
                                  render_spec, variant, workdir)
        _run_chunk_jobs(jobs, "Short render")
        return _concat_mux(jobs, audio, out, workdir, total)
    finally:
        for leftover in workdir.glob("*"):
            leftover.unlink(missing_ok=True)
        workdir.rmdir()


def render_long(scenes: list[Scene], durations: list[float],
                captions: list[Caption], topic: Topic,
                spec: FormatSpec, audio: Path, out: Path,
                workdir: Path, preview: bool = False,
                variant: Variant | None = None) -> Path:
    if variant is not None:
        visuals.set_active_variant(variant)
    render_spec = _preview_spec(spec, preview)
    workdir.mkdir(parents=True, exist_ok=True)
    jobs, total = _chunk_jobs(scenes, durations, captions, topic,
                              render_spec, variant, workdir, stills=True)
    _run_chunk_jobs(jobs, "Long render")
    return _concat_mux(jobs, audio, out, workdir, total)


def render_video(scenes, durations, captions, topic, spec, audio, out, workdir,
                 preview: bool = False, variant: Variant | None = None) -> Path:
    if spec.is_short:
        return render_short(scenes, durations, captions, topic, spec, audio, out,
                            preview=preview, variant=variant)
    return render_long(scenes, durations, captions, topic, spec, audio, out,
                       workdir, preview=preview, variant=variant)


def chapter_markers(scenes: list[Scene], durations: list[float],
                    fmt: str = "long") -> list[tuple[float, str]]:
    starts = _scene_starts(durations, scene_gap_seconds(fmt))
    markers: list[tuple[float, str]] = []
    seen: set[str] = set()
    for scene, start in zip(scenes, starts):
        label = scene.chapter or scene.heading
        if label and label not in seen:
            markers.append((start, label))
            seen.add(label)
    if markers and markers[0][0] > 0.5:
        markers.insert(0, (0.0, "Introduction"))
    elif markers:
        markers[0] = (0.0, markers[0][1])
    return markers


__all__ = ["render_video", "render_short", "render_long", "chapter_markers",
           "make_scene_renderer",
           "probe_duration"]
