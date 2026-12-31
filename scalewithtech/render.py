"""Video rendering.

Shorts: animated Pillow frames piped to ffmpeg (kinetic type, captions,
progress, code reveal). Long-form: premium scene stills with slow zoom/pan
and ASS karaoke captions, assembled by ffmpeg — far cheaper on CPU runners
than frame-by-frame rendering for 10 minutes of video.
"""

from __future__ import annotations

import logging
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from PIL import Image, ImageDraw

from . import visuals
from .captions import Caption, slice_captions, to_ass
from .config import FormatSpec, Variant
from .models import Scene, Topic
from .tts import SCENE_GAP_SECONDS, probe_duration

log = logging.getLogger(__name__)


def _ffmpeg(cmd: list[str], timeout: int = 3600) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {(proc.stderr or '')[-800:]}")


def _scene_starts(durations: list[float]) -> list[float]:
    starts, cursor = [], 0.0
    for duration in durations:
        starts.append(cursor)
        cursor += duration + SCENE_GAP_SECONDS
    return starts


def render_short(scenes: list[Scene], durations: list[float], captions: list[Caption],
                 topic: Topic, spec: FormatSpec, audio: Path, out: Path,
                 preview: bool = False, variant: Variant | None = None) -> Path:
    if variant is not None:
        visuals.set_active_variant(variant)
    scale_factor = 0.5 if preview else 1.0
    width, height = int(spec.width * scale_factor), int(spec.height * scale_factor)
    fps = 15 if preview else spec.fps
    starts = _scene_starts(durations)
    total = starts[-1] + durations[-1] if durations else 0.0

    # Pre-render scene bases (code scenes in 3 reveal stages).
    bases: list[list[Image.Image]] = []
    for i, scene in enumerate(scenes):
        if scene.kind == "code":
            variants = [visuals.render_scene_base(scene, spec, topic, i, len(scenes),
                                                  code_reveal=r, variant=variant)
                        for r in (0.34, 0.67, 1.0)]
        else:
            variants = [visuals.render_scene_base(scene, spec, topic, i, len(scenes),
                                                  variant=variant)]
        if preview:
            variants = [v.resize((width, height), Image.LANCZOS) for v in variants]
        bases.append(variants)

    cmd = ["ffmpeg", "-y", "-v", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}",
           "-r", str(fps), "-i", "-", "-i", str(audio),
           "-c:v", "libx264", "-preset", "superfast", "-crf", "19",
           "-threads", "3",
           "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.2",
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
           "-shortest", "-movflags", "+faststart", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    assert proc.stdin is not None
    frame_count = int(total * fps) + fps // 2
    draw_scale = width / 1080.0
    preview_spec = FormatSpec(spec.name, width, height, fps, 0, 0, (0, 0))
    # Pre-rendered once: progress strip + one caption pill per phrase.
    strip = visuals.progress_strip(preview_spec, variant)
    caption_cache: dict[str, object] = {}
    scene_index = 0
    caption_index = 0
    try:
        for frame in range(frame_count):
            t = frame / fps
            # Monotonic pointers: t only moves forward.
            while scene_index + 1 < len(starts) and starts[scene_index + 1] <= t:
                scene_index += 1
            while caption_index < len(captions) and captions[caption_index].end <= t:
                caption_index += 1
            scene_t = t - starts[scene_index] if starts else 0.0
            scene_duration = durations[scene_index] if durations else 1.0
            scene_variants = bases[scene_index]
            base = scene_variants[min(
                int(scene_t / max(scene_duration, 0.1) * len(scene_variants)),
                len(scene_variants) - 1)]
            img = base.copy()
            caption_text = ""
            if caption_index < len(captions):
                cap = captions[caption_index]
                if cap.start <= t < cap.end:
                    caption_text = cap.text
            if caption_text:
                if caption_text not in caption_cache:
                    caption_cache[caption_text] = visuals.caption_overlay(
                        preview_spec, caption_text, draw_scale)
                overlay = caption_cache[caption_text]
                if overlay is not None:
                    pill, pos = overlay  # type: ignore[misc]
                    img.paste(pill, pos, pill)
            filled = int(width * min(t / total, 1.0)) if total else 0
            draw = ImageDraw.Draw(img)
            draw.rectangle([0, 0, width, 8], fill=(30, 42, 80))
            if filled > 0:
                img.paste(strip.crop((0, 0, filled, 8)), (0, 0))
            proc.stdin.write(img.tobytes())
            if frame % (fps * 10) == 0:
                log.info("Short render %.0f%%", 100 * frame / max(frame_count, 1))
    finally:
        proc.stdin.close()
    stderr = proc.stderr.read().decode() if proc.stderr else ""
    if proc.wait() != 0:
        raise RuntimeError(f"ffmpeg short render failed: {stderr[-800:]}")
    return out


def _render_long_segment(job: dict) -> Path:
    """Encode one long-form segment at final quality, captions burned in.

    This is the video's only encode: segments are concatenated with stream
    copy and audio is muxed with -c:v copy, so there is no second full
    re-encode. Runs in a worker thread; ffmpeg is pinned to 1 thread.
    """
    vf = job["vf"]
    if job["ass_path"] is not None:
        ass_escaped = (str(job["ass_path"]).replace("\\", "\\\\")
                       .replace(":", "\\:").replace("'", "\\'"))
        vf = f"{vf},ass='{ass_escaped}'"
    _ffmpeg(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", str(job["still"]),
             "-vf", vf, "-t", f"{job['duration'] + SCENE_GAP_SECONDS:.3f}",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
             "-threads", "1",
             "-pix_fmt", "yuv420p", "-profile:v", "high",
             "-r", str(job["fps"]), str(job["segment"])], timeout=1800)
    return job["segment"]


def render_long(scenes: list[Scene], durations: list[float], captions: list[Caption],
                topic: Topic, spec: FormatSpec, audio: Path, out: Path,
                workdir: Path, preview: bool = False,
                variant: Variant | None = None) -> Path:
    if variant is not None:
        visuals.set_active_variant(variant)
    scale_factor = 0.5 if preview else 1.0
    width, height = int(spec.width * scale_factor), int(spec.height * scale_factor)
    fps = 12 if preview else spec.fps
    workdir.mkdir(parents=True, exist_ok=True)
    starts = _scene_starts(durations)
    font_size = int(54 * scale_factor) if not preview else 30

    # Stills pre-scaled once in Pillow to the 1.1x zoom canvas (2112x1188
    # at full size) so ffmpeg needs no per-frame scale filter; JPEG q95
    # saves far faster than PNG with no visible difference under zoom.
    still_w, still_h = int(width * 1.1), int(height * 1.1)
    jobs: list[dict] = []
    for i, (scene, duration) in enumerate(zip(scenes, durations)):
        still = workdir / f"still-{i:02d}.jpg"
        image = visuals.render_scene_base(scene, spec, topic, i, len(scenes), variant=variant)
        image = image.resize((still_w, still_h), Image.LANCZOS)
        image.save(still, quality=95)
        # Per-segment ASS slice, re-based to the segment start.
        seg_captions = slice_captions(
            captions, starts[i], starts[i] + duration + SCENE_GAP_SECONDS)
        ass_path = None
        if seg_captions:
            ass_path = workdir / f"captions-{i:02d}.ass"
            ass_path.write_text(to_ass(seg_captions, width, height, font_size),
                                encoding="utf-8")
        frames = max(int((duration + SCENE_GAP_SECONDS) * fps), fps)
        style = variant.card_style if variant else 0
        zoom_step = (0.00045, 0.00065, 0.00030)[style]
        zoom_in = (i + style) % 2 == 0
        zoom = (f"min(zoom+{zoom_step},1.07)" if zoom_in
                else f"max(1.07-{zoom_step}*on,1.0)")
        fade = (0.35, 0.5, 0.25)[style]
        vf = (f"zoompan=z='{zoom}':d={frames}:s={width}x{height}:fps={fps},"
              f"fade=t=in:st=0:d={fade},"
              f"fade=t=out:st={max(duration - 0.1, 0.1):.2f}:d={fade}")
        jobs.append({"still": still, "segment": workdir / f"segment-{i:02d}.mp4",
                     "duration": duration, "fps": fps, "vf": vf,
                     "ass_path": ass_path})

    # Parallel segment encodes (4 workers x 1 ffmpeg thread each).
    segment_paths: list[Path] = [job["segment"] for job in jobs]
    done = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(_render_long_segment, job) for job in jobs]
        for future in as_completed(futures):
            future.result()  # propagate the first failure
            done += 1
            log.info("Long segments %d/%d rendered", done, len(jobs))

    listing = workdir / "segments.txt"
    listing.write_text("".join(f"file '{p.name}'\n" for p in segment_paths), encoding="utf-8")
    # Concat + audio mux in one pass, video stream copied (no re-encode).
    _ffmpeg(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
             "-i", str(listing), "-i", str(audio),
             "-map", "0:v", "-map", "1:a",
             "-c:v", "copy",
             "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
             "-shortest", "-movflags", "+faststart", str(out)], timeout=3600)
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


__all__ = ["render_video", "render_short", "render_long", "chapter_markers", "probe_duration"]
