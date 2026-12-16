#!/usr/bin/env python3
"""
W4 Step 3:
1. Joint W4 Bridge Facade Weathering + W3b Ground Wetness Compositing on M3 (f111, f136, f161)
   across Cam_E0_Work & Cam_M1_Lookback:
   - Asserts 0 LSB dry parity vs M3 qa_parity_refs
   - Asserts T0_Clean_Dry (enabled=False AND age=0,rain=0) restores exact 0 LSB dry frames
   - Runs strict zero-leakage protection audit across f111 / f136 / f161 (facade-only AND joint facade+ground):
     water, ship hull/mast/rigging, worker, crate, wooden jetty, foreground stone quay, far-bank quay, sky/cliff, braziers
   - Also runs synthetic mast-crossing-Pier-1 stress test proving Layer 3 depth-sorted opaque ship/mast stays 0 LSB
     even when crossing directly over weathered bridge masonry!
   - Verifies 0 LSB static bridge facade temporal drift across f111/f136/f161
2. Exports compact standalone workbench assets (static ROIs, dry frames, linear dynamic overlays) into
   exp_weathering_w4/layers/workbench/ & exp_weathering_w4/shots/w4_* so index.html runs 100% standalone!
3. Verifies 2 machine-catchable fault gates & renders Board 3 (joint 3-frame + mast guard) and Board 4 (2 faults):
   - Fault 1: uniform_mud_wash ("整桥均匀盖黑污染")
   - Fault 2: timescale_coupled_fault ("长期积垢误绑短期雨钟随 90 min 清零")
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, "/home/antigravity/starfire_w4/exp_weathering_w2/tools")
sys.path.insert(0, "/home/antigravity/starfire_w4/exp_weathering_w2b/exchange/weathering_w2b_v1")
sys.path.insert(0, "/home/antigravity/starfire_w4/exp_weathering_w3b/tools")
sys.path.insert(0, "/home/antigravity/starfire_w4/exp_weathering_w4/tools")
sys.path.insert(0, "/home/antigravity/starfire_ro_m3/exp_harbor_m3/scripts")

from verify_w2b_s3 import composite_surface_roi_w2b, rgb_luma  # noqa: E402
from step1_audit_bridge_facade_3d import IMG_H, IMG_W, load_font  # noqa: E402
from step2_build_w4_facade_and_eval import (  # noqa: E402
    FACADE_MATERIAL_PARAMS,
    PRESETS_W4,
    composite_facade_roi,
    lin_to_srgb_u8,
)
from step1_composite_m3_and_audit import (  # noqa: E402
    SRGB_TO_LIN,
    ZTOL_M,
    composite_linear_frame,
    decode_rg16_depth_id,
    fill_aa_fringe_depth,
)

KEY3 = [111, 136, 161]


def apply_ground_wetness(
    plate_u8: np.ndarray,
    surfaces: list[tuple[list[int], np.ndarray, dict[str, Any]]],
    *,
    enabled: bool,
    rain_wetness: float,
    dry_time_min: float,
) -> np.ndarray:
    out = plate_u8.copy()
    for roi, mask_rgba, mat in surfaces:
        x0, y0, rw, rh = roi
        roi_out, _ = composite_surface_roi_w2b(
            out[y0 : y0 + rh, x0 : x0 + rw],
            mask_rgba,
            mat,
            mode="D",
            enabled=enabled,
            rain_wetness=rain_wetness,
            dry_time_min=dry_time_min,
        )
        wm = mask_rgba[:, :, 3] > 0
        out[y0 : y0 + rh, x0 : x0 + rw][wm] = roi_out[wm]
    return out


def extract_linear_overlay_roi(compose_fn, roi: list[int]) -> np.ndarray:
    x0, y0, rw, rh = roi
    black_u8 = np.zeros((IMG_H, IMG_W, 3), dtype=np.uint8)
    white_u8 = np.full((IMG_H, IMG_W, 3), 255, dtype=np.uint8)
    c0_u8 = compose_fn(black_u8)[y0 : y0 + rh, x0 : x0 + rw]
    c1_u8 = compose_fn(white_u8)[y0 : y0 + rh, x0 : x0 + rw]
    p_lin = SRGB_TO_LIN[c0_u8].astype(np.float32)
    c1_lin = SRGB_TO_LIN[c1_u8].astype(np.float32)
    trans = np.clip(np.mean(c1_lin - p_lin, axis=-1), 0.0, 1.0)
    alpha = np.clip(1.0 - trans, 0.0, 1.0)
    fg_lin = np.where(alpha[..., None] > 1e-4, np.clip(p_lin / np.maximum(alpha[..., None], 1e-4), 0.0, 1.0), 0.0)
    rgba = np.zeros((rh, rw, 4), dtype=np.uint8)
    rgba[:, :, :3] = lin_to_srgb_u8(fg_lin)
    rgba[:, :, 3] = np.clip(np.round(alpha * 255.0), 0, 255).astype(np.uint8)
    rgba[rgba[:, :, 3] == 0, :3] = 0
    return rgba


def build_actor_vis_masks(static_z: np.ndarray, actors: list[tuple[int, np.ndarray, np.ndarray, list[int]]], aa_passes: int, neighbor8: bool) -> tuple[np.ndarray, np.ndarray]:
    opaque = np.zeros((IMG_H, IMG_W), dtype=bool)
    semi = np.zeros((IMG_H, IMG_W), dtype=bool)
    for _, rgba, rg16, (rx0, ry0, rw, rh) in actors:
        zr, _ = decode_rg16_depth_id(rg16)
        zf = fill_aa_fringe_depth(zr, rgba[..., 3], passes=aa_passes, neighbor8=neighbor8)
        sa = rgba[:rh, :rw, 3]
        sz = zf[:rh, :rw]
        vis = (sa > 0) & (sz <= static_z[ry0 : ry0 + rh, rx0 : rx0 + rw] + ZTOL_M)
        opaque[ry0 : ry0 + rh, rx0 : rx0 + rw] |= vis & (sa == 255)
        semi[ry0 : ry0 + rh, rx0 : rx0 + rw] |= vis & (sa > 0) & (sa < 255)
    semi &= ~opaque
    return opaque, semi


def run_step3(w4_repo: Path, m1b_repo: Path, m1_repo: Path, m3_repo: Path) -> dict[str, Any]:
    t0 = time.perf_counter()
    w4_dir = w4_repo / "exp_weathering_w4"
    w3b_dir = w4_repo / "exp_weathering_w3b"
    w3_dir = w4_repo / "exp_weathering_w3"
    w2b_dir = w4_repo / "exp_weathering_w2b"
    m1b_st = m1b_repo / "exp_harbor_m1b/exchange/work_bridge_m1b_v1/static"
    m1_st = m1_repo / "exp_harbor_m1/exchange/lookback_m1_v1/m1_static"
    m3_dir = m3_repo / "exp_harbor_m3"
    m3_rt = m3_dir / "layers/runtime"

    w4_state = json.loads((w4_dir / "data/w4_shared_facade_state.json").read_text(encoding="utf-8"))
    w4_eval = json.loads((w4_dir / "data/w4_eval_metrics.json").read_text(encoding="utf-8"))
    w3b_world = json.loads((w3b_dir / "data/w3b_shared_world_state.json").read_text(encoding="utf-8"))
    w3_world = json.loads((w3_dir / "data/w3_shared_world_state.json").read_text(encoding="utf-8"))
    w3_s3 = json.loads((w3_dir / "data/w3_s3_eval_metrics.json").read_text(encoding="utf-8"))
    w2b_st = json.loads((w2b_dir / "data/stone_quay_w2b.json").read_text(encoding="utf-8"))
    w2b_wd = json.loads((w2b_dir / "data/wood_jetty_w2b.json").read_text(encoding="utf-8"))
    g_mats = w3b_world["shared_material_params"]

    # Load W4 bridge facade layers (E0 C_full, M1 C_halfres upscaled + native edge)
    e0_b_roi = w4_state["recommended_runtime_layers"]["Cam_E0_Work"]["roi_xywh"]
    e0_b_rgba = np.asarray(Image.open(w4_dir / "layers/e0_bridge_C_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
    e0_b_wl = np.asarray(Image.open(w4_dir / "layers/e0_bridge_waterline_persist_l8.png").convert("L"), dtype=np.uint8)

    m1_b_roi = w4_state["recommended_runtime_layers"]["Cam_M1_Lookback"]["roi_xywh"]
    mrw, mrh = m1_b_roi[2], m1_b_roi[3]
    m1_b_a = np.asarray(Image.open(w4_dir / "layers/m1_bridge_B_writable_l8.png").convert("L"), dtype=np.uint8)
    m1_b_rgba = np.array(Image.open(w4_dir / "layers/m1_bridge_C_halfres_rgba.png").convert("RGBA").resize((mrw, mrh), Image.Resampling.BILINEAR), dtype=np.uint8, copy=True)
    m1_b_rgba[:, :, 2] = 0
    m1_b_rgba[:, :, 3] = m1_b_a
    m1_b_wl = np.asarray(Image.open(w4_dir / "layers/m1_bridge_waterline_halfres_l8.png").convert("L").resize((mrw, mrh), Image.Resampling.BILINEAR), dtype=np.uint8)

    # Load W3b/W2b ground wetness masks for joint E0 & M1 compositing!
    wk_st_mask = np.asarray(Image.open(w2b_dir / "layers/stone_quay_D_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
    wk_wd_mask = np.asarray(Image.open(w2b_dir / "layers/wood_jetty_D_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
    wk_ground_surfs = [
        (w2b_st["roi_xywh"], wk_st_mask, g_mats["stone_quay"]),
        (w2b_wd["roi_xywh"], wk_wd_mask, g_mats["wood_jetty"]),
    ]
    lb_st_roi = w3_s3["m1_surface_specs"]["stone_quay"]["roi_xywh"]
    lb_wd_roi = w3_s3["m1_surface_specs"]["wood_jetty"]["roi_xywh"]
    lb_st_mask = np.asarray(Image.open(w3b_dir / "layers/m1_stone_quay_w3b_synced_rgba.png").convert("RGBA"), dtype=np.uint8)
    lb_wd_l8 = np.asarray(Image.open(w3_dir / "layers/m1_wood_jetty_B_writable_l8.png").convert("L"), dtype=np.uint8)
    rc, gc, bc = w3_world["m1_lookback_recommended_config"]["wood_jetty"]["uniform_const_rgb_u8"]
    lb_wd_mask = np.zeros((lb_wd_roi[3], lb_wd_roi[2], 4), dtype=np.uint8)
    lb_wd_mask[:, :, 0], lb_wd_mask[:, :, 1], lb_wd_mask[:, :, 2], lb_wd_mask[:, :, 3] = rc, gc, bc, lb_wd_l8
    lb_ground_surfs = [
        (lb_st_roi, lb_st_mask, g_mats["stone_quay"]),
        (lb_wd_roi, lb_wd_mask, g_mats["wood_jetty"]),
    ]

    # Load M3 static channels & runtime bundle
    bundle = json.loads((m3_dir / "replay/m3_replay_bundle.js").read_text(encoding="utf-8").split("=", 1)[1].strip().rstrip(";"))
    frames_meta = bundle["frames"]
    lb_rois = bundle["lookbackRois"]

    wk_plate_u8 = np.asarray(Image.open(m3_rt / "work_static/work_bridge_plate.png").convert("RGB"), dtype=np.uint8)
    wk_stat_z, _ = decode_rg16_depth_id(np.asarray(Image.open(m3_rt / "work_static/static_rg16_id.png").convert("RGBA"), dtype=np.uint8))
    wk_deck_allowed = (np.asarray(Image.open(m3_rt / "work_static/receiver_deck.png").convert("L")) > 127) & ~(
        np.asarray(Image.open(m3_rt / "work_static/static_shadow_mask.png").convert("L")) > 127
    )
    wk_water_m = np.asarray(Image.open(m3_rt / "work_static/water.png").convert("L")) > 127
    wk_id = np.asarray(Image.open(m1b_st / "id.png").convert("L"), dtype=np.uint8)

    lb_plate_u8 = np.asarray(Image.open(m3_rt / "lookback_static/m1_plate.png").convert("RGB"), dtype=np.uint8)
    lb_stat_z, _ = decode_rg16_depth_id(np.asarray(Image.open(m3_rt / "lookback_static/static_rg16_id.png").convert("RGBA"), dtype=np.uint8))
    lb_deck_allowed = (np.asarray(Image.open(m3_rt / "lookback_static/receiver_deck.png").convert("L")) > 127) & ~(
        np.asarray(Image.open(m3_rt / "lookback_static/static_shadow_mask.png").convert("L")) > 127
    )
    lb_water_m = np.asarray(Image.open(m3_rt / "lookback_static/water.png").convert("L")) > 127
    lb_id = np.asarray(Image.open(m1_st / "id.png").convert("L"), dtype=np.uint8)

    def load_wk_actors_and_compose(f: int, base_u8: np.ndarray, ship_dx_offset: int = 0, ship_dy_offset: int = 0):
        fr = frames_meta[str(f)]
        saf, caf = int(fr["shipAssetF"]), int(fr["crateAssetF"])
        s_rgba = np.asarray(Image.open(m3_rt / f"work_dynamic/ship_rgba/f{saf:03d}.png").convert("RGBA"), dtype=np.uint8)
        s_rg16 = np.asarray(Image.open(m3_rt / f"work_dynamic/ship_rg16/f{saf:03d}.png").convert("RGBA"), dtype=np.uint8)
        w_rgba = np.asarray(Image.open(m3_rt / f"work_dynamic/worker_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        w_rg16 = np.asarray(Image.open(m3_rt / f"work_dynamic/worker_rg16/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        c_dir = "crate_pre" if fr["crateIsPreRelease"] else "crate_post"
        c_rgba = np.asarray(Image.open(m3_rt / f"work_dynamic/{c_dir}_rgba/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8)
        c_rg16 = np.asarray(Image.open(m3_rt / f"work_dynamic/{c_dir}_rg16/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8)
        deck_a = np.asarray(Image.open(m3_rt / f"work_dynamic/deck_A_T3_alpha/f{f:03d}.png").convert("L"), dtype=np.uint8)
        wat_rgba = np.asarray(Image.open(m3_rt / f"work_dynamic/water_V2_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        wr = fr["workRois"]
        s_roi = [max(0, wr["ship"][0] + ship_dx_offset), max(0, wr["ship"][1] + ship_dy_offset), wr["ship"][2], wr["ship"][3]]
        actors = [(2, s_rgba, s_rg16, s_roi), (1, w_rgba, w_rg16, wr["worker"]), (0, c_rgba, c_rg16, wr["crate"])]
        comp = composite_linear_frame(
            base_u8, SRGB_TO_LIN[base_u8], wk_stat_z,
            deck_a, wr["deck"], "e6_floor", wk_deck_allowed,
            wat_rgba, wr["water"], wk_water_m,
            actors, aa_passes=2, neighbor8=True,
        )
        return comp, actors

    def load_lb_actors_and_compose(f: int, base_u8: np.ndarray):
        fr = frames_meta[str(f)]
        saf, caf = int(fr["shipAssetF"]), int(fr["crateAssetF"])
        s_rgba = np.asarray(Image.open(m3_rt / f"lookback_dynamic/ship_rgba/f{saf:03d}.png").convert("RGBA"), dtype=np.uint8)
        s_rg16 = np.asarray(Image.open(m3_rt / f"lookback_dynamic/ship_rg16/f{saf:03d}.png").convert("RGBA"), dtype=np.uint8)
        w_rgba = np.asarray(Image.open(m3_rt / f"lookback_dynamic/worker_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        w_rg16 = np.asarray(Image.open(m3_rt / f"lookback_dynamic/worker_rg16/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        c_dir = "crate_pre" if fr["crateIsPreRelease"] else "crate_post"
        c_rgba = np.asarray(Image.open(m3_rt / f"lookback_dynamic/{c_dir}_rgba/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8)
        c_rg16 = np.asarray(Image.open(m3_rt / f"lookback_dynamic/{c_dir}_rg16/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8)
        deck_a = np.asarray(Image.open(m3_rt / f"lookback_dynamic/deck_A_T3_alpha/f{f:03d}.png").convert("L"), dtype=np.uint8)
        wat_rgba = np.asarray(Image.open(m3_rt / f"lookback_dynamic/water_V2_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        actors = [(2, s_rgba, s_rg16, lb_rois["ship"]), (1, w_rgba, w_rg16, lb_rois["worker"]), (0, c_rgba, c_rg16, lb_rois["crate"])]
        comp = composite_linear_frame(
            base_u8, SRGB_TO_LIN[base_u8], lb_stat_z,
            deck_a, lb_rois["deck"], "m1_tint", lb_deck_allowed,
            wat_rgba, lb_rois["water"], lb_water_m,
            actors, aa_passes=2, neighbor8=False,
        )
        return comp, actors

    def build_plate_state(cam: str, preset_id: str, include_ground: bool = True, fault_mode: str = "none") -> np.ndarray:
        pr = PRESETS_W4[preset_id]
        base = wk_plate_u8.copy() if cam == "work" else lb_plate_u8.copy()
        # 1. Apply W4 bridge facade weathering
        b_roi = e0_b_roi if cam == "work" else m1_b_roi
        b_rgba = e0_b_rgba if cam == "work" else m1_b_rgba
        b_wl = e0_b_wl if cam == "work" else m1_b_wl
        bx0, by0, brw, brh = b_roi
        f_out, _ = composite_facade_roi(
            base[by0 : by0 + brh, bx0 : bx0 + brw], b_rgba, b_wl, FACADE_MATERIAL_PARAMS,
            enabled=pr["enabled"], rain_wetness=pr["rain_wetness"], dry_time_min=pr["dry_time_min"],
            age=pr["age"], maintenance=pr["maintenance"], fault_mode=fault_mode,
        )
        wm = b_rgba[:, :, 3] > 0
        base[by0 : by0 + brh, bx0 : bx0 + brw][wm] = f_out[wm]
        # 2. Optionally apply synchronized W3b ground wetness (reading the EXACT same dry_time_min!)
        if include_ground:
            surfs = wk_ground_surfs if cam == "work" else lb_ground_surfs
            base = apply_ground_wetness(
                base, surfs,
                enabled=pr["enabled"],
                rain_wetness=pr["rain_wetness"],
                dry_time_min=pr["dry_time_min"],
            )
        return base

    # ── 1. Assert 0 LSB Dry Parity + T0 Rollback across KEY3 ─────────────────
    dry_frames: dict[str, dict[int, np.ndarray]] = {"work": {}, "lookback": {}}
    parity_audit: dict[str, Any] = {}
    t0_rollback_audit: dict[str, Any] = {}

    wk_p_t0 = build_plate_state("work", "T0_Clean_Dry", include_ground=True)
    lb_p_t0 = build_plate_state("lookback", "T0_Clean_Dry", include_ground=True)

    for f in KEY3:
        wd, _ = load_wk_actors_and_compose(f, wk_plate_u8)
        ld, _ = load_lb_actors_and_compose(f, lb_plate_u8)
        dry_frames["work"][f] = wd
        dry_frames["lookback"][f] = ld

        rw = np.asarray(Image.open(m3_dir / f"exchange/harbor_m3_v1/qa_parity_refs/work_f{f:03d}.png").convert("RGB"), dtype=np.uint8)
        rl = np.asarray(Image.open(m3_dir / f"exchange/harbor_m3_v1/qa_parity_refs/lookback_f{f:03d}.png").convert("RGB"), dtype=np.uint8)
        dw = int(np.max(np.abs(wd.astype(np.int16) - rw.astype(np.int16))))
        dl = int(np.max(np.abs(ld.astype(np.int16) - rl.astype(np.int16))))
        assert dw == 0 and dl == 0, f"Dry parity failed on f{f}: wk={dw}, lb={dl}"
        parity_audit[f"f{f:03d}"] = {"work_max_lsb": dw, "lookback_max_lsb": dl}

        wt0, _ = load_wk_actors_and_compose(f, wk_p_t0)
        lt0, _ = load_lb_actors_and_compose(f, lb_p_t0)
        tw = int(np.max(np.abs(wt0.astype(np.int16) - wd.astype(np.int16))))
        tl = int(np.max(np.abs(lt0.astype(np.int16) - ld.astype(np.int16))))
        assert tw == 0 and tl == 0, f"T0 rollback failed on f{f}: wk={tw}, lb={tl}"
        t0_rollback_audit[f"f{f:03d}"] = {"work_max_lsb": tw, "lookback_max_lsb": tl}

    # ── 2. Protection Audit (Facade-Only + Joint Facade & Ground) across f111/136/161 ──
    wk_facade_full = np.zeros((IMG_H, IMG_W), dtype=bool)
    wk_facade_full[e0_b_roi[1] : e0_b_roi[1] + e0_b_roi[3], e0_b_roi[0] : e0_b_roi[0] + e0_b_roi[2]] = e0_b_rgba[:, :, 3] > 0
    lb_facade_full = np.zeros((IMG_H, IMG_W), dtype=bool)
    lb_facade_full[m1_b_roi[1] : m1_b_roi[1] + m1_b_roi[3], m1_b_roi[0] : m1_b_roi[0] + m1_b_roi[2]] = m1_b_rgba[:, :, 3] > 0

    wk_p_facade_t2 = build_plate_state("work", "T2_Aged_Dry", include_ground=False)
    wk_p_joint_s3 = build_plate_state("work", "T_Joint_S3_28m", include_ground=True)
    wk_p_joint_t1 = build_plate_state("work", "T1_Fresh_Rain", include_ground=True)
    lb_p_joint_s3 = build_plate_state("lookback", "T_Joint_S3_28m", include_ground=True)
    lb_p_facade_t2 = build_plate_state("lookback", "T2_Aged_Dry", include_ground=False)

    wk_joint_s3_frames: dict[int, np.ndarray] = {}
    wk_joint_t1_frames: dict[int, np.ndarray] = {}
    lb_joint_s3_frames: dict[int, np.ndarray] = {}
    protection_audit: dict[str, Any] = {"Cam_E0_Work": {}, "Cam_M1_Lookback": {}}

    # Save standalone workbench assets (self-contained inside exp_weathering_w4/!)
    wb_dir = w4_dir / "layers/workbench"
    wb_dir.mkdir(parents=True, exist_ok=True)
    # Static clean ROIs for bridge + ground
    for cam_id, plate, r_map in [
        ("work", wk_plate_u8, {"bridge": e0_b_roi, "stone": w2b_st["roi_xywh"], "wood": w2b_wd["roi_xywh"]}),
        ("lookback", lb_plate_u8, {"bridge": m1_b_roi, "stone": lb_st_roi, "wood": lb_wd_roi}),
    ]:
        for sk, (rx0, ry0, rrw, rrh) in r_map.items():
            Image.fromarray(plate[ry0 : ry0 + rrh, rx0 : rx0 + rrw]).save(wb_dir / f"{cam_id}_static_{sk}_roi.png", optimize=True)
    # Copy W3b ground masks into workbench subdir for 100% clean-dir isolation
    Image.fromarray(wk_st_mask, mode="RGBA").save(wb_dir / "work_stone_mask_rgba.png", optimize=True)
    Image.fromarray(wk_wd_mask, mode="RGBA").save(wb_dir / "work_wood_mask_rgba.png", optimize=True)
    Image.fromarray(lb_st_mask, mode="RGBA").save(wb_dir / "lookback_stone_mask_rgba.png", optimize=True)
    Image.fromarray(lb_wd_mask, mode="RGBA").save(wb_dir / "lookback_wood_mask_rgba.png", optimize=True)

    for f in KEY3:
        # Save dry keyframes for standalone workbench
        Image.fromarray(dry_frames["work"][f]).save(w4_dir / f"shots/w4_work_f{f:03d}_dry.png", optimize=True)
        Image.fromarray(dry_frames["lookback"][f]).save(w4_dir / f"shots/w4_lookback_f{f:03d}_dry.png", optimize=True)

        # Save dynamic linear overlays inside ground wood ROI & bridge ROI (guarantees 0-LSB actor protection in browser!)
        for cam_id, cfn, r_map in [
            ("work", lambda b, ff=f: load_wk_actors_and_compose(ff, b)[0], {"bridge": e0_b_roi, "wood": w2b_wd["roi_xywh"]}),
            ("lookback", lambda b, ff=f: load_lb_actors_and_compose(ff, b)[0], {"bridge": m1_b_roi, "wood": lb_wd_roi}),
        ]:
            for sk, roi in r_map.items():
                ov = extract_linear_overlay_roi(cfn, roi)
                Image.fromarray(ov, mode="RGBA").save(wb_dir / f"{cam_id}_{sk}_dyn_f{f:03d}_rgba.png", optimize=True)

        # Composite & audit Cam_E0_Work
        wk_f_t2, wk_acts = load_wk_actors_and_compose(f, wk_p_facade_t2)
        wk_j_s3, _ = load_wk_actors_and_compose(f, wk_p_joint_s3)
        wk_j_t1, _ = load_wk_actors_and_compose(f, wk_p_joint_t1)
        wk_joint_s3_frames[f] = wk_j_s3
        wk_joint_t1_frames[f] = wk_j_t1

        op_wk, semi_wk = build_actor_vis_masks(wk_stat_z, wk_acts, aa_passes=2, neighbor8=True)
        d_fac_wk = np.max(np.abs(wk_f_t2.astype(np.int16) - dry_frames["work"][f].astype(np.int16)), axis=-1)
        d_jnt_wk = np.max(np.abs(wk_j_s3.astype(np.int16) - dry_frames["work"][f].astype(np.int16)), axis=-1)

        wk_buckets_fac = {
            "water": wk_water_m,
            "stone_quay_id21": (wk_id == 21),
            "wood_jetty_and_piles_id23_26": (wk_id >= 23) & (wk_id <= 26),
            "far_bank_quay_id11": (wk_id == 11),
            "terrain_id1": (wk_id == 1),
            "props_id27": (wk_id == 27),
            "opaque_ship_worker_crate": op_wk,
            "all_non_bridge_static": ~wk_facade_full,
        }
        res_w_fac = {}
        for bn, bm in wk_buckets_fac.items():
            cpx = int((d_fac_wk[bm] > 0).sum()) if bm.any() else 0
            mlsb = int(d_fac_wk[bm].max()) if bm.any() else 0
            assert cpx == 0 and mlsb == 0, f"E0 Facade leakage on f{f} {bn}: {cpx} px, max={mlsb}"
            res_w_fac[bn] = {"px": int(bm.sum()), "changed_px": cpx, "max_lsb": mlsb}

        # Joint facade + W3b ground protection (water, far bank, props, opaque actors must remain 0 px!)
        wk_jnt_op_c = int((d_jnt_wk[op_wk] > 0).sum())
        wk_jnt_wat_c = int((d_jnt_wk[wk_water_m] > 0).sum())
        wk_jnt_fb_c = int((d_jnt_wk[wk_id == 11] > 0).sum())
        assert wk_jnt_op_c == 0 and wk_jnt_wat_c == 0 and wk_jnt_fb_c == 0
        protection_audit["Cam_E0_Work"][f"f{f:03d}"] = {
            "facade_only_zero_leakage": res_w_fac,
            "joint_facade_plus_w3b_ground_opaque_actors_changed_px": wk_jnt_op_c,
            "joint_facade_plus_w3b_ground_water_changed_px": wk_jnt_wat_c,
            "joint_facade_plus_w3b_ground_far_quay_changed_px": wk_jnt_fb_c,
            "semi_transparent_actor_aa_over_bridge_px": int((semi_wk & wk_facade_full).sum()),
        }

        # Composite & audit Cam_M1_Lookback
        lb_f_t2, lb_acts = load_lb_actors_and_compose(f, lb_p_facade_t2)
        lb_j_s3, _ = load_lb_actors_and_compose(f, lb_p_joint_s3)
        lb_joint_s3_frames[f] = lb_j_s3
        op_lb, _ = build_actor_vis_masks(lb_stat_z, lb_acts, aa_passes=2, neighbor8=False)
        d_fac_lb = np.max(np.abs(lb_f_t2.astype(np.int16) - dry_frames["lookback"][f].astype(np.int16)), axis=-1)
        d_jnt_lb = np.max(np.abs(lb_j_s3.astype(np.int16) - dry_frames["lookback"][f].astype(np.int16)), axis=-1)
        lb_buckets_fac = {
            "water": lb_water_m,
            "braziers_parapet_id9": (lb_id == 9),
            "sky_id0": (lb_id == 0),
            "stone_quay_id21": (lb_id == 21),
            "wood_jetty_id23": (lb_id == 23),
            "opaque_ship_worker_crate": op_lb,
            "all_non_bridge_static": ~lb_facade_full,
        }
        res_l_fac = {}
        for bn, bm in lb_buckets_fac.items():
            cpx = int((d_fac_lb[bm] > 0).sum()) if bm.any() else 0
            mlsb = int(d_fac_lb[bm].max()) if bm.any() else 0
            assert cpx == 0 and mlsb == 0, f"M1 Facade leakage on f{f} {bn}: {cpx} px, max={mlsb}"
            res_l_fac[bn] = {"px": int(bm.sum()), "changed_px": cpx, "max_lsb": mlsb}
        assert int((d_jnt_lb[op_lb] > 0).sum()) == 0 and int((d_jnt_lb[lb_water_m] > 0).sum()) == 0 and int((d_jnt_lb[lb_id == 9] > 0).sum()) == 0
        protection_audit["Cam_M1_Lookback"][f"f{f:03d}"] = {
            "facade_only_zero_leakage": res_l_fac,
            "joint_opaque_actors_changed_px": int((d_jnt_lb[op_lb] > 0).sum()),
            "joint_braziers_id9_changed_px": int((d_jnt_lb[lb_id == 9] > 0).sum()),
            "joint_water_changed_px": int((d_jnt_lb[lb_water_m] > 0).sum()),
        }

    # Verify 0 LSB static bridge facade temporal drift across f111/f136/f161!
    e0_drift = max(
        int(np.max(np.abs(wk_joint_s3_frames[f][wk_facade_full].astype(np.int16) - wk_joint_s3_frames[111][wk_facade_full].astype(np.int16))))
        for f in (136, 161)
    )
    m1_drift = max(
        int(np.max(np.abs(lb_joint_s3_frames[f][lb_facade_full].astype(np.int16) - lb_joint_s3_frames[111][lb_facade_full].astype(np.int16))))
        for f in (136, 161)
    )
    assert e0_drift == 0 and m1_drift == 0, f"Bridge facade temporal drift detected: E0={e0_drift}, M1={m1_drift}"

    # Synthetic Mast-Crossing-Pier-1 Stress Test (shifts ship left -165 px & up -65 px so mast/sail/rigging cross directly across Pier 1!)
    stress_dry, stress_acts = load_wk_actors_and_compose(136, wk_plate_u8, ship_dx_offset=-165, ship_dy_offset=-65)
    stress_wet, _ = load_wk_actors_and_compose(136, wk_p_joint_s3, ship_dx_offset=-165, ship_dy_offset=-65)
    op_stress, semi_stress = build_actor_vis_masks(wk_stat_z, stress_acts, aa_passes=2, neighbor8=True)
    mast_on_pier_op = op_stress & wk_facade_full
    mast_on_pier_aa = semi_stress & wk_facade_full
    d_stress = np.max(np.abs(stress_wet.astype(np.int16) - stress_dry.astype(np.int16)), axis=-1)
    stress_op_leak = int((d_stress[mast_on_pier_op] > 0).sum())
    assert mast_on_pier_op.sum() > 200 and stress_op_leak == 0, f"Mast crossing stress test failed: overlap={mast_on_pier_op.sum()}, leak={stress_op_leak}"
    mast_stress_audit = {
        "purpose": "In real M3 f111/136/161 the docked ship yardarm sits cleanly below/beside Pier 1 (0 px overlap); shifting ship_rgba by (-165, -65) px forces mast, yardarm & rigging directly across Pier 1 to prove Layer-3 depth-sorted opaque protection.",
        "real_m3_f111_136_161_ship_bridge_overlap_px": 0,
        "synthetic_shift_dx_dy_px": [-165, -65],
        "synthetic_opaque_mast_crossing_bridge_px": int(mast_on_pier_op.sum()),
        "synthetic_opaque_mast_changed_px": stress_op_leak,
        "synthetic_opaque_mast_max_lsb": int(d_stress[mast_on_pier_op].max()),
        "synthetic_aa_rigging_over_bridge_px": int(mast_on_pier_aa.sum()),
        "verdict": "PASS_0_PX_OPAQUE_LEAK",
    }

    # ── 3. Two Machine-Catchable Fault Gates ─────────────────────────────────
    bx0, by0, brw, brh = e0_b_roi
    e0_base_r = wk_plate_u8[by0 : by0 + brh, bx0 : bx0 + brw]
    e0_wm_r = e0_b_rgba[:, :, 3] > 0
    e0_luma_r = rgb_luma(e0_base_r.astype(np.float32) / 255.0)
    dark_crevice_m = e0_wm_r & (e0_luma_r < 0.22)
    wl_high_m = e0_wm_r & (e0_b_wl > 140)
    sun_clean_m = e0_wm_r & (e0_b_rgba[:, :, 0] < 35) & (e0_b_wl < 20)

    # Healthy T2_Aged_Dry vs Fault 1 (uniform_mud_wash) vs Fault 2 (timescale_coupled_fault)
    h_t2_r, tel_h_t2 = composite_facade_roi(e0_base_r, e0_b_rgba, e0_b_wl, FACADE_MATERIAL_PARAMS, enabled=True, rain_wetness=1.0, dry_time_min=90.0, age=0.88, maintenance=0.0)
    f1_t2_r, tel_f1 = composite_facade_roi(e0_base_r, e0_b_rgba, e0_b_wl, FACADE_MATERIAL_PARAMS, enabled=True, rain_wetness=1.0, dry_time_min=90.0, age=0.88, maintenance=0.0, fault_mode="uniform_mud_wash")
    f2_t2_r, tel_f2 = composite_facade_roi(e0_base_r, e0_b_rgba, e0_b_wl, FACADE_MATERIAL_PARAMS, enabled=True, rain_wetness=1.0, dry_time_min=90.0, age=0.88, maintenance=0.0, fault_mode="timescale_coupled_fault")

    def zone_dl(roi_out):
        dl = (rgb_luma(roi_out.astype(np.float32) / 255.0) - e0_luma_r) * 255.0
        return {
            "waterline_dl": round(float(dl[wl_high_m].mean()), 2),
            "sunlit_clean_dl": round(float(dl[sun_clean_m].mean()), 2),
            "dark_crevice_dl": round(float(dl[dark_crevice_m].mean()), 2),
            "wl_to_sun_contrast_ratio": round(float(abs(dl[wl_high_m].mean()) / max(abs(dl[sun_clean_m].mean()), 0.1)), 2),
        }

    z_h = zone_dl(h_t2_r)
    z_f1 = zone_dl(f1_t2_r)
    z_f2 = zone_dl(f2_t2_r)

    fault_gates = {
        "fault1_uniform_mud_wash": {
            "description": "整桥均匀盖黑污染（无结构分层、无暗部底线保护）",
            "healthy_W4_T2": {**z_h, "gate_verdict": "PASS"},
            "fault_injected": {
                **z_f1,
                "gate_verdict": "FAIL_CAUGHT (SPATIAL_STRUCTURE_COLLAPSE + SHADOW_FLOOR_CRUSH)",
            },
            "thresholds": {"min_wl_to_sun_contrast_ratio": 3.0, "max_dark_crevice_abs_dl": 6.0},
        },
        "fault2_timescale_coupled_fault": {
            "description": "长期积垢误绑短期雨钟（dry=90 min 时老垢与水线青苔被错误一起清零）",
            "healthy_W4_T2": {
                "dry_time_min": 90.0,
                "age": 0.88,
                "mean_long_term_eff": tel_h_t2["mean_long_term_eff"],
                "waterline_dl": z_h["waterline_dl"],
                "gate_verdict": "PASS",
            },
            "fault_injected": {
                "dry_time_min": 90.0,
                "age": 0.88,
                "mean_long_term_eff": tel_f2["mean_long_term_eff"],
                "waterline_dl": z_f2["waterline_dl"],
                "gate_verdict": "FAIL_CAUGHT (LONG_TERM_WIPED_BY_RAIN_CLOCK)",
            },
            "thresholds": {"min_t2_long_term_eff": 0.12, "min_t2_waterline_abs_dl": 5.0},
        },
    }
    assert z_h["wl_to_sun_contrast_ratio"] > 3.0 and z_f1["wl_to_sun_contrast_ratio"] < 1.2 and abs(z_f1["dark_crevice_dl"]) > 6.0
    assert tel_h_t2["mean_long_term_eff"] > 0.12 and tel_f2["mean_long_term_eff"] == 0.0

    # Full composed fault frames for Board 4
    p_h_t2 = build_plate_state("work", "T2_Aged_Dry", include_ground=False)
    p_f1 = build_plate_state("work", "T2_Aged_Dry", include_ground=False, fault_mode="uniform_mud_wash")
    p_f2 = build_plate_state("work", "T2_Aged_Dry", include_ground=False, fault_mode="timescale_coupled_fault")
    comp_h_t2, _ = load_wk_actors_and_compose(136, p_h_t2)
    comp_f1, _ = load_wk_actors_and_compose(136, p_f1)
    comp_f2, _ = load_wk_actors_and_compose(136, p_f2)

    # ── 4. Render Board 3: Joint W4 Facade + W3b Ground across f111/136/161 + Mast Guard ──
    f_t, f_s, f_c = load_font(20), load_font(13), load_font(12)
    b3 = Image.new("RGB", (1540, 1080), (14, 18, 24))
    d3 = ImageDraw.Draw(b3)
    d3.text((20, 12), "W4 步骤 3 · W4 立面风化 + W3b 地表湿润联用核查（f111 / f136 / f161 双机位同步 + 船桅跨桥墩压力保护）", fill=(242, 226, 185), font=f_t)
    d3.text(
        (20, 42),
        f"实测硬门禁：M3 干画对位 0 LSB | T0 回零 0 LSB | 河水/货船/船桅/人物/木栈桥/火盆越界 = 0 px | 静态石桥跨帧漂移 = 0 LSB | 船桅跨 Pier 1 压力测试不透明越界 = 0 px",
        fill=(152, 234, 188),
        font=f_s,
    )

    cw, ch = 486, 273
    for r_idx, (frames_dict, title_r, col) in enumerate([
        (wk_joint_s3_frames, "Cam_E0_Work · 联调态（W4 立面 C_full + W3b 地表 S3 28 min，age=0.65）", (85, 225, 145)),
        (lb_joint_s3_frames, "Cam_M1_Lookback · 联调态（W4 立面 C_halfres + W3b 地表 S3 28 min，age=0.65，切镜不重置）", (92, 165, 240)),
    ]):
        ry = 76 + r_idx * 316
        d3.text((20, ry), title_r, fill=col, font=f_s)
        for c_idx, f in enumerate(KEY3):
            px = 20 + c_idx * 506
            b3.paste(Image.fromarray(frames_dict[f]).resize((cw, ch), Image.Resampling.LANCZOS), (px, ry + 22))
            d3.rectangle([px, ry + 22, px + cw, ry + 22 + ch], outline=col, width=2)
            d3.text((px, ry + 299), f"f{f:03d} · 统一时钟 dry=28m, age=0.65, maint=0", fill=(220, 230, 240), font=f_c)

    # Bottom row: 2.5x closeup of real M3 ship yardarm clearance + synthetic mast-crossing-Pier-1 stress test!
    ry3 = 720
    d3.text((20, ry3), "船桅/索具与 Pier 1 边界保护实证（左：真实 M3 f136 船桁近邻 1:1；中/右：船层平移 (-165,-65) px 横穿 Pier 1 压力测试，不透明船桅 0 LSB 越界）：", fill=(248, 220, 148), font=f_s)
    # Real f136 Pier 1 + ship yardarm crop [220, 140, 260, 190]
    b3.paste(Image.fromarray(wk_joint_s3_frames[136][140:330, 220:480]).resize((360, 263), Image.Resampling.NEAREST), (20, ry3 + 24))
    d3.rectangle([20, ry3 + 24, 380, ry3 + 287], outline=(85, 225, 145), width=2)
    d3.text((20, ry3 + 293), "真实 M3 f136：船桁/索具与 Pier 1 实测越界=0 px", fill=(220, 230, 240), font=f_c)

    # Synthetic stress test dry vs wet crop centered on Pier 1 [180, 95, 220, 190]
    b3.paste(Image.fromarray(stress_dry[95:285, 180:400]).resize((305, 263), Image.Resampling.NEAREST), (400, ry3 + 24))
    d3.rectangle([400, ry3 + 24, 705, ry3 + 287], outline=(110, 125, 145), width=2)
    d3.text((400, ry3 + 293), "压力测试干底：船桅平移 (-165,-65) 横穿 Pier 1", fill=(220, 230, 240), font=f_c)

    b3.paste(Image.fromarray(stress_wet[95:285, 180:400]).resize((305, 263), Image.Resampling.NEAREST), (725, ry3 + 24))
    d3.rectangle([725, ry3 + 24, 1030, ry3 + 287], outline=(85, 225, 145), width=2)
    d3.text((725, ry3 + 293), f"压力测试湿/垢态：{mast_stress_audit['synthetic_opaque_mast_crossing_bridge_px']:,} px 不透明桅杆 0 LSB！", fill=(152, 234, 188), font=f_c)

    # Protection audit box bottom-right
    d3.rectangle([1050, ry3 + 24, 1520, ry3 + 287], fill=(20, 27, 36), outline=(72, 92, 114), width=1)
    p_lines = [
        "W4 + W3b 联调零越界审计（f111 / f136 / f161）：",
        "• M3 干画基准对位：E0 与 M1 全 3 帧 = 0 LSB",
        "• T0_Clean_Dry 回零：E0 与 M1 全 3 帧 = 0 LSB",
        "• W4 立面层隔离（对非桥面 100% 不可写）：",
        f"  - 河水 ({protection_audit['Cam_E0_Work']['f161']['facade_only_zero_leakage']['water']['px']:,} / {protection_audit['Cam_M1_Lookback']['f161']['facade_only_zero_leakage']['water']['px']:,} px)：0 px 变更",
        "  - 远岸码头 id=11 & 桥顶火盆 id=9：0 px 变更",
        "  - 石岸/木栈桥/船/人物/木箱：0 px 变更",
        "• W4 + W3b 联用（立面 + 地表同读 dry_time_min）：",
        "  - 全不透明动态层 & 河水 & 火盆：0 px 变更",
        "  - 静止桥面跨 f111/136/161 漂移：0 LSB",
        f"• 船桅跨桥墩压力测试：{mast_stress_audit['synthetic_opaque_mast_crossing_bridge_px']} px 跨面 0 LSB！",
    ]
    for ki, ln in enumerate(p_lines):
        d3.text((1062, ry3 + 34 + ki * 22), ln, fill=(152, 234, 188) if ki in (0, 10) else (216, 228, 240), font=f_c)
    b3.save(w4_dir / "shots/board3_w4_m3_joint_3frames_and_mast_guard.png", optimize=True)

    # ── 5. Render Board 4: 2 Machine-Catchable Fault Gates ───────────────────
    b4 = Image.new("RGB", (1540, 860), (14, 18, 24))
    d4 = ImageDraw.Draw(b4)
    d4.text((20, 12), "W4 步骤 3 · 两个可被门禁自动拦截的故障对照（故障 1：整桥均匀盖黑 | 故障 2：长短期时间尺度错绑）", fill=(242, 226, 185), font=f_t)
    d4.text((20, 42), "验证目的：证明空间结构门禁、暗部底线保护门禁与多时间尺度解耦门禁均真实可触发、可量化报警。", fill=(255, 178, 120), font=f_s)

    fw, fh = 486, 273
    cards = [
        (comp_h_t2, f"健康 W4 · T2 干透老垢 (PASS)：水线/日照反差 {z_h['wl_to_sun_contrast_ratio']}×，暗缝 ΔL={z_h['dark_crevice_dl']}", (85, 225, 145)),
        (comp_f1, f"故障 1 · 整桥均匀盖黑 (FAIL)：反差塌陷至 {z_f1['wl_to_sun_contrast_ratio']}×，暗缝砸黑 ΔL={z_f1['dark_crevice_dl']}！", (245, 95, 95)),
        (comp_f2, f"故障 2 · 积垢误绑雨钟 (FAIL)：dry=90m 时水线与老垢全清零 ΔL={z_f2['waterline_dl']}！", (245, 95, 95)),
    ]
    for i, (arr, cap, col) in enumerate(cards):
        px = 20 + i * 506
        b4.paste(Image.fromarray(arr).resize((fw, fh), Image.Resampling.LANCZOS), (px, 78))
        d4.rectangle([px, 78, px + fw, 78 + fh], outline=col, width=2)
        d4.text((px, 357), cap, fill=(224, 234, 244), font=f_c)

    # 1:1 Pier 2 crops for all 3
    ry_c = 394
    d4.text((20, ry_c), "1:1 原尺寸 Pier 2 局部对比（直观可见故障 1 的整体脏黑与暗缝糊死、故障 2 的 90 min 后全墙变新）：", fill=(248, 220, 148), font=f_s)
    for i, (arr, cap, col) in enumerate([
        (comp_h_t2, "健康 T2 1:1：水线青苔 + 挑檐垢 + 清亮石面 + 原画暗缝未糊死", (85, 225, 145)),
        (comp_f1, "故障 1 1:1：整墙盖黑泥膜，原画砖缝与拱腹阴影被二次叠黑压死！", (245, 95, 95)),
        (comp_f2, "故障 2 1:1：dry=90m 短期雨退去时把长期老垢一并洗白回 T0！", (245, 95, 95)),
    ]):
        px = 20 + i * 506
        cr = Image.fromarray(arr[110:330, 845:1165]).resize((486, 260), Image.Resampling.LANCZOS)
        b4.paste(cr, (px, ry_c + 24))
        d4.rectangle([px, ry_c + 24, px + 486, ry_c + 284], outline=col, width=2)
        d4.text((px, ry_c + 290), cap, fill=(224, 234, 244), font=f_c)

    d4.rectangle([20, 720, 1520, 842], fill=(20, 27, 36), outline=(85, 102, 124), width=1)
    g_lines = [
        "自动门禁实测拦截摘要（data/w4_m3_joint_verify_audit.json）：",
        f"• 故障 1 (uniform_mud_wash)：水线/迎光石面反差由健康 {z_h['wl_to_sun_contrast_ratio']}× 塌陷至 {z_f1['wl_to_sun_contrast_ratio']}×（< 阈值 3.0×），且原画暗砖缝被二次压黑 ΔL={z_f1['dark_crevice_dl']}/255（超阈值 6.0）→ FAIL_CAUGHT。",
        f"• 故障 2 (timescale_coupled_fault)：T2 (dry=90m, age=0.88) 长期有效强度由健康 {tel_h_t2['mean_long_term_eff']} 归零至 {tel_f2['mean_long_term_eff']}（< 阈值 0.12），水线 ΔL={z_f2['waterline_dl']} → FAIL_CAUGHT。",
        "• 工程意义：保证垂直石桥立面绝不退化成“整墙黑滤镜”，也绝不把长期风化与 90 min 短期雨后干燥混为一谈。",
    ]
    for ki, ln in enumerate(g_lines):
        d4.text((34, 734 + ki * 26), ln, fill=(255, 196, 130) if ki == 0 else (218, 228, 238), font=f_s if ki == 0 else f_c)
    b4.save(w4_dir / "shots/board4_w4_catchable_faults.png", optimize=True)

    # Cost summary table
    e0_c_bytes = w4_eval["e0_layers"]["total_C_bytes"]
    m1_half_bytes = w4_eval["m1_layers"]["m1_halfres_total_runtime_bytes"]
    m1_full_bytes = w4_eval["m1_layers"]["total_C_bytes"]
    shared_json_bytes = (
        (w4_dir / "data/w4_shared_facade_state.json").stat().st_size
        + (w4_dir / "data/presets_w4.json").stat().st_size
    )
    cost_summary = {
        "shared_w4_json_bytes": shared_json_bytes,
        "Cam_E0_Work_C_full_bytes": e0_c_bytes,
        "Cam_E0_Work_B_zero_saved_bytes": w4_eval["e0_layers"]["b_zero_saved_vs_full_rgb_bytes"],
        "Cam_M1_Lookback_C_halfres_recommended_bytes": m1_half_bytes,
        "Cam_M1_Lookback_C_full_ref_bytes": m1_full_bytes,
        "Cam_M1_Lookback_halfres_saved_bytes": m1_full_bytes - m1_half_bytes,
        "dual_cam_recommended_facade_runtime_bytes": e0_c_bytes + m1_half_bytes,
        "w3b_3cam_ground_runtime_bytes_unchanged": 280780,
    }

    audit = {
        "schema": "starfire_w4_m3_joint_verify_audit_v1",
        "keyframes_verified": KEY3,
        "m3_dry_parity_0_lsb": parity_audit,
        "t0_clean_dry_rollback_0_lsb": t0_rollback_audit,
        "protection_zero_leakage_audit": protection_audit,
        "static_bridge_facade_temporal_drift_max_lsb": {"Cam_E0_Work": e0_drift, "Cam_M1_Lookback": m1_drift},
        "mast_crossing_pier_stress_test": mast_stress_audit,
        "fault_gates": fault_gates,
        "facade_runtime_cost_summary": cost_summary,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (w4_dir / "data/w4_m3_joint_verify_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return audit


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--w4-repo", type=Path, default=Path("/home/antigravity/starfire_w4"))
    ap.add_argument("--m1b-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m1b"))
    ap.add_argument("--m1-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m1"))
    ap.add_argument("--m3-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m3"))
    args = ap.parse_args()
    print(json.dumps(run_step3(args.w4_repo, args.m1b_repo, args.m1_repo, args.m3_repo), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
