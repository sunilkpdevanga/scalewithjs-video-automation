"""Video rendering — fully animated, Pillow frames piped to ffmpeg.

Shorts (1080x1920@30) and long-form (1920x1080@24) both render real
animated frames (visuals.SceneAnimator): kinetic type, staggered cards,
animated diagrams/code, counters, living background, karaoke caption
pills, glowing progress, and push/wipe transitions between scenes.
No static slides, no slow-zoom filler.

Speed on free 4-vCPU GitHub runners is preserved:
- Long-form renders per-scene segments in parallel (4 workers), each
  segment encoded once at final quality; concat + audio mux is stream
  copy, so there is no second full re-encode (single encode).
- Shorts pipe frames to one superfast encode with 3 encoder threads
  while Pillow composites on the main thread.
- Preview renders at half resolution / reduced fps with identical
  layout proportions (animators are built at preview size directly).
"""

from __future__ import annotations

import logging
import math
import os
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import visuals
from .captions import Caption, slice_captions
from .config import TRANSITION_SECONDS, FormatSpec, Variant, transition_direction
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


def _scene_starts(durations: list[float]) -> list[float]:
    starts, cursor = [], 0.0
    for duration in durations:
        starts.append(cursor)
        cursor += duration + SCENE_GAP_SECONDS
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
                 prev_frame, direction: str, variant):
    text, cap_progress, cap_age = _caption_at(captions, t)
    frame = animator.frame(t, global_t=global_t, caption_text=text,
                           caption_progress=cap_progress, caption_age=cap_age,
                           progress=progress)
    if prev_frame is not None and t < TRANSITION_SECONDS:
        frame = visuals.transition_frame(prev_frame, frame,
                                         t / TRANSITION_SECONDS,
                                         direction, variant)
    return frame


def render_short(scenes: list[Scene], durations: list[float], captions: list[Caption],
                 topic: Topic, spec: FormatSpec, audio: Path, out: Path,
                 preview: bool = False, variant: Variant | None = None) -> Path:
    if variant is not None:
        visuals.set_active_variant(variant)
    render_spec = _preview_spec(spec, preview)
    width, height, fps = render_spec.width, render_spec.height, render_spec.fps
    starts = _scene_starts(durations)
    total = starts[-1] + durations[-1] if durations else 0.0

    animators = [make_scene_renderer(scene, render_spec, topic, i,
                                       len(scenes), durations[i], variant)
                 for i, scene in enumerate(scenes)]
    local_captions = [slice_captions(captions, starts[i],
                                     starts[i] + durations[i]
                                     + SCENE_GAP_SECONDS)
                      for i in range(len(scenes))]
    # Settled final frame of each scene, for push/wipe transitions.
    settled = [animator.frame(durations[i], global_t=starts[i] + durations[i],
                              progress=(starts[i] + durations[i]) / total)
               for i, animator in enumerate(animators)]

    # Exact frame count for the narration length; audio is padded
    # (apad) and output capped with -t instead of -shortest, which
    # made ffmpeg exit at audio end while frames were still being
    # written (BrokenPipeError, GitHub run 53026579413).
    frame_count = max(math.ceil(total * fps), 1)
    loop = _background_loop()
    cmd = ["ffmpeg", "-y", "-v", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}",
           "-r", str(fps), "-i", "-"]
    if loop is not None:
        cmd += ["-stream_loop", "-1", "-i", str(loop), "-i", str(audio),
                "-filter_complex",
                _blend_filter(width, height, fps) + ";[2:a]apad[aout]",
                "-map", "[vout]", "-map", "[aout]"]
    else:
        cmd += ["-i", str(audio), "-filter:a", "apad"]
    cmd += ["-c:v", "libx264", "-preset", "superfast", "-crf", "19",
            "-threads", "3",
            "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.2",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-t", f"{frame_count / fps:.3f}",
            "-movflags", "+faststart", str(out)]

    def frames():
        scene_index = 0
        for frame_no in range(frame_count):
            t = frame_no / fps
            while (scene_index + 1 < len(starts)
                   and starts[scene_index + 1] <= t):
                scene_index += 1
            local_t = t - starts[scene_index]
            # During the inter-scene gap the previous scene holds (its
            # background keeps moving) until the transition pushes in.
            if frame_no % (fps * 10) == 0:
                log.info("Short render %.0f%%",
                         100 * frame_no / max(frame_count, 1))
            yield _scene_frame(
                animators[scene_index], local_t, t,
                local_captions[scene_index],
                min(t / total, 1.0) if total else 0.0,
                settled[scene_index - 1] if scene_index > 0 else None,
                transition_direction(scene_index, variant), variant)

    _pipe_frames(cmd, frames(), "short render")
    return out


def _render_long_segment(job: dict) -> Path:
    """Render + encode one long-form scene segment (the video's only
    encode for that scene; concat/mux later is stream copy).

    Animated Pillow frames pipe into ffmpeg pinned to 1 thread; four
    segments run in parallel on the 4-vCPU runner. The segment opens
    with a push/wipe transition from the previous scene's settled
    frame, so concatenated segments transition seamlessly.
    """
    spec: FormatSpec = job["spec"]
    animator = make_scene_renderer(job["scene"], spec, job["topic"],
                                     job["index"], job["total"],
                                     job["duration"], job["variant"])
    # Poster still of the settled scene (QA / debugging), JPEG q95.
    settled = animator.frame(job["duration"],
                             global_t=job["start"] + job["duration"],
                             progress=job["progress_end"])
    settled.save(job["still"], quality=95)
    prev_frame = None
    if job["prev_scene"] is not None:
        prev_animator = make_scene_renderer(
            job["prev_scene"], spec, job["topic"], job["index"] - 1,
            job["total"], job["prev_duration"], job["variant"])
        prev_frame = prev_animator.frame(
            job["prev_duration"], global_t=job["start"],
            progress=job["start"] / job["total_duration"])
    fps = spec.fps
    segment_seconds = job["duration"] + SCENE_GAP_SECONDS
    frame_count = max(math.ceil(segment_seconds * fps), fps)
    loop = _background_loop()
    cmd = ["ffmpeg", "-y", "-v", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{spec.width}x{spec.height}", "-r", str(fps), "-i", "-"]
    if loop is not None:
        # Offset into the loop by scene start so segments join into
        # one continuous background motion across the concat.
        cmd += ["-stream_loop", "-1", "-ss", f"{job['start'] % 10:.3f}",
                "-i", str(loop),
                "-filter_complex",
                _blend_filter(spec.width, spec.height, fps),
                "-map", "[vout]"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            "-threads", "1",
            "-pix_fmt", "yuv420p", "-profile:v", "high",
            "-r", str(fps), str(job["segment"])]
    def frames():
        for frame_no in range(frame_count):
            t = frame_no / fps
            global_t = job["start"] + t
            yield _scene_frame(
                animator, t, global_t, job["captions"],
                min(global_t / job["total_duration"], 1.0),
                prev_frame, job["direction"], job["variant"])

    _pipe_frames(cmd, frames(), f"long segment {job['index']}")
    return job["segment"]


def render_long(scenes: list[Scene], durations: list[float], captions: list[Caption],
                topic: Topic, spec: FormatSpec, audio: Path, out: Path,
                workdir: Path, preview: bool = False,
                variant: Variant | None = None) -> Path:
    if variant is not None:
        visuals.set_active_variant(variant)
    render_spec = _preview_spec(spec, preview)
    workdir.mkdir(parents=True, exist_ok=True)
    starts = _scene_starts(durations)
    total = starts[-1] + durations[-1] if durations else 0.0

    jobs: list[dict] = []
    for i, (scene, duration) in enumerate(zip(scenes, durations)):
        seg_captions = slice_captions(
            captions, starts[i], starts[i] + duration + SCENE_GAP_SECONDS)
        jobs.append({
            "scene": scene, "prev_scene": scenes[i - 1] if i else None,
            "prev_duration": durations[i - 1] if i else 0.0,
            "topic": topic, "spec": render_spec, "index": i,
            "total": len(scenes), "duration": duration, "start": starts[i],
            "total_duration": max(total, 0.1),
            "progress_end": (starts[i] + duration) / max(total, 0.1),
            "captions": seg_captions, "variant": variant,
            "direction": transition_direction(i, variant),
            "still": workdir / f"still-{i:02d}.jpg",
            "segment": workdir / f"segment-{i:02d}.mp4",
        })

    # Parallel segment renders (4 workers x 1 ffmpeg thread each).
    segment_paths: list[Path] = [job["segment"] for job in jobs]
    done = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(_render_long_segment, job) for job in jobs]
        for future in as_completed(futures):
            future.result()  # propagate the first failure
            done += 1
            log.info("Long segments %d/%d rendered", done, len(jobs))

    listing = workdir / "segments.txt"
    listing.write_text("".join(f"file '{p.name}'\n" for p in segment_paths),
                       encoding="utf-8")
    # Concat + audio mux in one pass, video stream copied (no re-encode).
    _ffmpeg(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
             "-i", str(listing), "-i", str(audio),
             "-map", "0:v", "-map", "1:a",
             "-c:v", "copy", "-filter:a", "apad",
             "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
             "-t", f"{total:.3f}",
             "-movflags", "+faststart", str(out)], timeout=3600)
    return out


def render_video(scenes, durations, captions, topic, spec, audio, out, workdir,
                 preview: bool = False, variant: Variant | None = None) -> Path:
    if spec.is_short:
        return render_short(scenes, durations, captions, topic, spec, audio, out,
                            preview=preview, variant=variant)
    return render_long(scenes, durations, captions, topic, spec, audio, out,
                       workdir, preview=preview, variant=variant)


def chapter_markers(scenes: list[Scene], durations: list[float]) -> list[tuple[float, str]]:
    starts = _scene_starts(durations)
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
