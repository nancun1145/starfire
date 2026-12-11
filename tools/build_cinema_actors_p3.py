#!/usr/bin/env python3
"""
Phase 3 Living Actors Sprite Sheet Builder — Track A Whitebox + NB3 Mode 2 + 2x Neural SR
==========================================================================================
Zero Optical Flow — strictly discrete native painted keyframes!

Builds:
  1. assets/scenes_e/bronze_land_cinema_exp/actors/l3_dock_porters_8f.webp + .json
     - 1280x320 (8 cols x 2 rows, 160x160/cell), lossless RGBA WebP (exact=True)
     - Row 0: amphora_porter (F0..F5 strict L/R walk + F6..F7 single-hand shoulder idle)
     - Row 1: crate_sailor   (F0..F5 strict L/R walk + F6..F7 horizontal-crate idle)
     - Anchor: [80, 150], maxFootYDriftPx == 0

  2. assets/scenes_e/bronze_land_cinema_exp/hd2k/l3_dock_porters_8f_2k.webp
     - 2560x640 (8 cols x 2 rows, 320x320/cell), 2x Neural SR via
       2xNomosUni_compact_otf_medium.onnx (per-cell padded RGB SR with low-freq color
       lock + neural 2x alpha SR + per-cell Voronoi bleed, < 450 KB, exact=True)
     - Registered via "image2k": "../hd2k/l3_dock_porters_8f_2k.webp" in l3_dock_porters_8f.json

  3. assets/scenes_e/bronze_land_cinema_exp/actors/l2_smiths_6f.webp + .json
     - 896x256 (7 cols x 2 rows, 128x128/cell), lossless RGBA WebP (exact=True)
     - Row 0: anvil_smith (F0..F5 full dynamic hammering arc [strikeFrame=3] + F6 idle)
     - Row 1: ore_hauler  (F0..F5 strict L/R walk + F6 dedicated neutral standing idle)
     - Anchor: [64, 120], maxFootYDriftPx == 0

Usage:
  python3 tools/build_cinema_actors_p3.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image, ImageDraw
from scipy import ndimage

# ==============================================================================
# Paths & Constants
# ==============================================================================
REPO_ROOT = Path("/home/antigravity/nancun1145/starfire")
EXP_DIR = REPO_ROOT / "assets/scenes_e/bronze_land_cinema_exp"
ACTORS_DIR = EXP_DIR / "actors"
HD2K_DIR = EXP_DIR / "hd2k"
L3_BASE_PATH = EXP_DIR / "l3_river_clean/base.webp"
L2_BASE_WILD_PATH = REPO_ROOT / "assets/scenes_e/bronze_land/base_wild.webp"
L2_INDUSTRY_CLEAN_PATH = EXP_DIR / "l2_industry_clean_people.webp"
L2_INDUSTRY_RECT = (74, 312, 566, 257)

SCRATCH_ROOT = Path(
    "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/"
    "cd101027-ebc2-4c3d-b970-556cc25bd8b9/scratch/p3_fix_s2"
)
WB_DIR = SCRATCH_ROOT / "whitebox"
NB3_DIR = SCRATCH_ROOT / "nb3_raw"
QA_DIR = SCRATCH_ROOT / "qa"

SR_MODEL_PATH = Path(
    "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/"
    "cd101027-ebc2-4c3d-b970-556cc25bd8b9/scratch/hd2k_qa/models/"
    "2xNomosUni_compact_otf_medium.onnx"
)


# ==============================================================================
# Core Alpha Matting (Pure-White Guided Unmixing -> Zero White Fringes!)
# ==============================================================================
def slice_2x2_grid(img: np.ndarray) -> List[np.ndarray]:
    h, w = img.shape[:2]
    hh, hw = h // 2, w // 2
    return [
        img[0:hh, 0:hw].copy(),
        img[0:hh, hw:w].copy(),
        img[hh:h, 0:hw].copy(),
        img[hh:h, hw:w].copy(),
    ]


def align_whitebox_mask(nb_fg_coarse: np.ndarray, wb_mask: np.ndarray, max_shift: int = 24) -> Tuple[np.ndarray, int, int]:
    """Find best rigid integer (dx, dy) aligning Blender whitebox mask onto NB3 coarse fg."""
    h, w = wb_mask.shape
    # Downsample 2x for fast coarse correlation search
    a = cv2.resize(nb_fg_coarse.astype(np.float32), (w // 2, h // 2), interpolation=cv2.INTER_AREA)
    b = cv2.resize(wb_mask.astype(np.float32), (w // 2, h // 2), interpolation=cv2.INTER_AREA)
    best_score = -1.0
    best_dx, best_dy = 0, 0
    ms = max_shift // 2
    for dy in range(-ms, ms + 1):
        for dx in range(-ms, ms + 1):
            shifted = np.roll(np.roll(b, dy, axis=0), dx, axis=1)
            score = float((a * shifted).sum())
            if score > best_score:
                best_score = score
                best_dx, best_dy = dx * 2, dy * 2
    aligned = np.zeros_like(wb_mask)
    y_src0 = max(0, -best_dy)
    y_src1 = min(h, h - best_dy)
    x_src0 = max(0, -best_dx)
    x_src1 = min(w, w - best_dx)
    aligned[y_src0 + best_dy : y_src1 + best_dy, x_src0 + best_dx : x_src1 + best_dx] = wb_mask[
        y_src0:y_src1, x_src0:x_src1
    ]
    return aligned, best_dx, best_dy


def extract_white_cell(
    cell_rgb: np.ndarray,
    wb_mask_u8: Optional[np.ndarray] = None,
    min_comp_area: int = 28,
) -> np.ndarray:
    """
    Studio-grade white-background matting guided by the aligned Blender whitebox silhouette:
      1. Flood-fills pure white (#FFFFFF) background from borders + interior pure-white gaps
         (between legs, under arms, amphora handles, smith tongs/anvil) while shielding the
         eroded interior of the character so warm linen highlights NEVER poke holes.
      2. Estimates clean foreground color F_vor via Voronoi EDT from interior core.
      3. Solves closed-form alpha projection onto (B - F_vor) on the 3px boundary band.
      4. Performs full white-decontamination unmixing + Voronoi RGB bleed so ZERO white
         fringe remains even against dark slate #161B22 or night-lit dock wood!
    """
    h, w, _ = cell_rgb.shape
    rgb = cell_rgb.astype(np.float32)
    bg_rgb = np.array([255.0, 255.0, 255.0], dtype=np.float32)

    min_c = rgb.min(axis=-1)
    max_c = rgb.max(axis=-1)
    sat = max_c - min_c
    dist_w = np.linalg.norm(bg_rgb[None, None, :] - rgb, axis=-1)

    # Coarse foreground for aligning whitebox guide
    coarse_fg = (min_c < 236.0) | (sat > 16.0)
    wb_inner_shield = np.zeros((h, w), dtype=bool)
    wb_bg_guide = np.zeros((h, w), dtype=bool)
    if wb_mask_u8 is not None:
        wb_bin = wb_mask_u8 > 128
        wb_aligned, _, _ = align_whitebox_mask(coarse_fg, wb_bin, max_shift=28)
        struct5 = ndimage.generate_binary_structure(2, 2)
        wb_inner_shield = ndimage.binary_erosion(wb_aligned, structure=struct5, iterations=5)
        wb_bg_guide = ~wb_aligned

    # Candidate white background pixels (generous enough to bridge mild JPEG ringing,
    # and slightly wider inside known 3D geometric whitebox holes like amphora handles!)
    bg_cand = ((min_c > 234.0) & (sat < 18.0) & (dist_w < 34.0)) | (
        wb_bg_guide & (min_c > 205.0) & (sat < 34.0) & (dist_w < 75.0)
    )

    # Seed from outer cell border + unmistakable pure-white interior gaps (legs/handles/tongs)
    seeds = np.zeros((h, w), dtype=bool)
    seeds[0, :] = bg_cand[0, :]
    seeds[-1, :] = bg_cand[-1, :]
    seeds[:, 0] = bg_cand[:, 0]
    seeds[:, -1] = bg_cand[:, -1]

    # Interior holes: ultra-pure white outside eroded core, OR bright neutral gap confirmed by 3D whitebox hole!
    pure_white_hole = (
        ((min_c > 246.0) & (sat < 9.0) & (~wb_inner_shield))
        | ((min_c > 252.0) & (sat < 5.0))
        | (wb_bg_guide & (min_c > 212.0) & (sat < 30.0))
    )
    seeds |= pure_white_hole

    # Connected component flood-fill of bg_cand from seeds
    labeled, num = ndimage.label(bg_cand)
    if num > 0:
        seed_labels = np.unique(labeled[seeds])
        seed_labels = seed_labels[seed_labels > 0]
        bg_hard = np.isin(labeled, seed_labels)
    else:
        bg_hard = np.zeros((h, w), dtype=bool)

    struct3 = ndimage.generate_binary_structure(2, 2)
    bg_dil1 = ndimage.binary_dilation(bg_hard, structure=struct3, iterations=1)
    bg_dil2 = ndimage.binary_dilation(bg_hard, structure=struct3, iterations=2)
    bg_dil3 = ndimage.binary_dilation(bg_hard, structure=struct3, iterations=3)
    bg_ero1 = ndimage.binary_erosion(bg_hard, structure=struct3, iterations=1)

    # Clean interior foreground core (zero white contamination)
    fg_clean = (~bg_dil2) & (dist_w > 30.0)
    if not np.any(fg_clean):
        fg_clean = ~bg_hard

    _, nearest_idx = ndimage.distance_transform_edt(~fg_clean, return_indices=True)
    fg_voronoi = rgb[nearest_idx[0], nearest_idx[1]]

    # Alpha matte via closed-form projection onto (F_vor - B) along the 3px edge band
    alpha = np.ones((h, w), dtype=np.float32)
    alpha[bg_hard] = 0.0

    edge_band = bg_dil3 & (~bg_ero1)
    diff_fb = fg_voronoi - bg_rgb[None, None, :]
    diff_cb = rgb - bg_rgb[None, None, :]
    denom = np.sum(diff_fb * diff_fb, axis=-1) + 1e-6
    proj_a = np.clip(np.sum(diff_cb * diff_fb, axis=-1) / denom, 0.0, 1.0)
    # Tighten [0.10, 0.93] -> [0.0, 1.0] to cleanly remove JPEG edge white mist
    proj_a = np.clip((proj_a - 0.10) / 0.83, 0.0, 1.0)
    alpha[edge_band] = proj_a[edge_band]

    # Kill any stray pale fringe pixels directly in bg_hard
    alpha[bg_hard & (dist_w < 22.0)] = 0.0

    # Decontaminate white-blended RGB in edge band (unmix C = a*F + (1-a)*B -> blend cleanly to F_vor)
    out_rgb = rgb.copy()
    safe_a = np.maximum(alpha, 0.25)[..., None]
    unmixed = np.clip((rgb - (1.0 - alpha[..., None]) * bg_rgb[None, None, :]) / safe_a, 0.0, 255.0)
    # Blend unmixed toward clean Voronoi FG as alpha decreases below 0.92
    w_vor = np.clip((0.92 - alpha) / 0.45, 0.0, 1.0)[..., None]
    clean_edge = unmixed * (1.0 - w_vor) + fg_voronoi * w_vor
    out_rgb = np.where(edge_band[..., None], clean_edge, out_rgb)

    # Extra safeguard: any outer-edge pixel brighter than both its Voronoi neighbor and lum > 195 gets pulled to Voronoi
    edge_lum = 0.2126 * out_rgb[..., 0] + 0.7152 * out_rgb[..., 1] + 0.0722 * out_rgb[..., 2]
    vor_lum = 0.2126 * fg_voronoi[..., 0] + 0.7152 * fg_voronoi[..., 1] + 0.0722 * fg_voronoi[..., 2]
    bright_halo = edge_band & (alpha < 0.96) & (edge_lum > vor_lum + 14.0)
    out_rgb[bright_halo] = fg_voronoi[bright_halo]

    # Prune tiny disconnected JPEG dust speckles
    fg_bin = alpha > 0.15
    comp_lbl, comp_n = ndimage.label(fg_bin)
    if comp_n > 1:
        sizes = ndimage.sum(fg_bin, comp_lbl, range(1, comp_n + 1))
        for cid, sz in enumerate(sizes, start=1):
            if sz < min_comp_area:
                alpha[comp_lbl == cid] = 0.0

    # Immediate Voronoi bleed into alpha < 0.30 before downscaling
    solid = alpha >= 0.55
    if np.any(solid):
        _, idx2 = ndimage.distance_transform_edt(~solid, return_indices=True)
        out_rgb = np.where((alpha < 0.30)[..., None], out_rgb[idx2[0], idx2[1]], out_rgb)

    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[..., :3] = np.clip(np.round(out_rgb), 0, 255).astype(np.uint8)
    rgba[..., 3] = np.clip(np.round(alpha * 255.0), 0, 255).astype(np.uint8)
    return rgba


def voronoi_bleed_rgba(rgba: np.ndarray, solid_thresh: int = 128) -> np.ndarray:
    """Propagate nearest solid opaque RGB outward into all transparent/faint pixels."""
    out = rgba.copy()
    a = out[..., 3]
    solid = a >= solid_thresh
    if not np.any(solid):
        return out
    _, idx = ndimage.distance_transform_edt(~solid, return_indices=True)
    nearest_rgb = out[idx[0], idx[1], :3]
    zero_mask = a == 0
    faint_mask = (a > 0) & (a < 56)
    out[zero_mask, :3] = nearest_rgb[zero_mask]
    if np.any(faint_mask):
        t = (a[faint_mask].astype(np.float32) / 56.0)[:, None]
        out[faint_mask, :3] = np.clip(
            np.round(
                out[faint_mask, :3].astype(np.float32) * t
                + nearest_rgb[faint_mask].astype(np.float32) * (1.0 - t)
            ),
            0,
            255,
        ).astype(np.uint8)
    return out


def downscale_rgba_premul(rgba: np.ndarray, scale: float) -> np.ndarray:
    """Premultiplied INTER_AREA downscale (zero white/dark edge halo) + clean unpremul + Voronoi bleed."""
    h, w, _ = rgba.shape
    nw = max(4, int(round(w * scale)))
    nh = max(4, int(round(h * scale)))
    a = rgba[..., 3:4].astype(np.float32) / 255.0
    rgb_pre = rgba[..., :3].astype(np.float32) * a

    interp = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LANCZOS4
    rgb_pre_ds = cv2.resize(rgb_pre, (nw, nh), interpolation=interp)
    a_ds = np.clip(cv2.resize(a[..., 0], (nw, nh), interpolation=interp), 0.0, 1.0)

    # Clean tiny alpha noise at floor/ceiling
    a_ds[a_ds < 0.025] = 0.0
    a_ds[a_ds > 0.985] = 1.0

    rgb_out = np.zeros((nh, nw, 3), dtype=np.float32)
    nz = a_ds > 0.04
    rgb_out[nz] = np.clip(rgb_pre_ds[nz] / a_ds[nz, None], 0.0, 255.0)

    out = np.zeros((nh, nw, 4), dtype=np.uint8)
    out[..., :3] = np.clip(np.round(rgb_out), 0, 255).astype(np.uint8)
    out[..., 3] = np.clip(np.round(a_ds * 255.0), 0, 255).astype(np.uint8)
    return voronoi_bleed_rgba(out, solid_thresh=128)


# ==============================================================================
# Row Builders (Uniform Global Scale + Exact Foot-Lock + Anvil X-Lock)
# ==============================================================================
def load_actor_raw_cells(actor_id: str, n_frames: int) -> List[np.ndarray]:
    """Load and matte n_frames cells from Batch A + Batch B 2x2 NB3 grids."""
    nb_a = np.array(Image.open(NB3_DIR / f"{actor_id}_batchA.jpg").convert("RGB"))
    nb_b = np.array(Image.open(NB3_DIR / f"{actor_id}_batchB.jpg").convert("RGB"))
    mk_a = np.array(Image.open(WB_DIR / f"wb_{actor_id}_batchA_mask.png").convert("L"))
    mk_b = np.array(Image.open(WB_DIR / f"wb_{actor_id}_batchB_mask.png").convert("L"))

    rgb_cells = slice_2x2_grid(nb_a) + slice_2x2_grid(nb_b)
    mk_cells = slice_2x2_grid(mk_a) + slice_2x2_grid(mk_b)

    matted = []
    for i in range(n_frames):
        matted.append(extract_white_cell(rgb_cells[i], mk_cells[i]))
    return matted


def measure_solid_bbox(rgba: np.ndarray, thresh: int = 128) -> Tuple[int, int, int, int]:
    ys, xs = np.where(rgba[..., 3] >= thresh)
    if len(ys) == 0:
        return 0, 0, 0, 0
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


def compute_walker_center_x(rgba: np.ndarray, mode: str) -> float:
    """
    Compute rock-steady horizontal body center so head/torso NEVER wobbles left-right
    across walk & idle frames even as feet stride or carried props protrude forward.
    """
    x0, y0, x1, y1 = measure_solid_bbox(rgba, 128)
    h = max(1, y1 - y0)
    mask = rgba[..., 3] >= 128
    if mode == "head_band":
        # Top 5%..22% = pure head/neck band (ideal for crate_sailor & ore_hauler!)
        band = mask[y0 + int(h * 0.05) : y0 + int(h * 0.22), :]
        ys, xs = np.where(band)
        if len(xs) > 10:
            return float(np.median(xs))
    elif mode == "torso_core":
        # 26%..46% = chest/waist band (ideal for amphora_porter whose amphora sits on shoulder!)
        band = mask[y0 + int(h * 0.28) : y0 + int(h * 0.48), :]
        ys, xs = np.where(band)
        if len(xs) > 10:
            return float(np.median(xs))
    ys, xs = np.where(mask)
    return float(np.median(xs)) if len(xs) else rgba.shape[1] * 0.5


def build_walker_row(
    actor_id: str,
    n_frames: int,
    cell_w: int,
    cell_h: int,
    anchor_x: int,
    anchor_y: int,
    target_char_h: float,
    center_mode: str,
    ref_height_indices: List[int],
) -> Tuple[List[np.ndarray], Dict]:
    """
    Build a uniform-scale, foot-locked walker row (zero prop size pumping, zero foot drift!).
    Uses a SINGLE uniform global scale across all frames of this actor so amphora/crate/basket
    stay rock-steady while preserving authentic physical walk head-bob!
    """
    raw_cells = load_actor_raw_cells(actor_id, n_frames)

    # Measure raw heights on reference frames to pick ONE uniform global scale
    raw_heights = []
    for i in ref_height_indices:
        _, y0, _, y1 = measure_solid_bbox(raw_cells[i], 128)
        raw_heights.append(y1 - y0 + 1)
    med_raw_h = float(np.median(raw_heights))
    global_scale = target_char_h / med_raw_h

    # Ensure tallest frame still has clean top margin (>= 4px)
    max_raw_h = max(measure_solid_bbox(c, 128)[3] - measure_solid_bbox(c, 128)[1] + 1 for c in raw_cells)
    if max_raw_h * global_scale > anchor_y - 4:
        global_scale = (anchor_y - 4) / max_raw_h

    out_cells = []
    foot_ys = []
    char_hs = []
    white_edge_leaks = 0
    lums = []
    all_fg_rgbs = []

    for idx, raw in enumerate(raw_cells):
        ds = downscale_rgba_premul(raw, global_scale)
        x0, y0, x1, y1 = measure_solid_bbox(ds, 128)
        cx = compute_walker_center_x(ds, center_mode)

        # Place strictly so foot bottom y1 lands EXACTLY on anchor_y and cx lands on anchor_x!
        dx = int(round(anchor_x - cx))
        dy = int(anchor_y - y1)

        canvas = np.zeros((cell_h, cell_w, 4), dtype=np.uint8)
        dh, dw = ds.shape[:2]
        # Copy overlapping region
        src_x0 = max(0, -dx)
        src_y0 = max(0, -dy)
        dst_x0 = max(0, dx)
        dst_y0 = max(0, dy)
        copy_w = min(dw - src_x0, cell_w - dst_x0)
        copy_h = min(dh - src_y0, cell_h - dst_y0)
        canvas[dst_y0 : dst_y0 + copy_h, dst_x0 : dst_x0 + copy_w] = ds[
            src_y0 : src_y0 + copy_h, src_x0 : src_x0 + copy_w
        ]
        # Per-cell Voronoi bleed so adjacent atlas cells NEVER leak into one another!
        canvas = voronoi_bleed_rgba(canvas, solid_thresh=128)

        # Verify exact foot lock!
        fx0, fy0, fx1, fy1 = measure_solid_bbox(canvas, 128)
        foot_ys.append(fy1)
        char_hs.append(fy1 - fy0 + 1)

        # Check for any bright white-fringe leak on outer boundary pixels
        a = canvas[..., 3]
        fg_m = a >= 200
        edge_m = (a > 24) & (a < 220)
        if np.any(edge_m):
            er = canvas[edge_m, :3].astype(np.float32)
            white_edge_leaks += int(((er.min(axis=-1) > 230) & ((er.max(axis=-1) - er.min(axis=-1)) < 18)).sum())
        if np.any(fg_m):
            fg = canvas[fg_m, :3].astype(np.float32)
            all_fg_rgbs.append(fg)
            lum = 0.2126 * fg[:, 0] + 0.7152 * fg[:, 1] + 0.0722 * fg[:, 2]
            lums.append(float(lum.mean()))

        out_cells.append(canvas)

    drift = max(foot_ys) - min(foot_ys)
    assert drift == 0 and foot_ys[0] == anchor_y, f"{actor_id} foot lock failed: {foot_ys} vs anchor_y={anchor_y}"
    all_fg = np.concatenate(all_fg_rgbs, axis=0)
    stats = {
        "nFrames": n_frames,
        "globalScale": round(global_scale, 4),
        "charHeightPx": int(round(float(np.median(char_hs)))),
        "frameHeights": char_hs,
        "footYs": foot_ys,
        "maxFootYDriftPx": int(drift),
        "meanRgb": [round(float(v), 1) for v in all_fg.mean(axis=0)],
        "meanLum": round(float(np.mean(lums)), 1),
        "whiteEdgeLeakPx": int(white_edge_leaks),
    }
    return out_cells, stats


def build_anvil_smith_row(
    actor_id: str,
    n_frames: int,
    cell_w: int,
    cell_h: int,
    anchor_x: int,
    anchor_y: int,
) -> Tuple[List[np.ndarray], Dict]:
    """
    Build the 7-frame anvil_smith row with:
      - ONE uniform global scale chosen so peak overhead hammer (F1) fits cleanly with
        top headroom (>= 5px) while smith body height matches ~94px (matching L2 scale!)
      - STRICT pixel-exact ANVIL X-LOCK and FOOT/ANVIL Y-LOCK across ALL 7 frames!
    """
    raw_cells = load_actor_raw_cells(actor_id, n_frames)

    # Measure max total vertical span across all 7 frames (F1 overhead hammer!)
    max_span = max(measure_solid_bbox(c, 128)[3] - measure_solid_bbox(c, 128)[1] + 1 for c in raw_cells)
    global_scale = (anchor_y - 5.0) / max_span  # Leaves clean 5px headroom on F1!

    # Downscale all cells uniformly and find exact anvil right-edge X (bottom 35% of frame = anvil pedestal!)
    ds_cells = [downscale_rgba_premul(c, global_scale) for c in raw_cells]
    anvil_right_xs = []
    foot_bot_ys = []
    for ds in ds_cells:
        x0, y0, x1, y1 = measure_solid_bbox(ds, 128)
        foot_bot_ys.append(y1)
        # Bottom 35% of silhouette's rightmost solid pixel = exact anvil pedestal right edge!
        ped_band = ds[max(0, y1 - 36) : y1 + 1, :, 3] >= 128
        _, pxs = np.where(ped_band)
        anvil_right_xs.append(int(pxs.max()))

    # Choose target anvil right-edge X so whole assembly (smith + anvil) is well-centered around anchor_x
    # Using F6 (idle) horizontal bounds as visual balance reference:
    f6_x0, _, f6_x1, _ = measure_solid_bbox(ds_cells[-1], 128)
    # Center the smith+anvil composition horizontally in cell_w (with generous left space for F1 hammer backswing!)
    # Check F1 left extent relative to anvil right edge!
    f1_x0, _, _, _ = measure_solid_bbox(ds_cells[1], 128)
    max_left_reach = max(anvil_right_xs[i] - measure_solid_bbox(ds_cells[i], 128)[0] for i in range(n_frames))
    # Target anvil right edge inside 128px cell: leave >= 6px margin on right and >= 6px on left of F1!
    target_anvil_right_x = min(cell_w - 10, max(max_left_reach + 8, anchor_x + 42))

    out_cells = []
    foot_ys = []
    anvil_xs_final = []
    white_edge_leaks = 0
    lums = []
    all_fg_rgbs = []

    for idx, ds in enumerate(ds_cells):
        dx = int(target_anvil_right_x - anvil_right_xs[idx])
        dy = int(anchor_y - foot_bot_ys[idx])

        canvas = np.zeros((cell_h, cell_w, 4), dtype=np.uint8)
        dh, dw = ds.shape[:2]
        src_x0 = max(0, -dx)
        src_y0 = max(0, -dy)
        dst_x0 = max(0, dx)
        dst_y0 = max(0, dy)
        copy_w = min(dw - src_x0, cell_w - dst_x0)
        copy_h = min(dh - src_y0, cell_h - dst_y0)
        canvas[dst_y0 : dst_y0 + copy_h, dst_x0 : dst_x0 + copy_w] = ds[
            src_y0 : src_y0 + copy_h, src_x0 : src_x0 + copy_w
        ]
        canvas = voronoi_bleed_rgba(canvas, solid_thresh=128)

        fx0, fy0, fx1, fy1 = measure_solid_bbox(canvas, 128)
        foot_ys.append(fy1)
        ped_band = canvas[max(0, fy1 - 36) : fy1 + 1, :, 3] >= 128
        _, pxs = np.where(ped_band)
        anvil_xs_final.append(int(pxs.max()))

        a = canvas[..., 3]
        fg_m = a >= 200
        edge_m = (a > 24) & (a < 220)
        if np.any(edge_m):
            er = canvas[edge_m, :3].astype(np.float32)
            white_edge_leaks += int(((er.min(axis=-1) > 230) & ((er.max(axis=-1) - er.min(axis=-1)) < 18)).sum())
        if np.any(fg_m):
            fg = canvas[fg_m, :3].astype(np.float32)
            all_fg_rgbs.append(fg)
            lum = 0.2126 * fg[:, 0] + 0.7152 * fg[:, 1] + 0.0722 * fg[:, 2]
            lums.append(float(lum.mean()))

        out_cells.append(canvas)

    # Standing smith body height from F6 (feet to top of head!)
    _, f6_y0, _, f6_y1 = measure_solid_bbox(out_cells[6], 128)
    smith_body_h = int(f6_y1 - f6_y0 + 1)

    drift_y = max(foot_ys) - min(foot_ys)
    drift_anvil_x = max(anvil_xs_final) - min(anvil_xs_final)
    assert drift_y == 0 and foot_ys[0] == anchor_y, f"anvil_smith Y drift: {foot_ys}"
    assert drift_anvil_x == 0, f"anvil_smith anvil X drift: {anvil_xs_final}"

    all_fg = np.concatenate(all_fg_rgbs, axis=0)
    stats = {
        "nFrames": n_frames,
        "globalScale": round(global_scale, 4),
        "charHeightPx": smith_body_h,
        "footYs": foot_ys,
        "maxFootYDriftPx": int(drift_y),
        "anvilRightXs": anvil_xs_final,
        "maxAnvilXDriftPx": int(drift_anvil_x),
        "meanRgb": [round(float(v), 1) for v in all_fg.mean(axis=0)],
        "meanLum": round(float(np.mean(lums)), 1),
        "whiteEdgeLeakPx": int(white_edge_leaks),
    }
    return out_cells, stats


def assemble_atlas_per_cell(rows: List[List[np.ndarray]], cell_w: int, cell_h: int) -> np.ndarray:
    """Pack pre-Voronoi-bled cells strictly without bleeding across cell boundaries."""
    num_rows = len(rows)
    num_cols = len(rows[0])
    atlas = np.zeros((num_rows * cell_h, num_cols * cell_w, 4), dtype=np.uint8)
    for r, row_cells in enumerate(rows):
        for c, cell in enumerate(row_cells):
            atlas[r * cell_h : (r + 1) * cell_h, c * cell_w : (c + 1) * cell_w] = cell
    return atlas


def save_webp_verified(atlas: np.ndarray, out_path: Path, lossless: bool = True, quality: int = 92) -> int:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.fromarray(atlas, mode="RGBA")
    if lossless:
        im.save(out_path, format="WEBP", lossless=True, exact=True, quality=100, method=6)
    else:
        im.save(out_path, format="WEBP", lossless=False, exact=True, quality=quality, alpha_quality=100, method=6)
    # Verify exact=True preserved Voronoi RGB under alpha==0
    chk = np.array(Image.open(out_path).convert("RGBA"))
    zero_rgb = chk[chk[..., 3] == 0, :3]
    nonzero_pct = float((zero_rgb.sum(axis=-1) > 0).mean() * 100.0) if len(zero_rgb) > 0 else 100.0
    assert nonzero_pct > 99.0, f"Voronoi bleed lost in {out_path}! nonzero={nonzero_pct:.2f}%"
    return out_path.stat().st_size


# ==============================================================================
# 2x Neural Super-Resolution for L3 Dock Porters (Per-Cell Padded ONNX SR!)
# ==============================================================================
class NeuralUpscaler2x:
    def __init__(self, model_path: Path) -> None:
        sess_opts = ort.SessionOptions()
        sess_opts.intra_op_num_threads = min(os.cpu_count() or 2, 4)
        sess_opts.inter_op_num_threads = 1
        sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.sess = ort.InferenceSession(
            str(model_path), sess_options=sess_opts, providers=["CPUExecutionProvider"]
        )
        self.in_name = self.sess.get_inputs()[0].name
        self.out_name = self.sess.get_outputs()[0].name

    def _run(self, rgb_u8: np.ndarray) -> np.ndarray:
        x = np.transpose(rgb_u8.astype(np.float32) * (1.0 / 255.0), (2, 0, 1))[None, ...]
        y = self.sess.run([self.out_name], {self.in_name: x})[0]
        return np.clip(np.transpose(y[0].astype(np.float32), (1, 2, 0)) * 255.0, 0.0, 255.0)

    def upscale_cell_rgba_2x(self, cell_rgba: np.ndarray, pad: int = 24) -> np.ndarray:
        """
        Upscale a single Voronoi-bled 160x160 cell to 320x320 using 2xNomosUni_compact_otf_medium.onnx:
          - Reflect-padded per-cell RGB 2x neural SR + low-freq color lock (sigma=10)
          - Neural 2x alpha SR locked strictly to interior solid / exterior zero regions
          - Final per-cell Voronoi RGB bleed into alpha == 0
        """
        h, w, _ = cell_rgba.shape
        rgb_in = cell_rgba[..., :3]
        a_in = cell_rgba[..., 3]

        # 1. RGB 2x neural SR with reflect padding (zero neighbor-cell bleed!)
        padded_rgb = cv2.copyMakeBorder(rgb_in, pad, pad, pad, pad, cv2.BORDER_REFLECT_101)
        sr_pad = self._run(padded_rgb)
        sr_rgb = sr_pad[pad * 2 : (pad + h) * 2, pad * 2 : (pad + w) * 2]

        # Low-frequency color lock against Lanczos4 2x (preserves exact Style E color/exposure!)
        l4_rgb = cv2.resize(rgb_in.astype(np.float32), (w * 2, h * 2), interpolation=cv2.INTER_LANCZOS4)
        low_l4 = cv2.GaussianBlur(l4_rgb, (0, 0), 10.0, borderType=cv2.BORDER_REFLECT_101)
        low_sr = cv2.GaussianBlur(sr_rgb, (0, 0), 10.0, borderType=cv2.BORDER_REFLECT_101)
        sr_locked = np.clip(np.rint(sr_rgb + (low_l4 - low_sr)), 0, 255).astype(np.uint8)

        # 2. Neural 2x alpha SR (eliminates stair-stepping while locking exact silhouette bounds)
        a_cubic = np.clip(
            cv2.resize(a_in.astype(np.float32), (w * 2, h * 2), interpolation=cv2.INTER_CUBIC),
            0.0,
            255.0,
        )
        a_pad = cv2.copyMakeBorder(a_in, pad, pad, pad, pad, cv2.BORDER_REFLECT_101)
        a3 = np.repeat(a_pad[:, :, None], 3, axis=2)
        a_sr_full = self._run(a3)[:, :, 0]
        a_sr = a_sr_full[pad * 2 : (pad + h) * 2, pad * 2 : (pad + w) * 2]
        low_c = cv2.GaussianBlur(a_cubic, (0, 0), 6.0, borderType=cv2.BORDER_REFLECT_101)
        low_s = cv2.GaussianBlur(a_sr, (0, 0), 6.0, borderType=cv2.BORDER_REFLECT_101)
        a_out = np.clip(a_sr + (low_c - low_s), 0.0, 255.0)

        dil = ndimage.binary_dilation(a_in > 0, iterations=1)
        ero = ndimage.binary_erosion(a_in == 255, iterations=1)
        dil_2x = cv2.resize(dil.astype(np.uint8), (w * 2, h * 2), interpolation=cv2.INTER_NEAREST) > 0
        ero_2x = cv2.resize(ero.astype(np.uint8), (w * 2, h * 2), interpolation=cv2.INTER_NEAREST) > 0
        a_out[~dil_2x] = 0.0
        a_out[ero_2x] = 255.0
        a_out[a_out < 3.0] = 0.0
        a_out[a_out > 252.0] = 255.0

        out = np.zeros((h * 2, w * 2, 4), dtype=np.uint8)
        out[..., :3] = sr_locked
        out[..., 3] = np.clip(np.rint(a_out), 0, 255).astype(np.uint8)

        # Rigidly snap lowest solid foot pixel onto exact 2x bottom edge (row 301 for anchor_y=150)
        # so maxFootYDriftPx === 0 at 2K resolution too!
        _, _, _, bot_y = measure_solid_bbox(out, 128)
        target_bot_y = 301
        dy = target_bot_y - bot_y
        if dy != 0 and abs(dy) <= 4:
            shifted = np.zeros_like(out)
            if dy > 0:
                shifted[dy:, :] = out[:-dy, :]
            else:
                shifted[:dy, :] = out[-dy:, :]
            out = shifted

        return voronoi_bleed_rgba(out, solid_thresh=128)


# ==============================================================================
# Visual QA Contact Sheet & In-Situ Compositing Builders
# ==============================================================================
def composite_over(bg_rgb: np.ndarray, fg_rgba: np.ndarray) -> np.ndarray:
    a = fg_rgba[..., 3:4].astype(np.float32) / 255.0
    comp = fg_rgba[..., :3].astype(np.float32) * a + bg_rgb.astype(np.float32) * (1.0 - a)
    return np.clip(np.round(comp), 0, 255).astype(np.uint8)


def make_checkerboard(h: int, w: int, sq: int = 8) -> np.ndarray:
    yy, xx = np.indices((h, w))
    c = ((yy // sq) + (xx // sq)) % 2
    bg = np.zeros((h, w, 3), dtype=np.uint8)
    bg[c == 0] = [34, 38, 46]
    bg[c == 1] = [52, 58, 68]
    return bg


def make_audit_sheet(
    atlas: np.ndarray,
    cols: int,
    rows: int,
    cell_w: int,
    cell_h: int,
    anchor: Tuple[int, int],
    scene_patch_rgb: np.ndarray,
    zoom: int,
    out_path: Path,
    row_labels: List[str],
    green_x_per_row: Optional[Dict[int, int]] = None,
) -> None:
    """
    Visual inspection contact sheet on:
      1. Dark checkerboard (exposes any white fringe / stray pixel / interior hole!)
      2. Dark slate #161B22 (high-contrast edge audit)
      3. Actual target scene texture (dock planks / smelter yard)
    Includes exact red foot-lock baseline at anchor_y and cyan anchor_x tick.
    """
    bg_chk = make_checkerboard(cell_h, cell_w, sq=8)
    bg_slate = np.full((cell_h, cell_w, 3), [22, 27, 34], dtype=np.uint8)
    bg_scene = cv2.resize(scene_patch_rgb, (cell_w, cell_h), interpolation=cv2.INTER_LINEAR)

    bgs = [("DARK_CHECKER", bg_chk), ("DARK_SLATE", bg_slate), ("SCENE_TEX", bg_scene)]
    pad = 8
    header_h = 22
    strip_w = cols * cell_w * zoom
    strip_h = cell_h * zoom
    total_h = rows * (len(bgs) * (strip_h + header_h + pad) + 12) + pad
    total_w = strip_w + 2 * pad

    canvas = Image.new("RGB", (total_w, total_h), (16, 18, 22))
    draw = ImageDraw.Draw(canvas)
    cur_y = pad
    ax, ay = anchor

    for r in range(rows):
        for bg_name, bg_tile in bgs:
            draw.text(
                (pad + 4, cur_y + 3),
                f"Row {r} ({row_labels[r]}) — {bg_name} @ {zoom}x | red=foot_y({ay}) cyan=anchor_x({ax})",
                fill=(220, 226, 236),
            )
            cur_y += header_h
            for c in range(cols):
                cell = atlas[r * cell_h : (r + 1) * cell_h, c * cell_w : (c + 1) * cell_w]
                comp = composite_over(bg_tile, cell)
                comp_z = cv2.resize(comp, (cell_w * zoom, cell_h * zoom), interpolation=cv2.INTER_NEAREST)
                ly = ay * zoom + zoom - 1
                comp_z[ly : min(strip_h, ly + 1), :] = [255, 45, 45]
                lx = ax * zoom + zoom // 2
                comp_z[max(0, ly - 10) : min(strip_h, ly + 5), lx : min(cell_w * zoom, lx + 2)] = [0, 240, 255]
                if green_x_per_row and r in green_x_per_row:
                    gx = green_x_per_row[r] * zoom
                    comp_z[:, gx : min(cell_w * zoom, gx + 1)] = [40, 240, 110]
                comp_z[:, -1] = [65, 70, 80]
                canvas.paste(Image.fromarray(comp_z), (pad + c * cell_w * zoom, cur_y))
            cur_y += strip_h + pad
        cur_y += 12

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path)


def make_2k_comparison_qa(sd_atlas: np.ndarray, hd_atlas: np.ndarray, dock_tex: np.ndarray, out_path: Path) -> None:
    """Compare SD 160x160 (2x Lanczos) vs true 2x Neural SR 320x320 cells side-by-side."""
    picks = [(0, 0, "amphora F0 walk"), (0, 6, "amphora F6 idle"), (1, 0, "crate F0 walk"), (1, 7, "crate F7 idle")]
    cw, ch = 320, 320
    pad = 10
    bg_dock = cv2.resize(dock_tex, (cw, ch), interpolation=cv2.INTER_LINEAR)
    bg_dark = make_checkerboard(ch, cw, sq=12)

    total_w = len(picks) * (cw + pad) + pad
    total_h = 3 * (ch + 24 + pad) + pad
    canvas = Image.new("RGB", (total_w, total_h), (18, 20, 24))
    draw = ImageDraw.Draw(canvas)

    for idx, (r, c, label) in enumerate(picks):
        sd_cell = sd_atlas[r * 160 : (r + 1) * 160, c * 160 : (c + 1) * 160]
        hd_cell = hd_atlas[r * 320 : (r + 1) * 320, c * 320 : (c + 1) * 320]
        sd_up = cv2.resize(sd_cell, (320, 320), interpolation=cv2.INTER_LANCZOS4)

        x = pad + idx * (cw + pad)
        # Row 0: SD Lanczos over dock
        draw.text((x + 4, pad + 3), f"SD Lanczos 2x — {label}", fill=(200, 205, 215))
        canvas.paste(Image.fromarray(composite_over(bg_dock, sd_up)), (x, pad + 24))
        # Row 1: Neural SR 2K over dock
        y1 = pad + ch + 24 + pad
        draw.text((x + 4, y1 + 3), f"2x Neural SR (ONNX) — {label}", fill=(120, 245, 160))
        canvas.paste(Image.fromarray(composite_over(bg_dock, hd_cell)), (x, y1 + 24))
        # Row 2: Neural SR 2K over dark checker (edge & alpha halo audit!)
        y2 = y1 + ch + 24 + pad
        draw.text((x + 4, y2 + 3), f"2x Neural SR (Dark Checker)", fill=(160, 210, 255))
        canvas.paste(Image.fromarray(composite_over(bg_dark, hd_cell)), (x, y2 + 24))

    canvas.save(out_path)


def paste_actor_with_shadow(
    scene: Image.Image,
    cell: np.ndarray,
    anchor: Tuple[int, int],
    foot_pos: Tuple[int, int],
    target_char_h: float,
    char_h_in_cell: float,
    flip_x: bool = False,
) -> None:
    cell_h, cell_w, _ = cell.shape
    scale = target_char_h / char_h_in_cell
    spr = cell[:, ::-1, :].copy() if flip_x else cell
    spr_ds = downscale_rgba_premul(spr, scale)
    ax = (cell_w - 1 - anchor[0]) if flip_x else anchor[0]
    ay = anchor[1]
    ax_s = int(round(ax * scale))
    ay_s = int(round(ay * scale))

    sh_w = max(8, int(round(target_char_h * 0.42)))
    sh_h = max(3, int(round(target_char_h * 0.11)))
    shadow_layer = Image.new("RGBA", scene.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow_layer)
    fx, fy = foot_pos
    sd.ellipse((fx - sh_w // 2, fy - sh_h // 2 + 1, fx + sh_w // 2, fy + sh_h // 2 + 1), fill=(24, 16, 10, 105))
    shadow_arr = np.array(shadow_layer)
    k = max(3, int(round(target_char_h * 0.06)) | 1)
    shadow_arr[..., 3] = cv2.GaussianBlur(shadow_arr[..., 3], (k, k), 0)
    scene.alpha_composite(Image.fromarray(shadow_arr, mode="RGBA"))
    scene.alpha_composite(Image.fromarray(spr_ds, mode="RGBA"), (fx - ax_s, fy - ay_s))


def make_l3_insitu_qa(atlas: np.ndarray, meta: Dict, out_path: Path) -> None:
    base = Image.open(L3_BASE_PATH).convert("RGBA")
    cw, ch = meta["frameWidth"], meta["frameHeight"]
    anchor = tuple(meta["anchor"])
    h0 = meta["variants"][0]["charHeightPx"]
    h1 = meta["variants"][1]["charHeightPx"]

    paste_actor_with_shadow(base, atlas[0:ch, 0 * cw : 1 * cw], anchor, (505, 622), 124.0, h0, flip_x=False)
    paste_actor_with_shadow(base, atlas[ch : 2 * ch, 3 * cw : 4 * cw], anchor, (775, 642), 128.0, h1, flip_x=True)
    paste_actor_with_shadow(base, atlas[0:ch, 6 * cw : 7 * cw], anchor, (275, 565), 110.0, h0, flip_x=False)

    dock_crop = base.crop((140, 410, 960, 740))
    dock_zoom = dock_crop.resize(
        (base.width, int(round(dock_crop.height * base.width / dock_crop.width))), Image.LANCZOS
    )
    out = Image.new("RGB", (base.width, base.height + dock_zoom.height + 10), (20, 22, 26))
    out.paste(base.convert("RGB"), (0, 0))
    out.paste(dock_zoom.convert("RGB"), (0, base.height + 10))
    out.save(out_path)


def make_l2_insitu_qa(atlas: np.ndarray, meta: Dict, out_path: Path) -> None:
    base = Image.open(L2_BASE_WILD_PATH).convert("RGBA")
    ind = Image.open(L2_INDUSTRY_CLEAN_PATH).convert("RGBA")
    base.alpha_composite(ind, (L2_INDUSTRY_RECT[0], L2_INDUSTRY_RECT[1]))

    cw, ch = meta["frameWidth"], meta["frameHeight"]
    cols = meta["cols"]
    anchor = tuple(meta["anchor"])
    h0 = meta["variants"][0]["charHeightPx"]
    h1 = meta["variants"][1]["charHeightPx"]

    # Place F1 (peak overhead wind-up) smith + F0 & F6 ore haulers in smelter yard
    p1 = (int(round(0.218 * 1344)), int(round(0.568 * 756)))
    paste_actor_with_shadow(base, atlas[0:ch, 1 * cw : 2 * cw], anchor, (p1[0] + 4, p1[1] + 5), 15.0, h0, flip_x=False)
    p2 = (int(round(0.356 * 1344)), int(round(0.572 * 756)))
    paste_actor_with_shadow(base, atlas[ch : 2 * ch, 0 * cw : 1 * cw], anchor, (p2[0] + 10, p2[1] + 4), 14.0, h1, flip_x=False)
    paste_actor_with_shadow(base, atlas[ch : 2 * ch, 6 * cw : 7 * cw], anchor, (365, 422), 14.0, h1, flip_x=True)

    yard_crop = base.crop((170, 345, 565, 485))
    yard_3x = yard_crop.resize((yard_crop.width * 3, yard_crop.height * 3), Image.NEAREST).convert("RGB")

    # 14px-downscaled 7-frame animation readability strip (zoomed 5x NN!)
    yard_bg_rgb = np.array(base.crop((290, 410, 330, 450)).convert("RGB"))
    strip_cell_w, strip_cell_h = 28, 24
    nn_zoom = 5
    strip_w = cols * (strip_cell_w * nn_zoom + 4) + 210
    strip_h = 2 * (strip_cell_h * nn_zoom + 10) + 34
    strip = Image.new("RGB", (max(yard_3x.width, strip_w), strip_h), (24, 24, 28))
    sd = ImageDraw.Draw(strip)
    sd.text(
        (12, 6),
        "Runtime 14px Silhouette Readability Check (ALL 7 frames downscaled to 14-15px on L2 yard sand, zoomed 5x NN):",
        fill=(230, 230, 235),
    )

    bg_small = cv2.resize(yard_bg_rgb, (strip_cell_w, strip_cell_h), interpolation=cv2.INTER_AREA)
    for r, (label, rh, disp_h) in enumerate([
        ("anvil_smith (F0..F5 hammer [F3=impact] + F6 idle)", h0, 15.0),
        ("ore_hauler  (F0..F5 L/R walk + F6 standing idle)", h1, 14.0),
    ]):
        row_y = 28 + r * (strip_cell_h * nn_zoom + 10)
        for c in range(cols):
            cell = atlas[r * ch : (r + 1) * ch, c * cw : (c + 1) * cw]
            scale = disp_h / rh
            ds = downscale_rgba_premul(cell, scale)
            tile = Image.fromarray(bg_small.copy()).convert("RGBA")
            ax_s = int(round(anchor[0] * scale))
            ay_s = int(round(anchor[1] * scale))
            tile.alpha_composite(
                Image.fromarray(ds, mode="RGBA"), (strip_cell_w // 2 - ax_s, strip_cell_h - 3 - ay_s)
            )
            tile_z = tile.convert("RGB").resize((strip_cell_w * nn_zoom, strip_cell_h * nn_zoom), Image.NEAREST)
            strip.paste(tile_z, (12 + c * (strip_cell_w * nn_zoom + 4), row_y))
        sd.text((12 + cols * (strip_cell_w * nn_zoom + 4) + 10, row_y + 42), label, fill=(220, 210, 190))

    out = Image.new("RGB", (max(yard_3x.width, strip.width), yard_3x.height + strip.height + 10), (18, 20, 24))
    out.paste(yard_3x, (0, 0))
    out.paste(strip, (0, yard_3x.height + 10))
    out.save(out_path)


# ==============================================================================
# Main Build Entrypoint
# ==============================================================================
def main() -> None:
    ACTORS_DIR.mkdir(parents=True, exist_ok=True)
    HD2K_DIR.mkdir(parents=True, exist_ok=True)
    QA_DIR.mkdir(parents=True, exist_ok=True)

    # --------------------------------------------------------------------------
    # 1. L3 Dock Porters SD Atlas (1280x320, 8x2, 160x160/cell, anchor [80,150])
    # --------------------------------------------------------------------------
    print("[1/3] Building l3_dock_porters_8f.webp (1280x320, 8x2, 160x160/cell)...")
    l3_row0_cells, l3_row0_stats = build_walker_row(
        actor_id="amphora_porter",
        n_frames=8,
        cell_w=160,
        cell_h=160,
        anchor_x=80,
        anchor_y=150,
        target_char_h=133.0,
        center_mode="torso_core",
        ref_height_indices=[0, 1, 2, 3, 4, 5, 6, 7],
    )
    l3_row1_cells, l3_row1_stats = build_walker_row(
        actor_id="crate_sailor",
        n_frames=8,
        cell_w=160,
        cell_h=160,
        anchor_x=80,
        anchor_y=150,
        target_char_h=133.0,
        center_mode="head_band",
        ref_height_indices=[0, 1, 2, 3, 4, 5, 6, 7],
    )
    l3_atlas = assemble_atlas_per_cell([l3_row0_cells, l3_row1_cells], 160, 160)
    l3_webp_path = ACTORS_DIR / "l3_dock_porters_8f.webp"
    l3_json_path = ACTORS_DIR / "l3_dock_porters_8f.json"
    l3_bytes = save_webp_verified(l3_atlas, l3_webp_path, lossless=True)

    print(f"  -> Saved {l3_webp_path.name} ({l3_atlas.shape[1]}x{l3_atlas.shape[0]}, {l3_bytes:,} bytes)")
    print(f"     Row 0 (amphora_porter): {l3_row0_stats}")
    print(f"     Row 1 (crate_sailor)  : {l3_row1_stats}")

    # --------------------------------------------------------------------------
    # 2. L3 Dock Porters 2x Neural SR Atlas (2560x640, 8x2, 320x320/cell)
    # --------------------------------------------------------------------------
    print("[2/3] Running 2x Neural SR (2xNomosUni_compact_otf_medium.onnx) -> hd2k/l3_dock_porters_8f_2k.webp...")
    assert SR_MODEL_PATH.exists(), f"Missing ONNX model: {SR_MODEL_PATH}"
    upscaler = NeuralUpscaler2x(SR_MODEL_PATH)
    hd_row0 = [upscaler.upscale_cell_rgba_2x(c) for c in l3_row0_cells]
    hd_row1 = [upscaler.upscale_cell_rgba_2x(c) for c in l3_row1_cells]
    hd_atlas = assemble_atlas_per_cell([hd_row0, hd_row1], 320, 320)

    # Verify foot lock at 2K too!
    hd_foot_r0 = [measure_solid_bbox(c, 128)[3] for c in hd_row0]
    hd_foot_r1 = [measure_solid_bbox(c, 128)[3] for c in hd_row1]
    print(f"     2K foot Ys: row0={hd_foot_r0} (drift={max(hd_foot_r0)-min(hd_foot_r0)}px), row1={hd_foot_r1} (drift={max(hd_foot_r1)-min(hd_foot_r1)}px)")

    l3_2k_path = HD2K_DIR / "l3_dock_porters_8f_2k.webp"
    # Try lossless first; if > 450 KB, save high-quality q=92 alpha_quality=100 exact=True (< 450 KB!)
    l3_2k_bytes = save_webp_verified(hd_atlas, l3_2k_path, lossless=True)
    l3_2k_mode = "lossless"
    if l3_2k_bytes > 450_000:
        l3_2k_bytes = save_webp_verified(hd_atlas, l3_2k_path, lossless=False, quality=92)
        l3_2k_mode = "q92_alpha100_exact"
    print(f"  -> Saved {l3_2k_path.name} ({hd_atlas.shape[1]}x{hd_atlas.shape[0]}, {l3_2k_bytes:,} bytes, mode={l3_2k_mode})")
    assert l3_2k_bytes < 450_000, f"l3_dock_porters_8f_2k.webp exceeded 450 KB ({l3_2k_bytes:,} bytes)"

    l3_meta = {
        "image": "l3_dock_porters_8f.webp",
        "image2k": "../hd2k/l3_dock_porters_8f_2k.webp",
        "cols": 8,
        "rows": 2,
        "frameWidth": 160,
        "frameHeight": 160,
        "anchor": [80, 150],
        "fps": 6.8,
        "facing": "right",
        "walkFrames": [0, 1, 2, 3, 4, 5],
        "idleFrames": [6, 7],
        "variants": [
            {
                "row": 0,
                "id": "amphora_porter",
                "label": "码头陶罐搬运工",
                "walkFrames": [0, 1, 2, 3, 4, 5],
                "idleFrames": [6, 7],
                "charHeightPx": l3_row0_stats["charHeightPx"],
                "maxFootYDriftPx": l3_row0_stats["maxFootYDriftPx"],
            },
            {
                "row": 1,
                "id": "crate_sailor",
                "label": "码头木箱水手",
                "walkFrames": [0, 1, 2, 3, 4, 5],
                "idleFrames": [6, 7],
                "charHeightPx": l3_row1_stats["charHeightPx"],
                "maxFootYDriftPx": l3_row1_stats["maxFootYDriftPx"],
            },
        ],
    }
    l3_json_path.write_text(json.dumps(l3_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # --------------------------------------------------------------------------
    # 3. L2 Bronze Smelter Smiths Atlas (896x256, 7x2, 128x128/cell, anchor [64,120])
    # --------------------------------------------------------------------------
    print("[3/3] Building l2_smiths_6f.webp (896x256, 7x2, 128x128/cell)...")
    l2_row0_cells, l2_row0_stats = build_anvil_smith_row(
        actor_id="anvil_smith",
        n_frames=7,
        cell_w=128,
        cell_h=128,
        anchor_x=64,
        anchor_y=120,
    )
    l2_row1_cells, l2_row1_stats = build_walker_row(
        actor_id="ore_hauler",
        n_frames=7,
        cell_w=128,
        cell_h=128,
        anchor_x=64,
        anchor_y=120,
        target_char_h=100.0,
        center_mode="head_band",
        ref_height_indices=[0, 1, 2, 3, 4, 5, 6],
    )
    l2_atlas = assemble_atlas_per_cell([l2_row0_cells, l2_row1_cells], 128, 128)
    l2_webp_path = ACTORS_DIR / "l2_smiths_6f.webp"
    l2_json_path = ACTORS_DIR / "l2_smiths_6f.json"
    l2_bytes = save_webp_verified(l2_atlas, l2_webp_path, lossless=True)

    l2_meta = {
        "image": "l2_smiths_6f.webp",
        "cols": 7,
        "rows": 2,
        "frameWidth": 128,
        "frameHeight": 128,
        "anchor": [64, 120],
        "fps": 6.8,
        "facing": "right",
        "walkFrames": [0, 1, 2, 3, 4, 5],
        "idleFrames": [6],
        "variants": [
            {
                "row": 0,
                "id": "anvil_smith",
                "label": "青铜打铁匠",
                "action": "hammer",
                "walkFrames": [0, 1, 2, 3, 4, 5],
                "idleFrames": [6],
                "strikeFrame": 3,
                "charHeightPx": l2_row0_stats["charHeightPx"],
                "maxFootYDriftPx": l2_row0_stats["maxFootYDriftPx"],
            },
            {
                "row": 1,
                "id": "ore_hauler",
                "label": "铸坊矿石搬运工",
                "action": "walk",
                "walkFrames": [0, 1, 2, 3, 4, 5],
                "idleFrames": [6],
                "charHeightPx": l2_row1_stats["charHeightPx"],
                "maxFootYDriftPx": l2_row1_stats["maxFootYDriftPx"],
            },
        ],
    }
    l2_json_path.write_text(json.dumps(l2_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"  -> Saved {l2_webp_path.name} ({l2_atlas.shape[1]}x{l2_atlas.shape[0]}, {l2_bytes:,} bytes)")
    print(f"     Row 0 (anvil_smith): {l2_row0_stats}")
    print(f"     Row 1 (ore_hauler) : {l2_row1_stats}")

    # --------------------------------------------------------------------------
    # Generate Comprehensive Visual QA Contact Sheets
    # --------------------------------------------------------------------------
    print("[QA] Generating visual inspection sheets...")
    l3_base_rgb = np.array(Image.open(L3_BASE_PATH).convert("RGB"))
    dock_tex = l3_base_rgb[540:700, 420:640]
    make_audit_sheet(
        atlas=l3_atlas,
        cols=8,
        rows=2,
        cell_w=160,
        cell_h=160,
        anchor=(80, 150),
        scene_patch_rgb=dock_tex,
        zoom=2,
        out_path=QA_DIR / "qa_l3_porters_audit.png",
        row_labels=["amphora_porter (F0..F5 walk, F6..F7 idle)", "crate_sailor (F0..F5 walk, F6..F7 idle)"],
    )
    make_2k_comparison_qa(l3_atlas, hd_atlas, dock_tex, QA_DIR / "qa_l3_porters_2k_compare.png")
    make_l3_insitu_qa(l3_atlas, l3_meta, QA_DIR / "qa_l3_porters_insitu.png")

    l2_ind_rgb = np.array(Image.open(L2_INDUSTRY_CLEAN_PATH).convert("RGB"))
    yard_tex = l2_ind_rgb[95:165, 210:310]
    make_audit_sheet(
        atlas=l2_atlas,
        cols=7,
        rows=2,
        cell_w=128,
        cell_h=128,
        anchor=(64, 120),
        scene_patch_rgb=yard_tex,
        zoom=3,
        out_path=QA_DIR / "qa_l2_smiths_audit.png",
        row_labels=["anvil_smith (F0..F5 hammer [F3=impact], F6=idle)", "ore_hauler (F0..F5 walk, F6=standing idle)"],
        green_x_per_row={0: l2_row0_stats["anvilRightXs"][0]},
    )
    make_l2_insitu_qa(l2_atlas, l2_meta, QA_DIR / "qa_l2_smiths_insitu.png")

    summary = {
        "l3_dock_porters_8f": {"bytes": l3_bytes, "size": [1280, 320], "row0": l3_row0_stats, "row1": l3_row1_stats},
        "l3_dock_porters_8f_2k": {
            "bytes": l3_2k_bytes,
            "size": [2560, 640],
            "mode": l3_2k_mode,
            "footYsRow0": hd_foot_r0,
            "footYsRow1": hd_foot_r1,
        },
        "l2_smiths_6f": {"bytes": l2_bytes, "size": [896, 256], "row0": l2_row0_stats, "row1": l2_row1_stats},
    }
    (QA_DIR / "build_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print("[DONE] All Phase 3 Track A actor atlases, 2K neural SR sheet, JSONs, and QA images built cleanly!")


if __name__ == "__main__":
    main()
