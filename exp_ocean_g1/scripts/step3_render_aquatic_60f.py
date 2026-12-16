#!/usr/bin/env python3
"""
Starfire Experiment G1 — Step 3:
Renders 60 frames (f000..f059, 2.50s @ 24fps) of the 14-bone Non-Humanoid Aquatic Carrier +
Bioluminescent Cargo Pod in Cam_G1_OceanHarbor:
  - Pass A: 60f 4-spp Straight sRGB RGBA (Deep-Sea F1 shader with exponential depth fog & pure aquatic cyan biolum)
  - Trap 1: f038 rendered with G1_WarmLeakEnabled=1.0 (injects terrestrial orange-amber warm glow -> triggers warm_pct > 0% FAIL_REJECT!)
  - Pass B: 60f 1-spp 0-AA Depth + IndexOB (111..115 carrier, 201 cargo pod, depthStepM=0.003m)
  - Pass C: 60f 6-spp Soft Overhead Underwater Diffused Seabed/Platform Shadow (R0 + R1_f000..f059; broad 26-deg scattering cone,
            NO sharp land sun shadow — further height-attenuated and softened in Step 4 compositing!)

Usage (stock Blender 4.0.2):
  env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 \
    --python exp_ocean_g1/scripts/step3_render_aquatic_60f.py -- \
    --scene exp_ocean_g1/scene/scene_g1_ocean_harbor.blend \
    --raw-dir /tmp/g1_raw_renders \
    --out-dir exp_ocean_g1
"""

import argparse
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view

IMG_W, IMG_H = 1344, 756
N_FRAMES = 60
DEPTH_STEP_M = 0.003
DOCK_EVENT_FRAME = 38


def set_cycles_common(scene, samples: int, aa_box: bool = False):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 0
    scene.cycles.glossy_bounces = 0
    scene.cycles.transmission_bounces = 0
    scene.cycles.volume_bounces = 0
    scene.cycles.transparent_max_bounces = 4
    scene.cycles.seed = 202607
    scene.cycles.use_animated_seed = False
    if aa_box:
        scene.cycles.pixel_filter_type = "BOX"
        scene.cycles.filter_width = 0.01
    else:
        scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
        scene.cycles.filter_width = 1.5
    scene.render.resolution_x = IMG_W
    scene.render.resolution_y = IMG_H
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0


def set_border_px(scene, x0: int, y0: int, w: int, h: int):
    x0 = max(0, min(IMG_W - 2, x0))
    y0 = max(0, min(IMG_H - 2, y0))
    x1 = max(x0 + 2, min(IMG_W, x0 + w))
    y1 = max(y0 + 2, min(IMG_H, y0 + h))
    scene.render.use_border = True
    scene.render.use_crop_to_border = False
    scene.render.border_min_x = x0 / IMG_W
    scene.render.border_max_x = x1 / IMG_W
    scene.render.border_min_y = (IMG_H - y1) / IMG_H
    scene.render.border_max_y = (IMG_H - y0) / IMG_H
    return [x0, y0, x1 - x0, y1 - y0]


def compute_actor_union_roi(scene, cam_obj, actor_objs, pad_px: int = 36):
    deps = bpy.context.evaluated_depsgraph_get()
    umin, vmin, umax, vmax = IMG_W, IMG_H, 0, 0
    for f in range(0, N_FRAMES, 2):
        scene.frame_set(f)
        deps.update()
        for o in actor_objs:
            eo = o.evaluated_get(deps)
            me = eo.to_mesh()
            mw = eo.matrix_world
            for v in me.vertices:
                ndc = world_to_camera_view(scene, cam_obj, mw @ v.co)
                if ndc.z > 0.1:
                    u = ndc.x * IMG_W
                    vv = (1.0 - ndc.y) * IMG_H
                    umin = min(umin, u); umax = max(umax, u)
                    vmin = min(vmin, vv); vmax = max(vmax, vv)
            eo.to_mesh_clear()
    x0 = max(0, int(math.floor(umin)) - pad_px)
    y0 = max(0, int(math.floor(vmin)) - pad_px)
    x1 = min(IMG_W, int(math.ceil(umax)) + pad_px)
    y1 = min(IMG_H, int(math.ceil(vmax)) + pad_px)
    return [x0, y0, x1 - x0, y1 - y0]


def set_warm_leak_flag(val: float):
    for m in bpy.data.materials:
        if m.use_nodes:
            n = m.node_tree.nodes.get("G1_WarmLeakEnabled")
            if n is not None:
                n.outputs[0].default_value = float(val)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", type=Path, required=True)
    ap.add_argument("--raw-dir", type=Path, default=Path("/tmp/g1_raw_renders"))
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--trap1-only", action="store_true")
    args = ap.parse_args(argv)

    t0 = time.perf_counter()
    raw_dir = args.raw_dir.resolve()
    out_dir = args.out_dir.resolve()
    rgba_dir = raw_dir / "actor_rgba"
    geo_dir = raw_dir / "actor_geo"
    sh_dir = raw_dir / "shadow_r01"
    for d in (rgba_dir, geo_dir, sh_dir):
        d.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=str(args.scene.resolve()))
    scene = bpy.context.scene
    cam_main = bpy.data.objects["Cam_G1_OceanHarbor"]
    scene.camera = cam_main

    actor_objs = [o for o in bpy.data.objects if o.type == "MESH" and (o.name.startswith("G1_Swimmer_") or o.name == "G1_Biolum_CargoPod")]
    actor_names = {o.name for o in actor_objs}
    orig_vis = {o.name: (o.hide_viewport, o.hide_render, o.visible_camera, o.visible_shadow) for o in bpy.data.objects if o.type == "MESH"}

    # Show ONLY aquatic carrier + cargo pod for RGBA & Depth/ID passes
    for o in bpy.data.objects:
        if o.type == "MESH":
            if o.name in actor_names:
                o.hide_viewport = False
                o.hide_render = False
                o.visible_camera = True
                o.visible_shadow = True
            else:
                o.hide_render = True

    roi = compute_actor_union_roi(scene, cam_main, actor_objs, pad_px=40)
    set_border_px(scene, *roi)

    # --- PASS A: 60f 4-spp Straight sRGB RGBA (pure aquatic F1, warm leak = 0.0) ---
    set_warm_leak_flag(0.0)
    set_cycles_common(scene, samples=4, aa_box=False)
    scene.render.film_transparent = True
    scene.use_nodes = False
    scene.render.use_compositing = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    if not args.trap1_only:
        t_rgba0 = time.perf_counter()
        for f in range(N_FRAMES):
            scene.frame_set(f)
            scene.render.filepath = str(rgba_dir / f"f{f:03d}.png")
            bpy.ops.render.render(write_still=True)
        t_rgba = time.perf_counter() - t_rgba0

    # --- FAULT TRAP 1: ocean_warm_color_leak on f038 (G1_WarmLeakEnabled = 1.0) ---
    set_warm_leak_flag(1.0)
    scene.frame_set(DOCK_EVENT_FRAME)
    scene.render.filepath = str(raw_dir / "trap1_ocean_warm_leak_f038.png")
    bpy.ops.render.render(write_still=True)
    set_warm_leak_flag(0.0)
    if args.trap1_only:
        print(f"[TRAP1 ONLY] rendered trap1_ocean_warm_leak_f038.png in {time.perf_counter() - t0:.2f}s")
        return

    # --- PASS B: 60f 1-spp 0-AA Depth + IndexOB ---
    set_cycles_common(scene, samples=1, aa_box=True)
    scene.render.film_transparent = True
    vl = scene.view_layers[0]
    vl.use_pass_z = True
    vl.use_pass_object_index = True
    scene.use_nodes = True
    scene.render.use_compositing = True
    nt = scene.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")
    fo = nt.nodes.new("CompositorNodeOutputFile")
    fo.base_path = str(geo_dir)
    fo.format.file_format = "OPEN_EXR"
    fo.format.color_depth = "32"
    fo.format.color_mode = "RGB"
    fo.file_slots.clear()
    fo.file_slots.new("depth_")
    fo.file_slots.new("index_")
    fo.file_slots[0].path = "depth_"
    fo.file_slots[1].path = "index_"
    nt.links.new(rl.outputs["Depth"], fo.inputs[0])
    nt.links.new(rl.outputs["IndexOB"], fo.inputs[1])

    def read_exr_r(p: Path):
        im = bpy.data.images.load(str(p), check_existing=False)
        arr = np.empty(IMG_W * IMG_H * 4, dtype=np.float32)
        im.pixels.foreach_get(arr)
        bpy.data.images.remove(im)
        return arr.reshape((IMG_H, IMG_W, 4))[::-1, :, 0].copy()

    x0, y0, rw, rh = roi
    rg16_stack = np.zeros((N_FRAMES, rh, rw, 3), dtype=np.uint8)
    t_geo0 = time.perf_counter()
    for f in range(N_FRAMES):
        scene.frame_set(f)
        scene.render.filepath = str(geo_dir / "_dummy.png")
        bpy.ops.render.render(write_still=False)
        zp = geo_dir / f"depth_{f:04d}.exr"
        ip = geo_dir / f"index_{f:04d}.exr"
        z_arr = read_exr_r(zp)[y0:y0 + rh, x0:x0 + rw]
        i_arr = np.rint(read_exr_r(ip)[y0:y0 + rh, x0:x0 + rw]).astype(np.int32)
        zp.unlink(missing_ok=True)
        ip.unlink(missing_ok=True)
        valid = np.isfinite(z_arr) & (z_arr > 0.0) & (z_arr < 1e6) & (i_arr > 0)
        q = np.where(valid, np.clip(np.rint(z_arr / DEPTH_STEP_M), 1, 65534), 65535).astype(np.uint16)
        rg16_stack[f, :, :, 0] = (q >> 8).astype(np.uint8)
        rg16_stack[f, :, :, 1] = (q & 0xFF).astype(np.uint8)
        rg16_stack[f, :, :, 2] = np.where(valid, np.clip(i_arr, 0, 255), 0).astype(np.uint8)
    (geo_dir / "_dummy.png").unlink(missing_ok=True)
    np.save(raw_dir / "actor_rg16_roi_stack.npy", rg16_stack)
    t_geo = time.perf_counter() - t_geo0

    # --- PASS C: 60f 6-spp Soft Overhead Underwater Diffused Seabed/Platform Shadow ---
    # Broad 28-deg underwater scattering cone -> naturally soft seabed shadow (zero sharp land sun edge!)
    recv_names = {"G1_Basalt_Trench", "G1_Mooring_Platform"}
    static_occ_names = {"G1_Foreground_Coral_Arch", "G1_Floating_Pylons"}
    sv_mat = bpy.data.materials.new("_G1_ShadowRecv")
    sv_mat.use_nodes = True
    snt = sv_mat.node_tree
    snt.nodes.clear()
    sd = snt.nodes.new("ShaderNodeBsdfDiffuse")
    sd.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    so = snt.nodes.new("ShaderNodeOutputMaterial")
    snt.links.new(sd.outputs["BSDF"], so.inputs["Surface"])

    sun = bpy.data.objects["G1_OceanSurfaceKey"]
    sun.data.color = (1.0, 1.0, 1.0)
    sun.data.energy = 3.2
    sun.data.angle = math.radians(28.0)  # wide diffused underwater overhead scattering cone!
    for ln in ("G1_DockBiolumLight", "G1_ChannelVentLight"):
        if ln in bpy.data.objects:
            bpy.data.objects[ln].hide_render = True
    if scene.world and scene.world.use_nodes:
        for n in scene.world.node_tree.nodes:
            if n.type == "BACKGROUND":
                n.inputs["Strength"].default_value = 0.0

    for o in bpy.data.objects:
        if o.type == "MESH":
            if o.name in recv_names:
                o.hide_render = False
                o.visible_camera = True
                o.visible_shadow = True
            elif o.name in static_occ_names:
                o.hide_render = False
                o.visible_camera = False
                o.visible_shadow = True
            else:
                o.hide_render = True

    scene.view_layers[0].material_override = sv_mat
    set_cycles_common(scene, samples=4, aa_box=False)
    scene.cycles.max_bounces = 1
    scene.cycles.diffuse_bounces = 0
    scene.render.film_transparent = False
    scene.use_nodes = False
    scene.render.use_compositing = False
    scene.view_settings.view_transform = "Raw"
    scene.render.image_settings.color_mode = "BW"
    scene.render.image_settings.color_depth = "8"

    # Shadow ROI spans lower seabed/platform band under swimming lane
    sh_roi = [max(0, roi[0] - 40), max(0, roi[1] + int(roi[3] * 0.25)), min(IMG_W - max(0, roi[0] - 40), roi[2] + 80), min(IMG_H - max(0, roi[1] + int(roi[3] * 0.25)), IMG_H - max(0, roi[1] + int(roi[3] * 0.25)))]
    set_border_px(scene, *sh_roi)

    t_sh0 = time.perf_counter()
    scene.frame_set(0)
    scene.render.filepath = str(sh_dir / "R0.png")
    bpy.ops.render.render(write_still=True)

    for o in actor_objs:
        o.hide_render = False
        o.visible_camera = False
        o.visible_shadow = True
    for f in range(N_FRAMES):
        scene.frame_set(f)
        scene.render.filepath = str(sh_dir / f"R1_f{f:03d}.png")
        bpy.ops.render.render(write_still=True)
    t_sh = time.perf_counter() - t_sh0

    meta = {
        "schema": "starfire.ocean.g1.render_step3.v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "actor_union_roi_xywh": roi,
        "shadow_roi_xywh": sh_roi,
        "timings_sec": {
            "actor_rgba_60f_4spp": round(t_rgba, 2),
            "actor_geo_60f_0aa_1spp": round(t_geo, 2),
            "shadow_r01_60f_6spp": round(t_sh, 2),
        },
    }
    (out_dir / "data/g1_step3_render_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
