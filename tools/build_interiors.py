#!/usr/bin/env python3
"""Build 8 bespoke 640x360 lossless WebP Option A AoE2:DE isometric cutaway interiors.

Option A Visual Calibration (Age of Empires II: Definitive Edition + subtle micro-pixelation):
  1. Load 16:9 HD master from assets/hd_masters/interior_<room>_<realm>.webp
  2. Exact 16:9 center-crop + direct crisp Lanczos 640x360 resampling (1:1 exact furniture coords)
  3. Clean border flood-fill exterior ambient void segmentation (no encroaching on dark recesses)
  4. Surgical 3x3 black-hat softening of thin pitch-black comic ink lines into warm dark umber
     (Land) or deep oceanic slate (Ocean) mortar/crevices — ZERO harsh black outlines!
  5. Gentle micro-crispness luminance refinement (highlight-weighted, zero dark haloing)
  6. Smooth sunlit warm-gold (Land) / bioluminescent-cyan (Ocean) diagonal window/porthole shafts
     + subtle AoE2:DE color richness & strict 0.00% Ocean warm/orange leakage enforcement
  7. Delicate low-edge 4x4 micro-dither + interior-only chroma-weighted LAB k-means quantization
     (132-136 rich interior tones + 8 smooth ambient void/AO tones = 140-144 total colors)
  8. Smooth dark ambient surround vignette + soft ambient-occlusion cutaway edge (no harsh Sel-Out!)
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

from aseprite_grade import BAYER_4X4  # noqa: E402

TARGET_W = 640
TARGET_H = 360

# Curated room specifications (beam coords start cleanly inside each window/porthole opening):
#   n_colors: interior LAB palette size (total colors with 8-tone ambient void/AO = n_colors + 8 <= 144)
#   beams: list of (x0, y0, x1, y1, w0, w1, strength) in 640x360 pixel coordinates.
ROOM_SPECS = [
    {
        "key": "interior_forge_land",
        "realm": "land",
        "label": "Forge Land — 冶炼高炉车间",
        "n_colors": 134,
        "sat_boost": 1.05,
        "bayer_amp": 1.85,
        "beam_amp": 0.48,
        "ink_soften": 0.36,
        "beams": [
            (142, 152, 206, 240, 14, 38, 0.70),
            (286, 100, 336, 198, 12, 34, 0.74),
            (358, 98, 304, 208, 14, 38, 0.82),
            (432, 128, 362, 238, 14, 40, 0.86),
            (500, 162, 434, 256, 14, 36, 0.70),
        ],
    },
    {
        "key": "interior_forge_ocean",
        "realm": "ocean",
        "label": "Forge Ocean — 深海热液熔铸室",
        "n_colors": 134,
        "sat_boost": 1.05,
        "bayer_amp": 1.90,
        "beam_amp": 0.46,
        "ink_soften": 0.32,
        "beams": [
            (372, 76, 308, 188, 16, 42, 0.80),
            (418, 98, 348, 224, 18, 46, 0.88),
            (466, 122, 396, 252, 18, 46, 0.84),
            (512, 148, 456, 260, 16, 38, 0.68),
        ],
    },
    {
        "key": "interior_academy_land",
        "realm": "land",
        "label": "Academy Land — 书库与帝国学院大厅",
        "n_colors": 134,
        "sat_boost": 1.04,
        "bayer_amp": 1.80,
        "beam_amp": 0.44,
        "ink_soften": 0.34,
        "beams": [
            (142, 148, 210, 242, 14, 38, 0.70),
            (214, 114, 286, 218, 16, 40, 0.78),
            (288, 86, 342, 192, 14, 38, 0.80),
            (358, 88, 304, 198, 14, 38, 0.82),
            (432, 118, 366, 226, 16, 40, 0.78),
            (502, 154, 440, 246, 14, 36, 0.68),
        ],
    },
    {
        "key": "interior_academy_ocean",
        "realm": "ocean",
        "label": "Academy Ocean — 深海博物院与星声厅",
        "n_colors": 134,
        "sat_boost": 1.05,
        "bayer_amp": 1.90,
        "beam_amp": 0.44,
        "ink_soften": 0.32,
        "beams": [
            (180, 126, 246, 220, 18, 44, 0.72),
            (226, 98, 294, 206, 20, 48, 0.82),
            (276, 76, 324, 184, 18, 44, 0.82),
            (366, 78, 318, 186, 18, 44, 0.84),
            (416, 102, 354, 210, 20, 48, 0.84),
            (464, 128, 404, 224, 18, 42, 0.72),
        ],
    },
    {
        "key": "interior_harbor_land",
        "realm": "land",
        "label": "Harbor Land — 商栈港务大厅",
        "n_colors": 136,
        "sat_boost": 1.05,
        "bayer_amp": 1.85,
        "beam_amp": 0.50,
        "ink_soften": 0.36,
        "beams": [
            (422, 144, 312, 246, 34, 72, 0.92),
            (144, 150, 204, 232, 14, 34, 0.64),
            (214, 120, 266, 202, 14, 34, 0.64),
        ],
    },
    {
        "key": "interior_harbor_ocean",
        "realm": "ocean",
        "label": "Harbor Ocean — 洋流贸易总署",
        "n_colors": 134,
        "sat_boost": 1.05,
        "bayer_amp": 1.90,
        "beam_amp": 0.46,
        "ink_soften": 0.32,
        "beams": [
            (424, 122, 272, 248, 44, 92, 0.90),
            (448, 150, 336, 270, 34, 72, 0.72),
        ],
    },
    {
        "key": "interior_hall_land",
        "realm": "land",
        "label": "Hall Land — 议事火塘与奇观施工大殿",
        "n_colors": 136,
        "sat_boost": 1.06,
        "bayer_amp": 1.80,
        "beam_amp": 0.38,
        "ink_soften": 0.30,
        "beams": [
            (252, 54, 276, 152, 12, 30, 0.65),
            (320, 48, 320, 148, 13, 32, 0.72),
            (388, 56, 356, 162, 13, 36, 0.82),
            (448, 76, 396, 188, 14, 38, 0.86),
            (494, 108, 440, 214, 13, 34, 0.76),
        ],
    },
    {
        "key": "interior_hall_ocean",
        "realm": "ocean",
        "label": "Hall Ocean — 潮汐圣殿议厅",
        "n_colors": 136,
        "sat_boost": 1.05,
        "bayer_amp": 1.90,
        "beam_amp": 0.36,
        "ink_soften": 0.30,
        "beams": [
            (194, 82, 232, 178, 13, 34, 0.62),
            (252, 58, 278, 158, 14, 36, 0.68),
            (320, 52, 320, 156, 15, 38, 0.74),
            (388, 60, 358, 166, 15, 38, 0.78),
            (448, 80, 400, 190, 15, 40, 0.76),
            (496, 110, 444, 212, 13, 34, 0.64),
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


def detect_exterior_void(rgb_640: np.ndarray, tol: int = 14) -> np.ndarray:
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

    dist = np.linalg.norm(arr - bg_med[None, None, :], axis=-1)
    darker_shadow = (
        (arr[:, :, 0] <= bg_med[0] + 2.5)
        & (arr[:, :, 1] <= bg_med[1] + 2.5)
        & (arr[:, :, 2] <= bg_med[2] + 2.5)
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

    # Remove any detached 1-2px floating shadow wisps outside the single main room silhouette
    solid = (~void).astype(np.uint8)
    k_cross = np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], np.uint8)
    solid_open = cv2.morphologyEx(solid, cv2.MORPH_OPEN, k_cross)
    num_s, s_lbl, stats, _ = cv2.connectedComponentsWithStats(solid_open, connectivity=8)
    if num_s > 1:
        largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        main_room = (s_lbl == largest).astype(np.uint8)
        near_main = cv2.dilate(main_room, np.ones((3, 3), np.uint8), iterations=1) > 0
        solid_clean = (main_room > 0) | ((solid > 0) & near_main)
        void = ~solid_clean

    # Re-ensure void is strictly border-connected
    _, labels2 = cv2.connectedComponents(void.astype(np.uint8), connectivity=4)
    b2 = (
        set(np.unique(labels2[0, :]))
        | set(np.unique(labels2[-1, :]))
        | set(np.unique(labels2[:, 0]))
        | set(np.unique(labels2[:, -1]))
    )
    b2.discard(0)
    return np.isin(labels2, list(b2))


def soften_interior_comic_ink(
    rgb_u8: np.ndarray, void_mask: np.ndarray, realm: str, strength: float = 0.34
) -> np.ndarray:
    """Gently lift narrow pitch-black 1-2px comic ink strokes into painterly AoE2:DE warm umber
    (Land) or deep oceanic slate (Ocean) mortar & crevices without flattening broad shadows."""
    interior = ~void_mask
    rgb_f = rgb_u8.astype(np.float32)
    gray = cv2.cvtColor(rgb_u8, cv2.COLOR_RGB2GRAY).astype(np.float32)

    # Morphological closing bridges 1-2px dark lines while preserving broad dark shadow areas
    k3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    closed_rgb = cv2.morphologyEx(rgb_u8, cv2.MORPH_CLOSE, k3).astype(np.float32)
    closed_gray = cv2.cvtColor(closed_rgb.astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)

    bhat = np.clip(closed_gray - gray, 0.0, 255.0)
    if realm == "land":
        dark_w = np.clip((74.0 - gray) / 52.0, 0.0, 1.0)
        tint_floor = np.array([50.0, 38.0, 28.0], dtype=np.float32)
        crevice_scale = 0.56
    else:
        dark_w = np.clip((56.0 - gray) / 40.0, 0.0, 1.0)
        tint_floor = np.array([15.0, 34.0, 48.0], dtype=np.float32)
        crevice_scale = 0.54

    thin_w = np.clip((bhat - 12.0) / 40.0, 0.0, 1.0)
    w = (dark_w * thin_w * float(strength) * interior.astype(np.float32))[:, :, None]

    crevice_rgb = np.maximum(closed_rgb * crevice_scale, tint_floor[None, None, :])
    out = rgb_f * (1.0 - w) + crevice_rgb * w

    # Also gently lift any dark 1px outer silhouette rim pixels baked into the HD master
    solid_u8 = interior.astype(np.uint8)
    er1 = cv2.erode(solid_u8, np.ones((3, 3), np.uint8), iterations=1)
    outer_rim = interior & (er1 == 0)
    if np.any(outer_rim):
        rim_dark = np.clip((62.0 - gray) / 42.0, 0.0, 1.0) * outer_rim.astype(np.float32)
        rim_w = (rim_dark * 0.42)[:, :, None]
        rim_target = np.maximum(closed_rgb * 0.64, tint_floor[None, None, :])
        out = out * (1.0 - rim_w) + rim_target * rim_w

    return np.clip(np.round(out), 0, 255).astype(np.uint8)


def apply_micro_crispness(rgb_u8: np.ndarray, void_mask: np.ndarray, amount: float = 0.24) -> np.ndarray:
    """Subtle highlight-biased luminance micro-sharpening matching Option A AoE2:DE crispness
    (never accentuates dark ink lines or creates black edge halos)."""
    interior = (~void_mask).astype(np.float32)
    bgr = cv2.cvtColor(rgb_u8, cv2.COLOR_RGB2BGR)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    lum = lab[:, :, 0]
    blur = cv2.GaussianBlur(lum, (0, 0), sigmaX=0.85, sigmaY=0.85)
    detail = lum - blur
    # Weight sunlit highlights slightly more than dark dips to avoid creating dark outlines
    pos = np.maximum(detail, 0.0) * (amount * 1.15)
    neg = np.minimum(detail, 0.0) * (amount * 0.60)
    lab[:, :, 0] = np.clip(lum + (pos + neg) * interior, 0.0, 255.0)
    out_bgr = cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2BGR)
    return cv2.cvtColor(out_bgr, cv2.COLOR_BGR2RGB)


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
        long_mask = np.clip(u / 0.14, 0.0, 1.0) * np.clip((1.0 - u) / 0.50, 0.0, 1.0)
        lat_mask = np.clip(1.0 - (perp / np.maximum(half_w, 1.0)) ** 1.65, 0.0, 1.0)
        cone = long_mask * lat_mask * float(strength)
        field = np.maximum(field, cone)

    return np.clip(field, 0.0, 1.0)


def apply_soft_light_shafts(
    rgb_u8: np.ndarray,
    void_mask: np.ndarray,
    realm: str,
    beams,
    beam_amp: float,
) -> np.ndarray:
    """Add smooth, painterly sunlit (Land) or bioluminescent-cyan (Ocean) diagonal window shafts
    without coarse Bayer checkerboard artifacts."""
    h, w, _ = rgb_u8.shape
    interior = (~void_mask).astype(np.float32)

    beam = build_diagonal_beam_field(beams, h, w) * interior * float(beam_amp)
    beam = cv2.GaussianBlur(beam, (0, 0), sigmaX=1.2, sigmaY=1.2) * interior

    gray = cv2.cvtColor(rgb_u8, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    crevice_protect = np.clip((gray - 0.14) / 0.24, 0.0, 1.0)
    shaft = (beam * crevice_protect)[:, :, None]

    rgb = rgb_u8.astype(np.float32)
    if realm == "land":
        tint = np.array([255.0, 232.0, 168.0], dtype=np.float32)
        alpha = shaft * 0.14
        rgb = rgb * (1.0 - alpha) + tint[None, None, :] * alpha + shaft * np.array([6.5, 4.8, 1.4])
    else:
        tint = np.array([108.0, 238.0, 250.0], dtype=np.float32)
        alpha = shaft * 0.14
        rgb = rgb * (1.0 - alpha) + tint[None, None, :] * alpha + shaft * np.array([1.2, 7.5, 9.5])

    return np.clip(np.round(rgb), 0, 255).astype(np.uint8)


def enforce_ocean_purity(rgb_u8: np.ndarray, void_mask: np.ndarray) -> np.ndarray:
    """Guarantee strict 0.00% warm/orange/red leakage on all 4 Ocean rooms while keeping
    cool aquatic cyan, teal, abyssal slate, pearl, and weathered bronze-pewter natural."""
    hsv = cv2.cvtColor(rgb_u8, cv2.COLOR_RGB2HSV).astype(np.float32)
    interior = ~void_mask
    warm_hue = (hsv[:, :, 0] <= 24.0) | (hsv[:, :, 0] >= 163.0)
    vivid_warm = warm_hue & (hsv[:, :, 1] >= 78.0) & (hsv[:, :, 2] >= 72.0) & interior
    if np.any(vivid_warm):
        # Gently desaturate & cool any warm outlier pixel to muted oceanic pewter-teal
        hsv[:, :, 0] = np.where(vivid_warm, 94.0, hsv[:, :, 0])
        hsv[:, :, 1] = np.where(vivid_warm, hsv[:, :, 1] * 0.30, hsv[:, :, 1])
    return cv2.cvtColor(np.clip(hsv, 0, 255).astype(np.uint8), cv2.COLOR_HSV2RGB)


def quantize_interior_option_a(
    rgb_u8: np.ndarray,
    void_mask: np.ndarray,
    n_colors: int,
    bayer_amp: float,
) -> np.ndarray:
    """Option A subtle micro-pixel grain + rich 132-136 color chroma-weighted LAB k-means
    strictly on interior pixels (smooth warm limestone, brass, crimson, cedar, cyan lighting)."""
    h, w, _ = rgb_u8.shape
    interior = ~void_mask
    bgr = cv2.cvtColor(rgb_u8, cv2.COLOR_RGB2BGR)
    gray = cv2.cvtColor(rgb_u8, cv2.COLOR_RGB2GRAY).astype(np.float32)

    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    edge_mag = np.sqrt(gx * gx + gy * gy)
    edge_norm = np.clip(edge_mag / 54.0, 0.0, 1.0)

    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)

    # Very subtle 4x4 ordered micro-dither in LAB lightness (prevents gradient banding & adds Option A grain)
    bayer = np.tile(BAYER_4X4, (h // 4 + 1, w // 4 + 1))[:h, :w]
    dither_w = np.clip(1.0 - edge_norm * 0.72, 0.16, 1.0) * interior.astype(np.float32)
    lab[:, :, 0] = np.clip(lab[:, :, 0] + bayer * float(bayer_amp) * dither_w, 0.0, 255.0)

    int_lab = lab[interior]
    int_edge = edge_norm[interior]

    # Weight vivid chroma accents (crimson tapestries, cloth bolts, copper, cyan pools) + fine detail
    chroma = np.hypot(int_lab[:, 1] - 128.0, int_lab[:, 2] - 128.0)
    w_edge = (int_edge * 2.2 + 1.0).astype(np.int32)
    w_chroma = np.clip(((chroma - 16.0) / 7.5).astype(np.int32), 0, 5)
    repeats = np.clip(w_edge + w_chroma, 1, 7)

    samples = np.repeat(int_lab, repeats, axis=0)
    max_samples = 96000
    if len(samples) > max_samples:
        idx = np.linspace(0, len(samples) - 1, max_samples, dtype=np.int64)
        samples = samples[idx]

    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 42, 0.35)
    _, _, centers = cv2.kmeans(samples, n_colors, None, criteria, 4, cv2.KMEANS_PP_CENTERS)

    flat_lab = lab.reshape(-1, 3)
    nearest = np.zeros(flat_lab.shape[0], dtype=np.int32)
    chunk = 32768
    for i in range(0, flat_lab.shape[0], chunk):
        sub = flat_lab[i : i + chunk, None, :]
        dists = np.sum((sub - centers[None, :, :]) ** 2, axis=-1)
        nearest[i : i + chunk] = np.argmin(dists, axis=-1)

    lbl_map = nearest.reshape(h, w)
    quant_lab = centers[lbl_map].clip(0, 255).astype(np.uint8)
    quant_bgr = cv2.cvtColor(quant_lab, cv2.COLOR_LAB2BGR)
    return cv2.cvtColor(quant_bgr, cv2.COLOR_BGR2RGB)


def make_soft_ao_ambient_void(realm: str, void_mask: np.ndarray) -> np.ndarray:
    """Render a smooth dark ambient surround vignette with a soft ambient-occlusion cutaway
    shadow grounding the room — ZERO harsh black Sel-Out marker outline!"""
    h, w = void_mask.shape
    solid_f = (~void_mask).astype(np.float32)

    # Outer vignette distance & radial falloff
    dist = cv2.distanceTransform(void_mask.astype(np.uint8), cv2.DIST_L2, 5)
    t_dist = np.clip(dist / 108.0, 0.0, 1.0)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    rad = np.sqrt(((xx - w * 0.5) / (w * 0.54)) ** 2 + ((yy - h * 0.5) / (h * 0.56)) ** 2)
    t_vig = np.clip(t_dist * 0.68 + np.clip((rad - 0.52) / 0.72, 0.0, 1.0) * 0.42, 0.0, 1.0)

    # Soft directional ambient-occlusion drop shadow (strongest beneath the cutaway slab, whisper-soft on top)
    shifted = np.zeros_like(solid_f)
    shifted[3:, 1:] = solid_f[:-3, :-1]
    ao_drop = cv2.GaussianBlur(shifted, (0, 0), sigmaX=4.5, sigmaY=4.0)
    ao_hug = cv2.GaussianBlur(solid_f, (0, 0), sigmaX=2.2, sigmaY=2.2)
    ao = np.clip(ao_drop * 0.62 + ao_hug * 0.30, 0.0, 1.0)

    # Combined darkness parameter in [0, 1]: 0 = softly lit mid-dark surround, 1 = deep corner / soft AO
    t_total = np.clip(t_vig * 0.86 + ao * 0.48, 0.0, 1.0)

    # 8 smooth curated surround/AO ramp tones (keeps total image palette cleanly <= 144 colors!)
    if realm == "land":
        c_hi = np.array([36.0, 28.0, 22.0], dtype=np.float32)
        c_lo = np.array([15.0, 11.0, 8.0], dtype=np.float32)
    else:
        c_hi = np.array([12.0, 33.0, 45.0], dtype=np.float32)
        c_lo = np.array([4.0, 13.0, 21.0], dtype=np.float32)

    n_tones = 8
    ramp = np.array(
        [np.round(c_hi * (1.0 - i / (n_tones - 1)) + c_lo * (i / (n_tones - 1))) for i in range(n_tones)],
        dtype=np.uint8,
    )

    bayer = np.tile(BAYER_4X4, (h // 4 + 1, w // 4 + 1))[:h, :w]
    n_steps = n_tones - 1
    scaled = np.clip(t_total * n_steps + bayer * 0.42, 0.0, n_steps)
    idx = np.rint(scaled).astype(np.int32)
    return ramp[idx]


def audit_ocean_purity(rgb: np.ndarray, void_mask: np.ndarray) -> float:
    """Return fraction of interior pixels with warm orange/red/fire hues (must be 0.00% for Ocean)."""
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

    # 1. Direct crisp Lanczos 640x360 resampling (preserves 1:1 furniture coordinates & smooth masonry)
    rgb_sm = np.array(
        Image.fromarray(cropped, "RGB").resize((TARGET_W, TARGET_H), Image.Resampling.LANCZOS)
    )

    # 2. Cleanly segment exterior cutaway ambient void without eating shadowed wall recesses
    void_mask = detect_exterior_void(rgb_sm, tol=14)

    # 3. Gently soften thin pitch-black comic ink lines into AoE2:DE warm umber / oceanic slate crevices
    rgb_soft = soften_interior_comic_ink(
        rgb_sm, void_mask, realm=realm, strength=spec.get("ink_soften", 0.34)
    )

    # 4. Subtle highlight-biased micro-crispness (preserves carved stonework, Wonders, brass scales)
    rgb_crisp = apply_micro_crispness(rgb_soft, void_mask, amount=0.24)

    # 5. Smooth sunlit warm-gold / bioluminescent-cyan diagonal window/porthole light shafts
    rgb_lit = apply_soft_light_shafts(
        rgb_crisp,
        void_mask,
        realm=realm,
        beams=spec["beams"],
        beam_amp=spec["beam_amp"],
    )

    # 6. Subtle AoE2:DE color richness boost inside the room
    hsv = cv2.cvtColor(rgb_lit, cv2.COLOR_RGB2HSV).astype(np.float32)
    interior = ~void_mask
    hsv[:, :, 1] = np.where(interior, np.clip(hsv[:, :, 1] * spec["sat_boost"], 0, 255), hsv[:, :, 1])
    rgb_rich = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB)

    # 7. Strict 0.00% warm/orange purity guard for all 4 Ocean rooms
    if realm == "ocean":
        rgb_rich = enforce_ocean_purity(rgb_rich, void_mask)

    # 8. Option A subtle micro-pixel grain + rich 132-136 color interior-only chroma-weighted LAB quantization
    rgb_interior = quantize_interior_option_a(
        rgb_rich,
        void_mask,
        n_colors=spec["n_colors"],
        bayer_amp=spec["bayer_amp"],
    )

    # Post-quantization ocean purity check (guarantees 0.00% even after k-means centroid rounding)
    if realm == "ocean":
        rgb_interior = enforce_ocean_purity(rgb_interior, void_mask)

    # 9. Composite with smooth ambient surround vignette + soft ambient-occlusion cutaway edge
    rgb_void = make_soft_ao_ambient_void(realm, void_mask)
    final_rgb = np.where(void_mask[..., None], rgb_void, rgb_interior)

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
        "Starfire Wave A4 — 8 Option A AoE2:DE 640x360 Isometric Cutaway Interiors (140-144 Colors · Zero Harsh Outlines)",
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
    parser = argparse.ArgumentParser(description="Build 8 Starfire 640x360 Option A AoE2:DE isometric interiors.")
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

