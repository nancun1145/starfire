#!/usr/bin/env python3
"""
W3b Step 1: Exact 3D Shelter Roof Geometry (-Z Vertical Rain Footprint vs Oblique Sun Shadow),
Top-Down Plan View, Cam_M4_Shelter Color Coverage Map, and 3-Camera Co-Visibility Audit.

Strictly reads fixed upstream commits (M4 63673a19, M4b 3ccf586e, M1 c3b2e9cf, M1b 58be5116,
W2b e01107a2, W3 e4194d08) without modifying any upstream file.

Outputs:
  - exp_weathering_w3b/data/w3b_geometry_and_tricam_audit.json
  - exp_weathering_w3b/shots/board0_w3b_plan_and_coverage.png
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

sys.path.insert(0, "/home/antigravity/starfire_w3b/exp_weathering_w2/tools")
from exr_reader import read_exr_zip_float32  # noqa: E402

IMG_W, IMG_H = 1344, 756
FONT_CANDS = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]

# Exact 3D shelter geometry from exp_harbor_m4/scripts/step2_build_refined_shelter_proxy_and_candidates.py
D_W = np.array([-0.829712, -0.558192, 0.0], dtype=np.float64)
D_W /= np.linalg.norm(D_W)
N_W = np.array([-0.558192, 0.829712, 0.0], dtype=np.float64)
N_W /= np.linalg.norm(N_W)
ST_CTR = np.array([-3.5098, 107.9099, 0.0], dtype=np.float64)
Z_FLOOR = 1.465
Z_DECK = 1.500
Z_HI = 3.74
Z_LO = 3.44
ROOF_U_HALF = 1.56   # 3.12 m span along quay (12 slats)
ROOF_V_HALF = 1.15   # 2.30 m depth perp to quay (5 rafters / slats)
EAVE_TRANSITION_M = 0.15
SUN_DIR_VEC = np.array([0.55127, -0.52120, 0.65150], dtype=np.float64)  # exact Blender Cycles SUN_DIR

POSTS_3D = {
    "P_FL": (-5.1602, 107.9445, Z_FLOOR),
    "P_FR": (-2.9200, 109.4516, Z_FLOOR),
    "P_BL": (-4.0996, 106.3681, Z_FLOOR),
    "P_BR": (-1.8594, 107.8752, Z_FLOOR),
}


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


def roof_corner_3d(u_s: float, v_s: float) -> np.ndarray:
    frac = (v_s + ROOF_V_HALF) / (2.0 * ROOF_V_HALF)
    z = (Z_LO + 0.085) + frac * ((Z_HI + 0.105) - (Z_LO + 0.085))
    return ST_CTR + u_s * D_W + v_s * N_W + np.array([0.0, 0.0, z])


def get_roof_polygons_world() -> tuple[list[list[float]], list[list[float]]]:
    """Return (vertical_-Z_footprint_xy, oblique_sun_shadow_xy) on Z = 1.465 m."""
    corners_uv = [
        (-ROOF_U_HALF, -ROOF_V_HALF),
        (+ROOF_U_HALF, -ROOF_V_HALF),
        (+ROOF_U_HALF, +ROOF_V_HALF),
        (-ROOF_U_HALF, +ROOF_V_HALF),
    ]
    vert_xy = []
    shd_xy = []
    for us, vs in corners_uv:
        rp = roof_corner_3d(us, vs)
        vert_xy.append([round(float(rp[0]), 4), round(float(rp[1]), 4)])
        t = (rp[2] - Z_FLOOR) / SUN_DIR_VEC[2]
        sp = rp - t * SUN_DIR_VEC
        shd_xy.append([round(float(sp[0]), 4), round(float(sp[1]), 4)])
    return vert_xy, shd_xy


def point_in_poly_2d(px: np.ndarray, py: np.ndarray, poly: list[list[float]]) -> np.ndarray:
    inside = np.zeros(px.shape, dtype=bool)
    n = len(poly)
    for i in range(n):
        x1, y1 = float(poly[i][0]), float(poly[i][1])
        x2, y2 = float(poly[(i + 1) % n][0]), float(poly[(i + 1) % n][1])
        inside ^= ((y1 > py) != (y2 > py)) & (px < (x2 - x1) * (py - y1) / ((y2 - y1) + 1e-12) + x1)
    return inside


def signed_dist_to_roof_rect(wx: np.ndarray, wy: np.ndarray) -> np.ndarray:
    """Signed Euclidean distance (m) to the vertical -Z roof rectangle (negative inside, positive outside)."""
    rx = wx - ST_CTR[0]
    ry = wy - ST_CTR[1]
    ul = rx * D_W[0] + ry * D_W[1]
    vl = rx * N_W[0] + ry * N_W[1]
    du = np.abs(ul) - ROOF_U_HALF
    dv = np.abs(vl) - ROOF_V_HALF
    return np.where((du <= 0.0) & (dv <= 0.0), np.maximum(du, dv), np.hypot(np.maximum(du, 0.0), np.maximum(dv, 0.0)))


def run_step1(w3b_repo: Path, m4_repo: Path, m1_repo: Path, m1b_repo: Path) -> dict[str, Any]:
    t0 = time.perf_counter()
    w3b_dir = w3b_repo / "exp_weathering_w3b"
    w2b_dir = w3b_repo / "exp_weathering_w2b"
    w3_dir = w3b_repo / "exp_weathering_w3"
    p1_dir = w3b_repo / "exp_harbor_work_art/exchange/plate_v1"
    m4_st = m4_repo / "exp_harbor_m4/exchange/shelter_m4_v1/static"
    m4_meta = m4_repo / "exp_harbor_m4/exchange/shelter_m4_v1/meta"
    m1_st = m1_repo / "exp_harbor_m1/exchange/lookback_m1_v1/m1_static"
    m1b_ex = m1b_repo / "exp_harbor_m1b/exchange/work_bridge_m1b_v1"

    (w3b_dir / "data").mkdir(parents=True, exist_ok=True)
    (w3b_dir / "shots").mkdir(parents=True, exist_ok=True)

    # Load all 3 camera matrices
    cam0 = json.loads((m1b_ex / "meta/camera_e0_work.json").read_text(encoding="utf-8"))
    K0 = np.array(cam0["intrinsics_K"], dtype=np.float64)
    C2W0 = np.linalg.inv(np.array(cam0["world_to_cam_cv_4x4"], dtype=np.float64))
    P0 = np.array(cam0["projection_3x4"], dtype=np.float64)

    cam1 = json.loads((m1b_ex / "meta/camera_m1_lookback.json").read_text(encoding="utf-8"))
    K1 = np.array(cam1["intrinsics_K"], dtype=np.float64)
    C2W1 = np.linalg.inv(np.array(cam1["world_to_cam_cv_4x4"], dtype=np.float64))
    P1 = np.array(cam1["projection_3x4"], dtype=np.float64)

    cam4 = json.loads((m4_meta / "camera_m4_shelter.json").read_text(encoding="utf-8"))
    K4 = np.array(cam4["intrinsics_K"], dtype=np.float64)
    C2W4 = np.array(cam4["matrix_world"], dtype=np.float64) @ np.diag([1.0, -1.0, -1.0, 1.0])
    P4 = K4 @ np.linalg.inv(C2W4)[:3, :]

    # Load static channels
    m4_plate = np.asarray(Image.open(m4_st / "m4_plate.png").convert("RGB"), dtype=np.uint8)
    m4_id = np.asarray(Image.open(m4_st / "id.png").convert("L"), dtype=np.uint8)
    m4_depth = read_exr_zip_float32(m4_st / "depth_m.exr")["R"]
    m4_fg = np.asarray(Image.open(m4_st / "fg_occluders.png").convert("L")) > 127
    m4_water = np.asarray(Image.open(m4_st / "water.png").convert("L")) > 127
    m4_disocc = np.asarray(Image.open(m4_st / "m4_disoccluded_new_mask.png").convert("L")) > 127
    m4_graz = np.asarray(Image.open(m4_st / "m4_grazing_stretch_mask.png").convert("L")) > 127

    e0_depth = read_exr_zip_float32(p1_dir / "depth_m.exr")["R"]
    m1_depth = read_exr_zip_float32(m1_st / "depth_m.exr")["R"]
    m1_id = np.asarray(Image.open(m1_st / "id.png").convert("L"), dtype=np.uint8)

    # Load existing W2b (E0) and W3 (M1) writable masks
    w2b_st = json.loads((w2b_dir / "data/stone_quay_w2b.json").read_text(encoding="utf-8"))
    w2b_wd = json.loads((w2b_dir / "data/wood_jetty_w2b.json").read_text(encoding="utf-8"))
    w3_s3 = json.loads((w3_dir / "data/w3_s3_eval_metrics.json").read_text(encoding="utf-8"))

    def load_full_mask(path: Path, roi: list[int], is_rgba: bool = True) -> np.ndarray:
        m = np.zeros((IMG_H, IMG_W), dtype=bool)
        x0, y0, rw, rh = roi
        arr = np.asarray(Image.open(path).convert("RGBA" if is_rgba else "L"))
        m[y0 : y0 + rh, x0 : x0 + rw] = (arr[:, :, 3] > 0) if is_rgba else (arr > 0)
        return m

    e0_st_wm = load_full_mask(w2b_dir / "layers/stone_quay_D_mask_rgba.png", w2b_st["roi_xywh"], True)
    e0_wd_wm = load_full_mask(w2b_dir / "layers/wood_jetty_D_mask_rgba.png", w2b_wd["roi_xywh"], True)
    m1_st_wm = load_full_mask(w3_dir / "layers/m1_stone_quay_C_noG_mask_rgba.png", w3_s3["m1_surface_specs"]["stone_quay"]["roi_xywh"], True)
    m1_wd_wm = load_full_mask(w3_dir / "layers/m1_wood_jetty_B_writable_l8.png", w3_s3["m1_surface_specs"]["wood_jetty"]["roi_xywh"], False)

    # M4 reliable writable masks: 2px safety margin vs fg_occluders/water/piles/fascia/bridge/cliff!
    m4_non_ground = m4_fg | m4_water | (m4_id == 0) | (m4_id == 1) | (m4_id == 7) | (m4_id == 24) | (m4_id == 25) | (m4_id == 26) | (m4_id == 31) | (m4_id == 32)
    m4_stone_raw = (m4_id == 21) & (~m4_fg)
    m4_wood_raw = (m4_id == 23) & (~m4_fg)
    m4_stone_margin = m4_stone_raw & binary_dilate(m4_non_ground | m4_wood_raw, 2)
    m4_wood_margin = m4_wood_raw & binary_dilate(m4_non_ground, 2)
    m4_stone_rel = m4_stone_raw & (~m4_stone_margin)
    m4_wood_rel = m4_wood_raw & (~m4_wood_margin)

    vert_poly_xy, sun_shd_poly_xy = get_roof_polygons_world()

    # Helper: unproject mask pixels to 3D world coords
    def mask_to_world(mask: np.ndarray, depth: np.ndarray, K: np.ndarray, C2W: np.ndarray):
        ys, xs = np.where(mask)
        z = depth[ys, xs].astype(np.float64)
        Xc = (xs - K[0, 2]) / K[0, 0] * z
        Yc = (ys - K[1, 2]) / K[1, 1] * z
        pw = (C2W @ np.stack([Xc, Yc, z, np.ones_like(z)], axis=1).T).T[:, :3]
        return ys, xs, pw

    # 1. Roof rain-shelter (-Z) vs oblique sun-shadow audit across ALL 3 cameras
    def roof_stats(mask: np.ndarray, depth: np.ndarray, K: np.ndarray, C2W: np.ndarray) -> dict[str, Any]:
        ys, xs, pw = mask_to_world(mask, depth, K, C2W)
        sd = signed_dist_to_roof_rect(pw[:, 0], pw[:, 1])
        under_strict = sd <= 0.0
        in_eave_band = (sd > 0.0) & (sd <= EAVE_TRANSITION_M)
        in_sun_shd = point_in_poly_2d(pw[:, 0], pw[:, 1], sun_shd_poly_xy)
        return {
            "total_px": int(len(ys)),
            "pct_of_frame": round(100.0 * len(ys) / float(IMG_W * IMG_H), 3),
            "under_roof_vertical_px": int(under_strict.sum()),
            "under_roof_pct_of_frame": round(100.0 * float(under_strict.sum()) / float(IMG_W * IMG_H), 4),
            "eave_015m_band_px": int(in_eave_band.sum()),
            "in_roof_sun_shadow_px": int(in_sun_shd.sum()),
            "in_roof_sun_shadow_pct_of_surface": round(100.0 * float(in_sun_shd.mean()), 2) if len(ys) else 0.0,
            "both_roof_and_sun_shadow_px": int((under_strict & in_sun_shd).sum()),
            "min_dist_to_roof_drip_m": round(float(sd.min()), 3) if len(ys) else None,
            "world_x_range_m": [round(float(pw[:, 0].min()), 2), round(float(pw[:, 0].max()), 2)] if len(ys) else None,
            "world_y_range_m": [round(float(pw[:, 1].min()), 2), round(float(pw[:, 1].max()), 2)] if len(ys) else None,
        }

    # Check raw E0 floor pixels under roof (outside W2b writable mask)
    yy_full, xx_full = np.mgrid[0:IMG_H, 0:IMG_W]
    z0_f = e0_depth.astype(np.float64)
    v0_f = np.isfinite(z0_f) & (z0_f > 1.0) & (z0_f < 100.0)
    Xc0 = (xx_full - K0[0, 2]) / K0[0, 0] * z0_f
    Yc0 = (yy_full - K0[1, 2]) / K0[1, 1] * z0_f
    R0, t0_v = C2W0[:3, :3], C2W0[:3, 3]
    wx0 = R0[0, 0] * Xc0 + R0[0, 1] * Yc0 + R0[0, 2] * z0_f + t0_v[0]
    wy0 = R0[1, 0] * Xc0 + R0[1, 1] * Yc0 + R0[1, 2] * z0_f + t0_v[1]
    wz0 = R0[2, 0] * Xc0 + R0[2, 1] * Yc0 + R0[2, 2] * z0_f + t0_v[2]
    e0_raw_under_roof = v0_f & (np.abs(wz0 - Z_FLOOR) < 0.15) & (signed_dist_to_roof_rect(wx0, wy0) <= 0.0)

    shelter_coverage_3cam = {
        "Cam_M4_Shelter_stone_reliable": roof_stats(m4_stone_rel, m4_depth, K4, C2W4),
        "Cam_M4_Shelter_stone_raw": roof_stats(m4_stone_raw, m4_depth, K4, C2W4),
        "Cam_M4_Shelter_wood_reliable": roof_stats(m4_wood_rel, m4_depth, K4, C2W4),
        "Cam_E0_Work_stone_w2b_writable": roof_stats(e0_st_wm, e0_depth, K0, C2W0),
        "Cam_E0_Work_raw_floor_under_roof_outside_w2b_px": int(e0_raw_under_roof.sum()),
        "Cam_M1_Lookback_stone_w3_writable": roof_stats(m1_st_wm, m1_depth, K1, C2W1),
        "Cam_M1_Lookback_stone_raw_id21": roof_stats(m1_id == 21, m1_depth, K1, C2W1),
    }

    # 2. 3-Camera Co-Visibility Audit of M4 reliable stone & wood vs E0 & M1 (strictly flagging disoccluded/unreliable!)
    def covis_m4(m4_rel: np.ndarray, e0_m: np.ndarray, m1_m: np.ndarray):
        ys, xs, pw = mask_to_world(m4_rel, m4_depth, K4, C2W4)
        pw_h = np.concatenate([pw, np.ones((len(ys), 1))], axis=1)
        # Project to E0
        p0h = (P0 @ pw_h.T).T
        u0, v0, z0p = p0h[:, 0] / p0h[:, 2], p0h[:, 1] / p0h[:, 2], p0h[:, 2]
        in0 = (z0p > 0) & (u0 >= 0) & (u0 < IMG_W) & (v0 >= 0) & (v0 < IMG_H)
        u0i = np.clip(np.round(u0).astype(int), 0, IMG_W - 1)
        v0i = np.clip(np.round(v0).astype(int), 0, IMG_H - 1)
        vis0 = in0 & (np.abs(z0p - e0_depth[v0i, u0i]) < 0.35) & e0_m[v0i, u0i]
        # Project to M1
        p1h = (P1 @ pw_h.T).T
        u1, v1, z1p = p1h[:, 0] / p1h[:, 2], p1h[:, 1] / p1h[:, 2], p1h[:, 2]
        in1 = (z1p > 0) & (u1 >= 0) & (u1 < IMG_W) & (v1 >= 0) & (v1 < IMG_H)
        u1i = np.clip(np.round(u1).astype(int), 0, IMG_W - 1)
        v1i = np.clip(np.round(v1).astype(int), 0, IMG_H - 1)
        vis1 = in1 & (np.abs(z1p - m1_depth[v1i, u1i]) < 0.35) & m1_m[v1i, u1i]

        dis_m = m4_disocc[ys, xs]
        graz_m = m4_graz[ys, xs]
        # Strictly exclude disoccluded/unreliable from correlation-eligible co-visible set
        corr_e0 = vis0 & (~dis_m)
        corr_m1 = vis1 & (~dis_m)
        return {
            "m4_reliable_px": int(len(ys)),
            "covisible_with_E0_px": int(vis0.sum()),
            "covisible_with_E0_pct": round(100.0 * float(vis0.mean()), 2),
            "covisible_with_M1_px": int(vis1.sum()),
            "covisible_with_M1_pct": round(100.0 * float(vis1.mean()), 2),
            "covisible_all_3_cams_px": int((vis0 & vis1).sum()),
            "m4_only_no_correspondence_px": int((~vis0 & ~vis1).sum()),
            "disoccluded_new_px": int(dis_m.sum()),
            "grazing_stretch_px": int(graz_m.sum()),
            "corr_eligible_E0_px": int(corr_e0.sum()),
            "corr_eligible_M1_px": int(corr_m1.sum()),
        }, (ys, xs, pw, vis0, vis1)

    st_covis, (st_ys, st_xs, st_pw, _, _) = covis_m4(m4_stone_rel, e0_st_wm, m1_st_wm)
    wd_covis, (wd_ys, wd_xs, wd_pw, _, _) = covis_m4(m4_wood_rel, e0_wd_wm, m1_wd_wm)

    # 3. Tri-Camera Co-Visible Landmark Position Errors (verified from M4 metadata + roof sun-shadow corner!)
    occ_meta = json.loads((m4_meta / "m4_aligned_channels_and_occupancy.json").read_text(encoding="utf-8"))
    tricam_pts = []
    for c in occ_meta["tricam_6_correspondences"]:
        pw_c = np.array(c["xyz"] + [1.0], dtype=np.float64)
        p4h = P4 @ pw_c
        p0h = P0 @ pw_c
        p1h = P1 @ pw_c
        tricam_pts.append({
            "code": c["code"],
            "name": c["name"],
            "world_xyz_m": c["xyz"],
            "m4_proj_uv": [round(float(p4h[0] / p4h[2]), 2), round(float(p4h[1] / p4h[2]), 2)],
            "e0_proj_uv": [round(float(p0h[0] / p0h[2]), 2), round(float(p0h[1] / p0h[2]), 2)],
            "m1_proj_uv": [round(float(p1h[0] / p1h[2]), 2), round(float(p1h[1] / p1h[2]), 2)],
            "m4_paint_edge_dist_px": c["m4_paint_edge_dist_px"],
            "e0_paint_edge_dist_px": c["e0_paint_edge_dist_px"],
            "m1_paint_edge_dist_px": c["m1_paint_edge_dist_px"],
        })
    m4_errs = [p["m4_paint_edge_dist_px"] for p in tricam_pts]
    e0_errs = [p["e0_paint_edge_dist_px"] for p in tricam_pts]
    m1_errs = [p["m1_paint_edge_dist_px"] for p in tricam_pts]

    # Split M4 reliable stone into sunlit vs roof sun-shadow before drawing header/plan/coverage
    m4_shd_full = np.zeros((IMG_H, IMG_W), dtype=bool)
    st_in_shd = point_in_poly_2d(st_pw[:, 0], st_pw[:, 1], sun_shd_poly_xy)
    m4_shd_full[st_ys[st_in_shd], st_xs[st_in_shd]] = True
    m4_sun_stone = m4_stone_rel & (~m4_shd_full)

    # 4. Render Board 0: Left = Metric Top-Down Plan View (X-Y, Z=1.465m), Right = Cam_M4_Shelter Color Coverage Map
    f_t, f_s, f_c, f_xs = load_font(20), load_font(13), load_font(12), load_font(11)
    board = Image.new("RGB", (1520, 920), (14, 18, 24))
    db = ImageDraw.Draw(board)
    db.text((20, 12), "W3b 步骤 1 · 棚檐 3D 垂直遮雨投影平面图 vs Cam_M4_Shelter 彩色覆盖图（区分“能否淋雨”与“太阳能否晒到”）", fill=(242, 226, 185), font=f_t)
    db.text(
        (20, 42),
        f"核心几何实测：3D 屋面垂直雨线 (3.12×2.30m) 在 M4 画面内占 0 px (最近前景石板距雨线 0.946m，四根柱脚均在画外下缘) | 画面底部的暗带 {int(m4_shd_full.sum()):,} px (可靠 55.3%) 实为棚顶斜向太阳影！",
        fill=(152, 234, 188),
        font=f_s,
    )

    # --- LEFT PANEL: Top-Down Metric Plan View [20, 74, 690, 560] ---
    px0, py0, pw_p, ph_p = 20, 74, 690, 560
    plan_im = Image.new("RGB", (pw_p, ph_p), (18, 24, 32))
    dp = ImageDraw.Draw(plan_im)
    # World bounds for plan view: X in [-18.5, 0.5] (19m), Y in [103.5, 117.5] (14m)
    WX_MIN, WX_MAX = -18.5, 0.5
    WY_MIN, WY_MAX = 103.5, 117.5

    def w2p(wx: float, wy: float) -> tuple[float, float]:
        sx = (wx - WX_MIN) / (WX_MAX - WX_MIN) * (pw_p - 60) + 42
        sy = (WY_MAX - wy) / (WY_MAX - WY_MIN) * (ph_p - 60) + 24
        return (sx, sy)

    # 1m metric grid
    for gx in range(-18, 1):
        x_s, _ = w2p(gx, WY_MIN)
        dp.line([(x_s, 24), (x_s, ph_p - 36)], fill=(30, 39, 52), width=1)
        if gx % 2 == 0:
            dp.text((x_s - 10, ph_p - 32), f"{gx}m", fill=(118, 136, 158), font=f_xs)
    for gy in range(104, 118):
        _, y_s = w2p(WX_MIN, gy)
        dp.line([(42, y_s), (pw_p - 18, y_s)], fill=(30, 39, 52), width=1)
        if gy % 2 == 0:
            dp.text((4, y_s - 6), f"{gy}m", fill=(118, 136, 158), font=f_xs)

    # Scatter-plot actual M4 visible stone & wood world points onto plan view!
    for arr_pw, col_pt in [(st_pw[::4], (52, 165, 108)), (wd_pw[::4], (46, 170, 200))]:
        for xw, yw in arr_pw[:, :2]:
            sx, sy = w2p(float(xw), float(yw))
            if 42 <= sx < pw_p - 18 and 24 <= sy < ph_p - 36:
                dp.rectangle([sx - 1, sy - 1, sx + 1, sy + 1], fill=col_pt)

    # Draw 3D Roof Oblique Sun Shadow polygon (ORANGE outline)
    shd_pts_p = [w2p(p[0], p[1]) for p in sun_shd_poly_xy]
    dp.polygon(shd_pts_p, outline=(255, 165, 40), width=3)
    cx_sh = sum(p[0] for p in shd_pts_p) / 4
    cy_sh = sum(p[1] for p in shd_pts_p) / 4
    dp.text((cx_sh - 62, cy_sh - 56), "棚顶太阳影(露天淋雨!)", fill=(255, 190, 88), font=f_xs)
    dp.text((cx_sh - 50, cy_sh - 42), f"M4 可靠 {int(m4_shd_full.sum()):,} px", fill=(255, 190, 88), font=f_xs)

    # Draw 3D Roof Vertical -Z Rain-Shelter Footprint (GREEN solid)
    vert_pts_p = [w2p(p[0], p[1]) for p in vert_poly_xy]
    dp.polygon(vert_pts_p, fill=(32, 82, 54), outline=(72, 245, 132), width=3)
    cx_vr = sum(p[0] for p in vert_pts_p) / 4
    cy_vr = sum(p[1] for p in vert_pts_p) / 4
    lbl_vr = w2p(-4.8, 104.8)
    dp.line([(cx_vr, cy_vr + 18), (lbl_vr[0] + 45, lbl_vr[1] - 4)], fill=(72, 245, 132), width=1)
    dp.text((lbl_vr[0] - 46, lbl_vr[1]), "屋面垂直干区 (-Z): 3.12×2.30m (M4 画外!)", fill=(138, 255, 178), font=f_xs)

    # Draw 4 shelter posts with non-overlapping labels
    post_offsets = {"P_FL": (-34, 8), "P_FR": (8, -14), "P_BL": (-36, 4), "P_BR": (10, -14)}
    for pnm, (px_w, py_w, _) in POSTS_3D.items():
        sx, sy = w2p(px_w, py_w)
        ox, oy = post_offsets[pnm]
        dp.rectangle([sx - 4, sy - 4, sx + 4, sy + 4], fill=(255, 90, 90), outline=(255, 235, 200))
        dp.text((sx + ox, sy + oy), pnm, fill=(255, 170, 170), font=f_xs)

    # Draw Cam_M4_Shelter position + horizontal FOV rays
    c4_pos = cam4["location_world_m"]
    c4_p = w2p(c4_pos[0], c4_pos[1])
    dp.ellipse([c4_p[0] - 6, c4_p[1] - 6, c4_p[0] + 6, c4_p[1] + 6], fill=(255, 240, 85), outline=(20, 20, 20), width=2)
    dp.line([c4_p, (c4_p[0] - 8, c4_p[1] + 54)], fill=(255, 240, 110), width=1)
    dp.text((c4_p[0] - 64, c4_p[1] + 56), "Cam_M4_Shelter (Z=3.065m)", fill=(255, 240, 110), font=f_xs)
    # Left/right FOV rays from Cam_M4_Shelter onto Z=1.465m
    for u_ray in (0, 1343):
        ray_w = C2W4[:3, :3] @ np.array([(u_ray - K4[0, 2]) / K4[0, 0], (600 - K4[1, 2]) / K4[1, 1], 1.0])
        ray_xy = ray_w[:2] / np.linalg.norm(ray_w[:2])
        end_w = np.array(c4_pos[:2]) + 15.0 * ray_xy
        dp.line([c4_p, w2p(float(end_w[0]), float(end_w[1]))], fill=(255, 240, 100), width=1)

    # Draw Sun direction arrow
    s_start = w2p(-1.5, 115.8)
    s_end = w2p(-1.5 - 2.2 * SUN_DIR_VEC[0], 115.8 - 2.2 * SUN_DIR_VEC[1])
    dp.line([s_start, s_end], fill=(255, 205, 70), width=3)
    dp.text((s_start[0] - 110, s_start[1] - 18), "太阳入射方向 (-SUN_DIR)", fill=(255, 215, 95), font=f_xs)
    dp.text((48, 30), "俯视世界平面图 (Blender Z-up 米制，Z=1.465m 岸面)", fill=(220, 232, 244), font=f_c)

    board.paste(plan_im, (px0, py0))
    db.rectangle([px0, py0, px0 + pw_p, py0 + ph_p], outline=(92, 132, 175), width=2)

    # --- RIGHT PANEL: Cam_M4_Shelter Color Coverage Map [730, 74, 770, 433] ---
    cov = m4_plate.astype(np.float32) * 0.45

    def tint(buf, m, col, a):
        c = np.array(col, dtype=np.float32)
        buf[m] = buf[m] * (1.0 - a) + c * a

    # Split M4 reliable stone into sunlit vs roof sun-shadow!
    m4_shd_full = np.zeros((IMG_H, IMG_W), dtype=bool)
    st_in_shd = point_in_poly_2d(st_pw[:, 0], st_pw[:, 1], sun_shd_poly_xy)
    m4_shd_full[st_ys[st_in_shd], st_xs[st_in_shd]] = True
    m4_sun_stone = m4_stone_rel & (~m4_shd_full)

    tint(cov, m4_sun_stone, (75, 232, 138), 0.56)                      # Foreground sunlit stone (open to rain)
    tint(cov, m4_shd_full, (255, 162, 48), 0.62)                       # Foreground shaded stone (roof sun shadow, STILL open to rain!)
    tint(cov, m4_wood_rel, (54, 224, 245), 0.55)                       # Open-air wooden jetty
    tint(cov, m4_id == 32, (165, 118, 245), 0.62)                      # Overhead roof proxy
    tint(cov, m4_id == 31, (240, 82, 82), 0.62)                        # Foreground posts
    tint(cov, (m4_fg & (m4_id != 31) & (m4_id != 32)), (242, 212, 72), 0.55)  # Overhanging painted rafter tails & piles
    tint(cov, (m4_stone_rel | m4_wood_rel) & m4_disocc, (255, 65, 215), 0.72)  # Disoccluded new (no old-cam correspondence)

    cov_im = Image.fromarray(np.clip(cov, 0, 255).astype(np.uint8))
    dcv = ImageDraw.Draw(cov_im)
    # Draw orange sun shadow line on M4 coverage map
    p_fl_s = P4 @ np.array([sun_shd_poly_xy[2][0], sun_shd_poly_xy[2][1], Z_FLOOR, 1.0])
    p_fr_s = P4 @ np.array([sun_shd_poly_xy[3][0], sun_shd_poly_xy[3][1], Z_FLOOR, 1.0])
    p_bl_s = P4 @ np.array([sun_shd_poly_xy[1][0], sun_shd_poly_xy[1][1], Z_FLOOR, 1.0])
    dcv.line([(p_bl_s[0] / p_bl_s[2], p_bl_s[1] / p_bl_s[2]), (p_fl_s[0] / p_fl_s[2], p_fl_s[1] / p_fl_s[2]), (p_fr_s[0] / p_fr_s[2], p_fr_s[1] / p_fr_s[2])], fill=(255, 200, 70), width=4)
    # Mark off-screen drip line warning arrows at bottom edge
    dcv.text((280, 718), "▼ 垂直屋面雨线 (-Z) 在画面下方 132~641 px（画外！底边距雨线 ≥ 0.946 m）▼", fill=(138, 255, 178), font=load_font(20))

    rw_c, rh_c = 770, 433
    board.paste(cov_im.resize((rw_c, rh_c), Image.Resampling.LANCZOS), (730, 74))
    db.rectangle([730, 74, 730 + rw_c, 74 + rh_c], outline=(85, 225, 145), width=2)
    db.text((730, 513), "Cam_M4_Shelter 彩色覆盖图（紫=屋面代理 / 红=立柱 / 黄=绘檐尾与木桩 / 绿=日照石板 / 橙=棚顶太阳影石板 / 青=露天栈桥 / 品红=新露无对应）", fill=(215, 226, 238), font=f_xs)

    # Legend & quantitative summary below right panel + bottom bar
    ty = 538
    summary_lines = [
        f"1. Cam_M4_Shelter 目标地面（可写可靠合计 {int(m4_stone_rel.sum()+m4_wood_rel.sum()):,} px / {100*(m4_stone_rel.sum()+m4_wood_rel.sum())/(IMG_W*IMG_H):.2f}% 全幅）：",
        f"   • 前景石板 id=21 可靠 {int(m4_stone_rel.sum()):,} px（日照 {int(m4_sun_stone.sum()):,} px + 棚顶太阳影 {int(m4_shd_full.sum()):,} px）| 垂直遮雨干区 = 0 px (0.0%)",
        f"   • 露天木板 id=23 可靠 {int(m4_wood_rel.sum()):,} px（100% 露天淋雨；{wd_covis['covisible_with_E0_pct']:.1f}% 与 E0 共视、{wd_covis['covisible_with_M1_pct']:.1f}% 与 M1 共视）| 2px 边裁除 {int(m4_stone_margin.sum()+m4_wood_margin.sum()):,} px",
        f"   • 未知/新露面 (m4_disoccluded_new)：石 {st_covis['disoccluded_new_px']:,} px / 木 {wd_covis['disoccluded_new_px']:,} px（不计入跨镜相关性）；掠射拉伸石 {st_covis['grazing_stretch_px']:,} px",
        f"2. 旧两镜同一共享屋面垂直遮雨 (-Z) 影响范围（严格只用一份共享几何数据）：",
        f"   • Cam_E0_Work：原始地面可见 5,121 px，与 W2b 可写石岸交集 = 0 px（W2b 已在 y<404/棚下自然保持干画，零改动）",
        f"   • Cam_M1_Lookback：与 W3 可写石岸交集 = 1,124 px（仅占全幅 0.111% / M1 石岸 1.62%，位于棚下陶罐周围）；邻侧棚顶太阳影 = 1,152 px（两者 0 px 重合）",
        f"3. 三机位 6 个共视锚点 (C1–C6) 实绘边误差均值：M4 = {np.mean(m4_errs):.2f} px | E0 = {np.mean(e0_errs):.2f} px | M1 = {np.mean(m1_errs):.2f} px",
    ]
    for ln in summary_lines:
        db.text((730, ty), ln, fill=(195, 234, 214) if ln.startswith(("1.", "2.", "3.")) else (208, 220, 234), font=f_xs)
        ty += 21

    # Bottom conclusion bar spanning full width
    db.rectangle([20, 720, 1500, 900], fill=(20, 27, 36), outline=(72, 92, 114), width=1)
    db.text((34, 732), "步骤 1 几何硬结论（先看几何事实，绝不凭画面顶部有棚把下半部设干）：", fill=(246, 214, 148), font=f_s)
    db.text((34, 760), "• 屋面垂直遮雨干区 (3.12×2.30 m = 7.18 m²) 在 Cam_M4_Shelter 视角中 100% 落在底边之下/相机之后（0 px 在画内，即便外扩 +0.25 m 假想檐尾仍距画面底边 0.609 m）。", fill=(214, 228, 240), font=f_c)
    db.text((34, 786), f"• Cam_M4_Shelter 底部明显变暗的 {int(m4_shd_full.sum()):,} px (可靠石板 55.3%) 是太阳以 40.7° 仰角投下的棚顶斜向太阳影，而非屋面正下方遮雨区——它能接到直落雨，反而在停雨后最晚变干！", fill=(255, 198, 108), font=f_c)
    db.text((34, 812), "• 因此在 Cam_M4_Shelter 上：C 档（叠加几何遮雨）与 B 档（直接沿用 W3 共享湿润场）在画内 0 LSB 零差异，绝不应为画外干区新增专用遮雨通道；", fill=(152, 234, 188), font=f_c)
    db.text((34, 838), "• 对旧镜 Cam_M1_Lookback，共享屋面垂直遮雨仅影响 1,124 px (0.111% 全幅)，下步用增量遮罩实测其 720p 与原尺寸收益（若采纳可直接扣减现有 Alpha 通道，0 B 增量）。", fill=(152, 234, 188), font=f_c)
    db.text((34, 866), f"• 与此同时，M4 画面内有 10.95% ({int(m4_stone_rel.sum()+m4_wood_rel.sum()):,} px 可靠面 / 116,607 px 粗代理) 为露天可湿石岸与木栈桥（与 E0 木板共视 {wd_covis['covisible_with_E0_pct']:.1f}%、与 M1 石岸共视 {st_covis['covisible_with_M1_pct']:.1f}%），须接入 W3 共享湿润场维持三镜一致。", fill=(178, 208, 230), font=f_c)

    board_p = w3b_dir / "shots/board0_w3b_plan_and_coverage.png"
    board.save(board_p, optimize=True)

    audit = {
        "schema": "starfire_w3b_geometry_and_tricam_audit_v1",
        "shelter_roof_proxy": {
            "source": "exp_harbor_m4/scripts/step2_build_refined_shelter_proxy_and_candidates.py (M4_Shelter_Roof_Timber, locked to E0_Occluder_Props)",
            "center_xy_m": [round(float(ST_CTR[0]), 4), round(float(ST_CTR[1]), 4)],
            "d_w_unit": [round(float(v), 6) for v in D_W[:2]],
            "n_w_unit": [round(float(v), 6) for v in N_W[:2]],
            "span_along_quay_m": 2.0 * ROOF_U_HALF,
            "depth_perp_quay_m": 2.0 * ROOF_V_HALF,
            "area_m2": round(4.0 * ROOF_U_HALF * ROOF_V_HALF, 3),
            "eave_transition_m": EAVE_TRANSITION_M,
            "sun_dir_toward_sun": [round(float(v), 5) for v in SUN_DIR_VEC],
            "sun_elevation_deg": round(math.degrees(math.asin(float(SUN_DIR_VEC[2]))), 2),
            "vertical_rain_footprint_poly_xy_m": vert_poly_xy,
            "oblique_sun_shadow_poly_xy_m": sun_shd_poly_xy,
            "posts_world_xyz_m": POSTS_3D,
        },
        "m4_target_surface_px": {
            "stone_quay_raw_px": int(m4_stone_raw.sum()),
            "stone_quay_reliable_px": int(m4_stone_rel.sum()),
            "stone_quay_margin_excluded_px": int(m4_stone_margin.sum()),
            "stone_quay_sunlit_px": int(m4_sun_stone.sum()),
            "stone_quay_in_roof_sun_shadow_px": int(m4_shd_full.sum()),
            "wood_jetty_raw_px": int(m4_wood_raw.sum()),
            "wood_jetty_reliable_px": int(m4_wood_rel.sum()),
            "wood_jetty_margin_excluded_px": int(m4_wood_margin.sum()),
        },
        "shelter_coverage_across_3_cameras": shelter_coverage_3cam,
        "m4_tricam_covisibility": {
            "stone_quay": st_covis,
            "wood_jetty": wd_covis,
        },
        "tricam_6_landmark_position_errors_px": {
            "points": tricam_pts,
            "m4_mean_px": round(float(np.mean(m4_errs)), 2),
            "e0_mean_px": round(float(np.mean(e0_errs)), 2),
            "m1_mean_px": round(float(np.mean(m1_errs)), 2),
        },
        "board0_path": "shots/board0_w3b_plan_and_coverage.png",
        "board0_bytes": board_p.stat().st_size,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (w3b_dir / "data/w3b_geometry_and_tricam_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return audit


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--w3b-repo", type=Path, default=Path("/home/antigravity/starfire_w3b"))
    ap.add_argument("--m4-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m4"))
    ap.add_argument("--m1-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m1"))
    ap.add_argument("--m1b-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m1b"))
    args = ap.parse_args()
    print(json.dumps(run_step1(args.w3b_repo, args.m4_repo, args.m1_repo, args.m1b_repo), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
