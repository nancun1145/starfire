#!/usr/bin/env python3
"""
Phase 3 Living Actors Sprite Sheet Builder (Zero Optical Flow)
==============================================================
Builds two native keyframe actor sprite sheets for the Style E Cinema Depth
experiment on branch `exp/style-e-cinema-depth`:

  1. assets/scenes_e/bronze_land_cinema_exp/actors/l3_dock_porters_8f.webp + .json
     - 1280x320 (8 cols x 2 rows, 160x160 per cell), lossless RGBA WebP (exact=True)
     - Row 0: amphora_porter (6 walk frames + 2 endpoint pause/adjust frames)
     - Row 1: crate_sailor   (6 walk frames + 2 endpoint pause/adjust frames)
     - Anchor: [80, 150], facing: "right", charHeightPx ~ 132, maxFootYDriftPx <= 1

  2. assets/scenes_e/bronze_land_cinema_exp/actors/l2_smiths_6f.webp + .json
     - 768x256 (6 cols x 2 rows, 128x128 per cell), lossless RGBA WebP (exact=True)
     - Row 0: anvil_smith (6 native hammering cycle frames with anvil)
     - Row 1: ore_hauler  (6 native walk cycle frames carrying ore basket)
     - Anchor: [64, 120], facing: "right", charHeightPx ~ 100, maxFootYDriftPx <= 1

Every single frame is a genuine native drawn keyframe — ZERO optical flow / frame
interpolation. Includes studio-grade #FF00FF chroma extraction, Voronoi-projected
alpha matting & anti-spill decontamination, premultiplied INTER_AREA downscaling,
strict foot-sole Y baseline alignment, Voronoi outward RGB bleed into alpha==0,
and comprehensive visual QA inspection sheets.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
from typing import Dict, List, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

REPO_ROOT = Path("/home/antigravity/nancun1145/starfire")
ACTORS_DIR = REPO_ROOT / "assets/scenes_e/bronze_land_cinema_exp/actors"
L3_BASE_PATH = REPO_ROOT / "assets/scenes_e/bronze_land_cinema_exp/l3_river_clean/base.webp"
L2_BASE_WILD_PATH = REPO_ROOT / "assets/scenes_e/bronze_land/base_wild.webp"
L2_INDUSTRY_CLEAN_PATH = REPO_ROOT / "assets/scenes_e/bronze_land_cinema_exp/l2_industry_clean_people.webp"
QA_DIR = Path(
    "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/"
    "cd101027-ebc2-4c3d-b970-556cc25bd8b9/scratch/actors_p3_qa"
)

# Industry zone rect on 1344x756 base_wild.webp (from scene_manifest.json)
L2_INDUSTRY_RECT = (74, 312, 566, 257)


def find_grid_splits(rgb: np.ndarray, grid_cols: int, grid_rows: int) -> Tuple[List[int], List[int]]:
    """Find optimal vertical & horizontal cuts in pure magenta valleys around nominal grid divisions."""
    h, w, _ = rgb.shape
    r, g, b = rgb[..., 0].astype(np.float32), rgb[..., 1].astype(np.float32), rgb[..., 2].astype(np.float32)
    m_exc = np.minimum(r, b) - g
    fg = m_exc < 80.0

    # Vertical splits
    xs = [0]
    col_fg = fg.sum(axis=0)
    for i in range(1, grid_cols):
        nom = int(round(w * i / grid_cols))
        win = max(16, w // (grid_cols * 6))
        lo, hi = max(1, nom - win), min(w - 1, nom + win)
        seg = col_fg[lo:hi]
        min_val = seg.min()
        zeros = np.where(seg == min_val)[0]
        # Pick midpoint of cleanest valley
        split_x = lo + int(round(zeros.mean()))
        xs.append(split_x)
    xs.append(w)

    # Horizontal splits
    ys = [0]
    row_fg = fg.sum(axis=1)
    for j in range(1, grid_rows):
        nom = int(round(h * j / grid_rows))
        win = max(16, h // (grid_rows * 6))
        lo, hi = max(1, nom - win), min(h - 1, nom + win)
        seg = row_fg[lo:hi]
        min_val = seg.min()
        zeros = np.where(seg == min_val)[0]
        split_y = lo + int(round(zeros.mean()))
        ys.append(split_y)
    ys.append(h)

    return xs, ys


def extract_magenta_cell(cell_rgb: np.ndarray, min_comp_area: int = 25) -> np.ndarray:
    """
    Extract crisp, halo-free RGBA sprite from a flat #FF00FF chroma-key cell at raw res.
    Uses:
      1. Border + interior high-magenta seed flood-fill (captures arm/handle holes safely).
      2. Voronoi nearest clean foreground RGB estimation from definite interior core.
      3. Closed-form least-squares alpha projection onto (F - B) along the 3px edge band.
      4. Full magenta despill + color unmixing so zero purple/magenta fringe remains.
      5. Small dust/speckle connected-component pruning.
    """
    h, w, _ = cell_rgb.shape
    rgb = cell_rgb.astype(np.float32)

    # Sample exact background chroma color from cell border
    border = np.concatenate([
        rgb[:4, :, :].reshape(-1, 3),
        rgb[-4:, :, :].reshape(-1, 3),
        rgb[:, :4, :].reshape(-1, 3),
        rgb[:, -4:, :].reshape(-1, 3),
    ], axis=0)
    bg_rgb = np.median(border, axis=0)  # ~ [255, 1, 253]

    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    m_exc = np.minimum(r, b) - g  # ~253 on magenta, <= 0 on warm earthy fg
    dist_bg = np.linalg.norm(rgb - bg_rgb[None, None, :], axis=-1)

    # Candidate background pixels (generous enough to bridge JPEG edge ringing)
    bg_cand = (m_exc > 48.0) | (dist_bg < 115.0)

    # Seed background from outer border + strong pure-magenta interior holes (between arms/handles/legs)
    seeds = np.zeros((h, w), dtype=bool)
    seeds[0, :] = bg_cand[0, :]
    seeds[-1, :] = bg_cand[-1, :]
    seeds[:, 0] = bg_cand[:, 0]
    seeds[:, -1] = bg_cand[:, -1]
    strong_magenta = (m_exc > 95.0) & (r > 135.0) & (b > 135.0) & (g < 85.0)
    seeds |= strong_magenta

    # Keep only bg_cand components connected to seeds
    labeled, num = ndimage.label(bg_cand)
    if num > 0:
        seed_labels = np.unique(labeled[seeds])
        seed_labels = seed_labels[seed_labels > 0]
        bg_hard = np.isin(labeled, seed_labels)
    else:
        bg_hard = np.zeros((h, w), dtype=bool)

    # Definite clean foreground core (at least 2px inside silhouette and zero magenta tint)
    struct3 = ndimage.generate_binary_structure(2, 2)  # 3x3 8-connected
    bg_dil1 = ndimage.binary_dilation(bg_hard, structure=struct3, iterations=1)
    bg_dil2 = ndimage.binary_dilation(bg_hard, structure=struct3, iterations=2)
    bg_dil3 = ndimage.binary_dilation(bg_hard, structure=struct3, iterations=3)
    bg_ero1 = ndimage.binary_erosion(bg_hard, structure=struct3, iterations=1)

    fg_clean = (~bg_dil2) & (m_exc < 10.0) & ((b - g) < 12.0)
    if not np.any(fg_clean):
        fg_clean = ~bg_hard

    # Nearest clean foreground pixel RGB everywhere via Euclidean Voronoi transform
    _, nearest_idx = ndimage.distance_transform_edt(~fg_clean, return_indices=True)
    fg_voronoi = rgb[nearest_idx[0], nearest_idx[1]]

    # Build alpha matte:
    # - Inside ~bg_dil2: opaque (1.0)
    # - Outside bg_ero1 (pure background): transparent (0.0)
    # - In the 3px transition band: exact linear projection onto (F - B)
    alpha = np.ones((h, w), dtype=np.float32)
    alpha[bg_hard] = 0.0

    edge_band = bg_dil3 & (~bg_ero1)
    diff_fb = fg_voronoi - bg_rgb[None, None, :]
    diff_cb = rgb - bg_rgb[None, None, :]
    denom = np.sum(diff_fb * diff_fb, axis=-1) + 1e-6
    proj_a = np.sum(diff_cb * diff_fb, axis=-1) / denom
    proj_a = np.clip(proj_a, 0.0, 1.0)

    # Tighten slightly to eliminate JPEG ringing haze around background
    # Map [0.10, 0.94] -> [0.0, 1.0] smoothly
    proj_a = np.clip((proj_a - 0.10) / 0.84, 0.0, 1.0)
    alpha[edge_band] = proj_a[edge_band]

    # Kill any remaining faint halo outside bg_dil1 where m_exc is very high
    alpha[bg_hard & (m_exc > 110.0)] = 0.0

    # Clean RGB in edge band & any mild magenta-spilled border pixels
    out_rgb = rgb.copy()

    # In the edge band, replace contaminated observed pixels with clean unmixed/Voronoi FG RGB
    # Where alpha < 0.88 or magenta spill detected, use fg_voronoi cleanly; where alpha >= 0.88, blend
    spill = np.clip(m_exc - 2.0, 0.0, 120.0) / 30.0
    b_excess = np.clip((b - g) - 4.0, 0.0, 120.0) / 25.0
    edge_mix = np.zeros((h, w), dtype=np.float32)
    edge_mix[edge_band] = np.clip(
        np.maximum(1.0 - np.clip((alpha[edge_band] - 0.70) / 0.28, 0.0, 1.0), np.maximum(spill[edge_band], b_excess[edge_band])),
        0.0,
        1.0,
    )
    # Also softly despill up to 3px inward if JPEG 4:2:0 bled purple into dark edges
    inner_ring = bg_dil3 & (~bg_hard)
    in_spill = np.clip(np.maximum(m_exc, b - g - 3.0), 0.0, 100.0) / 20.0
    edge_mix[inner_ring] = np.maximum(edge_mix[inner_ring], np.clip(in_spill[inner_ring], 0.0, 1.0))

    out_rgb = out_rgb * (1.0 - edge_mix[..., None]) + fg_voronoi * edge_mix[..., None]

    # Secondary gentle B-channel safety clamp on outer 3px boundary: warm Bronze Age palette never has B > G+2 at edges
    out_rgb_b = out_rgb[..., 2]
    out_rgb_g = out_rgb[..., 1]
    clamp_mask = edge_band & (out_rgb_b > out_rgb_g + 2.0)
    out_rgb[..., 2] = np.where(clamp_mask, out_rgb_g, out_rgb_b)

    # Remove tiny disconnected JPEG speckles
    fg_bin = alpha > 0.15
    comp_lbl, comp_n = ndimage.label(fg_bin)
    if comp_n > 1:
        sizes = ndimage.sum(fg_bin, comp_lbl, range(1, comp_n + 1))
        for cid, sz in enumerate(sizes, start=1):
            if sz < min_comp_area:
                alpha[comp_lbl == cid] = 0.0

    # Fill alpha==0 pixels with Voronoi nearest RGB right away (clean before downscale!)
    solid = alpha >= 0.5
    if np.any(solid):
        _, idx2 = ndimage.distance_transform_edt(~solid, return_indices=True)
        out_rgb = np.where((alpha < 0.25)[..., None], out_rgb[idx2[0], idx2[1]], out_rgb)

    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[..., :3] = np.clip(np.round(out_rgb), 0, 255).astype(np.uint8)
    rgba[..., 3] = np.clip(np.round(alpha * 255.0), 0, 255).astype(np.uint8)
    return rgba


def voronoi_bleed_rgba(rgba: np.ndarray, solid_thresh: int = 128) -> np.ndarray:
    """Propagate nearest opaque RGB outward into all alpha < solid_thresh (esp. alpha == 0) pixels."""
    out = rgba.copy()
    a = out[..., 3]
    solid = a >= solid_thresh
    if not np.any(solid):
        return out
    _, idx = ndimage.distance_transform_edt(~solid, return_indices=True)
    nearest_rgb = out[idx[0], idx[1], :3]
    # All alpha == 0 get exact Voronoi RGB; very faint edge pixels (1..40) also borrow nearest RGB to prevent unpremul noise
    zero_mask = a == 0
    faint_mask = (a > 0) & (a < 48)
    out[zero_mask, :3] = nearest_rgb[zero_mask]
    if np.any(faint_mask):
        t = (a[faint_mask].astype(np.float32) / 48.0)[:, None]
        out[faint_mask, :3] = np.clip(
            np.round(out[faint_mask, :3].astype(np.float32) * t + nearest_rgb[faint_mask].astype(np.float32) * (1.0 - t)),
            0,
            255,
        ).astype(np.uint8)
    return out


def downscale_rgba_clean(rgba: np.ndarray, scale: float) -> np.ndarray:
    """
    Premultiplied INTER_AREA downscale (zero ringing, zero dark/magenta edge contamination),
    followed by careful unpremultiplication + edge despill + Voronoi bleed.
    """
    h, w, _ = rgba.shape
    nw = max(1, int(round(w * scale)))
    nh = max(1, int(round(h * scale)))

    rgb_f = rgba[..., :3].astype(np.float32)
    a_f = rgba[..., 3].astype(np.float32) / 255.0
    premul = rgb_f * a_f[..., None]

    interp = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_CUBIC
    premul_ds = cv2.resize(premul, (nw, nh), interpolation=interp)
    a_ds = cv2.resize(a_f, (nw, nh), interpolation=interp)
    a_ds = np.clip(a_ds, 0.0, 1.0)

    # Zero out microscopic residual dust
    a_ds[a_ds < 0.045] = 0.0

    rgb_ds = np.zeros((nh, nw, 3), dtype=np.float32)
    nz = a_ds > 0.045
    rgb_ds[nz] = np.clip(premul_ds[nz] / a_ds[nz, None], 0.0, 255.0)

    # Final safety despill on semi-transparent boundary pixels
    semi = nz & (a_ds < 0.90)
    rgb_ds[semi, 2] = np.minimum(rgb_ds[semi, 2], rgb_ds[semi, 1] + 1.0)

    out = np.zeros((nh, nw, 4), dtype=np.uint8)
    out[..., :3] = np.clip(np.round(rgb_ds), 0, 255).astype(np.uint8)
    out[..., 3] = np.clip(np.round(a_ds * 255.0), 0, 255).astype(np.uint8)
    return voronoi_bleed_rgba(out, solid_thresh=140)


def bbox_opaque(rgba: np.ndarray, thresh: int = 128) -> Tuple[int, int, int, int]:
    """Return (x0, y0, x1, y1) inclusive bounding box of alpha >= thresh."""
    ys, xs = np.where(rgba[..., 3] >= thresh)
    if len(ys) == 0:
        return (0, 0, 0, 0)
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


def foot_sole_y(rgba: np.ndarray, x_frac_max: float = 1.0, thresh: int = 128) -> int:
    """Return lowest y coordinate (inclusive) of opaque pixels within left x_frac_max of bbox."""
    x0, y0, x1, y1 = bbox_opaque(rgba, thresh)
    x_cut = x0 + int(round((x1 - x0) * x_frac_max))
    sub = rgba[:, : x_cut + 1, 3] >= thresh
    ys = np.where(sub)[0]
    return int(ys.max()) if len(ys) > 0 else y1


def body_center_x(rgba: np.ndarray, mode: str = "torso", thresh: int = 128) -> float:
    """Compute stable horizontal body center excluding protruding props where needed."""
    x0, y0, x1, y1 = bbox_opaque(rgba, thresh)
    h = max(1, y1 - y0 + 1)
    a = rgba[..., 3] >= thresh
    ys, xs = np.where(a)
    if len(xs) == 0:
        return rgba.shape[1] / 2.0

    if mode == "torso":
        # Pelvis / waist / upper-thigh band (excludes shoulder amphora & wide leg swing extremes)
        m = (ys >= y0 + int(0.32 * h)) & (ys <= y0 + int(0.70 * h))
        return float(np.median(xs[m])) if np.any(m) else float(np.median(xs))
    elif mode == "head_and_legs":
        # Exclude front-protruding crate/basket in mid-torso [0.22..0.58]
        m_head = (ys >= y0) & (ys <= y0 + int(0.18 * h))
        m_legs = (ys >= y0 + int(0.62 * h)) & (ys <= y0 + int(0.95 * h))
        cx_h = float(np.median(xs[m_head])) if np.any(m_head) else float(np.median(xs))
        cx_l = float(np.median(xs[m_legs])) if np.any(m_legs) else cx_h
        return 0.55 * cx_h + 0.45 * cx_l
    else:
        return 0.5 * (x0 + x1)


def register_dx_by_lower_region(ref_cell: np.ndarray, target_sprite: np.ndarray, y_anchor: int, init_dx: int, y_frac_start: float = 0.65) -> int:
    """
    Fine-tune horizontal placement (integer px) by maximizing alpha IoU / correlation
    against ref_cell in the static lower region (e.g. planted feet + anvil).
    """
    cell_h, cell_w, _ = ref_cell.shape
    sh, sw, _ = target_sprite.shape
    fy = foot_sole_y(target_sprite)
    paste_y = y_anchor - fy

    # Build reference mask in lower band
    ref_a = (ref_cell[..., 3] >= 128).astype(np.float32)
    ref_ys = np.where(ref_a > 0.5)[0]
    if len(ref_ys) == 0:
        return init_dx
    y_top = int(ref_ys.min() + y_frac_start * (ref_ys.max() - ref_ys.min()))
    ref_band = ref_a[y_top : y_anchor + 2, :]

    best_dx = init_dx
    best_score = -1e9
    spr_a = (target_sprite[..., 3] >= 128).astype(np.float32)

    for dx in range(init_dx - 16, init_dx + 17):
        canvas = np.zeros((cell_h, cell_w), dtype=np.float32)
        sy0 = max(0, -paste_y)
        dy0 = max(0, paste_y)
        copy_h = min(sh - sy0, cell_h - dy0)
        sx0 = max(0, -dx)
        dx0 = max(0, dx)
        copy_w = min(sw - sx0, cell_w - dx0)
        if copy_h <= 0 or copy_w <= 0:
            continue
        canvas[dy0 : dy0 + copy_h, dx0 : dx0 + copy_w] = spr_a[sy0 : sy0 + copy_h, sx0 : sx0 + copy_w]
        cand_band = canvas[y_top : y_anchor + 2, :]
        inter = float(np.sum(np.minimum(ref_band, cand_band)))
        union = float(np.sum(np.maximum(ref_band, cand_band))) + 1e-6
        score = inter / union
        if score > best_score:
            best_score = score
            best_dx = dx

    return best_dx


def place_sprite_in_cell(
    sprite: np.ndarray,
    cell_w: int,
    cell_h: int,
    paste_x: int,
    anchor_y: int,
    foot_x_frac: float = 1.0,
) -> np.ndarray:
    """Place downscaled sprite into cell_w x cell_h canvas with exact foot_sole_y == anchor_y."""
    fy = foot_sole_y(sprite, x_frac_max=foot_x_frac)
    paste_y = anchor_y - fy

    sh, sw, _ = sprite.shape
    canvas = np.zeros((cell_h, cell_w, 4), dtype=np.uint8)

    sy0 = max(0, -paste_y)
    dy0 = max(0, paste_y)
    copy_h = min(sh - sy0, cell_h - dy0)

    sx0 = max(0, -paste_x)
    dx0 = max(0, paste_x)
    copy_w = min(sw - sx0, cell_w - dx0)

    if copy_h > 0 and copy_w > 0:
        canvas[dy0 : dy0 + copy_h, dx0 : dx0 + copy_w] = sprite[sy0 : sy0 + copy_h, sx0 : sx0 + copy_w]

    # Verify exact foot alignment (sub-pixel rounding edge check)
    cur_fy = foot_sole_y(canvas, x_frac_max=1.0)
    if cur_fy != anchor_y and abs(cur_fy - anchor_y) <= 2:
        shift = anchor_y - cur_fy
        canvas2 = np.zeros_like(canvas)
        if shift > 0:
            canvas2[shift:, :] = canvas[:-shift, :]
        else:
            canvas2[:shift, :] = canvas[-shift:, :]
        canvas = canvas2

    return voronoi_bleed_rgba(canvas, solid_thresh=128)


def slice_raw_sheet(raw_path: Path, grid_cols: int, grid_rows: int) -> List[np.ndarray]:
    """Load raw RGB sheet, find clean magenta valleys, extract each cell as crisp RGBA."""
    rgb = np.array(Image.open(raw_path).convert("RGB"))
    xs, ys = find_grid_splits(rgb, grid_cols, grid_rows)
    cells = []
    for r in range(grid_rows):
        for c in range(grid_cols):
            patch = rgb[ys[r] : ys[r + 1], xs[c] : xs[c + 1]]
            rgba = extract_magenta_cell(patch)
            cells.append(rgba)
    return cells


def grade_luminance_if_needed(cell: np.ndarray, target_min_lum: float = 88.0, target_max_lum: float = 122.0) -> np.ndarray:
    """Gentle warm-preserving luminance nudge ONLY if outside [target_min_lum, target_max_lum]."""
    a = cell[..., 3] >= 180
    if not np.any(a):
        return cell
    fg = cell[a, :3].astype(np.float32)
    lum = float((0.299 * fg[:, 0] + 0.587 * fg[:, 1] + 0.114 * fg[:, 2]).mean())
    if target_min_lum <= lum <= target_max_lum:
        return cell
    gain = (target_min_lum / lum) if lum < target_min_lum else (target_max_lum / lum)
    gain = float(np.clip(gain, 0.88, 1.12))
    out = cell.copy()
    rgb_f = out[..., :3].astype(np.float32) * gain
    out[..., :3] = np.clip(np.round(rgb_f), 0, 255).astype(np.uint8)
    return out


def build_walker_row(
    raw_path: Path,
    grid_cols: int,
    grid_rows: int,
    cell_w: int,
    cell_h: int,
    anchor_x: int,
    anchor_y: int,
    target_char_h: int,
    center_mode: str = "torso",
    pause_pair: Tuple[int, int] | None = None,
    walk_ref_indices: List[int] | None = None,
) -> Tuple[List[np.ndarray], Dict]:
    """Extract, uniformly scale, align, and lock a full row of walker/porter frames."""
    raw_cells = slice_raw_sheet(raw_path, grid_cols, grid_rows)

    # Measure raw opaque heights of reference walk frames for a SINGLE UNIFORM scale factor
    ref_idxs = walk_ref_indices if walk_ref_indices is not None else list(range(len(raw_cells)))
    raw_heights = []
    for idx in ref_idxs:
        _, y0, _, y1 = bbox_opaque(raw_cells[idx])
        raw_heights.append(y1 - y0 + 1)
    med_raw_h = float(np.median(raw_heights))
    scale = target_char_h / med_raw_h

    # Ensure tallest frame (e.g. hoisted amphora in pause frame 7) still fits safely with >=4px top margin
    max_raw_h = max(bbox_opaque(rc)[3] - bbox_opaque(rc)[1] + 1 for rc in raw_cells)
    max_allowed_h = anchor_y - 4
    if max_raw_h * scale > max_allowed_h:
        scale = max_allowed_h / max_raw_h

    ds_sprites = [downscale_rgba_clean(rc, scale) for rc in raw_cells]

    out_cells: List[np.ndarray] = []
    for i, spr in enumerate(ds_sprites):
        cx = body_center_x(spr, mode=center_mode)
        paste_x = int(round(anchor_x - cx))
        # Clamp horizontally so sprite never clips cell edges
        x0, _, x1, _ = bbox_opaque(spr)
        if paste_x + x0 < 3:
            paste_x = 3 - x0
        if paste_x + x1 > cell_w - 4:
            paste_x = (cell_w - 4) - x1

        # If this is the 2nd pause frame, lock its feet horizontally to the 1st pause frame
        if pause_pair is not None and i == pause_pair[1]:
            ref_cell = out_cells[pause_pair[0]]
            paste_x = register_dx_by_lower_region(ref_cell, spr, anchor_y, paste_x, y_frac_start=0.62)

        cell = place_sprite_in_cell(spr, cell_w, cell_h, paste_x, anchor_y)
        out_cells.append(cell)

    stats = compute_row_stats(out_cells, anchor_y)
    return out_cells, stats


def build_anvil_smith_row(
    raw_path: Path,
    cell_w: int = 128,
    cell_h: int = 128,
    anchor_x: int = 64,
    anchor_y: int = 120,
    target_body_h: int = 98,
) -> Tuple[List[np.ndarray], Dict]:
    """
    Extract & align the 6-frame L2 blacksmith hammering cycle with ZERO foot/anvil jitter!
    - Uniform scale derived from upright smith body height while keeping raised overhead hammer inside y >= 4.
    - Vertical lock on feet + anvil bottom == anchor_y (120).
    - Horizontal registration of frames 1..5 to Frame 0 using static lower legs + anvil region.
    """
    raw_cells = slice_raw_sheet(raw_path, 3, 2)

    # Frame 1 / Frame 4 have head at top (no overhead hammer exceeding head much), Frame 0 has highest raised hammer
    raw_bboxes = [bbox_opaque(rc) for rc in raw_cells]
    raw_hs = [b[3] - b[1] + 1 for b in raw_bboxes]
    raw_ws = [b[2] - b[0] + 1 for b in raw_bboxes]

    # Scale so tallest frame (raised overhead hammer in col 0) reaches ~112px (leaving 8px top headroom)
    # and smith body height is ~96-102px, while width stays <= 116px inside 128px cell.
    max_raw_h = max(raw_hs)
    max_raw_w = max(raw_ws)
    scale_h = min((anchor_y - 5) / max_raw_h, target_body_h / float(np.median(raw_hs)))
    scale_w = (cell_w - 10) / max_raw_w
    scale = min(scale_h, scale_w)

    ds_sprites = [downscale_rgba_clean(rc, scale) for rc in raw_cells]

    # Place Frame 0 centered on combined smith+anvil bbox (so neither back heel nor anvil clips)
    b0 = bbox_opaque(ds_sprites[0])
    cx0 = 0.5 * (b0[0] + b0[2])
    dx0 = int(round(anchor_x - cx0))
    cell0 = place_sprite_in_cell(ds_sprites[0], cell_w, cell_h, dx0, anchor_y)
    out_cells = [cell0]

    for i in range(1, len(ds_sprites)):
        spr = ds_sprites[i]
        bi = bbox_opaque(spr)
        init_dx = int(round(anchor_x - 0.5 * (bi[0] + bi[2])))
        # Lock static lower 38% (both planted feet + dark anvil block) directly onto Frame 0!
        best_dx = register_dx_by_lower_region(cell0, spr, anchor_y, init_dx, y_frac_start=0.62)
        cell = place_sprite_in_cell(spr, cell_w, cell_h, best_dx, anchor_y)
        out_cells.append(cell)

    # Gentle warm luminance lift ONLY if average is slightly below 85 so smith isn't crushed in night shader
    out_cells = [grade_luminance_if_needed(c, target_min_lum=88.0, target_max_lum=122.0) for c in out_cells]
    # Re-apply Voronoi bleed after any grade
    out_cells = [voronoi_bleed_rgba(c, solid_thresh=128) for c in out_cells]

    stats = compute_row_stats(out_cells, anchor_y)
    return out_cells, stats


def compute_row_stats(cells: List[np.ndarray], anchor_y: int) -> Dict:
    heights = []
    foot_ys = []
    lums = []
    rgbs = []
    magenta_leaks = 0
    for c in cells:
        x0, y0, x1, y1 = bbox_opaque(c, thresh=128)
        heights.append(y1 - y0 + 1)
        foot_ys.append(y1)
        a = c[..., 3] >= 180
        fg = c[a, :3].astype(np.float32)
        if len(fg) > 0:
            rgbs.append(fg)
            lum = 0.299 * fg[:, 0] + 0.587 * fg[:, 1] + 0.114 * fg[:, 2]
            lums.append(float(lum.mean()))
        # Count any visible pixel (a >= 32) with magenta excess > 25
        vis = c[..., 3] >= 32
        vrgb = c[vis, :3].astype(np.float32)
        if len(vrgb) > 0:
            m_exc = np.minimum(vrgb[:, 0], vrgb[:, 2]) - vrgb[:, 1]
            magenta_leaks += int(np.sum(m_exc > 25.0))

    all_fg = np.concatenate(rgbs, axis=0) if rgbs else np.zeros((1, 3))
    drifts = [abs(fy - anchor_y) for fy in foot_ys]
    return {
        "charHeightPx": int(round(float(np.median(heights)))),
        "minHeightPx": int(min(heights)),
        "maxHeightPx": int(max(heights)),
        "footYs": foot_ys,
        "maxFootYDriftPx": int(max(drifts)) if drifts else 0,
        "meanRgb": [round(float(v), 1) for v in all_fg.mean(axis=0)],
        "meanLum": round(float(np.mean(lums)), 1) if lums else 0.0,
        "magentaLeakPx": magenta_leaks,
    }


def assemble_atlas(rows: List[List[np.ndarray]], cell_w: int, cell_h: int) -> np.ndarray:
    num_rows = len(rows)
    num_cols = len(rows[0])
    atlas = np.zeros((num_rows * cell_h, num_cols * cell_w, 4), dtype=np.uint8)
    for r, row_cells in enumerate(rows):
        for c, cell in enumerate(row_cells):
            atlas[r * cell_h : (r + 1) * cell_h, c * cell_w : (c + 1) * cell_w] = cell
    # Global Voronoi check ensures zero alpha==0 pixels are black anywhere in atlas
    return voronoi_bleed_rgba(atlas, solid_thresh=128)


def save_lossless_webp(atlas: np.ndarray, out_path: Path) -> int:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.fromarray(atlas, mode="RGBA")
    im.save(out_path, format="WEBP", lossless=True, exact=True, quality=100, method=6)
    # Verify exact=True preserved Voronoi RGB under alpha==0
    chk = np.array(Image.open(out_path).convert("RGBA"))
    zero_rgb = chk[chk[..., 3] == 0, :3]
    nonzero_bg_pct = float((zero_rgb.sum(axis=-1) > 0).mean() * 100.0) if len(zero_rgb) > 0 else 100.0
    assert nonzero_bg_pct > 99.0, f"Voronoi bleed lost in {out_path}! nonzero_bg_pct={nonzero_bg_pct:.2f}%"
    return out_path.stat().st_size


# ==============================================================================
# Visual QA Sheet Generators
# ==============================================================================

def composite_over(bg_rgb: np.ndarray, fg_rgba: np.ndarray) -> np.ndarray:
    a = fg_rgba[..., 3:4].astype(np.float32) / 255.0
    comp = fg_rgba[..., :3].astype(np.float32) * a + bg_rgb.astype(np.float32) * (1.0 - a)
    return np.clip(np.round(comp), 0, 255).astype(np.uint8)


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
) -> None:
    """
    For each row in atlas, render 3 stacked strips at `zoom`x nearest-neighbor scale:
      1. Over pure magenta #FF00FF (exposes dark/white halos)
      2. Over dark slate #161B22   (exposes light/magenta halos)
      3. Over actual target scene ground/dock texture (verifies real in-game blend)
    With crisp 1px red foot-sole baseline at anchor_y and cyan crosshair at anchor!
    """
    bg_magenta = np.full((cell_h, cell_w, 3), [255, 0, 255], dtype=np.uint8)
    bg_slate = np.full((cell_h, cell_w, 3), [22, 27, 34], dtype=np.uint8)
    bg_scene = cv2.resize(scene_patch_rgb, (cell_w, cell_h), interpolation=cv2.INTER_LINEAR)

    bgs = [("MAGENTA", bg_magenta), ("SLATE", bg_slate), ("SCENE_TEX", bg_scene)]
    pad = 8
    header_h = 24
    strip_w = cols * cell_w * zoom
    strip_h = cell_h * zoom
    total_h = rows * (len(bgs) * (strip_h + header_h + pad) + 12) + pad
    total_w = strip_w + 2 * pad

    canvas = Image.new("RGB", (total_w, total_h), (18, 20, 24))
    draw = ImageDraw.Draw(canvas)

    cur_y = pad
    ax, ay = anchor
    for r in range(rows):
        for bg_name, bg_tile in bgs:
            draw.text((pad + 4, cur_y + 4), f"Row {r} ({row_labels[r]}) — {bg_name} @ {zoom}x  |  red line = anchor_y={ay}", fill=(220, 225, 235))
            cur_y += header_h
            for c in range(cols):
                cell = atlas[r * cell_h : (r + 1) * cell_h, c * cell_w : (c + 1) * cell_w]
                comp = composite_over(bg_tile, cell)
                comp_z = cv2.resize(comp, (cell_w * zoom, cell_h * zoom), interpolation=cv2.INTER_NEAREST)
                # Draw red baseline at exact foot-sole row ay (bottom edge of pixel row ay)
                ly = ay * zoom + zoom - 1
                comp_z[ly : min(strip_h, ly + 1), :] = [255, 40, 40]
                # Draw subtle cyan tick at anchor_x
                lx = ax * zoom + zoom // 2
                comp_z[max(0, ly - 10) : min(strip_h, ly + 6), lx : min(cell_w * zoom, lx + 2)] = [0, 240, 255]
                # Cell right border separator
                comp_z[:, -1] = [70, 75, 85]
                canvas.paste(Image.fromarray(comp_z), (pad + c * cell_w * zoom, cur_y))
            cur_y += strip_h + pad
        cur_y += 12

    out_path.parent.mkdir(parents=True, exist_ok=True)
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
    """Composite an actor cell onto a PIL scene image at realistic scale with a soft grounded shadow."""
    cell_h, cell_w, _ = cell.shape
    scale = target_char_h / char_h_in_cell
    nw = max(4, int(round(cell_w * scale)))
    nh = max(4, int(round(cell_h * scale)))

    spr = cell[:, ::-1, :].copy() if flip_x else cell
    spr_ds = downscale_rgba_clean(spr, scale)
    ax = (cell_w - 1 - anchor[0]) if flip_x else anchor[0]
    ay = anchor[1]
    ax_s = int(round(ax * scale))
    ay_s = int(round(ay * scale))

    # Draw subtle warm-dark elliptical contact shadow at foot_pos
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

    # Composite actor
    spr_im = Image.fromarray(spr_ds, mode="RGBA")
    scene.alpha_composite(spr_im, (fx - ax_s, fy - ay_s))


def make_l3_insitu_qa(atlas: np.ndarray, meta: Dict, out_path: Path) -> None:
    """Paste both L3 dock porters onto l3_river_clean/base.webp at realistic dock & steps scale."""
    base = Image.open(L3_BASE_PATH).convert("RGBA")
    cw, ch = meta["frameWidth"], meta["frameHeight"]
    anchor = tuple(meta["anchor"])
    h0 = meta["variants"][0]["charHeightPx"]
    h1 = meta["variants"][1]["charHeightPx"]

    # 1. Amphora porter walking right across wooden dock center-left (displayHeight ~ 124px)
    paste_actor_with_shadow(base, atlas[0:ch, 0 * cw : 1 * cw], anchor, (505, 622), 124.0, h0, flip_x=False)
    # 2. Crate sailor walking left along right half of wooden dock (displayHeight ~ 128px)
    paste_actor_with_shadow(base, atlas[ch : 2 * ch, 3 * cw : 4 * cw], anchor, (775, 642), 128.0, h1, flip_x=True)
    # 3. Amphora porter pausing/adjusting cargo near left stone steps/stall (displayHeight ~ 112px, slightly farther back)
    paste_actor_with_shadow(base, atlas[0:ch, 7 * cw : 8 * cw], anchor, (270, 565), 110.0, h0, flip_x=False)

    # Create combined view: full scene on top + 2x zoomed foreground dock crop on bottom
    dock_crop = base.crop((140, 410, 960, 740))
    dock_zoom = dock_crop.resize((base.width, int(round(dock_crop.height * base.width / dock_crop.width))), Image.LANCZOS)

    out = Image.new("RGB", (base.width, base.height + dock_zoom.height + 10), (20, 22, 26))
    out.paste(base.convert("RGB"), (0, 0))
    out.paste(dock_zoom.convert("RGB"), (0, base.height + 10))
    out.save(out_path)


def make_l2_insitu_qa(atlas: np.ndarray, meta: Dict, out_path: Path) -> None:
    """
    Composite L2 smiths at realistic 14px scale onto l2_industry_clean_people.webp over base_wild.webp,
    zoomed 300%, PLUS a 14px-downscaled 6-frame animation readability strip (enlarged 4x NN).
    """
    base = Image.open(L2_BASE_WILD_PATH).convert("RGBA")
    ind = Image.open(L2_INDUSTRY_CLEAN_PATH).convert("RGBA")
    base.alpha_composite(ind, (L2_INDUSTRY_RECT[0], L2_INDUSTRY_RECT[1]))

    cw, ch = meta["frameWidth"], meta["frameHeight"]
    anchor = tuple(meta["anchor"])
    h0 = meta["variants"][0]["charHeightPx"]
    h1 = meta["variants"][1]["charHeightPx"]

    # Anvil smith at UV=(0.218, 0.568) -> (293, 429), facing left toward stone anvil OR right at anvil
    u1, v1 = 0.218, 0.568
    p1 = (int(round(u1 * 1344)), int(round(v1 * 756)))
    # Show Frame 0 (raised high hammer) at anvil 1 (15px tall)
    paste_actor_with_shadow(base, atlas[0:ch, 0 * cw : 1 * cw], anchor, (p1[0] + 4, p1[1] + 5), 15.0, h0, flip_x=False)

    # Ore hauler at UV=(0.356, 0.572) -> (478, 432) walking right (14px tall)
    u2, v2 = 0.356, 0.572
    p2 = (int(round(u2 * 1344)), int(round(v2 * 756)))
    paste_actor_with_shadow(base, atlas[ch : 2 * ch, 0 * cw : 1 * cw], anchor, (p2[0] + 10, p2[1] + 4), 14.0, h1, flip_x=False)

    # Extra ore hauler walking across central yard courtyard (13.5px tall)
    paste_actor_with_shadow(base, atlas[ch : 2 * ch, 3 * cw : 4 * cw], anchor, (365, 422), 13.5, h1, flip_x=True)

    # 300% zoomed crop of L2 smelter yard
    crop_box = (170, 345, 565, 485)
    yard_crop = base.crop(crop_box)
    yard_3x = yard_crop.resize((yard_crop.width * 3, yard_crop.height * 3), Image.NEAREST).convert("RGB")

    # Also build a bottom strip showing ALL 6 frames of both rows downscaled to 14px height on ochre yard bg, zoomed 4x NN!
    yard_bg_rgb = np.array(base.crop((290, 410, 330, 450)).convert("RGB"))
    strip_cell_w, strip_cell_h = 28, 24
    nn_zoom = 5
    strip_w = 6 * strip_cell_w * nn_zoom
    strip_h = 2 * strip_cell_h * nn_zoom + 48
    strip = Image.new("RGB", (max(yard_3x.width, strip_w), strip_h), (24, 24, 28))
    sd = ImageDraw.Draw(strip)
    sd.text((12, 6), "Runtime 14px Silhouette Readability Check (downscaled to 14px tall over L2 yard sand, zoomed 5x NN):", fill=(230, 230, 235))

    bg_small = cv2.resize(yard_bg_rgb, (strip_cell_w, strip_cell_h), interpolation=cv2.INTER_AREA)
    for r, (label, rh) in enumerate([("anvil_smith (6f hammer)", h0), ("ore_hauler (6f walk)", h1)]):
        row_y = 28 + r * (strip_cell_h * nn_zoom + 10)
        for c in range(6):
            cell = atlas[r * ch : (r + 1) * ch, c * cw : (c + 1) * cw]
            scale = 14.0 / rh
            ds = downscale_rgba_clean(cell, scale)
            tile = Image.fromarray(bg_small.copy()).convert("RGBA")
            ax_s = int(round(anchor[0] * scale))
            ay_s = int(round(anchor[1] * scale))
            tile.alpha_composite(Image.fromarray(ds, mode="RGBA"), (strip_cell_w // 2 - ax_s, strip_cell_h - 3 - ay_s))
            tile_z = tile.convert("RGB").resize((strip_cell_w * nn_zoom, strip_cell_h * nn_zoom), Image.NEAREST)
            strip.paste(tile_z, (12 + c * (strip_cell_w * nn_zoom + 4), row_y))
        sd.text((12 + 6 * (strip_cell_w * nn_zoom + 4) + 12, row_y + 42), label, fill=(220, 210, 190))

    out = Image.new("RGB", (max(yard_3x.width, strip.width), yard_3x.height + strip.height + 10), (18, 20, 24))
    out.paste(yard_3x, (0, 0))
    out.paste(strip, (0, yard_3x.height + 10))
    out.save(out_path)


def main() -> None:
    ACTORS_DIR.mkdir(parents=True, exist_ok=True)
    QA_DIR.mkdir(parents=True, exist_ok=True)

    # --------------------------------------------------------------------------
    # Asset 1: L3 Dock Porters (1280x320, 8x2, 160x160 per cell, anchor [80,150])
    # --------------------------------------------------------------------------
    print("[1/2] Building l3_dock_porters_8f.webp (1280x320, 8x2, 160x160/cell)...")
    l3_row0_cells, l3_row0_stats = build_walker_row(
        raw_path=QA_DIR / "raw_l3_amphora_porter.jpg",
        grid_cols=4,
        grid_rows=2,
        cell_w=160,
        cell_h=160,
        anchor_x=80,
        anchor_y=150,
        target_char_h=132,
        center_mode="torso",
        pause_pair=(6, 7),
        walk_ref_indices=[0, 1, 2, 3, 4, 5],
    )
    l3_row1_cells, l3_row1_stats = build_walker_row(
        raw_path=QA_DIR / "raw_l3_crate_sailor.jpg",
        grid_cols=4,
        grid_rows=2,
        cell_w=160,
        cell_h=160,
        anchor_x=80,
        anchor_y=150,
        target_char_h=132,
        center_mode="head_and_legs",
        pause_pair=(6, 7),
        walk_ref_indices=[0, 1, 2, 3, 4, 5],
    )
    l3_atlas = assemble_atlas([l3_row0_cells, l3_row1_cells], 160, 160)
    l3_webp_path = ACTORS_DIR / "l3_dock_porters_8f.webp"
    l3_json_path = ACTORS_DIR / "l3_dock_porters_8f.json"
    l3_bytes = save_lossless_webp(l3_atlas, l3_webp_path)

    l3_meta = {
        "image": "l3_dock_porters_8f.webp",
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
                "charHeightPx": l3_row0_stats["charHeightPx"],
                "maxFootYDriftPx": l3_row0_stats["maxFootYDriftPx"],
            },
            {
                "row": 1,
                "id": "crate_sailor",
                "label": "码头木箱水手",
                "charHeightPx": l3_row1_stats["charHeightPx"],
                "maxFootYDriftPx": l3_row1_stats["maxFootYDriftPx"],
            },
        ],
    }
    l3_json_path.write_text(json.dumps(l3_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"  -> Saved {l3_webp_path.name} ({l3_atlas.shape[1]}x{l3_atlas.shape[0]}, {l3_bytes:,} bytes)")
    print(f"     Row 0 (amphora_porter): {l3_row0_stats}")
    print(f"     Row 1 (crate_sailor)  : {l3_row1_stats}")

    # --------------------------------------------------------------------------
    # Asset 2: L2 Bronze Smelter Smiths (768x256, 6x2, 128x128/cell, anchor [64,120])
    # --------------------------------------------------------------------------
    print("[2/2] Building l2_smiths_6f.webp (768x256, 6x2, 128x128/cell)...")
    l2_row0_cells, l2_row0_stats = build_anvil_smith_row(
        raw_path=QA_DIR / "raw_l2_anvil_smith.jpg",
        cell_w=128,
        cell_h=128,
        anchor_x=64,
        anchor_y=120,
        target_body_h=100,
    )
    l2_row1_cells, l2_row1_stats = build_walker_row(
        raw_path=QA_DIR / "raw_l2_ore_hauler.jpg",
        grid_cols=3,
        grid_rows=2,
        cell_w=128,
        cell_h=128,
        anchor_x=64,
        anchor_y=120,
        target_char_h=100,
        center_mode="head_and_legs",
        pause_pair=None,
        walk_ref_indices=[0, 1, 2, 3, 4, 5],
    )
    l2_atlas = assemble_atlas([l2_row0_cells, l2_row1_cells], 128, 128)
    l2_webp_path = ACTORS_DIR / "l2_smiths_6f.webp"
    l2_json_path = ACTORS_DIR / "l2_smiths_6f.json"
    l2_bytes = save_lossless_webp(l2_atlas, l2_webp_path)

    l2_meta = {
        "image": "l2_smiths_6f.webp",
        "cols": 6,
        "rows": 2,
        "frameWidth": 128,
        "frameHeight": 128,
        "anchor": [64, 120],
        "fps": 6.8,
        "facing": "right",
        "walkFrames": [0, 1, 2, 3, 4, 5],
        "idleFrames": [0, 1, 2, 3, 4, 5],
        "variants": [
            {
                "row": 0,
                "id": "anvil_smith",
                "label": "青铜打铁匠",
                "action": "hammer",
                "charHeightPx": l2_row0_stats["charHeightPx"],
                "maxFootYDriftPx": l2_row0_stats["maxFootYDriftPx"],
            },
            {
                "row": 1,
                "id": "ore_hauler",
                "label": "铸坊矿石搬运工",
                "action": "walk",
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
    # Generate Visual Audit & In-Situ QA Images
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
        out_path=QA_DIR / "l3_porters_4x_audit.png",
        row_labels=["amphora_porter", "crate_sailor"],
    )
    make_l3_insitu_qa(l3_atlas, l3_meta, QA_DIR / "l3_porters_insitu.png")

    l2_ind_rgb = np.array(Image.open(L2_INDUSTRY_CLEAN_PATH).convert("RGB"))
    yard_tex = l2_ind_rgb[95:165, 210:310]
    make_audit_sheet(
        atlas=l2_atlas,
        cols=6,
        rows=2,
        cell_w=128,
        cell_h=128,
        anchor=(64, 120),
        scene_patch_rgb=yard_tex,
        zoom=3,
        out_path=QA_DIR / "l2_smiths_4x_audit.png",
        row_labels=["anvil_smith", "ore_hauler"],
    )
    make_l2_insitu_qa(l2_atlas, l2_meta, QA_DIR / "l2_smiths_insitu.png")
    print("[DONE] All sprite sheets, JSON metadata, and QA images generated cleanly.")


if __name__ == "__main__":
    main()
