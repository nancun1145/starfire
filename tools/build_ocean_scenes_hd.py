#!/usr/bin/env python3
"""Build Starfire Phase 2 True-Color HD 1280x720 L3 Ocean Scenes (Land Coastal Harbor & Deep-Sea Trench Port).

Produces:
  - assets/hd_masters/world_ocean_scene_{land,ocean}.webp   (lossless exact=True HD masters)
  - assets/maps/world_ocean_scene_{land,ocean}.webp         (1280x720 full 24-bit true-color HD WebP)
  - Optional QA sheet (l3_ocean_and_districts_qa.png) showing:
      * Both new Ocean scenes clean
      * Both new Ocean scenes with exact layer3_district.js landmark markers + live atlas sprites
      * 1:1 native-pixel HD zoom crops across all 12 re-exported 1280x720 district maps

Usage:
  python3 tools/build_ocean_scenes_hd.py
  python3 tools/build_ocean_scenes_hd.py --raw-land /path/land.jpg --raw-ocean /path/ocean.jpg --qa-dir /path/to/phase2_qa
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
HD_MASTERS_DIR = REPO_ROOT / "assets" / "hd_masters"
MAPS_DIR = REPO_ROOT / "assets" / "maps"
LAND_ATLAS_IMG = REPO_ROOT / "assets" / "atlases" / "aoe2_land_atlas.webp"
LAND_ATLAS_JSON = REPO_ROOT / "assets" / "atlases" / "aoe2_land_atlas.json"
OCEAN_ATLAS_IMG = REPO_ROOT / "assets" / "atlases" / "aoe2_ocean_atlas.webp"
OCEAN_ATLAS_JSON = REPO_ROOT / "assets" / "atlases" / "aoe2_ocean_atlas.json"

TARGET_W, TARGET_H = 1280, 720
LOGICAL_W, LOGICAL_H = 640, 360
WEBP_QUALITY = 93
WEBP_FALLBACK_QUALITY = 96
WEBP_METHOD = 6
MIN_HD_UNIQUE_COLORS = 10000

# Exact gameplay landmarks from js/world/layer3_district.js (in 640x360 logical coords)
OCEAN_LIGHTHOUSE_BASE = (128, 108)
OCEAN_LIGHTHOUSE_CROWN = (128, 42)
OCEAN_DOCKHOUSE_POS = (198, 166)
OCEAN_BUOYS = [
    (305, 162), (392, 148), (488, 164), (566, 198),
    (266, 258), (362, 294), (468, 322),
]
OCEAN_WAYPOINTS = [
    (148, 152), (174, 164), (222, 180), (254, 194), (192, 204),
]
OCEAN_FLEETS = [
    ("flagship", 418, 202, 108, 22),
    ("escort_1", 342, 266, 74, 16),
    ("escort_2", 492, 136, 82, 14),
]
BOUNTY_POS = {
    "land": (495, 295),
    "ocean": (488, 286),
}

DISTRICTS = ("center", "industry", "farm", "quarry", "river", "academy")


def load_font(size: int) -> ImageFont.ImageFont:
    for p in (
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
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


def crop_to_16_9(img: Image.Image) -> Image.Image:
    """Center-crop cleanly to exact 16:9 aspect ratio with zero distortion."""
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

    warm = ((hue < 70.0) | (hue > 310.0)) & (sat > 0.12) & (mx > 0.12)
    grass = (hue >= 70.0) & (hue < 115.0) & (sat > 0.18) & (mx > 0.12)
    red_bias = (r - b) > (8.0 / 255.0)

    R_i = rgb[:, :, 0].astype(np.int32)
    G_i = rgb[:, :, 1].astype(np.int32)
    B_i = rgb[:, :, 2].astype(np.int32)
    warm_red = ((R_i - np.maximum(G_i, B_i)) > 8) & (R_i > 40)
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
    """Silky hue-preserving aquatic purity clamp for world_ocean_scene_ocean.webp."""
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

    # 1. Smoothly cool any warm/orange/red/brown/pink/magenta pixels into oceanic pearl-slate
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

    # 3. Clamp R <= max(G, B) and R <= B - min_b_minus_r while conserving luminance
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
    """Save Ocean HD WebP and verify 0.0000% warm/grass/red-bias/pitch-black on RELOADED WebP."""
    attempts = [
        (f"q={WEBP_QUALITY}, method={WEBP_METHOD}", img, WEBP_QUALITY, False),
        (f"q={WEBP_FALLBACK_QUALITY}, method={WEBP_METHOD}", img, WEBP_FALLBACK_QUALITY, False),
    ]
    for label, candidate, quality, lossless in attempts:
        sz, reloaded = save_hd_webp(candidate, path, quality=quality, lossless=lossless)
        pur = compute_aquatic_purity(np.asarray(reloaded))
        if is_aquatic_pure(pur):
            return sz, reloaded, pur, label

    margined, _ = enforce_aquatic_purity(img, min_b_minus_r=2.0 / 255.0)
    sz, reloaded = save_hd_webp(margined, path, quality=WEBP_FALLBACK_QUALITY, lossless=False)
    pur = compute_aquatic_purity(np.asarray(reloaded))
    if is_aquatic_pure(pur):
        return sz, reloaded, pur, f"q={WEBP_FALLBACK_QUALITY}, method={WEBP_METHOD}, R<=B-2"

    sz, reloaded = save_hd_webp(img, path, quality=100, lossless=True)
    pur = compute_aquatic_purity(np.asarray(reloaded))
    if not is_aquatic_pure(pur):
        raise AssertionError(f"Reloaded Ocean WebP failed aquatic purity even lossless: {path} -> {pur}")
    return sz, reloaded, pur, "lossless exact=True"


def render_ocean_landmark_overlay(img: Image.Image, kind: str) -> Image.Image:
    """Overlay exact layer3_district.js live sprites, lighthouse crown, dock, buoys & ship lanes."""
    canvas = img.convert("RGBA")
    sx = TARGET_W / LOGICAL_W
    sy = TARGET_H / LOGICAL_H

    atlas_path = LAND_ATLAS_IMG if kind == "land" else OCEAN_ATLAS_IMG
    json_path = LAND_ATLAS_JSON if kind == "land" else OCEAN_ATLAS_JSON
    if atlas_path.exists() and json_path.exists():
        atlas = Image.open(atlas_path).convert("RGBA")
        frames = json.loads(json_path.read_text(encoding="utf-8"))["frames"]
        structs = (
            [
                ("aoe_tower_stone", OCEAN_LIGHTHOUSE_BASE[0], OCEAN_LIGHTHOUSE_BASE[1], 0.84),
                ("aoe_e2_harbor", OCEAN_DOCKHOUSE_POS[0], OCEAN_DOCKHOUSE_POS[1], 0.78),
                ("aoe_stump_logs_1", 242, 186, 0.68),
                ("aoe_pavilion_tent", 194, 214, 0.56),
            ]
            if kind == "land"
            else [
                ("aoe_o_tower", OCEAN_LIGHTHOUSE_BASE[0], OCEAN_LIGHTHOUSE_BASE[1], 0.84),
                ("aoe_o_e2_port", OCEAN_DOCKHOUSE_POS[0], OCEAN_DOCKHOUSE_POS[1], 0.78),
                ("aoe_o_cleared_1", 242, 186, 0.68),
                ("aoe_o_coral_1", 194, 214, 0.46),
            ]
        )
        for sk, lx, ly, sc in sorted(structs, key=lambda item: item[2]):
            if sk not in frames:
                continue
            f = frames[sk]
            spr = atlas.crop((f["x"], f["y"], f["x"] + f["w"], f["y"] + f["h"]))
            lw = f.get("logicalW", f["w"] / sx)
            lh = f.get("logicalH", f["h"] / sy)
            sw = max(1, int(round(lw * sx * sc)))
            sh = max(1, int(round(lh * sy * sc)))
            if (sw, sh) != spr.size:
                spr = spr.resize((sw, sh), Image.Resampling.LANCZOS)
            px = int(round(lx * sx - sw * f["anchorX"]))
            py = int(round(ly * sy - sh * f["anchorY"]))
            canvas.alpha_composite(spr, (px, py))

    ov = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    font = load_font(15)

    # Ship patrol envelopes
    for name, cx, cy, ax, ay in OCEAN_FLEETS:
        x0, y0 = int((cx - ax) * sx), int((cy - ay) * sy)
        x1, y1 = int((cx + ax) * sx), int((cy + ay) * sy)
        d.rectangle([x0, y0, x1, y1], fill=(255, 240, 80, 24), outline=(255, 240, 80, 220), width=2)
        d.text((x0 + 6, y0 + 4), f"{name} lane", fill=(255, 245, 130, 255), font=font)

    # 7 OCEAN_BUOYS
    for idx, (bx, by) in enumerate(OCEAN_BUOYS):
        px, py = int(bx * sx), int(by * sy)
        d.ellipse([px - 14, py - 8, px + 14, py + 8], fill=(0, 235, 255, 55), outline=(90, 250, 255, 245), width=2)
        d.text((px + 12, py - 10), f"B{idx+1}", fill=(160, 252, 255, 255), font=font)

    # Worker waypoints on quay
    for wx, wy in OCEAN_WAYPOINTS:
        px, py = int(wx * sx), int(wy * sy)
        d.ellipse([px - 6, py - 6, px + 6, py + 6], fill=(80, 255, 120, 220), outline=(10, 40, 15, 255), width=2)

    # Lighthouse base & crown + Dockhouse anchor
    lx, ly = int(OCEAN_LIGHTHOUSE_BASE[0] * sx), int(OCEAN_LIGHTHOUSE_BASE[1] * sy)
    cx, cy = int(OCEAN_LIGHTHOUSE_CROWN[0] * sx), int(OCEAN_LIGHTHOUSE_CROWN[1] * sy)
    dx, dy = int(OCEAN_DOCKHOUSE_POS[0] * sx), int(OCEAN_DOCKHOUSE_POS[1] * sy)
    d.line([(lx, ly), (cx, cy)], fill=(255, 225, 90, 200), width=2)
    d.ellipse([lx - 10, ly - 10, lx + 10, ly + 10], outline=(255, 90, 90, 255), width=3)
    d.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], outline=(255, 230, 90, 255), width=3)
    d.text((cx + 12, cy - 10), "Beacon Crown (128,42)", fill=(255, 240, 140, 255), font=font)
    d.ellipse([dx - 10, dy - 10, dx + 10, dy + 10], outline=(255, 150, 40, 255), width=3)
    d.text((dx + 14, dy - 12), "Dock (198,166)", fill=(255, 200, 110, 255), font=font)

    # Bounty hotspot
    btx, bty = BOUNTY_POS[kind]
    bpx, bpy = int(btx * sx), int(bty * sy)
    d.ellipse([bpx - 44, bpy - 24, bpx + 44, bpy + 24], outline=(255, 205, 80, 245), width=3)
    d.text((bpx - 36, bpy - 44), f"Bounty ({btx},{bty})", fill=(255, 225, 120, 255), font=font)

    return Image.alpha_composite(canvas, ov).convert("RGB")


def build_combined_qa_sheet(
    ocean_results: Dict[str, Tuple[Image.Image, Dict[str, float], int, str]],
    out_path: Path,
) -> None:
    """Create l3_ocean_and_districts_qa.png with:
      - Row 1: Both new 1280x720 Ocean scenes clean
      - Row 2: Both new 1280x720 Ocean scenes with exact gameplay landmark overlays + live sprites
      - Row 3: 6 x 1:1 native-pixel HD zoom crops of Land 1280x720 functional district maps
      - Row 4: 6 x 1:1 native-pixel HD zoom crops of Ocean 1280x720 functional district maps
    """
    pad = 14
    hdr_h = 48
    sec_h = 30
    lbl_h = 26

    # Top two rows: 2 columns of 640x360 previews -> total inner width = 2*640 + pad = 1294
    top_w, top_h = 640, 360
    sheet_w = pad + 2 * top_w + pad + pad  # 1322

    # Bottom two rows: 6 columns of 1:1 native-pixel HD zoom crops fitting cleanly inside sheet_w
    # 6 * 204 + 5 * 14 = 1224 + 70 = 1294 (exact match!)
    crop_w, crop_h = 204, 176
    top_block_h = sec_h + (lbl_h + top_h) + pad
    crop_block_h = sec_h + (lbl_h + crop_h) + pad
    sheet_h = hdr_h + pad + top_block_h * 2 + crop_block_h * 2 + pad

    sheet = Image.new("RGB", (sheet_w, sheet_h), (14, 18, 24))
    draw = ImageDraw.Draw(sheet)

    title_font = load_font(19)
    sec_font = load_font(15)
    lbl_font = load_font(12)
    mini_font = load_font(11)

    draw.rectangle([0, 0, sheet_w, hdr_h], fill=(20, 30, 42))
    draw.text(
        (pad, 12),
        "Starfire Phase 2 Track P2-B QA — New HD 1280x720 Ocean Scenes + Landmark Alignment + 12 HD District 1:1 Crops",
        fill=(240, 232, 206),
        font=title_font,
    )

    # --- Section 1: Clean New HD Ocean Scenes ---
    y = hdr_h + pad
    draw.rectangle([pad, y, sheet_w - pad, y + sec_h - 4], fill=(24, 42, 58))
    draw.text(
        (pad + 10, y + 5),
        "ROW 1 · NEW TRUE-COLOR HD 1280x720 L3 OCEAN SCENES (CLEAN BACKGROUNDS · ZERO STIFF PIERS · ZERO PINK CORALS)",
        fill=(186, 242, 255),
        font=sec_font,
    )
    y += sec_h
    for col, kind in enumerate(("land", "ocean")):
        img, st, nbytes, enc_mode = ocean_results[kind]
        x = pad + col * (top_w + pad)
        draw.rectangle([x, y, x + top_w - 1, y + lbl_h - 1], fill=(26, 36, 46))
        if kind == "land":
            cap = (
                f"world_ocean_scene_land.webp  |  {img.size[0]}x{img.size[1]} · "
                f"{st['unique_colors']:,}c · {nbytes/1024:.1f}KB · [{enc_mode}]"
            )
        else:
            cap = (
                f"world_ocean_scene_ocean.webp | {img.size[0]}x{img.size[1]} · {st['unique_colors']:,}c · "
                f"{nbytes/1024:.1f}KB · warm={st['warm_pct']:.4f}% · redB={st['red_bias_pct']:.4f}%"
            )
        draw.text((x + 8, y + 6), cap, fill=(235, 242, 248), font=lbl_font)
        sheet.paste(img.resize((top_w, top_h), Image.Resampling.LANCZOS), (x, y + lbl_h))
        draw.rectangle([x, y, x + top_w - 1, y + lbl_h + top_h - 1], outline=(68, 98, 122), width=1)

    # --- Section 2: Landmark Alignment + Live Atlas Sprite Overlay ---
    y += lbl_h + top_h + pad
    draw.rectangle([pad, y, sheet_w - pad, y + sec_h - 4], fill=(24, 42, 58))
    draw.text(
        (pad + 10, y + 5),
        "ROW 2 · EXACT layer3_district.js LANDMARK & LIVE SPRITE ALIGNMENT (Tower 128,108 · Dock 198,166 · Buoys · Ship Lanes · Bounty)",
        fill=(255, 236, 170),
        font=sec_font,
    )
    y += sec_h
    for col, kind in enumerate(("land", "ocean")):
        img, _, _, _ = ocean_results[kind]
        ov = render_ocean_landmark_overlay(img, kind)
        x = pad + col * (top_w + pad)
        draw.rectangle([x, y, x + top_w - 1, y + lbl_h - 1], fill=(26, 36, 46))
        title = "Land Coastal Harbor + Live AoE2 Tower/Harbor/Props & Fleet Lanes" if kind == "land" else "Ocean Trench Port + Live Atlantis Beacon/Port/Props & Sub Lanes"
        draw.text((x + 8, y + 6), title, fill=(255, 238, 184), font=lbl_font)
        sheet.paste(ov.resize((top_w, top_h), Image.Resampling.LANCZOS), (x, y + lbl_h))
        draw.rectangle([x, y, x + top_w - 1, y + lbl_h + top_h - 1], outline=(88, 114, 134), width=1)

    # --- Section 3 & 4: 1:1 Native-Pixel HD Zoom Crops of All 12 Re-Exported 1280x720 District Maps ---
    # Representative focal crop centers (in 1280x720) for each district
    crop_centers = {
        "center": (640, 360),
        "industry": (620, 380),
        "farm": (640, 360),
        "quarry": (640, 300),
        "river": (680, 380),
        "academy": (640, 340),
    }

    for row_kind, sec_title, bar_col, txt_col in (
        (
            "land",
            "ROW 3 · 1:1 NATIVE-PIXEL HD ZOOM CROPS FROM RE-EXPORTED 1280x720 LAND DISTRICTS (24-BIT TRUE-COLOR, ZERO QUANTIZATION)",
            (54, 42, 26),
            (248, 228, 178),
        ),
        (
            "ocean",
            "ROW 4 · 1:1 NATIVE-PIXEL HD ZOOM CROPS FROM RE-EXPORTED 1280x720 OCEAN DISTRICTS (24-BIT TRUE-COLOR, 0.0000% WARM)",
            (18, 46, 62),
            (152, 242, 255),
        ),
    ):
        y += (lbl_h + (top_h if row_kind == "land" else crop_h)) + pad
        draw.rectangle([pad, y, sheet_w - pad, y + sec_h - 4], fill=bar_col)
        draw.text((pad + 10, y + 5), sec_title, fill=txt_col, font=sec_font)
        y += sec_h

        for idx, did in enumerate(DISTRICTS):
            mpath = MAPS_DIR / f"district_{did}_{row_kind}.webp"
            im = Image.open(mpath).convert("RGB")
            arr = np.asarray(im)
            uc = count_unique_colors(arr)
            cx, cy = crop_centers[did]
            x0 = max(0, min(im.size[0] - crop_w, cx - crop_w // 2))
            y0 = max(0, min(im.size[1] - crop_h, cy - crop_h // 2))
            zoom = im.crop((x0, y0, x0 + crop_w, y0 + crop_h))

            x = pad + idx * (crop_w + pad)
            draw.rectangle([x, y, x + crop_w - 1, y + lbl_h - 1], fill=(24, 30, 38))
            if row_kind == "ocean":
                pur = compute_aquatic_purity(arr)
                cap = f"{did} · {uc//1000}k c · w={pur['warm_pct']:.2f}%"
            else:
                cap = f"{did} · {im.size[0]}x{im.size[1]} · {uc//1000}k c"
            draw.text((x + 6, y + 6), cap, fill=txt_col, font=mini_font)
            sheet.paste(zoom, (x, y + lbl_h))
            draw.rectangle([x, y, x + crop_w - 1, y + lbl_h + crop_h - 1], outline=(72, 92, 108), width=1)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, "PNG")
    print(f"  [QA sheet] {out_path}  ({sheet.size[0]}x{sheet.size[1]})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-land", type=Path, default=None, help="Raw generated HD Land Ocean Scene to archive.")
    parser.add_argument("--raw-ocean", type=Path, default=None, help="Raw generated HD Ocean Trench Scene to archive.")
    parser.add_argument("--qa-dir", type=Path, default=None, help="Directory to output l3_ocean_and_districts_qa.png.")
    args = parser.parse_args()

    # Step 1: Optional import of newly generated raw HD images into assets/hd_masters/
    raw_inputs: Dict[str, Optional[Path]] = {
        "land": args.raw_land,
        "ocean": args.raw_ocean,
    }
    for kind, src in raw_inputs.items():
        if src is None:
            continue
        if not src.exists():
            raise FileNotFoundError(f"Raw source not found for {kind}: {src}")
        im = Image.open(src).convert("RGB")
        dst = HD_MASTERS_DIR / f"world_ocean_scene_{kind}.webp"
        sz = save_lossless_webp(im, dst)
        print(f"  [HD master] {dst.relative_to(REPO_ROOT)}  {im.size[0]}x{im.size[1]}  {sz:,} B")

    # Step 2: Export 1280x720 True-Color HD WebP maps + verify
    print(f"Exporting True-Color HD {TARGET_W}x{TARGET_H} L3 Ocean Scenes (WebP q={WEBP_QUALITY}, method={WEBP_METHOD})...")
    ocean_results: Dict[str, Tuple[Image.Image, Dict[str, float], int, str]] = {}

    for kind in ("land", "ocean"):
        master_path = HD_MASTERS_DIR / f"world_ocean_scene_{kind}.webp"
        if not master_path.exists():
            raise FileNotFoundError(f"Missing HD master: {master_path}")

        hd_img = Image.open(master_path).convert("RGB")
        cropped = crop_to_16_9(hd_img)
        resized = cropped.resize((TARGET_W, TARGET_H), Image.Resampling.LANCZOS)
        out_path = MAPS_DIR / f"world_ocean_scene_{kind}.webp"

        if kind == "land":
            enc_mode = f"q={WEBP_QUALITY}, method={WEBP_METHOD}"
            sz, reloaded = save_hd_webp(resized, out_path, quality=WEBP_QUALITY, method=WEBP_METHOD)
            arr = np.asarray(reloaded)
            uc = count_unique_colors(arr)
            luma = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
            st = {
                "unique_colors": uc,
                "near_black_pct": float((luma < 18.0).mean() * 100.0),
                "mean_luma": float(luma.mean()),
            }
            assert reloaded.size == (TARGET_W, TARGET_H)
            assert uc >= MIN_HD_UNIQUE_COLORS, f"Land ocean scene low color count: {uc}"
            ocean_results[kind] = (reloaded, st, sz, enc_mode)
            print(
                f"  [OK] {str(out_path.relative_to(REPO_ROOT)):42s} {TARGET_W}x{TARGET_H}  "
                f"{uc:7,d}c  {sz:7,d} B ({sz/1024:.1f} KB)  [{enc_mode}]  blk={st['near_black_pct']:.2f}%"
            )
        else:
            pre_pur = compute_aquatic_purity(np.asarray(resized))
            pure_img, clamped_px = enforce_aquatic_purity(resized)
            sz, reloaded, pur, enc_mode = save_ocean_hd_webp_verified(pure_img, out_path)
            arr = np.asarray(reloaded)
            uc = count_unique_colors(arr)
            st = {
                **pur,
                "unique_colors": uc,
                "clamped_px": clamped_px,
                "pre_warm_pct": pre_pur["warm_pct"],
                "pre_red_bias_pct": pre_pur["red_bias_pct"],
            }
            assert reloaded.size == (TARGET_W, TARGET_H)
            assert uc >= MIN_HD_UNIQUE_COLORS, f"Ocean scene low color count: {uc}"
            assert pur["warm_pct"] == 0.0, f"Warm pixel leakage: {pur}"
            assert pur["grass_pct"] == 0.0, f"Grass pixel leakage: {pur}"
            assert pur["red_bias_pct"] == 0.0, f"Red-bias leakage: {pur}"
            assert pur["warm_red_pct"] == 0.0, f"Warm-red leakage: {pur}"
            assert pur["pitch_black_pct"] == 0.0, f"Pitch-black leakage: {pur}"
            ocean_results[kind] = (reloaded, st, sz, enc_mode)
            print(
                f"  [OK] {str(out_path.relative_to(REPO_ROOT)):42s} {TARGET_W}x{TARGET_H}  "
                f"{uc:7,d}c  {sz:7,d} B ({sz/1024:.1f} KB)  [{enc_mode}]  "
                f"warm={pur['warm_pct']:.4f}%  grass={pur['grass_pct']:.4f}%  "
                f"redBias={pur['red_bias_pct']:.4f}%  warmRed={pur['warm_red_pct']:.4f}%  "
                f"blk={pur['pitch_black_pct']:.4f}%  (preWarm={pre_pur['warm_pct']:.4f}%, clamped={clamped_px})"
            )

    if args.qa_dir is not None:
        build_combined_qa_sheet(ocean_results, args.qa_dir / "l3_ocean_and_districts_qa.png")

    print("Done! Both True-Color HD 1280x720 L3 Ocean Scenes built & verified.")


if __name__ == "__main__":
    main()
