#!/usr/bin/env python3
"""
Starfire Experiment E8-L4 — Step 4 (Experiment 1):
Packs tight-ROI lossless Tier B LOD runtime PNG layers (`actor_rgba` + `actor_rg16_id`), composites all 60
frames (f000..f059, 24 fps, 2.50 s) in exact Linear Rec.709 onto:
  1) Locked clean `exp_harbor_m6_l4/static/l4_warehouse_plate.png` (Experiment 1 hard gates:
     0 LSB static background outside dynamic envelope across all 60f, 0 LSB Dynamic OFF restore,
     ID43 foreground timber post 0 px clipping, ~1.71x outdoor->indoor luma decay curve preserved,
     exact adjacent-frame luma & chroma stability vs M6-L4 Tier A, exact runtime PNG byte delta).
  2) Experiment 2 W5-weathered high-coverage bronze plate (`layers/w5_bronze_720p/e8_w5_stateC_full_RGB_full.png`)
     verifying 0 px overlap between moving Tier B porter+crate and static >=2% hero bronze across all 60f!

Also exports clean inputs for Experiment 1 Tier C 4-frame F2 flicker comparison (`f018..f021`).

Usage:
  python3 exp_l4_closeup_metal_b/tools/step4_composite_60f_and_temporal_audit.py \\
    --m6-dir exp_harbor_m6_l4 \\
    --out-dir exp_l4_closeup_metal_b
"""

from __future__ import annotations

import argparse
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image

IMG_W, IMG_H = 1344, 756
OUT_W, OUT_H = 1280, 720
N_FRAMES = 60
DEPTH_STEP_M = 0.003
DEPTH_EPS_M = 0.015
STORE_EVENT_FRAME = 38

_SRGB_LUT = np.array(
    [(i / 255.0) / 12.92 if (i / 255.0) <= 0.04045 else ((i / 255.0 + 0.055) / 1.055) ** 2.4 for i in range(256)],
    dtype=np.float32,
)


def srgb_to_lin(u8: np.ndarray) -> np.ndarray:
    return _SRGB_LUT[u8]


def lin_to_srgb_u8(lin: np.ndarray) -> np.ndarray:
    x = np.clip(lin, 0.0, 1.0)
    s = np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(np.maximum(x, 1e-12), 1.0 / 2.4) - 0.055)
    return np.clip(np.rint(s * 255.0), 0, 255).astype(np.uint8)


def decode_rg16_depth_m(rg16: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    q = (rg16[:, :, 0].astype(np.uint16) << 8) | rg16[:, :, 1].astype(np.uint16)
    z = np.where((q > 0) & (q < 65535), q.astype(np.float32) * DEPTH_STEP_M, 1e6)
    ids = rg16[:, :, 2].astype(np.int32)
    return z, ids


def composite_l4_frame(
    plate_lin: np.ndarray,
    static_z: np.ndarray,
    static_id: np.ndarray,
    actor_rgba_roi: np.ndarray,
    actor_rg16_roi: np.ndarray,
    actor_roi: list[int],
    shadow_rgba_roi: np.ndarray,
    shadow_roi: list[int],
) -> tuple[np.ndarray, dict, np.ndarray]:
    out_lin = plate_lin.copy()

    # 1) Ground/bench shadow layer (reuses locked M6-L4 Cycles differential + contact AO shadow)
    sx, sy, sw, sh = shadow_roi
    sh_a = shadow_rgba_roi[:, :, 3].astype(np.float32) / 255.0
    sh_lin = srgb_to_lin(shadow_rgba_roi[:, :, :3])
    out_lin[sy:sy + sh, sx:sx + sw] = (
        out_lin[sy:sy + sh, sx:sx + sw] * (1.0 - sh_a[:, :, None]) + sh_lin * sh_a[:, :, None]
    )

    # 2) Actor + Crate with exact 0-AA depth test against static_rg16_id
    ax, ay, aw, ah = actor_roi
    z_act, id_act = decode_rg16_depth_m(actor_rg16_roi)
    z_st = static_z[ay:ay + ah, ax:ax + aw]
    id_st = static_id[ay:ay + ah, ax:ax + aw]

    act_a_raw = actor_rgba_roi[:, :, 3].astype(np.float32) / 255.0
    act_valid = (act_a_raw > 0.02) & (id_act > 0)
    occ_id43 = act_valid & (id_st == 43) & (z_st < z_act - DEPTH_EPS_M)
    occ_id42 = act_valid & (id_st == 42) & (z_st < z_act - DEPTH_EPS_M)
    occ_id45 = act_valid & (id_st == 45) & (z_st < z_act - DEPTH_EPS_M)

    p_z = np.pad(z_act, 1, mode="constant", constant_values=1e6)
    z_nb = np.minimum.reduce([
        p_z[:-2, :-2], p_z[:-2, 1:-1], p_z[:-2, 2:],
        p_z[1:-1, :-2], p_z[1:-1, 1:-1], p_z[1:-1, 2:],
        p_z[2:, :-2], p_z[2:, 1:-1], p_z[2:, 2:],
    ])
    z_eff = np.where(id_act > 0, z_act, z_nb)
    vis = z_eff <= (z_st + DEPTH_EPS_M)
    eff_a = np.where(vis, act_a_raw, 0.0)
    act_lin = srgb_to_lin(actor_rgba_roi[:, :, :3])
    out_lin[ay:ay + ah, ax:ax + aw] = (
        out_lin[ay:ay + ah, ax:ax + aw] * (1.0 - eff_a[:, :, None]) + act_lin * eff_a[:, :, None]
    )

    out_u8 = lin_to_srgb_u8(out_lin)

    # Full-frame dynamic visibility mask (for 0-LSB static background & Tier C mask-locking!)
    dyn_vis_full = np.zeros((IMG_H, IMG_W), dtype=bool)
    dyn_vis_full[ay:ay + ah, ax:ax + aw] = eff_a > 0.01

    porter_vis = vis & (id_act >= 101) & (id_act <= 107) & (act_a_raw > 0.5)
    crate_vis = vis & (id_act == 201) & (act_a_raw > 0.5)
    both_vis = (porter_vis | crate_vis)

    def luma_and_chroma(mask):
        if not mask.any():
            return 0.0, 0.0, 0.0
        rgb = actor_rgba_roi[:, :, :3][mask].astype(np.float32)
        lum = float((0.2126 * rgb[:, 0] + 0.7152 * rgb[:, 1] + 0.0722 * rgb[:, 2]).mean())
        rb = float((rgb[:, 0] - rgb[:, 2]).mean())
        gr = float((rgb[:, 1] - rgb[:, 0]).mean())
        return round(lum, 3), round(rb, 3), round(gr, 3)

    p_lum, p_rb, p_gr = luma_and_chroma(porter_vis)
    c_lum, c_rb, _ = luma_and_chroma(crate_vis)
    b_lum, b_rb, _ = luma_and_chroma(both_vis)

    # Exact 2D centroid of visible porter+crate for motion-compensated temporal stability!
    ys, xs = np.where(both_vis)
    cx = round(float(xs.mean()) + ax, 2) if len(xs) else 0.0
    cy = round(float(ys.mean()) + ay, 2) if len(ys) else 0.0

    # ID43 pillar clipping check: where static ID==43 is closer than actor, output pixel MUST match plate_u8!
    stats = {
        "porter_visible_px": int(porter_vis.sum()),
        "crate_visible_px": int(crate_vis.sum()),
        "occluded_by_id43_px": int(occ_id43.sum()),
        "occluded_by_id42_px": int(occ_id42.sum()),
        "occluded_by_id45_px": int(occ_id45.sum()),
        "porter_mean_luma_srgb": p_lum,
        "porter_warmth_R_minus_B": p_rb,
        "porter_G_minus_R": p_gr,
        "crate_mean_luma_srgb": c_lum,
        "crate_warmth_R_minus_B": c_rb,
        "combined_mean_luma_srgb": b_lum,
        "combined_warmth_R_minus_B": b_rb,
        "centroid_xy": [cx, cy],
    }
    return out_u8, stats, dyn_vis_full


def dir_bytes(p: Path) -> tuple[int, int]:
    files = [f for f in p.glob("*.png") if f.is_file()]
    return len(files), sum(f.stat().st_size for f in files)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--m6-dir", type=Path, default=Path("exp_harbor_m6_l4"))
    ap.add_argument("--out-dir", type=Path, default=Path("exp_l4_closeup_metal_b"))
    args = ap.parse_args()

    t0 = time.perf_counter()
    m6_dir = args.m6_dir.resolve()
    out_dir = args.out_dir.resolve()

    plate_clean_u8 = np.asarray(Image.open(m6_dir / "static/l4_warehouse_plate.png").convert("RGB"), dtype=np.uint8)
    plate_clean_lin = srgb_to_lin(plate_clean_u8)
    plate_bronzeB_u8 = np.asarray(Image.open(out_dir / "layers/w5_bronze_720p/e8_w5_stateC_full_RGB_full.png").convert("RGB"), dtype=np.uint8)
    plate_bronzeB_lin = srgb_to_lin(plate_bronzeB_u8)

    st_rg16 = np.asarray(Image.open(m6_dir / "static/l4_static_rg16_id.png").convert("RGB"), dtype=np.uint8)
    st_z, st_id = decode_rg16_depth_m(st_rg16)

    m6_man = json.loads((m6_dir / "layers/l4_runtime/l4_runtime_manifest.json").read_text())
    actor_roi = m6_man["actor_roi_xywh"]
    sh_roi = m6_man["shadow_roi_xywh"]
    ax, ay, aw, ah = actor_roi
    sx, sy, sw, sh = sh_roi

    # Output directories
    rt_rgba = out_dir / "layers/tierB_runtime/actor_rgba"
    rt_rg16 = out_dir / "layers/tierB_runtime/actor_rg16_id"
    comp_clean_dir = out_dir / "layers/tierB_composited_clean"
    comp_bronze_dir = out_dir / "layers/tierB_composited_bronzeB"
    comp_tierA_dir = out_dir / "scratch/tierA_composited_clean"
    tierC_in_dir = out_dir / "scratch/tierC_inputs"
    for d in (rt_rgba, rt_rg16, comp_clean_dir, comp_bronze_dir, comp_tierA_dir, tierC_in_dir):
        d.mkdir(parents=True, exist_ok=True)

    # Load Tier B raw renders & 0-AA RG16 stack
    rg16_stack_B = np.load(out_dir / "raw_renders/tierB_rg16_roi_stack.npy")
    # Load Bronze 0-AA mask to re-verify 0 px overlap across all 60 Tier B LOD frames!
    b_rg16 = np.asarray(Image.open(out_dir / "layers/bronze_static/e8_bronze_rg16_id.png").convert("RGB"), dtype=np.uint8)
    b_z, b_id = decode_rg16_depth_m(b_rg16)
    bronze_mask_full = (b_id == 250) & (b_z <= st_z + DEPTH_EPS_M)

    # Dynamic OFF 0-LSB restore check!
    dyn_off_max_lsb = int(np.max(np.abs(lin_to_srgb_u8(plate_clean_lin).astype(np.int32) - plate_clean_u8.astype(np.int32))))

    # Build strict dynamic union envelope mask (actor ROI + shadow ROI) to audit 0 LSB static background!
    env_mask_full = np.zeros((IMG_H, IMG_W), dtype=bool)
    env_mask_full[ay:ay + ah, ax:ax + aw] = True
    env_mask_full[sy:sy + sh, sx:sx + sw] = True
    static_outside_env = ~env_mask_full

    frames_A, frames_B = [], []
    max_static_bg_lsb_60f = 0
    max_id43_clip_px_60f = 0
    max_bronze_overlap_px_60f = 0
    peak_occ_frame_B, peak_occ_px_B = 0, -1

    for f in range(N_FRAMES):
        sh_crop = np.asarray(Image.open(m6_dir / f"layers/l4_runtime/floor_shadow/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)

        # --- Tier A (M6-L4 baseline) ---
        actA_crop = np.asarray(Image.open(m6_dir / f"layers/l4_runtime/actor_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        rg16A_crop = np.asarray(Image.open(m6_dir / f"layers/l4_runtime/actor_rg16_id/f{f:03d}.png").convert("RGB"), dtype=np.uint8)
        compA_u8, stA, _ = composite_l4_frame(
            plate_clean_lin, st_z, st_id, actA_crop, rg16A_crop, actor_roi, sh_crop, sh_roi
        )
        Image.fromarray(compA_u8, mode="RGB").save(comp_tierA_dir / f"f{f:03d}.png")
        frames_A.append({"frame": f, **stA})

        # --- Tier B (E8-L4 Close-Up LOD) ---
        rawB_full = np.asarray(Image.open(out_dir / f"raw_renders/tierB_rgba_full/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        actB_crop = rawB_full[ay:ay + ah, ax:ax + aw]
        rg16B_crop = rg16_stack_B[f]
        Image.fromarray(actB_crop, mode="RGBA").save(rt_rgba / f"f{f:03d}.png", optimize=True)
        Image.fromarray(rg16B_crop, mode="RGB").save(rt_rg16 / f"f{f:03d}.png", optimize=True)

        compB_clean_u8, stB, dyn_vis_B = composite_l4_frame(
            plate_clean_lin, st_z, st_id, actB_crop, rg16B_crop, actor_roi, sh_crop, sh_roi
        )
        Image.fromarray(compB_clean_u8, mode="RGB").save(comp_clean_dir / f"f{f:03d}.png")

        # Also composite onto Experiment 2 weathered bronze plate!
        compB_bronze_u8, _, _ = composite_l4_frame(
            plate_bronzeB_lin, st_z, st_id, actB_crop, rg16B_crop, actor_roi, sh_crop, sh_roi
        )
        Image.fromarray(compB_bronze_u8, mode="RGB").save(comp_bronze_dir / f"f{f:03d}.png")

        # Hard Gate 1: Static background outside dynamic envelope strictly 0 LSB!
        bg_lsb = int(np.max(np.abs(compB_clean_u8[static_outside_env].astype(np.int32) - plate_clean_u8[static_outside_env].astype(np.int32))))
        max_static_bg_lsb_60f = max(max_static_bg_lsb_60f, bg_lsb)

        # Hard Gate 2: ID43 foreground timber post zero clipping (where ID43 is closer than actor, comp == plate!)
        z_act_B, id_act_B = decode_rg16_depth_m(rg16B_crop)
        occ43_roi = (actB_crop[:, :, 3] > 5) & (id_act_B > 0) & (st_id[ay:ay + ah, ax:ax + aw] == 43) & (st_z[ay:ay + ah, ax:ax + aw] < z_act_B - DEPTH_EPS_M)
        if occ43_roi.any():
            diff43 = np.max(np.abs(compB_clean_u8[ay:ay + ah, ax:ax + aw][occ43_roi].astype(np.int32) - plate_clean_u8[ay:ay + ah, ax:ax + aw][occ43_roi].astype(np.int32)), axis=1)
            clip43 = int((diff43 > 0).sum())
            max_id43_clip_px_60f = max(max_id43_clip_px_60f, clip43)

        # Hard Gate 3: 0 px overlap between moving Tier B LOD actor+crate and static >=2% hero bronze!
        ov_br = int((dyn_vis_B & bronze_mask_full).sum())
        max_bronze_overlap_px_60f = max(max_bronze_overlap_px_60f, ov_br)

        if stB["occluded_by_id43_px"] > peak_occ_px_B:
            peak_occ_px_B = stB["occluded_by_id43_px"]
            peak_occ_frame_B = f

        # Save Tier C 4-frame controlled F2 entry inputs (`f018..f021`) + exact visible mask!
        if f in (18, 19, 20, 21):
            Image.fromarray(compB_clean_u8, mode="RGB").save(tierC_in_dir / f"tierB_clean_f{f:03d}.png")
            Image.fromarray((dyn_vis_B.astype(np.uint8) * 255), mode="L").save(tierC_in_dir / f"dyn_mask_f{f:03d}.png")

        frames_B.append({"frame": f, "static_bg_max_lsb": bg_lsb, "bronze_overlap_px": ov_br, **stB})

    # Temporal stability metrics across all 60 frames (Tier A vs Tier B)
    def temporal_summary(flist):
        p_lums = [r["porter_mean_luma_srgb"] for r in flist]
        p_rbs = [r["porter_warmth_R_minus_B"] for r in flist]
        c_lums = [r["crate_mean_luma_srgb"] for r in flist]
        l_steps = [abs(p_lums[i] - p_lums[i - 1]) for i in range(1, N_FRAMES)]
        rb_steps = [abs(p_rbs[i] - p_rbs[i - 1]) for i in range(1, N_FRAMES)]
        c_steps = [abs(c_lums[i] - c_lums[i - 1]) for i in range(1, N_FRAMES)]
        return {
            "porter_luma_f000": p_lums[0],
            "porter_luma_f012": p_lums[12],
            "porter_luma_f020": p_lums[20],
            "porter_luma_f038": p_lums[38],
            "porter_luma_f056": p_lums[56],
            "outdoor_to_indoor_ratio_f000_vs_f038": round(p_lums[0] / max(1e-3, p_lums[38]), 3),
            "porter_adj_luma_mean_step": round(float(np.mean(l_steps)), 3),
            "porter_adj_luma_max_step": round(float(np.max(l_steps)), 3),
            "porter_adj_chroma_RB_mean_step": round(float(np.mean(rb_steps)), 3),
            "porter_adj_chroma_RB_max_step": round(float(np.max(rb_steps)), 3),
            "crate_luma_f000": c_lums[0],
            "crate_luma_f038": c_lums[38],
            "crate_adj_luma_mean_step": round(float(np.mean(c_steps)), 3),
            "crate_adj_luma_max_step": round(float(np.max(c_steps)), 3),
        }

    # Exact runtime PNG byte ledger (Tier B vs Tier A!)
    n_rgba_B, b_rgba_B = dir_bytes(rt_rgba)
    n_rg16_B, b_rg16_B = dir_bytes(rt_rg16)
    b_sh = m6_man["dynamic_layers"]["floor_shadow_60f"]["bytes"]
    b_rgba_A = m6_man["dynamic_layers"]["actor_rgba_60f"]["bytes"]
    b_rg16_A = m6_man["dynamic_layers"]["actor_rg16_id_60f"]["bytes"]
    dyn_total_A = b_rgba_A + b_rg16_A + b_sh
    dyn_total_B = b_rgba_B + b_rg16_B + b_sh

    audit = {
        "schema": "starfire.e8_l4.step4_60f_composite_audit.v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "frame_count": N_FRAMES,
        "actor_roi_xywh": actor_roi,
        "shadow_roi_xywh": sh_roi,
        "hard_gates": {
            "static_bg_max_lsb_60f": max_static_bg_lsb_60f,
            "static_bg_0_lsb_pass": bool(max_static_bg_lsb_60f == 0),
            "dynamic_off_restore_max_lsb": dyn_off_max_lsb,
            "dynamic_off_0_lsb_pass": bool(dyn_off_max_lsb == 0),
            "id43_pillar_clipping_px_60f": max_id43_clip_px_60f,
            "id43_peak_occlusion_frame": peak_occ_frame_B,
            "id43_peak_occlusion_px": peak_occ_px_B,
            "id43_zero_clip_pass": bool(max_id43_clip_px_60f == 0 and peak_occ_px_B > 1500),
            "bronze_overlap_max_px_60f": max_bronze_overlap_px_60f,
            "bronze_zero_overlap_pass": bool(max_bronze_overlap_px_60f == 0),
        },
        "temporal_stability_60f": {
            "tier_A_m6_baseline": temporal_summary(frames_A),
            "tier_B_e8_closeup_lod": temporal_summary(frames_B),
        },
        "runtime_bytes_delta_vs_tier_A": {
            "tier_A_actor_rgba_60f_bytes": b_rgba_A,
            "tier_B_actor_rgba_60f_bytes": b_rgba_B,
            "delta_actor_rgba_bytes": b_rgba_B - b_rgba_A,
            "delta_actor_rgba_pct": round((b_rgba_B - b_rgba_A) / max(1, b_rgba_A) * 100.0, 2),
            "tier_A_actor_rg16_60f_bytes": b_rg16_A,
            "tier_B_actor_rg16_60f_bytes": b_rg16_B,
            "delta_actor_rg16_bytes": b_rg16_B - b_rg16_A,
            "shared_floor_shadow_60f_bytes": b_sh,
            "tier_A_total_dynamic_bytes": dyn_total_A,
            "tier_A_total_dynamic_mib": round(dyn_total_A / (1024 * 1024), 3),
            "tier_B_total_dynamic_bytes": dyn_total_B,
            "tier_B_total_dynamic_mib": round(dyn_total_B / (1024 * 1024), 3),
            "delta_total_dynamic_bytes": dyn_total_B - dyn_total_A,
            "delta_total_dynamic_kib": round((dyn_total_B - dyn_total_A) / 1024.0, 2),
            "delta_total_dynamic_pct": round((dyn_total_B - dyn_total_A) / max(1, dyn_total_A) * 100.0, 2),
        },
        "frames_tier_A": frames_A,
        "frames_tier_B": frames_B,
    }
    (out_dir / "data/e8_step4_60f_composite_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n")
    print("=== E8 STEP 4 (60F COMPOSITE & TEMPORAL AUDIT) COMPLETE ===")
    print(json.dumps({k: v for k, v in audit.items() if not k.startswith("frames_")}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
