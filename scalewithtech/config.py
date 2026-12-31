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

# Series/playlist thinking: every topic belongs to a bingeable series so a
# viewer who likes one video has an obvious next click.
SERIES_BY_CATEGORY = {
    "JavaScript": "JS in 60 Seconds",
    "TypeScript": "TypeScript, Properly",
    "React": "React Patterns",
    "Next.js": "Next.js in Production",
    "Node.js": "Node.js Deep Dives",
    "Backend": "Backend Engineering",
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
    "bg_top": (7, 11, 26),
    "bg_bottom": (13, 20, 46),
    "panel": (17, 26, 54),
    "panel_edge": (44, 62, 110),
    "ink": (240, 245, 255),
    "muted": (165, 180, 210),
    "cyan": (45, 212, 255),
    "violet": (150, 110, 255),
    "green": (74, 222, 160),
    "amber": (255, 196, 86),
    "pink": (255, 110, 170),
    "code_bg": (10, 15, 32),
}

# Editorial angles: when the topic catalogue cycles, a returning topic is
# re-taught from the next angle (different title, hook and framing), so a
# repeat topic never means repeat content.
ANGLE_IDS = ("core", "common-mistake", "interview", "real-world",
             "comparison", "checklist", "myth-busting", "performance",
             "security", "career")

DEFAULT_CHANNEL_ID = "UCwfSYCXcMwT0FKEsp-TW_bw"
DEFAULT_VOICE = "en-US-AndrewNeural"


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


SHORT = FormatSpec("short", 1080, 1920, 30, 100, 165, (35, 60))
LONG = FormatSpec("long", 1920, 1080, 24, 1050, 1750, (480, 720))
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
    Palette("electric-cyan", (45, 212, 255), (150, 110, 255), (10, 60, 90),
            (45, 25, 90), (7, 11, 26), (13, 20, 46), (44, 62, 110)),
    Palette("violet-pulse", (167, 120, 255), (255, 110, 200), (55, 25, 105),
            (80, 20, 70), (12, 8, 30), (24, 14, 52), (84, 62, 140)),
    Palette("emerald-signal", (52, 230, 170), (45, 200, 255), (8, 70, 55),
            (10, 45, 85), (5, 16, 22), (10, 32, 40), (36, 96, 96)),
    Palette("amber-forge", (255, 196, 86), (255, 120, 90), (95, 55, 12),
            (85, 28, 28), (20, 13, 10), (38, 24, 18), (120, 84, 52)),
    Palette("rose-circuit", (255, 110, 170), (150, 110, 255), (95, 25, 60),
            (45, 25, 95), (22, 9, 24), (40, 16, 44), (120, 62, 110)),
    Palette("ice-blue", (120, 200, 255), (110, 255, 220), (18, 55, 105),
            (12, 75, 70), (8, 14, 34), (16, 30, 62), (58, 92, 140)),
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
