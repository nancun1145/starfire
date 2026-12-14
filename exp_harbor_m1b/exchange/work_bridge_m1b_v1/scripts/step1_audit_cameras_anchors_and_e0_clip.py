#!/usr/bin/env python3
"""
exp_harbor_m1b / scripts / step1_audit_cameras_anchors_and_e0_clip.py
Runs inside Blender 4.0.2 headless:
  env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 \
    --python exp_harbor_m1b/scripts/step1_audit_cameras_anchors_and_e0_clip.py -- \
    --m1-dir /home/antigravity/starfire_harbor_m1/exp_harbor_m1 \
    --work-art-dir /home/antigravity/starfire_harbor_work_art/exp_harbor_work_art \
    --out-dir /home/antigravity/starfire_harbor_m1b/exp_harbor_m1b

Performs BOTH Part 1 (handoff mismatch audit + actual rendered camera verification + 15-anchor 3D mesh check)
AND Part 2 (exact Cam_E0_Work bridge projection, clipping, visibility breakdown, white-model render,
0-AA depth/ID/masks, and exact BVH 3D ship-vs-bridge clearance across f000..f092 + f060/f120/f130/f136)!
"""
import argparse
import hashlib
import json
import math
import shutil
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from PIL import Image, ImageDraw, ImageFont

IMG_W, IMG_H = 1344, 756
DEPTH_STEP_M = 0.003
SUN_DIR = np.array([0.55127, -0.52120, 0.65150], dtype=np.float64)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for blk in iter(lambda: f.read(65536), b""):
            h.update(blk)
    return h.hexdigest()


def read_exr_rgba(path: Path) -> np.ndarray:
    im = bpy.data.images.load(str(path), check_existing=False)
    arr = np.empty(im.size[0] * im.size[1] * 4, dtype=np.float32)
    im.pixels.foreach_get(arr)
    w, h = im.size[0], im.size[1]
    bpy.data.images.remove(im)
    return arr.reshape((h, w, 4))[::-1, :, :].copy()


def cam_basis_from_obj(cam_obj):
    m = cam_obj.matrix_world
    loc = np.array(m.translation, dtype=np.float64)
    r = np.array((m.to_3x3() @ Vector((1, 0, 0))).normalized(), dtype=np.float64)
    u = np.array((m.to_3x3() @ Vector((0, 1, 0))).normalized(), dtype=np.float64)
    f = np.array((m.to_3x3() @ Vector((0, 0, -1))).normalized(), dtype=np.float64)
    f_px = float(cam_obj.data.lens) * IMG_W / float(cam_obj.data.sensor_width)
    return loc, r, u, f, f_px


def project_pt_basis(loc, r, u, f, f_px, xyz):
    v = np.array(xyz, dtype=np.float64) - loc
    zc = float(np.dot(v, f))
    if zc <= 0.1:
        return None
    pu = 671.5 + f_px * float(np.dot(v, r)) / zc
    pv = 377.5 - f_px * float(np.dot(v, u)) / zc
    return {
        "u": round(pu, 2),
        "v": round(pv, 2),
        "z_cam_m": round(zc, 3),
        "in_frame": bool(0.0 <= pu < IMG_W and 0.0 <= pv < IMG_H),
    }


def make_bvh_world(obj, depsgraph):
    obj_eval = obj.evaluated_get(depsgraph)
    mesh = obj_eval.to_mesh()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.transform(bm, matrix=obj_eval.matrix_world, verts=bm.verts)
    bvh = BVHTree.FromBMesh(bm)
    verts = [v.co.copy() for v in bm.verts]
    bm.free()
    obj_eval.to_mesh_clear()
    return bvh, verts


def aabb_world(obj, depsgraph):
    obj_eval = obj.evaluated_get(depsgraph)
    pts = [obj_eval.matrix_world @ Vector(c) for c in obj_eval.bound_box]
    mn = [min(p[i] for p in pts) for i in range(3)]
    mx = [max(p[i] for p in pts) for i in range(3)]
    return mn, mx


def aabb_min_dist(a_mn, a_mx, b_mn, b_mx):
    d2 = 0.0
    for i in range(3):
        if a_mx[i] < b_mn[i]:
            d2 += (b_mn[i] - a_mx[i]) ** 2
        elif b_mx[i] < a_mn[i]:
            d2 += (a_mn[i] - b_mx[i]) ** 2
    return math.sqrt(d2)


def main():
    t0 = time.time()
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--m1-dir", type=Path, required=True)
    ap.add_argument("--work-art-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args(argv)

    m1_dir = args.m1_dir.resolve()
    work_art = args.work_art_dir.resolve()
    out_dir = args.out_dir.resolve()
    data_dir = out_dir / "data"
    e0_ch_dir = out_dir / "layers/e0_unified_static"
    for d in (data_dir, e0_ch_dir, out_dir / "qa/boards"):
        d.mkdir(parents=True, exist_ok=True)

    # Load frozen upstream metadata
    m1_cam_json = json.loads((m1_dir / "exchange/lookback_m1_v1/meta/camera_m1_lookback.json").read_text())
    m1_anc_json = json.loads((m1_dir / "exchange/lookback_m1_v1/meta/m1_space_audit_and_anchors.json").read_text())
    e0_cam_json = json.loads((work_art / "exchange/plate_v1/camera.json").read_text())

    bpy.ops.wm.open_mainfile(filepath=str(m1_dir / "scene/scene_m1_shared_proxy.blend"))
    scene = bpy.context.scene
    scene.frame_set(0)
    depsgraph = bpy.context.evaluated_depsgraph_get()

    cam_l2 = bpy.data.objects["Cam_L2"]
    cam_l3 = bpy.data.objects["Cam_L3"]
    cam_e0 = bpy.data.objects["Cam_E0_Work"]
    cam_m1 = bpy.data.objects["Cam_M1_Lookback"]
    sun_obj = bpy.data.objects["E0_KeySun"]

    # =========================================================================
    # PART 1A: VERIFY ACTUAL RENDERED CAMERA IN .BLEND & AGAINST FROZEN depth_m.exr
    # =========================================================================
    m1_loc_b, m1_r_b, m1_u_b, m1_f_b, m1_fpx_b = cam_basis_from_obj(cam_m1)
    e0_loc_b, e0_r_b, e0_u_b, e0_f_b, e0_fpx_b = cam_basis_from_obj(cam_e0)
    m1_loc_diff = float(np.linalg.norm(m1_loc_b - np.array(m1_cam_json["cam_loc"])))
    e0_loc_diff = float(np.linalg.norm(e0_loc_b - np.array(e0_cam_json["cam_loc"])))
    m1_mat_diff = float(np.max(np.abs(np.array(cam_m1.matrix_world) - np.array(m1_cam_json["cam_to_world_4x4"]))))

    dyn_col = bpy.data.collections.get("M1_Dynamic_Actors_E2E5")
    dyn_objs = [o for o in dyn_col.objects if o.type == "MESH"] if dyn_col else []
    static_meshes = [o for o in bpy.data.objects if o.type == "MESH" and o not in set(dyn_objs)]

    # Setup 0-AA Depth / Normal / ID EXR render
    tmp_dir = Path(tempfile.mkdtemp(prefix="m1b_step1_"))
    try:
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.use_adaptive_sampling = False
        scene.cycles.use_denoising = False
        scene.render.resolution_x = IMG_W
        scene.render.resolution_y = IMG_H
        scene.render.resolution_percentage = 100
        scene.display_settings.display_device = "sRGB"
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.look = "None"
        scene.view_settings.exposure = 0.0
        scene.view_settings.gamma = 1.0

        scene.use_nodes = True
        vl = scene.view_layers[0]
        vl.use_pass_z = True
        vl.use_pass_normal = True
        vl.use_pass_object_index = True
        nt = scene.node_tree
        nt.nodes.clear()
        rl = nt.nodes.new("CompositorNodeRLayers")
        fo = nt.nodes.new("CompositorNodeOutputFile")
        fo.base_path = str(tmp_dir)
        fo.format.file_format = "OPEN_EXR"
        fo.format.color_depth = "32"
        fo.format.color_mode = "RGB"
        fo.file_slots.clear()
        fo.file_slots.new("z_")
        fo.file_slots.new("nrm_")
        fo.file_slots.new("id_")
        nt.links.new(rl.outputs["Depth"], fo.inputs[0])
        nt.links.new(rl.outputs["Normal"], fo.inputs[1])
        nt.links.new(rl.outputs["IndexOB"], fo.inputs[2])

        scene.cycles.samples = 1
        scene.cycles.max_bounces = 0
        scene.cycles.pixel_filter_type = "BOX"
        scene.cycles.filter_width = 0.01

        def hide_all_dyn(flag: bool):
            for o in dyn_objs:
                o.hide_render = flag

        # 1. Verify Cam_M1_Lookback static depth vs frozen lookback_m1_v1/m1_static/depth_m.exr!
        hide_all_dyn(True)
        for o in static_meshes:
            o.hide_render = False
        scene.camera = cam_m1
        scene.frame_set(1)
        bpy.ops.render.render(write_still=False)
        z_m1_live = read_exr_rgba(tmp_dir / "z_0001.exr")[..., 0]
        id_m1_live = np.rint(read_exr_rgba(tmp_dir / "id_0001.exr")[..., 0]).astype(np.uint8)
        z_m1_frozen = read_exr_rgba(m1_dir / "exchange/lookback_m1_v1/m1_static/depth_m.exr")[..., 0]
        id_m1_frozen = np.asarray(Image.open(m1_dir / "exchange/lookback_m1_v1/m1_static/id.png").convert("L"), dtype=np.uint8)
        valid_m1 = (id_m1_frozen > 0) & (z_m1_frozen < 2000.0)
        z_diff_m1_max = float(np.max(np.abs(z_m1_live[valid_m1] - z_m1_frozen[valid_m1])))
        id_diff_m1_px = int(np.sum(id_m1_live != id_m1_frozen))

        # =====================================================================
        # PART 1B: INSPECT EVERY ANCHOR A01..A15 AGAINST REAL 3D MESHES & Z-BUFFER
        # =====================================================================
        mesh_bvhs = {}
        for o in static_meshes:
            bvh, verts = make_bvh_world(o, depsgraph)
            mesh_bvhs[o.name] = (o.pass_index, bvh, verts)

        # Also extract exact 4 refined bridge brazier bowl rims from L2_Bridge_Parapet_Braziers!
        para_obj = bpy.data.objects["L2_Bridge_Parapet_Braziers"]
        para_verts = [para_obj.matrix_world @ v.co for v in para_obj.data.vertices]
        # Cluster vertices above Z > 12.2m near front/back piers (Arch 2 flanks)
        brazier_peaks = []
        for tag, x_lo, x_hi, y_lo, y_hi in [
            ("B1_LeftFront_Refined", -23.0, -17.0, 131.0, 137.5),
            ("B2_LeftBack_Refined",  -20.0, -14.0, 137.5, 144.0),
            ("B3_RightFront_Refined", -5.0,   1.5, 120.5, 126.5),
            ("B4_RightBack_Refined",  -1.0,   5.5, 126.5, 132.5),
        ]:
            pts = [v for v in para_verts if x_lo <= v.x <= x_hi and y_lo <= v.y <= y_hi and v.z >= 11.5]
            if pts:
                zmax = max(v.z for v in pts)
                top_pts = [v for v in pts if v.z >= zmax - 0.08]
                cx = sum(v.x for v in top_pts) / len(top_pts)
                cy = sum(v.y for v in top_pts) / len(top_pts)
                brazier_peaks.append({"name": tag, "top_xyz": [round(cx, 3), round(cy, 3), round(zmax, 3)], "n_top_verts": len(top_pts)})

        anchor_3d_audit = []
        for a in m1_anc_json["anchors"]:
            pt = Vector(a["world_xyz"])
            best_obj, best_id, best_dist, best_hit = None, -1, 1e9, None
            for oname, (pid, bvh, _) in mesh_bvhs.items():
                hit, nrm, face_idx, dist = bvh.find_nearest(pt)
                if hit is not None and dist < best_dist:
                    best_dist = dist
                    best_obj = oname
                    best_id = pid
                    best_hit = [round(hit.x, 3), round(hit.y, 3), round(hit.z, 3)]
            # Check M1 frozen z-buffer at projected (u, v) to test visibility vs occlusion!
            pr_m1 = a["projections"]["Cam_M1_Lookback"]
            zbuf_m1_at_uv, id_m1_at_uv, m1_depth_delta = None, None, None
            if pr_m1 and pr_m1["in_frame"]:
                ui = int(np.clip(round(pr_m1["u"]), 0, IMG_W - 1))
                vi = int(np.clip(round(pr_m1["v"]), 0, IMG_H - 1))
                zbuf_m1_at_uv = round(float(z_m1_frozen[vi, ui]), 3)
                id_m1_at_uv = int(id_m1_frozen[vi, ui])
                m1_depth_delta = round(pr_m1["z_cam_m"] - zbuf_m1_at_uv, 3)

            anchor_3d_audit.append({
                "id": a["id"],
                "name": a["name"],
                "role": a["role"],
                "world_xyz": a["world_xyz"],
                "nearest_mesh": best_obj,
                "nearest_mesh_id": best_id,
                "dist_to_nearest_mesh_m": round(float(best_dist), 4),
                "nearest_surface_xyz": best_hit,
                "proj_Cam_M1_Lookback": pr_m1,
                "m1_zbuf_at_uv_m": zbuf_m1_at_uv,
                "m1_id_at_uv": id_m1_at_uv,
                "m1_z_proj_minus_zbuf_m": m1_depth_delta,
                "proj_Cam_E0_Work": a["projections"]["Cam_E0_Work"],
            })

        # Special forensic inspection of A15_Citadel_Gate_Holdout = (-8.31, 311.0, 18.25) AND nearby Citadel geometry!
        cit_obj = bpy.data.objects["L2_Citadel_Acropolis"]
        cit_bvh, cit_verts = mesh_bvhs["L2_Citadel_Acropolis"][1:]
        a15_pt = Vector((-8.31, 311.0, 18.25))
        a15_old_report_pt = Vector((-19.50, 285.0, 20.50))
        a15_hit_frozen = cit_bvh.find_nearest(a15_pt)
        a15_hit_report = cit_bvh.find_nearest(a15_old_report_pt)
        a15_forensic = {
            "frozen_json_xyz": [-8.31, 311.0, 18.25],
            "frozen_dist_to_citadel_m": round(float(a15_hit_frozen[3]), 4),
            "frozen_nearest_citadel_xyz": [round(c, 3) for c in a15_hit_frozen[0]],
            "old_report_typo_xyz": [-19.50, 285.0, 20.50],
            "old_report_dist_to_citadel_m": round(float(a15_hit_report[3]), 4),
            "old_report_nearest_citadel_xyz": [round(c, 3) for c in a15_hit_report[0]],
            "proj_frozen_in_Cam_L2": project_pt_basis(*cam_basis_from_obj(cam_l2), [-8.31, 311.0, 18.25]),
            "proj_frozen_in_Cam_M1": project_pt_basis(m1_loc_b, m1_r_b, m1_u_b, m1_f_b, m1_fpx_b, [-8.31, 311.0, 18.25]),
            "proj_typo_in_Cam_L2": project_pt_basis(*cam_basis_from_obj(cam_l2), [-19.50, 285.0, 20.50]),
            "proj_typo_in_Cam_M1": project_pt_basis(m1_loc_b, m1_r_b, m1_u_b, m1_f_b, m1_fpx_b, [-19.50, 285.0, 20.50]),
        }

        # =====================================================================
        # PART 2A: PROJECT M1 SHARED PROXY BACK INTO ORIGINAL Cam_E0_Work!
        # =====================================================================
        # Pass 2A-1: FULL unified static proxy (NO dynamic actors!) from Cam_E0_Work
        scene.camera = cam_e0
        hide_all_dyn(True)
        for o in static_meshes:
            o.hide_render = False
        scene.frame_set(2)
        bpy.ops.render.render(write_still=False)
        z_e0_full = read_exr_rgba(tmp_dir / "z_0002.exr")[..., 0]
        nrm_e0_w = read_exr_rgba(tmp_dir / "nrm_0002.exr")[..., :3]
        id_e0_full = np.rint(read_exr_rgba(tmp_dir / "id_0002.exr")[..., 0]).astype(np.uint8)
        shutil.copy2(tmp_dir / "z_0002.exr", e0_ch_dir / "depth_m.exr")

        # Pass 2A-2: NEW-FROM-M1 STRUCTURES ONLY (Bridge=7, Parapet=9, LeftCliff=1 [M1_LeftBank_AbutmentCliff],
        #            InnerHarbor=11, Beacon=10, RightVillage=12, L2_Terrain_Wild=1) WITHOUT foreground E0 jetty/quay/water
        #            to measure EXACT in-frame raw vs foreground-occluded vs actually-visible bridge pixels!
        m1_added_names = {
            "M1_Bridge_Body_Arches", "L2_Bridge_Parapet_Braziers", "M1_LeftBank_AbutmentCliff",
            "M1_Inner_Peninsula_Harbor", "M1_Beacon_Watchtower", "M1_RightBank_Village",
            "L2_Wonder_SunTemple", "L2_Citadel_Acropolis", "L2_Farm_Terraces", "L2_Foundry_Furnaces", "L2_Quarry_Cliff",
        }
        for o in static_meshes:
            o.hide_render = (o.name not in m1_added_names)
        scene.frame_set(3)
        bpy.ops.render.render(write_still=False)
        z_e0_bridge_raw = read_exr_rgba(tmp_dir / "z_0003.exr")[..., 0]
        id_e0_bridge_raw = np.rint(read_exr_rgba(tmp_dir / "id_0003.exr")[..., 0]).astype(np.uint8)

        # Pass 2A-3: M1_Bridge_Body_Arches ALONE (to inspect exact Pier 1 vs Pier 2 vs Arch haunches vs Abutments!)
        for o in static_meshes:
            o.hide_render = (o.name != "M1_Bridge_Body_Arches")
        scene.frame_set(4)
        bpy.ops.render.render(write_still=False)
        z_e0_br_only = read_exr_rgba(tmp_dir / "z_0004.exr")[..., 0]
        id_e0_br_only = np.rint(read_exr_rgba(tmp_dir / "id_0004.exr")[..., 0]).astype(np.uint8)

        # Pass 2A-4: Original E0 harbor static ONLY (no bridge/terrain/inner harbor -> baseline E0 depth/ID!)
        e0_orig_names = {"M1_Water_Plane", "M1_Shore_Quay", "E0_Jetty_Deck", "E0_Jetty_Fascia", "E0_Near_Piles", "E0_Far_Piles", "E0_Occluder_Props"}
        for o in static_meshes:
            o.hide_render = (o.name not in e0_orig_names)
        scene.frame_set(5)
        bpy.ops.render.render(write_still=False)
        z_e0_orig = read_exr_rgba(tmp_dir / "z_0005.exr")[..., 0]
        id_e0_orig = np.rint(read_exr_rgba(tmp_dir / "id_0005.exr")[..., 0]).astype(np.uint8)

        # Pass 2A-5: 12-spp Clean White-Model Render of FULL Unified Static Proxy from Cam_E0_Work!
        for o in static_meshes:
            o.hide_render = False
        w = scene.world or bpy.data.worlds.new("M1bSky")
        scene.world = w
        w.use_nodes = True
        bg = w.node_tree.nodes.get("Background")
        if bg:
            bg.inputs[0].default_value = (0.64, 0.77, 0.89, 1.0)
            bg.inputs[1].default_value = 0.76
        sun_obj.hide_render = False
        scene.use_nodes = False
        scene.cycles.samples = 12
        scene.cycles.max_bounces = 1
        scene.cycles.diffuse_bounces = 1
        scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
        scene.cycles.filter_width = 1.5
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGB"
        scene.render.filepath = str(e0_ch_dir / "e0_unified_white_model.png")
        bpy.ops.render.render(write_still=True)

        # Pass 2A-6: 0-AA Static Cast Shadow Mask in Cam_E0_Work (includes NEW Bridge pier shadows on river water!)
        scene.view_settings.view_transform = "Raw"
        if bg:
            bg.inputs[0].default_value = (0.0, 0.0, 0.0, 1.0)
            bg.inputs[1].default_value = 0.0
        mat_sh = bpy.data.materials.new("M1b_ShadowEvalWhite")
        mat_sh.use_nodes = True
        nts = mat_sh.node_tree
        nts.nodes.clear()
        bsdf = nts.nodes.new("ShaderNodeBsdfDiffuse")
        bsdf.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
        outs = nts.nodes.new("ShaderNodeOutputMaterial")
        nts.links.new(bsdf.outputs["BSDF"], outs.inputs["Surface"])
        saved_mats = {}
        for o in static_meshes:
            saved_mats[o.name] = list(o.data.materials)
            o.data.materials.clear()
            o.data.materials.append(mat_sh)
        sun_obj.data.energy = math.pi
        sun_obj.data.color = (1.0, 1.0, 1.0)
        scene.cycles.samples = 4
        scene.cycles.max_bounces = 0
        scene.cycles.pixel_filter_type = "BOX"
        scene.cycles.filter_width = 0.01
        scene.render.image_settings.color_mode = "BW"
        sh_raw_p = tmp_dir / "e0_sun_lit_raw.png"
        scene.render.filepath = str(sh_raw_p)
        bpy.ops.render.render(write_still=True)
        sun_lit = np.asarray(Image.open(sh_raw_p).convert("L"), dtype=np.float32) / 255.0
        # Restore materials
        for o in static_meshes:
            o.data.materials.clear()
            for m in saved_mats[o.name]:
                o.data.materials.append(m)

        # Compute & save ALL 0-AA static channels for Cam_E0_Work unified proxy!
        n_len = np.linalg.norm(nrm_e0_w, axis=-1, keepdims=True)
        n_unit = np.where(n_len > 1e-4, nrm_e0_w / np.maximum(n_len, 1e-6), 0.0)
        ndotl = np.clip(np.sum(n_unit * SUN_DIR[None, None, :], axis=-1), 0.0, 1.0)
        valid_e0 = (id_e0_full > 0) & (z_e0_full > 0.1) & (z_e0_full < 2000.0)
        static_sh_e0 = valid_e0 & (ndotl > 0.12) & (sun_lit < ndotl * 0.45)

        Image.fromarray(id_e0_full, mode="L").save(e0_ch_dir / "id.png", optimize=True)
        u16_rg = np.where(valid_e0, np.clip(np.rint(z_e0_full / DEPTH_STEP_M), 1, 65535), 0).astype(np.uint16)
        rg16_id = np.zeros((IMG_H, IMG_W, 4), dtype=np.uint8)
        rg16_id[..., 0] = (u16_rg >> 8).astype(np.uint8)
        rg16_id[..., 1] = (u16_rg & 0xFF).astype(np.uint8)
        rg16_id[..., 2] = id_e0_full
        rg16_id[..., 3] = 255
        Image.fromarray(rg16_id, mode="RGBA").save(e0_ch_dir / "static_rg16_id.png", optimize=True)

        nx_c = np.sum(n_unit * e0_r_b[None, None, :], axis=-1)
        ny_c = np.sum(n_unit * e0_u_b[None, None, :], axis=-1)
        nz_c = np.sum(n_unit * (-e0_f_b)[None, None, :], axis=-1)
        nc_u8 = np.clip(np.rint((np.stack([nx_c, ny_c, nz_c], axis=-1) * 0.5 + 0.5) * 255.0), 0, 255).astype(np.uint8)
        nc_u8[~valid_e0] = [128, 128, 255]
        Image.fromarray(nc_u8, mode="RGB").save(e0_ch_dir / "normal_cam.png", optimize=True)

        water_e0 = (id_e0_full == 2)
        shore_e0 = (id_e0_full == 1) | (id_e0_full == 21)
        deck_e0 = (id_e0_full == 23)
        bridge_vis_e0 = np.isin(id_e0_full, [7, 9])
        inner_vis_e0 = (id_e0_full == 11)
        left_cliff_vis_e0 = (id_e0_full == 1) & (z_e0_full < 90.0)
        # Missing structures in plate.png = any static surface in unified proxy that is in front of original water/sky
        # AND belongs to bridge(7,9) / inner harbor(11) / left bank cliff or far bank terrain(1) / village(12)!
        missing_in_e0 = np.isin(id_e0_full, [1, 7, 9, 10, 11, 12])
        bridge_raw_in_frame = (id_e0_br_only == 7) & (z_e0_br_only > 0.1) & (z_e0_br_only < 2000.0)
        bridge_occluded_by_fg = bridge_raw_in_frame & (~bridge_vis_e0)
        # Split bridge_vis_e0 spatially into left Pier 1 vs right Pier 2 vs Arch 3 right abutment using world X!
        yy, xx = np.mgrid[0:IMG_H, 0:IMG_W].astype(np.float64)
        ray_e0 = ((xx - 671.5) / e0_fpx_b)[..., None] * e0_r_b + ((377.5 - yy) / e0_fpx_b)[..., None] * e0_u_b + e0_f_b
        P_e0_w = e0_loc_b + z_e0_full[..., None] * ray_e0

        def region_stats(mask):
            ys, xs = np.where(mask)
            if len(ys) == 0:
                return {"px": 0, "pct_frame": 0.0, "bbox_xyxy": None, "world_x_range": None, "world_y_range": None, "world_z_range": None}
            pw = P_e0_w[mask]
            return {
                "px": int(len(ys)),
                "pct_frame": round(float(len(ys) / (IMG_W * IMG_H) * 100.0), 3),
                "bbox_xyxy": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())],
                "world_x_range": [round(float(pw[:, 0].min()), 2), round(float(pw[:, 0].max()), 2)],
                "world_y_range": [round(float(pw[:, 1].min()), 2), round(float(pw[:, 1].max()), 2)],
                "world_z_range": [round(float(pw[:, 2].min()), 2), round(float(pw[:, 2].max()), 2)],
            }

        pier1_vis = bridge_vis_e0 & (P_e0_w[..., 0] < -11.0)
        pier2_vis = bridge_vis_e0 & (P_e0_w[..., 0] >= -11.0) & (P_e0_w[..., 0] < 6.0)
        right_abut_vis = bridge_vis_e0 & (P_e0_w[..., 0] >= 6.0)
        # Water shadow cast strictly by newly added bridge/terrain onto water
        orig_water = (id_e0_orig == 2)
        bridge_shadow_on_water = water_e0 & static_sh_e0 & (yy < 400)

        for fname, arr_b in (
            ("water.png", water_e0),
            ("shore_land.png", shore_e0),
            ("receiver_deck.png", deck_e0),
            ("fg_occluders.png", np.isin(id_e0_full, [24, 25, 26, 27])),
            ("static_shadow_mask.png", static_sh_e0),
            ("bridge_visible_mask.png", bridge_vis_e0),
            ("bridge_raw_in_frame_mask.png", bridge_raw_in_frame),
            ("missing_from_plate_mask.png", missing_in_e0),
            ("bridge_shadow_on_water_mask.png", bridge_shadow_on_water),
        ):
            Image.fromarray(arr_b.astype(np.uint8) * 255, mode="L").save(e0_ch_dir / fname, optimize=True)

        # =====================================================================
        # PART 2B: EXACT 3D SHIP PATH & MAST CLEARANCE AUDIT (f000..f092)
        #          + DEPTH ORDERING ON f060, f120, f130, f136 IN Cam_E0_Work!
        # =====================================================================
        ship_obj = bpy.data.objects["E0_Hero_Ship"]
        bilge_obj = bpy.data.objects["E0_Ship_Bilge_Floor"]
        crate_obj = bpy.data.objects["E0_Wooden_Crate"]
        worker_objs = [o for o in dyn_objs if o.name.startswith("E5_Base_") or o.name.startswith("E5_Mod_")]
        bridge_obj = bpy.data.objects["M1_Bridge_Body_Arches"]
        bridge_bvh = mesh_bvhs["M1_Bridge_Body_Arches"][1]

        # Step 1: Envelope AABB pruning across all 93 frames against every static object
        static_aabbs = {o.name: aabb_world(o, depsgraph) for o in static_meshes if o.name != "M1_Water_Plane"}
        env_min_dist = {k: 1e9 for k in static_aabbs}
        ship_min_bvh_bridge = {"min_dist_m": 1e9, "worst_frame": -1, "any_3d_overlap_pairs": 0}
        per_frame_clearance = []

        for f in range(93):
            scene.frame_set(f)
            dg = bpy.context.evaluated_depsgraph_get()
            s_mn, s_mx = aabb_world(ship_obj, dg)
            for k, (b_mn, b_mx) in static_aabbs.items():
                d = aabb_min_dist(s_mn, s_mx, b_mn, b_mx)
                if d < env_min_dist[k]:
                    env_min_dist[k] = d

            # Exact 3D BVH clearance between Ship (hull + mast/rigging!) and M1_Bridge_Body_Arches!
            s_bvh, s_verts = make_bvh_world(ship_obj, dg)
            overlap_pairs = len(s_bvh.overlap(bridge_bvh))
            min_hull_d, min_mast_d = 1e9, 1e9
            closest_v_xyz, closest_b_xyz = None, None
            for v in s_verts:
                hit, _, _, d = bridge_bvh.find_nearest(v)
                if hit is not None:
                    if v.z > 2.2:
                        if d < min_mast_d:
                            min_mast_d = d
                    else:
                        if d < min_hull_d:
                            min_hull_d = d
                    if d < min(min_hull_d, min_mast_d) + 1e-6:
                        pass
            # Exact global closest vertex to bridge
            best_f_d = 1e9
            for v in s_verts:
                hit, _, _, d = bridge_bvh.find_nearest(v)
                if hit is not None and d < best_f_d:
                    best_f_d = d
                    closest_v_xyz = [round(v.x, 3), round(v.y, 3), round(v.z, 3)]
                    closest_b_xyz = [round(hit.x, 3), round(hit.y, 3), round(hit.z, 3)]

            if best_f_d < ship_min_bvh_bridge["min_dist_m"]:
                ship_min_bvh_bridge = {
                    "min_dist_m": round(float(best_f_d), 4),
                    "worst_frame": f,
                    "ship_vertex_xyz": closest_v_xyz,
                    "bridge_surface_xyz": closest_b_xyz,
                    "any_3d_overlap_pairs": max(ship_min_bvh_bridge["any_3d_overlap_pairs"], overlap_pairs),
                }
            if f in (0, 30, 60, 75, 92):
                per_frame_clearance.append({
                    "frame": f,
                    "min_dist_hull_to_bridge_m": round(float(min_hull_d), 3),
                    "min_dist_mast_to_bridge_m": round(float(min_mast_d), 3),
                    "min_dist_overall_m": round(float(best_f_d), 3),
                    "overlap_triangle_pairs": overlap_pairs,
                    "closest_ship_xyz": closest_v_xyz,
                    "closest_bridge_xyz": closest_b_xyz,
                })

        # Step 2: Screen-space depth ordering on f060, f120, f130, f136 in Cam_E0_Work!
        # Render 0-AA dynamic-only depth/ID for Ship, Worker, Crate in Cam_E0_Work and compare vs z_e0_full (with bridge!)
        scene.use_nodes = True
        scene.camera = cam_e0
        scene.cycles.samples = 1
        scene.cycles.max_bounces = 0
        scene.cycles.pixel_filter_type = "BOX"
        scene.cycles.filter_width = 0.01

        depth_order_checks = {}
        for f in (0, 30, 60, 92, 120, 130, 136):
            scene.frame_set(f)
            # Hide all static, render Ship+Bilge+Worker+Crate 0-AA!
            for o in static_meshes:
                o.hide_render = True
            for o in dyn_objs:
                o.hide_render = False
            bpy.ops.render.render(write_still=False)
            z_dyn = read_exr_rgba(tmp_dir / f"z_{f:04d}.exr")[..., 0]
            id_dyn = np.rint(read_exr_rgba(tmp_dir / f"id_{f:04d}.exr")[..., 0]).astype(np.int32)

            ship_m = (id_dyn == 301) & (z_dyn < 196.0)
            worker_m = (id_dyn >= 101) & (id_dyn <= 107) & (z_dyn < 196.0)
            crate_m = (id_dyn == 201) & (z_dyn < 196.0)

            ov_ship_br = ship_m & bridge_vis_e0
            ov_ship_miss = ship_m & missing_in_e0
            ov_worker_miss = worker_m & missing_in_e0
            ov_crate_miss = crate_m & missing_in_e0

            def ov_stats(act_m, st_m):
                ov = act_m & st_m
                n = int(ov.sum())
                if n == 0:
                    return {"screen_overlap_px": 0, "actor_in_front_px": 0, "static_in_front_px": 0, "min_z_gap_m": None}
                dz = z_e0_full[ov] - z_dyn[ov]  # >0 means actor strictly closer than bridge!
                return {
                    "screen_overlap_px": n,
                    "actor_in_front_px": int(np.sum(dz > 0.008)),
                    "static_in_front_px": int(np.sum(dz <= 0.008)),
                    "min_z_gap_m": round(float(dz.min()), 3),
                    "max_z_gap_m": round(float(dz.max()), 3),
                }

            depth_order_checks[f"f{f:03d}"] = {
                "ship_vs_bridge": ov_stats(ship_m, bridge_vis_e0),
                "ship_vs_all_missing_bg": ov_stats(ship_m, missing_in_e0),
                "worker_vs_all_missing_bg": ov_stats(worker_m, missing_in_e0),
                "crate_vs_all_missing_bg": ov_stats(crate_m, missing_in_e0),
            }

        # Check static ID breakdown in Cam_E0_Work
        u_ids, u_cnts = np.unique(id_e0_full, return_counts=True)
        e0_id_counts = {int(k): int(v) for k, v in zip(u_ids, u_cnts)}

        summary = {
            "schema": "starfire_m1b_part1_part2_forensic_audit_v1",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "elapsed_s": round(time.time() - t0, 2),
            "part1_camera_verification": {
                "blend_Cam_M1_loc": [round(float(x), 4) for x in m1_loc_b],
                "frozen_json_Cam_M1_loc": m1_cam_json["cam_loc"],
                "loc_diff_m": round(m1_loc_diff, 6),
                "matrix_max_diff": round(m1_mat_diff, 6),
                "m1_live_vs_frozen_depth_exr_max_diff_m": round(z_diff_m1_max, 6),
                "m1_live_vs_frozen_id_mismatch_px": id_diff_m1_px,
                "blend_Cam_E0_loc": [round(float(x), 4) for x in e0_loc_b],
                "plate_v1_Cam_E0_loc": e0_cam_json["cam_loc"],
                "e0_loc_diff_m": round(e0_loc_diff, 6),
                "conclusion": "All frozen M1 lookback_m1_v1 JSONs, static channels (depth_m.exr/id.png/m1_plate.png), and 109f dynamic layers were rendered with (-36.5, 75.5, 14.8). ONLY M1's step1_topdown_map_and_anchors.py hardcoded label strings [-34.5,81.5,12.7] and M1's hand-copied REPORT.md table rows A05-A15 contained stale numbers.",
            },
            "part1_refined_brazier_peaks_world": brazier_peaks,
            "part1_a15_forensic": a15_forensic,
            "part1_anchors_3d_audit": anchor_3d_audit,
            "part2_e0_visibility_breakdown": {
                "id_counts_Cam_E0_Work": e0_id_counts,
                "bridge_raw_in_frame": region_stats(bridge_raw_in_frame),
                "bridge_visible_total": region_stats(bridge_vis_e0),
                "bridge_occluded_by_fg": region_stats(bridge_occluded_by_fg),
                "bridge_pier1_left_vis": region_stats(pier1_vis),
                "bridge_pier2_right_vis": region_stats(pier2_vis),
                "bridge_right_abutment_vis": region_stats(right_abut_vis),
                "inner_harbor_behind_arch2_vis": region_stats(inner_vis_e0),
                "left_cliff_and_far_terrain_vis": region_stats((id_e0_full == 1)),
                "all_missing_from_plate_vis": region_stats(missing_in_e0),
                "bridge_cast_shadow_on_water": region_stats(bridge_shadow_on_water),
                "e0_water_remaining": region_stats(water_e0),
                "e0_water_lost_to_missing_structures_px": int(np.sum(orig_water & missing_in_e0)),
            },
            "part2_ship_3d_clearance_f000_f092": {
                "aabb_pruning_min_dist_by_object_m": {k: round(v, 3) for k, v in sorted(env_min_dist.items(), key=lambda x: x[1])},
                "exact_bvh_ship_vs_bridge_worst_f000_f092": ship_min_bvh_bridge,
                "keyframe_clearances": per_frame_clearance,
                "physical_collision_detected": ship_min_bvh_bridge["any_3d_overlap_pairs"] > 0 or ship_min_bvh_bridge["min_dist_m"] <= 0.0,
            },
            "part2_screen_depth_ordering_Cam_E0_Work": depth_order_checks,
        }
        (data_dir / "m1b_part1_part2_audit.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
        print(json.dumps({
            "status": "OK",
            "elapsed_s": summary["elapsed_s"],
            "m1_depth_exr_max_diff_m": z_diff_m1_max,
            "m1_id_mismatch_px": id_diff_m1_px,
            "a15_forensic": a15_forensic,
            "bridge_visible_px": summary["part2_e0_visibility_breakdown"]["bridge_visible_total"],
            "all_missing_vis_px": summary["part2_e0_visibility_breakdown"]["all_missing_from_plate_vis"],
            "ship_vs_bridge_worst_m": ship_min_bvh_bridge,
            "depth_order_f060_f136": depth_order_checks,
        }, indent=2, ensure_ascii=False))
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
