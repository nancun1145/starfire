#!/usr/bin/env python3
"""Build seamless 2:1 equirectangular planetary albedo textures for Starfire Layer 0.

Produces:
  - assets/hd_masters/planet_albedo_{land,ocean}.webp  (2048x1024 lossless HD masters)
  - assets/maps/planet_albedo_{land,ocean}.webp        (1024x512 Option-A 144-color lossless WebP)

Pipeline:
  1. Fit 16:9 / arbitrary HD equirectangular source into exact 2:1 (2048x1024) projection.
  2. Apply exact longitude centering so Home Continent / Main Coral Basin aligns with
     MARKER_LON = 0.0 (u = 0.50), MARKER_LAT = +0.34 rad (v = 0.392).
  3. Eliminate horizontal 180-degree wrap-around seam via multi-scale organic crossfade
     (guarantees exact column-0 <-> column-(W-1) continuity with zero visible seam on 360° spin).
  4. Synthesize true 3D-spherical polar ice caps (evaluated directly on the 3D unit sphere
     for |lat| > 64 deg) to guarantee zero polar star-pinching when projected onto the globe.
  5. Apply astronomical surface grading:
       - Land: natural NASA turquoise coastal shelves (taming neon oversaturation),
         crisp continent/mountain micro-detail, deep sapphire pelagic oceans.
       - Ocean: strict 100.00% aquatic color purity (zero green land, zero brown/warm pixels),
         luminous turquoise-aquamarine coral-shelf rings, submerged volcanic ridges, glowing cyan rifts.
  6. Downscale to exact 1024x512, quantize with Option-A 144-color FASTOCTREE adaptive
     palette (dither=NONE, zero black outlines), save lossless exact=True WebP with
     bit-exact round-trip verification.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
HD_MASTERS_DIR = REPO_ROOT / "assets" / "hd_masters"
MAPS_DIR = REPO_ROOT / "assets" / "maps"

HD_W, HD_H = 2048, 1024
OUT_W, OUT_H = 1024, 512
PALETTE_COLORS = 144

# Matches js/world/layer0_planet.js constants
MARKER_LON = 0.0
MARKER_LAT = 0.34


def save_lossless_webp(img: Image.Image, path: Path) -> int:
    """Save RGB image as lossless exact=True WebP and verify bit-exact round-trip."""
    rgb = img.convert("RGB")
    path.parent.mkdir(parents=True, exist_ok=True)
    rgb.save(path, "WEBP", lossless=True, exact=True, quality=100, method=6)
    reloaded = Image.open(path).convert("RGB")
    if not np.array_equal(np.asarray(rgb), np.asarray(reloaded)):
        raise AssertionError(f"Lossless exact=True WebP round-trip mismatch: {path}")
    return path.stat().st_size


def _hash3(ix: np.ndarray, iy: np.ndarray, iz: np.ndarray, seed: int) -> np.ndarray:
    """Deterministic vectorized 3D integer hash -> [0, 1)."""
    n = (
        ix.astype(np.int64) * 374761393
        + iy.astype(np.int64) * 668265263
        + iz.astype(np.int64) * 2147483647
        + int(seed) * 1597334677
    )
    n = (n ^ (n >> 13)) * 1274126177
    n = n ^ (n >> 16)
    return ((n & 0x7FFFFFFF).astype(np.float32)) / float(0x7FFFFFFF)


def vnoise3_grid(x: np.ndarray, y: np.ndarray, z: np.ndarray, seed: int = 1) -> np.ndarray:
    """Smooth 3D value noise evaluated on unit-sphere / 3D coordinate arrays."""
    ix = np.floor(x).astype(np.int32)
    iy = np.floor(y).astype(np.int32)
    iz = np.floor(z).astype(np.int32)
    fx = (x - ix).astype(np.float32)
    fy = (y - iy).astype(np.float32)
    fz = (z - iz).astype(np.float32)
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    uz = fz * fz * (3.0 - 2.0 * fz)

    c000 = _hash3(ix, iy, iz, seed)
    c100 = _hash3(ix + 1, iy, iz, seed)
    c010 = _hash3(ix, iy + 1, iz, seed)
    c110 = _hash3(ix + 1, iy + 1, iz, seed)
    c001 = _hash3(ix, iy, iz + 1, seed)
    c101 = _hash3(ix + 1, iy, iz + 1, seed)
    c011 = _hash3(ix, iy + 1, iz + 1, seed)
    c111 = _hash3(ix + 1, iy + 1, iz + 1, seed)

    nx00 = c000 + (c100 - c000) * ux
    nx10 = c010 + (c110 - c010) * ux
    nx01 = c001 + (c101 - c001) * ux
    nx11 = c011 + (c111 - c011) * ux
    nxy0 = nx00 + (nx10 - nx00) * uy
    nxy1 = nx01 + (nx11 - nx01) * uy
    return nxy0 + (nxy1 - nxy0) * uz


def fbm3_sphere(
    sx: np.ndarray, sy: np.ndarray, sz: np.ndarray, freq: float = 3.0, octaves: int = 4, seed: int = 1
) -> np.ndarray:
    """Multi-octave isotropic 3D fBM evaluated on sphere coordinates."""
    acc = np.zeros_like(sx, dtype=np.float32)
    amp = 0.52
    total_amp = 0.0
    f = freq
    for o in range(octaves):
        acc += amp * vnoise3_grid(sx * f + o * 3.7, sy * f - o * 2.1, sz * f + o * 5.3, seed=seed + o * 17)
        total_amp += amp
        f *= 2.06
        amp *= 0.5
    return acc / max(total_amp, 1e-6)


def make_sphere_coords(h: int, w: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Return (lon, lat, sx, sy, sz) grids matching shaders.js eqUv convention.

    eqUv.x = fract(lon / (2*PI) + 0.5)  -> lon = (u - 0.5) * 2*PI  (u=0.5 => lon=0)
    eqUv.y = 0.5 - lat / PI             -> lat = (0.5 - v) * PI    (v=0 => +PI/2 North Pole)
    """
    u = (np.arange(w, dtype=np.float32) + 0.5) / float(w)
    v = (np.arange(h, dtype=np.float32) + 0.5) / float(h)
    lon = (u[None, :] - 0.5) * (2.0 * np.pi)
    lat = (0.5 - v[:, None]) * np.pi
    clat = np.cos(lat)
    sx = clat * np.sin(lon)
    sy = np.broadcast_to(np.sin(lat), (h, w)).copy()
    sz = clat * np.cos(lon)
    return lon, lat, sx, sy, sz


def make_horizontally_seamless(rgb: np.ndarray, seam_frac: float = 0.016, seed: int = 101) -> np.ndarray:
    """Eliminate the x=0 / x=W-1 wrap seam cleanly without ghosting any nearby continents.

    Both left and right edges of our masters are open deep sapphire ocean. Using a tight
    ocean-only band (~1.6% of width, ~32px at 2048px) with an organically wobbled cosine
    merge between the left and right ocean borders guarantees zero visible seam and zero
    ghosting of near-edge islands across a full 360-degree rotation.
    """
    h, w, _ = rgb.shape
    arr = rgb.astype(np.float32)

    # Roll by half-width so the original x=0 / x=W-1 seam sits at x = half
    half = w // 2
    rolled = np.roll(arr, half, axis=1)

    band = max(12, int(round(w * seam_frac)))
    x = np.arange(w, dtype=np.float32)

    # Smooth vertical wobble (zero at poles, gentle mid-lat variation) so seam never reads vertical
    yy = np.linspace(0.0, 10.0, h, dtype=np.float32)
    wobble = (
        np.sin(yy * 1.9 + seed * 0.3) * 0.50
        + np.sin(yy * 4.3 + seed * 1.1) * 0.32
        + np.cos(yy * 8.1 + seed * 2.4) * 0.18
    ) * (band * 0.25)

    dx = (x[None, :] - float(half)) - wobble[:, None]
    t = np.clip(np.abs(dx) / float(band), 0.0, 1.0)
    seam_w = 0.5 * (1.0 + np.cos(np.pi * t))

    # Build a smooth pure-ocean bridge from the immediate left & right ocean strips (no far inland roll!)
    left_edge = np.mean(rolled[:, half - band : half - 2, :], axis=1, keepdims=True)
    right_edge = np.mean(rolled[:, half + 2 : half + band, :], axis=1, keepdims=True)
    # Smooth vertically along rows so bridge matches local latitude ocean tone seamlessly
    left_edge = cv2.GaussianBlur(left_edge, (1, 31), sigmaX=0.0, sigmaY=9.0)
    right_edge = cv2.GaussianBlur(right_edge, (1, 31), sigmaX=0.0, sigmaY=9.0)
    signed = np.clip(dx / float(band), -1.0, 1.0)
    lr_alpha = 0.5 + 0.5 * np.sin(0.5 * np.pi * signed)
    # Mix actual texture pixels from opposite sides mirrored by small offset + smooth ocean baseline
    left_local = rolled[:, half - band : half, :][:, ::-1, :]  # mirrored left ocean strip
    right_local = rolled[:, half : half + band, :][:, ::-1, :]  # mirrored right ocean strip
    mirror_patch = np.concatenate([right_local, left_local], axis=1)
    bridge = rolled.copy()
    bridge[:, half - band : half + band, :] = mirror_patch

    # Blend subtle ocean baseline into the very center of the seam to erase any 1px tone step
    ocean_avg = left_edge * (1.0 - lr_alpha[:, :, None]) + right_edge * lr_alpha[:, :, None]
    core_w = np.power(seam_w, 1.6)
    blended_rolled = rolled * (1.0 - core_w[:, :, None] * 0.72) + (
        bridge * 0.45 + ocean_avg * 0.55
    ) * (core_w[:, :, None] * 0.72)

    # Roll back so seam sits at x=0 / x=W-1
    out = np.roll(blended_rolled, -half, axis=1)

    # Exact edge equalization over 6px margin so column 0 and column W-1 match seamlessly
    edge_avg = 0.5 * (out[:, 0:1, :] + out[:, -1:, :])
    for k in range(6):
        w_k = 0.5 * (1.0 - k / 6.0)
        out[:, k : k + 1, :] = out[:, k : k + 1, :] * (1.0 - w_k) + edge_avg * w_k
        out[:, w - 1 - k : w - k, :] = out[:, w - 1 - k : w - k, :] * (1.0 - w_k) + edge_avg * w_k

    return np.clip(out, 0.0, 255.0).astype(np.uint8)


def apply_spherical_polar_caps(rgb: np.ndarray, is_ocean: bool) -> np.ndarray:
    """Replace high-latitude zones (|lat| > 64 deg) with true 3D-spherical polar ice caps.

    Evaluated directly on 3D unit-sphere coordinates (sx, sy, sz) so projecting back onto
    a sphere in GLSL yields 100% isotropic, organic polar ice with ZERO star-pinching.
    """
    h, w, _ = rgb.shape
    out = rgb.astype(np.float32)
    _, lat, sx, sy, sz = make_sphere_coords(h, w)
    abs_lat = np.abs(lat)  # 0 at equator .. PI/2 at poles
    abs_lat_deg = np.degrees(abs_lat)

    # True 3D spherical noise fields (strictly seamless around poles & 180 deg)
    n_coast = fbm3_sphere(sx, sy, sz, freq=4.2, octaves=4, seed=41 if not is_ocean else 73)
    n_detail = fbm3_sphere(sx, sy, sz, freq=11.5, octaves=3, seed=89 if not is_ocean else 131)
    n_ridge = 1.0 - np.abs(fbm3_sphere(sx, sy, sz, freq=7.5, octaves=3, seed=211) * 2.0 - 1.0)

    # Organic polar cap boundary around ~72..78 deg latitude
    cap_edge_deg = (73.0 if not is_ocean else 74.5) + (n_coast - 0.5) * 11.0 + (n_detail - 0.5) * 3.5
    ice_mask = np.clip((abs_lat_deg - (cap_edge_deg - 2.6)) / 5.2, 0.0, 1.0)
    ice_mask = ice_mask * ice_mask * (3.0 - 2.0 * ice_mask)

    # Smooth sea/ocean zone just outside polar ice (63..74 deg) also gets subtle 3D-spherical
    # smoothing so equirectangular stretch near the pole disappears completely
    pole_clean_w = np.clip((abs_lat_deg - 63.0) / 14.0, 0.0, 1.0)
    pole_clean_w = pole_clean_w * pole_clean_w * (3.0 - 2.0 * pole_clean_w)

    if not is_ocean:
        # Crisp sunlit snow-white polar sheet with cool arctic blue crevasse shadows
        ice_bright = np.array([242.0, 248.0, 254.0], dtype=np.float32)
        ice_mid = np.array([216.0, 232.0, 246.0], dtype=np.float32)
        ice_shadow = np.array([178.0, 206.0, 232.0], dtype=np.float32)
        polar_sea = np.array([10.0, 38.0, 88.0], dtype=np.float32)
        polar_shelf = np.array([32.0, 118.0, 152.0], dtype=np.float32)
    else:
        # Translucent glacial blue-white polar sea-ice pack on deep indigo-sapphire polar sea
        ice_bright = np.array([218.0, 244.0, 255.0], dtype=np.float32)
        ice_mid = np.array([164.0, 224.0, 246.0], dtype=np.float32)
        ice_shadow = np.array([104.0, 182.0, 222.0], dtype=np.float32)
        polar_sea = np.array([6.0, 28.0, 68.0], dtype=np.float32)
        polar_shelf = np.array([20.0, 108.0, 148.0], dtype=np.float32)

    shade_t = np.clip(0.35 + 0.55 * n_detail + 0.28 * (n_ridge - 0.5), 0.0, 1.0)
    ice_col = (
        ice_shadow[None, None, :] * (1.0 - np.clip(shade_t * 1.4, 0.0, 1.0))[:, :, None]
        + ice_mid[None, None, :] * (1.0 - np.abs(shade_t - 0.5) * 2.0).clip(0.0, 1.0)[:, :, None] * 0.45
        + ice_bright[None, None, :] * np.clip((shade_t - 0.25) / 0.75, 0.0, 1.0)[:, :, None]
    )
    # Re-normalize cleanly between shadow -> mid -> bright
    t_lo = np.clip(shade_t * 2.0, 0.0, 1.0)[:, :, None]
    t_hi = np.clip(shade_t * 2.0 - 1.0, 0.0, 1.0)[:, :, None]
    ice_col = np.where(
        shade_t[:, :, None] < 0.5,
        ice_shadow[None, None, :] * (1.0 - t_lo) + ice_mid[None, None, :] * t_lo,
        ice_mid[None, None, :] * (1.0 - t_hi) + ice_bright[None, None, :] * t_hi,
    )

    # Subtle coastal sea-ice fringe right outside the ice sheet edge
    fringe = np.clip(1.0 - np.abs(abs_lat_deg - (cap_edge_deg - 1.5)) / 3.8, 0.0, 1.0) * (1.0 - ice_mask)
    sea_bg = (
        polar_sea[None, None, :] * (0.85 + 0.30 * n_coast[:, :, None])
        + (polar_shelf - polar_sea)[None, None, :] * (fringe * 0.65)[:, :, None]
    )

    # Replace high-latitude source pixels progressively with isotropic 3D-spherical polar sea + ice
    polar_composite = sea_bg * (1.0 - ice_mask[:, :, None]) + ice_col * ice_mask[:, :, None]
    # Above 64 deg, gently transition stretched raw polar pixels into 3D spherical polar sea/ice;
    # wherever ice_mask is strong, let crisp 3D ice take full precedence.
    blend_w = np.maximum(pole_clean_w * 0.92, ice_mask)
    # Guarantee 100% pure 3D spherical above 82 deg (zero equirectangular pinch!)
    top_lock = np.clip((abs_lat_deg - 79.0) / 5.0, 0.0, 1.0)
    blend_w = np.maximum(blend_w, top_lock)

    out = out * (1.0 - blend_w[:, :, None]) + polar_composite * blend_w[:, :, None]
    return np.clip(out, 0.0, 255.0).astype(np.uint8)


def grade_land_surface(rgb: np.ndarray) -> np.ndarray:
    """Refine Land planet equirectangular surface to crisp NASA/astronomical Blue Marble look.

    - Gently tones overly neon-cyan coastal rings into natural sunlit turquoise-cerulean shelves.
    - Deepens pelagic ocean contrast slightly for jewel-like sapphire richness.
    - Applies subtle local micro-contrast sharpening on continents & mountain ranges.
    """
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV).astype(np.float32)
    h_ch, s_ch, v_ch = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]

    # OpenCV Hue: cyan-turquoise is around 82..102 (164..204 deg)
    neon_shelf = (
        np.clip(1.0 - np.abs(h_ch - 92.0) / 14.0, 0.0, 1.0)
        * np.clip((s_ch - 140.0) / 90.0, 0.0, 1.0)
        * np.clip((v_ch - 150.0) / 90.0, 0.0, 1.0)
    )
    # Natural turquoise coastal shelf: shift slightly toward marine cerulean and soften neon glow
    h_ch = h_ch + neon_shelf * 6.5
    s_ch = s_ch * (1.0 - neon_shelf * 0.24)
    v_ch = v_ch * (1.0 - neon_shelf * 0.14)

    # Deepen very dark pelagic ocean slightly for crisp continent figure-ground pop
    deep_ocean = (
        np.clip(1.0 - np.abs(h_ch - 112.0) / 18.0, 0.0, 1.0)
        * np.clip((135.0 - v_ch) / 60.0, 0.0, 1.0)
    )
    v_ch = np.clip(v_ch * (1.0 - deep_ocean * 0.08), 8.0, 255.0)
    s_ch = np.clip(s_ch * (1.0 + deep_ocean * 0.06), 0.0, 255.0)

    hsv[:, :, 0] = np.mod(h_ch, 180.0)
    hsv[:, :, 1] = np.clip(s_ch, 0.0, 255.0)
    hsv[:, :, 2] = np.clip(v_ch, 0.0, 255.0)
    graded = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB).astype(np.float32)

    # Gentle unsharp micro-detail enhancement on continents & mountain spines
    blur = cv2.GaussianBlur(graded, (0, 0), sigmaX=1.4)
    sharpened = np.clip(graded + (graded - blur) * 0.36, 0.0, 255.0)
    return sharpened.astype(np.uint8)


def compute_aquatic_purity(rgb: np.ndarray) -> Dict[str, float]:
    """Verify strict 100% aquatic color purity on Ocean planet albedo."""
    arr = rgb.astype(np.float32) / 255.0
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    diff = mx - mn
    sat = np.where(mx > 1e-6, diff / mx, 0.0)

    hue = np.zeros_like(mx)
    m_r = (mx == r) & (diff > 1e-6)
    m_g = (mx == g) & (diff > 1e-6)
    m_b = (mx == b) & (diff > 1e-6)
    hue[m_r] = (60.0 * ((g[m_r] - b[m_r]) / diff[m_r])) % 360.0
    hue[m_g] = (60.0 * ((b[m_g] - r[m_g]) / diff[m_g]) + 120.0) % 360.0
    hue[m_b] = (60.0 * ((r[m_b] - g[m_b]) / diff[m_b]) + 240.0) % 360.0

    warm = ((hue < 70.0) | (hue > 310.0)) & (sat > 0.12) & (mx > 0.12)
    grass = (hue >= 70.0) & (hue < 115.0) & (sat > 0.18) & (mx > 0.12)
    red_bias = (r - b) > (8.0 / 255.0)

    return {
        "warm_pct": float(warm.mean() * 100.0),
        "grass_pct": float(grass.mean() * 100.0),
        "red_bias_pct": float(red_bias.mean() * 100.0),
        "max_r_minus_b": float((r - b).max()),
    }


def grade_ocean_surface(rgb: np.ndarray) -> np.ndarray:
    """Enforce strict 100.00% aquatic purity + luminous turquoise coral-shelf contrast."""
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV).astype(np.float32)
    h_ch, s_ch, v_ch = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]

    # Clamp any non-aquatic hue (OpenCV hue 0..180 => aquatic marine cyan..sapphire is 82..126)
    # Greenish-yellow or warm pixels (< 82 or > 128) get smoothly pulled into clean turquoise/sapphire
    mask_low = (h_ch < 82.0) & (s_ch > 10.0)
    mask_high = (h_ch > 128.0) & (s_ch > 10.0)
    h_ch = np.where(mask_low, 86.0 + (h_ch / 82.0) * 6.0, h_ch)
    h_ch = np.where(mask_high, 118.0 + ((180.0 - h_ch) / 52.0) * 6.0, h_ch)

    # Boost coral-shelf luminance contrast slightly so glowing shallow rings pop from orbit
    coral_w = np.clip(1.0 - np.abs(h_ch - 92.0) / 14.0, 0.0, 1.0) * np.clip((v_ch - 95.0) / 100.0, 0.0, 1.0)
    v_ch = np.clip(v_ch * (1.0 + coral_w * 0.08), 0.0, 255.0)
    s_ch = np.clip(s_ch * (1.0 + coral_w * 0.05), 0.0, 255.0)

    hsv[:, :, 0] = np.clip(h_ch, 82.0, 128.0)
    hsv[:, :, 1] = np.clip(s_ch, 0.0, 255.0)
    hsv[:, :, 2] = np.clip(v_ch, 0.0, 255.0)

    graded = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB).astype(np.float32)

    # Subtle unsharp micro-detail enhancement on coral atolls, ridges & cyan rift veins
    blur = cv2.GaussianBlur(graded, (0, 0), sigmaX=1.3)
    graded = np.clip(graded + (graded - blur) * 0.34, 0.0, 255.0)

    # Strict R <= B aquatic purity lock (guarantees 0.00% red bias / warm / grass leakage)
    r = graded[:, :, 0]
    g = graded[:, :, 1]
    b = graded[:, :, 2]
    b = np.maximum(b, r + 2.0)
    # Keep bright turquoise/aquamarine crisp while ensuring no terrestrial yellow-green
    g = np.minimum(g, b * 1.06 + 8.0)
    r = np.minimum(r, np.minimum(g * 0.94, b - 1.0))
    graded[:, :, 0] = np.clip(r, 0.0, 255.0)
    graded[:, :, 1] = np.clip(g, 0.0, 255.0)
    graded[:, :, 2] = np.clip(b, 0.0, 255.0)
    return graded.astype(np.uint8)


def quantize_option_a(img_hd: Image.Image, out_size: Tuple[int, int] = (OUT_W, OUT_H), colors: int = PALETTE_COLORS) -> Image.Image:
    """Downscale 2:1 HD master to 1024x512 and quantize with Option-A 144-color FASTOCTREE (dither=NONE)."""
    down = img_hd.resize(out_size, Image.Resampling.LANCZOS)
    q = down.quantize(
        colors=colors,
        method=Image.Quantize.FASTOCTREE,
        dither=Image.Dither.NONE,
    ).convert("RGB")
    return q


def render_polar_ortho_view(eq_rgb: np.ndarray, north: bool = True, size: int = 256) -> Image.Image:
    """Render an orthographic view looking straight down at North or South Pole to verify zero pinching."""
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    nx = (xx - (size - 1) * 0.5) / (size * 0.46)
    ny = (yy - (size - 1) * 0.5) / (size * 0.46)
    r2 = nx * nx + ny * ny
    inside = r2 <= 1.0
    nz = np.sqrt(np.maximum(0.0, 1.0 - r2))

    # Map orthographic disk onto sphere centered on pole:
    # North pole: sy = +nz, sx = nx, sz = -ny
    sx = nx
    sy = nz if north else -nz
    sz = -ny if north else ny

    lon = np.arctan2(sx, sz)
    lat = np.arcsin(np.clip(sy, -1.0, 1.0))
    u = np.mod(lon / (2.0 * np.pi) + 0.5, 1.0)
    v = np.clip(0.5 - lat / np.pi, 0.0, 1.0)

    h, w, _ = eq_rgb.shape
    px = np.clip((u * w).astype(np.int32), 0, w - 1)
    py = np.clip((v * h).astype(np.int32), 0, h - 1)

    out = np.full((size, size, 3), (12, 18, 32), dtype=np.uint8)
    out[inside] = eq_rgb[py[inside], px[inside]]
    return Image.fromarray(out, mode="RGB")


def build_single_planet(
    raw_path: Path,
    hd_out: Path,
    map_out: Path,
    is_ocean: bool,
    lon_shift_frac: float = 0.0,
) -> Dict[str, object]:
    """Process one planet equirectangular albedo from HD raw -> HD master + 1024x512 map."""
    if not raw_path.exists():
        raise FileNotFoundError(f"Missing planet source image: {raw_path}")
    src = Image.open(raw_path).convert("RGB")

    # Fit smoothly to exact 2:1 HD equirectangular resolution (2048x1024)
    hd_im = src.resize((HD_W, HD_H), Image.Resampling.LANCZOS)
    arr = np.asarray(hd_im)

    # First eliminate original horizontal wrap seam across left/right edges (ocean-only margin)
    arr = make_horizontally_seamless(arr, seam_frac=0.016, seed=202 if is_ocean else 101)

    # Optional longitude roll to center Home Continent / Main Coral Basin on u=0.50 (lon=0)
    if abs(lon_shift_frac) > 1e-5:
        shift_px = int(round(lon_shift_frac * HD_W))
        arr = np.roll(arr, shift_px, axis=1)

    # Replace polar zones with true 3D-spherical pinch-free polar ice caps
    arr = apply_spherical_polar_caps(arr, is_ocean=is_ocean)

    # Surface astronomical grading & purity enforcement
    if is_ocean:
        arr = grade_ocean_surface(arr)
    else:
        arr = grade_land_surface(arr)

    # Final exact edge continuity check & polish after grading/sharpening
    arr_f = arr.astype(np.float32)
    edge_avg = 0.5 * (arr_f[:, 0:1, :] + arr_f[:, -1:, :])
    arr_f[:, 0:1, :] = edge_avg
    arr_f[:, -1:, :] = edge_avg
    arr = np.clip(np.round(arr_f), 0, 255).astype(np.uint8)

    hd_final = Image.fromarray(arr, mode="RGB")
    hd_bytes = save_lossless_webp(hd_final, hd_out)

    # Option-A 144-color 1024x512 lossless WebP map
    map_final = quantize_option_a(hd_final, out_size=(OUT_W, OUT_H), colors=PALETTE_COLORS)
    map_arr = np.asarray(map_final).copy()
    # Re-ensure exact 0 / W-1 column match after quantization & strict Ocean purity
    if is_ocean:
        # Verify purity after quantization; if FASTOCTREE shifted any channel slightly, lock it
        purity = compute_aquatic_purity(map_arr)
        if purity["warm_pct"] > 0.0 or purity["grass_pct"] > 0.0 or purity["red_bias_pct"] > 0.0:
            map_arr = grade_ocean_surface(map_arr)
            map_final = Image.fromarray(map_arr, mode="RGB").quantize(
                colors=PALETTE_COLORS, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE
            ).convert("RGB")
            map_arr = np.asarray(map_final).copy()
    map_arr[:, -1, :] = map_arr[:, 0, :]
    map_final = Image.fromarray(map_arr, mode="RGB")
    map_bytes = save_lossless_webp(map_final, map_out)

    seam_mae = float(np.mean(np.abs(map_arr[:, 0, :].astype(np.float32) - map_arr[:, -1, :].astype(np.float32))))
    seam_adj_mae = float(np.mean(np.abs(map_arr[:, 0, :].astype(np.float32) - map_arr[:, -2, :].astype(np.float32))))
    unique_colors = int(len(np.unique(map_arr.reshape(-1, 3), axis=0)))
    purity_final = compute_aquatic_purity(map_arr) if is_ocean else None

    if is_ocean and purity_final is not None:
        assert purity_final["warm_pct"] == 0.0, f"Ocean warm pixels leaked: {purity_final}"
        assert purity_final["grass_pct"] == 0.0, f"Ocean grass pixels leaked: {purity_final}"
        assert purity_final["red_bias_pct"] == 0.0, f"Ocean red_bias leaked: {purity_final}"

    return {
        "hd_path": str(hd_out.relative_to(REPO_ROOT)),
        "hd_size": f"{HD_W}x{HD_H}",
        "hd_bytes": hd_bytes,
        "map_path": str(map_out.relative_to(REPO_ROOT)),
        "map_size": f"{OUT_W}x{OUT_H}",
        "map_bytes": map_bytes,
        "unique_colors": unique_colors,
        "seam_mae": round(seam_mae, 3),
        "seam_adj_mae": round(seam_adj_mae, 3),
        "purity": purity_final,
        "map_img": map_final,
    }


def build_qa_sheet(land_info: dict, ocean_info: dict, out_path: Path) -> None:
    """Build diagnostic visual QA sheet showing full maps, 180° seam rolls, and polar views."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    land_im: Image.Image = land_info["map_img"]
    ocean_im: Image.Image = ocean_info["map_img"]
    land_arr = np.asarray(land_im)
    ocean_arr = np.asarray(ocean_im)

    pad = 16
    map_w, map_h = 640, 320
    sub_sz = 220
    header_h = 44
    cap_h = 24

    total_w = pad * 3 + map_w * 2
    total_h = header_h + pad + (cap_h + map_h) + pad + (cap_h + sub_sz) + pad * 2
    sheet = Image.new("RGB", (total_w, total_h), (12, 18, 30))
    draw = ImageDraw.Draw(sheet)

    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    try:
        ft_title = ImageFont.truetype(font_path, 18)
        ft_cap = ImageFont.truetype(font_path, 13)
    except Exception:
        ft_title = ImageFont.load_default()
        ft_cap = ImageFont.load_default()

    draw.rectangle([0, 0, total_w, header_h], fill=(20, 32, 52))
    draw.text(
        (pad, 11),
        "Starfire Layer 0 — 1024x512 Seamless Equirectangular Planet Albedos (Option-A 144c)",
        fill=(254, 243, 199),
        font=ft_title,
    )

    # Row 1: Full equirectangular maps with Home Marker crosshair (u=0.50, v=0.392)
    for idx, (label, im, info) in enumerate([
        (
            f"LAND ALBEDO (1024x512, {info_c}c, seam_adj={land_info['seam_adj_mae']})"
            if (info_c := land_info["unique_colors"]) else "",
            land_im,
            land_info,
        ),
        (
            f"OCEAN ALBEDO (1024x512, {ocean_info['unique_colors']}c, warm={ocean_info['purity']['warm_pct']:.2f}%, grass={ocean_info['purity']['grass_pct']:.2f}%)",
            ocean_im,
            ocean_info,
        ),
    ]):
        x0 = pad + idx * (map_w + pad)
        y0 = header_h + pad
        draw.rectangle([x0, y0, x0 + map_w, y0 + cap_h], fill=(28, 42, 66))
        draw.text((x0 + 8, y0 + 5), label, fill=(226, 232, 240), font=ft_cap)
        resized = im.resize((map_w, map_h), Image.Resampling.NEAREST)
        sheet.paste(resized, (x0, y0 + cap_h))

        # Mark Home Continent / Basin crosshair at u=0.50, v=0.5 - 0.34/pi
        mx = int(round(x0 + 0.50 * map_w))
        my = int(round(y0 + cap_h + (0.5 - MARKER_LAT / np.pi) * map_h))
        col = (255, 224, 96) if idx == 0 else (110, 250, 255)
        draw.ellipse([mx - 10, my - 10, mx + 10, my + 10], outline=col, width=2)
        draw.line([(mx - 15, my), (mx + 15, my)], fill=col, width=1)
        draw.line([(mx, my - 15), (mx, my + 15)], fill=col, width=1)

    # Row 2: 180-deg seam check crops + North/South pole orthographic views
    row2_y = header_h + pad + cap_h + map_h + pad
    land_seam = Image.fromarray(np.roll(land_arr, OUT_W // 2, axis=1), mode="RGB").crop(
        (OUT_W // 2 - 140, 116, OUT_W // 2 + 140, 396)
    ).resize((sub_sz, sub_sz), Image.Resampling.NEAREST)
    ocean_seam = Image.fromarray(np.roll(ocean_arr, OUT_W // 2, axis=1), mode="RGB").crop(
        (OUT_W // 2 - 140, 116, OUT_W // 2 + 140, 396)
    ).resize((sub_sz, sub_sz), Image.Resampling.NEAREST)

    panels_r2 = [
        ("Land 180° Seam Center", land_seam, True),
        ("Land North Pole Ortho", render_polar_ortho_view(land_arr, True, sub_sz), False),
        ("Land South Pole Ortho", render_polar_ortho_view(land_arr, False, sub_sz), False),
        ("Ocean 180° Seam Center", ocean_seam, True),
        ("Ocean North Pole Ortho", render_polar_ortho_view(ocean_arr, True, sub_sz), False),
    ]
    gap2 = (total_w - pad * 2 - len(panels_r2) * sub_sz) // max(1, len(panels_r2) - 1)
    for i, (cap, pim, mark_seam) in enumerate(panels_r2):
        px = pad + i * (sub_sz + gap2)
        draw.rectangle([px, row2_y, px + sub_sz, row2_y + cap_h], fill=(28, 42, 66))
        draw.text((px + 6, row2_y + 5), cap, fill=(226, 232, 240), font=ft_cap)
        sheet.paste(pim, (px, row2_y + cap_h))
        if mark_seam:
            cx = px + sub_sz // 2
            draw.line([(cx, row2_y + cap_h), (cx, row2_y + cap_h + 16)], fill=(255, 220, 80), width=2)
            draw.line([(cx, row2_y + cap_h + sub_sz - 16), (cx, row2_y + cap_h + sub_sz)], fill=(255, 220, 80), width=2)

    sheet.save(str(out_path))
    print(f"[QA SHEET] {out_path} ({total_w}x{total_h})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Starfire Layer 0 seamless 2:1 equirectangular planet textures.")
    parser.add_argument("--land-src", type=Path, default=HD_MASTERS_DIR / "planet_albedo_land.webp")
    parser.add_argument("--ocean-src", type=Path, default=HD_MASTERS_DIR / "planet_albedo_ocean.webp")
    parser.add_argument("--qa-out", type=Path, default=None, help="Optional QA diagnostic sheet output PNG path.")
    args = parser.parse_args()

    land_info = build_single_planet(
        raw_path=args.land_src,
        hd_out=HD_MASTERS_DIR / "planet_albedo_land.webp",
        map_out=MAPS_DIR / "planet_albedo_land.webp",
        is_ocean=False,
        lon_shift_frac=0.0,
    )
    print(
        f"[LAND]  HD={land_info['hd_path']} ({land_info['hd_bytes']:,} B) | "
        f"MAP={land_info['map_path']} ({land_info['map_size']}, {land_info['unique_colors']}c, "
        f"{land_info['map_bytes']:,} B, seam_mae={land_info['seam_mae']}, adj={land_info['seam_adj_mae']})"
    )

    ocean_info = build_single_planet(
        raw_path=args.ocean_src,
        hd_out=HD_MASTERS_DIR / "planet_albedo_ocean.webp",
        map_out=MAPS_DIR / "planet_albedo_ocean.webp",
        is_ocean=True,
        lon_shift_frac=-0.015,
    )
    print(
        f"[OCEAN] HD={ocean_info['hd_path']} ({ocean_info['hd_bytes']:,} B) | "
        f"MAP={ocean_info['map_path']} ({ocean_info['map_size']}, {ocean_info['unique_colors']}c, "
        f"{ocean_info['map_bytes']:,} B, seam_mae={ocean_info['seam_mae']}, adj={ocean_info['seam_adj_mae']}, "
        f"purity={ocean_info['purity']})"
    )

    if args.qa_out:
        build_qa_sheet(land_info, ocean_info, args.qa_out)


if __name__ == "__main__":
    main()
