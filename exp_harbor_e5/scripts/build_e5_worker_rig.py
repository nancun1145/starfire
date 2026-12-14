#!/usr/bin/env python3
"""
exp_harbor_e5 / scripts / build_e5_worker_rig.py
Runs inside Blender 4.0.2 (zero hardcoded machine paths):
  blender --background --python-exit-code 1 --python exp_harbor_e5/scripts/build_e5_worker_rig.py -- \
    --e2-blend /path/to/exp_harbor_e2/scene/scene_e2.blend \
    --out-dir exp_harbor_e5 \
    --render-turntable

Replaces ONLY the 24 E2_Worker_* meshes inside scene_e2.blend while keeping:
  - IDENTICAL 26-bone E2_WorkerRig armature & baked 240f E2_WorkerRigAction (0.0000 mm kinematic drift!)
  - IDENTICAL 1.7400 m standing height (Z in [0.0000, 1.7400] m)
  - IDENTICAL joint pivots, foot sole contact footprint (pass_index 102..105),
    and inner palm contact planes (y_in = +-0.202 m, pass_index 106/107)
  - IDENTICAL ship, crate, Cam_E0_Work, and E0_KeySun

Architecture:
  A. Reusable Anatomical Body Base (E5_Base_*):
     Torso (trapezius/pectorals/waist/pelvis), Head (brow/cheek/jaw/nose/ears),
     HairBeard (clamped <= 1.7400m), Arm_L/R (deltoid/bicep/olecranon elbow/forearm),
     Palm_L/R + 4-Finger_L/R + Thumb_L/R (exact inner plane + sculpted knuckles & digits),
     Leg_L/R (quad/patella knee/gastrocnemius calf/ankle), Foot_L/R Heel & Forefoot
     (exact E2 split sole + 3D leather Bronze Age sandal straps).
  B. 6 Independently Swappable Garment Modules (E5_Mod_*):
     1. E5_Mod_TunicUpper       - V-slit coarse flax bodice with waist blousing
     2. E5_Mod_SleeveCuffs_L/R  - Rolled-up linen cuffs with terracotta border exposing elbows
     3. E5_Mod_ShoulderCloth    - Asymmetric madder-terracotta dock porter load-cloth
     4. E5_Mod_BeltAndPouch     - Layered dark-leather cinch belt + bronze buckle + rear hip pouch/cord
     5. E5_Mod_TunicHem         - Tailored hip-hugging split knee-length hem (eliminates E2/E3 cone!)
     6. E5_Mod_WorkApron        - Heavy weathered rawhide/canvas dockside wrap apron
  C. Character F1 Analytical Painterly Shader (matching E3 eval_f1_painterly_core):
     Single SUN_DIR = [+0.55127, -0.52120, +0.65150], warm key vs cool sky bounce,
     Narkowicz ACES, zero per-frame texture swim, 3 selectable shader modes:
     - "f1_painterly"      (production Character F1 oil shading)
     - "silhouette_clay"   (neutral matte clay for unbiased silhouette comparison)
     - "fail_bright_chalk" (deliberate failure example: flat over-bright chalk tunic + waxy skin)
"""
import argparse
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

# Exact E2 kinematic constants (NEVER ALTERED!)
Z_SOLE = 0.000
Z_ANKLE = 0.085
Z_KNEE = 0.492
Z_HIP = 0.918
Y_HIP = 0.095
Z_PELVIS = 0.938
Z_WAIST = 1.068
Z_SHOULDER = 1.386
Y_SHOULDER = 0.212
Z_NECK = 1.456
Z_HEAD = 1.536
Z_CROWN = 1.7400

L_UPPER_ARM = 0.296
L_FOREARM = 0.262
L_PALM = 0.088
L_FINGERS = 0.082
L_THUMB = 0.056
T_FINGERS = 0.018

REST_SHOULDER_L = Vector((-0.01, +Y_SHOULDER, Z_SHOULDER))
REST_ELBOW_L = Vector((-0.02, +Y_SHOULDER + 0.042, Z_SHOULDER - L_UPPER_ARM))
REST_WRIST_L = Vector((0.00, +Y_SHOULDER + 0.060, Z_SHOULDER - L_UPPER_ARM - L_FOREARM))
REST_KNUCKLE_L = REST_WRIST_L + Vector((0.0, 0.0, -L_PALM))
REST_FINGERTIP_L = REST_KNUCKLE_L + Vector((0.0, 0.0, -L_FINGERS))
REST_THUMB_BASE_L = REST_WRIST_L + Vector((+0.026, -0.008, -0.022))
REST_THUMB_TIP_L = REST_THUMB_BASE_L + Vector((+0.022, -0.010, -L_THUMB))

REST_SHOULDER_R = Vector((-0.01, -Y_SHOULDER, Z_SHOULDER))
REST_ELBOW_R = Vector((-0.02, -Y_SHOULDER - 0.042, Z_SHOULDER - L_UPPER_ARM))
REST_WRIST_R = Vector((0.00, -Y_SHOULDER - 0.060, Z_SHOULDER - L_UPPER_ARM - L_FOREARM))
REST_KNUCKLE_R = REST_WRIST_R + Vector((0.0, 0.0, -L_PALM))
REST_FINGERTIP_R = REST_KNUCKLE_R + Vector((0.0, 0.0, -L_FINGERS))
REST_THUMB_BASE_R = REST_WRIST_R + Vector((+0.026, +0.008, -0.022))
REST_THUMB_TIP_R = REST_THUMB_BASE_R + Vector((+0.022, +0.010, -L_THUMB))

# Exact E3 / plate_v1 single key sun vector (from receiver toward sun)
SUN_DIR = (0.551270, -0.521200, 0.651500)
_opp_v = Vector((-SUN_DIR[0], -SUN_DIR[1], 0.55)).normalized()
OPP_SUN_DIR = (float(_opp_v.x), float(_opp_v.y), float(_opp_v.z))

# Module registry for clean downstream documentation & swapping
REUSABLE_BASE_PREFIX = "E5_Base_"
SWAPPABLE_MOD_PREFIX = "E5_Mod_"


def smoothstep(e0: float, e1: float, x: float) -> float:
    if abs(e1 - e0) < 1e-8:
        return 1.0 if x >= e1 else 0.0
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def build_loft_bm(rings, closed_caps=(True, True)):
    bm = bmesh.new()
    n_seg = len(rings[0])
    v_rings = [[bm.verts.new(p) for p in ring] for ring in rings]
    for r_idx in range(len(v_rings) - 1):
        r0 = v_rings[r_idx]
        r1 = v_rings[r_idx + 1]
        for i in range(n_seg):
            j = (i + 1) % n_seg
            try:
                bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
            except ValueError:
                pass
    if closed_caps[0] and len(v_rings[0]) >= 3:
        c0 = sum((v.co for v in v_rings[0]), Vector()) / n_seg
        vc0 = bm.verts.new(c0)
        for i in range(n_seg):
            j = (i + 1) % n_seg
            try:
                bm.faces.new((vc0, v_rings[0][j], v_rings[0][i]))
            except ValueError:
                pass
    if closed_caps[1] and len(v_rings[-1]) >= 3:
        c1 = sum((v.co for v in v_rings[-1]), Vector()) / n_seg
        vc1 = bm.verts.new(c1)
        for i in range(n_seg):
            j = (i + 1) % n_seg
            try:
                bm.faces.new((vc1, v_rings[-1][i], v_rings[-1][j]))
            except ValueError:
                pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def append_bm(dst_bm, src_bm, mat_index=0):
    tmp_m = bpy.data.meshes.new("_tmp_append")
    src_bm.normal_update()
    src_bm.to_mesh(tmp_m)
    src_bm.free()
    prev = set(dst_bm.faces)
    dst_bm.from_mesh(tmp_m)
    bpy.data.meshes.remove(tmp_m)
    for f in dst_bm.faces:
        if f not in prev:
            f.material_index = mat_index


# =============================================================================
# CHARACTER F1 ANALYTICAL PAINTERLY SHADER (FAITHFUL TO E3 eval_f1_painterly_core)
# =============================================================================
def _math(nt, op, a=None, b=None, clamp=False):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = op
    n.use_clamp = clamp
    if a is not None:
        if isinstance(a, (int, float)):
            n.inputs[0].default_value = float(a)
        else:
            nt.links.new(a, n.inputs[0])
    if b is not None:
        if isinstance(b, (int, float)):
            n.inputs[1].default_value = float(b)
        else:
            nt.links.new(b, n.inputs[1])
    return n.outputs[0]


def _vmath(nt, op, a=None, b=None, scale=None):
    n = nt.nodes.new("ShaderNodeVectorMath")
    n.operation = op
    if a is not None:
        if isinstance(a, (tuple, list)):
            n.inputs[0].default_value = tuple(float(x) for x in a)
        else:
            nt.links.new(a, n.inputs[0])
    if b is not None:
        if isinstance(b, (tuple, list)):
            n.inputs[1].default_value = tuple(float(x) for x in b)
        else:
            nt.links.new(b, n.inputs[1])
    if scale is not None:
        if isinstance(scale, (int, float)):
            n.inputs["Scale"].default_value = float(scale)
        else:
            nt.links.new(scale, n.inputs["Scale"])
    return n.outputs["Value"] if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else n.outputs["Vector"]


def _mix_rgb(nt, fac, c1, c2, blend="MIX", clamp=False):
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = "RGBA"
    n.blend_type = blend
    n.clamp_factor = True
    n.clamp_result = clamp
    if isinstance(fac, (int, float)):
        n.inputs["Factor"].default_value = float(fac)
    else:
        nt.links.new(fac, n.inputs["Factor"])
    if isinstance(c1, (tuple, list)):
        n.inputs["A"].default_value = (float(c1[0]), float(c1[1]), float(c1[2]), 1.0)
    else:
        nt.links.new(c1, n.inputs["A"])
    if isinstance(c2, (tuple, list)):
        n.inputs["B"].default_value = (float(c2[0]), float(c2[1]), float(c2[2]), 1.0)
    else:
        nt.links.new(c2, n.inputs["B"])
    return n.outputs["Result"]


def _smoothstep(nt, e0, e1, x):
    n = nt.nodes.new("ShaderNodeMapRange")
    n.interpolation_type = "SMOOTHSTEP"
    n.clamp = True
    n.inputs["From Min"].default_value = float(e0)
    n.inputs["From Max"].default_value = float(e1)
    n.inputs["To Min"].default_value = 0.0
    n.inputs["To Max"].default_value = 1.0
    nt.links.new(x, n.inputs["Value"])
    return n.outputs["Result"]


def _mix_f(nt, fac, a, b):
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = "FLOAT"
    n.clamp_factor = True
    if isinstance(fac, (int, float)):
        n.inputs["Factor"].default_value = float(fac)
    else:
        nt.links.new(fac, n.inputs["Factor"])
    if isinstance(a, (int, float)):
        n.inputs["A"].default_value = float(a)
    else:
        nt.links.new(a, n.inputs["A"])
    if isinstance(b, (int, float)):
        n.inputs["B"].default_value = float(b)
    else:
        nt.links.new(b, n.inputs["B"])
    return n.outputs["Result"]


def _aces_narkowicz(nt, col_rgb):
    # Exact E3 Narkowicz ACES curve: (x*(2.51*x+0.03)) / (x*(2.43*x+0.59)+0.14)
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(col_rgb, sep.inputs["Color"])
    comb = nt.nodes.new("ShaderNodeCombineColor")
    for ch_in, ch_out in (("Red", "Red"), ("Green", "Green"), ("Blue", "Blue")):
        x = _math(nt, "MAXIMUM", sep.outputs[ch_in], 0.0)
        num = _math(nt, "MULTIPLY", x, _math(nt, "ADD", _math(nt, "MULTIPLY", x, 2.51), 0.03))
        den = _math(nt, "ADD", _math(nt, "MULTIPLY", x, _math(nt, "ADD", _math(nt, "MULTIPLY", x, 2.43), 0.59)), 0.14)
        res = _math(nt, "DIVIDE", num, den, clamp=True)
        nt.links.new(res, comb.inputs[ch_out])
    return comb.outputs["Color"]


def build_e5_f1_material(
    name: str,
    base_rgb_lin: tuple,
    rough: float = 0.86,
    cloth_mask: float = 0.0,
    metal: float = 0.0,
    skin_mode: bool = False,
    exposure: float = 0.76,
    mottle_scale: float = 18.0,
    mottle_amp: float = 0.10,
    bump_strength: float = 0.0,
    bump_scale: float = 32.0,
    z_grad_range: tuple = None,
    z_grad_mults: tuple = (0.86, 1.04),
    clay_mode: bool = False,
    unshaded_flat_chalk: bool = False,
):
    """
    Exact E3-compatible Character F1 analytical Emission shader in Blender Cycles.
    All variation is anchored in Object (rest-pose) coordinates -> 0.0 temporal swim/flicker!
    """
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    n_geom = nt.nodes.new("ShaderNodeNewGeometry")
    n_tc = nt.nodes.new("ShaderNodeTexCoord")
    n_out = nt.nodes.new("ShaderNodeOutputMaterial")
    n_em = nt.nodes.new("ShaderNodeEmission")
    n_em.inputs["Strength"].default_value = 1.0
    nt.links.new(n_em.outputs["Emission"], n_out.inputs["Surface"])

    # Object-space rest-pose coordinates (zero temporal swimming during animation!)
    obj_co = n_tc.outputs["Object"]
    sep_co = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(obj_co, sep_co.inputs["Vector"])

    # Optional tactile painterly bump (linen weave / leather grain / cloth folds)
    n_world = n_geom.outputs["Normal"]
    if bump_strength > 1e-4 and not clay_mode and not unshaded_flat_chalk:
        n_bn = nt.nodes.new("ShaderNodeTexNoise")
        n_bn.inputs["Scale"].default_value = float(bump_scale)
        n_bn.inputs["Detail"].default_value = 4.0
        n_bn.inputs["Roughness"].default_value = 0.62
        nt.links.new(obj_co, n_bn.inputs["Vector"])
        n_bump = nt.nodes.new("ShaderNodeBump")
        n_bump.inputs["Strength"].default_value = float(bump_strength)
        n_bump.inputs["Distance"].default_value = 0.014
        nt.links.new(n_bn.outputs["Fac"], n_bump.inputs["Height"])
        nt.links.new(n_world, n_bump.inputs["Normal"])
        n_world = n_bump.outputs["Normal"]

    # Painted pigment albedo with subtle oil-paint mottling (rest-space anchored!)
    if clay_mode:
        painted_albedo = (0.28, 0.27, 0.25)
    elif unshaded_flat_chalk:
        painted_albedo = base_rgb_lin
    else:
        n_mottle = nt.nodes.new("ShaderNodeTexNoise")
        n_mottle.inputs["Scale"].default_value = float(mottle_scale)
        n_mottle.inputs["Detail"].default_value = 4.5
        n_mottle.inputs["Roughness"].default_value = 0.60
        nt.links.new(obj_co, n_mottle.inputs["Vector"])
        # Warm-to-cool brush pigment variation around base_rgb_lin
        c_dark = tuple(max(0.0, c * (1.0 - mottle_amp)) for c in base_rgb_lin)
        c_warm = tuple(min(1.0, c * (1.0 + mottle_amp * k)) for c, k in zip(base_rgb_lin, (1.06, 1.00, 0.90)))
        painted_albedo = _mix_rgb(nt, n_mottle.outputs["Fac"], c_dark, c_warm)

        # Optional vertical height wear / salt-spray / sun-tan grounding gradient
        if z_grad_range is not None:
            zg_fac = _smoothstep(nt, z_grad_range[0], z_grad_range[1], sep_co.outputs["Z"])
            zg_mul = _mix_f(nt, zg_fac, z_grad_mults[0], z_grad_mults[1])
            zg_col = _mix_rgb(nt, 1.0, (0, 0, 0), (1, 1, 1))
            comb_g = nt.nodes.new("ShaderNodeCombineColor")
            nt.links.new(zg_mul, comb_g.inputs["Red"])
            nt.links.new(zg_mul, comb_g.inputs["Green"])
            nt.links.new(zg_mul, comb_g.inputs["Blue"])
            painted_albedo = _mix_rgb(nt, 1.0, painted_albedo, comb_g.outputs["Color"], blend="MULTIPLY")

    # Exact E3 F1 analytical lighting core (single E0_KeySun!)
    sun_color = (1.0, 0.90, 0.72)
    sun_intensity = 1.92
    sky_color = (0.56, 0.68, 0.74)
    ground_color = (0.34, 0.29, 0.21)  # warm sunlit timber deck bounce
    amb_intensity = 0.80

    ndl_raw = _vmath(nt, "DOT_PRODUCT", n_world, SUN_DIR)
    ndl_pos = _math(nt, "MAXIMUM", ndl_raw, 0.0)

    # 3-plane oil value grouping
    t_mid = _smoothstep(nt, -0.10, 0.32, ndl_raw)
    t_high = _smoothstep(nt, 0.46, 0.86, ndl_raw)
    grouped_diff = _math(nt, "ADD", _math(nt, "MULTIPLY", t_mid, 0.58), _math(nt, "MULTIPLY", t_high, 0.42))
    base_diff = _mix_f(nt, 0.76, ndl_pos, grouped_diff)

    cloth_wrap = _math(nt, "DIVIDE", _math(nt, "ADD", ndl_raw, 0.24), 1.24, clamp=True)
    c_mid = _smoothstep(nt, -0.20, 0.32, ndl_raw)
    c_hi = _smoothstep(nt, 0.40, 0.88, ndl_raw)
    cloth_grp = _math(nt, "ADD", _math(nt, "MULTIPLY", c_mid, 0.64), _math(nt, "MULTIPLY", c_hi, 0.36))
    cloth_diff = _mix_f(nt, 0.72, _math(nt, "MULTIPLY", cloth_wrap, 0.94), cloth_grp)

    if unshaded_flat_chalk:
        # Deliberate failure example: naive smooth Lambert without painterly grouping or cool/warm bounce
        diff_plane = ndl_pos
    else:
        diff_plane = _mix_f(nt, cloth_mask, base_diff, cloth_diff)

    # Hemisphere ambient + cool/warm shadow relief
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(n_world, sep_n.inputs["Vector"])
    hemi = _math(nt, "ADD", _math(nt, "MULTIPLY", sep_n.outputs["Z"], 0.5), 0.5, clamp=True)
    amb_col = _mix_rgb(nt, hemi, ground_color, sky_color)
    amb_light = _mix_rgb(nt, 1.0, amb_col, (amb_intensity, amb_intensity, amb_intensity), blend="MULTIPLY")

    shadow_mask = _math(nt, "SUBTRACT", 1.0, t_mid, clamp=True)
    opp_dot = _math(nt, "MAXIMUM", _math(nt, "MINIMUM", _vmath(nt, "DOT_PRODUCT", n_world, OPP_SUN_DIR), 1.0), -1.0)
    opp_fac = _math(nt, "ADD", 0.5, _math(nt, "MULTIPLY", opp_dot, 0.5))
    shadow_relief = _mix_f(nt, opp_fac, 0.76, 1.12)
    shadow_tint = _mix_rgb(nt, _math(nt, "MULTIPLY", shadow_mask, 0.44), (1.0, 1.0, 1.0), (0.84, 0.93, 1.03))

    # Warm oil-paint subsurface terminator band on working skin (replaces waxy CG grey-pink terminator!)
    if skin_mode and not clay_mode and not unshaded_flat_chalk:
        term_band = _math(nt, "MULTIPLY", _smoothstep(nt, -0.22, 0.14, ndl_raw), _math(nt, "SUBTRACT", 1.0, _smoothstep(nt, 0.14, 0.52, ndl_raw)))
        lit_glaze = _mix_rgb(nt, _math(nt, "MULTIPLY", t_mid, 0.55), (1.0, 1.0, 1.0), (1.09, 1.00, 0.88))
        lit_glaze = _mix_rgb(nt, _math(nt, "MULTIPLY", term_band, 0.42), lit_glaze, (1.18, 0.82, 0.64))
    else:
        lit_glaze = _mix_rgb(nt, _math(nt, "MULTIPLY", t_mid, 0.55), (1.0, 1.0, 1.0), (1.07, 1.01, 0.91))

    # Controlled material-constrained GGX specular (matte cloth, subtle oiled skin, metallic bronze)
    gold_mask = 1.0 if metal > 0.5 else 0.0
    wood_or_skin_mask = max(0.0, 1.0 - cloth_mask - gold_mask)
    eff_rough = max(0.22, min(0.96, rough * (0.62 if gold_mask > 0.5 else 1.0)))
    if cloth_mask > 0.5:
        eff_rough = 0.96
    spec_gain = (0.13 if skin_mode else 0.08) * wood_or_skin_mask + 0.02 * cloth_mask + 0.82 * gold_mask
    if unshaded_flat_chalk:
        spec_gain = 0.48 if skin_mode else 0.12  # deliberately glossy plastic skin for failure demo!
        eff_rough = 0.36 if skin_mode else 0.72

    v_dir = n_geom.outputs["Incoming"]
    h_vec = _vmath(nt, "NORMALIZE", _vmath(nt, "ADD", v_dir, SUN_DIR))
    ndh = _math(nt, "MAXIMUM", _vmath(nt, "DOT_PRODUCT", n_world, h_vec), 0.0)
    ndv = _math(nt, "MAXIMUM", _vmath(nt, "DOT_PRODUCT", n_world, v_dir), 0.0)
    a2 = eff_rough * eff_rough
    a4 = a2 * a2
    denom_d = _math(nt, "ADD", _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", ndh, ndh), a4 - 1.0), 1.0)
    ggx_d = _math(nt, "DIVIDE", a4, _math(nt, "MAXIMUM", _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", denom_d, denom_d), math.pi), 1e-4))
    ggx_g = _math(nt, "DIVIDE", 1.0, _math(nt, "MAXIMUM", _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", _math(nt, "MAXIMUM", ndl_raw, 0.12), _math(nt, "MAXIMUM", ndv, 0.15)), 4.0), 0.25))
    lobe = _math(nt, "MINIMUM", _math(nt, "MULTIPLY", ggx_d, ggx_g), 3.5)
    spec_gate = _smoothstep(nt, 0.02, 0.22, ndl_raw)
    spec_scalar = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", lobe, spec_gain), _math(nt, "MULTIPLY", spec_gate, ndl_pos))
    spec_tint = (0.95, 0.80, 0.56) if gold_mask > 0.5 else ((0.06, 0.045, 0.035) if skin_mode else (0.03, 0.03, 0.03))
    sun_spec = _mix_rgb(nt, 1.0, spec_tint, _mix_rgb(nt, 1.0, (1, 1, 1), (1, 1, 1)), blend="MULTIPLY")
    comb_sp = nt.nodes.new("ShaderNodeCombineColor")
    nt.links.new(spec_scalar, comb_sp.inputs["Red"])
    nt.links.new(spec_scalar, comb_sp.inputs["Green"])
    nt.links.new(spec_scalar, comb_sp.inputs["Blue"])
    sun_spec = _mix_rgb(nt, 1.0, spec_tint, comb_sp.outputs["Color"], blend="MULTIPLY")

    # Combine ambient + bounce + sun diffuse + sun spec
    amb_base = _mix_rgb(nt, 1.0, painted_albedo, amb_light, blend="MULTIPLY")
    rel_fac = _mix_f(nt, shadow_mask, 1.0, shadow_relief)
    comb_rf = nt.nodes.new("ShaderNodeCombineColor")
    nt.links.new(rel_fac, comb_rf.inputs["Red"])
    nt.links.new(rel_fac, comb_rf.inputs["Green"])
    nt.links.new(rel_fac, comb_rf.inputs["Blue"])
    amb_term = _mix_rgb(nt, 1.0, _mix_rgb(nt, 1.0, amb_base, comb_rf.outputs["Color"], blend="MULTIPLY"), shadow_tint, blend="MULTIPLY")

    # Non-crushed cool-emerald harbor shadow bounce
    sb_fac = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", shadow_mask, shadow_relief), 1.0 - 0.6 * cloth_mask)
    comb_sb = nt.nodes.new("ShaderNodeCombineColor")
    nt.links.new(_math(nt, "MULTIPLY", sb_fac, 0.014), comb_sb.inputs["Red"])
    nt.links.new(_math(nt, "MULTIPLY", sb_fac, 0.019), comb_sb.inputs["Green"])
    nt.links.new(_math(nt, "MULTIPLY", sb_fac, 0.016), comb_sb.inputs["Blue"])

    comb_df = nt.nodes.new("ShaderNodeCombineColor")
    df_scaled = _math(nt, "MULTIPLY", diff_plane, 1.0 - 0.85 * metal)
    nt.links.new(df_scaled, comb_df.inputs["Red"])
    nt.links.new(df_scaled, comb_df.inputs["Green"])
    nt.links.new(df_scaled, comb_df.inputs["Blue"])
    sun_diff = _mix_rgb(nt, 1.0, _mix_rgb(nt, 1.0, painted_albedo, comb_df.outputs["Color"], blend="MULTIPLY"), lit_glaze, blend="MULTIPLY")
    sun_col_scaled = tuple(c * sun_intensity for c in sun_color)
    sun_total = _mix_rgb(nt, 1.0, _mix_rgb(nt, 1.0, sun_diff, sun_spec, blend="ADD"), sun_col_scaled, blend="MULTIPLY")

    col = _mix_rgb(nt, 1.0, _mix_rgb(nt, 1.0, amb_term, comb_sb.outputs["Color"], blend="ADD"), sun_total, blend="ADD")
    col_exp = _mix_rgb(nt, 1.0, col, (exposure, exposure, exposure), blend="MULTIPLY")
    col_aces = _aces_narkowicz(nt, col_exp)
    nt.links.new(col_aces, n_em.inputs["Color"])
    return mat


def create_e5_material_set(shading_mode: str = "f1_painterly"):
    """
    Create the full E5 Character F1 palette calibrated directly to plate_v1 Style E oil art.
    shading_mode in {"f1_painterly", "silhouette_clay", "fail_bright_chalk"}.
    """
    is_clay = (shading_mode == "silhouette_clay")
    is_fail = (shading_mode == "fail_bright_chalk")

    if is_fail:
        # Failure demonstration: flat bright chalk white linen + waxy shiny pink skin (jumps out!)
        return {
            "skin": build_e5_f1_material("Mat_E5_Skin", (0.42, 0.25, 0.17), rough=0.38, skin_mode=True, exposure=0.92, unshaded_flat_chalk=True),
            "hair": build_e5_f1_material("Mat_E5_Hair", (0.045, 0.032, 0.025), rough=0.80, exposure=0.85, unshaded_flat_chalk=True),
            "linen": build_e5_f1_material("Mat_E5_LinenRaw", (0.58, 0.54, 0.46), rough=0.80, cloth_mask=1.0, exposure=0.98, unshaded_flat_chalk=True),
            "apron": build_e5_f1_material("Mat_E5_WorkApron", (0.46, 0.42, 0.35), rough=0.80, cloth_mask=0.8, exposure=0.95, unshaded_flat_chalk=True),
            "terracotta": build_e5_f1_material("Mat_E5_TerracottaCloth", (0.48, 0.18, 0.10), rough=0.82, cloth_mask=1.0, exposure=0.95, unshaded_flat_chalk=True),
            "indigo_trim": build_e5_f1_material("Mat_E5_IndigoTrim", (0.45, 0.16, 0.08), rough=0.82, cloth_mask=1.0, exposure=0.95, unshaded_flat_chalk=True),
            "leather": build_e5_f1_material("Mat_E5_Leather", (0.14, 0.08, 0.045), rough=0.45, exposure=0.90, unshaded_flat_chalk=True),
            "sole": build_e5_f1_material("Mat_E5_SandalSole", (0.09, 0.055, 0.032), rough=0.70, exposure=0.85, unshaded_flat_chalk=True),
            "bronze": build_e5_f1_material("Mat_E5_Bronze", (0.55, 0.38, 0.16), rough=0.32, metal=0.85, exposure=0.92, unshaded_flat_chalk=True),
            "rope": build_e5_f1_material("Mat_E5_Rope", (0.36, 0.28, 0.18), rough=0.82, cloth_mask=0.8, exposure=0.92, unshaded_flat_chalk=True),
        }

    return {
        # Sun-tanned Mediterranean dockworker skin with warm burnt-sienna oil terminator
        "skin": build_e5_f1_material(
            "Mat_E5_Skin", (0.245, 0.128, 0.070),
            rough=0.76, skin_mode=True, exposure=0.76,
            mottle_scale=16.0, mottle_amp=0.07, bump_strength=0.04, bump_scale=28.0,
            z_grad_range=(0.12, 1.65), z_grad_mults=(0.90, 1.03), clay_mode=is_clay,
        ),
        # Rich dark sepia-umber hair & beard (never dead flat black)
        "hair": build_e5_f1_material(
            "Mat_E5_Hair", (0.036, 0.023, 0.015),
            rough=0.88, exposure=0.82,
            mottle_scale=26.0, mottle_amp=0.14, bump_strength=0.22, bump_scale=44.0,
            clay_mode=is_clay,
        ),
        # Unbleached warm coarse flax linen (NO bright chalk-white sticker!)
        "linen": build_e5_f1_material(
            "Mat_E5_LinenRaw", (0.205, 0.160, 0.108),
            rough=0.96, cloth_mask=1.0, exposure=0.74,
            mottle_scale=22.0, mottle_amp=0.12, bump_strength=0.34, bump_scale=42.0,
            z_grad_range=(0.56, 1.38), z_grad_mults=(0.84, 1.04), clay_mode=is_clay,
        ),
        # Weathered tobacco-ochre rawhide/canvas dockside work apron (anchors lower hips to oak deck!)
        "apron": build_e5_f1_material(
            "Mat_E5_WorkApron", (0.128, 0.082, 0.046),
            rough=0.86, cloth_mask=0.65, exposure=0.78,
            mottle_scale=18.0, mottle_amp=0.14, bump_strength=0.28, bump_scale=34.0,
            z_grad_range=(0.62, 1.04), z_grad_mults=(0.82, 1.05), clay_mode=is_clay,
        ),
        # Madder-terracotta woven shoulder load-cloth & cuff accent (echoes stone quay terracotta jars!)
        "terracotta": build_e5_f1_material(
            "Mat_E5_TerracottaCloth", (0.225, 0.076, 0.038),
            rough=0.94, cloth_mask=1.0, exposure=0.76,
            mottle_scale=24.0, mottle_amp=0.13, bump_strength=0.30, bump_scale=40.0,
            clay_mode=is_clay,
        ),
        # Muted Mediterranean indigo-umber woven tunic hem border (ties harmoniously to river tones!)
        "indigo_trim": build_e5_f1_material(
            "Mat_E5_IndigoTrim", (0.062, 0.076, 0.086),
            rough=0.94, cloth_mask=1.0, exposure=0.78,
            mottle_scale=26.0, mottle_amp=0.10, bump_strength=0.24, bump_scale=40.0,
            clay_mode=is_clay,
        ),
        # Dark chestnut weathered leather belt, pouch & sandal straps
        "leather": build_e5_f1_material(
            "Mat_E5_Leather", (0.068, 0.040, 0.022),
            rough=0.76, exposure=0.80,
            mottle_scale=20.0, mottle_amp=0.12, bump_strength=0.16, bump_scale=36.0,
            clay_mode=is_clay,
        ),
        # Wet-worn dark hide sandal sole
        "sole": build_e5_f1_material(
            "Mat_E5_SandalSole", (0.052, 0.032, 0.019),
            rough=0.88, exposure=0.80,
            mottle_scale=24.0, mottle_amp=0.08, clay_mode=is_clay,
        ),
        # Aged cast bronze waist buckle
        "bronze": build_e5_f1_material(
            "Mat_E5_Bronze", (0.44, 0.28, 0.10),
            rough=0.38, metal=0.85, exposure=0.82,
            mottle_scale=30.0, mottle_amp=0.10, clay_mode=is_clay,
        ),
        # Coiled hemp docking rope at belt
        "rope": build_e5_f1_material(
            "Mat_E5_Rope", (0.195, 0.145, 0.088),
            rough=0.92, cloth_mask=0.85, exposure=0.76,
            mottle_scale=36.0, mottle_amp=0.14, bump_strength=0.32, bump_scale=52.0,
            clay_mode=is_clay,
        ),
    }


# =============================================================================
# SCULPTED ANATOMY BASE + 6 MODULAR GARMENT BUILDERS (EXACT E2_WorkerRig BIND!)
# =============================================================================
def replace_worker_with_e5_modular(
    scene,
    shading_mode: str = "f1_painterly",
    enable_modules: dict = None,
):
    """
    Replaces all E2_Worker_* meshes inside the loaded scene_e2.blend with E5_Base_* + E5_Mod_*
    bound strictly to the EXISTING, UNMODIFIED E2_WorkerRig (26 bones, baked f0..239 action).
    """
    if enable_modules is None:
        enable_modules = {
            "tunic_upper": True,
            "sleeve_cuffs": True,
            "shoulder_cloth": True,
            "belt_pouch": True,
            "tunic_hem": True,
            "work_apron": True,
        }

    arm_obj = bpy.data.objects["E2_WorkerRig"]
    col = scene.collection

    # Purge old E2_Worker_* meshes ONLY (never touch E2_WorkerRig, ship, crate, static scene, cam, sun!)
    for obj in list(bpy.data.objects):
        if obj.type == "MESH" and (obj.name.startswith("E2_Worker_") or obj.name.startswith("E5_")):
            bpy.data.objects.remove(obj, do_unlink=True)

    mats = create_e5_material_set(shading_mode=shading_mode)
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
    # A1. E5_Base_Torso: Sculpted Athletic Porter Torso (Broad Shoulders / Lean Waist / Solid Hips)
    # -------------------------------------------------------------------------
    # (z, rx_front, rx_back, ry_half, x_off, chest_pinch, glute_lift)
    torso_slices = [
        (0.835, 0.112, 0.128, 0.158, -0.005),
        (0.895, 0.118, 0.138, 0.174, -0.006),  # glute & hip prominence
        (0.955, 0.114, 0.122, 0.166, -0.002),  # iliac crest
        (1.025, 0.104, 0.104, 0.146,  0.002),  # lean cinched waist
        (1.095, 0.112, 0.108, 0.154,  0.006),  # lower ribs
        (1.185, 0.128, 0.118, 0.178,  0.010),  # lats widening
        (1.275, 0.144, 0.128, 0.210,  0.012),  # muscular chest / pectorals
        (1.355, 0.136, 0.124, 0.228,  0.006),  # broad shoulder / clavicle shelf
        (1.405, 0.108, 0.106, 0.192, -0.002),  # angled trapezius slope
        (1.448, 0.082, 0.084, 0.124, -0.004),  # upper trapezius into neck
        (1.488, 0.064, 0.066, 0.070, -0.002),  # sturdy muscular neck base
        (1.535, 0.059, 0.060, 0.062,  0.003),  # mid neck
        (1.572, 0.058, 0.058, 0.060,  0.005),  # neck into skull base
    ]
    t_rings = []
    for z, rxf, rxb, ry, xoff in torso_slices:
        ring = []
        for i in range(24):
            a = 2.0 * math.pi * i / 24
            ca, sa = math.cos(a), math.sin(a)
            rx = rxf if ca >= 0 else rxb
            # Subtle pectoral shelf / spine groove sculpting
            pect = 0.006 * math.exp(-((z - 1.295) / 0.065) ** 2) * max(0.0, ca) * (abs(sa) ** 0.5)
            spine_g = -0.005 * math.exp(-((z - 1.22) / 0.16) ** 2) * max(0.0, -ca) * (1.0 - abs(sa)) ** 2
            ring.append(Vector((xoff + (rx + pect + spine_g) * ca, ry * sa, z)))
        t_rings.append(ring)
    torso_obj = create_mesh_obj("E5_Base_Torso", build_loft_bm(t_rings), [mats["skin"]], pass_index=101)

    def torso_weights(co):
        z = co.z
        if z < 0.975:
            t = smoothstep(0.875, 1.015, z)
            return [("pelvis", 1.0 - t), ("spine_lower", t)]
        elif z < 1.235:
            t = smoothstep(1.055, 1.255, z)
            return [("spine_lower", 1.0 - t), ("spine_upper", t)]
        elif z < 1.455:
            t = smoothstep(1.375, 1.495, z)
            return [("spine_upper", 1.0 - t), ("neck", t)]
        t = smoothstep(1.495, 1.560, z)
        return [("neck", 1.0 - t), ("head", t)]

    bind_to_rig(torso_obj, torso_weights)

    # -------------------------------------------------------------------------
    # A2. E5_Base_Head & E5_Base_HairBeard (Classical Sculpted Head + Single Unified Beard, STRICTLY <= 1.7400 m!)
    # -------------------------------------------------------------------------
    bm_h = bmesh.new()
    bmesh.ops.create_uvsphere(bm_h, u_segments=24, v_segments=18, radius=1.0)
    hc = Vector((0.010, 0.0, 1.625))
    for v in bm_h.verts:
        p = v.co.copy()
        x, y, z = p.x * 0.102, p.y * 0.084, p.z * 0.107
        # Brow ridge & cheekbone plane
        if p.x > 0.35 and 0.10 < p.z < 0.42:
            x += 0.006 * math.sin((p.z - 0.10) / 0.32 * math.pi)
        # Sculpted angular masculine jawline
        if p.z < -0.05:
            tj = smoothstep(-0.05, -0.92, p.z)
            y *= (1.0 - 0.28 * tj)
            if p.x > 0.15:
                x += 0.016 * smoothstep(-0.45, -0.88, p.z)
        pt = hc + Vector((x, y, z))
        pt.z = min(pt.z, Z_CROWN - 0.008)
        v.co = pt
    # Slim aquiline nose bridge
    ret_n = bmesh.ops.create_uvsphere(bm_h, u_segments=10, v_segments=8, radius=1.0)
    for v in ret_n["verts"]:
        v.co = Vector((0.112 + v.co.x * 0.015, v.co.y * 0.011, 1.616 + v.co.z * 0.022))
    # Distinct ears
    for sy in (+1, -1):
        ret_e = bmesh.ops.create_uvsphere(bm_h, u_segments=8, v_segments=6, radius=1.0)
        for v in ret_e["verts"]:
            v.co = Vector((0.000 + v.co.x * 0.016, sy * (0.084 + v.co.y * 0.010), 1.617 + v.co.z * 0.025))
    bmesh.ops.recalc_face_normals(bm_h, faces=bm_h.faces)
    head_obj = create_mesh_obj("E5_Base_Head", bm_h, [mats["skin"]], pass_index=101)
    bind_to_rig(head_obj, lambda co: [("head", 1.0)])

    # Unified wavy dark Mediterranean hair + continuous sculpted full beard (NO separate round balls; strictly <= 1.7400 m!)
    bm_hr = bmesh.new()
    ret_hc = bmesh.ops.create_uvsphere(bm_hr, u_segments=24, v_segments=16, radius=1.0)
    for v in ret_hc["verts"]:
        p = v.co.copy()
        wave = 0.004 * math.sin(9.0 * math.atan2(p.y, p.x) + 5.0 * p.z)
        x, y, z = p.x * (0.115 + wave), p.y * (0.095 + wave), p.z * 0.103
        # Recede hairline cleanly across face front
        if p.x > 0.10 and p.z < 0.44:
            rec = smoothstep(0.44, -0.35, p.z) * smoothstep(0.10, 0.85, p.x)
            x -= 0.066 * rec
            z += 0.042 * rec
        # Fuller nape hair tuck at back of head
        if p.x < -0.25 and p.z < 0.0:
            x -= 0.008 * smoothstep(0.0, -0.75, p.z)
        pt = Vector((-0.006, 0.0, 1.637)) + Vector((x, y, z))
        pt.z = min(pt.z, Z_CROWN)
        v.co = pt
    # Continuous sculpted jawline beard shell conforming cleanly to lower face (single smooth loft!)
    beard_rings = []
    for bz, cx, rxf, ry in (
        (1.592, 0.032, 0.072, 0.080),
        (1.572, 0.048, 0.070, 0.074),
        (1.548, 0.058, 0.064, 0.064),
        (1.522, 0.064, 0.052, 0.046),
        (1.506, 0.062, 0.032, 0.026),
    ):
        pts = []
        for i in range(18):
            a = -math.radians(108.0) + (2.0 * math.radians(108.0)) * i / 17.0
            pts.append(Vector((cx + rxf * math.cos(a), ry * math.sin(a), bz)))
        # Close smoothly across back of jaw inside head
        pts.append(Vector((cx - 0.025, ry * 0.55, bz)))
        pts.append(Vector((cx - 0.025, -ry * 0.55, bz)))
        beard_rings.append(pts)
    append_bm(bm_hr, build_loft_bm(beard_rings, (True, True)), mat_index=0)
    bmesh.ops.recalc_face_normals(bm_hr, faces=bm_hr.faces)
    hair_obj = create_mesh_obj("E5_Base_HairBeard", bm_hr, [mats["hair"]], pass_index=101)
    bind_to_rig(hair_obj, lambda co: [("head", 1.0)])

    # -------------------------------------------------------------------------
    # A3. E5_Base_Arm_L/R + Articulated Sculpted Palm / 4-Fingers / Thumb (pass_index 106/107)
    # -------------------------------------------------------------------------
    for side in (+1, -1):
        sname = "L" if side > 0 else "R"
        hand_pid = 106 if side > 0 else 107
        s0 = REST_SHOULDER_L if side > 0 else REST_SHOULDER_R
        e0 = REST_ELBOW_L if side > 0 else REST_ELBOW_R
        w0 = REST_WRIST_L if side > 0 else REST_WRIST_R
        k0 = REST_KNUCKLE_L if side > 0 else REST_KNUCKLE_R
        ft0 = REST_FINGERTIP_L if side > 0 else REST_FINGERTIP_R
        tb0 = REST_THUMB_BASE_L if side > 0 else REST_THUMB_BASE_R
        tt0 = REST_THUMB_TIP_L if side > 0 else REST_THUMB_TIP_R

        # Sculpted anatomical arm stations: deltoid cap -> bicep/tricep -> crisp olecranon elbow -> muscular forearm -> seamless wrist overlap
        arm_stations = [
            (0, -0.14, 0.058, 0.056, 0.056, 0.050),
            (0,  0.02, 0.068, 0.066, 0.068, 0.056),  # prominent deltoid cap
            (0,  0.22, 0.062, 0.062, 0.060, 0.052),  # deltoid insertion
            (0,  0.48, 0.060, 0.058, 0.052, 0.048),  # bicep / tricep fullness
            (0,  0.76, 0.050, 0.048, 0.045, 0.043),  # lower upper-arm taper
            (0,  0.96, 0.042, 0.050, 0.042, 0.040),  # elbow pinch + olecranon bony point
            (1,  0.08, 0.049, 0.048, 0.046, 0.042),  # proximal forearm
            (1,  0.26, 0.054, 0.050, 0.048, 0.044),  # brachioradialis muscular swell
            (1,  0.54, 0.044, 0.041, 0.039, 0.036),  # mid forearm taper
            (1,  0.80, 0.034, 0.032, 0.028, 0.026),  # distal tendon taper
            (1,  0.96, 0.031, 0.029, 0.023, 0.021),  # wrist bone
            (1,  1.04, 0.028, 0.026, 0.018, 0.016),  # +1 cm seamless tuck into palm
        ]
        arings = []
        for seg, t, rxf, rxb, ryo, ryi in arm_stations:
            c = s0.lerp(e0, t) if seg == 0 else e0.lerp(w0, t)
            pts = []
            for i in range(18):
                a = 2.0 * math.pi * i / 18
                ca, sa = math.cos(a), math.sin(a)
                rx = rxf if ca >= 0 else rxb
                ry = ryo if (sa * side) >= 0 else ryi
                pts.append(Vector((c.x + rx * ca, c.y + ry * sa, c.z)))
            arings.append(pts)
        arm_m = create_mesh_obj(f"E5_Base_Arm_{sname}", build_loft_bm(arings), [mats["skin"]], pass_index=101)

        def arm_weights(co, _s0=s0, _e0=e0, _sn=sname):
            z = co.z
            u_n, f_n = f"upper_arm_{_sn}", f"forearm_{_sn}"
            if z > _s0.z - 0.02:
                t = smoothstep(_s0.z + 0.04, _s0.z - 0.06, z)
                return [("spine_upper", 1.0 - t), (u_n, t)]
            elif z > _e0.z - 0.04:
                t = smoothstep(_e0.z + 0.045, _e0.z - 0.045, z)
                return [(u_n, 1.0 - t), (f_n, t)]
            return [(f_n, 1.0)]

        bind_to_rig(arm_m, arm_weights)

        # Articulated Sculpted Palm: EXACT flat inner contact plane at y_in = c.y - side * 0.012!
        palm_rings = []
        for frac, hx, hy_in, hy_out, knuck in (
            (-0.04, 0.030, 0.011, 0.013, 0.000),
            ( 0.28, 0.040, 0.012, 0.016, 0.002),
            ( 0.72, 0.042, 0.012, 0.015, 0.003),
            ( 1.00, 0.040, 0.011, 0.015, 0.005),
        ):
            c = w0.lerp(k0, frac)
            y_in = c.y - side * hy_in
            y_out = c.y + side * (hy_out + knuck)
            pts = [
                Vector((c.x - hx * 0.85, y_in, c.z)),
                Vector((c.x + hx * 0.88, y_in, c.z)),
                Vector((c.x + hx * 1.04, c.y + side * 0.002, c.z)),
                Vector((c.x + hx * 0.82, y_out, c.z)),
                Vector((c.x + hx * 0.25, y_out + side * 0.002, c.z)),
                Vector((c.x - hx * 0.25, y_out + side * 0.002, c.z)),
                Vector((c.x - hx * 0.82, y_out, c.z)),
                Vector((c.x - hx * 1.02, c.y + side * 0.001, c.z)),
            ]
            if side < 0:
                pts = list(reversed(pts))
            palm_rings.append(pts)
        palm_obj = create_mesh_obj(f"E5_Base_Palm_{sname}", build_loft_bm(palm_rings), [mats["skin"]], pass_index=hand_pid, smooth=True)
        bind_to_rig(palm_obj, lambda co, _sn=sname: [(f"palm_{_sn}", 1.0)])

        # 4 Individually Sculpted Articulated Working Fingers
        bm_fg = bmesh.new()
        finger_specs = [
            (+0.027, 0.0086, 0.94),
            (+0.009, 0.0090, 1.00),
            (-0.009, 0.0085, 0.95),
            (-0.026, 0.0074, 0.81),
        ]
        for x_off, hw, l_sc in finger_specs:
            frings = []
            for frac, rad_sc, out_bump in ((0.00, 1.02, 0.001), (0.42, 0.96, 0.002), (0.76, 0.86, 0.001), (1.00, 0.64, 0.000)):
                c = k0.lerp(ft0, frac * l_sc)
                hy = 0.5 * T_FINGERS * rad_sc
                rx = hw * rad_sc
                pts = []
                for i in range(10):
                    a = 2.0 * math.pi * i / 10
                    ca, sa = math.cos(a), math.sin(a)
                    y_off = hy * sa
                    if sa * side > 0:
                        y_off += side * out_bump * abs(sa)
                    pts.append(Vector((c.x + x_off + rx * ca, c.y + y_off, c.z)))
                frings.append(pts)
            append_bm(bm_fg, build_loft_bm(frings), mat_index=0)
        fingers_obj = create_mesh_obj(f"E5_Base_Fingers_{sname}", bm_fg, [mats["skin"]], pass_index=hand_pid, smooth=True)
        bind_to_rig(fingers_obj, lambda co, _sn=sname: [(f"fingers_{_sn}", 1.0)])

        # Sculpted Opposable Working Thumb
        trings = []
        for frac, rad in ((0.00, 0.0120), (0.45, 0.0108), (0.78, 0.0094), (1.00, 0.0070)):
            c = tb0.lerp(tt0, frac)
            pts = [Vector((c.x + rad * math.cos(2 * math.pi * i / 10), c.y + rad * math.sin(2 * math.pi * i / 10), c.z)) for i in range(10)]
            trings.append(pts)
        thumb_obj = create_mesh_obj(f"E5_Base_Thumb_{sname}", build_loft_bm(trings), [mats["skin"]], pass_index=hand_pid, smooth=True)
        bind_to_rig(thumb_obj, lambda co, _sn=sname: [(f"thumb_{_sn}", 1.0)])

    # -------------------------------------------------------------------------
    # A4. E5_Base_Leg_L/R + Split Heel/Forefoot Sandals (EXACT E2 sole footprint + 3D leather straps!)
    # -------------------------------------------------------------------------
    for side in (+1, -1):
        sname = "L" if side > 0 else "R"
        cy = side * Y_HIP
        heel_pid = 102 if side > 0 else 104
        fore_pid = 103 if side > 0 else 105

        leg_slices = [
            (0.945, 0.088, 0.096, 0.090, 0.082, -0.004),
            (0.830, 0.090, 0.092, 0.086, 0.078,  0.003),
            (0.695, 0.082, 0.078, 0.076, 0.070,  0.007),
            (0.565, 0.066, 0.060, 0.060, 0.058,  0.009),
            (0.495, 0.064, 0.050, 0.056, 0.054,  0.012),
            (0.435, 0.054, 0.058, 0.056, 0.054,  0.002),
            (0.355, 0.054, 0.076, 0.065, 0.060, -0.006),
            (0.255, 0.046, 0.060, 0.052, 0.049, -0.005),
            (0.160, 0.038, 0.042, 0.036, 0.035, -0.002),
            (0.095, 0.042, 0.044, 0.040, 0.038,  0.000),
            (0.082, 0.041, 0.043, 0.038, 0.037,  0.000),
        ]
        lrings = []
        for z, rxf, rxb, ryo, ryi, xoff in leg_slices:
            ring = []
            for i in range(20):
                a = 2.0 * math.pi * i / 20
                ca, sa = math.cos(a), math.sin(a)
                rx = rxf if ca >= 0 else rxb
                ry = ryo if (sa * side) >= 0 else ryi
                ring.append(Vector((xoff + rx * ca, cy + ry * sa, z)))
            lrings.append(ring)
        leg_obj = create_mesh_obj(f"E5_Base_Leg_{sname}", build_loft_bm(lrings), [mats["skin"]], pass_index=101)

        def leg_weights(co, _sn=sname):
            z = co.z
            t_n, s_n = f"thigh_{_sn}", f"shin_{_sn}"
            if z > Z_KNEE + 0.05:
                return [(t_n, 1.0)]
            elif z > Z_KNEE - 0.05:
                t = smoothstep(Z_KNEE + 0.05, Z_KNEE - 0.05, z)
                return [(t_n, 1.0 - t), (s_n, t)]
            return [(s_n, 1.0)]

        bind_to_rig(leg_obj, leg_weights)

        def build_foot_segment(seg_name, sole_prof, foot_prof, strap_specs, pid):
            bm_seg = bmesh.new()
            s_rings = []
            for fx, hy, zb, zt in sole_prof:
                pts = [
                    Vector((fx, cy - hy * 0.85, zb)),
                    Vector((fx, cy - hy * 0.30, zb)),
                    Vector((fx, cy + hy * 0.30, zb)),
                    Vector((fx, cy + hy * 0.85, zb)),
                    Vector((fx, cy + hy * 1.00, zb + 0.35 * (zt - zb))),
                    Vector((fx, cy + hy * 0.96, zt)),
                    Vector((fx, cy + hy * 0.40, zt)),
                    Vector((fx, cy - hy * 0.40, zt)),
                    Vector((fx, cy - hy * 0.96, zt)),
                    Vector((fx, cy - hy * 1.00, zb + 0.35 * (zt - zb))),
                ]
                s_rings.append(pts)
            append_bm(bm_seg, build_loft_bm(s_rings, (True, True)), mat_index=0)

            f_rings = []
            for fx, hy, zb, zt in foot_prof:
                zc = 0.5 * (zb + zt)
                hz = 0.5 * (zt - zb)
                pts = []
                for i in range(12):
                    a = 2.0 * math.pi * i / 12
                    ca, sa = math.cos(a), math.sin(a)
                    zz = zc + hz * sa
                    if sa < 0:
                        zz = zb + (zz - zb) * 0.30
                    pts.append(Vector((fx, cy + hy * ca, zz)))
                f_rings.append(pts)
            append_bm(bm_seg, build_loft_bm(f_rings, (True, True)), mat_index=1)

            for fx0, fx1, hy_s, zb_s, zt_s in strap_specs:
                st_rings = []
                for fx in (fx0, fx1):
                    zc = 0.5 * (zb_s + zt_s)
                    hz = 0.5 * (zt_s - zb_s)
                    pts = []
                    for i in range(12):
                        a = 2.0 * math.pi * i / 12
                        ca, sa = math.cos(a), math.sin(a)
                        zz = max(zb_s, zc + hz * sa)
                        pts.append(Vector((fx, cy + hy_s * ca, zz)))
                    st_rings.append(pts)
                append_bm(bm_seg, build_loft_bm(st_rings, (True, True)), mat_index=2)

            obj = create_mesh_obj(seg_name, bm_seg, [mats["sole"], mats["skin"], mats["leather"]], pass_index=pid, smooth=False)
            bind_to_rig(obj, lambda co, _sn=sname: [(f"foot_{_sn}", 1.0)])
            return obj

        heel_sole_prof = [(-0.062, 0.039, 0.000, 0.020), (-0.020, 0.045, 0.000, 0.020), (+0.020, 0.045, 0.000, 0.020), (+0.060, 0.046, 0.000, 0.020)]
        heel_foot_prof = [(-0.056, 0.036, 0.019, 0.072), (-0.010, 0.041, 0.019, 0.088), (+0.030, 0.042, 0.019, 0.082), (+0.060, 0.043, 0.019, 0.070)]
        heel_straps = [(-0.050, -0.026, 0.043, 0.020, 0.068), (+0.012, +0.038, 0.047, 0.020, 0.085)]
        build_foot_segment(f"E5_Base_Foot_{sname}_Heel", heel_sole_prof, heel_foot_prof, heel_straps, heel_pid)

        fore_sole_prof = [(+0.060, 0.046, 0.000, 0.020), (+0.115, 0.051, 0.000, 0.020), (+0.165, 0.050, 0.000, 0.020), (+0.188, 0.044, 0.005, 0.022), (+0.204, 0.034, 0.011, 0.024)]
        fore_foot_prof = [(+0.060, 0.043, 0.019, 0.070), (+0.110, 0.046, 0.019, 0.058), (+0.160, 0.046, 0.019, 0.046), (+0.196, 0.034, 0.022, 0.038)]
        fore_straps = [(+0.085, +0.112, 0.051, 0.020, 0.063), (+0.140, +0.162, 0.050, 0.020, 0.050)]
        build_foot_segment(f"E5_Base_Foot_{sname}_Forefoot", fore_sole_prof, fore_foot_prof, fore_straps, fore_pid)

    # Helper: exact parametric outer surface of E5_Mod_TunicUpper so ShoulderCloth hugs it cleanly with ZERO clipping!
    bodice_slices = [
        (1.015, 0.120, 0.118, 0.160,  0.002, 0.006),
        (1.078, 0.138, 0.132, 0.182,  0.006, 0.011),
        (1.148, 0.142, 0.134, 0.186,  0.009, 0.010),
        (1.235, 0.152, 0.138, 0.206,  0.012, 0.008),
        (1.325, 0.156, 0.140, 0.236,  0.010, 0.007),
        (1.395, 0.132, 0.126, 0.232,  0.002, 0.005),  # wraps smoothly across full clavicle/deltoid shoulder cap!
        (1.440, 0.098, 0.098, 0.164, -0.003, 0.003),  # gentle trapezius slope
        (1.464, 0.078, 0.080, 0.096, -0.004, 0.001),  # neat collar base around neck
    ]

    def eval_bodice_pt(z_q, a, extra_r=0.0):
        if z_q <= bodice_slices[0][0]:
            s0 = s1 = bodice_slices[0]
            t = 0.0
        elif z_q >= bodice_slices[-1][0]:
            s0 = s1 = bodice_slices[-1]
            t = 0.0
        else:
            for k in range(len(bodice_slices) - 1):
                if bodice_slices[k][0] <= z_q <= bodice_slices[k + 1][0]:
                    s0, s1 = bodice_slices[k], bodice_slices[k + 1]
                    t = (z_q - s0[0]) / max(1e-6, s1[0] - s0[0])
                    break
        rxf = s0[1] + t * (s1[1] - s0[1])
        rxb = s0[2] + t * (s1[2] - s0[2])
        ry = s0[3] + t * (s1[3] - s0[3])
        xoff = s0[4] + t * (s1[4] - s0[4])
        pamp = s0[5] + t * (s1[5] - s0[5])
        ca, sa = math.cos(a), math.sin(a)
        rx = rxf if ca >= 0 else rxb
        pleat = pamp * (0.65 * math.sin(7.0 * a + 0.5) + 0.35 * math.sin(13.0 * a - 0.3))
        return Vector((xoff + (rx + pleat + extra_r) * ca, (ry + pleat + extra_r) * sa, z_q))

    # -------------------------------------------------------------------------
    # B1. E5_Mod_TunicUpper (Swappable Coarse Flax Upper Tunic — Natural Collar & Rounded Shoulders!)
    # -------------------------------------------------------------------------
    if enable_modules.get("tunic_upper", True):
        brings = []
        for idx, (z, rxf, rxb, ry, xoff, pamp) in enumerate(bodice_slices):
            ring = []
            for i in range(32):
                a = 2.0 * math.pi * i / 32
                ca, sa = math.cos(a), math.sin(a)
                pt = eval_bodice_pt(z, a, extra_r=0.0)
                if idx >= len(bodice_slices) - 2 and ca > 0.72:
                    v_drop = 0.068 * ((ca - 0.72) / 0.28) ** 1.3
                    pt.z -= v_drop
                ring.append(pt)
            brings.append(ring)
        bodice_obj = create_mesh_obj("E5_Mod_TunicUpper", build_loft_bm(brings, (True, False)), [mats["linen"]], pass_index=101)

        def bodice_weights(co):
            if co.z < 1.175:
                t = smoothstep(1.02, 1.21, co.z)
                return [("pelvis", 0.35 * (1.0 - t)), ("spine_lower", 0.65 + 0.35 * t)]
            t = smoothstep(1.15, 1.31, co.z)
            return [("spine_lower", 1.0 - t), ("spine_upper", t)]

        bind_to_rig(bodice_obj, bodice_weights)

    # -------------------------------------------------------------------------
    # B2. E5_Mod_SleeveCuffs_L/R (Rounded Deltoid Sleeve Cap + Rolled Terracotta-Trimmed Cuff!)
    # -------------------------------------------------------------------------
    if enable_modules.get("sleeve_cuffs", True):
        for side in (+1, -1):
            sname = "L" if side > 0 else "R"
            s0 = REST_SHOULDER_L if side > 0 else REST_SHOULDER_R
            e0 = REST_ELBOW_L if side > 0 else REST_ELBOW_R
            bm_sl = bmesh.new()
            # Rounded cap enveloping entire deltoid crown cleanly (ZERO exposed shoulder skin gap!)
            sl_rings = []
            for t, rx, ry, y_in_pull, z_lift in (
                (-0.18, 0.052, 0.044, -0.036, +0.008),  # smoothly merges inside upper clavicle
                (-0.04, 0.084, 0.082, -0.010, +0.018),  # arches cleanly OVER top of deltoid cap!
                ( 0.10, 0.086, 0.084,  0.000, +0.004),  # full rounded shoulder sleeve
                ( 0.24, 0.079, 0.075,  0.000,  0.000),  # upper bicep sleeve
                ( 0.35, 0.074, 0.070,  0.000,  0.000),  # pre-cuff gather
            ):
                c = s0.lerp(e0, t) + Vector((0.0, side * y_in_pull, z_lift))
                pts = []
                for i in range(18):
                    a = 2.0 * math.pi * i / 18
                    fold = 0.003 * math.sin(6.0 * a + side)
                    pts.append(Vector((c.x + (rx + fold) * math.cos(a), c.y + (ry + fold) * math.sin(a), c.z)))
                sl_rings.append(pts)
            append_bm(bm_sl, build_loft_bm(sl_rings, (True, False)), mat_index=0)

            # Thick double-rolled terracotta cuff torus framing muscular forearm & elbow
            cuff_rings = []
            for t, rx, ry in ((0.33, 0.075, 0.071), (0.38, 0.083, 0.079), (0.43, 0.082, 0.078), (0.45, 0.068, 0.064)):
                c = s0.lerp(e0, t)
                pts = [Vector((c.x + rx * math.cos(2 * math.pi * i / 18), c.y + ry * math.sin(2 * math.pi * i / 18), c.z)) for i in range(18)]
                cuff_rings.append(pts)
            append_bm(bm_sl, build_loft_bm(cuff_rings, (False, True)), mat_index=1)

            sl_obj = create_mesh_obj(f"E5_Mod_SleeveCuffs_{sname}", bm_sl, [mats["linen"], mats["terracotta"]], pass_index=101)
            bind_to_rig(
                sl_obj,
                lambda co, _s0=s0, _sn=sname: [
                    ("spine_upper", 1.0 - smoothstep(_s0.z + 0.03, _s0.z - 0.07, co.z)),
                    (f"upper_arm_{_sn}", smoothstep(_s0.z + 0.03, _s0.z - 0.07, co.z)),
                ],
            )

    # -------------------------------------------------------------------------
    # B3. E5_Mod_ShoulderCloth (Surface-Conformed Draped Terracotta Porter Shoulder Mantle — ZERO Clipping!)
    # -------------------------------------------------------------------------
    if enable_modules.get("shoulder_cloth", True):
        bm_sc = bmesh.new()
        mantle_rings = []
        n_steps = 11
        for k in range(n_steps):
            f = k / (n_steps - 1)
            z_c = 1.065 + f * 0.378
            a_c = +0.36 - f * 1.65
            w_ang = 0.28 + 0.24 * math.sin(f * math.pi * 0.7)
            outer_pts, inner_pts = [], []
            for j in range(10):
                u = j / 9.0
                ang = a_c + (u - 0.5) * 2.0 * w_ang
                fold = 0.004 * math.sin(3.0 * math.pi * u + 4.0 * f)
                outer_pts.append(eval_bodice_pt(z_c, ang, extra_r=0.017 + fold))
                inner_pts.append(eval_bodice_pt(z_c, ang, extra_r=0.004))
            mantle_rings.append(outer_pts + list(reversed(inner_pts)))
        for k in range(1, n_steps):
            f = k / (n_steps - 1)
            z_c = 1.443 - f * 0.378
            a_c = -1.29 - f * 1.48
            w_ang = 0.44 - 0.16 * f
            outer_pts, inner_pts = [], []
            for j in range(10):
                u = j / 9.0
                ang = a_c + (u - 0.5) * 2.0 * w_ang
                fold = 0.004 * math.sin(3.0 * math.pi * u + 4.0 * f)
                outer_pts.append(eval_bodice_pt(z_c, ang, extra_r=0.017 + fold))
                inner_pts.append(eval_bodice_pt(z_c, ang, extra_r=0.004))
            mantle_rings.append(outer_pts + list(reversed(inner_pts)))
        append_bm(bm_sc, build_loft_bm(mantle_rings, (True, True)), mat_index=0)
        sc_obj = create_mesh_obj("E5_Mod_ShoulderCloth", bm_sc, [mats["terracotta"]], pass_index=101)

        def sc_weights(co):
            if co.z < 1.175:
                t = smoothstep(1.02, 1.21, co.z)
                return [("pelvis", 0.35 * (1.0 - t)), ("spine_lower", 0.65 + 0.35 * t)]
            t = smoothstep(1.15, 1.31, co.z)
            return [("spine_lower", 1.0 - t), ("spine_upper", t)]

        bind_to_rig(sc_obj, sc_weights)

    # -------------------------------------------------------------------------
    # B4. E5_Mod_TunicHem (Swappable Tailored Split Knee-Length Tunic Hem — NO CONE SKIRT!)
    # -------------------------------------------------------------------------
    if enable_modules.get("tunic_hem", True):
        bm_hem = bmesh.new()
        sk_rings = []
        for lv in range(9):
            f = lv / 8.0
            z = 1.020 - f * 0.435  # 1.020 -> 0.585 m (just above knees!)
            rx_f = 0.132 + 0.034 * (f ** 0.85)
            rx_b = 0.136 + 0.038 * (f ** 0.85)
            ry_b = 0.172 + 0.026 * (f ** 0.90)
            pd = 0.005 + 0.012 * (f ** 1.05)
            ring = []
            for i in range(32):
                a = 2.0 * math.pi * i / 32
                ca, sa = math.cos(a), math.sin(a)
                rx = rx_f if ca >= 0 else rx_b
                pl = pd * (0.65 * math.sin(9.0 * a + 0.4) + 0.35 * math.sin(15.0 * a - 0.6))
                side_lift = 0.032 * (f ** 1.6) * (abs(sa) ** 4.0)
                ring.append(Vector(((rx + pl) * ca, (ry_b + pl) * sa, z + side_lift + 0.005 * f * math.sin(9.0 * a))))
            sk_rings.append(ring)
        append_bm(bm_hem, build_loft_bm(sk_rings, (False, False)), mat_index=0)

        trim_rings = [
            [Vector((p.x * 1.016, p.y * 1.016, p.z + 0.038)) for p in sk_rings[-2]],
            [Vector((p.x * 1.020, p.y * 1.020, p.z + 0.002)) for p in sk_rings[-1]],
        ]
        append_bm(bm_hem, build_loft_bm(trim_rings, (False, False)), mat_index=1)
        hem_obj = create_mesh_obj("E5_Mod_TunicHem", bm_hem, [mats["linen"], mats["indigo_trim"]], pass_index=101)

        def hem_weights(co):
            f = smoothstep(1.02, 0.59, co.z)
            w_pelvis = (1.0 - f) ** 1.4 * 0.85 + 0.08
            lr = smoothstep(-0.07, 0.07, co.y)
            w_tL = f * 0.66 * lr
            w_tR = f * 0.66 * (1.0 - lr)
            w_sF = f * 0.28 * smoothstep(-0.03, 0.14, co.x)
            w_sB = f * 0.24 * smoothstep(0.04, -0.14, co.x)
            w_sL = f * 0.20 * smoothstep(0.05, 0.16, co.y)
            w_sR = f * 0.20 * smoothstep(-0.05, -0.16, co.y)
            return [
                ("pelvis", w_pelvis),
                ("thigh_L", w_tL), ("thigh_R", w_tR),
                ("skirt_F", w_sF), ("skirt_B", w_sB),
                ("skirt_L", w_sL), ("skirt_R", w_sR),
            ]

        bind_to_rig(hem_obj, hem_weights)

    # -------------------------------------------------------------------------
    # B5. E5_Mod_WorkApron (Swappable Dockside Heavy Leather/Canvas Wrap Apron)
    # -------------------------------------------------------------------------
    if enable_modules.get("work_apron", True):
        bm_ap = bmesh.new()
        ap_rings = []
        n_arc = 22
        ang_min, ang_max = -math.radians(118.0), +math.radians(118.0)
        for lv in range(7):
            f = lv / 6.0
            z = 1.012 - f * 0.345
            rx_f = 0.144 + 0.036 * (f ** 0.85)
            rx_b = 0.146 + 0.038 * (f ** 0.85)
            ry_b = 0.184 + 0.026 * (f ** 0.90)
            thick = 0.008
            outer_pts, inner_pts = [], []
            for i in range(n_arc):
                u = i / (n_arc - 1)
                a = ang_min + u * (ang_max - ang_min)
                ca, sa = math.cos(a), math.sin(a)
                rx = rx_f if ca >= 0 else rx_b
                fold = 0.008 * f * (0.65 * math.sin(6.0 * a + 0.2) + 0.35 * math.sin(11.0 * a))
                diag_z = z - 0.026 * f * math.sin(a * 0.6)
                outer_pts.append(Vector(((rx + fold + thick) * ca, (ry_b + fold + thick) * sa, diag_z)))
                inner_pts.append(Vector(((rx + fold) * ca, (ry_b + fold) * sa, diag_z)))
            ap_rings.append(outer_pts + list(reversed(inner_pts)))
        append_bm(bm_ap, build_loft_bm(ap_rings, (True, True)), mat_index=0)
        apron_obj = create_mesh_obj("E5_Mod_WorkApron", bm_ap, [mats["apron"]], pass_index=101)

        def apron_weights(co):
            f = smoothstep(1.01, 0.66, co.z)
            w_pelvis = (1.0 - f) ** 1.3 * 0.86 + 0.10
            lr = smoothstep(-0.07, 0.07, co.y)
            w_tL = f * 0.62 * lr
            w_tR = f * 0.62 * (1.0 - lr)
            w_sF = f * 0.30 * smoothstep(-0.03, 0.14, co.x)
            return [("pelvis", w_pelvis), ("thigh_L", w_tL), ("thigh_R", w_tR), ("skirt_F", w_sF)]

        bind_to_rig(apron_obj, apron_weights)

    # -------------------------------------------------------------------------
    # B6. E5_Mod_BeltAndPouch (Swappable Layered Cinch Belt + Bronze Clasp + Tucked Hip Pouch!)
    # -------------------------------------------------------------------------
    if enable_modules.get("belt_pouch", True):
        bm_bt = bmesh.new()
        belt_rings = []
        for bz, rx, ry in (
            (0.986, 0.142, 0.180),
            (1.000, 0.154, 0.194),
            (1.035, 0.156, 0.196),
            (1.070, 0.154, 0.194),
            (1.084, 0.140, 0.178),
        ):
            pts = [Vector((rx * math.cos(2 * math.pi * i / 28), ry * math.sin(2 * math.pi * i / 28), bz)) for i in range(28)]
            belt_rings.append(pts)
        append_bm(bm_bt, build_loft_bm(belt_rings, (False, False)), mat_index=0)

        # Sculpted bronze front buckle frame
        bm_bk = bmesh.new()
        bmesh.ops.create_cube(bm_bk, size=1.0)
        for v in bm_bk.verts:
            v.co = Vector((0.160 + v.co.x * 0.020, v.co.y * 0.068, 1.035 + v.co.z * 0.060))
        append_bm(bm_bt, bm_bk, mat_index=1)

        # Tucked leather hip pouch hugging rear-right hip cleanly
        bm_pc = bmesh.new()
        bmesh.ops.create_uvsphere(bm_pc, u_segments=12, v_segments=10, radius=1.0)
        for v in bm_pc.verts:
            v.co = Vector((-0.095 + v.co.x * 0.052, -0.172 + v.co.y * 0.030, 0.945 + v.co.z * 0.056))
        append_bm(bm_bt, bm_pc, mat_index=0)

        # Tucked hemp rope coil hugging rear-left hip cleanly (NO protruding ear loop!)
        bm_rp = bmesh.new()
        r_rings = []
        for k in range(16):
            th = 2.0 * math.pi * k / 16
            cx = -0.105 + 0.038 * math.cos(th)
            cz = 0.940 + 0.048 * math.sin(th)
            cy_r = +0.172 + 0.005 * math.sin(2.0 * th)
            ring = []
            for j in range(8):
                ph = 2.0 * math.pi * j / 8
                r_tube = 0.010
                ring.append(Vector((cx + r_tube * math.cos(ph) * math.cos(th), cy_r + r_tube * math.sin(ph), cz + r_tube * math.cos(ph) * math.sin(th))))
            r_rings.append(ring)
        r_rings.append([p.copy() for p in r_rings[0]])
        append_bm(bm_bt, build_loft_bm(r_rings, (False, False)), mat_index=2)

        belt_obj = create_mesh_obj("E5_Mod_BeltAndPouch", bm_bt, [mats["leather"], mats["bronze"], mats["rope"]], pass_index=101)
        bind_to_rig(belt_obj, lambda co: [("pelvis", 0.65), ("spine_lower", 0.35)])

    # Verify strict rest-pose height invariant [0.0000, 1.7400] m across ALL created worker meshes!
    z_min, z_max = 999.0, -999.0
    total_verts = 0
    total_faces = 0
    for obj in created:
        total_verts += len(obj.data.vertices)
        total_faces += len(obj.data.polygons)
        for v in obj.data.vertices:
            z_min = min(z_min, float(v.co.z))
            z_max = max(z_max, float(v.co.z))

    return {
        "arm_obj": arm_obj,
        "meshes": created,
        "rest_z_min_m": round(z_min, 5),
        "rest_z_max_m": round(z_max, 5),
        "total_verts": total_verts,
        "total_faces": total_faces,
        "shading_mode": shading_mode,
        "enabled_modules": dict(enable_modules),
    }


def render_turntable_sheet(scene, out_png: Path):
    """Render a clean 4-view rest-pose studio turnaround (Front / 3/4 / Side / Back) for immediate visual QA."""
    import numpy as np
    from PIL import Image, ImageDraw

    # Temporarily reset pose to REST so we inspect the exact anatomical rest silhouette cleanly!
    arm_obj = bpy.data.objects["E2_WorkerRig"]
    old_pose_pos = arm_obj.data.pose_position
    arm_obj.data.pose_position = "REST"

    # Hide everything except E5_* meshes
    saved_hide = {}
    for o in bpy.data.objects:
        if o.type == "MESH":
            saved_hide[o.name] = o.hide_render
            o.hide_render = not o.name.startswith("E5_")

    cam_data = bpy.data.cameras.new("_TurntableCamData")
    cam_data.lens = 65.0
    cam_obj = bpy.data.objects.new("_TurntableCam", cam_data)
    scene.collection.objects.link(cam_obj)
    old_cam = scene.camera
    scene.camera = cam_obj

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 8
    scene.view_layers[0].samples = 0
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 0
    scene.cycles.transparent_max_bounces = 2
    scene.render.resolution_x = 384
    scene.render.resolution_y = 640
    scene.render.resolution_percentage = 100
    scene.render.use_border = False
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    if scene.world and scene.world.use_nodes:
        for n in scene.world.node_tree.nodes:
            if n.type == "BACKGROUND":
                n.inputs[0].default_value = (0.045, 0.075, 0.072, 1.0)  # deep turquoise-slate studio backdrop
                n.inputs[1].default_value = 1.0

    views = [
        ("Front (+X)", 0.0),
        ("3/4 Front-Right (Cam Side)", -math.radians(48.0)),
        ("Side Profile (-Y)", -math.radians(90.0)),
        ("3/4 Rear-Right", -math.radians(138.0)),
    ]
    tiles = []
    tmp_f = out_png.parent / "_tmp_tt.png"
    target = Vector((0.0, 0.0, 0.89))
    dist = 3.55
    for lbl, az in views:
        loc = target + Vector((dist * math.cos(az), dist * math.sin(az), 0.22))
        cam_obj.location = loc
        direction = (target - loc).normalized()
        cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(tmp_f)
        bpy.ops.render.render(write_still=True)
        tiles.append((lbl, Image.open(tmp_f).convert("RGB")))

    board = Image.new("RGB", (384 * 4 + 50, 640 + 70), (14, 18, 16))
    dr = ImageDraw.Draw(board)
    for i, (lbl, im) in enumerate(tiles):
        ox = 10 + i * 394
        board.paste(im, (ox, 44))
        dr.text((ox + 8, 16), f"E5 Porter {lbl} (1.740 m)", fill=(238, 202, 126))
    board.save(out_png, optimize=True)
    if tmp_f.exists():
        tmp_f.unlink()

    # Restore exact scene state!
    scene.camera = old_cam
    bpy.data.objects.remove(cam_obj, do_unlink=True)
    bpy.data.cameras.remove(cam_data)
    for name, h in saved_hide.items():
        if name in bpy.data.objects:
            bpy.data.objects[name].hide_render = h
    arm_obj.data.pose_position = old_pose_pos


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--e2-blend", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--shading-mode", choices=["f1_painterly", "silhouette_clay", "fail_bright_chalk"], default="f1_painterly")
    ap.add_argument("--render-turntable", action="store_true")
    return ap.parse_args(argv)


def main():
    args = parse_args()
    out_dir = args.out_dir.resolve()
    (out_dir / "scene").mkdir(parents=True, exist_ok=True)
    (out_dir / "qa").mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=str(args.e2_blend.resolve()))
    scene = bpy.context.scene
    info = replace_worker_with_e5_modular(scene, shading_mode=args.shading_mode)

    blend_out = out_dir / "scene" / "scene_e5_worker.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_out))

    # Export clean standalone modular worker GLB (selected objects: E2_WorkerRig + E5_*)
    bpy.ops.object.select_all(action="DESELECT")
    info["arm_obj"].select_set(True)
    for m in info["meshes"]:
        m.select_set(True)
    glb_out = out_dir / "scene" / "worker_e5_modular.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(glb_out),
        export_format="GLB",
        use_selection=True,
        export_animations=True,
        export_skins=True,
    )

    if args.render_turntable:
        render_turntable_sheet(scene, out_dir / "qa" / f"turntable_{args.shading_mode}.png")

    summary = {
        "status": "OK",
        "blend_out": str(blend_out),
        "glb_out": str(glb_out),
        "mesh_names": [m.name for m in info["meshes"]],
        "base_meshes": [m.name for m in info["meshes"] if m.name.startswith(REUSABLE_BASE_PREFIX)],
        "modular_garment_meshes": [m.name for m in info["meshes"] if m.name.startswith(SWAPPABLE_MOD_PREFIX)],
        "rest_z_min_m": info["rest_z_min_m"],
        "rest_z_max_m": info["rest_z_max_m"],
        "height_exact_1_74m": abs(info["rest_z_max_m"] - 1.7400) < 1e-4 and abs(info["rest_z_min_m"] - 0.0) < 1e-4,
        "total_verts": info["total_verts"],
        "total_faces": info["total_faces"],
        "shading_mode": info["shading_mode"],
    }
    (out_dir / "qa" / "e5_rig_geometry_audit.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
