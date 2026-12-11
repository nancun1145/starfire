#!/usr/bin/env python3
"""
NB3 Oil-Painted 2D Skeletal Puppet & Scene Component Extractor for Starfire.

Extracts, cleanly inpaints/completes (with painterly rounded joint caps so
rotating joints never expose gaps or hard rectangular cuts), and exports:

  Pack 1: exp_anim_lab/assets/puppet_2d/
    - head.webp, torso.webp, tunic_skirt.webp, arm_upper.webp, arm_forearm.webp,
      leg_thigh.webp, leg_calf.webp, foot_sandal.webp, prop_amphora.webp,
      prop_crate.webp
    - puppet_parts_meta.json
    - _preview_assembled.png (Rest, Mid-Stride, Squat-Lift + part sheet)

  Pack 2: exp_anim_lab/assets/components/
    - ship_hull_mast_rigid.webp, ship_sail_cloth.webp, ship_pennant_cloth.webp,
      ship_components_meta.json
    - quarry_stage_bg.webp, crane_base.webp, crane_jib.webp,
      crane_stone_block.webp, crane_meta.json
    - l3_stall_awning_cloth.webp, awning_meta.json
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Dict, List, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

REPO_ROOT = Path("/home/antigravity/nancun1145/starfire")
SRC_HD2K = REPO_ROOT / "assets/scenes_e/bronze_land_cinema_exp/hd2k"
SRC_L3_CLEAN = REPO_ROOT / "assets/scenes_e/bronze_land_cinema_exp/l3_river_clean"

OUT_PUPPET = REPO_ROOT / "exp_anim_lab/assets/puppet_2d"
OUT_COMP = REPO_ROOT / "exp_anim_lab/assets/components"


# ---------------------------------------------------------------------------
# Generic image & painterly helper utilities
# ---------------------------------------------------------------------------

def load_rgba(path: Path) -> np.ndarray:
    return np.array(Image.open(path).convert("RGBA"), dtype=np.uint8)


def load_rgb(path: Path) -> np.ndarray:
    return np.array(Image.open(path).convert("RGB"), dtype=np.uint8)


def save_webp(arr: np.ndarray, path: Path, lossless: bool = True, quality: int = 94) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = "RGBA" if arr.ndim == 3 and arr.shape[2] == 4 else "RGB"
    img = Image.fromarray(arr.astype(np.uint8), mode=mode)
    if lossless:
        img.save(path, format="WEBP", lossless=True, method=6)
    else:
        img.save(path, format="WEBP", quality=quality, method=6)


def clean_alpha_bleed(rgba: np.ndarray, thresh: int = 12) -> np.ndarray:
    """Propagate foreground RGB into near-zero alpha border pixels to prevent dark/white halos."""
    out = rgba.copy()
    a = out[:, :, 3]
    fg = a >= thresh
    if not np.any(fg) or np.all(fg):
        return out
    inv = (~fg).astype(np.uint8)
    _, labels = cv2.distanceTransformWithLabels(inv, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    fg_coords = np.argwhere(fg)
    lbl = np.clip(labels - 1, 0, len(fg_coords) - 1)
    nearest_y = fg_coords[lbl, 0]
    nearest_x = fg_coords[lbl, 1]
    filled = out[:, :, :3].copy()
    mask_fill = ~fg
    filled[mask_fill] = out[nearest_y[mask_fill], nearest_x[mask_fill], :3]
    blurred = cv2.GaussianBlur(filled, (3, 3), 0.7)
    out[:, :, :3] = np.where(fg[:, :, None], out[:, :, :3], blurred)
    out[:, :, 3] = np.where(a < 4, 0, a)
    return out


def feather_mask(mask_f: np.ndarray, sigma: float = 0.85) -> np.ndarray:
    if sigma <= 0:
        return np.clip(mask_f, 0.0, 1.0)
    return np.clip(cv2.GaussianBlur(mask_f.astype(np.float32), (0, 0), sigma), 0.0, 1.0)


def inpaint_rgb(rgb: np.ndarray, mask_u8: np.ndarray, radius: int = 5, blend_ns: float = 0.45) -> np.ndarray:
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    m = (mask_u8 > 0).astype(np.uint8) * 255
    if not np.any(m):
        return rgb.copy()
    t = cv2.inpaint(bgr, m, radius, cv2.INPAINT_TELEA)
    n = cv2.inpaint(bgr, m, max(3, radius - 1), cv2.INPAINT_NS)
    res = cv2.addWeighted(t, 1.0 - blend_ns, n, blend_ns, 0.0)
    return cv2.cvtColor(res, cv2.COLOR_BGR2RGB)


def add_oil_grain(rgb: np.ndarray, mask: np.ndarray, strength: float = 4.5, seed: int = 42,
                  aniso_x: int = 5, aniso_y: int = 3) -> np.ndarray:
    """Add subtle directional oil-paint brushstroke micro-texture inside mask."""
    rng = np.random.default_rng(seed)
    h, w = rgb.shape[:2]
    noise = rng.normal(0.0, 1.0, (h, w)).astype(np.float32)
    kx = max(1, aniso_x | 1)
    ky = max(1, aniso_y | 1)
    brush = cv2.GaussianBlur(noise, (kx, ky), 0)
    brush = brush / (np.std(brush) + 1e-6) * strength
    out = rgb.astype(np.float32)
    m = (mask.astype(np.float32) / 255.0) if mask.max() > 1 else mask.astype(np.float32)
    out[:, :, 0] += brush * 1.05 * m
    out[:, :, 1] += brush * 0.95 * m
    out[:, :, 2] += brush * 0.80 * m
    return np.clip(out, 0, 255).astype(np.uint8)


def rotate_rgba_about(rgba: np.ndarray, center: Tuple[float, float], angle_deg: float,
                      out_size: Tuple[int, int], dst_center: Tuple[float, float]) -> np.ndarray:
    """Rotate RGBA cleanly (premultiplied-safe via alpha bleed) around `center` to `dst_center`."""
    cleaned = clean_alpha_bleed(rgba, thresh=10)
    cx, cy = center
    dx, dy = dst_center
    M = cv2.getRotationMatrix2D((cx, cy), -angle_deg, 1.0)
    M[0, 2] += dx - cx
    M[1, 2] += dy - cy
    w, h = out_size
    rgb_w = cv2.warpAffine(cleaned[:, :, :3], M, (w, h), flags=cv2.INTER_CUBIC,
                           borderMode=cv2.BORDER_REPLICATE)
    a_w = cv2.warpAffine(cleaned[:, :, 3], M, (w, h), flags=cv2.INTER_CUBIC,
                         borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    out = np.dstack([rgb_w, a_w])
    return clean_alpha_bleed(out, thresh=8)


def paint_rounded_cap(canvas: np.ndarray, cx: float, cy: float, rx: float, ry: float,
                      sample_row_y: int, dark_edge: str = "sides", seed: int = 7,
                      vertical_shade: float = 0.0, y_min: float = -1e9, y_max: float = 1e9) -> np.ndarray:
    """
    Complete a soft rounded anatomical joint cap centered at (cx, cy) with radii (rx, ry),
    preserving the genuine horizontal oil-painted shading profile sampled from `sample_row_y`.
    `dark_edge`:
      - "full": subtle dark rim around the full ellipse (good for outer shoulder sleeve / hip cap)
      - "sides": subtle dark rim ONLY on left/right silhouette edges (so internal overlapping
                 elbow/knee skin caps fuse seamlessly without a visible "ball-joint ring"!)
      - "none": no dark contour (good for tucked neck stub)
    """
    out = canvas.copy()
    h, w = out.shape[:2]
    y0 = max(0, sample_row_y - 3)
    y1 = min(h, sample_row_y + 4)
    band = out[y0:y1]
    band_a = band[:, :, 3]
    col_valid = np.any(band_a > 128, axis=0)
    xs_valid = np.where(col_valid)[0]
    if len(xs_valid) < 3:
        return out
    vx0, vx1 = int(xs_valid[0]), int(xs_valid[-1])
    profile = np.zeros((vx1 - vx0 + 1, 3), dtype=np.float32)
    for idx, x in enumerate(range(vx0, vx1 + 1)):
        wts = band_a[:, x].astype(np.float32)
        s = wts.sum()
        if s > 1:
            profile[idx] = (band[:, x, :3].astype(np.float32) * wts[:, None]).sum(axis=0) / s
        else:
            profile[idx] = profile[max(0, idx - 1)]

    if len(profile) >= 5:
        profile = cv2.GaussianBlur(profile[None, :, :], (5, 1), 0.9)[0]

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - cx) / max(rx, 1e-3)
    ny = (yy - cy) / max(ry, 1e-3)
    dist = np.sqrt(nx * nx + ny * ny)

    aa_width = 1.6 / max(min(rx, ry), 1.0)
    cap_alpha = np.clip((1.0 - dist) / aa_width + 0.5, 0.0, 1.0)
    cap_alpha *= ((yy >= y_min) & (yy <= y_max)).astype(np.float32)

    chord = np.sqrt(np.clip(1.0 - ny * ny, 0.08, 1.0))
    u = np.clip((nx / chord) * 0.5 + 0.5, 0.0, 1.0)
    u_idx = u * (len(profile) - 1)
    i0 = np.floor(u_idx).astype(np.int32)
    i1 = np.clip(i0 + 1, 0, len(profile) - 1)
    frac = (u_idx - i0)[:, :, None]
    cap_rgb = profile[i0] * (1.0 - frac) + profile[i1] * frac

    shade = 1.0 + vertical_shade * ny
    if dark_edge == "full":
        rim = np.clip((dist - 0.80) / 0.20, 0.0, 1.0)
        shade = shade * (1.0 - 0.22 * rim)
    elif dark_edge == "sides":
        # Darken ONLY outer horizontal edges (|nx| near chord), leaving interior joint seam bright & continuous!
        side_ratio = np.abs(nx) / chord
        rim = np.clip((side_ratio - 0.82) / 0.18, 0.0, 1.0) * np.clip(1.0 - np.abs(ny) * 0.75, 0.0, 1.0)
        shade = shade * (1.0 - 0.18 * rim)
    cap_rgb = np.clip(cap_rgb * shade[:, :, None], 0, 255).astype(np.uint8)
    cap_rgb = add_oil_grain(cap_rgb, (cap_alpha > 0.05).astype(np.uint8) * 255, strength=3.0, seed=seed)

    fg_a = out[:, :, 3].astype(np.float32) / 255.0
    bg_a = cap_alpha
    out_a = fg_a + bg_a * (1.0 - fg_a)
    safe_a = np.maximum(out_a, 1e-5)
    fg_rgb = out[:, :, :3].astype(np.float32)
    bg_rgb = cap_rgb.astype(np.float32)
    comp_rgb = (fg_rgb * fg_a[:, :, None] + bg_rgb * (bg_a * (1.0 - fg_a))[:, :, None]) / safe_a[:, :, None]

    res = np.zeros_like(out)
    res[:, :, :3] = np.clip(comp_rgb, 0, 255).astype(np.uint8)
    res[:, :, 3] = np.clip(out_a * 255.0, 0, 255).astype(np.uint8)
    return clean_alpha_bleed(res, thresh=10)


def tighten_crop(rgba: np.ndarray, pivot: Tuple[float, float], tip: Tuple[float, float],
                 pad: int = 4, extra_pts: Dict[str, Tuple[float, float]] | None = None):
    """Crop tightly to non-empty alpha + pad, shifting pivot/tip/extra points accurately."""
    a = rgba[:, :, 3]
    ys, xs = np.where(a > 6)
    h, w = a.shape
    x0 = max(0, int(xs.min()) - pad)
    y0 = max(0, int(ys.min()) - pad)
    x1 = min(w, int(xs.max()) + 1 + pad)
    y1 = min(h, int(ys.max()) + 1 + pad)
    cropped = rgba[y0:y1, x0:x1].copy()
    new_pivot = [round(float(pivot[0] - x0), 2), round(float(pivot[1] - y0), 2)]
    new_tip = [round(float(tip[0] - x0), 2), round(float(tip[1] - y0), 2)]
    new_extra = {}
    if extra_pts:
        for k, (px, py) in extra_pts.items():
            new_extra[k] = [round(float(px - x0), 2), round(float(py - y0), 2)]
    return cropped, new_pivot, new_tip, new_extra, (x0, y0)


# ===========================================================================
# PACK 1: Authentic NB3 Oil-Painted 2D Skeletal Puppet Parts
# ===========================================================================

def get_porter_frame(sheet: np.ndarray, row: int, col: int) -> np.ndarray:
    c = 320
    return sheet[row * c:(row + 1) * c, col * c:(col + 1) * c].copy()


def build_head(frame_c7: np.ndarray) -> Tuple[np.ndarray, Dict]:
    """
    Extract head + hair + neck stub from Row 0 Col 7 (clean standing profile),
    separating cleanly from terracotta amphora and extending a rounded neck tuck.
    """
    ox, oy = 140, 35
    roi = frame_c7[oy:106, ox:200].copy()
    h, w = roi.shape[:2]

    poly_global = np.array([
        [163, 42], [172, 42], [181, 45], [184, 50], [184, 54],
        [185, 58], [187, 63], [185, 66], [185, 69], [184, 72],
        [183, 75], [180, 77], [173, 76], [174, 83], [176, 89],
        [173, 93], [161, 92], [159, 86], [161, 79], [155, 73],
        [152, 66], [151, 57], [153, 49], [158, 44],
    ], dtype=np.float32)

    poly_local = poly_global - np.array([ox, oy], dtype=np.float32)
    mask = np.zeros((h, w), dtype=np.uint8)
    cv2.fillPoly(mask, [np.round(poly_local).astype(np.int32)], 255)

    rgb = roi[:, :, :3].astype(np.float32)
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    is_terracotta = (r > 135) & ((r - g) > 48) & ((r - b) > 72)
    yy, xx = np.mgrid[0:h, 0:w]
    gx, gy = xx + ox, yy + oy
    back_or_top = (gx < 164) | (gy < 52) | (gx > 183)
    mask[(is_terracotta & back_or_top)] = 0

    n_lbl, lbls, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if n_lbl > 1:
        best = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        mask = np.where(lbls == best, 255, 0).astype(np.uint8)

    mask_f = feather_mask(mask.astype(np.float32) / 255.0, sigma=0.75)
    head = np.zeros((h + 16, w, 4), dtype=np.uint8)
    head[:h, :, :3] = roi[:, :, :3]
    head[:h, :, 3] = np.clip(mask_f * roi[:, :, 3].astype(np.float32), 0, 255).astype(np.uint8)

    piv_x, piv_y = 167.0 - ox, 85.0 - oy
    tip_x, tip_y = 168.0 - ox, 43.0 - oy

    head = paint_rounded_cap(
        head, cx=piv_x, cy=piv_y + 4.0, rx=8.0, ry=10.5,
        sample_row_y=int(round(piv_y - 3)), dark_edge="none", seed=101,
        vertical_shade=-0.10, y_min=piv_y - 4.0
    )
    head = clean_alpha_bleed(head, thresh=10)

    cropped, piv, tip, _, _ = tighten_crop(head, (piv_x, piv_y), (tip_x, tip_y), pad=4)
    length = round(math.hypot(tip[0] - piv[0], tip[1] - piv[1]), 2)
    return cropped, {
        "file": "head.webp",
        "width": int(cropped.shape[1]),
        "height": int(cropped.shape[0]),
        "pivotPx": piv,
        "tipPx": tip,
        "lengthPx": length,
    }


def build_torso(frame_c0: np.ndarray, frame_c7: np.ndarray) -> Tuple[np.ndarray, Dict]:
    """
    Extract completely unoccluded cream-linen torso + dark leather waist belt from
    Row 0 Col 0 (near arm swung back), cleanly painting over arm/collar boundaries.
    """
    ox, oy = 136, 82
    roi = frame_c0[oy:176, ox:202].copy()
    h, w = roi.shape[:2]

    poly_global = np.array([
        [161, 93], [169, 95], [179, 94], [187, 98], [191, 105],
        [190, 118], [189, 134], [188, 149], [186, 156], [186, 163],
        [178, 165], [160, 165], [150, 163], [149, 152], [147, 138],
        [146, 122], [146, 107], [152, 97],
    ], dtype=np.float32)

    poly_local = poly_global - np.array([ox, oy], dtype=np.float32)
    mask = np.zeros((h, w), dtype=np.uint8)
    cv2.fillPoly(mask, [np.round(poly_local).astype(np.int32)], 255)

    rgb = roi[:, :, :3].copy()
    yy, xx = np.mgrid[0:h, 0:w]
    gx, gy = xx + ox, yy + oy
    r, g = rgb[:, :, 0].astype(np.float32), rgb[:, :, 1].astype(np.float32)
    is_skin_arm = (gx < 156) & (gy > 105) & (gy < 130) & ((r - g) > 30) & (mask > 0)
    is_far_arm = (gx > 186) & (gy > 97) & (gy < 116) & ((r - g) > 28) & (mask > 0)
    inpaint_m = ((is_skin_arm | is_far_arm).astype(np.uint8)) * 255
    if np.any(inpaint_m):
        inpaint_m = cv2.dilate(inpaint_m, np.ones((3, 3), np.uint8), iterations=1)
        rgb = inpaint_rgb(rgb, inpaint_m, radius=4)
        rgb = add_oil_grain(rgb, inpaint_m, strength=3.0, seed=202)

    mask_f = feather_mask(mask.astype(np.float32) / 255.0, sigma=0.75)
    orig_a = roi[:, :, 3].astype(np.float32) / 255.0
    solid_core = cv2.erode(mask, np.ones((3, 3), np.uint8), iterations=1).astype(np.float32) / 255.0
    final_a = np.maximum(mask_f * orig_a, mask_f * solid_core)

    torso = np.zeros((h + 10, w, 4), dtype=np.uint8)
    torso[:h, :, :3] = rgb
    torso[:h, :, 3] = np.clip(final_a * 255.0, 0, 255).astype(np.uint8)

    piv_x, piv_y = 168.0 - ox, 162.0 - oy
    neck_x, neck_y = 170.0 - ox, 92.0 - oy
    shoulder_x, shoulder_y = 160.0 - ox, 105.0 - oy
    far_shoulder_x, far_shoulder_y = 177.0 - ox, 105.0 - oy

    torso = paint_rounded_cap(
        torso, cx=piv_x, cy=piv_y - 1.0, rx=17.5, ry=7.5,
        sample_row_y=int(round(piv_y - 4)), dark_edge="full", seed=203,
        vertical_shade=-0.08, y_min=piv_y - 3.0
    )
    torso = clean_alpha_bleed(torso, thresh=10)

    cropped, piv, tip, extra, _ = tighten_crop(
        torso, (piv_x, piv_y), (neck_x, neck_y), pad=4,
        extra_pts={
            "neckSocketPx": (neck_x, neck_y),
            "shoulderSocketPx": (shoulder_x, shoulder_y),
            "farShoulderSocketPx": (far_shoulder_x, far_shoulder_y),
        }
    )
    length = round(math.hypot(tip[0] - piv[0], tip[1] - piv[1]), 2)
    return cropped, {
        "file": "torso.webp",
        "width": int(cropped.shape[1]),
        "height": int(cropped.shape[0]),
        "pivotPx": piv,
        "tipPx": tip,
        "lengthPx": length,
        "neckSocketPx": extra["neckSocketPx"],
        "shoulderSocketPx": extra["shoulderSocketPx"],
        "farShoulderSocketPx": extra["farShoulderSocketPx"],
    }


def build_tunic_skirt(frame_c7: np.ndarray, frame_c0: np.ndarray) -> Tuple[np.ndarray, Dict]:
    """
    Build the knee-length pleated linen tunic skirt with a clean trapezoid alpha
    matching the EXACT warm cream-gold linen palette of `torso.webp`!
    Preserves the genuine untouched right-half NB3 pleats of Row 0 Col 7 and
    transplants strictly opaque sunlit pleats from Row 0 Col 0 over the left
    hand-occluded region with accurate color locking to the torso/skirt linen!
    """
    ox, oy = 130, 142
    roi_c7 = frame_c7[oy:218, ox:198].copy()
    h, w = roi_c7.shape[:2]

    trap_global = np.array([
        [147, 147], [183, 147], [186, 168], [190, 206],
        [182, 209], [165, 210], [147, 209], [136, 204], [141, 174],
    ], dtype=np.float32)
    trap_local = trap_global - np.array([ox, oy], dtype=np.float32)
    trap_mask = np.zeros((h, w), dtype=np.uint8)
    cv2.fillPoly(trap_mask, [np.round(trap_local).astype(np.int32)], 255)

    rgb = roi_c7[:, :, :3].copy()
    yy, xx = np.mgrid[0:h, 0:w]
    gx, gy = xx + ox, yy + oy
    r, g, b = rgb[:, :, 0].astype(np.float32), rgb[:, :, 1].astype(np.float32), rgb[:, :, 2].astype(np.float32)

    hand_poly_g = np.array([
        [139, 146], [156, 146], [165, 160], [172, 173],
        [171, 185], [155, 185], [147, 172], [140, 158]
    ], dtype=np.int32)
    hand_mask = np.zeros((h, w), dtype=np.uint8)
    cv2.fillPoly(hand_mask, [hand_poly_g - np.array([ox, oy])], 255)

    # Skin only appears inside the left hand overlap or narrow leg slit at x=153..163, y=188..212
    is_slit = (gx >= 153) & (gx <= 163) & (gy >= 188) & (gy <= 212) & ((r - g) > 28) & (trap_mask > 0)
    is_belt_top = (gy <= 155) & (r < 125) & (trap_mask > 0)
    is_outside_orig = (roi_c7[:, :, 3] < 200) & (trap_mask > 0)

    occl = ((hand_mask > 0) | is_slit | is_belt_top | is_outside_orig) & (trap_mask > 0)
    occl_u8 = cv2.dilate(occl.astype(np.uint8) * 255, np.ones((3, 3), np.uint8), iterations=1)
    occl_u8 = cv2.bitwise_and(occl_u8, trap_mask)

    # Strictly opaque, unoccluded genuine pleated cream linen patch from R0 C0!
    c0_src = frame_c0[166:209, 151:183, :3].copy()  # 43x32 strictly opaque linen pleats!
    # Compute exact reference sunlit linen statistics from clean right half of R0 C7 skirt!
    clean_right = (trap_mask > 0) & (occl_u8 == 0) & (gx >= 168) & (gy >= 156) & (gy <= 205)
    assert np.count_nonzero(clean_right) > 100, "clean_right skirt reference region unexpectedly small!"
    ref_mean = rgb[clean_right].mean(axis=0).astype(np.float32)
    ref_std = rgb[clean_right].std(axis=0).astype(np.float32) + 1e-5

    c0_fit = cv2.resize(c0_src, (54, 63), interpolation=cv2.INTER_CUBIC).astype(np.float32)
    c0_mean = c0_fit.mean(axis=(0, 1))
    c0_std = c0_fit.std(axis=(0, 1)) + 1e-5
    c0_matched = (c0_fit - c0_mean) * (ref_std / c0_std) * 0.92 + ref_mean
    horiz_lit = np.linspace(0.86, 1.03, 54, dtype=np.float32)[None, :, None]
    c0_matched = np.clip(c0_matched * horiz_lit, 0, 255).astype(np.uint8)

    donor = rgb.copy()
    dx0, dy0 = 136 - ox, 147 - oy
    donor[dy0:dy0 + 63, dx0:dx0 + 54] = c0_matched

    # Blend ONLY over the occluded regions, leaving clean right-side C7 pleats 100% original!
    occl_f = cv2.GaussianBlur(occl_u8.astype(np.float32) / 255.0, (7, 7), 1.8)
    blended = rgb.astype(np.float32) * (1.0 - occl_f[:, :, None]) + donor.astype(np.float32) * occl_f[:, :, None]
    blended = np.clip(blended, 0, 255).astype(np.uint8)

    # Subtle ambient occlusion shadow directly beneath the waist belt (y=147..155)
    belt_ao = np.clip((gy - 147.0) / 8.0, 0.0, 1.0)
    ao_factor = 0.80 + 0.20 * belt_ao
    blended = np.clip(blended.astype(np.float32) * ao_factor[:, :, None], 0, 255).astype(np.uint8)

    # Crisp dark hem contour along edges matching NB3 style
    dist_in = cv2.distanceTransform(trap_mask, cv2.DIST_L2, 5)
    hem_rim = ((dist_in > 0) & (dist_in < 2.0) & (gy > 152)).astype(np.float32)
    blended = np.clip(blended.astype(np.float32) * (1.0 - 0.16 * hem_rim[:, :, None]), 0, 255).astype(np.uint8)
    blended = add_oil_grain(blended, occl_u8, strength=2.6, seed=303, aniso_x=3, aniso_y=7)

    trap_a = feather_mask(trap_mask.astype(np.float32) / 255.0, sigma=0.75)
    skirt = np.dstack([blended, np.clip(trap_a * 255.0, 0, 255).astype(np.uint8)])
    skirt = clean_alpha_bleed(skirt, thresh=10)

    piv_x, piv_y = 164.0 - ox, 152.0 - oy
    tip_x, tip_y = 164.0 - ox, 209.0 - oy

    cropped, piv, tip, extra, _ = tighten_crop(
        skirt, (piv_x, piv_y), (tip_x, tip_y), pad=4,
        extra_pts={
            "hemLeftPx": (136.0 - ox, 204.0 - oy),
            "hemRightPx": (190.0 - ox, 206.0 - oy),
            "waistLeftPx": (147.0 - ox, 147.0 - oy),
            "waistRightPx": (183.0 - ox, 147.0 - oy),
        }
    )
    length = round(math.hypot(tip[0] - piv[0], tip[1] - piv[1]), 2)
    return cropped, {
        "file": "tunic_skirt.webp",
        "width": int(cropped.shape[1]),
        "height": int(cropped.shape[0]),
        "pivotPx": piv,
        "tipPx": tip,
        "lengthPx": length,
        "hemLeftPx": extra["hemLeftPx"],
        "hemRightPx": extra["hemRightPx"],
        "waistLeftPx": extra["waistLeftPx"],
        "waistRightPx": extra["waistRightPx"],
    }


def build_arm_upper(frame_c7: np.ndarray) -> Tuple[np.ndarray, Dict]:
    """
    Extract muscular upper arm + cream linen sleeve cap from Row 0 Col 7,
    align straight vertically (+Y), and add seamless rounded shoulder & elbow caps.
    """
    ox, oy = 122, 80
    roi = frame_c7[oy:150, ox:172].copy()
    h, w = roi.shape[:2]

    poly_global = np.array([
        [152, 87], [162, 92], [164, 102], [161, 113], [156, 116],
        [151, 125], [146, 135], [136, 138], [130, 133], [133, 123],
        [138, 111], [138, 102], [143, 93],
    ], dtype=np.float32)

    poly_local = poly_global - np.array([ox, oy], dtype=np.float32)
    mask = np.zeros((h, w), dtype=np.uint8)
    cv2.fillPoly(mask, [np.round(poly_local).astype(np.int32)], 255)
    mask_f = feather_mask(mask.astype(np.float32) / 255.0, sigma=0.75)

    part = np.zeros_like(roi)
    part[:, :, :3] = roi[:, :, :3]
    part[:, :, 3] = np.clip(mask_f * roi[:, :, 3].astype(np.float32), 0, 255).astype(np.uint8)

    sh = (152.5 - ox, 98.5 - oy)
    el = (138.0 - ox, 134.5 - oy)
    bone_len = math.hypot(el[0] - sh[0], el[1] - sh[1])
    angle_deg = math.degrees(math.atan2(el[0] - sh[0], el[1] - sh[1]))

    W, H = 64, 80
    dst_piv = (32.0, 20.0)
    dst_tip = (32.0, 20.0 + bone_len)
    upright = rotate_rgba_about(part, sh, angle_deg, (W, H), dst_piv)

    # Outer sleeve shoulder cap has full painterly outline; internal elbow cap uses "sides" only!
    upright = paint_rounded_cap(
        upright, cx=dst_piv[0], cy=dst_piv[1] + 1.0, rx=12.5, ry=12.5,
        sample_row_y=int(round(dst_piv[1] + 4)), dark_edge="full", seed=401,
        vertical_shade=-0.05, y_max=dst_piv[1] + 8.0
    )
    upright = paint_rounded_cap(
        upright, cx=dst_tip[0], cy=dst_tip[1] - 1.0, rx=8.0, ry=8.5,
        sample_row_y=int(round(dst_tip[1] - 6)), dark_edge="sides", seed=402,
        vertical_shade=-0.04, y_min=dst_tip[1] - 8.0
    )

    cropped, piv, tip, _, _ = tighten_crop(upright, dst_piv, dst_tip, pad=4)
    length = round(math.hypot(tip[0] - piv[0], tip[1] - piv[1]), 2)
    return cropped, {
        "file": "arm_upper.webp",
        "width": int(cropped.shape[1]),
        "height": int(cropped.shape[0]),
        "pivotPx": piv,
        "tipPx": tip,
        "lengthPx": length,
    }


def build_arm_forearm(frame_c0: np.ndarray) -> Tuple[np.ndarray, Dict]:
    """
    Extract 100% unoccluded muscular forearm + clenched gripping hand from Row 0 Col 0,
    align vertically (+Y), and add seamless rounded elbow joint cap (side-only outline).
    """
    ox, oy = 108, 108
    roi = frame_c0[oy:188, ox:144].copy()
    h, w = roi.shape[:2]

    poly_global = np.array([
        [116, 118], [124, 114], [131, 120], [133, 134], [133, 150],
        [137, 164], [137, 177], [131, 183], [121, 181], [117, 169],
        [116, 148], [115, 129],
    ], dtype=np.float32)

    poly_local = poly_global - np.array([ox, oy], dtype=np.float32)
    mask = np.zeros((h, w), dtype=np.uint8)
    cv2.fillPoly(mask, [np.round(poly_local).astype(np.int32)], 255)
    mask_f = feather_mask(mask.astype(np.float32) / 255.0, sigma=0.7)

    part = np.zeros_like(roi)
    part[:, :, :3] = roi[:, :, :3]
    part[:, :, 3] = np.clip(mask_f * roi[:, :, 3].astype(np.float32), 0, 255).astype(np.uint8)

    el = (123.5 - ox, 121.0 - oy)
    hand = (127.0 - ox, 168.0 - oy)
    bone_len = math.hypot(hand[0] - el[0], hand[1] - el[1])
    angle_deg = math.degrees(math.atan2(hand[0] - el[0], hand[1] - el[1]))

    W, H = 48, 86
    dst_piv = (24.0, 16.0)
    dst_tip = (24.0, 16.0 + bone_len)
    upright = rotate_rgba_about(part, el, angle_deg, (W, H), dst_piv)

    upright = paint_rounded_cap(
        upright, cx=dst_piv[0], cy=dst_piv[1] + 0.5, rx=7.8, ry=8.5,
        sample_row_y=int(round(dst_piv[1] + 8)), dark_edge="sides", seed=501,
        vertical_shade=-0.03, y_max=dst_piv[1] + 9.0
    )

    cropped, piv, tip, _, _ = tighten_crop(upright, dst_piv, dst_tip, pad=4)
    length = round(math.hypot(tip[0] - piv[0], tip[1] - piv[1]), 2)
    return cropped, {
        "file": "arm_forearm.webp",
        "width": int(cropped.shape[1]),
        "height": int(cropped.shape[0]),
        "pivotPx": piv,
        "tipPx": tip,
        "lengthPx": length,
    }


def build_leg_thigh(frame_c3: np.ndarray) -> Tuple[np.ndarray, Dict]:
    """
    Extract muscular lower thigh + painted kneecap from Row 0 Col 3 front leg,
    align vertically (+Y), and smoothly extend upper thigh up to the hip cap with
    invisible mid-thigh transition and seamless side-only knee outline.
    """
    ox, oy = 165, 196
    roi = frame_c3[oy:246, ox:212].copy()
    h, w = roi.shape[:2]

    poly_global = np.array([
        [185, 200], [194, 209], [201, 222], [203, 231],
        [196, 238], [186, 236], [180, 225], [170, 213],
    ], dtype=np.float32)

    poly_local = poly_global - np.array([ox, oy], dtype=np.float32)
    mask = np.zeros((h, w), dtype=np.uint8)
    cv2.fillPoly(mask, [np.round(poly_local).astype(np.int32)], 255)

    rgb = roi[:, :, :3].astype(np.float32)
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    is_linen = ((r - g) < 23) & (g > 145) & (b > 95)
    mask[is_linen] = 0

    mask_f = feather_mask(mask.astype(np.float32) / 255.0, sigma=0.7)
    part = np.zeros_like(roi)
    part[:, :, :3] = roi[:, :, :3]
    part[:, :, 3] = np.clip(mask_f * roi[:, :, 3].astype(np.float32), 0, 255).astype(np.uint8)

    knee_src = (193.5 - ox, 228.5 - oy)
    upper_src = (178.0 - ox, 205.0 - oy)
    angle_deg = math.degrees(math.atan2(knee_src[0] - upper_src[0], knee_src[1] - upper_src[1]))

    thigh_len = 62.0
    W, H = 56, 98
    dst_piv = (28.0, 16.0)
    dst_tip = (28.0, 16.0 + thigh_len)
    upright = rotate_rgba_about(part, knee_src, angle_deg, (W, H), dst_tip)

    # Sample horizontal skin profile right across the clean genuine mid-lower thigh (y=60..69)
    # (avoiding any darkened skirt-hem edge at y~52!)
    band = upright[60:70]
    band_a = band[:, :, 3]
    col_valid = np.any(band_a > 170, axis=0)
    xs_v = np.where(col_valid)[0]
    vx0, vx1 = int(xs_v[0]), int(xs_v[-1])
    profile = np.zeros((vx1 - vx0 + 1, 3), dtype=np.float32)
    for i, x in enumerate(range(vx0, vx1 + 1)):
        wt = band_a[:, x].astype(np.float32)
        profile[i] = (band[:, x, :3].astype(np.float32) * wt[:, None]).sum(axis=0) / max(wt.sum(), 1.0)
    profile = cv2.GaussianBlur(profile[None, :, :], (5, 1), 0.9)[0]

    # Measure genuine half-width at y=62 so the synthesized upper thigh matches width seamlessly!
    gen_half_w = (vx1 - vx0) * 0.5
    gen_cx = (vx0 + vx1) * 0.5

    synth = np.zeros((H, W, 4), dtype=np.uint8)
    for y in range(int(dst_piv[1]), int(dst_tip[1]) + 2):
        t = (y - dst_piv[1]) / thigh_len
        # Smoothly taper from muscular upper hip (gen_half_w * 1.18) right down to exact gen_half_w at t=0.75!
        half_w = gen_half_w * (1.22 - 0.24 * (t ** 1.1))
        row_cx = dst_piv[0] * (1.0 - t) + gen_cx * t + 0.5 * math.sin(t * math.pi)
        xs = np.arange(W, dtype=np.float32)
        nx = (xs - row_cx) / max(half_w, 1.0)
        row_a = np.clip((1.0 - np.abs(nx)) * half_w * 0.85 + 0.5, 0.0, 1.0)
        u = np.clip(nx * 0.5 + 0.5, 0.0, 1.0) * (len(profile) - 1)
        i0 = np.floor(u).astype(np.int32)
        i1 = np.clip(i0 + 1, 0, len(profile) - 1)
        fr = (u - i0)[:, None]
        col = profile[i0] * (1.0 - fr) + profile[i1] * fr
        # Very subtle skirt-shadow only near very top of hip (t < 0.28), 100% brightness match at t >= 0.35!
        skirt_ao = 0.88 + 0.12 * min(1.0, t / 0.30)
        rim = np.clip((np.abs(nx) - 0.82) / 0.18, 0.0, 1.0)
        col = col * skirt_ao * (1.0 - 0.18 * rim[:, None])
        synth[y, :, :3] = np.clip(col, 0, 255).astype(np.uint8)
        synth[y, :, 3] = np.clip(row_a * 255.0, 0, 255).astype(np.uint8)

    synth[:, :, :3] = add_oil_grain(synth[:, :, :3], synth[:, :, 3], strength=3.4, seed=601, aniso_x=3, aniso_y=11)

    # Wide, invisible crossfade from y=54..72 so NO horizontal transition seam can ever appear!
    fg_a = upright[:, :, 3].astype(np.float32) / 255.0
    yy = np.arange(H, dtype=np.float32)[:, None]
    # Smoothstep from y=56 to y=70
    st = np.clip((yy - 56.0) / 14.0, 0.0, 1.0)
    gen_blend = st * st * (3.0 - 2.0 * st)
    fg_eff = fg_a * gen_blend
    bg_a = synth[:, :, 3].astype(np.float32) / 255.0
    out_a = fg_eff + bg_a * (1.0 - fg_eff)
    safe_a = np.maximum(out_a, 1e-5)
    comp = (upright[:, :, :3].astype(np.float32) * fg_eff[:, :, None] +
            synth[:, :, :3].astype(np.float32) * (bg_a * (1.0 - fg_eff))[:, :, None]) / safe_a[:, :, None]
    thigh = np.dstack([np.clip(comp, 0, 255).astype(np.uint8), np.clip(out_a * 255.0, 0, 255).astype(np.uint8)])

    thigh = paint_rounded_cap(
        thigh, cx=dst_piv[0], cy=dst_piv[1] + 1.0, rx=gen_half_w * 1.18, ry=11.0,
        sample_row_y=int(round(dst_piv[1] + 8)), dark_edge="sides", seed=602,
        vertical_shade=-0.05, y_max=dst_piv[1] + 8.0
    )
    thigh = paint_rounded_cap(
        thigh, cx=dst_tip[0], cy=dst_tip[1] - 0.5, rx=9.4, ry=9.5,
        sample_row_y=int(round(dst_tip[1] - 5)), dark_edge="sides", seed=603,
        vertical_shade=-0.03, y_min=dst_tip[1] - 8.0
    )

    cropped, piv, tip, _, _ = tighten_crop(thigh, dst_piv, dst_tip, pad=4)
    length = round(math.hypot(tip[0] - piv[0], tip[1] - piv[1]), 2)
    return cropped, {
        "file": "leg_thigh.webp",
        "width": int(cropped.shape[1]),
        "height": int(cropped.shape[0]),
        "pivotPx": piv,
        "tipPx": tip,
        "lengthPx": length,
    }


def build_leg_calf(frame_c3: np.ndarray) -> Tuple[np.ndarray, Dict]:
    """
    Extract completely unoccluded muscular calf + shin from Row 0 Col 3 front leg,
    align vertically (+Y), and add seamless rounded knee & ankle joint caps.
    """
    ox, oy = 176, 214
    roi = frame_c3[oy:296, ox:218].copy()
    h, w = roi.shape[:2]

    poly_global = np.array([
        [185, 221], [195, 219], [203, 226], [205, 242], [206, 260],
        [207, 278], [206, 286], [196, 286], [194, 274], [189, 256], [185, 239],
    ], dtype=np.float32)

    poly_local = poly_global - np.array([ox, oy], dtype=np.float32)
    mask = np.zeros((h, w), dtype=np.uint8)
    cv2.fillPoly(mask, [np.round(poly_local).astype(np.int32)], 255)

    rgb = roi[:, :, :3].copy()
    yy, _ = np.mgrid[0:h, 0:w]
    gy = yy + oy
    is_strap = (gy >= 277) & (rgb[:, :, 0] < 135) & (mask > 0)
    if np.any(is_strap):
        sm = cv2.dilate(is_strap.astype(np.uint8) * 255, np.ones((3, 3), np.uint8), iterations=1)
        rgb = inpaint_rgb(rgb, sm, radius=4)

    mask_f = feather_mask(mask.astype(np.float32) / 255.0, sigma=0.7)
    part = np.zeros_like(roi)
    part[:, :, :3] = rgb
    part[:, :, 3] = np.clip(mask_f * roi[:, :, 3].astype(np.float32), 0, 255).astype(np.uint8)

    knee = (194.5 - ox, 228.0 - oy)
    ankle = (201.5 - ox, 285.0 - oy)
    bone_len = math.hypot(ankle[0] - knee[0], ankle[1] - knee[1])
    angle_deg = math.degrees(math.atan2(ankle[0] - knee[0], ankle[1] - knee[1]))

    W, H = 48, 92
    dst_piv = (24.0, 16.0)
    dst_tip = (24.0, 16.0 + bone_len)
    upright = rotate_rgba_about(part, knee, angle_deg, (W, H), dst_piv)

    upright = paint_rounded_cap(
        upright, cx=dst_piv[0], cy=dst_piv[1] + 0.5, rx=9.2, ry=9.4,
        sample_row_y=int(round(dst_piv[1] + 6)), dark_edge="sides", seed=701,
        vertical_shade=-0.03, y_max=dst_piv[1] + 8.0
    )
    upright = paint_rounded_cap(
        upright, cx=dst_tip[0], cy=dst_tip[1] - 1.0, rx=5.5, ry=6.5,
        sample_row_y=int(round(dst_tip[1] - 6)), dark_edge="sides", seed=702,
        vertical_shade=-0.04, y_min=dst_tip[1] - 7.0
    )

    cropped, piv, tip, _, _ = tighten_crop(upright, dst_piv, dst_tip, pad=4)
    length = round(math.hypot(tip[0] - piv[0], tip[1] - piv[1]), 2)
    return cropped, {
        "file": "leg_calf.webp",
        "width": int(cropped.shape[1]),
        "height": int(cropped.shape[0]),
        "pivotPx": piv,
        "tipPx": tip,
        "lengthPx": length,
    }


def build_foot_sandal(frame_c4: np.ndarray) -> Tuple[np.ndarray, Dict]:
    """Extract crisp flat unoccluded bronze-age leather-strapped sandal from Row 0 Col 4."""
    ox, oy = 154, 268
    roi = frame_c4[oy:305, ox:206].copy()
    h, w = roi.shape[:2]

    poly_global = np.array([
        [165, 275], [177, 275], [181, 282], [191, 288], [199, 292],
        [199, 297], [186, 299], [164, 299], [160, 295], [162, 285],
    ], dtype=np.float32)

    poly_local = poly_global - np.array([ox, oy], dtype=np.float32)
    mask = np.zeros((h, w), dtype=np.uint8)
    cv2.fillPoly(mask, [np.round(poly_local).astype(np.int32)], 255)
    mask_f = feather_mask(mask.astype(np.float32) / 255.0, sigma=0.7)

    foot = np.zeros_like(roi)
    foot[:, :, :3] = roi[:, :, :3]
    foot[:, :, 3] = np.clip(mask_f * roi[:, :, 3].astype(np.float32), 0, 255).astype(np.uint8)

    piv_x, piv_y = 171.5 - ox, 282.0 - oy
    tip_x, tip_y = 197.0 - ox, 294.0 - oy
    sole_y = 297.0 - oy

    foot = paint_rounded_cap(
        foot, cx=piv_x, cy=piv_y - 1.5, rx=5.6, ry=6.0,
        sample_row_y=int(round(piv_y - 4)), dark_edge="none", seed=801,
        vertical_shade=-0.04, y_max=piv_y + 2.0
    )

    cropped, piv, tip, _, (_, y0) = tighten_crop(foot, (piv_x, piv_y), (tip_x, tip_y), pad=4)
    length = round(math.hypot(tip[0] - piv[0], tip[1] - piv[1]), 2)
    return cropped, {
        "file": "foot_sandal.webp",
        "width": int(cropped.shape[1]),
        "height": int(cropped.shape[0]),
        "pivotPx": piv,
        "tipPx": tip,
        "lengthPx": length,
        "soleY": round(float(sole_y - y0), 2),
        "footHeightPx": round(float(sole_y - piv_y), 2),
    }


def build_prop_amphora(frame_c7: np.ndarray) -> Tuple[np.ndarray, Dict]:
    """Extract painted terracotta two-handled amphora from Row 0 Col 7 and reconstruct occluded belly."""
    ox, oy = 108, 28
    roi = frame_c7[oy:94, ox:214].copy()
    h, w = roi.shape[:2]

    amph_poly_g = np.array([
        [114, 61], [119, 53], [130, 44], [145, 38], [162, 36],
        [176, 39], [182, 35], [191, 35], [197, 42], [203, 44],
        [207, 52], [206, 63], [199, 69], [194, 78], [183, 80],
        [172, 82], [156, 84], [140, 82], [125, 75], [116, 68],
    ], dtype=np.float32)

    poly_local = amph_poly_g - np.array([ox, oy], dtype=np.float32)
    amph_mask = np.zeros((h, w), dtype=np.uint8)
    cv2.fillPoly(amph_mask, [np.round(poly_local).astype(np.int32)], 255)

    head_occl_g = np.array([
        [156, 41], [174, 41], [185, 46], [187, 56],
        [188, 69], [186, 85], [151, 85], [149, 64], [151, 48]
    ], dtype=np.int32)
    top_hand_g = np.array([
        [176, 33], [197, 33], [198, 43], [181, 43]
    ], dtype=np.int32)

    occl = np.zeros((h, w), dtype=np.uint8)
    cv2.fillPoly(occl, [head_occl_g - np.array([ox, oy])], 255)
    cv2.fillPoly(occl, [top_hand_g - np.array([ox, oy])], 255)

    orig_a = roi[:, :, 3]
    occl[(orig_a < 180) & (amph_mask > 0)] = 255
    occl = cv2.bitwise_and(occl, amph_mask)

    rgb = roi[:, :, :3].copy()
    clean_slice = rgb[:, (136 - ox):(148 - ox)]
    clean_a = orig_a[:, (136 - ox):(148 - ox)]
    v_prof = []
    for yl in range(h):
        valid = clean_a[yl] > 200
        if np.any(valid):
            v_prof.append(clean_slice[yl, valid].mean(axis=0))
    v_prof = np.array(v_prof, dtype=np.float32)

    recon = rgb.copy().astype(np.float32)
    for xl in range(w):
        col_mask = np.where(amph_mask[:, xl] > 0)[0]
        if len(col_mask) < 4:
            continue
        yt, yb = float(col_mask[0]), float(col_mask[-1])
        ys_col = np.arange(int(yt), int(yb) + 1, dtype=np.float32)
        v_norm = np.clip((ys_col - yt) / max(yb - yt, 1.0), 0.0, 1.0)
        idx_f = v_norm * (len(v_prof) - 1)
        i0 = np.floor(idx_f).astype(np.int32)
        i1 = np.clip(i0 + 1, 0, len(v_prof) - 1)
        fr = (idx_f - i0)[:, None]
        col_rgb = v_prof[i0] * (1.0 - fr) + v_prof[i1] * fr
        gxv = xl + ox
        long_boost = 1.0 + 0.06 * math.exp(-((gxv - 166.0) / 22.0) ** 2)
        recon[int(yt):int(yb) + 1, xl] = np.clip(col_rgb * long_boost, 0, 255)

    occl_f = cv2.GaussianBlur(occl.astype(np.float32) / 255.0, (7, 7), 2.2)
    merged = np.clip(rgb.astype(np.float32) * (1.0 - occl_f[:, :, None]) + recon * occl_f[:, :, None], 0, 255).astype(np.uint8)

    handle_pts_top = np.array([[176 - ox, 41 - oy], [183 - ox, 36 - oy], [192 - ox, 37 - oy], [198 - ox, 44 - oy]], dtype=np.int32)
    cv2.polylines(merged, [handle_pts_top], False, (96, 48, 32), thickness=5, lineType=cv2.LINE_AA)
    cv2.polylines(merged, [handle_pts_top], False, (186, 108, 72), thickness=3, lineType=cv2.LINE_AA)
    cv2.polylines(merged, [handle_pts_top - np.array([0, 1])], False, (222, 152, 110), thickness=1, lineType=cv2.LINE_AA)

    handle_pts_bot = np.array([[176 - ox, 79 - oy], [185 - ox, 79 - oy], [193 - ox, 75 - oy], [198 - ox, 67 - oy]], dtype=np.int32)
    cv2.polylines(merged, [handle_pts_bot], False, (74, 38, 26), thickness=5, lineType=cv2.LINE_AA)
    cv2.polylines(merged, [handle_pts_bot], False, (132, 68, 46), thickness=2, lineType=cv2.LINE_AA)

    merged = add_oil_grain(merged, occl, strength=4.2, seed=901, aniso_x=7, aniso_y=3)
    dist_in = cv2.distanceTransform(amph_mask, cv2.DIST_L2, 5)
    rim = ((dist_in > 0) & (dist_in < 2.2) & (occl > 0)).astype(np.float32)
    merged = np.clip(merged.astype(np.float32) * (1.0 - 0.28 * rim[:, :, None]), 0, 255).astype(np.uint8)

    mask_f = feather_mask(amph_mask.astype(np.float32) / 255.0, sigma=0.75)
    orig_f = orig_a.astype(np.float32) / 255.0
    final_a = np.where(occl_f > 0.25, mask_f, np.minimum(mask_f, np.maximum(orig_f, mask_f * (dist_in > 2.5))))
    amph = clean_alpha_bleed(np.dstack([merged, np.clip(final_a * 255.0, 0, 255).astype(np.uint8)]), thresh=10)

    piv = (158.0 - ox, 60.0 - oy)
    tip = (204.0 - ox, 56.0 - oy)
    cropped, piv_out, tip_out, extra, _ = tighten_crop(
        amph, piv, tip, pad=4,
        extra_pts={
            "upperHandleGripPx": (187.0 - ox, 37.0 - oy),
            "lowerHandleGripPx": (187.0 - ox, 77.0 - oy),
            "shoulderRestPx": (162.0 - ox, 78.0 - oy),
        }
    )
    length = round(math.hypot(tip_out[0] - piv_out[0], tip_out[1] - piv_out[1]), 2)
    return cropped, {
        "file": "prop_amphora.webp",
        "width": int(cropped.shape[1]),
        "height": int(cropped.shape[0]),
        "pivotPx": piv_out,
        "tipPx": tip_out,
        "lengthPx": length,
        "handleGripOffsetPx": [
            round(extra["upperHandleGripPx"][0] - piv_out[0], 2),
            round(extra["upperHandleGripPx"][1] - piv_out[1], 2),
        ],
        "shoulderRestOffsetPx": [
            round(extra["shoulderRestPx"][0] - piv_out[0], 2),
            round(extra["shoulderRestPx"][1] - piv_out[1], 2),
        ],
    }


def build_prop_crate(frame_r1c6: np.ndarray) -> Tuple[np.ndarray, Dict]:
    """Extract painted wooden cargo crate from Row 1 Col 6, cleanly reconstructing hand-occluded planks."""
    ox, oy = 170, 94
    roi = frame_r1c6[oy:166, ox:254].copy()
    h, w = roi.shape[:2]

    crate_poly_g = np.array([
        [176, 102], [227, 99], [239, 100], [247, 104],
        [248, 152], [239, 157], [226, 158], [178, 158], [175, 130],
    ], dtype=np.float32)

    poly_local = crate_poly_g - np.array([ox, oy], dtype=np.float32)
    crate_mask = np.zeros((h, w), dtype=np.uint8)
    cv2.fillPoly(crate_mask, [np.round(poly_local).astype(np.int32)], 255)

    arm_occl_g = np.array([
        [174, 120], [187, 127], [202, 138], [216, 141],
        [218, 148], [216, 159], [174, 159]
    ], dtype=np.int32)
    occl = np.zeros((h, w), dtype=np.uint8)
    cv2.fillPoly(occl, [arm_occl_g - np.array([ox, oy])], 255)
    occl = cv2.bitwise_and(occl, crate_mask)

    rgb = roi[:, :, :3].copy()
    donor = rgb.copy()

    clean_plank = rgb[(114 - oy):(130 - oy), (185 - ox):(223 - ox)].copy()
    plank_tile = cv2.resize(clean_plank, (38, 25), interpolation=cv2.INTER_CUBIC)
    grad_y = np.linspace(1.0, 0.84, 25, dtype=np.float32)[:, None, None]
    donor[(126 - oy):(151 - oy), (185 - ox):(223 - ox)] = np.clip(plank_tile * grad_y, 0, 255).astype(np.uint8)

    clean_stile = rgb[(104 - oy):(121 - oy), (175 - ox):(185 - ox)].copy()
    stile_tile = cv2.resize(clean_stile, (10, 35), interpolation=cv2.INTER_CUBIC)
    grad_s = np.linspace(0.98, 0.82, 35, dtype=np.float32)[:, None, None]
    donor[(122 - oy):(157 - oy), (175 - ox):(185 - ox)] = np.clip(stile_tile * grad_s, 0, 255).astype(np.uint8)

    clean_rail = rgb[(102 - oy):(110 - oy), (176 - ox):(226 - ox)].copy()
    donor[(150 - oy):(158 - oy), (176 - ox):(226 - ox)] = np.clip(clean_rail * 0.78, 0, 255).astype(np.uint8)

    p1 = (223 - ox, 115 - oy)
    p2 = (185 - ox, 149 - oy)
    cv2.line(donor, (p1[0], p1[1] + 2), (p2[0], p2[1] + 2), (66, 44, 26), thickness=4, lineType=cv2.LINE_AA)
    cv2.line(donor, p1, p2, (124, 88, 54), thickness=3, lineType=cv2.LINE_AA)
    cv2.line(donor, (p1[0], p1[1] - 1), (p2[0], p2[1] - 1), (154, 114, 72), thickness=1, lineType=cv2.LINE_AA)

    cv2.line(donor, (184 - ox, 134 - oy), (224 - ox, 134 - oy), (70, 48, 28), 1, cv2.LINE_AA)
    cv2.line(donor, (176 - ox, 150 - oy), (226 - ox, 150 - oy), (58, 38, 22), 2, cv2.LINE_AA)

    occl_f = cv2.GaussianBlur(occl.astype(np.float32) / 255.0, (5, 5), 1.4)
    merged = np.clip(rgb.astype(np.float32) * (1.0 - occl_f[:, :, None]) + donor.astype(np.float32) * occl_f[:, :, None], 0, 255).astype(np.uint8)
    merged = add_oil_grain(merged, occl, strength=3.8, seed=950, aniso_x=7, aniso_y=3)

    dist_in = cv2.distanceTransform(crate_mask, cv2.DIST_L2, 5)
    rim = ((dist_in > 0) & (dist_in < 2.0) & (occl > 0)).astype(np.float32)
    merged = np.clip(merged.astype(np.float32) * (1.0 - 0.30 * rim[:, :, None]), 0, 255).astype(np.uint8)

    mask_f = feather_mask(crate_mask.astype(np.float32) / 255.0, sigma=0.7)
    crate = clean_alpha_bleed(np.dstack([merged, np.clip(mask_f * 255.0, 0, 255).astype(np.uint8)]), thresh=10)

    piv = (212.0 - ox, 129.0 - oy)
    tip = (212.0 - ox, 100.0 - oy)
    cropped, piv_out, tip_out, extra, _ = tighten_crop(
        crate, piv, tip, pad=4,
        extra_pts={
            "gripLeftPx": (182.0 - ox, 148.0 - oy),
            "gripRightPx": (222.0 - ox, 148.0 - oy),
        }
    )
    length = round(math.hypot(tip_out[0] - piv_out[0], tip_out[1] - piv_out[1]), 2)
    return cropped, {
        "file": "prop_crate.webp",
        "width": int(cropped.shape[1]),
        "height": int(cropped.shape[0]),
        "pivotPx": piv_out,
        "tipPx": tip_out,
        "lengthPx": length,
        "gripLeftOffsetPx": [
            round(extra["gripLeftPx"][0] - piv_out[0], 2),
            round(extra["gripLeftPx"][1] - piv_out[1], 2),
        ],
        "gripRightOffsetPx": [
            round(extra["gripRightPx"][0] - piv_out[0], 2),
            round(extra["gripRightPx"][1] - piv_out[1], 2),
        ],
    }


# ---------------------------------------------------------------------------
# Diagnostic 2D Skeletal Assembler & 3-Pose Preview Renderer
# ---------------------------------------------------------------------------

def solve_2bone_ik(root: Tuple[float, float], target: Tuple[float, float],
                   l1: float, l2: float, bend_dir: float = 1.0) -> Tuple[float, float, Tuple[float, float]]:
    dx = target[0] - root[0]
    dy = target[1] - root[1]
    d = max(abs(l1 - l2) + 0.5, min(l1 + l2 - 0.5, math.hypot(dx, dy)))
    base_ang = math.atan2(dx, dy)
    cos_a = max(-1.0, min(1.0, (l1 * l1 + d * d - l2 * l2) / (2.0 * l1 * d)))
    a1 = base_ang + bend_dir * math.acos(cos_a)
    jx = root[0] + l1 * math.sin(a1)
    jy = root[1] + l1 * math.cos(a1)
    a2 = math.atan2(target[0] - jx, target[1] - jy)
    return math.degrees(a1), math.degrees(a2), (jx, jy)


def composite_part(canvas: Image.Image, part_rgba: np.ndarray, pivot_px: List[float],
                   world_pos: Tuple[float, float], angle_from_rest_deg: float,
                   darken: float = 1.0) -> None:
    arr = part_rgba.copy()
    if darken != 1.0:
        arr[:, :, :3] = np.clip(arr[:, :, :3].astype(np.float32) * darken, 0, 255).astype(np.uint8)
    h, w = arr.shape[:2]
    rad = int(math.ceil(math.hypot(w, h))) + 8
    size = rad * 2
    cx, cy = float(rad), float(rad)
    cleaned = clean_alpha_bleed(arr, thresh=8)
    px, py = pivot_px
    M = cv2.getRotationMatrix2D((px, py), angle_from_rest_deg, 1.0)
    M[0, 2] += cx - px
    M[1, 2] += cy - py
    rgb_w = cv2.warpAffine(cleaned[:, :, :3], M, (size, size), flags=cv2.INTER_CUBIC,
                           borderMode=cv2.BORDER_REPLICATE)
    a_w = cv2.warpAffine(cleaned[:, :, 3], M, (size, size), flags=cv2.INTER_CUBIC,
                         borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    rot_im = Image.fromarray(np.dstack([rgb_w, a_w]), "RGBA")
    canvas.alpha_composite(rot_im, (int(round(world_pos[0] - cx)), int(round(world_pos[1] - cy))))


def render_assembled_preview(parts_img: Dict[str, np.ndarray], meta: Dict, out_path: Path) -> None:
    rig = meta["rigRestPose"]
    parts_m = meta["parts"]

    W, H = 1080, 560
    bg = Image.new("RGBA", (W, H), (34, 38, 46, 255))
    draw = ImageDraw.Draw(bg)

    ground_y = 355.0
    for x in range(0, W, 30):
        draw.line([(x, 0), (x, 385)], fill=(42, 47, 56, 255), width=1)
    for y in range(0, 385, 30):
        draw.line([(0, y), (W, y)], fill=(42, 47, 56, 255), width=1)
    draw.rectangle([(0, int(ground_y)), (W, 385)], fill=(48, 45, 42, 255))
    draw.line([(0, int(ground_y)), (W, int(ground_y))], fill=(180, 155, 115, 255), width=2)

    poses = [
        {
            "name": "1. REST POSE (Amphora)",
            "cx": 180.0,
            "hip_dy": 0.0,
            "torso_deg": 0.0,
            "head_deg": 0.0,
            "skirt_deg": 0.0,
            "near_foot": (6.0, 0.0),
            "far_foot": (-10.0, 0.0),
            "near_foot_deg": 0.0,
            "far_foot_deg": 0.0,
            "near_arm": (-14.0, 16.0),
            "far_arm_ik_to_amphora": True,
            "prop": "amphora",
        },
        {
            "name": "2. MID-STRIDE (Walk Cycle)",
            "cx": 540.0,
            "hip_dy": 6.0,
            "torso_deg": -7.0,
            "head_deg": 6.0,
            "skirt_deg": 8.0,
            "near_foot": (44.0, -4.0),
            "far_foot": (-42.0, -14.0),
            "near_foot_deg": 12.0,
            "far_foot_deg": -28.0,
            "near_arm": (-34.0, 10.0),
            "far_arm_ik_to_amphora": True,
            "prop": "amphora",
        },
        {
            "name": "3. SQUAT-LIFT (Cargo Crate)",
            "cx": 900.0,
            "hip_dy": 34.0,
            "torso_deg": -24.0,
            "head_deg": 20.0,
            "skirt_deg": -14.0,
            "near_foot": (16.0, 0.0),
            "far_foot": (-16.0, 0.0),
            "near_foot_deg": 0.0,
            "far_foot_deg": 0.0,
            "near_arm": (20.0, 68.0),
            "far_arm": (32.0, 74.0),
            "far_arm_ik_to_amphora": False,
            "prop": "crate",
        },
    ]

    thigh_l = rig["thighLenPx"]
    calf_l = rig["calfLenPx"]
    foot_h = rig["footHeightPx"]
    uarm_l = rig["upperArmLenPx"]
    farm_l = rig["forearmLenPx"]
    neck_off = rig["neckAttachFromHipPx"]
    sh_off = rig["shoulderAttachFromHipPx"]
    fsh_off = rig["farShoulderAttachFromHipPx"]

    def rot_vec(vx: float, vy: float, deg: float) -> Tuple[float, float]:
        r = math.radians(deg)
        return (vx * math.cos(r) + vy * math.sin(r), -vx * math.sin(r) + vy * math.cos(r))

    for pose in poses:
        cx = pose["cx"]
        hip = (cx, ground_y - rig["hipOffsetFromSolePx"] + pose["hip_dy"])
        tdeg = pose["torso_deg"]

        draw.ellipse([(cx - 46, ground_y - 5), (cx + 46, ground_y + 7)], fill=(18, 18, 22, 140))

        ndx, ndy = rot_vec(neck_off[0], neck_off[1], tdeg)
        neck_pos = (hip[0] + ndx, hip[1] + ndy)
        sdx, sdy = rot_vec(sh_off[0], sh_off[1], tdeg)
        near_sh = (hip[0] + sdx, hip[1] + sdy)
        fsdx, fsdy = rot_vec(fsh_off[0], fsh_off[1], tdeg)
        far_sh = (hip[0] + fsdx, hip[1] + fsdy)

        far_ankle_tgt = (cx + pose["far_foot"][0], ground_y - foot_h + pose["far_foot"][1])
        near_ankle_tgt = (cx + pose["near_foot"][0], ground_y - foot_h + pose["near_foot"][1])
        fa1, fa2, far_knee = solve_2bone_ik((hip[0] + 2, hip[1]), far_ankle_tgt, thigh_l, calf_l, bend_dir=1.0)
        na1, na2, near_knee = solve_2bone_ik((hip[0] - 2, hip[1]), near_ankle_tgt, thigh_l, calf_l, bend_dir=1.0)

        amph_pos = (neck_pos[0] - 6, neck_pos[1] - 24)
        if pose["far_arm_ik_to_amphora"]:
            # Solve 2-bone IK for far arm so hand naturally grips the amphora lower rim/handle!
            grip_tgt = (amph_pos[0] + 26, amph_pos[1] + 10)
            fu_ang, ff_ang, far_elbow = solve_2bone_ik(far_sh, grip_tgt, uarm_l, farm_l, bend_dir=-1.0)
        else:
            fu_ang, ff_ang = pose["far_arm"]
            far_elbow = (far_sh[0] + uarm_l * math.sin(math.radians(fu_ang)),
                         far_sh[1] + uarm_l * math.cos(math.radians(fu_ang)))

        nu_ang, nf_ang = pose["near_arm"]
        near_elbow = (near_sh[0] + uarm_l * math.sin(math.radians(nu_ang)),
                      near_sh[1] + uarm_l * math.cos(math.radians(nu_ang)))
        near_hand = (near_elbow[0] + farm_l * math.sin(math.radians(nf_ang)),
                     near_elbow[1] + farm_l * math.cos(math.radians(nf_ang)))

        # Back-to-front Z-order
        composite_part(bg, parts_img["arm_upper"], parts_m["arm_upper"]["pivotPx"], far_sh, fu_ang, darken=0.82)
        composite_part(bg, parts_img["arm_forearm"], parts_m["arm_forearm"]["pivotPx"], far_elbow, ff_ang, darken=0.82)

        composite_part(bg, parts_img["leg_thigh"], parts_m["leg_thigh"]["pivotPx"], (hip[0] + 2, hip[1]), fa1, darken=0.82)
        composite_part(bg, parts_img["leg_calf"], parts_m["leg_calf"]["pivotPx"], far_knee, fa2, darken=0.82)
        composite_part(bg, parts_img["foot_sandal"], parts_m["foot_sandal"]["pivotPx"], far_ankle_tgt, pose["far_foot_deg"], darken=0.82)

        if pose["prop"] == "amphora":
            composite_part(bg, parts_img["prop_amphora"], parts_m["prop_amphora"]["pivotPx"], amph_pos, tdeg * 0.6)

        composite_part(bg, parts_img["leg_thigh"], parts_m["leg_thigh"]["pivotPx"], (hip[0] - 2, hip[1]), na1)
        composite_part(bg, parts_img["leg_calf"], parts_m["leg_calf"]["pivotPx"], near_knee, na2)
        composite_part(bg, parts_img["foot_sandal"], parts_m["foot_sandal"]["pivotPx"], near_ankle_tgt, pose["near_foot_deg"])

        composite_part(bg, parts_img["tunic_skirt"], parts_m["tunic_skirt"]["pivotPx"], hip, pose["skirt_deg"])
        composite_part(bg, parts_img["head"], parts_m["head"]["pivotPx"], neck_pos, tdeg + pose["head_deg"])
        composite_part(bg, parts_img["torso"], parts_m["torso"]["pivotPx"], hip, tdeg)

        if pose["prop"] == "crate":
            crate_pos = (near_hand[0] + 22, near_hand[1] - 14)
            composite_part(bg, parts_img["prop_crate"], parts_m["prop_crate"]["pivotPx"], crate_pos, -4.0)

        composite_part(bg, parts_img["arm_upper"], parts_m["arm_upper"]["pivotPx"], near_sh, nu_ang)
        composite_part(bg, parts_img["arm_forearm"], parts_m["arm_forearm"]["pivotPx"], near_elbow, nf_ang)

        draw.text((cx - 95, 16), pose["name"], fill=(240, 224, 184, 255))

    draw.rectangle([(0, 388), (W, H)], fill=(24, 27, 34, 255))
    draw.line([(0, 388), (W, 388)], fill=(95, 105, 125, 255), width=2)
    draw.text((12, 394), "EXTRACTED PARTS (Green = pivotPx, Red = tipPx)", fill=(195, 215, 240, 255))

    order = ["head", "torso", "tunic_skirt", "arm_upper", "arm_forearm",
             "leg_thigh", "leg_calf", "foot_sandal", "prop_amphora", "prop_crate"]
    slot_w = W // len(order)
    for i, name in enumerate(order):
        im_arr = parts_img[name]
        pm = parts_m[name]
        ih, iw = im_arr.shape[:2]
        sx = i * slot_w + (slot_w - iw) // 2
        sy = 418 + max(0, (112 - ih) // 2)
        bg.alpha_composite(Image.fromarray(im_arr, "RGBA"), (sx, sy))
        px, py = sx + pm["pivotPx"][0], sy + pm["pivotPx"][1]
        tx, ty = sx + pm["tipPx"][0], sy + pm["tipPx"][1]
        draw.line([(px, py), (tx, ty)], fill=(255, 230, 90, 160), width=1)
        draw.ellipse([(px - 3, py - 3), (px + 3, py + 3)], fill=(60, 255, 110, 255))
        draw.ellipse([(tx - 2.5, ty - 2.5), (tx + 2.5, ty + 2.5)], fill=(255, 80, 80, 255))
        draw.text((i * slot_w + 6, H - 18), name, fill=(210, 215, 225, 255))

    bg.convert("RGB").save(out_path)


def build_pack1_puppet() -> Dict:
    print("[Pack 1] Building Authentic NB3 2D Skeletal Puppet Parts...")
    OUT_PUPPET.mkdir(parents=True, exist_ok=True)
    sheet = load_rgba(SRC_HD2K / "l3_dock_porters_8f_2k.webp")

    f_r0c0 = get_porter_frame(sheet, 0, 0)
    f_r0c3 = get_porter_frame(sheet, 0, 3)
    f_r0c4 = get_porter_frame(sheet, 0, 4)
    f_r0c7 = get_porter_frame(sheet, 0, 7)
    f_r1c6 = get_porter_frame(sheet, 1, 6)

    builders = {
        "head": lambda: build_head(f_r0c7),
        "torso": lambda: build_torso(f_r0c0, f_r0c7),
        "tunic_skirt": lambda: build_tunic_skirt(f_r0c7, f_r0c0),
        "arm_upper": lambda: build_arm_upper(f_r0c7),
        "arm_forearm": lambda: build_arm_forearm(f_r0c0),
        "leg_thigh": lambda: build_leg_thigh(f_r0c3),
        "leg_calf": lambda: build_leg_calf(f_r0c3),
        "foot_sandal": lambda: build_foot_sandal(f_r0c4),
        "prop_amphora": lambda: build_prop_amphora(f_r0c7),
        "prop_crate": lambda: build_prop_crate(f_r1c6),
    }

    parts_img: Dict[str, np.ndarray] = {}
    parts_meta: Dict[str, Dict] = {}
    for name, fn in builders.items():
        img, pm = fn()
        save_webp(img, OUT_PUPPET / pm["file"], lossless=True)
        parts_img[name] = img
        parts_meta[name] = pm
        print(f"  -> {pm['file']:20s} {pm['width']}x{pm['height']} pivot={pm['pivotPx']} tip={pm['tipPx']} len={pm['lengthPx']}")

    tm = parts_meta["torso"]
    tpiv = tm["pivotPx"]
    neck_rel = [round(tm["neckSocketPx"][0] - tpiv[0], 2), round(tm["neckSocketPx"][1] - tpiv[1], 2)]
    sh_rel = [round(tm["shoulderSocketPx"][0] - tpiv[0], 2), round(tm["shoulderSocketPx"][1] - tpiv[1], 2)]
    fsh_rel = [round(tm["farShoulderSocketPx"][0] - tpiv[0], 2), round(tm["farShoulderSocketPx"][1] - tpiv[1], 2)]

    thigh_len = parts_meta["leg_thigh"]["lengthPx"]
    calf_len = parts_meta["leg_calf"]["lengthPx"]
    foot_h = parts_meta["foot_sandal"]["footHeightPx"]
    hip_from_sole = round(thigh_len + calf_len + foot_h, 2)
    torso_len = parts_meta["torso"]["lengthPx"]
    head_len = parts_meta["head"]["lengthPx"]

    meta = {
        "version": 1,
        "source": "assets/scenes_e/bronze_land_cinema_exp/hd2k/l3_dock_porters_8f_2k.webp",
        "coordinateSystem": {
            "axes": "+X right (facing), +Y down",
            "restLimbOrientation": "Limbs (arms, legs, skirt) point straight down (+Y) from pivotPx to tipPx; torso & head stand upright (-Y); foot faces right (+X).",
            "rotationConvention": "Positive angle rotates +Y toward +X (counter-clockwise in screen space)."
        },
        "rigRestPose": {
            "hipOffsetFromSolePx": hip_from_sole,
            "torsoLenPx": torso_len,
            "neckAttachFromHipPx": neck_rel,
            "shoulderAttachFromHipPx": sh_rel,
            "farShoulderAttachFromHipPx": fsh_rel,
            "thighLenPx": thigh_len,
            "calfLenPx": calf_len,
            "footHeightPx": foot_h,
            "upperArmLenPx": parts_meta["arm_upper"]["lengthPx"],
            "forearmLenPx": parts_meta["arm_forearm"]["lengthPx"],
            "totalHeightPx": round(hip_from_sole + abs(neck_rel[1]) + head_len, 2),
        },
        "parts": parts_meta,
    }

    with open(OUT_PUPPET / "puppet_parts_meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    render_assembled_preview(parts_img, meta, OUT_PUPPET / "_preview_assembled.png")
    print(f"  -> puppet_parts_meta.json & _preview_assembled.png written (totalHeightPx={meta['rigRestPose']['totalHeightPx']})")
    return meta


# ===========================================================================
# PACK 2A: Rigid-vs-Cloth Separated L3 Moored Merchant Ship
# ===========================================================================

def paint_pennant_cloth() -> np.ndarray:
    """Hand-craft a 192x64 oil-painted bronze-crimson & gold swallowtail masthead pennant."""
    W2, H2 = 384, 128
    yy, xx = np.mgrid[0:H2, 0:W2].astype(np.float32)

    u = np.clip((xx - 6.0) / 372.0, 0.0, 1.0)
    center_y = 64.0 + 3.5 * np.sin(u * math.pi * 1.35)
    half_h = 52.0 * (1.0 - 0.36 * (u ** 0.85))

    in_x = (xx >= 6.0) & (xx <= 378.0)
    dy = np.abs(yy - center_y)
    in_body = in_x & (dy <= half_h)

    notch_t = np.clip((xx - 282.0) / (378.0 - 282.0), 0.0, 1.0)
    notch_half_h = notch_t * half_h * 0.84
    in_notch = (xx > 282.0) & (dy < notch_half_h)

    shape = (in_body & (~in_notch)).astype(np.float32)
    shape_u8 = (shape > 0.5).astype(np.uint8) * 255
    dist_in = cv2.distanceTransform(shape_u8, cv2.DIST_L2, 5)

    v_norm = np.clip((yy - (center_y - half_h)) / np.maximum(2.0 * half_h, 1.0), 0.0, 1.0)
    fold = 0.5 + 0.5 * np.sin(u * 14.5 + v_norm * 2.2)
    fold2 = 0.5 + 0.5 * np.cos(u * 23.0 - v_norm * 3.1)

    r = 178.0 - 52.0 * v_norm + 18.0 * (fold - 0.5) + 8.0 * (fold2 - 0.5) - 12.0 * u
    g = 56.0 - 22.0 * v_norm + 9.0 * (fold - 0.5) + 4.0 * (fold2 - 0.5)
    b = 38.0 - 14.0 * v_norm + 5.0 * (fold - 0.5)

    gold_band = (dist_in >= 4.5) & (dist_in <= 13.0) & (xx < 366.0)
    gold_stripe = (dist_in >= 17.0) & (dist_in <= 20.5) & (xx < 325.0)
    ex, ey = xx - 86.0, yy - center_y
    er = np.sqrt(ex * ex + ey * ey)
    eang = np.arctan2(ey, ex)
    sun_core = er <= 13.0
    sun_ring = (er >= 16.5) & (er <= 21.0)
    sun_rays = (er >= 20.0) & (er <= 31.0) & (np.cos(eang * 8.0) > 0.58)
    gold_mask = gold_band | gold_stripe | sun_core | sun_ring | sun_rays

    gr = 224.0 - 38.0 * v_norm + 16.0 * (fold - 0.5)
    gg = 174.0 - 36.0 * v_norm + 14.0 * (fold - 0.5)
    gb = 84.0 - 24.0 * v_norm + 8.0 * (fold - 0.5)

    gm = cv2.GaussianBlur(gold_mask.astype(np.float32), (3, 3), 0.7)
    r = r * (1.0 - gm) + gr * gm
    g = g * (1.0 - gm) + gg * gm
    b = b * (1.0 - gm) + gb * gm

    hoist = (xx >= 6.0) & (xx <= 17.0)
    hm = cv2.GaussianBlur(hoist.astype(np.float32), (3, 3), 0.6)
    r = r * (1.0 - hm) + (152.0 - 30.0 * v_norm) * hm
    g = g * (1.0 - hm) + (116.0 - 26.0 * v_norm) * hm
    b = b * (1.0 - hm) + (74.0 - 20.0 * v_norm) * hm

    outline = np.clip((4.2 - dist_in) / 3.0, 0.0, 1.0)
    r = r * (1.0 - 0.58 * outline) + 46.0 * (0.58 * outline)
    g = g * (1.0 - 0.58 * outline) + 26.0 * (0.58 * outline)
    b = b * (1.0 - 0.58 * outline) + 18.0 * (0.58 * outline)

    rgb = np.clip(np.stack([r, g, b], axis=-1), 0, 255).astype(np.uint8)
    rgb = add_oil_grain(rgb, shape_u8, strength=6.5, seed=1201, aniso_x=11, aniso_y=3)
    rgb = add_oil_grain(rgb, shape_u8, strength=3.0, seed=1202, aniso_x=3, aniso_y=3)

    alpha = feather_mask(shape, sigma=1.1)
    hi = clean_alpha_bleed(np.dstack([rgb, np.clip(alpha * 255.0, 0, 255).astype(np.uint8)]), thresh=10)
    out = np.array(Image.fromarray(hi, "RGBA").resize((192, 64), Image.LANCZOS), dtype=np.uint8)
    return clean_alpha_bleed(out, thresh=8)


def build_pack2_ship() -> Dict:
    print("[Pack 2A] Separating L3 Merchant Ship Rigid Hull/Mast vs Furled Sail Cloth...")
    ship = load_rgba(SRC_HD2K / "prop_l3_ship_2k.webp")
    H, W = ship.shape[:2]  # 1014 x 826
    assert (W, H) == (826, 1014)

    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    yard_bot_y = 197.5 + (183.5 - 197.5) * ((xx - 82.0) / (594.0 - 82.0))

    # Ultra-clean scalloped polygon tracing strictly the 5 furled cream sail swags
    # (staying cleanly above the 4 shroud/mast exit stubs under swag 3, trimming off
    # the diagonal forestay protrusion at swag 3-4, and excluding the right-tip rope!)
    sail_poly = np.array([
        [84, 198], [196, 195], [287, 192], [350, 190], [418, 188], [501, 186], [592, 184],
        [589, 197], [579, 213], [563, 226], [545, 234], [527, 234], [512, 225], [501, 215],
        [491, 225], [476, 234], [459, 237], [446, 234], [435, 225], [424, 211], [416, 206],
        [406, 227], [390, 241], [368, 250], [344, 252], [322, 248], [301, 238], [287, 224],
        [277, 236], [261, 246], [241, 249], [221, 245], [205, 234], [196, 222],
        [184, 238], [164, 249], [142, 252], [120, 246], [101, 231], [87, 212],
    ], dtype=np.int32)

    poly_mask = np.zeros((H, W), dtype=np.uint8)
    cv2.fillPoly(poly_mask, [sail_poly], 255)

    orig_a = ship[:, :, 3]
    rgb = ship[:, :, :3].astype(np.float32)
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b

    near_yard = (yy < yard_bot_y + 3.5)
    is_yard_wood = near_yard & ((lum < 110) | ((r - g) > 38))

    sail_raw = (poly_mask > 0) & (orig_a > 40) & (~is_yard_wood)
    n_l, lbls, stats, _ = cv2.connectedComponentsWithStats(sail_raw.astype(np.uint8), connectivity=8)
    best = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    sail_bin = np.where(lbls == best, 255, 0).astype(np.uint8)
    sail_bin = cv2.morphologyEx(sail_bin, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))

    # Cleanly remove the crossing diagonal forestay off `ship_sail_cloth.webp` (between swag 3 & 4)
    stay_cross_mask = np.zeros((H, W), dtype=np.uint8)
    cv2.line(stay_cross_mask, (416, 187), (442, 234), 255, thickness=9)
    stay_on_sail = cv2.bitwise_and(stay_cross_mask, sail_bin)

    # Fill outside sail_bin temporarily with warm cream linen before inpainting so dark transparent
    # border never bleeds into the inpainted swag crease!
    sail_work = ship[:, :, :3].copy()
    sail_work[sail_bin == 0] = (202, 178, 132)
    if np.any(stay_on_sail):
        sail_work = inpaint_rgb(sail_work, stay_on_sail, radius=6, blend_ns=0.45)
        sail_work = add_oil_grain(sail_work, stay_on_sail, strength=3.0, seed=1101)
    sail_rgb_full = np.where((sail_bin > 0)[:, :, None], sail_work, ship[:, :, :3])

    sail_a_f = feather_mask(sail_bin.astype(np.float32) / 255.0, sigma=0.75)
    sail_a = np.minimum(sail_a_f * 255.0, np.where(yy > yard_bot_y + 10.0, orig_a.astype(np.float32), 255.0))
    sail_full_rgba = clean_alpha_bleed(np.dstack([sail_rgb_full, np.clip(sail_a, 0, 255).astype(np.uint8)]), thresh=10)

    ys_s, xs_s = np.where(sail_full_rgba[:, :, 3] > 8)
    sx0, sy0 = max(0, int(xs_s.min()) - 2), max(0, int(ys_s.min()) - 2)
    sx1, sy1 = min(W, int(xs_s.max()) + 3), min(H, int(ys_s.max()) + 3)
    sail_crop = sail_full_rgba[sy0:sy1, sx0:sx1].copy()
    sw, sh = sail_crop.shape[1], sail_crop.shape[0]

    # --- Build `ship_hull_mast_rigid.webp` (826x1014 RGBA) ---
    # Generously erase the ENTIRE sail band below yardarm (dilated by 6px downward!) so ZERO
    # scalloped ghost outline survives in empty air! Then cleanly reconstruct the solid vertical
    # wooden mast + EVERY single shroud/stay using exact sub-pixel measured endpoints!
    rigid = ship.copy()
    erase_poly = np.array([
        [81, 198], [597, 184], [597, 200], [583, 221], [562, 236], [532, 241],
        [502, 224], [477, 242], [449, 245], [417, 226], [392, 250], [358, 258],
        [314, 256], [286, 234], [259, 254], [222, 253], [195, 233], [164, 257],
        [124, 255], [95, 235], [81, 214],
    ], dtype=np.int32)
    erase_mask = np.zeros((H, W), dtype=np.uint8)
    cv2.fillPoly(erase_mask, [erase_poly], 255)
    erase_mask = cv2.dilate(erase_mask, np.ones((5, 5), np.uint8), iterations=1)
    # Never erase above the bottom edge of the horizontal wooden yardarm!
    erase_mask[yy < yard_bot_y] = 0
    # Never erase the far-left vertical brace at x=82..87 (it hangs cleanly from left yardarm tip)
    erase_mask[(xx >= 81) & (xx <= 87)] = 0

    erase_f = feather_mask(erase_mask.astype(np.float32) / 255.0, sigma=0.6)
    rigid[:, :, 3] = np.clip(rigid[:, :, 3].astype(np.float32) * (1.0 - erase_f), 0, 255).astype(np.uint8)

    # 1. Reconstruct solid vertical wooden mast right through y=191..264 (x=335..357)!
    mast_x0, mast_x1 = 335, 357
    mast_donor = ship[264:338, mast_x0:mast_x1].copy()  # 74x22 crisp genuine wood mast below sail
    mast_patch = mast_donor.copy().astype(np.float32)
    for dy in range(74):
        if dy < 16:
            ao = 0.72 + 0.28 * (dy / 16.0)
            mast_patch[dy, :, :3] *= ao
    mast_patch[:, :, :3] = add_oil_grain(
        np.clip(mast_patch[:, :, :3], 0, 255).astype(np.uint8),
        mast_donor[:, :, 3], strength=2.4, seed=1105, aniso_x=3, aniso_y=9
    )
    mast_y0, mast_y1 = 191, 265
    for y in range(mast_y0, mast_y1):
        py = y - mast_y0
        for x in range(mast_x0, mast_x1):
            px = x - mast_x0
            if y < yard_bot_y[y, x] - 0.5:
                continue
            seam_w = 1.0 if y < 257 else max(0.0, (265 - y) / 8.0)
            src_a = (mast_patch[py, px, 3] / 255.0) * seam_w
            dst_a = rigid[y, x, 3] / 255.0
            out_a = dst_a + src_a * (1.0 - dst_a)
            if out_a > 1e-4:
                rigid[y, x, :3] = np.clip(
                    (rigid[y, x, :3] * dst_a + mast_patch[py, px, :3] * src_a * (1.0 - dst_a)) / out_a,
                    0, 255
                ).astype(np.uint8)
                rigid[y, x, 3] = int(round(out_a * 255.0))

    # 2. Sub-pixel exact behind-sail rigging shroud reconstruction!
    # Every line below was measured directly from ship pixel centroids at y=160, 170, 260, 280!
    # Format: (x_at_yard_y190, y_top, x_at_y262, y_bot, core_thickness)
    exact_sail_ropes = [
        # Port outer backstay: (249.5, 260) -> (238.5, 280), slope dx/dy=-0.55 => at y=193: x=286.4!
        ((286, 193), (248, 262), 2.5),
        # Port shroud 1: (314.5, 170) -> (298.0, 260) -> (292.0, 280)
        ((311, 192), (297, 262), 3.0),
        # Port shroud 2: (329.0, 170) -> (311.5, 260) -> (307.5, 280)
        ((325, 191), (311, 262), 3.0),
        # Port inner halyard: (332, 191) -> (326.5, 260) -> (325.0, 280)
        ((332, 191), (326, 262), 2.2),
        # Starboard inner shroud 1: (361, 190) -> (373.0, 260) -> (376.5, 280)
        ((361, 190), (373, 262), 2.6),
        # Starboard outer shroud 2: (369.0, 170) -> (387.5, 260) -> (392.0, 280)
        ((373, 190), (388, 262), 3.2),
        # Main heavy diagonal forestay: (411.5, 170) -> (463.0, 260) -> (474.0, 280)
        ((422, 188), (464, 262), 4.0),
        # Starboard yardarm brace: (594, 185) -> (570.0, 260) -> (562.5, 280)
        ((594, 185), (569, 262), 2.6),
    ]

    rope_layer = np.zeros((H, W, 4), dtype=np.uint8)
    for (x0, y0), (x1, y1), thick in exact_sail_ropes:
        p0, p1 = (int(round(x0)), int(round(y0))), (int(round(x1)), int(round(y1)))
        cv2.line(rope_layer, p0, p1, (64, 60, 34, 245), thickness=int(round(thick)) + 2, lineType=cv2.LINE_AA)
        cv2.line(rope_layer, p0, p1, (148, 138, 86, 255), thickness=max(1, int(round(thick))), lineType=cv2.LINE_AA)
        cv2.line(rope_layer, (p0[0] + 1, p0[1]), (p1[0] + 1, p1[1]), (192, 180, 124, 230), thickness=1, lineType=cv2.LINE_AA)

    r_a = rope_layer[:, :, 3].astype(np.float32) / 255.0
    r_a *= ((yy >= yard_bot_y - 0.5) & (yy <= 263.0)).astype(np.float32)
    d_a = rigid[:, :, 3].astype(np.float32) / 255.0
    out_a = d_a + r_a * (1.0 - d_a)
    safe_a = np.maximum(out_a, 1e-5)
    comp = (rigid[:, :, :3].astype(np.float32) * d_a[:, :, None] +
            rope_layer[:, :, :3].astype(np.float32) * (r_a * (1.0 - d_a))[:, :, None]) / safe_a[:, :, None]
    rigid[:, :, :3] = np.clip(comp, 0, 255).astype(np.uint8)
    rigid[:, :, 3] = np.clip(out_a * 255.0, 0, 255).astype(np.uint8)
    rigid = clean_alpha_bleed(rigid, thresh=10)

    pennant = paint_pennant_cloth()

    OUT_COMP.mkdir(parents=True, exist_ok=True)
    save_webp(rigid, OUT_COMP / "ship_hull_mast_rigid.webp", lossless=False, quality=95)
    save_webp(sail_crop, OUT_COMP / "ship_sail_cloth.webp", lossless=True)
    save_webp(pennant, OUT_COMP / "ship_pennant_cloth.webp", lossless=True)

    yardarm_pins_ship = [
        [86, 198], [196, 195], [287, 192], [346, 190], [418, 188], [501, 186], [591, 184],
    ]
    yardarm_pins_norm = [
        [round((px - sx0) / max(sw - 1, 1), 4), round((py - sy0) / max(sh - 1, 1), 4)]
        for px, py in yardarm_pins_ship
    ]

    rigging_lines = [
        [342, 72, 86, 192],
        [350, 72, 594, 178],
        [86, 198, 72, 622],
        [286, 193, 58, 622],
        [340, 76, 168, 718],
        [343, 76, 214, 738],
        [345, 78, 314, 674],
        [352, 76, 442, 696],
        [354, 74, 496, 712],
        [355, 72, 764, 738],
        [594, 185, 355, 658],
    ]

    meta = {
        "version": 1,
        "source": "assets/scenes_e/bronze_land_cinema_exp/hd2k/prop_l3_ship_2k.webp",
        "shipSize": [W, H],
        "rigidFile": "ship_hull_mast_rigid.webp",
        "sailFile": "ship_sail_cloth.webp",
        "pennantFile": "ship_pennant_cloth.webp",
        "sailRectInShip": [int(sx0), int(sy0), int(sw), int(sh)],
        "pennantSize": [int(pennant.shape[1]), int(pennant.shape[0])],
        "pennantAttachInShip": [348, 22],
        "pennantPivotLocalPx": [3, 32],
        "yardarmPinsShipPx": yardarm_pins_ship,
        "yardarmPinsNorm": yardarm_pins_norm,
        "riggingLines": rigging_lines,
    }
    with open(OUT_COMP / "ship_components_meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    print(f"  -> ship_hull_mast_rigid.webp ({W}x{H}), ship_sail_cloth.webp ({sw}x{sh}), ship_pennant_cloth.webp (192x64)")
    return meta


# ===========================================================================
# PACK 2B: Articulated L2 Quarry Mechanical Wooden Crane
# ===========================================================================

def paint_timber_beam(canvas: np.ndarray, p0: Tuple[float, float], p1: Tuple[float, float],
                      thickness: float, lit_top: bool = True, seed: int = 1) -> None:
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    length = max(math.hypot(dx, dy), 1.0)
    ux, uy = dx / length, dy / length
    nx, ny = -uy, ux
    if ny > 0:
        nx, ny = -nx, -ny

    half_t = thickness * 0.5
    h, w = canvas.shape[:2]
    pad = int(math.ceil(thickness + 6))
    bx0 = max(0, int(min(x0, x1)) - pad)
    by0 = max(0, int(min(y0, y1)) - pad)
    bx1 = min(w, int(max(x0, x1)) + pad)
    by1 = min(h, int(max(y0, y1)) + pad)
    if bx1 <= bx0 or by1 <= by0:
        return

    yy, xx = np.mgrid[by0:by1, bx0:bx1].astype(np.float32)
    rx, ry = xx - x0, yy - y0
    along = rx * ux + ry * uy
    perp = rx * nx + ry * ny

    d_along = np.maximum(-along, along - length)
    d_perp = np.abs(perp) - half_t
    sdf = np.maximum(d_along, d_perp)
    alpha = np.clip(0.5 - sdf * 0.85, 0.0, 1.0)
    if not np.any(alpha > 0.01):
        return

    rng = np.random.default_rng(seed)
    grain_1d = rng.normal(0.0, 1.0, int(thickness * 4) + 16).astype(np.float32)
    grain_1d = cv2.GaussianBlur(grain_1d[None, :], (5, 1), 1.0)[0]
    g_idx = np.clip(((perp + half_t) / max(thickness, 1.0)) * (len(grain_1d) - 1), 0, len(grain_1d) - 1).astype(np.int32)
    grain = grain_1d[g_idx] * 9.0 + 5.0 * np.sin(along * 0.14 + perp * 0.7)

    t_lit = np.clip((perp / max(half_t, 1.0)) * (0.5 if lit_top else -0.5) + 0.5, 0.0, 1.0)
    r = 62.0 + 82.0 * (t_lit ** 1.15) + grain * 1.1
    g = 46.0 + 64.0 * (t_lit ** 1.15) + grain * 0.85
    b = 32.0 + 42.0 * (t_lit ** 1.15) + grain * 0.6

    rim = np.clip((sdf + 2.0) / 2.0, 0.0, 1.0)
    r = r * (1.0 - 0.52 * rim) + 42.0 * (0.52 * rim)
    g = g * (1.0 - 0.52 * rim) + 30.0 * (0.52 * rim)
    b = b * (1.0 - 0.52 * rim) + 21.0 * (0.52 * rim)

    src_rgb = np.clip(np.stack([r, g, b], axis=-1), 0, 255)
    dst = canvas[by0:by1, bx0:bx1].astype(np.float32)
    dst_a = dst[:, :, 3] / 255.0
    out_a = alpha + dst_a * (1.0 - alpha)
    safe_a = np.maximum(out_a, 1e-5)
    comp = (src_rgb * alpha[:, :, None] + dst[:, :, :3] * (dst_a * (1.0 - alpha))[:, :, None]) / safe_a[:, :, None]
    canvas[by0:by1, bx0:bx1, :3] = np.clip(comp, 0, 255).astype(np.uint8)
    canvas[by0:by1, bx0:bx1, 3] = np.clip(out_a * 255.0, 0, 255).astype(np.uint8)


def paint_iron_pin(canvas: np.ndarray, cx: float, cy: float, radius: float) -> None:
    """Paint a matte weathered bronze-age iron peg/bolt (no shiny chrome)."""
    cv2.circle(canvas, (int(round(cx)), int(round(cy))), int(round(radius + 1.5)), (40, 30, 22, 255), -1, cv2.LINE_AA)
    cv2.circle(canvas, (int(round(cx)), int(round(cy))), int(round(radius)), (78, 66, 54, 255), -1, cv2.LINE_AA)
    cv2.circle(canvas, (int(round(cx - radius * 0.25)), int(round(cy - radius * 0.25))),
               max(1, int(round(radius * 0.35))), (132, 114, 92, 255), -1, cv2.LINE_AA)


def build_crane_parts() -> Tuple[np.ndarray, np.ndarray, np.ndarray, Dict]:
    # --- 1. crane_base.webp (tight cropped 116x112 final -> 232x224 supersampled) ---
    W2, H2 = 232, 224
    base2 = np.zeros((H2, W2, 4), dtype=np.uint8)
    # Shift up by 36px so there's zero wasted headroom above the hinge!
    dy = -36
    paint_timber_beam(base2, (22, 240 + dy), (210, 240 + dy), thickness=20, seed=2101)
    paint_timber_beam(base2, (42, 236 + dy), (108, 66 + dy), thickness=18, seed=2102)
    paint_timber_beam(base2, (188, 236 + dy), (114, 66 + dy), thickness=18, seed=2103)
    paint_timber_beam(base2, (112, 236 + dy), (112, 62 + dy), thickness=15, seed=2104)
    paint_timber_beam(base2, (58, 174 + dy), (170, 174 + dy), thickness=15, seed=2105)
    paint_timber_beam(base2, (82, 108 + dy), (142, 108 + dy), thickness=13, seed=2106)
    paint_timber_beam(base2, (64, 228 + dy), (152, 174 + dy), thickness=11, seed=2107)
    paint_timber_beam(base2, (162, 228 + dy), (74, 174 + dy), thickness=11, seed=2108)

    # Coiled hemp rope windlass drum
    for rx in range(84, 142, 5):
        cv2.line(base2, (rx, 152 + dy), (rx, 184 + dy), (122, 100, 68, 255), 4, cv2.LINE_AA)
        cv2.line(base2, (rx - 1, 154 + dy), (rx - 1, 172 + dy), (172, 148, 104, 255), 2, cv2.LINE_AA)
        cv2.line(base2, (rx + 1, 172 + dy), (rx + 1, 184 + dy), (72, 56, 36, 255), 2, cv2.LINE_AA)
    paint_timber_beam(base2, (80, 142 + dy), (80, 194 + dy), thickness=10, seed=2109)
    paint_timber_beam(base2, (144, 142 + dy), (144, 194 + dy), thickness=10, seed=2110)

    # Spoked wooden handwheel
    cv2.circle(base2, (62, 168 + dy), 26, (44, 30, 20, 255), 8, cv2.LINE_AA)
    cv2.circle(base2, (62, 168 + dy), 26, (120, 90, 58, 255), 4, cv2.LINE_AA)
    for ang in range(0, 360, 60):
        a = math.radians(ang)
        cv2.line(base2, (62, 168 + dy), (int(62 + 24 * math.cos(a)), int(168 + dy + 24 * math.sin(a))),
                 (96, 70, 46, 255), 4, cv2.LINE_AA)
    paint_iron_pin(base2, 62, 168 + dy, 6.5)

    # Top jib hinge bracket
    cv2.circle(base2, (112, 70 + dy), 16, (42, 32, 24, 255), -1, cv2.LINE_AA)
    cv2.circle(base2, (112, 70 + dy), 13, (84, 72, 58, 255), -1, cv2.LINE_AA)
    paint_iron_pin(base2, 112, 70 + dy, 6.5)
    for px, py in [(82, 108 + dy), (142, 108 + dy), (48, 238 + dy), (112, 238 + dy), (182, 238 + dy)]:
        paint_iron_pin(base2, px, py, 4.0)

    base2[:, :, :3] = add_oil_grain(base2[:, :, :3], base2[:, :, 3], strength=5.0, seed=2111, aniso_x=5, aniso_y=5)
    crane_base = np.array(Image.fromarray(clean_alpha_bleed(base2), "RGBA").resize((116, 112), Image.LANCZOS), dtype=np.uint8)
    crane_base = clean_alpha_bleed(crane_base, thresh=8)
    base_piv = [58.0, 104.0]
    base_hinge = [56.0, 17.0]

    # --- 2. crane_jib.webp (176x52 final) ---
    JW2, JH2 = 352, 104
    jib2 = np.zeros((JH2, JW2, 4), dtype=np.uint8)
    paint_timber_beam(jib2, (16, 58), (324, 42), thickness=16, seed=2201)
    paint_timber_beam(jib2, (34, 78), (318, 52), thickness=12, seed=2202)
    for t in [0.18, 0.42, 0.66, 0.86]:
        ux = 36 + (318 - 36) * t
        uy_top = 56 + (43 - 56) * t
        uy_bot = 76 + (52 - 76) * t
        paint_timber_beam(jib2, (ux, uy_top), (ux, uy_bot), thickness=8, seed=int(2210 + t * 100))
    paint_timber_beam(jib2, (86, 72), (154, 50), thickness=7, seed=2230)
    paint_timber_beam(jib2, (156, 66), (222, 47), thickness=7, seed=2231)

    cv2.line(jib2, (38, 46), (316, 33), (74, 58, 36, 255), 5, cv2.LINE_AA)
    cv2.line(jib2, (38, 45), (316, 32), (168, 144, 102, 255), 2, cv2.LINE_AA)

    cv2.circle(jib2, (318, 52), 18, (38, 29, 22, 255), -1, cv2.LINE_AA)
    cv2.circle(jib2, (318, 52), 15, (88, 76, 62, 255), -1, cv2.LINE_AA)
    cv2.circle(jib2, (318, 52), 11, (54, 46, 38, 255), 3, cv2.LINE_AA)
    paint_timber_beam(jib2, (296, 44), (324, 50), thickness=9, seed=2240)
    paint_iron_pin(jib2, 318, 52, 5.0)
    paint_iron_pin(jib2, 36, 58, 7.0)
    paint_iron_pin(jib2, 36, 76, 4.0)

    jib2[:, :, :3] = add_oil_grain(jib2[:, :, :3], jib2[:, :, 3], strength=4.8, seed=2250, aniso_x=9, aniso_y=3)
    crane_jib = np.array(Image.fromarray(clean_alpha_bleed(jib2), "RGBA").resize((176, 52), Image.LANCZOS), dtype=np.uint8)
    crane_jib = clean_alpha_bleed(crane_jib, thresh=8)
    jib_piv = [18.0, 29.0]
    jib_tip = [159.0, 26.0]

    # --- 3. crane_stone_block.webp (64x72 final) ---
    SW2, SH2 = 128, 144
    blk2 = np.zeros((SH2, SW2, 4), dtype=np.uint8)
    cv2.circle(blk2, (64, 16), 9, (40, 32, 24, 255), 5, cv2.LINE_AA)
    cv2.circle(blk2, (64, 16), 9, (124, 110, 92, 255), 2, cv2.LINE_AA)
    for sx, sy in [(32, 64), (96, 64), (48, 60), (80, 60)]:
        cv2.line(blk2, (64, 22), (sx, sy), (62, 48, 30, 255), 6, cv2.LINE_AA)
        cv2.line(blk2, (64, 22), (sx, sy), (166, 142, 98, 255), 3, cv2.LINE_AA)

    top_face = np.array([[22, 62], [54, 52], [108, 56], [82, 68]], dtype=np.int32)
    front_face = np.array([[22, 62], [82, 68], [82, 128], [22, 122]], dtype=np.int32)
    right_face = np.array([[82, 68], [108, 56], [106, 114], [82, 128]], dtype=np.int32)

    cv2.fillPoly(blk2, [top_face], (224, 198, 160, 255))
    cv2.fillPoly(blk2, [front_face], (188, 158, 122, 255))
    cv2.fillPoly(blk2, [right_face], (126, 100, 74, 255))

    rng = np.random.default_rng(2301)
    stone_mask = np.zeros((SH2, SW2), dtype=np.uint8)
    cv2.fillPoly(stone_mask, [top_face, front_face, right_face], 255)
    for _ in range(38):
        fx = int(rng.integers(24, 104))
        fy = int(rng.integers(56, 124))
        if stone_mask[fy, fx] == 0:
            continue
        fw = int(rng.integers(4, 14))
        fh = int(rng.integers(3, 8))
        delta = int(rng.integers(-22, 22))
        base_c = blk2[fy, fx, :3].astype(np.int32)
        c = tuple(int(np.clip(v + delta, 30, 245)) for v in base_c) + (255,)
        cv2.rectangle(blk2, (fx - fw // 2, fy - fh // 2), (fx + fw // 2, fy + fh // 2), c, -1)

    cv2.polylines(blk2, [top_face], True, (74, 56, 40, 255), 3, cv2.LINE_AA)
    cv2.polylines(blk2, [front_face], True, (62, 46, 32, 255), 3, cv2.LINE_AA)
    cv2.polylines(blk2, [right_face], True, (50, 38, 26, 255), 3, cv2.LINE_AA)
    cv2.line(blk2, (24, 63), (81, 68), (242, 220, 184, 255), 2, cv2.LINE_AA)
    cv2.line(blk2, (82, 68), (106, 57), (218, 190, 150, 255), 2, cv2.LINE_AA)

    for p0, p1 in [
        ((38, 59), (38, 124)), ((68, 63), (68, 127)),
        ((22, 92), (82, 97)), ((82, 97), (107, 86)),
        ((38, 59), (64, 54)), ((68, 63), (92, 55)),
    ]:
        cv2.line(blk2, p0, p1, (64, 48, 30, 255), 7, cv2.LINE_AA)
        cv2.line(blk2, p0, p1, (166, 140, 96, 255), 4, cv2.LINE_AA)
        cv2.line(blk2, (p0[0] - 1, p0[1] - 1), (p1[0] - 1, p1[1] - 1), (206, 182, 134, 255), 1, cv2.LINE_AA)

    blk2[:, :, :3] = add_oil_grain(blk2[:, :, :3], blk2[:, :, 3], strength=5.5, seed=2302, aniso_x=5, aniso_y=5)
    stone_block = np.array(Image.fromarray(clean_alpha_bleed(blk2), "RGBA").resize((64, 72), Image.LANCZOS), dtype=np.uint8)
    stone_block = clean_alpha_bleed(stone_block, thresh=8)

    parts_meta = {
        "crane_base": {
            "file": "crane_base.webp",
            "width": 116,
            "height": 112,
            "pivotPx": base_piv,
            "jibHingePx": base_hinge,
            "windlassCenterPx": [56.0, 65.0],
        },
        "crane_jib": {
            "file": "crane_jib.webp",
            "width": 176,
            "height": 52,
            "pivotPx": jib_piv,
            "tipPx": jib_tip,
            "lengthPx": round(math.hypot(jib_tip[0] - jib_piv[0], jib_tip[1] - jib_piv[1]), 2),
            "restAngleDeg": 0.0,
        },
        "crane_stone_block": {
            "file": "crane_stone_block.webp",
            "width": 64,
            "height": 72,
            "pivotPx": [32.0, 8.0],
            "tipPx": [32.0, 62.0],
            "lengthPx": 54.0,
        },
    }
    return crane_base, crane_jib, stone_block, parts_meta


def build_pack2_quarry() -> Dict:
    print("[Pack 2B] Building Crisp Inpainted L2 Quarry Stage BG & Articulated Cranes...")
    l2_base = load_rgba(SRC_HD2K / "l2_base_wild_2k.webp")
    quarry_s2 = load_rgba(SRC_HD2K / "zone_quarry_s2_2k.webp")

    comp = Image.fromarray(l2_base, "RGBA")
    comp.alpha_composite(Image.fromarray(quarry_s2, "RGBA"), (0, 230))
    stage_rgb = np.array(comp.crop((0, 140, 768, 572)).convert("RGB"), dtype=np.uint8)
    base_crop_rgb = l2_base[140:572, 0:768, :3].copy()
    H, W = stage_rgb.shape[:2]  # 432 x 768

    # Ultra-crisp crane removal WITHOUT dusty Telea blur!
    # Strategy:
    #   1. Trace ONLY the actual thin beams, ropes, hanging ring/weight, and dark windlass bases
    #      of Crane 1 & Crane 2 (leaving clean untouched terrain between the beams intact!).
    #   2. Above the distant ridge behind each crane, restore the genuine untouched mountain slopes
    #      from `l2_base_wild_2k` (strictly above the green hillside bush on Crane 1!).
    #   3. For horizontal meadow/wall strata behind the cranes, clone sharp genuine horizontal strips
    #      from right beside each crane (x=306..366 for Crane 1, x=498..532 for Crane 2), then run
    #      ONLY a tiny radius=3 Telea touch-up on the thin beam strokes!
    cleaned = stage_rgb.copy()

    # Build tight stroke-level masks around ONLY the actual beams/ropes/base of Crane 1 & Crane 2
    # Verified directly on quarry_cranes_zoom.png (3x grid):
    c1_strokes = np.zeros((H, W), dtype=np.uint8)
    for p0, p1, th in [
        ((232, 174), (253, 140), 10),   # rear strut + counterweight
        ((226, 174), (242, 176), 11),   # counterweight block
        ((246, 144), (294, 117), 12),   # upper jib spar
        ((254, 176), (294, 117), 12),   # main jib boom
        ((252, 138), (255, 184), 11),   # A-frame left upright
        ((255, 144), (274, 184), 11),   # A-frame right leg
        ((244, 166), (272, 166), 8),    # cross bar
        ((294, 118), (294, 166), 7),    # vertical cable
    ]:
        cv2.line(c1_strokes, p0, p1, 255, thickness=th)
    cv2.circle(c1_strokes, (293, 164), 10, 255, -1)  # hanging iron ring
    cv2.ellipse(c1_strokes, (278, 190), (16, 6), 0, 0, 360, 255, -1)  # small base rubble shadow

    c2_strokes = np.zeros((H, W), dtype=np.uint8)
    for p0, p1, th in [
        ((428, 176), (452, 136), 11),   # rear strut + windlass
        ((424, 162), (446, 176), 16),   # rear windlass box
        ((448, 138), (486, 116), 12),   # upper jib spar
        ((456, 170), (486, 116), 12),   # main jib boom
        ((450, 134), (452, 185), 11),   # A-frame left upright
        ((454, 142), (472, 182), 11),   # A-frame right leg
        ((486, 118), (486, 158), 7),    # vertical cable
    ]:
        cv2.line(c2_strokes, p0, p1, 255, thickness=th)
    cv2.circle(c2_strokes, (486, 156), 9, 255, -1)  # hanging weight

    # 1. Restore untouched distant mountains from l2_base_wild_2k ONLY on the upper mountain/sky band:
    #    Crane 1: y <= 125 (strictly above the green bush in l2_base!)
    #    Crane 2: y <= 151 (pure clean blue-grey mountain slope in l2_base, covering any speck!)
    #    Also cover tiny 4px crane-jib speck near (460, 140)
    cv2.circle(c2_strokes, (460, 140), 7, 255, -1)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    mtn_mask = ((c1_strokes > 0) & (yy <= 125)) | ((c2_strokes > 0) & (yy <= 151))
    mtn_f = cv2.GaussianBlur(mtn_mask.astype(np.float32), (5, 5), 1.2)
    cleaned = np.clip(
        cleaned.astype(np.float32) * (1.0 - mtn_f[:, :, None]) +
        base_crop_rgb.astype(np.float32) * mtn_f[:, :, None],
        0, 255
    ).astype(np.uint8)

    # 2. Horizontal crisp texture patch replacement across the middle meadow & dark quarry wall!
    donor = cleaned.copy()
    # Meadow + distant ridge haze behind Crane 1 (y=124..172, x=224..304) cloned cleanly from x=306..386!
    meadow_src = stage_rgb[124:172, 306:386].copy()  # 48x80 clean golden-olive valley + ridge!
    donor[124:172, 224:304] = meadow_src[:, ::-1]

    # Crane 2 dark quarry back wall (y=150..183, x=422..498): smooth horizontal crossfade between
    # clean left wall (x=394..424) and clean right wall (x=496..534) so ZERO vertical seam appears!
    wl = cv2.resize(stage_rgb[150:183, 396:422], (76, 33), interpolation=cv2.INTER_CUBIC).astype(np.float32)
    wr = cv2.resize(stage_rgb[150:183, 496:528], (76, 33), interpolation=cv2.INTER_CUBIC).astype(np.float32)
    ramp = np.linspace(0.0, 1.0, 76, dtype=np.float32)[None, :, None]
    ramp = ramp * ramp * (3.0 - 2.0 * ramp)
    wall_patch = np.clip(wl * (1.0 - ramp) + wr * ramp, 0, 255).astype(np.uint8)
    donor[150:183, 422:498] = wall_patch

    # Apply donor across the thin crane stroke masks (plus the small haze strip on Crane 1 ridge y=124..136)
    c1_ridge = (xx >= 242) & (xx <= 300) & (yy >= 124) & (yy <= 137)
    patch_region = (((c1_strokes > 0) & (yy >= 124) & (yy <= 171)) | c1_ridge |
                    ((c2_strokes > 0) & (yy >= 150) & (yy <= 182)))
    patch_f = cv2.GaussianBlur(patch_region.astype(np.float32), (7, 7), 1.8)
    cleaned = np.clip(
        cleaned.astype(np.float32) * (1.0 - patch_f[:, :, None]) +
        donor.astype(np.float32) * patch_f[:, :, None],
        0, 255
    ).astype(np.uint8)

    # 3. Tiny radius=4 Telea inpaint ONLY on the remaining thin cliff-top base anchor legs
    rem_mask = np.where(
        ((c1_strokes > 0) & (yy > 170)) | ((c2_strokes > 0) & (yy > 180)),
        255, 0
    ).astype(np.uint8)
    cleaned = inpaint_rgb(cleaned, rem_mask, radius=4, blend_ns=0.4)
    cleaned = add_oil_grain(cleaned, cv2.bitwise_or(c1_strokes, c2_strokes), strength=2.6, seed=2400, aniso_x=7, aniso_y=3)

    crane_base, crane_jib, crane_block, parts_meta = build_crane_parts()

    save_webp(cleaned, OUT_COMP / "quarry_stage_bg.webp", lossless=False, quality=94)
    save_webp(crane_base, OUT_COMP / "crane_base.webp", lossless=True)
    save_webp(crane_jib, OUT_COMP / "crane_jib.webp", lossless=True)
    save_webp(crane_block, OUT_COMP / "crane_stone_block.webp", lossless=True)

    def make_crane_placement(bx: float, by: float, scale: float, default_deg: float, pit_y: float):
        bp = parts_meta["crane_base"]["pivotPx"]
        bh = parts_meta["crane_base"]["jibHingePx"]
        hx = round(bx + (bh[0] - bp[0]) * scale, 2)
        hy = round(by + (bh[1] - bp[1]) * scale, 2)
        jib_len_stage = round(parts_meta["crane_jib"]["lengthPx"] * scale, 2)
        return {
            "basePosStagePx": [bx, by],
            "scale": scale,
            "hingePosStagePx": [hx, hy],
            "jibLengthStagePx": jib_len_stage,
            "defaultJibAngleDeg": default_deg,
            "jibMinAngleDeg": -54.0,
            "jibMaxAngleDeg": -18.0,
            "quarryPitBottomY": pit_y,
            "liftMinCablePx": 22.0,
            "liftMaxCablePx": round(pit_y - (hy - jib_len_stage * math.sin(math.radians(abs(default_deg)))) - 32.0, 2),
        }

    meta = {
        "version": 1,
        "sources": [
            "assets/scenes_e/bronze_land_cinema_exp/hd2k/l2_base_wild_2k.webp",
            "assets/scenes_e/bronze_land_cinema_exp/hd2k/zone_quarry_s2_2k.webp",
        ],
        "stageBgFile": "quarry_stage_bg.webp",
        "stageSize": [W, H],
        "stageCropIn2k": [0, 140, W, H],
        "parts": parts_meta,
        "crane1": make_crane_placement(264.0, 186.0, 0.62, -38.0, 368.0),
        "crane2": make_crane_placement(460.0, 185.0, 0.60, -40.0, 356.0),
    }
    with open(OUT_COMP / "crane_meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    print(f"  -> quarry_stage_bg.webp ({W}x{H}), crane_base/jib/stone_block + crane_meta.json written.")
    return meta


# ===========================================================================
# PACK 2C: L3 Left Cargo Stall Canvas Awning
# ===========================================================================

def build_pack2_awning() -> Dict:
    print("[Pack 2C] Isolating L3 Left Cargo Stall Canvas Awning (pure cloth, wooden post removed)...")
    l3 = load_rgb(SRC_L3_CLEAN / "base.webp")
    H, W = l3.shape[:2]  # 756 x 1344
    assert (W, H) == (1344, 756)

    # Tight polygon tracing ONLY pure cream canvas roof & scalloped valance!
    # Trims out the tiny dark diagonal brace notch on the bottom-right valance (x=218..233, y=322..334)!
    awning_poly = np.array([
        [0, 259], [36, 263], [72, 268], [104, 266], [132, 260],
        [142, 265], [164, 279], [194, 292], [224, 301], [242, 303],
        [248, 308], [250, 326], [242, 328], [233, 321], [226, 323],
        [218, 328], [204, 333], [178, 337], [152, 336], [134, 340],
        [120, 339], [118, 320], [108, 317], [95, 316], [72, 309],
        [44, 297], [20, 281], [0, 264],
    ], dtype=np.int32)

    poly_mask = np.zeros((H, W), dtype=np.uint8)
    cv2.fillPoly(poly_mask, [awning_poly], 255)

    # Cleanly inpaint pure sunlit cream linen over the overlapping front-left wooden post head
    # at x=94..109, y=300..320 (so NO brown wooden post stub flaps with the Verlet cloth!)
    work_rgb = l3.copy()
    post_head_mask = np.zeros((H, W), dtype=np.uint8)
    cv2.rectangle(post_head_mask, (94, 300), (109, 320), 255, -1)
    post_head_mask = cv2.bitwise_and(post_head_mask, poly_mask)

    # Also detect any dark brown timber pixels right inside the valance lower-right notch
    rgb_f = work_rgb.astype(np.float32)
    lum = 0.299 * rgb_f[:, :, 0] + 0.587 * rgb_f[:, :, 1] + 0.114 * rgb_f[:, :, 2]
    yy, xx = np.mgrid[0:H, 0:W]
    right_notch = (xx >= 216) & (xx <= 236) & (yy >= 318) & (yy <= 336) & (lum < 115) & (poly_mask > 0)

    # Inpaint post head using ONLY clean sunlit canvas pixels inside poly_mask (temporarily fill
    # outside poly_mask with cream linen so dark timber underside shadow NEVER bleeds upward!)
    inpaint_post = cv2.dilate(post_head_mask, np.ones((3, 3), np.uint8), iterations=1)
    inpaint_post = cv2.bitwise_and(inpaint_post, poly_mask)
    if np.any(inpaint_post):
        isolated_rgb = work_rgb.copy()
        isolated_rgb[poly_mask == 0] = (206, 184, 144)
        isolated_rgb = inpaint_rgb(isolated_rgb, inpaint_post, radius=6, blend_ns=0.45)
        isolated_rgb = add_oil_grain(isolated_rgb, inpaint_post, strength=3.0, seed=3101, aniso_x=7, aniso_y=3)
        work_rgb = np.where((inpaint_post > 0)[:, :, None], isolated_rgb, work_rgb)

    # Trim dark wood pixels along outer 3px perimeter + right diagonal brace notch
    eroded = cv2.erode(poly_mask, np.ones((5, 5), np.uint8), iterations=1)
    border_band = (poly_mask > 0) & (eroded == 0)
    work_f = work_rgb.astype(np.float32)
    work_lum = 0.299 * work_f[:, :, 0] + 0.587 * work_f[:, :, 1] + 0.114 * work_f[:, :, 2]
    dark_wood = (border_band & (work_lum < 95)) | right_notch

    clean_mask = poly_mask.copy()
    clean_mask[dark_wood] = 0

    n_l, lbls, stats, _ = cv2.connectedComponentsWithStats(clean_mask, connectivity=8)
    best = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    clean_mask = np.where(lbls == best, 255, 0).astype(np.uint8)

    alpha_f = feather_mask(clean_mask.astype(np.float32) / 255.0, sigma=0.75)
    full_rgba = np.dstack([work_rgb, np.clip(alpha_f * 255.0, 0, 255).astype(np.uint8)])

    ys, xs = np.where(full_rgba[:, :, 3] > 8)
    x0 = max(0, int(xs.min()))
    y0 = max(0, int(ys.min()) - 2)
    x1 = min(W, int(xs.max()) + 3)
    y1 = min(H, int(ys.max()) + 3)
    crop = clean_alpha_bleed(full_rgba[y0:y1, x0:x1].copy(), thresh=10)
    cw, ch = crop.shape[1], crop.shape[0]

    save_webp(crop, OUT_COMP / "l3_stall_awning_cloth.webp", lossless=True)

    post_pins_scene = {
        "leftWallPin": [0.0, 260.0],
        "rearPeakPostPin": [132.0, 260.0],
        "frontLeftPostPin": [102.0, 316.0],
        "frontRightPostPin": [242.0, 304.0],
    }
    post_pins_local = {
        k: [round(px - x0, 2), round(py - y0, 2)]
        for k, (px, py) in post_pins_scene.items()
    }
    post_pins_norm = {
        k: [round((px - x0) / max(cw - 1, 1), 4), round((py - y0) / max(ch - 1, 1), 4)]
        for k, (px, py) in post_pins_scene.items()
    }

    valance_pts_scene = [[120, 339], [152, 336], [178, 337], [204, 333], [226, 323], [248, 326]]
    valance_norm = [
        [round((px - x0) / max(cw - 1, 1), 4), round((py - y0) / max(ch - 1, 1), 4)]
        for px, py in valance_pts_scene
    ]

    meta = {
        "version": 1,
        "source": "assets/scenes_e/bronze_land_cinema_exp/l3_river_clean/base.webp",
        "file": "l3_stall_awning_cloth.webp",
        "sceneSize": [W, H],
        "awningRectInScene": [int(x0), int(y0), int(cw), int(ch)],
        "postPinsScenePx": post_pins_scene,
        "postPinsLocalPx": post_pins_local,
        "postPinsNorm": post_pins_norm,
        "valanceBottomEdgeNorm": valance_norm,
    }
    with open(OUT_COMP / "awning_meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    print(f"  -> l3_stall_awning_cloth.webp ({cw}x{ch}) at scene rect {[x0, y0, cw, ch]} + awning_meta.json written.")
    return meta


def main() -> None:
    build_pack1_puppet()
    build_pack2_ship()
    build_pack2_quarry()
    build_pack2_awning()
    print("\nALL PACKS BUILT SUCCESSFULLY.")


if __name__ == "__main__":
    main()
