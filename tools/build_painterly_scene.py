#!/usr/bin/env python3
"""
Starfire (《星火》) Style E — Cloud Painterly 2.5D Asset Pipeline
================================================================
Zero 3D modeling, pure-CPU cloud pipeline designed for localized AI painting
workflows (such as Nano Banana 3):

  Input  : raw_scenes/<scene>/
             - base_wild.(png|webp|jpg)
             - edit_<zone_id>.(png|webp|jpg)
             - zone_config.json
  Output : assets/scenes_e/<scene>/
             - base_wild.webp
             - base_wild_depth.png        (RG16 lossless 16-bit depth, NEAREST)
             - base_wild_normal.webp      (Soft edge-preserving painterly normal)
             - base_wild_emissive.webp    (Pure black: 0 artificial lights in wild)
             - water_mask.webp            (R=coverage, G=depth, B=shoreFoam)
             - zone_<id>.webp             (Tight-cropped RGBA zero-seam patch)
             - zone_<id>_depth.png        (RG16 lossless depth + alpha mask)
             - zone_<id>_normal.webp      (Soft normal + alpha mask)
             - zone_<id>_emissive.webp    (Warm windows/furnaces/braziers + alpha)
             - zone_<id>_water.webp       (Optional replacement water mask for bridges/harbors)
             - scene_manifest.json        (Coords, zOrder, civ_data IDs, FX & ship path)

Usage:
  python3 tools/build_painterly_scene.py
  python3 tools/build_painterly_scene.py --input raw_scenes/bronze_land --output assets/scenes_e/bronze_land
"""

import argparse
import json
import math
import os
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


# ============================================================================
# Image I/O & RG16 Helpers
# ============================================================================

def find_image(folder: Path, stem: str) -> Path:
    """Resolve raw image by stem across png/webp/jpg/jpeg."""
    p = folder / stem
    if p.is_file():
        return p
    for ext in (".png", ".webp", ".jpg", ".jpeg"):
        cand = folder / f"{stem}{ext}"
        if cand.is_file():
            return cand
    raise FileNotFoundError(f"Could not find image '{stem}' in {folder}")


def load_rgb(path: Path, target_size=None) -> np.ndarray:
    im = Image.open(path).convert("RGB")
    if target_size is not None and im.size != target_size:
        print(f"  [warn] Resizing {path.name} from {im.size} to {target_size}")
        im = im.resize(target_size, Image.Resampling.LANCZOS)
    return np.asarray(im, dtype=np.uint8)


def save_webp(arr: np.ndarray, path: Path, quality: int = 92, lossless: bool = False):
    mode = "RGBA" if arr.ndim == 3 and arr.shape[2] == 4 else "RGB"
    Image.fromarray(arr, mode=mode).save(
        path, format="WEBP", quality=quality, lossless=lossless, method=4
    )


def encode_rg16(depth_norm: np.ndarray, alpha: np.ndarray = None) -> np.ndarray:
    """Encode float depth in [0, 1] (0=near, 1=far) into lossless RG16 (R=high, G=low)."""
    d16 = np.clip(np.round(depth_norm * 65535.0), 0, 65535).astype(np.uint16)
    r = (d16 >> 8).astype(np.uint8)
    g = (d16 & 0xFF).astype(np.uint8)
    b = np.zeros_like(r, dtype=np.uint8)
    if alpha is None:
        return np.stack([r, g, b], axis=-1)
    a8 = np.clip(np.round(alpha * 255.0), 0, 255).astype(np.uint8)
    return np.stack([r, g, b, a8], axis=-1)


def rasterize_polygon(poly_norm, w: int, h: int) -> np.ndarray:
    pts = np.array([[round(x * (w - 1)), round(y * (h - 1))] for x, y in poly_norm], dtype=np.int32)
    mask = np.zeros((h, w), dtype=np.uint8)
    cv2.fillPoly(mask, [pts], 1)
    return mask


def smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / max(edge1 - edge0, 1e-6), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def fast_macro_bilateral(arr_f32: np.ndarray, scale: float = 0.5, d: int = 9, sc: float = 0.06, ss: float = 10.0) -> np.ndarray:
    """Fast edge-preserving smoothing at half resolution for silky macro 2.5D volumes."""
    h, w = arr_f32.shape[:2]
    sw, sh = max(16, int(w * scale)), max(16, int(h * scale))
    small = cv2.resize(arr_f32, (sw, sh), interpolation=cv2.INTER_AREA)
    filt = cv2.bilateralFilter(small, d=d, sigmaColor=sc, sigmaSpace=ss)
    return cv2.resize(filt, (w, h), interpolation=cv2.INTER_LINEAR)


# ============================================================================
# Stage 1: Alignment, Exposure/WB Matching & Zero-Seam Differential Cropping
# ============================================================================

def micro_register_edit(base_rgb: np.ndarray, edit_rgb: np.ndarray, roi_mask: np.ndarray):
    """
    Estimate sub-pixel/few-pixel global translation drift strictly on unchanged
    background pixels outside the zone ROI, and correct if > 0.15px.
    """
    bg = (roi_mask == 0).astype(np.float32)
    bg_eroded = cv2.erode(bg, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)))
    gb = cv2.cvtColor(base_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) * bg_eroded
    ge = cv2.cvtColor(edit_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) * bg_eroded
    (dx, dy), response = cv2.phaseCorrelate(gb, ge)
    shift_mag = math.hypot(dx, dy)
    warped = edit_rgb
    applied = (0.0, 0.0)
    if 0.15 < shift_mag < 12.0 and response > 0.25:
        M = np.array([[1.0, 0.0, -dx], [0.0, 1.0, -dy]], dtype=np.float32)
        h, w = base_rgb.shape[:2]
        warped = cv2.warpAffine(
            edit_rgb, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
        )
        applied = (-dx, -dy)
    return warped, (float(dx), float(dy)), applied


def align_outer_ring_color(
    base_rgb: np.ndarray,
    edit_rgb: np.ndarray,
    roi_mask: np.ndarray,
    diff_hi: float,
):
    """
    Eliminate 1%–3% global AI exposure / white-balance drift by fitting a robust
    per-channel affine transform on the unchanged outer feather ring surrounding
    the edited structures.
    """
    base_lab = cv2.cvtColor(base_rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    edit_lab = cv2.cvtColor(edit_rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    raw_dE = np.linalg.norm(edit_lab - base_lab, axis=2)

    fg_seed = ((raw_dE > diff_hi) & (roi_mask > 0)).astype(np.uint8)
    fg_seed = cv2.morphologyEx(fg_seed, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))

    inner_dil = cv2.dilate(fg_seed, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (19, 19)))
    outer_dil = cv2.dilate(fg_seed, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (75, 75)))
    ring = (outer_dil > 0) & (inner_dil == 0) & (raw_dE < 14.0)

    if ring.sum() < 400:
        roi_dil = cv2.dilate(roi_mask.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (45, 45)))
        ring = (roi_dil > 0) & (fg_seed == 0) & (raw_dE < 12.0)

    aligned = edit_rgb.astype(np.float32).copy()
    gains, biases = [], []
    if ring.sum() >= 200:
        b_px = base_rgb[ring].astype(np.float32)
        e_px = edit_rgb[ring].astype(np.float32)
        for c in range(3):
            b_lo, b_med, b_hi = np.percentile(b_px[:, c], [15, 50, 85])
            e_lo, e_med, e_hi = np.percentile(e_px[:, c], [15, 50, 85])
            span_e = max(e_hi - e_lo, 8.0)
            span_b = max(b_hi - b_lo, 8.0)
            gain = float(np.clip(span_b / span_e, 0.92, 1.08))
            bias = float(np.clip(b_med - gain * e_med, -14.0, 14.0))
            aligned[..., c] = aligned[..., c] * gain + bias
            gains.append(round(gain, 4))
            biases.append(round(bias, 2))
    else:
        gains = [1.0, 1.0, 1.0]
        biases = [0.0, 0.0, 0.0]

    aligned_u8 = np.clip(np.round(aligned), 0, 255).astype(np.uint8)
    bg_median_dE = float(np.median(raw_dE[ring])) if ring.sum() > 0 else 0.0
    return aligned_u8, {"gains": gains, "biases": biases, "ringMedianDeltaE": round(bg_median_dE, 2)}


def compute_soft_diff_alpha(
    base_rgb: np.ndarray,
    aligned_rgb: np.ndarray,
    roi_mask: np.ndarray,
    diff_lo: float,
    diff_hi: float,
    feather_px: int,
    fill_holes: bool = False,
) -> np.ndarray:
    """
    Build zero-seam alpha matte combining:
      - Lab perceptual difference (preserving subtle shadows & ground contact)
      - Morphological opening/closing denoising (eliminating out-of-zone noise)
      - Soft feathered ROI gate + feathered outer halo (0% rectangular seam)
    """
    base_lab = cv2.cvtColor(base_rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    edit_lab = cv2.cvtColor(aligned_rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    dE = np.linalg.norm(edit_lab - base_lab, axis=2)

    roi_k = max(5, (feather_px * 2) | 1)
    roi_soft = cv2.GaussianBlur(roi_mask.astype(np.float32), (roi_k, roi_k), feather_px * 0.48)

    core = ((dE > (diff_lo + diff_hi) * 0.5) & (roi_mask > 0)).astype(np.uint8)
    core = cv2.morphologyEx(core, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    core = cv2.morphologyEx(core, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17)))

    num, labels, stats, _ = cv2.connectedComponentsWithStats(core)
    cleaned = np.zeros_like(core)
    for i in range(1, num):
        if stats[i, cv2.CC_STAT_AREA] >= 120:
            cleaned[labels == i] = 1

    if fill_holes and cleaned.any():
        # Seal internal color-coincident voids (e.g. wonder sandstone overlapping temple sandstone)
        closed_outer = cv2.morphologyEx(cleaned, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (45, 45)))
        contours, _ = cv2.findContours(closed_outer, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        filled = np.zeros_like(cleaned)
        cv2.drawContours(filled, contours, -1, 1, thickness=cv2.FILLED)
        cleaned = (filled & (roi_mask > 0)).astype(np.uint8)

    halo_rad = max(9, int(feather_px * 1.6)) | 1
    neighborhood = cv2.dilate(cleaned, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (halo_rad, halo_rad)))

    f_k = max(5, (feather_px * 2) | 1)
    core_dil = cv2.dilate(cleaned, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    core_soft = cv2.GaussianBlur(core_dil.astype(np.float32), (f_k, f_k), feather_px * 0.36)
    shadow_apron = smoothstep(diff_lo * 0.72, diff_hi * 0.85, dE) * neighborhood.astype(np.float32)
    shadow_apron = cv2.GaussianBlur(shadow_apron, (7, 7), 1.8)

    alpha = np.maximum(core_soft, shadow_apron)
    inner_solid = cv2.erode(cleaned, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))).astype(np.float32)
    alpha = np.maximum(alpha, inner_solid)
    alpha = np.clip(alpha * roi_soft, 0.0, 1.0)
    alpha[alpha < 0.008] = 0.0
    return alpha


# ============================================================================
# Stage 2: Automatic Water Segmentation, 2.5D Depth, Normal & Emissive
# ============================================================================

def build_river_flowmap(w: int, h: int, flow_pts: list) -> np.ndarray:
    """
    Build a smooth 2D downstream unit flow vector field (h, w, 2) in [-1, 1]
    following the S-curved river spline (Catmull-Rom resampled).
    `flow_pts` is ordered UPSTREAM->DOWNSTREAM in normalized [u, v] coordinates.
    """
    if not flow_pts or len(flow_pts) < 2:
        fx = np.full((h, w), -0.84, dtype=np.float32)
        fy = np.full((h, w),  0.54, dtype=np.float32)
        return np.stack([fx, fy], axis=-1)

    pts = np.array([[float(p["u"]) if isinstance(p, dict) else float(p[0]),
                     float(p["v"]) if isinstance(p, dict) else float(p[1])] for p in flow_pts], dtype=np.float32)
    # Dense Catmull-Rom sampling along the river centerline
    n_seg = len(pts) - 1
    samples = []
    for seg in range(n_seg):
        p0 = pts[max(0, seg - 1)]
        p1 = pts[seg]
        p2 = pts[min(n_seg, seg + 1)]
        p3 = pts[min(n_seg, seg + 2)]
        for k in range(16):
            t = k / 16.0
            t2, t3 = t * t, t * t * t
            pt = 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)
            samples.append(pt)
    samples.append(pts[-1])
    samples = np.array(samples, dtype=np.float32)  # (M, 2) in [0..1]
    px_pts = np.stack([samples[:, 0] * w, samples[:, 1] * h], axis=-1)

    # Tangent vector in pixel space (points along flow_pts order: UPSTREAM -> DOWNSTREAM)
    tangents = np.zeros_like(px_pts)
    tangents[1:-1] = px_pts[2:] - px_pts[:-2]
    tangents[0] = px_pts[1] - px_pts[0]
    tangents[-1] = px_pts[-1] - px_pts[-2]
    t_len = np.hypot(tangents[:, 0], tangents[:, 1])[:, None]
    tangents /= np.maximum(t_len, 1e-4)

    # Fast quarter-res nearest-centerline projection + wide Gaussian smoothing for graceful curve bending
    sw, sh = max(64, w // 4), max(36, h // 4)
    gx = (np.arange(sw, dtype=np.float32) + 0.5) * (w / sw)
    gy = (np.arange(sh, dtype=np.float32) + 0.5) * (h / sh)
    xx, yy = np.meshgrid(gx, gy)  # (sh, sw)

    # Vectorized chunked distance to M centerline points
    d2 = (xx[..., None] - px_pts[None, None, :, 0]) ** 2 + (yy[..., None] - px_pts[None, None, :, 1]) ** 2
    # Soft Gaussian weighted average over nearest spline neighborhood (eliminates sharp Voronoï creases at bends!)
    min_d2 = d2.min(axis=-1, keepdims=True)
    sigma2 = (max(w, h) * 0.032) ** 2
    wts = np.exp(-(d2 - min_d2) / (2.0 * sigma2))
    wts /= np.maximum(wts.sum(axis=-1, keepdims=True), 1e-6)
    fx_s = (wts * tangents[None, None, :, 0]).sum(axis=-1).astype(np.float32)
    fy_s = (wts * tangents[None, None, :, 1]).sum(axis=-1).astype(np.float32)

    fx_s = cv2.GaussianBlur(fx_s, (15, 15), 4.0)
    fy_s = cv2.GaussianBlur(fy_s, (15, 15), 4.0)
    fx = cv2.resize(fx_s, (w, h), interpolation=cv2.INTER_LINEAR)
    fy = cv2.resize(fy_s, (w, h), interpolation=cv2.INTER_LINEAR)
    flen = np.hypot(fx, fy)
    fx /= np.maximum(flen, 1e-4)
    fy /= np.maximum(flen, 1e-4)
    return np.stack([fx, fy], axis=-1)


def extract_water_mask(rgb: np.ndarray, water_cfg: dict, flowmap_xy: np.ndarray = None) -> np.ndarray:
    """
    Extract RGB water mask + Curve-Following Flowmap:
      R = smooth water coverage [0..1]
      G = downstream flowX * speed * 0.5 + 0.5  (0.5 = 0, 1.0 = +X right, 0.0 = -X left)
      B = downstream flowY * speed * 0.5 + 0.5  (0.5 = 0, 1.0 = +Y down,  0.0 = -Y up)
    Length of decoded (G,B)*2-1 smoothly encodes shoreline boundary-layer speed [0.35..1.0].
    """
    h, w = rgb.shape[:2]
    r = rgb[..., 0].astype(np.float32)
    g = rgb[..., 1].astype(np.float32)
    b = rgb[..., 2].astype(np.float32)
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    hue = hsv[..., 0].astype(np.float32)
    sat = hsv[..., 1].astype(np.float32)
    val = hsv[..., 2].astype(np.float32)

    hue_ok = (hue >= 46) & (hue <= 126) & (sat >= 18) & (val >= 24) & (val <= 228)
    cool_ok = (b > r * 0.74) & (g > r * 0.88) & (val >= 24) & (val <= 232)
    glint_ok = (g > r * 0.94) & (b > r * 0.70) & (val > 135) & (sat < 85)
    raw = (hue_ok | cool_ok | glint_ok).astype(np.uint8)

    y_min = int(h * water_cfg.get("yMin", 0.50))
    raw[:y_min, :] = 0
    if "corridorPolygon" in water_cfg:
        corr = rasterize_polygon(water_cfg["corridorPolygon"], w, h)
        c_dil = int(water_cfg.get("corridorDilate", 41)) | 1
        if c_dil > 1:
            corr = cv2.dilate(corr, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (c_dil, c_dil)))
        raw &= corr
    if "corridorPolygons" in water_cfg:
        corr = np.zeros((h, w), dtype=np.uint8)
        for poly in water_cfg["corridorPolygons"]:
            corr |= rasterize_polygon(poly, w, h)
        c_dil = int(water_cfg.get("corridorDilate", 15)) | 1
        if c_dil > 1:
            corr = cv2.dilate(corr, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (c_dil, c_dil)))
        raw &= corr

    close_k = int(water_cfg.get("closeKernel", 11)) | 1
    open_k = int(water_cfg.get("openKernel", 7)) | 1
    raw = cv2.morphologyEx(raw, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (close_k, close_k)))
    raw = cv2.morphologyEx(raw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (open_k, open_k)))

    min_area = int(water_cfg.get("minArea", 500))
    num, labels, stats, _ = cv2.connectedComponentsWithStats(raw)
    clean = np.zeros_like(raw)
    for i in range(1, num):
        if stats[i, cv2.CC_STAT_AREA] >= min_area:
            clean[labels == i] = 1

    max_hole = int(water_cfg.get("maxHoleArea", 700))
    inv = (1 - clean).astype(np.uint8)
    num_h, lab_h, st_h, _ = cv2.connectedComponentsWithStats(inv)
    for i in range(1, num_h):
        if st_h[i, cv2.CC_STAT_AREA] < max_hole:
            clean[lab_h == i] = 1

    dist = cv2.distanceTransform(clean, cv2.DIST_L2, 5)
    max_d = max(float(np.percentile(dist[clean > 0], 95)) if clean.any() else 1.0, 12.0)
    shore_speed = np.clip(0.32 + 0.68 * (dist / max(max_d * 0.55, 8.0)), 0.32, 1.0)
    shore_speed = cv2.GaussianBlur(shore_speed.astype(np.float32), (11, 11), 3.0)

    cov = cv2.GaussianBlur(clean.astype(np.float32), (7, 7), 1.6)
    if flowmap_xy is None:
        fx = np.full((h, w), -0.84, dtype=np.float32)
        fy = np.full((h, w),  0.54, dtype=np.float32)
    else:
        fx = flowmap_xy[..., 0]
        fy = flowmap_xy[..., 1]

    g_ch = np.clip(fx * shore_speed * 0.5 + 0.5, 0.0, 1.0)
    b_ch = np.clip(fy * shore_speed * 0.5 + 0.5, 0.0, 1.0)
    out = np.stack([cov, g_ch, b_ch], axis=-1)
    return np.clip(np.round(out * 255.0), 0, 255).astype(np.uint8)


def soften_static_water_foam(rgb: np.ndarray, water_mask_rgb: np.ndarray) -> np.ndarray:
    """
    Gently remove frozen static bright-white mid-stream rapids/foam streaks painted into
    the static base/river albedo so live shader Flowmap advection & flowing ripples don't
    fight motionless painted white streaks. Preserves all dark bridge shadows, reflections,
    rocks, piers, and shoreline detail 100%!
    """
    w_bin = (water_mask_rgb[..., 0] > 185).astype(np.uint8)
    if w_bin.sum() < 200:
        return rgb
    # Keep a 4px shoreline margin untouched so rocky foam right against boulders/piers stays crisp
    interior = cv2.erode(w_bin, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    sat = hsv[..., 1].astype(np.float32)
    lum = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)

    # Estimate local non-foam emerald water brightness via 25px eroded-then-smoothed envelope
    # (morphology OPEN suppresses narrow bright white foam streaks while preserving smooth shadows & reflections!)
    local_base_lum = cv2.morphologyEx(lum, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17)))
    local_base_lum = cv2.GaussianBlur(local_base_lum, (15, 15), 4.0)

    # Narrow bright low-saturation frozen foam streaks standing out sharply above local water tone
    excess = lum - local_base_lum
    foam_mask = (
        (interior > 0)
        & (excess > 16.0)
        & (lum > 102.0)
        & (sat < 105.0)
    ).astype(np.uint8)

    if foam_mask.sum() < 10:
        return rgb

    # Dilate by 2px so white halo fringes around frozen foam streaks are cleanly replaced too
    foam_dil = cv2.dilate(foam_mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))) & interior
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    inpainted_bgr = cv2.inpaint(bgr, foam_dil * 255, 6, cv2.INPAINT_TELEA)
    inpainted_rgb = cv2.cvtColor(inpainted_bgr, cv2.COLOR_BGR2RGB).astype(np.float32)

    # Smooth feathered blend (86% replacement -> eliminates frozen look while retaining subtle oil brush grain!)
    blend = cv2.GaussianBlur(foam_dil.astype(np.float32), (9, 9), 2.2) * 0.88
    out = rgb.astype(np.float32) * (1.0 - blend[..., None]) + inpainted_rgb * blend[..., None]
    return np.clip(np.round(out), 0, 255).astype(np.uint8)


def extract_wind_mask(
    rgb: np.ndarray,
    water_mask_rgb: np.ndarray,
    horizon_y: float = 0.135,
    mode: str = "wild",
    wind_cfg: dict = None,
) -> np.ndarray:
    """
    Extract organic wind-sway mask (RGB):
      R = foliage / olive tree canopy / riverbank reed sway weight [0..1]
      G = golden wheat-field wave weight [0..1] (active in 'farm' zone)
      B = 0
    Stone walls, bare rock cliffs, open water, and sky strictly stay 0!
    """
    wind_cfg = wind_cfg or {}
    h, w = rgb.shape[:2]
    r = rgb[..., 0].astype(np.float32)
    g = rgb[..., 1].astype(np.float32)
    b = rgb[..., 2].astype(np.float32)
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    hue = hsv[..., 0].astype(np.float32)
    sat = hsv[..., 1].astype(np.float32)
    val = hsv[..., 2].astype(np.float32)

    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    below_horizon = smoothstep(horizon_y + 0.03, horizon_y + 0.11, yy)
    w_cov = water_mask_rgb[..., 0].astype(np.float32) / 255.0 if water_mask_rgb is not None else np.zeros((h, w), np.float32)
    not_water = 1.0 - smoothstep(0.18, 0.45, w_cov)

    foliage = np.zeros((h, w), dtype=np.float32)
    wheat = np.zeros((h, w), dtype=np.float32)

    if mode in ("wild", "single", "farm"):
        # Olive trees, cypress silhouettes & riverbank reeds (earthy olive/sage greens, NOT bright rocks or river cyan)
        green_canopy = (
            (hue >= 24) & (hue <= 66)
            & (sat >= 34)
            & (val >= 22) & (val <= 178)
            & (g >= b + 10)
            & (g >= r * 0.88)
        ).astype(np.float32)
        # Reeds along lower riverbank (warm olive-ochre tall grass right near water shoreline)
        if mode == "wild":
            near_water = cv2.dilate((w_cov > 0.25).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (29, 29))).astype(np.float32)
            reeds = (
                (near_water > 0.5)
                & (hue >= 18) & (hue <= 48)
                & (sat >= 38)
                & (val >= 35) & (val <= 185)
            ).astype(np.float32) * 0.85
            green_canopy = np.maximum(green_canopy, reeds)

        # Optional spatial gate (e.g., upper foliage band in L3 single scene)
        if "maxY" in wind_cfg:
            green_canopy *= smoothstep(float(wind_cfg["maxY"]) + 0.04, float(wind_cfg["maxY"]) - 0.04, yy)

        green_u8 = cv2.morphologyEx((green_canopy > 0.35).astype(np.uint8), cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
        green_u8 = cv2.morphologyEx(green_u8, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
        foliage = cv2.GaussianBlur(green_u8.astype(np.float32), (13, 13), 3.2) * below_horizon * not_water

    if mode == "farm":
        # Golden terraced wheat fields (rich sunlit amber-gold grain terraces, excluding dark stone retaining walls & mudbrick granaries)
        gold_grain = (
            (hue >= 14) & (hue <= 34)
            & (sat >= 72)
            & (val >= 118) & (val <= 242)
            & ((r - b) >= 48)
        ).astype(np.uint8)
        gold_grain = cv2.morphologyEx(gold_grain, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
        gold_grain = cv2.morphologyEx(gold_grain, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
        # Exclude granary masonry boxes if provided
        for eb in wind_cfg.get("excludeBoxes", []):
            x0, y0, x1, y1 = eb
            gold_grain[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)] = 0
        wheat = cv2.GaussianBlur(gold_grain.astype(np.float32), (11, 11), 2.8) * not_water

    out = np.stack([np.clip(foliage, 0.0, 1.0), np.clip(wheat, 0.0, 1.0), np.zeros((h, w), np.float32)], axis=-1)
    return np.clip(np.round(out * 255.0), 0, 255).astype(np.uint8)


def estimate_base_depth(base_rgb: np.ndarray, water_mask_rgb: np.ndarray, horizon_y: float) -> np.ndarray:
    """
    Pure-CPU 2.5D depth estimation for painterly landscape base_wild:
      - Smooth perspective ground-plane ramp (foreground y=1 -> 0.12, horizon -> 0.86)
      - Organic mountain-ridge sky mask (zero sharp horizontal horizon crease!)
      - Restrained geological relief (never punches dark shadow holes into rocks)
      - Monotonic smooth river water surface plane
    """
    h, w = base_rgb.shape[:2]
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    yy_grid = np.broadcast_to(yy, (h, w)).copy()

    t_ground = np.clip((1.0 - yy_grid) / max(1.0 - horizon_y, 0.1), 0.0, 1.0)
    ground_depth = 0.12 + 0.74 * np.power(t_ground, 1.18)

    r = base_rgb[..., 0].astype(np.float32) / 255.0
    g = base_rgb[..., 1].astype(np.float32) / 255.0
    b = base_rgb[..., 2].astype(np.float32) / 255.0
    lum = 0.299 * r + 0.587 * g + 0.114 * b

    # Organic sky detection in upper ~22% of frame (smoothly follows mountain ridges!)
    blue_haze = np.clip((b - r * 0.82) * 1.8 + (lum - 0.52) * 0.8, 0.0, 1.0)
    sky_cand = smoothstep(horizon_y + 0.08, horizon_y - 0.04, yy_grid) * smoothstep(0.56, 0.78, lum)
    sky_mask = cv2.GaussianBlur(sky_cand.astype(np.float32), (31, 31), 9.0)
    upper_haze = cv2.GaussianBlur(
        (smoothstep(horizon_y + 0.18, horizon_y - 0.04, yy_grid) * blue_haze).astype(np.float32),
        (31, 31), 8.0
    )

    depth = ground_depth + upper_haze * 0.08
    depth = depth * (1.0 - sky_mask) + 0.990 * sky_mask

    # Very subtle geological volume (bright sunlit plateau faces slightly closer)
    lum_smooth = fast_macro_bilateral(lum, scale=0.5, d=9, sc=0.14, ss=10.0)
    lum_macro = cv2.GaussianBlur(lum_smooth, (71, 71), 22.0)
    relief = np.clip(lum_smooth - lum_macro, -0.18, 0.18)
    water_cov = water_mask_rgb[..., 0].astype(np.float32) / 255.0
    land_weight = (1.0 - sky_mask) * (1.0 - water_cov)

    depth = depth - relief * 0.016 * land_weight + water_cov * 0.015
    depth_f = fast_macro_bilateral(np.clip(depth, 0.02, 0.996).astype(np.float32), scale=0.5, d=9, sc=0.05, ss=9.0)
    depth_f = cv2.GaussianBlur(depth_f, (9, 9), 2.4)

    # Keep river water plane silky smooth & strictly monotonic along perspective
    water_plane = 0.12 + 0.74 * np.power(t_ground, 1.18) + 0.015
    depth_f = depth_f * (1.0 - water_cov) + water_plane * water_cov
    return np.clip(depth_f, 0.02, 0.996)


def estimate_zone_depth(
    base_depth: np.ndarray,
    edit_rgb: np.ndarray,
    zone_alpha: np.ndarray,
    zone_water_rgb: np.ndarray,
    zone_cfg: dict,
    horizon_y: float = 0.135,
) -> np.ndarray:
    """
    Build 2.5D depth map for a single zone:
      - Smooth vertical architectural extrusion above column footprint base
      - For bridge spans (zone_river), assigns solid stone bridge masonry
        (excluding archOpenings voids & open river water!) to the pier baseline
        depth, delivering pixel-exact ship occlusion under stone bridge arches!
    """
    h, w = base_depth.shape
    z_depth = base_depth.copy()

    fg = (zone_alpha > 0.25).astype(np.uint8)
    if not fg.any():
        return z_depth

    extrude = float(zone_cfg.get("heightExtrusion", 0.07))
    ys = np.arange(h, dtype=np.float32)[:, None]
    col_has = fg.any(axis=0)
    bottom_y = np.full(w, h - 1, dtype=np.float32)
    for x in np.where(col_has)[0]:
        col_ys = np.where(fg[:, x] > 0)[0]
        bottom_y[x] = float(col_ys.max())
    bottom_y_smooth = cv2.GaussianBlur(bottom_y.reshape(1, -1), (31, 1), 8.0).ravel()

    rise = np.clip((bottom_y_smooth[None, :] - ys) / (h * 0.26), 0.0, 1.0)
    gray = cv2.cvtColor(edit_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    gray_s = fast_macro_bilateral(gray, scale=0.5, d=7, sc=0.12, ss=8.0)
    struct_pull = extrude * (0.28 + 0.72 * rise) * (0.80 + 0.25 * gray_s)

    w_cov = (zone_water_rgb[..., 0].astype(np.float32) / 255.0) if zone_water_rgb is not None else np.zeros((h, w), np.float32)
    solid_alpha = np.clip(zone_alpha * (1.0 - w_cov), 0.0, 1.0)
    z_depth = z_depth - struct_pull * solid_alpha

    bridge_cfg = zone_cfg.get("bridgeSpan")
    if bridge_cfg is not None:
        br_poly = rasterize_polygon(bridge_cfg["polygon"], w, h)
        # Carve out open arch vaults (air + far bank + water visible THROUGH bridge arches!)
        arch_void = np.zeros((h, w), dtype=np.uint8)
        for poly in bridge_cfg.get("archOpenings", []):
            arch_void |= rasterize_polygon(poly, w, h)

        br_masonry = (br_poly > 0) & (arch_void == 0) & (w_cov < 0.35) & (zone_alpha > 0.28)
        br_masonry_u8 = cv2.morphologyEx(br_masonry.astype(np.uint8), cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
        br_masonry_u8[arch_void > 0] = 0
        br_masonry_u8[w_cov > 0.40] = 0

        pb_pts = bridge_cfg["pierBaseline"]
        px_xs = np.array([p[0] * (w - 1) for p in pb_pts], dtype=np.float32)
        px_ys = np.array([p[1] * (h - 1) for p in pb_pts], dtype=np.float32)
        all_x = np.arange(w, dtype=np.float32)
        pier_y = np.interp(all_x, px_xs, px_ys)

        t_pier = np.clip((1.0 - (pier_y / (h - 1))) / (1.0 - horizon_y), 0.0, 1.0)
        bridge_plane_d = (0.12 + 0.74 * np.power(t_pier, 1.18)) + float(bridge_cfg.get("depthBias", -0.030))
        bridge_plane_grid = np.broadcast_to(bridge_plane_d[None, :], (h, w))

        mask_b = br_masonry_u8 > 0
        z_depth[mask_b] = np.minimum(z_depth[mask_b], bridge_plane_grid[mask_b])

        # Open arch voids & exposed river water strictly stay at true background / water plane depth!
        t_g = np.clip((1.0 - (ys / (h - 1))) / (1.0 - horizon_y), 0.0, 1.0)
        water_plane_grid = np.broadcast_to(0.12 + 0.74 * np.power(t_g, 1.18) + 0.015, (h, w))
        z_depth[arch_void > 0] = np.maximum(base_depth[arch_void > 0], water_plane_grid[arch_void > 0])
        water_px = (w_cov > 0.42) & (zone_alpha > 0.10)
        z_depth[water_px] = water_plane_grid[water_px]
    else:
        z_depth = fast_macro_bilateral(z_depth.astype(np.float32), scale=0.5, d=7, sc=0.05, ss=7.0)

    return np.clip(z_depth, 0.02, 0.996)


def compute_painterly_normal(rgb: np.ndarray, depth: np.ndarray, alpha: np.ndarray = None) -> np.ndarray:
    """
    Compute soft, painterly-friendly normal map from smoothly filtered depth
    gradients + gentle macro-structure luminance relief. Preserves Style E thick
    oil painting brushwork with zero gravelly bump noise!
    """
    d_smooth = fast_macro_bilateral(depth.astype(np.float32), scale=0.5, d=9, sc=0.05, ss=9.0)
    d_smooth = cv2.GaussianBlur(d_smooth, (11, 11), 3.0)
    dx_d = cv2.Sobel(d_smooth, cv2.CV_32F, 1, 0, ksize=5) / 32.0
    dy_d = cv2.Sobel(d_smooth, cv2.CV_32F, 0, 1, ksize=5) / 32.0

    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    gray_b = fast_macro_bilateral(gray, scale=0.5, d=9, sc=0.14, ss=10.0)
    gray_b = cv2.GaussianBlur(gray_b, (9, 9), 2.4)
    dx_l = cv2.Sobel(gray_b, cv2.CV_32F, 1, 0, ksize=3) / 8.0
    dy_l = cv2.Sobel(gray_b, cv2.CV_32F, 0, 1, ksize=3) / 8.0

    nx = -dx_d * 8.5 - dx_l * 1.05
    ny = -dy_d * 8.5 - dy_l * 1.05
    if alpha is not None:
        # Damp steep depth-step gradients on silhouette outer edge so rooftops never get a dark rim
        inner = cv2.erode((alpha > 0.65).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
        inner_soft = cv2.GaussianBlur(inner.astype(np.float32), (11, 11), 3.0)
        nx *= inner_soft
        ny *= inner_soft
    nz = np.ones_like(nx, dtype=np.float32) * 1.95

    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    nx *= inv_len
    ny *= inv_len
    nz *= inv_len

    n_rgb = np.stack([
        np.clip(np.round((nx * 0.5 + 0.5) * 255.0), 0, 255),
        np.clip(np.round((ny * 0.5 + 0.5) * 255.0), 0, 255),
        np.clip(np.round((nz * 0.5 + 0.5) * 255.0), 0, 255),
    ], axis=-1).astype(np.uint8)

    if alpha is None:
        return n_rgb
    a8 = np.clip(np.round(alpha * 255.0), 0, 255).astype(np.uint8)
    return np.concatenate([n_rgb, a8[..., None]], axis=-1)


def extract_zone_emissive(
    base_rgb: np.ndarray,
    edit_rgb: np.ndarray,
    zone_alpha: np.ndarray,
    zone_cfg: dict,
) -> np.ndarray:
    """
    Extract surgical pixel-aligned night emissive map strictly inside built structures:
      1. Genuine firelight / molten furnaces / braziers / lanterns (scoped near
         fireSeeds when strictFireNearSeeds=true so sunlit bronze domes and clay
         terracotta roofs NEVER emit false fire!).
      2. Curated recessed architectural windows inside explicit wall windowBoxes.
    Strictly ZERO emission outside zone_alpha (0% ghost lights!).
    """
    h, w = edit_rgb.shape[:2]
    emissive = np.zeros((h, w, 3), dtype=np.float32)
    emi_cfg = zone_cfg.get("emissive", {})

    r = edit_rgb[..., 0].astype(np.float32)
    g = edit_rgb[..., 1].astype(np.float32)
    b = edit_rgb[..., 2].astype(np.float32)
    hsv = cv2.cvtColor(edit_rgb, cv2.COLOR_RGB2HSV)
    hue = hsv[..., 0].astype(np.float32)
    sat = hsv[..., 1].astype(np.float32)
    val = hsv[..., 2].astype(np.float32)

    fg_solid = zone_alpha > 0.35
    diff_mag = np.linalg.norm(edit_rgb.astype(np.float32) - base_rgb.astype(np.float32), axis=2)

    # --- 1. Fire / Furnace / Brazier / Lantern Detection ---
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    seeds = emi_cfg.get("fireSeeds", [])
    seed_gate = np.zeros((h, w), dtype=bool)
    for sx, sy, srad in seeds:
        cx, cy = sx * w, sy * h
        rad_px = max(5.0, srad * w * 1.15)
        seed_gate |= ((xx - cx) ** 2 + (yy - cy) ** 2) <= (rad_px ** 2)

    hot_fire = (
        fg_solid
        & (diff_mag > 18.0)
        & (hue >= 3) & (hue <= 25)
        & (sat >= 150)
        & (val >= 180)
        & ((r - b) >= 112)
    )
    if emi_cfg.get("strictFireNearSeeds", False):
        hot_fire &= seed_gate

    fire_clean = cv2.morphologyEx(hot_fire.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)).astype(np.float32)
    fire_halo = cv2.GaussianBlur(fire_clean, (15, 15), 3.6)

    emissive[..., 0] += np.clip(fire_clean * 1.15 + fire_halo * 0.85, 0, 1) * 255.0
    emissive[..., 1] += np.clip(fire_clean * 0.70 + fire_halo * 0.40, 0, 1) * 255.0
    emissive[..., 2] += np.clip(fire_clean * 0.22 + fire_halo * 0.09, 0, 1) * 255.0

    # Reinforce seed cores (captures small braziers & dock lanterns cleanly)
    for sx, sy, srad in seeds:
        cx, cy = sx * w, sy * h
        rad_px = max(4.0, srad * w)
        d2 = (xx - cx) ** 2 + (yy - cy) ** 2
        seed_env = np.exp(-d2 / (2.0 * (rad_px * 0.42) ** 2))
        warmth = np.clip((r - b) / 105.0, 0.25, 1.35) * np.clip(val / 195.0, 0.30, 1.25)
        boost = seed_env * warmth * fg_solid.astype(np.float32)
        emissive[..., 0] += boost * 245.0
        emissive[..., 1] += boost * 150.0
        emissive[..., 2] += boost * 52.0

    # Optional restrained sacred warm-gold glow (e.g. gilded bronze Sun-Disc Sanctuary dome!)
    for gs in emi_cfg.get("goldGlowSeeds", []):
        gx_u, gy_v = float(gs[0]), float(gs[1])
        grad = float(gs[2]) if len(gs) > 2 else 0.025
        gstr = float(gs[3]) if len(gs) > 3 else 0.65
        cx, cy = gx_u * w, gy_v * h
        rad_px = max(5.0, grad * w)
        d2 = (xx - cx) ** 2 + (yy - cy) ** 2
        g_env = np.exp(-d2 / (2.0 * (rad_px * 0.46) ** 2))
        gold_catch = np.clip((r - b) / 68.0, 0.18, 1.15) * np.clip(val / 170.0, 0.25, 1.20)
        g_boost = g_env * gold_catch * fg_solid.astype(np.float32) * gstr
        emissive[..., 0] += g_boost * 230.0
        emissive[..., 1] += g_boost * 168.0
        emissive[..., 2] += g_boost * 58.0

    # --- 2. Curated Recessed Architectural Window Lights (strict shape/solidity filter: ZERO L-cracks!) ---
    if emi_cfg.get("enableWindows", False):
        boxes = emi_cfg.get("windowBoxes", [])
        if not boxes and "windowBox" in emi_cfg:
            boxes = [emi_cfg["windowBox"]]
        box_mask = np.zeros((h, w), dtype=bool)
        for x0, y0, x1, y1 in boxes:
            box_mask[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)] = True

        win_mask = np.zeros((h, w), dtype=np.float32)
        if boxes:
            gray = cv2.cvtColor(edit_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
            local_bg = cv2.GaussianBlur(gray, (15, 15), 4.0)
            wall_warm = cv2.GaussianBlur(((r > b + 16) & (r > 112)).astype(np.float32), (17, 17), 5.0)
            recessed = (
                fg_solid
                & box_mask
                & (diff_mag > 22.0)
                & (wall_warm > 0.55)
                & (local_bg > 106.0)
                & ((local_bg - gray) > 38.0)
                & (gray < 96.0)
            ).astype(np.uint8)

            # Morphological 2x2 OPEN eliminates ALL 1px vertical corner shadows & thin L-shaped wall cracks!
            recessed = cv2.morphologyEx(recessed, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))

            num_w, lab_w, st_w, cent_w = cv2.connectedComponentsWithStats(recessed)
            density = float(emi_cfg.get("windowDensity", 0.62))
            max_bw = int(emi_cfg.get("maxWindowW", 7))
            max_bh = int(emi_cfg.get("maxWindowH", 9))
            max_area = int(emi_cfg.get("maxWindowArea", 36))
            min_fill = float(emi_cfg.get("minWindowFill", 0.58))

            for i in range(1, num_w):
                area = int(st_w[i, cv2.CC_STAT_AREA])
                bw = int(st_w[i, cv2.CC_STAT_WIDTH])
                bh = int(st_w[i, cv2.CC_STAT_HEIGHT])
                x_l = int(st_w[i, cv2.CC_STAT_LEFT])
                y_t = int(st_w[i, cv2.CC_STAT_TOP])
                fill_ratio = area / float(max(bw * bh, 1))
                aspect = bw / float(max(bh, 1))
                # Strict compact rectangular/arched window test (rejects L-corners, thin slits, roof eaves!)
                if (
                    4 <= area <= max_area
                    and 2 <= bw <= max_bw
                    and 2 <= bh <= max_bh
                    and 0.45 <= aspect <= 1.55
                    and fill_ratio >= min_fill
                ):
                    cx, cy = float(cent_w[i][0]), float(cent_w[i][1])
                    icx, icy = min(w - 1, max(0, int(round(cx)))), min(h - 1, max(0, int(round(cy))))
                    if local_bg[icy, icx] < 108.0 or wall_warm[icy, icx] < 0.58:
                        continue
                    # Verify genuine recessed facade window: warm stone wall directly LEFT, RIGHT, and ABOVE!
                    xl = max(0, x_l - 2)
                    xr = min(w - 1, x_l + bw + 1)
                    yt = max(0, y_t - 2)
                    yb = min(h - 1, y_t + bh + 1)
                    left_wall = gray[icy, xl] > 100.0 and (r[icy, xl] - b[icy, xl]) > 14.0
                    right_wall = gray[icy, xr] > 100.0 and (r[icy, xr] - b[icy, xr]) > 14.0
                    top_wall = gray[yt, icx] > 100.0 and (r[yt, icx] - b[yt, icx]) > 14.0
                    bot_wall = gray[yb, icx] > 88.0 and (r[yb, icx] - b[yb, icx]) > 10.0
                    if not (left_wall and right_wall and top_wall and bot_wall):
                        continue
                    h_hash = (math.sin(cx * 12.9898 + cy * 78.233) * 43758.5453) % 1.0
                    if h_hash < density:
                        intensity = 0.62 + 0.34 * (h_hash / max(density, 0.01))
                        # Paint crisp miniature candlelit window pane (NEVER oversized round orange balls!)
                        rx = max(0.85, min(1.55, bw * 0.30))
                        ry = max(1.00, min(1.95, bh * 0.34))
                        px0, px1 = max(0, int(cx - rx * 3.0)), min(w, int(cx + rx * 3.0) + 1)
                        py0, py1 = max(0, int(cy - ry * 3.0)), min(h, int(cy + ry * 3.0) + 1)
                        gx = (xx[py0:py1, px0:px1] - cx) / rx
                        gy = (yy[py0:py1, px0:px1] - cy) / ry
                        spot = np.exp(-0.5 * (gx * gx + gy * gy)) * intensity
                        win_mask[py0:py1, px0:px1] = np.maximum(win_mask[py0:py1, px0:px1], spot)

        # Optional explicit architectural doorway/window seeds [u, v, rx_px, ry_px, intensity?]
        for ws in emi_cfg.get("windowSeeds", []):
            wx, wy = float(ws[0]) * w, float(ws[1]) * h
            rx = float(ws[2]) if len(ws) > 2 else 1.4
            ry = float(ws[3]) if len(ws) > 3 else 1.8
            w_int = float(ws[4]) if len(ws) > 4 else 0.84
            px0, px1 = max(0, int(wx - rx * 3.0)), min(w, int(wx + rx * 3.0) + 1)
            py0, py1 = max(0, int(wy - ry * 3.0)), min(h, int(wy + ry * 3.0) + 1)
            gx = (xx[py0:py1, px0:px1] - wx) / max(rx, 0.7)
            gy = (yy[py0:py1, px0:px1] - wy) / max(ry, 0.7)
            spot = np.exp(-0.5 * (gx * gx + gy * gy)) * w_int
            win_mask[py0:py1, px0:px1] = np.maximum(win_mask[py0:py1, px0:px1], spot)

        win_halo = cv2.GaussianBlur(win_mask, (5, 5), 1.15)
        emissive[..., 0] += np.clip(win_mask * 0.88 + win_halo * 0.32, 0, 1) * 255.0
        emissive[..., 1] += np.clip(win_mask * 0.68 + win_halo * 0.22, 0, 1) * 255.0
        emissive[..., 2] += np.clip(win_mask * 0.28 + win_halo * 0.08, 0, 1) * 255.0

    emissive *= np.clip((zone_alpha - 0.15) / 0.35, 0.0, 1.0)[..., None]
    emi_u8 = np.clip(np.round(emissive), 0, 255).astype(np.uint8)
    a8 = np.clip(np.round(zone_alpha * 255.0), 0, 255).astype(np.uint8)
    return np.concatenate([emi_u8, a8[..., None]], axis=-1)


# ============================================================================
# Main Scene Builder
# ============================================================================

def build_scene(input_dir: Path, output_dir: Path, debug_dir: Path = None):
    cfg_path = input_dir / "zone_config.json"
    if not cfg_path.is_file():
        raise FileNotFoundError(f"Missing zone_config.json in {input_dir}")

    with open(cfg_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    output_dir.mkdir(parents=True, exist_ok=True)
    if debug_dir is not None:
        debug_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load base_wild master painting
    base_path = find_image(input_dir, cfg.get("baseImage", "base_wild"))
    base_rgb = load_rgb(base_path)
    h, w = base_rgb.shape[:2]
    print(f"[Style-E Pipeline] Loaded base_wild: {base_path.name} ({w}x{h})")

    # 2. Build true S-curve downstream Flowmap & extract base_wild 2.5D channels
    horizon_y = float(cfg.get("horizonY", 0.135))
    water_cfg = cfg.get("water", {})
    flow_pts = water_cfg.get("flowPath")
    if not flow_pts:
        # Automatically derive downstream flow polyline by reversing the upstream shipRoute!
        for zc in cfg.get("zones", []):
            sr = zc.get("fx", {}).get("shipRoute")
            if sr and len(sr) >= 2:
                flow_pts = list(reversed(sr))
                break
    flowmap_xy = build_river_flowmap(w, h, flow_pts) if flow_pts else None

    base_water = extract_water_mask(base_rgb, water_cfg, flowmap_xy)
    base_wind = extract_wind_mask(base_rgb, base_water, horizon_y, mode="wild", wind_cfg=cfg.get("wind", {}))
    base_depth = estimate_base_depth(base_rgb, base_water, horizon_y)
    base_normal = compute_painterly_normal(base_rgb, base_depth)
    base_emissive = np.zeros((h, w, 3), dtype=np.uint8)  # 100% pure black!
    # Clean frozen mid-stream white foam streaks from saved water albedo (keep raw base_rgb for zone diffing!)
    base_rgb_export = soften_static_water_foam(base_rgb, base_water)

    save_webp(base_rgb_export, output_dir / "base_wild.webp", quality=92)
    Image.fromarray(encode_rg16(base_depth), mode="RGB").save(
        output_dir / "base_wild_depth.png", format="PNG", compress_level=6
    )
    save_webp(base_normal, output_dir / "base_wild_normal.webp", quality=92)
    save_webp(base_emissive, output_dir / "base_wild_emissive.webp", quality=90, lossless=True)
    save_webp(base_water, output_dir / "water_mask.webp", quality=92)
    save_webp(base_wind, output_dir / "wind_mask.webp", quality=92)
    print("  [base_wild] Exported clean-water albedo, RG16 depth, soft normal, black emissive, flowmap water_mask & wind_mask.")

    # Track composited previews for optional debug inspection
    comp_albedo = base_rgb_export.astype(np.float32).copy()
    comp_depth = base_depth.copy()
    comp_emissive = np.zeros((h, w, 3), dtype=np.float32)

    # 3. Process each zone sorted back-to-front by zOrder
    zones_sorted = sorted(cfg["zones"], key=lambda z: z.get("zOrder", 1))
    manifest_zones = []
    zone_albedos_by_img = {}
    zone_depths_by_img = {}

    for zcfg in zones_sorted:
        zid = zcfg["id"]
        edit_stem = zcfg.get("editImage", f"edit_{zid}")
        edit_path = find_image(input_dir, edit_stem)
        edit_rgb = load_rgb(edit_path, target_size=(w, h))

        # Support differential matting against an arbitrary specified base image (e.g., edit_center for wonder_bronze!)
        diff_base_stem = zcfg.get("diffBaseImage")
        if diff_base_stem:
            if diff_base_stem in zone_albedos_by_img:
                diff_base_rgb = zone_albedos_by_img[diff_base_stem]
                diff_base_depth = zone_depths_by_img[diff_base_stem]
            else:
                diff_base_path = find_image(input_dir, diff_base_stem)
                diff_base_rgb = load_rgb(diff_base_path, target_size=(w, h))
                diff_base_depth = base_depth
        else:
            diff_base_rgb = base_rgb
            diff_base_depth = base_depth

        roi_mask = rasterize_polygon(zcfg["roiPolygon"], w, h)
        # Optional exclusion polygons (e.g., strip static painted smoke smudges above chimneys!)
        exclude_soft = None
        if zcfg.get("excludePolygons"):
            ex_mask = np.zeros((h, w), dtype=np.uint8)
            for ep in zcfg["excludePolygons"]:
                ex_mask |= rasterize_polygon(ep, w, h)
            exclude_soft = cv2.GaussianBlur(ex_mask.astype(np.float32), (11, 11), 2.8)
            roi_mask = (roi_mask & (1 - ex_mask)).astype(np.uint8)

        # Sub-pixel background registration check against diff_base_rgb
        reg_rgb, measured_shift, applied_shift = micro_register_edit(diff_base_rgb, edit_rgb, roi_mask)
        # Outer-ring exposure / white-balance alignment against diff_base_rgb
        diff_lo = float(zcfg.get("diffThresholdLo", 6.5))
        diff_hi = float(zcfg.get("diffThresholdHi", 17.5))
        feather_px = int(zcfg.get("featherPx", 11))
        aligned_rgb, wb_stats = align_outer_ring_color(diff_base_rgb, reg_rgb, roi_mask, diff_hi)

        # Soft zero-seam alpha matte
        alpha = compute_soft_diff_alpha(
            diff_base_rgb, aligned_rgb, roi_mask, diff_lo, diff_hi, feather_px,
            fill_holes=bool(zcfg.get("fillInternalHoles", False))
        )
        if exclude_soft is not None:
            alpha = np.clip(alpha * (1.0 - exclude_soft), 0.0, 1.0)
            alpha[alpha < 0.008] = 0.0

        ys, xs = np.where(alpha > 0.008)
        if len(xs) == 0:
            raise RuntimeError(f"Zone '{zid}' produced empty diff matte! Check ROI or edit image.")
        pad = 4
        x0 = max(0, int(xs.min()) - pad)
        y0 = max(0, int(ys.min()) - pad)
        x1 = min(w, int(xs.max()) + pad + 1)
        y1 = min(h, int(ys.max()) + pad + 1)
        cw, ch = x1 - x0, y1 - y0

        # Optional zone replacement water mask (e.g. bridge masonry + sculpted harbor basin) + flowmap
        zone_water_full = None
        water_asset_name = None
        aligned_export_rgb = aligned_rgb
        if zcfg.get("replacesWater", False):
            zone_water_full = extract_water_mask(aligned_rgb, water_cfg, flowmap_xy)
            aligned_export_rgb = soften_static_water_foam(aligned_rgb, zone_water_full)
            a8_crop = np.clip(np.round(alpha[y0:y1, x0:x1] * 255.0), 0, 255).astype(np.uint8)
            zw_rgba = np.concatenate([zone_water_full[y0:y1, x0:x1], a8_crop[..., None]], axis=-1)
            water_asset_name = f"zone_{zid}_water.webp"
            save_webp(zw_rgba, output_dir / water_asset_name, quality=92)

        # Zone replacement wind mask (golden wheat & foliage for 'farm'; 0 over masonry so stone never wobbles!)
        wind_mode = zcfg.get("windMode", "masonry")
        z_wind_full = extract_wind_mask(
            aligned_rgb, zone_water_full if zone_water_full is not None else base_water,
            horizon_y, mode=wind_mode, wind_cfg=zcfg.get("wind", {})
        )
        a8_crop = np.clip(np.round(alpha[y0:y1, x0:x1] * 255.0), 0, 255).astype(np.uint8)
        z_wind_crop = np.concatenate([z_wind_full[y0:y1, x0:x1], a8_crop[..., None]], axis=-1)
        wind_asset_name = f"zone_{zid}_wind.webp"
        save_webp(z_wind_crop, output_dir / wind_asset_name, quality=92)

        # Zone 2.5D depth (with vertical architectural extrusion + bridge arch calibration)
        z_depth_full = estimate_zone_depth(
            diff_base_depth, aligned_rgb, alpha, zone_water_full, zcfg, horizon_y
        )
        # Cache aligned RGB & depth so downstream wonder/upgrade zones can diff cleanly against this zone
        zone_albedos_by_img[edit_stem] = aligned_rgb
        zone_depths_by_img[edit_stem] = z_depth_full

        # Zone soft painterly normal
        z_normal_full = compute_painterly_normal(aligned_export_rgb, z_depth_full, alpha)
        # Zone emissive (firelights + curated warm windows strictly inside zone)
        z_emissive_full = extract_zone_emissive(diff_base_rgb, aligned_rgb, alpha, zcfg)

        # Tight-crop all 4 channels to (x0, y0, cw, ch)
        z_albedo_crop = np.concatenate([aligned_export_rgb[y0:y1, x0:x1], a8_crop[..., None]], axis=-1)
        z_depth_crop = encode_rg16(z_depth_full[y0:y1, x0:x1], alpha[y0:y1, x0:x1])
        z_normal_crop = z_normal_full[y0:y1, x0:x1]
        z_emissive_crop = z_emissive_full[y0:y1, x0:x1]

        save_webp(z_albedo_crop, output_dir / f"zone_{zid}.webp", quality=92)
        Image.fromarray(z_depth_crop, mode="RGBA").save(
            output_dir / f"zone_{zid}_depth.png", format="PNG", compress_level=6
        )
        save_webp(z_normal_crop, output_dir / f"zone_{zid}_normal.webp", quality=92)
        save_webp(z_emissive_crop, output_dir / f"zone_{zid}_emissive.webp", quality=92)

        # Update debug composite preview
        a3 = alpha[..., None]
        comp_albedo = comp_albedo * (1.0 - a3) + aligned_rgb.astype(np.float32) * a3
        comp_depth = np.where(alpha > 0.35, z_depth_full, comp_depth)
        comp_emissive = comp_emissive * (1.0 - a3) + z_emissive_full[..., :3].astype(np.float32) * a3

        # Annotate shipRoute waypoints with exact river-plane depth from base_depth
        fx_out = json.loads(json.dumps(zcfg.get("fx", {})))
        if "shipRoute" in fx_out:
            for wp in fx_out["shipRoute"]:
                # Exact water-surface depth matching water_plane formula!
                t_w = max(0.0, min(1.0, (1.0 - wp["v"]) / (1.0 - horizon_y)))
                wp["depth"] = round(0.12 + 0.74 * (t_w ** 1.18) + 0.015, 5)

        zone_entry = {
            "id": zid,
            "name": zcfg["name"],
            "shortLabel": zcfg.get("shortLabel", f"建{zcfg['name']}"),
            "hint": zcfg.get("hint", ""),
            "zOrder": int(zcfg.get("zOrder", 1)),
            "triggerBuildings": zcfg.get("triggerBuildings", []),
            "triggerLabels": zcfg.get("triggerLabels", []),
            "rect": {"x": x0, "y": y0, "w": cw, "h": ch},
            "hotspot": zcfg.get("hotspot", {"x": (x0 + cw * 0.5) / w, "y": (y0 + ch * 0.5) / h, "radius": 0.15}),
            "assets": {
                "albedo": f"zone_{zid}.webp",
                "depth": f"zone_{zid}_depth.png",
                "normal": f"zone_{zid}_normal.webp",
                "emissive": f"zone_{zid}_emissive.webp",
                "wind": wind_asset_name,
            },
            "pointLights": zcfg.get("pointLights", []),
            "fx": fx_out,
            "metrics": {
                "coveragePct": round(float((alpha > 0.1).mean() * 100.0), 2),
                "measuredShiftPx": [round(measured_shift[0], 3), round(measured_shift[1], 3)],
                "appliedShiftPx": [round(applied_shift[0], 3), round(applied_shift[1], 3)],
                "colorAlignment": wb_stats,
                "emissivePixels": int((z_emissive_full[..., 0] > 40).sum()),
            },
        }
        if water_asset_name:
            zone_entry["assets"]["water"] = water_asset_name
        if zcfg.get("l3Scene"):
            zone_entry["l3Scene"] = zcfg["l3Scene"]
        if zcfg.get("requiresZone"):
            zone_entry["requiresZone"] = zcfg["requiresZone"]
        if zcfg.get("isWonder"):
            zone_entry["isWonder"] = True
        if zcfg.get("wonderId"):
            zone_entry["wonderId"] = zcfg["wonderId"]
        if zcfg.get("revealDuration"):
            zone_entry["revealDuration"] = float(zcfg["revealDuration"])
        if diff_base_stem:
            zone_entry["diffBaseImage"] = diff_base_stem
        manifest_zones.append(zone_entry)

        print(
            f"  [zone:{zid:13s}] rect=({x0},{y0},{cw}x{ch}) cov={zone_entry['metrics']['coveragePct']}% "
            f"shift=({measured_shift[0]:+.2f},{measured_shift[1]:+.2f})px "
            f"ring_dE={wb_stats['ringMedianDeltaE']} emiPx={zone_entry['metrics']['emissivePixels']}"
        )

    # 4. Save scene_manifest.json
    manifest = {
        "version": 2,
        "mode": "zones",
        "sceneId": cfg.get("sceneId", "bronze_land"),
        "era": cfg.get("era", 2),
        "eraKey": cfg.get("eraKey", "bronze"),
        "eraName": cfg.get("eraName", "青铜时代（陆地）"),
        "style": cfg.get("style", "E"),
        "styleName": cfg.get("styleName", "史诗厚涂油画风"),
        "resolution": [w, h],
        "horizonY": horizon_y,
        "sunRefDir": cfg.get("sunRefDir", [-0.58, -0.42, 0.70]),
        "base": {
            "albedo": "base_wild.webp",
            "depth": "base_wild_depth.png",
            "normal": "base_wild_normal.webp",
            "emissive": "base_wild_emissive.webp",
            "waterMask": "water_mask.webp",
            "windMask": "wind_mask.webp",
        },
        "shipAtlas": cfg.get("shipAtlas", "bronze_galley_8dir_4f.json"),
        "zones": manifest_zones,
    }
    manifest_path = output_dir / "scene_manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    # 5. Optional debug diagnostics
    if debug_dir is not None:
        Image.fromarray(np.clip(comp_albedo, 0, 255).astype(np.uint8)).save(debug_dir / "debug_comp_albedo.png")
        d_vis = (1.0 - np.clip(comp_depth, 0, 1)) * 255.0
        d_col = cv2.applyColorMap(d_vis.astype(np.uint8), cv2.COLORMAP_INFERNO)
        d_col = cv2.cvtColor(d_col, cv2.COLOR_BGR2RGB)
        Image.fromarray(d_col).save(debug_dir / "debug_comp_depth.png")
        night_preview = np.clip(comp_albedo * 0.22 + comp_emissive * 1.15, 0, 255).astype(np.uint8)
        Image.fromarray(night_preview).save(debug_dir / "debug_comp_emissive.png")
        Image.fromarray(base_normal).save(debug_dir / "debug_base_normal.png")
        Image.fromarray(base_wind).save(debug_dir / "debug_base_wind.png")
        print(f"  [debug] Saved diagnostic visualizations to {debug_dir}")

    # File size summary
    total_kb = sum(p.stat().st_size for p in output_dir.glob("*") if p.is_file()) / 1024.0
    print(f"[Style-E Pipeline] Done! Output: {output_dir} ({total_kb:.1f} KB total)")


def build_single_scene(input_dir: Path, output_dir: Path, debug_dir: Path = None):
    """
    Build a standalone Style E 2.5D close-up scene (L3 interior/courtyard mode):
      - Input: base.png (or baseImage in scene_config.json) + scene_config.json
      - Output: base.webp, base_depth.png (RG16), base_normal.webp, base_emissive.webp,
                water_mask.webp, wind_mask.webp, and scene_manifest.json (mode='single').
    """
    cfg_path = input_dir / "scene_config.json"
    if not cfg_path.is_file():
        raise FileNotFoundError(f"Missing scene_config.json in {input_dir}")

    with open(cfg_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    output_dir.mkdir(parents=True, exist_ok=True)
    if debug_dir is not None:
        debug_dir.mkdir(parents=True, exist_ok=True)

    base_path = find_image(input_dir, cfg.get("baseImage", "base"))
    base_rgb = load_rgb(base_path)
    h, w = base_rgb.shape[:2]
    print(f"[Style-E Single/L3] Loaded {base_path.name} ({w}x{h})")

    # 1. Optional water (with Valve Flowmap) & wind masks (supports 'single' or 'farm' wheat-wave mode!)
    horizon_y = float(cfg.get("horizonY", 0.08))
    base_rgb_export = base_rgb
    if cfg.get("hasWater", False):
        water_cfg = cfg.get("water", {})
        flow_pts = water_cfg.get("flowPath")
        flowmap_xy = build_river_flowmap(w, h, flow_pts) if flow_pts else None
        water_mask = extract_water_mask(base_rgb, water_cfg, flowmap_xy)
        if water_cfg.get("softenFoam", True):
            base_rgb_export = soften_static_water_foam(base_rgb, water_mask)
    else:
        water_mask = np.zeros((h, w, 3), dtype=np.uint8)
    wind_mode = cfg.get("windMode", "single")
    wind_mask = extract_wind_mask(base_rgb, water_mask, horizon_y, mode=wind_mode, wind_cfg=cfg.get("wind", {}))

    # 2. Smooth 2.5D depth with optional architectural depthPolygons for crisp close-up parallax
    depth = estimate_base_depth(base_rgb, water_mask, horizon_y)
    for dp in cfg.get("depthPolygons", []):
        pmask = rasterize_polygon(dp["polygon"], w, h).astype(np.float32)
        pmask_s = cv2.GaussianBlur(pmask, (19, 19), 5.0)
        target_d = float(dp["depth"])
        depth = depth * (1.0 - pmask_s) + target_d * pmask_s
    depth = np.clip(depth, 0.02, 0.996)

    # 3. Soft painterly normals
    normal = compute_painterly_normal(base_rgb_export, depth)

    # 4. Fire, molten-metal, lantern, gold-sanctuary & architectural window emissive extraction
    r = base_rgb[..., 0].astype(np.float32)
    b = base_rgb[..., 2].astype(np.float32)
    hsv = cv2.cvtColor(base_rgb, cv2.COLOR_RGB2HSV)
    hue = hsv[..., 0].astype(np.float32)
    sat = hsv[..., 1].astype(np.float32)
    val = hsv[..., 2].astype(np.float32)

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    emi_cfg = cfg.get("emissive", {})
    seeds = emi_cfg.get("fireSeeds", [])
    fire_gate = np.zeros((h, w), dtype=bool)
    for sx, sy, srad in seeds:
        cx, cy = sx * w, sy * h
        rad_px = max(6.0, srad * w)
        fire_gate |= ((xx - cx) ** 2 + (yy - cy) ** 2) <= (rad_px * 1.25) ** 2
    for fp in emi_cfg.get("firePolygons", []):
        fire_gate |= (rasterize_polygon(fp, w, h) > 0)

    hot_fire = (
        (hue >= 2) & (hue <= 28)
        & (sat >= 135)
        & (val >= 165)
        & ((r - b) >= 95)
    )
    if emi_cfg.get("strictFireNearSeeds", True):
        hot_fire &= fire_gate

    fire_clean = cv2.morphologyEx(hot_fire.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)).astype(np.float32)
    fire_halo = cv2.GaussianBlur(fire_clean, (19, 19), 4.5)
    emissive = np.zeros((h, w, 3), dtype=np.float32)
    emissive[..., 0] = np.clip(fire_clean * 1.18 + fire_halo * 0.85, 0, 1) * 255.0
    emissive[..., 1] = np.clip(fire_clean * 0.68 + fire_halo * 0.38, 0, 1) * 255.0
    emissive[..., 2] = np.clip(fire_clean * 0.20 + fire_halo * 0.08, 0, 1) * 255.0

    for sx, sy, srad in seeds:
        cx, cy = sx * w, sy * h
        rad_px = max(6.0, srad * w)
        d2 = (xx - cx) ** 2 + (yy - cy) ** 2
        seed_env = np.exp(-d2 / (2.0 * (rad_px * 0.44) ** 2))
        warmth = np.clip((r - b) / 100.0, 0.25, 1.35) * np.clip(val / 190.0, 0.30, 1.25)
        boost = seed_env * warmth
        emissive[..., 0] += boost * 235.0
        emissive[..., 1] += boost * 138.0
        emissive[..., 2] += boost * 44.0

    # Optional restrained warm-gold sacred glow seeds
    for gs in emi_cfg.get("goldGlowSeeds", []):
        gx_u, gy_v = float(gs[0]), float(gs[1])
        grad = float(gs[2]) if len(gs) > 2 else 0.03
        gstr = float(gs[3]) if len(gs) > 3 else 0.55
        cx, cy = gx_u * w, gy_v * h
        rad_px = max(6.0, grad * w)
        d2 = (xx - cx) ** 2 + (yy - cy) ** 2
        g_env = np.exp(-d2 / (2.0 * (rad_px * 0.46) ** 2))
        gold_catch = np.clip((r - b) / 68.0, 0.18, 1.15) * np.clip(val / 170.0, 0.25, 1.20)
        g_boost = g_env * gold_catch * gstr
        emissive[..., 0] += g_boost * 225.0
        emissive[..., 1] += g_boost * 162.0
        emissive[..., 2] += g_boost * 54.0

    # Optional curated architectural window / colonnade lantern seeds & boxes (0 false lights on wheat/fields!)
    if emi_cfg.get("enableWindows", False):
        win_mask = np.zeros((h, w), dtype=np.float32)
        for ws in emi_cfg.get("windowSeeds", []):
            wx, wy = float(ws[0]) * w, float(ws[1]) * h
            rx = float(ws[2]) if len(ws) > 2 else 4.5
            ry = float(ws[3]) if len(ws) > 3 else 6.5
            w_int = float(ws[4]) if len(ws) > 4 else 0.82
            px0, px1 = max(0, int(wx - rx * 3.0)), min(w, int(wx + rx * 3.0) + 1)
            py0, py1 = max(0, int(wy - ry * 3.0)), min(h, int(wy + ry * 3.0) + 1)
            gx = (xx[py0:py1, px0:px1] - wx) / max(rx, 0.8)
            gy = (yy[py0:py1, px0:px1] - wy) / max(ry, 0.8)
            # Rounded-arch / soft window pane falloff (exponent 2.4 keeps window silhouette crisp yet painterly)
            spot = np.exp(-0.5 * np.power(gx * gx + gy * gy, 1.2)) * w_int
            win_mask[py0:py1, px0:px1] = np.maximum(win_mask[py0:py1, px0:px1], spot)

        if emi_cfg.get("windowBoxes"):
            gray = cv2.cvtColor(base_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
            local_bg = cv2.GaussianBlur(gray, (23, 23), 6.0)
            box_mask = np.zeros((h, w), dtype=bool)
            for x0, y0, x1, y1 in emi_cfg["windowBoxes"]:
                box_mask[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)] = True
            recessed = (box_mask & ((local_bg - gray) > 32.0) & (gray < 82.0)).astype(np.uint8)
            recessed = cv2.morphologyEx(recessed, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
            win_auto = cv2.GaussianBlur(recessed.astype(np.float32), (7, 7), 1.8) * 0.72
            win_mask = np.maximum(win_mask, win_auto)

        win_halo = cv2.GaussianBlur(win_mask, (11, 11), 2.8)
        emissive[..., 0] += np.clip(win_mask * 0.90 + win_halo * 0.36, 0, 1) * 255.0
        emissive[..., 1] += np.clip(win_mask * 0.66 + win_halo * 0.24, 0, 1) * 255.0
        emissive[..., 2] += np.clip(win_mask * 0.26 + win_halo * 0.08, 0, 1) * 255.0

    emi_u8 = np.clip(np.round(emissive), 0, 255).astype(np.uint8)

    save_webp(base_rgb_export, output_dir / "base.webp", quality=92)
    Image.fromarray(encode_rg16(depth), mode="RGB").save(
        output_dir / "base_depth.png", format="PNG", compress_level=6
    )
    save_webp(normal, output_dir / "base_normal.webp", quality=92)
    save_webp(emi_u8, output_dir / "base_emissive.webp", quality=92)
    save_webp(water_mask, output_dir / "water_mask.webp", quality=92)
    save_webp(wind_mask, output_dir / "wind_mask.webp", quality=92)

    manifest = {
        "version": 2,
        "mode": "single",
        "sceneId": cfg.get("sceneId", output_dir.name),
        "parentZoneId": cfg.get("parentZoneId", None),
        "title": cfg.get("title", cfg.get("eraName", "L3 近景")),
        "subtitle": cfg.get("subtitle", ""),
        "era": cfg.get("era", 2),
        "eraKey": cfg.get("eraKey", "bronze"),
        "eraName": cfg.get("eraName", "青铜时代（陆地）"),
        "style": cfg.get("style", "E"),
        "styleName": cfg.get("styleName", "史诗厚涂油画风"),
        "resolution": [w, h],
        "horizonY": horizon_y,
        "sunRefDir": cfg.get("sunRefDir", [-0.58, -0.42, 0.70]),
        "base": {
            "albedo": "base.webp",
            "depth": "base_depth.png",
            "normal": "base_normal.webp",
            "emissive": "base_emissive.webp",
            "waterMask": "water_mask.webp",
            "windMask": "wind_mask.webp",
        },
        "pointLights": cfg.get("pointLights", []),
        "fx": cfg.get("fx", {}),
        "zones": [],
    }
    with open(output_dir / "scene_manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    if debug_dir is not None:
        d_vis = (1.0 - np.clip(depth, 0, 1)) * 255.0
        d_col = cv2.cvtColor(cv2.applyColorMap(d_vis.astype(np.uint8), cv2.COLORMAP_INFERNO), cv2.COLOR_BGR2RGB)
        Image.fromarray(d_col).save(debug_dir / "debug_l3_depth.png")
        night_prev = np.clip(base_rgb_export.astype(np.float32) * 0.24 + emi_u8.astype(np.float32) * 1.15, 0, 255).astype(np.uint8)
        Image.fromarray(night_prev).save(debug_dir / "debug_l3_emissive.png")
        Image.fromarray(wind_mask).save(debug_dir / "debug_l3_wind.png")
        Image.fromarray(water_mask).save(debug_dir / "debug_l3_water.png")

    total_kb = sum(p.stat().st_size for p in output_dir.glob("*") if p.is_file()) / 1024.0
    emi_px = int((emi_u8[..., 0] > 40).sum())
    water_px = int((water_mask[..., 0] > 40).sum())
    wind_px = int((np.maximum(wind_mask[..., 0], wind_mask[..., 1]) > 40).sum())
    print(f"[Style-E Single/L3] Done! Output: {output_dir} ({total_kb:.1f} KB total, emiPx={emi_px}, waterPx={water_px}, windPx={wind_px})")


def main():
    parser = argparse.ArgumentParser(description="Build Starfire Style E 2.5D Painterly Scene Assets")
    parser.add_argument("--mode", choices=["zones", "single"], default="zones", help="Pipeline mode: multi-zone L2 or single L3 close-up")
    parser.add_argument("--input", type=Path, default=Path("raw_scenes/bronze_land"), help="Raw scene folder")
    parser.add_argument("--output", type=Path, default=Path("assets/scenes_e/bronze_land"), help="Output asset folder")
    parser.add_argument("--debug-dir", type=Path, default=None, help="Optional diagnostic visualization folder")
    args = parser.parse_args()
    if args.mode == "single":
        build_single_scene(args.input, args.output, args.debug_dir)
    else:
        build_scene(args.input, args.output, args.debug_dir)


if __name__ == "__main__":
    main()
