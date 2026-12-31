"""Premium brand visuals rendered with Pillow.

One consistent ScaleWithTech look — wordmark, layout grid, glass panels,
kinetic type, syntax-highlighted code cards, diagram/checklist cards — with
a deterministic per-video variant (config.Variant): palette, glow placement,
background pattern, card accent and progress style rotate by seed, so every
video's animation is visibly unique while the brand stays recognisable.
Scene bases are pre-rendered once; per-frame work in render.py only draws
captions/progress/accents, keeping Shorts rendering fast on free CPU runners.
"""

from __future__ import annotations

import math
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .config import (BRAND_HANDLE, BRAND_NAME, COLORS, DEFAULT_VARIANT,
                     INSTAGRAM_HANDLE, FormatSpec, Variant)
from .models import Scene, Topic

_ACTIVE_VARIANT: Variant = DEFAULT_VARIANT


def set_active_variant(variant: Variant) -> Variant:
    """Set the variant for this process (one video per CLI run)."""
    global _ACTIVE_VARIANT
    _ACTIVE_VARIANT = variant
    return variant


def active_variant() -> Variant:
    return _ACTIVE_VARIANT


def _resolve(variant: Variant | None) -> Variant:
    return variant or _ACTIVE_VARIANT


def _c(variant: Variant | None = None) -> dict:
    """Brand colours with the variant palette applied to accent slots."""
    v = _resolve(variant)
    colors = dict(COLORS)
    colors.update({
        "cyan": v.palette.accent,
        "violet": v.palette.accent2,
        "bg_top": v.palette.bg_top,
        "bg_bottom": v.palette.bg_bottom,
        "panel_edge": v.palette.panel_edge,
    })
    return colors


_FONT_CANDIDATES = {
    "bold": [
        "/usr/share/fonts/truetype/inter/Inter-Bold.otf",
        "/usr/share/fonts/opentype/inter/Inter-Bold.otf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    ],
    "regular": [
        "/usr/share/fonts/truetype/inter/Inter-Regular.otf",
        "/usr/share/fonts/opentype/inter/Inter-Regular.otf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    ],
    "mono": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansMono-Regular.ttf",
    ],
    "mono_bold": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansMono-Bold.ttf",
    ],
}


@lru_cache(maxsize=128)
def font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    for candidate in _FONT_CANDIDATES.get(kind, _FONT_CANDIDATES["regular"]):
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default(size=size)


def wrap(draw: ImageDraw.ImageDraw, text: str, fnt, max_width: int) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        current = words[0]
        for word in words[1:]:
            trial = f"{current} {word}"
            if draw.textlength(trial, font=fnt) <= max_width:
                current = trial
            else:
                lines.append(current)
                current = word
        lines.append(current)
    return lines


def _lerp(a: tuple, b: tuple, t: float) -> tuple:
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


@lru_cache(maxsize=16)
def background(width: int, height: int, variant: Variant | None = None) -> Image.Image:
    """Gradient + variant glow orbs + variant pattern (cached per seed)."""
    v = _resolve(variant)
    colors = _c(v)
    top, bottom = colors["bg_top"], colors["bg_bottom"]
    img = Image.new("RGB", (width, height), top)
    draw = ImageDraw.Draw(img)
    steps = 64
    for i in range(steps):
        y0 = height * i // steps
        y1 = height * (i + 1) // steps + 1
        draw.rectangle([0, y0, width, y1], fill=_lerp(top, bottom, i / steps))
    glow = Image.new("RGB", (width, height), (0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    r = int(width * 0.55)
    for (fx, fy), fill in ((v.orb1, v.palette.glow1), (v.orb2, v.palette.glow2)):
        cx, cy = int(width * fx), int(height * fy)
        gdraw.ellipse([cx - r // 2, cy - r // 2, cx + r // 2, cy + r // 2], fill=fill)
    glow = glow.filter(ImageFilter.GaussianBlur(radius=max(width // 14, 20)))
    img = Image.blend(img, Image.blend(img, glow, 0.85), 0.55)
    draw = ImageDraw.Draw(img, "RGBA")
    grid = max(width // v.grid_divisor, 32)
    if v.pattern == "dots":
        dot = max(width // 360, 2)
        for x in range(grid // 2, width, grid):
            for y in range(grid // 2, height, grid):
                draw.ellipse([x - dot, y - dot, x + dot, y + dot],
                             fill=(255, 255, 255, 16))
    elif v.pattern == "diagonal":
        for x in range(-height, width, grid):
            draw.line([(x, height), (x + height, 0)],
                      fill=(255, 255, 255, 9), width=1)
    else:  # grid
        for x in range(0, width, grid):
            draw.line([(x, 0), (x, height)], fill=(255, 255, 255, 10), width=1)
        for y in range(0, height, grid):
            draw.line([(0, y), (width, y)], fill=(255, 255, 255, 10), width=1)
    return img

def _rounded(draw, box, radius, **kwargs):
    draw.rounded_rectangle(box, radius=radius, **kwargs)


def _header(draw, spec: FormatSpec, topic: Topic, scale: float) -> None:
    margin = int(spec.width * 0.07)
    y = int(spec.height * (0.045 if spec.is_short else 0.055))
    logo_r = int(26 * scale)
    cx, cy = margin + logo_r, y + logo_r
    draw.ellipse([cx - logo_r, cy - logo_r, cx + logo_r, cy + logo_r],
                 outline=_c()["cyan"], width=max(int(5 * scale), 2))
    draw.polygon([(cx - logo_r * 0.35, cy - logo_r * 0.45),
                  (cx - logo_r * 0.35, cy + logo_r * 0.45),
                  (cx + logo_r * 0.55, cy)], fill=_c()["cyan"])
    draw.text((cx + logo_r + int(18 * scale), cy), BRAND_NAME,
              font=font("bold", int(40 * scale)), fill=_c()["ink"], anchor="lm")
    category = topic.category.upper()
    fnt = font("bold", int(26 * scale))
    tw = draw.textlength(category, font=fnt)
    pad = int(22 * scale)
    x1 = spec.width - margin
    _rounded(draw, [x1 - tw - pad * 2, cy - int(30 * scale), x1, cy + int(30 * scale)],
             int(30 * scale), outline=_c()["panel_edge"], width=max(int(2 * scale), 1))
    draw.text((x1 - pad, cy), category, font=fnt, fill=_c()["cyan"], anchor="rm")


def _footer(draw, spec: FormatSpec, scale: float) -> None:
    margin = int(spec.width * 0.07)
    y = spec.height - int(spec.height * (0.035 if spec.is_short else 0.05))
    draw.text((margin, y), BRAND_HANDLE, font=font("regular", int(28 * scale)),
              fill=_c()["muted"], anchor="lm")
    draw.text((spec.width - margin, y), "Tech, explained clearly.",
              font=font("regular", int(28 * scale)), fill=_c()["muted"], anchor="rm")


def _accent_bar(draw, x, y, length, scale):
    steps = 24
    height = max(int(10 * scale), 4)
    for i in range(steps):
        color = _lerp(_c()["cyan"], _c()["violet"], i / steps)
        x0 = x + length * i // steps
        x1 = x + length * (i + 1) // steps + 1
        draw.rectangle([x0, y, x1, y + height], fill=color)
    r = height // 2
    draw.ellipse([x - r, y, x + r, y + height], fill=_c()["cyan"])
    draw.ellipse([x + length - r, y, x + length + r, y + height], fill=_c()["violet"])


_KEYWORDS = {"const", "let", "var", "function", "return", "if", "else", "for", "while",
             "await", "async", "new", "class", "extends", "import", "from", "export",
             "try", "catch", "throw", "typeof", "instanceof", "of", "in", "switch",
             "case", "break", "default", "this", "null", "undefined", "true", "false",
             "interface", "type", "enum", "SELECT", "FROM", "WHERE", "JOIN", "GROUP",
             "ORDER", "BY", "LIMIT", "INSERT", "UPDATE", "DELETE", "CREATE", "TABLE"}
_TOKEN_RE = re.compile(
    r"(//.*$|#.*$)|('(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"|`(?:[^`\\]|\\.)*`)"
    r"|\b(\d+(?:\.\d+)?)\b|([A-Za-z_$][\w$]*)", re.MULTILINE)


def _draw_code(draw, code: str, box, scale: float, reveal: float = 1.0) -> None:
    x0, y0, x1, y1 = box
    _rounded(draw, box, int(28 * scale), fill=_c()["code_bg"],
             outline=_c()["panel_edge"], width=max(int(2 * scale), 1))
    # Window chrome
    for i, color in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        cx = x0 + int((44 + i * 44) * scale)
        cy = y0 + int(42 * scale)
        r = int(13 * scale)
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)
    lines = code.strip("\n").splitlines()[:14]
    # Fit font to longest line.
    longest = max((len(ln) for ln in lines), default=10)
    size = int(40 * scale)
    while size > int(20 * scale) and longest * size * 0.60 > (x1 - x0 - 90 * scale):
        size -= 2
    fnt = font("mono", size)
    line_h = int(size * 1.45)
    visible = max(1, math.ceil(len(lines) * reveal))
    y = y0 + int(96 * scale)
    for idx, line in enumerate(lines[:visible]):
        if y + line_h > y1 - int(20 * scale):
            break
        draw.text((x0 + int(36 * scale), y), f"{idx + 1:>2}",
                  font=font("mono", int(size * 0.8)), fill=(90, 105, 140))
        x = x0 + int(96 * scale)
        pos = 0
        for match in _TOKEN_RE.finditer(line):
            if match.start() > pos:
                segment = line[pos:match.start()]
                draw.text((x, y), segment, font=fnt, fill=(200, 212, 235))
                x += draw.textlength(segment, font=fnt)
            token = match.group(0)
            if match.group(1):
                color = (110, 125, 155)
            elif match.group(2):
                color = _c()["green"]
            elif match.group(3):
                color = _c()["amber"]
            elif token in _KEYWORDS:
                color = _c()["pink"]
            elif line[match.end():match.end() + 1] == "(":
                color = _c()["cyan"]
            else:
                color = (225, 233, 250)
            draw.text((x, y), token, font=fnt, fill=color)
            x += draw.textlength(token, font=fnt)
            pos = match.end()
        if pos < len(line):
            draw.text((x, y), line[pos:], font=fnt, fill=(200, 212, 235))
        y += line_h


def _draw_bullets(draw, bullets, x, y, max_width, scale, check: bool = False,
                  font_size: int = 42, max_lines: int = 3) -> int:
    fnt = font("regular", int(font_size * scale))
    line_step = int(font_size * 1.34 * scale)
    for bullet in bullets[:5]:
        lines = wrap(draw, bullet, fnt, max_width - int(70 * scale))[:max_lines]
        marker_y = y + int(26 * scale)
        if check:
            draw.ellipse([x, marker_y - int(20 * scale), x + int(40 * scale),
                          marker_y + int(20 * scale)], outline=_c()["green"],
                         width=max(int(3 * scale), 1))
            draw.line([(x + int(10 * scale), marker_y), (x + int(18 * scale),
                       marker_y + int(10 * scale)), (x + int(32 * scale),
                       marker_y - int(12 * scale))], fill=_c()["green"],
                      width=max(int(4 * scale), 2))
        else:
            draw.ellipse([x + int(6 * scale), marker_y - int(10 * scale),
                          x + int(26 * scale), marker_y + int(10 * scale)],
                         fill=_c()["cyan"])
        for line in lines:
            draw.text((x + int(70 * scale), y), line, font=fnt, fill=_c()["ink"])
            y += line_step
        y += int(22 * scale)
    return y


def _draw_diagram(draw, bullets, box, scale) -> None:
    """Horizontal flow diagram: labelled boxes joined by arrows."""
    x0, y0, x1, y1 = box
    items = list(bullets[:4]) or ["Input", "Process", "Output"]
    gap = int(46 * scale)
    box_w = (x1 - x0 - gap * (len(items) - 1)) // len(items)
    box_h = int(190 * scale)
    y = y0 + ((y1 - y0) - box_h) // 2
    fnt = font("bold", int(34 * scale))
    for i, item in enumerate(items):
        bx = x0 + i * (box_w + gap)
        _rounded(draw, [bx, y, bx + box_w, y + box_h], int(24 * scale),
                 fill=_c()["panel"], outline=_c()["cyan"] if i % 2 == 0 else _c()["violet"],
                 width=max(int(3 * scale), 1))
        lines = wrap(draw, item, fnt, box_w - int(36 * scale))[:3]
        ty = y + box_h // 2 - len(lines) * int(24 * scale)
        for line in lines:
            draw.text((bx + box_w // 2, ty), line, font=fnt, fill=_c()["ink"], anchor="ma")
            ty += int(48 * scale)
        if i < len(items) - 1:
            ax = bx + box_w + int(8 * scale)
            ay = y + box_h // 2
            draw.line([(ax, ay), (ax + gap - int(16 * scale), ay)],
                      fill=_c()["cyan"], width=max(int(5 * scale), 2))
            draw.polygon([(ax + gap - int(16 * scale), ay - int(12 * scale)),
                          (ax + gap - int(16 * scale), ay + int(12 * scale)),
                          (ax + gap - int(2 * scale), ay)], fill=_c()["cyan"])


def render_scene_base(scene: Scene, spec: FormatSpec, topic: Topic,
                      index: int, total: int, code_reveal: float = 1.0,
                      variant: Variant | None = None) -> Image.Image:
    """Render one scene's static base image at full format resolution."""
    if variant is not None:
        set_active_variant(variant)
    scale = spec.width / 1080.0
    img = background(spec.width, spec.height, _resolve(variant)).copy()
    draw = ImageDraw.Draw(img, "RGBA")
    margin = int(spec.width * 0.07)
    content_w = spec.width - margin * 2
    _header(draw, spec, topic, scale)
    _footer(draw, spec, scale)

    if spec.is_short:
        top = int(spec.height * 0.16)
        bottom = int(spec.height * 0.72)  # keep clear of Shorts caption/UI zone
    else:
        top = int(spec.height * 0.20)
        bottom = int(spec.height * 0.80)

    kind = scene.kind
    if kind == "hook":
        variant = _resolve(None)
        bar_len = (220, 340, 150)[variant.card_style]
        _accent_bar(draw, margin, top, int(bar_len * scale), scale)
        if variant.card_style == 2:
            _accent_bar(draw, margin, top + int(26 * scale), int(90 * scale), scale)
        fnt = font("bold", int((92 if spec.is_short else 84) * scale))
        y = top + int(60 * scale)
        for line in wrap(draw, scene.heading, fnt, content_w)[:5]:
            draw.text((margin, y), line, font=fnt, fill=_c()["ink"])
            y += int(112 * scale)
        draw.text((margin, y + int(30 * scale)), topic.category,
                  font=font("bold", int(40 * scale)), fill=_c()["cyan"])
        if spec.is_short:
            # Roadmap chips fill the frame and set up the open loop.
            chips = tuple(scene.bullets[:3]) or ("3 key ideas", "Real code", "The trap")
            chip_y = bottom - int(120 * scale)
            chip_w = (content_w - int(40 * scale)) // 3
            for i, chip in enumerate(chips):
                cx = margin + i * (chip_w + int(20 * scale))
                _rounded(draw, [cx, chip_y, cx + chip_w, chip_y + int(84 * scale)],
                         int(42 * scale), fill=(17, 26, 54, 200),
                         outline=(_c()["cyan"] if _resolve(None).card_style == 1
                                  else _c()["panel_edge"]),
                         width=max(int(2 * scale), 1))
                draw.text((cx + chip_w // 2, chip_y + int(42 * scale)), chip,
                          font=font("bold", int(34 * scale)), fill=_c()["ink"],
                          anchor="mm")
    elif kind == "code":
        draw.text((margin, top), scene.heading, font=font("bold", int(58 * scale)),
                  fill=_c()["ink"])
        _accent_bar(draw, margin, top + int(84 * scale), int(180 * scale), scale)
        code_text = scene.code or topic.code
        line_count = len(code_text.strip().splitlines())
        box_bottom = min(bottom, top + int((300 + line_count * 62) * scale))
        box = [margin, top + int(140 * scale), spec.width - margin, box_bottom]
        _draw_code(draw, code_text, box, scale, reveal=code_reveal)
    elif kind in ("roadmap", "recap"):
        draw.text((margin, top), scene.heading, font=font("bold", int(64 * scale)),
                  fill=_c()["ink"])
        _accent_bar(draw, margin, top + int(92 * scale), int(180 * scale), scale)
        if spec.is_short:
            bullets = [b if len(b) <= 88 else b[:85].rstrip() + "…"
                       for b in scene.bullets]
            _draw_bullets(draw, bullets, margin, top + int(150 * scale),
                          content_w, scale, check=(kind == "recap"),
                          font_size=42, max_lines=2)
        else:
            # Long-form cards show short labels; narration carries the detail.
            bullets = []
            for bullet in scene.bullets:
                words = bullet.split()
                bullets.append(" ".join(words[:9]) + ("…" if len(words) > 9 else ""))
            _draw_bullets(draw, bullets, margin, top + int(125 * scale),
                          content_w, scale, check=(kind == "recap"),
                          font_size=27, max_lines=2)
    elif kind == "diagram":
        draw.text((margin, top), scene.heading, font=font("bold", int(64 * scale)),
                  fill=_c()["ink"])
        _draw_diagram(draw, scene.bullets, [margin, top + int(160 * scale),
                                            spec.width - margin, bottom], scale)
    elif kind == "cta":
        cy = (top + bottom) // 2
        draw.text((spec.width // 2, cy - int(190 * scale)), BRAND_NAME,
                  font=font("bold", int(96 * scale)), fill=_c()["ink"], anchor="ma")
        _accent_bar(draw, spec.width // 2 - int(160 * scale), cy - int(40 * scale),
                    int(320 * scale), scale)
        draw.text((spec.width // 2, cy + int(30 * scale)), "Tech, explained clearly.",
                  font=font("regular", int(46 * scale)), fill=_c()["muted"], anchor="ma")
        draw.text((spec.width // 2, cy + int(130 * scale)), BRAND_HANDLE,
                  font=font("bold", int(44 * scale)), fill=_c()["cyan"], anchor="ma")
        if not spec.is_short:
            draw.text((spec.width // 2, cy + int(205 * scale)),
                      f"Daily Reels: {INSTAGRAM_HANDLE}",
                      font=font("regular", int(36 * scale)), fill=_c()["muted"],
                      anchor="ma")
        # Recap bullets are narrated; the end card stays clean and brand-led.
    else:  # point, pitfall, fact, chapter, exercise
        accent = {"pitfall": _c()["amber"], "fact": _c()["violet"],
                  "exercise": _c()["green"]}.get(kind, _c()["cyan"])
        label = {"pitfall": "THE COMMON TRAP", "fact": "WORTH KNOWING",
                 "exercise": "TRY THIS TODAY"}.get(kind, scene.heading.upper())
        draw.text((margin, top), label, font=font("bold", int(38 * scale)), fill=accent)
        _accent_bar(draw, margin, top + int(64 * scale), int(180 * scale), scale)
        body = scene.body or scene.heading
        # Oversized ghost glyph adds depth without clutter.
        ghost = {"pitfall": "!", "fact": "?", "exercise": ">"}.get(kind, str(index + 1))
        draw.text((spec.width - margin, bottom - int(40 * scale)), ghost,
                  font=font("bold", int(340 * scale)), fill=(70, 110, 190, 42),
                  anchor="rb")
        fnt = font("bold", int((68 if spec.is_short else 60) * scale))
        y = top + int(140 * scale)
        for line in wrap(draw, body, fnt, content_w)[:6]:
            draw.text((margin, y), line, font=fnt, fill=_c()["ink"])
            y += int(86 * scale)
        if scene.bullets:
            draw.text((margin, bottom - int(70 * scale)), scene.bullets[0],
                      font=font("bold", int(34 * scale)), fill=_c()["muted"])
    return img


def caption_overlay(spec: FormatSpec, text: str, scale: float):
    """Caption pill as a cropped RGBA overlay + paste position (cacheable).

    The Short producer caches one overlay per caption phrase instead of
    re-wrapping/re-drawing text on every frame.
    """
    if not text:
        return None
    fnt = font("bold", int(52 * scale))
    margin = int(spec.width * 0.08)
    # Measure with a throwaway draw context.
    probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    lines = wrap(probe, text, fnt, spec.width - margin * 2 - int(60 * scale))[:3]
    line_h = int(66 * scale)
    box_h = line_h * len(lines) + int(44 * scale)
    box_w = spec.width - margin * 2
    overlay = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay, "RGBA")
    _rounded(draw, [0, 0, box_w - 1, box_h - 1], int(30 * scale),
             fill=(5, 8, 18, 215), outline=_c()["cyan"] + (160,),
             width=max(int(2 * scale), 1))
    y = int(22 * scale)
    for line in lines:
        draw.text((box_w // 2, y), line, font=fnt, fill=(255, 255, 255), anchor="ma")
        y += line_h
    y1 = int(spec.height * 0.90)
    return overlay, (margin, y1 - box_h)


def draw_caption(draw: ImageDraw.ImageDraw, spec: FormatSpec, text: str, scale: float) -> None:
    """Burned caption pill in the Shorts-safe zone."""
    result = caption_overlay(spec, text, scale)
    if result is None:
        return
    overlay, (x, y) = result
    draw._image.paste(overlay, (x, y), overlay)  # noqa: SLF001 - same-package helper


def progress_strip(spec: FormatSpec, variant: Variant | None = None) -> Image.Image:
    """Full-width 8px progress fill, pre-rendered once per video.

    Per frame the producer pastes a crop of this strip; the gradient is
    mapped across the full width so colours stay fixed as it fills.
    """
    v = _resolve(variant)
    colors = _c(v)
    strip = Image.new("RGB", (spec.width, 8), colors["cyan"])
    draw = ImageDraw.Draw(strip)
    if v.progress_style == "segmented":
        segment = max(spec.width // 24, 24)
        x = 0
        i = 0
        while x < spec.width:
            color = colors["cyan"] if i % 2 == 0 else colors["violet"]
            draw.rectangle([x, 0, min(x + segment - 6, spec.width), 8], fill=color)
            if x + segment - 6 < spec.width:
                draw.rectangle([x + segment - 6, 0, min(x + segment, spec.width), 8],
                               fill=(30, 42, 80))
            x += segment
            i += 1
    elif v.progress_style != "solid":  # gradient
        steps = 64
        for i in range(steps):
            x0 = spec.width * i // steps
            x1 = spec.width * (i + 1) // steps + 1
            draw.rectangle([x0, 0, x1, 8],
                           fill=_lerp(colors["cyan"], colors["violet"], i / steps))
    return strip


def draw_progress(draw: ImageDraw.ImageDraw, spec: FormatSpec, fraction: float,
                  variant: Variant | None = None) -> None:
    fraction = min(max(fraction, 0.0), 1.0)
    draw.rectangle([0, 0, spec.width, 8], fill=(30, 42, 80))
    filled = int(spec.width * fraction)
    if filled > 0:
        strip = progress_strip(spec, variant)
        draw._image.paste(strip.crop((0, 0, filled, 8)), (0, 0))  # noqa: SLF001


def render_thumbnail(topic: Topic, spec: FormatSpec, title: str,
                     variant: Variant | None = None) -> Image.Image:
    if variant is not None:
        set_active_variant(variant)
    width, height = (1080, 1920) if spec.is_short else (1280, 720)
    scale = width / 1080.0
    img = background(width, height, _resolve(variant)).copy()
    draw = ImageDraw.Draw(img, "RGBA")
    margin = int(width * 0.07)
    _header(draw, FormatSpec(spec.name, width, height, spec.fps, 0, 0, (0, 0)), topic, scale)
    # Short, punchy thumbnail text: first clause of the title.
    short_title = re.split(r"[:\-–—]", title)[0].strip()
    words = short_title.split()
    if len(words) > 7:
        short_title = " ".join(words[:7])
    fnt = font("bold", int((104 if spec.is_short else 84) * scale))
    lines = wrap(draw, short_title, fnt, width - margin * 2)[:4]
    total_h = len(lines) * int(124 * scale)
    y = max((height - total_h) // 2, int(height * 0.26))
    _accent_bar(draw, margin, y - int(64 * scale), int(240 * scale), scale)
    for line in lines:
        draw.text((margin + 4, y + 4), line, font=fnt, fill=(0, 0, 0, 160))
        draw.text((margin, y), line, font=fnt, fill=_c()["ink"])
        y += int(124 * scale)
    draw.text((margin, y + int(36 * scale)), topic.category.upper(),
              font=font("bold", int(40 * scale)), fill=_c()["cyan"])
    return img
