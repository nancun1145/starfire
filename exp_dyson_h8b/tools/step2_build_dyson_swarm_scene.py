#!/usr/bin/env python3
"""
H8b Step 2 (v2 Polished): Build Parametric Style E Dyson Swarm Blender Cycles Scene
(`exp_dyson_h8b/assets/scenes/h8b_dyson_swarm_styleE.blend`).

Shared Coordinate System (aligned with Track 04 H8):
- Star center: [0, 0, 0]
- Normalized star radius: R_star = 1.0
- Dyson collector swarm primary shell radius: R_swarm = 3.2
- 12 longitude sectors across 4 multi-inclination interlocking orbital bands
- >= 3,800 instanced chamfered hexagonal ochre-gold solar collector sails
- Deterministic Style E F1+F3 analytical-solar shader (exact starlight vector
  L = normalize(-Position), warm-sunlit vs deep cosmic cobalt-indigo shadow split,
  Blinn-Phong metallic specular parameterized for O0 sharp glint vs O1 satin metal,
  real Cycles Ambient Occlusion crevice shading, and object-space dual-scale
  f3_impasto_brush_512.png pigment + brush-relief normal perturbation) -> ZERO
  Monte Carlo GI grain, fast CPU Cycles rendering, and clean T9 thin-line isolation!
- Two locked cameras:
  1) Cam_H8b_Shot1_SystemEstablishing (epic wide stellar-system Style E benchmark)
  2) Cam_H8b_Shot2_HeroSectorCloseUp (sweeping 3/4 grazing-sunlight Hero Sector close-up)
"""

import argparse
import json
import math
import sys
import time
from pathlib import Path

import bpy
import bmesh
from mathutils import Euler, Matrix, Vector


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-blend", required=True)
    ap.add_argument("--brush-tex", required=True)
    ap.add_argument("--spec-json", required=True)
    ap.add_argument("--audit-json", required=True)
    ap.add_argument("--preview-dir", default="")
    return ap.parse_args(argv)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def get_or_create_collection(name, parent=None):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    c = bpy.data.collections.new(name)
    if parent is None:
        bpy.context.scene.collection.children.link(c)
    else:
        parent.children.link(c)
    return c


def look_at_matrix(loc, target, roll_deg=0.0):
    loc_v = Vector(loc)
    tgt_v = Vector(target)
    direction = (tgt_v - loc_v).normalized()
    rot_q = direction.to_track_quat("-Z", "Y")
    m = rot_q.to_matrix().to_4x4()
    if abs(roll_deg) > 1e-6:
        m = m @ Matrix.Rotation(math.radians(roll_deg), 4, "Z")
    m.translation = loc_v
    return m


# ---------------------------------------------------------------------------
# Deterministic Style E F1 + F3 Analytical-Solar Cycles Shaders
# ---------------------------------------------------------------------------

def load_brush_image(brush_path):
    img = bpy.data.images.load(str(Path(brush_path).resolve()), check_existing=True)
    img.colorspace_settings.name = "Non-Color"
    try:
        img.pack()
    except Exception:
        pass
    return img


def add_dual_impasto_nodes(nt, brush_img, scale_lo=2.4, scale_hi=10.5, ox=-1100):
    """Object-space dual-scale triplanar F3 impasto brush field (0..1)."""
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (ox - 420, 0)

    map1 = nt.nodes.new("ShaderNodeMapping")
    map1.location = (ox - 220, 140)
    map1.inputs["Scale"].default_value = (scale_lo, scale_lo, scale_lo)
    nt.links.new(tc.outputs["Object"], map1.inputs["Vector"])

    tex1 = nt.nodes.new("ShaderNodeTexImage")
    tex1.location = (ox, 160)
    tex1.image = brush_img
    tex1.projection = "BOX"
    tex1.projection_blend = 0.25
    nt.links.new(map1.outputs["Vector"], tex1.inputs["Vector"])

    map2 = nt.nodes.new("ShaderNodeMapping")
    map2.location = (ox - 220, -160)
    map2.inputs["Scale"].default_value = (scale_hi, scale_hi, scale_hi)
    map2.inputs["Rotation"].default_value = (0.37, 0.71, 1.13)
    nt.links.new(tc.outputs["Object"], map2.inputs["Vector"])

    tex2 = nt.nodes.new("ShaderNodeTexImage")
    tex2.location = (ox, -160)
    tex2.image = brush_img
    tex2.projection = "BOX"
    tex2.projection_blend = 0.25
    nt.links.new(map2.outputs["Vector"], tex2.inputs["Vector"])

    mix_b = nt.nodes.new("ShaderNodeMix")
    mix_b.data_type = "FLOAT"
    mix_b.location = (ox + 280, 0)
    mix_b.inputs["Factor"].default_value = 0.36
    nt.links.new(tex1.outputs["Color"], mix_b.inputs["A"])
    nt.links.new(tex2.outputs["Color"], mix_b.inputs["B"])
    return mix_b.outputs["Result"]


def build_style_e_solar_shader(
    name,
    brush_img,
    albedo_dark,
    albedo_light,
    sun_tint=(1.00, 0.84, 0.56),
    shadow_tint=(0.08, 0.19, 0.44),
    sun_gain=2.15,
    shadow_gain=0.42,
    rim_color=(1.00, 0.68, 0.26),
    rim_gain=0.52,
    spec_color=(1.00, 0.86, 0.58),
    spec_exp=24.0,
    spec_gain=0.65,
    bump_strength=0.22,
    scale_lo=2.4,
    scale_hi=10.5,
    ao_dist=0.18,
    ao_strength=0.62,
    ao_samples=2,
    obj_var=0.0,
    self_emit_col=None,
    self_emit_gain=0.0,
):
    """
    Deterministic Cycles Style E F1+F3 shader with analytical starlight from [0,0,0]:
    - Exact L = normalize(-Position) (the star IS at origin [0,0,0]!)
    - Exact V = Incoming (surface-to-camera)
    - Tactile brush-perturbed normal via ShaderNodeBump(f3_impasto_brush_512.png)
    - Warm golden sunlight hemisphere + fiery amber terminator + cool cosmic cobalt shadow hemisphere
    - Controllable Blinn-Phong metallic specular (Param_SpecExp, Param_SpecGain)
      for crisp O0 specular sparkle vs O1 clamped satin sheen!
    - Cycles Ambient Occlusion node for rich structural crevice depth without GI noise!
    """
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1120, 0)

    em = nt.nodes.new("ShaderNodeEmission")
    em.location = (900, 0)
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])

    # 1. Impasto Brush Field (0..1) in Object Space
    brush_f = add_dual_impasto_nodes(nt, brush_img, scale_lo=scale_lo, scale_hi=scale_hi, ox=-1200)

    # Painted Albedo with subtle warm/cool oil brushstroke variation
    mix_alb = nt.nodes.new("ShaderNodeMix")
    mix_alb.data_type = "RGBA"
    mix_alb.location = (-720, 260)
    mix_alb.inputs["A"].default_value = (*albedo_dark, 1.0)
    mix_alb.inputs["B"].default_value = (*albedo_light, 1.0)
    nt.links.new(brush_f, mix_alb.inputs["Factor"])
    alb_out = mix_alb.outputs["Result"]

    if obj_var > 1e-4:
        oi = nt.nodes.new("ShaderNodeObjectInfo")
        oi.location = (-940, 440)
        mr_v = nt.nodes.new("ShaderNodeMapRange")
        mr_v.location = (-740, 440)
        mr_v.inputs["From Min"].default_value = 0.0
        mr_v.inputs["From Max"].default_value = 1.0
        mr_v.inputs["To Min"].default_value = 1.0 - obj_var
        mr_v.inputs["To Max"].default_value = 1.0 + obj_var
        nt.links.new(oi.outputs["Random"], mr_v.inputs["Value"])

        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.location = (-500, 320)
        hsv.inputs["Hue"].default_value = 0.5
        hsv.inputs["Saturation"].default_value = 1.04
        nt.links.new(mr_v.outputs["Result"], hsv.inputs["Value"])
        nt.links.new(alb_out, hsv.inputs["Color"])
        alb_out = hsv.outputs["Color"]

    # 2. Geometry Vectors: Position, Incoming (V), and Brush-Perturbed Normal (N)
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-960, -260)

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (-720, -140)
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.015
    nt.links.new(brush_f, bump.inputs["Height"])
    nt.links.new(geom.outputs["Normal"], bump.inputs["Normal"])
    n_out = bump.outputs["Normal"]

    # L = normalize(-Position) (exact vector from surface to star center [0,0,0])
    neg_p = nt.nodes.new("ShaderNodeVectorMath")
    neg_p.operation = "SCALE"
    neg_p.location = (-720, -340)
    neg_p.inputs["Scale"].default_value = -1.0
    nt.links.new(geom.outputs["Position"], neg_p.inputs[0])

    l_vec = nt.nodes.new("ShaderNodeVectorMath")
    l_vec.operation = "NORMALIZE"
    l_vec.location = (-540, -340)
    nt.links.new(neg_p.outputs["Vector"], l_vec.inputs[0])

    # N dot L
    ndotl = nt.nodes.new("ShaderNodeVectorMath")
    ndotl.operation = "DOT_PRODUCT"
    ndotl.location = (-340, -220)
    nt.links.new(n_out, ndotl.inputs[0])
    nt.links.new(l_vec.outputs["Vector"], ndotl.inputs[1])

    # Sun diffuse wrap: smoothstep-like clamped ramp from -0.22 to +0.88
    sun_wrap = nt.nodes.new("ShaderNodeMapRange")
    sun_wrap.interpolation_type = "SMOOTHSTEP"
    sun_wrap.location = (-140, -140)
    sun_wrap.inputs["From Min"].default_value = -0.22
    sun_wrap.inputs["From Max"].default_value = 0.88
    sun_wrap.inputs["To Min"].default_value = 0.0
    sun_wrap.inputs["To Max"].default_value = 1.0
    nt.links.new(ndotl.outputs["Value"], sun_wrap.inputs["Value"])

    # Terminator warm amber glow band (peaks right near N·L = 0.05!)
    abs_nl = nt.nodes.new("ShaderNodeMath")
    abs_nl.operation = "ABSOLUTE"
    abs_nl.location = (-140, -340)
    nt.links.new(ndotl.outputs["Value"], abs_nl.inputs[0])

    term_band = nt.nodes.new("ShaderNodeMapRange")
    term_band.interpolation_type = "SMOOTHSTEP"
    term_band.location = (40, -340)
    term_band.inputs["From Min"].default_value = 0.0
    term_band.inputs["From Max"].default_value = 0.42
    term_band.inputs["To Min"].default_value = 0.34
    term_band.inputs["To Max"].default_value = 0.0
    nt.links.new(abs_nl.outputs["Value"], term_band.inputs["Value"])

    # 3. Warm Sunlit Key vs Cool Deep-Space Cobalt Shadow Mix
    # Shadow lighting = shadow_tint * shadow_gain
    # Sun lighting = sun_tint * sun_gain * sun_wrap + warm amber terminator
    mix_light = nt.nodes.new("ShaderNodeMix")
    mix_light.data_type = "RGBA"
    mix_light.location = (180, -40)
    mix_light.inputs["A"].default_value = (
        shadow_tint[0] * shadow_gain,
        shadow_tint[1] * shadow_gain,
        shadow_tint[2] * shadow_gain,
        1.0,
    )
    mix_light.inputs["B"].default_value = (
        sun_tint[0] * sun_gain,
        sun_tint[1] * sun_gain,
        sun_tint[2] * sun_gain,
        1.0,
    )
    nt.links.new(sun_wrap.outputs["Result"], mix_light.inputs["Factor"])

    # Add subtle fiery amber terminator warmth
    add_term = nt.nodes.new("ShaderNodeMix")
    add_term.data_type = "RGBA"
    add_term.blend_type = "ADD"
    add_term.location = (340, -80)
    add_term.inputs["B"].default_value = (0.95, 0.36, 0.06, 1.0)
    nt.links.new(term_band.outputs["Result"], add_term.inputs["Factor"])
    nt.links.new(mix_light.outputs["Result"], add_term.inputs["A"])

    # Multiply Painted Albedo * Lighting
    diff_col = nt.nodes.new("ShaderNodeMix")
    diff_col.data_type = "RGBA"
    diff_col.blend_type = "MULTIPLY"
    diff_col.location = (480, 120)
    diff_col.inputs["Factor"].default_value = 1.0
    nt.links.new(alb_out, diff_col.inputs["A"])
    nt.links.new(add_term.outputs["Result"], diff_col.inputs["B"])

    # 4. Cycles Ambient Occlusion Crevice Carving (Param_AOSamples configurable!)
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.name = "Param_AO"
    ao.location = (180, 340)
    ao.samples = ao_samples
    ao.only_local = False
    ao.inputs["Distance"].default_value = ao_dist

    ao_pow = nt.nodes.new("ShaderNodeMath")
    ao_pow.operation = "POWER"
    ao_pow.location = (340, 340)
    ao_pow.inputs[1].default_value = 1.45
    nt.links.new(ao.outputs["AO"], ao_pow.inputs[0])

    # Crevice tint: cool indigo-umbrage in deep shadow folds (never muddy grey!)
    ao_ramp = nt.nodes.new("ShaderNodeMix")
    ao_ramp.data_type = "RGBA"
    ao_ramp.location = (480, 340)
    ao_ramp.inputs["A"].default_value = (0.14, 0.20, 0.34, 1.0)
    ao_ramp.inputs["B"].default_value = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(ao_pow.outputs["Value"], ao_ramp.inputs["Factor"])

    diff_ao = nt.nodes.new("ShaderNodeMix")
    diff_ao.data_type = "RGBA"
    diff_ao.blend_type = "MULTIPLY"
    diff_ao.location = (620, 180)
    diff_ao.inputs["Factor"].default_value = ao_strength
    nt.links.new(diff_col.outputs["Result"], diff_ao.inputs["A"])
    nt.links.new(ao_ramp.outputs["Result"], diff_ao.inputs["B"])

    # 5. Blinn-Phong Metallic Specular Highlight from Star [0,0,0] (O0 sharp glint vs O1 satin!)
    # H = normalize(L + V)
    lv_add = nt.nodes.new("ShaderNodeVectorMath")
    lv_add.operation = "ADD"
    lv_add.location = (-340, -520)
    nt.links.new(l_vec.outputs["Vector"], lv_add.inputs[0])
    nt.links.new(geom.outputs["Incoming"], lv_add.inputs[1])

    h_vec = nt.nodes.new("ShaderNodeVectorMath")
    h_vec.operation = "NORMALIZE"
    h_vec.location = (-160, -520)
    nt.links.new(lv_add.outputs["Vector"], h_vec.inputs[0])

    ndoth = nt.nodes.new("ShaderNodeVectorMath")
    ndoth.operation = "DOT_PRODUCT"
    ndoth.location = (20, -520)
    nt.links.new(n_out, ndoth.inputs[0])
    nt.links.new(h_vec.outputs["Vector"], ndoth.inputs[1])

    ndoth_cl = nt.nodes.new("ShaderNodeMath")
    ndoth_cl.operation = "MAXIMUM"
    ndoth_cl.location = (180, -520)
    ndoth_cl.inputs[1].default_value = 0.0
    nt.links.new(ndoth.outputs["Value"], ndoth_cl.inputs[0])

    p_exp = nt.nodes.new("ShaderNodeValue")
    p_exp.name = "Param_SpecExp"
    p_exp.label = "Param_SpecExp"
    p_exp.location = (180, -680)
    p_exp.outputs[0].default_value = spec_exp

    spec_pow = nt.nodes.new("ShaderNodeMath")
    spec_pow.operation = "POWER"
    spec_pow.location = (340, -540)
    nt.links.new(ndoth_cl.outputs["Value"], spec_pow.inputs[0])
    nt.links.new(p_exp.outputs[0], spec_pow.inputs[1])

    # Mask specular to star-facing side + brush micro-variation
    p_sg = nt.nodes.new("ShaderNodeValue")
    p_sg.name = "Param_SpecGain"
    p_sg.label = "Param_SpecGain"
    p_sg.location = (340, -700)
    p_sg.outputs[0].default_value = spec_gain

    spec_s1 = nt.nodes.new("ShaderNodeMath")
    spec_s1.operation = "MULTIPLY"
    spec_s1.location = (500, -540)
    nt.links.new(spec_pow.outputs["Value"], spec_s1.inputs[0])
    nt.links.new(sun_wrap.outputs["Result"], spec_s1.inputs[1])

    spec_s2 = nt.nodes.new("ShaderNodeMath")
    spec_s2.operation = "MULTIPLY"
    spec_s2.location = (640, -540)
    nt.links.new(spec_s1.outputs["Value"], spec_s2.inputs[0])
    nt.links.new(p_sg.outputs[0], spec_s2.inputs[1])

    # 6. Grazing Solar Silhouette Rim (Fresnel * backlit/grazing factor -> sculptural edge glow!)
    ndotv = nt.nodes.new("ShaderNodeVectorMath")
    ndotv.operation = "DOT_PRODUCT"
    ndotv.location = (20, -820)
    nt.links.new(n_out, ndotv.inputs[0])
    nt.links.new(geom.outputs["Incoming"], ndotv.inputs[1])

    abs_nv = nt.nodes.new("ShaderNodeMath")
    abs_nv.operation = "ABSOLUTE"
    abs_nv.location = (180, -820)
    nt.links.new(ndotv.outputs["Value"], abs_nv.inputs[0])

    inv_nv = nt.nodes.new("ShaderNodeMath")
    inv_nv.operation = "SUBTRACT"
    inv_nv.use_clamp = True
    inv_nv.location = (320, -820)
    inv_nv.inputs[0].default_value = 1.0
    nt.links.new(abs_nv.outputs["Value"], inv_nv.inputs[1])

    rim_pow = nt.nodes.new("ShaderNodeMath")
    rim_pow.operation = "POWER"
    rim_pow.location = (460, -820)
    rim_pow.inputs[1].default_value = 3.2
    nt.links.new(inv_nv.outputs["Value"], rim_pow.inputs[0])

    rim_g = nt.nodes.new("ShaderNodeMath")
    rim_g.operation = "MULTIPLY"
    rim_g.location = (600, -820)
    rim_g.inputs[1].default_value = rim_gain
    nt.links.new(rim_pow.outputs["Value"], rim_g.inputs[0])

    # Combine Diffuse*AO + Specular + Grazing Rim (+ optional self-emission)
    add_spec = nt.nodes.new("ShaderNodeMix")
    add_spec.data_type = "RGBA"
    add_spec.blend_type = "ADD"
    add_spec.location = (740, 80)
    add_spec.inputs["B"].default_value = (*spec_color, 1.0)
    nt.links.new(spec_s2.outputs["Value"], add_spec.inputs["Factor"])
    nt.links.new(diff_ao.outputs["Result"], add_spec.inputs["A"])

    add_rim = nt.nodes.new("ShaderNodeMix")
    add_rim.data_type = "RGBA"
    add_rim.blend_type = "ADD"
    add_rim.location = (740, -140)
    add_rim.inputs["B"].default_value = (*rim_color, 1.0)
    nt.links.new(rim_g.outputs["Value"], add_rim.inputs["Factor"])
    nt.links.new(add_spec.outputs["Result"], add_rim.inputs["A"])

    final_col = add_rim.outputs["Result"]
    if self_emit_col is not None and self_emit_gain > 1e-4:
        add_em = nt.nodes.new("ShaderNodeMix")
        add_em.data_type = "RGBA"
        add_em.blend_type = "ADD"
        add_em.location = (820, -280)
        add_em.inputs["Factor"].default_value = 1.0
        add_em.inputs["B"].default_value = (
            self_emit_col[0] * self_emit_gain,
            self_emit_col[1] * self_emit_gain,
            self_emit_col[2] * self_emit_gain,
            1.0,
        )
        nt.links.new(final_col, add_em.inputs["A"])
        final_col = add_em.outputs["Result"]

    nt.links.new(final_col, em.inputs["Color"])
    return mat


def build_star_photosphere_material(brush_img):
    """Painterly golden-amber stellar photosphere with rich fiery limb darkening & impasto granulation."""
    mat = bpy.data.materials.new("Mat_Star_Photosphere")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (720, 0)

    em = nt.nodes.new("ShaderNodeEmission")
    em.location = (480, 0)
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-860, 0)

    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.location = (-600, 180)
    n1.inputs["Scale"].default_value = 6.2
    n1.inputs["Detail"].default_value = 9.0
    n1.inputs["Roughness"].default_value = 0.65
    n1.inputs["Distortion"].default_value = 1.8
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])

    n2 = nt.nodes.new("ShaderNodeTexNoise")
    n2.location = (-600, -80)
    n2.inputs["Scale"].default_value = 18.0
    n2.inputs["Detail"].default_value = 6.0
    n2.inputs["Roughness"].default_value = 0.58
    nt.links.new(tc.outputs["Object"], n2.inputs["Vector"])

    map_b = nt.nodes.new("ShaderNodeMapping")
    map_b.location = (-780, -320)
    map_b.inputs["Scale"].default_value = (2.2, 2.2, 2.2)
    nt.links.new(tc.outputs["Object"], map_b.inputs["Vector"])

    tex_b = nt.nodes.new("ShaderNodeTexImage")
    tex_b.location = (-600, -320)
    tex_b.image = brush_img
    tex_b.projection = "BOX"
    tex_b.projection_blend = 0.35
    nt.links.new(map_b.outputs["Vector"], tex_b.inputs["Vector"])

    m12 = nt.nodes.new("ShaderNodeMix")
    m12.data_type = "FLOAT"
    m12.location = (-340, 80)
    m12.inputs["Factor"].default_value = 0.38
    nt.links.new(n1.outputs["Fac"], m12.inputs["A"])
    nt.links.new(n2.outputs["Fac"], m12.inputs["B"])

    m_gran = nt.nodes.new("ShaderNodeMix")
    m_gran.data_type = "FLOAT"
    m_gran.location = (-160, 40)
    m_gran.inputs["Factor"].default_value = 0.30
    nt.links.new(m12.outputs["Result"], m_gran.inputs["A"])
    nt.links.new(tex_b.outputs["Color"], m_gran.inputs["B"])

    # Strong limb darkening so the star reads as a textured golden plasma sphere, NOT a flat white disc!
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.location = (-360, 320)
    lw.inputs["Blend"].default_value = 0.42

    inv_f = nt.nodes.new("ShaderNodeMath")
    inv_f.operation = "SUBTRACT"
    inv_f.use_clamp = True
    inv_f.location = (-160, 320)
    inv_f.inputs[0].default_value = 1.0
    nt.links.new(lw.outputs["Facing"], inv_f.inputs[1])

    fac = nt.nodes.new("ShaderNodeMix")
    fac.data_type = "FLOAT"
    fac.location = (20, 200)
    fac.inputs["Factor"].default_value = 0.34
    nt.links.new(inv_f.outputs["Value"], fac.inputs["A"])
    nt.links.new(m_gran.outputs["Result"], fac.inputs["B"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (200, 180)
    elts = ramp.color_ramp.elements
    elts[0].position = 0.08
    elts[0].color = (0.48, 0.06, 0.006, 1.0)   # deep fiery vermilion-umber limb
    elts[1].position = 0.92
    elts[1].color = (1.00, 0.88, 0.50, 1.0)    # luminous warm gold core (richer, non-chalky!)
    e1 = ramp.color_ramp.elements.new(0.36)
    e1.color = (0.88, 0.24, 0.02, 1.0)         # molten orange-amber plasma
    e2 = ramp.color_ramp.elements.new(0.66)
    e2.color = (1.00, 0.58, 0.12, 1.0)         # rich solar ochre-gold
    nt.links.new(fac.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], em.inputs["Color"])

    st_mr = nt.nodes.new("ShaderNodeMapRange")
    st_mr.location = (220, -100)
    st_mr.inputs["From Min"].default_value = 0.0
    st_mr.inputs["From Max"].default_value = 1.0
    st_mr.inputs["To Min"].default_value = 1.15
    st_mr.inputs["To Max"].default_value = 2.35
    nt.links.new(fac.outputs["Result"], st_mr.inputs["Value"])
    nt.links.new(st_mr.outputs["Result"], em.inputs["Strength"])

    return mat


def build_corona_shell_material(name, col_rgb, base_strength, facing_power, noise_scale, noise_amt):
    """Additive transparent painterly solar corona shell with radial streaks."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (620, 0)

    add_sh = nt.nodes.new("ShaderNodeAddShader")
    add_sh.location = (400, 0)
    nt.links.new(add_sh.outputs["Shader"], out.inputs["Surface"])

    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp.location = (160, 120)
    nt.links.new(transp.outputs["BSDF"], add_sh.inputs[0])

    em = nt.nodes.new("ShaderNodeEmission")
    em.location = (160, -80)
    em.inputs["Color"].default_value = (*col_rgb, 1.0)
    nt.links.new(em.outputs["Emission"], add_sh.inputs[1])

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.location = (-520, -40)
    lw.inputs["Blend"].default_value = 0.5

    inv_f = nt.nodes.new("ShaderNodeMath")
    inv_f.operation = "SUBTRACT"
    inv_f.use_clamp = True
    inv_f.location = (-340, -40)
    inv_f.inputs[0].default_value = 1.0
    nt.links.new(lw.outputs["Facing"], inv_f.inputs[1])

    pw = nt.nodes.new("ShaderNodeMath")
    pw.operation = "POWER"
    pw.location = (-160, -40)
    pw.inputs[1].default_value = facing_power
    nt.links.new(inv_f.outputs["Value"], pw.inputs[0])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-720, -280)
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.location = (-500, -280)
    ns.inputs["Scale"].default_value = noise_scale
    ns.inputs["Detail"].default_value = 6.0
    ns.inputs["Distortion"].default_value = 1.4
    nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])

    n_mr = nt.nodes.new("ShaderNodeMapRange")
    n_mr.location = (-300, -280)
    n_mr.inputs["From Min"].default_value = 0.25
    n_mr.inputs["From Max"].default_value = 0.80
    n_mr.inputs["To Min"].default_value = 1.0 - noise_amt
    n_mr.inputs["To Max"].default_value = 1.0 + noise_amt
    nt.links.new(ns.outputs["Fac"], n_mr.inputs["Value"])

    mul1 = nt.nodes.new("ShaderNodeMath")
    mul1.operation = "MULTIPLY"
    mul1.location = (-40, -140)
    nt.links.new(pw.outputs["Value"], mul1.inputs[0])
    nt.links.new(n_mr.outputs["Result"], mul1.inputs[1])

    mul2 = nt.nodes.new("ShaderNodeMath")
    mul2.operation = "MULTIPLY"
    mul2.location = (60, -140)
    mul2.inputs[1].default_value = base_strength
    nt.links.new(mul1.outputs["Value"], mul2.inputs[0])
    nt.links.new(mul2.outputs["Value"], em.inputs["Strength"])
    return mat


def build_cosmic_oil_world(scene, brush_img):
    """Deep velvety Prussian-indigo classical oil cosmos with subtle painted nebula & crisp distant stars."""
    world = bpy.data.worlds.new("World_Dyson_StyleE_CosmicOil")
    scene.world = world
    # Disable world MIS importance map (saves 3.5s/render and unused by analytical Style E emission shaders!)
    try:
        world.cycles.sampling_method = "NONE"
    except Exception:
        pass
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    out.location = (760, 0)

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-980, 100)

    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-740, 260)
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])

    abs_z = nt.nodes.new("ShaderNodeMath")
    abs_z.operation = "ABSOLUTE"
    abs_z.location = (-540, 280)
    nt.links.new(sep.outputs["Z"], abs_z.inputs[0])

    ecl_mr = nt.nodes.new("ShaderNodeMapRange")
    ecl_mr.interpolation_type = "SMOOTHSTEP"
    ecl_mr.location = (-360, 280)
    ecl_mr.inputs["From Min"].default_value = 0.0
    ecl_mr.inputs["From Max"].default_value = 0.45
    ecl_mr.inputs["To Min"].default_value = 1.0
    ecl_mr.inputs["To Max"].default_value = 0.0
    nt.links.new(abs_z.outputs["Value"], ecl_mr.inputs["Value"])

    n_neb = nt.nodes.new("ShaderNodeTexNoise")
    n_neb.location = (-740, 40)
    n_neb.inputs["Scale"].default_value = 2.6
    n_neb.inputs["Detail"].default_value = 7.0
    n_neb.inputs["Roughness"].default_value = 0.60
    n_neb.inputs["Distortion"].default_value = 1.4
    nt.links.new(tc.outputs["Generated"], n_neb.inputs["Vector"])

    map_b = nt.nodes.new("ShaderNodeMapping")
    map_b.location = (-760, -220)
    map_b.inputs["Scale"].default_value = (5.0, 5.0, 5.0)
    nt.links.new(tc.outputs["Generated"], map_b.inputs["Vector"])

    tex_b = nt.nodes.new("ShaderNodeTexImage")
    tex_b.location = (-540, -220)
    tex_b.image = brush_img
    tex_b.projection = "BOX"
    tex_b.projection_blend = 0.35
    nt.links.new(map_b.outputs["Vector"], tex_b.inputs["Vector"])

    neb_mul = nt.nodes.new("ShaderNodeMix")
    neb_mul.data_type = "FLOAT"
    neb_mul.location = (-280, 40)
    neb_mul.inputs["Factor"].default_value = 0.28
    nt.links.new(n_neb.outputs["Fac"], neb_mul.inputs["A"])
    nt.links.new(tex_b.outputs["Color"], neb_mul.inputs["B"])

    # Deep rich museum Prussian-indigo (dark enough for golden megastructure contrast, NEVER flat #000!)
    ramp_sky = nt.nodes.new("ShaderNodeValToRGB")
    ramp_sky.location = (-100, 120)
    elts = ramp_sky.color_ramp.elements
    elts[0].position = 0.24
    elts[0].color = (0.0022, 0.0055, 0.016, 1.0)
    elts[1].position = 0.86
    elts[1].color = (0.014, 0.036, 0.088, 1.0)
    emid = ramp_sky.color_ramp.elements.new(0.58)
    emid.color = (0.0065, 0.017, 0.044, 1.0)
    nt.links.new(neb_mul.outputs["Result"], ramp_sky.inputs["Fac"])

    ecl_dust = nt.nodes.new("ShaderNodeMath")
    ecl_dust.operation = "MULTIPLY"
    ecl_dust.location = (-140, 320)
    nt.links.new(ecl_mr.outputs["Result"], ecl_dust.inputs[0])
    nt.links.new(n_neb.outputs["Fac"], ecl_dust.inputs[1])

    ecl_scale = nt.nodes.new("ShaderNodeMath")
    ecl_scale.operation = "MULTIPLY"
    ecl_scale.location = (20, 320)
    ecl_scale.inputs[1].default_value = 0.28
    nt.links.new(ecl_dust.outputs["Value"], ecl_scale.inputs[0])

    mix_ecl = nt.nodes.new("ShaderNodeMix")
    mix_ecl.data_type = "RGBA"
    mix_ecl.blend_type = "ADD"
    mix_ecl.location = (180, 140)
    mix_ecl.inputs["B"].default_value = (0.038, 0.024, 0.012, 1.0)
    nt.links.new(ecl_scale.outputs["Value"], mix_ecl.inputs["Factor"])
    nt.links.new(ramp_sky.outputs["Color"], mix_ecl.inputs["A"])

    # Fine crisp distant starfield
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.location = (-540, -480)
    vor.inputs["Scale"].default_value = 220.0
    nt.links.new(tc.outputs["Generated"], vor.inputs["Vector"])

    star_mr = nt.nodes.new("ShaderNodeMapRange")
    star_mr.location = (-320, -480)
    star_mr.inputs["From Min"].default_value = 0.0
    star_mr.inputs["From Max"].default_value = 0.055
    star_mr.inputs["To Min"].default_value = 1.0
    star_mr.inputs["To Max"].default_value = 0.0
    nt.links.new(vor.outputs["Distance"], star_mr.inputs["Value"])

    star_pw = nt.nodes.new("ShaderNodeMath")
    star_pw.operation = "POWER"
    star_pw.location = (-120, -480)
    star_pw.inputs[1].default_value = 3.8
    nt.links.new(star_mr.outputs["Result"], star_pw.inputs[0])

    mix_stars = nt.nodes.new("ShaderNodeMix")
    mix_stars.data_type = "RGBA"
    mix_stars.blend_type = "ADD"
    mix_stars.location = (340, 80)
    mix_stars.inputs["B"].default_value = (0.86, 0.90, 1.0, 1.0)
    nt.links.new(star_pw.outputs["Value"], mix_stars.inputs["Factor"])
    nt.links.new(mix_ecl.outputs["Result"], mix_stars.inputs["A"])

    bg = nt.nodes.new("ShaderNodeBackground")
    bg.location = (540, 40)
    bg.inputs["Strength"].default_value = 1.0
    nt.links.new(mix_stars.outputs["Result"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


# ---------------------------------------------------------------------------
# Procedural Mesh Builders (Finer Monumental Scale: 3,800+ Instanced Hex Sails)
# ---------------------------------------------------------------------------

def create_shared_hex_sail_mesh(name, mat_ochre, mat_frame, radius=0.028, thickness=0.0055):
    """Chamfered hexagonal solar collector sail with metallic bezel frame & recessed ochre face."""
    mesh = bpy.data.meshes.new(name)
    mesh.materials.append(mat_ochre)   # 0: ochre-gold collector face
    mesh.materials.append(mat_frame)   # 1: dark metallic frame rim

    bm = bmesh.new()
    r_out = radius
    r_in = radius * 0.83
    hz = thickness * 0.5

    outer_top, outer_bot, inner_top, inner_bot = [], [], [], []
    for i in range(6):
        ang = math.radians(60.0 * i + 30.0)
        ca, sa = math.cos(ang), math.sin(ang)
        outer_top.append(bm.verts.new((r_out * ca, r_out * sa, hz)))
        outer_bot.append(bm.verts.new((r_out * ca, r_out * sa, -hz)))
        inner_top.append(bm.verts.new((r_in * ca, r_in * sa, hz * 0.52)))
        inner_bot.append(bm.verts.new((r_in * ca, r_in * sa, -hz * 0.52)))

    f_top = bm.faces.new(inner_top)
    f_top.material_index = 0
    f_bot = bm.faces.new(list(reversed(inner_bot)))
    f_bot.material_index = 0

    for i in range(6):
        j = (i + 1) % 6
        bm.faces.new((outer_top[i], outer_top[j], inner_top[j], inner_top[i])).material_index = 1
        bm.faces.new((outer_bot[j], outer_bot[i], inner_bot[i], inner_bot[j])).material_index = 1
        bm.faces.new((outer_bot[i], outer_bot[j], outer_top[j], outer_top[i])).material_index = 1

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def add_cylinder_strut(bm, p0, p1, radius, sides=6, mat_idx=0):
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-6:
        return
    axis = dv / length
    up = Vector((0.0, 0.0, 1.0)) if abs(axis.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    u = axis.cross(up).normalized()
    w = axis.cross(u).normalized()

    ring0, ring1 = [], []
    for k in range(sides):
        a = 2.0 * math.pi * k / sides
        off = (u * math.cos(a) + w * math.sin(a)) * radius
        ring0.append(bm.verts.new(v0 + off))
        ring1.append(bm.verts.new(v1 + off))

    for k in range(sides):
        kn = (k + 1) % sides
        bm.faces.new((ring0[k], ring0[kn], ring1[kn], ring1[k])).material_index = mat_idx


def add_arc_ring_segment(bm, radius, theta_start, theta_end, z_center, w_rad, h_z, segs=12, mat_idx=0, closed_loop=False):
    hr = w_rad * 0.5
    hz = h_z * 0.5
    ch = min(hr, hz) * 0.30
    prof = [
        (-hr + ch, -hz), (hr - ch, -hz), (hr, -hz + ch), (hr, hz - ch),
        (hr - ch, hz), (-hr + ch, hz), (-hr, hz - ch), (-hr, -hz + ch),
    ]
    rings = []
    n_steps = segs if closed_loop else (segs + 1)
    for s in range(n_steps):
        th = theta_start + (theta_end - theta_start) * (s / segs)
        ct, st = math.cos(th), math.sin(th)
        rings.append([bm.verts.new(((radius + dr) * ct, (radius + dr) * st, z_center + dz)) for dr, dz in prof])

    n = len(prof)
    for s in range(segs):
        r0 = rings[s]
        r1 = rings[(s + 1) % segs] if closed_loop else rings[s + 1]
        for k in range(n):
            kn = (k + 1) % n
            bm.faces.new((r0[k], r0[kn], r1[kn], r1[k])).material_index = mat_idx
    if not closed_loop:
        bm.faces.new(list(reversed(rings[0]))).material_index = mat_idx
        bm.faces.new(rings[-1]).material_index = mat_idx


def build_orbital_band_spine_mesh(name, radius, mat_ceramic, mat_truss, mat_ochre, skip_hero_deg=None, width=0.036, height=0.026):
    """Continuous sleek dark structural guide-ring + 12 segmented monumental bone-white ceramic sector spines."""
    mesh = bpy.data.meshes.new(name)
    mesh.materials.append(mat_ceramic)  # 0
    mesh.materials.append(mat_truss)    # 1
    mesh.materials.append(mat_ochre)    # 2
    bm = bmesh.new()

    # Continuous slender orbital guide ring uniting all 12 sectors into an unmistakable Dyson ring!
    add_arc_ring_segment(bm, radius + width * 0.52, 0.0, 2.0 * math.pi, +height * 0.58, width * 0.24, height * 0.22, segs=96, mat_idx=1, closed_loop=True)
    add_arc_ring_segment(bm, radius + width * 0.52, 0.0, 2.0 * math.pi, -height * 0.58, width * 0.24, height * 0.22, segs=96, mat_idx=1, closed_loop=True)

    for sec in range(12):
        th0_deg = sec * 30.0 - 11.2
        th1_deg = sec * 30.0 + 11.2
        if skip_hero_deg is not None:
            c_deg = (sec * 30.0 + 180.0) % 360.0 - 180.0
            if skip_hero_deg[0] <= c_deg <= skip_hero_deg[1]:
                continue
        th0, th1 = math.radians(th0_deg), math.radians(th1_deg)
        # Twin ceramic spine girders flanking the orbital channel
        add_arc_ring_segment(bm, radius, th0, th1, +height * 0.45, width, height * 0.65, segs=8, mat_idx=0)
        add_arc_ring_segment(bm, radius, th0, th1, -height * 0.45, width, height * 0.65, segs=8, mat_idx=0)
        # Sector-end bulkhead collars & ochre focal trims
        for th_cap in (th0 + 0.012, th1 - 0.012):
            add_arc_ring_segment(bm, radius, th_cap - 0.010, th_cap + 0.010, 0.0, width * 1.42, height * 1.95, segs=2, mat_idx=0)
        # Mid-sector ochre beacon rib
        thm = 0.5 * (th0 + th1)
        add_arc_ring_segment(bm, radius, thm - 0.014, thm + 0.014, 0.0, width * 1.32, height * 1.70, segs=2, mat_idx=2)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def build_hero_ceramic_spine_mesh(name, radius, mat_ceramic, mat_ochre, mat_truss):
    """Monumental multi-deck Hero Sector bone-white ceramic orbital spine (theta in [-26, +28] deg)."""
    mesh = bpy.data.meshes.new(name)
    mesh.materials.append(mat_ceramic)  # 0
    mesh.materials.append(mat_ochre)    # 1
    mesh.materials.append(mat_truss)    # 2
    bm = bmesh.new()

    th_start = math.radians(-26.0)
    th_end = math.radians(28.0)

    # Twin massive chamfered bone-white ceramic main decks
    add_arc_ring_segment(bm, radius, th_start, th_end, +0.068, 0.044, 0.032, segs=40, mat_idx=0)
    add_arc_ring_segment(bm, radius, th_start, th_end, -0.068, 0.044, 0.032, segs=40, mat_idx=0)

    # Inner star-facing chamfered ceramic collector deck (catches blazing golden sunlight!)
    add_arc_ring_segment(bm, radius - 0.044, th_start, th_end, +0.040, 0.022, 0.016, segs=40, mat_idx=0)
    add_arc_ring_segment(bm, radius - 0.044, th_start, th_end, -0.040, 0.022, 0.016, segs=40, mat_idx=0)

    # Central dark structural core channel
    add_arc_ring_segment(bm, radius + 0.006, th_start, th_end, 0.0, 0.024, 0.105, segs=40, mat_idx=2)

    # Ribbed ceramic armor collars + ochre-gold technical trim bulkheads every 2.25 deg
    n_bays = 24
    for i in range(n_bays + 1):
        th = th_start + (th_end - th_start) * (i / n_bays)
        add_arc_ring_segment(bm, radius + 0.008, th - 0.0052, th + 0.0052, 0.0, 0.120, 0.180, segs=2, mat_idx=0)
        if i % 2 == 0:
            add_arc_ring_segment(bm, radius - 0.020, th - 0.0075, th + 0.0075, +0.078, 0.062, 0.022, segs=2, mat_idx=1)
            add_arc_ring_segment(bm, radius - 0.020, th - 0.0075, th + 0.0075, -0.078, 0.062, 0.022, segs=2, mat_idx=1)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def build_hero_fine_truss_mesh(name, radius, mat_truss, mat_ceramic, r_fine=0.00145, r_chord=0.0038):
    """
    PARAMETRIC Hero Sector high-density space-frame truss assembly (`pass_index = 31`).
    Rebuilt identically in-place for O0 (sub-pixel thin r_fine=0.00050) vs O1 (governed r_fine=0.00145)!
    """
    if name in bpy.data.meshes:
        mesh = bpy.data.meshes[name]
        mesh.clear_geometry()
    else:
        mesh = bpy.data.meshes.new(name)
    if len(mesh.materials) == 0:
        mesh.materials.append(mat_truss)    # 0
        mesh.materials.append(mat_ceramic)  # 1

    bm = bmesh.new()
    th_start = math.radians(-26.0)
    th_end = math.radians(28.0)
    n_bays = 24

    def cyl_pt(r, th, z):
        return Vector((r * math.cos(th), r * math.sin(th), z))

    for side in (-1.0, 1.0):
        z_in = side * 0.092
        z_out = side * 0.245
        r_a = radius - 0.088
        r_b = radius + 0.125
        z_mid = side * 0.168
        r_mid = radius + 0.018

        for i in range(n_bays):
            t0 = th_start + (th_end - th_start) * (i / n_bays)
            t1 = th_start + (th_end - th_start) * ((i + 1) / n_bays)
            tm = 0.5 * (t0 + t1)

            c0 = [cyl_pt(r_a, t0, z_in), cyl_pt(r_b, t0, z_in), cyl_pt(r_b, t0, z_out), cyl_pt(r_a, t0, z_out)]
            c1 = [cyl_pt(r_a, t1, z_in), cyl_pt(r_b, t1, z_in), cyl_pt(r_b, t1, z_out), cyl_pt(r_a, t1, z_out)]

            for k in range(4):
                add_cylinder_strut(bm, c0[k], c1[k], r_chord, sides=6, mat_idx=0)
            for k in range(4):
                kn = (k + 1) % 4
                add_cylinder_strut(bm, c0[k], c0[kn], r_chord * 0.72, sides=6, mat_idx=0)

            # Fine X-diagonal cross-bracing on all 4 bay faces (primary T9 thin-line anti-flicker subject!)
            for k in range(4):
                kn = (k + 1) % 4
                add_cylinder_strut(bm, c0[k], c1[kn], r_fine, sides=6, mat_idx=0)
                add_cylinder_strut(bm, c0[kn], c1[k], r_fine, sides=6, mat_idx=0)

            # Internal spatial pyramid truss web
            pm = cyl_pt(r_mid, tm, z_mid)
            for k in range(4):
                add_cylinder_strut(bm, c0[k], pm, r_fine * 0.90, sides=6, mat_idx=0)
                add_cylinder_strut(bm, c1[k], pm, r_fine * 0.90, sides=6, mat_idx=0)

            # Cantilevered collector-sail masts & fine sunlit tension stays silhouetted against star & space!
            p_mast_root = cyl_pt(r_a, tm, z_out)
            p_mast_tip = cyl_pt(r_a - 0.115, tm, z_out + side * 0.110)
            add_cylinder_strut(bm, p_mast_root, p_mast_tip, r_chord * 0.60, sides=6, mat_idx=1)
            add_cylinder_strut(bm, c0[3], p_mast_tip, r_fine * 0.88, sides=6, mat_idx=0)
            add_cylinder_strut(bm, c1[3], p_mast_tip, r_fine * 0.88, sides=6, mat_idx=0)
            add_cylinder_strut(bm, c0[0], p_mast_tip, r_fine * 0.85, sides=6, mat_idx=0)
            add_cylinder_strut(bm, c1[0], p_mast_tip, r_fine * 0.85, sides=6, mat_idx=0)

    # Inner star-facing fine truss guardrail catwalk (blazed by golden sunlight -> specular test!)
    for i in range(n_bays):
        t0 = th_start + (th_end - th_start) * (i / n_bays)
        t1 = th_start + (th_end - th_start) * ((i + 1) / n_bays)
        p_u0 = cyl_pt(radius - 0.088, t0, +0.056)
        p_d0 = cyl_pt(radius - 0.088, t0, -0.056)
        p_u1 = cyl_pt(radius - 0.088, t1, +0.056)
        p_d1 = cyl_pt(radius - 0.088, t1, -0.056)
        add_cylinder_strut(bm, p_u0, p_u1, r_chord * 0.62, sides=6, mat_idx=0)
        add_cylinder_strut(bm, p_d0, p_d1, r_chord * 0.62, sides=6, mat_idx=0)
        add_cylinder_strut(bm, p_u0, p_d0, r_fine, sides=6, mat_idx=0)
        add_cylinder_strut(bm, p_u0, p_d1, r_fine, sides=6, mat_idx=0)
        add_cylinder_strut(bm, p_d0, p_u1, r_fine, sides=6, mat_idx=0)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def build_energy_focusing_node_mesh(name, mat_ceramic, mat_ochre, mat_truss, mat_glow):
    """Monumental bone-white ceramic energy-focusing ring shroud with radial waveguides & amber core."""
    mesh = bpy.data.meshes.new(name)
    mesh.materials.append(mat_ceramic)  # 0
    mesh.materials.append(mat_ochre)    # 1
    mesh.materials.append(mat_truss)    # 2
    mesh.materials.append(mat_glow)     # 3
    bm = bmesh.new()

    n_seg = 16
    r_in, r_out = 0.115, 0.162
    hx = 0.048
    rings = []
    for i in range(n_seg):
        a = 2.0 * math.pi * i / n_seg
        ca, sa = math.cos(a), math.sin(a)
        rings.append((
            bm.verts.new((+hx, r_in * ca, r_in * sa)),
            bm.verts.new((+hx * 0.78, r_out * ca, r_out * sa)),
            bm.verts.new((-hx * 0.78, r_out * ca, r_out * sa)),
            bm.verts.new((-hx, r_in * ca, r_in * sa)),
        ))

    for i in range(n_seg):
        j = (i + 1) % n_seg
        for k in range(4):
            kn = (k + 1) % 4
            bm.faces.new((rings[i][k], rings[j][k], rings[j][kn], rings[i][kn])).material_index = 0 if k in (0, 1, 2) else 1

    r_g1, r_g2 = 0.096, 0.112
    gr = []
    for i in range(n_seg):
        a = 2.0 * math.pi * i / n_seg
        ca, sa = math.cos(a), math.sin(a)
        gr.append((
            bm.verts.new((+0.024, r_g1 * ca, r_g1 * sa)),
            bm.verts.new((+0.024, r_g2 * ca, r_g2 * sa)),
            bm.verts.new((-0.024, r_g2 * ca, r_g2 * sa)),
            bm.verts.new((-0.024, r_g1 * ca, r_g1 * sa)),
        ))
    for i in range(n_seg):
        j = (i + 1) % n_seg
        for k in range(4):
            kn = (k + 1) % 4
            bm.faces.new((gr[i][k], gr[j][k], gr[j][kn], gr[i][kn])).material_index = 3

    for i in range(8):
        a = 2.0 * math.pi * i / 8.0
        add_cylinder_strut(bm, (0.0, 0.024 * math.cos(a), 0.024 * math.sin(a)), (0.0, 0.114 * math.cos(a), 0.114 * math.sin(a)), 0.0058, sides=6, mat_idx=2)

    add_cylinder_strut(bm, (-0.095, 0.0, 0.0), (+0.095, 0.0, 0.0), 0.025, sides=8, mat_idx=1)
    add_cylinder_strut(bm, (-0.044, 0.0, 0.0), (+0.044, 0.0, 0.0), 0.034, sides=8, mat_idx=3)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def sail_transform_on_sphere(r, theta, z_off, bank_deg=0.0, twist_deg=0.0, scale=1.0):
    pos = Vector((r * math.cos(theta), r * math.sin(theta), z_off))
    z_axis = (-pos).normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(z_axis.z) < 0.95 else Vector((1.0, 0.0, 0.0))
    x_axis = ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()
    rot = Matrix((x_axis, y_axis, z_axis)).transposed().to_4x4()
    if abs(bank_deg) > 1e-5:
        rot = rot @ Matrix.Rotation(math.radians(bank_deg), 4, "X")
    if abs(twist_deg) > 1e-5:
        rot = rot @ Matrix.Rotation(math.radians(twist_deg), 4, "Z")
    return Matrix.Translation(pos) @ rot @ Matrix.Scale(scale, 4)


# ---------------------------------------------------------------------------
# Main Scene Assembly
# ---------------------------------------------------------------------------

def main():
    t0 = time.perf_counter()
    args = parse_args()
    spec = json.loads(Path(args.spec_json).read_text(encoding="utf-8"))

    clear_scene()
    scene = bpy.context.scene

    # Cycles Settings (Deterministic, Zero OIDN, Fast Analytical Style E)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.cycles.use_persistent_data = True
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.samples = 12
    scene.cycles.seed = 0
    scene.cycles.use_animated_seed = False
    scene.cycles.max_bounces = 1
    scene.cycles.diffuse_bounces = 0
    scene.cycles.glossy_bounces = 0
    scene.cycles.transmission_bounces = 0
    scene.cycles.volume_bounces = 0
    scene.cycles.transparent_max_bounces = 8
    scene.cycles.pixel_filter_type = "GAUSSIAN"
    scene.cycles.filter_width = 1.50

    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.fps = 24
    scene.frame_start = 0
    scene.frame_end = 95
    scene.frame_set(42)
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"

    scene.view_settings.view_transform = "Filmic"
    try:
        scene.view_settings.look = "Medium High Contrast"
    except Exception:
        scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0

    col_star = get_or_create_collection("01_Star_And_Corona")
    col_bands = get_or_create_collection("02_Dyson_Swarm_Bands")
    col_hero = get_or_create_collection("03_Hero_Sector_Truss_Detail")
    col_cams = get_or_create_collection("04_Cameras_And_Lights")

    brush_img = load_brush_image(args.brush_tex)
    build_cosmic_oil_world(scene, brush_img)

    # Style E Analytical-Solar Materials (Warm Sunlit Gold/Ivory vs Deep Cosmic Cobalt Shadow!)
    mat_ceramic = build_style_e_solar_shader(
        "Mat_Ceramic_BoneWhite",
        brush_img,
        albedo_dark=(0.64, 0.59, 0.50),
        albedo_light=(0.94, 0.90, 0.81),
        sun_tint=(1.00, 0.88, 0.64),
        shadow_tint=(0.14, 0.30, 0.62),
        sun_gain=1.78,
        shadow_gain=0.40,
        rim_color=(1.00, 0.74, 0.34),
        rim_gain=0.38,
        spec_color=(1.00, 0.92, 0.76),
        spec_exp=26.0,
        spec_gain=0.32,
        bump_strength=0.28,
        scale_lo=2.4,
        scale_hi=9.5,
        ao_dist=0.20,
        ao_strength=0.68,
        ao_samples=2,
    )
    mat_ochre_sail = build_style_e_solar_shader(
        "Mat_OchreSail_Gold",
        brush_img,
        albedo_dark=(0.58, 0.25, 0.05),
        albedo_light=(0.96, 0.64, 0.15),
        sun_tint=(1.00, 0.84, 0.48),
        shadow_tint=(0.34, 0.19, 0.44),
        sun_gain=2.12,
        shadow_gain=0.46,
        rim_color=(1.00, 0.66, 0.18),
        rim_gain=0.62,
        spec_color=(1.00, 0.82, 0.42),
        spec_exp=28.0,
        spec_gain=0.78,
        bump_strength=0.20,
        scale_lo=3.8,
        scale_hi=13.0,
        ao_dist=0.14,
        ao_strength=0.58,
        ao_samples=2,
        obj_var=0.16,
    )
    mat_truss = build_style_e_solar_shader(
        "Mat_Truss_Graphite",
        brush_img,
        albedo_dark=(0.16, 0.20, 0.28),
        albedo_light=(0.44, 0.48, 0.55),
        sun_tint=(1.00, 0.85, 0.56),
        shadow_tint=(0.12, 0.28, 0.62),
        sun_gain=1.65,
        shadow_gain=0.44,
        rim_color=(1.00, 0.70, 0.30),
        rim_gain=0.42,
        spec_color=(1.00, 0.88, 0.64),
        spec_exp=22.0,     # O1 governed satin (O0 overrides to 180.0 / gain 3.2!)
        spec_gain=0.68,
        bump_strength=0.18,
        scale_lo=4.5,
        scale_hi=15.0,
        ao_dist=0.12,
        ao_strength=0.60,
        ao_samples=2,
    )
    mat_glow = build_style_e_solar_shader(
        "Mat_EnergyCore_Glow",
        brush_img,
        albedo_dark=(0.95, 0.46, 0.08),
        albedo_light=(1.00, 0.86, 0.38),
        sun_gain=1.0,
        shadow_gain=0.8,
        rim_gain=0.2,
        spec_gain=0.0,
        bump_strength=0.0,
        ao_strength=0.0,
        self_emit_col=(1.00, 0.60, 0.14),
        self_emit_gain=3.8,
    )
    mat_star = build_star_photosphere_material(brush_img)

    # -----------------------------------------------------------------------
    # 1. Star Photosphere (R_star = 1.0) + Multi-Layer Painterly Solar Corona
    # -----------------------------------------------------------------------
    def add_uv_sphere(name, radius, segs, rings, mat, col, pass_idx=1):
        mesh = bpy.data.meshes.new(f"Mesh_{name}")
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=radius)
        for f in bm.faces:
            f.smooth = True
        bm.to_mesh(mesh)
        bm.free()
        mesh.materials.append(mat)
        obj = bpy.data.objects.new(name, mesh)
        col.objects.link(obj)
        obj.pass_index = pass_idx
        obj.visible_shadow = False
        obj.visible_diffuse = False
        obj.visible_glossy = False
        obj.visible_transmission = False
        return obj

    add_uv_sphere("Star_Photosphere_R1", 1.00, 64, 32, mat_star, col_star, pass_idx=1)

    corona_layers = [
        ("Star_Corona_Inner",  1.09, (1.00, 0.68, 0.18), 1.35, 2.3, 7.5, 0.36),
        ("Star_Corona_Mid",    1.34, (0.98, 0.42, 0.08), 0.68, 3.2, 4.8, 0.45),
        ("Star_Corona_Outer",  1.75, (0.86, 0.28, 0.05), 0.28, 4.0, 3.2, 0.42),
        ("Star_Corona_Halo",   2.35, (0.55, 0.18, 0.06), 0.10, 4.8, 2.0, 0.30),
    ]
    for cname, crad, ccol, cstr, cpow, cnsc, cnamt in corona_layers:
        cmat = build_corona_shell_material(f"Mat_{cname}", ccol, cstr, cpow, cnsc, cnamt)
        add_uv_sphere(cname, crad, 48, 24, cmat, col_star, pass_idx=2)

    # -----------------------------------------------------------------------
    # 2. 4 Multi-Inclination Orbital Bands with ~3,900 Instanced Hex Sails
    # -----------------------------------------------------------------------
    # Sleek architectural-scale hex sail for macro orbital ribbons (r = 0.027)
    shared_sail_mesh = create_shared_hex_sail_mesh(
        "Mesh_HexSail_Ochre_Instanced", mat_ochre_sail, mat_truss, radius=0.027, thickness=0.0052
    )
    # Detailed slightly larger hex sail for Hero Sector articulated collector banks (r = 0.044)
    hero_sail_mesh = create_shared_hex_sail_mesh(
        "Mesh_HexSail_Hero_Detail", mat_ochre_sail, mat_truss, radius=0.044, thickness=0.0072
    )

    band_configs = [
        # name, R, rot_euler_deg, pass_id, delta_rad_96f, z_rows, cols_per_sec, skip_hero
        ("Band_A_Eq",       3.20, (0.0,   0.0,   0.0),  10, 0.075, [-0.19, -0.13, -0.07, 0.07, 0.13, 0.19], 26, (-27.0, 29.0)),
        ("Band_B_IncP24",   3.06, (26.0,  8.0,  15.0),  11, 0.088, [-0.11, -0.04, 0.04, 0.11],               22, None),
        ("Band_C_IncM28",   3.36, (-30.0, 14.0, -12.0), 12, 0.064, [-0.11, -0.04, 0.04, 0.11],               22, None),
        ("Band_D_PolarP52", 3.16, (54.0, -22.0,  7.5),  13, 0.052, [-0.05, 0.05],                            20, None),
    ]

    band_spin_empties = {}
    total_instanced_sails = 0
    band_sail_counts = {}

    for bname, brad, (rx, ry, rz), pid, delta_rad, z_rows, cols_per_sec, skip_hero in band_configs:
        e_plane = bpy.data.objects.new(f"{bname}_Plane", None)
        e_plane.empty_display_type = "PLAIN_AXES"
        e_plane.rotation_euler = Euler((math.radians(rx), math.radians(ry), math.radians(rz)), "XYZ")
        col_bands.objects.link(e_plane)

        e_spin = bpy.data.objects.new(f"{bname}_Spin", None)
        e_spin.empty_display_type = "CIRCLE"
        e_spin.parent = e_plane
        col_bands.objects.link(e_spin)
        band_spin_empties[bname] = e_spin

        e_spin.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
        e_spin.keyframe_insert(data_path="rotation_euler", index=2, frame=0)
        e_spin.rotation_euler = Euler((0.0, 0.0, delta_rad), "XYZ")
        e_spin.keyframe_insert(data_path="rotation_euler", index=2, frame=95)
        if e_spin.animation_data and e_spin.animation_data.action:
            for fc in e_spin.animation_data.action.fcurves:
                fc.extrapolation = "LINEAR"
                for kp in fc.keyframe_points:
                    kp.interpolation = "LINEAR"

        spine_w = 0.038 if bname == "Band_A_Eq" else 0.028
        spine_h = 0.028 if bname == "Band_A_Eq" else 0.020
        spine_mesh = build_orbital_band_spine_mesh(
            f"Mesh_{bname}_Spine", brad, mat_ceramic, mat_truss, mat_ochre_sail,
            skip_hero_deg=skip_hero, width=spine_w, height=spine_h
        )
        spine_obj = bpy.data.objects.new(f"{bname}_Spine", spine_mesh)
        spine_obj.parent = e_spin
        spine_obj.pass_index = pid
        col_bands.objects.link(spine_obj)

        b_cnt = 0
        for sec in range(12):
            sec_center_deg = sec * 30.0
            th_a_deg = sec_center_deg - 11.4
            th_b_deg = sec_center_deg + 11.4
            for r_idx, z_val in enumerate(z_rows):
                for c_idx in range(cols_per_sec):
                    u = (c_idx + (0.5 if r_idx % 2 == 1 else 0.0)) / cols_per_sec
                    th_deg = th_a_deg + (th_b_deg - th_a_deg) * u
                    th_norm = (th_deg + 180.0) % 360.0 - 180.0
                    if skip_hero is not None and skip_hero[0] <= th_norm <= skip_hero[1]:
                        continue
                    r_jit = brad + (0.028 if (r_idx + c_idx) % 2 == 0 else -0.028)
                    bank = 10.0 * math.sin(c_idx * 1.1 + r_idx * 1.9 + sec)
                    twist = 12.0 * math.cos(c_idx * 0.8 - r_idx * 1.5)
                    sc = 0.86 + 0.26 * (((sec * 7 + c_idx * 3 + r_idx * 5) % 5) / 4.0)

                    sobj = bpy.data.objects.new(f"{bname}_Sail_S{sec:02d}_{r_idx}_{c_idx:02d}", shared_sail_mesh)
                    sobj.parent = e_spin
                    sobj.matrix_local = sail_transform_on_sphere(
                        r_jit, math.radians(th_deg), z_val, bank_deg=bank, twist_deg=twist, scale=sc
                    )
                    sobj.pass_index = pid
                    col_bands.objects.link(sobj)
                    b_cnt += 1
                    total_instanced_sails += 1

        band_sail_counts[bname] = b_cnt

    # -----------------------------------------------------------------------
    # 3. Hero Sector High-Detail Assembly (Parented to Band_A_Eq_Spin!)
    # -----------------------------------------------------------------------
    hero_parent = band_spin_empties["Band_A_Eq"]

    hero_spine_mesh = build_hero_ceramic_spine_mesh(
        "Mesh_Hero_Ceramic_Spine", 3.20, mat_ceramic, mat_ochre_sail, mat_truss
    )
    hero_spine_obj = bpy.data.objects.new("Hero_Sector_Ceramic_Spine", hero_spine_mesh)
    hero_spine_obj.parent = hero_parent
    hero_spine_obj.pass_index = 30
    col_hero.objects.link(hero_spine_obj)

    o1_cfg = spec["t9_variants"]["O1"]
    hero_truss_mesh = build_hero_fine_truss_mesh(
        "Mesh_Hero_Fine_Truss_Struts",
        3.20,
        mat_truss,
        mat_ceramic,
        r_fine=o1_cfg.get("fine_strut_radius", 0.00145),
        r_chord=o1_cfg.get("chord_strut_radius", 0.0038),
    )
    hero_truss_obj = bpy.data.objects.new("Hero_Sector_Fine_Truss_Struts", hero_truss_mesh)
    hero_truss_obj.parent = hero_parent
    hero_truss_obj.pass_index = 31
    col_hero.objects.link(hero_truss_obj)

    # Hero Articulated Hex-Sail Panel Banks (angled slightly to catch warm solar glints!)
    hero_sail_cnt = 0
    hero_z_tiers = [(-0.275, 3.25), (-0.172, 3.12), (+0.172, 3.12), (+0.275, 3.25)]
    for t_idx, (zv, rv) in enumerate(hero_z_tiers):
        for k in range(36):
            th_deg = -25.0 + 52.0 * (k / 35.0)
            if abs(zv) < 0.20 and any(abs(th_deg - nd) < 2.8 for nd in (-14.0, 0.0, 14.0)):
                continue
            sobj = bpy.data.objects.new(f"Hero_SailBank_T{t_idx}_{k:02d}", hero_sail_mesh)
            sobj.parent = hero_parent
            bank = 16.0 if zv > 0 else -16.0
            sobj.matrix_local = sail_transform_on_sphere(
                rv, math.radians(th_deg), zv, bank_deg=bank, twist_deg=0.0, scale=1.0
            )
            sobj.pass_index = 32
            col_hero.objects.link(sobj)
            hero_sail_cnt += 1
            total_instanced_sails += 1

    # Monumental Energy-Focusing Collector Nodes (`pass_index = 33`)
    node_mesh = build_energy_focusing_node_mesh(
        "Mesh_Hero_Energy_Focusing_Node", mat_ceramic, mat_ochre_sail, mat_truss, mat_glow
    )
    for n_idx, nd_deg in enumerate((-14.0, 0.0, 14.0)):
        th = math.radians(nd_deg)
        nobj = bpy.data.objects.new(f"Hero_Energy_Node_{n_idx:02d}", node_mesh)
        nobj.parent = hero_parent
        nobj.location = (3.21 * math.cos(th), 3.21 * math.sin(th), 0.0)
        nobj.rotation_euler = Euler((0.0, 0.0, th), "XYZ")
        nobj.pass_index = 33
        col_hero.objects.link(nobj)

    # -----------------------------------------------------------------------
    # 4. Two Locked Complementary Cameras (Sweeping Golden-Ratio Space Opera!)
    # -----------------------------------------------------------------------
    def add_camera(name, loc, target, lens_mm, roll_deg=0.0, clip_start=0.02, clip_end=100.0):
        cdata = bpy.data.cameras.new(name)
        cdata.lens = lens_mm
        cdata.sensor_width = 36.0
        cdata.clip_start = clip_start
        cdata.clip_end = clip_end
        cobj = bpy.data.objects.new(name, cdata)
        cobj.matrix_world = look_at_matrix(loc, target, roll_deg=roll_deg)
        col_cams.objects.link(cobj)
        return cobj

    # Shot 1: Monumental wide stellar-system establishing shot
    # Star on golden-ratio left-center, sweeping sunlit gold vs cobalt-shadowed Dyson bands framing negative space!
    cam_shot1 = add_camera(
        "Cam_H8b_Shot1_SystemEstablishing",
        loc=(5.95, -6.15, 2.22),
        target=(0.64, 0.42, -0.02),
        lens_mm=33.0,
        roll_deg=-11.0,
    )

    # Shot 2: Dramatic low-angle Hero Sector close-up!
    # Blazing golden star arc & fiery corona curve cleanly along the LEFT 22% of frame while the
    # towering Hero Sector (bone-white ceramic spine, dense fine cross-bracing trusses, ochre hex-sail
    # banks, and glowing Energy Focusing Nodes) sweeps diagonally across CENTER-RIGHT against deep cobalt space!
    cam_shot2 = add_camera(
        "Cam_H8b_Shot2_HeroSectorCloseUp",
        loc=(3.55, -1.55, -0.45),
        target=(2.05, 0.82, 0.06),
        lens_mm=30.0,
        roll_deg=7.5,
    )

    scene.camera = cam_shot1

    vl = scene.view_layers[0]
    vl.use_pass_z = True
    vl.use_pass_object_index = True
    vl.use_pass_vector = True
    scene.render.use_motion_blur = False

    out_blend = Path(args.out_blend)
    out_blend.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend.resolve()))

    preview_timings = {}
    if args.preview_dir:
        pdir = Path(args.preview_dir)
        pdir.mkdir(parents=True, exist_ok=True)
        scene.render.resolution_x = 960
        scene.render.resolution_y = 540
        scene.cycles.samples = 6
        scene.frame_set(42)
        for cname, cam in [("shot1_preview", cam_shot1), ("shot2_preview", cam_shot2)]:
            ts = time.perf_counter()
            scene.camera = cam
            scene.render.filepath = str((pdir / f"{cname}.png").resolve())
            bpy.ops.render.render(write_still=True)
            preview_timings[cname] = round(time.perf_counter() - ts, 2)

    elapsed = round(time.perf_counter() - t0, 2)
    audit = {
        "schema": "starfire.h8b.step2_scene_build_audit.v2",
        "elapsed_sec": elapsed,
        "blend_path_rel": "assets/scenes/h8b_dyson_swarm_styleE.blend",
        "blend_bytes": out_blend.stat().st_size,
        "total_instanced_hex_sails": total_instanced_sails,
        "band_sail_counts": band_sail_counts,
        "hero_sail_bank_count": hero_sail_cnt,
        "hero_truss_verts": len(hero_truss_mesh.vertices),
        "hero_truss_polys": len(hero_truss_mesh.polygons),
        "cameras": {
            "Cam_H8b_Shot1_SystemEstablishing": {
                "location": [round(v, 4) for v in cam_shot1.location],
                "lens_mm": cam_shot1.data.lens,
            },
            "Cam_H8b_Shot2_HeroSectorCloseUp": {
                "location": [round(v, 4) for v in cam_shot2.location],
                "lens_mm": cam_shot2.data.lens,
            },
        },
        "preview_timings_sec": preview_timings,
    }
    Path(args.audit_json).parent.mkdir(parents=True, exist_ok=True)
    Path(args.audit_json).write_text(json.dumps(audit, indent=2), encoding="utf-8")
    print("=== H8B STEP 2 (v2 POLISHED) SCENE BUILD COMPLETE ===")
    print(json.dumps(audit, indent=2))


if __name__ == "__main__":
    main()
