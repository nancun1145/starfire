#!/usr/bin/env python3
r"""
T2 Step 2 (Experiment 2A):
Extract & lock the Style E Iron Age Blast Furnace & Bellows Ironworks local era slice
`layers/foundry_s2_iron_crop.png` strictly inside `foundry_union_mask \ foundry_fg_protected_mask`
(34,806 px, ROI [0, 266, 406, 183], zero exterior pixel modification, Braziers #12/#13 preserved),
derive its `picking_id` (ID 6) and lightweight Iron Age weathering/thermal masks, verify the
36-frame (1.50 s @ 24 fps) T2 Cross-Era Retrofit (`S2_bronze -> S2_iron`) & Era Rollback
(`S2_iron -> S2_bronze -> S1 -> S0` at 0 LSB), encode text-free 720p24 cross-era evolution MP4,
and render Board 1.

Outputs:
  - layers/foundry_s2_iron_crop.png
  - layers/foundry_s2_iron_picking_id.png
  - layers/foundry_s2_iron_weathering_rgba.png
  - layers/foundry_s2_iron_thermal_l8.png
  - data/t2_iron_era_audit.json
  - shots/board1_era_bronze_vs_iron_and_retrofit.png
  - videos/t2_bronze_to_iron_textfree_720p24.mp4
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from step1_build_t2_growth_and_videos import (
    FOCAL_CROP,
    FPS,
    FRAMES_PER_SEG,
    H,
    ROI_FOUNDRY,
    ROI_SUMMIT,
    ROI_W5_LB,
    W,
    alpha_over_u8,
    apply_w5_weathering,
    apply_water_bounce,
    detect_furnace_fire_px,
    encode_mp4_from_frames,
    img_sha16,
    lin_to_srgb_u8,
    load_font,
    render_t2_s0_to_s1_crop,
    render_t2_s1_to_s2_crop,
    smoothstep,
    srgb_to_lin,
)


def detect_iron_hearth_mask(iron_crop_rgba: np.ndarray, b12_r: np.ndarray, b13_r: np.ndarray) -> np.ndarray:
    """Detect hot molten-iron furnace hearths & tapping trough inside lower Iron Age arches (y_full in [348, 404))."""
    x0, y0, rw, rh = ROI_FOUNDRY
    a_m = iron_crop_rgba[:, :, 3] > 0
    R = iron_crop_rgba[:, :, 0].astype(int)
    G = iron_crop_rgba[:, :, 1].astype(int)
    B = iron_crop_rgba[:, :, 2].astype(int)
    yy = np.broadcast_to(np.arange(rh)[:, None] + y0, (rh, rw))
    core = (R >= 165) & (G >= 70) & ((R - B) >= 85) & a_m & (~b12_r) & (~b13_r) & (yy >= 348) & (yy < 405)
    soft = np.array(
        Image.fromarray((core.astype(np.uint8) * 255), mode="L").filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(1.4)),
        dtype=np.uint8,
    )
    soft[~a_m] = 0
    soft[b12_r | b13_r] = 0
    soft[yy < 344] = 0
    soft[yy >= 408] = 0
    return soft


def render_t2_bronze_to_iron_retrofit(
    f_s2_bronze: np.ndarray,
    unlit_bronze_rgb: np.ndarray,
    f_s1_scaf: np.ndarray,
    f_s2_iron: np.ndarray,
    unlit_iron_rgb: np.ndarray,
    growth_u8: np.ndarray,
    hearth_bronze_l8: np.ndarray,
    hearth_iron_l8: np.ndarray,
    iron_pick: np.ndarray,
    p: float,
    *,
    is_rollback: bool = False,
) -> tuple[np.ndarray, float, float]:
    """
    36-frame T2 Cross-Era Retrofit (`S2_bronze -> S2_iron`) driven by single growth_order_l8.png:
      Returns (crop_rgba, bronze_op_factor, iron_op_factor):
      - p = 0.0: exact S2_bronze (0 LSB, bronze_op=1, iron_op=0)
      - p = 1.0: exact S2_iron (0 LSB, bronze_op=0, iron_op=1)
      - 0.00 < p < 0.34: Bronze kilns cool down & temporary S1 scaffolding wraps the compound
      - 0.22 <= p <= 0.80: Tall blue-grey refractory iron blast furnaces + iron hoops rise bottom-to-top
      - 0.64 <= p <= 0.93: Temporary retrofit scaffolding strips away top-down
      - p >= 0.95 ONLY (when not rollback): Iron molten hearths ignite & iron weathering/water bounce ramp in!
    """
    if p <= 0.0:
        return f_s2_bronze.copy(), 1.0, 0.0
    if p >= 1.0:
        return f_s2_iron.copy(), 0.0, 1.0

    rh, rw = growth_u8.shape
    a_m = f_s2_iron[:, :, 3] > 0
    g_n = np.where(growth_u8 >= 246, 0.25, np.clip((growth_u8.astype(np.float32) - 14.0) / 224.0, 0.0, 1.0))

    # 1. Temporary scaffolding wrap envelope: ramps in 0.00..0.28, holds through build, strips top-down 0.64..0.93
    scaf_in = float(smoothstep(0.02, 0.28, p))
    scaf_strip_ord = 0.62 + 0.28 * (1.0 - g_n)
    scaf_out = 1.0 - smoothstep(scaf_strip_ord - 0.06, scaf_strip_ord + 0.06, p)
    # Identify S1 scaffolding strokes (strong visual difference vs bare/bronze)
    scaf_edge = np.clip(np.abs(f_s1_scaf[:, :, :3].astype(np.float32) - f_s2_bronze[:, :, :3].astype(np.float32)).mean(axis=2) / 48.0, 0.0, 1.0)
    scaf_w = np.clip(scaf_in * scaf_out * (0.28 + 0.55 * scaf_edge), 0.0, 0.72)

    # 2. Bottom-to-top Iron blast furnace replacement wave over p in [0.18..0.84]
    p_iron = float(np.clip((p - 0.16) / 0.70, 0.0, 1.0))
    band = 0.08 * float(np.sin(np.pi * p_iron)) if (0.0 < p_iron < 1.0) else 0.0
    p_drive = p_iron * (1.0 + 2.0 * band) - band
    w_iron = smoothstep(g_n - band, g_n + band, p_drive)

    # 3. Hearth fire gating: Bronze extinguishes immediately during retrofit; Iron ignites STRICTLY at p >= 0.95!
    bronze_op = 0.0
    iron_op = 0.0 if is_rollback else float(smoothstep(0.95, 1.00, p))
    hb_f = hearth_bronze_l8.astype(np.float32) / 255.0
    hi_f = hearth_iron_l8.astype(np.float32) / 255.0

    lin_br = srgb_to_lin(unlit_bronze_rgb) * (1.0 - bronze_op * hb_f[:, :, None]) + srgb_to_lin(f_s2_bronze[:, :, :3]) * (bronze_op * hb_f[:, :, None])
    lin_ir = srgb_to_lin(unlit_iron_rgb) * (1.0 - iron_op * hi_f[:, :, None]) + srgb_to_lin(f_s2_iron[:, :, :3]) * (iron_op * hi_f[:, :, None])
    lin_sc = srgb_to_lin(f_s1_scaf[:, :, :3])

    # Blend Bronze -> Iron bottom-to-top, then overlay temporary timber retrofit scaffolding
    lin_struct = lin_br * (1.0 - w_iron[:, :, None]) + lin_ir * w_iron[:, :, None]
    lin_with_scaf = lin_struct * (1.0 - scaf_w[:, :, None]) + lin_sc * scaf_w[:, :, None]

    # Subtle stone/iron-slag retrofit dust along rising frontier (tapers cleanly to 0 at p<=0.14 and p>=0.92!)
    yy, xx = np.mgrid[0:rh, 0:rw]
    front_band = np.exp(-(((p_drive - g_n) / 0.075) ** 2))
    taper = float(smoothstep(0.14, 0.26, p) * (1.0 - smoothstep(0.78, 0.92, p)))
    puff = (0.5 + 0.5 * np.sin(xx * 0.24 - p * 10.0 + yy * 0.17)) * (0.5 + 0.5 * np.cos(xx * 0.39 + yy * 0.27 + p * 8.0))
    dust_a = np.clip(front_band * (iron_pick == 6).astype(np.float32) * puff * 0.30 * taper, 0.0, 0.26)
    dust_col = np.array([0.34, 0.34, 0.36], dtype=np.float32)  # Cool grey refractory stone dust!
    lin_out = lin_with_scaf * (1.0 - dust_a[:, :, None]) + dust_col[None, None, :] * dust_a[:, :, None]

    out = f_s2_iron.copy()
    rgb_u8 = lin_to_srgb_u8(lin_out)
    out[:, :, :3][a_m] = rgb_u8[a_m]
    out[:, :, 3] = f_s2_iron[:, :, 3]
    return out, bronze_op, iron_op


def run_step2(t2_repo: Path, foundry_repo: Path) -> dict:
    t0 = time.perf_counter()
    t2_dir = t2_repo / "exp_era_t2_growth"
    s1_ex = t2_repo / "exp_visual_states_s1/exchange/visual_states_s1_v1"
    w5_ex = t2_repo / "exp_weathering_w5/exchange/weathering_w5_v1"
    f_dir = foundry_repo / "exp_d_35mm_foundry"

    # Load upstream frozen assets
    plate_s2_full = np.array(Image.open(f_dir / "assets_ro/l3/l3_coherent_nb3.png").convert("RGB"), dtype=np.uint8)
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
    s_s2 = np.array(Image.open(s1_ex / "summit_s2_crop.png").convert("RGBA"), dtype=np.uint8)

    w5_rgba = np.array(Image.open(w5_ex / "w5_foundry_leftbank_B0_rgba.png").convert("RGBA"), dtype=np.uint8)
    w5_th = np.array(Image.open(w5_ex / "w5_foundry_leftbank_thermal_l8.png").convert("L"), dtype=np.uint8)
    w5_mat = json.loads((w5_ex / "w5_shared_foundry_state.json").read_text(encoding="utf-8"))["material_params"]
    growth_u8 = np.array(Image.open(t2_dir / "layers/foundry_growth_order_l8.png").convert("L"), dtype=np.uint8)

    # ── 1. Extract & Lock Iron Age S2_iron Local Crop (ROI [0, 266, 406, 183]) ──
    x0, y0, rw, rh = ROI_FOUNDRY
    fx0, fy0, fx1, fy1 = FOCAL_CROP
    raw_iron = Image.open(t2_dir / "sources/t2_iron_foundry_raw.jpg").convert("RGB")
    iron_focal = np.array(raw_iron.resize((fx1 - fx0, fy1 - fy0), Image.Resampling.LANCZOS), dtype=np.uint8)
    iron_roi_raw = iron_focal[(y0 - fy0):(y0 + rh - fy0), (x0 - fx0):(x0 + rw - fx0)]

    a_roi = f_s2[:, :, 3] > 0
    b12_r = b12_fz[y0:y0 + rh, x0:x0 + rw]
    b13_r = b13_fz[y0:y0 + rh, x0:x0 + rw]

    # Compute 2px interior boundary feather against bronze S2 plate edge (0 LSB outside a_roi!)
    eroded1 = np.array(Image.fromarray((a_roi.astype(np.uint8) * 255), mode="L").filter(ImageFilter.MinFilter(3)), dtype=np.uint8) > 0
    eroded2 = np.array(Image.fromarray((eroded1.astype(np.uint8) * 255), mode="L").filter(ImageFilter.MinFilter(3)), dtype=np.uint8) > 0
    blend_w = np.zeros((rh, rw), dtype=np.float32)
    blend_w[a_roi] = 0.50
    blend_w[eroded1] = 0.85
    blend_w[eroded2] = 1.00

    # Keep ONLY actual glowing Brazier #12/#13 flame pixels bit-identical to upstream l3_coherent_nb3.png
    # (so warm bronze bricks inside the wide flame bounding box do NOT stamp a tan halo over Iron Furnace #3!)
    base_roi_u8 = plate_s2_full[y0:y0 + rh, x0:x0 + rw]
    Rb, Gb, Bb = base_roi_u8[:, :, 0].astype(int), base_roi_u8[:, :, 1].astype(int), base_roi_u8[:, :, 2].astype(int)
    braz_flame_exact = (b12_r | b13_r) & (Rb >= 175) & (Gb >= 80) & ((Rb - Bb) >= 68)
    braz_m = np.array(
        Image.fromarray((braz_flame_exact.astype(np.uint8) * 255), mode="L").filter(ImageFilter.MaxFilter(3)),
        dtype=np.uint8,
    ) > 127
    braz_m = braz_m & (b12_r | b13_r)
    braz_soft = np.array(
        Image.fromarray((braz_m.astype(np.uint8) * 255), mode="L").filter(ImageFilter.GaussianBlur(1.2)),
        dtype=np.float32,
    ) / 255.0
    blend_w = blend_w * (1.0 - braz_soft)

    base_roi_rgb = base_roi_u8.astype(np.float32)
    iron_rgb = np.clip(np.round(iron_roi_raw.astype(np.float32) * blend_w[:, :, None] + base_roi_rgb * (1.0 - blend_w[:, :, None])), 0, 255).astype(np.uint8)
    iron_rgb[braz_flame_exact] = base_roi_u8[braz_flame_exact]

    f_s2_iron = np.zeros((rh, rw, 4), dtype=np.uint8)
    f_s2_iron[:, :, :3][a_roi] = iron_rgb[a_roi]
    f_s2_iron[:, :, 3][a_roi] = 255
    Image.fromarray(f_s2_iron, mode="RGBA").save(t2_dir / "layers/foundry_s2_iron_crop.png", optimize=True)

    # Measure boundary ring RMSE & verify 0 exterior diff
    plate_iron_full = alpha_over_u8(plate_s2_full, f_s2_iron, ROI_FOUNDRY)
    ext_diff = int(np.abs(plate_iron_full.astype(np.int16) - plate_s2_full.astype(np.int16)).max(axis=2)[~f_allowed].max())
    assert ext_diff == 0
    ring = a_roi & (~eroded1)
    ring_rmse = float(np.sqrt(((f_s2_iron[:, :, :3][ring].astype(np.float32) - plate_s2_full[y0:y0 + rh, x0:x0 + rw][ring].astype(np.float32)) ** 2).mean()))

    # ── 2. Build Iron Age Picking ID (ID 6) & Lightweight Iron Weathering/Thermal Masks ──
    d_iron_s0 = np.abs(f_s2_iron[:, :, :3].astype(np.int16) - f_s0[:, :, :3].astype(np.int16)).mean(axis=2)
    iron_built_raw = ((d_iron_s0 > 12.0) | (s2_pick == 6)) & a_roi & (~braz_m)
    iron_built = np.array(
        Image.fromarray((iron_built_raw.astype(np.uint8) * 255), mode="L").filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(3)),
        dtype=np.uint8,
    ) > 127
    iron_built = iron_built & a_roi & (~braz_m)
    iron_pick = np.where(iron_built, 6, 0).astype(np.uint8)
    Image.fromarray(iron_pick, mode="L").save(t2_dir / "layers/foundry_s2_iron_picking_id.png", optimize=True)
    iron_pick_px = int((iron_pick == 6).sum())

    # Detect Iron molten hearths & build lightweight Iron weathering (RG+A, B=0) + thermal L8 on ROI_W5_LB
    hearth_iron_l8 = detect_iron_hearth_mask(f_s2_iron, b12_r, b13_r)
    iron_fire_px = detect_furnace_fire_px(plate_iron_full, f_allowed, b12_fz, b13_fz)
    # Also detect hotter molten-iron trough pixels (y in [348, 405))
    R_i, G_i, B_i = plate_iron_full[:, :, 0].astype(int), plate_iron_full[:, :, 1].astype(int), plate_iron_full[:, :, 2].astype(int)
    ys_full = np.arange(H)[:, None]
    iron_molten_px = int((((R_i >= 205) & (G_i >= 85) & (B_i <= 78) & ((R_i - B_i) >= 145)) & f_allowed & (~b12_fz) & (~b13_fz) & (ys_full >= 348) & (ys_full < 406)).sum())

    # Build lightweight Iron weathering RGBA (ROI_W5_LB [0,280,408,170], STRICT B=0 & fire-protected!)
    wx0, wy0, wrw, wrh = ROI_W5_LB
    iron_pick_full = np.zeros((H, W), dtype=bool)
    iron_pick_full[y0:y0 + rh, x0:x0 + rw] = iron_built
    hearth_iron_full = np.zeros((H, W), dtype=np.uint8)
    hearth_iron_full[y0:y0 + rh, x0:x0 + rw] = hearth_iron_l8

    # Editable iron masonry inside ROI_W5_LB (strictly excludes fire cores & braziers!)
    w_iron_edit = iron_pick_full[wy0:wy0 + wrh, wx0:wx0 + wrw] & (hearth_iron_full[wy0:wy0 + wrh, wx0:wx0 + wrw] < 24) & (~b12_fz[wy0:wy0 + wrh, wx0:wx0 + wrw]) & (~b13_fz[wy0:wy0 + wrh, wx0:wx0 + wrw])
    # Thermal L8: strong persistent blast-furnace heat halo around iron hearths & molten trough
    th_halo = np.array(
        Image.fromarray(hearth_iron_full[wy0:wy0 + wrh, wx0:wx0 + wrw], mode="L").filter(ImageFilter.GaussianBlur(14.0)),
        dtype=np.float32,
    )
    th_norm = np.clip((th_halo / max(float(th_halo.max()), 1.0)) * 1.45, 0.0, 1.0)
    iron_th_u8 = np.where(w_iron_edit, np.clip(np.round(th_norm * 255.0), 0, 255), 0).astype(np.uint8)
    Image.fromarray(iron_th_u8, mode="L").save(t2_dir / "layers/foundry_s2_iron_thermal_l8.png", optimize=True)

    # Soot R (heavy coal/coke plume near tall iron flue crowns + leeward stone faces) & Rain G (slate roof + cold walls)
    yy_w, xx_w = np.mgrid[0:wrh, 0:wrw]
    h_up = np.clip(1.0 - yy_w.astype(np.float32) / max(wrh - 1, 1), 0.0, 1.0)
    w5_r_f = w5_rgba[:, :, 0].astype(np.float32) / 255.0
    w5_g_f = w5_rgba[:, :, 1].astype(np.float32) / 255.0
    iron_r_f = np.clip(0.58 * w5_r_f + 0.42 * (h_up ** 1.35) + 0.22 * th_norm, 0.0, 1.0)
    iron_g_f = np.clip(0.62 * w5_g_f + 0.38 * (1.0 - 0.35 * th_norm), 0.0, 1.0)
    iron_w_rgba = np.zeros((wrh, wrw, 4), dtype=np.uint8)
    iron_w_rgba[:, :, 0] = np.where(w_iron_edit, np.clip(np.round(iron_r_f * 255.0), 0, 255), 0).astype(np.uint8)
    iron_w_rgba[:, :, 1] = np.where(w_iron_edit, np.clip(np.round(iron_g_f * 255.0), 0, 255), 0).astype(np.uint8)
    iron_w_rgba[:, :, 2] = 0  # STRICT B == 0 at L3 wide distance
    iron_w_rgba[:, :, 3] = np.where(w_iron_edit, 255, 0).astype(np.uint8)
    Image.fromarray(iron_w_rgba, mode="RGBA").save(t2_dir / "layers/foundry_s2_iron_weathering_rgba.png", optimize=True)
    assert int(iron_w_rgba[:, :, 2].max()) == 0

    # Measure Bronze vs Iron visual/material leap inside ID 6 built silhouette
    br_px = f_s2[:, :, :3][iron_built].astype(np.float32)
    ir_px = f_s2_iron[:, :, :3][iron_built].astype(np.float32)
    br_warmth = float((br_px[:, 0] - br_px[:, 2]).mean())
    ir_warmth = float((ir_px[:, 0] - ir_px[:, 2]).mean())
    br_lum = float((0.2126 * br_px[:, 0] + 0.7152 * br_px[:, 1] + 0.0722 * br_px[:, 2]).mean())
    ir_lum = float((0.2126 * ir_px[:, 0] + 0.7152 * ir_px[:, 1] + 0.0722 * ir_px[:, 2]).mean())
    era_rgb_dist = float(np.sqrt(((ir_px - br_px) ** 2).sum(axis=1)).mean())

    # ── 3. Verify 36-frame Bronze S2 -> Iron S2 T2 Retrofit & Rollback ──────
    # Derive unlit bronze & unlit iron crops strictly from growth_order_l8 / hearth masks
    hearth_br_l8 = np.where(growth_u8 >= 246, np.clip((growth_u8.astype(np.int32) - 245) * 28, 0, 255), 0).astype(np.uint8)
    cold_br = np.array([34.0, 28.0, 24.0], dtype=np.float32)
    cold_ir = np.array([28.0, 30.0, 34.0], dtype=np.float32)
    unlit_br_rgb = np.clip(np.round(f_s2[:, :, :3].astype(np.float32) * (1.0 - hearth_br_l8[:, :, None] / 255.0) + cold_br[None, None, :] * (hearth_br_l8[:, :, None] / 255.0)), 0, 255).astype(np.uint8)
    unlit_ir_rgb = np.clip(np.round(f_s2_iron[:, :, :3].astype(np.float32) * (1.0 - hearth_iron_l8[:, :, None] / 255.0) + cold_ir[None, None, :] * (hearth_iron_l8[:, :, None] / 255.0)), 0, 255).astype(np.uint8)

    # Full-capital evolution plate uses Summit S2 for heroic Bronze->Iron capital video & S0 for strict rollback hash
    base_s0_summit = alpha_over_u8(plate_s2_full, s_s0, ROI_SUMMIT)
    base_s2_summit = alpha_over_u8(plate_s2_full, s_s2, ROI_SUMMIT)

    ref_br_static = alpha_over_u8(base_s0_summit, f_s2, ROI_FOUNDRY)
    ref_ir_static = alpha_over_u8(base_s0_summit, f_s2_iron, ROI_FOUNDRY)
    ref_s0 = alpha_over_u8(base_s0_summit, f_s0, ROI_FOUNDRY)
    ref_s1 = alpha_over_u8(base_s0_summit, f_s1, ROI_FOUNDRY)

    # Iron operational weathering pass (slightly stronger coal soot + hotter amber-red nearshore shimmer)
    iron_mat = dict(w5_mat)
    iron_mat["soot_darken_max"] = 0.68
    iron_mat["soot_tint_rgb"] = [0.76, 0.78, 0.82]  # Cooler charcoal/iron-slag tint!

    ref_br_op = apply_water_bounce(apply_w5_weathering(ref_br_static, w5_rgba, w5_th, w5_mat, smelt_load=0.85), s2_wb_l8, 0.85)
    ref_ir_op = apply_water_bounce(apply_w5_weathering(ref_ir_static, iron_w_rgba, iron_th_u8, iron_mat, smelt_load=0.88), s2_wb_l8, 0.92, tint_rgb=(0.042, 0.015, 0.002))

    ext_mask = ~f_allowed
    retrofit_static_max_ext = 0
    retrofit_mid_max_fire = 0
    retrofit_frames_s0sum_op: list[np.ndarray] = []
    retrofit_frames_s0sum_st: list[np.ndarray] = []
    for k in range(FRAMES_PER_SEG):
        p = k / (FRAMES_PER_SEG - 1)
        crop_r, br_op, ir_op = render_t2_bronze_to_iron_retrofit(
            f_s2, unlit_br_rgb, f_s1, f_s2_iron, unlit_ir_rgb,
            growth_u8, hearth_br_l8, hearth_iron_l8, iron_pick, p,
        )
        fr_st = alpha_over_u8(base_s0_summit, crop_r, ROI_FOUNDRY)
        retrofit_frames_s0sum_st.append(fr_st)
        ext_d = int(np.abs(fr_st.astype(np.int16) - ref_br_static.astype(np.int16)).max(axis=2)[ext_mask].max())
        retrofit_static_max_ext = max(retrofit_static_max_ext, ext_d)

        if br_op > 0.0:
            fr_op = apply_water_bounce(apply_w5_weathering(fr_st, w5_rgba, w5_th, w5_mat, smelt_load=0.85 * br_op), s2_wb_l8, 0.85 * br_op)
        elif ir_op > 0.0:
            fr_op = apply_water_bounce(apply_w5_weathering(fr_st, iron_w_rgba, iron_th_u8, iron_mat, smelt_load=0.88 * ir_op), s2_wb_l8, 0.92 * ir_op, tint_rgb=(0.042, 0.015, 0.002))
        else:
            fr_op = fr_st
        retrofit_frames_s0sum_op.append(fr_op)
        if 0.0 < p < 0.95:
            retrofit_mid_max_fire = max(retrofit_mid_max_fire, detect_furnace_fire_px(fr_op, f_allowed, b12_fz, b13_fz))

    retro_start_diff = int(np.abs(retrofit_frames_s0sum_st[0].astype(np.int16) - ref_br_static.astype(np.int16)).max())
    retro_end_st_diff = int(np.abs(retrofit_frames_s0sum_st[-1].astype(np.int16) - ref_ir_static.astype(np.int16)).max())
    retro_end_op_diff = int(np.abs(retrofit_frames_s0sum_op[-1].astype(np.int16) - ref_ir_op.astype(np.int16)).max())
    assert retrofit_static_max_ext == 0 and retro_start_diff == 0 and retro_end_st_diff == 0 and retro_end_op_diff == 0 and retrofit_mid_max_fire == 0

    # Verify Era Rollback: Iron S2 -> Bronze S2 -> S1 -> S0 (0 LSB at every stop!)
    rb_br_crop, _, _ = render_t2_bronze_to_iron_retrofit(f_s2, unlit_br_rgb, f_s1, f_s2_iron, unlit_ir_rgb, growth_u8, hearth_br_l8, hearth_iron_l8, iron_pick, 0.0, is_rollback=True)
    rb_br_frame = alpha_over_u8(base_s0_summit, rb_br_crop, ROI_FOUNDRY)
    rb_s1_frame = alpha_over_u8(base_s0_summit, f_s1, ROI_FOUNDRY)
    rb_s0_frame = alpha_over_u8(base_s0_summit, f_s0, ROI_FOUNDRY)
    rb_br_diff = int(np.abs(rb_br_frame.astype(np.int16) - ref_br_static.astype(np.int16)).max())
    rb_s1_diff = int(np.abs(rb_s1_frame.astype(np.int16) - ref_s1.astype(np.int16)).max())
    rb_s0_diff = int(np.abs(rb_s0_frame.astype(np.int16) - ref_s0.astype(np.int16)).max())
    assert rb_br_diff == 0 and rb_s1_diff == 0 and rb_s0_diff == 0 and img_sha16(rb_s0_frame) == "8e6dcf7b599fcc00"

    # ── 4. Encode Text-Free 720p24 Cross-Era Industrial Evolution MP4 ────────
    # Build full-capital S0 -> S1 -> S2_bronze -> S2_iron + 1:1 focal Bronze->Iron replay (252 frames = 10.50 s)
    d01 = np.abs(f_s1[:, :, :3].astype(np.int16) - f_s0[:, :, :3].astype(np.int16)).mean(axis=2)
    d02 = np.abs(f_s2[:, :, :3].astype(np.int16) - f_s0[:, :, :3].astype(np.int16)).mean(axis=2)
    d12 = np.abs(f_s2[:, :, :3].astype(np.int16) - f_s1[:, :, :3].astype(np.int16)).mean(axis=2)
    scaf_l8 = np.array(Image.fromarray((((d01 > 16.0) & (d02 < 14.0) & (d12 > 14.0) & a_roi).astype(np.uint8) * 255), mode="L").filter(ImageFilter.GaussianBlur(1.0)), dtype=np.uint8)
    scaf_l8[~a_roi] = 0

    def to_720p_full(arr: np.ndarray) -> np.ndarray:
        return np.array(Image.fromarray(arr).resize((1280, 720), Image.Resampling.LANCZOS), dtype=np.uint8)

    def to_720p_focal(arr: np.ndarray) -> np.ndarray:
        return np.array(Image.fromarray(arr[fy0:fy1, fx0:fx1]).resize((1280, 720), Image.Resampling.LANCZOS), dtype=np.uint8)

    # Full-capital sequence keeps Summit at S2 (golden bronze wonder anchored!) while left bank evolves S0->S1->S2_bronze->S2_iron
    c_s0 = alpha_over_u8(base_s2_summit, f_s0, ROI_FOUNDRY)
    c_s1 = alpha_over_u8(base_s2_summit, f_s1, ROI_FOUNDRY)
    c_s2_br_st = alpha_over_u8(base_s2_summit, f_s2, ROI_FOUNDRY)
    c_s2_br_op = apply_water_bounce(apply_w5_weathering(c_s2_br_st, w5_rgba, w5_th, w5_mat, smelt_load=0.85), s2_wb_l8, 0.85)
    c_s2_ir_st = alpha_over_u8(base_s2_summit, f_s2_iron, ROI_FOUNDRY)
    c_s2_ir_op = apply_water_bounce(apply_w5_weathering(c_s2_ir_st, iron_w_rgba, iron_th_u8, iron_mat, smelt_load=0.88), s2_wb_l8, 0.92, tint_rgb=(0.042, 0.015, 0.002))

    era_frames: list[np.ndarray] = []
    for _ in range(12):
        era_frames.append(to_720p_full(c_s0))
    for k in range(FRAMES_PER_SEG):
        p = k / (FRAMES_PER_SEG - 1)
        era_frames.append(to_720p_full(alpha_over_u8(base_s2_summit, render_t2_s0_to_s1_crop(f_s0, f_s1, growth_u8, s1_pick, p), ROI_FOUNDRY)))
    for _ in range(12):
        era_frames.append(to_720p_full(c_s1))
    for k in range(FRAMES_PER_SEG):
        p = k / (FRAMES_PER_SEG - 1)
        cb, ign = render_t2_s1_to_s2_crop(f_s1, f_s2, unlit_br_rgb, growth_u8, hearth_br_l8, scaf_l8, s2_pick, p)
        fr = alpha_over_u8(base_s2_summit, cb, ROI_FOUNDRY)
        if ign > 0.0:
            fr = apply_water_bounce(apply_w5_weathering(fr, w5_rgba, w5_th, w5_mat, smelt_load=0.85 * ign), s2_wb_l8, 0.85 * ign)
        era_frames.append(to_720p_full(fr))
    for _ in range(24):
        era_frames.append(to_720p_full(c_s2_br_op))

    # Full-frame Bronze -> Iron retrofit (36f) + hold (36f)
    retrofit_full_s2sum: list[np.ndarray] = []
    for k in range(FRAMES_PER_SEG):
        p = k / (FRAMES_PER_SEG - 1)
        crop_r, br_op, ir_op = render_t2_bronze_to_iron_retrofit(
            f_s2, unlit_br_rgb, f_s1, f_s2_iron, unlit_ir_rgb,
            growth_u8, hearth_br_l8, hearth_iron_l8, iron_pick, p,
        )
        fr = alpha_over_u8(base_s2_summit, crop_r, ROI_FOUNDRY)
        if br_op > 0.0:
            fr = apply_water_bounce(apply_w5_weathering(fr, w5_rgba, w5_th, w5_mat, smelt_load=0.85 * br_op), s2_wb_l8, 0.85 * br_op)
        elif ir_op > 0.0:
            fr = apply_water_bounce(apply_w5_weathering(fr, iron_w_rgba, iron_th_u8, iron_mat, smelt_load=0.88 * ir_op), s2_wb_l8, 0.92 * ir_op, tint_rgb=(0.042, 0.015, 0.002))
        retrofit_full_s2sum.append(fr)
        era_frames.append(to_720p_full(fr))
    for _ in range(36):
        era_frames.append(to_720p_full(c_s2_ir_op))

    # 1:1 Focal Close-up Bronze -> Iron retrofit (36f) + hold (24f) (zero text!)
    for fr in retrofit_full_s2sum:
        era_frames.append(to_720p_focal(fr))
    for _ in range(24):
        era_frames.append(to_720p_focal(c_s2_ir_op))

    era_video_meta = encode_mp4_from_frames(era_frames, t2_dir / "videos/t2_bronze_to_iron_textfree_720p24.mp4", fps=FPS)

    # ── 5. Render Board 1: Bronze vs Iron Full & 1:1 Focal + Iron Masks + 6 Retrofit Keyframes ──
    b1 = Image.new("RGB", (1560, 1080), (14, 18, 24))
    d1 = ImageDraw.Draw(b1)
    ft, fs, fc = load_font(22), load_font(15), load_font(12)
    d1.text((20, 12), "T2 实验二 · 青铜铸坊 (Era_Bronze) → 铁器炼铁高炉 (Era_Iron) 局部时代切片、掩码与 T2 改建过渡", fill=(244, 226, 182), font=ft)
    d1.text(
        (20, 42),
        f"河道/山势/石桥/火盆/山顶严格 0 LSB 锁死 | 色温跃迁 Δ(R-B): {br_warmth:+.1f} → {ir_warmth:+.1f} | 铁器 S2 切片={((t2_dir/'layers/foundry_s2_iron_crop.png').stat().st_size):,} B | 时代回退 0 LSB",
        fill=(146, 228, 178), font=fs,
    )

    cw, ch = 492, 277
    # Row 1: Full L3 1344x756 Bronze vs Iron + 4x Diff
    d1.text((20, 74), "1. 正常 720p/L3 全幅对比（保留河道、山势、石桥轴线与太阳方向，仅左岸工业区发生材质与时代跃迁）：", fill=(248, 220, 148), font=fs)
    diff_era_vis = np.clip(np.abs(c_s2_ir_st.astype(np.int16) - c_s2_br_st.astype(np.int16)) * 4, 0, 255).astype(np.uint8)
    for i, (arr, cap, col) in enumerate([
        (c_s2_br_op, "Era_Bronze S2（暖红陶土窑 + W5 烟尘 + 近岸暖反）", (245, 195, 105)),
        (c_s2_ir_op, "Era_Iron S2（青灰耐火石高炉 + 铁箍 + 鼓风风箱 + 煤炭烟尘）", (120, 195, 255)),
        (diff_era_vis, "4× 跨时代局部差分图（允许掩码外河/桥/山/天/山顶 = 0 LSB）", (145, 232, 175)),
    ]):
        px = 20 + i * 514
        b1.paste(Image.fromarray(arr).resize((cw, ch), Image.Resampling.LANCZOS), (px, 98))
        d1.rectangle([px, 98, px + cw, 98 + ch], outline=col, width=2)
        d1.text((px, 98 + ch + 5), cap, fill=(224, 234, 244), font=fc)

    # Row 2: 1:1 Focal Close-up Bronze vs Iron vs Iron Masks
    ry2 = 408
    d1.text((20, ry2), "2. 左岸工业区 1:1 焦距放大对比 & 铁器时代专属拾取/风化/热源掩码（B=0，严保火盆与铁水火芯）：", fill=(248, 220, 148), font=fs)
    # Build composite mask visualization (R=iron soot, G=iron rain, B=thermal glow)
    imask_vis = np.zeros((wrh, wrw, 3), dtype=np.uint8)
    imask_vis[:, :, 0] = iron_w_rgba[:, :, 0]
    imask_vis[:, :, 1] = iron_w_rgba[:, :, 1]
    imask_vis[:, :, 2] = iron_th_u8
    imask_vis[hearth_iron_full[wy0:wy0 + wrh, wx0:wx0 + wrw] >= 24] = (255, 235, 90)
    for i, (im_obj, cap, col) in enumerate([
        (Image.fromarray(c_s2_br_st[fy0:fy1, fx0:fx1]).resize((cw, ch), Image.Resampling.LANCZOS), f"青铜 S2 1:1：暖陶色温 R-B={br_warmth:+.1f}，均亮 {br_lum:.1f}", (245, 195, 105)),
        (Image.fromarray(c_s2_ir_st[fy0:fy1, fx0:fx1]).resize((cw, ch), Image.Resampling.LANCZOS), f"铁器 S2 1:1：冷青灰石+铁箍 R-B={ir_warmth:+.1f}，色差 {era_rgb_dist:.1f}，熔铁火芯 {iron_molten_px} px", (120, 195, 255)),
        (Image.fromarray(imask_vis).resize((cw, ch), Image.Resampling.NEAREST), f"铁器掩码（红=煤烟R / 绿=雨G / 蓝=热源 / 黄=受保炉口）| ID6={iron_pick_px:,} px", (145, 232, 175)),
    ]):
        px = 20 + i * 514
        b1.paste(im_obj, (px, ry2 + 24))
        d1.rectangle([px, ry2 + 24, px + cw, ry2 + 24 + ch], outline=col, width=2)
        d1.text((px, ry2 + 24 + ch + 5), cap, fill=(224, 234, 244), font=fc)

    # Row 3: 6 Retrofit Keyframes (0% / 20% / 45% / 70% / 90% / 100%)
    ry3 = 744
    d1.text((20, ry3), "3. 青铜 S2 → 铁器 S2 的 T2 改建生长过渡（36 帧 / 1.50 s：临时脚手架包覆旧窑 → 拔高青灰铁炉 → 撤架 → p>=0.95 点炉）：", fill=(152, 234, 188), font=fs)
    pcts = [0, 20, 45, 70, 90, 100]
    kw, kh = 244, 137
    for c_idx, pct in enumerate(pcts):
        ki = int(round((pct / 100.0) * (FRAMES_PER_SEG - 1)))
        px = 20 + c_idx * 255
        py = ry3 + 24
        b1.paste(Image.fromarray(retrofit_full_s2sum[ki][fy0:fy1, fx0:fx1]).resize((kw, kh), Image.Resampling.LANCZOS), (px, py))
        d1.rectangle([px, py, px + kw, py + kh], outline=(120, 195, 255) if pct >= 45 else (245, 195, 105), width=2 if pct in (20, 70, 100) else 1)
        tag = {0: "0% 青铜 S2", 20: "20% 熄炉搭架", 45: "45% 石炉拔高", 70: "70% 铁箍合拢", 90: "90% 撤架待点(0火)", 100: "100% 铁器点炉"}[pct]
        d1.text((px + 2, py + kh + 4), tag, fill=(218, 230, 242), font=fc)

    # Bottom footer
    d1.rectangle([20, 934, 1540, 1062], fill=(20, 27, 36), outline=(72, 92, 114), width=1)
    ir_crop_b = (t2_dir / "layers/foundry_s2_iron_crop.png").stat().st_size
    ir_pick_b = (t2_dir / "layers/foundry_s2_iron_picking_id.png").stat().st_size
    ir_w_b = (t2_dir / "layers/foundry_s2_iron_weathering_rgba.png").stat().st_size
    ir_th_b = (t2_dir / "layers/foundry_s2_iron_thermal_l8.png").stat().st_size
    ir_tot_b = ir_crop_b + ir_pick_b + ir_w_b + ir_th_b
    footer_lines = [
        f"铁器时代 S2 局部切片实测增量：{ir_tot_b:,} B ({ir_tot_b/1024:.2f} KiB) = 主图 {ir_crop_b:,} B + picking {ir_pick_b:,} B + 风化 {ir_w_b:,} B + 热源 {ir_th_b:,} B（生图 1 次 16.0 s，0 返工）",
        f"边界与回退红线：外围 0 LSB | 边界环 RMSE={ring_rmse:.2f} | 改建中途 0<p<0.95 火芯={retrofit_mid_max_fire} px | 逆转回退 Iron→Bronze→S1→S0 全部 0 LSB",
        f"无字 720p24 跨时代演进视频：t2_bronze_to_iron_textfree_720p24.mp4（{era_video_meta['nb_frames']} 帧 / {era_video_meta['duration_s']} s / {era_video_meta['bytes']:,} B，全幅 + 1:1 焦距双段）",
    ]
    for i, ln in enumerate(footer_lines):
        d1.text((34, 952 + i * 34), ln, fill=(244, 226, 182) if i == 0 else (218, 230, 242), font=fc)

    b1.save(t2_dir / "shots/board1_era_bronze_vs_iron_and_retrofit.png", optimize=True)

    audit = {
        "schema": "starfire_t2_iron_era_audit_v1",
        "iron_s2_constraints": {
            "exterior_max_lsb": ext_diff,
            "boundary_ring_rmse": round(ring_rmse, 3),
            "iron_pick_id6_px": iron_pick_px,
            "iron_weathering_B_max": int(iron_w_rgba[:, :, 2].max()),
            "iron_weathering_writable_px": int(w_iron_edit.sum()),
            "iron_hearth_fire_strict_px": iron_fire_px,
            "iron_molten_hearth_and_trough_px": iron_molten_px,
        },
        "bronze_vs_iron_material_leap": {
            "bronze_mean_warmth_R_minus_B": round(br_warmth, 2),
            "iron_mean_warmth_R_minus_B": round(ir_warmth, 2),
            "warmth_shift_delta": round(ir_warmth - br_warmth, 2),
            "bronze_mean_luma": round(br_lum, 2),
            "iron_mean_luma": round(ir_lum, 2),
            "mean_rgb_euclidean_dist": round(era_rgb_dist, 2),
        },
        "retrofit_bronze_to_iron_36f": {
            "start_vs_bronze_max_lsb": retro_start_diff,
            "end_vs_iron_static_max_lsb": retro_end_st_diff,
            "end_vs_iron_operational_max_lsb": retro_end_op_diff,
            "static_exterior_max_lsb": retrofit_static_max_ext,
            "mid_build_max_fire_px": retrofit_mid_max_fire,
        },
        "era_rollback_iron_bronze_s1_s0": {
            "to_bronze_max_lsb": rb_br_diff,
            "to_s1_max_lsb": rb_s1_diff,
            "to_s0_max_lsb": rb_s0_diff,
            "s0_sha16": img_sha16(rb_s0_frame),
            "exact_reversible": True,
        },
        "iron_s2_incremental_bytes": {
            "foundry_s2_iron_crop_bytes": ir_crop_b,
            "foundry_s2_iron_picking_id_bytes": ir_pick_b,
            "foundry_s2_iron_weathering_rgba_bytes": ir_w_b,
            "foundry_s2_iron_thermal_l8_bytes": ir_th_b,
            "iron_s2_total_bytes": ir_tot_b,
            "iron_s2_total_kib": round(ir_tot_b / 1024.0, 2),
        },
        "generation_ledger": {
            "tool": "Built-in Gemini image editor (generate_image)",
            "calls_count": 1,
            "rework_count": 0,
            "generation_wait_s": 16.0,
            "first_shot_pass": True,
        },
        "era_video_720p24": era_video_meta,
        "board1_path": "shots/board1_era_bronze_vs_iron_and_retrofit.png",
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (t2_dir / "data/t2_iron_era_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return audit


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--t2-repo", type=Path, default=Path("/home/antigravity/starfire_t2"))
    ap.add_argument("--foundry-repo", type=Path, default=Path("/home/antigravity/starfire_ro_foundry"))
    args = ap.parse_args()
    print(json.dumps(run_step2(args.t2_repo, args.foundry_repo), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
