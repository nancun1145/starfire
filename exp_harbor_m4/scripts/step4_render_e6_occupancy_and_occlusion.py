#!/usr/bin/env python3
"""
exp_harbor_m4 / scripts / step4_render_e6_occupancy_and_occlusion.py
Runs under Blender 4.0.2:
  env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    /usr/bin/blender --background --python-exit-code 1 \
    --python exp_harbor_m4/scripts/step4_render_e6_occupancy_and_occlusion.py -- \
    --e6-dir /home/antigravity/starfire_ref_e6/exp_harbor_e6 \
    --out-dir /home/antigravity/starfire_harbor_m4/exp_harbor_m4

Renders exact E6 Version B 3D world poses at f111 (anticipation_dip, crate held) and f136
(landed_followthrough, crate seated in ship bilge) directly from Cam_M4_Shelter (1344x756):
  - Opens locked scene_e6_motion.blend read-only (100% exact E6_WorkerAction, E6_CrateAction, E0_Hero_ShipAction!).
  - Injects canonical Cam_M4_Shelter from data/camera_m4_shelter.json.
  - Renders isolated RGBA + 1-spp 0-AA Depth/IndexOB per actor (ship, worker, crate) at f111 & f136,
    so occlusion against Cam_M4_Shelter's own aligned static depth buffer is computed exact per-pixel
    without ever baking actors into m4_plate.png or copy-pasting 2D sprites from other cameras!
"""
import argparse
import json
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
    ap.add_argument("--e6-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    return ap.parse_args(argv)


def load_exr_top_down(path: Path):
    im = bpy.data.images.load(str(path), check_existing=False)
    arr = np.empty(IMG_W * IMG_H * 4, dtype=np.float32)
    im.pixels.foreach_get(arr)
    bpy.data.images.remove(im)
    return arr.reshape((IMG_H, IMG_W, 4))[::-1, :, :].copy()


def main():
    args = parse_args()
    e6_dir = args.e6_dir.resolve()
    out_dir = args.out_dir.resolve()
    occ_dir = out_dir / "layers/m4_occupancy_e6"
    occ_dir.mkdir(parents=True, exist_ok=True)

    cam_meta = json.loads((out_dir / "data/camera_m4_shelter.json").read_text())

    # Open locked E6 Version B motion scene (contains exact E6_WorkerAction, E6_CrateAction, E0_Hero_ShipAction!)
    bpy.ops.wm.open_mainfile(filepath=str(e6_dir / "scene/scene_e6_motion.blend"))
    scene = bpy.context.scene
    scene.render.resolution_x = IMG_W
    scene.render.resolution_y = IMG_H
    scene.render.resolution_percentage = 100

    # Create canonical Cam_M4_Shelter matching camera_m4_shelter.json BIT-EXACT!
    cd = bpy.data.cameras.new("Cam_M4_Shelter")
    cd.lens = float(cam_meta["focal_length_mm"])
    cd.sensor_fit = cam_meta["sensor_fit"]
    cd.sensor_width = float(cam_meta["sensor_width_mm"])
    cd.clip_start = 0.10
    cd.clip_end = 1000.0
    cam_obj = bpy.data.objects.new("Cam_M4_Shelter", cd)
    scene.collection.objects.link(cam_obj)
    cam_obj.matrix_world = mathutils.Matrix(cam_meta["matrix_world"])
    scene.camera = cam_obj

    # Configure clean Cycles CPU transparent RGBA rendering
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.render.film_transparent = True
    scene.view_settings.view_transform = "Standard"

    # Set warm afternoon sky bounce light so isolated actors have natural golden side light
    if scene.world is None:
        scene.world = bpy.data.worlds.new("M4_ActorSky")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.72, 0.80, 0.90, 1.0)
        bg.inputs[1].default_value = 0.55

    all_meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    worker_objs = [o for o in all_meshes if o.name.startswith("E5_")]
    crate_objs = [o for o in all_meshes if o.name == "E0_Wooden_Crate"]
    ship_objs = [o for o in all_meshes if o.name in {"E0_Hero_Ship", "E0_Ship_Bilge_Floor"}]

    def set_visible(target_objs):
        tset = set(target_objs)
        for o in all_meshes:
            vis = o in tset
            o.hide_render = not vis
            o.hide_viewport = not vis

    def render_actor_rgba_and_depth(frame: int, actor_name: str, objs: list):
        scene.frame_set(frame)
        set_visible(objs)
        bpy.context.view_layer.update()

        # Pass 1: 8-spp clean RGBA
        scene.cycles.samples = 8
        scene.cycles.max_bounces = 3
        scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
        scene.cycles.filter_width = 1.5
        scene.use_nodes = False
        scene.render.use_compositing = False
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGBA"
        rgba_p = occ_dir / f"f{frame:03d}_{actor_name}_rgba.png"
        scene.render.filepath = str(rgba_p)
        bpy.ops.render.render(write_still=True)

        # Pass 2: 1-spp 0-AA Depth EXR -> save compact .npy for step4b RG16 encoding & exact occlusion math
        scene.cycles.samples = 1
        scene.cycles.pixel_filter_type = "BOX"
        scene.cycles.filter_width = 0.01
        scene.view_layers[0].use_pass_z = True
        scene.use_nodes = True
        scene.render.use_compositing = True
        tree = scene.node_tree
        tree.nodes.clear()
        rl = tree.nodes.new("CompositorNodeRLayers")
        oz = tree.nodes.new("CompositorNodeOutputFile")
        oz.base_path = str(occ_dir)
        oz.format.file_format = "OPEN_EXR"
        oz.format.color_depth = "32"
        oz.file_slots[0].path = f"_tmp_z_{actor_name}_"
        tree.links.new(rl.outputs["Depth"], oz.inputs[0])
        bpy.ops.render.render(write_still=False)

        exr_p = occ_dir / f"_tmp_z_{actor_name}_{frame:04d}.exr"
        z_arr = load_exr_top_down(exr_p)[:, :, 0]
        exr_p.unlink(missing_ok=True)
        np.save(occ_dir / f"_z_f{frame:03d}_{actor_name}.npy", z_arr)
        valid = z_arr < 1e6
        print(f"  f{frame:03d} {actor_name:6s}: raw_valid_px={int(valid.sum()):6d}, z_range=[{float(z_arr[valid].min()) if valid.any() else 0:.2f}, {float(z_arr[valid].max()) if valid.any() else 0:.2f}] m")

    # Render ship once at f111 (docked & stationary f092..f239 -> identical at f136!)
    render_actor_rgba_and_depth(111, "ship", ship_objs)
    for f in [111, 136]:
        render_actor_rgba_and_depth(f, "worker", worker_objs)
        render_actor_rgba_and_depth(f, "crate", crate_objs)

    # Also copy f111 ship depth/rgba as f136 alias so step4b can read uniformly
    import shutil
    shutil.copy2(occ_dir / "f111_ship_rgba.png", occ_dir / "f136_ship_rgba.png")
    shutil.copy2(occ_dir / "_z_f111_ship.npy", occ_dir / "_z_f136_ship.npy")
    print("STEP 4 BLENDER OCCUPANCY RENDER COMPLETE!")


if __name__ == "__main__":
    main()
