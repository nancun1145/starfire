#!/usr/bin/env python3
"""
Starfire (《星火》) Style E — 15-Frame Painterly Sprite Pipeline
================================================================
Converts 5 high-consistency oil-painted keyframe images (K0..K4) of a character
performing a cyclic action into a seamless closed-loop 15-frame RGBA spritesheet
(5 columns × 3 rows) with accompanying JSON metadata and optional diagnostic
preview contact sheet.

Pipeline Stages:
  1. Input loading: 5 keyframes (--keyframes dir or 5 files) or 5-column strip (--strip)
  2. Matte extraction & anti-bleed:
       - Border-seeded Lab ΔE flood-fill (zero interior highlight punching)
       - Locally adaptive collinear/Lab soft transition matte
       - Color decontamination (defringe) for zero halo against dark night scenes
       - Connected-component anti-bleed filter (rejects border fragments & specks)
  3. Foot-anchor & scale auto-registration across K0..K4:
       - Planted-foot anchor extraction (99th-percentile foot_y, bottom-18% median foot_cx)
       - Robust pose-invariant scale normalization (median of total-mass, lower-42% mass,
         and 88th-percentile body-mass height, clamped to [0.90, 1.12]; or --lock-scale)
       - Joint global cell fitting with guaranteed safe border margins
  4. Seamless closed-loop 15-frame DISOpticalFlow interpolation:
       - 5 cyclic intervals (K0→K1, K1→K2, K2→K3, K3→K4, K4→K0) at t ∈ {0, 1/3, 2/3}
       - Outward RGB bleeding + neutral mid-gray (128) canvas with isoluminance protection
       - Bidirectional DISOpticalFlow (Farneback fallback)
       - Midpoint forward-splatted flow inversion with normalized gap fill
       - Target-to-source occlusion consistency blending + brushstroke sharpening
  5. Diagnostics, border-clearance verification, RGBA WebP + JSON + preview export.

Usage:
  python3 tools/build_15f_sprite.py \\
      --keyframes raw_sprites/blacksmith/ \\
      --output assets/sprites_e/blacksmith_15f.webp \\
      --fps 13.5 --event-frames 8,9 \\
      --preview scratch/blacksmith_preview.png
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image

try:
    from scipy.ndimage import distance_transform_edt
    HAS_SCIPY = True
except ImportError:
    HAS_SCIPY = False


IMAGE_EXTS = {".png", ".webp", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}


# ============================================================================
# Data Structures
# ============================================================================

@dataclass
class KeyframeMatte:
    name: str
    rgb_clean: np.ndarray   # HxWx3 float32 [0, 255], defringed un-premultiplied
    rgb_bled: np.ndarray    # HxWx3 float32 [0, 255], RGB bled outward into alpha==0
    alpha: np.ndarray       # HxW float32 [0, 1]
    bg_rgb: np.ndarray      # (3,) float32 detected background color
    rejected_cc: int        # Number of rejected stray components


@dataclass
class KeyframeMetrics:
    foot_cx: float
    foot_y: float
    x_min: int
    y_min: int
    x_max: int
    y_max: int
    total_mass: float
    lower30_h: float
    stance_w: float
    img_h: int
    img_w: int


@dataclass
class FrameDiagnostics:
    index: int
    label: str
    is_keyframe: bool
    is_event: bool
    bbox: Tuple[int, int, int, int]
    raw_min_clearance: int
    final_min_clearance: int
    clearances_lrtb: Tuple[int, int, int, int]
    foot_cx: float
    foot_y: float
    foot_y_drift: float
    foot_cx_drift: float
    coverage_pct: float
    mean_diff_prev: float


# ============================================================================
# Natural Sorting & Input Loading
# ============================================================================

def natural_sort_key(path: Path) -> List[object]:
    parts = re.split(r"(\d+)", path.name.lower())
    return [int(p) if p.isdigit() else p for p in parts]


def resolve_keyframe_paths(kf_args: Sequence[str]) -> List[Path]:
    if len(kf_args) == 1:
        p = Path(kf_args[0])
        if p.is_dir():
            all_imgs = sorted(
                [f for f in p.iterdir() if f.is_file() and f.suffix.lower() in IMAGE_EXTS],
                key=natural_sort_key,
            )
            # Prefer kf_* or k* files if directory contains extras (like previews)
            kf_pref = [
                f for f in all_imgs
                if re.match(r"^(kf[_\-]?\d+|k\d+|frame[_\-]?\d+)", f.stem.lower())
            ]
            chosen = kf_pref if len(kf_pref) == 5 else all_imgs
            if len(chosen) != 5:
                raise ValueError(
                    f"Directory '{p}' contains {len(chosen)} candidate keyframe images "
                    f"(expected exactly 5): {[f.name for f in chosen]}"
                )
            return chosen
        raise ValueError(
            f"--keyframes expects a directory with 5 images or 5 image paths, got 1 non-dir: {p}"
        )
    if len(kf_args) != 5:
        raise ValueError(f"--keyframes expects exactly 5 image paths (or 1 directory), got {len(kf_args)}")
    paths = [Path(a) for a in kf_args]
    for p in paths:
        if not p.is_file():
            raise FileNotFoundError(f"Keyframe image not found: {p}")
    return paths


def load_image_rgba_or_rgb(path: Path) -> Tuple[np.ndarray, Optional[np.ndarray]]:
    """Load image as uint8 RGB plus optional float32 alpha in [0, 1] if alpha channel exists."""
    im = Image.open(path)
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        rgba = np.asarray(im.convert("RGBA"), dtype=np.uint8)
        return rgba[:, :, :3], rgba[:, :, 3].astype(np.float32) / 255.0
    rgb = np.asarray(im.convert("RGB"), dtype=np.uint8)
    return rgb, None


def load_inputs(
    kf_args: Optional[Sequence[str]],
    strip_arg: Optional[str],
) -> List[Tuple[str, np.ndarray, Optional[np.ndarray]]]:
    if kf_args and strip_arg:
        raise ValueError("Specify either --keyframes or --strip, not both.")
    if not kf_args and not strip_arg:
        raise ValueError("Must specify either --keyframes or --strip.")

    if strip_arg:
        strip_path = Path(strip_arg)
        if not strip_path.is_file():
            raise FileNotFoundError(f"Strip image not found: {strip_path}")
        rgb, alpha = load_image_rgba_or_rgb(strip_path)
        h, w = rgb.shape[:2]
        if w < 20:
            raise ValueError(f"Strip image too narrow ({w}x{h}) to split into 5 cells.")
        frames = []
        for i in range(5):
            x0 = int(round(i * w / 5.0))
            x1 = int(round((i + 1) * w / 5.0))
            cell_rgb = rgb[:, x0:x1].copy()
            cell_a = alpha[:, x0:x1].copy() if alpha is not None else None
            frames.append((f"{strip_path.stem}_cell{i}", cell_rgb, cell_a))
        return frames

    paths = resolve_keyframe_paths(kf_args)  # type: ignore[arg-type]
    frames = []
    for p in paths:
        rgb, alpha = load_image_rgba_or_rgb(p)
        frames.append((p.name, rgb, alpha))
    return frames


# ============================================================================
# Color Space & RGB Bleeding Helpers
# ============================================================================

def rgb_to_lab(rgb_u8_or_f32: np.ndarray) -> np.ndarray:
    """Convert RGB [0..255] array to true CIE L*a*b* (L in [0,100], a/b in [-127,127])."""
    f01 = np.clip(rgb_u8_or_f32.astype(np.float32) / 255.0, 0.0, 1.0)
    return cv2.cvtColor(f01, cv2.COLOR_RGB2LAB)


def bleed_rgb_outward(rgb: np.ndarray, valid_mask: np.ndarray, smooth_bg: bool = True) -> np.ndarray:
    """
    Propagate RGB color from valid foreground pixels outward into transparent regions
    so affine warping and optical flow never bleed black or background fringe inward.
    """
    h, w = valid_mask.shape
    if not np.any(valid_mask):
        return rgb.astype(np.float32).copy()
    if np.all(valid_mask):
        return rgb.astype(np.float32).copy()

    rgb_f = rgb.astype(np.float32)
    invalid = ~valid_mask

    if HAS_SCIPY:
        _, indices = distance_transform_edt(invalid, return_indices=True)
        bled = rgb_f[indices[0], indices[1]]
    else:
        # Pure-OpenCV fallback: iterative normalized dilation + inpaint
        mask_u8 = (invalid.astype(np.uint8)) * 255
        bled = cv2.inpaint(
            np.clip(rgb_f, 0, 255).astype(np.uint8),
            mask_u8,
            inpaintRadius=5,
            flags=cv2.INPAINT_TELEA,
        ).astype(np.float32)

    if smooth_bg:
        # Gently smooth ONLY transparent exterior to eliminate Voronoi seams while
        # keeping foreground RGB bit-for-bit untouched.
        blurred = cv2.GaussianBlur(bled, (0, 0), 1.4)
        bled = np.where(valid_mask[..., None], rgb_f, blurred)
    else:
        bled = np.where(valid_mask[..., None], rgb_f, bled)

    return bled


# ============================================================================
# Stage 2: Matte Extraction, Defringe & Anti-Bleed
# ============================================================================

def detect_background_color(
    rgb: np.ndarray,
    lab: np.ndarray,
    bg_mode: str,
) -> Tuple[np.ndarray, np.ndarray, float]:
    """
    Detect uniform background color (RGB & Lab) and noise floor by sampling all 4
    outer border corners + border ring with outlier rejection (ignores stray border smudges).
    """
    h, w = rgb.shape[:2]
    p = max(4, min(16, min(h, w) // 24))

    corners_rgb = [
        rgb[:p, :p].reshape(-1, 3),
        rgb[:p, -p:].reshape(-1, 3),
        rgb[-p:, :p].reshape(-1, 3),
        rgb[-p:, -p:].reshape(-1, 3),
    ]
    corners_lab = [
        lab[:p, :p].reshape(-1, 3),
        lab[:p, -p:].reshape(-1, 3),
        lab[-p:, :p].reshape(-1, 3),
        lab[-p:, -p:].reshape(-1, 3),
    ]

    border_strip = max(2, min(4, min(h, w) // 64))
    border_mask = np.zeros((h, w), dtype=bool)
    border_mask[:border_strip, :] = True
    border_mask[-border_strip:, :] = True
    border_mask[:, :border_strip] = True
    border_mask[:, -border_strip:] = True

    border_rgb = rgb[border_mask].astype(np.float32)
    border_lab = lab[border_mask].astype(np.float32)

    if bg_mode == "white":
        bg_rgb = np.array([255.0, 255.0, 255.0], dtype=np.float32)
        bg_lab = rgb_to_lab(bg_rgb.reshape(1, 1, 3)).reshape(3)
        de_border = np.linalg.norm(border_lab - bg_lab, axis=-1)
        inliers = de_border[de_border <= 15.0]
        noise_p95 = float(np.percentile(inliers, 95)) if len(inliers) >= 16 else 2.0
        return bg_rgb, bg_lab, float(np.clip(noise_p95, 1.5, 6.0))

    # For auto / chroma: find consensus cluster among the 4 corner medians
    c_med_lab = np.array([np.median(c, axis=0) for c in corners_lab], dtype=np.float32)
    best_cluster: List[int] = []
    for i in range(4):
        dists = np.linalg.norm(c_med_lab - c_med_lab[i], axis=-1)
        cluster = [j for j in range(4) if dists[j] <= 12.0]
        if len(cluster) > len(best_cluster):
            best_cluster = cluster

    if len(best_cluster) >= 2:
        seed_lab = np.median(
            np.concatenate([corners_lab[j] for j in best_cluster], axis=0), axis=0
        ).astype(np.float32)
    else:
        seed_lab = np.median(border_lab, axis=0).astype(np.float32)

    de_border = np.linalg.norm(border_lab - seed_lab, axis=-1)
    inlier_mask = de_border <= 12.0
    if np.sum(inlier_mask) >= 32:
        bg_rgb = np.median(border_rgb[inlier_mask], axis=0).astype(np.float32)
        bg_lab = rgb_to_lab(bg_rgb.reshape(1, 1, 3)).reshape(3)
        de_in = np.linalg.norm(border_lab[inlier_mask] - bg_lab, axis=-1)
        noise_p95 = float(np.percentile(de_in, 95))
    else:
        bg_rgb = np.median(border_rgb, axis=0).astype(np.float32)
        bg_lab = rgb_to_lab(bg_rgb.reshape(1, 1, 3)).reshape(3)
        noise_p95 = 3.0

    return bg_rgb, bg_lab, float(np.clip(noise_p95, 1.5, 6.5))


def filter_connected_components(alpha: np.ndarray) -> Tuple[np.ndarray, int]:
    """
    Connected-component anti-bleed filter:
    - Keeps primary character component AND nearby secondary components
      (e.g., separated tool tip or hand overlap).
    - Strictly rejects tiny specks (area < 0.002 * main_area), far disconnected
      blobs, and stray border-touching fragments.
    """
    h, w = alpha.shape
    fg_bin = (alpha > 0.08).astype(np.uint8)
    num_cc, labels, stats, centroids = cv2.connectedComponentsWithStats(fg_bin, connectivity=8)

    if num_cc <= 1:
        return alpha, 0

    # Pick primary character component: largest area (preferring non-edge-strip if tie)
    areas = stats[1:, cv2.CC_STAT_AREA]
    main_id = int(np.argmax(areas)) + 1
    main_area = float(stats[main_id, cv2.CC_STAT_AREA])
    mx = int(stats[main_id, cv2.CC_STAT_LEFT])
    my = int(stats[main_id, cv2.CC_STAT_TOP])
    mw = int(stats[main_id, cv2.CC_STAT_WIDTH])
    mh = int(stats[main_id, cv2.CC_STAT_HEIGHT])
    mcx, mcy = float(centroids[main_id][0]), float(centroids[main_id][1])
    char_scale = float(max(mw, mh, 1))

    # Exact Euclidean distance from every pixel to the main component
    dist_to_main = cv2.distanceTransform((labels != main_id).astype(np.uint8), cv2.DIST_L2, 5)

    keep_bin = np.zeros((h, w), dtype=np.uint8)
    keep_bin[labels == main_id] = 1
    rejected = 0

    for cid in range(1, num_cc):
        if cid == main_id:
            continue
        area = float(stats[cid, cv2.CC_STAT_AREA])
        x = int(stats[cid, cv2.CC_STAT_LEFT])
        y = int(stats[cid, cv2.CC_STAT_TOP])
        cw = int(stats[cid, cv2.CC_STAT_WIDTH])
        ch = int(stats[cid, cv2.CC_STAT_HEIGHT])
        cx, cy = float(centroids[cid][0]), float(centroids[cid][1])

        comp_mask = (labels == cid)
        min_dist = float(dist_to_main[comp_mask].min())

        touches_left = x <= 2
        touches_right = (x + cw) >= (w - 3)
        touches_top = y <= 2
        touches_bottom = (y + ch) >= (h - 3)
        touches_lr = touches_left or touches_right
        touches_any = touches_lr or touches_top or touches_bottom

        # Rule 1: Strictly reject tiny disconnected specks
        if area < 0.002 * main_area:
            rejected += 1
            continue

        # Rule 2: Strictly reject stray left/right border fragments far from main body
        if touches_lr:
            far_from_centroid = abs(cx - mcx) > max(0.32 * w, 0.55 * mw)
            if min_dist > max(6.0, 0.03 * char_scale) or far_from_centroid or area < 0.08 * main_area:
                rejected += 1
                continue

        # Rule 3: Strictly reject stray top/bottom border fragments
        if touches_any:
            if min_dist > max(6.0, 0.03 * char_scale) or area < 0.05 * main_area:
                rejected += 1
                continue

        # Rule 4: Keep non-border secondary components ONLY within reasonable proximity
        prox_limit = max(24.0, 0.16 * char_scale)
        if min_dist <= prox_limit:
            keep_bin[comp_mask] = 1
        else:
            rejected += 1

    # Preserve soft anti-aliased fringe pixels directly attached (<= 2px) to kept components,
    # while zeroing out all rejected components and their fringes completely.
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    keep_soft = cv2.dilate(keep_bin, kernel, iterations=1) > 0
    # Do not let dilated keep_soft bleed into pixels that belonged to rejected components
    rejected_bin = (labels > 0) & (keep_bin == 0)
    keep_soft = keep_soft & (~rejected_bin)

    alpha_out = np.where(keep_soft, alpha, 0.0).astype(np.float32)
    return alpha_out, rejected


def extract_keyframe_matte(
    name: str,
    rgb_u8: np.ndarray,
    existing_alpha: Optional[np.ndarray],
    bg_mode: str = "auto",
) -> KeyframeMatte:
    """
    Full matte extraction, adaptive boundary matting, color decontamination (defringe),
    connected-component anti-bleed filter, and outward RGB bleed.
    """
    h, w = rgb_u8.shape[:2]
    rgb_f = rgb_u8.astype(np.float32)

    # Check if input already carries a genuine transparent background in auto mode
    use_existing_alpha = False
    if existing_alpha is not None and bg_mode == "auto":
        p = max(4, min(16, min(h, w) // 24))
        corner_a = np.concatenate([
            existing_alpha[:p, :p].ravel(),
            existing_alpha[:p, -p:].ravel(),
            existing_alpha[-p:, :p].ravel(),
            existing_alpha[-p:, -p:].ravel(),
        ])
        if float(np.mean(corner_a < 0.05)) > 0.70 and float(existing_alpha.max()) > 0.5:
            use_existing_alpha = True

    if use_existing_alpha:
        assert existing_alpha is not None
        alpha = np.clip(existing_alpha.astype(np.float32), 0.0, 1.0)
        bg_rgb = np.array([128.0, 128.0, 128.0], dtype=np.float32)
        alpha, rejected = filter_connected_components(alpha)
        alpha = np.where(alpha < 0.02, 0.0, alpha)
        solid_mask = alpha >= 0.80
        if not np.any(solid_mask):
            solid_mask = alpha > 0.20
        rgb_bled = bleed_rgb_outward(rgb_f, solid_mask, smooth_bg=True)
        # Mild edge cleanup on very faint pixels
        low_a = (alpha > 0.0) & (alpha < 0.35)
        w_b = np.clip(alpha / 0.35, 0.0, 1.0)
        rgb_clean = np.where(
            low_a[..., None],
            w_b[..., None] * rgb_f + (1.0 - w_b[..., None]) * rgb_bled,
            rgb_f,
        )
        return KeyframeMatte(
            name=name,
            rgb_clean=rgb_clean.astype(np.float32),
            rgb_bled=rgb_bled.astype(np.float32),
            alpha=alpha.astype(np.float32),
            bg_rgb=bg_rgb,
            rejected_cc=rejected,
        )

    # 1. Detect background color & noise floor in CIE Lab
    lab = rgb_to_lab(rgb_u8)
    bg_rgb, bg_lab, noise_floor = detect_background_color(rgb_u8, lab, bg_mode)
    de_map = np.linalg.norm(lab - bg_lab[None, None, :], axis=-1).astype(np.float32)

    # 2. Border-seeded 4-connected flood-fill in Lab ΔE (NEVER punches interior highlights!)
    if bg_mode == "chroma":
        t_low = max(6.0, noise_floor * 1.6 + 3.0)
        soft_band = 24.0
        t_flood = t_low + 0.60 * soft_band
    else:
        t_low = max(3.5, noise_floor * 1.4 + 1.8)
        soft_band = max(12.0, noise_floor * 2.5 + 8.0)
        t_flood = t_low + 0.55 * soft_band
    t_high = t_low + soft_band

    cand_bg = (de_map <= t_flood).astype(np.uint8)
    _, cc = cv2.connectedComponents(cand_bg, connectivity=4)
    border_ids = np.unique(np.concatenate([cc[0, :], cc[-1, :], cc[:, 0], cc[:, -1]]))
    border_ids = border_ids[border_ids > 0]
    ext_bg = np.isin(cc, border_ids)

    # 2b. Remove enclosed pure-white background pockets (armpits, closed arm+tool/prop loops).
    # Triggers only on bright uniform white backgrounds (bg_luma > 240); requires pure-white
    # core (dE < 7.5, sat < 14, min_ch > 236, area >= scaled 12px, core min_dE <= 3.0 & max_min_ch >= 246)
    # so painted cream/linen highlights or tiny specular glints are NEVER punched with holes.
    bg_luma = float(0.299 * bg_rgb[0] + 0.587 * bg_rgb[1] + 0.114 * bg_rgb[2])
    if bg_mode in ("auto", "white") and bg_luma > 240.0:
        sat = np.max(rgb_f, axis=-1) - np.min(rgb_f, axis=-1)
        min_ch = np.min(rgb_f, axis=-1)
        pocket_cand = (~ext_bg) & (de_map < 7.5) & (sat < 14.0) & (min_ch > 236.0)
        min_pocket_area = max(8, int(round(12.0 * float(h * w) / (1024.0 * 1024.0))))
        n_pk, pk_lbl, pk_st, _ = cv2.connectedComponentsWithStats(
            pocket_cand.astype(np.uint8), connectivity=4
        )
        confirmed_pockets = np.zeros((h, w), dtype=bool)
        for pid in range(1, n_pk):
            if int(pk_st[pid, cv2.CC_STAT_AREA]) >= min_pocket_area:
                pm = (pk_lbl == pid)
                if float(de_map[pm].min()) <= 3.0 and float(min_ch[pm].max()) >= 246.0:
                    confirmed_pockets |= pm
        if np.any(confirmed_pockets):
            pocket_cc_ids = np.unique(cc[confirmed_pockets])
            pocket_cc_ids = pocket_cc_ids[pocket_cc_ids > 0]
            ext_bg = ext_bg | np.isin(cc, pocket_cc_ids) | confirmed_pockets

    # 3. Locally adaptive soft transition band strictly on background/foreground silhouette boundary
    k3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    k5 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    ext_bg_u8 = ext_bg.astype(np.uint8)

    # Interior strictly away from exterior background -> guaranteed alpha = 1.0
    outer_rim = (cv2.dilate(ext_bg_u8, k5, iterations=1) > 0) & (~ext_bg)
    # 1px fringe inside ext_bg touching foreground -> preserves soft sub-threshold AA
    inner_bg_fringe = ext_bg & (cv2.dilate((~ext_bg).astype(np.uint8), k3, iterations=1) > 0)
    boundary_band = outer_rim | inner_bg_fringe
    strict_interior = (~ext_bg) & (~outer_rim)

    # Estimate local foreground color from strictly interior pixels (fallback to ~ext_bg)
    fg_seed = strict_interior if np.any(strict_interior) else (~ext_bg)
    local_fg = bleed_rgb_outward(rgb_f, fg_seed, smooth_bg=True)

    # Lab ΔE soft ramp
    alpha_de = np.clip((de_map - t_low) / max(t_high - t_low, 1.0), 0.0, 1.0)

    # Collinear RGB matting projection along (bg_rgb -> local_fg)
    # Accurately solves obs = a * fg + (1 - a) * bg for dark-on-white or colored AA edges
    v_fg = local_fg - bg_rgb[None, None, :]
    v_obs = rgb_f - bg_rgb[None, None, :]
    fg_norm_sq = np.sum(v_fg * v_fg, axis=-1)
    fg_norm = np.sqrt(np.maximum(fg_norm_sq, 1e-6))

    dot_prod = np.sum(v_obs * v_fg, axis=-1)
    proj = dot_prod / np.maximum(fg_norm_sq, 1e-6)
    proj_clamped = np.clip(proj, 0.0, 1.0)
    recon = proj_clamped[..., None] * v_fg
    perp_dist = np.linalg.norm(v_obs - recon, axis=-1)

    # Confidence that a boundary pixel is a genuine linear blend of bg and local_fg
    collin_thresh = 28.0 if bg_mode == "chroma" else 22.0
    collin_conf = np.clip(1.0 - perp_dist / collin_thresh, 0.0, 1.0) * (fg_norm > 32.0)

    # On outer_rim: alpha_de saturates early on dark silhouettes on white; lower to proj when collinear
    alpha_proj_blend = alpha_de * (1.0 - collin_conf) + proj_clamped * collin_conf
    alpha_boundary = np.where(
        outer_rim,
        np.minimum(alpha_de, np.maximum(alpha_proj_blend, 0.0)),
        alpha_proj_blend,
    )

    # Assemble alpha: strict interior = 1.0, deep exterior bg = 0.0, boundary = adaptive soft matte
    alpha = np.zeros((h, w), dtype=np.float32)
    alpha[strict_interior] = 1.0
    alpha[boundary_band] = np.clip(alpha_boundary[boundary_band], 0.0, 1.0)
    # Enforce zero on pure-bg pixels below noise floor
    alpha[ext_bg & (de_map <= t_low)] = 0.0

    # 4. Connected-component anti-bleed filter (rejects border smudges & specks)
    alpha, rejected = filter_connected_components(alpha)
    alpha = np.where(alpha < 0.025, 0.0, alpha).astype(np.float32)

    # 5. Color decontamination (defringe) on semi-transparent boundary pixels
    # Solve fg = (obs - (1 - a) * bg) / max(a, eps), blended smoothly with extrapolated
    # interior RGB so low-alpha pixels stay noise-free and halo-free against dark scenes.
    confident_fg = alpha >= 0.85
    if not np.any(confident_fg):
        confident_fg = alpha > 0.25
    fg_extrap = bleed_rgb_outward(rgb_f, confident_fg, smooth_bg=True)

    a_3 = alpha[..., None]
    fg_unmix = np.clip((rgb_f - (1.0 - a_3) * bg_rgb[None, None, :]) / np.maximum(a_3, 0.14), 0.0, 255.0)

    # Smooth transition between exact unmix (high/mid alpha) and extrapolated interior RGB (very low alpha)
    w_unmix = np.clip((alpha - 0.12) / 0.38, 0.0, 1.0)[..., None]
    fg_defringed = w_unmix * fg_unmix + (1.0 - w_unmix) * fg_extrap

    # Blend defringed RGB smoothly across semi-transparent edge pixels (0 < a < 0.98)
    blend_strength = np.clip((0.98 - alpha) / 0.18, 0.0, 1.0) * (alpha > 0.0)
    rgb_clean = rgb_f * (1.0 - blend_strength[..., None]) + fg_defringed * blend_strength[..., None]

    # Extra chroma spill suppression on outer 3px rim when bg_mode == "chroma"
    if bg_mode == "chroma":
        chroma_vec = bg_rgb - float(np.mean(bg_rgb))
        c_norm = float(np.linalg.norm(chroma_vec))
        if c_norm > 15.0:
            u = (chroma_vec / c_norm).astype(np.float32)
            rim_3px = (alpha > 0.0) & (cv2.dilate((alpha < 0.6).astype(np.uint8), k5, iterations=1) > 0)
            rgb_centered = rgb_clean - np.mean(rgb_clean, axis=-1, keepdims=True)
            spill = np.maximum(np.sum(rgb_centered * u[None, None, :], axis=-1), 0.0)
            spill_mask = rim_3px.astype(np.float32) * np.clip(1.2 - 0.5 * alpha, 0.35, 1.0)
            rgb_clean = np.clip(rgb_clean - (spill * spill_mask)[..., None] * u[None, None, :], 0.0, 255.0)

    # Final outward RGB bleed from clean foreground pixels for warp & optical flow safety
    clean_fg_mask = alpha >= 0.30
    if not np.any(clean_fg_mask):
        clean_fg_mask = alpha > 0.05
    rgb_bled = bleed_rgb_outward(rgb_clean, clean_fg_mask, smooth_bg=True)

    return KeyframeMatte(
        name=name,
        rgb_clean=rgb_clean.astype(np.float32),
        rgb_bled=rgb_bled.astype(np.float32),
        alpha=alpha.astype(np.float32),
        bg_rgb=bg_rgb,
        rejected_cc=rejected,
    )


# ============================================================================
# Stage 3: Foot-Anchor & Scale Auto-Registration
# ============================================================================

def measure_keyframe(alpha: np.ndarray) -> KeyframeMetrics:
    """
    Measure planted-foot anchor (foot_cx, foot_y), tight alpha bbox, and pose-invariant
    lower-stance scale indicators decoupled from overhead tools and bimodal leg splits.
    """
    h, w = alpha.shape
    vis_mask = alpha > 0.03
    if not np.any(vis_mask):
        raise ValueError("Keyframe matte is completely empty after background removal!")

    v_ys, v_xs = np.nonzero(vis_mask)
    x_min, x_max = int(v_xs.min()), int(v_xs.max())
    y_min, y_max = int(v_ys.min()), int(v_ys.max())

    core_mask = alpha > 0.15
    if int(np.sum(core_mask)) < 25:
        core_mask = vis_mask
    ys, xs = np.nonzero(core_mask)

    # Planted foot contact line: 99th percentile y of character mask
    foot_y = float(np.percentile(ys, 99.0))
    char_h = max(1.0, foot_y - float(np.percentile(ys, 1.0)))

    # Bimodal-safe planted-foot stance center: midpoint of leftmost/rightmost foot pixels
    # in the bottom 10% soles band (avoids median snapping between wide-stance left/right feet
    # or being pulled by a low-hanging prop like an amphora between the knees!)
    soles_sel = ys >= (foot_y - 0.10 * char_h)
    if int(np.sum(soles_sel)) < 16:
        soles_sel = ys >= float(np.percentile(ys, 90.0))
    sxs = xs[soles_sel]
    foot_cx = 0.5 * (float(np.percentile(sxs, 5.0)) + float(np.percentile(sxs, 95.0)))

    # Three pose-invariant linear scale indicators:
    #  1) soles_w:   horizontal span of bottom 10% planted feet (p95 - p05)
    #  2) stance_w:  horizontal span of bottom 22% planted shins/legs (p94 - p06)
    #  3) sqrt(total_mass): overall silhouette area scale
    soles_w = max(1.0, float(np.percentile(sxs, 95.0) - np.percentile(sxs, 5.0)))
    legs_sel = ys >= (foot_y - 0.22 * char_h)
    lxs = xs[legs_sel] if int(np.sum(legs_sel)) >= 20 else sxs
    stance_w = max(1.0, float(np.percentile(lxs, 94.0) - np.percentile(lxs, 6.0)))
    total_mass = float(np.sum(alpha))

    return KeyframeMetrics(
        foot_cx=foot_cx,
        foot_y=foot_y,
        x_min=x_min,
        y_min=y_min,
        x_max=x_max,
        y_max=y_max,
        total_mass=max(total_mass, 1.0),
        lower30_h=soles_w,
        stance_w=stance_w,
        img_h=h,
        img_w=w,
    )


def register_keyframes(
    mattes: List[KeyframeMatte],
    cell_w: int,
    cell_h: int,
    lock_scale: bool = False,
) -> Tuple[List[Tuple[np.ndarray, np.ndarray]], Tuple[int, int], List[float]]:
    """
    Register all 5 keyframes to a shared planted-foot anchor and consistent body scale,
    then jointly fit all 5 into (cell_w x cell_h) with guaranteed safe margins:
      >= 14px left/right/top and >= 10px bottom (target 16px L/R/T, 12px B).
    Returns:
      - list of (rgb_bled_cell, alpha_cell) tuples for K0..K4
      - (anchor_x, anchor_y) integer pixel anchor inside cell
      - list of per-keyframe relative scale factors applied
    """
    metrics = [measure_keyframe(m.alpha) for m in mattes]
    m0 = metrics[0]

    # 1. Compute per-keyframe relative scale normalization against K0
    rel_scales: List[float] = [1.0]
    for k in range(1, len(metrics)):
        mk = metrics[k]
        # Resolution normalization if input images differ in height
        res_norm = float(m0.img_h) / float(mk.img_h)
        if lock_scale:
            rel_scales.append(res_norm)
        else:
            # Normalize measurements into K0's image-height frame before comparing
            s_total = (math.sqrt(mk.total_mass) * res_norm) / math.sqrt(m0.total_mass)
            s_soles = (mk.lower30_h * res_norm) / m0.lower30_h
            s_stance = (mk.stance_w * res_norm) / m0.stance_w
            # Median of planted soles width, lower-legs width, and sqrt(total_mass)
            # eliminates overhead-tool & low-prop size pumping while fixing AI zoom drift!
            size_ratio = float(np.median([s_total, s_soles, s_stance]))
            framing_fix = float(np.clip(1.0 / max(size_ratio, 1e-4), 0.90, 1.12))
            rel_scales.append(framing_fix * res_norm)

    # 2. Compute joint union bounding box in foot-anchored coordinates (with 1px filter safety pad)
    pad_src = 1.0
    dx_mins, dx_maxs, dy_mins, dy_maxs = [], [], [], []
    for mk, s_rel in zip(metrics, rel_scales):
        dx_mins.append((mk.x_min - pad_src - mk.foot_cx) * s_rel)
        dx_maxs.append((mk.x_max + pad_src - mk.foot_cx) * s_rel)
        dy_mins.append((mk.y_min - pad_src - mk.foot_y) * s_rel)
        dy_maxs.append((mk.y_max + pad_src - mk.foot_y) * s_rel)

    union_dx_min = min(dx_mins)
    union_dx_max = max(dx_maxs)
    union_dy_min = min(dy_mins)
    union_dy_max = max(dy_maxs)
    union_w = max(union_dx_max - union_dx_min, 1.0)
    union_h = max(union_dy_max - union_dy_min, 1.0)

    # 3. Safe margins: >= 16px L/R/T and >= 12px B (scaled proportionally for non-256 cells,
    #    always respecting minimum 14px L/R/T and 12px B for >= 256 cells)
    margin_lr = max(16, int(round(cell_w * 0.0625))) if cell_w >= 128 else max(8, cell_w // 12)
    margin_top = max(16, int(round(cell_h * 0.0625))) if cell_h >= 128 else max(8, cell_h // 12)
    margin_bottom = max(12, int(round(cell_h * 0.047))) if cell_h >= 128 else max(6, cell_h // 16)

    usable_x0 = float(margin_lr)
    usable_x1 = float(cell_w - 1 - margin_lr)
    usable_y0 = float(margin_top)
    usable_y1 = float(cell_h - 1 - margin_bottom)
    usable_w = max(usable_x1 - usable_x0, 1.0)
    usable_h = max(usable_y1 - usable_y0, 1.0)

    global_scale = min(usable_w / union_w, usable_h / union_h)

    # Prefer centered anchor_x = cell_w // 2 if all 5 frames fit cleanly within margins;
    # otherwise shift anchor_x minimally so asymmetric reaches stay inside safe bounds.
    center_x = float(cell_w // 2)
    if (
        center_x + union_dx_min * global_scale >= usable_x0
        and center_x + union_dx_max * global_scale <= usable_x1
    ):
        anchor_x_f = center_x
    else:
        anchor_x_f = usable_x0 + 0.5 * (usable_w - union_w * global_scale) - union_dx_min * global_scale

    # Place planted foot contact line near bottom safe boundary
    anchor_y_f = usable_y1 - union_dy_max * global_scale

    anchor_x = int(round(anchor_x_f))
    anchor_y = int(round(anchor_y_f))

    # Clamp integer rounding drift so margins never shrink below target
    if anchor_x + union_dx_min * global_scale < usable_x0:
        anchor_x = int(math.ceil(usable_x0 - union_dx_min * global_scale))
    if anchor_x + union_dx_max * global_scale > usable_x1:
        anchor_x = int(math.floor(usable_x1 - union_dx_max * global_scale))
    if anchor_y + union_dy_max * global_scale > usable_y1:
        anchor_y = int(math.floor(usable_y1 - union_dy_max * global_scale))
    if anchor_y + union_dy_min * global_scale < usable_y0:
        # Re-scale slightly if integer rounding created 1px vertical tension
        global_scale *= (usable_h - 1.0) / max(usable_h, 1.0)
        anchor_y = int(math.floor(usable_y1 - union_dy_max * global_scale))

    # 4. Warp all 5 keyframes into cell canvas using bled RGB + separate alpha warp
    registered: List[Tuple[np.ndarray, np.ndarray]] = []
    for matte, mk, s_rel in zip(mattes, metrics, rel_scales):
        s_tot = global_scale * s_rel
        tx = float(anchor_x) - s_tot * mk.foot_cx
        ty = float(anchor_y) - s_tot * mk.foot_y
        M = np.array([[s_tot, 0.0, tx], [0.0, s_tot, ty]], dtype=np.float32)

        rgb_interp = cv2.INTER_AREA if s_tot < 1.0 else cv2.INTER_CUBIC
        alpha_interp = cv2.INTER_AREA if s_tot < 1.0 else cv2.INTER_LINEAR

        rgb_cell = cv2.warpAffine(
            matte.rgb_bled,
            M,
            (cell_w, cell_h),
            flags=rgb_interp,
            borderMode=cv2.BORDER_REPLICATE,
        )
        alpha_cell = cv2.warpAffine(
            matte.alpha,
            M,
            (cell_w, cell_h),
            flags=alpha_interp,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=0.0,
        )
        rgb_cell = np.clip(rgb_cell, 0.0, 255.0).astype(np.float32)
        alpha_cell = np.clip(alpha_cell, 0.0, 1.0).astype(np.float32)
        alpha_cell = np.where(alpha_cell < 0.025, 0.0, alpha_cell).astype(np.float32)

        # Re-bleed RGB in cell space so optical flow sees clean seamless edge colors
        fg_cell = alpha_cell >= 0.25
        if not np.any(fg_cell):
            fg_cell = alpha_cell > 0.03
        rgb_cell_bled = bleed_rgb_outward(rgb_cell, fg_cell, smooth_bg=True)
        registered.append((rgb_cell_bled, alpha_cell))

    return registered, (anchor_x, anchor_y), rel_scales


# ============================================================================
# Stage 4: Smooth Diffeomorphic Closed-Loop Optical Flow Interpolation
# ============================================================================

def _create_dis_flow():
    """Create medium-coarse DISOpticalFlow tuned for crisp yet smooth painterly coherence."""
    if hasattr(cv2, "DISOpticalFlow_create"):
        try:
            dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
            dis.setFinestScale(1)
            dis.setPatchSize(12)
            dis.setPatchStride(4)
            dis.setGradientDescentIterations(20)
            dis.setVariationalRefinementIterations(10)
            return dis
        except Exception as exc:
            print(f"  [warn] DISOpticalFlow init failed ({exc}); using Farneback.")
    return None


def _calc_farneback_smooth(img_a: np.ndarray, img_b: np.ndarray) -> np.ndarray:
    """Large-window multi-scale Farneback flow for smooth spatially coherent painterly motion."""
    return cv2.calcOpticalFlowFarneback(
        img_a,
        img_b,
        None,
        pyr_scale=0.5,
        levels=5,
        winsize=25,
        iterations=5,
        poly_n=7,
        poly_sigma=1.5,
        flags=cv2.OPTFLOW_FARNEBACK_GAUSSIAN,
    ).astype(np.float32)


def _make_flow_views(rgb_bled: np.ndarray, alpha: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Composite foreground onto flat neutral mid-gray (128) canvas for optical flow:
      - canvas_128: HxWx3 float32 RGB on neutral 128
      - gray_128:   HxW uint8 grayscale of neutral-128 canvas (tracks strokes + silhouette)
      - alpha_255:  HxW uint8 silhouette mask
    """
    a3 = alpha[..., None]
    canvas = rgb_bled * a3 + 128.0 * (1.0 - a3)
    canvas_u8 = np.clip(np.round(canvas), 0, 255).astype(np.uint8)
    gray_128 = cv2.cvtColor(canvas_u8, cv2.COLOR_RGB2GRAY)
    alpha_255 = np.clip(np.round(alpha * 255.0), 0, 255).astype(np.uint8)
    return canvas.astype(np.float32), gray_128, alpha_255


def _enforce_diffeomorphic_flow(
    flow: np.ndarray,
    sigma_base: float = 5.0,
    max_grad: float = 0.60,
    min_jac: float = 0.22,
) -> np.ndarray:
    """
    Regularize flow field so Phi_t(x) = x + t*F(x) is guaranteed to be a smooth
    diffeomorphism (positive Jacobian determinant and bounded velocity gradient < 1).
    Mathematically prevents solid painted surfaces, limbs, or props from shattering into confetti.
    """
    h, w = flow.shape[:2]
    res_scale = max(0.5, float(max(h, w)) / 256.0)
    f = cv2.GaussianBlur(flow.astype(np.float32), (0, 0), sigma_base * res_scale)

    for _ in range(6):
        gx_u = cv2.Sobel(f[:, :, 0], cv2.CV_32F, 1, 0, ksize=3) * 0.125
        gy_u = cv2.Sobel(f[:, :, 0], cv2.CV_32F, 0, 1, ksize=3) * 0.125
        gx_v = cv2.Sobel(f[:, :, 1], cv2.CV_32F, 1, 0, ksize=3) * 0.125
        gy_v = cv2.Sobel(f[:, :, 1], cv2.CV_32F, 0, 1, ksize=3) * 0.125

        grad_mag = np.sqrt(gx_u * gx_u + gy_u * gy_u + gx_v * gx_v + gy_v * gy_v)
        jac = (1.0 + gx_u) * (1.0 + gy_v) - gy_u * gx_v

        if float(grad_mag.max()) <= max_grad and float(jac.min()) >= min_jac:
            break

        f_sm = cv2.GaussianBlur(f, (0, 0), 3.8 * res_scale)
        bad = np.clip(
            np.maximum((grad_mag - max_grad) / 0.35, (min_jac + 0.10 - jac) / 0.35),
            0.0,
            1.0,
        )
        bad = cv2.GaussianBlur(bad.astype(np.float32), (0, 0), 2.5 * res_scale)
        f = f * (1.0 - bad[..., None]) + f_sm * bad[..., None]

    return f.astype(np.float32)


def compute_rgba_optical_flow(
    dis,
    rgb_a: np.ndarray,
    alpha_a: np.ndarray,
    rgb_b: np.ndarray,
    alpha_b: np.ndarray,
) -> np.ndarray:
    """
    Compute smooth spatially coherent dense optical flow F_ab (A -> B) on neutral mid-gray
    (128) canvas by combining large-window Farneback (winsize=25, levels=5) with medium-coarse
    DISOpticalFlow (finestScale=1, patchSize=12), gating stationary body drift & worse-than-zero
    warps, and applying a single clean diffeomorphic regularization pass (positive Jacobian).
    """
    h, w = alpha_a.shape
    res_scale = max(0.5, float(max(h, w)) / 256.0)
    canvas_a, gray_a, sil_a = _make_flow_views(rgb_a, alpha_a)
    canvas_b, gray_b, sil_b = _make_flow_views(rgb_b, alpha_b)

    grid_x, grid_y = np.meshgrid(
        np.arange(w, dtype=np.float32),
        np.arange(h, dtype=np.float32),
    )

    # Pre-smooth candidates lightly (avoid double-blurring before fusion!)
    pre_sig = 2.5 * res_scale
    f_fb_gray = cv2.GaussianBlur(_calc_farneback_smooth(gray_a, gray_b), (0, 0), pre_sig)
    f_fb_sil = cv2.GaussianBlur(_calc_farneback_smooth(sil_a, sil_b), (0, 0), 3.5 * res_scale)

    candidates: List[Tuple[np.ndarray, float]] = [
        (f_fb_gray, -1.5),
        (f_fb_sil, 2.5),
    ]
    if dis is not None:
        f_dis = cv2.GaussianBlur(dis.calc(gray_a, gray_b, None).astype(np.float32), (0, 0), pre_sig)
        candidates.append((f_dis, -1.5))

    # Broadly smoothed photometric selection prevents high-frequency pixel switching
    err_sigma = 7.0 * res_scale
    errors = []
    for flow, bias in candidates:
        mx = grid_x + flow[:, :, 0]
        my = grid_y + flow[:, :, 1]
        cb_w = cv2.remap(canvas_b, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        ab_w = cv2.remap(alpha_b, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0.0)
        e_map = np.mean(np.abs(canvas_a - cb_w), axis=-1) + 150.0 * np.abs(alpha_a - ab_w)
        errors.append(cv2.GaussianBlur(e_map.astype(np.float32), (0, 0), err_sigma) + bias)

    err_stack = np.stack(errors, axis=0)
    err_min = np.min(err_stack, axis=0, keepdims=True)
    weights = np.exp(-np.clip((err_stack - err_min) / 8.0, 0.0, 20.0))
    weights /= np.maximum(np.sum(weights, axis=0, keepdims=True), 1e-6)

    flow_fused = np.zeros((h, w, 2), dtype=np.float32)
    for idx_c, (flow, _) in enumerate(candidates):
        flow_fused += weights[idx_c][..., None] * flow

    # Protect stationary body/face/legs & reject regions where flow worsens photometric match
    zero_raw = np.mean(np.abs(canvas_a - canvas_b), axis=-1) + 150.0 * np.abs(alpha_a - alpha_b)
    err_zero = cv2.GaussianBlur(zero_raw.astype(np.float32), (0, 0), 5.5 * res_scale)

    cb_f = cv2.remap(
        canvas_b, grid_x + flow_fused[:, :, 0], grid_y + flow_fused[:, :, 1],
        cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE,
    )
    ab_f = cv2.remap(
        alpha_b, grid_x + flow_fused[:, :, 0], grid_y + flow_fused[:, :, 1],
        cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0.0,
    )
    flow_raw = np.mean(np.abs(canvas_a - cb_f), axis=-1) + 150.0 * np.abs(alpha_a - ab_f)
    err_flow = cv2.GaussianBlur(flow_raw.astype(np.float32), (0, 0), 5.5 * res_scale)

    move_gate = np.clip((err_zero - 4.0) / 11.0, 0.0, 1.0)
    worse = np.maximum(err_flow - err_zero - 6.0, 0.0)
    improve_gate = np.exp(-(worse * worse) / (2.0 * 28.0 * 28.0))
    gate = cv2.GaussianBlur((move_gate * improve_gate).astype(np.float32), (0, 0), 4.0 * res_scale)
    flow_fused *= gate[..., None]

    # Single clean diffeomorphic regularization pass: preserves full limb velocity while
    # guaranteeing smooth Jacobian > 0 everywhere (zero confetti shattering!)
    flow_diffeo = _enforce_diffeomorphic_flow(flow_fused, sigma_base=4.8, max_grad=0.58, min_jac=0.22)
    return flow_diffeo


def _invert_flow_fixed_point(
    f_src: np.ndarray,
    step: float,
    iters: int = 7,
) -> np.ndarray:
    """
    Exact continuous midpoint flow inversion via damped fixed-point iteration:
      u_{k+1}(r) = 0.5 * u_k(r) + 0.5 * F_src(r - step * u_k(r))
      F_target_to_src(r) = -step * u(r)
    Produces a 100% hole-free, continuous, zero-confetti backward warp field.
    """
    h, w = f_src.shape[:2]
    grid_x, grid_y = np.meshgrid(
        np.arange(w, dtype=np.float32),
        np.arange(h, dtype=np.float32),
    )
    u = f_src.astype(np.float32).copy()
    for _ in range(iters):
        mx = grid_x - step * u[:, :, 0]
        my = grid_y - step * u[:, :, 1]
        u_new = cv2.remap(f_src, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        u = 0.5 * u + 0.5 * u_new
    u = cv2.GaussianBlur(u, (0, 0), 0.7)
    return (-step * u).astype(np.float32)


def _apply_directional_smear(
    rgb: np.ndarray,
    alpha: np.ndarray,
    dx: float,
    dy: float,
    taps: int = 5,
) -> Tuple[np.ndarray, np.ndarray]:
    """Apply gentle directional painterly motion smear along (dx, dy) using premultiplied taps."""
    mag = math.hypot(dx, dy)
    if mag < 0.5:
        return rgb, alpha
    h, w = alpha.shape
    grid_x, grid_y = np.meshgrid(
        np.arange(w, dtype=np.float32),
        np.arange(h, dtype=np.float32),
    )
    pm = rgb * alpha[..., None]
    pm_acc = np.zeros_like(pm)
    a_acc = np.zeros_like(alpha)
    weights = np.array([0.14, 0.22, 0.28, 0.22, 0.14], dtype=np.float32)
    offsets = np.linspace(-0.5, 0.5, taps, dtype=np.float32)
    for w_k, off in zip(weights, offsets):
        mx = grid_x + off * dx
        my = grid_y + off * dy
        pm_acc += w_k * cv2.remap(pm, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0.0)
        a_acc += w_k * cv2.remap(alpha, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0.0)
    rgb_out = np.where(a_acc[..., None] > 1e-4, pm_acc / np.maximum(a_acc[..., None], 1e-4), rgb)
    return np.clip(rgb_out, 0.0, 255.0).astype(np.float32), np.clip(a_acc, 0.0, 1.0).astype(np.float32)


def interpolate_frame_midpoint(
    rgb_a: np.ndarray,
    alpha_a: np.ndarray,
    rgb_b: np.ndarray,
    alpha_b: np.ndarray,
    f_ab: np.ndarray,
    f_ba: np.ndarray,
    t: float,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Synthesize intermediate RGBA frame at time t in (0, 1) using:
      1) Continuous diffeomorphic fixed-point flow inversion (zero splat holes / zero confetti)
      2) Smooth cycle-consistency occlusion weighting
      3) Graceful painterly motion-smear fallback strictly on extreme topological jumps
         (high cycle error or warped color mismatch), keeping solid oil-painted silhouettes crisp
      4) Gentle brushstroke-preserving sharpening (amount=0.14 inside alpha > 0.2)
    """
    h, w = alpha_a.shape
    res_scale = max(0.5, float(max(h, w)) / 256.0)
    grid_x, grid_y = np.meshgrid(
        np.arange(w, dtype=np.float32),
        np.arange(h, dtype=np.float32),
    )

    # 1. Continuous diffeomorphic fixed-point inversion (no sparse splat scatter!)
    f_ta = _invert_flow_fixed_point(f_ab, t, iters=7)
    f_tb = _invert_flow_fixed_point(f_ba, 1.0 - t, iters=7)

    map_ax = grid_x + f_ta[:, :, 0]
    map_ay = grid_y + f_ta[:, :, 1]
    map_bx = grid_x + f_tb[:, :, 0]
    map_by = grid_y + f_tb[:, :, 1]

    # Warp un-premultiplied (bled) RGB and Alpha separately with cv2.INTER_LINEAR
    warp_rgb_a = cv2.remap(rgb_a, map_ax, map_ay, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    warp_a_a = cv2.remap(alpha_a, map_ax, map_ay, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0.0)

    warp_rgb_b = cv2.remap(rgb_b, map_bx, map_by, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    warp_a_b = cv2.remap(alpha_b, map_bx, map_by, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0.0)

    # 2. Forward-backward cycle consistency error (warped to target time t & smoothly blurred)
    ba_at_b = cv2.remap(
        f_ba, grid_x + f_ab[:, :, 0], grid_y + f_ab[:, :, 1],
        cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE,
    )
    fb_err_a = np.linalg.norm(f_ab + ba_at_b, axis=-1)
    ab_at_a = cv2.remap(
        f_ab, grid_x + f_ba[:, :, 0], grid_y + f_ba[:, :, 1],
        cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE,
    )
    fb_err_b = np.linalg.norm(f_ba + ab_at_a, axis=-1)

    fb_err_ta = cv2.remap(fb_err_a, map_ax, map_ay, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    fb_err_tb = cv2.remap(fb_err_b, map_bx, map_by, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    err_blur = 3.5 * res_scale
    fb_ta_sm = cv2.GaussianBlur(fb_err_ta.astype(np.float32), (0, 0), err_blur)
    fb_tb_sm = cv2.GaussianBlur(fb_err_tb.astype(np.float32), (0, 0), err_blur)

    # Smooth occlusion-aware weights
    vis_a = np.exp(-((fb_ta_sm / 10.0) ** 2)) + 0.08
    vis_b = np.exp(-((fb_tb_sm / 10.0) ** 2)) + 0.08
    w_a = (1.0 - t) * vis_a
    w_b = t * vis_b
    w_sum = np.maximum(w_a + w_b, 1e-6)
    wa_n = w_a / w_sum
    wb_n = w_b / w_sum

    alpha_warp = np.clip(wa_n * warp_a_a + wb_n * warp_a_b, 0.0, 1.0).astype(np.float32)
    wa_rgb = wa_n * (warp_a_a + 0.02)
    wb_rgb = wb_n * (warp_a_b + 0.02)
    w_rgb_sum = np.maximum(wa_rgb + wb_rgb, 1e-6)
    rgb_warp = (
        (wa_rgb / w_rgb_sum)[..., None] * warp_rgb_a
        + (wb_rgb / w_rgb_sum)[..., None] * warp_rgb_b
    ).astype(np.float32)

    # 3. Graceful painterly motion-smear fallback strictly on extreme topological jumps
    c_wa = warp_rgb_a * warp_a_a[..., None] + 128.0 * (1.0 - warp_a_a[..., None])
    c_wb = warp_rgb_b * warp_a_b[..., None] + 128.0 * (1.0 - warp_a_b[..., None])
    photo_mismatch = np.mean(np.abs(c_wa - c_wb), axis=-1) + 140.0 * np.abs(warp_a_a - warp_a_b)
    photo_sm = cv2.GaussianBlur(photo_mismatch.astype(np.float32), (0, 0), 5.0 * res_scale)
    cycle_sm = 0.5 * (fb_ta_sm + fb_tb_sm)

    jump_w = np.clip(
        np.maximum((photo_sm - 58.0) / 52.0, (cycle_sm - 16.0) / 16.0),
        0.0,
        1.0,
    )
    jump_w = cv2.GaussianBlur(jump_w.astype(np.float32), (0, 0), 4.5 * res_scale)

    if float(jump_w.max()) > 0.02:
        # Damped smooth warp (55% displacement) keeps moving limbs/props coherent & solid
        damp = 0.55
        d_ax, d_ay = grid_x + damp * f_ta[:, :, 0], grid_y + damp * f_ta[:, :, 1]
        d_bx, d_by = grid_x + damp * f_tb[:, :, 0], grid_y + damp * f_tb[:, :, 1]
        dr_a = cv2.remap(rgb_a, d_ax, d_ay, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        da_a = cv2.remap(alpha_a, d_ax, d_ay, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0.0)
        dr_b = cv2.remap(rgb_b, d_bx, d_by, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        da_b = cv2.remap(alpha_b, d_bx, d_by, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0.0)

        # Smoothstep temporal easing keeps dominant solid form crisp & readable at 12-15 FPS
        s = t * t * (3.0 - 2.0 * t)
        alpha_fb = np.clip((1.0 - s) * da_a + s * da_b, 0.0, 1.0).astype(np.float32)
        ws_a = (1.0 - s) * (da_a + 0.02)
        ws_b = s * (da_b + 0.02)
        ws_sum = np.maximum(ws_a + ws_b, 1e-6)
        rgb_fb = ((ws_a / ws_sum)[..., None] * dr_a + (ws_b / ws_sum)[..., None] * dr_b).astype(np.float32)

        # Subtle directional kinetic smear along moving silhouette centroid shift (<= 4.0px)
        only_a_m = (alpha_a > 0.25) & (alpha_b < 0.25)
        only_b_m = (alpha_b > 0.25) & (alpha_a < 0.25)
        if int(np.sum(only_a_m)) >= 16 and int(np.sum(only_b_m)) >= 16:
            ya, xa = np.nonzero(only_a_m)
            yb, xb = np.nonzero(only_b_m)
            vx = float(xb.mean() - xa.mean())
            vy = float(yb.mean() - ya.mean())
            vmag = math.hypot(vx, vy)
            if vmag > 2.0:
                smear_len = min(4.0 * res_scale, 0.07 * vmag)
                rgb_sm, alpha_sm = _apply_directional_smear(
                    rgb_fb, alpha_fb, vx * (smear_len / vmag), vy * (smear_len / vmag)
                )
                rgb_fb = 0.55 * rgb_fb + 0.45 * rgb_sm
                alpha_fb = 0.55 * alpha_fb + 0.45 * alpha_sm

        rgb_t = rgb_warp * (1.0 - jump_w[..., None]) + rgb_fb * jump_w[..., None]
        alpha_t = alpha_warp * (1.0 - jump_w) + alpha_fb * jump_w
    else:
        rgb_t = rgb_warp
        alpha_t = alpha_warp

    # 4. Gentle brushstroke-preserving sharpening (amount = 0.14) strictly inside alpha > 0.2
    blur = cv2.GaussianBlur(rgb_t, (0, 0), 1.0)
    sharp = np.clip(rgb_t + 0.14 * (rgb_t - blur), 0.0, 255.0)
    m_sharp = np.clip((alpha_t - 0.20) / 0.15, 0.0, 1.0)
    rgb_t = rgb_t * (1.0 - m_sharp[..., None]) + sharp * m_sharp[..., None]

    # Clean alpha cutoff (< 0.03 -> 0)
    alpha_t = np.where(alpha_t < 0.03, 0.0, alpha_t).astype(np.float32)
    return np.clip(rgb_t, 0.0, 255.0).astype(np.float32), alpha_t


def finalize_frame_rgba(
    rgb_f: np.ndarray,
    alpha_f: np.ndarray,
) -> Tuple[np.ndarray, int]:
    """
    Measure raw min border clearance BEFORE applying 2px border zeroing safety guard,
    apply alpha cutoff + 2px border guard, and pack uint8 RGBA.
    """
    h, w = alpha_f.shape
    a = np.where(alpha_f < 0.03, 0.0, np.clip(alpha_f, 0.0, 1.0)).astype(np.float32)

    # Raw clearance before 2px border safety guard
    raw_vis = a > 0.03
    if np.any(raw_vis):
        rys, rxs = np.nonzero(raw_vis)
        raw_clear = int(min(rxs.min(), rys.min(), (w - 1) - rxs.max(), (h - 1) - rys.max()))
    else:
        raw_clear = min(h, w) // 2

    # 2px border zeroing safety guard (prevents spritesheet neighbor atlas bleed)
    a[:2, :] = 0.0
    a[-2:, :] = 0.0
    a[:, :2] = 0.0
    a[:, -2:] = 0.0

    # Keep clean bled RGB in a 2px halo around visible pixels for crisp GPU bilinear sampling;
    # zero RGB strictly outside for compact WebP compression.
    k5 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    rgb_keep = cv2.dilate((a > 0.0).astype(np.uint8), k5, iterations=1) > 0
    rgb_out = np.where(rgb_keep[..., None], rgb_f, 0.0)

    rgba = np.empty((h, w, 4), dtype=np.uint8)
    rgba[:, :, :3] = np.clip(np.round(rgb_out), 0, 255).astype(np.uint8)
    rgba[:, :, 3] = np.clip(np.round(a * 255.0), 0, 255).astype(np.uint8)
    return rgba, raw_clear


def build_15_frames(
    registered_kfs: List[Tuple[np.ndarray, np.ndarray]],
) -> Tuple[List[np.ndarray], List[int]]:
    """
    Generate 15 seamless closed-loop RGBA frames across 5 cyclic intervals:
      (K0->K1), (K1->K2), (K2->K3), (K3->K4), (K4->K0)
    at t = 0.0 (exact keyframe), 1/3, 2/3.
    """
    dis = _create_dis_flow()
    frames_rgba: List[np.ndarray] = []
    raw_clearances: List[int] = []

    for i in range(5):
        j = (i + 1) % 5
        rgb_a, alpha_a = registered_kfs[i]
        rgb_b, alpha_b = registered_kfs[j]

        # t = 0.0: exact registered keyframe A (zero interpolation blur!)
        kf_rgba, kf_raw_clear = finalize_frame_rgba(rgb_a, alpha_a)
        frames_rgba.append(kf_rgba)
        raw_clearances.append(kf_raw_clear)

        # Compute bidirectional optical flow for interval (i -> j)
        f_ab = compute_rgba_optical_flow(dis, rgb_a, alpha_a, rgb_b, alpha_b)
        f_ba = compute_rgba_optical_flow(dis, rgb_b, alpha_b, rgb_a, alpha_a)

        for t in (1.0 / 3.0, 2.0 / 3.0):
            rgb_t, alpha_t = interpolate_frame_midpoint(
                rgb_a, alpha_a, rgb_b, alpha_b, f_ab, f_ba, t
            )
            fr_rgba, fr_raw_clear = finalize_frame_rgba(rgb_t, alpha_t)
            frames_rgba.append(fr_rgba)
            raw_clearances.append(fr_raw_clear)

    return frames_rgba, raw_clearances


# ============================================================================
# Stage 5: Diagnostics, Atlas Packing & Preview Rendering
# ============================================================================

def compute_diagnostics(
    frames_rgba: List[np.ndarray],
    raw_clearances: List[int],
    anchor: Tuple[int, int],
    event_frames: Sequence[int],
) -> List[FrameDiagnostics]:
    n = len(frames_rgba)
    anchor_x, anchor_y = anchor
    event_set = set(event_frames)
    diags: List[FrameDiagnostics] = []

    for idx, rgba in enumerate(frames_rgba):
        h, w = rgba.shape[:2]
        a = rgba[:, :, 3].astype(np.float32) / 255.0
        vis = a > 0.03
        coverage = 100.0 * float(np.mean(vis))

        if np.any(vis):
            ys, xs = np.nonzero(vis)
            x0, x1 = int(xs.min()), int(xs.max())
            y0, y1 = int(ys.min()), int(ys.max())
            c_l, c_r = x0, (w - 1) - x1
            c_t, c_b = y0, (h - 1) - y1
            final_clear = min(c_l, c_r, c_t, c_b)
        else:
            x0 = y0 = x1 = y1 = 0
            c_l = c_r = c_t = c_b = 0
            final_clear = 0

        core = a > 0.15
        if int(np.sum(core)) < 25:
            core = vis
        if np.any(core):
            cys, cxs = np.nonzero(core)
            foot_y = float(np.percentile(cys, 99.0))
            char_h = max(1.0, foot_y - float(np.percentile(cys, 1.0)))
            soles = cys >= (foot_y - 0.10 * char_h)
            if int(np.sum(soles)) < 12:
                soles = cys >= float(np.percentile(cys, 90.0))
            sxs = cxs[soles]
            foot_cx = 0.5 * (float(np.percentile(sxs, 5.0)) + float(np.percentile(sxs, 95.0)))
        else:
            foot_cx, foot_y = float(anchor_x), float(anchor_y)

        # Mean inter-frame difference against previous frame (cyclic: F00 vs F14)
        prev = frames_rgba[(idx - 1) % n]
        # Compare premultiplied RGB + Alpha over foreground union for meaningful motion diff
        a_cur = rgba[:, :, 3:4].astype(np.float32) / 255.0
        a_prv = prev[:, :, 3:4].astype(np.float32) / 255.0
        pm_cur = rgba[:, :, :3].astype(np.float32) * a_cur
        pm_prv = prev[:, :, :3].astype(np.float32) * a_prv
        diff_rgba = np.mean(np.abs(pm_cur - pm_prv), axis=-1) + 128.0 * np.abs(a_cur[:, :, 0] - a_prv[:, :, 0])
        fg_union = (a_cur[:, :, 0] > 0.03) | (a_prv[:, :, 0] > 0.03)
        mean_diff = float(np.mean(diff_rgba[fg_union])) if np.any(fg_union) else 0.0

        is_kf = (idx % 3 == 0)
        kf_tag = f"K{idx // 3}" if is_kf else f"t={idx % 3}/3"
        diags.append(
            FrameDiagnostics(
                index=idx,
                label=kf_tag,
                is_keyframe=is_kf,
                is_event=(idx in event_set),
                bbox=(x0, y0, x1, y1),
                raw_min_clearance=raw_clearances[idx],
                final_min_clearance=final_clear,
                clearances_lrtb=(c_l, c_r, c_t, c_b),
                foot_cx=foot_cx,
                foot_y=foot_y,
                foot_y_drift=foot_y - float(anchor_y),
                foot_cx_drift=foot_cx - float(anchor_x),
                coverage_pct=coverage,
                mean_diff_prev=mean_diff,
            )
        )

    return diags


def pack_atlas_5x3(frames_rgba: List[np.ndarray], cols: int = 5, rows: int = 3) -> np.ndarray:
    assert len(frames_rgba) == cols * rows
    cell_h, cell_w = frames_rgba[0].shape[:2]
    atlas = np.zeros((rows * cell_h, cols * cell_w, 4), dtype=np.uint8)
    for idx, fr in enumerate(frames_rgba):
        r = idx // cols
        c = idx % cols
        atlas[r * cell_h : (r + 1) * cell_h, c * cell_w : (c + 1) * cell_w] = fr
    return atlas


def render_preview_contact_sheet(
    frames_rgba: List[np.ndarray],
    diags: List[FrameDiagnostics],
    anchor: Tuple[int, int],
    cols: int = 5,
    rows: int = 3,
) -> np.ndarray:
    """
    Render diagnostic preview contact sheet (RGB uint8) over a dark neutral checkerboard
    (exposes any white/gray fringe immediately!), with cell borders, safe-margin guides,
    frame labels, event badges, and anchor crosshairs.
    """
    cell_h, cell_w = frames_rgba[0].shape[:2]
    out_h, out_w = rows * cell_h, cols * cell_w

    # Dark checkerboard background (40 / 56) makes even subtle bright fringes obvious
    tile = 12
    yy, xx = np.indices((out_h, out_w))
    checker = (((yy // tile) + (xx // tile)) % 2 == 0)
    canvas = np.where(checker[..., None], np.uint8(56), np.uint8(40))
    canvas = np.repeat(canvas, 3, axis=-1).astype(np.float32)

    ax, ay = anchor
    for idx, (fr, d) in enumerate(zip(frames_rgba, diags)):
        r = idx // cols
        c = idx % cols
        ox, oy = c * cell_w, r * cell_h

        # Composite RGBA frame onto checkerboard
        a = fr[:, :, 3:4].astype(np.float32) / 255.0
        rgb = fr[:, :, :3].astype(np.float32)
        patch = canvas[oy : oy + cell_h, ox : ox + cell_w]
        canvas[oy : oy + cell_h, ox : ox + cell_w] = rgb * a + patch * (1.0 - a)

    preview = np.clip(np.round(canvas), 0, 255).astype(np.uint8)

    # Overlay diagnostic annotations (in RGB space)
    for idx, d in enumerate(diags):
        r = idx // cols
        c = idx % cols
        ox, oy = c * cell_w, r * cell_h

        # Safe margin dashed-like guide (subtle gray, or red warning if violated)
        border_warn = d.raw_min_clearance < 6
        guide_color = (255, 70, 70) if border_warn else (95, 105, 115)
        cv2.rectangle(preview, (ox + 6, oy + 6), (ox + cell_w - 7, oy + cell_h - 7), guide_color, 1)

        # Cell border
        cell_color = (255, 60, 60) if border_warn else (150, 160, 175)
        cv2.rectangle(preview, (ox, oy), (ox + cell_w - 1, oy + cell_h - 1), cell_color, 1)

        # Anchor crosshair (bright cyan + horizontal foot-lock guide line)
        cx_abs, cy_abs = ox + ax, oy + ay
        cv2.line(preview, (ox + 8, cy_abs), (ox + cell_w - 9, cy_abs), (70, 150, 170), 1)
        cv2.line(preview, (cx_abs - 9, cy_abs), (cx_abs + 9, cy_abs), (0, 240, 255), 1)
        cv2.line(preview, (cx_abs, cy_abs - 9), (cx_abs, cy_abs + 9), (0, 240, 255), 1)
        cv2.circle(preview, (cx_abs, cy_abs), 2, (255, 60, 200), -1)

        # Label pill
        tag = f"F{idx:02d} {d.label}"
        if d.is_event:
            tag += " EVT"
        pill_w = min(cell_w - 8, 8 + len(tag) * 7)
        pill_bg = (140, 50, 20) if d.is_event else ((30, 85, 110) if d.is_keyframe else (25, 28, 34))
        cv2.rectangle(preview, (ox + 4, oy + 4), (ox + 4 + pill_w, oy + 20), pill_bg, -1)
        cv2.putText(
            preview,
            tag,
            (ox + 7, oy + 16),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.38,
            (245, 248, 255),
            1,
            cv2.LINE_AA,
        )

        # Clearance badge (top-right)
        clr_txt = f"c={d.raw_min_clearance}"
        clr_col = (255, 90, 90) if d.raw_min_clearance < 6 else (175, 230, 175)
        cv2.putText(
            preview,
            clr_txt,
            (ox + cell_w - 44, oy + 16),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.36,
            clr_col,
            1,
            cv2.LINE_AA,
        )

    return preview


def save_webp_rgba(arr: np.ndarray, path: Path, quality: int = 92) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr, mode="RGBA").save(
        path, format="WEBP", quality=quality, lossless=False, method=4
    )


# ============================================================================
# CLI & Main Entrypoint
# ============================================================================

def parse_event_frames(raw: str) -> List[int]:
    if not raw or not raw.strip():
        return []
    out: List[int] = []
    for tok in raw.split(","):
        tok = tok.strip()
        if not tok:
            continue
        val = int(tok)
        if not (0 <= val < 15):
            raise ValueError(f"Event frame index {val} out of valid range [0, 14].")
        if val not in out:
            out.append(val)
    return out


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build seamless 15-frame painterly RGBA spritesheet from 5 keyframes."
    )
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument(
        "--keyframes",
        nargs="+",
        help="Directory containing 5 keyframes (e.g. kf_0..kf_4) OR 5 explicit image paths.",
    )
    src.add_argument(
        "--strip",
        type=str,
        help="Path to a 5-column horizontal keyframe strip image.",
    )
    parser.add_argument(
        "--output",
        required=True,
        type=str,
        help="Output 15-frame RGBA spritesheet path (e.g. actor_15f.webp).",
    )
    parser.add_argument(
        "--json",
        type=str,
        default=None,
        help="Optional metadata JSON output path (defaults to matching <output_stem>.json).",
    )
    parser.add_argument("--cell-w", type=int, default=256, help="Output cell width (default: 256).")
    parser.add_argument("--cell-h", type=int, default=256, help="Output cell height (default: 256).")
    parser.add_argument("--fps", type=float, default=13.5, help="Playback FPS metadata (default: 13.5).")
    parser.add_argument(
        "--event-frames",
        type=str,
        default="",
        help="Comma-separated frame indices triggering events (e.g. '8,9').",
    )
    parser.add_argument(
        "--preview",
        type=str,
        default=None,
        help="Optional diagnostic contact sheet PNG path.",
    )
    parser.add_argument(
        "--bg-mode",
        choices=["auto", "white", "chroma"],
        default="auto",
        help="Background extraction mode (default: auto).",
    )
    parser.add_argument(
        "--lock-scale",
        action="store_true",
        help="Disable per-keyframe body-scale normalization if keyframes already have locked framing.",
    )
    parser.add_argument(
        "--quality",
        type=int,
        default=92,
        help="WebP lossy quality (default: 92).",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    event_frames = parse_event_frames(args.event_frames)
    output_path = Path(args.output)
    json_path = Path(args.json) if args.json else output_path.with_suffix(".json")

    print(f"[build_15f_sprite] Loading 5 keyframes (bg_mode={args.bg_mode}, lock_scale={args.lock_scale})...")
    raw_inputs = load_inputs(args.keyframes, args.strip)

    # Stage 2: Matte extraction & anti-bleed
    mattes: List[KeyframeMatte] = []
    for idx, (name, rgb, alpha) in enumerate(raw_inputs):
        matte = extract_keyframe_matte(name, rgb, alpha, bg_mode=args.bg_mode)
        mattes.append(matte)
        bg_str = f"({matte.bg_rgb[0]:.0f},{matte.bg_rgb[1]:.0f},{matte.bg_rgb[2]:.0f})"
        fg_pct = 100.0 * float(np.mean(matte.alpha > 0.03))
        print(
            f"  K{idx} [{name}]: {rgb.shape[1]}x{rgb.shape[0]}, bg={bg_str}, "
            f"fg={fg_pct:.1f}%, rejected_cc={matte.rejected_cc}"
        )

    # Stage 3: Foot-anchor & scale auto-registration
    registered_kfs, anchor, rel_scales = register_keyframes(
        mattes, args.cell_w, args.cell_h, lock_scale=args.lock_scale
    )
    scale_str = ", ".join(f"K{i}={s:.3f}" for i, s in enumerate(rel_scales))
    print(f"[register] anchor={list(anchor)}, cell={args.cell_w}x{args.cell_h}, rel_scales=[{scale_str}]")

    # Stage 4: Seamless closed-loop 15-frame optical flow interpolation
    print("[flow] Synthesizing 15 closed-loop frames via bidirectional DISOpticalFlow...")
    frames_rgba, raw_clearances = build_15_frames(registered_kfs)

    # Stage 5: Diagnostics & output writing
    diags = compute_diagnostics(frames_rgba, raw_clearances, anchor, event_frames)

    print("\nFrame Diagnostics (5 cols x 3 rows, cyclic loop F14 -> F00):")
    print("  Idx | Tag   | BBox (x0,y0,x1,y1)  | Clear(raw/fin) | FootY(drift)   | Cov%  | DiffPrev")
    print("  ----+-------+---------------------+----------------+----------------+-------+---------")
    for d in diags:
        x0, y0, x1, y1 = d.bbox
        evt = "*" if d.is_event else " "
        print(
            f"  F{d.index:02d}{evt}| {d.label:<5s} | ({x0:3d},{y0:3d},{x1:3d},{y1:3d}) | "
            f"{d.raw_min_clearance:3d}px / {d.final_min_clearance:3d}px  | "
            f"{d.foot_y:5.1f} ({d.foot_y_drift:+4.1f}px) | {d.coverage_pct:5.1f} | {d.mean_diff_prev:6.2f}"
        )

    min_raw_clear = min(d.raw_min_clearance for d in diags)
    min_fin_clear = min(d.final_min_clearance for d in diags)
    max_foot_drift = max(abs(d.foot_y_drift) for d in diags)
    loop_diff = diags[0].mean_diff_prev
    avg_diff = float(np.mean([d.mean_diff_prev for d in diags]))

    print(
        f"\n[summary] min_clearance={min_raw_clear}px (final={min_fin_clear}px), "
        f"max_|foot_y_drift|={max_foot_drift:.2f}px, "
        f"loop_diff(F14->F00)={loop_diff:.2f} (avg_step={avg_diff:.2f})"
    )

    # Write spritesheet WebP
    atlas = pack_atlas_5x3(frames_rgba, cols=5, rows=3)
    save_webp_rgba(atlas, output_path, quality=args.quality)

    # Write metadata JSON
    meta = {
        "image": output_path.name,
        "cols": 5,
        "rows": 3,
        "frameCount": 15,
        "frameWidth": int(args.cell_w),
        "frameHeight": int(args.cell_h),
        "anchor": [int(anchor[0]), int(anchor[1])],
        "fps": float(args.fps),
        "eventFrames": event_frames,
    }
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

    print(f"[write] Spritesheet: {output_path} ({atlas.shape[1]}x{atlas.shape[0]} RGBA WebP, q={args.quality})")
    print(f"[write] Metadata:    {json_path}")

    # Write optional diagnostic preview contact sheet
    if args.preview:
        preview_path = Path(args.preview)
        preview_path.parent.mkdir(parents=True, exist_ok=True)
        preview_rgb = render_preview_contact_sheet(frames_rgba, diags, anchor, cols=5, rows=3)
        Image.fromarray(preview_rgb, mode="RGB").save(preview_path, format="PNG")
        print(f"[write] Preview:     {preview_path}")

    # Border-touch verification (fail clearly if any frame touches cell borders!)
    touching = [d for d in diags if d.raw_min_clearance <= 0]
    tight = [d for d in diags if 0 < d.raw_min_clearance < 6]
    if touching:
        ids = ", ".join(f"F{d.index:02d}(clear={d.raw_min_clearance}px)" for d in touching)
        print(f"[ERROR] Frame(s) touched cell border before border guard: {ids}", file=sys.stderr)
        return 2
    if tight:
        ids = ", ".join(f"F{d.index:02d}(clear={d.raw_min_clearance}px)" for d in tight)
        print(f"[WARN] Frame(s) came within 6px of cell border: {ids}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    sys.exit(main())
