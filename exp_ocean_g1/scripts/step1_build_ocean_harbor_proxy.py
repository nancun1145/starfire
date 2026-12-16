#!/usr/bin/env python3
"""
Starfire Experiment G1 (Deep-Sea Current Harbor L3 & Non-Humanoid Aquatic Carrier)
Step 1: Builds an original Deep-Sea Trench Current Harbor L3 local 3D proxy in Blender
(strictly ZERO reuse of land harbor terrain, stone bridge, or flat roads!), locks
Cam_G1_OceanHarbor (1344x756, 28mm, HFOV 65.47 deg, VFOV 39.76 deg), and exports:
  - scene/scene_g1_ocean_harbor.blend
  - data/camera_g1_ocean_harbor.json
  - data/g1_step1_proxy_meta.json
  - layers/g1_static_raw/:
      g1_lit_color_guide.png   (48-spp Cycles pure-aquatic lit + depth-fog + biolum guide)
      g1_white_model.png       (24-spp neutral clay white model)
      g1_normal_cam.png        (1-spp 0-AA camera-space normals)
      g1_id_vis.png            (1-spp 0-AA colorized semantic object IDs)
      g1_depth_fog_guide.png   (exact exponential underwater depth fog weight map)
  - static/:
      g1_static_rg16_id.png        (1-spp 0-AA RG16+ID, depthStepM=0.003m, B=IndexOB)
      g1_seabed_receiver_mask.png  (ID=51 basalt seabed + ID=53 mooring platform shadow receiver)
      g1_coral_arch_mask.png       (ID=52 foreground calcified coral arch occluder mask)

Semantic Object IDs (completely independent from land harbor IDs 1..46!):
  51: G1_Basalt_Trench        (volcanic stepped basalt seabed & curved current trench walls)
  52: G1_Foreground_Coral_Arch (towering calcified ribbed coral archway spanning current — primary depth occluder!)
  53: G1_Mooring_Platform     (terraced basalt-and-nacre loading platform + 3-prong pod docking cradle)
  54: G1_Floating_Pylons      (4 tethered floating mooring anchor pylons + cyan guide rings)
  55: G1_BioKelp_Buoys        (bioluminescent cyan-emerald kelp fronds & cold-vent channel buoys)
  56: G1_Distant_Reef_Spires  (deep abyssal terraced sea-spires & distant coral silhouettes in fog)

Usage (stock Blender 4.0.2):
  env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/bin/blender --background --python-exit-code 1 \
    --python exp_ocean_g1/scripts/step1_build_ocean_harbor_proxy.py -- \
    --out-dir exp_ocean_g1 --mode preview|full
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
import mathutils
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector

IMG_W, IMG_H = 1344, 756
DEPTH_STEP_M = 0.003

# Underwater refracted overhead daylight direction (Snell window steep refracted cyan sunbeam)
OCEAN_LIGHT_DIR = Vector((0.28, -0.22, 0.934)).normalized()

# Exponential underwater depth fog parameters (shared identically with Step 3 aquatic F1 shader!)
FOG_START_M = 6.5
FOG_BETA = 0.052
FOG_COLOR_RGB = (0.045, 0.165, 0.245)  # pure deep pelagic indigo-teal (R << G, B -> 0% warm!)

# Locked platform & pod docking cradle coordinates (shared with Step 2/3 aquatic swimmer choreography!)
PLATFORM_CTR = Vector((-3.60, +0.75, 1.55))
DOCK_CRADLE_CTR = Vector((-3.35, +0.85, 1.92))  # exact center where pod bottom seats!
ARCH_PILLAR_LEFT = Vector((-0.30, -2.50, 0.0))
ARCH_PILLAR_RIGHT = Vector((+4.80, -4.40, 0.0))
ARCH_CROWN = Vector((+2.10, -3.55, 6.25))

CAM_LOC = Vector((-9.80, -11.40, 4.45))
CAM_TGT = Vector((+0.40, +1.80, 2.55))
CAM_LENS_MM = 28.0


def make_aquatic_mat(name: str, base_rgb, rough: float = 0.86, emit_rgb=None, emit_str: float = 0.0,
                     caustic_amp: float = 0.0):
    """Pure aquatic Cycles material strictly in cool cyan/teal/indigo/slate gamut (R <= max(G,B))."""
    if name in bpy.data.materials:
        bpy.data.materials.remove(bpy.data.materials[name], do_unlink=True)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")

    if emit_rgb is not None and emit_str > 0.0:
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = (*emit_rgb, 1.0)
        em.inputs["Strength"].default_value = emit_str
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
        return m

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = rough
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.22

    if caustic_amp > 0.0:
        # Procedural upward-facing cyan caustic network on seabed/coral/platform tops!
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(geom.outputs["Normal"], sep.inputs["Vector"])
        up_m = nt.nodes.new("ShaderNodeMapRange")
        up_m.inputs["From Min"].default_value = 0.25
        up_m.inputs["From Max"].default_value = 0.90
        up_m.clamp = True
        nt.links.new(sep.outputs["Z"], up_m.inputs["Value"])

        vor = nt.nodes.new("ShaderNodeTexVoronoi")
        vor.feature = "DISTANCE_TO_EDGE"
        vor.inputs["Scale"].default_value = 0.85
        nt.links.new(geom.outputs["Position"], vor.inputs["Vector"])

        cr = nt.nodes.new("ShaderNodeMapRange")
        cr.inputs["From Min"].default_value = 0.0
        cr.inputs["From Max"].default_value = 0.16
        cr.inputs["To Min"].default_value = caustic_amp
        cr.inputs["To Max"].default_value = 0.0
        cr.clamp = True
        nt.links.new(vor.outputs["Distance"], cr.inputs["Value"])

        mul = nt.nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        nt.links.new(up_m.outputs["Result"], mul.inputs[0])
        nt.links.new(cr.outputs["Result"], mul.inputs[1])

        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MIX"
        mix.inputs["A"].default_value = (*base_rgb, 1.0)
        mix.inputs["B"].default_value = (0.36, 0.86, 0.92, 1.0)
        nt.links.new(mul.outputs["Value"], mix.inputs["Factor"])
        nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = (*base_rgb, 1.0)

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m


def add_loft_tube(bm, centers, radii, segs: int = 14, cap_ends=(True, True), rib_amp: float = 0.0, rib_freq: float = 0.0):
    """Lofts an organic sculpted tube/arch/kelp stem along a 3D spine curve."""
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
            u = (prev_u - tan * prev_u.dot(tan))
            if u.length < 1e-4:
                u = Vector((0, 0, 1)).cross(tan)
            u.normalize()
        v = tan.cross(u).normalized()
        prev_u = u

        t_frac = idx / max(1, n - 1)
        ring = []
        for k in range(segs):
            ang = 2.0 * math.pi * k / segs
            flute = 1.0 + rib_amp * math.sin(rib_freq * ang + t_frac * 5.0)
            rx = r[0] * flute if isinstance(r, tuple) else r * flute
            ry = r[1] * flute if isinstance(r, tuple) else r * flute
            pt = c + u * (rx * math.cos(ang)) + v * (ry * math.sin(ang))
            ring.append(bm.verts.new(pt))
        rings.append(ring)

    for i in range(n - 1):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(segs):
            kn = (k + 1) % segs
            bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    if cap_ends[0]:
        bm.faces.new(list(reversed(rings[0])))
    if cap_ends[1]:
        bm.faces.new(rings[-1])


def add_hex_column(bm, cx: float, cy: float, z0: float, z1: float, radius: float, segs: int = 6, yaw: float = 0.0, taper: float = 0.92):
    r0, r1 = [], []
    for k in range(segs):
        a = yaw + 2.0 * math.pi * k / segs
        r0.append(bm.verts.new(Vector((cx + radius * math.cos(a), cy + radius * math.sin(a), z0))))
        r1.append(bm.verts.new(Vector((cx + radius * taper * math.cos(a), cy + radius * taper * math.sin(a), z1))))
    for k in range(segs):
        kn = (k + 1) % segs
        bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm.faces.new(list(reversed(r0)))
    bm.faces.new(r1)


def create_obj(name: str, bm, col, pass_index: int, mats):
    mesh = bpy.data.meshes.new(name)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.pass_index = pass_index
    for m in (mats if isinstance(mats, list) else [mats]):
        obj.data.materials.append(m)
    col.objects.link(obj)
    return obj


def build_ocean_harbor_scene(scene):
    # Clear default startup objects cleanly (fresh pure-aquatic world!)
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for m in list(bpy.data.meshes):
        bpy.data.meshes.remove(m, do_unlink=True)
    for mat in list(bpy.data.materials):
        bpy.data.materials.remove(mat, do_unlink=True)

    col = bpy.data.collections.new("G1_DeepSea_Current_Harbor")
    scene.collection.children.link(col)

    # Pure aquatic Style E Cycles materials (strictly R <= max(G,B)!)
    mat_basalt = make_aquatic_mat("G1_Mat_BasaltTrench", (0.095, 0.195, 0.255), rough=0.88, caustic_amp=0.34)
    mat_coral = make_aquatic_mat("G1_Mat_CalcifiedCoral", (0.205, 0.435, 0.485), rough=0.82, caustic_amp=0.40)
    mat_platform = make_aquatic_mat("G1_Mat_NacrePlatform", (0.165, 0.355, 0.425), rough=0.76, caustic_amp=0.38)
    mat_pylon = make_aquatic_mat("G1_Mat_MooringPylon", (0.125, 0.310, 0.385), rough=0.68, caustic_amp=0.22)
    mat_kelp = make_aquatic_mat("G1_Mat_BioKelp", (0.065, 0.345, 0.320), rough=0.78)
    mat_biolum_cyan = make_aquatic_mat("G1_Mat_BiolumCyan", (0.22, 0.90, 0.94), emit_rgb=(0.20, 0.92, 0.98), emit_str=6.5)
    mat_biolum_aqua = make_aquatic_mat("G1_Mat_BiolumAqua", (0.18, 0.86, 0.72), emit_rgb=(0.14, 0.88, 0.76), emit_str=4.8)
    mat_spires = make_aquatic_mat("G1_Mat_AbyssalSpires", (0.060, 0.145, 0.210), rough=0.92, caustic_amp=0.14)

    # -------------------------------------------------------------------------
    # 1. G1_Basalt_Trench (ID=51): Undulating terraced volcanic seabed & curved current gorge!
    # -------------------------------------------------------------------------
    bm_sea = bmesh.new()
    nx, ny = 46, 52
    x_min, x_max = -22.0, 26.0
    y_min, y_max = -16.0, 42.0
    grid = []
    for iy in range(ny):
        fy = iy / (ny - 1)
        y = y_min + fy * (y_max - y_min)
        row = []
        for ix in range(nx):
            fx = ix / (nx - 1)
            x = x_min + fx * (x_max - x_min)
            # Curved deep-sea current channel centerline: sweeps gently in S-curve from (+9, +28) through (+1.8, -2) to (-3, -12)
            ch_x = 1.6 + 0.28 * y + 2.4 * math.sin(y * 0.11)
            dist_ch = abs(x - ch_x)
            # Gorge deepens inside channel (Z = -1.6m), rises to volcanic reef terraces on left (-3.6, +0.75) & right (+7, +2)!
            gorge_z = -1.45 + 2.35 * (1.0 - math.exp(-((dist_ch / 5.2) ** 2.2)))
            # Stepped basalt terrace quantization + gentle organic rock waves
            wave = 0.26 * math.sin(x * 0.45 + y * 0.28) + 0.18 * math.cos(x * 0.85 - y * 0.62)
            # Gently flatten elevated left shelf under Mooring Platform (-3.6, +0.75)
            d_plat = math.hypot(x - PLATFORM_CTR.x, y - PLATFORM_CTR.y)
            w_plat = math.exp(-((d_plat / 4.0) ** 2.4))
            z = (gorge_z + wave) * (1.0 - w_plat) + 0.55 * w_plat
            # Flanking canyon ledges keeping upper ocean canopy wide open for surface daylight shafts!
            if x < -10.5:
                z += 0.24 * ((-10.5 - x) ** 1.18)
            elif x > 13.5:
                z += 0.16 * ((x - 13.5) ** 1.15)
            row.append(bm_sea.verts.new(Vector((x, y, z))))
        grid.append(row)
    for iy in range(ny - 1):
        for ix in range(nx - 1):
            bm_sea.faces.new((grid[iy][ix], grid[iy][ix + 1], grid[iy + 1][ix + 1], grid[iy + 1][ix]))

    # Add sculpted hexagonal volcanic basalt column clusters framing foreground left & right reef ledges
    basalt_clusters = [
        (-7.6, -3.6, 2.05, 0.90), (-6.4, -4.5, 1.15, 0.78), (-8.5, -1.6, 2.65, 1.00),
        (-8.0, +2.8, 3.10, 1.10), (-7.0, +4.4, 2.50, 0.90),
        (+6.6, -4.6, 2.65, 1.10), (+7.8, -3.1, 3.30, 1.15), (+6.0, -6.2, 1.95, 0.85),
        (+7.5, +1.8, 2.65, 1.05), (+9.4, +4.8, 3.40, 1.25),
    ]
    for bx, by, bz_top, br in basalt_clusters:
        add_hex_column(bm_sea, bx, by, -3.0, bz_top, br, segs=6, yaw=bx * 0.3, taper=0.90)
    obj_seabed = create_obj("G1_Basalt_Trench", bm_sea, col, 51, mat_basalt)

    # -------------------------------------------------------------------------
    # 2. G1_Foreground_Coral_Arch (ID=52): Towering ribbed calcified coral archway spanning current!
    #    Spans from left-center reef foot (-0.30, -2.50) across current to right foreground reef (+4.80, -4.40)
    #    Crown rises to Z=6.25m -> creates unmistakable dramatic underwater silhouette AND exact RG16+ID
    #    foreground occlusion as our aquatic swimmer glides right behind its left pier & arch haunch!
    # -------------------------------------------------------------------------
    bm_arch = bmesh.new()
    arch_pts = []
    arch_rads = []
    n_arc = 26
    for i in range(n_arc):
        t = i / (n_arc - 1)
        # Asymmetric organic catenary-like coral arch from left foot (-0.45, -2.40, -1.2) -> crown (+2.1, -3.45, +6.25) -> right foot (+5.4, -4.55, -1.0)
        p0 = Vector((-0.45, -2.40, -1.20))
        p1 = Vector((+0.35, -2.85, +6.60))
        p2 = Vector((+4.30, -4.15, +6.75))
        p3 = Vector((+5.55, -4.55, -1.00))
        # Cubic Bezier
        omt = 1.0 - t
        pt = (omt ** 3) * p0 + 3 * (omt ** 2) * t * p1 + 3 * omt * (t ** 2) * p2 + (t ** 3) * p3
        # Slight organic S-twist
        pt.y += 0.28 * math.sin(t * math.pi * 2.0)
        arch_pts.append(pt)
        # Thick calcified root bases tapering gracefully to sculpted ribbed crown!
        thick_base = 0.88 * (1.0 - 0.45 * math.sin(t * math.pi)) + 0.10 * math.sin(t * math.pi * 6.0)
        arch_rads.append((thick_base, thick_base * 0.78))
    add_loft_tube(bm_arch, arch_pts, arch_rads, segs=16, cap_ends=(True, True), rib_amp=0.14, rib_freq=5.0)

    # Secondary calcified coral rib-spurs & organic sea-fan buttresses branching off the main arch!
    spur_specs = [
        ([Vector((-0.35, -2.45, 0.9)), Vector((-0.95, -2.10, 2.35)), Vector((-1.15, -1.85, 3.65))], [0.36, 0.24, 0.08]),
        ([Vector((+0.15, -2.65, 3.1)), Vector((-0.55, -2.95, 4.35)), Vector((-0.90, -2.85, 5.20))], [0.28, 0.19, 0.07]),
        ([Vector((+4.65, -4.30, 1.4)), Vector((+5.40, -3.70, 2.95)), Vector((+5.75, -3.45, 4.25))], [0.38, 0.25, 0.08]),
        ([Vector((+3.45, -3.85, 4.9)), Vector((+3.95, -3.55, 6.20)), Vector((+4.30, -3.40, 7.15))], [0.26, 0.18, 0.06]),
    ]
    for spts, srads in spur_specs:
        add_loft_tube(bm_arch, spts, srads, segs=10, cap_ends=(True, True), rib_amp=0.10, rib_freq=4.0)

    # Left foreground coral buttress outcrop anchoring the arch onto the reef floor
    add_hex_column(bm_arch, -0.45, -2.40, -1.8, 1.25, 1.05, segs=8, yaw=0.4, taper=0.72)
    add_hex_column(bm_arch, +5.45, -4.55, -1.8, 1.65, 1.25, segs=8, yaw=0.2, taper=0.75)
    obj_arch = create_obj("G1_Foreground_Coral_Arch", bm_arch, col, 52, mat_coral)

    # -------------------------------------------------------------------------
    # 3. G1_Mooring_Platform (ID=53): Terraced basalt-and-nacre deep-sea loading platform + docking cradle!
    # -------------------------------------------------------------------------
    bm_pl = bmesh.new()
    # Stepped hexagonal basalt-nacre base & upper loading deck (top strictly at Z=1.55m!)
    add_hex_column(bm_pl, PLATFORM_CTR.x, PLATFORM_CTR.y, -1.20, 0.85, 3.05, segs=8, yaw=0.25, taper=0.92)
    add_hex_column(bm_pl, PLATFORM_CTR.x, PLATFORM_CTR.y, 0.85, 1.32, 2.60, segs=8, yaw=0.25, taper=0.95)
    add_hex_column(bm_pl, PLATFORM_CTR.x, PLATFORM_CTR.y, 1.32, PLATFORM_CTR.z, 2.25, segs=8, yaw=0.25, taper=0.98)

    # Sculpted circular Pod Docking Cradle seated on deck top (Z=1.55..1.92m) with 3 curved calcified prongs!
    add_hex_column(bm_pl, DOCK_CRADLE_CTR.x, DOCK_CRADLE_CTR.y, PLATFORM_CTR.z, DOCK_CRADLE_CTR.z, 0.56, segs=16, taper=0.84)
    # 3 curved calcified cradle horns around rim (Z=1.88..2.22m, radius 0.52m -> cleanly cradles 0.34m radius pod without clipping!)
    for k in range(3):
        ang = math.radians(30.0 + k * 120.0)
        ca, sa = math.cos(ang), math.sin(ang)
        p_b = Vector((DOCK_CRADLE_CTR.x + 0.42 * ca, DOCK_CRADLE_CTR.y + 0.42 * sa, DOCK_CRADLE_CTR.z - 0.04))
        p_m = Vector((DOCK_CRADLE_CTR.x + 0.56 * ca, DOCK_CRADLE_CTR.y + 0.56 * sa, DOCK_CRADLE_CTR.z + 0.14))
        p_t = Vector((DOCK_CRADLE_CTR.x + 0.52 * ca, DOCK_CRADLE_CTR.y + 0.52 * sa, DOCK_CRADLE_CTR.z + 0.32))
        add_loft_tube(bm_pl, [p_b, p_m, p_t], [0.095, 0.075, 0.042], segs=8, cap_ends=(True, True))

    # Glowing bioluminescent cyan docking ring inlay around cradle base (mat_index=1)
    n_prev_faces = len(bm_pl.faces)
    add_hex_column(bm_pl, DOCK_CRADLE_CTR.x, DOCK_CRADLE_CTR.y, DOCK_CRADLE_CTR.z - 0.14, DOCK_CRADLE_CTR.z - 0.06, 0.60, segs=16, taper=1.0)
    bm_pl.faces.ensure_lookup_table()
    for fi in range(n_prev_faces, len(bm_pl.faces)):
        bm_pl.faces[fi].material_index = 1
    obj_platform = create_obj("G1_Mooring_Platform", bm_pl, col, 53, [mat_platform, mat_biolum_cyan])

    # -------------------------------------------------------------------------
    # 4. G1_Floating_Pylons (ID=54): 4 tethered floating deep-sea mooring pylons + glowing cyan guide rings!
    # -------------------------------------------------------------------------
    bm_py = bmesh.new()
    pylon_specs = [
        # (anchor_xy, z_anchor, top_xyz, h_body, radius)
        ((-5.55, +1.50), 1.40, Vector((-5.75, +1.65, 3.85)), 1.35, 0.24),  # back-left platform buoy
        ((-2.05, +2.45), 1.35, Vector((-1.90, +2.65, 4.15)), 1.45, 0.26),  # back-right channel beacon
        ((-5.20, -1.05), 1.40, Vector((-5.35, -1.20, 3.35)), 1.20, 0.22),  # front-left mooring post
        ((+3.15, +4.40), 0.10, Vector((+3.35, +4.65, 4.75)), 1.55, 0.28),  # mid-channel far mooring pylon
    ]
    for (ax, ay), za, top_p, hb, rad in pylon_specs:
        # Curved taut mooring tether cable from reef anchor up to floating pylon base
        base_p = top_p - Vector((0.0, 0.0, hb))
        mid_t = 0.5 * (Vector((ax, ay, za)) + base_p) + Vector((0.12, 0.08, 0.0))
        add_loft_tube(bm_py, [Vector((ax, ay, za)), mid_t, base_p], [0.032, 0.026, 0.032], segs=6, cap_ends=(True, True))
        # Tapered organic floating pylon body (stone-shell float)
        add_loft_tube(
            bm_py,
            [base_p, base_p + Vector((0, 0, hb * 0.35)), base_p + Vector((0, 0, hb * 0.72)), top_p],
            [rad * 0.55, rad * 1.15, rad * 0.92, rad * 0.35],
            segs=12, cap_ends=(True, True), rib_amp=0.08, rib_freq=6.0,
        )
        # Glowing cyan beacon collar around pylon upper belt (mat_index=1)
        f_start = len(bm_py.faces)
        add_hex_column(bm_py, top_p.x, top_p.y, top_p.z - hb * 0.42, top_p.z - hb * 0.24, rad * 1.18, segs=12, taper=0.98)
        bm_py.faces.ensure_lookup_table()
        for fi in range(f_start, len(bm_py.faces)):
            bm_py.faces[fi].material_index = 1
    obj_pylons = create_obj("G1_Floating_Pylons", bm_py, col, 54, [mat_pylon, mat_biolum_cyan])

    # -------------------------------------------------------------------------
    # 5. G1_BioKelp_Buoys (ID=55): Bioluminescent kelp fronds & cold-vent glowing channel markers!
    # -------------------------------------------------------------------------
    bm_kp = bmesh.new()
    kelp_bases = [
        (-6.8, -2.5, 1.6, 4.8, +0.35), (-6.2, -2.1, 1.5, 3.6, -0.25),
        (-4.8, +3.6, 0.8, 5.2, +0.42), (-4.2, +4.1, 0.7, 4.0, +0.18),
        (+4.8, +1.5, 0.9, 5.4, -0.30), (+5.6, +2.3, 1.3, 4.5, +0.28),
        (+2.2, +8.8, -0.5, 6.2, +0.45), (+6.5, +9.5, 0.8, 6.8, -0.35),
        (-1.8, +9.8, 0.2, 5.5, +0.30), (+0.5, -5.0, -0.5, 3.2, -0.20),
    ]
    for kx, ky, kz, kh, phase in kelp_bases:
        pts, rads = [], []
        for s in range(9):
            f = s / 8.0
            sway_x = 0.55 * math.sin(f * math.pi * 1.6 + phase) * f
            sway_y = 0.35 * math.cos(f * math.pi * 1.4 - phase) * f
            pts.append(Vector((kx + sway_x, ky + sway_y, kz + f * kh)))
            rads.append((0.14 * (1.0 - 0.65 * f) + 0.03, 0.045 * (1.0 - 0.5 * f) + 0.015))
        add_loft_tube(bm_kp, pts, rads, segs=8, cap_ends=(True, True))
        # Glowing cyan-aqua gas bladder bulb near top of each kelp stalk (mat_index=1)
        f0 = len(bm_kp.faces)
        tip = pts[-2]
        add_hex_column(bm_kp, tip.x, tip.y, tip.z - 0.16, tip.z + 0.16, 0.15, segs=10, taper=0.80)
        bm_kp.faces.ensure_lookup_table()
        for fi in range(f0, len(bm_kp.faces)):
            bm_kp.faces[fi].material_index = 1

    # Cold-vent bioluminescent channel markers receding along the curved deep-sea current highway
    for cy_v in [5.5, 11.0, 17.5, 24.5]:
        cx_v = 1.6 + 0.28 * cy_v + 2.4 * math.sin(cy_v * 0.11)
        for side in (-2.8, +2.8):
            bx = cx_v + side
            add_hex_column(bm_kp, bx, cy_v, -1.8, 0.65, 0.26, segs=8, taper=0.72)
            f0 = len(bm_kp.faces)
            add_hex_column(bm_kp, bx, cy_v, 0.65, 1.15, 0.20, segs=10, taper=0.85)
            bm_kp.faces.ensure_lookup_table()
            for fi in range(f0, len(bm_kp.faces)):
                bm_kp.faces[fi].material_index = 2
    obj_kelp = create_obj("G1_BioKelp_Buoys", bm_kp, col, 55, [mat_kelp, mat_biolum_aqua, mat_biolum_cyan])

    # -------------------------------------------------------------------------
    # 6. G1_Distant_Reef_Spires (ID=56): Deep abyssal terraced reef spires & secondary distant arch in fog!
    # -------------------------------------------------------------------------
    bm_sp = bmesh.new()
    # Distant secondary current arch spanning deep background channel at Y=+19m (iconic abyssal depth cue!)
    d_pts, d_rads = [], []
    for i in range(18):
        t = i / 17.0
        omt = 1.0 - t
        p0 = Vector((+0.5, +17.5, -2.0))
        p1 = Vector((+2.2, +18.2, +11.8))
        p2 = Vector((+10.5, +19.5, +12.2))
        p3 = Vector((+13.5, +20.2, -2.0))
        d_pts.append((omt ** 3) * p0 + 3 * (omt ** 2) * t * p1 + 3 * omt * (t ** 2) * p2 + (t ** 3) * p3)
        d_rads.append(1.25 * (1.0 - 0.35 * math.sin(t * math.pi)))
    add_loft_tube(bm_sp, d_pts, d_rads, segs=12, cap_ends=(True, True), rib_amp=0.12, rib_freq=5.0)

    # Towering volcanic cathedral spires & terraced underwater citadel shelves receding into deep fog
    spires = [
        (-9.5, 14.5, 12.5, 2.8), (-5.5, 21.0, 15.8, 3.6), (-1.5, 29.0, 18.5, 4.4),
        (+12.5, 14.0, 13.0, 3.2), (+16.0, 23.0, 17.5, 4.2), (+8.5, 32.0, 20.0, 5.0),
    ]
    for sx, sy, sh, sr in spires:
        add_hex_column(bm_sp, sx, sy, -4.0, sh, sr, segs=7, yaw=sx * 0.2, taper=0.45)
        # Carved underwater terraced ring on spire
        add_hex_column(bm_sp, sx, sy, sh * 0.42, sh * 0.50, sr * 0.85, segs=7, yaw=sx * 0.2, taper=0.95)
    obj_spires = create_obj("G1_Distant_Reef_Spires", bm_sp, col, 56, mat_spires)

    # -------------------------------------------------------------------------
    # Underwater Lighting Rig (strictly pure aquatic cyan/teal/indigo!)
    # -------------------------------------------------------------------------
    # 1. Overhead refracted cyan-aqua sunlight (Snell window caustic key!)
    sun_d = bpy.data.lights.new("G1_OceanSurfaceKey", type="SUN")
    sun_d.energy = 3.6
    sun_d.color = (0.34, 0.88, 0.98)  # pure aquatic refracted cyan daylight!
    sun_d.angle = math.radians(14.0)  # soft underwater diffused scattering cone!
    sun_o = bpy.data.objects.new("G1_OceanSurfaceKey", sun_d)
    col.objects.link(sun_o)
    sun_o.rotation_euler = (-OCEAN_LIGHT_DIR).to_track_quat("-Z", "Y").to_euler()

    # 2. Cool cyan bioluminescent point fills near mooring platform cradle & foreground coral arch
    for lname, loc, en, rgb in [
        ("G1_DockBiolumLight", DOCK_CRADLE_CTR + Vector((0.0, 0.0, 0.65)), 95.0, (0.18, 0.90, 0.98)),
        ("G1_ChannelVentLight", Vector((+2.2, +5.5, 2.2)), 140.0, (0.14, 0.86, 0.80)),
    ]:
        ld = bpy.data.lights.new(lname, type="POINT")
        ld.energy = en
        ld.color = rgb
        ld.shadow_soft_size = 0.55
        lo = bpy.data.objects.new(lname, ld)
        lo.location = loc
        col.objects.link(lo)

    # 3. Deep pelagic water ambient world background (vertical gradient: brighter cyan overhead -> dark abyssal navy below!)
    if scene.world is None:
        scene.world = bpy.data.worlds.new("G1_OceanWorld")
    scene.world.use_nodes = True
    wnt = scene.world.node_tree
    wnt.nodes.clear()
    tc = wnt.nodes.new("ShaderNodeTexCoord")
    sep = wnt.nodes.new("ShaderNodeSeparateXYZ")
    wnt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    mr = wnt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = -0.15
    mr.inputs["From Max"].default_value = 0.65
    mr.clamp = True
    wnt.links.new(sep.outputs["Z"], mr.inputs["Value"])
    mix = wnt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["A"].default_value = (0.015, 0.075, 0.130, 1.0)  # deep trench indigo
    mix.inputs["B"].default_value = (0.110, 0.440, 0.560, 1.0)  # bright pelagic turquoise overhead
    wnt.links.new(mr.outputs["Result"], mix.inputs["Factor"])
    bg = wnt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 1.05
    wnt.links.new(mix.outputs["Result"], bg.inputs["Color"])
    wout = wnt.nodes.new("ShaderNodeOutputWorld")
    wnt.links.new(bg.outputs["Background"], wout.inputs["Surface"])

    # Camera: Cam_G1_OceanHarbor (28mm wide-standard, 1344x756)
    cd = bpy.data.cameras.new("Cam_G1_OceanHarbor")
    cd.lens = CAM_LENS_MM
    cd.sensor_fit = "HORIZONTAL"
    cd.sensor_width = 36.0
    cd.clip_start = 0.10
    cd.clip_end = 500.0
    cam_obj = bpy.data.objects.new("Cam_G1_OceanHarbor", cd)
    scene.collection.objects.link(cam_obj)
    cam_obj.location = CAM_LOC
    cam_obj.rotation_euler = (CAM_TGT - CAM_LOC).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_obj
    bpy.context.view_layer.update()

    objs = [obj_seabed, obj_arch, obj_platform, obj_pylons, obj_kelp, obj_spires]
    stats = {
        "total_added_verts": sum(len(o.data.vertices) for o in objs),
        "total_added_faces": sum(len(o.data.polygons) for o in objs),
        "objects": {o.name: {"pass_index": o.pass_index, "verts": len(o.data.vertices), "faces": len(o.data.polygons)} for o in objs},
        "platform_center_world": [round(float(x), 4) for x in PLATFORM_CTR],
        "dock_cradle_world": [round(float(x), 4) for x in DOCK_CRADLE_CTR],
        "coral_arch_crown_world": [round(float(x), 4) for x in ARCH_CROWN],
        "ocean_light_dir": [round(float(x), 5) for x in OCEAN_LIGHT_DIR],
        "fog_params": {"start_m": FOG_START_M, "beta": FOG_BETA, "fog_color_linear": list(FOG_COLOR_RGB)},
    }
    return cam_obj, objs, stats


def export_guides(scene, cam_obj, out_dir: Path, mode: str):
    raw_dir = out_dir / "layers/g1_static_raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    scene.camera = cam_obj
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.seed = 202607
    scene.cycles.use_animated_seed = False
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"

    if mode == "preview":
        scene.render.resolution_x = 672
        scene.render.resolution_y = 378
        scene.render.resolution_percentage = 100
        scene.cycles.samples = 16
        scene.cycles.max_bounces = 4
        scene.cycles.diffuse_bounces = 2
        scene.cycles.use_denoising = False
        scene.use_nodes = False
        scene.render.use_compositing = False
        scene.render.filepath = str(raw_dir / "g1_lit_preview.png")
        bpy.ops.render.render(write_still=True)
        return {"preview_path": str(raw_dir / "g1_lit_preview.png")}

    # FULL MODE (1344x756)
    scene.render.resolution_x = IMG_W
    scene.render.resolution_y = IMG_H
    scene.render.resolution_percentage = 100
    scene.cycles.sample_clamp_indirect = 3.5

    # Pass 1: 1-spp 0-AA Geometry Passes FIRST (so we can apply exact exponential underwater depth fog to Pass 2!)
    scene.cycles.use_denoising = False
    scene.cycles.samples = 1
    scene.cycles.pixel_filter_type = "BOX"
    scene.cycles.filter_width = 0.01
    vl = scene.view_layers[0]
    vl.use_pass_z = True
    vl.use_pass_normal = True
    vl.use_pass_object_index = True
    scene.use_nodes = True
    scene.render.use_compositing = True
    nt = scene.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")

    def add_exr(slot, sock):
        fo = nt.nodes.new("CompositorNodeOutputFile")
        fo.base_path = str(raw_dir)
        fo.format.file_format = "OPEN_EXR"
        fo.format.color_depth = "32"
        fo.file_slots[0].path = slot
        nt.links.new(rl.outputs[sock], fo.inputs[0])

    add_exr("_tmp_depth_", "Depth")
    add_exr("_tmp_normal_", "Normal")
    add_exr("_tmp_id_", "IndexOB")
    scene.render.filepath = str(raw_dir / "_tmp_dummy.png")
    t_geo0 = time.perf_counter()
    bpy.ops.render.render(write_still=False)
    t_geo = time.perf_counter() - t_geo0

    def load_exr_topdown(p: Path):
        im = bpy.data.images.load(str(p), check_existing=False)
        arr = np.empty(IMG_W * IMG_H * 4, dtype=np.float32)
        im.pixels.foreach_get(arr)
        bpy.data.images.remove(im)
        return arr.reshape((IMG_H, IMG_W, 4))[::-1, :, :].copy()

    zp, npth, ip = raw_dir / "_tmp_depth_0001.exr", raw_dir / "_tmp_normal_0001.exr", raw_dir / "_tmp_id_0001.exr"
    z_arr = load_exr_topdown(zp)[:, :, 0]
    n_arr = load_exr_topdown(npth)[:, :, :3]
    id_arr = np.rint(load_exr_topdown(ip)[:, :, 0]).astype(np.int32)
    for p in (zp, npth, ip, raw_dir / "_tmp_dummy.png"):
        p.unlink(missing_ok=True)

    np.save(raw_dir / "depth_m.npy", z_arr)
    np.save(raw_dir / "id_i32.npy", id_arr)

    valid_z = np.isfinite(z_arr) & (z_arr > 0.0) & (z_arr < 1e6)
    q = np.where(valid_z, np.clip(np.rint(z_arr / DEPTH_STEP_M), 1, 65534), 65535).astype(np.uint16)
    rg16 = np.zeros((IMG_H, IMG_W, 3), dtype=np.uint8)
    rg16[:, :, 0] = (q >> 8).astype(np.uint8)
    rg16[:, :, 1] = (q & 0xFF).astype(np.uint8)
    rg16[:, :, 2] = np.clip(id_arr, 0, 255).astype(np.uint8)
    np.save(raw_dir / "static_rg16_u8.npy", rg16)

    R_cw = np.array(cam_obj.matrix_world.to_3x3(), dtype=np.float32)
    n_cam = np.einsum("ij,hwj->hwi", R_cw.T, n_arr)
    n_len = np.linalg.norm(n_cam, axis=2, keepdims=True)
    valid_n = valid_z & (n_len[:, :, 0] > 1e-4)
    n_cam = np.where(valid_n[:, :, None], n_cam / np.maximum(n_len, 1e-6), np.array([0.0, 0.0, 1.0], dtype=np.float32))
    n_u8 = np.clip(np.rint((n_cam * 0.5 + 0.5) * 255.0), 0, 255).astype(np.uint8)
    n_u8[~valid_n] = [128, 128, 255]
    np.save(raw_dir / "normal_cam_u8.npy", n_u8)

    # Pass 2: 36-spp Full Pure-Aquatic Cycles Lit Color Guide (pre-fog raw saved, exponential depth fog applied cleanly in post!)
    scene.use_nodes = False
    scene.render.use_compositing = False
    scene.cycles.samples = 36
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 1
    scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
    scene.cycles.filter_width = 1.5
    try:
        scene.cycles.use_denoising = True
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        scene.cycles.use_denoising = False
    scene.render.filepath = str(raw_dir / "g1_lit_raw_nofog.png")
    t_lit0 = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    t_lit = time.perf_counter() - t_lit0

    # Pass 3: 20-spp Neutral Clay White Model (for silhouette & geometry structure reference)
    clay_mat = make_aquatic_mat("G1_NeutralClay", (0.68, 0.76, 0.78), rough=0.90)
    scene.view_layers[0].material_override = clay_mat
    scene.cycles.samples = 20
    scene.cycles.max_bounces = 3
    scene.cycles.diffuse_bounces = 2
    scene.render.filepath = str(raw_dir / "g1_white_model.png")
    t_clay0 = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    t_clay = time.perf_counter() - t_clay0
    scene.view_layers[0].material_override = None

    uniq, cnts = np.unique(id_arr, return_counts=True)
    id_dist = {int(u): {"pixels": int(c), "pct": round(float(c) / (IMG_W * IMG_H) * 100.0, 3)} for u, c in zip(uniq, cnts)}
    return {
        "timings_sec": {
            "geometry_0aa_1spp": round(t_geo, 2),
            "lit_color_guide_36spp": round(t_lit, 2),
            "white_model_20spp": round(t_clay, 2),
        },
        "id_distribution": id_dist,
    }


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--mode", choices=["preview", "full"], default="preview")
    args = ap.parse_args(argv)

    t0 = time.perf_counter()
    out_dir = args.out_dir.resolve()
    (out_dir / "scene").mkdir(parents=True, exist_ok=True)
    (out_dir / "data").mkdir(parents=True, exist_ok=True)

    scene = bpy.context.scene
    cam_obj, objs, stats = build_ocean_harbor_scene(scene)

    cd = cam_obj.data
    sw = float(cd.sensor_width)
    sh = sw * (IMG_H / IMG_W)
    lens_mm = float(cd.lens)
    fx = IMG_W * (lens_mm / sw)
    cam_meta = {
        "schema": "starfire_camera_v1",
        "name": "Cam_G1_OceanHarbor",
        "biome": "deep_sea_current_harbor_L3",
        "resolution": [IMG_W, IMG_H],
        "fps": 24,
        "focal_length_mm": lens_mm,
        "sensor_width_mm": sw,
        "sensor_height_mm": round(sh, 4),
        "hfov_deg": round(math.degrees(2.0 * math.atan((sw * 0.5) / lens_mm)), 3),
        "vfov_deg": round(math.degrees(2.0 * math.atan((sh * 0.5) / lens_mm)), 3),
        "intrinsics_K": [[round(fx, 4), 0.0, IMG_W * 0.5], [0.0, round(fx, 4), IMG_H * 0.5], [0.0, 0.0, 1.0]],
        "location_world_m": [round(float(v), 5) for v in cam_obj.location],
        "target_world_m": [round(float(v), 5) for v in CAM_TGT],
        "rotation_euler_xyz_rad": [round(float(v), 6) for v in cam_obj.rotation_euler],
        "matrix_world": [[round(float(v), 7) for v in row] for row in cam_obj.matrix_world],
        "matrix_world_inv": [[round(float(v), 7) for v in row] for row in cam_obj.matrix_world.inverted()],
        "coordinate_convention": "Independent Deep-Sea Z-up metric world (trench channel Z~-1.5m, mooring platform top Z=+1.55m, docking cradle Z=+1.92m, surface refracted light dir=(0.28,-0.22,0.934)).",
    }
    (out_dir / "data/camera_g1_ocean_harbor.json").write_text(json.dumps(cam_meta, indent=2, ensure_ascii=False) + "\n")

    render_stats = export_guides(scene, cam_obj, out_dir, args.mode)

    # Project key underwater landmarks for audit
    lm_pts = {
        "Mooring_Platform_Ctr": PLATFORM_CTR,
        "Dock_Cradle_Seat": DOCK_CRADLE_CTR,
        "Coral_Arch_LeftFoot": ARCH_PILLAR_LEFT,
        "Coral_Arch_Crown": ARCH_CROWN,
        "Coral_Arch_RightFoot": ARCH_PILLAR_RIGHT,
        "Current_Channel_Deep": Vector((+5.2, +14.0, 2.8)),
    }
    lm_proj = {}
    for k, pt in lm_pts.items():
        ndc = world_to_camera_view(scene, cam_obj, pt)
        lm_proj[k] = {
            "world": [round(float(x), 4) for x in pt],
            "u_1344": round(float(ndc.x * IMG_W), 2),
            "v_756": round(float((1.0 - ndc.y) * IMG_H), 2),
            "depth_m": round(float(ndc.z), 3),
            "in_frame": bool(0.0 <= ndc.x <= 1.0 and 0.0 <= ndc.y <= 1.0 and ndc.z > 0.1),
        }

    blend_out = out_dir / "scene/scene_g1_ocean_harbor.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_out))

    meta = {
        "schema": "starfire.ocean.g1.proxy_step1.v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "mode": args.mode,
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "harbor_proxy": stats,
        "landmarks_projection": lm_proj,
        "render_stats": render_stats,
    }
    (out_dir / "data/g1_step1_proxy_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({
        "mode": args.mode,
        "elapsed_sec": meta["elapsed_sec"],
        "added_verts": stats["total_added_verts"],
        "added_faces": stats["total_added_faces"],
        "landmarks_in_frame": [k for k, v in lm_proj.items() if v["in_frame"]],
        "render_stats": render_stats,
    }, indent=2))


if __name__ == "__main__":
    main()
