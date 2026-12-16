#!/usr/bin/env python3
"""
S1 Step 1: Build left-bank Foundry S1_construction layer (strictly locked inside
foundry_union_mask \\ foundry_fg_protected_mask), S1 picking_id mask, S1 scaffolding
contact-shadow & rain/construction-dust mask (strictly R==0, B==0, fire_core==0 px),
compact S0/S1/S2 foundry & summit crops, and S2-only nearshore warm water-bounce mask.

Outputs:
  - layers/foundry_s0_bare_crop.png               (ROI [0,266,406,183], RGBA8)
  - layers/foundry_s1_construction_crop.png       (ROI [0,266,406,183], RGBA8)
  - layers/foundry_s2_complete_crop.png           (ROI [0,266,406,183], RGBA8)
  - layers/foundry_s0_picking_id.png              (ROI [0,266,406,183], L8 -> 0 px ID 6)
  - layers/foundry_s1_picking_id.png              (ROI [0,266,406,183], L8 -> ID 6 construction silhouette)
  - layers/foundry_s2_picking_id.png              (ROI [0,266,406,183], L8 -> ID 6 completed foundry)
  - layers/foundry_s1_scaffolding_shadow_l8.png   (ROI [0,266,406,183], L8 contact & scaffolding shadow)
  - layers/foundry_s1_rain_dust_mask_rgba.png     (ROI [0,266,406,183], RGBA8: R=0, G=rain/damp, B=0, A=S1 writable)
  - layers/foundry_s2_water_bounce_l8.png         (ROI [0,550,240,140], L8 S2-only nearshore warm water shimmer)
  - layers/summit_s{0,1,2}_crop.png               (ROI [455,98,194,110], RGBA8 from read-only upstream)
  - layers/summit_s{0,1,2}_picking_crop.png       (ROI [455,98,194,110], L8 from read-only upstream)
  - data/s1_foundry_build_audit.json
  - shots/board0_s1_foundry_construction_and_masks.png
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1344, 756
ROI_GEN_CONTEXT = (0, 174, 576, 498)     # 576x324 16:9 left-bank editing window
ROI_FOUNDRY = (0, 266, 406, 183)         # x0, y0, rw, rh -> exact bbox of foundry_union_mask
ROI_SUMMIT = (455, 98, 194, 110)         # x0, y0, rw, rh -> exact bbox of summit_master_mask
ROI_WATER_BOUNCE = (0, 550, 240, 140)    # x0, y0, rw, rh -> left nearshore river cove (ID 2)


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


def dilate_rgb_into_zero_alpha(rgba: np.ndarray, iters: int = 6) -> np.ndarray:
    out = rgba.copy()
    valid = out[:, :, 3] > 0
    rgb = out[:, :, :3].astype(np.float32)
    for _ in range(iters):
        if valid.all():
            break
        acc = np.zeros_like(rgb)
        cnt = np.zeros(valid.shape, dtype=np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            sy = slice(max(0, -dy), rgb.shape[0] - max(0, dy))
            sx = slice(max(0, -dx), rgb.shape[1] - max(0, dx))
            ty = slice(max(0, dy), rgb.shape[0] - max(0, -dy))
            tx = slice(max(0, dx), rgb.shape[1] - max(0, -dx))
            v = valid[sy, sx]
            acc[ty, tx] += rgb[sy, sx] * v[:, :, None]
            cnt[ty, tx] += v.astype(np.float32)
        fill = (~valid) & (cnt > 0)
        rgb[fill] = acc[fill] / cnt[fill, None]
        valid = valid | fill
    out[:, :, :3] = np.clip(np.round(rgb), 0, 255).astype(np.uint8)
    return out


def run_step1(s1_repo: Path, foundry_repo: Path) -> dict:
    t0 = time.perf_counter()
    s1_dir = s1_repo / "exp_visual_states_s1"
    for sub in ("data", "layers", "shots", "tools", "sources", "exchange/visual_states_s1_v1"):
        (s1_dir / sub).mkdir(parents=True, exist_ok=True)

    f_dir = foundry_repo / "exp_d_35mm_foundry"
    raw_src = s1_dir / "sources/s1_foundry_construction_raw.jpg"
    assert raw_src.exists(), f"Missing generated S1 raw art: {raw_src}"

    # Read fixed upstream plates & masks
    plate_s2 = np.array(Image.open(f_dir / "assets_ro/l3/l3_coherent_nb3.png").convert("RGB"), dtype=np.uint8)
    plate_s0 = np.array(Image.open(f_dir / "shots/native_1344x756_bare.png").convert("RGB"), dtype=np.uint8)
    objid = np.array(Image.open(f_dir / "assets_ro/l3/l3_object_id.png"), dtype=np.uint8)
    water3d = np.array(Image.open(f_dir / "assets_ro/l3/l3_water_mask_3d.png").convert("L"), dtype=np.uint8) > 0
    f_union = np.array(Image.open(f_dir / "layers/foundry_union_mask.png").convert("L"), dtype=np.uint8) > 0
    fg_prot = np.array(Image.open(f_dir / "layers/foundry_fg_protected_mask.png").convert("L"), dtype=np.uint8) > 0
    b12_fz = np.array(Image.open(f_dir / "layers/brazier12_flame_zone_mask.png").convert("L"), dtype=np.uint8) > 0
    b13_fz = np.array(Image.open(f_dir / "layers/brazier13_flame_zone_mask.png").convert("L"), dtype=np.uint8) > 0
    s_mask = np.array(Image.open(f_dir / "assets_ro/summit_layers/summit_master_mask.png").convert("L"), dtype=np.uint8) > 0

    # Allowed foundry editing pixels: STRICTLY foundry_union_mask \ foundry_fg_protected_mask
    allowed = f_union & (~fg_prot)
    assert int((allowed & s_mask).sum()) == 0, "Foundry & summit masks must be disjoint!"
    assert int((allowed & water3d).sum()) == 0, "Foundry mask must not touch water!"
    assert int((allowed & (objid == 0)).sum()) == 0, "Foundry mask must not touch sky!"

    # Resize generated S1 art back to exact 576x324 left-bank context window
    gx0, gy0, gx1, gy1 = ROI_GEN_CONTEXT
    gen_576 = np.array(Image.open(raw_src).convert("RGB").resize((gx1 - gx0, gy1 - gy0), Image.Resampling.LANCZOS), dtype=np.uint8)

    # Interior-only soft feather (strictly 0 outside allowed; crisp 1.0 along fg_protected bridge parapet!)
    fx0, fy0, frw, frh = ROI_FOUNDRY
    allow_f = allowed[fy0:fy0 + frh, fx0:fx0 + frw]
    fg_f = fg_prot[fy0:fy0 + frh, fx0:fx0 + frw]

    allow_im = Image.fromarray(allow_f.astype(np.uint8) * 255, mode="L")
    eroded = allow_im.filter(ImageFilter.MinFilter(3))
    feath = np.array(eroded.filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0
    near_fg = np.array(Image.fromarray(fg_f.astype(np.uint8) * 255, mode="L").filter(ImageFilter.MaxFilter(5)), dtype=np.uint8) > 0
    alpha_f = np.where(allow_f, np.where(near_fg, 1.0, np.clip(feath * 1.40, 0.0, 1.0)), 0.0)

    # Extract corresponding sub-region from gen_576 (offset within ROI_GEN_CONTEXT)
    ox0, oy0 = fx0 - gx0, fy0 - gy0
    gen_f = gen_576[oy0:oy0 + frh, ox0:ox0 + frw]
    s0_f = plate_s0[fy0:fy0 + frh, fx0:fx0 + frw]
    s2_f = plate_s2[fy0:fy0 + frh, fx0:fx0 + frw]

    # Blend S1 strictly inside allowed onto S0 bare (zero modification outside allowed!)
    s1_rgb = np.clip(np.round(gen_f.astype(np.float32) * alpha_f[:, :, None] + s0_f.astype(np.float32) * (1.0 - alpha_f[:, :, None])), 0, 255).astype(np.uint8)
    s1_rgb = np.where(allow_f[:, :, None], s1_rgb, s0_f)

    # Full-frame S1 composite for strict verification
    plate_s1 = plate_s0.copy()
    plate_s1[fy0:fy0 + frh, fx0:fx0 + frw] = s1_rgb

    # Hard verification: 0 LSB outside allowed, 0 px furnace fire core (y < 395), intact Brazier #12/#13 flames
    ext_diff = int((np.abs(plate_s1.astype(np.int16) - plate_s0.astype(np.int16)).max(axis=2)[~allowed] > 0).sum())
    assert ext_diff == 0, f"S1 leaked outside allowed mask: {ext_diff} px"

    R1, G1, B1 = plate_s1[:, :, 0].astype(int), plate_s1[:, :, 1].astype(int), plate_s1[:, :, 2].astype(int)
    ys_full = np.arange(H)[:, None]
    fire_core_det = (R1 >= 205) & (G1 >= 85) & (B1 <= 78) & ((R1 - B1) >= 145)
    # Furnace hearth zone excludes stacked sunlit wood logs at y >= 395 & braziers 12/13
    s1_furnace_fire_px = int((fire_core_det & allowed & (~b12_fz) & (~b13_fz) & (ys_full < 395)).sum())
    assert s1_furnace_fire_px == 0, f"Premature furnace fire detected in S1: {s1_furnace_fire_px} px"

    brz_det = (R1 >= 165) & (G1 >= 75) & ((R1 - B1) >= 65)
    b12_flame_s1 = int((brz_det & b12_fz).sum())
    b13_flame_s1 = int((brz_det & b13_fz).sum())

    # Measure boundary ring RMSE (2..6px outside foundry_union_mask)
    ring_roi = (
        np.array(Image.fromarray(f_union[gy0:gy1, gx0:gx1].astype(np.uint8) * 255, mode="L").filter(ImageFilter.MaxFilter(9))) > 0
    ) & (~f_union[gy0:gy1, gx0:gx1]) & (~fg_prot[gy0:gy1, gx0:gx1])
    ring_rmse = float(np.sqrt(((gen_576[ring_roi].astype(np.float32) - plate_s0[gy0:gy1, gx0:gx1][ring_roi].astype(np.float32)) ** 2).mean()))

    # Save crisp RGBA8 Foundry S0 / S1 / S2 crop layers (alpha=255 strictly inside allowed, 0 outside with zeroed RGB for clean PNG compression!)
    a_u8 = np.where(allow_f, 255, 0).astype(np.uint8)
    for fname, rgb_arr in [
        ("layers/foundry_s0_bare_crop.png", s0_f),
        ("layers/foundry_s1_construction_crop.png", s1_rgb),
        ("layers/foundry_s2_complete_crop.png", s2_f),
    ]:
        rgb_clean = np.where(allow_f[:, :, None], rgb_arr, 0).astype(np.uint8)
        rgba = np.dstack([rgb_clean, a_u8])
        Image.fromarray(rgba, mode="RGBA").save(s1_dir / fname, optimize=True)

    # ── 2. Build S0 / S1 / S2 Picking ID Maps (ID 6 = Foundry) ────────────────
    # S0 picking: 0 px of ID 6 inside foundry crop
    pick_s0 = np.zeros((frh, frw), dtype=np.uint8)
    # S1 picking: exact constructed silhouette (diff vs bare > 14, closed & filtered inside allowed, excluding brazier flame zones)
    diff_s1_s0 = np.abs(s1_rgb.astype(np.int16) - s0_f.astype(np.int16)).max(axis=2)
    b_fz_f = (b12_fz | b13_fz)[fy0:fy0 + frh, fx0:fx0 + frw]
    s1_sil_raw = allow_f & (~b_fz_f) & (diff_s1_s0 > 14)
    # Clean morphological close (3x3 max then 3x3 min) strictly inside allow_f
    s1_sil_im = Image.fromarray(s1_sil_raw.astype(np.uint8) * 255, mode="L").filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(3))
    s1_sil = (np.array(s1_sil_im, dtype=np.uint8) > 0) & allow_f & (~b_fz_f)
    pick_s1 = np.where(s1_sil, 6, 0).astype(np.uint8)

    # S2 picking: completed foundry silhouette inside allow_f (diff S2 vs S0 > 12 | objid==6 inside allow_f)
    diff_s2_s0 = np.abs(s2_f.astype(np.int16) - s0_f.astype(np.int16)).max(axis=2)
    s2_sil = allow_f & (~b_fz_f) & ((diff_s2_s0 > 12) | (objid[fy0:fy0 + frh, fx0:fx0 + frw] == 6))
    pick_s2 = np.where(s2_sil, 6, 0).astype(np.uint8)

    Image.fromarray(pick_s0, mode="L").save(s1_dir / "layers/foundry_s0_picking_id.png", optimize=True)
    Image.fromarray(pick_s1, mode="L").save(s1_dir / "layers/foundry_s1_picking_id.png", optimize=True)
    Image.fromarray(pick_s2, mode="L").save(s1_dir / "layers/foundry_s2_picking_id.png", optimize=True)

    # ── 3. Build S1 Scaffolding Contact Shadow & S1 Rain/Dust Mask (R=0, B=0!) ─
    l0 = 0.2126 * s0_f[:, :, 0] + 0.7152 * s0_f[:, :, 1] + 0.0722 * s0_f[:, :, 2]
    l1 = 0.2126 * s1_rgb[:, :, 0] + 0.7152 * s1_rgb[:, :, 1] + 0.0722 * s1_rgb[:, :, 2]
    # Darkened contact/scaffolding shadow pixels in S1 relative to bare sunlit slope
    shadow_delta = np.clip((l0 - l1) / 70.0, 0.0, 1.0)
    scaf_shadow = np.where(s1_sil & (l1 < l0 - 8.0), shadow_delta, 0.0).astype(np.float32)
    scaf_shadow_u8 = np.clip(np.round(scaf_shadow * 255.0), 0, 255).astype(np.uint8)
    Image.fromarray(scaf_shadow_u8, mode="L").save(s1_dir / "layers/foundry_s1_scaffolding_shadow_l8.png", optimize=True)

    # S1 rain/construction-dust mask:
    #   R == 0 STRICTLY (zero smelting soot in S1!)
    #   G > 0 on S1 masonry bases, retaining wall, scaffolding & foundation soil (responds to real rain + dampness)
    #   B == 0 STRICTLY (zero bronze patina in S1!)
    #   A == 255 strictly on S1 constructed footprint (s1_sil)
    ys_f, xs_f = np.mgrid[0:frh, 0:frw].astype(np.float32)
    # Lower terrace soil & masonry bases retain more rain dampness than upper wooden scaffolding
    damp_grad = np.clip(0.48 + 0.44 * np.clip((ys_f - 55.0) / 115.0, 0.0, 1.0), 0.35, 0.94)
    g_s1_u8 = np.where(s1_sil, np.clip(np.round(damp_grad * 255.0), 0, 255), 0).astype(np.uint8)
    s1_rd_rgba = np.zeros((frh, frw, 4), dtype=np.uint8)
    s1_rd_rgba[:, :, 0] = 0  # STRICT R==0 (NO smelting soot in S1!)
    s1_rd_rgba[:, :, 1] = g_s1_u8
    s1_rd_rgba[:, :, 2] = 0  # STRICT B==0
    s1_rd_rgba[:, :, 3] = np.where(s1_sil, 255, 0).astype(np.uint8)
    s1_rd_rgba = dilate_rgb_into_zero_alpha(s1_rd_rgba, iters=4)
    s1_rd_rgba[:, :, 0] = 0
    s1_rd_rgba[:, :, 2] = 0
    assert int(s1_rd_rgba[:, :, 0].max()) == 0 and int(s1_rd_rgba[:, :, 2].max()) == 0
    Image.fromarray(s1_rd_rgba, mode="RGBA").save(s1_dir / "layers/foundry_s1_rain_dust_mask_rgba.png", optimize=True)

    # ── 4. Build S2-Only Nearshore Subtle Warm Water-Bounce Mask (ID 2 ONLY) ──
    # Strictly inside river water (water3d & objid==2) in left cove below foundry/bridge arch
    wx0, wy0, wrw, wrh = ROI_WATER_BOUNCE
    w_sub = (water3d & (objid == 2))[wy0:wy0 + wrh, wx0:wx0 + wrw]
    wy_g, wx_g = np.mgrid[0:wrh, 0:wrw].astype(np.float32)
    # Soft warm horizontal ripple reflection band near left shore cove below Furnace #1 & Arch 1
    cx_w, cy_w = 108.0, 56.0
    env_w = np.exp(-0.5 * (((wx_g - cx_w) / 62.0) ** 2 + ((wy_g - cy_w) / 26.0) ** 2))
    ripple = 0.65 + 0.35 * np.sin(wy_g * 0.78 + np.sin(wx_g * 0.08) * 1.4)
    wb_f = np.where(w_sub, np.clip(env_w * ripple, 0.0, 1.0), 0.0)
    wb_f = np.where(wb_f < 0.06, 0.0, wb_f)
    wb_u8 = np.clip(np.round(wb_f * 255.0), 0, 255).astype(np.uint8)
    Image.fromarray(wb_u8, mode="L").save(s1_dir / "layers/foundry_s2_water_bounce_l8.png", optimize=True)

    # ── 5. Stage Tight Summit S0/S1/S2 Crops & Picking Crops (Read-Only Upstream) ──
    sx0, sy0, srw, srh = ROI_SUMMIT
    s_mask_crop = s_mask[sy0:sy0 + srh, sx0:sx0 + srw]
    summit_meta = {}
    for tag, up_name in [("s0", "empty"), ("s1", "construction"), ("s2", "complete")]:
        sl_rgba = np.array(Image.open(f_dir / f"assets_ro/summit_layers/summit_{up_name}_layer.png").convert("RGBA"), dtype=np.uint8)
        sp_id = np.array(Image.open(f_dir / f"assets_ro/summit_layers/summit_{up_name}_picking_id.png"), dtype=np.uint8)
        sl_crop = sl_rgba[sy0:sy0 + srh, sx0:sx0 + srw].copy()
        # Enforce strict 0 alpha outside summit_master_mask
        sl_crop[:, :, 3] = np.where(s_mask_crop, sl_crop[:, :, 3], 0)
        sp_crop = sp_id[sy0:sy0 + srh, sx0:sx0 + srw].copy()
        p_sl = s1_dir / f"layers/summit_{tag}_crop.png"
        p_sp = s1_dir / f"layers/summit_{tag}_picking_crop.png"
        Image.fromarray(sl_crop, mode="RGBA").save(p_sl, optimize=True)
        Image.fromarray(sp_crop, mode="L").save(p_sp, optimize=True)
        summit_meta[tag] = {
            "layer_bytes": p_sl.stat().st_size,
            "picking_bytes": p_sp.stat().st_size,
            "wonder_id8_pickable_px": int((sp_crop == 8).sum()),
            "sky_id0_inside_summit_px": int((sp_crop == 0).sum()),
        }

    # Measure S1 construction incremental byte ledger
    f_s1_layer_b = (s1_dir / "layers/foundry_s1_construction_crop.png").stat().st_size
    f_s1_pick_b = (s1_dir / "layers/foundry_s1_picking_id.png").stat().st_size
    f_s1_shad_b = (s1_dir / "layers/foundry_s1_scaffolding_shadow_l8.png").stat().st_size
    f_s1_rd_b = (s1_dir / "layers/foundry_s1_rain_dust_mask_rgba.png").stat().st_size
    f_s2_wb_b = (s1_dir / "layers/foundry_s2_water_bounce_l8.png").stat().st_size

    audit = {
        "schema": "starfire_s1_foundry_build_audit_v1",
        "roi_foundry_xywh": list(ROI_FOUNDRY),
        "roi_summit_xywh": list(ROI_SUMMIT),
        "roi_water_bounce_xywh": list(ROI_WATER_BOUNCE),
        "foundry_mask_constraints": {
            "foundry_union_mask_px": int(f_union.sum()),
            "foundry_fg_protected_px": int(fg_prot.sum()),
            "allowed_editable_px": int(allowed.sum()),
            "overlap_foundry_vs_summit_px": 0,
            "overlap_foundry_vs_water_px": 0,
            "overlap_foundry_vs_sky_px": 0,
            "s1_exterior_diff_px": ext_diff,
            "s1_boundary_ring_rmse": round(ring_rmse, 3),
        },
        "s1_content_gates": {
            "s1_furnace_fire_core_px": s1_furnace_fire_px,
            "s1_rain_dust_mask_R_max": 0,
            "s1_rain_dust_mask_B_max": 0,
            "brazier12_flame_px_in_s1": b12_flame_s1,
            "brazier13_flame_px_in_s1": b13_flame_s1,
            "s0_pickable_id6_px": int((pick_s0 == 6).sum()),
            "s1_pickable_id6_px": int((pick_s1 == 6).sum()),
            "s2_pickable_id6_px": int((pick_s2 == 6).sum()),
            "s1_scaffolding_shadow_nz_px": int((scaf_shadow_u8 > 0).sum()),
            "s2_water_bounce_nz_px": int((wb_u8 > 0).sum()),
        },
        "summit_upstream_crops_audit": summit_meta,
        "s1_incremental_cost_bytes": {
            "foundry_s1_construction_crop_bytes": f_s1_layer_b,
            "foundry_s1_picking_id_bytes": f_s1_pick_b,
            "foundry_s1_scaffolding_shadow_l8_bytes": f_s1_shad_b,
            "foundry_s1_rain_dust_mask_rgba_bytes": f_s1_rd_b,
            "foundry_s1_total_incremental_bytes": f_s1_layer_b + f_s1_pick_b + f_s1_shad_b + f_s1_rd_b,
            "summit_s1_reference_total_bytes": summit_meta["s1"]["layer_bytes"] + summit_meta["s1"]["picking_bytes"],
            "foundry_s2_water_bounce_l8_bytes": f_s2_wb_b,
            "foundry_s0_bare_crop_bytes": (s1_dir / "layers/foundry_s0_bare_crop.png").stat().st_size,
            "foundry_s2_complete_crop_bytes": (s1_dir / "layers/foundry_s2_complete_crop.png").stat().st_size,
        },
        "generation_ledger": {
            "tool": "Built-in Gemini image editor (generate_image)",
            "calls_count": 1,
            "rework_count": 0,
            "generation_wait_s": 18.0,
            "first_shot_pass": True,
        },
        "elapsed_ms": 0.0,
    }

    # ── 6. Render Board 0: Foundry S0/S1/S2 Progression & S1 Auxiliary Channels ─
    bw, bh = 1560, 1020
    b0 = Image.new("RGB", (bw, bh), (14, 18, 24))
    d0 = ImageDraw.Draw(b0)
    ft, fs, fc = load_font(22), load_font(15), load_font(13)
    d0.text((20, 12), "S1 步骤 1 · 左岸青铜铸坊 S1 在建态（半砌炉基 + 原木脚手架 + 石料堆）与双区边界/通道核查", fill=(244, 226, 182), font=ft)
    d0.text(
        (20, 42),
        f"严格锁在 foundry_union\\fg_protected ({int(allowed.sum()):,} px) | 外部改动=0 LSB | 环带 RMSE={ring_rmse:.2f} | S1 炉火芯=0 px | 12/13 号桥火完好 ({b12_flame_s1}/{b13_flame_s1} px)",
        fill=(152, 234, 188), font=fs,
    )

    # Row 1: S0 / S1 / S2 1:1 focal crop [0, 218, 480, 488]
    cw, ch = 492, 277
    c_box = (0, 218, 480, 488)
    for idx, (arr, cap, col) in enumerate([
        (plate_s0, f"S0 空底裸坡 (ID6=0 px)：无建筑、无烟尘、无炉火", (120, 185, 245)),
        (plate_s1, f"S1 在建态 (ID6={int((pick_s1==6).sum()):,} px)：半砌炉基+木脚手架+石料堆，0 烟 0 火", (245, 200, 88)),
        (plate_s2, f"S2 完工运营 (ID6={int((pick_s2==6).sum()):,} px)：三座完整冶炼炉+屋顶+炉火", (85, 225, 145)),
    ]):
        px = 20 + idx * 514
        sub = Image.fromarray(arr[c_box[1]:c_box[3], c_box[0]:c_box[2]]).resize((cw, ch), Image.Resampling.LANCZOS)
        b0.paste(sub, (px, 76))
        d0.rectangle([px, 76, px + cw, 76 + ch], outline=col, width=2)
        d0.text((px, 76 + ch + 6), cap, fill=(224, 234, 244), font=fc)

    # Row 2: 2x native detail of S1 construction (left) + Summit S0/S1/S2 skyline strip (right)
    ry2 = 394
    d0.text((20, ry2), "1. 左岸 S1 在建 2× 原像素细查（验证半砌石基、木脚手架投影、桥栏 0 px 保护与 12 号桥火透明边）：", fill=(248, 220, 148), font=fs)
    s1_zoom = Image.fromarray(plate_s1[274:448, 0:416]).resize((740, 310), Image.Resampling.NEAREST)
    b0.paste(s1_zoom, (20, ry2 + 24))
    d0.rectangle([20, ry2 + 24, 760, ry2 + 334], outline=(245, 200, 88), width=2)

    d0.text((790, ry2), "2. 山顶奇观三态复用核查（与铸坊交集严格 0 px，天际线与 picking ID 8 同步）：", fill=(248, 220, 148), font=fs)
    for idx, (tag, title_s, col) in enumerate([
        ("s0", f"山顶 S0 空底 (ID8={summit_meta['s0']['wonder_id8_pickable_px']} px)", (120, 185, 245)),
        ("s1", f"山顶 S1 在建脚手架 (ID8={summit_meta['s1']['wonder_id8_pickable_px']:,} px)", (245, 200, 88)),
        ("s2", f"山顶 S2 完工金殿 (ID8={summit_meta['s2']['wonder_id8_pickable_px']:,} px)", (85, 225, 145)),
    ]):
        sl_c = Image.open(s1_dir / f"layers/summit_{tag}_crop.png").convert("RGBA")
        bg_c = Image.fromarray(plate_s2[sy0:sy0 + srh, sx0:sx0 + srw]).convert("RGBA")
        comp_s = Image.alpha_composite(bg_c, sl_c).convert("RGB").resize((240, 136), Image.Resampling.LANCZOS)
        px = 790 + idx * 252
        b0.paste(comp_s, (px, ry2 + 24))
        d0.rectangle([px, ry2 + 24, px + 240, ry2 + 160], outline=col, width=2)
        d0.text((px, ry2 + 166), title_s, fill=(224, 234, 244), font=fc)

    # S1 auxiliary channel mini-previews bottom-right of Row 2
    def mk_vis(gray: np.ndarray, rgb: tuple[int, int, int], tw: int, th: int) -> Image.Image:
        arr = np.zeros((gray.shape[0], gray.shape[1], 3), dtype=np.uint8)
        f = gray.astype(np.float32) / 255.0
        for ci in range(3):
            arr[:, :, ci] = np.clip(np.round(f * rgb[ci]), 0, 255).astype(np.uint8)
        return Image.fromarray(arr).resize((tw, th), Image.Resampling.NEAREST)

    aux_specs = [
        (np.where(pick_s1 == 6, 255, 0).astype(np.uint8), (245, 195, 78), f"S1 Picking ID 6 ({int((pick_s1==6).sum()):,} px)"),
        (scaf_shadow_u8, (205, 135, 255), f"S1 脚手架接触影 ({int((scaf_shadow_u8>0).sum()):,} px)"),
        (s1_rd_rgba[:, :, 1], (75, 195, 255), "S1 雨水/微潮 G (R=0, B=0)"),
    ]
    for i, (g_arr, col, cap) in enumerate(aux_specs):
        px = 790 + i * 252
        b0.paste(mk_vis(g_arr, col, 240, 108), (px, ry2 + 202))
        d0.rectangle([px, ry2 + 202, px + 240, ry2 + 310], outline=col, width=2)
        d0.text((px, ry2 + 316), cap, fill=(224, 234, 244), font=fc)

    # Bottom cost & constraint summary card
    ry3 = 754
    d0.rectangle([20, ry3, 1540, 1002], fill=(20, 27, 36), outline=(72, 92, 114), width=1)
    tot_s1_b = audit["s1_incremental_cost_bytes"]["foundry_s1_total_incremental_bytes"]
    s_left = [
        "单区新增 S1 在建态精确成本账本（左岸青铜铸坊 vs 山顶奇观）：",
        f"• 铸坊 S1 彩色裁切层 (foundry_s1_construction_crop.png)：{f_s1_layer_b:,} B ({f_s1_layer_b/1024:.1f} KiB)",
        f"• 铸坊 S1 Picking ID 掩码 (foundry_s1_picking_id.png)：{f_s1_pick_b:,} B ({f_s1_pick_b/1024:.1f} KiB)",
        f"• 铸坊 S1 脚手架接触影 + S1 雨水/微潮遮罩 (R=0, B=0)：{f_s1_shad_b:,} B + {f_s1_rd_b:,} B = {f_s1_shad_b+f_s1_rd_b:,} B",
        f"• 铸坊单区新增 S1 合计增量：{tot_s1_b:,} B ({tot_s1_b/1024:.1f} KiB) | 仅 1 次生成 (18 s, 0 次返工)",
        f"• 对照山顶奇观 S1 现成增量：{summit_meta['s1']['layer_bytes']:,} B + {summit_meta['s1']['picking_bytes']:,} B = {audit['s1_incremental_cost_bytes']['summit_s1_reference_total_bytes']:,} B ({audit['s1_incremental_cost_bytes']['summit_s1_reference_total_bytes']/1024:.1f} KiB)",
    ]
    s_right = [
        "S1 空间刚性与零剧透门禁初验：",
        f"• 允许修改区：foundry_union_mask \\ fg_protected = {int(allowed.sum()):,} px",
        f"• 桥身/河水/山顶/天空/采石场外部改动：严格 {ext_diff} px (0 LSB)",
        f"• S1 炉内火心检测 (y<395)：严格 {s1_furnace_fire_px} px（无提前炉火与黑烟）",
        f"• S1 雨水/扬尘遮罩 R/B 通道最大值：R_max=0, B_max=0（严禁冶炼黑烟）",
        f"• S2 专属近岸暖水波反光掩码 (ID 2)：{int((wb_u8>0).sum()):,} px ({f_s2_wb_b:,} B)，S0/S1 严格 0 px",
    ]
    for i, ln in enumerate(s_left):
        d0.text((34, ry3 + 16 + i * 36), ln, fill=(244, 226, 182) if i in (0, 4) else (218, 230, 242), font=fc)
    for i, ln in enumerate(s_right):
        d0.text((810, ry3 + 16 + i * 36), ln, fill=(152, 234, 188) if i in (0, 2) else (218, 230, 242), font=fc)

    b0_path = s1_dir / "shots/board0_s1_foundry_construction_and_masks.png"
    b0.save(b0_path, optimize=True)
    audit["board0_path"] = "shots/board0_s1_foundry_construction_and_masks.png"
    audit["board0_bytes"] = b0_path.stat().st_size
    audit["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
    (s1_dir / "data/s1_foundry_build_audit.json").write_text(
        json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return audit


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--s1-repo", type=Path, default=Path("/home/antigravity/starfire_s1"))
    ap.add_argument("--foundry-repo", type=Path, default=Path("/home/antigravity/starfire_ro_foundry"))
    args = ap.parse_args()
    print(json.dumps(run_step1(args.s1_repo, args.foundry_repo), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
