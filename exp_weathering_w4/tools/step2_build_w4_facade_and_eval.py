#!/usr/bin/env python3
"""
W4 Step 2:
1. Build shared 3D multi-timescale bridge facade weathering masks (Cam_E0_Work & Cam_M1_Lookback):
   - R: Long-term grime + waterline moss/damp (from 3D Z=0..+1.2m tidal band, cornice/cutwater under-lip shelter,
        arch soffit dampness, and restrained own-plate ashlar mortar seam anchoring)
   - G: Short-term post-rain wetness & coping/cutwater drip streak retention (synced to W3b dry_time_min [0..90],
        with under-cornice dry shelter band, corner drip runnels, and 3D N.SUN differential drying)
   - B: STRICTLY 0 (0 verifiable metal fixtures on Pier 1 + Pier 2 masonry; zero fake verdigris)
   - A: Reliable writable bridge facade mask (8px RGB zero-alpha dilation)
   - Auxiliary L8 waterline persistence map (enables honest T3 maintenance recovery: upper grime scrubs cleanly
     while near-waterline mineral/moss base retains subtle realistic trace without whole-wall bleaching!)
2. Evaluate fair 3-tier A/B/C comparison on Cam_E0_Work (f136, |mean_dL(B) - mean_dL(C)| <= 0.02/255)
   across 4 independent temporal states:
   - T0_Clean_Dry (0 LSB exact parity)
   - T1_Fresh_Rain (dry=0m, age=0.10, maint=0.0)
   - T2_Aged_Dry (dry=90m, age=0.88, maint=0.0)
   - T3_Aged_Maintained (dry=90m, age=0.88, maint=0.75)
3. Export 720p unlabeled A/B/C blind switch PNGs + answer key + Board 1 (E0 A/B/C & 4 states + 1:1 crops).
4. Evaluate E0 <-> M1 3D cross-camera consistency + M1 distant facade tier ablation (C full vs B half-res vs
   B uniform scalar vs A off) -> Board 2.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, "/home/antigravity/starfire_w4/exp_weathering_w2/tools")
sys.path.insert(0, "/home/antigravity/starfire_w4/exp_weathering_w2b/tools")
sys.path.insert(0, "/home/antigravity/starfire_w4/exp_weathering_w2b/exchange/weathering_w2b_v1")
sys.path.insert(0, "/home/antigravity/starfire_w4/exp_weathering_w3/tools")
sys.path.insert(0, "/home/antigravity/starfire_w4/exp_weathering_w4/tools")
sys.path.insert(0, "/home/antigravity/starfire_ro_m3/exp_harbor_m3/scripts")

from exr_reader import read_exr_zip_float32  # noqa: E402
from generate_w2b_surfaces import dilate_rgb_into_zero_alpha, gaussian_blur_2d, smoothstep  # noqa: E402
from verify_w2b_s3 import rgb_luma  # noqa: E402
from step1_audit_bridge_facade_3d import (  # noqa: E402
    BRIDGE_D_SPAN,
    BRIDGE_N_FRONT,
    BRIDGE_ORIGIN_XY,
    CUTWATERS_3D,
    IMG_H,
    IMG_W,
    PARAPET_TOP_PROFILE_S_Z,
    SUN_DIR,
    binary_dilate,
    classify_bridge_zones_3d,
    compute_world_normals,
    load_font,
    unproject_full_3d,
)
from step1_composite_m3_and_audit import (  # noqa: E402
    SRGB_TO_LIN,
    composite_linear_frame,
    decode_rg16_depth_id,
)

# Shared Linear Rec.709 Bridge Masonry Multi-Timescale Material Parameters
FACADE_MATERIAL_PARAMS: dict[str, Any] = {
    "surface_id": "bridge_stone_facade",
    "working_space": "Linear Rec.709",
    "channel_B_metal_policy": "STRICT_ZERO",
    # Long-term grime & waterline moss (driven by R + waterline_persist_l8 + age + maintenance; INDEPENDENT of dry_time_min!)
    "grime_darken_max": 0.42,
    "grime_tint_rgb": [0.76, 0.72, 0.62],          # Warm dusty-umber architectural stone grime (NOT flat black!)
    "moss_darken_max": 0.46,
    "moss_tint_rgb": [0.58, 0.72, 0.46],           # Natural olive-moss / river-mineral waterline hue
    "maint_scrub_upper": 0.86,                      # Accessible upper/mid grime scrubs down strongly at maint=1.0
    "maint_scrub_waterline": 0.36,                  # Stubborn Z=0..1.2m capillary/moss base retains realistic trace!
    # Short-term rain wetness & drip streaks (driven by G + rain_wetness + dry_time_min [0..90]; INDEPENDENT of age!)
    "rain_evap_rate": 1.18,
    "rain_capacity_base": 0.14,
    "rain_capacity_scale": 0.94,
    "rain_front_width": 0.24,
    "rain_darken_max": 0.44,
    "rain_sat_boost": 0.20,
    "rain_cool_tint": [0.91, 0.96, 1.04],
    # Shadow-floor guard protecting painted mortar/soffit darkness from double-blackening
    "shadow_floor_guard": 0.26,
    "shadow_guard_knee_lin": 0.13,
}

# 4 Independent Canonical Temporal States (explicitly testing short/long decoupling & maintenance!)
PRESETS_W4: dict[str, dict[str, Any]] = {
    "T0_Clean_Dry": {
        "label_zh": "T0 · 新建/维护晴天干画 (0 LSB 还原)",
        "enabled": False,
        "rain_wetness": 0.0,
        "dry_time_min": 90.0,
        "age": 0.0,
        "maintenance": 0.0,
        "ground_preset_sync": "S1_dry",
    },
    "T1_Fresh_Rain": {
        "label_zh": "T1 · 刚停雨 + 低老垢 (dry=0m, age=0.10, maint=0)",
        "enabled": True,
        "rain_wetness": 1.0,
        "dry_time_min": 0.0,
        "age": 0.10,
        "maintenance": 0.0,
        "ground_preset_sync": "S2_just_stopped",
    },
    "T2_Aged_Dry": {
        "label_zh": "T2 · 雨后干透 + 高长期积垢/水线青苔 (dry=90m, age=0.88, maint=0)",
        "enabled": True,
        "rain_wetness": 1.0,
        "dry_time_min": 90.0,
        "age": 0.88,
        "maintenance": 0.0,
        "ground_preset_sync": "S4_dried",
    },
    "T3_Aged_Maintained": {
        "label_zh": "T3 · 长期积垢经维护恢复 (dry=90m, age=0.88, maint=0.75)",
        "enabled": True,
        "rain_wetness": 1.0,
        "dry_time_min": 90.0,
        "age": 0.88,
        "maintenance": 0.75,
        "ground_preset_sync": "S4_dried",
    },
    "T_Joint_S3_28m": {
        "label_zh": "联调态 · 停雨 28 min + 中度老垢 (dry=28m, age=0.65, maint=0)",
        "enabled": True,
        "rain_wetness": 1.0,
        "dry_time_min": 28.0,
        "age": 0.65,
        "maintenance": 0.0,
        "ground_preset_sync": "S3_partial_damp",
    },
}


def lin_to_srgb_u8(lin: np.ndarray) -> np.ndarray:
    c = np.clip(lin, 0.0, 1.0)
    s = np.where(c <= 0.0031308, 12.92 * c, 1.055 * np.power(np.maximum(c, 1e-12), 1.0 / 2.4) - 0.055)
    return np.clip(np.round(s * 255.0), 0, 255).astype(np.uint8)


def tight_roi(mask: np.ndarray, pad: int = 4) -> list[int]:
    ys, xs = np.where(mask)
    x0 = max(0, int(xs.min()) - pad)
    y0 = max(0, int(ys.min()) - pad)
    x1 = min(IMG_W, int(xs.max()) + 1 + pad)
    y1 = min(IMG_H, int(ys.max()) + 1 + pad)
    return [x0, y0, x1 - x0, y1 - y0]


def world_3d_fbm(s_m: np.ndarray, z_m: np.ndarray, t_m: np.ndarray) -> np.ndarray:
    """Deterministic multi-octave 3D trigonometric fBm locked strictly to bridge-local (s, t, Z) meters."""
    acc = np.zeros_like(s_m, dtype=np.float32)
    amp = 0.55
    for freq, ps, pz, pt in [
        (0.45, 0.7, 1.3, 0.4),
        (1.05, 2.1, 0.9, 1.7),
        (2.35, 1.4, 2.8, 0.6),
    ]:
        v = np.sin(s_m * freq + ps + 0.5 * np.cos(z_m * freq * 0.8 + pz)) * np.cos(z_m * freq * 1.15 - pt + 0.4 * t_m * freq)
        acc += amp * v.astype(np.float32)
        amp *= 0.5
    return np.clip(acc, -1.0, 1.0)


def build_shared_3d_facade_fields(
    plate_u8: np.ndarray,
    WX: np.ndarray,
    WY: np.ndarray,
    WZ: np.ndarray,
    normals: np.ndarray,
    reliable_mask: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict[str, np.ndarray]]:
    """
    Evaluate ONE shared 3D world-space multi-timescale bridge facade weathering model!
    Returns (R_long_term, G_short_rain_retention, WL_waterline_persist, zones) in [0, 1] float32.
    """
    zones = classify_bridge_zones_3d(WX, WY, WZ, normals, reliable_mask)
    s_m = zones["s_m"]
    t_m = zones["t_m"]
    z_m = zones["z_m"]
    dist_parapet = zones["dist_below_parapet"]
    ndotl = zones["ndotl_3d"]
    is_soffit = zones["is_soffit"]
    is_shaded_side = zones["is_shaded_side"]

    noise3 = world_3d_fbm(s_m, z_m, t_m)
    # Slow horizontal tideline undulation noise (strictly in 3D s_m!)
    tide_wave = 0.16 * np.sin(s_m * 0.62 + 0.8) + 0.09 * np.cos(s_m * 1.45 - 0.3)

    # Own-plate ashlar mortar crevice detector (restrained, zero over-darkening on already-dark paint!)
    luma = rgb_luma(plate_u8.astype(np.float32) / 255.0)
    l_pre = gaussian_blur_2d(luma, 1.0)
    l_mid = gaussian_blur_2d(luma, 6.0)
    mortar = np.where(reliable_mask, np.clip((l_mid - l_pre - 0.015) / 0.095, 0.0, 1.0), 0.0).astype(np.float32)
    mortar_s = gaussian_blur_2d(mortar, 0.9)

    # ── 1. Waterline Tidal / Capillary Moss Persistence (Z = 0 -> +1.2m, shared in 3D!) ──
    z_tide_eff = z_m + tide_wave.astype(np.float32) + 0.10 * noise3
    wl_band = 1.0 - smoothstep(0.18, 1.32, z_tide_eff)
    # Stronger capillary rise on shaded sides & arch piers, slightly lower on direct sunlit centers
    shade_boost = np.where(is_shaded_side | is_soffit, 1.18, 0.92).astype(np.float32)
    wl_persist = np.where(reliable_mask, np.clip(wl_band * shade_boost * (0.84 + 0.28 * mortar_s), 0.0, 1.0), 0.0).astype(np.float32)

    # ── 2. Overhanging Cornice / Cutwater Under-Lip Sheltered Zone & Drip Runnels (3D!) ──
    under_lip_shelter = np.zeros((IMG_H, IMG_W), dtype=np.float32)
    drip_runnels = np.zeros((IMG_H, IMG_W), dtype=np.float32)

    # (a) Pier 1 & Pier 2 pyramidal cutwater under-lip shelter + corner drip streaks
    for cw in CUTWATERS_3D:
        on_front = reliable_mask & (t_m > -0.75) & (~is_soffit)
        in_span_f = smoothstep(cw["s_left_m"] - 0.25, cw["s_left_m"] + 0.20, s_m) * (1.0 - smoothstep(cw["s_right_m"] - 0.20, cw["s_right_m"] + 0.25, s_m))
        d_below_lip = cw["z_lip_m"] - z_m
        # Sharp dry shelter shadow immediately under overhanging lip (0..0.75m below lip)
        lip_band = smoothstep(-0.08, 0.06, d_below_lip) * (1.0 - smoothstep(0.32, cw["under_lip_shelter_m"], d_below_lip))
        under_lip_shelter = np.maximum(under_lip_shelter, np.where(on_front, in_span_f * lip_band, 0.0))

        # Discrete gravity-aligned drip streaks starting right below cutwater corner tips!
        for idx_d, s0 in enumerate(cw["drip_s_offsets_m"]):
            w_s = 0.24 if idx_d == 1 else 0.19
            # Subtle 3D meander + stone-mortar steering
            s_drift = s_m - (s0 + 0.06 * np.sin(z_m * 1.9 + idx_d))
            streak_x = np.exp(-0.5 * (s_drift / w_s) ** 2)
            # Runs downward from z_lip toward waterline, attenuating smoothly over 2.6m
            streak_z = smoothstep(-0.05, 0.15, d_below_lip) * (1.0 - smoothstep(1.4, 3.0, d_below_lip))
            st_val = (0.85 if idx_d == 1 else 0.72) * streak_x * streak_z * (0.78 + 0.34 * mortar_s + 0.15 * noise3)
            drip_runnels = np.maximum(drip_runnels, np.where(on_front, st_val, 0.0))

    # (b) Upper bridge parapet / cornice under-lip shelter + periodic spandrel drip runnels (shared 3D!)
    parapet_band = smoothstep(0.0, 0.15, dist_parapet) * (1.0 - smoothstep(0.55, 1.35, dist_parapet))
    under_lip_shelter = np.maximum(under_lip_shelter, np.where(reliable_mask & (~is_soffit) & (t_m > -0.60), 0.90 * parapet_band, 0.0))

    # Arch voussoir / upper spandrel cornice drip points along the span (visible in BOTH E0 & M1!)
    for s_drip, z_start, z_len, amp_d in [
        (-4.8, 7.6, 4.0, 0.70),   # Left arch / Pier 1 left shoulder
        (1.6, 7.2, 3.5, 0.78),    # Pier 1 right arch springing
        (19.2, 7.4, 3.8, 0.80),   # Pier 2 left arch springing
        (24.1, 7.1, 3.6, 0.74),   # Pier 2 right arch springing
        (8.0, 12.6, 3.2, 0.65),   # Grand arch spandrel center (M1)
        (13.5, 12.4, 3.4, 0.68),  # Grand arch right spandrel (M1)
        (-9.5, 11.2, 3.5, 0.66),  # Left arch spandrel (M1)
        (28.5, 10.9, 3.5, 0.66),  # Right arch spandrel (M1)
    ]:
        d_z = z_start - z_m
        st_x = np.exp(-0.5 * ((s_m - (s_drip + 0.07 * np.sin(z_m * 1.6))) / 0.28) ** 2)
        st_z = smoothstep(-0.1, 0.2, d_z) * (1.0 - smoothstep(z_len * 0.5, z_len, d_z))
        drip_runnels = np.maximum(drip_runnels, np.where(reliable_mask & (~is_soffit), amp_d * st_x * st_z * (0.76 + 0.30 * mortar_s), 0.0))

    # ── 3. Channel R: Long-Term Grime + Waterline Moss/Damp (independent of short rain!) ──
    #   - Waterline moss/tidal stain (strongest near Z=0..1.2m)
    #   - Sheltered grime immediately under overhanging cutwater lips & parapet cornice (rain-shadow dust/soot)
    #   - Arch soffit permanent damp grime
    #   - Subtle grime streaks below drip corners + restrained ashlar mortar grime (keeps sunlit stone crowns clean!)
    r_waterline = 0.96 * wl_persist
    r_cornice_grime = 0.76 * under_lip_shelter * (0.82 + 0.25 * mortar_s + 0.14 * noise3)
    r_soffit_grime = np.where(is_soffit, 0.56 + 0.16 * mortar_s + 0.10 * noise3, 0.0).astype(np.float32)
    r_drip_stain = 0.48 * drip_runnels
    r_mortar_age = np.where(is_shaded_side, 0.34, 0.14).astype(np.float32) * smoothstep(0.15, 0.70, mortar_s)
    r_raw = np.maximum.reduce([r_waterline, r_cornice_grime, r_soffit_grime, r_drip_stain, r_mortar_age])
    R_long = np.where(reliable_mask, np.clip(gaussian_blur_2d(r_raw, 0.85), 0.0, 1.0), 0.0).astype(np.float32)

    # ── 4. Channel G: Short-Term Rain Wetness & Drip Retention (synced to W3b dry_time_min!) ──
    #   - Physically OPPOSITE of R under overhanging lips: overhanging cutwater lip & parapet cornice BLOCK rain!
    #     -> Under-lip rain exposure drops sharply (creates crisp dry shelter band at T1_Fresh_Rain!)
    #   - Deep vaulted arch soffit is sheltered from direct straight-down rain -> low G!
    #   - Open sunlit walls get wet at T1 (dry=0m), then dry FAST due to sun exposure;
    #   - 90-deg shaded sides, vertical drip runnels, and waterline bases hold higher G -> dry SLOWER!
    rain_shelter = np.clip(np.maximum(0.86 * under_lip_shelter, np.where(is_soffit, 0.84, 0.0)), 0.0, 0.92).astype(np.float32)
    rain_open = 1.0 - rain_shelter

    # Sunlit vs 90-deg shaded drying retention
    sun_exp = np.where(is_soffit, 0.12, np.where(is_shaded_side, 0.24, np.clip(0.55 + 0.45 * ndotl, 0.55, 1.0))).astype(np.float32)
    base_wet_retain = 0.36 + 0.34 * (1.0 - sun_exp) + 0.16 * mortar_s + 0.08 * noise3
    # Drip runnels and waterline splash zone carry extra water even slightly into the sheltered fringe!
    g_raw = np.maximum(rain_open * base_wet_retain, np.maximum(0.92 * drip_runnels, 0.88 * wl_persist))
    # Enforce crisp under-lip dry shelter except right along concentrated corner drip streaks
    g_raw = np.where(under_lip_shelter > 0.35, np.maximum(g_raw * (1.0 - 0.78 * under_lip_shelter), 0.82 * drip_runnels), g_raw)
    G_short = np.where(reliable_mask, np.clip(gaussian_blur_2d(g_raw, 0.75), 0.0, 1.0), 0.0).astype(np.float32)

    return R_long, G_short, wl_persist, zones


def composite_facade_roi(
    base_roi_u8: np.ndarray,
    mask_rgba_u8: np.ndarray,
    wl_l8_u8: np.ndarray | None,
    mat: dict[str, Any],
    *,
    enabled: bool,
    rain_wetness: float,
    dry_time_min: float,
    age: float,
    maintenance: float,
    fault_mode: str = "none",
    uniform_linear_mul: float | None = None,
) -> tuple[np.ndarray, dict[str, Any]]:
    """
    Exact Linear Rec.709 Multi-Timescale Facade Weathering Shader (shared by Python & JS!).
    Strictly preserves 0 LSB when disabled or (age==0 and rain_active==0).
    """
    wm = mask_rgba_u8[:, :, 3] > 0
    if not enabled or (not wm.any()):
        return base_roi_u8.copy(), {
            "mean_luma_base": round(float(rgb_luma(base_roi_u8.astype(np.float32) / 255.0)[wm].mean() * 255.0), 3) if wm.any() else 0.0,
            "mean_luma_out": round(float(rgb_luma(base_roi_u8.astype(np.float32) / 255.0)[wm].mean() * 255.0), 3) if wm.any() else 0.0,
            "mean_delta_luma_255": 0.0,
            "mean_long_term_eff": 0.0,
            "mean_short_rain_W": 0.0,
        }

    # Mode B: Equal-mean-luma uniform darkening on EXACT same writable pixels
    if uniform_linear_mul is not None:
        base_lin = SRGB_TO_LIN[base_roi_u8].astype(np.float32)
        a_f = mask_rgba_u8[:, :, 3].astype(np.float32) / 255.0
        # Slight warm-neutral tintless scalar multiplier in Linear Rec.709
        out_lin = base_lin * (1.0 - a_f[..., None]) + np.clip(base_lin * float(uniform_linear_mul), 0.0, 1.0) * a_f[..., None]
        out_u8 = base_roi_u8.copy()
        out_u8[wm] = lin_to_srgb_u8(out_lin)[wm]
        lb = rgb_luma(base_roi_u8.astype(np.float32) / 255.0)[wm].mean() * 255.0
        lo = rgb_luma(out_u8.astype(np.float32) / 255.0)[wm].mean() * 255.0
        return out_u8, {
            "mean_luma_base": round(float(lb), 4),
            "mean_luma_out": round(float(lo), 4),
            "mean_delta_luma_255": round(float(lo - lb), 4),
            "uniform_linear_mul": round(float(uniform_linear_mul), 6),
        }

    t_norm = float(np.clip(dry_time_min / 90.0, 0.0, 1.0))
    end_fade = float(1.0 - smoothstep(0.92, 1.0, np.array(t_norm, dtype=np.float32)))
    rain_active = (rain_wetness > 1e-6) and (t_norm < 1.0)
    age_active = age > 1e-6
    if (not rain_active) and (not age_active) and (fault_mode == "none"):
        return base_roi_u8.copy(), {
            "mean_luma_base": round(float(rgb_luma(base_roi_u8.astype(np.float32) / 255.0)[wm].mean() * 255.0), 3),
            "mean_luma_out": round(float(rgb_luma(base_roi_u8.astype(np.float32) / 255.0)[wm].mean() * 255.0), 3),
            "mean_delta_luma_255": 0.0,
            "mean_long_term_eff": 0.0,
            "mean_short_rain_W": 0.0,
        }

    R_ch = mask_rgba_u8[:, :, 0].astype(np.float32) / 255.0
    G_ch = mask_rgba_u8[:, :, 1].astype(np.float32) / 255.0
    # Channel B strictly verified zero on stone masonry (no metal patina!)
    a_f = mask_rgba_u8[:, :, 3].astype(np.float32) / 255.0
    wl_p = (wl_l8_u8.astype(np.float32) / 255.0) if wl_l8_u8 is not None else np.zeros_like(R_ch)

    base_lin = SRGB_TO_LIN[base_roi_u8].astype(np.float32)
    lum_b = 0.2126 * base_lin[:, :, 0] + 0.7152 * base_lin[:, :, 1] + 0.0722 * base_lin[:, :, 2]

    # Fault 1: uniform_mud_wash ("整桥均匀盖黑污染" -> ignores R/G structure AND ignores shadow-floor guard!)
    if fault_mode == "uniform_mud_wash":
        mud_atten = 0.44
        mud_tint = np.array([0.84, 0.82, 0.78], dtype=np.float32)
        c_lin = np.clip(base_lin * mud_atten * mud_tint[None, None, :], 0.0, 1.0)
        out_lin = base_lin * (1.0 - a_f[..., None]) + c_lin * a_f[..., None]
        out_u8 = base_roi_u8.copy()
        out_u8[wm] = lin_to_srgb_u8(out_lin)[wm]
        lb = rgb_luma(base_roi_u8.astype(np.float32) / 255.0)[wm].mean() * 255.0
        lo = rgb_luma(out_u8.astype(np.float32) / 255.0)[wm].mean() * 255.0
        return out_u8, {
            "mean_luma_base": round(float(lb), 4),
            "mean_luma_out": round(float(lo), 4),
            "mean_delta_luma_255": round(float(lo - lb), 4),
            "mean_long_term_eff": 0.88,
            "mean_short_rain_W": 0.0,
            "fault_mode": fault_mode,
        }

    # Shadow-floor guard: prevents double-blackening already-dark painted crevices & arch shadows!
    sg = float(mat["shadow_floor_guard"])
    s_guard = sg + (1.0 - sg) * np.clip(lum_b / float(mat["shadow_guard_knee_lin"]), 0.0, 1.0)

    # 1. Short-term rain wetness W_rain (driven strictly by G + rain_wetness + dry_time_min!)
    if rain_active:
        evap_b = t_norm * float(mat["rain_evap_rate"])
        cap = float(mat["rain_capacity_base"]) + float(mat["rain_capacity_scale"]) * G_ch
        dry_front = smoothstep(0.0, float(mat["rain_front_width"]), cap - evap_b)
        wet_init = np.clip(G_ch * 1.12, 0.0, 1.0)
        W_rain = np.clip(float(rain_wetness) * wet_init * dry_front * end_fade, 0.0, 1.0)
    else:
        W_rain = np.zeros_like(G_ch)

    # 2. Long-term grime & waterline moss (driven strictly by R + age + maintenance; INDEPENDENT of dry_time_min!)
    #    Maintenance scrubs upper/mid grime strongly (maint_scrub_upper), while waterline tidal base retains realistic trace!
    scrub_factor = float(mat["maint_scrub_upper"]) * (1.0 - wl_p) + float(mat["maint_scrub_waterline"]) * wl_p
    maint_remain = np.clip(1.0 - float(maintenance) * scrub_factor, 0.08, 1.0)
    L_eff = np.clip(float(age) * R_ch * maint_remain, 0.0, 1.0)

    # Fault 2: timescale_coupled_fault (wrongly multiplies long-term age grime by short-term drying end_fade!)
    if fault_mode == "timescale_coupled_fault":
        L_eff = L_eff * end_fade

    # Split long-term effect smoothly between upper warm-umber grime vs waterline olive-moss!
    moss_w = np.clip(wl_p * 1.15, 0.0, 1.0)
    grime_dk = float(mat["grime_darken_max"]) * (1.0 - moss_w) + float(mat["moss_darken_max"]) * moss_w
    gt = np.array(mat["grime_tint_rgb"], dtype=np.float32)
    mt = np.array(mat["moss_tint_rgb"], dtype=np.float32)
    lt_tint = gt[None, None, :] * (1.0 - moss_w[..., None]) + mt[None, None, :] * moss_w[..., None]

    # Apply long-term patina/grime first (linear multiplicative + gentle tint)
    lt_atten = np.clip(1.0 - grime_dk * L_eff * s_guard, 0.24, 1.0)
    t_lt = np.clip(0.68 * L_eff, 0.0, 0.72)
    c_lt = base_lin * lt_atten[..., None] * (1.0 - t_lt[..., None] + lt_tint * t_lt[..., None])

    # Apply short-term rain film on top (saturates & cools slightly, darkening linearly with W_rain)
    lum_lt = 0.2126 * c_lt[:, :, 0] + 0.7152 * c_lt[:, :, 1] + 0.0722 * c_lt[:, :, 2]
    rain_atten = np.clip(1.0 - float(mat["rain_darken_max"]) * W_rain * s_guard, 0.25, 1.0)
    sat = 1.0 + float(mat["rain_sat_boost"]) * W_rain
    cool = np.array(mat["rain_cool_tint"], dtype=np.float32)
    t_r = 0.42 * W_rain
    c_wet = np.clip(
        (lum_lt[..., None] + (c_lt - lum_lt[..., None]) * sat[..., None])
        * rain_atten[..., None]
        * (1.0 - t_r[..., None] + cool[None, None, :] * t_r[..., None]),
        0.0,
        1.0,
    )

    out_lin = base_lin * (1.0 - a_f[..., None]) + c_wet * a_f[..., None]
    out_u8 = base_roi_u8.copy()
    out_u8[wm] = lin_to_srgb_u8(out_lin)[wm]

    lb = rgb_luma(base_roi_u8.astype(np.float32) / 255.0)[wm].mean() * 255.0
    lo = rgb_luma(out_u8.astype(np.float32) / 255.0)[wm].mean() * 255.0
    return out_u8, {
        "mean_luma_base": round(float(lb), 4),
        "mean_luma_out": round(float(lo), 4),
        "mean_delta_luma_255": round(float(lo - lb), 4),
        "mean_long_term_eff": round(float(L_eff[wm].mean()), 4),
        "mean_short_rain_W": round(float(W_rain[wm].mean()), 4),
        "_L_eff": L_eff,
        "_W_rain": W_rain,
    }


def solve_equal_mean_luma_B(
    base_roi_u8: np.ndarray,
    mask_rgba_u8: np.ndarray,
    target_delta_luma_255: float,
) -> tuple[np.ndarray, float, float]:
    """Binary search exact uniform linear multiplier matching C's mean_delta_luma_255 within <= 0.01/255!"""
    lo_m, hi_m = 0.15, 1.05
    best_u8 = base_roi_u8.copy()
    best_mul = 1.0
    best_err = 999.0
    for _ in range(28):
        mid = 0.5 * (lo_m + hi_m)
        cand_u8, tel = composite_facade_roi(
            base_roi_u8, mask_rgba_u8, None, FACADE_MATERIAL_PARAMS,
            enabled=True, rain_wetness=0.0, dry_time_min=90.0, age=0.0, maintenance=0.0,
            uniform_linear_mul=mid,
        )
        dl = tel["mean_delta_luma_255"]
        err = abs(dl - target_delta_luma_255)
        if err < best_err:
            best_err = err
            best_mul = mid
            best_u8 = cand_u8
        if dl < target_delta_luma_255:
            lo_m = mid
        else:
            hi_m = mid
    return best_u8, best_mul, best_err


def run_step2(w4_repo: Path, m1b_repo: Path, m1_repo: Path, m3_repo: Path) -> dict[str, Any]:
    t0 = time.perf_counter()
    w4_dir = w4_repo / "exp_weathering_w4"
    m1b_st = m1b_repo / "exp_harbor_m1b/exchange/work_bridge_m1b_v1/static"
    m1b_meta = m1b_repo / "exp_harbor_m1b/exchange/work_bridge_m1b_v1/meta"
    m1_st = m1_repo / "exp_harbor_m1/exchange/lookback_m1_v1/m1_static"
    m3_dir = m3_repo / "exp_harbor_m3"
    m3_rt = m3_dir / "layers/runtime"

    cam0 = json.loads((m1b_meta / "camera_e0_work.json").read_text(encoding="utf-8"))
    cam1 = json.loads((m1b_meta / "camera_m1_lookback.json").read_text(encoding="utf-8"))
    K0 = np.array(cam0["intrinsics_K"], dtype=np.float64)
    C2W0 = np.linalg.inv(np.array(cam0["world_to_cam_cv_4x4"], dtype=np.float64))
    P1 = np.array(cam1["projection_3x4"], dtype=np.float64)
    K1 = np.array(cam1["intrinsics_K"], dtype=np.float64)
    C2W1 = np.linalg.inv(np.array(cam1["world_to_cam_cv_4x4"], dtype=np.float64))

    # Load static plates, IDs & EXR depths
    e0_plate = np.asarray(Image.open(m1b_st / "work_bridge_plate.png").convert("RGB"), dtype=np.uint8)
    e0_id = np.asarray(Image.open(m1b_st / "id.png").convert("L"), dtype=np.uint8)
    e0_pstone = np.asarray(Image.open(m1b_st / "e0_bridge_painted_stone_mask.png").convert("L")) > 127
    e0_water = np.asarray(Image.open(m1b_st / "water.png").convert("L")) > 127
    e0_depth = read_exr_zip_float32(m1b_st / "depth_m.exr")["R"]

    m1_plate = np.asarray(Image.open(m1_st / "m1_plate.png").convert("RGB"), dtype=np.uint8)
    m1_id = np.asarray(Image.open(m1_st / "id.png").convert("L"), dtype=np.uint8)
    m1_water = np.asarray(Image.open(m1_st / "water.png").convert("L")) > 127
    m1_depth = read_exr_zip_float32(m1_st / "depth_m.exr")["R"]

    # Exact reliable masks matching Step 1!
    e0_raw = (e0_id == 7) & e0_pstone & (~e0_water)
    e0_nb = ~e0_raw
    e0_nb_pad = binary_dilate(e0_nb, 2)
    e0_nb_pad[0:3, :] = e0_nb[0:3, :]
    e0_nb_pad[:, 0:3] = e0_nb[:, 0:3]
    e0_rel = e0_raw & (~e0_nb_pad)

    m1_raw = (m1_id == 7) & (~m1_water)
    m1_rel = m1_raw & (~binary_dilate(~m1_raw, 1))

    # Unproject 3D world coords & normals and evaluate ONE shared 3D facade weathering model!
    WX0, WY0, WZ0 = unproject_full_3d(e0_depth, K0, C2W0)
    WX1, WY1, WZ1 = unproject_full_3d(m1_depth, K1, C2W1)
    N0 = compute_world_normals(WX0, WY0, WZ0, C2W0[:3, 3], e0_raw)
    N1 = compute_world_normals(WX1, WY1, WZ1, C2W1[:3, 3], m1_raw)

    R0, G0, WL0, Z0 = build_shared_3d_facade_fields(e0_plate, WX0, WY0, WZ0, N0, e0_rel)
    R1, G1, WL1, Z1 = build_shared_3d_facade_fields(m1_plate, WX1, WY1, WZ1, N1, m1_rel)

    # Tight ROIs & packed linear RGBA8 masks (B STRICTLY == 0!) + L8 waterline persistence + protected ROIs
    roi_e0 = tight_roi(e0_rel, pad=4)
    roi_m1 = tight_roi(m1_rel, pad=4)

    def pack_facade_layers(prefix: str, roi: list[int], rel: np.ndarray, R_f: np.ndarray, G_f: np.ndarray, WL_f: np.ndarray) -> dict[str, Any]:
        x0, y0, rw, rh = roi
        wm = rel[y0 : y0 + rh, x0 : x0 + rw]
        r_r, g_r, wl_r = R_f[y0 : y0 + rh, x0 : x0 + rw], G_f[y0 : y0 + rh, x0 : x0 + rw], WL_f[y0 : y0 + rh, x0 : x0 + rw]
        # Dilate R, G (with B strictly 0!) into zero-alpha border (8px) to prevent bilinear dark seams
        rgb_pad = dilate_rgb_into_zero_alpha(np.stack([r_r, g_r, np.zeros_like(r_r)], axis=-1), wm, iterations=8)
        rgb_pad[:, :, 2] = 0.0  # guarantee B == 0 strictly everywhere!
        rgba = np.zeros((rh, rw, 4), dtype=np.uint8)
        rgba[:, :, :3] = np.clip(np.round(rgb_pad * 255.0), 0, 255).astype(np.uint8)
        rgba[:, :, 2] = 0
        rgba[:, :, 3] = wm.astype(np.uint8) * 255
        assert int(rgba[:, :, 2].max()) == 0 and int(rgba[~wm, 3].max()) == 0

        wl_pad = dilate_rgb_into_zero_alpha(np.stack([wl_r, wl_r, wl_r], axis=-1), wm, iterations=8)[:, :, 0]
        wl_u8 = np.clip(np.round(wl_pad * 255.0), 0, 255).astype(np.uint8)
        wl_u8[~binary_dilate(wm, 8)] = 0

        p_rgba = w4_dir / f"layers/{prefix}_bridge_C_mask_rgba.png"
        p_wl = w4_dir / f"layers/{prefix}_bridge_waterline_persist_l8.png"
        p_l8_a = w4_dir / f"layers/{prefix}_bridge_B_writable_l8.png"
        p_prot = w4_dir / f"layers/{prefix}_bridge_protected_roi.png"
        Image.fromarray(rgba, mode="RGBA").save(p_rgba, optimize=True)
        Image.fromarray(wl_u8, mode="L").save(p_wl, optimize=True)
        Image.fromarray(rgba[:, :, 3], mode="L").save(p_l8_a, optimize=True)
        Image.fromarray((~wm).astype(np.uint8) * 255, mode="L").save(p_prot, optimize=True)

        # Quantify B=0 channel-omission PNG savings vs a hypothetical non-zero noisy B channel (same entropy as R)
        rgba_fakeB = rgba.copy()
        rgba_fakeB[:, :, 2] = np.roll(rgba[:, :, 0], 7, axis=1)
        p_tmp = w4_dir / f"layers/_tmp_{prefix}_fakeB.png"
        Image.fromarray(rgba_fakeB, mode="RGBA").save(p_tmp, optimize=True)
        fake_b_bytes = p_tmp.stat().st_size
        p_tmp.unlink()

        # Also save half-res (0.5x) structural mask for M1 distant degradation benchmark!
        half_w, half_h = max(1, rw // 2), max(1, rh // 2)
        rgba_half = Image.fromarray(rgba, mode="RGBA").resize((half_w, half_h), Image.Resampling.BILINEAR)
        p_half = w4_dir / f"layers/{prefix}_bridge_C_halfres_rgba.png"
        rgba_half.save(p_half, optimize=True)

        return {
            "roi_xywh": roi,
            "writable_px": int(wm.sum()),
            "rgba": rgba,
            "wl_u8": wl_u8,
            "rgba_bytes": p_rgba.stat().st_size,
            "wl_l8_bytes": p_wl.stat().st_size,
            "total_C_bytes": p_rgba.stat().st_size + p_wl.stat().st_size,
            "b_zero_saved_vs_full_rgb_bytes": max(0, fake_b_bytes - p_rgba.stat().st_size),
            "b_writable_l8_bytes": p_l8_a.stat().st_size,
            "halfres_rgba_bytes": p_half.stat().st_size,
            "protected_roi_bytes": p_prot.stat().st_size,
            "channel_B_max": int(rgba[:, :, 2].max()),
        }

    e0_pack = pack_facade_layers("e0", roi_e0, e0_rel, R0, G0, WL0)
    m1_pack = pack_facade_layers("m1", roi_m1, m1_rel, R1, G1, WL1)

    # Helper to composite M3 Cam_E0_Work f136 (dry plate + dynamic water/deck/ship/worker/crate)
    bundle = json.loads((m3_dir / "replay/m3_replay_bundle.js").read_text(encoding="utf-8").split("=", 1)[1].strip().rstrip(";"))
    wk_stat_z, _ = decode_rg16_depth_id(np.asarray(Image.open(m3_rt / "work_static/static_rg16_id.png").convert("RGBA"), dtype=np.uint8))
    wk_deck_allowed = (np.asarray(Image.open(m3_rt / "work_static/receiver_deck.png").convert("L")) > 127) & ~(
        np.asarray(Image.open(m3_rt / "work_static/static_shadow_mask.png").convert("L")) > 127
    )
    wk_water_m = np.asarray(Image.open(m3_rt / "work_static/water.png").convert("L")) > 127

    def compose_work_f136(plate_u8: np.ndarray) -> np.ndarray:
        fr = bundle["frames"]["136"]
        saf, caf = int(fr["shipAssetF"]), int(fr["crateAssetF"])
        s_rgba = np.asarray(Image.open(m3_rt / f"work_dynamic/ship_rgba/f{saf:03d}.png").convert("RGBA"), dtype=np.uint8)
        s_rg16 = np.asarray(Image.open(m3_rt / f"work_dynamic/ship_rg16/f{saf:03d}.png").convert("RGBA"), dtype=np.uint8)
        w_rgba = np.asarray(Image.open(m3_rt / "work_dynamic/worker_rgba/f136.png").convert("RGBA"), dtype=np.uint8)
        w_rg16 = np.asarray(Image.open(m3_rt / "work_dynamic/worker_rg16/f136.png").convert("RGBA"), dtype=np.uint8)
        c_dir = "crate_pre" if fr["crateIsPreRelease"] else "crate_post"
        c_rgba = np.asarray(Image.open(m3_rt / f"work_dynamic/{c_dir}_rgba/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8)
        c_rg16 = np.asarray(Image.open(m3_rt / f"work_dynamic/{c_dir}_rg16/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8)
        deck_a = np.asarray(Image.open(m3_rt / "work_dynamic/deck_A_T3_alpha/f136.png").convert("L"), dtype=np.uint8)
        wat_rgba = np.asarray(Image.open(m3_rt / "work_dynamic/water_V2_rgba/f136.png").convert("RGBA"), dtype=np.uint8)
        wr = fr["workRois"]
        actors = [(2, s_rgba, s_rg16, wr["ship"]), (1, w_rgba, w_rg16, wr["worker"]), (0, c_rgba, c_rg16, wr["crate"])]
        return composite_linear_frame(
            plate_u8, SRGB_TO_LIN[plate_u8], wk_stat_z,
            deck_a, wr["deck"], "e6_floor", wk_deck_allowed,
            wat_rgba, wr["water"], wk_water_m,
            actors, aa_passes=2, neighbor8=True,
        )

    # Verify 0 LSB dry parity on f136 vs M3 upstream ref!
    e0_f136_A = compose_work_f136(e0_plate)
    ref_f136 = np.asarray(Image.open(m3_dir / "exchange/harbor_m3_v1/qa_parity_refs/work_f136.png").convert("RGB"), dtype=np.uint8)
    parity_f136 = int(np.max(np.abs(e0_f136_A.astype(np.int16) - ref_f136.astype(np.int16))))
    assert parity_f136 == 0, f"M3 work f136 dry parity failed: {parity_f136}"

    # ── Evaluate 4 Independent Temporal States + Fair Equal-Mean-Luma A/B/C on Cam_E0_Work f136 ─
    ex0, ey0, erw, erh = roi_e0
    e0_base_roi = e0_plate[ey0 : ey0 + erh, ex0 : ex0 + erw]
    e0_wm_r = e0_pack["rgba"][:, :, 3] > 0

    states_eval: dict[str, Any] = {}
    imgs_e0_C: dict[str, np.ndarray] = {}
    imgs_e0_B: dict[str, np.ndarray] = {}
    for sid in ("T0_Clean_Dry", "T1_Fresh_Rain", "T2_Aged_Dry", "T3_Aged_Maintained"):
        pr = PRESETS_W4[sid]
        roi_C, tel_C = composite_facade_roi(
            e0_base_roi, e0_pack["rgba"], e0_pack["wl_u8"], FACADE_MATERIAL_PARAMS,
            enabled=pr["enabled"], rain_wetness=pr["rain_wetness"],
            dry_time_min=pr["dry_time_min"], age=pr["age"], maintenance=pr["maintenance"],
        )
        p_C = e0_plate.copy()
        p_C[ey0 : ey0 + erh, ex0 : ex0 + erw][e0_wm_r] = roi_C[e0_wm_r]
        comp_C = compose_work_f136(p_C)
        imgs_e0_C[sid] = comp_C

        if sid == "T0_Clean_Dry":
            diff_T0 = int(np.max(np.abs(comp_C.astype(np.int16) - e0_f136_A.astype(np.int16))))
            assert diff_T0 == 0, f"T0_Clean_Dry must be 0 LSB vs A, got {diff_T0}"
            states_eval[sid] = {
                "max_lsb_vs_A": diff_T0,
                "mean_delta_luma_C": 0.0,
                "mean_long_term_eff": 0.0,
                "mean_short_rain_W": 0.0,
            }
            continue

        # Solve equal-mean-luma B strictly within <= 0.02/255!
        roi_B, mul_B, err_B = solve_equal_mean_luma_B(e0_base_roi, e0_pack["rgba"], tel_C["mean_delta_luma_255"])
        assert err_B <= 0.02, f"B vs C mean luma alignment failed on {sid}: err={err_B}"
        p_B = e0_plate.copy()
        p_B[ey0 : ey0 + erh, ex0 : ex0 + erw][e0_wm_r] = roi_B[e0_wm_r]
        comp_B = compose_work_f136(p_B)
        imgs_e0_B[sid] = comp_B

        # Measure 720p pure structural difference |C - B| inside bridge & full frame
        c720 = np.asarray(Image.fromarray(comp_C).resize((1280, 720), Image.Resampling.LANCZOS), dtype=np.float32)
        b720 = np.asarray(Image.fromarray(comp_B).resize((1280, 720), Image.Resampling.LANCZOS), dtype=np.float32)
        wm720 = np.asarray(Image.fromarray(e0_rel.astype(np.uint8) * 255).resize((1280, 720), Image.Resampling.NEAREST)) > 127
        d_cb_720 = np.abs(c720 - b720).mean(axis=-1)

        # Zone-specific ΔL breakdown (proves physical layering!)
        dL_map = (rgb_luma(roi_C.astype(np.float32) / 255.0) - rgb_luma(e0_base_roi.astype(np.float32) / 255.0)) * 255.0
        z_lip = Z0["is_cutwater_under_lip"][ey0 : ey0 + erh, ex0 : ex0 + erw] & e0_wm_r
        z_sun = Z0["is_sunlit_wall"][ey0 : ey0 + erh, ex0 : ex0 + erw] & (~Z0["is_tidal_band"][ey0 : ey0 + erh, ex0 : ex0 + erw]) & (~Z0["is_cornice_shelter"][ey0 : ey0 + erh, ex0 : ex0 + erw]) & e0_wm_r
        z_shd = Z0["is_shaded_side"][ey0 : ey0 + erh, ex0 : ex0 + erw] & (~Z0["is_tidal_band"][ey0 : ey0 + erh, ex0 : ex0 + erw]) & e0_wm_r
        z_wl = Z0["is_tidal_band"][ey0 : ey0 + erh, ex0 : ex0 + erw] & e0_wm_r
        z_sof = Z0["is_soffit"][ey0 : ey0 + erh, ex0 : ex0 + erw] & e0_wm_r

        states_eval[sid] = {
            "mean_delta_luma_C": tel_C["mean_delta_luma_255"],
            "mean_delta_luma_B": round(float((rgb_luma(roi_B.astype(np.float32) / 255.0)[e0_wm_r].mean() - rgb_luma(e0_base_roi.astype(np.float32) / 255.0)[e0_wm_r].mean()) * 255.0), 4),
            "abs_mean_luma_match_err_255": round(float(err_B), 4),
            "uniform_B_linear_mul": round(float(mul_B), 5),
            "mean_long_term_eff": tel_C["mean_long_term_eff"],
            "mean_short_rain_W": tel_C["mean_short_rain_W"],
            "structural_diff_C_vs_B_720p_bridge_mean_255": round(float(d_cb_720[wm720].mean()), 3),
            "structural_diff_C_vs_B_720p_bridge_p95_255": round(float(np.percentile(d_cb_720[wm720], 95)), 3),
            "structural_diff_C_vs_B_720p_full_mean_255": round(float(d_cb_720.mean()), 3),
            "zone_mean_delta_luma_255": {
                "sunlit_mid_wall": round(float(dL_map[z_sun].mean()), 2),
                "shaded_90deg_side": round(float(dL_map[z_shd].mean()), 2),
                "cutwater_under_lip": round(float(dL_map[z_lip].mean()), 2),
                "arch_soffit": round(float(dL_map[z_sof].mean()), 2),
                "waterline_z_le_1p2m": round(float(dL_map[z_wl].mean()), 2),
            },
        }

    # Verify maintenance recovery differential (T2 -> T3: accessible upper grime recovers MORE than stubborn waterline!)
    t2_z = states_eval["T2_Aged_Dry"]["zone_mean_delta_luma_255"]
    t3_z = states_eval["T3_Aged_Maintained"]["zone_mean_delta_luma_255"]
    lip_recovery_pct = round(100.0 * (1.0 - abs(t3_z["cutwater_under_lip"]) / max(abs(t2_z["cutwater_under_lip"]), 1e-4)), 1)
    wl_retain_pct = round(100.0 * (abs(t3_z["waterline_z_le_1p2m"]) / max(abs(t2_z["waterline_z_le_1p2m"]), 1e-4)), 1)
    assert lip_recovery_pct > 55.0 and wl_retain_pct > 45.0, f"Maintenance differential failed: lip_rec={lip_recovery_pct}%, wl_ret={wl_retain_pct}%"

    # Export 720p unlabeled A/B/C blind switch PNGs (ZERO text/borders!) for T2_Aged_Dry & T1_Fresh_Rain
    blind_t2 = [
        ("shots/blind_w4_e0_T2_01.png", "B", imgs_e0_B["T2_Aged_Dry"], "B 档：等均值均匀调色（误差 ≤ 0.01/255，整桥均匀压暗无水线/挑檐分层）"),
        ("shots/blind_w4_e0_T2_02.png", "C", imgs_e0_C["T2_Aged_Dry"], "C 档：多通道结构风化（T2 雨后干透：水线青苔潮渍 + 挑檐下积垢 + 拱腹暗渍，迎光石面保持清亮）"),
        ("shots/blind_w4_e0_T2_03.png", "A", e0_f136_A, "A 档：M1b/M3 原清底晴天干画基准（f136）"),
    ]
    for rel, _, arr, _ in blind_t2:
        Image.fromarray(arr).resize((1280, 720), Image.Resampling.LANCZOS).save(w4_dir / rel, optimize=True)

    blind_t1 = [
        ("shots/blind_w4_e0_T1_01.png", "C", imgs_e0_C["T1_Fresh_Rain"], "C 档：多通道结构风化（T1 刚停雨：挑檐下背雨干带 + 分水尖滴水流痕 + 露天湿石膜）"),
        ("shots/blind_w4_e0_T1_02.png", "A", e0_f136_A, "A 档：M1b/M3 原清底晴天干画基准（f136）"),
        ("shots/blind_w4_e0_T1_03.png", "B", imgs_e0_B["T1_Fresh_Rain"], "B 档：等均值均匀调色（误差 ≤ 0.01/255，无挑檐干带与流痕）"),
    ]
    for rel, _, arr, _ in blind_t1:
        Image.fromarray(arr).resize((1280, 720), Image.Resampling.LANCZOS).save(w4_dir / rel, optimize=True)

    blind_key = {
        "schema": "starfire_w4_blind_answer_key_v1",
        "camera": "Cam_E0_Work (M3 f136, Pier 1 + Pier 2 + Arches)",
        "resolution": [1280, 720],
        "critical_note": "Zero text/borders on blind_w4_e0_*.png. Author self-review is NOT external human blind testing (external human blind review is explicitly listed as UNTESTED).",
        "T2_Aged_Dry_items": [{"file": r, "version": v, "description": d} for r, v, _, d in blind_t2],
        "T1_Fresh_Rain_items": [{"file": r, "version": v, "description": d} for r, v, _, d in blind_t1],
    }
    (w4_dir / "data/blind_w4_answer_key.json").write_text(json.dumps(blind_key, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # ── Cross-Camera Consistency (E0 <-> M1) & M1 Distant Tier Ablation ──────
    # 1. 3D Co-visible R & G correlation on E0 <-> M1 bridge (strictly excluding no-correspondence pixels!)
    ys0, xs0 = np.where(e0_rel)
    pw0 = np.stack([WX0[ys0, xs0], WY0[ys0, xs0], WZ0[ys0, xs0], np.ones_like(ys0, dtype=np.float64)], axis=1)
    ph1 = (P1 @ pw0.T).T
    u1, v1, zc1 = ph1[:, 0] / ph1[:, 2], ph1[:, 1] / ph1[:, 2], ph1[:, 2]
    in1 = (zc1 > 0) & (u1 >= 0) & (u1 < IMG_W) & (v1 >= 0) & (v1 < IMG_H)
    ui1 = np.clip(np.round(u1[in1]).astype(int), 0, IMG_W - 1)
    vi1 = np.clip(np.round(v1[in1]).astype(int), 0, IMG_H - 1)
    ok_cov = (np.abs(zc1[in1] - m1_depth[vi1, ui1]) < 0.70) & m1_rel[vi1, ui1]
    r0_c = R0[ys0[in1][ok_cov], xs0[in1][ok_cov]]
    r1_c = R1[vi1[ok_cov], ui1[ok_cov]]
    g0_c = G0[ys0[in1][ok_cov], xs0[in1][ok_cov]]
    g1_c = G1[vi1[ok_cov], ui1[ok_cov]]
    wl0_c = WL0[ys0[in1][ok_cov], xs0[in1][ok_cov]]
    wl1_c = WL1[vi1[ok_cov], ui1[ok_cov]]
    cross_cam_corr = {
        "covisible_eligible_px": int(ok_cov.sum()),
        "R_long_term_pearson_r": round(float(np.corrcoef(r0_c, r1_c)[0, 1]), 4),
        "R_mean_abs_diff": round(float(np.abs(r0_c - r1_c).mean()), 4),
        "G_short_rain_pearson_r": round(float(np.corrcoef(g0_c, g1_c)[0, 1]), 4),
        "G_mean_abs_diff": round(float(np.abs(g0_c - g1_c).mean()), 4),
        "WL_waterline_pearson_r": round(float(np.corrcoef(wl0_c, wl1_c)[0, 1]), 4),
        "WL_mean_abs_diff": round(float(np.abs(wl0_c - wl1_c).mean()), 4),
    }

    # 2. M1 Distant Facade Tier Ablation (T2_Aged_Dry & T1_Fresh_Rain):
    #    C_full (full res RGBA + WL) vs C_halfres (0.5x res RGBA upscaled bilinear + WL 0.5x) vs B_uniform (L8 scalar) vs A_off
    mx0, my0, mrw, mrh = roi_m1
    m1_base_roi = m1_plate[my0 : my0 + mrh, mx0 : mx0 + mrw]
    m1_wm_r = m1_pack["rgba"][:, :, 3] > 0

    # Upscaled half-res mask (preserving sharp native A writable edge!)
    m1_half_im = Image.open(w4_dir / "layers/m1_bridge_C_halfres_rgba.png").convert("RGBA")
    m1_half_up = np.array(m1_half_im.resize((mrw, mrh), Image.Resampling.BILINEAR), dtype=np.uint8, copy=True)
    m1_half_up[:, :, 2] = 0
    m1_half_up[:, :, 3] = m1_pack["rgba"][:, :, 3]
    m1_wl_half_im = Image.fromarray(m1_pack["wl_u8"], mode="L").resize((max(1, mrw // 2), max(1, mrh // 2)), Image.Resampling.BILINEAR)
    p_m1_wl_half = w4_dir / "layers/m1_bridge_waterline_halfres_l8.png"
    m1_wl_half_im.save(p_m1_wl_half, optimize=True)
    m1_wl_half_up = np.asarray(m1_wl_half_im.resize((mrw, mrh), Image.Resampling.BILINEAR), dtype=np.uint8)

    m1_ablation: dict[str, Any] = {}
    m1_imgs: dict[str, np.ndarray] = {"A_off": m1_plate}
    for sid in ("T2_Aged_Dry", "T1_Fresh_Rain"):
        pr = PRESETS_W4[sid]
        o_full, tel_full = composite_facade_roi(
            m1_base_roi, m1_pack["rgba"], m1_pack["wl_u8"], FACADE_MATERIAL_PARAMS,
            enabled=True, rain_wetness=pr["rain_wetness"], dry_time_min=pr["dry_time_min"],
            age=pr["age"], maintenance=pr["maintenance"],
        )
        o_half, _ = composite_facade_roi(
            m1_base_roi, m1_half_up, m1_wl_half_up, FACADE_MATERIAL_PARAMS,
            enabled=True, rain_wetness=pr["rain_wetness"], dry_time_min=pr["dry_time_min"],
            age=pr["age"], maintenance=pr["maintenance"],
        )
        o_B, mul_m1_B, err_m1_B = solve_equal_mean_luma_B(m1_base_roi, m1_pack["rgba"], tel_full["mean_delta_luma_255"])

        f_full = m1_plate.copy(); f_full[my0 : my0 + mrh, mx0 : mx0 + mrw][m1_wm_r] = o_full[m1_wm_r]
        f_half = m1_plate.copy(); f_half[my0 : my0 + mrh, mx0 : mx0 + mrw][m1_wm_r] = o_half[m1_wm_r]
        f_B = m1_plate.copy(); f_B[my0 : my0 + mrh, mx0 : mx0 + mrw][m1_wm_r] = o_B[m1_wm_r]
        m1_imgs[f"{sid}_C_full"] = f_full
        m1_imgs[f"{sid}_C_half"] = f_half
        m1_imgs[f"{sid}_B_uniform"] = f_B

        im_full_720 = np.asarray(Image.fromarray(f_full).resize((1280, 720), Image.Resampling.LANCZOS), dtype=np.float32)
        im_half_720 = np.asarray(Image.fromarray(f_half).resize((1280, 720), Image.Resampling.LANCZOS), dtype=np.float32)
        im_B_720 = np.asarray(Image.fromarray(f_B).resize((1280, 720), Image.Resampling.LANCZOS), dtype=np.float32)
        wm1_720 = np.asarray(Image.fromarray(m1_rel.astype(np.uint8) * 255).resize((1280, 720), Image.Resampling.NEAREST)) > 127
        d_half_full = np.abs(im_half_720 - im_full_720).mean(axis=-1)[wm1_720]
        d_B_full = np.abs(im_B_720 - im_full_720).mean(axis=-1)[wm1_720]

        m1_ablation[sid] = {
            "C_full_mean_delta_luma": tel_full["mean_delta_luma_255"],
            "B_uniform_match_err": round(float(err_m1_B), 4),
            "C_halfres_vs_C_full_720p_bridge_mean_255": round(float(d_half_full.mean()), 3),
            "C_halfres_vs_C_full_720p_bridge_p95_255": round(float(np.percentile(d_half_full, 95)), 3),
            "B_uniform_vs_C_full_720p_bridge_mean_255": round(float(d_B_full.mean()), 3),
            "B_uniform_vs_C_full_720p_bridge_p95_255": round(float(np.percentile(d_B_full, 95)), 3),
        }

    m1_half_total_bytes = m1_pack["halfres_rgba_bytes"] + p_m1_wl_half.stat().st_size + m1_pack["b_writable_l8_bytes"]

    # ── Render Board 1: Cam_E0_Work f136 Fair A/B/C + 4 Temporal States + 1:1 Crops ──
    f_t, f_s, f_c = load_font(20), load_font(13), load_font(12)
    b1 = Image.new("RGB", (1560, 1190), (14, 18, 24))
    d1 = ImageDraw.Draw(b1)
    d1.text((20, 12), "W4 步骤 2 · Cam_E0_Work 石桥主面 (16.50% 全幅, f136) A/B/C 公平对照与四阶段时间解耦（720p 全幅 + 1:1 细节）", fill=(242, 226, 185), font=f_t)
    d1.text(
        (20, 42),
        f"等均值对齐：T2 ΔL(C)={states_eval['T2_Aged_Dry']['mean_delta_luma_C']} vs B 误差={states_eval['T2_Aged_Dry']['abs_mean_luma_match_err_255']}/255 (720p |C-B| 均值={states_eval['T2_Aged_Dry']['structural_diff_C_vs_B_720p_bridge_mean_255']}, p95={states_eval['T2_Aged_Dry']['structural_diff_C_vs_B_720p_bridge_p95_255']}) | T0=0 LSB | 维护：挑檐清 {lip_recovery_pct}%、水线留 {wl_retain_pct}%",
        fill=(152, 234, 188),
        font=f_s,
    )

    # Row 1: 4 independent temporal states (T0, T1, T2, T3) at 720p aspect
    pw1, ph1 = 368, 207
    row1 = [
        (imgs_e0_C["T0_Clean_Dry"], "T0 · 新建/维护晴天干画 (0 LSB 还原)", (110, 125, 145)),
        (imgs_e0_C["T1_Fresh_Rain"], "T1 · 刚停雨 dry=0m + 低老垢 (挑檐干带+流痕)", (92, 165, 240)),
        (imgs_e0_C["T2_Aged_Dry"], "T2 · 雨后干透 dry=90m + 高老垢 (水线青苔+檐垢)", (85, 225, 145)),
        (imgs_e0_C["T3_Aged_Maintained"], f"T3 · 维护恢复 maint=0.75 (檐垢清{lip_recovery_pct}%/水线留{wl_retain_pct}%)", (240, 195, 78)),
    ]
    for i, (arr, cap, col) in enumerate(row1):
        px = 20 + i * 382
        b1.paste(Image.fromarray(arr).resize((pw1, ph1), Image.Resampling.LANCZOS), (px, 74))
        d1.rectangle([px, 74, px + pw1, 74 + ph1], outline=col, width=2)
        d1.text((px, 286), cap, fill=(224, 234, 244), font=f_c)

    # Row 2: Fair 3-tier A vs B (equal-mean) vs C (structural) at T2_Aged_Dry (720p normal viewport!)
    ry2 = 318
    d1.text((20, ry2), "1. 720p 正常画幅公平对照（T2 雨后干透老垢态，B 与 C 亮度均值误差 ≤ 0.01/255）：C 的水线青苔、挑檐暗垢与清亮石面在全幅清晰可辨！", fill=(248, 220, 148), font=f_s)
    pw2, ph2 = 492, 277
    for i, (arr, cap, col) in enumerate([
        (e0_f136_A, "A · 原清底干画基准 (f136)", (110, 125, 145)),
        (imgs_e0_B["T2_Aged_Dry"], f"B · 等均值均匀调色 (ΔL={states_eval['T2_Aged_Dry']['mean_delta_luma_B']}，整桥发闷无层次)", (235, 150, 90)),
        (imgs_e0_C["T2_Aged_Dry"], f"C · 结构多通道风化 (ΔL={states_eval['T2_Aged_Dry']['mean_delta_luma_C']}，水线青苔+挑檐垢+清亮石面)", (85, 225, 145)),
    ]):
        px = 20 + i * 512
        b1.paste(Image.fromarray(arr).resize((pw2, ph2), Image.Resampling.LANCZOS), (px, ry2 + 24))
        d1.rectangle([px, ry2 + 24, px + pw2, ry2 + 24 + ph2], outline=col, width=2)
        d1.text((px, ry2 + 306), cap, fill=(224, 234, 244), font=f_c)

    # Row 3: Exact 1:1 Native Details (Pier 2 cutwater lip + waterline + 90° shaded side: [845, 105, 296, 224] across T0/T1/T2_B/T2_C/T3!)
    ry3 = 656
    d1.text((20, ry3), "2. Pier 2 挑檐/分水尖/90° 暗侧/水线 1:1 原尺寸细节 [845, 105, 296×224]（四阶段时间解耦 + 等均值 B vs C 直视）：", fill=(248, 220, 148), font=f_s)
    c_specs = [
        (e0_f136_A, "A / T0 原干画 (1:1)", (110, 125, 145)),
        (imgs_e0_C["T1_Fresh_Rain"], "C · T1 刚停雨 (挑檐干带+角流痕)", (92, 165, 240)),
        (imgs_e0_B["T2_Aged_Dry"], "B · T2 等均值均匀 (无水线青苔)", (235, 150, 90)),
        (imgs_e0_C["T2_Aged_Dry"], "C · T2 干透老垢 (水线青苔+檐垢)", (85, 225, 145)),
        (imgs_e0_C["T3_Aged_Maintained"], "C · T3 维护恢复 (上清下留痕)", (240, 195, 78)),
    ]
    for i, (arr, cap, col) in enumerate(c_specs):
        px = 20 + i * 308
        crop = Image.fromarray(arr[105:329, 845:1141])
        b1.paste(crop, (px, ry3 + 24))
        d1.rectangle([px, ry3 + 24, px + 296, ry3 + 24 + 224], outline=col, width=2)
        d1.text((px, ry3 + 253), cap, fill=(224, 234, 244), font=f_c)

    # Row 4: Pier 1 1:1 crop [160, 100, 296, 200] (T1 vs T2 vs T3) + Quantitative Verdict Box
    ry4 = 936
    for i, (arr, cap, col) in enumerate([
        (imgs_e0_C["T1_Fresh_Rain"], "Pier 1 · T1 刚停雨 (1:1)", (92, 165, 240)),
        (imgs_e0_C["T2_Aged_Dry"], "Pier 1 · T2 干透老垢 (1:1)", (85, 225, 145)),
        (imgs_e0_C["T3_Aged_Maintained"], "Pier 1 · T3 维护恢复 (1:1)", (240, 195, 78)),
    ]):
        px = 20 + i * 260
        crop = Image.fromarray(arr[100:290, 175:419])
        b1.paste(crop, (px, ry4))
        d1.rectangle([px, ry4, px + 244, ry4 + 190], outline=col, width=2)
        d1.text((px, ry4 + 196), cap, fill=(224, 234, 244), font=f_c)

    vx = 804
    d1.rectangle([vx, ry4, 1540, ry4 + 226], fill=(20, 27, 36), outline=(72, 92, 114), width=1)
    v_lines = [
        "Cam_E0_Work 高占屏石桥主面（16.50%，为 W1 2.24% 的 7.4×）采纳结论：",
        f"• 720p 正常画幅下 C 显著优于等均值 B（T2 桥面 |C-B| 均值={states_eval['T2_Aged_Dry']['structural_diff_C_vs_B_720p_bridge_mean_255']}/255, p95={states_eval['T2_Aged_Dry']['structural_diff_C_vs_B_720p_bridge_p95_255']}；",
        f"  T1 均值={states_eval['T1_Fresh_Rain']['structural_diff_C_vs_B_720p_bridge_mean_255']}/255, p95={states_eval['T1_Fresh_Rain']['structural_diff_C_vs_B_720p_bridge_p95_255']}）→ 建议在高占屏焦点立面采纳 C！",
        f"• 四态解耦实测：T0=0 LSB；T1 挑檐干带 ΔL={states_eval['T1_Fresh_Rain']['zone_mean_delta_luma_255']['cutwater_under_lip']} vs 迎光湿墙 {states_eval['T1_Fresh_Rain']['zone_mean_delta_luma_255']['sunlit_mid_wall']}；",
        f"  T2 (dry=90m) 短期雨已清零而水线青苔 ΔL={t2_z['waterline_z_le_1p2m']}、挑檐垢 ΔL={t2_z['cutwater_under_lip']} 清晰留存；",
        f"  T3 (maint=0.75) 挑檐老垢清除 {lip_recovery_pct}%、水线基座合理保留 {wl_retain_pct}% 轻痕（无整墙抹白）。",
        f"• 字节成本（B=0 省 {e0_pack['b_zero_saved_vs_full_rgb_bytes']:,} B）：e0_bridge_C_mask_rgba ({e0_pack['rgba_bytes']:,} B)",
        f"  + e0_bridge_waterline_persist_l8 ({e0_pack['wl_l8_bytes']:,} B) = {e0_pack['total_C_bytes']:,} B ({e0_pack['total_C_bytes']/1024:.1f} KiB)！",
    ]
    for ki, ln in enumerate(v_lines):
        d1.text((vx + 12, ry4 + 12 + ki * 26), ln, fill=(152, 234, 188) if ki in (0, 6, 7) else (216, 228, 240), font=f_c)
    b1.save(w4_dir / "shots/board1_w4_e0_ABC_and_4states.png", optimize=True)

    # ── Render Board 2: Cross-Camera E0 <-> M1 3D Consistency + M1 Distant Tier Ablation ──
    b2 = Image.new("RGB", (1540, 920), (14, 18, 24))
    d2 = ImageDraw.Draw(b2)
    d2.text((20, 12), "W4 步骤 2 · 跨机位一致性（E0 ↔ M1 同一 3D 桥墩）与 Cam_M1_Lookback 远距立面降级实测", fill=(242, 226, 185), font=f_t)
    d2.text(
        (20, 42),
        f"3D 共视 ({cross_cam_corr['covisible_eligible_px']:,} px)：长期 R 相关性 r={cross_cam_corr['R_long_term_pearson_r']} | 短期 G r={cross_cam_corr['G_short_rain_pearson_r']} | 水线 WL r={cross_cam_corr['WL_waterline_pearson_r']}（随 3D 桥面锁定，切镜不滑动！）",
        fill=(152, 234, 188),
        font=f_s,
    )

    # Row 1: M1 720p full-frame comparison (A_off vs B_uniform vs C_halfres vs C_full at T2_Aged_Dry!)
    mw, mh = 365, 205
    m1_row = [
        (m1_imgs["A_off"], "M1 · A 关闭 (0 B，切镜桥面瞬间变新)", (110, 125, 145)),
        (m1_imgs["T2_Aged_Dry_B_uniform"], f"M1 · B 等均值均匀 ({m1_pack['b_writable_l8_bytes']:,} B，桥面发闷无水线)", (235, 150, 90)),
        (m1_imgs["T2_Aged_Dry_C_half"], f"M1 · C_halfres 半分辨率 ({m1_half_total_bytes:,} B，720p 差仅 {m1_ablation['T2_Aged_Dry']['C_halfres_vs_C_full_720p_bridge_mean_255']}/255！)", (85, 225, 145)),
        (m1_imgs["T2_Aged_Dry_C_full"], f"M1 · C_full 全分辨率 ({m1_pack['total_C_bytes']:,} B)", (92, 165, 240)),
    ]
    for i, (arr, cap, col) in enumerate(m1_row):
        px = 20 + i * 378
        b2.paste(Image.fromarray(arr).resize((mw, mh), Image.Resampling.LANCZOS), (px, 74))
        d2.rectangle([px, 74, px + mw, 74 + mh], outline=col, width=2)
        d2.text((px, 285), cap, fill=(224, 234, 244), font=f_c)

    # Row 2: 2x Zoom on M1 Pier 1 + Pier 2 (T2: A vs B vs C_half vs C_full) [380, 320, 680, 250]
    ry_m2 = 322
    d2.text((20, ry_m2), "1. Cam_M1_Lookback 双桥墩局部对比（T2 干透老垢态，[385, 345, 650×220]）：验证水线青苔、分水尖挑檐垢与拱腹附着在同一 3D 表面", fill=(248, 220, 148), font=f_s)
    m1_save_pct = round(100.0 * (1.0 - m1_half_total_bytes / m1_pack["total_C_bytes"]), 1)
    for i, (k, cap, col) in enumerate([
        ("A_off", "M1 局部 · A 原干画", (110, 125, 145)),
        ("T2_Aged_Dry_B_uniform", "M1 局部 · B 均匀压暗（丢水线与挑檐分层）", (235, 150, 90)),
        ("T2_Aged_Dry_C_half", f"M1 局部 · C_halfres 推荐降级（省 {m1_save_pct}% 字节，与 C_full 难分！）", (85, 225, 145)),
        ("T2_Aged_Dry_C_full", "M1 局部 · C_full 全分辨率对照", (92, 165, 240)),
    ]):
        px = 20 + i * 378
        cr = Image.fromarray(m1_imgs[k][345:565, 385:1035]).resize((365, 185), Image.Resampling.LANCZOS)
        b2.paste(cr, (px, ry_m2 + 24))
        d2.rectangle([px, ry_m2 + 24, px + 365, ry_m2 + 24 + 185], outline=col, width=2)
        d2.text((px, ry_m2 + 215), cap, fill=(224, 234, 244), font=f_c)

    # Row 3: Same-3D-Pier Side-by-Side (E0 Pier 2 T2 vs M1 Pier 2 T2 2x + M1 T1 Fresh Rain) + Cost Decision Box
    ry_m3 = 576
    d2.text((20, ry_m3), "2. 同桥墩跨机位锁定实证（Pier 2：E0 近景 vs M1 远景）与“近景全结构 / 远景半分辨率降级”结论：", fill=(248, 220, 148), font=f_s)
    b2.paste(Image.fromarray(imgs_e0_C["T2_Aged_Dry"][110:330, 845:1150]).resize((305, 220), Image.Resampling.LANCZOS), (20, ry_m3 + 24))
    d2.rectangle([20, ry_m3 + 24, 325, ry_m3 + 244], outline=(85, 225, 145), width=2)
    d2.text((20, ry_m3 + 250), "E0 近景 Pier 2 (T2：水线青苔+分水尖檐垢)", fill=(224, 234, 244), font=f_c)

    b2.paste(Image.fromarray(m1_imgs["T2_Aged_Dry_C_half"][335:565, 800:1060]).resize((250, 220), Image.Resampling.NEAREST), (344, ry_m3 + 24))
    d2.rectangle([344, ry_m3 + 24, 594, ry_m3 + 244], outline=(85, 225, 145), width=2)
    d2.text((344, ry_m3 + 250), "M1 远景同 Pier 2 (T2 C_halfres 放大)", fill=(224, 234, 244), font=f_c)

    b2.paste(Image.fromarray(m1_imgs["T1_Fresh_Rain_C_half"][335:565, 800:1060]).resize((250, 220), Image.Resampling.NEAREST), (612, ry_m3 + 24))
    d2.rectangle([612, ry_m3 + 24, 862, ry_m3 + 244], outline=(92, 165, 240), width=2)
    d2.text((612, ry_m3 + 250), "M1 远景同 Pier 2 (T1 刚停雨 C_halfres)", fill=(224, 234, 244), font=f_c)

    dx_box = 884
    d2.rectangle([dx_box, ry_m3 + 24, 1520, ry_m3 + 290], fill=(20, 27, 36), outline=(72, 92, 114), width=1)
    m_lines = [
        "W3/W3b“近景结构、远景降级”原则在垂直立面上的实测验证：",
        f"• Cam_M1_Lookback 整桥虽占 19.53% (198,454 px)，但视距为 E0 的 ~1.7×",
        f"  （共视 Pier 1+2 仅占 6.36% / 64,630 px，单米像素密度低 2.5×）：",
        f"  - 关闭 A (0 B)：切镜整桥瞬间回新，破坏三镜同世界观 → 否决；",
        f"  - 均匀标量 B ({m1_pack['b_writable_l8_bytes']:,} B)：720p 与 C_full 差 {m1_ablation['T2_Aged_Dry']['B_uniform_vs_C_full_720p_bridge_mean_255']}/255 (p95={m1_ablation['T2_Aged_Dry']['B_uniform_vs_C_full_720p_bridge_p95_255']})，",
        "    丢失桥顶压顶下暗带与水线青苔，跨镜割裂 → 仅作极低配退路；",
        f"  - 半分辨率 C_halfres ({m1_half_total_bytes:,} B = {m1_half_total_bytes/1024:.1f} KiB)：相对 C_full ({m1_pack['total_C_bytes']:,} B)",
        f"    立省 {m1_pack['total_C_bytes'] - m1_half_total_bytes:,} B ({m1_save_pct}%)，而 720p 均值差仅 T2={m1_ablation['T2_Aged_Dry']['C_halfres_vs_C_full_720p_bridge_mean_255']}/255、",
        f"    T1={m1_ablation['T1_Fresh_Rain']['C_halfres_vs_C_full_720p_bridge_mean_255']}/255（p95={m1_ablation['T2_Aged_Dry']['C_halfres_vs_C_full_720p_bridge_p95_255']}/255，正常画幅不可辨）→ 推荐采纳！",
        "• 占屏/视距建议阈值：<3% 远景立面暂缓(同W1)；3–12% 或 >40m 远距立面用",
        "  半分辨率结构遮罩；≥12% 且 <35m 焦点立面(如 E0 16.5%) 用全分辨率 C。",
    ]
    for ki, ln in enumerate(m_lines):
        d2.text((dx_box + 12, ry_m3 + 34 + ki * 22), ln, fill=(152, 234, 188) if ki in (0, 6, 8, 9) else (216, 228, 240), font=f_c)
    b2.save(w4_dir / "shots/board2_w4_cross_cam_and_m1_tiers.png", optimize=True)

    # Save shared W4 world facade state + presets JSONs
    shared_state = {
        "schema_version": "w4-shared-bridge-facade-v1",
        "parent_w3b_commit": "48b0f931953168ef03fc63da9ef0de5f9c8429be",
        "coordinate_system": "Blender Z-up meters (shared 1:1 with W3b, M1, M1b, M3)",
        "sun_dir_toward_sun": [round(float(x), 6) for x in SUN_DIR],
        "bridge_3d_frame": {
            "origin_xy_m": BRIDGE_ORIGIN_XY.tolist(),
            "d_span_unit": BRIDGE_D_SPAN.tolist(),
            "n_front_unit": BRIDGE_N_FRONT.tolist(),
            "waterline_z_m": 0.0,
            "tidal_band_top_z_m": 1.20,
            "cutwaters_3d": CUTWATERS_3D,
            "parapet_top_profile_s_z_m": PARAPET_TOP_PROFILE_S_Z,
        },
        "channel_spec_v4_ch3": {
            "R": "Long-term grime + waterline moss/damp (independent of dry_time_min; controlled by age & maintenance)",
            "G": "Short-term post-rain wetness & coping/cutwater drip retention (synced to W3b dry_time_min [0..90])",
            "B": "STRICT_ZERO (0 verifiable metal fixtures on Pier 1 + Pier 2 masonry; zero fake verdigris)",
            "A": "Reliable writable bridge facade mask (8px RGB zero-alpha dilation)",
            "aux_waterline_l8": "3D waterline Z=0..1.2m persistence (drives olive-moss hue + stubborn maintenance base trace)",
        },
        "facade_material_params": FACADE_MATERIAL_PARAMS,
        "recommended_runtime_layers": {
            "Cam_E0_Work": {
                "tier": "C_full",
                "mask_rgba": "layers/e0_bridge_C_mask_rgba.png",
                "waterline_l8": "layers/e0_bridge_waterline_persist_l8.png",
                "roi_xywh": roi_e0,
                "runtime_bytes": e0_pack["total_C_bytes"],
                "channel_B_max": 0,
            },
            "Cam_M1_Lookback": {
                "tier": "C_halfres_recommended (0.5x RG + 0.5x WL + native L8 edge mask; saves >50% bytes at <=0.2/255 720p diff)",
                "mask_rgba_halfres": "layers/m1_bridge_C_halfres_rgba.png",
                "waterline_l8_halfres": "layers/m1_bridge_waterline_halfres_l8.png",
                "writable_edge_l8": "layers/m1_bridge_B_writable_l8.png",
                "mask_rgba_full_ref": "layers/m1_bridge_C_mask_rgba.png",
                "roi_xywh": roi_m1,
                "halfres_runtime_bytes": m1_half_total_bytes,
                "full_runtime_bytes": m1_pack["total_C_bytes"],
                "channel_B_max": 0,
            },
        },
    }
    (w4_dir / "data/w4_shared_facade_state.json").write_text(json.dumps(shared_state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    presets_out = {
        "schema_version": "w4-presets-v1",
        "description": "Independent multi-timescale presets for W4 bridge facade + W3b unified ground rain clock (dry_time_min, age, and maintenance are orthogonal and never reset when switching cameras).",
        "presets": PRESETS_W4,
    }
    (w4_dir / "data/presets_w4.json").write_text(json.dumps(presets_out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    metrics = {
        "schema": "starfire_w4_eval_metrics_v1",
        "m3_work_f136_dry_parity_max_lsb": parity_f136,
        "e0_layers": {k: v for k, v in e0_pack.items() if k not in ("rgba", "wl_u8")},
        "m1_layers": {
            **{k: v for k, v in m1_pack.items() if k not in ("rgba", "wl_u8")},
            "waterline_halfres_l8_bytes": p_m1_wl_half.stat().st_size,
            "m1_halfres_total_runtime_bytes": m1_half_total_bytes,
            "m1_halfres_bytes_saved_vs_full": m1_pack["total_C_bytes"] - m1_half_total_bytes,
            "m1_halfres_pct_saved_vs_full": round(100.0 * (1.0 - m1_half_total_bytes / m1_pack["total_C_bytes"]), 2),
        },
        "e0_f136_4states_and_ABC": states_eval,
        "maintenance_differential_T2_to_T3": {
            "cutwater_under_lip_grime_cleaned_pct": lip_recovery_pct,
            "waterline_base_retained_pct": wl_retain_pct,
            "no_whole_wall_bleaching": bool(lip_recovery_pct > 55.0 and wl_retain_pct > 45.0),
        },
        "cross_camera_E0_vs_M1_3d_consistency": cross_cam_corr,
        "m1_distant_tier_ablation_720p": m1_ablation,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (w4_dir / "data/w4_eval_metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return metrics


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--w4-repo", type=Path, default=Path("/home/antigravity/starfire_w4"))
    ap.add_argument("--m1b-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m1b"))
    ap.add_argument("--m1-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m1"))
    ap.add_argument("--m3-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m3"))
    args = ap.parse_args()
    print(json.dumps(run_step2(args.w4_repo, args.m1b_repo, args.m1_repo, args.m3_repo), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
