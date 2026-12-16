#!/usr/bin/env python3
"""
Starfire Experiment E7 (Second Role Reuse) — Step 2:
Renders 60-frame (f000..f059, 24fps, 2.50s) dual-camera F1 painterly actor layers for Role 2
(Dockyard Apron Carpenter) strictly reusing E5 F1 shader & M2/M3 camera/depth/shadow conventions:
  - Cam_E0_Work    : 4-spp straight sRGB RGBA + 0-AA RG16+ID (depthStepM=0.003, pass_index 101..108)
  - Cam_M1_Lookback: 4-spp straight sRGB RGBA + 0-AA RG16+ID + Cycles R0/R1 differential T3 sunvis shadow
  - Fault Trap 2   : 1 frame (Cam_E0_Work f025) with E7_Role2_BronzeMallet deliberately detached +0.14 m
Saves raw full-frame (border-accelerated) RGBA & float Depth/ID arrays into a fast temp dir for Step 3
ROI packing, T3 Work shadow synthesis, dual-camera compositing, co-presence & full audit.

Usage (stock Blender 4.0.2):
  env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 --python exp_harbor_e7/scripts/step2_render_e7_dualcam_f1.py -- \
    --scene ./exp_harbor_e7/scene/scene_e7_second_role.blend \
    --raw-dir /tmp/e7_raw_renders \
    --out-dir ./exp_harbor_e7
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
from mathutils import Vector

IMG_W, IMG_H = 1344, 756
E7_FRAMES = 60
DEPTH_STEP_M = 0.003
LOOKBACK_DECK_ROI = [692, 548, 376, 132]  # exact M1/M2/M3 lookback deck ROI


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
    scene.cycles.seed = 202603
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
    scene.render.film_transparent = True
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0


def set_border_from_px(scene, x0: int, y0: int, w: int, h: int):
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


def compute_char_union_roi(scene, cam_obj, char_objs, pad_px: int = 32):
    """Projects all character vertices across all 60 frames to compute a tight safe union border ROI."""
    deps = bpy.context.evaluated_depsgraph_get()
    umin, vmin = IMG_W, IMG_H
    umax, vmax = 0, 0
    for f in range(0, E7_FRAMES, 3):
        scene.frame_set(f)
        deps.update()
        for o in char_objs:
            eo = o.evaluated_get(deps)
            me = eo.to_mesh()
            mw = eo.matrix_world
            for v in me.vertices:
                co_ndc = world_to_camera_view(scene, cam_obj, mw @ v.co)
                u = co_ndc.x * IMG_W
                vv = (1.0 - co_ndc.y) * IMG_H
                if u < umin:
                    umin = u
                if u > umax:
                    umax = u
                if vv < vmin:
                    vmin = vv
                if vv > vmax:
                    vmax = vv
            eo.to_mesh_clear()
    x0 = max(0, int(math.floor(umin)) - pad_px)
    y0 = max(0, int(math.floor(vmin)) - pad_px)
    x1 = min(IMG_W, int(math.ceil(umax)) + pad_px)
    y1 = min(IMG_H, int(math.ceil(vmax)) + pad_px)
    return [x0, y0, x1 - x0, y1 - y0]


def setup_depth_id_compositor(scene, out_dir_exr: Path):
    vl = scene.view_layers[0]
    vl.use_pass_z = True
    vl.use_pass_object_index = True
    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")
    fo = nt.nodes.new("CompositorNodeOutputFile")
    fo.base_path = str(out_dir_exr)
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
    return fo


def read_exr_r_channel_topdown(exr_path: Path) -> np.ndarray:
    img = bpy.data.images.load(str(exr_path), check_existing=False)
    arr = np.empty(IMG_W * IMG_H * 4, dtype=np.float32)
    img.pixels.foreach_get(arr)
    bpy.data.images.remove(img)
    return arr.reshape((IMG_H, IMG_W, 4))[::-1, :, 0].copy()


def build_sunvis_receiver_mat(name="Mat_E7_SunVisDeck"):
    if name in bpy.data.materials:
        bpy.data.materials.remove(bpy.data.materials[name], do_unlink=True)
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
    diff.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(diff.outputs["BSDF"], out.inputs["Surface"])
    return mat


def render_lookback_t3_sunvis(scene, cam_lb, char_objs, raw_dir: Path):
    """Renders exact M1/M2 Cycles raytraced R0 (static occluders) and R1 (static + Role 2) on E0_Jetty_Deck."""
    sv_dir = raw_dir / "lookback_sunvis"
    sv_dir.mkdir(parents=True, exist_ok=True)

    orig_world_strength = 0.25
    if scene.world and scene.world.use_nodes:
        for n in scene.world.node_tree.nodes:
            if n.type == "BACKGROUND":
                orig_world_strength = n.inputs["Strength"].default_value
                n.inputs["Strength"].default_value = 0.0

    sun = bpy.data.objects["E0_KeySun"]
    orig_sun_energy = sun.data.energy
    orig_sun_color = tuple(sun.data.color)
    orig_sun_angle = sun.data.angle
    sun.data.color = (1.0, 1.0, 1.0)
    sun.data.energy = math.pi / 0.651500
    sun.data.angle = math.radians(3.5)

    deck = bpy.data.objects["E0_Jetty_Deck"]
    orig_deck_mats = list(deck.data.materials)
    sv_mat = build_sunvis_receiver_mat()
    deck.data.materials.clear()
    deck.data.materials.append(sv_mat)

    static_occ_names = {"E0_Near_Piles", "E0_Far_Piles", "E0_Occluder_Props", "E0_Jetty_Fascia", "E0_Shore_Quay"}
    orig_states = {}
    for o in bpy.data.objects:
        if o.type == "MESH":
            orig_states[o.name] = (o.hide_render, o.visible_camera, o.visible_shadow)
            if o.name == "E0_Jetty_Deck":
                o.hide_render = False
                o.visible_camera = True
                o.visible_shadow = True
            elif o.name in static_occ_names:
                o.hide_render = False
                o.visible_camera = False
                o.visible_shadow = True
            else:
                o.hide_render = True

    scene.camera = cam_lb
    scene.use_nodes = False
    set_cycles_common(scene, samples=12, aa_box=False)
    scene.cycles.max_bounces = 1
    scene.cycles.diffuse_bounces = 0
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Raw"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "BW"
    scene.render.image_settings.color_depth = "8"
    set_border_from_px(scene, *LOOKBACK_DECK_ROI)

    scene.frame_set(0)
    scene.render.filepath = str(sv_dir / "R0.png")
    bpy.ops.render.render(write_still=True)

    for o in char_objs:
        o.hide_render = False
        o.visible_camera = False
        o.visible_shadow = True
    for f in range(E7_FRAMES):
        scene.frame_set(f)
        scene.render.filepath = str(sv_dir / f"R1_f{f:03d}.png")
        bpy.ops.render.render(write_still=True)

    for name, (hr, vc, vs) in orig_states.items():
        if name in bpy.data.objects:
            o = bpy.data.objects[name]
            o.hide_render = hr
            o.visible_camera = vc
            o.visible_shadow = vs
    deck.data.materials.clear()
    for m in orig_deck_mats:
        deck.data.materials.append(m)
    bpy.data.materials.remove(sv_mat, do_unlink=True)
    sun.data.energy = orig_sun_energy
    sun.data.color = orig_sun_color
    sun.data.angle = orig_sun_angle
    if scene.world and scene.world.use_nodes:
        for n in scene.world.node_tree.nodes:
            if n.type == "BACKGROUND":
                n.inputs["Strength"].default_value = orig_world_strength


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", type=Path, required=True)
    ap.add_argument("--raw-dir", type=Path, default=Path("/tmp/e7_raw_renders"))
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args(argv)

    t0 = time.perf_counter()
    raw_dir = args.raw_dir.resolve()
    raw_dir.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=str(args.scene.resolve()))
    scene = bpy.context.scene
    cam_wk = bpy.data.objects["Cam_E0_Work"]
    cam_lb = bpy.data.objects["Cam_M1_Lookback"]

    char_objs = sorted(
        [o for o in bpy.data.objects if o.type == "MESH" and (o.name.startswith("E5_Base_") or o.name.startswith("E7_Role2_"))],
        key=lambda x: x.name,
    )
    assert len(char_objs) == 23, f"Expected 17 E5_Base + 6 E7_Role2 = 23 meshes, got {len(char_objs)}"

    for o in bpy.data.objects:
        if o.type == "MESH":
            is_c = o in char_objs
            o.hide_render = not is_c
            if is_c:
                o.visible_camera = True
                o.visible_shadow = False

    cam_rois = {}
    timings = {}

    for cam_key, cam_obj in [("work", cam_wk), ("lookback", cam_lb)]:
        t_c0 = time.perf_counter()
        scene.camera = cam_obj
        roi = compute_char_union_roi(scene, cam_obj, char_objs, pad_px=36)
        cam_rois[cam_key] = roi
        x0, y0, rw, rh = set_border_from_px(scene, *roi)
        cam_rois[cam_key] = [x0, y0, rw, rh]

        rgba_dir = raw_dir / f"{cam_key}_rgba"
        exr_dir = raw_dir / f"{cam_key}_depth_exr"
        rg16_dir = raw_dir / f"{cam_key}_rg16_npy"
        rgba_dir.mkdir(parents=True, exist_ok=True)
        exr_dir.mkdir(parents=True, exist_ok=True)
        rg16_dir.mkdir(parents=True, exist_ok=True)

        # Pass A: 4-spp straight sRGB F1 Beauty RGBA
        scene.use_nodes = False
        set_cycles_common(scene, samples=4, aa_box=False)
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGBA"
        scene.render.image_settings.color_depth = "8"
        for f in range(E7_FRAMES):
            scene.frame_set(f)
            scene.render.filepath = str(rgba_dir / f"f{f:03d}.png")
            bpy.ops.render.render(write_still=True)

        # Pass B: 1-spp BOX 0-AA Depth + Object Index EXR -> immediate packed RG16+ID uint8 .npy
        set_cycles_common(scene, samples=1, aa_box=True)
        setup_depth_id_compositor(scene, exr_dir)
        scene.render.filepath = str(raw_dir / "_dummy_depth.png")
        for f in range(E7_FRAMES):
            scene.frame_set(f)
            bpy.ops.render.render(write_still=False)
            dp = exr_dir / f"depth_{f:04d}.exr"
            ip = exr_dir / f"index_{f:04d}.exr"
            z_full = read_exr_r_channel_topdown(dp)
            id_full = read_exr_r_channel_topdown(ip)
            dp.unlink(missing_ok=True)
            ip.unlink(missing_ok=True)

            z_roi = z_full[y0:y0 + rh, x0:x0 + rw]
            id_roi = id_full[y0:y0 + rh, x0:x0 + rw]
            valid = (id_roi > 0.5) & (z_roi > 0.1) & (z_roi < 190.0)
            u16 = np.where(valid, np.clip(np.rint(z_roi / DEPTH_STEP_M), 1, 65535), 0).astype(np.uint16)
            rg16 = np.zeros((rh, rw, 4), dtype=np.uint8)
            rg16[:, :, 0] = (u16 >> 8).astype(np.uint8)
            rg16[:, :, 1] = (u16 & 0xFF).astype(np.uint8)
            rg16[:, :, 2] = np.where(valid, np.clip(np.rint(id_roi), 0, 255), 0).astype(np.uint8)
            rg16[:, :, 3] = np.where(valid, 255, 0).astype(np.uint8)
            np.save(rg16_dir / f"f{f:03d}.npy", rg16)

        timings[f"{cam_key}_rgba_and_depth_sec"] = round(time.perf_counter() - t_c0, 2)
        print(f"[E7 Step 2] {cam_key} 60f RGBA+RG16 done in {timings[f'{cam_key}_rgba_and_depth_sec']}s, unionROI={cam_rois[cam_key]}", flush=True)

    # Pass C: Cycles raytraced differential T3 sunvis shadow on Cam_M1_Lookback
    t_sv = time.perf_counter()
    render_lookback_t3_sunvis(scene, cam_lb, char_objs, raw_dir)
    timings["lookback_t3_sunvis_sec"] = round(time.perf_counter() - t_sv, 2)
    print(f"[E7 Step 2] Lookback T3 sunvis done in {timings['lookback_t3_sunvis_sec']}s", flush=True)

    # Pass D: Catchable Fault Trap 2 — Detach E7_Role2_BronzeMallet +0.140m along +X at Work f025
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.hide_render = o not in char_objs
            if o in char_objs:
                o.visible_camera = True
                o.visible_shadow = False
    mallet = bpy.data.objects["E7_Role2_BronzeMallet"]
    for v in mallet.data.vertices:
        v.co.x += 0.140
    mallet.data.update()

    fault_dir = raw_dir / "faults"
    fault_dir.mkdir(parents=True, exist_ok=True)
    scene.camera = cam_wk
    scene.use_nodes = False
    set_cycles_common(scene, samples=4, aa_box=False)
    set_border_from_px(scene, *cam_rois["work"])
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.frame_set(25)
    scene.render.filepath = str(fault_dir / "e7_work_f025_mallet_detached_rgba.png")
    bpy.ops.render.render(write_still=True)

    meta = {
        "schema": "starfire.harbor.e7.raw_render_meta.v1",
        "generatedAtUtc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "frames": E7_FRAMES,
        "camUnionRois": cam_rois,
        "lookbackDeckRoi": LOOKBACK_DECK_ROI,
        "timingsSec": timings,
        "totalElapsedSec": round(time.perf_counter() - t0, 2),
    }
    (raw_dir / "raw_render_meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"[E7 Step 2] Finished all raw renders in {meta['totalElapsedSec']}s", flush=True)


if __name__ == "__main__":
    main()
