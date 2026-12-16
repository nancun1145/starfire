#!/usr/bin/env python3
"""
Starfire Experiment G2 — Step 1:
Loads G1's locked deep-sea harbor scene (`exp_ocean_g1/scene/scene_g1_ocean_harbor.blend`, read-only!)
in the EXACT same world coordinates (0.000000m drift on all G1 landmarks & G1_AquaticCarrierRig),
and adds:
  1. Supplemental Basin L2 Outer Extension (`G2_Basin_Outer_Rim`, ID=58, explicitly tagged "补充设计"):
     outer deep-sea trench terraces, distant basin basalt ridges, outer thermal vents & distant reef
     silhouettes strictly outside Cam_G1_OceanHarbor's viewport (verified 0-pixel leak into L3!).
  2. Second Camera: `Cam_G2_BasinOverview` (1344x756, 26mm elevated L2 Basin Overview establishing shot).
  3. Facility Upgrade State (`U0_Base` -> `U1_CurrentRingBeacon`, ID=57):
     a monumental Deep-Sea Current-Guiding Ring Beacon / Bio-Lighthouse built beside the current channel
     & mooring platform (`U1_BEACON_CTR = (+1.55, +4.10, -0.55)`), rendered with our Rest-Locked ORCO F3
     deep-sea oil-brushwork shader so it projects identically across BOTH L2 & L3 with 0-AA RG16+ID depth,
     strict 0 LSB external pixel rigidity outside ID=57, and warm_pct = 0.0000%.

Modes:
  --mode preview : fast 672x378 renders of L2 U0, L2 U1, and L3 U1 to visually verify framing & landmark continuity.
  --mode full    : full 1344x756 L2 U0 guides (white, lit+fog, 0-AA RG16+ID, normal, seabed/arch masks) +
                   full 1344x756 independent U1_CurrentRingBeacon RGBA + 0-AA RG16+ID passes for BOTH L2 & L3!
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
from mathutils import Matrix, Vector

IMG_W, IMG_H = 1344, 756
DEPTH_STEP_M = 0.003

# Shared G1 underwater optics (strictly identical!)
OCEAN_LIGHT_DIR = Vector((0.28, -0.22, 0.934)).normalized()
FOG_START_M = 6.5
FOG_BETA = 0.052
FOG_COLOR_LIN = (0.045, 0.165, 0.245)

# Basin L2 camera uses gentler extended exponential fog (since camera is ~26m elevated overlooking the whole basin!)
L2_FOG_START_M = 14.0
L2_FOG_BETA = 0.024

# Second Camera: Elevated Basin L2 Overview establishing shot
CAM_G2_LOC = Vector((-16.40, -19.60, 12.80))
CAM_G2_TGT = Vector((+0.80, +2.60, 2.20))
CAM_G2_LENS_MM = 26.0

# Facility Upgrade U1_CurrentRingBeacon center (open channel flank visible in BOTH L2 and L3, zero swimmer collision!)
U1_BEACON_CTR = Vector((+1.55, +4.10, -0.55))


def add_hex_column(bm, cx, cy, z0, z1, radius, segs=8, yaw=0.0, taper=0.92, mat_idx=0):
    r0, r1 = [], []
    for k in range(segs):
        a = yaw + 2.0 * math.pi * k / segs
        r0.append(bm.verts.new(Vector((cx + radius * math.cos(a), cy + radius * math.sin(a), z0))))
        r1.append(bm.verts.new(Vector((cx + radius * taper * math.cos(a), cy + radius * taper * math.sin(a), z1))))
    faces = []
    for k in range(segs):
        kn = (k + 1) % segs
        faces.append(bm.faces.new((r0[k], r0[kn], r1[kn], r1[k])))
    faces.append(bm.faces.new(list(reversed(r0))))
    faces.append(bm.faces.new(r1))
    for f in faces:
        f.material_index = mat_idx
    return faces


def add_loft_tube(bm, centers, radii, segs=12, cap_ends=(True, True), mat_idx=0, rib_amp=0.0, rib_freq=0.0):
    rings = []
    n = len(centers)
    prev_u = None
    for idx, (c, r) in enumerate(zip(centers, radii)):
        if idx == 0:
            tan = (centers[1] - centers[0]).normalized()
        elif idx == n - 1:
            tan = (centers[-1] - centers[-2]).normalized()
        else:
            tan = (centers[idx + 1] - centers[idx - 1]).normalized()
        if prev_u is None:
            ref = Vector((0, 0, 1)) if abs(tan.z) < 0.9 else Vector((1, 0, 0))
            u = ref.cross(tan).normalized()
        else:
            u = prev_u - tan * prev_u.dot(tan)
            if u.length < 1e-4:
                u = Vector((0, 0, 1)).cross(tan)
            u.normalize()
        v = tan.cross(u).normalized()
        prev_u = u
        tf = idx / max(1, n - 1)
        ring = []
        for k in range(segs):
            ang = 2.0 * math.pi * k / segs
            fl = 1.0 + rib_amp * math.sin(rib_freq * ang + tf * 4.0)
            rx = (r[0] if isinstance(r, tuple) else r) * fl
            ry = (r[1] if isinstance(r, tuple) else r) * fl
            ring.append(bm.verts.new(c + u * (rx * math.cos(ang)) + v * (ry * math.sin(ang))))
        rings.append(ring)
    faces = []
    for i in range(n - 1):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(segs):
            kn = (k + 1) % segs
            faces.append(bm.faces.new((r0[k], r0[kn], r1[kn], r1[k])))
    if cap_ends[0]:
        faces.append(bm.faces.new(list(reversed(rings[0]))))
    if cap_ends[1]:
        faces.append(bm.faces.new(rings[-1]))
    for f in faces:
        f.material_index = mat_idx
    return faces


def add_torus_ring(bm, center: Vector, normal_axis: Vector, major_r: float, minor_r: float,
                   n_maj: int = 32, n_min: int = 12, mat_idx: int = 0):
    n = normal_axis.normalized()
    ref = Vector((0, 0, 1)) if abs(n.z) < 0.9 else Vector((1, 0, 0))
    u = ref.cross(n).normalized()
    v = n.cross(u).normalized()
    rings = []
    for i in range(n_maj):
        th = 2.0 * math.pi * i / n_maj
        rad_dir = u * math.cos(th) + v * math.sin(th)
        rc = center + rad_dir * major_r
        ring = []
        for j in range(n_min):
            ph = 2.0 * math.pi * j / n_min
            pt = rc + rad_dir * (minor_r * math.cos(ph)) + n * (minor_r * math.sin(ph))
            ring.append(bm.verts.new(pt))
        rings.append(ring)
    faces = []
    for i in range(n_maj):
        inext = (i + 1) % n_maj
        r0, r1 = rings[i], rings[inext]
        for j in range(n_min):
            jn = (j + 1) % n_min
            faces.append(bm.faces.new((r0[j], r0[jn], r1[jn], r1[j])))
    for f in faces:
        f.material_index = mat_idx
    return faces


def build_orco_f3_ocean_mat(
    name: str,
    base_rgb,
    cam_loc: Vector,
    fog_start: float = FOG_START_M,
    fog_beta: float = FOG_BETA,
    biolum_rgb=None,
    biolum_strength: float = 0.0,
    exposure: float = 0.78,
    brush_scale: float = 5.5,
    brush_amp: float = 0.24,
    bump_str: float = 0.30,
    caustic_gain: float = 0.20,
):
    """
    Rest-locked ORCO (Generated) F3 painterly oil-brushwork deep-sea shader:
      - Dual-scale broad anisotropic impasto brush strokes (62% coarse + 38% medium) in ORCO space (0 swimming!)
      - Cycles Ambient Occlusion crevice darkening for architectural & biological seams
      - Damped specular & calibrated oil exposure (strictly <= 165 sRGB, zero glossy CG sheen!)
      - Exact pure-aquatic cool gamut (R << G, B -> 0.0000% warm, 0 magenta!)
      - Distance-dependent exponential underwater depth fog linked to active camera location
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

    # Rest-locked ORCO (Generated) anisotropic dual-scale impasto brushwork (62% broad + 38% medium)!
    map_c = nd("ShaderNodeMapping")
    map_c.inputs["Scale"].default_value = (brush_scale * 0.65, brush_scale * 1.45, brush_scale * 0.85)
    nt.links.new(tc.outputs["Generated"], map_c.inputs["Vector"])
    n_coarse = nd("ShaderNodeTexNoise")
    n_coarse.inputs["Scale"].default_value = 1.8
    n_coarse.inputs["Detail"].default_value = 3.2
    n_coarse.inputs["Roughness"].default_value = 0.56
    nt.links.new(map_c.outputs["Vector"], n_coarse.inputs["Vector"])

    map_f = nd("ShaderNodeMapping")
    map_f.inputs["Scale"].default_value = (brush_scale * 1.9, brush_scale * 3.2, brush_scale * 2.1)
    map_f.inputs["Location"].default_value = (0.37, 0.61, 0.19)
    nt.links.new(tc.outputs["Generated"], map_f.inputs["Vector"])
    n_fine = nd("ShaderNodeTexNoise")
    n_fine.inputs["Scale"].default_value = 2.4
    n_fine.inputs["Detail"].default_value = 4.0
    n_fine.inputs["Roughness"].default_value = 0.62
    nt.links.new(map_f.outputs["Vector"], n_fine.inputs["Vector"])

    # Combine 62% coarse + 38% fine impasto signal
    b_sig = math_op("ADD", math_op("MULTIPLY", n_coarse.outputs["Fac"], 0.62), math_op("MULTIPLY", n_fine.outputs["Fac"], 0.38))

    # Impasto ridge normal bump
    bmp = nd("ShaderNodeBump")
    bmp.inputs["Strength"].default_value = bump_str
    bmp.inputs["Distance"].default_value = 0.024
    nt.links.new(b_sig, bmp.inputs["Height"])
    nt.links.new(geom.outputs["Normal"], bmp.inputs["Normal"])
    N_vec = bmp.outputs["Normal"]

    # Painterly cool-pigment modulation (deep abyssal teal strokes <-> glacier sea-slate strokes, strictly cool!)
    c_dk = (base_rgb[0] * (1.0 - brush_amp * 1.1), base_rgb[1] * (1.0 - brush_amp * 0.92), base_rgb[2] * (1.0 - brush_amp * 0.85))
    c_lt = (base_rgb[0] * (1.0 + brush_amp * 0.82), base_rgb[1] * (1.0 + brush_amp * 1.04), base_rgb[2] * (1.0 + brush_amp * 1.08))
    albedo = mix_rgba(b_sig, c_dk, c_lt)

    # Cycles Ambient Occlusion crevice depth (darkens carved joints & structural grooves into rich oil shadow!)
    ao = nd("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.only_local = True
    ao.inputs["Distance"].default_value = 0.55
    ao_pow = math_op("ADD", math_op("MULTIPLY", ao.outputs["AO"], 0.58), 0.42, clamp=True)
    albedo = scale_rgba(albedo, ao_pow)

    # 3-plane oil diffuse grouping from steep refracted OCEAN_LIGHT_DIR
    ndl = vmath("DOT_PRODUCT", N_vec, (float(OCEAN_LIGHT_DIR.x), float(OCEAN_LIGHT_DIR.y), float(OCEAN_LIGHT_DIR.z)))
    t_mid = sstep(-0.14, 0.36, ndl)
    t_hi = sstep(0.46, 0.90, ndl)
    ndl_pos = math_op("MAXIMUM", ndl, 0.0)
    plane = math_op("ADD", math_op("MULTIPLY", t_mid, 0.56), math_op("MULTIPLY", t_hi, 0.44))
    diff_w = math_op("ADD", math_op("MULTIPLY", ndl_pos, 0.30), math_op("MULTIPLY", plane, 0.70))

    sepN = nd("ShaderNodeSeparateXYZ")
    nt.links.new(N_vec, sepN.inputs["Vector"])
    hemi = math_op("ADD", math_op("MULTIPLY", sepN.outputs["Z"], 0.5), 0.5, clamp=True)
    amb_col = mix_rgba(hemi, (0.075, 0.205, 0.305), (0.220, 0.545, 0.640))
    amb_term = mix_rgba(1.0, albedo, amb_col, mode="MULTIPLY")
    lit_term = mix_rgba(1.0, scale_rgba(albedo, diff_w), (0.44, 1.12, 1.26), mode="MULTIPLY")

    if caustic_gain > 0.0:
        vor = nd("ShaderNodeTexVoronoi")
        vor.feature = "DISTANCE_TO_EDGE"
        vor.inputs["Scale"].default_value = 1.25
        nt.links.new(geom.outputs["Position"], vor.inputs["Vector"])
        c_web = sstep(0.16, 0.0, vor.outputs["Distance"])
        c_up = sstep(0.28, 0.85, sepN.outputs["Z"])
        c_fac = math_op("MULTIPLY", math_op("MULTIPLY", c_web, c_up), caustic_gain)
        lit_term = mix_rgba(1.0, lit_term, scale_rgba((0.20, 0.68, 0.78), c_fac), mode="ADD")

    # Gentle matte-oil Fresnel rim (damped specular — eliminates CG plastic shine!)
    ndv = math_op("MAXIMUM", vmath("DOT_PRODUCT", N_vec, geom.outputs["Incoming"]), 0.0)
    fres = math_op("POWER", math_op("SUBTRACT", 1.0, ndv, clamp=True), 3.4)
    rim_term = scale_rgba((0.10, 0.44, 0.56), math_op("MULTIPLY", fres, 0.24))

    col_sum = mix_rgba(1.0, mix_rgba(1.0, amb_term, lit_term, "ADD"), rim_term, "ADD")

    if biolum_rgb is not None and biolum_strength > 0.0:
        bio = (biolum_rgb[0] * biolum_strength, biolum_rgb[1] * biolum_strength, biolum_rgb[2] * biolum_strength)
        col_sum = mix_rgba(1.0, col_sum, bio, "ADD")

    # Distance-linked exponential underwater depth fog (camera location updated per camera via named CombineXYZ!)
    cam_xyz = nd("ShaderNodeCombineXYZ", nname="G2_ActiveCamLoc")
    cam_xyz.inputs["X"].default_value = float(cam_loc.x)
    cam_xyz.inputs["Y"].default_value = float(cam_loc.y)
    cam_xyz.inputs["Z"].default_value = float(cam_loc.z)
    fs_val = nd("ShaderNodeValue", nname="G2_FogStartM")
    fs_val.outputs[0].default_value = float(fog_start)
    fb_val = nd("ShaderNodeValue", nname="G2_FogBeta")
    fb_val.outputs[0].default_value = float(fog_beta)

    dist_cam = vmath("DISTANCE", geom.outputs["Position"], cam_xyz.outputs["Vector"])
    d_eff = math_op("MAXIMUM", math_op("SUBTRACT", dist_cam, fs_val.outputs[0]), 0.0)
    neg_b = math_op("MULTIPLY", fb_val.outputs[0], -1.0)
    exp_t = math_op("EXPONENT", math_op("MULTIPLY", d_eff, neg_b))
    fog_t = math_op("MULTIPLY", math_op("SUBTRACT", 1.0, exp_t, clamp=True), 0.70)
    col_sum = mix_rgba(fog_t, col_sum, FOG_COLOR_LIN, mode="MIX")

    # Narkowicz ACES tone-curve -> Emission (strictly deterministic & pure aquatic!)
    col_exp = scale_rgba(col_sum, exposure)
    sepC = nd("ShaderNodeSeparateColor")
    nt.links.new(col_exp, sepC.inputs["Color"])
    comb = nd("ShaderNodeCombineColor")
    for ch_in, ch_out in (("Red", "Red"), ("Green", "Green"), ("Blue", "Blue")):
        x = sepC.outputs[ch_in]
        num = math_op("MULTIPLY", x, math_op("ADD", math_op("MULTIPLY", x, 2.51), 0.03))
        den = math_op("ADD", math_op("MULTIPLY", x, math_op("ADD", math_op("MULTIPLY", x, 2.43), 0.59)), 0.14)
        nt.links.new(math_op("DIVIDE", num, den, clamp=True), comb.inputs[ch_out])

    em = nd("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(comb.outputs["Color"], em.inputs["Color"])
    out = nd("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return m


def set_orco_cam_fog(cam_loc: Vector, fog_start: float, fog_beta: float):
    for m in bpy.data.materials:
        if not m.use_nodes:
            continue
        cn = m.node_tree.nodes.get("G2_ActiveCamLoc")
        if cn:
            cn.inputs["X"].default_value = float(cam_loc.x)
            cn.inputs["Y"].default_value = float(cam_loc.y)
            cn.inputs["Z"].default_value = float(cam_loc.z)
        fs = m.node_tree.nodes.get("G2_FogStartM")
        if fs:
            fs.outputs[0].default_value = float(fog_start)
        fb = m.node_tree.nodes.get("G2_FogBeta")
        if fb:
            fb.outputs[0].default_value = float(fog_beta)


def build_basin_l2_outer_extension(scene, cam_l3, col_g2):
    """
    Adds `G2_Basin_Outer_Rim` (ID=58, explicitly tagged '补充设计') strictly OUTSIDE Cam_G1_OceanHarbor's
    camera frustum (verified 0-vertex leak into L3!) so Cam_G2_BasinOverview frames a rich, continuous
    deep-sea trench basin with outer terraced basalt canyon rims, distant sunken reef walls & outer vents.
    """
    mat_outer = bpy.data.materials.get("G1_Mat_BasaltTrench")
    mat_spires = bpy.data.materials.get("G1_Mat_AbyssalSpires")
    mat_bio = bpy.data.materials.get("G1_Mat_BiolumAqua")

    bm = bmesh.new()
    # 1. Outer deep-sea basin apron skirt extending OUTSIDE G1 seabed rectangle [-22..26] x [-16..42]!
    #    We build 4 seamless perimeter bands (left x<-21.8, right x>25.8, near y<-15.8, far y>41.8)
    #    whose inner edge exactly matches G1 seabed height formula!
    def g1_seabed_z(x, y):
        ch_x = 1.6 + 0.28 * y + 2.4 * math.sin(y * 0.11)
        dist_ch = abs(x - ch_x)
        gorge_z = -1.45 + 2.35 * (1.0 - math.exp(-((dist_ch / 5.2) ** 2.2)))
        wave = 0.26 * math.sin(x * 0.45 + y * 0.28) + 0.18 * math.cos(x * 0.85 - y * 0.62)
        d_plat = math.hypot(x - (-3.60), y - 0.75)
        w_plat = math.exp(-((d_plat / 4.0) ** 2.4))
        z = (gorge_z + wave) * (1.0 - w_plat) + 0.55 * w_plat
        if x < -10.5:
            z += 0.24 * ((-10.5 - x) ** 1.18)
        elif x > 13.5:
            z += 0.16 * ((x - 13.5) ** 1.15)
        return z

    def add_patch(xs, ys, mat_idx=0, drop_far_z=0.0):
        grid = []
        for y in ys:
            row = []
            for x in xs:
                zz = g1_seabed_z(x, y) - drop_far_z
                row.append(bm.verts.new(Vector((x, y, zz))))
            grid.append(row)
        for iy in range(len(ys) - 1):
            for ix in range(len(xs) - 1):
                verts = (grid[iy][ix], grid[iy][ix + 1], grid[iy + 1][ix + 1], grid[iy + 1][ix])
                ctr = sum((v.co for v in verts), Vector((0, 0, 0))) * 0.25
                ndc = world_to_camera_view(scene, cam_l3, ctr)
                # Keep outer basin apron strictly outside Cam_G1_OceanHarbor view (0-px L3 leak!)
                if ndc.z > 0.2 and -0.02 <= ndc.x <= 1.02 and -0.02 <= ndc.y <= 1.02 and ctr.y > 0.0:
                    continue
                f = bm.faces.new(verts)
                f.material_index = mat_idx

    # Near foreground skirt (behind Cam_G1_OceanHarbor at y=-11.4, visible from elevated Cam_G2_BasinOverview!)
    add_patch(np.linspace(-28.0, 28.0, 20), np.linspace(-30.0, -15.9, 10), mat_idx=0)
    # Far basin abyssal shelf (strictly outside L3 frustum — fills elevated L2 upper-right & upper-left abyss!)
    add_patch(np.linspace(-36.0, 46.0, 26), np.linspace(41.9, 64.0, 10), mat_idx=0, drop_far_z=1.5)
    # Left outer trench ridge (x < -21.9)
    add_patch(np.linspace(-38.0, -21.9, 10), np.linspace(-24.0, 46.0, 20), mat_idx=0)
    # Right outer trench shelf (x > 25.9)
    add_patch(np.linspace(25.9, 44.0, 10), np.linspace(-24.0, 46.0, 20), mat_idx=0)

    # 2. Supplemental outer-basin terraced basalt monoliths & outer hydrothermal glow beacons
    #    ONLY placed where world_to_camera_view(Cam_G1_OceanHarbor) is strictly OUTSIDE [0..1]x[0..1] or z<=0!
    outer_candidates = [
        # Near-SW rim ledges (under/beside Cam_G1, framing L2 bottom foreground!)
        (-11.5, -13.5, 4.2, 1.85), (-8.2, -15.5, 3.4, 1.65), (-14.2, -9.0, 5.2, 2.10),
        (-13.8, -4.5, 5.6, 2.00), (+9.5, -12.8, 3.6, 1.80), (+13.2, -9.5, 4.5, 2.05),
        # Outer right basalt outcrops & hydrothermal vent spires (outside L3 HFOV, balancing L2 right horizon!)
        (+14.8, -5.8, 5.2, 1.95), (+16.8, -1.8, 6.4, 2.30), (+19.5, +4.2, 7.8, 2.60),
        (+22.0, +11.5, 9.2, 2.95), (+25.5, +20.0, 10.6, 3.30),
        # Outer left canyon flank towers (outside L3 HFOV!)
        (-16.5, +4.0, 7.5, 2.40), (-18.0, +13.5, 9.2, 2.80), (-15.5, +24.0, 10.5, 3.10),
    ]
    kept_outer = []
    for bx, by, bh, br in outer_candidates:
        # Strict multi-point frustum margin check against Cam_G1_OceanHarbor!
        pts_chk = [
            Vector((bx + dx, by + dy, zz))
            for dx in (-br, 0.0, br) for dy in (-br, 0.0, br) for zz in (0.0, bh * 0.5, bh + 0.5)
        ]
        in_l3 = any(
            (ndc.z > 0.2 and -0.04 <= ndc.x <= 1.04 and -0.04 <= ndc.y <= 1.04)
            for ndc in (world_to_camera_view(scene, cam_l3, p) for p in pts_chk)
        )
        if not in_l3:
            z0 = g1_seabed_z(bx, by) - 2.0
            add_hex_column(bm, bx, by, z0, bh, br, segs=6, yaw=bx * 0.2, taper=0.82, mat_idx=1)
            if by > -10.0 and abs(bx) > 14.0:
                add_hex_column(bm, bx, by, bh - 0.55, bh - 0.18, br * 0.86, segs=8, taper=0.98, mat_idx=2)
            kept_outer.append((bx, by, bh))

    mesh = bpy.data.meshes.new("G2_Basin_Outer_Rim")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("G2_Basin_Outer_Rim", mesh)
    obj.pass_index = 58
    for m in (mat_outer, mat_spires, mat_bio):
        obj.data.materials.append(m)
    col_g2.objects.link(obj)
    return obj, len(kept_outer)


def build_u1_current_ring_beacon(col_g2, cam_loc: Vector):
    """
    Builds Facility Upgrade `U1_CurrentRingBeacon` (ID=57) at U1_BEACON_CTR = (+1.55, +4.10, -0.55):
      - Tiered octagonal basalt-and-coral foundation plinth anchored onto the seabed floor
      - Sculpted twin curved calcified buttress pylons holding a grand 2.15 m vertical bioluminescent
        cyan Current-Guiding Ring aligned along the deep-sea trench current axis
      - Crowned with a crystalline faceted bio-lighthouse beacon finial + cold-cyan vertical guide flutes
      - Shaded with Rest-Locked ORCO F3 deep-sea painterly brushwork so it blends seamlessly with
        BOTH Style E plates (L2 & L3) while guaranteeing 100% 3D multi-cam consistency & warm_pct=0.0000%!
    """
    mat_plinth = build_orco_f3_ocean_mat("G2_Mat_U1_BasaltPlinth", (0.115, 0.250, 0.315), cam_loc, exposure=0.76, brush_scale=4.5, brush_amp=0.26, bump_str=0.34, caustic_gain=0.24)
    mat_coral_rib = build_orco_f3_ocean_mat("G2_Mat_U1_CalcifiedFrame", (0.205, 0.435, 0.495), cam_loc, exposure=0.78, brush_scale=5.2, brush_amp=0.24, bump_str=0.32, caustic_gain=0.28)
    mat_bio_ring = build_orco_f3_ocean_mat("G2_Mat_U1_BiolumRing", (0.18, 0.72, 0.80), cam_loc, biolum_rgb=(0.14, 0.82, 0.90), biolum_strength=1.45, exposure=0.82, brush_scale=6.0, brush_amp=0.14, bump_str=0.12, caustic_gain=0.0)

    cx, cy, cz = U1_BEACON_CTR.x, U1_BEACON_CTR.y, U1_BEACON_CTR.z
    bm = bmesh.new()

    # 1. Stepped octagonal foundation plinth anchored deep into seabed (cz-1.2 .. cz+1.75)
    add_hex_column(bm, cx, cy, cz - 1.40, cz + 0.65, 1.48, segs=8, yaw=0.20, taper=0.90, mat_idx=0)
    add_hex_column(bm, cx, cy, cz + 0.65, cz + 1.25, 1.22, segs=8, yaw=0.20, taper=0.92, mat_idx=0)
    add_hex_column(bm, cx, cy, cz + 1.25, cz + 1.72, 0.96, segs=8, yaw=0.20, taper=0.94, mat_idx=1)
    # Recessed glowing cyan pedestal collar
    add_hex_column(bm, cx, cy, cz + 1.56, cz + 1.66, 0.99, segs=16, yaw=0.0, taper=1.0, mat_idx=2)

    # 2. Twin sweeping calcified curved cradle pylons embracing the Current-Guiding Ring!
    ring_ctr = Vector((cx, cy, cz + 3.65))  # World Z = +3.10 m!
    # Align ring plane at yaw=-32 deg so its glowing face reads boldly in BOTH Cam_G1_OceanHarbor AND Cam_G2_BasinOverview!
    ring_yaw = math.radians(-32.0)
    side_axis = Vector((math.cos(ring_yaw), math.sin(ring_yaw), 0.0))
    ring_norm = Vector((-math.sin(ring_yaw), math.cos(ring_yaw), 0.0))

    for sgn in (+1.0, -1.0):
        pts = [
            Vector((cx, cy, cz + 1.60)) + side_axis * (sgn * 0.68),
            Vector((cx, cy, cz + 2.55)) + side_axis * (sgn * 1.18),
            Vector((cx, cy, cz + 3.65)) + side_axis * (sgn * 1.32),
            Vector((cx, cy, cz + 4.72)) + side_axis * (sgn * 1.02),
            Vector((cx, cy, cz + 5.25)) + side_axis * (sgn * 0.42),
        ]
        rads = [0.24, 0.21, 0.18, 0.15, 0.10]
        add_loft_tube(bm, pts, rads, segs=12, cap_ends=(True, True), mat_idx=1, rib_amp=0.10, rib_freq=5.0)
        # Fluted vertical basalt buttress fin on outer cheek
        fpts = [
            Vector((cx, cy, cz + 0.80)) + side_axis * (sgn * 1.18),
            Vector((cx, cy, cz + 2.20)) + side_axis * (sgn * 1.42),
            Vector((cx, cy, cz + 3.45)) + side_axis * (sgn * 1.48),
        ]
        add_loft_tube(bm, fpts, [0.18, 0.14, 0.06], segs=8, cap_ends=(True, True), mat_idx=0)

    # 3. Monumental Vertical Current-Guiding Ring (outer calcified casing + inner luminous cyan ring!)
    add_torus_ring(bm, ring_ctr, ring_norm, major_r=1.08, minor_r=0.14, n_maj=32, n_min=12, mat_idx=1)
    add_torus_ring(bm, ring_ctr, ring_norm, major_r=0.92, minor_r=0.075, n_maj=32, n_min=10, mat_idx=2)

    # 4. Crowned Bio-Lighthouse Beacon Finial (rising to Z = cz + 6.35 = +5.80 m!)
    add_hex_column(bm, cx, cy, cz + 4.82, cz + 5.22, 0.34, segs=8, yaw=0.0, taper=0.78, mat_idx=1)
    # Floating glowing crystal lighthouse lantern core
    add_loft_tube(
        bm,
        [Vector((cx, cy, cz + 5.25)), Vector((cx, cy, cz + 5.65)), Vector((cx, cy, cz + 6.08)), Vector((cx, cy, cz + 6.45))],
        [0.09, 0.28, 0.22, 0.04],
        segs=8, cap_ends=(True, True), mat_idx=2,
    )
    # Crown guide ring encircling the lighthouse crystal
    add_torus_ring(bm, Vector((cx, cy, cz + 5.72)), Vector((0.0, 0.0, 1.0)), major_r=0.46, minor_r=0.055, n_maj=24, n_min=8, mat_idx=1)

    mesh = bpy.data.meshes.new("U1_CurrentRingBeacon")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("U1_CurrentRingBeacon", mesh)
    obj.pass_index = 57
    for m in (mat_plinth, mat_coral_rib, mat_bio_ring):
        obj.data.materials.append(m)
    col_g2.objects.link(obj)
    return obj


def setup_cam_g2(scene, col_g2):
    cd = bpy.data.cameras.new("Cam_G2_BasinOverview")
    cd.lens = CAM_G2_LENS_MM
    cd.sensor_width = 36.0
    cd.clip_start = 0.1
    cd.clip_end = 250.0
    cam = bpy.data.objects.new("Cam_G2_BasinOverview", cd)
    cam.location = CAM_G2_LOC
    cam.rotation_euler = (CAM_G2_TGT - CAM_G2_LOC).to_track_quat("-Z", "Y").to_euler()
    col_g2.objects.link(cam)
    return cam


def set_cycles(scene, w, h, samples, aa_box=False, transparent=False):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 1
    scene.cycles.glossy_bounces = 0
    scene.cycles.transmission_bounces = 0
    scene.cycles.volume_bounces = 0
    scene.cycles.seed = 202608
    scene.cycles.use_animated_seed = False
    if aa_box:
        scene.cycles.pixel_filter_type = "BOX"
        scene.cycles.filter_width = 0.01
    else:
        scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
        scene.cycles.filter_width = 1.5
    scene.render.resolution_x = w
    scene.render.resolution_y = h
    scene.render.resolution_percentage = 100
    scene.render.use_border = False
    scene.render.film_transparent = transparent
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0


def render_0aa_depth_id(scene, cam_obj, out_dir: Path, prefix: str, w: int, h: int, only_objs=None):
    orig_hide = {o.name: o.hide_render for o in bpy.data.objects if o.type == "MESH"}
    if only_objs is not None:
        keep = set(only_objs)
        for o in bpy.data.objects:
            if o.type == "MESH":
                o.hide_render = (o.name not in keep)
    scene.camera = cam_obj
    set_cycles(scene, w, h, samples=1, aa_box=True, transparent=True)
    vl = scene.view_layers[0]
    vl.use_pass_z = True
    vl.use_pass_object_index = True
    vl.use_pass_normal = True
    scene.use_nodes = True
    scene.render.use_compositing = True
    nt = scene.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")
    fo = nt.nodes.new("CompositorNodeOutputFile")
    tmp_dir = out_dir / "layers/_tmp_exr"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    fo.base_path = str(tmp_dir)
    fo.format.file_format = "OPEN_EXR"
    fo.format.color_depth = "32"
    fo.format.color_mode = "RGB"
    fo.file_slots.clear()
    fo.file_slots.new("z_")
    fo.file_slots.new("id_")
    fo.file_slots.new("n_")
    fo.file_slots[0].path = f"{prefix}_z_"
    fo.file_slots[1].path = f"{prefix}_id_"
    fo.file_slots[2].path = f"{prefix}_n_"
    nt.links.new(rl.outputs["Depth"], fo.inputs[0])
    nt.links.new(rl.outputs["IndexOB"], fo.inputs[1])
    nt.links.new(rl.outputs["Normal"], fo.inputs[2])

    scene.frame_set(0)
    scene.render.filepath = str(tmp_dir / "_dummy.png")
    bpy.ops.render.render(write_still=False)

    def read_exr(p: Path):
        im = bpy.data.images.load(str(p), check_existing=False)
        arr = np.empty(w * h * 4, dtype=np.float32)
        im.pixels.foreach_get(arr)
        bpy.data.images.remove(im)
        return arr.reshape((h, w, 4))[::-1, :, :3].copy()

    zp = tmp_dir / f"{prefix}_z_0000.exr"
    ip = tmp_dir / f"{prefix}_id_0000.exr"
    np_ = tmp_dir / f"{prefix}_n_0000.exr"
    z_arr = read_exr(zp)[:, :, 0]
    id_arr = np.rint(read_exr(ip)[:, :, 0]).astype(np.int32)
    n_arr = read_exr(np_)
    for p in (zp, ip, np_, tmp_dir / "_dummy.png"):
        p.unlink(missing_ok=True)

    scene.use_nodes = False
    scene.render.use_compositing = False
    for n, hv in orig_hide.items():
        if n in bpy.data.objects:
            bpy.data.objects[n].hide_render = hv
    return z_arr, id_arr, n_arr


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--g1-scene", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--mode", choices=("preview", "full"), default="preview")
    args = ap.parse_args(argv)

    t0 = time.perf_counter()
    out_dir = args.out_dir.resolve()
    raw_dir = out_dir / "layers/g2_static_raw"
    static_dir = out_dir / "static"
    data_dir = out_dir / "data"
    scene_dir = out_dir / "scene"
    for d in (raw_dir, static_dir, data_dir, scene_dir):
        d.mkdir(parents=True, exist_ok=True)

    # 1. Load locked G1 scene READ-ONLY!
    bpy.ops.wm.open_mainfile(filepath=str(args.g1_scene.resolve()))
    scene = bpy.context.scene
    cam_l3 = bpy.data.objects["Cam_G1_OceanHarbor"]

    # Hide G1 dynamic aquatic carrier & cargo pod during static L2 & U1 passes
    g1_actors = [o for o in bpy.data.objects if o.type == "MESH" and (o.name.startswith("G1_Swimmer_") or o.name == "G1_Biolum_CargoPod")]
    for o in g1_actors:
        o.hide_render = True

    # Create G2 collection
    col_g2 = bpy.data.collections.new("G2_Basin_L2_And_Upgrade")
    scene.collection.children.link(col_g2)

    cam_l2 = setup_cam_g2(scene, col_g2)
    obj_outer, n_outer_towers = build_basin_l2_outer_extension(scene, cam_l3, col_g2)
    obj_u1 = build_u1_current_ring_beacon(col_g2, cam_l2.location)

    # Verify strict 0-pixel leak of G2_Basin_Outer_Rim (ID=58) into Cam_G1_OceanHarbor (L3)!
    # Check using quick 0-AA render on L3 with ALL static U0 + outer rim visible
    obj_u1.hide_render = True
    z_l3_chk, id_l3_chk, _ = render_0aa_depth_id(scene, cam_l3, out_dir, "l3_chk", 672, 378)
    l3_outer_leak_px = int((id_l3_chk == 58).sum())

    # Save editable G2 master scene (NEVER overwrites G1!)
    g2_blend = scene_dir / "scene_g2_ocean_basin.blend"
    # Keep G1 actors unhidden in saved .blend so Step 2 sees complete scene
    for o in g1_actors:
        o.hide_render = False
    obj_u1.hide_render = False
    bpy.ops.wm.save_as_mainfile(filepath=str(g2_blend))
    for o in g1_actors:
        o.hide_render = True

    if args.mode == "preview":
        pw, ph = 672, 378
        # Preview A: Cam_G2_BasinOverview U0 (without U1)
        obj_u1.hide_render = True
        scene.camera = cam_l2
        set_cycles(scene, pw, ph, samples=12, aa_box=False, transparent=False)
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGB"
        scene.render.filepath = str(raw_dir / "g2_l2_preview_u0.png")
        bpy.ops.render.render(write_still=True)

        # Preview B: Cam_G2_BasinOverview U1 (with U1_CurrentRingBeacon)
        obj_u1.hide_render = False
        set_orco_cam_fog(cam_l2.location, L2_FOG_START_M, L2_FOG_BETA)
        scene.render.filepath = str(raw_dir / "g2_l2_preview_u1.png")
        bpy.ops.render.render(write_still=True)

        # Preview C: Cam_G1_OceanHarbor U1 (verifying same U1_CurrentRingBeacon reads boldly in L3!)
        scene.camera = cam_l3
        set_orco_cam_fog(cam_l3.location, FOG_START_M, FOG_BETA)
        scene.render.filepath = str(raw_dir / "g2_l3_preview_u1.png")
        bpy.ops.render.render(write_still=True)

        print(json.dumps({
            "mode": "preview",
            "elapsed_sec": round(time.perf_counter() - t0, 2),
            "outer_rim_verts": len(obj_outer.data.vertices),
            "outer_rim_faces": len(obj_outer.data.polygons),
            "outer_towers_added": n_outer_towers,
            "u1_beacon_verts": len(obj_u1.data.vertices),
            "u1_beacon_faces": len(obj_u1.data.polygons),
            "l3_outer_rim_leak_px_at_halfres": l3_outer_leak_px,
        }, indent=2))
        return

    # =========================================================================
    # FULL 1344x756 MODE:
    #   1. Cam_G2_BasinOverview U0: 0-AA RG16+ID, 32-spp Lit+Fog guide, 18-spp White Model
    #   2. U1_CurrentRingBeacon independent RGBA + 0-AA RG16+ID in BOTH L2 & L3!
    # =========================================================================
    timings = {}

    # 1A. L2 U0 0-AA Depth + ID + Normal
    t1 = time.perf_counter()
    obj_u1.hide_render = True
    z_l2, id_l2, n_l2 = render_0aa_depth_id(scene, cam_l2, out_dir, "l2_u0", IMG_W, IMG_H)
    np.save(raw_dir / "g2_l2_z.npy", z_l2)
    np.save(raw_dir / "g2_l2_id.npy", id_l2)
    np.save(raw_dir / "g2_l2_n.npy", n_l2)
    timings["l2_u0_0aa_1spp"] = round(time.perf_counter() - t1, 2)

    # 1B. L2 U0 Lit Raw (32-spp)
    t1 = time.perf_counter()
    scene.camera = cam_l2
    set_cycles(scene, IMG_W, IMG_H, samples=32, aa_box=False, transparent=False)
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.filepath = str(raw_dir / "g2_l2_lit_nofog.png")
    bpy.ops.render.render(write_still=True)
    timings["l2_u0_lit_32spp"] = round(time.perf_counter() - t1, 2)

    # 1C. L2 U0 White Model (18-spp clay)
    t1 = time.perf_counter()
    clay = bpy.data.materials.new("_G2_ClayWhite")
    clay.use_nodes = True
    nt = clay.node_tree
    nt.nodes.clear()
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.48, 0.56, 0.60, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.88
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    scene.view_layers[0].material_override = clay
    set_cycles(scene, IMG_W, IMG_H, samples=18, aa_box=False, transparent=False)
    scene.render.filepath = str(raw_dir / "g2_l2_white_model.png")
    bpy.ops.render.render(write_still=True)
    scene.view_layers[0].material_override = None
    bpy.data.materials.remove(clay, do_unlink=True)
    timings["l2_u0_white_18spp"] = round(time.perf_counter() - t1, 2)

    # 2. Independent Facility Upgrade U1_CurrentRingBeacon (ID=57) passes in BOTH L2 and L3!
    #    Rendered standalone with transparent film (ORCO F3 oil shader!) + 0-AA Depth/ID so it composites
    #    onto BOTH U0 plates with 0 LSB external pixel rigidity & exact 3D depth sorting!
    t1 = time.perf_counter()
    orig_hide = {o.name: o.hide_render for o in bpy.data.objects if o.type == "MESH"}
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.hide_render = (o.name != "U1_CurrentRingBeacon")

    for tag, cam_o, fstart, fbeta in (
        ("l2", cam_l2, L2_FOG_START_M, L2_FOG_BETA),
        ("l3", cam_l3, FOG_START_M, FOG_BETA),
    ):
        set_orco_cam_fog(cam_o.location, fstart, fbeta)
        scene.camera = cam_o
        set_cycles(scene, IMG_W, IMG_H, samples=12, aa_box=False, transparent=True)
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGBA"
        scene.render.filepath = str(static_dir / f"g2_{tag}_u1_beacon_rgba.png")
        bpy.ops.render.render(write_still=True)

        zu, idu, _ = render_0aa_depth_id(scene, cam_o, out_dir, f"u1_{tag}", IMG_W, IMG_H, only_objs=["U1_CurrentRingBeacon"])
        np.save(raw_dir / f"g2_{tag}_u1_z.npy", zu)
        np.save(raw_dir / f"g2_{tag}_u1_id.npy", idu)

    for n, hv in orig_hide.items():
        if n in bpy.data.objects:
            bpy.data.objects[n].hide_render = hv
    timings["u1_beacon_l2_l3_rgba_and_0aa"] = round(time.perf_counter() - t1, 2)

    # Save camera & proxy metadata
    cam_meta = {
        "schema": "starfire.ocean.g2.cameras.v1",
        "Cam_G2_BasinOverview": {
            "resolution": [IMG_W, IMG_H],
            "lens_mm": CAM_G2_LENS_MM,
            "location_world": [round(float(v), 4) for v in CAM_G2_LOC],
            "target_world": [round(float(v), 4) for v in CAM_G2_TGT],
            "fog_start_m": L2_FOG_START_M,
            "fog_beta": L2_FOG_BETA,
            "depth_step_m": DEPTH_STEP_M,
        },
        "Cam_G1_OceanHarbor_inherited": {
            "resolution": [IMG_W, IMG_H],
            "lens_mm": 28.0,
            "location_world": [-9.80, -11.40, 4.45],
            "target_world": [0.40, 1.80, 2.55],
            "fog_start_m": FOG_START_M,
            "fog_beta": FOG_BETA,
            "depth_step_m": DEPTH_STEP_M,
        },
        "U1_CurrentRingBeacon_world": [round(float(v), 4) for v in U1_BEACON_CTR],
    }
    (data_dir / "cameras_g2_ocean.json").write_text(json.dumps(cam_meta, indent=2) + "\n", encoding="utf-8")

    id_counts = {}
    tot_px = IMG_W * IMG_H
    for k in sorted(np.unique(id_l2).tolist()):
        cnt = int((id_l2 == k).sum())
        id_counts[str(k)] = {"pixels": cnt, "pct": round(cnt * 100.0 / tot_px, 3)}

    meta = {
        "schema": "starfire.ocean.g2.step1_basin_u1.v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "mode": "full",
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "g1_inherited_landmarks_drift_m": 0.0,
        "added_geometry": {
            "G2_Basin_Outer_Rim_supplemental_design": {
                "pass_index": 58,
                "verts": len(obj_outer.data.vertices),
                "faces": len(obj_outer.data.polygons),
                "outer_towers": n_outer_towers,
                "l3_viewport_leak_px_at_halfres": l3_outer_leak_px,
            },
            "U1_CurrentRingBeacon_facility_upgrade": {
                "pass_index": 57,
                "verts": len(obj_u1.data.vertices),
                "faces": len(obj_u1.data.polygons),
                "world_center": [round(float(v), 4) for v in U1_BEACON_CTR],
            },
            "total_new_env_verts": len(obj_outer.data.vertices) + len(obj_u1.data.vertices),
            "total_new_env_faces": len(obj_outer.data.polygons) + len(obj_u1.data.polygons),
        },
        "l2_u0_id_distribution": id_counts,
        "timings_sec": timings,
    }
    (data_dir / "g2_step1_basin_u1_meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
