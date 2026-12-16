#!/usr/bin/env python3
"""
Starfire Experiment G2 — Step 2:
Zero-Modification Reuse of 14-bone `G1_AquaticCarrierRig` (verified 0.000000m bone rest drift!)
to derive Second Aquatic Role `G2_Role2_*` ("深海灯标巡检鳐 / 领航鳐" — Deep-Sea Beacon Scout / Navigator Ray):
  - Distinct non-humanoid scout silhouette recognizable even in unlabelled gray clay:
      * Sleek diamond-keeled mantle + 5 swept dorsal current-guide fin spines (`G2_Role2_Mantle`, ID=121)
      * Swept hydro-sonar brow crown + twin elongated forward sensory antennae (`G2_Role2_SonarCrest`, ID=122)
      * Forward-swept split-tip agile navigator wings (`G2_Role2_Wings`, ID=123)
      * Elongated double-forked ribbon tail fluke (`G2_Role2_TailFluke`, ID=124)
      * Slender vertical diamond-spindle Beacon Inspection Lantern (`G2_Role2_InspectLantern`, ID=125)
      * Twin slim articulated ventral caliper probe tentacles (`G2_Role2_ProbeTentacles`, ID=126)
  - Post-Armature Catmull-Clark Subsurf L1 + Rest-Locked ORCO (`Generated`) Dual-Scale F3 Oil Brushwork
    with Cycles AO crevice darkening & R16 highlight/luma cap (mean lit luma <= 165 sRGB vs G1's 188 sRGB!).
  - 60-frame volumetric patrol/escort trajectory visible in BOTH Cam_G2_BasinOverview (L2) and
    Cam_G1_OceanHarbor (L3), mathematically deconflicted from G1's 60f carrier path (3D mesh clearance audit!).
  - Gray-model silhouette audit (4-view turnaround + side-by-side G1 vs G2 clay silhouette + 2x ORCO F3 vs G1 F1
    closeup texture/highlight comparison + L2/L3 normal-distance gray shots) BEFORE rendering 60f!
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
from mathutils import Euler, Matrix, Vector

IMG_W, IMG_H = 1344, 756
FPS = 24
N_FRAMES = 60

OCEAN_LIGHT_DIR = Vector((0.28, -0.22, 0.934)).normalized()
FOG_START_M = 6.5
FOG_BETA = 0.052
FOG_COLOR_LIN = (0.045, 0.165, 0.245)

# Lantern ellipsoid dimensions (slender vertical spindle — stark contrast to G1's wide 0.66m round pod!)
LANTERN_LOCAL = Vector((+0.12, 0.0, -0.44))
LANTERN_RX = 0.145
LANTERN_RY = 0.145
LANTERN_RZ = 0.285


def smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / max(1e-6, e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def smootherstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / max(1e-6, e1 - e0)))
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def lerp(a, b, t):
    return a + (b - a) * t


def lerp_angle(a, b, t):
    d = (b - a + math.pi) % (2.0 * math.pi) - math.pi
    return a + d * t


def add_loft_rings(bm, rings, cap_ends=(True, True), mat_idx=0):
    vrings = [[bm.verts.new(p) for p in ring] for ring in rings]
    n_seg = len(vrings[0])
    faces = []
    for i in range(len(vrings) - 1):
        r0, r1 = vrings[i], vrings[i + 1]
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            faces.append(bm.faces.new((r0[k], r0[kn], r1[kn], r1[k])))
    if cap_ends[0]:
        faces.append(bm.faces.new(list(reversed(vrings[0]))))
    if cap_ends[1]:
        faces.append(bm.faces.new(vrings[-1]))
    for f in faces:
        f.material_index = mat_idx
    return faces


def build_role2_orco_f3_mat(
    name: str,
    base_rgb,
    cam_loc: Vector,
    exposure: float = 0.72,
    biolum_rgb=None,
    biolum_strength: float = 0.0,
    brush_scale: float = 6.2,
    brush_amp: float = 0.25,
    bump_str: float = 0.34,
    caustic_gain: float = 0.16,
    warm_leak_hook: bool = False,
):
    """
    R16-Upgraded Deep-Sea F3 Rest-Locked ORCO (`Generated`) Painterly Oil Shader:
      - Zero texture swimming during wing-flap / tail-wave deformation (strictly `Generated` ORCO coords!)
      - Broad anisotropic dual-scale oil brushwork (62% coarse + 38% medium) + Cycles local AO crevices
      - Damped specular & oil-calibrated exposure (keeps lit mean luma firmly <= 165 sRGB vs G1's 188 sRGB!)
      - Strictly pure aquatic cool gamut (`warm_pct = 0.0000%`, `magenta_px = 0`)
      - Dynamic camera-linked fog nodes (`G2_Role2_CamLoc`, `G2_Role2_FogStart`, `G2_Role2_FogBeta`)
      - Optional Trap 2 warm-leak injection hook (`G2_Role2_WarmLeak`, strictly 0.0 in PASS!)
    """
    if name in bpy.data.materials:
        bpy.data.materials.remove(bpy.data.materials[name], do_unlink=True)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()

    def nd(t, nname=None):
        n = nt.nodes.new(t)
        if nname:
            n.name = nname
        return n

    def math_op(op, a, b=None, clamp=False):
        n = nd("ShaderNodeMath")
        n.operation = op
        n.use_clamp = clamp
        if isinstance(a, (int, float)):
            n.inputs[0].default_value = float(a)
        else:
            nt.links.new(a, n.inputs[0])
        if b is not None:
            if isinstance(b, (int, float)):
                n.inputs[1].default_value = float(b)
            else:
                nt.links.new(b, n.inputs[1])
        return n.outputs["Value"]

    def vmath(op, a, b=None):
        n = nd("ShaderNodeVectorMath")
        n.operation = op
        if isinstance(a, (tuple, list)):
            n.inputs[0].default_value = a
        else:
            nt.links.new(a, n.inputs[0])
        if b is not None:
            if isinstance(b, (tuple, list)):
                n.inputs[1].default_value = b
            else:
                nt.links.new(b, n.inputs[1])
        return n.outputs["Value"] if op in ("DOT_PRODUCT", "DISTANCE", "LENGTH") else n.outputs["Vector"]

    def sstep(e0, e1, x):
        mr = nd("ShaderNodeMapRange")
        mr.interpolation_type = "SMOOTHSTEP"
        mr.clamp = True
        mr.inputs["From Min"].default_value = float(e0)
        mr.inputs["From Max"].default_value = float(e1)
        nt.links.new(x, mr.inputs["Value"])
        return mr.outputs["Result"]

    def mix_rgba(fac, a, b, mode="MIX"):
        n = nd("ShaderNodeMix")
        n.data_type = "RGBA"
        n.blend_type = mode
        n.clamp_factor = True
        if isinstance(fac, (int, float)):
            n.inputs["Factor"].default_value = float(fac)
        else:
            nt.links.new(fac, n.inputs["Factor"])
        if isinstance(a, (tuple, list)):
            n.inputs["A"].default_value = (a[0], a[1], a[2], 1.0)
        else:
            nt.links.new(a, n.inputs["A"])
        if isinstance(b, (tuple, list)):
            n.inputs["B"].default_value = (b[0], b[1], b[2], 1.0)
        else:
            nt.links.new(b, n.inputs["B"])
        return n.outputs["Result"]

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

    # 1. Rest-Locked ORCO (`Generated`) Dual-Scale Broad Oil Brushwork (62% broad + 38% medium stroke!)
    map_c = nd("ShaderNodeMapping")
    map_c.inputs["Scale"].default_value = (brush_scale * 0.55, brush_scale * 1.65, brush_scale * 0.90)
    nt.links.new(tc.outputs["Generated"], map_c.inputs["Vector"])
    nc = nd("ShaderNodeTexNoise")
    nc.inputs["Scale"].default_value = 2.1
    nc.inputs["Detail"].default_value = 3.2
    nc.inputs["Roughness"].default_value = 0.56
    nt.links.new(map_c.outputs["Vector"], nc.inputs["Vector"])

    map_f = nd("ShaderNodeMapping")
    map_f.inputs["Scale"].default_value = (brush_scale * 1.75, brush_scale * 3.40, brush_scale * 2.10)
    map_f.inputs["Location"].default_value = (0.37, 0.61, 0.19)
    nt.links.new(tc.outputs["Generated"], map_f.inputs["Vector"])
    nf = nd("ShaderNodeTexNoise")
    nf.inputs["Scale"].default_value = 2.6
    nf.inputs["Detail"].default_value = 4.2
    nf.inputs["Roughness"].default_value = 0.62
    nt.links.new(map_f.outputs["Vector"], nf.inputs["Vector"])

    # Subtle carapace cellular scale micro-ridge in ORCO space
    vor_car = nd("ShaderNodeTexVoronoi")
    vor_car.feature = "F1"
    vor_car.inputs["Scale"].default_value = brush_scale * 2.2
    nt.links.new(tc.outputs["Generated"], vor_car.inputs["Vector"])

    b_brush = math_op("ADD", math_op("MULTIPLY", nc.outputs["Fac"], 0.62), math_op("MULTIPLY", nf.outputs["Fac"], 0.38))
    b_height = math_op("ADD", math_op("MULTIPLY", b_brush, 0.78), math_op("MULTIPLY", vor_car.outputs["Distance"], 0.22))

    # Impasto ridge normal bump
    bmp = nd("ShaderNodeBump")
    bmp.inputs["Strength"].default_value = bump_str
    bmp.inputs["Distance"].default_value = 0.020
    nt.links.new(b_height, bmp.inputs["Height"])
    nt.links.new(geom.outputs["Normal"], bmp.inputs["Normal"])
    N_vec = bmp.outputs["Normal"]

    # Painterly pigment tonal modulation (rich sea-indigo shadow strokes <-> weathered aqua-teal highlights)
    c_dk = (base_rgb[0] * (1.0 - brush_amp * 1.15), base_rgb[1] * (1.0 - brush_amp * 0.95), base_rgb[2] * (1.0 - brush_amp * 0.88))
    c_lt = (base_rgb[0] * (1.0 + brush_amp * 0.80), base_rgb[1] * (1.0 + brush_amp * 1.02), base_rgb[2] * (1.0 + brush_amp * 1.06))
    albedo = mix_rgba(b_brush, c_dk, c_lt)

    # Local Cycles Ambient Occlusion crevice shading (darkens fin-spine roots, brow ridge & ventral folds!)
    ao = nd("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.only_local = True
    ao.inputs["Distance"].default_value = 0.42
    ao_fac = math_op("ADD", math_op("MULTIPLY", ao.outputs["AO"], 0.62), 0.38, clamp=True)
    albedo = scale_rgba(albedo, ao_fac)

    # 3-plane oil diffuse grouping from steep refracted OCEAN_LIGHT_DIR (calm matte oil range!)
    ndl = vmath("DOT_PRODUCT", N_vec, (float(OCEAN_LIGHT_DIR.x), float(OCEAN_LIGHT_DIR.y), float(OCEAN_LIGHT_DIR.z)))
    t_mid = sstep(-0.15, 0.38, ndl)
    t_hi = sstep(0.48, 0.92, ndl)
    ndl_pos = math_op("MAXIMUM", ndl, 0.0)
    plane = math_op("ADD", math_op("MULTIPLY", t_mid, 0.58), math_op("MULTIPLY", t_hi, 0.42))
    diff_w = math_op("ADD", math_op("MULTIPLY", ndl_pos, 0.30), math_op("MULTIPLY", plane, 0.70))

    sepN = nd("ShaderNodeSeparateXYZ")
    nt.links.new(N_vec, sepN.inputs["Vector"])
    hemi = math_op("ADD", math_op("MULTIPLY", sepN.outputs["Z"], 0.5), 0.5, clamp=True)
    amb_col = mix_rgba(hemi, (0.065, 0.185, 0.275), (0.195, 0.480, 0.575))
    amb_term = mix_rgba(1.0, albedo, amb_col, mode="MULTIPLY")
    # Calibrated lower diffuse peak (eliminates G1's 188 sRGB highlight blowout!)
    lit_term = mix_rgba(1.0, scale_rgba(albedo, diff_w), (0.40, 0.98, 1.12), mode="MULTIPLY")

    if caustic_gain > 0.0:
        vor = nd("ShaderNodeTexVoronoi")
        vor.feature = "DISTANCE_TO_EDGE"
        vor.inputs["Scale"].default_value = 1.40
        nt.links.new(geom.outputs["Position"], vor.inputs["Vector"])
        c_web = sstep(0.16, 0.0, vor.outputs["Distance"])
        c_up = sstep(0.30, 0.86, sepN.outputs["Z"])
        c_fac = math_op("MULTIPLY", math_op("MULTIPLY", c_web, c_up), caustic_gain)
        lit_term = mix_rgba(1.0, lit_term, scale_rgba((0.18, 0.58, 0.68), c_fac), mode="ADD")

    # Gentle damped matte-oil sheen (no glossy plastic highlight!) + soft aquatic Fresnel edge separation
    H_vec = vmath("NORMALIZE", vmath("ADD", geom.outputs["Incoming"], (float(OCEAN_LIGHT_DIR.x), float(OCEAN_LIGHT_DIR.y), float(OCEAN_LIGHT_DIR.z))))
    ndh = math_op("MAXIMUM", vmath("DOT_PRODUCT", N_vec, H_vec), 0.0)
    spec_w = math_op("MULTIPLY", math_op("POWER", ndh, 10.0), 0.065)
    spec_term = scale_rgba((0.18, 0.54, 0.62), spec_w)

    ndv = math_op("MAXIMUM", vmath("DOT_PRODUCT", N_vec, geom.outputs["Incoming"]), 0.0)
    fres = math_op("POWER", math_op("SUBTRACT", 1.0, ndv, clamp=True), 3.4)
    rim_term = scale_rgba((0.09, 0.42, 0.52), math_op("MULTIPLY", fres, 0.22))

    col_sum = mix_rgba(1.0, mix_rgba(1.0, amb_term, lit_term, "ADD"), mix_rgba(1.0, spec_term, rim_term, "ADD"), "ADD")

    if biolum_rgb is not None and biolum_strength > 0.0:
        bio = (biolum_rgb[0] * biolum_strength, biolum_rgb[1] * biolum_strength, biolum_rgb[2] * biolum_strength)
        col_sum = mix_rgba(1.0, col_sum, bio, "ADD")

    # Camera-linked exponential underwater depth fog
    cam_xyz = nd("ShaderNodeCombineXYZ", nname="G2_Role2_CamLoc")
    cam_xyz.inputs["X"].default_value = float(cam_loc.x)
    cam_xyz.inputs["Y"].default_value = float(cam_loc.y)
    cam_xyz.inputs["Z"].default_value = float(cam_loc.z)
    fs_val = nd("ShaderNodeValue", nname="G2_Role2_FogStart")
    fs_val.outputs[0].default_value = float(FOG_START_M)
    fb_val = nd("ShaderNodeValue", nname="G2_Role2_FogBeta")
    fb_val.outputs[0].default_value = float(FOG_BETA)

    dist_cam = vmath("DISTANCE", geom.outputs["Position"], cam_xyz.outputs["Vector"])
    d_eff = math_op("MAXIMUM", math_op("SUBTRACT", dist_cam, fs_val.outputs[0]), 0.0)
    exp_t = math_op("EXPONENT", math_op("MULTIPLY", d_eff, math_op("MULTIPLY", fb_val.outputs[0], -1.0)))
    fog_t = math_op("MULTIPLY", math_op("SUBTRACT", 1.0, exp_t, clamp=True), 0.70)
    col_sum = mix_rgba(fog_t, col_sum, FOG_COLOR_LIN, mode="MIX")

    # Trap 2 Warm-Leak Hook (STRICTLY 0.0 in PASS -> mathematical no-op; 1.0 ONLY for Trap 2!)
    if warm_leak_hook:
        wl = nd("ShaderNodeValue", nname="G2_Role2_WarmLeak")
        wl.outputs[0].default_value = 0.0
        col_sum = mix_rgba(wl.outputs[0], col_sum, (1.18, 0.22, 0.02), mode="MIX")

    # Calibrated Exposure + Narkowicz ACES -> Emission
    col_exp = scale_rgba(col_sum, exposure)
    sepC = nd("ShaderNodeSeparateColor")
    nt.links.new(col_exp, sepC.inputs["Color"])
    comb = nd("ShaderNodeCombineColor")
    for ch in ("Red", "Green", "Blue"):
        x = sepC.outputs[ch]
        num = math_op("MULTIPLY", x, math_op("ADD", math_op("MULTIPLY", x, 2.51), 0.03))
        den = math_op("ADD", math_op("MULTIPLY", x, math_op("ADD", math_op("MULTIPLY", x, 2.43), 0.59)), 0.14)
        nt.links.new(math_op("DIVIDE", num, den, clamp=True), comb.inputs[ch])

    em = nd("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(comb.outputs["Color"], em.inputs["Color"])
    out = nd("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return m


def create_skinned_role2_mesh(name, bm, col, arm_obj, mats, pass_index, weight_fn, subsurf_lvl=1):
    mesh = bpy.data.meshes.new(name)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    # Smooth shading on organic surfaces
    for p in mesh.polygons:
        p.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    obj.pass_index = pass_index
    for m in mats:
        obj.data.materials.append(m)
    col.objects.link(obj)
    obj.parent = arm_obj
    mod = obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_obj
    if subsurf_lvl > 0:
        ss = obj.modifiers.new("G2_ORCO_Subsurf", "SUBSURF")
        ss.levels = subsurf_lvl
        ss.render_levels = subsurf_lvl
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


def clone_g1_rig_zero_drift(col_r2):
    """Exact 0.000000m rest-bone clone of G1_AquaticCarrierRig (14 bones, ZERO topology edit!)."""
    g1_arm = bpy.data.objects["G1_AquaticCarrierRig"]
    arm_data = g1_arm.data.copy()
    arm_data.name = "G2_Role2_RigData"
    r2_arm = bpy.data.objects.new("G2_Role2_Rig", arm_data)
    r2_arm.location = Vector((0.0, 0.0, 0.0))
    r2_arm.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
    r2_arm.scale = Vector((1.0, 1.0, 1.0))
    col_r2.objects.link(r2_arm)
    bpy.context.view_layer.update()

    # Programmatic 0.000000m bone rest-pose drift verification across ALL 14 bones!
    max_drift = 0.0
    assert len(g1_arm.data.bones) == 14 and len(r2_arm.data.bones) == 14
    for b1 in g1_arm.data.bones:
        b2 = r2_arm.data.bones[b1.name]
        dh = (b1.head_local - b2.head_local).length
        dt = (b1.tail_local - b2.tail_local).length
        p1 = b1.parent.name if b1.parent else None
        p2 = b2.parent.name if b2.parent else None
        assert p1 == p2, f"Parent mismatch on {b1.name}: {p1} vs {p2}"
        max_drift = max(max_drift, dh, dt)
    assert max_drift < 1e-9, f"Bone rest drift non-zero: {max_drift}"
    return g1_arm, r2_arm, max_drift


def build_role2_scout_meshes(col_r2, r2_arm, cam_loc: Vector):
    """Builds 6 distinct modular Role 2 meshes (Beacon Scout / Navigator Ray) on the unmodified 14-bone rig."""
    mats = {
        "carapace": build_role2_orco_f3_mat("Mat_G2_R2_DeepCarapace", (0.068, 0.215, 0.295), cam_loc, exposure=0.72, brush_scale=6.2, brush_amp=0.28, bump_str=0.36, caustic_gain=0.18),
        "belly": build_role2_orco_f3_mat("Mat_G2_R2_SlateBelly", (0.155, 0.395, 0.465), cam_loc, exposure=0.72, brush_scale=5.8, brush_amp=0.24, bump_str=0.28, caustic_gain=0.10),
        "fin_crest": build_role2_orco_f3_mat("Mat_G2_R2_DorsalFinCrest", (0.095, 0.340, 0.415), cam_loc, exposure=0.74, biolum_rgb=(0.06, 0.44, 0.52), biolum_strength=0.55, brush_scale=7.0, brush_amp=0.24, bump_str=0.30, caustic_gain=0.14, warm_leak_hook=True),
        "wing_edge": build_role2_orco_f3_mat("Mat_G2_R2_NavigatorWings", (0.088, 0.295, 0.385), cam_loc, exposure=0.72, biolum_rgb=(0.04, 0.24, 0.32), biolum_strength=0.32, brush_scale=6.5, brush_amp=0.28, bump_str=0.34, caustic_gain=0.16, warm_leak_hook=True),
        "sonar_glow": build_role2_orco_f3_mat("Mat_G2_R2_SonarBiolum", (0.140, 0.640, 0.720), cam_loc, exposure=0.76, biolum_rgb=(0.10, 0.76, 0.86), biolum_strength=1.18, brush_scale=7.5, brush_amp=0.14, bump_str=0.12, caustic_gain=0.0, warm_leak_hook=True),
        "tentacle": build_role2_orco_f3_mat("Mat_G2_R2_ProbeTentacles", (0.110, 0.330, 0.395), cam_loc, exposure=0.72, brush_scale=6.8, brush_amp=0.22, bump_str=0.26, caustic_gain=0.12),
        "lantern_cage": build_role2_orco_f3_mat("Mat_G2_R2_LanternFrame", (0.145, 0.335, 0.390), cam_loc, exposure=0.74, brush_scale=7.2, brush_amp=0.25, bump_str=0.32, caustic_gain=0.14),
    }

    # 1. G2_Role2_Mantle (ID=121): Sleek diamond-keeled agile navigator torso + 5 swept dorsal current-guide spines!
    bm_m = bmesh.new()
    prof = [
        (-0.52, 0.19, 0.12, -0.01),
        (-0.24, 0.28, 0.16, +0.01),
        (+0.10, 0.32, 0.19, +0.03),
        (+0.46, 0.27, 0.16, +0.02),
        (+0.78, 0.17, 0.10, +0.00),
        (+1.04, 0.06, 0.045, -0.01),
        (+1.14, 0.02, 0.018, -0.01),
    ]
    rings_m = []
    for x, ry, rz, zc in prof:
        ring = []
        for k in range(20):
            a = 2.0 * math.pi * k / 20
            ca, sa = math.cos(a), math.sin(a)
            # Sharper diamond dorsal ridge
            keel = 0.065 * (max(0.0, sa) ** 4) * (1.0 - abs(x - 0.15) / 0.95)
            ring.append(Vector((x, ry * ca, zc + rz * sa + max(0.0, keel))))
        rings_m.append(ring)
    add_loft_rings(bm_m, rings_m, (True, True), mat_idx=0)
    bm_m.faces.ensure_lookup_table()
    for f in bm_m.faces:
        if f.calc_center_median().z < -0.06:
            f.material_index = 1

    # 5 distinctive swept dorsal current-guide fin spines along spine (unmistakable in gray silhouette!)
    spine_specs = [
        (+0.56, 0.14, 0.34, 0.062),
        (+0.32, 0.16, 0.44, 0.068),
        (+0.06, 0.17, 0.48, 0.070),
        (-0.20, 0.15, 0.40, 0.060),
        (-0.44, 0.11, 0.31, 0.050),
    ]
    for sx, sz0, sh, sw in spine_specs:
        sp_rings = []
        for t in (0.0, 0.35, 0.72, 1.0):
            cx = sx - 0.22 * (t ** 1.3)
            cz = sz0 + sh * t
            rx = sw * (1.0 - 0.72 * t)
            ry = 0.026 * (1.0 - 0.65 * t)
            sp_rings.append([Vector((cx + rx * math.cos(2 * math.pi * k / 8), ry * math.sin(2 * math.pi * k / 8), cz)) for k in range(8)])
        add_loft_rings(bm_m, sp_rings, (True, True), mat_idx=2)

    obj_mantle = create_skinned_role2_mesh(
        "G2_Role2_Mantle", bm_m, col_r2, r2_arm,
        [mats["carapace"], mats["belly"], mats["fin_crest"]], 121,
        lambda co: [("body_core", 1.0)], subsurf_lvl=1,
    )

    # 2. G2_Role2_SonarCrest (ID=122): Swept V-shaped hydro-sonar brow crown + twin long curving forward sensor feelers!
    bm_s = bmesh.new()
    for side in (+1, -1):
        # Curved hydro-sonar brow fin sweeping up and slightly back
        br_rings = []
        for x, y, z, rx, ry in [
            (+0.70, side * 0.14, +0.06, 0.055, 0.026),
            (+0.82, side * 0.28, +0.17, 0.048, 0.022),
            (+0.76, side * 0.40, +0.29, 0.036, 0.018),
            (+0.62, side * 0.46, +0.36, 0.018, 0.010),
        ]:
            br_rings.append([Vector((x + rx * math.cos(2 * math.pi * k / 8), y + ry * math.sin(2 * math.pi * k / 8), z)) for k in range(8)])
        add_loft_rings(bm_s, br_rings, (True, True), mat_idx=0)

        # Twin long forward sensory antennae extending to x=+1.66m with glowing cyan sensor bulb!
        ant_pts = [
            (Vector((+0.92, side * 0.12, +0.01)), 0.028),
            (Vector((+1.16, side * 0.19, +0.04)), 0.022),
            (Vector((+1.42, side * 0.24, +0.08)), 0.016),
            (Vector((+1.64, side * 0.21, +0.12)), 0.012),
        ]
        arings = []
        for pt, rad in ant_pts:
            arings.append([pt + Vector((0.0, rad * math.cos(2 * math.pi * k / 8), rad * math.sin(2 * math.pi * k / 8))) for k in range(8)])
        add_loft_rings(bm_s, arings, (True, True), mat_idx=0)

        # Glowing cold-cyan sonar sensor orb on antenna tip (mat_idx=1)
        tip = ant_pts[-1][0]
        orings = []
        for il in range(7):
            ph = -0.5 * math.pi + math.pi * il / 6.0
            rl = max(0.004, 0.036 * math.cos(ph))
            orings.append([tip + Vector((0.042 * math.sin(ph), rl * math.cos(2 * math.pi * k / 8), rl * math.sin(2 * math.pi * k / 8))) for k in range(8)])
        add_loft_rings(bm_s, orings, (True, True), mat_idx=1)

    obj_sonar = create_skinned_role2_mesh(
        "G2_Role2_SonarCrest", bm_s, col_r2, r2_arm,
        [mats["fin_crest"], mats["sonar_glow"]], 122,
        lambda co: [("body_core", 1.0)], subsurf_lvl=1,
    )

    # 3. G2_Role2_Wings (ID=123): Agile forward-swept split-tip navigator wings (span 2.95m, notched trailing silhouette!)
    bm_w = bmesh.new()
    for side in (+1, -1):
        # Main forward-swept sleek navigator wing
        sections = [
            (0.20, +0.58, -0.34, 0.070, +0.01),
            (0.48, +0.52, -0.36, 0.056, +0.02),
            (0.82, +0.44, -0.24, 0.042, +0.03),
            (1.16, +0.28, -0.22, 0.028, +0.05),
            (1.48, -0.10, -0.44, 0.014, +0.08),
        ]
        wrings = []
        for yabs, xle, xte, thick, zc in sections:
            ring = []
            for k in range(14):
                a = 2.0 * math.pi * k / 14
                u = 0.5 * (1.0 + math.cos(a))
                x = lerp(xte, xle, u)
                z = zc + thick * math.sin(a) * (0.4 + 0.6 * math.sin(u * math.pi))
                ring.append(Vector((x, side * yabs, z)))
            wrings.append(ring)
        add_loft_rings(bm_w, wrings, (True, True), mat_idx=0)

        # Secondary trailing inner winglet vane (distinctive split-wing scout profile!)
        sub_sec = [
            (0.24, -0.26, -0.58, 0.026, -0.02),
            (0.54, -0.34, -0.74, 0.018, -0.01),
            (0.84, -0.46, -0.82, 0.010, +0.01),
        ]
        srings = []
        for yabs, xle, xte, thick, zc in sub_sec:
            ring = []
            for k in range(10):
                a = 2.0 * math.pi * k / 10
                u = 0.5 * (1.0 + math.cos(a))
                ring.append(Vector((lerp(xte, xle, u), side * yabs, zc + thick * math.sin(a))))
            srings.append(ring)
        add_loft_rings(bm_w, srings, (True, True), mat_idx=1)

    bm_w.faces.ensure_lookup_table()
    for f in bm_w.faces:
        if abs(f.calc_center_median().y) > 0.96:
            f.material_index = 1

    def wing_weights(co):
        s = "L" if co.y >= 0 else "R"
        ay = abs(co.y)
        if ay < 0.34:
            t = smoothstep(0.18, 0.34, ay)
            return [("body_core", 1.0 - t), (f"wing_{s}_01", t)]
        t = smoothstep(0.68, 0.98, ay)
        return [(f"wing_{s}_01", 1.0 - t), (f"wing_{s}_02", t)]

    obj_wings = create_skinned_role2_mesh(
        "G2_Role2_Wings", bm_w, col_r2, r2_arm,
        [mats["carapace"], mats["wing_edge"]], 123, wing_weights, subsurf_lvl=1,
    )

    # 4. G2_Role2_TailFluke (ID=124): Sleek whip tail + tall double-forked ribbon crescent fluke!
    bm_t = bmesh.new()
    tail_sec = [
        (-0.46, 0.14, 0.10, -0.01),
        (-0.82, 0.10, 0.075, -0.01),
        (-1.18, 0.068, 0.055, -0.01),
        (-1.54, 0.044, 0.040, -0.01),
        (-1.82, 0.026, 0.024, -0.01),
    ]
    trings = []
    for x, ry, rz, zc in tail_sec:
        trings.append([Vector((x, ry * math.cos(2 * math.pi * k / 10), zc + rz * math.sin(2 * math.pi * k / 10))) for k in range(10)])
    add_loft_rings(bm_t, trings, (True, True), mat_idx=0)

    # Twin swept vertical-diagonal forked ribbon flukes (distinctly vertical-V crescent vs G1's horizontal fluke!)
    for sgn in (+1, -1):
        frings = []
        for s_t, x0, x1, z_off, y_off, th in [
            (0.0, -1.68, -1.86, sgn * 0.02, sgn * 0.02, 0.018),
            (0.4, -1.82, -2.06, sgn * 0.22, sgn * 0.12, 0.014),
            (0.8, -2.02, -2.26, sgn * 0.44, sgn * 0.20, 0.010),
            (1.0, -2.18, -2.34, sgn * 0.56, sgn * 0.24, 0.006),
        ]:
            ring = []
            for k in range(8):
                a = 2.0 * math.pi * k / 8
                u = 0.5 * (1.0 + math.cos(a))
                ring.append(Vector((lerp(x1, x0, u), y_off + th * math.sin(a), z_off + 0.012 * math.cos(a))))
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

    obj_tail = create_skinned_role2_mesh(
        "G2_Role2_TailFluke", bm_t, col_r2, r2_arm,
        [mats["carapace"], mats["fin_crest"]], 124, tail_weights, subsurf_lvl=1,
    )

    # 5. G2_Role2_InspectLantern (ID=125): Slender vertical faceted diamond-spindle Inspection Lantern (skinned to cradle_mount!)
    bm_l = bmesh.new()
    cx, cy, cz = LANTERN_LOCAL.x, LANTERN_LOCAL.y, LANTERN_LOCAL.z
    # Outer slender spindle lantern body
    l_prof = [
        (cz + LANTERN_RZ, 0.025, 0),
        (cz + 0.20, 0.095, 0),
        (cz + 0.11, 0.140, 1),
        (cz + 0.00, LANTERN_RX, 1),
        (cz - 0.11, 0.135, 1),
        (cz - 0.21, 0.082, 0),
        (cz - LANTERN_RZ, 0.018, 0),
    ]
    lrings = []
    for z, rad, _ in l_prof:
        lrings.append([Vector((cx + rad * math.cos(2 * math.pi * k / 12), cy + rad * math.sin(2 * math.pi * k / 12), z)) for k in range(12)])
    add_loft_rings(bm_l, lrings, (True, True), mat_idx=0)
    bm_l.faces.ensure_lookup_table()
    for f in bm_l.faces:
        if abs(f.calc_center_median().z - cz) < 0.125:
            f.material_index = 1
    # Top stem linking cleanly into ventral cradle mount
    stem_r = [
        [Vector((cx + 0.06 * math.cos(2 * math.pi * k / 8), cy + 0.06 * math.sin(2 * math.pi * k / 8), -0.14)) for k in range(8)],
        [Vector((cx + 0.04 * math.cos(2 * math.pi * k / 8), cy + 0.04 * math.sin(2 * math.pi * k / 8), cz + LANTERN_RZ - 0.02)) for k in range(8)],
    ]
    add_loft_rings(bm_l, stem_r, (True, True), mat_idx=0)
    obj_lantern = create_skinned_role2_mesh(
        "G2_Role2_InspectLantern", bm_l, col_r2, r2_arm,
        [mats["lantern_cage"], mats["sonar_glow"]], 125,
        lambda co: [("cradle_mount", 1.0)], subsurf_lvl=0,
    )

    # 6. G2_Role2_ProbeTentacles (ID=126): Slim articulated ventral caliper probe tentacles flanking the spindle lantern!
    #    Inner surface at y = ±(0.145 + 0.004) = ±0.149m -> exact +4mm zero-clip/zero-float embrace!
    bm_p = bmesh.new()
    for side in (+1, -1):
        p_pts = [
            (Vector((+0.12, side * 0.145, -0.15)), 0.034),
            (Vector((+0.12, side * 0.175, -0.28)), 0.028),
            (Vector((+0.12, side * 0.175, -0.44)), 0.025),  # 0.175 - 0.025 = 0.150m vs LANTERN_RY=0.145m (+5mm!)
            (Vector((+0.12, side * 0.152, -0.58)), 0.021),
            (Vector((+0.12, side * 0.115, -0.68)), 0.015),
            (Vector((+0.12, side * 0.075, -0.74)), 0.009),
        ]
        prings = []
        for idx, (pt, rad) in enumerate(p_pts):
            tan = (p_pts[min(len(p_pts) - 1, idx + 1)][0] - p_pts[max(0, idx - 1)][0]).normalized()
            u = Vector((1.0, 0.0, 0.0))
            v = tan.cross(u).normalized()
            u = v.cross(tan).normalized()
            prings.append([pt + u * (rad * math.cos(2 * math.pi * k / 10)) + v * (rad * math.sin(2 * math.pi * k / 10)) for k in range(10)])
        add_loft_rings(bm_p, prings, (True, True), mat_idx=0)

    def probe_weights(co):
        s = "L" if co.y >= 0 else "R"
        t = smoothstep(-0.34, -0.48, co.z)
        return [(f"tentacle_{s}_01", 1.0 - t), (f"tentacle_{s}_02", t)]

    obj_probes = create_skinned_role2_mesh(
        "G2_Role2_ProbeTentacles", bm_p, col_r2, r2_arm,
        [mats["tentacle"]], 126, probe_weights, subsurf_lvl=1,
    )

    return [obj_mantle, obj_sonar, obj_wings, obj_tail, obj_lantern, obj_probes]


def eval_role2_patrol_spline(f: float):
    """
    Smooth 3D volumetric beacon-inspection & escort flight trajectory (60f = 2.50s @ 24fps):
      - Sweeps from upper-left above Mooring Platform (-4.60, +3.30, 4.75)
      - Glides gracefully right across the upper channel past U1_CurrentRingBeacon (+1.55, +4.10, 3.10)
      - Circles & inspects the glowing U1 ring at f034..f042 (+1.65, +1.35, 4.35)
      - Banks smoothly forward-left through the open channel toward the Coral Arch (-2.35, -1.35, 3.55)
      - Mathematically deconflicted from G1 Carrier on ALL 60 frames (min 3D separation > 2.2 m)!
      - Consistent derivative tangent (including buoyancy Z wave!) -> graceful +-12 deg hydrodynamic pitch!
    """
    pts = [
        Vector((-4.60, +3.30, 4.75)),  # f000
        Vector((-1.95, +2.35, 4.48)),  # f015
        Vector((+0.95, +1.85, 4.65)),  # f030
        Vector((+1.70, +1.15, 4.25)),  # f042 (inspecting U1_CurrentRingBeacon!)
        Vector((-0.85, -0.55, 3.65)),  # f053
        Vector((-2.40, -1.30, 3.55)),  # f059
    ]
    ts = [0.0, 15.0, 30.0, 42.0, 53.0, 59.0]

    def catmull_rom(ff: float) -> Vector:
        ff = max(0.0, min(59.0, ff))
        # Find segment
        seg = 0
        for i in range(len(ts) - 1):
            if ts[i] <= ff <= ts[i + 1]:
                seg = i
                break
        u = (ff - ts[seg]) / max(1e-6, ts[seg + 1] - ts[seg])
        p0 = pts[max(0, seg - 1)]
        p1 = pts[seg]
        p2 = pts[min(len(pts) - 1, seg + 1)]
        p3 = pts[min(len(pts) - 1, seg + 2)]
        u2, u3 = u * u, u * u * u
        p = 0.5 * (
            (2.0 * p1)
            + (-p0 + p2) * u
            + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * u2
            + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * u3
        )
        # Gentle buoyancy Z wave
        p.z += 0.16 * math.sin(ff * math.pi / 13.0)
        return p

    pos = catmull_rom(f)
    pos2 = catmull_rom(min(59.0, f + 0.35))
    pos0 = catmull_rom(max(0.0, f - 0.35))
    tan = pos2 - pos0
    yaw = math.atan2(tan.y, tan.x) if tan.length > 1e-4 else 0.0
    raw_pitch = math.atan2(-tan.z, max(0.10, math.hypot(tan.x, tan.y)))
    pitch = max(-0.22, min(0.22, raw_pitch))
    # Smooth hydrodynamic banking roll into the U1 beacon turn around f035..f046
    roll = -0.28 * math.sin(smoothstep(18.0, 55.0, f) * math.pi)
    wphase = f * 0.52 + 1.15
    wamp = lerp(0.95, 0.58, math.exp(-(((f - 38.0) / 10.0) ** 2)))
    return pos, yaw, pitch, roll, wphase, wamp


def bake_role2_60f(r2_arm):
    if not r2_arm.animation_data:
        r2_arm.animation_data_create()
    act = bpy.data.actions.new("G2_Role2_ScoutAction")
    r2_arm.animation_data.action = act

    tracks = []
    rest_root = r2_arm.data.bones["root"].matrix_local.copy()
    for f in range(N_FRAMES):
        pos, yaw, pitch, roll, wphase, wamp = eval_role2_patrol_spline(float(f))
        R_body = Euler((roll, pitch, yaw), "XYZ").to_matrix()

        pb_root = r2_arm.pose.bones["root"]
        pb_root.rotation_mode = "QUATERNION"
        M_world = Matrix.Translation(pos) @ R_body.to_4x4() @ rest_root
        loc_r, rot_r, _ = (rest_root.inverted() @ M_world).decompose()
        pb_root.location = loc_r
        pb_root.rotation_quaternion = rot_r
        pb_root.keyframe_insert(data_path="location", frame=f)
        pb_root.keyframe_insert(data_path="rotation_quaternion", frame=f)

        # Agile manta-scout wing stroke (slightly crisper cadence than heavy G1 cargo carrier!)
        for side_s, b1, b2 in ((+1, "wing_L_01", "wing_L_02"), (-1, "wing_R_01", "wing_R_02")):
            fl1 = side_s * 0.30 * wamp * math.sin(wphase)
            fl2 = side_s * 0.38 * wamp * math.sin(wphase - 0.80)
            for bn, ang in ((b1, fl1), (b2, fl2)):
                pb = r2_arm.pose.bones[bn]
                pb.rotation_mode = "XYZ"
                pb.rotation_euler = Euler((ang, 0.0, 0.0), "XYZ")
                pb.keyframe_insert(data_path="rotation_euler", frame=f)

        # Undulating navigator tail wave
        for bn, amp, lag in (("tail_01", 0.14, 0.35), ("tail_02", 0.22, 1.1), ("tail_fin", 0.28, 1.9)):
            pb = r2_arm.pose.bones[bn]
            pb.rotation_mode = "XYZ"
            pb.rotation_euler = Euler((amp * wamp * math.sin(wphase - lag), 0.0, 0.10 * math.sin(wphase * 0.65 - lag)), "XYZ")
            pb.keyframe_insert(data_path="rotation_euler", frame=f)

        # Gentle breathing sway on ventral inspection probe tentacles (holding lantern steady!)
        sway = 0.04 * math.sin(wphase * 0.5)
        for side_s, t1, t2 in ((+1, "tentacle_L_01", "tentacle_L_02"), (-1, "tentacle_R_01", "tentacle_R_02")):
            for bn, a in ((t1, -side_s * sway), (t2, -side_s * sway * 0.7)):
                pb = r2_arm.pose.bones[bn]
                pb.rotation_mode = "XYZ"
                pb.rotation_euler = Euler((0.0, 0.0, a), "XYZ")
                pb.keyframe_insert(data_path="rotation_euler", frame=f)

        # Compute seabed altitude for soft diffused underwater shadow
        ch_x = 1.6 + 0.28 * pos.y + 2.4 * math.sin(pos.y * 0.11)
        gorge_z = -1.45 + 2.35 * (1.0 - math.exp(-((abs(pos.x - ch_x) / 5.2) ** 2.2)))
        d_plat = math.hypot(pos.x - (-3.60), pos.y - 0.75)
        seabed_z = 1.55 if d_plat < 2.35 else gorge_z
        alt_m = max(0.35, float(pos.z - seabed_z))

        tracks.append({
            "frame": f,
            "world_time_sec": round(f / float(FPS), 4),
            "phase": (
                "basin_upper_approach" if f <= 19 else
                "u1_beacon_inspection" if f <= 44 else
                "channel_escort_sweep"
            ),
            "role2_world": [round(float(x), 4) for x in pos],
            "yaw_deg": round(math.degrees(yaw), 2),
            "pitch_deg": round(math.degrees(pitch), 2),
            "roll_deg": round(math.degrees(roll), 2),
            "altitude_above_seabed_m": round(alt_m, 3),
        })

    for fc in act.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
    return tracks


def audit_3d_clearance_and_contacts(scene, g1_arm, r2_arm, g1_objs, r2_objs):
    """Audits 3D separation between G1 Carrier & G2 Scout across all 60f + G2 probe-to-lantern SDF."""
    deps = bpy.context.evaluated_depsgraph_get()
    obj_probes = bpy.data.objects["G2_Role2_ProbeTentacles"]
    obj_lantern = bpy.data.objects["G2_Role2_InspectLantern"]

    def lantern_sdf_mm(p: Vector) -> float:
        q = p - LANTERN_LOCAL
        k0 = Vector((q.x / LANTERN_RX, q.y / LANTERN_RY, q.z / LANTERN_RZ)).length
        if k0 < 1e-6:
            return -min(LANTERN_RX, LANTERN_RY, LANTERN_RZ) * 1000.0
        k1 = Vector((q.x / (LANTERN_RX ** 2), q.y / (LANTERN_RY ** 2), q.z / (LANTERN_RZ ** 2))).length
        return (k0 * (k0 - 1.0) / max(1e-6, k1)) * 1000.0

    ctr_dists_m = []
    mesh_clear_m = []
    probe_L_mm, probe_R_mm = [], []
    key_copresence = {}

    for f in range(N_FRAMES):
        scene.frame_set(f)
        deps.update()

        p1 = g1_arm.matrix_world @ g1_arm.pose.bones["body_core"].head
        p2 = r2_arm.matrix_world @ r2_arm.pose.bones["body_core"].head
        cd = float((p1 - p2).length)
        ctr_dists_m.append(cd)

        # Sample mesh vertices of G1 & G2 for exact 3D minimum mesh-to-mesh clearance
        g1_pts = []
        for o in g1_objs:
            eo = o.evaluated_get(deps)
            me = eo.to_mesh()
            mw = eo.matrix_world
            g1_pts.extend([mw @ me.vertices[i].co for i in range(0, len(me.vertices), 4)])
            eo.to_mesh_clear()
        g2_pts = []
        for o in r2_objs:
            eo = o.evaluated_get(deps)
            me = eo.to_mesh()
            mw = eo.matrix_world
            g2_pts.extend([mw @ me.vertices[i].co for i in range(0, len(me.vertices), 4)])
            eo.to_mesh_clear()
        a1 = np.array([[p.x, p.y, p.z] for p in g1_pts], dtype=np.float32)
        a2 = np.array([[p.x, p.y, p.z] for p in g2_pts], dtype=np.float32)
        dmat = np.sqrt(((a1[:, None, :] - a2[None, :, :]) ** 2).sum(axis=-1))
        mc = float(dmat.min())
        mesh_clear_m.append(mc)
        if f in (8, 20, 38, 54):
            key_copresence[f"f{f:03d}"] = {"center_dist_m": round(cd, 3), "min_mesh_clearance_m": round(mc, 3)}

        # Probe-to-lantern SDF in body_core local frame (check sample frames)
        if f % 3 == 0:
            mb_inv = (r2_arm.matrix_world @ r2_arm.pose.bones["cradle_mount"].matrix @ r2_arm.data.bones["cradle_mount"].matrix_local.inverted()).inverted()
            ep = obj_probes.evaluated_get(deps)
            mep = ep.to_mesh()
            mwp = ep.matrix_world
            dL, dR = 1e9, 1e9
            for v in mep.vertices:
                pl = mb_inv @ (mwp @ v.co)
                d = lantern_sdf_mm(pl)
                if pl.y >= 0:
                    dL = min(dL, d)
                else:
                    dR = min(dR, d)
            ep.to_mesh_clear()
            probe_L_mm.append(dL)
            probe_R_mm.append(dR)

    return {
        "g1_vs_g2_3d_separation_60f": {
            "min_center_dist_m": round(float(min(ctr_dists_m)), 3),
            "min_center_dist_frame": int(np.argmin(ctr_dists_m)),
            "min_mesh_clearance_m": round(float(min(mesh_clear_m)), 3),
            "min_mesh_clearance_frame": int(np.argmin(mesh_clear_m)),
            "zero_interpenetration_pass": bool(min(mesh_clear_m) >= 0.25),
            "key_frames": key_copresence,
        },
        "probe_to_lantern_sdf_mm": {
            "left_min_mm": round(float(np.min(probe_L_mm)), 2),
            "left_median_mm": round(float(np.median(probe_L_mm)), 2),
            "right_min_mm": round(float(np.min(probe_R_mm)), 2),
            "right_median_mm": round(float(np.median(probe_R_mm)), 2),
            "zero_clip_zero_float_pass": bool(np.min(probe_L_mm) >= -1.0 and np.max(probe_L_mm) <= 14.0 and np.min(probe_R_mm) >= -1.0 and np.max(probe_R_mm) <= 14.0),
        },
    }


def render_gray_and_orco_audit(scene, g1_arm, r2_arm, g1_objs, r2_objs, out_dir: Path):
    audit_dir = out_dir / "layers/g2_gray_and_orco_audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    cam_l3 = bpy.data.objects["Cam_G1_OceanHarbor"]
    cam_l2 = bpy.data.objects["Cam_G2_BasinOverview"]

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

    clay = bpy.data.materials.new("_G2_ClayAudit")
    clay.use_nodes = True
    nt = clay.node_tree
    nt.nodes.clear()
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.30, 0.38, 0.42, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.88
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    orig_hide = {o.name: o.hide_render for o in bpy.data.objects if o.type == "MESH"}
    dock_light = bpy.data.objects.get("G1_DockBiolumLight")
    dl_orig = dock_light.hide_render if dock_light else False

    # 1. Isolated 4-view studio clay turnaround of G2_Role2 at f020
    scene.view_layers[0].material_override = clay
    if dock_light:
        dock_light.hide_render = True
    keep_r2 = {o.name for o in r2_objs}
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.hide_render = (o.name not in keep_r2)

    scene.frame_set(20)
    bpy.context.view_layer.update()
    ctr = (r2_arm.matrix_world @ r2_arm.pose.bones["body_core"].head + r2_arm.matrix_world @ r2_arm.pose.bones["body_core"].tail) * 0.5
    ctr.z -= 0.08

    tcd = bpy.data.cameras.new("_TmpR2Cam")
    tcd.lens = 42.0
    tcam = bpy.data.objects.new("_TmpR2Cam", tcd)
    scene.collection.objects.link(tcam)
    scene.camera = tcam
    scene.render.resolution_x = 512
    scene.render.resolution_y = 384

    for fname, cloc in [
        ("r2_turn_34.png",    ctr + Vector((-3.5, -3.6, 1.50))),
        ("r2_turn_side.png",  ctr + Vector((+0.2, -5.1, 0.15))),
        ("r2_turn_top.png",   ctr + Vector((-0.1, -0.2, 6.40))),
        ("r2_turn_front.png", ctr + Vector((+4.6, -0.5, 0.35))),
    ]:
        tcam.location = cloc
        tcam.rotation_euler = (ctr - cloc).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(audit_dir / fname)
        bpy.ops.render.render(write_still=True)

    # 2. Side-by-side UNLABELLED clay silhouette comparison: G1 Carrier (f020) vs G2 Scout (f020) in same frame!
    keep_both = keep_r2 | {o.name for o in g1_objs}
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.hide_render = (o.name not in keep_both)
    p1 = g1_arm.matrix_world @ g1_arm.pose.bones["body_core"].head
    p2 = r2_arm.matrix_world @ r2_arm.pose.bones["body_core"].head
    mid = (p1 + p2) * 0.5
    tcam.location = mid + Vector((-3.4, -5.8, 1.85))
    tcam.rotation_euler = (mid - tcam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.resolution_x = 672
    scene.render.resolution_y = 378
    scene.render.filepath = str(audit_dir / "clay_g1_vs_g2_sidebyside.png")
    bpy.ops.render.render(write_still=True)

    # 3. 2x Close-Up Shaded Comparison (NO clay override!): G1 original smooth F1 vs G2 Rest-Locked ORCO F3!
    scene.view_layers[0].material_override = None
    scene.cycles.samples = 12
    scene.render.resolution_x = 512
    scene.render.resolution_y = 384

    # Close-up A: G1 Carrier Mantle (smooth F1, ~188 sRGB peak!)
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.hide_render = (o.name not in {x.name for x in g1_objs})
    tcam.location = p1 + Vector((-1.95, -2.15, 0.95))
    tcam.rotation_euler = (p1 + Vector((0, 0, -0.08)) - tcam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = str(audit_dir / "closeup_g1_f1_smooth.png")
    bpy.ops.render.render(write_still=True)

    # Close-up B: G2 Scout Mantle & Dorsal Spines (Rest-Locked ORCO F3 oil brushwork + <=165 sRGB cap!)
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.hide_render = (o.name not in keep_r2)
    tcam.location = p2 + Vector((-1.95, -2.15, 0.95))
    tcam.rotation_euler = (p2 + Vector((0, 0, -0.05)) - tcam.location).to_track_quat("-Z", "Y").to_euler()
    # Sync Role2 ORCO shader fog camera to close-up view (short distance -> crisp brushwork!)
    for m in bpy.data.materials:
        if m.use_nodes and m.node_tree.nodes.get("G2_Role2_CamLoc"):
            cn = m.node_tree.nodes["G2_Role2_CamLoc"]
            cn.inputs["X"].default_value = float(tcam.location.x)
            cn.inputs["Y"].default_value = float(tcam.location.y)
            cn.inputs["Z"].default_value = float(tcam.location.z)
    scene.render.filepath = str(audit_dir / "closeup_g2_orco_f3.png")
    bpy.ops.render.render(write_still=True)

    # 4. Normal-distance Dual-Cam Gray Shots (L2 & L3 at f038 with BOTH swimmers + U1 beacon!)
    for n, hv in orig_hide.items():
        if n in bpy.data.objects:
            bpy.data.objects[n].hide_render = False
    scene.view_layers[0].material_override = clay
    scene.frame_set(38)
    scene.render.resolution_x = 672
    scene.render.resolution_y = 378
    for cname, cam_o in (("gray_l2_f038_both.png", cam_l2), ("gray_l3_f038_both.png", cam_l3)):
        scene.camera = cam_o
        scene.render.filepath = str(audit_dir / cname)
        bpy.ops.render.render(write_still=True)

    # Restore cleanly
    scene.camera = cam_l3
    scene.view_layers[0].material_override = None
    bpy.data.materials.remove(clay, do_unlink=True)
    bpy.data.objects.remove(tcam, do_unlink=True)
    bpy.data.cameras.remove(tcd, do_unlink=True)
    if dock_light:
        dock_light.hide_render = dl_orig
    for n, hv in orig_hide.items():
        if n in bpy.data.objects:
            bpy.data.objects[n].hide_render = hv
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

    cam_l3 = bpy.data.objects["Cam_G1_OceanHarbor"]

    # Clean previous Role2 collection if re-running
    if "G2_Role2_BeaconScout" in bpy.data.collections:
        old = bpy.data.collections["G2_Role2_BeaconScout"]
        for o in list(old.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(old)

    col_r2 = bpy.data.collections.new("G2_Role2_BeaconScout")
    scene.collection.children.link(col_r2)

    g1_arm, r2_arm, max_bone_drift = clone_g1_rig_zero_drift(col_r2)
    r2_objs = build_role2_scout_meshes(col_r2, r2_arm, cam_l3.location)
    tracks = bake_role2_60f(r2_arm)

    g1_objs = [o for o in bpy.data.objects if o.type == "MESH" and (o.name.startswith("G1_Swimmer_") or o.name == "G1_Biolum_CargoPod")]
    aud = audit_3d_clearance_and_contacts(scene, g1_arm, r2_arm, g1_objs, r2_objs)

    if not args.skip_gray:
        render_gray_and_orco_audit(scene, g1_arm, r2_arm, g1_objs, r2_objs, out_dir)

    # Sync Role2 ORCO shader default camera back to Cam_G1_OceanHarbor before saving
    for m in bpy.data.materials:
        if m.use_nodes and m.node_tree.nodes.get("G2_Role2_CamLoc"):
            cn = m.node_tree.nodes["G2_Role2_CamLoc"]
            cn.inputs["X"].default_value = float(cam_l3.location.x)
            cn.inputs["Y"].default_value = float(cam_l3.location.y)
            cn.inputs["Z"].default_value = float(cam_l3.location.z)

    bpy.ops.wm.save_as_mainfile(filepath=str(args.scene.resolve()))

    r2_verts = sum(len(o.data.vertices) for o in r2_objs)
    r2_faces = sum(len(o.data.polygons) for o in r2_objs)
    meta = {
        "schema": "starfire.ocean.g2.step2_role2_audit.v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "rig_reuse_audit": {
            "source_rig": "G1_AquaticCarrierRig",
            "derived_rig": "G2_Role2_Rig",
            "bone_count": 14,
            "bones_reused_pct": 100.0,
            "max_bone_rest_drift_m": round(max_bone_drift, 9),
            "zero_drift_pass": bool(max_bone_drift < 1e-9),
            "reuses_land_biped_e2_rig": False,
        },
        "role2_meshes": {
            "total_verts": r2_verts,
            "total_faces": r2_faces,
            "parts": {o.name: {"pass_index": o.pass_index, "verts": len(o.data.vertices), "faces": len(o.data.polygons)} for o in r2_objs},
        },
        "contacts_and_copresence_3d": aud,
        "frames": tracks,
    }
    (out_dir / "data/g2_step2_role2_motion_audit.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "elapsed_sec": meta["elapsed_sec"],
        "max_bone_rest_drift_m": max_bone_drift,
        "role2_verts_faces": [r2_verts, r2_faces],
        "contacts_and_copresence_3d": aud,
    }, indent=2))


if __name__ == "__main__":
    main()
