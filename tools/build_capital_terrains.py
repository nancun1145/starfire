#!/usr/bin/env python3
"""Build Starfire True-Color 2x HD 2560x1440 Capital Terrain Masters.

Produces 1:1 pixel-locked dual terrain pairs (full 24-bit true-color 2x HD 2560x1440 WebP,
mapped 2.00 texels/world-unit onto 1280x720 logical L2 world coordinates so terrain texel
density matches @2x HD AoE2 building atlases 1:1 even at 1.4x-2.0x Retina zoom):
  - assets/hd_masters/capital_{land,ocean}_{wild,paved}.webp  (lossless 1376x768 HD masters)
  - assets/maps/capital_{land,ocean}_{wild,paved}.webp        (2560x1440 true-color 2x HD maps)

True 2x HD 2560x1440 Pipeline (Halo-Free Tactile Clarity + AoE2 Micro-Surface Synthesis):
  1. High-quality Lanczos upscale of lossless 1376x768 HD masters to 2560x1440
     (zero palette quantization, zero nearest-neighbor blocks).
  2. Apply halo-free two-scale luminance-guided Tactile Micro-Clarity (scaled for 2560x1440
     with smooth water attenuation & highlight/shadow halo guards) to restore razor-sharp
     cobble joints, stairs, bridge arches, cliffs, and basalt masonry.
  3. Synthesize physically grounded, deterministic tileable (period 256px) AoE2 micro-surface
     detail via apply_aoe2_micro_surface_detail():
       - Water exclusion mask keeps Land river/waterfall & Ocean deep trench silky (0 grain)
       - Land meadow grass: coherent directional grass-blade tufts (+ subtle olive nuance)
       - Land cobble/cliff/stone: crisp limestone sandstone & mortar grain with NW->SE bevel
       - Ocean seabed/basalt: neutral pelagic basalt grain & isometric sea-sand ripples
         (strictly neutral luminance modulation BEFORE aquatic purity clamp -> 0.0000% warm!)
  4. Lock untouched wilderness regions 1:1 between wild & paved at full 2560x1440 using a
     feathered structural change mask derived from the unsharpened Lanczos reference pair
     (reload_corr >= 0.996, shift=(0,0)).
  5. Enforce strict 100% aquatic purity (0.0000% warm/grass/red-bias) on both Ocean maps
     and verify exact 2560x1440 size, alignment, color richness, and aquatic purity on reload.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

REPO_ROOT = Path(__file__).resolve().parent.parent
HD_MASTERS_DIR = REPO_ROOT / "assets" / "hd_masters"
MAPS_DIR = REPO_ROOT / "assets" / "maps"
ANCHORS_PATH = MAPS_DIR / "capital_layout_anchors.json"

LOGICAL_W, LOGICAL_H = 1280, 720
TARGET_W, TARGET_H = 2560, 1440
WEBP_QUALITY = 90
WEBP_FALLBACK_QUALITY = 93
WEBP_METHOD = 6
MIN_HD_UNIQUE_COLORS = 10000

TERRAIN_KEYS = (
    "capital_land_wild",
    "capital_land_paved",
    "capital_ocean_wild",
    "capital_ocean_paved",
)


def count_unique_colors(rgb: np.ndarray) -> int:
    """Count exact unique 24-bit RGB colors in an HxWx3 uint8 array."""
    packed = (
        (rgb[:, :, 0].astype(np.uint32) << 16)
        | (rgb[:, :, 1].astype(np.uint32) << 8)
        | rgb[:, :, 2].astype(np.uint32)
    )
    return int(np.unique(packed).size)


def save_lossless_webp(img: Image.Image, path: Path) -> int:
    """Save RGB image as lossless exact=True WebP and verify exact round-trip."""
    rgb = img.convert("RGB")
    path.parent.mkdir(parents=True, exist_ok=True)
    rgb.save(path, "WEBP", lossless=True, exact=True, quality=100, method=WEBP_METHOD)
    reloaded = Image.open(path).convert("RGB")
    if not np.array_equal(np.asarray(rgb), np.asarray(reloaded)):
        raise AssertionError(f"Lossless exact=True WebP round-trip mismatch: {path}")
    return path.stat().st_size


def save_hd_webp(
    img: Image.Image,
    path: Path,
    quality: int = WEBP_QUALITY,
    method: int = WEBP_METHOD,
    lossless: bool = False,
) -> Tuple[int, Image.Image]:
    """Save full-color 1280x720 HD WebP and return (file_size_bytes, reloaded_rgb_image)."""
    rgb = img.convert("RGB")
    path.parent.mkdir(parents=True, exist_ok=True)
    if lossless:
        rgb.save(path, "WEBP", lossless=True, exact=True, quality=100, method=method)
    else:
        rgb.save(path, "WEBP", lossless=False, quality=quality, method=method)
    reloaded = Image.open(path).convert("RGB")
    if reloaded.size != rgb.size:
        raise AssertionError(f"Reloaded WebP size mismatch for {path}: {reloaded.size} != {rgb.size}")
    return path.stat().st_size, reloaded


def import_raw_masters(raw_map: Dict[str, Path]) -> None:
    """Copy/encode raw generated images into assets/hd_masters/*.webp (lossless)."""
    HD_MASTERS_DIR.mkdir(parents=True, exist_ok=True)
    for key, src in raw_map.items():
        if not src.exists():
            raise FileNotFoundError(f"Missing raw master for {key}: {src}")
        im = Image.open(src).convert("RGB")
        dst = HD_MASTERS_DIR / f"{key}.webp"
        sz = save_lossless_webp(im, dst)
        print(f"  [HD master] {dst.relative_to(REPO_ROOT)}  {im.size[0]}x{im.size[1]}  {sz:,} bytes")


def compute_alignment_metrics(
    wild_rgb: np.ndarray, paved_rgb: np.ndarray
) -> Tuple[float, float, Tuple[int, int, float]]:
    """Measure structural correlation & optimal pixel shift on untouched cliff/waterfall/river zones."""
    a = wild_rgb.astype(np.float32)
    b = paved_rgb.astype(np.float32)
    h, w, _ = a.shape

    # Unchanged reference landmarks: upper river + NE cliffs/trees + far NW hill + SE cliff wall
    mask = np.zeros((h, w), dtype=bool)
    mask[0 : int(h * 0.28), int(w * 0.68) : w] = True
    mask[int(h * 0.62) : h, int(w * 0.87) : w] = True
    mask[0 : int(h * 0.18), 0 : int(w * 0.30)] = True

    va = a[mask].ravel()
    vb = b[mask].ravel()
    corr = float(np.corrcoef(va, vb)[0, 1])
    mae = float(np.mean(np.abs(va - vb)))

    # Search small integer shifts [-2..+2] on upper-right cliff/river box
    y0, y1 = int(h * 0.04), int(h * 0.30)
    x0, x1 = int(w * 0.68), int(w * 0.96)
    best_corr, best_dx, best_dy = -1.0, 0, 0
    for dy in range(-2, 3):
        for dx in range(-2, 3):
            sa = a[y0 : y1, x0 : x1]
            sb = b[y0 + dy : y1 + dy, x0 + dx : x1 + dx]
            c = float(np.corrcoef(sa.ravel(), sb.ravel())[0, 1])
            if c > best_corr:
                best_corr, best_dx, best_dy = c, dx, dy

    return corr, mae, (best_dx, best_dy, best_corr)


def compute_aquatic_purity(rgb: np.ndarray) -> Dict[str, float]:
    """Verify strict 100% aquatic color purity on Ocean terrain maps."""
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

    # Warm red/orange/yellow/brown/tan pixels
    warm = ((hue < 70.0) | (hue > 310.0)) & (sat > 0.12) & (mx > 0.12)
    # Terrestrial warm yellow-green grass
    grass = (hue >= 70.0) & (hue < 115.0) & (sat > 0.18) & (mx > 0.12)
    # Red exceeding blue noticeably
    red_bias = (r - b) > (8.0 / 255.0)

    return {
        "warm_pct": float(warm.mean() * 100.0),
        "grass_pct": float(grass.mean() * 100.0),
        "red_bias_pct": float(red_bias.mean() * 100.0),
        "max_r_minus_b": float((r - b).max()),
    }


def is_aquatic_pure(purity: Dict[str, float]) -> bool:
    """Return True iff an Ocean map has 0.0000% warm, grass, and red-bias pixels."""
    return (
        purity["warm_pct"] == 0.0
        and purity["grass_pct"] == 0.0
        and purity["red_bias_pct"] == 0.0
    )


def enforce_aquatic_purity(
    img: Image.Image, min_b_minus_r: float = 0.0
) -> Tuple[Image.Image, int]:
    """Silky hue-preserving aquatic purity clamp for Ocean HD maps.

    - Leaves already-pure oceanic pixels completely untouched (0-pixel no-op when clean).
    - Smoothly cools any sub-0.1% warm-beige or terrestrial yellow-green pixels into cool
      oceanic turquoise / pearl-slate while preserving perceptual luminance.
    - Enforces R <= max(G, B) and R <= B - min_b_minus_r with gentle luminance redistribution.
    """
    src = np.asarray(img.convert("RGB"), dtype=np.uint8)
    arr = src.astype(np.float32) / 255.0
    r = arr[:, :, 0].copy()
    g = arr[:, :, 1].copy()
    b = arr[:, :, 2].copy()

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

    lum = 0.299 * r + 0.587 * g + 0.114 * b

    # 1. Smoothly cool any warm red/orange/yellow/beige pixels into oceanic pearl-slate
    warm_mask = ((hue < 72.0) | (hue > 308.0)) & (sat > 0.10) & (mx > 0.10)
    if np.any(warm_mask):
        w_lum = lum[warm_mask]
        cool_r = np.clip(w_lum * 0.86, 0.0, 1.0)
        cool_g = np.clip(w_lum * 0.99, 0.0, 1.0)
        cool_b = np.clip(w_lum * 1.08, 0.0, 1.0)
        blend = np.clip((sat[warm_mask] - 0.08) / 0.12, 0.5, 1.0)
        r[warm_mask] = r[warm_mask] * (1.0 - blend) + cool_r * blend
        g[warm_mask] = g[warm_mask] * (1.0 - blend) + cool_g * blend
        b[warm_mask] = b[warm_mask] * (1.0 - blend) + cool_b * blend

    # 2. Smoothly shift any warm terrestrial yellow-green into cool oceanic turquoise
    grass_mask = (hue >= 68.0) & (hue < 118.0) & (sat > 0.16) & (mx > 0.10)
    if np.any(grass_mask):
        gg = g[grass_mask]
        r[grass_mask] = np.minimum(r[grass_mask], gg * 0.72)
        b[grass_mask] = np.maximum(b[grass_mask], gg * 0.94)

    # 3. Clamp R <= max(G, B) and R <= B - min_b_minus_r while gently conserving luminance
    r_cap = np.minimum(np.maximum(g, b), np.maximum(0.0, b - min_b_minus_r))
    excess = np.maximum(0.0, r - r_cap)
    if np.any(excess > 0.0):
        r = r - excess
        b = np.clip(b + excess * 0.65, 0.0, 1.0)
        g = np.clip(g + excess * 0.35, 0.0, 1.0)
        r = np.minimum(r, np.minimum(np.maximum(g, b), np.maximum(0.0, b - min_b_minus_r)))

    out = np.stack([r, g, b], axis=2)
    out_u8 = np.clip(np.round(out * 255.0), 0, 255).astype(np.uint8)
    modified = int(np.any(out_u8 != src, axis=2).sum())
    if modified == 0:
        return img.convert("RGB"), 0
    return Image.fromarray(out_u8, mode="RGB"), modified


def save_ocean_hd_webp_verified(
    img: Image.Image, path: Path
) -> Tuple[int, Image.Image, Dict[str, float], str]:
    """Save Ocean 2x HD WebP and verify 0.0000% warm/grass/red-bias on the RELOADED WebP."""
    attempts = [
        (f"q={WEBP_QUALITY}, method={WEBP_METHOD}", img, WEBP_QUALITY, False),
        (f"q={WEBP_FALLBACK_QUALITY}, method={WEBP_METHOD}", img, WEBP_FALLBACK_QUALITY, False),
    ]
    for label, candidate, quality, lossless in attempts:
        sz, reloaded = save_hd_webp(candidate, path, quality=quality, lossless=lossless)
        pur = compute_aquatic_purity(np.asarray(reloaded))
        if is_aquatic_pure(pur):
            return sz, reloaded, pur, label

    # Subtle R <= B - 2/255 safety margin before high-quality WebP YUV encoding
    margined, _ = enforce_aquatic_purity(img, min_b_minus_r=2.0 / 255.0)
    for q_try in (WEBP_QUALITY, WEBP_FALLBACK_QUALITY):
        sz, reloaded = save_hd_webp(margined, path, quality=q_try, lossless=False)
        pur = compute_aquatic_purity(np.asarray(reloaded))
        if is_aquatic_pure(pur):
            return sz, reloaded, pur, f"q={q_try}, method={WEBP_METHOD}, R<=B-2"

    # Final safety fallback: lossless exact=True WebP
    sz, reloaded = save_hd_webp(img, path, quality=100, lossless=True)
    pur = compute_aquatic_purity(np.asarray(reloaded))
    if not is_aquatic_pure(pur):
        raise AssertionError(f"Reloaded Ocean WebP failed aquatic purity even when lossless: {path} -> {pur}")
    return sz, reloaded, pur, "lossless exact=True"


_MICRO_FIELD_CACHE: Dict[int, Dict[str, np.ndarray]] = {}


def _periodic_bandpass_field(
    period: int,
    rng: np.random.Generator,
    wl_min: float,
    wl_max: float,
    aniso_angle_deg: float = 0.0,
    aniso_stretch: float = 1.0,
    relief_mix: float = 0.38,
) -> np.ndarray:
    """Synthesize a seamless periodic 2D micro-surface height+relief field via band-limited FFT.

    Produces coherent 2.5px-14px tactile detail (zero salt-and-pepper film-grain noise,
    exact period-px tileability, and NW->SE sunlit micro-bevel matching AoE2:DE lighting).
    """
    white = rng.standard_normal((period, period)).astype(np.float64)
    spec = np.fft.rfft2(white)

    fy = np.fft.fftfreq(period)[:, None]
    fx = np.fft.rfftfreq(period)[None, :]

    rad = np.deg2rad(aniso_angle_deg)
    ca, sa = float(np.cos(rad)), float(np.sin(rad))
    u = fx * ca + fy * sa
    v = -fx * sa + fy * ca

    r_aniso = np.sqrt((u * aniso_stretch) ** 2 + (v / aniso_stretch) ** 2)
    r_iso = np.sqrt(fx * fx + fy * fy)

    f_lo = 1.0 / max(wl_max, 2.0)
    f_hi = 1.0 / max(wl_min, 1.5)

    # Smooth passband with pink-fBm falloff and clean Nyquist speckle cutoff
    hp = 1.0 - np.exp(-((r_aniso / f_lo) ** 4))
    lp = np.exp(-0.5 * (np.maximum(0.0, r_aniso - f_hi) / max(f_hi * 0.36, 1e-4)) ** 2)
    nyquist_guard = np.clip((0.43 - r_iso) / 0.09, 0.0, 1.0)
    nyquist_guard = nyquist_guard * nyquist_guard * (3.0 - 2.0 * nyquist_guard)
    safe_r = np.maximum(r_aniso, 1e-6)
    pink = np.where(r_aniso > 1e-6, (safe_r / f_lo) ** (-0.65), 0.0)
    envelope = hp * lp * nyquist_guard * pink
    envelope[0, 0] = 0.0

    field = np.fft.irfft2(spec * envelope, s=(period, period))
    field = (field - field.mean()) / max(float(field.std()), 1e-6)

    # Directional NW->SE sunlit micro-relief emboss (bright NW rim, soft SE shadow crevice)
    grad_nw = field - np.roll(np.roll(field, 1, axis=0), 1, axis=1)
    grad_nw = (grad_nw - grad_nw.mean()) / max(float(grad_nw.std()), 1e-6)

    combined = (1.0 - relief_mix) * field + relief_mix * grad_nw
    combined = (combined - combined.mean()) / max(float(combined.std()), 1e-6)
    return np.tanh(combined * 0.56).astype(np.float32)


def _get_aoe2_micro_fields(period: int = 256) -> Dict[str, np.ndarray]:
    """Build and cache deterministic tileable 256x256 AoE2 micro-surface detail tiles."""
    if period in _MICRO_FIELD_CACHE:
        return _MICRO_FIELD_CACHE[period]

    rng = np.random.default_rng(20260402)

    # Land meadow grass: fine sunlit blade tufts + soft organic meadow clumping
    grass_hi = _periodic_bandpass_field(
        period, rng, wl_min=2.8, wl_max=6.2, aniso_angle_deg=18.0, aniso_stretch=1.45, relief_mix=0.34
    )
    grass_mid = _periodic_bandpass_field(
        period, rng, wl_min=6.5, wl_max=15.0, aniso_angle_deg=-14.0, aniso_stretch=1.18, relief_mix=0.24
    )
    land_grass = np.tanh((0.62 * grass_hi + 0.38 * grass_mid) * 1.18).astype(np.float32)
    land_grass_chroma = _periodic_bandpass_field(
        period, rng, wl_min=5.5, wl_max=16.0, aniso_angle_deg=22.0, aniso_stretch=1.25, relief_mix=0.15
    )

    # Land limestone/cobble/cliff: crisp sandstone mineral pores + micro-pebble mortar bevel
    stone_hi = _periodic_bandpass_field(
        period, rng, wl_min=2.4, wl_max=5.2, aniso_angle_deg=-26.5, aniso_stretch=1.16, relief_mix=0.48
    )
    stone_mid = _periodic_bandpass_field(
        period, rng, wl_min=5.4, wl_max=12.0, aniso_angle_deg=26.5, aniso_stretch=1.24, relief_mix=0.42
    )
    land_stone = np.tanh((0.64 * stone_hi + 0.36 * stone_mid) * 1.22).astype(np.float32)

    # Ocean pelagic basalt & coral rock: crisp volcanic grain + mineral pit relief
    basalt_hi = _periodic_bandpass_field(
        period, rng, wl_min=2.5, wl_max=5.4, aniso_angle_deg=-24.0, aniso_stretch=1.16, relief_mix=0.46
    )
    basalt_mid = _periodic_bandpass_field(
        period, rng, wl_min=5.6, wl_max=12.5, aniso_angle_deg=24.0, aniso_stretch=1.22, relief_mix=0.40
    )
    ocean_basalt = np.tanh((0.64 * basalt_hi + 0.36 * basalt_mid) * 1.20).astype(np.float32)

    # Ocean carbonate sea-sand: fine sand grain + subtle isometric current ripples
    sand_hi = _periodic_bandpass_field(
        period, rng, wl_min=2.8, wl_max=5.8, aniso_angle_deg=-26.5, aniso_stretch=1.20, relief_mix=0.35
    )
    sand_ripple = _periodic_bandpass_field(
        period, rng, wl_min=6.5, wl_max=15.5, aniso_angle_deg=-26.5, aniso_stretch=1.75, relief_mix=0.48
    )
    ocean_sand = np.tanh((0.56 * sand_hi + 0.44 * sand_ripple) * 1.18).astype(np.float32)

    fields = {
        "land_grass": land_grass,
        "land_grass_chroma": land_grass_chroma,
        "land_stone": land_stone,
        "ocean_basalt": ocean_basalt,
        "ocean_sand": ocean_sand,
    }
    _MICRO_FIELD_CACHE[period] = fields
    return fields


def _tile_to_shape(tile: np.ndarray, h: int, w: int) -> np.ndarray:
    """Tile a period x period array seamlessly across (h, w) with deterministic (0,0) phase."""
    th, tw = tile.shape
    reps_y = (h + th - 1) // th
    reps_x = (w + tw - 1) // tw
    return np.tile(tile, (reps_y, reps_x))[:h, :w]


def _smooth_mask(mask: np.ndarray, radius: float = 2.5, dilate: int = 0) -> np.ndarray:
    """Smooth a [0,1] float32 mask cleanly using PIL filters."""
    im = Image.fromarray(np.clip(np.round(mask * 255.0), 0, 255).astype(np.uint8), mode="L")
    if dilate >= 3:
        im = im.filter(ImageFilter.MaxFilter(dilate))
    if radius > 0.0:
        im = im.filter(ImageFilter.GaussianBlur(radius=radius))
    return np.asarray(im, dtype=np.float32) / 255.0


def _compute_water_exclusion_mask(orig: np.ndarray, is_ocean: bool) -> Tuple[np.ndarray, np.ndarray]:
    """Compute (water_mask [0..1], local_grad) so smooth water stays silky with zero rock grain."""
    r = orig[:, :, 0]
    g = orig[:, :, 1]
    b = orig[:, :, 2]
    luma = 0.299 * r + 0.587 * g + 0.114 * b
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    sat = (mx - mn) / np.maximum(mx, 1.0)

    # Local gradient magnitude (smoothed) for distinguishing open trench water vs rocky texture
    gx = np.abs(np.diff(luma, axis=1, append=luma[:, -1:]))
    gy = np.abs(np.diff(luma, axis=0, append=luma[-1:, :]))
    grad_raw = 0.5 * (gx + gy)
    grad_im = Image.fromarray(np.clip(grad_raw * 6.0, 0, 255).astype(np.uint8), mode="L")
    local_grad = np.asarray(grad_im.filter(ImageFilter.GaussianBlur(radius=6.0)), dtype=np.float32) / 6.0

    if not is_ocean:
        # Land river & waterfall foam: B > R + 12 && B > 95 (feathered cleanly for zero shoreline seam)
        blue_dom = np.clip((b - r - 4.0) / 10.0, 0.0, 1.0)
        blue_min = np.clip((b - 86.0) / 16.0, 0.0, 1.0)
        water_raw = blue_dom * blue_min
        water_mask = _smooth_mask(water_raw, radius=3.0, dilate=3)
    else:
        # Ocean deep open trench water: dark, deeply saturated cyan-navy, low red, and silky smooth flow
        deep_dark = np.clip((108.0 - luma) / 36.0, 0.0, 1.0)
        high_sat = np.clip((sat - 0.74) / 0.12, 0.0, 1.0)
        low_red = np.clip((34.0 - r) / 14.0, 0.0, 1.0)
        smooth_flow = np.clip((6.0 - local_grad) / 3.2, 0.0, 1.0)
        trench_raw = deep_dark * high_sat * low_red * smooth_flow
        water_mask = _smooth_mask(trench_raw, radius=4.5, dilate=3)

    return water_mask, local_grad


def apply_aoe2_micro_surface_detail(
    img: Image.Image,
    is_ocean: bool = False,
    strength: float = 1.0,
    period: int = 256,
) -> Image.Image:
    """Physically grounded, halo-free AoE2 @2x high-frequency micro-surface detail synthesis.

    Synthesizes deterministic tileable (period 256px) coherent multi-octave micro-relief
    matching @2x AoE2:DE masonry & ground texel frequency without film-grain noise:
      - Water exclusion mask preserves silky smooth Land river/waterfall & Ocean deep trenches.
      - Land grass/meadow: directional sunlit grass-blade tufts (±5.5 luma + subtle olive nuance).
      - Land cobble/cliff/earth: crisp limestone sandstone & mortar grain (±6.5 luma + NW->SE bevel).
      - Ocean seabed/basalt: neutral pelagic basalt grain & fine sea-sand ripples (±5.5 / ±4.8 luma,
        strictly neutral luminance modulation so 0.0000% warm pixels is 100% preserved).
    """
    orig = np.asarray(img.convert("RGB"), dtype=np.float32)
    h, w, _ = orig.shape
    r = orig[:, :, 0]
    g = orig[:, :, 1]
    b = orig[:, :, 2]
    luma = 0.299 * r + 0.587 * g + 0.114 * b
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    sat = (mx - mn) / np.maximum(mx, 1.0)

    water_mask, local_grad = _compute_water_exclusion_mask(orig, is_ocean=is_ocean)
    solid_mask = 1.0 - water_mask

    # Self-calibrating activity guard: restrain added micro-detail on already ultra-dense areas (wheat/cliffs)
    activity_guard = np.clip(1.14 - local_grad / 32.0, 0.48, 1.0)
    hi_guard = np.clip((252.0 - luma) / 42.0, 0.22, 1.0)
    lo_guard = np.clip(luma / 26.0, 0.35, 1.0)

    fields = _get_aoe2_micro_fields(period=period)

    if not is_ocean:
        # Stone/cobble/cliff (low-to-mid sat <= 0.38) vs grass/meadow/wheat (richer sat >= 0.44)
        stone_w = _smooth_mask(np.clip((0.44 - sat) / 0.14, 0.0, 1.0), radius=2.0)
        grass_w = 1.0 - stone_w

        f_grass = _tile_to_shape(fields["land_grass"], h, w)
        f_stone = _tile_to_shape(fields["land_stone"], h, w)
        f_gchroma = _tile_to_shape(fields["land_grass_chroma"], h, w)

        luma_delta = solid_mask * activity_guard * strength * (
            grass_w * f_grass * 5.5 + stone_w * f_stone * 6.5
        )
        luma_delta = np.where(luma_delta > 0.0, luma_delta * hi_guard, luma_delta * lo_guard)

        # Subtle olive/warm sunlit blade-tip micro-variation restricted purely to grass/meadow
        chroma_g = solid_mask * grass_w * activity_guard * hi_guard * lo_guard * strength * f_gchroma
        out = orig.copy()
        out[:, :, 0] += luma_delta + chroma_g * 1.25
        out[:, :, 1] += luma_delta + chroma_g * 0.70
        out[:, :, 2] += luma_delta - chroma_g * 1.05
    else:
        # Smooth bright carbonate seabed sand vs textured pelagic basalt / pearl-mosaic stone
        sand_raw = np.clip((luma - 128.0) / 42.0, 0.0, 1.0) * np.clip((5.8 - local_grad) / 3.2, 0.0, 1.0)
        sand_w = _smooth_mask(sand_raw, radius=2.5)
        basalt_w = 1.0 - sand_w

        f_basalt = _tile_to_shape(fields["ocean_basalt"], h, w)
        f_sand = _tile_to_shape(fields["ocean_sand"], h, w)

        luma_delta = solid_mask * activity_guard * strength * (
            basalt_w * f_basalt * 5.5 + sand_w * f_sand * 4.8
        )
        # Protect bright bioluminescent waterfall mist / caustic highlights so they stay silky
        ocean_hi_guard = np.clip((242.0 - luma) / 50.0, 0.15, 1.0)
        luma_delta = np.where(luma_delta > 0.0, luma_delta * ocean_hi_guard, luma_delta * lo_guard)

        # Strictly neutral luminance-only modulation with blue-headroom cap so B-R never shrinks
        max_pos = np.maximum(0.0, 255.0 - np.maximum(g, b))
        luma_delta = np.minimum(luma_delta, max_pos)
        out = orig + luma_delta[:, :, None]

    return Image.fromarray(np.clip(np.round(out), 0, 255).astype(np.uint8), mode="RGB")


apply_aoe2_surface_detail = apply_aoe2_micro_surface_detail


def apply_tactile_micro_clarity(
    img: Image.Image,
    gain: float = 1.0,
    s_curve: float = 0.0,
    is_ocean: bool = False,
    fine_radius: float = 1.5,
    fine_percent: int = 76,
    fine_threshold: int = 2,
    fine_clamp: float = 20.0,
    local_radius: float = 3.8,
    local_percent: int = 24,
    local_threshold: int = 5,
    local_clamp: float = 12.0,
) -> Image.Image:
    """Two-scale halo-free luminance-guided Tactile Micro-Clarity scaled for 2560x1440 2x HD.

    Runs parallel fine-edge recovery (r=1.5, p=76, t=2, delta clamped [-20,+20]) and local
    relief (r=3.8, p=24, t=5, delta clamped [-12,+12]) unsharp masks on perceptual luminance,
    with highlight/shadow halo guards and smooth water attenuation so cobble joints, stairs,
    bridge arches, cliffs, and basalt masonry stay razor-crisp with zero white ringing.
    """
    orig = np.asarray(img.convert("RGB"), dtype=np.float32)
    luma = 0.299 * orig[:, :, 0] + 0.587 * orig[:, :, 1] + 0.114 * orig[:, :, 2]
    luma_im = Image.fromarray(np.clip(np.round(luma), 0, 255).astype(np.uint8), mode="L")
    l_orig = np.asarray(luma_im, dtype=np.float32)

    u1 = np.asarray(
        luma_im.filter(
            ImageFilter.UnsharpMask(radius=fine_radius, percent=fine_percent, threshold=fine_threshold)
        ),
        dtype=np.float32,
    )
    d1 = np.clip(u1 - l_orig, -fine_clamp, fine_clamp)

    u2 = np.asarray(
        luma_im.filter(
            ImageFilter.UnsharpMask(radius=local_radius, percent=local_percent, threshold=local_threshold)
        ),
        dtype=np.float32,
    )
    d2 = np.clip(u2 - l_orig, -local_clamp, local_clamp)

    # Attenuate sharpening strongly on smooth excluded water so river & deep trenches stay silky
    water_mask, _ = _compute_water_exclusion_mask(orig, is_ocean=is_ocean)
    water_att = 1.0 - water_mask * 0.85

    # Combine scales with highlight/shadow halo guard so bright cliff/water edges never ring
    delta = (d1 + d2) * gain * water_att
    hi_guard = np.clip((255.0 - luma) / 46.0, 0.25, 1.0)
    lo_guard = np.clip(luma / 28.0, 0.40, 1.0)
    delta = np.where(delta > 0.0, delta * hi_guard, delta * lo_guard)

    if is_ocean:
        max_pos = np.maximum(0.0, 255.0 - np.maximum(orig[:, :, 1], orig[:, :, 2]))
        delta = np.minimum(delta, max_pos)

    out = np.clip(orig + delta[:, :, None], 0.0, 255.0)

    # Subtle luminance-guided filmic smoothstep S-curve (s_curve=0.10 -> midpoint contrast=1.05)
    if s_curve > 0.0:
        l_now = 0.299 * out[:, :, 0] + 0.587 * out[:, :, 1] + 0.114 * out[:, :, 2]
        x = np.clip(l_now / 255.0, 0.0, 1.0)
        s = x * x * (3.0 - 2.0 * x)
        l_target = (x * (1.0 - s_curve) + s * s_curve) * 255.0
        out = np.clip(out + (l_target - l_now)[:, :, None], 0.0, 255.0)

    return Image.fromarray(np.round(out).astype(np.uint8), mode="RGB")


def lock_untouched_background(
    wild_hd: Image.Image,
    paved_hd: Image.Image,
    diff_thresh: float = 22.0,
    mask_ref_pair: Tuple[Image.Image, Image.Image] | None = None,
) -> Tuple[Image.Image, np.ndarray]:
    """Lock untouched wilderness background pixels in paved 1:1 to wild at full 2560x1440.

    Computes the morphological feature mask (MinFilter(3) -> MaxFilter(13) x2 -> GaussianBlur(7.5))
    at logical 1280x720 world scale from the unsharpened reference pair and smoothly upscales the
    feathered alpha mask to full 2560x1440 (geometrically identical to 2x radii, silky transition),
    preserving 100% of every painted civilized feature while locking untouched wilderness 1:1.
    """
    w_arr = np.asarray(wild_hd, dtype=np.float32)
    p_arr = np.asarray(paved_hd, dtype=np.float32)
    out_h, out_w = w_arr.shape[:2]

    if mask_ref_pair is not None:
        w_ref_im, p_ref_im = mask_ref_pair
    else:
        w_ref_im, p_ref_im = wild_hd, paved_hd

    # Evaluate morphological dilation at logical 1280x720 world scale for exact geometric invariance
    if w_ref_im.size != (LOGICAL_W, LOGICAL_H):
        w_ref_im = w_ref_im.resize((LOGICAL_W, LOGICAL_H), Image.Resampling.LANCZOS)
        p_ref_im = p_ref_im.resize((LOGICAL_W, LOGICAL_H), Image.Resampling.LANCZOS)

    w_ref = np.asarray(w_ref_im, dtype=np.float32)
    p_ref = np.asarray(p_ref_im, dtype=np.float32)
    diff = np.linalg.norm(p_ref - w_ref, axis=2)

    # Initial binary feature mask (paved changes)
    raw_mask = Image.fromarray((diff > diff_thresh).astype(np.uint8) * 255, mode="L")
    # Remove isolated 1-2px sensor specks without eroding thin paved stairs/trim
    opened = raw_mask.filter(ImageFilter.MinFilter(3))
    # Dilate generously so soft dirt edges, quay margins & bridge shadows stay 100% intact
    dilated = opened.filter(ImageFilter.MaxFilter(13)).filter(ImageFilter.MaxFilter(13))
    # Smooth Gaussian feather for completely invisible wild<->paved transition
    feathered = dilated.filter(ImageFilter.GaussianBlur(radius=7.5))

    if feathered.size != (out_w, out_h):
        feathered = feathered.resize((out_w, out_h), Image.Resampling.BICUBIC)

    alpha = np.asarray(feathered, dtype=np.float32) / 255.0
    # Boost core paved regions cleanly to 1.0 while keeping far background strictly 0.0
    alpha = np.clip((alpha - 0.06) / 0.62, 0.0, 1.0)
    alpha_3 = alpha[:, :, None]

    blended = np.clip(w_arr * (1.0 - alpha_3) + p_arr * alpha_3 + 0.5, 0, 255).astype(np.uint8)
    return Image.fromarray(blended, mode="RGB"), alpha


def build_hd_pair(
    wild_hd: Image.Image,
    paved_hd: Image.Image,
    out_size: Tuple[int, int] = (TARGET_W, TARGET_H),
    enforce_aquatic: bool = False,
) -> Tuple[Image.Image, Image.Image, Dict[str, float]]:
    """Build a full 24-bit true-color 2560x1440 pixel-locked (wild, paved) 2x HD pair."""
    # 1. Pure high-quality Lanczos upscale directly from 1376x768 HD master to 2560x1440
    wild_lanczos = wild_hd.convert("RGB").resize(out_size, Image.Resampling.LANCZOS)
    paved_lanczos = paved_hd.convert("RGB").resize(out_size, Image.Resampling.LANCZOS)

    # 2. Halo-free two-scale luminance clarity tuned for 2560x1440 (shared params across wild/paved)
    if enforce_aquatic:
        clarity_gain, s_curve = 1.08, 0.10
    else:
        clarity_gain, s_curve = 0.72, 0.0

    wild_clar = apply_tactile_micro_clarity(
        wild_lanczos, gain=clarity_gain, s_curve=s_curve, is_ocean=enforce_aquatic
    )
    paved_clar = apply_tactile_micro_clarity(
        paved_lanczos, gain=clarity_gain, s_curve=s_curve, is_ocean=enforce_aquatic
    )

    # 3. Physically grounded AoE2 @2x micro-surface detail synthesis (water-masked, deterministic phase)
    wild_out = apply_aoe2_micro_surface_detail(wild_clar, is_ocean=enforce_aquatic, strength=1.0)
    paved_raw = apply_aoe2_micro_surface_detail(paved_clar, is_ocean=enforce_aquatic, strength=1.0)

    # Measure raw 2x HD alignment BEFORE background locking
    raw_corr, raw_mae, raw_shift = compute_alignment_metrics(
        np.asarray(wild_out), np.asarray(paved_raw)
    )

    # 4. Full-resolution 2560x1440 soft-feathered 1:1 background lock on untouched wilderness
    #    (derive structural feature mask from pre-clarity Lanczos pair to avoid amplifying jitter)
    paved_out, change_alpha = lock_untouched_background(
        wild_out, paved_raw, mask_ref_pair=(wild_lanczos, paved_lanczos)
    )

    # 5. Optional silky aquatic purity clamp for Ocean maps (exact no-op when already pure)
    clamped_wild_px = 0
    clamped_paved_px = 0
    if enforce_aquatic:
        wild_out, clamped_wild_px = enforce_aquatic_purity(wild_out, min_b_minus_r=0.0)
        paved_out, clamped_paved_px = enforce_aquatic_purity(paved_out, min_b_minus_r=0.0)

    # Pre-save full 24-bit 2x HD metrics
    w_arr = np.asarray(wild_out)
    p_arr = np.asarray(paved_out)
    final_corr, final_mae, final_shift = compute_alignment_metrics(w_arr, p_arr)
    exact_match_pct = float(np.all(w_arr == p_arr, axis=2).mean() * 100.0)
    w_colors = count_unique_colors(w_arr)
    p_colors = count_unique_colors(p_arr)

    stats = {
        "raw_unch_corr": raw_corr,
        "raw_unch_mae": raw_mae,
        "raw_shift_dx": raw_shift[0],
        "raw_shift_dy": raw_shift[1],
        "final_unch_corr": final_corr,
        "final_unch_mae": final_mae,
        "final_shift_dx": final_shift[0],
        "final_shift_dy": final_shift[1],
        "bit_identical_pct": exact_match_pct,
        "paved_coverage_pct": float((change_alpha > 0.2).mean() * 100.0),
        "pre_save_wild_colors": w_colors,
        "pre_save_paved_colors": p_colors,
        "clamped_wild_px": clamped_wild_px,
        "clamped_paved_px": clamped_paved_px,
    }
    return wild_out, paved_out, stats


def simulate_expansion_blend(
    wild_img: Image.Image, paved_img: Image.Image, anchors: dict
) -> Image.Image:
    """Simulate Layer 2 dynamic radial wild->paved expansion (mid-game plaza + bridge + partial farm)."""
    w = np.asarray(wild_img, dtype=np.float32)
    p = np.asarray(paved_img, dtype=np.float32)
    h, width, _ = w.shape
    sx = width / float(LOGICAL_W)
    sy = h / float(LOGICAL_H)
    sr = 0.5 * (sx + sy)
    yy, xx = np.mgrid[0:h, 0:width].astype(np.float32)

    # Reveal center plaza, bridge, and upper acropolis smoothly while leaving outer SW/NW partly wild
    mask = np.zeros((h, width), dtype=np.float32)
    reveal_spots = [
        (anchors["center"][0] * sx, anchors["center"][1] * sy, 175.0 * sr),
        (anchors["bridge"][0] * sx, anchors["bridge"][1] * sy, 145.0 * sr),
        (anchors["acropolis"]["cx"] * sx, (anchors["acropolis"]["cy"] + 45) * sy, 165.0 * sr),
        (anchors["harborQuay"][0] * sx, anchors["harborQuay"][1] * sy, 110.0 * sr),
        ((anchors["farmZone"]["cx"] + 55) * sx, (anchors["farmZone"]["cy"] - 35) * sy, 150.0 * sr),
    ]
    for cx, cy, rad in reveal_spots:
        d = np.hypot(xx - cx, yy - cy)
        t = np.clip((rad - d) / (rad * 0.45), 0.0, 1.0)
        s = t * t * (3.0 - 2.0 * t)
        mask = np.maximum(mask, s)

    out = np.clip(w * (1.0 - mask[:, :, None]) + p * mask[:, :, None] + 0.5, 0, 255).astype(np.uint8)
    im = Image.fromarray(out, mode="RGB")
    draw = ImageDraw.Draw(im)
    # Draw subtle dashed reveal boundary indicators
    for cx, cy, rad in reveal_spots:
        draw.ellipse(
            [cx - rad * 0.78, cy - rad * 0.78, cx + rad * 0.78, cy + rad * 0.78],
            outline=(255, 255, 140),
            width=max(1, int(round(sr))),
        )
    return im


def render_anchor_overlay(paved_img: Image.Image, anchors: dict) -> Image.Image:
    """Draw logical 100px coordinate grid + all measured anchors onto 2x HD paved terrain for QA."""
    im = paved_img.copy().convert("RGBA")
    w, h = im.size
    sx = w / float(LOGICAL_W)
    sy = h / float(LOGICAL_H)
    sr = 0.5 * (sx + sy)
    overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)

    # 100px logical coordinate grid
    for lx in range(0, LOGICAL_W, 100):
        x = int(round(lx * sx))
        odraw.line([(x, 0), (x, h)], fill=(255, 245, 120, 90), width=max(1, int(round(sr))))
        odraw.rectangle([x + 2, 2, x + 42, 20], fill=(0, 0, 0, 170))
        odraw.text((x + 5, 4), str(lx), fill=(255, 255, 140, 255))
    for ly in range(0, LOGICAL_H, 100):
        y = int(round(ly * sy))
        odraw.line([(0, y), (w, y)], fill=(255, 245, 120, 90), width=max(1, int(round(sr))))
        odraw.rectangle([2, y + 2, 38, y + 20], fill=(0, 0, 0, 170))
        odraw.text((5, y + 4), str(ly), fill=(255, 255, 140, 255))

    # riverAvoidRects (translucent red-magenta)
    for rect in anchors["riverAvoidRects"]:
        x0, y0 = rect["x"] * sx, rect["y"] * sy
        x1, y1 = (rect["x"] + rect["w"]) * sx, (rect["y"] + rect["h"]) * sy
        odraw.rectangle([x0, y0, x1, y1], fill=(255, 60, 80, 42), outline=(255, 90, 90, 190), width=3)

    # riverSpline (bright cyan line + dots)
    spline = [(pt[0] * sx, pt[1] * sy) for pt in anchors["riverSpline"]]
    odraw.line(spline, fill=(0, 255, 255, 235), width=6)
    for x, y in spline:
        odraw.ellipse([x - 6, y - 6, x + 6, y + 6], fill=(255, 255, 255, 255), outline=(0, 120, 180, 255))

    # farmZone ellipse (warm gold)
    fz = anchors["farmZone"]
    odraw.ellipse(
        [
            (fz["cx"] - fz["rx"]) * sx,
            (fz["cy"] - fz["ry"]) * sy,
            (fz["cx"] + fz["rx"]) * sx,
            (fz["cy"] + fz["ry"]) * sy,
        ],
        outline=(255, 210, 40, 230),
        width=5,
    )

    # wallRidge polyline (white-gold defensive ridge)
    ridge = [(pt[0] * sx, pt[1] * sy) for pt in anchors["wallRidge"]]
    odraw.line(ridge, fill=(255, 165, 0, 235), width=6)
    for x, y in ridge:
        odraw.rectangle([x - 6, y - 6, x + 6, y + 6], fill=(255, 220, 100, 255), outline=(90, 40, 0, 255))

    # Districts (labeled green circles)
    for dname, d in anchors["districts"].items():
        dx, dy, drx, dry = d["x"] * sx, d["y"] * sy, d["r"] * sx, d["r"] * sy
        odraw.ellipse([dx - drx, dy - dry, dx + drx, dy + dry], outline=(110, 255, 120, 220), width=3)
        odraw.ellipse([dx - 8, dy - 8, dx + 8, dy + 8], fill=(110, 255, 120, 255), outline=(0, 60, 0, 255))
        odraw.rectangle([dx + 10, dy - 10, dx + 10 + len(dname) * 9 + 12, dy + 10], fill=(0, 0, 0, 190))
        odraw.text((dx + 16, dy - 6), dname, fill=(140, 255, 140, 255))

    # Acropolis 3 Wonders (bright gold stars/diamonds)
    for idx, (lwx, lwy) in enumerate(anchors["acropolis"]["wonders"], start=1):
        wx, wy = lwx * sx, lwy * sy
        odraw.polygon(
            [(wx, wy - 14), (wx + 13, wy), (wx, wy + 14), (wx - 13, wy)],
            fill=(255, 225, 40, 255),
            outline=(80, 40, 0, 255),
        )
        odraw.text((wx - 3, wy - 6), str(idx), fill=(20, 10, 0, 255))

    # Named point markers: center, waterfall, bridge, harborQuay
    special = [
        ("CENTER", anchors["center"], (255, 255, 255, 255)),
        ("WATERFALL", anchors["waterfall"], (100, 235, 255, 255)),
        ("BRIDGE", anchors["bridge"], (255, 180, 60, 255)),
        ("QUAY", anchors["harborQuay"], (220, 130, 255, 255)),
    ]
    for label, (lpx, lpy), col in special:
        px, py = lpx * sx, lpy * sy
        odraw.ellipse([px - 10, py - 10, px + 10, py + 10], fill=col, outline=(0, 0, 0, 255), width=3)
        odraw.rectangle([px + 14, py - 11, px + 14 + len(label) * 8 + 12, py + 11], fill=(0, 0, 0, 210))
        odraw.text((px + 20, py - 6), label, fill=col)

    return Image.alpha_composite(im, overlay).convert("RGB")


def build_qa_sheets(
    outputs: Dict[str, Image.Image],
    stats: Dict[str, dict],
    purity: Dict[str, dict],
    anchors_all: dict,
    qa_dir: Path,
) -> None:
    """Create comprehensive QA contact sheet + native 1:1 true-color 2x HD zoom verification sheet."""
    qa_dir.mkdir(parents=True, exist_ok=True)

    # --- Sheet 1: 4x2 full QA board (each tile 960x540 + 30px header) ---
    tw, th = 960, 540
    hdr = 30
    pad = 12
    cols, rows = 2, 4
    sheet_w = cols * tw + (cols + 1) * pad
    sheet_h = rows * (th + hdr) + (rows + 1) * pad
    sheet = Image.new("RGB", (sheet_w, sheet_h), (18, 22, 28))
    draw = ImageDraw.Draw(sheet)

    land_blend = simulate_expansion_blend(
        outputs["capital_land_wild"], outputs["capital_land_paved"], anchors_all["land"]
    )
    ocean_blend = simulate_expansion_blend(
        outputs["capital_ocean_wild"], outputs["capital_ocean_paved"], anchors_all["ocean"]
    )
    land_ov = render_anchor_overlay(outputs["capital_land_paved"], anchors_all["land"])
    ocean_ov = render_anchor_overlay(outputs["capital_ocean_paved"], anchors_all["ocean"])

    ls = stats["land"]
    os_ = stats["ocean"]
    op_w = purity["capital_ocean_wild"]
    op_p = purity["capital_ocean_paved"]

    panels = [
        (
            f"1. LAND WILD (2x HD {TARGET_W}x{TARGET_H}, {ls['wild_unique_colors']:,} colors, WebP {ls['wild_encoding']}, {ls['wild_bytes']/1024:.0f}KB)",
            outputs["capital_land_wild"],
        ),
        (
            f"2. LAND PAVED (corr raw={ls['raw_unch_corr']:.4f} reload={ls['reloaded_unch_corr']:.4f}, shift=({ls['raw_shift_dx']},{ls['raw_shift_dy']}), {ls['bit_identical_pct']:.1f}% locked)",
            outputs["capital_land_paved"],
        ),
        (
            f"3. OCEAN WILD (2x HD {TARGET_W}x{TARGET_H}, {os_['wild_unique_colors']:,} colors, warm={op_w['warm_pct']:.2f}%, grass={op_w['grass_pct']:.2f}%, max(R-B)={op_w['max_r_minus_b']:.3f})",
            outputs["capital_ocean_wild"],
        ),
        (
            f"4. OCEAN PAVED (corr raw={os_['raw_unch_corr']:.4f} reload={os_['reloaded_unch_corr']:.4f}, warm={op_p['warm_pct']:.2f}%, {os_['bit_identical_pct']:.1f}% locked)",
            outputs["capital_ocean_paved"],
        ),
        (
            "5. LAND WILD<->PAVED DYNAMIC BLEND CHECK (reloaded 2x HD WebPs, simulated radial reveal — zero seam!)",
            land_blend,
        ),
        (
            "6. LAND ANCHORS + 100px LOGICAL GRID OVERLAY (districts, spline, avoidRects, farmZone, acropolis 1-3, wallRidge)",
            land_ov,
        ),
        (
            "7. OCEAN WILD<->PAVED DYNAMIC BLEND CHECK (reloaded 2x HD WebPs, simulated radial reveal — zero seam!)",
            ocean_blend,
        ),
        (
            "8. OCEAN ANCHORS + 100px LOGICAL GRID OVERLAY (districts, spline, avoidRects, farmZone, acropolis 1-3, wallRidge)",
            ocean_ov,
        ),
    ]

    for idx, (title, img) in enumerate(panels):
        r, c = divmod(idx, cols)
        x0 = pad + c * (tw + pad)
        y0 = pad + r * (th + hdr + pad)
        draw.rectangle([x0, y0, x0 + tw, y0 + hdr], fill=(28, 34, 44))
        draw.text((x0 + 10, y0 + 8), title, fill=(242, 232, 185))
        resized = img.resize((tw, th), Image.Resampling.LANCZOS)
        sheet.paste(resized, (x0, y0 + hdr))

    qa_path = qa_dir / "capital_terrains_qa.png"
    sheet.save(qa_path)
    print(f"  [QA sheet] {qa_path}  ({sheet.size[0]}x{sheet.size[1]})")

    # --- Sheet 2: Native 1:1 720x440 crops from 2560x1440 for 2x HD micro-surface inspection ---
    zw, zh = 720, 440
    zsheet = Image.new("RGB", (zw * 2 + 3 * pad, zh * 2 + 2 * hdr + 3 * pad), (18, 22, 28))
    zdraw = ImageDraw.Draw(zsheet)
    crops = [
        (
            "LAND PAVED 1:1 NATIVE 2560x1440 CROP (Plaza Cobbles + Meadow Grass + Wheat Furrows)",
            outputs["capital_land_paved"].crop((760, 680, 760 + zw, 680 + zh)),
        ),
        (
            "LAND PAVED 1:1 NATIVE 2560x1440 CROP (Acropolis Cliff + Silky River + Arched Bridge)",
            outputs["capital_land_paved"].crop((1420, 360, 1420 + zw, 360 + zh)),
        ),
        (
            "OCEAN PAVED 1:1 NATIVE 2560x1440 CROP (Pearl-Basalt Mosaic Plaza + Sea-Sand + Kelp)",
            outputs["capital_ocean_paved"].crop((540, 660, 540 + zw, 660 + zh)),
        ),
        (
            "OCEAN PAVED 1:1 NATIVE 2560x1440 CROP (Hydrothermal Cascade + Basalt Bridge + Deep Trench)",
            outputs["capital_ocean_paved"].crop((1440, 460, 1440 + zw, 460 + zh)),
        ),
    ]
    for idx, (title, cimg) in enumerate(crops):
        r, c = divmod(idx, 2)
        x0 = pad + c * (zw + pad)
        y0 = pad + r * (zh + hdr + pad)
        zdraw.rectangle([x0, y0, x0 + zw, y0 + hdr], fill=(28, 34, 44))
        zdraw.text((x0 + 10, y0 + 8), title, fill=(242, 232, 185))
        zsheet.paste(cimg, (x0, y0 + hdr))

    zpath = qa_dir / "capital_terrains_zoom_qa.png"
    zsheet.save(zpath)
    print(f"  [QA zoom]  {zpath}  ({zsheet.size[0]}x{zsheet.size[1]})")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build Starfire True-Color 2x HD 2560x1440 Capital Terrain Masters."
    )
    parser.add_argument("--raw-land-wild", type=Path, help="Optional raw source to import into hd_masters")
    parser.add_argument("--raw-land-paved", type=Path, help="Optional raw source to import into hd_masters")
    parser.add_argument("--raw-ocean-wild", type=Path, help="Optional raw source to import into hd_masters")
    parser.add_argument("--raw-ocean-paved", type=Path, help="Optional raw source to import into hd_masters")
    parser.add_argument(
        "--qa-dir",
        type=Path,
        default=None,
        help="Optional directory to write QA contact sheets (capital_terrains_qa.png + zoom sheet).",
    )
    args = parser.parse_args()

    raw_inputs = {
        "capital_land_wild": args.raw_land_wild,
        "capital_land_paved": args.raw_land_paved,
        "capital_ocean_wild": args.raw_ocean_wild,
        "capital_ocean_paved": args.raw_ocean_paved,
    }
    if any(v is not None for v in raw_inputs.values()):
        print("Importing raw generated masters into assets/hd_masters/...")
        import_raw_masters({k: v for k, v in raw_inputs.items() if v is not None})

    print(
        f"Building True-Color 2x HD 24-bit capital terrains "
        f"(1376x768 HD masters -> Lanczos {TARGET_W}x{TARGET_H} + AoE2 micro-surface detail, "
        f"WebP q={WEBP_QUALITY} method={WEBP_METHOD})..."
    )

    outputs: Dict[str, Image.Image] = {}
    pair_stats: Dict[str, dict] = {}
    ocean_purity: Dict[str, dict] = {}

    for track in ("land", "ocean"):
        wk = f"capital_{track}_wild"
        pk = f"capital_{track}_paved"
        w_hd = Image.open(HD_MASTERS_DIR / f"{wk}.webp").convert("RGB")
        p_hd = Image.open(HD_MASTERS_DIR / f"{pk}.webp").convert("RGB")

        w_out, p_out, stats = build_hd_pair(
            w_hd, p_hd, out_size=(TARGET_W, TARGET_H), enforce_aquatic=(track == "ocean")
        )

        # Alignment assertions on raw 2560x1440 upscaled outputs
        if stats["raw_unch_corr"] < 0.94:
            raise AssertionError(
                f"{track} wild<->paved unchanged correlation too low: {stats['raw_unch_corr']:.4f}"
            )
        if (stats["raw_shift_dx"], stats["raw_shift_dy"]) != (0, 0):
            raise AssertionError(
                f"{track} wild<->paved pixel shift detected: {(stats['raw_shift_dx'], stats['raw_shift_dy'])}"
            )

        # Pre-save aquatic purity assertion on Ocean maps
        if track == "ocean":
            for k, im in ((wk, w_out), (pk, p_out)):
                pre_pur = compute_aquatic_purity(np.asarray(im))
                if not is_aquatic_pure(pre_pur):
                    raise AssertionError(f"Pre-save aquatic purity violation in {k}: {pre_pur}")

        # Save final 2560x1440 true-color 2x HD WebPs and verify on RELOADED disk images
        reloaded_pair: Dict[str, Image.Image] = {}
        for role, k, im in (("wild", wk, w_out), ("paved", pk, p_out)):
            assert im.size == (TARGET_W, TARGET_H), f"Unexpected size for {k}: {im.size}"
            out_path = MAPS_DIR / f"{k}.webp"
            if track == "ocean":
                sz, reloaded, pur, enc_label = save_ocean_hd_webp_verified(im, out_path)
                ocean_purity[k] = pur
                print(
                    f"  [Aquatic Purity RELOADED] {k}: warm={pur['warm_pct']:.4f}%, "
                    f"grass={pur['grass_pct']:.4f}%, red_bias={pur['red_bias_pct']:.4f}%, "
                    f"max(R-B)={pur['max_r_minus_b']:.4f}"
                )
                if not is_aquatic_pure(pur):
                    raise AssertionError(f"Reloaded aquatic purity violation in {k}: {pur}")
            else:
                enc_label = f"q={WEBP_QUALITY}, method={WEBP_METHOD}"
                sz, reloaded = save_hd_webp(
                    im, out_path, quality=WEBP_QUALITY, method=WEBP_METHOD, lossless=False
                )

            reloaded_pair[role] = reloaded
            outputs[k] = reloaded
            stats[f"{role}_bytes"] = sz
            stats[f"{role}_encoding"] = enc_label
            print(
                f"  [Map] {out_path.relative_to(REPO_ROOT)}  {reloaded.size[0]}x{reloaded.size[1]}  "
                f"{sz:,} bytes ({sz / 1024:.1f} KB, {enc_label})"
            )

        # Compute alignment & true-color unique counts on the RELOADED WebP files
        rw_arr = np.asarray(reloaded_pair["wild"])
        rp_arr = np.asarray(reloaded_pair["paved"])
        rel_corr, rel_mae, rel_shift = compute_alignment_metrics(rw_arr, rp_arr)
        w_colors = count_unique_colors(rw_arr)
        p_colors = count_unique_colors(rp_arr)

        stats["reloaded_unch_corr"] = rel_corr
        stats["reloaded_unch_mae"] = rel_mae
        stats["reloaded_shift_dx"] = rel_shift[0]
        stats["reloaded_shift_dy"] = rel_shift[1]
        stats["wild_unique_colors"] = w_colors
        stats["paved_unique_colors"] = p_colors
        pair_stats[track] = stats

        if rel_corr < 0.996:
            raise AssertionError(f"{track} reloaded wild<->paved correlation too low: {rel_corr:.5f} (< 0.996)")
        if (rel_shift[0], rel_shift[1]) != (0, 0):
            raise AssertionError(f"{track} reloaded pixel shift detected: {(rel_shift[0], rel_shift[1])}")
        if w_colors < MIN_HD_UNIQUE_COLORS or p_colors < MIN_HD_UNIQUE_COLORS:
            raise AssertionError(
                f"{track} unique color count too low for true-color 2x HD: wild={w_colors}, paved={p_colors}"
            )

        print(
            f"  [Alignment] {track}: raw_corr={stats['raw_unch_corr']:.5f}, "
            f"locked_corr={stats['final_unch_corr']:.5f}, reload_corr={rel_corr:.5f}, "
            f"shift=({stats['raw_shift_dx']},{stats['raw_shift_dy']})/reload=({rel_shift[0]},{rel_shift[1]}), "
            f"pre_save_bit_identical={stats['bit_identical_pct']:.1f}%, "
            f"reloaded_colors=(wild:{w_colors:,}, paved:{p_colors:,})"
        )

    if args.qa_dir is not None:
        with open(ANCHORS_PATH, "r", encoding="utf-8") as f:
            anchors_all = json.load(f)
        build_qa_sheets(outputs, pair_stats, ocean_purity, anchors_all, args.qa_dir)

    print(f"ALL 4 True-Color 2x HD {TARGET_W}x{TARGET_H} capital terrain masters built & verified successfully!")


if __name__ == "__main__":
    main()
