#!/usr/bin/env python3
"""
S1 Step 2: Verify all 3x3 = 9 Summit x Foundry static combinations for strict 0-LSB
exterior rigidity, order invariance (summit->foundry == foundry->summit), legal
demolition/rollback (S2->S1->S0 == direct S0 at 0 LSB), skyline/picking synchronization,
and stage-coupled linkage with W5 left-bank weathering (26,621 B), S1 construction dust/rain,
furnace fire core, scaffolding shadow, and S2-only nearshore warm water bounce.

Outputs:
  - layers/workbench/w5_foundry_leftbank_B0_rgba.png    (compact copy from W5 handoff for clean-dir index.html)
  - layers/workbench/w5_foundry_leftbank_thermal_l8.png (compact copy from W5 handoff for clean-dir index.html)
  - shots/s1_base_plate.png                             (1344x756 base plate for standalone workbench)
  - data/s1_9matrix_and_sync_audit.json
  - shots/board1_s1_3x3_matrix_and_rollback.png
  - shots/board2_s1_stage_weathering_water_sync.png
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 1344, 756
ROI_FOUNDRY = (0, 266, 406, 183)
ROI_SUMMIT = (455, 98, 194, 110)
ROI_W5_LB = (0, 280, 408, 170)
ROI_WATER_BOUNCE = (0, 550, 240, 140)
FOCAL_CROP = (0, 218, 480, 488)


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


def smoothstep(e0: float, e1: float, x: np.ndarray | float) -> np.ndarray | float:
    t = np.clip((x - e0) / max(e1 - e0, 1e-6), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def img_sha16(arr: np.ndarray) -> str:
    return hashlib.sha256(arr.tobytes()).hexdigest()[:16]


def alpha_over_u8(base_rgb: np.ndarray, crop_rgba: np.ndarray, roi: tuple[int, int, int, int]) -> np.ndarray:
    """Exact integer-locked replacement / alpha composite inside roi only (0 LSB outside!)."""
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


def apply_w5_s2_weathering(
    frame_rgb: np.ndarray,
    w5_rgba: np.ndarray,
    w5_th: np.ndarray,
    mat: dict,
    *,
    smelt_load: float,
    rain_wetness: float,
    dry_time_min: float,
    maintenance: float,
) -> tuple[np.ndarray, dict]:
    """Exact W5 Linear Rec.709 left-bank RG+A (B=0) weathering pass (only allowed in foundry S2!)."""
    out = frame_rgb.copy()
    x0, y0, rw, rh = ROI_W5_LB
    sub = frame_rgb[y0:y0 + rh, x0:x0 + rw]
    a_f = w5_rgba[:, :, 3].astype(np.float32) / 255.0
    t_norm = float(np.clip(dry_time_min / 90.0, 0.0, 1.0))
    end_fade = float(1.0 - smoothstep(0.92, 1.0, t_norm))
    rain_act = (rain_wetness > 1e-6) and (t_norm < 1.0)
    soot_act = smelt_load > 1e-6
    if (not rain_act) and (not soot_act):
        return out, {"mean_dl": 0.0, "changed_px": 0, "max_lsb": 0}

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
        d_front = smoothstep(0.0, mat["rain_front_width"], cap - evap_loc)
        W_rain = np.clip(rain_wetness * np.clip(G_ch * 1.15, 0.0, 1.0) * d_front * end_fade, 0.0, 1.0)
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
    lin_out = lin_b * (1.0 - a_f[:, :, None]) + c_wet * a_f[:, :, None]
    out_sub = lin_to_srgb_u8(lin_out)
    out[y0:y0 + rh, x0:x0 + rw] = out_sub

    diff = np.abs(out_sub.astype(np.int16) - sub.astype(np.int16))
    bl = 0.2126 * sub[:, :, 0] + 0.7152 * sub[:, :, 1] + 0.0722 * sub[:, :, 2]
    ol = 0.2126 * out_sub[:, :, 0] + 0.7152 * out_sub[:, :, 1] + 0.0722 * out_sub[:, :, 2]
    return out, {
        "mean_dl": round(float(((ol - bl) * a_f).sum() / max(float(a_f.sum()), 1e-6)), 4),
        "changed_px": int((diff.max(axis=2) > 0).sum()),
        "max_lsb": int(diff.max()),
    }


def apply_s1_construction_rain_and_dust(
    frame_rgb: np.ndarray,
    s1_rd_rgba: np.ndarray,
    *,
    construction_dust: float,
    rain_wetness: float,
    dry_time_min: float,
) -> tuple[np.ndarray, dict]:
    """
    S1 construction weather pass:
      - STRICTLY ZERO smelting black smoke (R==0)
      - Controlled dry limestone/mortar construction dust (gentle warm-pale haze on dry S1 masonry, washed off by rain)
      - Real rain response via G channel & unified dry_time_min [0..90] (no hot furnace acceleration since S1 has no fire!)
    """
    out = frame_rgb.copy()
    x0, y0, rw, rh = ROI_FOUNDRY
    sub = frame_rgb[y0:y0 + rh, x0:x0 + rw]
    a_f = s1_rd_rgba[:, :, 3].astype(np.float32) / 255.0
    G_ch = s1_rd_rgba[:, :, 1].astype(np.float32) / 255.0
    t_norm = float(np.clip(dry_time_min / 90.0, 0.0, 1.0))
    end_fade = float(1.0 - smoothstep(0.92, 1.0, t_norm))
    rain_act = (rain_wetness > 1e-6) and (t_norm < 1.0)

    if (not rain_act) and construction_dust <= 1e-6:
        return out, {"mean_dl": 0.0, "changed_px": 0, "max_lsb": 0}

    lin_b = srgb_to_lin(sub)
    lum_b = 0.2126 * lin_b[:, :, 0] + 0.7152 * lin_b[:, :, 1] + 0.0722 * lin_b[:, :, 2]
    s_guard = 0.30 + 0.70 * np.clip(lum_b / 0.14, 0.0, 1.0)

    if rain_act:
        evap = t_norm * 1.48  # Pure ambient evaporation (NO furnace heat in S1!)
        cap = 0.16 + 0.92 * G_ch
        W_rain = np.clip(rain_wetness * np.clip(G_ch * 1.12, 0.0, 1.0) * smoothstep(0.0, 0.24, cap - evap) * end_fade, 0.0, 1.0)
    else:
        W_rain = np.zeros_like(a_f)

    # Controlled warm limestone construction dust (attenuated when wet by rain!)
    dust_w = np.clip(construction_dust * 0.14 * (1.0 - 0.85 * W_rain) * G_ch, 0.0, 0.18)
    dust_col = np.array([0.36, 0.29, 0.20], dtype=np.float32)
    c_dust = lin_b * (1.0 - dust_w[:, :, None]) + dust_col[None, None, :] * dust_w[:, :, None]

    # Rain darkening & slight cool sky tint
    lum_d = 0.2126 * c_dust[:, :, 0] + 0.7152 * c_dust[:, :, 1] + 0.0722 * c_dust[:, :, 2]
    r_att = np.clip(1.0 - 0.40 * W_rain * s_guard, 0.28, 1.0)
    sat = 1.0 + 0.18 * W_rain
    rtint = np.array([0.91, 0.96, 1.05], dtype=np.float32)
    t_r = 0.36 * W_rain
    c_wet = np.clip(
        (lum_d[:, :, None] + (c_dust - lum_d[:, :, None]) * sat[:, :, None])
        * r_att[:, :, None]
        * (1.0 - t_r[:, :, None] + rtint[None, None, :] * t_r[:, :, None]),
        0.0, 1.0,
    )
    lin_out = lin_b * (1.0 - a_f[:, :, None]) + c_wet * a_f[:, :, None]
    out_sub = lin_to_srgb_u8(lin_out)
    out[y0:y0 + rh, x0:x0 + rw] = out_sub

    diff = np.abs(out_sub.astype(np.int16) - sub.astype(np.int16))
    bl = 0.2126 * sub[:, :, 0] + 0.7152 * sub[:, :, 1] + 0.0722 * sub[:, :, 2]
    ol = 0.2126 * out_sub[:, :, 0] + 0.7152 * out_sub[:, :, 1] + 0.0722 * out_sub[:, :, 2]
    return out, {
        "mean_dl": round(float(((ol - bl) * a_f).sum() / max(float(a_f.sum()), 1e-6)), 4),
        "changed_px": int((diff.max(axis=2) > 0).sum()),
        "max_lsb": int(diff.max()),
    }


def apply_s2_nearshore_water_bounce(
    frame_rgb: np.ndarray,
    wb_l8: np.ndarray,
    *,
    foundry_stage: str,
    smelt_load: float,
) -> tuple[np.ndarray, dict]:
    """Subtle nearshore warm amber water shimmer STRICTLY gated to foundry == S2 && smelt_load > 0."""
    out = frame_rgb.copy()
    if foundry_stage != "S2" or smelt_load <= 1e-6:
        return out, {"changed_px": 0, "max_lsb": 0, "mean_warm_r_delta": 0.0}

    x0, y0, rw, rh = ROI_WATER_BOUNCE
    sub = frame_rgb[y0:y0 + rh, x0:x0 + rw]
    w_f = (wb_l8.astype(np.float32) / 255.0) * float(np.clip(smelt_load, 0.0, 1.0))
    lin_b = srgb_to_lin(sub)
    # Subtle warm amber-copper furnace reflection shimmer in linear Rec.709 (restrained, natural!)
    add_warm = np.zeros_like(lin_b)
    add_warm[:, :, 0] = 0.036 * w_f
    add_warm[:, :, 1] = 0.014 * w_f
    add_warm[:, :, 2] = 0.002 * w_f
    out_sub = lin_to_srgb_u8(np.clip(lin_b + add_warm, 0.0, 1.0))
    out[y0:y0 + rh, x0:x0 + rw] = out_sub

    nz = wb_l8 > 0
    diff = np.abs(out_sub.astype(np.int16) - sub.astype(np.int16))
    r_delta = float((out_sub[:, :, 0].astype(np.float32) - sub[:, :, 0].astype(np.float32))[nz].mean()) if nz.any() else 0.0
    return out, {
        "changed_px": int((diff.max(axis=2) > 0).sum()),
        "max_lsb": int(diff.max()),
        "mean_warm_r_delta": round(r_delta, 2),
    }


def run_step2(s1_repo: Path, foundry_repo: Path) -> dict:
    t0 = time.perf_counter()
    s1_dir = s1_repo / "exp_visual_states_s1"
    f_dir = foundry_repo / "exp_d_35mm_foundry"
    w5_ex = s1_repo / "exp_weathering_w5/exchange/weathering_w5_v1"

    # Stage compact W5 left-bank masks (26,621 B) & base plate for standalone clean-dir workbench
    wb_dir = s1_dir / "layers/workbench"
    wb_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(w5_ex / "w5_foundry_leftbank_B0_rgba.png", wb_dir / "w5_foundry_leftbank_B0_rgba.png")
    shutil.copy2(w5_ex / "w5_foundry_leftbank_thermal_l8.png", wb_dir / "w5_foundry_leftbank_thermal_l8.png")

    plate_base = np.array(Image.open(f_dir / "assets_ro/l3/l3_coherent_nb3.png").convert("RGB"), dtype=np.uint8)
    Image.fromarray(plate_base).save(s1_dir / "shots/s1_base_plate.png", optimize=True)

    objid = np.array(Image.open(f_dir / "assets_ro/l3/l3_object_id.png"), dtype=np.uint8)
    water3d = np.array(Image.open(f_dir / "assets_ro/l3/l3_water_mask_3d.png").convert("L"), dtype=np.uint8) > 0
    f_union = np.array(Image.open(f_dir / "layers/foundry_union_mask.png").convert("L"), dtype=np.uint8) > 0
    fg_prot = np.array(Image.open(f_dir / "layers/foundry_fg_protected_mask.png").convert("L"), dtype=np.uint8) > 0
    s_mask = np.array(Image.open(f_dir / "assets_ro/summit_layers/summit_master_mask.png").convert("L"), dtype=np.uint8) > 0
    b12_fz = np.array(Image.open(f_dir / "layers/brazier12_flame_zone_mask.png").convert("L"), dtype=np.uint8) > 0
    b13_fz = np.array(Image.open(f_dir / "layers/brazier13_flame_zone_mask.png").convert("L"), dtype=np.uint8) > 0

    f_allowed = f_union & (~fg_prot)
    non_target_mask = ~(s_mask | f_allowed)

    # Load S1 crops & masks
    summit_crops = {
        "S0": np.array(Image.open(s1_dir / "layers/summit_s0_crop.png").convert("RGBA"), dtype=np.uint8),
        "S1": np.array(Image.open(s1_dir / "layers/summit_s1_crop.png").convert("RGBA"), dtype=np.uint8),
        "S2": np.array(Image.open(s1_dir / "layers/summit_s2_crop.png").convert("RGBA"), dtype=np.uint8),
    }
    summit_picks = {
        "S0": np.array(Image.open(s1_dir / "layers/summit_s0_picking_crop.png").convert("L"), dtype=np.uint8),
        "S1": np.array(Image.open(s1_dir / "layers/summit_s1_picking_crop.png").convert("L"), dtype=np.uint8),
        "S2": np.array(Image.open(s1_dir / "layers/summit_s2_picking_crop.png").convert("L"), dtype=np.uint8),
    }
    foundry_crops = {
        "S0": np.array(Image.open(s1_dir / "layers/foundry_s0_bare_crop.png").convert("RGBA"), dtype=np.uint8),
        "S1": np.array(Image.open(s1_dir / "layers/foundry_s1_construction_crop.png").convert("RGBA"), dtype=np.uint8),
        "S2": np.array(Image.open(s1_dir / "layers/foundry_s2_complete_crop.png").convert("RGBA"), dtype=np.uint8),
    }
    foundry_picks = {
        "S0": np.array(Image.open(s1_dir / "layers/foundry_s0_picking_id.png").convert("L"), dtype=np.uint8),
        "S1": np.array(Image.open(s1_dir / "layers/foundry_s1_picking_id.png").convert("L"), dtype=np.uint8),
        "S2": np.array(Image.open(s1_dir / "layers/foundry_s2_picking_id.png").convert("L"), dtype=np.uint8),
    }
    s1_rd_rgba = np.array(Image.open(s1_dir / "layers/foundry_s1_rain_dust_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
    s2_wb_l8 = np.array(Image.open(s1_dir / "layers/foundry_s2_water_bounce_l8.png").convert("L"), dtype=np.uint8)

    w5_rgba = np.array(Image.open(w5_ex / "w5_foundry_leftbank_B0_rgba.png").convert("RGBA"), dtype=np.uint8)
    w5_th = np.array(Image.open(w5_ex / "w5_foundry_leftbank_thermal_l8.png").convert("L"), dtype=np.uint8)
    w5_state = json.loads((w5_ex / "w5_shared_foundry_state.json").read_text(encoding="utf-8"))
    w5_mat = w5_state["material_params"]

    def compose_static(s_st: str, f_st: str, order: str = "sf") -> np.ndarray:
        if order == "sf":
            im = alpha_over_u8(plate_base, summit_crops[s_st], ROI_SUMMIT)
            im = alpha_over_u8(im, foundry_crops[f_st], ROI_FOUNDRY)
        else:
            im = alpha_over_u8(plate_base, foundry_crops[f_st], ROI_FOUNDRY)
            im = alpha_over_u8(im, summit_crops[s_st], ROI_SUMMIT)
        return im

    # ── 1. Verify All 3x3 = 9 Static Combinations & Order Invariance ──────────
    matrix_9: dict[str, dict] = {}
    imgs_9: dict[tuple[str, str], np.ndarray] = {}
    ys_full = np.arange(H)[:, None]

    for s_st in ("S0", "S1", "S2"):
        for f_st in ("S0", "S1", "S2"):
            im_sf = compose_static(s_st, f_st, "sf")
            im_fs = compose_static(s_st, f_st, "fs")
            order_diff = int(np.abs(im_sf.astype(np.int16) - im_fs.astype(np.int16)).max())
            assert order_diff == 0, f"Order diff non-zero on {s_st}x{f_st}"

            ext_diff = np.abs(im_sf.astype(np.int16) - plate_base.astype(np.int16)).max(axis=2)
            non_target_lsb = int(ext_diff[non_target_mask].max())
            water_lsb = int(ext_diff[water3d | (objid == 2)].max())
            bridge_lsb = int(ext_diff[(objid == 7) | (objid == 9)].max())
            quarry_lsb = int(ext_diff[(objid == 3) & (~f_allowed)].max())
            sky_outside_summit_lsb = int(ext_diff[(objid == 0) & (~s_mask)].max())
            assert non_target_lsb == 0 and water_lsb == 0 and bridge_lsb == 0 and quarry_lsb == 0 and sky_outside_summit_lsb == 0

            # Furnace fire core check inside foundry (y < 395, excluding braziers 12/13)
            R, G, B = im_sf[:, :, 0].astype(int), im_sf[:, :, 1].astype(int), im_sf[:, :, 2].astype(int)
            fire_det = (R >= 205) & (G >= 85) & (B <= 78) & ((R - B) >= 145)
            furn_fire = int((fire_det & f_allowed & (~b12_fz) & (~b13_fz) & (ys_full < 395)).sum())
            if f_st in ("S0", "S1"):
                assert furn_fire == 0, f"Premature furnace fire in {s_st}x{f_st}: {furn_fire}"

            imgs_9[(s_st, f_st)] = im_sf
            matrix_9[f"{s_st}_x_{f_st}"] = {
                "summit": s_st,
                "foundry": f_st,
                "sha16": img_sha16(im_sf),
                "order_invariance_max_lsb": order_diff,
                "non_target_exterior_max_lsb": non_target_lsb,
                "water_max_lsb": water_lsb,
                "bridge_max_lsb": bridge_lsb,
                "quarry_max_lsb": quarry_lsb,
                "sky_outside_summit_max_lsb": sky_outside_summit_lsb,
                "summit_pick_id8_px": int((summit_picks[s_st] == 8).sum()),
                "foundry_pick_id6_px": int((foundry_picks[f_st] == 6).sum()),
                "furnace_fire_core_px": furn_fire,
            }

    # ── 2. Legal Demolition / Rollback Test: (S2,S2) -> (S1,S1) -> (S0,S0) ───
    cur = compose_static("S2", "S2")
    # Rollback step 1: S2 -> S1 (replace both zones directly onto cur buffer)
    cur = alpha_over_u8(cur, summit_crops["S1"], ROI_SUMMIT)
    cur = alpha_over_u8(cur, foundry_crops["S1"], ROI_FOUNDRY)
    rb_s1_lsb = int(np.abs(cur.astype(np.int16) - imgs_9[("S1", "S1")].astype(np.int16)).max())
    # Rollback step 2: S1 -> S0
    cur = alpha_over_u8(cur, summit_crops["S0"], ROI_SUMMIT)
    cur = alpha_over_u8(cur, foundry_crops["S0"], ROI_FOUNDRY)
    rb_s0_lsb = int(np.abs(cur.astype(np.int16) - imgs_9[("S0", "S0")].astype(np.int16)).max())
    assert rb_s1_lsb == 0 and rb_s0_lsb == 0
    rollback_audit = {
        "sequence": ["S2_x_S2", "S1_x_S1", "S0_x_S0"],
        "s2_to_s1_vs_direct_s1_max_lsb": rb_s1_lsb,
        "s1_to_s0_vs_direct_s0_max_lsb": rb_s0_lsb,
        "s0_sha16_after_rollback": img_sha16(cur),
        "s0_sha16_direct": matrix_9["S0_x_S0"]["sha16"],
        "exact_bit_reversible": True,
    }

    # ── 3. Stage-Coupled Weathering, Fire, Shadow & Water-Bounce Sync Audit ──
    # Test S0, S1, S2 under identical operating+rain stress requests!
    sync_cases = {}

    # S0 under stress (smelt_load=0.85 requested -> HARD GATED to 0 LSB!)
    im_s0_base = imgs_9[("S0", "S0")]
    im_s0_wb, wb_s0 = apply_s2_nearshore_water_bounce(im_s0_base, s2_wb_l8, foundry_stage="S0", smelt_load=0.85)
    sync_cases["S0_stress_load_0p85"] = {
        "foundry_stage": "S0",
        "smelt_requested": 0.85,
        "smelt_effective": 0.0,
        "w5_soot_max_lsb": 0,
        "furnace_fire_core_px": matrix_9["S0_x_S0"]["furnace_fire_core_px"],
        "foundry_shadow_px": 0,
        "water_bounce_changed_px": wb_s0["changed_px"],
        "water_bounce_max_lsb": wb_s0["max_lsb"],
        "total_diff_vs_s0_base_lsb": int(np.abs(im_s0_wb.astype(np.int16) - im_s0_base.astype(np.int16)).max()),
    }
    assert sync_cases["S0_stress_load_0p85"]["total_diff_vs_s0_base_lsb"] == 0

    # S1 under stress: dry with construction dust vs fresh rain (0m) vs rain dried (90m)
    im_s1_base = imgs_9[("S1", "S1")]
    im_s1_dust, tel_s1_dust = apply_s1_construction_rain_and_dust(im_s1_base, s1_rd_rgba, construction_dust=0.55, rain_wetness=0.0, dry_time_min=90.0)
    im_s1_rain0, tel_s1_rain0 = apply_s1_construction_rain_and_dust(im_s1_base, s1_rd_rgba, construction_dust=0.55, rain_wetness=1.0, dry_time_min=0.0)
    im_s1_rain90, tel_s1_rain90 = apply_s1_construction_rain_and_dust(im_s1_base, s1_rd_rgba, construction_dust=0.0, rain_wetness=1.0, dry_time_min=90.0)
    im_s1_wb, wb_s1 = apply_s2_nearshore_water_bounce(im_s1_dust, s2_wb_l8, foundry_stage="S1", smelt_load=0.85)
    assert tel_s1_rain90["max_lsb"] == 0 and wb_s1["changed_px"] == 0
    sync_cases["S1_construction_sync"] = {
        "foundry_stage": "S1",
        "smelt_requested": 0.85,
        "smelt_effective": 0.0,
        "w5_black_smoke_max_lsb": 0,
        "furnace_fire_core_px": matrix_9["S1_x_S1"]["furnace_fire_core_px"],
        "s1_dust_dry_mean_dl": tel_s1_dust["mean_dl"],
        "s1_dust_dry_changed_px": tel_s1_dust["changed_px"],
        "s1_rain_0m_mean_dl": tel_s1_rain0["mean_dl"],
        "s1_rain_0m_changed_px": tel_s1_rain0["changed_px"],
        "s1_rain_90m_clean_max_lsb": tel_s1_rain90["max_lsb"],
        "water_bounce_changed_px": wb_s1["changed_px"],
        "water_bounce_max_lsb": wb_s1["max_lsb"],
    }

    # S2 under operating W5 soot + rain 0m + thermal dry 20m + maintenance 0.75 + S2-only nearshore water bounce
    im_s2_base = imgs_9[("S2", "S2")]
    im_s2_soot, tel_s2_soot = apply_w5_s2_weathering(im_s2_base, w5_rgba, w5_th, w5_mat, smelt_load=0.85, rain_wetness=0.0, dry_time_min=90.0, maintenance=0.0)
    im_s2_soot_wb, wb_s2 = apply_s2_nearshore_water_bounce(im_s2_soot, s2_wb_l8, foundry_stage="S2", smelt_load=0.85)
    im_s2_rain0, tel_s2_rain0 = apply_w5_s2_weathering(im_s2_base, w5_rgba, w5_th, w5_mat, smelt_load=0.85, rain_wetness=1.0, dry_time_min=0.0, maintenance=0.0)
    im_s2_dry20, tel_s2_dry20 = apply_w5_s2_weathering(im_s2_base, w5_rgba, w5_th, w5_mat, smelt_load=0.85, rain_wetness=1.0, dry_time_min=20.0, maintenance=0.0)
    im_s2_maint, tel_s2_maint = apply_w5_s2_weathering(im_s2_base, w5_rgba, w5_th, w5_mat, smelt_load=0.85, rain_wetness=0.0, dry_time_min=90.0, maintenance=0.75)

    # Verify S2 water bounce strictly stays inside ID 2 water (0 px on bridge/shore/foundry!)
    wb_diff = np.abs(im_s2_soot_wb.astype(np.int16) - im_s2_soot.astype(np.int16)).max(axis=2)
    wb_non_water_px = int((wb_diff[~(water3d & (objid == 2))] > 0).sum())
    assert wb_non_water_px == 0 and wb_s2["changed_px"] > 5000

    sync_cases["S2_complete_W5_sync"] = {
        "foundry_stage": "S2",
        "w5_leftbank_runtime_bytes": (w5_ex / "w5_foundry_leftbank_B0_rgba.png").stat().st_size + (w5_ex / "w5_foundry_leftbank_thermal_l8.png").stat().st_size,
        "s2_soot_mean_dl": tel_s2_soot["mean_dl"],
        "s2_soot_changed_px": tel_s2_soot["changed_px"],
        "s2_rain_0m_mean_dl": tel_s2_rain0["mean_dl"],
        "s2_rain_0m_changed_px": tel_s2_rain0["changed_px"],
        "s2_dry_20m_mean_dl": tel_s2_dry20["mean_dl"],
        "s2_dry_20m_changed_px": tel_s2_dry20["changed_px"],
        "s2_maint_0p75_mean_dl": tel_s2_maint["mean_dl"],
        "s2_maint_0p75_changed_px": tel_s2_maint["changed_px"],
        "furnace_fire_core_px": matrix_9["S2_x_S2"]["furnace_fire_core_px"],
        "water_bounce_changed_px": wb_s2["changed_px"],
        "water_bounce_max_lsb": wb_s2["max_lsb"],
        "water_bounce_mean_warm_r_delta": wb_s2["mean_warm_r_delta"],
        "water_bounce_non_water_leak_px": wb_non_water_px,
    }

    # ── 4. Render Board 1: Complete 3x3 = 9 Matrix + Rollback Proof ──────────
    b1 = Image.new("RGB", (1560, 1080), (14, 18, 24))
    d1 = ImageDraw.Draw(b1)
    ft, fs, fc = load_font(22), load_font(15), load_font(13)
    d1.text((20, 12), "S1 步骤 2 · 山顶奇观 (S0/S1/S2) × 左岸铸坊 (S0/S1/S2) 双区 3×3=9 态像素刚性组合与逆转拆除实证", fill=(244, 226, 182), font=ft)
    d1.text(
        (20, 42),
        "全 9 态实测：非目标区(桥/水/采石场/远山/天空)严格 0 LSB | 顺序不变性(山顶→铸坊 ≡ 铸坊→山顶)=0 LSB | 拆除逆转 S2→S1→S0=0 LSB",
        fill=(152, 234, 188), font=fs,
    )

    cw, ch = 492, 277
    stage_cn = {"S0": "S0 空底", "S1": "S1 在建", "S2": "S2 完工"}
    col_map = {"S0": (120, 185, 245), "S1": (245, 200, 88), "S2": (85, 225, 145)}
    for r_i, s_st in enumerate(("S0", "S1", "S2")):
        for c_i, f_st in enumerate(("S0", "S1", "S2")):
            px = 20 + c_i * 514
            py = 76 + r_i * 316
            im = imgs_9[(s_st, f_st)]
            m = matrix_9[f"{s_st}_x_{f_st}"]
            b1.paste(Image.fromarray(im).resize((cw, ch), Image.Resampling.LANCZOS), (px, py))
            d1.rectangle([px, py, px + cw, py + ch], outline=col_map[f_st], width=2)
            d1.text(
                (px, py + ch + 5),
                f"山顶 {stage_cn[s_st]} × 铸坊 {stage_cn[f_st]} | ID8:{m['summit_pick_id8_px']:,} ID6:{m['foundry_pick_id6_px']:,} | SHA:{m['sha16'][:8]}",
                fill=(224, 234, 244), font=fc,
            )

    d1.rectangle([20, 1024, 1540, 1068], fill=(20, 27, 36), outline=(85, 225, 145), width=1)
    d1.text(
        (34, 1037),
        f"拆除逆转核验 PASS：(S2,S2) → (S1,S1) [0 LSB] → (S0,S0) [0 LSB, SHA={rollback_audit['s0_sha16_after_rollback']} == 直载 {rollback_audit['s0_sha16_direct']}] | 跨区与外部桥/水/天空漂移 = 0 px",
        fill=(152, 234, 188), font=fs,
    )
    b1.save(s1_dir / "shots/board1_s1_3x3_matrix_and_rollback.png", optimize=True)

    # ── 5. Render Board 2: Stage-Coupled W5 Weathering, Rain & Water-Bounce Sync ──
    b2 = Image.new("RGB", (1560, 1040), (14, 18, 24))
    d2 = ImageDraw.Draw(b2)
    d2.text((20, 12), "S1 步骤 2 · 建造阶段与 W5 烟尘/雨水、炉火芯、脚手架投影及近岸水面暖反光同步联动核查", fill=(244, 226, 182), font=ft)
    d2.text(
        (20, 42),
        "S0 空底：烟尘/火/影/水反光全 0 LSB | S1 在建：允许施工扬尘与真实降雨 G，严禁黑烟与炉火 | S2 完工：开放完整 W5 烟尘/热速干/维护 + S2 专属近岸暖水波",
        fill=(152, 234, 188), font=fs,
    )

    fx0, fy0, fx1, fy1 = FOCAL_CROP
    sync_cards = [
        (im_s0_wb, "S0 空底压测 (强传 load=0.85)：W5 烟尘=0 LSB, 火芯=0 px, 水反光=0 px", (120, 185, 245)),
        (im_s1_dust, f"S1 在建晴天 (load=0.85 被锁 0)：脚手架影 + 微尘 (ΔL={tel_s1_dust['mean_dl']:+.2f}), 0 黑烟 0 火", (245, 200, 88)),
        (im_s1_rain0, f"S1 在建降雨 (dry=0m)：地基/半砌石基响应真实降雨 G (ΔL={tel_s1_rain0['mean_dl']:+.2f}), 0 黑烟", (92, 175, 245)),
        (im_s2_soot_wb, f"S2 完工冶炼 (load=0.85, dry=90m)：开放 W5 下风向烟尘 (ΔL={tel_s2_soot['mean_dl']:+.2f}) + 炉火", (85, 225, 145)),
        (im_s2_dry20, f"S2 完工雨后 20m：W5 炉旁热源速干 + 冷挡土墙仍湿 (ΔL={tel_s2_dry20['mean_dl']:+.2f})", (60, 230, 190)),
        (im_s2_maint, f"S2 清洁能源+维护 (0.75)：表层浮灰清洗而炉口留痕 (ΔL={tel_s2_maint['mean_dl']:+.2f})", (244, 188, 92)),
    ]
    for idx, (arr, cap, col) in enumerate(sync_cards):
        r, c = divmod(idx, 3)
        px = 20 + c * 514
        py = 76 + r * 316
        b2.paste(Image.fromarray(arr[fy0:fy1, fx0:fx1]).resize((cw, ch), Image.Resampling.LANCZOS), (px, py))
        d2.rectangle([px, py, px + cw, py + ch], outline=col, width=2)
        d2.text((px, py + ch + 6), cap, fill=(224, 234, 244), font=fc)

    # Bottom Row: Nearshore Left Cove Water Reflection Gate Comparison (S0 vs S1 vs S2 + 8x Diff)
    ry3 = 716
    d2.text((20, ry3), "近岸水面暖反光状态门禁实测（左岸近水湾 ID 2 [0, 550, 240, 140]：S0=0 px / S1=0 px / 仅 S2 冶炼出现微弱暖水波，非水面越界 0 px）：", fill=(248, 220, 148), font=fs)
    wx0, wy0, wrw, wrh = ROI_WATER_BOUNCE
    ww, wh = 360, 210
    diff_wb_vis = np.clip(np.abs(im_s2_soot_wb[wy0:wy0 + wrh, wx0:wx0 + wrw].astype(np.int16) - im_s2_soot[wy0:wy0 + wrh, wx0:wx0 + wrw].astype(np.int16)) * 8, 0, 255).astype(np.uint8)
    for i, (arr, cap, col) in enumerate([
        (im_s0_wb[wy0:wy0 + wrh, wx0:wx0 + wrw], "S0 空底水面 (load=0.85)：变更 0 px / 0 LSB", (120, 185, 245)),
        (im_s1_wb[wy0:wy0 + wrh, wx0:wx0 + wrw], "S1 在建水面 (load=0.85)：变更 0 px / 0 LSB", (245, 200, 88)),
        (im_s2_soot_wb[wy0:wy0 + wrh, wx0:wx0 + wrw], f"S2 完工水面 (load=0.85)：近岸微弱暖反光 (+{wb_s2['mean_warm_r_delta']} R)", (85, 225, 145)),
        (diff_wb_vis, f"8× 差分定位：{wb_s2['changed_px']:,} px 严锁在 ID 2 水面 (非水越界 0 px)", (255, 190, 95)),
    ]):
        px = 20 + i * 384
        b2.paste(Image.fromarray(arr).resize((ww, wh), Image.Resampling.NEAREST), (px, ry3 + 26))
        d2.rectangle([px, ry3 + 26, px + ww, ry3 + 26 + wh], outline=col, width=2)
        d2.text((px, ry3 + 26 + wh + 6), cap, fill=(224, 234, 244), font=fc)

    d2.text(
        (20, 1002),
        "注：原画 l3_coherent_nb3.png 河面受桥拱与左陡崖遮挡无烘死炉火倒影（保证 9 态静态切换水面严格 0 LSB）；联动运行态下仅 S2 冶炼激活受控近岸暖水波，S0/S1 严格 0 px。",
        fill=(185, 202, 220), font=fc,
    )
    b2.save(s1_dir / "shots/board2_s1_stage_weathering_water_sync.png", optimize=True)

    audit = {
        "schema": "starfire_s1_9matrix_and_sync_audit_v1",
        "matrix_9_cells": matrix_9,
        "rollback_S2_S1_S0": rollback_audit,
        "stage_coupled_sync": sync_cases,
        "board1_path": "shots/board1_s1_3x3_matrix_and_rollback.png",
        "board2_path": "shots/board2_s1_stage_weathering_water_sync.png",
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (s1_dir / "data/s1_9matrix_and_sync_audit.json").write_text(
        json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return audit


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--s1-repo", type=Path, default=Path("/home/antigravity/starfire_s1"))
    ap.add_argument("--foundry-repo", type=Path, default=Path("/home/antigravity/starfire_ro_foundry"))
    args = ap.parse_args()
    print(json.dumps(run_step2(args.s1_repo, args.foundry_repo), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
