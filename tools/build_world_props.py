#!/usr/bin/env python3
"""
Starfire World Props & Foliage Atlas Builder (Wave 1B-2)

Generates 46 high-craft Age of Empires II: Definitive Edition sunlit 2.5D isometric
fine-pixel modular props for Starfire's 4-Layer PixiJS World Architecture:
  - 12 Land Wilderness Trees, Stumps, Bushes & Boulders
  -  8 Ocean Wilderness Kelp, Corals & Basalt (100% aquatic, zero dry-land leakage)
  - 12 AoE2 City Curtain Walls, Bastion Towers, Gatehouses & Aqueducts (Land + Ocean)
  - 14 Layer 1 Continent Mini-Cities, Ports, Heraldic Banners & Day-1 Hearths

Outputs:
  - assets/atlases/world_props.webp   (lossless exact=True WebP, <=1024x1024, 2px gutter, zeroed transparent RGB)
  - assets/atlases/world_props.json   ({ sheet, width, height, frames: { key: { x, y, w, h, anchorX, anchorY } } })
  - Optional labeled 3x visual inspection showcase PNG
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
ATLAS_DIR = ROOT / "assets" / "atlases"
OUT_WEBP = ATLAS_DIR / "world_props.webp"
OUT_JSON = ATLAS_DIR / "world_props.json"
DEFAULT_SHOWCASE = Path(
    "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/"
    "953f7772-6f96-4acf-81b6-9ac082d401ec/scratch/v7_wave1/world_props_sheet.png"
)

PADDING = 2
MAX_ATLAS_SIZE = 1024
CANDIDATE_DIMS: List[Tuple[int, int]] = [
    (256, 256),
    (512, 256),
    (256, 512),
    (512, 512),
    (1024, 512),
    (512, 1024),
    (1024, 1024),
]

RGB = Tuple[int, int, int]
RGBA = Tuple[int, int, int, int]


# ============================================================================
# Curated AoE2 Sunlit Land & Deep-Sea Ocean Color Palettes (Hue-Shifted Ramps)
# ============================================================================

def hx(code: str) -> RGB:
    code = code.lstrip("#")
    return (int(code[0:2], 16), int(code[2:4], 16), int(code[4:6], 16))


def lerp_rgb(a: RGB, b: RGB, t: float) -> RGB:
    t = max(0.0, min(1.0, t))
    return (
        int(round(a[0] + (b[0] - a[0]) * t)),
        int(round(a[1] + (b[1] - a[1]) * t)),
        int(round(a[2] + (b[2] - a[2]) * t)),
    )


def sample_ramp(ramp: Sequence[RGB], t: float) -> RGB:
    """Discrete stepped palette ramp sampling (high t = highlight, low t = shadow)."""
    t = max(0.0, min(1.0, t))
    idx = int(round(t * (len(ramp) - 1)))
    return ramp[idx]


# --- Foliage Ramps (ordered dark -> bright) ---
RAMP_OAK_OLIVE = [
    hx("#21381c"),  # 0 deep crevice
    hx("#315126"),  # 1 deep shade
    hx("#4b6f2e"),  # 2 mid shade
    hx("#6b8f36"),  # 3 mid sunlit
    hx("#91b244"),  # 4 bright leaf
    hx("#b9cc59"),  # 5 warm sunlit crown tip
]

RAMP_OAK_EMERALD = [
    hx("#1d361d"),
    hx("#2c5128"),
    hx("#437331"),
    hx("#62963b"),
    hx("#89ba4a"),
    hx("#b1d460"),
]

RAMP_OAK_MEADOW = [
    hx("#223a1b"),
    hx("#355926"),
    hx("#517c2f"),
    hx("#75a13b"),
    hx("#9dc24d"),
    hx("#c4db66"),
]

RAMP_PINE = [
    hx("#193022"),
    hx("#26462e"),
    hx("#385f36"),
    hx("#507b3d"),
    hx("#719b49"),
    hx("#97ba5c"),
]

RAMP_CYPRESS = [
    hx("#1e331a"),
    hx("#2d4a23"),
    hx("#41632c"),
    hx("#5b7e37"),
    hx("#7b9c46"),
]

RAMP_AUTUMN = [
    hx("#5c2616"),
    hx("#8a3e1d"),
    hx("#ba6224"),
    hx("#db8e2e"),
    hx("#f0ba48"),
    hx("#fae078"),
]

RAMP_BARK = [
    hx("#3a2719"),
    hx("#573d28"),
    hx("#78573b"),
    hx("#9b7653"),
    hx("#ba9670"),
]

RAMP_HEARTWOOD = [
    hx("#9e784c"),
    hx("#c29b68"),
    hx("#dfc08e"),
    hx("#f4e2bc"),
]

RAMP_ROCK_LAND = [
    hx("#3e3c36"),
    hx("#58554c"),
    hx("#787467"),
    hx("#989384"),
    hx("#b8b3a2"),
    hx("#d4cfc0"),
]

RAMP_MOSS = [
    hx("#4e6620"),
    hx("#76912d"),
    hx("#a2b840"),
]

# --- Limestone & Terracotta (AoE2 Architecture) ---
RAMP_STONE = [
    hx("#4a3c2b"),  # 0 arch/deep crevice
    hx("#6d5b41"),  # 1 mortar / deep shade
    hx("#917c5a"),  # 2 shaded SE face
    hx("#b49e76"),  # 3 mid face
    hx("#d2be96"),  # 4 sunlit cream face
    hx("#e8d9b7"),  # 5 sunlit top stone
    hx("#f6ecd4"),  # 6 crisp NW bevel highlight
]

RAMP_TERRACOTTA = [
    hx("#572213"),
    hx("#7f351d"),
    hx("#a84c29"),
    hx("#cb673c"),
    hx("#e38858"),
]

RAMP_THATCH = [
    hx("#6b4c24"),
    hx("#916b34"),
    hx("#b88e46"),
    hx("#dab35e"),
    hx("#f0d07e"),
]

RAMP_IRON = [
    hx("#22262e"),
    hx("#3b414d"),
    hx("#5a6373"),
    hx("#8490a3"),
]

RAMP_WATER = [
    hx("#267a8f"),
    hx("#3fa3b5"),
    hx("#68ccd6"),
    hx("#a4ebf0"),
    hx("#e8fcff"),
]

# --- Ocean Palettes (100% Aquatic, Zero Dry-Land Grass / Wood Brown) ---
RAMP_KELP = [
    hx("#0f3d44"),  # 0 holdfast deep abyssal teal
    hx("#16595b"),  # 1 deep stalk shade
    hx("#217e73"),  # 2 mid deep teal-emerald
    hx("#37aa8b"),  # 3 vibrant emerald-teal frond
    hx("#62d2a7"),  # 4 bright jade-seafoam
    hx("#9cf0c9"),  # 5 sunlit aqua tip / bladder
]

RAMP_CORAL_PINK = [
    hx("#5e1c32"),
    hx("#942f48"),
    hx("#cc5368"),
    hx("#ee8490"),
    hx("#ffb8be"),
]

RAMP_CORAL_VIOLET = [
    hx("#371b5c"),
    hx("#592f8a"),
    hx("#844db8"),
    hx("#b378e0"),
    hx("#dbb2ff"),
]

RAMP_CORAL_AMBER = [
    hx("#7a3726"),
    hx("#b35a36"),
    hx("#de894b"),
    hx("#f5b970"),
    hx("#ffe0a8"),
]

RAMP_SEAFOAM = [
    hx("#16636e"),
    hx("#26989e"),
    hx("#4fd4c6"),
    hx("#98f5e6"),
]

RAMP_BASALT = [
    hx("#142634"),  # 0 deep abyssal basalt
    hx("#203a4b"),  # 1 shaded face
    hx("#325366"),  # 2 mid basalt
    hx("#497084"),  # 3 sunlit top basalt
    hx("#6992a6"),  # 4 bright specular mineral edge
    hx("#8db5c7"),  # 5 crisp bevel glint
]

RAMP_CYAN_GLOW = [
    hx("#156e87"),
    hx("#24a8c4"),
    hx("#52e2f2"),
    hx("#a8fbff"),
    hx("#e8ffff"),
]

RAMP_SHELL_PEARL = [
    hx("#2b5669"),
    hx("#477f91"),
    hx("#74b0bc"),
    hx("#a9dce0"),
    hx("#d8f6f5"),
]

SHADOW_LAND: RGBA = (22, 34, 14, 96)
SHADOW_OCEAN: RGBA = (6, 22, 32, 108)


# ============================================================================
# Deterministic Fast 2D Hash & Value Noise
# ============================================================================

def hash2i(x: int, y: int, seed: int = 0) -> float:
    """Deterministic float in [0, 1)."""
    n = (x * 374761393 + y * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    n = n ^ (n >> 16)
    return (n & 0xFFFFFF) / float(0x1000000)


def value_noise(x: float, y: float, seed: int = 0) -> float:
    xi = int(math.floor(x))
    yi = int(math.floor(y))
    xf = x - xi
    yf = y - yi
    u = xf * xf * (3.0 - 2.0 * xf)
    v = yf * yf * (3.0 - 2.0 * yf)
    a = hash2i(xi, yi, seed)
    b = hash2i(xi + 1, yi, seed)
    c = hash2i(xi, yi + 1, seed)
    d = hash2i(xi + 1, yi + 1, seed)
    return a * (1 - u) * (1 - v) + b * u * (1 - v) + c * (1 - u) * v + d * u * v


def fbm(x: float, y: float, seed: int = 0, octaves: int = 3) -> float:
    total = 0.0
    amp = 0.5
    freq = 1.0
    norm = 0.0
    for i in range(octaves):
        total += value_noise(x * freq, y * freq, seed + i * 97) * amp
        norm += amp
        amp *= 0.5
        freq *= 2.03
    return total / norm


# ============================================================================
# Layered Pixel Canvas (Strict Hard Opaque Body + Clean Ground Shadow)
# ============================================================================

class PixelCanvas:
    """
    Native-resolution pixel art canvas separating:
      - `body`: strictly opaque (alpha 0 or 255) foreground pixels + selective 1px dark outline
      - `shadow`: clean dark translucent ground-contact shadow composited strictly behind `body`
      - `glow`: optional tiny additive-like bioluminescent halo pixels (still clean colored alpha)
    """

    def __init__(self, w: int, h: int) -> None:
        self.w = w
        self.h = h
        self.body = np.zeros((h, w, 4), dtype=np.uint8)
        self.shadow = np.zeros((h, w, 4), dtype=np.uint8)
        # Optional per-pixel outline tint override (if alpha > 0, overrides auto selective outline)
        self.outline_hint = np.zeros((h, w, 4), dtype=np.uint8)
        # Flag pixels that should NOT receive an exterior outline (e.g. tiny floating sparks/bubbles)
        self.no_outline = np.zeros((h, w), dtype=bool)

    def in_bounds(self, x: int, y: int) -> bool:
        return 0 <= x < self.w and 0 <= y < self.h

    def put(
        self,
        x: int,
        y: int,
        col: RGB,
        outline_col: Optional[RGB] = None,
        skip_outline: bool = False,
    ) -> None:
        ix, iy = int(round(x)), int(round(y))
        if 0 <= ix < self.w and 0 <= iy < self.h:
            self.body[iy, ix] = (col[0], col[1], col[2], 255)
            self.no_outline[iy, ix] = skip_outline
            if outline_col is not None:
                self.outline_hint[iy, ix] = (outline_col[0], outline_col[1], outline_col[2], 255)

    def get_alpha(self, x: int, y: int) -> int:
        if 0 <= x < self.w and 0 <= y < self.h:
            return int(self.body[y, x, 3])
        return 0

    def erase(self, x: int, y: int) -> None:
        if 0 <= x < self.w and 0 <= y < self.h:
            self.body[y, x] = (0, 0, 0, 0)
            self.outline_hint[y, x] = (0, 0, 0, 0)
            self.no_outline[y, x] = False

    def put_shadow(self, x: int, y: int, rgba: RGBA) -> None:
        if 0 <= x < self.w and 0 <= y < self.h:
            cur_a = int(self.shadow[y, x, 3])
            if rgba[3] > cur_a:
                self.shadow[y, x] = rgba

    def shadow_ellipse(self, cx: float, cy: float, rx: float, ry: float, rgba: RGBA) -> None:
        x0 = max(0, int(math.floor(cx - rx - 1)))
        x1 = min(self.w - 1, int(math.ceil(cx + rx + 1)))
        y0 = max(0, int(math.floor(cy - ry - 1)))
        y1 = min(self.h - 1, int(math.ceil(cy + ry + 1)))
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                dx = (x - cx) / max(0.5, rx)
                dy = (y - cy) / max(0.5, ry)
                d2 = dx * dx + dy * dy
                if d2 <= 1.0:
                    # Two-step crisp shadow density (core slightly denser than rim)
                    a = rgba[3] if d2 <= 0.62 else int(rgba[3] * 0.58)
                    self.put_shadow(x, y, (rgba[0], rgba[1], rgba[2], a))

    def line(
        self,
        x0: int,
        y0: int,
        x1: int,
        y1: int,
        col: RGB,
        outline_col: Optional[RGB] = None,
        skip_outline: bool = False,
    ) -> None:
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        x, y = x0, y0
        while True:
            self.put(x, y, col, outline_col=outline_col, skip_outline=skip_outline)
            if x == x1 and y == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x += sx
            if e2 <= dx:
                err += dx
                y += sy

    def fill_rect(
        self,
        x0: int,
        y0: int,
        x1: int,
        y1: int,
        col: RGB,
        outline_col: Optional[RGB] = None,
    ) -> None:
        for y in range(max(0, y0), min(self.h, y1 + 1)):
            for x in range(max(0, x0), min(self.w, x1 + 1)):
                self.put(x, y, col, outline_col=outline_col)

    def fill_ellipse(
        self,
        cx: float,
        cy: float,
        rx: float,
        ry: float,
        col_fn: Callable[[int, int, float, float], Optional[RGB]],
        outline_col: Optional[RGB] = None,
    ) -> None:
        x0 = max(0, int(math.floor(cx - rx - 1)))
        x1 = min(self.w - 1, int(math.ceil(cx + rx + 1)))
        y0 = max(0, int(math.floor(cy - ry - 1)))
        y1 = min(self.h - 1, int(math.ceil(cy + ry + 1)))
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                nx = (x - cx) / max(0.5, rx)
                ny = (y - cy) / max(0.5, ry)
                if nx * nx + ny * ny <= 1.0:
                    c = col_fn(x, y, nx, ny)
                    if c is not None:
                        self.put(x, y, c, outline_col=outline_col)

    def fill_poly(
        self,
        pts: Sequence[Tuple[float, float]],
        col_fn: Callable[[int, int], Optional[RGB]],
        outline_col: Optional[RGB] = None,
    ) -> None:
        if len(pts) < 3:
            return
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        min_x = max(0, int(math.floor(min(xs))))
        max_x = min(self.w - 1, int(math.ceil(max(xs))))
        min_y = max(0, int(math.floor(min(ys))))
        max_y = min(self.h - 1, int(math.ceil(max(ys))))
        n = len(pts)
        for y in range(min_y, max_y + 1):
            py = y + 0.05
            for x in range(min_x, max_x + 1):
                px = x + 0.05
                inside = False
                j = n - 1
                for i in range(n):
                    xi, yi = pts[i]
                    xj, yj = pts[j]
                    if ((yi > py) != (yj > py)) and (
                        px < (xj - xi) * (py - yi) / (yj - yi + 1e-9) + xi
                    ):
                        inside = not inside
                    j = i
                if inside:
                    c = col_fn(x, y)
                    if c is not None:
                        self.put(x, y, c, outline_col=outline_col)

    def apply_selective_outline(
        self,
        default_dark: RGB,
        sunlit_boost: float = 1.28,
        tint_strength: float = 0.42,
    ) -> None:
        """
        Adds a crisp 1px 4-connected selective dark outline around opaque pixels.
        Top-left (NW sunlit) outline segments are gently lifted while bottom-right (SE)
        segments stay deep and grounded, matching AoE2 DE & Starfire's sprites_0.webp.
        """
        alpha = self.body[:, :, 3]
        solid = (alpha > 0) & (~self.no_outline)
        out_pixels: List[Tuple[int, int, RGB]] = []

        # Cardinal neighbor offsets and directional sun factor
        dirs = [
            (0, 1, 1.08),   # neighbor is below -> we are on TOP edge (sunlit!)
            (1, 0, 1.05),   # neighbor is right -> we are on LEFT edge (sunlit!)
            (0, -1, 0.86),  # neighbor is above -> we are on BOTTOM edge (deep shadow)
            (-1, 0, 0.90),  # neighbor is left -> we are on RIGHT edge (shaded)
        ]

        for y in range(self.h):
            for x in range(self.w):
                if alpha[y, x] > 0:
                    continue
                r_acc = g_acc = b_acc = 0.0
                dir_acc = 0.0
                cnt = 0
                hint_rgb: Optional[RGB] = None
                for dx, dy, df in dirs:
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < self.w and 0 <= ny < self.h and solid[ny, nx]:
                        if self.outline_hint[ny, nx, 3] > 0:
                            hint_rgb = (
                                int(self.outline_hint[ny, nx, 0]),
                                int(self.outline_hint[ny, nx, 1]),
                                int(self.outline_hint[ny, nx, 2]),
                            )
                        r_acc += float(self.body[ny, nx, 0])
                        g_acc += float(self.body[ny, nx, 1])
                        b_acc += float(self.body[ny, nx, 2])
                        dir_acc += df
                        cnt += 1
                if cnt > 0:
                    avg_dir = dir_acc / cnt
                    if hint_rgb is not None:
                        base_c = hint_rgb
                    else:
                        nr = r_acc / cnt
                        ng = g_acc / cnt
                        nb = b_acc / cnt
                        # Hue-preserving dark selective tint blended with default_dark
                        tinted = (
                            int(nr * 0.27),
                            int(ng * 0.27),
                            int(nb * 0.27),
                        )
                        base_c = lerp_rgb(default_dark, tinted, tint_strength)
                    scale = sunlit_boost if avg_dir > 1.0 else (0.94 if avg_dir < 0.92 else 1.0)
                    oc = (
                        max(8, min(92, int(round(base_c[0] * scale)))),
                        max(8, min(92, int(round(base_c[1] * scale)))),
                        max(10, min(98, int(round(base_c[2] * scale)))),
                    )
                    out_pixels.append((x, y, oc))

        for x, y, oc in out_pixels:
            self.body[y, x] = (oc[0], oc[1], oc[2], 255)

    def compose(self) -> np.ndarray:
        """Composites opaque body over clean ground shadow and zeroes all transparent RGB."""
        out = np.zeros((self.h, self.w, 4), dtype=np.uint8)
        body_mask = self.body[:, :, 3] > 0
        sh_mask = (self.shadow[:, :, 3] > 0) & (~body_mask)
        out[sh_mask] = self.shadow[sh_mask]
        out[body_mask] = self.body[body_mask]
        # Guarantee zeroed RGB where alpha == 0
        zero = out[:, :, 3] == 0
        out[zero] = 0
        return out


# ============================================================================
# Reusable Architectural & Organic Sculpting Helpers
# ============================================================================

def draw_ashlar_pixel(
    x: int,
    y: int,
    u: int,
    v: int,
    base_idx: float,
    ramp: Sequence[RGB],
    seed: int = 11,
    course_h: int = 3,
    block_w: int = 6,
) -> RGB:
    """Crisp AoE2 staggered masonry ashlar pixel shader."""
    row = v // course_h
    in_row = v % course_h
    col_off = (block_w // 2) if (row % 2 == 1) else 0
    col = (u + col_off) // block_w
    in_col = (u + col_off) % block_w

    hval = hash2i(col, row, seed)
    # Subtle per-block tone variation
    delta = (hval - 0.5) * 0.85
    # Crisp mortar lines
    if in_row == course_h - 1:
        delta -= 1.05
    elif in_col == 0 and (hval > 0.22):
        delta -= 0.78
    elif in_row == 0 and in_col == 1 and hval > 0.55:
        delta += 0.45

    idx = max(0, min(len(ramp) - 1, int(round(base_idx + delta))))
    return ramp[idx]


def draw_basalt_wall_pixel(
    x: int,
    y: int,
    u: int,
    v: int,
    base_idx: float,
    rib_period: int = 8,
    rib_offset: int = 4,
    v_min_rib: int = 2,
    v_max_rib: int = 11,
    seed: int = 71,
) -> RGB:
    """Deep-sea armored basalt masonry with crisp glowing cyan pressure ribs."""
    rel = (u - rib_offset) % rib_period
    if v_min_rib <= v <= v_max_rib:
        if rel == 0:
            # Core glowing cyan pressure conduit
            if v == v_min_rib or v == v_max_rib:
                return RAMP_CYAN_GLOW[1]
            return RAMP_CYAN_GLOW[3] if (v % 3 != 0) else RAMP_CYAN_GLOW[2]
        if rel in (1, rib_period - 1) and (v_min_rib + 1 <= v <= v_max_rib - 1):
            # Subtle cool cyan reflection on bevel beside rib
            return lerp_rgb(RAMP_BASALT[max(0, min(5, int(round(base_idx))))], RAMP_CYAN_GLOW[0], 0.45)

    # Armored horizontal plate seam
    row = v // 4
    in_row = v % 4
    hval = hash2i(u // 5, row, seed)
    delta = (hval - 0.5) * 0.7
    if in_row == 3:
        delta -= 0.9
    elif in_row == 0 and hval > 0.5:
        delta += 0.4
    return RAMP_BASALT[max(0, min(len(RAMP_BASALT) - 1, int(round(base_idx + delta))))]


def sculpt_foliage_canopy(
    c: PixelCanvas,
    puffs: Sequence[Tuple[float, float, float, float, float]],
    ramp: Sequence[RGB],
    seed: int,
    outline_col: RGB,
    notch_strength: float = 0.22,
) -> None:
    """
    3D Volumetric Leaf-Cluster Canopy Sculptor.
    Each puff is (cx, cy, rx, ry, depth_z) where higher depth_z is closer to camera/sun.
    Produces rich layered AoE2 broadleaf foliage with sunlit NW crowns, leaf-dapple
    micro-clusters, deep crevices between overlapping puffs, and organic leafy edges.
    """
    xs = [p[0] - p[2] for p in puffs]
    xe = [p[0] + p[2] for p in puffs]
    ys = [p[1] - p[3] for p in puffs]
    ye = [p[1] + p[3] for p in puffs]
    min_x = max(1, int(math.floor(min(xs)) - 1))
    max_x = min(c.w - 2, int(math.ceil(max(xe)) + 1))
    min_y = max(1, int(math.floor(min(ys)) - 1))
    max_y = min(c.h - 2, int(math.ceil(max(ye)) + 1))

    # Global canopy bounds for macro NW-to-SE dome shading
    gcx = 0.5 * (min(xs) + max(xe))
    gcy = 0.5 * (min(ys) + max(ye))
    grx = max(4.0, 0.5 * (max(xe) - min(xs)))
    gry = max(4.0, 0.5 * (max(ye) - min(ys)))

    # NW sun vector
    lx, ly, lz = -0.60, -0.66, 0.45

    for y in range(min_y, max_y + 1):
        for x in range(min_x, max_x + 1):
            best_z = -999.0
            second_z = -999.0
            best_val = 0.0
            best_nx = 0.0
            best_ny = 0.0
            best_nz = 0.0
            overlap_count = 0

            # Multi-scale organic leaf dapple noise (2-3px clustered leaves)
            n_edge = value_noise(x * 0.45, y * 0.45, seed + 17)
            n_leaf = value_noise(x * 0.65, y * 0.65, seed + 53)
            n_micro = hash2i(x, y, seed + 101)

            for cx, cy, rx, ry, pz in puffs:
                dx = (x - cx) / max(1.0, rx)
                dy = (y - cy) / max(1.0, ry)
                edge_mod = 1.0 - notch_strength * (n_edge - 0.45)
                d2 = (dx * dx + dy * dy) / max(0.45, edge_mod)
                if d2 <= 1.0:
                    overlap_count += 1
                    nz = math.sqrt(max(0.0, 1.0 - d2))
                    z_here = pz + nz * 0.90
                    if z_here > best_z:
                        second_z = best_z
                        best_z = z_here
                        best_nx = dx
                        best_ny = dy
                        best_nz = nz
                        best_val = 1.0 - d2
                    elif z_here > second_z:
                        second_z = z_here

            if best_z > -900.0:
                if best_val < 0.16 and n_micro < 0.36 and overlap_count == 1:
                    continue

                gnx = (x - gcx) / grx
                gny = (y - gcy) / gry
                nx = best_nx * 0.62 + gnx * 0.38
                ny = best_ny * 0.62 + gny * 0.38
                nz = max(0.12, best_nz)
                nlen = math.sqrt(nx * nx + ny * ny + nz * nz)
                nx, ny, nz = nx / nlen, ny / nlen, nz / nlen

                ndotl = nx * lx + ny * ly + nz * lz
                dapple = (n_leaf - 0.5) * 0.52 + (n_micro - 0.5) * 0.15
                crevice_ao = 0.0
                if second_z > -900.0 and (best_z - second_z) < 0.16:
                    crevice_ao = 0.24
                underside = max(0.0, gny + 0.12) * 0.44
                depth_boost = best_z * 0.18

                shade = 0.42 + ndotl * 0.58 + dapple - underside - crevice_ao + depth_boost
                col = sample_ramp(ramp, shade)
                c.put(x, y, col, outline_col=outline_col)


def draw_gnarled_trunk(
    c: PixelCanvas,
    cx: float,
    top_y: int,
    base_y: int,
    top_w: float,
    base_w: float,
    lean: float = 0.0,
    seed: int = 7,
    fork_y: Optional[int] = None,
) -> None:
    """Draws a gnarled AoE2 broadleaf trunk with bark fissures, flared roots & optional forks."""
    outline_bark = hx("#23170f")
    for y in range(top_y, base_y + 1):
        t = (y - top_y) / max(1.0, base_y - top_y)
        flare = 1.0 + (2.0 * ((t - 0.68) / 0.32) ** 2 if t > 0.68 else 0.0)
        half_w = 0.5 * (top_w * (1.0 - t) + base_w * t) * flare
        cur_cx = cx + lean * math.sin(t * math.pi * 0.85)

        x0 = int(math.floor(cur_cx - half_w))
        x1 = int(math.ceil(cur_cx + half_w))
        for x in range(max(1, x0), min(c.w - 2, x1 + 1)):
            u = (x - cur_cx) / max(0.6, half_w)
            if t > 0.88 and abs(u) < 0.24 and hash2i(x, y, seed) < 0.80:
                continue
            bark_n = value_noise(x * 0.72, y * 0.35, seed + 13)
            canopy_ao = 0.48 * max(0.0, 1.0 - t * 2.2)
            shade = 0.58 - u * 0.44 + (bark_n - 0.5) * 0.30 - canopy_ao
            col = sample_ramp(RAMP_BARK, shade)
            c.put(x, y, col, outline_col=outline_bark)

    if fork_y is not None:
        c.line(int(round(cx - 1)), fork_y + 2, int(round(cx - 5)), fork_y - 2, RAMP_BARK[2], outline_bark)
        c.line(int(round(cx - 1)), fork_y + 3, int(round(cx - 4)), fork_y - 1, RAMP_BARK[1], outline_bark)
        c.line(int(round(cx + 1)), fork_y + 2, int(round(cx + 5)), fork_y - 2, RAMP_BARK[1], outline_bark)
        c.line(int(round(cx + 1)), fork_y + 3, int(round(cx + 4)), fork_y - 1, RAMP_BARK[0], outline_bark)


# ============================================================================
# GROUP 1: Land Wilderness Trees & Ground Props (12 sprites)
# ============================================================================

def build_tree_oak_1() -> Tuple[np.ndarray, float, float]:
    """36x42 — Classic lush AoE2 olive/emerald broadleaf oak."""
    c = PixelCanvas(36, 42)
    base_y = 37
    c.shadow_ellipse(19.0, 37.5, 13.5, 4.0, SHADOW_LAND)
    draw_gnarled_trunk(c, cx=17.5, top_y=22, base_y=base_y, top_w=4.0, base_w=4.8, lean=-0.5, seed=101, fork_y=25)

    puffs = [
        (10.0, 22.8, 6.2, 4.8, -0.45),
        (25.2, 22.8, 6.4, 4.8, -0.48),
        (17.8, 24.0, 7.2, 4.6, -0.45),
        (8.8, 17.8, 6.6, 5.4, 0.05),
        (26.5, 18.2, 6.4, 5.2, -0.05),
        (17.5, 18.6, 7.8, 5.6, 0.14),
        (12.2, 11.2, 7.0, 5.6, 0.40),
        (22.5, 11.8, 6.8, 5.4, 0.25),
        (17.2, 7.2, 6.6, 5.0, 0.54),
        (13.2, 16.0, 5.4, 4.4, 0.45),
        (21.8, 16.6, 5.4, 4.2, 0.28),
    ]
    sculpt_foliage_canopy(c, puffs, RAMP_OAK_OLIVE, seed=101, outline_col=hx("#172613"))
    c.apply_selective_outline(hx("#182414"))
    return c.compose(), 0.5, round(base_y / 42.0, 4)


def build_tree_oak_2() -> Tuple[np.ndarray, float, float]:
    """40x44 — Grand majestic spreading ancient double-crown oak."""
    c = PixelCanvas(40, 44)
    base_y = 39
    c.shadow_ellipse(21.0, 39.2, 15.5, 4.4, SHADOW_LAND)
    draw_gnarled_trunk(c, cx=19.8, top_y=23, base_y=base_y, top_w=4.8, base_w=5.8, lean=0.7, seed=202, fork_y=26)

    puffs = [
        (9.8, 24.0, 7.0, 5.2, -0.45),
        (29.8, 23.6, 7.0, 5.4, -0.48),
        (19.6, 25.0, 8.2, 4.8, -0.45),
        (8.4, 18.2, 7.0, 5.6, 0.05),
        (31.2, 18.0, 6.8, 5.4, -0.05),
        (15.8, 19.2, 7.6, 5.8, 0.18),
        (24.6, 18.8, 7.2, 5.6, 0.12),
        (12.5, 11.4, 7.6, 5.8, 0.44),
        (26.8, 12.2, 7.2, 5.5, 0.30),
        (18.8, 7.6, 7.4, 5.2, 0.55),
        (14.2, 16.0, 5.6, 4.4, 0.46),
        (24.2, 16.2, 5.4, 4.2, 0.32),
    ]
    sculpt_foliage_canopy(c, puffs, RAMP_OAK_EMERALD, seed=202, outline_col=hx("#152414"))
    c.apply_selective_outline(hx("#172414"))
    return c.compose(), 0.5, round(base_y / 44.0, 4)


def build_tree_oak_3() -> Tuple[np.ndarray, float, float]:
    """34x38 — Compact youthful sunlit meadow oak with lively asymmetrical crown."""
    c = PixelCanvas(34, 38)
    base_y = 33
    c.shadow_ellipse(17.8, 33.6, 11.8, 3.6, SHADOW_LAND)
    draw_gnarled_trunk(c, cx=16.8, top_y=20, base_y=base_y, top_w=3.2, base_w=4.0, lean=-0.9, seed=303)

    puffs = [
        (10.2, 20.5, 5.8, 4.6, -0.40),
        (23.2, 21.0, 5.6, 4.6, -0.45),
        (16.8, 21.6, 6.6, 4.4, -0.35),
        (9.8, 15.2, 6.2, 5.0, 0.14),
        (23.5, 15.6, 6.0, 4.8, 0.02),
        (16.5, 15.6, 7.0, 5.4, 0.24),
        (13.8, 9.6, 6.4, 5.0, 0.46),
        (20.6, 10.6, 5.8, 4.8, 0.28),
        (16.5, 7.0, 5.6, 4.4, 0.54),
    ]
    sculpt_foliage_canopy(c, puffs, RAMP_OAK_MEADOW, seed=303, outline_col=hx("#182813"))
    c.apply_selective_outline(hx("#182613"))
    return c.compose(), 0.5, round(base_y / 38.0, 4)


def _sculpt_pine(
    w: int,
    h: int,
    base_y: int,
    tiers: Sequence[Tuple[int, int, float, float]],
    seed: int,
    ramp: Sequence[RGB] = RAMP_PINE,
    lean_top: float = 0.0,
) -> Tuple[np.ndarray, float, float]:
    """Realistic layered AoE2 alpine conifer with drooping serrated needle boughs."""
    c = PixelCanvas(w, h)
    cx = w / 2.0
    c.shadow_ellipse(cx + 1.5, base_y + 0.6, w * 0.36, 3.4, SHADOW_LAND)

    outline_bark = hx("#23160f")
    trunk_top = tiers[0][0] + 6
    for y in range(trunk_top, base_y + 1):
        t = (y - trunk_top) / max(1.0, base_y - trunk_top)
        hw = 1.4 + t * 1.1 + (0.9 if t > 0.85 else 0.0)
        for x in range(int(cx - hw), int(cx + hw) + 1):
            u = (x - cx) / max(0.5, hw)
            col = sample_ramp(RAMP_BARK, 0.48 - u * 0.38 - (0.2 if y < base_y - 4 else 0.0))
            c.put(x, y, col, outline_col=outline_bark)

    outline_pine = hx("#112116")
    for idx in range(len(tiers) - 1, -1, -1):
        ty, bh, max_rx, bough_lobes = tiers[idx]
        t_height = 1.0 - (idx / max(1.0, len(tiers) - 1))
        tier_cx = cx + lean_top * t_height

        for dy in range(0, bh + 3):
            y = ty + dy
            if y < 1 or y > c.h - 2:
                continue
            v = dy / max(1.0, float(bh))
            row_rx = max(0.8, max_rx * (0.22 + 0.85 * min(1.0, v)))
            for x in range(max(1, int(math.floor(tier_cx - row_rx - 1))), min(c.w - 2, int(math.ceil(tier_cx + row_rx + 1)) + 1)):
                dx = x - tier_cx
                u = dx / max(0.6, row_rx)
                if abs(u) > 1.0:
                    continue
                lobe_wave = math.sin(u * math.pi * bough_lobes + idx * 1.4)
                droop_lim = 0.86 + 0.24 * lobe_wave - 0.14 * (u * u)
                if v > droop_lim:
                    continue
                n_val = hash2i(x, y, seed + idx * 31)
                if abs(u) > 0.88 and n_val < 0.28:
                    continue

                bough_ridge = 0.22 * math.cos(u * math.pi * bough_lobes + idx * 1.4)
                shade = (
                    0.50
                    - u * 0.42
                    + (1.0 - v) * 0.22
                    + t_height * 0.20
                    + bough_ridge
                    + (n_val - 0.5) * 0.18
                )
                if idx > 0 and dy <= 1:
                    shade -= 0.34
                col = sample_ramp(ramp, shade)
                c.put(x, y, col, outline_col=outline_pine)

    tip_x = int(round(cx + lean_top))
    tip_y = max(1, tiers[0][0] - 1)
    c.put(tip_x, tip_y, ramp[4], outline_pine)
    c.put(tip_x, tip_y + 1, ramp[3], outline_pine)

    c.apply_selective_outline(outline_pine)
    return c.compose(), 0.5, round(base_y / float(h), 4)


def build_tree_pine_1() -> Tuple[np.ndarray, float, float]:
    """26x44 — Realistic layered alpine conifer."""
    tiers = [
        (3, 7, 3.0, 2.0),
        (8, 7, 4.9, 2.5),
        (13, 8, 6.8, 3.0),
        (19, 8, 8.4, 3.5),
        (25, 8, 9.8, 4.0),
        (30, 6, 9.8, 4.0),
    ]
    return _sculpt_pine(26, 44, base_y=39, tiers=tiers, seed=404, ramp=RAMP_PINE, lean_top=-0.4)


def build_tree_pine_2() -> Tuple[np.ndarray, float, float]:
    """28x46 — Taller full-bodied deep-spruce alpine conifer."""
    ramp_spruce = [
        hx("#142b24"),
        hx("#1e3f30"),
        hx("#2e583a"),
        hx("#437343"),
        hx("#62924e"),
        hx("#86b35e"),
    ]
    tiers = [
        (3, 6, 3.0, 2.0),
        (7, 7, 5.2, 2.5),
        (12, 8, 7.6, 3.0),
        (18, 8, 9.6, 3.5),
        (24, 8, 11.2, 4.0),
        (30, 8, 12.0, 4.5),
        (35, 5, 11.2, 4.0),
    ]
    return _sculpt_pine(28, 46, base_y=41, tiers=tiers, seed=505, ramp=ramp_spruce, lean_top=0.5)


def build_tree_cypress_1() -> Tuple[np.ndarray, float, float]:
    """18x44 — Tall slender Mediterranean Tuscan cypress with organic needle tufts."""
    c = PixelCanvas(18, 44)
    base_y = 39
    cx = 8.8
    c.shadow_ellipse(10.2, 39.6, 5.8, 2.5, SHADOW_LAND)

    outline_bark = hx("#23160f")
    for y in range(34, base_y + 1):
        for x in range(8, 10):
            col = RAMP_BARK[2] if x == 8 else RAMP_BARK[0]
            c.put(x, y, col, outline_bark)

    outline_cyp = hx("#152412")
    for y in range(2, 36):
        t = (y - 2) / 33.0
        if t < 0.78:
            rx = 0.7 + 5.2 * math.sin((t / 0.78) * math.pi * 0.52) ** 0.85
        else:
            u_b = (t - 0.78) / 0.22
            rx = 5.9 * math.cos(u_b * math.pi * 0.42)
        rx += (value_noise(1.5, y * 0.65, 606) - 0.48) * 1.45

        for x in range(max(1, int(math.floor(cx - rx))), min(17, int(math.ceil(cx + rx)) + 1)):
            u = (x - cx) / max(0.6, rx)
            if abs(u) > 1.0:
                continue
            tuft = value_noise(x * 0.90, y * 0.30, 619)
            micro = hash2i(x, y, 631)
            if abs(u) > 0.82 and micro < 0.30:
                continue
            furrow = 0.16 * math.sin(u * math.pi * 2.5 + y * 0.22)
            shade = 0.48 - u * 0.48 + (1.0 - t) * 0.24 + (tuft - 0.5) * 0.38 + furrow - (0.30 if t > 0.84 else 0.0)
            c.put(x, y, sample_ramp(RAMP_CYPRESS, shade), outline_cyp)

    c.put(int(round(cx)), 1, RAMP_CYPRESS[4], outline_cyp)
    c.apply_selective_outline(outline_cyp)
    return c.compose(), 0.5, round(base_y / 44.0, 4)


def build_tree_autumn_1() -> Tuple[np.ndarray, float, float]:
    """36x40 — Warm golden-amber autumn broadleaf oak with fallen leaves."""
    c = PixelCanvas(36, 40)
    base_y = 35
    c.shadow_ellipse(19.0, 35.5, 13.0, 3.8, SHADOW_LAND)
    draw_gnarled_trunk(c, cx=17.6, top_y=21, base_y=base_y, top_w=4.0, base_w=4.8, lean=0.6, seed=707, fork_y=24)

    puffs = [
        (10.2, 21.8, 6.2, 4.6, -0.45),
        (25.0, 21.8, 6.2, 4.6, -0.48),
        (17.5, 22.8, 7.2, 4.4, -0.42),
        (8.8, 16.5, 6.4, 5.2, 0.08),
        (26.0, 16.8, 6.2, 5.0, -0.02),
        (17.5, 17.0, 7.6, 5.4, 0.18),
        (12.6, 10.6, 6.8, 5.2, 0.42),
        (22.4, 11.0, 6.6, 5.0, 0.26),
        (17.2, 7.0, 6.4, 4.6, 0.54),
        (14.0, 14.8, 5.4, 4.2, 0.46),
        (21.8, 15.2, 5.0, 4.0, 0.30),
    ]
    sculpt_foliage_canopy(c, puffs, RAMP_AUTUMN, seed=707, outline_col=hx("#34180d"))
    c.put(9, 35, RAMP_AUTUMN[4], skip_outline=True)
    c.put(12, 36, RAMP_AUTUMN[3], skip_outline=True)
    c.put(25, 34, RAMP_AUTUMN[4], skip_outline=True)
    c.put(27, 36, RAMP_AUTUMN[2], skip_outline=True)
    c.apply_selective_outline(hx("#30160c"))
    return c.compose(), 0.5, round(base_y / 40.0, 4)


def build_tree_stump_1() -> Tuple[np.ndarray, float, float]:
    """18x12 — Freshly felled tree stump with bright heartwood & scattered woodchips."""
    c = PixelCanvas(18, 12)
    base_y = 9
    c.shadow_ellipse(9.6, 9.3, 6.8, 2.2, SHADOW_LAND)
    ob = hx("#261910")

    for y in range(4, 10):
        t = (y - 4) / 5.0
        hw = 3.8 + (2.0 * t * t)
        for x in range(int(round(9 - hw)), int(round(9 + hw)) + 1):
            u = (x - 9.0) / max(1.0, hw)
            if y == 9 and abs(u) < 0.25:
                continue
            shade = 0.52 - u * 0.40 + (hash2i(x, y, 801) - 0.5) * 0.24
            c.put(x, y, sample_ramp(RAMP_BARK, shade), ob)

    def top_col(x: int, y: int, nx: float, ny: float) -> RGB:
        r = math.hypot(nx, ny)
        if r > 0.80:
            return RAMP_HEARTWOOD[0]
        if 0.42 <= r <= 0.60:
            return RAMP_HEARTWOOD[1]
        if r < 0.22:
            return RAMP_HEARTWOOD[1]
        return RAMP_HEARTWOOD[3] if nx < 0.25 else RAMP_HEARTWOOD[2]

    c.fill_ellipse(9.0, 4.0, 4.0, 2.1, top_col, ob)
    c.put(3, 9, RAMP_HEARTWOOD[3], skip_outline=True)
    c.put(4, 10, RAMP_HEARTWOOD[2], skip_outline=True)
    c.put(15, 8, RAMP_HEARTWOOD[3], skip_outline=True)
    c.put(14, 10, RAMP_HEARTWOOD[1], skip_outline=True)

    c.apply_selective_outline(ob)
    return c.compose(), 0.5, round(base_y / 12.0, 4)


def build_tree_stump_2() -> Tuple[np.ndarray, float, float]:
    """22x14 — Larger felled stump + cut timber log & scattered woodchips."""
    c = PixelCanvas(22, 14)
    base_y = 11
    c.shadow_ellipse(11.5, 11.2, 9.2, 2.5, SHADOW_LAND)
    ob = hx("#261910")

    # Left: sturdy felled stump
    for y in range(4, 11):
        t = (y - 4) / 6.0
        hw = 3.5 + 1.9 * t * t
        for x in range(int(round(7.5 - hw)), int(round(7.5 + hw)) + 1):
            u = (x - 7.5) / max(1.0, hw)
            if y == 10 and abs(u) < 0.22:
                continue
            shade = 0.52 - u * 0.40 + (hash2i(x, y, 812) - 0.5) * 0.24
            c.put(x, y, sample_ramp(RAMP_BARK, shade), ob)

    c.fill_ellipse(
        7.5,
        4.3,
        3.5,
        1.8,
        lambda x, y, nx, ny: RAMP_HEARTWOOD[0]
        if math.hypot(nx, ny) > 0.78
        else (RAMP_HEARTWOOD[1] if 0.38 < math.hypot(nx, ny) < 0.56 else RAMP_HEARTWOOD[3]),
        ob,
    )

    # Right: sawn fallen cut log angled slightly in isometric perspective
    for i in range(8):
        lx = 12 + i
        ly_mid = 9.0 + i * 0.22
        for dy in (-2, -1, 0, 1):
            y = int(round(ly_mid + dy))
            shade = 0.72 - (dy + 2) * 0.24 + (hash2i(lx, y, 822) - 0.5) * 0.16
            c.put(lx, y, sample_ramp(RAMP_BARK, shade), ob)
    # Cut pale circular end-grain of log on right side
    c.put(19, 10, RAMP_HEARTWOOD[3], ob)
    c.put(19, 11, RAMP_HEARTWOOD[2], ob)
    c.put(20, 10, RAMP_HEARTWOOD[2], ob)
    c.put(20, 11, RAMP_HEARTWOOD[1], ob)

    # Woodchips
    c.put(11, 12, RAMP_HEARTWOOD[3], skip_outline=True)
    c.put(3, 11, RAMP_HEARTWOOD[2], skip_outline=True)
    c.put(15, 12, RAMP_HEARTWOOD[2], skip_outline=True)

    c.apply_selective_outline(ob)
    return c.compose(), 0.5, round(base_y / 14.0, 4)


def build_bush_wild_1() -> Tuple[np.ndarray, float, float]:
    """18x12 — Multi-lobed wild hedgerow shrub with sunlit leaves & wild berries."""
    c = PixelCanvas(18, 12)
    base_y = 10
    c.shadow_ellipse(9.4, 9.8, 7.2, 2.0, SHADOW_LAND)
    puffs = [
        (5.2, 7.0, 3.6, 2.8, 0.05),
        (12.6, 7.2, 3.6, 2.7, -0.05),
        (8.8, 5.2, 4.4, 3.4, 0.35),
        (7.0, 6.8, 3.4, 2.6, 0.25),
        (11.0, 6.5, 3.2, 2.5, 0.20),
    ]
    sculpt_foliage_canopy(c, puffs, RAMP_OAK_OLIVE, seed=901, outline_col=hx("#172614"), notch_strength=0.18)
    # 3 charming warm wild berries/blossoms
    c.put(6, 5, hx("#e85242"), hx("#172614"))
    c.put(11, 6, hx("#f2c84b"), hx("#172614"))
    c.put(8, 7, hx("#e85242"), hx("#172614"))
    c.apply_selective_outline(hx("#172614"))
    return c.compose(), 0.5, round(base_y / 12.0, 4)


def _sculpt_boulder(
    w: int,
    h: int,
    base_y: int,
    rocks: Sequence[Tuple[float, float, float, float, int]],
    ramp: Sequence[RGB],
    outline: RGB,
    shadow_col: RGBA,
    moss: bool = False,
    cyan_vein: bool = False,
) -> Tuple[np.ndarray, float, float]:
    """Faceted 3D boulder sculptor supporting sunlit land moss or glowing ocean basalt seams."""
    c = PixelCanvas(w, h)
    c.shadow_ellipse(w * 0.52, base_y + 0.4, w * 0.40, 2.6, shadow_col)

    for cx, cy, rx, ry, seed in rocks:
        x0 = max(1, int(math.floor(cx - rx - 1)))
        x1 = min(w - 2, int(math.ceil(cx + rx + 1)))
        y0 = max(1, int(math.floor(cy - ry - 1)))
        y1 = min(h - 2, int(math.ceil(cy + ry + 1)))

        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                dx = (x - cx) / max(1.0, rx)
                dy = (y - cy) / max(1.0, ry)
                # Slightly flattened bottom and angular faceted silhouette
                ang = math.atan2(dy, dx)
                facet_r = 1.0 + 0.13 * math.cos(ang * 3.0 + seed) + 0.08 * math.sin(ang * 5.0 - seed)
                if dy > 0.35:
                    dy_eff = dy * 1.32
                else:
                    dy_eff = dy
                d2 = (dx * dx + dy_eff * dy_eff) / (facet_r * facet_r)
                if d2 > 1.0:
                    continue

                # Discrete angular rock planes (quantized normal for crisp faceted look!)
                nz = math.sqrt(max(0.0, 1.0 - d2))
                qnx = round((dx + (value_noise(x * 0.35, y * 0.35, seed) - 0.5) * 0.45) * 3.0) / 3.0
                qny = round((dy + (value_noise(x * 0.35, y * 0.35, seed + 19) - 0.5) * 0.45) * 3.0) / 3.0
                ndotl = -0.62 * qnx - 0.65 * qny + 0.44 * nz
                shade = 0.46 + ndotl * 0.58 + (hash2i(x, y, seed + 41) - 0.5) * 0.12

                # Dark rock fissure line
                fiss = abs((dx * 0.7 - dy * 0.9) - 0.12 * math.sin(seed + y * 0.5))
                if fiss < 0.07 and d2 < 0.75:
                    if cyan_vein:
                        col = RAMP_CYAN_GLOW[3] if hash2i(x, y, seed) > 0.35 else RAMP_CYAN_GLOW[2]
                    else:
                        col = ramp[0]
                elif moss and dy < -0.18 and dx < 0.38 and value_noise(x * 0.45, y * 0.45, seed + 77) > 0.44:
                    m_shade = 0.55 - dx * 0.4 - dy * 0.3
                    col = sample_ramp(RAMP_MOSS, m_shade)
                else:
                    col = sample_ramp(ramp, shade)
                c.put(x, y, col, outline)

    c.apply_selective_outline(outline)
    return c.compose(), 0.5, round(base_y / float(h), 4)


def build_rock_boulder_1() -> Tuple[np.ndarray, float, float]:
    """22x16 — Faceted sunlit limestone boulder with olive moss tuft."""
    return _sculpt_boulder(
        22,
        16,
        base_y=13,
        rocks=[(10.8, 8.6, 8.2, 5.4, 911)],
        ramp=RAMP_ROCK_LAND,
        outline=hx("#262420"),
        shadow_col=SHADOW_LAND,
        moss=True,
    )


def build_rock_boulder_2() -> Tuple[np.ndarray, float, float]:
    """28x18 — Twin weathered limestone outcrop cluster with moss."""
    return _sculpt_boulder(
        28,
        18,
        base_y=15,
        rocks=[
            (11.0, 9.2, 8.8, 6.2, 922),
            (20.5, 11.5, 5.6, 4.2, 933),
        ],
        ramp=RAMP_ROCK_LAND,
        outline=hx("#262420"),
        shadow_col=SHADOW_LAND,
        moss=True,
    )


# ============================================================================
# GROUP 2: Ocean Wilderness Kelp, Corals & Basalt (8 sprites — 100% AQUATIC!)
# ============================================================================

def _sculpt_kelp(
    w: int,
    h: int,
    base_y: int,
    stalks: Sequence[Tuple[float, int, float, float, float]],
    seed: int,
) -> Tuple[np.ndarray, float, float]:
    """
    Swaying multi-frond giant kelp cluster in 100% aquatic emerald-teal-seafoam palette.
    Each stalk is (base_x, top_y, sway_amp, sway_phase, blade_scale).
    """
    c = PixelCanvas(w, h)
    c.shadow_ellipse(w * 0.50, base_y + 0.6, w * 0.36, 2.8, SHADOW_OCEAN)
    ok = hx("#08222a")

    # Seabed holdfast anchor mound (dark abyssal teal roots clinging to basalt pebble)
    for y in range(base_y - 3, base_y + 1):
        hw = 3.5 + (y - (base_y - 3)) * 1.1
        for x in range(int(w / 2 - hw), int(w / 2 + hw) + 1):
            if hash2i(x, y, seed + 5) > 0.22:
                col = RAMP_KELP[0] if y >= base_y - 1 else RAMP_KELP[1]
                c.put(x, y, col, ok)

    # Render stalks back-to-front
    for idx, (bx, top_y, amp, phase, bscale) in enumerate(stalks):
        span = max(1, base_y - top_y)
        # First draw alternating serrated leaf fronds along the stalk
        for y in range(base_y - 3, top_y, -1):
            t = (base_y - y) / float(span)  # 0 at bottom, 1 at sunlit surface crown
            sx = bx + amp * math.sin(t * math.pi * 1.65 + phase)

            # Leaf blades branch alternately left & right every 3-4 px
            if (y + idx * 2) % 3 == 0 and t > 0.08:
                side = -1 if ((y // 3 + idx) % 2 == 0) else 1
                blade_len = int(round((3.5 + 3.8 * math.sin(t * math.pi * 0.85)) * bscale))
                for step in range(1, blade_len + 1):
                    bt = step / float(blade_len)
                    lx = int(round(sx + side * step * 0.92))
                    ly = int(round(y - step * 0.55 + 0.9 * math.sin(bt * math.pi)))
                    # Blade thickness 2px in middle, tapered at tip
                    for dy in (0, 1) if 0.18 < bt < 0.80 else (0,):
                        py = ly + dy
                        if 1 <= lx <= w - 2 and 1 <= py <= h - 2:
                            shade = 0.22 + t * 0.62 + (0.16 if side < 0 else -0.06) + (0.12 if dy == 0 else -0.14)
                            c.put(lx, py, sample_ramp(RAMP_KELP, shade), ok)

        # Draw continuous swaying central stalk & tiny luminous gas bladders
        for y in range(base_y - 1, top_y - 1, -1):
            t = (base_y - y) / float(span)
            sx = int(round(bx + amp * math.sin(t * math.pi * 1.65 + phase)))
            if 1 <= sx <= w - 2 and 1 <= y <= h - 2:
                stalk_col = sample_ramp(RAMP_KELP, 0.16 + t * 0.56)
                c.put(sx, y, stalk_col, ok)
                if t < 0.45 and sx + 1 <= w - 2:
                    c.put(sx + 1, y, sample_ramp(RAMP_KELP, 0.08 + t * 0.42), ok)
                # Tiny glowing turquoise pneumatocyst (gas bladder) every 7px
                if y % 7 == 0 and t > 0.25 and sx - 1 >= 1:
                    c.put(sx - 1, y, RAMP_KELP[5], ok)

    # Floating tiny ocean bubble accent
    c.put(int(w * 0.32), 4, RAMP_CYAN_GLOW[4], skip_outline=True)
    c.put(int(w * 0.70), 8, RAMP_CYAN_GLOW[3], skip_outline=True)

    c.apply_selective_outline(ok)
    return c.compose(), 0.5, round(base_y / float(h), 4)


def build_kelp_tall_1() -> Tuple[np.ndarray, float, float]:
    """24x44 — Swaying multi-frond emerald-teal giant kelp cluster."""
    stalks = [
        (8.5, 9, 2.2, 0.4, 0.88),
        (15.5, 7, 2.4, 1.3, 0.92),
        (12.0, 3, 2.6, 0.0, 1.00),
    ]
    return _sculpt_kelp(24, 44, base_y=39, stalks=stalks, seed=1101)


def build_kelp_tall_2() -> Tuple[np.ndarray, float, float]:
    """26x46 — Denser swaying giant kelp grove leaning opposite."""
    stalks = [
        (8.0, 10, -2.2, 0.8, 0.90),
        (18.0, 11, -2.0, 0.1, 0.86),
        (11.5, 4, -2.6, 1.5, 1.00),
        (15.0, 6, -2.3, 0.5, 0.94),
    ]
    return _sculpt_kelp(26, 46, base_y=41, stalks=stalks, seed=1102)


def build_coral_fan_1() -> Tuple[np.ndarray, float, float]:
    """26x26 — Tall lacy branching pink-rose gorgonian sea-fan coral on dark basalt reef stone."""
    c = PixelCanvas(26, 26)
    base_y = 22
    c.shadow_ellipse(13.2, 22.6, 9.2, 2.5, SHADOW_OCEAN)
    oc = hx("#3b1022")
    ob = hx("#0b1822")

    # Small dark basalt reef rock base
    c.fill_ellipse(
        13.0,
        21.2,
        7.0,
        2.6,
        lambda x, y, nx, ny: sample_ramp(RAMP_BASALT, 0.45 - nx * 0.32 - ny * 0.25),
        ob,
    )

    # Taller, wider lacy recursive gorgonian sea-fan branches filling the 26x26 frame gracefully
    def branch(x0: float, y0: float, angle: float, length: float, depth: int) -> None:
        x1 = x0 + math.cos(angle) * length
        y1 = y0 + math.sin(angle) * length
        steps = max(2, int(math.ceil(length * 1.5)))
        for i in range(steps + 1):
            t = i / float(steps)
            px = int(round(x0 + (x1 - x0) * t))
            py = int(round(y0 + (y1 - y0) * t))
            if 2 <= px <= 23 and 2 <= py <= 21:
                elev = max(0.0, min(1.0, (21.0 - py) / 19.0))
                nw = max(-0.22, min(0.28, (13.0 - px) / 24.0))
                col = sample_ramp(RAMP_CORAL_PINK, 0.16 + elev * 0.72 + nw)
                c.put(px, py, col, oc)
                if depth >= 2 and px + 1 <= 23:
                    c.put(px + 1, py, sample_ramp(RAMP_CORAL_PINK, 0.08 + elev * 0.60), oc)
        if depth > 0:
            branch(x1, y1, angle - 0.36, length * 0.76, depth - 1)
            branch(x1, y1, angle + 0.32, length * 0.74, depth - 1)
            if depth == 2:
                branch(x1, y1, angle + 0.03, length * 0.68, depth - 2)

    branch(13.0, 20.4, -math.pi * 0.50, 6.4, 3)
    branch(10.8, 19.8, -math.pi * 0.72, 5.6, 2)
    branch(15.2, 19.8, -math.pi * 0.28, 5.6, 2)

    # Tiny luminous seafoam polyp accents on reef rock
    c.put(8, 20, RAMP_SEAFOAM[3], ob)
    c.put(18, 20, RAMP_SEAFOAM[2], ob)
    c.put(13, 21, RAMP_CORAL_PINK[1], ob)

    c.apply_selective_outline(oc)
    return c.compose(), 0.5, round(base_y / 26.0, 4)


def build_coral_spire_1() -> Tuple[np.ndarray, float, float]:
    """24x30 — Violet-amethyst organ-pipe coral spires with glowing cyan-teal rims."""
    c = PixelCanvas(24, 30)
    base_y = 26
    c.shadow_ellipse(12.2, 26.5, 8.6, 2.4, SHADOW_OCEAN)
    ov = hx("#251142")
    ob = hx("#0b1822")

    # Dark basalt reef rock footing
    c.fill_ellipse(
        12.0,
        24.8,
        7.8,
        3.0,
        lambda x, y, nx, ny: sample_ramp(RAMP_BASALT, 0.42 - nx * 0.30 - ny * 0.25),
        ob,
    )

    # 7 clustered varying-height coral organ tubes (back to front)
    tubes = [
        (7.2, 11, 24, 2.2),
        (16.8, 12, 24, 2.1),
        (11.8, 3, 25, 2.7),
        (5.0, 16, 25, 1.9),
        (19.0, 16, 25, 1.9),
        (9.2, 13, 26, 2.2),
        (14.8, 9, 26, 2.3),
    ]
    for cx, top_y, bot_y, rad in tubes:
        for y in range(top_y, bot_y + 1):
            t = (y - top_y) / max(1.0, float(bot_y - top_y))
            r = rad * (1.08 if y <= top_y + 2 else (0.86 + 0.18 * t))
            for x in range(max(1, int(math.floor(cx - r))), min(22, int(math.ceil(cx + r)) + 1)):
                u = (x - cx) / max(0.5, r)
                if abs(u) > 1.0:
                    continue
                if y == top_y:
                    col = RAMP_SEAFOAM[3] if u < 0.2 else RAMP_SEAFOAM[2]
                elif y == top_y + 1 and abs(u) < 0.55:
                    col = RAMP_CORAL_VIOLET[0]
                elif y <= top_y + 2:
                    col = RAMP_SEAFOAM[2] if u < 0.1 else RAMP_SEAFOAM[1]
                else:
                    ring = 0.12 if (y % 3 == 0) else 0.0
                    shade = 0.55 - u * 0.44 + (1.0 - t) * 0.22 + ring
                    col = sample_ramp(RAMP_CORAL_VIOLET, shade)
                c.put(x, y, col, ov)

    # Tiny rising seafoam plankton glow specks
    c.put(12, 1, RAMP_SEAFOAM[3], skip_outline=True)
    c.put(15, 6, RAMP_SEAFOAM[2], skip_outline=True)

    c.apply_selective_outline(ov)
    return c.compose(), 0.5, round(base_y / 30.0, 4)


def build_coral_brain_1() -> Tuple[np.ndarray, float, float]:
    """24x20 — Domed labyrinthine brain coral in warm amber-coral & intricate seafoam grooves."""
    c = PixelCanvas(24, 20)
    base_y = 17
    c.shadow_ellipse(12.2, 17.0, 9.8, 2.6, SHADOW_OCEAN)
    oc = hx("#16323a")

    lobes = [(10.8, 11.2, 8.8, 6.4), (17.4, 13.0, 4.8, 3.8)]
    for l_idx, (cx, cy, rx, ry) in enumerate(lobes):
        for y in range(max(1, int(cy - ry - 1)), min(18, int(cy + ry + 1)) + 1):
            for x in range(max(1, int(cx - rx - 1)), min(22, int(cx + rx + 1)) + 1):
                dx = (x - cx) / rx
                dy = (y - cy) / ry
                dy_e = dy * 1.38 if dy > 0.42 else dy
                d2 = dx * dx + dy_e * dy_e
                if d2 > 1.0:
                    continue
                nz = math.sqrt(max(0.0, 1.0 - d2))
                ndotl = -0.58 * dx - 0.65 * dy + 0.48 * nz
                # Intricate organic meandering brain-coral labyrinth folds (curl-warped radial rings)
                wx = x * 0.42 + 2.6 * value_noise(x * 0.36, y * 0.36, 1301 + l_idx * 41)
                wy = y * 0.42 + 2.6 * value_noise(x * 0.36 + 7.3, y * 0.36 - 4.1, 1337 + l_idx * 41)
                maze = math.sin(wx * 2.5) * math.cos(wy * 2.5) + 0.45 * math.sin((wx - wy) * 2.8)
                if maze < -0.18:
                    # Deep glowing seafoam-teal valley groove
                    col = sample_ramp(RAMP_SEAFOAM, 0.32 + ndotl * 0.56)
                else:
                    # Raised bulbous amber-coral ridge
                    ridge_hi = 0.16 if maze > 0.32 else 0.0
                    col = sample_ramp(RAMP_CORAL_AMBER, 0.44 + ndotl * 0.56 + ridge_hi)
                c.put(x, y, col, oc)

    c.apply_selective_outline(oc)
    return c.compose(), 0.5, round(base_y / 20.0, 4)


def build_kelp_cleared_1() -> Tuple[np.ndarray, float, float]:
    """18x12 — Trimmed seabed kelp holdfast anchor stub with root tendrils (100% aquatic!)."""
    c = PixelCanvas(18, 12)
    base_y = 9
    c.shadow_ellipse(9.2, 9.4, 7.2, 2.1, SHADOW_OCEAN)
    ok = hx("#082028")

    # Small dark basalt rock anchor
    c.fill_ellipse(
        9.0,
        8.6,
        6.4,
        2.4,
        lambda x, y, nx, ny: sample_ramp(RAMP_BASALT, 0.40 - nx * 0.32 - ny * 0.24),
        ok,
    )

    # Grasping emerald-teal holdfast tendrils wrapping over basalt stone
    for tx, ty in [(4, 9), (5, 8), (6, 8), (7, 8), (11, 8), (12, 8), (13, 8), (14, 9), (8, 9), (10, 9)]:
        c.put(tx, ty, RAMP_KELP[1] if ty == 9 else RAMP_KELP[2], ok)

    # Three freshly trimmed hollow teal stalk stubs with bright pale-aqua cut cross-sections
    for sx, top_y in [(6, 4), (10, 5), (12, 6)]:
        for y in range(top_y + 1, 9):
            c.put(sx, y, RAMP_KELP[3], ok)
            c.put(sx + 1, y, RAMP_KELP[1], ok)
        c.put(sx, top_y, RAMP_KELP[5], ok)
        c.put(sx + 1, top_y, RAMP_KELP[4], ok)

    # Tiny cut seafoam frond shred resting on seabed
    c.put(15, 9, RAMP_KELP[4], skip_outline=True)
    c.put(2, 9, RAMP_KELP[3], skip_outline=True)

    c.apply_selective_outline(ok)
    return c.compose(), 0.5, round(base_y / 12.0, 4)


def build_ocean_basalt_1() -> Tuple[np.ndarray, float, float]:
    """22x16 — Dark slate-blue basalt rock with faint cyan mineral seam."""
    return _sculpt_boulder(
        22,
        16,
        base_y=13,
        rocks=[(10.8, 8.6, 8.2, 5.4, 1411)],
        ramp=RAMP_BASALT,
        outline=hx("#0a1620"),
        shadow_col=SHADOW_OCEAN,
        cyan_vein=True,
    )


def build_ocean_basalt_2() -> Tuple[np.ndarray, float, float]:
    """28x18 — Larger stepped deep-sea basalt outcrop with glowing cyan mineral seams."""
    return _sculpt_boulder(
        28,
        18,
        base_y=15,
        rocks=[
            (11.0, 9.2, 8.8, 6.2, 1422),
            (20.6, 11.4, 5.8, 4.2, 1433),
        ],
        ramp=RAMP_BASALT,
        outline=hx("#0a1620"),
        shadow_col=SHADOW_OCEAN,
        cyan_vein=True,
    )


# ============================================================================
# GROUP 3: AoE2 City Curtain Walls, Towers, Gatehouses & Aqueducts (12 sprites)
# ============================================================================

def _build_wall_h(ocean: bool) -> Tuple[np.ndarray, float, float]:
    """36x26 — Horizontal crenulated curtain wall (Limestone Land OR Basalt Ocean)."""
    c = PixelCanvas(36, 26)
    base_y = 22
    outline = hx("#0a1620") if ocean else hx("#2a2117")
    c.shadow_ellipse(18.0, 22.8, 16.5, 2.3, SHADOW_OCEAN if ocean else SHADOW_LAND)

    # Top parapet walk (y=6..9) and main front elevation wall (y=10..22)
    for x in range(2, 34):
        # Crenellations / armored battlements along y=3..6
        merlon = ((x - 2) % 8) < 5
        top_y = 3 if merlon else 6

        for y in range(top_y, 23):
            if y < 6:
                # Merlon face & sunlit top cap
                if y == top_y:
                    col = RAMP_BASALT[5] if ocean else RAMP_STONE[6]
                elif y == top_y + 1:
                    col = RAMP_BASALT[4] if ocean else RAMP_STONE[5]
                else:
                    col = (
                        RAMP_BASALT[3] if ocean else draw_ashlar_pixel(x, y, x, y, 4.0, RAMP_STONE, seed=31)
                    )
                # Right vertical edge of each merlon gets crisp shadow bevel
                if merlon and ((x - 2) % 8 == 4) and y > top_y:
                    col = RAMP_BASALT[1] if ocean else RAMP_STONE[2]
            elif y <= 8:
                # Walkway / cornice ledge
                if y == 6:
                    col = RAMP_BASALT[4] if ocean else RAMP_STONE[5]
                elif y == 7:
                    col = RAMP_CYAN_GLOW[2] if (ocean and x % 4 == 0) else (RAMP_BASALT[3] if ocean else RAMP_STONE[4])
                else:
                    # Underside lip of overhang casting 1px shadow line
                    col = RAMP_BASALT[1] if ocean else RAMP_STONE[1]
            elif y >= 21:
                # Battered ground plinth footing
                col = (
                    draw_basalt_wall_pixel(x, y, x, y - 9, 1.8, rib_period=8, rib_offset=4, v_min_rib=2, v_max_rib=10)
                    if ocean
                    else draw_ashlar_pixel(x, y, x, y, 2.3, RAMP_STONE, seed=35)
                )
            else:
                # Main stone/basalt wall shaft
                if ocean:
                    col = draw_basalt_wall_pixel(x, y, x, y - 9, 2.4, rib_period=8, rib_offset=4, v_min_rib=1, v_max_rib=11)
                else:
                    col = draw_ashlar_pixel(x, y, x, y - 9, 3.6, RAMP_STONE, seed=31, course_h=3, block_w=6)
            c.put(x, y, col, outline)

    c.apply_selective_outline(outline)
    return c.compose(), 0.5, round(base_y / 26.0, 4)


def _build_wall_diag(ocean: bool, nw_se: bool) -> Tuple[np.ndarray, float, float]:
    """
    34x28 — True 2:1 isometric diagonal curtain wall.
      - nw_se=False -> d1 (NE-SW): rises from bottom-left (x=3,y=24) to top-right (x=30,y=10)
      - nw_se=True  -> d2 (NW-SE): descends from top-left (x=3,y=10) to bottom-right (x=30,y=24)
    Shaded strictly from consistent NW sunlight (NOT a naive mirror flip!).
    """
    c = PixelCanvas(34, 28)
    outline = hx("#0a1620") if ocean else hx("#2a2117")
    sh_col = SHADOW_OCEAN if ocean else SHADOW_LAND

    # Draw subtle diagonal ground shadow along base
    for u in range(0, 29):
        x = 2 + u
        yb = int(round((11.5 + u * 0.5) if nw_se else (25.5 - u * 0.5)))
        for dy in (0, 1, 2):
            c.put_shadow(x + 1, yb + dy, sh_col)

    # Consistent NW sun:
    # For d1 (NE-SW): outward front face points SE -> shaded!
    # For d2 (NW-SE): outward front face points SW -> sunlit warm!
    face_stone_idx = 3.9 if nw_se else 2.5
    face_basalt_idx = 2.8 if nw_se else 1.7

    for u in range(0, 28):
        x = 3 + u
        # Ground baseline y along 2:1 slope
        yb = int(round((10.5 + u * 0.5) if nw_se else (24.0 - u * 0.5)))
        wall_h = 11
        y_cornice = yb - wall_h
        # Crenellation merlons stepping cleanly along diagonal
        merlon = (u % 8) < 5
        y_top = y_cornice - (4 if merlon else 2)

        for y in range(max(1, y_top), min(26, yb + 1)):
            v = y - y_cornice
            if y < y_cornice:
                # Top parapet & crenellations
                if y == y_top:
                    col = RAMP_BASALT[5] if ocean else RAMP_STONE[6]
                elif y == y_top + 1:
                    col = RAMP_BASALT[4] if ocean else RAMP_STONE[5]
                else:
                    col = (
                        RAMP_BASALT[3 if nw_se else 2]
                        if ocean
                        else RAMP_STONE[4 if nw_se else 3]
                    )
                if merlon and (u % 8 == 4) and y > y_top:
                    col = RAMP_BASALT[1] if ocean else RAMP_STONE[1]
            elif v == 0:
                # Cornice bevel
                col = RAMP_BASALT[4] if ocean else RAMP_STONE[5]
            elif v == 1:
                col = RAMP_BASALT[1] if ocean else RAMP_STONE[1]
            elif y >= yb - 1:
                # Stone plinth footing
                col = RAMP_BASALT[1] if ocean else RAMP_STONE[2 if nw_se else 1]
            else:
                if ocean:
                    col = draw_basalt_wall_pixel(
                        x, y, u, v, face_basalt_idx, rib_period=8, rib_offset=3, v_min_rib=2, v_max_rib=9, seed=83 if nw_se else 89
                    )
                else:
                    col = draw_ashlar_pixel(
                        x, y, u, v, face_stone_idx, RAMP_STONE, seed=43 if nw_se else 47, course_h=3, block_w=6
                    )
            c.put(x, y, col, outline)

    c.apply_selective_outline(outline)
    # Center baseline sits at u=14 -> y ≈ 17.5 -> anchorY = 0.78 keeps walls anchored nicely on iso grid
    return c.compose(), 0.5, 0.78


def build_wall_stone_h() -> Tuple[np.ndarray, float, float]:
    return _build_wall_h(ocean=False)


def build_wall_stone_d1() -> Tuple[np.ndarray, float, float]:
    return _build_wall_diag(ocean=False, nw_se=False)


def build_wall_stone_d2() -> Tuple[np.ndarray, float, float]:
    return _build_wall_diag(ocean=False, nw_se=True)


def build_wall_ocean_h() -> Tuple[np.ndarray, float, float]:
    return _build_wall_h(ocean=True)


def build_wall_ocean_d1() -> Tuple[np.ndarray, float, float]:
    return _build_wall_diag(ocean=True, nw_se=False)


def build_wall_ocean_d2() -> Tuple[np.ndarray, float, float]:
    return _build_wall_diag(ocean=True, nw_se=True)


def build_wall_tower_land() -> Tuple[np.ndarray, float, float]:
    """30x46 — Square fortified AoE2 stone bastion tower with battlements & terracotta roof."""
    c = PixelCanvas(30, 46)
    base_y = 41
    cx = 15
    outline = hx("#281f15")
    c.shadow_ellipse(16.2, 41.2, 11.2, 4.4, SHADOW_LAND)

    # 2:1 isometric square tower shaft:
    # Center corner at x=15, left edge x=6 (dx=9 -> dy=4.5), right edge x=24 (dx=9 -> dy=4.5)
    # Lower battered plinth (y=36..41), main shaft (y=17..35), overhanging battlements (y=12..17)
    for dx in range(-9, 10):
        x = cx + dx
        adx = abs(dx)
        is_left = dx <= 0
        # Bottom isometric V-edge
        yb = base_y - (adx // 2)
        y_plinth = yb - 4
        y_batt = 17 - (adx // 2)

        for y in range(y_batt, yb + 1):
            v = y - y_batt
            if y >= y_plinth:
                # Flared stone base plinth
                base_idx = 3.8 if is_left else 2.2
                col = draw_ashlar_pixel(x, y, adx, v, base_idx, RAMP_STONE, seed=55, course_h=3, block_w=5)
            else:
                base_idx = 4.2 if is_left else 2.6
                col = draw_ashlar_pixel(x, y, adx, v, base_idx, RAMP_STONE, seed=51, course_h=3, block_w=5)
            if dx == 0:
                col = RAMP_STONE[5] if (y % 3 != 0) else RAMP_STONE[3]
            c.put(x, y, col, outline)

    # Narrow dark recessed medieval arrow slits on both visible faces
    for sy in (22, 23, 24, 25, 30, 31, 32):
        c.put(10, sy, RAMP_STONE[0], outline)
        c.put(20, sy, RAMP_STONE[0], outline)
    # Highlight sill on arrow slits
    c.put(10, 26, RAMP_STONE[5], outline)
    c.put(20, 26, RAMP_STONE[3], outline)

    # Overhanging machicolation & crenellated battlement crown (width dx=-10..10)
    for dx in range(-10, 11):
        x = cx + dx
        adx = abs(dx)
        is_left = dx <= 0
        yb_cor = 18 - (adx // 2)
        # Merlons at corners and mid-face
        merlon = (adx in (0, 1, 4, 5, 6, 9, 10))
        y_top = yb_cor - (6 if merlon else 4)
        for y in range(y_top, yb_cor + 1):
            if y == yb_cor:
                # Corbel brackets under overhang
                col = RAMP_STONE[1] if (adx % 2 == 0) else RAMP_STONE[3 if is_left else 2]
            elif y == y_top:
                col = RAMP_STONE[6 if is_left else 5]
            elif y == y_top + 1:
                col = RAMP_STONE[5 if is_left else 4]
            else:
                col = RAMP_STONE[4 if is_left else 2]
            if dx == 0 and y > y_top:
                col = RAMP_STONE[5]
            c.put(x, y, col, outline)

    # Warm AoE2 terracotta pyramidal tiled roof cap rising from inside battlements (y=3..13)
    roof_apex_y = 3
    for y in range(roof_apex_y, 14):
        t = (y - roof_apex_y) / 10.0
        half_w = int(round(1.0 + 7.2 * t))
        for dx in range(-half_w, half_w + 1):
            x = cx + dx
            # Isometric hip bevel at bottom of roof
            if y > 13 - (abs(dx) // 2):
                continue
            is_left = dx <= 0
            tile_row = (y % 2 == 0)
            if dx == 0:
                col = RAMP_TERRACOTTA[4] if tile_row else RAMP_TERRACOTTA[3]
            elif is_left:
                col = RAMP_TERRACOTTA[4 if (tile_row and (x + y) % 2 == 0) else 3]
            else:
                col = RAMP_TERRACOTTA[2 if tile_row else 1]
            c.put(x, y, col, hx("#36150c"))

    # Tiny warm golden finial spire atop roof
    c.put(cx, 2, hx("#f5cf58"), hx("#36150c"))
    c.put(cx, 1, hx("#ffe88a"), hx("#36150c"))

    c.apply_selective_outline(outline)
    return c.compose(), 0.5, round(base_y / 46.0, 4)


def build_wall_tower_ocean() -> Tuple[np.ndarray, float, float]:
    """30x46 — Deep-sea dark basalt sonar watchtower with glowing cyan beacon dome."""
    c = PixelCanvas(30, 46)
    base_y = 41
    cx = 15
    outline = hx("#08141e")
    c.shadow_ellipse(16.0, 41.2, 11.4, 4.4, SHADOW_OCEAN)

    # Flared dark basalt pressure tower body in crisp 2:1 iso
    for dx in range(-9, 10):
        x = cx + dx
        adx = abs(dx)
        is_left = dx <= 0
        yb = base_y - (adx // 2)
        y_batt = 17 - (adx // 2)
        for y in range(y_batt, yb + 1):
            v = y - y_batt
            base_idx = 3.2 if is_left else 1.8
            if y >= yb - 4:
                base_idx -= 0.3
            col = draw_basalt_wall_pixel(x, y, adx, v, base_idx, rib_period=5, rib_offset=0, v_min_rib=3, v_max_rib=18, seed=171)
            if dx == 0 and (v % 4 != 0):
                col = RAMP_CYAN_GLOW[3] if (v >= 3 and v <= 18) else RAMP_BASALT[5]
            c.put(x, y, col, outline)

    # Glowing cyan observation deck slits
    for sy in (22, 23):
        for sx in (9, 10, 11, 19, 20, 21):
            c.put(sx, sy, RAMP_CYAN_GLOW[4] if sx in (10, 20) else RAMP_CYAN_GLOW[2], outline)

    # Armored observation gallery ring (dx=-10..10)
    for dx in range(-10, 11):
        x = cx + dx
        adx = abs(dx)
        is_left = dx <= 0
        yb_cor = 18 - (adx // 2)
        fin = (adx in (0, 5, 10))
        y_top = yb_cor - (5 if fin else 3)
        for y in range(y_top, yb_cor + 1):
            if y == yb_cor:
                col = RAMP_BASALT[0]
            elif y == y_top:
                col = RAMP_CYAN_GLOW[3] if fin else RAMP_BASALT[5 if is_left else 4]
            elif y == y_top + 1 and not fin and (adx % 3 == 1):
                col = RAMP_CYAN_GLOW[2]
            else:
                col = RAMP_BASALT[3 if is_left else 1]
            c.put(x, y, col, outline)

    # Luminous acoustic sonar crystal dome & metal ribs (y=3..13)
    def dome_col(x: int, y: int, nx: float, ny: float) -> RGB:
        # Vertical basalt cage ribs on dome
        if abs(nx) > 0.78 or abs(nx) < 0.14:
            return RAMP_BASALT[4] if nx < 0 else RAMP_BASALT[2]
        # Glowing cyan bioluminescent crystal interior
        d = math.hypot(nx + 0.25, ny + 0.25)
        return sample_ramp(RAMP_CYAN_GLOW, 1.0 - d * 0.78)

    c.fill_ellipse(cx, 10.2, 6.2, 5.4, dome_col, outline)
    # Acoustic spire antenna needle on top
    for y in range(2, 6):
        c.put(cx, y, RAMP_CYAN_GLOW[4] if y <= 3 else RAMP_BASALT[4], outline)
    c.put(cx - 1, 4, RAMP_CYAN_GLOW[2], skip_outline=True)
    c.put(cx + 1, 4, RAMP_CYAN_GLOW[2], skip_outline=True)

    c.apply_selective_outline(outline)
    return c.compose(), 0.5, round(base_y / 46.0, 4)


def build_wall_gate_land() -> Tuple[np.ndarray, float, float]:
    """52x48 — Monumental AoE2 arched stone city gatehouse with twin turrets, iron portcullis & gold banner."""
    c = PixelCanvas(52, 48)
    base_y = 43
    outline = hx("#281f15")
    c.shadow_ellipse(26.5, 43.2, 23.0, 4.2, SHADOW_LAND)

    # 1) Central gatehouse bridge & arched portal (x=14..37, y=15..42)
    for x in range(14, 38):
        merlon = ((x - 14) % 6) < 4
        y_top = 14 if merlon else 16
        for y in range(y_top, 43):
            if y < 17:
                col = RAMP_STONE[6] if y == y_top else RAMP_STONE[4]
                if merlon and ((x - 14) % 6 == 3) and y > y_top:
                    col = RAMP_STONE[2]
            elif y == 17:
                col = RAMP_STONE[5]
            elif y == 18:
                col = RAMP_STONE[1]
            else:
                col = draw_ashlar_pixel(x, y, x, y, 3.6, RAMP_STONE, seed=61, course_h=3, block_w=5)
            c.put(x, y, col, outline)

    # 2) Recessed semicircular stone archway + voussoir ring + iron portcullis (center x=25.5, arch spring y=32, r=7.5)
    arch_cx = 25.5
    arch_cy = 32.0
    arch_r = 7.2
    for y in range(22, 43):
        for x in range(16, 36):
            dx = x - arch_cx
            dy = y - arch_cy
            dist = math.hypot(dx, dy) if y <= arch_cy else abs(dx)
            if dist <= arch_r:
                # Deep dark gateway passage
                col = hx("#1e1812") if dist < arch_r - 1.5 else hx("#33291f")
                # Wrought-iron portcullis grille across upper 60% of gateway
                if y <= 35:
                    is_vbar = ((x - 19) % 3 == 0)
                    is_hbar = (y in (26, 29, 32, 34))
                    if is_vbar or is_hbar:
                        col = RAMP_IRON[2] if (dx < 0) else RAMP_IRON[1]
                    if y == 35 and is_vbar:
                        col = RAMP_IRON[3]  # spiked tips
                c.put(x, y, col, outline)
            elif dist <= arch_r + 2.3 and y <= arch_cy + 1:
                # Crisp radiating limestone voussoir arch stones
                ang = math.atan2(dy, dx)
                stone_idx = int(round(ang * 4.5))
                v_col = RAMP_STONE[5 if dx < 0 else 4] if (stone_idx % 2 == 0) else RAMP_STONE[3]
                if abs(dx) < 1.3 and y < arch_cy - arch_r + 1:
                    v_col = RAMP_STONE[6]  # keystone highlight
                c.put(x, y, v_col, outline)

    # 3) Regal warm gold & crimson heraldic war banner draped over keystone (x=23..28, y=19..25)
    for y in range(19, 26):
        for x in range(23, 29):
            if y == 25 and x in (23, 28):
                continue
            if y == 19:
                col = hx("#f5d05a")  # gold crossbar
            elif x in (23, 28) or y == 24:
                col = hx("#e8b63a")  # gold border trim
            elif x in (25, 26) and y in (21, 22):
                col = hx("#ffe47a")  # central gold star crest
            else:
                col = hx("#ba2e34") if x < 26 else hx("#911e26")
            c.put(x, y, col, outline)

    # 4) Twin flanking fortified stone turrets (left center x=9, right center x=42)
    for t_idx, tcx in enumerate((9, 42)):
        for dx in range(-7, 8):
            x = tcx + dx
            adx = abs(dx)
            is_left = dx <= 0
            yb = base_y - (adx // 2) + 1
            y_batt = 14 - (adx // 2)
            for y in range(y_batt, yb + 1):
                base_idx = (4.2 if is_left else 2.5) + (0.2 if t_idx == 0 else -0.15)
                col = draw_ashlar_pixel(x, y, adx, y, base_idx, RAMP_STONE, seed=65 + t_idx * 7, course_h=3, block_w=5)
                if dx == 0:
                    col = RAMP_STONE[5]
                c.put(x, y, col, outline)

        # Turret arrow slits
        for sy in (22, 23, 24, 31, 32, 33):
            c.put(tcx - 3, sy, RAMP_STONE[0], outline)
            c.put(tcx + 3, sy, RAMP_STONE[0], outline)

        # Overhanging turret battlements
        for dx in range(-8, 9):
            x = tcx + dx
            adx = abs(dx)
            is_left = dx <= 0
            yb_c = 15 - (adx // 2)
            merlon = (adx in (0, 1, 4, 5, 8))
            y_top = yb_c - (5 if merlon else 3)
            for y in range(y_top, yb_c + 1):
                if y == yb_c:
                    col = RAMP_STONE[1]
                elif y == y_top:
                    col = RAMP_STONE[6 if is_left else 5]
                else:
                    col = RAMP_STONE[4 if is_left else 2]
                c.put(x, y, col, outline)

        # Terracotta pyramid roof cap on each turret (y=3..11)
        for y in range(3, 12):
            t = (y - 3) / 8.0
            hw = int(round(0.8 + 5.8 * t))
            for dx in range(-hw, hw + 1):
                if y > 11 - (abs(dx) // 2):
                    continue
                is_left = dx <= 0
                col = RAMP_TERRACOTTA[4 if (is_left and y % 2 == 0) else (3 if is_left else (2 if y % 2 == 0 else 1))]
                c.put(tcx + dx, y, col, hx("#36150c"))
        c.put(tcx, 2, hx("#f5cf58"), hx("#36150c"))

    c.apply_selective_outline(outline)
    return c.compose(), 0.5, round(base_y / 48.0, 4)


def build_wall_gate_ocean() -> Tuple[np.ndarray, float, float]:
    """52x48 — Monumental deep-sea basalt arched tidal lock gate with glowing cyan lock bars."""
    c = PixelCanvas(52, 48)
    base_y = 43
    outline = hx("#08141e")
    c.shadow_ellipse(26.2, 43.2, 23.0, 4.2, SHADOW_OCEAN)

    # 1) Central basalt tidal lock bridge (x=14..37, y=14..42)
    for x in range(14, 38):
        crest = ((x - 14) % 6) < 4
        y_top = 14 if crest else 16
        for y in range(y_top, 43):
            if y == y_top:
                col = RAMP_BASALT[5]
            elif y == y_top + 1:
                col = RAMP_CYAN_GLOW[2] if (crest and (x - 14) % 6 in (1, 2)) else RAMP_BASALT[4]
            elif y == 18:
                col = RAMP_BASALT[0]
            else:
                col = draw_basalt_wall_pixel(x, y, x, y - 16, 2.5, rib_period=6, rib_offset=2, v_min_rib=2, v_max_rib=22, seed=181)
            c.put(x, y, col, outline)

    # 2) Pressurized circular/arched subsea tidal lock portal
    arch_cx = 25.5
    arch_cy = 32.0
    arch_r = 7.4
    for y in range(22, 43):
        for x in range(16, 36):
            dx = x - arch_cx
            dy = y - arch_cy
            dist = math.hypot(dx, dy) if y <= arch_cy else abs(dx)
            if dist <= arch_r:
                # Deep abyssal lock tunnel
                col = hx("#071a26") if dist < arch_r - 1.5 else hx("#0f2e3f")
                # Glowing cyan energy lock bars & horizontal pressure ribs
                if y <= 36:
                    if y in (27, 31, 35) or abs(dx) < 0.8:
                        col = RAMP_CYAN_GLOW[3] if (y == 31 or abs(dx) < 0.8) else RAMP_CYAN_GLOW[1]
                    elif (abs(dx) > 3.2 and abs(dx) < 4.4) and y <= 35:
                        col = RAMP_CYAN_GLOW[1]
                c.put(x, y, col, outline)
            elif dist <= arch_r + 2.4 and y <= arch_cy + 1:
                # Sculpted basalt lock arch ring with luminous cyan keystone seal
                if abs(dx) < 1.8 and y < arch_cy - arch_r + 1.5:
                    col = RAMP_CYAN_GLOW[4] if y == 23 else RAMP_CYAN_GLOW[3]
                else:
                    col = RAMP_BASALT[4 if dx < 0 else 2] if (int(round(math.atan2(dy, dx) * 4)) % 2 == 0) else RAMP_BASALT[3 if dx < 0 else 1]
                c.put(x, y, col, outline)

    # Glowing tidal emblem medallion above keystone
    for y in range(19, 24):
        for x in range(23, 29):
            d = math.hypot(x - 25.5, y - 21.0)
            if d <= 2.4:
                col = RAMP_CYAN_GLOW[4] if d < 1.1 else (RAMP_CYAN_GLOW[2] if d < 1.9 else RAMP_BASALT[5])
                c.put(x, y, col, outline)

    # 3) Twin flanking armored basalt lock pylons (x=9, x=42)
    for t_idx, tcx in enumerate((9, 42)):
        for dx in range(-7, 8):
            x = tcx + dx
            adx = abs(dx)
            is_left = dx <= 0
            yb = base_y - (adx // 2) + 1
            y_batt = 14 - (adx // 2)
            for y in range(y_batt, yb + 1):
                base_idx = 3.1 if is_left else 1.7
                col = draw_basalt_wall_pixel(x, y, adx, y - 14, base_idx, rib_period=4, rib_offset=0, v_min_rib=3, v_max_rib=24, seed=185 + t_idx)
                if dx == 0 and 16 <= y <= 37:
                    col = RAMP_CYAN_GLOW[3] if y % 3 != 0 else RAMP_CYAN_GLOW[2]
                c.put(x, y, col, outline)

        # Overhanging armored turret collar
        for dx in range(-8, 9):
            x = tcx + dx
            adx = abs(dx)
            is_left = dx <= 0
            yb_c = 15 - (adx // 2)
            y_top = yb_c - (4 if adx in (0, 4, 8) else 3)
            for y in range(y_top, yb_c + 1):
                col = RAMP_BASALT[5 if is_left else 3] if y == y_top else RAMP_BASALT[2 if is_left else 1]
                c.put(x, y, col, outline)

        # Glowing cyan beacon dome cap on each pylon
        c.fill_ellipse(
            tcx,
            9.5,
            4.8,
            4.2,
            lambda x, y, nx, ny: RAMP_BASALT[4]
            if abs(nx) > 0.78
            else sample_ramp(RAMP_CYAN_GLOW, 1.0 - math.hypot(nx + 0.25, ny + 0.25) * 0.8),
            outline,
        )
        c.put(tcx, 4, RAMP_CYAN_GLOW[4], outline)
        c.put(tcx, 3, RAMP_CYAN_GLOW[3], outline)

    c.apply_selective_outline(outline)
    return c.compose(), 0.5, round(base_y / 48.0, 4)


def _build_aqueduct(ocean: bool) -> Tuple[np.ndarray, float, float]:
    """42x32 — Multi-arch Roman limestone aqueduct / Deep-sea pressurized hydrothermal conduit bridge."""
    c = PixelCanvas(42, 32)
    base_y = 28
    outline = hx("#08141e") if ocean else hx("#2a2117")
    sh = SHADOW_OCEAN if ocean else SHADOW_LAND

    # Three distinct ground contact shadows under the 4 piers
    for px in (5, 16, 27, 37):
        c.shadow_ellipse(px + 0.5, 28.4, 3.6, 1.8, sh)

    # 1) Sparkling water / glowing hydrothermal channel running along the top (y=4..7, x=2..39)
    for x in range(2, 40):
        # Back parapet wall rim (y=2..4)
        c.put(x, 2, RAMP_BASALT[5] if ocean else RAMP_STONE[6], outline)
        c.put(x, 3, RAMP_BASALT[3] if ocean else RAMP_STONE[4], outline)
        # Water / hydrothermal conduit trough (y=4..6)
        for y in range(4, 7):
            wave = math.sin(x * 0.55 + y * 1.4)
            if ocean:
                col = RAMP_CYAN_GLOW[4] if (y == 4 and wave > 0.35) else (RAMP_CYAN_GLOW[3] if y == 5 else RAMP_CYAN_GLOW[2])
            else:
                col = RAMP_WATER[4] if (y == 4 and wave > 0.52) else (RAMP_WATER[3] if y == 4 else (RAMP_WATER[2] if y == 5 else RAMP_WATER[1]))
            c.put(x, y, col, outline)
        # Front parapet coping wall (y=7..9)
        c.put(x, 7, RAMP_BASALT[5] if ocean else RAMP_STONE[6], outline)
        c.put(x, 8, RAMP_BASALT[3] if ocean else RAMP_STONE[4], outline)
        c.put(x, 9, RAMP_BASALT[1] if ocean else RAMP_STONE[2], outline)

    # 2) Upper spandrel masonry + 3 semicircular arches + 4 solid stone/basalt piers (y=10..28)
    arch_centers = (10.5, 21.0, 31.5)
    arch_r = 3.8
    arch_spring_y = 17.5

    for x in range(2, 40):
        for y in range(10, 29):
            # Carve the 3 semicircular arch openings
            in_opening = False
            on_arch_rim = False
            inner_shadow = False
            for acx in arch_centers:
                dx = x - acx
                dy = y - arch_spring_y
                dist = math.hypot(dx, dy) if y <= arch_spring_y else abs(dx)
                if dist < arch_r:
                    # Leave 1px deep 3D recessed inner barrel-vault on upper-left of each arch!
                    if y < arch_spring_y + 1 and dx < -0.5 and dist >= arch_r - 1.4:
                        inner_shadow = True
                    else:
                        in_opening = True
                    break
                if dist <= arch_r + 1.5 and y <= arch_spring_y + 1:
                    on_arch_rim = True

            if in_opening:
                continue

            if inner_shadow:
                col = RAMP_BASALT[0] if ocean else RAMP_STONE[0]
            elif on_arch_rim:
                # Voussoir / pressurized arch ring
                if ocean:
                    col = RAMP_CYAN_GLOW[2] if (y == 13 and any(abs(x - ac) < 1.2 for ac in arch_centers)) else RAMP_BASALT[4]
                else:
                    col = RAMP_STONE[5] if ((x + y) % 2 == 0) else RAMP_STONE[4]
            elif y >= 27:
                # Flared pier plinth footing
                col = RAMP_BASALT[2] if ocean else RAMP_STONE[3]
            else:
                if ocean:
                    col = draw_basalt_wall_pixel(x, y, x, y - 10, 2.4, rib_period=10, rib_offset=5, v_min_rib=2, v_max_rib=15, seed=191)
                else:
                    col = draw_ashlar_pixel(x, y, x, y - 10, 3.6, RAMP_STONE, seed=91, course_h=3, block_w=5)
            c.put(x, y, col, outline)

    # Extra ocean pressure clamp rings on the upper channel
    if ocean:
        for cx_clamp in (5, 16, 27, 37):
            for y in range(3, 9):
                c.put(cx_clamp, y, RAMP_BASALT[5] if y <= 5 else RAMP_BASALT[2], outline)

    c.apply_selective_outline(outline)
    return c.compose(), 0.5, round(base_y / 32.0, 4)


def build_aqueduct_seg_land() -> Tuple[np.ndarray, float, float]:
    return _build_aqueduct(ocean=False)


def build_aqueduct_seg_ocean() -> Tuple[np.ndarray, float, float]:
    return _build_aqueduct(ocean=True)


# ============================================================================
# GROUP 4: Layer 1 Continent Miniature Cities, Ports, Banners & Day-1 Hearths
# ============================================================================

def _draw_mini_hut(c: PixelCanvas, cx: int, by: int, w: int, h: int, outline: RGB) -> None:
    """Tiny AoE2 Stone Age conical thatch hut."""
    hw = w // 2
    for y in range(by - h, by + 1):
        t = (y - (by - h)) / max(1.0, float(h))
        if t < 0.62:
            # Conical straw roof
            rw = max(0, int(round(hw * (t / 0.62))))
            for x in range(cx - rw, cx + rw + 1):
                col = RAMP_THATCH[4 if x < cx else (3 if x == cx else 2)]
                c.put(x, y, col, outline)
        else:
            # Wattle wall
            rw = max(1, hw - 1)
            for x in range(cx - rw, cx + rw + 1):
                col = RAMP_STONE[4 if x < cx else 2]
                c.put(x, y, col, outline)
    # Dark miniature doorway
    c.put(cx, by, hx("#241810"), outline)
    c.put(cx, by - 1, hx("#241810"), outline)


def _draw_mini_house(c: PixelCanvas, x0: int, y0: int, w: int, h: int, outline: RGB, roof_ramp: Sequence[RGB] = RAMP_TERRACOTTA) -> None:
    """Tiny sunlit limestone & terracotta-roofed AoE2 house for miniature continent cities."""
    mid = x0 + w // 2
    roof_h = max(2, h // 2)
    for y in range(y0, y0 + h):
        if y < y0 + roof_h:
            t = (y - y0) / max(1.0, float(roof_h - 1))
            pad = int(round((1.0 - t) * (w * 0.28)))
            for x in range(x0 + pad, x0 + w - pad):
                col = roof_ramp[4 if x < mid else (3 if x == mid else 2)]
                c.put(x, y, col, outline)
        else:
            for x in range(x0, x0 + w):
                col = RAMP_STONE[5 if x < mid else 3]
                c.put(x, y, col, outline)


def _draw_mini_wall_ring(
    c: PixelCanvas,
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    wall_h: int,
    ocean: bool,
    outline: RGB,
    front_half: bool,
) -> None:
    """Draws back or front half of an isometric elliptical city curtain wall ring."""
    for x in range(max(2, int(cx - rx - 1)), min(c.w - 3, int(cx + rx + 1)) + 1):
        nx = (x - cx) / rx
        if abs(nx) > 1.0:
            continue
        dy_ell = ry * math.sqrt(max(0.0, 1.0 - nx * nx))
        yb = int(round(cy + (dy_ell if front_half else -dy_ell)))
        merlon = (x % 3 != 0)
        h_here = wall_h + (1 if merlon else 0)
        for y in range(yb - h_here, yb + 1):
            if y < 1 or y >= c.h - 1:
                continue
            if y == yb - h_here:
                col = RAMP_BASALT[5] if ocean else RAMP_STONE[6]
            elif y == yb - h_here + 1:
                col = RAMP_CYAN_GLOW[2] if (ocean and x % 5 == 0) else (RAMP_BASALT[4] if ocean else RAMP_STONE[5])
            else:
                if ocean:
                    col = RAMP_BASALT[3 if nx < 0 else 1]
                else:
                    col = RAMP_STONE[4 if nx < 0.1 else 2]
            c.put(x, y, col, outline)


def build_map_city_stone() -> Tuple[np.ndarray, float, float]:
    """34x26 — Miniature Stone Age palisade village with thatched huts, hearth & smoke wisp."""
    c = PixelCanvas(34, 26)
    base_y = 22
    outline = hx("#261b12")
    c.shadow_ellipse(17.5, 20.5, 13.8, 4.6, SHADOW_LAND)

    c.fill_ellipse(17.0, 18.2, 12.2, 4.8, lambda x, y, nx, ny: hx("#b59862") if nx < 0.2 else hx("#9c7f4d"), outline)

    for x in range(5, 30, 2):
        nx = (x - 17.0) / 12.2
        if abs(nx) <= 0.98:
            yb = int(round(18.2 - 4.8 * math.sqrt(max(0.0, 1.0 - nx * nx))))
            for y in range(yb - 4, yb + 1):
                c.put(x, y, RAMP_BARK[3 if y == yb - 4 else (2 if x < 17 else 1)], outline)
                if x + 1 <= 29:
                    c.put(x + 1, y + 1, RAMP_BARK[1], outline)

    _draw_mini_hut(c, 11, 17, 7, 6, outline)
    _draw_mini_hut(c, 22, 16, 7, 6, outline)
    _draw_mini_hut(c, 17, 14, 9, 8, outline)

    # Central glowing hearth fire + soft curling chimney smoke pixel above roof
    c.put(17, 18, hx("#ffdd55"), outline)
    c.put(16, 19, hx("#eb6a24"), outline)
    c.put(18, 19, hx("#eb6a24"), outline)
    c.put(17, 4, hx("#ded9cc"), skip_outline=True)
    c.put(18, 3, hx("#c8c3b6"), skip_outline=True)

    for x in range(5, 30, 2):
        if 15 <= x <= 19:
            continue
        nx = (x - 17.0) / 12.2
        if abs(nx) <= 0.98:
            yb = int(round(18.2 + 4.8 * math.sqrt(max(0.0, 1.0 - nx * nx))))
            for y in range(yb - 3, yb + 1):
                c.put(x, y, RAMP_BARK[3 if y == yb - 3 else (2 if x < 17 else 1)], outline)

    c.apply_selective_outline(outline)
    return c.compose(), 0.5, round(base_y / 26.0, 4)


def build_map_city_bronze() -> Tuple[np.ndarray, float, float]:
    """42x32 — Miniature Bronze Age walled town with stepped ziggurat citadel & corner towers."""
    c = PixelCanvas(42, 32)
    base_y = 28
    outline = hx("#281f15")
    c.shadow_ellipse(21.5, 25.4, 17.5, 5.6, SHADOW_LAND)

    c.fill_ellipse(21.0, 22.8, 15.8, 5.8, lambda x, y, nx, ny: RAMP_STONE[4] if nx < 0.2 else RAMP_STONE[3], outline)
    _draw_mini_wall_ring(c, 21.0, 22.8, 15.8, 5.8, wall_h=4, ocean=False, outline=outline, front_half=False)

    _draw_mini_house(c, 9, 17, 6, 5, outline)
    _draw_mini_house(c, 27, 17, 6, 5, outline)

    # Stepped Bronze Age citadel / temple ziggurat with crisp warm terracotta/bronze tier bands
    for y in range(15, 22):
        for x in range(15, 28):
            if y == 15:
                col = RAMP_STONE[6]
            elif y == 16:
                col = RAMP_TERRACOTTA[3 if x < 21 else 1]  # crisp terracotta frieze band
            else:
                col = RAMP_STONE[5 if x < 21 else 2]
            c.put(x, y, col, outline)
    for y in range(11, 16):
        for x in range(17, 26):
            if y == 11:
                col = RAMP_STONE[6]
            elif y == 12:
                col = RAMP_TERRACOTTA[4 if x < 21 else 2]
            else:
                col = RAMP_STONE[4 if x < 21 else 2]
            c.put(x, y, col, outline)
    for y in range(7, 12):
        for x in range(19, 24):
            col = hx("#fae078") if y == 7 else (RAMP_TERRACOTTA[4 if x < 21 else 2] if y <= 9 else RAMP_STONE[5 if x < 21 else 2])
            c.put(x, y, col, outline)
    # Recessed bronze sanctuary doorway & stepped stairway
    c.put(21, 10, hx("#281d14"), outline)
    for y in range(13, 22):
        c.put(21, y, RAMP_STONE[6 if y % 2 == 0 else 1], outline)

    _draw_mini_wall_ring(c, 21.0, 22.8, 15.8, 5.8, wall_h=4, ocean=False, outline=outline, front_half=True)
    for tx, ty in [(7, 23), (35, 23), (12, 26), (30, 26)]:
        for y in range(ty - 7, ty + 1):
            for x in range(tx - 2, tx + 3):
                col = RAMP_TERRACOTTA[3 if x <= tx else 1] if y <= ty - 6 else RAMP_STONE[5 if x <= tx else 3]
                c.put(x, y, col, outline)
    for y in range(23, 29):
        for x in range(19, 24):
            col = hx("#221912") if (20 <= x <= 22 and y >= 26) else RAMP_STONE[5 if x <= 21 else 3]
            c.put(x, y, col, outline)

    c.apply_selective_outline(outline)
    return c.compose(), 0.5, round(base_y / 32.0, 4)


def build_map_city_iron() -> Tuple[np.ndarray, float, float]:
    """50x38 — Miniature Iron Age imperial walled metropolis with grand palace & spires."""
    c = PixelCanvas(50, 38)
    base_y = 33
    outline = hx("#261d14")
    c.shadow_ellipse(25.5, 30.5, 21.8, 6.8, SHADOW_LAND)

    c.fill_ellipse(25.0, 27.5, 20.0, 7.0, lambda x, y, nx, ny: RAMP_STONE[5] if nx < 0.2 else RAMP_STONE[4], outline)
    _draw_mini_wall_ring(c, 25.0, 27.5, 20.0, 7.0, wall_h=5, ocean=False, outline=outline, front_half=False)
    for tx, ty in [(13, 21), (37, 21)]:
        for y in range(ty - 8, ty + 1):
            for x in range(tx - 2, tx + 3):
                col = RAMP_TERRACOTTA[3 if x <= tx else 1] if y <= ty - 6 else RAMP_STONE[5 if x <= tx else 3]
                c.put(x, y, col, outline)

    _draw_mini_house(c, 9, 21, 6, 5, outline)
    _draw_mini_house(c, 13, 24, 6, 5, outline)
    _draw_mini_house(c, 35, 21, 6, 5, outline)
    _draw_mini_house(c, 31, 24, 6, 5, outline)

    for y in range(16, 26):
        for x in range(18, 33):
            col = draw_ashlar_pixel(x, y, x, y, 4.8 if x < 25 else 3.2, RAMP_STONE, seed=310, course_h=3, block_w=4)
            c.put(x, y, col, outline)
    for wx in (20, 23, 27, 30):
        c.put(wx, 19, RAMP_STONE[0], outline)
        c.put(wx, 20, RAMP_STONE[0], outline)
    c.fill_ellipse(
        25.0,
        15.5,
        5.5,
        5.8,
        lambda x, y, nx, ny: hx("#fae078")
        if (nx < -0.2 and ny < -0.2)
        else sample_ramp(RAMP_TERRACOTTA, 0.58 - nx * 0.44 - ny * 0.32),
        outline,
    )
    for y in range(5, 10):
        c.put(25, y, hx("#fae078") if y <= 6 else hx("#e0a632"), outline)
    for sx in (18, 32):
        for y in range(10, 24):
            for dx in (-1, 0, 1):
                col = RAMP_TERRACOTTA[4 if dx <= 0 else 2] if y <= 12 else RAMP_STONE[5 if dx <= 0 else 3]
                c.put(sx + dx, y, col, outline)
        c.put(sx, 9, hx("#f5cf58"), outline)

    _draw_mini_wall_ring(c, 25.0, 27.5, 20.0, 7.0, wall_h=5, ocean=False, outline=outline, front_half=True)
    for tx, ty in [(6, 28), (44, 28), (14, 32), (36, 32)]:
        for y in range(ty - 8, ty + 1):
            for x in range(tx - 2, tx + 3):
                col = RAMP_TERRACOTTA[4 if x <= tx else 2] if y <= ty - 6 else RAMP_STONE[5 if x <= tx else 3]
                c.put(x, y, col, outline)
        c.put(tx, ty - 3, RAMP_STONE[0], outline)
    for y in range(27, 35):
        for x in range(22, 29):
            if 24 <= x <= 26 and y >= 31:
                col = hx("#221912")
            elif y == 27:
                col = RAMP_STONE[6]
            elif y == 29 and x == 25:
                col = hx("#e8b63a")
            else:
                col = RAMP_STONE[5 if x <= 25 else 3]
            c.put(x, y, col, outline)

    c.apply_selective_outline(outline)
    return c.compose(), 0.5, round(base_y / 38.0, 4)


def _draw_mini_ocean_dome(c: PixelCanvas, cx: int, by: int, rx: float, ry: float, outline: RGB, glow: bool = False) -> None:
    """Miniature ribbed subsea dome shelter (100% aquatic!)."""
    for y in range(int(by - ry - 1), by + 1):
        for x in range(int(cx - rx - 1), int(cx + rx + 1) + 1):
            nx = (x - cx) / max(0.5, rx)
            ny = (y - by) / max(0.5, ry)
            if nx * nx + ny * ny <= 1.0:
                if glow:
                    col = RAMP_BASALT[4] if abs(nx) > 0.78 else sample_ramp(RAMP_CYAN_GLOW, 0.85 - math.hypot(nx + 0.25, ny + 0.45) * 0.65)
                else:
                    col = sample_ramp(RAMP_SHELL_PEARL, 0.55 - nx * 0.42 - ny * 0.32)
                c.put(x, y, col, outline)


def build_map_city_ocean_1() -> Tuple[np.ndarray, float, float]:
    """34x26 — Era 1 organic aquatic reef village with natural coral stones, pearl domes & glowing vent."""
    c = PixelCanvas(34, 26)
    base_y = 22
    outline = hx("#081620")
    c.shadow_ellipse(17.2, 20.8, 13.6, 4.4, SHADOW_OCEAN)

    # Seabed basalt reef terrace
    c.fill_ellipse(17.0, 18.8, 12.2, 4.6, lambda x, y, nx, ny: RAMP_BASALT[2] if nx < 0.2 else RAMP_BASALT[1], outline)

    # Organic ring of natural reef boulders & coral clusters at back
    for bx, by, br in [(7, 16, 2.5), (12, 14, 2.4), (22, 14, 2.4), (27, 16, 2.5)]:
        c.fill_ellipse(bx, by, br, br * 0.8, lambda x, y, nx, ny: RAMP_BASALT[3 if nx < 0 else 1], outline)
    # Vibrant coral tufts framing back reef
    for cx_p, cy_p in [(8, 13), (9, 12), (9, 13)]:
        c.put(cx_p, cy_p, RAMP_CORAL_PINK[3], outline)
    for cx_v, cy_v in [(25, 13), (26, 12), (26, 13)]:
        c.put(cx_v, cy_v, RAMP_CORAL_VIOLET[3], outline)

    # 3 distinct taller pearl-shell & glowing sea-glass reef dwellings
    _draw_mini_ocean_dome(c, 11, 18, 3.4, 4.4, outline, glow=False)
    _draw_mini_ocean_dome(c, 23, 18, 3.4, 4.4, outline, glow=False)
    _draw_mini_ocean_dome(c, 17, 15, 4.2, 5.8, outline, glow=True)
    # Dark miniature cavern doorways on flanking pearl shelters
    c.put(11, 17, hx("#071822"), outline)
    c.put(23, 17, hx("#071822"), outline)

    # Front natural basalt boulders with glowing cyan entrance markers
    for bx, by, br in [(6, 19, 2.6), (11, 21, 2.4), (23, 21, 2.4), (28, 19, 2.6)]:
        c.fill_ellipse(bx, by, br, br * 0.78, lambda x, y, nx, ny: RAMP_BASALT[4 if nx < 0 else 2], outline)
    # Glowing central hydrothermal pool & twin cyan entrance bollards
    c.put(16, 20, RAMP_CYAN_GLOW[4], outline)
    c.put(17, 20, RAMP_CYAN_GLOW[4], outline)
    c.put(18, 20, RAMP_CYAN_GLOW[3], outline)
    c.put(15, 22, RAMP_CYAN_GLOW[3], outline)
    c.put(19, 22, RAMP_CYAN_GLOW[3], outline)
    c.put(17, 7, RAMP_CYAN_GLOW[4], skip_outline=True)

    c.apply_selective_outline(outline)
    return c.compose(), 0.5, round(base_y / 26.0, 4)


def build_map_city_ocean_2() -> Tuple[np.ndarray, float, float]:
    """42x32 — Era 2 aquatic basalt walled city with ribbed sea-glass domes & tidal tower."""
    c = PixelCanvas(42, 32)
    base_y = 28
    outline = hx("#08141e")
    c.shadow_ellipse(21.2, 25.4, 17.5, 5.6, SHADOW_OCEAN)

    c.fill_ellipse(21.0, 22.8, 15.8, 5.8, lambda x, y, nx, ny: RAMP_BASALT[3] if nx < 0.2 else RAMP_BASALT[2], outline)
    _draw_mini_wall_ring(c, 21.0, 22.8, 15.8, 5.8, wall_h=4, ocean=True, outline=outline, front_half=False)

    _draw_mini_ocean_dome(c, 12, 21, 3.6, 4.0, outline, glow=True)
    _draw_mini_ocean_dome(c, 30, 21, 3.6, 4.0, outline, glow=True)

    for y in range(15, 22):
        for x in range(16, 27):
            c.put(x, y, RAMP_BASALT[4 if x < 21 else 2] if x != 21 else RAMP_CYAN_GLOW[2], outline)
    for y in range(10, 16):
        for x in range(18, 25):
            c.put(x, y, RAMP_BASALT[4 if x < 21 else 2] if x != 21 else RAMP_CYAN_GLOW[3], outline)
    _draw_mini_ocean_dome(c, 21, 10, 3.2, 3.6, outline, glow=True)
    c.put(21, 5, RAMP_CYAN_GLOW[4], outline)

    _draw_mini_wall_ring(c, 21.0, 22.8, 15.8, 5.8, wall_h=4, ocean=True, outline=outline, front_half=True)
    for tx, ty in [(7, 23), (35, 23), (13, 26), (29, 26)]:
        for y in range(ty - 6, ty + 1):
            for x in range(tx - 1, tx + 2):
                col = RAMP_CYAN_GLOW[3] if y == ty - 6 else RAMP_BASALT[4 if x <= tx else 2]
                c.put(x, y, col, outline)
    for y in range(24, 29):
        for x in range(19, 24):
            col = RAMP_CYAN_GLOW[3] if (20 <= x <= 22 and y == 25) else (hx("#071822") if (20 <= x <= 22 and y >= 26) else RAMP_BASALT[4 if x <= 21 else 2])
            c.put(x, y, col, outline)

    c.apply_selective_outline(outline)
    return c.compose(), 0.5, round(base_y / 32.0, 4)


def build_map_city_ocean_3() -> Tuple[np.ndarray, float, float]:
    """50x38 — Era 3 grand abyssal metropolis with fortified basalt ring, geodesic domes & soaring spire."""
    c = PixelCanvas(50, 38)
    base_y = 33
    outline = hx("#08141e")
    c.shadow_ellipse(25.2, 30.5, 21.8, 6.8, SHADOW_OCEAN)

    c.fill_ellipse(25.0, 27.5, 20.0, 7.0, lambda x, y, nx, ny: RAMP_BASALT[3] if nx < 0.2 else RAMP_BASALT[2], outline)
    _draw_mini_wall_ring(c, 25.0, 27.5, 20.0, 7.0, wall_h=5, ocean=True, outline=outline, front_half=False)

    _draw_mini_ocean_dome(c, 13, 24, 3.8, 4.2, outline, glow=True)
    _draw_mini_ocean_dome(c, 37, 24, 3.8, 4.2, outline, glow=True)
    _draw_mini_ocean_dome(c, 17, 27, 3.4, 3.6, outline, glow=False)
    _draw_mini_ocean_dome(c, 33, 27, 3.4, 3.6, outline, glow=False)

    for y in range(16, 26):
        for x in range(19, 32):
            col = draw_basalt_wall_pixel(x, y, x, y, 3.2 if x < 25 else 1.8, rib_period=4, rib_offset=1, v_min_rib=1, v_max_rib=9, seed=391)
            c.put(x, y, col, outline)
    _draw_mini_ocean_dome(c, 25, 16, 5.4, 5.6, outline, glow=True)
    for fx in (19, 31):
        for y in range(11, 24):
            c.put(fx, y, RAMP_BASALT[4 if fx < 25 else 2], outline)
            c.put(fx + (1 if fx < 25 else -1), y, RAMP_CYAN_GLOW[2] if y % 3 == 0 else RAMP_BASALT[3], outline)
        c.put(fx, 10, RAMP_CYAN_GLOW[4], outline)
    for y in range(3, 11):
        hw = 0 if y <= 5 else 1
        for dx in range(-hw, hw + 1):
            c.put(25 + dx, y, RAMP_CYAN_GLOW[4] if dx == 0 else RAMP_CYAN_GLOW[2], outline)

    _draw_mini_wall_ring(c, 25.0, 27.5, 20.0, 7.0, wall_h=5, ocean=True, outline=outline, front_half=True)
    for tx, ty in [(6, 28), (44, 28), (14, 32), (36, 32)]:
        for y in range(ty - 8, ty + 1):
            for x in range(tx - 2, tx + 3):
                col = RAMP_CYAN_GLOW[3] if y <= ty - 7 else (RAMP_CYAN_GLOW[2] if x == tx and y % 2 == 0 else RAMP_BASALT[4 if x <= tx else 2])
                c.put(x, y, col, outline)
    for y in range(27, 35):
        for x in range(22, 29):
            if 24 <= x <= 26 and y >= 31:
                col = hx("#061620")
            elif 24 <= x <= 26 and y == 30:
                col = RAMP_CYAN_GLOW[3]
            elif y == 27:
                col = RAMP_CYAN_GLOW[4] if x in (23, 27) else RAMP_BASALT[5]
            else:
                col = RAMP_BASALT[4 if x <= 25 else 2]
            c.put(x, y, col, outline)

    c.apply_selective_outline(outline)
    return c.compose(), 0.5, round(base_y / 38.0, 4)


def build_map_port_land() -> Tuple[np.ndarray, float, float]:
    """28x22 — Crisp miniature coastal stone harbor pier, customs house & sailing galley."""
    c = PixelCanvas(28, 22)
    base_y = 18
    outline = hx("#241c14")
    c.shadow_ellipse(14.5, 18.0, 11.5, 3.2, SHADOW_LAND)

    c.fill_ellipse(
        18.0,
        16.8,
        8.2,
        3.2,
        lambda x, y, nx, ny: RAMP_WATER[3] if (x + y) % 5 == 0 else RAMP_WATER[2 if ny < 0 else 1],
        hx("#1c4a59"),
    )

    for x in range(3, 17):
        y_top = 13 + (x - 3) // 5
        for y in range(y_top, y_top + 4):
            col = RAMP_STONE[6] if y == y_top else (RAMP_STONE[4] if y == y_top + 1 else RAMP_STONE[2])
            c.put(x, y, col, outline)

    _draw_mini_house(c, 4, 8, 7, 6, outline)
    for y in range(10, 16):
        c.put(13, y, RAMP_STONE[5], outline)
        c.put(14, y, RAMP_STONE[3], outline)
    c.put(13, 9, hx("#ffe47a"), outline)
    c.put(14, 9, hx("#f29d38"), outline)

    for x in range(16, 25):
        c.put(x, 15, RAMP_BARK[3 if x < 21 else 2], outline)
    for x in range(17, 24):
        c.put(x, 16, RAMP_BARK[1], outline)
    for y in range(4, 15):
        c.put(20, y, RAMP_BARK[2], outline)
    for y in range(6, 13):
        curve = 1 if 8 <= y <= 10 else 0
        for x in range(17 + curve, 23 + curve):
            if y == 9:
                col = hx("#c43832")
            else:
                col = hx("#faf3df") if x <= 20 else hx("#dfd1b0")
            c.put(x, y, col, outline)
    c.put(21, 4, hx("#d43832"), outline)
    c.put(22, 4, hx("#e8b63a"), outline)

    c.apply_selective_outline(outline)
    return c.compose(), 0.5, round(base_y / 22.0, 4)


def build_map_port_ocean() -> Tuple[np.ndarray, float, float]:
    """28x22 — Crisp miniature subsea basalt docking bay, sonar lighthouse & manta trade craft."""
    c = PixelCanvas(28, 22)
    base_y = 18
    outline = hx("#08141e")
    c.shadow_ellipse(14.0, 18.2, 11.8, 3.2, SHADOW_OCEAN)

    # Glowing subsea current lane slipway ring beneath vessel
    c.fill_ellipse(
        18.2,
        16.8,
        7.8,
        2.8,
        lambda x, y, nx, ny: RAMP_CYAN_GLOW[2] if abs(math.hypot(nx, ny) - 0.72) < 0.22 else hx("#114b5e"),
        outline,
    )

    # Solid curved dark basalt mooring quay (x=3..18, y=13..18)
    for x in range(3, 18):
        y_top = 13 + (x - 3) // 5
        for y in range(y_top, y_top + 5):
            col = RAMP_BASALT[5] if y == y_top else (RAMP_CYAN_GLOW[3] if (y == y_top + 1 and x % 4 == 1) else RAMP_BASALT[3 if y == y_top + 1 else 1])
            c.put(x, y, col, outline)

    # Sturdy ribbed subsea acoustic beacon lighthouse on left of pier (x=5..9, y=3..15)
    for y in range(8, 16):
        hw = 2 if y >= 13 else 1
        for dx in range(-hw, hw + 1):
            col = RAMP_BASALT[4 if dx <= 0 else 2] if not (dx == 0 and y % 3 == 0) else RAMP_CYAN_GLOW[2]
            c.put(7 + dx, y, col, outline)
    # Radiant sonar beacon crystal lantern head
    for y in range(4, 8):
        for dx in (-1, 0, 1):
            col = RAMP_CYAN_GLOW[4] if (dx == 0 and y in (5, 6)) else RAMP_CYAN_GLOW[2]
            c.put(7 + dx, y, col, outline)
    c.put(7, 3, RAMP_BASALT[5], outline)
    c.put(5, 5, RAMP_CYAN_GLOW[3], skip_outline=True)
    c.put(9, 5, RAMP_CYAN_GLOW[3], skip_outline=True)

    # Glowing subsea terminal dome beside lighthouse
    _draw_mini_ocean_dome(c, 13, 15, 3.0, 3.5, outline, glow=True)

    # Sleek miniature bioluminescent manta/submersible trade vessel docked at x=16..26, y=10..16
    for x in range(16, 26):
        c.put(x, 14, RAMP_SHELL_PEARL[4 if x < 21 else 3], outline)
        c.put(x, 15, RAMP_BASALT[3 if x < 21 else 1], outline)
    for x in range(18, 25):
        c.put(x, 13, RAMP_CYAN_GLOW[4 if x in (19, 20) else 2], outline)
    # Swept manta dorsal fin & glowing thruster wake
    c.put(21, 11, RAMP_BASALT[4], outline)
    c.put(22, 11, RAMP_BASALT[2], outline)
    c.put(21, 12, RAMP_SHELL_PEARL[3], outline)
    c.put(22, 12, RAMP_BASALT[3], outline)
    c.put(26, 14, RAMP_CYAN_GLOW[4], skip_outline=True)

    c.apply_selective_outline(outline)
    return c.compose(), 0.5, round(base_y / 22.0, 4)


def _build_map_banner(
    primary_lit: RGB,
    primary_mid: RGB,
    primary_dark: RGB,
    accent_lit: RGB,
    accent_mid: RGB,
    pole_col: RGB,
    motif: str,
) -> Tuple[np.ndarray, float, float]:
    """
    16x24 — Crisp heraldic nation pennant & heater shield marker for Layer 1 continent map.
    Instantly distinguishable silhouette and bold heraldic contrast.
    """
    c = PixelCanvas(16, 24)
    base_y = 21
    outline = hx("#1c1816")
    c.shadow_ellipse(6.5, 21.5, 4.6, 1.8, SHADOW_LAND)

    # Flagpole shaft (x=4, y=2..21)
    for y in range(3, 22):
        c.put(4, y, pole_col if y % 2 == 0 else lerp_rgb(pole_col, (40, 35, 30), 0.35), outline)
    # Finial spearhead / orb at top
    c.put(4, 1, accent_lit, outline)
    c.put(4, 2, accent_mid, outline)

    # Billowing swallowtail pennant flag (x=5..14, y=3..11)
    for x in range(5, 15):
        t = (x - 5) / 9.0
        wave = int(round(math.sin(t * math.pi * 1.4) * 0.9))
        y0 = 3 + wave
        y1 = 10 + wave
        for y in range(y0, y1 + 1):
            # Swallowtail V-notch on far right
            if x >= 13 and abs(y - (y0 + y1) * 0.5) < (x - 12.2) * 1.4:
                continue
            # Top & bottom metallic trim border
            if y == y0 or y == y1:
                col = accent_lit if y == y0 else accent_mid
            else:
                # Fold shading wave
                shade_flag = primary_lit if (x in (6, 7, 11)) else (primary_mid if x in (5, 8, 12, 13) else primary_dark)
                col = shade_flag
                # Distinct heraldic motif on flag
                cy = (y0 + y1) // 2
                if motif == "star" and ((x == 9 and abs(y - cy) <= 1) or (y == cy and 8 <= x <= 10)):
                    col = accent_lit
                elif motif == "chevron" and abs((y - cy) - abs(x - 9)) == 0 and 7 <= x <= 11:
                    col = accent_lit
                elif motif == "quarter" and ((x < 9) ^ (y <= cy)):
                    col = accent_lit if (x in (6, 7, 11)) else accent_mid
                elif motif == "diamond" and (abs(x - 9) + abs(y - cy) <= 1):
                    col = accent_lit
            c.put(x, y, col, outline)

    # Crisp heraldic heater shield mounted near pole base (x=6..11, y=12..18)
    for y in range(12, 19):
        hw = 2 if y <= 15 else (1 if y <= 17 else 0)
        for dx in range(-hw, hw + 1):
            x = 8 + dx
            if y == 12 or abs(dx) == hw:
                col = accent_lit if dx <= 0 else accent_mid
            elif motif == "quarter" and ((dx < 0) ^ (y <= 14)):
                col = accent_mid
            elif dx == 0 and y in (14, 15):
                col = accent_lit
            else:
                col = primary_lit if dx < 0 else primary_dark
            c.put(x, y, col, outline)

    c.apply_selective_outline(outline)
    return c.compose(), 0.5, round(base_y / 24.0, 4)


def build_map_banner_player() -> Tuple[np.ndarray, float, float]:
    """16x24 — Player Teal-Gold heraldic banner & shield with golden star."""
    return _build_map_banner(
        primary_lit=hx("#3cc4c9"),
        primary_mid=hx("#229aa3"),
        primary_dark=hx("#156b75"),
        accent_lit=hx("#ffe270"),
        accent_mid=hx("#d9a432"),
        pole_col=hx("#f2ca52"),
        motif="star",
    )


def build_map_banner_n0() -> Tuple[np.ndarray, float, float]:
    """16x24 — Neighbor 0 Crimson-Bronze heraldic banner & shield with bronze chevron."""
    return _build_map_banner(
        primary_lit=hx("#d94448"),
        primary_mid=hx("#b02a30"),
        primary_dark=hx("#7a1b22"),
        accent_lit=hx("#f2ba68"),
        accent_mid=hx("#c48438"),
        pole_col=hx("#d4984a"),
        motif="chevron",
    )


def build_map_banner_n1() -> Tuple[np.ndarray, float, float]:
    """16x24 — Neighbor 1 Amber-Azure quartered heraldic banner & shield."""
    return _build_map_banner(
        primary_lit=hx("#f0b840"),
        primary_mid=hx("#d18e24"),
        primary_dark=hx("#9e6416"),
        accent_lit=hx("#4d94eb"),
        accent_mid=hx("#2864b8"),
        pole_col=hx("#e0b858"),
        motif="quarter",
    )


def build_map_banner_n2() -> Tuple[np.ndarray, float, float]:
    """16x24 — Neighbor 2 Indigo-Silver heraldic banner & shield with silver diamond."""
    return _build_map_banner(
        primary_lit=hx("#5e52c4"),
        primary_mid=hx("#3f3599"),
        primary_dark=hx("#28206b"),
        accent_lit=hx("#f0f5fc"),
        accent_mid=hx("#b2c2d9"),
        pole_col=hx("#dce6f2"),
        motif="diamond",
    )


def build_camp_hearth_land() -> Tuple[np.ndarray, float, float]:
    """38x30 — Day 1 starting tribal campfire ring with glowing logs & hide/branch lean-to shelter."""
    c = PixelCanvas(38, 30)
    base_y = 25
    outline = hx("#241810")
    c.shadow_ellipse(19.0, 24.5, 16.5, 4.4, SHADOW_LAND)

    # 1) Left: Rustic hide-and-branch A-frame tribal lean-to shelter (x=3..20, y=7..24)
    # Crossing ridge poles sticking out at top
    c.line(8, 7, 13, 12, RAMP_BARK[2], outline)
    c.line(14, 7, 9, 12, RAMP_BARK[3], outline)
    c.line(11, 9, 17, 12, RAMP_BARK[2], outline)

    # Draped warm tanned ochre-leather hide canopy
    hide_poly = [(11, 9), (19, 13), (21, 22), (14, 24), (4, 22), (6, 14)]
    def hide_col(x: int, y: int) -> RGB:
        # Dark shaded cozy tent opening on right-front face
        if 13 <= x <= 19 and y >= 15 and (x - 13) * 1.4 + (23 - y) * 0.7 < 9.5:
            if y >= 21 and x >= 15:
                return hx("#5e432a")  # fur bedding roll inside
            return hx("#261a12")
        # Warm firelight glow along the right tent lip facing the campfire!
        if x >= 18 and 14 <= y <= 22:
            return hx("#e8a858")
        # Tanned stitched animal hide panels on left roof slope
        t = (x - 4) / 14.0
        stitch = (abs(y - 16) == 0 or abs(x - 10) == 0)
        n = hash2i(x, y, 2101)
        if stitch and n > 0.35:
            return hx("#8f6236")
        if y < 14 and x < 12:
            return hx("#e3bd7d")
        return hx("#cfa161") if t < 0.45 else hx("#b07e46")

    c.fill_poly(hide_poly, hide_col, outline)
    # Front wooden support beam framing entrance
    c.line(12, 10, 14, 23, RAMP_BARK[3], outline)
    c.line(12, 10, 20, 21, RAMP_BARK[1], outline)

    # 2) Right: Circular ring of hearth stones + crossed logs + lively roaring campfire (center x=27, y=22)
    fire_cx, fire_cy = 27.5, 22.2
    # Warm scorched earth & glowing ember bed inside stone ring
    c.fill_ellipse(
        fire_cx,
        fire_cy,
        5.5,
        2.5,
        lambda x, y, nx, ny: hx("#d44a1e") if math.hypot(nx, ny) < 0.65 else hx("#4a2f22"),
        outline,
    )

    # Back hearth stones (lit warm on inner side facing fire!)
    back_stones = [(22, 20), (25, 19), (28, 19), (31, 20), (33, 21)]
    for sx, sy in back_stones:
        c.put(sx, sy, RAMP_ROCK_LAND[3], outline)
        c.put(sx + 1, sy, RAMP_ROCK_LAND[2], outline)
        c.put(sx, sy + 1, hx("#c9884c"), outline)  # fire-lit inner stone edge

    # Crossed charred burning logs
    c.line(24, 21, 30, 23, RAMP_BARK[1], outline)
    c.line(25, 23, 31, 20, RAMP_BARK[2], outline)
    c.put(27, 22, hx("#ff7828"), outline)

    # Layered vibrant campfire flame (white-yellow core -> gold -> rich orange-red tongues!)
    flame_pts = [
        # Outer orange-red tongues
        (25, 21, "#e6521e"), (26, 20, "#e6521e"), (29, 20, "#e6521e"), (30, 21, "#e6521e"),
        (26, 17, "#eb6522"), (28, 16, "#eb6522"), (29, 18, "#eb6522"), (27, 14, "#eb6522"),
        # Mid bright gold flame
        (26, 21, "#ffa828"), (27, 21, "#ffa828"), (28, 21, "#ffa828"), (29, 21, "#ffa828"),
        (26, 19, "#ffba34"), (27, 18, "#ffba34"), (28, 18, "#ffba34"), (28, 17, "#ffa828"),
        (27, 16, "#ffba34"), (27, 15, "#ffa828"),
        # Bright incandescent yellow-white core
        (27, 20, "#fff4b0"), (28, 20, "#ffe478"), (27, 19, "#fff4b0"), (28, 19, "#ffdb64"),
    ]
    for fx, fy, fhex in flame_pts:
        c.put(fx, fy, hx(fhex), hx("#5c1f0e"))

    # Front hearth stones completing the ring
    front_stones = [(22, 22), (24, 24), (27, 24), (30, 24), (33, 23)]
    for sx, sy in front_stones:
        c.put(sx, sy, RAMP_ROCK_LAND[4], outline)
        c.put(sx + 1, sy, RAMP_ROCK_LAND[2], outline)
        c.put(sx, sy + 1, RAMP_ROCK_LAND[1], outline)

    # Tiny stacked spare firewood bundle behind tent edge
    c.put(4, 24, RAMP_BARK[2], outline)
    c.put(5, 24, RAMP_BARK[1], outline)
    c.put(6, 24, RAMP_HEARTWOOD[2], outline)

    # 3 floating glowing sparks rising above campfire (no outline so they sparkle cleanly!)
    c.put(26, 11, hx("#ffe478"), skip_outline=True)
    c.put(29, 12, hx("#ffa828"), skip_outline=True)
    c.put(28, 9, hx("#fff4b0"), skip_outline=True)

    c.apply_selective_outline(outline)
    return c.compose(), 0.5, round(base_y / 30.0, 4)


def build_camp_hearth_ocean() -> Tuple[np.ndarray, float, float]:
    """38x30 — Day 1 starting aquatic camp: hydrothermal cyan vent ring & coral reef alcove (ZERO wood/fire!)."""
    c = PixelCanvas(38, 30)
    base_y = 25
    outline = hx("#081620")
    c.shadow_ellipse(19.0, 24.6, 16.8, 4.4, SHADOW_OCEAN)

    # 1) Left: Organic sculpted natural basalt & coral reef grotto alcove (x=3..20, y=9..24)
    # Back arched reef stone & scalloped shell canopy
    grotto_poly = [(10, 10), (16, 12), (20, 17), (19, 24), (13, 24), (4, 23), (3, 17), (6, 12)]
    def grotto_col(x: int, y: int) -> RGB:
        # Cozy deep-sea dark sheltered alcove opening facing the warm cyan hydrothermal vent
        if 12 <= x <= 18 and y >= 15 and ((x - 15.0) / 3.8) ** 2 + ((y - 22.0) / 7.2) ** 2 < 1.0:
            if y >= 22:
                return hx("#154052")  # soft aqua kelp-mat bedding inside alcove
            return hx("#071824")
        # Glowing cyan hydrothermal light bouncing off the inner right arch rim
        if x >= 17 and 14 <= y <= 23:
            return RAMP_CYAN_GLOW[3] if y % 2 == 0 else RAMP_CYAN_GLOW[2]
        # Organic layered reef-limestone & pearlescent shell strata
        n = value_noise(x * 0.45, y * 0.45, 2207)
        dx = (x - 11.0) / 8.5
        dy = (y - 17.0) / 7.5
        shade = 0.50 - dx * 0.36 - dy * 0.32 + (n - 0.5) * 0.28
        if y <= 14 and x <= 15:
            return sample_ramp(RAMP_SHELL_PEARL, shade + 0.12)
        return sample_ramp(RAMP_BASALT, shade)

    c.fill_poly(grotto_poly, grotto_col, outline)

    # Vibrant natural branching pink & violet coral fronds crowning the reef alcove!
    pink_fronds = [
        (7, 11, 2), (7, 10, 3), (6, 9, 4), (8, 9, 3), (8, 8, 4),
        (10, 10, 2), (10, 9, 3), (11, 8, 4), (9, 8, 3),
        (13, 11, 2), (14, 10, 3), (15, 9, 4),
    ]
    for fx, fy, fi in pink_fronds:
        c.put(fx, fy, RAMP_CORAL_PINK[fi], hx("#3b1022"))
    # Violet polyp cluster & seafoam anemone hugging left boulder base
    for vx, vy, vi in [(3, 21, 2), (4, 20, 3), (4, 19, 4), (5, 21, 3), (5, 22, 2), (6, 22, 3)]:
        c.put(vx, vy, RAMP_CORAL_VIOLET[vi], hx("#251142"))
    c.put(7, 23, RAMP_SEAFOAM[3], outline)
    c.put(8, 23, RAMP_SEAFOAM[2], outline)

    # 2) Right: Circular ring of dark basalt stones around warm glowing cyan hydrothermal vent
    vcx, vcy = 27.5, 22.0
    c.fill_ellipse(
        vcx,
        vcy,
        5.6,
        2.5,
        lambda x, y, nx, ny: RAMP_CYAN_GLOW[4]
        if math.hypot(nx, ny) < 0.42
        else (RAMP_CYAN_GLOW[3] if math.hypot(nx, ny) < 0.72 else RAMP_CYAN_GLOW[1]),
        outline,
    )

    # Back dark basalt vent stones catching cyan glow on inner edge
    for sx, sy in [(22, 20), (25, 19), (28, 19), (31, 20), (33, 21)]:
        c.put(sx, sy, RAMP_BASALT[3], outline)
        c.put(sx + 1, sy, RAMP_BASALT[2], outline)
        c.put(sx, sy + 1, RAMP_CYAN_GLOW[2], outline)

    # Sculpted hydrothermal mineral plume core
    plume_pts = [
        (26, 21, 3), (27, 21, 4), (28, 21, 4), (29, 21, 3),
        (26, 20, 2), (27, 20, 4), (28, 20, 3), (29, 20, 2),
        (27, 19, 3), (28, 19, 3), (27, 18, 2), (28, 17, 3),
        (27, 16, 2), (27, 15, 3),
    ]
    for px, py, idx in plume_pts:
        c.put(px, py, RAMP_CYAN_GLOW[idx], hx("#0e4a5e"))

    # Front dark basalt stones completing the vent ring
    for sx, sy in [(22, 22), (24, 24), (27, 24), (30, 24), (33, 23)]:
        c.put(sx, sy, RAMP_BASALT[4], outline)
        c.put(sx + 1, sy, RAMP_BASALT[2], outline)
        c.put(sx, sy + 1, RAMP_BASALT[1], outline)

    # Rising luminous hydro-bubbles above vent
    c.put(26, 12, RAMP_CYAN_GLOW[4], skip_outline=True)
    c.put(29, 13, RAMP_CYAN_GLOW[3], skip_outline=True)
    c.put(28, 9, RAMP_CYAN_GLOW[4], skip_outline=True)
    c.put(27, 7, RAMP_CYAN_GLOW[3], skip_outline=True)

    c.apply_selective_outline(outline)
    return c.compose(), 0.5, round(base_y / 30.0, 4)


# ============================================================================
# Registry of ALL 46 Required Sprites
# ============================================================================

@dataclass
class PropSpec:
    key: str
    w: int
    h: int
    biome: str  # "land" or "ocean"
    group: str
    builder: Callable[[], Tuple[np.ndarray, float, float]]


PROP_SPECS: List[PropSpec] = [
    # 1. Land Wilderness Trees & Ground Props (12)
    PropSpec("tree_oak_1", 36, 42, "land", "Land Trees & Ground", build_tree_oak_1),
    PropSpec("tree_oak_2", 40, 44, "land", "Land Trees & Ground", build_tree_oak_2),
    PropSpec("tree_oak_3", 34, 38, "land", "Land Trees & Ground", build_tree_oak_3),
    PropSpec("tree_pine_1", 26, 44, "land", "Land Trees & Ground", build_tree_pine_1),
    PropSpec("tree_pine_2", 28, 46, "land", "Land Trees & Ground", build_tree_pine_2),
    PropSpec("tree_cypress_1", 18, 44, "land", "Land Trees & Ground", build_tree_cypress_1),
    PropSpec("tree_autumn_1", 36, 40, "land", "Land Trees & Ground", build_tree_autumn_1),
    PropSpec("tree_stump_1", 18, 12, "land", "Land Trees & Ground", build_tree_stump_1),
    PropSpec("tree_stump_2", 22, 14, "land", "Land Trees & Ground", build_tree_stump_2),
    PropSpec("bush_wild_1", 18, 12, "land", "Land Trees & Ground", build_bush_wild_1),
    PropSpec("rock_boulder_1", 22, 16, "land", "Land Trees & Ground", build_rock_boulder_1),
    PropSpec("rock_boulder_2", 28, 18, "land", "Land Trees & Ground", build_rock_boulder_2),
    # 2. Ocean Wilderness Kelp, Corals & Basalt (8)
    PropSpec("kelp_tall_1", 24, 44, "ocean", "Ocean Kelp, Corals & Basalt", build_kelp_tall_1),
    PropSpec("kelp_tall_2", 26, 46, "ocean", "Ocean Kelp, Corals & Basalt", build_kelp_tall_2),
    PropSpec("coral_fan_1", 26, 26, "ocean", "Ocean Kelp, Corals & Basalt", build_coral_fan_1),
    PropSpec("coral_spire_1", 24, 30, "ocean", "Ocean Kelp, Corals & Basalt", build_coral_spire_1),
    PropSpec("coral_brain_1", 24, 20, "ocean", "Ocean Kelp, Corals & Basalt", build_coral_brain_1),
    PropSpec("kelp_cleared_1", 18, 12, "ocean", "Ocean Kelp, Corals & Basalt", build_kelp_cleared_1),
    PropSpec("ocean_basalt_1", 22, 16, "ocean", "Ocean Kelp, Corals & Basalt", build_ocean_basalt_1),
    PropSpec("ocean_basalt_2", 28, 18, "ocean", "Ocean Kelp, Corals & Basalt", build_ocean_basalt_2),
    # 3. AoE2 City Curtain Walls, Towers, Gatehouses & Aqueducts (12)
    PropSpec("wall_stone_h", 36, 26, "land", "Land Walls, Towers & Aqueduct", build_wall_stone_h),
    PropSpec("wall_stone_d1", 34, 28, "land", "Land Walls, Towers & Aqueduct", build_wall_stone_d1),
    PropSpec("wall_stone_d2", 34, 28, "land", "Land Walls, Towers & Aqueduct", build_wall_stone_d2),
    PropSpec("wall_tower_land", 30, 46, "land", "Land Walls, Towers & Aqueduct", build_wall_tower_land),
    PropSpec("wall_gate_land", 52, 48, "land", "Land Walls, Towers & Aqueduct", build_wall_gate_land),
    PropSpec("aqueduct_seg_land", 42, 32, "land", "Land Walls, Towers & Aqueduct", build_aqueduct_seg_land),
    PropSpec("wall_ocean_h", 36, 26, "ocean", "Ocean Walls, Towers & Conduit", build_wall_ocean_h),
    PropSpec("wall_ocean_d1", 34, 28, "ocean", "Ocean Walls, Towers & Conduit", build_wall_ocean_d1),
    PropSpec("wall_ocean_d2", 34, 28, "ocean", "Ocean Walls, Towers & Conduit", build_wall_ocean_d2),
    PropSpec("wall_tower_ocean", 30, 46, "ocean", "Ocean Walls, Towers & Conduit", build_wall_tower_ocean),
    PropSpec("wall_gate_ocean", 52, 48, "ocean", "Ocean Walls, Towers & Conduit", build_wall_gate_ocean),
    PropSpec("aqueduct_seg_ocean", 42, 32, "ocean", "Ocean Walls, Towers & Conduit", build_aqueduct_seg_ocean),
    # 4. Layer 1 Continent Miniature Cities, Ports, Banners & Day-1 Hearths (14)
    PropSpec("map_city_stone", 34, 26, "land", "Land Continent Markers & Hearth", build_map_city_stone),
    PropSpec("map_city_bronze", 42, 32, "land", "Land Continent Markers & Hearth", build_map_city_bronze),
    PropSpec("map_city_iron", 50, 38, "land", "Land Continent Markers & Hearth", build_map_city_iron),
    PropSpec("map_port_land", 28, 22, "land", "Land Continent Markers & Hearth", build_map_port_land),
    PropSpec("map_banner_player", 16, 24, "land", "Land Continent Markers & Hearth", build_map_banner_player),
    PropSpec("map_banner_n0", 16, 24, "land", "Land Continent Markers & Hearth", build_map_banner_n0),
    PropSpec("map_banner_n1", 16, 24, "land", "Land Continent Markers & Hearth", build_map_banner_n1),
    PropSpec("map_banner_n2", 16, 24, "land", "Land Continent Markers & Hearth", build_map_banner_n2),
    PropSpec("camp_hearth_land", 38, 30, "land", "Land Continent Markers & Hearth", build_camp_hearth_land),
    PropSpec("map_city_ocean_1", 34, 26, "ocean", "Ocean Continent Markers & Hearth", build_map_city_ocean_1),
    PropSpec("map_city_ocean_2", 42, 32, "ocean", "Ocean Continent Markers & Hearth", build_map_city_ocean_2),
    PropSpec("map_city_ocean_3", 50, 38, "ocean", "Ocean Continent Markers & Hearth", build_map_city_ocean_3),
    PropSpec("map_port_ocean", 28, 22, "ocean", "Ocean Continent Markers & Hearth", build_map_port_ocean),
    PropSpec("camp_hearth_ocean", 38, 30, "ocean", "Ocean Continent Markers & Hearth", build_camp_hearth_ocean),
]


# ============================================================================
# MaxRects BSSF Atlas Packer with Strict 2px Gutter & Zeroed Transparent RGB
# ============================================================================

@dataclass
class Rect:
    x: int
    y: int
    w: int
    h: int


class MaxRectsBin:
    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.free_rects: List[Rect] = [Rect(0, 0, width, height)]

    def insert(self, w: int, h: int) -> Optional[Rect]:
        best: Optional[Rect] = None
        best_short = 1 << 30
        best_long = 1 << 30
        for fr in self.free_rects:
            if fr.w >= w and fr.h >= h:
                lh = abs(fr.w - w)
                lv = abs(fr.h - h)
                ss, ls = min(lh, lv), max(lh, lv)
                if ss < best_short or (ss == best_short and ls < best_long):
                    best = Rect(fr.x, fr.y, w, h)
                    best_short, best_long = ss, ls
        if best is None:
            return None
        self._place(best)
        return best

    def _place(self, node: Rect) -> None:
        new_free: List[Rect] = []
        for fr in self.free_rects:
            if not self._intersects(fr, node):
                new_free.append(fr)
                continue
            if node.x > fr.x and node.x < fr.x + fr.w:
                new_free.append(Rect(fr.x, fr.y, node.x - fr.x, fr.h))
            if node.x + node.w < fr.x + fr.w:
                new_free.append(Rect(node.x + node.w, fr.y, fr.x + fr.w - (node.x + node.w), fr.h))
            if node.y > fr.y and node.y < fr.y + fr.h:
                new_free.append(Rect(fr.x, fr.y, fr.w, node.y - fr.y))
            if node.y + node.h < fr.y + fr.h:
                new_free.append(Rect(fr.x, node.y + node.h, fr.w, fr.y + fr.h - (node.y + node.h)))
        # Prune contained rects
        pruned: List[Rect] = []
        for i, a in enumerate(new_free):
            contained = False
            for j, b in enumerate(new_free):
                if i != j and b.x <= a.x and b.y <= a.y and b.x + b.w >= a.x + a.w and b.y + b.h >= a.y + a.h:
                    contained = True
                    break
            if not contained:
                pruned.append(a)
        self.free_rects = pruned

    @staticmethod
    def _intersects(a: Rect, b: Rect) -> bool:
        return not (a.x >= b.x + b.w or a.x + a.w <= b.x or a.y >= b.y + b.h or a.y + a.h <= b.y)


@dataclass
class RenderedProp:
    spec: PropSpec
    rgba: np.ndarray
    anchor_x: float
    anchor_y: float


def pack_props(items: List[RenderedProp]) -> Tuple[int, int, np.ndarray, Dict[str, dict]]:
    """Packs all rendered props into the smallest power-of-two <=1024x1024 sheet with 2px gutter."""
    ordered = sorted(items, key=lambda p: (max(p.spec.w, p.spec.h), p.spec.w * p.spec.h), reverse=True)

    for cand_w, cand_h in CANDIDATE_DIMS:
        # Leave 2px outer border so every frame has >=2px transparent gutter on all 4 sides
        packer = MaxRectsBin(cand_w - PADDING, cand_h - PADDING)
        placements: List[Tuple[RenderedProp, int, int]] = []
        ok = True
        for item in ordered:
            slot = packer.insert(item.spec.w + PADDING, item.spec.h + PADDING)
            if slot is None:
                ok = False
                break
            placements.append((item, slot.x + PADDING, slot.y + PADDING))
        if ok:
            atlas = np.zeros((cand_h, cand_w, 4), dtype=np.uint8)
            frames: Dict[str, dict] = {}
            for item, px, py in placements:
                h, w = item.rgba.shape[:2]
                atlas[py : py + h, px : px + w] = item.rgba
                frames[item.spec.key] = {
                    "x": int(px),
                    "y": int(py),
                    "w": int(w),
                    "h": int(h),
                    "anchorX": item.anchor_x,
                    "anchorY": item.anchor_y,
                }
            # Strictly zero all transparent RGB
            atlas[atlas[:, :, 3] == 0] = 0
            # Re-order manifest frames to canonical spec order
            ordered_frames = {p.spec.key: frames[p.spec.key] for p in items}
            return cand_w, cand_h, atlas, ordered_frames

    raise RuntimeError("Could not pack all props within 1024x1024!")


# ============================================================================
# Automated Pixel-Exact & Gutter Verification
# ============================================================================

def verify_atlas(
    webp_path: Path,
    expected_atlas: np.ndarray,
    frames: Dict[str, dict],
    items_by_key: Dict[str, RenderedProp],
) -> None:
    reloaded = np.array(Image.open(webp_path).convert("RGBA"))
    assert reloaded.shape == expected_atlas.shape, f"Shape mismatch: {reloaded.shape} vs {expected_atlas.shape}"
    assert reloaded.shape[0] <= MAX_ATLAS_SIZE and reloaded.shape[1] <= MAX_ATLAS_SIZE
    assert np.array_equal(reloaded, expected_atlas), "Lossless WebP exact=True round-trip mismatch!"

    # Zeroed transparent RGB check
    trans = reloaded[:, :, 3] == 0
    bad_rgb = np.any(reloaded[trans, :3] != 0)
    assert not bad_rgb, "Found non-zero RGB in transparent pixels!"

    h_sheet, w_sheet = reloaded.shape[:2]
    for key, f in frames.items():
        x, y, w, h = f["x"], f["y"], f["w"], f["h"]
        # Exact frame copy check
        patch = reloaded[y : y + h, x : x + w]
        assert np.array_equal(patch, items_by_key[key].rgba), f"Frame mismatch for {key}"
        # Strict 2px gutter check around all 4 sides
        gx0 = max(0, x - PADDING)
        gy0 = max(0, y - PADDING)
        gx1 = min(w_sheet, x + w + PADDING)
        gy1 = min(h_sheet, y + h + PADDING)
        # Top, bottom, left, right strips
        assert np.all(reloaded[gy0:y, gx0:gx1, 3] == 0), f"Top gutter bleed on {key}"
        assert np.all(reloaded[y + h : gy1, gx0:gx1, 3] == 0), f"Bottom gutter bleed on {key}"
        assert np.all(reloaded[y : y + h, gx0:x, 3] == 0), f"Left gutter bleed on {key}"
        assert np.all(reloaded[y : y + h, x + w : gx1, 3] == 0), f"Right gutter bleed on {key}"


# ============================================================================
# 3x Labeled Showcase Sheet Generator (Land over Grass, Ocean over Seabed)
# ============================================================================

def make_textured_bg(w: int, h: int, ocean: bool) -> np.ndarray:
    """Generates subtle AoE2 sunlit grass or deep teal-blue seabed backdrop."""
    bg = np.zeros((h, w, 3), dtype=np.uint8)
    for y in range(h):
        for x in range(w):
            n = value_noise(x * 0.08, y * 0.08, 701 if ocean else 501)
            n2 = value_noise(x * 0.24, y * 0.24, 719 if ocean else 519)
            t = n * 0.7 + n2 * 0.3
            if ocean:
                # Deep sunlit turquoise-teal seabed matching map_iron_overview_ocean.webp
                if t > 0.68:
                    col = hx("#289a9c")
                elif t > 0.42:
                    col = hx("#1c838a")
                else:
                    col = hx("#156b76")
            else:
                # Sunlit AoE2 meadow grass matching map_iron_overview_land.webp
                if t > 0.68:
                    col = hx("#a5b035")
                elif t > 0.40:
                    col = hx("#929f2d")
                else:
                    col = hx("#7f8e28")
            bg[y, x] = col
    return bg


def build_showcase_sheet(items: List[RenderedProp], out_path: Path, scale: int = 3) -> None:
    """Renders a crisp 3x-scaled labeled verification sheet (Land on Grass, Ocean on Seabed)."""
    groups_order = [
        ("Land Trees & Ground", False),
        ("Land Walls, Towers & Aqueduct", False),
        ("Land Continent Markers & Hearth", False),
        ("Ocean Kelp, Corals & Basalt", True),
        ("Ocean Walls, Towers & Conduit", True),
        ("Ocean Continent Markers & Hearth", True),
    ]

    by_group: Dict[str, List[RenderedProp]] = {g: [] for g, _ in groups_order}
    for it in items:
        by_group[it.spec.group].append(it)

    max_cols = 6
    cell_w = 176
    cell_h = 178
    header_h = 30
    pad_x = 18
    pad_y = 14
    sheet_w = pad_x * 2 + max_cols * cell_w

    # Compute total height
    section_boxes: List[Tuple[str, bool, int, int, List[RenderedProp]]] = []
    cur_y = pad_y
    for gname, is_ocean in groups_order:
        gitems = by_group[gname]
        rows = (len(gitems) + max_cols - 1) // max_cols
        sec_h = header_h + rows * cell_h + 12
        section_boxes.append((gname, is_ocean, cur_y, sec_h, gitems))
        cur_y += sec_h + 12
    sheet_h = cur_y + pad_y

    sheet = Image.new("RGB", (sheet_w, sheet_h), hx("#141a1e"))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()

    for gname, is_ocean, sy, sec_h, gitems in section_boxes:
        # Header bar
        hdr_bg = hx("#0e3945") if is_ocean else hx("#3d4a1b")
        hdr_fg = hx("#9cf4ff") if is_ocean else hx("#f4eab8")
        draw.rectangle([pad_x, sy, sheet_w - pad_x, sy + header_h - 2], fill=hdr_bg)
        tag = "[OCEAN SEABED]" if is_ocean else "[SUNLIT LAND]"
        draw.text((pad_x + 10, sy + 8), f"{tag}  {gname} ({len(gitems)} sprites) - 3x Nearest Pixel Audit", fill=hdr_fg, font=font)

        # Textured biome backdrop for section body
        body_y = sy + header_h
        body_h = sec_h - header_h
        body_w = sheet_w - pad_x * 2
        # Generate at 1/2 res and nearest-upscale for crisp pixel-art backdrop
        bg_small = make_textured_bg(body_w // 2, body_h // 2, ocean=is_ocean)
        bg_img = Image.fromarray(bg_small, mode="RGB").resize((body_w, body_h), Image.Resampling.NEAREST)
        sheet.paste(bg_img, (pad_x, body_y))

        # Place each sprite centered in its cell at 3x nearest zoom
        for idx, item in enumerate(gitems):
            r = idx // max_cols
            col_i = idx % max_cols
            cx = pad_x + col_i * cell_w + cell_w // 2
            cy_top = body_y + r * cell_h + 8

            # Subtle cell separator border
            bx0 = pad_x + col_i * cell_w + 2
            by0 = body_y + r * cell_h + 2
            bx1 = bx0 + cell_w - 4
            by1 = by0 + cell_h - 4
            border_c = hx("#11525c") if is_ocean else hx("#6e7c22")
            draw.rectangle([bx0, by0, bx1, by1], outline=border_c, width=1)

            sp_img = Image.fromarray(item.rgba, mode="RGBA")
            sp_scaled = sp_img.resize((item.spec.w * scale, item.spec.h * scale), Image.Resampling.NEAREST)
            # Align by anchor baseline near lower area of cell
            anchor_line_y = cy_top + 132
            paste_x = int(round(cx - item.spec.w * scale * item.anchor_x))
            paste_y = int(round(anchor_line_y - item.spec.h * scale * item.anchor_y))

            # Subtle baseline anchor ticks at left/right edge of cell
            tick_c = hx("#5ad8e6") if is_ocean else hx("#f2e49c")
            draw.line([(bx0 + 6, anchor_line_y), (bx0 + 14, anchor_line_y)], fill=tick_c)
            draw.line([(bx1 - 14, anchor_line_y), (bx1 - 6, anchor_line_y)], fill=tick_c)

            sheet.paste(sp_scaled, (paste_x, paste_y), sp_scaled)

            # Label plate at bottom of cell
            lbl_bg = hx("#0a232b") if is_ocean else hx("#262f12")
            draw.rectangle([bx0 + 2, by1 - 24, bx1 - 2, by1 - 2], fill=lbl_bg)
            lbl = f"{item.spec.key} ({item.spec.w}x{item.spec.h})"
            draw.text((bx0 + 7, by1 - 19), lbl, fill=hx("#eef6f0"), font=font)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG")


# ============================================================================
# CLI Entrypoint
# ============================================================================

def main() -> None:
    parser = argparse.ArgumentParser(description="Build Starfire world_props.webp + world_props.json atlas.")
    parser.add_argument("--showcase", type=Path, default=DEFAULT_SHOWCASE, help="Path to save 3x labeled verification sheet PNG")
    parser.add_argument("--no-showcase", action="store_true", help="Skip generating showcase PNG")
    args = parser.parse_args()

    rendered: List[RenderedProp] = []
    for spec in PROP_SPECS:
        rgba, ax, ay = spec.builder()
        assert rgba.shape == (spec.h, spec.w, 4), (
            f"Sprite {spec.key} returned shape {rgba.shape}, expected ({spec.h}, {spec.w}, 4)"
        )
        # Ensure strict zeroed RGB on transparent pixels
        rgba[rgba[:, :, 3] == 0] = 0
        rendered.append(RenderedProp(spec=spec, rgba=rgba, anchor_x=ax, anchor_y=ay))

    atlas_w, atlas_h, atlas_rgba, frames = pack_props(rendered)

    ATLAS_DIR.mkdir(parents=True, exist_ok=True)
    Image.fromarray(atlas_rgba, mode="RGBA").save(
        OUT_WEBP,
        format="WEBP",
        lossless=True,
        exact=True,
        quality=100,
        method=6,
    )

    manifest = {
        "sheet": "./assets/atlases/world_props.webp",
        "width": atlas_w,
        "height": atlas_h,
        "frames": frames,
    }
    OUT_JSON.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    # Pixel-exact & gutter round-trip verification
    verify_atlas(OUT_WEBP, atlas_rgba, frames, {r.spec.key: r for r in rendered})

    if not args.no_showcase:
        build_showcase_sheet(rendered, args.showcase, scale=3)

    webp_bytes = OUT_WEBP.stat().st_size
    print(
        f"[world_props] Built {len(rendered)} frames -> {OUT_WEBP.relative_to(ROOT)} "
        f"({atlas_w}x{atlas_h}, {webp_bytes:,} bytes, lossless exact=True, 2px gutter verified)"
    )
    print(f"[world_props] Manifest -> {OUT_JSON.relative_to(ROOT)}")
    if not args.no_showcase:
        print(f"[world_props] Showcase -> {args.showcase}")


if __name__ == "__main__":
    main()
