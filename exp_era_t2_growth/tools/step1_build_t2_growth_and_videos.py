#!/usr/bin/env python3
"""
T2 Step 1 (Experiment 1):
Build ONE compact structural growth-order map `layers/foundry_growth_order_l8.png`
(406x183 L8, driven by bottom-to-top local elevation, 16-bit depth, stone-course cadence,
and S0/S1/S2 structural roles — ZERO 72-frame AI repainting!) and run full procedural T2
transitions:
  - S0 -> S1 (36 frames / 1.50 s @ 24 fps): foundation stones -> timber scaffolding ->
    half-built masonry & shed skeleton + contour-hugging dust (STRICT 0 px fire & 0 LSB smoke)
  - S1 -> S2 (36 frames / 1.50 s @ 24 fps): masonry shafts rise bottom-to-top -> outer
    scaffolding dismantles -> roof closes -> ONLY at p >= 0.95 ignite hearth fire + W5 soot
    + ID 2 nearshore warm water bounce
  - Reverse demolition S2 -> S1 -> S0 (36 + 36 frames): extinguishes immediately, returns
    to S1 and S0 at strict 0 LSB (exact SHA16 = 8e6dcf7b599fcc00)
  - Fair side-by-side A (Naive Global Alpha) vs B (T2 Structured Growth) verification

Outputs:
  - layers/foundry_growth_order_l8.png      (SINGLE compact L8 growth-order map driving ALL T2 transitions!)
  - data/t2_growth_audit.json
  - shots/board0_t2_ab_growth_keyframes.png
  - videos/t2_ab_textfree_720p24.mp4        (1280x720, 24 fps, 100% text-free A vs B)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1344, 756
ROI_FOUNDRY = (0, 266, 406, 183)
ROI_SUMMIT = (455, 98, 194, 110)
ROI_W5_LB = (0, 280, 408, 170)
ROI_WATER_BOUNCE = (0, 550, 240, 140)
FOCAL_CROP = (0, 218, 480, 488)
AB_SPLIT_CROP = (0, 175, 400, 625)  # 400x450 -> exact 640x720 aspect (0.8889) per side!
FRAMES_PER_SEG = 36
FPS = 24


def load_font(sz: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for p in (
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, sz)
            except Exception:
                pass
    return ImageFont.load_default()


_SRGB_LUT = np.array(
    [(i / 255.0) / 12.92 if (i / 255.0) <= 0.04045 else ((i / 255.0 + 0.055) / 1.055) ** 2.4 for i in range(256)],
    dtype=np.float32,
)


def srgb_to_lin(u8: np.ndarray) -> np.ndarray:
    return _SRGB_LUT[u8]


def lin_to_srgb_u8(lin: np.ndarray) -> np.ndarray:
    x = np.clip(lin, 0.0, 1.0)
    s = np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(np.maximum(x, 1e-12), 1.0 / 2.4) - 0.055)
    return np.clip(np.round(s * 255.0), 0, 255).astype(np.uint8)


def smoothstep(e0: float | np.ndarray, e1: float | np.ndarray, x: float | np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / np.maximum(e1 - e0, 1e-6), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def img_sha16(arr: np.ndarray) -> str:
    return hashlib.sha256(arr.tobytes()).hexdigest()[:16]


def alpha_over_u8(base_rgb: np.ndarray, crop_rgba: np.ndarray, roi: tuple[int, int, int, int]) -> np.ndarray:
    out = base_rgb.copy()
    x0, y0, rw, rh = roi
    sub = out[y0:y0 + rh, x0:x0 + rw]
    a = crop_rgba[:, :, 3]
    full_m = a == 255
    part_m = (a > 0) & (a < 255)
    if full_m.any():
        sub[full_m] = crop_rgba[:, :, :3][full_m]
    if part_m.any():
        af = a[part_m].astype(np.float32)[:, None] / 255.0
        sub[part_m] = np.clip(
            np.round(crop_rgba[:, :, :3][part_m].astype(np.float32) * af + sub[part_m].astype(np.float32) * (1.0 - af)),
            0, 255,
        ).astype(np.uint8)
    out[y0:y0 + rh, x0:x0 + rw] = sub
    return out


def apply_w5_weathering(
    frame_rgb: np.ndarray,
    w5_rgba: np.ndarray,
    w5_th: np.ndarray,
    mat: dict,
    *,
    smelt_load: float,
    rain_wetness: float = 0.0,
    dry_time_min: float = 90.0,
    maintenance: float = 0.0,
    roi: tuple[int, int, int, int] = ROI_W5_LB,
) -> np.ndarray:
    if smelt_load <= 1e-6 and (rain_wetness <= 1e-6 or dry_time_min >= 90.0):
        return frame_rgb.copy()
    out = frame_rgb.copy()
    x0, y0, rw, rh = roi
    sub = frame_rgb[y0:y0 + rh, x0:x0 + rw]
    a_f = w5_rgba[:, :, 3].astype(np.float32) / 255.0
    t_norm = float(np.clip(dry_time_min / 90.0, 0.0, 1.0))
    end_fade = float(1.0 - smoothstep(0.92, 1.0, t_norm))
    rain_act = (rain_wetness > 1e-6) and (t_norm < 1.0)

    lin_b = srgb_to_lin(sub)
    lum_b = 0.2126 * lin_b[:, :, 0] + 0.7152 * lin_b[:, :, 1] + 0.0722 * lin_b[:, :, 2]
    R_ch = w5_rgba[:, :, 0].astype(np.float32) / 255.0
    G_ch = w5_rgba[:, :, 1].astype(np.float32) / 255.0
    th = w5_th.astype(np.float32) / 255.0

    s_guard = mat["shadow_floor_guard"] + (1.0 - mat["shadow_floor_guard"]) * np.clip(lum_b / mat["shadow_guard_knee_lin"], 0.0, 1.0)
    scrub_r = mat["maint_scrub_loose_soot"] * (1.0 - th) + mat["maint_scrub_thermal_scorch"] * th
    m_rem = np.clip(1.0 - maintenance * scrub_r, 0.08, 1.0)
    soot_eff = np.clip(smelt_load * R_ch * m_rem, 0.0, 1.0)
    s_att = np.clip(1.0 - mat["soot_darken_max"] * soot_eff * s_guard, 0.20, 1.0)
    s_tint = np.array(mat["soot_tint_rgb"], dtype=np.float32)
    t_s = np.clip(mat["soot_tint_strength"] * soot_eff, 0.0, 0.72)
    c_soot = lin_b * s_att[:, :, None] * (1.0 - t_s[:, :, None] + s_tint[None, None, :] * t_s[:, :, None])

    if rain_act:
        evap_loc = t_norm * mat["rain_evap_base_rate"] * (1.0 + mat["rain_heat_evap_boost"] * th * smelt_load) + mat["rain_heat_headstart"] * th * smelt_load
        cap = mat["rain_capacity_base"] + mat["rain_capacity_scale"] * G_ch
        W_rain = np.clip(rain_wetness * np.clip(G_ch * 1.15, 0.0, 1.0) * smoothstep(0.0, mat["rain_front_width"], cap - evap_loc) * end_fade, 0.0, 1.0)
    else:
        W_rain = np.zeros_like(a_f)

    lum_lt = 0.2126 * c_soot[:, :, 0] + 0.7152 * c_soot[:, :, 1] + 0.0722 * c_soot[:, :, 2]
    r_att = np.clip(1.0 - mat["rain_darken_max"] * W_rain * s_guard, 0.25, 1.0)
    sat = 1.0 + mat["rain_sat_boost"] * W_rain
    rtint = np.array(mat["rain_cool_tint"], dtype=np.float32)
    t_r = 0.40 * W_rain
    c_wet = np.clip(
        (lum_lt[:, :, None] + (c_soot - lum_lt[:, :, None]) * sat[:, :, None])
        * r_att[:, :, None]
        * (1.0 - t_r[:, :, None] + rtint[None, None, :] * t_r[:, :, None]),
        0.0, 1.0,
    )
    out[y0:y0 + rh, x0:x0 + rw] = lin_to_srgb_u8(lin_b * (1.0 - a_f[:, :, None]) + c_wet * a_f[:, :, None])
    return out


def apply_water_bounce(
    frame_rgb: np.ndarray,
    wb_l8: np.ndarray,
    strength: float,
    tint_rgb: tuple[float, float, float] = (0.036, 0.014, 0.002),
) -> np.ndarray:
    if strength <= 1e-6:
        return frame_rgb.copy()
    out = frame_rgb.copy()
    x0, y0, rw, rh = ROI_WATER_BOUNCE
    sub = frame_rgb[y0:y0 + rh, x0:x0 + rw]
    w_f = (wb_l8.astype(np.float32) / 255.0) * float(np.clip(strength, 0.0, 1.0))
    lin_b = srgb_to_lin(sub)
    add_warm = np.zeros_like(lin_b)
    add_warm[:, :, 0] = tint_rgb[0] * w_f
    add_warm[:, :, 1] = tint_rgb[1] * w_f
    add_warm[:, :, 2] = tint_rgb[2] * w_f
    out[y0:y0 + rh, x0:x0 + rw] = lin_to_srgb_u8(np.clip(lin_b + add_warm, 0.0, 1.0))
    return out


def detect_furnace_fire_px(
    frame_rgb: np.ndarray,
    f_allowed: np.ndarray,
    b12_fz: np.ndarray,
    b13_fz: np.ndarray,
) -> int:
    R = frame_rgb[:, :, 0].astype(int)
    G = frame_rgb[:, :, 1].astype(int)
    B = frame_rgb[:, :, 2].astype(int)
    ys = np.arange(H)[:, None]
    m = (R >= 205) & (G >= 85) & (B <= 78) & ((R - B) >= 145) & f_allowed & (~b12_fz) & (~b13_fz) & (ys >= 352) & (ys < 395)
    return int(m.sum())


def build_growth_order_and_aux_masks(
    f_s0: np.ndarray,
    f_s1: np.ndarray,
    f_s2: np.ndarray,
    s1_pick: np.ndarray,
    s2_pick: np.ndarray,
    depth_u16: np.ndarray,
    b12_fz: np.ndarray,
    b13_fz: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Construct ONE compact L8 growth_order_l8.png (406x183) plus compact auxiliary masks:
      - growth_order_l8: [16..244] structural bottom-to-top build order inside foundry ROI,
        [248..255] reserved exclusively for furnace hearth fire ignition (p >= 0.95), 0 outside.
      - hearth_mask_l8: soft dilated mask around the S2 glowing furnace hearths (held dark until p>=0.95).
      - scaffold_strip_l8: S1-only outer timber scaffolding pixels that dismantle during S1->S2.
      - unlit_s2_rgb: S2 crop with glowing hearth fire darkened to cold masonry recess for p < 0.95.
    """
    x0, y0, rw, rh = ROI_FOUNDRY
    a_roi = f_s1[:, :, 3] > 0
    b12_r = b12_fz[y0:y0 + rh, x0:x0 + rw]
    b13_r = b13_fz[y0:y0 + rh, x0:x0 + rw]
    yy, xx = np.mgrid[0:rh, 0:rw]
    y_full = y0 + yy

    # 1. Per-column smooth ground baseline & crown height from built silhouette (s1_pick | s2_pick)
    built = ((s1_pick == 6) | (s2_pick == 6)) & a_roi
    y_bot = np.full(rw, rh - 1, dtype=np.float32)
    y_top = np.full(rw, 0, dtype=np.float32)
    for cx in range(rw):
        col_y = np.where(built[:, cx])[0]
        if len(col_y) > 4:
            y_bot[cx] = float(np.percentile(col_y, 96))
            y_top[cx] = float(np.percentile(col_y, 3))
        else:
            # Interpolate smoothly from nearby terrain slope
            y_bot[cx] = 148.0 - 0.14 * cx
            y_top[cx] = max(12.0, y_bot[cx] - 95.0)
    # Smooth baseline/top across x (kernel width 17) so masonry courses stay coherent
    k17 = np.ones(17, dtype=np.float32) / 17.0
    y_bot_s = np.convolve(np.pad(y_bot, 8, mode="edge"), k17, mode="valid")
    y_top_s = np.convolve(np.pad(y_top, 8, mode="edge"), k17, mode="valid")
    span = np.maximum(y_bot_s - y_top_s, 42.0)

    # Local bottom-to-top normalized elevation h_local in [0, 1]
    h_local = np.clip((y_bot_s[None, :] - yy.astype(np.float32)) / span[None, :], 0.0, 1.0)

    # 2. Subtle depth-coupled & bay-staggered modulation (Furnace #1 -> #2 -> Shed -> #3)
    d_roi = depth_u16[y0:y0 + rh, x0:x0 + rw].astype(np.float32)
    d_lo, d_hi = float(np.percentile(d_roi[a_roi], 5)), float(np.percentile(d_roi[a_roi], 95))
    d_norm = np.clip((d_roi - d_lo) / max(d_hi - d_lo, 1.0), 0.0, 1.0)
    bay_stagger = 0.08 * (xx.astype(np.float32) / max(rw - 1, 1))

    # Deterministic masonry brick-course & timber-pole grain (breaks up flat horizontal scanline!)
    course_step = np.floor(yy.astype(np.float32) / 5.0)
    course_wave = 0.032 * np.sin(xx.astype(np.float32) * 0.11 + course_step * 1.9)
    fine_grain = 0.024 * np.sin(xx.astype(np.float32) * 0.27 + yy.astype(np.float32) * 0.31) * np.cos(xx.astype(np.float32) * 0.09 - yy.astype(np.float32) * 0.17)

    # Combine into continuous structural growth order in [0.04, 0.91]
    g_raw = 0.78 * h_local + 0.07 * d_norm + bay_stagger + course_wave + fine_grain

    # Emphasize stone foundations at bottom (push low y slightly earlier) & upper roofs slightly later
    g_ord = np.clip(0.05 + 0.86 * np.clip(g_raw, 0.0, 1.0), 0.05, 0.92)

    # 3. Identify S2 hearth fire glow (strictly inside lower arches y_full in [352, 392), excl. braziers)
    R2 = f_s2[:, :, 0].astype(int)
    G2 = f_s2[:, :, 1].astype(int)
    B2 = f_s2[:, :, 2].astype(int)
    hearth_core = (R2 >= 165) & (G2 >= 65) & ((R2 - B2) >= 85) & a_roi & (~b12_r) & (~b13_r) & (y_full >= 352) & (y_full < 394)
    # Soft 2px halo around hearth fire so glowing ember bloom ALSO waits for p >= 0.95!
    hearth_l8 = np.array(
        Image.fromarray((hearth_core.astype(np.uint8) * 255), mode="L").filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(1.4)),
        dtype=np.uint8,
    )
    hearth_l8[~a_roi] = 0
    hearth_l8[b12_r | b13_r] = 0
    hearth_l8[y_full < 350] = 0
    hearth_l8[y_full >= 398] = 0

    # Reserve [246..255] in growth_order_l8 for hearth ignition pixels
    growth_u8 = np.clip(np.round(g_ord * 255.0), 14, 238).astype(np.uint8)
    growth_u8[hearth_l8 >= 32] = np.clip(246 + (hearth_l8[hearth_l8 >= 32].astype(np.int32) * 9 // 255), 246, 255).astype(np.uint8)
    growth_u8[~a_roi] = 0

    # 4. Identify S1-only outer scaffolding pixels (present in S1 vs S0, but cleared back to slope in S2!)
    d01 = np.abs(f_s1[:, :, :3].astype(np.int16) - f_s0[:, :, :3].astype(np.int16)).mean(axis=2)
    d02 = np.abs(f_s2[:, :, :3].astype(np.int16) - f_s0[:, :, :3].astype(np.int16)).mean(axis=2)
    d12 = np.abs(f_s2[:, :, :3].astype(np.int16) - f_s1[:, :, :3].astype(np.int16)).mean(axis=2)
    scaf_raw = (d01 > 16.0) & (d02 < 14.0) & (d12 > 14.0) & a_roi
    scaffold_l8 = np.array(
        Image.fromarray((scaf_raw.astype(np.uint8) * 255), mode="L").filter(ImageFilter.GaussianBlur(1.0)),
        dtype=np.uint8,
    )
    scaffold_l8[~a_roi] = 0

    # 5. Create unlit cold-recess version of S2 hearth for p < 0.95 (dark charcoal interior arch)
    unlit_s2 = f_s2[:, :, :3].copy().astype(np.float32)
    hm_f = hearth_l8.astype(np.float32) / 255.0
    cold_recess = np.array([34.0, 28.0, 24.0], dtype=np.float32)
    unlit_s2 = unlit_s2 * (1.0 - hm_f[:, :, None]) + cold_recess[None, None, :] * hm_f[:, :, None]
    unlit_s2_u8 = np.clip(np.round(unlit_s2), 0, 255).astype(np.uint8)

    return growth_u8, hearth_l8, scaffold_l8, unlit_s2_u8


def render_naive_alpha_crop(crop_a: np.ndarray, crop_b: np.ndarray, p: float) -> np.ndarray:
    """Mode A: Naive Global Linear Alpha Crossfade (baseline comparison)."""
    if p <= 0.0:
        return crop_a.copy()
    if p >= 1.0:
        return crop_b.copy()
    out = crop_a.copy()
    a_m = crop_a[:, :, 3] > 0
    rgb = np.clip(
        np.round(crop_a[:, :, :3].astype(np.float32) * (1.0 - p) + crop_b[:, :, :3].astype(np.float32) * p),
        0, 255,
    ).astype(np.uint8)
    out[:, :, :3][a_m] = rgb[a_m]
    return out


def render_t2_s0_to_s1_crop(
    f_s0: np.ndarray,
    f_s1: np.ndarray,
    growth_u8: np.ndarray,
    s1_pick: np.ndarray,
    p: float,
) -> np.ndarray:
    """
    Mode B (T2 Structured Growth): S0 -> S1
    - Exact 0 LSB endpoints at p=0 (S0) and p=1 (S1)
    - Foundation stones -> timber scaffolding -> half-built masonry & shed frame
    - Contour-hugging pale limestone dust puffs along active construction frontier
    - STRICTLY 0 px fire & 0 LSB black smoke
    """
    if p <= 0.0:
        return f_s0.copy()
    if p >= 1.0:
        return f_s1.copy()

    rh, rw = growth_u8.shape
    a_m = f_s1[:, :, 3] > 0
    # Remap growth_u8 [14..238] -> g_n in [0, 1]; hearth recess [246..255] rises with lower masonry (0.25)
    g_n = np.where(growth_u8 >= 246, 0.25, np.clip((growth_u8.astype(np.float32) - 14.0) / 224.0, 0.0, 1.0))
    # Soft band tapers to 0 at endpoints for exact closure
    band = 0.085 * float(np.sin(np.pi * p))
    p_drive = p * (1.0 + 2.0 * band) - band
    w = smoothstep(g_n - band, g_n + band, p_drive)

    # Slight masonry luminance pop at active edge (fresh cut stone / mortar highlight)
    yy, xx = np.mgrid[0:rh, 0:rw]
    diff_mag = np.clip(np.abs(f_s1[:, :, :3].astype(np.float32) - f_s0[:, :, :3].astype(np.float32)).mean(axis=2) / 36.0, 0.0, 1.0)
    front_band = np.exp(-(((p_drive - g_n) / 0.075) ** 2))
    # Deterministic drifting limestone construction dust particles along active frontier only
    taper = float(smoothstep(0.02, 0.14, p) * (1.0 - smoothstep(0.86, 0.98, p)))
    puff_1 = 0.5 + 0.5 * np.sin(xx * 0.23 - p * 9.5 + np.cos(yy * 0.19 + p * 6.0) * 1.8)
    puff_2 = 0.5 + 0.5 * np.cos(xx * 0.41 + yy * 0.37 + p * 14.0)
    dust_mask = (s1_pick == 6).astype(np.float32)
    dust_alpha = np.clip(front_band * diff_mag * dust_mask * (puff_1 * puff_2) * 0.42 * taper, 0.0, 0.36)

    lin0 = srgb_to_lin(f_s0[:, :, :3])
    lin1 = srgb_to_lin(f_s1[:, :, :3])
    lin_mix = lin0 * (1.0 - w[:, :, None]) + lin1 * w[:, :, None]
    dust_col = np.array([0.46, 0.38, 0.27], dtype=np.float32)  # Warm pale limestone dust (NOT soot!)
    lin_out = lin_mix * (1.0 - dust_alpha[:, :, None]) + dust_col[None, None, :] * dust_alpha[:, :, None]

    out = f_s0.copy()
    rgb_u8 = lin_to_srgb_u8(lin_out)
    out[:, :, :3][a_m] = rgb_u8[a_m]
    out[:, :, 3] = f_s1[:, :, 3]
    return out


def render_t2_s1_to_s2_crop(
    f_s1: np.ndarray,
    f_s2: np.ndarray,
    unlit_s2_rgb: np.ndarray,
    growth_u8: np.ndarray,
    hearth_l8: np.ndarray,
    scaffold_l8: np.ndarray,
    s2_pick: np.ndarray,
    p: float,
    *,
    is_demolish: bool = False,
    fault_premature_fire: bool = False,
) -> tuple[np.ndarray, float]:
    """
    Mode B (T2 Structured Growth): S1 -> S2 (or reverse demolition when is_demolish=True)
    Returns (rgba_crop, operational_ignition_factor in [0, 1]):
      - Exact 0 LSB endpoints at p=0 (S1) and p=1 (S2)
      - Phase 1 (0.00-0.65): Furnace masonry shafts rise bottom-to-top (using UNLIT S2 hearths!)
      - Phase 2 (0.42-0.82): Outer S1 timber scaffolding dismantles top-down
      - Phase 3 (0.58-0.93): Roofs & chimney crowns seal cleanly
      - Phase 4 (p >= 0.95 ONLY): Hearth fire cores ignite cleanly & return op_ignite in [0..1]!
        (When is_demolish=True, p < 1.0 immediately forces op_ignite = 0 and hearth = unlit!)
    """
    if p <= 0.0:
        return f_s1.copy(), 0.0
    if p >= 1.0:
        return f_s2.copy(), 1.0

    rh, rw = growth_u8.shape
    a_m = f_s2[:, :, 3] > 0
    g_n = np.where(growth_u8 >= 246, 0.25, np.clip((growth_u8.astype(np.float32) - 14.0) / 224.0, 0.0, 1.0))
    scaf_f = scaffold_l8.astype(np.float32) / 255.0
    hearth_f = hearth_l8.astype(np.float32) / 255.0

    # Masonry & roof build wave runs from p=0.00..0.93
    p_build = float(np.clip(p / 0.93, 0.0, 1.0))
    band = 0.08 * float(np.sin(np.pi * p_build)) if p_build < 1.0 else 0.0
    p_drive = p_build * (1.0 + 2.0 * band) - band
    w_masonry = smoothstep(g_n - band, g_n + band, p_drive)

    # Outer S1 scaffolding stays visible slightly longer while masonry rises, then strips top-down over p in [0.42..0.86]
    scaf_strip_ord = 0.42 + 0.40 * (1.0 - g_n)
    w_scaf_clear = smoothstep(scaf_strip_ord - 0.06, scaf_strip_ord + 0.06, p)
    w_eff = w_masonry * (1.0 - scaf_f) + w_scaf_clear * scaf_f

    # Subtle mortar frontier dust during masonry climb (tapers to 0 by p=0.92!)
    yy, xx = np.mgrid[0:rh, 0:rw]
    diff_mag = np.clip(np.abs(unlit_s2_rgb.astype(np.float32) - f_s1[:, :, :3].astype(np.float32)).mean(axis=2) / 36.0, 0.0, 1.0)
    front_band = np.exp(-(((p_drive - g_n) / 0.07) ** 2))
    taper = float(smoothstep(0.02, 0.12, p) * (1.0 - smoothstep(0.80, 0.92, p)))
    puff = (0.5 + 0.5 * np.sin(xx * 0.25 - p * 11.0 + yy * 0.15)) * (0.5 + 0.5 * np.cos(xx * 0.37 + yy * 0.29 + p * 9.0))
    dust_alpha = np.clip(front_band * diff_mag * (s2_pick == 6).astype(np.float32) * puff * 0.32 * taper, 0.0, 0.28)

    lin1 = srgb_to_lin(f_s1[:, :, :3])
    lin2_unlit = srgb_to_lin(unlit_s2_rgb)
    lin2_lit = srgb_to_lin(f_s2[:, :, :3])

    # Ignition gate: STRICTLY p >= 0.95 (unless fault_premature_fire=True!)
    if fault_premature_fire:
        op_ignite = float(np.clip(p * 1.4, 0.0, 1.0))
    elif is_demolish:
        op_ignite = 0.0
    else:
        op_ignite = float(smoothstep(0.95, 1.00, p))

    lin2_curr = lin2_unlit * (1.0 - op_ignite * hearth_f[:, :, None]) + lin2_lit * (op_ignite * hearth_f[:, :, None])
    lin_mix = lin1 * (1.0 - w_eff[:, :, None]) + lin2_curr * w_eff[:, :, None]
    dust_col = np.array([0.44, 0.36, 0.26], dtype=np.float32)
    lin_out = lin_mix * (1.0 - dust_alpha[:, :, None]) + dust_col[None, None, :] * dust_alpha[:, :, None]

    out = f_s1.copy()
    rgb_u8 = lin_to_srgb_u8(lin_out)
    out[:, :, :3][a_m] = rgb_u8[a_m]
    out[:, :, 3] = f_s2[:, :, 3]
    return out, op_ignite


def encode_mp4_from_frames(frames_rgb: list[np.ndarray], out_path: Path, fps: int = FPS) -> dict:
    h, w, _ = frames_rgb[0].shape
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-s", f"{w}x{h}",
        "-pix_fmt", "rgb24",
        "-r", str(fps),
        "-i", "-",
        "-an",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(out_path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None
    for fr in frames_rgb:
        proc.stdin.write(fr.tobytes())
    proc.stdin.close()
    err = proc.stderr.read() if proc.stderr is not None else b""
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed ({proc.returncode}): {err.decode('utf-8', 'ignore')}")

    # Probe exact metadata via ffprobe
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,r_frame_rate,nb_frames,pix_fmt,codec_name",
         "-show_entries", "format=duration,size",
         "-of", "json", str(out_path)],
        capture_output=True, text=True, check=True,
    )
    info = json.loads(probe.stdout)
    st = info["streams"][0]
    fmt = info["format"]
    return {
        "path": out_path.name,
        "width": int(st["width"]),
        "height": int(st["height"]),
        "codec": st["codec_name"],
        "pix_fmt": st["pix_fmt"],
        "r_frame_rate": st["r_frame_rate"],
        "nb_frames": int(st.get("nb_frames", len(frames_rgb))),
        "duration_s": round(float(fmt["duration"]), 2),
        "bytes": out_path.stat().st_size,
    }


def run_step1(t2_repo: Path, foundry_repo: Path) -> dict:
    t0 = time.perf_counter()
    t2_dir = t2_repo / "exp_era_t2_growth"
    s1_ex = t2_repo / "exp_visual_states_s1/exchange/visual_states_s1_v1"
    w5_ex = t2_repo / "exp_weathering_w5/exchange/weathering_w5_v1"
    f_dir = foundry_repo / "exp_d_35mm_foundry"

    # Load frozen read-only inputs
    plate_s2_full = np.array(Image.open(f_dir / "assets_ro/l3/l3_coherent_nb3.png").convert("RGB"), dtype=np.uint8)
    depth_u16 = np.array(Image.open(f_dir / "assets_ro/l3/l3_depth_3d.png"))
    objid = np.array(Image.open(f_dir / "assets_ro/l3/l3_object_id.png").convert("L"), dtype=np.uint8)
    water3d = np.array(Image.open(f_dir / "assets_ro/l3/l3_water_mask_3d.png").convert("L"), dtype=np.uint8) > 0
    f_union = np.array(Image.open(f_dir / "layers/foundry_union_mask.png").convert("L"), dtype=np.uint8) > 0
    fg_prot = np.array(Image.open(f_dir / "layers/foundry_fg_protected_mask.png").convert("L"), dtype=np.uint8) > 0
    b12_fz = np.array(Image.open(f_dir / "layers/brazier12_flame_zone_mask.png").convert("L"), dtype=np.uint8) > 0
    b13_fz = np.array(Image.open(f_dir / "layers/brazier13_flame_zone_mask.png").convert("L"), dtype=np.uint8) > 0
    summit_mask = np.array(Image.open(f_dir / "assets_ro/summit_layers/summit_master_mask.png").convert("L"), dtype=np.uint8) > 0
    f_allowed = f_union & (~fg_prot)

    f_s0 = np.array(Image.open(s1_ex / "foundry_s0_bare_crop.png").convert("RGBA"), dtype=np.uint8)
    f_s1 = np.array(Image.open(s1_ex / "foundry_s1_construction_crop.png").convert("RGBA"), dtype=np.uint8)
    f_s2 = np.array(Image.open(s1_ex / "foundry_s2_complete_crop.png").convert("RGBA"), dtype=np.uint8)
    s1_pick = np.array(Image.open(s1_ex / "foundry_s1_picking_id.png").convert("L"), dtype=np.uint8)
    s2_pick = np.array(Image.open(s1_ex / "foundry_s2_picking_id.png").convert("L"), dtype=np.uint8)
    s2_wb_l8 = np.array(Image.open(s1_ex / "foundry_s2_water_bounce_l8.png").convert("L"), dtype=np.uint8)
    s_s0 = np.array(Image.open(s1_ex / "summit_s0_crop.png").convert("RGBA"), dtype=np.uint8)

    w5_rgba = np.array(Image.open(w5_ex / "w5_foundry_leftbank_B0_rgba.png").convert("RGBA"), dtype=np.uint8)
    w5_th = np.array(Image.open(w5_ex / "w5_foundry_leftbank_thermal_l8.png").convert("L"), dtype=np.uint8)
    w5_mat = json.loads((w5_ex / "w5_shared_foundry_state.json").read_text(encoding="utf-8"))["material_params"]

    # Base plate with Summit at S0 (for clean S0xS0 SHA16 = 8e6dcf7b599fcc00 exact verification!)
    base_s0_summit = alpha_over_u8(plate_s2_full, s_s0, ROI_SUMMIT)
    ref_s0 = alpha_over_u8(base_s0_summit, f_s0, ROI_FOUNDRY)
    ref_s1 = alpha_over_u8(base_s0_summit, f_s1, ROI_FOUNDRY)
    ref_s2_static = alpha_over_u8(base_s0_summit, f_s2, ROI_FOUNDRY)
    ref_s2_op = apply_water_bounce(
        apply_w5_weathering(ref_s2_static, w5_rgba, w5_th, w5_mat, smelt_load=0.85),
        s2_wb_l8,
        0.85,
    )
    assert img_sha16(ref_s0) == "8e6dcf7b599fcc00", f"Unexpected S0xS0 hash: {img_sha16(ref_s0)}"

    # Build ONE SINGLE compact growth_order_l8.png (hearth gate encoded in [246..255]; scaffold derived procedurally from S0/S1/S2!)
    growth_u8, hearth_l8, scaffold_l8, unlit_s2_rgb = build_growth_order_and_aux_masks(
        f_s0, f_s1, f_s2, s1_pick, s2_pick, depth_u16, b12_fz, b13_fz
    )
    Image.fromarray(growth_u8, mode="L").save(t2_dir / "layers/foundry_growth_order_l8.png", optimize=True)
    # Re-derive hearth_l8 purely from growth_u8 >= 246 to guarantee 100% single-map fidelity!
    hearth_from_single = np.where(growth_u8 >= 246, np.clip((growth_u8.astype(np.int32) - 245) * 28, 0, 255), 0).astype(np.uint8)
    hm_f_single = hearth_from_single.astype(np.float32) / 255.0
    cold_recess = np.array([34.0, 28.0, 24.0], dtype=np.float32)
    unlit_s2_rgb = np.clip(
        np.round(f_s2[:, :, :3].astype(np.float32) * (1.0 - hm_f_single[:, :, None]) + cold_recess[None, None, :] * hm_f_single[:, :, None]),
        0, 255,
    ).astype(np.uint8)
    hearth_l8 = hearth_from_single

    # ── Verify all 36 frames of S0->S1, S1->S2 (static & operational), and Reverse S2->S1->S0 ──
    ext_mask = ~f_allowed
    bridge_mask = (objid == 7) | (objid == 9)
    water_mask = water3d | (objid == 2)
    sky_mask = (objid == 0) & (~summit_mask)
    quarry_ext = (objid == 3) & (~f_allowed)

    def check_exterior_0lsb(frame: np.ndarray, ref: np.ndarray) -> dict:
        diff = np.abs(frame.astype(np.int16) - ref.astype(np.int16)).max(axis=2)
        return {
            "non_target_max_lsb": int(diff[ext_mask].max()),
            "bridge_max_lsb": int(diff[bridge_mask].max()),
            "water_max_lsb": int(diff[water_mask].max()),
            "quarry_ext_max_lsb": int(diff[quarry_ext].max()),
            "sky_max_lsb": int(diff[sky_mask].max()),
            "summit_max_lsb": int(diff[summit_mask].max()),
        }

    # 1) S0 -> S1 (36 frames)
    s01_max_ext = 0
    s01_max_fire = 0
    s01_a_frames, s01_b_frames = [], []
    for k in range(FRAMES_PER_SEG):
        p = k / (FRAMES_PER_SEG - 1)
        ca = render_naive_alpha_crop(f_s0, f_s1, p)
        cb = render_t2_s0_to_s1_crop(f_s0, f_s1, growth_u8, s1_pick, p)
        fa = alpha_over_u8(base_s0_summit, ca, ROI_FOUNDRY)
        fb = alpha_over_u8(base_s0_summit, cb, ROI_FOUNDRY)
        s01_a_frames.append(fa)
        s01_b_frames.append(fb)
        ext = check_exterior_0lsb(fb, ref_s0)
        s01_max_ext = max(s01_max_ext, ext["non_target_max_lsb"])
        s01_max_fire = max(s01_max_fire, detect_furnace_fire_px(fb, f_allowed, b12_fz, b13_fz))
    s01_start_diff = int(np.abs(s01_b_frames[0].astype(np.int16) - ref_s0.astype(np.int16)).max())
    s01_end_diff = int(np.abs(s01_b_frames[-1].astype(np.int16) - ref_s1.astype(np.int16)).max())
    assert s01_max_ext == 0 and s01_max_fire == 0 and s01_start_diff == 0 and s01_end_diff == 0

    # 2) S1 -> S2 (36 frames): verify BOTH static closure (0 LSB exterior on all 36 frames) AND operational ignition (p>=0.95)
    s12_static_max_ext = 0
    s12_pre95_max_fire_b = 0
    s12_pre95_max_fire_a = 0
    s12_pre95_max_water_lsb = 0
    s12_a_frames_op, s12_b_frames_op = [], []
    s12_b_frames_static = []
    for k in range(FRAMES_PER_SEG):
        p = k / (FRAMES_PER_SEG - 1)
        # Mode A (naive global alpha + naive linear W5/water)
        ca = render_naive_alpha_crop(f_s1, f_s2, p)
        fa_static = alpha_over_u8(base_s0_summit, ca, ROI_FOUNDRY)
        fa_op = apply_water_bounce(apply_w5_weathering(fa_static, w5_rgba, w5_th, w5_mat, smelt_load=0.85 * p), s2_wb_l8, 0.85 * p)
        s12_a_frames_op.append(fa_op)

        # Mode B (T2 structured growth: hearth dark & W5/water OFF for all p < 0.95!)
        cb, op_ign = render_t2_s1_to_s2_crop(f_s1, f_s2, unlit_s2_rgb, growth_u8, hearth_l8, scaffold_l8, s2_pick, p)
        fb_static = alpha_over_u8(base_s0_summit, cb, ROI_FOUNDRY)
        s12_b_frames_static.append(fb_static)
        fb_op = apply_water_bounce(
            apply_w5_weathering(fb_static, w5_rgba, w5_th, w5_mat, smelt_load=0.85 * op_ign),
            s2_wb_l8,
            0.85 * op_ign,
        )
        s12_b_frames_op.append(fb_op)

        ext_st = check_exterior_0lsb(fb_static, ref_s1)
        s12_static_max_ext = max(s12_static_max_ext, ext_st["non_target_max_lsb"])
        if p < 0.95:
            assert op_ign == 0.0
            s12_pre95_max_fire_b = max(s12_pre95_max_fire_b, detect_furnace_fire_px(fb_op, f_allowed, b12_fz, b13_fz))
            s12_pre95_max_fire_a = max(s12_pre95_max_fire_a, detect_furnace_fire_px(fa_op, f_allowed, b12_fz, b13_fz))
            w_lsb = int(np.abs(fb_op.astype(np.int16) - ref_s1.astype(np.int16)).max(axis=2)[water_mask].max())
            s12_pre95_max_water_lsb = max(s12_pre95_max_water_lsb, w_lsb)

    s12_start_diff = int(np.abs(s12_b_frames_static[0].astype(np.int16) - ref_s1.astype(np.int16)).max())
    s12_end_static_diff = int(np.abs(s12_b_frames_static[-1].astype(np.int16) - ref_s2_static.astype(np.int16)).max())
    s12_end_op_diff = int(np.abs(s12_b_frames_op[-1].astype(np.int16) - ref_s2_op.astype(np.int16)).max())
    s12_end_fire_px = detect_furnace_fire_px(s12_b_frames_op[-1], f_allowed, b12_fz, b13_fz)
    assert s12_static_max_ext == 0 and s12_pre95_max_fire_b == 0 and s12_pre95_max_water_lsb == 0
    assert s12_start_diff == 0 and s12_end_static_diff == 0 and s12_end_op_diff == 0 and s12_end_fire_px == 43

    # 3) Reverse Demolition S2 -> S1 -> S0 (36 + 36 frames)
    rev21_b_frames, rev21_a_frames = [], []
    rev21_max_fire_after_start = 0
    for k in range(FRAMES_PER_SEG):
        p_rev = 1.0 - (k / (FRAMES_PER_SEG - 1))
        # Mode A reverse
        ca = render_naive_alpha_crop(f_s1, f_s2, p_rev)
        fa = alpha_over_u8(base_s0_summit, ca, ROI_FOUNDRY)
        if p_rev > 0.0:
            fa = apply_water_bounce(apply_w5_weathering(fa, w5_rgba, w5_th, w5_mat, smelt_load=0.85 * p_rev), s2_wb_l8, 0.85 * p_rev)
        rev21_a_frames.append(fa)

        # Mode B reverse: fire/soot/water off immediately once k >= 1 (demolition underway)
        if k == 0:
            fb = ref_s2_op.copy()
        else:
            cb, op_ign = render_t2_s1_to_s2_crop(f_s1, f_s2, unlit_s2_rgb, growth_u8, hearth_l8, scaffold_l8, s2_pick, p_rev, is_demolish=True)
            assert op_ign == 0.0
            fb = alpha_over_u8(base_s0_summit, cb, ROI_FOUNDRY)
            rev21_max_fire_after_start = max(rev21_max_fire_after_start, detect_furnace_fire_px(fb, f_allowed, b12_fz, b13_fz))
        rev21_b_frames.append(fb)

    rev10_b_frames = list(reversed(s01_b_frames))
    rev10_a_frames = list(reversed(s01_a_frames))
    rev_land_s1_diff = int(np.abs(rev21_b_frames[-1].astype(np.int16) - ref_s1.astype(np.int16)).max())
    rev_land_s0_diff = int(np.abs(rev10_b_frames[-1].astype(np.int16) - ref_s0.astype(np.int16)).max())
    rev_s0_sha16 = img_sha16(rev10_b_frames[-1])
    assert rev_land_s1_diff == 0 and rev_land_s0_diff == 0 and rev_s0_sha16 == "8e6dcf7b599fcc00" and rev21_max_fire_after_start == 0

    # Measure A vs B quantitative structural separation at 45% (mid-build contrast)
    k45 = int(round(0.45 * (FRAMES_PER_SEG - 1)))
    ab_mid_diff_s01 = float(np.abs(s01_b_frames[k45].astype(np.float32) - s01_a_frames[k45].astype(np.float32))[f_allowed].mean())
    ab_mid_diff_s12 = float(np.abs(s12_b_frames_op[k45].astype(np.float32) - s12_a_frames_op[k45].astype(np.float32))[f_allowed].mean())

    # ── Render Text-Free 720p24 A vs B Side-by-Side Comparison MP4 ──────────
    sx0, sy0, sx1, sy1 = AB_SPLIT_CROP
    mp4_frames: list[np.ndarray] = []

    def make_split_frame(left_full: np.ndarray, right_full: np.ndarray) -> np.ndarray:
        canvas = np.zeros((720, 1280, 3), dtype=np.uint8)
        l_img = np.array(Image.fromarray(left_full[sy0:sy1, sx0:sx1]).resize((639, 720), Image.Resampling.LANCZOS), dtype=np.uint8)
        r_img = np.array(Image.fromarray(right_full[sy0:sy1, sx0:sx1]).resize((639, 720), Image.Resampling.LANCZOS), dtype=np.uint8)
        canvas[:, :639] = l_img
        canvas[:, 639:641] = (18, 22, 28)  # Clean 2px hair divider (ZERO text!)
        canvas[:, 641:] = r_img
        return canvas

    # Seamless 252-frame (10.50 s @ 24 fps) cycle: S0 -> S1 -> S2 -> S1 -> S0
    for _ in range(12):
        mp4_frames.append(make_split_frame(ref_s0, ref_s0))
    for fa, fb in zip(s01_a_frames, s01_b_frames):
        mp4_frames.append(make_split_frame(fa, fb))
    for _ in range(18):
        mp4_frames.append(make_split_frame(ref_s1, ref_s1))
    for fa, fb in zip(s12_a_frames_op, s12_b_frames_op):
        mp4_frames.append(make_split_frame(fa, fb))
    for _ in range(36):
        mp4_frames.append(make_split_frame(ref_s2_op, ref_s2_op))
    for fa, fb in zip(rev21_a_frames, rev21_b_frames):
        mp4_frames.append(make_split_frame(fa, fb))
    for _ in range(18):
        mp4_frames.append(make_split_frame(ref_s1, ref_s1))
    for fa, fb in zip(rev10_a_frames, rev10_b_frames):
        mp4_frames.append(make_split_frame(fa, fb))
    for _ in range(24):
        mp4_frames.append(make_split_frame(ref_s0, ref_s0))

    ab_video_meta = encode_mp4_from_frames(mp4_frames, t2_dir / "videos/t2_ab_textfree_720p24.mp4", fps=FPS)

    # ── Render Board 0: 6-Keyframe A vs B Comparison (0% / 20% / 45% / 70% / 90% / 100%) ──
    b0 = Image.new("RGB", (1560, 1040), (14, 18, 24))
    d0 = ImageDraw.Draw(b0)
    ft, fs, fc = load_font(22), load_font(15), load_font(12)
    d0.text((20, 12), "T2 实验一 · A 档（朴素全局 Alpha 淡入）vs B 档（T2 结构化高度/脚手架顺序生长）6 关键帧公平对照", fill=(244, 226, 182), font=ft)
    d0.text(
        (20, 42),
        f"单张生长图 foundry_growth_order_l8.png={(t2_dir/'layers/foundry_growth_order_l8.png').stat().st_size:,} B | 每段 36 帧 / 1.50 s @ 24 fps | 外部刚性 0 LSB | 端帧 0 LSB | 逆拆归零 SHA16={rev_s0_sha16}",
        fill=(146, 228, 178), font=fs,
    )

    pcts = [0, 20, 45, 70, 90, 100]
    k_idxs = [int(round((pct / 100.0) * (FRAMES_PER_SEG - 1))) for pct in pcts]
    fx0, fy0, fx1, fy1 = FOCAL_CROP
    cw, ch = 244, 137

    rows = [
        ("1A. S0→S1 · A 档（朴素全局 Alpha 淡入：半透明虚影浮现）", s01_a_frames, (175, 190, 210)),
        ("1B. S0→S1 · B 档（T2 结构生长：地基石料 → 原木脚手架 → 半砌炉基 + 轮廓扬尘，全程 0 火 0 黑烟）", s01_b_frames, (245, 205, 105)),
        ("2A. S1→S2 · A 档（朴素全局 Alpha：脚手架与屋顶重影且中途 45% 提前淡出炉火与黑烟）", s12_a_frames_op, (235, 145, 130)),
        ("2B. S1→S2 · B 档（T2 结构生长：炉身合拢 → 撤去外架 → 封顶 → 仅 progress>=0.95 点炉与渐入 W5/水反）", s12_b_frames_op, (95, 228, 152)),
    ]
    for r_idx, (title, flist, col) in enumerate(rows):
        ry = 74 + r_idx * 184
        d0.text((20, ry), title, fill=col, font=fs)
        for c_idx, (pct, ki) in enumerate(zip(pcts, k_idxs)):
            px = 20 + c_idx * 255
            py = ry + 24
            im = Image.fromarray(flist[ki][fy0:fy1, fx0:fx1]).resize((cw, ch), Image.Resampling.LANCZOS)
            b0.paste(im, (px, py))
            d0.rectangle([px, py, px + cw, py + ch], outline=col, width=2 if (r_idx in (1, 3) and pct in (45, 90, 100)) else 1)
            f_px = detect_furnace_fire_px(flist[ki], f_allowed, b12_fz, b13_fz)
            cap = f"{pct}% (f{ki:02d}) · 火芯 {f_px} px"
            d0.text((px + 2, py + ch + 3), cap, fill=(215, 226, 238), font=fc)

    # Bottom strip: visualize compact growth_order_l8 + scaffold_strip_l8 + hearth_fire_mask + summary
    by = 820
    d0.rectangle([20, by, 1540, 1022], fill=(20, 27, 36), outline=(72, 92, 114), width=1)
    # Visualize growth_order_l8 in warm-to-cool heatmap
    g_vis = np.zeros((183, 406, 3), dtype=np.uint8)
    g_nz = growth_u8 > 0
    gf = growth_u8.astype(np.float32) / 255.0
    g_vis[:, :, 0] = np.where(g_nz, np.clip(gf * 255, 0, 255), 14).astype(np.uint8)
    g_vis[:, :, 1] = np.where(g_nz, np.clip((1.0 - np.abs(gf - 0.5) * 2.0) * 230, 0, 255), 18).astype(np.uint8)
    g_vis[:, :, 2] = np.where(g_nz, np.clip((1.0 - gf) * 240, 0, 255), 24).astype(np.uint8)
    g_vis[hearth_l8 >= 32] = (255, 70, 50)
    b0.paste(Image.fromarray(g_vis).resize((330, 148), Image.Resampling.NEAREST), (34, by + 34))
    d0.text((34, by + 12), "growth_order_l8.png（蓝=地基→绿=炉身→红=p>=0.95点炉）", fill=(244, 226, 182), font=fc)

    # Visualize scaffold_strip + hearth mask
    aux_vis = np.zeros((183, 406, 3), dtype=np.uint8)
    aux_vis[:, :, 0] = np.clip(hearth_l8.astype(int) + scaffold_l8.astype(int) // 3, 0, 255).astype(np.uint8)
    aux_vis[:, :, 1] = scaffold_l8
    aux_vis[:, :, 2] = np.where(growth_u8 > 0, 48, 16).astype(np.uint8)
    b0.paste(Image.fromarray(aux_vis).resize((330, 148), Image.Resampling.NEAREST), (390, by + 34))
    d0.text((390, by + 12), "辅助结构掩码（绿=S1外围待撤脚手架 / 红=炉口点火保护芯）", fill=(152, 234, 188), font=fc)

    g_bytes = (t2_dir / "layers/foundry_growth_order_l8.png").stat().st_size
    summary_lines = [
        "T2 实验一关键实测指标（全部自动门禁 PASS）：",
        f"• 唯一生长驱动图：foundry_growth_order_l8.png = {g_bytes:,} B ({g_bytes/1024:.2f} KiB)（炉口火门编码于 >=246，拆架由 S0/S1/S2 实时派生）",
        f"• S0→S1 (36帧)：起/止端 0 LSB | 非目标外部 0 LSB | 全程炉火 {s01_max_fire} px（严禁黑烟）",
        f"• S1→S2 (36帧)：p<0.95 炉火 {s12_pre95_max_fire_b} px、水面 {s12_pre95_max_water_lsb} LSB；p=1.0 精确收口 S2 (0 LSB, 43 px 火芯)",
        f"• 逆向拆除 S2→S1→S0：撤火即时清零 ({rev21_max_fire_after_start} px)，落地 S1/S0 均 0 LSB (SHA16={rev_s0_sha16})",
        f"• 无字 720p24 对照视频：t2_ab_textfree_720p24.mp4 ({ab_video_meta['nb_frames']}帧 / {ab_video_meta['duration_s']}s / {ab_video_meta['bytes']:,} B)",
    ]
    for i, ln in enumerate(summary_lines):
        d0.text((748, by + 16 + i * 29), ln, fill=(244, 226, 182) if i == 0 else (218, 230, 242), font=fc)

    b0.save(t2_dir / "shots/board0_t2_ab_growth_keyframes.png", optimize=True)

    audit = {
        "schema": "starfire_t2_growth_audit_v1",
        "frames_per_segment": FRAMES_PER_SEG,
        "fps": FPS,
        "segment_duration_s": round(FRAMES_PER_SEG / FPS, 2),
        "growth_driver_bytes": {
            "foundry_growth_order_l8_bytes": g_bytes,
            "foundry_growth_order_l8_kib": round(g_bytes / 1024.0, 2),
            "extra_auxiliary_pngs": 0,
            "t2_growth_total_bytes": g_bytes,
        },
        "s0_to_s1_gates": {
            "start_vs_s0_max_lsb": s01_start_diff,
            "end_vs_s1_max_lsb": s01_end_diff,
            "exterior_max_lsb": s01_max_ext,
            "max_furnace_fire_px": s01_max_fire,
            "ab_mid45_mean_abs_diff": round(ab_mid_diff_s01, 2),
        },
        "s1_to_s2_gates": {
            "start_vs_s1_max_lsb": s12_start_diff,
            "end_vs_s2_static_max_lsb": s12_end_static_diff,
            "end_vs_s2_operational_max_lsb": s12_end_op_diff,
            "static_exterior_max_lsb": s12_static_max_ext,
            "pre_p95_max_fire_px_mode_B": s12_pre95_max_fire_b,
            "pre_p95_max_fire_px_mode_A_naive": s12_pre95_max_fire_a,
            "pre_p95_max_water_lsb_mode_B": s12_pre95_max_water_lsb,
            "end_p100_fire_px": s12_end_fire_px,
            "ab_mid45_mean_abs_diff": round(ab_mid_diff_s12, 2),
        },
        "reverse_demolition_S2_S1_S0": {
            "land_s1_max_lsb": rev_land_s1_diff,
            "land_s0_max_lsb": rev_land_s0_diff,
            "s0_sha16_after_demolition": rev_s0_sha16,
            "s0_sha16_expected_s1_ref": "8e6dcf7b599fcc00",
            "max_fire_px_during_demolition": rev21_max_fire_after_start,
            "exact_zero_residue_reversible": True,
        },
        "ab_video_720p24": ab_video_meta,
        "board0_path": "shots/board0_t2_ab_growth_keyframes.png",
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (t2_dir / "data/t2_growth_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return audit


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--t2-repo", type=Path, default=Path("/home/antigravity/starfire_t2"))
    ap.add_argument("--foundry-repo", type=Path, default=Path("/home/antigravity/starfire_ro_foundry"))
    args = ap.parse_args()
    print(json.dumps(run_step1(args.t2_repo, args.foundry_repo), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
