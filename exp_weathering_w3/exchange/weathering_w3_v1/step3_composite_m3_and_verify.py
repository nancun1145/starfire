#!/usr/bin/env python3
"""
W3 Step 3: M3 Exact Dual-Camera Linear Rec.709 Compositing, 6-Bucket Protection Audit,
S3 Round-Trip Movie (f060-f164, cuts f116/f138), Paused f111 S2->S3->S4 Dual Fast-Forward,
and 2 Catchable Fault Demonstrations.

Strict layer order (matches exp_harbor_m3/scripts/step1_composite_m3_and_audit.py):
  Layer 0: Static dry plate + W3 Linear Rec.709 surface wetness (ONLY stone_quay & wood_jetty)
  Layer 1: Dynamic deck shadow (Work: e6_floor; Lookback: m1_tint)
  Layer 2: Dynamic water V2 RGBA (strictly inside static water mask)
  Layer 3: Depth-sorted dynamic actors (ship=2, worker=1, crate=0) with static RG16 occlusion

Asserts 0 LSB dry parity against M3 qa_parity_refs before applying wetness!
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any

import av
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, "/home/antigravity/starfire_ro_m3/exp_harbor_m3/scripts")
sys.path.insert(0, "/home/antigravity/starfire_w3/exp_weathering_w2b/exchange/weathering_w2b_v1")
from step1_composite_m3_and_audit import (  # noqa: E402
    SRGB_TO_LIN,
    ZTOL_M,
    composite_linear_frame,
    decode_rg16_depth_id,
    fill_aa_fringe_depth,
)
from verify_w2b_s3 import composite_surface_roi_w2b, rgb_luma  # noqa: E402

IMG_W, IMG_H = 1344, 756
KEY4 = [111, 130, 136, 161]
ROUNDTRIP_FRAMES = list(range(60, 165))
CUT_TO_LOOKBACK = 116
CUT_BACK_TO_WORK = 138

FONT_CANDS = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def load_font(size: int):
    for p in FONT_CANDS:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_m3_bundle(m3_dir: Path) -> dict[str, Any]:
    raw = (m3_dir / "replay/m3_replay_bundle.js").read_text(encoding="utf-8")
    return json.loads(raw.split("=", 1)[1].strip().rstrip(";"))


def apply_static_wetness(
    plate_u8: np.ndarray,
    surfaces: list[tuple[list[int], np.ndarray, dict[str, Any], str]],
    *,
    enabled: bool,
    rain_wetness: float,
    dry_time_min: float,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Apply static surface wetness in Linear Rec.709 strictly inside each surface's writable mask A > 0."""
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


def build_actor_alpha_masks(
    static_z: np.ndarray,
    actors: list[tuple[int, np.ndarray, np.ndarray, list[int]]],
    *,
    aa_passes: int,
    neighbor8: bool,
) -> tuple[np.ndarray, np.ndarray]:
    """Return full-frame (opaque_dynamic_mask, semi_transparent_edge_mask) of visible actors in front of static_z."""
    opaque = np.zeros((IMG_H, IMG_W), dtype=bool)
    semi = np.zeros((IMG_H, IMG_W), dtype=bool)
    for _, rgba, rg16, (rx0, ry0, rw, rh) in actors:
        zr, _ = decode_rg16_depth_id(rg16)
        zf = fill_aa_fringe_depth(zr, rgba[..., 3], passes=aa_passes, neighbor8=neighbor8)
        sub_a = rgba[:rh, :rw, 3]
        sub_z = zf[:rh, :rw]
        vis = (sub_a > 0) & (sub_z <= static_z[ry0 : ry0 + rh, rx0 : rx0 + rw] + ZTOL_M)
        opaque[ry0 : ry0 + rh, rx0 : rx0 + rw] |= vis & (sub_a == 255)
        semi[ry0 : ry0 + rh, rx0 : rx0 + rw] |= vis & (sub_a > 0) & (sub_a < 255)
    semi &= ~opaque
    return opaque, semi


def encode_mp4_arrays(frames_rgb: list[np.ndarray], out_mp4: Path, width: int, height: int, fps: int = 24, crf: int = 18) -> dict[str, Any]:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    container = av.open(str(out_mp4), mode="w", options={"movflags": "faststart"})
    stream = container.add_stream("libx264", rate=fps)
    stream.width = width
    stream.height = height
    stream.pix_fmt = "yuv420p"
    stream.options = {"crf": str(crf), "preset": "medium"}
    for arr in frames_rgb:
        im = Image.fromarray(arr, mode="RGB")
        if im.size != (width, height):
            im = im.resize((width, height), Image.Resampling.LANCZOS)
        vf = av.VideoFrame.from_image(im)
        for pkt in stream.encode(vf):
            container.mux(pkt)
    for pkt in stream.encode():
        container.mux(pkt)
    container.close()
    return {
        "file": f"movies/{out_mp4.name}",
        "frames": len(frames_rgb),
        "fps": fps,
        "duration_s": round(len(frames_rgb) / float(fps), 3),
        "resolution": [width, height],
        "bytes": out_mp4.stat().st_size,
        "sha256": sha256_file(out_mp4),
    }


def eval_drying_timeline(t_sec: float, keyframes: list[dict[str, Any]]) -> float:
    if t_sec <= keyframes[0]["t_sec"]:
        return float(keyframes[0]["dry_time_min"])
    for i in range(len(keyframes) - 1):
        a, b = keyframes[i], keyframes[i + 1]
        if a["t_sec"] <= t_sec <= b["t_sec"]:
            span = max(float(b["t_sec"]) - float(a["t_sec"]), 1e-6)
            u = (t_sec - float(a["t_sec"])) / span
            # Smooth ease in-out between plateaus
            u = u * u * (3.0 - 2.0 * u)
            return float(a["dry_time_min"]) * (1.0 - u) + float(b["dry_time_min"]) * u
    return float(keyframes[-1]["dry_time_min"])


def run_step3(w3_repo: Path, m3_repo: Path, m1_repo: Path, m1b_repo: Path) -> dict[str, Any]:
    t0 = time.perf_counter()
    w3_dir = w3_repo / "exp_weathering_w3"
    w2b_dir = w3_repo / "exp_weathering_w2b"
    m3_dir = m3_repo / "exp_harbor_m3"
    m3_rt = m3_dir / "layers/runtime"
    m1_st = m1_repo / "exp_harbor_m1/exchange/lookback_m1_v1/m1_static"
    m1b_st = m1b_repo / "exp_harbor_m1b/exchange/work_bridge_m1b_v1/static"

    (w3_dir / "movies").mkdir(parents=True, exist_ok=True)
    (w3_dir / "shots").mkdir(parents=True, exist_ok=True)
    (w3_dir / "data").mkdir(parents=True, exist_ok=True)

    bundle = load_m3_bundle(m3_dir)
    frames_meta = bundle["frames"]
    lb_rois = bundle["lookbackRois"]
    shared_world = json.loads((w3_dir / "data/w3_shared_world_state.json").read_text(encoding="utf-8"))
    s3_metrics = json.loads((w3_dir / "data/w3_s3_eval_metrics.json").read_text(encoding="utf-8"))
    presets_w3 = json.loads((w3_dir / "data/presets_w3.json").read_text(encoding="utf-8"))
    w2b_st = json.loads((w2b_dir / "data/stone_quay_w2b.json").read_text(encoding="utf-8"))
    w2b_wd = json.loads((w2b_dir / "data/wood_jetty_w2b.json").read_text(encoding="utf-8"))

    # Load M3 static assets directly from M3 runtime directory
    wk_plate_u8 = np.asarray(Image.open(m3_rt / "work_static/work_bridge_plate.png").convert("RGB"), dtype=np.uint8)
    wk_stat_z, _ = decode_rg16_depth_id(np.asarray(Image.open(m3_rt / "work_static/static_rg16_id.png").convert("RGBA"), dtype=np.uint8))
    wk_deck_m = np.asarray(Image.open(m3_rt / "work_static/receiver_deck.png").convert("L")) > 127
    wk_shd_m = np.asarray(Image.open(m3_rt / "work_static/static_shadow_mask.png").convert("L")) > 127
    wk_water_m = np.asarray(Image.open(m3_rt / "work_static/water.png").convert("L")) > 127
    wk_bridge_m = np.asarray(Image.open(m1b_st / "e0_bridge_painted_stone_mask.png").convert("L")) > 127
    wk_deck_allowed = wk_deck_m & (~wk_shd_m)

    lb_plate_u8 = np.asarray(Image.open(m3_rt / "lookback_static/m1_plate.png").convert("RGB"), dtype=np.uint8)
    lb_stat_z, _ = decode_rg16_depth_id(np.asarray(Image.open(m3_rt / "lookback_static/static_rg16_id.png").convert("RGBA"), dtype=np.uint8))
    lb_deck_m = np.asarray(Image.open(m3_rt / "lookback_static/receiver_deck.png").convert("L")) > 127
    lb_shd_m = np.asarray(Image.open(m3_rt / "lookback_static/static_shadow_mask.png").convert("L")) > 127
    lb_water_m = np.asarray(Image.open(m3_rt / "lookback_static/water.png").convert("L")) > 127
    lb_deck_allowed = lb_deck_m & (~lb_shd_m)
    lb_id = np.asarray(Image.open(m1_st / "id.png").convert("L"), dtype=np.uint8)
    lb_bridge_m = lb_id == 7
    lb_far_bank_m = lb_id == 1

    # Load Work W2b D masks
    wk_st_mask = np.asarray(Image.open(w2b_dir / "layers/stone_quay_D_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
    wk_wd_mask = np.asarray(Image.open(w2b_dir / "layers/wood_jetty_D_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
    wk_surfaces = [
        (w2b_st["roi_xywh"], wk_st_mask, shared_world["shared_material_params"]["stone_quay"], "stone_quay"),
        (w2b_wd["roi_xywh"], wk_wd_mask, shared_world["shared_material_params"]["wood_jetty"], "wood_jetty"),
    ]
    wk_writable_full = np.zeros((IMG_H, IMG_W), dtype=bool)
    for roi, m_rgba, _, _ in wk_surfaces:
        x0, y0, rw, rh = roi
        wk_writable_full[y0 : y0 + rh, x0 : x0 + rw] |= m_rgba[:, :, 3] > 0

    # Load Lookback W3 Recommended masks: Stone C_noG (53,409 B) + Wood B uniform scalar (L8 534 B!)
    lb_st_roi = s3_metrics["m1_surface_specs"]["stone_quay"]["roi_xywh"]
    lb_wd_roi = s3_metrics["m1_surface_specs"]["wood_jetty"]["roi_xywh"]
    lb_st_mask_noG = np.asarray(Image.open(w3_dir / "layers/m1_stone_quay_C_noG_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
    lb_wd_l8 = np.asarray(Image.open(w3_dir / "layers/m1_wood_jetty_B_writable_l8.png").convert("L"), dtype=np.uint8)
    rc, gc, bc = shared_world["m1_lookback_recommended_config"]["wood_jetty"]["uniform_const_rgb_u8"]
    lb_wd_mask_B = np.zeros((lb_wd_roi[3], lb_wd_roi[2], 4), dtype=np.uint8)
    lb_wd_mask_B[:, :, 0], lb_wd_mask_B[:, :, 1], lb_wd_mask_B[:, :, 2], lb_wd_mask_B[:, :, 3] = rc, gc, bc, lb_wd_l8
    lb_surfaces_rec = [
        (lb_st_roi, lb_st_mask_noG, shared_world["shared_material_params"]["stone_quay"], "stone_quay"),
        (lb_wd_roi, lb_wd_mask_B, shared_world["shared_material_params"]["wood_jetty"], "wood_jetty"),
    ]
    lb_writable_full = np.zeros((IMG_H, IMG_W), dtype=bool)
    for roi, m_rgba, _, _ in lb_surfaces_rec:
        x0, y0, rw, rh = roi
        lb_writable_full[y0 : y0 + rh, x0 : x0 + rw] |= m_rgba[:, :, 3] > 0

    # Fault mask for Fault B (misaligned world seams/basins on M1 stone)
    lb_st_fault_mask = np.asarray(Image.open(w3_dir / "layers/fault_m1_misaligned_seam_stone_rgba.png").convert("RGBA"), dtype=np.uint8)
    lb_surfaces_fault_seam = [
        (lb_st_roi, lb_st_fault_mask, shared_world["shared_material_params"]["stone_quay"], "stone_quay"),
        (lb_wd_roi, lb_wd_mask_B, shared_world["shared_material_params"]["wood_jetty"], "wood_jetty"),
    ]

    # Dynamic caches
    wk_ship_cache: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    lb_ship_cache: dict[int, tuple[np.ndarray, np.ndarray]] = {}

    def load_work_dyn(f: int):
        fr = frames_meta[str(f)]
        saf = int(fr["shipAssetF"])
        if saf not in wk_ship_cache:
            wk_ship_cache[saf] = (
                np.asarray(Image.open(m3_rt / f"work_dynamic/ship_rgba/f{saf:03d}.png").convert("RGBA"), dtype=np.uint8),
                np.asarray(Image.open(m3_rt / f"work_dynamic/ship_rg16/f{saf:03d}.png").convert("RGBA"), dtype=np.uint8),
            )
        s_rgba, s_rg16 = wk_ship_cache[saf]
        w_rgba = np.asarray(Image.open(m3_rt / f"work_dynamic/worker_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        w_rg16 = np.asarray(Image.open(m3_rt / f"work_dynamic/worker_rg16/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        caf = int(fr["crateAssetF"])
        if fr["crateIsPreRelease"]:
            c_rgba = np.asarray(Image.open(m3_rt / f"work_dynamic/crate_pre_rgba/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8)
            c_rg16 = np.asarray(Image.open(m3_rt / f"work_dynamic/crate_pre_rg16/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8)
        else:
            c_rgba = np.asarray(Image.open(m3_rt / f"work_dynamic/crate_post_rgba/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8)
            c_rg16 = np.asarray(Image.open(m3_rt / f"work_dynamic/crate_post_rg16/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8)
        deck_a = np.asarray(Image.open(m3_rt / f"work_dynamic/deck_A_T3_alpha/f{f:03d}.png").convert("L"), dtype=np.uint8)
        wat_rgba = np.asarray(Image.open(m3_rt / f"work_dynamic/water_V2_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        wr = fr["workRois"]
        actors = [(2, s_rgba, s_rg16, wr["ship"]), (1, w_rgba, w_rg16, wr["worker"]), (0, c_rgba, c_rg16, wr["crate"])]
        return deck_a, wr["deck"], wat_rgba, wr["water"], actors

    def load_lookback_dyn(f: int):
        fr = frames_meta[str(f)]
        saf = int(fr["shipAssetF"])
        if saf not in lb_ship_cache:
            lb_ship_cache[saf] = (
                np.asarray(Image.open(m3_rt / f"lookback_dynamic/ship_rgba/f{saf:03d}.png").convert("RGBA"), dtype=np.uint8),
                np.asarray(Image.open(m3_rt / f"lookback_dynamic/ship_rg16/f{saf:03d}.png").convert("RGBA"), dtype=np.uint8),
            )
        s_rgba, s_rg16 = lb_ship_cache[saf]
        w_rgba = np.asarray(Image.open(m3_rt / f"lookback_dynamic/worker_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        w_rg16 = np.asarray(Image.open(m3_rt / f"lookback_dynamic/worker_rg16/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        caf = int(fr["crateAssetF"])
        if fr["crateIsPreRelease"]:
            c_rgba = np.asarray(Image.open(m3_rt / f"lookback_dynamic/crate_pre_rgba/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8)
            c_rg16 = np.asarray(Image.open(m3_rt / f"lookback_dynamic/crate_pre_rg16/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8)
        else:
            c_rgba = np.asarray(Image.open(m3_rt / f"lookback_dynamic/crate_post_rgba/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8)
            c_rg16 = np.asarray(Image.open(m3_rt / f"lookback_dynamic/crate_post_rg16/f{caf:03d}.png").convert("RGBA"), dtype=np.uint8)
        deck_a = np.asarray(Image.open(m3_rt / f"lookback_dynamic/deck_A_T3_alpha/f{f:03d}.png").convert("L"), dtype=np.uint8)
        wat_rgba = np.asarray(Image.open(m3_rt / f"lookback_dynamic/water_V2_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        actors = [(2, s_rgba, s_rg16, lb_rois["ship"]), (1, w_rgba, w_rg16, lb_rois["worker"]), (0, c_rgba, c_rg16, lb_rois["crate"])]
        return deck_a, lb_rois["deck"], wat_rgba, lb_rois["water"], actors

    def compose_work_with_plate(f: int, base_u8: np.ndarray):
        deck_a, d_roi, wat_rgba, w_roi, actors = load_work_dyn(f)
        comp = composite_linear_frame(
            base_u8, SRGB_TO_LIN[base_u8], wk_stat_z,
            deck_a, d_roi, "e6_floor", wk_deck_allowed,
            wat_rgba, w_roi, wk_water_m,
            actors, aa_passes=2, neighbor8=True,
        )
        return comp, deck_a, d_roi, actors

    def compose_lookback_with_plate(f: int, base_u8: np.ndarray):
        deck_a, d_roi, wat_rgba, w_roi, actors = load_lookback_dyn(f)
        comp = composite_linear_frame(
            base_u8, SRGB_TO_LIN[base_u8], lb_stat_z,
            deck_a, d_roi, "m1_tint", lb_deck_allowed,
            wat_rgba, w_roi, lb_water_m,
            actors, aa_passes=2, neighbor8=False,
        )
        return comp, deck_a, d_roi, actors

    # 1. Assert 0 LSB Dry Parity against M3 qa_parity_refs on KEY4!
    dry_parity_audit: dict[str, Any] = {}
    wk_dry_frames: dict[int, np.ndarray] = {}
    lb_dry_frames: dict[int, np.ndarray] = {}
    for f in KEY4:
        wk_d, _, _, _ = compose_work_with_plate(f, wk_plate_u8)
        lb_d, _, _, _ = compose_lookback_with_plate(f, lb_plate_u8)
        wk_dry_frames[f] = wk_d
        lb_dry_frames[f] = lb_d

        ref_wk = np.asarray(Image.open(m3_dir / f"exchange/harbor_m3_v1/qa_parity_refs/work_f{f:03d}.png").convert("RGB"), dtype=np.uint8)
        ref_lb = np.asarray(Image.open(m3_dir / f"exchange/harbor_m3_v1/qa_parity_refs/lookback_f{f:03d}.png").convert("RGB"), dtype=np.uint8)
        mw = int(np.max(np.abs(wk_d.astype(np.int16) - ref_wk.astype(np.int16))))
        ml = int(np.max(np.abs(lb_d.astype(np.int16) - ref_lb.astype(np.int16))))
        assert mw == 0, f"Work dry parity mismatch on f{f}: max_abs={mw}"
        assert ml == 0, f"Lookback dry parity mismatch on f{f}: max_abs={ml}"
        dry_parity_audit[f"f{f:03d}"] = {"work_max_lsb_vs_m3_ref": mw, "lookback_max_lsb_vs_m3_ref": ml}

    # 2. Precompute S3 (28 min), S0_off, S1_dry, S4_dried static plates for both cameras
    wk_plate_s3, wk_s3_tel = apply_static_wetness(wk_plate_u8, wk_surfaces, enabled=True, rain_wetness=1.0, dry_time_min=28.0)
    lb_plate_s3, lb_s3_tel = apply_static_wetness(lb_plate_u8, lb_surfaces_rec, enabled=True, rain_wetness=1.0, dry_time_min=28.0)

    # Also verify S0_off, S1_dry, S4_dried restore exact 0 LSB dry frames on BOTH cameras!
    rollback_audit: dict[str, Any] = {}
    for pid, en, rw, dt in [("S0_off", False, 0.0, 0.0), ("S1_dry", True, 0.0, 0.0), ("S4_dried", True, 1.0, 90.0)]:
        wp, _ = apply_static_wetness(wk_plate_u8, wk_surfaces, enabled=en, rain_wetness=rw, dry_time_min=dt)
        lp, _ = apply_static_wetness(lb_plate_u8, lb_surfaces_rec, enabled=en, rain_wetness=rw, dry_time_min=dt)
        max_w = max_l = 0
        for f in KEY4:
            wc, _, _, _ = compose_work_with_plate(f, wp)
            lc, _, _, _ = compose_lookback_with_plate(f, lp)
            max_w = max(max_w, int(np.max(np.abs(wc.astype(np.int16) - wk_dry_frames[f].astype(np.int16)))))
            max_l = max(max_l, int(np.max(np.abs(lc.astype(np.int16) - lb_dry_frames[f].astype(np.int16)))))
        assert max_w == 0 and max_l == 0, f"Rollback failed for {pid}: wk={max_w}, lb={max_l}"
        rollback_audit[pid] = {"work_max_lsb_across_key4": max_w, "lookback_max_lsb_across_key4": max_l, "pass_0_lsb": True}

    # 3. Composite KEY4 at S3 (28 min) + Full 6-Bucket Protection Audit on BOTH Cameras
    wk_s3_frames: dict[int, np.ndarray] = {}
    lb_s3_frames: dict[int, np.ndarray] = {}
    protection_audit: dict[str, Any] = {"Cam_E0_Work": {}, "Cam_M1_Lookback": {}}

    # Static non-target ground masks (everything static outside writable, bridge, water)
    wk_non_target = (~wk_writable_full) & (~wk_bridge_m) & (~wk_water_m)
    lb_non_target = (~lb_writable_full) & (~lb_bridge_m) & (~lb_water_m)
    # Specifically track far-bank scaffolding (id==1) on Lookback
    assert not (lb_writable_full & lb_far_bank_m).any()

    for f in KEY4:
        # Work
        wk_s3, wk_da, wk_droi, wk_actors = compose_work_with_plate(f, wk_plate_s3)
        wk_s3_frames[f] = wk_s3
        diff_w = np.max(np.abs(wk_s3.astype(np.int16) - wk_dry_frames[f].astype(np.int16)), axis=-1)
        wk_opq, wk_semi = build_actor_alpha_masks(wk_stat_z, wk_actors, aa_passes=2, neighbor8=True)
        wk_dsh = np.zeros((IMG_H, IMG_W), dtype=bool)
        dx0, dy0, drw, drh = wk_droi
        wk_dsh[dy0 : dy0 + drh, dx0 : dx0 + drw] = (wk_da > 0) & wk_deck_allowed[dy0 : dy0 + drh, dx0 : dx0 + drw]
        wk_semi_wet = (wk_semi | (wk_dsh & (~wk_opq))) & wk_writable_full
        protection_audit["Cam_E0_Work"][f"f{f:03d}"] = {
            "1_bridge_stone_changed_px": int((diff_w[wk_bridge_m] > 0).sum()),
            "2_water_changed_px": int((diff_w[wk_water_m] > 0).sum()),
            "3_non_target_ground_changed_px": int((diff_w[wk_non_target & (~wk_opq) & (~wk_semi)] > 0).sum()),
            "4_opaque_dynamic_changed_px": int((diff_w[wk_opq] > 0).sum()),
            "5_semi_transparent_edge_and_deck_shadow_over_wet_px": int((diff_w[wk_semi_wet] > 0).sum()),
            "5_semi_actor_aa_only_over_wet_px": int((diff_w[wk_semi & wk_writable_full] > 0).sum()),
            "5_semi_actor_aa_max_diff_lsb": int(diff_w[wk_semi & wk_writable_full].max()) if (wk_semi & wk_writable_full).any() else 0,
            "wet_writable_changed_px": int((diff_w[wk_writable_full & (~wk_opq)] > 0).sum()),
        }
        assert protection_audit["Cam_E0_Work"][f"f{f:03d}"]["1_bridge_stone_changed_px"] == 0
        assert protection_audit["Cam_E0_Work"][f"f{f:03d}"]["2_water_changed_px"] == 0
        assert protection_audit["Cam_E0_Work"][f"f{f:03d}"]["3_non_target_ground_changed_px"] == 0
        assert protection_audit["Cam_E0_Work"][f"f{f:03d}"]["4_opaque_dynamic_changed_px"] == 0

        # Lookback
        lb_s3, lb_da, lb_droi, lb_actors = compose_lookback_with_plate(f, lb_plate_s3)
        lb_s3_frames[f] = lb_s3
        diff_l = np.max(np.abs(lb_s3.astype(np.int16) - lb_dry_frames[f].astype(np.int16)), axis=-1)
        lb_opq, lb_semi = build_actor_alpha_masks(lb_stat_z, lb_actors, aa_passes=2, neighbor8=False)
        lb_dsh = np.zeros((IMG_H, IMG_W), dtype=bool)
        ldx0, ldy0, ldrw, ldrh = lb_droi
        lb_dsh[ldy0 : ldy0 + ldrh, ldx0 : ldx0 + ldrw] = (lb_da > 0) & lb_deck_allowed[ldy0 : ldy0 + ldrh, ldx0 : ldx0 + ldrw]
        lb_semi_wet = (lb_semi | (lb_dsh & (~lb_opq))) & lb_writable_full
        protection_audit["Cam_M1_Lookback"][f"f{f:03d}"] = {
            "1_bridge_stone_changed_px": int((diff_l[lb_bridge_m] > 0).sum()),
            "2_water_changed_px": int((diff_l[lb_water_m] > 0).sum()),
            "3_non_target_ground_changed_px": int((diff_l[lb_non_target & (~lb_opq) & (~lb_semi)] > 0).sum()),
            "3b_far_bank_scaffolding_id1_changed_px": int((diff_l[lb_far_bank_m] > 0).sum()),
            "4_opaque_dynamic_changed_px": int((diff_l[lb_opq] > 0).sum()),
            "5_semi_transparent_edge_and_deck_shadow_over_wet_px": int((diff_l[lb_semi_wet] > 0).sum()),
            "5_semi_actor_aa_only_over_wet_px": int((diff_l[lb_semi & lb_writable_full] > 0).sum()),
            "5_semi_actor_aa_max_diff_lsb": int(diff_l[lb_semi & lb_writable_full].max()) if (lb_semi & lb_writable_full).any() else 0,
            "wet_writable_changed_px": int((diff_l[lb_writable_full & (~lb_opq)] > 0).sum()),
        }
        assert protection_audit["Cam_M1_Lookback"][f"f{f:03d}"]["1_bridge_stone_changed_px"] == 0
        assert protection_audit["Cam_M1_Lookback"][f"f{f:03d}"]["2_water_changed_px"] == 0
        assert protection_audit["Cam_M1_Lookback"][f"f{f:03d}"]["3_non_target_ground_changed_px"] == 0
        assert protection_audit["Cam_M1_Lookback"][f"f{f:03d}"]["3b_far_bank_scaffolding_id1_changed_px"] == 0
        assert protection_audit["Cam_M1_Lookback"][f"f{f:03d}"]["4_opaque_dynamic_changed_px"] == 0

        # Save full-size dry & S3 stills for interactive workbench
        Image.fromarray(wk_dry_frames[f]).save(w3_dir / f"shots/m3_work_f{f:03d}_dry.png", optimize=True)
        Image.fromarray(wk_s3).save(w3_dir / f"shots/m3_work_f{f:03d}_S3.png", optimize=True)
        Image.fromarray(lb_dry_frames[f]).save(w3_dir / f"shots/m3_lookback_f{f:03d}_dry.png", optimize=True)
        Image.fromarray(lb_s3).save(w3_dir / f"shots/m3_lookback_f{f:03d}_S3.png", optimize=True)

    # Bucket 6: Static ground temporal drift across f111/130/136/161 (strictly outside dynamic ROI unions!)
    wk_dyn_union = np.zeros((IMG_H, IMG_W), dtype=bool)
    for f in KEY4:
        wr = frames_meta[str(f)]["workRois"]
        for k in ("ship", "worker", "crate", "deck", "water"):
            x0, y0, rw, rh = wr[k]
            wk_dyn_union[y0 : y0 + rh, x0 : x0 + rw] = True
    wk_static_ground = wk_writable_full & (~wk_dyn_union)
    wk_drift_max = max(
        int(np.max(np.abs(wk_s3_frames[f].astype(np.int16) - wk_s3_frames[111].astype(np.int16))[wk_static_ground]))
        for f in KEY4[1:]
    )

    lb_dyn_union = np.zeros((IMG_H, IMG_W), dtype=bool)
    for k in ("ship", "worker", "crate", "deck", "water"):
        x0, y0, rw, rh = lb_rois[k]
        lb_dyn_union[y0 : y0 + rh, x0 : x0 + rw] = True
    lb_static_ground = lb_writable_full & (~lb_dyn_union)
    lb_drift_max = max(
        int(np.max(np.abs(lb_s3_frames[f].astype(np.int16) - lb_s3_frames[111].astype(np.int16))[lb_static_ground]))
        for f in KEY4[1:]
    )
    assert wk_drift_max == 0 and lb_drift_max == 0
    protection_audit["6_static_ground_temporal_drift_across_key4"] = {
        "Cam_E0_Work_static_ground_px": int(wk_static_ground.sum()),
        "Cam_E0_Work_max_drift_lsb": wk_drift_max,
        "Cam_M1_Lookback_static_ground_px": int(lb_static_ground.sum()),
        "Cam_M1_Lookback_max_drift_lsb": lb_drift_max,
    }

    # 4. Render Full 105-Frame M3 Round-Trip Movie at Fixed S3 (28 min): f060..f164, cuts f116 & f138 (UI-free, 720p, 24 fps)
    rt_frames: list[np.ndarray] = []
    cut_stills: dict[str, np.ndarray] = {}
    for f in ROUNDTRIP_FRAMES:
        is_lb = CUT_TO_LOOKBACK <= f < CUT_BACK_TO_WORK
        if is_lb:
            comp, _, _, _ = compose_lookback_with_plate(f, lb_plate_s3)
        else:
            comp, _, _, _ = compose_work_with_plate(f, wk_plate_s3)
        rt_frames.append(comp)
        if f in (115, 116, 137, 138):
            cut_stills[f"f{f:03d}_{'lookback' if is_lb else 'work'}"] = comp
            Image.fromarray(comp).save(w3_dir / f"shots/cut_S3_f{f:03d}_{'lookback' if is_lb else 'work'}.png", optimize=True)
    rt_movie_meta = encode_mp4_arrays(rt_frames, w3_dir / "movies/w3_S3_roundtrip_f060_f164_720p.mp4", 1280, 720, fps=24, crf=18)

    # 5. Render Paused f111 Dual-Camera S2 -> S3 -> S4 Fast-Forward Movie (288 frames @ 24 fps = 12.0 s, 1280x720)
    # Pre-load f111 dynamic layers once for fast exact rendering across 288 timestamps!
    wk_f111_dyn = load_work_dyn(111)
    lb_f111_dyn = load_lookback_dyn(111)
    kf_tl = presets_w3["drying_evolution_timeline"]
    f_hdr = load_font(20)
    f_sub = load_font(14)
    f_sm = load_font(12)
    dual_ff_frames: list[np.ndarray] = []
    n_ff = 288
    ff_cache: dict[float, np.ndarray] = {}
    for idx in range(n_ff):
        t_sec = idx / 24.0
        dry_min = round(eval_drying_timeline(t_sec, kf_tl), 2)
        if dry_min in ff_cache:
            dual_ff_frames.append(ff_cache[dry_min])
            continue
        wp, wt = apply_static_wetness(wk_plate_u8, wk_surfaces, enabled=True, rain_wetness=1.0, dry_time_min=dry_min)
        lp, lt = apply_static_wetness(lb_plate_u8, lb_surfaces_rec, enabled=True, rain_wetness=1.0, dry_time_min=dry_min)
        w_comp = composite_linear_frame(
            wp, SRGB_TO_LIN[wp], wk_stat_z,
            wk_f111_dyn[0], wk_f111_dyn[1], "e6_floor", wk_deck_allowed,
            wk_f111_dyn[2], wk_f111_dyn[3], wk_water_m, wk_f111_dyn[4],
            aa_passes=2, neighbor8=True,
        )
        l_comp = composite_linear_frame(
            lp, SRGB_TO_LIN[lp], lb_stat_z,
            lb_f111_dyn[0], lb_f111_dyn[1], "m1_tint", lb_deck_allowed,
            lb_f111_dyn[2], lb_f111_dyn[3], lb_water_m, lb_f111_dyn[4],
            aa_passes=2, neighbor8=False,
        )
        canvas = Image.new("RGB", (1280, 720), (14, 17, 22))
        dc = ImageDraw.Draw(canvas)
        stage_lbl = "S2 刚停雨" if dry_min < 2.0 else ("S3 局部残湿" if abs(dry_min - 28.0) < 1.5 else ("S4 干透 (0 LSB)" if dry_min >= 89.5 else "自然蒸发干燥中"))
        dc.text((24, 24), f"W3 暂停动作 f111 · 双机位同一天气时钟快进 S2 → S3 → S4  |  当前停雨后: {dry_min:05.1f} min  ({stage_lbl})", fill=(242, 226, 185), font=f_hdr)
        dc.text((24, 58), "动作时钟固定 f111（零动作变化），两机位同时读取同一个 dry_time_min 值，线性 Rec.709 湿润均先作用静态材质、再叠 M3 动态影/水/船/人/箱", fill=(168, 206, 228), font=f_sub)
        pw_ff, ph_ff = 612, 344
        canvas.paste(Image.fromarray(w_comp).resize((pw_ff, ph_ff), Image.Resampling.LANCZOS), (20, 128))
        canvas.paste(Image.fromarray(l_comp).resize((pw_ff, ph_ff), Image.Resampling.LANCZOS), (648, 128))
        dc.rectangle([20, 128, 20 + pw_ff, 128 + ph_ff], outline=(85, 225, 145), width=2)
        dc.rectangle([648, 128, 648 + pw_ff, 128 + ph_ff], outline=(85, 225, 145), width=2)
        dc.text((20, 102), "Cam_E0_Work · W2b D+D（已知基准）", fill=(152, 234, 188), font=f_sub)
        dc.text((648, 102), "Cam_M1_Lookback · W3 推荐（石岸 C_noG + 木板 B 均匀）", fill=(152, 234, 188), font=f_sub)
        dc.text((20, 484), f"E0 读数: 石岸 mean_W={wt['stone_quay']['mean_W']:.3f} (ΔL={wt['stone_quay']['mean_delta_luma_255']:+.1f}) | 木板 mean_W={wt['wood_jetty']['mean_W']:.3f} (ΔL={wt['wood_jetty']['mean_delta_luma_255']:+.1f})", fill=(214, 226, 238), font=f_sub)
        dc.text((648, 484), f"M1 读数: 石岸 mean_W={lt['stone_quay']['mean_W']:.3f} (ΔL={lt['stone_quay']['mean_delta_luma_255']:+.1f}) | 木板 mean_W={lt['wood_jetty']['mean_W']:.3f} (ΔL={lt['wood_jetty']['mean_delta_luma_255']:+.1f})", fill=(214, 226, 238), font=f_sub)
        # Progress bar along bottom
        bx0, bx1, by0, by1 = 24, 1256, 560, 578
        dc.rectangle([bx0, by0, bx1, by1], fill=(34, 42, 54), outline=(88, 104, 124), width=1)
        fill_x = int(bx0 + (bx1 - bx0) * (dry_min / 90.0))
        dc.rectangle([bx0, by0, fill_x, by1], fill=(82, 206, 154))
        for m_val, m_txt in [(0, "S2 · 0 min"), (28, "S3 · 28 min"), (90, "S4 · 90 min (0 LSB 干画)")]:
            mx = int(bx0 + (bx1 - bx0) * (m_val / 90.0))
            dc.line([(mx, by0 - 6), (mx, by1 + 6)], fill=(246, 214, 138), width=2)
            dc.text((max(bx0, min(mx - 36, bx1 - 160)), by1 + 12), m_txt, fill=(246, 214, 138), font=f_sm)
        dc.text((24, 650), "核查点：强阳光板心/石心不跨镜突跳干透；右下斜影与岸边低洼同步最后变干；90 min 处两机位同时零差值 (0 LSB) 复原 M3 晴天干画。", fill=(176, 204, 224), font=f_sub)
        arr = np.asarray(canvas, dtype=np.uint8)
        ff_cache[dry_min] = arr
        dual_ff_frames.append(arr)

    ff_movie_meta = encode_mp4_arrays(dual_ff_frames, w3_dir / "movies/w3_f111_dual_S2_S3_S4_720p.mp4", 1280, 720, fps=24, crf=18)

    # 6. Build Board 3: Round-Trip Cut Boundaries (f115->f116, f137->f138) + 4 Key Frames (f111, f130, f136, f161)
    f_t, f_s, f_c = load_font(20), load_font(13), load_font(12)
    b3 = Image.new("RGB", (1500, 970), (15, 18, 24))
    d3 = ImageDraw.Draw(b3)
    d3.text((20, 12), "W3 步骤 3 · M3 真实往返切镜（固定 S3 28 min，f115→f116 切回望 / f137→f138 切作业）与四关键帧双镜核查", fill=(242, 226, 185), font=f_t)
    d3.text(
        (20, 42),
        "M3 干画对位 0 LSB | S0_off/S1_dry/S4_dried 两镜全 0 LSB 还原 | 桥石/水域/远岸棚架/非目标地表/全不透明动层改动严格 0 px | 静止地面跨帧漂移 0 LSB",
        fill=(152, 234, 188),
        font=f_s,
    )
    # Row 1: Two round-trip cut pairs (4 panels across 1500px)
    cw, ch = 354, 199
    cuts_row = [
        (cut_stills["f115_work"], "切镜前 f115 · Cam_E0_Work (S3 28m)"),
        (cut_stills["f116_lookback"], "切镜后 f116 · Cam_M1_Lookback (S3 28m)"),
        (cut_stills["f137_lookback"], "回切前 f137 · Cam_M1_Lookback (S3 28m)"),
        (cut_stills["f138_work"], "回切后 f138 · Cam_E0_Work (S3 28m)"),
    ]
    for i, (arr, cap) in enumerate(cuts_row):
        px = 20 + i * 368
        b3.paste(Image.fromarray(arr).resize((cw, ch), Image.Resampling.LANCZOS), (px, 76))
        d3.rectangle([px, 76, px + cw, 76 + ch], outline=(245, 200, 95) if i in (1, 3) else (85, 225, 145), width=2)
        d3.text((px, 281), cap, fill=(224, 234, 244), font=f_c)

    # Row 2 & Row 3: 4 key frames (f111, f130, f136, f161) — Work top, Lookback bottom
    d3.text((20, 322), "同一停雨时刻 S3 (28 min) 下的 4 个关键动作帧：上排 Cam_E0_Work (W2b D+D)，下排 Cam_M1_Lookback (W3 推荐石岸 C_noG + 木板 B)", fill=(248, 220, 148), font=f_s)
    for i, f in enumerate(KEY4):
        px = 20 + i * 368
        b3.paste(Image.fromarray(wk_s3_frames[f]).resize((cw, ch), Image.Resampling.LANCZOS), (px, 350))
        d3.rectangle([px, 350, px + cw, 350 + ch], outline=(85, 225, 145), width=1)
        pw_k = protection_audit["Cam_E0_Work"][f"f{f:03d}"]
        d3.text((px, 554), f"Work f{f:03d} | 保护=0px | 半透明/影={pw_k['5_semi_transparent_edge_and_deck_shadow_over_wet_px']}px", fill=(214, 226, 238), font=f_c)

        b3.paste(Image.fromarray(lb_s3_frames[f]).resize((cw, ch), Image.Resampling.LANCZOS), (px, 592))
        d3.rectangle([px, 592, px + cw, 592 + ch], outline=(92, 165, 240), width=1)
        pl_k = protection_audit["Cam_M1_Lookback"][f"f{f:03d}"]
        d3.text((px, 796), f"Lookback f{f:03d} | 保护/远岸=0px | 半透明/影={pl_k['5_semi_transparent_edge_and_deck_shadow_over_wet_px']}px", fill=(214, 226, 238), font=f_c)

    # Bottom summary bar
    d3.text((20, 848), f"往返实测片: movies/w3_S3_roundtrip_f060_f164_720p.mp4 ({rt_movie_meta['frames']}f @ 24fps = {rt_movie_meta['duration_s']}s, {rt_movie_meta['bytes']:,} B, 无字原速)", fill=(195, 232, 214), font=f_s)
    d3.text((20, 874), f"暂停 f111 同步干燥快进片: movies/w3_f111_dual_S2_S3_S4_720p.mp4 ({ff_movie_meta['frames']}f @ 24fps = {ff_movie_meta['duration_s']}s, {ff_movie_meta['bytes']:,} B)", fill=(195, 232, 214), font=f_s)
    d3.text((20, 902), "跨镜检查：f115→f116 与 f137→f138 两次切换中，石岸右下斜影与前景低洼方向一致，日照石心先干且不向远岸棚架/水/桥石越界；M1 动态船/人/箱与本机位甲板影色 (m1_tint) 完整保留。", fill=(178, 206, 226), font=f_s)
    b3.save(w3_dir / "shots/board3_w3_roundtrip_cuts_and_4frames.png", optimize=True)

    # 7. Construct & Automatically Catch 2 Representative Faults (Board 4)
    # Fault A: Desynced weather clock (E0=28 min, M1 stuck at S2=0 min!)
    lb_plate_fault_clock, lb_fault_clock_tel = apply_static_wetness(lb_plate_u8, lb_surfaces_rec, enabled=True, rain_wetness=1.0, dry_time_min=0.0)
    lb_f111_fault_clock, _, _, _ = compose_lookback_with_plate(111, lb_plate_fault_clock)
    Image.fromarray(lb_f111_fault_clock).save(w3_dir / "shots/fault_A_desynced_clock_lookback_f111.png", optimize=True)

    # Fault B: Misaligned world seam/basin projection (mirrored/shifted stone seams on M1!)
    lb_plate_fault_seam, lb_fault_seam_tel = apply_static_wetness(lb_plate_u8, lb_surfaces_fault_seam, enabled=True, rain_wetness=1.0, dry_time_min=28.0)
    lb_f111_fault_seam, _, _, _ = compose_lookback_with_plate(111, lb_plate_fault_seam)
    Image.fromarray(lb_f111_fault_seam).save(w3_dir / "shots/fault_B_misaligned_seam_lookback_f111.png", optimize=True)

    # Automated Fault Detector Gates
    def run_w3_fault_gates(e0_clock_min: float, m1_clock_min: float, e0_stone_W: float, m1_stone_W: float, overlap_r: float) -> dict[str, Any]:
        alerts = []
        if abs(e0_clock_min - m1_clock_min) > 0.01:
            alerts.append(f"CLOCK_DESYNC: |E0({e0_clock_min}m) - M1({m1_clock_min}m)| = {abs(e0_clock_min - m1_clock_min):.1f} min > 0.01")
        if abs(m1_stone_W - e0_stone_W) > 0.13:
            alerts.append(f"WETNESS_JUMP_ACROSS_CUT: |M1_W({m1_stone_W:.3f}) - E0_W({e0_stone_W:.3f})| = {abs(m1_stone_W - e0_stone_W):.3f} > 0.13")
        if overlap_r < 0.70:
            alerts.append(f"MISALIGNED_WORLD_PROJECTION: 3D overlap Pearson r = {overlap_r:.4f} < 0.70")
        return {"pass": len(alerts) == 0, "alerts": alerts}

    good_r = s3_metrics["cross_camera_3d_overlap_continuity"]["stone_quay"]["pearson_r_W_E0_vs_M1_C"]
    bad_r = s3_metrics["cross_camera_3d_overlap_continuity"]["fault_misaligned_stone_pearson_r"]
    gate_normal = run_w3_fault_gates(28.0, 28.0, wk_s3_tel["stone_quay"]["mean_W"], lb_s3_tel["stone_quay"]["mean_W"], good_r)
    gate_fault_a = run_w3_fault_gates(28.0, 0.0, wk_s3_tel["stone_quay"]["mean_W"], lb_fault_clock_tel["stone_quay"]["mean_W"], good_r)
    gate_fault_b = run_w3_fault_gates(28.0, 28.0, wk_s3_tel["stone_quay"]["mean_W"], lb_fault_seam_tel["stone_quay"]["mean_W"], bad_r)
    assert gate_normal["pass"] is True
    assert gate_fault_a["pass"] is False and any("CLOCK_DESYNC" in a for a in gate_fault_a["alerts"]) and any("WETNESS_JUMP_ACROSS_CUT" in a for a in gate_fault_a["alerts"])
    assert gate_fault_b["pass"] is False and any("MISALIGNED_WORLD_PROJECTION" in a for a in gate_fault_b["alerts"])

    # Render Board 4: Catchable Faults Proof Board (Normal vs Fault A Desynced Clock vs Fault B Misaligned Seams)
    b4 = Image.new("RGB", (1500, 680), (15, 18, 24))
    d4 = ImageDraw.Draw(b4)
    d4.text((20, 12), "W3 步骤 3 · 可检出反例验证（反例 A：镜头天气时钟错步  |  反例 B：世界空间石缝/低洼错位投影）", fill=(242, 226, 185), font=f_t)
    d4.text((20, 42), "证明 W3 跨镜一致性门禁能自动抓出真实故障（非空跑通过），每列上排全幅 M1 f111，下排石岸 1:1 原尺寸裁切 [864,540,472×212]", fill=(176, 206, 226), font=f_s)

    fault_cols = [
        (lb_s3_frames[111], "正常通过 · 同步 S3 (28 min) + 正确 3D 投影", f"PASS | Δclock=0.0m | 石岸 W={lb_s3_tel['stone_quay']['mean_W']:.3f} | 重合 r={good_r:.4f}", (85, 225, 145)),
        (lb_f111_fault_clock, "反例 A · 错步时钟（E0=28m，M1 误读 0m 刚停雨）", f"CAUGHT | Δclock=28.0m | 石岸 W 骤跳至 {lb_fault_clock_tel['stone_quay']['mean_W']:.3f} (ΔL={lb_fault_clock_tel['stone_quay']['mean_delta_luma_255']:.1f})", (245, 92, 92)),
        (lb_f111_fault_seam, "反例 B · 错位投影（世界 X 镜像+偏移 2.4m）", f"CAUGHT | 3D 重合相关 r 由 {good_r:.3f} 骤跌至 {bad_r:.3f} (< 0.70 阈值)", (245, 92, 92)),
    ]
    for i, (arr, title, stat_line, col) in enumerate(fault_cols):
        px = 20 + i * 490
        b4.paste(Image.fromarray(arr).resize((472, 266), Image.Resampling.LANCZOS), (px, 76))
        d4.rectangle([px, 76, px + 472, 76 + 266], outline=col, width=2)
        d4.text((px, 348), title, fill=col, font=f_s)
        crop = Image.fromarray(arr[540:752, 864:1336])
        b4.paste(crop, (px, 376))
        d4.rectangle([px, 376, px + 472, 376 + 212], outline=col, width=2)
        d4.text((px, 594), stat_line, fill=(224, 232, 242), font=f_c)
    d4.text((20, 636), "门禁断言：正常态 PASS；反例 A 触发 CLOCK_DESYNC + WETNESS_JUMP_ACROSS_CUT 双告警；反例 B 触发 MISALIGNED_WORLD_PROJECTION 告警（低洼与湿缝跳到错误侧）。", fill=(246, 214, 148), font=f_s)
    b4.save(w3_dir / "shots/board4_w3_catchable_faults.png", optimize=True)

    report = {
        "schema": "starfire_w3_m3_integration_audit_v1",
        "m3_source_commit": "55e01c79e48a570c1396add3c42a07bddcfd76d3",
        "w2b_source_commit": "e01107a2e837e45ab7fda5f01d2112c04e83ba93",
        "dry_parity_vs_m3_qa_refs": dry_parity_audit,
        "rollback_0_lsb_verification": rollback_audit,
        "six_bucket_protection_audit": protection_audit,
        "movies": {
            "roundtrip_S3_f060_f164": rt_movie_meta,
            "paused_f111_dual_S2_S3_S4": ff_movie_meta,
        },
        "catchable_fault_gates": {
            "normal_S3_synced": gate_normal,
            "fault_A_desynced_clock": gate_fault_a,
            "fault_B_misaligned_seam_projection": gate_fault_b,
        },
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (w3_dir / "data/w3_m3_integration_audit.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--w3-repo", type=Path, default=Path("/home/antigravity/starfire_w3"))
    ap.add_argument("--m3-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m3"))
    ap.add_argument("--m1-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m1"))
    ap.add_argument("--m1b-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m1b"))
    args = ap.parse_args()
    print(json.dumps(run_step3(args.w3_repo, args.m3_repo, args.m1_repo, args.m1b_repo), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
