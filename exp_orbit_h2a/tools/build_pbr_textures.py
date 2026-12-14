#!/usr/bin/env python3
"""
Starfire-I Orbital Station (Experiment H2A)
Deterministic Procedural Style-E Painterly PBR Texture Suite Generator.

Generates genuine PBR texture maps (saved as PNGs under exp_orbit_h2a/assets/textures/)
for embedding directly into glTF 2.0 (.glb) materials and live WebGL2 sampling:

  1. BaseColor (sRGB RGBA8):
       Rich classical impasto oil-painting ceramic / graphite / ochre patina
       with subtle panel grout lines, rivets, micro-chipping, warm/cool brushwork.
  2. MetallicRoughness (Linear RGB8, glTF 2.0 convention: R=AO, G=Roughness, B=Metallic):
       Clear physical separation between matte bone-white ceramic (R=0.72..0.86, M=0.04..0.08),
       brushed dark graphite steel (R=0.40..0.58, M=0.72..0.84),
       and ochre-gold maintenance metal (R=0.34..0.50, M=0.48..0.58).
  3. Normal (Linear RGB8, OpenGL tangent-space +X right, +Y up, +Z out):
       Derived from crisp multi-scale panel bevel heightfields + subtle directional brush ridges.
  4. Emissive (sRGB RGB8):
       Restrained warm cabin portholes & docking alignment indicator lamps.
  5. Diagnostic UV Checker (sRGB RGB8):
       Crisp numbered UV grid with directional arrows to prove real UV0 texture sampling.

Also generates the 512x512 toroidal F3 object-space impasto brushstroke texture
matching exp/f-ship-npr (feb35f8) RGBA8 channel contract:
  R = impasto height, G = dH/du ridge slope, B = dH/dv ridge slope, A = warm/cool pigment shift.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Dict, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

EXP_DIR = Path(__file__).resolve().parent.parent
TEX_DIR = EXP_DIR / "assets" / "textures"


# ---------------------------------------------------------------------------
# Fast deterministic toroidal procedural noise & brushstroke primitives
# ---------------------------------------------------------------------------
def value_noise_2d_tile(h: int, w: int, freq_y: int, freq_x: int, seed: int) -> np.ndarray:
    """Smooth bilinearly/quintic-interpolated tileable 2D value noise in [0, 1]."""
    rng = np.random.default_rng(seed)
    grid = rng.random((freq_y, freq_x), dtype=np.float32)

    ys = np.linspace(0.0, freq_y, h, endpoint=False, dtype=np.float32)
    xs = np.linspace(0.0, freq_x, w, endpoint=False, dtype=np.float32)
    iy0 = np.floor(ys).astype(np.int32) % freq_y
    ix0 = np.floor(xs).astype(np.int32) % freq_x
    iy1 = (iy0 + 1) % freq_y
    ix1 = (ix0 + 1) % freq_x
    fy = ys - np.floor(ys)
    fx = xs - np.floor(xs)
    # Quintic Hermite smoothstep
    uy = fy * fy * fy * (fy * (fy * 6.0 - 15.0) + 10.0)
    ux = fx * fx * fx * (fx * (fx * 6.0 - 15.0) + 10.0)

    c00 = grid[iy0[:, None], ix0[None, :]]
    c10 = grid[iy0[:, None], ix1[None, :]]
    c01 = grid[iy1[:, None], ix0[None, :]]
    c11 = grid[iy1[:, None], ix1[None, :]]
    nx0 = c00 * (1.0 - ux[None, :]) + c10 * ux[None, :]
    nx1 = c01 * (1.0 - ux[None, :]) + c11 * ux[None, :]
    return nx0 * (1.0 - uy[:, None]) + nx1 * uy[:, None]


def fbm_tile(h: int, w: int, base_fy: int, base_fx: int, octaves: int, seed: int) -> np.ndarray:
    out = np.zeros((h, w), dtype=np.float32)
    amp = 0.55
    total = 0.0
    for k in range(octaves):
        fy = min(h // 2, max(2, base_fy * (1 << k)))
        fx = min(w // 2, max(2, base_fx * (1 << k)))
        out += amp * value_noise_2d_tile(h, w, fy, fx, seed + k * 97)
        total += amp
        amp *= 0.5
    return out / max(total, 1e-6)


def height_to_normal_map(height: np.ndarray, strength: float = 2.6) -> np.ndarray:
    """Convert scalar heightfield [0,1] into OpenGL tangent-space RGB8 normal map (+X,+Y,+Z)."""
    # Wrap-safe Sobel gradients
    hL = np.roll(height, 1, axis=1)
    hR = np.roll(height, -1, axis=1)
    hU = np.roll(height, 1, axis=0)   # smaller y = top = +V in OpenGL texture when flipY=False?
    hD = np.roll(height, -1, axis=0)
    # In glTF UV0, v=0 is top of image, v=1 is bottom -> +v points DOWN in image row index.
    # Tangent +T follows +u (right), +B follows +v (down in image, or +Y in GL depending on convention).
    # Standard glTF 2.0 / OpenGL tangent-space normal maps use +Y = UP (top of image -> smaller row index).
    gx = (hR - hL) * 0.5 * strength
    gy = (hU - hD) * 0.5 * strength
    nx = -gx
    ny = -gy
    nz = np.ones_like(height, dtype=np.float32)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-12)
    nx *= inv_len
    ny *= inv_len
    nz *= inv_len
    rgb = np.stack([nx * 0.5 + 0.5, ny * 0.5 + 0.5, nz * 0.5 + 0.5], axis=-1)
    return np.clip(np.round(rgb * 255.0), 0, 255).astype(np.uint8)


def stamp_painterly_dabs(
    h: int, w: int, count: int, rx_range: Tuple[float, float], aspect_range: Tuple[float, float],
    seed: int, angle_base: float = 0.0, angle_jitter: float = 0.14
) -> Tuple[np.ndarray, np.ndarray]:
    """Generate directional overlapping flat-bristle oil dabs (height & pigment shift) in [0,1]."""
    rng = np.random.default_rng(seed)
    hbuf = np.full((h, w), 0.5, dtype=np.float32)
    pbuf = np.full((h, w), 0.5, dtype=np.float32)

    for _ in range(count):
        cx = float(rng.uniform(0, w))
        cy = float(rng.uniform(0, h))
        rx = float(rng.uniform(rx_range[0], rx_range[1]))
        aspect = float(rng.uniform(aspect_range[0], aspect_range[1]))
        ry = max(2.2, rx / aspect)
        ang = angle_base + float(rng.uniform(-angle_jitter, angle_jitter))
        ca, sa = math.cos(ang), math.sin(ang)

        val_h = float(rng.uniform(0.18, 0.82))
        val_p = float(rng.uniform(0.14, 0.86))
        opa = float(rng.uniform(0.35, 0.65))
        bfreq = float(rng.uniform(5.0, 10.5)) * math.pi
        bph = float(rng.uniform(0.0, 2.0 * math.pi))

        bx = int(math.ceil(abs(rx * ca) + abs(ry * sa))) + 1
        by = int(math.ceil(abs(rx * sa) + abs(ry * ca))) + 1
        ys = np.arange(int(math.floor(cy)) - by, int(math.ceil(cy)) + by + 1)
        xs = np.arange(int(math.floor(cx)) - bx, int(math.ceil(cx)) + bx + 1)
        dy = (ys - cy).astype(np.float32)[:, None]
        dx = (xs - cx).astype(np.float32)[None, :]
        lx = dx * ca + dy * sa
        ly = -dx * sa + dy * ca
        nx = lx / rx
        ny = ly / ry
        r2 = nx * nx * 0.65 + ny * ny
        mask = (np.abs(nx) < 1.0) & (np.abs(ny) < 1.0) & (r2 < 1.05)
        if not np.any(mask):
            continue

        ax = np.abs(nx)
        ay = np.abs(ny)
        env = np.clip((1.0 - ax) / 0.35, 0.0, 1.0) * np.clip((1.0 - ay) / 0.38, 0.0, 1.0)
        env *= np.clip((1.05 - r2) / 0.25, 0.0, 1.0)
        bristle = 0.5 + 0.32 * np.sin(ny * bfreq + bph) + 0.14 * np.sin(ny * bfreq * 2.1 + bph * 1.7)
        # Impasto paint bead at lateral borders
        edge_bead = np.exp(-((ay - 0.74) * 5.0) ** 2) * 0.16
        hs = val_h + (bristle - 0.5) * 0.24 + edge_bead
        a = env * opa * mask

        wy = ys % h
        wx = xs % w
        yy, xx = np.meshgrid(wy, wx, indexing="ij")
        hbuf[yy, xx] = hbuf[yy, xx] * (1.0 - a) + hs * a
        pbuf[yy, xx] = pbuf[yy, xx] * (1.0 - a) + val_p * a

    # Normalize neatly around 0.5
    for buf, std_t in ((hbuf, 0.16), (pbuf, 0.16)):
        m = float(buf.mean())
        s = float(buf.std())
        if s > 1e-5:
            buf[:] = np.clip(0.5 + (buf - m) * (std_t / s), 0.0, 1.0)
    return hbuf, pbuf


# ---------------------------------------------------------------------------
# Material Set Generators (1024x1024 real PBR atlases)
# ---------------------------------------------------------------------------
def build_ceramic_material_set(size: int = 1024) -> Dict[str, Image.Image]:
    """
    Bone-white classical impasto ceramic thermal armor tiles (#ddd7c8 family).
    Includes interlocking armor panel seams, beveled chamfer grooves, subtle warm/cool
    oil brushwork, recessed fastener dots, and dark umber crevice weathering.
    """
    H = W = size
    # Architectural tile grid (4x4 main thermal plates + 8x8 sub-seams)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u = xx / W
    v = yy / H

    # Broad spacecraft armor panel layout (2x4 primary plates + subtle 4x8 sub-seams)
    fu4 = np.minimum(np.mod(u * 2.0, 1.0), 1.0 - np.mod(u * 2.0, 1.0)) * (W / 2.0)
    fv4 = np.minimum(np.mod(v * 4.0, 1.0), 1.0 - np.mod(v * 4.0, 1.0)) * (H / 4.0)
    d_major = np.minimum(fu4, fv4)

    fu8 = np.minimum(np.mod(u * 4.0, 1.0), 1.0 - np.mod(u * 4.0, 1.0)) * (W / 4.0)
    fv8 = np.minimum(np.mod(v * 8.0, 1.0), 1.0 - np.mod(v * 8.0, 1.0)) * (H / 8.0)
    d_minor = np.minimum(fu8, fv8)

    # Crisp architectural beveled groove height profile (no muddy wide black halo)
    seam_major = np.clip((d_major - 1.0) / 3.4, 0.0, 1.0)
    seam_major = seam_major * seam_major * (3.0 - 2.0 * seam_major)
    seam_minor = np.clip((d_minor - 0.6) / 2.2, 0.0, 1.0)
    seam_minor = 0.78 + 0.22 * (seam_minor * seam_minor * (3.0 - 2.0 * seam_minor))

    # Per-panel tonal variation (warm bone-parchment armor plates matching concept_art_hero!)
    rng = np.random.default_rng(4201)
    tile_val = rng.uniform(-0.042, 0.042, (8, 4)).astype(np.float32)
    tile_warm = rng.uniform(-0.022, 0.026, (8, 4)).astype(np.float32)
    ti = np.floor(v * 8.0).astype(np.int32) % 8
    tj = np.floor(u * 4.0).astype(np.int32) % 4
    pv = tile_val[ti, tj]
    pw = tile_warm[ti, tj]

    # Subtle recessed corner fastener bolts inside each 2x4 primary plate
    pu = np.mod(u * 2.0, 1.0)
    pv_loc = np.mod(v * 4.0, 1.0)
    bolt_mask = np.zeros((H, W), dtype=np.float32)
    for bu in (0.06, 0.94):
        for bv in (0.09, 0.91):
            dr = np.hypot((pu - bu) * (W / 2.0), (pv_loc - bv) * (H / 4.0))
            bolt_mask = np.maximum(bolt_mask, np.clip(1.0 - (dr - 1.8) / 2.0, 0.0, 1.0))

    # Multi-scale painterly oil brushwork & warm/cool pigment patina
    dab_h, dab_p = stamp_painterly_dabs(H, W, count=560, rx_range=(32, 110), aspect_range=(3.2, 5.8), seed=4202, angle_jitter=0.20)
    macro_n = fbm_tile(H, W, 5, 5, 4, seed=4203)
    fine_n = fbm_tile(H, W, 20, 20, 3, seed=4204)

    # Heightfield: broad armor plate + crisp bevel + subtle oil impasto relief - bolts
    height = 0.56 + 0.24 * seam_major + 0.08 * (seam_minor - 0.78) / 0.22
    height += (dab_h - 0.5) * 0.14 + (fine_n - 0.5) * 0.045
    height -= bolt_mask * 0.16
    height = np.clip(height, 0.0, 1.0)

    # BaseColor in sRGB — calibrated directly to concept_art_hero.webp ceramic tones!
    # Rich warm bone-parchment (~0.83, 0.805, 0.745), never chalky cyan or dark plaid!
    base_r = np.full((H, W), 0.835, dtype=np.float32) + pv + pw * 1.1
    base_g = np.full((H, W), 0.810, dtype=np.float32) + pv + pw * 0.35
    base_b = np.full((H, W), 0.752, dtype=np.float32) + pv - pw * 0.95

    # Painterly pigment modulation + gentle warm weathering clouds
    p_shift = (dab_p - 0.5) * 0.085 + (macro_n - 0.5) * 0.065
    base_r += p_shift * 1.06 + (dab_h - 0.5) * 0.048
    base_g += p_shift * 0.97 + (dab_h - 0.5) * 0.044
    base_b += p_shift * 0.82 + (dab_h - 0.5) * 0.038

    # Restrained warm umber-taupe panel seams (stays clean & architectural even at 670m hero distance!)
    seam_dark = (1.0 - seam_major) * 0.38 + (1.0 - (seam_minor - 0.78) / 0.22) * 0.14
    edge_grime = np.exp(-d_major / 4.5) * (0.06 + 0.07 * macro_n)
    grout = np.clip(seam_dark + edge_grime + bolt_mask * 0.28, 0.0, 0.56)
    # Mix toward warm umber-taupe (#524c44) rather than harsh dark blue-black
    base_r = base_r * (1.0 - grout) + 0.32 * grout
    base_g = base_g * (1.0 - grout) + 0.30 * grout
    base_b = base_b * (1.0 - grout) + 0.27 * grout

    # Subtle sunlit-edge highlight on armor bevel lips
    lip_mask = np.exp(-((d_major - 4.8) / 1.8) ** 2) * (0.40 + 0.60 * dab_h)
    base_r = np.clip(base_r + lip_mask * 0.040, 0.0, 0.94)
    base_g = np.clip(base_g + lip_mask * 0.038, 0.0, 0.92)
    base_b = np.clip(base_b + lip_mask * 0.032, 0.0, 0.88)

    base_rgb = np.clip(np.round(np.stack([base_r, base_g, base_b], axis=-1) * 255.0), 0, 255).astype(np.uint8)

    # Linear MetallicRoughness (R=AO, G=Roughness, B=Metallic)
    ao = np.clip(0.97 - seam_dark * 0.45 - edge_grime * 0.22 - bolt_mask * 0.32, 0.40, 1.0)
    rough = np.clip(0.76 + (0.5 - dab_h) * 0.11 + seam_dark * 0.12 - lip_mask * 0.06, 0.60, 0.94)
    metal = np.clip(0.05 + bolt_mask * 0.40 + seam_dark * 0.06, 0.04, 0.48)
    mr_rgb = np.clip(np.round(np.stack([ao, rough, metal], axis=-1) * 255.0), 0, 255).astype(np.uint8)

    norm_rgb = height_to_normal_map(height, strength=3.6)
    em_rgb = np.zeros((H, W, 3), dtype=np.uint8)

    return {
        "baseColor": Image.fromarray(base_rgb, "RGB"),
        "metallicRoughness": Image.fromarray(mr_rgb, "RGB"),
        "normal": Image.fromarray(norm_rgb, "RGB"),
        "emissive": Image.fromarray(em_rgb, "RGB"),
    }


def build_graphite_material_set(size: int = 1024) -> Dict[str, Image.Image]:
    """
    Brushed dark graphite structural metal (#3d4249 family) for trusses, collars,
    bearing races, docking mouth lips, and louvered radiator panels.
    """
    H = W = size
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u = xx / W
    v = yy / H

    # Fine metallic louver/ribbed striation + panel seams
    fu4 = np.minimum(np.mod(u * 4.0, 1.0), 1.0 - np.mod(u * 4.0, 1.0)) * (W / 4.0)
    fv6 = np.minimum(np.mod(v * 6.0, 1.0), 1.0 - np.mod(v * 6.0, 1.0)) * (H / 6.0)
    d_seam = np.minimum(fu4, fv6)
    seam = np.clip((d_seam - 1.0) / 3.8, 0.0, 1.0)
    seam = seam * seam * (3.0 - 2.0 * seam)

    # Anisotropic brushed streaks along U + directional painterly dabs
    streak = value_noise_2d_tile(H, W, 64, 8, seed=5101) * 0.65 + value_noise_2d_tile(H, W, 160, 16, seed=5102) * 0.35
    dab_h, dab_p = stamp_painterly_dabs(H, W, count=420, rx_range=(26, 84), aspect_range=(4.0, 7.2), seed=5103, angle_jitter=0.10)
    macro_n = fbm_tile(H, W, 6, 6, 4, seed=5104)

    # Subtle louver ribs for radiator / mechanical collars
    rib = 0.5 + 0.5 * np.sin(v * 2.0 * math.pi * 24.0)
    height = 0.50 + 0.22 * seam + (dab_h - 0.5) * 0.14 + (streak - 0.5) * 0.08 + (rib - 0.5) * 0.04
    height = np.clip(height, 0.0, 1.0)

    # BaseColor sRGB: cool dark gunmetal-graphite (#3b414a) with subtle brushed steel sheen
    base_r = np.full((H, W), 0.245, dtype=np.float32) + (macro_n - 0.5) * 0.065 + (dab_p - 0.5) * 0.055 + (streak - 0.5) * 0.045
    base_g = np.full((H, W), 0.268, dtype=np.float32) + (macro_n - 0.5) * 0.068 + (dab_p - 0.5) * 0.052 + (streak - 0.5) * 0.048
    base_b = np.full((H, W), 0.302, dtype=np.float32) + (macro_n - 0.5) * 0.072 + (dab_p - 0.5) * 0.048 + (streak - 0.5) * 0.052

    # Edge wear (slightly lighter brushed titanium along seam chamfers)
    edge_wear = np.exp(-((d_seam - 4.8) / 2.2) ** 2) * (0.35 + 0.65 * streak)
    seam_dark = (1.0 - seam) * 0.60
    base_r = np.clip(base_r * (1.0 - seam_dark) + 0.07 * seam_dark + edge_wear * 0.10, 0.04, 0.62)
    base_g = np.clip(base_g * (1.0 - seam_dark) + 0.08 * seam_dark + edge_wear * 0.105, 0.04, 0.65)
    base_b = np.clip(base_b * (1.0 - seam_dark) + 0.095 * seam_dark + edge_wear * 0.115, 0.05, 0.70)

    base_rgb = np.clip(np.round(np.stack([base_r, base_g, base_b], axis=-1) * 255.0), 0, 255).astype(np.uint8)

    ao = np.clip(0.94 - seam_dark * 0.62, 0.24, 1.0)
    rough = np.clip(0.46 + (0.5 - streak) * 0.12 + (0.5 - dab_h) * 0.09 + seam_dark * 0.24 - edge_wear * 0.12, 0.30, 0.85)
    metal = np.clip(0.76 - seam_dark * 0.28 + edge_wear * 0.12, 0.35, 0.90)
    mr_rgb = np.clip(np.round(np.stack([ao, rough, metal], axis=-1) * 255.0), 0, 255).astype(np.uint8)

    norm_rgb = height_to_normal_map(height, strength=3.0)
    em_rgb = np.zeros((H, W, 3), dtype=np.uint8)

    return {
        "baseColor": Image.fromarray(base_rgb, "RGB"),
        "metallicRoughness": Image.fromarray(mr_rgb, "RGB"),
        "normal": Image.fromarray(norm_rgb, "RGB"),
        "emissive": Image.fromarray(em_rgb, "RGB"),
    }


def build_ochre_material_set(size: int = 1024) -> Dict[str, Image.Image]:
    """
    Ochre-gold insulated maintenance bay metal cladding (#c99235 family)
    with classic oil-glaze tonal richness, dark bronze panel grooves, and warm sheen.
    """
    H = W = size
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u = xx / W
    v = yy / H

    fu4 = np.minimum(np.mod(u * 4.0, 1.0), 1.0 - np.mod(u * 4.0, 1.0)) * (W / 4.0)
    fv4 = np.minimum(np.mod(v * 4.0, 1.0), 1.0 - np.mod(v * 4.0, 1.0)) * (H / 4.0)
    d_seam = np.minimum(fu4, fv4)
    seam = np.clip((d_seam - 1.4) / 5.0, 0.0, 1.0)
    seam = seam * seam * (3.0 - 2.0 * seam)

    dab_h, dab_p = stamp_painterly_dabs(H, W, count=480, rx_range=(28, 92), aspect_range=(3.4, 6.0), seed=6101, angle_jitter=0.18)
    macro_n = fbm_tile(H, W, 6, 6, 4, seed=6102)

    height = 0.52 + 0.25 * seam + (dab_h - 0.5) * 0.16
    height = np.clip(height, 0.0, 1.0)

    # Rich painterly ochre-gold (#c68c2e -> deep burnt ochre #875818 in crevices)
    base_r = np.full((H, W), 0.775, dtype=np.float32) + (dab_p - 0.5) * 0.11 + (macro_n - 0.5) * 0.08 + (dab_h - 0.5) * 0.06
    base_g = np.full((H, W), 0.555, dtype=np.float32) + (dab_p - 0.5) * 0.09 + (macro_n - 0.5) * 0.07 + (dab_h - 0.5) * 0.045
    base_b = np.full((H, W), 0.195, dtype=np.float32) + (dab_p - 0.5) * 0.04 + (macro_n - 0.5) * 0.04

    seam_dark = (1.0 - seam) * 0.62 + np.exp(-d_seam / 12.0) * 0.16
    base_r = np.clip(base_r * (1.0 - seam_dark) + 0.16 * seam_dark, 0.08, 0.94)
    base_g = np.clip(base_g * (1.0 - seam_dark) + 0.11 * seam_dark, 0.06, 0.78)
    base_b = np.clip(base_b * (1.0 - seam_dark) + 0.06 * seam_dark, 0.03, 0.42)

    base_rgb = np.clip(np.round(np.stack([base_r, base_g, base_b], axis=-1) * 255.0), 0, 255).astype(np.uint8)

    ao = np.clip(0.95 - seam_dark * 0.55, 0.28, 1.0)
    rough = np.clip(0.42 + (0.5 - dab_h) * 0.12 + seam_dark * 0.24, 0.28, 0.80)
    metal = np.clip(0.54 - seam_dark * 0.22, 0.22, 0.68)
    mr_rgb = np.clip(np.round(np.stack([ao, rough, metal], axis=-1) * 255.0), 0, 255).astype(np.uint8)

    norm_rgb = height_to_normal_map(height, strength=3.3)
    em_rgb = np.zeros((H, W, 3), dtype=np.uint8)

    return {
        "baseColor": Image.fromarray(base_rgb, "RGB"),
        "metallicRoughness": Image.fromarray(mr_rgb, "RGB"),
        "normal": Image.fromarray(norm_rgb, "RGB"),
        "emissive": Image.fromarray(em_rgb, "RGB"),
    }


def build_emissive_beacon_material_set(size: int = 256) -> Dict[str, Image.Image]:
    """Restrained warm porthole / docking guide lamp material (sRGB emissive, soft warm frame)."""
    H = W = size
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u = xx / W
    v = yy / H
    # Soft warm glass center with dark recessed bevel frame at edges
    edge = np.minimum(np.minimum(u, 1.0 - u), np.minimum(v, 1.0 - v))
    glass = np.clip((edge - 0.08) / 0.12, 0.0, 1.0)
    glass = glass * glass * (3.0 - 2.0 * glass)
    noise = fbm_tile(H, W, 6, 6, 3, seed=7101)
    warm_core = glass * (0.86 + 0.14 * noise)

    base_rgb = np.stack([
        0.16 + 0.78 * warm_core,
        0.16 + 0.66 * warm_core,
        0.18 + 0.42 * warm_core,
    ], axis=-1)
    em_rgb = np.stack([
        0.96 * warm_core,
        0.80 * warm_core,
        0.48 * warm_core,
    ], axis=-1)
    mr_rgb = np.stack([
        np.full((H, W), 0.95, dtype=np.float32),
        np.full((H, W), 0.32, dtype=np.float32),
        np.full((H, W), 0.12, dtype=np.float32),
    ], axis=-1)
    norm_rgb = height_to_normal_map(0.35 + 0.45 * glass, strength=2.0)

    return {
        "baseColor": Image.fromarray(np.clip(np.round(base_rgb * 255.0), 0, 255).astype(np.uint8), "RGB"),
        "metallicRoughness": Image.fromarray(np.clip(np.round(mr_rgb * 255.0), 0, 255).astype(np.uint8), "RGB"),
        "normal": Image.fromarray(norm_rgb, "RGB"),
        "emissive": Image.fromarray(np.clip(np.round(em_rgb * 255.0), 0, 255).astype(np.uint8), "RGB"),
    }


def build_f3_impasto_brush_texture(size: int = 512, seed: int = 1337) -> Image.Image:
    """
    Deterministic toroidal 512x512 RGBA8 F3 impasto brush texture matching
    exp/f-ship-npr (feb35f8) contract:
      R = stroke height (centered 0.5)
      G = dH/du ridge slope (centered 0.5)
      B = dH/dv ridge slope (centered 0.5)
      A = warm/cool pigment dab variation (centered 0.5)
    """
    h0, p0 = stamp_painterly_dabs(size, size, count=140, rx_range=(0.16 * size, 0.30 * size), aspect_range=(3.8, 5.8), seed=seed, angle_jitter=0.07)
    h1, p1 = stamp_painterly_dabs(size, size, count=220, rx_range=(0.10 * size, 0.22 * size), aspect_range=(4.0, 6.4), seed=seed + 19, angle_jitter=0.09)
    h2, p2 = stamp_painterly_dabs(size, size, count=130, rx_range=(0.07 * size, 0.15 * size), aspect_range=(3.8, 6.6), seed=seed + 37, angle_jitter=0.11)
    height = np.clip(0.35 * h0 + 0.42 * h1 + 0.23 * h2, 0.0, 1.0)
    pigment = np.clip(0.38 * p0 + 0.40 * p1 + 0.22 * p2, 0.0, 1.0)

    # Toroidal smooth pass for crisp mipmap stability
    def smooth_tor(a: np.ndarray, w_side: float = 0.16) -> np.ndarray:
        wc = 1.0 - 2.0 * w_side
        t = wc * a + w_side * (np.roll(a, 1, axis=1) + np.roll(a, -1, axis=1))
        return wc * t + w_side * (np.roll(t, 1, axis=0) + np.roll(t, -1, axis=0))

    height = smooth_tor(height, 0.14)
    pigment = smooth_tor(pigment, 0.16)

    # Normalize around 0.5
    height = np.clip(0.5 + (height - height.mean()) * (0.18 / max(float(height.std()), 1e-5)), 0.0, 1.0)
    pigment = np.clip(0.5 + (pigment - pigment.mean()) * (0.18 / max(float(pigment.std()), 1e-5)), 0.0, 1.0)

    # Ridge slopes dH/du and dH/dv
    du = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 0.5
    dv = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 0.5
    du = np.clip(0.5 + du * (0.20 / max(float(du.std()), 1e-5)), 0.0, 1.0)
    dv = np.clip(0.5 + dv * (0.20 / max(float(dv.std()), 1e-5)), 0.0, 1.0)

    rgba = np.clip(np.round(np.stack([height, du, dv, pigment], axis=-1) * 255.0), 0, 255).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA")


def build_uv_checker_texture(size: int = 1024) -> Image.Image:
    """High-contrast numbered UV0 diagnostic checker texture to prove live UV sampling."""
    im = Image.new("RGB", (size, size), (24, 28, 36))
    draw = ImageDraw.Draw(im)
    cells = 16
    step = size // cells
    palette = [
        (228, 88, 66), (235, 168, 52), (72, 184, 148), (68, 148, 224),
        (168, 108, 218), (218, 114, 168), (118, 198, 86), (86, 198, 218),
    ]
    font = None
    for fp in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ):
        if Path(fp).exists():
            font = ImageFont.truetype(fp, max(12, step // 4))
            break
    if font is None:
        font = ImageFont.load_default()

    for r in range(cells):
        for c in range(cells):
            x0, y0 = c * step, r * step
            x1, y1 = x0 + step - 1, y0 + step - 1
            if (r + c) % 2 == 0:
                col = palette[(r // 2 + c // 2) % len(palette)]
            else:
                col = (36, 42, 54)
            draw.rectangle([x0, y0, x1, y1], fill=col, outline=(245, 248, 252))
            # Directional +U / +V corner ticks
            draw.line([x0 + 6, y0 + 10, x0 + 18, y0 + 10], fill=(255, 255, 255), width=2)
            draw.line([x0 + 10, y0 + 6, x0 + 10, y0 + 18], fill=(255, 235, 120), width=2)
            label = f"{chr(65 + c)}{r:X}"
            txt_col = (14, 18, 26) if (r + c) % 2 == 0 else (232, 238, 248)
            draw.text((x0 + step // 4, y0 + step // 3), label, fill=txt_col, font=font)
    return im


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    TEX_DIR.mkdir(parents=True, exist_ok=True)
    manifest: Dict[str, Dict] = {}

    sets = {
        "ceramic": build_ceramic_material_set(1024),
        "graphite": build_graphite_material_set(1024),
        "ochre": build_ochre_material_set(1024),
        "emissive": build_emissive_beacon_material_set(256),
    }

    color_spaces = {
        "baseColor": "sRGB",
        "metallicRoughness": "Linear (R=AO, G=Roughness, B=Metallic)",
        "normal": "Linear (Tangent-Space OpenGL +X/+Y/+Z)",
        "emissive": "sRGB",
    }

    for mat_name, maps in sets.items():
        for ch_name, img in maps.items():
            fname = f"{mat_name}_{ch_name}.png"
            out = TEX_DIR / fname
            img.save(out, optimize=True)
            manifest[fname] = {
                "material": mat_name,
                "channel": ch_name,
                "color_space": color_spaces[ch_name],
                "width": img.width,
                "height": img.height,
                "mode": img.mode,
                "bytes": out.stat().st_size,
                "sha256": sha256_file(out),
            }

    # F3 Impasto Brush Texture
    f3_img = build_f3_impasto_brush_texture(512, seed=1337)
    f3_path = TEX_DIR / "f3_impasto_brush_512.png"
    f3_img.save(f3_path, optimize=True)
    manifest[f3_path.name] = {
        "material": "shared_f3_brush",
        "channel": "RGBA_impasto",
        "color_space": "Linear (R=Height, G=dU, B=dV, A=PigmentShift)",
        "width": f3_img.width,
        "height": f3_img.height,
        "mode": f3_img.mode,
        "bytes": f3_path.stat().st_size,
        "sha256": sha256_file(f3_path),
    }

    # Diagnostic UV Checker
    chk_img = build_uv_checker_texture(1024)
    chk_path = TEX_DIR / "diag_uv_checker_1024.png"
    chk_img.save(chk_path, optimize=True)
    manifest[chk_path.name] = {
        "material": "diagnostic",
        "channel": "uv_checker",
        "color_space": "sRGB",
        "width": chk_img.width,
        "height": chk_img.height,
        "mode": chk_img.mode,
        "bytes": chk_path.stat().st_size,
        "sha256": sha256_file(chk_path),
    }

    (TEX_DIR / "textures_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Generated {len(manifest)} PBR/NPR/Diagnostic textures in {TEX_DIR}")
    for k, v in manifest.items():
        print(f"  {k:36s} {v['width']}x{v['height']} {v['mode']:4s} {v['bytes']:9d} B  [{v['color_space']}]")


if __name__ == "__main__":
    main()
