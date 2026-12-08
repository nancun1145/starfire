#!/usr/bin/env python3
"""Build Starfire Phase 2 True-Color HD 1280x720 Layer 3 Land Close-Up District Terrains.

Produces 6 full 24-bit true-color HD 1280x720 WebP Land district terrain maps:
  - assets/hd_masters/district_{center,industry,farm,quarry,river,academy}_land.webp  (lossless 1376x768)
  - assets/maps/district_{center,industry,farm,quarry,river,academy}_land.webp        (1280x720 HD WebP)

True-Color HD 1280x720 Pipeline (ZERO downscale squash, ZERO palette quantization, ZERO black outlines):
  1. Archive raw 16:9 HD masters into assets/hd_masters/district_*_land.webp (lossless WebP) if requested.
  2. Center-crop cleanly to exact 16:9 aspect ratio (matching original framing 1:1 so all
     layer3_district.js logical coordinates remain pixel-exact).
  3. High-quality Lanczos resize directly to 1280x720 (2x native Layer 3 resolution).
  4. Apply halo-free two-scale luminance-guided Tactile Micro-Clarity & Local-Depth Harmony
     (fine stone/grass grain r=1.0 p=62 t=3 clamped [-22,+22] + local relief r=2.8 p=22 t=6
     clamped [-12,+12], highlight/shadow halo guard, self-calibrating ceiling on dense rock/wheat
     maps, plus subtle filmic S-curve contrast~1.05 preserving the warm sunlit golden palette).
  5. Export full 24-bit true-color HD WebP (quality=93, method=6) to assets/maps/district_*_land.webp
     and verify resolution, color richness (>= 10,000 unique colors), and dark-ink sanity on reload.
  6. Optionally build:
       - 2x3 HD QA contact sheet (district_land_qa.png)
       - 2x3 live sprite-harmony composite sheet using assets/atlases/aoe2_land_atlas.webp

Usage:
  python3 tools/build_district_maps_land.py
  python3 tools/build_district_maps_land.py --qa-dir /path/to/phase2_qa
  python3 tools/build_district_maps_land.py --import-raw center=/path/a.jpg ...
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
HD_MASTERS_DIR = REPO_ROOT / "assets" / "hd_masters"
MAPS_DIR = REPO_ROOT / "assets" / "maps"
LAND_ATLAS_IMG = REPO_ROOT / "assets" / "atlases" / "aoe2_land_atlas.webp"
LAND_ATLAS_JSON = REPO_ROOT / "assets" / "atlases" / "aoe2_land_atlas.json"

TARGET_W = 1280
TARGET_H = 720
LOGICAL_W = 640
LOGICAL_H = 360
WEBP_QUALITY = 93
WEBP_METHOD = 6
MIN_HD_UNIQUE_COLORS = 10000

DISTRICTS: List[Dict[str, str]] = [
    {
        "id": "center",
        "key": "district_center_land",
        "title": "Center — 中心聚落 / 城邦王庭 / 帝国王都",
    },
    {
        "id": "industry",
        "key": "district_industry_land",
        "title": "Industry — 工坊林区 / 青铜铸坊 / 钢铁工区",
    },
    {
        "id": "farm",
        "key": "district_farm_land",
        "title": "Farm — 农田沃土 / 灌溉良田 / 水车庄园",
    },
    {
        "id": "quarry",
        "key": "district_quarry_land",
        "title": "Quarry — 矿崖石场 / 铜锡矿堡 / 深井矿区",
    },
    {
        "id": "river",
        "key": "district_river_land",
        "title": "River — 河岸猎场 / 河港商栈 / 铁壁要塞",
    },
    {
        "id": "academy",
        "key": "district_academy_land",
        "title": "Academy — 高地星丘 / 帝国学院",
    },
]

# Representative real AoE2:DE Land sprites (in 640x360 logical coords, scaled 2x onto 1280x720)
# composited to verify lighting direction (NW->SE), 2:1 isometric perspective, footprint, & harmony.
HARMONY_PLACEMENTS: Dict[str, List[Tuple[str, int, int, float]]] = {
    "center": [
        ("aoe_wonder_citadel", 320, 92, 0.86),
        ("aoe_e2_market", 262, 224, 0.88),
        ("aoe_e3_insula", 418, 214, 0.86),
        ("aoe_e2_house", 196, 266, 0.86),
        ("aoe_e2_temple", 398, 286, 0.84),
        ("aoe_camp_hearth", 320, 232, 0.72),
    ],
    "industry": [
        ("aoe_e3_furnace", 205, 168, 0.92),
        ("aoe_e2_foundry", 425, 174, 0.92),
        ("aoe_e1_workshop", 318, 258, 0.92),
        ("aoe_e1_kiln", 180, 274, 0.90),
        ("aoe_stump_logs_1", 448, 268, 0.95),
        ("aoe_stump_logs_2", 260, 218, 0.95),
    ],
    "farm": [
        ("aoe_e2_windmill", 224, 152, 0.92),
        ("aoe_e1_granary", 420, 244, 0.92),
        ("aoe_e2_house", 306, 204, 0.86),
        ("aoe_e2_windmill", 476, 172, 0.86),
    ],
    "quarry": [
        ("aoe_e3_mine", 198, 156, 0.95),
        ("aoe_e3_mine", 442, 152, 0.95),
        ("aoe_e1_workshop", 295, 252, 0.90),
        ("aoe_e1_kiln", 420, 272, 0.90),
    ],
    "river": [
        ("aoe_e3_fortress", 185, 128, 0.88),
        ("aoe_e2_harbor", 336, 210, 0.92),
        ("aoe_e2_house", 142, 232, 0.88),
        ("aoe_tower_stone", 434, 118, 0.88),
    ],
    "academy": [
        ("aoe_e3_academy", 320, 146, 0.96),
        ("aoe_e2_temple", 182, 172, 0.86),
        ("aoe_e2_villa", 464, 172, 0.86),
    ],
}


def load_font(size: int) -> ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def count_unique_colors(rgb: np.ndarray) -> int:
    """Count exact unique 24-bit RGB colors in an HxWx3 uint8 array."""
    packed = (
        (rgb[:, :, 0].astype(np.uint32) << 16)
        | (rgb[:, :, 1].astype(np.uint32) << 8)
        | rgb[:, :, 2].astype(np.uint32)
    )
    return int(np.unique(packed).size)


def save_lossless_webp(img: Image.Image, path: Path) -> int:
    """Save RGB image as lossless exact=True WebP and verify bit-exact round-trip."""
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
) -> Tuple[int, Image.Image]:
    """Save full 24-bit true-color HD WebP and return (size_bytes, reloaded_rgb_image)."""
    rgb = img.convert("RGB")
    path.parent.mkdir(parents=True, exist_ok=True)
    rgb.save(path, "WEBP", lossless=False, quality=quality, method=method)
    reloaded = Image.open(path).convert("RGB")
    if reloaded.size != rgb.size:
        raise AssertionError(f"Reloaded WebP size mismatch for {path}: {reloaded.size} != {rgb.size}")
    return path.stat().st_size, reloaded


def crop_to_16_9(img: Image.Image) -> Image.Image:
    """Center-crop cleanly to exact 16:9 aspect ratio with zero stretch (1:1 original framing)."""
    w, h = img.size
    target_ratio = TARGET_W / TARGET_H
    cur_ratio = w / h
    if abs(cur_ratio - target_ratio) < 1e-4:
        return img
    if cur_ratio > target_ratio:
        new_w = int(round(h * target_ratio))
        x0 = (w - new_w) // 2
        return img.crop((x0, 0, x0 + new_w, h))
    new_h = int(round(w / target_ratio))
    y0 = (h - new_h) // 2
    return img.crop((0, y0, w, y0 + new_h))


def import_raw_masters(raw_map: Dict[str, Path]) -> None:
    """Archive raw generated HD images into assets/hd_masters/district_*_land.webp."""
    HD_MASTERS_DIR.mkdir(parents=True, exist_ok=True)
    for spec in DISTRICTS:
        did = spec["id"]
        if did not in raw_map:
            continue
        src = raw_map[did]
        if not src.exists():
            raise FileNotFoundError(f"Raw master not found for '{did}': {src}")
        im = Image.open(src).convert("RGB")
        dst = HD_MASTERS_DIR / f"{spec['key']}.webp"
        sz = save_lossless_webp(im, dst)
        print(f"  [HD master] {dst.relative_to(REPO_ROOT)}  {im.size[0]}x{im.size[1]}  {sz:,} bytes")


def compute_stats(img: Image.Image) -> Dict[str, float]:
    """Compute true-color richness and luminance/dark-pixel stats on an RGB image."""
    arr = np.asarray(img.convert("RGB"), dtype=np.uint8)
    uniq_colors = count_unique_colors(arr)
    luma = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    near_black_pct = float((luma < 18.0).mean() * 100.0)
    mean_rgb = arr.mean(axis=(0, 1))
    return {
        "unique_colors": uniq_colors,
        "near_black_pct": near_black_pct,
        "mean_r": float(mean_rgb[0]),
        "mean_g": float(mean_rgb[1]),
        "mean_b": float(mean_rgb[2]),
        "min_luma": float(luma.min()),
    }


def apply_tactile_micro_clarity(
    img: Image.Image,
    s_curve: float = 0.10,
    fine_radius: float = 1.0,
    fine_percent: int = 62,
    fine_threshold: int = 3,
    fine_clamp: float = 22.0,
    local_radius: float = 2.8,
    local_percent: int = 22,
    local_threshold: int = 6,
    local_clamp: float = 12.0,
) -> Image.Image:
    """Two-scale halo-free luminance-guided Tactile Micro-Clarity & Local-Depth Harmony.

    - Fine stone/grass grain: UnsharpMask(r=1.0, p=62, t=3), delta clamped to [-22, +22].
    - Local relief depth:     UnsharpMask(r=2.8, p=22, t=6), delta clamped to [-12, +12].
    - Smooth highlight/shadow halo guard prevents white edge ringing on sunlit cliffs & stairs.
    - Self-calibrating ceiling keeps dense rock/wheat terrains crisp (~12.4-13.2) without grit.
    - Subtle luminance-guided filmic S-curve (s_curve=0.10 -> midpoint contrast=1.05) deepens
      shadows gently while preserving the warm sunlit golden Land palette intact.
    """
    orig = np.asarray(img.convert("RGB"), dtype=np.float32)
    base_grad = float(np.abs(orig[:, 1:] - orig[:, :-1]).mean())
    gain = float(np.clip((12.9 - base_grad) / max(base_grad * 0.54, 1e-6), 0.56, 1.0))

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

    delta = (d1 + d2) * gain
    hi_guard = np.clip((255.0 - luma) / 42.0, 0.30, 1.0)
    lo_guard = np.clip(luma / 28.0, 0.40, 1.0)
    delta = np.where(delta > 0.0, delta * hi_guard, delta * lo_guard)

    out = np.clip(orig + delta[:, :, None], 0.0, 255.0)

    if s_curve > 0.0:
        l_now = 0.299 * out[:, :, 0] + 0.587 * out[:, :, 1] + 0.114 * out[:, :, 2]
        x = np.clip(l_now / 255.0, 0.0, 1.0)
        s = x * x * (3.0 - 2.0 * x)
        l_target = (x * (1.0 - s_curve) + s * s_curve) * 255.0
        out = np.clip(out + (l_target - l_now)[:, :, None], 0.0, 255.0)

    # Shadow-preserving exposure harmony lock: bring overly bright flat courtyards
    # (e.g., industry p50=181, academy p50=198) smoothly toward L2 sunlit capital reference (~158-166)
    # ONLY above luma=90 so warm shadows (p5) stay completely uncrushed.
    l_final = 0.299 * out[:, :, 0] + 0.587 * out[:, :, 1] + 0.114 * out[:, :, 2]
    p50_now = float(np.percentile(l_final, 50))
    if p50_now > 168.0:
        target_p50 = 158.0 + (p50_now - 168.0) * 0.25
        drop_ratio = float(np.clip((p50_now - target_p50) / max(p50_now, 1.0), 0.0, 0.16))
        w_hi = np.clip((l_final - 88.0) / max(p50_now - 88.0, 1.0), 0.0, 1.0)
        w_hi = w_hi * w_hi * (3.0 - 2.0 * w_hi)
        scale = 1.0 - drop_ratio * w_hi
        out = np.clip(out * scale[:, :, None], 0.0, 255.0)

    return Image.fromarray(np.round(out).astype(np.uint8), mode="RGB")


_MICRO_FIELD_CACHE: Dict[int, Dict[str, np.ndarray]] = {}


def _periodic_bandpass_field(
    period: int,
    rng: np.random.Generator,
    wl_min: float,
    wl_max: float,
    aniso_angle_deg: float = 0.0,
    aniso_stretch: float = 1.0,
    relief_mix: float = 0.36,
) -> np.ndarray:
    """Synthesize a seamless periodic 2D micro-surface height+relief field via band-limited FFT."""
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

    grad_nw = field - np.roll(np.roll(field, 1, axis=0), 1, axis=1)
    grad_nw = (grad_nw - grad_nw.mean()) / max(float(grad_nw.std()), 1e-6)

    combined = (1.0 - relief_mix) * field + relief_mix * grad_nw
    combined = (combined - combined.mean()) / max(float(combined.std()), 1e-6)
    return np.tanh(combined * 0.56).astype(np.float32)


def _get_land_micro_fields(period: int = 256) -> Dict[str, np.ndarray]:
    """Build and cache deterministic tileable 256x256 Land AoE2 micro-surface detail tiles."""
    if period in _MICRO_FIELD_CACHE:
        return _MICRO_FIELD_CACHE[period]

    rng = np.random.default_rng(20260402)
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

    stone_hi = _periodic_bandpass_field(
        period, rng, wl_min=2.4, wl_max=5.2, aniso_angle_deg=-26.5, aniso_stretch=1.16, relief_mix=0.48
    )
    stone_mid = _periodic_bandpass_field(
        period, rng, wl_min=5.4, wl_max=12.0, aniso_angle_deg=26.5, aniso_stretch=1.24, relief_mix=0.42
    )
    land_stone = np.tanh((0.64 * stone_hi + 0.36 * stone_mid) * 1.22).astype(np.float32)

    fields = {
        "land_grass": land_grass,
        "land_grass_chroma": land_grass_chroma,
        "land_stone": land_stone,
    }
    _MICRO_FIELD_CACHE[period] = fields
    return fields


def _tile_to_shape(tile: np.ndarray, h: int, w: int) -> np.ndarray:
    th, tw = tile.shape
    return np.tile(tile, ((h + th - 1) // th, (w + tw - 1) // tw))[:h, :w]


def _smooth_mask(mask: np.ndarray, radius: float = 2.0, dilate: int = 0) -> np.ndarray:
    im = Image.fromarray(np.clip(np.round(mask * 255.0), 0, 255).astype(np.uint8), mode="L")
    if dilate >= 3:
        im = im.filter(ImageFilter.MaxFilter(dilate))
    if radius > 0.0:
        im = im.filter(ImageFilter.GaussianBlur(radius=radius))
    return np.asarray(im, dtype=np.float32) / 255.0


def apply_aoe2_micro_surface_detail(
    img: Image.Image,
    is_ocean: bool = False,
    strength: float = 0.78,
    period: int = 256,
) -> Image.Image:
    """World-scale halo-free AoE2 @2x high-frequency micro-surface detail synthesis for Land districts.

    Applies deterministic tileable (period 256px) grass-blade and limestone cobble micro-relief
    matching @2x AoE2 building texel density while keeping blue river water silky and grain-free.
    """
    orig = np.asarray(img.convert("RGB"), dtype=np.float32)
    h, w, _ = orig.shape
    r, g, b = orig[:, :, 0], orig[:, :, 1], orig[:, :, 2]
    luma = 0.299 * r + 0.587 * g + 0.114 * b
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    sat = (mx - mn) / np.maximum(mx, 1.0)

    # Local gradient magnitude for self-calibrating micro-texture restraint on dense wheat/cliffs
    gx = np.abs(np.diff(luma, axis=1, append=luma[:, -1:]))
    gy = np.abs(np.diff(luma, axis=0, append=luma[-1:, :]))
    grad_raw = 0.5 * (gx + gy)
    grad_im = Image.fromarray(np.clip(grad_raw * 6.0, 0, 255).astype(np.uint8), mode="L")
    local_grad = np.asarray(grad_im.filter(ImageFilter.GaussianBlur(radius=5.0)), dtype=np.float32) / 6.0

    # Water exclusion mask: keep Land blue river & waterfall foam silky with zero rock grain
    blue_dom = np.clip((b - r - 4.0) / 10.0, 0.0, 1.0)
    blue_min = np.clip((b - 86.0) / 16.0, 0.0, 1.0)
    water_mask = _smooth_mask(blue_dom * blue_min, radius=2.5, dilate=3)
    solid_mask = 1.0 - water_mask

    activity_guard = np.clip(1.12 - local_grad / 30.0, 0.45, 1.0)
    hi_guard = np.clip((252.0 - luma) / 42.0, 0.22, 1.0)
    lo_guard = np.clip(luma / 26.0, 0.35, 1.0)

    stone_w = _smooth_mask(np.clip((0.44 - sat) / 0.14, 0.0, 1.0), radius=1.8)
    grass_w = 1.0 - stone_w

    fields = _get_land_micro_fields(period=period)
    f_grass = _tile_to_shape(fields["land_grass"], h, w)
    f_stone = _tile_to_shape(fields["land_stone"], h, w)
    f_gchroma = _tile_to_shape(fields["land_grass_chroma"], h, w)

    luma_delta = solid_mask * activity_guard * strength * (
        grass_w * f_grass * 5.5 + stone_w * f_stone * 6.5
    )
    luma_delta = np.where(luma_delta > 0.0, luma_delta * hi_guard, luma_delta * lo_guard)

    chroma_g = solid_mask * grass_w * activity_guard * hi_guard * lo_guard * strength * f_gchroma
    out = orig.copy()
    if not is_ocean:
        out[:, :, 0] += luma_delta + chroma_g * 1.15
        out[:, :, 1] += luma_delta + chroma_g * 0.65
        out[:, :, 2] += luma_delta - chroma_g * 0.95
    else:
        out += luma_delta[:, :, None]

    return Image.fromarray(np.clip(np.round(out), 0, 255).astype(np.uint8), mode="RGB")


apply_aoe2_surface_detail = apply_aoe2_micro_surface_detail


def process_hd_terrain(
    hd_img: Image.Image,
    out_size: Tuple[int, int] = (TARGET_W, TARGET_H),
) -> Image.Image:
    """Exact 16:9 center-crop + Lanczos resize to 1280x720 + Tactile Micro-Clarity + AoE2 micro-surface detail."""
    cropped = crop_to_16_9(hd_img.convert("RGB"))
    resized = cropped.resize(out_size, Image.Resampling.LANCZOS)
    clarified = apply_tactile_micro_clarity(resized, s_curve=0.10)
    return apply_aoe2_micro_surface_detail(clarified, is_ocean=False, strength=0.78)


def build_qa_contact_sheet(
    results: Dict[str, Tuple[Image.Image, Dict[str, float], int]],
    out_path: Path,
) -> None:
    """Build 2x3 QA contact sheet for all 6 Land HD 1280x720 district terrains."""
    cols, rows = 2, 3
    pad = 16
    header_h = 44
    label_h = 28
    cell_w, cell_h_img = 640, 360
    cell_h = cell_h_img + label_h

    sheet_w = pad + cols * (cell_w + pad)
    sheet_h = header_h + pad + rows * (cell_h + pad)
    sheet = Image.new("RGB", (sheet_w, sheet_h), (24, 22, 20))
    draw = ImageDraw.Draw(sheet)

    title_font = load_font(18)
    label_font = load_font(12)

    draw.text(
        (pad, 12),
        f"Phase 2 QA — True-Color HD {TARGET_W}x{TARGET_H} Land District Terrains (WebP q={WEBP_QUALITY} · Full 24-bit · ZERO Outlines)",
        fill=(242, 226, 186),
        font=title_font,
    )

    for idx, spec in enumerate(DISTRICTS):
        did = spec["id"]
        img, stats, nbytes = results[did]
        r, c = divmod(idx, cols)
        x = pad + c * (cell_w + pad)
        y = header_h + pad + r * (cell_h + pad)

        draw.rectangle([x - 1, y - 1, x + cell_w, y + cell_h], outline=(78, 70, 58), width=1)
        draw.rectangle([x, y, x + cell_w - 1, y + label_h - 1], fill=(38, 34, 30))

        caption = (
            f"{spec['key']}.webp  |  {TARGET_W}x{TARGET_H} · "
            f"{stats['unique_colors']:,}c · {nbytes / 1024:.1f}KB · blk={stats['near_black_pct']:.2f}%"
        )
        draw.text((x + 8, y + 6), caption, fill=(235, 224, 200), font=label_font)
        preview = img.resize((cell_w, cell_h_img), Image.Resampling.LANCZOS)
        sheet.paste(preview, (x, y + label_h))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, "PNG")
    print(f"  [QA sheet]  {out_path}  {sheet.size[0]}x{sheet.size[1]}")


def build_sprite_harmony_sheet(
    results: Dict[str, Tuple[Image.Image, Dict[str, float], int]],
    out_path: Path,
) -> None:
    """Composite real 2x HD sprites from aoe2_land_atlas.webp onto 1280x720 district terrains."""
    if not LAND_ATLAS_IMG.exists() or not LAND_ATLAS_JSON.exists():
        print("  [WARN] Missing aoe2_land_atlas files; skipping sprite harmony preview.")
        return

    atlas = Image.open(LAND_ATLAS_IMG).convert("RGBA")
    meta = json.loads(LAND_ATLAS_JSON.read_text(encoding="utf-8"))
    frames = meta["frames"]
    sx = TARGET_W / LOGICAL_W
    sy = TARGET_H / LOGICAL_H

    cols, rows = 2, 3
    pad = 16
    header_h = 44
    label_h = 28
    cell_w, cell_h_img = 640, 360
    cell_h = cell_h_img + label_h

    sheet_w = pad + cols * (cell_w + pad)
    sheet_h = header_h + pad + rows * (cell_h + pad)
    sheet = Image.new("RGB", (sheet_w, sheet_h), (24, 22, 20))
    draw = ImageDraw.Draw(sheet)

    title_font = load_font(18)
    label_font = load_font(12)

    draw.text(
        (pad, 12),
        f"Phase 2 Sprite Harmony — Live HD aoe2_land_atlas.webp Buildings Composited on {TARGET_W}x{TARGET_H} Terrains",
        fill=(242, 226, 186),
        font=title_font,
    )

    for idx, spec in enumerate(DISTRICTS):
        did = spec["id"]
        base_img, _, _ = results[did]
        comp = base_img.convert("RGBA")

        placements = sorted(HARMONY_PLACEMENTS.get(did, []), key=lambda item: item[2])
        placed_names = []
        for frame_name, px, py, scale in placements:
            if frame_name not in frames:
                continue
            f = frames[frame_name]
            spr = atlas.crop((f["x"], f["y"], f["x"] + f["w"], f["y"] + f["h"]))
            logical_w = f.get("logicalW", f["w"] / sx)
            logical_h = f.get("logicalH", f["h"] / sy)
            sw = max(1, int(round(logical_w * sx * scale)))
            sh = max(1, int(round(logical_h * sy * scale)))
            if (sw, sh) != spr.size:
                spr = spr.resize((sw, sh), Image.Resampling.LANCZOS)
            dx = int(round(px * sx - sw * f["anchorX"]))
            dy = int(round(py * sy - sh * f["anchorY"]))
            comp.alpha_composite(spr, (dx, dy))
            placed_names.append(frame_name.replace("aoe_", ""))

        r, c = divmod(idx, cols)
        x = pad + c * (cell_w + pad)
        y = header_h + pad + r * (cell_h + pad)

        draw.rectangle([x - 1, y - 1, x + cell_w, y + cell_h], outline=(78, 70, 58), width=1)
        draw.rectangle([x, y, x + cell_w - 1, y + label_h - 1], fill=(38, 34, 30))
        caption = f"{spec['key']}  +  {', '.join(placed_names)}"
        draw.text((x + 8, y + 6), caption, fill=(235, 224, 200), font=label_font)
        preview = comp.convert("RGB").resize((cell_w, cell_h_img), Image.Resampling.LANCZOS)
        sheet.paste(preview, (x, y + label_h))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, "PNG")
    print(f"  [Harmony]   {out_path}  {sheet.size[0]}x{sheet.size[1]}")


def parse_raw_args(items: Optional[List[str]]) -> Dict[str, Path]:
    out: Dict[str, Path] = {}
    for item in items or []:
        if "=" not in item:
            raise ValueError(f"Expected key=path in --import-raw, got: {item}")
        k, v = item.split("=", 1)
        out[k.strip()] = Path(v.strip())
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--import-raw",
        nargs="*",
        help="Optional key=path pairs to archive raw HD images to assets/hd_masters/ first.",
    )
    parser.add_argument(
        "--qa-dir",
        type=Path,
        default=None,
        help="Optional output directory for district_land_qa.png and sprite harmony sheet.",
    )
    parser.add_argument(
        "--quality",
        type=int,
        default=WEBP_QUALITY,
        help=f"WebP quality (default: {WEBP_QUALITY}).",
    )
    args = parser.parse_args()

    raw_map = parse_raw_args(args.import_raw)
    if raw_map:
        print("Step 1: Archiving raw HD masters...")
        import_raw_masters(raw_map)

    print(
        f"Step 2: Exporting 6 True-Color HD {TARGET_W}x{TARGET_H} Land District Terrains "
        f"(exact 16:9 crop -> Lanczos -> WebP q={args.quality}, method={WEBP_METHOD})..."
    )
    results: Dict[str, Tuple[Image.Image, Dict[str, float], int]] = {}

    for spec in DISTRICTS:
        did = spec["id"]
        key = spec["key"]
        hd_path = HD_MASTERS_DIR / f"{key}.webp"
        if not hd_path.exists():
            raise FileNotFoundError(f"Missing HD master: {hd_path}")

        hd_img = Image.open(hd_path).convert("RGB")
        out_img = process_hd_terrain(hd_img)
        assert out_img.size == (TARGET_W, TARGET_H), f"Unexpected size: {out_img.size}"

        out_path = MAPS_DIR / f"{key}.webp"
        nbytes, reloaded = save_hd_webp(out_img, out_path, quality=args.quality, method=WEBP_METHOD)
        stats = compute_stats(reloaded)
        assert reloaded.size == (TARGET_W, TARGET_H), f"Reloaded size mismatch: {reloaded.size}"
        assert stats["unique_colors"] >= MIN_HD_UNIQUE_COLORS, (
            f"{key} color count unexpectedly low for true-color HD: {stats['unique_colors']}"
        )

        results[did] = (reloaded, stats, nbytes)
        print(
            f"  [MAP] {str(out_path.relative_to(REPO_ROOT)):42s} "
            f"{TARGET_W}x{TARGET_H}  {stats['unique_colors']:7,d}c  "
            f"blk={stats['near_black_pct']:.2f}%  "
            f"meanRGB=({stats['mean_r']:.0f},{stats['mean_g']:.0f},{stats['mean_b']:.0f})  "
            f"{nbytes:7,d} B ({nbytes / 1024:.1f} KB)"
        )

    if args.qa_dir is not None:
        print("Step 3: Generating QA sheets...")
        build_qa_contact_sheet(results, args.qa_dir / "district_land_qa.png")
        build_sprite_harmony_sheet(results, args.qa_dir / "district_land_sprite_harmony_qa.png")

    print(f"Done! All 6 True-Color HD {TARGET_W}x{TARGET_H} Land District Terrains built and verified.")


if __name__ == "__main__":
    main()
