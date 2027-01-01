"""Brand and format configuration for ScaleWithTech."""

from __future__ import annotations

import hashlib
import os
from dataclasses import asdict, dataclass

BRAND_NAME = "ScaleWithTech"
BRAND_HANDLE = "@ScaleWithTech"
YOUTUBE_HANDLE = "@ScaleWithTech"
INSTAGRAM_HANDLE = "@scalewithtech.daily"
BRAND_TAGLINE = "Tech, explained clearly."
BRAND_WEBSITE = "scalewithtech.page.dev"
BRAND_WEBSITE_URL = "https://scalewithtech.page.dev"

# Series/playlist thinking (18 pillars): every topic belongs to a
# bingeable series so a viewer who likes one video has an obvious next click.
SERIES_BY_CATEGORY = {
    "JavaScript": "JS in 60 Seconds",
    "TypeScript": "TypeScript, Properly",
    "React": "React Patterns",
    "Next.js": "Next.js in Production",
    "Microfrontends": "Microfrontends, Composed",
    "Node.js": "Node.js Deep Dives",
    "Backend": "Backend Engineering",
    "Microservices": "Microservices in Production",
    "Databases": "Database Decisions",
    "APIs": "API Design Daily",
    "Security": "Security in Practice",
    "Testing": "Testing That Pays",
    "Browser & Performance": "Web Performance Lab",
    "DevOps & Cloud": "Ship It: DevOps & Cloud",
    "System Design": "System Design Daily",
    "AI Engineering": "AI Engineering, Honestly",
    "Career": "Developer Career Moves",
    "Tech Facts": "Tech Facts Worth Knowing",
}


def series_for(category: str) -> str:
    return SERIES_BY_CATEGORY.get(category, "ScaleWithTech Lessons")

# Premium dark theme: deep navy base, electric cyan + violet accents, warm amber
# reserved for warnings/facts so it always means something.
COLORS = {
    "bg_top": (4, 4, 6),
    "bg_bottom": (14, 11, 3),
    "panel": (16, 16, 20),
    "panel_edge": (96, 82, 22),
    "ink": (248, 248, 244),
    "muted": (196, 190, 170),
    "cyan": (255, 214, 0),
    "violet": (255, 170, 0),
    "green": (74, 222, 160),
    "amber": (255, 196, 0),
    "pink": (255, 110, 170),
    "code_bg": (10, 10, 14),
    "red": (255, 64, 64),
}

# Editorial angles: when the topic catalogue cycles, a returning topic is
# re-taught from the next angle (different title, hook and framing), so a
# repeat topic never means repeat content.
ANGLE_IDS = ("core", "common-mistake", "interview", "real-world",
             "comparison", "checklist", "myth-busting", "performance",
             "security", "career")

DEFAULT_CHANNEL_ID = "UCwfSYCXcMwT0FKEsp-TW_bw"
DEFAULT_VOICE = "kokoro:am_echo"  # house Kokoro voice, preview C user-chosen both formats (tts.DEFAULT_VOICE_CHOICE="kokoro"); edge auditions: eric/andrew/brian/guy/christopher


@dataclass(frozen=True)
class FormatSpec:
    name: str  # "short" | "long"
    width: int
    height: int
    fps: int
    min_words: int
    max_words: int
    target_seconds: tuple[int, int]

    @property
    def is_short(self) -> bool:
        return self.name == "short"


# Native 1440p-class masters (user: highest quality/size, "2040p"):
# YouTube serves 1440p VP9 tier; Instagram downscales the Reel.
SHORT = FormatSpec("short", 1440, 2560, 30, 112, 118, (50, 57))
LONG = FormatSpec("long", 2560, 1440, 24, 1050, 3200, (480, 1200))
FORMATS = {"short": SHORT, "long": LONG}


def expected_channel_id() -> str:
    return os.environ.get("EXPECTED_CHANNEL_ID", DEFAULT_CHANNEL_ID).strip()


def env_flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


# ---------------------------------------------------------------------------
# Per-video visual variants
#
# Every video gets a deterministic visual variant seeded by
# format+slug+date+slot+angle: same seed -> identical look (reproducible
# re-renders), different seed -> visibly different palette, glow placement,
# background pattern, card accent and progress style. The wordmark, layout
# grid and readability rules never change, so the brand stays recognisable
# while no two videos look like copies of each other.

@dataclass(frozen=True)
class Palette:
    name: str
    accent: tuple[int, int, int]
    accent2: tuple[int, int, int]
    glow1: tuple[int, int, int]
    glow2: tuple[int, int, int]
    bg_top: tuple[int, int, int]
    bg_bottom: tuple[int, int, int]
    panel_edge: tuple[int, int, int]


PALETTES: tuple[Palette, ...] = (
    # Black/yellow neon is the channel identity in every variant; only
    # the yellow shade, glow warmth and secondary syntax accent rotate.
    Palette("neon-yellow", (255, 214, 0), (255, 170, 0), (80, 64, 4),
            (60, 40, 2), (4, 4, 6), (14, 11, 3), (96, 82, 22)),
    Palette("solar-yellow", (255, 225, 60), (255, 190, 0), (88, 72, 6),
            (64, 44, 2), (5, 5, 4), (16, 13, 3), (104, 90, 24)),
    Palette("amber-neon", (255, 196, 0), (255, 140, 0), (84, 56, 2),
            (66, 34, 0), (6, 4, 3), (18, 12, 2), (110, 84, 20)),
    Palette("lemon-glow", (240, 255, 80), (255, 214, 0), (66, 76, 6),
            (58, 52, 2), (4, 6, 4), (13, 15, 3), (92, 96, 26)),
    Palette("gold-circuit", (255, 205, 40), (86, 200, 255), (78, 60, 4),
            (10, 40, 60), (4, 4, 8), (13, 11, 6), (98, 84, 30)),
    Palette("yellow-violet", (255, 214, 0), (190, 140, 255), (80, 64, 4),
            (44, 26, 70), (5, 4, 8), (15, 11, 8), (100, 84, 34)),
)


@dataclass(frozen=True)
class Variant:
    """Deterministic per-video visual identity (see module note above)."""

    seed: str
    palette: Palette
    orb1: tuple[float, float]   # glow centre, fraction of width/height
    orb2: tuple[float, float]
    pattern: str                # grid | dots | diagonal
    grid_divisor: int           # pattern density
    card_style: int             # 0, 1 or 2: accent-bar / chip treatment
    progress_style: str         # gradient | solid | segmented

    def to_dict(self) -> dict:
        data = asdict(self)
        data["palette"] = self.palette.name
        return data


def variant_for_seed(seed: str) -> Variant:
    digest = hashlib.sha256(seed.encode()).digest()

    def pick(offset: int, options):
        return options[digest[offset] % len(options)]

    def frac(offset: int, low: float, high: float) -> float:
        return round(low + (digest[offset] / 255.0) * (high - low), 3)

    return Variant(
        seed=seed,
        palette=pick(0, PALETTES),
        orb1=(frac(1, -0.15, 0.35), frac(2, -0.15, 0.30)),
        orb2=(frac(3, 0.65, 1.15), frac(4, 0.70, 1.10)),
        pattern=pick(5, ("grid", "dots", "diagonal")),
        grid_divisor=pick(6, (14, 18, 22, 26)),
        card_style=digest[7] % 3,
        progress_style=pick(8, ("gradient", "solid", "segmented")),
    )


def variant_seed(fmt: str, slug: str, on_iso: str, slot: int, angle: str) -> str:
    return f"{fmt}|{slug}|{on_iso}|s{slot}|{angle}"


DEFAULT_VARIANT = variant_for_seed("scalewithtech|default")


# ---------------------------------------------------------------------------
# Premium animation + strict layout safe zones
#
# Every animated element must live inside the content box. The caption pill
# sits below the content box and the footer below the pill (long-form), so
# title, captions and footer can never overlap regardless of text length:
# text auto-fits (shrinks/wraps) inside its box instead of overflowing or
# being truncated.
#
# DUAL-PLATFORM (Shorts): one 1440x2560 master is published to BOTH YouTube
# Shorts and Instagram Reels (@scalewithtech.daily), so key content (hook,
# code, bullets, captions, CTA) must clear the UNION of both platforms' UI:
#
#   Instagram Reels UI (approx., fraction of frame):
#     right rail (like/comment/share/save/profile) right 18%, lower half
#       -> x >= 0.82 * W (=886), y >= 0.50 * H (=960)
#     bottom caption/profile/audio area           bottom 22%
#       -> y >= 0.78 * H (=1498)
#     top bar (Reels title/camera)                top ~10%
#   YouTube Shorts UI (approx.):
#     right rail (like/dislike/comments/share)    right ~15%, from ~45% down
#       -> x >= 0.85 * W (=918), y >= 0.45 * H (=864)
#     bottom title/channel/subscribe area         bottom ~18%
#       -> y >= 0.82 * H (=1574)
#     top search/camera icons                     top ~8%
#
# Union-safe key-content area for Shorts (with a small buffer inside the
# tighter Instagram bounds): x in [0.07W, 0.80W] = [76, 864],
# content y in [0.156H, 0.655H] = [300, 1258], caption pill below the
# content box with its bottom edge at 0.765H = 1469 (above the Instagram
# bottom zone at 1498). Decorative background (glass cards, orbs, rings,
# progress strip) may bleed outside; no text/code/caption may. The old
# Shorts geometry (content right 0.93W, caption bottom 0.90H) sat under
# both platforms' rails/bottom UI and is gone. Long-form is YouTube-only
# and keeps its wider geometry.

# Calm long-form pacing invariant (user, 2027-01-01): nothing rushed,
# a pleasant experience that earns subscriptions. Long-form gets a
# longer inter-scene breath, gentler transitions and a longer settled
# hold after reveals; Shorts stay punchy. Do not speed long-form up
# without user approval.
TRANSITION_SECONDS = 0.45        # Shorts push/wipe between scenes
TRANSITION_SECONDS_BY_FORMAT = {"short": 0.45, "long": 0.75}
SCENE_GAP_BY_FORMAT = {"short": 0.25, "long": 0.65}
REVEAL_SPAN_BY_FORMAT = {"short": 0.72, "long": 0.60}
CAPTION_MAX_WORDS_BY_FORMAT = {"short": 5, "long": 6}


def scene_gap_seconds(fmt: str) -> float:
    return SCENE_GAP_BY_FORMAT.get(fmt, 0.25)


def transition_seconds(fmt: str) -> float:
    return TRANSITION_SECONDS_BY_FORMAT.get(fmt, TRANSITION_SECONDS)

# Platform UI footprints (fractions), documented above.
IG_RIGHT_RAIL_FRACTION = 0.18
IG_RIGHT_RAIL_TOP_FRACTION = 0.50
IG_BOTTOM_FRACTION = 0.22
IG_TOP_FRACTION = 0.10
YT_RIGHT_RAIL_FRACTION = 0.15
YT_RIGHT_RAIL_TOP_FRACTION = 0.45
YT_BOTTOM_FRACTION = 0.18
YT_TOP_FRACTION = 0.08

# Union-safe Shorts geometry derived from the footprints above.
SHORT_SAFE_LEFT_FRACTION = 0.07
SHORT_SAFE_RIGHT_FRACTION = 0.80    # < 1 - IG rail (0.82), with buffer
SHORT_CAPTION_BOTTOM_FRACTION = 0.765  # < 1 - IG bottom (0.78), with buffer

CAPTION_BOTTOM_FRACTION = 0.90   # long-form caption pill bottom edge
CAPTION_BOTTOM_FRACTIONS = {"short": SHORT_CAPTION_BOTTOM_FRACTION,
                            "long": CAPTION_BOTTOM_FRACTION}
CAPTION_MARGIN_FRACTION = 0.08   # long-form caption pill side margin
CONTENT_BOTTOM_FRACTION = {"short": 0.655, "long": 0.765}
CONTENT_TOP_FRACTION = {"short": 0.156, "long": 0.17}
CONTENT_MARGIN_FRACTION = {"short": SHORT_SAFE_LEFT_FRACTION, "long": 0.06}
# Content-box right edge. Long-form keeps the symmetric-margin edge
# (1 - 0.06 = 0.94); Shorts stop at the union-safe right edge.
CONTENT_RIGHT_FRACTION = {"short": SHORT_SAFE_RIGHT_FRACTION, "long": 0.94}
FOOTER_CENTER_FRACTION = {"short": 0.956, "long": 0.95}
HEADER_CENTER_FRACTION = {"short": 0.054, "long": 0.059}

# Cover/thumbnail key-content box (Shorts): the Instagram profile grid
# centre-crops a 9:16 cover to 1:1 and feed previews to 4:5
# (fractions scale with the 1440x2560 master). Logo + key text + chips live inside this box, which is
# inside BOTH crops and inside the union-safe right edge, so the cover
# reads correctly in the grid, in feed, and during Reel playback.
COVER_KEY_BOX_FRACTIONS = (SHORT_SAFE_LEFT_FRACTION, 0.235,
                           SHORT_SAFE_RIGHT_FRACTION, 0.765)


def centre_crop_bounds(width: int, height: int,
                       ratio_w: int, ratio_h: int) -> tuple[int, int, int, int]:
    """(x0, y0, x1, y1) of the centred crop of aspect ratio_w:ratio_h."""
    target = ratio_w / ratio_h
    if width / height > target:      # too wide: crop left/right
        crop_w = int(height * target)
        x0 = (width - crop_w) // 2
        return x0, 0, x0 + crop_w, height
    crop_h = int(width / target)
    y0 = (height - crop_h) // 2
    return 0, y0, width, y0 + crop_h


def cover_key_box(width: int, height: int) -> tuple[int, int, int, int]:
    """Pixel box that cover logo/key text must stay inside (Shorts)."""
    fx0, fy0, fx1, fy1 = COVER_KEY_BOX_FRACTIONS
    return (int(width * fx0), int(height * fy0),
            int(width * fx1), int(height * fy1))
# Entrance timing: elements stagger across this share of the scene so a
# long scene keeps revealing content instead of going static after 2s.
REVEAL_SPAN_FRACTION = 0.72  # Shorts; long-form uses REVEAL_SPAN_BY_FORMAT


def transition_direction(index: int, variant: Variant | None = None) -> str:
    """Deterministic scene-transition style, rotating per scene."""
    style = variant.card_style if variant else 0
    return ("push-left", "push-up", "wipe", "push-right")[(index + style) % 4]
