"""Video rendering.

Shorts: animated Pillow frames piped to ffmpeg (kinetic type, captions,
progress, code reveal). Long-form: premium scene stills with slow zoom/pan
and ASS karaoke captions, assembled by ffmpeg — far cheaper on CPU runners
than frame-by-frame rendering for 10 minutes of video.
"""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from . import visuals
from .captions import Caption, to_ass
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


def _caption_at(captions: list[Caption], t: float) -> str:
    # Captions are sorted; linear scan is fine (hundreds of phrases).
    for cap in captions:
        if cap.start <= t < cap.end:
            return cap.text
        if cap.start > t:
            break
    return ""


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
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
           "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.2",
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
           "-shortest", "-movflags", "+faststart", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    assert proc.stdin is not None
    frame_count = int(total * fps) + fps // 2
    draw_scale = width / 1080.0
    preview_spec = FormatSpec(spec.name, width, height, fps, 0, 0, (0, 0))
    try:
        for frame in range(frame_count):
            t = frame / fps
            scene_index = max(i for i, s in enumerate(starts) if s <= t) if starts else 0
            scene_t = t - starts[scene_index]
            scene_duration = durations[scene_index]
            variants = bases[scene_index]
            variant = variants[min(int(scene_t / max(scene_duration, 0.1) * len(variants)),
                                   len(variants) - 1)]
            img = variant.copy()
            draw = ImageDraw.Draw(img, "RGBA")
            visuals.draw_caption(draw, preview_spec, _caption_at(captions, t), draw_scale)
            visuals.draw_progress(draw, preview_spec, t / total if total else 0, variant=variant)
            proc.stdin.write(img.tobytes())
            if frame % (fps * 10) == 0:
                log.info("Short render %.0f%%", 100 * frame / max(frame_count, 1))
    finally:
        proc.stdin.close()
    stderr = proc.stderr.read().decode() if proc.stderr else ""
    if proc.wait() != 0:
        raise RuntimeError(f"ffmpeg short render failed: {stderr[-800:]}")
    return out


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

    segment_paths: list[Path] = []
    for i, (scene, duration) in enumerate(zip(scenes, durations)):
        still = workdir / f"still-{i:02d}.png"
        image = visuals.render_scene_base(scene, spec, topic, i, len(scenes), variant=variant)
        if preview:
            image = image.resize((width, height), Image.LANCZOS)
        image.save(still)
        segment = workdir / f"segment-{i:02d}.mp4"
        frames = max(int((duration + SCENE_GAP_SECONDS) * fps), fps)
        style = variant.card_style if variant else 0
        zoom_step = (0.00045, 0.00065, 0.00030)[style]
        zoom_in = (i + style) % 2 == 0
        zoom = (f"min(zoom+{zoom_step},1.07)" if zoom_in
                else f"max(1.07-{zoom_step}*on,1.0)")
        fade = (0.35, 0.5, 0.25)[style]
        vf = (f"scale={int(width * 1.1)}:{int(height * 1.1)},"
              f"zoompan=z='{zoom}':d={frames}:s={width}x{height}:fps={fps},"
              f"fade=t=in:st=0:d={fade},"
              f"fade=t=out:st={max(duration - 0.1, 0.1):.2f}:d={fade}")
        _ffmpeg(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", str(still),
                 "-vf", vf, "-t", f"{duration + SCENE_GAP_SECONDS:.3f}",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                 "-pix_fmt", "yuv420p", "-r", str(fps), str(segment)], timeout=1800)
        segment_paths.append(segment)
        log.info("Long segment %d/%d rendered", i + 1, len(scenes))

    listing = workdir / "segments.txt"
    listing.write_text("".join(f"file '{p.name}'\n" for p in segment_paths), encoding="utf-8")
    silent_video = workdir / "video-noaudio.mp4"
    _ffmpeg(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
             "-i", str(listing), "-c", "copy", str(silent_video)])

    ass_path = workdir / "captions.ass"
    font_size = int(54 * scale_factor) if not preview else 30
    ass_path.write_text(to_ass(captions, width, height, font_size), encoding="utf-8")
    # Escape path for ffmpeg filter syntax.
    ass_escaped = str(ass_path).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
    _ffmpeg(["ffmpeg", "-y", "-v", "error", "-i", str(silent_video), "-i", str(audio),
             "-vf", f"ass='{ass_escaped}'",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
             "-pix_fmt", "yuv420p", "-profile:v", "high",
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
