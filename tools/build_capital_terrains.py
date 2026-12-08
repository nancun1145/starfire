#!/usr/bin/env python3
"""Build Starfire Wave A1 AoE2:DE Option-A micro-pixel Capital Terrain Masters.

Produces 1:1 pixel-locked dual terrain pairs (1280x720 lossless exact=True WebP):
  - assets/hd_masters/capital_{land,ocean}_{wild,paved}.webp  (full-res HD masters)
  - assets/maps/capital_{land,ocean}_{wild,paved}.webp        (1280x720 Option-A micro-pixel maps)

Option-A Micro-Pixel Pipeline (ZERO black outlines):
  1. Lanczos resize HD masters to 854x480 (1.5x micro-pixel grid for 1280x720 world).
  2. Compute a soft feathered structural change mask between wild & paved so untouched
     wilderness regions (cliffs, waterfall, outer river, outer flora) lock 1:1 to wild
     while keeping 100% of paved cobblestone plazas, avenues, stairs, acropolis tiles,
     arched river bridges + shadows, stone quays, and 2:1 diagonal farmland intact.
  3. Quantize each (wild, paved) pair together on a shared 144-color FASTOCTREE adaptive
     palette with dither=NONE (no harsh dither, zero black outlines, seamless wild<->paved
     blending with zero palette shimmer).
  4. Nearest-neighbor upscale to exact 1280x720 and save lossless exact=True WebP with
     round-trip verification.
  5. Verify wild<->paved alignment correlation & zero pixel drift, and assert 100% aquatic
     purity (0.00% warm orange/brown/yellow/terrestrial grass) on both Ocean maps.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Dict, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

REPO_ROOT = Path(__file__).resolve().parent.parent
HD_MASTERS_DIR = REPO_ROOT / "assets" / "hd_masters"
MAPS_DIR = REPO_ROOT / "assets" / "maps"
ANCHORS_PATH = MAPS_DIR / "capital_layout_anchors.json"

TARGET_W, TARGET_H = 1280, 720
MICRO_W, MICRO_H = 854, 480
PALETTE_COLORS = 144

TERRAIN_KEYS = (
    "capital_land_wild",
    "capital_land_paved",
    "capital_ocean_wild",
    "capital_ocean_paved",
)


def save_lossless_webp(img: Image.Image, path: Path) -> int:
    """Save RGB image as lossless exact=True WebP and verify exact round-trip."""
    rgb = img.convert("RGB")
    path.parent.mkdir(parents=True, exist_ok=True)
    rgb.save(path, "WEBP", lossless=True, exact=True, quality=100, method=6)
    reloaded = Image.open(path).convert("RGB")
    if not np.array_equal(np.asarray(rgb), np.asarray(reloaded)):
        raise AssertionError(f"Lossless exact=True WebP round-trip mismatch: {path}")
    return path.stat().st_size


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


def lock_untouched_background(
    wild_micro: Image.Image, paved_micro: Image.Image, diff_thresh: float = 22.0
) -> Tuple[Image.Image, np.ndarray]:
    """Lock untouched wilderness background pixels in paved 1:1 to wild via soft feathered mask.

    Preserves 100% of every newly painted civilized feature (plaza, roads, acropolis tiles,
    stairs, bridge + shadow, harbor quay, and 2:1 diagonal farms) while eliminating tiny
    diffusion re-encoding jitter on untouched outer cliffs, waterfalls, rivers, and flora.
    """
    w_arr = np.asarray(wild_micro, dtype=np.float32)
    p_arr = np.asarray(paved_micro, dtype=np.float32)

    diff = np.linalg.norm(p_arr - w_arr, axis=2)

    # Initial binary feature mask (paved changes)
    raw_mask = Image.fromarray((diff > diff_thresh).astype(np.uint8) * 255, mode="L")
    # Remove isolated 1-2px sensor/JPEG specks via MinFilter then restore + generously expand
    opened = raw_mask.filter(ImageFilter.MinFilter(3))
    # Dilate generously (9px then 7px) so soft dirt edges, quay margins & bridge shadows stay 100% intact
    dilated = opened.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MaxFilter(9))
    # Smooth Gaussian feather for completely invisible wild<->paved transition
    feathered = dilated.filter(ImageFilter.GaussianBlur(radius=5.0))

    alpha = np.asarray(feathered, dtype=np.float32) / 255.0
    # Boost core paved regions cleanly to 1.0 while keeping far background strictly 0.0
    alpha = np.clip((alpha - 0.06) / 0.62, 0.0, 1.0)
    alpha_3 = alpha[:, :, None]

    blended = np.clip(w_arr * (1.0 - alpha_3) + p_arr * alpha_3 + 0.5, 0, 255).astype(np.uint8)
    return Image.fromarray(blended, mode="RGB"), alpha


def quantize_pair_option_a(
    wild_hd: Image.Image,
    paved_hd: Image.Image,
    micro_size: Tuple[int, int] = (MICRO_W, MICRO_H),
    out_size: Tuple[int, int] = (TARGET_W, TARGET_H),
    colors: int = PALETTE_COLORS,
) -> Tuple[Image.Image, Image.Image, Dict[str, float]]:
    """Apply Option A micro-pixel pipeline to a pixel-locked (wild, paved) pair."""
    mw, mh = micro_size

    # 1. Clean Lanczos downscale to micro-pixel working grid
    wild_m = wild_hd.convert("RGB").resize((mw, mh), Image.Resampling.LANCZOS)
    paved_m_raw = paved_hd.convert("RGB").resize((mw, mh), Image.Resampling.LANCZOS)

    # Measure raw HD alignment BEFORE background locking
    raw_corr, raw_mae, raw_shift = compute_alignment_metrics(
        np.asarray(wild_m), np.asarray(paved_m_raw)
    )

    # 2. Soft-feathered 1:1 background lock on untouched wilderness regions
    paved_m, change_alpha = lock_untouched_background(wild_m, paved_m_raw)

    # 3. Shared 144-color FASTOCTREE adaptive palette (NO harsh dither, ZERO black outlines!)
    joint = Image.new("RGB", (mw * 2, mh))
    joint.paste(wild_m, (0, 0))
    joint.paste(paved_m, (mw, 0))
    pal_img = joint.quantize(
        colors=colors,
        method=Image.Quantize.FASTOCTREE,
        dither=Image.Dither.NONE,
    )

    wild_q = wild_m.quantize(palette=pal_img, dither=Image.Dither.NONE).convert("RGB")
    paved_q = paved_m.quantize(palette=pal_img, dither=Image.Dither.NONE).convert("RGB")

    # 4. Crisp nearest-neighbor upscale to exact 1280x720
    wild_out = wild_q.resize(out_size, Image.Resampling.NEAREST)
    paved_out = paved_q.resize(out_size, Image.Resampling.NEAREST)

    # Stats on final quantized outputs
    w_arr = np.asarray(wild_out)
    p_arr = np.asarray(paved_out)
    final_corr, final_mae, final_shift = compute_alignment_metrics(w_arr, p_arr)
    exact_match_pct = float(np.all(w_arr == p_arr, axis=2).mean() * 100.0)
    w_colors = int(len(np.unique(w_arr.reshape(-1, 3), axis=0)))
    p_colors = int(len(np.unique(p_arr.reshape(-1, 3), axis=0)))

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
        "wild_unique_colors": w_colors,
        "paved_unique_colors": p_colors,
    }
    return wild_out, paved_out, stats


def simulate_expansion_blend(
    wild_img: Image.Image, paved_img: Image.Image, anchors: dict
) -> Image.Image:
    """Simulate Layer 2 dynamic radial wild->paved expansion (mid-game plaza + bridge + partial farm)."""
    w = np.asarray(wild_img, dtype=np.float32)
    p = np.asarray(paved_img, dtype=np.float32)
    h, width, _ = w.shape
    yy, xx = np.mgrid[0:h, 0:width].astype(np.float32)

    # Reveal center plaza, bridge, and upper acropolis smoothly while leaving outer SW/NW partly wild
    mask = np.zeros((h, width), dtype=np.float32)
    reveal_spots = [
        (anchors["center"][0], anchors["center"][1], 175.0),
        (anchors["bridge"][0], anchors["bridge"][1], 145.0),
        (anchors["acropolis"]["cx"], anchors["acropolis"]["cy"] + 45, 165.0),
        (anchors["harborQuay"][0], anchors["harborQuay"][1], 110.0),
        (anchors["farmZone"]["cx"] + 55, anchors["farmZone"]["cy"] - 35, 150.0),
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
            width=1,
        )
    return im


def render_anchor_overlay(paved_img: Image.Image, anchors: dict) -> Image.Image:
    """Draw 100px coordinate grid + all measured anchors onto paved terrain for visual QA."""
    im = paved_img.copy().convert("RGBA")
    overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)

    # 100px subtle coordinate grid
    for x in range(0, TARGET_W, 100):
        odraw.line([(x, 0), (x, TARGET_H)], fill=(255, 245, 120, 90), width=1)
        odraw.rectangle([x + 2, 2, x + 36, 16], fill=(0, 0, 0, 170))
        odraw.text((x + 4, 3), str(x), fill=(255, 255, 140, 255))
    for y in range(0, TARGET_H, 100):
        odraw.line([(0, y), (TARGET_W, y)], fill=(255, 245, 120, 90), width=1)
        odraw.rectangle([2, y + 2, 32, y + 16], fill=(0, 0, 0, 170))
        odraw.text((4, y + 3), str(y), fill=(255, 255, 140, 255))

    # riverAvoidRects (translucent red-magenta)
    for rect in anchors["riverAvoidRects"]:
        x0, y0 = rect["x"], rect["y"]
        x1, y1 = x0 + rect["w"], y0 + rect["h"]
        odraw.rectangle([x0, y0, x1, y1], fill=(255, 60, 80, 42), outline=(255, 90, 90, 190), width=2)

    # riverSpline (bright cyan line + dots)
    spline = [tuple(pt) for pt in anchors["riverSpline"]]
    odraw.line(spline, fill=(0, 255, 255, 235), width=4)
    for x, y in spline:
        odraw.ellipse([x - 4, y - 4, x + 4, y + 4], fill=(255, 255, 255, 255), outline=(0, 120, 180, 255))

    # farmZone ellipse (warm gold)
    fz = anchors["farmZone"]
    odraw.ellipse(
        [fz["cx"] - fz["rx"], fz["cy"] - fz["ry"], fz["cx"] + fz["rx"], fz["cy"] + fz["ry"]],
        outline=(255, 210, 40, 230),
        width=3,
    )

    # wallRidge polyline (white-gold defensive ridge)
    ridge = [tuple(pt) for pt in anchors["wallRidge"]]
    odraw.line(ridge, fill=(255, 165, 0, 235), width=4)
    for x, y in ridge:
        odraw.rectangle([x - 4, y - 4, x + 4, y + 4], fill=(255, 220, 100, 255), outline=(90, 40, 0, 255))

    # Districts (labeled green circles)
    for dname, d in anchors["districts"].items():
        dx, dy, dr = d["x"], d["y"], d["r"]
        odraw.ellipse([dx - dr, dy - dr, dx + dr, dy + dr], outline=(110, 255, 120, 220), width=2)
        odraw.ellipse([dx - 5, dy - 5, dx + 5, dy + 5], fill=(110, 255, 120, 255), outline=(0, 60, 0, 255))
        odraw.rectangle([dx + 7, dy - 8, dx + 7 + len(dname) * 7 + 8, dy + 8], fill=(0, 0, 0, 190))
        odraw.text((dx + 11, dy - 6), dname, fill=(140, 255, 140, 255))

    # Acropolis 3 Wonders (bright gold stars/diamonds)
    for idx, (wx, wy) in enumerate(anchors["acropolis"]["wonders"], start=1):
        odraw.polygon([(wx, wy - 10), (wx + 9, wy), (wx, wy + 10), (wx - 9, wy)], fill=(255, 225, 40, 255), outline=(80, 40, 0, 255))
        odraw.text((wx - 3, wy - 6), str(idx), fill=(20, 10, 0, 255))

    # Named point markers: center, waterfall, bridge, harborQuay
    special = [
        ("CENTER", anchors["center"], (255, 255, 255, 255)),
        ("WATERFALL", anchors["waterfall"], (100, 235, 255, 255)),
        ("BRIDGE", anchors["bridge"], (255, 180, 60, 255)),
        ("QUAY", anchors["harborQuay"], (220, 130, 255, 255)),
    ]
    for label, (px, py), col in special:
        odraw.ellipse([px - 7, py - 7, px + 7, py + 7], fill=col, outline=(0, 0, 0, 255), width=2)
        odraw.rectangle([px + 9, py - 9, px + 9 + len(label) * 7 + 8, py + 7], fill=(0, 0, 0, 210))
        odraw.text((px + 13, py - 7), label, fill=col)

    return Image.alpha_composite(im, overlay).convert("RGB")


def build_qa_sheets(
    outputs: Dict[str, Image.Image],
    stats: Dict[str, dict],
    purity: Dict[str, dict],
    anchors_all: dict,
    qa_dir: Path,
) -> None:
    """Create comprehensive QA contact sheet + native 1:1 micro-pixel zoom verification sheet."""
    qa_dir.mkdir(parents=True, exist_ok=True)

    # --- Sheet 1: 4x2 full QA board (each tile 960x540 + 28px header) ---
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
            f"1. LAND WILD (1280x720, {ls['wild_unique_colors']} colors, Option-A 854x480->144c, ZERO buildings)",
            outputs["capital_land_wild"],
        ),
        (
            f"2. LAND PAVED (1:1 lock corr={ls['raw_unch_corr']:.4f}, shift=({ls['raw_shift_dx']},{ls['raw_shift_dy']}), {ls['bit_identical_pct']:.1f}% wild-locked)",
            outputs["capital_land_paved"],
        ),
        (
            f"3. OCEAN WILD (100% aquatic: warm={op_w['warm_pct']:.2f}%, grass={op_w['grass_pct']:.2f}%, max(R-B)={op_w['max_r_minus_b']:.3f})",
            outputs["capital_ocean_wild"],
        ),
        (
            f"4. OCEAN PAVED (1:1 lock corr={os_['raw_unch_corr']:.4f}, shift=({os_['raw_shift_dx']},{os_['raw_shift_dy']}), warm={op_p['warm_pct']:.2f}%, {os_['bit_identical_pct']:.1f}% locked)",
            outputs["capital_ocean_paved"],
        ),
        (
            "5. LAND WILD<->PAVED DYNAMIC BLEND CHECK (simulated mid-game radial reveal — zero seam!)",
            land_blend,
        ),
        (
            "6. LAND ANCHORS + 100px GRID OVERLAY (districts, spline, avoidRects, farmZone, acropolis 1-3, wallRidge)",
            land_ov,
        ),
        (
            "7. OCEAN WILD<->PAVED DYNAMIC BLEND CHECK (simulated mid-game radial reveal — zero seam!)",
            ocean_blend,
        ),
        (
            "8. OCEAN ANCHORS + 100px GRID OVERLAY (districts, spline, avoidRects, farmZone, acropolis 1-3, wallRidge)",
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

    # --- Sheet 2: Native 1:1 640x360 crops for Option-A micro-pixel grain inspection ---
    zw, zh = 640, 360
    zsheet = Image.new("RGB", (zw * 2 + 3 * pad, zh * 2 + 2 * hdr + 3 * pad), (18, 22, 28))
    zdraw = ImageDraw.Draw(zsheet)
    crops = [
        (
            "LAND PAVED 1:1 NATIVE CROP (Plaza + 2:1 Diagonal Wheat Farms + Stairs)",
            outputs["capital_land_paved"].crop((220, 290, 220 + zw, 290 + zh)),
        ),
        (
            "LAND PAVED 1:1 NATIVE CROP (Acropolis + Waterfall + Arched Bridge + Quay)",
            outputs["capital_land_paved"].crop((580, 140, 580 + zw, 140 + zh)),
        ),
        (
            "OCEAN PAVED 1:1 NATIVE CROP (Pearl-Basalt Mosaic Plaza + Kelp Furrows + Stairs)",
            outputs["capital_ocean_paved"].crop((180, 280, 180 + zw, 280 + zh)),
        ),
        (
            "OCEAN PAVED 1:1 NATIVE CROP (Hydrothermal Cascade + Basalt Bridge + Current Quay)",
            outputs["capital_ocean_paved"].crop((580, 200, 580 + zw, 200 + zh)),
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
        description="Build Starfire Option-A micro-pixel 1280x720 Capital Terrain Masters."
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
        f"Building Option-A micro-pixel capital terrains "
        f"({MICRO_W}x{MICRO_H} -> {PALETTE_COLORS}-color FASTOCTREE, ZERO outlines -> {TARGET_W}x{TARGET_H})..."
    )

    outputs: Dict[str, Image.Image] = {}
    pair_stats: Dict[str, dict] = {}
    ocean_purity: Dict[str, dict] = {}

    for track in ("land", "ocean"):
        wk = f"capital_{track}_wild"
        pk = f"capital_{track}_paved"
        w_hd = Image.open(HD_MASTERS_DIR / f"{wk}.webp").convert("RGB")
        p_hd = Image.open(HD_MASTERS_DIR / f"{pk}.webp").convert("RGB")

        w_out, p_out, stats = quantize_pair_option_a(w_hd, p_hd)
        outputs[wk] = w_out
        outputs[pk] = p_out
        pair_stats[track] = stats

        # Alignment assertions
        if stats["raw_unch_corr"] < 0.94:
            raise AssertionError(f"{track} wild<->paved unchanged correlation too low: {stats['raw_unch_corr']:.4f}")
        if (stats["raw_shift_dx"], stats["raw_shift_dy"]) != (0, 0):
            raise AssertionError(f"{track} wild<->paved pixel shift detected: {(stats['raw_shift_dx'], stats['raw_shift_dy'])}")
        if stats["wild_unique_colors"] > PALETTE_COLORS or stats["paved_unique_colors"] > PALETTE_COLORS:
            raise AssertionError(f"{track} exceeded {PALETTE_COLORS}-color palette budget!")

        # Strict 100% aquatic purity check on Ocean maps
        if track == "ocean":
            for k, im in ((wk, w_out), (pk, p_out)):
                pur = compute_aquatic_purity(np.asarray(im))
                ocean_purity[k] = pur
                print(
                    f"  [Aquatic Purity] {k}: warm={pur['warm_pct']:.4f}%, "
                    f"grass={pur['grass_pct']:.4f}%, red_bias={pur['red_bias_pct']:.4f}%, "
                    f"max(R-B)={pur['max_r_minus_b']:.4f}"
                )
                if pur["warm_pct"] > 0.0 or pur["grass_pct"] > 0.0 or pur["red_bias_pct"] > 0.0:
                    raise AssertionError(f"Aquatic purity violation in {k}: {pur}")

        # Save final 1280x720 lossless exact=True WebPs
        for k, im in ((wk, w_out), (pk, p_out)):
            assert im.size == (TARGET_W, TARGET_H), f"Unexpected size for {k}: {im.size}"
            out_path = MAPS_DIR / f"{k}.webp"
            sz = save_lossless_webp(im, out_path)
            print(f"  [Map] {out_path.relative_to(REPO_ROOT)}  {im.size[0]}x{im.size[1]}  {sz:,} bytes (lossless exact=True)")

        print(
            f"  [Alignment] {track}: raw_corr={stats['raw_unch_corr']:.5f}, "
            f"final_corr={stats['final_unch_corr']:.5f}, shift=({stats['raw_shift_dx']},{stats['raw_shift_dy']}), "
            f"bit_identical={stats['bit_identical_pct']:.1f}%, "
            f"colors=(wild:{stats['wild_unique_colors']}, paved:{stats['paved_unique_colors']})"
        )

    if args.qa_dir is not None:
        with open(ANCHORS_PATH, "r", encoding="utf-8") as f:
            anchors_all = json.load(f)
        build_qa_sheets(outputs, pair_stats, ocean_purity, anchors_all, args.qa_dir)

    print("ALL 4 AoE2 Option-A capital terrain masters built & verified successfully!")


if __name__ == "__main__":
    main()
