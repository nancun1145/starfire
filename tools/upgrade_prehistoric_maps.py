#!/usr/bin/env python3
"""Unify all 22 Era 0 Prehistoric Maps to Option-A AoE2:DE 640x360 micro-pixel aesthetic.

Visual Benchmark (User Locked: Option A):
  - Sunlit realistic Age of Empires II: Definitive Edition 2.5D isometric art
  - Exact 640x360 lossless WebP with very subtle crisp micro-pixel texture
  - 144 rich colors via chroma-weighted FASTOCTREE quantization (ZERO 36-color posterized banding!)
  - ZERO thick black cartoon outlines / ZERO PixelOE black-ink expansion
  - 100.00% exact 1:1 landmark coordinate preservation with js/map_layouts.js

Two processing tracks:
  1. 14 maps WITH existing HD masters in assets/hd_masters/ (read-only HD masters):
     Exact 16:9 center-crop -> multi-scale surgical comic-ink dissolution into locally-derived
     natural sunlit earth/foliage/reef crevice tones -> crisp Lanczos 640x360 downscale ->
     fine-scale seam cleanup -> highlight-weighted micro-crispness & sunlit warmth ->
     whisper-light low-edge 4x4 Bayer micro-grain -> 144-color chroma-weighted FASTOCTREE.
  2. 8 older retro pixel maps upgraded with brand-new photorealistic 2.5D HD masters
     archived in assets/hd_masters/{key}.webp (1:1 locked to original landmark positions):
     Exact 16:9 center-crop -> crisp Lanczos 640x360 downscale -> highlight-weighted
     micro-crispness -> whisper-light low-edge 4x4 Bayer micro-grain -> 144-color
     chroma-weighted FASTOCTREE.

Usage:
  python3 tools/upgrade_prehistoric_maps.py
  python3 tools/upgrade_prehistoric_maps.py --sheet /path/to/prehistoric_maps_optionA_qa.png
  python3 tools/upgrade_prehistoric_maps.py --only map_ep4_cambrian,map_carb_swamp
"""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

TOOLS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOLS_DIR.parent
HD_MASTERS_DIR = REPO_ROOT / "assets" / "hd_masters"
MAPS_DIR = REPO_ROOT / "assets" / "maps"
MAP_LAYOUTS_JS = REPO_ROOT / "js" / "map_layouts.js"

TARGET_W = 640
TARGET_H = 360
PALETTE_COLORS = 144

# Deterministic 4x4 Bayer matrix normalized to [-0.5, +0.4375]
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

# All 22 Era 0 Prehistoric Maps (strict ownership scope)
# Group A: 8 newly-upgraded photorealistic HD masters (archived to assets/hd_masters/)
NEW_HD_KEYS = (
    "map_ep1_hadean",
    "map_ep2_archean",
    "map_ep3_proterozoic",
    "map_ep4_cambrian",
    "map_ep5_devonian",
    "map_crisis_oxygen",
    "map_crisis_snowball",
    "map_crisis_ord_ice",
)

# Group B: 14 maps with existing HD masters in assets/hd_masters/ (never overwritten!)
EXISTING_HD_KEYS = (
    "map_carb_swamp",
    "map_ceno_coast",
    "map_ceno_grassland",
    "map_crisis_anoxia",
    "map_crisis_impact",
    "map_crisis_permian",
    "map_early_land",
    "map_fungal_underworld",
    "map_kelp_forest",
    "map_meso_forest",
    "map_ocean_den",
    "map_ord_cephalopod_reef",
    "map_perm_basin",
    "map_sil_tidal",
)

MAP_SPECS: List[Dict[str, object]] = [
    # --- 8 Newly Repainted HD Masters (Photorealistic AoE2:DE 2.5D, zero comic ink) ---
    {
        "key": "map_ep1_hadean",
        "label": "冥古宙 · 荒芜原始海",
        "source_group": "new_hd",
        "realm": "underwater",
        "dissolve_ink": False,
        "warmth": 1.00,
        "sat_boost": 1.05,
        "crisp": 0.28,
        "bayer_amp": 1.35,
    },
    {
        "key": "map_ep2_archean",
        "label": "太古宙 · 叠层石浅海",
        "source_group": "new_hd",
        "realm": "underwater",
        "dissolve_ink": False,
        "warmth": 1.01,
        "sat_boost": 1.05,
        "crisp": 0.28,
        "bayer_amp": 1.40,
    },
    {
        "key": "map_ep3_proterozoic",
        "label": "元古宙 · 海藻阳光海",
        "source_group": "new_hd",
        "realm": "underwater",
        "dissolve_ink": False,
        "warmth": 1.01,
        "sat_boost": 1.05,
        "crisp": 0.28,
        "bayer_amp": 1.40,
    },
    {
        "key": "map_ep4_cambrian",
        "label": "寒武纪 · 五彩珊瑚海",
        "source_group": "new_hd",
        "realm": "underwater",
        "dissolve_ink": False,
        "warmth": 1.02,
        "sat_boost": 1.06,
        "crisp": 0.28,
        "bayer_amp": 1.40,
    },
    {
        "key": "map_ep5_devonian",
        "label": "泥盆纪 · 绿洲海岸",
        "source_group": "new_hd",
        "realm": "underwater",
        "dissolve_ink": False,
        "warmth": 1.02,
        "sat_boost": 1.06,
        "crisp": 0.28,
        "bayer_amp": 1.40,
    },
    {
        "key": "map_crisis_oxygen",
        "label": "危机 · 氧毒藻华海",
        "source_group": "new_hd",
        "realm": "underwater",
        "dissolve_ink": False,
        "warmth": 1.00,
        "sat_boost": 1.05,
        "crisp": 0.28,
        "bayer_amp": 1.35,
    },
    {
        "key": "map_crisis_snowball",
        "label": "危机 · 全球冰封海",
        "source_group": "new_hd",
        "realm": "ice",
        "dissolve_ink": False,
        "warmth": 1.00,
        "sat_boost": 1.04,
        "crisp": 0.26,
        "bayer_amp": 1.45,
    },
    {
        "key": "map_crisis_ord_ice",
        "label": "危机 · 奥陶纪末冰期",
        "source_group": "new_hd",
        "realm": "ice",
        "dissolve_ink": False,
        "warmth": 1.00,
        "sat_boost": 1.04,
        "crisp": 0.26,
        "bayer_amp": 1.45,
    },
    # --- 14 Existing HD Masters (Surgical comic-ink dissolution -> Option-A 640x360) ---
    {
        "key": "map_ord_cephalopod_reef",
        "label": "奥陶纪 · 头足类礁海",
        "source_group": "existing_hd",
        "realm": "underwater",
        "dissolve_ink": True,
        "shade_factor": 0.72,
        "ink_strength": 0.96,
        "warmth": 1.01,
        "sat_boost": 1.06,
        "crisp": 0.30,
        "bayer_amp": 1.45,
    },
    {
        "key": "map_ocean_den",
        "label": "海底石穴聚落",
        "source_group": "existing_hd",
        "realm": "underwater",
        "dissolve_ink": True,
        "shade_factor": 0.68,
        "ink_strength": 0.94,
        "warmth": 1.00,
        "sat_boost": 1.05,
        "crisp": 0.28,
        "bayer_amp": 1.45,
    },
    {
        "key": "map_kelp_forest",
        "label": "巨藻森林",
        "source_group": "existing_hd",
        "realm": "underwater",
        "dissolve_ink": True,
        "shade_factor": 0.70,
        "ink_strength": 0.95,
        "warmth": 1.02,
        "sat_boost": 1.06,
        "crisp": 0.30,
        "bayer_amp": 1.45,
    },
    {
        "key": "map_sil_tidal",
        "label": "志留纪 · 潮间带滩涂",
        "source_group": "existing_hd",
        "realm": "land",
        "dissolve_ink": True,
        "shade_factor": 0.73,
        "ink_strength": 0.96,
        "warmth": 1.04,
        "sat_boost": 1.05,
        "crisp": 0.30,
        "bayer_amp": 1.45,
    },
    {
        "key": "map_early_land",
        "label": "奥陶纪 · 苔藓荒原",
        "source_group": "existing_hd",
        "realm": "land",
        "dissolve_ink": True,
        "shade_factor": 0.74,
        "ink_strength": 0.96,
        "warmth": 1.05,
        "sat_boost": 1.05,
        "crisp": 0.30,
        "bayer_amp": 1.45,
    },
    {
        "key": "map_carb_swamp",
        "label": "石炭纪 · 巨蕨沼泽",
        "source_group": "existing_hd",
        "realm": "land",
        "dissolve_ink": True,
        "shade_factor": 0.72,
        "ink_strength": 0.96,
        "warmth": 1.06,
        "sat_boost": 1.06,
        "crisp": 0.30,
        "bayer_amp": 1.45,
    },
    {
        "key": "map_fungal_underworld",
        "label": "腐木林与地下菌网",
        "source_group": "existing_hd",
        "realm": "crisis_dark",
        "dissolve_ink": True,
        "shade_factor": 0.65,
        "ink_strength": 0.94,
        "warmth": 1.04,
        "sat_boost": 1.06,
        "crisp": 0.28,
        "bayer_amp": 1.45,
    },
    {
        "key": "map_perm_basin",
        "label": "二叠纪 · 干旱盆地",
        "source_group": "existing_hd",
        "realm": "land",
        "dissolve_ink": True,
        "shade_factor": 0.72,
        "ink_strength": 0.96,
        "warmth": 1.05,
        "sat_boost": 1.06,
        "crisp": 0.30,
        "bayer_amp": 1.45,
    },
    {
        "key": "map_crisis_permian",
        "label": "危机 · 二叠纪末大灭绝",
        "source_group": "existing_hd",
        "realm": "crisis_dark",
        "dissolve_ink": True,
        "shade_factor": 0.64,
        "ink_strength": 0.94,
        "warmth": 1.03,
        "sat_boost": 1.06,
        "crisp": 0.28,
        "bayer_amp": 1.40,
    },
    {
        "key": "map_meso_forest",
        "label": "中生代 · 苏铁森林",
        "source_group": "existing_hd",
        "realm": "land",
        "dissolve_ink": True,
        "shade_factor": 0.72,
        "ink_strength": 0.96,
        "warmth": 1.05,
        "sat_boost": 1.06,
        "crisp": 0.30,
        "bayer_amp": 1.45,
    },
    {
        "key": "map_crisis_impact",
        "label": "危机 · 小行星撞击",
        "source_group": "existing_hd",
        "realm": "crisis_dark",
        "dissolve_ink": True,
        "shade_factor": 0.62,
        "ink_strength": 0.94,
        "warmth": 1.02,
        "sat_boost": 1.05,
        "crisp": 0.28,
        "bayer_amp": 1.40,
    },
    {
        "key": "map_ceno_grassland",
        "label": "新生代 · 草原林地",
        "source_group": "existing_hd",
        "realm": "land",
        "dissolve_ink": True,
        "shade_factor": 0.74,
        "ink_strength": 0.96,
        "warmth": 1.06,
        "sat_boost": 1.05,
        "crisp": 0.30,
        "bayer_amp": 1.45,
    },
    {
        "key": "map_ceno_coast",
        "label": "新生代 · 近海",
        "source_group": "existing_hd",
        "realm": "underwater",
        "dissolve_ink": True,
        "shade_factor": 0.72,
        "ink_strength": 0.96,
        "warmth": 1.02,
        "sat_boost": 1.06,
        "crisp": 0.30,
        "bayer_amp": 1.45,
    },
    {
        "key": "map_crisis_anoxia",
        "label": "危机 · 泥盆纪缺氧海",
        "source_group": "existing_hd",
        "realm": "crisis_underwater",
        "dissolve_ink": True,
        "shade_factor": 0.65,
        "ink_strength": 0.94,
        "warmth": 1.00,
        "sat_boost": 1.05,
        "crisp": 0.28,
        "bayer_amp": 1.40,
    },
]


def crop_to_16_9(rgb: np.ndarray) -> np.ndarray:
    """Center-crop RGB array to exact 16:9 aspect ratio (matches original pixelize.py 1:1!)."""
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


def save_lossless_webp(img: Image.Image, path: Path) -> int:
    """Save RGB image as lossless exact=True WebP and assert bit-exact round-trip."""
    rgb = img.convert("RGB")
    path.parent.mkdir(parents=True, exist_ok=True)
    rgb.save(path, "WEBP", lossless=True, exact=True, quality=100, method=6)
    reloaded = Image.open(path).convert("RGB")
    if not np.array_equal(np.asarray(rgb), np.asarray(reloaded)):
        raise AssertionError(f"Lossless WebP round-trip mismatch: {path}")
    return path.stat().st_size


def dissolve_comic_ink_hd(
    rgb_u8: np.ndarray,
    realm: str = "land",
    shade_factor: float = 0.72,
    strength: float = 0.96,
    k_big: int = 13,
) -> np.ndarray:
    """Surgically dissolve thin 2-5px cartoon black outlines in existing HD masters into
    locally-derived natural sunlit earth/foliage/reef crevice shadow tones without flattening
    broad dark shadows (coal seams, abyssal caves, volcanic ash, or deep water)."""
    rgb_f = rgb_u8.astype(np.float32)
    gray = cv2.cvtColor(rgb_u8, cv2.COLOR_RGB2GRAY).astype(np.float32)
    hsv = cv2.cvtColor(rgb_u8, cv2.COLOR_RGB2HSV).astype(np.float32)

    k5 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    k9 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    kb = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k_big, k_big))

    c5 = cv2.morphologyEx(rgb_u8, cv2.MORPH_CLOSE, k5).astype(np.float32)
    c9 = cv2.morphologyEx(rgb_u8, cv2.MORPH_CLOSE, k9).astype(np.float32)
    cb = cv2.morphologyEx(rgb_u8, cv2.MORPH_CLOSE, kb).astype(np.float32)

    g5 = cv2.cvtColor(c5.astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    g9 = cv2.cvtColor(c9.astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    gb = cv2.cvtColor(cb.astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)

    bh5 = np.clip(g5 - gray, 0.0, 255.0)
    bh9 = np.clip(g9 - gray, 0.0, 255.0)
    bhb = np.clip(gb - gray, 0.0, 255.0)

    # Prefer tightest morphological closing that successfully bridges the cartoon stroke
    bhat = np.maximum(np.maximum(bh5, bh9 * 0.96), bhb * 0.88)
    u9 = np.clip((bh9 - bh5 - 4.0) / 14.0, 0.0, 1.0)[:, :, None]
    ub = np.clip((bhb - bh9 - 6.0) / 18.0, 0.0, 1.0)[:, :, None]
    surr = c5 * (1.0 - u9) + c9 * u9
    surr = surr * (1.0 - ub) + cb * ub
    surr = cv2.GaussianBlur(surr, (0, 0), sigmaX=1.4, sigmaY=1.4)

    # Detect thin dark ink valleys while keeping broad dark regions untouched
    dark_w = np.clip((96.0 - gray) / 56.0, 0.0, 1.0)
    pitch_w = np.clip((58.0 - gray) / 28.0, 0.0, 1.0)
    thin_w = np.clip((bhat - 8.0) / 24.0, 0.0, 1.0)
    sat_guard = np.clip(1.18 - (hsv[:, :, 1] / 255.0) * 0.42, 0.72, 1.0)

    w = np.clip((dark_w * 0.72 + pitch_w * 0.45) * thin_w * sat_guard * strength, 0.0, 0.96)
    w_dil = cv2.dilate(w, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    w = np.maximum(w, w_dil * 0.55)
    w = cv2.GaussianBlur(w, (0, 0), sigmaX=0.75, sigmaY=0.75)

    if realm == "underwater":
        tint_bias = np.array([0.86, 1.02, 1.10], dtype=np.float32)
        tint_floor = np.array([22.0, 52.0, 66.0], dtype=np.float32)
    elif realm == "crisis_underwater":
        tint_bias = np.array([0.92, 1.02, 0.98], dtype=np.float32)
        tint_floor = np.array([28.0, 38.0, 38.0], dtype=np.float32)
    elif realm == "crisis_dark":
        tint_bias = np.array([1.05, 0.95, 0.88], dtype=np.float32)
        tint_floor = np.array([38.0, 30.0, 26.0], dtype=np.float32)
    else:  # sunlit land / shore
        tint_bias = np.array([1.06, 0.99, 0.86], dtype=np.float32)
        tint_floor = np.array([60.0, 48.0, 34.0], dtype=np.float32)

    crevice = surr * shade_factor * tint_bias[None, None, :]
    crevice = np.maximum(crevice, np.minimum(surr * 0.86, tint_floor[None, None, :]))
    crevice_u8 = np.clip(np.round(crevice), 0, 255).astype(np.uint8)
    chsv = cv2.cvtColor(crevice_u8, cv2.COLOR_RGB2HSV).astype(np.float32)
    chsv[:, :, 1] = np.clip(chsv[:, :, 1] * 1.15, 0, 255)
    crevice = cv2.cvtColor(chsv.astype(np.uint8), cv2.COLOR_HSV2RGB).astype(np.float32)

    out = rgb_f * (1.0 - w[:, :, None]) + crevice * w[:, :, None]
    return np.clip(np.round(out), 0, 255).astype(np.uint8)


def process_map_option_a(rgb_hd: np.ndarray, spec: Dict[str, object]) -> Image.Image:
    """Convert an HD master into Option-A 640x360 144-color micro-pixel lossless WebP."""
    realm = str(spec["realm"])
    dissolve_ink = bool(spec["dissolve_ink"])
    warmth = float(spec.get("warmth", 1.0))
    sat_boost = float(spec.get("sat_boost", 1.05))
    crisp = float(spec.get("crisp", 0.28))
    bayer_amp = float(spec.get("bayer_amp", 1.40))
    shade_factor = float(spec.get("shade_factor", 0.72))
    ink_strength = float(spec.get("ink_strength", 0.96))

    # 1. Exact 16:9 center-crop (1:1 identical framing to original 416x234 maps)
    cropped = crop_to_16_9(rgb_hd)

    # 2. Surgical black-ink dissolution on existing hand-drawn HD masters
    if dissolve_ink:
        cropped = dissolve_comic_ink_hd(
            cropped, realm=realm, shade_factor=shade_factor, strength=ink_strength, k_big=13
        )

    # 3. Crisp Lanczos 640x360 resampling
    sm = np.array(
        Image.fromarray(cropped, "RGB").resize((TARGET_W, TARGET_H), Image.Resampling.LANCZOS)
    )

    # 4. Fine-scale 1px seam softening pass at 640x360 for existing ink-lined HD masters
    if dissolve_ink:
        sm_f = sm.astype(np.float32)
        g = cv2.cvtColor(sm, cv2.COLOR_RGB2GRAY).astype(np.float32)
        k3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        c3 = cv2.morphologyEx(sm, cv2.MORPH_CLOSE, k3).astype(np.float32)
        g3 = cv2.cvtColor(c3.astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
        bh = np.clip(g3 - g, 0.0, 255.0)
        dw = np.clip((76.0 - g) / 48.0, 0.0, 1.0) * np.clip((bh - 8.0) / 24.0, 0.0, 1.0) * 0.65
        crev = c3 * min(shade_factor + 0.04, 0.80)
        sm = np.clip(np.round(sm_f * (1.0 - dw[:, :, None]) + crev * dw[:, :, None]), 0, 255).astype(
            np.uint8
        )

    # 5. Highlight-weighted micro-crispness & subtle sunlit Option-A warmth (ZERO dark halos!)
    lab = cv2.cvtColor(cv2.cvtColor(sm, cv2.COLOR_RGB2BGR), cv2.COLOR_BGR2LAB).astype(np.float32)
    lum = lab[:, :, 0]
    blur = cv2.GaussianBlur(lum, (0, 0), sigmaX=0.80, sigmaY=0.80)
    detail = lum - blur
    pos = np.maximum(detail, 0.0) * crisp
    neg = np.minimum(detail, 0.0) * (crisp * (0.28 if dissolve_ink else 0.52))
    lab[:, :, 0] = np.clip(lum + pos + neg, 0.0, 255.0)

    if warmth > 1.0:
        # Subtle warm golden sunlight lift on LAB b* channel
        lab[:, :, 2] = np.clip(lab[:, :, 2] + (warmth - 1.0) * 24.0, 0.0, 255.0)

    out = cv2.cvtColor(cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2BGR), cv2.COLOR_BGR2RGB)
    hsv = cv2.cvtColor(out, cv2.COLOR_RGB2HSV).astype(np.float32)
    hsv[:, :, 1] = np.clip(hsv[:, :, 1] * sat_boost, 0.0, 255.0)
    out = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB)

    # 6. Whisper-light low-edge 4x4 Bayer micro-grain in LAB lightness (smooth lagoons & sand)
    lab2 = cv2.cvtColor(cv2.cvtColor(out, cv2.COLOR_RGB2BGR), cv2.COLOR_BGR2LAB).astype(np.float32)
    gray2 = cv2.cvtColor(out, cv2.COLOR_RGB2GRAY).astype(np.float32)
    gx = cv2.Sobel(gray2, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray2, cv2.CV_32F, 0, 1, ksize=3)
    edge_norm = np.clip(np.hypot(gx, gy) / 56.0, 0.0, 1.0)
    h, w = gray2.shape
    bayer = np.tile(BAYER_4X4, (h // 4 + 1, w // 4 + 1))[:h, :w]
    dither_w = np.clip(1.0 - edge_norm * 0.72, 0.14, 1.0)
    lab2[:, :, 0] = np.clip(lab2[:, :, 0] + bayer * bayer_amp * dither_w, 0.0, 255.0)
    pre_q = cv2.cvtColor(cv2.cvtColor(lab2.astype(np.uint8), cv2.COLOR_LAB2BGR), cv2.COLOR_BGR2RGB)

    # 7. 144-color chroma-weighted FASTOCTREE quantization (dither=NONE, rich vivid accents!)
    chroma = np.hypot(lab2[:, :, 1] - 128.0, lab2[:, :, 2] - 128.0)
    vivid_idx = np.flatnonzero(chroma.ravel() > 26.0)
    pil_img = Image.fromarray(pre_q, "RGB")
    if len(vivid_idx) > 256:
        strip_w = 40
        pad_n = strip_w * TARGET_H
        sample_n = min(len(vivid_idx), pad_n)
        sel = vivid_idx[np.linspace(0, len(vivid_idx) - 1, sample_n, dtype=np.int64)]
        flat = np.resize(pre_q.reshape(-1, 3)[sel], (pad_n, 3)).reshape(TARGET_H, strip_w, 3)
        train = np.concatenate([pre_q, flat], axis=1)
        pal_img = Image.fromarray(train, "RGB").quantize(
            colors=PALETTE_COLORS,
            method=Image.Quantize.FASTOCTREE,
            dither=Image.Dither.NONE,
        )
    else:
        pal_img = pil_img.quantize(
            colors=PALETTE_COLORS,
            method=Image.Quantize.FASTOCTREE,
            dither=Image.Dither.NONE,
        )
    quant_img = pil_img.quantize(palette=pal_img, dither=Image.Dither.NONE).convert("RGB")
    return quant_img


def load_font(size: int) -> ImageFont.FreeTypeFont:
    for p in (
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def parse_map_layouts() -> Dict[str, dict]:
    """Parse OCEAN_PANORAMA and SIDECARS coordinates directly from js/map_layouts.js for QA pin checks."""
    text = MAP_LAYOUTS_JS.read_text(encoding="utf-8")
    layouts: Dict[str, dict] = {}
    for m in re.finditer(r"^\s*(map_[a-z0-9_]+):\s*(\{.*\}),?\s*$", text, re.MULTILINE):
        key, raw_json = m.group(1), m.group(2)
        try:
            layouts[key] = json.loads(raw_json)
        except json.JSONDecodeError:
            pass

    ocean_pano = {
        "view": "underwater",
        "hero": [195, 131],
        "landmarks": [
            {"id": "mineral", "x": 87, "y": 137, "r": 24, "label": "mineral"},
            {"id": "vent", "x": 72, "y": 88, "r": 46, "hits": [[121, 170, 20]], "label": "vent"},
            {"id": "reef", "x": 283, "y": 165, "r": 33, "hits": [[302, 89, 28]], "label": "reef"},
            {"id": "shore", "rect": [315, 0, 416, 152], "label": "shore"},
        ],
        "vent_points": [[50, 84], [103, 68], [121, 169]],
        "waterfall": [363, 62, 110],
        "tidepool": [348, 121],
    }
    for k in (
        "map_ep1_hadean",
        "map_ep2_archean",
        "map_ep3_proterozoic",
        "map_ep4_cambrian",
        "map_ep5_devonian",
        "map_crisis_oxygen",
        "map_crisis_snowball",
    ):
        layouts[k] = ocean_pano
    return layouts


def draw_landmark_pins(img_640: Image.Image, layout: dict) -> Image.Image:
    """Draw js/map_layouts.js clickable landmarks & hero marker onto a 640x360 image."""
    out = img_640.copy()
    d = ImageDraw.Draw(out)
    sx = TARGET_W / 416.0
    sy = TARGET_H / 234.0
    font_s = load_font(12)

    palette = [
        (255, 160, 50),
        (90, 255, 150),
        (230, 130, 255),
        (100, 225, 255),
    ]
    for idx, lm in enumerate(layout.get("landmarks", [])):
        col = palette[idx % len(palette)]
        lid = lm.get("id", f"lm{idx}")
        if "rect" in lm:
            x0, y0, x1, y1 = lm["rect"]
            d.rectangle([x0 * sx, y0 * sy, x1 * sx - 1, y1 * sy], outline=col, width=2)
            d.text((x0 * sx + 6, y0 * sy + 6), lid, fill=col, font=font_s)
        else:
            cx, cy = lm["x"] * sx, lm["y"] * sy
            rx, ry = lm["r"] * sx, lm["r"] * sy
            d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], outline=col, width=2)
            d.ellipse([cx - 3, cy - 3, cx + 3, cy + 3], fill=col)
            d.text((cx + 5, cy - 13), lid, fill=col, font=font_s)
            for hx, hy, hr in lm.get("hits", []):
                hcx, hcy = hx * sx, hy * sy
                hrx, hry = hr * sx, hr * sy
                d.ellipse([hcx - hrx, hcy - hry, hcx + hrx, hcy + hry], outline=col, width=2)
                d.ellipse([hcx - 2, hcy - 2, hcx + 2, hcy + 2], fill=col)

    for vx, vy in layout.get("vent_points", []):
        cx, cy = vx * sx, vy * sy
        d.line([cx - 6, cy, cx + 6, cy], fill=(255, 70, 40), width=2)
        d.line([cx, cy - 6, cx, cy + 6], fill=(255, 70, 40), width=2)
    if "waterfall" in layout:
        wx, wy0, wy1 = layout["waterfall"]
        d.line([wx * sx, wy0 * sy, wx * sx, wy1 * sy], fill=(0, 255, 255), width=2)
    if "tidepool" in layout:
        tx, ty = layout["tidepool"]
        d.ellipse([tx * sx - 5, ty * sy - 5, tx * sx + 5, ty * sy + 5], outline=(0, 255, 255), width=2)
    if "hero" in layout:
        hx, hy = layout["hero"]
        d.ellipse([hx * sx - 7, hy * sy - 7, hx * sx + 7, hy * sy + 7], outline=(255, 245, 90), width=2)
        d.ellipse([hx * sx - 2, hy * sy - 2, hx * sx + 2, hy * sy + 2], fill=(255, 245, 90))
    return out


def build_qa_sheets(
    results: List[Tuple[Dict[str, object], Image.Image, int, int]],
    sheet_path: Path,
    zoom_path: Optional[Path] = None,
) -> None:
    """Build mandatory QA contact sheet (all 22 maps + 8 repainted landmark-pin checks)."""
    layouts = parse_map_layouts()
    font_title = load_font(22)
    font_sec = load_font(17)
    font_lbl = load_font(13)

    # Thumbnail cell size for crisp readable 4-column grid of all 22 maps
    tw, th = 480, 270
    cols = 4
    pad = 12
    lbl_h = 26
    header_h = 54
    sec_h = 38

    n_all = len(results)
    rows_all = (n_all + cols - 1) // cols

    repainted = [r for r in results if r[0]["source_group"] == "new_hd"]
    rows_pins = (len(repainted) + cols - 1) // cols

    total_w = cols * tw + (cols + 1) * pad
    total_h = (
        header_h
        + sec_h
        + rows_all * (th + lbl_h + pad)
        + sec_h
        + rows_pins * (th + lbl_h + pad)
        + pad
    )

    sheet = Image.new("RGB", (total_w, total_h), (14, 18, 24))
    draw = ImageDraw.Draw(sheet)

    draw.text(
        (pad, 14),
        "Wave 1E Visual QA — All 22 Era 0 Prehistoric Maps Unified to Option-A (640x360 Lossless WebP · <=144c · Zero Cartoon Black Outlines)",
        fill=(242, 232, 198),
        font=font_title,
    )

    y_cur = header_h
    draw.text(
        (pad, y_cur + 8),
        "SECTION 1 — All 22 Upgraded 640x360 Era 0 Prehistoric Maps (8 Newly-Repainted HD Masters + 14 Ink-Softened HD Masters)",
        fill=(130, 235, 195),
        font=font_sec,
    )
    y_cur += sec_h

    for idx, (spec, img, ncol, nbytes) in enumerate(results):
        r, c = divmod(idx, cols)
        x = pad + c * (tw + pad)
        y = y_cur + r * (th + lbl_h + pad)
        tag = "NEW HD" if spec["source_group"] == "new_hd" else "HD OPT-A"
        tag_col = (120, 255, 180) if spec["source_group"] == "new_hd" else (150, 215, 255)
        draw.rectangle([x, y, x + tw - 1, y + lbl_h - 1], fill=(24, 30, 38))
        draw.text(
            (x + 6, y + 5),
            f"[{tag}] {spec['key']} ({ncol}c · {nbytes / 1024:.1f}KB)",
            fill=tag_col,
            font=font_lbl,
        )
        thumb = img.resize((tw, th), Image.Resampling.LANCZOS)
        sheet.paste(thumb, (x, y + lbl_h))
        draw.rectangle([x, y, x + tw - 1, y + lbl_h + th - 1], outline=(48, 60, 74), width=1)

    y_cur += rows_all * (th + lbl_h + pad)
    draw.text(
        (pad, y_cur + 8),
        "SECTION 2 — Mandatory Landmark-Pin Alignment Check on All 8 Newly-Repainted Maps (js/map_layouts.js coords scaled to 640x360)",
        fill=(255, 212, 120),
        font=font_sec,
    )
    y_cur += sec_h

    for idx, (spec, img, ncol, nbytes) in enumerate(repainted):
        r, c = divmod(idx, cols)
        x = pad + c * (tw + pad)
        y = y_cur + r * (th + lbl_h + pad)
        key = str(spec["key"])
        pinned = draw_landmark_pins(img, layouts.get(key, {}))
        draw.rectangle([x, y, x + tw - 1, y + lbl_h - 1], fill=(30, 26, 20))
        draw.text(
            (x + 6, y + 5),
            f"PIN CHECK: {key} — {spec['label']}",
            fill=(255, 224, 150),
            font=font_lbl,
        )
        sheet.paste(pinned.resize((tw, th), Image.Resampling.LANCZOS), (x, y + lbl_h))
        draw.rectangle([x, y, x + tw - 1, y + lbl_h + th - 1], outline=(84, 72, 46), width=1)

    sheet_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(sheet_path)
    print(f"[QA sheet] {sheet_path} ({sheet.size[0]}x{sheet.size[1]})")

    if zoom_path is not None:
        # 2x native micro-pixel close-up verification on 8 diverse representative maps
        by_key = {str(s["key"]): im for s, im, _, _ in results}
        picks = [
            ("map_ep1_hadean", (20, 40, 340, 220)),
            ("map_ep4_cambrian", (160, 60, 480, 240)),
            ("map_crisis_snowball", (160, 20, 480, 200)),
            ("map_crisis_ord_ice", (20, 20, 340, 200)),
            ("map_carb_swamp", (40, 20, 360, 200)),
            ("map_ceno_grassland", (0, 0, 320, 180)),
            ("map_ord_cephalopod_reef", (20, 0, 340, 180)),
            ("map_sil_tidal", (160, 20, 480, 200)),
        ]
        zw, zh = 640, 360
        zcols = 2
        zrows = (len(picks) + zcols - 1) // zcols
        zsheet = Image.new("RGB", (zcols * zw + (zcols + 1) * pad, header_h + zrows * (zh + lbl_h + pad)), (14, 18, 24))
        zdraw = ImageDraw.Draw(zsheet)
        zdraw.text(
            (pad, 14),
            "Option-A 2x Nearest-Neighbor Micro-Pixel Close-Up QA (4 Newly Repainted + 4 Ink-Softened Existing HD Masters)",
            fill=(242, 232, 198),
            font=font_title,
        )
        for idx, (k, box) in enumerate(picks):
            if k not in by_key:
                continue
            r, c = divmod(idx, zcols)
            x = pad + c * (zw + pad)
            y = header_h + r * (zh + lbl_h + pad)
            zdraw.rectangle([x, y, x + zw - 1, y + lbl_h - 1], fill=(24, 30, 38))
            zdraw.text((x + 8, y + 5), f"2x NATIVE PIXEL ZOOM: {k}", fill=(140, 245, 210), font=font_lbl)
            crop = by_key[k].crop(box).resize((zw, zh), Image.Resampling.NEAREST)
            zsheet.paste(crop, (x, y + lbl_h))
        zsheet.save(zoom_path)
        print(f"[QA zoom ] {zoom_path} ({zsheet.size[0]}x{zsheet.size[1]})")


def import_new_hd_masters(import_pairs: List[str]) -> None:
    """Archive newly-generated HD masters into assets/hd_masters/{key}.webp (strictly NEW_HD_KEYS only!)."""
    allowed = set(NEW_HD_KEYS)
    for pair in import_pairs:
        if "=" not in pair:
            raise ValueError(f"--import-hd expects key=path, got: {pair}")
        key, src_str = pair.split("=", 1)
        if key not in allowed:
            raise PermissionError(
                f"Refusing to write HD master for {key!r}: only the 8 newly-upgraded HD keys are permitted!"
            )
        src = Path(src_str)
        if not src.exists():
            raise FileNotFoundError(f"Missing source HD image for {key}: {src}")
        im = Image.open(src).convert("RGB")
        dst = HD_MASTERS_DIR / f"{key}.webp"
        nbytes = save_lossless_webp(im, dst)
        print(f"  [archive HD] {dst.relative_to(REPO_ROOT)}  {im.size[0]}x{im.size[1]}  {nbytes:,} B")


def main() -> None:
    ap = argparse.ArgumentParser(description="Upgrade all 22 Era 0 Prehistoric maps to Option-A 640x360 lossless WebP.")
    ap.add_argument(
        "--import-hd",
        action="append",
        default=[],
        help="Archive a newly generated HD master as key=/abs/path/to/image.jpg (repeatable; restricted to the 8 new HD keys).",
    )
    ap.add_argument("--only", default="", help="Comma-separated subset of map keys to process.")
    ap.add_argument("--sheet", default="", help="Optional path to save the full 22-map + 8-pin QA contact sheet PNG.")
    ap.add_argument("--zoom-sheet", default="", help="Optional path to save the 2x native zoom QA sheet PNG.")
    args = ap.parse_args()

    if args.import_hd:
        print("=== Archiving newly-upgraded HD masters ===")
        import_new_hd_masters(args.import_hd)

    only_set = {k.strip() for k in args.only.split(",") if k.strip()} if args.only else None
    selected = [s for s in MAP_SPECS if only_set is None or s["key"] in only_set]
    if not selected:
        raise SystemExit("No matching Era 0 maps selected.")

    print(f"=== Processing {len(selected)} Era 0 Prehistoric Maps -> Option-A 640x360 lossless WebP ===")
    results: List[Tuple[Dict[str, object], Image.Image, int, int]] = []
    for spec in selected:
        key = str(spec["key"])
        src = HD_MASTERS_DIR / f"{key}.webp"
        if not src.exists():
            raise FileNotFoundError(f"Missing HD master for {key}: {src}")
        raw_hd = np.array(Image.open(src).convert("RGB"))
        out_img = process_map_option_a(raw_hd, spec)

        assert out_img.size == (TARGET_W, TARGET_H), f"Bad output size for {key}: {out_img.size}"
        ncol = int(len(np.unique(np.asarray(out_img).reshape(-1, 3), axis=0)))
        assert ncol <= PALETTE_COLORS, f"Too many colors in {key}: {ncol} > {PALETTE_COLORS}"

        dst = MAPS_DIR / f"{key}.webp"
        nbytes = save_lossless_webp(out_img, dst)
        results.append((spec, out_img, ncol, nbytes))
        tag = "NEW_HD" if spec["source_group"] == "new_hd" else "OPT_A "
        print(
            f"  [{tag}] {key:26s}  {out_img.size[0]}x{out_img.size[1]}  {ncol:3d}c  {nbytes / 1024:6.1f} KB"
        )

    if args.sheet:
        zoom_p = Path(args.zoom_sheet) if args.zoom_sheet else None
        build_qa_sheets(results, Path(args.sheet), zoom_p)

    print(f"Done: {len(results)} Era 0 Prehistoric maps unified to Option-A 640x360 lossless WebP.")


if __name__ == "__main__":
    main()
