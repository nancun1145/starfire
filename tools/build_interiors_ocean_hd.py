#!/usr/bin/env python3
"""Build Starfire Phase 2 — 4 Outline-Free True-Color HD 1280x720 Pure Aquatic L4 Ocean Interiors.

Produces 4 full 24-bit true-color 1280x720 HD WebP Ocean L4 Isometric Cutaway Interiors
+ lossless HD master archives:
  - assets/hd_masters/interior_{forge,academy,harbor,hall}_ocean.webp  (lossless exact=True HD masters)
  - assets/maps/interior_{forge,academy,harbor,hall}_ocean.webp        (1280x720 true-color HD WebP)

Phase 2 Pure Aquatic HD Pipeline (100% unified with L2 capital_ocean_paved.webp):
  1. Optionally import newly generated raw HD renders into assets/hd_masters/ as lossless exact=True WebP
     (after verifying 0.0000% warm/grass/red-bias aquatic purity).
  2. Exact 16:9 center-crop (1:1 identical framing & coordinate lock to js/world/layer4_interior.js)
     + high-quality Lanczos resize directly to 1280x720 (zero palette quantization, zero pixelation).
  3. Silky hue-preserving aquatic purity guard (exact 0-pixel no-op when already pure) ensuring
     strict 100% hard-sci-fi aquatic purity:
       - warm_pct == 0.0000%      (zero orange/yellow/gold/red/brown/wood/fire)
       - grass_pct == 0.0000%     (zero terrestrial yellow-green)
       - red_bias_pct == 0.0000%  (zero R - B > 8/255 drift)
       - warm_red_pct == 0.0000%  (zero warm red/orange highlights)
  4. Export full 24-bit true-color 1280x720 HD WebP (quality=93, method=6; auto-guarding against
     WebP YUV chroma rounding drift if needed) and verify ALL purity & HD color richness assertions
     directly on the RELOADED WebP from disk.
  5. Optionally build QA sheets under --qa-dir:
       - l4_ocean_qa.png          (2x2 1:1 native 1280x720 clean HD renders + telemetry banners)
       - l4_ocean_hotspots_qa.png (2x2 hotspot ellipses, beacons, VFX anchors & worker lanes from layer4_interior.js)

Usage:
  python3 tools/build_interiors_ocean_hd.py
  python3 tools/build_interiors_ocean_hd.py --qa-dir /path/to/phase2_qa
  python3 tools/build_interiors_ocean_hd.py --raw-map raw_ocean.json --qa-dir /path/to/phase2_qa
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
HD_MASTERS_DIR = REPO_ROOT / "assets" / "hd_masters"
MAPS_DIR = REPO_ROOT / "assets" / "maps"

TARGET_W, TARGET_H = 1280, 720
LOGICAL_W, LOGICAL_H = 640, 360
SCALE_X = TARGET_W / LOGICAL_W
SCALE_Y = TARGET_H / LOGICAL_H

WEBP_QUALITY = 93
WEBP_FALLBACK_QUALITY = 96
WEBP_METHOD = 6
MIN_HD_UNIQUE_COLORS = 10000

# Exact hotspot, VFX anchor, and worker swim-lane coordinates verified against
# js/world/layer4_interior.js (lines 133-530 and 838-1725) in 640x360 logical space.
ROOM_SPECS: List[dict] = [
    {
        "id": "forge",
        "key": "interior_forge_ocean",
        "title": "Forge Ocean · 深海热液熔铸室",
        "hotspots": [
            {
                "id": "forge_furnace",
                "label": "增压热液柱",
                "areas": [(266, 146, 52, 68)],
                "anchor": (264, 146),
                "beacon": (262, 152),
                "color": (103, 232, 249),
            },
            {
                "id": "forge_anvil",
                "label": "声波压铸",
                "areas": [(214, 214, 54, 42)],
                "anchor": (214, 204),
                "beacon": (232, 236),
                "color": (56, 189, 248),
            },
        ],
        "vfx_points": [
            ("column", 258, 78),
            ("crucible", 262, 152),
            ("channel_end", 318, 206),
            ("press_anvil", 198, 190),
            ("quench_basin", 232, 238),
            ("gauge1", 368, 114),
            ("gauge2", 408, 126),
            ("cyl1", 458, 182),
            ("cyl2", 474, 190),
        ],
        "workers": [
            ("thermal", 326, 224, 350, 196),
            ("press", 278, 252, 302, 230),
            ("ingot", 384, 210, 438, 226),
            ("master", 352, 252, 410, 242),
        ],
    },
    {
        "id": "academy",
        "key": "interior_academy_ocean",
        "title": "Academy Ocean · 深海博物院与星声厅",
        "hotspots": [
            {
                "id": "academy_astrolabe",
                "label": "校准声纹星图",
                "areas": [(320, 204, 78, 48)],
                "anchor": (320, 162),
                "beacon": (320, 190),
                "color": (103, 232, 249),
            },
            {
                "id": "academy_press",
                "label": "录刻珍珠声纹板",
                "areas": [(200, 258, 48, 30), (440, 258, 48, 30)],
                "anchor": (200, 234),
                "beacon": (202, 252),
                "color": (56, 189, 248),
            },
        ],
        "vfx_points": [
            ("holo_pool", 320, 216),
            ("tank_W", 118, 198),
            ("tank_N", 320, 100),
            ("tank_E", 522, 198),
            ("bench_W", 208, 246),
            ("bench_E", 434, 246),
        ],
        "workers": [
            ("astro", 242, 174, 272, 160),
            ("west_bench", 222, 226, 184, 214),
            ("east_bench", 422, 224, 460, 206),
            ("curator", 368, 162, 398, 176),
        ],
    },
    {
        "id": "harbor",
        "key": "interior_harbor_ocean",
        "title": "Harbor Ocean · 洋流贸易总署",
        "hotspots": [
            {
                "id": "harbor_scale",
                "label": "核验洋流货单",
                "areas": [(224, 254, 50, 36)],
                "anchor": (224, 224),
                "beacon": (228, 234),
                "color": (103, 232, 249),
            },
            {
                "id": "harbor_chart",
                "label": "调度深海货运艇",
                "areas": [(441, 252, 52, 32), (428, 120, 54, 54)],
                "anchor": (441, 222),
                "beacon": (441, 245),
                "color": (56, 189, 248),
            },
        ],
        "vfx_points": [
            ("airlock", 428, 120),
            ("sub_hull", 435, 114),
            ("scale_pivot", 228, 232),
            ("chart_scr", 441, 245),
            ("strip_mid", 366, 195),
            ("pearl_rack", 162, 176),
        ],
        "workers": [
            ("auditor", 266, 238, 300, 220),
            ("dockmaster", 342, 196, 386, 212),
            ("navigator", 374, 246, 406, 218),
            ("quartermaster", 274, 192, 322, 176),
        ],
    },
    {
        "id": "hall",
        "key": "interior_hall_ocean",
        "title": "Hall Ocean · 潮汐圣殿议厅",
        "hotspots": [
            {
                "id": "hall_hearth",
                "label": "潮汐共鸣议事",
                "areas": [(320, 224, 76, 42)],
                "anchor": (320, 186),
                "beacon": (320, 224),
                "color": (103, 232, 249),
            },
            {
                "id": "hall_wonder",
                "label": "审阅深海奇观模型",
                "areas": [(320, 128, 64, 40)],
                "anchor": (320, 94),
                "beacon": (320, 120),
                "color": (56, 189, 248),
            },
        ],
        "vfx_points": [
            ("pool", 320, 224),
            ("wonder_stone", 286, 124),
            ("wonder_bronze", 320, 114),
            ("wonder_iron", 352, 118),
            ("orb_NW", 220, 74),
            ("orb_NE", 418, 74),
        ],
        "workers": [
            ("arch_w", 250, 174, 270, 180),
            ("arch_e", 390, 174, 370, 180),
            ("elder_w", 230, 224, 238, 234),
            ("elder_e", 410, 224, 402, 234),
            ("envoy", 288, 274, 352, 274),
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


def crop_to_16_9(rgb: np.ndarray) -> np.ndarray:
    """Center-crop HD master to exact 16:9 aspect ratio (matches layer4_interior.js calibration)."""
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
    """Strict 100% pure aquatic audit across warm/orange/red/yellow/brown/grass/ink metrics."""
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

    # 1. Warm red/orange/yellow/gold/amber/brown/tan pixels
    warm = ((hue < 70.0) | (hue > 310.0)) & (sat > 0.12) & (mx > 0.12)
    # 2. Terrestrial warm yellow-green grass/moss
    grass = (hue >= 70.0) & (hue < 115.0) & (sat > 0.18) & (mx > 0.12)
    # 3. Red exceeding blue noticeably
    red_bias = (r - b) > (8.0 / 255.0)
    # 4. Warm red/orange highlight pixels
    R_i = rgb[:, :, 0].astype(np.int32)
    G_i = rgb[:, :, 1].astype(np.int32)
    B_i = rgb[:, :, 2].astype(np.int32)
    warm_red = ((R_i - np.maximum(G_i, B_i)) > 8) & (R_i > 40)
    # 5. Pitch-black harsh outline / flat black void check
    pitch_black = (R_i < 6) & (G_i < 6) & (B_i < 6)
    # 6. Thin dark cartoon ink stroke metric (morphological black-hat on luminance)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    k5 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    bhat = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, k5) - gray
    ink = (bhat > 35.0) & (gray < 42.0)

    return {
        "warm_pct": float(warm.mean() * 100.0),
        "grass_pct": float(grass.mean() * 100.0),
        "red_bias_pct": float(red_bias.mean() * 100.0),
        "warm_red_pct": float(warm_red.mean() * 100.0),
        "pitch_black_pct": float(pitch_black.mean() * 100.0),
        "ink_pct": float(ink.mean() * 100.0),
        "max_r_minus_b": float((r - b).max()),
    }


def is_aquatic_pure(purity: Dict[str, float]) -> bool:
    """Return True iff ALL warm, terrestrial grass, red-bias, and warm-red metrics are 0.0000%."""
    return (
        purity["warm_pct"] == 0.0
        and purity["grass_pct"] == 0.0
        and purity["red_bias_pct"] == 0.0
        and purity["warm_red_pct"] == 0.0
    )


def enforce_aquatic_purity(
    img: Image.Image, min_b_minus_r: float = 0.0
) -> Tuple[Image.Image, int]:
    """Silky hue-preserving aquatic purity guard for Ocean HD interiors.

    - Leaves already-pure cool oceanic pixels completely untouched (exact 0-pixel no-op when clean).
    - Smoothly cools any stray warm/brass/amber or terrestrial yellow-green outlier pixels into
      luminous pearl-silver / oceanic turquoise while preserving perceptual luminance.
    - Guarantees R <= max(G, B) and R <= B - min_b_minus_r with gentle luminance redistribution.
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

    # 1. Cool any warm red/orange/yellow/gold/brass/brown pixels into pearl-slate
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

    # 2. Shift any warm terrestrial yellow-green into cool oceanic turquoise
    grass_mask = (hue >= 68.0) & (hue < 118.0) & (sat > 0.16) & (mx > 0.10)
    if np.any(grass_mask):
        gg = g[grass_mask]
        r[grass_mask] = np.minimum(r[grass_mask], gg * 0.72)
        b[grass_mask] = np.maximum(b[grass_mask], gg * 0.94)

    # 3. Clamp R <= max(G, B) and R <= B - min_b_minus_r while conserving luminance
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


def save_ocean_hd_webp_verified(
    img: Image.Image, path: Path
) -> Tuple[int, Image.Image, Dict[str, float], str]:
    """Export 1280x720 true-color HD WebP (quality=93, method=6) and verify 0.0000% purity on RELOAD."""
    # First attempt: exact quality=93, method=6 directly on clean image
    sz, reloaded = save_hd_webp(img, path, quality=WEBP_QUALITY, lossless=False)
    pur = compute_aquatic_purity(np.asarray(reloaded))
    if is_aquatic_pure(pur):
        return sz, reloaded, pur, f"q={WEBP_QUALITY}, method={WEBP_METHOD}"

    # Second attempt: subtle R <= B - 2/255 safety margin against WebP YUV 4:2:0 rounding at q=93
    margined, _ = enforce_aquatic_purity(img, min_b_minus_r=2.0 / 255.0)
    sz, reloaded = save_hd_webp(margined, path, quality=WEBP_QUALITY, lossless=False)
    pur = compute_aquatic_purity(np.asarray(reloaded))
    if is_aquatic_pure(pur):
        return sz, reloaded, pur, f"q={WEBP_QUALITY}, method={WEBP_METHOD}, R<=B-2"

    # Third attempt: q=96 with safety margin
    sz, reloaded = save_hd_webp(margined, path, quality=WEBP_FALLBACK_QUALITY, lossless=False)
    pur = compute_aquatic_purity(np.asarray(reloaded))
    if is_aquatic_pure(pur):
        return sz, reloaded, pur, f"q={WEBP_FALLBACK_QUALITY}, method={WEBP_METHOD}, R<=B-2"

    # Final fallback: lossless exact=True WebP
    sz, reloaded = save_hd_webp(img, path, quality=100, lossless=True)
    pur = compute_aquatic_purity(np.asarray(reloaded))
    if not is_aquatic_pure(pur):
        raise AssertionError(f"Reloaded Ocean WebP failed aquatic purity even when lossless: {path} -> {pur}")
    return sz, reloaded, pur, "lossless exact=True"


def import_raw_masters(raw_map: Dict[str, Path]) -> None:
    """Import raw generated renders into assets/hd_masters/interior_<room>_ocean.webp (lossless)."""
    HD_MASTERS_DIR.mkdir(parents=True, exist_ok=True)
    for key, src_path in raw_map.items():
        src = Path(src_path)
        if not src.exists():
            raise FileNotFoundError(f"Missing raw HD render for {key}: {src}")
        im = Image.open(src).convert("RGB")
        pure_im, clamped = enforce_aquatic_purity(im, min_b_minus_r=0.0)
        pur = compute_aquatic_purity(np.asarray(pure_im))
        if not is_aquatic_pure(pur):
            raise AssertionError(f"HD master failed aquatic purity for {key}: {pur}")
        dst = HD_MASTERS_DIR / f"{key}.webp"
        sz = save_lossless_webp(pure_im, dst)
        print(
            f"  [HD master] {dst.relative_to(REPO_ROOT)}  {pure_im.size[0]}x{pure_im.size[1]}  "
            f"{sz:,} B  clamped={clamped}px  warm={pur['warm_pct']:.4f}%  "
            f"redBias={pur['red_bias_pct']:.4f}%  ink={pur['ink_pct']:.4f}%"
        )


def process_ocean_interior_hd(hd_img: Image.Image) -> Tuple[Image.Image, int]:
    """Crop to exact 16:9 -> Lanczos 1280x720 -> silky hue-preserving aquatic purity guard."""
    cropped = crop_to_16_9(np.asarray(hd_img.convert("RGB")))
    resized = Image.fromarray(cropped, mode="RGB").resize((TARGET_W, TARGET_H), Image.Resampling.LANCZOS)
    pure_img, clamped_px = enforce_aquatic_purity(resized, min_b_minus_r=0.0)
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


def render_hotspot_overlay(img_hd: Image.Image, spec: dict) -> Image.Image:
    """Draw 640x360->1280x720 coordinate grid, hotspot ellipses, anchors, beacons, VFX & worker lanes."""
    base = img_hd.convert("RGBA")
    ov = Image.new("RGBA", base.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)

    grid_font = load_font(14)
    lbl_font = load_font(16)
    small_font = load_font(13)

    # Subtle 80px/60px logical grid (= 160px/120px in 1280x720 HD)
    for lx in range(80, LOGICAL_W, 80):
        x = int(round(lx * SCALE_X))
        od.line([(x, 0), (x, TARGET_H)], fill=(140, 235, 255, 42), width=1)
        od.rectangle([x + 2, 2, x + 42, 20], fill=(4, 18, 28, 175))
        od.text((x + 5, 2), f"{lx}", fill=(165, 243, 252, 230), font=grid_font)
    for ly in range(60, LOGICAL_H, 60):
        y = int(round(ly * SCALE_Y))
        od.line([(0, y), (TARGET_W, y)], fill=(140, 235, 255, 42), width=1)
        od.rectangle([2, y + 2, 42, y + 20], fill=(4, 18, 28, 175))
        od.text((5, y + 2), f"{ly}", fill=(165, 243, 252, 230), font=grid_font)

    # 1. Interactive Hotspot Ellipses, Anchors & Beacons
    for hs in spec["hotspots"]:
        col = hs["color"]
        for cx, cy, rx, ry in hs["areas"]:
            x0 = (cx - rx) * SCALE_X
            y0 = (cy - ry) * SCALE_Y
            x1 = (cx + rx) * SCALE_X
            y1 = (cy + ry) * SCALE_Y
            od.ellipse([x0, y0, x1, y1], fill=(*col, 34), outline=(*col, 235), width=3)
            # Center crosshair
            hcx, hcy = cx * SCALE_X, cy * SCALE_Y
            od.line([(hcx - 10, hcy), (hcx + 10, hcy)], fill=(255, 255, 255, 230), width=2)
            od.line([(hcx, hcy - 10), (hcx, hcy + 10)], fill=(255, 255, 255, 230), width=2)

        ax, ay = hs["anchor"][0] * SCALE_X, hs["anchor"][1] * SCALE_Y
        bx, by = hs["beacon"][0] * SCALE_X, hs["beacon"][1] * SCALE_Y
        od.ellipse([bx - 7, by - 7, bx + 7, by + 7], fill=(165, 243, 252, 220), outline=(4, 24, 38, 255), width=2)

        tag = f"{hs['id']} ({hs['areas'][0][0]},{hs['areas'][0][1]}) · {hs['label']}"
        tw = max(180, len(tag) * 10 + 18)
        tx = int(max(8, min(TARGET_W - tw - 8, ax - tw * 0.5)))
        ty = int(max(24, ay - 26))
        od.rectangle([tx, ty, tx + tw, ty + 24], fill=(4, 20, 32, 215), outline=(*col, 235), width=2)
        od.text((tx + 8, ty + 3), tag, fill=(224, 250, 255, 255), font=lbl_font)

    # 2. Key VFX Anchor Points (mint-emerald diamond pins)
    for vname, vx, vy in spec["vfx_points"]:
        px, py = vx * SCALE_X, vy * SCALE_Y
        od.polygon(
            [(px, py - 7), (px + 7, py), (px, py + 7), (px - 7, py)],
            fill=(52, 211, 153, 215),
            outline=(4, 24, 30, 255),
        )
        od.rectangle([px + 9, py - 9, px + 14 + len(vname) * 7.5, py + 9], fill=(4, 22, 30, 195))
        od.text((px + 12, py - 8), vname, fill=(167, 243, 208, 255), font=small_font)

    # 3. Worker Swim Lanes (ice-violet vectors with start/end dots)
    for wrole, x0, y0, x1, y1 in spec["workers"]:
        sx0, sy0 = x0 * SCALE_X, y0 * SCALE_Y
        sx1, sy1 = x1 * SCALE_X, y1 * SCALE_Y
        od.line([(sx0, sy0), (sx1, sy1)], fill=(196, 181, 253, 225), width=3)
        od.ellipse([sx0 - 5, sy0 - 5, sx0 + 5, sy0 + 5], fill=(233, 213, 255, 240), outline=(24, 16, 48, 255), width=1)
        od.ellipse([sx1 - 5, sy1 - 5, sx1 + 5, sy1 + 5], fill=(139, 92, 246, 240), outline=(255, 255, 255, 240), width=1)
        mx, my = (sx0 + sx1) * 0.5, (sy0 + sy1) * 0.5
        od.rectangle([mx - 28, my - 20, mx + 28, my - 3], fill=(24, 16, 48, 190))
        od.text((mx - 24, my - 19), wrole, fill=(233, 213, 255, 255), font=small_font)

    # Legend bar in bottom-left
    leg_y = TARGET_H - 30
    od.rectangle([8, leg_y, 690, TARGET_H - 6], fill=(4, 18, 28, 210), outline=(56, 189, 248, 180), width=1)
    od.text(
        (16, leg_y + 4),
        "CYAN ELLIPSE = Hotspot Area  |  MINT DIAMOND = Live VFX Anchor  |  VIOLET LINE = Worker Swim Lane (640x360->2x)",
        fill=(186, 248, 255, 255),
        font=small_font,
    )

    return Image.alpha_composite(base, ov).convert("RGB")


def build_qa_sheets(
    reloaded_by_key: Dict[str, Image.Image],
    stats_by_key: Dict[str, dict],
    qa_dir: Path,
) -> Tuple[Path, Path]:
    """Generate l4_ocean_qa.png (2x2 clean HD) and l4_ocean_hotspots_qa.png (2x2 alignment audit)."""
    qa_dir.mkdir(parents=True, exist_ok=True)
    title_font = load_font(24)
    lbl_font = load_font(15)

    cols, rows = 2, 2
    pad = 16
    hdr_h = 58
    bar_h = 34
    cw, ch = TARGET_W, TARGET_H

    sheet_w = pad + cols * (cw + pad)
    sheet_h = hdr_h + pad + rows * (bar_h + ch + pad)

    # --- Sheet 1: l4_ocean_qa.png (2x2 clean 1:1 native 1280x720 HD renders) ---
    qa_clean = Image.new("RGB", (sheet_w, sheet_h), (6, 18, 28))
    draw = ImageDraw.Draw(qa_clean)
    draw.rectangle([0, 0, sheet_w, hdr_h], fill=(10, 30, 44))
    draw.text(
        (pad, 14),
        "Starfire Phase 2 Track P2-D — 4 Outline-Free HD 1280x720 Pure Aquatic L4 Ocean Interiors (0.0000% Warm · 0.0000% Red-Bias)",
        fill=(146, 242, 254),
        font=title_font,
    )

    for idx, spec in enumerate(ROOM_SPECS):
        key = spec["key"]
        st = stats_by_key[key]
        r, c = divmod(idx, cols)
        x0 = pad + c * (cw + pad)
        y0 = hdr_h + pad + r * (bar_h + ch + pad)

        draw.rectangle([x0, y0, x0 + cw - 1, y0 + bar_h - 1], fill=(10, 34, 50))
        kb = st["bytes"] / 1024.0
        txt = (
            f"{key}.webp  |  {spec['title']}  |  {st['size'][0]}x{st['size'][1]}  "
            f"{st['unique_colors']:,}c · {kb:.1f} KB · warm={st['warm_pct']:.4f}% · "
            f"redBias={st['red_bias_pct']:.4f}% · ink={st['ink_pct']:.4f}%"
        )
        draw.text((x0 + 10, y0 + 6), txt, fill=(165, 243, 252), font=lbl_font)
        qa_clean.paste(reloaded_by_key[key], (x0, y0 + bar_h))
        draw.rectangle([x0, y0, x0 + cw - 1, y0 + bar_h + ch - 1], outline=(42, 118, 144), width=2)

    qa_clean_path = qa_dir / "l4_ocean_qa.png"
    qa_clean.save(qa_clean_path)
    print(f"  [QA clean]    {qa_clean_path}  ({qa_clean.size[0]}x{qa_clean.size[1]})")

    # --- Sheet 2: l4_ocean_hotspots_qa.png (2x2 hotspot, VFX & worker alignment verification) ---
    qa_hot = Image.new("RGB", (sheet_w, sheet_h), (6, 18, 28))
    hdraw = ImageDraw.Draw(qa_hot)
    hdraw.rectangle([0, 0, sheet_w, hdr_h], fill=(10, 30, 44))
    hdraw.text(
        (pad, 14),
        "Starfire Phase 2 Track P2-D — 1:1 Hotspot, Live VFX & Worker Swim-Lane Alignment Audit (js/world/layer4_interior.js)",
        fill=(146, 242, 254),
        font=title_font,
    )

    for idx, spec in enumerate(ROOM_SPECS):
        key = spec["key"]
        r, c = divmod(idx, cols)
        x0 = pad + c * (cw + pad)
        y0 = hdr_h + pad + r * (bar_h + ch + pad)

        hdraw.rectangle([x0, y0, x0 + cw - 1, y0 + bar_h - 1], fill=(10, 34, 50))
        hs_summary = "  |  ".join(
            f"{hs['id']}@({hs['areas'][0][0]},{hs['areas'][0][1]})" for hs in spec["hotspots"]
        )
        hdraw.text(
            (x0 + 10, y0 + 6),
            f"{spec['title']}   [{hs_summary}]",
            fill=(186, 248, 255),
            font=lbl_font,
        )
        ov_img = render_hotspot_overlay(reloaded_by_key[key], spec)
        qa_hot.paste(ov_img, (x0, y0 + bar_h))
        hdraw.rectangle([x0, y0, x0 + cw - 1, y0 + bar_h + ch - 1], outline=(42, 118, 144), width=2)

    qa_hot_path = qa_dir / "l4_ocean_hotspots_qa.png"
    qa_hot.save(qa_hot_path)
    print(f"  [QA hotspots] {qa_hot_path}  ({qa_hot.size[0]}x{qa_hot.size[1]})")
    return qa_clean_path, qa_hot_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build 4 Starfire Phase 2 Outline-Free True-Color HD 1280x720 Pure Aquatic L4 Ocean Interiors."
    )
    parser.add_argument(
        "--raw-map",
        type=Path,
        default=None,
        help="Optional JSON mapping interior_<room>_ocean -> raw source image path to archive into assets/hd_masters/.",
    )
    parser.add_argument(
        "--qa-dir",
        type=Path,
        default=None,
        help="Optional directory to output l4_ocean_qa.png and l4_ocean_hotspots_qa.png.",
    )
    args = parser.parse_args()

    if args.raw_map is not None:
        with open(args.raw_map, "r", encoding="utf-8") as f:
            raw_cfg = json.load(f)
        print("Archiving raw HD renders into assets/hd_masters/ (lossless exact=True WebP)...")
        import_raw_masters({k: Path(v) for k, v in raw_cfg.items()})

    print(
        f"Exporting 4 True-Color HD {TARGET_W}x{TARGET_H} Pure Aquatic L4 Ocean Interiors "
        f"(WebP q={WEBP_QUALITY}, method={WEBP_METHOD}, strict 0.0000% warm & red-bias)..."
    )

    reloaded_by_key: Dict[str, Image.Image] = {}
    stats_by_key: Dict[str, dict] = {}

    for spec in ROOM_SPECS:
        key = spec["key"]
        hd_path = HD_MASTERS_DIR / f"{key}.webp"
        if not hd_path.exists():
            raise FileNotFoundError(f"Missing HD master: {hd_path}")

        hd_img = Image.open(hd_path).convert("RGB")
        hd_bytes = hd_path.stat().st_size
        out_img, clamped_px = process_ocean_interior_hd(hd_img)

        out_path = MAPS_DIR / f"{key}.webp"
        out_bytes, reloaded, pur, enc_mode = save_ocean_hd_webp_verified(out_img, out_path)
        arr = np.asarray(reloaded)
        unique_colors = count_unique_colors(arr)
        luma = float((0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]).mean())

        # Hard Phase 2 HD & 100% Pure Aquatic assertions directly on RELOADED WebP
        assert reloaded.size == (TARGET_W, TARGET_H), f"Unexpected size for {key}: {reloaded.size}"
        assert unique_colors >= MIN_HD_UNIQUE_COLORS, (
            f"{key} color count too low for true-color HD ({unique_colors} < {MIN_HD_UNIQUE_COLORS})"
        )
        assert pur["warm_pct"] == 0.0, f"Warm pixel leakage in {key}: {pur}"
        assert pur["grass_pct"] == 0.0, f"Terrestrial grass leakage in {key}: {pur}"
        assert pur["red_bias_pct"] == 0.0, f"Red-bias leakage in {key}: {pur}"
        assert pur["warm_red_pct"] == 0.0, f"Warm-red leakage in {key}: {pur}"

        reloaded_by_key[key] = reloaded
        stats_by_key[key] = {
            **pur,
            "size": reloaded.size,
            "unique_colors": unique_colors,
            "bytes": out_bytes,
            "hd_master_size": hd_img.size,
            "hd_master_bytes": hd_bytes,
            "clamped_px": clamped_px,
            "enc_mode": enc_mode,
            "mean_luma": luma,
        }

        print(
            f"  [OK] {str(out_path.relative_to(REPO_ROOT)):40s}  {TARGET_W}x{TARGET_H}  "
            f"{unique_colors:7,d} colors  {out_bytes:7,d} B ({out_bytes/1024:.1f} KB)  "
            f"[{enc_mode}]  warm={pur['warm_pct']:.4f}%  grass={pur['grass_pct']:.4f}%  "
            f"redBias={pur['red_bias_pct']:.4f}%  max(R-B)={pur['max_r_minus_b']:+.4f}  "
            f"ink={pur['ink_pct']:.4f}%  blk={pur['pitch_black_pct']:.4f}%"
        )

    if args.qa_dir is not None:
        build_qa_sheets(reloaded_by_key, stats_by_key, args.qa_dir)

    print("ALL 4 Phase 2 True-Color HD 1280x720 Pure Aquatic L4 Ocean Interiors built & verified!")


if __name__ == "__main__":
    main()
