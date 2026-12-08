#!/usr/bin/env python3
"""
Starfire 4-Layer PixiJS World Architecture — Wave 1A Asset Pipeline (v2 Polished)
Generates:
  1. assets/maps/world_continent_land.webp      (1280x720 lossless WebP, Pixelized CK3 x AoE2)
  2. assets/maps/world_continent_ocean.webp     (1280x720 lossless WebP, 100% Aquatic counterpart)
  3. assets/maps/world_ocean_scene_land.webp    (640x360 lossless WebP, Layer 3 open-sea headland)
  4. assets/maps/world_ocean_scene_ocean.webp   (640x360 lossless WebP, Layer 3 deep-sea trade canyon)
  5. assets/maps/world_continent_regions.json   (pixel-aligned polygons, anchors, roads, seaRoutes, unifiedPoly)

Optional:
  --preview <path>  renders a full 4-map + alignment verification contact sheet PNG.
"""
import argparse
import json
import math
import os
import time
import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAPS_DIR = os.path.join(ROOT_DIR, "assets", "maps")
DEFAULT_PREVIEW = (
    "/home/antigravity/.gemini/jetski/brain/"
    "v1/default/jetski_remote_agents_3p_devbox/953f7772-6f96-4acf-81b6-9ac082d401ec/"
    "scratch/v7_wave1/continent_maps_preview.png"
)

W, H = 1280, 720
SCENE_W, SCENE_H = 640, 360

BAYER_4X4 = (
    np.array(
        [
            [0, 8, 2, 10],
            [12, 4, 14, 6],
            [3, 11, 1, 9],
            [15, 7, 13, 5],
        ],
        dtype=np.float32,
    )
    / 16.0
    - 0.5
)


# =============================================================================
# 1. Deterministic Vectorized 2D Gradient Perlin Noise, fBM & Ridged Multifractal
# =============================================================================
def _perlin2d(x: np.ndarray, y: np.ndarray, seed: int) -> np.ndarray:
    """Fast vectorized 2D Perlin gradient noise returning values in roughly [-1, 1]."""
    rng = np.random.default_rng(seed)
    perm = rng.permutation(256).astype(np.int32)
    perm = np.concatenate([perm, perm])
    angles = np.linspace(0, 2 * np.pi, 16, endpoint=False, dtype=np.float32)
    gx_lut = np.cos(angles)
    gy_lut = np.sin(angles)

    xi = np.floor(x).astype(np.int32)
    yi = np.floor(y).astype(np.int32)
    xf = (x - xi).astype(np.float32)
    yf = (y - yi).astype(np.float32)

    xi &= 255
    yi &= 255

    u = xf * xf * xf * (xf * (xf * 6.0 - 15.0) + 10.0)
    v = yf * yf * yf * (yf * (yf * 6.0 - 15.0) + 10.0)

    aa = perm[perm[xi] + yi] & 15
    ab = perm[perm[xi] + yi + 1] & 15
    ba = perm[perm[xi + 1] + yi] & 15
    bb = perm[perm[xi + 1] + yi + 1] & 15

    n00 = gx_lut[aa] * xf + gy_lut[aa] * yf
    n10 = gx_lut[ba] * (xf - 1.0) + gy_lut[ba] * yf
    n01 = gx_lut[ab] * xf + gy_lut[ab] * (yf - 1.0)
    n11 = gx_lut[bb] * (xf - 1.0) + gy_lut[bb] * (yf - 1.0)

    nx0 = n00 + u * (n10 - n00)
    nx1 = n01 + u * (n11 - n01)
    return (nx0 + v * (nx1 - nx0)) * 1.4142135


def fbm2d(
    xx: np.ndarray,
    yy: np.ndarray,
    scale: float = 160.0,
    octaves: int = 5,
    lacunarity: float = 2.04,
    gain: float = 0.5,
    seed: int = 101,
) -> np.ndarray:
    """Rotated multi-octave fBM normalized roughly to [0, 1]."""
    val = np.zeros_like(xx, dtype=np.float32)
    amp = 1.0
    norm = 0.0
    freq = 1.0 / scale
    ca, sa = math.cos(0.64), math.sin(0.64)
    rx = xx * freq
    ry = yy * freq
    for i in range(octaves):
        val += amp * _perlin2d(rx, ry, seed + i * 37)
        norm += amp
        amp *= gain
        nrx = (ca * rx - sa * ry) * lacunarity + 17.31
        nry = (sa * rx + ca * ry) * lacunarity + 9.47
        rx, ry = nrx, nry
    return np.clip(0.5 + 0.5 * (val / max(norm, 1e-6)), 0.0, 1.0)


def ridged_multifractal(
    xx: np.ndarray,
    yy: np.ndarray,
    scale: float = 135.0,
    octaves: int = 5,
    lacunarity: float = 2.08,
    gain: float = 0.52,
    sharpness: float = 1.65,
    seed: int = 707,
) -> np.ndarray:
    """Musgrave-style ridged multifractal producing crisp dendritic mountain spines in [0, 1]."""
    val = np.zeros_like(xx, dtype=np.float32)
    amp = 1.0
    weight = np.ones_like(xx, dtype=np.float32)
    norm = 0.0
    freq = 1.0 / scale
    ca, sa = math.cos(0.71), math.sin(0.71)
    rx = xx * freq
    ry = yy * freq
    for i in range(octaves):
        n = _perlin2d(rx, ry, seed + i * 53)
        sig = 1.0 - np.abs(n)
        sig = np.clip(sig, 0.0, 1.0) ** sharpness
        sig *= weight
        weight = np.clip(sig * 1.85, 0.15, 1.0)
        val += sig * amp
        norm += amp
        amp *= gain
        nrx = (ca * rx - sa * ry) * lacunarity + 23.17
        nry = (sa * rx + ca * ry) * lacunarity + 11.83
        rx, ry = nrx, nry
    out = val / max(norm, 1e-6)
    return np.clip((out - out.min()) / max(out.max() - out.min(), 1e-6), 0.0, 1.0)


def smoothstep(e0, e1, x: np.ndarray) -> np.ndarray:
    denom = e1 - e0
    if isinstance(denom, np.ndarray):
        denom = np.where(np.abs(denom) < 1e-6, 1e-6, denom)
    elif abs(denom) < 1e-6:
        denom = 1e-6
    t = np.clip((x - e0) / denom, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def catmull_rom_chain(pts, samples_per_seg: int = 16):
    pts = [np.array(p, dtype=np.float32) for p in pts]
    if len(pts) < 2:
        return np.array(pts, dtype=np.float32)
    ext = [pts[0] + (pts[0] - pts[1])] + pts + [pts[-1] + (pts[-1] - pts[-2])]
    out = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for s in range(samples_per_seg):
            t = s / float(samples_per_seg)
            t2 = t * t
            t3 = t2 * t
            pt = 0.5 * (
                (2.0 * p1)
                + (-p0 + p2) * t
                + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
                + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
            )
            out.append(pt)
    out.append(pts[-1])
    return np.array(out, dtype=np.float32)


def dist_to_polyline(xx: np.ndarray, yy: np.ndarray, poly_pts: np.ndarray, widths=None):
    min_d2 = np.full(xx.shape, 1e12, dtype=np.float32)
    best_w = np.zeros(xx.shape, dtype=np.float32) if widths is not None else None
    for i in range(len(poly_pts) - 1):
        ax, ay = float(poly_pts[i, 0]), float(poly_pts[i, 1])
        bx, by = float(poly_pts[i + 1, 0]), float(poly_pts[i + 1, 1])
        vx, vy = bx - ax, by - ay
        len2 = vx * vx + vy * vy
        if len2 < 1e-6:
            continue
        t = np.clip(((xx - ax) * vx + (yy - ay) * vy) / len2, 0.0, 1.0)
        dx = xx - (ax + t * vx)
        dy = yy - (ay + t * vy)
        d2 = dx * dx + dy * dy
        closer = d2 < min_d2
        min_d2 = np.where(closer, d2, min_d2)
        if widths is not None:
            w_seg = widths[i] + t * (widths[i + 1] - widths[i])
            best_w = np.where(closer, w_seg, best_w)
    if widths is not None:
        return np.sqrt(min_d2), best_w
    return np.sqrt(min_d2)


def dist_to_polyline_fast(h: int, w: int, poly_pts: np.ndarray) -> np.ndarray:
    mask = np.ones((h, w), dtype=np.uint8)
    pts_i = np.round(poly_pts).astype(np.int32).reshape(-1, 1, 2)
    cv2.polylines(mask, [pts_i], isClosed=False, color=0, thickness=1, lineType=cv2.LINE_AA)
    return cv2.distanceTransform(mask, cv2.DIST_L2, 5)


def compute_normals_and_shading(
    elev: np.ndarray,
    z_scale: float = 115.0,
    azimuth_deg: float = 315.0,
    altitude_deg: float = 38.0,
    shadow_steps: int = 44,
    shadow_step_px: float = 1.65,
    shadow_z_scale: float = 1.0,
):
    gx = cv2.Scharr(elev, cv2.CV_32F, 1, 0) * (z_scale / 32.0)
    gy = cv2.Scharr(elev, cv2.CV_32F, 0, 1) * (z_scale / 32.0)
    inv_len = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    nx = -gx * inv_len
    ny = -gy * inv_len
    nz = inv_len
    slope = np.clip(np.sqrt(gx * gx + gy * gy) / np.sqrt(gx * gx + gy * gy + 1.0), 0.0, 1.0)

    az = math.radians(azimuth_deg)
    al = math.radians(altitude_deg)
    lx = math.sin(az) * math.cos(al)   # -0.5572 (NW)
    ly = -math.cos(az) * math.cos(al)  # -0.5572 (NW)
    lz = math.sin(al)                  # +0.6157

    ndotl = np.clip(nx * lx + ny * ly + nz * lz, 0.0, 1.0)

    hh, ww = elev.shape
    sun_dx = lx / max(math.cos(al), 1e-5)
    sun_dy = ly / max(math.cos(al), 1e-5)
    tan_alt = math.tan(al) / max(z_scale * 0.0115 * shadow_z_scale, 1e-5)

    y_idx, x_idx = np.mgrid[0:hh, 0:ww].astype(np.float32)
    max_occ = np.zeros_like(elev, dtype=np.float32)
    base_e = np.maximum(elev, 0.0)

    for s in range(1, shadow_steps + 1):
        dist = s * shadow_step_px
        sx = np.clip(np.round(x_idx + sun_dx * dist).astype(np.int32), 0, ww - 1)
        sy = np.clip(np.round(y_idx + sun_dy * dist).astype(np.int32), 0, hh - 1)
        sample_e = np.maximum(elev[sy, sx], 0.0)
        ray_h = base_e + dist * tan_alt * 0.012
        diff = sample_e - ray_h
        max_occ = np.maximum(max_occ, diff)

    cast_shadow = 1.0 - smoothstep(0.010, 0.098, max_occ)
    cast_shadow = cv2.GaussianBlur(cast_shadow, (5, 5), 1.0)

    blur_s = cv2.GaussianBlur(base_e, (0, 0), 3.5)
    blur_m = cv2.GaussianBlur(base_e, (0, 0), 11.0)
    blur_l = cv2.GaussianBlur(base_e, (0, 0), 26.0)
    cavity = (base_e - blur_s) * 2.0 + (base_e - blur_m) * 1.3 + (base_e - blur_l) * 0.65
    ao = np.clip(0.86 + cavity * 1.25, 0.45, 1.16)

    return nx, ny, nz, slope, ndotl, cast_shadow, ao


def micro_pixel_finish(
    rgb_f: np.ndarray,
    n_colors: int = 128,
    dither_amp: float = 3.8,
    micro_block_blend: float = 0.28,
    edge_preserve: float = 1.0,
    seed: int = 42,
) -> np.ndarray:
    """
    Signature Starfire 'Age of Empires II + a touch of pixelation' finish:
    - Keeps razor-sharp edges, ridges, tree crowns & masonry lines at native resolution
    - Adds subtle 2x2 pixel-cell tactile coherence on smooth gradients
    - 4x4 ordered Bayer micro-dithering in LAB lightness
    - Rich perceptual LAB palette quantization (100-136 tones -> zero harsh posterization!)
    """
    hh, ww, _ = rgb_f.shape
    rgb_u8 = np.clip(np.round(rgb_f), 0, 255).astype(np.uint8)

    gray = cv2.cvtColor(rgb_u8, cv2.COLOR_RGB2GRAY).astype(np.float32)
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    edge_mag = np.sqrt(gx * gx + gy * gy)
    edge_mask = np.clip(edge_mag / 36.0, 0.0, 1.0) * edge_preserve

    if micro_block_blend > 0.0:
        half = cv2.resize(rgb_u8, (ww // 2, hh // 2), interpolation=cv2.INTER_AREA)
        block2 = cv2.resize(half, (ww, hh), interpolation=cv2.INTER_NEAREST)
        w_blk = (micro_block_blend * (1.0 - edge_mask * 0.90))[:, :, None]
        rgb_mix = rgb_u8.astype(np.float32) * (1.0 - w_blk) + block2.astype(np.float32) * w_blk
    else:
        rgb_mix = rgb_u8.astype(np.float32)

    bgr = cv2.cvtColor(np.clip(rgb_mix, 0, 255).astype(np.uint8), cv2.COLOR_RGB2BGR)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    bayer_tiled = np.tile(BAYER_4X4, (hh // 4 + 1, ww // 4 + 1))[:hh, :ww]
    dither_w = np.clip(1.0 - edge_mask * 0.68, 0.18, 1.0)
    lab[:, :, 0] = np.clip(lab[:, :, 0] + bayer_tiled * dither_amp * dither_w, 0.0, 255.0)

    rng = np.random.default_rng(seed)
    flat_lab = lab.reshape(-1, 3)
    n_pix = flat_lab.shape[0]
    sample_n = min(48000, n_pix)
    high_idx = np.flatnonzero(edge_mask.reshape(-1) > 0.34)
    n_high = min(sample_n // 4, len(high_idx))
    idx_u = rng.choice(n_pix, size=sample_n - n_high, replace=False)
    if n_high > 0:
        idx_h = rng.choice(high_idx, size=n_high, replace=False)
        sample = flat_lab[np.concatenate([idx_u, idx_h])].astype(np.float32)
    else:
        sample = flat_lab[idx_u].astype(np.float32)

    weights = np.array([1.0, 1.38, 1.38], dtype=np.float32)
    sample_w = sample * weights
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 22, 0.35)
    cv2.setRNGSeed(seed)
    _, _, centers_w = cv2.kmeans(sample_w, n_colors, None, criteria, 1, cv2.KMEANS_PP_CENTERS)
    centers_lab = centers_w / weights

    c_norm2 = np.sum(centers_w * centers_w, axis=1)
    out_lab = np.empty_like(flat_lab, dtype=np.uint8)
    chunk = 65536
    for i0 in range(0, n_pix, chunk):
        i1 = min(i0 + chunk, n_pix)
        pw = flat_lab[i0:i1] * weights
        dist2 = c_norm2[None, :] - 2.0 * (pw @ centers_w.T)
        lbl = np.argmin(dist2, axis=1)
        out_lab[i0:i1] = np.clip(np.round(centers_lab[lbl]), 0, 255).astype(np.uint8)

    bgr_q = cv2.cvtColor(out_lab.reshape(hh, ww, 3), cv2.COLOR_LAB2BGR)
    blur = cv2.GaussianBlur(bgr_q, (3, 3), 0.7)
    bgr_sharp = cv2.addWeighted(bgr_q, 1.12, blur, -0.12, 0)
    return cv2.cvtColor(bgr_sharp, cv2.COLOR_BGR2RGB)


def save_lossless_webp(rgb: np.ndarray, path: str):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    Image.fromarray(rgb, mode="RGB").save(path, "WEBP", lossless=True, quality=100, method=6)
    return os.path.getsize(path)


# =============================================================================
# 2. Continental Shared Geography, Borders, Elevation Field & Rivers (1280x720)
# =============================================================================
def build_continent_geometry():
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

    anchors = {
        "player": [360, 470],
        "neighbor_0": [760, 235],
        "neighbor_1": [760, 495],
        "neighbor_2": [365, 220],
        "ocean": [1090, 390],
    }

    # Organic curved border polylines hugging real mountain foothills and natural watersheds!
    j_nw = (205, 118)
    j_nm = (548, 114)
    j_wm = (196, 336)
    j_ctr = (556, 358)
    j_sw = (212, 588)

    west_n2 = catmull_rom_chain([j_nw, (188, 168), (206, 226), (186, 286), j_wm], samples_per_seg=8)
    west_player = catmull_rom_chain([j_wm, (212, 392), (192, 464), (218, 528), j_sw], samples_per_seg=8)
    north_n2 = catmull_rom_chain([j_nw, (282, 106), (370, 122), (464, 108), j_nm], samples_per_seg=8)
    north_n0 = catmull_rom_chain([j_nm, (638, 128), (735, 112), (832, 128), (918, 132)], samples_per_seg=8)
    border_n2_n0 = catmull_rom_chain([j_nm, (562, 174), (538, 234), (566, 298), j_ctr], samples_per_seg=8)
    border_n2_player = catmull_rom_chain([j_wm, (278, 348), (368, 328), (466, 352), j_ctr], samples_per_seg=8)
    border_player_n1 = catmull_rom_chain([j_ctr, (568, 418), (542, 480), (562, 542), (552, 598)], samples_per_seg=8)
    # Diagonal-curving watershed between neighbor_0 (NE highlands) and neighbor_1 (SE coastal peninsula)
    border_n0_n1 = catmull_rom_chain([j_ctr, (644, 382), (744, 356), (846, 380), (944, 366)], samples_per_seg=8)

    # Multi-scale domain warp for natural indented CK3/Songs-of-Syx coastlines
    warp_x = (fbm2d(xx, yy, scale=140.0, octaves=4, seed=11) - 0.5) * 78.0
    warp_y = (fbm2d(xx, yy, scale=140.0, octaves=4, seed=29) - 0.5) * 66.0
    fine_wx = (fbm2d(xx, yy, scale=38.0, octaves=3, seed=47) - 0.5) * 24.0
    fine_wy = (fbm2d(xx, yy, scale=38.0, octaves=3, seed=61) - 0.5) * 24.0
    wx = xx + warp_x + fine_wx
    wy = yy + warp_y + fine_wy

    east_coast_x = (
        938.0
        + 32.0 * np.sin((wy - 76.0) * 0.016)
        - 38.0 * np.exp(-((wy - 262.0) / 54.0) ** 2)  # NE fjord bay for neighbor_0 port
        + 40.0 * np.exp(-((wy - 488.0) / 72.0) ** 2)  # SE sunlit Mediterranean peninsula for neighbor_1
        - 42.0 * np.exp(-((wy - 578.0) / 54.0) ** 2)  # SE harbor gulf
        + 38.0 * np.exp(-((wy - 45.0) / 62.0) ** 2)   # northern headland
    )
    south_coast_y = (
        604.0
        + 108.0 * (1.0 - smoothstep(182.0, 352.0, wx))
        - 26.0 * np.exp(-((wx - 425.0) / 58.0) ** 2)  # player sheltered southern river bay
        + 20.0 * np.exp(-((wx - 612.0) / 64.0) ** 2)  # forested rocky promontory
        - 28.0 * np.exp(-((wx - 806.0) / 76.0) ** 2)  # neighbor_1 wide Mediterranean harbor bay
        + 16.0 * np.sin(wx * 0.023)
    )

    d_east = (east_coast_x - wx) / 92.0
    d_south = (south_coast_y - wy) / 84.0
    k_smin = 0.44
    h_smin = np.clip(0.5 + 0.5 * (d_south - d_east) / k_smin, 0.0, 1.0)
    cont_sdf = d_south * (1.0 - h_smin) + d_east * h_smin - k_smin * h_smin * (1.0 - h_smin)

    coast_fbm = fbm2d(xx, yy, scale=72.0, octaves=5, seed=113) - 0.5
    coast_micro = fbm2d(xx, yy, scale=19.0, octaves=3, seed=139) - 0.5
    cont_sdf = cont_sdf + coast_fbm * 0.54 + coast_micro * 0.18

    # Guarantee 4 capitals are comfortably inland and ocean anchor & bays are cleanly open water
    for cap_id in ("player", "neighbor_0", "neighbor_1", "neighbor_2"):
        cx, cy = anchors[cap_id]
        r2 = ((xx - cx) / 74.0) ** 2 + ((yy - cy) / 60.0) ** 2
        cont_sdf = np.maximum(cont_sdf, 0.38 * np.exp(-r2) - 0.02)

    ox, oy = anchors["ocean"]
    cont_sdf -= 0.90 * np.exp(-(((xx - ox) / 118.0) ** 2 + ((yy - oy) / 118.0) ** 2))
    cont_sdf -= 0.44 * np.exp(-(((xx - 426.0) / 48.0) ** 2 + ((yy - 630.0) / 36.0) ** 2))
    cont_sdf -= 0.46 * np.exp(-(((xx - 815.0) / 62.0) ** 2 + ((yy - 622.0) / 40.0) ** 2))
    cont_sdf -= 0.40 * np.exp(-(((xx - 965.0) / 42.0) ** 2 + ((yy - 262.0) / 34.0) ** 2))

    # --- Jagged, Organic Fractal Archipelago Clusters (ZERO oval potato islands!) ---
    # Use strong domain warping + multi-lobe merged irregular shapes + tiny satellite skerries
    iw_x = (fbm2d(xx, yy, scale=44.0, octaves=4, seed=307) - 0.5) * 44.0
    iw_y = (fbm2d(xx, yy, scale=44.0, octaves=4, seed=313) - 0.5) * 44.0
    ixx = xx + iw_x
    iyy = yy + iw_y
    isl_detail = (fbm2d(xx, yy, scale=22.0, octaves=4, seed=331) - 0.5) * 0.44
    isl_ridge = ridged_multifractal(xx, yy, scale=36.0, octaves=3, sharpness=1.6, seed=353) * 0.22

    # Multi-lobe jagged island chains (strictly clear of [1090, 390] and sea routes!)
    archipelago_lobes = [
        # Northern jagged island chain (curved main isle + companion islets + skerries)
        (1152, 168, 44, 22, -0.35, 0.42),
        (1176, 186, 26, 20, 0.45, 0.36),
        (1214, 224, 30, 16, -0.55, 0.36),
        (1118, 222, 20, 12, 0.25, 0.29),
        (1112, 128, 17, 11, -0.20, 0.28),
        (1238, 182, 14, 9, 0.35, 0.26),
        # South-Eastern jagged archipelago (crescent main isle + volcanic skerries)
        (1196, 526, 46, 22, -0.52, 0.44),
        (1172, 558, 28, 18, 0.38, 0.36),
        (1228, 588, 24, 15, -0.25, 0.33),
        (1134, 608, 18, 11, 0.40, 0.28),
        (1248, 488, 15, 10, -0.45, 0.26),
        # Southern gulf scenic rocky islets
        (604, 676, 24, 11, 0.18, 0.30),
        (984, 636, 22, 12, -0.32, 0.31),
    ]
    island_sdf = np.full((H, W), -2.0, dtype=np.float32)
    for ix, iy, rx, ry, rot, pk in archipelago_lobes:
        dx = ixx - ix
        dy = iyy - iy
        cr, sr = math.cos(rot), math.sin(rot)
        ux = (dx * cr - dy * sr) / rx
        uy = (dx * sr + dy * cr) / ry
        r = np.sqrt(ux * ux + uy * uy)
        val = (1.0 - r) * pk + isl_detail + (isl_ridge - 0.11)
        island_sdf = np.maximum(island_sdf, val)

    # Keep [1090, 390] and main sea lanes strictly island-free
    island_sdf -= 0.75 * np.exp(-(((xx - ox) / 96.0) ** 2 + ((yy - oy) / 96.0) ** 2))
    island_sdf -= 0.55 * np.exp(-(((xx - 1030.0) / 56.0) ** 2 + ((yy - 180.0) / 68.0) ** 2))
    land_sdf = np.maximum(cont_sdf, island_sdf)

    # --- Base Terrain Elevation & Sweeping CK3 Tectonic Mountain Massifs ---
    # Slightly broader ridge_major scale (185px) so far-west & north peaks read as GRAND alpine massifs!
    ridge_major = ridged_multifractal(xx + warp_x * 0.42, yy + warp_y * 0.42, scale=185.0, octaves=5, sharpness=1.72, seed=501)
    ridge_fine = ridged_multifractal(xx, yy, scale=60.0, octaves=4, sharpness=1.55, seed=613)
    hills_fbm = fbm2d(xx, yy, scale=118.0, octaves=5, seed=727)
    micro_fbm = fbm2d(xx, yy, scale=28.0, octaves=3, seed=853)

    # 1. Unclickable Far-West Continental Wall (x: 0..175)
    west_wall_curve = 148.0 + 28.0 * np.sin(yy * 0.013) + (hills_fbm - 0.5) * 48.0
    west_wall_mask = 1.0 - smoothstep(west_wall_curve - 58.0, west_wall_curve + 54.0, xx)

    # 2. Unclickable Far-North Frozen Cordillera (y: 0..95)
    north_wall_curve = 86.0 + 22.0 * np.sin(xx * 0.011) + (hills_fbm - 0.5) * 40.0
    north_wall_mask = (1.0 - smoothstep(north_wall_curve - 34.0, north_wall_curve + 48.0, yy)) * (
        1.0 - smoothstep(865.0, 1025.0, xx)
    )

    # 3. NW Alpine Iron Ridges inside neighbor_2 (framing capital [365, 220], keeping basin rich & open!)
    nw_spine_a = catmull_rom_chain([(185, 128), (242, 165), (266, 232), (242, 298)], 10)
    nw_spine_b = catmull_rom_chain([(446, 122), (488, 174), (508, 246), (546, 316)], 10)
    d_nwa = dist_to_polyline_fast(H, W, nw_spine_a)
    d_nwb = dist_to_polyline_fast(H, W, nw_spine_b)
    nw_alpine_mask = np.maximum(0.76 * np.exp(-((d_nwa / 38.0) ** 2)), 0.78 * np.exp(-((d_nwb / 38.0) ** 2)))

    # 4. Natural Forested Border Ridges (organic diagonal spurs, ZERO boxy horizontal bars!)
    d_b_n2_n0 = dist_to_polyline_fast(H, W, border_n2_n0)
    d_b_pl_n1 = dist_to_polyline_fast(H, W, border_player_n1)
    d_b_n2_pl = dist_to_polyline_fast(H, W, border_n2_player)
    d_b_n0_n1 = dist_to_polyline_fast(H, W, border_n0_n1)

    # Modulate border ridges with organic noise so hills undulate in height naturally!
    ridge_var = 0.55 + 0.65 * hills_fbm
    central_spine = (
        0.70 * np.exp(-((d_b_n2_n0 / 34.0) ** 2))
        + 0.54 * np.exp(-((d_b_pl_n1 / 32.0) ** 2))
        + 0.36 * np.exp(-((d_b_n2_pl / 26.0) ** 2))
        + 0.34 * np.exp(-((d_b_n0_n1 / 28.0) ** 2))  # gentle forested watershed hills, NOT a bare brown bar!
    ) * ridge_var

    # 5. NE Copper/Tin Mountain Rim inside neighbor_0
    ne_spine_a = catmull_rom_chain([(614, 134), (664, 178), (640, 246)], 10)
    ne_spine_b = catmull_rom_chain([(828, 136), (880, 180), (874, 224)], 10)
    d_nea = dist_to_polyline_fast(H, W, ne_spine_a)
    d_neb = dist_to_polyline_fast(H, W, ne_spine_b)
    ne_highland_mask = np.maximum(0.74 * np.exp(-((d_nea / 36.0) ** 2)), 0.68 * np.exp(-((d_neb / 34.0) ** 2)))

    sw_headland = catmull_rom_chain([(185, 565), (255, 598), (315, 622)], 8)
    d_swh = dist_to_polyline_fast(H, W, sw_headland)
    sw_hill_mask = 0.46 * np.exp(-((d_swh / 40.0) ** 2))

    # Carve natural mountain passes where roads cross borders!
    passes = [
        (368, 332, 46, 36),
        (552, 480, 44, 34),
        (550, 226, 42, 34),
        (752, 360, 48, 36),
        (560, 355, 36, 32),
    ]
    pass_atten = np.ones((H, W), dtype=np.float32)
    for px, py, rx, ry in passes:
        pass_atten *= 1.0 - 0.66 * np.exp(-(((xx - px) / rx) ** 2 + ((yy - py) / ry) ** 2))

    mtn_env = np.clip(
        west_wall_mask * 1.12
        + north_wall_mask * 1.08
        + nw_alpine_mask * 0.78
        + ne_highland_mask * 0.64
        + central_spine * pass_atten
        + sw_hill_mask * 0.44,
        0.0,
        1.32,
    )

    cap_clear = np.ones((H, W), dtype=np.float32)
    for cid, rad in [("player", 72.0), ("neighbor_0", 56.0), ("neighbor_1", 68.0), ("neighbor_2", 56.0)]:
        cx, cy = anchors[cid]
        cap_clear *= 1.0 - 0.78 * np.exp(-(((xx - cx) / rad) ** 2 + ((yy - cy) / (rad * 0.85)) ** 2))

    inland_factor = smoothstep(0.0, 0.30, land_sdf)
    land_base = (
        0.065
        + 0.145 * inland_factor
        + 0.135 * hills_fbm * inland_factor
        + 0.038 * micro_fbm * inland_factor
        + mtn_env * cap_clear * (0.32 + 0.56 * ridge_major + 0.20 * ridge_fine) * smoothstep(-0.02, 0.14, land_sdf)
    )
    isl_boost = np.maximum(island_sdf, 0.0) * (0.38 + 0.78 * ridge_fine)
    land_elev = np.maximum(land_base, 0.045 + isl_boost)

    ocean_depth_raw = np.minimum(land_sdf, 0.0)
    shoal_noise = (fbm2d(xx, yy, scale=95.0, octaves=4, seed=911) - 0.5) * 0.16
    sea_elev = np.minimum(ocean_depth_raw * 0.85 + shoal_noise * smoothstep(0.0, -0.35, ocean_depth_raw), -0.004)
    elev = np.where(land_sdf > 0.0, land_elev, sea_elev).astype(np.float32)

    # --- Meandering Carved Sunlit Rivers, Headwater Brooks & Fjord-Shaped Glacial Lake ---
    r_main_ctrl = [
        (298, 94), (324, 134), (362, 168), (402, 206), (416, 258),
        (396, 308), (408, 356), (382, 404), (332, 444), (322, 492),
        (356, 538), (392, 574), (418, 608), (430, 638),
    ]
    r_main_w = [0.6, 1.3, 2.0, 2.6, 3.3, 3.7, 4.1, 4.6, 5.2, 5.8, 6.8, 8.2, 11.2, 15.0]

    # Small alpine feeder brook joining main river from NW wall
    r_nw_brook = [(216, 162), (266, 182), (314, 194), (366, 190), (400, 206)]
    r_nw_brook_w = [0.5, 1.0, 1.4, 1.8, 2.2]

    # Western Mountain Tributary joining main river near player valley
    r_west_ctrl = [(172, 376), (206, 408), (248, 424), (278, 456), (308, 468), (326, 474)]
    r_west_w = [0.5, 1.1, 1.7, 2.2, 2.8, 3.5]

    # NE Highland River (neighbor_0): winding gracefully through forested copper valley to fjord!
    r_ne_ctrl = [
        (678, 102), (696, 144), (722, 182), (718, 222),
        (766, 256), (824, 248), (878, 268), (924, 260), (962, 260),
    ]
    r_ne_w = [0.5, 1.3, 2.0, 2.7, 3.4, 4.2, 5.4, 8.2, 12.0]

    # SE Mediterranean Delta River (neighbor_1): natural meandering S-curve + delta split!
    r_se_ctrl = [
        (602, 378), (642, 404), (668, 444), (710, 466),
        (722, 510), (754, 548), (792, 588), (812, 628),
    ]
    r_se_w = [0.5, 1.2, 1.9, 2.7, 3.5, 4.6, 8.0, 12.5]

    r_se_fork_ctrl = [(724, 514), (768, 526), (812, 552), (848, 594), (866, 624)]
    r_se_fork_w = [2.2, 2.6, 3.4, 5.8, 9.0]

    river_defs = [
        (r_main_ctrl, r_main_w),
        (r_nw_brook, r_nw_brook_w),
        (r_west_ctrl, r_west_w),
        (r_ne_ctrl, r_ne_w),
        (r_se_ctrl, r_se_w),
        (r_se_fork_ctrl, r_se_fork_w),
    ]

    # Stronger organic meander warp so rivers curve like real Cartography, never stiff lines!
    riv_wig_x = (fbm2d(xx, yy, scale=36.0, octaves=3, seed=409) - 0.5) * 14.0
    riv_wig_y = (fbm2d(xx, yy, scale=36.0, octaves=3, seed=421) - 0.5) * 14.0
    rxx = xx + riv_wig_x
    ryy = yy + riv_wig_y

    river_mask = np.zeros((H, W), dtype=np.float32)
    valley_mask = np.zeros((H, W), dtype=np.float32)

    for ctrl, widths in river_defs:
        pts = catmull_rom_chain(ctrl, samples_per_seg=10)
        t_ctrl = np.linspace(0, 1, len(widths))
        t_pts = np.linspace(0, 1, len(pts))
        w_pts = np.interp(t_pts, t_ctrl, widths).astype(np.float32)
        d_r, w_r = dist_to_polyline(rxx, ryy, pts, w_pts)
        chan = 1.0 - smoothstep(w_r * 0.58, w_r * 1.18, d_r)
        val_trough = np.exp(-((d_r / (w_r * 4.8 + 18.0)) ** 2))
        river_mask = np.maximum(river_mask, chan)
        valley_mask = np.maximum(valley_mask, val_trough)

    # Organic elongated glacial alpine lake in neighbor_2 (warped natural fjord shape, NEVER a circle!)
    lw_x = (fbm2d(xx, yy, scale=28.0, octaves=3, seed=443) - 0.5) * 18.0
    lw_y = (fbm2d(xx, yy, scale=28.0, octaves=3, seed=457) - 0.5) * 16.0
    ldx = (xx + lw_x - 412.0)
    ldy = (yy + lw_y - 266.0)
    # Tilted elongated lake hugging the valley axis
    cr_l, sr_l = math.cos(0.45), math.sin(0.45)
    tarn_r = np.sqrt(((ldx * cr_l - ldy * sr_l) / 14.0) ** 2 + ((ldx * sr_l + ldy * cr_l) / 24.0) ** 2)
    tarn_mask = 1.0 - smoothstep(0.66, 1.02, tarn_r)
    river_mask = np.maximum(river_mask, tarn_mask)
    valley_mask = np.maximum(valley_mask, np.exp(-(tarn_r ** 2) * 0.42))

    # Carve valleys & channels into terrain BEFORE normal map calculation!
    land_only = (elev > 0.0).astype(np.float32)
    elev = elev - valley_mask * 0.14 * land_only * np.clip(elev / 0.34, 0.2, 1.2)
    elev = np.where(
        (elev > 0.0) & (river_mask > 0.08),
        np.maximum(0.012, elev * (1.0 - 0.62 * river_mask)),
        elev,
    )

    # Guarantee exact dry flat plateau right under all 4 capitals (preserving sea_elev < 0!)
    for cid in ("player", "neighbor_0", "neighbor_1", "neighbor_2"):
        cx, cy = anchors[cid]
        d_cap = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
        cap_m = 1.0 - smoothstep(8.0, 22.0, d_cap)
        river_mask *= 1.0 - cap_m
        elev = np.where(cap_m > 0.01, np.maximum(elev, cap_m * 0.16), elev)

    # --- Extract EXACT pixel-aligned coastal contours for regions JSON ---
    land_bin = (elev > 0.0).astype(np.uint8)
    _, lbl_img, stats, _ = cv2.connectedComponentsWithStats(land_bin, connectivity=8)
    main_lbl = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    mainland_mask = (lbl_img == main_lbl).astype(np.uint8)

    contours, _ = cv2.findContours(mainland_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    main_cnt = max(contours, key=cv2.contourArea).reshape(-1, 2)

    def trace_coast_arc(p_start, p_end):
        d_s = np.sum((main_cnt - np.array(p_start)) ** 2, axis=1)
        d_e = np.sum((main_cnt - np.array(p_end)) ** 2, axis=1)
        i_s = int(np.argmin(d_s))
        i_e = int(np.argmin(d_e))
        n = len(main_cnt)
        if i_s <= i_e:
            arc_fwd = main_cnt[i_s : i_e + 1]
            arc_bwd = np.vstack([main_cnt[i_s::-1], main_cnt[n - 1 : i_e - 1 : -1]])
        else:
            arc_fwd = np.vstack([main_cnt[i_s:], main_cnt[: i_e + 1]])
            arc_bwd = main_cnt[i_s : i_e - 1 : -1]
        fwd_bad = np.any((arc_fwd[:, 0] <= 3) | (arc_fwd[:, 1] <= 3))
        bwd_bad = np.any((arc_bwd[:, 0] <= 3) | (arc_bwd[:, 1] <= 3))
        arc = arc_bwd if (fwd_bad and not bwd_bad) else (arc_fwd if not fwd_bad else (arc_fwd if len(arc_fwd) < len(arc_bwd) else arc_bwd))
        return cv2.approxPolyDP(arc.astype(np.float32).reshape(-1, 1, 2), epsilon=3.0, closed=False).reshape(-1, 2)

    def snap_to_coast(pt):
        d2 = np.sum((main_cnt - np.array(pt)) ** 2, axis=1)
        p = main_cnt[int(np.argmin(d2))]
        return (float(p[0]), float(p[1]))

    p_ne_coast = snap_to_coast((920, 130))
    p_em_coast = snap_to_coast((948, 366))
    p_sm_coast = snap_to_coast((552, 598))
    p_sw_gulf = snap_to_coast((342, 608))

    north_n0 = catmull_rom_chain([j_nm, (638, 128), (735, 112), (832, 128), p_ne_coast], samples_per_seg=6)
    border_n0_n1 = catmull_rom_chain([j_ctr, (644, 382), (744, 356), (846, 380), p_em_coast], samples_per_seg=6)
    border_player_n1 = catmull_rom_chain([j_ctr, (568, 418), (542, 480), (562, 542), p_sm_coast], samples_per_seg=6)

    coast_n0 = trace_coast_arc(p_ne_coast, p_em_coast)
    coast_n1 = trace_coast_arc(p_em_coast, p_sm_coast)
    coast_player_gulf = trace_coast_arc(p_sm_coast, p_sw_gulf)
    south_player_inland = catmull_rom_chain([p_sw_gulf, (295, 610), (252, 602), j_sw], samples_per_seg=5)

    def simplify_pts(arr, step=3):
        if len(arr) <= 2:
            return [[int(round(p[0])), int(round(p[1]))] for p in arr]
        idx = list(range(0, len(arr) - 1, step)) + [len(arr) - 1]
        out = []
        for k in idx:
            pt = [int(round(float(arr[k][0]))), int(round(float(arr[k][1])))]
            if not out or out[-1] != pt:
                out.append(pt)
        return out

    e_west_n2 = simplify_pts(west_n2, 3)
    e_west_pl = simplify_pts(west_player, 3)
    e_north_n2 = simplify_pts(north_n2, 3)
    e_north_n0 = simplify_pts(north_n0, 3)
    e_n2_n0 = simplify_pts(border_n2_n0, 3)
    e_n2_pl = simplify_pts(border_n2_player, 3)
    e_pl_n1 = simplify_pts(border_player_n1, 3)
    e_n0_n1 = simplify_pts(border_n0_n1, 3)
    e_coast_n0 = simplify_pts(coast_n0, 1)
    e_coast_n1 = simplify_pts(coast_n1, 1)
    e_coast_pl = simplify_pts(coast_player_gulf, 1)
    e_south_pl = simplify_pts(south_player_inland, 2)

    def stitch(*chains):
        pts = []
        for ch in chains:
            for p in ch:
                if not pts or pts[-1] != p:
                    pts.append(p)
        if len(pts) > 2 and pts[0] == pts[-1]:
            pts.pop()
        return pts

    poly_n2 = stitch(e_north_n2, e_n2_n0, list(reversed(e_n2_pl)), list(reversed(e_west_n2)))
    poly_n0 = stitch(e_north_n0, e_coast_n0, list(reversed(e_n0_n1)), list(reversed(e_n2_n0)))
    poly_n1 = stitch(e_n0_n1, e_coast_n1, list(reversed(e_pl_n1)))
    poly_pl = stitch(e_n2_pl, e_pl_n1, e_coast_pl, e_south_pl, list(reversed(e_west_pl)))
    unified_poly = stitch(
        e_north_n2, e_north_n0, e_coast_n0, e_coast_n1, e_coast_pl,
        e_south_pl, list(reversed(e_west_pl)), list(reversed(e_west_n2)),
    )

    ocean_outer_east_south = [
        [int(round(p_ne_coast[0])) + 16, 76],
        [1065, 72],
        [1246, 76],
        [1262, 118],
        [1264, 380],
        [1260, 668],
        [1224, 702],
        [980, 706],
        [680, 708],
        [366, 704],
        [342, 680],
        [int(round(p_sw_gulf[0])), int(round(p_sw_gulf[1]))],
    ]
    poly_ocean = stitch(e_coast_n0, e_coast_n1, e_coast_pl, list(reversed(ocean_outer_east_south)))

    port_pl = [int(round(v)) for v in snap_to_coast((418, 594))]
    port_n0 = [int(round(v)) for v in snap_to_coast((926, 260))]
    port_n1 = [int(round(v)) for v in snap_to_coast((825, 588))]
    port_n2 = [412, 266]  # Highland alpine lake wharf inside neighbor_2

    roads_raw = [
        ("player", "neighbor_2", [(360, 470), (356, 412), (370, 342), (380, 282), (365, 220)]),
        ("player", "neighbor_1", [(360, 470), (448, 488), (550, 478), (656, 492), (760, 495)]),
        ("player", "neighbor_0", [(360, 470), (446, 414), (556, 356), (656, 302), (760, 235)]),
        ("neighbor_2", "neighbor_0", [(365, 220), (455, 214), (550, 226), (656, 238), (760, 235)]),
        ("neighbor_0", "neighbor_1", [(760, 235), (772, 298), (754, 362), (768, 428), (760, 495)]),
    ]
    roads = [{"from": f, "to": t, "points": simplify_pts(catmull_rom_chain(c, 6), 2)} for f, t, c in roads_raw]

    sea_routes_raw = [
        ("player", "neighbor_1", [port_pl, (466, 648), (568, 636), (685, 650), (775, 632), port_n1]),
        ("neighbor_1", "ocean", [port_n1, (898, 616), (998, 558), (1062, 476), (1090, 390)]),
        ("neighbor_0", "ocean", [port_n0, (985, 268), (1042, 314), (1090, 390)]),
        ("ocean", "east_frontier", [(1090, 390), (1162, 378), (1236, 362)]),
        ("ocean", "north_archipelago", [(1090, 390), (1054, 292), (1026, 202), (1036, 126)]),
    ]
    sea_routes = [{"from": f, "to": t, "points": simplify_pts(catmull_rom_chain(c, 6), 2)} for f, t, c in sea_routes_raw]

    def poly_bounds(poly):
        xs = [p[0] for p in poly]
        ys = [p[1] for p in poly]
        return [min(xs), min(ys), max(xs), max(ys)]

    regions_json = {
        "width": W,
        "height": H,
        "nations": [
            {
                "id": "player", "name": "我方文明", "oceanName": "潮汐源邦",
                "poly": poly_pl, "capital": anchors["player"], "port": port_pl,
                "labelPos": [360, 514], "color": "#4E9E56", "oceanColor": "#35C4BA",
                "bounds": poly_bounds(poly_pl),
            },
            {
                "id": "neighbor_0", "name": "东境山谷邦", "oceanName": "海岭锡礁邦",
                "poly": poly_n0, "capital": anchors["neighbor_0"], "port": port_n0,
                "labelPos": [758, 278], "color": "#C9893C", "oceanColor": "#3B93B8",
                "bounds": poly_bounds(poly_n0),
            },
            {
                "id": "neighbor_1", "name": "南岸商港邦", "oceanName": "暖流藻海邦",
                "poly": poly_n1, "capital": anchors["neighbor_1"], "port": port_n1,
                "labelPos": [762, 536], "color": "#C85A4B", "oceanColor": "#8C65B8",
                "bounds": poly_bounds(poly_n1),
            },
            {
                "id": "neighbor_2", "name": "北原铁脊邦", "oceanName": "黑烟囱矿邦",
                "poly": poly_n2, "capital": anchors["neighbor_2"], "port": port_n2,
                "labelPos": [365, 176], "color": "#587EA8", "oceanColor": "#2C68A6",
                "bounds": poly_bounds(poly_n2),
            },
        ],
        "ocean": {
            "id": "ocean", "name": "无尽大洋", "oceanName": "深渊洋流",
            "poly": poly_ocean, "center": anchors["ocean"], "labelPos": [1090, 428],
            "color": "#267BA8", "oceanColor": "#154A8A",
            "waypoints": [[490, 646], [720, 648], [995, 558], [1090, 390], [1046, 260], [1185, 372]],
        },
        "roads": roads,
        "seaRoutes": sea_routes,
        "unifiedPoly": unified_poly,
    }

    return {
        "xx": xx, "yy": yy, "elev": elev, "land_sdf": land_sdf, "mainland_mask": mainland_mask,
        "river_mask": river_mask, "valley_mask": valley_mask, "ridge_major": ridge_major,
        "ridge_fine": ridge_fine, "hills_fbm": hills_fbm, "micro_fbm": micro_fbm,
        "mtn_env": mtn_env, "anchors": anchors, "regions": regions_json,
    }


# =============================================================================
# 3. Render World Continent — Land (Pixelized CK3 x AoE2, 1280x720)
# =============================================================================
def _stamp_lush_woodlands_land(
    img: np.ndarray,
    elev: np.ndarray,
    slope: np.ndarray,
    river_mask: np.ndarray,
    anchors: dict,
    ndotl: np.ndarray,
    cast_shadow: np.ndarray,
    seed: int = 2026,
):
    """
    Renders COHESIVE, LUSH Songs-of-Syx / AoE2 forest canopy clusters (dense overlapping
    3-5px sunlit crowns over shaded forest-floor under-tint, leaving clean sunlit meadows
    between woodland belts — ZERO sparse pepper dots!).
    """
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

    # Cohesive woodland patches (sharp smoothstep creates distinct groves + open sunny meadows!)
    macro_wood = fbm2d(xx, yy, scale=74.0, octaves=4, seed=1401)
    edge_wood = fbm2d(xx, yy, scale=24.0, octaves=3, seed=1433)
    wood_field = macro_wood * 0.72 + edge_wood * 0.28

    pine_w = smoothstep(375.0, 155.0, yy) * 0.85 + smoothstep(0.32, 0.49, elev) * 0.85
    med_w = smoothstep(515.0, 750.0, xx) * smoothstep(355.0, 490.0, yy)

    # Clear sunlit meadows around all 4 capitals AND main roads!
    clear_mask = np.ones((H, W), dtype=np.float32)
    for cid, rad in [("player", 40.0), ("neighbor_0", 34.0), ("neighbor_1", 40.0), ("neighbor_2", 32.0)]:
        cx, cy = anchors[cid]
        d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
        clear_mask *= smoothstep(rad * 0.7, rad * 1.35, d)

    elev_ok = smoothstep(0.055, 0.135, elev) * (1.0 - smoothstep(0.45, 0.59, elev))
    slope_ok = 1.0 - smoothstep(0.40, 0.64, slope)
    riv_ok = 1.0 - smoothstep(0.04, 0.22, river_mask)

    # Boost dense lush forests along central border hills, NE highlands (neighbor_0), and NW taiga
    ne_boost = smoothstep(480.0, 620.0, xx) * (1.0 - smoothstep(340.0, 440.0, yy)) * 0.12
    border_boost = np.exp(-(((xx - 555.0) / 56.0) ** 2)) * 0.12
    # Sharp cohesive woodland threshold -> clean open sunlit plains + lush dense woods!
    wood_mask = smoothstep(0.485, 0.605, wood_field + ne_boost + border_boost - med_w * 0.08)
    wood_mask *= elev_ok * slope_ok * riv_ok * clear_mask

    # Step 1: Paint rich shaded forest-floor under-tint beneath cohesive woodland groves!
    # This unifies individual 4px tree tufts into lush continuous forest canopies like Songs of Syx!
    floor_col = (
        np.array([56.0, 82.0, 36.0], dtype=np.float32) * (1.0 - pine_w[:, :, None] * 0.6)
        + np.array([34.0, 60.0, 44.0], dtype=np.float32) * (pine_w[:, :, None] * 0.6)
    )
    lit_floor = (0.58 + 0.48 * ndotl * (0.45 + 0.55 * cast_shadow))[:, :, None]
    w_fl = (wood_mask * 0.58)[:, :, None]
    img[:] = img * (1.0 - w_fl) + (floor_col * lit_floor) * w_fl

    # Step 2: Dense overlapping 3-5px pixel tree crowns inside woodland patches (spacing 3px!)
    xs, ys = [], []
    for gy in range(8, H - 8, 3):
        for gx in range(8, W - 8, 3):
            jx = gx + int(rng.integers(-1, 2))
            jy = gy + int(rng.integers(-1, 2))
            if 4 <= jx < W - 4 and 4 <= jy < H - 4:
                p = float(wood_mask[jy, jx])
                if p > 0.24 and rng.random() < (0.35 + 0.62 * p):
                    xs.append(jx)
                    ys.append(jy)

    order = np.argsort(ys)
    xs = [xs[i] for i in order]
    ys = [ys[i] for i in order]

    oak_palettes = [
        (np.array([128.0, 158.0, 68.0]), np.array([78.0, 112.0, 44.0]), np.array([42.0, 66.0, 26.0])),
        (np.array([142.0, 166.0, 72.0]), np.array([88.0, 118.0, 48.0]), np.array([48.0, 72.0, 28.0])),
        (np.array([112.0, 142.0, 58.0]), np.array([66.0, 98.0, 38.0]), np.array([36.0, 58.0, 24.0])),
        (np.array([156.0, 158.0, 72.0]), np.array([104.0, 118.0, 48.0]), np.array([56.0, 72.0, 28.0])),
    ]
    pine_palettes = [
        (np.array([78.0, 116.0, 74.0]), np.array([44.0, 76.0, 52.0]), np.array([22.0, 44.0, 34.0])),
        (np.array([68.0, 106.0, 70.0]), np.array([38.0, 68.0, 48.0]), np.array([20.0, 38.0, 30.0])),
        (np.array([92.0, 126.0, 80.0]), np.array([54.0, 86.0, 58.0]), np.array([28.0, 50.0, 36.0])),
    ]
    med_palettes = [
        (np.array([118.0, 140.0, 72.0]), np.array([74.0, 98.0, 48.0]), np.array([40.0, 58.0, 28.0])),
        (np.array([96.0, 120.0, 64.0]), np.array([56.0, 80.0, 42.0]), np.array([32.0, 48.0, 26.0])),
    ]

    for x, y in zip(xs, ys):
        pw = float(pine_w[y, x])
        mw = float(med_w[y, x])
        lit = 0.64 + 0.44 * float(ndotl[y, x]) * (0.46 + 0.54 * float(cast_shadow[y, x]))

        if pw > 0.50 and rng.random() < pw:
            hi, mid, dk = pine_palettes[int(rng.integers(0, len(pine_palettes)))]
            img[y + 1, x + 1] *= 0.72
            img[y - 2, x] = hi * lit
            img[y - 1, x - 1] = hi * lit * 0.96
            img[y - 1, x] = mid * lit
            img[y - 1, x + 1] = dk * lit
            img[y, x - 1] = mid * lit * 0.96
            img[y, x] = mid * lit * 0.90
            img[y, x + 1] = dk * lit * 0.86
            img[y + 1, x] = dk * lit * 0.80
        elif mw > 0.45 and rng.random() < 0.62:
            hi, mid, dk = med_palettes[int(rng.integers(0, len(med_palettes)))]
            img[y + 1, x + 1] *= 0.72
            if rng.random() < 0.48:
                img[y - 2, x] = hi * lit
                img[y - 1, x] = mid * lit
                img[y, x] = mid * lit * 0.90
                img[y + 1, x] = dk * lit * 0.84
            else:
                img[y - 1, x - 1] = hi * lit
                img[y - 1, x] = hi * lit * 0.96
                img[y, x - 1] = mid * lit
                img[y, x] = mid * lit * 0.94
                img[y, x + 1] = dk * lit
                img[y + 1, x] = dk * lit * 0.86
        else:
            hi, mid, dk = oak_palettes[int(rng.integers(0, len(oak_palettes)))]
            img[y + 1, x + 1] *= 0.70
            img[y + 1, x + 2] *= 0.78
            if rng.random() < 0.46:
                img[y - 2, x - 1] = hi * lit * 1.03
                img[y - 2, x] = hi * lit
                img[y - 1, x - 2] = hi * lit * 0.96
                img[y - 1, x - 1] = hi * lit * 1.04
                img[y - 1, x] = mid * lit * 1.04
                img[y - 1, x + 1] = mid * lit * 0.92
                img[y, x - 1] = mid * lit
                img[y, x] = mid * lit * 0.94
                img[y, x + 1] = dk * lit * 0.92
                img[y + 1, x - 1] = dk * lit * 0.90
                img[y + 1, x] = dk * lit * 0.84
            else:
                img[y - 1, x - 1] = hi * lit * 1.02
                img[y - 1, x] = hi * lit * 0.96
                img[y, x - 1] = mid * lit
                img[y, x] = mid * lit * 0.95
                img[y, x + 1] = dk * lit * 0.92
                img[y + 1, x] = dk * lit * 0.86


def render_continent_land(geo: dict) -> np.ndarray:
    xx, yy = geo["xx"], geo["yy"]
    elev = geo["elev"]
    river_mask = geo["river_mask"]
    valley_mask = geo["valley_mask"]
    micro_fbm = geo["micro_fbm"]
    ridge_fine = geo["ridge_fine"]

    nx, ny, nz, slope, ndotl, cast_shadow, ao = compute_normals_and_shading(
        elev, z_scale=122.0, azimuth_deg=315.0, altitude_deg=38.0, shadow_steps=46, shadow_step_px=1.6
    )

    biome_noise = fbm2d(xx, yy, scale=92.0, octaves=4, seed=2111)
    med_climate = smoothstep(505.0, 745.0, xx) * smoothstep(335.0, 485.0, yy)
    cold_climate = np.clip(
        smoothstep(375.0, 145.0, yy) * (1.0 - smoothstep(540.0, 820.0, xx) * 0.45)
        + smoothstep(135.0, 40.0, yy) * 0.65,
        0.0,
        1.0,
    )
    copper_climate = smoothstep(520.0, 680.0, xx) * (1.0 - smoothstep(325.0, 420.0, yy)) * smoothstep(95.0, 165.0, yy)

    c_lush_meadow = np.array([142.0, 164.0, 72.0], dtype=np.float32)
    c_warm_grass = np.array([158.0, 168.0, 80.0], dtype=np.float32)
    c_golden_med = np.array([182.0, 172.0, 92.0], dtype=np.float32)
    c_upland_olive = np.array([112.0, 134.0, 64.0], dtype=np.float32)
    c_taiga_meadow = np.array([98.0, 124.0, 72.0], dtype=np.float32)
    c_sand_beach = np.array([216.0, 198.0, 144.0], dtype=np.float32)

    c_granite_slate = np.array([120.0, 124.0, 124.0], dtype=np.float32)
    c_warm_limestone = np.array([168.0, 154.0, 122.0], dtype=np.float32)
    c_copper_rock = np.array([144.0, 120.0, 92.0], dtype=np.float32)
    c_snow = np.array([236.0, 241.0, 246.0], dtype=np.float32)

    grass = c_lush_meadow * (1.0 - biome_noise[:, :, None] * 0.44) + c_warm_grass * (biome_noise[:, :, None] * 0.44)
    grass = grass * (1.0 - med_climate[:, :, None] * 0.62) + c_golden_med * (med_climate[:, :, None] * 0.62)
    grass = grass * (1.0 - cold_climate[:, :, None] * 0.56) + c_taiga_meadow * (cold_climate[:, :, None] * 0.56)
    hi_upland = smoothstep(0.24, 0.48, elev)[:, :, None]
    grass = grass * (1.0 - hi_upland * 0.52) + c_upland_olive * (hi_upland * 0.52)
    flood_green = (valley_mask * smoothstep(0.02, 0.10, elev) * (1.0 - smoothstep(0.36, 0.55, elev)))[:, :, None]
    grass = grass * (1.0 - flood_green * 0.45) + np.array([132.0, 166.0, 68.0]) * (flood_green * 0.45)

    beach_w = np.clip(
        (1.0 - smoothstep(0.015, 0.082, elev))
        * (1.0 - smoothstep(0.28, 0.48, slope))
        * (0.48 + 0.52 * med_climate + 0.35 * smoothstep(320.0, 560.0, yy)),
        0.0,
        0.92,
    )[:, :, None]
    albedo = grass * (1.0 - beach_w) + c_sand_beach * beach_w

    rock_col = (
        c_granite_slate * (1.0 - med_climate[:, :, None] * 0.55 - copper_climate[:, :, None] * 0.48)
        + c_warm_limestone * (med_climate[:, :, None] * 0.55)
        + c_copper_rock * (copper_climate[:, :, None] * 0.48)
    )
    strata = 0.88 + 0.24 * (0.5 + 0.5 * np.sin(elev * 36.0 + micro_fbm * 5.0))
    rock_col *= strata[:, :, None]

    rock_w = np.clip(
        smoothstep(0.36, 0.66, slope) * 0.90 + smoothstep(0.49, 0.74, elev) * 0.88,
        0.0,
        1.0,
    )[:, :, None]
    albedo = albedo * (1.0 - rock_w) + rock_col * rock_w

    snow_line = 0.76 - cold_climate * 0.20 - (micro_fbm - 0.5) * 0.08
    snow_w = np.clip(
        smoothstep(snow_line - 0.04, snow_line + 0.09, elev)
        * (1.0 - smoothstep(0.56, 0.80, slope) * 0.78)
        * (0.72 + 0.28 * ridge_fine),
        0.0,
        0.95,
    )[:, :, None]
    albedo = albedo * (1.0 - snow_w) + c_snow * snow_w

    grain = (fbm2d(xx, yy, scale=11.0, octaves=2, seed=2999) - 0.5) * 14.0
    albedo += grain[:, :, None]

    # Real 3D Directional Lighting (NW 315° warm sun, cool slate-olive shadows, raymarched cast shadows)
    sun_vis = (0.32 + 0.68 * cast_shadow) * ndotl
    warm_sun = np.array([1.22, 1.13, 0.93], dtype=np.float32)
    cool_shd = np.array([0.48, 0.55, 0.63], dtype=np.float32)
    light_rgb = cool_shd[None, None, :] + (warm_sun - cool_shd)[None, None, :] * np.clip(sun_vis * 1.28, 0.0, 1.15)[:, :, None]
    ridge_rim = smoothstep(0.68, 0.95, ndotl) * smoothstep(0.38, 0.78, elev) * cast_shadow
    land_rgb = albedo * light_rgb * ao[:, :, None] + ridge_rim[:, :, None] * np.array([24.0, 22.0, 16.0])

    # Seamless sunlit turquoise-cerulean rivers blending smoothly into coastal shallows at river mouths!
    land_bin = (elev > 0.0).astype(np.uint8)
    dist_sea = cv2.distanceTransform(land_bin, cv2.DIST_L2, 5).astype(np.float32)
    mouth_blend = 1.0 - smoothstep(0.0, 26.0, dist_sea)

    riv_bank = smoothstep(0.03, 0.24, river_mask) * (1.0 - smoothstep(0.36, 0.64, river_mask))
    bank_col = np.array([196.0, 182.0, 134.0], dtype=np.float32)
    land_rgb = land_rgb * (1.0 - riv_bank[:, :, None] * 0.45) + bank_col * (riv_bank[:, :, None] * 0.45)

    riv_core = smoothstep(0.24, 0.66, river_mask)
    riv_glint = 0.94 + 0.14 * ndotl + 0.10 * (micro_fbm - 0.5)
    c_riv_inland = np.array([58.0, 158.0, 182.0], dtype=np.float32)
    c_riv_mouth = np.array([92.0, 200.0, 202.0], dtype=np.float32)
    riv_base = c_riv_inland * (1.0 - mouth_blend[:, :, None]) + c_riv_mouth * mouth_blend[:, :, None]
    riv_col = riv_base * riv_glint[:, :, None]
    riv_center = smoothstep(0.66, 0.95, river_mask)[:, :, None]
    riv_col = riv_col * (1.0 - riv_center * 0.30) + np.array([112.0, 208.0, 212.0]) * (riv_center * 0.30)
    land_rgb = land_rgb * (1.0 - riv_core[:, :, None]) + riv_col * riv_core[:, :, None]

    # --- Sparkling Turquoise-to-Sapphire Ocean with Bathymetry & Surf Foam ---
    dist_land = cv2.distanceTransform(1 - land_bin, cv2.DIST_L2, 5).astype(np.float32)
    shoal_warp = (fbm2d(xx, yy, scale=86.0, octaves=4, seed=3101) - 0.5) * 34.0
    reef_micro = (fbm2d(xx, yy, scale=24.0, octaves=3, seed=3137) - 0.5) * 14.0
    eff_depth = np.maximum(dist_land + shoal_warp + reef_micro, 0.0)

    d_stops = np.array([0.0, 12.0, 36.0, 82.0, 162.0, 275.0], dtype=np.float32)
    c_stops = np.array(
        [
            [106.0, 208.0, 206.0],
            [64.0, 180.0, 188.0],
            [40.0, 144.0, 174.0],
            [28.0, 106.0, 154.0],
            [19.0, 74.0, 126.0],
            [13.0, 50.0, 96.0],
        ],
        dtype=np.float32,
    )
    ocean_rgb = np.zeros((H, W, 3), dtype=np.float32)
    for c in range(3):
        ocean_rgb[:, :, c] = np.interp(eff_depth, d_stops, c_stops[:, c])

    wave_h = fbm2d(xx * 0.52, yy * 1.85, scale=28.0, octaves=3, seed=3251)
    wave_fine = fbm2d(xx * 0.42, yy * 2.2, scale=11.0, octaves=2, seed=3299)
    ocean_rgb += (wave_h[:, :, None] - 0.5) * np.array([12.0, 18.0, 22.0])
    glint = smoothstep(0.76, 0.89, wave_fine) * (0.45 + 0.55 * smoothstep(240.0, 20.0, dist_land))
    ocean_rgb += glint[:, :, None] * np.array([30.0, 44.0, 48.0])

    # Delicate stippled abyssal bathymetry contours
    shelf_ring1 = np.exp(-(((eff_depth - 68.0) / 3.0) ** 2)) * 0.13
    shelf_ring2 = np.exp(-(((eff_depth - 154.0) / 4.0) ** 2)) * 0.11
    ocean_rgb += (shelf_ring1 + shelf_ring2)[:, :, None] * np.array([16.0, 30.0, 38.0])

    # Crisp pixel coastal surf foam (suppressed smoothly right inside river mouth outlets!)
    foam_noise = fbm2d(xx, yy, scale=13.0, octaves=2, seed=3407)
    surf_primary = (dist_land > 0.5) & (dist_land < 2.2 + foam_noise * 2.3)
    surf_secondary = (dist_land > 4.2) & (dist_land < 5.5) & (foam_noise > 0.56)
    foam_mask = np.where(surf_primary, 0.64, np.where(surf_secondary, 0.30, 0.0)).astype(np.float32)
    foam_mask *= 1.0 - smoothstep(0.25, 0.65, river_mask)
    ocean_rgb = ocean_rgb * (1.0 - foam_mask[:, :, None]) + np.array([224.0, 244.0, 246.0]) * foam_mask[:, :, None]

    is_land = elev > 0.0
    # Smoothly blend river-mouth turquoise across the shoreline so delta outlets have ZERO 1px seam!
    mouth_ocean_blend = (~is_land) & (dist_land < 12.0) & (river_mask > 0.25)
    if np.any(mouth_ocean_blend):
        bm = (smoothstep(0.25, 0.72, river_mask) * (1.0 - smoothstep(0.0, 12.0, dist_land)))[:, :, None]
        ocean_rgb = ocean_rgb * (1.0 - bm * 0.55) + np.array([98.0, 204.0, 204.0]) * (bm * 0.55)
    img = np.where(is_land[:, :, None], land_rgb, ocean_rgb)
    # Crisp subtle shoreline lip (skipped cleanly around river water outlets!)
    shore_lip = is_land & (dist_sea <= 1.4) & (river_mask < 0.18)
    img[shore_lip] *= np.array([0.84, 0.87, 0.86], dtype=np.float32)

    # Stamp cohesive lush woodland canopies!
    _stamp_lush_woodlands_land(img, elev, slope, river_mask, geo["anchors"], ndotl, cast_shadow)

    nw_glow = (1.0 - smoothstep(0.0, 900.0, np.sqrt(xx * xx + yy * yy))) * 0.055
    img *= 1.0 + nw_glow[:, :, None] * np.array([1.2, 1.05, 0.75])

    return micro_pixel_finish(img, n_colors=132, dither_amp=3.6, micro_block_blend=0.28, edge_preserve=1.0, seed=101)


# =============================================================================
# 4. Render World Continent — Aquatic Ocean Counterpart (1280x720)
# =============================================================================
def _stamp_lush_reef_beds_ocean(
    img: np.ndarray,
    elev: np.ndarray,
    slope: np.ndarray,
    river_mask: np.ndarray,
    anchors: dict,
    ndotl: np.ndarray,
    cast_shadow: np.ndarray,
    seed: int = 4099,
):
    """
    Renders COHESIVE underwater kelp groves & sculpted coral-garden beds (leaving serene sunlit
    pearl-aqua sandy basins clear between reef clusters — ZERO noisy magenta scatter!).
    100% aquatic palette: deep sea-teal kelp, plum-violet & soft lavender-rose corals, cyan sea fans.
    """
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

    macro_reef = fbm2d(xx, yy, scale=74.0, octaves=4, seed=4111)
    edge_reef = fbm2d(xx, yy, scale=24.0, octaves=3, seed=4153)
    reef_field = macro_reef * 0.72 + edge_reef * 0.28

    coral_garden_w = smoothstep(505.0, 745.0, xx) * smoothstep(340.0, 485.0, yy)
    rift_w = smoothstep(380.0, 150.0, yy) * (1.0 - smoothstep(540.0, 760.0, xx) * 0.5)

    clear_mask = np.ones((H, W), dtype=np.float32)
    for cid, rad in [("player", 40.0), ("neighbor_0", 34.0), ("neighbor_1", 40.0), ("neighbor_2", 32.0)]:
        cx, cy = anchors[cid]
        d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
        clear_mask *= smoothstep(rad * 0.7, rad * 1.35, d)

    elev_ok = smoothstep(0.055, 0.135, elev) * (1.0 - smoothstep(0.45, 0.59, elev))
    slope_ok = 1.0 - smoothstep(0.40, 0.64, slope)
    chan_ok = 1.0 - smoothstep(0.04, 0.22, river_mask)

    ne_boost = smoothstep(480.0, 620.0, xx) * (1.0 - smoothstep(340.0, 440.0, yy)) * 0.10
    reef_mask = smoothstep(0.49, 0.61, reef_field + ne_boost) * elev_ok * slope_ok * chan_ok * clear_mask

    # Cohesive shaded kelp/coral seabed bed tint underneath reef groves!
    bed_kelp = np.array([22.0, 88.0, 108.0], dtype=np.float32)
    bed_coral = np.array([56.0, 74.0, 118.0], dtype=np.float32)
    bed_col = bed_kelp * (1.0 - coral_garden_w[:, :, None] * 0.65) + bed_coral * (coral_garden_w[:, :, None] * 0.65)
    lit_bed = (0.62 + 0.44 * ndotl * (0.48 + 0.52 * cast_shadow))[:, :, None]
    w_bed = (reef_mask * 0.56)[:, :, None]
    img[:] = img * (1.0 - w_bed) + (bed_col * lit_bed) * w_bed

    xs, ys = [], []
    for gy in range(8, H - 8, 3):
        for gx in range(8, W - 8, 3):
            jx = gx + int(rng.integers(-1, 2))
            jy = gy + int(rng.integers(-1, 2))
            if 4 <= jx < W - 4 and 4 <= jy < H - 4:
                p = float(reef_mask[jy, jx])
                if p > 0.25 and rng.random() < (0.34 + 0.58 * p):
                    xs.append(jx)
                    ys.append(jy)

    order = np.argsort(ys)
    xs = [xs[i] for i in order]
    ys = [ys[i] for i in order]

    kelp_palettes = [
        (np.array([62.0, 174.0, 182.0]), np.array([30.0, 122.0, 138.0]), np.array([15.0, 72.0, 96.0])),
        (np.array([76.0, 192.0, 200.0]), np.array([36.0, 136.0, 152.0]), np.array([18.0, 82.0, 108.0])),
        (np.array([52.0, 156.0, 176.0]), np.array([24.0, 106.0, 132.0]), np.array([13.0, 62.0, 90.0])),
    ]
    # Harmonized cool sea-violet, soft orchid-lavender & glowing aqua coral tufts (blends naturally, never garish red!)
    coral_palettes = [
        (np.array([164.0, 132.0, 196.0]), np.array([108.0, 82.0, 150.0]), np.array([58.0, 44.0, 102.0])),
        (np.array([182.0, 134.0, 176.0]), np.array([124.0, 82.0, 130.0]), np.array([68.0, 46.0, 90.0])),
        (np.array([112.0, 224.0, 232.0]), np.array([56.0, 168.0, 190.0]), np.array([24.0, 102.0, 136.0])),
    ]
    rift_tube_palettes = [
        (np.array([106.0, 234.0, 244.0]), np.array([46.0, 154.0, 186.0]), np.array([20.0, 86.0, 124.0])),
        (np.array([128.0, 168.0, 224.0]), np.array([68.0, 108.0, 170.0]), np.array([32.0, 62.0, 118.0])),
    ]

    for x, y in zip(xs, ys):
        cw = float(coral_garden_w[y, x])
        rw = float(rift_w[y, x])
        lit = 0.66 + 0.40 * float(ndotl[y, x]) * (0.48 + 0.52 * float(cast_shadow[y, x]))

        if cw > 0.44 and rng.random() < 0.72:
            hi, mid, dk = coral_palettes[int(rng.integers(0, len(coral_palettes)))]
            img[y + 1, x + 1] *= 0.74
            img[y - 1, x - 1] = hi * lit
            img[y - 1, x] = hi * lit * 0.96
            img[y, x - 1] = mid * lit
            img[y, x] = mid * lit * 0.95
            img[y, x + 1] = dk * lit
            img[y + 1, x] = dk * lit * 0.88
        elif rw > 0.50:
            hi, mid, dk = rift_tube_palettes[int(rng.integers(0, len(rift_tube_palettes)))]
            img[y + 1, x + 1] *= 0.72
            img[y - 2, x] = hi * lit * 1.05
            img[y - 1, x] = mid * lit
            img[y, x - 1] = mid * lit * 0.94
            img[y, x] = dk * lit
            img[y + 1, x] = dk * lit * 0.86
        else:
            hi, mid, dk = kelp_palettes[int(rng.integers(0, len(kelp_palettes)))]
            img[y + 1, x + 1] *= 0.72
            img[y - 2, x] = hi * lit
            img[y - 1, x - 1] = hi * lit * 0.96
            img[y - 1, x] = mid * lit
            img[y, x - 1] = mid * lit * 0.94
            img[y, x] = mid * lit * 0.90
            img[y, x + 1] = dk * lit * 0.88
            img[y + 1, x] = dk * lit * 0.82


def render_continent_ocean(geo: dict) -> np.ndarray:
    xx, yy = geo["xx"], geo["yy"]
    elev = geo["elev"]
    river_mask = geo["river_mask"]
    micro_fbm = geo["micro_fbm"]
    ridge_major = geo["ridge_major"]
    ridge_fine = geo["ridge_fine"]

    nx, ny, nz, slope, ndotl, cast_shadow, ao = compute_normals_and_shading(
        elev, z_scale=118.0, azimuth_deg=315.0, altitude_deg=38.0, shadow_steps=44, shadow_step_px=1.6
    )

    biome_noise = fbm2d(xx, yy, scale=92.0, octaves=4, seed=5111)
    atoll_zone = smoothstep(495.0, 740.0, xx) * smoothstep(325.0, 480.0, yy)
    rift_zone = np.clip(
        smoothstep(380.0, 145.0, yy) * (1.0 - smoothstep(540.0, 820.0, xx) * 0.45)
        + smoothstep(135.0, 40.0, yy) * 0.65,
        0.0,
        1.0,
    )
    mineral_ne = smoothstep(520.0, 680.0, xx) * (1.0 - smoothstep(325.0, 420.0, yy)) * smoothstep(95.0, 165.0, yy)

    c_aqua_shelf = np.array([64.0, 186.0, 194.0], dtype=np.float32)
    c_pearl_sand = np.array([116.0, 212.0, 214.0], dtype=np.float32)
    c_kelp_teal = np.array([38.0, 138.0, 158.0], dtype=np.float32)
    c_atoll_turq = np.array([82.0, 204.0, 208.0], dtype=np.float32)
    c_basalt_slate = np.array([42.0, 92.0, 126.0], dtype=np.float32)
    c_indigo_ridge = np.array([30.0, 68.0, 112.0], dtype=np.float32)
    c_mineral_teal = np.array([52.0, 134.0, 160.0], dtype=np.float32)

    shelf = c_aqua_shelf * (1.0 - biome_noise[:, :, None] * 0.40) + c_pearl_sand * (biome_noise[:, :, None] * 0.40)
    shelf = shelf * (1.0 - atoll_zone[:, :, None] * 0.52) + c_atoll_turq * (atoll_zone[:, :, None] * 0.52)
    mid_shelf = smoothstep(0.22, 0.46, elev)[:, :, None]
    shelf = shelf * (1.0 - mid_shelf * 0.55) + c_kelp_teal * (mid_shelf * 0.55)
    shelf = shelf * (1.0 - rift_zone[:, :, None] * 0.46) + c_indigo_ridge * (rift_zone[:, :, None] * 0.46)

    rim_w = (1.0 - smoothstep(0.015, 0.088, elev)) * (1.0 - smoothstep(0.28, 0.48, slope))
    shelf = shelf * (1.0 - rim_w[:, :, None] * 0.52) + c_pearl_sand * (rim_w[:, :, None] * 0.52)

    rock_col = (
        c_basalt_slate * (1.0 - rift_zone[:, :, None] * 0.45 - mineral_ne[:, :, None] * 0.45)
        + c_indigo_ridge * (rift_zone[:, :, None] * 0.45)
        + c_mineral_teal * (mineral_ne[:, :, None] * 0.45)
    )
    strata = 0.86 + 0.28 * (0.5 + 0.5 * np.sin(elev * 36.0 + micro_fbm * 5.0))
    rock_col *= strata[:, :, None]
    rock_w = np.clip(smoothstep(0.32, 0.62, slope) * 0.88 + smoothstep(0.46, 0.72, elev) * 0.90, 0.0, 1.0)[:, :, None]
    albedo = shelf * (1.0 - rock_w) + rock_col * rock_w

    # Delicate sunlit underwater caustic web on shallow sunlit coral shelves
    ca_a = fbm2d(xx * 1.1, yy * 1.1, scale=24.0, octaves=3, seed=5301)
    ca_b = fbm2d(xx * 1.1 + 31.0, yy * 1.1 - 19.0, scale=22.0, octaves=3, seed=5333)
    caustic_web = np.clip(1.0 - np.abs(ca_a - ca_b) * 7.8, 0.0, 1.0) ** 2.3
    shallow_sun = smoothstep(0.02, 0.14, elev) * (1.0 - smoothstep(0.30, 0.48, elev)) * cast_shadow
    albedo += (caustic_web * shallow_sun)[:, :, None] * np.array([28.0, 64.0, 68.0])

    grain = (fbm2d(xx, yy, scale=11.0, octaves=2, seed=5441) - 0.5) * 12.0
    albedo += grain[:, :, None]

    sun_vis = (0.32 + 0.68 * cast_shadow) * ndotl
    aqua_sun = np.array([0.92, 1.18, 1.22], dtype=np.float32)
    abyss_shd = np.array([0.28, 0.44, 0.64], dtype=np.float32)
    light_rgb = abyss_shd[None, None, :] + (aqua_sun - abyss_shd)[None, None, :] * np.clip(sun_vis * 1.30, 0.0, 1.15)[:, :, None]
    shelf_rgb = albedo * light_rgb * ao[:, :, None]

    # Sharp tectonic glowing cyan hydrothermal rift fissures along high basalt crests!
    sharp_rift = ridged_multifractal(xx, yy, scale=92.0, octaves=4, sharpness=2.8, seed=5471)
    rift_vein = (
        smoothstep(0.56, 0.80, elev)
        * smoothstep(0.58, 0.86, sharp_rift * 0.72 + ridge_fine * 0.28)
        * (0.42 + 0.58 * rift_zone + 0.30 * mineral_ne)
    )
    rift_halo = cv2.GaussianBlur(rift_vein, (0, 0), 2.8)
    shelf_rgb += rift_halo[:, :, None] * np.array([22.0, 128.0, 152.0])
    rift_core = smoothstep(0.28, 0.70, rift_vein)[:, :, None]
    shelf_rgb = shelf_rgb * (1.0 - rift_core * 0.88) + np.array([122.0, 248.0, 252.0]) * (rift_core * 0.88)

    # Seamless glowing cobalt underwater current channels (blending smoothly into deep ocean!)
    shelf_bin = (elev > 0.0).astype(np.uint8)
    dist_edge = cv2.distanceTransform(shelf_bin, cv2.DIST_L2, 5).astype(np.float32)
    mouth_b = 1.0 - smoothstep(0.0, 24.0, dist_edge)

    chan_rim = smoothstep(0.04, 0.25, river_mask) * (1.0 - smoothstep(0.36, 0.62, river_mask))
    shelf_rgb = shelf_rgb * (1.0 - chan_rim[:, :, None] * 0.42) + np.array([108.0, 212.0, 216.0]) * (chan_rim[:, :, None] * 0.42)

    chan_core = smoothstep(0.24, 0.66, river_mask)
    flow_st = 0.88 + 0.24 * fbm2d(xx * 0.8, yy * 1.4, scale=18.0, octaves=2, seed=5501)
    c_ch_in = np.array([24.0, 108.0, 174.0], dtype=np.float32)
    c_ch_out = np.array([38.0, 146.0, 180.0], dtype=np.float32)
    chan_col = (c_ch_in * (1.0 - mouth_b[:, :, None]) + c_ch_out * mouth_b[:, :, None]) * flow_st[:, :, None]
    chan_center = smoothstep(0.68, 0.95, river_mask)[:, :, None]
    chan_col = chan_col * (1.0 - chan_center * 0.42) + np.array([82.0, 218.0, 236.0]) * (chan_center * 0.42)
    shelf_rgb = shelf_rgb * (1.0 - chan_core[:, :, None]) + chan_col * chan_core[:, :, None]

    # --- Calm, Majestic Deep Cobalt Continental Slope & Sapphire Pelagic Trench ---
    dist_shelf = cv2.distanceTransform(1 - shelf_bin, cv2.DIST_L2, 5).astype(np.float32)
    slope_warp = (fbm2d(xx, yy, scale=86.0, octaves=4, seed=5601) - 0.5) * 32.0
    eff_depth = np.maximum(dist_shelf + slope_warp, 0.0)

    d_stops = np.array([0.0, 16.0, 46.0, 96.0, 172.0, 285.0], dtype=np.float32)
    c_stops = np.array(
        [
            [50.0, 160.0, 184.0],
            [29.0, 118.0, 164.0],
            [20.0, 84.0, 138.0],
            [14.0, 58.0, 112.0],
            [10.0, 40.0, 88.0],
            [7.0, 28.0, 66.0],
        ],
        dtype=np.float32,
    )
    abyss_rgb = np.zeros((H, W, 3), dtype=np.float32)
    for c in range(3):
        abyss_rgb[:, :, c] = np.interp(eff_depth, d_stops, c_stops[:, c])

    # Subtle, refined deep-sea bathymetry & gentle sweeping pelagic current sheen (NEVER busy squiggles!)
    deep_grad = fbm2d(xx * 0.52, yy * 1.15, scale=76.0, octaves=3, seed=5711)
    abyss_rgb += (deep_grad - 0.5)[:, :, None] * np.array([10.0, 24.0, 34.0])
    # Very faint pelagic bathymetry contour lines
    bath1 = np.exp(-(((eff_depth - 72.0) / 3.4) ** 2)) * 0.14
    bath2 = np.exp(-(((eff_depth - 160.0) / 4.2) ** 2)) * 0.11
    abyss_rgb += (bath1 + bath2)[:, :, None] * np.array([20.0, 48.0, 66.0])

    # Crisp luminous aqua shelf drop-off lip (open cleanly where underwater current channels exit!)
    edge_noise = fbm2d(xx, yy, scale=15.0, octaves=2, seed=5807)
    dropoff_rim = (dist_shelf > 0.5) & (dist_shelf < 2.4 + edge_noise * 2.2) & (river_mask < 0.15)
    abyss_rgb[dropoff_rim] = abyss_rgb[dropoff_rim] * 0.52 + np.array([96.0, 214.0, 224.0]) * 0.48
    ch_out_m = (dist_shelf < 14.0) & (river_mask > 0.22)
    if np.any(ch_out_m):
        cm = (smoothstep(0.22, 0.72, river_mask) * (1.0 - smoothstep(0.0, 14.0, dist_shelf)))[:, :, None]
        abyss_rgb = abyss_rgb * (1.0 - cm * 0.50) + np.array([46.0, 154.0, 184.0]) * (cm * 0.50)

    is_shelf = elev > 0.0
    is_seamount = is_shelf & (geo["mainland_mask"] == 0)
    img = np.where(is_shelf[:, :, None], shelf_rgb, abyss_rgb)
    # Submerged volcanic seamounts read cleanly as underwater cobalt-teal reef peaks (NOT dry islands!)
    img[is_seamount] = img[is_seamount] * np.array([0.48, 0.76, 0.94]) + np.array([10.0, 28.0, 50.0])

    _stamp_lush_reef_beds_ocean(img, elev, slope, river_mask, geo["anchors"], ndotl, cast_shadow)

    out = micro_pixel_finish(img, n_colors=132, dither_amp=3.8, micro_block_blend=0.28, edge_preserve=1.0, seed=202)
    r, g, b = out[:, :, 0].astype(np.int16), out[:, :, 1].astype(np.int16), out[:, :, 2].astype(np.int16)
    bad_grass = (g > b + 22) & (r > b + 10)
    if np.any(bad_grass):
        out[bad_grass, 2] = np.clip(g[bad_grass] + 8, 0, 255).astype(np.uint8)
        out[bad_grass, 0] = np.clip(r[bad_grass] * 0.65, 0, 255).astype(np.uint8)
    return out


# =============================================================================
# 5. Layer 3 Ocean Scene — Land (640x360 AoE2 Fine-Pixel Coastal Headland & Trade Lane)
# =============================================================================
def _draw_pixel_tree_25d(img: np.ndarray, cx: int, cy: int, kind: str, rng: np.random.Generator, scale: float = 1.0):
    hh, ww, _ = img.shape

    def set_px(x, y, col, a=1.0):
        if 0 <= x < ww and 0 <= y < hh:
            img[y, x] = col if a >= 0.99 else img[y, x] * (1.0 - a) + col * a

    # Cast SE shadow ellipse
    sh_rx = int(round((8 if kind == "oak" else 5) * scale))
    sh_ry = int(round((4 if kind == "oak" else 3) * scale))
    for dy in range(-sh_ry, sh_ry + 1):
        for dx in range(-sh_rx, sh_rx + 1):
            if (dx / max(sh_rx, 1)) ** 2 + (dy / max(sh_ry, 1)) ** 2 <= 1.0:
                px, py = cx + dx + int(round(4 * scale)), cy + dy + int(round(2 * scale))
                if 0 <= px < ww and 0 <= py < hh:
                    img[py, px] *= 0.66

    trunk_h = int(round((7 if kind == "oak" else 5) * scale))
    for ty in range(0, trunk_h):
        set_px(cx - 1, cy - ty, np.array([96.0, 70.0, 44.0]))
        set_px(cx, cy - ty, np.array([58.0, 42.0, 28.0]))

    if kind == "cypress":
        h_c = int(round(23 * scale))
        hi, mid, dk, outl = (
            np.array([108.0, 130.0, 56.0]),
            np.array([68.0, 92.0, 40.0]),
            np.array([38.0, 56.0, 26.0]),
            np.array([24.0, 36.0, 20.0]),
        )
        for dy in range(0, h_c):
            t = dy / max(h_c - 1, 1)
            rad = max(1, int(round((3.4 * math.sin(t * math.pi * 0.88 + 0.18)) * scale)))
            py = cy - 2 - dy
            for dx in range(-rad, rad + 1):
                col = (outl if dx > 0 else dk) if (abs(dx) == rad and dy % 2 == 0) else (hi if dx < 0 else (mid if dx == 0 else dk))
                set_px(cx + dx, py, col)
        set_px(cx, cy - 2 - h_c, hi)
        return

    if kind == "pine":
        hi, mid, dk, outl = (
            np.array([92.0, 126.0, 66.0]),
            np.array([54.0, 88.0, 48.0]),
            np.array([28.0, 52.0, 34.0]),
            np.array([18.0, 34.0, 24.0]),
        )
        for ty_off, rad0 in [(0, 8), (5, 7), (10, 5), (14, 3)]:
            rad = max(2, int(round(rad0 * scale)))
            for dy in range(-3, 2):
                py = cy - 4 - int(round(ty_off * scale)) + dy
                w_row = max(1, int(round(rad * (0.65 + 0.35 * (dy + 3) / 4.0))))
                for dx in range(-w_row, w_row + 1):
                    col = outl if (dy == 1 and dx >= 0) else (dk if dy == 1 else (hi if dx < -w_row // 4 else (dk if dx > w_row // 3 else mid)))
                    set_px(cx + dx, py, col)
        return

    hi, mid, dk, outl = (
        np.array([142.0, 166.0, 68.0]),
        np.array([94.0, 122.0, 46.0]),
        np.array([54.0, 78.0, 32.0]),
        np.array([32.0, 46.0, 22.0]),
    )
    mask = {}
    for lx, ly, lr in [(-4, -10, 5.4), (4, -9, 4.9), (0, -14, 5.5), (-3, -6, 4.5), (3, -6, 4.3)]:
        lr_s = lr * scale
        cx_l, cy_l = cx + int(round(lx * scale)), cy + int(round(ly * scale))
        ir = int(math.ceil(lr_s)) + 1
        for dy in range(-ir, ir + 1):
            for dx in range(-ir, ir + 1):
                if math.hypot(dx, dy) <= lr_s:
                    px, py = cx_l + dx, cy_l + dy
                    sun = -(px - cx) * 0.11 - (py - (cy - 10 * scale)) * 0.12 + rng.uniform(-0.10, 0.10)
                    mask[(px, py)] = hi if sun > 0.24 else (mid if sun > -0.34 else dk)
    for (px, py) in list(mask.keys()):
        for ox, oy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            if (px + ox, py + oy) not in mask and (ox >= 0 and oy >= 0):
                set_px(px + ox, py + oy, outl, 0.85)
    for (px, py), col in mask.items():
        set_px(px, py, col)


def _draw_stone_pier_and_lighthouse_base(img: np.ndarray):
    """
    Crisp AoE2 sunlit limestone breakwater pier, stone cargo steps, tight interlocking breakwater
    boulders with gentle surf foam, wooden bollards/crates, and circular stone lighthouse foundation
    harmonized directly with map_iron_citadel.webp!
    """
    hh, ww, _ = img.shape
    yy, xx = np.mgrid[0:hh, 0:ww].astype(np.float32)

    c_top_hi = np.array([234.0, 220.0, 186.0])
    c_top_mid = np.array([216.0, 200.0, 164.0])
    c_top_lo = np.array([194.0, 176.0, 140.0])
    c_side_lit = np.array([174.0, 154.0, 120.0])
    c_side_dk = np.array([134.0, 116.0, 88.0])
    c_mortar = np.array([112.0, 96.0, 72.0])
    c_outline = np.array([62.0, 50.0, 36.0])
    c_moss = np.array([76.0, 110.0, 76.0])

    # Stone apron terrace connecting lighthouse plinth cleanly down to pier head!
    apron_top = np.array([[104, 110], [156, 120], [148, 154], [98, 138]], dtype=np.int32)
    pier_top = np.array([[138, 128], [272, 180], [258, 208], [124, 154]], dtype=np.int32)
    finger_top = np.array([[194, 178], [226, 190], [210, 226], [178, 214]], dtype=np.int32)
    parapet_top = np.array([[140, 124], [276, 176], [272, 185], [136, 133]], dtype=np.int32)

    # First place tightly packed interlocking breakwater boulders tucked directly against the outer NE seawall!
    rng = np.random.default_rng(772)
    boulder_mask = np.zeros((hh, ww), dtype=np.uint8)
    boulders = []
    for t in np.linspace(0.06, 0.99, 28):
        bx = int(round(142 + t * 134 + rng.uniform(-2, 3)))
        by = int(round(124 + t * 52 + rng.uniform(-3, 2)))
        br = int(rng.integers(4, 7))
        boulders.append((bx, by, br))
        cv2.circle(boulder_mask, (bx, by), br, 1, -1)
    # Soft white foam lapping around the outer breakwater boulders
    d_b = cv2.distanceTransform(1 - boulder_mask, cv2.DIST_L2, 5)
    b_foam = (d_b > 0.5) & (d_b < 2.8)
    img[b_foam] = img[b_foam] * 0.45 + np.array([228.0, 246.0, 248.0]) * 0.55
    for bx, by, br in boulders:
        for dy in range(-br, br + 1):
            for dx in range(-br, br + 1):
                if dx * dx + dy * dy <= br * br:
                    px, py = bx + dx, by + dy
                    if 0 <= px < ww and 0 <= py < hh:
                        if dx * dx + dy * dy >= (br - 0.8) ** 2 and (dx + dy > 0):
                            img[py, px] = c_outline
                        elif dx + dy < -1:
                            img[py, px] = np.array([196.0, 182.0, 150.0])
                        elif dx + dy > 2:
                            img[py, px] = np.array([104.0, 94.0, 78.0])
                        else:
                            img[py, px] = np.array([150.0, 138.0, 114.0])

    def draw_masonry_prism(poly_top, height_px: int, top_tint=1.0, has_waterline=True):
        top_mask = np.zeros((hh, ww), dtype=np.uint8)
        cv2.fillPoly(top_mask, [poly_top], 1)

        side_mask = np.zeros((hh, ww), dtype=np.uint8)
        side_depth = np.zeros((hh, ww), dtype=np.float32)
        for dy in range(1, height_px + 1):
            m = np.zeros((hh, ww), dtype=np.uint8)
            cv2.fillPoly(m, [poly_top + np.array([[0, dy]], dtype=np.int32)], 1)
            new_s = (m > 0) & (top_mask == 0) & (side_mask == 0)
            side_mask[new_s] = 1
            side_depth[new_s] = dy / float(height_px)

        if has_waterline:
            refl_mask = np.zeros((hh, ww), dtype=np.uint8)
            for dy in range(height_px + 1, height_px + 8):
                cv2.fillPoly(refl_mask, [poly_top + np.array([[1, dy]], dtype=np.int32)], 1)
            refl = (refl_mask > 0) & (top_mask == 0) & (side_mask == 0)
            img[refl] *= np.array([0.66, 0.72, 0.78])

        sy, sx = np.nonzero(side_mask)
        for y, x in zip(sy, sx):
            d = side_depth[y, x]
            course = int(d * height_px) // 4
            is_j = (int(d * height_px) % 4 == 0) or ((x + course * 5) % 10 == 0)
            base = c_side_lit * (1.0 - d * 0.36) + c_side_dk * (d * 0.36)
            if d > 0.78 and has_waterline:
                base = base * 0.65 + c_moss * 0.35
            if is_j:
                base = c_mortar * (0.95 - d * 0.2)
            img[y, x] = base

        ang = math.radians(-21.0)
        ca, sa = math.cos(ang), math.sin(ang)
        ty, tx = np.nonzero(top_mask)
        for y, x in zip(ty, tx):
            u = x * ca - y * sa
            v = x * sa + y * ca
            row = int(math.floor(v / 6.0))
            col_i = int(math.floor((u + (row % 2) * 5.0) / 10.0))
            in_u = (u + (row % 2) * 5.0) % 10.0
            in_v = v % 6.0
            h_hash = ((row * 73856093) ^ (col_i * 19349663)) & 255
            tile_c = c_top_hi if h_hash > 170 else (c_top_mid if h_hash > 65 else c_top_lo)
            if in_u < 1.0 or in_v < 1.0:
                tile_c = c_mortar * 1.18
            img[y, x] = tile_c * top_tint

        full_m = ((top_mask > 0) | (side_mask > 0)).astype(np.uint8)
        dil = cv2.dilate(full_m, np.ones((3, 3), np.uint8))
        border = (dil > 0) & (full_m == 0)
        img[border] = img[border] * 0.30 + c_outline * 0.70

        er_top = cv2.erode(top_mask, np.ones((3, 3), np.uint8))
        top_edge = (top_mask > 0) & (er_top == 0)
        img[top_edge] = np.clip(img[top_edge] * 1.06, 0, 255)

    draw_masonry_prism(apron_top, height_px=8, top_tint=0.99, has_waterline=False)
    draw_masonry_prism(finger_top, height_px=10, top_tint=0.98)
    draw_masonry_prism(pier_top, height_px=12, top_tint=1.0)
    draw_masonry_prism(parapet_top, height_px=5, top_tint=1.04, has_waterline=False)

    # Mooring bollards along pier & cargo slip
    for bx, by in [(164, 167), (202, 181), (242, 197), (260, 192), (190, 214), (208, 220)]:
        img[by + 1 : by + 3, bx + 1 : bx + 4] *= 0.68
        img[by - 4 : by + 1, bx - 1 : bx + 2] = np.array([82.0, 62.0, 44.0])
        img[by - 4 : by + 1, bx - 1] = np.array([124.0, 98.0, 70.0])
        img[by - 5, bx - 1 : bx + 2] = np.array([158.0, 136.0, 102.0])
        img[by - 4 : by + 2, bx + 2] = c_outline

    # Wooden cargo crates & barrels at pier shoulder
    for cx, cy in [(152, 148), (160, 152), (156, 143)]:
        img[cy + 2 : cy + 5, cx + 1 : cx + 6] *= 0.70
        img[cy - 3 : cy + 3, cx - 2 : cx + 4] = np.array([164.0, 118.0, 66.0])
        img[cy - 3, cx - 2 : cx + 4] = np.array([198.0, 154.0, 96.0])
        img[cy + 1 : cy + 3, cx - 2 : cx + 4] = np.array([114.0, 78.0, 42.0])
        img[cy - 3 : cy + 3, cx + 3] = c_outline

    # Circular Terraced Stone Lighthouse Foundation on headland crest (124, 104)
    lcx, lcy = 124, 104
    for tier_rx, tier_ry, tier_h, y_off, tint in [(27, 17, 10, 4, 0.94), (20, 13, 8, -4, 1.03)]:
        sh = (((xx - (lcx + 5)) / (tier_rx + 2)) ** 2 + ((yy - (lcy + y_off + tier_h + 1)) / (tier_ry + 1)) ** 2) <= 1.0
        img[sh] *= 0.72
        for dy in range(tier_h, 0, -1):
            m = (((xx - lcx) / tier_rx) ** 2 + ((yy - (lcy + y_off + dy)) / tier_ry) ** 2) <= 1.0
            d = dy / float(tier_h)
            wy_i, wx_i = np.nonzero(m)
            for y, x in zip(wy_i, wx_i):
                ang_lit = np.clip(0.5 - (x - lcx) / (tier_rx * 1.4), 0.0, 1.0)
                col = c_side_dk * (1.0 - ang_lit) + c_top_mid * ang_lit
                if (dy % 4 == 0) or ((x + (dy // 4) * 4) % 8 == 0):
                    col = c_mortar
                img[y, x] = col * (0.94 - d * 0.14)
        top_r2 = ((xx - lcx) / tier_rx) ** 2 + ((yy - (lcy + y_off)) / tier_ry) ** 2
        ty, tx = np.nonzero(top_r2 <= 1.0)
        for y, x in zip(ty, tx):
            r = math.sqrt(float(top_r2[y, x]))
            if r > 0.85:
                col = c_top_hi if (x - lcx + y - (lcy + y_off)) < 4 else c_side_lit
            elif r > 0.78:
                col = c_mortar
            else:
                col = c_top_hi if ((x // 5 + y // 4) % 2 == 0) else c_top_mid
            img[y, x] = col * tint
        edge = (top_r2 > 0.96) & (top_r2 <= 1.08)
        img[edge] = img[edge] * 0.32 + c_outline * 0.68

    r_in = np.sqrt(((xx - lcx) / 8.0) ** 2 + ((yy - (lcy - 4)) / 5.2) ** 2)
    img[(r_in <= 1.0) & (r_in > 0.65)] = c_side_dk
    img[r_in <= 0.65] = np.array([154.0, 144.0, 122.0])

    # Clean shaded stone steps descending from lighthouse foundation squarely onto the apron terrace
    for s in range(4):
        sx0 = 131 + s * 2
        sy0 = 119 + s * 3
        img[sy0 : sy0 + 4, sx0 : sx0 + 13] = c_top_hi if s % 2 == 0 else c_top_mid
        img[sy0 + 3, sx0 : sx0 + 13] = c_mortar
        img[sy0 : sy0 + 4, sx0 - 1] = c_outline
        img[sy0 : sy0 + 4, sx0 + 13] = c_outline


def render_ocean_scene_land() -> np.ndarray:
    yy, xx = np.mgrid[0:SCENE_H, 0:SCENE_W].astype(np.float32)

    warp_x = (fbm2d(xx, yy, scale=68.0, octaves=4, seed=601) - 0.5) * 32.0
    warp_y = (fbm2d(xx, yy, scale=68.0, octaves=4, seed=617) - 0.5) * 28.0
    wx, wy = xx + warp_x, yy + warp_y

    headland_sdf = 1.0 - np.sqrt((wx / 206.0) ** 2 + (wy / 182.0) ** 2)
    headland_sdf = np.maximum(
        headland_sdf, 0.42 * (1.0 - np.sqrt(((wx - 122.0) / 84.0) ** 2 + ((wy - 102.0) / 68.0) ** 2))
    )
    cove_sdf = 0.34 * (1.0 - np.sqrt(((wx - 16.0) / 88.0) ** 2 + ((wy - 208.0) / 76.0) ** 2))
    headland_sdf = np.maximum(headland_sdf, cove_sdf)

    # Jagged, irregular sculptural NE sea stacks & rocky islets (ZERO oval potatoes!)
    iw_x = (fbm2d(xx, yy, scale=32.0, octaves=4, seed=631) - 0.5) * 28.0
    iw_y = (fbm2d(xx, yy, scale=32.0, octaves=4, seed=637) - 0.5) * 26.0
    ixx, iyy = xx + iw_x, yy + iw_y
    isl_n = (fbm2d(xx, yy, scale=18.0, octaves=3, seed=641) - 0.5) * 0.34
    islets = [
        # Main jagged rocky island (2 fused lobes)
        (472, 58, 38, 19, -0.32, 0.54),
        (498, 72, 22, 16, 0.45, 0.42),
        # Twin sea stacks
        (566, 42, 24, 15, 0.25, 0.50),
        (596, 100, 20, 12, -0.45, 0.44),
        (420, 32, 16, 10, 0.18, 0.38),
    ]
    island_sdf = np.full((SCENE_H, SCENE_W), -2.0, dtype=np.float32)
    for ix, iy, rx, ry, rot, pk in islets:
        dx, dy = ixx - ix, iyy - iy
        cr, sr = math.cos(rot), math.sin(rot)
        r = np.sqrt(((dx * cr - dy * sr) / rx) ** 2 + ((dx * sr + dy * cr) / ry) ** 2)
        island_sdf = np.maximum(island_sdf, (1.0 - r) * pk + isl_n)

    land_sdf = np.maximum(headland_sdf, island_sdf)
    land_sdf += (fbm2d(xx, yy, scale=22.0, octaves=3, seed=661) - 0.5) * 0.14

    # Clean AoE2 grassy headland plateau + sculptural stepped limestone cliff edges!
    ridge = ridged_multifractal(xx, yy, scale=44.0, octaves=4, sharpness=1.55, seed=677)
    micro = fbm2d(xx, yy, scale=22.0, octaves=3, seed=691)
    # Plateau rises swiftly along coastal cliff edge then levels into lush sunlit AoE2 meadow!
    plateau_h = smoothstep(0.0, 0.18, land_sdf) * 0.36 + smoothstep(0.18, 0.65, land_sdf) * 0.14 + micro * 0.06
    # Sea stacks get dramatic tall craggy cliff ridges
    islet_h = smoothstep(0.0, 0.26, island_sdf) * (0.28 + 0.42 * ridge)
    terraced = np.where(island_sdf > headland_sdf, islet_h, plateau_h)
    # Gentle cove beach slope in SW
    is_cove = smoothstep(142.0, 186.0, yy) * (1.0 - smoothstep(48.0, 114.0, xx))
    terraced = terraced * (1.0 - is_cove * 0.78)
    # Subtle cliff steps on coastal rock faces
    terraced = terraced + 0.025 * np.sin(terraced * 22.0) * smoothstep(0.04, 0.22, terraced) * (1.0 - smoothstep(0.24, 0.38, terraced))

    elev = np.where(land_sdf > 0.0, np.maximum(terraced, 0.025), land_sdf * 0.5).astype(np.float32)

    nx, ny, nz, slope, ndotl, cast_shadow, ao = compute_normals_and_shading(
        elev, z_scale=88.0, azimuth_deg=315.0, altitude_deg=38.0, shadow_steps=26, shadow_step_px=1.4
    )

    # Clean Starfire AoE2 sunlit olive-meadow grass, sandy path, golden cove beach, limestone cliffs!
    c_grass_a = np.array([154.0, 166.0, 62.0], dtype=np.float32)
    c_grass_b = np.array([130.0, 146.0, 52.0], dtype=np.float32)
    c_sand = np.array([224.0, 202.0, 140.0], dtype=np.float32)
    c_cliff = np.array([198.0, 178.0, 138.0], dtype=np.float32)
    c_cliff_dk = np.array([148.0, 130.0, 98.0], dtype=np.float32)

    grass = c_grass_a * (1.0 - micro[:, :, None] * 0.55) + c_grass_b * (micro[:, :, None] * 0.55)
    # Warm sunlit sandy path curving from NW corner to lighthouse plaza
    path_pts = catmull_rom_chain([(12, 34), (48, 62), (86, 86), (120, 102)], 8)
    d_path = dist_to_polyline(xx, yy, path_pts)
    path_m = (1.0 - smoothstep(5.5, 10.5, d_path)) * (elev > 0.16)
    albedo = grass * (1.0 - path_m[:, :, None] * 0.85) + np.array([212.0, 186.0, 128.0]) * (path_m[:, :, None] * 0.85)

    beach_w = np.clip((1.0 - smoothstep(0.025, 0.15, elev)) * (0.42 + 0.58 * is_cove), 0.0, 0.96)[:, :, None]
    albedo = albedo * (1.0 - beach_w) + c_sand * beach_w

    is_islet = (island_sdf > 0.0).astype(np.float32)
    strata = 0.88 + 0.24 * (0.5 + 0.5 * np.sin(elev * 44.0 + micro * 4.0))
    cliff_c = (c_cliff * (1.0 - is_islet[:, :, None] * 0.30) + c_cliff_dk * (is_islet[:, :, None] * 0.30)) * strata[:, :, None]
    # Expose limestone cliffs cleanly ONLY on actual steep cliff faces & rocky sea stacks (keeping headland meadow lush!)
    cliff_w = np.clip(smoothstep(0.28, 0.56, slope) + is_islet * 0.62 * (1.0 - smoothstep(0.32, 0.44, elev)), 0.0, 0.96)[:, :, None]
    albedo = albedo * (1.0 - cliff_w) + cliff_c * cliff_w

    sun_vis = (0.36 + 0.64 * cast_shadow) * ndotl
    warm_sun = np.array([1.18, 1.11, 0.94], dtype=np.float32)
    cool_shd = np.array([0.50, 0.56, 0.62], dtype=np.float32)
    light = cool_shd[None, None, :] + (warm_sun - cool_shd)[None, None, :] * np.clip(sun_vis * 1.24, 0.0, 1.12)[:, :, None]
    land_rgb = albedo * light * ao[:, :, None]

    # --- Painterly AoE2 Sunlit Turquoise-to-Sapphire Open Sea (ZERO regular zebra stripes!) ---
    land_bin = (elev > 0.0).astype(np.uint8)
    dist_land = cv2.distanceTransform(1 - land_bin, cv2.DIST_L2, 5).astype(np.float32)
    shoal_n = (fbm2d(xx, yy, scale=58.0, octaves=4, seed=709) - 0.5) * 32.0
    open_sea_grad = smoothstep(130.0, 590.0, xx * 0.72 + yy * 0.68) * 128.0
    eff_d = np.maximum(dist_land + shoal_n + open_sea_grad * 0.52, 0.0)

    d_stops = np.array([0.0, 16.0, 46.0, 98.0, 178.0, 290.0], dtype=np.float32)
    c_stops = np.array(
        [
            [122.0, 222.0, 214.0],  # sparkling cove turquoise shallows
            [70.0, 194.0, 198.0],   # sunlit reef turquoise
            [42.0, 154.0, 184.0],   # harbor cerulean
            [27.0, 116.0, 164.0],   # open trade-lane cerulean-blue
            [19.0, 84.0, 138.0],    # rich sapphire blue
            [13.0, 60.0, 112.0],    # deep sapphire open sea
        ],
        dtype=np.float32,
    )
    sea_rgb = np.zeros((SCENE_H, SCENE_W, 3), dtype=np.float32)
    for c in range(3):
        sea_rgb[:, :, c] = np.interp(eff_d, d_stops, c_stops[:, c])

    # Subtle submerged sandy shoals near cove & islets
    shallow_m = 1.0 - smoothstep(10.0, 62.0, dist_land)
    sub_sand = fbm2d(xx, yy, scale=22.0, octaves=3, seed=733)
    sea_rgb += (sub_sand - 0.5)[:, :, None] * shallow_m[:, :, None] * np.array([26.0, 32.0, 24.0])

    # Organic AoE2 painterly water swells & scattered crisp sunlit wavelet glints!
    swell = fbm2d(xx * 0.36, yy * 1.45, scale=32.0, octaves=3, seed=751)
    sea_rgb += (swell - 0.5)[:, :, None] * np.array([16.0, 26.0, 30.0])

    # Soft golden-aqua sunlit reflection path across the open water
    sun_path = np.exp(-(((yy - 180.0 - (xx - 340.0) * 0.25) / 105.0) ** 2))
    sea_rgb += sun_path[:, :, None] * np.array([10.0, 20.0, 22.0])

    # Scattered crisp pixel wavelets & whitecaps (horizontal-ish organic glints like map_iron_citadel.webp!)
    rng_w = np.random.default_rng(773)
    for _ in range(195):
        wx0 = int(rng_w.integers(14, SCENE_W - 18))
        wy0 = int(rng_w.integers(14, SCENE_H - 14))
        if dist_land[wy0, wx0] < 9.0:
            continue
        wlen = int(rng_w.integers(5, 16))
        is_bright = rng_w.random() < (0.28 + 0.35 * float(sun_path[wy0, wx0]))
        glint_c = np.array([216.0, 244.0, 246.0]) if is_bright else np.array([96.0, 188.0, 206.0])
        alpha = 0.62 if is_bright else 0.44
        for dx in range(wlen):
            t = dx / max(wlen - 1, 1)
            arch = int(round(math.sin(t * math.pi) * 1.2))
            px, py = wx0 + dx, wy0 - arch
            if 0 <= px < SCENE_W and 0 <= py < SCENE_H and dist_land[py, px] > 6.0:
                sea_rgb[py, px] = sea_rgb[py, px] * (1.0 - alpha) + glint_c * alpha
                if is_bright and 0.25 < t < 0.75 and py + 1 < SCENE_H:
                    sea_rgb[py + 1, px] *= 0.88  # tiny wave trough shadow

    # Organic broken pixel coastal surf foam (NO thick uniform ring!)
    foam_n = fbm2d(xx, yy, scale=11.0, octaves=2, seed=787)
    surf1 = (dist_land > 0.5) & (dist_land < 1.8 + foam_n * 2.4)
    surf2 = (dist_land > 4.6) & (dist_land < 6.2 + foam_n * 1.4) & (foam_n > 0.52)
    surf_m = np.where(surf1, 0.74, np.where(surf2, 0.34, 0.0)).astype(np.float32)
    sea_rgb = sea_rgb * (1.0 - surf_m[:, :, None]) + np.array([232.0, 248.0, 248.0]) * surf_m[:, :, None]

    img = np.where((elev > 0.0)[:, :, None], land_rgb, sea_rgb)
    dist_sea = cv2.distanceTransform(land_bin, cv2.DIST_L2, 5).astype(np.float32)
    img[(elev > 0.0) & (dist_sea <= 1.2)] *= np.array([0.80, 0.82, 0.78])

    _draw_stone_pier_and_lighthouse_base(img)

    rng = np.random.default_rng(809)
    trees = [
        (24, 28, "oak", 1.15), (54, 24, "pine", 1.05), (86, 30, "cypress", 1.05),
        (104, 38, "cypress", 0.96), (148, 36, "oak", 1.08), (174, 56, "pine", 0.95),
        (26, 74, "pine", 1.12), (48, 94, "oak", 1.06), (78, 114, "cypress", 0.98),
        (24, 130, "oak", 1.02), (62, 146, "pine", 0.92),
        (466, 50, "pine", 0.58), (482, 56, "cypress", 0.54), (566, 36, "pine", 0.48),
    ]
    trees.sort(key=lambda t: t[1])
    for tx, ty, kind, sc in trees:
        _draw_pixel_tree_25d(img, tx, ty, kind, rng, scale=sc)

    for bx, by, br in [(64, 198, 5), (72, 204, 3), (38, 232, 6), (48, 238, 4), (442, 68, 4), (544, 54, 4)]:
        for dy in range(-br, br + 1):
            for dx in range(-br, br + 1):
                if dx * dx + dy * dy <= br * br:
                    px, py = bx + dx, by + dy
                    if 0 <= px < SCENE_W and 0 <= py < SCENE_H:
                        img[py, px] = (
                            np.array([188.0, 176.0, 148.0]) if dx + dy < -1 else (
                                np.array([98.0, 90.0, 76.0]) if dx + dy > 2 else np.array([144.0, 134.0, 112.0])
                            )
                        )

    return micro_pixel_finish(img, n_colors=104, dither_amp=4.0, micro_block_blend=0.16, edge_preserve=1.0, seed=303)


# =============================================================================
# 6. Layer 3 Ocean Scene — Aquatic Deep-Sea Current Trade Hub (640x360)
# =============================================================================
def _draw_aquatic_coral_and_kelp_25d(img: np.ndarray, cx: int, cy: int, kind: str, rng: np.random.Generator, scale: float = 1.0):
    hh, ww, _ = img.shape

    def set_px(x, y, col):
        if 0 <= x < ww and 0 <= y < hh:
            img[y, x] = col

    if kind == "kelp":
        hi, mid, dk, outl = (
            np.array([82.0, 186.0, 184.0]),
            np.array([42.0, 128.0, 134.0]),
            np.array([22.0, 76.0, 90.0]),
            np.array([14.0, 42.0, 58.0]),
        )
        for f_off, fh in [(-5, 24), (0, 30), (5, 21)]:
            fh_s = int(round(fh * scale))
            for dy in range(0, fh_s):
                sway = int(round(math.sin(dy * 0.24 + f_off) * 2.4 * scale))
                px = cx + int(round(f_off * scale)) + sway
                py = cy - dy
                col = hi if dy > fh_s * 0.62 else (mid if dy > fh_s * 0.25 else dk)
                set_px(px - 1, py, outl)
                set_px(px, py, col)
                set_px(px + 1, py, dk)
                if dy % 4 == 1:
                    set_px(px + (2 if sway >= 0 else -2), py, hi if dy > fh_s * 0.5 else mid)
        return

    if kind == "sponge":
        # Organic curved golden-amber underwater tube sponge cluster with dark sel-out & pore rims
        hi, mid, dk, rim, outl = (
            np.array([224.0, 168.0, 96.0]),
            np.array([178.0, 120.0, 64.0]),
            np.array([112.0, 72.0, 46.0]),
            np.array([58.0, 38.0, 34.0]),
            np.array([26.0, 36.0, 48.0]),
        )
        # Base basalt rock footing
        for dx in range(-6, 7):
            for dy in range(-1, 3):
                if (dx / 6.5) ** 2 + (dy / 2.6) ** 2 <= 1.0:
                    set_px(cx + dx, cy + dy, np.array([54.0, 82.0, 98.0]) if dx < 0 else np.array([32.0, 52.0, 68.0]))
        for ox, th, tilt in [(-4, 9, -0.18), (0, 13, 0.04), (4, 8, 0.22)]:
            th_s = int(round(th * scale))
            for dy in range(0, th_s):
                bx = cx + int(round((ox + dy * tilt) * scale))
                w_rad = 2 if dy < th_s * 0.65 else 1
                set_px(bx - w_rad - 1, cy - dy, outl)
                set_px(bx + w_rad + 1, cy - dy, outl)
                for rx_i in range(-w_rad, w_rad + 1):
                    col = hi if rx_i < 0 else (mid if rx_i == 0 else dk)
                    set_px(bx + rx_i, cy - dy, col)
            bx_top = cx + int(round((ox + th_s * tilt) * scale))
            set_px(bx_top - 1, cy - th_s, hi)
            set_px(bx_top, cy - th_s, rim)
            set_px(bx_top + 1, cy - th_s, dk)
        return

    if kind == "coral_violet":
        hi, mid, dk = np.array([196.0, 138.0, 192.0]), np.array([138.0, 82.0, 136.0]), np.array([76.0, 44.0, 88.0])
    else:
        hi, mid, dk = np.array([218.0, 132.0, 164.0]), np.array([162.0, 80.0, 116.0]), np.array([94.0, 42.0, 78.0])

    for x0, y0, x1, y1 in [(0, 0, -8, -13), (0, 0, -2, -16), (0, 0, 3, -15), (0, 0, 9, -12), (-3, -7, -10, -16), (2, -8, 8, -17)]:
        for s in range(14):
            t = s / 13.0
            px = int(round(cx + (x0 + (x1 - x0) * t) * scale))
            py = int(round(cy + (y0 + (y1 - y0) * t) * scale))
            set_px(px, py, hi if t > 0.65 else (mid if t > 0.28 else dk))
            if t < 0.72:
                set_px(px + 1, py, dk)


def _draw_basalt_quay_and_vents(img: np.ndarray):
    hh, ww, _ = img.shape
    yy, xx = np.mgrid[0:hh, 0:ww].astype(np.float32)

    c_top_hi = np.array([136.0, 170.0, 182.0])
    c_top_mid = np.array([104.0, 138.0, 154.0])
    c_top_lo = np.array([82.0, 114.0, 132.0])
    c_side_lit = np.array([72.0, 104.0, 120.0])
    c_side_dk = np.array([44.0, 68.0, 86.0])
    c_mortar = np.array([32.0, 50.0, 66.0])
    c_outline = np.array([18.0, 30.0, 44.0])
    c_gold_trim = np.array([202.0, 162.0, 94.0])
    c_cyan_glow = np.array([138.0, 252.0, 254.0])

    apron_top = np.array([[104, 110], [156, 120], [148, 154], [98, 138]], dtype=np.int32)
    quay_top = np.array([[138, 128], [272, 180], [258, 208], [124, 154]], dtype=np.int32)
    slip_top = np.array([[194, 178], [226, 190], [210, 226], [178, 214]], dtype=np.int32)
    parapet_top = np.array([[140, 124], [276, 176], [272, 185], [136, 133]], dtype=np.int32)

    def draw_basalt_prism(poly_top, height_px: int, top_tint=1.0):
        top_mask = np.zeros((hh, ww), dtype=np.uint8)
        cv2.fillPoly(top_mask, [poly_top], 1)

        side_mask = np.zeros((hh, ww), dtype=np.uint8)
        side_depth = np.zeros((hh, ww), dtype=np.float32)
        for dy in range(1, height_px + 1):
            m = np.zeros((hh, ww), dtype=np.uint8)
            cv2.fillPoly(m, [poly_top + np.array([[0, dy]], dtype=np.int32)], 1)
            new_s = (m > 0) & (top_mask == 0) & (side_mask == 0)
            side_mask[new_s] = 1
            side_depth[new_s] = dy / float(height_px)

        sh_mask = np.zeros((hh, ww), dtype=np.uint8)
        for dy in range(height_px + 1, height_px + 9):
            cv2.fillPoly(sh_mask, [poly_top + np.array([[2, dy]], dtype=np.int32)], 1)
        sh = (sh_mask > 0) & (top_mask == 0) & (side_mask == 0)
        img[sh] *= np.array([0.62, 0.70, 0.80])

        sy, sx = np.nonzero(side_mask)
        for y, x in zip(sy, sx):
            d = side_depth[y, x]
            course = int(d * height_px) // 4
            is_j = (int(d * height_px) % 4 == 0) or ((x + course * 5) % 10 == 0)
            base = c_side_lit * (1.0 - d * 0.42) + c_side_dk * (d * 0.42)
            if is_j:
                base = c_mortar
            img[y, x] = base

        ang = math.radians(-21.0)
        ca, sa = math.cos(ang), math.sin(ang)
        ty, tx = np.nonzero(top_mask)
        for y, x in zip(ty, tx):
            u = x * ca - y * sa
            v = x * sa + y * ca
            row = int(math.floor(v / 6.0))
            col_i = int(math.floor((u + (row % 2) * 5.0) / 10.0))
            in_u = (u + (row % 2) * 5.0) % 10.0
            in_v = v % 6.0
            h_hash = ((row * 73856093) ^ (col_i * 19349663)) & 255
            tile_c = c_top_hi if h_hash > 170 else (c_top_mid if h_hash > 65 else c_top_lo)
            if in_u < 1.0 or in_v < 1.0:
                tile_c = c_mortar * 1.15
            img[y, x] = tile_c * top_tint

        er1 = cv2.erode(top_mask, np.ones((3, 3), np.uint8))
        er2 = cv2.erode(er1, np.ones((3, 3), np.uint8))
        inlay = (er1 > 0) & (er2 == 0)
        img[inlay] = img[inlay] * 0.38 + c_gold_trim * 0.62

        full_m = ((top_mask > 0) | (side_mask > 0)).astype(np.uint8)
        dil = cv2.dilate(full_m, np.ones((3, 3), np.uint8))
        border = (dil > 0) & (full_m == 0)
        img[border] = img[border] * 0.25 + c_outline * 0.75

    draw_basalt_prism(apron_top, height_px=8, top_tint=0.98)
    draw_basalt_prism(slip_top, height_px=10, top_tint=0.96)
    draw_basalt_prism(quay_top, height_px=12, top_tint=1.0)
    draw_basalt_prism(parapet_top, height_px=5, top_tint=1.05)

    for bx, by in [(164, 167), (202, 181), (242, 197), (260, 192), (190, 214), (208, 220)]:
        img[by - 4 : by + 1, bx - 1 : bx + 2] = c_side_dk
        img[by - 5, bx - 1 : bx + 2] = c_cyan_glow
        r_g = np.sqrt((xx - bx) ** 2 + (yy - (by - 4)) ** 2)
        img += (np.exp(-((r_g / 7.5) ** 2)) * 0.28)[:, :, None] * np.array([42.0, 186.0, 206.0])

    lcx, lcy = 124, 104
    for tier_rx, tier_ry, tier_h, y_off, tint in [(27, 17, 10, 4, 0.94), (20, 13, 8, -4, 1.03)]:
        for dy in range(tier_h, 0, -1):
            m = (((xx - lcx) / tier_rx) ** 2 + ((yy - (lcy + y_off + dy)) / tier_ry) ** 2) <= 1.0
            wy_i, wx_i = np.nonzero(m)
            for y, x in zip(wy_i, wx_i):
                ang_lit = np.clip(0.5 - (x - lcx) / (tier_rx * 1.4), 0.0, 1.0)
                col = c_side_dk * (1.0 - ang_lit) + c_top_mid * ang_lit
                if (dy % 4 == 0) or ((x + (dy // 4) * 4) % 8 == 0):
                    col = c_mortar
                img[y, x] = col
        top_r2 = ((xx - lcx) / tier_rx) ** 2 + ((yy - (lcy + y_off)) / tier_ry) ** 2
        ty, tx = np.nonzero(top_r2 <= 1.0)
        for y, x in zip(ty, tx):
            r = math.sqrt(float(top_r2[y, x]))
            col = (c_gold_trim if r > 0.91 else c_top_hi) if r > 0.85 else (c_mortar if r > 0.78 else (c_top_hi if ((x // 5 + y // 4) % 2 == 0) else c_top_mid))
            img[y, x] = col * tint
        edge = (top_r2 > 0.96) & (top_r2 <= 1.08)
        img[edge] = img[edge] * 0.25 + c_outline * 0.75

    r_core = np.sqrt(((xx - lcx) / 10.0) ** 2 + ((yy - (lcy - 4)) / 6.5) ** 2)
    img[(r_core <= 1.0) & (r_core > 0.65)] = np.array([44.0, 172.0, 190.0])
    img[r_core <= 0.65] = c_cyan_glow
    img += (np.exp(-((r_core / 2.2) ** 2)) * 0.36)[:, :, None] * np.array([50.0, 212.0, 226.0])

    # Basalt stairs seated squarely on the apron connecting beacon pedestal to quay
    for s in range(4):
        sx0, sy0 = 131 + s * 2, 119 + s * 3
        img[sy0 : sy0 + 4, sx0 : sx0 + 13] = c_top_hi if s % 2 == 0 else c_top_mid
        img[sy0 + 3, sx0 : sx0 + 13] = c_mortar
        img[sy0 : sy0 + 4, sx0 - 1] = c_outline
        img[sy0 : sy0 + 4, sx0 + 13] = c_outline

    guide_vents = [
        (308, 160, 1.08), (402, 148, 1.02), (500, 166, 0.98), (578, 202, 0.94),
        (264, 260, 1.12), (366, 296, 1.05), (476, 326, 1.00),
    ]
    for vx, vy, sc in guide_vents:
        r_pool = np.sqrt(((xx - vx) / (34.0 * sc)) ** 2 + ((yy - vy) / (23.0 * sc)) ** 2)
        img += (np.exp(-(r_pool ** 2)) * 0.44)[:, :, None] * np.array([32.0, 184.0, 212.0])

        rx, ry = int(round(9 * sc)), int(round(6 * sc))
        sh_v = (((xx - (vx + 4)) / (rx + 1)) ** 2 + ((yy - (vy + 3)) / (ry + 1)) ** 2) <= 1.0
        img[sh_v] *= 0.68
        for h_step in range(0, int(round(7 * sc))):
            t_h = h_step / max(7.0 * sc, 1.0)
            crx = max(3, int(round(rx * (1.0 - 0.38 * t_h))))
            cry = max(2, int(round(ry * (1.0 - 0.35 * t_h))))
            cy_s = vy + 2 - h_step
            for dy in range(-cry, cry + 1):
                for dx in range(-crx, crx + 1):
                    if (dx / crx) ** 2 + (dy / cry) ** 2 <= 1.0:
                        px, py = vx + dx, cy_s + dy
                        if 0 <= px < ww and 0 <= py < hh:
                            img[py, px] = c_top_mid if dx < 0 else c_side_dk
        cy_top = vy + 2 - int(round(6 * sc))
        cr_top = np.sqrt(((xx - vx) / (4.4 * sc)) ** 2 + ((yy - cy_top) / (2.8 * sc)) ** 2)
        img[(cr_top <= 1.25) & (cr_top > 0.78)] = c_gold_trim * 0.85
        img[(cr_top <= 0.78) & (cr_top > 0.42)] = np.array([56.0, 214.0, 228.0])
        img[cr_top <= 0.42] = c_cyan_glow

        for by_off, bx_off, rad_b in [(-6, -1, 2), (-12, 1, 1), (-18, -1, 1), (-23, 2, 1)]:
            px, py = vx + bx_off, cy_top + by_off
            if 1 <= px < ww - 1 and 1 <= py < hh - 1:
                img[py - rad_b + 1 : py + rad_b, px - rad_b + 1 : px + rad_b] = (
                    img[py - rad_b + 1 : py + rad_b, px - rad_b + 1 : px + rad_b] * 0.30 + c_cyan_glow * 0.70
                )


def render_ocean_scene_ocean() -> np.ndarray:
    yy, xx = np.mgrid[0:SCENE_H, 0:SCENE_W].astype(np.float32)

    warp_x = (fbm2d(xx, yy, scale=68.0, octaves=4, seed=901) - 0.5) * 32.0
    warp_y = (fbm2d(xx, yy, scale=68.0, octaves=4, seed=919) - 0.5) * 26.0
    wx, wy = xx + warp_x, yy + warp_y

    nw_ledge = 1.0 - np.sqrt((wx / 212.0) ** 2 + (wy / 186.0) ** 2)
    nw_ledge = np.maximum(
        nw_ledge, 0.44 * (1.0 - np.sqrt(((wx - 124.0) / 86.0) ** 2 + ((wy - 104.0) / 70.0) ** 2))
    )
    sw_reef = 0.54 * (1.0 - np.sqrt(((wx - 36.0) / 155.0) ** 2 + ((wy - 322.0) / 102.0) ** 2))

    ne_ridge_curve = 82.0 + 26.0 * np.sin((wx - 360.0) * 0.014) + (fbm2d(xx, yy, scale=38.0, octaves=3, seed=929) - 0.5) * 34.0
    ne_wall_sdf = (ne_ridge_curve - wy) / 96.0 * smoothstep(295.0, 395.0, wx) - (1.0 - smoothstep(295.0, 395.0, wx)) * 1.2
    dx_sp, dy_sp = (wx - 574.0) / 36.0, (wy - 112.0) / 22.0
    ne_spur = (1.0 - np.sqrt(dx_sp * dx_sp + dy_sp * dy_sp)) * 0.36
    ne_reef = np.maximum(ne_wall_sdf, ne_spur)

    reef_sdf = np.maximum(np.maximum(nw_ledge, sw_reef), ne_reef)
    reef_sdf += (fbm2d(xx, yy, scale=24.0, octaves=3, seed=937) - 0.5) * 0.14

    micro = fbm2d(xx, yy, scale=22.0, octaves=3, seed=967)
    raw_h = smoothstep(0.0, 0.22, reef_sdf) * 0.36 + smoothstep(0.22, 0.72, reef_sdf) * 0.24 + micro * 0.05
    terraced = np.floor(raw_h * 4.5) / 4.5 * 0.38 + raw_h * 0.62
    d_lh = np.sqrt((xx - 124.0) ** 2 + (yy - 104.0) ** 2)
    lh_flat = 1.0 - smoothstep(22.0, 44.0, d_lh)
    terraced = terraced * (1.0 - lh_flat * 0.78) + 0.36 * (lh_flat * 0.78)

    elev = np.where(reef_sdf > 0.0, np.maximum(terraced, 0.04), reef_sdf * 0.55).astype(np.float32)

    nx, ny, nz, slope, ndotl, cast_shadow, ao = compute_normals_and_shading(
        elev, z_scale=92.0, azimuth_deg=315.0, altitude_deg=38.0, shadow_steps=26, shadow_step_px=1.4
    )

    c_reef_turq = np.array([56.0, 174.0, 180.0], dtype=np.float32)
    c_reef_sand = np.array([106.0, 202.0, 198.0], dtype=np.float32)
    c_basalt_hi = np.array([80.0, 122.0, 138.0], dtype=np.float32)
    c_basalt_lo = np.array([44.0, 76.0, 96.0], dtype=np.float32)

    shelf = c_reef_turq * (1.0 - micro[:, :, None] * 0.44) + c_reef_sand * (micro[:, :, None] * 0.44)
    strata = 0.88 + 0.24 * (0.5 + 0.5 * np.sin(elev * 42.0 + micro * 3.5))
    basalt = (c_basalt_hi * (1.0 - micro[:, :, None] * 0.42) + c_basalt_lo * (micro[:, :, None] * 0.42)) * strata[:, :, None]
    rock_w = np.clip(smoothstep(0.22, 0.50, slope) + smoothstep(0.32, 0.58, elev) * 0.78, 0.0, 0.96)[:, :, None]
    albedo = shelf * (1.0 - rock_w) + basalt * rock_w

    ca_a = fbm2d(xx, yy, scale=24.0, octaves=3, seed=983)
    ca_b = fbm2d(xx + 27.0, yy - 15.0, scale=22.0, octaves=3, seed=997)
    caustic = np.clip(1.0 - np.abs(ca_a - ca_b) * 7.5, 0.0, 1.0) ** 2.2
    albedo += (caustic * smoothstep(0.04, 0.26, elev) * cast_shadow)[:, :, None] * np.array([34.0, 76.0, 82.0])

    sun_vis = (0.34 + 0.66 * cast_shadow) * ndotl
    aqua_sun = np.array([0.92, 1.20, 1.24], dtype=np.float32)
    abyss_shd = np.array([0.28, 0.44, 0.64], dtype=np.float32)
    light = abyss_shd[None, None, :] + (aqua_sun - abyss_shd)[None, None, :] * np.clip(sun_vis * 1.28, 0.0, 1.15)[:, :, None]
    reef_rgb = albedo * light * ao[:, :, None]

    reef_bin = (elev > 0.0).astype(np.uint8)
    dist_reef = cv2.distanceTransform(1 - reef_bin, cv2.DIST_L2, 5).astype(np.float32)
    canyon_pts = catmull_rom_chain([(235, 192), (344, 212), (470, 246), (638, 302)], 16)
    d_canyon = dist_to_polyline(xx, yy, canyon_pts)

    se_trench = smoothstep(225.0, 615.0, xx * 0.72 + yy * 0.68) * 148.0
    eff_d = np.maximum(dist_reef * 1.12 + se_trench * 0.68 - np.exp(-((d_canyon / 52.0) ** 2)) * 22.0, 0.0)

    d_stops = np.array([0.0, 16.0, 48.0, 102.0, 178.0, 290.0], dtype=np.float32)
    c_stops = np.array(
        [
            [68.0, 194.0, 200.0],
            [40.0, 150.0, 176.0],
            [26.0, 110.0, 158.0],
            [18.0, 74.0, 130.0],
            [11.0, 46.0, 96.0],
            [7.0, 28.0, 68.0],
        ],
        dtype=np.float32,
    )
    canyon_rgb = np.zeros((SCENE_H, SCENE_W, 3), dtype=np.float32)
    for c in range(3):
        canyon_rgb[:, :, c] = np.interp(eff_d, d_stops, c_stops[:, c])

    canyon_rgb += (caustic * (1.0 - smoothstep(10.0, 86.0, eff_d)))[:, :, None] * np.array([32.0, 72.0, 78.0])

    # Silky continuous luminous underwater current wisps gliding organically down the canyon corridor!
    stream_layer = np.zeros((SCENE_H, SCENE_W), dtype=np.float32)
    rng_c = np.random.default_rng(1049)
    for i in range(28):
        t0 = rng_c.uniform(0.04, 0.80)
        lat = rng_c.uniform(-44.0, 44.0)
        seg_len = rng_c.uniform(0.10, 0.24)
        idx_a = int(t0 * (len(canyon_pts) - 1))
        idx_b = min(len(canyon_pts) - 1, int((t0 + seg_len) * (len(canyon_pts) - 1)))
        if idx_b <= idx_a + 2:
            continue
        sub = canyon_pts[idx_a:idx_b]
        pts_curve = []
        for k in range(len(sub)):
            tk = k / max(len(sub) - 1, 1)
            px = sub[k, 0] - 0.24 * lat + math.sin(tk * 4.2 + i) * 3.0
            py = sub[k, 1] + 0.96 * lat + math.cos(tk * 3.1 + i) * 1.8
            pts_curve.append([int(round(px)), int(round(py))])
        tmp = np.zeros((SCENE_H, SCENE_W), dtype=np.uint8)
        cv2.polylines(tmp, [np.array(pts_curve, dtype=np.int32).reshape(-1, 1, 2)], False, 255, thickness=1, lineType=cv2.LINE_AA)
        # Taper softly at ends via gentle blur + peak weight
        w_s = float(rng_c.uniform(0.14, 0.28) * (1.0 - abs(lat) / 58.0))
        stream_layer = np.maximum(stream_layer, (tmp.astype(np.float32) / 255.0) * w_s)
    stream_glow = cv2.GaussianBlur(stream_layer, (5, 5), 1.4)
    stream_vis = (stream_layer * 0.75 + stream_glow * 0.65) * (1.0 - reef_bin)
    canyon_rgb += stream_vis[:, :, None] * np.array([96.0, 224.0, 238.0])

    # Soft luminous reef-edge drop-off glow
    rim = (dist_reef > 0.5) & (dist_reef < 2.6)
    canyon_rgb[rim] = canyon_rgb[rim] * 0.55 + np.array([104.0, 218.0, 224.0]) * 0.45

    img = np.where((elev > 0.0)[:, :, None], reef_rgb, canyon_rgb)
    dist_canyon_edge = cv2.distanceTransform(reef_bin, cv2.DIST_L2, 5).astype(np.float32)
    img[(elev > 0.0) & (dist_canyon_edge <= 1.4)] *= np.array([0.66, 0.76, 0.84])

    _draw_basalt_quay_and_vents(img)

    # Rich Starfire-style corals, tube sponges & kelp groves adorning NW, SW & NE terraced reefs!
    rng = np.random.default_rng(1061)
    props = [
        (24, 34, "kelp", 1.18), (48, 28, "coral_violet", 1.10), (78, 36, "kelp", 1.05),
        (106, 44, "coral_rose", 1.00), (164, 48, "kelp", 0.98), (184, 68, "sponge", 1.02),
        (28, 86, "coral_rose", 1.12), (56, 106, "kelp", 1.08), (82, 128, "sponge", 0.98),
        (26, 146, "kelp", 1.12), (58, 156, "coral_violet", 0.95),
        # SW reef bench
        (34, 284, "kelp", 1.22), (68, 304, "coral_violet", 1.18), (104, 326, "sponge", 1.08),
        (142, 340, "coral_rose", 1.02), (24, 342, "kelp", 1.16), (82, 344, "kelp", 1.05),
        # NE terraced basalt canyon rim
        (410, 44, "kelp", 0.96), (452, 56, "coral_violet", 0.98), (508, 42, "sponge", 0.92),
        (556, 56, "coral_rose", 0.95), (602, 68, "kelp", 0.96), (574, 114, "coral_violet", 0.82),
    ]
    props.sort(key=lambda p: p[1])
    for px, py, kind, sc in props:
        _draw_aquatic_coral_and_kelp_25d(img, px, py, kind, rng, scale=sc)

    return micro_pixel_finish(img, n_colors=104, dither_amp=4.0, micro_block_blend=0.16, edge_preserve=1.0, seed=404)


# =============================================================================
# 7. Validation & Visual Verification Contact Sheet
# =============================================================================
def verify_geometry(geo: dict):
    elev = geo["elev"]
    regions = geo["regions"]
    errors = []

    for n in regions["nations"]:
        cx, cy = n["capital"]
        e_cap = float(elev[cy, cx])
        if e_cap <= 0.04:
            errors.append(f"Nation {n['id']} capital {n['capital']} is not cleanly on dry land (elev={e_cap:.3f})!")
        poly_np = np.array(n["poly"], dtype=np.int32).reshape(-1, 1, 2)
        if cv2.pointPolygonTest(poly_np, (float(cx), float(cy)), False) < 0:
            errors.append(f"Nation {n['id']} capital {n['capital']} lies OUTSIDE its polygon!")

    ox, oy = regions["ocean"]["center"]
    e_oc = float(elev[oy, ox])
    if e_oc >= -0.02:
        errors.append(f"Ocean center {[ox, oy]} is NOT over open sea (elev={e_oc:.3f})!")
    oc_np = np.array(regions["ocean"]["poly"], dtype=np.int32).reshape(-1, 1, 2)
    if cv2.pointPolygonTest(oc_np, (float(ox), float(oy)), False) < 0:
        errors.append(f"Ocean center {[ox, oy]} lies OUTSIDE ocean polygon!")

    for rd in regions["roads"]:
        for px, py in rd["points"]:
            if float(elev[py, px]) <= 0.0:
                errors.append(f"Road {rd['from']}->{rd['to']} dips into water at {[px, py]} (elev={elev[py,px]:.3f})")
                break

    for sr in regions["seaRoutes"]:
        for px, py in sr["points"][1:-1]:
            if float(elev[py, px]) > 0.01:
                errors.append(f"Sea route {sr['from']}->{sr['to']} hits land at {[px, py]} (elev={elev[py,px]:.3f})")
                break

    if errors:
        raise RuntimeError("Geometry verification FAILED:\n  - " + "\n  - ".join(errors))
    print("[OK] Geometry verification passed: all 4 capitals on land/shelf, ocean center on deep sea, roads & seaRoutes valid!")


def build_verification_preview(
    land_cont: np.ndarray,
    ocean_cont: np.ndarray,
    land_scene: np.ndarray,
    ocean_scene: np.ndarray,
    regions: dict,
    out_path: str,
):
    pw, ph = 640, 360
    pad = 16
    hdr = 26
    canvas_w = pw * 2 + pad * 3
    canvas_h = (ph + hdr) * 3 + pad * 4

    sheet = Image.new("RGB", (canvas_w, canvas_h), (18, 22, 28))
    draw = ImageDraw.Draw(sheet)

    ov_img = Image.fromarray(land_cont.copy(), "RGB").convert("RGBA")
    ov_draw = ImageDraw.Draw(ov_img, "RGBA")

    upoly = [tuple(p) for p in regions["unifiedPoly"]]
    ov_draw.polygon(upoly, outline=(255, 220, 90, 235), width=5)

    opoly = [tuple(p) for p in regions["ocean"]["poly"]]
    ov_draw.polygon(opoly, fill=(40, 195, 235, 36), outline=(80, 235, 255, 220), width=3)

    for n in regions["nations"]:
        hx = n["color"].lstrip("#")
        rc, gc, bc = int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)
        npoly = [tuple(p) for p in n["poly"]]
        ov_draw.polygon(npoly, fill=(rc, gc, bc, 48), outline=(rc, gc, bc, 240), width=3)

    for rd in regions["roads"]:
        ov_draw.line([tuple(p) for p in rd["points"]], fill=(255, 240, 180, 230), width=3)
    for sr in regions["seaRoutes"]:
        ov_draw.line([tuple(p) for p in sr["points"]], fill=(110, 245, 255, 230), width=3)

    for n in regions["nations"]:
        cx, cy = n["capital"]
        ov_draw.ellipse((cx - 10, cy - 10, cx + 10, cy + 10), fill=(255, 225, 70, 255), outline=(30, 20, 10, 255), width=3)
        ov_draw.text((cx + 13, cy - 8), f"{n['id']} [{cx},{cy}]", fill=(255, 252, 220, 255))
        px, py = n["port"]
        ov_draw.rectangle((px - 6, py - 6, px + 6, py + 6), fill=(70, 230, 255, 255), outline=(10, 30, 50, 255), width=2)

    ox, oy = regions["ocean"]["center"]
    ov_draw.ellipse((ox - 11, oy - 11, ox + 11, oy + 11), fill=(70, 240, 255, 255), outline=(10, 30, 55, 255), width=3)
    ov_draw.text((ox - 54, oy + 14), f"ocean [{ox},{oy}]", fill=(210, 250, 255, 255))
    for wx_p, wy_p in regions["ocean"]["waypoints"]:
        ov_draw.ellipse((wx_p - 4, wy_p - 4, wx_p + 4, wy_p + 4), fill=(200, 250, 255, 220))

    ov_rgb = ov_img.convert("RGB")

    # 1:1 Native-Resolution Detail Crops mosaic (4 quadrants of 320x180 -> 640x360)
    detail = np.zeros((ph, pw, 3), dtype=np.uint8)
    detail[0:180, 0:320] = land_cont[380:560, 200:520]    # Player valley & lush woods
    detail[0:180, 320:640] = land_cont[95:275, 215:535]   # NW alpine peaks & glacial lake
    detail[180:360, 0:320] = land_cont[410:590, 660:980]  # SE Mediterranean peninsula & delta
    detail[180:360, 320:640] = ocean_cont[140:320, 220:540]  # Ocean glowing cyan rifts & reef beds
    detail[179:181, :] = (240, 220, 120)
    detail[:, 319:321] = (240, 220, 120)

    panels = [
        (0, 0, "1. world_continent_land.webp (1280x720 -> 0.5x view)", Image.fromarray(land_cont).resize((pw, ph), Image.Resampling.LANCZOS)),
        (1, 0, "2. world_continent_ocean.webp (1280x720 -> 0.5x view, 100% aquatic)", Image.fromarray(ocean_cont).resize((pw, ph), Image.Resampling.LANCZOS)),
        (0, 1, "3. Polygon / Anchor / Road / SeaRoute Alignment Overlay", ov_rgb.resize((pw, ph), Image.Resampling.LANCZOS)),
        (1, 1, "4. 1:1 Native Pixel Detail Crops (Valley | Alpine | SE Coast | Ocean Rifts)", Image.fromarray(detail)),
        (0, 2, "5. world_ocean_scene_land.webp (640x360 native 1:1)", Image.fromarray(land_scene)),
        (1, 2, "6. world_ocean_scene_ocean.webp (640x360 native 1:1)", Image.fromarray(ocean_scene)),
    ]

    for col, row, title, im in panels:
        x0 = pad + col * (pw + pad)
        y0 = pad + row * (ph + hdr + pad)
        draw.text((x0 + 4, y0 + 5), title, fill=(235, 240, 245))
        sheet.paste(im, (x0, y0 + hdr))
        draw.rectangle((x0 - 1, y0 + hdr - 1, x0 + pw, y0 + hdr + ph), outline=(65, 78, 94), width=1)

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    sheet.save(out_path, "PNG")
    print(f"[OK] Saved verification preview -> {out_path} ({os.path.getsize(out_path):,} B)")


def main():
    ap = argparse.ArgumentParser(description="Build Starfire Wave 1A Continent & Ocean Maps")
    ap.add_argument("--preview", default=DEFAULT_PREVIEW, help="Path for verification contact sheet PNG (empty to skip)")
    args = ap.parse_args()

    t0 = time.time()
    print("[1/5] Building shared continental heightfield, rivers & pixel-aligned regions...")
    geo = build_continent_geometry()
    verify_geometry(geo)

    print("[2/5] Rendering world_continent_land.webp (1280x720)...")
    land_cont = render_continent_land(geo)
    p_land = os.path.join(MAPS_DIR, "world_continent_land.webp")
    sz_land = save_lossless_webp(land_cont, p_land)
    print(f"      -> {p_land} ({sz_land:,} B)")

    print("[3/5] Rendering world_continent_ocean.webp (1280x720)...")
    ocean_cont = render_continent_ocean(geo)
    p_ocean = os.path.join(MAPS_DIR, "world_continent_ocean.webp")
    sz_ocean = save_lossless_webp(ocean_cont, p_ocean)
    print(f"      -> {p_ocean} ({sz_ocean:,} B)")

    print("[4/5] Rendering Layer 3 ocean scenes (640x360 land & ocean)...")
    land_scene = render_ocean_scene_land()
    p_sl = os.path.join(MAPS_DIR, "world_ocean_scene_land.webp")
    sz_sl = save_lossless_webp(land_scene, p_sl)
    print(f"      -> {p_sl} ({sz_sl:,} B)")

    ocean_scene = render_ocean_scene_ocean()
    p_so = os.path.join(MAPS_DIR, "world_ocean_scene_ocean.webp")
    sz_so = save_lossless_webp(ocean_scene, p_so)
    print(f"      -> {p_so} ({sz_so:,} B)")

    print("[5/5] Writing world_continent_regions.json...")
    p_json = os.path.join(MAPS_DIR, "world_continent_regions.json")
    with open(p_json, "w", encoding="utf-8") as f:
        json.dump(geo["regions"], f, ensure_ascii=False, indent=2)
    sz_json = os.path.getsize(p_json)
    print(f"      -> {p_json} ({sz_json:,} B)")

    if args.preview:
        build_verification_preview(land_cont, ocean_cont, land_scene, ocean_scene, geo["regions"], args.preview)

    print(f"[DONE] Total build time: {time.time() - t0:.2f}s")


if __name__ == "__main__":
    main()
