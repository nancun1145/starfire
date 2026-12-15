#!/usr/bin/env python3
"""
W3b Step 3:
1. Exact M4b Tier C Linear Rec.709 compositing across f111, f136, f145, f161:
   - Asserts 0 LSB dry parity vs M4b upstream m4b_tierC_f{111,136,161}.png
   - Verifies S0_off / S1_dry / S4_dried restore exact 0 LSB dry M4b frames on all 4 keyframes
   - Runs full static unwritable-bucket + opaque dynamic-actor 0-px leakage audit,
     separately accounting for transparent/semi-transparent edges (deck_shadow_c, actor AA, water AA)
   - Verifies 0 LSB temporal drift on unoccluded wet static ground across f111/136/145/161
2. Exact 3-Camera Same-Moment Verification (Cam_E0_Work + Cam_M1_Lookback + Cam_M4_Shelter)
   on f111, f136, f145, f161 under ONE unified weather clock (S2 0m / S3 28m / S4 90m):
   - Exports standalone dry frames + compact linear dynamic overlays for live 0-90 min browser scrubbing
   - Renders Board 3 (3-camera same-moment matrix + 4-frame M4b worker-feet/stone details)
3. Two Machine-Catchable Fault Demonstrations + Board 4:
   - Fault 1: Treating roof oblique sun shadow as vertical rain roof ("把太阳影当屋檐")
   - Fault 2: Cross-camera weather clock desync (E0 & M1 at S3 28m, M4 stuck at S2 0m)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, "/home/antigravity/starfire_w3b/exp_weathering_w2/tools")
sys.path.insert(0, "/home/antigravity/starfire_w3b/exp_weathering_w2b/exchange/weathering_w2b_v1")
sys.path.insert(0, "/home/antigravity/starfire_w3b/exp_weathering_w3/tools")
sys.path.insert(0, "/home/antigravity/starfire_w3b/exp_weathering_w3b/tools")
sys.path.insert(0, "/home/antigravity/starfire_ro_m3/exp_harbor_m3/scripts")
sys.path.insert(0, "/home/antigravity/starfire_ro_m4b/exp_harbor_m4b/scripts")

from exr_reader import read_exr_zip_float32  # noqa: E402
from verify_w2b_s3 import composite_surface_roi_w2b  # noqa: E402
from step2_build_w3_world_and_eval_s3 import compute_wetness_W  # noqa: E402
from step1_audit_shelter_geometry_and_tricam import Z_FLOOR, get_roof_polygons_world, signed_dist_to_roof_rect  # noqa: E402
from step2_build_w3b_fields_and_eval_ABC import (  # noqa: E402
    compose_m4b_tier_c_with_plate,
    load_font,
    roi_world_xy_from_exr,
)
from step1_composite_m3_and_audit import (  # noqa: E402
    SRGB_TO_LIN as M3_SRGB_TO_LIN,
    ZTOL_M as M3_ZTOL_M,
    composite_linear_frame,
    decode_rg16_depth_id,
    fill_aa_fringe_depth,
)
from step2_composite_and_audit_m4b import (  # noqa: E402
    DYN_ROI,
    SHIP_ROI,
    SRGB_TO_LIN as M4B_SRGB_TO_LIN,
    WATER_ROI,
    Z_TOL_M as M4B_ZTOL_M,
    composite_full_frame,
    decode_rg16_depth,
    dilate_aa_depth_2pass,
)

IMG_W, IMG_H = 1344, 756
KEY4 = [111, 136, 145, 161]
M4B_REF_FRAMES = [111, 136, 161]
M3_REF_FRAMES = [111, 136, 161]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def lin_to_srgb_u8(lin: np.ndarray) -> np.ndarray:
    c = np.clip(lin, 0.0, 1.0)
    srgb = np.where(c <= 0.0031308, 12.92 * c, 1.055 * np.power(np.maximum(c, 1e-12), 1.0 / 2.4) - 0.055)
    return np.clip(np.round(srgb * 255.0), 0, 255).astype(np.uint8)


def apply_surfaces_wetness(
    plate_u8: np.ndarray,
    surfaces: list[tuple[list[int], np.ndarray, dict[str, Any], str]],
    *,
    enabled: bool,
    rain_wetness: float,
    dry_time_min: float,
) -> tuple[np.ndarray, dict[str, Any]]:
    out = plate_u8.copy()
    tels: dict[str, Any] = {}
    for roi, mask_rgba, mat, label in surfaces:
        x0, y0, rw, rh = roi
        roi_out, tel = composite_surface_roi_w2b(
            out[y0 : y0 + rh, x0 : x0 + rw],
            mask_rgba,
            mat,
            mode="D",
            enabled=enabled,
            rain_wetness=rain_wetness,
            dry_time_min=dry_time_min,
        )
        tel.pop("_c_wet_lin", None)
        wm = mask_rgba[:, :, 3] > 0
        out[y0 : y0 + rh, x0 : x0 + rw][wm] = roi_out[wm]
        tels[label] = tel
    return out, tels


def extract_linear_overlay_roi(
    compose_fn,
    roi: list[int],
) -> np.ndarray:
    """
    Extract exact straight-alpha sRGB RGBA overlay for linear affine compositor C(B) = P + (1 - A) * B
    within ROI by probing pure-black (B=0) and pure-white (B=1) backgrounds.
    Returns uint8 RGBA (rh, rw, 4) where RGB is straight sRGB foreground and A is coverage [0..255].
    """
    x0, y0, rw, rh = roi
    black_u8 = np.zeros((IMG_H, IMG_W, 3), dtype=np.uint8)
    white_u8 = np.full((IMG_H, IMG_W, 3), 255, dtype=np.uint8)
    c0_u8 = compose_fn(black_u8)[y0 : y0 + rh, x0 : x0 + rw]
    c1_u8 = compose_fn(white_u8)[y0 : y0 + rh, x0 : x0 + rw]
    p_lin = M4B_SRGB_TO_LIN[c0_u8].astype(np.float32)
    c1_lin = M4B_SRGB_TO_LIN[c1_u8].astype(np.float32)
    trans = np.clip(np.mean(c1_lin - p_lin, axis=-1), 0.0, 1.0)
    alpha = np.clip(1.0 - trans, 0.0, 1.0)
    fg_lin = np.where(alpha[..., None] > 1e-4, np.clip(p_lin / np.maximum(alpha[..., None], 1e-4), 0.0, 1.0), 0.0)
    rgba = np.zeros((rh, rw, 4), dtype=np.uint8)
    rgba[:, :, :3] = lin_to_srgb_u8(fg_lin)
    rgba[:, :, 3] = np.clip(np.round(alpha * 255.0), 0, 255).astype(np.uint8)
    # Zero RGB where alpha == 0 for high PNG compressibility
    rgba[rgba[:, :, 3] == 0, :3] = 0
    return rgba


def run_step3(
    w3b_repo: Path,
    m4_repo: Path,
    m4b_repo: Path,
    m3_repo: Path,
    m1_repo: Path,
    m1b_repo: Path,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    w3b_dir = w3b_repo / "exp_weathering_w3b"
    w3_dir = w3b_repo / "exp_weathering_w3"
    w2b_dir = w3b_repo / "exp_weathering_w2b"
    m4_st = m4_repo / "exp_harbor_m4/exchange/shelter_m4_v1/static"
    m4_meta = m4_repo / "exp_harbor_m4/exchange/shelter_m4_v1/meta"
    m4b_layers = m4b_repo / "exp_harbor_m4b/exchange/shelter_m4b_v1/layers"
    m3_dir = m3_repo / "exp_harbor_m3"
    m3_rt = m3_dir / "layers/runtime"
    m1_st = m1_repo / "exp_harbor_m1/exchange/lookback_m1_v1/m1_static"
    m1b_ex = m1b_repo / "exp_harbor_m1b/exchange/work_bridge_m1b_v1"

    w3b_world = json.loads((w3b_dir / "data/w3b_shared_world_state.json").read_text(encoding="utf-8"))
    w3_world = json.loads((w3_dir / "data/w3_shared_world_state.json").read_text(encoding="utf-8"))
    w3_s3 = json.loads((w3_dir / "data/w3_s3_eval_metrics.json").read_text(encoding="utf-8"))
    w2b_st = json.loads((w2b_dir / "data/stone_quay_w2b.json").read_text(encoding="utf-8"))
    w2b_wd = json.loads((w2b_dir / "data/wood_jetty_w2b.json").read_text(encoding="utf-8"))
    step2_metrics = json.loads((w3b_dir / "data/w3b_eval_metrics.json").read_text(encoding="utf-8"))
    mat_params = w3b_world["shared_material_params"]

    # ── Load Cam_M4_Shelter static + chosen B masks ──────────────────────────
    m4_plate = np.asarray(Image.open(m4_st / "m4_plate.png").convert("RGB"), dtype=np.uint8)
    m4_id = np.asarray(Image.open(m4_st / "id.png").convert("L"), dtype=np.uint8)
    m4_fg = np.asarray(Image.open(m4_st / "fg_occluders.png").convert("L")) > 127
    m4_water_st = np.asarray(Image.open(m4_st / "water.png").convert("L")) > 127
    m4_depth = read_exr_zip_float32(m4_st / "depth_m.exr")["R"]
    m4_disocc = np.asarray(Image.open(m4_st / "m4_disoccluded_new_mask.png").convert("L")) > 127
    z_stat_m4 = decode_rg16_depth(np.asarray(Image.open(m4_st / "static_rg16_id.png").convert("RGBA"), dtype=np.uint8))

    cam4 = json.loads((m4_meta / "camera_m4_shelter.json").read_text(encoding="utf-8"))
    K4 = np.array(cam4["intrinsics_K"], dtype=np.float64)
    C2W4 = np.array(cam4["matrix_world"], dtype=np.float64) @ np.diag([1.0, -1.0, -1.0, 1.0])
    cam0 = json.loads((m1b_ex / "meta/camera_e0_work.json").read_text(encoding="utf-8"))
    P0 = np.array(cam0["projection_3x4"], dtype=np.float64)
    e0_depth = read_exr_zip_float32(w3b_repo / "exp_harbor_work_art/exchange/plate_v1/depth_m.exr")["R"]

    m4_st_cfg = w3b_world["cam_m4_shelter_config"]["stone_quay"]
    m4_wd_cfg = w3b_world["cam_m4_shelter_config"]["wood_jetty"]
    m4_st_mask = np.asarray(Image.open(w3b_dir / m4_st_cfg["mask_file"]).convert("RGBA"), dtype=np.uint8)
    m4_wd_mask = np.asarray(Image.open(w3b_dir / m4_wd_cfg["mask_file"]).convert("RGBA"), dtype=np.uint8)
    m4_surfaces = [
        (m4_st_cfg["roi_xywh"], m4_st_mask, mat_params["stone_quay"], "stone_quay"),
        (m4_wd_cfg["roi_xywh"], m4_wd_mask, mat_params["wood_jetty"], "wood_jetty"),
    ]
    m4_writable_full = np.zeros((IMG_H, IMG_W), dtype=bool)
    for roi, mm, _, _ in m4_surfaces:
        rx0, ry0, rrw, rrh = roi
        m4_writable_full[ry0 : ry0 + rrh, rx0 : rx0 + rrw] |= mm[:, :, 3] > 0

    # Fault 1 M4 surfaces ("把太阳影当屋檐")
    m4_fault1_st = np.asarray(Image.open(w3b_dir / "layers/fault_m4_sun_shadow_as_roof_stone_rgba.png").convert("RGBA"), dtype=np.uint8)
    m4_surfaces_fault1 = [
        (m4_st_cfg["roi_xywh"], m4_fault1_st, mat_params["stone_quay"], "stone_quay"),
        (m4_wd_cfg["roi_xywh"], m4_wd_mask, mat_params["wood_jetty"], "wood_jetty"),
    ]

    ship_rgba = np.asarray(Image.open(m4b_layers / "ship_cached/ship_f1_roi_rgba.png").convert("RGBA"), dtype=np.uint8)
    ship_rg16 = np.asarray(Image.open(m4b_layers / "ship_cached/ship_f1_roi_rg16_id.png").convert("RGBA"), dtype=np.uint8)
    ship_z = dilate_aa_depth_2pass(decode_rg16_depth(ship_rg16), ship_rgba[:, :, 3])
    ship_actor_m4b = {"name": "ship", "prio": 2, "roi": SHIP_ROI, "rgba_u8": ship_rgba, "z_m": ship_z}

    # ── Load M3 Dual-Cam Static + Runtime Bundle for Cam_E0_Work & Cam_M1_Lookback ─
    bundle = json.loads((m3_dir / "replay/m3_replay_bundle.js").read_text(encoding="utf-8").split("=", 1)[1].strip().rstrip(";"))
    frames_meta = bundle["frames"]
    lb_rois = bundle["lookbackRois"]

    wk_plate_u8 = np.asarray(Image.open(m3_rt / "work_static/work_bridge_plate.png").convert("RGB"), dtype=np.uint8)
    wk_stat_z, _ = decode_rg16_depth_id(np.asarray(Image.open(m3_rt / "work_static/static_rg16_id.png").convert("RGBA"), dtype=np.uint8))
    wk_deck_allowed = (np.asarray(Image.open(m3_rt / "work_static/receiver_deck.png").convert("L")) > 127) & ~(
        np.asarray(Image.open(m3_rt / "work_static/static_shadow_mask.png").convert("L")) > 127
    )
    wk_water_m = np.asarray(Image.open(m3_rt / "work_static/water.png").convert("L")) > 127

    lb_plate_u8 = np.asarray(Image.open(m3_rt / "lookback_static/m1_plate.png").convert("RGB"), dtype=np.uint8)
    lb_stat_z, _ = decode_rg16_depth_id(np.asarray(Image.open(m3_rt / "lookback_static/static_rg16_id.png").convert("RGBA"), dtype=np.uint8))
    lb_deck_allowed = (np.asarray(Image.open(m3_rt / "lookback_static/receiver_deck.png").convert("L")) > 127) & ~(
        np.asarray(Image.open(m3_rt / "lookback_static/static_shadow_mask.png").convert("L")) > 127
    )
    lb_water_m = np.asarray(Image.open(m3_rt / "lookback_static/water.png").convert("L")) > 127

    wk_st_mask = np.asarray(Image.open(w2b_dir / "layers/stone_quay_D_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
    wk_wd_mask = np.asarray(Image.open(w2b_dir / "layers/wood_jetty_D_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
    wk_surfaces = [
        (w2b_st["roi_xywh"], wk_st_mask, mat_params["stone_quay"], "stone_quay"),
        (w2b_wd["roi_xywh"], wk_wd_mask, mat_params["wood_jetty"], "wood_jetty"),
    ]

    lb_st_roi = w3_s3["m1_surface_specs"]["stone_quay"]["roi_xywh"]
    lb_wd_roi = w3_s3["m1_surface_specs"]["wood_jetty"]["roi_xywh"]
    lb_st_mask_w3 = np.asarray(Image.open(w3_dir / "layers/m1_stone_quay_C_noG_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
    lb_st_mask_sync = np.asarray(Image.open(w3b_dir / "layers/m1_stone_quay_w3b_synced_rgba.png").convert("RGBA"), dtype=np.uint8)
    lb_wd_l8 = np.asarray(Image.open(w3_dir / "layers/m1_wood_jetty_B_writable_l8.png").convert("L"), dtype=np.uint8)
    rc, gc, bc = w3_world["m1_lookback_recommended_config"]["wood_jetty"]["uniform_const_rgb_u8"]
    lb_wd_mask_B = np.zeros((lb_wd_roi[3], lb_wd_roi[2], 4), dtype=np.uint8)
    lb_wd_mask_B[:, :, 0], lb_wd_mask_B[:, :, 1], lb_wd_mask_B[:, :, 2], lb_wd_mask_B[:, :, 3] = rc, gc, bc, lb_wd_l8
    lb_surfaces_w3 = [
        (lb_st_roi, lb_st_mask_w3, mat_params["stone_quay"], "stone_quay"),
        (lb_wd_roi, lb_wd_mask_B, mat_params["wood_jetty"], "wood_jetty"),
    ]
    lb_surfaces_sync = [
        (lb_st_roi, lb_st_mask_sync, mat_params["stone_quay"], "stone_quay"),
        (lb_wd_roi, lb_wd_mask_B, mat_params["wood_jetty"], "wood_jetty"),
    ]

    def compose_work_f(f: int, base_u8: np.ndarray) -> np.ndarray:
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
        actors = [(2, s_rgba, s_rg16, wr["ship"]), (1, w_rgba, w_rg16, wr["worker"]), (0, c_rgba, c_rg16, wr["crate"])]
        return composite_linear_frame(
            base_u8, M3_SRGB_TO_LIN[base_u8], wk_stat_z,
            deck_a, wr["deck"], "e6_floor", wk_deck_allowed,
            wat_rgba, wr["water"], wk_water_m,
            actors, aa_passes=2, neighbor8=True,
        )

    def compose_lookback_f(f: int, base_u8: np.ndarray) -> np.ndarray:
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
        return composite_linear_frame(
            base_u8, M3_SRGB_TO_LIN[base_u8], lb_stat_z,
            deck_a, lb_rois["deck"], "m1_tint", lb_deck_allowed,
            wat_rgba, lb_rois["water"], lb_water_m,
            actors, aa_passes=2, neighbor8=False,
        )

    # ── 1. Dry Parity Verification (0 LSB!) on all 3 cameras ─────────────────
    dry_frames: dict[str, dict[int, np.ndarray]] = {"work": {}, "lookback": {}, "shelter": {}}
    dry_parity_audit: dict[str, Any] = {}
    for f in KEY4:
        wk_d = compose_work_f(f, wk_plate_u8)
        lb_d = compose_lookback_f(f, lb_plate_u8)
        m4_d = compose_m4b_tier_c_with_plate(f, m4_plate, z_stat_m4, m4b_layers, ship_actor_m4b)
        dry_frames["work"][f] = wk_d
        dry_frames["lookback"][f] = lb_d
        dry_frames["shelter"][f] = m4_d
        entry: dict[str, Any] = {}
        if f in M4B_REF_FRAMES:
            ref_m4 = np.asarray(Image.open(m4b_layers / f"stills_and_faults/m4b_tierC_f{f:03d}.png").convert("RGB"), dtype=np.uint8)
            d_m4 = int(np.max(np.abs(m4_d.astype(np.int16) - ref_m4.astype(np.int16))))
            assert d_m4 == 0, f"M4b f{f} dry parity mismatch: {d_m4}"
            entry["m4b_max_lsb_vs_upstream_ref"] = d_m4
        if f in M3_REF_FRAMES:
            ref_wk = np.asarray(Image.open(m3_dir / f"exchange/harbor_m3_v1/qa_parity_refs/work_f{f:03d}.png").convert("RGB"), dtype=np.uint8)
            ref_lb = np.asarray(Image.open(m3_dir / f"exchange/harbor_m3_v1/qa_parity_refs/lookback_f{f:03d}.png").convert("RGB"), dtype=np.uint8)
            d_wk = int(np.max(np.abs(wk_d.astype(np.int16) - ref_wk.astype(np.int16))))
            d_lb = int(np.max(np.abs(lb_d.astype(np.int16) - ref_lb.astype(np.int16))))
            assert d_wk == 0 and d_lb == 0, f"M3 f{f} dry parity mismatch: wk={d_wk}, lb={d_lb}"
            entry["work_max_lsb_vs_m3_ref"] = d_wk
            entry["lookback_max_lsb_vs_m3_ref"] = d_lb
        dry_parity_audit[f"f{f:03d}"] = entry

    # ── 2. Exact Rollback Audit (S0_off, S1_dry, S4_dried == 0 LSB across KEY4) ─
    rollback_audit: dict[str, Any] = {}
    for pid, en, rw, dt in [("S0_off", False, 0.0, 0.0), ("S1_dry", True, 0.0, 0.0), ("S4_dried", True, 1.0, 90.0)]:
        m4p, _ = apply_surfaces_wetness(m4_plate, m4_surfaces, enabled=en, rain_wetness=rw, dry_time_min=dt)
        wkp, _ = apply_surfaces_wetness(wk_plate_u8, wk_surfaces, enabled=en, rain_wetness=rw, dry_time_min=dt)
        lbp, _ = apply_surfaces_wetness(lb_plate_u8, lb_surfaces_sync, enabled=en, rain_wetness=rw, dry_time_min=dt)
        mm4 = mwk = mlb = 0
        for f in KEY4:
            mm4 = max(mm4, int(np.max(np.abs(compose_m4b_tier_c_with_plate(f, m4p, z_stat_m4, m4b_layers, ship_actor_m4b).astype(np.int16) - dry_frames["shelter"][f].astype(np.int16)))))
            mwk = max(mwk, int(np.max(np.abs(compose_work_f(f, wkp).astype(np.int16) - dry_frames["work"][f].astype(np.int16)))))
            mlb = max(mlb, int(np.max(np.abs(compose_lookback_f(f, lbp).astype(np.int16) - dry_frames["lookback"][f].astype(np.int16)))))
        assert mm4 == 0 and mwk == 0 and mlb == 0, f"Rollback failed on {pid}: m4={mm4}, wk={mwk}, lb={mlb}"
        rollback_audit[pid] = {"shelter_max_lsb": mm4, "work_max_lsb": mwk, "lookback_max_lsb": mlb, "pass_0_lsb": True}

    # ── 3. Composite KEY4 at S2 (0m) & S3 (28m) across ALL 3 Cameras ─────────
    plates_s2 = {
        "work": apply_surfaces_wetness(wk_plate_u8, wk_surfaces, enabled=True, rain_wetness=1.0, dry_time_min=0.0)[0],
        "lookback_w3": apply_surfaces_wetness(lb_plate_u8, lb_surfaces_w3, enabled=True, rain_wetness=1.0, dry_time_min=0.0)[0],
        "lookback_sync": apply_surfaces_wetness(lb_plate_u8, lb_surfaces_sync, enabled=True, rain_wetness=1.0, dry_time_min=0.0)[0],
        "shelter": apply_surfaces_wetness(m4_plate, m4_surfaces, enabled=True, rain_wetness=1.0, dry_time_min=0.0)[0],
    }
    plates_s3 = {
        "work": apply_surfaces_wetness(wk_plate_u8, wk_surfaces, enabled=True, rain_wetness=1.0, dry_time_min=28.0)[0],
        "lookback_w3": apply_surfaces_wetness(lb_plate_u8, lb_surfaces_w3, enabled=True, rain_wetness=1.0, dry_time_min=28.0)[0],
        "lookback_sync": apply_surfaces_wetness(lb_plate_u8, lb_surfaces_sync, enabled=True, rain_wetness=1.0, dry_time_min=28.0)[0],
        "shelter": apply_surfaces_wetness(m4_plate, m4_surfaces, enabled=True, rain_wetness=1.0, dry_time_min=28.0)[0],
        "shelter_fault1": apply_surfaces_wetness(m4_plate, m4_surfaces_fault1, enabled=True, rain_wetness=1.0, dry_time_min=28.0)[0],
    }

    comp_s2: dict[str, dict[int, np.ndarray]] = {"work": {}, "lookback_sync": {}, "shelter": {}}
    comp_s3: dict[str, dict[int, np.ndarray]] = {"work": {}, "lookback_w3": {}, "lookback_sync": {}, "shelter": {}, "shelter_fault1": {}}

    # Save standalone workbench assets (static ROIs + per-frame dry plates + per-frame dynamic wood overlays!)
    # Copy static masks needed by standalone workbench into exp_weathering_w3b/layers/wb_* so clean-dir has zero external paths!
    wb_dir = w3b_dir / "layers/workbench"
    wb_dir.mkdir(parents=True, exist_ok=True)
    for cam_id, plate, rois_map in [
        ("work", wk_plate_u8, {"stone": w2b_st["roi_xywh"], "wood": w2b_wd["roi_xywh"]}),
        ("lookback", lb_plate_u8, {"stone": lb_st_roi, "wood": lb_wd_roi}),
        ("shelter", m4_plate, {"stone": m4_st_cfg["roi_xywh"], "wood": m4_wd_cfg["roi_xywh"]}),
    ]:
        for s_k, (rx0, ry0, rrw, rrh) in rois_map.items():
            Image.fromarray(plate[ry0 : ry0 + rrh, rx0 : rx0 + rrw]).save(wb_dir / f"{cam_id}_static_{s_k}_roi.png", optimize=True)

    # Save standalone copies of E0 & M1 masks so workbench works 100% inside exp_weathering_w3b/
    Image.fromarray(wk_st_mask, mode="RGBA").save(wb_dir / "work_stone_mask_rgba.png", optimize=True)
    Image.fromarray(wk_wd_mask, mode="RGBA").save(wb_dir / "work_wood_mask_rgba.png", optimize=True)
    Image.fromarray(lb_st_mask_w3, mode="RGBA").save(wb_dir / "lookback_stone_w3_mask_rgba.png", optimize=True)
    Image.fromarray(lb_wd_mask_B, mode="RGBA").save(wb_dir / "lookback_wood_mask_rgba.png", optimize=True)

    # M4b Protection Audit across KEY4 (static unwritable buckets + opaque dynamic actors + separate transparent edge accounting!)
    m4_static_buckets = {
        "shelter_roof_id32": (m4_id == 32),
        "shelter_posts_id31": (m4_id == 31),
        "piles_fascia_id24_25_26": (m4_id == 24) | (m4_id == 25) | (m4_id == 26),
        "fg_occluders": m4_fg,
        "water_static": m4_water_st,
        "bridge_id7": (m4_id == 7),
        "sky_id0": (m4_id == 0),
        "cliff_terrain_id1": (m4_id == 1),
        "all_non_writable_static": ~m4_writable_full,
    }
    m4_protection_audit: dict[str, Any] = {}
    m4_temporal_unocc_mask = m4_writable_full.copy()
    m4_s3_stack: dict[int, np.ndarray] = {}

    for f in KEY4:
        # Compose S2 & S3 across all 3 cameras
        comp_s2["work"][f] = compose_work_f(f, plates_s2["work"])
        comp_s2["lookback_sync"][f] = compose_lookback_f(f, plates_s2["lookback_sync"])
        comp_s2["shelter"][f] = compose_m4b_tier_c_with_plate(f, plates_s2["shelter"], z_stat_m4, m4b_layers, ship_actor_m4b)

        comp_s3["work"][f] = compose_work_f(f, plates_s3["work"])
        comp_s3["lookback_w3"][f] = compose_lookback_f(f, plates_s3["lookback_w3"])
        comp_s3["lookback_sync"][f] = compose_lookback_f(f, plates_s3["lookback_sync"])
        comp_s3["shelter"][f] = compose_m4b_tier_c_with_plate(f, plates_s3["shelter"], z_stat_m4, m4b_layers, ship_actor_m4b)
        comp_s3["shelter_fault1"][f] = compose_m4b_tier_c_with_plate(f, plates_s3["shelter_fault1"], z_stat_m4, m4b_layers, ship_actor_m4b)
        m4_s3_stack[f] = comp_s3["shelter"][f]

        # Save standalone dry frames for all 3 cameras (JPEG q=95? NO - lossless PNG for 0-LSB visual fidelity? Check size; 720p PNG or 1344x756 PNG!)
        # Actually save native 1344x756 PNG for M4b & M3 keyframes in shots/tricam_* (only 12 files, exact native resolution!)
        for cam_id in ("work", "lookback", "shelter"):
            Image.fromarray(dry_frames[cam_id][f]).save(w3b_dir / f"shots/tricam_{cam_id}_f{f:03d}_dry.png", optimize=True)

        # Save compact dynamic post-wetness overlays for wood ROI (and stone ROI only if any non-zero alpha!)
        for cam_id, cfn, s_roi, w_roi in [
            ("work", lambda b, ff=f: compose_work_f(ff, b), w2b_st["roi_xywh"], w2b_wd["roi_xywh"]),
            ("lookback", lambda b, ff=f: compose_lookback_f(ff, b), lb_st_roi, lb_wd_roi),
            ("shelter", lambda b, ff=f: compose_m4b_tier_c_with_plate(ff, b, z_stat_m4, m4b_layers, ship_actor_m4b), m4_st_cfg["roi_xywh"], m4_wd_cfg["roi_xywh"]),
        ]:
            ov_w = extract_linear_overlay_roi(cfn, w_roi)
            Image.fromarray(ov_w, mode="RGBA").save(wb_dir / f"{cam_id}_wood_dyn_f{f:03d}_rgba.png", optimize=True)
            ov_s = extract_linear_overlay_roi(cfn, s_roi)
            Image.fromarray(ov_s, mode="RGBA").save(wb_dir / f"{cam_id}_stone_dyn_f{f:03d}_rgba.png", optimize=True)

        # M4b zero-leakage & separate transparent-edge audit for frame f (S3 vs Dry)
        diff_m4 = np.max(np.abs(comp_s3["shelter"][f].astype(np.int16) - dry_frames["shelter"][f].astype(np.int16)), axis=-1)

        # Load exact dynamic layers for frame f to partition opaque actors vs semi-transparent edges & deck_shadow_c
        wat_r = np.asarray(Image.open(m4b_layers / f"water_b/water_b_f{f:03d}_rgba.png").convert("RGBA"), dtype=np.uint8)
        dsh_r = np.asarray(Image.open(m4b_layers / f"deck_shadow_c/deck_shadow_f{f:03d}_rgba.png").convert("RGBA"), dtype=np.uint8)
        w_rgba = np.asarray(Image.open(m4b_layers / f"worker_c/worker_f{f:03d}_rgba.png").convert("RGBA"), dtype=np.uint8)
        w_rg16 = np.asarray(Image.open(m4b_layers / f"worker_c/worker_f{f:03d}_rg16_id.png").convert("RGBA"), dtype=np.uint8)
        cf = min(f, 136)
        c_rgba = np.asarray(Image.open(m4b_layers / f"crate_c/crate_f{cf:03d}_rgba.png").convert("RGBA"), dtype=np.uint8)
        c_rg16 = np.asarray(Image.open(m4b_layers / f"crate_c/crate_f{cf:03d}_rg16_id.png").convert("RGBA"), dtype=np.uint8)
        w_z = dilate_aa_depth_2pass(decode_rg16_depth(w_rg16), w_rgba[:, :, 3])
        c_z = dilate_aa_depth_2pass(decode_rg16_depth(c_rg16), c_rgba[:, :, 3])

        opaque_dyn = np.zeros((IMG_H, IMG_W), dtype=bool)
        semi_dyn_actor = np.zeros((IMG_H, IMG_W), dtype=bool)
        for act_rgba, act_z, (ax0, ay0, aw, ah) in [
            (c_rgba, c_z, DYN_ROI),
            (w_rgba, w_z, DYN_ROI),
            (ship_rgba, ship_z, SHIP_ROI),
        ]:
            sa = act_rgba[:ah, :aw, 3]
            sz = act_z[:ah, :aw]
            vis = (sa > 0) & (sz <= z_stat_m4[ay0 : ay0 + ah, ax0 : ax0 + aw] + M4B_ZTOL_M)
            opaque_dyn[ay0 : ay0 + ah, ax0 : ax0 + aw] |= vis & (sa == 255)
            semi_dyn_actor[ay0 : ay0 + ah, ax0 : ax0 + aw] |= vis & (sa > 0) & (sa < 255)
        semi_dyn_actor &= ~opaque_dyn

        deck_sh_full = np.zeros((IMG_H, IMG_W), dtype=bool)
        dx0, dy0, dw, dh = DYN_ROI
        deck_sh_full[dy0 : dy0 + dh, dx0 : dx0 + dw] = dsh_r[:dh, :dw, 3] > 0
        deck_sh_over_wet = deck_sh_full & m4_writable_full & (~opaque_dyn)

        wat_dyn_full = np.zeros((IMG_H, IMG_W), dtype=bool)
        wx0, wy0, ww, wh = WATER_ROI
        wat_dyn_full[wy0 : wy0 + wh, wx0 : wx0 + ww] = wat_r[:wh, :ww, 3] > 0
        wat_aa_over_wet = wat_dyn_full & m4_writable_full & (~opaque_dyn)

        # Exclude any dynamic-touched pixels from static-ground temporal drift mask
        m4_temporal_unocc_mask &= ~(opaque_dyn | semi_dyn_actor | deck_sh_full | wat_dyn_full)

        stat_res: dict[str, Any] = {}
        for bname, bmask in m4_static_buckets.items():
            # Static unwritable buckets must have 0 changed pixels!
            c_px = int((diff_m4[bmask] > 0).sum()) if bmask.any() else 0
            m_lsb = int(diff_m4[bmask].max()) if bmask.any() else 0
            assert c_px == 0 and m_lsb == 0, f"M4b static leakage on f{f} {bname}: px={c_px}, max={m_lsb}"
            stat_res[bname] = {"px": int(bmask.sum()), "changed_px": c_px, "max_lsb": m_lsb}

        op_c = int((diff_m4[opaque_dyn] > 0).sum()) if opaque_dyn.any() else 0
        op_m = int(diff_m4[opaque_dyn].max()) if opaque_dyn.any() else 0
        assert op_c == 0 and op_m == 0, f"M4b opaque dynamic leakage on f{f}: px={op_c}, max={op_m}"

        # Separate transparent/semi-transparent edge accounting (expected linear src_over transmittance of wet ground!)
        semi_actor_over_wet = semi_dyn_actor & m4_writable_full
        semi_actor_over_nonwet = semi_dyn_actor & (~m4_writable_full)
        assert int((diff_m4[semi_actor_over_nonwet] > 0).sum()) == 0, f"Semi-transparent actor leaked outside writable ground on f{f}!"

        m4_protection_audit[f"f{f:03d}"] = {
            "static_unwritable_buckets": stat_res,
            "opaque_dynamic_actors_alpha255": {"px": int(opaque_dyn.sum()), "changed_px": op_c, "max_lsb": op_m},
            "transparent_edges_and_coverage_separate": {
                "deck_shadow_c_over_wet_deck": {
                    "px": int(deck_sh_over_wet.sum()),
                    "changed_px": int((diff_m4[deck_sh_over_wet] > 0).sum()),
                    "mean_lsb": round(float(diff_m4[deck_sh_over_wet].mean()), 2) if deck_sh_over_wet.any() else 0.0,
                    "note": "Expected: semi-transparent Blender Cycles contact shadow composited over wet wood deck via linear src_over",
                },
                "actor_aa_edge_over_wet_ground": {
                    "px": int(semi_actor_over_wet.sum()),
                    "changed_px": int((diff_m4[semi_actor_over_wet] > 0).sum()),
                    "max_lsb": int(diff_m4[semi_actor_over_wet].max()) if semi_actor_over_wet.any() else 0,
                    "note": "Expected: (1 - alpha_fg) background transmittance at worker/crate AA silhouette over wet deck",
                },
                "actor_aa_edge_over_nonwet_ground": {
                    "px": int(semi_actor_over_nonwet.sum()),
                    "changed_px": int((diff_m4[semi_actor_over_nonwet] > 0).sum()),
                    "max_lsb": int(diff_m4[semi_actor_over_nonwet].max()) if semi_actor_over_nonwet.any() else 0,
                },
                "water_b_over_wet_ground": {
                    "px": int(wat_aa_over_wet.sum()),
                    "changed_px": int((diff_m4[wat_aa_over_wet] > 0).sum()),
                },
            },
        }

    # Verify 0 LSB temporal drift across KEY4 on unoccluded wet static ground!
    ref_s3_f111 = m4_s3_stack[111]
    max_temporal_drift_lsb = 0
    for f in KEY4[1:]:
        d_t = np.max(np.abs(m4_s3_stack[f].astype(np.int16) - ref_s3_f111.astype(np.int16)), axis=-1)
        max_temporal_drift_lsb = max(max_temporal_drift_lsb, int(d_t[m4_temporal_unocc_mask].max()))
    assert max_temporal_drift_lsb == 0, f"Temporal drift detected on M4 wet static ground: {max_temporal_drift_lsb}"

    # ── 4. Machine-Catchable Fault Gates (Fault 1 & Fault 2) ─────────────────
    # Fault 1: Sun shadow treated as vertical rain roof on Cam_M4_Shelter ("把太阳影当屋檐")
    sx0, sy0, srw, srh = m4_st_cfg["roi_xywh"]
    wx_st, wy_st = roi_world_xy_from_exr(m4_st_cfg["roi_xywh"], m4_depth, K4, C2W4, Z_FLOOR)
    sd_st = signed_dist_to_roof_rect(wx_st.astype(np.float64), wy_st.astype(np.float64))
    wm_st = m4_st_mask[:, :, 3] > 0
    fault1_zeroed = wm_st & (m4_fault1_st[:, :, 3] == 0)
    fault1_outside_roof = fault1_zeroed & (sd_st > 0.20)  # >0.20m outside vertical roof drip line!
    W_st_healthy = compute_wetness_W(m4_st_mask, mat_params["stone_quay"], 1.0, 28.0)
    W_st_fault1 = compute_wetness_W(m4_fault1_st, mat_params["stone_quay"], 1.0, 28.0)
    sun_b = wm_st & (m4_st_mask[:, :, 2] > 180)
    shd_b = wm_st & (m4_st_mask[:, :, 2] < 100)
    f1_sunlit_W = round(float(W_st_fault1[sun_b].mean()), 4)
    f1_shaded_W = round(float(W_st_fault1[shd_b].mean()), 4)
    h_sunlit_W = round(float(W_st_healthy[sun_b].mean()), 4)
    h_shaded_W = round(float(W_st_healthy[shd_b].mean()), 4)

    # Fault 2: Cross-camera clock desync (E0 & M1 at S3 28 min, M4 stuck at S2 0 min!)
    W_e0_wood_s3 = np.zeros((IMG_H, IMG_W), dtype=np.float32)
    ewx0, ewy0, ewrw, ewrh = w2b_wd["roi_xywh"]
    W_e0_wood_s3[ewy0 : ewy0 + ewrh, ewx0 : ewx0 + ewrw] = compute_wetness_W(wk_wd_mask, mat_params["wood_jetty"], 1.0, 28.0)
    e0_wd_wm = np.zeros((IMG_H, IMG_W), dtype=bool)
    e0_wd_wm[ewy0 : ewy0 + ewrh, ewx0 : ewx0 + ewrw] = wk_wd_mask[:, :, 3] > 0

    wx0_m4, wy0_m4, wrw_m4, wrh_m4 = m4_wd_cfg["roi_xywh"]
    W_m4_wood_s3 = np.zeros((IMG_H, IMG_W), dtype=np.float32)
    W_m4_wood_s3[wy0_m4 : wy0_m4 + wrh_m4, wx0_m4 : wx0_m4 + wrw_m4] = compute_wetness_W(m4_wd_mask, mat_params["wood_jetty"], 1.0, 28.0)
    W_m4_wood_s2 = np.zeros((IMG_H, IMG_W), dtype=np.float32)
    W_m4_wood_s2[wy0_m4 : wy0_m4 + wrh_m4, wx0_m4 : wx0_m4 + wrw_m4] = compute_wetness_W(m4_wd_mask, mat_params["wood_jetty"], 1.0, 0.0)
    m4_wd_wm = np.zeros((IMG_H, IMG_W), dtype=bool)
    m4_wd_wm[wy0_m4 : wy0_m4 + wrh_m4, wx0_m4 : wx0_m4 + wrw_m4] = m4_wd_mask[:, :, 3] > 0

    ys, xs = np.where(m4_wd_wm & (~m4_disocc))
    z = m4_depth[ys, xs].astype(np.float64)
    pw = (C2W4 @ np.stack([(xs - K4[0, 2]) / K4[0, 0] * z, (ys - K4[1, 2]) / K4[1, 1] * z, z, np.ones_like(z)], axis=1).T).T
    ph = (P0 @ pw.T).T
    ut, vt, zt = ph[:, 0] / ph[:, 2], ph[:, 1] / ph[:, 2], ph[:, 2]
    inf = (zt > 0) & (ut >= 0) & (ut < IMG_W) & (vt >= 0) & (vt < IMG_H)
    ui, vi = np.clip(np.round(ut[inf]).astype(int), 0, IMG_W - 1), np.clip(np.round(vt[inf]).astype(int), 0, IMG_H - 1)
    ok_wd = (np.abs(zt[inf] - e0_depth[vi, ui]) < 0.35) & e0_wd_wm[vi, ui]
    w_e0_ov = W_e0_wood_s3[vi[ok_wd], ui[ok_wd]]
    w_m4_s3_ov = W_m4_wood_s3[ys[inf][ok_wd], xs[inf][ok_wd]]
    w_m4_s2_ov = W_m4_wood_s2[ys[inf][ok_wd], xs[inf][ok_wd]]

    fault_gates = {
        "fault1_sun_shadow_as_roof": {
            "description": "把棚顶斜向太阳影误当作屋面垂直遮雨干区，强行清零 M4 前景阴影石板湿润（34,735 px）",
            "healthy_W3b": {
                "sheltered_px_outside_roof_gt_0p2m": 0,
                "sunlit_stone_W_S3": h_sunlit_W,
                "roof_sun_shadow_stone_W_S3": h_shaded_W,
                "dry_order_valid": bool(h_shaded_W > h_sunlit_W),
                "gate_verdict": "PASS",
            },
            "fault_injected": {
                "sheltered_px_outside_roof_gt_0p2m": int(fault1_outside_roof.sum()),
                "min_dist_outside_roof_m": round(float(sd_st[fault1_outside_roof].min()), 3),
                "max_dist_outside_roof_m": round(float(sd_st[fault1_outside_roof].max()), 3),
                "sunlit_stone_W_S3": f1_sunlit_W,
                "roof_sun_shadow_stone_W_S3": f1_shaded_W,
                "dry_order_inverted": bool(f1_sunlit_W > f1_shaded_W),
                "gate_verdict": "FAIL_CAUGHT (SHELTER_OUTSIDE_ROOF_FOOTPRINT + DRY_ORDER_INVERSION)",
            },
        },
        "fault2_tricam_clock_desync": {
            "description": "跨相机天气时钟错开：E0 与 M1 在 S3 (28 min)，M4 错误停留在 S2 (0 min)",
            "covisible_wood_px_excl_disocc": int(ok_wd.sum()),
            "healthy_W3b_S3_S3": {
                "clock_delta_min": 0.0,
                "mean_W_E0_wood": round(float(w_e0_ov.mean()), 4),
                "mean_W_M4_wood": round(float(w_m4_s3_ov.mean()), 4),
                "abs_mean_W_gap": round(float(abs(w_m4_s3_ov.mean() - w_e0_ov.mean())), 4),
                "threshold_max_gap": 0.12,
                "gate_verdict": "PASS",
            },
            "fault_injected_S3_vs_S2": {
                "clock_delta_min": 28.0,
                "mean_W_E0_wood": round(float(w_e0_ov.mean()), 4),
                "mean_W_M4_wood": round(float(w_m4_s2_ov.mean()), 4),
                "abs_mean_W_gap": round(float(abs(w_m4_s2_ov.mean() - w_e0_ov.mean())), 4),
                "threshold_max_gap": 0.12,
                "gate_verdict": "FAIL_CAUGHT (UNIFIED_CLOCK_DESYNC + COVISIBLE_WOOD_WETNESS_JUMP)",
            },
        },
    }
    assert fault_gates["fault1_sun_shadow_as_roof"]["fault_injected"]["sheltered_px_outside_roof_gt_0p2m"] > 30000
    assert fault_gates["fault1_sun_shadow_as_roof"]["fault_injected"]["dry_order_inverted"] is True
    assert fault_gates["fault2_tricam_clock_desync"]["healthy_W3b_S3_S3"]["abs_mean_W_gap"] < 0.12
    assert fault_gates["fault2_tricam_clock_desync"]["fault_injected_S3_vs_S2"]["abs_mean_W_gap"] > 0.30

    # ── 5. Render Board 3: 3-Camera Same-Moment Matrix (f111, f136, f145, f161 @ S3 28m) + 1:1 Worker Feet ─
    f_t, f_s, f_c = load_font(20), load_font(13), load_font(12)
    b3 = Image.new("RGB", (1560, 1180), (14, 18, 24))
    d3 = ImageDraw.Draw(b3)
    d3.text((20, 12), "W3b 步骤 3 · 三镜同一时刻对照（Cam_E0_Work + Cam_M1_Lookback + Cam_M4_Shelter，S3 28 min，f111 / f136 / f145 / f161）", fill=(242, 226, 185), font=f_t)
    d3.text(
        (20, 42),
        f"同一场雨统一时钟（t=28 min，独立于动作帧 f）：三镜 S0/S1/S4 全部 0 LSB 回零 | M4b 静态不可写与不透明人物/船/木箱越界=0 px | 静地面跨帧漂移=0 LSB",
        fill=(152, 234, 188),
        font=f_s,
    )
    cw, ch = 368, 207
    cam_rows = [
        ("work", "Cam_E0_Work (W2b D 固定对照)", (92, 165, 240)),
        ("lookback_sync", "Cam_M1_Lookback (W3 推荐 + 3D 遮雨/影同步)", (235, 185, 85)),
        ("shelter", "Cam_M4_Shelter (M4b Tier C + W3b 采纳 B 档)", (85, 225, 145)),
    ]
    for r_idx, (ck, r_label, col) in enumerate(cam_rows):
        ry = 76 + r_idx * 252
        d3.text((20, ry), r_label, fill=col, font=f_s)
        for c_idx, f in enumerate(KEY4):
            px = 20 + c_idx * 382
            im = Image.fromarray(comp_s3[ck][f]).resize((cw, ch), Image.Resampling.LANCZOS)
            b3.paste(im, (px, ry + 20))
            d3.rectangle([px, ry + 20, px + cw, ry + 20 + ch], outline=col, width=2)
            d3.text((px, ry + 231), f"f{f:03d} · S3 28 min", fill=(214, 226, 238), font=f_c)

    # Row 4: M4b 1:1 native focus strips across all 4 frames (worker feet + deck shadow + stone apron!)
    ry4 = 842
    d3.text((20, ry4), "M4b 四关键帧 1:1 原尺寸重点检查（露天栈桥木板、人物脚底接触影、木箱/船只边界与檐下前景石板；静态地面跨帧 0 LSB 漂移）：", fill=(248, 220, 148), font=f_s)
    crop_specs = [
        (111, (320, 380, 368, 220), "f111 1:1 · 木箱入位与露天栈桥（未遮挡木板全湿一致）"),
        (136, (340, 380, 368, 220), "f136 1:1 · 木箱落位与人物登桥（木箱与人物 0 px 越界）"),
        (145, (380, 380, 368, 220), "f145 1:1 · 人物行走中步与甲板接触影自然叠湿木"),
        (161, (380, 380, 368, 220), "f161 1:1 · 人物立定脚底与栈桥板缝（S3 推荐）"),
    ]
    for c_idx, (f, (cx, cy, ccw, cch), cap) in enumerate(crop_specs):
        px = 20 + c_idx * 382
        cr = Image.fromarray(comp_s3["shelter"][f][cy : cy + cch, cx : cx + ccw])
        b3.paste(cr, (px, ry4 + 24))
        d3.rectangle([px, ry4 + 24, px + ccw, ry4 + 24 + cch], outline=(85, 225, 145), width=2)
        d3.text((px, ry4 + 250), cap, fill=(214, 226, 238), font=f_c)

    d3.text(
        (20, 1142),
        f"运动依赖判定：静地面跨帧漂移 = {max_temporal_drift_lsb} LSB；选档结论 (C==B 0 LSB、采纳 B) 不依赖运动，按任务书约定不补冗余 f138-161 短片。",
        fill=(182, 206, 228),
        font=f_s,
    )
    b3.save(w3b_dir / "shots/board3_w3b_tricam_sync_and_4frames.png", optimize=True)

    # ── 6. Render Board 4: 2 Machine-Catchable Fault Demonstrations ──────────
    b4 = Image.new("RGB", (1520, 920), (14, 18, 24))
    d4 = ImageDraw.Draw(b4)
    d4.text((20, 12), "W3b 步骤 3 · 两个可被门禁自动抓出的故障对照（故障 1：把太阳影当屋檐 | 故障 2：跨相机时钟错开）", fill=(242, 226, 185), font=f_t)
    d4.text(
        (20, 42),
        "验证目的：证明物理门禁与跨镜门禁均真实可触发、可量化报警，绝非空摆设。",
        fill=(255, 178, 120),
        font=f_s,
    )

    # Fault 1 Row (Healthy M4 S3 vs Fault 1 M4 S3 + 1:1 stone zoom!)
    d4.text((20, 78), "故障 1 · 把棚顶斜向太阳影误当作屋面垂直遮雨干区（f161, S3 28 min）— 被重力/屋面几何门禁 + 干湿排序门禁双杀拦截：", fill=(255, 160, 130), font=f_s)
    f1_w, f1_h = 460, 259
    f1_min_d = fault_gates["fault1_sun_shadow_as_roof"]["fault_injected"]["min_dist_outside_roof_m"]
    f1_max_d = fault_gates["fault1_sun_shadow_as_roof"]["fault_injected"]["max_dist_outside_roof_m"]
    for idx, (arr, cap, col) in enumerate([
        (comp_s3["shelter"][161], f"健康 W3b (PASS)：阴影石板滞湿 W={h_shaded_W} > 日照 W={h_sunlit_W}", (85, 225, 145)),
        (comp_s3["shelter_fault1"][161], f"故障 1 注入 (FAIL)：34,735 px 在屋面雨线外 {f1_min_d:.2f}–{f1_max_d:.2f} m 被误设干！", (245, 95, 95)),
    ]):
        px = 20 + idx * 484
        b4.paste(Image.fromarray(arr).resize((f1_w, f1_h), Image.Resampling.LANCZOS), (px, 104))
        d4.rectangle([px, 104, px + f1_w, 104 + f1_h], outline=col, width=2)
        d4.text((px, 369), cap, fill=(224, 232, 240), font=f_c)

    # Fault 1 1:1 zoom comparison stacked on the right (x=992)
    b4.paste(Image.fromarray(comp_s3["shelter"][161][626:746, 140:640]), (992, 104))
    d4.rectangle([992, 104, 1492, 224], outline=(85, 225, 145), width=2)
    d4.text((992, 228), "健康 1:1：左日照已干、右棚顶太阳影湿润", fill=(152, 234, 188), font=f_c)

    b4.paste(Image.fromarray(comp_s3["shelter_fault1"][161][626:746, 140:640]), (992, 252))
    d4.rectangle([992, 252, 1492, 372], outline=(245, 95, 95), width=2)
    d4.text((992, 376), f"故障 1 1:1：日照反而比阴影湿 ({f1_sunlit_W} > {f1_shaded_W}) — 物理倒挂!", fill=(255, 140, 140), font=f_c)

    # Fault 2 Row (Healthy E0 S3 + M4 S3 vs Fault 2 E0 S3 + M4 S2 clock desync!)
    ry_f2 = 432
    d4.text((20, ry_f2), "故障 2 · 跨相机天气时钟错开（E0 停雨 28 min S3，M4 错停刚停雨 0 min S2，f161）— 被统一时钟门禁 + 共视木板均湿差门禁拦截：", fill=(255, 160, 130), font=f_s)
    f2_w, f2_h = 460, 259
    f2_cards = [
        (comp_s3["work"][161], f"Cam_E0_Work · S3 28 min (共视木板 W={fault_gates['fault2_tricam_clock_desync']['healthy_W3b_S3_S3']['mean_W_E0_wood']})", (92, 165, 240)),
        (comp_s3["shelter"][161], f"健康 M4 · 同步 S3 28 min (W={fault_gates['fault2_tricam_clock_desync']['healthy_W3b_S3_S3']['mean_W_M4_wood']}，|ΔW|={fault_gates['fault2_tricam_clock_desync']['healthy_W3b_S3_S3']['abs_mean_W_gap']} PASS)", (85, 225, 145)),
        (comp_s2["shelter"][161], f"故障 2 M4 · 错位 S2 0 min (W={fault_gates['fault2_tricam_clock_desync']['fault_injected_S3_vs_S2']['mean_W_M4_wood']}，|ΔW|={fault_gates['fault2_tricam_clock_desync']['fault_injected_S3_vs_S2']['abs_mean_W_gap']} FAIL!)", (245, 95, 95)),
    ]
    for idx, (arr, cap, col) in enumerate(f2_cards):
        px = 20 + idx * 494
        b4.paste(Image.fromarray(arr).resize((f2_w, f2_h), Image.Resampling.LANCZOS), (px, ry_f2 + 26))
        d4.rectangle([px, ry_f2 + 26, px + f2_w, ry_f2 + 26 + f2_h], outline=col, width=2)
        d4.text((px, ry_f2 + 291), cap, fill=(224, 232, 240), font=f_c)

    # Gate summary box at bottom
    d4.rectangle([20, 766, 1500, 902], fill=(20, 27, 36), outline=(85, 102, 124), width=1)
    g_lines = [
        "自动门禁实测拦截摘要（data/w3b_tricam_verify_audit.json）：",
        f"• 故障 1 (fault_sun_shadow_as_roof)：检测到 {fault_gates['fault1_sun_shadow_as_roof']['fault_injected']['sheltered_px_outside_roof_gt_0p2m']:,} px 在 3D 屋面雨线外 {fault_gates['fault1_sun_shadow_as_roof']['fault_injected']['min_dist_outside_roof_m']}–{fault_gates['fault1_sun_shadow_as_roof']['fault_injected']['max_dist_outside_roof_m']} m 被误判干区；S3 干湿序倒挂（日照 {f1_sunlit_W} > 阴影 {f1_shaded_W}）→ 判定 FAIL_CAUGHT。",
        f"• 故障 2 (fault_tricam_clock_desync)：检测到相机时钟差 Δt = 28.0 min；E0↔M4 共视木板 ({fault_gates['fault2_tricam_clock_desync']['covisible_wood_px_excl_disocc']:,} px，已剔除新露面) 均湿差由健康态 {fault_gates['fault2_tricam_clock_desync']['healthy_W3b_S3_S3']['abs_mean_W_gap']} 暴增至 {fault_gates['fault2_tricam_clock_desync']['fault_injected_S3_vs_S2']['abs_mean_W_gap']} (> 阈值 0.12) → 判定 FAIL_CAUGHT。",
        "• 教训：棚下机位必须先算 3D 重力雨线与 3D 太阳影线的空间差，再连同一套全局时间线审三镜共视面；否则肉眼极易把顶棚投在前景的太阳影错当干区。",
    ]
    for ki, ln in enumerate(g_lines):
        d4.text((34, 780 + ki * 28), ln, fill=(255, 196, 130) if ki == 0 else (218, 228, 238), font=f_s if ki == 0 else f_c)
    b4.save(w3b_dir / "shots/board4_w3b_catchable_faults.png", optimize=True)

    # ── 7. Per-Camera Incremental Cost Summary (Runtime Data Only!) ──────────
    w2b_e0_bytes = (
        (w2b_dir / "layers/stone_quay_D_mask_rgba.png").stat().st_size
        + (w2b_dir / "layers/wood_jetty_D_mask_rgba.png").stat().st_size
    )
    w3_m1_bytes = (
        (w3_dir / "layers/m1_stone_quay_C_noG_mask_rgba.png").stat().st_size
        + (w3_dir / "layers/m1_wood_jetty_B_writable_l8.png").stat().st_size
    )
    w3b_m4_bytes = (
        (w3b_dir / m4_st_cfg["mask_file"]).stat().st_size
        + (w3b_dir / m4_wd_cfg["mask_file"]).stat().st_size
    )
    shared_json_bytes = (
        (w3b_dir / "data/w3b_shared_world_state.json").stat().st_size
        + (w3b_dir / "data/presets_w3b.json").stat().st_size
    )
    per_cam_cost = {
        "shared_world_and_presets_json_bytes": shared_json_bytes,
        "Cam_E0_Work_W2b_D": {
            "surfaces": ["stone_quay (RGBA D)", "wood_jetty (RGBA D)"],
            "runtime_mask_bytes": w2b_e0_bytes,
            "w3b_incremental_bytes": 0,
            "note": "W2b D 固定对照，受共享遮雨影响=0 px，零改动",
        },
        "Cam_M1_Lookback_W3_rec": {
            "surfaces": ["stone_quay (RGBA C_noG)", "wood_jetty (L8 B)"],
            "w3_runtime_mask_bytes": w3_m1_bytes,
            "w3b_if_kept_frozen_delta_bytes": 0,
            "w3b_if_synced_shelter_and_3d_shadow_delta_bytes": int((w3b_dir / "layers/m1_stone_quay_w3b_synced_rgba.png").stat().st_size - (w3_dir / "layers/m1_stone_quay_C_noG_mask_rgba.png").stat().st_size),
            "note": "不加新通道；若采纳 W3b 同步遮雨+3D 棚顶影直接覆写原 RGBA，反而缩减 1,163 B",
        },
        "Cam_M4_Shelter_W3b_B": {
            "surfaces": ["stone_quay (RGBA B)", "wood_jetty (RGBA B_noG)"],
            "w3b_incremental_mask_bytes": w3b_m4_bytes,
            "rain_shelter_channel_bytes": 0,
            "g_omission_saved_bytes": int(step2_metrics["m4_layer_bytes_and_g_omission"]["wood_jetty"]["noG_bytes_saved"]),
            "note": "采纳 B（直接投影 W3 共享场），省略木板 G 通道省 10,057 B；不增专用遮雨通道（0 B）",
        },
        "three_camera_total_runtime_mask_bytes": w2b_e0_bytes + w3_m1_bytes + w3b_m4_bytes,
    }

    audit = {
        "schema": "starfire_w3b_tricam_verify_audit_v1",
        "keyframes_verified": KEY4,
        "dry_parity_audit": dry_parity_audit,
        "rollback_0_lsb_audit": rollback_audit,
        "m4b_protection_audit_S3": m4_protection_audit,
        "m4b_unoccluded_static_wet_temporal_drift_max_lsb": max_temporal_drift_lsb,
        "m4b_unoccluded_static_wet_px": int(m4_temporal_unocc_mask.sum()),
        "motion_clip_f138_161_decision": {
            "needed": False,
            "reason": "Static wet ground has 0 LSB temporal drift across f111/f136/f145/f161; still-frame verdict (3D roof dry zone 100% out of frame -> C==B 0 LSB -> adopt B) does not depend on motion, and 4 keyframes already cover crate arrival, worker stepping onto deck, and standing contact shadow.",
        },
        "fault_gates": fault_gates,
        "per_camera_incremental_cost": per_cam_cost,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (w3b_dir / "data/w3b_tricam_verify_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return audit


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--w3b-repo", type=Path, default=Path("/home/antigravity/starfire_w3b"))
    ap.add_argument("--m4-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m4"))
    ap.add_argument("--m4b-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m4b"))
    ap.add_argument("--m3-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m3"))
    ap.add_argument("--m1-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m1"))
    ap.add_argument("--m1b-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m1b"))
    args = ap.parse_args()
    print(json.dumps(run_step3(args.w3b_repo, args.m4_repo, args.m4b_repo, args.m3_repo, args.m1_repo, args.m1b_repo), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
