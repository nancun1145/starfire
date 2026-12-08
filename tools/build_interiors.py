#!/usr/bin/env python3
"""Build 8 bespoke 640x360 lossless WebP AoE2:DE-grade isometric cutaway interiors.

Pipeline per interior room:
  1. Load 16:9 HD master from assets/hd_masters/interior_<room>_<realm>.webp
  2. Exact 16:9 center-crop + gentle bilateral denoise preserving fine architectural detail
  3. PixelOE contrast-aware outline expansion & crisp 2x block downscale to 640x360
  4. Border flood-fill exterior ambient void + under-slab cast-shadow cleanup
  5. Crisp 4x4 Ordered Bayer diagonal light shafts originating inside each room's arched
     windows / ocean viewing portholes + low-edge 4x4 Bayer dithering prior to quantization
  6. Interior-only chroma-weighted LAB k-means quantization (rich 56-62 color AoE2:DE palette)
  7. Isolated speckle cleanup + Aseprite L-corner 1px diagonal outline thinning
  8. Clean 4x4 Bayer-dithered dark ambient surround vignette (warm umber for Land,
     deep abyssal navy-teal for Ocean) + quantized 1px Sel-Out cutaway silhouette
  9. Save lossless 640x360 WebP to assets/maps/<key>.webp + optional 2x4 contact sheet

Usage:
  python3 tools/build_interiors.py
  python3 tools/build_interiors.py --sheet /path/to/interiors_sheet.png
  python3 tools/build_interiors.py --only interior_hall_land,interior_hall_ocean
"""
import argparse
import os
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(TOOLS_DIR)
sys.path.insert(0, TOOLS_DIR)

from aseprite_grade import BAYER_4X4, aseprite_l_corner_thin  # noqa: E402
from pixeloe_core import (  # noqa: E402
    cleanup_isolated_speckles,
    pixeloe_contrast_downscale,
    pixeloe_outline_expansion,
)

TARGET_W = 640
TARGET_H = 360

# Curated room specifications (beam coords start cleanly inside each window/porthole opening):
#   beams: list of (x0, y0, x1, y1, w0, w1, strength) in 640x360 pixel coordinates.
ROOM_SPECS = [
    {
        "key": "interior_forge_land",
        "realm": "land",
        "label": "Forge Land — 冶炼高炉车间",
        "n_colors": 58,
        "sat_boost": 1.06,
        "bayer_amp": 4.2,
        "beam_amp": 0.90,
        "beams": [
            (142, 152, 206, 240, 12, 34, 0.72),
            (286, 100, 336, 198, 11, 32, 0.76),
            (358, 98, 304, 208, 12, 34, 0.84),
            (432, 128, 362, 238, 12, 36, 0.88),
            (500, 162, 434, 256, 12, 32, 0.72),
        ],
    },
    {
        "key": "interior_forge_ocean",
        "realm": "ocean",
        "label": "Forge Ocean — 深海热液熔铸室",
        "n_colors": 56,
        "sat_boost": 1.06,
        "bayer_amp": 4.6,
        "beam_amp": 0.88,
        "beams": [
            (372, 76, 308, 188, 15, 38, 0.82),
            (418, 98, 348, 224, 16, 42, 0.90),
            (466, 122, 396, 252, 16, 42, 0.86),
            (512, 148, 456, 260, 14, 34, 0.70),
        ],
    },
    {
        "key": "interior_academy_land",
        "realm": "land",
        "label": "Academy Land — 书库与帝国学院大厅",
        "n_colors": 58,
        "sat_boost": 1.05,
        "bayer_amp": 4.4,
        "beam_amp": 0.88,
        "beams": [
            (142, 148, 210, 242, 13, 34, 0.72),
            (214, 114, 286, 218, 14, 36, 0.80),
            (288, 86, 342, 192, 13, 34, 0.82),
            (358, 88, 304, 198, 13, 34, 0.84),
            (432, 118, 366, 226, 14, 36, 0.80),
            (502, 154, 440, 246, 13, 32, 0.70),
        ],
    },
    {
        "key": "interior_academy_ocean",
        "realm": "ocean",
        "label": "Academy Ocean — 深海博物院与星声厅",
        "n_colors": 56,
        "sat_boost": 1.06,
        "bayer_amp": 4.8,
        "beam_amp": 0.86,
        "beams": [
            (180, 126, 246, 220, 16, 42, 0.74),
            (226, 98, 294, 206, 18, 44, 0.84),
            (276, 76, 324, 184, 16, 42, 0.84),
            (366, 78, 318, 186, 16, 42, 0.86),
            (416, 102, 354, 210, 18, 44, 0.86),
            (464, 128, 404, 224, 16, 40, 0.74),
        ],
    },
    {
        "key": "interior_harbor_land",
        "realm": "land",
        "label": "Harbor Land — 商栈港务大厅",
        "n_colors": 62,
        "sat_boost": 1.06,
        "bayer_amp": 4.2,
        "beam_amp": 0.92,
        "beams": [
            (422, 144, 312, 246, 32, 68, 0.94),
            (144, 150, 204, 232, 12, 30, 0.66),
            (214, 120, 266, 202, 12, 30, 0.66),
        ],
    },
    {
        "key": "interior_harbor_ocean",
        "realm": "ocean",
        "label": "Harbor Ocean — 洋流贸易总署",
        "n_colors": 56,
        "sat_boost": 1.06,
        "bayer_amp": 4.6,
        "beam_amp": 0.88,
        "beams": [
            (424, 122, 272, 248, 42, 88, 0.92),
            (448, 150, 336, 270, 32, 68, 0.74),
        ],
    },
    {
        "key": "interior_hall_land",
        "realm": "land",
        "label": "Hall Land — 议事火塘与奇观施工大殿",
        "n_colors": 62,
        "sat_boost": 1.08,
        "bayer_amp": 4.2,
        "beam_amp": 0.72,
        "beams": [
            # Start cleanly inside the lower arch of each clerestory window (below stone parapet)
            (252, 54, 276, 152, 11, 28, 0.65),
            (320, 48, 320, 148, 12, 30, 0.72),
            (388, 56, 356, 162, 12, 34, 0.84),
            (448, 76, 396, 188, 13, 36, 0.88),
            (494, 108, 440, 214, 12, 32, 0.78),
        ],
    },
    {
        "key": "interior_hall_ocean",
        "realm": "ocean",
        "label": "Hall Ocean — 潮汐圣殿议厅",
        "n_colors": 58,
        "sat_boost": 1.06,
        "bayer_amp": 4.8,
        "beam_amp": 0.62,
        "beams": [
            # Subtle Bayer pixelization aligned strictly along the existing volumetric window shafts
            (194, 82, 232, 178, 12, 32, 0.62),
            (252, 58, 278, 158, 13, 34, 0.68),
            (320, 52, 320, 156, 14, 36, 0.74),
            (388, 60, 358, 166, 14, 36, 0.78),
            (448, 80, 400, 190, 14, 38, 0.76),
            (496, 110, 444, 212, 12, 32, 0.64),
        ],
    },
]


def seed_everything(seed: int) -> None:
    cv2.setRNGSeed(int(seed))
    np.random.seed(int(seed) & 0xFFFFFFFF)


def crop_to_16_9(rgb: np.ndarray) -> np.ndarray:
    h, w, _ = rgb.shape
    target = TARGET_W / TARGET_H
    cur = w / h
    if abs(cur - target) < 1e-3:
        return rgb
    if cur > target:
        nw = int(round(h * target))
        x0 = (w - nw) // 2
        return rgb[:, x0 : x0 + nw]
    nh = int(round(w / target))
    y0 = (h - nh) // 2
    return rgb[y0 : y0 + nh, :]


def detect_exterior_void(rgb_640: np.ndarray, tol: int = 12) -> np.ndarray:
    """Flood-fill from all 4 image borders to cleanly isolate the dark cutaway surround
    without encroaching into deeply shadowed architectural wall recesses."""
    h, w, _ = rgb_640.shape
    corners = np.concatenate(
        [
            rgb_640[0:12, 0:12].reshape(-1, 3),
            rgb_640[0:12, w - 12 : w].reshape(-1, 3),
            rgb_640[h - 12 : h, 0:12].reshape(-1, 3),
            rgb_640[h - 12 : h, w - 12 : w].reshape(-1, 3),
        ],
        axis=0,
    )
    bg_med = np.median(corners, axis=0).astype(np.float32)
    arr = rgb_640.astype(np.float32)

    # 1. Pixels strictly matching the flat ambient surround OR darker than surround
    dist = np.linalg.norm(arr - bg_med[None, None, :], axis=-1)
    darker_shadow = (
        (arr[:, :, 0] <= bg_med[0] + 2.0)
        & (arr[:, :, 1] <= bg_med[1] + 2.0)
        & (arr[:, :, 2] <= bg_med[2] + 2.0)
    )
    cand = ((dist <= tol) | darker_shadow).astype(np.uint8)

    # Keep ONLY connected components touching the outer border (never enter interior rooms!)
    _, labels = cv2.connectedComponents(cand, connectivity=4)
    border_labels = (
        set(np.unique(labels[0, :]))
        | set(np.unique(labels[-1, :]))
        | set(np.unique(labels[:, 0]))
        | set(np.unique(labels[:, -1]))
    )
    border_labels.discard(0)
    void = np.isin(labels, list(border_labels))

    # 2. Remove any detached 1-2px floating shadow wisps outside the single main room silhouette
    solid = (~void).astype(np.uint8)
    # Gentle morphological opening on thin 1px exterior shadow tendrils, then keep largest main chamber
    k_cross = np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], np.uint8)
    solid_open = cv2.morphologyEx(solid, cv2.MORPH_OPEN, k_cross)
    num_s, s_lbl, stats, _ = cv2.connectedComponentsWithStats(solid_open, connectivity=8)
    if num_s > 1:
        # Largest non-background component is the cutaway room itself
        largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        main_room = (s_lbl == largest).astype(np.uint8)
        # Re-include valid 1px architectural protrusions directly touching the main room
        near_main = cv2.dilate(main_room, np.ones((3, 3), np.uint8), iterations=1) > 0
        solid_clean = (main_room > 0) | ((solid > 0) & near_main)
        void = ~solid_clean

    # Re-ensure void is strictly border-connected (fill any trapped exterior shadow pockets safely)
    _, labels2 = cv2.connectedComponents(void.astype(np.uint8), connectivity=4)
    b2 = (
        set(np.unique(labels2[0, :]))
        | set(np.unique(labels2[-1, :]))
        | set(np.unique(labels2[:, 0]))
        | set(np.unique(labels2[:, -1]))
    )
    b2.discard(0)
    return np.isin(labels2, list(b2))


def make_bayer_ambient_void(realm: str, void_mask: np.ndarray) -> np.ndarray:
    """Render a crisp 4x4 Bayer-dithered dark ambient surround vignette hugging the cutaway room."""
    h, w = void_mask.shape
    dist = cv2.distanceTransform(void_mask.astype(np.uint8), cv2.DIST_L2, 5)
    t = np.clip(dist / 92.0, 0.0, 1.0)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    rad = np.sqrt(((xx - w * 0.5) / (w * 0.52)) ** 2 + ((yy - h * 0.5) / (h * 0.54)) ** 2)
    t = np.clip(t * 0.72 + np.clip((rad - 0.58) / 0.65, 0.0, 1.0) * 0.38, 0.0, 1.0)

    if realm == "land":
        ramp = np.array(
            [
                [34, 26, 20],
                [29, 22, 17],
                [24, 18, 14],
                [20, 15, 11],
                [15, 11, 8],
            ],
            dtype=np.uint8,
        )
    else:
        ramp = np.array(
            [
                [12, 34, 46],
                [9, 28, 39],
                [7, 23, 33],
                [6, 19, 28],
                [4, 14, 22],
            ],
            dtype=np.uint8,
        )

    bayer = np.tile(BAYER_4X4, (h // 4 + 1, w // 4 + 1))[:h, :w]
    n_steps = len(ramp) - 1
    scaled = np.clip(t * n_steps + bayer * 0.78, 0.0, n_steps)
    idx = np.rint(scaled).astype(np.int32)
    return ramp[idx]


def build_diagonal_beam_field(beams, h: int, w: int) -> np.ndarray:
    """Compute smooth tapered diagonal light-shaft intensity map from window/porthole cones."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    field = np.zeros((h, w), dtype=np.float32)

    for x0, y0, x1, y1, w0, w1, strength in beams:
        dx = float(x1 - x0)
        dy = float(y1 - y0)
        length = max(1.0, float(np.hypot(dx, dy)))
        ux, uy = dx / length, dy / length
        px, py = -uy, ux

        rx = xx - x0
        ry = yy - y0
        along = rx * ux + ry * uy
        perp = np.abs(rx * px + ry * py)

        u = along / length
        half_w = 0.5 * (w0 + (w1 - w0) * np.clip(u, 0.0, 1.0))
        # Soft feather right at window opening + gentle conical decay along floor
        long_mask = np.clip(u / 0.14, 0.0, 1.0) * np.clip((1.0 - u) / 0.48, 0.0, 1.0)
        lat_mask = np.clip(1.0 - (perp / np.maximum(half_w, 1.0)) ** 1.5, 0.0, 1.0)
        cone = long_mask * lat_mask * float(strength)
        field = np.maximum(field, cone)

    return np.clip(field, 0.0, 1.0)


def apply_bayer_light_shafts_pre_quant(
    bgr_sm: np.ndarray,
    imp_sm: np.ndarray,
    void_mask: np.ndarray,
    realm: str,
    beams,
    bayer_amp: float,
    beam_amp: float,
) -> np.ndarray:
    """Apply crisp 4x4 Ordered Bayer diagonal light shafts & smooth-region dithering before LAB quantization."""
    h, w, _ = bgr_sm.shape
    bayer = np.tile(BAYER_4X4, (h // 4 + 1, w // 4 + 1))[:h, :w]
    interior = ~void_mask

    # 1. Tapered diagonal light-shaft field inside cutaway room
    beam = build_diagonal_beam_field(beams, h, w) * interior.astype(np.float32) * beam_amp

    # Protect dark architectural outlines & deep mortar lines from light washout
    gray = cv2.cvtColor(bgr_sm, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    outline_protect = np.clip((gray - 0.16) / 0.24, 0.0, 1.0)
    beam_eff = beam * outline_protect

    # 2. Smooth 4-level Ordered 4x4 Bayer stippled radiance ramp (crisp pixel shafts, zero hard polygonal cutoffs!)
    #    Maps continuous beam_eff in [0, 1] -> discrete {0, 0.33, 0.67, 1.0} via 4x4 Bayer matrix!
    n_tiers = 3.0
    shaft_level = np.floor(np.clip(beam_eff * (n_tiers + 0.35) + (bayer + 0.5), 0.0, n_tiers)) / n_tiers
    shaft_level = shaft_level * interior.astype(np.float32)

    rgb = cv2.cvtColor(bgr_sm, cv2.COLOR_BGR2RGB).astype(np.float32)
    if realm == "land":
        beam_tint = np.array([255.0, 226.0, 154.0], dtype=np.float32)
        alpha = shaft_level[..., None] * 0.13
        rgb = rgb * (1.0 - alpha) + beam_tint[None, None, :] * alpha + shaft_level[..., None] * np.array([7.0, 5.0, 1.5])
    else:
        beam_tint = np.array([104.0, 236.0, 248.0], dtype=np.float32)
        alpha = shaft_level[..., None] * 0.13
        rgb = rgb * (1.0 - alpha) + beam_tint[None, None, :] * alpha + shaft_level[..., None] * np.array([1.5, 8.0, 10.0])

    rgb = np.clip(rgb, 0, 255).astype(np.uint8)
    bgr_lit = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)

    # 3. Authentic 4x4 Bayer L-channel dithering on low-edge interior surfaces & beam edges
    lab = cv2.cvtColor(bgr_lit, cv2.COLOR_BGR2LAB).astype(np.float32)
    low_edge = np.clip(1.0 - imp_sm * 2.1, 0.0, 1.0) * interior.astype(np.float32)
    dither_amp = bayer_amp * low_edge + 3.6 * (beam_eff > 0.10).astype(np.float32) * low_edge
    lab[:, :, 0] = np.clip(lab[:, :, 0] + bayer * dither_amp, 0, 255)
    return cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2BGR)


def quantize_interior_only(bgr_img: np.ndarray, imp_sm: np.ndarray, void_mask: np.ndarray, n_colors: int):
    """Run chroma- & contrast-weighted LAB k-means strictly on interior pixels (fast & vivid)."""
    h, w, _ = bgr_img.shape
    interior = ~void_mask
    lab = cv2.cvtColor(bgr_img, cv2.COLOR_BGR2LAB).astype(np.float32)

    int_lab = lab[interior]
    int_imp = imp_sm[interior]

    # Weight architectural outlines AND vivid accents (crimson tapestries, cloth bolts, brass, cyan glow)
    w_edge = (int_imp / max(1e-6, float(int_imp.max())) * 3.5 + 1.0).astype(np.int32)
    chroma = np.hypot(int_lab[:, 1] - 128.0, int_lab[:, 2] - 128.0)
    w_chroma = np.clip(((chroma - 20.0) / 6.5).astype(np.int32), 0, 6)
    repeats = np.clip(w_edge + w_chroma, 1, 8)

    samples = np.repeat(int_lab, repeats, axis=0)
    # Deterministic stratified subsample to <= 85,000 samples (4x faster, virtually identical centroids)
    max_samples = 85000
    if len(samples) > max_samples:
        idx = np.linspace(0, len(samples) - 1, max_samples, dtype=np.int64)
        samples = samples[idx]

    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.45)
    _, _, centers = cv2.kmeans(samples, n_colors, None, criteria, 4, cv2.KMEANS_PP_CENTERS)

    flat_lab = lab.reshape(-1, 3)
    nearest = np.zeros(flat_lab.shape[0], dtype=np.int32)
    chunk = 32768
    for i in range(0, flat_lab.shape[0], chunk):
        sub = flat_lab[i : i + chunk, None, :]
        dists = np.sum((sub - centers[None, :, :]) ** 2, axis=-1)
        nearest[i : i + chunk] = np.argmin(dists, axis=-1)

    lbl_map = nearest.reshape(h, w)
    lbl_map[void_mask] = n_colors

    quant_lab = centers[np.minimum(lbl_map, n_colors - 1)].clip(0, 255).astype(np.uint8)
    quant_bgr = cv2.cvtColor(quant_lab, cv2.COLOR_LAB2BGR)
    return quant_bgr, lbl_map


def apply_cutaway_selout_silhouette(rgb_interior: np.ndarray, rgb_void: np.ndarray, void_mask: np.ndarray, realm: str) -> np.ndarray:
    """Composite interior + Bayer void and enforce a clean quantized 1px Sel-Out cutaway silhouette."""
    h, w, _ = rgb_interior.shape
    out = np.where(void_mask[..., None], rgb_void, rgb_interior).copy()

    solid = (~void_mask).astype(np.uint8)
    dil = cv2.dilate(solid, np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], np.uint8), iterations=1)
    ring = (dil > 0) & void_mask

    # Quantized 3-tone Sel-Out palette keeps total palette ultra-crisp & lossless WebP compact
    if realm == "land":
        sel_pal = np.array([[22, 16, 12], [38, 28, 20], [56, 42, 28]], dtype=np.uint8)
    else:
        sel_pal = np.array([[5, 16, 24], [12, 30, 42], [20, 46, 60]], dtype=np.uint8)

    ys, xs = np.where(ring)
    for y, x in zip(ys, xs):
        nbs = []
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < h and 0 <= nx < w and not void_mask[ny, nx]:
                nbs.append(rgb_interior[ny, nx].astype(np.float32))
        if nbs:
            lum = float(np.mean(nbs))
            tier = 0 if lum < 82.0 else (1 if lum < 155.0 else 2)
            out[y, x] = sel_pal[tier]
    return out


def audit_ocean_purity(rgb: np.ndarray, void_mask: np.ndarray) -> float:
    """Return fraction of interior pixels with warm orange/red/fire hues (must be ~0% for Ocean)."""
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    interior = ~void_mask
    warm_hue = (hsv[:, :, 0] <= 22) | (hsv[:, :, 0] >= 165)
    vivid_warm = warm_hue & (hsv[:, :, 1] >= 95) & (hsv[:, :, 2] >= 90) & interior
    return float(vivid_warm.sum()) / max(1, int(interior.sum()))


def process_interior(spec: dict, hd_dir: str, out_dir: str, seed: int) -> tuple[Image.Image, dict]:
    key = spec["key"]
    realm = spec["realm"]
    src_path = os.path.join(hd_dir, f"{key}.webp")
    out_path = os.path.join(out_dir, f"{key}.webp")
    if not os.path.exists(src_path):
        raise FileNotFoundError(f"Missing HD master: {src_path}")

    seed_everything(seed)
    raw = np.array(Image.open(src_path).convert("RGB"))
    cropped = crop_to_16_9(raw)

    # 1. Gentle bilateral denoise (preserves masonry lines, bronze scales, miniature Wonders)
    bgr = cv2.cvtColor(cropped, cv2.COLOR_RGB2BGR)
    bgr = cv2.bilateralFilter(bgr, d=5, sigmaColor=20, sigmaSpace=20)

    # 2. PixelOE contrast-aware outline expansion & crisp 2x block downscale to 640x360
    patch = 2
    work_w, work_h = TARGET_W * patch, TARGET_H * patch
    bgr_work = cv2.resize(bgr, (work_w, work_h), interpolation=cv2.INTER_AREA)
    bgr_oe, imp = pixeloe_outline_expansion(
        bgr_work,
        erode_iter=1,
        dilate_iter=1,
        k=6,
        avg_scale=9.2,
        dist_scale=3.8,
    )
    bgr_sm = pixeloe_contrast_downscale(bgr_oe, TARGET_W, TARGET_H, patch_size=patch)
    imp_sm = cv2.resize(imp, (TARGET_W, TARGET_H), interpolation=cv2.INTER_AREA)

    # 3. Cleanly segment exterior cutaway ambient void without eating shadowed wall recesses
    rgb_sm = cv2.cvtColor(bgr_sm, cv2.COLOR_BGR2RGB)
    void_mask = detect_exterior_void(rgb_sm, tol=12)

    # 4. Crisp 4x4 Ordered Bayer diagonal light shafts & low-edge pixel dithering
    bgr_lit = apply_bayer_light_shafts_pre_quant(
        bgr_sm,
        imp_sm,
        void_mask,
        realm=realm,
        beams=spec["beams"],
        bayer_amp=spec["bayer_amp"],
        beam_amp=spec["beam_amp"],
    )

    # 5. Subtle AoE2:DE sunlit color richness boost inside the room
    hsv = cv2.cvtColor(bgr_lit, cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[:, :, 1] = np.clip(hsv[:, :, 1] * spec["sat_boost"], 0, 255)
    bgr_lit = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)

    # 6. Interior-only chroma-weighted LAB k-means quantization
    bgr_q, lbl_map = quantize_interior_only(bgr_lit, imp_sm, void_mask, n_colors=spec["n_colors"])

    # 7. Isolated speckle cleanup + Aseprite L-corner 1px outline thinning on interior
    bgr_clean = cleanup_isolated_speckles(bgr_q, lbl_map, lum_preserve_delta=30)
    bgr_clean = aseprite_l_corner_thin(bgr_clean, lbl_map, dark_thresh=52)
    rgb_interior = cv2.cvtColor(bgr_clean, cv2.COLOR_BGR2RGB)

    # 8. Compose with 4x4 Bayer ambient surround vignette + quantized 1px Sel-Out cutaway silhouette
    rgb_void = make_bayer_ambient_void(realm, void_mask)
    final_rgb = apply_cutaway_selout_silhouette(rgb_interior, rgb_void, void_mask, realm)

    out_img = Image.fromarray(final_rgb, "RGB")
    os.makedirs(out_dir, exist_ok=True)
    out_img.save(out_path, "WEBP", lossless=True, quality=100, method=6)

    n_cols = len(out_img.getcolors(1 << 18) or [])
    warm_ratio = audit_ocean_purity(final_rgb, void_mask) if realm == "ocean" else 0.0
    stats = {
        "key": key,
        "size": out_img.size,
        "colors": n_cols,
        "bytes": os.path.getsize(out_path),
        "void_pct": float(void_mask.mean()) * 100.0,
        "ocean_warm_pct": warm_ratio * 100.0,
    }
    return out_img, stats


def load_font(size: int):
    for p in (
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def build_contact_sheet(images_by_key: dict[str, Image.Image], sheet_path: str) -> None:
    """Create a crisp 2x4 (Land | Ocean x 4 rooms) 1:1 native pixel contact sheet."""
    cols = 2
    rows = 4
    pad = 12
    bar_h = 28
    title_h = 44
    cell_w, cell_h = TARGET_W, TARGET_H

    sheet_w = pad + cols * (cell_w + pad)
    sheet_h = title_h + pad + rows * (cell_h + bar_h + pad)
    sheet = Image.new("RGB", (sheet_w, sheet_h), (14, 16, 20))
    draw = ImageDraw.Draw(sheet)

    title_font = load_font(20)
    label_font = load_font(15)

    draw.rectangle([0, 0, sheet_w, title_h], fill=(22, 26, 32))
    draw.text(
        (pad, 11),
        "Starfire Wave 1B-1 — 8 Bespoke 640x360 AoE2:DE Isometric Cutaway Interiors (Land vs Ocean · 1:1 Native)",
        fill=(242, 224, 184),
        font=title_font,
    )

    for idx, spec in enumerate(ROOM_SPECS):
        key = spec["key"]
        if key not in images_by_key:
            continue
        r = idx // cols
        c = idx % cols
        x = pad + c * (cell_w + pad)
        y = title_h + pad + r * (cell_h + bar_h + pad)

        bar_bg = (42, 32, 24) if spec["realm"] == "land" else (12, 34, 48)
        txt_col = (248, 226, 178) if spec["realm"] == "land" else (142, 236, 248)
        draw.rectangle([x, y, x + cell_w - 1, y + bar_h - 1], fill=bar_bg)
        draw.text((x + 8, y + 5), f"{key}.webp  |  {spec['label']}", fill=txt_col, font=label_font)

        sheet.paste(images_by_key[key], (x, y + bar_h))
        draw.rectangle([x, y, x + cell_w - 1, y + bar_h + cell_h - 1], outline=(76, 84, 96), width=1)

    os.makedirs(os.path.dirname(os.path.abspath(sheet_path)), exist_ok=True)
    sheet.save(sheet_path)
    print(f"Contact sheet saved -> {sheet_path}  ({sheet.size[0]}x{sheet.size[1]})", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build 8 Starfire 640x360 lossless WebP isometric interiors.")
    parser.add_argument("--hd-dir", default=os.path.join(ROOT_DIR, "assets", "hd_masters"))
    parser.add_argument("--out-dir", default=os.path.join(ROOT_DIR, "assets", "maps"))
    parser.add_argument("--sheet", default="", help="Optional path to save a 2x4 contact sheet PNG.")
    parser.add_argument("--only", default="", help="Optional comma-separated subset of interior keys.")
    parser.add_argument("--seed", type=int, default=42, help="Deterministic k-means RNG seed.")
    args = parser.parse_args()

    only_set = {s.strip() for s in args.only.split(",") if s.strip()} if args.only else None
    rendered = {}

    for spec in ROOM_SPECS:
        if only_set and spec["key"] not in only_set:
            continue
        img, st = process_interior(spec, args.hd_dir, args.out_dir, seed=args.seed)
        rendered[spec["key"]] = img
        ocean_note = f"  warm_leak={st['ocean_warm_pct']:.2f}%" if spec["realm"] == "ocean" else ""
        print(
            f"  [OK] {st['key']}.webp  {st['size'][0]}x{st['size'][1]}  "
            f"{st['colors']:3d} colors  {st['bytes']:7d} B  void={st['void_pct']:4.1f}%{ocean_note}",
            flush=True,
        )

    if args.sheet:
        for spec in ROOM_SPECS:
            k = spec["key"]
            if k not in rendered:
                p = os.path.join(args.out_dir, f"{k}.webp")
                if os.path.exists(p):
                    rendered[k] = Image.open(p).convert("RGB")
        build_contact_sheet(rendered, args.sheet)


if __name__ == "__main__":
    main()
