#!/usr/bin/env python3
"""
exp_harbor_m1 / scripts / step1_build_shared_proxy_scene.py
Runs inside Blender 4.0.2 headless:
  env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 \
    --python exp_harbor_m1/scripts/step1_build_shared_proxy_scene.py -- \
    --blender-worker \
    --ai-pipeline-root /home/antigravity/starfire_ref_ai_pipeline \
    --work-art-dir /home/antigravity/starfire_harbor_work_art/exp_harbor_work_art \
    --e2-dir /home/antigravity/starfire_ref_e2/exp_harbor_e2 \
    --e5-dir /home/antigravity/starfire_harbor_e5/exp_harbor_e5 \
    --out-dir /home/antigravity/starfire_harbor_m1/exp_harbor_m1

Builds the unified single-world (1:1 meters, Z-up, water Z=0.0, jetty Z=1.500 m) shared 3D proxy:
  1. Reconstructs exact converged L2 full-city valley landmarks from read-only run_exp1_l2_to_l3.py
     (Wonder, Citadel, Quarry, Farm, Foundry, Bridge with grounded piers Z=-0.50m, Parapet & Braziers).
  2. Splits legacy monolithic ID=7 into clean semantic objects (Bridge=7, Beacon=10, InnerHarbor=11, RightVillage=12)
     and removes the conflicting floating FG coarse jetty box (Z=[2.94,3.34]m) and oversized FG market stall.
  3. Imports verbatim E1/E2 calibrated foreground jetty (Deck=23, Fascia=24, NearPiles=25, FarPiles=26, Props=27)
     and builds a bridge-safe trimmed M1_Shore_Quay (ID=21) that leaves Bridge Arch 3 open water!
  4. Imports verbatim E2 animated ship & crate (f0..239) and E5 modular worker rig (f0..239).
  5. Saves scene/scene_m1_shared_proxy.blend, exports data/m1_proxy_inventory.json, and renders:
     - Alignment verification clay/ID checks from Cam_L2, Cam_L3, Cam_E0_Work
     - 6 candidate waterside greybox lookback compositions (Cand_A..Cand_F) at f120!
"""
import argparse
import json
import math
import struct
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import bpy
import bmesh
import numpy as np
from mathutils import Euler, Matrix, Vector
from PIL import Image, ImageDraw, ImageFilter, ImageFont

IMG_W, IMG_H = 1344, 756
SENSOR_W = 36.0
SENSOR_H = 20.25

FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def load_font(sz):
    for fp in FONT_CANDIDATES:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, sz)
            except Exception:
                pass
    return ImageFont.load_default()


def load_exp1_helpers(exp1_script: Path) -> dict:
    """Dynamically exec lines 1..888 of read-only run_exp1_l2_to_l3.py to reuse exact L2 proxy builders."""
    src = exp1_script.read_text()
    marker = "    def setup_uv_projection_modifiers"
    idx = src.index(marker)
    head_src = src[:idx]
    ns = {"__file__": str(exp1_script), "__name__": "exp1_l2_helpers"}
    exec(compile(head_src, str(exp1_script), "exec"), ns)
    return ns


def pure_gaussian_blur(arr_f32: np.ndarray, sigma: float) -> np.ndarray:
    """Pure PIL GaussianBlur on float32 2D array (zero cv2 dependency)."""
    mn, mx = float(arr_f32.min()), float(arr_f32.max())
    rng = max(mx - mn, 1e-6)
    u8 = np.clip(np.rint((arr_f32 - mn) / rng * 255.0), 0, 255).astype(np.uint8)
    bl = np.asarray(Image.fromarray(u8, mode="L").filter(ImageFilter.GaussianBlur(radius=sigma)), dtype=np.float32)
    return bl / 255.0 * rng + mn


def pure_binary_dilate(mask: np.ndarray, radius: int = 1) -> np.ndarray:
    m = mask.astype(bool)
    out = m.copy()
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            if dx == 0 and dy == 0:
                continue
            shifted = np.zeros_like(m)
            sy0, sy1 = max(0, -dy), m.shape[0] - max(0, dy)
            sx0, sx1 = max(0, -dx), m.shape[1] - max(0, dx)
            dy0, dy1 = max(0, dy), m.shape[0] - max(0, -dy)
            dx0, dx1 = max(0, dx), m.shape[1] - max(0, -dx)
            shifted[dy0:dy1, dx0:dx1] = m[sy0:sy1, sx0:sx1]
            out |= shifted
    return out


def pure_binary_close(mask: np.ndarray, radius: int = 2) -> np.ndarray:
    dil = pure_binary_dilate(mask, radius)
    return ~pure_binary_dilate(~dil, radius)


def build_terrain_bin_no_cv2(ai_root: Path, cam_l2: dict, exp1_ns: dict, out_bin: Path, extend_fg_m: float = 28.0):
    """Pure numpy+PIL reproduction of run_exp1_l2_to_l3.py terrain_grid.bin + depression under calibrated harbor."""
    sc_dir = ai_root / "assets/scenes_e/bronze_land"
    exp_dir = ai_root / "assets/scenes_e/bronze_land_cinema_exp"
    man = json.loads((sc_dir / "scene_manifest.json").read_text())

    def read_rg16(p: Path):
        arr = np.asarray(Image.open(p).convert("RGB"), dtype=np.float32)
        return (arr[..., 0] * 256.0 + arr[..., 1]) / 65535.0

    base_depth = read_rg16(sc_dir / "base_wild_depth.png")
    zones = sorted(man["zones"], key=lambda z: (z["zOrder"], z["id"]))
    zone_alphas = {}
    for z in zones:
        r = z["rect"]
        x, y, w, h = r["x"], r["y"], r["w"], r["h"]
        z_rgba = np.asarray(Image.open(sc_dir / z["assets"]["albedo"]).convert("RGBA"), dtype=np.float32)
        full_a = np.zeros((IMG_H, IMG_W), dtype=np.float32)
        full_a[y : y + h, x : x + w] = z_rgba[..., 3] / 255.0
        zone_alphas[z["id"]] = full_a

    wb = np.asarray(Image.open(sc_dir / "water_mask.webp").convert("RGB"), dtype=np.float32)
    wr = np.asarray(Image.open(sc_dir / "zone_river_water.webp").convert("RGBA"), dtype=np.float32)
    r_riv = [z["rect"] for z in zones if z["id"] == "river"][0]
    rx, ry, rw, rh = r_riv["x"], r_riv["y"], r_riv["w"], r_riv["h"]
    w_comp = wb.copy()
    wa = wr[..., 3:4] / 255.0
    w_comp[ry : ry + rh, rx : rx + rw] = w_comp[ry : ry + rh, rx : rx + rw] * (1.0 - wa) + wr[..., :3] * wa
    cut_masks = np.asarray(Image.open(exp_dir / "mid_cutout_masks.webp").convert("RGB"))
    wild_mask = cut_masks[..., 0] >= 128

    unproject_to_world_z = exp1_ns["unproject_to_world_z"]
    unproject_px = exp1_ns["unproject_px"]
    depth_to_zcam = exp1_ns["depth_to_zcam"]

    d_clean = base_depth.copy()
    z_plane = np.zeros(IMG_H, dtype=np.float32)
    for y in range(IMG_H):
        _, t = unproject_to_world_z(cam_l2, IMG_W * 0.5, float(y), 0.0)
        z_plane[y] = t
    d_plane = np.clip(np.log(np.maximum(z_plane / 81.0, 1.05)) / 2.15, 0.08, 0.85)[:, None]
    spike = (np.arange(IMG_H)[:, None] > 520) & (d_clean > d_plane + 0.14)
    d_clean = np.where(spike, d_plane, d_clean)

    # Smooth terrain depth (matches bilateral+Gaussian smooth envelope without cv2)
    d_filt = pure_gaussian_blur(d_clean, sigma=4.2)

    bldg_union = np.zeros((IMG_H, IMG_W), dtype=np.float32)
    for zid in ("quarry", "farm", "center", "industry", "wonder_bronze"):
        bldg_union = np.maximum(bldg_union, zone_alphas[zid])
    bldg_union[305:415, 1040:1195] = 1.0
    bldg_union[430:600, 965:1220] = 1.0
    bldg_union[430:530, 690:930] = 1.0
    bldg_smooth = pure_gaussian_blur(bldg_union, sigma=4.0)
    d_filt = np.clip(d_filt + 0.028 * bldg_smooth, 0.08, 0.86)

    river_cont = w_comp[..., 0] > 110
    under_bridge = np.zeros((IMG_H, IMG_W), dtype=bool)
    under_bridge[515:672, 420:785] = True
    river_cont |= under_bridge & (wb[..., 0] > 85)
    river_cont[588:652, 682:776] = True
    river_cont[:388, :] = False
    river_cont = pure_binary_close(river_cont, radius=2)
    river_bed_dep = pure_binary_dilate(river_cont, radius=1)

    step = 4
    gw = IMG_W // step + 1
    gh_base = IMG_H // step + 1
    extra_t = int(round(extend_fg_m / 2.5)) if extend_fg_m > 0 else 0
    gh = gh_base + extra_t
    xs_t = np.zeros((gh, gw), dtype=np.float32)
    ys_t = np.zeros((gh, gw), dtype=np.float32)
    zs_t = np.zeros((gh, gw), dtype=np.float32)
    val_t = np.zeros((gh, gw), dtype=np.uint8)

    ridge_y = np.full(IMG_W, IMG_H, dtype=np.int32)
    for x in range(IMG_W):
        col_y = np.where(wild_mask[:, x])[0]
        if len(col_y):
            ridge_y[x] = int(col_y[0])

    # Calibrated harbor basin coordinates (depress wild terrain strictly underneath E1/E2 jetty & open berth!)
    d_w = np.array([-0.829712, -0.558192], dtype=np.float64)
    n_w = np.array([-0.558192, 0.829712], dtype=np.float64)
    shore_ref = np.array([-8.4459, 107.7227], dtype=np.float64) + 0.50 * n_w

    for j in range(gh_base):
        py_nom = min(IMG_H - 1, j * step)
        for i in range(gw):
            px = min(IMG_W - 1, i * step)
            ry_p = ridge_y[px]
            if py_nom < ry_p:
                if py_nom + step >= ry_p + 1 and ry_p + 1 < IMG_H:
                    py = ry_p + 1
                else:
                    continue
            else:
                py = py_nom
            if not wild_mask[py, px]:
                continue
            zc = depth_to_zcam(float(d_filt[py, px]))
            X, Y, Z = unproject_px(cam_l2, float(px), float(py), zc)
            if river_bed_dep[py, px]:
                Z = min(Z, -2.5)
            # Keep wild terrain cleanly recessed under calibrated harbor berth & quay apron so zero Z-fighting
            rel = np.array([X, Y]) - shore_ref
            s_d = float(np.dot(rel, d_w))
            s_n = float(np.dot(rel, n_w))
            if -14.0 <= s_d <= 28.0 and -6.0 <= s_n <= 18.0:
                if s_n > -0.2:
                    Z = min(Z, -2.0)  # open harbor water & jetty footprint
                else:
                    Z = min(Z, 1.15)  # cleanly below calibrated stone quay Z=1.465m
            xs_t[j, i] = X
            ys_t[j, i] = Y
            zs_t[j, i] = Z
            val_t[j, i] = 1

    if extra_t > 0:
        dx_per_m = -0.35
        for e in range(1, extra_t + 1):
            j = gh_base - 1 + e
            dy = e * (extend_fg_m / extra_t)
            for i in range(gw):
                if val_t[gh_base - 1, i]:
                    X = xs_t[gh_base - 1, i] + dx_per_m * dy
                    Y = ys_t[gh_base - 1, i] - dy
                    Z = zs_t[gh_base - 1, i]
                    rel = np.array([X, Y]) - shore_ref
                    s_d = float(np.dot(rel, d_w))
                    s_n = float(np.dot(rel, n_w))
                    if -14.0 <= s_d <= 28.0 and -6.0 <= s_n <= 18.0:
                        Z = min(Z, -2.0 if s_n > -0.2 else 1.15)
                    xs_t[j, i] = X
                    ys_t[j, i] = Y
                    zs_t[j, i] = Z
                    val_t[j, i] = 1

    out_bin.parent.mkdir(parents=True, exist_ok=True)
    with open(out_bin, "wb") as f:
        f.write(struct.pack("<ii", gw, gh))
        f.write(xs_t.tobytes())
        f.write(ys_t.tobytes())
        f.write(zs_t.tobytes())
        f.write(val_t.tobytes())
    return out_bin


def build_bridge_grounded(exp1_ns, cam_l2, tf, col):
    """Exact L2 3-arch bridge + parapet/braziers, with Pier 1 & Pier 2 bases grounded cleanly to Z=-0.50m."""
    def interp_curve(xs_c, ys_c, xv):
        return float(np.interp(xv, xs_c, ys_c))
    xform_pt = exp1_ns["xform_pt"]
    unproject_px = exp1_ns["unproject_px"]
    add_brazier_bm = exp1_ns["add_brazier_bm"]
    link_mesh_obj = exp1_ns["link_mesh_obj"]

    bm_body = bmesh.new()
    bm_para = bmesh.new()

    spine_x = [305.0, 350.0, 405.0, 460.0, 520.0, 585.0, 650.0, 715.0, 785.0, 860.0, 924.0, 956.0]
    y_ptop = [472.0, 470.0, 469.0, 471.0, 475.0, 488.0, 506.0, 530.0, 558.0, 591.0, 621.0, 636.0]
    y_pbot = [487.0, 485.0, 483.0, 486.0, 491.0, 504.0, 523.0, 548.0, 577.0, 610.0, 639.0, 653.0]
    z_spine = [145.0, 141.0, 137.0, 133.5, 130.0, 126.5, 123.0, 120.0, 117.0, 114.0, 111.5, 110.0]

    road_depth_m = 6.0
    para_thick_m = 1.05
    xs_para = list(range(305, 957, 12)) + [956]

    f_top, f_bot, f_top_in, f_bot_in = [], [], [], []
    for x in xs_para:
        yt = interp_curve(spine_x, y_ptop, x)
        yb = interp_curve(spine_x, y_pbot, x)
        zc = interp_curve(spine_x, z_spine, x)
        tx, ty = xform_pt(x, yt, tf)
        bx, by = xform_pt(x, yb, tf)
        pt = unproject_px(cam_l2, tx, ty, zc)
        pb = unproject_px(cam_l2, bx, by, zc)
        f_top.append(bm_para.verts.new(pt))
        f_bot.append(bm_para.verts.new((pb[0], pt[1], pb[2])))
        f_top_in.append(bm_para.verts.new((pt[0], pt[1] + para_thick_m, pt[2])))
        f_bot_in.append(bm_para.verts.new((pb[0], pt[1] + para_thick_m, pb[2])))

    for i in range(len(xs_para) - 1):
        bm_para.faces.new([f_bot[i], f_bot[i + 1], f_top[i + 1], f_top[i]])
        bm_para.faces.new([f_top[i], f_top[i + 1], f_top_in[i + 1], f_top_in[i]])
        bm_para.faces.new([f_top_in[i], f_top_in[i + 1], f_bot_in[i + 1], f_bot_in[i]])
        bm_para.faces.new([f_bot_in[i], f_bot_in[i + 1], f_bot[i + 1], f_bot[i]])
    bm_para.faces.new([f_bot[0], f_top[0], f_top_in[0], f_bot_in[0]])
    bm_para.faces.new([f_bot_in[-1], f_top_in[-1], f_top[-1], f_bot[-1]])

    xs_back = [x for x in xs_para if x >= 348]
    b_top, b_bot, b_top_in, b_bot_in = [], [], [], []
    ox, oy = 0.28 * road_depth_m, 0.96 * road_depth_m
    tx_b, ty_b = 0.28 * para_thick_m, 0.96 * para_thick_m
    for x in xs_back:
        yt = interp_curve(spine_x, y_ptop, x)
        yb = interp_curve(spine_x, y_pbot, x)
        zc = interp_curve(spine_x, z_spine, x)
        tx, ty = xform_pt(x, yt, tf)
        bx, by = xform_pt(x, yb, tf)
        pt = unproject_px(cam_l2, tx, ty, zc)
        pb = unproject_px(cam_l2, bx, by, zc)
        ht = (pt[2] - pb[2]) * 0.92
        p_base = (pb[0] + ox, pt[1] + oy, pb[2])
        p_t = (pt[0] + ox, pt[1] + oy, pb[2] + ht)
        b_bot.append(bm_para.verts.new(p_base))
        b_top.append(bm_para.verts.new(p_t))
        b_bot_in.append(bm_para.verts.new((p_base[0] + tx_b, p_base[1] + ty_b, p_base[2])))
        b_top_in.append(bm_para.verts.new((p_t[0] + tx_b, p_t[1] + ty_b, p_t[2])))

    for i in range(len(xs_back) - 1):
        bm_para.faces.new([b_bot[i], b_bot[i + 1], b_top[i + 1], b_top[i]])
        bm_para.faces.new([b_top[i], b_top[i + 1], b_top_in[i + 1], b_top_in[i]])
        bm_para.faces.new([b_top_in[i], b_top_in[i + 1], b_bot_in[i + 1], b_bot_in[i]])
        bm_para.faces.new([b_bot_in[i], b_bot_in[i + 1], b_bot[i + 1], b_bot[i]])

    add_brazier_bm(bm_para, cam_l2, 449, 469, 11.0, 15.0, 134.0, tf)
    add_brazier_bm(bm_para, cam_l2, 502, 461, 11.0, 14.5, 138.5, tf)
    add_brazier_bm(bm_para, cam_l2, 658, 521, 14.5, 18.0, 123.0, tf)
    add_brazier_bm(bm_para, cam_l2, 712, 503, 13.5, 16.5, 127.5, tf)

    # M1 SILHOUETTE REFINEMENT: Add 4 sculptural stone plinths + flared bronze fire bowls cleanly atop the EXACT
    # front & back bridge parapet coping (flanking Grand Arch 2, matching l3_coherent_nb3.png!).
    add_cylinder_bm = exp1_ns["add_cylinder_bm"]
    brazier_stations = [449.0, 658.0]  # flanking Arch 2 left & right piers
    for x_st in brazier_stations:
        yt = interp_curve(spine_x, y_ptop, x_st)
        yb = interp_curve(spine_x, y_pbot, x_st)
        zc = interp_curve(spine_x, z_spine, x_st)
        tx, ty = xform_pt(x_st, yt, tf)
        bx, by = xform_pt(x_st, yb, tf)
        pt = unproject_px(cam_l2, tx, ty, zc)
        pb = unproject_px(cam_l2, bx, by, zc)
        ht = (pt[2] - pb[2]) * 0.92
        # Front parapet brazier (centered on front coping wall)
        fx, fy, fz = pt[0], pt[1] + 0.5 * para_thick_m, pt[2] - 0.08
        # Back parapet brazier (centered on back coping wall)
        bx_w, by_w, bz_w = pt[0] + ox + 0.5 * tx_b, pt[1] + oy + 0.5 * ty_b, pb[2] + ht - 0.08
        for cx, cy, cz, br in ((fx, fy, fz, 0.92), (bx_w, by_w, bz_w, 0.90)):
            add_cylinder_bm(bm_para, cx, cy, cz, cz + 0.80, br * 0.68, br * 0.60, segs=12)
            add_cylinder_bm(bm_para, cx, cy, cz + 0.80, cz + 1.42, br * 0.62, br * 1.15, segs=12)
            add_cylinder_bm(bm_para, cx, cy, cz + 1.42, cz + 1.62, br * 1.15, br * 1.00, segs=12)

    arch_specs = [
        (366.0, 427.0, 517.0, 565.0, 576.0),
        (467.0, 626.0, 524.0, 614.0, 634.0),
        (684.0, 777.0, 589.0, 650.0, 652.0),
    ]

    def bridge_bottom_y(x):
        for ax0, ax1, yc, ysl, ysr in arch_specs:
            if ax0 < x < ax1:
                u = (x - ax0) / (ax1 - ax0)
                s = math.sqrt(max(0.0, 1.0 - (2.0 * u - 1.0) ** 2))
                ys = ysl * (1.0 - u) + ysr * u
                return ys - (ys - yc) * s
        if x <= 366.0:
            return 556.0 + (x - 305.0) * 0.14
        if 427.0 <= x <= 467.0:
            return 615.0
        if 626.0 <= x <= 684.0:
            return 666.0
        t = (x - 777.0) / max(956.0 - 777.0, 1.0)
        return 651.0 + t * 5.0

    xs_sample = sorted(set(
        list(range(305, 957, 6)) +
        [365, 366, 367, 372, 380, 395, 412, 420, 426, 427, 428,
         466, 467, 468, 474, 486, 505, 525, 545, 565, 585, 605, 618, 625, 626, 627,
         683, 684, 685, 692, 705, 725, 745, 762, 770, 776, 777, 778, 924, 956]
    ))

    ox_full = 0.28 * (road_depth_m + para_thick_m)
    oy_full = 0.96 * (road_depth_m + para_thick_m)
    vf_t, vf_b, vb_t, vb_b = [], [], [], []
    for x in xs_sample:
        yt = interp_curve(spine_x, y_pbot, x) - 1.0
        yb = bridge_bottom_y(x)
        zc = interp_curve(spine_x, z_spine, x)
        tx, ty = xform_pt(x, yt, tf)
        bx, by = xform_pt(x, yb, tf)
        pt = unproject_px(cam_l2, tx, ty, zc)
        pb = unproject_px(cam_l2, bx, by, zc)
        zb = pb[2]
        # M1 PROXY FIX: ground Pier 1 (427..467), Pier 2 (626..684), and both abutments cleanly below water!
        if (427.0 <= x <= 467.0) or (626.0 <= x <= 684.0):
            zb = min(zb, -0.50)
        elif x <= 366.0 or x >= 777.0:
            zb = min(zb, -0.50)
        vf_t.append(bm_body.verts.new(pt))
        vf_b.append(bm_body.verts.new((pb[0], pt[1], zb)))
        vb_t.append(bm_body.verts.new((pt[0] + ox_full, pt[1] + oy_full, pt[2])))
        vb_b.append(bm_body.verts.new((pb[0] + ox_full, pt[1] + oy_full, zb)))

    for i in range(len(xs_sample) - 1):
        bm_body.faces.new([vf_b[i], vf_b[i + 1], vf_t[i + 1], vf_t[i]])
        bm_body.faces.new([vb_t[i], vb_t[i + 1], vb_b[i + 1], vb_b[i]])
        bm_body.faces.new([vf_t[i], vf_t[i + 1], vb_t[i + 1], vb_t[i]])
        bm_body.faces.new([vb_b[i], vb_b[i + 1], vf_b[i + 1], vf_b[i]])
    bm_body.faces.new([vb_b[0], vf_b[0], vf_t[0], vb_t[0]])
    bm_body.faces.new([vf_b[-1], vb_b[-1], vb_t[-1], vf_t[-1]])

    o_body = link_mesh_obj("M1_Bridge_Body_Arches", bm_body, 7, col)
    o_para = link_mesh_obj("L2_Bridge_Parapet_Braziers", bm_para, 9, col)
    return o_body, o_para


def build_harbor_split_no_conflicts(exp1_ns, cam_l2, tf, col):
    """Split legacy ID=7 harbor assemblies cleanly into IDs 10/11/12, DROP floating FG boxes, and GROUND quay skirts."""
    add_crenellated_block_bm = exp1_ns["add_crenellated_block_bm"]
    add_extruded_screen_strip_bm = exp1_ns["add_extruded_screen_strip_bm"]
    add_pitched_house_bm = exp1_ns["add_pitched_house_bm"]
    add_screen_box_bm = exp1_ns["add_screen_box_bm"]
    xform_rect = exp1_ns["xform_rect"]
    link_mesh_obj = exp1_ns["link_mesh_obj"]

    # ID 10: Right-Bank Beacon / Watchtower + Curtain Wall (grounded cleanly into bank!)
    bm_bcn = bmesh.new()
    add_crenellated_block_bm(bm_bcn, cam_l2, 1048, 305, 1122, 404, 198.0, 15.0, 5, tf)
    add_crenellated_block_bm(bm_bcn, cam_l2, 1106, 352, 1185, 401, 206.0, 8.5, 6, tf)
    for v in bm_bcn.verts:
        if v.co.z < 6.5:
            v.co.z = -0.60
    o_bcn = link_mesh_obj("M1_Beacon_Watchtower", bm_bcn, 10, col)

    # ID 11: Inner Peninsula Harbor (behind the 3-arch bridge)
    # M1 SECOND-VIEW DISCOVERY: In Cam_L2 (Z=45m) this peninsula quay hovered at Z=+2.29m above water!
    # From Cam_M1_Lookback looking obliquely through Grand Arch 2, its floating underside was exposed.
    # Grounding the waterfront quay/dock skirts cleanly to Z=-0.60m turns it into a solid masonry harbor embankment!
    bm_in = bmesh.new()
    add_extruded_screen_strip_bm(
        bm_in, cam_l2,
        [(695, 496), (785, 496), (860, 488), (924, 480)],
        [(695, 514), (785, 516), (860, 504), (924, 492)],
        [158.0, 162.0, 166.0, 170.0],
        18.0, tf,
    )
    add_screen_box_bm(bm_in, cam_l2, 804, 512, 856, 526, 154.0, 4.5, tf)
    add_screen_box_bm(bm_in, cam_l2, 864, 492, 916, 504, 162.0, 4.5, tf)
    for v in bm_in.verts:
        if v.co.z < 2.95:
            v.co.z = -0.60
    # Add the two inner-harbor stone buildings sitting flush atop the grounded quay (Z ~ 3.2..6.3m)
    ax0, ay0, ax1, ay1 = xform_rect(700, 444, 778, 496, tf)
    add_pitched_house_bm(bm_in, cam_l2, ax0, ay0, ax1, ay1, 164.0, 10.5, roof_frac=0.40, ridge_x=True)
    add_screen_box_bm(bm_in, cam_l2, 774, 434, 854, 486, 170.0, 10.5, tf)
    o_in = link_mesh_obj("M1_Inner_Peninsula_Harbor", bm_in, 11, col)

    # ID 12: Right-Bank Village & Market
    bm_vil = bmesh.new()
    ax0, ay0, ax1, ay1 = xform_rect(1112, 436, 1178, 484, tf)
    add_pitched_house_bm(bm_vil, cam_l2, ax0, ay0, ax1, ay1, 154.0, 9.5, roof_frac=0.38, ridge_x=True)
    add_screen_box_bm(bm_vil, cam_l2, 1164, 456, 1212, 494, 150.0, 8.5, tf)
    ax0, ay0, ax1, ay1 = xform_rect(1114, 486, 1196, 544, tf)
    add_pitched_house_bm(bm_vil, cam_l2, ax0, ay0, ax1, ay1, 136.0, 10.0, roof_frac=0.38, ridge_x=True)
    ax0, ay0, ax1, ay1 = xform_rect(1038, 516, 1148, 592, tf)
    add_pitched_house_bm(bm_vil, cam_l2, ax0, ay0, ax1, ay1, 122.0, 11.0, roof_frac=0.40, ridge_x=True)
    ax0, ay0, ax1, ay1 = xform_rect(974, 518, 1026, 556, tf)
    add_pitched_house_bm(bm_vil, cam_l2, ax0, ay0, ax1, ay1, 132.0, 6.5, roof_frac=0.48, ridge_x=False)
    add_screen_box_bm(bm_vil, cam_l2, 1068, 470, 1116, 496, 152.0, 5.5, tf)
    o_vil = link_mesh_obj("M1_RightBank_Village", bm_vil, 12, col)

    # NOTE: Legacy floating FG coarse jetty box (458,682,550,720 @ Z=[2.94,3.34]m) and oversized FG stall
    # (698,648,818,744 @ Z=[3.77,7.22]m) are DELIBERATELY EXCLUDED and replaced by calibrated E1/E2 jetty & props!
    return [o_bcn, o_in, o_vil]


def build_trimmed_shore_quay(col):
    """Calibrated E1/E2 stone quay (Z=1.465m) trimmed cleanly at Bridge Arch 3 right abutment so Arch 3 stays open water!"""
    d_w = np.array([-0.829712, -0.558192], dtype=np.float64)
    n_w = np.array([-0.558192, 0.829712], dtype=np.float64)
    start_w = np.array([-8.4459, 107.7227], dtype=np.float64)
    shore_ref = start_w + 0.50 * n_w
    quay_z = 1.465

    pts_2d = [
        shore_ref + 26.0 * d_w - 0.6 * n_w,
        shore_ref - 11.2 * d_w + 0.3 * n_w,
        shore_ref - 15.8 * d_w - 5.2 * n_w,
        shore_ref - 28.0 * d_w - 8.5 * n_w,
        shore_ref - 30.0 * d_w - 32.0 * n_w,
        shore_ref + 30.0 * d_w - 32.0 * n_w,
    ]
    bm = bmesh.new()
    top_v = [bm.verts.new((float(p[0]), float(p[1]), quay_z)) for p in pts_2d]
    bot_v = [bm.verts.new((float(p[0]), float(p[1]), -0.55)) for p in pts_2d]
    bm.faces.new(top_v)
    bm.faces.new(list(reversed(bot_v)))
    n = len(pts_2d)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new([bot_v[i], bot_v[j], top_v[j], top_v[i]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("M1_Shore_Quay")
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new("M1_Shore_Quay", me)
    obj.pass_index = 21
    col.objects.link(obj)
    return obj


def build_left_abutment_rock_bank(col):
    """Design-completion rocky left-bank cliff supporting the NW abutment of the 3-arch bridge (unseen from Cam_E0_Work)."""
    bm = bmesh.new()
    pts_top = [
        (-52.0, 134.0, 8.8),
        (-33.5, 139.0, 8.2),
        (-31.0, 144.0, 8.4),
        (-34.0, 155.0, 9.2),
        (-54.0, 155.0, 10.0),
    ]
    pts_bot = [
        (-54.0, 128.0, -1.0),
        (-28.5, 134.5, -1.0),
        (-27.0, 145.0, -1.0),
        (-30.0, 158.0, -1.0),
        (-56.0, 158.0, -1.0),
    ]
    tv = [bm.verts.new(p) for p in pts_top]
    bv = [bm.verts.new(p) for p in pts_bot]
    bm.faces.new(tv)
    bm.faces.new(list(reversed(bv)))
    for i in range(len(tv)):
        j = (i + 1) % len(tv)
        bm.faces.new([bv[i], bv[j], tv[j], tv[i]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("M1_LeftBank_AbutmentCliff")
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new("M1_LeftBank_AbutmentCliff", me)
    obj.pass_index = 1
    col.objects.link(obj)
    return obj


def export_camera_json(cam_obj, out_path: Path, cam_l3_ref: dict, cam_e0_ref: dict):
    """Export exact camera.json matching plate_v1/camera.json conventions (pinhole intrinsics + extrinsics)."""
    m = cam_obj.matrix_world
    loc = [round(float(v), 6) for v in m.translation]
    right = (m.to_3x3() @ Vector((1, 0, 0))).normalized()
    up = (m.to_3x3() @ Vector((0, 1, 0))).normalized()
    fwd = (m.to_3x3() @ Vector((0, 0, -1))).normalized()
    lens = float(cam_obj.data.lens)
    f_px = lens * IMG_W / SENSOR_W
    cx, cy = 671.5, 377.5
    yaw_rad = float(cam_obj.rotation_euler.z)
    pitch_down_rad = math.pi * 0.5 - float(cam_obj.rotation_euler.x)

    c2w = [[round(float(m[r][c]), 6) for c in range(4)] for r in range(4)]
    w2c_m = m.inverted()
    w2c = [[round(float(w2c_m[r][c]), 6) for c in range(4)] for r in range(4)]
    # OpenCV convention (+X right, +Y down, +Z forward)
    R_cv = np.array([
        [right.x, right.y, right.z],
        [-up.x, -up.y, -up.z],
        [fwd.x, fwd.y, fwd.z],
    ], dtype=np.float64)
    t_cv = -R_cv @ np.array(loc, dtype=np.float64)
    w2c_cv = np.eye(4, dtype=np.float64)
    w2c_cv[:3, :3] = R_cv
    w2c_cv[:3, 3] = t_cv
    K = np.array([[f_px, 0.0, cx], [0.0, f_px, cy], [0.0, 0.0, 1.0]], dtype=np.float64)
    P34 = K @ w2c_cv[:3, :]

    hfov = math.degrees(2.0 * math.atan(SENSOR_W / (2.0 * lens)))
    vfov = math.degrees(2.0 * math.atan(SENSOR_H / (2.0 * lens)))

    data = {
        "name": cam_obj.name,
        "resolution": [IMG_W, IMG_H],
        "lens_mm": lens,
        "sensor_w": SENSOR_W,
        "sensor_h": SENSOR_H,
        "focal_px": round(f_px, 6),
        "principal_point_px": [cx, cy],
        "hfov_deg": round(hfov, 4),
        "vfov_deg": round(vfov, 4),
        "cam_loc": loc,
        "pitch_down_rad": round(pitch_down_rad, 6),
        "pitch_down_deg": round(math.degrees(pitch_down_rad), 4),
        "yaw_rad": round(yaw_rad, 6),
        "yaw_deg": round(math.degrees(yaw_rad), 4),
        "rot_euler_xyz": [round(float(v), 6) for v in cam_obj.rotation_euler],
        "basis_world": {
            "right": [round(float(v), 6) for v in right],
            "up": [round(float(v), 6) for v in up],
            "forward": [round(float(v), 6) for v in fwd],
        },
        "intrinsics_K": [[round(float(v), 6) for v in row] for row in K],
        "cam_to_world_4x4": c2w,
        "world_to_cam_4x4": w2c,
        "world_to_cam_cv_4x4": [[round(float(v), 6) for v in row] for row in w2c_cv],
        "projection_3x4": [[round(float(v), 6) for v in row] for row in P34],
        "relationship_to_upstream": {
            "delta_xyz_vs_cam_l3_m": [round(loc[i] - cam_l3_ref["cam_loc"][i], 4) for i in range(3)],
            "delta_yaw_vs_cam_l3_deg": round(math.degrees(yaw_rad) - (-5.5), 4),
            "delta_pitch_down_vs_cam_l3_deg": round(math.degrees(pitch_down_rad) - 4.6, 4),
            "delta_xyz_vs_cam_e0_work_m": [round(loc[i] - cam_e0_ref["cam_loc"][i], 4) for i in range(3)],
            "delta_yaw_vs_cam_e0_work_deg": round(math.degrees(yaw_rad) - cam_e0_ref["yaw_deg"], 4),
            "delta_pitch_down_vs_cam_e0_work_deg": round(math.degrees(pitch_down_rad) - cam_e0_ref["pitch_down_deg"], 4),
        },
    }
    out_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    return data


def add_cam_look_at(name: str, loc, target, lens_mm: float, col):
    cam_data = bpy.data.cameras.new(name)
    cam_data.lens = float(lens_mm)
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.sensor_width = SENSOR_W
    cam_data.clip_start = 0.5
    cam_data.clip_end = 2500.0
    cam_obj = bpy.data.objects.new(name, cam_data)
    cam_obj.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler("XYZ")
    col.objects.link(cam_obj)
    return cam_obj


def append_objects_from_blend(blend_path: Path, names: list, col) -> dict:
    out = {}
    with bpy.data.libraries.load(str(blend_path), link=False) as (data_from, data_to):
        avail = set(data_from.objects)
        data_to.objects = [n for n in names if n in avail]
    for o in data_to.objects:
        if o is not None:
            col.objects.link(o)
            out[o.name] = o
    return out


def make_clay_mat(name: str, rgb=(0.76, 0.74, 0.71), ao_dist=14.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.inputs["Distance"].default_value = ao_dist
    ao.inputs["Color"].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 0.52
    mix.inputs["A"].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
    nt.links.new(ao.outputs["Color"], mix.inputs["B"])
    bsdf = nt.nodes.new("ShaderNodeBsdfDiffuse")
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Color"])
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def main():
    t0 = time.time()
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blender-worker", action="store_true")
    ap.add_argument("--ai-pipeline-root", type=Path, required=True)
    ap.add_argument("--work-art-dir", type=Path, required=True)
    ap.add_argument("--e2-dir", type=Path, required=True)
    ap.add_argument("--e5-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--skip-candidates", action="store_true", help="Skip re-rendering 6 initial candidates once locked")
    args = ap.parse_args(argv)

    ai_root = args.ai_pipeline_root.resolve()
    work_art = args.work_art_dir.resolve()
    e2_dir = args.e2_dir.resolve()
    e5_dir = args.e5_dir.resolve()
    out_dir = args.out_dir.resolve()

    exp1_ns = load_exp1_helpers(ai_root / "exp_ai_pipeline/tools/run_exp1_l2_to_l3.py")
    l2_meta = json.loads((ai_root / "exp_concept_proxy/assets/l2/l2_proxy_meta.json").read_text())
    cam_l2_meta = l2_meta["camera"]
    cam_l2 = exp1_ns["make_camera_params"](
        lens_mm=cam_l2_meta["lens_mm"],
        cam_loc=cam_l2_meta["cam_loc"],
        pitch_down_deg=cam_l2_meta["pitch_down_deg"],
        yaw_deg=math.degrees(cam_l2_meta["yaw_rad"]),
    )
    cam_l3 = exp1_ns["make_camera_params"](lens_mm=35.0, cam_loc=(-6.0, 50.0, 17.5), pitch_down_deg=4.6, yaw_deg=-5.5)
    cam_e0_json = json.loads((work_art / "exchange/plate_v1/camera.json").read_text())
    cam_e0 = exp1_ns["make_camera_params"](
        lens_mm=cam_e0_json["lens_mm"],
        cam_loc=cam_e0_json["cam_loc"],
        pitch_down_deg=cam_e0_json["pitch_down_deg"],
        yaw_deg=cam_e0_json["yaw_deg"],
    )
    # Official selected Cam_M1_Lookback (35 mm waterside oblique lookback framing ship + water reflection + jetty +
    # 3-arch bridge + 4 braziers + grounded inner harbor + Sun Temple + full Beacon Tower!)
    cam_m1 = exp1_ns["make_camera_params"](lens_mm=35.0, cam_loc=(-36.5, 75.5, 14.8), pitch_down_deg=7.6, yaw_deg=-26.0)
    tf = l2_meta["fitOffsets"]

    # Clean empty Blender scene
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.frame_start = 0
    scene.frame_end = 239
    scene.render.fps = 24
    col_city = bpy.data.collections.new("M1_Shared_FullCity_Proxy")
    col_harbor = bpy.data.collections.new("M1_Calibrated_Harbor_E1E2")
    col_dyn = bpy.data.collections.new("M1_Dynamic_Actors_E2E5")
    col_cams = bpy.data.collections.new("M1_Cameras_And_Sun")
    for c in (col_city, col_harbor, col_dyn, col_cams):
        scene.collection.children.link(c)

    # 1. Build terrain binary (no cv2) & depress river-channel lumps cleanly below Z=-2.4m
    terrain_bin = build_terrain_bin_no_cv2(ai_root, cam_l2, exp1_ns, out_dir / "data/m1_terrain_grid.bin", extend_fg_m=28.0)
    with open(terrain_bin, "rb") as f:
        gw, gh = struct.unpack("<ii", f.read(8))
        xs = np.frombuffer(f.read(gw * gh * 4), dtype=np.float32).reshape(gh, gw)
        ys = np.frombuffer(f.read(gw * gh * 4), dtype=np.float32).reshape(gh, gw)
        zs = np.frombuffer(f.read(gw * gh * 4), dtype=np.float32).reshape(gh, gw)
        val = np.frombuffer(f.read(gw * gh), dtype=np.uint8).reshape(gh, gw)
    bm_t = bmesh.new()
    vgrid = [[None] * gw for _ in range(gh)]
    for j in range(gh):
        for i in range(gw):
            if val[j, i]:
                vx, vy, vz = float(xs[j, i]), float(ys[j, i]), float(zs[j, i])
                # Open river channel flowing through Arch 1, Arch 2, and Arch 3 (preserving left bank cliff & right bank shore)
                in_main_channel = (-34.0 <= vx <= 22.0 and 82.0 <= vy <= 172.0 and -1.5 < vz < 5.5)
                if in_main_channel:
                    on_right_bank_shore = (vx > 9.5 and vy < 118.0) or (vx > 20.0 and vy < 145.0)
                    on_left_bank_cliff = (vx < -28.0 and vy > 132.0)
                    if not on_right_bank_shore and not on_left_bank_cliff:
                        vz = -2.4
                vgrid[j][i] = bm_t.verts.new((vx, vy, vz))
    for j in range(gh - 1):
        for i in range(gw - 1):
            v00, v10, v01, v11 = vgrid[j][i], vgrid[j][i + 1], vgrid[j + 1][i], vgrid[j + 1][i + 1]
            if v00 and v10 and v01 and v11:
                bm_t.faces.new([v00, v01, v11, v10])
    o_terrain = exp1_ns["link_mesh_obj"]("L2_Terrain_Wild", bm_t, 1, col_city, recalc_normals=True, smooth=True)
    o_left_cliff = build_left_abutment_rock_bank(col_city)

    # Continuous Z=0.000m river water plane
    bm_w = bmesh.new()
    bm_w.faces.new([
        bm_w.verts.new((-280.0, 20.0, 0.0)),
        bm_w.verts.new((220.0, 20.0, 0.0)),
        bm_w.verts.new((220.0, 440.0, 0.0)),
        bm_w.verts.new((-280.0, 440.0, 0.0)),
    ])
    o_water = exp1_ns["link_mesh_obj"]("M1_Water_Plane", bm_w, 2, col_city, recalc_normals=True, smooth=False)

    # 2. Exact L2 architectural landmarks + grounded bridge + 4 braziers + split ID 7 (no conflicting FG boxes!)
    o_wonder = exp1_ns["build_wonder"](cam_l2, tf["wonder"], col_city)
    o_citadel = exp1_ns["build_citadel"](cam_l2, tf["citadel"], col_city)
    o_quarry = exp1_ns["build_quarry"](cam_l2, tf["quarry"], col_city)
    o_farm = exp1_ns["build_farm"](cam_l2, tf["farm"], col_city)
    o_foundry = exp1_ns["build_foundry"](cam_l2, tf["foundry"], col_city)
    o_bridge, o_para = build_bridge_grounded(exp1_ns, cam_l2, tf["bridge"], col_city)
    harbor_split = build_harbor_split_no_conflicts(exp1_ns, cam_l2, tf["harbor"], col_city)

    # 3. Verbatim calibrated E1/E2 foreground jetty + trimmed Arch-3-safe stone quay!
    e0_blend = work_art / "exchange/plate_v1/static_scene/e0_static_only.blend"
    e0_imported = append_objects_from_blend(
        e0_blend,
        ["E0_Jetty_Deck", "E0_Jetty_Fascia", "E0_Near_Piles", "E0_Far_Piles", "E0_Occluder_Props"],
        col_harbor,
    )
    id_remap = {
        "E0_Jetty_Deck": 23,
        "E0_Jetty_Fascia": 24,
        "E0_Near_Piles": 25,
        "E0_Far_Piles": 26,
        "E0_Occluder_Props": 27,
    }
    for k, pid in id_remap.items():
        if k in e0_imported:
            e0_imported[k].pass_index = pid
    o_quay = build_trimmed_shore_quay(col_harbor)

    # 4. Import exact E2 animated Hero Ship & Crate + E5 Modular Worker Rig (240f intact!)
    e2_blend = e2_dir / "scene/scene_e2.blend"
    e2_dyn = append_objects_from_blend(e2_blend, ["E0_Hero_Ship", "E0_Ship_Bilge_Floor", "E0_Wooden_Crate"], col_dyn)
    if "E0_Hero_Ship" in e2_dyn:
        e2_dyn["E0_Hero_Ship"].pass_index = 301
    if "E0_Ship_Bilge_Floor" in e2_dyn:
        e2_dyn["E0_Ship_Bilge_Floor"].pass_index = 301
    if "E0_Wooden_Crate" in e2_dyn:
        e2_dyn["E0_Wooden_Crate"].pass_index = 201

    e5_blend = e5_dir / "scene/scene_e5_worker.blend"
    with bpy.data.libraries.load(str(e5_blend), link=False) as (df, dt):
        dt.objects = [n for n in df.objects if n == "E2_WorkerRig" or n.startswith("E5_Base_") or n.startswith("E5_Mod_")]
    e5_objs = {}
    for o in dt.objects:
        if o is not None:
            col_dyn.objects.link(o)
            e5_objs[o.name] = o

    # 5. Cameras & World Sun (SUN_DIR = [0.55127, -0.52120, 0.65150])
    cam_l2_obj = exp1_ns["create_camera_obj"]("Cam_L2", cam_l2, col_cams)
    cam_l3_obj = exp1_ns["create_camera_obj"]("Cam_L3", cam_l3, col_cams)
    cam_e0_obj = exp1_ns["create_camera_obj"]("Cam_E0_Work", cam_e0, col_cams)
    cam_e0_obj.data.clip_start = 0.5
    cam_e0_obj.data.clip_end = 2500.0
    cam_m1_obj = exp1_ns["create_camera_obj"]("Cam_M1_Lookback", cam_m1, col_cams)
    cam_m1_obj.data.clip_start = 0.5
    cam_m1_obj.data.clip_end = 2500.0
    bpy.context.view_layer.update()
    export_camera_json(cam_m1_obj, out_dir / "data/camera_m1_lookback.json", cam_l3, cam_e0_json)

    sun_data = bpy.data.lights.new("E0_KeySun", type="SUN")
    sun_data.energy = 2.85
    sun_data.angle = math.radians(1.0)
    sun_data.color = (1.0, 0.94, 0.84)
    sun_obj = bpy.data.objects.new("E0_KeySun", sun_data)
    sun_dir = Vector((0.55127, -0.52120, 0.65150)).normalized()
    sun_obj.rotation_euler = (-sun_dir).to_track_quat("-Z", "Y").to_euler("XYZ")
    col_cams.objects.link(sun_obj)

    # Assign crisp readable clay materials for greybox verification (preserve E5 worker materials intact!)
    mat_terrain = make_clay_mat("M1_Clay_Terrain", (0.62, 0.59, 0.52), 18.0)
    mat_water = make_clay_mat("M1_Clay_Water", (0.24, 0.39, 0.42), 8.0)
    mat_arch = make_clay_mat("M1_Clay_Arch", (0.78, 0.74, 0.67), 16.0)
    mat_bridge = make_clay_mat("M1_Clay_Bridge", (0.82, 0.76, 0.66), 14.0)
    mat_wonder = make_clay_mat("M1_Clay_Wonder", (0.90, 0.80, 0.58), 18.0)
    mat_jetty = make_clay_mat("M1_Clay_Jetty", (0.68, 0.54, 0.39), 6.0)
    mat_quay = make_clay_mat("M1_Clay_Quay", (0.76, 0.68, 0.56), 10.0)
    mat_ship = make_clay_mat("M1_Clay_Ship", (0.58, 0.38, 0.22), 5.0)
    mat_crate = make_clay_mat("M1_Clay_Crate", (0.86, 0.76, 0.46), 3.0)

    def set_mat(o, m):
        o.data.materials.clear()
        o.data.materials.append(m)

    set_mat(o_terrain, mat_terrain)
    set_mat(o_left_cliff, mat_terrain)
    set_mat(o_water, mat_water)
    set_mat(o_wonder, mat_wonder)
    for o in (o_citadel, o_quarry, o_farm, o_foundry, *harbor_split):
        set_mat(o, mat_arch)
    set_mat(o_bridge, mat_bridge)
    set_mat(o_para, mat_bridge)
    set_mat(o_quay, mat_quay)
    for k, o in e0_imported.items():
        set_mat(o, mat_jetty if "Jetty" in k or "Piles" in k else mat_quay)
    for k in ("E0_Hero_Ship", "E0_Ship_Bilge_Floor"):
        if k in e2_dyn:
            set_mat(e2_dyn[k], mat_ship)
    if "E0_Wooden_Crate" in e2_dyn:
        set_mat(e2_dyn["E0_Wooden_Crate"], mat_crate)

    # Save canonical unified shared proxy scene with locked Cam_M1_Lookback!
    scene.camera = cam_m1_obj
    blend_out = out_dir / "scene/scene_m1_shared_proxy.blend"
    blend_out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_out))

    # Collect inventory JSON
    inv = []
    for o in sorted(bpy.data.objects, key=lambda x: (x.pass_index, x.name)):
        if o.type == "MESH":
            bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
            inv.append({
                "name": o.name,
                "pass_index": int(o.pass_index),
                "verts": len(o.data.vertices),
                "faces": len(o.data.polygons),
                "world_min": [round(min(v[i] for v in bb), 3) for i in range(3)],
                "world_max": [round(max(v[i] for v in bb), 3) for i in range(3)],
            })
    (out_dir / "data/m1_proxy_inventory.json").write_text(json.dumps({
        "schema": "starfire_m1_shared_proxy_inventory_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "blend_path": str(blend_out),
        "world_convention": "1:1 identity with Cam_L2 / Cam_L3 / Cam_E0_Work; meters, Z-up, water Z=0.0, jetty deck Z=1.500",
        "removed_conflicts": [
            "L2 FG Coarse Wooden Jetty Box (X=[-14.71,-8.89], Y=[102.0,108.5], Z=[2.944,3.344]m -> +1.44..1.84m floating)",
            "L2 FG Oversized Market Stall (X=[1.82,9.40], Y=[96.0,104.5], Z=[3.774,7.223]m)",
            "E0_Shore_Quay -95*d_w upstream slab colliding with Bridge Arch 3 (+4.40, 116.16)",
        ],
        "proxy_refinements": [
            "Bridge Pier 1 & Pier 2 bases grounded to Z=-0.50m (fixing +0.25..+0.88m waterline hover)",
            "Inner Peninsula Harbor (ID=11, formerly floating at Z=+2.29m above water when seen through Arch 2) & Beacon Watchtower (ID=10) bases grounded cleanly to Z=-0.60m",
            "4 sculptural bridge parapet braziers mounted flush atop exact front/back parapet coping flanking Arch 2",
            "Left bridge abutment rocky cliff bank added (M1_LeftBank_AbutmentCliff) & river-channel terrain depressed below Z=-2.4m through Arch 1/2/3",
            "Legacy monolithic ID=7 split into Bridge(7), Beacon(10), InnerHarbor(11), RightVillage(12)",
            "Calibrated E1/E2 jetty imported verbatim (Deck=23, Fascia=24, NearPiles=25, FarPiles=26, Props=27) + trimmed M1_Shore_Quay(21)",
        ],
        "objects": inv,
    }, indent=2, ensure_ascii=False) + "\n")

    if args.skip_candidates:
        print(json.dumps({
            "status": "OK",
            "elapsed_s": round(time.time() - t0, 2),
            "blend": str(blend_out),
            "camera_json": str(out_dir / "data/camera_m1_lookback.json"),
        }, indent=2, ensure_ascii=False))
        return

    # Configure fast Cycles CPU clay render for 6 candidate waterside greybox lookback cameras at f120!
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 8
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 1
    scene.cycles.glossy_bounces = 0
    scene.cycles.transmission_bounces = 0
    scene.render.resolution_x = 672
    scene.render.resolution_y = 378
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    exp1_ns["set_world_color"](scene, (0.58, 0.72, 0.85, 1.0), strength=0.72)

    scene.frame_set(120)
    bpy.context.view_layer.update()

    # 6 candidate waterside lookback cameras (evaluating distance, height, oblique angle, 35mm vs 28mm, reverse-SE)
    candidates = [
        ("Cand_A_LowOblique_35mm", (-32.5, 92.0, 6.2), (-4.5, 134.0, 8.2), 35.0, "低水侧斜回望 35mm（船+栈桥+三拱桥+神殿+烽火塔）"),
        ("Cand_B_CloseAction_35mm", (-28.5, 95.5, 5.6), (-6.5, 130.0, 6.8), 35.0, "近距动作优先 35mm（人物/木箱更大+主桥孔+神殿）"),
        ("Cand_C_MidRiver_35mm", (-31.5, 83.5, 7.6), (-1.5, 136.0, 9.6), 35.0, "中河全景 35mm（完整三拱+完整神殿+烽火塔）"),
        ("Cand_D_WestChannel_35mm", (-38.5, 102.5, 6.8), (-4.0, 128.0, 7.0), 35.0, "远西河道大斜角 35mm（与 L3 偏航差 >45°）"),
        ("Cand_E_CloseWide_28mm", (-26.8, 96.5, 5.2), (-5.5, 132.0, 7.8), 28.0, "焦距取舍对照 28mm（更广角近靠，验透视拉伸）"),
        ("Cand_F_ReverseNW_35mm", (-28.0, 126.0, 7.2), (-10.5, 111.0, 2.5), 35.0, "反例构图·船北回看东南 35mm（验是否丢太阳神殿）"),
    ]

    cand_dir = out_dir / "qa/greybox_candidates"
    cand_dir.mkdir(parents=True, exist_ok=True)
    cand_meta = []
    tiles = []

    for cid, loc, tgt, lens, desc in candidates:
        cobj = add_cam_look_at(cid, loc, tgt, lens, col_cams)
        scene.camera = cobj
        out_p = cand_dir / f"{cid}_f120.png"
        scene.render.filepath = str(out_p)
        bpy.ops.render.render(write_still=True)

        # Compute exact optical distance to berth (-14.59, 113.58, 2.35) & projected 1.74m worker height at 1344x756!
        m = cobj.matrix_world
        fwd = (m.to_3x3() @ Vector((0, 0, -1))).normalized()
        up = (m.to_3x3() @ Vector((0, 1, 0))).normalized()
        right = (m.to_3x3() @ Vector((1, 0, 0))).normalized()
        f_px = lens * IMG_W / SENSOR_W
        berth = Vector((-14.5927, 113.5821, 2.35))
        z_berth = float((berth - Vector(loc)).dot(fwd))
        worker_h_1344 = round(f_px * 1.74 / max(1.0, z_berth), 1)
        # Check visibility of Sun Temple dome (-5.3, 369.5, 50.3), Beacon (+54.6, 205.5, 16.5), Arch 2 (-10.7, 127.6, 9.8)
        def proj_chk(pt):
            v = Vector(pt) - Vector(loc)
            zc = float(v.dot(fwd))
            if zc <= 0.5:
                return None
            u = 671.5 + f_px * float(v.dot(right)) / zc
            vv = 377.5 - f_px * float(v.dot(up)) / zc
            return [round(u, 1), round(vv, 1), round(zc, 1), (0 <= u < IMG_W and 0 <= vv < IMG_H)]

        yaw_deg = round(math.degrees(cobj.rotation_euler.z), 2)
        pitch_down_deg = round(90.0 - math.degrees(cobj.rotation_euler.x), 2)
        rec = {
            "id": cid,
            "desc": desc,
            "cam_loc": list(loc),
            "target_loc": list(tgt),
            "lens_mm": lens,
            "yaw_deg": yaw_deg,
            "pitch_down_deg": pitch_down_deg,
            "delta_yaw_vs_l3_deg": round(yaw_deg - (-5.5), 2),
            "dist_to_berth_m": round(z_berth, 2),
            "worker_height_1344px": worker_h_1344,
            "proj_sun_temple_dome": proj_chk((-5.3, 369.5, 50.3)),
            "proj_beacon_tower": proj_chk((54.6, 205.5, 16.5)),
            "proj_arch2_crown": proj_chk((-10.67, 127.56, 9.80)),
            "proj_arch3_crown": proj_chk((4.40, 116.16, 7.77)),
            "proj_berth_worker": proj_chk((-14.59, 113.58, 2.35)),
            "image": str(out_p),
        }
        cand_meta.append(rec)
        tiles.append((Image.open(out_p).convert("RGB"), rec))

    # Build 2x3 Greybox Candidate Selection Board
    tw, th = 640, 360
    pad, hdr, cap = 12, 66, 52
    board = Image.new("RGB", (pad * 4 + tw * 3, hdr + (th + cap + pad) * 2 + pad), (14, 18, 16))
    dr = ImageDraw.Draw(board)
    f_t, f_s, f_m, f_xs = load_font(22), load_font(13), load_font(13), load_font(11)
    dr.text((pad, 10), "M1 第二步 · 6 组水侧回望灰模构图初筛（同 f120 离手瞬间 · 完整共享代理：校准栈桥 + 真船 + E5 工人 + 三拱桥 + 首都）", fill=(238, 198, 122), font=f_t)
    dr.text((pad, 39), "检验标准：1) 与 L3 视角有显著新空间视差而非裁切；2) 近中远（船/人/栈桥 -> 三拱桥 -> 太阳神殿/烽火塔）同框可辨；3) 35mm vs 28mm 焦距取舍", fill=(176, 194, 184), font=f_s)

    for idx, (im, rec) in enumerate(tiles):
        r, c = divmod(idx, 3)
        ox = pad + c * (tw + pad)
        oy = hdr + r * (th + cap + pad)
        board.paste(im.resize((tw, th), Image.Resampling.LANCZOS), (ox, oy))
        st_in = bool(rec["proj_sun_temple_dome"] and rec["proj_sun_temple_dome"][3])
        bc_in = bool(rec["proj_beacon_tower"] and rec["proj_beacon_tower"][3])
        col = (120, 235, 165) if (st_in and bc_in and rec["lens_mm"] == 35.0) else ((242, 200, 100) if st_in else (255, 110, 100))
        dr.rectangle([ox, oy, ox + tw - 1, oy + th - 1], outline=col, width=2)
        dr.rectangle([ox, oy + th, ox + tw - 1, oy + th + cap - 1], fill=(22, 28, 25), outline=(46, 58, 52))
        dr.text((ox + 8, oy + th + 6), f"{rec['id']} | yaw={rec['yaw_deg']}° (ΔL3={rec['delta_yaw_vs_l3_deg']}°) | pitch={rec['pitch_down_deg']}°", fill=col, font=f_m)
        dr.text(
            (ox + 8, oy + th + 27),
            f"{rec['desc']} | 工人≈{rec['worker_height_1344px']}px | 神殿={'见' if st_in else '无'} 烽火塔={'见' if bc_in else '无'}",
            fill=(218, 224, 218),
            font=f_xs,
        )
    board_path = out_dir / "qa/boards/m1_step2_greybox_candidates_6up.png"
    board_path.parent.mkdir(parents=True, exist_ok=True)
    board.save(board_path, optimize=True)
    (out_dir / "data/m1_greybox_candidates.json").write_text(json.dumps(cand_meta, indent=2, ensure_ascii=False) + "\n")

    # Also render shared-proxy clay from Cam_L2, Cam_L3, Cam_E0_Work at f120 for Step 1 visual alignment check!
    for cname, cobj in (("Cam_L2", cam_l2_obj), ("Cam_L3", cam_l3_obj), ("Cam_E0_Work", cam_e0_obj)):
        scene.camera = cobj
        scene.render.filepath = str(cand_dir / f"shared_proxy_{cname}.png")
        bpy.ops.render.render(write_still=True)

    print(json.dumps({
        "status": "OK",
        "elapsed_s": round(time.time() - t0, 2),
        "blend": str(blend_out),
        "board": str(board_path),
        "candidates": [
            {
                "id": r["id"],
                "yaw": r["yaw_deg"],
                "pitch": r["pitch_down_deg"],
                "worker_px": r["worker_height_1344px"],
                "sun_temple_in": bool(r["proj_sun_temple_dome"] and r["proj_sun_temple_dome"][3]),
                "beacon_in": bool(r["proj_beacon_tower"] and r["proj_beacon_tower"][3]),
            }
            for r in cand_meta
        ],
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
