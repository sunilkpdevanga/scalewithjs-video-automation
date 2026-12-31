"""Pre-publish quality gates for rendered video."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from .captions import Caption, caption_coverage
from .config import FormatSpec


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


def parse_volume(stderr: str) -> tuple[float | None, float | None]:
    mean = re.search(r"mean_volume:\s*(-?[0-9.]+) dB", stderr)
    peak = re.search(r"max_volume:\s*(-?[0-9.]+) dB", stderr)
    return (float(mean.group(1)) if mean else None,
            float(peak.group(1)) if peak else None)


def qa_video(path: Path, spec: FormatSpec, captions: list[Caption],
             preview: bool = False, silent: bool = False) -> dict:
    checks: list[dict] = []

    def add(name: str, ok: bool, detail: str) -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    size_mb = path.stat().st_size / (1024 * 1024) if path.exists() else 0.0
    add("file_exists", path.exists() and size_mb > 0.05, f"{size_mb:.2f} MB")
    if not path.exists():
        return {"passed": False, "checks": checks}

    info = probe(path)
    streams = info.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
    duration = float(info.get("format", {}).get("duration", 0) or 0)
    width, height = int(video.get("width", 0)), int(video.get("height", 0))

    if preview:
        add("resolution", width >= spec.width // 2 and height >= spec.height // 2,
            f"{width}x{height} (preview)")
        add("duration", duration >= 3, f"{duration:.1f}s (preview)")
    else:
        add("resolution", (width, height) == (spec.width, spec.height),
            f"{width}x{height} (expected {spec.width}x{spec.height})")
        low, high = spec.target_seconds
        add("duration", low * 0.75 <= duration <= high * 1.3,
            f"{duration:.1f}s (target {low}-{high}s)")
    add("video_codec", video.get("codec_name") == "h264", str(video.get("codec_name")))
    add("audio_stream", bool(audio), str(audio.get("codec_name", "missing")))

    # One downsampled decode pass for both black-frame and volume checks
    # (was two full-resolution decodes of the whole video).
    if audio:
        filter_complex = ("[0:v]scale=320:-2,blackdetect=d=1.0:pix_th=0.10[v];"
                          "[0:a]volumedetect[a]")
        qa_args = ["-i", str(path), "-filter_complex", filter_complex,
                   "-map", "[v]", "-map", "[a]", "-f", "null", "-"]
    else:
        qa_args = ["-i", str(path), "-vf",
                   "scale=320:-2,blackdetect=d=1.0:pix_th=0.10",
                   "-an", "-f", "null", "-"]
    qa_stderr = _ffmpeg_stderr(qa_args)
    black = parse_black_duration(qa_stderr)
    add("no_long_black_frames", black <= max(2.0, duration * 0.05),
        f"{black:.1f}s black")

    mean_db, peak_db = parse_volume(qa_stderr)
    if silent:
        add("audio_level", True, "silent test mode")
    else:
        add("audio_level",
            mean_db is not None and -32 <= mean_db <= -8 and (peak_db or 0) <= 0.5,
            f"mean {mean_db} dB, peak {peak_db} dB")

    coverage = caption_coverage(captions, duration)
    add("caption_coverage", coverage >= 0.55, f"{coverage:.0%} of runtime captioned")
    add("file_size", size_mb <= (250 if spec.is_short else 1800), f"{size_mb:.1f} MB")

    return {"passed": all(c["ok"] for c in checks), "checks": checks,
            "duration_seconds": round(duration, 2), "width": width, "height": height,
            "size_mb": round(size_mb, 2)}
