#!/usr/bin/env python3
"""
Starfire Experiment E6-Motion — Step 2:
Exact Cam_E0_Work 1344x756 (+0.25 px Cycles border bias) Dynamic Layer Renderer
for Worker (E5 sculpted modular rig: f1_painterly OR silhouette_clay) and
Pre-Release Crate (ONLY f000..f119; f120..f239 stays 100% locked to E3!).

Runs inside stock Blender 4.0.2 (ZERO PIL dependency — uses pure-Python PNG writer + numpy):
  env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 --python exp_harbor_e6/scripts/step2_render_e6_layers.py -- \
    --blend /path/to/scene_e6_motion.blend \
    --e3-dir /path/to/exp_harbor_e3 \
    --e5-dir /path/to/exp_harbor_e5 \
    --out-dir /path/to/exp_harbor_e6 \
    --tag e6_f1 \
    --shading-mode f1_painterly \
    --frames 90..177,220..239 \
    --render-crate

Also supports:
  - `--blend scene_e2.blend --attach-e5-rig --shading-mode silhouette_clay --tag e2_clay`
    to render unbiased Baseline A clay on the EXACT same E5 sculpted rig (only motion differs!).
  - `--verify-crate-f120` to verify our crate painterly shader reproduces E3's f120 crate!
  - Incremental `--merge-manifest` so Step 3 renders 3 short trial segments first and Step 4 renders remaining frames!
"""
import argparse
import importlib.util
import json
import math
import struct
import sys
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

IMG_W, IMG_H = 1344, 756
DEPTH_STEP_M = 0.003
CRATE_HALF_EXTENTS = np.array([0.200, 0.270, 0.180], dtype=np.float64)


def _png_chunk(ctype: bytes, data: bytes) -> bytes:
    c = ctype + data
    return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)


def write_png_rgba_u8(u8_rgba: np.ndarray, out_path: Path, comp_level=5):
    h, w = u8_rgba.shape[:2]
    raw = np.zeros((h, w * 4 + 1), dtype=np.uint8)
    raw[:, 1:] = np.ascontiguousarray(u8_rgba).reshape(h, w * 4)
    comp = zlib.compress(raw.tobytes(), level=comp_level)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", comp) + _png_chunk(b"IEND", b""))


def write_png_gray_u8(u8_gray: np.ndarray, out_path: Path, comp_level=6):
    h, w = u8_gray.shape[:2]
    raw = np.zeros((h, w + 1), dtype=np.uint8)
    raw[:, 1:] = np.ascontiguousarray(u8_gray)
    comp = zlib.compress(raw.tobytes(), level=comp_level)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", comp) + _png_chunk(b"IEND", b""))


def write_png_gray_u16(u16_gray: np.ndarray, out_path: Path, comp_level=6):
    h, w = u16_gray.shape[:2]
    be = np.ascontiguousarray(u16_gray, dtype=">u2").view(np.uint8).reshape(h, w * 2)
    raw = np.zeros((h, w * 2 + 1), dtype=np.uint8)
    raw[:, 1:] = be
    comp = zlib.compress(raw.tobytes(), level=comp_level)
    ihdr = struct.pack(">IIBBBBB", w, h, 16, 0, 0, 0, 0)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", comp) + _png_chunk(b"IEND", b""))


def load_module_from_path(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def parse_frame_spec(spec: str) -> list[int]:
    frames = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if ".." in part:
            a, b = part.split("..", 1)
            frames.update(range(int(a), int(b) + 1))
        elif "-" in part:
            a, b = part.split("-", 1)
            frames.update(range(int(a), int(b) + 1))
        else:
            frames.add(int(part))
    return sorted(f for f in frames if 0 <= f <= 239)


def project_world_pt_cam(cam_obj, pt_w: Vector):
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


def compute_objs_roi(depsgraph, cam_obj, objs, pad_px=18):
    us, vs = [], []
    z_min_w, z_max_w = 999.0, -999.0
    for obj in objs:
        ev = obj.evaluated_get(depsgraph)
        me = ev.to_mesh()
        mw = ev.matrix_world
        step = 1 if (len(me.vertices) < 1500 or obj.pass_index in (102, 103, 104, 105, 106, 107, 201)) else 2
        for i in range(0, len(me.vertices), step):
            pw = mw @ me.vertices[i].co
            z_min_w = min(z_min_w, float(pw.z))
            z_max_w = max(z_max_w, float(pw.z))
            u, v, _ = project_world_pt_cam(cam_obj, pw)
            us.append(u)
            vs.append(v)
        ev.to_mesh_clear()
    x0 = max(0, int(math.floor(min(us))) - pad_px)
    x1 = min(IMG_W, int(math.ceil(max(us))) + pad_px)
    y0 = max(0, int(math.floor(min(vs))) - pad_px)
    y1 = min(IMG_H, int(math.ceil(max(vs))) + pad_px)
    return [x0, y0, max(2, x1 - x0), max(2, y1 - y0)], round(z_min_w, 5), round(z_max_w, 5)


def set_crop_border(scene, roi):
    x0, y0, rw, rh = roi
    scene.render.use_border = True
    scene.render.use_crop_to_border = True
    scene.render.border_min_x = (x0 + 0.25) / float(IMG_W)
    scene.render.border_max_x = (x0 + rw + 0.25) / float(IMG_W)
    scene.render.border_min_y = (IMG_H - (y0 + rh) + 0.25) / float(IMG_H)
    scene.render.border_max_y = (IMG_H - y0 + 0.25) / float(IMG_H)


def dump_exr_ch0(path: Path) -> np.ndarray:
    im = bpy.data.images.load(str(path), check_existing=False)
    w, h = im.size
    buf = np.empty(w * h * 4, dtype=np.float32)
    im.pixels.foreach_get(buf)
    arr = buf.reshape(h, w, 4)[::-1, :, 0].copy()
    bpy.data.images.remove(im)
    return arr


def load_png_alpha_count(path: Path) -> int:
    im = bpy.data.images.load(str(path), check_existing=False)
    w, h = im.size
    buf = np.empty(w * h * 4, dtype=np.float32)
    im.pixels.foreach_get(buf)
    a = buf.reshape(h, w, 4)[:, :, 3]
    cnt = int(np.sum(a > 0.002))
    bpy.data.images.remove(im)
    return cnt


def build_clay_crate_material(mat, base_rgb=(0.30, 0.28, 0.26)):
    """Unbiased warm-neutral clay shader for crate during short-segment clay motion review."""
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    dot_s = nt.nodes.new("ShaderNodeVectorMath")
    dot_s.operation = "DOT_PRODUCT"
    dot_s.inputs[1].default_value = (0.55127, -0.52120, 0.65150)
    nt.links.new(geom.outputs["Normal"], dot_s.inputs[0])

    # Soft Lambert sun + hemisphere fill
    clamp_s = nt.nodes.new("ShaderNodeMath"); clamp_s.operation = "MAXIMUM"; clamp_s.inputs[1].default_value = 0.0
    nt.links.new(dot_s.outputs["Value"], clamp_s.inputs[0])
    mul_s = nt.nodes.new("ShaderNodeMath"); mul_s.operation = "MULTIPLY"; mul_s.inputs[1].default_value = 0.72
    nt.links.new(clamp_s.outputs["Value"], mul_s.inputs[0])
    add_a = nt.nodes.new("ShaderNodeMath"); add_a.operation = "ADD"; add_a.inputs[1].default_value = 0.28
    nt.links.new(mul_s.outputs["Value"], add_a.inputs[0])

    col = nt.nodes.new("ShaderNodeMix"); col.data_type = "RGBA"; col.blend_type = "MULTIPLY"
    col.inputs["Factor"].default_value = 1.0
    col.inputs["A"].default_value = (base_rgb[0], base_rgb[1], base_rgb[2], 1.0)
    comb = nt.nodes.new("ShaderNodeCombineColor")
    nt.links.new(add_a.outputs["Value"], comb.inputs["Red"])
    nt.links.new(add_a.outputs["Value"], comb.inputs["Green"])
    nt.links.new(add_a.outputs["Value"], comb.inputs["Blue"])
    nt.links.new(comb.outputs["Color"], col.inputs["B"])

    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(col.outputs["Result"], em.inputs["Color"])
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(em.outputs["Emission"], out_n.inputs["Surface"])


def main():
    t0_all = time.time()
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", type=Path, required=True)
    ap.add_argument("--e3-dir", type=Path, required=True)
    ap.add_argument("--e5-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--tag", type=str, required=True)
    ap.add_argument("--shading-mode", choices=["f1_painterly", "silhouette_clay"], default="f1_painterly")
    ap.add_argument("--attach-e5-rig", action="store_true", help="Attach E5 modular rig onto E2_WorkerRig (use when opening scene_e2.blend)")
    ap.add_argument("--frames", type=str, default="0..239")
    ap.add_argument("--samples", type=int, default=4)
    ap.add_argument("--render-worker", action="store_true", default=True)
    ap.add_argument("--skip-worker", action="store_true")
    ap.add_argument("--render-crate", action="store_true", help="Render pre-release crate f000..f119 (or all requested frames if --clay-all-crate)")
    ap.add_argument("--clay-all-crate", action="store_true", help="For clay review videos, also render clay crate on f120..f239")
    ap.add_argument("--verify-crate-f120", action="store_true", help="Render f120 crate into tmp verify path for parity check vs E3")
    ap.add_argument("--merge-manifest", action="store_true", help="Merge newly rendered frames into existing manifest JSON")
    args = ap.parse_args(argv)

    out_dir = args.out_dir.resolve()
    frames = parse_frame_spec(args.frames)
    bpy.ops.wm.open_mainfile(filepath=str(args.blend.resolve()))
    scene = bpy.context.scene
    cam_obj = bpy.data.objects["Cam_E0_Work"]
    scene.camera = cam_obj
    arm_obj = bpy.data.objects["E2_WorkerRig"]
    crate_obj = bpy.data.objects["E0_Wooden_Crate"]

    e5_rig_mod = load_module_from_path("build_e5_worker_rig", args.e5_dir.resolve() / "exchange" / "worker_e5_v1" / "scripts" / "build_e5_worker_rig.py")
    if args.attach_e5_rig or args.shading_mode == "silhouette_clay" or not any(o.name.startswith("E5_") for o in bpy.data.objects):
        # Remove any existing E5 meshes first if re-attaching with new shading mode
        for o in list(bpy.data.objects):
            if o.type == "MESH" and (o.name.startswith("E5_Base_") or o.name.startswith("E5_Mod_")):
                bpy.data.objects.remove(o, do_unlink=True)
        e5_res = e5_rig_mod.replace_worker_with_e5_modular(scene, shading_mode=args.shading_mode)
        worker_objs = list(e5_res["meshes"])
    else:
        worker_objs = [o for o in bpy.data.objects if o.type == "MESH" and (o.name.startswith("E5_Base_") or o.name.startswith("E5_Mod_"))]

    # Configure crate material (E3 painterly OR neutral clay)
    if args.shading_mode == "silhouette_clay":
        build_clay_crate_material(bpy.data.materials["Mat_CratePanel"], (0.31, 0.28, 0.24))
        build_clay_crate_material(bpy.data.materials["Mat_CrateFrame"], (0.21, 0.19, 0.16))
    else:
        e3_sh_mod = load_module_from_path("step3_render_f1_f3_and_worker", args.e3_dir.resolve() / "scripts" / "step3_render_f1_f3_and_worker.py")
        e3_sh_mod.build_painterly_solid_material(bpy.data.materials["Mat_CratePanel"], (0.44, 0.28, 0.14), rough=0.88, add_wood_grain=True, exposure=0.90)
        e3_sh_mod.build_painterly_solid_material(bpy.data.materials["Mat_CrateFrame"], (0.28, 0.17, 0.085), rough=0.90, add_wood_grain=True, exposure=0.90)

    # Cycles CPU deterministic setup (exact E3/E5 settings)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.seed = 202603
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 0
    scene.cycles.glossy_bounces = 0
    scene.cycles.transparent_max_bounces = 4
    scene.render.resolution_x = IMG_W
    scene.render.resolution_y = IMG_H
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    scene.view_layers[0].use_pass_z = True
    scene.view_layers[0].use_pass_object_index = True

    # Setup compositor for 0-AA Depth + IndexOB EXR extraction
    tmp_dir = out_dir / "layers" / f"_tmp_{args.tag}"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")
    fo_z = nt.nodes.new("CompositorNodeOutputFile")
    fo_z.base_path = str(tmp_dir); fo_z.format.file_format = "OPEN_EXR"; fo_z.format.color_depth = "32"; fo_z.file_slots[0].path = "z_"
    nt.links.new(rl.outputs["Depth"], fo_z.inputs[0])
    fo_id = nt.nodes.new("CompositorNodeOutputFile")
    fo_id.base_path = str(tmp_dir); fo_id.format.file_format = "OPEN_EXR"; fo_id.format.color_depth = "32"; fo_id.file_slots[0].path = "id_"
    nt.links.new(rl.outputs["IndexOB"], fo_id.inputs[0])

    def isolate_objs(show_set):
        for o in bpy.data.objects:
            if o.type in ("MESH", "CURVE", "SURFACE"):
                hide = o not in show_set
                o.hide_render = hide
                o.hide_viewport = hide

    def render_pass_pair(f_idx: int, roi: list[int], rgba_out: Path, rg16_out: Path, d16_out: Path | None, id_out: Path | None):
        set_crop_border(scene, roi)
        x0, y0, rw, rh = roi

        # Pass 1: 4-spp Blackman-Harris Straight sRGB RGBA8
        scene.use_nodes = False
        scene.cycles.samples = int(args.samples)
        scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
        scene.cycles.filter_width = 1.5
        scene.view_settings.view_transform = "Standard"
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGBA"
        scene.render.image_settings.color_depth = "8"
        scene.render.image_settings.compression = 45
        rgba_out.parent.mkdir(parents=True, exist_ok=True)
        scene.render.filepath = str(rgba_out)
        bpy.ops.render.render(write_still=True)

        # Pass 2: 1-spp BOX 0.01 Raw 0-AA Depth + Object ID
        scene.use_nodes = True
        scene.cycles.samples = 1
        scene.cycles.pixel_filter_type = "BOX"
        scene.cycles.filter_width = 0.01
        scene.view_settings.view_transform = "Raw"
        bpy.ops.render.render(write_still=False)

        exr_z = tmp_dir / f"z_{f_idx:04d}.exr"
        exr_id = tmp_dir / f"id_{f_idx:04d}.exr"
        z_arr = dump_exr_ch0(exr_z)
        id_arr = np.rint(dump_exr_ch0(exr_id)).astype(np.uint8)
        exr_z.unlink(missing_ok=True)
        exr_id.unlink(missing_ok=True)

        actual_h, actual_w = z_arr.shape
        if (actual_w, actual_h) != (rw, rh):
            rw, rh = actual_w, actual_h
            roi = [x0, y0, rw, rh]

        valid_m = (id_arr > 0) & np.isfinite(z_arr) & (z_arr > 0.0) & (z_arr < 190.0)
        z_u16 = np.where(valid_m, np.clip(np.rint(z_arr / DEPTH_STEP_M), 1, 65535), 0).astype(np.uint16)
        id_clean = np.where(valid_m, id_arr, 0).astype(np.uint8)

        if d16_out is not None:
            write_png_gray_u16(z_u16, d16_out)
        if id_out is not None:
            write_png_gray_u8(id_clean, id_out)

        rg16 = np.empty((rh, rw, 4), dtype=np.uint8)
        rg16[..., 0] = (z_u16 >> 8).astype(np.uint8)
        rg16[..., 1] = (z_u16 & 0xFF).astype(np.uint8)
        rg16[..., 2] = id_clean
        rg16[..., 3] = 255
        write_png_rgba_u8(rg16, rg16_out)
        return roi, valid_m, id_clean

    data_dir = out_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    # --- A. WORKER RENDER ---
    if not args.skip_worker:
        w_rgba_dir = out_dir / "layers" / f"worker_{args.tag}_rgba"
        w_rg16_dir = out_dir / "layers" / f"worker_{args.tag}_rg16_id"
        w_d16_dir = out_dir / "layers" / f"worker_{args.tag}_depth_m_u16"
        w_id_dir = out_dir / "layers" / f"worker_{args.tag}_id"
        man_path = data_dir / f"worker_{args.tag}_manifest.json"

        frame_records = {}
        if args.merge_manifest and man_path.exists():
            frame_records = json.loads(man_path.read_text()).get("frames", {})

        isolate_objs(set(worker_objs))
        t_w0 = time.time()
        for idx_i, f_idx in enumerate(frames):
            scene.frame_set(f_idx)
            deps = bpy.context.evaluated_depsgraph_get()
            roi, z_min_w, z_max_w = compute_objs_roi(deps, cam_obj, worker_objs, pad_px=18)
            roi, valid_m, id_clean = render_pass_pair(
                f_idx, roi,
                w_rgba_dir / f"f{f_idx:03d}.png",
                w_rg16_dir / f"f{f_idx:03d}.png",
                w_d16_dir / f"f{f_idx:03d}.png",
                w_id_dir / f"f{f_idx:03d}.png",
            )
            # Record evaluated bone heads right from Blender depsgraph to PROVE rendered frames used NEW E6 motion!
            ev_arm = arm_obj.evaluated_get(deps)
            bones_proof = {}
            for bn in ("pelvis", "palm_L", "palm_R", "foot_L", "foot_R"):
                pb = ev_arm.pose.bones[bn]
                hw = ev_arm.matrix_world @ pb.head
                bones_proof[bn] = [round(float(hw.x), 4), round(float(hw.y), 4), round(float(hw.z), 4)]

            frame_records[f"{f_idx:03d}"] = {
                "frame": f_idx,
                "workerRoi": roi,
                "alphaPx": load_png_alpha_count(w_rgba_dir / f"f{f_idx:03d}.png"),
                "validDepthPx": int(valid_m.sum()),
                "worldZMinM": z_min_w,
                "worldZMaxM": z_max_w,
                "evalBonesProof": bones_proof,
                "footHandPx": {
                    "L_heel": int(np.sum(id_clean == 102)),
                    "L_fore": int(np.sum(id_clean == 103)),
                    "R_heel": int(np.sum(id_clean == 104)),
                    "R_fore": int(np.sum(id_clean == 105)),
                    "L_hand": int(np.sum(id_clean == 106)),
                    "R_hand": int(np.sum(id_clean == 107)),
                },
            }
            if (idx_i + 1) % 25 == 0 or (idx_i + 1) == len(frames):
                print(f"[worker:{args.tag}] {idx_i + 1}/{len(frames)} (f{f_idx:03d}, roi={roi}, {time.time() - t_w0:.1f}s)", flush=True)

        sorted_keys = sorted(frame_records.keys(), key=lambda s: int(s))
        w_man = {
            "schema": "starfire_e6_worker_layer_manifest_v1",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "tag": args.tag,
            "shading_mode": args.shading_mode,
            "blend_source": args.blend.name,
            "action_name": arm_obj.animation_data.action.name if (arm_obj.animation_data and arm_obj.animation_data.action) else None,
            "samples_beauty": int(args.samples),
            "depth_step_m": DEPTH_STEP_M,
            "frame_count": len(sorted_keys),
            "frames_rendered": [int(k) for k in sorted_keys],
            "render_wall_secs": round(time.time() - t_w0, 2),
            "frames": {k: frame_records[k] for k in sorted_keys},
        }
        man_path.write_text(json.dumps(w_man, indent=2, ensure_ascii=False) + "\n")

    # --- B. CRATE RENDER (ONLY f000..f119 for oil; optionally all frames for clay trial!) ---
    if args.render_crate:
        crate_frames = [f for f in frames if (args.clay_all_crate or f <= 119)]
        if args.verify_crate_f120 and 120 not in crate_frames:
            crate_frames.append(120)
            crate_frames.sort()
        c_rgba_dir = out_dir / "layers" / f"crate_{args.tag}_rgba"
        c_rg16_dir = out_dir / "layers" / f"crate_{args.tag}_rg16_id"
        c_man_path = data_dir / f"crate_{args.tag}_manifest.json"
        c_records = {}
        if args.merge_manifest and c_man_path.exists():
            c_records = json.loads(c_man_path.read_text()).get("frames", {})

        isolate_objs({crate_obj})
        t_c0 = time.time()
        for idx_i, f_idx in enumerate(crate_frames):
            scene.frame_set(f_idx)
            deps = bpy.context.evaluated_depsgraph_get()
            roi, z_min_w, z_max_w = compute_objs_roi(deps, cam_obj, [crate_obj], pad_px=14)
            roi, valid_m, _ = render_pass_pair(
                f_idx, roi,
                c_rgba_dir / f"f{f_idx:03d}.png",
                c_rg16_dir / f"f{f_idx:03d}.png",
                None, None,
            )
            c_records[f"{f_idx:03d}"] = {
                "frame": f_idx,
                "crateRoi": roi,
                "alphaPx": load_png_alpha_count(c_rgba_dir / f"f{f_idx:03d}.png"),
                "validDepthPx": int(valid_m.sum()),
                "worldZMinM": z_min_w,
                "worldZMaxM": z_max_w,
                "crateCenterWorld": [round(float(v), 5) for v in crate_obj.location],
            }
            if (idx_i + 1) % 30 == 0 or (idx_i + 1) == len(crate_frames):
                print(f"[crate:{args.tag}] {idx_i + 1}/{len(crate_frames)} (f{f_idx:03d}, roi={roi}, {time.time() - t_c0:.1f}s)", flush=True)

        sorted_ck = sorted(c_records.keys(), key=lambda s: int(s))
        c_man = {
            "schema": "starfire_e6_crate_layer_manifest_v1",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "tag": args.tag,
            "shading_mode": args.shading_mode,
            "policy": "ONLY f000..f119 pre-release crate used in oil composite; f120..f239 locked to E3!",
            "frame_count": len(sorted_ck),
            "frames_rendered": [int(k) for k in sorted_ck],
            "render_wall_secs": round(time.time() - t_c0, 2),
            "frames": {k: c_records[k] for k in sorted_ck},
        }
        c_man_path.write_text(json.dumps(c_man, indent=2, ensure_ascii=False) + "\n")

    # Cleanup temp EXR dir
    for p in tmp_dir.glob("*"):
        p.unlink(missing_ok=True)
    try:
        tmp_dir.rmdir()
    except OSError:
        pass

    print(json.dumps({"status": "OK", "tag": args.tag, "frames": len(frames), "totalWallSec": round(time.time() - t0_all, 2)}, indent=2))


if __name__ == "__main__":
    main()
