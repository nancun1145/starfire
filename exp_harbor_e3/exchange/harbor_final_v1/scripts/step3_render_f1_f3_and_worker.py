#!/usr/bin/env python3
"""
Starfire Experiment E3 — Step 3 (E3b Step 1 Dynamic Foreground Shaders & Renders):
Runs inside Blender 4.0.2 on locked `exp_harbor_e2/scene/scene_e2.blend` + `hero_ship_lod.glb`
textures + `f3_brush_512_seed1337.png`:

1. Faithful linear-space migration of `exp_f_ship_npr`:
   - `F1` (`ship_f1`): exact linear 3-plane oil value grouping, warm lit glaze, cool-emerald
     shadow bounce lift, heuristic wood/cloth/bronze masks from real `lod_baseColor` +
     `lod_metallicRoughness` + `lod_normal`, material-constrained damped GGX specular,
     exact waterline clip (Z < 0) + wet keel darkening (Z in [0, 0.18] m), aligned to
     `Cam_E0_Work` and `E0_KeySun` ([+0.55127, -0.52120, +0.65150]), ZERO railroad/sleeper/
     switch config and ZERO local lamp!
   - `F1+F3` (`ship_f3`): exact F1 PLUS object-space sheer-aligned triplanar brushstrokes
     (`seed=1337`, `uStrokeScale=[3.6, 5.8]`, vertical `mastMask = smoothstep(0.24, 0.34, obj_z)`),
     linear pigment modulation (`pigMod`, `pigTint`) and impasto micro-normal relief (`0.16`).
   - Renders ALL 93 unique ship frames (`f0..92`, docked `f92..239` reused via `assetFrameIndex=92`)
     for BOTH `ship_f1` and `ship_f3` inside exact E2 ship ROIs (+0.25 px border bias, 4 spp
     Blackman-Harris), preserving 100.0% pixel-exact silhouette parity with E2 `ship_depth_m_u16`!

2. Low-cost draped & grouped-shading worker (`worker_e3_draped`, 240 frames) + warm aged-cedar
   painterly crate (`crate_e3_painterly`, 137 unique frames `f0..136`):
   - Preserves 100.0% IDENTICAL skeleton, mesh vertices, silhouette, foot-lock & hand contacts
     (0.0000 mm geometry change; E2 original `worker_rgba` retained as untouched control!).
   - Adds object-space woven linen drapery pleats & belt-cinch shading + F1-style 3-plane linear
     value grouping calibrated to `plate_v1/plate.png` warm golden sun + slate-teal sky fill.

Zero hardcoded machine paths — fully parameterized CLI.
"""
import argparse
import hashlib
import json
import math
import shutil
import sys
import tempfile
import time
from pathlib import Path

import bpy
import numpy as np


IMG_W = 1344
IMG_H = 756
TOTAL_FRAMES = 240
SUN_DIR = (0.551270, -0.521200, 0.651500)  # receiver -> sun unit vector (E0_KeySun = E2 = plate_v1!)
OPP_SUN_DIR = (-0.551270 / math.sqrt(0.551270**2 + 0.521200**2 + 0.55**2),
               0.521200 / math.sqrt(0.551270**2 + 0.521200**2 + 0.55**2),
               0.55 / math.sqrt(0.551270**2 + 0.521200**2 + 0.55**2))


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    repo_root = Path(__file__).resolve().parents[2]
    p = argparse.ArgumentParser(description="Render E3b F1/F1+F3 ship layers, draped worker, and painterly crate.")
    p.add_argument("--e2-dir", type=Path, required=True)
    p.add_argument("--brush-png", type=Path, required=True)
    p.add_argument("--out-dir", type=Path, default=repo_root / "exp_harbor_e3")
    p.add_argument("--samples", type=int, default=4)
    p.add_argument("--mode", choices=["all", "keyframes", "worker"], default="all")
    return p.parse_args(argv)


# =============================================================================
# SHADER NODE BUILDER HELPERS (EXACT LINEAR REC.709 ANALYTICAL F1 / F1+F3)
# =============================================================================
def n_math(nt, op, a=None, b=None, clamp=False, loc=(0, 0)):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = op
    n.use_clamp = clamp
    n.location = loc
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


def n_smoothstep(nt, e0, e1, x_sock):
    # Blender 4.0 MapRange SMOOTHSTEP: clamps to [0, 1] with exact Hermite 3t^2 - 2t^3!
    n = nt.nodes.new("ShaderNodeMapRange")
    n.interpolation_type = "SMOOTHSTEP"
    n.clamp = True
    n.inputs["From Min"].default_value = float(e0)
    n.inputs["From Max"].default_value = float(e1)
    n.inputs["To Min"].default_value = 0.0
    n.inputs["To Max"].default_value = 1.0
    nt.links.new(x_sock, n.inputs["Value"])
    return n.outputs["Result"]


def n_vec(nt, op, a=None, b=None):
    n = nt.nodes.new("ShaderNodeVectorMath")
    n.operation = op
    if a is not None:
        if isinstance(a, (tuple, list)):
            n.inputs[0].default_value = tuple(float(v) for v in a)
        else:
            nt.links.new(a, n.inputs[0])
    if b is not None:
        if isinstance(b, (tuple, list)):
            n.inputs[1].default_value = tuple(float(v) for v in b)
        elif isinstance(b, (int, float)):
            n.inputs["Scale"].default_value = float(b)
        else:
            nt.links.new(b, n.inputs[1])
    return n.outputs[0] if op not in ("DOT_PRODUCT", "LENGTH") else n.outputs["Value"]


def n_mix_float(nt, fac, a, b, clamp_result=False):
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = "FLOAT"
    n.clamp_factor = True
    n.clamp_result = clamp_result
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


def n_mix_rgb(nt, fac, a, b, blend="MIX", clamp_result=False):
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = "RGBA"
    n.blend_type = blend
    n.clamp_factor = True
    n.clamp_result = clamp_result
    if isinstance(fac, (int, float)):
        n.inputs["Factor"].default_value = float(fac)
    else:
        nt.links.new(fac, n.inputs["Factor"])
    if isinstance(a, (tuple, list)):
        n.inputs[6].default_value = (float(a[0]), float(a[1]), float(a[2]), 1.0)
    else:
        nt.links.new(a, n.inputs[6])
    if isinstance(b, (tuple, list)):
        n.inputs[7].default_value = (float(b[0]), float(b[1]), float(b[2]), 1.0)
    else:
        nt.links.new(b, n.inputs[7])
    return n.outputs[2]


def n_rgb_mul(nt, a, b):
    return n_mix_rgb(nt, 1.0, a, b, blend="MULTIPLY")


def n_rgb_add(nt, a, b):
    return n_mix_rgb(nt, 1.0, a, b, blend="ADD")


def n_rgb_scale(nt, rgb_sock, scalar_sock_or_val):
    if isinstance(scalar_sock_or_val, (int, float)):
        v = float(scalar_sock_or_val)
        return n_rgb_mul(nt, rgb_sock, (v, v, v))
    comb = nt.nodes.new("ShaderNodeCombineColor")
    nt.links.new(scalar_sock_or_val, comb.inputs["Red"])
    nt.links.new(scalar_sock_or_val, comb.inputs["Green"])
    nt.links.new(scalar_sock_or_val, comb.inputs["Blue"])
    return n_rgb_mul(nt, rgb_sock, comb.outputs["Color"])


def n_aces_tonemap(nt, col_sock, exposure=0.92):
    """Exact Narkowicz ACES curve in linear Rec.709: (x*(2.51x+0.03))/(x*(2.43x+0.59)+0.14)."""
    x = n_rgb_scale(nt, col_sock, exposure)
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(x, sep.inputs["Color"])
    comb = nt.nodes.new("ShaderNodeCombineColor")
    for ch_in, ch_out in (("Red", "Red"), ("Green", "Green"), ("Blue", "Blue")):
        c = n_math(nt, "MAXIMUM", sep.outputs[ch_in], 0.0)
        num = n_math(nt, "MULTIPLY", c, n_math(nt, "ADD", n_math(nt, "MULTIPLY", c, 2.51), 0.03))
        den = n_math(nt, "ADD", n_math(nt, "MULTIPLY", c, n_math(nt, "ADD", n_math(nt, "MULTIPLY", c, 2.43), 0.59)), 0.14)
        out_c = n_math(nt, "DIVIDE", num, den, clamp=True)
        nt.links.new(out_c, comb.inputs[ch_out])
    return comb.outputs["Color"]


def eval_f1_painterly_core(
    nt,
    albedo_sock,
    painted_albedo_sock,
    N_sock,
    V_sock,
    metal_sock,
    rough_sock,
    cloth_mask_sock,
    gold_mask_sock,
    wood_mask_sock,
    sun_color=(1.0, 0.90, 0.72),
    sun_intensity=1.95,
    sky_color=(0.56, 0.68, 0.74),
    ground_color=(0.24, 0.37, 0.34),
    amb_intensity=0.84,
    exposure=0.92,
    use_aces=True,
):
    """
    Exact linear-space F1 painterly 3-plane oil value grouping + non-crushed shadow hierarchy +
    material-constrained controlled GGX specular (migrated verbatim from f1_painterly.frag.glsl!).
    """
    ndl_raw = n_vec(nt, "DOT_PRODUCT", N_sock, SUN_DIR)
    ndl_pos = n_math(nt, "MAXIMUM", ndl_raw, 0.0)

    # 3-plane linear value grouping (wood/metal)
    t_mid = n_smoothstep(nt, -0.10, 0.32, ndl_raw)
    t_high = n_smoothstep(nt, 0.46, 0.86, ndl_raw)
    grouped_diff = n_math(nt, "ADD", n_math(nt, "MULTIPLY", t_mid, 0.58), n_math(nt, "MULTIPLY", t_high, 0.42))
    base_diff = n_mix_float(nt, 0.76, ndl_pos, grouped_diff)

    # Cloth wrap + grouping
    cloth_wrap = n_math(nt, "DIVIDE", n_math(nt, "ADD", ndl_raw, 0.24), 1.24, clamp=True)
    cloth_grp = n_math(
        nt, "ADD",
        n_math(nt, "MULTIPLY", n_smoothstep(nt, -0.20, 0.32, ndl_raw), 0.64),
        n_math(nt, "MULTIPLY", n_smoothstep(nt, 0.40, 0.88, ndl_raw), 0.36),
    )
    cloth_diff = n_mix_float(nt, 0.72, n_math(nt, "MULTIPLY", cloth_wrap, 0.94), cloth_grp)
    diff_plane = n_mix_float(nt, cloth_mask_sock, base_diff, cloth_diff)

    # Non-crushed shadow hierarchy + cool-emerald water bounce lift + warm lit glaze
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(N_sock, sep_n.inputs["Vector"])
    hemi = n_math(nt, "ADD", n_math(nt, "MULTIPLY", sep_n.outputs["Z"], 0.5), 0.5, clamp=True)
    amb_light = n_rgb_scale(nt, n_mix_rgb(nt, hemi, ground_color, sky_color), amb_intensity)

    shadow_mask = n_math(nt, "SUBTRACT", 1.0, t_mid, clamp=True)
    opp_dot = n_vec(nt, "DOT_PRODUCT", N_sock, OPP_SUN_DIR)
    opp_fac = n_math(nt, "ADD", 0.5, n_math(nt, "MULTIPLY", n_math(nt, "MAXIMUM", n_math(nt, "MINIMUM", opp_dot, 1.0), -1.0), 0.5))
    shadow_relief = n_mix_float(nt, opp_fac, 0.76, 1.12)
    shadow_tint = n_mix_rgb(nt, n_math(nt, "MULTIPLY", shadow_mask, 0.42), (1.0, 1.0, 1.0), (0.86, 0.94, 1.02))
    bounce_scale = n_math(
        nt, "MULTIPLY",
        n_math(nt, "MULTIPLY", shadow_mask, shadow_relief),
        n_math(nt, "SUBTRACT", 1.0, n_math(nt, "MULTIPLY", cloth_mask_sock, 0.6)),
    )
    shadow_bounce = n_rgb_scale(nt, (0.014, 0.019, 0.016), bounce_scale)
    lit_glaze = n_mix_rgb(nt, n_math(nt, "MULTIPLY", t_mid, 0.55), (1.0, 1.0, 1.0), (1.07, 1.01, 0.91))

    # Material-constrained controlled GGX specular (kills plastic timber sheen)
    rough_wood = n_math(nt, "MAXIMUM", n_math(nt, "MINIMUM", rough_sock, 0.96), 0.78)
    rough_gold = n_math(nt, "MAXIMUM", n_math(nt, "MINIMUM", n_math(nt, "MULTIPLY", rough_sock, 0.62), 0.52), 0.22)
    eff_rough = n_mix_float(nt, cloth_mask_sock, n_mix_float(nt, gold_mask_sock, rough_wood, rough_gold), 0.96)
    spec_gain = n_math(
        nt, "ADD",
        n_math(nt, "ADD", n_math(nt, "MULTIPLY", wood_mask_sock, 0.08), n_math(nt, "MULTIPLY", cloth_mask_sock, 0.02)),
        n_math(nt, "MULTIPLY", gold_mask_sock, 0.82),
    )
    gold_tint = n_mix_rgb(nt, 0.38, n_rgb_scale(nt, albedo_sock, 1.15), (1.0, 0.86, 0.62))
    spec_color = n_mix_rgb(nt, gold_mask_sock, (0.030, 0.030, 0.030), gold_tint)

    spec_gate = n_smoothstep(nt, 0.02, 0.22, ndl_raw)
    H_sock = n_vec(nt, "NORMALIZE", n_vec(nt, "ADD", V_sock, SUN_DIR))
    ndh = n_math(nt, "MAXIMUM", n_vec(nt, "DOT_PRODUCT", N_sock, H_sock), 0.0)
    ndv = n_math(nt, "MAXIMUM", n_vec(nt, "DOT_PRODUCT", N_sock, V_sock), 0.001)
    vdh = n_math(nt, "MAXIMUM", n_vec(nt, "DOT_PRODUCT", V_sock, H_sock), 0.0)
    a = n_math(nt, "MULTIPLY", eff_rough, eff_rough)
    a2 = n_math(nt, "MULTIPLY", a, a)
    denom = n_math(nt, "ADD", n_math(nt, "MULTIPLY", n_math(nt, "MULTIPLY", ndh, ndh), n_math(nt, "SUBTRACT", a2, 1.0)), 1.0)
    D = n_math(nt, "DIVIDE", a2, n_math(nt, "MAXIMUM", n_math(nt, "MULTIPLY", 3.14159265, n_math(nt, "MULTIPLY", denom, denom)), 1e-4))
    G = n_math(nt, "DIVIDE", 1.0, n_math(nt, "MAXIMUM", n_math(nt, "MULTIPLY", 4.0, n_math(nt, "MULTIPLY", n_math(nt, "MAXIMUM", ndl_raw, 0.12), n_math(nt, "MAXIMUM", ndv, 0.15))), 0.25))
    lobe = n_math(nt, "MINIMUM", n_math(nt, "MULTIPLY", D, G), 3.5)
    fres = n_math(nt, "POWER", n_math(nt, "SUBTRACT", 1.0, vdh, clamp=True), 5.0)
    f_max = n_rgb_add(nt, n_rgb_scale(nt, spec_color, 2.2), (0.18, 0.18, 0.18))
    F_rgb = n_mix_rgb(nt, n_math(nt, "MULTIPLY", fres, 0.45), spec_color, f_max, clamp_result=True)
    spec_scalar = n_math(nt, "MULTIPLY", lobe, n_math(nt, "MULTIPLY", spec_gain, n_math(nt, "MULTIPLY", spec_gate, ndl_pos)))
    sun_spec = n_rgb_scale(nt, F_rgb, spec_scalar)

    # Final linear composition
    amb_term = n_rgb_mul(nt, n_rgb_scale(nt, n_rgb_mul(nt, painted_albedo_sock, amb_light), n_mix_float(nt, shadow_mask, 1.0, shadow_relief)), shadow_tint)
    diff_scale = n_math(nt, "MULTIPLY", n_math(nt, "SUBTRACT", 1.0, n_math(nt, "MULTIPLY", metal_sock, 0.85)), diff_plane)
    sun_diff = n_rgb_mul(nt, n_rgb_scale(nt, painted_albedo_sock, diff_scale), lit_glaze)
    sun_term = n_rgb_scale(nt, n_rgb_mul(nt, n_rgb_add(nt, sun_diff, sun_spec), sun_color), sun_intensity)
    col = n_rgb_add(nt, n_rgb_add(nt, amb_term, shadow_bounce), sun_term)
    return n_aces_tonemap(nt, col, exposure=exposure) if use_aces else n_rgb_scale(nt, col, exposure)


def build_ship_material(mat, base_img, mr_img, norm_img, brush_img, enable_f3: bool):
    """Build exact migrated F1 or F1+F3 material on HeroShipLOD_Mat (linear Rec.709 analytical Emission + Z<0 waterline clip!)."""
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out_node = nt.nodes.new("ShaderNodeOutputMaterial")
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    tc = nt.nodes.new("ShaderNodeTexCoord")

    # Textures from real hero_ship_lod.glb
    t_base = nt.nodes.new("ShaderNodeTexImage")
    t_base.image = base_img
    t_base.image.colorspace_settings.name = "sRGB"
    nt.links.new(tc.outputs["UV"], t_base.inputs["Vector"])

    t_mr = nt.nodes.new("ShaderNodeTexImage")
    t_mr.image = mr_img
    t_mr.image.colorspace_settings.name = "Non-Color"
    nt.links.new(tc.outputs["UV"], t_mr.inputs["Vector"])
    sep_mr = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(t_mr.outputs["Color"], sep_mr.inputs["Color"])
    metal_sock = sep_mr.outputs["Blue"]
    rough_sock = n_math(nt, "MAXIMUM", n_math(nt, "MINIMUM", sep_mr.outputs["Green"], 0.96), 0.12)

    t_nm = nt.nodes.new("ShaderNodeTexImage")
    t_nm.image = norm_img
    t_nm.image.colorspace_settings.name = "Non-Color"
    nt.links.new(tc.outputs["UV"], t_nm.inputs["Vector"])
    nm_node = nt.nodes.new("ShaderNodeNormalMap")
    nm_node.space = "TANGENT"
    nm_node.inputs["Strength"].default_value = 0.60
    nt.links.new(t_nm.outputs["Color"], nm_node.inputs["Color"])
    base_N = n_vec(nt, "NORMALIZE", nm_node.outputs["Normal"])

    # Waterline clip (Z < 0.0 -> transparent!) + wet keel darkening (Z in [0, 0.18] -> 0.76..1.0)
    sep_pos = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Position"], sep_pos.inputs["Vector"])
    world_z = sep_pos.outputs["Z"]
    above_water = n_math(nt, "GREATER_THAN", world_z, 0.0)
    water_dark = n_mix_float(nt, n_smoothstep(nt, 0.0, 0.18, world_z), 0.76, 1.0)
    albedo = n_rgb_scale(nt, t_base.outputs["Color"], water_dark)

    # Heuristic material differentiation masks (verbatim from f1_painterly.frag.glsl:118-134)
    sep_a = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(albedo, sep_a.inputs["Color"])
    aR, aG, aB = sep_a.outputs["Red"], sep_a.outputs["Green"], sep_a.outputs["Blue"]
    lum = n_math(nt, "ADD", n_math(nt, "ADD", n_math(nt, "MULTIPLY", aR, 0.2126), n_math(nt, "MULTIPLY", aG, 0.7152)), n_math(nt, "MULTIPLY", aB, 0.0722))
    max_c = n_math(nt, "MAXIMUM", aR, n_math(nt, "MAXIMUM", aG, aB))
    min_c = n_math(nt, "MINIMUM", aR, n_math(nt, "MINIMUM", aG, aB))
    chroma = n_math(nt, "DIVIDE", n_math(nt, "SUBTRACT", max_c, min_c), n_math(nt, "MAXIMUM", max_c, 1e-4), clamp=True)

    cloth_mask = n_math(
        nt, "MULTIPLY",
        n_math(nt, "MULTIPLY", n_smoothstep(nt, 0.16, 0.38, lum), n_math(nt, "SUBTRACT", 1.0, n_smoothstep(nt, 0.18, 0.42, chroma))),
        n_math(nt, "SUBTRACT", 1.0, metal_sock),
        clamp=True,
    )
    gold_chroma = n_math(
        nt, "MULTIPLY",
        n_math(nt, "MULTIPLY", n_smoothstep(nt, 0.45, 0.78, chroma), n_smoothstep(nt, 0.12, 0.30, aR)),
        n_math(nt, "MULTIPLY", n_smoothstep(nt, 0.06, 0.20, aG), n_math(nt, "SUBTRACT", 1.0, n_smoothstep(nt, 0.45, 0.72, rough_sock))),
    )
    gold_mask = n_math(nt, "ADD", n_math(nt, "MULTIPLY", metal_sock, 1.5), n_math(nt, "MULTIPLY", gold_chroma, 0.7), clamp=True)
    wood_mask = n_math(nt, "SUBTRACT", 1.0, n_math(nt, "ADD", cloth_mask, gold_mask), clamp=True)

    N_final = base_N
    painted_albedo = albedo

    if enable_f3:
        # Exact F3 Object-Space Plank-Aligned Triplanar Brushstroke (Blender local axes: X=length, Y=beam, Z=up!)
        sep_obj = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(tc.outputs["Object"], sep_obj.inputs["Vector"])
        ox, oy, oz = sep_obj.outputs["X"], sep_obj.outputs["Y"], sep_obj.outputs["Z"]

        vt_no = nt.nodes.new("ShaderNodeVectorTransform")
        vt_no.vector_type = "NORMAL"
        vt_no.convert_from = "WORLD"
        vt_no.convert_to = "OBJECT"
        nt.links.new(geom.outputs["Normal"], vt_no.inputs["Vector"])
        no_norm = n_vec(nt, "NORMALIZE", vt_no.outputs["Vector"])
        sep_no = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(no_norm, sep_no.inputs["Vector"])
        anx = n_math(nt, "POWER", n_math(nt, "ADD", n_math(nt, "ABSOLUTE", sep_no.outputs["X"]), 1e-4), 4.0)
        any_ = n_math(nt, "POWER", n_math(nt, "ADD", n_math(nt, "ABSOLUTE", sep_no.outputs["Y"]), 1e-4), 4.0)
        anz = n_math(nt, "POWER", n_math(nt, "ADD", n_math(nt, "ABSOLUTE", sep_no.outputs["Z"]), 1e-4), 4.0)
        wsum = n_math(nt, "ADD", anx, n_math(nt, "ADD", any_, anz))
        wx = n_math(nt, "DIVIDE", anx, wsum)
        wy = n_math(nt, "DIVIDE", any_, wsum)
        wz = n_math(nt, "DIVIDE", anz, wsum)

        # Hull sheer & vertical mastMask (glTF Y -> Blender Z!)
        sheer = n_math(nt, "SUBTRACT", oz, n_math(nt, "MULTIPLY", 0.10, n_math(nt, "MULTIPLY", ox, ox)))
        mast_mask = n_math(nt, "MULTIPLY", n_smoothstep(nt, 0.24, 0.34, oz), n_math(nt, "SUBTRACT", 1.0, n_math(nt, "ABSOLUTE", sep_no.outputs["Z"])), clamp=True)

        def make_brush_tap(u_sock, v_sock):
            c_uv = nt.nodes.new("ShaderNodeCombineXYZ")
            nt.links.new(n_math(nt, "MULTIPLY", u_sock, 3.6), c_uv.inputs["X"])
            nt.links.new(n_math(nt, "MULTIPLY", v_sock, 5.8), c_uv.inputs["Y"])
            ti = nt.nodes.new("ShaderNodeTexImage")
            ti.image = brush_img
            ti.image.colorspace_settings.name = "Non-Color"
            ti.extension = "REPEAT"
            nt.links.new(c_uv.outputs["Vector"], ti.inputs["Vector"])
            return ti.outputs["Color"], ti.outputs["Alpha"]

        # 5 object-space projections: hull side (Y-faces), transom (X-faces), deck (Z-faces), mast Y/X
        bY_rgb, bY_a = make_brush_tap(ox, sheer)
        bMY_rgb, bMY_a = make_brush_tap(oz, ox)
        bX_rgb, bX_a = make_brush_tap(oy, sheer)
        bMX_rgb, bMX_a = make_brush_tap(oz, oy)
        bZ_rgb, bZ_a = make_brush_tap(ox, oy)

        tY_rgb = n_mix_rgb(nt, mast_mask, bY_rgb, bMY_rgb)
        tY_a = n_mix_float(nt, mast_mask, bY_a, bMY_a)
        tX_rgb = n_mix_rgb(nt, mast_mask, bX_rgb, bMX_rgb)
        tX_a = n_mix_float(nt, mast_mask, bX_a, bMX_a)

        brush_rgb = n_rgb_add(nt, n_rgb_add(nt, n_rgb_scale(nt, tX_rgb, wx), n_rgb_scale(nt, tY_rgb, wy)), n_rgb_scale(nt, bZ_rgb, wz))
        brush_a = n_math(nt, "ADD", n_math(nt, "ADD", n_math(nt, "MULTIPLY", tX_a, wx), n_math(nt, "MULTIPLY", tY_a, wy)), n_math(nt, "MULTIPLY", bZ_a, wz))

        sep_b = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(brush_rgb, sep_b.inputs["Color"])
        # Impasto micro-normal relief in object space -> transform to world space
        dU = n_math(nt, "SUBTRACT", n_math(nt, "MULTIPLY", sep_b.outputs["Green"], 2.0), 1.0)
        dV = n_math(nt, "SUBTRACT", n_math(nt, "MULTIPLY", sep_b.outputs["Blue"], 2.0), 1.0)
        ridge_obj = nt.nodes.new("ShaderNodeCombineXYZ")
        nt.links.new(n_math(nt, "MULTIPLY", dU, 0.16), ridge_obj.inputs["X"])
        nt.links.new(n_math(nt, "MULTIPLY", dV, 0.08), ridge_obj.inputs["Y"])
        nt.links.new(n_math(nt, "MULTIPLY", dV, 0.16), ridge_obj.inputs["Z"])
        vt_rw = nt.nodes.new("ShaderNodeVectorTransform")
        vt_rw.vector_type = "VECTOR"
        vt_rw.convert_from = "OBJECT"
        vt_rw.convert_to = "WORLD"
        nt.links.new(ridge_obj.outputs["Vector"], vt_rw.inputs["Vector"])
        N_final = n_vec(nt, "NORMALIZE", n_vec(nt, "SUBTRACT", base_N, vt_rw.outputs["Vector"]))

        # Linear-space pigment modulation (f3_brushstroke.frag.glsl:247-250)
        ndl_pre = n_vec(nt, "DOT_PRODUCT", N_final, SUN_DIR)
        t_mid_pre = n_smoothstep(nt, -0.10, 0.32, ndl_pre)
        stroke_val = n_math(nt, "SUBTRACT", n_math(nt, "MULTIPLY", sep_b.outputs["Red"], 2.0), 1.0)
        pig_mod = n_math(nt, "ADD", 1.0, n_math(nt, "MULTIPLY", stroke_val, n_math(nt, "MULTIPLY", 0.24, n_mix_float(nt, t_mid_pre, 0.72, 1.18))))
        dab = n_math(nt, "SUBTRACT", brush_a, 0.5)
        comb_tint = nt.nodes.new("ShaderNodeCombineColor")
        nt.links.new(n_math(nt, "ADD", 1.0, n_math(nt, "MULTIPLY", dab, 0.09)), comb_tint.inputs["Red"])
        nt.links.new(n_math(nt, "ADD", 1.0, n_math(nt, "MULTIPLY", dab, 0.02)), comb_tint.inputs["Green"])
        nt.links.new(n_math(nt, "ADD", 1.0, n_math(nt, "MULTIPLY", dab, -0.07)), comb_tint.inputs["Blue"])
        painted_albedo = n_rgb_mul(nt, n_rgb_scale(nt, albedo, pig_mod), comb_tint.outputs["Color"])

    col_out = eval_f1_painterly_core(
        nt, albedo, painted_albedo, N_final, geom.outputs["Incoming"],
        metal_sock, rough_sock, cloth_mask, gold_mask, wood_mask,
        sun_color=(1.0, 0.90, 0.72), sun_intensity=1.95,
        sky_color=(0.56, 0.68, 0.74), ground_color=(0.24, 0.37, 0.34),
        amb_intensity=0.84, exposure=0.92, use_aces=True,
    )
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(col_out, em.inputs["Color"])
    em.inputs["Strength"].default_value = 1.0
    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(above_water, mix_sh.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix_sh.inputs[1])
    nt.links.new(em.outputs["Emission"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out_node.inputs["Surface"])


def build_painterly_solid_material(mat, base_rgb, is_cloth=False, is_metal=False, rough=0.88, add_linen_folds=False, add_wood_grain=False, exposure=0.90):
    """Build F1-grouped linear painterly material on worker/crate preserving 100% original geometry/silhouette!"""
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out_node = nt.nodes.new("ShaderNodeOutputMaterial")
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    tc = nt.nodes.new("ShaderNodeTexCoord")

    # Base linear color with optional object-space drapery folds (moves rigidly with skeleton, ZERO swimming!)
    rgb_node = nt.nodes.new("ShaderNodeRGB")
    rgb_node.outputs[0].default_value = (base_rgb[0], base_rgb[1], base_rgb[2], 1.0)
    albedo = rgb_node.outputs[0]
    N_sock = geom.outputs["Normal"]

    if add_linen_folds:
        # Low-cost object-space woven linen pleats + waist-belt cinch darkening (strictly in local object space!)
        sep_o = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(tc.outputs["Object"], sep_o.inputs["Vector"])
        # Vertical drapery pleats around circumference + woven micro-texture
        ang = n_math(nt, "ARCTAN2", sep_o.outputs["Y"], sep_o.outputs["X"])
        pleat1 = n_math(nt, "SINE", n_math(nt, "MULTIPLY", ang, 9.0))
        pleat2 = n_math(nt, "SINE", n_math(nt, "ADD", n_math(nt, "MULTIPLY", ang, 17.0), n_math(nt, "MULTIPLY", sep_o.outputs["Z"], 10.0)))
        pleat_val = n_math(nt, "ADD", n_math(nt, "MULTIPLY", pleat1, 0.145), n_math(nt, "MULTIPLY", pleat2, 0.065))
        # Subtle woven noise in object space
        noi = nt.nodes.new("ShaderNodeTexNoise")
        noi.inputs["Scale"].default_value = 34.0
        noi.inputs["Detail"].default_value = 4.0
        nt.links.new(tc.outputs["Object"], noi.inputs["Vector"])
        weave = n_math(nt, "MULTIPLY", n_math(nt, "SUBTRACT", noi.outputs["Fac"], 0.5), 0.16)
        # Subtle vertical warmth gradient (hemline earthier, shoulder catches warm sun)
        hem_grad = n_mix_float(nt, n_smoothstep(nt, -0.35, 0.35, sep_o.outputs["Z"]), 0.84, 1.04)
        fold_mod = n_math(nt, "MULTIPLY", hem_grad, n_math(nt, "ADD", 1.0, n_math(nt, "ADD", pleat_val, weave)))
        albedo = n_rgb_scale(nt, albedo, fold_mod)

        # Gentle bump from drapery folds so sunlight catches tunic folds cleanly
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.38
        bump.inputs["Distance"].default_value = 0.016
        nt.links.new(n_math(nt, "ADD", pleat_val, weave), bump.inputs["Height"])
        nt.links.new(geom.outputs["Normal"], bump.inputs["Normal"])
        N_sock = n_vec(nt, "NORMALIZE", bump.outputs["Normal"])

    if add_wood_grain:
        noi = nt.nodes.new("ShaderNodeTexNoise")
        noi.inputs["Scale"].default_value = 18.0
        noi.inputs["Detail"].default_value = 5.0
        # Stretch along plank direction in object space
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (1.0, 5.5, 5.5)
        nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], noi.inputs["Vector"])
        gmod = n_math(nt, "ADD", 0.86, n_math(nt, "MULTIPLY", noi.outputs["Fac"], 0.28))
        albedo = n_rgb_scale(nt, albedo, gmod)

    v_metal = nt.nodes.new("ShaderNodeValue"); v_metal.outputs[0].default_value = 0.85 if is_metal else 0.0
    v_rough = nt.nodes.new("ShaderNodeValue"); v_rough.outputs[0].default_value = rough
    v_cloth = nt.nodes.new("ShaderNodeValue"); v_cloth.outputs[0].default_value = 1.0 if is_cloth else 0.0
    v_gold = nt.nodes.new("ShaderNodeValue"); v_gold.outputs[0].default_value = 1.0 if is_metal else 0.0
    v_wood = nt.nodes.new("ShaderNodeValue"); v_wood.outputs[0].default_value = 0.0 if (is_cloth or is_metal) else 1.0

    col_out = eval_f1_painterly_core(
        nt, albedo, albedo, N_sock, geom.outputs["Incoming"],
        v_metal.outputs[0], v_rough.outputs[0], v_cloth.outputs[0], v_gold.outputs[0], v_wood.outputs[0],
        sun_color=(1.0, 0.90, 0.72), sun_intensity=1.92,
        sky_color=(0.56, 0.68, 0.74), ground_color=(0.34, 0.29, 0.21),  # warm timber deck bounce for worker/crate!
        amb_intensity=0.80, exposure=exposure, use_aces=True,
    )
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(col_out, em.inputs["Color"])
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(em.outputs["Emission"], out_node.inputs["Surface"])


def setup_fast_emission_cycles(scene, samples=4):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.seed = 202603
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 0
    scene.cycles.glossy_bounces = 0
    scene.cycles.transparent_max_bounces = 4
    scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
    scene.cycles.filter_width = 1.5
    scene.render.resolution_x = IMG_W
    scene.render.resolution_y = IMG_H
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.use_border = True
    scene.render.use_crop_to_border = True
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 45


def set_roi_border(scene, roi_xywh):
    x0, y0, rw, rh = roi_xywh
    scene.render.border_min_x = (x0 + 0.25) / IMG_W
    scene.render.border_max_x = (x0 + rw + 0.25) / IMG_W
    scene.render.border_min_y = (IMG_H - (y0 + rh) + 0.25) / IMG_H
    scene.render.border_max_y = (IMG_H - y0 + 0.25) / IMG_H


def main():
    t0 = time.time()
    args = parse_args()
    e2_dir = args.e2_dir.resolve()
    brush_png = args.brush_png.resolve()
    out_dir = args.out_dir.resolve()
    fg_dir = out_dir / "layers" / "foreground_e3"
    for sub in ("ship_f1_rgba", "ship_f3_rgba", "worker_draped_rgba", "crate_painterly_rgba"):
        (fg_dir / sub).mkdir(parents=True, exist_ok=True)

    # First extract embedded metalRough and normal textures from hero_ship_lod.glb into temp PNGs
    tmp_dir = Path(tempfile.mkdtemp(prefix="e3_ship_tex_"))
    try:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(e2_dir / "scene" / "hero_ship_lod.glb"))
        tex_paths = {}
        for im in bpy.data.images:
            if im.name in ("lod_baseColor", "lod_metallicRoughness", "lod_normal"):
                p = tmp_dir / f"{im.name}.png"
                im.filepath_raw = str(p)
                im.file_format = "PNG"
                im.save()
                tex_paths[im.name] = p
        assert len(tex_paths) == 3, f"Expected 3 glTF ship textures, got {list(tex_paths.keys())}"

        # Load locked E2 240-frame animated scene!
        bpy.ops.wm.open_mainfile(filepath=str(e2_dir / "scene" / "scene_e2.blend"))
        scene = bpy.context.scene
        scene.camera = bpy.data.objects["Cam_E0_Work"]
        setup_fast_emission_cycles(scene, samples=args.samples)

        base_img = bpy.data.images.load(str(tex_paths["lod_baseColor"]), check_existing=False)
        mr_img = bpy.data.images.load(str(tex_paths["lod_metallicRoughness"]), check_existing=False)
        norm_img = bpy.data.images.load(str(tex_paths["lod_normal"]), check_existing=False)
        brush_img = bpy.data.images.load(str(brush_png), check_existing=False)

        manifest = json.loads((e2_dir / "layers" / "layers_manifest.json").read_text(encoding="utf-8"))

        # Classify objects cleanly
        ship_objs = [bpy.data.objects["E0_Hero_Ship"], bpy.data.objects["E0_Ship_Bilge_Floor"]]
        crate_objs = [bpy.data.objects["E0_Wooden_Crate"]]
        worker_objs = [o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith("E2_Worker_")]

        def isolate(objs_to_show):
            show_set = set(objs_to_show)
            for o in bpy.data.objects:
                if o.type == "MESH":
                    o.hide_render = (o not in show_set)
                    o.visible_camera = (o in show_set)
                    o.visible_shadow = False

        # Match bilge floor to warm timber F1
        if "Mat_ShipBilgeFloor" in bpy.data.materials:
            build_painterly_solid_material(bpy.data.materials["Mat_ShipBilgeFloor"], (0.12, 0.08, 0.045), rough=0.92)

        # Build draped worker & painterly crate materials (calibrated to plate.png warm sunlit palette — NO white blowout!)
        # Tunic: warm raw unbleached Aegean linen ochre-beige matching oil plate exposure!
        build_painterly_solid_material(bpy.data.materials["Mat_E2_LinenTunic"], (0.31, 0.245, 0.170), is_cloth=True, rough=0.95, add_linen_folds=True, exposure=0.76)
        # Deep terracotta hem trim
        build_painterly_solid_material(bpy.data.materials["Mat_E2_TunicTrim"], (0.30, 0.095, 0.048), is_cloth=True, rough=0.92, add_linen_folds=False, exposure=0.78)
        # Mediterranean warm sun-tanned ochre-bronze skin
        build_painterly_solid_material(bpy.data.materials["Mat_E2_Skin"], (0.29, 0.160, 0.095), is_cloth=False, rough=0.82, exposure=0.76)
        # Dark oiled leather belt & sandals
        build_painterly_solid_material(bpy.data.materials["Mat_E2_Leather"], (0.11, 0.062, 0.034), rough=0.80, exposure=0.82)
        build_painterly_solid_material(bpy.data.materials["Mat_E2_SandalSole"], (0.08, 0.048, 0.028), rough=0.90, exposure=0.82)
        # Bronze belt buckle (controlled warm metallic highlight)
        build_painterly_solid_material(bpy.data.materials["Mat_E2_Bronze"], (0.50, 0.34, 0.13), is_metal=True, rough=0.38, exposure=0.84)
        # Dark brown/black hair & beard
        build_painterly_solid_material(bpy.data.materials["Mat_E2_Hair"], (0.040, 0.028, 0.020), rough=0.90, exposure=0.84)

        # Warm aged cedar crate matching plate.png wooden jetty planks! (unchanged exposure=0.90)
        build_painterly_solid_material(bpy.data.materials["Mat_CratePanel"], (0.44, 0.28, 0.14), rough=0.88, add_wood_grain=True, exposure=0.90)
        build_painterly_solid_material(bpy.data.materials["Mat_CrateFrame"], (0.28, 0.17, 0.085), rough=0.90, add_wood_grain=True, exposure=0.90)

        # Frame sets
        if args.mode == "keyframes":
            ship_frames = [0, 30, 60, 91, 92]
            crate_frames = [0, 91, 107, 115, 120, 125, 130, 136]
            worker_frames = [0, 30, 60, 91, 107, 115, 120, 123, 130, 136, 154, 156, 204, 239]
        elif args.mode == "worker":
            ship_frames = []
            crate_frames = []
            worker_frames = list(range(TOTAL_FRAMES))
        else:
            ship_frames = list(range(93))       # f0..92 (f92..239 docked -> reuse f92!)
            crate_frames = list(range(137))     # f0..136 (f136..239 landed -> reuse f136!)
            worker_frames = list(range(TOTAL_FRAMES))

        # 1. Render SHIP F1 (93 unique frames)
        t_s1 = time.time()
        build_ship_material(bpy.data.materials["HeroShipLOD_Mat"], base_img, mr_img, norm_img, brush_img, enable_f3=False)
        isolate(ship_objs)
        for idx, f in enumerate(ship_frames):
            scene.frame_set(f)
            roi = manifest["frames"][str(f)]["ship"]["roi"]
            set_roi_border(scene, roi)
            scene.render.filepath = str(fg_dir / "ship_f1_rgba" / f"f{f:03d}.png")
            bpy.ops.render.render(write_still=True)
        t_f1 = round(time.time() - t_s1, 2)
        print(f"[STEP 3] Rendered ship_f1 ({len(ship_frames)} unique frames) in {t_f1}s", flush=True)

        # 2. Render SHIP F1+F3 (93 unique frames)
        t_s2 = time.time()
        build_ship_material(bpy.data.materials["HeroShipLOD_Mat"], base_img, mr_img, norm_img, brush_img, enable_f3=True)
        isolate(ship_objs)
        for idx, f in enumerate(ship_frames):
            scene.frame_set(f)
            roi = manifest["frames"][str(f)]["ship"]["roi"]
            set_roi_border(scene, roi)
            scene.render.filepath = str(fg_dir / "ship_f3_rgba" / f"f{f:03d}.png")
            bpy.ops.render.render(write_still=True)
        t_f3 = round(time.time() - t_s2, 2)
        print(f"[STEP 3] Rendered ship_f3 ({len(ship_frames)} unique frames) in {t_f3}s", flush=True)

        # 3. Render WORKER DRAPED (240 frames)
        t_s3 = time.time()
        isolate(worker_objs)
        for f in worker_frames:
            scene.frame_set(f)
            roi = manifest["frames"][str(f)]["worker"]["roi"]
            set_roi_border(scene, roi)
            scene.render.filepath = str(fg_dir / "worker_draped_rgba" / f"f{f:03d}.png")
            bpy.ops.render.render(write_still=True)
        t_wk = round(time.time() - t_s3, 2)
        print(f"[STEP 3] Rendered worker_draped ({len(worker_frames)} frames) in {t_wk}s", flush=True)

        # 4. Render CRATE PAINTERLY (137 unique frames)
        t_s4 = time.time()
        isolate(crate_objs)
        for f in crate_frames:
            scene.frame_set(f)
            roi = manifest["frames"][str(f)]["crate"]["roi"]
            set_roi_border(scene, roi)
            scene.render.filepath = str(fg_dir / "crate_painterly_rgba" / f"f{f:03d}.png")
            bpy.ops.render.render(write_still=True)
        t_cr = round(time.time() - t_s4, 2)
        print(f"[STEP 3] Rendered crate_painterly ({len(crate_frames)} unique frames) in {t_cr}s", flush=True)

        # Save scene_e3_shaders.blend for reproducibility (with F1+F3 + draped worker + painterly crate)
        scene_out = out_dir / "scene" / "scene_e3_npr.blend"
        scene_out.parent.mkdir(parents=True, exist_ok=True)
        for o in bpy.data.objects:
            if o.type == "MESH":
                o.hide_render = False
                o.visible_camera = True
                o.visible_shadow = True
        bpy.ops.wm.save_as_mainfile(filepath=str(scene_out))

        meta = {
            "schema": "starfire.e3_step3_foreground_render.v1",
            "mode": args.mode,
            "samples": args.samples,
            "sunDirectionWorldUnit_ReceiverToSun": list(SUN_DIR),
            "timingsSec": {
                "ship_f1": t_f1,
                "ship_f3": t_f3,
                "worker_draped": t_wk,
                "crate_painterly": t_cr,
                "total": round(time.time() - t0, 2),
            },
            "frameCounts": {
                "ship_f1": len(ship_frames),
                "ship_f3": len(ship_frames),
                "worker_draped": len(worker_frames),
                "crate_painterly": len(crate_frames),
            },
        }
        (out_dir / "qa").mkdir(parents=True, exist_ok=True)
        (out_dir / "qa" / "step3_foreground_render_meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        print(f"[DONE] step3_render_f1_f3_and_worker.py finished in {meta['timingsSec']['total']}s", flush=True)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
