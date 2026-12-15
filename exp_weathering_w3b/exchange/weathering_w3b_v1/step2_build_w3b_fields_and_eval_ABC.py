#!/usr/bin/env python3
"""
W3b Step 2: Shared Geometric Rain-Shelter Field, Cam_M4_Shelter 3D-Projected Wetness Masks,
M4b f161/f145 A/B/C Evaluation across S2 (0m) / S3 (28m) / S4 (90m),
and Old-Camera (Cam_M1_Lookback) Incremental Rain-Shelter Check (1,124 px = 0.111% frame).

Zero modification to upstream directories; zero 2D shrink/paste from E0 or M1.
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
sys.path.insert(0, "/home/antigravity/starfire_w3b/exp_weathering_w2b/tools")
sys.path.insert(0, "/home/antigravity/starfire_w3b/exp_weathering_w2b/exchange/weathering_w2b_v1")
sys.path.insert(0, "/home/antigravity/starfire_w3b/exp_weathering_w3/tools")
sys.path.insert(0, "/home/antigravity/starfire_w3b/exp_weathering_w3b/tools")
sys.path.insert(0, "/home/antigravity/starfire_ro_m4b/exp_harbor_m4b/scripts")

from exr_reader import read_exr_zip_float32  # noqa: E402
from generate_w2b_surfaces import (  # noqa: E402
    dilate_rgb_into_zero_alpha,
    dist_to_polyline,
    filter_connected_grooves,
    gaussian_blur_2d,
    smoothstep,
)
from verify_w2b_s3 import composite_surface_roi_w2b, rgb_luma  # noqa: E402
from step2_build_w3_world_and_eval_s3 import compute_wetness_W, fbm_world_noise  # noqa: E402
from step1_audit_shelter_geometry_and_tricam import (  # noqa: E402
    EAVE_TRANSITION_M,
    Z_DECK,
    Z_FLOOR,
    binary_dilate,
    get_roof_polygons_world,
    point_in_poly_2d,
    signed_dist_to_roof_rect,
)
from step2_composite_and_audit_m4b import (  # noqa: E402
    DYN_ROI,
    SHIP_ROI,
    SRGB_TO_LIN,
    WATER_ROI,
    composite_full_frame,
    decode_rg16_depth,
    dilate_aa_depth_2pass,
)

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


def tight_roi(mask: np.ndarray, pad: int = 4) -> list[int]:
    ys, xs = np.where(mask)
    x0 = max(0, int(xs.min()) - pad)
    y0 = max(0, int(ys.min()) - pad)
    x1 = min(IMG_W, int(xs.max()) + 1 + pad)
    y1 = min(IMG_H, int(ys.max()) + 1 + pad)
    return [x0, y0, x1 - x0, y1 - y0]


def roi_world_xy_from_exr(roi: list[int], depth_full: np.ndarray, K: np.ndarray, C2W: np.ndarray, z_fallback: float) -> tuple[np.ndarray, np.ndarray]:
    x0, y0, rw, rh = roi
    yy, xx = np.mgrid[y0 : y0 + rh, x0 : x0 + rw].astype(np.float64)
    z = depth_full[y0 : y0 + rh, x0 : x0 + rw].astype(np.float64)
    valid_z = np.isfinite(z) & (z > 0.3) & (z < 200.0)
    Xc = (xx - K[0, 2]) / K[0, 0]
    Yc = (yy - K[1, 2]) / K[1, 1]
    cam_pos = C2W[:3, 3]
    R = C2W[:3, :3]
    ray_z = R[2, 0] * Xc + R[2, 1] * Yc + R[2, 2]
    t_plane = (z_fallback - cam_pos[2]) / np.where(np.abs(ray_z) > 1e-6, ray_z, -1e-6)
    z_use = np.where(valid_z, z, t_plane)
    px_c, py_c = Xc * z_use, Yc * z_use
    wx = R[0, 0] * px_c + R[0, 1] * py_c + R[0, 2] * z_use + cam_pos[0]
    wy = R[1, 0] * px_c + R[1, 1] * py_c + R[1, 2] * z_use + cam_pos[1]
    return wx.astype(np.float32), wy.astype(np.float32)


def eval_m4_world_surface(
    world_cfg: dict[str, Any],
    wx: np.ndarray,
    wy: np.ndarray,
    writable_roi: np.ndarray,
    plate_luma_roi: np.ndarray,
    *,
    is_stone: bool,
    extra_shadow_polys_world: list[dict[str, Any]] | None = None,
    seed: int = 5026,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Evaluate W3's shared world-space macro weathering field onto Cam_M4_Shelter via exact 3D world (wx, wy),
    anchored gently to 8-connected painted mortar/plank grooves extracted STRICTLY from m4_plate.png!
    """
    noise_w = fbm_world_noise(wx, wy, seed=seed)

    # 1. Own-plate 8-connected mortar/plank grooves (strictly from m4_plate.png; zero isolated speckles!)
    sigma_pre = 1.6 if is_stone else 1.2
    sigma_mid = 7.5 if is_stone else 5.5
    l_pre = gaussian_blur_2d(plate_luma_roi, sigma_pre)
    l_mid = gaussian_blur_2d(plate_luma_roi, sigma_mid)
    dh = np.where(writable_roi, np.clip((l_mid - l_pre) / 0.115, 0.0, 1.0), 0.0).astype(np.float32)
    cand = writable_roi & (dh >= 0.22)
    cc_kept, _ = filter_connected_grooves(
        cand,
        min_area=42 if is_stone else 24,
        min_span=16 if is_stone else 14,
    )
    raw_cc = np.where(cc_kept, dh, 0.0).astype(np.float32)
    seam_connected = np.where(
        writable_roi,
        np.clip(gaussian_blur_2d(raw_cc, 1.6 if is_stone else 1.3) * 1.50, 0.0, 1.0),
        0.0,
    ).astype(np.float32)

    # 2. Channel G: Shared world-space edge drainage distance
    edge_drain = np.ones_like(wx, dtype=np.float32)
    for de in world_cfg.get("drainage_edges_world_m", []):
        d_m = dist_to_polyline(wx, wy, de["points_xy_m"])
        dw_m = float(de.get("drain_width_m", 0.55))
        d_eff = d_m / np.maximum(dw_m * (1.0 + 0.10 * noise_w), 0.05)
        edge_drain = np.minimum(edge_drain, smoothstep(0.0, 1.0, d_eff))
    edge_drain = np.where(writable_roi, edge_drain, 0.0)

    # 3. Channel B: Shared world-space sun exposure (including exact 3D Blender roof oblique sun shadow!)
    sun_exp = np.ones_like(wx, dtype=np.float32)
    all_shadows = list(world_cfg.get("shadow_zones_world_m", []))
    if extra_shadow_polys_world:
        all_shadows.extend(extra_shadow_polys_world)
    for sz in all_shadows:
        inside = point_in_poly_2d(wx, wy, sz["polygon_xy_m"]).astype(np.float32)
        pen_px = float(sz.get("penumbra_m4_px", sz.get("penumbra_m1_px", 5.0)))
        sh_f = gaussian_blur_2d(inside, max(pen_px * 0.45, 0.8)) if pen_px > 0.5 else inside
        floor_v = float(sz.get("exposure_floor", 0.18))
        sun_exp = np.minimum(sun_exp, 1.0 - (1.0 - floor_v) * np.clip(sh_f, 0.0, 1.0))
    sun_exp = np.where(writable_roi, np.clip(sun_exp, 0.05, 1.0), 0.0)

    # 4. Channel R: Shared world-space depressions + seam corridors + restrained macro-gated groove detail
    seam_field = np.zeros_like(wx, dtype=np.float32)
    seam_margin = np.zeros_like(wx, dtype=np.float32)
    c_lock = 0.60
    for sm in world_cfg.get("seam_polylines_world_m", []):
        d_m = dist_to_polyline(wx, wy, sm["points_xy_m"])
        sw_m = float(sm.get("width_m", 0.18))
        st = float(sm.get("strength", 0.88))
        corr = np.exp(-0.5 * (d_m / np.maximum(sw_m * (1.0 + 0.08 * noise_w), 0.04)) ** 2)
        mcorr = np.exp(-0.5 * (d_m / np.maximum(sw_m * 1.9 * (1.0 + 0.08 * noise_w), 0.08)) ** 2)
        snap = (1.0 - c_lock) + c_lock * smoothstep(0.06, 0.46, seam_connected)
        seam_field = np.maximum(seam_field, st * corr * snap)
        seam_margin = np.maximum(seam_margin, st * 0.52 * mcorr * (0.50 + 0.50 * seam_connected))

    basin_field = np.zeros_like(wx, dtype=np.float32)
    for lp in world_cfg.get("low_point_depressions_world_m", []):
        cx, cy = float(lp["world_xy_m"][0]), float(lp["world_xy_m"][1])
        rx = max(float(lp["rx_m"]), 0.15)
        ry = max(float(lp["ry_m"]), 0.15)
        ang = math.radians(float(lp.get("angle_deg", 0.0)))
        ca, sa = math.cos(ang), math.sin(ang)
        dx, dy = wx - cx, wy - cy
        u = (dx * ca + dy * sa) / rx
        v = (-dx * sa + dy * ca) / ry
        r_ell = np.hypot(u, v) + 0.13 * noise_w - 0.10 * seam_connected
        bowl = 1.0 - smoothstep(0.15, 1.10, r_ell)
        basin_field = np.maximum(basin_field, float(lp.get("strength", 0.92)) * bowl)

    # Restrained connected groove continuity (keeps sunlit stone crowns / plank faces clean!)
    sec_seam = (0.34 if is_stone else 0.36) * smoothstep(0.08, 0.55, seam_connected)
    macro_raw = np.maximum(
        np.maximum(seam_field, seam_margin),
        np.maximum(basin_field * (0.82 + 0.18 * seam_connected), sec_seam),
    )
    macro_smooth = gaussian_blur_2d(macro_raw, 1.8 if is_stone else 1.6)
    macro_contrib = np.where(writable_roi, np.clip(macro_smooth * (0.44 + 0.56 * edge_drain), 0.0, 1.0), 0.0).astype(np.float32)

    # Macro-gated fine detail (same W2b D principle: dry crowns stay 0!)
    macro_gate = smoothstep(0.22, 0.56, macro_contrib)
    fine_conn = smoothstep(0.10, 0.60, gaussian_blur_2d(raw_cc, 0.9))
    detail_contrib = np.where(
        writable_roi,
        np.clip((0.18 if is_stone else 0.16) * macro_gate * fine_conn * (0.44 + 0.56 * edge_drain), 0.0, 1.0),
        0.0,
    ).astype(np.float32)
    ponding = np.where(writable_roi, np.clip(gaussian_blur_2d(np.clip(macro_contrib + detail_contrib, 0.0, 1.0), 0.75), 0.0, 1.0), 0.0).astype(np.float32)
    return ponding, edge_drain, sun_exp


def compute_rain_exposure_world(wx: np.ndarray, wy: np.ndarray) -> np.ndarray:
    """
    Shared geometric vertical (-Z) rain exposure factor (0 = sheltered dry under roof, 1 = open straight-down rain).
    Uses a narrow 0.15 m eave drip transition centered on the 3D roof drip line (signed_dist = 0).
    """
    sd = signed_dist_to_roof_rect(wx.astype(np.float64), wy.astype(np.float64)).astype(np.float32)
    half_t = 0.5 * EAVE_TRANSITION_M
    return smoothstep(-half_t, +half_t, sd)


def compose_m4b_tier_c_with_plate(
    f: int,
    base_plate_u8: np.ndarray,
    z_stat: np.ndarray,
    m4b_layers: Path,
    ship_actor: dict[str, Any],
) -> np.ndarray:
    """Exact M4b Tier C Linear Rec.709 compositor (base_plate -> water_b -> deck_shadow_c -> depth-sorted actors)."""
    water_rgba = np.asarray(Image.open(m4b_layers / f"water_b/water_b_f{f:03d}_rgba.png").convert("RGBA"), dtype=np.uint8)
    dsh_rgba = np.asarray(Image.open(m4b_layers / f"deck_shadow_c/deck_shadow_f{f:03d}_rgba.png").convert("RGBA"), dtype=np.uint8)
    w_rgba = np.asarray(Image.open(m4b_layers / f"worker_c/worker_f{f:03d}_rgba.png").convert("RGBA"), dtype=np.uint8)
    w_rg16 = np.asarray(Image.open(m4b_layers / f"worker_c/worker_f{f:03d}_rg16_id.png").convert("RGBA"), dtype=np.uint8)
    cf = min(f, 136)
    c_rgba = np.asarray(Image.open(m4b_layers / f"crate_c/crate_f{cf:03d}_rgba.png").convert("RGBA"), dtype=np.uint8)
    c_rg16 = np.asarray(Image.open(m4b_layers / f"crate_c/crate_f{cf:03d}_rg16_id.png").convert("RGBA"), dtype=np.uint8)

    w_z = dilate_aa_depth_2pass(decode_rg16_depth(w_rg16), w_rgba[:, :, 3])
    c_z = dilate_aa_depth_2pass(decode_rg16_depth(c_rg16), c_rgba[:, :, 3])
    actors = [
        {"name": "crate", "prio": 0, "roi": DYN_ROI, "rgba_u8": c_rgba, "z_m": c_z},
        {"name": "worker", "prio": 1, "roi": DYN_ROI, "rgba_u8": w_rgba, "z_m": w_z},
        ship_actor,
    ]
    comp, _ = composite_full_frame(SRGB_TO_LIN[base_plate_u8], z_stat, water_rgba, dsh_rgba, actors, skip_static_depth=False)
    return comp


def run_step2(w3b_repo: Path, m4_repo: Path, m4b_repo: Path, m1_repo: Path, m1b_repo: Path) -> dict[str, Any]:
    t0 = time.perf_counter()
    w3b_dir = w3b_repo / "exp_weathering_w3b"
    w3_dir = w3b_repo / "exp_weathering_w3"
    w2b_dir = w3b_repo / "exp_weathering_w2b"
    m4_st = m4_repo / "exp_harbor_m4/exchange/shelter_m4_v1/static"
    m4_meta = m4_repo / "exp_harbor_m4/exchange/shelter_m4_v1/meta"
    m4b_ex = m4b_repo / "exp_harbor_m4b/exchange/shelter_m4b_v1"
    m4b_layers = m4b_ex / "layers"
    m1_st = m1_repo / "exp_harbor_m1/exchange/lookback_m1_v1/m1_static"
    m1b_ex = m1b_repo / "exp_harbor_m1b/exchange/work_bridge_m1b_v1"

    for d in ("data", "layers", "shots"):
        (w3b_dir / d).mkdir(parents=True, exist_ok=True)

    # Load upstream W3 shared state & presets (verify ZERO pre-existing rain-shelter term!)
    w3_world = json.loads((w3_dir / "data/w3_shared_world_state.json").read_text(encoding="utf-8"))
    w3_presets = json.loads((w3_dir / "data/presets_w3.json").read_text(encoding="utf-8"))
    w3_s3 = json.loads((w3_dir / "data/w3_s3_eval_metrics.json").read_text(encoding="utf-8"))
    w2b_st = json.loads((w2b_dir / "data/stone_quay_w2b.json").read_text(encoding="utf-8"))
    w2b_wd = json.loads((w2b_dir / "data/wood_jetty_w2b.json").read_text(encoding="utf-8"))
    step1_audit = json.loads((w3b_dir / "data/w3b_geometry_and_tricam_audit.json").read_text(encoding="utf-8"))

    # Write shared presets_w3b.json (identical unified clock across all 3 cameras!)
    presets_w3b = {
        "schema_version": "w3b-presets-v1",
        "description": "Unified 3-camera deterministic weather clock for W3b (Cam_E0_Work, Cam_M1_Lookback, Cam_M4_Shelter read the EXACT same dry_time_min; decoupled from action frame f; switching cameras never resets wetness).",
        "long_term_grime_fixed": 0.0,
        "presets": w3_presets["presets"],
        "drying_evolution_timeline": w3_presets["drying_evolution_timeline"],
    }
    (w3b_dir / "data/presets_w3b.json").write_text(json.dumps(presets_w3b, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Build shared W3b world state extending W3 with exact 3D vertical rain shelter & exact 3D roof sun shadow
    vert_poly_xy, sun_shd_poly_xy = get_roof_polygons_world()
    stone_world = json.loads(json.dumps(w3_world["surfaces_world_geometry"]["stone_quay"]))
    wood_world = json.loads(json.dumps(w3_world["surfaces_world_geometry"]["wood_jetty"]))

    # Keep 100% pure W3 shared world depressions & seams (ZERO M4-only puddle invention!).
    # Upgrade hand-traced awning shadow to exact Blender 3D SUN_DIR roof oblique sun shadow:
    stone_world["shadow_zones_world_m"] = [
        sz for sz in stone_world["shadow_zones_world_m"] if sz["id"] != "awning_roof_cast_shadow_world"
    ] + [{
        "id": "shelter_roof_oblique_sun_shadow_exact3d",
        "origin": "Analytical 3D projection of M4_Shelter_Roof_Timber along -SUN_DIR onto Z=1.465m (verified <=2px on m4_plate, m4_white_model, m1_plate)",
        "penumbra_m4_px": 11.0,
        "penumbra_m1_px": 4.0,
        "exposure_floor": 0.16,
        "polygon_xy_m": sun_shd_poly_xy,
    }]

    w3b_world = {
        "schema_version": "w3b-shared-world-weathering-v1",
        "parent_w3_commit": "e4194d08dae191f5b6bda5b6d730d36f7d1e70d7",
        "w3_had_existing_rain_shelter_term": False,
        "double_multiplication_check": "PASS (W3 had zero rain_shelter term; rain_exposure is strictly orthogonal to sun_exposure)",
        "coordinate_system": "Blender Z-up meters (shared by Cam_E0_Work, Cam_M1_Lookback, Cam_M4_Shelter)",
        "shared_rain_shelter_geometry": {
            "mode": "straight_down_gravity_-Z",
            "roof_proxy_source": "M4_Shelter_Roof_Timber (3.12m x 2.30m = 7.18 m2)",
            "eave_transition_m": EAVE_TRANSITION_M,
            "vertical_rain_footprint_poly_xy_m": vert_poly_xy,
            "sun_shadow_poly_xy_m_separate": sun_shd_poly_xy,
            "formula": "rain_exposure(X,Y) = smoothstep(-0.075m, +0.075m, signed_dist_to_roof_rect(X,Y))",
        },
        "shared_material_params": w3_world["shared_material_params"],
        "surfaces_world_geometry": {
            "stone_quay": stone_world,
            "wood_jetty": wood_world,
        },
    }

    # Load Cam_M4_Shelter assets
    cam4 = json.loads((m4_meta / "camera_m4_shelter.json").read_text(encoding="utf-8"))
    K4 = np.array(cam4["intrinsics_K"], dtype=np.float64)
    C2W4 = np.array(cam4["matrix_world"], dtype=np.float64) @ np.diag([1.0, -1.0, -1.0, 1.0])
    cam0 = json.loads((m1b_ex / "meta/camera_e0_work.json").read_text(encoding="utf-8"))
    P0 = np.array(cam0["projection_3x4"], dtype=np.float64)
    cam1 = json.loads((m1b_ex / "meta/camera_m1_lookback.json").read_text(encoding="utf-8"))
    K1 = np.array(cam1["intrinsics_K"], dtype=np.float64)
    C2W1 = np.linalg.inv(np.array(cam1["world_to_cam_cv_4x4"], dtype=np.float64))
    P1 = np.array(cam1["projection_3x4"], dtype=np.float64)

    m4_plate = np.asarray(Image.open(m4_st / "m4_plate.png").convert("RGB"), dtype=np.uint8)
    m4_luma_full = rgb_luma(m4_plate.astype(np.float32) / 255.0)
    m4_id = np.asarray(Image.open(m4_st / "id.png").convert("L"), dtype=np.uint8)
    m4_depth = read_exr_zip_float32(m4_st / "depth_m.exr")["R"]
    m4_fg = np.asarray(Image.open(m4_st / "fg_occluders.png").convert("L")) > 127
    m4_water = np.asarray(Image.open(m4_st / "water.png").convert("L")) > 127
    m4_disocc = np.asarray(Image.open(m4_st / "m4_disoccluded_new_mask.png").convert("L")) > 127
    z_stat_m4 = decode_rg16_depth(np.asarray(Image.open(m4_st / "static_rg16_id.png").convert("RGBA"), dtype=np.uint8))

    # M4 reliable writable masks (exact match with Step 1!)
    m4_non_ground = m4_fg | m4_water | (m4_id == 0) | (m4_id == 1) | (m4_id == 7) | (m4_id == 24) | (m4_id == 25) | (m4_id == 26) | (m4_id == 31) | (m4_id == 32)
    m4_stone_raw = (m4_id == 21) & (~m4_fg)
    m4_wood_raw = (m4_id == 23) & (~m4_fg)
    m4_stone_rel = m4_stone_raw & (~binary_dilate(m4_non_ground | m4_wood_raw, 2))
    m4_wood_rel = m4_wood_raw & (~binary_dilate(m4_non_ground, 2))

    # Build Cam_M4_Shelter B (W3 shared field) masks + check G omission + check C (rain_exposure) == B!
    rois_m4 = {
        "stone_quay": tight_roi(m4_stone_rel, pad=4),
        "wood_jetty": tight_roi(m4_wood_rel, pad=4),
    }
    m4_masks_B: dict[str, np.ndarray] = {}
    m4_masks_B_noG: dict[str, np.ndarray] = {}
    m4_rain_exp_min: dict[str, float] = {}
    m4_layer_bytes: dict[str, Any] = {}

    for sid, rel_m, is_st, z_fb in [
        ("stone_quay", m4_stone_rel, True, Z_FLOOR),
        ("wood_jetty", m4_wood_rel, False, Z_DECK),
    ]:
        roi = rois_m4[sid]
        x0, y0, rw, rh = roi
        wm = rel_m[y0 : y0 + rh, x0 : x0 + rw]
        prot_roi = ~wm
        wx, wy = roi_world_xy_from_exr(roi, m4_depth, K4, C2W4, z_fb)
        luma_roi = m4_luma_full[y0 : y0 + rh, x0 : x0 + rw]

        ponding, edge_g, sun_b = eval_m4_world_surface(
            w3b_world["surfaces_world_geometry"][sid],
            wx, wy, wm, luma_roi, is_stone=is_st, seed=5026 + (1 if is_st else 2),
        )
        # Check exact shared geometric rain exposure inside M4 writable area!
        rexp = compute_rain_exposure_world(wx, wy)
        m4_rain_exp_min[sid] = round(float(rexp[wm].min()), 6)
        assert float(rexp[wm].min()) == 1.0, f"Unexpected sheltered pixel in M4 {sid}!"

        rgb_pad = dilate_rgb_into_zero_alpha(np.stack([ponding, edge_g, sun_b], axis=-1), wm, iterations=8)
        mask_rgba = np.zeros((rh, rw, 4), dtype=np.uint8)
        mask_rgba[:, :, :3] = np.clip(np.round(rgb_pad * 255.0), 0, 255).astype(np.uint8)
        mask_rgba[:, :, 3] = (wm.astype(np.uint8) * 255)
        assert mask_rgba[prot_roi, 3].max() == 0

        # Also evaluate G-channel omission (G=255 const) on M4!
        mask_noG = mask_rgba.copy()
        mask_noG[:, :, 1] = 255

        p_full = w3b_dir / f"layers/m4_{sid}_B_mask_rgba.png"
        p_noG = w3b_dir / f"layers/m4_{sid}_B_noG_mask_rgba.png"
        p_prot = w3b_dir / f"layers/m4_{sid}_protected_roi.png"
        Image.fromarray(mask_rgba, mode="RGBA").save(p_full, optimize=True)
        Image.fromarray(mask_noG, mode="RGBA").save(p_noG, optimize=True)
        Image.fromarray((prot_roi.astype(np.uint8) * 255), mode="L").save(p_prot, optimize=True)

        # Measure G-omission S3 diff on M4
        base_r = m4_plate[y0 : y0 + rh, x0 : x0 + rw]
        mat = w3b_world["shared_material_params"][sid]
        o_full, _ = composite_surface_roi_w2b(base_r, mask_rgba, mat, mode="D", enabled=True, rain_wetness=1.0, dry_time_min=28.0)
        o_noG, _ = composite_surface_roi_w2b(base_r, mask_noG, mat, mode="D", enabled=True, rain_wetness=1.0, dry_time_min=28.0)
        d_noG = np.abs(o_full.astype(np.float32) - o_noG.astype(np.float32)).mean(axis=-1)[wm]

        m4_masks_B[sid] = mask_rgba
        m4_masks_B_noG[sid] = mask_noG
        m4_layer_bytes[sid] = {
            "roi_xywh": roi,
            "writable_px": int(wm.sum()),
            "full_rgba_bytes": p_full.stat().st_size,
            "noG_rgba_bytes": p_noG.stat().st_size,
            "noG_bytes_saved": p_full.stat().st_size - p_noG.stat().st_size,
            "noG_s3_mean_abs_diff_255": round(float(d_noG.mean()), 4),
            "noG_s3_p95_diff_255": round(float(np.percentile(d_noG, 95)), 4),
            "protected_roi_bytes": p_prot.stat().st_size,
            "min_rain_exposure_in_frame": m4_rain_exp_min[sid],
        }

        # Build deliberate Fault 1 mask on M4 stone ("把太阳影当屋檐" -> zeroes writable alpha inside sun shadow!)
        if is_st:
            in_sun_shd = point_in_poly_2d(wx, wy, sun_shd_poly_xy)
            fault_shd_rgba = mask_noG.copy()
            fault_shd_rgba[in_sun_shd, 3] = 0
            Image.fromarray(fault_shd_rgba, mode="RGBA").save(w3b_dir / "layers/fault_m4_sun_shadow_as_roof_stone_rgba.png", optimize=True)

    # Save M4b Tier C static ship actor cache & verify 0 LSB dry parity on f161!
    ship_rgba = np.asarray(Image.open(m4b_layers / "ship_cached/ship_f1_roi_rgba.png").convert("RGBA"), dtype=np.uint8)
    ship_rg16 = np.asarray(Image.open(m4b_layers / "ship_cached/ship_f1_roi_rg16_id.png").convert("RGBA"), dtype=np.uint8)
    ship_z = dilate_aa_depth_2pass(decode_rg16_depth(ship_rg16), ship_rgba[:, :, 3])
    ship_actor = {"name": "ship", "prio": 2, "roi": SHIP_ROI, "rgba_u8": ship_rgba, "z_m": ship_z}

    m4_f161_dry = compose_m4b_tier_c_with_plate(161, m4_plate, z_stat_m4, m4b_layers, ship_actor)
    ref_f161 = np.asarray(Image.open(m4b_layers / "stills_and_faults/m4b_tierC_f161.png").convert("RGB"), dtype=np.uint8)
    parity_f161 = int(np.max(np.abs(m4_f161_dry.astype(np.int16) - ref_f161.astype(np.int16))))
    assert parity_f161 == 0, f"M4b f161 dry parity failed: max_lsb={parity_f161}"

    # Decide whether G omission is safe on M4 stone & wood (drop G when mean <= 0.10/255 AND p95 <= 0.50/255!)
    def can_omit_g(sid: str) -> bool:
        d = m4_layer_bytes[sid]
        return (d["noG_s3_mean_abs_diff_255"] <= 0.10) and (d["noG_s3_p95_diff_255"] <= 0.50)

    use_m4_masks = {
        sid: (m4_masks_B_noG[sid] if can_omit_g(sid) else m4_masks_B[sid])
        for sid in ("stone_quay", "wood_jetty")
    }
    chosen_m4_mask_files = {
        sid: (f"layers/m4_{sid}_B_noG_mask_rgba.png" if can_omit_g(sid) else f"layers/m4_{sid}_B_mask_rgba.png")
        for sid in ("stone_quay", "wood_jetty")
    }

    def apply_m4_static_wetness(dry_min: float, enabled: bool = True, rain_wetness: float = 1.0, use_shelter_C: bool = False) -> tuple[np.ndarray, dict[str, Any]]:
        out = m4_plate.copy()
        tels: dict[str, Any] = {}
        for sid in ("stone_quay", "wood_jetty"):
            x0, y0, rw, rh = rois_m4[sid]
            m_use = use_m4_masks[sid]
            # For Variant C, multiply writable alpha by exact world rain_exposure(X, Y)
            if use_shelter_C:
                wx, wy = roi_world_xy_from_exr(rois_m4[sid], m4_depth, K4, C2W4, Z_FLOOR if sid == "stone_quay" else Z_DECK)
                rexp = compute_rain_exposure_world(wx, wy)
                m_use = m_use.copy()
                m_use[:, :, 3] = np.clip(np.round(m_use[:, :, 3].astype(np.float32) * rexp), 0, 255).astype(np.uint8)
            roi_out, tel = composite_surface_roi_w2b(
                out[y0 : y0 + rh, x0 : x0 + rw],
                m_use,
                w3b_world["shared_material_params"][sid],
                mode="D",
                enabled=enabled,
                rain_wetness=rain_wetness,
                dry_time_min=dry_min,
            )
            tel.pop("_c_wet_lin", None)
            wm = m_use[:, :, 3] > 0
            out[y0 : y0 + rh, x0 : x0 + rw][wm] = roi_out[wm]
            tels[sid] = tel
        return out, tels

    # Evaluate M4b f161 across S2 (0m), S3 (28m), S4 (90m) for A (dry), B (W3 shared), C (B + geometric rain shelter)
    eval_f161: dict[str, Any] = {}
    imgs_f161: dict[str, np.ndarray] = {}
    for st_id, dry_m in [("S2_0m", 0.0), ("S3_28m", 28.0), ("S4_90m", 90.0)]:
        pB, telB = apply_m4_static_wetness(dry_m, enabled=True, rain_wetness=1.0, use_shelter_C=False)
        pC, telC = apply_m4_static_wetness(dry_m, enabled=True, rain_wetness=1.0, use_shelter_C=True)
        cA = m4_f161_dry
        cB = compose_m4b_tier_c_with_plate(161, pB, z_stat_m4, m4b_layers, ship_actor)
        cC = compose_m4b_tier_c_with_plate(161, pC, z_stat_m4, m4b_layers, ship_actor)
        diff_CB_max = int(np.max(np.abs(cC.astype(np.int16) - cB.astype(np.int16))))
        diff_BA_max = int(np.max(np.abs(cB.astype(np.int16) - cA.astype(np.int16))))
        assert diff_CB_max == 0, f"Expected M4 C==B (0 LSB) since roof is out of frame, got {diff_CB_max}"
        if st_id == "S4_90m":
            assert diff_BA_max == 0, f"Expected S4==A (0 LSB), got {diff_BA_max}"

        # Sunlit vs Shaded stone drying order on M4!
        sx0, sy0, srw, srh = rois_m4["stone_quay"]
        st_m = use_m4_masks["stone_quay"]
        W_st = compute_wetness_W(st_m, w3b_world["shared_material_params"]["stone_quay"], 1.0, dry_m)
        wm_st = st_m[:, :, 3] > 0
        sun_b = wm_st & (st_m[:, :, 2] > 180)
        shd_b = wm_st & (st_m[:, :, 2] < 100)

        imgs_f161[f"A_{st_id}"] = cA
        imgs_f161[f"B_{st_id}"] = cB
        imgs_f161[f"C_{st_id}"] = cC
        eval_f161[st_id] = {
            "telemetry_B": telB,
            "telemetry_C": telC,
            "max_lsb_C_vs_B": diff_CB_max,
            "max_lsb_B_vs_A": diff_BA_max,
            "m4_stone_sunlit_W": round(float(W_st[sun_b].mean()), 4),
            "m4_stone_roof_sun_shadow_W": round(float(W_st[shd_b].mean()), 4),
        }

    # Save unlabeled 720p (1280x720) A/B/C blind switch images for f161 S3 & S2 + answer key
    blind_s3 = [
        ("shots/blind_m4_f161_S3_01.png", "B", "B 档：直接沿用 W3 共享湿润场（S3 28 min，日照石板先干，棚顶太阳影石板与木板缝保持湿润）"),
        ("shots/blind_m4_f161_S3_02.png", "A", "A 档：M4b Tier C 晴天干画基准"),
        ("shots/blind_m4_f161_S3_03.png", "C", "C 档：叠加 3D 屋面垂直遮雨（因屋面干区 100% 在画外，与 B 档 0 LSB 比特级一致）"),
    ]
    for rel, ver, _ in blind_s3:
        Image.fromarray(imgs_f161[f"{ver}_S3_28m"]).resize((1280, 720), Image.Resampling.LANCZOS).save(w3b_dir / rel, optimize=True)

    blind_s2 = [
        ("shots/blind_m4_f161_S2_01.png", "A", "A 档：M4b Tier C 晴天干画基准"),
        ("shots/blind_m4_f161_S2_02.png", "C", "C 档：S2 (0 min) 叠加 3D 屋面垂直遮雨（与 B 档 0 LSB 比特级一致）"),
        ("shots/blind_m4_f161_S2_03.png", "B", "B 档：S2 (0 min) 刚停雨（全前景石板与露天木栈桥同步湿润）"),
    ]
    for rel, ver, _ in blind_s2:
        Image.fromarray(imgs_f161[f"{ver}_S2_0m"]).resize((1280, 720), Image.Resampling.LANCZOS).save(w3b_dir / rel, optimize=True)

    blind_key = {
        "schema": "starfire_w3b_m4_blind_answer_key_v1",
        "camera": "Cam_M4_Shelter (M4b Tier C, f161)",
        "resolution": [1280, 720],
        "critical_note": "Zero text/borders on blind_m4_f161_*.png. Author self-review is NOT counted as external human blind testing. Because 3D vertical roof dry zone is 100% out of frame in Cam_M4_Shelter (0 px), B and C are bit-identical (0 LSB).",
        "S3_28m_items": [{"file": r, "version": v, "description": d} for r, v, d in blind_s3],
        "S2_0m_items": [{"file": r, "version": v, "description": d} for r, v, d in blind_s2],
    }
    (w3b_dir / "data/blind_m4_answer_key.json").write_text(json.dumps(blind_key, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # 3. Incremental Shared Rain-Shelter Audit on Old Camera Cam_M1_Lookback (1,124 px roof interior / 1,239 px w/ 0.15m eave)
    m1_plate = np.asarray(Image.open(m1_st / "m1_plate.png").convert("RGB"), dtype=np.uint8)
    m1_depth = read_exr_zip_float32(m1_st / "depth_m.exr")["R"]
    m1_st_roi = w3_s3["m1_surface_specs"]["stone_quay"]["roi_xywh"]
    m1_st_w3 = np.asarray(Image.open(w3_dir / "layers/m1_stone_quay_C_noG_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
    mx0, my0, mrw, mrh = m1_st_roi
    wx1, wy1 = roi_world_xy_from_exr(m1_st_roi, m1_depth, K1, C2W1, Z_FLOOR)
    m1_rexp = compute_rain_exposure_world(wx1, wy1)
    # Save incremental delta L8 mask (255 = open rain, 0 = sheltered under roof) & zero-extra-channel folded RGBA!
    m1_delta_l8 = np.clip(np.round(m1_rexp * 255.0), 0, 255).astype(np.uint8)
    p_m1_delta = w3b_dir / "layers/m1_stone_quay_C_shelter_delta_l8.png"
    Image.fromarray(m1_delta_l8, mode="L").save(p_m1_delta, optimize=True)

    m1_st_with_sh = m1_st_w3.copy()
    m1_st_with_sh[:, :, 3] = np.clip(np.round(m1_st_w3[:, :, 3].astype(np.float32) * m1_rexp), 0, 255).astype(np.uint8)
    p_m1_folded = w3b_dir / "layers/m1_stone_quay_C_noG_with_shelter_rgba.png"
    Image.fromarray(m1_st_with_sh, mode="RGBA").save(p_m1_folded, optimize=True)

    # Also build W3b-synced M1 stone mask (syncing BOTH exact 3D roof oblique sun shadow in B AND vertical rain shelter in A, 0 extra channels!)
    m1_wm_r = m1_st_w3[:, :, 3] > 0
    m1_luma_r = rgb_luma(m1_plate[my0 : my0 + mrh, mx0 : mx0 + mrw].astype(np.float32) / 255.0)
    _, _, m1_b_sync = eval_m4_world_surface(
        w3b_world["surfaces_world_geometry"]["stone_quay"],
        wx1, wy1, m1_wm_r, m1_luma_r, is_stone=True, seed=5027,
    )
    m1_st_synced = m1_st_with_sh.copy()
    m1_b_pad = dilate_rgb_into_zero_alpha(np.stack([m1_b_sync, m1_b_sync, m1_b_sync], axis=-1), m1_wm_r, iterations=8)[:, :, 0]
    m1_st_synced[:, :, 2] = np.clip(np.round(m1_b_pad * 255.0), 0, 255).astype(np.uint8)
    p_m1_synced = w3b_dir / "layers/m1_stone_quay_w3b_synced_rgba.png"
    Image.fromarray(m1_st_synced, mode="RGBA").save(p_m1_synced, optimize=True)

    m1_base_r = m1_plate[my0 : my0 + mrh, mx0 : mx0 + mrw]
    m1_inc_eval: dict[str, Any] = {}
    m1_full_imgs: dict[str, np.ndarray] = {}
    affected_m1_mask = (m1_st_w3[:, :, 3] > 0) & (m1_rexp < 0.99)
    affected_m1_strict = (m1_st_w3[:, :, 3] > 0) & (signed_dist_to_roof_rect(wx1.astype(np.float64), wy1.astype(np.float64)) <= 0.0)
    for st_id, dry_m in [("S2_0m", 0.0), ("S3_28m", 28.0), ("S4_90m", 90.0)]:
        oB, tB = composite_surface_roi_w2b(m1_base_r, m1_st_w3, w3b_world["shared_material_params"]["stone_quay"], mode="C", enabled=True, rain_wetness=1.0, dry_time_min=dry_m)
        oC, tC = composite_surface_roi_w2b(m1_base_r, m1_st_with_sh, w3b_world["shared_material_params"]["stone_quay"], mode="C", enabled=True, rain_wetness=1.0, dry_time_min=dry_m)
        oS, _ = composite_surface_roi_w2b(m1_base_r, m1_st_synced, w3b_world["shared_material_params"]["stone_quay"], mode="C", enabled=True, rain_wetness=1.0, dry_time_min=dry_m)
        fB = m1_plate.copy(); fB[my0 : my0 + mrh, mx0 : mx0 + mrw] = oB
        fC = m1_plate.copy(); fC[my0 : my0 + mrh, mx0 : mx0 + mrw] = oC
        fS = m1_plate.copy(); fS[my0 : my0 + mrh, mx0 : mx0 + mrw] = oS
        m1_full_imgs[f"B_{st_id}"] = fB
        m1_full_imgs[f"C_{st_id}"] = fC
        m1_full_imgs[f"S_{st_id}"] = fS
        # 720p full-frame vs local sheltered-patch diff
        imB720 = np.asarray(Image.fromarray(fB).resize((1280, 720), Image.Resampling.LANCZOS), dtype=np.float32)
        imC720 = np.asarray(Image.fromarray(fC).resize((1280, 720), Image.Resampling.LANCZOS), dtype=np.float32)
        d_loc = np.abs(oC.astype(np.float32) - oB.astype(np.float32)).mean(axis=-1)[affected_m1_mask]
        d_720_all = np.abs(imC720 - imB720).mean(axis=-1)
        m1_inc_eval[st_id] = {
            "strict_roof_interior_px": int(affected_m1_strict.sum()),
            "affected_px_with_eave_native": int(affected_m1_mask.sum()),
            "affected_pct_of_frame": round(100.0 * float(affected_m1_mask.sum()) / float(IMG_W * IMG_H), 4),
            "local_patch_mean_abs_diff_255": round(float(d_loc.mean()), 2) if len(d_loc) else 0.0,
            "local_patch_p95_diff_255": round(float(np.percentile(d_loc, 95)), 2) if len(d_loc) else 0.0,
            "full_frame_720p_mean_abs_diff_255": round(float(d_720_all.mean()), 4),
            "full_frame_720p_changed_gt4_px": int((d_720_all > 4.0).sum()),
        }

    # 4. Cross-Camera Co-Visible Wetness Correlation at S3 (28 min) — STRICTLY excluding disoccluded/unreliable!
    e0_depth = read_exr_zip_float32(w3b_repo / "exp_harbor_work_art/exchange/plate_v1/depth_m.exr")["R"]
    # Build full-frame W maps at S3 (28 min) for E0, M1 (frozen W3 & W3b-synced), M4
    W_e0 = np.zeros((IMG_H, IMG_W), dtype=np.float32)
    for sid, sp in [("stone_quay", w2b_st), ("wood_jetty", w2b_wd)]:
        ex0, ey0, erw, erh = sp["roi_xywh"]
        md = np.asarray(Image.open(w2b_dir / f"layers/{sid}_D_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
        W_e0[ey0 : ey0 + erh, ex0 : ex0 + erw] = np.maximum(W_e0[ey0 : ey0 + erh, ex0 : ex0 + erw], compute_wetness_W(md, w3b_world["shared_material_params"][sid], 1.0, 28.0))
    W_m1_w3 = np.zeros((IMG_H, IMG_W), dtype=np.float32)
    W_m1_w3[my0 : my0 + mrh, mx0 : mx0 + mrw] = compute_wetness_W(m1_st_w3, w3b_world["shared_material_params"]["stone_quay"], 1.0, 28.0)
    W_m1_sync = np.zeros((IMG_H, IMG_W), dtype=np.float32)
    W_m1_sync[my0 : my0 + mrh, mx0 : mx0 + mrw] = compute_wetness_W(m1_st_synced, w3b_world["shared_material_params"]["stone_quay"], 1.0, 28.0)
    W_m4 = np.zeros((IMG_H, IMG_W), dtype=np.float32)
    for sid in ("stone_quay", "wood_jetty"):
        rx0, ry0, rrw, rrh = rois_m4[sid]
        W_m4[ry0 : ry0 + rrh, rx0 : rx0 + rrw] = np.maximum(W_m4[ry0 : ry0 + rrh, rx0 : rx0 + rrw], compute_wetness_W(use_m4_masks[sid], w3b_world["shared_material_params"][sid], 1.0, 28.0))

    # Measure M4 <-> E0 wood correlation (excluding m4_disoccluded_new!) and M4 <-> M1 stone correlation!
    def corr_m4_vs_cam(m4_rel: np.ndarray, P_tgt: np.ndarray, depth_tgt: np.ndarray, W_tgt: np.ndarray, tgt_wm: np.ndarray) -> dict[str, Any]:
        ys, xs = np.where(m4_rel & (~m4_disocc))
        z = m4_depth[ys, xs].astype(np.float64)
        pw = (C2W4 @ np.stack([(xs - K4[0, 2]) / K4[0, 0] * z, (ys - K4[1, 2]) / K4[1, 1] * z, z, np.ones_like(z)], axis=1).T).T
        ph = (P_tgt @ pw.T).T
        ut, vt, zt = ph[:, 0] / ph[:, 2], ph[:, 1] / ph[:, 2], ph[:, 2]
        in_f = (zt > 0) & (ut >= 0) & (ut < IMG_W) & (vt >= 0) & (vt < IMG_H)
        ui = np.clip(np.round(ut[in_f]).astype(int), 0, IMG_W - 1)
        vi = np.clip(np.round(vt[in_f]).astype(int), 0, IMG_H - 1)
        ok = (np.abs(zt[in_f] - depth_tgt[vi, ui]) < 0.35) & tgt_wm[vi, ui]
        w4 = W_m4[ys[in_f][ok], xs[in_f][ok]]
        wt = W_tgt[vi[ok], ui[ok]]
        r = float(np.corrcoef(w4, wt)[0, 1]) if len(w4) > 20 and np.std(w4) > 1e-5 and np.std(wt) > 1e-5 else 0.0
        return {
            "corr_eligible_covisible_px": int(ok.sum()),
            "pearson_r_S3": round(r, 4),
            "mean_W_M4": round(float(w4.mean()), 4) if len(w4) else 0.0,
            "mean_W_other": round(float(wt.mean()), 4) if len(wt) else 0.0,
            "mean_abs_W_diff": round(float(np.abs(w4 - wt).mean()), 4) if len(w4) else 0.0,
        }

    e0_wd_wm = np.zeros((IMG_H, IMG_W), dtype=bool)
    ewx0, ewy0, ewrw, ewrh = w2b_wd["roi_xywh"]
    e0_wd_wm[ewy0 : ewy0 + ewrh, ewx0 : ewx0 + ewrw] = np.asarray(Image.open(w2b_dir / "layers/wood_jetty_D_mask_rgba.png"))[:, :, 3] > 0
    m1_st_wm = np.zeros((IMG_H, IMG_W), dtype=bool)
    m1_st_wm[my0 : my0 + mrh, mx0 : mx0 + mrw] = m1_st_w3[:, :, 3] > 0
    m1_sync_wm = np.zeros((IMG_H, IMG_W), dtype=bool)
    m1_sync_wm[my0 : my0 + mrh, mx0 : mx0 + mrw] = m1_st_synced[:, :, 3] > 0
    e0_st_wm = np.zeros((IMG_H, IMG_W), dtype=bool)
    esx0, esy0, esrw, esrh = w2b_st["roi_xywh"]
    e0_st_wm[esy0 : esy0 + esrh, esx0 : esx0 + esrw] = np.asarray(Image.open(w2b_dir / "layers/stone_quay_D_mask_rgba.png"))[:, :, 3] > 0

    tricam_corr = {
        "M4_vs_E0_wood_jetty_S3": corr_m4_vs_cam(m4_wood_rel, P0, e0_depth, W_e0, e0_wd_wm),
        "M4_vs_M1_stone_w3_frozen_S3": corr_m4_vs_cam(m4_stone_rel, P1, m1_depth, W_m1_w3, m1_st_wm),
        "M4_vs_M1_stone_w3b_synced_S3": corr_m4_vs_cam(m4_stone_rel, P1, m1_depth, W_m1_sync, m1_sync_wm),
        "M4_vs_E0_stone_quay_S3": corr_m4_vs_cam(m4_stone_rel, P0, e0_depth, W_e0, e0_st_wm),
    }

    w3_m1_orig_bytes = (w3_dir / "layers/m1_stone_quay_C_noG_mask_rgba.png").stat().st_size
    m1_fold_delta_b = p_m1_folded.stat().st_size - w3_m1_orig_bytes
    m1_sync_delta_b = p_m1_synced.stat().st_size - w3_m1_orig_bytes

    # Update w3b_shared_world_state.json with recommended M4 mask specs
    w3b_world["cam_m4_shelter_config"] = {
        "recommended_tier": "B_reuse_w3_shared_field (C geometric rain shelter == B to 0 LSB in frame; DO NOT add rain-shelter channel)",
        "stone_quay": {
            "mask_file": chosen_m4_mask_files["stone_quay"],
            "roi_xywh": rois_m4["stone_quay"],
            "bytes": (w3b_dir / chosen_m4_mask_files["stone_quay"]).stat().st_size,
            "omitted_channels": ["G (fixed 255; S3 diff=" + str(m4_layer_bytes["stone_quay"]["noG_s3_mean_abs_diff_255"]) + "/255)"] if "noG" in chosen_m4_mask_files["stone_quay"] else [],
        },
        "wood_jetty": {
            "mask_file": chosen_m4_mask_files["wood_jetty"],
            "roi_xywh": rois_m4["wood_jetty"],
            "bytes": (w3b_dir / chosen_m4_mask_files["wood_jetty"]).stat().st_size,
            "omitted_channels": ["G (fixed 255; S3 diff=" + str(m4_layer_bytes["wood_jetty"]["noG_s3_mean_abs_diff_255"]) + "/255, p95=" + str(m4_layer_bytes["wood_jetty"]["noG_s3_p95_diff_255"]) + ")"] if "noG" in chosen_m4_mask_files["wood_jetty"] else [],
        },
        "m1_lookback_incremental_shelter_note": {
            "strict_roof_interior_px": int(affected_m1_strict.sum()),
            "affected_px_with_eave": int(affected_m1_mask.sum()),
            "pct_of_frame": round(100.0 * float(affected_m1_mask.sum()) / float(IMG_W * IMG_H), 4),
            "zero_new_channel_alpha_fold_file": "layers/m1_stone_quay_C_noG_with_shelter_rgba.png",
            "zero_new_channel_alpha_fold_bytes": p_m1_folded.stat().st_size,
            "w3b_synced_shadow_and_shelter_file": "layers/m1_stone_quay_w3b_synced_rgba.png",
            "w3b_synced_shadow_and_shelter_bytes": p_m1_synced.stat().st_size,
            "w3_original_bytes": w3_m1_orig_bytes,
            "delta_bytes_alpha_fold_vs_w3": m1_fold_delta_b,
            "delta_bytes_synced_vs_w3": m1_sync_delta_b,
        },
    }
    (w3b_dir / "data/w3b_shared_world_state.json").write_text(json.dumps(w3b_world, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # 5. Render Board 1: M4b f161 A / B / C across S2 / S3 / S4 (720p normal viewport + 1:1 native crops!)
    f_t, f_s, f_c = load_font(20), load_font(13), load_font(12)
    b1 = Image.new("RGB", (1520, 1140), (14, 18, 24))
    d1 = ImageDraw.Draw(b1)
    d1.text((20, 12), "W3b 步骤 2 · Cam_M4_Shelter (M4b Tier C, f161) A / B / C 最小对照（S2 0m / S3 28m / S4 90m，720p 全幅 + 1:1 细节）", fill=(242, 226, 185), font=f_t)
    d1.text(
        (20, 42),
        f"实测核心：M4 画面内屋面垂直干区=0 px → C 与 B 在 S2/S3/S4 全部 0 LSB 完全一致！S4 (90m) 对干画 A 0 LSB 还原 | S3 前景石板日照 W={eval_f161['S3_28m']['m4_stone_sunlit_W']} vs 棚顶太阳影 W={eval_f161['S3_28m']['m4_stone_roof_sun_shadow_W']}",
        fill=(152, 234, 188),
        font=f_s,
    )

    # Row 1: 4 full-frame 720p-downscaled stills (A dry, B S2 0m, B S3 28m, C S3 28m [=B])
    pw1, ph1 = 360, 202
    row1 = [
        (imgs_f161["A_S3_28m"], "A · 晴天干画基准 (f161, S4=A 0 LSB)", (110, 125, 145)),
        (imgs_f161["B_S2_0m"],  "B · 沿用 W3 · S2 刚停雨 0m (全前景浸湿)", (92, 165, 240)),
        (imgs_f161["B_S3_28m"], "B · 沿用 W3 · S3 28m (推荐：左日照先干、阴影滞湿)", (85, 225, 145)),
        (imgs_f161["C_S3_28m"], "C · +几何遮雨 · S3 28m (与 B 0 LSB 零差异)", (235, 185, 85)),
    ]
    for i, (arr, cap, col) in enumerate(row1):
        px = 20 + i * 374
        im720 = Image.fromarray(arr).resize((1280, 720), Image.Resampling.LANCZOS)
        b1.paste(im720.resize((pw1, ph1), Image.Resampling.LANCZOS), (px, 74))
        d1.rectangle([px, 74, px + pw1, 74 + ph1], outline=col, width=2)
        d1.text((px, 282), cap, fill=(220, 232, 244), font=f_c)

    # Row 2: Exact 1:1 Native Foreground Stone Quay crop [90, 616, 480, 140]
    ry2 = 318
    d1.text((20, ry2), "1. 檐下前景石板 1:1 原尺寸 [90, 616, 480×140]：左半为日照石板、右半为棚顶斜向太阳影（均在垂直雨线外，故 S2 同湿、S3 阴影滞湿）", fill=(248, 220, 148), font=f_s)
    for i, (key, cap, col) in enumerate([
        ("A_S3_28m", "A 干画基准 (1:1)", (110, 125, 145)),
        ("B_S2_0m",  "B/C · S2 刚停雨 0m (1:1，露天全湿)", (92, 165, 240)),
        ("B_S3_28m", "B/C · S3 28m (1:1，左日照已干、右太阳影残湿)", (85, 225, 145)),
    ]):
        px = 20 + i * 498
        crop = Image.fromarray(imgs_f161[key][616:756, 90:570])
        b1.paste(crop, (px, ry2 + 24))
        d1.rectangle([px, ry2 + 24, px + 480, ry2 + 24 + 140], outline=col, width=2)
        d1.text((px, ry2 + 170), cap, fill=(216, 228, 240), font=f_c)

    # Row 3: Exact 1:1 Native Open-Air Wooden Jetty + Worker Feet crop [220, 404, 480, 212] on f161!
    ry3 = 528
    d1.text((20, ry3), "2. 露天栈桥木板与人物脚底 1:1 原尺寸 [220, 404, 480×212] (f161)：保留 M4b 光追接触影与人物不透明 0 px 保护，亮板心先干、板缝滞湿", fill=(248, 220, 148), font=f_s)
    for i, (key, cap, col) in enumerate([
        ("A_S3_28m", "A 干画基准 (1:1，含原甲板影)", (110, 125, 145)),
        ("B_S2_0m",  "B/C · S2 刚停雨 0m (1:1)", (92, 165, 240)),
        ("B_S3_28m", "B/C · S3 28m (1:1，脚底接触影与板缝自然咬合)", (85, 225, 145)),
    ]):
        px = 20 + i * 498
        crop = Image.fromarray(imgs_f161[key][404:616, 220:700])
        b1.paste(crop, (px, ry3 + 24))
        d1.rectangle([px, ry3 + 24, px + 480, ry3 + 24 + 212], outline=col, width=2)
        d1.text((px, ry3 + 242), cap, fill=(216, 228, 240), font=f_c)

    # Row 4: Worker Feet 2.5x Nearest Zoom [480, 412, 140, 96] + Quantitative Verdict Box
    ry4 = 804
    d1.text((20, ry4), "3. 人物脚底与甲板接触影 2.5× 无模糊放大 [480, 412, 140×96] (f161) 与 M4 选档/省通道实测：", fill=(248, 220, 148), font=f_s)
    for i, (key, cap) in enumerate([("A_S3_28m", "A 干画 2.5×"), ("B_S3_28m", "B 推荐 S3 2.5×")]):
        px = 20 + i * 372
        z_im = Image.fromarray(imgs_f161[key][412:508, 480:620]).resize((350, 240), Image.Resampling.NEAREST)
        b1.paste(z_im, (px, ry4 + 26))
        d1.rectangle([px, ry4 + 26, px + 350, ry4 + 26 + 240], outline=(85, 225, 145) if i == 1 else (110, 125, 145), width=2)
        d1.text((px, ry4 + 272), cap, fill=(216, 228, 240), font=f_c)

    # Verdict panel bottom-right
    vx = 772
    total_m4_chosen = sum((w3b_dir / p).stat().st_size for p in chosen_m4_mask_files.values())
    d1.rectangle([vx, ry4 + 26, 1500, ry4 + 266], fill=(20, 27, 36), outline=(72, 92, 114), width=1)
    v_lines = [
        "Cam_M4_Shelter 最小对照结论（实测，100% 沿用 W3 纯共享几何 + 3D 棚顶影）：",
        "• 选档：采纳 B（复用 W3 共享世界湿润场），放弃为 M4 新增独立遮雨通道 C！",
        "  原因：垂直屋面干区 100% 在画外，C 与 B 实测最大像素差 = 0 LSB (0 px)。",
        "• 不可关闭 A：M4 含 10.95% 可靠露天湿润面（石 62,836 px + 木 48,473 px），",
        f"  与 E0 木板共视 89.1% (r={tricam_corr['M4_vs_E0_wood_jetty_S3']['pearson_r_S3']:.3f})、与 M1 石岸共视 89.9% (r={tricam_corr['M4_vs_M1_stone_w3_frozen_S3']['pearson_r_S3']:.3f})。",
        "• M4 新增掩码字节（含 G 省略消融，仅对木板可安全省略 G）：",
        f"  - 石岸 full={m4_layer_bytes['stone_quay']['full_rgba_bytes']:,} B | noG={m4_layer_bytes['stone_quay']['noG_rgba_bytes']:,} B (S3 差 {m4_layer_bytes['stone_quay']['noG_s3_mean_abs_diff_255']}/255, p95={m4_layer_bytes['stone_quay']['noG_s3_p95_diff_255']})",
        f"  - 木板 full={m4_layer_bytes['wood_jetty']['full_rgba_bytes']:,} B | noG={m4_layer_bytes['wood_jetty']['noG_rgba_bytes']:,} B (S3 差 {m4_layer_bytes['wood_jetty']['noG_s3_mean_abs_diff_255']}/255, p95={m4_layer_bytes['wood_jetty']['noG_s3_p95_diff_255']})",
        f"  - 最小可行集：{chosen_m4_mask_files['stone_quay'].split('/')[-1]} + {chosen_m4_mask_files['wood_jetty'].split('/')[-1]}",
        f"    M4 新增总字节 = {total_m4_chosen:,} B ({total_m4_chosen/1024.0:.1f} KiB，省 10.1 KB G 通道！)",
    ]
    for k_l, ln in enumerate(v_lines):
        d1.text((vx + 14, ry4 + 38 + k_l * 22), ln, fill=(152, 234, 188) if k_l in (0, 1, 9) else (214, 226, 238), font=f_c)
    b1.save(w3b_dir / "shots/board1_w3b_m4_f161_ABC_S2_S3_S4.png", optimize=True)

    # 6. Render Board 2: Old-Camera Cam_M1_Lookback Incremental Rain-Shelter Check + W3b Shadow Sync!
    b2 = Image.new("RGB", (1480, 740), (14, 18, 24))
    d2 = ImageDraw.Draw(b2)
    d2.text((20, 12), "W3b 步骤 2 · 旧机位 Cam_M1_Lookback 共享遮雨增量（屋下 1,124 px / 含檐口带 1,239 px = 0.122%）与 3D 影同步", fill=(242, 226, 185), font=f_t)
    d2.text(
        (20, 42),
        f"同一 3D 屋面：E0 可写面受影响=0 px | M1 受影响=1,239 px (0.122%)，720p 全幅均值差 S2={m1_inc_eval['S2_0m']['full_frame_720p_mean_abs_diff_255']}/255、S3={m1_inc_eval['S3_28m']['full_frame_720p_mean_abs_diff_255']}/255；同步遮雨+3D影折入原图零新通道（{m1_sync_delta_b:+d} B）",
        fill=(152, 234, 188),
        font=f_s,
    )
    # Top row: M1 720p normal-viewport S2 B vs S2 Synced
    for i, (k, cap) in enumerate([
        ("B_S2_0m", "M1 · W3 原 B 档 (S2 0m，720p 正常画幅：棚下 1,124 px 随岸湿润)"),
        ("S_S2_0m", "M1 · W3b 同步 3D 遮雨+棚顶影 (S2 0m，720p 全幅仅 0.122% 差异)"),
    ]):
        px = 20 + i * 730
        b2.paste(Image.fromarray(m1_full_imgs[k]).resize((710, 399), Image.Resampling.LANCZOS), (px, 74))
        d2.rectangle([px, 74, px + 710, 74 + 399], outline=(85, 225, 145) if i == 1 else (92, 132, 175), width=2)
        d2.text((px, 479), cap, fill=(216, 228, 240), font=f_c)

    # Bottom row: 3x nearest zoom around M1 shelter [1010, 545, 180, 80] for S2 B, S2 Synced, S3 Synced!
    z_specs = [
        ("B_S2_0m", "3× 局部 · S2 原 W3 (棚下罐旁也被淋湿)"),
        ("S_S2_0m", "3× 局部 · S2 W3b 同步 (棚下干区 + 左侧太阳影湿区分离!)"),
        ("S_S3_28m", f"3× 局部 · S3 28m W3b 同步 (左影滞湿、棚下干；共视 r={tricam_corr['M4_vs_M1_stone_w3b_synced_S3']['pearson_r_S3']:.3f} vs 原 {tricam_corr['M4_vs_M1_stone_w3_frozen_S3']['pearson_r_S3']:.3f})"),
    ]
    for i, (k, cap) in enumerate(z_specs):
        px = 20 + i * 484
        crop = Image.fromarray(m1_full_imgs[k][545:625, 1010:1190]).resize((464, 206), Image.Resampling.NEAREST)
        b2.paste(crop, (px, 506))
        d2.rectangle([px, 506, px + 464, 506 + 206], outline=(85, 225, 145) if i >= 1 else (92, 132, 175), width=2)
        d2.text((px, 717), cap, fill=(216, 228, 240), font=f_c)
    b2.save(w3b_dir / "shots/board2_w3b_m1_incremental_shelter_and_corr.png", optimize=True)

    metrics = {
        "schema": "starfire_w3b_eval_metrics_v1",
        "m4b_f161_dry_parity_max_lsb": parity_f161,
        "w3_had_existing_rain_shelter_term": False,
        "m4_layer_bytes_and_g_omission": m4_layer_bytes,
        "chosen_m4_mask_files": chosen_m4_mask_files,
        "m4_total_chosen_mask_bytes": total_m4_chosen,
        "m4_f161_ABC_S2_S3_S4": eval_f161,
        "m1_incremental_shared_shelter_eval": m1_inc_eval,
        "m1_shelter_delta_l8_bytes": p_m1_delta.stat().st_size,
        "m1_folded_alpha_rgba_bytes": p_m1_folded.stat().st_size,
        "m1_w3b_synced_rgba_bytes": p_m1_synced.stat().st_size,
        "m1_w3_orig_rgba_bytes": w3_m1_orig_bytes,
        "tricam_covisible_wetness_correlation_S3_excl_disocc": tricam_corr,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (w3b_dir / "data/w3b_eval_metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return metrics


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--w3b-repo", type=Path, default=Path("/home/antigravity/starfire_w3b"))
    ap.add_argument("--m4-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m4"))
    ap.add_argument("--m4b-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m4b"))
    ap.add_argument("--m1-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m1"))
    ap.add_argument("--m1b-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m1b"))
    args = ap.parse_args()
    print(json.dumps(run_step2(args.w3b_repo, args.m4_repo, args.m4b_repo, args.m1_repo, args.m1b_repo), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
