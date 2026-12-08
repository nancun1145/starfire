#!/usr/bin/env python3
"""Build Option A AoE2:DE Layer 3 Ocean Scenes (Land & Ocean, 640x360 lossless WebP).

Generates:
  - assets/maps/world_ocean_scene_land.webp   (Sunlit Mediterranean coastal breakwater & headland)
  - assets/maps/world_ocean_scene_ocean.webp  (Bioluminescent deep-sea basalt quay & trade canyon)

Visual Benchmark: Option A (Age of Empires II: Definitive Edition + subtle micro-pixelation,
144 rich colors, ZERO harsh thick dark/black outlines, 0.00% warm/orange leakage in Ocean).

Pipeline:
  1. Render full coastal terrain, water/caustics, painterly flora, and architectural stone/basalt
     quay at 2x supersampled HD (1280x720) with NW directional lighting, raymarched cast shadows,
     and soft ambient-occlusion contact shading (no black marker outlines!).
  2. Preserve exact 1:1 layout alignment with js/world/layer3_district.js:
       - Lighthouse / sonar plinth centered at (126, 106) for tower at (128, 108)
       - Main stone/basalt pier deck & cargo slip covering dockhouse (192, 168), crates (238, 184)
         & (194, 212), and all 3 dockworker patrol lanes
       - Wide open navigable sea lane (x=260..600, y=120..330) for fleet & bounty hotspots
       - All 7 Ocean channel guide beacons centered directly on OCEAN_BUOYS coordinates
  3. Crisp Lanczos 1280x720 -> 640x360 downscale + subtle highlight-biased micro-crispness
  4. Option A subtle micro-pixel grain + rich 144-color chroma-weighted LAB k-means quantization
  5. Strict 0.00% warm/orange purity verification on world_ocean_scene_ocean.webp

Usage:
  python3 tools/harmonize_ocean_scenes.py
  python3 tools/harmonize_ocean_scenes.py --preview /path/to/preview.png
"""
import argparse
import math
import os
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(TOOLS_DIR)
MAPS_DIR = os.path.join(ROOT_DIR, "assets", "maps")
sys.path.insert(0, TOOLS_DIR)

from aseprite_grade import BAYER_4X4  # noqa: E402

TARGET_W = 640
TARGET_H = 360
SS = 2  # 2x supersampled painterly render (1280x720 -> crisp Lanczos 640x360)
HD_W = TARGET_W * SS
HD_H = TARGET_H * SS


# =============================================================================
# Noise, Geometry & Physically Motivated Relief Shading Utilities
# =============================================================================
def smoothstep(e0, e1, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / np.maximum(e1 - e0, 1e-6), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def value_noise_2d(xx: np.ndarray, yy: np.ndarray, scale: float, seed: int) -> np.ndarray:
    gx = xx / scale
    gy = yy / scale
    ix = np.floor(gx).astype(np.int64)
    iy = np.floor(gy).astype(np.int64)
    fx = gx - ix
    fy = gy - iy
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)

    def h2(px, py):
        n = (px * 374761393 + py * 668265263 + seed * 1442695041) & 0xFFFFFFFF
        n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
        return ((n ^ (n >> 16)) & 0xFFFFFF).astype(np.float32) / float(0xFFFFFF)

    v00 = h2(ix, iy)
    v10 = h2(ix + 1, iy)
    v01 = h2(ix, iy + 1)
    v11 = h2(ix + 1, iy + 1)
    a = v00 * (1.0 - ux) + v10 * ux
    b = v01 * (1.0 - ux) + v11 * ux
    return a * (1.0 - uy) + b * uy


def fbm2d(xx: np.ndarray, yy: np.ndarray, scale: float, octaves: int = 4, seed: int = 0) -> np.ndarray:
    total = np.zeros_like(xx, dtype=np.float32)
    amp = 0.5
    norm = 0.0
    freq = 1.0
    for o in range(octaves):
        total += value_noise_2d(xx * freq, yy * freq, scale, seed + o * 97) * amp
        norm += amp
        amp *= 0.5
        freq *= 2.03
    return total / max(norm, 1e-6)


def ridged_multifractal(
    xx: np.ndarray, yy: np.ndarray, scale: float, octaves: int = 4, sharpness: float = 1.5, seed: int = 0
) -> np.ndarray:
    total = np.zeros_like(xx, dtype=np.float32)
    amp = 0.5
    norm = 0.0
    freq = 1.0
    for o in range(octaves):
        n = value_noise_2d(xx * freq, yy * freq, scale, seed + o * 131)
        r = (1.0 - np.abs(n * 2.0 - 1.0)) ** sharpness
        total += r * amp
        norm += amp
        amp *= 0.5
        freq *= 2.05
    return total / max(norm, 1e-6)


def catmull_rom_chain(pts, seg_steps: int = 12) -> np.ndarray:
    pts = [np.array(p, dtype=np.float32) for p in pts]
    ext = [pts[0]] + pts + [pts[-1]]
    out = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for s in range(seg_steps):
            t = s / float(seg_steps)
            t2, t3 = t * t, t * t * t
            c = 0.5 * (
                (2.0 * p1)
                + (-p0 + p2) * t
                + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
                + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
            )
            out.append(c)
    out.append(pts[-1])
    return np.array(out, dtype=np.float32)


def dist_to_polyline(xx: np.ndarray, yy: np.ndarray, poly: np.ndarray) -> np.ndarray:
    d2 = np.full(xx.shape, 1e12, dtype=np.float32)
    for i in range(len(poly) - 1):
        ax, ay = float(poly[i, 0]), float(poly[i, 1])
        bx, by = float(poly[i + 1, 0]), float(poly[i + 1, 1])
        vx, vy = bx - ax, by - ay
        l2 = max(vx * vx + vy * vy, 1e-6)
        t = np.clip(((xx - ax) * vx + (yy - ay) * vy) / l2, 0.0, 1.0)
        dx = xx - (ax + t * vx)
        dy = yy - (ay + t * vy)
        d2 = np.minimum(d2, dx * dx + dy * dy)
    return np.sqrt(d2)


def compute_normals_and_shading(
    elev: np.ndarray,
    z_scale: float = 88.0,
    azimuth_deg: float = 315.0,
    altitude_deg: float = 38.0,
    shadow_steps: int = 30,
    shadow_step_px: float = 1.6,
    pixel_step: float = 1.0,
):
    # Mild C1 smoothing removes any 1px gradient spike while keeping crisp terraced rock ledges
    elev_s = cv2.GaussianBlur(elev.astype(np.float32), (0, 0), sigmaX=0.85, sigmaY=0.85)
    gy, gx = np.gradient(elev_s * z_scale, pixel_step)
    nx = -gx
    ny = -gy
    nz = np.ones_like(elev_s, dtype=np.float32)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-6)
    nx *= inv
    ny *= inv
    nz *= inv
    slope = np.clip(np.sqrt(gx * gx + gy * gy) / 4.2, 0.0, 1.0)

    az = math.radians(azimuth_deg)
    al = math.radians(altitude_deg)
    lx = math.cos(al) * math.cos(az)
    ly = math.cos(al) * math.sin(az)
    lz = math.sin(al)
    ndotl = np.clip(nx * lx + ny * ly + nz * lz, 0.0, 1.0)

    # Soft horizon raymarching cast shadow
    h, w = elev_s.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dx_s = lx / max(math.hypot(lx, ly), 1e-6) * shadow_step_px
    dy_s = ly / max(math.hypot(lx, ly), 1e-6) * shadow_step_px
    dz_s = math.tan(al) * (shadow_step_px * pixel_step) / z_scale

    max_occ = np.zeros_like(elev_s, dtype=np.float32)
    for step in range(1, shadow_steps + 1):
        sx = np.clip(np.round(xx + dx_s * step).astype(np.int32), 0, w - 1)
        sy = np.clip(np.round(yy + dy_s * step).astype(np.int32), 0, h - 1)
        occ = elev_s[sy, sx] - (elev_s + dz_s * step)
        max_occ = np.maximum(max_occ, occ)
    cast_shadow = 1.0 - smoothstep(0.005, 0.055, max_occ)
    cast_shadow = cv2.GaussianBlur(cast_shadow, (0, 0), sigmaX=1.4, sigmaY=1.4)

    # Local concavity ambient occlusion
    blur_e = cv2.GaussianBlur(elev_s, (0, 0), sigmaX=5.0, sigmaY=5.0)
    ao = np.clip(1.0 - np.maximum(blur_e - elev_s, 0.0) * 1.45, 0.74, 1.0)
    return nx, ny, nz, slope, ndotl, cast_shadow, ao


def soft_terrace(val: np.ndarray, steps: float = 4.5, sharpness: float = 0.24) -> np.ndarray:
    """Smooth C1-continuous terraced plateau function (sculpted rock steps with ZERO 1px black contour artifacts!)."""
    k = val * steps
    base = np.floor(k)
    frac = k - base
    # Smoothly transition over [0.5 - sharpness, 0.5 + sharpness] instead of a discontinuous jump!
    smooth_frac = smoothstep(0.5 - sharpness, 0.5 + sharpness, frac)
    return (base + smooth_frac) / steps


def soft_alpha_blend_disk(img: np.ndarray, cx: float, cy: float, rx: float, ry: float, color: np.ndarray, alpha: float, feather: float = 0.28):
    hh, ww, _ = img.shape
    x0 = max(0, int(math.floor(cx - rx - 2)))
    x1 = min(ww, int(math.ceil(cx + rx + 3)))
    y0 = max(0, int(math.floor(cy - ry - 2)))
    y1 = min(hh, int(math.ceil(cy + ry + 3)))
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    r = np.sqrt(((xx - cx) / max(rx, 0.5)) ** 2 + ((yy - cy) / max(ry, 0.5)) ** 2)
    w = (1.0 - smoothstep(1.0 - feather, 1.0 + 0.05, r)) * alpha
    w3 = w[:, :, None]
    img[y0:y1, x0:x1] = img[y0:y1, x0:x1] * (1.0 - w3) + color[None, None, :] * w3


# =============================================================================
# Painterly 2x Supersampled Mediterranean Trees & Scrub (ZERO Black Outlines!)
# =============================================================================
def draw_aoe2_tree_2x(img: np.ndarray, cx_640: float, cy_640: float, kind: str, rng: np.random.Generator, scale: float = 1.0):
    """Render AoE2:DE painterly Mediterranean olive/oak, stone pine, cypress, or coastal shrub at 2x HD.
    Zero black outlines — volume comes purely from NW golden sunlight, dappled cluster shading, and soft ground AO!"""
    hh, ww, _ = img.shape
    cx = cx_640 * SS
    cy = cy_640 * SS
    sc = scale * SS * 1.08

    # 1. Soft elliptical cast shadow stretching toward SE (315 deg sun -> shadow at +dx, +dy)
    sh_rx = (10.5 if kind != "cypress" else 5.5) * sc
    sh_ry = (5.8 if kind != "cypress" else 3.4) * sc
    sh_x = cx + (5.2 if kind != "cypress" else 4.2) * sc
    sh_y = cy + (2.0 if kind != "cypress" else 1.5) * sc
    x0 = max(0, int(math.floor(sh_x - sh_rx - 2)))
    x1 = min(ww, int(math.ceil(sh_x + sh_rx + 3)))
    y0 = max(0, int(math.floor(sh_y - sh_ry - 2)))
    y1 = min(hh, int(math.ceil(sh_y + sh_ry + 3)))
    if x1 > x0 and y1 > y0:
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        r = np.sqrt(((xx - sh_x) / sh_rx) ** 2 + ((yy - sh_y) / sh_ry) ** 2)
        sw = (1.0 - smoothstep(0.45, 1.05, r)) * 0.34
        img[y0:y1, x0:x1] *= (1.0 - sw[:, :, None] * np.array([1.05, 0.98, 0.86]))

    if kind == "shrub":
        puffs = [
            (-3.2, -1.8, 3.8, 2.8),
            (2.8, -1.5, 3.4, 2.6),
            (0.0, -3.2, 4.0, 3.0),
        ]
        pal = [
            np.array([182.0, 170.0, 82.0]),
            np.array([136.0, 142.0, 58.0]),
            np.array([86.0, 100.0, 44.0]),
            np.array([56.0, 68.0, 34.0]),
        ]
    elif kind == "cypress":
        tx0, tx1 = max(0, int(cx - 1.2 * sc)), min(ww, int(cx + 1.4 * sc))
        ty0, ty1 = max(0, int(cy - 3.5 * sc)), min(hh, int(cy + 1.2 * sc))
        if tx1 > tx0 and ty1 > ty0:
            img[ty0:ty1, tx0:tx1] = np.array([86.0, 64.0, 44.0])
        puffs = [
            (0.0, -5.5, 4.2, 4.6),
            (-0.8, -9.5, 3.9, 4.5),
            (0.7, -10.0, 3.6, 4.2),
            (-0.4, -14.2, 3.2, 4.0),
            (0.4, -15.0, 2.9, 3.8),
            (0.0, -19.2, 2.3, 3.5),
            (0.0, -23.0, 1.5, 2.6),
        ]
        pal = [
            np.array([124.0, 146.0, 62.0]),
            np.array([84.0, 110.0, 48.0]),
            np.array([54.0, 78.0, 38.0]),
            np.array([34.0, 52.0, 30.0]),
        ]
    elif kind == "pine":
        tx0, tx1 = max(0, int(cx - 1.8 * sc)), min(ww, int(cx + 2.0 * sc))
        ty0, ty1 = max(0, int(cy - 11.0 * sc)), min(hh, int(cy + 1.5 * sc))
        if tx1 > tx0 and ty1 > ty0:
            yy_t, xx_t = np.mgrid[ty0:ty1, tx0:tx1].astype(np.float32)
            lit = np.clip(0.6 - (xx_t - cx) / max(3.0 * sc, 1.0), 0.0, 1.0)
            trunk_c = np.array([76.0, 54.0, 38.0]) * (1.0 - lit[:, :, None]) + np.array([138.0, 102.0, 68.0]) * lit[:, :, None]
            img[ty0:ty1, tx0:tx1] = trunk_c
        puffs = [
            (-5.8, -11.5, 5.2, 3.4),
            (5.5, -11.0, 5.0, 3.3),
            (0.0, -10.2, 6.0, 3.6),
            (-4.2, -14.8, 5.6, 3.8),
            (4.0, -14.5, 5.4, 3.7),
            (-1.2, -16.8, 6.2, 4.0),
            (1.6, -16.2, 5.2, 3.5),
            (-0.8, -19.2, 4.4, 3.0),
        ]
        pal = [
            np.array([158.0, 160.0, 68.0]),
            np.array([106.0, 124.0, 50.0]),
            np.array([66.0, 88.0, 38.0]),
            np.array([42.0, 58.0, 30.0]),
        ]
    else:
        tx0, tx1 = max(0, int(cx - 2.2 * sc)), min(ww, int(cx + 2.4 * sc))
        ty0, ty1 = max(0, int(cy - 8.5 * sc)), min(hh, int(cy + 1.5 * sc))
        if tx1 > tx0 and ty1 > ty0:
            yy_t, xx_t = np.mgrid[ty0:ty1, tx0:tx1].astype(np.float32)
            lit = np.clip(0.55 - (xx_t - cx) / max(3.5 * sc, 1.0), 0.0, 1.0)
            trunk_c = np.array([72.0, 52.0, 36.0]) * (1.0 - lit[:, :, None]) + np.array([132.0, 98.0, 66.0]) * lit[:, :, None]
            img[ty0:ty1, tx0:tx1] = trunk_c
        puffs = [
            (-5.2, -8.8, 5.2, 4.4),
            (5.0, -8.4, 5.0, 4.2),
            (0.0, -7.8, 5.6, 4.4),
            (-4.8, -13.2, 5.4, 4.6),
            (4.6, -12.6, 5.2, 4.4),
            (-0.5, -14.2, 5.8, 4.8),
            (-2.6, -16.8, 4.6, 3.8),
            (2.2, -16.2, 4.2, 3.6),
        ]
        warm_shift = float(rng.uniform(-0.10, 0.45))
        pal = [
            np.array([188.0 + 20.0 * warm_shift, 162.0 + 2.0 * warm_shift, 70.0 - 10.0 * warm_shift]),
            np.array([142.0 + 18.0 * warm_shift, 134.0 - 2.0 * warm_shift, 52.0 - 6.0 * warm_shift]),
            np.array([88.0 + 12.0 * warm_shift, 94.0, 40.0]),
            np.array([54.0, 62.0, 32.0]),
        ]

    puffs_sorted = sorted(puffs, key=lambda p: (p[1], p[0]))
    for ox, oy, rx, ry in puffs_sorted:
        px = cx + ox * sc + float(rng.uniform(-0.7, 0.7)) * sc
        py = cy + oy * sc + float(rng.uniform(-0.5, 0.5)) * sc
        rxs = rx * sc
        rys = ry * sc
        bx0 = max(0, int(math.floor(px - rxs - 2)))
        bx1 = min(ww, int(math.ceil(px + rxs + 3)))
        by0 = max(0, int(math.floor(py - rys - 2)))
        by1 = min(hh, int(math.ceil(py + rys + 3)))
        if bx1 <= bx0 or by1 <= by0:
            continue

        yy, xx = np.mgrid[by0:by1, bx0:bx1].astype(np.float32)
        dx = (xx - px) / max(rxs, 1.0)
        dy = (yy - py) / max(rys, 1.0)
        r2 = dx * dx + dy * dy

        leaf_n = value_noise_2d(xx, yy, scale=max(2.6, 2.2 * sc), seed=int(rng.integers(1, 99999)))
        leaf_fine = value_noise_2d(xx, yy, scale=max(1.4, 1.15 * sc), seed=int(rng.integers(1, 99999)))
        edge_r = np.sqrt(r2) + (leaf_n - 0.5) * 0.30 + (leaf_fine - 0.5) * 0.16
        mask = 1.0 - smoothstep(0.84, 1.04, edge_r)
        if not np.any(mask > 0.02):
            continue

        glob_lit = -(px - cx) / max(11.0 * sc, 1.0) * 0.45 - (py - (cy - 12.0 * sc)) / max(14.0 * sc, 1.0) * 0.42
        local_lit = -dx * 0.55 - dy * 0.55 + np.sqrt(np.maximum(1.0 - np.minimum(r2, 1.0), 0.0)) * 0.35
        dapple = (leaf_n - 0.5) * 0.55 + (leaf_fine - 0.5) * 0.32
        sun = np.clip(0.46 + glob_lit * 0.32 + local_lit * 0.42 + dapple * 0.45, 0.0, 1.0)

        col = np.zeros((by1 - by0, bx1 - bx0, 3), dtype=np.float32)
        for c in range(3):
            col[:, :, c] = np.interp(sun, [0.0, 0.34, 0.66, 1.0], [pal[3][c], pal[2][c], pal[1][c], pal[0][c]])

        w3 = mask[:, :, None]
        img[by0:by1, bx0:bx1] = img[by0:by1, bx0:bx1] * (1.0 - w3) + col * w3


def draw_iso_crate_2x(img: np.ndarray, cx_640: float, cy_640: float, size: float = 1.0):
    """Crisp isometric 3D oak cargo crate with sunlit top & shaded faces (zero black outline!)."""
    hh, ww, _ = img.shape
    cx, cy = int(round(cx_640 * SS)), int(round(cy_640 * SS))
    rx, ry, h = int(round(5.0 * SS * size)), int(round(2.7 * SS * size)), int(round(4.6 * SS * size))

    soft_alpha_blend_disk(img, cx + 4.0, cy + 3.0, rx * 1.35, ry * 1.4, np.array([56.0, 46.0, 34.0]), 0.32, feather=0.5)

    top_poly = np.array([[cx, cy - h - ry], [cx + rx, cy - h], [cx, cy - h + ry], [cx - rx, cy - h]], dtype=np.int32)
    left_poly = np.array([[cx - rx, cy - h], [cx, cy - h + ry], [cx, cy + ry], [cx - rx, cy]], dtype=np.int32)
    right_poly = np.array([[cx, cy - h + ry], [cx + rx, cy - h], [cx + rx, cy], [cx, cy + ry]], dtype=np.int32)

    for poly, col in [
        (left_poly, np.array([156.0, 114.0, 68.0])),
        (right_poly, np.array([112.0, 78.0, 46.0])),
        (top_poly, np.array([204.0, 164.0, 108.0])),
    ]:
        m = np.zeros((hh, ww), dtype=np.uint8)
        cv2.fillPoly(m, [poly], 1)
        img[m > 0] = col
    # Subtle inner plank groove lines
    cv2.line(img, (cx - rx + 1, cy - h), (cx, cy - h + ry - 1), (222.0, 184.0, 128.0), 1, cv2.LINE_AA)
    cv2.line(img, (cx, cy - h + ry), (cx, cy + ry), (92.0, 64.0, 38.0), 1, cv2.LINE_AA)


# =============================================================================
# Painterly 2x Supersampled Stone Pier & Lighthouse Plinth (Land — ZERO Black Outlines!)
# =============================================================================
def draw_stone_pier_and_lighthouse_2x(img: np.ndarray):
    """Painterly AoE2:DE sunlit Mediterranean limestone breakwater, ashlar quay, cargo slip,
    warm weathered bollards/crates, and circular lighthouse foundation at 2x HD (1280x720)."""
    hh, ww, _ = img.shape
    yy, xx = np.mgrid[0:hh, 0:ww].astype(np.float32)
    stone_tex = fbm2d(xx, yy, scale=14.0, octaves=3, seed=712)
    stone_grain = value_noise_2d(xx, yy, scale=3.2, seed=719)

    c_top_hi = np.array([238.0, 224.0, 190.0])
    c_top_mid = np.array([220.0, 202.0, 164.0])
    c_top_lo = np.array([196.0, 178.0, 140.0])
    c_side_lit = np.array([174.0, 152.0, 116.0])
    c_side_dk = np.array([116.0, 100.0, 76.0])
    c_mortar = np.array([130.0, 114.0, 88.0])
    c_moss = np.array([78.0, 112.0, 72.0])

    apron_top = np.array([[104, 110], [156, 120], [148, 154], [98, 138]], dtype=np.int32) * SS
    pier_top = np.array([[138, 128], [272, 180], [258, 208], [124, 154]], dtype=np.int32) * SS
    finger_top = np.array([[194, 178], [226, 190], [210, 226], [178, 214]], dtype=np.int32) * SS
    parapet_top = np.array([[140, 124], [276, 176], [272, 185], [136, 133]], dtype=np.int32) * SS

    # 1. Sculpted interlocking Mediterranean limestone breakwater boulders along outer NE seawall
    rng = np.random.default_rng(772)
    boulder_mask = np.zeros((hh, ww), dtype=np.uint8)
    boulders = []
    for t in np.linspace(0.05, 0.99, 32):
        bx = (142.0 + t * 134.0 + rng.uniform(-2.0, 3.0)) * SS
        by = (124.0 + t * 52.0 + rng.uniform(-2.6, 2.2)) * SS
        br = float(rng.uniform(4.2, 6.8)) * SS
        boulders.append((bx, by, br, float(rng.uniform(0.0, 6.28))))
        cv2.circle(boulder_mask, (int(round(bx)), int(round(by))), int(round(br)), 1, -1)

    d_b = cv2.distanceTransform(1 - boulder_mask, cv2.DIST_L2, 5).astype(np.float32)
    foam_n = fbm2d(xx, yy, scale=12.0, octaves=3, seed=775)
    b_foam = np.clip((1.0 - smoothstep(0.5, 4.8 + foam_n * 4.5, d_b)) * (0.45 + 0.55 * foam_n), 0.0, 0.80)
    b_foam *= (boulder_mask == 0)
    img[:] = img * (1.0 - b_foam[:, :, None]) + np.array([234.0, 248.0, 248.0]) * b_foam[:, :, None]

    sh_b = cv2.GaussianBlur(boulder_mask.astype(np.float32), (0, 0), sigmaX=3.2, sigmaY=2.8)
    sh_b = np.clip(sh_b * (boulder_mask == 0), 0.0, 1.0) * 0.28
    img[:] *= (1.0 - sh_b[:, :, None])

    for bx, by, br, ang_b in boulders:
        x0 = max(0, int(math.floor(bx - br - 2)))
        x1 = min(ww, int(math.ceil(bx + br + 3)))
        y0 = max(0, int(math.floor(by - br - 2)))
        y1 = min(hh, int(math.ceil(by + br + 3)))
        if x1 <= x0 or y1 <= y0:
            continue
        sub_y, sub_x = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        dx = (sub_x - bx) / br
        dy = (sub_y - by) / (br * 0.82)
        rn = np.sqrt(dx * dx + dy * dy) + (stone_tex[y0:y1, x0:x1] - 0.5) * 0.28
        m = 1.0 - smoothstep(0.84, 1.04, rn)
        if not np.any(m > 0.02):
            continue
        sun = np.clip(0.50 - dx * 0.48 - dy * 0.46 + (stone_grain[y0:y1, x0:x1] - 0.5) * 0.25, 0.0, 1.0)
        b_col = np.zeros((y1 - y0, x1 - x0, 3), dtype=np.float32)
        for c in range(3):
            b_col[:, :, c] = np.interp(sun, [0.0, 0.45, 1.0], [108.0 - c * 11.0, 162.0 - c * 14.0, 214.0 - c * 16.0])
        b_col[:, :, 0] *= 1.03
        b_col[:, :, 1] *= 1.00
        b_col[:, :, 2] *= 0.90
        w3 = m[:, :, None]
        img[y0:y1, x0:x1] = img[y0:y1, x0:x1] * (1.0 - w3) + b_col * w3

    def draw_masonry_prism_2x(poly_top, height_px_640: int, top_tint: float = 1.0, has_waterline: bool = True):
        height_px = height_px_640 * SS
        top_mask = np.zeros((hh, ww), dtype=np.uint8)
        cv2.fillPoly(top_mask, [poly_top], 1)

        side_mask = np.zeros((hh, ww), dtype=np.uint8)
        side_depth = np.zeros((hh, ww), dtype=np.float32)
        for dy in range(1, height_px + 1):
            m = np.zeros((hh, ww), dtype=np.uint8)
            cv2.fillPoly(m, [poly_top + np.array([[0, dy]], dtype=np.int32)], 1)
            new_s = (m > 0) & (top_mask == 0) & (side_mask == 0)
            side_mask[new_s] = 1
            side_depth[new_s] = dy / float(height_px)

        full_m = ((top_mask > 0) | (side_mask > 0)).astype(np.uint8)

        # Soft ambient-occlusion shadow / water reflection beneath the stone prism (ZERO hard black outline!)
        if has_waterline:
            refl_mask = np.zeros((hh, ww), dtype=np.float32)
            for dy in range(height_px + 1, height_px + 14):
                tmp = np.zeros((hh, ww), dtype=np.uint8)
                cv2.fillPoly(tmp, [poly_top + np.array([[2, dy]], dtype=np.int32)], 1)
                fade = 1.0 - (dy - height_px) / 14.0
                refl_mask = np.maximum(refl_mask, tmp.astype(np.float32) * fade)
            refl_mask = cv2.GaussianBlur(refl_mask, (0, 0), sigmaX=2.4, sigmaY=2.2) * (full_m == 0)
            img[:] *= (1.0 - refl_mask[:, :, None] * np.array([0.40, 0.32, 0.22]))
        else:
            ao_m = cv2.GaussianBlur(full_m.astype(np.float32), (0, 0), sigmaX=3.2, sigmaY=2.8) * (full_m == 0)
            img[:] *= (1.0 - ao_m[:, :, None] * 0.28)

        # East-facing vs south-west-facing 3D flank differentiation using right-most vertex x
        east_x = float(poly_top[2, 0])  # vertex between SW long flank & SE short headwall
        sy, sx = np.nonzero(side_mask)
        if len(sy) > 0:
            d = side_depth[sy, sx]
            px_d = (d * height_px).astype(np.int32)
            course = px_d // 7
            is_j = ((px_d % 7) == 0) | (((sx + course * 9) % 18) == 0)
            block_hash = (((course * 73856093) ^ (((sx + course * 9) // 18) * 19349663)) & 255).astype(np.float32) / 255.0
            # Shaded east-facing end wall is slightly cooler & deeper than sunlit SW flank
            east_shade = np.where(sx > east_x, 0.80, 1.0).astype(np.float32)
            base = c_side_lit[None, :] * (1.0 - d[:, None] * 0.44) + c_side_dk[None, :] * (d[:, None] * 0.44)
            base *= east_shade[:, None] * (0.92 + 0.16 * block_hash[:, None]) + (stone_grain[sy, sx, None] - 0.5) * 0.07
            if has_waterline:
                moss_w = smoothstep(0.70, 1.0, d)[:, None] * (0.30 + 0.32 * stone_tex[sy, sx, None])
                base = base * (1.0 - moss_w) + c_moss[None, :] * moss_w
            base = np.where(is_j[:, None], base * 0.70 + c_mortar[None, :] * 0.30, base)
            lip_ao = 1.0 - (1.0 - smoothstep(0.0, 0.18, d)) * 0.20
            img[sy, sx] = np.clip(base * lip_ao[:, None], 0.0, 255.0)

        # Top sunlit Mediterranean limestone flagstones
        ang = math.radians(-21.0)
        ca, sa = math.cos(ang), math.sin(ang)
        ty, tx = np.nonzero(top_mask)
        if len(ty) > 0:
            u = tx * ca - ty * sa
            v = tx * sa + ty * ca
            row = np.floor(v / 11.0).astype(np.int64)
            u_shift = u + (row % 2) * 9.0
            col_i = np.floor(u_shift / 18.0).astype(np.int64)
            in_u = u_shift % 18.0
            in_v = v % 11.0
            h_hash = (((row * 73856093) ^ (col_i * 19349663)) & 255).astype(np.float32) / 255.0

            tile_c = np.where(
                h_hash[:, None] > 0.66,
                c_top_hi[None, :],
                np.where(h_hash[:, None] > 0.28, c_top_mid[None, :], c_top_lo[None, :]),
            )
            tile_c = tile_c * (0.94 + 0.12 * stone_tex[ty, tx, None]) + (stone_grain[ty, tx, None] - 0.5) * 10.0
            is_seam = (in_u < 1.35) | (in_v < 1.35)
            is_bevel = ((in_u >= 1.35) & (in_u < 2.6)) | ((in_v >= 1.35) & (in_v < 2.5))
            tile_c = np.where(is_bevel[:, None], tile_c * 1.045, tile_c)
            tile_c = np.where(is_seam[:, None], tile_c * 0.72 + c_mortar[None, :] * 0.28, tile_c)
            img[ty, tx] = np.clip(tile_c * top_tint, 0.0, 255.0)

        er_top = cv2.erode(top_mask, np.ones((3, 3), np.uint8), iterations=1)
        top_edge = (top_mask > 0) & (er_top == 0)
        img[top_edge] = np.clip(img[top_edge] * 1.07 + np.array([8.0, 6.0, 2.0]), 0.0, 255.0)

        er_side = cv2.erode(side_mask, np.ones((3, 3), np.uint8), iterations=1)
        side_rim = (side_mask > 0) & (er_side == 0) & (side_depth > 0.85)
        img[side_rim] *= 0.84

    draw_masonry_prism_2x(apron_top, height_px_640=8, top_tint=0.99, has_waterline=False)
    draw_masonry_prism_2x(finger_top, height_px_640=10, top_tint=0.98, has_waterline=True)
    draw_masonry_prism_2x(pier_top, height_px_640=12, top_tint=1.00, has_waterline=True)
    draw_masonry_prism_2x(parapet_top, height_px_640=5, top_tint=1.04, has_waterline=False)

    # 2. Weathered oak mooring bollards along pier & cargo slip
    for bx6, by6 in [(164, 167), (202, 181), (242, 197), (260, 192), (190, 214), (208, 220)]:
        bx, by = bx6 * SS, by6 * SS
        soft_alpha_blend_disk(img, bx + 4, by + 2, 5.5, 2.6, np.array([58.0, 48.0, 36.0]), 0.34, feather=0.5)
        img[by - 8 : by + 2, bx - 3 : bx + 3] = np.array([104.0, 76.0, 52.0])
        img[by - 8 : by + 2, bx - 3 : bx] = np.array([148.0, 114.0, 78.0])
        img[by - 10 : by - 7, bx - 3 : bx + 3] = np.array([184.0, 152.0, 110.0])

    # 3. Crisp isometric 3D oak cargo crates at pier shoulder
    draw_iso_crate_2x(img, 156, 145, size=0.88)
    draw_iso_crate_2x(img, 151, 150, size=0.96)
    draw_iso_crate_2x(img, 161, 153, size=0.84)

    # 4. Circular Two-Tier Sunlit Stone Lighthouse Foundation centered at (126, 106) -> tower at (128, 108)
    lcx, lcy = 126.0 * SS, 106.0 * SS
    for tier_rx6, tier_ry6, tier_h6, y_off6, tint in [(27.5, 17.5, 10, 4, 0.96), (20.5, 13.2, 8, -4, 1.03)]:
        trx, try_, th, y_off = tier_rx6 * SS, tier_ry6 * SS, tier_h6 * SS, y_off6 * SS
        soft_alpha_blend_disk(img, lcx + 9.0, lcy + y_off + th + 3.0, trx + 4.0, try_ + 2.5, np.array([54.0, 48.0, 34.0]), 0.32, feather=0.45)

        for dy in range(th, 0, -1):
            m = (((xx - lcx) / trx) ** 2 + ((yy - (lcy + y_off + dy)) / try_) ** 2) <= 1.0
            d = dy / float(th)
            wy_i, wx_i = np.nonzero(m)
            if len(wy_i) > 0:
                ang_lit = np.clip(0.55 - (wx_i - lcx) / (trx * 1.35), 0.0, 1.0)
                col = c_side_dk[None, :] * (1.0 - ang_lit[:, None]) + c_top_mid[None, :] * ang_lit[:, None]
                is_j = (dy % 7 == 0) | (((wx_i + (dy // 7) * 7) % 16) == 0)
                col = np.where(is_j[:, None], col * 0.74 + c_mortar[None, :] * 0.26, col)
                col *= (0.96 - d * 0.14)
                img[wy_i, wx_i] = np.clip(col, 0.0, 255.0)

        top_r2 = ((xx - lcx) / trx) ** 2 + ((yy - (lcy + y_off)) / try_) ** 2
        ty, tx = np.nonzero(top_r2 <= 1.0)
        if len(ty) > 0:
            r = np.sqrt(top_r2[ty, tx])
            ang_p = np.arctan2(ty - (lcy + y_off), tx - lcx)
            radial_block = ((np.floor((ang_p + math.pi) / (math.pi / 8.0)).astype(np.int32) + (r > 0.55).astype(np.int32)) % 2) == 0
            sun_rim = ((tx - lcx) + (ty - (lcy + y_off))) < 6.0
            col = np.where(
                (r > 0.85)[:, None],
                np.where(sun_rim[:, None], c_top_hi[None, :] * 1.04, c_side_lit[None, :]),
                np.where(
                    (r > 0.80)[:, None],
                    c_mortar[None, :] * 1.05,
                    np.where(radial_block[:, None], c_top_hi[None, :], c_top_mid[None, :]),
                ),
            )
            col *= (0.95 + 0.10 * stone_tex[ty, tx, None]) * tint
            img[ty, tx] = np.clip(col, 0.0, 255.0)

    r_in = np.sqrt(((xx - lcx) / (8.5 * SS)) ** 2 + ((yy - (lcy - 4.0 * SS)) / (5.5 * SS)) ** 2)
    img[(r_in <= 1.0) & (r_in > 0.68)] = c_side_dk * 1.05
    img[r_in <= 0.68] = np.array([164.0, 152.0, 128.0])

    for s in range(4):
        sx0 = (132 + s * 2) * SS
        sy0 = (120 + s * 3) * SS
        img[sy0 : sy0 + 7, sx0 : sx0 + 26] = c_top_hi if s % 2 == 0 else c_top_mid
        img[sy0 + 5 : sy0 + 7, sx0 : sx0 + 26] = c_side_lit
        img[sy0 + 7 : sy0 + 8, sx0 : sx0 + 26] = c_mortar


# =============================================================================
# Painterly 2x Supersampled Land Ocean Scene (world_ocean_scene_land.webp)
# =============================================================================
def render_ocean_scene_land_hd() -> np.ndarray:
    yy_hd, xx_hd = np.mgrid[0:HD_H, 0:HD_W].astype(np.float32)
    xx = xx_hd / float(SS)
    yy = yy_hd / float(SS)

    warp_x = (fbm2d(xx, yy, scale=68.0, octaves=4, seed=601) - 0.5) * 32.0
    warp_y = (fbm2d(xx, yy, scale=68.0, octaves=4, seed=617) - 0.5) * 28.0
    wx, wy = xx + warp_x, yy + warp_y

    headland_sdf = 1.0 - np.sqrt((wx / 206.0) ** 2 + (wy / 182.0) ** 2)
    headland_sdf = np.maximum(
        headland_sdf, 0.42 * (1.0 - np.sqrt(((wx - 122.0) / 84.0) ** 2 + ((wy - 102.0) / 68.0) ** 2))
    )
    cove_sdf = 0.34 * (1.0 - np.sqrt(((wx - 16.0) / 88.0) ** 2 + ((wy - 208.0) / 76.0) ** 2))
    headland_sdf = np.maximum(headland_sdf, cove_sdf)

    iw_x = (fbm2d(xx, yy, scale=32.0, octaves=4, seed=631) - 0.5) * 28.0
    iw_y = (fbm2d(xx, yy, scale=32.0, octaves=4, seed=637) - 0.5) * 26.0
    ixx, iyy = xx + iw_x, yy + iw_y
    isl_n = (fbm2d(xx, yy, scale=18.0, octaves=3, seed=641) - 0.5) * 0.34
    islets = [
        (472, 58, 38, 19, -0.32, 0.54),
        (498, 72, 22, 16, 0.45, 0.42),
        (566, 42, 24, 15, 0.25, 0.50),
        (596, 100, 20, 12, -0.45, 0.44),
        (420, 32, 16, 10, 0.18, 0.38),
    ]
    island_sdf = np.full((HD_H, HD_W), -2.0, dtype=np.float32)
    for ix, iy, rx, ry, rot, pk in islets:
        dx, dy = ixx - ix, iyy - iy
        cr, sr = math.cos(rot), math.sin(rot)
        r = np.sqrt(((dx * cr - dy * sr) / rx) ** 2 + ((dx * sr + dy * cr) / ry) ** 2)
        island_sdf = np.maximum(island_sdf, (1.0 - r) * pk + isl_n)

    land_sdf = np.maximum(headland_sdf, island_sdf)
    land_sdf += (fbm2d(xx, yy, scale=22.0, octaves=3, seed=661) - 0.5) * 0.14

    ridge = ridged_multifractal(xx, yy, scale=40.0, octaves=4, sharpness=1.6, seed=677)
    micro = fbm2d(xx, yy, scale=18.0, octaves=4, seed=691)
    fine_g = fbm2d(xx, yy, scale=7.5, octaves=3, seed=697)

    plateau_h = smoothstep(0.0, 0.18, land_sdf) * 0.38 + smoothstep(0.18, 0.65, land_sdf) * 0.15 + micro * 0.06
    islet_h = smoothstep(0.0, 0.26, island_sdf) * (0.30 + 0.46 * ridge)
    terraced = np.where(island_sdf > headland_sdf, islet_h, plateau_h)
    is_cove = smoothstep(142.0, 186.0, yy) * (1.0 - smoothstep(48.0, 114.0, xx))
    terraced = terraced * (1.0 - is_cove * 0.78)
    terraced += 0.022 * np.sin(terraced * 24.0) * smoothstep(0.04, 0.22, terraced) * (1.0 - smoothstep(0.24, 0.38, terraced))

    elev = np.where(land_sdf > 0.0, np.maximum(terraced, 0.025), land_sdf * 0.5).astype(np.float32)

    # pixel_step=1/SS restores true 1:1 cliff slope sharpness at 2x HD supersampling!
    _, _, _, slope, ndotl, cast_shadow, ao = compute_normals_and_shading(
        elev, z_scale=90.0, azimuth_deg=315.0, altitude_deg=37.0, shadow_steps=44, shadow_step_px=1.6, pixel_step=1.0 / SS
    )

    c_grass_gold = np.array([188.0, 166.0, 82.0], dtype=np.float32)
    c_grass_olive = np.array([148.0, 156.0, 68.0], dtype=np.float32)
    c_grass_lush = np.array([116.0, 134.0, 56.0], dtype=np.float32)
    c_sand = np.array([232.0, 210.0, 152.0], dtype=np.float32)
    c_wet_sand = np.array([186.0, 162.0, 114.0], dtype=np.float32)
    c_cliff_hi = np.array([224.0, 204.0, 162.0], dtype=np.float32)
    c_cliff_mid = np.array([186.0, 166.0, 128.0], dtype=np.float32)
    c_cliff_dk = np.array([138.0, 120.0, 92.0], dtype=np.float32)

    meadow_mix = np.clip(micro * 0.65 + fine_g * 0.35, 0.0, 1.0)
    grass = np.zeros((HD_H, HD_W, 3), dtype=np.float32)
    for c in range(3):
        grass[:, :, c] = np.interp(meadow_mix, [0.18, 0.52, 0.85], [c_grass_lush[c], c_grass_olive[c], c_grass_gold[c]])

    path_pts = catmull_rom_chain([(8, 30), (46, 60), (86, 86), (122, 102)], 10)
    d_path = dist_to_polyline(xx, yy, path_pts)
    path_m = (1.0 - smoothstep(5.5, 11.5, d_path)) * (elev > 0.14)
    road_c = np.array([222.0, 196.0, 142.0]) * (0.92 + 0.16 * fine_g[:, :, None])
    albedo = grass * (1.0 - path_m[:, :, None] * 0.86) + road_c * (path_m[:, :, None] * 0.86)

    beach_w = np.clip((1.0 - smoothstep(0.025, 0.16, elev)) * (0.45 + 0.55 * is_cove), 0.0, 0.96)[:, :, None]
    wet_w = (1.0 - smoothstep(0.025, 0.065, elev))[:, :, None]
    sand_col = c_sand * (1.0 - wet_w * 0.45) + c_wet_sand * (wet_w * 0.45)
    albedo = albedo * (1.0 - beach_w) + sand_col * beach_w

    is_islet = (island_sdf > 0.0).astype(np.float32)
    strata = 0.86 + 0.28 * (0.5 + 0.5 * np.sin(elev * 46.0 + micro * 4.5))
    cliff_base = c_cliff_hi * (1.0 - fine_g[:, :, None] * 0.45) + c_cliff_mid * (fine_g[:, :, None] * 0.45)
    cliff_c = (cliff_base * (1.0 - is_islet[:, :, None] * 0.25) + c_cliff_dk * (is_islet[:, :, None] * 0.25)) * strata[:, :, None]
    cliff_w = np.clip(smoothstep(0.24, 0.52, slope) + is_islet * 0.64 * (1.0 - smoothstep(0.32, 0.46, elev)), 0.0, 0.96)[:, :, None]
    albedo = albedo * (1.0 - cliff_w) + cliff_c * cliff_w

    sun_vis = (0.38 + 0.62 * cast_shadow) * ndotl
    warm_sun = np.array([1.16, 1.10, 0.94], dtype=np.float32)
    cool_shd = np.array([0.52, 0.58, 0.66], dtype=np.float32)
    light = cool_shd[None, None, :] + (warm_sun - cool_shd)[None, None, :] * np.clip(sun_vis * 1.24, 0.0, 1.12)[:, :, None]
    land_rgb = albedo * light * ao[:, :, None]

    # --- Painterly AoE2:DE Sunlit Mediterranean Turquoise-to-Sapphire Open Sea ---
    land_bin = (elev > 0.0).astype(np.uint8)
    dist_land = cv2.distanceTransform(1 - land_bin, cv2.DIST_L2, 5).astype(np.float32) / float(SS)
    shoal_n = (fbm2d(xx, yy, scale=54.0, octaves=4, seed=709) - 0.5) * 34.0
    open_sea_grad = smoothstep(130.0, 590.0, xx * 0.72 + yy * 0.68) * 130.0
    eff_d = np.maximum(dist_land + shoal_n + open_sea_grad * 0.52, 0.0)

    d_stops = np.array([0.0, 16.0, 46.0, 98.0, 178.0, 290.0], dtype=np.float32)
    c_stops = np.array(
        [
            [118.0, 224.0, 214.0],
            [66.0, 196.0, 200.0],
            [38.0, 154.0, 186.0],
            [26.0, 114.0, 164.0],
            [18.0, 82.0, 136.0],
            [13.0, 58.0, 110.0],
        ],
        dtype=np.float32,
    )
    sea_rgb = np.zeros((HD_H, HD_W, 3), dtype=np.float32)
    for c in range(3):
        sea_rgb[:, :, c] = np.interp(eff_d, d_stops, c_stops[:, c])

    shallow_m = 1.0 - smoothstep(8.0, 62.0, dist_land)
    sub_sand = fbm2d(xx, yy, scale=20.0, octaves=3, seed=733)
    sea_rgb += (sub_sand - 0.5)[:, :, None] * shallow_m[:, :, None] * np.array([26.0, 34.0, 24.0])

    swell_lg = fbm2d(xx * 0.34, yy * 1.48, scale=28.0, octaves=4, seed=751)
    swell_md = fbm2d(xx * 0.52 + swell_lg * 10.0, yy * 1.85, scale=13.0, octaves=3, seed=757)
    wave_crest = smoothstep(0.62, 0.86, swell_md) * smoothstep(4.0, 18.0, dist_land)
    wave_trough = smoothstep(0.42, 0.18, swell_md) * smoothstep(4.0, 18.0, dist_land)

    sea_rgb += (swell_lg - 0.5)[:, :, None] * np.array([16.0, 28.0, 32.0])
    sea_rgb += wave_crest[:, :, None] * np.array([28.0, 48.0, 52.0])
    sea_rgb -= wave_trough[:, :, None] * np.array([8.0, 14.0, 18.0])

    sun_path = np.exp(-(((yy - 178.0 - (xx - 340.0) * 0.24) / 112.0) ** 2))
    sea_rgb += sun_path[:, :, None] * np.array([10.0, 22.0, 24.0])

    spark_n = fbm2d(xx * 0.65, yy * 2.4, scale=6.8, octaves=2, seed=769)
    glint = smoothstep(0.73, 0.87, spark_n * 0.62 + swell_md * 0.38) * smoothstep(8.0, 24.0, dist_land)
    glint_w = np.clip(glint * (0.28 + 0.44 * sun_path), 0.0, 0.62)[:, :, None]
    sea_rgb = sea_rgb * (1.0 - glint_w) + np.array([212.0, 242.0, 246.0]) * glint_w

    foam_n = fbm2d(xx, yy, scale=10.5, octaves=3, seed=787)
    surf1 = (1.0 - smoothstep(0.4, 2.2 + foam_n * 2.8, dist_land)) * smoothstep(0.0, 0.5, dist_land)
    surf2 = np.exp(-(((dist_land - (4.8 + foam_n * 1.8)) / 1.4) ** 2)) * smoothstep(0.42, 0.72, foam_n)
    surf_m = np.clip(surf1 * 0.78 + surf2 * 0.36, 0.0, 0.86)[:, :, None]
    sea_rgb = sea_rgb * (1.0 - surf_m) + np.array([236.0, 250.0, 250.0]) * surf_m

    shore_blend = smoothstep(-0.008, 0.012, land_sdf)[:, :, None]
    img = sea_rgb * (1.0 - shore_blend) + land_rgb * shore_blend

    draw_stone_pier_and_lighthouse_2x(img)

    rng = np.random.default_rng(809)
    flora = [
        (22, 26, "oak", 1.18), (54, 22, "pine", 1.08), (86, 28, "cypress", 1.08),
        (106, 36, "cypress", 0.98), (146, 34, "oak", 1.12), (174, 54, "pine", 0.96),
        (134, 52, "shrub", 0.95), (68, 44, "shrub", 0.85), (122, 16, "oak", 0.96),
        (24, 72, "pine", 1.14), (48, 92, "oak", 1.08), (78, 112, "cypress", 1.00),
        (18, 128, "oak", 1.05), (58, 144, "pine", 0.94), (92, 134, "shrub", 0.90),
        (32, 174, "shrub", 0.95), (52, 186, "shrub", 0.80),
        (466, 48, "pine", 0.56), (484, 55, "cypress", 0.52), (566, 36, "pine", 0.48),
        (456, 56, "shrub", 0.55), (558, 44, "shrub", 0.48),
    ]
    flora.sort(key=lambda t: t[1])
    for tx, ty, kind, sc in flora:
        draw_aoe2_tree_2x(img, tx, ty, kind, rng, scale=sc)

    stone_tex = fbm2d(xx, yy, scale=10.0, octaves=2, seed=821)
    for bx6, by6, br6 in [(64, 198, 5.2), (72, 204, 3.2), (38, 232, 6.0), (48, 238, 3.8), (442, 68, 4.2), (544, 54, 4.0)]:
        bx, by, br = bx6 * SS, by6 * SS, br6 * SS
        soft_alpha_blend_disk(img, bx + 3.0, by + 2.5, br * 1.15, br * 0.72, np.array([72.0, 66.0, 50.0]), 0.28, feather=0.5)
        x0, x1 = max(0, int(bx - br - 2)), min(HD_W, int(bx + br + 3))
        y0, y1 = max(0, int(by - br - 2)), min(HD_H, int(by + br + 3))
        sub_y, sub_x = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        dx = (sub_x - bx) / br
        dy = (sub_y - by) / (br * 0.80)
        m = 1.0 - smoothstep(0.84, 1.02, np.sqrt(dx * dx + dy * dy) + (stone_tex[y0:y1, x0:x1] - 0.5) * 0.22)
        sun = np.clip(0.50 - dx * 0.45 - dy * 0.45, 0.0, 1.0)
        bcol = np.zeros((y1 - y0, x1 - x0, 3), dtype=np.float32)
        bcol[:, :, 0] = 114.0 + sun * 92.0
        bcol[:, :, 1] = 104.0 + sun * 84.0
        bcol[:, :, 2] = 84.0 + sun * 68.0
        img[y0:y1, x0:x1] = img[y0:y1, x0:x1] * (1.0 - m[:, :, None]) + bcol * m[:, :, None]

    return np.clip(img, 0.0, 255.0)


# =============================================================================
# Painterly 2x Supersampled Aquatic Flora, Basalt Quay & Channel Beacons (Ocean)
# =============================================================================
def draw_aquatic_flora_2x(img: np.ndarray, cx_640: float, cy_640: float, kind: str, rng: np.random.Generator, scale: float = 1.0):
    """Painterly bioluminescent kelp, sea-fan coral & glowing cyan-pearl sea anemone at 2x HD.
    ZERO harsh black outlines & 0.00% warm/orange leakage!"""
    hh, ww, _ = img.shape
    cx, cy = cx_640 * SS, cy_640 * SS
    sc = scale * SS

    soft_alpha_blend_disk(img, cx + 3.0 * sc, cy + 1.8 * sc, 8.0 * sc, 3.8 * sc, np.array([8.0, 24.0, 42.0]), 0.36, feather=0.55)

    if kind == "kelp":
        hi = np.array([104.0, 224.0, 208.0])
        mid = np.array([44.0, 152.0, 154.0])
        dk = np.array([20.0, 84.0, 100.0])
        for f_off, fh, amp in [(-5.4, 26, 2.8), (-0.4, 33, 2.4), (5.4, 23, 2.6)]:
            steps = int(round(fh * sc))
            for dy in range(steps):
                t = dy / max(float(steps - 1), 1.0)
                sway = math.sin(t * 5.2 + f_off * 0.7) * amp * sc
                px = cx + f_off * sc + sway
                py = cy - dy
                rad = (2.6 - 1.1 * t) * (sc / SS)
                col = hi * max(0.0, (t - 0.42) / 0.58) + mid * (1.0 - abs(t - 0.42) / 0.58) + dk * max(0.0, (0.42 - t) / 0.42)
                col = np.clip(col, 0.0, 255.0)
                soft_alpha_blend_disk(img, px, py, rad, rad * 0.85, col, 0.90, feather=0.42)
                if dy % int(max(5, round(5.2 * (sc / SS)))) == 0 and 0.14 < t < 0.92:
                    side = 1.0 if math.cos(t * 5.2 + f_off * 0.7) >= 0 else -1.0
                    soft_alpha_blend_disk(img, px + side * 3.4 * (sc / SS), py - 1.0, 2.8 * (sc / SS), 1.5 * (sc / SS), hi if t > 0.52 else mid, 0.84, feather=0.38)
        return

    if kind == "anemone":
        # Lush bioluminescent pearl-aquamarine & luminous-cyan coral cluster (0.00% warm/orange!)
        soft_alpha_blend_disk(img, cx, cy - 3.5 * sc, 15.0 * sc, 10.0 * sc, np.array([56.0, 214.0, 232.0]), 0.26, feather=0.72)
        soft_alpha_blend_disk(img, cx, cy + 0.8 * sc, 7.6 * sc, 3.8 * sc, np.array([42.0, 74.0, 96.0]), 0.92, feather=0.35)
        hi = np.array([164.0, 252.0, 255.0])
        mid = np.array([72.0, 206.0, 224.0])
        dk = np.array([34.0, 114.0, 144.0])
        for ox, th, tilt in [(-4.8, 10.5, -0.24), (-1.6, 14.5, -0.06), (1.8, 13.5, 0.08), (5.0, 9.5, 0.25)]:
            steps = int(round(th * sc))
            for dy in range(steps):
                t = dy / max(float(steps - 1), 1.0)
                px = cx + (ox + dy * tilt / SS) * sc
                py = cy - dy
                rad = (2.6 - 0.70 * t) * (sc / SS)
                col = dk * (1.0 - t) + mid * t
                soft_alpha_blend_disk(img, px, py, rad, rad * 0.85, col, 0.92, feather=0.38)
            tip_x = cx + (ox + steps * tilt / SS) * sc
            tip_y = cy - steps
            soft_alpha_blend_disk(img, tip_x, tip_y, 2.7 * (sc / SS), 2.1 * (sc / SS), hi, 0.96, feather=0.35)
        return

    if kind == "coral_violet":
        hi = np.array([208.0, 156.0, 224.0])
        mid = np.array([144.0, 92.0, 170.0])
        dk = np.array([78.0, 50.0, 112.0])
    else:
        hi = np.array([218.0, 146.0, 198.0])
        mid = np.array([156.0, 84.0, 146.0])
        dk = np.array([86.0, 48.0, 98.0])

    branches = [
        (0, 0, -8.5, -13.5), (0, 0, -2.5, -17.0), (0, 0, 3.2, -16.0),
        (0, 0, 9.2, -12.5), (-3.2, -7.2, -10.2, -16.5), (2.2, -8.0, 8.5, -17.5),
    ]
    for x0, y0, x1, y1 in branches:
        for s in range(18):
            t = s / 17.0
            px = cx + (x0 + (x1 - x0) * t) * sc
            py = cy + (y0 + (y1 - y0) * t) * sc
            rad = (2.1 - 0.55 * t) * (sc / SS)
            col = dk * max(0.0, 1.0 - t * 2.0) + mid * (1.0 - abs(t - 0.5) * 2.0) + hi * max(0.0, (t - 0.5) * 2.0)
            soft_alpha_blend_disk(img, px, py, rad, rad, np.clip(col, 0, 255), 0.92, feather=0.38)


def draw_basalt_quay_and_vents_2x(img: np.ndarray):
    """Painterly 2x supersampled sculpted abyssal basalt quay, circular sonar pedestal,
    and 7 hydrothermal channel guide beacons aligned dead-center to OCEAN_BUOYS (ZERO black outlines!)."""
    hh, ww, _ = img.shape
    yy, xx = np.mgrid[0:hh, 0:ww].astype(np.float32)
    stone_tex = fbm2d(xx, yy, scale=14.0, octaves=3, seed=911)
    stone_grain = value_noise_2d(xx, yy, scale=3.2, seed=917)

    c_top_hi = np.array([142.0, 180.0, 194.0])
    c_top_mid = np.array([106.0, 144.0, 162.0])
    c_top_lo = np.array([82.0, 118.0, 138.0])
    c_side_lit = np.array([72.0, 108.0, 126.0])
    c_side_dk = np.array([38.0, 64.0, 84.0])
    c_mortar = np.array([44.0, 72.0, 92.0])
    c_pearl_trim = np.array([154.0, 212.0, 216.0])
    c_cyan_glow = np.array([142.0, 252.0, 255.0])

    apron_top = np.array([[104, 110], [156, 120], [148, 154], [98, 138]], dtype=np.int32) * SS
    quay_top = np.array([[138, 128], [272, 180], [258, 208], [124, 154]], dtype=np.int32) * SS
    slip_top = np.array([[194, 178], [226, 190], [210, 226], [178, 214]], dtype=np.int32) * SS
    parapet_top = np.array([[140, 124], [276, 176], [272, 185], [136, 133]], dtype=np.int32) * SS

    def draw_basalt_prism_2x(poly_top, height_px_640: int, top_tint: float = 1.0):
        height_px = height_px_640 * SS
        top_mask = np.zeros((hh, ww), dtype=np.uint8)
        cv2.fillPoly(top_mask, [poly_top], 1)

        side_mask = np.zeros((hh, ww), dtype=np.uint8)
        side_depth = np.zeros((hh, ww), dtype=np.float32)
        for dy in range(1, height_px + 1):
            m = np.zeros((hh, ww), dtype=np.uint8)
            cv2.fillPoly(m, [poly_top + np.array([[0, dy]], dtype=np.int32)], 1)
            new_s = (m > 0) & (top_mask == 0) & (side_mask == 0)
            side_mask[new_s] = 1
            side_depth[new_s] = dy / float(height_px)

        full_m = ((top_mask > 0) | (side_mask > 0)).astype(np.uint8)

        sh_mask = np.zeros((hh, ww), dtype=np.float32)
        for dy in range(height_px + 1, height_px + 16):
            tmp = np.zeros((hh, ww), dtype=np.uint8)
            cv2.fillPoly(tmp, [poly_top + np.array([[4, dy]], dtype=np.int32)], 1)
            fade = 1.0 - (dy - height_px) / 16.0
            sh_mask = np.maximum(sh_mask, tmp.astype(np.float32) * fade)
        sh_mask = cv2.GaussianBlur(sh_mask, (0, 0), sigmaX=3.0, sigmaY=2.6) * (full_m == 0)
        img[:] *= (1.0 - sh_mask[:, :, None] * np.array([0.44, 0.36, 0.26]))

        east_x = float(poly_top[2, 0])
        sy, sx = np.nonzero(side_mask)
        if len(sy) > 0:
            d = side_depth[sy, sx]
            px_d = (d * height_px).astype(np.int32)
            course = px_d // 7
            is_j = ((px_d % 7) == 0) | (((sx + course * 9) % 18) == 0)
            block_hash = (((course * 73856093) ^ (((sx + course * 9) // 18) * 19349663)) & 255).astype(np.float32) / 255.0
            east_shade = np.where(sx > east_x, 0.78, 1.0).astype(np.float32)
            base = c_side_lit[None, :] * (1.0 - d[:, None] * 0.44) + c_side_dk[None, :] * (d[:, None] * 0.44)
            base *= east_shade[:, None] * (0.93 + 0.14 * block_hash[:, None]) + (stone_grain[sy, sx, None] - 0.5) * 0.06
            base = np.where(is_j[:, None], base * 0.70 + c_mortar[None, :] * 0.30, base)
            lip_ao = 1.0 - (1.0 - smoothstep(0.0, 0.16, d)) * 0.18
            img[sy, sx] = np.clip(base * lip_ao[:, None], 0.0, 255.0)

        ang = math.radians(-21.0)
        ca, sa = math.cos(ang), math.sin(ang)
        ty, tx = np.nonzero(top_mask)
        if len(ty) > 0:
            u = tx * ca - ty * sa
            v = tx * sa + ty * ca
            row = np.floor(v / 11.0).astype(np.int64)
            u_shift = u + (row % 2) * 9.0
            col_i = np.floor(u_shift / 18.0).astype(np.int64)
            in_u = u_shift % 18.0
            in_v = v % 11.0
            h_hash = (((row * 73856093) ^ (col_i * 19349663)) & 255).astype(np.float32) / 255.0
            tile_c = np.where(
                h_hash[:, None] > 0.66,
                c_top_hi[None, :],
                np.where(h_hash[:, None] > 0.28, c_top_mid[None, :], c_top_lo[None, :]),
            )
            tile_c = tile_c * (0.94 + 0.12 * stone_tex[ty, tx, None]) + (stone_grain[ty, tx, None] - 0.5) * 9.0
            is_seam = (in_u < 1.35) | (in_v < 1.35)
            is_bevel = ((in_u >= 1.35) & (in_u < 2.6)) | ((in_v >= 1.35) & (in_v < 2.5))
            tile_c = np.where(is_bevel[:, None], tile_c * 1.05, tile_c)
            tile_c = np.where(is_seam[:, None], tile_c * 0.72 + c_mortar[None, :] * 0.28, tile_c)
            img[ty, tx] = np.clip(tile_c * top_tint, 0.0, 255.0)

        er1 = cv2.erode(top_mask, np.ones((5, 5), np.uint8), iterations=1)
        er2 = cv2.erode(er1, np.ones((3, 3), np.uint8), iterations=1)
        inlay = (er1 > 0) & (er2 == 0)
        img[inlay] = img[inlay] * 0.42 + c_pearl_trim * 0.58

        er_edge = cv2.erode(top_mask, np.ones((3, 3), np.uint8), iterations=1)
        top_edge = (top_mask > 0) & (er_edge == 0)
        img[top_edge] = np.clip(img[top_edge] * 1.09 + np.array([4.0, 14.0, 18.0]), 0.0, 255.0)

    draw_basalt_prism_2x(apron_top, height_px_640=8, top_tint=0.98)
    draw_basalt_prism_2x(slip_top, height_px_640=10, top_tint=0.96)
    draw_basalt_prism_2x(quay_top, height_px_640=12, top_tint=1.00)
    draw_basalt_prism_2x(parapet_top, height_px_640=5, top_tint=1.06)

    for bx6, by6 in [(164, 167), (202, 181), (242, 197), (260, 192), (190, 214), (208, 220)]:
        bx, by = bx6 * SS, by6 * SS
        soft_alpha_blend_disk(img, bx, by - 7, 15.0, 11.0, np.array([46.0, 204.0, 224.0]), 0.24, feather=0.75)
        img[by - 8 : by + 2, bx - 3 : bx + 3] = c_side_dk
        img[by - 8 : by + 2, bx - 3 : bx] = c_top_mid
        img[by - 10 : by - 7, bx - 3 : bx + 3] = c_cyan_glow

    lcx, lcy = 126.0 * SS, 106.0 * SS
    for tier_rx6, tier_ry6, tier_h6, y_off6, tint in [(27.5, 17.5, 10, 4, 0.95), (20.5, 13.2, 8, -4, 1.04)]:
        trx, try_, th, y_off = tier_rx6 * SS, tier_ry6 * SS, tier_h6 * SS, y_off6 * SS
        soft_alpha_blend_disk(img, lcx + 8.0, lcy + y_off + th + 3.0, trx + 4.5, try_ + 2.8, np.array([10.0, 26.0, 42.0]), 0.36, feather=0.5)

        for dy in range(th, 0, -1):
            m = (((xx - lcx) / trx) ** 2 + ((yy - (lcy + y_off + dy)) / try_) ** 2) <= 1.0
            wy_i, wx_i = np.nonzero(m)
            if len(wy_i) > 0:
                ang_lit = np.clip(0.55 - (wx_i - lcx) / (trx * 1.35), 0.0, 1.0)
                col = c_side_dk[None, :] * (1.0 - ang_lit[:, None]) + c_top_mid[None, :] * ang_lit[:, None]
                is_j = (dy % 7 == 0) | (((wx_i + (dy // 7) * 7) % 16) == 0)
                col = np.where(is_j[:, None], col * 0.72 + c_mortar[None, :] * 0.28, col)
                img[wy_i, wx_i] = np.clip(col, 0.0, 255.0)

        top_r2 = ((xx - lcx) / trx) ** 2 + ((yy - (lcy + y_off)) / try_) ** 2
        ty, tx = np.nonzero(top_r2 <= 1.0)
        if len(ty) > 0:
            r = np.sqrt(top_r2[ty, tx])
            ang_p = np.arctan2(ty - (lcy + y_off), tx - lcx)
            radial_block = ((np.floor((ang_p + math.pi) / (math.pi / 8.0)).astype(np.int32) + (r > 0.55).astype(np.int32)) % 2) == 0
            col = np.where(
                (r > 0.90)[:, None],
                c_pearl_trim[None, :],
                np.where(
                    (r > 0.82)[:, None],
                    c_top_hi[None, :],
                    np.where(
                        (r > 0.76)[:, None],
                        c_mortar[None, :],
                        np.where(radial_block[:, None], c_top_hi[None, :], c_top_mid[None, :]),
                    ),
                ),
            )
            col *= (0.95 + 0.10 * stone_tex[ty, tx, None]) * tint
            img[ty, tx] = np.clip(col, 0.0, 255.0)

    r_core = np.sqrt(((xx - lcx) / (10.5 * SS)) ** 2 + ((yy - (lcy - 4.0 * SS)) / (6.8 * SS)) ** 2)
    img[(r_core <= 1.0) & (r_core > 0.65)] = np.array([46.0, 178.0, 198.0])
    img[r_core <= 0.65] = c_cyan_glow
    img += (np.exp(-((r_core / 2.2) ** 2)) * 0.34)[:, :, None] * np.array([46.0, 214.0, 232.0])

    for s in range(4):
        sx0 = (132 + s * 2) * SS
        sy0 = (120 + s * 3) * SS
        img[sy0 : sy0 + 7, sx0 : sx0 + 26] = c_top_hi if s % 2 == 0 else c_top_mid
        img[sy0 + 5 : sy0 + 7, sx0 : sx0 + 26] = c_side_lit
        img[sy0 + 7 : sy0 + 8, sx0 : sx0 + 26] = c_mortar

    guide_vents = [
        (305, 162, 1.06), (392, 148, 1.02), (488, 164, 0.98), (566, 198, 0.94),
        (266, 258, 1.10), (362, 294, 1.04), (468, 322, 1.00),
    ]
    for vx6, vy6, sc in guide_vents:
        vx, vy = vx6 * SS, vy6 * SS
        r_pool = np.sqrt(((xx - vx) / (36.0 * sc * SS)) ** 2 + ((yy - vy) / (24.0 * sc * SS)) ** 2)
        img += (np.exp(-(r_pool ** 2)) * 0.42)[:, :, None] * np.array([30.0, 186.0, 214.0])

        rx, ry = 9.0 * sc * SS, 6.0 * sc * SS
        soft_alpha_blend_disk(img, vx + 6.0, vy + 4.5, rx + 3.0, ry + 2.0, np.array([6.0, 18.0, 34.0]), 0.36, feather=0.5)

        steps_h = int(round(7.5 * sc * SS))
        for h_step in range(steps_h):
            t_h = h_step / max(float(steps_h), 1.0)
            crx = max(5.0, rx * (1.0 - 0.40 * t_h))
            cry = max(3.5, ry * (1.0 - 0.36 * t_h))
            cy_s = vy + 3.0 - h_step
            x0, x1 = max(0, int(vx - crx - 1)), min(ww, int(vx + crx + 2))
            y0, y1 = max(0, int(cy_s - cry - 1)), min(hh, int(cy_s + cry + 2))
            if x1 <= x0 or y1 <= y0:
                continue
            sub_y, sub_x = np.mgrid[y0:y1, x0:x1].astype(np.float32)
            m = (((sub_x - vx) / crx) ** 2 + ((sub_y - cy_s) / cry) ** 2) <= 1.0
            if np.any(m):
                lit = np.clip(0.55 - (sub_x - vx) / (crx * 1.4), 0.0, 1.0)
                col = c_side_dk[None, None, :] * (1.0 - lit[:, :, None]) + c_top_mid[None, None, :] * lit[:, :, None]
                img[y0:y1, x0:x1] = np.where(m[:, :, None], col, img[y0:y1, x0:x1])

        cy_top = vy + 3.0 - steps_h
        cr_top = np.sqrt(((xx - vx) / (4.6 * sc * SS)) ** 2 + ((yy - cy_top) / (3.0 * sc * SS)) ** 2)
        img[(cr_top <= 1.25) & (cr_top > 0.78)] = c_pearl_trim * 0.90
        img[(cr_top <= 0.78) & (cr_top > 0.42)] = np.array([58.0, 218.0, 232.0])
        img[cr_top <= 0.42] = c_cyan_glow

        for by_off, bx_off, rad_b in [(-6, -1, 2.2), (-12, 1.5, 1.6), (-18, -1, 1.4), (-23, 2, 1.2)]:
            soft_alpha_blend_disk(img, vx + bx_off * SS, cy_top + by_off * SS, rad_b * SS * 0.7, rad_b * SS * 0.7, c_cyan_glow, 0.72, feather=0.45)


# =============================================================================
# Painterly 2x Supersampled Ocean Scene (world_ocean_scene_ocean.webp)
# =============================================================================
def render_ocean_scene_ocean_hd() -> np.ndarray:
    yy_hd, xx_hd = np.mgrid[0:HD_H, 0:HD_W].astype(np.float32)
    xx = xx_hd / float(SS)
    yy = yy_hd / float(SS)

    warp_x = (fbm2d(xx, yy, scale=68.0, octaves=4, seed=901) - 0.5) * 32.0
    warp_y = (fbm2d(xx, yy, scale=68.0, octaves=4, seed=919) - 0.5) * 26.0
    wx, wy = xx + warp_x, yy + warp_y

    nw_ledge = 1.0 - np.sqrt((wx / 212.0) ** 2 + (wy / 186.0) ** 2)
    nw_ledge = np.maximum(
        nw_ledge, 0.44 * (1.0 - np.sqrt(((wx - 124.0) / 86.0) ** 2 + ((wy - 104.0) / 70.0) ** 2))
    )
    sw_reef = 0.54 * (1.0 - np.sqrt(((wx - 36.0) / 155.0) ** 2 + ((wy - 322.0) / 102.0) ** 2))

    ne_ridge_curve = 82.0 + 26.0 * np.sin((wx - 360.0) * 0.014) + (fbm2d(xx, yy, scale=38.0, octaves=3, seed=929) - 0.5) * 34.0
    ne_wall_sdf = (ne_ridge_curve - wy) / 96.0 * smoothstep(295.0, 395.0, wx) - (1.0 - smoothstep(295.0, 395.0, wx)) * 1.2
    dx_sp, dy_sp = (wx - 574.0) / 36.0, (wy - 112.0) / 22.0
    ne_spur = (1.0 - np.sqrt(dx_sp * dx_sp + dy_sp * dy_sp)) * 0.36
    ne_reef = np.maximum(ne_wall_sdf, ne_spur)

    reef_sdf = np.maximum(np.maximum(nw_ledge, sw_reef), ne_reef)
    reef_sdf += (fbm2d(xx, yy, scale=24.0, octaves=3, seed=937) - 0.5) * 0.14

    micro = fbm2d(xx, yy, scale=20.0, octaves=4, seed=967)
    raw_h = smoothstep(0.0, 0.24, reef_sdf) * 0.38 + smoothstep(0.24, 0.74, reef_sdf) * 0.24 + micro * 0.05
    # Smooth C1 soft-terraced submarine basalt shelves (ZERO 1px black contour discontinuities!)
    terraced = soft_terrace(raw_h, steps=4.0, sharpness=0.26) * 0.34 + raw_h * 0.66
    d_lh = np.sqrt((xx - 126.0) ** 2 + (yy - 106.0) ** 2)
    lh_flat = 1.0 - smoothstep(22.0, 44.0, d_lh)
    terraced = terraced * (1.0 - lh_flat * 0.78) + 0.36 * (lh_flat * 0.78)

    elev = np.where(reef_sdf > 0.0, np.maximum(terraced, 0.04), reef_sdf * 0.55).astype(np.float32)

    _, _, _, slope, ndotl, cast_shadow, ao = compute_normals_and_shading(
        elev, z_scale=84.0, azimuth_deg=315.0, altitude_deg=38.0, shadow_steps=40, shadow_step_px=1.6, pixel_step=1.0 / SS
    )

    c_reef_turq = np.array([56.0, 174.0, 184.0], dtype=np.float32)
    c_reef_sand = np.array([104.0, 202.0, 202.0], dtype=np.float32)
    c_basalt_hi = np.array([82.0, 126.0, 146.0], dtype=np.float32)
    c_basalt_lo = np.array([42.0, 74.0, 98.0], dtype=np.float32)

    shelf = c_reef_turq * (1.0 - micro[:, :, None] * 0.44) + c_reef_sand * (micro[:, :, None] * 0.44)
    strata = 0.88 + 0.24 * (0.5 + 0.5 * np.sin(elev * 38.0 + micro * 3.5))
    basalt = (c_basalt_hi * (1.0 - micro[:, :, None] * 0.42) + c_basalt_lo * (micro[:, :, None] * 0.42)) * strata[:, :, None]
    rock_w = np.clip(smoothstep(0.20, 0.48, slope) + smoothstep(0.32, 0.58, elev) * 0.76, 0.0, 0.94)[:, :, None]
    albedo = shelf * (1.0 - rock_w) + basalt * rock_w

    ca_a = fbm2d(xx, yy, scale=23.0, octaves=3, seed=983)
    ca_b = fbm2d(xx + 27.0, yy - 15.0, scale=21.0, octaves=3, seed=997)
    caustic = np.clip(1.0 - np.abs(ca_a - ca_b) * 7.2, 0.0, 1.0) ** 2.1
    albedo += (caustic * smoothstep(0.03, 0.24, elev) * (0.45 + 0.55 * cast_shadow))[:, :, None] * np.array([34.0, 78.0, 86.0])

    sun_vis = (0.38 + 0.62 * cast_shadow) * ndotl
    aqua_sun = np.array([0.92, 1.18, 1.22], dtype=np.float32)
    abyss_shd = np.array([0.34, 0.52, 0.70], dtype=np.float32)
    light = abyss_shd[None, None, :] + (aqua_sun - abyss_shd)[None, None, :] * np.clip(sun_vis * 1.24, 0.0, 1.12)[:, :, None]
    reef_rgb = albedo * light * ao[:, :, None]

    reef_bin = (elev > 0.0).astype(np.uint8)
    dist_reef = cv2.distanceTransform(1 - reef_bin, cv2.DIST_L2, 5).astype(np.float32) / float(SS)
    canyon_pts = catmull_rom_chain([(235, 192), (344, 212), (470, 246), (638, 302)], 16)
    d_canyon = dist_to_polyline(xx, yy, canyon_pts)

    se_trench = smoothstep(225.0, 615.0, xx * 0.72 + yy * 0.68) * 148.0
    eff_d = np.maximum(dist_reef * 1.12 + se_trench * 0.68 - np.exp(-((d_canyon / 52.0) ** 2)) * 22.0, 0.0)

    d_stops = np.array([0.0, 16.0, 48.0, 102.0, 178.0, 290.0], dtype=np.float32)
    c_stops = np.array(
        [
            [68.0, 194.0, 200.0],
            [40.0, 150.0, 176.0],
            [26.0, 110.0, 158.0],
            [18.0, 74.0, 130.0],
            [11.0, 46.0, 96.0],
            [7.0, 28.0, 68.0],
        ],
        dtype=np.float32,
    )
    canyon_rgb = np.zeros((HD_H, HD_W, 3), dtype=np.float32)
    for c in range(3):
        canyon_rgb[:, :, c] = np.interp(eff_d, d_stops, c_stops[:, c])

    canyon_rgb += (caustic * (1.0 - smoothstep(10.0, 86.0, eff_d)))[:, :, None] * np.array([32.0, 72.0, 80.0])

    stream_layer = np.zeros((HD_H, HD_W), dtype=np.float32)
    rng_c = np.random.default_rng(1049)
    for i in range(32):
        t0 = rng_c.uniform(0.04, 0.80)
        lat = rng_c.uniform(-46.0, 46.0)
        seg_len = rng_c.uniform(0.10, 0.24)
        idx_a = int(t0 * (len(canyon_pts) - 1))
        idx_b = min(len(canyon_pts) - 1, int((t0 + seg_len) * (len(canyon_pts) - 1)))
        if idx_b <= idx_a + 2:
            continue
        sub = canyon_pts[idx_a:idx_b]
        pts_curve = []
        for k in range(len(sub)):
            tk = k / max(len(sub) - 1, 1)
            px = (sub[k, 0] - 0.24 * lat + math.sin(tk * 4.2 + i) * 3.0) * SS
            py = (sub[k, 1] + 0.96 * lat + math.cos(tk * 3.1 + i) * 1.8) * SS
            pts_curve.append([int(round(px)), int(round(py))])
        tmp = np.zeros((HD_H, HD_W), dtype=np.uint8)
        cv2.polylines(tmp, [np.array(pts_curve, dtype=np.int32).reshape(-1, 1, 2)], False, 255, thickness=2, lineType=cv2.LINE_AA)
        w_s = float(rng_c.uniform(0.14, 0.26) * (1.0 - abs(lat) / 58.0))
        stream_layer = np.maximum(stream_layer, (tmp.astype(np.float32) / 255.0) * w_s)
    stream_glow = cv2.GaussianBlur(stream_layer, (0, 0), sigmaX=2.6, sigmaY=2.6)
    stream_vis = (stream_layer * 0.65 + stream_glow * 0.72) * (1.0 - reef_bin)
    canyon_rgb += stream_vis[:, :, None] * np.array([92.0, 224.0, 240.0])

    rim_glow = np.exp(-(((dist_reef - 1.5) / 2.2) ** 2)) * (1.0 - reef_bin)
    canyon_rgb += rim_glow[:, :, None] * np.array([28.0, 74.0, 82.0])

    edge_blend = smoothstep(-0.020, 0.024, reef_sdf)[:, :, None]
    img = canyon_rgb * (1.0 - edge_blend) + reef_rgb * edge_blend

    draw_basalt_quay_and_vents_2x(img)

    rng = np.random.default_rng(1061)
    props = [
        (24, 34, "kelp", 1.18), (48, 28, "coral_violet", 1.10), (78, 36, "kelp", 1.05),
        (106, 44, "coral_rose", 1.00), (164, 48, "kelp", 0.98), (184, 68, "anemone", 1.02),
        (28, 86, "coral_rose", 1.12), (56, 106, "kelp", 1.08), (82, 128, "anemone", 0.98),
        (26, 146, "kelp", 1.12), (58, 156, "coral_violet", 0.95),
        (34, 284, "kelp", 1.22), (68, 304, "coral_violet", 1.18), (104, 326, "anemone", 1.08),
        (142, 340, "coral_rose", 1.02), (24, 342, "kelp", 1.16), (82, 344, "kelp", 1.05),
        (410, 44, "kelp", 0.96), (452, 56, "coral_violet", 0.98), (508, 42, "anemone", 0.94),
        (556, 56, "coral_rose", 0.95), (602, 68, "kelp", 0.96), (574, 114, "coral_violet", 0.84),
    ]
    props.sort(key=lambda p: p[1])
    for px, py, kind, sc in props:
        draw_aquatic_flora_2x(img, px, py, kind, rng, scale=sc)

    return np.clip(img, 0.0, 255.0)


# =============================================================================
# Option A AoE2:DE Finish (Crisp Lanczos 640x360 + 144-Color Rich LAB Palette)
# =============================================================================
def option_a_finish(
    rgb_hd_f: np.ndarray,
    realm: str,
    n_colors: int = 144,
    bayer_amp: float = 1.65,
    seed: int = 42,
) -> np.ndarray:
    """Downscale 2x HD -> 640x360 via crisp Lanczos, apply gentle highlight-biased micro-crispness,
    subtle Option A micro-pixel grain, and rich 144-color chroma-weighted LAB quantization."""
    cv2.setRNGSeed(int(seed))
    np.random.seed(int(seed) & 0xFFFFFFFF)

    rgb_hd_u8 = np.clip(np.round(rgb_hd_f), 0, 255).astype(np.uint8)
    rgb_sm = np.array(
        Image.fromarray(rgb_hd_u8, "RGB").resize((TARGET_W, TARGET_H), Image.Resampling.LANCZOS)
    )

    # Gentle highlight-biased micro-crispness (zero dark outline haloing!)
    bgr = cv2.cvtColor(rgb_sm, cv2.COLOR_RGB2BGR)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    lum = lab[:, :, 0]
    blur = cv2.GaussianBlur(lum, (0, 0), sigmaX=0.80, sigmaY=0.80)
    detail = lum - blur
    lab[:, :, 0] = np.clip(lum + np.maximum(detail, 0.0) * 0.28 + np.minimum(detail, 0.0) * 0.14, 0.0, 255.0)

    # Edge-aware subtle 4x4 micro-pixel grain
    gray = cv2.cvtColor(rgb_sm, cv2.COLOR_RGB2GRAY).astype(np.float32)
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    edge_norm = np.clip(np.sqrt(gx * gx + gy * gy) / 48.0, 0.0, 1.0)
    bayer = np.tile(BAYER_4X4, (TARGET_H // 4 + 1, TARGET_W // 4 + 1))[:TARGET_H, :TARGET_W]
    dither_w = np.clip(1.0 - edge_norm * 0.72, 0.15, 1.0)
    lab[:, :, 0] = np.clip(lab[:, :, 0] + bayer * bayer_amp * dither_w, 0.0, 255.0)

    # Chroma- & detail-weighted LAB k-means (144 rich Option A colors!)
    flat_lab = lab.reshape(-1, 3)
    flat_edge = edge_norm.reshape(-1)
    chroma = np.hypot(flat_lab[:, 1] - 128.0, flat_lab[:, 2] - 128.0)
    w_edge = (flat_edge * 2.2 + 1.0).astype(np.int32)
    w_chroma = np.clip(((chroma - 16.0) / 8.0).astype(np.int32), 0, 4)
    repeats = np.clip(w_edge + w_chroma, 1, 6)

    samples = np.repeat(flat_lab, repeats, axis=0)
    max_samples = 96000
    if len(samples) > max_samples:
        idx = np.linspace(0, len(samples) - 1, max_samples, dtype=np.int64)
        samples = samples[idx]

    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 42, 0.35)
    _, _, centers = cv2.kmeans(samples, n_colors, None, criteria, 4, cv2.KMEANS_PP_CENTERS)

    nearest = np.zeros(flat_lab.shape[0], dtype=np.int32)
    chunk = 32768
    for i in range(0, flat_lab.shape[0], chunk):
        sub = flat_lab[i : i + chunk, None, :]
        dists = np.sum((sub - centers[None, :, :]) ** 2, axis=-1)
        nearest[i : i + chunk] = np.argmin(dists, axis=-1)

    quant_lab = centers[nearest.reshape(TARGET_H, TARGET_W)].clip(0, 255).astype(np.uint8)
    quant_rgb = cv2.cvtColor(cv2.cvtColor(quant_lab, cv2.COLOR_LAB2BGR), cv2.COLOR_BGR2RGB)

    if realm == "ocean":
        # Strict 0.00% warm/orange purity guard for Ocean scene
        hsv = cv2.cvtColor(quant_rgb, cv2.COLOR_RGB2HSV).astype(np.float32)
        warm_h = (hsv[:, :, 0] <= 24.0) | (hsv[:, :, 0] >= 165.0)
        vivid_warm = warm_h & (hsv[:, :, 1] >= 80.0) & (hsv[:, :, 2] >= 75.0)
        if np.any(vivid_warm):
            hsv[:, :, 0] = np.where(vivid_warm, 148.0, hsv[:, :, 0])
            hsv[:, :, 1] = np.where(vivid_warm, hsv[:, :, 1] * 0.45, hsv[:, :, 1])
            quant_rgb = cv2.cvtColor(np.clip(hsv, 0, 255).astype(np.uint8), cv2.COLOR_HSV2RGB)

    return quant_rgb


def audit_ocean_warm_pct(rgb: np.ndarray) -> float:
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    warm_hue = (hsv[:, :, 0] <= 22) | (hsv[:, :, 0] >= 165)
    vivid_warm = warm_hue & (hsv[:, :, 1] >= 95) & (hsv[:, :, 2] >= 90)
    return float(vivid_warm.mean()) * 100.0


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Option A AoE2:DE Layer 3 Ocean Scenes.")
    parser.add_argument("--out-dir", default=MAPS_DIR)
    parser.add_argument("--preview", default="", help="Optional path to save side-by-side preview + 2x crops.")
    args = parser.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)

    print("Rendering world_ocean_scene_land.webp (2x HD -> Option A 640x360, 144 colors)...", flush=True)
    land_hd = render_ocean_scene_land_hd()
    land_rgb = option_a_finish(land_hd, realm="land", n_colors=144, bayer_amp=1.65, seed=303)
    land_img = Image.fromarray(land_rgb, "RGB")
    p_land = os.path.join(args.out_dir, "world_ocean_scene_land.webp")
    land_img.save(p_land, "WEBP", lossless=True, quality=100, method=6)
    n_land = len(land_img.getcolors(1 << 18) or [])
    print(f"  [OK] world_ocean_scene_land.webp   640x360  {n_land:3d} colors  {os.path.getsize(p_land):7d} B", flush=True)

    print("Rendering world_ocean_scene_ocean.webp (2x HD -> Option A 640x360, 144 colors)...", flush=True)
    ocean_hd = render_ocean_scene_ocean_hd()
    ocean_rgb = option_a_finish(ocean_hd, realm="ocean", n_colors=144, bayer_amp=1.65, seed=404)
    ocean_img = Image.fromarray(ocean_rgb, "RGB")
    p_ocean = os.path.join(args.out_dir, "world_ocean_scene_ocean.webp")
    ocean_img.save(p_ocean, "WEBP", lossless=True, quality=100, method=6)
    n_ocean = len(ocean_img.getcolors(1 << 18) or [])
    warm_pct = audit_ocean_warm_pct(ocean_rgb)
    print(f"  [OK] world_ocean_scene_ocean.webp  640x360  {n_ocean:3d} colors  {os.path.getsize(p_ocean):7d} B  warm_leak={warm_pct:.2f}%", flush=True)

    if args.preview:
        pad = 12
        bar_h = 26
        w = pad + 2 * (TARGET_W + pad)
        h = pad + (TARGET_H + bar_h + pad) + (260 + pad)
        sheet = Image.new("RGB", (w, h), (16, 20, 26))
        draw = ImageDraw.Draw(sheet)
        for idx, (im, label, bg, fg) in enumerate([
            (land_img, f"world_ocean_scene_land.webp ({n_land} colors · Option A AoE2:DE)", (42, 32, 24), (248, 226, 178)),
            (ocean_img, f"world_ocean_scene_ocean.webp ({n_ocean} colors · warm={warm_pct:.2f}%)", (12, 34, 48), (142, 236, 248)),
        ]):
            x = pad + idx * (TARGET_W + pad)
            y = pad
            draw.rectangle([x, y, x + TARGET_W - 1, y + bar_h - 1], fill=bg)
            draw.text((x + 8, y + 6), label, fill=fg)
            sheet.paste(im, (x, y + bar_h))
            # 2x zoom crop of headland/lighthouse/pier (x=0..320, y=50..180 -> 640x260)
            crop = im.crop((0, 60, 320, 190)).resize((TARGET_W, 260), Image.Resampling.NEAREST)
            sheet.paste(crop, (x, y + bar_h + TARGET_H + pad))
        os.makedirs(os.path.dirname(os.path.abspath(args.preview)), exist_ok=True)
        sheet.save(args.preview)
        print(f"Preview saved -> {args.preview}", flush=True)


if __name__ == "__main__":
    main()
