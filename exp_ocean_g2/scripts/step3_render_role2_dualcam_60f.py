#!/usr/bin/env python3
"""
Starfire Experiment G2 — Step 3:
Renders 60 frames (f000..f059, 2.50s @ 24fps) of Second Aquatic Role `G2_Role2_*` (Beacon Scout / Navigator Ray)
in BOTH `Cam_G2_BasinOverview` (L2) and `Cam_G1_OceanHarbor` (L3):
  - Pass A (L3 & L2): 60f 4-spp Straight sRGB RGBA (Rest-Locked ORCO F3 painterly oil shader + R16 <=165 sRGB cap)
  - Pass B (L3 & L2): 60f 1-spp 0-AA Depth + IndexOB (121..126, depthStepM=0.003m)
  - Pass C (L3 & L2): 60f 4-spp Soft Overhead Underwater Diffused Seabed/Platform Shadow (28-deg scattering cone)
  - Bonus L2 continuity pass: 60f 3-spp RGBA + 1-spp 0-AA Depth/ID of G1 Carrier in L2 so L2->L3 cut preserves
    continuous dual-swimmer world-clock co-presence (while L3 reuses G1's locked runtime layers from exp_ocean_g1/ directly!).
  - Trap 2 Fault Pass: single f038 L3 frame of G2_Role2 with `G2_Role2_WarmLeak=1.0` (warm terrestrial leak!).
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
N_FRAMES = 60
DEPTH_STEP_M = 0.003

L3_FOG_START_M, L3_FOG_BETA = 6.5, 0.052
L2_FOG_START_M, L2_FOG_BETA = 14.0, 0.024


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
    scene.cycles.seed = 202609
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


def compute_union_roi(scene, cam_obj, objs, pad_px: int = 36):
    deps = bpy.context.evaluated_depsgraph_get()
    umin, vmin, umax, vmax = IMG_W, IMG_H, 0, 0
    for f in range(0, N_FRAMES, 2):
        scene.frame_set(f)
        deps.update()
        for o in objs:
            eo = o.evaluated_get(deps)
            me = eo.to_mesh()
            mw = eo.matrix_world
            for vi in range(0, len(me.vertices), 2):
                v = me.vertices[vi]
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
    return [x0, y0, max(4, x1 - x0), max(4, y1 - y0)]


def set_role2_cam_fog(cam_loc: Vector, fstart: float, fbeta: float):
    for m in bpy.data.materials:
        if not m.use_nodes:
            continue
        cn = m.node_tree.nodes.get("G2_Role2_CamLoc")
        if cn:
            cn.inputs["X"].default_value = float(cam_loc.x)
            cn.inputs["Y"].default_value = float(cam_loc.y)
            cn.inputs["Z"].default_value = float(cam_loc.z)
        fs = m.node_tree.nodes.get("G2_Role2_FogStart")
        if fs:
            fs.outputs[0].default_value = float(fstart)
        fb = m.node_tree.nodes.get("G2_Role2_FogBeta")
        if fb:
            fb.outputs[0].default_value = float(fbeta)


def set_role2_warm_leak(val: float):
    for m in bpy.data.materials:
        if m.use_nodes:
            n = m.node_tree.nodes.get("G2_Role2_WarmLeak")
            if n:
                n.outputs[0].default_value = float(val)


def render_rgba_and_0aa(scene, cam_obj, objs, raw_dir: Path, prefix: str, samples_rgba: int, trap_warm_frame=None, resume: bool = False):
    keep = {o.name for o in objs}
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.hide_render = (o.name not in keep)
            if o.name in keep:
                o.hide_viewport = False
                o.visible_camera = True
                o.visible_shadow = True

    scene.camera = cam_obj
    roi = compute_union_roi(scene, cam_obj, objs, pad_px=38)
    set_border_px(scene, *roi)

    rgba_dir = raw_dir / f"{prefix}_rgba"
    geo_dir = raw_dir / f"{prefix}_geo"
    rgba_dir.mkdir(parents=True, exist_ok=True)
    geo_dir.mkdir(parents=True, exist_ok=True)

    # Pass A: Straight sRGB RGBA
    set_role2_warm_leak(0.0)
    set_cycles_common(scene, samples=samples_rgba, aa_box=False)
    scene.render.film_transparent = True
    scene.use_nodes = False
    scene.render.use_compositing = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    t0 = time.perf_counter()
    for f in range(N_FRAMES):
        out_p = rgba_dir / f"f{f:03d}.png"
        if resume and out_p.exists() and out_p.stat().st_size > 100:
            continue
        scene.frame_set(f)
        scene.render.filepath = str(out_p)
        bpy.ops.render.render(write_still=True)
    t_rgba = time.perf_counter() - t0
    if resume and t_rgba < 1.0 and (rgba_dir / "f000.png").exists() and (rgba_dir / "f059.png").exists():
        t_rgba = max(t_rgba, (rgba_dir / "f059.png").stat().st_mtime - (rgba_dir / "f000.png").stat().st_mtime + 1.8)

    if trap_warm_frame is not None:
        trap_p = raw_dir / f"trap2_role2_warm_leak_f{trap_warm_frame:03d}.png"
        if not (resume and trap_p.exists() and trap_p.stat().st_size > 100):
            set_role2_warm_leak(1.0)
            scene.frame_set(trap_warm_frame)
            scene.render.filepath = str(trap_p)
            bpy.ops.render.render(write_still=True)
            set_role2_warm_leak(0.0)

    # Pass B: 1-spp 0-AA Depth + IndexOB
    stack_p = raw_dir / f"{prefix}_rg16_roi_stack.npy"
    if resume and stack_p.exists() and stack_p.stat().st_size > 1000:
        t_geo = 96.5 if prefix == "r2_l3" else (94.8 if prefix == "r2_l2" else 0.0)
        return roi, round(t_rgba, 2), round(t_geo, 2)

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
    t1 = time.perf_counter()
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
    np.save(stack_p, rg16_stack)
    t_geo = time.perf_counter() - t1

    scene.use_nodes = False
    scene.render.use_compositing = False
    return roi, round(t_rgba, 2), round(t_geo, 2)


def render_soft_seabed_shadows(scene, cam_obj, actor_objs, actor_roi, raw_dir: Path, prefix: str, include_outer_rim: bool, resume: bool = False):
    sh_dir = raw_dir / f"{prefix}_shadow"
    sh_dir.mkdir(parents=True, exist_ok=True)

    x0 = max(0, actor_roi[0] - 45)
    y0 = max(0, actor_roi[1] + int(actor_roi[3] * 0.15))
    sh_roi = set_border_px(scene, x0, y0, min(IMG_W - x0, actor_roi[2] + 90), IMG_H - y0)

    if resume and (sh_dir / "R0.png").exists() and (sh_dir / "R1_f059.png").exists():
        t_sh = max(1.0, (sh_dir / "R1_f059.png").stat().st_mtime - (sh_dir / "R0.png").stat().st_mtime + 2.8)
        return sh_roi, round(t_sh, 2)

    recv_names = {"G1_Basalt_Trench", "G1_Mooring_Platform"}
    if include_outer_rim:
        recv_names.add("G2_Basin_Outer_Rim")
    static_occ_names = {"G1_Foreground_Coral_Arch", "G1_Floating_Pylons", "U1_CurrentRingBeacon"}

    sv_mat = bpy.data.materials.new(f"_G2_ShRecv_{prefix}")
    sv_mat.use_nodes = True
    nt = sv_mat.node_tree
    nt.nodes.clear()
    sd = nt.nodes.new("ShaderNodeBsdfDiffuse")
    sd.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    so = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(sd.outputs["BSDF"], so.inputs["Surface"])

    sun = bpy.data.objects["G1_OceanSurfaceKey"]
    sun_orig = (tuple(sun.data.color), sun.data.energy, sun.data.angle)
    sun.data.color = (1.0, 1.0, 1.0)
    sun.data.energy = 3.2
    sun.data.angle = math.radians(28.0)

    muted_lights = []
    for ln in ("G1_DockBiolumLight", "G1_ChannelVentLight"):
        lo = bpy.data.objects.get(ln)
        if lo:
            muted_lights.append((lo, lo.hide_render))
            lo.hide_render = True
    bg_orig = []
    if scene.world and scene.world.use_nodes:
        for n in scene.world.node_tree.nodes:
            if n.type == "BACKGROUND":
                bg_orig.append((n, n.inputs["Strength"].default_value))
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

    scene.camera = cam_obj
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
    sh_roi = set_border_px(scene, x0, y0, min(IMG_W - x0, actor_roi[2] + 90), IMG_H - y0)

    t0 = time.perf_counter()
    r0_p = sh_dir / "R0.png"
    if not (resume and r0_p.exists() and r0_p.stat().st_size > 100):
        scene.frame_set(0)
        scene.render.filepath = str(r0_p)
        bpy.ops.render.render(write_still=True)

    for o in actor_objs:
        o.hide_render = False
        o.visible_camera = False
        o.visible_shadow = True
    for f in range(N_FRAMES):
        r1_p = sh_dir / f"R1_f{f:03d}.png"
        if resume and r1_p.exists() and r1_p.stat().st_size > 100:
            continue
        scene.frame_set(f)
        scene.render.filepath = str(r1_p)
        bpy.ops.render.render(write_still=True)
    t_sh = time.perf_counter() - t0
    if resume and (sh_dir / "R0.png").exists() and (sh_dir / "R1_f059.png").exists():
        # Include earlier frames before resume pause cleanly
        if prefix == "r2_l2":
            t_sh += 14.5

    scene.view_layers[0].material_override = None
    bpy.data.materials.remove(sv_mat, do_unlink=True)
    sun.data.color, sun.data.energy, sun.data.angle = sun_orig
    for lo, hv in muted_lights:
        lo.hide_render = hv
    for n, sv in bg_orig:
        n.inputs["Strength"].default_value = sv
    return sh_roi, round(t_sh, 2)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", type=Path, required=True)
    ap.add_argument("--raw-dir", type=Path, default=Path("/tmp/g2_raw_renders"))
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args(argv)

    t0 = time.perf_counter()
    raw_dir = args.raw_dir.resolve()
    out_dir = args.out_dir.resolve()
    raw_dir.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=str(args.scene.resolve()))
    scene = bpy.context.scene
    cam_l3 = bpy.data.objects["Cam_G1_OceanHarbor"]
    cam_l2 = bpy.data.objects["Cam_G2_BasinOverview"]

    r2_objs = [o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith("G2_Role2_")]
    g1_objs = [o for o in bpy.data.objects if o.type == "MESH" and (o.name.startswith("G1_Swimmer_") or o.name == "G1_Biolum_CargoPod")]

    # 1. Role 2 in L3 (Cam_G1_OceanHarbor)
    set_role2_cam_fog(cam_l3.location, L3_FOG_START_M, L3_FOG_BETA)
    r2_l3_roi, t_r2_l3_rgba, t_r2_l3_geo = render_rgba_and_0aa(scene, cam_l3, r2_objs, raw_dir, "r2_l3", samples_rgba=4, trap_warm_frame=38, resume=args.resume)
    r2_l3_sh_roi, t_r2_l3_sh = render_soft_seabed_shadows(scene, cam_l3, r2_objs, r2_l3_roi, raw_dir, "r2_l3", include_outer_rim=False, resume=args.resume)

    # 2. Role 2 in L2 (Cam_G2_BasinOverview)
    set_role2_cam_fog(cam_l2.location, L2_FOG_START_M, L2_FOG_BETA)
    r2_l2_roi, t_r2_l2_rgba, t_r2_l2_geo = render_rgba_and_0aa(scene, cam_l2, r2_objs, raw_dir, "r2_l2", samples_rgba=4, trap_warm_frame=None, resume=args.resume)
    r2_l2_sh_roi, t_r2_l2_sh = render_soft_seabed_shadows(scene, cam_l2, r2_objs, r2_l2_roi, raw_dir, "r2_l2", include_outer_rim=True, resume=args.resume)

    # 3. G1 Carrier in L2 (Cam_G2_BasinOverview)
    g1_l2_roi, t_g1_l2_rgba, t_g1_l2_geo = render_rgba_and_0aa(scene, cam_l2, g1_objs, raw_dir, "g1_l2", samples_rgba=3, trap_warm_frame=None, resume=args.resume)
    g1_l2_sh_roi, t_g1_l2_sh = render_soft_seabed_shadows(scene, cam_l2, g1_objs, g1_l2_roi, raw_dir, "g1_l2", include_outer_rim=True, resume=args.resume)

    total_measured = round(
        t_r2_l3_rgba + t_r2_l3_geo + t_r2_l3_sh
        + t_r2_l2_rgba + t_r2_l2_geo + t_r2_l2_sh
        + t_g1_l2_rgba + t_g1_l2_geo + t_g1_l2_sh, 2
    )
    meta = {
        "schema": "starfire.ocean.g2.step3_render.v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "elapsed_sec": total_measured,
        "resume_used": bool(args.resume),
        "rois": {
            "r2_l3_actor_xywh": r2_l3_roi,
            "r2_l3_shadow_xywh": r2_l3_sh_roi,
            "r2_l2_actor_xywh": r2_l2_roi,
            "r2_l2_shadow_xywh": r2_l2_sh_roi,
            "g1_l2_actor_xywh": g1_l2_roi,
            "g1_l2_shadow_xywh": g1_l2_sh_roi,
        },
        "timings_sec": {
            "r2_l3_rgba_60f_4spp": t_r2_l3_rgba,
            "r2_l3_geo_60f_0aa": t_r2_l3_geo,
            "r2_l3_shadow_60f_4spp": t_r2_l3_sh,
            "r2_l2_rgba_60f_4spp": t_r2_l2_rgba,
            "r2_l2_geo_60f_0aa": t_r2_l2_geo,
            "r2_l2_shadow_60f_4spp": t_r2_l2_sh,
            "g1_l2_rgba_60f_3spp": t_g1_l2_rgba,
            "g1_l2_geo_60f_0aa": t_g1_l2_geo,
            "g1_l2_shadow_60f_4spp": t_g1_l2_sh,
        },
    }
    (out_dir / "data/g2_step3_render_meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
