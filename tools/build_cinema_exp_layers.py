#!/usr/bin/env python3
"""
Build Cinema 4-Plane Depth Experiment Assets for Starfire Style E (Bronze Land).
Strictly isolated: reads existing assets READ-ONLY and writes ONLY to:
  assets/scenes_e/bronze_land_cinema_exp/
Also writes diagnostic verification sheets to scratch_dir when --debug-dir is given.
"""

import argparse
import json
import math
import os
from pathlib import Path
import cv2
import numpy as np
from PIL import Image


def save_webp(arr: np.ndarray, path: Path, quality: int = 90, lossless: bool = False):
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = "RGBA" if arr.ndim == 3 and arr.shape[2] == 4 else ("L" if arr.ndim == 2 else "RGB")
    img = Image.fromarray(arr.astype(np.uint8), mode=mode)
    img.save(str(path), format="WEBP", quality=quality, lossless=lossless, method=6)


def smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    denom = e1 - e0
    if abs(denom) < 1e-6:
        return (x >= e1).astype(np.float32)
    t = np.clip((x - e0) / denom, 0.0, 1.0)
    return (t * t * (3.0 - 2.0 * t)).astype(np.float32)


def dp_ridge_path(cost: np.ndarray, y_min: int, y_max: int, max_step: int = 2, smooth_penalty: float = 0.08) -> np.ndarray:
    """Find optimal smooth left-to-right ridge contour minimizing cost[y, x] within [y_min, y_max]."""
    sub = cost[y_min:y_max + 1, :].astype(np.float64)
    H, W = sub.shape
    dp = np.full((H, W), 1e18, dtype=np.float64)
    parent = np.zeros((H, W), dtype=np.int32)
    dp[:, 0] = sub[:, 0]

    for x in range(1, W):
        prev = dp[:, x - 1]
        for dy in range(-max_step, max_step + 1):
            pen = smooth_penalty * (dy * dy)
            y0_dst = max(0, dy)
            y1_dst = min(H, H + dy)
            y0_src = y0_dst - dy
            y1_src = y1_dst - dy
            cand = prev[y0_src:y1_src] + sub[y0_dst:y1_dst, x] + pen
            better = cand < dp[y0_dst:y1_dst, x]
            dp[y0_dst:y1_dst, x] = np.where(better, cand, dp[y0_dst:y1_dst, x])
            src_idx = np.arange(y0_src, y1_src, dtype=np.int32)
            parent[y0_dst:y1_dst, x] = np.where(better, src_idx, parent[y0_dst:y1_dst, x])

    path = np.zeros(W, dtype=np.int32)
    path[W - 1] = int(np.argmin(dp[:, W - 1]))
    for x in range(W - 2, -1, -1):
        path[x] = parent[path[x + 1], x + 1]
    return path + y_min


def color_bleed_into_transparent(rgb: np.ndarray, alpha: np.ndarray, threshold: float = 0.72, iters: int = 12) -> np.ndarray:
    """Propagate clean opaque foreground colors outward into semi-transparent/transparent edges (0 halo!)."""
    out = rgb.astype(np.float32).copy()
    valid = (alpha >= threshold).astype(np.float32)
    kernel = np.array([[0.075, 0.125, 0.075],
                       [0.125, 0.200, 0.125],
                       [0.075, 0.125, 0.075]], dtype=np.float32)
    for _ in range(iters):
        num = np.zeros_like(out)
        for c in range(3):
            num[..., c] = cv2.filter2D(out[..., c] * valid, -1, kernel, borderType=cv2.BORDER_REPLICATE)
        den = cv2.filter2D(valid, -1, kernel, borderType=cv2.BORDER_REPLICATE)
        need = (valid < 0.5) & (den > 1e-4)
        for c in range(3):
            out[..., c] = np.where(need, num[..., c] / np.maximum(den, 1e-4), out[..., c])
        valid = np.where(need, 1.0, valid)
    return out


# =============================================================================
# 1. PLANE 0: SEAMLESS IMPASTO CLOUDS TILE (1344 x 384, RGBA)
# =============================================================================
def build_sky_clouds_tile(src_path: Path, out_path: Path, debug_dir: Path | None):
    raw = np.array(Image.open(src_path).convert("RGB")).astype(np.float32)
    H0, W0 = raw.shape[:2]

    # Measure flat cerulean background color from top 8% & bottom 8% margins
    top_strip = raw[:int(H0 * 0.08), :, :].reshape(-1, 3)
    bot_strip = raw[int(H0 * 0.92):, :, :].reshape(-1, 3)
    bg = np.median(np.concatenate([top_strip, bot_strip], axis=0), axis=0)
    print(f"[Clouds] Measured cerulean bg RGB = {bg.round(1)}")

    # Extract alpha: clouds deviate from cerulean blue strongly in R and G & overall color distance
    diff = raw - bg[None, None, :]
    dr = np.maximum(0.0, diff[..., 0])
    dg = np.maximum(0.0, diff[..., 1])
    dist = np.linalg.norm(diff, axis=-1)

    # Sky blue is strongly B > R; clouds reduce blue-dominance AND raise R/G
    bg_blueness = float(bg[2] - bg[0])  # ~115
    px_blueness = raw[..., 2] - raw[..., 0]
    desat = np.clip((bg_blueness - px_blueness) / max(bg_blueness, 1.0), 0.0, 1.0)

    # Combine warm/neutral elevation + total distance for crisp yet silky brushstroke edges
    alpha_raw = np.maximum(
        smoothstep(10.0, 74.0, dr * 1.12 + dg * 0.45),
        smoothstep(14.0, 92.0, dist) * smoothstep(0.05, 0.35, desat + dr / 110.0),
    )
    # Softly remove faint JPEG compression specks in pure sky
    alpha_raw = np.where(dist < 8.5, 0.0, alpha_raw)
    alpha_raw = cv2.GaussianBlur(alpha_raw.astype(np.float32), (3, 3), 0.7)

    # Unpremultiply sky background out of semi-transparent cloud wisps (0 dark-blue fringe!)
    a_safe = np.maximum(alpha_raw, 0.14)[..., None]
    unmixed = (raw - (1.0 - alpha_raw[..., None]) * bg[None, None, :]) / a_safe
    unmixed = np.clip(unmixed, 0.0, 255.0)
    clean_rgb = color_bleed_into_transparent(unmixed, alpha_raw, threshold=0.55, iters=10)
    rgb = np.where(alpha_raw[..., None] > 0.35, unmixed, clean_rgb)

    # Crop vertical cloud band cleanly (remove excess empty top/bottom blue)
    ys = np.where(alpha_raw.max(axis=1) > 0.03)[0]
    y0 = max(0, int(ys[0]) - 28) if len(ys) else int(H0 * 0.14)
    y1 = min(H0, int(ys[-1]) + 28) if len(ys) else int(H0 * 0.86)
    crop_rgba = np.concatenate([rgb[y0:y1], (alpha_raw[y0:y1, :, None] * 255.0)], axis=-1)

    # Resize to 1344 x 384
    tw, th = 1344, 384
    resized = cv2.resize(crop_rgba.astype(np.float32), (tw, th), interpolation=cv2.INTER_AREA)

    # Make 100% horizontally seamless by shifting by tw/2 and cross-blending center seam organically
    # First build a feathered horizontal seam mask around x=0/tw
    half = tw // 2
    shifted = np.roll(resized, half, axis=1)

    # Create an organic curved blend strip centered at x = half (where original x=0 & x=tw meet!)
    xx = np.linspace(0.0, 1.0, tw, dtype=np.float32)[None, :]
    yy = np.linspace(0.0, 1.0, th, dtype=np.float32)[:, None]
    wobble = 0.028 * np.sin(yy * 2.0 * math.pi * 2.0 + 0.5) + 0.014 * np.cos(yy * 2.0 * math.pi * 5.0)
    dist_center = np.abs(xx - 0.5 + wobble)
    # Blend shifted seam out using the clean middle of the original (unshifted) image!
    # Wait: in `shifted`, original edges meet at x=0.5; in `resized`, original x=0.5 is continuous!
    # So replacing a 22% band around x=0.5 in `shifted` with `resized` makes x=0 and x=tw match 100%!
    seam_w = smoothstep(0.11, 0.02, dist_center)  # 1 at x=0.5 (seam), 0 outside
    # Premultiplied alpha blend so transparent gaps stay silky clean
    s_a = shifted[..., 3:4] / 255.0
    o_a = resized[..., 3:4] / 255.0
    s_pm = shifted[..., :3] * s_a
    o_pm = resized[..., :3] * o_a
    w3 = seam_w[..., None]
    out_a = s_a * (1.0 - w3) + o_a * w3
    out_pm = s_pm * (1.0 - w3) + o_pm * w3
    out_rgb = np.where(out_a > 0.02, out_pm / np.maximum(out_a, 0.02), shifted[..., :3])

    # Gentle vertical fade on extreme top 6% and bottom 10% so no hard strip edge ever shows
    v_fade = smoothstep(0.0, 0.07, yy) * smoothstep(1.0, 0.88, yy)
    out_a = np.clip(out_a * v_fade[..., None], 0.0, 1.0)
    out_rgb = color_bleed_into_transparent(out_rgb, out_a[..., 0], threshold=0.35, iters=8)

    final = np.concatenate([np.clip(out_rgb, 0, 255), np.clip(out_a * 255.0, 0, 255)], axis=-1).astype(np.uint8)
    save_webp(final, out_path, quality=88)

    # Verify horizontal seam continuity
    edge_diff = np.abs(final[:, 0, :].astype(np.float32) - final[:, -1, :].astype(np.float32)).mean()
    print(f"[Clouds] Saved {out_path} ({out_path.stat().st_size/1024:.1f} KB), seam L1 diff={edge_diff:.2f}")

    if debug_dir:
        # Preview clouds tiled 2x over warm sunset sky gradient
        tiled = np.concatenate([final, final], axis=1)
        bg_sunset = np.zeros((th, tw * 2, 3), dtype=np.float32)
        t_y = np.linspace(0, 1, th)[:, None]
        bg_sunset[..., 0] = 75 + 165 * (t_y ** 1.2)
        bg_sunset[..., 1] = 65 + 100 * (t_y ** 1.3)
        bg_sunset[..., 2] = 115 + 30 * (1.0 - t_y)
        ta = tiled[..., 3:4].astype(np.float32) / 255.0
        comp = bg_sunset * (1.0 - ta) + tiled[..., :3].astype(np.float32) * np.array([1.05, 0.85, 0.72]) * ta
        Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8)).save(debug_dir / "check_clouds_tiled_sunset.png")


# =============================================================================
# 2. MIDGROUND SILHOUETTE + FAR MOUNTAINS PLANE 1 + SURGICAL ZONE CUTOUT MASKS
# =============================================================================
def build_plane1_and_mid_cutouts(
    raw_dir: Path,
    scenes_dir: Path,
    far_mtn_src: Path,
    out_dir: Path,
    debug_dir: Path | None,
):
    base_rgb = np.array(Image.open(raw_dir / "base_wild.png").convert("RGB")).astype(np.float32)
    H, W = base_rgb.shape[:2]
    assert (W, H) == (1344, 756), f"Unexpected base_wild size: {(W, H)}"

    # Load depth for guidance
    depth_rgb = np.array(Image.open(scenes_dir / "base_wild_depth.png").convert("RGB"))
    depth = (depth_rgb[..., 0].astype(np.float32) * 256.0 + depth_rgb[..., 1].astype(np.float32)) / 65535.0

    # --- A. TRACE DISTANT MOUNTAIN SKYLINE (Plane 0 sky vs Plane 1 far mountains) ---
    # Sky is bright warm/pastel cream-blue (high lum, low vertical contrast below);
    # Mountain ridge has a sharp dark-below / bright-above vertical edge in y in [65, 130].
    gray = cv2.cvtColor(base_rgb.astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    gray_s = cv2.GaussianBlur(gray, (5, 5), 1.1)
    # Positive when pixel above is brighter than pixel below (sky above, darker mountain below!)
    dy_sky_to_mtn = cv2.Sobel(gray_s, cv2.CV_32F, 0, 1, ksize=3)  # negative at bright->dark!
    edge_score = np.clip(-dy_sky_to_mtn * 4.2, 0.0, 1.5)

    # Also compute blue-grey haze mountain color vs bright sky luminance
    # Guide anchors roughly along visible peaks of base_wild.png (u, v)
    sky_anchors = [
        (0.00, 0.120), (0.08, 0.118), (0.14, 0.125), (0.215, 0.106),
        (0.28, 0.120), (0.34, 0.130), (0.43, 0.132), (0.52, 0.124),
        (0.59, 0.122), (0.68, 0.120), (0.758, 0.102), (0.85, 0.118),
        (0.93, 0.122), (1.00, 0.120),
    ]
    xs_anc = np.array([a[0] * (W - 1) for a in sky_anchors])
    ys_anc = np.array([a[1] * (H - 1) for a in sky_anchors])
    sky_guide = np.interp(np.arange(W), xs_anc, ys_anc)

    yy_grid = np.arange(H, dtype=np.float32)[:, None]
    guide_dist = np.abs(yy_grid - sky_guide[None, :])
    # Cost function: strongly reward bright->dark edge near guide, penalize wandering into bright sky
    bright_pen = smoothstep(0.75, 0.88, gray_s) * 0.9
    sky_cost = -edge_score + 0.016 * guide_dist + bright_pen + 0.0005 * (guide_dist ** 2)
    sky_ridge_y = dp_ridge_path(sky_cost, y_min=62, y_max=136, max_step=2, smooth_penalty=0.14)
    sky_ridge_y = cv2.GaussianBlur(sky_ridge_y.astype(np.float32)[None, :], (1, 9), 2.0)[0]

    # --- B. TRACE MIDGROUND RIDGE (Plane 1 far mountains vs Plane 2 plateau & canyon cliffs) ---
    # Midground terrain (left quarry cliff, central mesa plateau, right canyon rim) is rich warm
    # golden-ochre / dark olive-green, while distant Plane 1 mountains behind it are hazy pale blue-grey!
    # Guide anchors carefully measured from base_wild.png UV grid:
    mid_anchors = [
        (0.000, 0.172), (0.055, 0.176), (0.110, 0.178), (0.170, 0.194),
        (0.205, 0.210), (0.230, 0.236), (0.252, 0.255), (0.275, 0.242),
        (0.295, 0.228), (0.312, 0.218), (0.365, 0.200), (0.415, 0.193),
        (0.490, 0.192), (0.545, 0.188), (0.610, 0.196), (0.638, 0.228),
        (0.695, 0.242), (0.745, 0.255), (0.778, 0.248), (0.825, 0.224),
        (0.875, 0.210), (0.935, 0.194), (1.000, 0.180),
    ]
    mx_anc = np.array([a[0] * (W - 1) for a in mid_anchors])
    my_anc = np.array([a[1] * (H - 1) for a in mid_anchors])
    mid_guide = np.interp(np.arange(W), mx_anc, my_anc)

    # Warmth & darkness feature: midground terrain has high (R - B) or dark olive foliage (lum < 0.48),
    # whereas distant hazy mountains have low (R - B) and medium-high blue-grey luminance!
    warmth = (base_rgb[..., 0] - base_rgb[..., 2]) / 255.0  # warm ochre > 0.10, misty mountain < 0.06
    darkness = 1.0 - gray_s
    mid_score = smoothstep(0.04, 0.16, warmth) * 0.7 + smoothstep(0.38, 0.62, darkness) * 0.6
    mid_score_s = cv2.GaussianBlur(mid_score.astype(np.float32), (5, 5), 1.2)
    # Positive vertical gradient where mid_score increases going downward (hazy mountain above -> warm cliff below!)
    dy_mid = cv2.Sobel(mid_score_s, cv2.CV_32F, 0, 1, ksize=3)
    # Also brightness drop from misty valley above to darker cliff/trees below
    dy_lum = np.clip(-cv2.Sobel(gray_s, cv2.CV_32F, 0, 1, ksize=3) * 2.5, 0.0, 1.2)
    m_guide_dist = np.abs(yy_grid - mid_guide[None, :])
    mid_cost = -(np.clip(dy_mid * 3.0, 0.0, 1.6) + dy_lum * 0.65) + 0.025 * m_guide_dist + 0.0014 * (m_guide_dist ** 2)
    mid_ridge_y = dp_ridge_path(mid_cost, y_min=118, y_max=225, max_step=2, smooth_penalty=0.16)
    mid_ridge_y = cv2.GaussianBlur(mid_ridge_y.astype(np.float32)[None, :], (1, 7), 1.6)[0]

    # Build tight, crisp wild midground alpha mask (R channel)
    # Add tiny dark cypress trees sticking up just above the plateau crest (u=0.35..0.63, within 14px above mid_ridge_y)
    signed_mid = yy_grid - mid_ridge_y[None, :]
    mid_wild_alpha = smoothstep(-1.4, 1.6, signed_mid)
    # Preserve the tiny silhouette trees perched right on the central plateau top rim
    tree_band = (signed_mid >= -16.0) & (signed_mid < 2.0) & (np.arange(W)[None, :] > int(0.33 * W)) & (np.arange(W)[None, :] < int(0.75 * W))
    is_dark_tree = smoothstep(0.52, 0.36, gray) * smoothstep(-0.02, 0.08, (base_rgb[..., 1] - base_rgb[..., 2]) / 255.0)
    tree_mask = np.where(tree_band, is_dark_tree, 0.0).astype(np.float32)
    # Keep only connected pixels touching the plateau rim (dilate from ridge upward)
    tree_bin = (tree_mask > 0.35).astype(np.uint8)
    rim_seed = (mid_wild_alpha > 0.5).astype(np.uint8)
    comb = np.maximum(rim_seed, tree_bin)
    num_l, labels = cv2.connectedComponents(comb)
    main_lbl = labels[H - 1, W // 2]
    tree_connected = ((labels == main_lbl) & (tree_bin > 0)).astype(np.float32)
    tree_connected = cv2.GaussianBlur(tree_connected, (3, 3), 0.7)
    mid_wild_alpha = np.clip(np.maximum(mid_wild_alpha, tree_connected), 0.0, 1.0)

    # --- C. SURGICAL ARCHITECTURAL SILHOUETTES FOR QUARRY, CENTER, WONDER ---
    # Read zone manifests & raw edited paintings so silhouettes hug actual stone/gold geometry with 1.5px edge & ZERO sky halo!
    with open(scenes_dir / "scene_manifest.json") as f:
        man = json.load(f)
    zone_map = {z["id"]: z for z in man["zones"]}

    def extract_tight_zone_silhouette(edit_name: str, diff_base_name: str, zone_id: str, lo: float, hi: float, close_k: int = 5):
        z = zone_map[zone_id]
        r = z["rect"]
        x, y, w, h = r["x"], r["y"], r["w"], r["h"]
        # Existing zone alpha (already ROI-clipped and excludePolygon-cleaned!)
        z_rgba = np.array(Image.open(scenes_dir / z["assets"]["albedo"]).convert("RGBA")).astype(np.float32)
        z_existing_a = z_rgba[..., 3] / 255.0

        edit_img = np.array(Image.open(raw_dir / f"{edit_name}.png").convert("RGB")).astype(np.float32)
        ref_img = np.array(Image.open(raw_dir / f"{diff_base_name}.png").convert("RGB")).astype(np.float32)
        # Also compare against base_wild for wonder so full ziggurat silhouette above plateau is solid!
        wild_crop = base_rgb[y:y+h, x:x+w]
        edit_crop = edit_img[y:y+h, x:x+w]
        ref_crop = ref_img[y:y+h, x:x+w]

        # Perceptual RGB delta vs reference AND vs wild
        d_ref = np.linalg.norm(edit_crop - ref_crop, axis=-1)
        d_wild = np.linalg.norm(edit_crop - wild_crop, axis=-1)
        warm_e = edit_crop[..., 0] - edit_crop[..., 2]
        lum_e = (edit_crop[..., 0] * 0.299 + edit_crop[..., 1] * 0.587 + edit_crop[..., 2] * 0.114)
        # Sky & pale grey daytime smoke wisps have high luminance & low warmth!
        not_sky = np.maximum(
            smoothstep(18.0, 42.0, warm_e),
            smoothstep(168.0, 118.0, lum_e),
        )

        # Coordinate grids for surgical cleanup of painted static daytime smoke above temple braziers
        gy = (np.arange(y, y + h, dtype=np.float32) / float(H))[:, None]
        gx = (np.arange(x, x + w, dtype=np.float32) / float(W))[None, :]

        if zone_id == "wonder_bronze":
            # Keep crisp silhouette of Sun Ziggurat & golden sunburst rays; reject pale sky fringe!
            raw_m = smoothstep(lo, hi, np.maximum(d_ref, d_wild * 0.85)) * not_sky * smoothstep(0.12, 0.42, z_existing_a)
            gold_ray = smoothstep(30.0, 58.0, warm_e) * smoothstep(205.0, 172.0, lum_e) * smoothstep(0.08, 0.28, z_existing_a)
            raw_m = np.maximum(raw_m, gold_ray)
            # Exclude static painted daytime smoke trails floating above the two flanking temple braziers
            # (keep brazier bowls & bright warm fire core, reject pale greyish smoke above v < 0.156!)
            smoke_flank = ((gx < 0.448) | (gx > 0.520)) & (gy < 0.156)
            pale_smoke = (warm_e < 45.0) & (lum_e > 125.0)
            raw_m = np.where(smoke_flank & pale_smoke, 0.0, raw_m)
        else:
            wild_m_crop = mid_wild_alpha[y:y+h, x:x+w]
            tight = smoothstep(lo, hi, d_ref) * not_sky * smoothstep(0.16, 0.48, z_existing_a)
            if zone_id == "center":
                # Suppress static painted daytime smoke above flanking braziers & wispy background haze
                smoke_flank = ((gx < 0.448) | (gx > 0.520)) & (gy < 0.156)
                pale_smoke = (warm_e < 45.0) & (lum_e > 125.0)
                tight = np.where(smoke_flank & pale_smoke, 0.0, tight)
                # Suppress isolated bright grey cloud-like bits floating above building rooflines
                haze_bit = (warm_e < 22.0) & (lum_e > 152.0) & (gy < 0.22)
                tight = np.where(haze_bit, 0.0, tight)
            raw_m = np.where(wild_m_crop > 0.5, z_existing_a, tight)

        # Clean up tiny isolated sky specks & fill solid masonry interiors
        bin_m = (raw_m > 0.46).astype(np.uint8)
        if close_k > 0:
            kern = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (close_k, close_k))
            bin_m = cv2.morphologyEx(bin_m, cv2.MORPH_CLOSE, kern)
        # Fill internal holes inside solid buildings (NEVER holes in sky!)
        inv = 1 - bin_m
        num_c, lbl_c = cv2.connectedComponents(inv)
        border_lbls = set(np.unique(np.concatenate([lbl_c[0, :], lbl_c[-1, :], lbl_c[:, 0], lbl_c[:, -1]])))
        filled = bin_m.copy()
        for l_id in range(1, num_c):
            if l_id not in border_lbls:
                area = int((lbl_c == l_id).sum())
                if area < 600:
                    filled[lbl_c == l_id] = 1
        # Keep only main architectural components (filter stray sky/smoke islands!)
        num_f, lbl_f, stats_f, _ = cv2.connectedComponentsWithStats(filled)
        clean_bin = np.zeros_like(filled)
        min_area = 24 if zone_id == "quarry" else 65
        for l_id in range(1, num_f):
            if stats_f[l_id, cv2.CC_STAT_AREA] >= min_area:
                clean_bin[lbl_f == l_id] = 1

        # Slightly shave 1px outer pale-sky pixels strictly above the plateau ridge
        if zone_id in ("center", "wonder_bronze"):
            er1 = cv2.erode(clean_bin, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
            outer_ring = (clean_bin > 0) & (er1 == 0)
            pale_rim = outer_ring & (lum_e > 165.0) & (warm_e < 42.0)
            clean_bin[pale_rim] = 0

        # Smooth 1.2px anti-aliased edge
        soft = cv2.GaussianBlur(clean_bin.astype(np.float32), (3, 3), 0.65)
        soft = np.clip(np.where(clean_bin > 0, np.maximum(soft, 0.85), soft * 0.72), 0.0, 1.0)

        full = np.zeros((H, W), dtype=np.float32)
        full[y:y+h, x:x+w] = soft
        return full

    sil_quarry = extract_tight_zone_silhouette("edit_quarry", "base_wild", "quarry", lo=12.0, hi=28.0, close_k=3)
    sil_center = extract_tight_zone_silhouette("edit_center", "base_wild", "center", lo=14.0, hi=30.0, close_k=5)
    sil_wonder = extract_tight_zone_silhouette("edit_wonder_bronze", "edit_center", "wonder_bronze", lo=9.0, hi=24.0, close_k=3)

    # Pack wild/quarry/center into 100% OPAQUE RGB WebP (NEVER put data in RGB where A=0, because browser premultiply zeroes RGB!)
    cutout_rgb = np.stack([
        np.clip(np.round(mid_wild_alpha * 255.0), 0, 255),
        np.clip(np.round(sil_quarry * 255.0), 0, 255),
        np.clip(np.round(sil_center * 255.0), 0, 255),
    ], axis=-1).astype(np.uint8)
    wonder_u8 = np.clip(np.round(sil_wonder * 255.0), 0, 255).astype(np.uint8)
    wonder_rgb = np.stack([wonder_u8, wonder_u8, wonder_u8], axis=-1)
    save_webp(cutout_rgb, out_dir / "mid_cutout_masks.webp", quality=98, lossless=True)
    save_webp(wonder_rgb, out_dir / "mid_cutout_wonder.webp", quality=98, lossless=True)
    save_webp(cutout_rgb[..., 0], out_dir / "mid_cutout_alpha.webp", quality=96, lossless=True)
    print(f"[MidCutout] Saved opaque RGB mid_cutout_masks.webp ({(out_dir/'mid_cutout_masks.webp').stat().st_size/1024:.1f} KB) + mid_cutout_wonder.webp ({(out_dir/'mid_cutout_wonder.webp').stat().st_size/1024:.1f} KB)")

    # --- D. BUILD FAR MOUNTAINS PLANE 1 WITH OVERSCAN (1536 x 420, RGBA) ---
    mtn_ai = np.array(Image.open(far_mtn_src).convert("RGB")).astype(np.float32)
    mtn_ai = cv2.resize(mtn_ai, (W, H), interpolation=cv2.INTER_LANCZOS4)

    # Sub-pixel align mtn_ai to base_wild in the visible distant mountain band (y=75..155)
    band_ref = cv2.cvtColor(base_rgb[75:155].astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    band_ai = cv2.cvtColor(mtn_ai[75:155].astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    (sx, sy), resp = cv2.phaseCorrelate(band_ref, band_ai)
    if abs(sx) < 15 and abs(sy) < 15:
        M = np.float32([[1, 0, -sx], [0, 1, -sy]])
        mtn_ai = cv2.warpAffine(mtn_ai, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        print(f"[Plane1] Aligned AI mountains to base_wild by ({-sx:+.2f}, {-sy:+.2f}) px (resp={resp:.3f})")

    # Color-match mtn_ai to base_wild specifically inside the visible distant mountain belt!
    belt = (yy_grid >= sky_ridge_y[None, :] + 4) & (yy_grid <= mid_ridge_y[None, :] - 24)
    if belt.sum() > 2000:
        for c in range(3):
            ref_med = np.median(base_rgb[belt, c])
            ref_std = np.std(base_rgb[belt, c]) + 1e-4
            ai_med = np.median(mtn_ai[belt, c])
            ai_std = np.std(mtn_ai[belt, c]) + 1e-4
            gain = np.clip(ref_std / ai_std, 0.80, 1.25)
            mtn_ai[..., c] = np.clip((mtn_ai[..., c] - ai_med) * gain + ref_med, 0.0, 255.0)

    # Blend from original base_wild mountain peaks into AI mountain foothills starting 28px ABOVE mid_ridge_y
    # so ZERO plateau rim or cypress trees ever ghost onto Plane 1!
    blend_to_ai = smoothstep(-28.0, -8.0, yy_grid - mid_ridge_y[None, :])[..., None]
    mtn_rgb = base_rgb * (1.0 - blend_to_ai) + mtn_ai * blend_to_ai

    # Sky cutout above sky_ridge_y (clean 2px anti-aliased edge + color bleed so 0 white sky halo!)
    plane1_h = 420
    mtn_crop_rgb = mtn_rgb[:plane1_h, :, :]
    mtn_alpha = smoothstep(-1.5, 1.8, yy_grid[:plane1_h] - sky_ridge_y[None, :])
    mtn_crop_rgb = color_bleed_into_transparent(mtn_crop_rgb, mtn_alpha, threshold=0.82, iters=10)

    # Horizontal overscan: 96px left + 96px right -> 1536 x 420
    pad_x = 96
    left_rgb = mtn_crop_rgb[:, pad_x:0:-1, :]
    right_rgb = mtn_crop_rgb[:, -2:-pad_x-2:-1, :]
    left_a = mtn_alpha[:, pad_x:0:-1]
    right_a = mtn_alpha[:, -2:-pad_x-2:-1]

    p1_rgb = np.concatenate([left_rgb, mtn_crop_rgb, right_rgb], axis=1)
    p1_a = np.concatenate([left_a, mtn_alpha, right_a], axis=1)
    p1_rgba = np.concatenate([np.clip(p1_rgb, 0, 255), np.clip(p1_a * 255.0, 0, 255)[..., None]], axis=-1).astype(np.uint8)
    save_webp(p1_rgba, out_dir / "far_mountains_plane1.webp", quality=90)
    print(f"[Plane1] Saved far_mountains_plane1.webp {p1_rgba.shape} ({(out_dir/'far_mountains_plane1.webp').stat().st_size/1024:.1f} KB)")

    if debug_dir:
        vis = base_rgb.astype(np.uint8).copy()
        for x in range(W):
            ys = int(np.clip(round(sky_ridge_y[x]), 0, H - 1))
            ym = int(np.clip(round(mid_ridge_y[x]), 0, H - 1))
            vis[max(0, ys-1):min(H, ys+2), x] = [0, 255, 255]
            vis[max(0, ym-1):min(H, ym+2), x] = [255, 80, 220]
        Image.fromarray(vis).save(debug_dir / "check_ridges_overlay.png")

        p1_bg = np.zeros_like(p1_rgb)
        p1_bg[..., 0], p1_bg[..., 1], p1_bg[..., 2] = 28, 36, 68
        pa = p1_a[..., None]
        p1_vis = p1_bg * (1.0 - pa) + p1_rgb * pa
        Image.fromarray(np.clip(p1_vis, 0, 255).astype(np.uint8)).save(debug_dir / "check_plane1_over_night.png")

        full_wonder = np.array(Image.open(raw_dir / "edit_wonder_bronze.png").convert("RGB")).astype(np.float32)
        full_a = np.maximum(mid_wild_alpha, np.maximum(sil_center, sil_wonder))[..., None]
        night_sky = np.zeros_like(full_wonder)
        night_sky[..., 0], night_sky[..., 1], night_sky[..., 2] = 18, 28, 56
        w_comp = night_sky * (1.0 - full_a) + full_wonder * full_a
        crop_w = w_comp[25:270, 350:1000]
        Image.fromarray(np.clip(crop_w, 0, 255).astype(np.uint8)).save(debug_dir / "check_wonder_cutout_night.png")

    return {"plane1Width": W + 2 * pad_x, "plane1Height": plane1_h, "plane1PadX": pad_x}


# =============================================================================
# 3. PLANE 3: FOREGROUND FRAMING OVERLAYS (L2 & L3, 1440 x 810, RGBA, < 14%)
# =============================================================================
def build_foreground_framing(
    src_path: Path,
    out_path: Path,
    max_coverage_pct: float,
    keep_zones: list[tuple[float, float, float, float]],
    debug_dir: Path | None,
    ref_bg_path: Path | None,
    tag: str,
    corner_scale: float = 1.0,
):
    raw = np.array(Image.open(src_path).convert("RGB")).astype(np.float32)
    W, H = 1344, 756
    img = cv2.resize(raw, (W, H), interpolation=cv2.INTER_LANCZOS4)

    # Optionally tuck each of the 4 outer corners closer to its own screen corner by corner_scale (< 1.0)
    # while filling vacated center pixels with pure #FFFFFF white!
    if corner_scale < 0.995:
        canvas = np.full_like(img, 255.0)
        hw, hh = W // 2, H // 2
        nw, nh = int(round(hw * corner_scale)), int(round(hh * corner_scale))
        # Top-left -> anchor (0, 0)
        canvas[:nh, :nw] = cv2.resize(img[:hh, :hw], (nw, nh), interpolation=cv2.INTER_AREA)
        # Top-right -> anchor (W, 0)
        canvas[:nh, W - nw:] = cv2.resize(img[:hh, hw:], (nw, nh), interpolation=cv2.INTER_AREA)
        # Bottom-left -> anchor (0, H)
        canvas[H - nh:, :nw] = cv2.resize(img[hh:, :hw], (nw, nh), interpolation=cv2.INTER_AREA)
        # Bottom-right -> anchor (W, H)
        canvas[H - nh:, W - nw:] = cv2.resize(img[hh:, hw:], (nw, nh), interpolation=cv2.INTER_AREA)
        img = canvas

    # Extract alpha from pure solid #FFFFFF white background
    inv = 255.0 - img
    d_max = inv.max(axis=-1)
    d_l2 = np.linalg.norm(inv, axis=-1) / math.sqrt(3.0)
    alpha = np.maximum(smoothstep(14.0, 56.0, d_max), smoothstep(11.0, 44.0, d_l2))

    # Enforce strict spatial corner keep mask so center 75%+ is mathematically 100% transparent!
    xx = np.linspace(0.0, 1.0, W, dtype=np.float32)[None, :]
    yy = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    spatial = np.zeros((H, W), dtype=np.float32)
    for (u0, v0, u1, v1) in keep_zones:
        fx0 = np.ones_like(xx) if u0 <= 0.0 else smoothstep(u0 - 0.02, u0 + 0.015, xx)
        fx1 = np.ones_like(xx) if u1 >= 1.0 else smoothstep(u1 + 0.02, u1 - 0.015, xx)
        fy0 = np.ones_like(yy) if v0 <= 0.0 else smoothstep(v0 - 0.02, v0 + 0.015, yy)
        fy1 = np.ones_like(yy) if v1 >= 1.0 else smoothstep(v1 + 0.02, v1 - 0.015, yy)
        spatial = np.maximum(spatial, fx0 * fx1 * fy0 * fy1)
    alpha *= spatial

    # Remove tiny JPEG specks (< 4% alpha)
    alpha = np.where(alpha < 0.04, 0.0, alpha)

    # Fill internal bright highlights inside solid rocks/posts/branches so bright spots don't punch holes
    solid = (alpha > 0.60).astype(np.uint8)
    inv_s = 1 - solid
    num_c, lbl_c = cv2.connectedComponents(inv_s)
    for l_id in range(1, num_c):
        if int((lbl_c == l_id).sum()) < 100:
            alpha[lbl_c == l_id] = 1.0

    # CRITICAL: 100% Zero-White-Outline Decontamination!
    # 1) Contract outer alpha slightly (erode 1px + gentle soften) to drop the 1-2px JPEG white-blend halo completely!
    k3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    k5 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    alpha_eroded = cv2.erode(alpha.astype(np.float32), k3)
    # Keep fine pine needles / olive leaves via dark-luminance guard while fully contracting solid rock/post rims
    lum = img[..., 0] * 0.299 + img[..., 1] * 0.587 + img[..., 2] * 0.114
    is_dark_needle = smoothstep(145.0, 75.0, lum) * smoothstep(0.28, 0.72, alpha)
    alpha = np.maximum(alpha_eroded, is_dark_needle * 0.92)
    alpha = cv2.GaussianBlur(alpha.astype(np.float32), (3, 3), 0.55)
    alpha = np.clip(smoothstep(0.18, 0.88, alpha), 0.0, 1.0)

    # 2) Bleed pure dark inner oil pigment from 2px-eroded interior outward across ALL edge pixels!
    solid_inner = cv2.erode((alpha > 0.88).astype(np.uint8), k5).astype(np.float32)
    dark_seed = ((alpha > 0.65) & (lum < 120.0)).astype(np.float32)
    color_seed = np.maximum(solid_inner, dark_seed)

    # Cap edge luminance before unmix so no near-white JPEG pixel can ever survive
    a_clamped = np.maximum(alpha, 0.35)[..., None]
    unmixed = np.clip((img - (1.0 - alpha[..., None]) * 255.0) / a_clamped, 0.0, 255.0)
    bleed = color_bleed_into_transparent(unmixed, color_seed, threshold=0.5, iters=20)
    # Only trust raw pixel strictly inside 2px-eroded solid core; outer 2px rim uses 100% decontaminated bleed!
    core_soft = cv2.GaussianBlur(color_seed, (5, 5), 1.2)[..., None]
    clean_rgb = bleed * (1.0 - core_soft) + unmixed * core_soft
    clean_rgb = np.clip(clean_rgb * 0.84, 0.0, 255.0)

    cov_pct = float((alpha > 0.15).mean() * 100.0)
    center_mask = (xx > 0.22) & (xx < 0.78) & (yy > 0.16) & (yy < 0.82)
    center_cov = float((alpha[center_mask] > 0.01).mean() * 100.0)
    print(f"[FG:{tag}] Viewport coverage = {cov_pct:.2f}% (limit < {max_coverage_pct}%), center box opaque = {center_cov:.3f}%")
    assert cov_pct < max_coverage_pct, f"Foreground {tag} coverage {cov_pct:.2f}% exceeded {max_coverage_pct}%!"

    # Overscan padding (48px left/right, 27px top/bottom -> 1440 x 810)
    px_pad, py_pad = 48, 27
    rgba_core = np.concatenate([clean_rgb, (alpha * 255.0)[..., None]], axis=-1).astype(np.uint8)
    rgba_ov = cv2.copyMakeBorder(rgba_core, py_pad, py_pad, px_pad, px_pad, cv2.BORDER_REPLICATE)
    save_webp(rgba_ov, out_path, quality=88)
    print(f"[FG:{tag}] Saved {out_path} {rgba_ov.shape} ({out_path.stat().st_size/1024:.1f} KB)")

    if debug_dir and ref_bg_path and ref_bg_path.exists():
        bg = np.array(Image.open(ref_bg_path).convert("RGB")).astype(np.float32)
        bg = cv2.resize(bg, (W, H), interpolation=cv2.INTER_AREA)
        a_vis = alpha[..., None]
        comp_day = bg * (1.0 - a_vis) + clean_rgb * a_vis
        comp_night = bg * 0.22 * (1.0 - a_vis) + clean_rgb * 0.28 * a_vis
        Image.fromarray(np.clip(comp_day, 0, 255).astype(np.uint8)).save(debug_dir / f"check_fg_{tag}_day.png")
        Image.fromarray(np.clip(comp_night, 0, 255).astype(np.uint8)).save(debug_dir / f"check_fg_{tag}_night.png")

    return {"width": W + 2 * px_pad, "height": H + 2 * py_pad, "padX": px_pad, "padY": py_pad, "coveragePct": round(cov_pct, 2)}


# =============================================================================
# 4. SEAMLESS MUSEUM OIL-CANVAS LINEN GRAIN TILE (256 x 256)
# =============================================================================
def build_canvas_grain(out_path: Path):
    S = 256
    rng = np.random.default_rng(202604)
    y = np.arange(S, dtype=np.float32)[:, None]
    x = np.arange(S, dtype=np.float32)[None, :]

    freq = 48.0 * (2.0 * math.pi / S)
    warp = np.sin(x * freq)
    weft = np.sin(y * freq)
    weave = 0.50 * warp + 0.50 * weft + 0.28 * warp * weft
    irreg = (
        0.18 * np.sin(x * (2.0 * math.pi * 3 / S) + y * (2.0 * math.pi * 2 / S))
        + 0.14 * np.cos(x * (2.0 * math.pi * 5 / S) - y * (2.0 * math.pi * 7 / S))
    )
    fine_raw = rng.normal(0.0, 0.22, (S, S)).astype(np.float32)
    padded = cv2.copyMakeBorder(fine_raw, 2, 2, 2, 2, cv2.BORDER_WRAP)
    fine_noise = cv2.GaussianBlur(padded, (3, 3), 0.65)[2:-2, 2:-2]

    grain = 0.5 + (weave * 0.20 + irreg * 0.08 + fine_noise * 0.18)
    grain_u8 = np.clip(np.round(grain * 255.0), 0, 255).astype(np.uint8)
    save_webp(grain_u8, out_path, quality=92)
    print(f"[CanvasGrain] Saved {out_path} ({out_path.stat().st_size/1024:.1f} KB)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--artifacts-dir", required=True)
    ap.add_argument("--debug-dir", default="")
    args = ap.parse_args()

    repo = Path(__file__).resolve().parent.parent
    raw_dir = repo / "raw_scenes" / "bronze_land"
    scenes_dir = repo / "assets" / "scenes_e" / "bronze_land"
    out_dir = repo / "assets" / "scenes_e" / "bronze_land_cinema_exp"
    out_dir.mkdir(parents=True, exist_ok=True)
    debug_dir = Path(args.debug_dir) if args.debug_dir else None
    if debug_dir:
        debug_dir.mkdir(parents=True, exist_ok=True)

    art = Path(args.artifacts_dir)
    clouds_src = sorted(art.glob("sky_clouds_tile_*.jpg"))[-1]
    mtn_src = sorted(art.glob("far_mountains_inpaint_*.jpg"))[-1]
    fg_l2_src = sorted(art.glob("fg_framing_bronze_*.jpg"))[-1]
    fg_l3_src = sorted(art.glob("fg_l3_river_framing_*.jpg"))[-1]

    build_sky_clouds_tile(clouds_src, out_dir / "sky_clouds_tile.webp", debug_dir)
    p1_meta = build_plane1_and_mid_cutouts(raw_dir, scenes_dir, mtn_src, out_dir, debug_dir)

    fg_l2_meta = build_foreground_framing(
        fg_l2_src,
        out_dir / "fg_framing_bronze.webp",
        max_coverage_pct=14.0,
        keep_zones=[
            (0.00, 0.00, 0.22, 0.22),  # extreme top-left pine sprigs
            (0.82, 0.00, 1.00, 0.21),  # extreme top-right pine sprigs
            (0.00, 0.58, 0.23, 1.00),  # extreme bottom-left mossy cliff edge
            (0.77, 0.56, 1.00, 1.00),  # extreme bottom-right olive/cypress framing
        ],
        debug_dir=debug_dir,
        ref_bg_path=debug_dir / "l2_full_city.png" if debug_dir else (raw_dir / "base_wild.png"),
        tag="l2",
        corner_scale=0.78,
    )

    fg_l3_meta = build_foreground_framing(
        fg_l3_src,
        out_dir / "fg_l3_river_framing.webp",
        max_coverage_pct=13.5,
        keep_zones=[
            (0.00, 0.00, 0.26, 0.28),  # extreme top-left olive branch tip
            (0.00, 0.62, 0.25, 1.00),  # extreme bottom-left mooring post & rope
            (0.82, 0.72, 1.00, 1.00),  # extreme bottom-right tiny piling & rope
        ],
        debug_dir=debug_dir,
        ref_bg_path=repo / "raw_scenes" / "bronze_land_l3_river" / "base.png",
        tag="l3_river",
        corner_scale=0.92,
    )

    build_canvas_grain(out_dir / "canvas_grain.webp")

    manifest = {
        "version": 1,
        "experiment": "style-e-cinema-depth",
        "baseL2Dir": "./assets/scenes_e/bronze_land",
        "baseL3RiverDir": "./assets/scenes_e/bronze_land_l3_river",
        "assets": {
            "skyCloudsTile": "sky_clouds_tile.webp",
            "farMountains": "far_mountains_plane1.webp",
            "midCutoutMasks": "mid_cutout_masks.webp",
            "midCutoutWonder": "mid_cutout_wonder.webp",
            "midCutoutAlpha": "mid_cutout_alpha.webp",
            "fgFramingL2": "fg_framing_bronze.webp",
            "fgFramingL3River": "fg_l3_river_framing.webp",
            "canvasGrain": "canvas_grain.webp",
        },
        "plane1": p1_meta,
        "fgL2": fg_l2_meta,
        "fgL3River": fg_l3_meta,
    }
    with open(out_dir / "cinema_exp_manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    total_kb = sum(p.stat().st_size for p in out_dir.glob("*")) / 1024.0
    print(f"[DONE] Total new assets in {out_dir}: {total_kb:.1f} KB")


if __name__ == "__main__":
    main()
