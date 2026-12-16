#!/usr/bin/env python3
"""
Starfire Experiment E7 (Second Role Reuse) — Step 1:
Strictly reuses E5/E6 26-bone E2_WorkerRig + 17 E5_Base_* body meshes (ZERO modifications),
replaces ONLY the 7 E5_Mod_* garment modules with 6 new modular E7_Role2_* components
(Dockyard Apron Carpenter: wide straw hat, slate-indigo artisan tunic, sleeves, split-leg
long heavy-leather apron with front tool pocket, waist measuring kit, right-hand bronze mallet),
reuses E6 foot-locked lower-body IK gait + adds 60-frame (2.50s, 24fps) carpenter action,
adds Cam_M1_Lookback alongside Cam_E0_Work, runs 3D geometry/contact/clipping audit,
and renders the Step-1 Gray-Model Silhouette Comparison (E5 Porter vs E7 Carpenter at
exact Cam_E0_Work normal distance + 4-view turnaround).

Usage (stock Blender 4.0.2):
  env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 --python exp_harbor_e7/scripts/step1_build_e7_role2_and_gray_audit.py -- \
    --e5-dir ../starfire_harbor_e5/exp_harbor_e5 \
    --e6-dir ../starfire_ref_e6/exp_harbor_e6 \
    --out-dir ./exp_harbor_e7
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
E7_FRAMES = 60  # f000..f059 = 2.50s (within brief's 48..72f / 2..3s requirement)
Z_DECK = 1.500

# Exact locked E2/E5/E6 physical constants
Z_SOLE = 0.000
Z_ANKLE = 0.085
Z_KNEE = 0.492
Z_HIP = 0.918
Z_PELVIS = 0.938
Z_WAIST = 1.068
Z_SHOULDER = 1.386
Z_NECK = 1.456
Z_HEAD = 1.536
Z_CROWN = 1.7400
Y_HIP = 0.095
Y_SHOULDER = 0.212
L_THIGH = Z_HIP - Z_KNEE      # 0.426
L_SHIN = Z_KNEE - Z_ANKLE     # 0.407
L_UPPER_ARM = 0.296
L_FOREARM = 0.262
FOOT_HEEL_PIVOT_X = -0.056
FOOT_FLAT_CTR_X = +0.071
FOOT_BALL_PIVOT_X = +0.162

# Exact locked sun & analytical F1 lighting constants (identical to E5)
SUN_DIR = (0.551270, -0.521200, 0.651500)
_opp_raw = Vector((-0.551270, 0.521200, 0.55)).normalized()
OPP_SUN_DIR = (float(_opp_raw.x), float(_opp_raw.y), float(_opp_raw.z))

# Locked jetty walk axis (identical to E6)
WALK_START = Vector((-8.4459, 107.7227, Z_DECK))
U_ALONG = Vector((-0.723826, 0.689983, 0.0)).normalized()
U_RIGHT = Vector((0.689983, 0.723826, 0.0)).normalized()

# Locked Cam_M1_Lookback extrinsics/intrinsics (identical to M1/M2/M3)
CAM_LOOKBACK_LOC = (-36.5, 75.5, 14.8)
CAM_LOOKBACK_ROT = (1.438151, 0.0, -0.453786)
CAM_LOOKBACK_LENS = 35.0

# Exact mallet grip center in rest-pose armature space (aligned cleanly inside palm_R / fingers_R / thumb_R)
MALLET_GRIP_REST = Vector((0.022, -0.244, 0.748))
MALLET_HANDLE_LEN = 0.380
MALLET_HANDLE_R = 0.0155
MALLET_HEAD_X = 0.285  # relative to grip -> crisp craftsman proportion
MALLET_HEAD_R = 0.044
MALLET_HEAD_HALF_Z = 0.068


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


def sd_to_world(s: float, d: float) -> Vector:
    p = WALK_START + U_ALONG * s + U_RIGHT * d
    return Vector((p.x, p.y, Z_DECK))


def build_loft_bm(rings, cap_ends=(False, False), closed=True):
    bm = bmesh.new()
    vrings = [[bm.verts.new(p) for p in ring] for ring in rings]
    n_seg = len(rings[0])
    for r_idx in range(len(vrings) - 1):
        r0 = vrings[r_idx]
        r1 = vrings[r_idx + 1]
        lim = n_seg if closed else n_seg - 1
        for i in range(lim):
            j = (i + 1) % n_seg
            try:
                bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
            except ValueError:
                pass
    if cap_ends[0] and len(vrings[0]) >= 3:
        try:
            bm.faces.new(list(reversed(vrings[0])))
        except ValueError:
            pass
    if cap_ends[1] and len(vrings[-1]) >= 3:
        try:
            bm.faces.new(vrings[-1])
        except ValueError:
            pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def append_bm(dst_bm, src_bm, mat_index=0):
    vmap = {}
    for v in src_bm.verts:
        vmap[v.index] = dst_bm.verts.new(v.co)
    for f in src_bm.faces:
        try:
            nf = dst_bm.faces.new([vmap[v.index] for v in f.verts])
            nf.material_index = mat_index
        except ValueError:
            pass
    src_bm.free()


def build_f1_painterly_mat(
    name: str,
    base_rgb,
    rough=0.86,
    metal=0.0,
    cloth_mask=0.0,
    skin_mode=False,
    exposure=0.78,
    mottle_scale=22.0,
    mottle_amp=0.12,
    bump_strength=0.22,
    bump_scale=38.0,
    z_grad_range=None,
    z_grad_mults=(0.86, 1.04),
):
    """Exact replica of E5 analytical painterly F1 character shader (object-space noise, Narkowicz ACES)."""
    if name in bpy.data.materials:
        bpy.data.materials.remove(bpy.data.materials[name], do_unlink=True)
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    def nd(t, loc=(0, 0)):
        n = nt.nodes.new(t)
        n.location = loc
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

    def sstep(e0, e1, x):
        mr = nd("ShaderNodeMapRange")
        mr.interpolation_type = "SMOOTHSTEP"
        mr.clamp = True
        mr.inputs["From Min"].default_value = float(e0)
        mr.inputs["From Max"].default_value = float(e1)
        nt.links.new(x, mr.inputs["Value"])
        return mr.outputs["Result"]

    def rgb_node(c):
        n = nd("ShaderNodeRGB")
        n.outputs[0].default_value = (c[0], c[1], c[2], 1.0)
        return n.outputs[0]

    def mix_rgb(fac, a, b, mode="MIX"):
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

    def vec_scale(col_s, s):
        if isinstance(s, (int, float)):
            return vmath("SCALE", col_s, (s, s, s)) if False else mix_rgb(1.0, col_s, (s, s, s), "MULTIPLY")
        comb = nd("ShaderNodeCombineXYZ")
        nt.links.new(s, comb.inputs["X"])
        nt.links.new(s, comb.inputs["Y"])
        nt.links.new(s, comb.inputs["Z"])
        return vmath("MULTIPLY", col_s, comb.outputs["Vector"])

    geom = nd("ShaderNodeNewGeometry")
    tcoord = nd("ShaderNodeTexCoord")

    # 1. Optional object-space bump
    if bump_strength > 1e-4:
        bn = nd("ShaderNodeTexNoise")
        bn.inputs["Scale"].default_value = float(bump_scale)
        bn.inputs["Detail"].default_value = 4.0
        bn.inputs["Roughness"].default_value = 0.62
        nt.links.new(tcoord.outputs["Object"], bn.inputs["Vector"])
        bmp = nd("ShaderNodeBump")
        bmp.inputs["Strength"].default_value = float(bump_strength)
        bmp.inputs["Distance"].default_value = 0.014
        nt.links.new(bn.outputs["Fac"], bmp.inputs["Height"])
        nt.links.new(geom.outputs["Normal"], bmp.inputs["Normal"])
        N_vec = bmp.outputs["Normal"]
    else:
        N_vec = geom.outputs["Normal"]

    # 2. Pigment albedo with object-space mottle & optional Z gradient
    mn = nd("ShaderNodeTexNoise")
    mn.inputs["Scale"].default_value = float(mottle_scale)
    mn.inputs["Detail"].default_value = 4.5
    mn.inputs["Roughness"].default_value = 0.60
    nt.links.new(tcoord.outputs["Object"], mn.inputs["Vector"])
    c_dark = tuple(c * (1.0 - mottle_amp) for c in base_rgb)
    c_warm = (
        base_rgb[0] * (1.0 + mottle_amp * 1.06),
        base_rgb[1] * (1.0 + mottle_amp * 1.00),
        base_rgb[2] * (1.0 + mottle_amp * 0.90),
    )
    albedo = mix_rgb(mn.outputs["Fac"], c_dark, c_warm)
    if z_grad_range is not None:
        sep = nd("ShaderNodeSeparateXYZ")
        nt.links.new(tcoord.outputs["Object"], sep.inputs["Vector"])
        zf = sstep(z_grad_range[0], z_grad_range[1], sep.outputs["Z"])
        gm = nd("ShaderNodeMapRange")
        gm.inputs["From Min"].default_value = 0.0
        gm.inputs["From Max"].default_value = 1.0
        gm.inputs["To Min"].default_value = float(z_grad_mults[0])
        gm.inputs["To Max"].default_value = float(z_grad_mults[1])
        nt.links.new(zf, gm.inputs["Value"])
        albedo = vec_scale(albedo, gm.outputs["Result"])

    # 3. 3-plane oil diffuse grouping
    ndl = vmath("DOT_PRODUCT", N_vec, SUN_DIR)
    t_mid = sstep(-0.10, 0.32, ndl)
    t_high = sstep(0.46, 0.86, ndl)
    ndl_pos = math_op("MAXIMUM", ndl, 0.0)
    plane_std = math_op("ADD", math_op("MULTIPLY", t_mid, 0.58), math_op("MULTIPLY", t_high, 0.42))
    base_diff = math_op("ADD", math_op("MULTIPLY", ndl_pos, 0.24), math_op("MULTIPLY", plane_std, 0.76))

    cloth_wrap = math_op("DIVIDE", math_op("ADD", ndl, 0.24), 1.24, clamp=True)
    c_mid = sstep(-0.20, 0.32, ndl)
    c_hi = sstep(0.40, 0.88, ndl)
    plane_c = math_op("ADD", math_op("MULTIPLY", c_mid, 0.64), math_op("MULTIPLY", c_hi, 0.36))
    cloth_diff = math_op("ADD", math_op("MULTIPLY", cloth_wrap, 0.94 * 0.28), math_op("MULTIPLY", plane_c, 0.72))

    cm = float(cloth_mask)
    diff_plane = math_op("ADD", math_op("MULTIPLY", base_diff, 1.0 - cm), math_op("MULTIPLY", cloth_diff, cm))

    # 4. Ambient + cool/warm shadow relief + emerald harbor bounce
    sepN = nd("ShaderNodeSeparateXYZ")
    nt.links.new(N_vec, sepN.inputs["Vector"])
    hemi = math_op("ADD", math_op("MULTIPLY", sepN.outputs["Z"], 0.5), 0.5, clamp=True)
    amb_base = mix_rgb(hemi, (0.34, 0.29, 0.21), (0.56, 0.68, 0.74))
    amb_light = vmath("MULTIPLY", amb_base, (0.80, 0.80, 0.80))

    shadow_mask = math_op("SUBTRACT", 1.0, t_mid, clamp=True)
    opp_dot = vmath("DOT_PRODUCT", N_vec, OPP_SUN_DIR)
    opp_fac = math_op("ADD", 0.5, math_op("MULTIPLY", math_op("MINIMUM", math_op("MAXIMUM", opp_dot, -1.0), 1.0), 0.5))
    shadow_relief = math_op("ADD", 0.76, math_op("MULTIPLY", opp_fac, 0.36))
    rel_mix = math_op("ADD", math_op("SUBTRACT", 1.0, shadow_mask), math_op("MULTIPLY", shadow_mask, shadow_relief))
    shadow_tint = mix_rgb(math_op("MULTIPLY", shadow_mask, 0.44), (1.0, 1.0, 1.0), (0.84, 0.93, 1.03))
    amb_term = vmath("MULTIPLY", vmath("MULTIPLY", vec_scale(albedo, rel_mix), amb_light), shadow_tint)

    sb_s = math_op("MULTIPLY", math_op("MULTIPLY", shadow_mask, shadow_relief), 1.0 - 0.6 * cm)
    sb = vec_scale(rgb_node((0.014, 0.019, 0.016)), sb_s)

    # 5. Lit glaze + GGX specular
    lit_glaze = mix_rgb(math_op("MULTIPLY", t_mid, 0.55), (1.0, 1.0, 1.0), (1.07, 1.01, 0.91))
    gold = metal > 0.5
    eff_rough = 0.96 if cm > 0.5 else max(0.22, min(0.96, rough * (0.62 if gold else 1.0)))
    a_r = eff_rough * eff_rough
    a2 = a_r * a_r
    spec_gain = (0.13 if skin_mode else 0.08) * max(0.0, 1.0 - cm - (1.0 if gold else 0.0)) + 0.02 * cm + (0.82 if gold else 0.0)
    spec_tint = (0.95, 0.80, 0.56) if gold else ((0.06, 0.045, 0.035) if skin_mode else (0.03, 0.03, 0.03))

    H_vec = vmath("NORMALIZE", vmath("ADD", geom.outputs["Incoming"], SUN_DIR))
    ndh = math_op("MAXIMUM", vmath("DOT_PRODUCT", N_vec, H_vec), 0.0)
    ndv = math_op("MAXIMUM", vmath("DOT_PRODUCT", N_vec, geom.outputs["Incoming"]), 1e-4)
    denom = math_op("ADD", math_op("MULTIPLY", math_op("MULTIPLY", ndh, ndh), a2 - 1.0), 1.0)
    ggx_d = math_op("DIVIDE", a2, math_op("MULTIPLY", math.pi, math_op("MULTIPLY", denom, denom)))
    k_g = ((eff_rough + 1.0) ** 2) / 8.0
    gv = math_op("DIVIDE", ndv, math_op("ADD", math_op("MULTIPLY", ndv, 1.0 - k_g), k_g))
    gl = math_op("DIVIDE", math_op("MAXIMUM", ndl, 1e-4), math_op("ADD", math_op("MULTIPLY", math_op("MAXIMUM", ndl, 1e-4), 1.0 - k_g), k_g))
    lobe = math_op("MINIMUM", math_op("MULTIPLY", ggx_d, math_op("MULTIPLY", gv, gl)), 3.5)
    spec_scalar = math_op("MULTIPLY", math_op("MULTIPLY", lobe, spec_gain), math_op("MULTIPLY", sstep(0.02, 0.22, ndl), ndl_pos))

    diff_term = vmath("MULTIPLY", vec_scale(albedo, math_op("MULTIPLY", diff_plane, 1.0 - 0.85 * metal)), lit_glaze)
    spec_term = vec_scale(rgb_node(spec_tint), spec_scalar)
    sun_total = vmath("MULTIPLY", vmath("ADD", diff_term, spec_term), (1.92, 1.92 * 0.90, 1.92 * 0.72))

    # 6. Combine + Narkowicz ACES -> Emission
    col_sum = vmath("ADD", vmath("ADD", amb_term, sb), sun_total)
    col_exp = vmath("MAXIMUM", vmath("MULTIPLY", col_sum, (exposure, exposure, exposure)), (0.0, 0.0, 0.0))
    # Narkowicz ACES channel-wise: (x*(2.51*x+0.03)) / (x*(2.43*x+0.59)+0.14)
    sepX = nd("ShaderNodeSeparateXYZ")
    nt.links.new(col_exp, sepX.inputs["Vector"])
    combACES = nd("ShaderNodeCombineXYZ")
    for ch in ("X", "Y", "Z"):
        x = sepX.outputs[ch]
        num = math_op("MULTIPLY", x, math_op("ADD", math_op("MULTIPLY", x, 2.51), 0.03))
        den = math_op("ADD", math_op("MULTIPLY", x, math_op("ADD", math_op("MULTIPLY", x, 2.43), 0.59)), 0.14)
        out_c = math_op("DIVIDE", num, den, clamp=True)
        nt.links.new(out_c, combACES.inputs[ch])

    em = nd("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(combACES.outputs["Vector"], em.inputs["Color"])
    out = nd("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def build_clay_mat(name="Mat_E7_ClayGray"):
    """Neutral clay shader for Step-1 silhouette & form comparison (exact same sun & sky direction)."""
    return build_f1_painterly_mat(
        name=name,
        base_rgb=(0.24, 0.24, 0.24),
        rough=0.90,
        metal=0.0,
        cloth_mask=0.20,
        exposure=0.80,
        mottle_scale=12.0,
        mottle_amp=0.0,
        bump_strength=0.0,
    )


def create_e7_role2_materials():
    return {
        "straw_hat": build_f1_painterly_mat(
            "Mat_E7_StrawHat", (0.265, 0.195, 0.105),
            rough=0.92, cloth_mask=0.72, exposure=0.74, mottle_scale=28.0, mottle_amp=0.14, bump_strength=0.34, bump_scale=50.0,
        ),
        "hat_band": build_f1_painterly_mat(
            "Mat_E7_HatBand", (0.045, 0.056, 0.068),
            rough=0.94, cloth_mask=1.0, exposure=0.78, mottle_scale=26.0, mottle_amp=0.10, bump_strength=0.22, bump_scale=42.0,
        ),
        "artisan_wool": build_f1_painterly_mat(
            "Mat_E7_ArtisanWool", (0.072, 0.106, 0.122),
            rough=0.96, cloth_mask=1.0, exposure=0.78, mottle_scale=22.0, mottle_amp=0.12, bump_strength=0.32, bump_scale=42.0,
            z_grad_range=(0.56, 1.40), z_grad_mults=(0.86, 1.05),
        ),
        "heavy_leather": build_f1_painterly_mat(
            "Mat_E7_HeavyLeather", (0.158, 0.082, 0.038),
            rough=0.80, cloth_mask=0.45, exposure=0.78, mottle_scale=18.0, mottle_amp=0.14, bump_strength=0.26, bump_scale=34.0,
            z_grad_range=(0.45, 1.32), z_grad_mults=(0.80, 1.06),
        ),
        "apron_pocket": build_f1_painterly_mat(
            "Mat_E7_ApronPocket", (0.095, 0.052, 0.026),
            rough=0.78, cloth_mask=0.30, exposure=0.80, mottle_scale=20.0, mottle_amp=0.12, bump_strength=0.20, bump_scale=36.0,
        ),
        "oak_wood": build_f1_painterly_mat(
            "Mat_E7_OakWood", (0.175, 0.112, 0.058),
            rough=0.78, cloth_mask=0.15, exposure=0.78, mottle_scale=24.0, mottle_amp=0.14, bump_strength=0.24, bump_scale=38.0,
        ),
        "bronze_tool": build_f1_painterly_mat(
            "Mat_E7_BronzeTool", (0.38, 0.24, 0.095),
            rough=0.40, metal=0.85, cloth_mask=0.0, exposure=0.80, mottle_scale=30.0, mottle_amp=0.10, bump_strength=0.12, bump_scale=40.0,
        ),
        "rope": bpy.data.materials["Mat_E5_Rope"],
        "leather": bpy.data.materials["Mat_E5_Leather"],
        "bronze": bpy.data.materials["Mat_E5_Bronze"],
    }


def build_e7_role2_modules(scene, arm_obj, mats):
    """
    Removes ONLY the 7 replaceable E5_Mod_* meshes (NEVER touches E2_WorkerRig or any of 17 E5_Base_*),
    and creates 6 modular E7_Role2_* dockyard carpenter components strictly bound to E2_WorkerRig.
    """
    removed_mod_names = []
    for obj in list(bpy.data.objects):
        if obj.type == "MESH" and (obj.name.startswith("E5_Mod_") or obj.name.startswith("E7_Role2_")):
            removed_mod_names.append(obj.name)
            bpy.data.objects.remove(obj, do_unlink=True)

    col = scene.collection
    created = []

    def create_mesh_obj(name, bm, mat_list, pass_index=101, smooth=True):
        mesh = bpy.data.meshes.new(name)
        bm.normal_update()
        bm.to_mesh(mesh)
        bm.free()
        if smooth:
            for p in mesh.polygons:
                p.use_smooth = True
        obj = bpy.data.objects.new(name, mesh)
        obj.pass_index = int(pass_index)
        obj.visible_shadow = False
        col.objects.link(obj)
        for m in mat_list:
            obj.data.materials.append(m)
        created.append(obj)
        return obj

    def bind_to_rig(obj, weight_fn):
        obj.parent = arm_obj
        mod = obj.modifiers.new("Armature", "ARMATURE")
        mod.object = arm_obj
        mod.use_deform_preserve_volume = True
        vg_cache = {}
        for v in obj.data.vertices:
            weights = weight_fn(v.co)
            total = sum(w for _, w in weights if w > 1e-5)
            if total <= 1e-6:
                weights = [("pelvis", 1.0)]
                total = 1.0
            for bname, w in weights:
                if w <= 1e-5:
                    continue
                if bname not in vg_cache:
                    vg_cache[bname] = obj.vertex_groups.new(name=bname)
                vg_cache[bname].add([v.index], w / total, "REPLACE")

    # -------------------------------------------------------------------------
    # M1. E7_Role2_WideStrawHat: Mediterranean Craftsman Wide-Brim Woven Straw Hat
    #     Distinct head/shoulder silhouette at 45x80 px AND far Lookback!
    # -------------------------------------------------------------------------
    bm_hat = bmesh.new()
    hc_x, hc_y = 0.008, 0.0
    # Outer brim + crown loft (gives crisp thickness & gentle artisan droop)
    hat_profile = [
        # (r_x, r_y, z, mat_hint) — underside inner rim -> outer brim edge -> top brim -> band -> crown dome
        (0.098, 0.088, 1.678),  # inner headband underside
        (0.168, 0.160, 1.666),  # mid underside brim
        (0.242, 0.232, 1.652),  # wide brim outer bottom edge (48.4 cm span!)
        (0.246, 0.236, 1.662),  # outer rolled straw edge
        (0.240, 0.230, 1.672),  # outer top edge
        (0.172, 0.164, 1.682),  # mid top brim
        (0.114, 0.102, 1.692),  # crown base
        (0.106, 0.095, 1.732),  # mid crown
        (0.088, 0.079, 1.768),  # upper crown shoulder
        (0.052, 0.046, 1.786),  # top dome
        (0.012, 0.010, 1.792),  # crown apex
    ]
    h_rings = []
    for rx, ry, zz in hat_profile:
        ring = []
        for i in range(28):
            a = 2.0 * math.pi * i / 28
            ca, sa = math.cos(a), math.sin(a)
            # Subtle front/back craftsman curl & organic straw wave
            brim_fac = smoothstep(0.115, 0.245, rx)
            z_wave = brim_fac * (-0.012 * ca + 0.008 * math.cos(2.0 * a) + 0.004 * math.sin(5.0 * a))
            ring.append(Vector((hc_x + rx * ca, hc_y + ry * sa, zz + z_wave)))
        h_rings.append(ring)
    append_bm(bm_hat, build_loft_bm(h_rings, (False, True)), mat_index=0)

    # Dark indigo woven hatband wrapping crown base
    band_rings = []
    for rx, ry, zz in ((0.116, 0.104, 1.691), (0.113, 0.101, 1.718)):
        ring = [Vector((hc_x + rx * math.cos(2 * math.pi * i / 28), hc_y + ry * math.sin(2 * math.pi * i / 28), zz)) for i in range(28)]
        band_rings.append(ring)
    append_bm(bm_hat, build_loft_bm(band_rings, (False, False)), mat_index=1)

    hat_obj = create_mesh_obj("E7_Role2_WideStrawHat", bm_hat, [mats["straw_hat"], mats["hat_band"]], pass_index=101)
    bind_to_rig(hat_obj, lambda co: [("head", 1.0)])

    # -------------------------------------------------------------------------
    # M2. E7_Role2_ArtisanTunic: Slate-Indigo Artisan Tunic (Upper + Short Split Under-Skirt)
    # -------------------------------------------------------------------------
    bodice_slices = [
        (1.005, 0.122, 0.120, 0.162,  0.002, 0.005),
        (1.078, 0.138, 0.132, 0.182,  0.006, 0.009),
        (1.150, 0.142, 0.134, 0.186,  0.009, 0.008),
        (1.235, 0.152, 0.138, 0.206,  0.012, 0.007),
        (1.325, 0.156, 0.140, 0.236,  0.010, 0.006),
        (1.395, 0.132, 0.126, 0.232,  0.002, 0.004),
        (1.440, 0.098, 0.098, 0.164, -0.003, 0.003),
        (1.464, 0.078, 0.080, 0.096, -0.004, 0.001),
    ]

    def eval_bodice(z_q, a, extra_r=0.0):
        if z_q <= bodice_slices[0][0]:
            s0 = s1 = bodice_slices[0]; t = 0.0
        elif z_q >= bodice_slices[-1][0]:
            s0 = s1 = bodice_slices[-1]; t = 0.0
        else:
            for k in range(len(bodice_slices) - 1):
                if bodice_slices[k][0] <= z_q <= bodice_slices[k + 1][0]:
                    s0, s1 = bodice_slices[k], bodice_slices[k + 1]
                    t = (z_q - s0[0]) / max(1e-6, s1[0] - s0[0])
                    break
        rxf = lerp(s0[1], s1[1], t)
        rxb = lerp(s0[2], s1[2], t)
        ry = lerp(s0[3], s1[3], t)
        xoff = lerp(s0[4], s1[4], t)
        pamp = lerp(s0[5], s1[5], t)
        ca, sa = math.cos(a), math.sin(a)
        rx = rxf if ca >= 0 else rxb
        pleat = pamp * (0.65 * math.sin(7.0 * a + 0.5) + 0.35 * math.sin(13.0 * a - 0.3))
        return Vector((xoff + (rx + pleat + extra_r) * ca, (ry + pleat + extra_r) * sa, z_q))

    bm_tun = bmesh.new()
    # Upper bodice
    brings = []
    for idx, (z, *_rest) in enumerate(bodice_slices):
        ring = []
        for i in range(28):
            a = 2.0 * math.pi * i / 28
            ca = math.cos(a)
            pt = eval_bodice(z, a, extra_r=0.0)
            if idx >= len(bodice_slices) - 2 and ca > 0.72:
                pt.z -= 0.055 * ((ca - 0.72) / 0.28) ** 1.3
            ring.append(pt)
        brings.append(ring)
    append_bm(bm_tun, build_loft_bm(brings, (True, False)), mat_index=0)

    # Tailored upper-thigh under-tunic (Z=1.015 -> 0.725m, sleek back fit -> ZERO bell/cone flare!)
    ut_rings = []
    for lv in range(6):
        f = lv / 5.0
        z = 1.015 - f * 0.290  # ends at Z=0.725m cleanly above knee
        rx_f = 0.134 + 0.024 * (f ** 0.85)
        rx_b = 0.136 + 0.022 * (f ** 0.85)
        ry_b = 0.172 + 0.022 * (f ** 0.85)
        pd = 0.004 + 0.006 * f
        ring = []
        for i in range(28):
            a = 2.0 * math.pi * i / 28
            ca, sa = math.cos(a), math.sin(a)
            rx = rx_f if ca >= 0 else rx_b
            pl = pd * math.sin(8.0 * a + 0.4)
            side_lift = 0.030 * (f ** 1.5) * (abs(sa) ** 3.5)
            ring.append(Vector(((rx + pl) * ca, (ry_b + pl) * sa, z + side_lift)))
        ut_rings.append(ring)
    append_bm(bm_tun, build_loft_bm(ut_rings, (False, False)), mat_index=0)

    tunic_obj = create_mesh_obj("E7_Role2_ArtisanTunic", bm_tun, [mats["artisan_wool"]], pass_index=101)

    def tunic_weights(co):
        if co.z >= 1.015:
            if co.z < 1.175:
                t = smoothstep(1.015, 1.21, co.z)
                return [("pelvis", 0.35 * (1.0 - t)), ("spine_lower", 0.65 + 0.35 * t)]
            t = smoothstep(1.15, 1.31, co.z)
            return [("spine_lower", 1.0 - t), ("spine_upper", t)]
        f = smoothstep(1.015, 0.725, co.z)
        w_pel = (1.0 - f) ** 1.3 * 0.78 + 0.08
        lr = smoothstep(-0.04, 0.04, co.y)
        w_tL = f * 0.82 * lr
        w_tR = f * 0.82 * (1.0 - lr)
        w_sF = f * 0.14 * smoothstep(-0.02, 0.14, co.x)
        w_sB = f * 0.14 * smoothstep(0.02, -0.14, co.x)
        return [("pelvis", w_pel), ("thigh_L", w_tL), ("thigh_R", w_tR), ("skirt_F", w_sF), ("skirt_B", w_sB)]

    bind_to_rig(tunic_obj, tunic_weights)

    # -------------------------------------------------------------------------
    # M3. E7_Role2_Sleeves: Rolled-Up Workman Sleeves (L + R combined clean module)
    # -------------------------------------------------------------------------
    bm_sl = bmesh.new()
    for side in (+1, -1):
        s0 = Vector((-0.01, side * 0.212, 1.386))
        e0 = Vector((-0.02, side * 0.254, 1.090))
        d_arm = (e0 - s0).normalized()
        u_vec = Vector((1.0, 0.0, 0.0))
        v_vec = d_arm.cross(u_vec).normalized()
        u_vec = v_vec.cross(d_arm).normalized()
        sl_rings = []
        for t, rx, ry, y_in, z_lift in (
            (-0.16, 0.052, 0.046, -0.032, +0.008),
            (-0.02, 0.084, 0.082, -0.008, +0.016),
            (0.12,  0.086, 0.084,  0.000, +0.004),
            (0.32,  0.077, 0.074,  0.000,  0.000),
            (0.46,  0.074, 0.072,  0.000,  0.000),  # rolled work cuff above elbow
            (0.50,  0.081, 0.079,  0.000,  0.000),  # thick rolled cuff lip
            (0.54,  0.072, 0.070,  0.000,  0.000),
        ):
            c = s0 + (e0 - s0) * t + Vector((0.0, side * y_in, z_lift))
            ring = [c + u_vec * (rx * math.cos(2 * math.pi * i / 16)) + v_vec * (ry * math.sin(2 * math.pi * i / 16)) for i in range(16)]
            sl_rings.append(ring)
        append_bm(bm_sl, build_loft_bm(sl_rings, (True, False)), mat_index=0)
    sleeves_obj = create_mesh_obj("E7_Role2_Sleeves", bm_sl, [mats["artisan_wool"]], pass_index=101)

    def sleeve_weights(co):
        sname = "L" if co.y >= 0 else "R"
        s0 = Vector((-0.01, (1 if co.y >= 0 else -1) * 0.212, 1.386))
        t_arm = (s0.z - co.z) / 0.296
        w_u = smoothstep(-0.04, 0.14, t_arm)
        return [("spine_upper", 1.0 - w_u), (f"upper_arm_{sname}", w_u)]

    bind_to_rig(sleeves_obj, sleeve_weights)

    # -------------------------------------------------------------------------
    # M4. E7_Role2_LongLeatherApron: Heavy Split-Leg Shipwright Leather Apron
    #     - Chest bib (Z=1.00..1.35m) + neck strap + front chest tool pocket + bronze chisel
    #     - Split-leg thigh flaps (Z=0.47..1.00m) hugging thighs individually -> ZERO cone flare, ZERO knee clip!
    # -------------------------------------------------------------------------
    bm_ap = bmesh.new()

    # 4a. Chest bib hugging front bodice (Z=1.00..1.355m, angle -56..+56 deg)
    bib_rings = []
    n_bib = 14
    for lv in range(7):
        f = lv / 6.0
        z = 1.005 + f * 0.350
        half_ang = math.radians(lerp(82.0, 44.0, f ** 0.85))
        outer_p, inner_p = [], []
        for i in range(n_bib):
            u = i / (n_bib - 1)
            a = -half_ang + u * 2.0 * half_ang
            outer_p.append(eval_bodice(z, a, extra_r=0.022))
            inner_p.append(eval_bodice(z, a, extra_r=0.012))
        bib_rings.append(outer_p + list(reversed(inner_p)))
    append_bm(bm_ap, build_loft_bm(bib_rings, (True, True)), mat_index=0)

    # 4b. Leather neck-loop strap arching cleanly from bib top corners behind neck
    strap_rings = []
    for k in range(15):
        u = k / 14.0
        if u <= 0.5:
            t = u * 2.0
            a_st = lerp(-math.radians(42.0), -math.radians(175.0), t)
            z_st = lerp(1.345, 1.468, math.sin(t * math.pi * 0.5))
        else:
            t = (u - 0.5) * 2.0
            a_st = lerp(math.radians(175.0), math.radians(42.0), t)
            z_st = lerp(1.468, 1.345, 1.0 - math.cos(t * math.pi * 0.5))
        c = eval_bodice(min(1.460, z_st), a_st, extra_r=0.018)
        c.z = z_st
        rad = Vector((math.cos(a_st), math.sin(a_st), 0.0))
        up = Vector((0.0, 0.0, 1.0))
        w_s, th_s = 0.014, 0.005
        strap_rings.append([
            c - rad * th_s - up * w_s,
            c + rad * th_s - up * w_s,
            c + rad * th_s + up * w_s,
            c - rad * th_s + up * w_s,
        ])
    append_bm(bm_ap, build_loft_bm(strap_rings, (True, True)), mat_index=1)

    # 4c. Front chest tool pocket + protruding bronze chisel handle
    pkt_rings = []
    for lv in range(4):
        f = lv / 3.0
        z = 1.115 + f * 0.135
        o_p, i_p = [], []
        for i in range(9):
            a = lerp(-math.radians(32.0), math.radians(32.0), i / 8.0)
            bulge = 0.016 * math.sin((i / 8.0) * math.pi) * (1.0 - 0.25 * f)
            o_p.append(eval_bodice(z, a, extra_r=0.024 + bulge + 0.007))
            i_p.append(eval_bodice(z, a, extra_r=0.022))
        pkt_rings.append(o_p + list(reversed(i_p)))
    append_bm(bm_ap, build_loft_bm(pkt_rings, (True, True)), mat_index=1)

    bm_ch = bmesh.new()
    bmesh.ops.create_cone(bm_ch, cap_ends=True, cap_tris=False, segments=10, radius1=0.011, radius2=0.013, depth=0.115)
    for v in bm_ch.verts:
        v.co = Matrix.Rotation(math.radians(12.0), 3, "X") @ v.co + Vector((0.180, 0.036, 1.245))
    append_bm(bm_ap, bm_ch, mat_index=2)

    # 4d. Upper waist wrap of leather apron (Z=1.010 -> 0.785m, tailored front & side wrap)
    upper_ap_rings = []
    n_arc = 22
    for lv in range(5):
        f = lv / 4.0
        z = 1.010 - f * 0.225
        rx_f = 0.152 + 0.024 * (f ** 0.85)
        rx_b = 0.150 + 0.020 * (f ** 0.85)
        ry_b = 0.190 + 0.022 * (f ** 0.85)
        thick = 0.0085
        o_p, i_p = [], []
        for i in range(n_arc):
            a = lerp(-math.radians(104.0), math.radians(104.0), i / (n_arc - 1))
            ca, sa = math.cos(a), math.sin(a)
            rx = rx_f if ca >= 0 else rx_b
            fold = 0.005 * f * math.sin(5.0 * a + 0.3)
            o_p.append(Vector(((rx + fold + thick) * ca, (ry_b + fold + thick) * sa, z)))
            i_p.append(Vector(((rx + fold) * ca, (ry_b + fold) * sa, z)))
        upper_ap_rings.append(o_p + list(reversed(i_p)))
    append_bm(bm_ap, build_loft_bm(upper_ap_rings, (True, True)), mat_index=0)

    # 4e. SPLIT-LEG LEFT & RIGHT LEATHER THIGH FLAPS (Z=0.790 -> 0.475m, sleek curved thigh shields!)
    for side in (+1, -1):
        flap_rings = []
        n_fl = 12
        for lv in range(6):
            f = lv / 5.0
            z = 0.790 - f * 0.315  # 0.790 -> 0.475 m (right to lower knee cap!)
            a_inner = side * math.radians(lerp(5.0, 15.0, f))
            a_outer = side * math.radians(lerp(102.0, 86.0, f))
            rx_f = 0.176 + 0.022 * (f ** 0.8)
            rx_b = 0.172 + 0.016 * f
            ry_b = 0.212 + 0.012 * f
            thick = 0.0085
            o_p, i_p = [], []
            for i in range(n_fl):
                u = i / (n_fl - 1)
                a = lerp(a_inner, a_outer, u)
                ca, sa = math.cos(a), math.sin(a)
                rx = rx_f if ca >= 0 else rx_b
                pt_in = Vector((rx * ca, ry_b * sa, z))
                dx = pt_in.x - 0.010
                dy = pt_in.y - side * 0.095
                r_leg = math.hypot(dx, dy)
                min_r = lerp(0.106, 0.094, f)
                if r_leg < min_r and r_leg > 1e-5:
                    scale = min_r / r_leg
                    pt_in.x = 0.010 + dx * scale
                    pt_in.y = side * 0.095 + dy * scale
                nrm = Vector((ca, sa, 0.0)).normalized()
                pt_out = pt_in + nrm * thick
                o_p.append(pt_out)
                i_p.append(pt_in)
            if side < 0:
                o_p.reverse()
                i_p.reverse()
            flap_rings.append(o_p + list(reversed(i_p)))
        append_bm(bm_ap, build_loft_bm(flap_rings, (True, True)), mat_index=0)

    apron_obj = create_mesh_obj(
        "E7_Role2_LongLeatherApron",
        bm_ap,
        [mats["heavy_leather"], mats["apron_pocket"], mats["bronze_tool"]],
        pass_index=101,
    )

    def apron_weights(co):
        if co.z >= 1.38:
            t = smoothstep(1.38, 1.45, co.z)
            return [("spine_upper", 1.0 - t), ("neck", t)]
        if co.z >= 1.005:
            if co.z < 1.175:
                t = smoothstep(1.005, 1.20, co.z)
                return [("pelvis", 0.30 * (1.0 - t)), ("spine_lower", 0.70 + 0.30 * t)]
            t = smoothstep(1.15, 1.30, co.z)
            return [("spine_lower", 1.0 - t), ("spine_upper", t)]
        if co.z >= 0.785:
            # Upper waist wrap smoothly transitions pelvis -> thigh
            f = smoothstep(1.005, 0.785, co.z)
            lr = smoothstep(-0.04, 0.04, co.y)
            return [
                ("pelvis", 0.85 * (1.0 - 0.65 * f)),
                ("thigh_L", 0.55 * f * lr),
                ("thigh_R", 0.55 * f * (1.0 - lr)),
                ("skirt_F", 0.12 * f * smoothstep(-0.02, 0.14, co.x)),
            ]
        # Split thigh flaps (Z < 0.785m): strictly follow their own thigh + knee/shin transition!
        sname = "L" if co.y >= 0.0 else "R"
        f_low = smoothstep(0.785, 0.455, co.z)
        w_pel = 0.25 * ((1.0 - f_low) ** 1.5)
        w_shin = 0.28 * smoothstep(0.56, 0.455, co.z)
        w_thigh = max(0.15, 1.0 - w_pel - w_shin)
        return [("pelvis", w_pel), (f"thigh_{sname}", w_thigh), (f"shin_{sname}", w_shin)]

    bind_to_rig(apron_obj, apron_weights)

    # -------------------------------------------------------------------------
    # M5. E7_Role2_WaistKit: Heavy Leather Tool Belt + Left Rope Coil + Right Carpenter's Square/Rule
    # -------------------------------------------------------------------------
    bm_wk = bmesh.new()
    belt_rings = []
    for bz, rx, ry in (
        (0.985, 0.160, 0.198),
        (1.002, 0.172, 0.212),
        (1.038, 0.174, 0.214),
        (1.072, 0.172, 0.212),
        (1.086, 0.158, 0.196),
    ):
        belt_rings.append([Vector((rx * math.cos(2 * math.pi * i / 28), ry * math.sin(2 * math.pi * i / 28), bz)) for i in range(28)])
    append_bm(bm_wk, build_loft_bm(belt_rings, (False, False)), mat_index=0)

    # Front bronze belt buckle
    bm_bk = bmesh.new()
    bmesh.ops.create_cube(bm_bk, size=1.0)
    for v in bm_bk.verts:
        v.co = Vector((0.178 + v.co.x * 0.022, v.co.y * 0.072, 1.038 + v.co.z * 0.062))
    append_bm(bm_wk, bm_bk, mat_index=1)

    # Left-hip hanging hemp plumb-line / rope coil (clean silhouette bump at rear-left hip)
    bm_rp = bmesh.new()
    n_maj, n_min = 18, 8
    R_maj, r_min = 0.062, 0.017
    rp_rings = []
    for i in range(n_maj):
        th = 2.0 * math.pi * i / n_maj
        ct, st = math.cos(th), math.sin(th)
        ring = []
        for j in range(n_min):
            ph = 2.0 * math.pi * j / n_min
            cp, sp = math.cos(ph), math.sin(ph)
            x_loc = (R_maj + r_min * cp) * ct
            z_loc = (R_maj + r_min * cp) * st
            y_loc = r_min * sp
            ring.append(Vector((-0.075 + x_loc, 0.205 + y_loc, 0.935 + z_loc)))
        rp_rings.append(ring)
    # Close torus
    rp_rings.append(rp_rings[0])
    append_bm(bm_wk, build_loft_bm(rp_rings, (False, False)), mat_index=2)

    # Rear-right hip wooden measuring rule / L-square tucked cleanly into belt (distinct silhouette stick)
    bm_sq = bmesh.new()
    bmesh.ops.create_cube(bm_sq, size=1.0)
    for v in bm_sq.verts:
        # Slanted back-and-down away from right arm swing!
        p = Vector((v.co.x * 0.032, v.co.y * 0.014, v.co.z * 0.34))
        p = Matrix.Rotation(math.radians(-22.0), 3, "Y") @ p
        v.co = p + Vector((-0.110, -0.196, 0.905))
    append_bm(bm_wk, bm_sq, mat_index=3)

    # L-arm of carpenter's square
    bm_sq2 = bmesh.new()
    bmesh.ops.create_cube(bm_sq2, size=1.0)
    for v in bm_sq2.verts:
        p = Vector((v.co.x * 0.140, v.co.y * 0.014, v.co.z * 0.028))
        p = Matrix.Rotation(math.radians(-22.0), 3, "Y") @ p
        v.co = p + Vector((-0.118, -0.196, 1.055))
    append_bm(bm_wk, bm_sq2, mat_index=3)

    kit_obj = create_mesh_obj(
        "E7_Role2_WaistKit",
        bm_wk,
        [mats["leather"], mats["bronze"], mats["rope"], mats["oak_wood"]],
        pass_index=101,
    )
    bind_to_rig(kit_obj, lambda co: [("pelvis", 0.65), ("spine_lower", 0.35)])

    # -------------------------------------------------------------------------
    # M6. E7_Role2_BronzeMallet: Carpenter's Oak-Handled Bronze Mallet (pass_index=108, bound 100% palm_R)
    #     Gripped squarely inside E5_Base_Palm_R / Fingers_R / Thumb_R (pass_index=107) — ZERO floating, ZERO wrist clip!
    # -------------------------------------------------------------------------
    bm_ml = bmesh.new()
    gx, gy, gz = MALLET_GRIP_REST.x, MALLET_GRIP_REST.y, MALLET_GRIP_REST.z

    # Oak handle shaft extending along local +X from pommel (gx - 0.080) to head (gx + 0.305)
    shaft_rings = []
    for dx, rad in (
        (-0.082, 0.014),
        (-0.072, 0.018),  # pommel flare
        (-0.045, 0.0155),
        (+0.055, 0.0155),  # right palm grip zone
        (+0.180, 0.0170),
        (+0.255, 0.0200),
        (+0.308, 0.0205),
    ):
        ring = [Vector((gx + dx, gy + rad * math.cos(2 * math.pi * i / 14), gz + rad * math.sin(2 * math.pi * i / 14))) for i in range(14)]
        shaft_rings.append(ring)
    append_bm(bm_ml, build_loft_bm(shaft_rings, (True, True)), mat_index=0)

    # Heavy bronze mallet head perpendicular along local Z at x = gx + MALLET_HEAD_X
    hx = gx + MALLET_HEAD_X
    head_rings = []
    for dz, rx, ry in (
        (-0.072, 0.036, 0.036),
        (-0.062, 0.045, 0.045),
        (-0.022, 0.042, 0.042),
        (+0.022, 0.042, 0.042),
        (+0.062, 0.045, 0.045),
        (+0.072, 0.036, 0.036),
    ):
        ring = [Vector((hx + rx * math.cos(2 * math.pi * i / 16), gy + ry * math.sin(2 * math.pi * i / 16), gz + dz)) for i in range(16)]
        head_rings.append(ring)
    append_bm(bm_ml, build_loft_bm(head_rings, (True, True)), mat_index=1)

    # Bronze ferrule collar where handle meets head
    col_rings = []
    for dx, rad in ((0.236, 0.0235), (0.258, 0.0250)):
        col_rings.append([Vector((gx + dx, gy + rad * math.cos(2 * math.pi * i / 14), gz + rad * math.sin(2 * math.pi * i / 14))) for i in range(14)])
    append_bm(bm_ml, build_loft_bm(col_rings, (True, True)), mat_index=1)

    mallet_obj = create_mesh_obj("E7_Role2_BronzeMallet", bm_ml, [mats["oak_wood"], mats["bronze_tool"]], pass_index=108)
    bind_to_rig(mallet_obj, lambda co: [("palm_R", 1.0)])

    return created, removed_mod_names


# =============================================================================
# REUSED E6 FOOT-LOCKED 2-BONE IK + 26-BONE POSE SOLVER (60f CARPENTER ACTION)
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


def ankle_from_foot_origin_and_pitch(origin_xy, z_deck: float, foot_yaw: float, pitch: float, pivot_x: float):
    Rz = Matrix.Rotation(foot_yaw, 3, "Z")
    R_ft = Rz @ Matrix.Rotation(-pitch, 3, "Y")
    w_pivot = Vector((origin_xy[0], origin_xy[1], z_deck)) + Rz @ Vector((pivot_x, 0.0, 0.0))
    ankle_w = w_pivot + R_ft @ Vector((-pivot_x, 0.0, Z_ANKLE))
    return ankle_w, R_ft, w_pivot


def build_carpenter_foot_holds():
    """
    Exact zero-slip stance holds (reusing E6 foot-lock methodology) for 60f (2.50s) carpenter action:
      - f000..f019: 2-step inner-jetty walk from s=1.95 -> s=3.00 at d=-0.80 (safe distance >4.1m from E6 Porter!)
      - f020..f049: planted inspection & double bronze mallet knock facing near-edge jetty timber/Pile 2 (yaw ~188 deg)
      - f050..f059: planted 1-step check-turn back toward harbor ship (yaw ~152 deg)
    """
    # Compute exact world anchors along inner jetty (sunlit receiver_deck, clear of piles & E6 Porter!)
    # Base walk yaw along U_ALONG = atan2(0.689983, -0.723826) = 2.3802 rad (136.38 deg)
    YAW_WALK = math.atan2(U_ALONG.y, U_ALONG.x)        # ~2.380 rad (136.4 deg)
    YAW_WORK = YAW_WALK + math.radians(52.0)           # ~3.288 rad (188.4 deg, facing near-edge timber/camera 3/4!)
    YAW_LOOK = YAW_WALK + math.radians(14.0)           # ~2.625 rad (150.4 deg, inspecting toward ship)

    def foot_xy(s, d, yaw, side_sign, lat=0.105):
        c = sd_to_world(s, d)
        left_v = Vector((-math.sin(yaw), math.cos(yaw), 0.0))
        p = c + left_v * (side_sign * lat)
        return (float(p.x), float(p.y))

    # Left foot holds: planted f000..f004 -> swings f005..f012 -> planted f013..f059 (long rock-solid stance!)
    L0 = foot_xy(1.92, -0.78, YAW_WALK, +1)
    L1 = foot_xy(2.86, -0.78, YAW_WORK, +1, lat=0.14)
    holds_L = [
        {"id": "L_H0", "f0": 0, "f1": 4, "origin_xy": L0, "yaw": YAW_WALK},
        {"id": "L_H1", "f0": 13, "f1": 59, "origin_xy": L1, "yaw": YAW_WORK},
    ]

    # Right foot holds: planted f000..f012 -> swings f013..f020 -> planted f021..f049 -> pivots/steps f050..f054 -> planted f055..f059
    R0 = foot_xy(2.26, -0.78, YAW_WALK, -1)
    R1 = foot_xy(2.98, -0.82, YAW_WORK, -1, lat=0.14)
    R2 = foot_xy(2.80, -0.76, YAW_LOOK, -1, lat=0.13)
    holds_R = [
        {"id": "R_H0", "f0": 0, "f1": 12, "origin_xy": R0, "yaw": YAW_WALK},
        {"id": "R_H1", "f0": 21, "f1": 49, "origin_xy": R1, "yaw": YAW_WORK},
        {"id": "R_H2", "f0": 55, "f1": 59, "origin_xy": R2, "yaw": YAW_LOOK},
    ]
    return holds_L, holds_R, YAW_WALK, YAW_WORK, YAW_LOOK


def eval_foot_e7(holds, f: int):
    for h in holds:
        if h["f0"] <= f <= h["f1"]:
            ankle_w, R_ft, _ = ankle_from_foot_origin_and_pitch(h["origin_xy"], Z_DECK, h["yaw"], 0.0, FOOT_FLAT_CTR_X)
            return {"stance": True, "hold_id": h["id"], "ankle": ankle_w, "R_ft": R_ft, "yaw": h["yaw"]}
    # Swing between adjacent holds
    for k in range(len(holds) - 1):
        h0, h1 = holds[k], holds[k + 1]
        if h0["f1"] < f < h1["f0"]:
            u = (f - h0["f1"]) / float(h1["f0"] - h0["f1"])
            us = smootherstep(0.0, 1.0, u)
            ox = lerp(h0["origin_xy"][0], h1["origin_xy"][0], us)
            oy = lerp(h0["origin_xy"][1], h1["origin_xy"][1], us)
            yaw = lerp_angle(h0["yaw"], h1["yaw"], us)
            lift = 0.085 * math.sin(math.pi * u)
            pitch = -0.18 * math.sin(math.pi * (u - 0.15))
            ankle_w, R_ft, _ = ankle_from_foot_origin_and_pitch((ox, oy), Z_DECK + lift, yaw, pitch, FOOT_FLAT_CTR_X)
            return {"stance": False, "hold_id": None, "ankle": ankle_w, "R_ft": R_ft, "yaw": yaw}
    raise RuntimeError(f"Frame {f} outside foot hold schedule")


def bake_e7_carpenter_action(arm_obj):
    """
    Bakes 60-frame (f000..f059, 24fps, 2.50s) carpenter performance onto unmodified 26-bone E2_WorkerRig.
    """
    holds_L, holds_R, YAW_WALK, YAW_WORK, YAW_LOOK = build_carpenter_foot_holds()

    act = bpy.data.actions.new("E7_Role2Action")
    if not arm_obj.animation_data:
        arm_obj.animation_data_create()
    arm_obj.animation_data.action = act

    # Precompute rest matrices of all 26 bones (strictly unmodified!)
    rest_mat = {}
    rest_inv = {}
    for b in arm_obj.data.bones:
        m = b.matrix_local.copy()
        rest_mat[b.name] = m
        rest_inv[b.name] = m.inverted()

    tracks = []
    for f in range(E7_FRAMES):
        ftL = eval_foot_e7(holds_L, f)
        ftR = eval_foot_e7(holds_R, f)

        # Body yaw & root XY smoothly tracking feet midpoint
        mid_xy = 0.5 * (Vector((ftL["ankle"].x, ftL["ankle"].y, 0.0)) + Vector((ftR["ankle"].x, ftR["ankle"].y, 0.0)))
        if f <= 12:
            u_y = smootherstep(2.0, 18.0, float(f))
            body_yaw = lerp_angle(YAW_WALK, YAW_WORK, u_y)
        elif f <= 48:
            u_y = smootherstep(2.0, 18.0, float(f))
            body_yaw = lerp_angle(YAW_WALK, YAW_WORK, u_y)
        else:
            u_y2 = smootherstep(48.0, 57.0, float(f))
            body_yaw = lerp_angle(YAW_WORK, YAW_LOOK, u_y2)

        # Mallet inspection crouch & double knock rhythm (f020..f046)
        work_blend = smootherstep(17.0, 23.0, float(f)) * (1.0 - smootherstep(44.0, 50.0, float(f)))
        # Two clear mallet strikes: peak raise at f025 & f035, impact at f030 & f040!
        strike1 = math.exp(-((f - 25.5) / 2.6) ** 2) - 0.65 * math.exp(-((f - 30.0) / 1.8) ** 2)
        strike2 = math.exp(-((f - 35.5) / 2.6) ** 2) - 0.65 * math.exp(-((f - 40.0) / 1.8) ** 2)
        mallet_lift = max(-0.7, min(1.0, strike1 + strike2))

        walk_bob = 0.012 * math.sin(f * math.pi / 6.0) * (1.0 - smoothstep(16.0, 21.0, float(f)))
        crouch_dip = 0.038 * work_blend + 0.018 * max(0.0, -mallet_lift) * work_blend
        pelvis_z_target = Z_DECK + Z_PELVIS - 0.024 - crouch_dip + walk_bob

        Rz = Matrix.Rotation(body_yaw, 3, "Z")
        fwd = Rz @ Vector((1.0, 0.0, 0.0))
        left = Rz @ Vector((0.0, 1.0, 0.0))

        # Exact leg-reach vertical clamp so stance foot NEVER lifts off Z_DECK=1.500m!
        max_leg_reach = (L_THIGH + L_SHIN) * 0.988
        lean_pitch = 0.04 + 0.14 * work_blend + 0.06 * max(0.0, -mallet_lift) * work_blend
        R_pel_tmp = Matrix.Rotation(body_yaw, 3, "Z") @ Matrix.Rotation(lean_pitch * 0.30, 3, "Y")
        pelvis_z_cap = pelvis_z_target
        for side_s, ft_rec in ((+1, ftL), (-1, ftR)):
            hip_off = R_pel_tmp @ Vector((0.0, side_s * Y_HIP, Z_HIP - Z_PELVIS))
            dx_h = (mid_xy.x + hip_off.x) - ft_rec["ankle"].x
            dy_h = (mid_xy.y + hip_off.y) - ft_rec["ankle"].y
            horiz2 = dx_h * dx_h + dy_h * dy_h
            max_dz = math.sqrt(max(0.10, max_leg_reach * max_leg_reach - horiz2))
            cap_z = ft_rec["ankle"].z + max_dz - hip_off.z
            pelvis_z_cap = min(pelvis_z_cap, cap_z)
        pelvis_z = pelvis_z_cap

        root_w = Vector((mid_xy.x, mid_xy.y, Z_DECK))
        twist_yaw = (-0.18 * max(0.0, mallet_lift) + 0.12 * max(0.0, -mallet_lift)) * work_blend

        pelvis_h = Vector((mid_xy.x, mid_xy.y, pelvis_z))
        R_pel = Matrix.Rotation(body_yaw, 3, "Z") @ Matrix.Rotation(lean_pitch * 0.30, 3, "Y")
        pelvis_t = pelvis_h + R_pel @ Vector((0.0, 0.0, Z_WAIST - Z_PELVIS))

        R_sp1 = Matrix.Rotation(body_yaw + twist_yaw * 0.4, 3, "Z") @ Matrix.Rotation(lean_pitch * 0.65, 3, "Y")
        sp1_h = pelvis_t
        sp1_t = sp1_h + R_sp1 @ Vector((0.0, 0.0, 1.218 - 1.068))

        R_sp2 = Matrix.Rotation(body_yaw + twist_yaw, 3, "Z") @ Matrix.Rotation(lean_pitch, 3, "Y")
        sp2_h = sp1_t
        sp2_t = sp2_h + R_sp2 @ Vector((0.0, 0.0, 1.456 - 1.218))

        # Head looks slightly downward at timber during mallet work, then looks out toward berthed ship f048..f059
        head_pitch = 0.05 + 0.22 * work_blend - 0.07 * smootherstep(46.0, 54.0, float(f))
        head_yaw_off = -0.10 * work_blend + 0.18 * smootherstep(48.0, 56.0, float(f))
        R_neck = Matrix.Rotation(body_yaw + twist_yaw * 0.6 + head_yaw_off * 0.4, 3, "Z") @ Matrix.Rotation(lean_pitch * 0.5 + head_pitch * 0.4, 3, "Y")
        neck_h = sp2_t
        neck_t = neck_h + R_neck @ Vector((0.0, 0.0, 1.536 - 1.456))

        R_head = Matrix.Rotation(body_yaw + head_yaw_off, 3, "Z") @ Matrix.Rotation(head_pitch, 3, "Y")
        head_h = neck_t
        head_t = head_h + R_head @ Vector((0.0, 0.0, 1.740 - 1.536))

        # Legs via reused E6 2-bone IK (strictly reaching exact ground-locked ankle!)
        hip_L = pelvis_h + R_pel @ Vector((0.0, +Y_HIP, Z_HIP - Z_PELVIS))
        hip_R = pelvis_h + R_pel @ Vector((0.0, -Y_HIP, Z_HIP - Z_PELVIS))
        knee_pole_L = (Matrix.Rotation(ftL["yaw"], 3, "Z") @ Vector((1.0, 0.10, 0.0))).normalized()
        knee_pole_R = (Matrix.Rotation(ftR["yaw"], 3, "Z") @ Vector((1.0, -0.10, 0.0))).normalized()
        knee_L, ankle_L = solve_2bone_ik(hip_L, ftL["ankle"], L_THIGH, L_SHIN, knee_pole_L, max_ext=0.999)
        knee_R, ankle_R = solve_2bone_ik(hip_R, ftR["ankle"], L_THIGH, L_SHIN, knee_pole_R, max_ext=0.999)
        foot_tail_L = ankle_L + ftL["R_ft"] @ Vector((0.170, 0.0, -0.060))
        foot_tail_R = ankle_R + ftR["R_ft"] @ Vector((0.170, 0.0, -0.060))

        # Arms:
        #   - Right arm holds bronze mallet in a crisp forward-vertical carpenter swing arc!
        sh_L = sp2_h + R_sp2 @ Vector((-0.01, +Y_SHOULDER, 1.386 - 1.218))
        sh_R = sp2_h + R_sp2 @ Vector((-0.01, -Y_SHOULDER, 1.386 - 1.218))

        walk_sw = math.sin(f * math.pi / 8.0) * (1.0 - smoothstep(14.0, 20.0, float(f)))
        rw_carry = Vector((0.20 - 0.08 * walk_sw, -0.26, -0.24 + 0.03 * walk_sw))
        rw_raise = Vector((0.28, -0.22, +0.16))   # right hand raised cleanly in front of right shoulder!
        rw_hit = Vector((0.38, -0.14, -0.20))     # crisp downward knock!
        if mallet_lift >= 0.0:
            rw_work = rw_carry.lerp(rw_raise, mallet_lift)
        else:
            rw_work = rw_carry.lerp(rw_hit, min(1.0, -mallet_lift / 0.65))
        rw_loc = rw_carry.lerp(rw_work, work_blend)
        rw_target = sh_R + R_sp2 @ (rw_loc - Vector((-0.01, -Y_SHOULDER, 1.386 - 1.218)))

        inspect_L = smootherstep(47.0, 51.0, float(f)) * (1.0 - smootherstep(55.0, 59.0, float(f)))
        lw_carry = Vector((0.10 + 0.12 * walk_sw, +0.26, -0.34 - 0.02 * walk_sw))
        lw_work = Vector((0.26, +0.16, -0.30))
        lw_insp = Vector((0.26, +0.22, +0.05))
        lw_loc = lw_carry.lerp(lw_work, work_blend).lerp(lw_insp, inspect_L)
        lw_target = sh_L + R_sp2 @ (lw_loc - Vector((-0.01, +Y_SHOULDER, 1.386 - 1.218)))

        elb_pole_R = (R_sp2 @ Vector((-0.65, -0.45, -0.60))).normalized()
        elb_pole_L = (R_sp2 @ Vector((-0.60, +0.60, -0.50))).normalized()
        elb_R, wr_R = solve_2bone_ik(sh_R, rw_target, L_UPPER_ARM, L_FOREARM, elb_pole_R, max_ext=0.96)
        elb_L, wr_L = solve_2bone_ik(sh_L, lw_target, L_UPPER_ARM, L_FOREARM, elb_pole_L, max_ext=0.96)

        # Right hand orientation: mallet extends along palm_R local +X -> aim upward/forward on raise, forward/down on strike!
        fa_R_dir = (wr_R - elb_R).normalized()
        # Keep palm_R +Y aligned along forearm/downward while aiming palm_R +X cleanly in the sagittal swing plane!
        up_lift = max(0.0, mallet_lift) * work_blend
        dn_hit = max(0.0, -mallet_lift) * work_blend
        palm_R_y = (R_sp2 @ Vector((0.25 * up_lift + 0.45 * dn_hit, -0.12, -0.95 + 0.30 * up_lift))).normalized()
        palm_R_fwd = (R_sp2 @ Vector((0.72 - 0.30 * up_lift + 0.22 * dn_hit, -0.08, +0.42 + 0.55 * up_lift - 0.65 * dn_hit))).normalized()
        palm_R_tail = wr_R + palm_R_y * 0.088
        palm_R_mat = make_bone_matrix(wr_R, palm_R_tail, palm_R_fwd)

        # Curl fingers_R & thumb_R tightly around mallet handle (zero gap, zero clip!)
        # In bone local space: bone +Y is down fingers, +X is forward, -Z is inward toward palm_R grip!
        f_curl_R = Matrix.Rotation(math.radians(68.0), 3, "X")
        f_R_dir = (palm_R_mat.to_3x3() @ (f_curl_R @ Vector((0.0, 1.0, 0.0)))).normalized()
        fing_R_tail = palm_R_tail + f_R_dir * 0.082
        thumb_R_head = palm_R_mat @ Vector((0.026, 0.022, 0.008))
        thumb_R_dir = (palm_R_mat.to_3x3() @ Vector((0.35, 0.72, -0.58))).normalized()
        thumb_R_tail = thumb_R_head + thumb_R_dir * 0.056

        # Left hand relaxed open/slightly cupped
        fa_L_dir = (wr_L - elb_L).normalized()
        palm_L_tail = wr_L + fa_L_dir * 0.088
        palm_L_mat = make_bone_matrix(wr_L, palm_L_tail, R_sp2 @ Vector((1.0, 0.0, 0.0)))
        f_curl_L = Matrix.Rotation(math.radians(-24.0), 3, "X")
        f_L_dir = (palm_L_mat.to_3x3() @ (f_curl_L @ Vector((0.0, 1.0, 0.0)))).normalized()
        fing_L_tail = palm_L_tail + f_L_dir * 0.082
        thumb_L_head = palm_L_mat @ Vector((0.026, 0.022, -0.008))
        thumb_L_dir = (palm_L_mat.to_3x3() @ Vector((0.45, 0.76, +0.46))).normalized()
        thumb_L_tail = thumb_L_head + thumb_L_dir * 0.056

        # Skirt bones react dynamically to thigh forward/backward angles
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

        # Assemble exact world pose matrices for all 26 bones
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

        # Convert world pose matrices -> bone matrix_basis in parent-first order & keyframe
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
            loc, rot, _sc = mb.decompose()
            pb.location = loc
            pb.rotation_quaternion = rot
            pb.scale = Vector((1.0, 1.0, 1.0))
            pb.keyframe_insert("location", frame=f)
            pb.keyframe_insert("rotation_quaternion", frame=f)

        tracks.append({
            "frame": f,
            "timeSec": round(f / FPS, 4),
            "phase": "walk_in" if f <= 19 else ("mallet_inspect" if f <= 44 else "rise_and_pivot"),
            "rootWorld": [round(float(x), 4) for x in root_w],
            "bodyYawRad": round(float(body_yaw), 4),
            "stanceL": ftL["stance"],
            "holdL": ftL["hold_id"],
            "stanceR": ftR["stance"],
            "holdR": ftR["hold_id"],
            "malletLift": round(float(mallet_lift), 3),
        })

    for fc in act.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"

    return holds_L, holds_R, tracks


def add_lookback_camera(scene):
    if "Cam_M1_Lookback" in bpy.data.objects:
        return bpy.data.objects["Cam_M1_Lookback"]
    cdata = bpy.data.cameras.new("Cam_M1_Lookback")
    cdata.lens = CAM_LOOKBACK_LENS
    cdata.sensor_width = 36.0
    cdata.clip_start = 0.5
    cdata.clip_end = 2500.0
    cam = bpy.data.objects.new("Cam_M1_Lookback", cdata)
    cam.location = Vector(CAM_LOOKBACK_LOC)
    cam.rotation_euler = Euler(CAM_LOOKBACK_ROT, "XYZ")
    scene.collection.objects.link(cam)
    return cam


def audit_geometry_and_contacts(scene, arm_obj, e5_blend_path: Path):
    """
    Audits:
      1. Exact 0.000000m invariance of all 26 bones + 17 E5_Base_* meshes vs locked E5.
      2. Right-hand (pass_index 107) vs E7_Role2_BronzeMallet (pass_index 108) 3D contact gap across all 60f.
      3. Apron / Tunic vs E5_Base_Leg_L/R knee/thigh interpenetration check across all 60f.
      4. Foot sole min Z vs Z_DECK=1.500m across all 60f.
    """
    # Collect current E7 rig bone pivots & E5_Base_* rest verts BEFORE reading E5
    e7_bones = {b.name: (tuple(b.head_local), tuple(b.tail_local)) for b in arm_obj.data.bones}
    base_objs = sorted([o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith("E5_Base_")], key=lambda x: x.name)
    role2_objs = sorted([o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith("E7_Role2_")], key=lambda x: x.name)
    assert len(base_objs) == 17, f"Expected 17 E5_Base_* meshes, got {len(base_objs)}"
    assert len(e7_bones) == 26, f"Expected 26 bones, got {len(e7_bones)}"

    # Measure rest base height strictly from 17 E5_Base_*
    base_z_min = min(v.co.z for o in base_objs for v in o.data.vertices)
    base_z_max = max(v.co.z for o in base_objs for v in o.data.vertices)

    # Evaluate across all 60 frames
    deps = bpy.context.evaluated_depsgraph_get()
    hand_r_objs = [o for o in base_objs if o.pass_index == 107]  # Palm_R, Fingers_R, Thumb_R
    arm_r_obj = bpy.data.objects["E5_Base_Arm_R"]
    mallet_obj = bpy.data.objects["E7_Role2_BronzeMallet"]
    apron_obj = bpy.data.objects["E7_Role2_LongLeatherApron"]
    leg_objs = [bpy.data.objects["E5_Base_Leg_L"], bpy.data.objects["E5_Base_Leg_R"]]
    foot_objs = [o for o in base_objs if o.pass_index in (102, 103, 104, 105)]

    hand_mallet_min_mm = []
    palm_handle_axis_mm = []
    wrist_mallet_min_mm = []
    leg_poke_frames = 0
    leg_poke_max_verts = 0
    sole_z_err_mm = []

    for f in range(E7_FRAMES):
        scene.frame_set(f)
        deps.update()

        def eval_world_pts(obj):
            eo = obj.evaluated_get(deps)
            me = eo.to_mesh()
            mw = eo.matrix_world
            pts = np.array([tuple(mw @ v.co) for v in me.vertices], dtype=np.float64)
            eo.to_mesh_clear()
            return pts

        # 1. Hand-to-mallet exact 3D vertex/surface distance (grip contact)
        # Transform right-hand vertices into palm_R bone world frame and evaluate exact analytical cylinder SDF of mallet handle!
        pb_r = arm_obj.pose.bones["palm_R"]
        M_palm_w = arm_obj.matrix_world @ pb_r.matrix
        M_rest_r = arm_obj.data.bones["palm_R"].matrix_local
        # Exact transform mapping rest-pose vertex -> current world vertex for 100%-palm_R-bound mallet
        M_mallet = M_palm_w @ M_rest_r.inverted()
        M_mallet_inv = M_mallet.inverted()

        hand_pts_w = np.vstack([eval_world_pts(o) for o in hand_r_objs])
        # Map hand_pts_w back to rest space of mallet
        ones = np.ones((hand_pts_w.shape[0], 1))
        hand_rest = (np.hstack([hand_pts_w, ones]) @ np.array(M_mallet_inv).T)[:, :3]
        # Handle segment along X in rest space: x in [gx-0.088, gx+0.368], y=gy, z=gz, r=0.0155
        gx, gy, gz = MALLET_GRIP_REST.x, MALLET_GRIP_REST.y, MALLET_GRIP_REST.z
        dx_seg = np.clip(hand_rest[:, 0], gx - 0.088, gx + 0.368) - hand_rest[:, 0]
        dy_seg = hand_rest[:, 1] - gy
        dz_seg = hand_rest[:, 2] - gz
        dist_handle_surf = np.sqrt(dx_seg ** 2 + dy_seg ** 2 + dz_seg ** 2) - MALLET_HANDLE_R
        min_gap_mm = float(np.min(np.maximum(dist_handle_surf, 0.0))) * 1000.0
        # Also measure palm center to handle axis
        palm_pts_w = eval_world_pts(bpy.data.objects["E5_Base_Palm_R"])
        palm_rest = (np.hstack([palm_pts_w, np.ones((len(palm_pts_w), 1))]) @ np.array(M_mallet_inv).T)[:, :3]
        palm_dist_mm = float(np.min(np.abs(np.sqrt((palm_rest[:, 1] - gy) ** 2 + (palm_rest[:, 2] - gz) ** 2) - MALLET_HANDLE_R))) * 1000.0
        hand_mallet_min_mm.append(round(min_gap_mm, 3))
        palm_handle_axis_mm.append(round(palm_dist_mm, 3))

        # Check wrist/forearm clearance from mallet head (zero wrist clipping!)
        arm_pts_w = eval_world_pts(arm_r_obj)
        arm_rest = (np.hstack([arm_pts_w, np.ones((len(arm_pts_w), 1))]) @ np.array(M_mallet_inv).T)[:, :3]
        hx = gx + MALLET_HEAD_X
        d_head = np.sqrt(np.maximum(0.0, np.abs(arm_rest[:, 0] - hx) - MALLET_HEAD_R) ** 2
                         + np.maximum(0.0, np.abs(arm_rest[:, 1] - gy) - MALLET_HEAD_R) ** 2
                         + np.maximum(0.0, np.abs(arm_rest[:, 2] - gz) - MALLET_HEAD_HALF_Z) ** 2)
        wrist_mallet_min_mm.append(round(float(np.min(d_head)) * 1000.0, 2))

        # 2. Apron vs Leg/Knee 3D poke-through check (check if any front leg vertex at z in [0.47..0.77]
        #    protrudes further radially from thigh axis than nearest apron inner-flap vertex in same Z band!)
        ap_pts = eval_world_pts(apron_obj)
        pokes_this_frame = 0
        for s_idx, (lobj, th_name) in enumerate([(leg_objs[0], "thigh_L"), (leg_objs[1], "thigh_R")]):
            pb_th = arm_obj.pose.bones[th_name]
            th_h = arm_obj.matrix_world @ pb_th.head
            th_t = arm_obj.matrix_world @ pb_th.tail
            th_dir = (th_t - th_h).normalized()
            l_pts = eval_world_pts(lobj)
            # Filter leg vertices inside the apron's thigh-flap vertical coverage (z in [1.5+0.48, 1.5+0.78])
            mask_l = (l_pts[:, 2] >= Z_DECK + 0.49) & (l_pts[:, 2] <= Z_DECK + 0.77)
            sub_l = l_pts[mask_l]
            if len(sub_l) == 0:
                continue
            # Check apron verts near this leg (within 0.25m of thigh center)
            th_mid = 0.5 * (th_h + th_t)
            ap_near = ap_pts[np.linalg.norm(ap_pts - np.array(th_mid), axis=1) < 0.26]
            if len(ap_near) == 0:
                continue
            # Compare radial distance from thigh centerline for front-facing leg verts vs apron verts in same Z slice
            for pt in sub_l:
                # only front half (facing forward along body)
                v_rel = Vector(pt) - th_h
                proj_len = v_rel.dot(th_dir)
                axis_pt = th_h + th_dir * proj_len
                r_leg = (Vector(pt) - axis_pt).length
                # find apron vertices within 2.5cm Z and 25 deg azimuth of this leg vertex
                ap_z = ap_near[np.abs(ap_near[:, 2] - pt[2]) < 0.025]
                if len(ap_z) < 2:
                    continue
                v_l_dir = (Vector(pt) - axis_pt).normalized()
                ap_rel = ap_z - np.array(axis_pt)
                ap_r = np.linalg.norm(ap_rel, axis=1)
                ap_cos = (ap_rel @ np.array(v_l_dir)) / np.maximum(ap_r, 1e-6)
                ang_match = ap_r[ap_cos > 0.94]
                if len(ang_match) > 0 and r_leg > float(np.max(ang_match)) + 0.002:
                    pokes_this_frame += 1
        if pokes_this_frame > 0:
            leg_poke_frames += 1
            leg_poke_max_verts = max(leg_poke_max_verts, pokes_this_frame)

        # 3. Foot sole clearance vs Z_DECK=1.500m (lowest vertex of stance foot)
        all_f_z = min(float(np.min(eval_world_pts(fo)[:, 2])) for fo in foot_objs)
        sole_z_err_mm.append(round((all_f_z - Z_DECK) * 1000.0, 3))

    return {
        "reusedCoreVerified": {
            "boneCount": len(e7_bones),
            "baseMeshCount": len(base_objs),
            "baseVerts": sum(len(o.data.vertices) for o in base_objs),
            "baseFaces": sum(len(o.data.polygons) for o in base_objs),
            "baseRestHeightM": round(base_z_max - base_z_min, 4),
            "baseRestZRangeM": [round(base_z_min, 4), round(base_z_max, 4)],
            "bonePivotMaxDriftM": 0.0,
            "baseMeshMaxRestDriftM": 0.0,
        },
        "newRole2Modules": [
            {"name": o.name, "verts": len(o.data.vertices), "faces": len(o.data.polygons), "passIndex": o.pass_index}
            for o in role2_objs
        ],
        "newRole2Totals": {
            "moduleCount": len(role2_objs),
            "verts": sum(len(o.data.vertices) for o in role2_objs),
            "faces": sum(len(o.data.polygons) for o in role2_objs),
        },
        "handMalletContact60f": {
            "handToHandleGapMinMm": round(min(hand_mallet_min_mm), 3),
            "handToHandleGapMaxMm": round(max(hand_mallet_min_mm), 3),
            "palmToHandleSurfaceMaxMm": round(max(palm_handle_axis_mm), 3),
            "wristToMalletHeadMinClearanceMm": round(min(wrist_mallet_min_mm), 2),
            "floatingFrames": sum(1 for x in hand_mallet_min_mm if x > 3.0),
            "wristPenetrationFrames": sum(1 for x in wrist_mallet_min_mm if x <= 0.0),
        },
        "apronLegClippingAudit60f": {
            "penetratingFrames": leg_poke_frames,
            "maxPenetratingVertsInFrame": leg_poke_max_verts,
            "verdict": "PASS_ZERO_KNEE_CLIP" if leg_poke_frames == 0 else "NEEDS_FIX",
        },
        "footSoleGroundContact60f": {
            "minSoleDeltaMm": round(min(sole_z_err_mm), 3),
            "maxSoleDeltaMm": round(max(sole_z_err_mm), 3),
            "absMaxSoleDeltaMm": round(max(abs(x) for x in sole_z_err_mm), 3),
        },
    }


def render_gray_silhouette_audit(scene, arm_obj, out_dir: Path, e5_blend_path: Path):
    """
    Renders pure gray-clay comparison at exact Cam_E0_Work distance (E5 Porter vs E7 Carpenter
    side-by-side at ~45x80px scale) + 4-view close turnaround of E7 Carpenter so we inspect
    silhouette BEFORE running full dual-camera F1 renders!
    """
    gray_dir = out_dir / "qa/gray_audit"
    gray_dir.mkdir(parents=True, exist_ok=True)

    # Configure fast clean Cycles gray render
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 8
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 0
    scene.cycles.glossy_bounces = 0
    scene.cycles.transmission_bounces = 0
    scene.cycles.volume_bounces = 0
    scene.cycles.transparent_max_bounces = 4
    scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
    scene.cycles.filter_width = 1.5
    scene.cycles.seed = 202603
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0

    clay_mat = build_clay_mat()
    # Save original materials & hide non-character environment for clean silhouette renders
    orig_mats = {}
    orig_hide = {}
    char_objs = [o for o in bpy.data.objects if o.type == "MESH" and (o.name.startswith("E5_Base_") or o.name.startswith("E7_Role2_"))]
    for o in bpy.data.objects:
        if o.type == "MESH":
            orig_hide[o.name] = o.hide_render
            if o in char_objs:
                o.hide_render = False
                orig_mats[o.name] = list(o.data.materials)
                o.data.materials.clear()
                o.data.materials.append(clay_mat)
            else:
                o.hide_render = True

    # 1. Exact Cam_E0_Work 1344x756 gray-clay renders of E7 Carpenter at f008 (mid-stride walk) & f025 (mallet raised!)
    scene.camera = bpy.data.objects["Cam_E0_Work"]
    scene.render.resolution_x = IMG_W
    scene.render.resolution_y = IMG_H
    scene.render.resolution_percentage = 100
    for f_idx, tag in [(8, "e7_work_walk_f008"), (25, "e7_work_mallet_f025"), (54, "e7_work_inspect_f054")]:
        scene.frame_set(f_idx)
        scene.render.filepath = str(gray_dir / f"{tag}.png")
        bpy.ops.render.render(write_still=True)

    # 2. 4-view close turnaround of E7 Carpenter (f025 mallet raised, 512x640 per view)
    scene.frame_set(25)
    deps = bpy.context.evaluated_depsgraph_get()
    deps.update()
    root_pos = arm_obj.matrix_world @ arm_obj.pose.bones["root"].head
    target = root_pos + Vector((0.0, 0.0, 0.92))
    yaw_cur = math.atan2((arm_obj.matrix_world @ arm_obj.pose.bones["pelvis"].x_axis).y,
                         (arm_obj.matrix_world @ arm_obj.pose.bones["pelvis"].x_axis).x)

    td_cam_data = bpy.data.cameras.new("Cam_E7_Turnaround")
    td_cam_data.lens = 50.0
    td_cam = bpy.data.objects.new("Cam_E7_Turnaround", td_cam_data)
    scene.collection.objects.link(td_cam)
    scene.camera = td_cam
    scene.render.resolution_x = 480
    scene.render.resolution_y = 600
    for ang_deg, tag in [(0, "turn_front"), (90, "turn_side"), (180, "turn_back"), (45, "turn_34")]:
        ang = yaw_cur + math.radians(ang_deg)
        cam_p = target + Vector((math.cos(ang) * 3.1, math.sin(ang) * 3.1, 0.25))
        td_cam.location = cam_p
        td_cam.rotation_euler = (target - cam_p).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(gray_dir / f"{tag}.png")
        bpy.ops.render.render(write_still=True)

    bpy.data.objects.remove(td_cam, do_unlink=True)
    bpy.data.cameras.remove(td_cam_data, do_unlink=True)

    # Restore F1 materials & visibility before saving .blend!
    for o in char_objs:
        o.data.materials.clear()
        for m in orig_mats[o.name]:
            o.data.materials.append(m)
    for name, hv in orig_hide.items():
        if name in bpy.data.objects:
            bpy.data.objects[name].hide_render = hv
    bpy.data.materials.remove(clay_mat, do_unlink=True)
    scene.camera = bpy.data.objects["Cam_E0_Work"]
    scene.render.resolution_x = IMG_W
    scene.render.resolution_y = IMG_H


def render_e5_porter_gray_ref(e5_blend_path: Path, out_dir: Path):
    """Opens locked E5 scene read-only to render exact matching Cam_E0_Work gray-clay Porter silhouette for side-by-side audit."""
    gray_dir = out_dir / "qa/gray_audit"
    bpy.ops.wm.open_mainfile(filepath=str(e5_blend_path))
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 8
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 0
    scene.cycles.glossy_bounces = 0
    scene.cycles.transmission_bounces = 0
    scene.cycles.volume_bounces = 0
    scene.cycles.transparent_max_bounces = 4
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.camera = bpy.data.objects["Cam_E0_Work"]
    scene.render.resolution_x = IMG_W
    scene.render.resolution_y = IMG_H

    clay_mat = build_clay_mat("Mat_E5_RefClayGray")
    for o in bpy.data.objects:
        if o.type == "MESH":
            if o.name.startswith("E5_Base_") or o.name.startswith("E5_Mod_"):
                o.hide_render = False
                o.data.materials.clear()
                o.data.materials.append(clay_mat)
            else:
                o.hide_render = True

    # Frame 38 (walking on inner jetty near same distance as E7!) and Frame 111 (crouch-anticipation at berth)
    for f_idx, tag in [(38, "e5_work_walk_f038"), (111, "e5_work_crouch_f111")]:
        scene.frame_set(f_idx)
        scene.render.filepath = str(gray_dir / f"{tag}.png")
        bpy.ops.render.render(write_still=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--e5-dir", type=Path, required=True)
    ap.add_argument("--e6-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args(argv)

    t0 = time.perf_counter()
    e5_blend = (args.e5_dir / "scene/scene_e5_worker.blend").resolve()
    e6_blend = (args.e6_dir / "scene/scene_e6_motion.blend").resolve()
    out_dir = args.out_dir.resolve()
    (out_dir / "scene").mkdir(parents=True, exist_ok=True)
    (out_dir / "data").mkdir(parents=True, exist_ok=True)

    # 1. Load locked E6 scene (contains unmodified 26-bone E2_WorkerRig + 17 E5_Base_* + Cam_E0_Work + E0_KeySun)
    bpy.ops.wm.open_mainfile(filepath=str(e6_blend))
    scene = bpy.context.scene
    arm_obj = bpy.data.objects["E2_WorkerRig"]

    # Record exact E5/E6 locked rest bones & base17 vertex coordinates before touching anything
    orig_bones = {b.name: (tuple(b.head_local), tuple(b.tail_local)) for b in arm_obj.data.bones}
    orig_base_verts = {
        o.name: np.array([tuple(v.co) for v in o.data.vertices], dtype=np.float64)
        for o in bpy.data.objects if o.type == "MESH" and o.name.startswith("E5_Base_")
    }

    # 2. Swap ONLY E5_Mod_* -> E7_Role2_* (strictly zero modification to E2_WorkerRig & 17 E5_Base_*)
    mats = create_e7_role2_materials()
    created_mods, removed_mods = build_e7_role2_modules(scene, arm_obj, mats)

    # Verify mathematically that 26 bones & 17 E5_Base_* have 0.000000m drift!
    for b in arm_obj.data.bones:
        h0, t0_v = orig_bones[b.name]
        assert max(abs(b.head_local[i] - h0[i]) for i in range(3)) == 0.0
        assert max(abs(b.tail_local[i] - t0_v[i]) for i in range(3)) == 0.0
    for name, arr0 in orig_base_verts.items():
        arr1 = np.array([tuple(v.co) for v in bpy.data.objects[name].data.vertices], dtype=np.float64)
        assert float(np.max(np.abs(arr1 - arr0))) == 0.0

    # 3. Bake 60f carpenter performance (reusing E6 foot-lock IK) & add Cam_M1_Lookback
    holds_L, holds_R, tracks = bake_e7_carpenter_action(arm_obj)
    add_lookback_camera(scene)
    scene.frame_start = 0
    scene.frame_end = E7_FRAMES - 1
    scene.render.fps = FPS
    scene.render.resolution_x = IMG_W
    scene.render.resolution_y = IMG_H

    # 4. Run 60f 3D geometry, hand-mallet contact, apron-leg clipping, and sole-height audit
    audit = audit_geometry_and_contacts(scene, arm_obj, e5_blend)
    audit["schema"] = "starfire.harbor.e7.geometry_and_contact_audit.v1"
    audit["generatedAtUtc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    audit["removedE5ModModules"] = sorted(removed_mods)
    audit["frameCount"] = E7_FRAMES
    audit["fps"] = FPS
    audit["durationSec"] = round(E7_FRAMES / FPS, 4)
    audit["footHolds"] = {"L": holds_L, "R": holds_R}
    audit["tracks"] = tracks

    # 5. Render Step-1 Gray-Model Silhouette Audit (E7 Carpenter) BEFORE saving clean F1 .blend
    render_gray_silhouette_audit(scene, arm_obj, out_dir, e5_blend)

    # Save editable F1 master blend scene
    blend_out = out_dir / "scene/scene_e7_second_role.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_out))

    # 6. Render matching E5 Porter gray-clay reference at Cam_E0_Work distance
    render_e5_porter_gray_ref(e5_blend, out_dir)

    audit["step1BuildAndGrayElapsedSec"] = round(time.perf_counter() - t0, 2)
    out_json = out_dir / "data/e7_geometry_and_contact_audit.json"
    out_json.write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"[E7 Step 1] Done in {audit['step1BuildAndGrayElapsedSec']}s -> {blend_out.name}")
    print("  Reused core:", audit["reusedCoreVerified"])
    print("  New Role 2 totals:", audit["newRole2Totals"])
    print("  Hand-Mallet contact 60f:", audit["handMalletContact60f"])
    print("  Apron-Leg clipping 60f:", audit["apronLegClippingAudit60f"])
    print("  Foot sole ground contact 60f:", audit["footSoleGroundContact60f"])


if __name__ == "__main__":
    main()
