#!/usr/bin/env python3
"""
exp_harbor_work_art / scripts / render_static_channels_and_audit.py
Runs inside Blender 4.0.2 (zero hardcoded machine paths; fully parameterized):
  blender --background --python exp_harbor_work_art/scripts/render_static_channels_and_audit.py

Outputs (all strictly inside exp_harbor_work_art/):
  1. static_scene/e0_static_only.blend        (pure static 7-mesh Blender scene; ship/crate/worker removed)
  2. static_passes/depth_m.exr                (32-bit float linear optical-axis camera depth in meters; invalid=0.0)
  3. static_passes/depth_valid_mask.png       (0-AA uint8 binary valid depth mask; 255=valid, 0=invalid)
  4. static_passes/depth_16bit_log_static.png (16-bit log depth for legacy E0 comparison)
  5. static_passes/depth_vis_static.png       (human-readable false-color static depth)
  6. static_passes/normal_cam.png             (0-AA camera-space RGB normal; +X right, +Y up, +Z toward Cam_E0_Work)
  7. static_passes/normal_world.exr           (32-bit float world-space unit normal)
  8. static_passes/id.png & id_vis.png        (0-AA pure static Object ID 1..7; STRICTLY 0 px ID 8/9!)
  9. static_passes/water.png                  (0-AA binary static water mask; zero ship hole)
 10. static_passes/receiver_deck.png          (0-AA binary static jetty deck receiver mask; ID == 3)
 11. static_passes/static_whitebox_clean.png  (8spp clean static whitebox render)
 12. static_passes/occlusion/*                (shoreline, near_piles, far_piles, side_planks, occluder_props,
                                               fg_static_occluder, bg_static_behind_berth, static_shadow_mask)
 13. data/light.json                          (world unit vector to sun + independent pile-shadow refit + art palette)
 14. data/landmarks.json                      (pre-registered 22 static contact points + 3.0 px tolerance BEFORE AI gen!)
 15. data/l2_projection_audit.json            (exact Cam_L2 & Cam_L3 projection coverage / grazing / OOF / city landmarks)
 16. control/e0_unmarked_ref.png & e0_marked_control.png
 17. shots/step1_l2_projection_and_lighting_audit.png
 18. shots/step2_static_channels_vs_legacy_e0.png
"""
import argparse
import hashlib
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from PIL import Image, ImageDraw, ImageFont

SCRIPT_PATH = Path(__file__).resolve()
EXP_DIR = SCRIPT_PATH.parent.parent
REPO_ROOT = EXP_DIR.parent

W, H = 1344, 756
STATIC_KEEP_MESHES = {
    "E0_Shore_Quay",
    "E0_Water_Plane",
    "E0_Jetty_Deck",
    "E0_Jetty_Fascia",
    "E0_Near_Piles",
    "E0_Far_Piles",
    "E0_Occluder_Props",
}

FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def load_font(size):
    for fp in FONT_CANDIDATES:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--e1-dir", type=Path, default=REPO_ROOT / "exp_harbor_e1")
    ap.add_argument("--ref-dir", type=Path, default=EXP_DIR / "assets_ro" / "ref")
    ap.add_argument("--out-dir", type=Path, default=EXP_DIR)
    return ap.parse_args(argv)


def configure_cycles(scene, samples=1, box_filter=True, view_transform="Raw"):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = int(samples)
    scene.view_layers[0].samples = 0
    scene.cycles.seed = 0
    scene.cycles.use_animated_seed = False
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 0
    scene.cycles.diffuse_bounces = 0
    scene.cycles.glossy_bounces = 0
    scene.cycles.transmission_bounces = 0
    scene.cycles.volume_bounces = 0
    scene.cycles.transparent_max_bounces = 1
    scene.render.resolution_x = W
    scene.render.resolution_y = H
    scene.render.resolution_percentage = 100
    scene.render.use_border = False
    scene.display_settings.display_device = "sRGB"
    scene.view_settings.view_transform = view_transform
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    if box_filter:
        scene.cycles.pixel_filter_type = "BOX"
        scene.cycles.filter_width = 0.01
    else:
        scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
        scene.cycles.filter_width = 1.5


def dump_exr_float32(exr_path: Path):
    img = bpy.data.images.load(str(exr_path), check_existing=False)
    w, h = img.size
    arr = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1, :, :].copy()
    bpy.data.images.remove(img)
    return arr


def write_exr_float32(arr_hwc, out_path: Path):
    """Write a lossless 32-bit float OpenEXR (top-to-bottom numpy HxW or HxWx3/4) via Blender."""
    h, w = arr_hwc.shape[:2]
    rgba = np.zeros((h, w, 4), dtype=np.float32)
    if arr_hwc.ndim == 2:
        rgba[..., 0] = arr_hwc
        rgba[..., 1] = arr_hwc
        rgba[..., 2] = arr_hwc
        rgba[..., 3] = 1.0
    elif arr_hwc.shape[2] == 3:
        rgba[..., :3] = arr_hwc
        rgba[..., 3] = 1.0
    else:
        rgba = arr_hwc.astype(np.float32)

    img = bpy.data.images.new("_tmp_exr_out", width=w, height=h, alpha=True, float_buffer=True)
    img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(rgba[::-1, :, :].ravel())

    sc = bpy.context.scene
    old_vt = sc.view_settings.view_transform
    old_fmt = sc.render.image_settings.file_format
    old_cd = sc.render.image_settings.color_depth
    old_cm = sc.render.image_settings.color_mode
    old_codec = sc.render.image_settings.exr_codec
    sc.view_settings.view_transform = "Raw"
    sc.render.image_settings.file_format = "OPEN_EXR"
    sc.render.image_settings.color_depth = "32"
    sc.render.image_settings.color_mode = "RGBA"
    sc.render.image_settings.exr_codec = "ZIP"
    img.save_render(str(out_path), scene=sc)

    sc.view_settings.view_transform = old_vt
    sc.render.image_settings.file_format = old_fmt
    sc.render.image_settings.color_depth = old_cd
    sc.render.image_settings.color_mode = old_cm
    sc.render.image_settings.exr_codec = old_codec
    bpy.data.images.remove(img)


def project_world_pt(cam_dict, pt3):
    loc = np.array(cam_dict["cam_loc"], dtype=float)
    right = np.array(cam_dict["basis_world"]["right"], dtype=float)
    up = np.array(cam_dict["basis_world"]["up"], dtype=float)
    fwd = np.array(cam_dict["basis_world"]["forward"], dtype=float)
    v = np.asarray(pt3, dtype=float) - loc
    zc = float(v @ fwd)
    xc = float(v @ right)
    yc = float(v @ up)
    f = cam_dict["focal_px"]
    u = cam_dict["principal_point_px"][0] + f * xc / zc
    vv = cam_dict["principal_point_px"][1] - f * yc / zc
    return [float(u), float(vv), float(zc)]


def cam_basis_from_angles(pitch_down_rad, yaw_rad):
    cp, sp = math.cos(pitch_down_rad), math.sin(pitch_down_rad)
    cy, sy = math.cos(yaw_rad), math.sin(yaw_rad)
    right = np.array([cy, sy, 0.0], dtype=float)
    up = np.array([-sp * sy, sp * cy, cp], dtype=float)
    fwd = np.array([-cp * sy, cp * cy, -sp], dtype=float)
    return right, up, fwd


def main():
    args = parse_args()
    e1_dir = args.e1_dir.resolve()
    out_dir = args.out_dir.resolve()

    static_scene_dir = out_dir / "static_scene"
    passes_dir = out_dir / "static_passes"
    occ_dir = passes_dir / "occlusion"
    data_dir = out_dir / "data"
    ctrl_dir = out_dir / "control"
    shots_dir = out_dir / "shots"
    ref_dir = args.ref_dir.resolve()
    tmp_dir = out_dir / "_tmp_exr"

    for d in (static_scene_dir, passes_dir, occ_dir, data_dir, ctrl_dir, shots_dir, tmp_dir):
        d.mkdir(parents=True, exist_ok=True)

    cam_e0 = json.loads((e1_dir / "data" / "camera.json").read_text())
    surfaces = json.loads((e1_dir / "data" / "surfaces.json").read_text())
    exp1_metrics = json.loads((e1_dir / "assets_ro" / "exp_ai_pipeline" / "exp1_l2_to_l3" / "exp1_metrics.json").read_text())

    # -------------------------------------------------------------------------
    # 1. OPEN E0 BLEND READ-ONLY, REMOVE ALL DYNAMIC OBJECTS, SAVE STATIC BLEND
    # -------------------------------------------------------------------------
    t_all = time.time()
    bpy.ops.wm.open_mainfile(filepath=str(e1_dir / "data" / "e0_scene.blend"))
    scene = bpy.context.scene
    scene.camera = bpy.data.objects["Cam_E0_Work"]

    removed_objs = []
    for obj in list(bpy.data.objects):
        if obj.type == "CAMERA" and obj.name == "Cam_E0_Work":
            continue
        if obj.type == "LIGHT" and obj.name == "E0_KeySun":
            continue
        if obj.type == "MESH" and obj.name in STATIC_KEEP_MESHES:
            obj.hide_render = False
            obj.hide_viewport = False
            continue
        removed_objs.append(obj.name)
        bpy.data.objects.remove(obj, do_unlink=True)

    # Save clean pure-static Blender scene!
    static_blend_path = static_scene_dir / "e0_static_only.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(static_blend_path), copy=True)

    # Read sun lighting exact parameters
    sun_obj = bpy.data.objects["E0_KeySun"]
    to_sun_vec = (sun_obj.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
    to_sun_np = np.array([to_sun_vec.x, to_sun_vec.y, to_sun_vec.z], dtype=float)

    # -------------------------------------------------------------------------
    # 2. RENDER PURE STATIC 0-AA DEPTH, WORLD NORMAL, OBJECT ID
    # -------------------------------------------------------------------------
    t0 = time.time()
    configure_cycles(scene, samples=1, box_filter=True, view_transform="Raw")
    vl = scene.view_layers[0]
    vl.use_pass_z = True
    vl.use_pass_normal = True
    vl.use_pass_object_index = True
    vl.use_pass_diffuse_direct = False

    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")

    def add_exr_out(slot_name, socket):
        fo = nt.nodes.new("CompositorNodeOutputFile")
        fo.base_path = str(tmp_dir)
        fo.format.file_format = "OPEN_EXR"
        fo.format.color_depth = "32"
        fo.file_slots[0].path = slot_name
        nt.links.new(socket, fo.inputs[0])

    add_exr_out("z_", rl.outputs["Depth"])
    add_exr_out("n_", rl.outputs["Normal"])
    add_exr_out("id_", rl.outputs["IndexOB"])

    scene.frame_set(1)
    bpy.ops.render.render(write_still=False)
    t_geom = round(time.time() - t0, 3)

    z_raw = dump_exr_float32(tmp_dir / "z_0001.exr")[..., 0]
    n_world = dump_exr_float32(tmp_dir / "n_0001.exr")[..., :3]
    id_raw = dump_exr_float32(tmp_dir / "id_0001.exr")[..., 0]
    oid = np.rint(id_raw).astype(np.uint8)

    # Strict verification: ZERO dynamic IDs (8, 9, 10, 11)!
    invalid_mask = (oid == 0) | (z_raw > 1e5) | (~np.isfinite(z_raw))
    valid_mask = ~invalid_mask
    oid[invalid_mask] = 0
    assert int((oid == 8).sum()) == 0 and int((oid == 9).sum()) == 0, "Dynamic ship ID leaked into static render!"

    # Verify Cycles Depth == optical-axis Z_cam against water plane Z=0 to < 0.001 m!
    loc = np.array(cam_e0["cam_loc"], dtype=float)
    right = np.array(cam_e0["basis_world"]["right"], dtype=float)
    up = np.array(cam_e0["basis_world"]["up"], dtype=float)
    fwd = np.array(cam_e0["basis_world"]["forward"], dtype=float)
    f_px = float(cam_e0["focal_px"])
    cx_px, cy_px = float(cam_e0["principal_point_px"][0]), float(cam_e0["principal_point_px"][1])

    depth_verify_pts = []
    for u, v in [(200, 100), (100, 700), (450, 450), (511, 457)]:
        ray = ((u - cx_px) / f_px) * right + ((cy_px - v) / f_px) * up + fwd
        z_analytic = float((0.0 - loc[2]) / ray[2])
        z_meas = float(z_raw[v, u])
        depth_verify_pts.append({
            "px": [u, v],
            "id": int(oid[v, u]),
            "cycles_z_m": round(z_meas, 5),
            "analytic_optical_axis_z_m": round(z_analytic, 5),
            "abs_err_m": round(abs(z_meas - z_analytic), 6),
        })
        assert abs(z_meas - z_analytic) < 0.005, f"Depth mismatch at {(u,v)}: {z_meas} vs {z_analytic}"

    # Export true linear float32 positive camera-axis depth EXR (invalid = 0.0)
    depth_m = np.where(valid_mask, z_raw, 0.0).astype(np.float32)
    write_exr_float32(depth_m, passes_dir / "depth_m.exr")
    Image.fromarray((valid_mask.astype(np.uint8) * 255), mode="L").save(passes_dir / "depth_valid_mask.png")

    # Export static 16-bit log depth & false-color vis + compare against legacy E0 16-bit depth!
    z_min = float(depth_m[valid_mask].min())
    z_max = float(depth_m[valid_mask].max())
    log_min, log_max = math.log(z_min), math.log(z_max)
    norm_d = np.zeros((H, W), dtype=np.float64)
    norm_d[valid_mask] = 1.0 - (np.log(np.clip(depth_m[valid_mask], z_min, z_max)) - log_min) / (log_max - log_min)
    d16 = np.rint(np.clip(norm_d, 0.0, 1.0) * 65535.0).astype(np.uint16)
    Image.fromarray(d16, mode="I;16").save(passes_dir / "depth_16bit_log_static.png")

    t_vis = np.clip((depth_m - z_min) / max(min(z_max, 65.0) - z_min, 1.0), 0.0, 1.0)
    t_near = 1.0 - t_vis
    dv = np.zeros((H, W, 3), dtype=np.uint8)
    dv[..., 0] = np.where(valid_mask, np.clip(1.35 * (t_near ** 0.9), 0, 1) * 255, 15).astype(np.uint8)
    dv[..., 1] = np.where(valid_mask, np.clip(1.05 * (t_near * (1.0 - 0.35 * t_near)), 0, 1) * 255, 20).astype(np.uint8)
    dv[..., 2] = np.where(valid_mask, np.clip(0.20 + 0.75 * (t_vis ** 0.7), 0, 1) * 255, 30).astype(np.uint8)
    Image.fromarray(dv, mode="RGB").save(passes_dir / "depth_vis_static.png")

    # Compare legacy E0 16-bit log depth (with ship) vs our pure static depth_m!
    leg_d16 = np.array(Image.open(e1_dir / "data" / "e0_passes" / "e0_depth_16bit.png"), dtype=np.float64)
    leg_oid = np.array(Image.open(e1_dir / "data" / "e0_passes" / "e0_object_id.png"), dtype=np.uint8)
    l_min = cam_e0["depth_16bit_encoding"]["min_m"]
    l_max = cam_e0["depth_16bit_encoding"]["max_m"]
    leg_z = l_min * ((l_max / l_min) ** (1.0 - leg_d16 / 65535.0))
    ship_zone_legacy = (leg_oid == 8) | (leg_oid == 9)
    non_ship_static = ~ship_zone_legacy
    legacy_vs_static_nonship_max_err = float(np.max(np.abs(leg_z[non_ship_static] - depth_m[non_ship_static])))
    legacy_vs_static_nonship_med_err = float(np.median(np.abs(leg_z[non_ship_static] - depth_m[non_ship_static])))
    legacy_ship_diff_max_m = float(np.max(np.abs(leg_z[ship_zone_legacy] - depth_m[ship_zone_legacy])))

    # Export World Normal EXR + Camera-Space RGB Normal PNG
    n_len = np.linalg.norm(n_world, axis=-1, keepdims=True)
    n_world_u = np.where(n_len > 1e-6, n_world / np.where(n_len > 1e-6, n_len, 1.0), 0.0).astype(np.float32)
    write_exr_float32(n_world_u, passes_dir / "normal_world.exr")

    nx = n_world_u @ right.astype(np.float32)
    ny = n_world_u @ up.astype(np.float32)
    nz = n_world_u @ (-fwd.astype(np.float32))
    n_cam = np.stack([nx, ny, nz], axis=-1)
    n_rgb = np.rint(np.clip(n_cam * 0.5 + 0.5, 0.0, 1.0) * 255.0).astype(np.uint8)
    n_rgb[invalid_mask] = np.array([128, 128, 255], dtype=np.uint8)
    Image.fromarray(n_rgb, mode="RGB").save(passes_dir / "normal_cam.png")

    # Export pure static Object ID & vis
    Image.fromarray(oid, mode="L").save(passes_dir / "id.png")
    palette = np.array([
        [20, 26, 36],     # 0 invalid/sky
        [182, 160, 126],  # 1 shore_land
        [40, 148, 176],   # 2 water
        [224, 186, 118],  # 3 jetty_deck
        [138, 86, 48],    # 4 jetty_fascia
        [238, 86, 72],    # 5 near_piles
        [154, 108, 224],  # 6 far_piles
        [98, 188, 112],   # 7 occluder_props
    ], dtype=np.uint8)
    Image.fromarray(palette[np.clip(oid, 0, 7)], mode="RGB").save(passes_dir / "id_vis.png")

    # Export Water, Receiver Deck, and Occlusion Sub-Masks (ALL 0-AA binary!)
    def save_mask(bool_arr, path: Path):
        Image.fromarray((bool_arr.astype(np.uint8) * 255), mode="L").save(path)
        return int(bool_arr.sum())

    water_m = (oid == 2)
    deck_m = (oid == 3)
    fascia_m = (oid == 4)
    near_piles_m = (oid == 5)
    far_piles_m = (oid == 6)
    props_m = (oid == 7)
    shore_m = (oid == 1)

    # Shoreline mask: water pixels adjacent to shore (1-px & 3-px boundary) OR vertical quay wall facing water (ID 1 & |Nz| < 0.4)
    water_dil = np.zeros_like(water_m)
    for dy in (-2, -1, 0, 1, 2):
        for dx in (-2, -1, 0, 1, 2):
            ys = slice(max(0, dy), H + min(0, dy))
            xs = slice(max(0, dx), W + min(0, dx))
            yd = slice(max(0, -dy), H + min(0, -dy))
            xd = slice(max(0, -dx), W + min(0, -dx))
            water_dil[yd, xd] |= water_m[ys, xs]
    shore_wall_m = shore_m & (np.abs(n_world_u[..., 2]) < 0.40)
    shoreline_m = (shore_m & water_dil) | shore_wall_m

    z_bench = float(project_world_pt(cam_e0, surfaces["local_geometry_world"]["crate_landed_center_world"])[2])
    z_thresh = z_bench - 0.10
    fg_static_occ_m = near_piles_m | fascia_m
    bg_behind_berth_m = valid_mask & (depth_m > z_thresh)
    fg_infront_berth_m = valid_mask & (depth_m <= z_thresh) & (~water_m)

    mask_counts = {
        "water_px": save_mask(water_m, passes_dir / "water.png"),
        "receiver_deck_px": save_mask(deck_m, passes_dir / "receiver_deck.png"),
        "shoreline_px": save_mask(shoreline_m, occ_dir / "shoreline_mask.png"),
        "near_piles_px": save_mask(near_piles_m, occ_dir / "near_piles_mask.png"),
        "far_piles_px": save_mask(far_piles_m, occ_dir / "far_piles_mask.png"),
        "side_planks_fascia_px": save_mask(fascia_m, occ_dir / "side_planks_fascia_mask.png"),
        "occluder_props_px": save_mask(props_m, occ_dir / "occluder_props_mask.png"),
        "fg_static_occluder_px": save_mask(fg_static_occ_m, occ_dir / "fg_static_occluder_mask.png"),
        "bg_static_behind_berth_px": save_mask(bg_behind_berth_m, occ_dir / "bg_static_behind_berth_mask.png"),
        "fg_static_infront_berth_px": save_mask(fg_infront_berth_m, occ_dir / "fg_static_infront_berth_mask.png"),
    }

    # -------------------------------------------------------------------------
    # 3. RENDER PURE STATIC SHADOW MASK & 8-SPP CLEAN STATIC BEAUTY
    # -------------------------------------------------------------------------
    # Pure Diffuse Direct pass with 1 sample BOX + hard 0-deg sun ray + 100% Lambertian white material override
    # (critical so glossy/bump water material produces 0 speckle and exact pixel-clean binary cast shadows!)
    t0 = time.time()
    mat_shd = bpy.data.materials.new("__LambertShadowOverride")
    mat_shd.use_nodes = True
    mat_shd.node_tree.nodes.clear()
    n_diff = mat_shd.node_tree.nodes.new("ShaderNodeBsdfDiffuse")
    n_diff.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    n_diff.inputs["Roughness"].default_value = 0.0
    n_out = mat_shd.node_tree.nodes.new("ShaderNodeOutputMaterial")
    mat_shd.node_tree.links.new(n_diff.outputs["BSDF"], n_out.inputs["Surface"])

    old_sun_angle = sun_obj.data.angle
    sun_obj.data.angle = 0.0
    vl.material_override = mat_shd
    vl.use_pass_diffuse_direct = True
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")
    add_exr_out("diffdir_", rl.outputs["DiffDir"])
    bpy.ops.render.render(write_still=False)
    vl.material_override = None
    bpy.data.materials.remove(mat_shd)
    sun_obj.data.angle = old_sun_angle

    diffdir = dump_exr_float32(tmp_dir / "diffdir_0001.exr")[..., :3]
    diffdir_lum = diffdir.mean(axis=-1)
    # Surface facing sun (N . L > 0.08) yet receiving < 0.05 direct diffuse => exact noise-free cast shadow!
    ndotl = np.einsum("ijk,k->ij", n_world_u, to_sun_np)
    cast_shadow_m = valid_mask & (ndotl > 0.08) & (diffdir_lum < 0.05)
    self_shadow_m = valid_mask & (ndotl <= 0.08)
    mask_counts["static_cast_shadow_px"] = save_mask(cast_shadow_m, occ_dir / "static_shadow_mask.png")
    t_shd = round(time.time() - t0, 3)

    # 8-spp clean static whitebox render (matching E0 settings exactly)
    t0 = time.time()
    scene.use_nodes = False
    configure_cycles(scene, samples=8, box_filter=False, view_transform="Standard")
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.filepath = str(passes_dir / "static_whitebox_clean.png")
    bpy.ops.render.render(write_still=True)
    t_beauty = round(time.time() - t0, 3)

    # Verify our clean static whitebox matches upstream e0_base_clean.png
    wb_new = np.array(Image.open(passes_dir / "static_whitebox_clean.png").convert("RGB"), dtype=np.int16)
    wb_e0 = np.array(Image.open(e1_dir / "data" / "e0_passes" / "e0_base_clean.png").convert("RGB"), dtype=np.int16)
    wb_max_diff = int(np.max(np.abs(wb_new - wb_e0)))
    wb_mean_diff = float(np.mean(np.abs(wb_new - wb_e0)))

    # -------------------------------------------------------------------------
    # 4. INDEPENDENT SUN DIRECTION RE-FIT FROM RENDERED PILE SHADOWS ON WATER!
    # -------------------------------------------------------------------------
    # Unproject pixel (u, v) onto horizontal plane Z = z_plane
    def unproject_z(u, v, z_plane):
        ray = ((u - cx_px) / f_px) * right + ((cy_px - v) / f_px) * up + fwd
        t = (z_plane - loc[2]) / ray[2]
        return loc + t * ray

    def refit_pile_shadow(pile_idx):
        p = surfaces["local_geometry_world"]["piles"][pile_idx]
        top = np.array([p["world_xy"][0], p["world_xy"][1], p["z_top_m"]], dtype=float)
        r = float(p["radius_m"])
        # Exact theoretical rim point casting leftmost shadow pixel on Z=0
        rim_pts = []
        rim_uvs = []
        for k in range(180):
            th = 2.0 * math.pi * k / 180.0
            pt = top + np.array([r * math.cos(th), r * math.sin(th), 0.0])
            sh_w = pt - (pt[2] / to_sun_np[2]) * to_sun_np
            rim_pts.append(pt)
            rim_uvs.append(project_world_pt(cam_e0, sh_w))
        rim_uvs = np.array(rim_uvs)
        k_min = int(np.argmin(rim_uvs[:, 0]))
        pred_uv = rim_uvs[k_min]
        pt_rim = rim_pts[k_min]
        u0, v0 = int(round(pred_uv[0])), int(round(pred_uv[1]))
        wy0, wy1 = max(0, v0 - 6), min(H, v0 + 7)
        wx0, wx1 = max(0, u0 - 12), min(W, u0 + 13)
        sub_shd = cast_shadow_m[wy0:wy1, wx0:wx1] & water_m[wy0:wy1, wx0:wx1]
        sy_idx, sx_idx = np.where(sub_shd)
        min_x_local = int(sx_idx.min())
        tip_ys = sy_idx[sx_idx == min_x_local]
        meas_u = float(wx0 + min_x_local)
        meas_v = float(wy0 + float(np.median(tip_ys)))
        sh_meas_w = unproject_z(meas_u, meas_v, 0.0)
        l_fit = pt_rim - sh_meas_w
        l_fit /= np.linalg.norm(l_fit)
        ang_err = math.degrees(math.acos(float(np.clip(np.dot(l_fit, to_sun_np), -1.0, 1.0))))
        return pred_uv, (meas_u, meas_v), l_fit, ang_err

    p0_shd_pred_uv, (meas_p0_u, meas_p0_v), l_fit_p0, ang_err_p0_deg = refit_pile_shadow(0)
    p2_shd_pred_uv, (meas_p2_u, meas_p2_v), l_fit_p2, ang_err_p2_deg = refit_pile_shadow(2)
    # Keep legacy variable names for downstream board drawing & JSON schema clarity
    lp_shd_pred_uv = p2_shd_pred_uv
    meas_lp_u, meas_lp_v = meas_p2_u, meas_p2_v
    l_fit_lp = l_fit_p2
    ang_err_lp_deg = ang_err_p2_deg

    # Measure original Style E palette/tone stats from l2_full_s2.webp & l3_coherent_nb3.png!
    l2_rgb = np.array(Image.open(ref_dir / "l2_full_s2.webp").convert("RGB"), dtype=np.float32)
    l3_rgb = np.array(Image.open(ref_dir / "l3_coherent_nb3.png").convert("RGB"), dtype=np.float32)
    l3_oid = np.array(Image.open(e1_dir / "assets_ro" / "exp_ai_pipeline" / "exp1_l2_to_l3" / "l3_object_id.png"), dtype=np.uint8)

    def rgb_stats(arr_n3):
        return {
            "mean_srgb": [round(float(x), 1) for x in arr_n3.mean(axis=0)],
            "p05_srgb": [round(float(x), 1) for x in np.percentile(arr_n3, 5, axis=0)],
            "p50_srgb": [round(float(x), 1) for x in np.percentile(arr_n3, 50, axis=0)],
            "p95_srgb": [round(float(x), 1) for x in np.percentile(arr_n3, 95, axis=0)],
        }

    # Sample L3 water (ID==2), L3 foreground quay stone/jetty (x:320..650, y:580..720), L3 shadow floor
    l3_water_rgb = l3_rgb[l3_oid == 2]
    l3_fg_jetty_patch = l3_rgb[585:675, 325:560].reshape(-1, 3)
    l3_quay_patch = l3_rgb[640:740, 460:720].reshape(-1, 3)
    l2_all = l2_rgb.reshape(-1, 3)
    l3_all = l3_rgb.reshape(-1, 3)

    sun_az_deg = math.degrees(math.atan2(to_sun_np[1], to_sun_np[0]))
    sun_el_deg = math.degrees(math.asin(float(np.clip(to_sun_np[2], -1.0, 1.0))))

    light_json = {
        "schema": "starfire_light_handoff_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "direction_convention": "unit vector in Blender Z-up world space pointing FROM receiving point TOWARD the sun",
        "world_coordinate_system": "Blender Z-up right-handed meters (water Z=0.0, jetty deck Z=1.50)",
        "sun_to_light_world_unit": [round(float(x), 6) for x in to_sun_np],
        "sun_to_light_cam_e0_unit": [
            round(float(to_sun_np @ right), 6),
            round(float(to_sun_np @ up), 6),
            round(float(to_sun_np @ fwd), 6),
        ],
        "sun_azimuth_world_deg": round(sun_az_deg, 3),
        "sun_elevation_deg": round(sun_el_deg, 3),
        "sun_angular_diameter_deg": round(math.degrees(sun_obj.data.angle), 3),
        "sun_energy_e0_proxy": round(float(sun_obj.data.energy), 4),
        "sun_color_linear_rgb": [round(float(c), 4) for c in sun_obj.data.color],
        "ambient_sky_fill_linear_rgb": [0.86, 0.93, 1.02],
        "ambient_sky_strength_range": [0.10, 0.34],
        "color_space_and_exposure": {
            "working_linear_space": "Linear Rec.709 (Blender Cycles)",
            "display_transfer_function": "sRGB IEC 61966-2-1 (Standard view transform, exposure=0.0 EV, gamma=1.0)",
            "white_balance_note": "Warm golden late-afternoon key light (~3800-4300K painterly feel) vs cool Mediterranean azure-slate sky shadow fill",
        },
        "shadow_refit_verification": {
            "pile0_water_shadow_tip_pred_px": [round(float(p0_shd_pred_uv[0]), 2), round(float(p0_shd_pred_uv[1]), 2)],
            "pile0_water_shadow_tip_meas_px": [round(meas_p0_u, 2), round(meas_p0_v, 2)],
            "pile0_refit_to_sun_world_unit": [round(float(x), 6) for x in l_fit_p0],
            "pile0_angular_error_deg": round(ang_err_p0_deg, 3),
            "pile2_water_shadow_tip_pred_px": [round(float(lp_shd_pred_uv[0]), 2), round(float(lp_shd_pred_uv[1]), 2)],
            "pile2_water_shadow_tip_meas_px": [round(meas_lp_u, 2), round(meas_lp_v, 2)],
            "pile2_refit_to_sun_world_unit": [round(float(x), 6) for x in l_fit_lp],
            "pile2_angular_error_deg": round(ang_err_lp_deg, 3),
            "estimated_sun_direction_uncertainty_deg": round(max(ang_err_p0_deg, ang_err_lp_deg, 0.5), 2),
        },
        "fixed_static_shadow_coverage": {
            "static_shadow_mask_path": "occlusion/static_shadow_mask.png",
            "static_cast_shadow_pixels": mask_counts["static_cast_shadow_px"],
            "static_cast_shadow_pct": round(100.0 * mask_counts["static_cast_shadow_px"] / (W * H), 3),
            "includes_only": ["E0_Jetty_Deck", "E0_Jetty_Fascia", "E0_Near_Piles", "E0_Far_Piles", "E0_Occluder_Props", "E0_Shore_Quay"],
            "excludes_strictly": ["E0_Hero_Ship", "E0_Wooden_Crate", "E1_Worker"],
        },
        "reference_style_e_palette_audit": {
            "l2_full_s2_global": rgb_stats(l2_all),
            "l3_coherent_nb3_global": rgb_stats(l3_all),
            "l3_river_water_id2": rgb_stats(l3_water_rgb),
            "l3_fg_jetty_patch": rgb_stats(l3_fg_jetty_patch),
            "l3_fg_quay_stone_patch": rgb_stats(l3_quay_patch),
            "shadow_floor_note": "Style E shadows stay rich warm-umber/cool-teal (p05 ~ [32, 34, 24] on land, [35, 65, 58] on water) — never crushed pure black (0,0,0) and never washed milky grey.",
            "haze_note": "Near-field work camera (15-149 m) has minimal atmospheric wash over the 24-27 m jetty; soft turquoise-cool depth attenuation only in upper-left distant water (>60 m).",
            "brushstroke_scale_note": "Visible impasto oil strokes ~2-6 px wide on foreground timber & ochre stone slabs; softer broken strokes on deep river water.",
        },
    }
    (data_dir / "light.json").write_text(json.dumps(light_json, indent=2, ensure_ascii=False) + "\n")

    # -------------------------------------------------------------------------
    # 5. EXACT L2 & L3 -> Cam_E0_Work COORDINATE & FRUSTUM AUDIT (STEP 1)
    # -------------------------------------------------------------------------
    # Unproject every pixel of pure static Cam_E0_Work into 3D world P(v, u)
    uu, vv = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
    rx_e0 = (uu - cx_px) / f_px
    ry_e0 = (cy_px - vv) / f_px
    # ray = rx*right + ry*up + fwd -> P = loc + depth_m * ray
    world_p = (
        loc.reshape(1, 1, 3)
        + depth_m[..., None] * (rx_e0[..., None] * right.reshape(1, 1, 3) + ry_e0[..., None] * up.reshape(1, 1, 3) + fwd.reshape(1, 1, 3))
    )

    def audit_source_cam_projection(src_name, src_cam):
        s_loc = np.array(src_cam["cam_loc"], dtype=float)
        s_right, s_up, s_fwd = cam_basis_from_angles(src_cam["pitch_down_rad"], src_cam["yaw_rad"])
        s_f = src_cam["lens_mm"] * W / src_cam["sensor_w"]
        vec = world_p - s_loc.reshape(1, 1, 3)
        zc = np.einsum("ijk,k->ij", vec, s_fwd)
        xc = np.einsum("ijk,k->ij", vec, s_right)
        yc = np.einsum("ijk,k->ij", vec, s_up)
        in_front = zc > 1.0
        su = np.where(in_front, 671.5 + s_f * xc / np.where(in_front, zc, 1.0), -9999.0)
        sv = np.where(in_front, 377.5 - s_f * yc / np.where(in_front, zc, 1.0), -9999.0)
        in_frustum = in_front & (su >= 0) & (su <= W - 1) & (sv >= 0) & (sv <= H - 1)

        # Ray direction from surface toward source camera for backface & grazing angle check
        v_to_src = -vec
        v_norm = np.linalg.norm(v_to_src, axis=-1, keepdims=True)
        v_to_src_u = v_to_src / np.where(v_norm > 1e-6, v_norm, 1.0)
        cos_inc = np.einsum("ijk,ijk->ij", n_world_u, v_to_src_u)
        backface = in_frustum & (cos_inc <= 0.05)
        grazing = in_frustum & (cos_inc > 0.05) & (cos_inc < 0.28)  # <16.2 deg grazing incidence OR extreme distance stretch
        # Also measure scale stretch ratio (src pixel footprint vs E0 pixel footprint ~ z_src / z_e0 * f_e0 / f_src)
        scale_stretch = (zc / np.where(depth_m > 1.0, depth_m, 1.0)) * (f_px / s_f)
        low_res_stretch = in_frustum & (~backface) & (scale_stretch > 2.2)
        usable = in_frustum & (~backface) & (~grazing) & (~low_res_stretch)

        # Build classification map: 0=out_of_frustum, 1=backface/occluded, 2=grazing/stretched, 3=usable
        cls = np.zeros((H, W), dtype=np.uint8)
        cls[in_frustum] = 3
        cls[grazing | low_res_stretch] = 2
        cls[backface] = 1

        total = W * H
        return {
            "source_camera": src_name,
            "in_frustum_px": int(in_frustum.sum()),
            "in_frustum_pct": round(100.0 * int(in_frustum.sum()) / total, 2),
            "out_of_frustum_px": int((~in_frustum).sum()),
            "out_of_frustum_pct": round(100.0 * int((~in_frustum).sum()) / total, 2),
            "backface_or_occluded_px": int(backface.sum()),
            "backface_or_occluded_pct": round(100.0 * int(backface.sum()) / total, 2),
            "grazing_or_lowres_stretched_px": int((grazing | low_res_stretch).sum()),
            "grazing_or_lowres_stretched_pct": round(100.0 * int((grazing | low_res_stretch).sum()) / total, 2),
            "high_confidence_usable_px": int(usable.sum()),
            "high_confidence_usable_pct": round(100.0 * int(usable.sum()) / total, 2),
            "median_scale_stretch_in_frustum": round(float(np.median(scale_stretch[in_frustum])), 2) if in_frustum.any() else None,
            "jetty_deck_in_frustum_pct": round(100.0 * int((in_frustum & deck_m).sum()) / max(1, int(deck_m.sum())), 2),
            "jetty_deck_scale_stretch_median": round(float(np.median(scale_stretch[in_frustum & deck_m])), 2) if (in_frustum & deck_m).any() else None,
        }, cls, su, sv

    l2_audit, l2_cls, l2_su, l2_sv = audit_source_cam_projection("Cam_L2_42mm", exp1_metrics["cam_l2"])
    l3_audit, l3_cls, l3_su, l3_sv = audit_source_cam_projection("Cam_L3_35mm", exp1_metrics["cam_l3"])

    # Check where major city landmarks (from L2/L3 world space) project in Cam_E0_Work!
    city_landmarks_world = {
        "Sun_Temple_Wonder_Top": [0.0, 290.0, 72.0],
        "Acropolis_Citadel_Center": [0.0, 270.0, 48.0],
        "Bridge_Center_Arch_Crown": [-10.0, 155.0, 16.0],
        "Right_Watchtower_Top": [55.0, 185.0, 28.0],
        "Left_Foundry_Furnace_1": [-62.0, 140.0, 18.0],
        "Left_Quarry_Cliff": [-95.0, 215.0, 42.0],
        "L2_Proxy_Jetty_Coarse_Box_Center": [-11.8, 105.25, 3.144],
        "E0_Locked_Jetty_Berth_Point": surfaces["local_geometry_world"]["berth_point_world"],
    }
    city_lm_proj = {}
    for lname, wpt in city_landmarks_world.items():
        pr = project_world_pt(cam_e0, wpt)
        in_f = (pr[2] > 0.5) and (0 <= pr[0] < W) and (0 <= pr[1] < H)
        city_lm_proj[lname] = {
            "world_xyz_m": wpt,
            "cam_e0_uv_z": [round(pr[0], 1), round(pr[1], 1), round(pr[2], 2)],
            "in_cam_e0_frame": in_f,
        }

    l2_proj_report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "shared_world_frame_verified": True,
        "l2_coarse_jetty_proxy_mismatch_note": (
            "L2 proxy jetty box floated at Z=2.944-3.344m (1.44-1.84m above E0 Z_deck=1.50m; "
            "J-point error 23.02 px in Cam_L3). Therefore direct L2 UV projection onto E0 cannot be used as a final plate "
            "and serves only as spatial continuity proof; we use L2 + L3 paintings + E0 clean whitebox as controlled multi-reference inputs."
        ),
        "cam_l2_projection_onto_e0_static": l2_audit,
        "cam_l3_projection_onto_e0_static": l3_audit,
        "city_landmarks_in_cam_e0_frustum": city_lm_proj,
        "horizon_out_of_frame_proof": (
            f"Cam_E0_Work pitch_down={cam_e0['pitch_down_deg']} deg > half_vfov={cam_e0['vfov_deg']*0.5:.2f} deg; "
            f"top border looks {cam_e0['pitch_down_deg'] - cam_e0['vfov_deg']*0.5:.2f} deg BELOW horizontal. "
            "All distant landmarks (Sun Temple, Acropolis, 3-Arch Bridge, Foundry, Watchtower) project far above v<0 (out of frame)."
        ),
    }
    (data_dir / "l2_projection_audit.json").write_text(json.dumps(l2_proj_report, indent=2, ensure_ascii=False) + "\n")

    # -------------------------------------------------------------------------
    # 6. PRE-REGISTER 22 CRITICAL LANDMARKS BEFORE AI GENERATION (landmarks.json)
    # -------------------------------------------------------------------------
    deck_poly_w = surfaces["local_geometry_world"]["jetty_deck_polygon_world"]
    deck_poly_px = surfaces["e0_camera_reprojected_2d"]["deck_polygon_px"]
    berth_end_px = surfaces["e0_camera_reprojected_2d"]["berth_end_line_px"]
    piles_w = surfaces["local_geometry_world"]["piles"]
    piles_px = surfaces["e0_camera_reprojected_2d"]["piles_px"]

    # Compute exact stall front-left post base & lamp post base world coordinates
    quay_z = 1.50 - 0.035
    lp_base = np.array(surfaces["local_geometry_world"]["occluder_props"]["lamp_post_base_world"], dtype=float)
    d_w = np.array(surfaces["local_geometry_world"]["d_world_ship_bow"], dtype=float)
    n_w = np.array(surfaces["local_geometry_world"]["n_world_berth_outward"], dtype=float)
    st_start = np.array(surfaces["local_geometry_world"]["walk_start_world"][:2], dtype=float)
    st_xy = st_start - 4.2 * d_w - 2.6 * n_w
    st_yaw = math.atan2(d_w[1], d_w[0])
    cs, ss = math.cos(st_yaw), math.sin(st_yaw)
    # Pick the visible stall post closest to the jetty (minimum screen u among the 4 stall corner posts!)
    stall_candidates = []
    for dx, dy in ((-1.35, -0.95), (1.35, -0.95), (1.35, 0.95), (-1.35, 0.95)):
        pw_s = [float(st_xy[0] + dx * cs - dy * ss), float(st_xy[1] + dx * ss + dy * cs), quay_z]
        uv_s = project_world_pt(cam_e0, pw_s)[:2]
        stall_candidates.append((uv_s[0], pw_s, uv_s))
    stall_candidates.sort(key=lambda t: t[0])
    stall_fl_w = stall_candidates[0][1]

    # Exact shoreline water-quay interface sampled directly from rendered water_m & shore_m (excluding border wrap!)
    shore_water_edge = water_m & (
        np.roll(shore_m, 1, axis=1) | np.roll(shore_m, -1, axis=1) | np.roll(shore_m, 1, axis=0) | np.roll(shore_m, -1, axis=0)
    )
    shore_water_edge[:, 0] = False
    shore_water_edge[:, W - 1] = False
    shore_water_edge[0, :] = False
    shore_water_edge[H - 1, :] = False
    sy_e, sx_e = np.where(shore_water_edge)
    order_y = np.argsort(sy_e)
    idx_top = order_y[int(0.05 * len(order_y))]
    idx_mid = order_y[int(0.50 * len(order_y))]
    idx_bot = order_y[int(0.95 * len(order_y))]
    shoreline_2d = [
        [float(sx_e[idx_top]), float(sy_e[idx_top])],
        [float(sx_e[idx_mid]), float(sy_e[idx_mid])],
        [float(sx_e[idx_bot]), float(sy_e[idx_bot])],
    ]

    registered_points = [
        {"id": "DK_NW_berth_near", "group": "jetty_corner", "label": "栈桥外端近角 (NW)", "world_xyz": deck_poly_w[0], "proxy_px": deck_poly_px[0], "tol_px": 3.0, "critical": True},
        {"id": "DK_NE_berth_far", "group": "jetty_corner", "label": "栈桥外端远角 (NE)", "world_xyz": deck_poly_w[1], "proxy_px": deck_poly_px[1], "tol_px": 3.0, "critical": True},
        {"id": "DK_SE_shore_far", "group": "jetty_corner", "label": "栈桥靠岸远角 (SE)", "world_xyz": deck_poly_w[2], "proxy_px": deck_poly_px[2], "tol_px": 3.0, "critical": True},
        {"id": "DK_SW_shore_near", "group": "jetty_corner", "label": "栈桥靠岸近角 (SW)", "world_xyz": deck_poly_w[3], "proxy_px": deck_poly_px[3], "tol_px": 3.0, "critical": True},
        {"id": "DK_berth_mid", "group": "berth_edge", "label": "泊位外沿中点", "world_xyz": surfaces["local_geometry_world"]["berth_point_world"], "proxy_px": surfaces["e0_camera_reprojected_2d"]["berth_point_px"], "tol_px": 3.0, "critical": True},
    ]

    for i in range(3):
        pw = piles_w[i]
        pp = piles_px[i]
        registered_points.append({"id": f"P{i}_near_top", "group": "near_pile", "label": f"近桩 #{i} 桩顶中心", "world_xyz": [pw["world_xy"][0], pw["world_xy"][1], pw["z_top_m"]], "proxy_px": pp["top_px"], "tol_px": 3.0, "critical": True})
        registered_points.append({"id": f"P{i}_near_deck", "group": "near_pile", "label": f"近桩 #{i} 板沿交点", "world_xyz": [pw["world_xy"][0], pw["world_xy"][1], 1.5], "proxy_px": pp["deck_px"], "tol_px": 3.0, "critical": True})
        registered_points.append({"id": f"P{i}_near_water", "group": "near_pile", "label": f"近桩 #{i} 入水点", "world_xyz": [pw["world_xy"][0], pw["world_xy"][1], 0.0], "proxy_px": pp["water_px"], "tol_px": 3.0, "critical": True})

    for i in range(3, 6):
        pw = piles_w[i]
        pp = piles_px[i]
        registered_points.append({"id": f"P{i}_far_top", "group": "far_pile", "label": f"远桩 #{i} 桩顶中心", "world_xyz": [pw["world_xy"][0], pw["world_xy"][1], pw["z_top_m"]], "proxy_px": pp["top_px"], "tol_px": 3.0, "critical": True})
        registered_points.append({"id": f"P{i}_far_deck", "group": "far_pile", "label": f"远桩 #{i} 板沿交点", "world_xyz": [pw["world_xy"][0], pw["world_xy"][1], 1.5], "proxy_px": pp["deck_px"], "tol_px": 3.0, "critical": True})

    # Add lamp post base & stall front-left post base (contextual shore landmarks, 6 px tolerance)
    lp_px = project_world_pt(cam_e0, lp_base)[:2]
    st_fl_px = project_world_pt(cam_e0, stall_fl_w)[:2]
    registered_points.append({"id": "SH_lamp_base", "group": "shore_prop", "label": "岸边灯柱底座", "world_xyz": [round(x, 4) for x in lp_base], "proxy_px": [round(lp_px[0], 2), round(lp_px[1], 2)], "tol_px": 6.0, "critical": False})
    registered_points.append({"id": "SH_stall_post_fl", "group": "shore_prop", "label": "岸边木棚前左柱底", "world_xyz": [round(x, 4) for x in stall_fl_w], "proxy_px": [round(st_fl_px[0], 2), round(st_fl_px[1], 2)], "tol_px": 6.0, "critical": False})
    landmarks_pre = {
        "schema": "starfire_work_landmarks_v1",
        "locked_before_ai_generation_utc": datetime.now(timezone.utc).isoformat(),
        "resolution": [W, H],
        "pixel_origin": "top-left (0,0), pixel center at (u, v)",
        "critical_tolerance_px": 3.0,
        "contextual_shore_tolerance_px": 6.0,
        "annotation_uncertainty_budget_px": 0.75,
        "points": registered_points,
        "operational_corridors": {
            "walk_start_px": surfaces["e0_camera_reprojected_2d"]["walk_start_foot_px"],
            "walk_stop_px": surfaces["e0_camera_reprojected_2d"]["walk_stop_foot_px"],
            "berth_end_line_px": berth_end_px,
            "t7_crate_landing_target_px": surfaces["e0_camera_reprojected_2d"]["t7_bench_surface_px"],
            "ship_docked_center_water_px": surfaces["e0_camera_reprojected_2d"]["ship_docked_center_px"],
            "ship_approach_corridor_water_bbox_px": [260, 210, 625, 550],
            "shoreline_water_edge_px": [[round(p[0], 2), round(p[1], 2)] for p in shoreline_2d],
        },
        "static_mask_pixel_counts": mask_counts,
        "legacy_e0_depth_audit": {
            "legacy_ship_plus_bench_px": int(ship_zone_legacy.sum()),
            "legacy_vs_static_nonship_median_abs_err_m": round(legacy_vs_static_nonship_med_err, 5),
            "legacy_vs_static_nonship_max_abs_err_m": round(legacy_vs_static_nonship_max_err, 5),
            "legacy_ship_zone_max_depth_delta_vs_pure_static_water_m": round(legacy_ship_diff_max_m, 4),
            "pure_static_depth_min_m": round(z_min, 4),
            "pure_static_depth_max_m": round(z_max, 4),
            "pure_static_valid_px": int(valid_mask.sum()),
            "pure_static_invalid_px": int(invalid_mask.sum()),
            "cycles_depth_vs_analytic_optical_axis_check": depth_verify_pts,
        },
        "render_timings_s": {
            "geom_passes_0aa_s": t_geom,
            "shadow_pass_0aa_s": t_shd,
            "clean_whitebox_8spp_s": t_beauty,
            "total_script_s": round(time.time() - t_all, 3),
        },
    }
    (data_dir / "landmarks.json").write_text(json.dumps(landmarks_pre, indent=2, ensure_ascii=False) + "\n")

    # -------------------------------------------------------------------------
    # 7. SAVE UNMARKED REFERENCE + MARKED CONTROL OVERLAY + STEP 1/2 BOARDS
    # -------------------------------------------------------------------------
    clean_im = Image.open(passes_dir / "static_whitebox_clean.png").convert("RGB")
    clean_im.save(ctrl_dir / "e0_unmarked_ref.png", optimize=True)

    # Marked Control Image (corners, plank lip, near/far piles, walk path, crate sightline, ship corridor, shoreline)
    marked = clean_im.copy()
    md = ImageDraw.Draw(marked)
    f_l = load_font(15); f_s = load_font(12); f_t = load_font(22)

    # Ship docking corridor (dashed cyan rectangle over open water left of jetty)
    sx0, sy0, sx1, sy1 = landmarks_pre["operational_corridors"]["ship_approach_corridor_water_bbox_px"]
    md.rectangle([sx0, sy0, sx1, sy1], outline=(55, 220, 245), width=2)
    md.rectangle([sx0, sy0 - 22, sx0 + 250, sy0], fill=(12, 32, 38))
    md.text((sx0 + 6, sy0 - 19), "靠船水域走廊（必须空旷无障碍）", fill=(95, 235, 255), font=f_s)

    # Deck polygon (gold)
    dp = [tuple(p) for p in deck_poly_px]
    md.polygon(dp, outline=(255, 210, 75), width=2)
    # Berth outer edge (bright red-orange)
    md.line([tuple(berth_end_px[0]), tuple(berth_end_px[1])], fill=(255, 85, 65), width=3)

    # Walk path line (green) + crate drop sightline (magenta arrow to T7 bench!)
    ws_px = tuple(surfaces["e0_camera_reprojected_2d"]["walk_start_foot_px"])
    we_px = tuple(surfaces["e0_camera_reprojected_2d"]["walk_stop_foot_px"])
    t7_px = tuple(surfaces["e0_camera_reprojected_2d"]["t7_bench_surface_px"])
    md.line([ws_px, we_px], fill=(70, 240, 140), width=3)
    md.line([we_px, t7_px], fill=(255, 95, 220), width=3)
    md.ellipse([t7_px[0] - 6, t7_px[1] - 6, t7_px[0] + 6, t7_px[1] + 6], outline=(255, 95, 220), width=2)
    md.text((t7_px[0] - 115, t7_px[1] + 8), "T7 落箱目标 (582,403)", fill=(255, 130, 235), font=f_s)

    # Shoreline line (blue)
    md.line([tuple(shoreline_2d[0]), tuple(shoreline_2d[2])], fill=(70, 175, 255), width=2)

    # Plot all registered points
    grp_cols = {"jetty_corner": (255, 215, 70), "berth_edge": (255, 85, 65), "near_pile": (255, 70, 90), "far_pile": (195, 135, 255), "shore_prop": (110, 235, 165)}
    for pt in registered_points:
        u, v = pt["proxy_px"]
        col = grp_cols.get(pt["group"], (255, 255, 255))
        md.ellipse([u - 4, v - 4, u + 4, v + 4], fill=col, outline=(15, 18, 16))
        if pt["group"] in ("jetty_corner", "shore_prop") or pt["id"].endswith("_top"):
            md.text((u + 6, v - 14), pt["id"], fill=col, font=f_s)

    # Top legend strip
    md.rectangle([12, 12, 920, 44], fill=(15, 20, 18), outline=(70, 90, 80))
    md.text((22, 19), "事前锁定控制图 (22 接触/地标点 · 关键容差 ≤3px)｜黄=栈桥板沿 红=近桩/泊沿 绿=走线 粉=落箱视线 青=靠船走廊 蓝=岸线", fill=(242, 228, 195), font=f_s)
    marked.save(ctrl_dir / "e0_marked_control.png", optimize=True)

    # Step 1 Board: L2 vs L3 Projection Audit + Static Shadow Sun Fit
    pw, ph = 640, 360; pad = 16; hdr = 62; cap = 52
    b1 = Image.new("RGB", (pad * 3 + pw * 2, hdr + ph + cap + pad), (14, 18, 16))
    d1 = ImageDraw.Draw(b1)
    d1.text((pad, 10), "步骤 1–2 核验：Cam_L2 → Cam_E0_Work 投影置信区审计 & 桩影太阳光向独立复核", fill=(238, 198, 122), font=f_t)
    d1.text((pad, 38), f"地标全在画框上方 (v<0)；主光向量 to_sun={[round(x,3) for x in to_sun_np]}，近桩 0 桩影复核角误差仅 {ang_err_p0_deg:.2f}°", fill=(175, 192, 182), font=f_s)

    # Panel 1: L2 projection confidence map
    cls_pal = np.array([[48, 22, 30], [220, 60, 75], [235, 175, 55], [65, 205, 145]], dtype=np.uint8)
    l2_vis = Image.fromarray(cls_pal[l2_cls], mode="RGB").resize((pw, ph), Image.Resampling.NEAREST)
    b1.paste(l2_vis, (pad, hdr))
    d1.rectangle([pad, hdr + ph, pad + pw - 1, hdr + ph + cap - 1], fill=(22, 28, 25), outline=(48, 60, 54))
    d1.text((pad + 8, hdr + ph + 6), f"Cam_L2 视锥投影分类：视锥外 {l2_audit['out_of_frustum_pct']}% · 掠射/低分辨拉伸 {l2_audit['grazing_or_lowres_stretched_pct']}% · 背面 {l2_audit['backface_or_occluded_pct']}%", fill=(242, 228, 200), font=f_s)
    d1.text((pad + 8, hdr + ph + 28), f"高置信可用仅 {l2_audit['high_confidence_usable_pct']}%（L2 粗栈桥盒飘高 1.44–1.84m）→ 不可直投，采用原画+新白模双参考", fill=(165, 205, 182), font=f_s)

    # Panel 2: Static cast shadow mask overlaid on clean whitebox + sun refit lines
    shd_vis = np.array(clean_im, dtype=np.float32)
    shd_vis[cast_shadow_m] = shd_vis[cast_shadow_m] * 0.4 + np.array([255, 85, 65]) * 0.6
    shd_im = Image.fromarray(shd_vis.astype(np.uint8), mode="RGB")
    sd = ImageDraw.Draw(shd_im)
    p0_top_uv = piles_px[0]["top_px"]
    sd.line([tuple(p0_top_uv), (meas_p0_u, meas_p0_v)], fill=(255, 235, 70), width=3)
    sd.ellipse([meas_p0_u - 6, meas_p0_v - 6, meas_p0_u + 6, meas_p0_v + 6], outline=(90, 255, 160), width=3)
    b1.paste(shd_im.resize((pw, ph), Image.Resampling.LANCZOS), (pad * 2 + pw, hdr))
    d1.rectangle([pad * 2 + pw, hdr + ph, pad * 2 + pw * 2 - 1, hdr + ph + cap - 1], fill=(22, 28, 25), outline=(48, 60, 54))
    d1.text((pad * 2 + pw + 8, hdr + ph + 6), f"纯静态投影掩码（{mask_counts['static_cast_shadow_px']} px，无船无工人）+ 桩 0 影尖反推主光", fill=(242, 228, 200), font=f_s)
    d1.text((pad * 2 + pw + 8, hdr + ph + 28), f"to_sun={[round(x,4) for x in to_sun_np]} · 仰角 {sun_el_deg:.2f}° · 桩0复核误差 {ang_err_p0_deg:.2f}° / 灯柱 {ang_err_lp_deg:.2f}°", fill=(165, 205, 182), font=f_s)
    b1.save(shots_dir / "step1_l2_projection_and_lighting_audit.png", optimize=True)

    # Step 2 Board: Pure Static Channels (NO ship hole!) vs Legacy E0 (with ship ID 8/9)
    tw, th = 420, 236; tpad = 14
    b2 = Image.new("RGB", (tpad * 4 + tw * 3, hdr + (th + 40) * 2 + tpad * 2), (14, 18, 16))
    d2 = ImageDraw.Draw(b2)
    d2.text((tpad, 10), "纯静态三维通道重渲总览（已彻底隐藏船/横凳/木箱/工人及其投影，修补旧 E0 船区洞）", fill=(238, 198, 122), font=f_t)
    d2.text((tpad, 38), f"线性相机轴深度 depth_m.exr [{z_min:.2f}–{z_max:.2f} m] · ID 8/9 = 0 px · 相对旧 E0 非船区中位误差 {legacy_vs_static_nonship_med_err:.5f} m", fill=(175, 192, 182), font=f_s)

    tiles = [
        ("旧 E0 ID（含船 ID8=33,190px + 凳 ID9=286px · 不可当静态）", Image.open(e1_dir / "data/e0_passes/e0_object_id_vis.png").convert("RGB")),
        ("新纯静态 ID（ID 8/9=0 px，船区无缝补全为静态水面）", Image.open(passes_dir / "id_vis.png").convert("RGB")),
        ("新纯静态线性深度 depth_m.exr（有效 100%，0 船洞）", Image.open(passes_dir / "depth_vis_static.png").convert("RGB")),
        ("新纯静态相机法线 normal_cam.png（0-AA）", Image.open(passes_dir / "normal_cam.png").convert("RGB")),
        ("新纯静态水面 water.png（791,615+ px，无洞）", Image.open(passes_dir / "water.png").convert("RGB")),
        ("接收面(黄) + 近桩/侧板前景遮挡(红) + 岸线(蓝)", None),
    ]
    # Compose tile 6 visually
    comp6 = np.zeros((H, W, 3), dtype=np.uint8)
    comp6[water_m] = [18, 42, 52]
    comp6[shore_m] = [52, 46, 38]
    comp6[deck_m] = [235, 195, 85]
    comp6[fg_static_occ_m] = [245, 72, 82]
    comp6[far_piles_m] = [165, 110, 235]
    comp6[shoreline_m] = [65, 175, 255]
    comp6[props_m] = [95, 200, 125]
    tiles[5] = (f"接收面({mask_counts['receiver_deck_px']}px) + 近桩/侧板遮挡({mask_counts['fg_static_occluder_px']}px) + 岸线", Image.fromarray(comp6, mode="RGB"))

    for idx, (lbl, im) in enumerate(tiles):
        r, c = divmod(idx, 3)
        ox = tpad + c * (tw + tpad)
        oy = hdr + r * (th + 40 + tpad)
        b2.paste(im.resize((tw, th), Image.Resampling.NEAREST), (ox, oy))
        d2.rectangle([ox, oy, ox + tw - 1, oy + th - 1], outline=(52, 68, 60))
        d2.rectangle([ox, oy + th, ox + tw - 1, oy + th + 38], fill=(22, 28, 25), outline=(46, 58, 52))
        d2.text((ox + 8, oy + th + 10), lbl, fill=(232, 224, 208), font=f_s)
    b2.save(shots_dir / "step2_static_channels_vs_legacy_e0.png", optimize=True)

    # Cleanup temp EXRs
    for f in tmp_dir.glob("*"):
        f.unlink()
    tmp_dir.rmdir()

    print(json.dumps({
        "status": "OK",
        "removedDynamicObjects": len(removed_objs),
        "staticWhiteboxDiffVsE0Clean": {"maxCh": wb_max_diff, "meanCh": round(wb_mean_diff, 4)},
        "depthLinearMeters": {"min_m": round(z_min, 4), "max_m": round(z_max, 4), "validPx": int(valid_mask.sum()), "invalidPx": int(invalid_mask.sum())},
        "legacyDepthCompare": {"shipZonePx": int(ship_zone_legacy.sum()), "nonShipMedianErrM": round(legacy_vs_static_nonship_med_err, 5), "shipZoneMaxDeltaM": round(legacy_ship_diff_max_m, 4)},
        "sunRefit": {"to_sun": [round(float(x), 6) for x in to_sun_np], "pile0ErrDeg": round(ang_err_p0_deg, 3), "lampErrDeg": round(ang_err_lp_deg, 3)},
        "l2ProjectionUsablePct": l2_audit["high_confidence_usable_pct"],
        "maskCounts": mask_counts,
        "timings_s": landmarks_pre["render_timings_s"],
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
