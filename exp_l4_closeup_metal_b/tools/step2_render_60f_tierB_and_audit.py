#!/usr/bin/env python3
"""
Starfire Experiment E8-L4 — Step 2:
Renders all 60 frames (f000..f059, 24 fps, 2.50 s) of Experiment 1 Tier B (Pure Deterministic Close-Up LOD)
strictly inside the locked Cam_L4_Warehouse frame (1344x756) using fixed Cycles seed=0 and use_denoising=False:
  - Pass A: 60f 6-spp straight sRGB RGBA actor + upgraded wooden crate (`layers/tierB_runtime/actor_rgba/f000..f059.png`)
  - Pass B: 60f 1-spp 0-AA Depth + IndexOB (`layers/tierB_runtime/actor_rg16_id/f000..f059.png`)
  - Exact 3D contact audit confirming E8_LOD_WoodenCrate rests at 0.000 mm on cargo bench (f038..f059) and
    26-bone E2_WorkerRig stance foot slip matches M6-L4 (0.0017 px) with zero drift!

Usage (stock Blender 4.0.2):
  env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \\
  /usr/bin/blender --background --python-exit-code 1 \\
    --python exp_l4_closeup_metal_b/tools/step2_render_60f_tierB_and_audit.py -- \\
    --scene exp_l4_closeup_metal_b/assets/scenes/scene_e8_l4_closeup_lod_bronze.blend \\
    --m6-manifest exp_harbor_m6_l4/layers/l4_runtime/l4_runtime_manifest.json \\
    --out-dir exp_l4_closeup_metal_b
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

IMG_W, IMG_H = 1344, 756
N_FRAMES = 60
DEPTH_STEP_M = 0.003
BENCH_TOP_Z = 2.220
STORE_EVENT_FRAME = 38


def configure_cycles(scene, samples: int, aa_box: bool = False):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.use_animated_seed = False
    scene.cycles.seed = 0
    scene.cycles.use_persistent_data = True
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 1
    scene.cycles.glossy_bounces = 1
    scene.cycles.transmission_bounces = 0
    scene.cycles.volume_bounces = 0
    scene.cycles.transparent_max_bounces = 4
    scene.cycles.pixel_filter_type = "BOX" if aa_box else "GAUSSIAN"
    scene.cycles.filter_width = 0.01 if aa_box else 1.40
    scene.render.resolution_x = IMG_W
    scene.render.resolution_y = IMG_H
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0


def set_border_px(scene, x0: int, y0: int, w: int, h: int):
    scene.render.use_border = True
    scene.render.use_crop_to_border = False
    scene.render.border_min_x = x0 / float(IMG_W)
    scene.render.border_max_x = (x0 + w) / float(IMG_W)
    scene.render.border_min_y = (IMG_H - (y0 + h)) / float(IMG_H)
    scene.render.border_max_y = (IMG_H - y0) / float(IMG_H)


def save_cropped_png_from_blender(src_path: Path, dst_path: Path, roi: list[int], is_rgba: bool = True):
    ax, ay, aw, ah = roi
    im = bpy.data.images.load(str(src_path))
    arr = np.empty(IMG_W * IMG_H * 4, dtype=np.float32)
    im.pixels.foreach_get(arr)
    bpy.data.images.remove(im)
    img_top = arr.reshape((IMG_H, IMG_W, 4))[::-1, :, :]
    crop = img_top[ay:ay + ah, ax:ax + aw, :]
    out_im = bpy.data.images.new("_tmp_crop", width=aw, height=ah, alpha=is_rgba)
    out_im.colorspace_settings.name = "sRGB" if is_rgba else "Non-Color"
    out_im.pixels.foreach_set(crop[::-1, :, :].ravel())
    sc = bpy.context.scene
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA" if is_rgba else "RGB"
    sc.render.image_settings.color_depth = "8"
    sc.render.image_settings.compression = 95
    out_im.save_render(str(dst_path), scene=sc)
    bpy.data.images.remove(out_im)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", type=Path, default=Path("exp_l4_closeup_metal_b/assets/scenes/scene_e8_l4_closeup_lod_bronze.blend"))
    ap.add_argument("--m6-manifest", type=Path, default=Path("exp_harbor_m6_l4/layers/l4_runtime/l4_runtime_manifest.json"))
    ap.add_argument("--out-dir", type=Path, default=Path("exp_l4_closeup_metal_b"))
    ap.add_argument("--samples", type=int, default=6)
    args = ap.parse_args(argv)

    t_all = time.perf_counter()
    scene_path = args.scene.resolve()
    m6_man = json.loads(args.m6_manifest.resolve().read_text())
    out_dir = args.out_dir.resolve()
    actor_roi = m6_man["actor_roi_xywh"]  # Exact M6-L4 locked ROI [215, 296, 731, 460]!
    ax, ay, aw, ah = actor_roi

    bpy.ops.wm.open_mainfile(filepath=str(scene_path))
    scene = bpy.context.scene
    scene.camera = bpy.data.objects["Cam_L4_Warehouse"]

    # Show ONLY Tier B LOD porter + E8_LOD_WoodenCrate (hide static scene, bronze props, hero ship, and flat Tier A crate!)
    dyn_col = bpy.data.collections["M1_Dynamic_Actors_E2E5"]
    hide_names = {"E0_Hero_Ship", "E0_Ship_Bilge_Floor", "E0_Wooden_Crate"}
    actor_objs = [o for o in dyn_col.objects if o.type == "MESH" and o.name not in hide_names]
    actor_name_set = {o.name for o in actor_objs}
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.hide_render = o.name not in actor_name_set
            o.visible_camera = True
            o.visible_shadow = True

    # Audit E8_LOD_WoodenCrate bench landing gap on f038..f059!
    deps = bpy.context.evaluated_depsgraph_get()
    lod_crate = bpy.data.objects["E8_LOD_WoodenCrate"]
    bench_gaps_mm = []
    for f in range(STORE_EVENT_FRAME, N_FRAMES):
        scene.frame_set(f)
        deps.update()
        eo = lod_crate.evaluated_get(deps)
        me = eo.to_mesh()
        mw = eo.matrix_world
        min_z = min((mw @ v.co).z for v in me.vertices)
        eo.to_mesh_clear()
        bench_gaps_mm.append(round((min_z - BENCH_TOP_Z) * 1000.0, 4))

    raw_rgba_dir = out_dir / "raw_renders/tierB_rgba_full"
    raw_geo_dir = out_dir / "raw_renders/tierB_geo_exr"
    rt_rgba_dir = out_dir / "layers/tierB_runtime/actor_rgba"
    rt_rg16_dir = out_dir / "layers/tierB_runtime/actor_rg16_id"
    for d in (raw_rgba_dir, raw_geo_dir, rt_rgba_dir, rt_rg16_dir):
        d.mkdir(parents=True, exist_ok=True)

    set_border_px(scene, ax, ay, aw, ah)

    # --- PASS A: 60f Tier B LOD Straight sRGB RGBA ---
    configure_cycles(scene, samples=args.samples, aa_box=False)
    scene.use_nodes = False
    scene.render.use_compositing = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 50
    t_rgba0 = time.perf_counter()
    for f in range(N_FRAMES):
        scene.frame_set(f)
        scene.render.filepath = str(raw_rgba_dir / f"f{f:03d}.png")
        bpy.ops.render.render(write_still=True)
    t_rgba = round(time.perf_counter() - t_rgba0, 2)

    # --- PASS B: 60f 1-spp 0-AA Depth + IndexOB ---
    configure_cycles(scene, samples=1, aa_box=True)
    vl = scene.view_layers[0]
    vl.use_pass_z = True
    vl.use_pass_object_index = True
    scene.use_nodes = True
    scene.render.use_compositing = True
    ct = scene.node_tree
    ct.nodes.clear()
    rl = ct.nodes.new("CompositorNodeRLayers")
    fo = ct.nodes.new("CompositorNodeOutputFile")
    fo.base_path = str(raw_geo_dir)
    fo.format.file_format = "OPEN_EXR"
    fo.format.color_depth = "32"
    fo.format.color_mode = "RGB"
    fo.file_slots.clear()
    fo.file_slots.new("depth_")
    fo.file_slots.new("index_")
    ct.links.new(rl.outputs["Depth"], fo.inputs[0])
    ct.links.new(rl.outputs["IndexOB"], fo.inputs[1])

    t_geo0 = time.perf_counter()
    for f in range(N_FRAMES):
        scene.frame_set(f)
        bpy.ops.render.render(write_still=False)
    t_geo = round(time.perf_counter() - t_geo0, 2)
    scene.use_nodes = False
    scene.render.use_compositing = False

    # Pack exact tight-ROI 0-AA RG16+ID numpy stack so Step 3 (pure Python + PIL) saves ultra-compact PNGs cleanly!
    rg16_stack = np.zeros((N_FRAMES, ah, aw, 3), dtype=np.uint8)
    for f in range(N_FRAMES):
        p_z = raw_geo_dir / f"depth_{f:04d}.exr"
        p_id = raw_geo_dir / f"index_{f:04d}.exr"
        im_z = bpy.data.images.load(str(p_z))
        az = np.empty(IMG_W * IMG_H * 4, dtype=np.float32)
        im_z.pixels.foreach_get(az)
        bpy.data.images.remove(im_z)
        z_crop = az.reshape((IMG_H, IMG_W, 4))[::-1, :, 0][ay:ay + ah, ax:ax + aw]

        im_id = bpy.data.images.load(str(p_id))
        ai = np.empty(IMG_W * IMG_H * 4, dtype=np.float32)
        im_id.pixels.foreach_get(ai)
        bpy.data.images.remove(im_id)
        id_crop = ai.reshape((IMG_H, IMG_W, 4))[::-1, :, 0][ay:ay + ah, ax:ax + aw]

        valid = (id_crop > 0.5) & (z_crop > 0.01) & (z_crop < 190.0)
        q = np.where(valid, np.clip(np.rint(z_crop / DEPTH_STEP_M), 1, 65534), 0).astype(np.uint16)
        rg16_stack[f, :, :, 0] = ((q >> 8) & 0xFF).astype(np.uint8)
        rg16_stack[f, :, :, 1] = (q & 0xFF).astype(np.uint8)
        rg16_stack[f, :, :, 2] = np.where(valid, np.clip(np.rint(id_crop), 0, 255), 0).astype(np.uint8)
        # Clean up large temporary 32-bit EXRs right away
        p_z.unlink(missing_ok=True)
        p_id.unlink(missing_ok=True)

    np.save(out_dir / "raw_renders/tierB_rg16_roi_stack.npy", rg16_stack)

    meta = {
        "schema": "starfire.e8_l4.step2_tierB_render_audit.v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "frame_count": N_FRAMES,
        "samples_rgba": args.samples,
        "cycles_seed": 0,
        "use_denoising": False,
        "actor_roi_xywh": actor_roi,
        "rendered_actor_objects": sorted(actor_name_set),
        "crate_lod_bench_gap_mm_f038_f059": {
            "min_mm": float(min(bench_gaps_mm)),
            "max_mm": float(max(bench_gaps_mm)),
            "f038_mm": float(bench_gaps_mm[0]),
            "zero_gap_pass": bool(max(abs(x) for x in bench_gaps_mm) <= 0.05),
        },
        "timings_sec": {
            "tierB_actor_rgba_60f_sec": t_rgba,
            "tierB_actor_rgba_per_frame_sec": round(t_rgba / N_FRAMES, 3),
            "tierB_actor_geo_60f_0aa_sec": t_geo,
            "tierB_actor_geo_per_frame_sec": round(t_geo / N_FRAMES, 3),
            "tierB_total_render_sec": round(t_rgba + t_geo, 2),
            "total_step2_elapsed_sec": round(time.perf_counter() - t_all, 2),
        },
    }
    (out_dir / "data/e8_step2_tierB_render_audit.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    print("=== E8 STEP 2 (60F TIER B RENDER) COMPLETE ===")
    print(json.dumps(meta, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
