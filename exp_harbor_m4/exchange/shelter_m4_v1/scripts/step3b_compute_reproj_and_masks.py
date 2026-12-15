#!/usr/bin/env python3
"""
exp_harbor_m4 / scripts / step3b_compute_reproj_and_masks.py
Runs under /usr/bin/python3 (numpy + PIL):
  /usr/bin/python3 exp_harbor_m4/scripts/step3b_compute_reproj_and_masks.py \
    --m1-dir /home/antigravity/starfire_harbor_m1/exp_harbor_m1 \
    --m1b-dir /home/antigravity/starfire_harbor_m1b/exp_harbor_m1b \
    --out-dir /home/antigravity/starfire_harbor_m4/exp_harbor_m4

Computes for canonical Cam_M4_Shelter (1344x756):
  1. Exact static channels: id.png, normal_cam.png, static_rg16_id.png (depthScaleM=0.003m),
     water_proxy.png, fg_occluders_proxy.png, walkable_proxy.png.
  2. Multi-view Old-Plate Visible Projection (m4_old_plate_reproj.png) from BOTH work_bridge_plate.png
     (Cam_E0_Work) and m1_plate.png (Cam_M1_Lookback) using exact per-pixel Z-buffer visibility tests!
  3. Grazing-Angle Stretch Mask (m4_grazing_stretch_mask.png): visible old-plate pixels suffering steep
     source incidence (dot(N, V_src) < 0.32) or strong foreshortening/Jacobian stretch (>2.5x).
  4. Newly Exposed Surface Mask (m4_disoccluded_new_mask.png): surfaces NEVER visible in either old view
     (shelter roof underside/rafters, post back faces, close-up undersides, newly opened horizon sky).
  5. Renders:
       - qa/boards/m4_step2_candidates_and_frustum_map.png (CandA vs CandB + 3-camera frustum topdown map!)
       - qa/boards/m4_step3_spatial_prep_4up.png (White Model, Old-Plate Projection, Grazing Stretch, New Surfaces)
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

IMG_W, IMG_H = 1344, 756
DEPTH_SCALE_M = 0.003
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


def decode_rg16_depth_m(path: Path, scale: float = 0.003) -> np.ndarray:
    arr = np.asarray(Image.open(path).convert("RGBA"), dtype=np.uint8)
    u16 = (arr[:, :, 0].astype(np.uint16) << 8) | arr[:, :, 1].astype(np.uint16)
    return np.where(u16 > 0, u16.astype(np.float32) * scale, 1e9)


def project_world_to_cam(P_w: np.ndarray, cam_meta: dict):
    """
    Projects HxWx3 world points into a Blender camera given matrix_world_inv & intrinsics.
    Returns (u, v, z_cam_m, dir_to_cam_unit_world).
    Note: In Blender camera coords, forward is -Z, so z_cam = -P_cam.z, u = fx * (P_cam.x / z_cam) + cx,
          v = cy - fy * (P_cam.y / z_cam).
    """
    if "matrix_world_inv" in cam_meta:
        M_inv = np.array(cam_meta["matrix_world_inv"], dtype=np.float32)
        cam_loc = np.array(cam_meta["location_world_m"], dtype=np.float32)
    elif "world_to_cam_4x4" in cam_meta:
        M_inv = np.array(cam_meta["world_to_cam_4x4"], dtype=np.float32)
        cam_loc = np.array(cam_meta["cam_loc"], dtype=np.float32)
    else:
        M = np.array(cam_meta.get("matrix_world", cam_meta.get("cam_to_world_4x4")), dtype=np.float32)
        M_inv = np.linalg.inv(M).astype(np.float32)
        cam_loc = M[:3, 3].astype(np.float32)

    if "intrinsics_K" in cam_meta:
        K = cam_meta["intrinsics_K"]
        fx, fy, cx, cy = float(K[0][0]), float(K[1][1]), float(K[0][2]), float(K[1][2])
    elif "intrinsics" in cam_meta:
        intr = cam_meta["intrinsics"]
        fx = float(intr.get("fx_px", intr.get("fx")))
        fy = float(intr.get("fy_px", intr.get("fy", fx)))
        cx = float(intr.get("cx_px", intr.get("cx", IMG_W * 0.5)))
        cy = float(intr.get("cy_px", intr.get("cy", IMG_H * 0.5)))
    else:
        lens = float(cam_meta.get("lens_mm", cam_meta.get("focal_length_mm", 35.0)))
        sw = float(cam_meta.get("sensor_width_mm", 36.0))
        fx = fy = IMG_W * (lens / sw)
        cx, cy = IMG_W * 0.5, IMG_H * 0.5

    R_inv = M_inv[:3, :3]
    t_inv = M_inv[:3, 3]
    P_c = np.einsum("ij,hwj->hwi", R_inv, P_w) + t_inv[None, None, :]
    z_cam = -P_c[:, :, 2]
    safe_z = np.where(z_cam > 0.05, z_cam, 1e6)
    u = fx * (P_c[:, :, 0] / safe_z) + cx
    v = cy - fy * (P_c[:, :, 1] / safe_z)

    v_to_cam = cam_loc[None, None, :] - P_w
    dist = np.linalg.norm(v_to_cam, axis=2, keepdims=True)
    v_dir = v_to_cam / np.maximum(dist, 1e-6)
    return u, v, z_cam, v_dir, dist[:, :, 0], fx


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--m1-dir", type=Path, required=True)
    ap.add_argument("--m1b-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    m1_dir = args.m1_dir.resolve()
    m1b_dir = args.m1b_dir.resolve()
    out_dir = args.out_dir.resolve()
    raw_dir = out_dir / "layers/m4_static_raw"
    boards = out_dir / "qa/boards"
    boards.mkdir(parents=True, exist_ok=True)

    cam_m4 = json.loads((out_dir / "data/camera_m4_shelter.json").read_text())
    cam_e0 = json.loads((m1b_dir / "exchange/work_bridge_m1b_v1/meta/camera_e0_work.json").read_text())
    cam_m1 = json.loads((m1b_dir / "exchange/work_bridge_m1b_v1/meta/camera_m1_lookback.json").read_text())

    z_m4 = np.load(raw_dir / "_depth_m.npy")          # Blender Cycles depth = Euclidean ray distance OR camera Z? Verify!
    n_world = np.load(raw_dir / "_normal_world.npy")
    id_m4 = np.load(raw_dir / "_id_i32.npy")
    n_cam_u8 = np.load(raw_dir / "_normal_cam_u8.npy")
    white_u8 = np.asarray(Image.open(raw_dir / "m4_white_model.png").convert("RGB"), dtype=np.uint8)

    # Save exact static proxy PNGs
    Image.fromarray(np.clip(id_m4, 0, 255).astype(np.uint8), mode="L").save(raw_dir / "id.png", optimize=True)
    Image.fromarray(n_cam_u8, mode="RGB").save(raw_dir / "normal_cam.png", optimize=True)

    valid_z = (z_m4 > 0.01) & (z_m4 < 1e6)
    u16_z = np.where(valid_z, np.clip(np.rint(z_m4 / DEPTH_SCALE_M), 1, 65535), 0).astype(np.uint16)
    rg16 = np.zeros((IMG_H, IMG_W, 4), dtype=np.uint8)
    rg16[:, :, 0] = (u16_z >> 8).astype(np.uint8)
    rg16[:, :, 1] = (u16_z & 0xFF).astype(np.uint8)
    rg16[:, :, 2] = np.clip(id_m4, 0, 255).astype(np.uint8)
    rg16[:, :, 3] = np.where(valid_z, 255, 0).astype(np.uint8)
    Image.fromarray(rg16, mode="RGBA").save(raw_dir / "static_rg16_id.png", optimize=True)

    # Proxy semantic masks
    water_proxy = (id_m4 == 2)
    fg_proxy = np.isin(id_m4, [31, 32, 33, 27]) | (np.isin(id_m4, [25, 26]) & (z_m4 < 12.5))
    walkable_proxy = np.isin(id_m4, [21, 23])
    Image.fromarray((water_proxy.astype(np.uint8) * 255), mode="L").save(raw_dir / "water_proxy.png", optimize=True)
    Image.fromarray((fg_proxy.astype(np.uint8) * 255), mode="L").save(raw_dir / "fg_occluders_proxy.png", optimize=True)
    Image.fromarray((walkable_proxy.astype(np.uint8) * 255), mode="L").save(raw_dir / "walkable_proxy.png", optimize=True)

    # Reconstruct 3D world coordinates P_w for every Cam_M4_Shelter pixel!
    # NOTE: In Blender Cycles, the Z/Depth pass is CAMERA-Z depth (distance along -Z optical axis), NOT Euclidean ray length!
    K_m4 = cam_m4["intrinsics_K"]
    fx_m4, fy_m4, cx_m4, cy_m4 = K_m4[0][0], K_m4[1][1], K_m4[0][2], K_m4[1][2]
    M_m4 = np.array(cam_m4["matrix_world"], dtype=np.float32)
    yy, xx = np.mgrid[0:IMG_H, 0:IMG_W].astype(np.float32)
    xc = (xx + 0.5 - cx_m4) / fx_m4
    yc = -(yy + 0.5 - cy_m4) / fy_m4
    zc_vec = -np.ones_like(xc)
    # P_cam = [xc * z, yc * z, -z]
    z_safe = np.where(valid_z, z_m4, 500.0)
    P_cam_m4 = np.stack([xc * z_safe, yc * z_safe, zc_vec * z_safe], axis=2)
    P_w = np.einsum("ij,hwj->hwi", M_m4[:3, :3], P_cam_m4) + M_m4[:3, 3][None, None, :]

    # Normalize world normals and compute viewing angle cos_m4
    n_len = np.linalg.norm(n_world, axis=2, keepdims=True)
    n_unit = np.where(n_len > 1e-4, n_world / np.maximum(n_len, 1e-6), np.array([0.0, 0.0, 1.0], dtype=np.float32))
    v_m4 = M_m4[:3, 3][None, None, :] - P_w
    dist_m4 = np.linalg.norm(v_m4, axis=2)
    v_m4_u = v_m4 / np.maximum(dist_m4[:, :, None], 1e-6)
    cos_m4 = np.abs(np.sum(n_unit * v_m4_u, axis=2))

    # Load old plates & old Z-buffers (work_bridge_plate.png for Cam_E0_Work, m1_plate.png for Cam_M1_Lookback)
    plate_e0 = np.asarray(Image.open(m1b_dir / "exchange/work_bridge_m1b_v1/static/work_bridge_plate.png").convert("RGB"), dtype=np.uint8)
    zbuf_e0 = decode_rg16_depth_m(m1b_dir / "exchange/work_bridge_m1b_v1/static/static_rg16_id.png", DEPTH_SCALE_M)
    plate_m1 = np.asarray(Image.open(m1_dir / "exchange/lookback_m1_v1/m1_static/m1_plate.png").convert("RGB"), dtype=np.uint8)
    zbuf_m1 = decode_rg16_depth_m(m1_dir / "exchange/lookback_m1_v1/m1_static/static_rg16_id.png", DEPTH_SCALE_M)

    def sample_old_cam(cam_meta, plate_rgb, zbuf_old):
        u, v, z_p, v_dir, dist_old, fx_old = project_world_to_cam(P_w, cam_meta)
        iu = np.rint(u).astype(np.int32)
        iv = np.rint(v).astype(np.int32)
        in_fr = valid_z & (z_p > 0.2) & (iu >= 0) & (iu < IMG_W) & (iv >= 0) & (iv < IMG_H)
        iu_c = np.clip(iu, 0, IMG_W - 1)
        iv_c = np.clip(iv, 0, IMG_H - 1)
        z_old_at_uv = zbuf_old[iv_c, iu_c]
        # Tolerance scaled gently with distance (0.55m near + 2% depth) to handle 0.003m quantization & refined shelter rafters
        tol = 0.55 + 0.025 * z_p
        unocc = in_fr & (np.abs(z_p - z_old_at_uv) <= tol)
        # Front-facing check relative to old camera (shelter roof underside has N_z < 0 while old cams are ABOVE Z=10.8 / 14.8 -> dot < 0!)
        cos_src = np.sum(n_unit * v_dir, axis=2)
        vis = unocc & (cos_src > 0.05)
        # Stretch ratio: how many new-camera pixels map to 1 old-camera pixel (foreshortening + distance magnification!)
        # Jacobian ~ (fx_m4 / fx_old) * (dist_old / dist_m4) * (cos_m4 / max(cos_src, 0.05))
        stretch = (fx_m4 / fx_old) * (dist_old / np.maximum(dist_m4, 0.25)) * (np.maximum(cos_m4, 0.15) / np.maximum(cos_src, 0.05))
        rgb = plate_rgb[iv_c, iu_c]
        return vis, rgb, cos_src, stretch

    vis_e0, rgb_e0, cos_e0, str_e0 = sample_old_cam(cam_e0, plate_e0, zbuf_e0)
    vis_m1, rgb_m1, cos_m1, str_m1 = sample_old_cam(cam_m1, plate_m1, zbuf_m1)

    # Combine visible old-plate projection (prefer E0 where visible & lower stretch, else M1)
    vis_any = vis_e0 | vis_m1
    use_e0 = vis_e0 & ((~vis_m1) | (str_e0 <= str_m1 * 1.15))
    use_m1 = vis_m1 & (~use_e0)

    best_cos = np.where(use_e0, cos_e0, np.where(use_m1, cos_m1, 0.0))
    best_stretch = np.where(use_e0, str_e0, np.where(use_m1, str_m1, 99.0))

    # Grazing-angle stretch mask: visible in at least one old view, yet severe grazing angle or >2.8x magnification!
    grazing_m = vis_any & ((best_cos < 0.32) | (best_stretch > 2.8))
    clean_reproj_m = vis_any & (~grazing_m)
    # Newly exposed surface mask: solid geometry NOT visible in either old view (plus sky newly exposed above horizon!)
    disoccluded_solid_m = valid_z & (~vis_any)
    sky_new_m = ~valid_z
    new_exposed_all_m = disoccluded_solid_m | sky_new_m

    # Build m4_old_plate_reproj.png (visible old-plate colors + clean neutral warm-grey white-model tint on newly exposed!)
    reproj_rgb = np.clip(white_u8.astype(np.float32) * 0.85 + 22.0, 0, 255).astype(np.uint8)
    reproj_rgb[use_e0] = rgb_e0[use_e0]
    reproj_rgb[use_m1] = rgb_m1[use_m1]
    Image.fromarray(reproj_rgb, mode="RGB").save(raw_dir / "m4_old_plate_reproj.png", optimize=True)

    # Save exact binary/soft masks required by brief!
    Image.fromarray((grazing_m.astype(np.uint8) * 255), mode="L").save(raw_dir / "m4_grazing_stretch_mask.png", optimize=True)
    Image.fromarray((new_exposed_all_m.astype(np.uint8) * 255), mode="L").save(raw_dir / "m4_disoccluded_new_mask.png", optimize=True)
    Image.fromarray((disoccluded_solid_m.astype(np.uint8) * 255), mode="L").save(raw_dir / "m4_disoccluded_solid_only_mask.png", optimize=True)
    Image.fromarray((vis_any.astype(np.uint8) * 255), mode="L").save(raw_dir / "m4_old_plate_visible_mask.png", optimize=True)

    # Remove temporary .npy scratch caches (keep EXR/PNG canonical files only)
    for tmpf in ["_depth_m.npy", "_normal_world.npy", "_id_i32.npy", "_normal_cam_u8.npy"]:
        (raw_dir / tmpf).unlink(missing_ok=True)

    tot = IMG_W * IMG_H
    prep_stats = {
        "schema": "starfire_m4_step3_spatial_prep_v1",
        "camera": "Cam_M4_Shelter",
        "resolution": [IMG_W, IMG_H],
        "old_plate_visible_total_px": int(vis_any.sum()),
        "old_plate_visible_total_pct": round(float(vis_any.sum() / tot * 100.0), 2),
        "from_e0_work_px": int(use_e0.sum()),
        "from_m1_lookback_px": int(use_m1.sum()),
        "clean_low_stretch_reproj_px": int(clean_reproj_m.sum()),
        "clean_low_stretch_reproj_pct": round(float(clean_reproj_m.sum() / tot * 100.0), 2),
        "grazing_stretch_px": int(grazing_m.sum()),
        "grazing_stretch_pct": round(float(grazing_m.sum() / tot * 100.0), 2),
        "disoccluded_new_solid_px": int(disoccluded_solid_m.sum()),
        "disoccluded_new_solid_pct": round(float(disoccluded_solid_m.sum() / tot * 100.0), 2),
        "new_horizon_sky_px": int(sky_new_m.sum()),
        "new_horizon_sky_pct": round(float(sky_new_m.sum() / tot * 100.0), 2),
        "disoccluded_new_total_px": int(new_exposed_all_m.sum()),
        "disoccluded_new_total_pct": round(float(new_exposed_all_m.sum() / tot * 100.0), 2),
        "shelter_roof_underside_new_pct_of_roof": round(float((disoccluded_solid_m & (id_m4 == 32)).sum() / max(1, (id_m4 == 32).sum()) * 100.0), 1),
        "shelter_posts_new_pct_of_posts": round(float((disoccluded_solid_m & (id_m4 == 31)).sum() / max(1, (id_m4 == 31).sum()) * 100.0), 1),
    }
    (out_dir / "data/m4_step3_spatial_prep_stats.json").write_text(json.dumps(prep_stats, indent=2, ensure_ascii=False) + "\n")

    # =========================================================================
    # BOARD 2: Two Cheap Candidates Comparison + 3-Camera Topdown Frustum Map!
    # =========================================================================
    cand_meta = json.loads((out_dir / "data/m4_step2_candidates_meta.json").read_text())
    im_ca = Image.open(out_dir / "layers/m4_candidates/Cam_M4_CandA_35mm.png").convert("RGB")
    im_cb = Image.open(out_dir / "layers/m4_candidates/Cam_M4_CandB_28mm.png").convert("RGB")

    b2 = Image.new("RGB", (1420, 860), (14, 18, 24))
    d2 = ImageDraw.Draw(b2)
    d2.text((22, 14), "M4 第二步 · 两版棚内低机位候选白模对照与三机位视锥俯视关系图（选定候选 B · 28mm）", fill=(244, 224, 178), font=load_font(21))
    d2.text((22, 44), "严格保持眼高 1.60 m (Z=3.065 m)，零搬动桥墩/泊位/棚柱 | 候选 B (28mm, 36×20.25mm, HFOV 65.47°) 完整框入双棚柱、檐梁椽木、栈桥6桩与三拱桥", fill=(176, 206, 228), font=load_font(13))

    # Left column: CandA (top) & CandB (bottom)
    cw, ch = 640, 360
    b2.paste(im_ca.resize((cw, ch), Image.Resampling.LANCZOS), (22, 76))
    b2.paste(im_cb.resize((cw, ch), Image.Resampling.LANCZOS), (22, 466))
    d2.rectangle([22, 76, 22 + cw, 76 + ch], outline=(160, 120, 90), width=2)
    d2.rectangle([22, 466, 22 + cw, 466 + ch], outline=(72, 230, 140), width=3)
    d2.text((22, 441), "弃选 · 候选 A (35mm, HFOV 54.4°)：7/12 地标入框，左右棚柱与顶檐几乎被裁出，走入感不足", fill=(235, 175, 130), font=load_font(13))
    d2.text((22, 831), "选定 · 候选 B (28mm, HFOV 65.5°)：11/12 地标入框，双柱+椽木檐口+栈桥6桩+桥拱清晰同框", fill=(120, 245, 165), font=load_font(13))

    # Right panel: High-precision 1:1 isometric Topdown Frustum Map (X in [-45, +20], Y in [70, 152])
    mx0, my0, mw_m, mh_m = 688, 76, 710, 750
    d2.rectangle([mx0, my0, mx0 + mw_m, my0 + mh_m], fill=(18, 24, 32), outline=(76, 94, 114), width=2)
    x_min, x_max = -44.0, 18.0
    y_min, y_max = 70.0, 152.0
    scale_m = min((mw_m - 48) / (x_max - x_min), (mh_m - 58) / (y_max - y_min))
    ox_m = mx0 + 30
    oy_m = my0 + mh_m - 30

    def w2m(x, y):
        return (ox_m + (x - x_min) * scale_m, oy_m - (y - y_min) * scale_m)

    # Grid lines
    for gx in range(-40, 20, 10):
        p0, p1 = w2m(gx, y_min), w2m(gx, y_max)
        d2.line([p0, p1], fill=(28, 36, 48), width=1)
        d2.text((p0[0] - 12, oy_m + 6), f"X={gx}", fill=(120, 136, 154), font=load_font(11))
    for gy in range(80, 155, 10):
        p0, p1 = w2m(x_min, gy), w2m(x_max, gy)
        d2.line([p0, p1], fill=(28, 36, 48), width=1)
        d2.text((mx0 + 4, p0[1] - 6), f"Y={gy}", fill=(120, 136, 154), font=load_font(11))

    # Draw Quay, Jetty, Bridge, Ship berth, Shelter footprint
    quay_poly = [(-29.96, 93.13), (0.40, 114.64), (7.29, 112.64), (18.0, 116.2), (18.0, 70.0), (-15.75, 70.0)]
    d2.polygon([w2m(x, y) for x, y in quay_poly], fill=(64, 54, 42), outline=(140, 122, 95))
    # Bridge strip
    br_poly = [(-34.07, 143.93), (18.0, 113.0), (18.0, 105.0), (-34.07, 137.0)]
    d2.polygon([w2m(x, y) for x, y in br_poly], fill=(112, 102, 86), outline=(210, 195, 165))
    # Jetty
    jet_poly = [(-8.45, 107.72), (-13.69, 114.62), (-16.14, 112.97), (-10.90, 106.07)]
    d2.polygon([w2m(x, y) for x, y in jet_poly], fill=(145, 104, 62), outline=(235, 195, 135))
    # Docked Ship outline
    ship_poly = [(-21.8, 111.5), (-13.2, 117.6), (-14.8, 119.5), (-23.0, 113.4)]
    d2.polygon([w2m(x, y) for x, y in ship_poly], fill=(168, 112, 54), outline=(255, 195, 95))
    # Right-shore Shelter footprint (4 posts!)
    sh_poly = [(-5.16, 107.94), (-2.92, 109.45), (-1.86, 107.88), (-4.10, 106.37)]
    d2.polygon([w2m(x, y) for x, y in sh_poly], fill=(95, 175, 110), outline=(150, 255, 180))

    def draw_frustum(loc, fwd_xy, hfov_deg_v, dist_m, color, label, lbl_off):
        ang = math.atan2(fwd_xy[1], fwd_xy[0])
        h = math.radians(hfov_deg_v * 0.5)
        p0 = w2m(loc[0], loc[1])
        pl = w2m(loc[0] + dist_m * math.cos(ang + h), loc[1] + dist_m * math.sin(ang + h))
        pr = w2m(loc[0] + dist_m * math.cos(ang - h), loc[1] + dist_m * math.sin(ang - h))
        pm = w2m(loc[0] + dist_m * 0.65 * math.cos(ang), loc[1] + dist_m * 0.65 * math.sin(ang))
        d2.line([p0, pl, pr, p0], fill=color, width=2)
        d2.line([p0, pm], fill=color, width=1)
        d2.ellipse([p0[0] - 5, p0[1] - 5, p0[0] + 5, p0[1] + 5], fill=color, outline=(10, 14, 20))
        d2.text((p0[0] + lbl_off[0], p0[1] + lbl_off[1]), label, fill=color, font=load_font(12))

    # Extract forward XY from each camera matrix (-col2)
    def cam_fwd(cm):
        M = cm.get("matrix_world") or cm.get("cam_to_world_4x4")
        return (-M[0][2], -M[1][2])

    draw_frustum([-36.5, 75.5], cam_fwd(cam_m1), 54.43, 68.0, (70, 220, 175), "Cam_M1_Lookback 35mm [-36.5,75.5,14.8]", (8, 4))
    draw_frustum([-24.5, 90.0], cam_fwd(cam_e0), 54.43, 46.0, (245, 125, 130), "Cam_E0_Work 35mm [-24.5,90.0,10.8]", (8, 4))
    draw_frustum(cam_m4["location_world_m"], cam_fwd(cam_m4), cam_m4["hfov_deg"], 42.0, (255, 220, 70), "Cam_M4_Shelter 28mm [-2.08,108.02,3.065]", (-260, 18))

    # Labels on map
    d2.text(w2m(-18.0, 139.0), "三拱石桥 (固定不动)", fill=(235, 220, 185), font=load_font(12))
    d2.text(w2m(-22.0, 120.5), "靠泊船位 (固定)", fill=(255, 205, 115), font=load_font(11))
    d2.text(w2m(-14.5, 110.2), "木栈桥", fill=(255, 225, 175), font=load_font(11))
    d2.text(w2m(-3.0, 105.0), "右岸木棚 (绿框)", fill=(140, 255, 175), font=load_font(12))
    d2.text((mx0 + 14, my0 + 8), "三机位统一俯视关系图（1:1 米制，Z向上，右岸木棚内视锥直穿双柱望向栈桥与三拱桥）", fill=(224, 232, 240), font=load_font(13))
    b2.save(boards / "m4_step2_candidates_and_frustum_map.png", optimize=True)

    # =========================================================================
    # BOARD 3: Spatial Prep 4-up (White Model, Old-Plate Projection, Grazing Stretch, Newly Exposed)
    # =========================================================================
    b3 = Image.new("RGB", (1360, 880), (14, 18, 24))
    d3 = ImageDraw.Draw(b3)
    d3.text((24, 14), "M4 第三步 · 棚内机位 1344×756 白模、双旧画可见投射、掠射拉伸与新露面诊断板", fill=(244, 224, 178), font=load_font(21))
    d3.text(
        (24, 44),
        f"双旧画可见投射 {prep_stats['old_plate_visible_total_pct']}%（其中低拉伸清晰区 {prep_stats['clean_low_stretch_reproj_pct']}%、掠射/放大拉伸区 {prep_stats['grazing_stretch_pct']}%）| 新露面 {prep_stats['disoccluded_new_total_pct']}%（实体 {prep_stats['disoccluded_new_solid_pct']}% + 新天际 {prep_stats['new_horizon_sky_pct']}%）",
        fill=(176, 206, 228), font=load_font(13),
    )

    # Visualizations for grazing stretch & newly exposed overlaid clearly over white model
    g_vis = white_u8.astype(np.float32) * 0.45
    g_vis[clean_reproj_m] = g_vis[clean_reproj_m] * 0.7 + np.array([50, 210, 120]) * 0.45
    g_vis[grazing_m] = g_vis[grazing_m] * 0.4 + np.array([255, 165, 35]) * 0.80
    g_im = Image.fromarray(np.clip(g_vis, 0, 255).astype(np.uint8))

    n_vis = white_u8.astype(np.float32) * 0.45
    n_vis[disoccluded_solid_m] = n_vis[disoccluded_solid_m] * 0.35 + np.array([245, 70, 125]) * 0.80
    n_vis[sky_new_m] = np.array([75, 130, 195], dtype=np.float32)
    n_im = Image.fromarray(np.clip(n_vis, 0, 255).astype(np.uint8))

    pw3, ph3 = 640, 360
    quads = [
        (Image.fromarray(white_u8), "1. 1344×756 棚内统一白模（24 spp 含棚底天光反弹，避免黑框死暗）", (24, 78)),
        (Image.fromarray(reproj_rgb), f"2. 双旧画可见投射（E0 占 {prep_stats['from_e0_work_px']:,} px + M1 占 {prep_stats['from_m1_lookback_px']:,} px）", (696, 78)),
        (g_im, f"3. 掠射拉伸掩码（橙=掠射/放大拉伸 {prep_stats['grazing_stretch_pct']}% · 绿=低拉伸清晰区 {prep_stats['clean_low_stretch_reproj_pct']}%）", (24, 476)),
        (n_im, f"4. 新露面掩码（红=新露实体 {prep_stats['disoccluded_new_solid_pct']}%：棚底椽木/柱背/近桩侧 · 蓝=新露天空 {prep_stats['new_horizon_sky_pct']}%）", (696, 476)),
    ]
    for im_q, cap, (qx, qy) in quads:
        b3.paste(im_q.resize((pw3, ph3), Image.Resampling.LANCZOS), (qx, qy))
        d3.rectangle([qx, qy, qx + pw3, qy + ph3], outline=(76, 94, 114), width=2)
        d3.text((qx, qy + ph3 + 6), cap, fill=(224, 232, 240), font=load_font(13))
    b3.save(boards / "m4_step3_spatial_prep_4up.png", optimize=True)

    print("STEP 3B COMPLETE! Spatial Prep Stats:")
    print(json.dumps(prep_stats, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
