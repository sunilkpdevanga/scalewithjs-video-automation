"""Discovery + validation of reusable generated brand assets.

Premium generated media (Muse Image / Muse Video intros, background loops,
outros, logo) is generated once, reviewed by a human, and committed under
``assets/`` at the repository root. The render pipeline then reuses those
files in every video instead of regenerating (or paying for) them per run.

Contract for callers (render / pipeline integration):

* ``discover_assets()`` returns ``{name: BrandAsset | None}`` for every
  known slot. ``None`` means "absent or invalid — use the procedural
  fallback". It never raises for a missing/corrupt asset.
* ``asset_path("intro")`` is the one-line convenience form returning a
  ``Path`` or ``None``.
* Validation uses ``ffprobe`` when it is on PATH (it always is in the
  workflows, where ffmpeg is installed). Without ffprobe we fall back to
  existence + non-empty + magic-byte checks so unit tests and bare
  checkouts still behave sensibly.
* Stdlib only, no network. See ``assets/README.md`` for the slot specs and
  ``docs/ENGINE.md`` for how assets composite into a video.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

ENV_ASSETS_DIR = "SCALEWITHTECH_ASSETS_DIR"


@dataclass(frozen=True)
class AssetSpec:
    """One reusable brand-asset slot."""

    name: str
    filenames: tuple[str, ...]  # tried in order inside the assets dir
    kind: str  # "video" | "image"
    max_duration_s: float | None = None  # videos only; longer = wrong file
    purpose: str = ""


ASSET_SPECS: dict[str, AssetSpec] = {
    spec.name: spec
    for spec in (
        AssetSpec(
            "intro",
            ("intro.mp4", "intro.webm", "intro.mov"),
            "video",
            max_duration_s=6.0,
            purpose="1.5-3s branded opener, prepended (Shorts: optional, hook first)",
        ),
        AssetSpec(
            "background_loop",
            ("background-loop.mp4", "background_loop.mp4", "background.mp4"),
            "video",
            max_duration_s=60.0,
            purpose="Seamless ambient loop composited under scenes at low opacity",
        ),
        AssetSpec(
            "outro",
            ("outro.mp4", "outro.webm", "outro.mov"),
            "video",
            max_duration_s=8.0,
            purpose="2-4s end card: subscribe CTA + next-video pointer",
        ),
        AssetSpec(
            "logo",
            ("logo.png", "logo.webp", "logo.jpg"),
            "image",
            purpose="Transparent logo mark for header / watermark / thumbnail",
        ),
        AssetSpec(
            "thumbnail_bg",
            ("thumbnail-bg.png", "thumbnail_bg.png", "thumbnail-bg.jpg"),
            "image",
            purpose="Generated thumbnail background plate (text stays procedural)",
        ),
    )
}

# Magic-byte prefixes accepted when ffprobe is unavailable.
_MAGIC: dict[str, tuple[bytes, ...]] = {
    ".mp4": (b"\x00\x00\x00\x18ftyp", b"\x00\x00\x00\x20ftyp", b"\x00\x00\x00\x1cftyp"),
    ".mov": (b"\x00\x00\x00\x14ftyp", b"\x00\x00\x00\x18ftyp"),
    ".webm": (b"\x1a\x45\xdf\xa3",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".webp": (b"RIFF",),
}


@dataclass(frozen=True)
class BrandAsset:
    name: str
    path: Path
    kind: str  # "video" | "image"
    width: int | None = None
    height: int | None = None
    duration_s: float | None = None
    codec: str | None = None
    validated_by: str = "ffprobe"  # "ffprobe" | "magic"

    @property
    def is_portrait(self) -> bool | None:
        if not self.width or not self.height:
            return None
        return self.height > self.width


def default_assets_dir() -> Path:
    """Where committed brand assets live.

    ``$SCALEWITHTECH_ASSETS_DIR`` wins (tests / alternate checkouts);
    otherwise ``<repo>/assets`` relative to this package, which is where
    the workflows check the repository out.
    """
    env = os.environ.get(ENV_ASSETS_DIR)
    if env:
        return Path(env).expanduser()
    return Path(__file__).resolve().parent.parent / "assets"


def _ffprobe(path: Path, ffprobe: str) -> dict | None:
    try:
        proc = subprocess.run(
            [
                ffprobe, "-v", "error", "-print_format", "json",
                "-show_streams", "-show_format", str(path),
            ],
            capture_output=True, text=True, timeout=30, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None


def _magic_ok(path: Path) -> bool:
    prefixes = _MAGIC.get(path.suffix.lower())
    if not prefixes:
        return False
    try:
        with path.open("rb") as fh:
            head = fh.read(16)
    except OSError:
        return False
    # mp4/mov: the ftyp box type sits at offset 4, box size varies.
    if path.suffix.lower() in {".mp4", ".mov"}:
        return len(head) >= 8 and head[4:8] == b"ftyp"
    if path.suffix.lower() == ".webp":
        return head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    return any(head.startswith(p) for p in prefixes)


def validate_asset(
    spec: AssetSpec, path: Path, *, ffprobe: str | None = None
) -> BrandAsset | None:
    """Return a BrandAsset if ``path`` is a usable file for ``spec``.

    ``None`` (=> procedural fallback) for: missing/empty file, ffprobe
    failure, no video/image stream, zero dimensions, zero/over-long
    duration for a video slot. Never raises.
    """
    try:
        if not path.is_file() or path.stat().st_size == 0:
            return None
    except OSError:
        return None

    probe_bin = ffprobe if ffprobe is not None else shutil.which("ffprobe")
    if not probe_bin:
        if _magic_ok(path):
            return BrandAsset(spec.name, path, spec.kind, validated_by="magic")
        return None

    data = _ffprobe(path, probe_bin)
    if not data:
        return None
    streams = data.get("streams") or []
    # Images probe as a single "video" stream (png/mjpeg/webp codec).
    stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if stream is None:
        return None
    width, height = stream.get("width"), stream.get("height")
    if not width or not height:
        return None

    duration: float | None = None
    if spec.kind == "video":
        raw = (data.get("format") or {}).get("duration") or stream.get("duration")
        try:
            duration = float(raw) if raw is not None else None
        except (TypeError, ValueError):
            duration = None
        if duration is None or duration <= 0:
            return None
        if spec.max_duration_s is not None and duration > spec.max_duration_s:
            return None
    return BrandAsset(
        name=spec.name,
        path=path,
        kind=spec.kind,
        width=int(width),
        height=int(height),
        duration_s=duration,
        codec=stream.get("codec_name"),
        validated_by="ffprobe",
    )


def discover_assets(
    assets_dir: Path | str | None = None, *, ffprobe: str | None = None
) -> dict[str, BrandAsset | None]:
    """Map every known slot to a validated asset or ``None`` (fallback)."""
    root = Path(assets_dir).expanduser() if assets_dir else default_assets_dir()
    found: dict[str, BrandAsset | None] = {}
    for name, spec in ASSET_SPECS.items():
        asset: BrandAsset | None = None
        for filename in spec.filenames:
            candidate = root / filename
            if candidate.is_file():
                asset = validate_asset(spec, candidate, ffprobe=ffprobe)
                if asset is not None:
                    break
                # Present but invalid: keep looking at alternate names,
                # then fall back procedurally rather than failing a render.
        found[name] = asset
    return found


def asset_path(
    name: str, assets_dir: Path | str | None = None, *, ffprobe: str | None = None
) -> Path | None:
    """Path of one validated brand asset, or ``None`` for procedural fallback."""
    spec = ASSET_SPECS.get(name)
    if spec is None:
        raise KeyError(f"unknown brand asset slot: {name!r} (known: {sorted(ASSET_SPECS)})")
    root = Path(assets_dir).expanduser() if assets_dir else default_assets_dir()
    for filename in spec.filenames:
        candidate = root / filename
        if candidate.is_file():
            asset = validate_asset(spec, candidate, ffprobe=ffprobe)
            if asset is not None:
                return asset.path
    return None


def available_assets(
    assets_dir: Path | str | None = None, *, ffprobe: str | None = None
) -> dict[str, Path]:
    """Only the slots that resolved — handy for logging / QA reports."""
    return {
        name: asset.path
        for name, asset in discover_assets(assets_dir, ffprobe=ffprobe).items()
        if asset is not None
    }
