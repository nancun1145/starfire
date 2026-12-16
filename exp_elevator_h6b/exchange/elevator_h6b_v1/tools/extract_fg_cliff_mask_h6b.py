#!/usr/bin/env python3
"""
Starfire H6b — Pixel-Accurate Foreground Cliff/Palm/Bush Occlusion Mask Extractor for Shot 1.

Replaces H6's coarse blurred 3D ellipsoid mask (which dissolved the causeway into sandy surf)
with a deterministic pixel-exact mask segmented directly from the read-only painted matte:
  exp_elevator_h6/assets/mattes/h6_shot1_oil_coast_matte.png

Outputs:
  - exp_elevator_h6b/assets/masks/shot1_fg_painted_foliage_mask_720p.png
  - exp_elevator_h6b/assets/masks/shot1_fg_painted_foliage_mask_1080p.png
  - exp_elevator_h6b/assets/masks/shot1_fg_mask_audit.json
  - exp_elevator_h6b/deliverables/boards/h6b_shot1_fg_cliff_mask_overlay_verify.png
"""

from __future__ import annotations

import json
from collections import deque
from pathlib import Path
from typing import Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

SCRIPT_DIR = Path(__file__).resolve().parent
H6B_ROOT = SCRIPT_DIR.parent
REPO_ROOT = H6B_ROOT.parent
MATTE_S1 = REPO_ROOT / "exp_elevator_h6/assets/mattes/h6_shot1_oil_coast_matte.png"
H6_OLD_MASK_720 = REPO_ROOT / "exp_elevator_h6/deliverables/passes/shot1_720p_fg_cliff_mask_rgba.png"
MASKS_DIR = H6B_ROOT / "assets/masks"
BOARDS_DIR = H6B_ROOT / "deliverables/boards"


def load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    p = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    return ImageFont.truetype(p, size) if Path(p).exists() else ImageFont.load_default()


def extract_painted_fg_foliage_mask(matte_rgb: np.ndarray) -> Tuple[np.ndarray, dict]:
    """
    Segment ONLY the foreground lower-left palm fronds, tropical shrubs, and foreground rocky bank
    painted in exp_elevator_h6/assets/mattes/h6_shot1_oil_coast_matte.png.
    Strictly excludes the warm beige sandy beach and foaming turquoise surf!
    """
    H, W, _ = matte_rgb.shape
    r = matte_rgb[..., 0].astype(np.float32)
    g = matte_rgb[..., 1].astype(np.float32)
    b = matte_rgb[..., 2].astype(np.float32)
    lum = 0.299 * r + 0.587 * g + 0.114 * b

    yy, xx = np.meshgrid(np.arange(H, dtype=np.float32), np.arange(W, dtype=np.float32), indexing="ij")
    xf = xx / float(W)
    yf = yy / float(H)

    # Lower-left foreground tropical palm & bush foliage cluster (zero bleed onto beige sand/surf or mid-cliff rock!)
    roi = (
        (xf <= 0.230)
        & (yf >= 0.715 + 0.92 * np.maximum(0.0, xf - 0.015))
    )

    # Painted foliage & dark leaf-shadow signature vs bright warm sand / white surf:
    is_green_foliage = (
        (g >= b + 15.0)
        & (g >= r - 18.0)
        & (lum < 166.0)
        & ~((r > 168.0) & (g > 150.0) & (b > 100.0))
    )
    is_dark_foliage_shadow = (lum < 86.0) & (b < 82.0) & (r < 112.0)
    raw = roi & (is_green_foliage | is_dark_foliage_shadow)

    # Keep ONLY components connected to the bottom-left anchor corner (prevents stray sand pebbles!)
    vis = np.zeros((H, W), dtype=bool)
    q: deque = deque()
    for y in range(int(H * 0.72), H):
        if raw[y, 0]:
            vis[y, 0] = True
            q.append((y, 0))
    for x in range(0, int(W * 0.20)):
        if raw[H - 1, x] and not vis[H - 1, x]:
            vis[H - 1, x] = True
            q.append((H - 1, x))

    while q:
        cy, cx = q.popleft()
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            ny, nx = cy + dy, cx + dx
            if 0 <= ny < H and 0 <= nx < W and raw[ny, nx] and not vis[ny, nx]:
                vis[ny, nx] = True
                q.append((ny, nx))

    # Close tiny 1-2 px leaf-highlight pinholes inside foliage interior without inflating outer boundary onto sand!
    mask_u8 = (vis.astype(np.uint8) * 255)
    m_pil = Image.fromarray(mask_u8)
    closed = m_pil.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))
    # Fill tiny interior holes strictly enclosed by foliage (flood-fill exterior from top-right)
    c_arr = np.asarray(closed, dtype=np.uint8) > 128
    ext = np.zeros((H, W), dtype=bool)
    eq: deque = deque([(0, W - 1)])
    ext[0, W - 1] = True
    while eq:
        cy, cx = eq.popleft()
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = cy + dy, cx + dx
            if 0 <= ny < H and 0 <= nx < W and (not c_arr[ny, nx]) and (not ext[ny, nx]):
                ext[ny, nx] = True
                eq.append((ny, nx))
    filled = ~ext

    # Very crisp 0.9 px anti-alias edge (NO soft ghost blur!) so individual painted palm tips stay razor-sharp!
    alpha_pil = Image.fromarray((filled.astype(np.uint8) * 255)).filter(ImageFilter.GaussianBlur(radius=0.85))
    alpha = np.asarray(alpha_pil, dtype=np.uint8)

    # Quantitative verification: measure color stats INSIDE mask vs OUTSIDE boundary (1-6 px exterior ring)
    in_b = alpha > 200
    dil = np.asarray(Image.fromarray((in_b.astype(np.uint8) * 255)).filter(ImageFilter.MaxFilter(11))) > 128
    ring_out = dil & (~in_b) & (yf > 0.65)
    sand_leak = in_b & (r > 180.0) & (g > 165.0) & (b > 120.0)

    ys, xs = np.where(in_b)
    stats = {
        "resolution": [W, H],
        "foreground_foliage_px": int(np.count_nonzero(in_b)),
        "bbox_xyxy_px": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())] if len(xs) else [0, 0, 0, 0],
        "inside_mean_rgb": [round(float(matte_rgb[..., c][in_b].mean()), 1) for c in range(3)],
        "inside_mean_lum": round(float(lum[in_b].mean()), 1),
        "exterior_ring_mean_lum": round(float(lum[ring_out].mean()), 1) if np.any(ring_out) else 0.0,
        "boundary_lum_contrast_out_minus_in": round(float(lum[ring_out].mean() - lum[in_b].mean()), 1) if np.any(ring_out) else 0.0,
        "bright_sand_or_surf_leak_px": int(np.count_nonzero(sand_leak)),
        "bright_sand_leak_ratio_pct": round(100.0 * float(np.count_nonzero(sand_leak)) / max(1, int(np.count_nonzero(in_b))), 3),
    }
    return alpha, stats


def main() -> None:
    MASKS_DIR.mkdir(parents=True, exist_ok=True)
    BOARDS_DIR.mkdir(parents=True, exist_ok=True)

    matte_native = Image.open(MATTE_S1).convert("RGB")
    matte_720 = matte_native.resize((1280, 720), Image.Resampling.LANCZOS)
    matte_1080 = matte_native.resize((1920, 1080), Image.Resampling.LANCZOS)

    alpha_720, stats_720 = extract_painted_fg_foliage_mask(np.asarray(matte_720, dtype=np.uint8))
    alpha_1080, stats_1080 = extract_painted_fg_foliage_mask(np.asarray(matte_1080, dtype=np.uint8))

    # Save RGBA masks cleanly (RGB=white, A=alpha)
    def save_rgba_mask(a_u8: np.ndarray, out_p: Path) -> None:
        rgba = np.zeros((a_u8.shape[0], a_u8.shape[1], 4), dtype=np.uint8)
        rgba[..., :3] = 255
        rgba[..., 3] = a_u8
        Image.fromarray(rgba).save(out_p)

    save_rgba_mask(alpha_720, MASKS_DIR / "shot1_fg_painted_foliage_mask_720p.png")
    save_rgba_mask(alpha_1080, MASKS_DIR / "shot1_fg_painted_foliage_mask_1080p.png")

    # Compare against old H6 blurred ellipsoid mask on 720p
    old_m = np.asarray(Image.open(H6_OLD_MASK_720).convert("RGBA"))[..., 3]
    m720_arr = np.asarray(matte_720, dtype=np.uint8)
    r, g, b = m720_arr[..., 0].astype(np.float32), m720_arr[..., 1].astype(np.float32), m720_arr[..., 2].astype(np.float32)
    old_in = old_m > 128
    old_sand_leak = int(np.count_nonzero(old_in & (r > 180.0) & (g > 165.0) & (b > 120.0)))
    old_total = int(np.count_nonzero(old_in))

    audit = {
        "schema_version": "1.0.0",
        "source_matte": "exp_elevator_h6/assets/mattes/h6_shot1_oil_coast_matte.png",
        "h6_old_ellipsoid_mask_720p": {
            "total_px": old_total,
            "bright_sand_or_surf_leak_px": old_sand_leak,
            "bright_sand_leak_ratio_pct": round(100.0 * old_sand_leak / max(1, old_total), 2),
        },
        "h6b_exact_painted_contour_720p": stats_720,
        "h6b_exact_painted_contour_1080p": stats_1080,
    }
    (MASKS_DIR / "shot1_fg_mask_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Build side-by-side 1:1 lower-left verification board: Old H6 Ellipsoid Overlay vs New H6b Exact Contour Overlay!
    crop_box = (0, 360, 520, 720)
    cw, ch = 520, 360
    pad, top_h, cap_h = 16, 70, 34
    W_b = pad * 4 + cw * 3
    H_b = top_h + cap_h + ch + pad * 2
    board = Image.new("RGB", (W_b, H_b), (11, 15, 24))
    dr = ImageDraw.Draw(board)
    ft = load_font(20, bold=True)
    fs = load_font(13, bold=False)
    fl = load_font(14, bold=True)

    dr.text((pad, 12), "H6b Shot 1 Foreground Cliff/Palm Mask Verification (1:1 Lower-Left Crop — Zero Matte Modification)", fill=(236, 241, 248), font=ft)
    dr.text((pad, 40), f"Old H6 Ellipsoid Sand/Surf Leak = {old_sand_leak:,} px ({audit['h6_old_ellipsoid_mask_720p']['bright_sand_leak_ratio_pct']}%)  |  New H6b Painted Contour Sand/Surf Leak = {stats_720['bright_sand_or_surf_leak_px']} px ({stats_720['bright_sand_leak_ratio_pct']}%)", fill=(162, 180, 206), font=fs)

    def make_overlay(base_rgb: np.ndarray, mask_a: np.ndarray, tint: Tuple[int, int, int], edge_col: Tuple[int, int, int]) -> Image.Image:
        m = mask_a.astype(np.float32) / 255.0
        vis = base_rgb.astype(np.float32) * (1.0 - m[..., None] * 0.42) + np.array(tint, np.float32)[None, None, :] * (m[..., None] * 0.42)
        # 2px exterior contour
        b_bin = (mask_a > 128).astype(np.uint8) * 255
        d1 = np.asarray(Image.fromarray(b_bin).filter(ImageFilter.MaxFilter(5))) > 128
        e1 = np.asarray(Image.fromarray(b_bin).filter(ImageFilter.MinFilter(3))) > 128
        edge = d1 & (~e1)
        vis[edge] = np.array(edge_col, np.float32)
        return Image.fromarray(np.rint(np.clip(vis, 0, 255)).astype(np.uint8)).crop(crop_box)

    p1 = make_overlay(m720_arr, old_m, (236, 70, 70), (255, 110, 110))
    p2 = make_overlay(m720_arr, alpha_720, (54, 210, 130), (80, 255, 220))
    p3 = Image.fromarray(np.repeat(alpha_720[..., None], 3, axis=2)).crop(crop_box)

    panels = [
        (p1, f"OLD H6 · Smooth Ellipsoid (Leaks {old_sand_leak:,} px onto sand/surf!)", (236, 86, 86)),
        (p2, f"NEW H6b · Exact Painted Palm/Bush Contour (Leak = {stats_720['bright_sand_or_surf_leak_px']} px)", (78, 198, 134)),
        (p3, "NEW H6b · Crisp 0.85 px Anti-Aliased Alpha Silhouette (1:1)", (72, 168, 246)),
    ]
    y0 = top_h + pad
    for ci, (im_p, lbl, bar) in enumerate(panels):
        x0 = pad + ci * (cw + pad)
        dr.rectangle([x0 - 1, y0 - 1, x0 + cw + 1, y0 + cap_h + ch + 1], fill=(18, 24, 38), outline=(54, 72, 102))
        dr.rectangle([x0, y0, x0 + 6, y0 + cap_h], fill=bar)
        dr.text((x0 + 12, y0 + 8), lbl, fill=(236, 241, 248), font=fl)
        board.paste(im_p, (x0, y0 + cap_h))

    board.save(BOARDS_DIR / "h6b_shot1_fg_cliff_mask_overlay_verify.png")
    print(f"[H6b FG Mask] Old H6 sand leak={old_sand_leak} px ({audit['h6_old_ellipsoid_mask_720p']['bright_sand_leak_ratio_pct']}%) -> New H6b leak={stats_720['bright_sand_or_surf_leak_px']} px ({stats_720['bright_sand_leak_ratio_pct']}%) | contrast={stats_720['boundary_lum_contrast_out_minus_in']} lum")


if __name__ == "__main__":
    main()
