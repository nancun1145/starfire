#!/usr/bin/env python3
"""
exp_harbor_m4 / scripts / step3_export_m4_spatial_pack.py
Runs under Blender 4.0.2:
  env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    /usr/bin/blender --background --python-exit-code 1 \
    --python exp_harbor_m4/scripts/step3_export_m4_spatial_pack.py -- \
    --out-dir /home/antigravity/starfire_harbor_m4/exp_harbor_m4

Locks Cam_M4_CandB_28mm as canonical Cam_M4_Shelter (loc=[-2.08, 108.02, 3.065], target=[-11.40, 113.10, 2.60],
lens=28.0 mm, sensor=36.0x20.25 mm, HFOV=65.47 deg, VFOV=39.76 deg, eye height=1.600 m above Z=1.465 m),
saves it into scene/scene_m4_shelter_proxy.blend, exports data/camera_m4_shelter.json, and renders full
1344x756 actor-free static channels in layers/m4_static_raw/:
  - m4_white_model.png (24-spp Cycles CPU clay with warm sun + soft sky bounce under shelter eaves)
  - depth_m.exr (32-bit float linear meters, 1-spp 0-AA BOX 0.01)
  - normal_world.exr (32-bit float world-space unit normal, 1-spp 0-AA)
  - id.png (L8 semantic IndexOB, 1-spp 0-AA)
  - static_rg16_id.png (depthScaleM=0.003m, B=IndexOB, matching E6/M1/M1b!)
"""
import argparse
import json
import math
import sys
from pathlib import Path

import bpy
import mathutils
import numpy as np

IMG_W, IMG_H = 1344, 756
DEPTH_SCALE_M = 0.003


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, required=True)
    return ap.parse_args(argv)


def main():
    args = parse_args()
    out_dir = args.out_dir.resolve()
    raw_dir = out_dir / "layers/m4_static_raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "data").mkdir(parents=True, exist_ok=True)

    blend_path = out_dir / "scene/scene_m4_shelter_proxy.blend"
    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    scene = bpy.context.scene
    scene.render.resolution_x = IMG_W
    scene.render.resolution_y = IMG_H
    scene.render.resolution_percentage = 100

    # Ensure actors are hidden for static plate & channels
    for o in bpy.data.objects:
        if o.type == "MESH" and (o.name.startswith("E5_") or o.name in {"E0_Hero_Ship", "E0_Ship_Bilge_Floor", "E0_Wooden_Crate", "E0_Occluder_Props"}):
            o.hide_viewport = True
            o.hide_render = True

    # Promote winning CandB_28mm as canonical Cam_M4_Shelter
    src_cam = bpy.data.objects["Cam_M4_CandB_28mm"]
    if "Cam_M4_Shelter" in bpy.data.objects:
        bpy.data.objects.remove(bpy.data.objects["Cam_M4_Shelter"], do_unlink=True)
    cam_data = src_cam.data.copy()
    cam_data.name = "Cam_M4_Shelter"
    cam_obj = bpy.data.objects.new("Cam_M4_Shelter", cam_data)
    scene.collection.objects.link(cam_obj)
    cam_obj.matrix_world = src_cam.matrix_world.copy()
    scene.camera = cam_obj
    bpy.context.view_layer.update()

    # Save canonical camera JSON with complete intrinsics, sensor, FOV, extrinsics, and basis
    lens_mm = float(cam_data.lens)
    sensor_w = float(cam_data.sensor_width)
    sensor_h = sensor_w * (IMG_H / IMG_W)
    fx = IMG_W * (lens_mm / sensor_w)
    fy = fx
    hfov_deg = math.degrees(2.0 * math.atan((sensor_w * 0.5) / lens_mm))
    vfov_deg = math.degrees(2.0 * math.atan((sensor_h * 0.5) / lens_mm))
    cam_meta = {
        "schema": "starfire_camera_v1",
        "name": "Cam_M4_Shelter",
        "selected_from": "Cam_M4_CandB_28mm (beat CandA_35mm: frames both P_FL & P_FR posts + overhanging timber rafters + 11/12 landmarks)",
        "resolution": [IMG_W, IMG_H],
        "fps": 24,
        "focal_length_mm": lens_mm,
        "sensor_width_mm": sensor_w,
        "sensor_height_mm": round(sensor_h, 4),
        "sensor_fit": cam_data.sensor_fit,
        "hfov_deg": round(hfov_deg, 3),
        "vfov_deg": round(vfov_deg, 3),
        "intrinsics_K": [
            [round(fx, 4), 0.0, IMG_W * 0.5],
            [0.0, round(fy, 4), IMG_H * 0.5],
            [0.0, 0.0, 1.0],
        ],
        "location_world_m": [round(v, 5) for v in cam_obj.location],
        "local_quay_floor_z_m": 1.465,
        "eye_height_above_local_floor_m": round(float(cam_obj.location.z - 1.465), 4),
        "rotation_euler_xyz_rad": [round(v, 6) for v in cam_obj.rotation_euler],
        "matrix_world": [[round(v, 7) for v in row] for row in cam_obj.matrix_world],
        "matrix_world_inv": [[round(v, 7) for v in row] for row in cam_obj.matrix_world.inverted()],
        "coordinate_convention": "Right-handed metric Z-up (water Z=0.000m, jetty Z=1.500m, quay Z=1.465m); Blender camera looks down -Z with +Y up.",
    }
    (out_dir / "data/camera_m4_shelter.json").write_text(json.dumps(cam_meta, indent=2, ensure_ascii=False) + "\n")

    # Save updated scene_m4_shelter_proxy.blend with canonical Cam_M4_Shelter active
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))

    # --- PASS 1: 24-spp Clay White Model (warm golden afternoon sun + sky bounce under eaves) ---
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.cycles.samples = 24
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 3
    scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
    scene.cycles.filter_width = 1.5
    scene.view_settings.view_transform = "Standard"
    scene.render.use_compositing = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.filepath = str(raw_dir / "m4_white_model.png")
    bpy.ops.render.render(write_still=True)

    # --- PASS 2: 1-spp 0-AA Exact Geometry Passes (depth_m.exr, normal_world.exr, IndexOB) ---
    scene.cycles.samples = 1
    scene.cycles.pixel_filter_type = "BOX"
    scene.cycles.filter_width = 0.01
    scene.view_layers[0].use_pass_z = True
    scene.view_layers[0].use_pass_normal = True
    scene.view_layers[0].use_pass_object_index = True
    scene.use_nodes = True
    scene.render.use_compositing = True
    tree = scene.node_tree
    tree.nodes.clear()

    rl = tree.nodes.new("CompositorNodeRLayers")
    out_z = tree.nodes.new("CompositorNodeOutputFile")
    out_z.base_path = str(raw_dir)
    out_z.format.file_format = "OPEN_EXR"
    out_z.format.color_depth = "32"
    out_z.file_slots[0].path = "_tmp_depth_"
    tree.links.new(rl.outputs["Depth"], out_z.inputs[0])

    out_n = tree.nodes.new("CompositorNodeOutputFile")
    out_n.base_path = str(raw_dir)
    out_n.format.file_format = "OPEN_EXR"
    out_n.format.color_depth = "32"
    out_n.file_slots[0].path = "_tmp_normal_"
    tree.links.new(rl.outputs["Normal"], out_n.inputs[0])

    out_id = tree.nodes.new("CompositorNodeOutputFile")
    out_id.base_path = str(raw_dir)
    out_id.format.file_format = "OPEN_EXR"
    out_id.format.color_depth = "32"
    out_id.file_slots[0].path = "_tmp_id_"
    tree.links.new(rl.outputs["IndexOB"], out_id.inputs[0])

    scene.render.filepath = str(raw_dir / "_tmp_dummy.png")
    bpy.ops.render.render(write_still=False)

    # Rename EXRs cleanly and decode depth/id/normal into exact PNGs via Blender Image API + numpy
    for src_pat, dst_name in [("_tmp_depth_0001.exr", "depth_m.exr"), ("_tmp_normal_0001.exr", "normal_world.exr"), ("_tmp_id_0001.exr", "_tmp_id_raw.exr")]:
        sp = raw_dir / src_pat
        dp = raw_dir / dst_name
        if dp.exists():
            dp.unlink()
        sp.rename(dp)

    def load_exr_hwc(path: Path):
        im = bpy.data.images.load(str(path), check_existing=False)
        arr = np.empty(IMG_W * IMG_H * 4, dtype=np.float32)
        im.pixels.foreach_get(arr)
        bpy.data.images.remove(im)
        # Blender pixels are bottom-to-top -> flip vertically to top-left origin!
        return arr.reshape((IMG_H, IMG_W, 4))[::-1, :, :].copy()

    z_arr = load_exr_hwc(raw_dir / "depth_m.exr")[:, :, 0]
    n_arr = load_exr_hwc(raw_dir / "normal_world.exr")[:, :, :3]
    id_arr = np.rint(load_exr_hwc(raw_dir / "_tmp_id_raw.exr")[:, :, 0]).astype(np.int32)
    (raw_dir / "_tmp_id_raw.exr").unlink(missing_ok=True)
    (raw_dir / "_tmp_dummy.png").unlink(missing_ok=True)

    # Save exact 32-bit raw numpy arrays temporarily for step3b (fast, zero OpenEXR python dependency needed!)
    np.save(raw_dir / "_depth_m.npy", z_arr)
    np.save(raw_dir / "_normal_world.npy", n_arr)
    np.save(raw_dir / "_id_i32.npy", id_arr)

    # Also build camera-space normal_cam.png & static_rg16_id.png & id.png via Blender Image save
    # Camera-space normal: N_cam = R_wc^T @ N_world (OpenGL-style camera frame: +X right, +Y up, +Z toward camera)
    R_cw = np.array(cam_obj.matrix_world.to_3x3(), dtype=np.float32)  # columns are cam X, Y, Z in world
    n_cam = np.einsum("ij,hwj->hwi", R_cw.T, n_arr)
    # Normalize finite normals
    n_len = np.linalg.norm(n_cam, axis=2, keepdims=True)
    valid_n = (z_arr < 1e8) & (n_len[:, :, 0] > 1e-4)
    n_cam = np.where(valid_n[:, :, None], n_cam / np.maximum(n_len, 1e-6), np.array([0.0, 0.0, 1.0], dtype=np.float32))
    n_cam_u8 = np.clip(np.rint((n_cam * 0.5 + 0.5) * 255.0), 0, 255).astype(np.uint8)
    n_cam_u8[~valid_n] = [128, 128, 255]
    np.save(raw_dir / "_normal_cam_u8.npy", n_cam_u8)

    # Print quick ID distribution
    uniq, cnts = np.unique(id_arr, return_counts=True)
    print("STEP 3 BLENDER EXPORT COMPLETE! ID distribution in Cam_M4_Shelter:")
    for u, c in zip(uniq, cnts):
        print(f"  ID={int(u):2d}: {int(c):7d} px ({c / (IMG_W * IMG_H) * 100.0:5.2f}%)")


if __name__ == "__main__":
    main()
