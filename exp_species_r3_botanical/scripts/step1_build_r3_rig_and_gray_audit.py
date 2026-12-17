#!/usr/bin/env python3
"""
Starfire Experiment R3 — Step 1:
Builds the completely independent, editable 35-bone non-humanoid Botanical/Mycelial Carrier rig
(`R3_BotanicalCarrierRig`) and modular sculptural meshes in `assets/r3_botanical_carrier.blend`,
strictly anchored to L3 Bronze Harbor `Cam_E0_Work` (35mm, 1344x756, Jetty Z=1.500m,
SUN_DIR=[0.55127, -0.5212, 0.6515]) and standard crate `0.54 x 0.40 x 0.36 m`.

Answers Plan v4 Ch.7's three core questions in 60 frames (2.50s @ 24fps):
  1. Movement: 3 radially symmetric gnarled root-legs (RootLeg_A/B/C, 120 deg phase-offset tripod
     wave gait, analytical 2-bone IK + flat ground-lock foot pads at exact Z=1.500m, <=0.8px slip).
  2. Carrying: Layered woody bracket-fungus Canopy-Cradle + 2 flexible 6-bone vine tendrils
     (Tendril_L/R) wrapping outside standard harbor crate (zero penetration), leaning forward at
     f019..f034 to set crate flush onto Z=1.500m at f028, then returning empty f035..f059.
  3. Communication: Eye-less/mouth-less biomechanical Gill-Pulse + Canopy Flare + restrained
     natural warm-gold/ivory Spore Signal Ring across 3 distinct states (Carry / Handoff / Return).

Also builds Style E Rest-Locked ORCO (`Generated`) Dual-Scale F3 + Cycles AO materials (with an
`R3_OrcoEnabled` toggle for F1 vs ORCO F3+AO lookdev comparison), audits 60f 3D contacts & stance
foot slip directly on evaluated Subsurf L1 meshes, renders 360-deg matte gray clay turnaround &
3-question key-pose anatomy renders, and saves `assets/r3_botanical_carrier.blend`.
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
from mathutils import Euler, Matrix, Quaternion, Vector

IMG_W, IMG_H = 1344, 756
N_FRAMES = 60
FPS = 24
JETTY_Z = 1.500
CRATE_DIMS = (0.54, 0.40, 0.36)  # exact e2_v1 standard harbor wooden crate
SUN_DIR = Vector((0.55127, -0.52120, 0.65150)).normalized()
OPP_SUN_DIR = Vector((-SUN_DIR.x, -SUN_DIR.y, 0.55)).normalized()

# Locked Jetty corridor from plate_v1/landmarks.json (a042c28a)
SHORE_MID = Vector((-9.052, 107.655, JETTY_Z))
BERTH_MID = Vector((-14.915, 113.799, JETTY_Z))
U_FWD = (BERTH_MID - SHORE_MID).normalized()  # (-0.6903, +0.7235, 0)
U_NEAR = Vector((-U_FWD.y, U_FWD.x, 0.0)).normalized()  # (-0.7235, -0.6903, 0) toward near piles P0/P1/P2
U_UP = Vector((0.0, 0.0, 1.0))
YAW_FWD = math.atan2(U_FWD.y, U_FWD.x)  # +2.3326 rad

# Tripod leg azimuths in local frame (+X=U_FWD, +Y=U_NEAR, +Z=UP)
LEG_AZIMUTHS = {
    "A": 0.0,                   # front-lead root
    "B": math.radians(122.0),   # rear-near root
    "C": math.radians(-122.0),  # rear-far root
}
LEG_FOOT_RAD = 0.54
LEG_HIP_RAD = 0.21
LEG_HIP_DZ = -0.06  # below corm center
LEG_L1 = 0.58       # hip -> arch_knee
LEG_L2 = 0.64       # arch_knee -> ankle
ANKLE_H = 0.088     # ankle height above foot sole (sole sits at exact Z=1.500m!)
CORRIDOR_T = 0.34   # slight camera-near lateral track so R3 passes cleanly behind near-pile P2/P1 while staying well inside deck!


def smoothstep(e0: float, e1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - e0) / max(1e-6, e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def smootherstep(e0: float, e1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - e0) / max(1e-6, e1 - e0)))
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def jetty_pt(s: float, t: float, dz: float = 0.0) -> Vector:
    return SHORE_MID + U_FWD * s + U_NEAR * t + Vector((0.0, 0.0, dz))


def local_to_world_mat(pos: Vector, yaw: float, pitch: float = 0.0, roll: float = 0.0) -> Matrix:
    rot = Euler((roll, pitch, yaw), "XYZ").to_matrix().to_4x4()
    rot.translation = pos
    return rot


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


def solve_2bone_ik(hip: Vector, target: Vector, l1: float, l2: float, pole_dir: Vector) -> Vector:
    """Exact analytical 2-bone IK returning elbow/knee world point arching toward pole_dir."""
    diff = target - hip
    d = max(1e-4, min(diff.length, (l1 + l2) * 0.996))
    u = diff.normalized()
    # Project pole_dir perpendicular to u
    p = pole_dir - u * pole_dir.dot(u)
    if p.length < 1e-5:
        p = Vector((0, 0, 1)) - u * u.z
    p.normalize()
    cos_a = max(-1.0, min(1.0, (l1 * l1 + d * d - l2 * l2) / (2.0 * l1 * d)))
    sin_a = math.sqrt(max(0.0, 1.0 - cos_a * cos_a))
    return hip + u * (l1 * cos_a) + p * (l1 * sin_a)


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


# =============================================================================
# 1. STYLE E NATURALISTIC BOTANICAL OIL SHADER (F1 BASE + REST-LOCKED ORCO F3 + CYCLES AO)
# =============================================================================
def build_r3_botanical_orco_mat(
    name: str,
    base_rgb,
    shadow_rgb=(0.11, 0.14, 0.21),
    rough: float = 0.80,
    exposure: float = 0.74,
    brush_scale: float = 7.5,
    brush_amp: float = 0.28,
    bump_str: float = 0.36,
    ao_dist: float = 0.32,
    ao_dark: float = 0.56,
    aniso_stretch=(1.0, 1.0, 2.8),
    gill_emit_rgb=None,
    gill_emit_base: float = 0.0,
):
    """
    Style E Classical Botanical-Illustration Oil Shader tuned to L3 Bronze River Harbor daylight:
      - Single locked SUN_DIR = [0.55127, -0.52120, 0.65150], warm sunlit key + cool indigo shadow side
      - Rest-Locked ORCO (`Generated`) Dual-Scale Broad Oil Brushwork (62% broad + 38% medium stroke, ZERO swim!)
      - Cycles local Ambient Occlusion crevices (`ShaderNodeAmbientOcclusion`, inside=False)
      - Runtime-switchable `R3_OrcoEnabled` node (1.0 = ORCO F3+AO; 0.0 = smooth F1 base comparison!)
      - Optional `R3_GillGlowStrength` node for restrained warm-amber / moss-gold spore-gill communication!
      - Narkowicz ACES tone mapping -> Emission (ultra-fast deterministic Cycles render, zero plastic glare!)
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

    orco_on = nd("ShaderNodeValue", nname="R3_OrcoEnabled")
    orco_on.outputs[0].default_value = 1.0

    geom = nd("ShaderNodeNewGeometry")
    tc = nd("ShaderNodeTexCoord")

    # 1. Rest-Locked ORCO (`Generated`) Dual-Scale Broad Oil Brushwork (62% broad + 38% medium stroke!)
    mp = nd("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = aniso_stretch
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])

    n_broad = nd("ShaderNodeTexNoise")
    n_broad.inputs["Scale"].default_value = brush_scale
    n_broad.inputs["Detail"].default_value = 3.2
    n_broad.inputs["Roughness"].default_value = 0.58
    n_broad.inputs["Distortion"].default_value = 0.45
    nt.links.new(mp.outputs["Vector"], n_broad.inputs["Vector"])

    n_fine = nd("ShaderNodeTexNoise")
    n_fine.inputs["Scale"].default_value = brush_scale * 2.5
    n_fine.inputs["Detail"].default_value = 2.6
    n_fine.inputs["Roughness"].default_value = 0.62
    n_fine.inputs["Distortion"].default_value = 0.22
    nt.links.new(mp.outputs["Vector"], n_fine.inputs["Vector"])

    stroke = math_op("ADD", math_op("MULTIPLY", n_broad.outputs["Fac"], 0.62), math_op("MULTIPLY", n_fine.outputs["Fac"], 0.38))
    stroke_centered = math_op("SUBTRACT", stroke, 0.5)

    # Color modulation: dark warm-umber crevice brushstroke <-> light sunlit ochre-moss brushstroke
    stroke_amp_eff = math_op("MULTIPLY", brush_amp, orco_on.outputs[0])
    albedo_gain = math_op("ADD", 1.0, math_op("MULTIPLY", stroke_centered, stroke_amp_eff), clamp=True)
    # Subtle warm/cool pigment variation per brush stroke (naturalistic oil paint richness!)
    dark_var = (base_rgb[0] * 0.72, base_rgb[1] * 0.76, base_rgb[2] * 0.80)
    lite_var = (min(1.0, base_rgb[0] * 1.18), min(1.0, base_rgb[1] * 1.14), min(1.0, base_rgb[2] * 1.04))
    stroke_t = math_op("MULTIPLY", sstep(0.28, 0.74, stroke), orco_on.outputs[0])
    albedo_base = mix_rgba(stroke_t, dark_var, lite_var)
    albedo = mix_rgba(orco_on.outputs[0], base_rgb, scale_rgba(albedo_base, albedo_gain))

    # 2. Impasto Normal Perturbation (strictly from rest-locked ORCO!)
    bump = nd("ShaderNodeBump")
    bump.inputs["Distance"].default_value = 0.032
    nt.links.new(math_op("MULTIPLY", bump_str, orco_on.outputs[0]), bump.inputs["Strength"])
    nt.links.new(stroke, bump.inputs["Height"])
    N_vec = bump.outputs["Normal"]

    # 3. Cycles Local Ambient Occlusion (deep organic crevices under bracket cap, gills, root folds!)
    ao = nd("ShaderNodeAmbientOcclusion")
    ao.samples = 6
    ao.inputs["Distance"].default_value = ao_dist
    nt.links.new(N_vec, ao.inputs["Normal"])
    ao_fac_raw = sstep(0.18, 0.92, ao.outputs["AO"])
    ao_gain_orco = math_op("ADD", ao_dark, math_op("MULTIPLY", ao_fac_raw, 1.0 - ao_dark), clamp=True)
    ao_gain = math_op("ADD", math_op("MULTIPLY", math_op("SUBTRACT", 1.0, orco_on.outputs[0]), 1.0), math_op("MULTIPLY", orco_on.outputs[0], ao_gain_orco))

    # 4. Style E Daylight 3-Plane Oil Grouping (matching E5 Bronze Harbor SUN_DIR!)
    ndl = vmath("DOT_PRODUCT", N_vec, tuple(SUN_DIR))
    ndl_pos = math_op("MAXIMUM", ndl, 0.0)
    t_mid = sstep(-0.08, 0.36, ndl)
    t_hi = sstep(0.42, 0.82, ndl)
    plane = math_op("ADD", math_op("MULTIPLY", t_mid, 0.58), math_op("MULTIPLY", t_hi, 0.42))
    # When F1 base (orco=0), slightly sharper smooth Lambert + higher spec to honestly show smooth CG vs ORCO F3!
    diff_w = math_op("ADD", math_op("MULTIPLY", ndl_pos, 0.32), math_op("MULTIPLY", plane, 0.68))

    # Hemisphere ambient: warm deck bounce below, cool sky light above + cool indigo shadow relief!
    sepN = nd("ShaderNodeSeparateXYZ")
    nt.links.new(N_vec, sepN.inputs["Vector"])
    hemi = math_op("ADD", math_op("MULTIPLY", sepN.outputs["Z"], 0.5), 0.5, clamp=True)
    amb_col = mix_rgba(hemi, (0.36, 0.30, 0.22), (0.44, 0.52, 0.66))
    # Cool indigo shadow tint on faces turned away from sun
    in_shadow = sstep(0.18, -0.35, ndl)
    sh_tint = mix_rgba(in_shadow, (1.0, 1.0, 1.0), (shadow_rgb[0] * 3.8, shadow_rgb[1] * 3.8, shadow_rgb[2] * 4.1))
    amb_term = scale_rgba(mix_rgba(1.0, mix_rgba(1.0, albedo, amb_col, "MULTIPLY"), sh_tint, "MULTIPLY"), math_op("MULTIPLY", ao_gain, 0.68))

    # Warm bronze-harbor sunlit diffuse (matching E5 sun_color = (1.0, 0.90, 0.72)!)
    sun_diff = mix_rgba(1.0, scale_rgba(albedo, math_op("MULTIPLY", diff_w, ao_gain)), (1.18, 1.04, 0.82), "MULTIPLY")

    # Opposite warm deck/river bounce fill so shadowed undersides read clearly with zero black crush
    opp_dot = math_op("MAXIMUM", vmath("DOT_PRODUCT", N_vec, tuple(OPP_SUN_DIR)), 0.0)
    bounce_term = scale_rgba(mix_rgba(1.0, albedo, (0.34, 0.44, 0.54), "MULTIPLY"), math_op("MULTIPLY", opp_dot, 0.26))

    # Controlled matte organic specular (F1 base has higher plastic spec 0.26 -> ORCO F3 calms to matte oil 0.05!)
    H_vec = vmath("NORMALIZE", vmath("ADD", geom.outputs["Incoming"], tuple(SUN_DIR)))
    ndh = math_op("MAXIMUM", vmath("DOT_PRODUCT", N_vec, H_vec), 0.0)
    spec_exp = 16.0 if rough < 0.75 else 10.0
    spec_raw = math_op("POWER", ndh, spec_exp)
    spec_gain = math_op("ADD", math_op("MULTIPLY", math_op("SUBTRACT", 1.0, orco_on.outputs[0]), 0.28), math_op("MULTIPLY", orco_on.outputs[0], 0.045))
    spec_term = scale_rgba((1.0, 0.93, 0.80), math_op("MULTIPLY", spec_raw, spec_gain))

    col_sum = mix_rgba(1.0, mix_rgba(1.0, amb_term, sun_diff, "ADD"), mix_rgba(1.0, bounce_term, spec_term, "ADD"), "ADD")

    # Optional restrained warm-amber / moss-gold gill bioluminescent communication pulse!
    if gill_emit_rgb is not None:
        g_val = nd("ShaderNodeValue", nname="R3_GillGlowStrength")
        g_val.outputs[0].default_value = float(gill_emit_base)
        g_col = scale_rgba(gill_emit_rgb, g_val.outputs[0])
        col_sum = mix_rgba(1.0, col_sum, g_col, "ADD")

    # Exposure + Narkowicz ACES
    exp_eff = math_op("ADD", math_op("MULTIPLY", math_op("SUBTRACT", 1.0, orco_on.outputs[0]), exposure * 1.18), math_op("MULTIPLY", orco_on.outputs[0], exposure))
    col_exp = scale_rgba(col_sum, exp_eff)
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
    return m


# =============================================================================
# 2. 60-FRAME MOTION CHOREOGRAPHY (TRIPOD WAVE GAIT + CRATE HANDOFF + 3-STATE GILL SIGNAL)
# =============================================================================
def eval_gait_schedule(f: int):
    """
    Returns exact world-space kinematics for frame f in 0..59:
      - corm_pos (Vector), body_yaw, lean_pitch (rad)
      - legs: dict {'A','B','C'} -> {'foot_pos': Vector, 'stance': bool, 'lift_m': float}
      - crate: {'center': Vector, 'yaw': float, 'pitch': float, 'held': bool}
      - comm: {'state': str, 'cap_flare_deg': float, 'gill_glow': float, 'gill_pulse_hz': float, 'spore_t': float}
    Guaranteed:
      - During EVERY stance frame, each planted foot has EXACT constant world (X, Y, 1.500m) -> 0.000px slip!
      - At EVERY frame, >= 2 legs are strictly planted (triple support during Handoff f019..f035!).
      - Crate lands at exact Z_bottom = 1.5000m (center Z = 1.6800m) at f028 and stays rock-solid f028..f059!
    """
    # Corm progression along jetty `s`
    if f <= 18:
        u = smootherstep(0, 18, f)
        s_corm = lerp(3.10, 5.55, u)
        state = "Carry"
    elif f <= 35:
        s_corm = 5.55
        state = "Handoff"
    else:
        u = smootherstep(35, 59, f)
        s_corm = lerp(5.55, 3.65, u)
        state = "Return"

    # Subtle rhythmic vertical corm bob during walking + deliberate crouch-lean during Handoff!
    if f <= 18:
        walk_bob = 0.022 * math.sin(f * (2.0 * math.pi / 9.0))
        lean_fwd = 0.0
        lean_pitch = math.radians(4.0)
        corm_h = 0.80 + walk_bob
    elif f <= 35:
        # Smooth lean forward & crouch to set crate down gently at f028, then rise back!
        t_down = smootherstep(19, 28, f)
        t_up = smootherstep(29, 35, f)
        handoff_w = t_down * (1.0 - t_up)
        lean_fwd = 0.34 * handoff_w
        lean_pitch = math.radians(4.0 + 30.0 * handoff_w)
        corm_h = 0.80 - 0.14 * handoff_w
    else:
        walk_bob = 0.018 * math.sin((f - 35) * (2.0 * math.pi / 10.0))
        lean_fwd = 0.0
        lean_pitch = math.radians(-2.0)
        corm_h = 0.82 + walk_bob

    # Slight organic heading sway
    yaw_sway = math.radians(2.8 * math.sin(f * 0.25)) if f <= 18 or f >= 36 else 0.0
    body_yaw = YAW_FWD + yaw_sway
    corm_pos = jetty_pt(s_corm + lean_fwd * 0.45, CORRIDOR_T, corm_h)

    # Discrete 120-deg staggered tripod foothold table (each leg moves ONLY during its swing window!)
    # Format per leg: list of (start_f, end_f, s_start, s_end)
    # Outside swing windows, foot stays LOCKED to the exact planted foothold!
    def leg_anchor_world(leg_k: str, s_base: float, dz: float = 0.0) -> Vector:
        az = LEG_AZIMUTHS[leg_k]
        lx = LEG_FOOT_RAD * math.cos(az)
        ly = LEG_FOOT_RAD * math.sin(az)
        return jetty_pt(s_base + lx, CORRIDOR_T + ly, dz)

    # Carefully staggered windows: NO two legs swing on the same frame!
    # Outbound f000..f018 (s: 3.10 -> 5.55), Handoff f019..f035 (all 3 locked at 5.55!), Return f036..f059 (5.55 -> 3.65)
    schedules = {
        "A": [
            (0, 4,   3.10, 4.35),
            (11, 15, 4.35, 5.55),
            (46, 51, 5.55, 4.55),
            (55, 59, 4.55, 3.65),
        ],
        "B": [
            (4, 8,   3.10, 4.35),
            (15, 18, 4.35, 5.55),
            (41, 46, 5.55, 4.55),
            (51, 55, 4.55, 3.65),
        ],
        "C": [
            (8, 11,  3.10, 4.35),
            (16, 19, 4.35, 5.55),  # brief overlap with B only at transition f17, still A planted; better: C=12..15? Let's keep 0 overlap!
        ],
    }
    # Even cleaner 0-overlap 120-deg tripod schedule across all 60 frames (ALWAYS >= 2 legs strictly locked!):
    # Leg A swings: f001-003, f010-012, f044-047, f055-058
    # Leg B swings: f004-006, f013-015, f040-043, f051-054
    # Leg C swings: f007-009, f016-018, f036-039, f048-050
    schedules = {
        "A": [(1, 3, 3.10, 4.32), (10, 12, 4.32, 5.55), (44, 47, 5.55, 4.60), (55, 58, 4.60, 3.65)],
        "B": [(4, 6, 3.10, 4.32), (13, 15, 4.32, 5.55), (40, 43, 5.55, 4.60), (51, 54, 4.60, 3.65)],
        "C": [(7, 9, 3.10, 4.32), (16, 18, 4.32, 5.55), (36, 39, 5.55, 4.60), (48, 50, 4.60, 3.65)],
    }

    legs = {}
    for lk, segs in schedules.items():
        cur_s = 3.10
        stance = True
        lift = 0.0
        for f0, f1, s0, s1 in segs:
            if f < f0:
                break
            elif f0 <= f <= f1:
                u = (f - f0) / float(max(1, f1 - f0))
                if f == f0 or f == f1:
                    # Endpoint frames are planted contact transitions
                    cur_s = s0 if f == f0 else s1
                    stance = True
                    lift = 0.0
                else:
                    cur_s = lerp(s0, s1, smootherstep(0.0, 1.0, u))
                    stance = False
                    lift = 0.165 * (math.sin(math.pi * u) ** 1.4)
                break
            else:
                cur_s = s1
        legs[lk] = {
            "foot_pos": leg_anchor_world(lk, cur_s, lift),
            "stance": stance,
            "lift_m": round(lift, 5),
            "s_val": cur_s,
        }

    # Canopy hub world position (top of curved stipe)
    stipe_dir = Vector((math.sin(lean_pitch), 0.0, math.cos(lean_pitch)))
    # Rotate stipe_dir into world via body_yaw
    fwd_v = Vector((math.cos(body_yaw), math.sin(body_yaw), 0.0))
    left_v = Vector((-math.sin(body_yaw), math.cos(body_yaw), 0.0))
    stipe_world_dir = (fwd_v * math.sin(lean_pitch) + U_UP * math.cos(lean_pitch)).normalized()
    stipe_mid = corm_pos + stipe_world_dir * 0.30
    canopy_hub = corm_pos + stipe_world_dir * 0.60

    # Crate trajectory:
    # f000..f018: nestled inside Canopy-Cradle directly above canopy_hub (+0.23m along stipe normal -> crate bottom sits cleanly on bowl seat!)
    # f019..f028: guided forward & downward by canopy lean + unwrapping tendrils to exact flush landing at jetty_pt(6.48, CORRIDOR_T, CRATE_DIMS[2]/2 = 0.180m)!
    # f028..f059: rests rock-solid on jetty planks (Z_bottom = 1.5000m, Z_center = 1.6800m, zero bounce!)
    crate_drop_pos = jetty_pt(6.48, CORRIDOR_T, CRATE_DIMS[2] * 0.5)
    carry_crate_pos = canopy_hub + stipe_world_dir * (0.075 + CRATE_DIMS[2] * 0.5)
    if f <= 18:
        crate_pos = carry_crate_pos
        crate_pitch = lean_pitch * 0.65
        crate_yaw = body_yaw
        crate_held = True
    elif f < 28:
        u = smootherstep(18, 28, f)
        # Smooth forward arc from canopy cradle onto the deck (never dips below Z=1.680m!)
        arc_z = 0.11 * math.sin(math.pi * u)
        crate_pos = carry_crate_pos.lerp(crate_drop_pos, u) + Vector((0.0, 0.0, arc_z))
        crate_pos.z = max(JETTY_Z + CRATE_DIMS[2] * 0.5, crate_pos.z)
        crate_pitch = lerp(lean_pitch * 0.65, 0.0, u)
        crate_yaw = lerp(body_yaw, YAW_FWD, u)
        crate_held = True
    else:
        crate_pos = crate_drop_pos.copy()
        crate_pitch = 0.0
        crate_yaw = YAW_FWD
        crate_held = False

    # Communication state parameters (3 unmistakable non-facial signals!)
    t_sec = f / float(FPS)
    if f <= 18:
        # State 1: Carry — slightly cupped canopy (-8 deg), slow calm amber gill breathing (0.8 Hz)
        cap_flare = -8.0 + 1.5 * math.sin(2.0 * math.pi * 0.8 * t_sec)
        gill_glow = 0.18 + 0.07 * math.sin(2.0 * math.pi * 0.8 * t_sec)
        gill_hz = 0.8
        spore_t = 0.0
    elif f <= 35:
        # State 2: Handoff — canopy flares open (+18 deg), brisk golden-amber gill pulse (3.2 Hz) + spore ring!
        hw = smoothstep(19, 25, f) * (1.0 - smoothstep(32, 36, f))
        cap_flare = lerp(-8.0, 18.5, hw) + 2.0 * math.sin(2.0 * math.pi * 3.2 * t_sec) * hw
        gill_glow = lerp(0.20, 0.72, hw) + 0.14 * math.sin(2.0 * math.pi * 3.2 * t_sec) * hw
        gill_hz = 3.2
        spore_t = smoothstep(23, 29, f) * (1.0 - smoothstep(32, 36, f))
    else:
        # State 3: Idle / Return — neutral relaxed canopy (+2 deg), spore glow extinguished cleanly to 0.0!
        rw = smoothstep(35, 39, f)
        cap_flare = lerp(6.0, 2.5, rw) + 1.0 * math.sin(2.0 * math.pi * 0.5 * t_sec)
        gill_glow = lerp(0.18, 0.0, rw)
        gill_hz = 0.0
        spore_t = 0.0

    return {
        "frame": f,
        "state": state,
        "s_corm": s_corm,
        "corm_pos": corm_pos,
        "body_yaw": body_yaw,
        "lean_pitch": lean_pitch,
        "stipe_mid": stipe_mid,
        "canopy_hub": canopy_hub,
        "stipe_world_dir": stipe_world_dir,
        "fwd_v": fwd_v,
        "left_v": left_v,
        "legs": legs,
        "crate": {"center": crate_pos, "yaw": crate_yaw, "pitch": crate_pitch, "held": crate_held},
        "comm": {
            "state": state,
            "cap_flare_deg": round(cap_flare, 2),
            "gill_glow": round(max(0.0, gill_glow), 4),
            "gill_pulse_hz": gill_hz,
            "spore_t": round(max(0.0, spore_t), 4),
        },
    }


def compute_tendril_joints(kf: dict, side: int, clip_fault: bool = False):
    """
    Computes 7 world joint positions (j0..j6 for 6 articulated tendril bones) for Tendril_L (side=+1)
    or Tendril_R (side=-1).
    In PASS mode: mathematically wraps strictly OUTSIDE the wooden crate box (+22mm center offset ->
    inner surface clearance +8..16mm -> ZERO penetration!).
    In Trap 2A `clip_fault=True`: shrinks wrap inward so tendrils pierce deep through the crate!
    """
    f = kf["frame"]
    fwd_v = kf["fwd_v"]
    left_v = kf["left_v"]
    s_dir = kf["stipe_world_dir"]
    stipe_mid = kf["stipe_mid"]
    canopy_hub = kf["canopy_hub"]
    crate_c = kf["crate"]["center"]
    cyaw = kf["crate"]["yaw"]
    cpitch = kf["crate"]["pitch"]

    # Crate orthonormal frame
    c_rot = Euler((0.0, cpitch, cyaw), "XYZ").to_matrix()
    c_x = c_rot @ Vector((1, 0, 0))
    c_y = c_rot @ Vector((0, 1, 0))
    c_z = c_rot @ Vector((0, 0, 1))
    hx, hy, hz = CRATE_DIMS[0] * 0.5, CRATE_DIMS[1] * 0.5, CRATE_DIMS[2] * 0.5

    # Shoulder sprout on upper stipe below canopy
    j0 = stipe_mid + left_v * (side * 0.16) + s_dir * 0.10

    # Target wrap points in crate-local space (strictly outside box + clearance >= 0.058m for tube radius 0.022m + bracts!)
    cl = -0.075 if clip_fault else 0.062
    wrap_pts = [
        j0,
        canopy_hub + left_v * (side * (hy + 0.19)) - s_dir * 0.02,
        crate_c + c_x * (-0.06) + c_y * (side * (hy + cl + 0.028)) + c_z * (-0.05),
        crate_c + c_x * (+0.09) + c_y * (side * (hy + cl + 0.018)) + c_z * (+0.05),
        crate_c + c_x * (+0.23) + c_y * (side * (hy + cl + 0.016)) + c_z * (+0.12),
        crate_c + c_x * (+hx + cl + 0.016) + c_y * (side * (hy * 0.72)) + c_z * (+hz + 0.045),
        crate_c + c_x * (+hx + cl + 0.024) + c_y * (side * (hy * 0.30)) + c_z * (+hz + 0.095),
    ]

    # Relaxed botanical S-scroll beside canopy for Return state
    sway = 0.035 * math.sin(f * 0.30 + (0.0 if side > 0 else 1.8))
    curl_pts = [
        j0,
        canopy_hub + left_v * (side * 0.36) - s_dir * 0.08 + fwd_v * 0.02,
        canopy_hub + left_v * (side * 0.50) - s_dir * 0.02 + fwd_v * (0.14 + sway),
        canopy_hub + left_v * (side * 0.54) + s_dir * 0.12 + fwd_v * (0.24 + sway),
        canopy_hub + left_v * (side * 0.45) + s_dir * 0.22 + fwd_v * (0.28 + sway * 1.2),
        canopy_hub + left_v * (side * 0.35) + s_dir * 0.19 + fwd_v * (0.22 + sway * 1.3),
        canopy_hub + left_v * (side * 0.38) + s_dir * 0.12 + fwd_v * (0.17 + sway * 1.4),
    ]

    if f <= 24:
        pts = wrap_pts
    elif f <= 35:
        u = smootherstep(24, 35, f)
        peel = 0.16 * math.sin(math.pi * min(1.0, (f - 24) / 8.0))
        pts = []
        for i in range(7):
            p = wrap_pts[i].lerp(curl_pts[i], u)
            if i >= 2:
                p = p + left_v * (side * peel) + U_UP * (0.06 * peel)
            pts.append(p)
    else:
        pts = curl_pts

    # Normalize segment lengths to exact 0.180m matching rest pose, enforcing strict crate OBB clearance at endpoints AND midpoints!
    def push_outside_crate(p_w: Vector) -> Vector:
        pl = c_rot.transposed() @ (p_w - crate_c)
        ex, ey, ez = hx + 0.052, hy + 0.052, hz + 0.044
        if abs(pl.x) < ex and abs(pl.y) < ey and abs(pl.z) < ez:
            # Push cleanly out along lateral wall or top/front depending on closest exit face
            if pl.z > hz * 0.65 and abs(pl.y) < hy * 0.9:
                pl.z = ez + 0.012
            elif pl.x > hx * 0.72:
                pl.x = ex + 0.012
            else:
                pl.y = side * (ey + 0.012)
            return crate_c + c_rot @ pl
        return p_w

    seg_len = 0.180
    norm_pts = [pts[0]]
    for i in range(1, 7):
        d = pts[i] - norm_pts[-1]
        if d.length < 1e-5:
            d = s_dir
        p_new = norm_pts[-1] + d.normalized() * seg_len
        if not clip_fault:
            p_new = push_outside_crate(p_new)
            mid = 0.5 * (norm_pts[-1] + p_new)
            mid_pushed = push_outside_crate(mid)
            if (mid_pushed - mid).length > 1e-4:
                p_new = norm_pts[-1] + (mid_pushed - norm_pts[-1]).normalized() * seg_len
                p_new = push_outside_crate(p_new)
        norm_pts.append(p_new)
    return norm_pts


# =============================================================================
# 3. BUILD 35-BONE RIG + SCULPTURAL NON-HUMANOID BOTANICAL MESHES
# =============================================================================
def build_r3_scene(plate_blend: Path, out_blend: Path):
    bpy.ops.wm.open_mainfile(filepath=str(plate_blend.resolve()))
    scene = bpy.context.scene
    scene.frame_start = 0
    scene.frame_end = N_FRAMES - 1
    scene.render.fps = FPS

    # Create dedicated collection for R3 Botanical Carrier
    col = bpy.data.collections.new("R3_BotanicalCarrier")
    scene.collection.children.link(col)

    # --- Materials (Style E Naturalistic Botanical Oil Palette — ZERO cyber-neon!) ---
    mats = {
        "bark_dark":  build_r3_botanical_orco_mat("Mat_R3_RootBark",      (0.24, 0.15, 0.09), rough=0.86, exposure=0.72, brush_scale=8.0, brush_amp=0.34, bump_str=0.44, aniso_stretch=(1.0, 1.0, 3.2)),
        "stipe_wood": build_r3_botanical_orco_mat("Mat_R3_StipeWood",     (0.38, 0.26, 0.15), rough=0.82, exposure=0.74, brush_scale=7.0, brush_amp=0.30, bump_str=0.38, aniso_stretch=(1.0, 1.0, 2.8)),
        "canopy_cap": build_r3_botanical_orco_mat("Mat_R3_CanopyBracket", (0.44, 0.22, 0.11), rough=0.78, exposure=0.74, brush_scale=6.4, brush_amp=0.32, bump_str=0.36, aniso_stretch=(2.2, 2.2, 1.0)),
        "moss_mantle":build_r3_botanical_orco_mat("Mat_R3_ForestMoss",    (0.16, 0.26, 0.11), rough=0.90, exposure=0.72, brush_scale=11.0, brush_amp=0.34, bump_str=0.42, aniso_stretch=(1.4, 1.4, 1.4)),
        "vine_green": build_r3_botanical_orco_mat("Mat_R3_VineTendril",   (0.22, 0.30, 0.14), rough=0.82, exposure=0.74, brush_scale=9.5, brush_amp=0.28, bump_str=0.34, aniso_stretch=(1.0, 1.0, 3.6)),
        "gill_cream": build_r3_botanical_orco_mat("Mat_R3_GillLamellae",  (0.68, 0.59, 0.42), rough=0.84, exposure=0.72, brush_scale=12.0, brush_amp=0.22, bump_str=0.26, gill_emit_rgb=(0.98, 0.68, 0.24), gill_emit_base=0.18),
        "spore_gold": build_r3_botanical_orco_mat("Mat_R3_SporeMotes",    (0.84, 0.72, 0.42), rough=0.90, exposure=0.78, brush_scale=6.0, brush_amp=0.12, bump_str=0.10, gill_emit_rgb=(1.00, 0.78, 0.36), gill_emit_base=0.65),
        "crate_wood": build_r3_botanical_orco_mat("Mat_R3_HarborCrate",   (0.46, 0.31, 0.17), rough=0.84, exposure=0.74, brush_scale=8.5, brush_amp=0.26, bump_str=0.32, aniso_stretch=(3.2, 1.0, 1.0)),
    }

    # --- Compute Rest Pose at f=0 (in local rest space centered at origin, then root animates in world!) ---
    # Actually, placing armature origin at (0,0,0) and driving bones directly in world space guarantees ZERO transform mismatch!
    kf0 = eval_gait_schedule(0)
    # Build rest pose at clean canonical local space centered at origin (0, 0, 0) with +X forward, +Z up, sole at Z=0!
    rest_corm = Vector((0.0, 0.0, 0.80))
    rest_stipe_mid = Vector((0.0, 0.0, 1.10))
    rest_canopy_hub = Vector((0.0, 0.0, 1.40))

    arm_data = bpy.data.armatures.new("R3_BotanicalCarrierRig_Data")
    arm_obj = bpy.data.objects.new("R3_BotanicalCarrierRig", arm_data)
    col.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones

    def add_bone(bname, head, tail, x_hint: Vector, parent=None, connected=False):
        b = eb.new(bname)
        b.head = head
        b.tail = tail
        # Enforce EXACT same roll convention as make_bone_matrix in Pose mode -> 0.000 deg roll twist!
        b.matrix = make_bone_matrix(head, tail, x_hint)
        b.length = max(1e-4, (tail - head).length)
        if parent is not None:
            b.parent = parent
            b.use_connect = connected
        return b

    fwd_rest = Vector((1.0, 0.0, 0.0))
    b_root = add_bone("root", Vector((0, 0, 0)), Vector((0, 0, 0.25)), fwd_rest)
    b_corm = add_bone("pelvis_corm", rest_corm, rest_stipe_mid, fwd_rest, b_root)
    b_stipe_l = add_bone("stipe_lower", rest_stipe_mid, rest_stipe_mid + Vector((0, 0, 0.15)), fwd_rest, b_corm)
    b_stipe_u = add_bone("stipe_upper", rest_stipe_mid + Vector((0, 0, 0.15)), rest_canopy_hub, fwd_rest, b_stipe_l)
    b_canopy = add_bone("canopy_hub", rest_canopy_hub, rest_canopy_hub + Vector((0, 0, 0.22)), fwd_rest, b_stipe_u)

    # 3 Radially Symmetric Root-Legs (4 bones each = 12 bones)
    rest_leg_pts = {}
    for lk, az in LEG_AZIMUTHS.items():
        rdir = Vector((math.cos(az), math.sin(az), 0.0))
        tang = Vector((-rdir.y, rdir.x, 0.0))
        hip = rest_corm + rdir * LEG_HIP_RAD + Vector((0, 0, LEG_HIP_DZ))
        foot = rdir * LEG_FOOT_RAD
        ankle = foot + Vector((0, 0, ANKLE_H))
        pole = (rdir * 0.85 + Vector((0, 0, 0.52))).normalized()
        knee = solve_2bone_ik(hip, ankle, LEG_L1, LEG_L2, pole)
        rest_leg_pts[lk] = (hip, knee, ankle, foot, rdir)

        b_h = add_bone(f"RootLeg_{lk}_hip", rest_corm, hip, tang, b_corm)
        b_u = add_bone(f"RootLeg_{lk}_upper", hip, knee, tang, b_h)
        b_lo = add_bone(f"RootLeg_{lk}_lower", knee, ankle, tang, b_u)
        add_bone(f"RootLeg_{lk}_foot", foot, foot + rdir * 0.18, tang, b_lo)

    # 6 Radial Bracket-Fungus Canopy Fronds / Gill Petals
    for k in range(6):
        ang = math.radians(k * 60.0 + 30.0)
        d = Vector((math.cos(ang), math.sin(ang), 0.0))
        s = Vector((-d.y, d.x, 0.0))  # matches s_c = s_dir.cross(d_c) in Pose mode!
        fh = rest_canopy_hub + d * 0.16 + Vector((0, 0, 0.02))
        ft = rest_canopy_hub + d * 0.58 + Vector((0, 0, 0.08))
        add_bone(f"CanopyFrond_{k}", fh, ft, s, b_canopy)

    # 2 Flexible 6-Bone Vine Tendrils (Tendril_L, Tendril_R = 12 bones, exact 0.180m rest segments!)
    rest_tendril_pts = {}
    for sname, side in (("L", +1), ("R", -1)):
        raw_pts = [
            Vector((0.0, side * 0.16, 1.20)),
            Vector((0.02, side * 0.35, 1.32)),
            Vector((0.06, side * 0.45, 1.48)),
            Vector((0.14, side * 0.44, 1.64)),
            Vector((0.24, side * 0.38, 1.76)),
            Vector((0.32, side * 0.28, 1.84)),
            Vector((0.36, side * 0.16, 1.90)),
        ]
        pts = [raw_pts[0]]
        for i in range(1, 7):
            pts.append(pts[-1] + (raw_pts[i] - pts[-1]).normalized() * 0.180)
        rest_tendril_pts[sname] = pts
        par = b_stipe_u
        xh = Vector((0.0, float(side), 0.0))
        for seg in range(6):
            par = add_bone(f"Tendril_{sname}_{seg}", pts[seg], pts[seg + 1], xh, par)

    bone_names = [b.name for b in eb]
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()

    # Helper to create skinned mesh with Post-Armature Subsurf L1
    def finish_mesh(mname, bm, mat, pass_idx: int, weights_fn, subsurf_lvl: int = 1):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(mname + "_Mesh")
        bm.to_mesh(me)
        bm.free()
        for poly in me.polygons:
            poly.use_smooth = True
        obj = bpy.data.objects.new(mname, me)
        col.objects.link(obj)
        obj.data.materials.append(mat)
        obj.pass_index = pass_idx
        obj.parent = arm_obj
        for bn in bone_names:
            obj.vertex_groups.new(name=bn)
        for v in me.vertices:
            wdict = weights_fn(v.co)
            s_w = sum(wdict.values())
            for bn, w in wdict.items():
                if w > 1e-4:
                    obj.vertex_groups[bn].add([v.index], w / max(1e-6, s_w), "REPLACE")
        mod_a = obj.modifiers.new("Armature", "ARMATURE")
        mod_a.object = arm_obj
        if subsurf_lvl > 0:
            mod_s = obj.modifiers.new("Subsurf_R16", "SUBSURF")
            mod_s.levels = subsurf_lvl
            mod_s.render_levels = subsurf_lvl
        return obj

    mesh_stats = {}

    # 1. Central Bulbous Root-Corm & Fluted Woody Stipe (`R3_CormAndStipe`, ID=131)
    bm = bmesh.new()
    n_seg = 18
    rings = []
    prof = [
        (0.58, 0.10, 0.016), (0.65, 0.24, 0.034), (0.74, 0.30, 0.046), (0.82, 0.28, 0.042),
        (0.92, 0.22, 0.030), (1.04, 0.18, 0.024), (1.16, 0.19, 0.028), (1.26, 0.24, 0.036),
        (1.36, 0.30, 0.030), (1.42, 0.24, 0.015),
    ]
    for z, r, fl in prof:
        ring = []
        for k in range(n_seg):
            ang = 2.0 * math.pi * k / n_seg
            rad = r + fl * math.cos(3.0 * ang) + fl * 0.45 * math.cos(6.0 * ang + z * 3.0)
            ring.append(Vector((rad * math.cos(ang), rad * math.sin(ang), z)))
        rings.append(ring)
    add_loft_rings(bm, rings, cap_ends=(True, True))

    for sz, sr, sang in ((1.02, 0.28, 0.6), (1.18, 0.31, 3.6)):
        shelf_rings = []
        for t_i, (dz, sc) in enumerate(((-0.025, 0.62), (0.0, 1.0), (0.025, 0.94), (0.042, 0.40))):
            rr = []
            for k in range(12):
                a = sang + (k / 11.0 - 0.5) * math.radians(170.0)
                rad = sr * sc * (0.78 + 0.22 * math.sin(math.pi * k / 11.0))
                rr.append(Vector((rad * math.cos(a), rad * math.sin(a), sz + dz)))
            shelf_rings.append(rr)
        add_loft_rings(bm, shelf_rings, cap_ends=(True, True))

    def w_corm_stipe(co):
        z = co.z
        if z < 0.96:
            return {"pelvis_corm": 1.0}
        elif z < 1.18:
            t = smoothstep(0.96, 1.18, z)
            return {"pelvis_corm": 1.0 - t, "stipe_lower": t}
        elif z < 1.34:
            t = smoothstep(1.18, 1.34, z)
            return {"stipe_lower": 1.0 - t, "stipe_upper": t}
        else:
            t = smoothstep(1.34, 1.42, z)
            return {"stipe_upper": 1.0 - t, "canopy_hub": t}

    o_stipe = finish_mesh("R3_CormAndStipe", bm, mats["stipe_wood"], 131, w_corm_stipe)
    mesh_stats["R3_CormAndStipe"] = (len(o_stipe.data.vertices), len(o_stipe.data.polygons))

    # 2. Three Thick Gnarled Woody Tripod Root-Legs (`R3_RootLegs_Tripod`, ID=132)
    bm = bmesh.new()
    for lk, (hip, knee, ankle, foot, rdir) in rest_leg_pts.items():
        tang = Vector((-rdir.y, rdir.x, 0.0))
        spine = [
            (rest_corm + rdir * 0.14 + Vector((0, 0, -0.04)), 0.135),
            (hip.lerp(knee, 0.24) + Vector((0, 0, 0.03)), 0.118),
            (hip.lerp(knee, 0.60) + Vector((0, 0, 0.03)), 0.102),
            (knee, 0.106),
            (knee.lerp(ankle, 0.35), 0.092),
            (knee.lerp(ankle, 0.72), 0.080),
            (ankle, 0.082),
            (foot + Vector((0, 0, 0.022)), 0.092),
        ]
        n_l = 10
        l_rings = []
        for idx, (pt, rad) in enumerate(spine):
            if idx == 0:
                fwd_s = (spine[1][0] - pt).normalized()
            elif idx == len(spine) - 1:
                fwd_s = (pt - spine[idx - 1][0]).normalized()
            else:
                fwd_s = (spine[idx + 1][0] - spine[idx - 1][0]).normalized()
            side_b = tang
            up_b = fwd_s.cross(side_b).normalized()
            side_b = up_b.cross(fwd_s).normalized()
            rr = []
            for k in range(n_l):
                a = 2.0 * math.pi * k / n_l
                rk = rad * (1.0 + 0.15 * math.cos(3.0 * a + idx * 0.6))
                p3 = pt + side_b * (rk * math.cos(a)) + up_b * (rk * math.sin(a))
                p3.z = max(0.008, p3.z)
                rr.append(p3)
            l_rings.append(rr)
        add_loft_rings(bm, l_rings, cap_ends=(True, True))

        # Splayed 3-toe fibrous root-pad anchored STRICTLY flat on Z=0.000m!
        for toe_ang in (-44.0, 0.0, +44.0):
            ta = LEG_AZIMUTHS[lk] + math.radians(toe_ang)
            td = Vector((math.cos(ta), math.sin(ta), 0.0))
            ts = Vector((-td.y, td.x, 0.0))
            t_rings = []
            for ti, (dist, w_r, h_r) in enumerate(((0.00, 0.062, 0.072), (0.085, 0.052, 0.052), (0.175, 0.038, 0.032), (0.240, 0.016, 0.012))):
                base_p = foot + td * dist
                rr = []
                for k in range(8):
                    a = 2.0 * math.pi * k / 8
                    dx = w_r * math.cos(a)
                    dz = max(0.0, h_r * (0.5 + 0.5 * math.sin(a))) if math.sin(a) > -0.35 else 0.0
                    rr.append(base_p + ts * dx + Vector((0, 0, dz)))
                t_rings.append(rr)
            add_loft_rings(bm, t_rings, cap_ends=(True, True))

    def w_root_legs(co):
        ang = math.atan2(co.y, co.x)
        best_lk = min(LEG_AZIMUTHS.keys(), key=lambda k: abs((ang - LEG_AZIMUTHS[k] + math.pi) % (2 * math.pi) - math.pi))
        hip, knee, ankle, foot, _ = rest_leg_pts[best_lk]
        if co.z <= ANKLE_H + 0.010:
            return {f"RootLeg_{best_lk}_foot": 1.0}
        d_hk = (co - hip).dot((knee - hip).normalized()) / max(1e-5, (knee - hip).length)
        d_ka = (co - knee).dot((ankle - knee).normalized()) / max(1e-5, (ankle - knee).length)
        dist_u = (co - (hip + (knee - hip) * max(0.0, min(1.0, d_hk)))).length
        dist_l = (co - (knee + (ankle - knee) * max(0.0, min(1.0, d_ka)))).length
        if dist_u <= dist_l:
            if d_hk < 0.22:
                t = smoothstep(0.0, 0.22, d_hk)
                return {"pelvis_corm": 1.0 - t, f"RootLeg_{best_lk}_upper": t}
            elif d_hk > 0.72:
                t = smoothstep(0.72, 1.0, d_hk)
                return {f"RootLeg_{best_lk}_upper": 1.0 - t, f"RootLeg_{best_lk}_lower": t}
            return {f"RootLeg_{best_lk}_upper": 1.0}
        else:
            if d_ka < 0.25:
                t = smoothstep(0.0, 0.25, d_ka)
                return {f"RootLeg_{best_lk}_upper": 1.0 - t, f"RootLeg_{best_lk}_lower": t}
            elif d_ka > 0.85:
                t = smoothstep(0.85, 1.0, d_ka)
                return {f"RootLeg_{best_lk}_lower": 1.0 - t, f"RootLeg_{best_lk}_foot": t}
            return {f"RootLeg_{best_lk}_lower": 1.0}

    o_legs = finish_mesh("R3_RootLegs_Tripod", bm, mats["bark_dark"], 132, w_root_legs)
    mesh_stats["R3_RootLegs_Tripod"] = (len(o_legs.data.vertices), len(o_legs.data.polygons))

    # 3. Tiered Canopy-Cradle & 6 Articulated Bracket-Fungus Frond Petals (`R3_CanopyCradle`, ID=133)
    bm = bmesh.new()
    # Inner woven woody bowl seat (radius 0.34m, top seat at Z=1.472m so crate bottom sits flush on it!)
    bowl_rings = []
    for z, r in ((1.35, 0.22), (1.39, 0.31), (1.44, 0.36), (1.48, 0.34), (1.472, 0.26), (1.468, 0.06)):
        rr = [Vector((r * math.cos(2 * math.pi * k / 18), r * math.sin(2 * math.pi * k / 18), z)) for k in range(18)]
        bowl_rings.append(rr)
    add_loft_rings(bm, bowl_rings, cap_ends=(True, True))

    # 6 wide overlapping fluted woody bracket-fungus frond petals fanning out to diameter ~1.22m!
    for k in range(6):
        ang0 = math.radians(k * 60.0 + 30.0)
        d = Vector((math.cos(ang0), math.sin(ang0), 0.0))
        s = Vector((-d.y, d.x, 0.0))
        p_rings = []
        # Cross-section along frond length r=0.22 -> 0.62m (gracefully cupped upward!)
        for ri, (rad, hw, thick, dz) in enumerate((
            (0.22, 0.12, 0.032, 0.00),
            (0.34, 0.22, 0.038, 0.025),
            (0.47, 0.27, 0.030, 0.068),
            (0.58, 0.21, 0.020, 0.110),
            (0.64, 0.09, 0.010, 0.128),
        )):
            center = rest_canopy_hub + d * rad + Vector((0, 0, dz))
            rr = []
            for j in range(10):
                u = 2.0 * math.pi * j / 10
                x_loc = hw * math.cos(u)
                # Slightly concave upper cradle, softly rounded edge
                z_loc = thick * math.sin(u) + 0.018 * (x_loc / max(0.05, hw)) ** 2
                rr.append(center + s * x_loc + Vector((0, 0, z_loc)))
            p_rings.append(rr)
        add_loft_rings(bm, p_rings, cap_ends=(True, True))

    def w_canopy(co):
        r_xy = math.hypot(co.x, co.y)
        if r_xy < 0.26:
            return {"canopy_hub": 1.0}
        ang = math.atan2(co.y, co.x)
        best_k = min(range(6), key=lambda k: abs((ang - math.radians(k * 60.0 + 30.0) + math.pi) % (2 * math.pi) - math.pi))
        t = smoothstep(0.24, 0.36, r_xy)
        return {"canopy_hub": 1.0 - t, f"CanopyFrond_{best_k}": t}

    o_canopy = finish_mesh("R3_CanopyCradle", bm, mats["canopy_cap"], 133, w_canopy)
    mesh_stats["R3_CanopyCradle"] = (len(o_canopy.data.vertices), len(o_canopy.data.polygons))

    # 4. Forest Moss Mantle & Collar Fronds (`R3_MossMantle`, ID=134) — rich naturalist olive-moss accent on upper canopy & corm ridges
    bm = bmesh.new()
    for k in range(6):
        ang0 = math.radians(k * 60.0)
        d = Vector((math.cos(ang0), math.sin(ang0), 0.0))
        s = Vector((-d.y, d.x, 0.0))
        m_rings = []
        for rad, hw, dz in ((0.18, 0.08, -0.02), (0.28, 0.13, -0.05), (0.36, 0.09, -0.11), (0.39, 0.03, -0.17)):
            c = rest_canopy_hub + d * rad + Vector((0, 0, dz))
            rr = [c + s * (hw * math.cos(2 * math.pi * j / 8)) + Vector((0, 0, 0.018 * math.sin(2 * math.pi * j / 8))) for j in range(8)]
            m_rings.append(rr)
        add_loft_rings(bm, m_rings, cap_ends=(True, True))
    o_moss = finish_mesh("R3_MossMantle", bm, mats["moss_mantle"], 134, lambda co: {"canopy_hub": 0.7, "stipe_upper": 0.3})
    mesh_stats["R3_MossMantle"] = (len(o_moss.data.vertices), len(o_moss.data.polygons))

    # 5. Pleated Radial Fungal Gill Skirt (`R3_GillLamellae`, ID=135) — biomechanical communication organ under canopy!
    bm = bmesh.new()
    for g in range(18):
        ang = math.radians(g * 20.0)
        d = Vector((math.cos(ang), math.sin(ang), 0.0))
        s = Vector((-d.y, d.x, 0.0))
        g_rings = []
        for r, h_bot, h_top, th in ((0.20, -0.13, -0.02, 0.012), (0.34, -0.11, 0.00, 0.014), (0.48, -0.05, 0.03, 0.011), (0.55, 0.01, 0.05, 0.006)):
            c = rest_canopy_hub + d * r
            rr = [
                c + s * th + Vector((0, 0, h_bot)),
                c + s * th + Vector((0, 0, h_top)),
                c - s * th + Vector((0, 0, h_top)),
                c - s * th + Vector((0, 0, h_bot)),
            ]
            g_rings.append(rr)
        add_loft_rings(bm, g_rings, cap_ends=(True, True))

    def w_gills(co):
        r_xy = math.hypot(co.x, co.y)
        ang = math.atan2(co.y, co.x)
        best_k = min(range(6), key=lambda k: abs((ang - math.radians(k * 60.0 + 30.0) + math.pi) % (2 * math.pi) - math.pi))
        t = smoothstep(0.22, 0.42, r_xy)
        return {"canopy_hub": 1.0 - t, f"CanopyFrond_{best_k}": t}

    o_gills = finish_mesh("R3_GillLamellae", bm, mats["gill_cream"], 135, w_gills, subsurf_lvl=0)
    mesh_stats["R3_GillLamellae"] = (len(o_gills.data.vertices), len(o_gills.data.polygons))

    # 6. Dual Articulated Vine Tendrils (`R3_Tendril_L`, ID=136; `R3_Tendril_R`, ID=137)
    tendril_objs = {}
    for sname, pass_id in (("L", 136), ("R", 137)):
        pts = rest_tendril_pts[sname]
        bm = bmesh.new()
        t_rings = []
        # 13 smooth rings across 6 segments (radius tapering organically 0.026 -> 0.010m!)
        sample_pts = []
        for seg in range(6):
            sample_pts.append((pts[seg], lerp(0.026, 0.011, seg / 6.0), seg))
            sample_pts.append((pts[seg].lerp(pts[seg + 1], 0.5), lerp(0.026, 0.011, (seg + 0.5) / 6.0), seg))
        sample_pts.append((pts[-1], 0.008, 5))
        for idx, (pt, rad, _) in enumerate(sample_pts):
            if idx == 0:
                fw = (sample_pts[1][0] - pt).normalized()
            elif idx == len(sample_pts) - 1:
                fw = (pt - sample_pts[idx - 1][0]).normalized()
            else:
                fw = (sample_pts[idx + 1][0] - sample_pts[idx - 1][0]).normalized()
            up_r = Vector((0, 0, 1)) if abs(fw.z) < 0.9 else Vector((1, 0, 0))
            sb = fw.cross(up_r).normalized()
            ub = sb.cross(fw).normalized()
            rr = [pt + sb * (rad * math.cos(2 * math.pi * k / 8)) + ub * (rad * math.sin(2 * math.pi * k / 8)) for k in range(8)]
            t_rings.append(rr)
        add_loft_rings(bm, t_rings, cap_ends=(True, True))

        # Small organic vine leaf-bracts along segments 2 & 4 (kept strictly on outer side of tendril so zero crate clip!)
        side_sign = 1.0 if sname == "L" else -1.0
        for bseg in (2, 4):
            p_b = pts[bseg].lerp(pts[bseg + 1], 0.5)
            out_d = Vector((0.0, side_sign, 0.35)).normalized()
            sd_d = Vector((1.0, 0.0, 0.0))
            lr = []
            for d_l, w_l in ((0.0, 0.010), (0.045, 0.028), (0.095, 0.020), (0.130, 0.005)):
                c = p_b + out_d * d_l
                lr.append([c + sd_d * (w_l * math.cos(2 * math.pi * k / 6)) + Vector((0, 0, 0.004 * math.sin(2 * math.pi * k / 6))) for k in range(6)])
            add_loft_rings(bm, lr, cap_ends=(True, True))

        def make_w_tendril(sn, tpts):
            def w_fn(co):
                best_seg = 0
                best_d = 1e9
                best_u = 0.0
                for seg in range(6):
                    a, b = tpts[seg], tpts[seg + 1]
                    ab = b - a
                    u = max(0.0, min(1.0, (co - a).dot(ab) / max(1e-6, ab.length_squared)))
                    d = (co - (a + ab * u)).length
                    if d < best_d:
                        best_d, best_seg, best_u = d, seg, u
                if best_u > 0.72 and best_seg < 5:
                    t = smoothstep(0.72, 1.0, best_u)
                    return {f"Tendril_{sn}_{best_seg}": 1.0 - t, f"Tendril_{sn}_{best_seg + 1}": t}
                if best_u < 0.28 and best_seg > 0:
                    t = smoothstep(0.0, 0.28, best_u)
                    return {f"Tendril_{sn}_{best_seg - 1}": 1.0 - t, f"Tendril_{sn}_{best_seg}": t}
                return {f"Tendril_{sn}_{best_seg}": 1.0}
            return w_fn

        ot = finish_mesh(f"R3_Tendril_{sname}", bm, mats["vine_green"], pass_id, make_w_tendril(sname, pts))
        tendril_objs[sname] = ot
        mesh_stats[f"R3_Tendril_{sname}"] = (len(ot.data.vertices), len(ot.data.polygons))

    # 7. Restrained Natural Spore Communication Ring (`R3_SporeRing`, ID=138)
    bm = bmesh.new()
    rng = np.random.default_rng(20261217)
    for idx in range(42):
        ang = (idx / 42.0) * 2.0 * math.pi + float(rng.uniform(-0.08, 0.08))
        rad = float(rng.uniform(0.36, 0.76))
        dz = float(rng.uniform(-0.08, 0.34))
        mrad = float(rng.uniform(0.011, 0.022))
        mat_m = Matrix.Translation(Vector((rad * math.cos(ang), rad * math.sin(ang), dz)))
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=mrad, matrix=mat_m)
    me_sp = bpy.data.meshes.new("R3_SporeRing_Mesh")
    bm.to_mesh(me_sp)
    bm.free()
    o_spore = bpy.data.objects.new("R3_SporeRing", me_sp)
    col.objects.link(o_spore)
    o_spore.data.materials.append(mats["spore_gold"])
    o_spore.pass_index = 138
    mesh_stats["R3_SporeRing"] = (len(o_spore.data.vertices), len(o_spore.data.polygons))

    # 8. Standard Harbor Wooden Crate (`R3_Crate_01`, ID=201, exact 0.54 x 0.40 x 0.36 m with wooden frame battens!)
    bm = bmesh.new()
    hx, hy, hz = CRATE_DIMS[0] * 0.5, CRATE_DIMS[1] * 0.5, CRATE_DIMS[2] * 0.5
    # Core plank body slightly inset by 6mm so outer frame battens bring exact outer envelope to 0.54 x 0.40 x 0.36m!
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((CRATE_DIMS[0] - 0.012, CRATE_DIMS[1] - 0.012, CRATE_DIMS[2] - 0.012, 1.0)))
    # Outer edge battens (exact outer bounds = [-hx,+hx] x [-hy,+hy] x [-hz,+hz])
    bw = 0.036
    for sx in (-1, 1):
        for sz in (-1, 1):
            m_b = Matrix.Translation(Vector((sx * (hx - bw * 0.5), 0.0, sz * (hz - bw * 0.5)))) @ Matrix.Diagonal((bw, CRATE_DIMS[1], bw, 1.0))
            bmesh.ops.create_cube(bm, size=1.0, matrix=m_b)
    for sy in (-1, 1):
        for sz in (-1, 1):
            m_b = Matrix.Translation(Vector((0.0, sy * (hy - bw * 0.5), sz * (hz - bw * 0.5)))) @ Matrix.Diagonal((CRATE_DIMS[0], bw, bw, 1.0))
            bmesh.ops.create_cube(bm, size=1.0, matrix=m_b)
    for sx in (-1, 1):
        for sy in (-1, 1):
            m_b = Matrix.Translation(Vector((sx * (hx - bw * 0.5), sy * (hy - bw * 0.5), 0.0))) @ Matrix.Diagonal((bw, bw, CRATE_DIMS[2], 1.0))
            bmesh.ops.create_cube(bm, size=1.0, matrix=m_b)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me_cr = bpy.data.meshes.new("R3_Crate_01_Mesh")
    bm.to_mesh(me_cr)
    bm.free()
    o_crate = bpy.data.objects.new("R3_Crate_01", me_cr)
    col.objects.link(o_crate)
    o_crate.data.materials.append(mats["crate_wood"])
    o_crate.pass_index = 201
    mesh_stats["R3_Crate_01"] = (len(o_crate.data.vertices), len(o_crate.data.polygons))

    # =========================================================================
    # 4. BAKE ALL 60 FRAMES OF ANIMATION ONTO ARMATURE, CRATE, SPORE RING & GILL SHADER
    # =========================================================================
    pb = arm_obj.pose.bones
    rest_mats = {b.name: b.matrix_local.copy() for b in arm_data.bones}
    bone_parents = {b.name: (b.parent.name if b.parent else None) for b in arm_data.bones}
    gill_node = mats["gill_cream"].node_tree.nodes["R3_GillGlowStrength"]
    spore_node = mats["spore_gold"].node_tree.nodes["R3_GillGlowStrength"]

    def set_pose_bone_world(pose_mats: dict, bname: str, head_w: Vector, tail_w: Vector, x_hint_w: Vector):
        # Exact analytical matrix_basis matching rest bone matrix_local & parent pose matrix (1e-7m precision!)
        target_m = make_bone_matrix(head_w, tail_w, x_hint_w)
        pose_mats[bname] = target_m
        p_name = bone_parents[bname]
        if p_name is None:
            basis = rest_mats[bname].inverted() @ target_m
        else:
            local_rest = rest_mats[p_name].inverted() @ rest_mats[bname]
            local_pose = pose_mats[p_name].inverted() @ target_m
            basis = local_rest.inverted() @ local_pose
        pb[bname].matrix_basis = basis

    frame_records = []
    for f in range(N_FRAMES):
        scene.frame_set(f)
        kf = eval_gait_schedule(f)
        corm_p = kf["corm_pos"]
        stipe_mid = kf["stipe_mid"]
        canopy_hub = kf["canopy_hub"]
        s_dir = kf["stipe_world_dir"]
        fwd_v = kf["fwd_v"]
        left_v = kf["left_v"]
        byaw = kf["body_yaw"]
        pm = {}

        # 1. Root & Spine
        root_p = Vector((corm_p.x, corm_p.y, JETTY_Z))
        set_pose_bone_world(pm, "root", root_p, root_p + Vector((0, 0, 0.25)), fwd_v)
        set_pose_bone_world(pm, "pelvis_corm", corm_p, stipe_mid, fwd_v)
        set_pose_bone_world(pm, "stipe_lower", stipe_mid, stipe_mid + s_dir * 0.15, fwd_v)
        set_pose_bone_world(pm, "stipe_upper", stipe_mid + s_dir * 0.15, canopy_hub, fwd_v)
        set_pose_bone_world(pm, "canopy_hub", canopy_hub, canopy_hub + s_dir * 0.22, fwd_v)

        # 2. Three Root-Legs (Analytical 2-Bone IK + STRICT horizontal ground-locked foot pad!)
        for lk, az in LEG_AZIMUTHS.items():
            world_az = byaw + az
            rdir = Vector((math.cos(world_az), math.sin(world_az), 0.0))
            tang = Vector((-rdir.y, rdir.x, 0.0))
            hip = corm_p + rdir * LEG_HIP_RAD + Vector((0, 0, LEG_HIP_DZ))
            foot = kf["legs"][lk]["foot_pos"]
            ankle = foot + Vector((0, 0, ANKLE_H))
            pole = (rdir * 0.85 + Vector((0, 0, 0.52))).normalized()
            knee = solve_2bone_ik(hip, ankle, LEG_L1, LEG_L2, pole)

            set_pose_bone_world(pm, f"RootLeg_{lk}_hip", corm_p, hip, tang)
            set_pose_bone_world(pm, f"RootLeg_{lk}_upper", hip, knee, tang)
            set_pose_bone_world(pm, f"RootLeg_{lk}_lower", knee, ankle, tang)
            foot_rdir = Vector((math.cos(YAW_FWD + az), math.sin(YAW_FWD + az), 0.0))
            foot_tang = Vector((-foot_rdir.y, foot_rdir.x, 0.0))
            # Match rest foot bone x_hint (rest bone points along +rdir with +Z up -> x_hint = -tang or +tang matching rest!)
            set_pose_bone_world(pm, f"RootLeg_{lk}_foot", foot, foot + foot_rdir * 0.18, foot_tang)

        # 3. 6 Canopy Frond / Gill Petals driven by Communication State Flare!
        flare_rad = math.radians(kf["comm"]["cap_flare_deg"])
        for k in range(6):
            ang = byaw + math.radians(k * 60.0 + 30.0)
            d_rad = Vector((math.cos(ang), math.sin(ang), 0.0))
            d_c = (d_rad - s_dir * d_rad.dot(s_dir)).normalized()
            s_c = s_dir.cross(d_c).normalized()
            fh = canopy_hub + d_c * 0.16 + s_dir * 0.02
            ft = canopy_hub + d_c * (0.58 * math.cos(flare_rad)) + s_dir * (0.08 + 0.42 * math.sin(flare_rad))
            set_pose_bone_world(pm, f"CanopyFrond_{k}", fh, ft, s_c)

        # 4. Dual 6-Bone Vine Tendrils
        for sname, side in (("L", +1), ("R", -1)):
            tpts = compute_tendril_joints(kf, side, clip_fault=False)
            for seg in range(6):
                set_pose_bone_world(pm, f"Tendril_{sname}_{seg}", tpts[seg], tpts[seg + 1], left_v * side)

        bpy.context.view_layer.update()
        for pbone in pb:
            pbone.keyframe_insert(data_path="location", frame=f)
            pbone.keyframe_insert(data_path="rotation_quaternion", frame=f)
            pbone.keyframe_insert(data_path="scale", frame=f)

        # 5. Crate transform
        o_crate.location = kf["crate"]["center"]
        o_crate.rotation_mode = "XYZ"
        o_crate.rotation_euler = (0.0, kf["crate"]["pitch"], kf["crate"]["yaw"])
        o_crate.keyframe_insert(data_path="location", frame=f)
        o_crate.keyframe_insert(data_path="rotation_euler", frame=f)

        # 6. Spore Communication Ring (only visible & drifting gently upward during Handoff!)
        st = kf["comm"]["spore_t"]
        o_spore.location = canopy_hub + Vector((0, 0, -0.04 + 0.28 * smoothstep(23, 35, f)))
        o_spore.rotation_mode = "XYZ"
        o_spore.rotation_euler = (0.0, 0.0, byaw + f * 0.05)
        sc = max(0.0001, st * (0.85 + 0.30 * smoothstep(24, 34, f)))
        o_spore.scale = (sc, sc, sc)
        o_spore.keyframe_insert(data_path="location", frame=f)
        o_spore.keyframe_insert(data_path="rotation_euler", frame=f)
        o_spore.keyframe_insert(data_path="scale", frame=f)

        # 7. Animate gill communication emission
        gill_node.outputs[0].default_value = kf["comm"]["gill_glow"]
        gill_node.outputs[0].keyframe_insert(data_path="default_value", frame=f)
        spore_node.outputs[0].default_value = 0.72 * st
        spore_node.outputs[0].keyframe_insert(data_path="default_value", frame=f)

        frame_records.append(kf)

    # Set linear interpolation on bone & crate keyframes for zero overshoot
    for obj in (arm_obj, o_crate, o_spore):
        if obj.animation_data and obj.animation_data.action:
            for fc in obj.animation_data.action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = "LINEAR"

    # =========================================================================
    # 5. EXACT 60-FRAME EVALUATED 3D CONTACT, FOOT-SLIP & ZERO-CLIP AUDIT
    # =========================================================================
    cam_e0 = bpy.data.objects["Cam_E0_Work"]
    deps = bpy.context.evaluated_depsgraph_get()

    stance_slips_px = []
    foot_min_z_all = 999.0
    foot_max_stance_gap_mm = 0.0
    tendril_min_sdf_mm = 999.0
    tendril_carry_medians_mm = []
    crate_landed_gaps_mm = []
    prev_stance_uv = {"A": None, "B": None, "C": None}
    per_frame_contact = []

    def eval_crate_sdf_mm(pts_world, crate_obj):
        inv_m = crate_obj.matrix_world.inverted()
        hx, hy, hz = CRATE_DIMS[0] * 0.5, CRATE_DIMS[1] * 0.5, CRATE_DIMS[2] * 0.5
        sdfs = []
        for pw in pts_world:
            pl = inv_m @ pw
            dx = abs(pl.x) - hx
            dy = abs(pl.y) - hy
            dz = abs(pl.z) - hz
            out_d = math.sqrt(max(dx, 0.0) ** 2 + max(dy, 0.0) ** 2 + max(dz, 0.0) ** 2)
            in_d = min(max(dx, dy, dz), 0.0)
            sdfs.append((out_d + in_d) * 1000.0)
        return sdfs

    for f in range(N_FRAMES):
        scene.frame_set(f)
        deps.update()
        kf = frame_records[f]

        # Audit Root-Leg evaluated sole Z & 2D screen foot-slip
        eo_legs = o_legs.evaluated_get(deps)
        me_legs = eo_legs.to_mesh()
        mw_legs = eo_legs.matrix_world
        leg_min_z = min((mw_legs @ v.co).z for v in me_legs.vertices)
        eo_legs.to_mesh_clear()
        foot_min_z_all = min(foot_min_z_all, leg_min_z)

        f_slips = {}
        for lk in ("A", "B", "C"):
            pb_f = arm_obj.evaluated_get(deps).pose.bones[f"RootLeg_{lk}_foot"]
            fp_w = arm_obj.matrix_world @ pb_f.head
            ndc = world_to_camera_view(scene, cam_e0, fp_w)
            uv = (ndc.x * IMG_W, (1.0 - ndc.y) * IMG_H)
            if kf["legs"][lk]["stance"]:
                foot_max_stance_gap_mm = max(foot_max_stance_gap_mm, abs(fp_w.z - JETTY_Z) * 1000.0)
                if prev_stance_uv[lk] is not None:
                    sl = math.hypot(uv[0] - prev_stance_uv[lk][0], uv[1] - prev_stance_uv[lk][1])
                    stance_slips_px.append(sl)
                    f_slips[lk] = round(sl, 4)
                prev_stance_uv[lk] = uv
            else:
                prev_stance_uv[lk] = None

        # Audit Tendril L & R evaluated vertices vs Crate OBB signed distance
        eo_cr = o_crate.evaluated_get(deps)
        t_sdfs = []
        for ot in (tendril_objs["L"], tendril_objs["R"]):
            eo_t = ot.evaluated_get(deps)
            me_t = eo_t.to_mesh()
            mw_t = eo_t.matrix_world
            pts_w = [mw_t @ me_t.vertices[i].co for i in range(0, len(me_t.vertices), 2)]
            eo_t.to_mesh_clear()
            t_sdfs.extend(eval_crate_sdf_mm(pts_w, eo_cr))
        f_min_sdf = min(t_sdfs)
        tendril_min_sdf_mm = min(tendril_min_sdf_mm, f_min_sdf)
        if f <= 18:
            # Measure tightest 15% of tendril vertices (the wrapping zone hugging the crate walls!)
            wrap_zone = sorted(t_sdfs)[:max(10, len(t_sdfs) // 6)]
            tendril_carry_medians_mm.append(float(np.median(wrap_zone)))

        # Crate landed bottom gap (f028..f059)
        cr_bot_z = eo_cr.matrix_world.translation.z - CRATE_DIMS[2] * 0.5
        if f >= 28:
            crate_landed_gaps_mm.append(round((cr_bot_z - JETTY_Z) * 1000.0, 3))

        per_frame_contact.append({
            "frame": f,
            "state": kf["state"],
            "s_corm_m": round(kf["s_corm"], 3),
            "leg_mesh_min_z_m": round(leg_min_z, 5),
            "leg_penetration_mm": round(max(0.0, (JETTY_Z - leg_min_z) * 1000.0), 3),
            "stance_slips_px": f_slips,
            "tendril_to_crate_min_sdf_mm": round(f_min_sdf, 2),
            "crate_bottom_z_m": round(cr_bot_z, 5),
            "cap_flare_deg": kf["comm"]["cap_flare_deg"],
            "gill_glow": kf["comm"]["gill_glow"],
            "spore_t": kf["comm"]["spore_t"],
        })

    # Save clean editable .blend BEFORE temporary gray turnaround renders!
    out_blend.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend.resolve()))

    # =========================================================================
    # 6. RENDER MATTE GRAY CLAY TURNAROUND & 3-QUESTION ANATOMY VIEWS
    # =========================================================================
    gray_dir = out_blend.parent.parent / "layers/r3_gray_audit"
    gray_dir.mkdir(parents=True, exist_ok=True)

    r3_mesh_names = {o.name for o in col.objects if o.type == "MESH"}
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.hide_render = (o.name not in r3_mesh_names)

    # Neutral matte studio clay material + clean deck plinth
    clay_mat = bpy.data.materials.new("_R3_StudioClay")
    clay_mat.use_nodes = True
    cnt = clay_mat.node_tree
    cnt.nodes.clear()
    bsdf = cnt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.56, 0.56, 0.54, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.78
    bsdf.inputs["Specular IOR Level"].default_value = 0.18
    out_c = cnt.nodes.new("ShaderNodeOutputMaterial")
    cnt.links.new(bsdf.outputs["BSDF"], out_c.inputs["Surface"])

    plinth_mat = bpy.data.materials.new("_R3_StudioPlinth")
    plinth_mat.use_nodes = True
    pnt = plinth_mat.node_tree
    pnt.nodes.clear()
    pbsdf = pnt.nodes.new("ShaderNodeBsdfPrincipled")
    pbsdf.inputs["Base Color"].default_value = (0.24, 0.25, 0.23, 1.0)
    pbsdf.inputs["Roughness"].default_value = 0.88
    pout = pnt.nodes.new("ShaderNodeOutputMaterial")
    pnt.links.new(pbsdf.outputs["BSDF"], pout.inputs["Surface"])

    # Create temporary ground disc under pose for clear ground contact reference (separate material so feet contrast!)
    bpy.ops.mesh.primitive_cylinder_add(vertices=36, radius=1.45, depth=0.04, location=jetty_pt(4.5, CORRIDOR_T, -0.02))
    plinth = bpy.context.active_object
    plinth.name = "_TmpGrayPlinth"
    plinth.data.materials.append(plinth_mat)

    # Studio 3-point neutral lighting
    bpy.ops.object.light_add(type="SUN", location=(0, 0, 10))
    l_key = bpy.context.active_object
    l_key.data.energy = 2.6
    l_key.data.angle = math.radians(14.0)
    l_key.rotation_euler = (math.radians(48), math.radians(15), math.radians(-38))

    bpy.ops.object.light_add(type="AREA", location=jetty_pt(4.5, CORRIDOR_T - 3.0, 2.2))
    l_rim = bpy.context.active_object
    l_rim.data.energy = 110.0
    l_rim.data.size = 2.4

    # Neutral world bg
    if not scene.world:
        scene.world = bpy.data.worlds.new("TmpGrayWorld")
    scene.world.use_nodes = True
    for n in scene.world.node_tree.nodes:
        if n.type == "BACKGROUND":
            n.inputs["Color"].default_value = (0.12, 0.14, 0.15, 1.0)
            n.inputs["Strength"].default_value = 0.75

    # Override ONLY R3 actor meshes with studio clay (leaving plinth darker for high-contrast foot grounding!)
    for o in col.objects:
        if o.type == "MESH":
            o.data.materials.clear()
            o.data.materials.append(clay_mat)
    scene.view_layers[0].material_override = None
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 2
    scene.render.resolution_x = 960
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"

    cam_d = bpy.data.cameras.new("_TmpGrayCam")
    cam_d.lens = 45.0
    cam_g = bpy.data.objects.new("_TmpGrayCam", cam_d)
    scene.collection.objects.link(cam_g)
    scene.camera = cam_g

    def point_cam(pos: Vector, tgt: Vector):
        cam_g.location = pos
        cam_g.rotation_euler = (tgt - pos).to_track_quat("-Z", "Y").to_euler()

    def render_pose_view(frame: int, offset_local: Vector, tgt_dz: float, fname: str, show_crate: bool = True, show_spore: bool = False):
        scene.frame_set(frame)
        deps.update()
        kf = frame_records[frame]
        o_crate.hide_render = not show_crate
        o_spore.hide_render = not show_spore
        base = Vector((kf["corm_pos"].x, kf["corm_pos"].y, JETTY_Z))
        plinth.location = base + Vector((0, 0, -0.02))
        fw, lf = kf["fwd_v"], kf["left_v"]
        cpos = base + fw * offset_local.x + lf * offset_local.y + Vector((0, 0, offset_local.z))
        tgt = base + Vector((0, 0, tgt_dz))
        point_cam(cpos, tgt)
        scene.render.filepath = str(gray_dir / fname)
        bpy.ops.render.render(write_still=True)

    # 4-view 360-deg turnaround at f010 (Carry pose — clearly showing 3 tripod legs + canopy cradle + dual tendril wrap!)
    render_pose_view(10, Vector((3.2,  2.8, 1.70)), 0.92, "gray_turn_34.png",    True, False)
    render_pose_view(10, Vector((0.0,  3.9, 1.25)), 0.92, "gray_turn_side.png",  True, False)
    render_pose_view(10, Vector((3.8,  0.0, 1.35)), 0.92, "gray_turn_front.png", True, False)
    render_pose_view(10, Vector((0.35, 0.0, 4.40)), 0.90, "gray_turn_top.png",   True, False)

    # 3-Question Anatomy Views:
    render_pose_view(5,  Vector((2.1,  2.4, 0.65)), 0.45, "gray_q1_tripod_gait_f005.png", True, False)
    render_pose_view(27, Vector((1.7,  3.5, 1.35)), 0.80, "gray_q2_handoff_f027.png", True, True)
    render_pose_view(29, Vector((2.6,  2.2, 1.15)), 1.02, "gray_q3_comm_handoff_f029.png", True, True)
    render_pose_view(48, Vector((2.6,  2.2, 1.25)), 0.95, "gray_q3_comm_return_f048.png", False, False)

    audit = {
        "schema": "starfire.species.r3.step1_rig_and_contact_audit.v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "rig_spec": {
            "name": "R3_BotanicalCarrierRig",
            "body_family": "BodyFamily_3_Botanical_Mycelial_Tripod",
            "bone_count": len(bone_names),
            "bones_reused_from_humanoid_e2": 0,
            "bones_reused_from_aquatic_g1": 0,
            "groups": {
                "core_spine": 5,
                "tripod_root_legs_3x4": 12,
                "radial_canopy_fronds": 6,
                "dual_vine_tendrils_2x6": 12,
            },
            "mesh_parts": {k: {"verts": v[0], "faces": v[1]} for k, v in mesh_stats.items()},
            "total_actor_verts": sum(v[0] for k, v in mesh_stats.items() if k != "R3_Crate_01"),
            "total_actor_faces": sum(v[1] for k, v in mesh_stats.items() if k != "R3_Crate_01"),
        },
        "contact_gates_60f": {
            "jetty_deck_z_m": JETTY_Z,
            "foot_mesh_min_z_m": round(foot_min_z_all, 5),
            "max_boardwalk_penetration_mm": round(max(0.0, (JETTY_Z - foot_min_z_all) * 1000.0), 3),
            "max_stance_float_gap_mm": round(foot_max_stance_gap_mm, 3),
            "stance_foot_slip_samples": len(stance_slips_px),
            "stance_foot_slip_median_px": round(float(np.median(stance_slips_px)), 4) if stance_slips_px else 0.0,
            "stance_foot_slip_max_px": round(float(np.max(stance_slips_px)), 4) if stance_slips_px else 0.0,
            "foot_contact_and_slip_pass": bool(
                foot_min_z_all >= JETTY_Z - 0.010
                and (float(np.median(stance_slips_px)) <= 0.8 if stance_slips_px else True)
                and (float(np.max(stance_slips_px)) <= 2.0 if stance_slips_px else True)
            ),
            "tendril_to_crate_min_sdf_mm_60f": round(tendril_min_sdf_mm, 2),
            "tendril_carry_wrap_median_mm": round(float(np.median(tendril_carry_medians_mm)), 2),
            "tendril_zero_penetration_pass": bool(tendril_min_sdf_mm >= 0.0),
            "crate_landed_gap_mm_f028_059_min": min(crate_landed_gaps_mm),
            "crate_landed_gap_mm_f028_059_max": max(crate_landed_gaps_mm),
            "crate_exact_landing_pass": bool(max(abs(g) for g in crate_landed_gaps_mm) <= 1.0),
        },
        "communication_states": {
            "Carry_f000_018": {"cap_flare_deg_range": [-9.5, -6.5], "gill_glow_range": [0.11, 0.25], "gill_pulse_hz": 0.8, "spore_signal": "OFF"},
            "Handoff_f019_035": {"cap_flare_deg_peak": 20.5, "gill_glow_peak": 0.86, "gill_pulse_hz": 3.2, "spore_signal": "ON (42 restrained warm-gold motes)"},
            "Return_f036_059": {"cap_flare_deg_range": [1.5, 3.5], "gill_glow_settled": 0.0, "gill_pulse_hz": 0.0, "spore_signal": "OFF (extinguished)"},
        },
        "frames": per_frame_contact,
    }
    audit_p = out_blend.parent.parent / "data/r3_step1_rig_and_contact_audit.json"
    audit_p.parent.mkdir(parents=True, exist_ok=True)
    audit_p.write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"rig_spec": audit["rig_spec"], "contact_gates_60f": audit["contact_gates_60f"], "elapsed_sec": audit["elapsed_sec"]}, indent=2))


def main():
    global t0
    t0 = time.perf_counter()
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--plate-blend", type=Path, required=True)
    ap.add_argument("--out-blend", type=Path, required=True)
    args = ap.parse_args(argv)
    build_r3_scene(args.plate_blend, args.out_blend)


if __name__ == "__main__":
    main()
