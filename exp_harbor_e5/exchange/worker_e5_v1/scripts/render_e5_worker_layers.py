#!/usr/bin/env python3
"""
exp_harbor_e5 / scripts / render_e5_worker_layers.py
Runs inside Blender 4.0.2 (zero hardcoded machine paths):
  env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 --python exp_harbor_e5/scripts/render_e5_worker_layers.py -- \
    --e2-blend /path/to/exp_harbor_e2/scene/scene_e2.blend \
    --out-dir exp_harbor_e5 \
    --tag e5_f1 \
    --shading-mode f1_painterly \
    --frames 15..50,114..139,154..210

Renders ONLY the worker dynamic layers at exact Cam_E0_Work 1344x756 with +0.25 px border bias:
  1. layers/worker_<tag>_rgba/f{000..239}.png         (8-bit straight sRGB RGBA, 4-spp Blackman-Harris)
  2. layers/worker_<tag>_depth_m_u16/f{000..239}.png  (16-bit uint grayscale linear Z_cam, 0.003 m/unit, 0=invalid, 0-AA)
  3. layers/worker_<tag>_id/f{000..239}.png           (8-bit grayscale ID 101..107, 0-AA)
  4. layers/worker_<tag>_rg16_id/f{000..239}.png      (E3 replay drop-in RGBA: R=hi, G=lo, B=id, A=255)
  5. data/worker_<tag>_manifest.json                  (per-frame ROI, evaluated hand/crate clearance, sole Z, crown Z)

Also supports --keep-e2-mesh --shading-mode silhouette_clay for unbiased E3-mesh vs E5-mesh clay silhouette comparison!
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
from mathutils import Vector
from PIL import Image

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from build_e5_worker_rig import create_e5_material_set, replace_worker_with_e5_modular

IMG_W, IMG_H = 1344, 756
DEPTH_STEP_M = 0.003


def parse_frame_spec(spec: str) -> list:
    frames = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if ".." in part:
            a, b = part.split("..", 1)
            for f in range(int(a), int(b) + 1):
                frames.add(f)
        elif "-" in part:
            a, b = part.split("-", 1)
            for f in range(int(a), int(b) + 1):
                frames.add(f)
        else:
            frames.add(int(part))
    return sorted(f for f in frames if 0 <= f <= 239)


def project_world_pt_cam(cam_obj, pt_w: Vector):
    """Project 3D world point to exact Cam_E0_Work top-left pixel coordinates (u, v, z_cam)."""
    # Compute camera basis directly from cam_obj.matrix_world (identical to camera.json!)
    m = cam_obj.matrix_world
    loc = m.translation
    right = (m.to_3x3() @ Vector((1, 0, 0))).normalized()
    up = (m.to_3x3() @ Vector((0, 1, 0))).normalized()
    fwd = (m.to_3x3() @ Vector((0, 0, -1))).normalized()
    f_px = cam_obj.data.lens * IMG_W / cam_obj.data.sensor_width
    v = pt_w - loc
    zc = v.dot(fwd)
    if zc <= 1e-4:
        return (-999.0, -999.0, float(zc))
    u = 671.5 + f_px * (v.dot(right) / zc)
    vv = 377.5 - f_px * (v.dot(up) / zc)
    return (float(u), float(vv), float(zc))


def compute_worker_roi_and_metrics(depsgraph, cam_obj, worker_objs, crate_obj=None, pad_px=18):
    """Evaluate deformed world vertices of all worker meshes to get tight pixel-safe ROI + exact contact metrics."""
    us, vs = [], []
    z_min_w, z_max_w = 999.0, -999.0
    hand_verts = {"L": [], "R": []}
    for obj in worker_objs:
        ev = obj.evaluated_get(depsgraph)
        me = ev.to_mesh()
        mw = ev.matrix_world
        is_hl = (obj.pass_index == 106)
        is_hr = (obj.pass_index == 107)
        # Stride vertices for fast ROI bounding (all verts for hands & feet!)
        step = 1 if (is_hl or is_hr or obj.pass_index in (102, 103, 104, 105)) else 2
        for i in range(0, len(me.vertices), step):
            pw = mw @ me.vertices[i].co
            z_min_w = min(z_min_w, float(pw.z))
            z_max_w = max(z_max_w, float(pw.z))
            u, v, _ = project_world_pt_cam(cam_obj, pw)
            us.append(u)
            vs.append(v)
            if is_hl:
                hand_verts["L"].append(pw.copy())
            elif is_hr:
                hand_verts["R"].append(pw.copy())
        ev.to_mesh_clear()

    x0 = max(0, int(math.floor(min(us))) - pad_px)
    x1 = min(IMG_W, int(math.ceil(max(us))) + pad_px)
    y0 = max(0, int(math.floor(min(vs))) - pad_px)
    y1 = min(IMG_H, int(math.ceil(max(vs))) + pad_px)
    roi = [x0, y0, x1 - x0, y1 - y0]

    # Exact 3D hand-to-crate signed distance (in crate local OBB frame, half-extents [0.200, 0.270, 0.180] m!)
    hand_crate_gap_mm = None
    if crate_obj is not None and hand_verts["L"] and hand_verts["R"]:
        c_inv = crate_obj.evaluated_get(depsgraph).matrix_world.inverted()
        he = np.array([0.200, 0.270, 0.180], dtype=np.float64)
        gaps = {}
        for side in ("L", "R"):
            pts_l = np.array([tuple(c_inv @ p) for p in hand_verts[side]], dtype=np.float64)
            q = np.abs(pts_l) - he[None, :]
            # Exact OBB signed distance: outside = norm(max(q,0)), inside = max(q) < 0
            out_d = np.linalg.norm(np.maximum(q, 0.0), axis=1)
            in_d = np.minimum(np.max(q, axis=1), 0.0)
            sd = out_d + in_d
            gaps[side] = round(float(sd.min() * 1000.0), 3)
        hand_crate_gap_mm = gaps

    return roi, round(z_min_w, 5), round(z_max_w, 5), hand_crate_gap_mm


def set_crop_border(scene, roi):
    """Exact E2/E3 +0.25 px Cycles border registration for 0.0000 px pixel lock!"""
    x0, y0, rw, rh = roi
    scene.render.use_border = True
    scene.render.use_crop_to_border = True
    scene.render.border_min_x = (x0 + 0.25) / float(IMG_W)
    scene.render.border_max_x = (x0 + rw + 0.25) / float(IMG_W)
    scene.render.border_min_y = (IMG_H - (y0 + rh) + 0.25) / float(IMG_H)
    scene.render.border_max_y = (IMG_H - y0 + 0.25) / float(IMG_H)


def dump_exr_ch0(path: Path):
    im = bpy.data.images.load(str(path), check_existing=False)
    w, h = im.size
    arr = np.array(im.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1, :, 0].copy()
    bpy.data.images.remove(im)
    return arr


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--e2-blend", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--tag", type=str, default="e5_f1")
    ap.add_argument("--shading-mode", choices=["f1_painterly", "silhouette_clay", "fail_bright_chalk"], default="f1_painterly")
    ap.add_argument("--keep-e2-mesh", action="store_true", help="Keep original E2 meshes (e.g. for E3 vs E5 clay silhouette comparison)")
    ap.add_argument("--disable-module", action="append", default=[], help="Optional modular garment to hide (e.g. work_apron, shoulder_cloth)")
    ap.add_argument("--frames", type=str, default="0..239")
    ap.add_argument("--samples", type=int, default=4)
    return ap.parse_args(argv)


def main():
    t0_all = time.time()
    args = parse_args()
    out_dir = args.out_dir.resolve()
    frames = parse_frame_spec(args.frames)

    rgba_dir = out_dir / "layers" / f"worker_{args.tag}_rgba"
    d16_dir = out_dir / "layers" / f"worker_{args.tag}_depth_m_u16"
    id_dir = out_dir / "layers" / f"worker_{args.tag}_id"
    rg16_dir = out_dir / "layers" / f"worker_{args.tag}_rg16_id"
    tmp_dir = out_dir / "_tmp_worker_exr"
    data_dir = out_dir / "data"
    for d in (rgba_dir, d16_dir, id_dir, rg16_dir, tmp_dir, data_dir):
        d.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=str(args.e2_blend.resolve()))
    scene = bpy.context.scene
    cam_obj = bpy.data.objects["Cam_E0_Work"]
    scene.camera = cam_obj
    crate_obj = bpy.data.objects.get("E0_Wooden_Crate")

    if args.keep_e2_mesh:
        worker_objs = [o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith("E2_Worker_")]
        mats = create_e5_material_set(shading_mode=args.shading_mode)
        for o in worker_objs:
            o.data.materials.clear()
            o.data.materials.append(mats["linen"])
    else:
        en_mods = {
            "tunic_upper": True,
            "sleeve_cuffs": True,
            "shoulder_cloth": True,
            "belt_pouch": True,
            "tunic_hem": True,
            "work_apron": True,
        }
        for dm in args.disable_module:
            if dm in en_mods:
                en_mods[dm] = False
        info = replace_worker_with_e5_modular(scene, shading_mode=args.shading_mode, enable_modules=en_mods)
        worker_objs = info["meshes"]

    worker_set = set(o.name for o in worker_objs)
    # Hide ALL non-worker objects strictly so worker layer is 100% isolated!
    for o in bpy.data.objects:
        if o.type == "MESH":
            if o.name in worker_set:
                o.hide_render = False
                o.visible_camera = True
                o.visible_shadow = False  # analytical Emission shader (matches E3 Step 3 exactly!)
            else:
                o.hide_render = True

    # Shared Cycles baseline
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.seed = 202603
    scene.cycles.use_animated_seed = False
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 0
    scene.cycles.glossy_bounces = 0
    scene.cycles.transmission_bounces = 0
    scene.cycles.volume_bounces = 0
    scene.cycles.transparent_max_bounces = 4
    scene.render.use_persistent_data = True
    scene.render.resolution_x = IMG_W
    scene.render.resolution_y = IMG_H
    scene.render.resolution_percentage = 100
    scene.display_settings.display_device = "sRGB"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    vl = scene.view_layers[0]
    vl.samples = 0
    vl.use_pass_z = True
    vl.use_pass_object_index = True

    # Pre-build compositor graph for Pass 2 (Depth + IndexOB -> EXR)
    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")
    fo_z = nt.nodes.new("CompositorNodeOutputFile")
    fo_z.base_path = str(tmp_dir)
    fo_z.format.file_format = "OPEN_EXR"
    fo_z.format.color_depth = "32"
    fo_z.file_slots[0].path = "z_"
    nt.links.new(rl.outputs["Depth"], fo_z.inputs[0])

    fo_id = nt.nodes.new("CompositorNodeOutputFile")
    fo_id.base_path = str(tmp_dir)
    fo_id.format.file_format = "OPEN_EXR"
    fo_id.format.color_depth = "32"
    fo_id.file_slots[0].path = "id_"
    nt.links.new(rl.outputs["IndexOB"], fo_id.inputs[0])

    frame_records = {}
    for idx_i, f_idx in enumerate(frames):
        scene.frame_set(f_idx)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        roi, z_min_w, z_max_w, hand_gap = compute_worker_roi_and_metrics(
            depsgraph, cam_obj, worker_objs, crate_obj=crate_obj if (112 <= f_idx <= 125) else None, pad_px=18
        )
        set_crop_border(scene, roi)
        x0, y0, rw, rh = roi

        # --- Pass 1: 4-spp Blackman-Harris Straight sRGB RGBA ---
        scene.use_nodes = False
        scene.cycles.samples = int(args.samples)
        scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
        scene.cycles.filter_width = 1.5
        scene.view_settings.view_transform = "Standard"
        scene.render.film_transparent = True
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGBA"
        scene.render.image_settings.color_depth = "8"
        scene.render.image_settings.compression = 45
        rgba_out = rgba_dir / f"f{f_idx:03d}.png"
        scene.render.filepath = str(rgba_out)
        bpy.ops.render.render(write_still=True)

        # --- Pass 2: 1-spp BOX 0.01 Raw 0-AA Linear Depth + Object ID ---
        scene.use_nodes = True
        scene.cycles.samples = 1
        scene.cycles.pixel_filter_type = "BOX"
        scene.cycles.filter_width = 0.01
        scene.view_settings.view_transform = "Raw"
        scene.render.film_transparent = True
        bpy.ops.render.render(write_still=False)

        exr_z = tmp_dir / f"z_{f_idx:04d}.exr"
        exr_id = tmp_dir / f"id_{f_idx:04d}.exr"
        z_arr = dump_exr_ch0(exr_z)
        id_arr = np.rint(dump_exr_ch0(exr_id)).astype(np.uint8)
        exr_z.unlink(missing_ok=True)
        exr_id.unlink(missing_ok=True)

        # Verify exact ROI pixel dimensions match Blender border crop
        actual_h, actual_w = z_arr.shape
        if (actual_w, actual_h) != (rw, rh):
            # Sync manifest ROI to actual rendered crop dimensions
            rw, rh = actual_w, actual_h
            roi = [x0, y0, rw, rh]

        # Enforce strict 0 = invalid where ID == 0 or depth >= 1e6
        valid_m = (id_arr > 0) & np.isfinite(z_arr) & (z_arr > 0.0) & (z_arr < 190.0)
        z_u16 = np.where(valid_m, np.clip(np.rint(z_arr / DEPTH_STEP_M), 1, 65535), 0).astype(np.uint16)
        id_clean = np.where(valid_m, id_arr, 0).astype(np.uint8)

        # Save E2-compatible 16-bit grayscale PNG + 8-bit ID PNG
        Image.fromarray(z_u16, mode="I;16").save(d16_dir / f"f{f_idx:03d}.png")
        Image.fromarray(id_clean, mode="L").save(id_dir / f"f{f_idx:03d}.png")

        # Save E3-compatible RG16+ID 8-bit RGBA PNG (R=hi, G=lo, B=id, A=255)
        rg16 = np.empty((rh, rw, 4), dtype=np.uint8)
        rg16[..., 0] = (z_u16 >> 8).astype(np.uint8)
        rg16[..., 1] = (z_u16 & 0xFF).astype(np.uint8)
        rg16[..., 2] = id_clean
        rg16[..., 3] = 255
        Image.fromarray(rg16, mode="RGBA").save(rg16_dir / f"f{f_idx:03d}.png")

        # Count visible alpha & key pass_index pixel counts
        rgba_u8 = np.array(Image.open(rgba_out).convert("RGBA"), dtype=np.uint8)
        alpha_px = int(np.sum(rgba_u8[..., 3] > 0))
        frame_records[f"{f_idx:03d}"] = {
            "frame": f_idx,
            "workerRoi": roi,
            "alphaPx": alpha_px,
            "validDepthPx": int(valid_m.sum()),
            "worldZMinM": z_min_w,
            "worldZMaxM": z_max_w,
            "handCrateSignedGapMm": hand_gap,
            "footPx": {
                "L_heel": int(np.sum(id_clean == 102)),
                "L_fore": int(np.sum(id_clean == 103)),
                "R_heel": int(np.sum(id_clean == 104)),
                "R_fore": int(np.sum(id_clean == 105)),
                "L_hand": int(np.sum(id_clean == 106)),
                "R_hand": int(np.sum(id_clean == 107)),
            },
        }
        if (idx_i + 1) % 30 == 0 or (idx_i + 1) == len(frames):
            print(f"[{args.tag}] rendered {idx_i + 1}/{len(frames)} (f{f_idx:03d}, roi={roi}, elapsed={time.time() - t0_all:.1f}s)", flush=True)

    # Cleanup temp dir
    for p in tmp_dir.glob("*"):
        p.unlink(missing_ok=True)
    try:
        tmp_dir.rmdir()
    except OSError:
        pass

    elapsed = round(time.time() - t0_all, 3)
    manifest = {
        "schema": "starfire_e5_worker_layer_manifest_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "tag": args.tag,
        "shading_mode": args.shading_mode,
        "keep_e2_mesh": bool(args.keep_e2_mesh),
        "disabled_modules": list(args.disable_module),
        "samples_beauty": int(args.samples),
        "depth_step_m": DEPTH_STEP_M,
        "frame_count": len(frames),
        "frames_rendered": frames,
        "render_wall_secs": elapsed,
        "frames": frame_records,
    }
    man_path = data_dir / f"worker_{args.tag}_manifest.json"
    man_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"status": "OK", "tag": args.tag, "frames": len(frames), "elapsed_s": elapsed, "manifest": str(man_path)}, indent=2))


if __name__ == "__main__":
    main()
