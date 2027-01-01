"""Procedural 3D tech scenes — the Burj-Khalifa-Reel feel, for tech.

User direction (2027-01-01): build videos like the reference Reel
(low-poly 3D world, orbiting/push-in camera, day -> sunset -> night
lighting arc, diagram metaphors) for BOTH Shorts and long-form, in
the shared engine, free and automatic for every video, zero paid
credits — with better captions/teaching than the reference (which
has no on-screen text at all).

Engine choice (measured, docs/ENGINE.md section 10): a deterministic
software 3D renderer in numpy + Pillow, NOT Three.js/headless
Chromium. Headless WebGL on a GPU-less GitHub runner is software
rasterised and the capture alone measured ~71 ms/frame at 1080x1920
(ENGINE.md section 6) before any scene cost, plus a ~110 MB Chromium
download and npm dependency chain in both workflows. This renderer
needs no new dependency (numpy + Pillow already ship), is a pure
function of (seed, t) so chunk-parallel rendering stays byte-stable,
and costs a few ms/frame: flat-shaded low-poly faces, painter's
algorithm, rendered at half resolution and upscaled (flat shading +
glow upscale cleanly; all text/captions stay native 1440p-class in
visuals.SceneAnimator on top).

Scene library (mapped from topic category + keywords):
  server    API gateway / rack towers with blinking slots, packet arcs
  database  stacked-disc cylinder, query packets spiralling up
  network   node graph with travelling packets (also AI layers and
            Microservices: services as nodes, calls as packets)
  code_city tapered code tower + window-lit city (JS/TS/React/facts)
  cache     glowing layered slabs, fast top-layer packet
  queue     conveyor pipeline with moving packages
  browser   tilted browser slab + phone, moving cursor (also
            Microfrontends: composed UI pieces inside one shell)
  security  shield + rotating vault ring
  cloud     cloud puffs raining data onto servers
  tower     generic hero tower (fallback world)

Every world: seeded city ring + ground grid, ambient particles,
continuous orbiting push-in camera (orbit + dolly breathing + focal
punch + gentle roll + look drift), floating glass code panels with
syntax bars orbiting the hero (the reference Short's depth cards, in
3D), a ground beat ring expanding every 2.8s/3.6s in sync with
visuals.draw_cinematic_beat, lighting arc driven by video progress
(dawn teal -> sunset amber -> night neon, stars + emissive
windows/fireworks), animated flow (packets/nodes/conveyor) so no
frame is ever static. Any failure -> caller falls back to the 2D
living background; a render never fails over 3D. Disable with
SWT_NO_3D=1.
"""

from __future__ import annotations

import hashlib
import math
import os

import numpy as np
from PIL import Image, ImageDraw

from .config import Variant
from .models import Scene, Topic

# Scene kinds that get a 3D world. Code/demo/recap/pitfall/exercise
# stay on the 2D background: dense text/code readability wins there.
ELIGIBLE_KINDS = frozenset(
    {"hook", "chapter", "diagram", "point", "fact", "cta"})

# How much the world is darkened under the text layer, per scene kind.
# Hook/CTA are the showcase beats (vivid); teaching scenes dim more.
# Sample17 review: bright 3D UI bars crossed the hook/point text.
# Text always wins: hook/point worlds are dimmed hard, showcase
# motion comes from camera/particles, not bright panels under type.
DIM_BY_KIND = {"hook": 0.55, "cta": 0.50, "diagram": 0.55,
               "chapter": 0.60, "point": 0.65, "fact": 0.60}

_CATEGORY_WORLD = {
    "JavaScript": "code_city", "TypeScript": "code_city",
    "React": "browser", "Next.js": "browser",
    "Microfrontends": "browser",
    "Node.js": "server", "Backend": "server", "APIs": "server",
    "Microservices": "network",
    "Databases": "database", "Security": "security",
    "Testing": "network", "Browser & Performance": "browser",
    "DevOps & Cloud": "cloud", "System Design": "network",
    "AI Engineering": "network", "Career": "code_city",
    "Tech Facts": "tower",
}

_KEYWORD_WORLDS = (
    # Architecture pillars before generic frontend/server words, so a
    # microfrontend API story stays in the browser world and a
    # microservices gateway story stays in the network world.
    # (Haystack hyphens are folded to spaces: "single spa".)
    (("microfrontend", "micro frontend", "module federation",
      "single spa", "remote entry", "app shell"), "browser"),
    (("microservice", "service mesh", "service discovery",
      "saga pattern", "distributed tracing"), "network"),
    (("cache", "memo", "cdn"), "cache"),
    (("queue", "kafka", "job", "worker", "pipeline", "stream"), "queue"),
    (("database", "sql", "postgres", "index", "query", "pagination",
      "storage", "redis"), "database"),
    (("auth", "jwt", "password", "security", "xss", "csrf", "session",
      "cookie", "token", "encrypt"), "security"),
    (("cloud", "deploy", "docker", "kubernetes", "serverless", "aws"),
     "cloud"),
    ((" api ", "server", "endpoint", " rest ", "graphql", "gateway",
      "express", "node"), "server"),
    (("browser", " dom ", "render", "react", "css", "html", "frontend",
      "performance"), "browser"),
    (("network", "distributed", "scale", "load balanc", "microservice",
      "system design", " ai ", "model", "neural"), "network"),
)


def world_kind_for(topic: Topic, scene: Scene) -> str | None:
    """3D world for this scene, or None to keep the 2D background."""
    if scene.kind not in ELIGIBLE_KINDS:
        return None
    if os.environ.get("SWT_NO_3D") == "1":
        return None
    haystack = f"{topic.slug} {topic.title} {scene.heading}".lower().replace("-", " ")
    haystack = f" {haystack} "
    for words, kind in _KEYWORD_WORLDS:
        if any(w in haystack for w in words):
            return kind
    return _CATEGORY_WORLD.get(topic.category, "tower")


# ---------------------------------------------------------------------------
# Lighting arc: dawn teal -> sunset amber -> night neon (by progress)

# (sky_top, sky_horizon, fog, sun_colour, sun_intensity, emissive_boost)
_ARC = (
    (0.00, (10, 42, 66), (26, 84, 96), (18, 52, 66), (190, 230, 255), 0.95, 0.55),
    (0.42, (16, 40, 74), (64, 92, 96), (30, 58, 72), (255, 226, 170), 1.00, 0.70),
    (0.68, (34, 22, 58), (196, 96, 44), (74, 48, 52), (255, 150, 70), 0.85, 1.00),
    (0.86, (6, 8, 26), (38, 30, 62), (16, 18, 40), (150, 170, 255), 0.55, 1.45),
    (1.00, (3, 4, 14), (22, 20, 44), (10, 12, 30), (140, 160, 255), 0.45, 1.70),
)


def lighting_at(progress: float) -> dict:
    """Interpolated lighting for video progress in [0, 1]."""
    p = min(max(progress, 0.0), 1.0)
    for (p0, *a), (p1, *b) in zip(_ARC, _ARC[1:]):
        if p0 <= p <= p1:
            f = 0.0 if p1 == p0 else (p - p0) / (p1 - p0)
            mix = lambda x, y: tuple(
                int(x[i] + (y[i] - x[i]) * f) for i in range(3))
            return {"sky_top": mix(a[0], b[0]), "horizon": mix(a[1], b[1]),
                    "fog": mix(a[2], b[2]), "sun": mix(a[3], b[3]),
                    "intensity": a[4] + (b[4] - a[4]) * f,
                    "emissive": a[5] + (b[5] - a[5]) * f}
    last = _ARC[-1]
    return {"sky_top": last[1], "horizon": last[2], "fog": last[3],
            "sun": last[4], "intensity": last[5], "emissive": last[6]}


def _rng(seed: str) -> np.random.Generator:
    digest = hashlib.sha256(seed.encode()).digest()
    return np.random.default_rng(int.from_bytes(digest[:8], "little"))


# ---------------------------------------------------------------------------
# Geometry: faces are (verts (n,3) float, colour, emissive 0..1, double)

def _box(cx, cy, cz, sx, sy, sz, color, emissive=0.0, rot_y=0.0):
    x, y, z = sx / 2, sy / 2, sz / 2
    corners = np.array([[-x, -y, -z], [x, -y, -z], [x, y, -z], [-x, y, -z],
                        [-x, -y, z], [x, -y, z], [x, y, z], [-x, y, z]],
                       dtype=float)
    if rot_y:
        c, s = math.cos(rot_y), math.sin(rot_y)
        corners = corners @ np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    corners += (cx, cy, cz)
    quads = [(0, 1, 2, 3), (5, 4, 7, 6), (4, 0, 3, 7),
             (1, 5, 6, 2), (3, 2, 6, 7), (4, 5, 1, 0)]
    return [(corners[list(q)], color, emissive, False) for q in quads]


def _cylinder(cx, cy, cz, r, h, color, emissive=0.0, seg=14):
    faces = []
    top, bot = cy + h / 2, cy - h / 2
    for i in range(seg):
        a0, a1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
        p = lambda a, y: (cx + r * math.cos(a), y, cz + r * math.sin(a))
        faces.append((np.array([p(a1, bot), p(a0, bot), p(a0, top),
                                p(a1, top)]), color, emissive, False))
    ring_top = np.array([(cx + r * math.cos(2 * math.pi * i / seg), top,
                          cz + r * math.sin(2 * math.pi * i / seg))
                         for i in range(seg)])
    ring_bot = ring_top.copy()
    ring_bot[:, 1] = bot
    faces.append((ring_top, color, emissive, False))
    faces.append((ring_bot[::-1], color, emissive, False))
    return faces


def _sphere(cx, cy, cz, r, color, emissive=0.0, seg=10, rings=6,
            squash=1.0):
    faces = []
    pts = []
    for j in range(rings + 1):
        phi = math.pi * j / rings
        row = []
        for i in range(seg):
            th = 2 * math.pi * i / seg
            row.append((cx + r * math.sin(phi) * math.cos(th),
                        cy + r * squash * math.cos(phi),
                        cz + r * math.sin(phi) * math.sin(th)))
        pts.append(row)
    for j in range(rings):
        for i in range(seg):
            quad = [pts[j][i], pts[j][(i + 1) % seg],
                    pts[j + 1][(i + 1) % seg], pts[j + 1][i]]
            faces.append((np.array(quad, dtype=float), color, emissive,
                          False))
    return faces


def _cone(cx, cy, cz, r, h, color, emissive=0.0, seg=10):
    faces = []
    apex = (cx, cy + h / 2, cz)
    for i in range(seg):
        a0, a1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
        faces.append((np.array([
            (cx + r * math.cos(a0), cy - h / 2, cz + r * math.sin(a0)),
            (cx + r * math.cos(a1), cy - h / 2, cz + r * math.sin(a1)),
            apex]), color, emissive, False))
    return faces


def _triangulate(faces):
    """Fan-triangulate faces into flat arrays for vectorised shading.

    Returns (verts (n,3,3), colours (n,3), emissive (n,), double (n,)).
    Per-face Python/numpy calls measured ~35 ms/frame; the vectorised
    path is ~10x cheaper, which is what makes 1440p-class viable."""
    tris, colors, emissive, double = [], [], [], []
    for verts, color, emis, dbl in faces:
        for i in range(1, len(verts) - 1):
            tris.append((verts[0], verts[i], verts[i + 1]))
            colors.append(color)
            emissive.append(emis)
            double.append(dbl)
    if not tris:
        return (np.zeros((0, 3, 3)), np.zeros((0, 3)),
                np.zeros(0), np.zeros(0, dtype=bool))
    return (np.array(tris, dtype=float), np.array(colors, dtype=float),
            np.array(emissive, dtype=float), np.array(double, dtype=bool))


# Material palette: dark slate heroes so the yellow accent + emissive
# flow read as neon; syntax colours echo the glass code cards.
SLATE = (74, 90, 114)
SLATE_DARK = (46, 58, 78)
SLATE_LIGHT = (102, 122, 150)
TEAL = (38, 150, 158)
CYAN = (86, 200, 255)
VIOLET = (150, 110, 240)
GREEN = (74, 222, 160)
PINK = (255, 110, 170)


class World3D:
    """One seeded procedural 3D world, rendered as a function of t."""

    def __init__(self, kind: str, seed: str, variant: Variant):
        self.kind = kind
        self.seed = seed
        self.variant = variant
        self.accent = variant.palette.accent
        self.accent2 = variant.palette.accent2
        rng = _rng(seed + "|" + kind)
        self._rng = rng
        self.cam_dir = 1.0 if rng.random() < 0.5 else -1.0
        self.cam_a0 = float(rng.uniform(-0.34, 0.34))
        self.static_faces: list = []
        self.static_lines: list = []   # (points (n,3), colour, width, alpha)
        self._build_city(rng)
        builder = getattr(self, f"_build_{kind}", self._build_tower)
        builder(rng)
        # Floating glass code panels around the hero (seeded phase).
        self._panels = [
            (-4.3, 3.5, -1.6, 2.0, 1.15, 0.5),
            (4.4, 2.7, -1.1, 1.8, 1.05, -0.45),
            (-3.7, 1.25, 2.0, 1.6, 0.95, 0.85),
            (3.9, 4.5, 1.3, 1.7, 1.0, -0.8),
            (0.4, 5.6, -3.4, 2.3, 1.25, 0.12),
        ]
        self._panel_phase = rng.uniform(0, 6.28, size=len(self._panels))
        self._stars = rng.uniform(-14, 14, size=(90, 3))
        self._stars[:, 1] = rng.uniform(4.5, 11.0, size=90)
        self._stars[:, 2] = rng.uniform(-13, -6, size=90)
        self._star_phase = rng.uniform(0, 6.28, size=90)
        self._particles = rng.uniform(-9, 9, size=(70, 3))
        self._particles[:, 1] = rng.uniform(0.2, 7.5, size=70)
        self._particle_phase = rng.uniform(0, 6.28, size=70)
        self._sky_cache: dict = {}
        self._static_tris = _triangulate(self.static_faces)

    # -- shared set dressing -------------------------------------------------
    def _build_city(self, rng):
        # Ground disc + grid rings (diagram-blueprint feel).
        self.static_faces += _cylinder(0, -0.16, 0, 11.5, 0.32,
                                       (30, 42, 60), seg=28)
        for r in (3.5, 6.0, 8.5, 11.0):
            pts = np.array([(r * math.cos(a), 0.02, r * math.sin(a))
                            for a in np.linspace(0, 2 * math.pi, 49)])
            self.static_lines.append((pts, CYAN, 1, 46))
        for k in range(12):
            a = k * math.pi / 6
            pts = np.array([(1.2 * math.cos(a), 0.02, 1.2 * math.sin(a)),
                            (11.2 * math.cos(a), 0.02, 11.2 * math.sin(a))])
            self.static_lines.append((pts, CYAN, 1, 30))
        # Seeded low-poly city ring with emissive windows.
        self._windows = []
        for i in range(44):
            a = 2 * math.pi * i / 44 + rng.uniform(-0.05, 0.05)
            r = rng.uniform(8.8, 11.0)
            h = rng.uniform(0.5, 2.3) * (1.25 if i % 7 == 0 else 1.0)
            w = rng.uniform(0.55, 1.05)
            x, z = r * math.cos(a), r * math.sin(a)
            tone = SLATE_DARK if i % 3 else SLATE
            self.static_faces += _box(x, h / 2, z, w, h, w, tone,
                                      rot_y=-a)
            for _ in range(int(h * 3)):
                wy = rng.uniform(0.25, h - 0.15)
                off = rng.uniform(-w / 3, w / 3)
                # Window on the centre-facing side of the block.
                wx = x - math.cos(a) * (w / 2 + 0.02) - math.sin(a) * off
                wz = z - math.sin(a) * (w / 2 + 0.02) + math.cos(a) * off
                self._windows.append(
                    (wx, wy, wz, rng.uniform(0, 6.28),
                     self.accent if rng.random() < 0.7 else CYAN))

    # -- hero builders (static faces + animated via _dynamic) ----------------
    def _build_tower(self, rng):
        # Tapered spire, Burj-like silhouette, glowing tip.
        y = 0.0
        for i, (w, h) in enumerate(((2.6, 1.6), (2.0, 1.6), (1.5, 1.5),
                                    (1.05, 1.4), (0.65, 1.3))):
            self.static_faces += _box(0, y + h / 2, 0, w, h, w,
                                      SLATE if i % 2 else SLATE_LIGHT,
                                      rot_y=i * 0.22)
            y += h
        self.static_faces += _cone(0, y + 0.85, 0, 0.34, 1.7,
                                   self.accent, emissive=0.85)
        self._hero_top = y + 1.7

    def _build_code_city(self, rng):
        self._build_tower(rng)
        for i, (x, z, h) in enumerate(((-2.9, -1.2, 3.2), (2.9, -0.8, 2.6),
                                       (-2.4, 1.9, 2.1), (2.5, 2.0, 3.7))):
            self.static_faces += _box(x, h / 2, z, 1.15, h, 1.15,
                                      SLATE if i % 2 else SLATE_DARK,
                                      rot_y=rng.uniform(-0.4, 0.4))
            for row in range(int(h * 2.2)):
                self._windows.append(
                    (x + rng.uniform(-0.35, 0.35), 0.4 + row * 0.42,
                     z + 0.59, rng.uniform(0, 6.28),
                     (CYAN, VIOLET, GREEN, self.accent)[row % 4]))

    def _build_server(self, rng):
        self._racks = []
        for i, (x, h) in enumerate(((-2.7, 3.6), (0, 4.8), (2.7, 3.6))):
            self.static_faces += _box(x, h / 2, 0, 1.7, h, 1.1, SLATE_DARK)
            self.static_faces += _box(x, h + 0.14, 0, 1.85, 0.28, 1.25,
                                      SLATE_LIGHT)
            slots = []
            for row in range(int(h / 0.52)):
                sy = 0.45 + row * 0.52
                self.static_faces += _box(x, sy, 0.58, 1.35, 0.30, 0.06,
                                          SLATE, emissive=0.08)
                slots.append((x - 0.45, sy, 0.63, rng.uniform(0, 6.28)))
                slots.append((x + 0.1, sy, 0.63, rng.uniform(0, 6.28)))
            self._racks.append(slots)
        # Gateway arch over the centre rack.
        self.static_faces += _box(0, 5.45, 0, 3.2, 0.34, 0.5,
                                  self.accent, emissive=0.55)
        self._hero_top = 6.0

    def _build_database(self, rng):
        y = 0.0
        for i in range(5):
            self.static_faces += _cylinder(
                0, y + 0.42, 0, 1.85 - i * 0.07, 0.82,
                (34, 62, 86) if i % 2 else (46, 82, 108), seg=20)
            ring = np.array([((1.9 - i * 0.07) * math.cos(a), y + 0.86,
                              (1.9 - i * 0.07) * math.sin(a))
                             for a in np.linspace(0, 2 * math.pi, 41)])
            self.static_lines.append((ring, self.accent, 2, 150))
            y += 0.92
        for x, z, h in ((-3.2, -1.4, 2.2), (3.2, -1.0, 2.8)):
            self.static_faces += _cylinder(x, h / 2, z, 0.95, h,
                                           SLATE_DARK, seg=16)
        self._hero_top = y + 0.6

    def _build_network(self, rng):
        layers = [(-3.4, 3), (-1.15, 4), (1.15, 4), (3.4, 2)]
        self._nodes = []
        for li, (x, count) in enumerate(layers):
            layer = []
            for j in range(count):
                y = 1.1 + j * (3.4 / max(count - 1, 1)) \
                    + rng.uniform(-0.15, 0.15)
                z = rng.uniform(-0.9, 0.9)
                layer.append((x, y, z))
                color = (CYAN, VIOLET, self.accent, GREEN)[li]
                self.static_faces += _sphere(x, y, z, 0.34, color,
                                             emissive=0.5, seg=10, rings=6)
            self._nodes.append(layer)
        self._edges = []
        for a, b in zip(self._nodes, self._nodes[1:]):
            for p in a:
                for q in b:
                    if rng.random() < 0.62:
                        self._edges.append((np.array(p), np.array(q)))
                        self.static_lines.append(
                            (np.array([p, q]), CYAN, 1, 74))
        self._hero_top = 5.2

    def _build_cache(self, rng):
        self._layers = []
        for i in range(4):
            y = 0.55 + i * 1.05
            w = 4.6 - i * 0.55
            color = (SLATE_DARK, SLATE, TEAL, self.accent)[i]
            self.static_faces += _box(0, y, 0, w, 0.62, w * 0.72, color,
                                      emissive=0.65 if i == 3 else 0.06,
                                      rot_y=(i - 1.5) * 0.09)
            self._layers.append((y + 0.31, w))
        self._hero_top = 4.6

    def _build_queue(self, rng):
        # Conveyor belt + end worker towers; packages move in _dynamic.
        self.static_faces += _box(0, 0.85, 0, 8.6, 0.35, 1.5, SLATE_LIGHT)
        for x in (-3.6, -1.2, 1.2, 3.6):
            self.static_faces += _box(x, 0.34, 0, 0.32, 0.68, 1.3, SLATE)
        for x in (-4.9, 4.9):
            self.static_faces += _cylinder(x, 1.5, 0, 0.85, 3.0,
                                           SLATE, seg=14)
            self.static_faces += _sphere(x, 3.35, 0, 0.5,
                                         self.accent, emissive=0.6)
        arch = np.array([(-4.9 + 9.8 * f, 3.9 + math.sin(f * math.pi) * 1.1,
                          0) for f in np.linspace(0, 1, 25)])
        self.static_lines.append((arch, self.accent, 2, 130))
        self._hero_top = 5.0

    def _build_browser(self, rng):
        # Tilted browser slab with UI bars + phone slab beside it.
        tilt = -0.16
        self.static_faces += _box(-0.7, 2.9, 0, 4.7, 3.3, 0.22,
                                  SLATE_DARK, rot_y=tilt)
        self.static_faces += _box(-0.7, 4.28, 0.14, 4.7, 0.5, 0.1,
                                  SLATE_LIGHT, rot_y=tilt)
        for i, (dy, w, color) in enumerate(
                ((0.75, 3.4, self.accent), (0.05, 2.6, CYAN),
                 (-0.6, 3.0, VIOLET), (-1.2, 1.9, GREEN))):
            self.static_faces += _box(-0.7 - (3.6 - w) / 2 + 0.1,
                                      2.9 + dy, 0.16, w, 0.34, 0.08,
                                      color, emissive=0.45, rot_y=tilt)
        for dx, color in ((-2.55, PINK), (-2.05, self.accent),
                          (-1.55, GREEN)):
            self.static_faces += _sphere(-0.7 + dx, 4.28, 0.24, 0.13,
                                         color, emissive=0.7, seg=8,
                                         rings=5)
        self.static_faces += _box(2.9, 1.75, 0.7, 1.25, 2.7, 0.18,
                                  SLATE, rot_y=0.38)
        self.static_faces += _box(2.9, 2.15, 0.82, 0.95, 1.5, 0.06,
                                  CYAN, emissive=0.4, rot_y=0.38)
        self._hero_top = 4.8

    def _build_security(self, rng):
        # Shield: stacked tapered slabs + vault ring + lock core.
        for i, (w, y) in enumerate(((3.1, 3.9), (3.3, 3.0), (2.9, 2.1),
                                    (2.1, 1.25), (1.0, 0.55))):
            self.static_faces += _box(0, y, 0, w, 0.95, 0.55,
                                      SLATE if i % 2 else SLATE_LIGHT)
        ring = np.array([(1.15 * math.cos(a), 2.85 + 1.15 * math.sin(a),
                          0.42) for a in np.linspace(0, 2 * math.pi, 41)])
        self.static_lines.append((ring, self.accent, 3, 190))
        self.static_faces += _sphere(0, 2.85, 0.5, 0.42, self.accent,
                                     emissive=0.8)
        self.static_faces += _box(0, 2.25, 0.5, 0.3, 0.75, 0.2,
                                  self.accent, emissive=0.8)
        for x in (-3.1, 3.1):
            self.static_faces += _cylinder(x, 1.4, -0.6, 0.7, 2.8,
                                           SLATE_DARK, seg=12)
        self._hero_top = 4.7

    def _build_cloud(self, rng):
        self._puffs = []
        for x, y, z, r in ((-1.7, 4.3, 0, 1.25), (0, 4.85, 0.2, 1.6),
                           (1.8, 4.35, -0.2, 1.3), (0.7, 4.1, 0.8, 1.0),
                           (-0.8, 4.05, -0.7, 0.95)):
            self._puffs.append((x, y, z, r, rng.uniform(0, 6.28)))
        for x in (-2.6, 0, 2.6):
            self.static_faces += _box(x, 0.85, 0, 1.5, 1.7, 1.1,
                                      SLATE_DARK)
            self.static_faces += _box(x, 1.25, 0.58, 1.1, 0.24, 0.06,
                                      GREEN, emissive=0.5)
        self._hero_top = 6.4

    # -- animated elements ---------------------------------------------------
    def _dynamic(self, t: float):
        """(faces, lines, glow_points) for time t. Glow points are
        (pos, colour, radius_px_at_half_res, alpha)."""
        faces, lines, glows = [], [], []
        kind = self.kind
        if kind in ("tower", "code_city"):
            # Wind streamlines flowing around the spire (reference beat).
            for k in range(3):
                pts = []
                for f in np.linspace(0, 1, 26):
                    a = t * 0.55 + k * 2.1 + f * 3.6
                    r = 2.5 - f * 1.15
                    pts.append((r * math.cos(a), 0.7 + f * 5.6,
                                r * math.sin(a)))
                lines.append((np.array(pts), CYAN, 2, 110))
            pulse = 0.5 + 0.5 * math.sin(t * 2.6)
            glows.append(((0, self._hero_top + 0.15, 0), self.accent,
                          16 + 8 * pulse, 200))
        elif kind == "server":
            for slots in self._racks:
                for x, y, z, phase in slots:
                    on = math.sin(t * 3.1 + phase) > -0.15
                    glows.append(((x, y, z),
                                  GREEN if phase < 3.14 else self.accent,
                                  5, 215 if on else 46))
            for k in range(6):  # packets arcing rack to rack
                f = (t * 0.32 + k / 6) % 1.0
                x = -2.7 + f * 5.4
                y = 4.4 + math.sin(f * math.pi) * 1.5
                glows.append(((x, y, 0.8), CYAN, 8, 220))
        elif kind == "database":
            for k in range(9):  # query packets spiralling up the stack
                f = (t * 0.24 + k / 9) % 1.0
                a = f * math.pi * 4 + k
                r = 2.35 - f * 0.35
                glows.append(((r * math.cos(a), 0.35 + f * 4.5,
                               r * math.sin(a)),
                              self.accent if k % 3 else CYAN, 8, 225))
        elif kind == "network":
            for i, (p, q) in enumerate(self._edges):
                f = (t * 0.45 + (i * 0.37) % 1.0) % 1.0
                pos = p + (q - p) * f
                glows.append(((float(pos[0]), float(pos[1]),
                               float(pos[2])), self.accent, 6, 215))
            for layer in self._nodes:
                for x, y, z in layer:
                    glows.append(((x, y, z), CYAN,
                                  10 + 4 * math.sin(t * 2.4 + x + y), 90))
        elif kind == "cache":
            for k in range(5):  # fast hits skimming the top layer
                f = (t * 0.85 + k / 5) % 1.0
                glows.append(((-2.1 + f * 4.2, self._layers[3][0] + 0.35,
                               math.sin(f * 9 + k) * 0.7),
                              self.accent, 9, 235))
            f = (t * 0.16) % 1.0  # slow miss sinking to the deep layer
            glows.append(((1.6, 4.3 - f * 3.6, 0.9), PINK, 8, 210))
        elif kind == "queue":
            for k in range(7):  # packages riding the conveyor
                f = (t * 0.14 + k / 7) % 1.0
                x = -4.2 + f * 8.4
                bob = abs(math.sin(t * 5 + k * 1.7)) * 0.07
                faces += _box(x, 1.32 + bob, 0, 0.62, 0.58, 0.62,
                              (self.accent, CYAN, VIOLET, GREEN)[k % 4],
                              emissive=0.35, rot_y=t * 0.4 + k)
            for x in (-4.9, 4.9):
                glows.append(((x, 3.35, 0), self.accent,
                              13 + 5 * math.sin(t * 3 + x), 170))
        elif kind == "browser":
            f = (t * 0.22) % 1.0  # cursor sweeping the UI bars
            cx = -2.6 + f * 3.9
            cy = 3.65 - (int(f * 4) % 4) * 0.68
            faces += _cone(cx, cy, 0.55, 0.17, 0.5, (255, 255, 255),
                           emissive=0.9, seg=8)
            glows.append(((cx, cy, 0.6), self.accent, 11, 150))
        elif kind == "security":
            for k in range(3):  # orbit ring of trust around the shield
                pts = []
                for f in np.linspace(0, 1, 33):
                    a = f * 2 * math.pi + t * (0.5 + k * 0.16)
                    pts.append((2.5 * math.cos(a),
                                2.7 + 0.55 * math.sin(a + k * 2.1),
                                2.5 * math.sin(a)))
                lines.append((np.array(pts),
                              self.accent if k == 0 else CYAN, 2, 120))
            glows.append(((0, 2.85, 0.75), self.accent,
                          17 + 6 * math.sin(t * 2.8), 190))
        elif kind == "cloud":
            for x, y, z, r, phase in self._puffs:
                bob = math.sin(t * 0.7 + phase) * 0.14
                faces += _sphere(x, y + bob, z, r, (148, 168, 194),
                                 emissive=0.12, seg=12, rings=7,
                                 squash=0.62)
            for k in range(14):  # data rain onto the servers
                f = (t * 0.55 + (k * 0.618) % 1.0) % 1.0
                x = -2.6 + (k % 3) * 2.6 + math.sin(k * 7.3) * 0.4
                glows.append(((x, 3.7 - f * 1.9, 0.3), CYAN, 6, 205))
        # Floating glass code panels (all worlds): dark slab, accent
        # rim, syntax bars; bob + slow yaw so they parallax against
        # the hero as the camera orbits.
        bar_colors = (self.accent, CYAN, VIOLET, GREEN, (240, 240, 235))
        for pi, (px, py, pz, pw, ph, yaw0) in enumerate(self._panels):
            phase = float(self._panel_phase[pi])
            bob = math.sin(t * 0.55 + phase) * 0.16
            yaw = yaw0 + math.sin(t * 0.30 + phase) * 0.16
            cy = py + bob
            faces += _box(px, cy, pz, pw, ph, 0.07, (22, 24, 32),
                          emissive=0.10, rot_y=yaw)
            cos_y, sin_y = math.cos(yaw), math.sin(yaw)

            def _local(lx, ly, lz=0.06, _px=px, _cy=cy, _pz=pz,
                       _c=cos_y, _s=sin_y):
                return (_px + lx * _c + lz * _s, _cy + ly,
                        _pz - lx * _s + lz * _c)

            # Rim light top edge.
            lines.append((np.array([_local(-pw / 2, ph / 2),
                                    _local(pw / 2, ph / 2)]),
                          self.accent, 2, 190))
            for row in range(3):
                ly = ph * (0.26 - row * 0.26)
                x = -pw * 0.38 + (pw * 0.10 if row % 2 else 0.0)
                for seg in range(3):
                    bw = pw * (0.13 + 0.07 * ((pi + row + seg) % 3))
                    if x + bw > pw * 0.42:
                        break
                    lines.append((np.array([_local(x, ly),
                                            _local(x + bw, ly)]),
                                  bar_colors[(pi + row + seg) % 5],
                                  3, 175))
                    x += bw + pw * 0.07
            glows.append(((px, cy, pz + 0.3), self.accent, 9, 52))
        return faces, lines, glows

    def beat_ring(self, t: float, is_short: bool):
        """Expanding ground ring on the cinematic beat (sync with
        visuals.BEAT_INTERVAL / BEAT_OFFSET). Returns a line spec."""
        interval = 2.8 if is_short else 3.6
        if t < 0.15:
            return None
        since = (t - 0.15) % interval
        if since > 0.9:
            return None
        p = since / 0.9
        r = 1.2 + 8.6 * (1 - (1 - p) ** 3)
        pts = np.array([(r * math.cos(a), 0.05, r * math.sin(a))
                        for a in np.linspace(0, 2 * math.pi, 57)])
        return pts, self.accent, 2, int(150 * (1 - p) ** 1.4)

    # -- camera ---------------------------------------------------------------
    def camera(self, t: float, duration: float, aspect: float = 1.0):
        """(eye, look) — orbiting push-in, seeded direction/phase.

        Angle sweeps ~0.62 rad across the scene plus a slow continuous
        drift on global t, radius eases in, height settles: the
        camera never stops moving (freeze QA + reference feel)."""
        p = min(max(t / max(duration, 0.5), 0.0), 1.0)
        ease = 1 - (1 - p) ** 2
        angle = (self.cam_a0 + self.cam_dir * (0.52 * ease + t * 0.024))
        # Dolly breathing on top of the push-in: radius pulses gently
        # so even a settled scene keeps a moving camera.
        radius = (10.6 - 2.3 * ease + math.sin(t * 0.38) * 0.28) \
            * (1.22 if aspect < 1 else 0.94)
        height = 4.0 - 0.9 * ease + math.sin(t * 0.45) * 0.22
        eye = np.array([radius * math.sin(angle), height,
                        radius * math.cos(angle)])
        look = np.array([math.sin(t * 0.21) * 0.35,
                         min(self._hero_top * 0.40, 2.4)
                         + math.cos(t * 0.17) * 0.18, 0.0])
        return eye, look

    def roll_at(self, t: float) -> float:
        """Gentle camera roll (radians), handheld-cinematic."""
        return math.sin(t * 0.26 + self.cam_a0) * 0.022

    def focal_scale_at(self, t: float, duration: float) -> float:
        """Focal punch: lens lengthens ~9% across the scene."""
        p = min(max(t / max(duration, 0.5), 0.0), 1.0)
        return 1.0 + 0.09 * (1 - (1 - p) ** 2)

    # -- render ---------------------------------------------------------------
    def _sky(self, w: int, h: int, light: dict) -> Image.Image:
        key = (w, h, light["sky_top"], light["horizon"])
        cached = self._sky_cache.get(key)
        if cached is not None:
            return cached.copy()
        top = np.array(light["sky_top"], dtype=float)
        hor = np.array(light["horizon"], dtype=float)
        f = np.linspace(0, 1, h)[:, None]
        # Horizon glow concentrated in the lower third. Build a 1px
        # column and stretch horizontally (cheap, cached per lighting).
        grad = top[None, :] * (1 - f ** 1.7) + hor[None, :] * f ** 1.7
        img = Image.fromarray(
            grad[:, None, :].astype(np.uint8), "RGB").resize(
                (w, h), Image.NEAREST)
        if len(self._sky_cache) > 24:
            self._sky_cache.clear()
        self._sky_cache[key] = img
        return img.copy()

    def render(self, width: int, height: int, t: float,
               duration: float, progress: float) -> Image.Image:
        """Full-size RGB frame. 3D rasterised at half resolution."""
        hw, hh = max(width // 2, 2), max(height // 2, 2)
        light = lighting_at(progress)
        img = self._sky(hw, hh, light)
        eye, look = self.camera(t, duration, width / height)
        forward = look - eye
        forward /= np.linalg.norm(forward)
        right = np.cross(forward, (0, 1, 0))
        right /= np.linalg.norm(right)
        up = np.cross(right, forward)
        roll = self.roll_at(t)
        if roll:
            cos_r, sin_r = math.cos(roll), math.sin(roll)
            right, up = (right * cos_r + up * sin_r,
                         up * cos_r - right * sin_r)
        fov = 0.86 if height > width else 0.74  # vertical, radians
        focal = hh / (2 * math.tan(fov / 2)) \
            * self.focal_scale_at(t, duration)
        sun_dir = np.array([-0.55, 0.85, 0.45])
        sun_dir /= np.linalg.norm(sun_dir)

        def project(pts: np.ndarray):
            rel = pts - eye
            cam = np.stack([rel @ right, rel @ up, rel @ forward], axis=1)
            depth = np.maximum(cam[:, 2], 0.35)
            sx = hw / 2 + focal * cam[:, 0] / depth
            sy = hh / 2 - focal * cam[:, 1] / depth
            return np.stack([sx, sy], axis=1), cam[:, 2]

        dyn_faces, dyn_lines, glows = self._dynamic(t)
        ring = self.beat_ring(t, height > width)
        if ring is not None:
            dyn_lines = dyn_lines + [ring]
        s_verts, s_colors, s_emis, s_double = self._static_tris
        if dyn_faces:
            d_verts, d_colors, d_emis, d_double = _triangulate(dyn_faces)
            verts = np.concatenate([s_verts, d_verts])
            colors = np.concatenate([s_colors, d_colors])
            emis = np.concatenate([s_emis, d_emis])
            double = np.concatenate([s_double, d_double])
        else:
            verts, colors, emis, double = s_verts, s_colors, s_emis, s_double
        # Vectorised transform/shade; painter's algorithm far-first.
        rel = verts - eye
        cam_x = rel @ right
        cam_y = rel @ up
        cam_z = rel @ forward
        depth = cam_z.mean(axis=1)
        normals = np.cross(verts[:, 1] - verts[:, 0],
                           verts[:, 2] - verts[:, 0])
        norms = np.linalg.norm(normals, axis=1)
        ok = norms > 1e-9
        normals[ok] /= norms[ok, None]
        facing = np.einsum("ij,ij->i", normals, eye - verts[:, 0])
        visible = ok & (depth > 0.4) & ((facing > 0) | double)
        diffuse = np.maximum(normals @ sun_dir, 0.0)
        shade = 0.58 + 0.72 * diffuse * light["intensity"]
        fog = np.array(light["fog"], dtype=float)
        sun = np.array(light["sun"], dtype=float) / 255.0
        lit = colors * shade[:, None] * (0.82 + 0.35 * sun)[None, :]
        lit += colors * (emis * 0.85 * light["emissive"])[:, None]
        fog_f = np.clip((depth - 9.0) / 16.0, 0.0, 0.72)[:, None]
        lit = np.clip(lit * (1 - fog_f) + fog[None, :] * fog_f,
                      0, 255).astype(np.uint8)
        safe_z = np.maximum(cam_z, 0.35)
        screen = np.stack([hw / 2 + focal * cam_x / safe_z,
                           hh / 2 - focal * cam_y / safe_z], axis=2)
        draw = ImageDraw.Draw(img, "RGBA")
        for i in np.argsort(-depth):
            if not visible[i]:
                continue
            pts = screen[i]
            draw.polygon([(float(pts[0, 0]), float(pts[0, 1])),
                          (float(pts[1, 0]), float(pts[1, 1])),
                          (float(pts[2, 0]), float(pts[2, 1]))],
                         fill=(int(lit[i, 0]), int(lit[i, 1]),
                               int(lit[i, 2])))
        # Lines (grid, edges, streamlines) with a soft under-glow pass.
        for pts3, color, width_px, alpha in self.static_lines + dyn_lines:
            pts, depth = project(np.asarray(pts3, dtype=float))
            if depth.max() < 0.4:
                continue
            xy = [tuple(p) for p in pts]
            draw.line(xy, fill=color + (alpha // 3,),
                      width=width_px + 2, joint="curve")
            draw.line(xy, fill=color + (alpha,), width=width_px,
                      joint="curve")
        # Emissive windows (twinkle; brighter as night falls).
        win_pts = np.array([(x, y, z) for x, y, z, _, _ in self._windows])
        if len(win_pts):
            pts, depth = project(win_pts)
            for (x, y), d, (_, _, _, phase, color) in zip(
                    pts, depth, self._windows):
                if d < 0.4 or not (0 <= x < hw and 0 <= y < hh):
                    continue
                tw = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(t * 1.9 + phase))
                a = int(190 * tw * min(light["emissive"], 1.4) / 1.4)
                r = max(1.6, 26.0 / d)
                draw.ellipse([x - r, y - r, x + r, y + r],
                             fill=color + (a,))
        # Ambient particles drifting upward.
        drift = (self._particles[:, 1] + t * 0.14) % 7.6
        ppts = self._particles.copy()
        ppts[:, 1] = drift
        ppts[:, 0] += np.sin(t * 0.5 + self._particle_phase) * 0.3
        pts, depth = project(ppts)
        for (x, y), d, phase in zip(pts, depth, self._particle_phase):
            if d < 0.4 or not (0 <= x < hw and 0 <= y < hh):
                continue
            tw = 0.4 + 0.6 * (0.5 + 0.5 * math.sin(t * 2.2 + phase * 3))
            r = max(1.0, 15.0 / d)
            draw.ellipse([x - r, y - r, x + r, y + r],
                         fill=(255, 240, 200, int(120 * tw)))
        # Stars fade in as the lighting arc reaches night.
        if progress > 0.55:
            pts, depth = project(self._stars)
            star_a = min((progress - 0.55) / 0.3, 1.0)
            for (x, y), d, phase in zip(pts, depth, self._star_phase):
                if d < 0.4 or not (0 <= x < hw and 0 <= y < hh):
                    continue
                tw = 0.4 + 0.6 * (0.5 + 0.5 * math.sin(t * 1.6 + phase * 2))
                r = 1.1 + 0.7 * tw
                draw.ellipse([x - r, y - r, x + r, y + r],
                             fill=(235, 240, 255,
                                  int(150 * star_a * tw)))
        # Night finale fireworks (progress > 0.82, reference ending).
        if progress > 0.82:
            for burst in range(3):
                bt = (t * 0.4 + burst / 3) % 1.0
                cx = -5.5 + burst * 5.5
                cy = 7.6 + (burst % 2) * 1.1
                color = (self.accent, CYAN, PINK)[burst]
                for k in range(14):
                    a = k * 2 * math.pi / 14 + burst
                    r = bt * 1.9
                    pos = np.array([[cx + r * math.cos(a),
                                     cy + r * math.sin(a) - bt * bt * 0.8,
                                     -4.5]])
                    pts, d = project(pos)
                    x, y = pts[0]
                    if d[0] > 0.4:
                        draw.ellipse([x - 2, y - 2, x + 2, y + 2],
                                     fill=color + (int(220 * (1 - bt)),))
        # Glow points: concentric alpha ellipses (a full-frame
        # Gaussian blur measured ~41 ms/frame — never again).
        if glows:
            gpts = np.array([g[0] for g in glows], dtype=float)
            pts, depth = project(gpts)
            for (x, y), d, (_, color, radius, alpha) in zip(pts, depth, glows):
                if d < 0.4:
                    continue
                r = radius * 11.0 / max(d, 4.0)
                for scale, a_scale in ((1.0, 0.16), (0.62, 0.34),
                                       (0.34, 0.85)):
                    rr = r * scale
                    draw.ellipse([x - rr, y - rr, x + rr, y + rr],
                                 fill=color + (int(alpha * a_scale),))
        if (hw, hh) != (width, height):
            img = img.resize((width, height), Image.BILINEAR)
        return img


def make_world(topic: Topic, scene: Scene, index: int,
               variant: Variant) -> World3D | None:
    """Seeded world for a scene, or None (2D fallback). Never raises
    for content reasons; caller still guards render failures."""
    kind = world_kind_for(topic, scene)
    if kind is None:
        return None
    seed = f"{variant.seed}|3d|{index}|{scene.kind}"
    return World3D(kind, seed, variant)


__all__ = ["World3D", "make_world", "world_kind_for", "lighting_at",
           "ELIGIBLE_KINDS", "DIM_BY_KIND"]
