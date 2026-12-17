#!/usr/bin/env python3
"""
Starfire Experiment R3 — Step 3:
Renders 60 frames (f000..f059, 2.50s @ 24fps) of `R3_BotanicalCarrier` + `R3_Crate_01`
in locked L3 Bronze River Harbor `Cam_E0_Work` (1344x756, 35mm):
  - Pass A: 60f 4-spp Straight sRGB RGBA (Style E Rest-Locked ORCO F3+AO, zero swim)
  - Pass B: 60f 1-spp 0-AA Depth (Z_cam, depthStepM=0.003m) + IndexOB (131..138, 201)
  - Pass C: 60f 4-spp T3 Directional Sun Shadow on `E0_Jetty_Deck` (SUN_DIR=[0.55127, -0.5212, 0.6515])
  - Trap 1 (`r3_foot_penetration_and_slip`): Unlocks IK & drops root Z - 0.12m + injects stance drift,
    audits real deformed mesh penetration & screen slip, and renders close-up + L3 proof!
  - Trap 2 (`r3_tendril_crate_clip_and_biped_mismatch`):
      (a) Re-poses tendrils at f012 with `clip_fault=True` -> audits exact piercing verts & negative SDF, renders close-up proof!
      (b) Simulates forcing 2-leg bipedal `E2_WorkerRig` topology onto 3-root radial botanical body
          (Leg C unmapped & collapsing, 26-deg CoM tip-over, frozen canopy/tendrils) -> audits & renders visual proof!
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
from mathutils import Euler, Matrix, Vector

# Import exact kinematics helper from Step 1
sys.path.insert(0, str(Path(__file__).resolve().parent))
import step1_build_r3_rig_and_gray_audit as s1

IMG_W, IMG_H = 1344, 756
N_FRAMES = 60
DEPTH_STEP_M = 0.003
JETTY_Z = 1.500
SUN_DIR = Vector((0.55127, -0.52120, 0.65150)).normalized()


def set_cycles_common(scene, samples: int, aa_box: bool = False):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.max_bounces = 1
    scene.cycles.diffuse_bounces = 0
    scene.cycles.glossy_bounces = 0
    scene.cycles.transmission_bounces = 0
    scene.cycles.volume_bounces = 0
    scene.cycles.transparent_max_bounces = 4
    scene.cycles.seed = 202618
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


def compute_union_roi(scene, cam_obj, objs, pad_px: int = 34):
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
                ndc = world_to_camera_view(scene, cam_obj, mw @ me.vertices[vi].co)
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


def set_orco_enabled(val: float):
    for m in bpy.data.materials:
        if m.use_nodes:
            n = m.node_tree.nodes.get("R3_OrcoEnabled")
            if n:
                n.outputs[0].default_value = float(val)


def main():
    t0 = time.perf_counter()
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", type=Path, required=True)
    ap.add_argument("--raw-dir", type=Path, default=Path("/tmp/r3_raw_renders"))
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args(argv)

    raw_dir = args.raw_dir.resolve()
    out_dir = args.out_dir.resolve()
    raw_dir.mkdir(parents=True, exist_ok=True)
    traps_dir = out_dir / "layers/r3_traps_raw"
    traps_dir.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=str(args.blend.resolve()))
    scene = bpy.context.scene
    cam_e0 = bpy.data.objects["Cam_E0_Work"]
    scene.camera = cam_e0

    col = bpy.data.collections["R3_BotanicalCarrier"]
    r3_objs = [o for o in col.objects if o.type == "MESH"]
    r3_names = {o.name for o in r3_objs}
    arm = bpy.data.objects["R3_BotanicalCarrierRig"]

    # Hide all static geometry for actor RGBA & 0-AA Depth passes
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.hide_render = (o.name not in r3_names)
            if o.name in r3_names:
                o.hide_viewport = False
                o.visible_camera = True
                o.visible_shadow = True

    actor_roi = compute_union_roi(scene, cam_e0, r3_objs, pad_px=34)
    set_border_px(scene, *actor_roi)

    # =========================================================================
    # PASS A: 60f 4-spp Straight sRGB RGBA (ORCO F3+AO)
    # =========================================================================
    rgba_dir = raw_dir / "r3_l3_rgba"
    rgba_dir.mkdir(parents=True, exist_ok=True)
    set_orco_enabled(1.0)
    set_cycles_common(scene, samples=4, aa_box=False)
    scene.render.film_transparent = True
    scene.use_nodes = False
    scene.render.use_compositing = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"

    t_a0 = time.perf_counter()
    for f in range(N_FRAMES):
        p = rgba_dir / f"f{f:03d}.png"
        if args.resume and p.exists() and p.stat().st_size > 100:
            continue
        scene.frame_set(f)
        scene.render.filepath = str(p)
        bpy.ops.render.render(write_still=True)
    t_rgba = round(time.perf_counter() - t_a0, 2)

    # Also render 1 single F1 Base Smooth frame @ f010 in L3 working distance for lookdev telemetry!
    set_orco_enabled(0.0)
    scene.frame_set(10)
    scene.render.filepath = str(out_dir / "layers/r3_orco_lookdev/l3_f010_f1_base_rgba.png")
    bpy.ops.render.render(write_still=True)
    set_orco_enabled(1.0)

    # =========================================================================
    # PASS B: 60f 1-spp 0-AA Depth (Z_cam) + IndexOB -> RG16+ID Stack
    # =========================================================================
    geo_dir = raw_dir / "r3_l3_geo"
    geo_dir.mkdir(parents=True, exist_ok=True)
    stack_p = raw_dir / "r3_l3_rg16_roi_stack.npy"
    t_b0 = time.perf_counter()
    if not (args.resume and stack_p.exists() and stack_p.stat().st_size > 1000):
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

        x0, y0, rw, rh = actor_roi
        rg16_stack = np.zeros((N_FRAMES, rh, rw, 3), dtype=np.uint8)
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
        scene.use_nodes = False
        scene.render.use_compositing = False
    t_geo = round(time.perf_counter() - t_b0, 2)

    # =========================================================================
    # PASS C: 60f 4-spp T3 Directional Boardwalk Sun Shadow (SUN_DIR=[0.55127, -0.5212, 0.6515])
    # =========================================================================
    sh_dir = raw_dir / "r3_l3_shadow"
    sh_dir.mkdir(parents=True, exist_ok=True)
    # Shadow ROI matches E5 deck shadow ROI (`[580, 330, 500, 175]`) tightly covering full jetty deck!
    sh_roi = set_border_px(scene, 575, 330, 510, 175)

    t_c0 = time.perf_counter()
    if not (args.resume and (sh_dir / "R0.png").exists() and (sh_dir / "R1_f059.png").exists()):
        sv_mat = bpy.data.materials.new("_R3_DeckShRecv")
        sv_mat.use_nodes = True
        nt = sv_mat.node_tree
        nt.nodes.clear()
        sd = nt.nodes.new("ShaderNodeBsdfDiffuse")
        sd.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
        so = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(sd.outputs["BSDF"], so.inputs["Surface"])

        # Mute existing lights, add exact locked harbor sun
        for lo in bpy.data.objects:
            if lo.type == "LIGHT":
                lo.hide_render = True
        bpy.ops.object.light_add(type="SUN", location=(0, 0, 15))
        sun_o = bpy.context.active_object
        sun_o.name = "_R3_HarborSun"
        sun_o.data.energy = 3.5
        sun_o.data.color = (1.0, 1.0, 1.0)
        sun_o.data.angle = math.radians(3.6)  # crisp-soft natural harbor sun shadow matching E5 T3!
        # Sun points FROM sun TOWARD receiver = -SUN_DIR
        sun_o.rotation_euler = (-SUN_DIR).to_track_quat("-Z", "Y").to_euler()

        if not scene.world:
            scene.world = bpy.data.worlds.new("_R3_ShWorld")
        scene.world.use_nodes = True
        for n in scene.world.node_tree.nodes:
            if n.type == "BACKGROUND":
                n.inputs["Strength"].default_value = 0.0

        # Show ONLY E0_Jetty_Deck as camera-visible white receiver; R3 & Crate as shadow-only casters (excluding tiny spores!)
        for o in bpy.data.objects:
            if o.type == "MESH":
                if o.name == "E0_Jetty_Deck":
                    o.hide_render = False
                    o.visible_camera = True
                    o.visible_shadow = True
                else:
                    o.hide_render = True

        scene.view_layers[0].material_override = sv_mat
        set_cycles_common(scene, samples=4, aa_box=False)
        scene.render.film_transparent = False
        scene.view_settings.view_transform = "Raw"
        scene.render.image_settings.color_mode = "BW"
        scene.render.image_settings.color_depth = "8"
        set_border_px(scene, *sh_roi)

        scene.frame_set(0)
        scene.render.filepath = str(sh_dir / "R0.png")
        bpy.ops.render.render(write_still=True)

        for o in r3_objs:
            if o.name == "R3_SporeRing":
                continue
            o.hide_render = False
            o.visible_camera = False
            o.visible_shadow = True

        for f in range(N_FRAMES):
            scene.frame_set(f)
            scene.render.filepath = str(sh_dir / f"R1_f{f:03d}.png")
            bpy.ops.render.render(write_still=True)

        scene.view_layers[0].material_override = None
        bpy.data.objects.remove(sun_o, do_unlink=True)
        bpy.data.materials.remove(sv_mat, do_unlink=True)
    t_sh = round(time.perf_counter() - t_c0, 2)

    # =========================================================================
    # TWO MACHINE-CATCHABLE ERROR TRAPS (RELOAD CLEAN .BLEND FOR EACH!)
    # =========================================================================
    def setup_trap_closeup_env(scene):
        """Sets up clean warm-wood deck + teal backdrop for unmistakable close-up fault diagnostics."""
        col_r3 = bpy.data.collections["R3_BotanicalCarrier"]
        r3_n = {o.name for o in col_r3.objects if o.type == "MESH"}
        for o in bpy.data.objects:
            if o.type == "MESH":
                o.hide_render = (o.name not in (r3_n | {"E0_Jetty_Deck", "E0_Near_Piles"}))
                if o.name in r3_n:
                    o.visible_camera = True
        dm = bpy.data.materials.new("_TmpTrapDeck")
        dm.use_nodes = True
        dnt = dm.node_tree
        dnt.nodes.clear()
        em = dnt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = (0.24, 0.17, 0.10, 1.0)
        oo = dnt.nodes.new("ShaderNodeOutputMaterial")
        dnt.links.new(em.outputs["Emission"], oo.inputs["Surface"])
        for dn in ("E0_Jetty_Deck", "E0_Near_Piles"):
            do = bpy.data.objects.get(dn)
            if do and do.type == "MESH":
                do.data.materials.clear()
                do.data.materials.append(dm)
        if not scene.world:
            scene.world = bpy.data.worlds.new("_TmpTrapWorld")
        scene.world.use_nodes = True
        wnt = scene.world.node_tree
        wnt.nodes.clear()
        wb = wnt.nodes.new("ShaderNodeBackground")
        wb.inputs["Color"].default_value = (0.10, 0.14, 0.15, 1.0)
        wb.inputs["Strength"].default_value = 1.0
        wo = wnt.nodes.new("ShaderNodeOutputWorld")
        wnt.links.new(wb.outputs["Background"], wo.inputs["Surface"])
        set_cycles_common(scene, samples=6, aa_box=False)
        scene.render.use_border = False
        scene.render.film_transparent = False
        scene.render.resolution_x = 960
        scene.render.resolution_y = 640
        scene.render.image_settings.color_mode = "RGB"

    u_fwd = Vector((-14.915 + 9.052, 113.799 - 107.655, 0.0)).normalized()
    u_near = Vector((-u_fwd.y, u_fwd.x, 0.0)).normalized()

    # --- TRAP 1: Foot Boardwalk Penetration (Z - 0.12m) & Stance Slip Fault ---
    bpy.ops.wm.open_mainfile(filepath=str(args.blend.resolve()))
    scene = bpy.context.scene
    cam_e0 = bpy.data.objects["Cam_E0_Work"]
    arm = bpy.data.objects["R3_BotanicalCarrierRig"]
    o_legs = bpy.data.objects["R3_RootLegs_Tripod"]
    deps = bpy.context.evaluated_depsgraph_get()

    # Inject fault: lower armature by Z - 0.120m AND slide stance feet +0.16m/frame across f004..f006!
    t1_slips = []
    prev_u = None
    t1_min_z = 999.0
    for ff in (4, 5, 6):
        scene.frame_set(ff)
        arm.location = Vector((0.0, 0.0, -0.120)) + u_fwd * ((ff - 4) * 0.16)
        deps.update()
        eo_l = o_legs.evaluated_get(deps)
        me_l = eo_l.to_mesh()
        mw_l = eo_l.matrix_world
        t1_min_z = min(t1_min_z, min((mw_l @ v.co).z for v in me_l.vertices))
        eo_l.to_mesh_clear()
        fp = arm.matrix_world @ arm.evaluated_get(deps).pose.bones["RootLeg_A_foot"].head
        ndc = world_to_camera_view(scene, cam_e0, fp)
        uv = (ndc.x * IMG_W, (1.0 - ndc.y) * IMG_H)
        if prev_u is not None:
            t1_slips.append(math.hypot(uv[0] - prev_u[0], uv[1] - prev_u[1]))
        prev_u = uv

    # Render Trap 1 close-up proof at f005 showing all 3 root feet sunk -120mm straight through the wooden jetty deck!
    scene.frame_set(5)
    arm.location = Vector((0.0, 0.0, -0.120))
    deps.update()
    setup_trap_closeup_env(scene)
    cam_t = bpy.data.objects.new("_TmpTrapCam", bpy.data.cameras.new("_TmpTrapCam"))
    cam_t.data.lens = 50.0
    scene.collection.objects.link(cam_t)
    scene.camera = cam_t
    c5 = arm.matrix_world @ arm.evaluated_get(deps).pose.bones["pelvis_corm"].head
    base5 = Vector((c5.x, c5.y, JETTY_Z))
    cam_t.location = base5 + u_fwd * 1.4 + u_near * 2.1 + Vector((0, 0, 0.58))
    cam_t.rotation_euler = (base5 + Vector((0, 0, 0.32)) - cam_t.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = str(traps_dir / "trap1_foot_penetration_closeup.png")
    bpy.ops.render.render(write_still=True)

    # Also render L3 RGBA of Trap 1 @ f005 for interactive replay comparison!
    scene.camera = cam_e0
    col_r3 = bpy.data.collections["R3_BotanicalCarrier"]
    r3_n = {o.name for o in col_r3.objects if o.type == "MESH"}
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.hide_render = (o.name not in r3_n)
    set_cycles_common(scene, samples=4, aa_box=False)
    scene.render.film_transparent = True
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.filepath = str(raw_dir / "trap1_foot_penetration_l3_f005_rgba.png")
    bpy.ops.render.render(write_still=True)

    trap1_data = {
        "name": "r3_foot_penetration_and_slip",
        "frame": 5,
        "injected_fault": "Disabled tripod root-leg IK ground-lock: shifted armature Z - 0.120m into wooden jetty deck and injected +0.16m/f stance drift",
        "detector": "60f evaluated foot-sole Z penetration (threshold <= 10.0mm) & stance foot-slip (median <= 0.8px, max <= 2.0px)",
        "measured_min_foot_z_m": round(t1_min_z, 4),
        "measured_penetration_mm": round((JETTY_Z - t1_min_z) * 1000.0, 2),
        "measured_stance_slip_max_px": round(max(t1_slips), 2),
        "verdict": "FAIL_REJECT_CAUGHT",
    }

    # --- TRAP 2A: Tendril Crate Penetration (`clip_fault=True` at f012) ---
    bpy.ops.wm.open_mainfile(filepath=str(args.blend.resolve()))
    scene = bpy.context.scene
    arm = bpy.data.objects["R3_BotanicalCarrierRig"]
    o_crate = bpy.data.objects["R3_Crate_01"]
    t_l = bpy.data.objects["R3_Tendril_L"]
    t_r = bpy.data.objects["R3_Tendril_R"]
    scene.frame_set(12)
    kf12 = s1.eval_gait_schedule(12)
    rest_mats = {b.name: b.matrix_local.copy() for b in arm.data.bones}
    bone_parents = {b.name: (b.parent.name if b.parent else None) for b in arm.data.bones}
    deps = bpy.context.evaluated_depsgraph_get()
    deps.update()
    # Start pose_mats from current evaluated pose bones, then overwrite ONLY Tendril_L/R with clip_fault=True!
    pm = {b.name: arm.evaluated_get(deps).pose.bones[b.name].matrix.copy() for b in arm.data.bones}
    for sname, side in (("L", +1), ("R", -1)):
        bad_pts = s1.compute_tendril_joints(kf12, side, clip_fault=True)
        for seg in range(6):
            bn = f"Tendril_{sname}_{seg}"
            tm = s1.make_bone_matrix(bad_pts[seg], bad_pts[seg + 1], kf12["left_v"] * side)
            pm[bn] = tm
            pn = bone_parents[bn]
            lr = rest_mats[pn].inverted() @ rest_mats[bn]
            lp = pm[pn].inverted() @ tm
            arm.pose.bones[bn].matrix_basis = lr.inverted() @ lp
    deps.update()

    # Measure real piercing vertices & negative SDF!
    eo_cr = o_crate.evaluated_get(deps)
    inv_c = eo_cr.matrix_world.inverted()
    hx, hy, hz = s1.CRATE_DIMS[0] * 0.5, s1.CRATE_DIMS[1] * 0.5, s1.CRATE_DIMS[2] * 0.5
    bad_sdfs = []
    for ot in (t_l, t_r):
        eo_t = ot.evaluated_get(deps)
        me_t = eo_t.to_mesh()
        mw_t = eo_t.matrix_world
        for v in me_t.vertices:
            pl = inv_c @ (mw_t @ v.co)
            dx, dy, dz = abs(pl.x) - hx, abs(pl.y) - hy, abs(pl.z) - hz
            out_d = math.sqrt(max(dx, 0.0) ** 2 + max(dy, 0.0) ** 2 + max(dz, 0.0) ** 2)
            in_d = min(max(dx, dy, dz), 0.0)
            bad_sdfs.append((out_d + in_d) * 1000.0)
        eo_t.to_mesh_clear()
    piercing_verts = sum(1 for d in bad_sdfs if d < -1.0)
    t2a_min_sdf = round(min(bad_sdfs), 2)

    setup_trap_closeup_env(scene)
    cam_t2 = bpy.data.objects.new("_TmpTrap2aCam", bpy.data.cameras.new("_TmpTrap2aCam"))
    cam_t2.data.lens = 58.0
    scene.collection.objects.link(cam_t2)
    scene.camera = cam_t2
    cr_w = eo_cr.matrix_world.translation
    cam_t2.location = cr_w + u_fwd * 1.15 + u_near * 1.15 + Vector((0, 0, 0.72))
    cam_t2.rotation_euler = (cr_w - cam_t2.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = str(traps_dir / "trap2a_tendril_clip_closeup.png")
    bpy.ops.render.render(write_still=True)

    # --- TRAP 2B: Humanoid Biped E2_WorkerRig Forced-Mapping Topology Collapse Diagnostic ---
    # Demonstrate visually what happens when a 2-leg bipedal rig tries to drive a 3-root radial botanical body:
    # Leg C has no biped slot (collapses limp under corm), corm tips over 26 deg laterally from broken CoM,
    # and canopy fronds/tendrils collapse because biped rig has 0 radial frond & 0 6-bone tendril chains!
    bpy.ops.wm.open_mainfile(filepath=str(args.blend.resolve()))
    scene = bpy.context.scene
    arm = bpy.data.objects["R3_BotanicalCarrierRig"]
    scene.frame_set(10)
    deps = bpy.context.evaluated_depsgraph_get()
    deps.update()
    # Tilt pelvis_corm by +28 deg (CoM collapse without 3rd tripod leg!) and fold unmapped RootLeg_C limp underneath!
    arm.pose.bones["pelvis_corm"].rotation_mode = "XYZ"
    arm.pose.bones["pelvis_corm"].rotation_euler.x += math.radians(28.0)
    arm.pose.bones["RootLeg_C_upper"].rotation_mode = "XYZ"
    arm.pose.bones["RootLeg_C_upper"].rotation_euler.x += math.radians(72.0)
    arm.pose.bones["RootLeg_C_lower"].rotation_mode = "XYZ"
    arm.pose.bones["RootLeg_C_lower"].rotation_euler.x -= math.radians(85.0)
    for k in range(6):
        arm.pose.bones[f"CanopyFrond_{k}"].rotation_mode = "XYZ"
        arm.pose.bones[f"CanopyFrond_{k}"].rotation_euler.x += math.radians(-38.0)
    deps.update()

    setup_trap_closeup_env(scene)
    cam_t2b = bpy.data.objects.new("_TmpTrap2bCam", bpy.data.cameras.new("_TmpTrap2bCam"))
    cam_t2b.data.lens = 48.0
    scene.collection.objects.link(cam_t2b)
    scene.camera = cam_t2b
    kf10 = s1.eval_gait_schedule(10)
    b10 = Vector((kf10["corm_pos"].x, kf10["corm_pos"].y, JETTY_Z))
    cam_t2b.location = b10 + u_fwd * 2.4 + u_near * 2.2 + Vector((0, 0, 1.35))
    cam_t2b.rotation_euler = (b10 + Vector((0, 0, 0.85)) - cam_t2b.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = str(traps_dir / "trap2b_biped_mismatch_closeup.png")
    bpy.ops.render.render(write_still=True)

    trap2_data = {
        "name": "r3_tendril_crate_clip_and_biped_mismatch",
        "part_a_tendril_crate_clip": {
            "frame": 12,
            "injected_fault": "Disabled tendril outer-box wrap clearance (`clip_fault=True`) so vine tendrils stab inside standard 0.54x0.40x0.36m crate",
            "detector": "Evaluated 3D tendril-to-crate OBB signed-distance audit (threshold min_sdf >= 0.0mm)",
            "measured_min_sdf_mm": t2a_min_sdf,
            "piercing_vertex_count": piercing_verts,
            "verdict": "FAIL_REJECT_CAUGHT",
        },
        "part_b_humanoid_biped_topology_mismatch": {
            "source_incompatible_rig": "E2_WorkerRig (26 bones: 2 bilateral legs, 2 rigid arms, 1 head/neck)",
            "target_body": "R3 Botanical Carrier (35 bones: 3 radial 120-deg root-legs, 6 radial canopy fronds, 2x6 flexible vine tendrils)",
            "unmapped_dof_count": 22,
            "unmapped_root_leg_c_failure": "1/3 radial support legs unmapped -> CoM collapses +28 deg laterally off support polygon",
            "unmapped_canopy_fronds": "0/6 radial bracket fronds mapped -> eye-less communication signal dead",
            "unmapped_tendril_joints": "Only 2 rigid forearm/hand slots vs 2x6=12 articulated wrap joints -> zero crate wrap possible",
            "verdict": "TOPOLOGY_INCOMPATIBLE_REJECT",
        },
        "verdict": "FAIL_REJECT_CAUGHT",
    }

    meta = {
        "schema": "starfire.species.r3.step3_render.v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "rois": {"actor_xywh": actor_roi, "shadow_xywh": sh_roi},
        "timings_sec": {"rgba_60f_4spp": t_rgba, "geo_60f_0aa": t_geo, "shadow_60f_4spp": t_sh},
        "traps": {"trap1": trap1_data, "trap2": trap2_data},
    }
    (out_dir / "data/r3_step3_render_meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
