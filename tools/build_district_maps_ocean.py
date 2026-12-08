#!/usr/bin/env python3
"""Build Starfire Wave 1C — 6 Bespoke Option-A AoE2:DE Pure Aquatic Layer 3 District Ground Terrains.

Produces 6 empty close-up 640x360 lossless exact=True WebP Ocean district maps + HD master archives:
  - assets/hd_masters/district_{center,industry,farm,quarry,river,academy}_ocean.webp
  - assets/maps/district_{center,industry,farm,quarry,river,academy}_ocean.webp

Option-A Pure Aquatic Pipeline (ZERO black outlines, 0.00% warm/orange/brown/grass/fire leakage):
  1. Load full-resolution 16:9 HD master from assets/hd_masters/district_<id>_ocean.webp
     (or optionally import raw generated images via --import-dir).
  2. Exact 16:9 center-crop (preserves true 2:1 isometric geometry) + crisp Lanczos 640x360 resize.
  3. Gentle oceanic-slate dark-crevice lift (guarantees ZERO pitch-black comic ink outlines while
     keeping deep sapphire-cobalt trench & basalt relief crisp) + subtle highlight-biased
     micro-crispness matching Layer 2 Capital & Layer 4 Interiors.
  4. 144-color FASTOCTREE adaptive quantization (dither=NONE) for crisp Option-A micro-pixel finish.
  5. Automated 100% Pure Aquatic Purity Gate — hard assertions guaranteeing:
       - 0.0000% warm (red/orange/yellow/brown/tan/gold) pixels
       - 0.0000% terrestrial yellow-green grass pixels
       - 0.0000% red-over-blue bias pixels (R - B > 8)
       - 0.0000% warm orange/red pixels ((R - max(G, B)) > 8 and R > 40)
       - 0.0000% pitch-black outline pixels (R < 8 & G < 8 & B < 8)
       - <= 144 unique colors & exact 640x360 dimensions
  6. Save lossless exact=True WebP with bit-exact round-trip verification.
  7. Generate QA verification sheets:
       - district_ocean_qa.png: 2x3 native 640x360 clean maps + 2x3 live sprite compositing
         with real assets/atlases/aoe2_ocean_atlas.webp buildings, wonders & props!
       - district_ocean_zones_qa.png: 2x3 coordinate grid & layout-zone alignment audit.

Usage:
  python3 tools/build_district_maps_ocean.py
  python3 tools/build_district_maps_ocean.py --qa-dir /path/to/scratch/v9_polish
  python3 tools/build_district_maps_ocean.py --raw-map raw_sources.json --qa-dir /path/to/scratch/v9_polish
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
HD_MASTERS_DIR = REPO_ROOT / "assets" / "hd_masters"
MAPS_DIR = REPO_ROOT / "assets" / "maps"
ATLAS_WEBP = REPO_ROOT / "assets" / "atlases" / "aoe2_ocean_atlas.webp"
ATLAS_JSON = REPO_ROOT / "assets" / "atlases" / "aoe2_ocean_atlas.json"

TARGET_W, TARGET_H = 640, 360
PALETTE_COLORS = 144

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
            # 3 Ocean Wonders along north raised aquamarine terrace
            ("aoe_o_wonder_1", 252, 82, 0.56),
            ("aoe_o_wonder_3", 320, 86, 0.58),
            ("aoe_o_wonder_2", 388, 82, 0.56),
            # Plaza & civic ring around circular basalt/pearl mosaic plaza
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


def save_lossless_webp(img: Image.Image, path: Path) -> int:
    """Save RGB image as lossless exact=True WebP and verify bit-exact round-trip."""
    rgb = img.convert("RGB")
    path.parent.mkdir(parents=True, exist_ok=True)
    rgb.save(path, "WEBP", lossless=True, exact=True, quality=100, method=6)
    reloaded = Image.open(path).convert("RGB")
    if not np.array_equal(np.asarray(rgb), np.asarray(reloaded)):
        raise AssertionError(f"Lossless exact=True WebP round-trip mismatch: {path}")
    return path.stat().st_size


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
    """Center-crop HD master to exact 16:9 aspect ratio before 640x360 resize."""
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


def soften_dark_crevices_ocean(rgb_u8: np.ndarray, strength: float = 0.24) -> np.ndarray:
    """Gently lift any narrow pitch-black 1-2px crevice strokes into deep oceanic slate
    so final 640x360 Option-A micro-pixel terrains have ZERO harsh black outlines."""
    rgb_f = rgb_u8.astype(np.float32)
    gray = cv2.cvtColor(rgb_u8, cv2.COLOR_RGB2GRAY).astype(np.float32)

    k3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    closed_rgb = cv2.morphologyEx(rgb_u8, cv2.MORPH_CLOSE, k3).astype(np.float32)
    closed_gray = cv2.cvtColor(closed_rgb.astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)

    bhat = np.clip(closed_gray - gray, 0.0, 255.0)
    dark_w = np.clip((52.0 - gray) / 38.0, 0.0, 1.0)
    thin_w = np.clip((bhat - 14.0) / 42.0, 0.0, 1.0)
    w = (dark_w * thin_w * float(strength))[:, :, None]

    slate_floor = np.array([12.0, 32.0, 48.0], dtype=np.float32)
    crevice_rgb = np.maximum(closed_rgb * 0.56, slate_floor[None, None, :])
    out = rgb_f * (1.0 - w) + crevice_rgb * w

    # Ensure zero pitch-black pixels anywhere (preserve deep oceanic shadow tone)
    min_floor = np.array([6.0, 18.0, 30.0], dtype=np.float32)
    out = np.maximum(out, min_floor[None, None, :])
    return np.clip(np.round(out), 0, 255).astype(np.uint8)


def apply_highlight_micro_crispness(rgb_u8: np.ndarray, amount: float = 0.18) -> np.ndarray:
    """Subtle highlight-biased luminance micro-sharpening matching Option-A AoE2:DE crispness
    (sharpens sunlit stone bevels & caustic ripples without creating dark outlines)."""
    bgr = cv2.cvtColor(rgb_u8, cv2.COLOR_RGB2BGR)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    lum = lab[:, :, 0]
    blur = cv2.GaussianBlur(lum, (0, 0), sigmaX=0.80, sigmaY=0.80)
    detail = lum - blur
    pos = np.maximum(detail, 0.0) * (amount * 1.15)
    neg = np.minimum(detail, 0.0) * (amount * 0.50)
    lab[:, :, 0] = np.clip(lum + pos + neg, 0.0, 255.0)
    out_bgr = cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2BGR)
    return cv2.cvtColor(out_bgr, cv2.COLOR_BGR2RGB)


def compute_aquatic_purity(rgb: np.ndarray) -> Dict[str, float]:
    """Strict 100% pure aquatic audit across warm/orange/red/brown/grass/black metrics."""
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


def process_district_option_a(hd_img: Image.Image) -> Tuple[Image.Image, Dict[str, float]]:
    """Run Option-A micro-pixel pipeline: 16:9 crop -> Lanczos 640x360 -> 144c FASTOCTREE."""
    cropped = crop_to_16_9(np.asarray(hd_img.convert("RGB")))

    # 1. Crisp Lanczos resize to exact 640x360 native Layer 3 canvas
    resized = np.asarray(
        Image.fromarray(cropped, mode="RGB").resize((TARGET_W, TARGET_H), Image.Resampling.LANCZOS)
    )

    # 2. Gentle oceanic-slate lift on narrow dark crevices (ZERO harsh black outlines)
    soft = soften_dark_crevices_ocean(resized, strength=0.22)

    # 3. Subtle highlight-biased micro-crispness (AoE2:DE painterly stonework pop)
    crisp = apply_highlight_micro_crispness(soft, amount=0.18)

    # 4. Option-A 144-color FASTOCTREE adaptive quantization (NO harsh dither, ZERO outlines!)
    quant_img = (
        Image.fromarray(crisp, mode="RGB")
        .quantize(
            colors=PALETTE_COLORS,
            method=Image.Quantize.FASTOCTREE,
            dither=Image.Dither.NONE,
        )
        .convert("RGB")
    )

    arr = np.asarray(quant_img)
    unique_colors = int(len(np.unique(arr.reshape(-1, 3), axis=0)))
    purity = compute_aquatic_purity(arr)
    luma = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]

    stats = {
        **purity,
        "unique_colors": unique_colors,
        "mean_luma": float(luma.mean()),
    }
    return quant_img, stats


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
    """Composite real aoe2_ocean_atlas.webp sprites with soft oceanic contact shadow onto bg."""
    canvas = bg_img.convert("RGBA")
    frames = atlas_meta["frames"]

    # Sort back-to-front by anchor Y (2:1 isometric painter's order)
    for key, ax, ay, scale in sorted(placements, key=lambda item: item[2]):
        f = frames[key]
        crop = atlas_img.crop((f["x"], f["y"], f["x"] + f["w"], f["y"] + f["h"]))
        nw = max(1, int(round(f["w"] * scale)))
        nh = max(1, int(round(f["h"] * scale)))
        if (nw, nh) != crop.size:
            crop = crop.resize((nw, nh), Image.Resampling.LANCZOS)

        px = int(round(ax - nw * f.get("anchorX", 0.5)))
        py = int(round(ay - nh * f.get("anchorY", 0.85)))

        # Subtle cool deep-teal ground contact AO shadow directly under sprite footprint
        sh_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        sdraw = ImageDraw.Draw(sh_layer)
        rx = max(6, int(nw * 0.38))
        ry = max(3, int(nw * 0.14))
        sdraw.ellipse([ax - rx, ay - ry, ax + rx, ay + ry], fill=(4, 20, 34, 88))
        canvas = Image.alpha_composite(canvas, sh_layer)
        canvas.alpha_composite(crop, dest=(px, py))

    return canvas.convert("RGB")


def render_zone_overlay(bg_img: Image.Image, spec: dict) -> Image.Image:
    """Render 80px coordinate grid + target layout zone boxes onto district map for visual audit."""
    im = bg_img.convert("RGBA")
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    font = load_font(11)

    for x in range(0, TARGET_W, 80):
        od.line([(x, 0), (x, TARGET_H)], fill=(255, 250, 150, 75), width=1)
        od.rectangle([x + 1, 1, x + 28, 14], fill=(0, 0, 0, 175))
        od.text((x + 3, 1), str(x), fill=(255, 250, 160, 255), font=font)
    for y in range(0, TARGET_H, 60):
        od.line([(0, y), (TARGET_W, y)], fill=(255, 250, 150, 75), width=1)
        od.rectangle([1, y + 1, 28, y + 14], fill=(0, 0, 0, 175))
        od.text((3, y + 1), str(y), fill=(255, 250, 160, 255), font=font)

    for label, (x0, y0, x1, y1), col in spec["zones"]:
        od.rectangle([x0, y0, x1, y1], fill=(*col, 32), outline=(*col, 225), width=2)
        tw = max(72, len(label) * 7 + 8)
        od.rectangle([x0 + 3, y0 + 3, x0 + 3 + tw, y0 + 18], fill=(4, 18, 28, 210))
        od.text((x0 + 6, y0 + 4), label, fill=(*col, 255), font=font)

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
    lbl_font = load_font(13)

    cols = 3
    rows_per_sec = 2
    pad = 12
    bar_h = 26
    hdr_h = 46
    sec_h = 32
    cw, ch = TARGET_W, TARGET_H

    # --- Primary Sheet: district_ocean_qa.png ---
    # Top 2x3: 1:1 native 640x360 clean ground terrains
    # Bottom 2x3: 1:1 native 640x360 live compositing with real aoe2_ocean_atlas.webp sprites!
    sheet_w = pad + cols * (cw + pad)
    sec_block_h = sec_h + rows_per_sec * (bar_h + ch + pad)
    sheet_h = hdr_h + pad + sec_block_h * 2 + pad
    sheet = Image.new("RGB", (sheet_w, sheet_h), (8, 18, 28))
    draw = ImageDraw.Draw(sheet)

    draw.rectangle([0, 0, sheet_w, hdr_h], fill=(12, 30, 44))
    draw.text(
        (pad, 11),
        "Wave 1C QA Gate — 6 Option-A Pure Aquatic Layer 3 Ocean Districts (640x360 · 144c FASTOCTREE · 0.00% Warm · ZERO Outlines)",
        fill=(146, 240, 252),
        font=title_font,
    )

    # Section 1: Clean Empty Ground Terrains
    y_sec1 = hdr_h + pad
    draw.rectangle([pad, y_sec1, sheet_w - pad, y_sec1 + sec_h - 4], fill=(14, 42, 58))
    draw.text(
        (pad + 10, y_sec1 + 5),
        "SECTION A · 1:1 NATIVE 640x360 EMPTY WALKABLE/SWIMMABLE SEABED TERRAINS (ZERO BAKED BUILDINGS, ZERO OUTLINES, 0.00% WARM)",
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
            f"{key}.webp  |  {st['unique_colors']}c · {kb:.1f}KB · "
            f"warm={st['warm_pct']:.2f}% · grass={st['grass_pct']:.2f}% · blk={st['pitch_black_pct']:.2f}%"
        )
        draw.text((x0 + 8, y0 + 5), meta_txt, fill=(148, 242, 252), font=lbl_font)
        sheet.paste(outputs[key], (x0, y0 + bar_h))
        draw.rectangle([x0, y0, x0 + cw - 1, y0 + bar_h + ch - 1], outline=(42, 108, 132), width=1)

    # Section 2: Live Sprite Compositing Preview with Real aoe2_ocean_atlas.webp
    y_sec2 = y_sec1 + sec_block_h + pad
    draw.rectangle([pad, y_sec2, sheet_w - pad, y_sec2 + sec_h - 4], fill=(14, 42, 58))
    draw.text(
        (pad + 10, y_sec2 + 5),
        "SECTION B · LIVE COMPOSITING VERIFICATION WITH REAL aoe2_ocean_atlas.webp BUILDINGS & WONDERS (SCALE, CONTRAST & SLOT ALIGNMENT)",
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
        sheet.paste(comp, (x0, y0 + bar_h))
        draw.rectangle([x0, y0, x0 + cw - 1, y0 + bar_h + ch - 1], outline=(42, 108, 132), width=1)

    qa_path = qa_dir / "district_ocean_qa.png"
    sheet.save(qa_path)
    print(f"  [QA sheet] {qa_path}  ({sheet.size[0]}x{sheet.size[1]})")

    # --- Secondary Sheet: district_ocean_zones_qa.png (2x3 coordinate grid + zone boxes) ---
    zsheet_h = hdr_h + pad + rows_per_sec * (bar_h + ch + pad)
    zsheet = Image.new("RGB", (sheet_w, zsheet_h), (8, 18, 28))
    zdraw = ImageDraw.Draw(zsheet)
    zdraw.rectangle([0, 0, sheet_w, hdr_h], fill=(12, 30, 44))
    zdraw.text(
        (pad, 11),
        "Wave 1C Zone Alignment Audit — Exact 640x360 Layout Coordinates for layer3_district.js",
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
        zsheet.paste(ov, (x0, y0 + bar_h))
        zdraw.rectangle([x0, y0, x0 + cw - 1, y0 + bar_h + ch - 1], outline=(42, 108, 132), width=1)

    zpath = qa_dir / "district_ocean_zones_qa.png"
    zsheet.save(zpath)
    print(f"  [QA zones] {zpath}  ({zsheet.size[0]}x{zsheet.size[1]})")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build Starfire Wave 1C — 6 Option-A Pure Aquatic 640x360 Layer 3 Ocean Districts."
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
        f"Building 6 Option-A Pure Aquatic Ocean District maps "
        f"(Lanczos {TARGET_W}x{TARGET_H} -> {PALETTE_COLORS}-color FASTOCTREE, ZERO outlines, 0.00% warm)..."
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
        out_img, st = process_district_option_a(hd_img)

        # Hard Option-A & 100% Pure Aquatic assertions
        assert out_img.size == (TARGET_W, TARGET_H), f"Unexpected size for {key}: {out_img.size}"
        assert st["unique_colors"] <= PALETTE_COLORS, (
            f"{key} exceeded {PALETTE_COLORS}-color budget: {st['unique_colors']}"
        )
        assert st["warm_pct"] == 0.0, f"Warm pixel leakage in {key}: {st}"
        assert st["grass_pct"] == 0.0, f"Terrestrial grass leakage in {key}: {st}"
        assert st["red_bias_pct"] == 0.0, f"Red-bias leakage in {key}: {st}"
        assert st["warm_red_pct"] == 0.0, f"Warm-red leakage in {key}: {st}"
        assert st["pitch_black_pct"] == 0.0, f"Pitch-black outline pixels in {key}: {st}"

        out_path = MAPS_DIR / f"{key}.webp"
        sz = save_lossless_webp(out_img, out_path)

        outputs[key] = out_img
        stats_by_key[key] = st
        sizes_by_key[key] = sz

        print(
            f"  [OK] {str(out_path.relative_to(REPO_ROOT)):42s} {TARGET_W}x{TARGET_H}  "
            f"{st['unique_colors']:3d}c  {sz:7,d} B  "
            f"warm={st['warm_pct']:.4f}%  grass={st['grass_pct']:.4f}%  "
            f"redBias={st['red_bias_pct']:.4f}%  max(R-B)={st['max_r_minus_b']:+.3f}  "
            f"blk={st['pitch_black_pct']:.4f}%  luma={st['mean_luma']:.1f}"
        )

    if args.qa_dir is not None:
        build_qa_sheets(outputs, stats_by_key, sizes_by_key, args.qa_dir)

    print("ALL 6 Option-A Pure Aquatic Ocean District maps built & verified (0.00% warm leakage)!")


if __name__ == "__main__":
    main()
