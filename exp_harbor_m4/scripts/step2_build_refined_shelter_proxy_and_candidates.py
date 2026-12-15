#!/usr/bin/env python3
"""
exp_harbor_m4 / scripts / step2_build_refined_shelter_proxy_and_candidates.py
Runs under Blender 4.0.2:
  env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    /usr/bin/blender --background --python-exit-code 1 \
    --python exp_harbor_m4/scripts/step2_build_refined_shelter_proxy_and_candidates.py -- \
    --m1-dir /home/antigravity/starfire_harbor_m1/exp_harbor_m1 \
    --out-dir /home/antigravity/starfire_harbor_m4/exp_harbor_m4

Part 1C / Step 2:
  1. Loads locked scene_m1_shared_proxy.blend (ZERO movement of bridge, jetty, piles, ship berth, or
     the 4 shelter post centers / roof eaves plane!).
  2. Adds ONLY local close-up interior timber/stone proxy detail for the right-shore shelter & props
     (M4_Shelter_Posts + 8 diagonal knee braces, M4_Shelter_Roof_Timber with 2 eave beams + 5 rafters
     + 12 rough-hewn slats, M4_Shelter_Amphorae with flared necks & twin handles, M4_Shore_Lantern_And_Props
     with diagonal brace & framed lantern, M4_Quay_Coping_Edge stone rim) while hiding raw low-poly
     E0_Occluder_Props (kept intact in scene for exact comparison!).
  3. Saves editable scene/scene_m4_shelter_proxy.blend & logs exact added vertex/face counts.
  4. Renders TWO cheap candidate eye-height (~1.60 m above local quay Z=1.465 -> Z_cam=3.065 m)
     white-model thumbnails (672x378, 8 spp Cycles CPU, no denoising):
       - CandA_35mm: exact 35 mm (36x20.25 mm sensor, HFOV=54.4 deg) standing near shelter front-center
         threshold looking under overhanging eaves past Front-Left Post & lantern toward jetty, 6 piles & bridge!
       - CandB_28mm: 28 mm wide-normal (36x20.25 mm sensor, HFOV=65.5 deg) standing deeper inside the
         shelter looking past both shelter roof rafters, amphorae, Front-Left & Front-Right posts toward
         jetty, 6 piles, Pier 1, Arch 2 & Pier 2!
  5. Writes data/m4_step2_candidates_meta.json with exact FOV, landmark visibility counts, and proxy delta.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import mathutils
from bpy_extras.object_utils import world_to_camera_view


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    ap = argparse.ArgumentParser()
    ap.add_argument("--m1-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    return ap.parse_args(argv)


def make_mat(name, rgba, rough=0.82):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Roughness"].default_value = rough
    return m


def add_box_bm(bm, center, size, mat_rot=None):
    sx, sy, sz = size
    verts_l = [
        mathutils.Vector((-sx/2, -sy/2, -sz/2)),
        mathutils.Vector(( sx/2, -sy/2, -sz/2)),
        mathutils.Vector(( sx/2,  sy/2, -sz/2)),
        mathutils.Vector((-sx/2,  sy/2, -sz/2)),
        mathutils.Vector((-sx/2, -sy/2,  sz/2)),
        mathutils.Vector(( sx/2, -sy/2,  sz/2)),
        mathutils.Vector(( sx/2,  sy/2,  sz/2)),
        mathutils.Vector((-sx/2,  sy/2,  sz/2)),
    ]
    c = mathutils.Vector(center)
    R = mat_rot if mat_rot is not None else mathutils.Matrix.Identity(3)
    bv = [bm.verts.new(c + (R @ v)) for v in verts_l]
    faces = [
        (0, 3, 2, 1), (4, 5, 6, 7),
        (0, 1, 5, 4), (2, 3, 7, 6),
        (1, 2, 6, 5), (3, 0, 4, 7),
    ]
    for f in faces:
        bm.faces.new([bv[i] for i in f])


def add_beam_between(bm, p0, p1, w, h, up_hint=mathutils.Vector((0, 0, 1))):
    v0, v1 = mathutils.Vector(p0), mathutils.Vector(p1)
    d = v1 - v0
    L = d.length
    if L < 1e-5:
        return
    ax = d.normalized()
    side = up_hint.cross(ax)
    if side.length < 1e-4:
        side = mathutils.Vector((1, 0, 0)).cross(ax)
    side.normalize()
    up = ax.cross(side).normalized()
    R = mathutils.Matrix((ax, side, up)).transposed()
    add_box_bm(bm, (v0 + v1) * 0.5, (L, w, h), R)


def add_lathe_bm(bm, center_xy, profile_rz, segs=18):
    cx, cy = center_xy
    rings = []
    for r, z in profile_rz:
        ring = []
        for s in range(segs):
            ang = 2.0 * math.pi * s / segs
            ring.append(bm.verts.new((cx + r * math.cos(ang), cy + r * math.sin(ang), z)))
        rings.append(ring)
    for k in range(len(rings) - 1):
        r0, r1 = rings[k], rings[k + 1]
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new([r0[s], r0[sn], r1[sn], r1[s]])
    # cap bottom and top
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])


def create_mesh_obj(name, bm, col, pass_index, mat):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    obj.pass_index = pass_index
    obj.data.materials.append(mat)
    col.objects.link(obj)
    return obj


def build_refined_shelter_detail(scene):
    """Builds close-up architectural detail for the existing right-shore shelter at 100% locked coordinates."""
    col = bpy.data.collections.new("M4_Shelter_Local_Detail")
    scene.collection.children.link(col)

    # Exact calibrated harbor basis from build_e0_scene.py (ZERO displacement!)
    start_w = mathutils.Vector((-8.4459, 107.7227, 1.500))
    d_w = mathutils.Vector((-0.829712, -0.558192, 0.0)).normalized()  # along shore toward jetty (SW)
    n_w = mathutils.Vector((-0.558192,  0.829712, 0.0)).normalized()  # into river (NW)
    up_w = mathutils.Vector((0.0, 0.0, 1.0))
    R_shore = mathutils.Matrix((d_w, n_w, up_w)).transposed()

    st_ctr = mathutils.Vector((-3.5098, 107.9099, 0.0))
    # Exact 4 locked post centers from E0_Occluder_Props:
    p_fl = mathutils.Vector((-5.1602, 107.9445, 0.0))  # river-side, jetty-side (high Z=3.815)
    p_fr = mathutils.Vector((-2.9200, 109.4516, 0.0))  # river-side, bridge-side (high Z=3.815)
    p_bl = mathutils.Vector((-4.0996, 106.3681, 0.0))  # land-side, jetty-side (low Z=3.515)
    p_br = mathutils.Vector((-1.8594, 107.8752, 0.0))  # land-side, bridge-side (low Z=3.515)
    z_floor = 1.465
    z_base = 1.415
    z_hi = 3.74   # beam soffit at front posts (matches slab Z=3.785..3.865)
    z_lo = 3.44   # beam soffit at back posts (matches slab Z=3.445..3.525)

    mat_wood_dark = make_mat("M4_Clay_ShelterTimber", (0.48, 0.38, 0.28, 1.0), 0.88)
    mat_roof_plank = make_mat("M4_Clay_RoofSlats", (0.58, 0.47, 0.34, 1.0), 0.90)
    mat_clay_jar = make_mat("M4_Clay_Terracotta", (0.68, 0.36, 0.22, 1.0), 0.72)
    mat_stone = make_mat("M4_Clay_QuayStone", (0.76, 0.69, 0.56, 1.0), 0.86)

    # 1. M4_Shelter_Posts (pass_index=31): 4 chamfered timber posts + base plinths + 8 diagonal knee braces
    bm_posts = bmesh.new()
    posts_spec = [
        (p_fl, z_hi, d_w, n_w, -1, -1),   # braces go toward -d_w (FR) and -n_w (BL)
        (p_fr, z_hi, d_w, n_w, +1, -1),   # braces go toward +d_w (FL) and -n_w (BR)
        (p_bl, z_lo, d_w, n_w, -1, +1),   # braces go toward -d_w (BR) and +n_w (FL)
        (p_br, z_lo, d_w, n_w, +1, +1),   # braces go toward +d_w (BL) and +n_w (FR)
    ]
    for pxy, ztop, dw, nw, s_d, s_n in posts_spec:
        # Timber post shaft (0.145 x 0.145 m)
        add_box_bm(bm_posts, (pxy.x, pxy.y, (z_base + ztop) * 0.5), (0.145, 0.145, ztop - z_base), R_shore)
        # Base stone/timber collar plinth
        add_box_bm(bm_posts, (pxy.x, pxy.y, z_floor + 0.05), (0.21, 0.21, 0.12), R_shore)
        # Two 45-deg diagonal knee braces per post (clearly visible in plate.png & m1_plate.png!)
        p_attach_low = mathutils.Vector((pxy.x, pxy.y, ztop - 0.52))
        # Brace along shore eave beam
        p_attach_d = mathutils.Vector((pxy.x, pxy.y, ztop - 0.04)) + (s_d * 0.50) * dw
        add_beam_between(bm_posts, p_attach_low, p_attach_d, 0.08, 0.09)
        # Brace along roof slope toward opposite post
        z_slope_end = ztop + (0.08 if s_n > 0 else -0.08) - 0.04
        p_attach_n = mathutils.Vector((pxy.x, pxy.y, z_slope_end)) + (s_n * 0.48) * nw
        add_beam_between(bm_posts, p_attach_low, p_attach_n, 0.08, 0.09)
    obj_posts = create_mesh_obj("M4_Shelter_Posts", bm_posts, col, 31, mat_wood_dark)

    # 2. M4_Shelter_Roof_Timber (pass_index=32): 2 eave beams + 5 sloped rafters + 12 rough-hewn roof planks
    bm_roof = bmesh.new()
    # Front (high) & Back (low) longitudinal eave beams extending 0.24 m past post centers (matches 3.10 m roof width!)
    add_beam_between(bm_roof, p_fl + 0.24 * d_w + up_w * (z_hi - 0.01), p_fr - 0.24 * d_w + up_w * (z_hi - 0.01), 0.13, 0.14)
    add_beam_between(bm_roof, p_bl + 0.24 * d_w + up_w * (z_lo - 0.01), p_br - 0.24 * d_w + up_w * (z_lo - 0.01), 0.13, 0.14)
    # 5 sloped cross-rafters spanning from back overhang (-1.15 n_w) to front overhang (+1.15 n_w)
    for t_u in [-1.35, -0.68, 0.0, 0.68, 1.35]:
        base_u = st_ctr + t_u * d_w
        r_back = base_u - 1.15 * n_w + up_w * (z_lo + 0.015)
        r_front = base_u + 1.15 * n_w + up_w * (z_hi + 0.035)
        add_beam_between(bm_roof, r_back, r_front, 0.095, 0.115)
    # 12 individual rough-hewn roof slats laid longitudinally across the 5 rafters (exact outer envelope 3.10 x 2.30 m!)
    n_slats = 12
    for k in range(n_slats):
        frac = (k + 0.5) / n_slats  # 0=back low edge -> 1=front high edge
        v_pos = -1.14 + frac * 2.28
        z_slat = (z_lo + 0.085) + frac * ((z_hi + 0.105) - (z_lo + 0.085))
        jitter = 0.008 * math.sin(k * 2.3)
        p_a = st_ctr + 1.56 * d_w + v_pos * n_w + up_w * (z_slat + jitter)
        p_b = st_ctr - 1.56 * d_w + v_pos * n_w + up_w * (z_slat - jitter * 0.5)
        add_beam_between(bm_roof, p_a, p_b, 0.185, 0.042)
    obj_roof = create_mesh_obj("M4_Shelter_Roof_Timber", bm_roof, col, 32, mat_roof_plank)

    # 3. M4_Shelter_Amphorae (pass_index=33): 2 smooth-lathed terracotta amphorae at exact locked centers
    bm_amp = bmesh.new()
    amp_profile = [
        (0.11, 1.465), (0.17, 1.58), (0.23, 1.76), (0.24, 1.92),
        (0.20, 2.04), (0.11, 2.13), (0.095, 2.20), (0.125, 2.245), (0.095, 2.245),
    ]
    for ax, ay, yaw_off in [(-3.5362, 107.5908, 0.3), (-3.0120, 108.2448, -0.5)]:
        add_lathe_bm(bm_amp, (ax, ay), amp_profile, segs=18)
        # Twin simple arched handles on neck
        for sgn in [-1.0, 1.0]:
            hx_dir = mathutils.Vector((math.cos(yaw_off) * sgn, math.sin(yaw_off) * sgn, 0.0))
            p_sh = mathutils.Vector((ax, ay, 2.04)) + 0.18 * hx_dir
            p_mid = mathutils.Vector((ax, ay, 2.14)) + 0.17 * hx_dir
            p_nk = mathutils.Vector((ax, ay, 2.19)) + 0.10 * hx_dir
            add_beam_between(bm_amp, p_sh, p_mid, 0.032, 0.032)
            add_beam_between(bm_amp, p_mid, p_nk, 0.032, 0.032)
    obj_amp = create_mesh_obj("M4_Shelter_Amphorae", bm_amp, col, 33, mat_clay_jar)

    # 4. M4_Shore_Lantern_And_Props (pass_index=27): Lantern post + brace + framed lantern + barrel + stone bollard
    bm_pr = bmesh.new()
    lamp_xy = mathutils.Vector((-7.5148, 105.8885, 0.0))
    # Lantern post shaft + cross arm + diagonal timber brace
    add_box_bm(bm_pr, (lamp_xy.x, lamp_xy.y, 2.80), (0.14, 0.14, 2.70), R_shore)
    arm_p0 = lamp_xy - 0.12 * n_w + up_w * 3.98
    arm_p1 = lamp_xy + 0.62 * n_w + up_w * 3.98
    add_beam_between(bm_pr, arm_p0, arm_p1, 0.08, 0.08)
    add_beam_between(bm_pr, lamp_xy + up_w * 3.55, lamp_xy + 0.42 * n_w + up_w * 3.95, 0.065, 0.065)
    # Hanging lantern frame + top cap at (-7.805, 106.320, 3.74)
    l_ctr = mathutils.Vector((-7.8050, 106.3199, 3.740))
    add_box_bm(bm_pr, l_ctr, (0.19, 0.19, 0.26), R_shore)
    add_box_bm(bm_pr, l_ctr + up_w * 0.15, (0.24, 0.24, 0.05), R_shore)
    # Small banded wooden barrel beside lantern post (-7.246, 105.923)
    barrel_prof = [(0.17, 1.465), (0.21, 1.75), (0.20, 2.02), (0.18, 2.085)]
    add_lathe_bm(bm_pr, (-7.2459, 105.9227), barrel_prof, segs=16)
    # Stone mooring bollard near jetty ramp (-10.146, 105.223)
    boll_prof = [(0.21, 1.465), (0.19, 1.96), (0.22, 2.02), (0.20, 2.085)]
    add_lathe_bm(bm_pr, (-10.1459, 105.2227), boll_prof, segs=16)
    obj_pr = create_mesh_obj("M4_Shore_Lantern_And_Props", bm_pr, col, 27, mat_wood_dark)

    # 5. M4_Quay_Coping_Edge (pass_index=21): Row of dressed stone coping blocks flush on quay rim (Z=1.42m, NOT +1.50!)
    bm_cop = bmesh.new()
    start_xy = mathutils.Vector((start_w.x, start_w.y, 0.0))
    for i in range(18):
        s_along = -6.0 + i * 0.85  # covers past shelter through lantern & jetty ramp!
        blk_c = start_xy + s_along * d_w - 0.18 * n_w + up_w * 1.42
        add_box_bm(bm_cop, blk_c, (0.81, 0.44, 0.13), R_shore)
    obj_cop = create_mesh_obj("M4_Quay_Coping_Edge", bm_cop, col, 21, mat_stone)

    # Hide legacy low-poly E0_Occluder_Props (keep untouched inside scene for audit!)
    old_pr = bpy.data.objects.get("E0_Occluder_Props")
    if old_pr:
        old_pr.hide_render = True
        old_pr.hide_viewport = True

    added_objs = [obj_posts, obj_roof, obj_amp, obj_pr, obj_cop]
    added_stats = {
        o.name: {"pass_index": o.pass_index, "verts": len(o.data.vertices), "faces": len(o.data.polygons)}
        for o in added_objs
    }
    return col, added_stats


def make_camera(scene, name, loc, target, lens_mm, sensor_w=36.0):
    cam_data = bpy.data.cameras.new(name)
    cam_data.lens = lens_mm
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.sensor_width = sensor_w
    cam_data.clip_start = 0.10
    cam_data.clip_end = 1000.0
    cam_obj = bpy.data.objects.new(name, cam_data)
    scene.collection.objects.link(cam_obj)
    cam_obj.location = mathutils.Vector(loc)
    direction = mathutils.Vector(target) - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return cam_obj


def main():
    args = parse_args()
    m1_dir = args.m1_dir.resolve()
    out_dir = args.out_dir.resolve()
    (out_dir / "scene").mkdir(parents=True, exist_ok=True)
    (out_dir / "data").mkdir(parents=True, exist_ok=True)
    (out_dir / "qa/boards").mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=str(m1_dir / "scene/scene_m1_shared_proxy.blend"))
    scene = bpy.context.scene

    # Hide actors for clean static shelter evaluation
    for o in bpy.data.objects:
        if o.type == "MESH" and (o.name.startswith("E5_") or o.name in {"E0_Hero_Ship", "E0_Ship_Bilge_Floor", "E0_Wooden_Crate"}):
            o.hide_viewport = True
            o.hide_render = True

    _, added_stats = build_refined_shelter_detail(scene)

    # Set clean warm late-afternoon sky dome so white-model renders have soft bounce under shelter eaves
    if scene.world is None:
        scene.world = bpy.data.worlds.new("M4_SkyWorld")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.72, 0.80, 0.90, 1.0)
        bg.inputs[1].default_value = 0.65

    # Configure fast, clean Cycles CPU clay rendering (no OpenImageDenoiser!)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.cycles.samples = 8
    scene.cycles.max_bounces = 3
    scene.cycles.diffuse_bounces = 2
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "Standard"

    # Build TWO cheap candidate low-camera views inside/under the right-shore shelter
    # Exact eye height = 1.60 m above local quay floor Z=1.465 m -> Z_cam = 3.065 m!
    # Both stand inside the back-right shelter bay under the sloping wooden rafters (Z=3.48..3.84 m)
    # looking nearly level out across the quay, wooden jetty, 6 piles, and 3-arch bridge!
    cand_specs = [
        {
            "name": "Cam_M4_CandA_35mm",
            "label": "候选 A · 35mm 起步焦段（棚内右后位 · 眼高 1.60m · 传感器 36×20.25mm）",
            "loc": [-2.12, 108.05, 3.065],
            "target": [-11.50, 113.00, 2.55],
            "lens_mm": 35.0,
            "sensor_width_mm": 36.0,
        },
        {
            "name": "Cam_M4_CandB_28mm",
            "label": "候选 B · 28mm 宽标准焦段（棚内右后位双柱框景 · 眼高 1.60m · 传感器 36×20.25mm）",
            "loc": [-2.08, 108.02, 3.065],
            "target": [-11.40, 113.10, 2.60],
            "lens_mm": 28.0,
            "sensor_width_mm": 36.0,
        },
    ]

    # Reference landmarks to check recognizability (>= 3 old landmarks!)
    key_landmarks = {
        "S01_PFL_Post": [-5.160, 107.945, 2.600],
        "S02_PFR_Post": [-2.920, 109.452, 2.600],
        "S05_Eave_FL": [-5.438, 108.000, 3.840],
        "A01_Pile0_Top": [-15.800, 112.634, 2.076],
        "A02_Pile0_Water": [-15.800, 112.634, 0.000],
        "A03_Jetty_NW": [-16.142, 112.973, 1.500],
        "A04_Jetty_NE": [-13.688, 114.625, 1.500],
        "A05_Pile2_Water": [-12.416, 109.102, 0.000],
        "H05_Quay_Coping": [-6.786, 108.839, 1.465],
        "A07_Arch1_Crown": [-24.630, 135.140, 8.350],
        "A08_Arch2_Crown": [-10.670, 127.560, 9.800],
        "Pier1_Water_Foot": [-20.500, 134.000, 0.000],
    }

    W_T, H_T = 672, 378
    scene.render.resolution_x = W_T
    scene.render.resolution_y = H_T
    scene.render.resolution_percentage = 100

    cand_results = []
    for sp in cand_specs:
        cam = make_camera(scene, sp["name"], sp["loc"], sp["target"], sp["lens_mm"], sp["sensor_width_mm"])
        bpy.context.view_layer.update()
        scene.camera = cam
        out_png = out_dir / f"layers/m4_candidates/{sp['name']}.png"
        out_png.parent.mkdir(parents=True, exist_ok=True)
        scene.render.filepath = str(out_png)
        bpy.ops.render.render(write_still=True)

        hfov_deg = math.degrees(2.0 * math.atan((sp["sensor_width_mm"] * 0.5) / sp["lens_mm"]))
        vfov_deg = math.degrees(2.0 * math.atan((sp["sensor_width_mm"] * (9.0 / 16.0) * 0.5) / sp["lens_mm"]))
        vis_lms = {}
        in_count = 0
        for lname, lxyz in key_landmarks.items():
            co = world_to_camera_view(scene, cam, mathutils.Vector(lxyz))
            in_fr = bool(0.0 <= co.x <= 1.0 and 0.0 <= co.y <= 1.0 and co.z > 0.0)
            if in_fr:
                in_count += 1
            vis_lms[lname] = {
                "u_1344": round(co.x * 1344.0, 1),
                "v_756": round((1.0 - co.y) * 756.0, 1),
                "z_m": round(co.z, 2),
                "in_frame": in_fr,
            }
        cand_results.append({
            **sp,
            "eye_height_above_local_quay_m": round(sp["loc"][2] - 1.465, 3),
            "sensor_height_mm_16x9": round(sp["sensor_width_mm"] * 9.0 / 16.0, 3),
            "hfov_deg": round(hfov_deg, 2),
            "vfov_deg": round(vfov_deg, 2),
            "rotation_euler_rad": [round(a, 5) for a in cam.rotation_euler],
            "matrix_world": [[round(v, 6) for v in row] for row in cam.matrix_world],
            "landmarks_in_frame_count": in_count,
            "landmarks": vis_lms,
            "thumb_path": str(out_png),
        })

    # Save editable scene_m4_shelter_proxy.blend (restoring 1344x756 default res!)
    scene.render.resolution_x = 1344
    scene.render.resolution_y = 756
    bpy.ops.wm.save_as_mainfile(filepath=str(out_dir / "scene/scene_m4_shelter_proxy.blend"))

    meta = {
        "schema": "starfire_m4_step2_candidates_v1",
        "added_local_proxy_stats": added_stats,
        "added_total_verts": sum(v["verts"] for v in added_stats.values()),
        "added_total_faces": sum(v["faces"] for v in added_stats.values()),
        "legacy_replaced_E0_Occluder_Props": {"verts": 336, "faces": 200},
        "candidates": cand_results,
    }
    (out_dir / "data/m4_step2_candidates_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    print("STEP 2 CANDIDATES COMPLETE!")
    print(f"Added local shelter proxy: +{meta['added_total_verts']} verts, +{meta['added_total_faces']} faces")
    for c in cand_results:
        print(f"  {c['name']}: lens={c['lens_mm']}mm HFOV={c['hfov_deg']}° eyeH={c['eye_height_above_local_quay_m']}m in_frame_landmarks={c['landmarks_in_frame_count']}/{len(key_landmarks)}")


if __name__ == "__main__":
    main()
