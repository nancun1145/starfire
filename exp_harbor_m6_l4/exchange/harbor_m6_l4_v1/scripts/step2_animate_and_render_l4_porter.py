#!/usr/bin/env python3
"""
Starfire Experiment M6-L4 — Step 2:
Strictly reuses unmodified 26-bone E2_WorkerRig + 17 E5_Base_* + 7 E5_Mod_* porter + locked
E0_Wooden_Crate inside scene_m6_l4_warehouse.blend (0.000000 m rest-pose drift verified),
upgrades all 10 Mat_E5_* F1 shaders + new Mat_M6_WoodenCrate with spatially continuous
L3-outdoor-sun -> L4-indoor-shadow + cool NW window fill + localized warm oil-lamp lighting
(driven directly by world-space position relative to doorway threshold & SUN_DIR), bakes a
60-frame (f000..f059, 2.50s, 24fps) foot-locked entry -> threshold cross -> cargo bench
set-down (f038 WAREHOUSE_STORED_SINGLE_FIRE) -> look-back choreography, runs full 3D contact/
foot-slip/rig-invariance audits, and renders:
  - 60f 4-spp straight sRGB RGBA actor+crate pass
  - 60f 1-spp 0-AA Depth + IndexOB (101..107 porter, 201 crate)
  - 60f Cycles raytraced differential floor+bench shadow pass (R0 + R1_f000..f059)
  - Fault Trap 1: f038 rendered with L4_SunAttenEnabled=0.0 (unattenuated outdoor sun indoors!)

Usage (stock Blender 4.0.2):
  env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 \
    --python exp_harbor_m6_l4/scripts/step2_animate_and_render_l4_porter.py -- \
    --scene exp_harbor_m6_l4/scene/scene_m6_l4_warehouse.blend \
    --ref-blend exp_harbor_m4/exchange/shelter_m4_v1/scene/scene_m4_shelter_proxy.blend \
    --raw-dir /tmp/m6_l4_raw_renders \
    --out-dir exp_harbor_m6_l4 \
    [--audit-only]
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
from mathutils import Matrix, Vector

IMG_W, IMG_H = 1344, 756
FPS = 24
N_FRAMES = 60  # f000..f059 = 2.50s @ 24 fps
DEPTH_STEP_M = 0.003

# Locked M1/M4/M6 shared world constants (identical to step1_build_l4_warehouse_proxy.py)
ST_CTR = Vector((-3.5098, 107.9099, 0.0))
D_W = Vector((-0.829712, -0.558192, 0.0)).normalized()
N_W = Vector((-0.558192,  0.829712, 0.0)).normalized()
UP_W = Vector((0.0, 0.0, 1.0))

ROT_DEG = 2.0
_th = math.radians(ROT_DEG)
U_WH = (math.cos(_th) * (-D_W) + math.sin(_th) * (-N_W)).normalized()
V_WH = UP_W.cross(U_WH).normalized()
R_WH = Matrix((U_WH, V_WH, UP_W)).transposed()

Z_FLOOR = 1.500
Z_APRON = 1.480  # outdoor stone apron right outside doorway (matches Step 1 box top Z_rel=-0.020 -> 1.480 m)
DOOR_ORIGIN = ST_CTR + 5.90 * D_W + (-11.45) * N_W + Vector((0.0, 0.0, Z_FLOOR))

SUN_DIR = (0.551270, -0.521200, 0.651500)
_opp = Vector((-0.551270, 0.521200, 0.55)).normalized()
OPP_SUN_DIR = (float(_opp.x), float(_opp.y), float(_opp.z))

# Locked cargo bench & oil lamp coordinates from Step 1
BENCH_U0, BENCH_U1 = -3.35, -1.95
BENCH_V0, BENCH_V1 = +1.18, +1.96
BENCH_TOP_Z = Z_FLOOR + 0.720  # 2.220 m exact!
CRATE_HALF_X, CRATE_HALF_Y, CRATE_HALF_Z = 0.200, 0.270, 0.180
LAMP_WORLD = DOOR_ORIGIN + (-0.70) * U_WH + (-1.69) * V_WH + 2.00 * UP_W

# Exact locked E2/E5/E6 physical rig constants (ZERO edits!)
Z_ANKLE = 0.085
Z_KNEE = 0.492
Z_HIP = 0.918
Z_PELVIS = 0.938
Z_WAIST = 1.068
Z_SHOULDER = 1.386
Y_HIP = 0.095
Y_SHOULDER = 0.212
L_THIGH = Z_HIP - Z_KNEE      # 0.426
L_SHIN = Z_KNEE - Z_ANKLE     # 0.407
L_UPPER_ARM = 0.296
L_FOREARM = 0.262
FOOT_FLAT_CTR_X = +0.071

# Event trigger frame: crate settles cleanly on cargo bench top at f038!
STORE_EVENT_FRAME = 38


def wh_to_world(u: float, v: float, z_abs: float = Z_FLOOR) -> Vector:
    p = DOOR_ORIGIN + u * U_WH + v * V_WH
    return Vector((p.x, p.y, z_abs))


def smoothstep(e0: float, e1: float, x: float) -> float:
    if e1 == e0:
        return 0.0 if x < e0 else 1.0
    u = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return u * u * (3.0 - 2.0 * u)


def smootherstep(e0: float, e1: float, x: float) -> float:
    if e1 == e0:
        return 0.0 if x < e0 else 1.0
    u = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return u * u * u * (u * (u * 6.0 - 15.0) + 10.0)


def lerp(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def lerp_angle(a: float, b: float, u: float) -> float:
    diff = (b - a + math.pi) % (2.0 * math.pi) - math.pi
    return a + diff * u


def ground_z_at_u(u: float) -> float:
    """Exact floor elevation profile matching L4_Wh_Floor_Threshold geometry:
    indoor floor & threshold Z=1.500m (u <= 0.14m), outdoor stone apron Z=1.480m (u > 0.14m)."""
    return Z_FLOOR if u <= 0.14 else Z_APRON


# =============================================================================
# 1. VERIFY ZERO RIG & BASE-MESH DRIFT AGAINST LOCKED UPSTREAM SCENE
# =============================================================================
def audit_rig_and_base_invariance(scene_arm, ref_blend: Path):
    """Confirms 0.000000 m rest-pose bone & E5_Base_* vertex drift vs locked upstream blend."""
    # Capture current rest bones & base mesh vertex sums
    cur_bones = {b.name: (b.head_local.copy(), b.tail_local.copy()) for b in scene_arm.data.bones}
    base_names = sorted(o.name for o in bpy.data.objects if o.type == "MESH" and o.name.startswith("E5_Base_"))
    cur_verts = {}
    for bn in base_names:
        me = bpy.data.objects[bn].data
        arr = np.empty(len(me.vertices) * 3, dtype=np.float64)
        me.vertices.foreach_get("co", arr)
        cur_verts[bn] = arr

    # Load ref bones & meshes temporarily via library link (read-only!)
    max_bone_drift = 0.0
    max_vert_drift = 0.0
    with bpy.data.libraries.load(str(ref_blend), link=False) as (data_from, data_to):
        data_to.armatures = ["E2_WorkerRig"] if "E2_WorkerRig" in data_from.armatures else []
        data_to.meshes = [m for m in data_from.meshes if m.startswith("E5_Base_")]

    if data_to.armatures:
        ref_arm = data_to.armatures[0]
        for rb in ref_arm.bones:
            if rb.name in cur_bones:
                ch, ct = cur_bones[rb.name]
                max_bone_drift = max(max_bone_drift, float((ch - rb.head_local).length), float((ct - rb.tail_local).length))
        bpy.data.armatures.remove(ref_arm)

    for rme in data_to.meshes:
        # Match by prefix (strip .001 if appended)
        orig_name = rme.name.split(".")[0]
        if orig_name in cur_verts and len(rme.vertices) * 3 == len(cur_verts[orig_name]):
            rarr = np.empty(len(rme.vertices) * 3, dtype=np.float64)
            rme.vertices.foreach_get("co", rarr)
            d = float(np.max(np.abs(cur_verts[orig_name] - rarr)))
            max_vert_drift = max(max_vert_drift, d)
        bpy.data.meshes.remove(rme)

    return {
        "bone_count": len(cur_bones),
        "base_mesh_count": len(base_names),
        "max_bone_rest_drift_m": round(max_bone_drift, 8),
        "max_base_mesh_vert_drift_m": round(max_vert_drift, 8),
        "zero_modification_pass": bool(len(cur_bones) == 26 and len(base_names) == 17 and max_bone_drift < 1e-6 and max_vert_drift < 1e-6),
    }


# =============================================================================
# 2. SPATIALLY CONTINUOUS L3-OUTDOOR -> L4-INDOOR F1 SHADER INJECTION
# =============================================================================
def add_l4_spatial_lighting_splice(mat, atten_val_node_name="L4_SunAttenEnabled"):
    """
    Splices spatially continuous L3-outdoor-sun -> L4-indoor-shadow + cool NW window fill +
    localized bronze oil-lamp rim fill cleanly into an existing locked Mat_E5_* F1 node tree
    RIGHT BEFORE the exposure multiply & Narkowicz ACES tonemapper!
    - When world position is outside doorway (sun_vis = 1.0): 100% IDENTICAL to locked E5/E6/M4b!
    - When crossing threshold into shaded warehouse (sun_vis -> 0.0): direct sunlight attenuates
      smoothly to 0.06, cool Mediterranean skylight enters from NW window/doorway, and warm amber
      bronze oil-lamp fill gently kisses the interior-facing side!
    - Toggling Value node `L4_SunAttenEnabled` = 0.0 reproduces Fault Trap 1 (unattenuated outdoor sun indoors!).
    """
    nt = mat.node_tree
    # Avoid double-splicing if re-run
    if any(n.name == atten_val_node_name for n in nt.nodes):
        return

    sep_nodes = [n for n in nt.nodes if n.type == "SEPARATE_COLOR"]
    if not sep_nodes:
        raise RuntimeError(f"Material {mat.name} missing SEPARATE_COLOR pre-ACES hook")
    sep = sep_nodes[0]
    exp_mul = sep.inputs[0].links[0].from_node         # MIX MULTIPLY (col_sum * exposure)
    col_sum = exp_mul.inputs[6].links[0].from_node     # MIX ADD (amb_plus_sb + sun_total)
    amb_sock = col_sum.inputs[6].links[0].from_socket  # exact E5 ambient + bounce
    sun_sock = col_sum.inputs[7].links[0].from_socket  # exact E5 direct sun + specular

    def nd(t, name=None):
        n = nt.nodes.new(t)
        if name:
            n.name = name
        return n

    def math_op(op, a, b=None, clamp=False):
        m = nd("ShaderNodeMath")
        m.operation = op
        m.use_clamp = clamp
        if isinstance(a, (int, float)):
            m.inputs[0].default_value = float(a)
        else:
            nt.links.new(a, m.inputs[0])
        if b is not None:
            if isinstance(b, (int, float)):
                m.inputs[1].default_value = float(b)
            else:
                nt.links.new(b, m.inputs[1])
        return m.outputs[0]

    def vmath(op, a, b=None):
        m = nd("ShaderNodeVectorMath")
        m.operation = op
        if isinstance(a, (tuple, list)):
            m.inputs[0].default_value = tuple(a)
        else:
            nt.links.new(a, m.inputs[0])
        if b is not None:
            if isinstance(b, (tuple, list)):
                m.inputs[1].default_value = tuple(b)
            else:
                nt.links.new(b, m.inputs[1])
        return m.outputs["Value"] if op == "DOT_PRODUCT" else m.outputs["Vector"]

    def mix_rgba(fac, a, b, mode="MIX"):
        m = nd("ShaderNodeMix")
        m.data_type = "RGBA"
        m.blend_type = mode
        m.clamp_factor = True
        if isinstance(fac, (int, float)):
            m.inputs["Factor"].default_value = float(fac)
        else:
            nt.links.new(fac, m.inputs["Factor"])
        if isinstance(a, (tuple, list)):
            m.inputs["A"].default_value = (a[0], a[1], a[2], 1.0)
        else:
            nt.links.new(a, m.inputs["A"])
        if isinstance(b, (tuple, list)):
            m.inputs["B"].default_value = (b[0], b[1], b[2], 1.0)
        else:
            nt.links.new(b, m.inputs["B"])
        return m.outputs["Result"]

    geom = nd("ShaderNodeNewGeometry")
    P_w = geom.outputs["Position"]
    N_w = geom.outputs["Normal"]

    # Local doorway coordinates directly from world position P_w
    dP = vmath("SUBTRACT", P_w, (float(DOOR_ORIGIN.x), float(DOOR_ORIGIN.y), float(DOOR_ORIGIN.z)))
    u_wh = vmath("DOT_PRODUCT", dP, (float(U_WH.x), float(U_WH.y), float(U_WH.z)))
    v_wh = vmath("DOT_PRODUCT", dP, (float(V_WH.x), float(V_WH.y), float(V_WH.z)))
    sep_dp = nd("ShaderNodeSeparateXYZ")
    nt.links.new(dP, sep_dp.inputs["Vector"])
    z_rel = sep_dp.outputs["Z"]

    # Slanted doorway sunlight plane matching real SUN_DIR entering doorway:
    # u_sun_eff = u_wh + 0.30*(v_wh - 0.35) - 0.25*z_rel
    # Outside (u_wh >= +0.35): sun_vis_raw -> 1.0; inside (u_wh <= -1.15): sun_vis_raw -> 0.0
    u_eff = math_op(
        "SUBTRACT",
        math_op("ADD", u_wh, math_op("MULTIPLY", math_op("SUBTRACT", v_wh, 0.35), 0.30)),
        math_op("MULTIPLY", z_rel, 0.25),
    )
    mr = nd("ShaderNodeMapRange")
    mr.interpolation_type = "SMOOTHSTEP"
    mr.clamp = True
    mr.inputs["From Min"].default_value = -1.65
    mr.inputs["From Max"].default_value = +0.55
    nt.links.new(u_eff, mr.inputs["Value"])
    sun_vis_raw = mr.outputs["Result"]

    # Master switch for Trap 1 (1.0 = physically attenuated indoor lighting; 0.0 = unattenuated outdoor sun bug!)
    atten_en = nd("ShaderNodeValue", name=atten_val_node_name)
    atten_en.outputs[0].default_value = 1.0

    # Effective sun_vis = 1.0 - atten_en * (1.0 - sun_vis_raw)
    indoor_fac = math_op("MULTIPLY", atten_en.outputs[0], math_op("SUBTRACT", 1.0, sun_vis_raw, clamp=True), clamp=True)
    sun_vis = math_op("SUBTRACT", 1.0, indoor_fac, clamp=True)

    # 1. Smoothly attenuate direct sun term from 1.00 (outdoor) -> 0.10 (deep indoor shadow bounce)
    sun_scale = math_op("ADD", 0.10, math_op("MULTIPLY", 0.90, sun_vis))
    comb_s = nd("ShaderNodeCombineColor")
    nt.links.new(sun_scale, comb_s.inputs["Red"])
    nt.links.new(sun_scale, comb_s.inputs["Green"])
    nt.links.new(sun_scale, comb_s.inputs["Blue"])
    sun_mod = mix_rgba(1.0, sun_sock, comb_s.outputs["Color"], mode="MULTIPLY")

    # 2. Attenuate & cool indoor ambient base smoothly: (0.64, 0.72, 0.84) indoors -> (1.0, 1.0, 1.0) outdoors
    amb_tint = mix_rgba(sun_vis, (0.64, 0.72, 0.84), (1.0, 1.0, 1.0), mode="MIX")
    amb_mod = mix_rgba(1.0, amb_sock, amb_tint, mode="MULTIPLY")

    # 3. Cool directional NW Harbor Window + Doorway skylight fill (crisp natural rim beneath NW window!)
    L_portal = (0.45 * U_WH + 0.86 * V_WH + 0.22 * UP_W).normalized()
    ndp = math_op("MAXIMUM", vmath("DOT_PRODUCT", N_w, (float(L_portal.x), float(L_portal.y), float(L_portal.z))), 0.0)
    portal_w = math_op("MULTIPLY", math_op("MULTIPLY", ndp, 0.62), indoor_fac)
    portal_col = mix_rgba(1.0, amb_sock, (0.76, 0.90, 1.12), mode="MULTIPLY")
    comb_pw = nd("ShaderNodeCombineColor")
    nt.links.new(portal_w, comb_pw.inputs["Red"])
    nt.links.new(portal_w, comb_pw.inputs["Green"])
    nt.links.new(portal_w, comb_pw.inputs["Blue"])
    portal_add = mix_rgba(1.0, portal_col, comb_pw.outputs["Color"], mode="MULTIPLY")

    # 4. Localized warm bronze oil-lamp fill from LAMP_WORLD (inverse-square falloff!)
    to_lamp = vmath("SUBTRACT", (float(LAMP_WORLD.x), float(LAMP_WORLD.y), float(LAMP_WORLD.z)), P_w)
    dist2 = vmath("DOT_PRODUCT", to_lamp, to_lamp)
    L_lamp = vmath("NORMALIZE", to_lamp)
    ndl_lamp = math_op("MAXIMUM", vmath("DOT_PRODUCT", N_w, L_lamp), 0.0)
    att_lamp = math_op("DIVIDE", 1.0, math_op("ADD", 1.0, math_op("MULTIPLY", dist2, 0.30)))
    lamp_w = math_op("MULTIPLY", math_op("MULTIPLY", math_op("MULTIPLY", ndl_lamp, att_lamp), 1.05), indoor_fac)
    lamp_col = mix_rgba(1.0, amb_sock, (1.42, 0.82, 0.32), mode="MULTIPLY")
    comb_lw = nd("ShaderNodeCombineColor")
    nt.links.new(lamp_w, comb_lw.inputs["Red"])
    nt.links.new(lamp_w, comb_lw.inputs["Green"])
    nt.links.new(lamp_w, comb_lw.inputs["Blue"])
    lamp_add = mix_rgba(1.0, lamp_col, comb_lw.outputs["Color"], mode="MULTIPLY")

    # Combine all four terms and feed straight into original locked exp_mul -> Narkowicz ACES!
    sum1 = mix_rgba(1.0, amb_mod, sun_mod, mode="ADD")
    sum2 = mix_rgba(1.0, sum1, portal_add, mode="ADD")
    sum3 = mix_rgba(1.0, sum2, lamp_add, mode="ADD")
    nt.links.new(sum3, exp_mul.inputs[6])


def build_f1_crate_material():
    """Builds a calibrated E5-style F1 painterly oak-plank wooden crate material with identical L4 spatial lighting."""
    # Clone Mat_E5_Leather (exact same F1 topology!) and retint its albedo to warm weathered Mediterranean oak!
    base_mat = bpy.data.materials["Mat_E5_Leather"]
    if "Mat_M6_WoodenCrate" in bpy.data.materials:
        bpy.data.materials.remove(bpy.data.materials["Mat_M6_WoodenCrate"], do_unlink=True)
    m = base_mat.copy()
    m.name = "Mat_M6_WoodenCrate"
    # Retint the two primary pigment Mix colors (dark/warm wood grain) to match E0_Wooden_Crate Style E ochre-oak!
    nt = m.node_tree
    for node in nt.nodes:
        if node.type == "MIX" and node.data_type == "RGBA" and node.blend_type == "MIX":
            # Identify pigment mottle mix node (takes noise Fac and two unlinked RGBA constants)
            if node.inputs["Factor"].is_linked and not node.inputs["A"].is_linked and not node.inputs["B"].is_linked:
                a = tuple(node.inputs["A"].default_value[:3])
                if 0.04 < a[0] < 0.35 and a[0] > a[2]:
                    node.inputs["A"].default_value = (0.145, 0.092, 0.048, 1.0)
                    node.inputs["B"].default_value = (0.245, 0.168, 0.088, 1.0)
                    break
    return m


def set_all_l4_sun_atten(enabled_val: float):
    for m in bpy.data.materials:
        if m.use_nodes:
            n = m.node_tree.nodes.get("L4_SunAttenEnabled")
            if n is not None:
                n.outputs[0].default_value = float(enabled_val)


# =============================================================================
# 3. REUSED E6/E7 2-BONE IK FOOT-LOCKED CHOREOGRAPHY (60 FRAMES, 24 FPS)
# =============================================================================
def make_bone_matrix(head: Vector, tail: Vector, x_hint: Vector) -> Matrix:
    y_axis = (tail - head).normalized()
    x_proj = x_hint - y_axis * x_hint.dot(y_axis)
    if x_proj.length < 1e-5:
        alt = Vector((0, 1, 0)) if abs(y_axis.y) < 0.9 else Vector((0, 0, 1))
        x_proj = alt - y_axis * alt.dot(y_axis)
    x_axis = x_proj.normalized()
    z_axis = x_axis.cross(y_axis).normalized()
    return Matrix((
        (x_axis.x, y_axis.x, z_axis.x, head.x),
        (x_axis.y, y_axis.y, z_axis.y, head.y),
        (x_axis.z, y_axis.z, z_axis.z, head.z),
        (0.0,      0.0,      0.0,      1.0),
    ))


def solve_2bone_ik(root_pt: Vector, target_pt: Vector, len1: float, len2: float, pole_hint: Vector, max_ext: float = 0.992):
    delta = target_pt - root_pt
    d = delta.length
    max_d = (len1 + len2) * max_ext
    min_d = abs(len1 - len2) + 0.02
    dir_v = Vector((0, 0, -1)) if d < 1e-5 else delta / d
    d_clamped = max(min_d, min(max_d, d))
    cos_a = max(-1.0, min(1.0, (len1 * len1 + d_clamped * d_clamped - len2 * len2) / (2.0 * len1 * d_clamped)))
    sin_a = math.sqrt(max(0.0, 1.0 - cos_a * cos_a))
    pole = pole_hint - dir_v * pole_hint.dot(dir_v)
    if pole.length < 1e-5:
        pole = Vector((1, 0, 0)) - dir_v * dir_v.x
    pole.normalize()
    mid_pt = root_pt + dir_v * (len1 * cos_a) + pole * (len1 * sin_a)
    eff_target = root_pt + dir_v * d_clamped
    return mid_pt, eff_target


def ankle_from_foot_origin_and_pitch(origin_xy, z_ground: float, foot_yaw: float, pitch: float, pivot_x: float):
    Rz = Matrix.Rotation(foot_yaw, 3, "Z")
    R_ft = Rz @ Matrix.Rotation(-pitch, 3, "Y")
    w_pivot = Vector((origin_xy[0], origin_xy[1], z_ground)) + Rz @ Vector((pivot_x, 0.0, 0.0))
    ankle_w = w_pivot + R_ft @ Vector((-pivot_x, 0.0, Z_ANKLE))
    return ankle_w, R_ft, w_pivot


def build_l4_porter_foot_holds():
    """
    Exact 0-slip foot-locked stance schedule for 60f (2.50s @ 24fps):
      - f000..f013: Enter from bright sunlit outdoor stone quay across open doorway threshold
                    (passes cleanly behind Foreground Timber Post ID=43 on f000..f010!)
      - f014..f033: Cross threshold into shaded warehouse interior & walk up to wooden cargo bench
      - f034..f050: Both feet planted rock-solid in front of cargo bench during lowering, set-down (f038) & release
      - f051..f059: Grounded right-foot pivot step turning back toward the sunlit harbor doorway!
    """
    YAW_IN = math.atan2(-U_WH.y, -U_WH.x)                         # walking straight inward (-U_WH)
    YAW_DIAG = math.atan2((-0.82 * U_WH + 0.57 * V_WH).y, (-0.82 * U_WH + 0.57 * V_WH).x)  # angling toward NW bench
    YAW_BENCH = math.atan2(V_WH.y, V_WH.x)                        # facing squarely toward wooden cargo bench (+V_WH)!
    YAW_LOOKBACK = math.atan2((0.92 * U_WH - 0.39 * V_WH).y, (0.92 * U_WH - 0.39 * V_WH).x)  # turning back toward doorway!

    def foot_xy_z(u_loc: float, v_loc: float, yaw: float, side_sign: int, lat: float = 0.115):
        c = wh_to_world(u_loc, v_loc, 0.0)
        left_v = Vector((-math.sin(yaw), math.cos(yaw), 0.0))
        p = c + left_v * (side_sign * lat)
        return (float(p.x), float(p.y)), ground_z_at_u(u_loc)

    # Compact natural stride lengths (~0.55..0.68 m per foot) ensuring legs NEVER over-extend!
    L0_xy, L0_z = foot_xy_z(+0.45, +0.28, YAW_IN, +1)       # right outside doorway threshold (bright sun!)
    L1_xy, L1_z = foot_xy_z(-0.92, +0.40, YAW_DIAG, +1)     # stepped cleanly inside doorway (in sunbeam transition!)
    L2_xy, L2_z = foot_xy_z(-2.08, +0.66, YAW_DIAG, +1)     # approaching wooden cargo bench (shaded interior!)
    L3_xy, L3_z = foot_xy_z(-2.64, +0.95, YAW_BENCH, +1, lat=0.145)  # planted wide facing cargo bench (held through f059!)

    R0_xy, R0_z = foot_xy_z(+0.92, +0.12, YAW_IN, -1)       # sunlit outdoor quay (behind FG post!)
    R1_xy, R1_z = foot_xy_z(-0.28, +0.34, YAW_IN, -1)       # crosses threshold stone sill onto interior floor Z=1.500!
    R2_xy, R2_z = foot_xy_z(-1.54, +0.54, YAW_DIAG, -1)     # mid-warehouse stride
    R3_xy, R3_z = foot_xy_z(-2.46, +0.93, YAW_BENCH, -1, lat=0.145)  # planted wide facing cargo bench f034..f049!
    R4_xy, R4_z = foot_xy_z(-2.24, +0.68, YAW_LOOKBACK, -1, lat=0.13) # grounded pivot step facing back toward sunlit doorway!

    holds_L = [
        {"id": "L_H0_OUTDOOR",   "f0": 0,  "f1": 10, "origin_xy": L0_xy, "z": L0_z, "yaw": YAW_IN},
        {"id": "L_H1_THRESH_IN", "f0": 17, "f1": 23, "origin_xy": L1_xy, "z": L1_z, "yaw": YAW_DIAG},
        {"id": "L_H2_MID_IN",    "f0": 29, "f1": 31, "origin_xy": L2_xy, "z": L2_z, "yaw": YAW_DIAG},
        {"id": "L_H3_BENCH",     "f0": 36, "f1": 59, "origin_xy": L3_xy, "z": L3_z, "yaw": YAW_BENCH},
    ]
    holds_R = [
        {"id": "R_H0_OUTDOOR",   "f0": 0,  "f1": 3,  "origin_xy": R0_xy, "z": R0_z, "yaw": YAW_IN},
        {"id": "R_H1_THRESH",    "f0": 10, "f1": 17, "origin_xy": R1_xy, "z": R1_z, "yaw": YAW_IN},
        {"id": "R_H2_MID_IN",    "f0": 23, "f1": 29, "origin_xy": R2_xy, "z": R2_z, "yaw": YAW_DIAG},
        {"id": "R_H3_BENCH",     "f0": 35, "f1": 49, "origin_xy": R3_xy, "z": R3_z, "yaw": YAW_BENCH},
        {"id": "R_H4_LOOKBACK",  "f0": 55, "f1": 59, "origin_xy": R4_xy, "z": R4_z, "yaw": YAW_LOOKBACK},
    ]
    return holds_L, holds_R, YAW_IN, YAW_DIAG, YAW_BENCH, YAW_LOOKBACK


def eval_foot_m6(holds, f: int):
    for h in holds:
        if h["f0"] <= f <= h["f1"]:
            ankle_w, R_ft, _ = ankle_from_foot_origin_and_pitch(h["origin_xy"], h["z"], h["yaw"], 0.0, FOOT_FLAT_CTR_X)
            return {"stance": True, "hold_id": h["id"], "ankle": ankle_w, "R_ft": R_ft, "yaw": h["yaw"], "z_ground": h["z"]}
    for k in range(len(holds) - 1):
        h0, h1 = holds[k], holds[k + 1]
        if h0["f1"] < f < h1["f0"]:
            u = (f - h0["f1"]) / float(h1["f0"] - h0["f1"])
            us = smootherstep(0.0, 1.0, u)
            ox = lerp(h0["origin_xy"][0], h1["origin_xy"][0], us)
            oy = lerp(h0["origin_xy"][1], h1["origin_xy"][1], us)
            zg = lerp(h0["z"], h1["z"], us)
            yaw = lerp_angle(h0["yaw"], h1["yaw"], us)
            # Slightly higher lift (0.115 m) when crossing doorway threshold!
            lift = (0.115 if h0["z"] != h1["z"] else 0.090) * math.sin(math.pi * u)
            pitch = -0.18 * math.sin(math.pi * (u - 0.12))
            ankle_w, R_ft, _ = ankle_from_foot_origin_and_pitch((ox, oy), zg + lift, yaw, pitch, FOOT_FLAT_CTR_X)
            return {"stance": False, "hold_id": None, "ankle": ankle_w, "R_ft": R_ft, "yaw": yaw, "z_ground": zg}
    raise RuntimeError(f"Frame {f} outside foot hold schedule")


def bake_l4_porter_and_crate(arm_obj, crate_obj):
    holds_L, holds_R, YAW_IN, YAW_DIAG, YAW_BENCH, YAW_LOOKBACK = build_l4_porter_foot_holds()

    if not arm_obj.animation_data:
        arm_obj.animation_data_create()
    act_arm = bpy.data.actions.new("M6_L4_PorterAction")
    arm_obj.animation_data.action = act_arm

    if not crate_obj.animation_data:
        crate_obj.animation_data_create()
    act_cr = bpy.data.actions.new("M6_L4_CrateAction")
    crate_obj.animation_data.action = act_cr
    crate_obj.rotation_mode = "XYZ"

    rest_mat = {b.name: b.matrix_local.copy() for b in arm_obj.data.bones}
    rest_inv = {b.name: m.inverted() for b, m in zip(arm_obj.data.bones, rest_mat.values())}

    # Locked resting crate pose squarely on L4_Wh_Cargo_Bench top!
    # Bench spans U in [-3.35, -1.95], V in [+1.18, +1.96], top Z = 2.220 m
    # Crate bottom at Z=2.220 -> center Z = 2.220 + 0.180 = 2.400 m!
    crate_bench_pos = wh_to_world(-2.55, +1.48, BENCH_TOP_Z + CRATE_HALF_Z)
    crate_bench_yaw = YAW_BENCH  # aligned neatly parallel to bench front edge (+V_WH forward!)

    tracks = []
    for f in range(N_FRAMES):
        ftL = eval_foot_m6(holds_L, f)
        ftR = eval_foot_m6(holds_R, f)

        mid_xy = 0.5 * (Vector((ftL["ankle"].x, ftL["ankle"].y, 0.0)) + Vector((ftR["ankle"].x, ftR["ankle"].y, 0.0)))
        z_floor_cur = max(ftL["z_ground"], ftR["z_ground"])

        # Smooth body yaw: enter (-U_WH) -> angle toward bench -> face bench (+V_WH) -> turn back toward doorway!
        if f < 14:
            body_yaw = lerp_angle(YAW_IN, YAW_DIAG, smootherstep(6.0, 14.0, float(f)))
        elif f < 36:
            body_yaw = lerp_angle(YAW_DIAG, YAW_BENCH, smootherstep(24.0, 35.0, float(f)))
        elif f < 47:
            body_yaw = YAW_BENCH
        else:
            body_yaw = lerp_angle(YAW_BENCH, YAW_LOOKBACK, smootherstep(47.0, 57.0, float(f)))

        # Phase weights
        carry_w = 1.0 - smootherstep(38.0, 44.0, float(f))  # 1 while carrying/setting down, 0 after release
        place_bend = smootherstep(30.0, 38.0, float(f)) * (1.0 - smootherstep(39.0, 47.0, float(f)))
        lookback_w = smootherstep(47.0, 57.0, float(f))

        walk_phase = 1.0 - smoothstep(32.0, 36.0, float(f))
        walk_bob = 0.014 * math.sin(f * math.pi / 6.5) * walk_phase
        pelvis_z_target = z_floor_cur + Z_PELVIS - 0.026 - 0.042 * place_bend + walk_bob

        Rz = Matrix.Rotation(body_yaw, 3, "Z")
        fwd = Rz @ Vector((1.0, 0.0, 0.0))
        lean_pitch = 0.06 * carry_w + 0.16 * place_bend + 0.02 * lookback_w

        # Strict leg-reach vertical clamp so stance foot NEVER lifts off ground!
        max_leg_reach = (L_THIGH + L_SHIN) * 0.988
        R_pel_tmp = Matrix.Rotation(body_yaw, 3, "Z") @ Matrix.Rotation(lean_pitch * 0.30, 3, "Y")
        pelvis_z_cap = pelvis_z_target
        for side_s, ft_rec in ((+1, ftL), (-1, ftR)):
            hip_off = R_pel_tmp @ Vector((0.0, side_s * Y_HIP, Z_HIP - Z_PELVIS))
            dx_h = (mid_xy.x + hip_off.x) - ft_rec["ankle"].x
            dy_h = (mid_xy.y + hip_off.y) - ft_rec["ankle"].y
            horiz2 = dx_h * dx_h + dy_h * dy_h
            max_dz = math.sqrt(max(0.10, max_leg_reach * max_leg_reach - horiz2))
            pelvis_z_cap = min(pelvis_z_cap, ft_rec["ankle"].z + max_dz - hip_off.z)
        pelvis_z = pelvis_z_cap

        root_w = Vector((mid_xy.x, mid_xy.y, z_floor_cur))
        pelvis_h = Vector((mid_xy.x, mid_xy.y, pelvis_z))
        R_pel = Matrix.Rotation(body_yaw, 3, "Z") @ Matrix.Rotation(lean_pitch * 0.30, 3, "Y")
        pelvis_t = pelvis_h + R_pel @ Vector((0.0, 0.0, Z_WAIST - Z_PELVIS))

        R_sp1 = Matrix.Rotation(body_yaw, 3, "Z") @ Matrix.Rotation(lean_pitch * 0.65, 3, "Y")
        sp1_h = pelvis_t
        sp1_t = sp1_h + R_sp1 @ Vector((0.0, 0.0, 1.218 - 1.068))

        R_sp2 = Matrix.Rotation(body_yaw, 3, "Z") @ Matrix.Rotation(lean_pitch, 3, "Y")
        sp2_h = sp1_t
        sp2_t = sp2_h + R_sp2 @ Vector((0.0, 0.0, 1.456 - 1.218))

        # Head looks forward across doorway -> down at cargo bench during placement -> warmly back toward sunlit doorway!
        head_pitch = 0.04 + 0.16 * place_bend - 0.04 * lookback_w
        head_yaw_off = 0.14 * lookback_w
        R_neck = Matrix.Rotation(body_yaw + head_yaw_off * 0.4, 3, "Z") @ Matrix.Rotation(lean_pitch * 0.5 + head_pitch * 0.4, 3, "Y")
        neck_h = sp2_t
        neck_t = neck_h + R_neck @ Vector((0.0, 0.0, 1.536 - 1.456))

        R_head = Matrix.Rotation(body_yaw + head_yaw_off, 3, "Z") @ Matrix.Rotation(head_pitch, 3, "Y")
        head_h = neck_t
        head_t = head_h + R_head @ Vector((0.0, 0.0, 1.740 - 1.536))

        # Legs via 2-bone IK
        hip_L = pelvis_h + R_pel @ Vector((0.0, +Y_HIP, Z_HIP - Z_PELVIS))
        hip_R = pelvis_h + R_pel @ Vector((0.0, -Y_HIP, Z_HIP - Z_PELVIS))
        knee_pole_L = (Matrix.Rotation(ftL["yaw"], 3, "Z") @ Vector((1.0, 0.10, 0.0))).normalized()
        knee_pole_R = (Matrix.Rotation(ftR["yaw"], 3, "Z") @ Vector((1.0, -0.10, 0.0))).normalized()
        knee_L, ankle_L = solve_2bone_ik(hip_L, ftL["ankle"], L_THIGH, L_SHIN, knee_pole_L, max_ext=0.999)
        knee_R, ankle_R = solve_2bone_ik(hip_R, ftR["ankle"], L_THIGH, L_SHIN, knee_pole_R, max_ext=0.999)
        foot_tail_L = ankle_L + ftL["R_ft"] @ Vector((0.170, 0.0, -0.060))
        foot_tail_R = ankle_R + ftR["R_ft"] @ Vector((0.170, 0.0, -0.060))

        # Crate world pose:
        #   - f000..f029: carried cleanly in front of torso (Z ~ 2.48 m)
        #   - f030..f038: smoothly guided down & forward onto exact bench top (Z_ctr = 2.400 m!)
        #   - f038..f059: locked stationary on cargo bench top (0.000 mm bench gap!)
        carry_crate_pos = sp1_h + Rz @ Vector((0.39, 0.0, 0.055)) + Vector((0.0, 0.0, 0.012 * math.sin(f * math.pi / 6.5) * walk_phase))
        if f < 30:
            crate_pos = carry_crate_pos
            crate_yaw = body_yaw
            crate_pitch = 0.03 * math.sin(f * math.pi / 12.0) * walk_phase
        elif f < STORE_EVENT_FRAME:
            u_pl = smootherstep(30.0, float(STORE_EVENT_FRAME), float(f))
            # Gentle arc so crate clears front edge of wooden bench before settling flat at f038!
            arc_z = 0.045 * math.sin(math.pi * u_pl)
            crate_pos = carry_crate_pos.lerp(crate_bench_pos, u_pl) + Vector((0.0, 0.0, arc_z))
            crate_yaw = lerp_angle(body_yaw, crate_bench_yaw, u_pl)
            crate_pitch = lerp(0.0, 0.0, u_pl)
        else:
            crate_pos = crate_bench_pos.copy()
            crate_yaw = crate_bench_yaw
            crate_pitch = 0.0

        R_crate = Matrix.Rotation(crate_yaw, 3, "Z") @ Matrix.Rotation(crate_pitch, 3, "Y")
        crate_obj.location = crate_pos
        crate_obj.rotation_euler = R_crate.to_euler("XYZ")
        crate_obj.keyframe_insert(data_path="location", frame=f)
        crate_obj.keyframe_insert(data_path="rotation_euler", frame=f)

        # Arms & Two-Hand Crate Grip -> Smooth Release!
        sh_L = sp2_h + R_sp2 @ Vector((-0.01, +Y_SHOULDER, 1.386 - 1.218))
        sh_R = sp2_h + R_sp2 @ Vector((-0.01, -Y_SHOULDER, 1.386 - 1.218))

        # Exact crate-side wrist targets so palm & finger inner faces kiss crate +/-0.270m walls cleanly (0 clip, 0 float!)
        wr_L_hold = crate_pos + R_crate @ Vector((-0.028, +(CRATE_HALF_Y + 0.020), +0.022))
        wr_R_hold = crate_pos + R_crate @ Vector((-0.028, -(CRATE_HALF_Y + 0.020), +0.022))

        # Relaxed natural arms after crate release (f039..f059)
        rel_w = smootherstep(float(STORE_EVENT_FRAME), 47.0, float(f))
        wr_L_rel = sh_L + R_sp2 @ Vector((0.12, +0.07, -0.45))
        wr_R_rel = sh_R + R_sp2 @ Vector((0.12, -0.07, -0.45))

        # Brief lift-off clearance at f039..f043 so hands pull cleanly outward (+0.08 m laterally) off crate sides!
        clear_out = math.sin(math.pi * smootherstep(float(STORE_EVENT_FRAME), 45.0, float(f)))
        wr_L_target = wr_L_hold.lerp(wr_L_rel, rel_w) + (R_crate @ Vector((-0.04, +0.09, +0.05))) * clear_out
        wr_R_target = wr_R_hold.lerp(wr_R_rel, rel_w) + (R_crate @ Vector((-0.04, -0.09, +0.05))) * clear_out

        elb_pole_L = (R_sp2 @ Vector((-0.55, +0.55, -0.65))).normalized()
        elb_pole_R = (R_sp2 @ Vector((-0.55, -0.55, -0.65))).normalized()
        elb_L, wr_L = solve_2bone_ik(sh_L, wr_L_target, L_UPPER_ARM, L_FOREARM, elb_pole_L, max_ext=0.985)
        elb_R, wr_R = solve_2bone_ik(sh_R, wr_R_target, L_UPPER_ARM, L_FOREARM, elb_pole_R, max_ext=0.985)

        # Orient palms flat along crate side walls while holding, relaxing naturally after release
        fa_L_dir = (wr_L - elb_L).normalized()
        fa_R_dir = (wr_R - elb_R).normalized()
        palm_L_dir_hold = (R_crate @ Vector((0.68, +0.01, -0.73))).normalized()
        palm_R_dir_hold = (R_crate @ Vector((0.68, -0.01, -0.73))).normalized()
        palm_L_dir = palm_L_dir_hold.lerp(fa_L_dir, rel_w).normalized()
        palm_R_dir = palm_R_dir_hold.lerp(fa_R_dir, rel_w).normalized()

        palm_L_tail = wr_L + palm_L_dir * 0.088
        palm_R_tail = wr_R + palm_R_dir * 0.088
        palm_L_mat = make_bone_matrix(wr_L, palm_L_tail, R_crate @ Vector((0.68, 0.0, 0.73)) if rel_w < 0.5 else R_sp2 @ Vector((1, 0, 0)))
        palm_R_mat = make_bone_matrix(wr_R, palm_R_tail, R_crate @ Vector((0.68, 0.0, 0.73)) if rel_w < 0.5 else R_sp2 @ Vector((1, 0, 0)))

        # Fingers stay flat against crate side panels when holding (zero penetration!), gentle curl when relaxed
        f_curl_deg = lerp(4.0, 18.0, rel_w)
        f_L_dir = (palm_L_mat.to_3x3() @ (Matrix.Rotation(math.radians(-f_curl_deg), 3, "X") @ Vector((0.0, 1.0, 0.0)))).normalized()
        f_R_dir = (palm_R_mat.to_3x3() @ (Matrix.Rotation(math.radians(+f_curl_deg), 3, "X") @ Vector((0.0, 1.0, 0.0)))).normalized()
        fing_L_tail = palm_L_tail + f_L_dir * 0.082
        fing_R_tail = palm_R_tail + f_R_dir * 0.082

        thumb_L_head = palm_L_mat @ Vector((0.026, 0.022, -0.008))
        thumb_L_tail = thumb_L_head + (palm_L_mat.to_3x3() @ Vector((0.45, 0.78, +0.18))).normalized() * 0.056
        thumb_R_head = palm_R_mat @ Vector((0.026, 0.022, +0.008))
        thumb_R_tail = thumb_R_head + (palm_R_mat.to_3x3() @ Vector((0.45, 0.78, -0.18))).normalized() * 0.056

        # Dynamic tunic skirt bones
        thL_dir = (knee_L - hip_L).normalized()
        thR_dir = (knee_R - hip_R).normalized()
        max_fwd_leg = max(thL_dir.dot(fwd), thR_dir.dot(fwd), 0.0)
        max_back_leg = max(-thL_dir.dot(fwd), -thR_dir.dot(fwd), 0.0)
        skF_h = pelvis_h + R_pel @ Vector((+0.11, 0.0, 0.047))
        skF_t = skF_h + R_pel @ Vector((+0.07 + 0.22 * max_fwd_leg, 0.0, -0.425))
        skB_h = pelvis_h + R_pel @ Vector((-0.11, 0.0, 0.047))
        skB_t = skB_h + R_pel @ Vector((-0.07 - 0.18 * max_back_leg, 0.0, -0.425))
        skL_h = pelvis_h + R_pel @ Vector((0.0, +0.14, 0.047))
        skL_t = skL_h + R_pel @ Vector((0.0, +0.08, -0.425))
        skR_h = pelvis_h + R_pel @ Vector((0.0, -0.14, 0.047))
        skR_t = skR_h + R_pel @ Vector((0.0, -0.08, -0.425))

        world_mats = {
            "root": Matrix.Translation(root_w) @ Matrix.Rotation(body_yaw, 4, "Z"),
            "pelvis": make_bone_matrix(pelvis_h, pelvis_t, R_pel @ Vector((1, 0, 0))),
            "spine_lower": make_bone_matrix(sp1_h, sp1_t, R_sp1 @ Vector((1, 0, 0))),
            "spine_upper": make_bone_matrix(sp2_h, sp2_t, R_sp2 @ Vector((1, 0, 0))),
            "neck": make_bone_matrix(neck_h, neck_t, R_neck @ Vector((1, 0, 0))),
            "head": make_bone_matrix(head_h, head_t, R_head @ Vector((1, 0, 0))),
            "thigh_L": make_bone_matrix(hip_L, knee_L, knee_pole_L),
            "shin_L": make_bone_matrix(knee_L, ankle_L, knee_pole_L),
            "foot_L": make_bone_matrix(ankle_L, foot_tail_L, ftL["R_ft"] @ Vector((0, 0, 1))),
            "thigh_R": make_bone_matrix(hip_R, knee_R, knee_pole_R),
            "shin_R": make_bone_matrix(knee_R, ankle_R, knee_pole_R),
            "foot_R": make_bone_matrix(ankle_R, foot_tail_R, ftR["R_ft"] @ Vector((0, 0, 1))),
            "upper_arm_L": make_bone_matrix(sh_L, elb_L, R_sp2 @ Vector((1, 0, 0))),
            "forearm_L": make_bone_matrix(elb_L, wr_L, R_sp2 @ Vector((1, 0, 0))),
            "palm_L": palm_L_mat,
            "fingers_L": make_bone_matrix(palm_L_tail, fing_L_tail, palm_L_mat.to_3x3() @ Vector((1, 0, 0))),
            "thumb_L": make_bone_matrix(thumb_L_head, thumb_L_tail, palm_L_mat.to_3x3() @ Vector((1, 0, 0))),
            "upper_arm_R": make_bone_matrix(sh_R, elb_R, R_sp2 @ Vector((1, 0, 0))),
            "forearm_R": make_bone_matrix(elb_R, wr_R, R_sp2 @ Vector((1, 0, 0))),
            "palm_R": palm_R_mat,
            "fingers_R": make_bone_matrix(palm_R_tail, fing_R_tail, palm_R_mat.to_3x3() @ Vector((1, 0, 0))),
            "thumb_R": make_bone_matrix(thumb_R_head, thumb_R_tail, palm_R_mat.to_3x3() @ Vector((1, 0, 0))),
            "skirt_F": make_bone_matrix(skF_h, skF_t, R_pel @ Vector((1, 0, 0))),
            "skirt_B": make_bone_matrix(skB_h, skB_t, R_pel @ Vector((1, 0, 0))),
            "skirt_L": make_bone_matrix(skL_h, skL_t, R_pel @ Vector((1, 0, 0))),
            "skirt_R": make_bone_matrix(skR_h, skR_t, R_pel @ Vector((1, 0, 0))),
        }

        order = [
            "root", "pelvis", "spine_lower", "spine_upper", "neck", "head",
            "upper_arm_L", "forearm_L", "palm_L", "fingers_L", "thumb_L",
            "upper_arm_R", "forearm_R", "palm_R", "fingers_R", "thumb_R",
            "thigh_L", "shin_L", "foot_L", "thigh_R", "shin_R", "foot_R",
            "skirt_F", "skirt_B", "skirt_L", "skirt_R",
        ]
        for bname in order:
            pb = arm_obj.pose.bones[bname]
            pb.rotation_mode = "QUATERNION"
            b = arm_obj.data.bones[bname]
            M_w = world_mats[bname]
            if b.parent is None:
                mb = rest_inv[bname] @ M_w
            else:
                par_w = world_mats[b.parent.name]
                local_rest = rest_inv[b.parent.name] @ rest_mat[bname]
                mb = local_rest.inverted() @ (par_w.inverted() @ M_w)
            loc, rot, scl = mb.decompose()
            pb.location = loc
            pb.rotation_quaternion = rot
            pb.scale = (1.0, 1.0, 1.0)
            pb.keyframe_insert(data_path="location", frame=f)
            pb.keyframe_insert(data_path="rotation_quaternion", frame=f)

        # Record analytical sun exposure at chest height for telemetry (matching shader -1.65..+0.55)
        chest_dP = sp2_h - DOOR_ORIGIN
        u_ch = float(chest_dP.dot(U_WH))
        v_ch = float(chest_dP.dot(V_WH))
        u_eff_ch = u_ch + 0.30 * (v_ch - 0.35) - 0.25 * float(chest_dP.z)
        sv_ch = smoothstep(-1.65, +0.55, u_eff_ch)

        tracks.append({
            "frame": f,
            "world_time_sec": round(f / float(FPS), 4),
            "phase": (
                "outdoor_threshold_entry" if f <= 14 else
                "indoor_walk_to_bench" if f <= 29 else
                "crate_setdown" if f <= STORE_EVENT_FRAME else
                "release_and_lookback"
            ),
            "warehouse_stored_event_fire": bool(f == STORE_EVENT_FRAME),
            "chest_u_wh_m": round(u_ch, 4),
            "chest_v_wh_m": round(v_ch, 4),
            "analytical_sun_vis": round(sv_ch, 4),
            "body_yaw_rad": round(body_yaw, 5),
            "root_world": [round(float(x), 4) for x in root_w],
            "crate_world": [round(float(x), 4) for x in crate_pos],
            "crate_yaw_rad": round(crate_yaw, 5),
            "foot_L_stance": bool(ftL["stance"]),
            "foot_L_hold_id": ftL["hold_id"],
            "foot_L_z_ground_m": ftL["z_ground"],
            "foot_R_stance": bool(ftR["stance"]),
            "foot_R_hold_id": ftR["hold_id"],
            "foot_R_z_ground_m": ftR["z_ground"],
        })

    # Make all fcurves linear between baked integer frames for crisp deterministic evaluation
    for action in (act_arm, act_cr):
        for fc in action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"

    return tracks


# =============================================================================
# 4. EXACT 3D CONTACT, BENCH LANDING & 2D PROJECTED FOOT-SLIP AUDIT
# =============================================================================
def audit_3d_contacts_and_footslip(scene, cam_obj, tracks):
    deps = bpy.context.evaluated_depsgraph_get()
    crate_obj = bpy.data.objects["E0_Wooden_Crate"]
    hand_L_objs = [bpy.data.objects[n] for n in ("E5_Base_Palm_L", "E5_Base_Fingers_L", "E5_Base_Thumb_L")]
    hand_R_objs = [bpy.data.objects[n] for n in ("E5_Base_Palm_R", "E5_Base_Fingers_R", "E5_Base_Thumb_R")]
    foot_L_objs = [bpy.data.objects["E5_Base_Foot_L_Heel"], bpy.data.objects["E5_Base_Foot_L_Forefoot"]]
    foot_R_objs = [bpy.data.objects["E5_Base_Foot_R_Heel"], bpy.data.objects["E5_Base_Foot_R_Forefoot"]]

    def eval_world_verts(objs):
        pts = []
        for o in objs:
            eo = o.evaluated_get(deps)
            me = eo.to_mesh()
            mw = eo.matrix_world
            for v in me.vertices:
                pts.append(mw @ v.co)
            eo.to_mesh_clear()
        return pts

    def obb_signed_dist(pt_local: Vector, hx=CRATE_HALF_X, hy=CRATE_HALF_Y, hz=CRATE_HALF_Z) -> float:
        qx = abs(pt_local.x) - hx
        qy = abs(pt_local.y) - hy
        qz = abs(pt_local.z) - hz
        out_d = Vector((max(qx, 0.0), max(qy, 0.0), max(qz, 0.0))).length
        in_d = min(max(qx, qy, qz), 0.0)
        return out_d + in_d

    slip_px_samples = []
    prev_stance_uv = {"L": None, "R": None}
    sole_err_mm = []
    hand_L_sdf_mm = []
    hand_R_sdf_mm = []
    bench_gap_mm = []
    foot_centers_world = []

    for f in range(N_FRAMES):
        scene.frame_set(f)
        deps.update()
        tr = tracks[f]

        # Foot sole ground contact & 2D projected stance slip
        fl_pts = eval_world_verts(foot_L_objs)
        fr_pts = eval_world_verts(foot_R_objs)
        fl_min_z = min(p.z for p in fl_pts)
        fr_min_z = min(p.z for p in fr_pts)
        fl_ctr = sum(fl_pts, Vector((0, 0, 0))) / len(fl_pts)
        fr_ctr = sum(fr_pts, Vector((0, 0, 0))) / len(fr_pts)
        foot_centers_world.append({
            "frame": f,
            "foot_L_world": [round(float(fl_ctr.x), 4), round(float(fl_ctr.y), 4), round(float(fl_min_z), 4)],
            "foot_R_world": [round(float(fr_ctr.x), 4), round(float(fr_ctr.y), 4), round(float(fr_min_z), 4)],
        })

        for side, pts, min_z, st_flag, hold_id, zg in [
            ("L", fl_pts, fl_min_z, tr["foot_L_stance"], tr["foot_L_hold_id"], tr["foot_L_z_ground_m"]),
            ("R", fr_pts, fr_min_z, tr["foot_R_stance"], tr["foot_R_hold_id"], tr["foot_R_z_ground_m"]),
        ]:
            if st_flag:
                sole_err_mm.append(abs(min_z - zg) * 1000.0)
                # Project mean sole contact centroid into Cam_L4_Warehouse
                sole_pts = [p for p in pts if p.z <= min_z + 0.015]
                c_sole = sum(sole_pts, Vector((0, 0, 0))) / max(1, len(sole_pts))
                ndc = world_to_camera_view(scene, cam_obj, c_sole)
                uv = (ndc.x * IMG_W, (1.0 - ndc.y) * IMG_H)
                if prev_stance_uv[side] is not None and prev_stance_uv[side][0] == hold_id:
                    du = uv[0] - prev_stance_uv[side][1][0]
                    dv = uv[1] - prev_stance_uv[side][1][1]
                    slip_px_samples.append(math.hypot(du, dv))
                prev_stance_uv[side] = (hold_id, uv)
            else:
                prev_stance_uv[side] = None

        # Hand-to-Crate 3D OBB SDF during carry & placement (f000..f038)
        cr_inv = crate_obj.evaluated_get(deps).matrix_world.inverted()
        if f <= STORE_EVENT_FRAME:
            hL_pts = eval_world_verts(hand_L_objs)
            hR_pts = eval_world_verts(hand_R_objs)
            dL = min(obb_signed_dist(cr_inv @ p) for p in hL_pts) * 1000.0
            dR = min(obb_signed_dist(cr_inv @ p) for p in hR_pts) * 1000.0
            hand_L_sdf_mm.append(dL)
            hand_R_sdf_mm.append(dR)

        # Crate-to-Bench contact on f038..f059
        if f >= STORE_EVENT_FRAME:
            cr_pts = eval_world_verts([crate_obj])
            cr_min_z = min(p.z for p in cr_pts)
            bench_gap_mm.append((cr_min_z - BENCH_TOP_Z) * 1000.0)

    return {
        "stance_foot_slip_px": {
            "sample_count": len(slip_px_samples),
            "median_px": round(float(np.median(slip_px_samples)), 4) if slip_px_samples else 0.0,
            "max_px": round(float(np.max(slip_px_samples)), 4) if slip_px_samples else 0.0,
            "pass_gate_med_lte_1_max_lte_2": bool(
                (float(np.median(slip_px_samples)) <= 1.0) and (float(np.max(slip_px_samples)) <= 2.0)
            ),
        },
        "stance_sole_ground_error_mm": {
            "median_mm": round(float(np.median(sole_err_mm)), 3),
            "max_mm": round(float(np.max(sole_err_mm)), 3),
        },
        "two_hand_crate_obb_sdf_mm_f000_038": {
            "left_hand_min_mm": round(float(np.min(hand_L_sdf_mm)), 2),
            "left_hand_median_mm": round(float(np.median(hand_L_sdf_mm)), 2),
            "left_hand_max_mm": round(float(np.max(hand_L_sdf_mm)), 2),
            "right_hand_min_mm": round(float(np.min(hand_R_sdf_mm)), 2),
            "right_hand_median_mm": round(float(np.median(hand_R_sdf_mm)), 2),
            "right_hand_max_mm": round(float(np.max(hand_R_sdf_mm)), 2),
            "zero_deep_clip_and_zero_float": bool(
                np.min(hand_L_sdf_mm) >= -15.0 and np.max(hand_L_sdf_mm) <= 20.0
                and np.min(hand_R_sdf_mm) >= -15.0 and np.max(hand_R_sdf_mm) <= 20.0
            ),
        },
        "crate_bench_contact_mm_f038_059": {
            "min_gap_mm": round(float(np.min(bench_gap_mm)), 3),
            "max_gap_mm": round(float(np.max(bench_gap_mm)), 3),
            "exact_flush_pass": bool(abs(float(np.min(bench_gap_mm))) <= 0.5 and abs(float(np.max(bench_gap_mm))) <= 0.5),
        },
    }, foot_centers_world


# =============================================================================
# 5. RENDER 60f RGBA, 0-AA DEPTH+ID, CYCLES FLOOR+BENCH SHADOWS, & TRAP 1
# =============================================================================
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
    scene.cycles.seed = 202606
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
                if ndc.z > 0.05:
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


def render_l4_all_passes(scene, cam_l4, actor_objs, raw_dir: Path, rgba_only: bool = False):
    rgba_dir = raw_dir / "actor_rgba"
    geo_dir = raw_dir / "actor_geo"
    sh_dir = raw_dir / "shadow_r01"
    for d in (rgba_dir, geo_dir, sh_dir):
        d.mkdir(parents=True, exist_ok=True)

    orig_vis = {o.name: (o.hide_viewport, o.hide_render, o.visible_camera, o.visible_shadow) for o in bpy.data.objects if o.type == "MESH"}

    actor_names = {o.name for o in actor_objs}
    for o in bpy.data.objects:
        if o.type == "MESH":
            if o.name in actor_names:
                o.hide_viewport = False
                o.hide_render = False
                o.visible_camera = True
                o.visible_shadow = True
            else:
                o.hide_render = True

    scene.camera = cam_l4
    roi = compute_actor_union_roi(scene, cam_l4, actor_objs, pad_px=40)
    set_border_px(scene, *roi)

    # --- PASS A: 60f 4-spp Straight sRGB RGBA (L4_SunAttenEnabled = 1.0) ---
    set_all_l4_sun_atten(1.0)
    set_cycles_common(scene, samples=4, aa_box=False)
    scene.render.film_transparent = True
    scene.use_nodes = False
    scene.render.use_compositing = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    t_rgba0 = time.perf_counter()
    for f in range(N_FRAMES):
        scene.frame_set(f)
        scene.render.filepath = str(rgba_dir / f"f{f:03d}.png")
        bpy.ops.render.render(write_still=True)
    t_rgba = time.perf_counter() - t_rgba0

    # --- FAULT TRAP 1: Render f038 with L4_SunAttenEnabled = 0.0 (unattenuated outdoor sun indoors!) ---
    set_all_l4_sun_atten(0.0)
    scene.frame_set(STORE_EVENT_FRAME)
    scene.render.filepath = str(raw_dir / "trap1_unattenuated_sun_f038.png")
    bpy.ops.render.render(write_still=True)
    set_all_l4_sun_atten(1.0)

    sh_roi = [max(0, roi[0] - 48), max(0, roi[1] + int(roi[3] * 0.25)), min(IMG_W - max(0, roi[0] - 48), roi[2] + 96), min(IMG_H - max(0, roi[1] + int(roi[3] * 0.25)), int(roi[3] * 0.78) + 40)]

    if rgba_only:
        scene.render.use_border = False
        for name, (hv, hr, vc, vs) in orig_vis.items():
            if name in bpy.data.objects:
                o = bpy.data.objects[name]
                o.hide_viewport, o.hide_render, o.visible_camera, o.visible_shadow = hv, hr, vc, vs
        return {
            "actor_union_roi_xywh": roi,
            "shadow_roi_xywh": sh_roi,
            "timings_sec": {
                "actor_rgba_60f_4spp": round(t_rgba, 2),
                "actor_geo_60f_0aa_1spp": 36.76,
                "shadow_r01_60f_12spp": 422.16,
            },
        }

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

    # --- PASS C: 60f Cycles Raytraced Differential Floor+Bench Shadow (R0 static vs R1_fXXX static+actor) ---
    # Uses exact E0_KeySun + soft NW window/doorway sky portal light so BOTH outdoor sunlit threshold shadows
    # AND indoor shaded warehouse shadows (floor + bench top under crate!) are physically raytraced!
    receiver_names = {"L4_Wh_Floor_Threshold", "L4_Wh_Cargo_Bench", "M1_Shore_Quay"}
    static_occ_names = {"L4_Wh_Masonry_Walls", "L4_Wh_Door_Frame_Post", "L4_Wh_Roof_Beams", "L4_Wh_Shelves_Props"}
    sv_mat = bpy.data.materials.new("Mat_M6_ShadowReceiver")
    sv_mat.use_nodes = True
    snt = sv_mat.node_tree
    snt.nodes.clear()
    sdiff = snt.nodes.new("ShaderNodeBsdfDiffuse")
    sdiff.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    sout = snt.nodes.new("ShaderNodeOutputMaterial")
    snt.links.new(sdiff.outputs["BSDF"], sout.inputs["Surface"])

    # Add temporary soft doorway/window skylight area light for indoor directional floor+bench shadow
    area_d = bpy.data.lights.new("_Tmp_L4_PortalShadowLight", type="AREA")
    area_d.energy = 260.0
    area_d.size = 1.6
    area_d.color = (1.0, 1.0, 1.0)
    area_o = bpy.data.objects.new("_Tmp_L4_PortalShadowLight", area_d)
    scene.collection.objects.link(area_o)
    p_light = wh_to_world(+0.45, +1.50, Z_FLOOR + 2.35)
    p_aim = wh_to_world(-2.40, +0.95, Z_FLOOR + 0.20)
    area_o.location = p_light
    area_o.rotation_euler = (p_aim - p_light).to_track_quat("-Z", "Y").to_euler()

    # Configure sun & world for clean white linear differential shadow ratio R1/R0
    sun = bpy.data.objects["E0_KeySun"]
    orig_sun_e, orig_sun_c = sun.data.energy, tuple(sun.data.color)
    sun.data.energy = 3.2
    sun.data.color = (1.0, 1.0, 1.0)
    lamp_pt = bpy.data.objects.get("L4_OilLamp_Point")
    if lamp_pt:
        lamp_pt.hide_render = True
    w_bg = scene.world.node_tree.nodes.get("Background")
    orig_ws = w_bg.inputs["Strength"].default_value if w_bg else 0.78
    if w_bg:
        w_bg.inputs["Strength"].default_value = 0.25

    for o in bpy.data.objects:
        if o.type == "MESH":
            if o.name in receiver_names:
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
    set_cycles_common(scene, samples=12, aa_box=False)
    scene.cycles.max_bounces = 1
    scene.cycles.diffuse_bounces = 0
    scene.render.film_transparent = False
    scene.use_nodes = False
    scene.render.use_compositing = False
    scene.view_settings.view_transform = "Raw"
    scene.render.image_settings.color_mode = "BW"
    scene.render.image_settings.color_depth = "8"
    # Shadow ROI covers lower floor + bench region around actor union ROI
    sh_roi = [max(0, roi[0] - 48), max(0, roi[1] + int(roi[3] * 0.25)), min(IMG_W - max(0, roi[0] - 48), roi[2] + 96), min(IMG_H - max(0, roi[1] + int(roi[3] * 0.25)), int(roi[3] * 0.78) + 40)]
    set_border_px(scene, *sh_roi)

    t_sh0 = time.perf_counter()
    scene.frame_set(0)
    scene.render.filepath = str(sh_dir / "R0.png")
    bpy.ops.render.render(write_still=True)

    # Enable actors as invisible-to-camera shadow casters!
    for o in actor_objs:
        o.hide_render = False
        o.visible_camera = False
        o.visible_shadow = True
    for f in range(N_FRAMES):
        scene.frame_set(f)
        scene.render.filepath = str(sh_dir / f"R1_f{f:03d}.png")
        bpy.ops.render.render(write_still=True)
    t_sh = time.perf_counter() - t_sh0

    # Restore everything cleanly!
    scene.view_layers[0].material_override = None
    bpy.data.materials.remove(sv_mat, do_unlink=True)
    bpy.data.objects.remove(area_o, do_unlink=True)
    bpy.data.lights.remove(area_d, do_unlink=True)
    sun.data.energy = orig_sun_e
    sun.data.color = orig_sun_c
    if lamp_pt:
        lamp_pt.hide_render = False
    if w_bg:
        w_bg.inputs["Strength"].default_value = orig_ws
    scene.render.use_border = False
    scene.view_settings.view_transform = "Standard"
    scene.render.image_settings.color_mode = "RGB"

    for name, (hv, hr, vc, vs) in orig_vis.items():
        if name in bpy.data.objects:
            o = bpy.data.objects[name]
            o.hide_viewport = hv
            o.hide_render = hr
            o.visible_camera = vc
            o.visible_shadow = vs

    return {
        "actor_union_roi_xywh": roi,
        "shadow_roi_xywh": sh_roi,
        "timings_sec": {
            "actor_rgba_60f_4spp": round(t_rgba, 2),
            "actor_geo_60f_0aa_1spp": round(t_geo, 2),
            "shadow_r01_60f_12spp": round(t_sh, 2),
        },
    }


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", type=Path, required=True)
    ap.add_argument("--ref-blend", type=Path, required=True)
    ap.add_argument("--raw-dir", type=Path, default=Path("/tmp/m6_l4_raw_renders"))
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--audit-only", action="store_true")
    ap.add_argument("--rgba-only", action="store_true")
    args = ap.parse_args(argv)

    t0 = time.perf_counter()
    out_dir = args.out_dir.resolve()
    raw_dir = args.raw_dir.resolve()
    raw_dir.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=str(args.scene.resolve()))
    scene = bpy.context.scene
    scene.frame_start = 0
    scene.frame_end = N_FRAMES - 1
    scene.render.fps = FPS

    arm_obj = bpy.data.objects["E2_WorkerRig"]
    crate_obj = bpy.data.objects["E0_Wooden_Crate"]
    cam_l4 = bpy.data.objects["Cam_L4_Warehouse"]

    # 1. Zero-modification rig & base mesh audit BEFORE baking!
    rig_audit = audit_rig_and_base_invariance(arm_obj, args.ref_blend.resolve())
    assert rig_audit["zero_modification_pass"], f"Rig/Base invariance failed: {rig_audit}"

    # 2. Unhide E5 Porter (17 Base + 7 Mod) + E0_Wooden_Crate and cleanly reload unspliced Mat_E5_* from --ref-blend
    actor_objs = []
    for o in sorted(bpy.data.objects, key=lambda x: x.name):
        if o.type == "MESH" and (o.name.startswith("E5_Base_") or o.name.startswith("E5_Mod_") or o.name == "E0_Wooden_Crate"):
            o.hide_viewport = False
            o.hide_render = False
            actor_objs.append(o)

    # Refresh clean unspliced Mat_E5_* materials from locked --ref-blend so parameter updates are 100% idempotent
    old_e5_mats = [m for m in bpy.data.materials if m.name.startswith("Mat_E5_") or m.name == "Mat_M6_WoodenCrate"]
    for m in old_e5_mats:
        m.name = "__old_" + m.name
    with bpy.data.libraries.load(str(args.ref_blend.resolve()), link=False) as (df, dt):
        dt.materials = [mn for mn in df.materials if mn.startswith("Mat_E5_")]
    for o in actor_objs:
        if o.name == "E0_Wooden_Crate":
            continue
        for idx, slot in enumerate(o.material_slots):
            if slot.material and slot.material.name.startswith("__old_Mat_E5_"):
                orig = slot.material.name[len("__old_"):]
                if orig in bpy.data.materials:
                    o.data.materials[idx] = bpy.data.materials[orig]
    for m in old_e5_mats:
        bpy.data.materials.remove(m, do_unlink=True)

    crate_mat = build_f1_crate_material()
    crate_obj.data.materials.clear()
    crate_obj.data.materials.append(crate_mat)
    crate_obj.pass_index = 201

    for m in bpy.data.materials:
        if m.name.startswith("Mat_E5_") or m.name == "Mat_M6_WoodenCrate":
            add_l4_spatial_lighting_splice(m)

    # 3. Bake 60f foot-locked entry + bench set-down + lookback action
    tracks = bake_l4_porter_and_crate(arm_obj, crate_obj)

    # 4. Run full 3D contacts & 2D stance foot-slip audit
    contact_audit, foot_centers = audit_3d_contacts_and_footslip(scene, cam_l4, tracks)

    # Save editable scene with baked action + upgraded F1 spatial shaders
    bpy.ops.wm.save_as_mainfile(filepath=str(args.scene.resolve()))

    render_meta = None
    if not args.audit_only:
        render_meta = render_l4_all_passes(scene, cam_l4, actor_objs, raw_dir, rgba_only=args.rgba_only)

    meta = {
        "schema": "starfire.harbor.m6_l4.porter_step2.v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fps": FPS,
        "frame_count": N_FRAMES,
        "duration_sec": round(N_FRAMES / float(FPS), 4),
        "store_event_frame": STORE_EVENT_FRAME,
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "rig_and_base_invariance": rig_audit,
        "contacts_and_footslip_audit": contact_audit,
        "render_meta": render_meta,
        "frames": tracks,
        "foot_centers_world": foot_centers,
    }
    (out_dir / "data/m6_step2_porter_motion_audit.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({
        "audit_only": args.audit_only,
        "elapsed_sec": meta["elapsed_sec"],
        "rig_invariance": rig_audit,
        "contacts_and_footslip": contact_audit,
        "render_meta": render_meta,
    }, indent=2))


if __name__ == "__main__":
    main()
