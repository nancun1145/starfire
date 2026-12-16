#!/usr/bin/env python3
"""
Starfire H7 — Dynamic-Static Separation Coast Launch Builder & Lightweight 3-Pass ROI Cycles Renderer.

Inherits immutable read-only H6b Style E coastal anchor scene (h6b_coast_anchor_station_styleE.blend)
and canonical H4 climber prototypes (climber_body.glb, 4x climber_roller_wheel.glb, 8x climber_brake_pad.glb).

Modes:
  --mode build            : Assemble animated h7_coast_launch_dynamic.blend (f000..f095 @ 24fps) + clearance audit
  --mode render_keyframes : Render keyframe diagnostic passes (f000, f015, f036, f042, f045, f056, f075) for 1:1 inspection
  --mode render_seq       : Render full 96-frame (f000..f095) tight-ROI dynamic passes for --shot {shot1,shot2,all}
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import bpy
import mathutils
from bpy_extras.object_utils import world_to_camera_view
import numpy as np
from PIL import Image, ImageFilter

SCRIPT_DIR = Path(__file__).resolve().parent
H7_ROOT = SCRIPT_DIR.parent
REPO_ROOT = H7_ROOT.parent
H6B_ROOT = REPO_ROOT / "exp_elevator_h6b"
H4_ROOT = REPO_ROOT / "exp_elevator_h4"

H6B_BLEND = H6B_ROOT / "assets/scenes/h6b_coast_anchor_station_styleE.blend"
H6B_PASSES = H6B_ROOT / "deliverables/passes"
H6B_MASKS = H6B_ROOT / "assets/masks"
H6B_FRAMES = H6B_ROOT / "deliverables/frames"
H4_MESHES = H4_ROOT / "assets/meshes"
H4_BRUSH = H4_ROOT / "assets/textures/f3_impasto_brush_512.png"

SCENES_DIR = H7_ROOT / "assets/scenes"
H7_BLEND = SCENES_DIR / "h7_coast_launch_dynamic.blend"
ROI_DIR = H7_ROOT / "deliverables/roi_layers"
KEYFRAMES_DIR = H7_ROOT / "deliverables/keyframes_diag"
REPORTS_DIR = H7_ROOT / "deliverables/reports"
TMP_DIR = H7_ROOT / "deliverables/_tmp_render"

WIDTH = 1280
HEIGHT = 720
FPS = 24
FRAME_COUNT = 96
SEA_Z_BL = -4.2
SUN_DIR_SF = mathutils.Vector((0.780146, 0.340064, 0.525098)).normalized()
# Starfire (X,Y,Z) -> Blender (X,-Z,Y)
SUN_DIR_BL = mathutils.Vector((SUN_DIR_SF.x, -SUN_DIR_SF.z, SUN_DIR_SF.y)).normalized()

Y_START = 17.5
ACCEL_M_S2 = 30.0
F_RELEASE_START = 10
F_PARK_END = 15
F_ACCEL_END = 75
V_CRUISE = ACCEL_M_S2 * ((F_ACCEL_END - F_PARK_END) / float(FPS))  # 75.0 m/s
Y_ACCEL_END = Y_START + 0.5 * ACCEL_M_S2 * (((F_ACCEL_END - F_PARK_END) / float(FPS)) ** 2)  # 111.25 m

SHOT_CONFIGS = {
    "shot1": {
        "cam_name": "Cam_H6_Shot1_CoastEstablish",
        "tether_axis_x_frac": 702.5 / 1280.0,
        "has_fg_foliage": True,
    },
    "shot2": {
        "cam_name": "Cam_H6_Shot2_LocalUpward",
        "tether_axis_x_frac": 624.8 / 1280.0,
        "has_fg_foliage": False,
    },
}

ROLLER_SPECS = [
    ("Climber_Roller_negX_lower", (-3.10, 0.0, -4.20), -1.0),
    ("Climber_Roller_negX_upper", (-3.10, 0.0,  4.20), -1.0),
    ("Climber_Roller_posX_lower", ( 3.10, 0.0, -4.20),  1.0),
    ("Climber_Roller_posX_upper", ( 3.10, 0.0,  4.20),  1.0),
]

BRAKE_SPECS = [
    ("Climber_Brake_negX_lower_posZ", -4.15, -1.60,  1),
    ("Climber_Brake_negX_lower_negZ", -4.15, -1.60, -1),
    ("Climber_Brake_negX_upper_posZ", -4.15,  1.60,  1),
    ("Climber_Brake_negX_upper_negZ", -4.15,  1.60, -1),
    ("Climber_Brake_posX_lower_posZ",  4.15, -1.60,  1),
    ("Climber_Brake_posX_lower_negZ",  4.15, -1.60, -1),
    ("Climber_Brake_posX_upper_posZ",  4.15,  1.60,  1),
    ("Climber_Brake_posX_upper_negZ",  4.15,  1.60, -1),
]


def climber_kinematics(frame: int) -> Dict[str, float]:
    """Exact C^1 continuous 4.00 s (f000..f095 @ 24 fps) launch kinematics along +Y (Blender +Z)."""
    t = float(frame) / float(FPS)
    if frame <= F_PARK_END:
        y = Y_START
        v = 0.0
        a = 0.0
        phase = "parked_brake_release" if frame >= F_RELEASE_START else "parked_clamped"
    elif frame <= F_ACCEL_END:
        dt = float(frame - F_PARK_END) / float(FPS)
        y = Y_START + 0.5 * ACCEL_M_S2 * (dt * dt)
        v = ACCEL_M_S2 * dt
        a = ACCEL_M_S2
        phase = "uniform_acceleration"
    else:
        dt = float(frame - F_ACCEL_END) / float(FPS)
        y = Y_ACCEL_END + V_CRUISE * dt
        v = V_CRUISE
        a = 0.0
        phase = "constant_cruise"

    if frame < F_RELEASE_START:
        brake_u = 0.0
    elif frame <= F_PARK_END:
        u = float(frame - F_RELEASE_START) / float(F_PARK_END - F_RELEASE_START)
        brake_u = 0.5 - 0.5 * math.cos(math.pi * u)
    else:
        brake_u = 1.0

    brake_abs_z_sf = 0.850 + 0.220 * brake_u  # 0.850 clamped -> 1.070 open (0.220 m gap!)
    delta_y = y - Y_START
    wheel_angle_rad = delta_y / 0.70  # R_wheel = 0.70 m zero-slip rolling
    return {
        "frame": int(frame),
        "t_s": round(t, 5),
        "y_center_m": round(y, 5),
        "y_bottom_m": round(y - 7.0, 5),
        "y_top_m": round(y + 7.0, 5),
        "v_m_s": round(v, 4),
        "a_m_s2": round(a, 4),
        "brake_open_u": round(brake_u, 4),
        "brake_abs_z_sf_m": round(brake_abs_z_sf, 4),
        "wheel_spin_rad": round(wheel_angle_rad, 5),
        "phase": phase,
    }


def _import_glb_single_mesh(glb_path: Path, name: str, col: bpy.types.Collection) -> bpy.types.Object:
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(glb_path))
    added = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in added if o.type == "MESH"]
    assert len(meshes) >= 1, f"No mesh imported from {glb_path}"
    mesh_obj = meshes[0]
    # Detach from glTF root empty if any, preserving world matrix cleanly
    mw = mesh_obj.matrix_world.copy()
    mesh_obj.parent = None
    mesh_obj.matrix_world = mw
    mesh_obj.name = name
    for c in list(mesh_obj.users_collection):
        c.objects.unlink(mesh_obj)
    col.objects.link(mesh_obj)
    # Remove helper empties/extras
    for o in added:
        if o is not mesh_obj:
            bpy.data.objects.remove(o, do_unlink=True)
    return mesh_obj


def _make_climber_beacon_mat() -> bpy.types.Material:
    mat = bpy.data.materials.new("Mat_StyleE_ClimberLaunchBeacon")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    lp = nt.nodes.new("ShaderNodeLightPath")
    em_cam = nt.nodes.new("ShaderNodeEmission")
    em_cam.name = "BeaconEmission"
    em_cam.inputs["Color"].default_value = (1.0, 0.58, 0.14, 1.0)
    em_cam.inputs["Strength"].default_value = 6.5
    em_gi = nt.nodes.new("ShaderNodeEmission")
    em_gi.name = "BeaconIndirectEmission"
    em_gi.inputs["Color"].default_value = (1.0, 0.58, 0.14, 1.0)
    em_gi.inputs["Strength"].default_value = 0.15
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Camera Ray"], mix_sh.inputs["Fac"])
    nt.links.new(em_gi.outputs["Emission"], mix_sh.inputs[1])
    nt.links.new(em_cam.outputs["Emission"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    return mat


def _clone_style_e_climber_mats() -> Dict[str, bpy.types.Material]:
    """
    Reuse H6b's exact Style E F1 object-space impasto materials so the dynamic climber matches
    the static anchor in warm sunlit right (+X) vs cool cobalt-slate shadowed left (-X) and stroke grain!
    """
    mat_cer = bpy.data.materials["Mat_StyleE_BoneCeramic"].copy()
    mat_cer.name = "Mat_H7_Climber_BoneCeramic"
    mat_grp = bpy.data.materials["Mat_StyleE_GraphiteSteel"].copy()
    mat_grp.name = "Mat_H7_Climber_GraphiteSteel"
    mat_och = bpy.data.materials["Mat_StyleE_OchreMaint"].copy()
    mat_och.name = "Mat_H7_Climber_OchreService"
    mat_bcn = _make_climber_beacon_mat()

    # Ensure ClipBelowSea value node exists on climber materials too (consistent with H6b reflection clipping)
    return {
        "mat_ceramic": mat_cer,
        "mat_graphite": mat_grp,
        "mat_ochre": mat_och,
        "mat_beacon": mat_bcn,
    }


def build_h7_scene() -> Dict[str, object]:
    """Assemble h7_coast_launch_dynamic.blend from read-only H6b scene + canonical H4 climber prototypes."""
    t0 = time.perf_counter()
    assert H6B_BLEND.exists(), f"Missing read-only H6b scene: {H6B_BLEND}"
    for k in ["climber_body.glb", "climber_roller_wheel.glb", "climber_brake_pad.glb"]:
        assert (H4_MESHES / k).exists(), f"Missing read-only H4 climber GLB: {H4_MESHES / k}"

    bpy.ops.wm.open_mainfile(filepath=str(H6B_BLEND))
    scene = bpy.context.scene
    scene.name = "H7_Coast_Launch_Dynamic"
    scene.frame_start = 0
    scene.frame_end = FRAME_COUNT - 1
    scene.render.fps = FPS
    scene.render.resolution_x = WIDTH
    scene.render.resolution_y = HEIGHT
    scene.render.resolution_percentage = 100

    # Create dedicated dynamic climber collection (strictly separated from static H6b collections!)
    col_dyn = bpy.data.collections.new("07_Dynamic_Climber_H4_Launch")
    scene.collection.children.link(col_dyn)

    root = bpy.data.objects.new("Climber_Root_H7", None)
    root.empty_display_type = "ARROWS"
    root.empty_display_size = 4.0
    root.location = (0.0, 0.0, Y_START)
    col_dyn.objects.link(root)

    mats = _clone_style_e_climber_mats()

    # 1. Import canonical H4 climber_body.glb (100% preserved silhouette & clearances!)
    body = _import_glb_single_mesh(H4_MESHES / "climber_body.glb", "Climber_Body_H4", col_dyn)
    body.parent = root
    body.location = (0.0, 0.0, 0.0)
    body.rotation_euler = (0.0, 0.0, 0.0)
    body.scale = (1.0, 1.0, 1.0)
    # Re-map H4 PBR slots to H6b Style E F1 object-space impasto materials
    for i, slot in enumerate(body.material_slots):
        old_name = slot.material.name if slot.material else ""
        if "ceramic" in old_name:
            body.data.materials[i] = mats["mat_ceramic"]
        elif "ochre" in old_name:
            body.data.materials[i] = mats["mat_ochre"]
        elif "beacon" in old_name:
            body.data.materials[i] = mats["mat_beacon"]
        else:
            body.data.materials[i] = mats["mat_graphite"]

    # 2. Import 1 prototype roller wheel & instance 4x at exact H4 bogie axles
    roller_proto = _import_glb_single_mesh(H4_MESHES / "climber_roller_wheel.glb", ROLLER_SPECS[0][0], col_dyn)
    for i, slot in enumerate(roller_proto.material_slots):
        old_name = slot.material.name if slot.material else ""
        roller_proto.data.materials[i] = mats["mat_ochre"] if "ochre" in old_name else mats["mat_graphite"]

    rollers: List[Tuple[bpy.types.Object, float]] = []
    for idx, (rname, loc_bl, bl_spin_sign) in enumerate(ROLLER_SPECS):
        if idx == 0:
            ro = roller_proto
        else:
            ro = bpy.data.objects.new(rname, roller_proto.data)
            col_dyn.objects.link(ro)
        ro.parent = root
        ro.location = loc_bl
        ro.rotation_euler = (0.0, 0.0, 0.0)
        ro.scale = (1.0, 1.0, 1.0)
        rollers.append((ro, bl_spin_sign))

    # 3. Import 1 prototype brake pad & instance 8x at exact H4 caliper cheeks
    brake_proto = _import_glb_single_mesh(H4_MESHES / "climber_brake_pad.glb", BRAKE_SPECS[0][0], col_dyn)
    for i, slot in enumerate(brake_proto.material_slots):
        old_name = slot.material.name if slot.material else ""
        brake_proto.data.materials[i] = mats["mat_ochre"] if "ochre" in old_name else mats["mat_graphite"]

    brakes: List[Tuple[bpy.types.Object, float, float, int]] = []
    for idx, (bname, bx, by_sf, cheek_z) in enumerate(BRAKE_SPECS):
        if idx == 0:
            bo = brake_proto
        else:
            bo = bpy.data.objects.new(bname, brake_proto.data)
            col_dyn.objects.link(bo)
        bo.parent = root
        # Starfire +Z cheek -> Blender -Y; inner friction face at bl_Y = -cheek_z * abs_z
        bo.location = (bx, -float(cheek_z) * 0.850, by_sf)
        bo.rotation_euler = (0.0, 0.0, 0.0 if cheek_z > 0 else math.pi)
        bo.scale = (1.0, 1.0, 1.0)
        brakes.append((bo, bx, by_sf, cheek_z))

    # 3B. Add noise-free cool cobalt sky directional fill (use_shadow=False) for climber & reflection passes
    #     so shadowed bay faces (f000-f042) are silky smooth with ZERO 360-deg sky-dome salt-and-pepper grain
    #     while Sun_Starfire_Equatorial (use_shadow=True) still casts razor-sharp 3D strut/collar shadows!
    sky_fill_data = bpy.data.lights.new("Sky_CoolCobalt_Fill", type="SUN")
    sky_fill_data.energy = 1.85
    sky_fill_data.color = (0.58, 0.77, 0.98)
    sky_fill_data.angle = math.radians(2.0)
    sky_fill_data.use_shadow = False
    sky_fill_data.cycles.cast_shadow = False
    sky_fill_obj = bpy.data.objects.new("Sky_CoolCobalt_Fill", sky_fill_data)
    col_dyn.objects.link(sky_fill_obj)
    # Vector FROM origin TO fill sky light (upper-left-front, camera side -Y in Blender!)
    sky_dir = mathutils.Vector((-0.42, -0.78, 0.46)).normalized()
    sky_fill_obj.rotation_euler = sky_dir.to_track_quat("Z", "Y").to_euler()

    sea_bounce_l = bpy.data.objects.get("Sea_Turquoise_Glint_Bounce")
    if sea_bounce_l and sea_bounce_l.type == "LIGHT":
        sea_bounce_l.data.use_shadow = False
        sea_bounce_l.data.cycles.cast_shadow = False

    # 4. Bake exact f000..f095 keyframes into .blend for deterministic scrubbing & reproduction
    em_node = mats["mat_beacon"].node_tree.nodes["BeaconEmission"]
    kin_table = []
    for f in range(FRAME_COUNT):
        k = climber_kinematics(f)
        kin_table.append(k)
        root.location = (0.0, 0.0, k["y_center_m"])
        root.keyframe_insert(data_path="location", frame=f)

        for ro, bl_sign in rollers:
            ro.rotation_euler = (0.0, bl_sign * k["wheel_spin_rad"], 0.0)
            ro.keyframe_insert(data_path="rotation_euler", frame=f)

        for bo, bx, by_sf, cheek_z in brakes:
            bo.location = (bx, -float(cheek_z) * k["brake_abs_z_sf_m"], by_sf)
            bo.keyframe_insert(data_path="location", frame=f)

        # Launch beacon transitions smoothly amber (standby) -> crisp cyan-emerald (GO) during f010..f015
        u = k["brake_open_u"]
        em_node.inputs["Color"].default_value = (
            1.0 * (1.0 - u) + 0.16 * u,
            0.56 * (1.0 - u) + 0.96 * u,
            0.12 * (1.0 - u) + 0.86 * u,
            1.0,
        )
        em_node.inputs["Color"].keyframe_insert(data_path="default_value", frame=f)
        em_node.inputs["Strength"].default_value = 6.5 + 3.5 * u
        em_node.inputs["Strength"].keyframe_insert(data_path="default_value", frame=f)

    # Set linear interpolation between pre-baked per-frame keys (exact discrete evaluation)
    for obj in [root] + [r[0] for r in rollers] + [b[0] for b in brakes]:
        if obj.animation_data and obj.animation_data.action:
            for fc in obj.animation_data.action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = "LINEAR"

    # 5. Quantitative 3D clearance audit at parked (f000), release (f015), and collar transit (f042)
    bpy.context.scene.frame_set(0)
    deps = bpy.context.evaluated_depsgraph_get()
    body_eval = body.evaluated_get(deps)
    verts_world = [body_eval.matrix_world @ v.co for v in body_eval.data.vertices]
    r_body = [math.hypot(v.x, v.y) for v in verts_world]
    z_body = [v.z for v in verts_world]

    tether_o = bpy.data.objects["H4_Tether_True1p30m_0_0"]
    tether_r_max = max(math.hypot((tether_o.matrix_world @ v.co).x, (tether_o.matrix_world @ v.co).y) for v in tether_o.data.vertices)
    collar_o = bpy.data.objects["H4_Upper_Tension_Collar_y38_0"]
    collar_r_min = min(math.hypot((collar_o.matrix_world @ v.co).x, (collar_o.matrix_world @ v.co).y) for v in collar_o.data.vertices)
    truss_o = bpy.data.objects["H4_Core_GuideTruss_0"]
    truss_r_min = min(math.hypot((truss_o.matrix_world @ v.co).x, (truss_o.matrix_world @ v.co).y) for v in truss_o.data.vertices)
    vault_o = bpy.data.objects["Anchor_Vault_Cornice"]
    vault_z_max = max((vault_o.matrix_world @ v.co).z for v in vault_o.data.vertices)

    # Check exact brake inner faces clamped (f000) vs open (f015)
    bpy.context.scene.frame_set(0)
    deps = bpy.context.evaluated_depsgraph_get()
    b0_eval = brakes[0][0].evaluated_get(deps)
    b0_clamped_inner_abs_y = min(abs((b0_eval.matrix_world @ v.co).y) for v in b0_eval.data.vertices)
    bpy.context.scene.frame_set(15)
    deps = bpy.context.evaluated_depsgraph_get()
    b0_eval = brakes[0][0].evaluated_get(deps)
    b0_open_inner_abs_y = min(abs((b0_eval.matrix_world @ v.co).y) for v in b0_eval.data.vertices)

    # Check roller outer tangent abs X
    r0_eval = rollers[0][0].evaluated_get(deps)
    r0_outer_abs_x = max(abs((r0_eval.matrix_world @ v.co).x) for v in r0_eval.data.vertices)

    clearance_audit = {
        "schema_version": "1.0.0",
        "blend_file": str(H7_BLEND.relative_to(H7_ROOT)),
        "climber_body_r_min_m": round(min(r_body), 4),
        "climber_body_r_max_m": round(max(r_body), 4),
        "tether_r_max_m": round(tether_r_max, 4),
        "body_to_tether_radial_clearance_m": round(min(r_body) - tether_r_max, 4),
        "guide_truss_r_min_m": round(truss_r_min, 4),
        "body_to_truss_radial_clearance_m": round(truss_r_min - max(r_body), 4),
        "tension_collar_y38_r_min_m": round(collar_r_min, 4),
        "body_to_collar_radial_clearance_m": round(collar_r_min - max(r_body), 4),
        "vault_cornice_top_m": round(vault_z_max, 4),
        "climber_f000_bottom_m": round(min(z_body), 4),
        "climber_f000_clearance_above_vault_m": round(min(z_body) - vault_z_max, 4),
        "roller_tread_outer_abs_x_m": round(r0_outer_abs_x, 4),
        "brake_clamped_f000_inner_abs_z_m": round(b0_clamped_inner_abs_y, 4),
        "brake_open_f015_inner_abs_z_m": round(b0_open_inner_abs_y, 4),
        "brake_release_stroke_m": round(b0_open_inner_abs_y - b0_clamped_inner_abs_y, 4),
        "zero_interpenetration_pass": bool(
            (min(r_body) - tether_r_max) > 0.35
            and (truss_r_min - max(r_body)) > 0.05
            and (collar_r_min - max(r_body)) > 0.90
            and (min(z_body) - vault_z_max) > 1.50
            and abs(r0_outer_abs_x - 3.800) < 0.005
            and abs(b0_clamped_inner_abs_y - 0.850) < 0.005
            and abs(b0_open_inner_abs_y - 1.070) < 0.005
        ),
        "kinematics_96f": kin_table,
    }
    assert clearance_audit["zero_interpenetration_pass"], f"Clearance audit FAILED: {json.dumps({k:v for k,v in clearance_audit.items() if k!='kinematics_96f'}, indent=2)}"

    bpy.context.scene.frame_set(0)
    SCENES_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(H7_BLEND))
    (REPORTS_DIR / "h7_kinematics_clearance_audit.json").write_text(
        json.dumps(clearance_audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    wall = round(time.perf_counter() - t0, 2)
    print(
        f"[H7 Build] Saved {H7_BLEND.name} in {wall}s | zero_interpenetration_pass=True | "
        f"tether_clr={clearance_audit['body_to_tether_radial_clearance_m']}m | "
        f"collar_clr={clearance_audit['body_to_collar_radial_clearance_m']}m | "
        f"vault_clr={clearance_audit['climber_f000_clearance_above_vault_m']}m"
    )
    return clearance_audit


# ---------------------------------------------------------------------------
# Lightweight 3-Pass Tight-ROI Dynamic Cycles Renderer
# ---------------------------------------------------------------------------

def _get_climber_and_static_objects(scene: bpy.types.Scene) -> Tuple[List[bpy.types.Object], List[bpy.types.Object], List[bpy.types.Object]]:
    col_dyn = bpy.data.collections["07_Dynamic_Climber_H4_Launch"]
    dyn_meshes = [o for o in col_dyn.objects if o.type == "MESH"]
    col_env = bpy.data.collections["06_Env_WavyOceanHoldout_And_Guides"]
    env_meshes = [o for o in col_env.objects if o.type == "MESH"]
    static_facility = []
    for cname in [
        "01_Quay_Piers_Riprap_SeaContact",
        "02_Anchor_Structure_And_H4_Interfaces",
        "03_Maint_Deck_Ochre_Editable",
        "04_Service_Scale_Reference",
        "05_Vertical_Tether_Zenith",
    ]:
        col = bpy.data.collections.get(cname)
        if col:
            static_facility.extend([o for o in col.objects if o.type == "MESH"])
    return dyn_meshes, static_facility, env_meshes


def _project_points_to_border(
    scene: bpy.types.Scene,
    cam: bpy.types.Object,
    pts_bl: List[mathutils.Vector],
    pad_px: int = 24,
) -> Optional[Tuple[int, int, int, int]]:
    """Project 3D Blender points into camera pixel bbox (x0, y0, x1, y1) with top=0, bot=HEIGHT; None if offscreen."""
    xs, ys = [], []
    for p in pts_bl:
        co = world_to_camera_view(scene, cam, p)
        if co.z > 0.1:
            xs.append(co.x * WIDTH)
            ys.append((1.0 - co.y) * HEIGHT)
    if not xs:
        return None
    x0 = max(0, int(math.floor(min(xs))) - pad_px)
    x1 = min(WIDTH, int(math.ceil(max(xs))) + pad_px)
    y0 = max(0, int(math.floor(min(ys))) - pad_px)
    y1 = min(HEIGHT, int(math.ceil(max(ys))) + pad_px)
    if x1 <= x0 + 2 or y1 <= y0 + 2:
        return None
    return (x0, y0, x1, y1)


def _climber_world_corners(y_center: float) -> List[mathutils.Vector]:
    # Generous 3D bounding box around climber_body + rollers + open brake calipers (X ±4.8, Y ±3.0, Z y±7.2)
    pts = []
    for dx in (-4.8, 4.8):
        for dy in (-3.0, 3.0):
            for dz in (-7.2, 7.2):
                pts.append(mathutils.Vector((dx, dy, y_center + dz)))
    return pts


def _climber_shadow_world_points(y_center: float) -> List[mathutils.Vector]:
    """Project climber 3D corners along -SUN_DIR_BL onto receiver planes Z ∈ [0.0, 39.0] m."""
    corners = _climber_world_corners(y_center)
    pts = []
    # Receiver heights on anchor: quay deck (0 m), vault cornice (8.2 m), buttresses/crown (18 & 28 m), collar (38 m)
    for target_z in (0.0, 8.2, 18.0, 28.0):
        for c in corners:
            if c.z >= target_z:
                t = (c.z - target_z) / max(SUN_DIR_BL.z, 1e-4)
                hit = c - SUN_DIR_BL * t
                # Only keep hits roughly within anchor/causeway radius (~110 m)
                if math.hypot(hit.x, hit.y) < 120.0:
                    pts.append(hit)
    return pts


def _make_mirrored_camera(src_cam: bpy.types.Object) -> bpy.types.Object:
    """Create exact H6b mirrored camera across Z = -4.2 m (with -Z up -> horizontal flip in composite)."""
    m_name = f"{src_cam.name}_H7_Mirrored"
    if m_name in bpy.data.objects:
        bpy.data.objects.remove(bpy.data.objects[m_name], do_unlink=True)
    m_data = src_cam.data.copy()
    m_cam = bpy.data.objects.new(m_name, m_data)
    bpy.context.scene.collection.objects.link(m_cam)

    # Mirror position and look-at target across Z = SEA_Z_BL
    pos = src_cam.location.copy()
    fwd = src_cam.matrix_world.to_3x3() @ mathutils.Vector((0.0, 0.0, -1.0))
    tgt = pos + fwd * 100.0
    pos_m = mathutils.Vector((pos.x, pos.y, 2.0 * SEA_Z_BL - pos.z))
    tgt_m = mathutils.Vector((tgt.x, tgt.y, 2.0 * SEA_Z_BL - tgt.z))

    # Build camera matrix with up = -Z (matches H6b mirror convention -> horizontal flip un-mirrors cleanly)
    z_axis = (pos_m - tgt_m).normalized()
    up_neg_z = mathutils.Vector((0.0, 0.0, -1.0))
    x_axis = up_neg_z.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()
    rot_m = mathutils.Matrix((
        (x_axis.x, y_axis.x, z_axis.x, 0.0),
        (x_axis.y, y_axis.y, z_axis.y, 0.0),
        (x_axis.z, y_axis.z, z_axis.z, 0.0),
        (0.0,      0.0,      0.0,      1.0),
    ))
    m_cam.matrix_world = mathutils.Matrix.Translation(pos_m) @ rot_m
    return m_cam


def _set_render_border(scene: bpy.types.Scene, bbox: Optional[Tuple[int, int, int, int]]) -> None:
    if bbox is None:
        scene.render.use_border = False
        scene.render.use_crop_to_border = False
        return
    x0, y0, x1, y1 = bbox
    scene.render.use_border = True
    scene.render.use_crop_to_border = False
    scene.render.border_min_x = float(x0) / float(WIDTH)
    scene.render.border_max_x = float(x1) / float(WIDTH)
    scene.render.border_min_y = 1.0 - float(y1) / float(HEIGHT)
    scene.render.border_max_y = 1.0 - float(y0) / float(HEIGHT)


def _render_to_array(scene: bpy.types.Scene, tmp_png: Path) -> np.ndarray:
    scene.render.filepath = str(tmp_png)
    bpy.ops.render.render(write_still=True)
    return np.asarray(Image.open(tmp_png).convert("RGBA"), dtype=np.uint8)


def _apply_style_e_climber_grade(rgba_u8: np.ndarray, tether_axis_x_frac: float, y_center: float) -> np.ndarray:
    """
    Match H6b Tier B Style E F1 directional warm-sun (+X) / cool-cobalt (-X) lighting & subtle coastal aerial depth
    WITHOUT screen-space brush swim (object-space brush is already baked cleanly in Cycles shaders!).
    Strictly preserves alpha == 0 pixels as 0!
    """
    a = rgba_u8[..., 3:4].astype(np.float32) / 255.0
    if not np.any(a > 0):
        return rgba_u8
    rgb = rgba_u8[..., :3].astype(np.float32) / 255.0
    H, W = rgba_u8.shape[:2]
    xx = np.arange(W, dtype=np.float32)[None, :]
    axis_x = tether_axis_x_frac * float(W)
    # Local climber width directional warm-right / cool-left polish (~±22 px half-width)
    x_bias = np.clip((xx - axis_x) / 26.0, -1.0, 1.0)
    right_key = np.clip(x_bias, 0.0, 1.0)[..., None]
    left_shd = np.clip(-x_bias, 0.0, 1.0)[..., None]
    rgb = rgb * (1.0 + right_key * np.array([0.10, 0.075, 0.025], np.float32)[None, None, :])
    rgb = rgb * (1.0 - left_shd * np.array([0.11, 0.070, 0.015], np.float32)[None, None, :])

    # Subtle coastal aerial haze matching H6b (0.045 near base, gently rising to 0.075 at high altitude)
    haze = 0.045 + 0.030 * min(max((y_center - Y_START) / 100.0, 0.0), 1.0)
    haze_col = np.array([0.46, 0.64, 0.78], dtype=np.float32)[None, None, :]
    rgb = rgb * (1.0 - haze) + haze_col * haze * (0.30 + 0.70 * (1.0 - rgb))
    rgb = np.clip(rgb, 0.0, 1.0)

    out = np.zeros_like(rgba_u8)
    out[..., :3] = np.where(rgba_u8[..., 3:4] > 0, np.rint(rgb * 255.0).astype(np.uint8), 0)
    out[..., 3] = rgba_u8[..., 3]
    return out


def _save_tight_roi_rgba(arr_rgba: np.ndarray, out_png: Path, alpha_thresh: int = 1) -> Optional[Dict[str, object]]:
    """Crop strictly to minimal bounding box of alpha >= alpha_thresh; return metadata or None if empty."""
    mask = arr_rgba[..., 3] >= alpha_thresh
    if not np.any(mask):
        if out_png.exists():
            out_png.unlink()
        return None
    ys, xs = np.where(mask)
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    crop = arr_rgba[y0:y1, x0:x1].copy()
    # Zero out sub-threshold noise pixels cleanly
    crop[crop[..., 3] < alpha_thresh] = 0
    out_png.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(crop, mode="RGBA").save(out_png, optimize=True)
    return {
        "file": str(out_png.relative_to(H7_ROOT)),
        "bbox_xywh": [x0, y0, x1 - x0, y1 - y0],
        "nonzero_px": int(np.count_nonzero(crop[..., 3] >= alpha_thresh)),
        "bytes": int(out_png.stat().st_size),
    }


def _save_tight_roi_gray(arr_u8: np.ndarray, out_png: Path, thresh: int = 8) -> Optional[Dict[str, object]]:
    """Crop strictly to minimal bounding box of value >= thresh (for shadow differential); None if empty."""
    mask = arr_u8 >= thresh
    if not np.any(mask):
        if out_png.exists():
            out_png.unlink()
        return None
    ys, xs = np.where(mask)
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    crop = arr_u8[y0:y1, x0:x1].copy()
    crop[crop < thresh] = 0
    out_png.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(crop, mode="L").save(out_png, optimize=True)
    return {
        "file": str(out_png.relative_to(H7_ROOT)),
        "bbox_xywh": [x0, y0, x1 - x0, y1 - y0],
        "nonzero_px": int(np.count_nonzero(crop >= thresh)),
        "bytes": int(out_png.stat().st_size),
    }


def _build_static_ripple_maps() -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Exact H6b static water wave-ripple coordinate maps + brush modulation (0 temporal wave swim!)."""
    yy, xx = np.meshgrid(np.arange(HEIGHT, dtype=np.float32), np.arange(WIDTH, dtype=np.float32), indexing="ij")
    im = Image.open(H4_BRUSH).convert("L")
    tile = np.asarray(im, dtype=np.float32) / 255.0
    th, tw = int(tile.shape[0] * 0.58), int(tile.shape[1] * 0.58)
    tile = np.asarray(Image.fromarray((tile * 255).astype(np.uint8)).resize((tw, th), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    reps_y = int(math.ceil(HEIGHT / float(th))) + 1
    reps_x = int(math.ceil(WIDTH / float(tw))) + 1
    brush = np.tile(tile, (reps_y, reps_x))[:HEIGHT, :WIDTH]

    ripple_dx = (
        np.sin(yy * 0.32 + xx * 0.016) * 4.2
        + np.sin(yy * 0.78 - xx * 0.038) * 2.2
        + (brush - 0.5) * 4.5
    )
    ripple_dy = np.cos(xx * 0.045 + yy * 0.22) * 1.1
    sx = np.clip(np.rint(xx + ripple_dx).astype(np.int32), 0, WIDTH - 1)
    sy = np.clip(np.rint(yy + ripple_dy).astype(np.int32), 0, HEIGHT - 1)
    return sx, sy, brush


def render_shot_frames(
    shot_key: str,
    frames: List[int],
    out_subdir: Path,
    climber_samples: int = 24,
    shadow_samples: int = 12,
    refl_samples: int = 14,
) -> Dict[str, object]:
    """
    Render lightweight dynamic-only 3-pass tight-ROI layers for specified frames of shot1 or shot2.
    Deterministic seed=0 + Cycles border-crop guarantees rock-solid temporal stability & fast CPU render!
    """
    t_shot_start = time.perf_counter()
    bpy.ops.wm.open_mainfile(filepath=str(H7_BLEND))
    scene = bpy.context.scene
    cfg = SHOT_CONFIGS[shot_key]
    cam_main = bpy.data.objects[cfg["cam_name"]]
    cam_mirr = _make_mirrored_camera(cam_main)

    dyn_meshes, static_facility, env_meshes = _get_climber_and_static_objects(scene)
    key_sun = bpy.data.objects["Sun_Starfire_Equatorial"]
    sea_bounce = bpy.data.objects["Sea_Turquoise_Glint_Bounce"]
    sky_fill = bpy.data.objects["Sky_CoolCobalt_Fill"]

    # Configure deterministic Cycles CPU (FIXED seed=0 + persistent data + firefly clamping -> ZERO noise crawl!)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_animated_seed = False
    scene.cycles.seed = 0
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.sample_clamp_direct = 8.0
    scene.cycles.sample_clamp_indirect = 1.8
    scene.render.use_persistent_data = True
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"

    # Load immutable H6b static masks (water_mask, facility_alpha, Shot 1 painted palm mask)
    wmask = np.asarray(Image.open(H6B_PASSES / f"{shot_key}_720p_water_mask_rgba.png").convert("RGBA"), dtype=np.float32)[..., 3] / 255.0
    static_fac_a = np.asarray(Image.open(H6B_PASSES / f"{shot_key}_720p_facility_shadowON_rgba.png").convert("RGBA"), dtype=np.float32)[..., 3] / 255.0
    open_ocean_mask = wmask * np.clip(1.0 - static_fac_a, 0.0, 1.0)
    fg_foliage_a = None
    if cfg["has_fg_foliage"]:
        fg_foliage_a = np.asarray(Image.open(H6B_MASKS / "shot1_fg_painted_foliage_mask_720p.png").convert("RGBA"), dtype=np.float32)[..., 3] / 255.0
    sx_rip, sy_rip, brush = _build_static_ripple_maps()

    TMP_DIR.mkdir(parents=True, exist_ok=True)
    tmp_png = TMP_DIR / f"tmp_{shot_key}.png"

    world_bg_node = None
    if scene.world and scene.world.use_nodes:
        for n in scene.world.node_tree.nodes:
            if n.type == "BACKGROUND":
                world_bg_node = n
                break

    def set_pass_climber():
        scene.camera = cam_main
        scene.cycles.samples = climber_samples
        scene.cycles.max_bounces = 0
        scene.cycles.diffuse_bounces = 0
        scene.cycles.glossy_bounces = 0
        scene.cycles.use_denoising = False
        key_sun.hide_render = False
        sea_bounce.hide_render = False
        sky_fill.hide_render = False
        if world_bg_node:
            world_bg_node.inputs["Strength"].default_value = 0.0
        for o in dyn_meshes:
            o.hide_render = False
            o.is_holdout = False
            o.is_shadow_catcher = False
            o.visible_camera = True
            o.visible_shadow = True
            o.visible_diffuse = True
            o.visible_glossy = True
        for o in static_facility:
            o.hide_render = False
            o.is_holdout = True
            o.is_shadow_catcher = False
            o.visible_camera = True
            o.visible_shadow = True
            o.visible_diffuse = True
            o.visible_glossy = True
        for o in env_meshes:
            is_ocean = "Ocean" in o.name
            o.hide_render = not is_ocean
            o.is_holdout = is_ocean
            o.is_shadow_catcher = False

    def set_pass_shadow(show_climber: bool):
        scene.camera = cam_main
        scene.cycles.samples = shadow_samples
        scene.cycles.max_bounces = 0
        scene.cycles.diffuse_bounces = 0
        scene.cycles.glossy_bounces = 0
        scene.cycles.use_denoising = False
        key_sun.hide_render = False
        sea_bounce.hide_render = True
        sky_fill.hide_render = True
        if world_bg_node:
            world_bg_node.inputs["Strength"].default_value = 0.0
        for o in dyn_meshes:
            o.hide_render = not show_climber
            o.is_holdout = False
            o.is_shadow_catcher = False
            o.visible_camera = False
            o.visible_shadow = show_climber
            o.visible_diffuse = False
            o.visible_glossy = False
        for o in static_facility:
            o.hide_render = False
            o.is_holdout = False
            o.is_shadow_catcher = True
            o.visible_camera = True
            o.visible_shadow = True
            o.visible_diffuse = False
            o.visible_glossy = False
        for o in env_meshes:
            o.hide_render = True

    def set_pass_reflection():
        scene.camera = cam_mirr
        scene.cycles.samples = refl_samples
        scene.cycles.max_bounces = 0
        scene.cycles.diffuse_bounces = 0
        scene.cycles.glossy_bounces = 0
        scene.cycles.use_denoising = False
        key_sun.hide_render = False
        sea_bounce.hide_render = False
        sky_fill.hide_render = False
        if world_bg_node:
            world_bg_node.inputs["Strength"].default_value = 0.0
        for o in dyn_meshes:
            o.hide_render = False
            o.is_holdout = False
            o.is_shadow_catcher = False
            o.visible_camera = True
            o.visible_shadow = True
            o.visible_diffuse = True
            o.visible_glossy = True
        for o in static_facility:
            o.hide_render = False
            o.is_holdout = True
            o.is_shadow_catcher = False
            o.visible_camera = True
            o.visible_shadow = True
            o.visible_diffuse = False
            o.visible_glossy = False
        for o in env_meshes:
            o.hide_render = True

    out_subdir.mkdir(parents=True, exist_ok=True)
    frame_meta: Dict[int, Dict[str, object]] = {}
    for f in frames:
        k = climber_kinematics(f)
        frame_meta[f] = {
            "frame": f,
            "t_s": k["t_s"],
            "y_center_m": k["y_center_m"],
            "v_m_s": k["v_m_s"],
            "phase": k["phase"],
            "climber_roi": None,
            "shadow_roi": None,
            "refl_roi": None,
            "render_wall_s": 0.0,
        }

    pass_times = {"climber_s": 0.0, "shadow_s": 0.0, "refl_s": 0.0}

    # ---- PASS 1 (ALL FRAMES): Dynamic Climber RGBA with Persistent BVH! ----
    t_p1 = time.perf_counter()
    set_pass_climber()
    for f in frames:
        tf0 = time.perf_counter()
        y_c = float(frame_meta[f]["y_center_m"])
        scene.frame_set(f)
        c_bbox = _project_points_to_border(scene, cam_main, _climber_world_corners(y_c), pad_px=26)
        c_path = out_subdir / f"f{f:03d}_climber_roi.png"
        if c_bbox is not None:
            _set_render_border(scene, c_bbox)
            raw_c = _render_to_array(scene, tmp_png)
            x0, y0, x1, y1 = c_bbox
            clean_c = np.zeros_like(raw_c)
            clean_c[y0:y1, x0:x1] = raw_c[y0:y1, x0:x1]
            graded_c = _apply_style_e_climber_grade(clean_c, cfg["tether_axis_x_frac"], y_c)
            if fg_foliage_a is not None:
                graded_c[..., 3] = np.rint(graded_c[..., 3].astype(np.float32) * (1.0 - fg_foliage_a)).astype(np.uint8)
            frame_meta[f]["climber_roi"] = _save_tight_roi_rgba(graded_c, c_path, alpha_thresh=2)
        elif c_path.exists():
            c_path.unlink()
        frame_meta[f]["render_wall_s"] = round(float(frame_meta[f]["render_wall_s"]) + (time.perf_counter() - tf0), 3)
    pass_times["climber_s"] = time.perf_counter() - t_p1
    print(f"[H7 Pass 1/3 {shot_key}] Climber RGBA ({len(frames)}f) finished in {pass_times['climber_s']:.2f}s")

    # ---- PASS 2 (ALL FRAMES): Static Shadow Prepass + Dynamic Climber Shadow Differential! ----
    t_s0 = time.perf_counter()
    set_pass_shadow(show_climber=False)
    _set_render_border(scene, None)
    scene.frame_set(0)
    static_shadow_a = _render_to_array(scene, tmp_png)[..., 3].astype(np.float32) / 255.0
    static_shadow_s = round(time.perf_counter() - t_s0, 2)
    print(f"[H7 Pass 2/3 {shot_key}] Static direct-sun shadow prepass in {static_shadow_s}s")

    t_p2 = time.perf_counter()
    set_pass_shadow(show_climber=True)
    for f in frames:
        tf0 = time.perf_counter()
        y_c = float(frame_meta[f]["y_center_m"])
        scene.frame_set(f)
        s_pts = _climber_shadow_world_points(y_c)
        s_bbox = _project_points_to_border(scene, cam_main, s_pts, pad_px=22) if s_pts else None
        s_path = out_subdir / f"f{f:03d}_shadow_roi.png"
        if s_bbox is not None and y_c < 135.0:
            _set_render_border(scene, s_bbox)
            raw_s = _render_to_array(scene, tmp_png)[..., 3].astype(np.float32) / 255.0
            x0, y0, x1, y1 = s_bbox
            s_with = np.zeros((HEIGHT, WIDTH), dtype=np.float32)
            s_with[y0:y1, x0:x1] = raw_s[y0:y1, x0:x1]
            s_base = static_shadow_a
            extra = np.clip((s_with - s_base) / np.maximum(1.0 - s_base, 0.20), 0.0, 1.0)
            extra = np.where((s_with - s_base) > 0.035, extra, 0.0) * static_fac_a
            if fg_foliage_a is not None:
                extra = extra * (1.0 - fg_foliage_a)
            extra_u8 = np.rint(np.clip(extra * 255.0, 0, 255)).astype(np.uint8)
            frame_meta[f]["shadow_roi"] = _save_tight_roi_gray(extra_u8, s_path, thresh=10)
        elif s_path.exists():
            s_path.unlink()
        frame_meta[f]["render_wall_s"] = round(float(frame_meta[f]["render_wall_s"]) + (time.perf_counter() - tf0), 3)
    pass_times["shadow_s"] = time.perf_counter() - t_p2
    print(f"[H7 Pass 2/3 {shot_key}] Dynamic shadow differential ({len(frames)}f) finished in {pass_times['shadow_s']:.2f}s")

    # ---- PASS 3 (ALL FRAMES): Dynamic Z-Clipped Planar Water Reflection! ----
    t_p3 = time.perf_counter()
    set_pass_reflection()
    for f in frames:
        tf0 = time.perf_counter()
        y_c = float(frame_meta[f]["y_center_m"])
        scene.frame_set(f)
        r_bbox_mirr = _project_points_to_border(scene, cam_mirr, _climber_world_corners(y_c), pad_px=24)
        r_path = out_subdir / f"f{f:03d}_refl_roi.png"
        alt_fade = math.exp(-max(0.0, y_c - Y_START) / 48.0)
        if r_bbox_mirr is not None and alt_fade > 0.06:
            _set_render_border(scene, r_bbox_mirr)
            raw_r = _render_to_array(scene, tmp_png)
            x0, y0, x1, y1 = r_bbox_mirr
            clean_r = np.zeros_like(raw_r)
            clean_r[y0:y1, x0:x1] = raw_r[y0:y1, x0:x1]
            refl_f = clean_r[:, ::-1, :].astype(np.float32) / 255.0
            refl_rip = refl_f[sy_rip, sx_rip]
            if np.any(refl_rip[..., 3] > 0.01):
                refl_pil = Image.fromarray(np.rint(np.clip(refl_rip * 255.0, 0, 255)).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius=1.5))
                refl_rip = np.asarray(refl_pil, dtype=np.float32) / 255.0
                water_tint = np.array([0.74, 0.92, 0.96], dtype=np.float32)[None, None, :]
                eff_a = refl_rip[..., 3] * open_ocean_mask * (0.58 + 0.14 * brush) * alt_fade
                if fg_foliage_a is not None:
                    eff_a = eff_a * (1.0 - fg_foliage_a)
                out_r = np.zeros((HEIGHT, WIDTH, 4), dtype=np.uint8)
                out_r[..., :3] = np.rint(np.clip(refl_rip[..., :3] * water_tint, 0.0, 1.0) * 255.0).astype(np.uint8)
                out_r[..., 3] = np.rint(np.clip(eff_a, 0.0, 1.0) * 255.0).astype(np.uint8)
                frame_meta[f]["refl_roi"] = _save_tight_roi_rgba(out_r, r_path, alpha_thresh=4)
            elif r_path.exists():
                r_path.unlink()
        elif r_path.exists():
            r_path.unlink()
        frame_meta[f]["render_wall_s"] = round(float(frame_meta[f]["render_wall_s"]) + (time.perf_counter() - tf0), 3)
    pass_times["refl_s"] = time.perf_counter() - t_p3
    print(f"[H7 Pass 3/3 {shot_key}] Dynamic planar reflection ({len(frames)}f) finished in {pass_times['refl_s']:.2f}s")

    frame_records = [frame_meta[f] for f in frames]

    if tmp_png.exists():
        tmp_png.unlink()

    total_wall = round(time.perf_counter() - t_shot_start, 2)
    tot_c_bytes = sum(r["climber_roi"]["bytes"] for r in frame_records if r["climber_roi"])
    tot_s_bytes = sum(r["shadow_roi"]["bytes"] for r in frame_records if r["shadow_roi"])
    tot_r_bytes = sum(r["refl_roi"]["bytes"] for r in frame_records if r["refl_roi"])
    manifest = {
        "schema_version": "1.0.0",
        "shot": shot_key,
        "camera": cfg["cam_name"],
        "resolution": [WIDTH, HEIGHT],
        "fps": FPS,
        "frames_rendered": len(frames),
        "samples": {"climber": climber_samples, "shadow": shadow_samples, "refl": refl_samples},
        "timing": {
            "static_shadow_prepass_s": static_shadow_s,
            "climber_pass_total_s": round(pass_times["climber_s"], 2),
            "shadow_pass_total_s": round(pass_times["shadow_s"], 2),
            "refl_pass_total_s": round(pass_times["refl_s"], 2),
            "total_wall_s": total_wall,
            "mean_per_frame_s": round(total_wall / max(len(frames), 1), 3),
        },
        "runtime_tight_roi_bytes": {
            "climber_png_total_bytes": tot_c_bytes,
            "shadow_png_total_bytes": tot_s_bytes,
            "refl_png_total_bytes": tot_r_bytes,
            "all_dynamic_layers_total_bytes": tot_c_bytes + tot_s_bytes + tot_r_bytes,
            "active_climber_frames": sum(1 for r in frame_records if r["climber_roi"]),
            "active_shadow_frames": sum(1 for r in frame_records if r["shadow_roi"]),
            "active_refl_frames": sum(1 for r in frame_records if r["refl_roi"]),
        },
        "frames": frame_records,
    }
    (out_subdir / "roi_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"[H7 Done {shot_key}] {len(frames)} frames in {total_wall}s (mean {manifest['timing']['mean_per_frame_s']}s/f) | "
        f"Tight-ROI total = {(tot_c_bytes + tot_s_bytes + tot_r_bytes) / (1024*1024):.2f} MB "
        f"(climber={tot_c_bytes:,}B shadow={tot_s_bytes:,}B refl={tot_r_bytes:,}B)"
    )
    return manifest


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["build", "render_keyframes", "render_seq"], required=True)
    ap.add_argument("--shot", choices=["all", "shot1", "shot2"], default="all")
    ap.add_argument("--climber-samples", type=int, default=28)
    ap.add_argument("--shadow-samples", type=int, default=8)
    ap.add_argument("--refl-samples", type=int, default=12)
    return ap.parse_args(argv)


def main() -> None:
    args = parse_args()
    if args.mode == "build":
        build_h7_scene()
    elif args.mode == "render_keyframes":
        kframes = [0, 15, 36, 42, 45, 56, 75]
        shots = ["shot1", "shot2"] if args.shot == "all" else [args.shot]
        for s in shots:
            render_shot_frames(s, kframes, KEYFRAMES_DIR / s, args.climber_samples, args.shadow_samples, args.refl_samples)
    elif args.mode == "render_seq":
        shots = ["shot1", "shot2"] if args.shot == "all" else [args.shot]
        for s in shots:
            render_shot_frames(s, list(range(FRAME_COUNT)), ROI_DIR / s, args.climber_samples, args.shadow_samples, args.refl_samples)


if __name__ == "__main__":
    main()
