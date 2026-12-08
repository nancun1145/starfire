#!/usr/bin/env python3
"""Build Starfire Phase 2 — 6 True-Color HD 1280x720 Pure Aquatic Layer 3 Ocean District Terrains.

Produces 6 full 24-bit true-color HD 1280x720 WebP Ocean district maps (+ lossless HD master archives):
  - assets/hd_masters/district_{center,industry,farm,quarry,river,academy}_ocean.webp  (lossless 1376x768)
  - assets/maps/district_{center,industry,farm,quarry,river,academy}_ocean.webp        (1280x720 HD WebP)

True-Color HD 1280x720 Pure Aquatic Pipeline (ZERO downscale squash, ZERO quantization, 0.0000% warm leakage):
  1. Load full-resolution 16:9 HD master from assets/hd_masters/district_<id>_ocean.webp
     (or optionally import raw generated images via --raw-map).
  2. Exact 16:9 center-crop (matching original 1:1 framing so all layer3_district.js logical
     coordinates remain pixel-exact) + crisp Lanczos resize directly to 1280x720.
  3. Apply halo-free two-scale luminance-guided Tactile Micro-Clarity & Local-Depth Harmony
     (fine coral/basalt grain r=1.0 p=62 t=3 clamped [-22,+22] + local relief r=2.8 p=22 t=6
     clamped [-12,+12], highlight/shadow halo guard, plus subtle filmic S-curve contrast~1.05)
     BEFORE the aquatic purity clamp.
  4. Silky hue-preserving aquatic purity clamp (0-pixel no-op when already pure) + oceanic
     dark-crevice floor ensuring ZERO pitch-black comic ink outlines.
  5. Export full 24-bit true-color HD WebP (quality=93, method=6; auto-stepping quality or subtle
     R <= B - 2/255 safety margin if WebP YUV chroma subsampling introduces any warm drift).
  6. Automated 100% Pure Aquatic Purity Gate on the RELOADED WebP guaranteeing:
       - 0.0000% warm (red/orange/yellow/brown/tan/gold) pixels
       - 0.0000% terrestrial yellow-green grass pixels
       - 0.0000% red-over-blue bias pixels (R - B > 8)
       - 0.0000% warm orange/red pixels ((R - max(G, B)) > 8 and R > 40)
       - 0.0000% pitch-black outline pixels (R < 8 & G < 8 & B < 8)
       - >= 10,000 unique 24-bit colors & exact 1280x720 dimensions
  7. Optional QA verification sheets (district_ocean_qa.png & district_ocean_zones_qa.png).

Usage:
  python3 tools/build_district_maps_ocean.py
  python3 tools/build_district_maps_ocean.py --qa-dir /path/to/phase2_qa
  python3 tools/build_district_maps_ocean.py --raw-map raw_sources.json --qa-dir /path/to/phase2_qa
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
HD_MASTERS_DIR = REPO_ROOT / "assets" / "hd_masters"
MAPS_DIR = REPO_ROOT / "assets" / "maps"
ATLAS_WEBP = REPO_ROOT / "assets" / "atlases" / "aoe2_ocean_atlas.webp"
ATLAS_JSON = REPO_ROOT / "assets" / "atlases" / "aoe2_ocean_atlas.json"

TARGET_W, TARGET_H = 1280, 720
LOGICAL_W, LOGICAL_H = 640, 360
WEBP_QUALITY = 93
WEBP_FALLBACK_QUALITY = 96
WEBP_METHOD = 6
MIN_HD_UNIQUE_COLORS = 10000

DISTRICT_SPECS: List[dict] = [
    {
        "id": "center",
        "key": "district_center_ocean",
        "title": "Center · 浅礁营地 / 礁邦王庭 / 裂谷帝都",
        "zones": [
            ("North Wonder Terrace", (220, 32, 420, 110), (120, 255, 255)),
            ("Central Mosaic Plaza", (140, 95, 500, 295), (140, 255, 180)),
            ("Outer Reef Frame L", (0, 0, 75, 360), (140, 190, 255)),
            ("Outer Reef Frame R", (565, 0, 640, 360), (140, 190, 255)),
        ],
        "sample_sprites": [
            ("aoe_o_wonder_1", 252, 82, 0.56),
            ("aoe_o_wonder_3", 320, 86, 0.58),
            ("aoe_o_wonder_2", 388, 82, 0.56),
            ("aoe_o_e2_temple", 320, 168, 0.78),
            ("aoe_o_hearth", 320, 224, 0.78),
            ("aoe_o_e2_market", 218, 212, 0.72),
            ("aoe_o_e2_villa", 422, 206, 0.74),
            ("aoe_o_e3_insula", 242, 274, 0.68),
            ("aoe_o_e2_house", 400, 272, 0.74),
        ],
    },
    {
        "id": "industry",
        "key": "district_industry_ocean",
        "title": "Industry · 巨藻工区 / 热泉铸区 / 裂谷熔铸区",
        "zones": [
            ("Hydrothermal Cliffs", (0, 0, 640, 75), (255, 190, 110)),
            ("Basalt Work Deck", (80, 90, 560, 315), (120, 255, 220)),
        ],
        "sample_sprites": [
            ("aoe_o_e3_furnace", 242, 168, 0.80),
            ("aoe_o_e3_furnace", 392, 164, 0.80),
            ("aoe_o_e2_foundry", 162, 232, 0.78),
            ("aoe_o_e2_foundry", 328, 238, 0.80),
            ("aoe_o_e1_workshop", 468, 228, 0.82),
            ("aoe_o_conduit", 282, 294, 0.78),
            ("aoe_o_e2_house", 412, 296, 0.74),
        ],
    },
    {
        "id": "farm",
        "key": "district_farm_ocean",
        "title": "Farm · 潮汐礁坪 / 潮汐藻庄 / 潮汐藻园",
        "zones": [
            ("Cultivated Kelp Terrace", (60, 75, 580, 325), (140, 255, 180)),
            ("Warm-Current Channel", (360, 40, 640, 170), (100, 225, 255)),
        ],
        "sample_sprites": [
            ("aoe_o_e1_granary", 174, 152, 0.82),
            ("aoe_o_e2_turbine", 274, 164, 0.82),
            ("aoe_o_e2_turbine", 342, 232, 0.82),
            ("aoe_o_e1_granary", 142, 252, 0.80),
            ("aoe_o_e1_hut", 244, 290, 0.82),
            ("aoe_o_e1_hut", 462, 254, 0.80),
            ("aoe_o_coral_1", 530, 186, 0.70),
        ],
    },
    {
        "id": "quarry",
        "key": "district_quarry_ocean",
        "title": "Quarry · 玄武岩崖 / 海岭矿堡 / 裂谷矿带",
        "zones": [
            ("Basalt Canyon Wall", (0, 0, 640, 115), (255, 190, 110)),
            ("Extraction Floor", (80, 125, 560, 325), (120, 255, 220)),
        ],
        "sample_sprites": [
            ("aoe_o_e3_mine", 184, 168, 0.84),
            ("aoe_o_e3_mine", 316, 162, 0.86),
            ("aoe_o_e3_mine", 450, 186, 0.84),
            ("aoe_o_e2_foundry", 244, 248, 0.78),
            ("aoe_o_e1_workshop", 398, 258, 0.80),
            ("aoe_o_tower", 136, 268, 0.76),
            ("aoe_o_e3_fortress", 498, 292, 0.66),
        ],
    },
    {
        "id": "river",
        "key": "district_river_ocean",
        "title": "River · 洋流海沟 / 洋流商栈 / 深海钢堡",
        "zones": [
            ("Basalt Wharf Headland", (0, 40, 460, 280), (140, 255, 180)),
            ("Pelagic Current Trench", (340, 155, 640, 360), (100, 210, 255)),
        ],
        "sample_sprites": [
            ("aoe_o_e3_fortress", 296, 116, 0.74),
            ("aoe_o_e2_market", 186, 174, 0.76),
            ("aoe_o_e2_port", 286, 218, 0.82),
            ("aoe_o_tower", 392, 138, 0.76),
            ("aoe_o_e2_house", 120, 226, 0.74),
            ("aoe_o_tower", 104, 156, 0.72),
        ],
    },
    {
        "id": "academy",
        "key": "district_academy_ocean",
        "title": "Academy · 静谧海山 / 深海博物院",
        "zones": [
            ("Acropolis Courtyard", (95, 75, 545, 310), (120, 255, 240)),
        ],
        "sample_sprites": [
            ("aoe_o_e3_academy", 320, 168, 0.86),
            ("aoe_o_e2_temple", 186, 198, 0.76),
            ("aoe_o_e2_villa", 456, 200, 0.76),
            ("aoe_o_tower", 168, 268, 0.74),
            ("aoe_o_tower", 472, 268, 0.74),
            ("aoe_o_hearth", 320, 252, 0.72),
        ],
    },
]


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
    lossless: bool = False,
) -> Tuple[int, Image.Image]:
    """Save full 24-bit true-color HD WebP and return (size_bytes, reloaded_rgb_image)."""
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
    """Archive raw generated HD masters as lossless exact=True WebP under assets/hd_masters/."""
    HD_MASTERS_DIR.mkdir(parents=True, exist_ok=True)
    for key, src in raw_map.items():
        src_path = Path(src)
        if not src_path.exists():
            raise FileNotFoundError(f"Missing raw master for {key}: {src_path}")
        im = Image.open(src_path).convert("RGB")
        dst = HD_MASTERS_DIR / f"{key}.webp"
        sz = save_lossless_webp(im, dst)
        print(f"  [HD master] {dst.relative_to(REPO_ROOT)}  {im.size[0]}x{im.size[1]}  {sz:,} bytes")


def crop_to_16_9(rgb: np.ndarray) -> np.ndarray:
    """Center-crop HD master to exact 16:9 aspect ratio (1:1 original framing lock)."""
    h, w, _ = rgb.shape
    target = TARGET_W / TARGET_H
    cur = w / h
    if abs(cur - target) < 1e-3:
        return rgb
    if cur > target:
        nw = int(round(h * target))
        x0 = (w - nw) // 2
        return rgb[:, x0 : x0 + nw]
    nh = int(round(w / target))
    y0 = (h - nh) // 2
    return rgb[y0 : y0 + nh, :]


def compute_aquatic_purity(rgb: np.ndarray) -> Dict[str, float]:
    """Strict 100% pure aquatic audit across warm/orange/red/brown/grass/black metrics."""
    arr = rgb.astype(np.float32) / 255.0
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    diff = mx - mn
    sat = np.where(mx > 1e-6, diff / np.maximum(mx, 1e-6), 0.0)

    hue = np.zeros_like(mx)
    m_r = (mx == r) & (diff > 1e-6)
    m_g = (mx == g) & (diff > 1e-6)
    m_b = (mx == b) & (diff > 1e-6)
    hue[m_r] = (60.0 * ((g[m_r] - b[m_r]) / diff[m_r])) % 360.0
    hue[m_g] = (60.0 * ((b[m_g] - r[m_g]) / diff[m_g]) + 120.0) % 360.0
    hue[m_b] = (60.0 * ((r[m_b] - g[m_b]) / diff[m_b]) + 240.0) % 360.0

    # 1. Warm red/orange/yellow/brown/tan/gold pixels
    warm = ((hue < 70.0) | (hue > 310.0)) & (sat > 0.12) & (mx > 0.12)
    # 2. Terrestrial warm yellow-green grass
    grass = (hue >= 70.0) & (hue < 115.0) & (sat > 0.18) & (mx > 0.12)
    # 3. Red exceeding blue noticeably
    red_bias = (r - b) > (8.0 / 255.0)
    # 4. Atlas-style warm red/orange check
    R_i = rgb[:, :, 0].astype(np.int32)
    G_i = rgb[:, :, 1].astype(np.int32)
    B_i = rgb[:, :, 2].astype(np.int32)
    warm_red = ((R_i - np.maximum(G_i, B_i)) > 8) & (R_i > 40)
    # 5. Pitch-black harsh outline check
    pitch_black = (R_i < 8) & (G_i < 8) & (B_i < 8)

    return {
        "warm_pct": float(warm.mean() * 100.0),
        "grass_pct": float(grass.mean() * 100.0),
        "red_bias_pct": float(red_bias.mean() * 100.0),
        "warm_red_pct": float(warm_red.mean() * 100.0),
        "pitch_black_pct": float(pitch_black.mean() * 100.0),
        "max_r_minus_b": float((r - b).max()),
    }


def is_aquatic_pure(purity: Dict[str, float]) -> bool:
    """Return True iff every aquatic purity & no-pitch-black metric is strictly 0.0000%."""
    return (
        purity["warm_pct"] == 0.0
        and purity["grass_pct"] == 0.0
        and purity["red_bias_pct"] == 0.0
        and purity["warm_red_pct"] == 0.0
        and purity["pitch_black_pct"] == 0.0
    )


def enforce_aquatic_purity(
    img: Image.Image, min_b_minus_r: float = 0.0
) -> Tuple[Image.Image, int]:
    """Silky hue-preserving aquatic purity clamp for Ocean HD maps.

    - Leaves already-pure oceanic pixels completely untouched (0-pixel no-op when clean).
    - Smoothly cools any warm/beige/pink or terrestrial yellow-green pixels into cool oceanic
      turquoise / pearl-slate while preserving perceptual luminance.
    - Enforces R <= max(G, B) and R <= B - min_b_minus_r, plus subtle deep oceanic floor
      so pitch_black_pct == 0.0000%.
    """
    src = np.asarray(img.convert("RGB"), dtype=np.uint8)
    arr = src.astype(np.float32) / 255.0
    r = arr[:, :, 0].copy()
    g = arr[:, :, 1].copy()
    b = arr[:, :, 2].copy()

    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    diff = mx - mn
    sat = np.where(mx > 1e-6, diff / np.maximum(mx, 1e-6), 0.0)

    hue = np.zeros_like(mx)
    m_r = (mx == r) & (diff > 1e-6)
    m_g = (mx == g) & (diff > 1e-6)
    m_b = (mx == b) & (diff > 1e-6)
    hue[m_r] = (60.0 * ((g[m_r] - b[m_r]) / diff[m_r])) % 360.0
    hue[m_g] = (60.0 * ((b[m_g] - r[m_g]) / diff[m_g]) + 120.0) % 360.0
    hue[m_b] = (60.0 * ((r[m_b] - g[m_b]) / diff[m_b]) + 240.0) % 360.0

    lum = 0.299 * r + 0.587 * g + 0.114 * b

    # 1. Smoothly cool any warm red/orange/yellow/beige/magenta pixels into oceanic pearl-slate
    warm_mask = ((hue < 72.0) | (hue > 308.0)) & (sat > 0.10) & (mx > 0.10)
    if np.any(warm_mask):
        w_lum = lum[warm_mask]
        cool_r = np.clip(w_lum * 0.84, 0.0, 1.0)
        cool_g = np.clip(w_lum * 0.99, 0.0, 1.0)
        cool_b = np.clip(w_lum * 1.09, 0.0, 1.0)
        blend = np.clip((sat[warm_mask] - 0.08) / 0.12, 0.55, 1.0)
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

    # 4. Lift only pitch-black pixels (R < 8 & G < 8 & B < 8) to deep oceanic navy floor
    pb_mask = (r < 8.0 / 255.0) & (g < 8.0 / 255.0) & (b < 8.0 / 255.0)
    if np.any(pb_mask):
        g[pb_mask] = np.maximum(g[pb_mask], 14.0 / 255.0)
        b[pb_mask] = np.maximum(b[pb_mask], 24.0 / 255.0)

    out = np.stack([r, g, b], axis=2)
    out_u8 = np.clip(np.round(out * 255.0), 0, 255).astype(np.uint8)
    modified = int(np.any(out_u8 != src, axis=2).sum())
    if modified == 0:
        return img.convert("RGB"), 0
    return Image.fromarray(out_u8, mode="RGB"), modified


def save_ocean_hd_webp_verified(
    img: Image.Image, path: Path
) -> Tuple[int, Image.Image, Dict[str, float], str]:
    """Save Ocean HD WebP and verify 0.0000% warm/grass/red-bias/pitch-black on the RELOADED WebP."""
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
    sz, reloaded = save_hd_webp(margined, path, quality=WEBP_FALLBACK_QUALITY, lossless=False)
    pur = compute_aquatic_purity(np.asarray(reloaded))
    if is_aquatic_pure(pur):
        return sz, reloaded, pur, f"q={WEBP_FALLBACK_QUALITY}, method={WEBP_METHOD}, R<=B-2"

    # Final safety fallback: lossless exact=True WebP
    sz, reloaded = save_hd_webp(img, path, quality=100, lossless=True)
    pur = compute_aquatic_purity(np.asarray(reloaded))
    if not is_aquatic_pure(pur):
        raise AssertionError(f"Reloaded Ocean WebP failed aquatic purity even when lossless: {path} -> {pur}")
    return sz, reloaded, pur, "lossless exact=True"


def apply_tactile_micro_clarity(
    img: Image.Image,
    gain: float = 1.08,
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

    Applied BEFORE enforce_aquatic_purity() so luminance-only sharpening and subtle
    filmic depth contrast (s_curve=0.10 -> midpoint contrast=1.05) crisp up coral/basalt
    mosaic textures with zero white ringing and zero warm/red-bias chroma drift.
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

    return Image.fromarray(np.round(out).astype(np.uint8), mode="RGB")


_MICRO_FIELD_CACHE: Dict[int, Dict[str, np.ndarray]] = {}


def _periodic_bandpass_field(
    period: int,
    rng: np.random.Generator,
    wl_min: float,
    wl_max: float,
    aniso_angle_deg: float = 0.0,
    aniso_stretch: float = 1.0,
    relief_mix: float = 0.40,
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


def _get_ocean_micro_fields(period: int = 256) -> Dict[str, np.ndarray]:
    """Build and cache deterministic tileable 256x256 Ocean AoE2 micro-surface detail tiles."""
    if period in _MICRO_FIELD_CACHE:
        return _MICRO_FIELD_CACHE[period]

    rng = np.random.default_rng(20260403)
    basalt_hi = _periodic_bandpass_field(
        period, rng, wl_min=2.5, wl_max=5.4, aniso_angle_deg=-24.0, aniso_stretch=1.16, relief_mix=0.46
    )
    basalt_mid = _periodic_bandpass_field(
        period, rng, wl_min=5.6, wl_max=12.5, aniso_angle_deg=24.0, aniso_stretch=1.22, relief_mix=0.40
    )
    ocean_basalt = np.tanh((0.64 * basalt_hi + 0.36 * basalt_mid) * 1.20).astype(np.float32)

    sand_hi = _periodic_bandpass_field(
        period, rng, wl_min=2.8, wl_max=5.8, aniso_angle_deg=-26.5, aniso_stretch=1.20, relief_mix=0.35
    )
    sand_ripple = _periodic_bandpass_field(
        period, rng, wl_min=6.5, wl_max=15.5, aniso_angle_deg=-26.5, aniso_stretch=1.75, relief_mix=0.48
    )
    ocean_sand = np.tanh((0.56 * sand_hi + 0.44 * sand_ripple) * 1.18).astype(np.float32)

    fields = {
        "ocean_basalt": ocean_basalt,
        "ocean_sand": ocean_sand,
    }
    _MICRO_FIELD_CACHE[period] = fields
    return fields


def _tile_to_shape(tile: np.ndarray, h: int, w: int) -> np.ndarray:
    th, tw = tile.shape
    return np.tile(tile, ((h + th - 1) // th, (w + tw - 1) // tw))[:h, :w]


def _smooth_mask(mask: np.ndarray, radius: float = 2.5, dilate: int = 0) -> np.ndarray:
    im = Image.fromarray(np.clip(np.round(mask * 255.0), 0, 255).astype(np.uint8), mode="L")
    if dilate >= 3:
        im = im.filter(ImageFilter.MaxFilter(dilate))
    if radius > 0.0:
        im = im.filter(ImageFilter.GaussianBlur(radius=radius))
    return np.asarray(im, dtype=np.float32) / 255.0


def apply_aoe2_micro_surface_detail(
    img: Image.Image,
    is_ocean: bool = True,
    strength: float = 0.78,
    period: int = 256,
) -> Image.Image:
    """World-scale halo-free AoE2 @2x high-frequency micro-surface detail synthesis for Ocean districts.

    Applies strictly neutral luminance pelagic basalt grain & isometric sea-sand ripple texture
    BEFORE enforce_aquatic_purity() while masking out deep open trench water so 0.0000% warm
    pixel purity is 100% preserved.
    """
    del is_ocean  # Strictly Ocean pure-aquatic neutral luminance modulation
    orig = np.asarray(img.convert("RGB"), dtype=np.float32)
    h, w, _ = orig.shape
    r, g, b = orig[:, :, 0], orig[:, :, 1], orig[:, :, 2]
    luma = 0.299 * r + 0.587 * g + 0.114 * b
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    sat = (mx - mn) / np.maximum(mx, 1.0)

    gx = np.abs(np.diff(luma, axis=1, append=luma[:, -1:]))
    gy = np.abs(np.diff(luma, axis=0, append=luma[-1:, :]))
    grad_raw = 0.5 * (gx + gy)
    grad_im = Image.fromarray(np.clip(grad_raw * 6.0, 0, 255).astype(np.uint8), mode="L")
    local_grad = np.asarray(grad_im.filter(ImageFilter.GaussianBlur(radius=5.0)), dtype=np.float32) / 6.0

    # Deep open pelagic trench exclusion mask (silky water stays grain-free)
    deep_dark = np.clip((108.0 - luma) / 36.0, 0.0, 1.0)
    high_sat = np.clip((sat - 0.74) / 0.12, 0.0, 1.0)
    low_red = np.clip((34.0 - r) / 14.0, 0.0, 1.0)
    smooth_flow = np.clip((6.0 - local_grad) / 3.2, 0.0, 1.0)
    water_mask = _smooth_mask(deep_dark * high_sat * low_red * smooth_flow, radius=3.5, dilate=3)
    solid_mask = 1.0 - water_mask

    sand_raw = np.clip((luma - 128.0) / 42.0, 0.0, 1.0) * np.clip((5.8 - local_grad) / 3.2, 0.0, 1.0)
    sand_w = _smooth_mask(sand_raw, radius=2.0)
    basalt_w = 1.0 - sand_w

    activity_guard = np.clip(1.12 - local_grad / 30.0, 0.48, 1.0)
    ocean_hi_guard = np.clip((242.0 - luma) / 50.0, 0.15, 1.0)
    lo_guard = np.clip(luma / 26.0, 0.35, 1.0)

    fields = _get_ocean_micro_fields(period=period)
    f_basalt = _tile_to_shape(fields["ocean_basalt"], h, w)
    f_sand = _tile_to_shape(fields["ocean_sand"], h, w)

    luma_delta = solid_mask * activity_guard * strength * (
        basalt_w * f_basalt * 5.5 + sand_w * f_sand * 4.8
    )
    luma_delta = np.where(luma_delta > 0.0, luma_delta * ocean_hi_guard, luma_delta * lo_guard)

    # Strictly neutral luminance-only modulation with blue-headroom cap so B-R never shrinks
    max_pos = np.maximum(0.0, 255.0 - np.maximum(g, b))
    luma_delta = np.minimum(luma_delta, max_pos)
    out = orig + luma_delta[:, :, None]

    return Image.fromarray(np.clip(np.round(out), 0, 255).astype(np.uint8), mode="RGB")


apply_aoe2_surface_detail = apply_aoe2_micro_surface_detail


def process_district_hd(hd_img: Image.Image) -> Tuple[Image.Image, int]:
    """Exact 16:9 crop -> Lanczos 1280x720 -> Tactile Micro-Clarity -> AoE2 micro-surface detail -> aquatic purity."""
    cropped = crop_to_16_9(np.asarray(hd_img.convert("RGB")))
    resized = Image.fromarray(cropped, mode="RGB").resize((TARGET_W, TARGET_H), Image.Resampling.LANCZOS)
    clarified = apply_tactile_micro_clarity(resized, gain=1.08, s_curve=0.10)
    detailed = apply_aoe2_micro_surface_detail(clarified, is_ocean=True, strength=0.78)
    pure_img, clamped_px = enforce_aquatic_purity(detailed)
    return pure_img, clamped_px


def load_font(size: int):
    for p in (
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ):
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def composite_sample_sprites(
    bg_img: Image.Image,
    placements: List[Tuple[str, int, int, float]],
    atlas_img: Image.Image,
    atlas_meta: dict,
) -> Image.Image:
    """Composite real 2x HD aoe2_ocean_atlas.webp sprites with soft oceanic shadow onto 1280x720 bg."""
    canvas = bg_img.convert("RGBA")
    frames = atlas_meta["frames"]
    sx = TARGET_W / LOGICAL_W
    sy = TARGET_H / LOGICAL_H

    for key, ax, ay, scale in sorted(placements, key=lambda item: item[2]):
        if key not in frames:
            continue
        f = frames[key]
        crop = atlas_img.crop((f["x"], f["y"], f["x"] + f["w"], f["y"] + f["h"]))
        logical_w = f.get("logicalW", f["w"] / sx)
        logical_h = f.get("logicalH", f["h"] / sy)
        nw = max(1, int(round(logical_w * sx * scale)))
        nh = max(1, int(round(logical_h * sy * scale)))
        if (nw, nh) != crop.size:
            crop = crop.resize((nw, nh), Image.Resampling.LANCZOS)

        cx = int(round(ax * sx))
        cy = int(round(ay * sy))
        px = int(round(cx - nw * f.get("anchorX", 0.5)))
        py = int(round(cy - nh * f.get("anchorY", 0.85)))

        sh_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        sdraw = ImageDraw.Draw(sh_layer)
        rx = max(10, int(nw * 0.38))
        ry = max(5, int(nw * 0.14))
        sdraw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(4, 20, 34, 88))
        canvas = Image.alpha_composite(canvas, sh_layer)
        canvas.alpha_composite(crop, dest=(px, py))

    return canvas.convert("RGB")


def render_zone_overlay(bg_img: Image.Image, spec: dict) -> Image.Image:
    """Render 80px logical coordinate grid + target layout zone boxes onto 1280x720 district map."""
    im = bg_img.convert("RGBA")
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    font = load_font(18)
    sx = TARGET_W / LOGICAL_W
    sy = TARGET_H / LOGICAL_H

    for x in range(0, LOGICAL_W, 80):
        px = int(round(x * sx))
        od.line([(px, 0), (px, TARGET_H)], fill=(255, 250, 150, 75), width=2)
        od.rectangle([px + 2, 2, px + 52, 26], fill=(0, 0, 0, 175))
        od.text((px + 5, 3), str(x), fill=(255, 250, 160, 255), font=font)
    for y in range(0, LOGICAL_H, 60):
        py = int(round(y * sy))
        od.line([(0, py), (TARGET_W, py)], fill=(255, 250, 150, 75), width=2)
        od.rectangle([2, py + 2, 52, py + 26], fill=(0, 0, 0, 175))
        od.text((5, py + 3), str(y), fill=(255, 250, 160, 255), font=font)

    for label, (x0, y0, x1, y1), col in spec["zones"]:
        rx0, ry0 = int(round(x0 * sx)), int(round(y0 * sy))
        rx1, ry1 = int(round(x1 * sx)), int(round(y1 * sy))
        od.rectangle([rx0, ry0, rx1, ry1], fill=(*col, 32), outline=(*col, 225), width=3)
        tw = max(130, len(label) * 11 + 14)
        od.rectangle([rx0 + 5, ry0 + 5, rx0 + 5 + tw, ry0 + 32], fill=(4, 18, 28, 210))
        od.text((rx0 + 10, ry0 + 7), label, fill=(*col, 255), font=font)

    return Image.alpha_composite(im, ov).convert("RGB")


def build_qa_sheets(
    outputs: Dict[str, Image.Image],
    stats_by_key: Dict[str, dict],
    sizes_by_key: Dict[str, int],
    qa_dir: Path,
) -> None:
    """Build primary QA sheet (2x3 clean + 2x3 live aoe2_ocean_atlas compositing) & zone audit."""
    qa_dir.mkdir(parents=True, exist_ok=True)
    atlas_img = Image.open(ATLAS_WEBP).convert("RGBA")
    with open(ATLAS_JSON, "r", encoding="utf-8") as f:
        atlas_meta = json.load(f)

    title_font = load_font(20)
    sec_font = load_font(16)
    lbl_font = load_font(12)

    cols = 3
    rows_per_sec = 2
    pad = 12
    bar_h = 26
    hdr_h = 46
    sec_h = 32
    cw, ch = 640, 360

    sheet_w = pad + cols * (cw + pad)
    sec_block_h = sec_h + rows_per_sec * (bar_h + ch + pad)
    sheet_h = hdr_h + pad + sec_block_h * 2 + pad
    sheet = Image.new("RGB", (sheet_w, sheet_h), (8, 18, 28))
    draw = ImageDraw.Draw(sheet)

    draw.rectangle([0, 0, sheet_w, hdr_h], fill=(12, 30, 44))
    draw.text(
        (pad, 11),
        f"Phase 2 QA Gate — 6 True-Color HD {TARGET_W}x{TARGET_H} Pure Aquatic Ocean Districts (WebP q={WEBP_QUALITY} · 0.00% Warm)",
        fill=(146, 240, 252),
        font=title_font,
    )

    y_sec1 = hdr_h + pad
    draw.rectangle([pad, y_sec1, sheet_w - pad, y_sec1 + sec_h - 4], fill=(14, 42, 58))
    draw.text(
        (pad + 10, y_sec1 + 5),
        f"SECTION A · TRUE-COLOR HD {TARGET_W}x{TARGET_H} EMPTY SEABED TERRAINS (0.00% WARM, ZERO OUTLINES)",
        fill=(186, 248, 255),
        font=sec_font,
    )

    for idx, spec in enumerate(DISTRICT_SPECS):
        key = spec["key"]
        st = stats_by_key[key]
        kb = sizes_by_key[key] / 1024.0
        r, c = divmod(idx, cols)
        x0 = pad + c * (cw + pad)
        y0 = y_sec1 + sec_h + r * (bar_h + ch + pad)

        draw.rectangle([x0, y0, x0 + cw - 1, y0 + bar_h - 1], fill=(10, 32, 46))
        meta_txt = (
            f"{key}.webp  |  {TARGET_W}x{TARGET_H} · {st['unique_colors']:,}c · {kb:.1f}KB · "
            f"warm={st['warm_pct']:.2f}% · redBias={st['red_bias_pct']:.2f}%"
        )
        draw.text((x0 + 8, y0 + 5), meta_txt, fill=(148, 242, 252), font=lbl_font)
        sheet.paste(outputs[key].resize((cw, ch), Image.Resampling.LANCZOS), (x0, y0 + bar_h))
        draw.rectangle([x0, y0, x0 + cw - 1, y0 + bar_h + ch - 1], outline=(42, 108, 132), width=1)

    y_sec2 = y_sec1 + sec_block_h + pad
    draw.rectangle([pad, y_sec2, sheet_w - pad, y_sec2 + sec_h - 4], fill=(14, 42, 58))
    draw.text(
        (pad + 10, y_sec2 + 5),
        "SECTION B · LIVE HD COMPOSITING WITH REAL aoe2_ocean_atlas.webp BUILDINGS & WONDERS",
        fill=(186, 248, 255),
        font=sec_font,
    )

    for idx, spec in enumerate(DISTRICT_SPECS):
        key = spec["key"]
        comp = composite_sample_sprites(outputs[key], spec["sample_sprites"], atlas_img, atlas_meta)
        r, c = divmod(idx, cols)
        x0 = pad + c * (cw + pad)
        y0 = y_sec2 + sec_h + r * (bar_h + ch + pad)

        draw.rectangle([x0, y0, x0 + cw - 1, y0 + bar_h - 1], fill=(10, 32, 46))
        draw.text(
            (x0 + 8, y0 + 5),
            f"{spec['title']}  (+ {len(spec['sample_sprites'])} real aoe2_ocean_atlas sprites)",
            fill=(196, 248, 255),
            font=lbl_font,
        )
        sheet.paste(comp.resize((cw, ch), Image.Resampling.LANCZOS), (x0, y0 + bar_h))
        draw.rectangle([x0, y0, x0 + cw - 1, y0 + bar_h + ch - 1], outline=(42, 108, 132), width=1)

    qa_path = qa_dir / "district_ocean_qa.png"
    sheet.save(qa_path)
    print(f"  [QA sheet] {qa_path}  ({sheet.size[0]}x{sheet.size[1]})")

    zsheet_h = hdr_h + pad + rows_per_sec * (bar_h + ch + pad)
    zsheet = Image.new("RGB", (sheet_w, zsheet_h), (8, 18, 28))
    zdraw = ImageDraw.Draw(zsheet)
    zdraw.rectangle([0, 0, sheet_w, hdr_h], fill=(12, 30, 44))
    zdraw.text(
        (pad, 11),
        f"Phase 2 Zone Alignment Audit — {TARGET_W}x{TARGET_H} Mapped 1:1 to 640x360 layer3_district.js Coordinates",
        fill=(146, 240, 252),
        font=title_font,
    )
    for idx, spec in enumerate(DISTRICT_SPECS):
        key = spec["key"]
        ov = render_zone_overlay(outputs[key], spec)
        r, c = divmod(idx, cols)
        x0 = pad + c * (cw + pad)
        y0 = hdr_h + pad + r * (bar_h + ch + pad)
        zdraw.rectangle([x0, y0, x0 + cw - 1, y0 + bar_h - 1], fill=(10, 32, 46))
        zdraw.text((x0 + 8, y0 + 5), f"{key}.webp  |  {spec['title']}", fill=(148, 242, 252), font=lbl_font)
        zsheet.paste(ov.resize((cw, ch), Image.Resampling.LANCZOS), (x0, y0 + bar_h))
        zdraw.rectangle([x0, y0, x0 + cw - 1, y0 + bar_h + ch - 1], outline=(42, 108, 132), width=1)

    zpath = qa_dir / "district_ocean_zones_qa.png"
    zsheet.save(zpath)
    print(f"  [QA zones] {zpath}  ({zsheet.size[0]}x{zsheet.size[1]})")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build Starfire Phase 2 — 6 True-Color HD 1280x720 Pure Aquatic Layer 3 Ocean Districts."
    )
    parser.add_argument(
        "--raw-map",
        type=Path,
        default=None,
        help="Optional JSON mapping district_<id>_ocean -> raw source image path to import into assets/hd_masters/.",
    )
    parser.add_argument(
        "--qa-dir",
        type=Path,
        default=None,
        help="Optional directory to write district_ocean_qa.png and district_ocean_zones_qa.png.",
    )
    args = parser.parse_args()

    if args.raw_map is not None:
        with open(args.raw_map, "r", encoding="utf-8") as f:
            raw_cfg = json.load(f)
        print("Archiving raw generated HD masters into assets/hd_masters/...")
        import_raw_masters({k: Path(v) for k, v in raw_cfg.items()})

    print(
        f"Building 6 True-Color HD {TARGET_W}x{TARGET_H} Pure Aquatic Ocean District maps "
        f"(exact 16:9 crop -> Lanczos -> WebP q={WEBP_QUALITY}, method={WEBP_METHOD}, 0.00% warm)..."
    )

    outputs: Dict[str, Image.Image] = {}
    stats_by_key: Dict[str, dict] = {}
    sizes_by_key: Dict[str, int] = {}

    for spec in DISTRICT_SPECS:
        key = spec["key"]
        hd_path = HD_MASTERS_DIR / f"{key}.webp"
        if not hd_path.exists():
            raise FileNotFoundError(f"Missing HD master: {hd_path}")

        hd_img = Image.open(hd_path).convert("RGB")
        pure_img, clamped_px = process_district_hd(hd_img)

        out_path = MAPS_DIR / f"{key}.webp"
        sz, reloaded, purity, enc_mode = save_ocean_hd_webp_verified(pure_img, out_path)

        arr = np.asarray(reloaded)
        unique_colors = count_unique_colors(arr)
        luma = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
        st = {
            **purity,
            "unique_colors": unique_colors,
            "mean_luma": float(luma.mean()),
            "clamped_px": clamped_px,
            "enc_mode": enc_mode,
        }

        # Hard True-Color HD & 100% Pure Aquatic assertions ON THE RELOADED WEBP
        assert reloaded.size == (TARGET_W, TARGET_H), f"Unexpected size for {key}: {reloaded.size}"
        assert st["unique_colors"] >= MIN_HD_UNIQUE_COLORS, (
            f"{key} color count unexpectedly low for true-color HD: {st['unique_colors']}"
        )
        assert st["warm_pct"] == 0.0, f"Warm pixel leakage in {key}: {st}"
        assert st["grass_pct"] == 0.0, f"Terrestrial grass leakage in {key}: {st}"
        assert st["red_bias_pct"] == 0.0, f"Red-bias leakage in {key}: {st}"
        assert st["warm_red_pct"] == 0.0, f"Warm-red leakage in {key}: {st}"
        assert st["pitch_black_pct"] == 0.0, f"Pitch-black outline pixels in {key}: {st}"

        outputs[key] = reloaded
        stats_by_key[key] = st
        sizes_by_key[key] = sz

        print(
            f"  [OK] {str(out_path.relative_to(REPO_ROOT)):42s} {TARGET_W}x{TARGET_H}  "
            f"{st['unique_colors']:7,d}c  {sz:7,d} B ({sz / 1024:.1f} KB)  [{enc_mode}]  "
            f"warm={st['warm_pct']:.4f}%  grass={st['grass_pct']:.4f}%  "
            f"redBias={st['red_bias_pct']:.4f}%  warmRed={st['warm_red_pct']:.4f}%  "
            f"blk={st['pitch_black_pct']:.4f}%  clamped={clamped_px}"
        )

    if args.qa_dir is not None:
        build_qa_sheets(outputs, stats_by_key, sizes_by_key, args.qa_dir)

    print(f"ALL 6 True-Color HD {TARGET_W}x{TARGET_H} Pure Aquatic Ocean District maps built & verified (0.0000% warm leakage)!")


if __name__ == "__main__":
    main()
