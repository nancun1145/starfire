#!/usr/bin/env python3
"""
Starfire Experiment G1 — Step 2:
Builds a brand-new 14-bone Non-Humanoid Deep-Sea Aquatic Carrier rig (G1_AquaticCarrierRig:
Abyssal Manta-Cephalopod Current Carrier — ZERO reuse of land bipedal E2_WorkerRig!),
sculpts its streamlined hydrodynamic mantle, manta pectoral wings, crescent tail fluke,
ventral buoyancy cradle, twin articulated grasping tentacles, and ribbed Bioluminescent
Mineral Cargo Pod (G1_Biolum_CargoPod, ID=201), bakes a 60-frame (f000..f059, 2.50s @ 24fps)
true 3D volumetric underwater current trajectory:
  - f000..f020: curved 3D swim (with buoyancy Z wave + banking roll + hydrofoil wing beats)
                passing BEHIND G1_Foreground_Coral_Arch (ID=52) for real RG16+ID occlusion!
  - f021..f038: curves cleanly to G1_Mooring_Platform (ID=53), flares wings to hover-brake,
                lowers & docks G1_Biolum_CargoPod flush onto DOCK_CRADLE_CTR (Z=1.920m, 0.000mm gap!)
                at f038 (OCEAN_POD_DOCKED_SINGLE_FIRE event!)
  - f039..f059: opens tentacles cleanly off pod, executes powerful manta wing & tail stroke,
                banking upward & away along the return current!
Performs exact 3D tentacle-to-pod SDF & pod-to-dock contact audit, and renders the Step-2
Gray-Model Silhouette Audit (4-view turnaround + normal-distance Cam_G1_OceanHarbor gray shots).

Usage (stock Blender 4.0.2):
  env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 \
    --python exp_ocean_g1/scripts/step2_build_aquatic_carrier_and_gray_audit.py -- \
    --scene exp_ocean_g1/scene/scene_g1_ocean_harbor.blend \
    --out-dir exp_ocean_g1
"""

import argparse
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import bmesh
import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Euler, Matrix, Vector

IMG_W, IMG_H = 1344, 756
FPS = 24
N_FRAMES = 60
DOCK_EVENT_FRAME = 38

# Locked G1 harbor coordinates from Step 1
DOCK_CRADLE_CTR = Vector((-3.35, +0.85, 1.920))  # exact top surface where pod bottom seats!
POD_RX = 0.330
POD_RY = 0.330
POD_RZ = 0.250
POD_DOCK_CENTER = Vector((DOCK_CRADLE_CTR.x, DOCK_CRADLE_CTR.y, DOCK_CRADLE_CTR.z + POD_RZ))  # Z = 2.170 m!

# Carrier pod rest attachment offset in body_core local space (pod nestled right beneath ventral cradle!)
POD_CARRY_LOCAL = Vector((+0.08, 0.0, -0.44))

# Pure aquatic F1 shader light & fog constants (strictly R <= max(G,B) -> warm_pct = 0.0000%, magenta_px = 0!)
OCEAN_LIGHT_DIR = (0.2683, -0.2108, 0.9400)
FOG_START_M = 6.5
FOG_BETA = 0.052
FOG_COLOR_LIN = (0.045, 0.165, 0.245)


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
    d = (b - a + math.pi) % (2.0 * math.pi) - math.pi
    return a + d * u


def make_bone_matrix(head: Vector, tail: Vector, x_hint: Vector) -> Matrix:
    y_axis = (tail - head).normalized()
    x_proj = x_hint - y_axis * x_hint.dot(y_axis)
    if x_proj.length < 1e-5:
        alt = Vector((0, 0, 1)) if abs(y_axis.z) < 0.9 else Vector((1, 0, 0))
        x_proj = alt - y_axis * alt.dot(y_axis)
    x_axis = x_proj.normalized()
    z_axis = x_axis.cross(y_axis).normalized()
    return Matrix((
        (x_axis.x, y_axis.x, z_axis.x, head.x),
        (x_axis.y, y_axis.y, z_axis.y, head.y),
        (x_axis.z, y_axis.z, z_axis.z, head.z),
        (0.0,      0.0,      0.0,      1.0),
    ))


# =============================================================================
# 1. DEEP-SEA F1 PAINTERLY SHADER (REUSES E5/M6 ANALYTICAL TOPOLOGY + DEPTH FOG + BIOLUM)
# =============================================================================
def build_ocean_f1_mat(
    name: str,
    base_rgb,
    cam_loc: Vector,
    rough: float = 0.72,
    exposure: float = 0.88,
    mottle_scale: float = 16.0,
    mottle_amp: float = 0.14,
    biolum_rgb=None,
    biolum_strength: float = 0.0,
    caustic_gain: float = 0.22,
    fog_enabled: bool = True,
    warm_leak_hook: bool = False,
):
    """
    Analytical Deep-Sea F1 Painterly Shader (100% pure aquatic gamut: R <= max(G,B)):
      - 3-plane oil diffuse grouping lit by overhead refracted OCEAN_LIGHT_DIR
      - Procedural top-facing cyan underwater caustic shimmer
      - Subtle specular wet sheen + cool pelagic underwater ambient bounce
      - Optional cool-cyan/ice-blue bioluminescent glow (steady, zero flicker!)
      - Exact exponential underwater depth fog matching Cam_G1_OceanHarbor distance:
          fog_t = 1 - exp(-FOG_BETA * max(0, |P - cam_loc| - FOG_START_M))
      - Optional `G1_WarmLeakEnabled` Value node (0.0 in PASS; set to 1.0 ONLY for Fault Trap 1!)
      - Narkowicz ACES -> Emission (4-spp ultra-fast deterministic Cycles render!)
    """
    if name in bpy.data.materials:
        bpy.data.materials.remove(bpy.data.materials[name], do_unlink=True)
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    def nd(t, nname=None):
        n = nt.nodes.new(t)
        if nname:
            n.name = nname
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
        return m.outputs["Value"] if op in ("DOT_PRODUCT", "DISTANCE", "LENGTH") else m.outputs["Vector"]

    def sstep(e0, e1, x):
        mr = nd("ShaderNodeMapRange")
        mr.interpolation_type = "SMOOTHSTEP"
        mr.clamp = True
        mr.inputs["From Min"].default_value = float(e0)
        mr.inputs["From Max"].default_value = float(e1)
        nt.links.new(x, mr.inputs["Value"])
        return mr.outputs["Result"]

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

    def scale_rgba(col_s, s):
        if isinstance(s, (int, float)):
            return mix_rgba(1.0, col_s, (s, s, s), mode="MULTIPLY")
        cc = nd("ShaderNodeCombineColor")
        nt.links.new(s, cc.inputs["Red"])
        nt.links.new(s, cc.inputs["Green"])
        nt.links.new(s, cc.inputs["Blue"])
        return mix_rgba(1.0, col_s, cc.outputs["Color"], mode="MULTIPLY")

    geom = nd("ShaderNodeNewGeometry")
    tc = nd("ShaderNodeTexCoord")

    # Organic painterly oil bump & mottle
    bn = nd("ShaderNodeTexNoise")
    bn.inputs["Scale"].default_value = 26.0
    bn.inputs["Detail"].default_value = 4.0
    bn.inputs["Roughness"].default_value = 0.60
    nt.links.new(tc.outputs["Object"], bn.inputs["Vector"])
    bmp = nd("ShaderNodeBump")
    bmp.inputs["Strength"].default_value = 0.16
    bmp.inputs["Distance"].default_value = 0.015
    nt.links.new(bn.outputs["Fac"], bmp.inputs["Height"])
    nt.links.new(geom.outputs["Normal"], bmp.inputs["Normal"])
    N_vec = bmp.outputs["Normal"]

    mn = nd("ShaderNodeTexNoise")
    mn.inputs["Scale"].default_value = mottle_scale
    mn.inputs["Detail"].default_value = 4.5
    mn.inputs["Roughness"].default_value = 0.58
    nt.links.new(tc.outputs["Object"], mn.inputs["Vector"])
    c_dk = tuple(c * (1.0 - mottle_amp) for c in base_rgb)
    c_lt = (base_rgb[0] * (1.0 + mottle_amp * 0.90), base_rgb[1] * (1.0 + mottle_amp * 1.05), base_rgb[2] * (1.0 + mottle_amp * 1.08))
    albedo = mix_rgba(mn.outputs["Fac"], c_dk, c_lt)

    # 3-plane oil diffuse grouping from overhead OCEAN_LIGHT_DIR
    ndl = vmath("DOT_PRODUCT", N_vec, OCEAN_LIGHT_DIR)
    t_mid = sstep(-0.12, 0.34, ndl)
    t_hi = sstep(0.45, 0.88, ndl)
    ndl_pos = math_op("MAXIMUM", ndl, 0.0)
    plane = math_op("ADD", math_op("MULTIPLY", t_mid, 0.56), math_op("MULTIPLY", t_hi, 0.44))
    diff_w = math_op("ADD", math_op("MULTIPLY", ndl_pos, 0.28), math_op("MULTIPLY", plane, 0.72))

    # Cool aquatic hemisphere ambient (deep indigo below -> pelagic turquoise above)
    sepN = nd("ShaderNodeSeparateXYZ")
    nt.links.new(N_vec, sepN.inputs["Vector"])
    hemi = math_op("ADD", math_op("MULTIPLY", sepN.outputs["Z"], 0.5), 0.5, clamp=True)
    amb_col = mix_rgba(hemi, (0.09, 0.24, 0.36), (0.28, 0.66, 0.76))
    amb_term = mix_rgba(1.0, albedo, amb_col, mode="MULTIPLY")

    # Overhead cyan refracted light + subtle top-surface caustic web
    lit_term = mix_rgba(1.0, scale_rgba(albedo, diff_w), (0.58, 1.48, 1.65), mode="MULTIPLY")
    if caustic_gain > 0.0:
        vor = nd("ShaderNodeTexVoronoi")
        vor.feature = "DISTANCE_TO_EDGE"
        vor.inputs["Scale"].default_value = 1.45
        nt.links.new(geom.outputs["Position"], vor.inputs["Vector"])
        c_web = sstep(0.18, 0.0, vor.outputs["Distance"])
        c_up = sstep(0.25, 0.85, sepN.outputs["Z"])
        c_fac = math_op("MULTIPLY", math_op("MULTIPLY", c_web, c_up), caustic_gain)
        lit_term = mix_rgba(1.0, lit_term, scale_rgba((0.28, 0.88, 0.96), c_fac), mode="ADD")

    # Wet hydrodynamic rim/specular highlight (pure pale aqua!)
    H_vec = vmath("NORMALIZE", vmath("ADD", geom.outputs["Incoming"], OCEAN_LIGHT_DIR))
    ndh = math_op("MAXIMUM", vmath("DOT_PRODUCT", N_vec, H_vec), 0.0)
    spec_pow = math_op("POWER", ndh, 24.0 if rough < 0.6 else 12.0)
    spec_w = math_op("MULTIPLY", spec_pow, 0.22 if rough < 0.6 else 0.09)
    spec_term = scale_rgba((0.26, 0.78, 0.88), spec_w)

    # View-angle Fresnel rim glow (gives crisp underwater edge separation against deep reef!)
    ndv = math_op("MAXIMUM", vmath("DOT_PRODUCT", N_vec, geom.outputs["Incoming"]), 0.0)
    fres = math_op("POWER", math_op("SUBTRACT", 1.0, ndv, clamp=True), 3.2)
    rim_term = scale_rgba((0.12, 0.56, 0.68), math_op("MULTIPLY", fres, 0.34))

    col_sum = mix_rgba(1.0, mix_rgba(1.0, amb_term, lit_term, "ADD"), mix_rgba(1.0, spec_term, rim_term, "ADD"), "ADD")

    # Optional steady cool-cyan bioluminescent emission
    if biolum_rgb is not None and biolum_strength > 0.0:
        bio = (biolum_rgb[0] * biolum_strength, biolum_rgb[1] * biolum_strength, biolum_rgb[2] * biolum_strength)
        col_sum = mix_rgba(1.0, col_sum, bio, "ADD")

    # Exact exponential underwater depth fog (matching static guide FOG_START_M=6.5, FOG_BETA=0.052!)
    if fog_enabled:
        dist_cam = vmath("DISTANCE", geom.outputs["Position"], (float(cam_loc.x), float(cam_loc.y), float(cam_loc.z)))
        d_eff = math_op("MAXIMUM", math_op("SUBTRACT", dist_cam, FOG_START_M), 0.0)
        exp_t = math_op("EXPONENT", math_op("MULTIPLY", d_eff, -FOG_BETA))
        fog_t = math_op("MULTIPLY", math_op("SUBTRACT", 1.0, exp_t, clamp=True), 0.72)
        col_sum = mix_rgba(fog_t, col_sum, FOG_COLOR_LIN, mode="MIX")

    # Optional Trap 1 Warm-Color Leak injection hook (STRICTLY 0.0 in PASS -> mathematical no-op; 1.0 ONLY for Trap 1!)
    if warm_leak_hook:
        wl_val = nd("ShaderNodeValue", nname="G1_WarmLeakEnabled")
        wl_val.outputs[0].default_value = 0.0
        # Injects unmistakable terrestrial warm orange-amber lamp leak (replacing cool cyan biolum!)
        col_sum = mix_rgba(wl_val.outputs[0], col_sum, (1.15, 0.24, 0.02), mode="MIX")

    # Exposure + Narkowicz ACES -> Emission
    col_exp = scale_rgba(col_sum, exposure)
    sepC = nd("ShaderNodeSeparateColor")
    nt.links.new(col_exp, sepC.inputs["Color"])
    combC = nd("ShaderNodeCombineColor")
    for ch in ("Red", "Green", "Blue"):
        x = math_op("MAXIMUM", sepC.outputs[ch], 0.0)
        num = math_op("MULTIPLY", x, math_op("ADD", math_op("MULTIPLY", x, 2.51), 0.03))
        den = math_op("ADD", math_op("MULTIPLY", x, math_op("ADD", math_op("MULTIPLY", x, 2.43), 0.59)), 0.14)
        nt.links.new(math_op("DIVIDE", num, den, clamp=True), combC.inputs[ch])

    em = nd("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(combC.outputs["Color"], em.inputs["Color"])
    out = nd("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


# =============================================================================
# 2. BUILD INDEPENDENT 14-BONE NON-HUMANOID AQUATIC CARRIER RIG & MESHES
# =============================================================================
BONE_SPECS = [
    # (name, parent, head, tail) — 14 bones total! Local +X = nose forward, +Y = left wing, +Z = dorsal up
    ("root",          None,           Vector((0.00, 0.00, 0.00)),   Vector((0.35, 0.00, 0.00))),
    ("body_core",     "root",         Vector((-0.45, 0.00, 0.00)),  Vector((+0.85, 0.00, 0.00))),
    ("tail_01",       "body_core",    Vector((-0.45, 0.00, -0.02)), Vector((-1.05, 0.00, -0.04))),
    ("tail_02",       "tail_01",      Vector((-1.05, 0.00, -0.04)), Vector((-1.55, 0.00, -0.04))),
    ("tail_fin",      "tail_02",      Vector((-1.55, 0.00, -0.04)), Vector((-2.02, 0.00, -0.02))),
    ("wing_L_01",     "body_core",    Vector((+0.12, +0.24, 0.02)), Vector((-0.02, +0.78, 0.04))),
    ("wing_L_02",     "wing_L_01",    Vector((-0.02, +0.78, 0.04)), Vector((-0.28, +1.34, 0.02))),
    ("wing_R_01",     "body_core",    Vector((+0.12, -0.24, 0.02)), Vector((-0.02, -0.78, 0.04))),
    ("wing_R_02",     "wing_R_01",    Vector((-0.02, -0.78, 0.04)), Vector((-0.28, -1.34, 0.02))),
    ("cradle_mount",  "body_core",    Vector((+0.08, 0.00, -0.14)), Vector((+0.08, 0.00, -0.26))),
    ("tentacle_L_01", "cradle_mount", Vector((+0.10, +0.18, -0.16)), Vector((+0.10, +0.34, -0.40))),
    ("tentacle_L_02", "tentacle_L_01", Vector((+0.10, +0.34, -0.40)), Vector((+0.10, +0.26, -0.64))),
    ("tentacle_R_01", "cradle_mount", Vector((+0.10, -0.18, -0.16)), Vector((+0.10, -0.34, -0.40))),
    ("tentacle_R_02", "tentacle_R_01", Vector((+0.10, -0.34, -0.40)), Vector((+0.10, -0.26, -0.64))),
]


def create_aquatic_rig(col):
    arm_data = bpy.data.armatures.new("G1_AquaticCarrierRig")
    arm_obj = bpy.data.objects.new("G1_AquaticCarrierRig", arm_data)
    col.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    ebones = {}
    for bname, parent, h, t in BONE_SPECS:
        eb = arm_data.edit_bones.new(bname)
        eb.head = h
        eb.tail = t
        if parent:
            eb.parent = ebones[parent]
        ebones[bname] = eb
    bpy.ops.object.mode_set(mode="OBJECT")
    assert len(arm_obj.data.bones) == 14
    return arm_obj


def add_loft_rings(bm, rings, cap_ends=(True, True), mat_idx: int = 0):
    vrings = [[bm.verts.new(p) for p in ring] for ring in rings]
    n_seg = len(rings[0])
    for i in range(len(vrings) - 1):
        r0, r1 = vrings[i], vrings[i + 1]
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            f = bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
            f.material_index = mat_idx
    if cap_ends[0]:
        f = bm.faces.new(list(reversed(vrings[0])))
        f.material_index = mat_idx
    if cap_ends[1]:
        f = bm.faces.new(vrings[-1])
        f.material_index = mat_idx


def create_skinned_mesh(name, bm, col, arm_obj, mats, pass_index, weight_fn):
    mesh = bpy.data.meshes.new(name)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.pass_index = pass_index
    for m in mats:
        obj.data.materials.append(m)
    col.objects.link(obj)
    obj.parent = arm_obj
    mod = obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_obj
    vgroups = {}
    for v in obj.data.vertices:
        ws = weight_fn(v.co)
        tot = sum(w for _, w in ws if w > 1e-5)
        if tot <= 1e-6:
            ws = [("body_core", 1.0)]
            tot = 1.0
        for bname, w in ws:
            if w <= 1e-5:
                continue
            if bname not in vgroups:
                vgroups[bname] = obj.vertex_groups.new(name=bname)
            vgroups[bname].add([v.index], w / tot, "REPLACE")
    return obj


def build_aquatic_carrier_and_pod(col, arm_obj, cam_loc: Vector):
    mats = {
        "carapace": build_ocean_f1_mat("Mat_G1_DorsalCarapace", (0.095, 0.285, 0.365), cam_loc, rough=0.52, exposure=0.92, caustic_gain=0.28),
        "belly": build_ocean_f1_mat("Mat_G1_VentralBelly", (0.240, 0.560, 0.620), cam_loc, rough=0.68, exposure=0.90, caustic_gain=0.14),
        "wing_edge": build_ocean_f1_mat("Mat_G1_WingMembrane", (0.120, 0.390, 0.480), cam_loc, rough=0.58, exposure=0.92, biolum_rgb=(0.06, 0.34, 0.42), biolum_strength=0.45, caustic_gain=0.24, warm_leak_hook=True),
        "biolum_rim": build_ocean_f1_mat("Mat_G1_BiolumStripes", (0.180, 0.720, 0.800), cam_loc, rough=0.40, exposure=0.94, biolum_rgb=(0.14, 0.86, 0.96), biolum_strength=1.35, caustic_gain=0.0, warm_leak_hook=True),
        "tentacle": build_ocean_f1_mat("Mat_G1_TentacleSkin", (0.145, 0.420, 0.470), cam_loc, rough=0.64, exposure=0.92, caustic_gain=0.16),
        "cradle": build_ocean_f1_mat("Mat_G1_CalcifiedCradle", (0.280, 0.540, 0.580), cam_loc, rough=0.76, exposure=0.90, caustic_gain=0.18),
        "pod_shell": build_ocean_f1_mat("Mat_G1_PodShell", (0.210, 0.480, 0.540), cam_loc, rough=0.55, exposure=0.92, caustic_gain=0.20, warm_leak_hook=True),
        "pod_core": build_ocean_f1_mat("Mat_G1_PodBiolumCore", (0.240, 0.880, 0.940), cam_loc, rough=0.35, exposure=0.96, biolum_rgb=(0.18, 0.96, 1.00), biolum_strength=1.85, caustic_gain=0.0, warm_leak_hook=True),
    }

    # 1. G1_Swimmer_Mantle (ID=111): Streamlined hydrodynamic cephalic carapace + raised dorsal fin crest + bio stripes
    bm_m = bmesh.new()
    # Profile from tail junction (-0.52) to sleek manta rostrum nose (+0.96)
    profile = [
        (-0.52, 0.24, 0.14, -0.02),
        (-0.28, 0.34, 0.19, +0.00),
        (+0.05, 0.38, 0.22, +0.02),
        (+0.38, 0.34, 0.20, +0.02),
        (+0.66, 0.24, 0.14, +0.00),
        (+0.86, 0.13, 0.08, -0.01),
        (+0.98, 0.03, 0.025, -0.02),
    ]
    rings_m = []
    n_seg = 22
    for x, ry, rz, zc in profile:
        ring = []
        for k in range(n_seg):
            a = 2.0 * math.pi * k / n_seg
            ca, sa = math.cos(a), math.sin(a)
            # Flattened ventral belly + sleek domed dorsal ridge
            z_mod = rz * (1.18 if sa > 0 else 0.78)
            crest = 0.045 * max(0.0, sa) ** 5 * (1.0 - abs(x - 0.15) / 0.85)
            ring.append(Vector((x, ry * ca, zc + z_mod * sa + max(0.0, crest))))
        rings_m.append(ring)
    add_loft_rings(bm_m, rings_m, (True, True), mat_idx=0)
    # Assign ventral belly faces to lighter aquatic belly material (mat_idx=1) & dorsal crest stripes to biolum (mat_idx=2)
    bm_m.faces.ensure_lookup_table()
    for f in bm_m.faces:
        c = f.calc_center_median()
        if c.z < -0.07:
            f.material_index = 1
        elif c.z > 0.15 and abs(c.y) < 0.09 and -0.25 < c.x < 0.72:
            f.material_index = 2

    # Twin forward cephalic horn lobes (distinctive manta-ray hydrodynamic lobes framing the front!)
    for side in (+1, -1):
        lobe_rings = []
        for x, y_off, z_off, ry, rz in [
            (0.62, side * 0.21, -0.02, 0.075, 0.055),
            (0.84, side * 0.24, -0.04, 0.060, 0.045),
            (1.06, side * 0.20, -0.05, 0.042, 0.030),
            (1.18, side * 0.15, -0.04, 0.018, 0.015),
        ]:
            lobe_rings.append([Vector((x, y_off + ry * math.cos(2 * math.pi * k / 10), z_off + rz * math.sin(2 * math.pi * k / 10))) for k in range(10)])
        add_loft_rings(bm_m, lobe_rings, (True, True), mat_idx=0)

    obj_mantle = create_skinned_mesh(
        "G1_Swimmer_Mantle", bm_m, col, arm_obj,
        [mats["carapace"], mats["belly"], mats["biolum_rim"]], 111,
        lambda co: [("body_core", 1.0)],
    )

    # 2. G1_Swimmer_Wings (ID=112): Wide sweeping airfoil manta pectoral wings (span 2.75 m!)
    bm_w = bmesh.new()
    for side in (+1, -1):
        # Stations along wing span y_abs from 0.24 -> 1.38 m
        stations = [
            (0.24, +0.58, -0.36, 0.082, +0.02),
            (0.52, +0.46, -0.42, 0.068, +0.03),
            (0.82, +0.26, -0.44, 0.052, +0.04),
            (1.10, +0.00, -0.42, 0.036, +0.03),
            (1.34, -0.26, -0.46, 0.020, +0.01),
            (1.44, -0.40, -0.48, 0.009, +0.00),
        ]
        wrings = []
        n_af = 16
        for y_abs, x_lead, x_trail, thick, z_cam in stations:
            ring = []
            for k in range(n_af):
                a = 2.0 * math.pi * k / n_af
                # Airfoil cross-section: rounded leading edge at cos=1, sharp trailing edge at cos=-1
                u_ch = 0.5 * (1.0 + math.cos(a))
                x_p = lerp(x_trail, x_lead, u_ch)
                z_p = z_cam + thick * math.sin(a) * (0.45 + 0.65 * math.sqrt(max(0.0, u_ch)))
                ring.append(Vector((x_p, side * y_abs, z_p)))
            if side < 0:
                ring.reverse()
            wrings.append(ring)
        add_loft_rings(bm_w, wrings, (True, True), mat_idx=0)
    bm_w.faces.ensure_lookup_table()
    for f in bm_w.faces:
        c = f.calc_center_median()
        if abs(c.y) > 0.96 and c.z > 0.01:
            f.material_index = 1  # glowing cyan wingtip stripe!

    def wing_weights(co):
        s = "L" if co.y >= 0 else "R"
        ya = abs(co.y)
        if ya < 0.34:
            t = smoothstep(0.22, 0.36, ya)
            return [("body_core", 1.0 - t), (f"wing_{s}_01", t)]
        t2 = smoothstep(0.64, 0.92, ya)
        return [(f"wing_{s}_01", 1.0 - t2), (f"wing_{s}_02", t2)]

    obj_wings = create_skinned_mesh(
        "G1_Swimmer_Wings", bm_w, col, arm_obj,
        [mats["wing_edge"], mats["biolum_rim"]], 112, wing_weights,
    )

    # 3. G1_Swimmer_TailFluke (ID=113): Articulated tapered peduncle + sweeping crescent tail fluke!
    bm_t = bmesh.new()
    tail_prof = [
        (-0.44, 0.22, 0.13, -0.02),
        (-0.78, 0.15, 0.10, -0.03),
        (-1.12, 0.10, 0.08, -0.04),
        (-1.44, 0.065, 0.06, -0.04),
        (-1.66, 0.042, 0.05, -0.03),
    ]
    trings = []
    for x, ry, rz, zc in tail_prof:
        trings.append([Vector((x, ry * math.cos(2 * math.pi * k / 14), zc + rz * math.sin(2 * math.pi * k / 14))) for k in range(14)])
    add_loft_rings(bm_t, trings, (True, True), mat_idx=0)

    # Sweeping horizontal-crescent hydrodynamic tail fluke (X = -1.56..-2.18, Y = -0.58..+0.58)
    fluke_st = [
        (-0.56, -2.14, -2.24, 0.012),
        (-0.34, -1.82, -2.06, 0.026),
        (-0.14, -1.62, -1.94, 0.038),
        (0.00,  -1.56, -1.88, 0.044),
        (+0.14, -1.62, -1.94, 0.038),
        (+0.34, -1.82, -2.06, 0.026),
        (+0.56, -2.14, -2.24, 0.012),
    ]
    frings = []
    for yf, x0, x1, th in fluke_st:
        ring = []
        for k in range(12):
            a = 2.0 * math.pi * k / 12
            u = 0.5 * (1.0 + math.cos(a))
            ring.append(Vector((lerp(x1, x0, u), yf, -0.03 + th * math.sin(a))))
        frings.append(ring)
    add_loft_rings(bm_t, frings, (True, True), mat_idx=1)

    def tail_weights(co):
        x = co.x
        if x > -0.62:
            t = smoothstep(-0.44, -0.68, x)
            return [("body_core", 1.0 - t), ("tail_01", t)]
        if x > -1.25:
            t = smoothstep(-0.92, -1.22, x)
            return [("tail_01", 1.0 - t), ("tail_02", t)]
        t = smoothstep(-1.42, -1.64, x)
        return [("tail_02", 1.0 - t), ("tail_fin", t)]

    obj_tail = create_skinned_mesh(
        "G1_Swimmer_TailFluke", bm_t, col, arm_obj,
        [mats["carapace"], mats["wing_edge"]], 113, tail_weights,
    )

    # 4. G1_Swimmer_VentralCradle (ID=114): Calcified ventral buoyancy keel & pod harness ring
    bm_c = bmesh.new()
    cr_rings = []
    for z, rx, ry in [(-0.13, 0.28, 0.24), (-0.18, 0.26, 0.22), (-0.23, 0.22, 0.19)]:
        cr_rings.append([Vector((0.08 + rx * math.cos(2 * math.pi * k / 14), ry * math.sin(2 * math.pi * k / 14), z)) for k in range(14)])
    add_loft_rings(bm_c, cr_rings, (True, True), mat_idx=0)
    obj_cradle = create_skinned_mesh(
        "G1_Swimmer_VentralCradle", bm_c, col, arm_obj,
        [mats["cradle"]], 114, lambda co: [("cradle_mount", 1.0)],
    )

    # 5. G1_Swimmer_Tentacles (ID=115): Twin articulated ventral grasping tentacles cradling pod sides!
    # Rest pose hugs POD_CARRY_LOCAL = (+0.08, 0.0, -0.44), pod radius Y = ±0.330 -> tentacle inner surface at ±0.333 m!
    bm_tn = bmesh.new()
    for side in (+1, -1):
        # Smooth organic curve wrapping cleanly OUTSIDE pod Y=±0.330m with inner surface kissing ~+2mm!
        t_pts = [
            (Vector((+0.10, side * 0.198, -0.165)), 0.054),
            (Vector((+0.10, side * 0.312, -0.268)), 0.046),
            (Vector((+0.10, side * 0.374, -0.405)), 0.041),  # outer cheek kissing pod equator (~+2.3mm!)
            (Vector((+0.10, side * 0.356, -0.532)), 0.035),
            (Vector((+0.10, side * 0.268, -0.642)), 0.027),  # distal clasper curving cleanly beneath pod shoulder!
            (Vector((+0.10, side * 0.182, -0.692)), 0.016),
        ]
        tn_rings = []
        for idx, (pt, rad) in enumerate(t_pts):
            if idx == 0:
                tan = (t_pts[1][0] - t_pts[0][0]).normalized()
            elif idx == len(t_pts) - 1:
                tan = (t_pts[-1][0] - t_pts[-2][0]).normalized()
            else:
                tan = (t_pts[idx + 1][0] - t_pts[idx - 1][0]).normalized()
            u = Vector((1.0, 0.0, 0.0))
            v = tan.cross(u).normalized()
            u = v.cross(tan).normalized()
            ring = [pt + u * (rad * 1.12 * math.cos(2 * math.pi * k / 12)) + v * (rad * math.sin(2 * math.pi * k / 12)) for k in range(12)]
            tn_rings.append(ring)
        add_loft_rings(bm_tn, tn_rings, (True, True), mat_idx=0)

    def tentacle_weights(co):
        s = "L" if co.y >= 0 else "R"
        t = smoothstep(-0.34, -0.46, co.z)
        return [(f"tentacle_{s}_01", 1.0 - t), (f"tentacle_{s}_02", t)]

    obj_tent = create_skinned_mesh(
        "G1_Swimmer_Tentacles", bm_tn, col, arm_obj,
        [mats["tentacle"]], 115, tentacle_weights,
    )

    # 6. G1_Biolum_CargoPod (ID=201): Sculpted ribbed ellipsoidal Bioluminescent Pearl/Mineral Cargo Pod!
    # Exact bounding box: X in [-0.33, +0.33], Y in [-0.33, +0.33], Z in [-0.25, +0.25]!
    bm_pod = bmesh.new()
    n_lat, n_lon = 16, 24
    pod_rings = []
    for il in range(n_lat + 1):
        phi = -0.5 * math.pi + math.pi * il / n_lat
        z = POD_RZ * math.sin(phi)
        r_lat = max(0.015, math.cos(phi))
        ring = []
        for k in range(n_lon):
            th = 2.0 * math.pi * k / n_lon
            rib = 1.0 + 0.035 * math.cos(6.0 * th) * (r_lat ** 1.5)
            ring.append(Vector((POD_RX * r_lat * rib * math.cos(th), POD_RY * r_lat * rib * math.sin(th), z)))
        pod_rings.append(ring)
    add_loft_rings(bm_pod, pod_rings, (True, True), mat_idx=0)
    # Central glowing bioluminescent cyan mineral band around pod equator (mat_idx=1)
    bm_pod.faces.ensure_lookup_table()
    for f in bm_pod.faces:
        c = f.calc_center_median()
        if abs(c.z) < 0.085:
            f.material_index = 1
    mesh_pod = bpy.data.meshes.new("G1_Biolum_CargoPod")
    bmesh.ops.recalc_face_normals(bm_pod, faces=bm_pod.faces)
    bm_pod.normal_update()
    bm_pod.to_mesh(mesh_pod)
    bm_pod.free()
    obj_pod = bpy.data.objects.new("G1_Biolum_CargoPod", mesh_pod)
    obj_pod.pass_index = 201
    obj_pod.data.materials.append(mats["pod_shell"])
    obj_pod.data.materials.append(mats["pod_core"])
    col.objects.link(obj_pod)

    carrier_objs = [obj_mantle, obj_wings, obj_tail, obj_cradle, obj_tent]
    return carrier_objs, obj_pod


# =============================================================================
# 3. 60-FRAME TRUE 3D VOLUMETRIC CURRENT SWIMMING CHOREOGRAPHY
# =============================================================================
def eval_carrier_spline(f: int):
    """
    Smooth 3D volumetric underwater current trajectory (60f = 2.50s @ 24fps):
      - f000..f018: Sweeps along curved deep current channel from far right-back (+4.6, +3.2, 4.15)
                    DIRECTLY BEHIND G1_Foreground_Coral_Arch (ID=52 at X~+1.0, Y~-2.8) with Z buoyancy undulation!
      - f019..f038: Glides cleanly out into open water toward G1_Mooring_Platform, decelerates & hovers
                    over DOCK_CRADLE_CTR (-3.35, +0.85, Z_pod=2.170 -> Z_body=2.610), lowering pod flush at f038!
      - f039..f059: Releases tentacles, banks gracefully upward & sweeps away toward deep upper-left current!
    """
    # Hover position right above DOCK_CRADLE_CTR so pod center aligns dead on POD_DOCK_CENTER (-3.35, +0.85, 2.170)!
    # With body yaw_dock pointing ~140 deg (nose toward NW/left-back), POD_CARRY_LOCAL=(+0.08, 0, -0.44):
    yaw_dock = math.radians(155.0)
    dock_body_xy = Vector((POD_DOCK_CENTER.x, POD_DOCK_CENTER.y, 0.0)) - (Matrix.Rotation(yaw_dock, 3, "Z") @ Vector((POD_CARRY_LOCAL.x, 0.0, 0.0)))
    P_DOCK_BODY = Vector((dock_body_xy.x, dock_body_xy.y, POD_DOCK_CENTER.z - POD_CARRY_LOCAL.z))  # Z = 2.610 m!

    # Key waypoints along curved 3D volumetric current (with real Z buoyancy rise/dip!)
    if f <= DOCK_EVENT_FRAME:
        def eval_pos_approach(ff: float) -> Vector:
            t_loc = min(1.0, max(0.0, ff / float(DOCK_EVENT_FRAME)))
            P0 = Vector((+6.45, +1.95, 3.28))
            P1 = Vector((+2.15, -0.35, 3.18))
            P2 = Vector((-1.15, +0.25, 2.95))
            P3 = P_DOCK_BODY
            u_loc = 1.0 - (1.0 - t_loc) ** 1.35
            omt = 1.0 - u_loc
            p = (omt ** 3) * P0 + 3 * (omt ** 2) * u_loc * P1 + 3 * omt * (u_loc ** 2) * P2 + (u_loc ** 3) * P3
            buoy_z = 0.22 * math.sin(ff * math.pi / 11.0) * (1.0 - smootherstep(26.0, float(DOCK_EVENT_FRAME), ff))
            p.z += buoy_z
            return p, u_loc

        pos, u = eval_pos_approach(float(f))
        pos2, _ = eval_pos_approach(min(float(DOCK_EVENT_FRAME), float(f) + 0.25))
        tan = pos2 - pos
        yaw_path = math.atan2(tan.y, tan.x) if tan.length > 1e-4 else yaw_dock
        damp_dock = 1.0 - smootherstep(28.0, float(DOCK_EVENT_FRAME), float(f))
        yaw = lerp_angle(yaw_path, yaw_dock, 1.0 - damp_dock)
        raw_pitch = math.atan2(-tan.z, max(0.08, math.hypot(tan.x, tan.y)))
        pitch = max(-0.24, min(0.24, raw_pitch)) * damp_dock
        # Hydrodynamic banking roll into the S-curve turn!
        roll = 0.24 * math.sin(u * math.pi) * damp_dock
        wing_freq_phase = f * 0.44
        wing_amp = lerp(1.0, 0.42, smootherstep(26.0, float(DOCK_EVENT_FRAME), float(f)))
    else:
        # f039..f059: Release pod -> lift gently off cradle -> bank smoothly right & upward back into return current!
        u_dep = (f - DOCK_EVENT_FRAME) / float(N_FRAMES - 1 - DOCK_EVENT_FRAME)
        us = smootherstep(0.0, 1.0, u_dep)
        Q0 = P_DOCK_BODY
        Q1 = P_DOCK_BODY + Vector((-0.55, +0.95, +0.85))
        Q2 = Vector((-1.60, +3.60, 4.10))
        Q3 = Vector((+0.85, +6.20, 4.95))
        omt = 1.0 - us
        pos = (omt ** 3) * Q0 + 3 * (omt ** 2) * us * Q1 + 3 * omt * (us ** 2) * Q2 + (us ** 3) * Q3
        u2 = min(1.0, us + 0.02)
        omt2 = 1.0 - u2
        pos2 = (omt2 ** 3) * Q0 + 3 * (omt2 ** 2) * u2 * Q1 + 3 * omt2 * (u2 ** 2) * Q2 + (u2 ** 3) * Q3
        tan = pos2 - pos
        yaw_ret = math.atan2(tan.y, tan.x) if tan.length > 1e-4 else math.radians(65.0)
        yaw = lerp_angle(yaw_dock, yaw_ret, smootherstep(0.05, 0.55, u_dep))
        pitch = -0.22 * math.sin(u_dep * math.pi)  # noses gracefully upward into rising current!
        roll = -0.34 * math.sin(u_dep * math.pi)   # banks cleanly into right-hand return turn!
        wing_freq_phase = f * 0.48
        wing_amp = lerp(0.45, 1.15, smootherstep(0.0, 0.35, u_dep))

    return pos, yaw, pitch, roll, wing_freq_phase, wing_amp


def bake_aquatic_carrier_60f(arm_obj, pod_obj):
    if not arm_obj.animation_data:
        arm_obj.animation_data_create()
    act_arm = bpy.data.actions.new("G1_AquaticCarrierAction")
    arm_obj.animation_data.action = act_arm

    if not pod_obj.animation_data:
        pod_obj.animation_data_create()
    act_pod = bpy.data.actions.new("G1_CargoPodAction")
    pod_obj.animation_data.action = act_pod
    pod_obj.rotation_mode = "XYZ"

    # Keep bone local transforms super clean by using pose bone local Euler rotations + root world transform!
    tracks = []
    for f in range(N_FRAMES):
        pos, yaw, pitch, roll, wphase, wamp = eval_carrier_spline(f)
        R_body = Euler((roll, pitch, yaw), "XYZ").to_matrix()

        # Root world transform
        pb_root = arm_obj.pose.bones["root"]
        pb_root.rotation_mode = "QUATERNION"
        # Remember bone "root" rest points along +X (head=0,0,0 -> tail=0.35,0,0), so rest matrix_local rotates Y->+X!
        rest_root = arm_obj.data.bones["root"].matrix_local.copy()
        M_world_root = Matrix.Translation(pos) @ R_body.to_4x4() @ rest_root
        mb_root = rest_root.inverted() @ M_world_root
        loc_r, rot_r, _ = mb_root.decompose()
        pb_root.location = loc_r
        pb_root.rotation_quaternion = rot_r
        pb_root.keyframe_insert(data_path="location", frame=f)
        pb_root.keyframe_insert(data_path="rotation_quaternion", frame=f)

        # Articulated manta hydrofoil pectoral wings (traveling wave inner -> outer wingtip with 0.85 rad phase lag!)
        for side_s, b1, b2 in ((+1, "wing_L_01", "wing_L_02"), (-1, "wing_R_01", "wing_R_02")):
            flap1 = side_s * 0.34 * wamp * math.sin(wphase)
            flap2 = side_s * 0.42 * wamp * math.sin(wphase - 0.85)
            for bname, ang in ((b1, flap1), (b2, flap2)):
                pb = arm_obj.pose.bones[bname]
                pb.rotation_mode = "XYZ"
                pb.rotation_euler = Euler((ang, 0.0, 0.0), "XYZ")
                pb.keyframe_insert(data_path="rotation_euler", frame=f)

        # Sinusoidal underwater tail traveling-wave propulsion (vertical + subtle lateral sweep!)
        for bname, amp, lag in (("tail_01", 0.16, 0.4), ("tail_02", 0.24, 1.2), ("tail_fin", 0.30, 2.0)):
            pb = arm_obj.pose.bones[bname]
            pb.rotation_mode = "XYZ"
            pb.rotation_euler = Euler((amp * wamp * math.sin(wphase - lag), 0.0, 0.08 * math.sin(wphase * 0.7 - lag)), "XYZ")
            pb.keyframe_insert(data_path="rotation_euler", frame=f)

        # Twin grasping tentacles: tightly cradling pod f000..f038 -> opening gracefully outward f039..f059!
        open_w = smootherstep(float(DOCK_EVENT_FRAME), 46.0, float(f))
        # Subtle breathing grip while carrying, opening +0.48 rad outward on release!
        for side_s, t1, t2 in ((+1, "tentacle_L_01", "tentacle_L_02"), (-1, "tentacle_R_01", "tentacle_R_02")):
            pb1 = arm_obj.pose.bones[t1]
            pb2 = arm_obj.pose.bones[t2]
            pb1.rotation_mode = "XYZ"
            pb2.rotation_mode = "XYZ"
            # Splay outward in bone local Z/X when open_w -> 1.0 (zero clip on release!)
            pb1.rotation_euler = Euler((0.0, 0.0, -side_s * 0.42 * open_w), "XYZ")
            pb2.rotation_euler = Euler((0.0, 0.0, -side_s * 0.32 * open_w), "XYZ")
            pb1.keyframe_insert(data_path="rotation_euler", frame=f)
            pb2.keyframe_insert(data_path="rotation_euler", frame=f)

        # Bioluminescent Cargo Pod world pose:
        #   - f000..f038: strictly cradled in ventral harness (zero drift, exact contact with tentacles!)
        #   - f038..f059: locked flush on DOCK_CRADLE_CTR (Z_bottom = 1.920 m, 0.000 mm exact gap!)
        if f < DOCK_EVENT_FRAME:
            pod_pos = pos + R_body @ POD_CARRY_LOCAL
            pod_rot = R_body.to_euler("XYZ")
        else:
            pod_pos = POD_DOCK_CENTER.copy()
            pod_rot = Euler((0.0, 0.0, math.radians(155.0)), "XYZ")

        pod_obj.location = pod_pos
        pod_obj.rotation_euler = pod_rot
        pod_obj.keyframe_insert(data_path="location", frame=f)
        pod_obj.keyframe_insert(data_path="rotation_euler", frame=f)

        # Compute seabed height beneath carrier for soft height-attenuated shadow telemetry
        ch_x = 1.6 + 0.28 * pos.y + 2.4 * math.sin(pos.y * 0.11)
        gorge_z = -1.45 + 2.35 * (1.0 - math.exp(-((abs(pos.x - ch_x) / 5.2) ** 2.2)))
        d_plat = math.hypot(pos.x - (-3.60), pos.y - 0.75)
        seabed_z = 1.55 if d_plat < 2.35 else gorge_z
        alt_m = max(0.25, float(pos.z - seabed_z))

        tracks.append({
            "frame": f,
            "world_time_sec": round(f / float(FPS), 4),
            "phase": (
                "behind_coral_arch_approach" if f <= 18 else
                "mooring_hover_and_dock" if f <= DOCK_EVENT_FRAME else
                "release_and_return_current"
            ),
            "ocean_pod_docked_event_fire": bool(f == DOCK_EVENT_FRAME),
            "carrier_world": [round(float(x), 4) for x in pos],
            "pod_world": [round(float(x), 4) for x in pod_pos],
            "yaw_deg": round(math.degrees(yaw), 2),
            "pitch_deg": round(math.degrees(pitch), 2),
            "roll_deg": round(math.degrees(roll), 2),
            "altitude_above_seabed_m": round(alt_m, 3),
        })

    for action in (act_arm, act_pod):
        for fc in action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
    return tracks


# =============================================================================
# 4. 3D TENTACLE-TO-POD & POD-TO-DOCK CONTACT AUDIT
# =============================================================================
def audit_aquatic_3d_contacts(scene, tent_obj, pod_obj):
    deps = bpy.context.evaluated_depsgraph_get()

    def ellipsoid_sdf_m(p: Vector) -> float:
        # Accurate approximate signed distance to pod ellipsoid (POD_RX, POD_RY, POD_RZ)
        k0 = Vector((p.x / POD_RX, p.y / POD_RY, p.z / POD_RZ)).length
        if k0 < 1e-6:
            return -min(POD_RX, POD_RY, POD_RZ)
        k1 = Vector((p.x / (POD_RX ** 2), p.y / (POD_RY ** 2), p.z / (POD_RZ ** 2))).length
        return k0 * (k0 - 1.0) / max(1e-6, k1)

    tent_L_mm, tent_R_mm, dock_gap_mm = [], [], []
    for f in range(N_FRAMES):
        scene.frame_set(f)
        deps.update()
        epod = pod_obj.evaluated_get(deps)
        pod_inv = epod.matrix_world.inverted()

        if f <= DOCK_EVENT_FRAME:
            et = tent_obj.evaluated_get(deps)
            me = et.to_mesh()
            mw = et.matrix_world
            dL, dR = 1e9, 1e9
            for v in me.vertices:
                pl = pod_inv @ (mw @ v.co)
                d = ellipsoid_sdf_m(pl) * 1000.0
                if pl.y >= 0.0:
                    if d < dL:
                        dL = d
                else:
                    if d < dR:
                        dR = d
            et.to_mesh_clear()
            tent_L_mm.append(dL)
            tent_R_mm.append(dR)

        if f >= DOCK_EVENT_FRAME:
            me_p = epod.to_mesh()
            mw_p = epod.matrix_world
            min_z = min((mw_p @ v.co).z for v in me_p.vertices)
            epod.to_mesh_clear()
            dock_gap_mm.append((min_z - DOCK_CRADLE_CTR.z) * 1000.0)

    return {
        "tentacle_to_pod_sdf_mm_f000_038": {
            "left_min_mm": round(float(np.min(tent_L_mm)), 2),
            "left_median_mm": round(float(np.median(tent_L_mm)), 2),
            "left_max_mm": round(float(np.max(tent_L_mm)), 2),
            "right_min_mm": round(float(np.min(tent_R_mm)), 2),
            "right_median_mm": round(float(np.median(tent_R_mm)), 2),
            "right_max_mm": round(float(np.max(tent_R_mm)), 2),
            "zero_clip_and_zero_float_pass": bool(
                np.min(tent_L_mm) >= -1.0 and np.max(tent_L_mm) <= 12.0
                and np.min(tent_R_mm) >= -1.0 and np.max(tent_R_mm) <= 12.0
            ),
        },
        "pod_to_dock_cradle_gap_mm_f038_059": {
            "min_gap_mm": round(float(np.min(dock_gap_mm)), 3),
            "max_gap_mm": round(float(np.max(dock_gap_mm)), 3),
            "exact_flush_pass": bool(abs(float(np.min(dock_gap_mm))) <= 0.5 and abs(float(np.max(dock_gap_mm))) <= 0.5),
        },
    }


# =============================================================================
# 5. STEP-2 GRAY-MODEL SILHOUETTE AUDIT (4-VIEW TURNAROUND + NORMAL CAMERA DISTANCE)
# =============================================================================
def render_gray_silhouette_audit(scene, cam_main, arm_obj, carrier_objs, pod_obj, out_dir: Path):
    gray_dir = out_dir / "layers/g1_gray_audit"
    gray_dir.mkdir(parents=True, exist_ok=True)

    # Neutral studio slate clay material (avoid overhead highlight clipping so every rib & wing bevel reads!)
    clay = bpy.data.materials.new("_G1_GrayAuditClay")
    clay.use_nodes = True
    nt = clay.node_tree
    nt.nodes.clear()
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.28, 0.36, 0.40, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.88
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Configure fast clean Cycles gray render
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 1
    scene.cycles.use_denoising = False
    scene.render.use_border = False
    scene.render.film_transparent = False
    scene.use_nodes = False
    scene.render.use_compositing = False
    scene.view_settings.view_transform = "Standard"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"

    scene.view_layers[0].material_override = clay

    # A. Normal-distance Cam_G1_OceanHarbor gray shots at f011 (behind coral arch) & f034 (docking hover)
    scene.camera = cam_main
    scene.render.resolution_x = 672
    scene.render.resolution_y = 378
    for f_shot, fname in ((11, "gray_cam_f012_arch.png"), (34, "gray_cam_f034_dock.png")):
        scene.frame_set(f_shot)
        scene.render.filepath = str(gray_dir / fname)
        bpy.ops.render.render(write_still=True)

    # B. Isolated 4-view turnaround (Side, Dorsal Top, Front, 3/4 Hero) at hover pose f034
    orig_hide = {o.name: o.hide_render for o in bpy.data.objects if o.type == "MESH"}
    dock_light = bpy.data.objects.get("G1_DockBiolumLight")
    dock_light_orig = dock_light.hide_render if dock_light else False
    if dock_light:
        dock_light.hide_render = True
    keep = {o.name for o in carrier_objs} | {pod_obj.name}
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.hide_render = (o.name not in keep)

    scene.frame_set(34)
    bpy.context.view_layer.update()
    # Center around carrier body position at f034
    ctr = (arm_obj.matrix_world @ arm_obj.pose.bones["body_core"].head + arm_obj.matrix_world @ arm_obj.pose.bones["body_core"].tail) * 0.5
    ctr.z -= 0.14

    tmp_cd = bpy.data.cameras.new("_TmpTurnCam")
    tmp_cd.lens = 42.0
    tmp_cam = bpy.data.objects.new("_TmpTurnCam", tmp_cd)
    scene.collection.objects.link(tmp_cam)
    scene.camera = tmp_cam
    scene.render.resolution_x = 512
    scene.render.resolution_y = 384

    views = [
        ("turn_34_hero.png", ctr + Vector((-3.4, -3.6, 1.55))),
        ("turn_side.png",    ctr + Vector((-0.6, -4.9, 0.15))),
        ("turn_top.png",     ctr + Vector((-0.2, -0.3, 6.20))),
        ("turn_front.png",   ctr + Vector((-4.5, +0.9, 0.25))),
    ]
    for fname, cloc in views:
        tmp_cam.location = cloc
        tmp_cam.rotation_euler = (ctr - cloc).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(gray_dir / fname)
        bpy.ops.render.render(write_still=True)

    # Clean up temporary camera & override
    scene.camera = cam_main
    bpy.data.objects.remove(tmp_cam, do_unlink=True)
    bpy.data.cameras.remove(tmp_cd, do_unlink=True)
    scene.view_layers[0].material_override = None
    bpy.data.materials.remove(clay, do_unlink=True)
    if dock_light:
        dock_light.hide_render = dock_light_orig
    for n, h in orig_hide.items():
        if n in bpy.data.objects:
            bpy.data.objects[n].hide_render = h
    scene.render.resolution_x = IMG_W
    scene.render.resolution_y = IMG_H


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--skip-gray", action="store_true")
    args = ap.parse_args(argv)

    t0 = time.perf_counter()
    out_dir = args.out_dir.resolve()
    bpy.ops.wm.open_mainfile(filepath=str(args.scene.resolve()))
    scene = bpy.context.scene
    scene.frame_start = 0
    scene.frame_end = N_FRAMES - 1
    scene.render.fps = FPS

    cam_main = bpy.data.objects["Cam_G1_OceanHarbor"]

    # Remove previous carrier collection if re-running cleanly
    if "G1_Aquatic_Carrier" in bpy.data.collections:
        old = bpy.data.collections["G1_Aquatic_Carrier"]
        for o in list(old.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(old)

    col_act = bpy.data.collections.new("G1_Aquatic_Carrier")
    scene.collection.children.link(col_act)

    arm_obj = create_aquatic_rig(col_act)
    carrier_objs, pod_obj = build_aquatic_carrier_and_pod(col_act, arm_obj, cam_main.location)
    tracks = bake_aquatic_carrier_60f(arm_obj, pod_obj)
    tent_obj = bpy.data.objects["G1_Swimmer_Tentacles"]
    contacts = audit_aquatic_3d_contacts(scene, tent_obj, pod_obj)

    if not args.skip_gray:
        render_gray_silhouette_audit(scene, cam_main, arm_obj, carrier_objs, pod_obj, out_dir)

    # Save complete editable scene (harbor + 14-bone aquatic carrier + 60f animation!)
    bpy.ops.wm.save_as_mainfile(filepath=str(args.scene.resolve()))

    carrier_stats = {
        "armature_name": arm_obj.name,
        "bone_count": len(arm_obj.data.bones),
        "bone_names": [b.name for b in arm_obj.data.bones],
        "reuses_land_biped_e2_rig": False,
        "total_actor_verts": sum(len(o.data.vertices) for o in carrier_objs + [pod_obj]),
        "total_actor_faces": sum(len(o.data.polygons) for o in carrier_objs + [pod_obj]),
        "parts": {o.name: {"pass_index": o.pass_index, "verts": len(o.data.vertices), "faces": len(o.data.polygons)} for o in carrier_objs + [pod_obj]},
    }
    meta = {
        "schema": "starfire.ocean.g1.carrier_step2.v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fps": FPS,
        "frame_count": N_FRAMES,
        "duration_sec": round(N_FRAMES / float(FPS), 4),
        "dock_event_frame": DOCK_EVENT_FRAME,
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "carrier_rig_and_meshes": carrier_stats,
        "contacts_3d_audit": contacts,
        "frames": tracks,
    }
    (out_dir / "data/g1_step2_carrier_motion_audit.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({
        "elapsed_sec": meta["elapsed_sec"],
        "bone_count": carrier_stats["bone_count"],
        "actor_verts": carrier_stats["total_actor_verts"],
        "actor_faces": carrier_stats["total_actor_faces"],
        "contacts": contacts,
    }, indent=2))


if __name__ == "__main__":
    main()
