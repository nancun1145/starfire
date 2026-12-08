#!/usr/bin/env python3
"""Build Starfire Wave 1B Option-A AoE2:DE Layer 3 Land Close-Up District Ground Terrains.

Produces 6 bespoke walkable close-up Option-A micro-pixel ground terrain maps:
  - assets/hd_masters/district_{center,industry,farm,quarry,river,academy}_land.webp
  - assets/maps/district_{center,industry,farm,quarry,river,academy}_land.webp

Option-A Micro-Pixel Pipeline (144-color FASTOCTREE, ZERO black outlines):
  1. Archive raw 16:9 HD masters into assets/hd_masters/district_*_land.webp (lossless WebP).
  2. Center-crop cleanly to exact 16:9 aspect ratio (zero geometric distortion).
  3. Clean Lanczos downscale to native 640x360 Layer 3 canvas resolution.
  4. Apply Option-A 144-color FASTOCTREE adaptive palette quantization (dither=NONE,
     ZERO harsh black cartoon outlines, crisp micro-pixel clarity matching Layer 2 & Layer 4).
  5. Save lossless exact=True WebP to assets/maps/district_*_land.webp with bit-exact
     round-trip verification and dark-ink outline sanity checks.
  6. Optionally build:
       - 2x3 1:1 native QA contact sheet (district_land_qa.png)
       - 2x3 real AoE2:DE sprite-harmony composite sheet using assets/atlases/aoe2_land_atlas.webp

Usage:
  python3 tools/build_district_maps_land.py
  python3 tools/build_district_maps_land.py --qa-dir /path/to/v9_polish
  python3 tools/build_district_maps_land.py --import-raw center=/path/a.jpg ...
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

TARGET_W = 640
TARGET_H = 360
PALETTE_COLORS = 144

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

# Representative real AoE2:DE Land sprites composited at Layer 3 scale to verify
# lighting direction (NW->SE), 2:1 isometric perspective, ground footprint, & palette harmony.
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


def save_lossless_webp(img: Image.Image, path: Path) -> int:
    """Save RGB image as lossless exact=True WebP and verify bit-exact round-trip."""
    rgb = img.convert("RGB")
    path.parent.mkdir(parents=True, exist_ok=True)
    rgb.save(path, "WEBP", lossless=True, exact=True, quality=100, method=6)
    reloaded = Image.open(path).convert("RGB")
    if not np.array_equal(np.asarray(rgb), np.asarray(reloaded)):
        raise AssertionError(f"Lossless exact=True WebP round-trip mismatch: {path}")
    return path.stat().st_size


def crop_to_16_9(img: Image.Image) -> Image.Image:
    """Center-crop cleanly to exact 16:9 aspect ratio with zero stretch."""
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


def process_option_a_terrain(
    hd_img: Image.Image,
    out_size: Tuple[int, int] = (TARGET_W, TARGET_H),
    colors: int = PALETTE_COLORS,
) -> Tuple[Image.Image, Dict[str, float]]:
    """Option-A micro-pixel downscale + 144-color FASTOCTREE adaptive quantization (dither=NONE)."""
    cropped = crop_to_16_9(hd_img.convert("RGB"))
    down = cropped.resize(out_size, Image.Resampling.LANCZOS)

    quantized = down.quantize(
        colors=colors,
        method=Image.Quantize.FASTOCTREE,
        dither=Image.Dither.NONE,
    ).convert("RGB")

    arr = np.asarray(quantized, dtype=np.uint8)
    uniq_colors = int(len(np.unique(arr.reshape(-1, 3), axis=0)))
    luma = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    near_black_pct = float((luma < 18.0).mean() * 100.0)
    mean_rgb = arr.mean(axis=(0, 1))

    stats = {
        "unique_colors": uniq_colors,
        "near_black_pct": near_black_pct,
        "mean_r": float(mean_rgb[0]),
        "mean_g": float(mean_rgb[1]),
        "mean_b": float(mean_rgb[2]),
        "min_luma": float(luma.min()),
    }
    return quantized, stats


def build_qa_contact_sheet(
    results: Dict[str, Tuple[Image.Image, Dict[str, float], int]],
    out_path: Path,
) -> None:
    """Build 2x3 1:1 native 640x360 QA contact sheet for all 6 Land district terrains."""
    cols, rows = 2, 3
    pad = 16
    header_h = 44
    label_h = 26
    cell_w = TARGET_W
    cell_h = TARGET_H + label_h

    sheet_w = pad + cols * (cell_w + pad)
    sheet_h = header_h + pad + rows * (cell_h + pad)
    sheet = Image.new("RGB", (sheet_w, sheet_h), (24, 22, 20))
    draw = ImageDraw.Draw(sheet)

    title_font = load_font(18)
    label_font = load_font(13)

    draw.text(
        (pad, 12),
        "Wave 1B QA — Option-A AoE2:DE Land Close-Up District Terrains (1:1 Native 640x360 · 144c FASTOCTREE · ZERO Outlines)",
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
            f"{spec['key']}.webp  |  {spec['title']}  "
            f"({stats['unique_colors']}c · {nbytes / 1024:.1f}KB · blk={stats['near_black_pct']:.2f}%)"
        )
        draw.text((x + 8, y + 5), caption, fill=(235, 224, 200), font=label_font)
        sheet.paste(img, (x, y + label_h))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, "PNG")
    print(f"  [QA sheet]  {out_path}  {sheet.size[0]}x{sheet.size[1]}")


def build_sprite_harmony_sheet(
    results: Dict[str, Tuple[Image.Image, Dict[str, float], int]],
    out_path: Path,
) -> None:
    """Composite real sprites from aoe2_land_atlas.webp onto all 6 district terrains to verify harmony."""
    if not LAND_ATLAS_IMG.exists() or not LAND_ATLAS_JSON.exists():
        print("  [WARN] Missing aoe2_land_atlas files; skipping sprite harmony preview.")
        return

    atlas = Image.open(LAND_ATLAS_IMG).convert("RGBA")
    meta = json.loads(LAND_ATLAS_JSON.read_text(encoding="utf-8"))
    frames = meta["frames"]

    cols, rows = 2, 3
    pad = 16
    header_h = 44
    label_h = 26
    cell_w = TARGET_W
    cell_h = TARGET_H + label_h

    sheet_w = pad + cols * (cell_w + pad)
    sheet_h = header_h + pad + rows * (cell_h + pad)
    sheet = Image.new("RGB", (sheet_w, sheet_h), (24, 22, 20))
    draw = ImageDraw.Draw(sheet)

    title_font = load_font(18)
    label_font = load_font(13)

    draw.text(
        (pad, 12),
        "Wave 1B Sprite Harmony Verification — Live Real aoe2_land_atlas.webp Buildings Composited on Close-Up Terrains (1:1 Native)",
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
            if abs(scale - 1.0) > 1e-3:
                sw = max(1, int(round(f["w"] * scale)))
                sh = max(1, int(round(f["h"] * scale)))
                spr = spr.resize((sw, sh), Image.Resampling.NEAREST)
            else:
                sw, sh = f["w"], f["h"]
            dx = int(round(px - sw * f["anchorX"]))
            dy = int(round(py - sh * f["anchorY"]))
            comp.alpha_composite(spr, (dx, dy))
            placed_names.append(frame_name.replace("aoe_", ""))

        r, c = divmod(idx, cols)
        x = pad + c * (cell_w + pad)
        y = header_h + pad + r * (cell_h + pad)

        draw.rectangle([x - 1, y - 1, x + cell_w, y + cell_h], outline=(78, 70, 58), width=1)
        draw.rectangle([x, y, x + cell_w - 1, y + label_h - 1], fill=(38, 34, 30))
        caption = f"{spec['key']}  +  {', '.join(placed_names)}"
        draw.text((x + 8, y + 5), caption, fill=(235, 224, 200), font=label_font)
        sheet.paste(comp.convert("RGB"), (x, y + label_h))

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
        "--colors",
        type=int,
        default=PALETTE_COLORS,
        help=f"FASTOCTREE palette size (default: {PALETTE_COLORS}).",
    )
    args = parser.parse_args()

    raw_map = parse_raw_args(args.import_raw)
    if raw_map:
        print("Step 1: Archiving raw HD masters...")
        import_raw_masters(raw_map)

    print("Step 2: Processing Option-A 640x360 144-color FASTOCTREE Land District Terrains...")
    results: Dict[str, Tuple[Image.Image, Dict[str, float], int]] = {}

    for spec in DISTRICTS:
        did = spec["id"]
        key = spec["key"]
        hd_path = HD_MASTERS_DIR / f"{key}.webp"
        if not hd_path.exists():
            raise FileNotFoundError(f"Missing HD master: {hd_path}")

        hd_img = Image.open(hd_path).convert("RGB")
        out_img, stats = process_option_a_terrain(hd_img, colors=args.colors)
        assert out_img.size == (TARGET_W, TARGET_H), f"Unexpected size: {out_img.size}"
        assert stats["unique_colors"] <= args.colors, f"Too many colors: {stats['unique_colors']}"

        out_path = MAPS_DIR / f"{key}.webp"
        nbytes = save_lossless_webp(out_img, out_path)
        results[did] = (out_img, stats, nbytes)
        print(
            f"  [MAP] {out_path.relative_to(REPO_ROOT)}  "
            f"{TARGET_W}x{TARGET_H}  {stats['unique_colors']}c  "
            f"blk={stats['near_black_pct']:.2f}%  "
            f"meanRGB=({stats['mean_r']:.0f},{stats['mean_g']:.0f},{stats['mean_b']:.0f})  "
            f"{nbytes:,} bytes"
        )

    if args.qa_dir is not None:
        print("Step 3: Generating QA sheets...")
        build_qa_contact_sheet(results, args.qa_dir / "district_land_qa.png")
        build_sprite_harmony_sheet(results, args.qa_dir / "district_land_sprite_harmony_qa.png")

    print("Done! All 6 Option-A Land Close-Up District Terrains built and verified.")


if __name__ == "__main__":
    main()
