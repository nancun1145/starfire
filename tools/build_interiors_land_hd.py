#!/usr/bin/env python3
"""Build Starfire Phase 2 True-Color HD 1280x720 Land L4 Isometric Cutaway Interiors.

Replaces the legacy black-inked / flat-black-void 640x360 interiors with outline-free,
realistic painterly 3D-lit miniature diorama interiors unified with L2 AoE2:DE assets:
  - assets/hd_masters/interior_{forge,academy,harbor,hall}_land.webp  (lossless HD masters)
  - assets/maps/interior_{forge,academy,harbor,hall}_land.webp        (1280x720 HD WebP, q=93, m=6)

Also builds mandatory visual QA sheets:
  - <qa-dir>/l4_land_qa.png            (clean 2x2 HD showcase of all 4 Land rooms)
  - <qa-dir>/l4_land_hotspots_qa.png   (2x2 QA with exact layer4_interior.js hotspots,
                                        VFX landmarks, and worker floor lanes overlaid)

Usage:
  python3 tools/build_interiors_land_hd.py
  python3 tools/build_interiors_land_hd.py \
      --import-raw forge=/path/forge.jpg academy=/path/academy.jpg \
                   harbor=/path/harbor.jpg hall=/path/hall.jpg \
      --qa-dir /path/to/phase2_qa
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
HD_MASTERS_DIR = REPO_ROOT / "assets" / "hd_masters"
MAPS_DIR = REPO_ROOT / "assets" / "maps"

TARGET_W = 1280
TARGET_H = 720
LOGICAL_W = 640
LOGICAL_H = 360
WEBP_QUALITY = 93
WEBP_METHOD = 6
MIN_HD_UNIQUE_COLORS = 30000

# Authoritative 640x360 coordinates transcribed directly from js/world/layer4_interior.js
ROOMS: List[Dict] = [
    {
        "id": "forge",
        "key": "interior_forge_land",
        "title": "Forge Land — 冶炼高炉车间",
        "hotspots": [
            {
                "id": "forge_furnace",
                "label": "forge_furnace (鼓风提温)",
                "color": (255, 140, 40),
                "areas": [{"cx": 246, "cy": 158, "rx": 48, "ry": 54}],
                "anchor": (252, 156),
                "beacon": (256, 174),
            },
            {
                "id": "forge_anvil",
                "label": "forge_anvil (精锻铸件)",
                "color": (250, 224, 71),
                "areas": [{"cx": 226, "cy": 250, "rx": 54, "ry": 36}],
                "anchor": (236, 224),
                "beacon": (243, 223),
            },
        ],
        "vfx": [
            {"kind": "point", "label": "firebox", "x": 256, "y": 182},
            {"kind": "line", "label": "pour", "x0": 258, "y0": 184, "x1": 283, "y1": 199},
            {"kind": "point", "label": "anvil_top", "x": 242, "y": 222},
            {"kind": "line", "label": "quench", "x0": 182, "y0": 258, "x1": 230, "y1": 282},
        ],
        "workers": [
            {"role": "smith", "x0": 278, "y0": 232, "x1": 298, "y1": 210},
            {"role": "carrier", "x0": 332, "y0": 212, "x1": 386, "y1": 236},
            {"role": "quench", "x0": 268, "y0": 268, "x1": 326, "y1": 256},
            {"role": "master", "x0": 392, "y0": 192, "x1": 444, "y1": 210},
        ],
    },
    {
        "id": "academy",
        "key": "interior_academy_land",
        "title": "Academy Land — 书库与帝国学院大厅",
        "hotspots": [
            {
                "id": "academy_astrolabe",
                "label": "academy_astrolabe (校准星盘)",
                "color": (250, 224, 71),
                "areas": [{"cx": 320, "cy": 184, "rx": 48, "ry": 46}],
                "anchor": (320, 148),
                "beacon": (320, 170),
            },
            {
                "id": "academy_press",
                "label": "academy_press (版印与卷宗)",
                "color": (251, 166, 36),
                "areas": [
                    {"cx": 216, "cy": 256, "rx": 50, "ry": 40},
                    {"cx": 434, "cy": 256, "rx": 64, "ry": 34},
                ],
                "anchor": (216, 222),
                "beacon": (216, 248),
            },
        ],
        "vfx": [
            {"kind": "ellipse", "label": "compass", "cx": 320, "cy": 224, "rx": 68, "ry": 35},
            {"kind": "point", "label": "pedestal_top", "x": 320, "y": 195},
            {"kind": "ellipse", "label": "astrolabe_vfx", "cx": 320, "cy": 166, "rx": 24, "ry": 24},
            {"kind": "point", "label": "platen", "x": 214, "y": 242},
        ],
        "workers": [
            {"role": "astro", "x0": 270, "y0": 216, "x1": 288, "y1": 184},
            {"role": "scribe", "x0": 382, "y0": 256, "x1": 446, "y1": 232},
            {"role": "printer", "x0": 256, "y0": 252, "x1": 242, "y1": 204},
            {"role": "dean", "x0": 356, "y0": 184, "x1": 406, "y1": 202},
        ],
    },
    {
        "id": "harbor",
        "key": "interior_harbor_land",
        "title": "Harbor Land — 商栈港务大厅",
        "hotspots": [
            {
                "id": "harbor_scale",
                "label": "harbor_scale (核验货账)",
                "color": (250, 224, 71),
                "areas": [{"cx": 234, "cy": 256, "rx": 52, "ry": 38}],
                "anchor": (234, 220),
                "beacon": (224, 232),
            },
            {
                "id": "harbor_chart",
                "label": "harbor_chart (海图与临海拱门)",
                "color": (56, 189, 248),
                "areas": [
                    {"cx": 418, "cy": 262, "rx": 56, "ry": 36},
                    {"cx": 434, "cy": 146, "rx": 28, "ry": 50},
                ],
                "anchor": (418, 226),
                "beacon": (418, 256),
            },
        ],
        "vfx": [
            {"kind": "point", "label": "scale_pivot", "x": 223, "y": 226},
            {"kind": "line", "label": "route", "x0": 394, "y0": 262, "x1": 444, "y1": 246},
            {"kind": "rect", "label": "sea_arch", "x0": 416, "y0": 98, "x1": 454, "y1": 172},
        ],
        "workers": [
            {"role": "clerk", "x0": 268, "y0": 224, "x1": 300, "y1": 232},
            {"role": "dockmaster", "x0": 388, "y0": 200, "x1": 320, "y1": 238},
            {"role": "navigator", "x0": 368, "y0": 234, "x1": 422, "y1": 214},
            {"role": "merchant", "x0": 298, "y0": 210, "x1": 346, "y1": 188},
        ],
    },
    {
        "id": "hall",
        "key": "interior_hall_land",
        "title": "Hall Land — 议事火塘与奇观施工大殿",
        "hotspots": [
            {
                "id": "hall_hearth",
                "label": "hall_hearth (中央议事火塘)",
                "color": (251, 146, 60),
                "areas": [{"cx": 320, "cy": 218, "rx": 58, "ry": 34}],
                "anchor": (320, 184),
                "beacon": (320, 210),
            },
            {
                "id": "hall_wonder",
                "label": "hall_wonder (北台奇观沙盘)",
                "color": (250, 224, 71),
                "areas": [{"cx": 320, "cy": 128, "rx": 64, "ry": 40}],
                "anchor": (320, 94),
                "beacon": (320, 120),
            },
        ],
        "vfx": [
            {"kind": "point", "label": "brazier", "x": 320, "y": 211},
            {"kind": "ellipse", "label": "mosaic_aura", "cx": 320, "cy": 223, "rx": 84, "ry": 44},
            {"kind": "point", "label": "w_stone", "x": 286, "y": 124},
            {"kind": "point", "label": "w_bronze", "x": 320, "y": 114},
            {"kind": "point", "label": "w_iron", "x": 352, "y": 118},
            {"kind": "line", "label": "pips_y141", "x0": 274, "y0": 141, "x1": 366, "y1": 141},
        ],
        "workers": [
            {"role": "arch_w", "x0": 248, "y0": 174, "x1": 266, "y1": 182},
            {"role": "arch_e", "x0": 392, "y0": 174, "x1": 374, "y1": 182},
            {"role": "elder_w", "x0": 240, "y0": 224, "x1": 246, "y1": 234},
            {"role": "elder_e", "x0": 400, "y0": 224, "x1": 394, "y1": 234},
            {"role": "envoy", "x0": 288, "y0": 262, "x1": 352, "y1": 262},
        ],
    },
]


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


def crop_to_16_9(img: Image.Image) -> Image.Image:
    """Center-crop cleanly to exact 16:9 aspect ratio matching legacy interior framing."""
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
    """Save 24-bit true-color 1280x720 HD WebP and verify reloaded dimensions."""
    rgb = img.convert("RGB")
    path.parent.mkdir(parents=True, exist_ok=True)
    rgb.save(path, "WEBP", lossless=False, quality=quality, method=method)
    reloaded = Image.open(path).convert("RGB")
    if reloaded.size != rgb.size:
        raise AssertionError(f"Reloaded WebP size mismatch for {path}: {reloaded.size} != {rgb.size}")
    return path.stat().st_size, reloaded


def import_raw_masters(raw_map: Dict[str, Path]) -> None:
    """Archive raw generated HD images into assets/hd_masters/interior_*_land.webp (lossless)."""
    HD_MASTERS_DIR.mkdir(parents=True, exist_ok=True)
    for spec in ROOMS:
        rid = spec["id"]
        if rid not in raw_map:
            continue
        src = raw_map[rid]
        if not src.exists():
            raise FileNotFoundError(f"Missing raw master for '{rid}': {src}")
        im = Image.open(src).convert("RGB")
        dst = HD_MASTERS_DIR / f"{spec['key']}.webp"
        sz = save_lossless_webp(im, dst)
        print(f"  [HD master] {dst.relative_to(REPO_ROOT)}  {im.size[0]}x{im.size[1]}  {sz:,} bytes")


def compute_room_metrics(
    rgb: np.ndarray,
    orig_ref_path: Optional[Path] = None,
) -> Dict[str, float]:
    """Compute true-color richness, surround warmth, interior ink-line ratio, and layout correlation."""
    h, w, _ = rgb.shape
    uniq_colors = count_unique_colors(rgb)

    # Corner/outer surround statistics (top-left, top-right, bottom-left, bottom-right 24x24)
    corners = np.concatenate(
        [
            rgb[:24, :24].reshape(-1, 3),
            rgb[:24, w - 24 :].reshape(-1, 3),
            rgb[h - 24 :, :24].reshape(-1, 3),
            rgb[h - 24 :, w - 24 :].reshape(-1, 3),
        ],
        axis=0,
    ).astype(np.float32)
    corner_mean = corners.mean(axis=0)
    pure_black_corner_pct = float((corners.max(axis=1) <= 3).mean() * 100.0)

    # Interior near-black ink pixel check (central 60% architectural core)
    core = rgb[int(h * 0.14) : int(h * 0.88), int(w * 0.16) : int(w * 0.84)]
    core_max = core.max(axis=2)
    core_near_black_pct = float((core_max < 22).mean() * 100.0)

    metrics: Dict[str, float] = {
        "unique_colors": float(uniq_colors),
        "corner_r": float(corner_mean[0]),
        "corner_g": float(corner_mean[1]),
        "corner_b": float(corner_mean[2]),
        "pure_black_corner_pct": pure_black_corner_pct,
        "core_near_black_pct": core_near_black_pct,
    }

    if orig_ref_path is not None and orig_ref_path.exists():
        orig_im = crop_to_16_9(Image.open(orig_ref_path).convert("RGB")).resize(
            (w, h), Image.Resampling.LANCZOS
        )
        orig_gray = np.asarray(orig_im.convert("L"), dtype=np.float32)
        new_gray = np.asarray(Image.fromarray(rgb).convert("L"), dtype=np.float32)
        # Focus structural correlation on the architectural core
        o_c = orig_gray[int(h * 0.10) : int(h * 0.92), int(w * 0.12) : int(w * 0.88)].ravel()
        n_c = new_gray[int(h * 0.10) : int(h * 0.92), int(w * 0.12) : int(w * 0.88)].ravel()
        metrics["layout_corr"] = float(np.corrcoef(o_c, n_c)[0, 1])

    return metrics


def draw_hotspot_overlay(
    tile_img: Image.Image,
    spec: Dict,
    font_sm: ImageFont.ImageFont,
    font_xs: ImageFont.ImageFont,
) -> Image.Image:
    """Overlay layer4_interior.js hotspots, VFX markers, and worker lanes on a tile."""
    tw, th = tile_img.size
    sx = tw / LOGICAL_W
    sy = th / LOGICAL_H

    base = tile_img.convert("RGBA")
    overlay = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)

    # 1. Hotspot ellipses + anchor/beacon crosshairs
    for hs in spec["hotspots"]:
        col = hs["color"]
        for area in hs["areas"]:
            cx, cy = area["cx"] * sx, area["cy"] * sy
            rx, ry = area["rx"] * sx, area["ry"] * sy
            bbox = [cx - rx, cy - ry, cx + rx, cy + ry]
            od.ellipse(bbox, fill=(col[0], col[1], col[2], 38), outline=(col[0], col[1], col[2], 235), width=3)
            # Center dot
            od.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=(col[0], col[1], col[2], 255), outline=(0, 0, 0, 220), width=1)

        # Beacon diamond
        bx, by = hs["beacon"][0] * sx, hs["beacon"][1] * sy
        od.polygon([(bx, by - 7), (bx + 7, by), (bx, by + 7), (bx - 7, by)], fill=(255, 255, 255, 230), outline=(col[0], col[1], col[2], 255))

        # Hotspot label pill near anchor
        ax, ay = hs["anchor"][0] * sx, hs["anchor"][1] * sy
        label = hs["label"]
        tb = od.textbbox((0, 0), label, font=font_sm)
        lw, lh = tb[2] - tb[0], tb[3] - tb[1]
        px = max(8, min(tw - lw - 16, ax - lw / 2))
        py = max(8, ay - lh - 10)
        od.rounded_rectangle([px - 5, py - 3, px + lw + 6, py + lh + 4], radius=4, fill=(18, 14, 10, 205), outline=(col[0], col[1], col[2], 240), width=2)
        od.text((px, py), label, fill=(255, 250, 235, 255), font=font_sm)

    # 2. Key VFX landmarks (cyan dashed/thin overlays)
    vfx_col = (103, 232, 249, 225)
    for vf in spec.get("vfx", []):
        kind = vf["kind"]
        if kind == "point":
            x, y = vf["x"] * sx, vf["y"] * sy
            od.line([(x - 7, y), (x + 7, y)], fill=vfx_col, width=2)
            od.line([(x, y - 7), (x, y + 7)], fill=vfx_col, width=2)
            od.text((x + 6, y - 12), vf["label"], fill=(224, 242, 254, 245), font=font_xs)
        elif kind == "line":
            x0, y0, x1, y1 = vf["x0"] * sx, vf["y0"] * sy, vf["x1"] * sx, vf["y1"] * sy
            od.line([(x0, y0), (x1, y1)], fill=vfx_col, width=3)
            od.text(((x0 + x1) * 0.5 + 4, (y0 + y1) * 0.5 - 12), vf["label"], fill=(224, 242, 254, 245), font=font_xs)
        elif kind == "ellipse":
            cx, cy, rx, ry = vf["cx"] * sx, vf["cy"] * sy, vf["rx"] * sx, vf["ry"] * sy
            od.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], outline=(103, 232, 249, 175), width=2)
        elif kind == "rect":
            x0, y0, x1, y1 = vf["x0"] * sx, vf["y0"] * sy, vf["x1"] * sx, vf["y1"] * sy
            od.rectangle([x0, y0, x1, y1], outline=vfx_col, width=2)

    # 3. Worker floor lanes (bright emerald green vectors)
    w_col = (74, 222, 128, 240)
    for wk in spec["workers"]:
        x0, y0 = wk["x0"] * sx, wk["y0"] * sy
        x1, y1 = wk["x1"] * sx, wk["y1"] * sy
        od.line([(x0, y0), (x1, y1)], fill=(0, 0, 0, 180), width=5)
        od.line([(x0, y0), (x1, y1)], fill=w_col, width=3)
        od.ellipse([x0 - 4, y0 - 4, x0 + 4, y0 + 4], fill=w_col, outline=(0, 0, 0, 220), width=1)
        # Arrowhead at (x1, y1)
        ang = math.atan2(y1 - y0, x1 - x0)
        head_len = 9.0
        a1 = ang + 2.55
        a2 = ang - 2.55
        od.polygon(
            [
                (x1, y1),
                (x1 + math.cos(a1) * head_len, y1 + math.sin(a1) * head_len),
                (x1 + math.cos(a2) * head_len, y1 + math.sin(a2) * head_len),
            ],
            fill=w_col,
        )
        mx, my = (x0 + x1) * 0.5, (y0 + y1) * 0.5
        od.text((mx + 4, my + 2), wk["role"], fill=(187, 247, 208, 255), font=font_xs)

    return Image.alpha_composite(base, overlay).convert("RGB")


def build_qa_sheets(
    exported_imgs: Dict[str, Image.Image],
    metrics_by_id: Dict[str, Dict[str, float]],
    sizes_by_id: Dict[str, int],
    qa_dir: Path,
) -> Tuple[Path, Path]:
    """Build clean 2x2 HD QA sheet and hotspot/worker alignment QA sheet."""
    qa_dir.mkdir(parents=True, exist_ok=True)
    tile_w, tile_h = 960, 540
    pad = 20
    header_h = 34
    title_bar_h = 50

    sheet_w = pad * 3 + tile_w * 2
    sheet_h = title_bar_h + pad * 3 + (tile_h + header_h) * 2

    font_title = load_font(22)
    font_hdr = load_font(16)
    font_sm = load_font(14)
    font_xs = load_font(12)

    clean_sheet = Image.new("RGB", (sheet_w, sheet_h), (24, 20, 16))
    hot_sheet = Image.new("RGB", (sheet_w, sheet_h), (24, 20, 16))
    dc = ImageDraw.Draw(clean_sheet)
    dh = ImageDraw.Draw(hot_sheet)

    dc.text(
        (pad, 13),
        "Starfire Phase 2 Track P2-C — L4 Land HD Interiors (1280x720 True-Color, Outline-Free AoE2:DE Diorama)",
        fill=(245, 232, 200),
        font=font_title,
    )
    dh.text(
        (pad, 13),
        "Starfire Phase 2 Track P2-C — L4 Land Hotspot, VFX Landmark & Worker Lane Alignment QA (layer4_interior.js)",
        fill=(245, 232, 200),
        font=font_title,
    )

    for idx, spec in enumerate(ROOMS):
        rid = spec["id"]
        col_i = idx % 2
        row_i = idx // 2
        x0 = pad + col_i * (tile_w + pad)
        y0 = title_bar_h + pad + row_i * (tile_h + header_h + pad)

        tile = exported_imgs[rid].resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        m = metrics_by_id[rid]
        sz_kb = sizes_by_id[rid] / 1024.0
        corr_str = f" | layout_r={m['layout_corr']:.3f}" if "layout_corr" in m else ""
        hdr_text = (
            f"{spec['title']}  —  1280x720 | {sz_kb:.1f} KB | "
            f"{int(m['unique_colors']):,} colors | corner RGB({m['corner_r']:.0f},{m['corner_g']:.0f},{m['corner_b']:.0f})"
            f"{corr_str}"
        )

        # Clean tile
        dc.rectangle([x0, y0, x0 + tile_w, y0 + header_h], fill=(38, 30, 22))
        dc.text((x0 + 10, y0 + 8), hdr_text, fill=(242, 228, 198), font=font_hdr)
        clean_sheet.paste(tile, (x0, y0 + header_h))
        dc.rectangle([x0, y0, x0 + tile_w - 1, y0 + header_h + tile_h - 1], outline=(92, 74, 52), width=1)

        # Hotspot/VFX/worker overlay tile
        hot_tile = draw_hotspot_overlay(tile, spec, font_sm, font_xs)
        dh.rectangle([x0, y0, x0 + tile_w, y0 + header_h], fill=(38, 30, 22))
        dh.text((x0 + 10, y0 + 8), hdr_text, fill=(242, 228, 198), font=font_hdr)
        hot_sheet.paste(hot_tile, (x0, y0 + header_h))
        dh.rectangle([x0, y0, x0 + tile_w - 1, y0 + header_h + tile_h - 1], outline=(92, 74, 52), width=1)

    clean_path = qa_dir / "l4_land_qa.png"
    hot_path = qa_dir / "l4_land_hotspots_qa.png"
    clean_sheet.save(clean_path, "PNG", optimize=True)
    hot_sheet.save(hot_path, "PNG", optimize=True)
    return clean_path, hot_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build Starfire Phase 2 HD 1280x720 Land L4 Interiors.")
    parser.add_argument(
        "--import-raw",
        nargs="*",
        default=[],
        help="Optional room=path pairs to archive into assets/hd_masters/interior_<room>_land.webp (lossless).",
    )
    parser.add_argument(
        "--qa-dir",
        type=Path,
        default=None,
        help="Optional directory to write l4_land_qa.png and l4_land_hotspots_qa.png.",
    )
    parser.add_argument(
        "--orig-ref-dir",
        type=Path,
        default=None,
        help="Optional directory holding original interior_*_land.webp layout refs for correlation check.",
    )
    parser.add_argument(
        "--quality",
        type=int,
        default=WEBP_QUALITY,
        help=f"WebP quality for exported 1280x720 maps (default: {WEBP_QUALITY}).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    raw_map: Dict[str, Path] = {}
    for entry in args.import_raw:
        if "=" not in entry:
            raise ValueError(f"Expected room=path in --import-raw, got: {entry}")
        rid, raw_path = entry.split("=", 1)
        raw_map[rid.strip()] = Path(raw_path.strip())

    if raw_map:
        print("Archiving raw HD masters (lossless exact=True WebP)...")
        import_raw_masters(raw_map)

    print(f"\nExporting 1280x720 true-color HD Land interiors (quality={args.quality}, method={WEBP_METHOD})...")
    exported_imgs: Dict[str, Image.Image] = {}
    metrics_by_id: Dict[str, Dict[str, float]] = {}
    sizes_by_id: Dict[str, int] = {}
    report: Dict[str, Dict] = {}

    for spec in ROOMS:
        rid = spec["id"]
        key = spec["key"]
        master_path = HD_MASTERS_DIR / f"{key}.webp"
        out_path = MAPS_DIR / f"{key}.webp"

        if not master_path.exists():
            raise FileNotFoundError(f"Missing HD master: {master_path}")

        master_im = Image.open(master_path).convert("RGB")
        cropped = crop_to_16_9(master_im)
        hd_im = cropped.resize((TARGET_W, TARGET_H), Image.Resampling.LANCZOS)

        out_size, reloaded = save_hd_webp(hd_im, out_path, quality=args.quality, method=WEBP_METHOD)
        rgb = np.asarray(reloaded, dtype=np.uint8)
        orig_ref = (args.orig_ref_dir / f"{key}.webp") if args.orig_ref_dir else None
        metrics = compute_room_metrics(rgb, orig_ref_path=orig_ref)

        if metrics["unique_colors"] < MIN_HD_UNIQUE_COLORS:
            raise AssertionError(
                f"{key}: unique color count too low ({int(metrics['unique_colors'])} < {MIN_HD_UNIQUE_COLORS})"
            )

        exported_imgs[rid] = reloaded
        metrics_by_id[rid] = metrics
        sizes_by_id[rid] = out_size
        master_size = master_path.stat().st_size

        corr_txt = f"  layout_r={metrics['layout_corr']:.4f}" if "layout_corr" in metrics else ""
        print(
            f"  [HD map] {out_path.relative_to(REPO_ROOT)}  {reloaded.size[0]}x{reloaded.size[1]}  "
            f"map={out_size:,} B ({out_size/1024:.1f} KB)  master={master_size:,} B  "
            f"colors={int(metrics['unique_colors']):,}  "
            f"corner=({metrics['corner_r']:.1f},{metrics['corner_g']:.1f},{metrics['corner_b']:.1f})  "
            f"core_dark={metrics['core_near_black_pct']:.2f}%{corr_txt}"
        )

        report[key] = {
            "master_size_bytes": master_size,
            "map_size_bytes": out_size,
            "dimensions": [reloaded.size[0], reloaded.size[1]],
            **metrics,
        }

    if args.qa_dir is not None:
        clean_path, hot_path = build_qa_sheets(exported_imgs, metrics_by_id, sizes_by_id, args.qa_dir)
        report_path = args.qa_dir / "l4_land_metrics.json"
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"\nQA sheets saved:")
        print(f"  - {clean_path}")
        print(f"  - {hot_path}")
        print(f"  - {report_path}")


if __name__ == "__main__":
    main()
