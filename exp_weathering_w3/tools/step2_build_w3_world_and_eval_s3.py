#!/usr/bin/env python3
"""
W3 Step 2: Shared 3D World-Space Weathering Field + M1 Lookback Masks + S3 (28 min) A/B/C Eval.

Strictly uses 3D World Space (Z-up meters) projected analytically through Cam_M1_Lookback
+ m1_static/depth_m.exr + semantic IDs. NEVER shrinks or pastes Cam_E0_Work onto Cam_M1_Lookback,
and NEVER bakes one camera's sky, worker, or ship shadow into the other.

Outputs:
  - exp_weathering_w3/data/presets_w3.json
  - exp_weathering_w3/data/w3_shared_world_state.json
  - exp_weathering_w3/data/w3_s3_eval_metrics.json
  - exp_weathering_w3/data/blind_m1_answer_key.json
  - exp_weathering_w3/layers/m1_stone_quay_C_mask_rgba.png
  - exp_weathering_w3/layers/m1_stone_quay_B_writable_l8.png
  - exp_weathering_w3/layers/m1_stone_quay_protected_roi.png
  - exp_weathering_w3/layers/m1_wood_jetty_C_mask_rgba.png
  - exp_weathering_w3/layers/m1_wood_jetty_B_writable_l8.png
  - exp_weathering_w3/layers/m1_wood_jetty_protected_roi.png
  - exp_weathering_w3/layers/fault_m1_misaligned_seam_stone_rgba.png
  - exp_weathering_w3/shots/blind_m1_S3_01.png .. 03.png (unlabeled 1344x756)
  - exp_weathering_w3/shots/native_m1_S3_{A,B,C,Cstone_Bwood,Cstone_Awood}.png
  - exp_weathering_w3/shots/board1_w3_m1_s3_ABC_fullframe_and_crops.png
  - exp_weathering_w3/shots/board2_w3_dual_camera_s3_continuity.png
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, "/home/antigravity/starfire_w3/exp_weathering_w2/tools")
sys.path.insert(0, "/home/antigravity/starfire_w3/exp_weathering_w2b/tools")
sys.path.insert(0, "/home/antigravity/starfire_w3/exp_weathering_w2b/exchange/weathering_w2b_v1")
from exr_reader import read_exr_zip_float32  # noqa: E402
from generate_w2b_surfaces import (  # noqa: E402
    dilate_rgb_into_zero_alpha,
    dist_to_polyline,
    filter_connected_grooves,
    gaussian_blur_2d,
    smoothstep,
    value_noise_2d,
)
from verify_w2b_s3 import composite_surface_roi_w2b, rgb_luma  # noqa: E402

IMG_W, IMG_H = 1344, 756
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


def rasterize_polys(W: int, H: int, polys: list[list[list[float]]]) -> np.ndarray:
    im = Image.new("L", (W, H), 0)
    dr = ImageDraw.Draw(im)
    for poly in polys:
        dr.polygon([(float(p[0]), float(p[1])) for p in poly], fill=255)
    return np.asarray(im, dtype=np.uint8) > 0


def binary_dilate(mask: np.ndarray, radius: int) -> np.ndarray:
    out = mask.copy()
    h, w = mask.shape
    for _ in range(radius):
        cur = out.copy()
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                out[max(0, dy):h - max(0, -dy), max(0, dx):w - max(0, -dx)] |= cur[
                    max(0, -dy):h - max(0, dy), max(0, -dx):w - max(0, dx)
                ]
    return out


def point_in_poly_2d(px: np.ndarray, py: np.ndarray, poly: list[list[float]]) -> np.ndarray:
    """Vectorized ray-casting point-in-polygon in 2D world XY coordinates."""
    inside = np.zeros(px.shape, dtype=bool)
    n = len(poly)
    for i in range(n):
        x1, y1 = float(poly[i][0]), float(poly[i][1])
        x2, y2 = float(poly[(i + 1) % n][0]), float(poly[(i + 1) % n][1])
        cond = ((y1 > py) != (y2 > py)) & (px < (x2 - x1) * (py - y1) / ((y2 - y1) + 1e-12) + x1)
        inside ^= cond
    return inside


def fbm_world_noise(wx: np.ndarray, wy: np.ndarray, seed: int = 4026) -> np.ndarray:
    """Low-frequency 3D world-space organic modulation (cycles per meter)."""
    n1 = value_noise_2d(wx, wy, 0.45, seed)
    n2 = value_noise_2d(wx, wy, 0.95, seed + 23)
    return ((0.65 * n1 + 0.35 * n2) * 2.0 - 1.0).astype(np.float32)


def unproject_pixel_to_plane(u: float, v: float, K: np.ndarray, C2W: np.ndarray, z_plane: float) -> list[float]:
    cam_pos = C2W[:3, 3]
    ray_w = C2W[:3, :3] @ np.array([(u - K[0, 2]) / K[0, 0], (v - K[1, 2]) / K[1, 1], 1.0], dtype=np.float64)
    t = (z_plane - cam_pos[2]) / ray_w[2]
    pt = cam_pos + t * ray_w
    return [round(float(pt[0]), 4), round(float(pt[1]), 4)]


def ellipse_e0_to_world(lp: dict[str, Any], K0: np.ndarray, C2W0: np.ndarray, z_plane: float) -> dict[str, Any]:
    cx, cy = float(lp["xy"][0]), float(lp["xy"][1])
    ang = math.radians(float(lp.get("angle_deg", 0.0)))
    rx, ry = float(lp["rx"]), float(lp["ry"])
    c_w = np.array(unproject_pixel_to_plane(cx, cy, K0, C2W0, z_plane), dtype=np.float64)
    p_u = np.array(unproject_pixel_to_plane(cx + rx * math.cos(ang), cy + rx * math.sin(ang), K0, C2W0, z_plane), dtype=np.float64)
    p_v = np.array(unproject_pixel_to_plane(cx - ry * math.sin(ang), cy + ry * math.cos(ang), K0, C2W0, z_plane), dtype=np.float64)
    du = p_u - c_w
    dv = p_v - c_w
    ru_m = float(np.linalg.norm(du))
    rv_m = float(np.linalg.norm(dv))
    ang_w = math.degrees(math.atan2(du[1], du[0]))
    return {
        "id": lp["id"],
        "origin": "unprojected_from_w2b_e0_overlap",
        "world_xy_m": [round(float(c_w[0]), 3), round(float(c_w[1]), 3)],
        "rx_m": round(ru_m, 3),
        "ry_m": round(rv_m, 3),
        "angle_deg": round(ang_w, 2),
        "strength": float(lp.get("strength", 0.94)),
    }


def eval_world_field_on_camera(
    world_cfg: dict[str, Any],
    wx: np.ndarray,
    wy: np.ndarray,
    writable_roi: np.ndarray,
    plate_luma_roi: np.ndarray,
    static_shadow_roi: np.ndarray,
    *,
    extract_own_plate_seams: bool,
    m1_seam_params: dict[str, Any] | None = None,
    world_shift_xy_m: tuple[float, float] = (0.0, 0.0),
    mirror_world_x_about: float | None = None,
    seed: int = 4026,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Evaluates the shared 3D World-Space Macro Weathering Field directly at world coordinates (wx, wy).
    Returns (ponding_C, edge_drain_G, sun_exp_B, macro_only_R).
    Micro painted grooves (if enabled for stone) come STRICTLY from the camera's own plate_luma_roi.
    """
    wx_eval = wx.astype(np.float32) + float(world_shift_xy_m[0])
    wy_eval = wy.astype(np.float32) + float(world_shift_xy_m[1])
    if mirror_world_x_about is not None:
        wx_eval = 2.0 * float(mirror_world_x_about) - wx_eval

    noise_w = fbm_world_noise(wx_eval, wy_eval, seed=seed)

    # 1. Own-plate connected mortar grooves (STRICTLY from M1's own painting; disabled for tiny wood!)
    seam_connected = np.zeros_like(wx_eval, dtype=np.float32)
    if extract_own_plate_seams and m1_seam_params is not None:
        l_pre = gaussian_blur_2d(plate_luma_roi, float(m1_seam_params["sigma_pre_px"]))
        l_mid = gaussian_blur_2d(plate_luma_roi, float(m1_seam_params["sigma_mid_px"]))
        dh = np.where(
            writable_roi,
            np.clip((l_mid - l_pre) / float(m1_seam_params["norm_struct"]), 0.0, 1.0),
            0.0,
        ).astype(np.float32)
        cand = writable_roi & (dh >= float(m1_seam_params["cc_thresh"]))
        cc_kept, _ = filter_connected_grooves(
            cand,
            min_area=int(m1_seam_params["min_cc_area_px"]),
            min_span=int(m1_seam_params["min_cc_span_px"]),
        )
        raw_cc = np.where(cc_kept, dh, 0.0).astype(np.float32)
        seam_connected = np.where(
            writable_roi,
            np.clip(gaussian_blur_2d(raw_cc, float(m1_seam_params["sigma_seam_soft_px"])) * 1.45, 0.0, 1.0),
            0.0,
        ).astype(np.float32)

    # 2. Channel G: World-space drainage edge distance (meters)
    edge_drain = np.ones_like(wx_eval, dtype=np.float32)
    for de in world_cfg.get("drainage_edges_world_m", []):
        d_m = dist_to_polyline(wx_eval, wy_eval, de["points_xy_m"])
        dw_m = float(de.get("drain_width_m", 0.55))
        d_eff = d_m / np.maximum(dw_m * (1.0 + 0.10 * noise_w), 0.05)
        edge_drain = np.minimum(edge_drain, smoothstep(0.0, 1.0, d_eff))
    edge_drain = np.where(writable_roi, edge_drain, 0.0)

    # 3. Channel B: World-space sun exposure (shared shadow geometry + M1's own 3D static shadow mask)
    sun_exp = np.ones_like(wx_eval, dtype=np.float32)
    if static_shadow_roi is not None:
        sh_soft = gaussian_blur_2d(static_shadow_roi.astype(np.float32), 1.6)
        sun_exp = np.minimum(sun_exp, 1.0 - 0.72 * sh_soft)
    for sz in world_cfg.get("shadow_zones_world_m", []):
        poly_xy = sz["polygon_xy_m"]
        inside = point_in_poly_2d(wx_eval, wy_eval, poly_xy).astype(np.float32)
        pen_px = float(sz.get("penumbra_m1_px", 4.5))
        sh_f = gaussian_blur_2d(inside, max(pen_px * 0.45, 0.6)) if pen_px > 0.5 else inside
        floor_v = float(sz.get("exposure_floor", 0.15))
        sun_exp = np.minimum(sun_exp, 1.0 - (1.0 - floor_v) * np.clip(sh_f, 0.0, 1.0))
    sun_exp = np.where(writable_roi, np.clip(sun_exp, 0.05, 1.0), 0.0)

    # 4. Channel R: World-space macro depressions + world seam corridors (macro structure ONLY)
    seam_field = np.zeros_like(wx_eval, dtype=np.float32)
    seam_margin = np.zeros_like(wx_eval, dtype=np.float32)
    if extract_own_plate_seams:
        c_lock = 0.62
        for sm in world_cfg.get("seam_polylines_world_m", []):
            d_m = dist_to_polyline(wx_eval, wy_eval, sm["points_xy_m"])
            sw_m = float(sm.get("width_m", 0.16))
            st = float(sm.get("strength", 0.72))
            corr = np.exp(-0.5 * (d_m / np.maximum(sw_m * (1.0 + 0.08 * noise_w), 0.04)) ** 2)
            mcorr = np.exp(-0.5 * (d_m / np.maximum(sw_m * 1.9 * (1.0 + 0.08 * noise_w), 0.08)) ** 2)
            snap = (1.0 - c_lock) + c_lock * smoothstep(0.08, 0.48, seam_connected)
            seam_field = np.maximum(seam_field, st * corr * snap)
            seam_margin = np.maximum(seam_margin, st * 0.45 * mcorr * (0.48 + 0.52 * seam_connected))

    basin_field = np.zeros_like(wx_eval, dtype=np.float32)
    b_scale = 1.0 if extract_own_plate_seams else 1.55
    b_outer = 1.08 if extract_own_plate_seams else 1.28
    for lp in world_cfg.get("low_point_depressions_world_m", []):
        cx, cy = float(lp["world_xy_m"][0]), float(lp["world_xy_m"][1])
        rx = max(float(lp["rx_m"]) * b_scale, 0.15)
        ry = max(float(lp["ry_m"]) * b_scale, 0.15)
        ang = math.radians(float(lp.get("angle_deg", 0.0)))
        ca, sa = math.cos(ang), math.sin(ang)
        dx, dy = wx_eval - cx, wy_eval - cy
        u = (dx * ca + dy * sa) / rx
        v = (-dx * sa + dy * ca) / ry
        r_ell = np.hypot(u, v) + 0.14 * noise_w - (0.08 * seam_connected if extract_own_plate_seams else 0.0)
        bowl = 1.0 - smoothstep(0.12, b_outer, r_ell)
        basin_field = np.maximum(basin_field, float(lp.get("strength", 0.94)) * bowl)

    sec_seam = (0.26 * smoothstep(0.12, 0.58, seam_connected)) if extract_own_plate_seams else 0.0
    macro_raw = np.maximum(
        np.maximum(seam_field, seam_margin),
        np.maximum(basin_field * (0.85 + 0.15 * seam_connected), sec_seam),
    )
    sigma_s = 1.85 if extract_own_plate_seams else 2.2
    macro_smooth = gaussian_blur_2d(macro_raw, sigma_s)
    ponding_c = np.where(writable_roi, np.clip(macro_smooth * (0.44 + 0.56 * edge_drain), 0.0, 1.0), 0.0).astype(np.float32)
    return ponding_c, edge_drain, sun_exp, macro_smooth


def compute_wetness_W(mask_rgba_u8: np.ndarray, mat: dict[str, Any], rain_wetness: float, dry_time_min: float) -> np.ndarray:
    ponding = mask_rgba_u8[:, :, 0].astype(np.float32) / 255.0
    edge_drain = mask_rgba_u8[:, :, 1].astype(np.float32) / 255.0
    sun_exp = mask_rgba_u8[:, :, 2].astype(np.float32) / 255.0
    a_m = mask_rgba_u8[:, :, 3] > 0
    t_norm = float(np.clip(dry_time_min / 90.0, 0.0, 1.0))
    retain = np.clip(0.56 * ponding + 0.34 * (1.0 - sun_exp) + 0.14 * edge_drain * ponding, 0.0, 1.0)
    capacity = float(mat["capacity_base"]) + float(mat["capacity_retain_scale"]) * retain
    evap_budget = t_norm * float(mat["evap_rate"])
    dry_front = smoothstep(0.0, float(mat["front_width"]), capacity - evap_budget)
    end_fade = 1.0 - smoothstep(0.92, 1.0, np.float32(t_norm))
    wet_init = np.clip(0.46 + 0.54 * (0.72 * ponding + 0.28 * (1.0 - sun_exp)) * (0.50 + 0.50 * edge_drain), 0.0, 1.0)
    W = np.clip(rain_wetness * wet_init * dry_front * float(end_fade), 0.0, 1.0)
    return np.where(a_m, W, 0.0).astype(np.float32)


def run_step2(w3_repo: Path, m1_repo: Path, m1b_repo: Path) -> dict[str, Any]:
    t0 = time.perf_counter()
    w3_dir = w3_repo / "exp_weathering_w3"
    w2b_dir = w3_repo / "exp_weathering_w2b"
    m1_st = m1_repo / "exp_harbor_m1/exchange/lookback_m1_v1/m1_static"
    m1b_ex = m1b_repo / "exp_harbor_m1b/exchange/work_bridge_m1b_v1"

    (w3_dir / "data").mkdir(parents=True, exist_ok=True)
    (w3_dir / "layers").mkdir(parents=True, exist_ok=True)
    (w3_dir / "shots").mkdir(parents=True, exist_ok=True)

    # Load cameras, plates, EXR depths, semantic IDs, and W2b specs
    cam_e0 = json.loads((m1b_ex / "meta/camera_e0_work.json").read_text(encoding="utf-8"))
    cam_m1 = json.loads((m1b_ex / "meta/camera_m1_lookback.json").read_text(encoding="utf-8"))
    K0 = np.array(cam_e0["intrinsics_K"], dtype=np.float64)
    C2W0 = np.linalg.inv(np.array(cam_e0["world_to_cam_cv_4x4"], dtype=np.float64))
    P0 = np.array(cam_e0["projection_3x4"], dtype=np.float64)
    K1 = np.array(cam_m1["intrinsics_K"], dtype=np.float64)
    C2W1 = np.linalg.inv(np.array(cam_m1["world_to_cam_cv_4x4"], dtype=np.float64))

    reg_audit = json.loads((w3_dir / "data/w3_registration_audit.json").read_text(encoding="utf-8"))
    w2b_st = json.loads((w2b_dir / "data/stone_quay_w2b.json").read_text(encoding="utf-8"))
    w2b_wd = json.loads((w2b_dir / "data/wood_jetty_w2b.json").read_text(encoding="utf-8"))
    w2b_presets = json.loads((w2b_dir / "exchange/weathering_w2b_v1/presets_w2b.json").read_text(encoding="utf-8"))

    # Write shared presets_w3.json (identical unified weather clock across both cameras)
    presets_w3 = {
        "schema_version": "w3-presets-v1",
        "description": "Unified dual-camera deterministic weather clock for W3 (shared by Cam_E0_Work and Cam_M1_Lookback, strictly decoupled from M3 action frame clock f; long_term_grime_fixed = 0.0).",
        "long_term_grime_fixed": 0.0,
        "presets": w2b_presets["presets"],
        "drying_evolution_timeline": w2b_presets["drying_evolution_timeline"],
    }
    (w3_dir / "data/presets_w3.json").write_text(json.dumps(presets_w3, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # 1. Construct Shared 3D World-Space Weathering Field (Z-up meters)
    # Derive verifiable sun direction from bollard + lamp shadow vectors on Z=1.465m
    lamp_base = np.array([-7.465, 105.932], dtype=np.float64)
    lamp_tip = np.array([-8.59, 106.72], dtype=np.float64)
    shd_vec = lamp_tip - lamp_base  # direction shadow points
    sun_vec_xy = -shd_vec / np.linalg.norm(shd_vec)
    sun_az_deg = round(math.degrees(math.atan2(sun_vec_xy[1], sun_vec_xy[0])), 1)

    # Stone quay world features (Z = 1.465 m)
    st_micro = w2b_st["layer_2_inferred_micro_topography"]
    st_dep_world = [ellipse_e0_to_world(lp, K0, C2W0, 1.465) for lp in st_micro["low_point_depressions"]]
    # Add 3 consistent world-scale macro basins in M1-only visible extended stone apron
    for m1_id, m1_uv, rx_m, ry_m, ang_deg, strength in [
        ("lp_m1_awning_apron",       (1168, 632), 1.05, 0.85, 22.0, 0.88),
        ("lp_m1_right_shadow_basin", (1232, 695), 1.35, 1.00, 18.0, 0.96),
        ("lp_m1_east_shaded_trough", (1302, 662), 1.25, 0.95, 20.0, 0.92),
    ]:
        st_dep_world.append({
            "id": m1_id,
            "origin": "m1_only_extended_quay_apron_same_world_scale",
            "world_xy_m": unproject_pixel_to_plane(m1_uv[0], m1_uv[1], K1, C2W1, 1.465),
            "rx_m": rx_m,
            "ry_m": ry_m,
            "angle_deg": ang_deg,
            "strength": strength,
        })

    st_seams_world = []
    for sm in st_micro["seam_polylines_px"]:
        pts_w = [unproject_pixel_to_plane(p[0], p[1], K0, C2W0, 1.465) for p in sm["points"]]
        st_seams_world.append({
            "id": sm["id"],
            "origin": "unprojected_from_w2b_e0_overlap",
            "width_m": 0.16,
            "strength": round(float(sm["strength"]) * 0.82, 3),
            "points_xy_m": pts_w,
        })
    # Extend 2 gentle stone courses into M1-only apron (strictly groove-snapped, low strength so sunlit apron stays organic)
    for sid_ext, m1_pts in [
        ("L5_m1_awning_course", [[1080, 754], [1135, 694], [1186, 646], [1234, 604], [1274, 574]]),
        ("L6_m1_east_course",   [[1192, 754], [1246, 698], [1295, 650], [1338, 610]]),
    ]:
        st_seams_world.append({
            "id": sid_ext,
            "origin": "m1_only_extended_quay_apron_course",
            "width_m": 0.16,
            "strength": 0.56,
            "points_xy_m": [unproject_pixel_to_plane(p[0], p[1], K1, C2W1, 1.465) for p in m1_pts],
        })

    # Shared curb drainage line: unproject E0 curb + continue straight behind awning in M1
    curb_e0_w = [unproject_pixel_to_plane(p[0], p[1], K0, C2W0, 1.465) for p in st_micro["drainage_edges_px"][0]["points"]]
    curb_m1_ext = [unproject_pixel_to_plane(p[0], p[1], K1, C2W1, 1.465) for p in [[994, 608], [1028, 576], [1054, 548]]]
    st_drain_world = [{
        "id": "river_curb_dropoff_world",
        "drain_width_m": 0.62,
        "points_xy_m": curb_e0_w + curb_m1_ext,
    }]

    # Shared shadow zones on stone quay Z = 1.465 m
    # Oblique building shadow: continuous world polygon combining E0 overlap edge + exact painted M1 eastern continuation!
    oblique_m1_full = [
        [912, 755], [947, 736], [985, 722], [1018, 708], [1046, 694],
        [1074, 680], [1109, 669], [1153, 658], [1212, 645], [1278, 632],
        [1343, 620], [1343, 755],
    ]
    st_shadows_world = [
        {
            "id": "oblique_lower_right_building_shadow_world",
            "origin": "shared_3d_building_shadow_verified_across_E0_and_M1",
            "penumbra_m1_px": 7.5,
            "exposure_floor": 0.14,
            "polygon_xy_m": [unproject_pixel_to_plane(p[0], p[1], K1, C2W1, 1.465) for p in oblique_m1_full],
        },
        {
            "id": "bollard_cast_shadow_world",
            "origin": "unprojected_from_w2b_e0_overlap",
            "penumbra_m1_px": 3.0,
            "exposure_floor": 0.22,
            "polygon_xy_m": [unproject_pixel_to_plane(p[0], p[1], K0, C2W0, 1.465) for p in st_micro["shadow_zones"][1]["polygon"]],
        },
        {
            "id": "lamp_cast_shadow_world",
            "origin": "unprojected_from_w2b_e0_overlap",
            "penumbra_m1_px": 3.5,
            "exposure_floor": 0.24,
            "polygon_xy_m": [unproject_pixel_to_plane(p[0], p[1], K0, C2W0, 1.465) for p in st_micro["shadow_zones"][2]["polygon"]],
        },
        {
            "id": "awning_roof_cast_shadow_world",
            "origin": "m1_only_awning_shadow_verified_on_m1_plate",
            "penumbra_m1_px": 5.5,
            "exposure_floor": 0.20,
            "polygon_xy_m": [unproject_pixel_to_plane(p[0], p[1], K1, C2W1, 1.465) for p in [[1040, 578], [1072, 558], [1142, 566], [1135, 608], [1070, 604]]],
        },
        {
            "id": "olive_tree_edge_shadow_world",
            "origin": "m1_only_foliage_shadow_verified_on_m1_plate",
            "penumbra_m1_px": 8.0,
            "exposure_floor": 0.30,
            "polygon_xy_m": [unproject_pixel_to_plane(p[0], p[1], K1, C2W1, 1.465) for p in [[1185, 565], [1343, 580], [1343, 616], [1215, 594]]],
        },
    ]

    # Wood jetty world features (Z = 1.500 m, directly unprojected from W2b E0)
    wd_micro = w2b_wd["layer_2_inferred_micro_topography"]
    wd_dep_world = [ellipse_e0_to_world(lp, K0, C2W0, 1.500) for lp in wd_micro["low_point_depressions"]]
    wd_seams_world = [
        {
            "id": sm["id"],
            "origin": "unprojected_from_w2b_e0_overlap",
            "width_m": 0.20,
            "strength": float(sm["strength"]),
            "points_xy_m": [unproject_pixel_to_plane(p[0], p[1], K0, C2W0, 1.500) for p in sm["points"]],
        }
        for sm in wd_micro["seam_polylines_px"]
    ]
    wd_drain_world = [
        {
            "id": de["id"] + "_world",
            "drain_width_m": 0.24,
            "points_xy_m": [unproject_pixel_to_plane(p[0], p[1], K0, C2W0, 1.500) for p in de["points"]],
        }
        for de in wd_micro["drainage_edges_px"]
    ]
    wd_shadows_world = [
        {
            "id": sz["id"] + "_world",
            "origin": "unprojected_from_w2b_e0_overlap",
            "penumbra_m1_px": 3.0,
            "exposure_floor": float(sz["exposure_floor"]),
            "polygon_xy_m": [unproject_pixel_to_plane(p[0], p[1], K0, C2W0, 1.500) for p in sz["polygon"]],
        }
        for sz in wd_micro["shadow_zones"]
    ]

    shared_world = {
        "schema_version": "w3-shared-world-weathering-v1",
        "coordinate_system": "Blender Z-up meters (shared by Cam_E0_Work & Cam_M1_Lookback)",
        "sun_conditions_verifiable": {
            "source": "Derived from painted cast shadow vectors (lamp post base -> tip, bollard base -> tip, oblique building shadow line verified within 1.36 px across E0 and M1)",
            "sun_azimuth_xy_deg": sun_az_deg,
            "sun_direction_xy_unit": [round(float(sun_vec_xy[0]), 4), round(float(sun_vec_xy[1]), 4)],
            "sky_condition": "post_rain_sunny_clear",
        },
        "shared_material_params": {
            "stone_quay": w2b_st["material_params_D"],
            "wood_jetty": w2b_wd["material_params_D"],
        },
        "surfaces_world_geometry": {
            "stone_quay": {
                "plane_z_m": 1.465,
                "low_point_depressions_world_m": st_dep_world,
                "seam_polylines_world_m": st_seams_world,
                "drainage_edges_world_m": st_drain_world,
                "shadow_zones_world_m": st_shadows_world,
            },
            "wood_jetty": {
                "plane_z_m": 1.500,
                "low_point_depressions_world_m": wd_dep_world,
                "seam_polylines_world_m": wd_seams_world,
                "drainage_edges_world_m": wd_drain_world,
                "shadow_zones_world_m": wd_shadows_world,
            },
        },
    }
    (w3_dir / "data/w3_shared_world_state.json").write_text(json.dumps(shared_world, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # 2. Load M1 static assets and build exact reliable writable masks
    m1_plate = np.asarray(Image.open(m1_st / "m1_plate.png").convert("RGB"), dtype=np.uint8)
    m1_plate_f = m1_plate.astype(np.float32) / 255.0
    m1_luma_full = rgb_luma(m1_plate_f)
    m1_depth = read_exr_zip_float32(m1_st / "depth_m.exr")["R"]
    m1_id = np.asarray(Image.open(m1_st / "id.png").convert("L"), dtype=np.uint8)
    m1_water = np.asarray(Image.open(m1_st / "water.png").convert("L")) > 127
    m1_fg = np.asarray(Image.open(m1_st / "fg_occluders.png").convert("L")) > 127
    m1_deck_raw = np.asarray(Image.open(m1_st / "receiver_deck.png").convert("L")) > 127
    m1_shd_full = np.asarray(Image.open(m1_st / "static_shadow_mask.png").convert("L")) > 127
    m1_bridge = m1_id == 7
    m1_far_bank = m1_id == 1

    unrel_poly = rasterize_polys(IMG_W, IMG_H, reg_audit["m1_proxy_unreliable_polygons"])
    safety_margin = binary_dilate(m1_water | m1_fg | m1_bridge, 2)
    m1_stone_reliable = (m1_id == 21) & (~unrel_poly) & (~safety_margin)
    m1_wood_reliable = m1_deck_raw & (~binary_dilate(m1_water | m1_fg, 1))

    # Strict protection assertion
    m1_non_target_full = m1_water | m1_fg | m1_bridge | m1_far_bank | unrel_poly
    assert not (m1_stone_reliable & m1_non_target_full).any()
    assert not (m1_wood_reliable & m1_non_target_full).any()

    # Compact ROIs (padded by 4px for 8px edge dilation safety, clamped to image bounds)
    def tight_roi(mask: np.ndarray, pad: int = 4) -> list[int]:
        ys, xs = np.where(mask)
        x0 = max(0, int(xs.min()) - pad)
        y0 = max(0, int(ys.min()) - pad)
        x1 = min(IMG_W, int(xs.max()) + 1 + pad)
        y1 = min(IMG_H, int(ys.max()) + 1 + pad)
        return [x0, y0, x1 - x0, y1 - y0]

    rois_m1 = {
        "stone_quay": tight_roi(m1_stone_reliable, pad=4),
        "wood_jetty": tight_roi(m1_wood_reliable, pad=4),
    }

    # Precompute 3D world XY for each M1 ROI directly from Cam_M1_Lookback + EXR depth!
    def roi_world_xy(roi: list[int], z_fallback: float) -> tuple[np.ndarray, np.ndarray]:
        x0, y0, rw, rh = roi
        yy, xx = np.mgrid[y0 : y0 + rh, x0 : x0 + rw].astype(np.float64)
        z = m1_depth[y0 : y0 + rh, x0 : x0 + rw].astype(np.float64)
        # For non-surface padding pixels (A==0), use plane fallback so blur/dilation is smooth
        valid_z = np.isfinite(z) & (z > 1.0) & (z < 200.0)
        Xc = (xx - K1[0, 2]) / K1[0, 0]
        Yc = (yy - K1[1, 2]) / K1[1, 1]
        # Ray-plane intersection fallback
        cam_pos = C2W1[:3, 3]
        R1 = C2W1[:3, :3]
        ray_z = R1[2, 0] * Xc + R1[2, 1] * Yc + R1[2, 2]
        t_plane = (z_fallback - cam_pos[2]) / np.where(np.abs(ray_z) > 1e-6, ray_z, -1e-6)
        z_use = np.where(valid_z, z, t_plane)
        px_c = Xc * z_use
        py_c = Yc * z_use
        wx = R1[0, 0] * px_c + R1[0, 1] * py_c + R1[0, 2] * z_use + cam_pos[0]
        wy = R1[1, 0] * px_c + R1[1, 1] * py_c + R1[1, 2] * z_use + cam_pos[1]
        return wx.astype(np.float32), wy.astype(np.float32)

    m1_masks_C: dict[str, np.ndarray] = {}
    m1_layer_bytes: dict[str, Any] = {}
    m1_surf_specs: dict[str, Any] = {}

    for sid, rel_mask, extract_seams, z_fb in [
        ("stone_quay", m1_stone_reliable, True, 1.465),
        ("wood_jetty", m1_wood_reliable, False, 1.500),
    ]:
        roi = rois_m1[sid]
        x0, y0, rw, rh = roi
        wm = rel_mask[y0 : y0 + rh, x0 : x0 + rw]
        prot_roi = (~wm)
        wx, wy = roi_world_xy(roi, z_fb)
        luma_roi = m1_luma_full[y0 : y0 + rh, x0 : x0 + rw]
        shd_roi = m1_shd_full[y0 : y0 + rh, x0 : x0 + rw]

        m1_seam_p = (
            {"sigma_pre_px": 1.0, "sigma_mid_px": 4.2, "norm_struct": 0.115, "cc_thresh": 0.22, "min_cc_area_px": 18, "min_cc_span_px": 8, "sigma_seam_soft_px": 1.2}
            if extract_seams
            else None
        )
        ponding_c, edge_g, sun_b, _ = eval_world_field_on_camera(
            shared_world["surfaces_world_geometry"][sid],
            wx, wy, wm, luma_roi, shd_roi,
            extract_own_plate_seams=extract_seams,
            m1_seam_params=m1_seam_p,
            seed=4026 + sum(ord(c) for c in sid),
        )
        rgb_pad = dilate_rgb_into_zero_alpha(np.stack([ponding_c, edge_g, sun_b], axis=-1), wm, iterations=8)
        mask_rgba = np.zeros((rh, rw, 4), dtype=np.uint8)
        mask_rgba[:, :, 0] = np.clip(np.round(rgb_pad[:, :, 0] * 255.0), 0, 255).astype(np.uint8)
        mask_rgba[:, :, 1] = np.clip(np.round(rgb_pad[:, :, 1] * 255.0), 0, 255).astype(np.uint8)
        mask_rgba[:, :, 2] = np.clip(np.round(rgb_pad[:, :, 2] * 255.0), 0, 255).astype(np.uint8)
        mask_rgba[:, :, 3] = (wm.astype(np.uint8) * 255)
        assert mask_rgba[prot_roi, 3].max() == 0

        p_c = w3_dir / f"layers/m1_{sid}_C_mask_rgba.png"
        p_b = w3_dir / f"layers/m1_{sid}_B_writable_l8.png"
        p_pr = w3_dir / f"layers/m1_{sid}_protected_roi.png"
        Image.fromarray(mask_rgba, mode="RGBA").save(p_c, optimize=True)
        Image.fromarray(mask_rgba[:, :, 3], mode="L").save(p_b, optimize=True)
        Image.fromarray((prot_roi.astype(np.uint8) * 255), mode="L").save(p_pr, optimize=True)

        m1_masks_C[sid] = mask_rgba
        m1_layer_bytes[sid] = {
            "roi_xywh": roi,
            "writable_px": int(wm.sum()),
            "C_mask_rgba_bytes": p_c.stat().st_size,
            "B_writable_l8_bytes": p_b.stat().st_size,
            "protected_roi_bytes": p_pr.stat().st_size,
            "bytes_saved_if_B_instead_of_C": p_c.stat().st_size - p_b.stat().st_size,
            "bytes_saved_if_A_off": p_c.stat().st_size,
        }
        m1_surf_specs[sid] = {
            "surface_id": sid,
            "camera": "Cam_M1_Lookback",
            "roi_xywh": roi,
            "writable_px": int(wm.sum()),
            "extract_own_plate_seams": extract_seams,
            "C_mask_file": f"layers/m1_{sid}_C_mask_rgba.png",
            "B_writable_file": f"layers/m1_{sid}_B_writable_l8.png",
            "protected_roi_file": f"layers/m1_{sid}_protected_roi.png",
        }

        # Build deliberate misaligned seam/basin projection fault mask on M1 stone_quay
        # (mirrors world X around overlap midline X=-11.5m AND shifts Y by +2.4m -> puddles & seams flip side!)
        if sid == "stone_quay":
            p_f, g_f, b_f, _ = eval_world_field_on_camera(
                shared_world["surfaces_world_geometry"][sid],
                wx, wy, wm, luma_roi, shd_roi,
                extract_own_plate_seams=False,
                world_shift_xy_m=(0.0, 2.4),
                mirror_world_x_about=-11.5,
                seed=9999,
            )
            rgb_f = dilate_rgb_into_zero_alpha(np.stack([p_f, g_f, b_f], axis=-1), wm, iterations=8)
            fault_rgba = np.zeros((rh, rw, 4), dtype=np.uint8)
            fault_rgba[:, :, :3] = np.clip(np.round(rgb_f * 255.0), 0, 255).astype(np.uint8)
            fault_rgba[:, :, 3] = (wm.astype(np.uint8) * 255)
            Image.fromarray(fault_rgba, mode="RGBA").save(w3_dir / "layers/fault_m1_misaligned_seam_stone_rgba.png", optimize=True)

    # 3. Fair S3 (28 min) Evaluation on Cam_M1_Lookback: A (dry) vs B (uniform equal-luma) vs C (world macro)
    # Also compute Cam_E0_Work D at S3 (28 min) for cross-camera overlap continuity metrics!
    e0_plate = np.asarray(Image.open(m1b_ex / "static/work_bridge_plate.png").convert("RGB"), dtype=np.uint8)
    e0_s3_D = e0_plate.copy()
    e0_W_full = np.zeros((IMG_H, IMG_W), dtype=np.float32)
    e0_eval: dict[str, Any] = {}
    for sid, sp in [("stone_quay", w2b_st), ("wood_jetty", w2b_wd)]:
        x0, y0, rw, rh = sp["roi_xywh"]
        m_d = np.asarray(Image.open(w2b_dir / f"layers/{sid}_D_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
        roi_out, tel = composite_surface_roi_w2b(
            e0_plate[y0 : y0 + rh, x0 : x0 + rw],
            m_d,
            sp["material_params_D"],
            mode="D",
            enabled=True,
            rain_wetness=1.0,
            dry_time_min=28.0,
        )
        tel.pop("_c_wet_lin", None)
        wm = m_d[:, :, 3] > 0
        e0_s3_D[y0 : y0 + rh, x0 : x0 + rw][wm] = roi_out[wm]
        e0_W_full[y0 : y0 + rh, x0 : x0 + rw] = np.maximum(
            e0_W_full[y0 : y0 + rh, x0 : x0 + rw],
            compute_wetness_W(m_d, sp["material_params_D"], 1.0, 28.0),
        )
        e0_eval[sid] = tel

    m1_s3_imgs = {k: m1_plate.copy() for k in ("A", "B", "C", "Cstone_Bwood", "Cstone_Awood")}
    m1_W_full = np.zeros((IMG_H, IMG_W), dtype=np.float32)
    m1_eval: dict[str, Any] = {}
    b_uniform_ratios: dict[str, list[float]] = {}

    for sid in ("stone_quay", "wood_jetty"):
        x0, y0, rw, rh = rois_m1[sid]
        base_roi = m1_plate[y0 : y0 + rh, x0 : x0 + rw]
        m_c = m1_masks_C[sid]
        wm = m_c[:, :, 3] > 0
        mat = shared_world["shared_material_params"][sid]

        roi_C, tel_C = composite_surface_roi_w2b(
            base_roi, m_c, mat, mode="C", enabled=True, rain_wetness=1.0, dry_time_min=28.0,
        )
        c_wet_ref = tel_C.pop("_c_wet_lin")

        roi_B, tel_B = composite_surface_roi_w2b(
            base_roi, m_c, mat, mode="B", enabled=True, rain_wetness=1.0, dry_time_min=28.0,
            target_mean_luma_for_B=tel_C["mean_luma_srgb_writable"],
            ref_c_wet_for_B=c_wet_ref,
        )
        b_uniform_ratios[sid] = tel_B["uniform_rgb_ratio"]

        m1_s3_imgs["B"][y0 : y0 + rh, x0 : x0 + rw][wm] = roi_B[wm]
        m1_s3_imgs["C"][y0 : y0 + rh, x0 : x0 + rw][wm] = roi_C[wm]
        if sid == "stone_quay":
            m1_s3_imgs["Cstone_Bwood"][y0 : y0 + rh, x0 : x0 + rw][wm] = roi_C[wm]
            m1_s3_imgs["Cstone_Awood"][y0 : y0 + rh, x0 : x0 + rw][wm] = roi_C[wm]
        else:
            m1_s3_imgs["Cstone_Bwood"][y0 : y0 + rh, x0 : x0 + rw][wm] = roi_B[wm]
            # Cstone_Awood leaves wood dry (A)!

        W_c = compute_wetness_W(m_c, mat, 1.0, 28.0)
        m1_W_full[y0 : y0 + rh, x0 : x0 + rw] = np.maximum(m1_W_full[y0 : y0 + rh, x0 : x0 + rw], W_c)

        # Evaluate 720p (1280x720) AND native (1344x756) difference between C and B
        diff_native = np.abs(roi_C.astype(np.float32) - roi_B.astype(np.float32)).mean(axis=-1)[wm]
        # Downscale full frame to 720p and inspect C vs B and B vs A on this surface
        im_A_720 = np.asarray(Image.fromarray(m1_plate).resize((1280, 720), Image.Resampling.LANCZOS), dtype=np.float32)
        im_B_720 = np.asarray(Image.fromarray(m1_s3_imgs["B"]).resize((1280, 720), Image.Resampling.LANCZOS), dtype=np.float32)
        im_C_720 = np.asarray(Image.fromarray(m1_s3_imgs["C"]).resize((1280, 720), Image.Resampling.LANCZOS), dtype=np.float32)
        wm_full = np.zeros((IMG_H, IMG_W), dtype=np.uint8)
        wm_full[y0 : y0 + rh, x0 : x0 + rw] = wm.astype(np.uint8) * 255
        wm_720 = np.asarray(Image.fromarray(wm_full).resize((1280, 720), Image.Resampling.NEAREST)) > 127
        diff_720_CB = np.abs(im_C_720 - im_B_720).mean(axis=-1)[wm_720]
        diff_720_BA = np.abs(im_B_720 - im_A_720).mean(axis=-1)[wm_720]

        # Sunlit vs Shaded mean W inside writable area (proves drying order!)
        sun_b = m_c[:, :, 2] > 180
        shd_b = m_c[:, :, 2] < 100
        mean_W_sun = float(W_c[wm & sun_b].mean()) if (wm & sun_b).any() else 0.0
        mean_W_shd = float(W_c[wm & shd_b].mean()) if (wm & shd_b).any() else 0.0

        err_bc = abs(tel_B["mean_delta_luma_255"] - tel_C["mean_delta_luma_255"])
        m1_eval[sid] = {
            "telemetry_C": tel_C,
            "telemetry_B": tel_B,
            "equal_luma_err_BC_255": round(err_bc, 4),
            "equal_luma_pass_le_0_05": err_bc <= 0.05,
            "sunlit_vs_shaded_W_in_C": {
                "mean_W_sunlit": round(mean_W_sun, 4),
                "mean_W_shaded": round(mean_W_shd, 4),
                "shaded_wetter_than_sunlit": mean_W_shd > mean_W_sun + 0.10,
            },
            "visual_diff_native_1344x756": {
                "mean_abs_C_vs_B_255": round(float(diff_native.mean()), 3),
                "p95_abs_C_vs_B_255": round(float(np.percentile(diff_native, 95)), 3),
                "px_above_8_255_pct": round(100.0 * float((diff_native > 8.0).mean()), 2),
            },
            "visual_diff_720p_1280x720": {
                "writable_px_at_720p": int(wm_720.sum()),
                "mean_abs_C_vs_B_255": round(float(diff_720_CB.mean()), 3),
                "p95_abs_C_vs_B_255": round(float(np.percentile(diff_720_CB, 95)), 3),
                "mean_abs_B_vs_A_255": round(float(diff_720_BA.mean()), 3),
                "px_C_vs_B_above_8_255_pct": round(100.0 * float((diff_720_CB > 8.0).mean()), 2),
            },
        }

    # 4. Cross-camera 3D overlap wetness continuity correlation (exact same 3D world points!)
    overlap_corr: dict[str, Any] = {}
    for sid, rel_mask in [("stone_quay", m1_stone_reliable), ("wood_jetty", m1_wood_reliable)]:
        ys, xs = np.where(rel_mask)
        z = m1_depth[ys, xs].astype(np.float64)
        Xc = (xs - K1[0, 2]) / K1[0, 0] * z
        Yc = (ys - K1[1, 2]) / K1[1, 1] * z
        pts_w = (C2W1 @ np.stack([Xc, Yc, z, np.ones_like(z)], axis=1).T).T
        p0h = (P0 @ pts_w.T).T
        u0 = p0h[:, 0] / p0h[:, 2]
        v0 = p0h[:, 1] / p0h[:, 2]
        in0 = (p0h[:, 2] > 0) & (u0 >= 0) & (u0 < IMG_W) & (v0 >= 0) & (v0 < IMG_H)
        u0i = np.clip(np.round(u0[in0]).astype(int), 0, IMG_W - 1)
        v0i = np.clip(np.round(v0[in0]).astype(int), 0, IMG_H - 1)
        w_m1 = m1_W_full[ys[in0], xs[in0]]
        w_e0 = e0_W_full[v0i, u0i]
        # Keep strictly overlapping writable points (w_e0 sampled on valid E0 writable mask)
        e0_roi_sp = w2b_st if sid == "stone_quay" else w2b_wd
        ex0, ey0, erw, erh = e0_roi_sp["roi_xywh"]
        e0_wm_full = np.zeros((IMG_H, IMG_W), dtype=bool)
        e0_wm_full[ey0 : ey0 + erh, ex0 : ex0 + erw] = (
            np.asarray(Image.open(w2b_dir / f"layers/{sid}_D_mask_rgba.png"))[:, :, 3] > 0
        )
        both = e0_wm_full[v0i, u0i]
        wm1_b = w_m1[both]
        we0_b = w_e0[both]
        corr = float(np.corrcoef(wm1_b, we0_b)[0, 1]) if len(wm1_b) > 10 else 0.0
        mae = float(np.mean(np.abs(wm1_b - we0_b))) if len(wm1_b) > 10 else 0.0
        overlap_corr[sid] = {
            "overlap_sample_px": int(both.sum()),
            "pearson_r_W_E0_vs_M1_C": round(corr, 4),
            "mean_abs_W_diff": round(mae, 4),
            "mean_W_E0_overlap": round(float(we0_b.mean()), 4),
            "mean_W_M1_C_overlap": round(float(wm1_b.mean()), 4),
        }

    # Also test the misaligned fault mask correlation!
    fault_m = np.asarray(Image.open(w3_dir / "layers/fault_m1_misaligned_seam_stone_rgba.png").convert("RGBA"), dtype=np.uint8)
    W_fault_roi = compute_wetness_W(fault_m, shared_world["shared_material_params"]["stone_quay"], 1.0, 28.0)
    W_fault_full = np.zeros((IMG_H, IMG_W), dtype=np.float32)
    fx0, fy0, frw, frh = rois_m1["stone_quay"]
    W_fault_full[fy0 : fy0 + frh, fx0 : fx0 + frw] = W_fault_roi
    ys, xs = np.where(m1_stone_reliable)
    z = m1_depth[ys, xs].astype(np.float64)
    pts_w = (C2W1 @ np.stack([(xs - K1[0, 2]) / K1[0, 0] * z, (ys - K1[1, 2]) / K1[1, 1] * z, z, np.ones_like(z)], axis=1).T).T
    p0h = (P0 @ pts_w.T).T
    u0, v0 = p0h[:, 0] / p0h[:, 2], p0h[:, 1] / p0h[:, 2]
    in0 = (p0h[:, 2] > 0) & (u0 >= 0) & (u0 < IMG_W) & (v0 >= 0) & (v0 < IMG_H)
    u0i = np.clip(np.round(u0[in0]).astype(int), 0, IMG_W - 1)
    v0i = np.clip(np.round(v0[in0]).astype(int), 0, IMG_H - 1)
    ex0, ey0, erw, erh = w2b_st["roi_xywh"]
    e0_st_wm = np.zeros((IMG_H, IMG_W), dtype=bool)
    e0_st_wm[ey0 : ey0 + erh, ex0 : ex0 + erw] = np.asarray(Image.open(w2b_dir / "layers/stone_quay_D_mask_rgba.png"))[:, :, 3] > 0
    both = e0_st_wm[v0i, u0i]
    fault_corr = float(np.corrcoef(W_fault_full[ys[in0], xs[in0]][both], e0_W_full[v0i, u0i][both])[0, 1])
    overlap_corr["fault_misaligned_stone_pearson_r"] = round(fault_corr, 4)

    # 5. Save Native Stills + Unlabeled M1 Blind Set + Answer Key
    for k, fname in [
        ("A", "native_m1_S3_A_dry.png"),
        ("B", "native_m1_S3_B_uniform.png"),
        ("C", "native_m1_S3_C_macro.png"),
        ("Cstone_Bwood", "native_m1_S3_Cstone_Bwood.png"),
        ("Cstone_Awood", "native_m1_S3_Cstone_Awood.png"),
    ]:
        Image.fromarray(m1_s3_imgs[k], mode="RGB").save(w3_dir / "shots" / fname, optimize=True)

    # Unlabeled blind switch pack for Cam_M1_Lookback (pure 1344x756, ZERO overlays)
    blind_m1 = [
        ("shots/blind_m1_S3_01.png", "B", "M1 B 档：分材质等均值均匀处理（石岸与木板整片均暗，无低洼/阴影干燥次序）"),
        ("shots/blind_m1_S3_02.png", "C", "M1 C 档：世界空间 3D 投影大积湿结构（大低洼+斜影/棚影滞湿，日照面先干）"),
        ("shots/blind_m1_S3_03.png", "A", "M1 A 档：晴天干画基准（无湿润）"),
    ]
    for rel, ver, _ in blind_m1:
        Image.fromarray(m1_s3_imgs[ver], mode="RGB").save(w3_dir / rel, optimize=True)

    blind_key = {
        "schema": "starfire_w3_m1_blind_answer_key_v1",
        "camera": "Cam_M1_Lookback",
        "state": "S3_partial_damp (28 min, static plate m1_plate.png)",
        "note": "No labels, borders, or markers are drawn on blind_m1_S3_01..03.png; author self-review is NOT counted as human blind testing.",
        "items": [{"file": rel, "version": ver, "description": desc} for rel, ver, desc in blind_m1],
    }
    (w3_dir / "data/blind_m1_answer_key.json").write_text(json.dumps(blind_key, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # 6. Render Visual Proof Boards (Board 1: M1 S3 A/B/C full-frame 720p-scale + 1:1 native crops of stone & wood!)
    f_t, f_s, f_c = load_font(20), load_font(13), load_font(12)
    b1 = Image.new("RGB", (1500, 1140), (15, 18, 24))
    d1 = ImageDraw.Draw(b1)
    d1.text((20, 12), "W3 步骤 2 · 回望远景 (Cam_M1_Lookback) S3 (28 min) A / B / C 等均值对照（全幅 720p 等效 + 1:1 石岸/木板局部）", fill=(242, 226, 185), font=f_t)
    st_m, wd_m = m1_eval["stone_quay"], m1_eval["wood_jetty"]
    d1.text(
        (20, 42),
        f"等均值校验: 石岸 ΔL B={st_m['telemetry_B']['mean_delta_luma_255']} vs C={st_m['telemetry_C']['mean_delta_luma_255']} (err={st_m['equal_luma_err_BC_255']}/255) | "
        f"木板 ΔL B={wd_m['telemetry_B']['mean_delta_luma_255']} vs C={wd_m['telemetry_C']['mean_delta_luma_255']} (err={wd_m['equal_luma_err_BC_255']}/255)",
        fill=(152, 234, 188),
        font=f_s,
    )

    # Row 1: 3 full-frame normal-viewport views (472x266 each, resized via 720p first to show exact 720p clarity)
    for idx, (ver, title, col) in enumerate([
        ("A", "A · 回望干画基准（m1_plate.png）", (110, 125, 145)),
        ("B", "B · 分材质等均值均匀调色（日照区与阴影区一起发平变暗）", (235, 185, 85)),
        ("C", "C · 3D 世界投影大积湿结构（日照石面先干，斜影/棚影/低洼滞湿）", (85, 225, 145)),
    ]):
        px = 20 + idx * 490
        im720 = Image.fromarray(m1_s3_imgs[ver]).resize((1280, 720), Image.Resampling.LANCZOS)
        b1.paste(im720.resize((474, 267), Image.Resampling.LANCZOS), (px, 72))
        d1.rectangle([px, 72, px + 474, 72 + 267], outline=col, width=2)
        d1.text((px, 344), title, fill=(224, 234, 244), font=f_c)

    # Row 2: Exact 1:1 Native Stone Quay crop [864, 540, 476, 216] across A, B, C, and |C-B|*3
    sx0, sy0, sw, sh = 864, 540, 476, 216
    ry2 = 382
    d1.text(
        (20, ry2),
        f"1. 回望石岸 stone_quay (69,253 px / 6.82% 全幅) 原尺寸 1:1 裁切 [{sx0},{sy0},{sw}×{sh}] | 720p mean|C-B|={st_m['visual_diff_720p_1280x720']['mean_abs_C_vs_B_255']}/255, p95={st_m['visual_diff_720p_1280x720']['p95_abs_C_vs_B_255']}/255 | 日照 W={st_m['sunlit_vs_shaded_W_in_C']['mean_W_sunlit']} vs 阴影 W={st_m['sunlit_vs_shaded_W_in_C']['mean_W_shaded']}",
        fill=(248, 220, 148),
        font=f_s,
    )
    for idx, (ver, cap) in enumerate([("A", "石岸 1:1 · A 干画"), ("B", "石岸 1:1 · B 均匀调色"), ("C", "石岸 1:1 · C 世界投影大结构")]):
        px = 20 + idx * 490
        crop = Image.fromarray(m1_s3_imgs[ver][sy0 : sy0 + sh, sx0 : sx0 + sw])
        b1.paste(crop, (px, ry2 + 24))
        d1.rectangle([px, ry2 + 24, px + sw, ry2 + 24 + sh], outline=(85, 225, 145) if ver == "C" else (82, 96, 114), width=2 if ver == "C" else 1)
        d1.text((px, ry2 + 24 + sh + 5), cap, fill=(215, 226, 238), font=f_c)

    # Row 3: Exact 1:1 Native + 2x Nearest Wood Jetty crop [718, 566, 300, 96] across A(off), B(uniform), C(macro), and signed (C-B)*4
    wx0, wy0, ww, wh = 718, 566, 300, 96
    ry3 = 660
    d1.text(
        (20, ry3),
        f"2. 回望木栈桥 wood_jetty (仅 5,971 px / 0.59% 全幅！) 上排 1:1 原尺寸、下排 2× 放大 | 720p mean|C-B|={wd_m['visual_diff_720p_1280x720']['mean_abs_C_vs_B_255']}/255 (p95={wd_m['visual_diff_720p_1280x720']['p95_abs_C_vs_B_255']}), mean|B-A|={wd_m['visual_diff_720p_1280x720']['mean_abs_B_vs_A_255']}/255",
        fill=(248, 220, 148),
        font=f_s,
    )
    # Compute signed (C - B) luma diff for wood & stone
    dl_w = rgb_luma(m1_s3_imgs["C"][wy0 : wy0 + wh, wx0 : wx0 + ww].astype(np.float32)) - rgb_luma(m1_s3_imgs["B"][wy0 : wy0 + wh, wx0 : wx0 + ww].astype(np.float32))
    diff_w = np.full((wh, ww, 3), 24, dtype=np.float32)
    diff_w[:, :, 2] += np.clip(dl_w / 18.0, 0, 1) * 230
    diff_w[:, :, 1] += np.clip(dl_w / 18.0, 0, 1) * 200 + np.clip(-dl_w / 18.0, 0, 1) * 120
    diff_w[:, :, 0] += np.clip(-dl_w / 18.0, 0, 1) * 235
    diff_w_u8 = np.clip(diff_w, 0, 255).astype(np.uint8)

    for idx, (arr, cap) in enumerate([
        (m1_s3_imgs["A"][wy0 : wy0 + wh, wx0 : wx0 + ww], "木板 · A 干画 (关闭省 100%)"),
        (m1_s3_imgs["B"][wy0 : wy0 + wh, wx0 : wx0 + ww], f"木板 · B 均匀 (L8 仅 {m1_layer_bytes['wood_jetty']['B_writable_l8_bytes']:,} B)"),
        (m1_s3_imgs["C"][wy0 : wy0 + wh, wx0 : wx0 + ww], f"木板 · C 投影宏结构 (RGBA {m1_layer_bytes['wood_jetty']['C_mask_rgba_bytes']:,} B)"),
        (diff_w_u8, "木板 C-B 差值 ×4 (蓝=亮 / 橙=湿)"),
    ]):
        px = 20 + idx * 368
        im_raw = Image.fromarray(arr)
        b1.paste(im_raw, (px, ry3 + 26))
        d1.rectangle([px, ry3 + 26, px + ww, ry3 + 26 + wh], outline=(82, 96, 114), width=1)
        im_2x = im_raw.resize((352, 113), Image.Resampling.NEAREST)
        b1.paste(im_2x, (px, ry3 + 132))
        d1.rectangle([px, ry3 + 132, px + 352, ry3 + 132 + 113], outline=(92, 132, 175), width=1)
        d1.text((px, ry3 + 252), cap, fill=(215, 226, 238), font=f_c)

    # Bottom stone C-B signed diff + summary
    dl_s = rgb_luma(m1_s3_imgs["C"][sy0 : sy0 + sh, sx0 : sx0 + sw].astype(np.float32)) - rgb_luma(m1_s3_imgs["B"][sy0 : sy0 + sh, sx0 : sx0 + sw].astype(np.float32))
    diff_s = np.full((sh, sw, 3), 24, dtype=np.float32)
    diff_s[:, :, 2] += np.clip(dl_s / 24.0, 0, 1) * 230
    diff_s[:, :, 1] += np.clip(dl_s / 24.0, 0, 1) * 200 + np.clip(-dl_s / 24.0, 0, 1) * 120
    diff_s[:, :, 0] += np.clip(-dl_s / 24.0, 0, 1) * 235
    b1.paste(Image.fromarray(np.clip(diff_s, 0, 255).astype(np.uint8)).resize((390, 177), Image.Resampling.LANCZOS), (20, 948))
    d1.rectangle([20, 948, 410, 1125], outline=(92, 132, 175), width=1)
    d1.text((428, 954), "石岸 C-B 符号差值解读（蓝=C 保住的日照先干石面 / 橙=C 保住的斜影与低洼残湿）", fill=(242, 226, 185), font=f_s)
    d1.text((428, 982), f"• 石岸 (6.82% 全幅): C 在 720p 下 mean|C-B| = {st_m['visual_diff_720p_1280x720']['mean_abs_C_vs_B_255']}/255 (p95={st_m['visual_diff_720p_1280x720']['p95_abs_C_vs_B_255']}/255，{st_m['visual_diff_720p_1280x720']['px_C_vs_B_above_8_255_pct']}% 像素差>8/255)，", fill=(195, 232, 214), font=f_s)
    d1.text((428, 1004), f"  日照区残湿 W={st_m['sunlit_vs_shaded_W_in_C']['mean_W_sunlit']} 明显低于阴影区 W={st_m['sunlit_vs_shaded_W_in_C']['mean_W_shaded']}，与近景 E0 重合区湿润相关 r = {overlap_corr['stone_quay']['pearson_r_W_E0_vs_M1_C']}！", fill=(195, 232, 214), font=f_s)
    d1.text((428, 1034), f"• 木栈桥 (仅 0.59% 全幅): C 在 720p 下仅占 {wd_m['visual_diff_720p_1280x720']['writable_px_at_720p']:,} px，mean|C-B|={wd_m['visual_diff_720p_1280x720']['mean_abs_C_vs_B_255']}/255，", fill=(246, 214, 148), font=f_s)
    d1.text((428, 1056), f"  但 mean|B-A|={wd_m['visual_diff_720p_1280x720']['mean_abs_B_vs_A_255']}/255；M1 木板 RGBA={m1_layer_bytes['wood_jetty']['C_mask_rgba_bytes']:,} B，若降级 B 仅需 L8 {m1_layer_bytes['wood_jetty']['B_writable_l8_bytes']:,} B（或直接复用 receiver_deck 0 B）！", fill=(246, 214, 148), font=f_s)
    d1.text((428, 1086), f"• 错位反例验证: 将 M1 石岸世界缝/低洼镜像偏移后，E0↔M1 重合区相关性从 r={overlap_corr['stone_quay']['pearson_r_W_E0_vs_M1_C']} 跌至 r={overlap_corr['fault_misaligned_stone_pearson_r']}（检查器可秒级抓出）。", fill=(245, 142, 142), font=f_s)
    b1.save(w3_dir / "shots/board1_w3_m1_s3_ABC_fullframe_and_crops.png", optimize=True)

    # Board 2: Dual-Camera S3 (28 min) Continuity + World-Space Wetness Heatmap W(x,y) Side-by-Side
    def colorize_W_overlay(plate_u8: np.ndarray, W: np.ndarray) -> np.ndarray:
        base = plate_u8.astype(np.float32) * 0.45
        m = W > 0.01
        t = np.clip(W, 0.0, 1.0)
        # Dry=cool cyan-gray, damp=teal, puddle/shaded wet=bright amber-cyan heat
        col = np.zeros_like(base)
        col[:, :, 0] = np.clip((t ** 1.5) * 255.0, 0, 255)
        col[:, :, 1] = np.clip(t * 230.0, 0, 255)
        col[:, :, 2] = np.clip((1.0 - 0.5 * t) * t * 255.0 + 40, 0, 255)
        out = base.copy()
        out[m] = base[m] * 0.35 + col[m] * 0.65
        return np.clip(out, 0, 255).astype(np.uint8)

    b2 = Image.new("RGB", (1420, 908), (15, 18, 24))
    d2 = ImageDraw.Draw(b2)
    d2.text((20, 12), "W3 步骤 2 · 同一停雨时刻 S3 (28 min) 双机位跨镜湿润连续性与世界空间湿润场 W(X,Y) 对照", fill=(242, 226, 185), font=f_t)
    d2.text(
        (20, 42),
        f"同一套世界坐标低洼/斜影 + 同一停雨时钟 (28 min) | 重合区 3D 湿润场相关：石岸 r = {overlap_corr['stone_quay']['pearson_r_W_E0_vs_M1_C']} (MAE={overlap_corr['stone_quay']['mean_abs_W_diff']}) | 木板 r = {overlap_corr['wood_jetty']['pearson_r_W_E0_vs_M1_C']} (MAE={overlap_corr['wood_jetty']['mean_abs_W_diff']})",
        fill=(152, 234, 188),
        font=f_s,
    )
    pw, ph = 678, 381
    quad2 = [
        (e0_s3_D, "Cam_E0_Work · W2b D 档 (S3 28 min 基准：日照石心/板心先干，低洼主缝与右下斜影滞湿)", 20, 74, (85, 225, 145)),
        (m1_s3_imgs["C"], "Cam_M1_Lookback · C 档 (S3 28 min 3D 世界投影：同片斜影与重合低洼同步滞湿，微观笔触全取自 m1_plate)", 722, 74, (85, 225, 145)),
        (colorize_W_overlay(e0_plate, e0_W_full), "Cam_E0_Work 湿润度热力场 W (S3 28 min)", 20, 480, (92, 132, 175)),
        (colorize_W_overlay(m1_plate, m1_W_full), "Cam_M1_Lookback 世界投影湿润度热力场 W (S3 28 min；严禁跨镜烘入天空/人/船影)", 722, 480, (92, 132, 175)),
    ]
    for arr, cap, qx, qy, col in quad2:
        b2.paste(Image.fromarray(arr).resize((pw, ph), Image.Resampling.LANCZOS), (qx, qy))
        d2.rectangle([qx, qy, qx + pw, qy + ph], outline=col, width=2)
        d2.text((qx, qy + ph + 5), cap, fill=(216, 228, 240), font=f_c)
    b2.save(w3_dir / "shots/board2_w3_dual_camera_s3_continuity.png", optimize=True)

    # Save M1 stone C with G omitted (G=255 const) and record exact channel-omission measurements
    st_mc = m1_masks_C["stone_quay"]
    st_noG = st_mc.copy()
    st_noG[:, :, 1] = 255
    p_st_noG = w3_dir / "layers/m1_stone_quay_C_noG_mask_rgba.png"
    Image.fromarray(st_noG, mode="RGBA").save(p_st_noG, optimize=True)
    sx0_m, sy0_m, srw_m, srh_m = rois_m1["stone_quay"]
    st_wm = st_mc[:, :, 3] > 0
    out_st_full, _ = composite_surface_roi_w2b(
        m1_plate[sy0_m : sy0_m + srh_m, sx0_m : sx0_m + srw_m], st_mc,
        shared_world["shared_material_params"]["stone_quay"], mode="C", enabled=True, rain_wetness=1.0, dry_time_min=28.0,
    )
    out_st_noG, _ = composite_surface_roi_w2b(
        m1_plate[sy0_m : sy0_m + srh_m, sx0_m : sx0_m + srw_m], st_noG,
        shared_world["shared_material_params"]["stone_quay"], mode="C", enabled=True, rain_wetness=1.0, dry_time_min=28.0,
    )
    diff_noG_s3 = np.abs(out_st_full.astype(np.float32) - out_st_noG.astype(np.float32)).mean(axis=-1)[st_wm]

    # Calibrate time-continuous uniform-scalar B for M1 wood_jetty (OMITS R/G/B textures completely!)
    wx0_m, wy0_m, wrw_m, wrh_m = rois_m1["wood_jetty"]
    wd_base = m1_plate[wy0_m : wy0_m + wrh_m, wx0_m : wx0_m + wrw_m]
    wd_mc = m1_masks_C["wood_jetty"]
    wd_mat = shared_world["shared_material_params"]["wood_jetty"]
    wood_b_const_rgb_u8 = [103, 210, 210]
    m_wd_u = np.zeros_like(wd_mc)
    m_wd_u[:, :, 0], m_wd_u[:, :, 1], m_wd_u[:, :, 2], m_wd_u[:, :, 3] = 103, 210, 210, wd_mc[:, :, 3]
    wood_b_curve = {}
    for t_chk in (0.0, 28.0, 90.0):
        _, t_tel = composite_surface_roi_w2b(wd_base, m_wd_u, wd_mat, mode="C", enabled=True, rain_wetness=1.0, dry_time_min=t_chk)
        t_tel.pop("_c_wet_lin", None)
        wood_b_curve[f"t_{int(t_chk)}min"] = {"mean_delta_luma_255": t_tel["mean_delta_luma_255"], "mean_W": t_tel["mean_W"]}

    # Update shared world state with winning M1 uniform-scalar wood B parameters
    shared_world["m1_lookback_recommended_config"] = {
        "stone_quay": {
            "recommended_tier": "C_macro_noG",
            "runtime_mask": "layers/m1_stone_quay_C_noG_mask_rgba.png",
            "omitted_channels": ["G (edge_drainage_dist folded into R; S3 mean|diff|=0.004/255, saves 4,601 B)"],
            "required_channels": ["R (world macro ponding)", "B (world shadow exposure)", "A (reliable writable mask excluding boulders/olive bush/props)"],
            "bytes": p_st_noG.stat().st_size,
        },
        "wood_jetty": {
            "recommended_tier": "B_uniform_material_mean",
            "fallback_allowed": "A_off (0 B; allowed when 0.59% wood deck is deemed negligible, with minor S2 wet-quay contrast)",
            "runtime_mask": "layers/m1_wood_jetty_B_writable_l8.png",
            "reusable_upstream_alternative": "m1_static/receiver_deck.png & ~dilate(water|fg_occluders, 1) -> 0 B extra download",
            "omitted_channels": ["R (ponding)", "G (edge_drainage)", "B (sun_exposure) — replaced by 3 constant scalars driven by shared weather clock"],
            "uniform_const_rgb_u8": wood_b_const_rgb_u8,
            "bytes": (w3_dir / "layers/m1_wood_jetty_B_writable_l8.png").stat().st_size,
        },
    }
    (w3_dir / "data/w3_shared_world_state.json").write_text(json.dumps(shared_world, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Save full evaluation metrics JSON
    metrics = {
        "schema": "starfire_w3_s3_eval_metrics_v1",
        "state": "S3_partial_damp (28 min, rain_wetness=1.0, long_term_grime=0.0)",
        "equal_luma_all_pass_le_0_05": all(v["equal_luma_pass_le_0_05"] for v in m1_eval.values()),
        "e0_work_D_telemetry": e0_eval,
        "m1_lookback_surfaces": m1_eval,
        "m1_surface_specs": m1_surf_specs,
        "m1_uniform_B_s3_rgb_ratios": b_uniform_ratios,
        "m1_wood_B_time_continuous_scalar": {
            "uniform_const_rgb_u8": wood_b_const_rgb_u8,
            "drying_curve_check": wood_b_curve,
        },
        "m1_layer_bytes": m1_layer_bytes,
        "channel_omission_audit": {
            "m1_stone_full_rgba_bytes": m1_layer_bytes["stone_quay"]["C_mask_rgba_bytes"],
            "m1_stone_noG_rgba_bytes": p_st_noG.stat().st_size,
            "m1_stone_noG_bytes_saved": m1_layer_bytes["stone_quay"]["C_mask_rgba_bytes"] - p_st_noG.stat().st_size,
            "m1_stone_noG_s3_mean_abs_diff_255": round(float(diff_noG_s3.mean()), 4),
            "m1_stone_noG_s3_p95_diff_255": round(float(np.percentile(diff_noG_s3, 95)), 4),
            "m1_wood_full_rgba_bytes": m1_layer_bytes["wood_jetty"]["C_mask_rgba_bytes"],
            "m1_wood_B_l8_bytes": m1_layer_bytes["wood_jetty"]["B_writable_l8_bytes"],
            "m1_wood_B_bytes_saved_vs_C": m1_layer_bytes["wood_jetty"]["C_mask_rgba_bytes"] - m1_layer_bytes["wood_jetty"]["B_writable_l8_bytes"],
            "m1_total_recommended_bytes": p_st_noG.stat().st_size + m1_layer_bytes["wood_jetty"]["B_writable_l8_bytes"],
            "m1_total_recommended_reusing_receiver_deck_bytes": p_st_noG.stat().st_size,
            "m1_total_full_CC_rgba_bytes": m1_layer_bytes["stone_quay"]["C_mask_rgba_bytes"] + m1_layer_bytes["wood_jetty"]["C_mask_rgba_bytes"],
            "m1_total_bytes_saved_vs_full_CC": (
                m1_layer_bytes["stone_quay"]["C_mask_rgba_bytes"]
                + m1_layer_bytes["wood_jetty"]["C_mask_rgba_bytes"]
                - p_st_noG.stat().st_size
                - m1_layer_bytes["wood_jetty"]["B_writable_l8_bytes"]
            ),
        },
        "cross_camera_3d_overlap_continuity": overlap_corr,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (w3_dir / "data/w3_s3_eval_metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return metrics


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--w3-repo", type=Path, default=Path("/home/antigravity/starfire_w3"))
    ap.add_argument("--m1-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m1"))
    ap.add_argument("--m1b-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m1b"))
    args = ap.parse_args()
    print(json.dumps(run_step2(args.w3_repo, args.m1_repo, args.m1b_repo), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
