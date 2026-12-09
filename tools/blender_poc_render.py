#!/usr/bin/env python3
"""
Starfire PoC: Cloud Blender 4.0 Cycles 2.5D G-Buffer Pre-Rendering Pipeline
===========================================================================
Builds a richly detailed classical Mediterranean river-valley city-state diorama
in a single unified 3D scene and renders pixel-aligned 2.5D G-Buffer channels
under a strict 2:1 orthographic isometric camera (elevation 30 deg, yaw 45 deg).

Usage:
  blender -b --python tools/blender_poc_render.py -- --cpu --res 960x540 --samples 28
  blender -b --python tools/blender_poc_render.py -- --cpu --res 1920x1080 --samples 48
  blender -b --python tools/blender_poc_render.py -- --gpu --res 3840x2160 --samples 128

Outputs (all strictly 1:1 pixel aligned in poc_gbuffer/):
  - beauty.webp       : Full Cycles ray-traced sunlit reference (sRGB)
  - albedo.webp       : Pure PBR base color (no hard sun/shadow, sRGB)
  - ao.webp           : Cycles ray-traced ambient occlusion (linear grayscale)
  - normal.webp       : Exact world-space normal encoded to RGB [0,1] (lossless linear)
                        Coordinate convention (Blender Z-up right-handed):
                          R = Nx * 0.5 + 0.5  (+X = SE / Down-Right)
                          G = Ny * 0.5 + 0.5  (+Y = NE / Up-Right)
                          B = Nz * 0.5 + 0.5  (+Z = World UP)
  - depth.png         : High-precision 16-bit linear camera depth encoded in RG channels
                        (R = high byte, G = low byte, B = normalized world Z height)
                        Unpack in GLSL (NEAREST filter):
                          dNorm = (tex.r * 65280.0 + tex.g * 255.0) / 65535.0
                          camDist = mix(depthNear, depthFar, dNorm)
  - material_aux.webp : Lossless linear aux channels:
                          R = PBR Roughness [0..1]
                          G = PBR Metallic  [0..1]
                          B = Specular/Cavity micro-occlusion hint [0..1]
  - emissive.webp     : Self-illumination mask for windows, lanterns, braziers, forge (sRGB)
  - water_mask.webp   : Lossless linear water channels:
                          R = Visible water coverage (0 on bridge/land, 1 on visible river)
                          G = Normalized vertical water depth [0..1]
                          B = Shoreline wetness & pier/bank foam factor [0..1]
  - wild_albedo.webp  : (optional bonus) Same camera with city hidden for 0-seam growth morph
  - wild_normal.webp  : (optional bonus) Wilderness normals for seamless morph lighting
  - wild_ao.webp      : (optional bonus) Wilderness AO for seamless morph shading
  - scene_meta.json   : Exact camera projection basis, depth bounds, river ship spline,
                        street citizen paths, and 3D city point lights.
"""

import argparse
import glob
import json
import math
import os
import random
import shutil
import sys
import tempfile
import time

import bpy
import bmesh
from mathutils import Euler, Matrix, Vector
import numpy as np
from PIL import Image


# =============================================================================
# 1. CLI ARGUMENTS
# =============================================================================
def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []

    p = argparse.ArgumentParser(description="Starfire Blender 4.0 Cycles 2.5D G-Buffer PoC")
    dev = p.add_mutually_exclusive_group()
    dev.add_argument("--cpu", action="store_true", help="Force Cycles CPU rendering")
    dev.add_argument("--gpu", action="store_true", help="Enable Cycles GPU (OptiX/CUDA) rendering")
    p.add_argument("--res", default="960x540", help="Resolution WxH (e.g. 960x540 or 1920x1080)")
    p.add_argument("--samples", type=int, default=28, help="Cycles samples for beauty/AO pass")
    p.add_argument("--out", default="poc_gbuffer", help="Output directory relative to repo root")
    p.add_argument("--stage", default="all", choices=["all", "gbuffer", "beauty", "wild"],
                   help="Render stage: all (default), gbuffer (Pass 1+3), beauty (Pass 2), wild (Pass 4)")
    p.add_argument("--work-dir", default="", help="Optional cache dir to share G-Buffer guides across stages")
    p.add_argument("--skip-wild", action="store_true", help="Skip wilderness morph pass")
    p.add_argument("--save-blend", action="store_true", help="Save .blend file for inspection")
    return p.parse_args(argv)


# =============================================================================
# 2. DETERMINISTIC COORDINATE SYSTEM & TERRAIN FIELD
# =============================================================================
# Camera has Euler XYZ = (60 deg, 0, 45 deg):
#   camRight   = (+0.70710678, +0.70710678,  0.0)        -> Screen +X (Right)
#   camUp      = (-0.35355339, +0.35355339, +0.86602540) -> Screen +Y (Up)
#   camBack    = (+0.61237244, -0.61237244, +0.50000000) -> Toward Camera
#   camForward = (-0.61237244, +0.61237244, -0.50000000) -> View Ray Direction
#
# Screen-aligned ground basis (S = screen-right on z=0, T = screen-up on z=0):
#   x = (S - T) * INV_SQRT2
#   y = (S + T) * INV_SQRT2
SQRT2 = math.sqrt(2.0)
INV_SQRT2 = 1.0 / SQRT2
ORTHO_SCALE = 73.5
CAM_DIST = 95.0
WATER_Z = 0.0
BRIDGE_T = -5.0


def st_to_xy(s, t):
    return ((s - t) * INV_SQRT2, (s + t) * INV_SQRT2)


def xy_to_st(x, y):
    return ((x + y) * INV_SQRT2, (y - x) * INV_SQRT2)


def st_angle_to_world_yaw(theta_st):
    """Convert angle in (S, T) plane (0 = +S) to Blender world Z yaw."""
    return theta_st + math.pi * 0.25


def smoothstep(e0, e1, x):
    if e1 == e0:
        return 0.0 if x < e0 else 1.0
    u = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return u * u * (3.0 - 2.0 * u)


def hash2(ix, iy):
    n = math.sin(ix * 127.1 + iy * 311.7) * 43758.5453123
    return n - math.floor(n)


def vnoise(x, y):
    ix = math.floor(x)
    iy = math.floor(y)
    fx = x - ix
    fy = y - iy
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    a = hash2(ix, iy)
    b = hash2(ix + 1, iy)
    c = hash2(ix, iy + 1)
    d = hash2(ix + 1, iy + 1)
    return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy


def fbm(x, y, octaves=4):
    val = 0.0
    amp = 0.5
    freq = 1.0
    for _ in range(octaves):
        val += amp * (vnoise(x * freq, y * freq) * 2.0 - 1.0)
        freq *= 2.07
        amp *= 0.48
    return val


def river_center_s(t):
    """Smooth natural S-curve river centerline in screen-aligned (S, T) coordinates."""
    return 7.5 + 3.6 * math.sin(t * 0.056 + 0.32) + 0.14 * t


def river_tangent_st(t):
    ds = 3.6 * 0.056 * math.cos(t * 0.056 + 0.32) + 0.14
    dt = 1.0
    ln = math.hypot(ds, dt)
    return (ds / ln, dt / ln)


def river_half_width(t):
    # Slightly narrower under bridge (~6.4m half-width = 12.8m wide), wider downstream & upstream
    bridge_pinch = math.exp(-((t - BRIDGE_T) / 9.0) ** 2)
    return 6.9 - 0.55 * bridge_pinch + 0.7 * math.sin(t * 0.09 + 1.0)


def river_dist_signed(s, t):
    """Approximate signed distance to river edge (<0 inside river, >0 on land)."""
    sc = river_center_s(t)
    # Correct horizontal distance by cosine of river tangent tilt
    tx, ty = river_tangent_st(t)
    perp_dist = abs(s - sc) * ty
    return perp_dist - river_half_width(t)


def acropolis_mask(s, t):
    """Flat-topped irregular limestone acropolis plateau in upper-left/center."""
    # Center around S=-10.2, T=+15.0
    ds = (s - (-10.2)) / 10.6
    dt = (t - 15.0) / 8.2
    ang = math.atan2(dt, ds)
    # Organic faceted rocky perimeter
    r_warp = 1.0 + 0.09 * math.cos(ang * 3.0 + 0.6) + 0.06 * math.sin(ang * 5.0 - 0.3)
    r = math.hypot(ds, dt) / r_warp
    return 1.0 - smoothstep(0.78, 1.12, r)


def terrain_height_st(s, t, include_micro=True):
    """
    Master deterministic 3D terrain elevation Z(S, T) in meters.
    Water surface sits at Z = 0.0.
    """
    # 1. Macro rolling valley rising gently away from the river
    r_dist = river_dist_signed(s, t)
    sc = river_center_s(t)
    side = -1.0 if s < sc else 1.0  # -1 west (city side), +1 east (terraces/windmill)

    if r_dist < 0.0:
        # Carved riverbed down to -2.3m in mid-channel with natural shoals
        norm_in = min(1.0, -r_dist / max(1.0, river_half_width(t)))
        bed_z = -2.25 * (norm_in ** 0.72)
        if include_micro:
            bed_z += 0.16 * fbm(s * 0.28 + 3.1, t * 0.28 - 1.7, 3)
        return bed_z

    # Gentle rise from shoreline up to town level (~1.7m) and outer hillsides
    bank_rise = 1.72 * smoothstep(0.0, 4.2, r_dist)
    # West bank gentle terrace up toward northwest & old town
    if side < 0.0:
        west_slope = 0.045 * max(0.0, -s - 6.0) + 0.032 * max(0.0, t + 8.0)
        # Flatten the central town & agora zone smoothly around Z = 1.7..2.2
        agora_flat = 1.0 - smoothstep(6.0, 14.5, math.hypot(s - (-10.0), t - (-2.5)))
        base_z = bank_rise + west_slope * (1.0 - 0.65 * agora_flat)
        # Slight western fortress ridge
        ridge = 1.8 * smoothstep(19.0, 29.0, -s) * smoothstep(-10.0, 12.0, t)
        base_z += ridge
    else:
        # East bank: agricultural terraces rising to windmill hill & rocky crags
        east_dist = max(0.0, r_dist - 1.5)
        raw_east = 0.22 * east_dist + 0.04 * max(0.0, t + 5.0)
        # Step into picturesque Mediterranean agricultural terraces in middle east zone
        terrace_zone = (
            smoothstep(2.0, 6.0, r_dist)
            * (1.0 - smoothstep(17.0, 25.0, r_dist))
            * smoothstep(-24.0, -14.0, t)
            * (1.0 - smoothstep(14.0, 22.0, t))
        )
        step_h = 1.15
        terraced = (math.floor(raw_east / step_h) + smoothstep(0.68, 0.98, (raw_east % step_h) / step_h)) * step_h
        base_z = bank_rise + raw_east * (1.0 - 0.72 * terrace_zone) + terraced * (0.72 * terrace_zone)
        # Dramatic upper-right limestone crags
        crag_m = smoothstep(16.0, 26.0, s) * smoothstep(13.0, 24.0, t)
        base_z += 3.8 * crag_m

    # 2. Acropolis stratified limestone plateau (Z = 5.65m flat top, steep terraced cliff walls)
    acro = acropolis_mask(s, t)
    if acro > 0.001:
        # Stratified horizontal limestone rock benches on the cliff face
        cliff_strata = 0.28 * math.sin(acro * math.pi * 6.0) * (1.0 - acro) * acro * 4.0
        acro_z = 5.65
        base_z = base_z * (1.0 - acro) + acro_z * acro + cliff_strata
        # Vertical rock fracture cragginess strictly on the steep cliff rim (0.05 < acro < 0.90)
        rim = smoothstep(0.02, 0.25, acro) * (1.0 - smoothstep(0.75, 0.96, acro))
        if include_micro and rim > 0.01:
            base_z += rim * 0.65 * fbm(s * 0.55 + 7.2, t * 0.55 - 4.1, 3)

    # 3. Flatten Windmill Hilltop (S=+23.5, T=+11.5) to clean plateau Z=4.65m
    wm_d = math.hypot(s - 23.5, t - 11.5)
    wm_m = 1.0 - smoothstep(3.5, 7.2, wm_d)
    if wm_m > 0.001:
        base_z = base_z * (1.0 - wm_m) + 4.65 * wm_m

    # 4. Flatten East Villa terrace (S=+20.5, T=-4.5) to clean Z=2.95m
    ev_d = math.hypot((s - 20.5) / 5.2, (t - (-4.5)) / 4.2)
    ev_m = 1.0 - smoothstep(0.75, 1.35, ev_d)
    if ev_m > 0.001:
        base_z = base_z * (1.0 - ev_m) + 2.95 * ev_m

    # 5. Flatten Quay embankment zone along west riverbank south of bridge
    quay_m = (
        smoothstep(-7.0, -3.5, s)
        * (1.0 - smoothstep(1.5, 3.0, s))
        * smoothstep(-17.5, -14.5, t)
        * (1.0 - smoothstep(-8.5, -6.5, t))
    )
    if quay_m > 0.001 and r_dist > 0.2:
        base_z = base_z * (1.0 - quay_m * 0.85) + 1.55 * (quay_m * 0.85)

    # 6. Natural multi-scale geological roughness (suppressed on flat plazas/plateaus)
    if include_micro:
        flat_suppress = max(
            1.0 - smoothstep(5.5, 11.0, math.hypot(s - (-10.0), t - (-2.0))),
            smoothstep(0.85, 0.98, acro),
            wm_m,
            ev_m,
        )
        n_amp = (1.0 - 0.88 * flat_suppress) * smoothstep(0.0, 2.5, r_dist)
        base_z += n_amp * (0.42 * fbm(s * 0.14, t * 0.14, 3) + 0.16 * fbm(s * 0.48 + 11.3, t * 0.48 + 5.7, 3))

    return base_z


def terrain_height_xy(x, y, include_micro=True):
    s, t = xy_to_st(x, y)
    return terrain_height_st(s, t, include_micro=include_micro)


# =============================================================================
# 3. SCENE & COLLECTION UTILITIES
# =============================================================================
def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    return scene


def get_or_create_collection(name, parent=None):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    col = bpy.data.collections.new(name)
    if parent is None:
        bpy.context.scene.collection.children.link(col)
    else:
        parent.children.link(col)
    return col


def link_obj(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)
    return obj


def set_smooth_with_angle(mesh, smooth=True):
    mesh.polygons.foreach_set("use_smooth", [smooth] * len(mesh.polygons))
    mesh.update()


def add_bevel(obj, width=0.04, segments=2):
    mod = obj.modifiers.new("Bevel", "BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(32.0)
    mod.harden_normals = False
    return mod


def create_mesh_obj(name, bm, col, mat=None, location=(0, 0, 0), rotation=(0, 0, 0), smooth=False):
    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    if smooth:
        set_smooth_with_angle(mesh, True)
    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    obj.rotation_euler = rotation
    if mat is not None:
        if isinstance(mat, (list, tuple)):
            for m in mat:
                obj.data.materials.append(m)
        else:
            obj.data.materials.append(mat)
    link_obj(obj, col)
    return obj


# =============================================================================
# 4. PROCEDURAL PBR MATERIAL LIBRARY WITH UNIFIED G-BUFFER AOVs
# =============================================================================
def _mix_color(nt, fac, col_a, col_b, blend_type="MIX"):
    m = nt.nodes.new("ShaderNodeMix")
    m.data_type = "RGBA"
    m.blend_type = blend_type
    m.clamp_factor = True
    if isinstance(fac, (int, float)):
        m.inputs[0].default_value = float(fac)
    else:
        nt.links.new(fac, m.inputs[0])
    if isinstance(col_a, (tuple, list)):
        m.inputs[6].default_value = (*col_a[:3], 1.0)
    else:
        nt.links.new(col_a, m.inputs[6])
    if isinstance(col_b, (tuple, list)):
        m.inputs[7].default_value = (*col_b[:3], 1.0)
    else:
        nt.links.new(col_b, m.inputs[7])
    return m.outputs[2]


def _mix_float(nt, fac, a, b):
    m = nt.nodes.new("ShaderNodeMix")
    m.data_type = "FLOAT"
    m.clamp_factor = True
    if isinstance(fac, (int, float)):
        m.inputs[0].default_value = float(fac)
    else:
        nt.links.new(fac, m.inputs[0])
    if isinstance(a, (int, float)):
        m.inputs[2].default_value = float(a)
    else:
        nt.links.new(a, m.inputs[2])
    if isinstance(b, (int, float)):
        m.inputs[3].default_value = float(b)
    else:
        nt.links.new(b, m.inputs[3])
    return m.outputs[0]


def _ramp(nt, inp_sock, stops):
    cr = nt.nodes.new("ShaderNodeValToRGB")
    elems = cr.color_ramp.elements
    while len(elems) > 2:
        elems.remove(elems[-1])
    for i, (pos, col) in enumerate(stops):
        if i < 2:
            e = elems[i]
            e.position = pos
        else:
            e = elems.new(pos)
        if isinstance(col, (int, float)):
            e.color = (col, col, col, 1.0)
        else:
            e.color = (*col[:3], 1.0)
    nt.links.new(inp_sock, cr.inputs["Fac"])
    return cr.outputs["Color"]


def _wire_gbuffer_aovs(nt, base_col_sock, rough_sock, metal_sock, cavity_sock=None,
                       emissive_col=(0.0, 0.0, 0.0), emissive_strength=0.0):
    """Connect uniform G-Buffer Shader AOVs for exact 1:1 WebGL2 Deferred PBR extraction."""
    aov_alb = nt.nodes.new("ShaderNodeOutputAOV")
    if hasattr(aov_alb, "aov_name"):
        aov_alb.aov_name = "AOV_Albedo"
    else:
        aov_alb.name = "AOV_Albedo"
    if isinstance(base_col_sock, (tuple, list)):
        aov_alb.inputs["Color"].default_value = (*base_col_sock[:3], 1.0)
    else:
        nt.links.new(base_col_sock, aov_alb.inputs["Color"])

    comb = nt.nodes.new("ShaderNodeCombineColor")
    if isinstance(rough_sock, (int, float)):
        comb.inputs["Red"].default_value = float(rough_sock)
    else:
        nt.links.new(rough_sock, comb.inputs["Red"])
    if isinstance(metal_sock, (int, float)):
        comb.inputs["Green"].default_value = float(metal_sock)
    else:
        nt.links.new(metal_sock, comb.inputs["Green"])
    if cavity_sock is None:
        comb.inputs["Blue"].default_value = 1.0
    elif isinstance(cavity_sock, (int, float)):
        comb.inputs["Blue"].default_value = float(cavity_sock)
    else:
        nt.links.new(cavity_sock, comb.inputs["Blue"])

    aov_aux = nt.nodes.new("ShaderNodeOutputAOV")
    if hasattr(aov_aux, "aov_name"):
        aov_aux.aov_name = "AOV_Aux"
    else:
        aov_aux.name = "AOV_Aux"
    nt.links.new(comb.outputs["Color"], aov_aux.inputs["Color"])

    aov_emi = nt.nodes.new("ShaderNodeOutputAOV")
    if hasattr(aov_emi, "aov_name"):
        aov_emi.aov_name = "AOV_Emissive"
    else:
        aov_emi.name = "AOV_Emissive"
    if isinstance(emissive_col, (tuple, list)):
        s = float(emissive_strength)
        aov_emi.inputs["Color"].default_value = (
            min(1.0, emissive_col[0] * s),
            min(1.0, emissive_col[1] * s),
            min(1.0, emissive_col[2] * s),
            1.0,
        )
    else:
        nt.links.new(emissive_col, aov_emi.inputs["Color"])


def build_materials():
    """Create rich multi-scale procedural PBR materials with zero plastic smoothness."""
    mats = {}

    # -------------------------------------------------------------------------
    # 1. TERRAIN: Mediterranean Olive Grass + Ochre Meadow + Stratified Limestone Cliff
    #             + Wet Pebble Riverbank + Submerged Gravel Riverbed + Terraced Farmland
    # -------------------------------------------------------------------------
    mat = bpy.data.materials.new("Mat_Terrain")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    sep_pos = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Position"], sep_pos.inputs["Vector"])
    sep_nrm = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Normal"], sep_nrm.inputs["Vector"])

    # Vertex color attribute "TerrainMask": R=cobble_road/plaza, G=farmland_terrace, B=acropolis_paving
    attr_mask = nt.nodes.new("ShaderNodeAttribute")
    attr_mask.attribute_name = "TerrainMask"
    sep_mask = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(attr_mask.outputs["Color"], sep_mask.inputs["Color"])

    # Multi-scale noises in world space (tuned Detail=5..6 for crisp 1920x1080 texture + 2x faster CPU shading)
    n_macro = nt.nodes.new("ShaderNodeTexNoise")
    n_macro.inputs["Scale"].default_value = 0.09
    n_macro.inputs["Detail"].default_value = 5.0
    n_macro.inputs["Roughness"].default_value = 0.62
    nt.links.new(geom.outputs["Position"], n_macro.inputs["Vector"])

    n_meso = nt.nodes.new("ShaderNodeTexNoise")
    n_meso.inputs["Scale"].default_value = 0.72
    n_meso.inputs["Detail"].default_value = 6.0
    n_meso.inputs["Roughness"].default_value = 0.68
    nt.links.new(geom.outputs["Position"], n_meso.inputs["Vector"])

    n_micro = nt.nodes.new("ShaderNodeTexNoise")
    n_micro.inputs["Scale"].default_value = 7.5
    n_micro.inputs["Detail"].default_value = 5.0
    n_micro.inputs["Roughness"].default_value = 0.72
    nt.links.new(geom.outputs["Position"], n_micro.inputs["Vector"])

    # Stratified rock coordinates (stretch Z for crisp horizontal limestone bedding planes)
    map_strata = nt.nodes.new("ShaderNodeMapping")
    map_strata.inputs["Scale"].default_value = (0.35, 0.35, 2.8)
    nt.links.new(geom.outputs["Position"], map_strata.inputs["Vector"])
    n_strata = nt.nodes.new("ShaderNodeTexNoise")
    n_strata.inputs["Scale"].default_value = 1.4
    n_strata.inputs["Detail"].default_value = 6.0
    n_strata.inputs["Roughness"].default_value = 0.74
    n_strata.inputs["Distortion"].default_value = 0.65
    nt.links.new(map_strata.outputs["Vector"], n_strata.inputs["Vector"])

    vor_rock = nt.nodes.new("ShaderNodeTexVoronoi")
    vor_rock.feature = "DISTANCE_TO_EDGE"
    vor_rock.inputs["Scale"].default_value = 0.95
    nt.links.new(map_strata.outputs["Vector"], vor_rock.inputs["Vector"])

    # River pebble Voronoi for bed & shoreline
    vor_pebble = nt.nodes.new("ShaderNodeTexVoronoi")
    vor_pebble.feature = "F1"
    vor_pebble.inputs["Scale"].default_value = 3.8
    nt.links.new(geom.outputs["Position"], vor_pebble.inputs["Vector"])

    # Cobblestone Voronoi for paved plaza / streets / acropolis
    vor_cobble = nt.nodes.new("ShaderNodeTexVoronoi")
    vor_cobble.feature = "DISTANCE_TO_EDGE"
    vor_cobble.inputs["Scale"].default_value = 2.8
    nt.links.new(geom.outputs["Position"], vor_cobble.inputs["Vector"])
    vor_cobble_col = nt.nodes.new("ShaderNodeTexVoronoi")
    vor_cobble_col.feature = "F1"
    vor_cobble_col.inputs["Scale"].default_value = 2.8
    nt.links.new(geom.outputs["Position"], vor_cobble_col.inputs["Vector"])

    # 1) Mediterranean dry olive-ochre hillside meadow (rich multi-scale painterly variation!)
    col_meadow_base = _ramp(nt, n_macro.outputs["Fac"], [
        (0.24, (0.115, 0.132, 0.056)),  # deep olive sage
        (0.45, (0.205, 0.190, 0.082)),  # sun-warmed olive meadow
        (0.66, (0.335, 0.258, 0.115)),  # dry Mediterranean golden grass
        (0.84, (0.265, 0.188, 0.098)),  # warm ochre soil & gravel patches
    ])
    col_meadow = _mix_color(nt, _ramp(nt, n_meso.outputs["Fac"], [(0.25, 0.0), (0.72, 0.62)]),
                            col_meadow_base, (0.105, 0.120, 0.050))
    # Subtle micro dry-grass flecks so even at 2.5x zoom grass never looks smooth!
    col_meadow = _mix_color(nt, _ramp(nt, n_micro.outputs["Fac"], [(0.55, 0.0), (0.85, 0.28)]),
                            col_meadow, (0.36, 0.29, 0.14))

    # 2) Stratified weathered limestone cliff (warm travertine + dark fracture crevices + moss specks)
    col_rock_base = _ramp(nt, n_strata.outputs["Fac"], [
        (0.25, (0.21, 0.180, 0.140)),
        (0.50, (0.38, 0.330, 0.255)),
        (0.74, (0.50, 0.440, 0.350)),
        (0.88, (0.31, 0.270, 0.215)),
    ])
    crack_fac = _ramp(nt, vor_rock.outputs["Distance"], [(0.0, 1.0), (0.09, 0.0)])
    col_rock = _mix_color(nt, crack_fac, col_rock_base, (0.09, 0.08, 0.065))

    # Slope factor: steep slopes (<0.74 Nz) expose stratified limestone rock!
    slope_rock = _ramp(nt, sep_nrm.outputs["Z"], [(0.55, 1.0), (0.80, 0.0)])
    col_land = _mix_color(nt, slope_rock, col_meadow, col_rock)

    # 3) Farmland furrow strips (warm golden-ochre tilled earth & wheat terraces)
    wave_farm = nt.nodes.new("ShaderNodeTexWave")
    wave_farm.wave_type = "BANDS"
    wave_farm.bands_direction = "DIAGONAL"
    wave_farm.inputs["Scale"].default_value = 1.6
    wave_farm.inputs["Distortion"].default_value = 1.1
    wave_farm.inputs["Detail"].default_value = 3.0
    nt.links.new(geom.outputs["Position"], wave_farm.inputs["Vector"])
    col_farm = _ramp(nt, wave_farm.outputs["Fac"], [
        (0.20, (0.20, 0.145, 0.075)),
        (0.52, (0.35, 0.265, 0.112)),
        (0.82, (0.46, 0.345, 0.138)),
    ])
    col_land = _mix_color(nt, sep_mask.outputs["Green"], col_land, col_farm)

    # 4) Cobblestone streets, Agora plaza, and Acropolis stone flags
    cobble_mortar = _ramp(nt, vor_cobble.outputs["Distance"], [(0.0, 1.0), (0.085, 0.0)])
    cobble_stone = _ramp(nt, vor_cobble_col.outputs["Distance"], [
        (0.0, (0.39, 0.355, 0.295)),
        (0.5, (0.32, 0.285, 0.235)),
        (1.0, (0.45, 0.405, 0.335)),
    ])
    cobble_stone = _mix_color(nt, _ramp(nt, n_meso.outputs["Fac"], [(0.2, 0.0), (0.8, 0.38)]),
                              cobble_stone, (0.25, 0.215, 0.170))
    col_cobble = _mix_color(nt, cobble_mortar, cobble_stone, (0.14, 0.125, 0.095))
    col_land = _mix_color(nt, sep_mask.outputs["Red"], col_land, col_cobble)
    col_acro_pave = _mix_color(nt, cobble_mortar, (0.49, 0.45, 0.375), (0.22, 0.195, 0.16))
    col_land = _mix_color(nt, sep_mask.outputs["Blue"], col_land, col_acro_pave)

    # 5) Warm sandy shingle beach (0.05..0.85m) + submerged pebble riverbed + wet darkened shore
    col_sand = _mix_color(nt, n_meso.outputs["Fac"], (0.46, 0.38, 0.25), (0.36, 0.29, 0.19))
    sand_mask = _ramp(nt, sep_pos.outputs["Z"], [(0.02, 0.0), (0.28, 0.80), (0.95, 0.0)])
    col_land = _mix_color(nt, sand_mask, col_land, col_sand)

    col_pebble = _ramp(nt, vor_pebble.outputs["Distance"], [
        (0.0, (0.24, 0.21, 0.16)),
        (0.45, (0.16, 0.145, 0.11)),
        (0.85, (0.11, 0.105, 0.085)),
    ])
    shore_mask = _ramp(nt, sep_pos.outputs["Z"], [(-0.22, 1.0), (0.24, 0.0)])
    wet_mask = _ramp(nt, sep_pos.outputs["Z"], [(0.05, 1.0), (0.58, 0.0)])
    col_final = _mix_color(nt, shore_mask, col_land, col_pebble)
    col_final = _mix_color(nt, wet_mask, col_final, _mix_color(nt, 0.50, col_final, (0.045, 0.046, 0.038)))

    ao_node = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao_node.samples = 1
    ao_node.inputs["Distance"].default_value = 0.8
    nt.links.new(col_final, ao_node.inputs["Color"])
    col_final = _mix_color(nt, _ramp(nt, ao_node.outputs["AO"], [(0.25, 0.42), (0.88, 0.0)]),
                           col_final, (0.08, 0.075, 0.055))

    r_base = _mix_float(nt, slope_rock, 0.88, 0.80)
    r_base = _mix_float(nt, sep_mask.outputs["Red"], r_base, _mix_float(nt, cobble_mortar, 0.64, 0.88))
    r_base = _mix_float(nt, wet_mask, r_base, 0.22)
    r_final = _mix_float(nt, n_micro.outputs["Fac"], r_base, 0.94)

    rock_bump = _mix_float(nt, crack_fac, n_strata.outputs["Fac"], 0.0)
    b_val = _mix_float(nt, slope_rock, n_meso.outputs["Fac"], rock_bump)
    b_val = _mix_float(nt, sep_mask.outputs["Red"], b_val, _mix_float(nt, cobble_mortar, 0.72, 0.05))
    b_val = _mix_float(nt, sep_mask.outputs["Blue"], b_val, _mix_float(nt, cobble_mortar, 0.78, 0.12))
    b_val = _mix_float(nt, shore_mask, b_val, vor_pebble.outputs["Distance"])
    b_val = _mix_float(nt, sep_mask.outputs["Green"], b_val, wave_farm.outputs["Fac"])
    b_val = _mix_float(nt, 0.26, b_val, n_micro.outputs["Fac"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.58
    bump.inputs["Distance"].default_value = 0.20
    nt.links.new(b_val, bump.inputs["Height"])

    nt.links.new(col_final, bsdf.inputs["Base Color"])
    nt.links.new(r_final, bsdf.inputs["Roughness"])
    bsdf.inputs["Specular IOR Level"].default_value = 0.35
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    _wire_gbuffer_aovs(nt, col_final, r_final, 0.0, ao_node.outputs["AO"])
    mats["terrain"] = mat

    # 1B. DEDICATED NATURAL FRACTURED LIMESTONE CLIFF MATERIAL (No brick lines on cliff rocks!)
    mc = bpy.data.materials.new("Mat_LimestoneCliff")
    mc.use_nodes = True
    ntc = mc.node_tree
    ntc.nodes.clear()
    out_c = ntc.nodes.new("ShaderNodeOutputMaterial")
    bsdf_c = ntc.nodes.new("ShaderNodeBsdfPrincipled")
    ntc.links.new(bsdf_c.outputs["BSDF"], out_c.inputs["Surface"])

    gc = ntc.nodes.new("ShaderNodeNewGeometry")
    sep_cn = ntc.nodes.new("ShaderNodeSeparateXYZ")
    ntc.links.new(gc.outputs["Normal"], sep_cn.inputs["Vector"])
    sep_cp = ntc.nodes.new("ShaderNodeSeparateXYZ")
    ntc.links.new(gc.outputs["Position"], sep_cp.inputs["Vector"])

    mp_c = ntc.nodes.new("ShaderNodeMapping")
    mp_c.inputs["Scale"].default_value = (0.45, 0.45, 2.4)
    ntc.links.new(gc.outputs["Position"], mp_c.inputs["Vector"])

    nc1 = ntc.nodes.new("ShaderNodeTexNoise")
    nc1.inputs["Scale"].default_value = 1.6
    nc1.inputs["Detail"].default_value = 6.0
    nc1.inputs["Roughness"].default_value = 0.72
    nc1.inputs["Distortion"].default_value = 0.55
    ntc.links.new(mp_c.outputs["Vector"], nc1.inputs["Vector"])

    vc = ntc.nodes.new("ShaderNodeTexVoronoi")
    vc.feature = "DISTANCE_TO_EDGE"
    vc.inputs["Scale"].default_value = 1.15
    ntc.links.new(mp_c.outputs["Vector"], vc.inputs["Vector"])

    nf_c = ntc.nodes.new("ShaderNodeTexNoise")
    nf_c.inputs["Scale"].default_value = 9.0
    nf_c.inputs["Detail"].default_value = 4.0
    ntc.links.new(gc.outputs["Position"], nf_c.inputs["Vector"])

    c_rock = _ramp(ntc, nc1.outputs["Fac"], [
        (0.22, (0.21, 0.175, 0.135)),
        (0.48, (0.37, 0.315, 0.245)),
        (0.75, (0.50, 0.435, 0.345)),
        (0.90, (0.33, 0.285, 0.220)),
    ])
    c_crk = _ramp(ntc, vc.outputs["Distance"], [(0.0, 1.0), (0.10, 0.0)])
    c_rock = _mix_color(ntc, c_crk, c_rock, (0.10, 0.088, 0.070))
    # Olive moss & warm dry earth dusting on flat upward-facing cliff ledges (Nz > 0.75)!
    top_moss = _ramp(ntc, sep_cn.outputs["Z"], [(0.74, 0.0), (0.93, 0.68)])
    c_rock = _mix_color(ntc, top_moss, c_rock, (0.19, 0.185, 0.092))
    # Wet dark base near water Z < 0.6m
    c_wet = _ramp(ntc, sep_cp.outputs["Z"], [(0.05, 1.0), (0.65, 0.0)])
    c_rock = _mix_color(ntc, c_wet, c_rock, (0.09, 0.095, 0.072))

    c_rgh = _mix_float(ntc, c_wet, _mix_float(ntc, nf_c.outputs["Fac"], 0.74, 0.92), 0.24)
    c_bh = _mix_float(ntc, 0.25, _mix_float(ntc, c_crk, nc1.outputs["Fac"], 0.0), nf_c.outputs["Fac"])
    bc = ntc.nodes.new("ShaderNodeBump")
    bc.inputs["Strength"].default_value = 0.68
    bc.inputs["Distance"].default_value = 0.18
    ntc.links.new(c_bh, bc.inputs["Height"])

    ntc.links.new(c_rock, bsdf_c.inputs["Base Color"])
    ntc.links.new(c_rgh, bsdf_c.inputs["Roughness"])
    bsdf_c.inputs["Specular IOR Level"].default_value = 0.34
    ntc.links.new(bc.outputs["Normal"], bsdf_c.inputs["Normal"])
    _wire_gbuffer_aovs(ntc, c_rock, c_rgh, 0.0, 1.0)
    mats["limestone_cliff"] = mc

    # -------------------------------------------------------------------------
    # Helper for rich Architectural Masonry / Travertine / Plaster / Wood / Tile
    # -------------------------------------------------------------------------
    def make_stone_mat(name, col_a, col_b, mortar_col, brick_scale=1.6, rough=0.78,
                       bump_str=0.45, moss_tint=(0.13, 0.15, 0.07), moss_amt=0.18,
                       wet_base=False, is_plaster=False):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

        geom = nt.nodes.new("ShaderNodeNewGeometry")
        sep_z = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(geom.outputs["Position"], sep_z.inputs["Vector"])

        # Triplanar-friendly 3D object/world noise + brick
        n_w = nt.nodes.new("ShaderNodeTexNoise")
        n_w.inputs["Scale"].default_value = 0.45
        n_w.inputs["Detail"].default_value = 8.0
        n_w.inputs["Roughness"].default_value = 0.65
        nt.links.new(geom.outputs["Position"], n_w.inputs["Vector"])

        n_f = nt.nodes.new("ShaderNodeTexNoise")
        n_f.inputs["Scale"].default_value = 9.0
        n_f.inputs["Detail"].default_value = 8.0
        n_f.inputs["Roughness"].default_value = 0.7
        nt.links.new(geom.outputs["Position"], n_f.inputs["Vector"])

        # Combine XY and Z into brick coordinate so walls on both X & Y sides show courses!
        # Using (X + Y, Z) maps cleanly onto both orthogonal wall directions
        comb_uv = nt.nodes.new("ShaderNodeCombineXYZ")
        add_xy = nt.nodes.new("ShaderNodeMath")
        add_xy.operation = "ADD"
        nt.links.new(sep_z.outputs["X"], add_xy.inputs[0])
        nt.links.new(sep_z.outputs["Y"], add_xy.inputs[1])
        nt.links.new(add_xy.outputs["Value"], comb_uv.inputs["X"])
        nt.links.new(sep_z.outputs["Z"], comb_uv.inputs["Y"])

        brick = nt.nodes.new("ShaderNodeTexBrick")
        brick.offset = 0.5
        brick.inputs["Scale"].default_value = brick_scale
        brick.inputs["Mortar Size"].default_value = 0.025 if not is_plaster else 0.006
        brick.inputs["Mortar Smooth"].default_value = 0.15
        brick.inputs["Brick Width"].default_value = 0.55
        brick.inputs["Row Height"].default_value = 0.28
        brick.inputs["Color1"].default_value = (*col_a, 1.0)
        brick.inputs["Color2"].default_value = (*col_b, 1.0)
        brick.inputs["Mortar"].default_value = (*mortar_col, 1.0)
        nt.links.new(comb_uv.outputs["Vector"], brick.inputs["Vector"])

        if is_plaster:
            base_c = _mix_color(nt, n_w.outputs["Fac"], col_a, col_b)
            # Subtle exposed stone hints in weathered patches
            base_c = _mix_color(nt, _ramp(nt, n_w.outputs["Fac"], [(0.62, 0.0), (0.85, 0.35)]),
                                base_c, brick.outputs["Color"])
            h_sock = _mix_float(nt, 0.30, n_w.outputs["Fac"], n_f.outputs["Fac"])
        else:
            base_c = _mix_color(nt, _ramp(nt, n_w.outputs["Fac"], [(0.25, 0.0), (0.75, 0.34)]),
                                brick.outputs["Color"], (col_b[0] * 0.72, col_b[1] * 0.70, col_b[2] * 0.66))
            h_sock = _mix_float(nt, 0.25, brick.outputs["Fac"], n_f.outputs["Fac"])

        # Edge wear via Pointiness & Crevice grime/moss via AO
        ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao.samples = 1
        ao.inputs["Distance"].default_value = 0.55
        grime_fac = _ramp(nt, ao.outputs["AO"], [(0.28, moss_amt + 0.32), (0.86, 0.0)])
        base_c = _mix_color(nt, grime_fac, base_c, moss_tint)

        pt_hi = _ramp(nt, geom.outputs["Pointiness"], [(0.51, 0.0), (0.60, 0.22)])
        base_c = _mix_color(nt, pt_hi, base_c, (
            min(1.0, col_a[0] * 1.28),
            min(1.0, col_a[1] * 1.25),
            min(1.0, col_a[2] * 1.22),
        ))

        r_sock = _mix_float(nt, n_f.outputs["Fac"], max(0.3, rough - 0.12), min(0.96, rough + 0.12))

        if wet_base:
            wet = _ramp(nt, sep_z.outputs["Z"], [(0.05, 1.0), (0.85, 0.0)])
            base_c = _mix_color(nt, wet, base_c, (0.09, 0.10, 0.07))
            r_sock = _mix_float(nt, wet, r_sock, 0.25)

        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = bump_str
        bump.inputs["Distance"].default_value = 0.08
        nt.links.new(h_sock, bump.inputs["Height"])

        nt.links.new(base_c, bsdf.inputs["Base Color"])
        nt.links.new(r_sock, bsdf.inputs["Roughness"])
        bsdf.inputs["Specular IOR Level"].default_value = 0.38
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
        _wire_gbuffer_aovs(nt, base_c, r_sock, 0.0, ao.outputs["AO"])
        return m

    mats["marble_temple"] = make_stone_mat(
        "Mat_MarbleTemple",
        (0.64, 0.59, 0.50), (0.54, 0.49, 0.41), (0.30, 0.27, 0.22),
        brick_scale=1.2, rough=0.58, bump_str=0.22, moss_tint=(0.24, 0.22, 0.16), moss_amt=0.08
    )
    mats["limestone_ashlar"] = make_stone_mat(
        "Mat_LimestoneAshlar",
        (0.49, 0.44, 0.36), (0.37, 0.325, 0.26), (0.17, 0.15, 0.12),
        brick_scale=1.8, rough=0.80, bump_str=0.50, moss_tint=(0.14, 0.15, 0.08), moss_amt=0.22
    )
    mats["bridge_stone"] = make_stone_mat(
        "Mat_BridgeStone",
        (0.45, 0.405, 0.335), (0.33, 0.295, 0.24), (0.15, 0.135, 0.105),
        brick_scale=1.55, rough=0.78, bump_str=0.55, moss_tint=(0.12, 0.145, 0.075), moss_amt=0.26,
        wet_base=True
    )
    mats["plaster_warm"] = make_stone_mat(
        "Mat_PlasterWarm",
        (0.58, 0.50, 0.39), (0.48, 0.39, 0.29), (0.28, 0.23, 0.17),
        brick_scale=2.0, rough=0.82, bump_str=0.24, moss_tint=(0.22, 0.18, 0.12), moss_amt=0.14,
        is_plaster=True
    )
    mats["plaster_ochre"] = make_stone_mat(
        "Mat_PlasterOchre",
        (0.56, 0.43, 0.28), (0.46, 0.34, 0.21), (0.26, 0.20, 0.13),
        brick_scale=2.0, rough=0.82, bump_str=0.24, moss_tint=(0.22, 0.17, 0.11), moss_amt=0.14,
        is_plaster=True
    )
    mats["plaster_cream"] = make_stone_mat(
        "Mat_PlasterCream",
        (0.62, 0.575, 0.49), (0.52, 0.47, 0.39), (0.28, 0.25, 0.20),
        brick_scale=2.0, rough=0.80, bump_str=0.22, moss_tint=(0.22, 0.20, 0.14), moss_amt=0.12,
        is_plaster=True
    )
    mats["forge_stone"] = make_stone_mat(
        "Mat_ForgeStone",
        (0.28, 0.25, 0.22), (0.19, 0.17, 0.15), (0.09, 0.08, 0.07),
        brick_scale=1.9, rough=0.86, bump_str=0.55, moss_tint=(0.07, 0.065, 0.06), moss_amt=0.35
    )

    # -------------------------------------------------------------------------
    # 2. TERRACOTTA BARREL ROOF TILES (Per-tile hue variation + sunlit clay sheen)
    # -------------------------------------------------------------------------
    def make_terracotta_mat(name, col1, col2, col3):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

        geom = nt.nodes.new("ShaderNodeNewGeometry")
        # Tile cell variation
        vor = nt.nodes.new("ShaderNodeTexVoronoi")
        vor.inputs["Scale"].default_value = 3.2
        vor.inputs["Randomness"].default_value = 0.65
        nt.links.new(geom.outputs["Position"], vor.inputs["Vector"])

        n_w = nt.nodes.new("ShaderNodeTexNoise")
        n_w.inputs["Scale"].default_value = 0.85
        n_w.inputs["Detail"].default_value = 8.0
        nt.links.new(geom.outputs["Position"], n_w.inputs["Vector"])

        n_gr = nt.nodes.new("ShaderNodeTexNoise")
        n_gr.inputs["Scale"].default_value = 18.0
        n_gr.inputs["Detail"].default_value = 6.0
        nt.links.new(geom.outputs["Position"], n_gr.inputs["Vector"])

        tile_col = _ramp(nt, vor.outputs["Distance"], [
            (0.0, col1),
            (0.45, col2),
            (0.85, col3),
        ])
        tile_col = _mix_color(nt, _ramp(nt, n_w.outputs["Fac"], [(0.3, 0.0), (0.75, 0.35)]),
                              tile_col, (col2[0] * 0.55, col2[1] * 0.52, col2[2] * 0.45))
        ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao.samples = 1
        ao.inputs["Distance"].default_value = 0.35
        tile_col = _mix_color(nt, _ramp(nt, ao.outputs["AO"], [(0.25, 0.42), (0.85, 0.0)]),
                              tile_col, (0.11, 0.07, 0.045))

        rough = _mix_float(nt, n_gr.outputs["Fac"], 0.48, 0.72)
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.28
        bump.inputs["Distance"].default_value = 0.04
        nt.links.new(n_gr.outputs["Fac"], bump.inputs["Height"])

        nt.links.new(tile_col, bsdf.inputs["Base Color"])
        nt.links.new(rough, bsdf.inputs["Roughness"])
        bsdf.inputs["Specular IOR Level"].default_value = 0.45
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
        _wire_gbuffer_aovs(nt, tile_col, rough, 0.0, ao.outputs["AO"])
        return m

    mats["roof_terracotta"] = make_terracotta_mat(
        "Mat_RoofTerracotta",
        (0.46, 0.165, 0.088), (0.37, 0.125, 0.068), (0.52, 0.225, 0.112)
    )
    mats["roof_sienna"] = make_terracotta_mat(
        "Mat_RoofSienna",
        (0.42, 0.195, 0.095), (0.32, 0.145, 0.072), (0.48, 0.255, 0.125)
    )
    mats["roof_dark_clay"] = make_terracotta_mat(
        "Mat_RoofDarkClay",
        (0.32, 0.125, 0.075), (0.24, 0.095, 0.058), (0.38, 0.165, 0.092)
    )

    # -------------------------------------------------------------------------
    # 3. BURNISHED ANTIQUE BRONZE DOME (High Metallic + Verdigris Patina in Crevices!)
    # -------------------------------------------------------------------------
    m = bpy.data.materials.new("Mat_BronzeDome")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    n_pat = nt.nodes.new("ShaderNodeTexNoise")
    n_pat.inputs["Scale"].default_value = 2.2
    n_pat.inputs["Detail"].default_value = 10.0
    n_pat.inputs["Roughness"].default_value = 0.65
    nt.links.new(geom.outputs["Position"], n_pat.inputs["Vector"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 1
    ao.inputs["Distance"].default_value = 0.45

    # Patina concentrates in AO grooves & weathered noise patches
    pat_ao = _ramp(nt, ao.outputs["AO"], [(0.30, 0.72), (0.85, 0.0)])
    pat_noise = _ramp(nt, n_pat.outputs["Fac"], [(0.52, 0.0), (0.78, 0.45)])
    pat_fac = _mix_float(nt, 0.55, pat_noise, pat_ao)

    bronze_warm = _mix_color(nt, n_pat.outputs["Fac"], (0.68, 0.47, 0.21), (0.50, 0.34, 0.14))
    verdigris = (0.16, 0.34, 0.28)
    col_bronze = _mix_color(nt, pat_fac, bronze_warm, verdigris)

    metal_sock = _mix_float(nt, pat_fac, 0.92, 0.28)
    rough_sock = _mix_float(nt, pat_fac, 0.24, 0.64)

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.16
    bump.inputs["Distance"].default_value = 0.02
    nt.links.new(n_pat.outputs["Fac"], bump.inputs["Height"])

    nt.links.new(col_bronze, bsdf.inputs["Base Color"])
    nt.links.new(metal_sock, bsdf.inputs["Metallic"])
    nt.links.new(rough_sock, bsdf.inputs["Roughness"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    _wire_gbuffer_aovs(nt, col_bronze, rough_sock, metal_sock, ao.outputs["AO"])
    mats["bronze"] = m

    # -------------------------------------------------------------------------
    # 4. WEATHERED TIMBER, WOOD SHUTTERS, DARK IRON, CANVAS & MARKET AWNINGS
    # -------------------------------------------------------------------------
    def make_wood_mat(name, col_a, col_b, rough=0.72):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (1.2, 6.5, 1.2)
        nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])
        nw = nt.nodes.new("ShaderNodeTexNoise")
        nw.inputs["Scale"].default_value = 2.5
        nw.inputs["Detail"].default_value = 9.0
        nt.links.new(mp.outputs["Vector"], nw.inputs["Vector"])
        col = _mix_color(nt, nw.outputs["Fac"], col_a, col_b)
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.32
        bump.inputs["Distance"].default_value = 0.03
        nt.links.new(nw.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(col, bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = rough
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
        _wire_gbuffer_aovs(nt, col, rough, 0.0, 1.0)
        return m

    mats["wood_dark"] = make_wood_mat("Mat_WoodDark", (0.14, 0.09, 0.055), (0.08, 0.052, 0.032), 0.76)
    mats["wood_warm"] = make_wood_mat("Mat_WoodWarm", (0.28, 0.18, 0.10), (0.18, 0.11, 0.06), 0.72)
    mats["shutter_teal"] = make_wood_mat("Mat_ShutterTeal", (0.12, 0.21, 0.20), (0.08, 0.14, 0.14), 0.74)

    def make_cloth_mat(name, col_a, col_b):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        wv = nt.nodes.new("ShaderNodeTexWave")
        wv.inputs["Scale"].default_value = 4.0
        wv.inputs["Distortion"].default_value = 0.4
        nt.links.new(geom.outputs["Position"], wv.inputs["Vector"])
        col = _mix_color(nt, _ramp(nt, wv.outputs["Fac"], [(0.45, 0.0), (0.55, 1.0)]), col_a, col_b)
        nt.links.new(col, bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.86
        bsdf.inputs["Sheen Weight"].default_value = 0.35
        _wire_gbuffer_aovs(nt, col, 0.86, 0.0, 1.0)
        return m

    mats["cloth_crimson"] = make_cloth_mat("Mat_ClothCrimson", (0.44, 0.10, 0.08), (0.58, 0.48, 0.36))
    mats["cloth_indigo"] = make_cloth_mat("Mat_ClothIndigo", (0.11, 0.18, 0.34), (0.58, 0.50, 0.38))
    mats["cloth_ochre"] = make_cloth_mat("Mat_ClothOchre", (0.56, 0.35, 0.10), (0.62, 0.54, 0.40))
    mats["cloth_linen"] = make_cloth_mat("Mat_ClothLinen", (0.60, 0.54, 0.42), (0.50, 0.44, 0.33))

    # Iron metal
    m_iron = bpy.data.materials.new("Mat_Iron")
    m_iron.use_nodes = True
    nt = m_iron.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.12, 0.12, 0.13, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.82
    bsdf.inputs["Roughness"].default_value = 0.48
    _wire_gbuffer_aovs(nt, (0.12, 0.12, 0.13), 0.48, 0.82, 1.0)
    mats["iron"] = m_iron

    # -------------------------------------------------------------------------
    # 5. EMISSIVE MATERIALS (Warm Window Glass, Lanterns, Temple Braziers, Forge Hearth)
    # -------------------------------------------------------------------------
    def make_emissive_mat(name, day_albedo, emit_col, emit_aov_strength, day_emit_beauty=0.45):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        bsdf.inputs["Base Color"].default_value = (*day_albedo, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.18
        bsdf.inputs["Specular IOR Level"].default_value = 0.75
        bsdf.inputs["Emission Color"].default_value = (*emit_col, 1.0)
        bsdf.inputs["Emission Strength"].default_value = day_emit_beauty
        _wire_gbuffer_aovs(nt, day_albedo, 0.22, 0.0, 1.0,
                           emissive_col=emit_col, emissive_strength=emit_aov_strength)
        return m

    mats["window_warm"] = make_emissive_mat(
        "Mat_WindowWarm", (0.11, 0.09, 0.075), (1.0, 0.68, 0.24), 0.92, day_emit_beauty=0.25
    )
    mats["window_temple"] = make_emissive_mat(
        "Mat_WindowTemple", (0.14, 0.10, 0.075), (1.0, 0.75, 0.30), 1.0, day_emit_beauty=0.40
    )
    mats["lantern_glow"] = make_emissive_mat(
        "Mat_LanternGlow", (0.85, 0.65, 0.30), (1.0, 0.74, 0.28), 1.0, day_emit_beauty=3.5
    )
    mats["forge_fire"] = make_emissive_mat(
        "Mat_ForgeFire", (0.85, 0.35, 0.08), (1.0, 0.42, 0.08), 1.0, day_emit_beauty=6.5
    )
    mats["dark_recess"] = make_stone_mat(
        "Mat_DarkRecess", (0.04, 0.036, 0.032), (0.025, 0.022, 0.02), (0.015, 0.015, 0.015),
        brick_scale=2.0, rough=0.92, bump_str=0.1, moss_amt=0.0
    )

    # -------------------------------------------------------------------------
    # 6. ORGANIC MEDITERRANEAN VEGETATION (Bark + Translucent Multi-Tone Olive/Cypress/Pine)
    # -------------------------------------------------------------------------
    mats["bark"] = make_wood_mat("Mat_Bark", (0.16, 0.13, 0.095), (0.09, 0.075, 0.055), 0.88)

    def make_foliage_mat(name, col_dark, col_mid, col_sun):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

        geom = nt.nodes.new("ShaderNodeNewGeometry")
        sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])

        n1 = nt.nodes.new("ShaderNodeTexNoise")
        n1.inputs["Scale"].default_value = 2.4
        n1.inputs["Detail"].default_value = 8.0
        nt.links.new(geom.outputs["Position"], n1.inputs["Vector"])

        n2 = nt.nodes.new("ShaderNodeTexNoise")
        n2.inputs["Scale"].default_value = 14.0
        n2.inputs["Detail"].default_value = 6.0
        nt.links.new(geom.outputs["Position"], n2.inputs["Vector"])

        # Top leaves slightly sun-bleached sage/ochre, underside deeper rich forest shade
        col = _ramp(nt, n1.outputs["Fac"], [(0.25, col_dark), (0.55, col_mid), (0.82, col_sun)])
        top_lift = _ramp(nt, sep_n.outputs["Z"], [(-0.2, 0.0), (0.85, 0.35)])
        col = _mix_color(nt, top_lift, col, col_sun)

        ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao.samples = 1
        ao.inputs["Distance"].default_value = 0.65
        col = _mix_color(nt, _ramp(nt, ao.outputs["AO"], [(0.2, 0.50), (0.85, 0.0)]),
                         col, (col_dark[0] * 0.45, col_dark[1] * 0.48, col_dark[2] * 0.42))

        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.45
        bump.inputs["Distance"].default_value = 0.06
        nt.links.new(n2.outputs["Fac"], bump.inputs["Height"])

        nt.links.new(col, bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.68
        bsdf.inputs["Specular IOR Level"].default_value = 0.28
        bsdf.inputs["Subsurface Weight"].default_value = 0.16
        bsdf.inputs["Subsurface Scale"].default_value = 0.08
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
        _wire_gbuffer_aovs(nt, col, 0.68, 0.0, ao.outputs["AO"])
        return m

    mats["foliage_olive"] = make_foliage_mat(
        "Mat_FoliageOlive",
        (0.085, 0.120, 0.055), (0.145, 0.185, 0.085), (0.215, 0.240, 0.120)
    )
    mats["foliage_cypress"] = make_foliage_mat(
        "Mat_FoliageCypress",
        (0.045, 0.082, 0.040), (0.075, 0.125, 0.058), (0.115, 0.165, 0.078)
    )
    mats["foliage_autumn"] = make_foliage_mat(
        "Mat_FoliageAutumn",
        (0.22, 0.125, 0.045), (0.34, 0.205, 0.065), (0.44, 0.295, 0.095)
    )
    mats["foliage_pine"] = make_foliage_mat(
        "Mat_FoliagePine",
        (0.055, 0.095, 0.048), (0.098, 0.148, 0.068), (0.155, 0.195, 0.090)
    )

    # -------------------------------------------------------------------------
    # 7. CYCLES REALISTIC RIVER WATER (For Beauty Reference) & WATER MASK MAT
    # -------------------------------------------------------------------------
    m_w = bpy.data.materials.new("Mat_WaterBeauty")
    m_w.use_nodes = True
    nt = m_w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    n_rip1 = nt.nodes.new("ShaderNodeTexNoise")
    n_rip1.inputs["Scale"].default_value = 2.6
    n_rip1.inputs["Detail"].default_value = 8.0
    n_rip1.inputs["Roughness"].default_value = 0.55
    nt.links.new(geom.outputs["Position"], n_rip1.inputs["Vector"])

    n_rip2 = nt.nodes.new("ShaderNodeTexNoise")
    n_rip2.inputs["Scale"].default_value = 8.5
    n_rip2.inputs["Detail"].default_value = 5.0
    nt.links.new(geom.outputs["Position"], n_rip2.inputs["Vector"])

    rip = _mix_float(nt, 0.35, n_rip1.outputs["Fac"], n_rip2.outputs["Fac"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.14
    bump.inputs["Distance"].default_value = 0.05
    nt.links.new(rip, bump.inputs["Height"])

    bsdf.inputs["Base Color"].default_value = (0.14, 0.36, 0.40, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.055
    bsdf.inputs["IOR"].default_value = 1.333
    bsdf.inputs["Transmission Weight"].default_value = 0.84
    bsdf.inputs["Coat Weight"].default_value = 0.45
    bsdf.inputs["Coat Roughness"].default_value = 0.03
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    _wire_gbuffer_aovs(nt, (0.10, 0.28, 0.32), 0.08, 0.0, 1.0)
    mats["water_beauty"] = m_w

    # Opaque flat-emission marker material used strictly in the 2-second Water Mask Pass
    m_wm = bpy.data.materials.new("Mat_WaterMaskMarker")
    m_wm.use_nodes = True
    nt = m_wm.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    aov_alb = nt.nodes.new("ShaderNodeOutputAOV")
    if hasattr(aov_alb, "aov_name"):
        aov_alb.aov_name = "AOV_Albedo"
    else:
        aov_alb.name = "AOV_Albedo"
    aov_alb.inputs["Color"].default_value = (1.0, 0.0, 1.0, 1.0)
    mats["water_mask_marker"] = m_wm

    return mats


# =============================================================================
# 5. SCULPTED 3D TERRAIN, WATER, COBBLE MASK & BOULDERS
# =============================================================================
def build_terrain_and_water(col_terrain, col_water, mats):
    """Build high-res 3D displaced terrain mesh + river water surface."""
    nx, ny = 260, 280
    s_min, s_max = -58.0, 58.0
    t_min, t_max = -62.0, 62.0

    bm = bmesh.new()
    verts = []
    for iy in range(ny + 1):
        row = []
        t = t_min + (t_max - t_min) * (iy / ny)
        for ix in range(nx + 1):
            s = s_min + (s_max - s_min) * (ix / nx)
            x, y = st_to_xy(s, t)
            z = terrain_height_st(s, t, include_micro=True)
            row.append(bm.verts.new((x, y, z)))
        verts.append(row)

    for iy in range(ny):
        for ix in range(nx):
            bm.faces.new((verts[iy][ix], verts[iy][ix + 1], verts[iy + 1][ix + 1], verts[iy + 1][ix]))

    bm.normal_update()
    mesh = bpy.data.meshes.new("TerrainMesh")
    bm.to_mesh(mesh)
    bm.free()
    set_smooth_with_angle(mesh, True)

    # Paint TerrainMask vertex colors: R=cobble_plaza/road, G=east_farmland, B=acropolis_paving
    vcol = mesh.color_attributes.new(name="TerrainMask", type="BYTE_COLOR", domain="CORNER")
    verts_co = mesh.vertices
    for poly in mesh.polygons:
        for li in poly.loop_indices:
            vi = mesh.loops[li].vertex_index
            co = verts_co[vi].co
            s, t = xy_to_st(co.x, co.y)
            r_dist = river_dist_signed(s, t)

            # R: Agora plaza + old town cobblestone + main road to bridge + approach road
            d_agora = math.hypot((s - (-9.5)) / 7.2, (t - (-2.5)) / 5.8)
            cobble = 1.0 - smoothstep(0.72, 1.15, d_agora)
            # Town quarter stone alleys
            d_town = math.hypot((s - (-14.5)) / 11.5, (t - (-6.5)) / 9.5)
            cobble = max(cobble, 0.75 * (1.0 - smoothstep(0.65, 1.10, d_town)))
            # Road from Agora (-8, -2) to West Bridge approach (-1.5, -2.5)
            if -12.0 <= s <= 1.0:
                road_t = -2.2 - 0.12 * (s + 8.0)
                cobble = max(cobble, 1.0 - smoothstep(1.6, 2.7, abs(t - road_t)))
            # Road winding from bottom-left (-35, -34) up into Agora (-10, -5)
            if -42.0 <= s <= -9.0:
                road2_t = -5.0 + 1.02 * (s + 10.0) + 1.8 * math.sin(s * 0.22)
                cobble = max(cobble, 0.92 * (1.0 - smoothstep(1.3, 2.4, abs(t - road2_t))))
            # Road continuing on East Bank from bridge (+15.5, -7.8) toward East Villa & Windmill
            if 13.5 <= s <= 28.0:
                road3_t = -7.6 + 0.55 * (s - 15.0)
                cobble = max(cobble, 0.78 * (1.0 - smoothstep(1.2, 2.3, abs(t - road3_t))))
            # Winding dirt/stone lane toward bottom-right olive terraces
            if 15.0 <= s <= 36.0:
                road4_t = -9.5 - 0.82 * (s - 16.0) + 1.4 * math.sin(s * 0.25)
                cobble = max(cobble, 0.65 * (1.0 - smoothstep(1.0, 2.0, abs(t - road4_t))))
            # Quay stone apron
            if -5.0 <= s <= 2.0 and -16.0 <= t <= -7.0:
                cobble = max(cobble, 0.90 * smoothstep(-16.0, -14.5, t) * (1.0 - smoothstep(-8.0, -7.0, t)))
            if r_dist < 0.8:
                cobble *= smoothstep(0.2, 1.2, r_dist)

            # G: Terraced golden wheat/olive farmland on East bank (including lower-right terraces!)
            farm = (
                smoothstep(3.2, 5.8, r_dist)
                * (1.0 - smoothstep(20.5, 27.5, r_dist))
                * smoothstep(-32.0, -24.0, t)
                * (1.0 - smoothstep(9.0, 14.0, t))
                * (1.0 if s > river_center_s(t) else 0.0)
            )
            farm *= (1.0 - cobble)

            # B: Acropolis travertine terrace floor
            acro = smoothstep(0.84, 0.97, acropolis_mask(s, t))

            vcol.data[li].color = (
                max(0.0, min(1.0, cobble)),
                max(0.0, min(1.0, farm)),
                max(0.0, min(1.0, acro)),
                1.0,
            )

    terrain_obj = bpy.data.objects.new("Terrain", mesh)
    terrain_obj.data.materials.append(mats["terrain"])
    link_obj(terrain_obj, col_terrain)

    # Water plane covering full expanded river channel at Z = WATER_Z
    bm_w = bmesh.new()
    wnx, wny = 60, 140
    wverts = []
    for iy in range(wny + 1):
        t = t_min + (t_max - t_min) * (iy / wny)
        sc = river_center_s(t)
        hw = river_half_width(t) + 3.5
        row = []
        for ix in range(wnx + 1):
            s = (sc - hw) + (2.0 * hw) * (ix / wnx)
            x, y = st_to_xy(s, t)
            row.append(bm_w.verts.new((x, y, WATER_Z)))
        wverts.append(row)
    for iy in range(wny):
        for ix in range(wnx):
            bm_w.faces.new((wverts[iy][ix], wverts[iy][ix + 1], wverts[iy + 1][ix + 1], wverts[iy + 1][ix]))
    water_obj = create_mesh_obj("RiverWater", bm_w, col_water, mats["water_beauty"], smooth=True)
    return terrain_obj, water_obj


def build_cliff_and_river_rocks(col_wild, mats, rng):
    """Add sharp chiseled fractured limestone cliff crags (zero marshmallow pillows!) & river cobbles."""
    bm_crags = bmesh.new()
    bm_peb = bmesh.new()

    def spawn_crag(bm_target, s, t, sx, sy, sz, z_off=-0.45, yaw=0.0, seed=1, is_cobble=False):
        x, y = st_to_xy(s, t)
        z = terrain_height_st(s, t) + z_off
        tmp = bmesh.new()
        if is_cobble:
            bmesh.ops.create_icosphere(tmp, subdivisions=2, radius=1.0)
        else:
            bmesh.ops.create_cube(tmp, size=1.85)
            bmesh.ops.subdivide_edges(tmp, edges=tmp.edges[:], cuts=4, use_grid_fill=True)
        rot = Matrix.Rotation(yaw, 4, "Z")
        for v in tmp.verts:
            p = v.co
            if is_cobble:
                n1 = fbm(p.x * 2.0 + seed * 3.1, p.y * 2.0 - seed * 2.3, 2)
                p.x *= sx * (1.0 + 0.22 * n1)
                p.y *= sy * (1.0 - 0.20 * n1)
                p.z *= sz * (1.0 + 0.14 * n1)
            else:
                # Angular faceted limestone cleavage: tapered top, terraced horizontal shelves, sharp vertical cracks
                r_xy = math.hypot(p.x, p.y)
                taper = 1.0 - 0.26 * max(0.0, p.z)
                n1 = fbm(p.x * 1.4 + seed * 3.7, p.y * 1.4 - seed * 2.1, 3)
                # Quantized stepped rock ledges (terraced limestone!)
                step_z = math.floor((p.z + 1.0) * 2.4) / 2.4 - 1.0
                shelf = 0.14 * ((p.z - step_z) * 2.4 - 0.5)
                # Sharp ridge fracture
                ridge = 0.22 * (1.0 - abs(fbm(p.x * 2.2 - seed, p.y * 2.2 + seed * 1.3, 2)))
                p.x = p.x * sx * taper * (0.86 + 0.30 * n1 - shelf + ridge)
                p.y = p.y * sy * taper * (0.86 - 0.26 * n1 - shelf + ridge)
                # Flat-ish craggy tabletop
                pz = p.z * sz
                if pz > sz * 0.55:
                    pz = sz * 0.55 + (pz - sz * 0.55) * 0.22 + 0.18 * sz * n1
                p.z = pz
            v.co = (rot @ p) + Vector((x, y, z))
        # Transfer geometry into target bmesh
        vmap = {}
        for v in tmp.verts:
            vmap[v.index] = bm_target.verts.new(v.co)
        for f in tmp.faces:
            try:
                nf = bm_target.faces.new([vmap[v.index] for v in f.verts])
                nf.smooth = is_cobble
            except ValueError:
                pass
        tmp.free()

    # 1. Fractured angular limestone cliff blocks ringing the Acropolis rim
    for i in range(28):
        ang = (i / 28.0) * math.tau
        if -1.55 < ang < -0.55:
            continue
        r_warp = 1.0 + 0.08 * math.cos(ang * 3.0 + 0.6)
        s = -10.2 + math.cos(ang) * 10.2 * r_warp + rng.uniform(-0.5, 0.5)
        t = 15.0 + math.sin(ang) * 7.8 * r_warp + rng.uniform(-0.4, 0.4)
        spawn_crag(
            bm_crags, s, t,
            rng.uniform(1.4, 2.8), rng.uniform(1.2, 2.4), rng.uniform(1.7, 3.0),
            z_off=rng.uniform(-0.95, 0.0), yaw=rng.uniform(0, math.tau), seed=100 + i, is_cobble=False
        )

    # 2. Upper-right dramatic angular limestone mountain crags
    for i in range(18):
        s = rng.uniform(22.0, 37.0)
        t = rng.uniform(15.0, 35.0)
        if river_dist_signed(s, t) < 3.5:
            continue
        spawn_crag(
            bm_crags, s, t,
            rng.uniform(2.0, 4.0), rng.uniform(1.8, 3.4), rng.uniform(2.2, 4.4),
            z_off=-0.75, yaw=rng.uniform(0, math.tau), seed=200 + i, is_cobble=False
        )

    # 3. Riverbank boulders & submerged smooth river cobbles
    for i in range(95):
        t = rng.uniform(-34.0, 34.0)
        sc = river_center_s(t)
        hw = river_half_width(t)
        if i % 3 == 0:
            s = sc + rng.uniform(-hw * 0.85, hw * 0.85)
            rad = rng.uniform(0.32, 0.88)
            spawn_crag(bm_peb, s, t, rad * 1.2, rad, rad * 0.48, z_off=-0.10, yaw=rng.uniform(0, math.tau), seed=300 + i, is_cobble=True)
        else:
            side = -1.0 if (i % 2 == 0) else 1.0
            s = sc + side * (hw + rng.uniform(-0.8, 1.4))
            if -6.0 < s < 3.0 and -16.5 < t < -6.5:
                continue
            rad = rng.uniform(0.45, 1.35)
            spawn_crag(bm_crags, s, t, rad * 1.1, rad * 0.9, rad * 0.58, z_off=-0.20, yaw=rng.uniform(0, math.tau), seed=300 + i, is_cobble=False)

    # 4. Foreground hillside scree outcrops (both left and right banks)
    for i in range(28):
        if i < 16:
            s = rng.uniform(-34.0, -5.0)
            t = rng.uniform(-32.0, -17.0)
        else:
            s = rng.uniform(14.0, 35.0)
            t = rng.uniform(-32.0, -16.0)
        rad = rng.uniform(0.48, 1.25)
        spawn_crag(bm_crags, s, t, rad * 1.15, rad * 0.95, rad * 0.52, z_off=-0.22, yaw=rng.uniform(0, math.tau), seed=400 + i, is_cobble=False)

    crag_obj = create_mesh_obj("CliffCrags", bm_crags, col_wild, mats["limestone_cliff"], smooth=False)
    peb_obj = create_mesh_obj("RiverCobbles", bm_peb, col_wild, mats["limestone_cliff"], smooth=True)
    return crag_obj, peb_obj


# =============================================================================
# 6. ARCHITECTURAL GEOMETRY PRIMITIVES (REAL 3D BARREL TILES, QUOINS, ARCHES!)
# =============================================================================
def bm_add_box(bm, center, size, mat_idx=0, rot_z=0.0):
    """Add an oriented box centered at `center` with dimensions `(sx, sy, sz)`."""
    mat = Matrix.Translation(center) @ Matrix.Rotation(rot_z, 4, "Z") @ Matrix.Diagonal((*size, 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
    for v in ret["verts"]:
        for f in v.link_faces:
            f.material_index = mat_idx
    return ret["verts"]


def bm_add_cyl(bm, center, radius_bottom, radius_top, height, segs=12, mat_idx=0, rot_euler=(0, 0, 0)):
    mat = Matrix.Translation(center) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    ret = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=radius_bottom, radius2=radius_top, depth=height, matrix=mat
    )
    for v in ret["verts"]:
        for f in v.link_faces:
            f.material_index = mat_idx
    return ret["verts"]


def bm_add_pitched_tiled_roof(bm, origin, length_x, width_y, eave_z, ridge_h, overhang=0.38,
                              mat_tile=1, mat_wood=2, mat_gable=0, rot_z=0.0):
    """
    Build a TRUE 3D pitched terracotta barrel-tile roof:
      - Gable end walls (mat_gable)
      - Projecting timber eaves rafters & fascia beams (mat_wood)
      - Actual 3D half-cylinder terracotta barrel-tile rows (imbrices) running down both slopes!
      - Semi-cylindrical ridge cap tiles along the peak!
    """
    lx = length_x + overhang * 2.0
    wy = width_y + overhang * 2.0
    half_x = lx * 0.5
    half_y = wy * 0.5
    slope_len = math.hypot(half_y, ridge_h)
    slope_ang = math.atan2(ridge_h, half_y)
    xform = Matrix.Translation(origin) @ Matrix.Rotation(rot_z, 4, "Z")

    def add_local_box(cx, cy, cz, sx, sy, sz, rx=0.0, ry=0.0, rz=0.0, mid=0):
        m = (
            xform
            @ Matrix.Translation((cx, cy, cz))
            @ Euler((rx, ry, rz), "XYZ").to_matrix().to_4x4()
            @ Matrix.Diagonal((sx, sy, sz, 1.0))
        )
        ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
        for v in ret["verts"]:
            for f in v.link_faces:
                f.material_index = mid

    # 1. Triangular gable end walls (fit neatly inside wall footprint)
    gx = length_x * 0.5
    gy = width_y * 0.5
    for sign_x in (-1.0, 1.0):
        x0 = sign_x * (gx - 0.12)
        x1 = sign_x * gx
        if x0 > x1:
            x0, x1 = x1, x0
        v0 = bm.verts.new(xform @ Vector((x0, -gy, eave_z)))
        v1 = bm.verts.new(xform @ Vector((x0,  gy, eave_z)))
        v2 = bm.verts.new(xform @ Vector((x0, 0.0, eave_z + ridge_h)))
        v3 = bm.verts.new(xform @ Vector((x1, -gy, eave_z)))
        v4 = bm.verts.new(xform @ Vector((x1,  gy, eave_z)))
        v5 = bm.verts.new(xform @ Vector((x1, 0.0, eave_z + ridge_h)))
        for fv in ((v0, v1, v2), (v5, v4, v3), (v0, v3, v5, v2), (v1, v2, v5, v4), (v0, v1, v4, v3)):
            try:
                f = bm.faces.new(fv)
                f.material_index = mat_gable
            except ValueError:
                pass

    # 2. Solid roof deck slabs underneath tiles (no gaps between barrel ribs)
    for side in (-1.0, 1.0):
        cy = side * half_y * 0.5
        cz = eave_z + ridge_h * 0.5 - 0.04
        add_local_box(0.0, cy, cz, lx, slope_len + 0.06, 0.14, rx=-side * slope_ang, mid=mat_tile)

    # 3. Projecting timber eaves beams & rafters peeking under the overhang
    n_rafters = max(4, int(lx / 0.72))
    for i in range(n_rafters):
        rx_pos = -half_x + 0.25 + (lx - 0.50) * (i / max(1, n_rafters - 1))
        for side in (-1.0, 1.0):
            add_local_box(
                rx_pos, side * (half_y - 0.18), eave_z - 0.06,
                0.10, 0.45, 0.11, rx=-side * slope_ang, mid=mat_wood
            )
    # Ridge timber beam ends
    add_local_box(0.0, 0.0, eave_z + ridge_h - 0.10, lx + 0.16, 0.14, 0.16, mid=mat_wood)

    # 4. REAL 3D BARREL TILE ROWS (imbrices) running down both slopes!
    tile_pitch = 0.28
    n_rows = max(6, int(lx / tile_pitch))
    for i in range(n_rows):
        tx = -half_x + 0.14 + (lx - 0.28) * (i / max(1, n_rows - 1))
        for side in (-1.0, 1.0):
            cy = side * half_y * 0.5
            cz = eave_z + ridge_h * 0.5 + 0.045
            # 6-sided half-round terracotta barrel rib running from ridge to eave
            m = (
                xform
                @ Matrix.Translation((tx, cy, cz))
                @ Euler((math.pi * 0.5 - side * slope_ang, 0.0, 0.0), "XYZ").to_matrix().to_4x4()
            )
            ret = bmesh.ops.create_cone(
                bm, cap_ends=True, cap_tris=False, segments=6,
                radius1=0.095, radius2=0.095, depth=slope_len + 0.04, matrix=m
            )
            for v in ret["verts"]:
                for f in v.link_faces:
                    f.material_index = mat_tile

    # 5. Horizontal tile step overlapping courses (subtle cross-ribs catching sun!)
    n_courses = max(3, int(slope_len / 0.58))
    for c in range(1, n_courses):
        frac = c / n_courses
        for side in (-1.0, 1.0):
            cy = side * half_y * frac
            cz = eave_z + ridge_h * (1.0 - frac) + 0.03
            add_local_box(0.0, cy, cz, lx + 0.02, 0.09, 0.07, rx=-side * slope_ang, mid=mat_tile)

    # 6. Heavy rounded terracotta ridge cap along the peak
    m_ridge = (
        xform
        @ Matrix.Translation((0.0, 0.0, eave_z + ridge_h + 0.08))
        @ Euler((0.0, math.pi * 0.5, 0.0), "XYZ").to_matrix().to_4x4()
    )
    ret = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=8,
        radius1=0.14, radius2=0.14, depth=lx + 0.08, matrix=m_ridge
    )
    for v in ret["verts"]:
        for f in v.link_faces:
            f.material_index = mat_tile


def bm_add_window_assembly(bm, xform, lx, ly, lz, w, h, face_normal_y=1.0,
                           mat_stone=0, mat_wood=2, mat_glass=3, mat_shutter=4,
                           arched=True, shutters=True):
    """Add real 3D recessed window: stone sill, frame, arched keystone, mullions, warm glass & open shutters."""
    ny = face_normal_y  # +1 on +Y wall, -1 on -Y wall

    def box(dx, dy, dz, sx, sy, sz, rz=0.0, mid=0):
        m = (
            xform
            @ Matrix.Translation((lx + dx, ly + dy * ny, lz + dz))
            @ Matrix.Rotation(rz, 4, "Z")
            @ Matrix.Diagonal((sx, sy, sz, 1.0))
        )
        ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
        for v in ret["verts"]:
            for f in v.link_faces:
                f.material_index = mid

    # Projecting stone sill
    box(0.0, 0.09, -h * 0.5 - 0.05, w + 0.24, 0.22, 0.11, mid=mat_stone)
    # Stone side jambs
    box(-w * 0.5 - 0.06, 0.05, 0.0, 0.12, 0.14, h + 0.08, mid=mat_stone)
    box( w * 0.5 + 0.06, 0.05, 0.0, 0.12, 0.14, h + 0.08, mid=mat_stone)
    # Lintel or semicircular stone arch head
    if arched:
        n_v = 7
        rad = w * 0.5 + 0.04
        for i in range(n_v):
            a = math.pi * (i + 0.5) / n_v
            ax = math.cos(a) * rad
            az = h * 0.35 + math.sin(a) * (rad * 0.85)
            m = (
                xform
                @ Matrix.Translation((lx + ax, ly + 0.06 * ny, lz + az))
                @ Matrix.Rotation(a - math.pi * 0.5, 4, "Y")
                @ Matrix.Diagonal((0.15, 0.16, 0.14, 1.0))
            )
            ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
            for v in ret["verts"]:
                for f in v.link_faces:
                    f.material_index = mat_stone
    else:
        box(0.0, 0.07, h * 0.5 + 0.06, w + 0.28, 0.18, 0.13, mid=mat_stone)

    # Recessed glowing interior glass pane (sits cleanly inside frame)
    box(0.0, 0.015, 0.0, w * 0.90, 0.04, h * 0.92, mid=mat_glass)
    # Wooden cross mullions (vertical + horizontal bars)
    box(0.0, 0.04, 0.0, 0.055, 0.05, h * 0.94, mid=mat_wood)
    box(0.0, 0.04, 0.05, w * 0.92, 0.05, 0.055, mid=mat_wood)

    # Angled open Mediterranean wooden shutters!
    if shutters:
        sw = w * 0.44
        box(-w * 0.5 - sw * 0.52, 0.08, -0.02, sw, 0.045, h * 0.88, rz=0.22 * ny, mid=mat_shutter)
        box( w * 0.5 + sw * 0.52, 0.08, -0.02, sw, 0.045, h * 0.88, rz=-0.22 * ny, mid=mat_shutter)


# =============================================================================
# 7. HERO ARCHITECTURAL STRUCTURES
# =============================================================================
def build_acropolis_sanctuary(col_city, mats, lights_out):
    """
    Build the crown jewel: Grand Classical Bronze-Domed Acropolis Sanctuary
    (stepped marble stylobate, fluted Doric/Ionic portico, triangular pediment with bronze sun relief,
     arched clerestory cella, ribbed burnished bronze dome with gilded lantern finial & flanking braziers).
    """
    s0, t0 = -10.5, 15.2
    x0, y0 = st_to_xy(s0, t0)
    z0 = terrain_height_st(s0, t0, include_micro=False)
    # Orient sanctuary facing SE down the grand stairs toward the Agora!
    rot_z = st_angle_to_world_yaw(-math.pi * 0.5 + 0.10)  # front +X faces -T (SE/Down-screen)
    xform = Matrix.Translation((x0, y0, z0)) @ Matrix.Rotation(rot_z, 4, "Z")

    mat_list = [
        mats["marble_temple"],    # 0
        mats["roof_terracotta"],  # 1
        mats["bronze"],           # 2
        mats["window_temple"],    # 3
        mats["dark_recess"],      # 4
        mats["forge_fire"],       # 5
        mats["wood_dark"],        # 6
    ]
    bm = bmesh.new()

    def box(cx, cy, cz, sx, sy, sz, mid=0, rx=0.0, ry=0.0, rz=0.0):
        m = (
            xform
            @ Matrix.Translation((cx, cy, cz))
            @ Euler((rx, ry, rz), "XYZ").to_matrix().to_4x4()
            @ Matrix.Diagonal((sx, sy, sz, 1.0))
        )
        ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
        for v in ret["verts"]:
            for f in v.link_faces:
                f.material_index = mid

    def cyl(cx, cy, cz, r1, r2, h, segs=16, mid=0, rx=0.0, ry=0.0, rz=0.0):
        m = (
            xform
            @ Matrix.Translation((cx, cy, cz))
            @ Euler((rx, ry, rz), "XYZ").to_matrix().to_4x4()
        )
        ret = bmesh.ops.create_cone(
            bm, cap_ends=True, cap_tris=False, segments=segs,
            radius1=r1, radius2=r2, depth=h, matrix=m
        )
        for v in ret["verts"]:
            for f in v.link_faces:
                f.material_index = mid

    # 1. Deep foundation skirt + 4-tier stepped marble stylobate
    box(0.0, 0.0, -1.0, 14.2, 11.4, 2.2, mid=0)
    for step in range(4):
        sh = 0.24
        box(0.0, 0.0, 0.12 + step * sh, 13.6 - step * 0.65, 10.8 - step * 0.65, sh, mid=0)
    plat_z = 0.96

    # Front grand entrance steps projecting along +X (toward Agora)
    for st in range(5):
        box(6.8 - st * 0.34, 0.0, 0.10 + st * 0.19, 0.42, 5.2, 0.20, mid=0)
    # Flanking marble cheek walls + bronze flame braziers
    for sy in (-2.95, 2.95):
        box(6.15, sy, 0.68, 2.2, 0.55, 1.15, mid=0)
        cyl(6.95, sy, 1.48, 0.34, 0.46, 0.36, segs=12, mid=2)  # bronze bowl
        cyl(6.95, sy, 1.72, 0.26, 0.04, 0.32, segs=10, mid=5)  # flame glow
        wpos = xform @ Vector((6.95, sy, 1.95))
        lights_out.append({
            "name": f"temple_brazier_{'L' if sy < 0 else 'R'}",
            "pos": [round(wpos.x, 3), round(wpos.y, 3), round(wpos.z, 3)],
            "color": [1.0, 0.58, 0.18],
            "radius": 9.5,
            "intensity": 1.35,
            "flicker": 0.22,
        })

    # 2. Main Basilica Cella & Side Wings (with corner pilasters, stringcourses, arched windows)
    cella_h = 4.6
    box(-1.0, 0.0, plat_z + cella_h * 0.5, 8.6, 7.6, cella_h, mid=0)
    # Moulded base plinth & upper entablature cornice
    box(-1.0, 0.0, plat_z + 0.26, 8.95, 7.95, 0.52, mid=0)
    box(-1.0, 0.0, plat_z + cella_h + 0.18, 9.25, 8.25, 0.36, mid=0)
    # Decorative bronze frieze band around cella top
    box(-1.0, 0.0, plat_z + cella_h - 0.16, 8.85, 7.85, 0.24, mid=2)

    # Recessed tall glowing arched clerestory windows along both flanks (+Y / -Y)
    for wy_side in (-1.0, 1.0):
        for wx in (-3.6, -1.8, 0.0, 1.8):
            # Pilasters between bays
            box(wx - 0.9, wy_side * 3.85, plat_z + cella_h * 0.5, 0.34, 0.26, cella_h - 0.2, mid=0)
            # Recessed dark arch frame + warm stained glass glow
            box(wx, wy_side * 3.82, plat_z + 2.55, 0.92, 0.12, 2.05, mid=3)
            box(wx, wy_side * 3.87, plat_z + 2.55, 0.08, 0.10, 2.05, mid=0)  # mullion
            box(wx, wy_side * 3.87, plat_z + 2.45, 0.94, 0.10, 0.08, mid=0)
            box(wx, wy_side * 3.89, plat_z + 1.48, 1.12, 0.22, 0.14, mid=0)  # sill
            # Semicircular arch head
            cyl(wx, wy_side * 3.82, plat_z + 3.55, 0.46, 0.46, 0.14, segs=12, mid=3, rx=math.pi * 0.5)

    # Grand bronze-studded entrance doorway behind front portico
    box(3.32, 0.0, plat_z + 1.55, 0.28, 2.15, 3.10, mid=4)
    box(3.38, 0.0, plat_z + 1.55, 0.16, 1.75, 2.75, mid=3)  # warm inner sanctuary glow
    box(3.46, 0.0, plat_z + 3.15, 0.32, 2.55, 0.26, mid=0)  # lintel

    # 3. Hexastyle Fluted Classical Front Portico (6 tall columns + entablature + triangular pediment!)
    col_x = 5.05
    col_h = 4.35
    for iy in range(6):
        cy = -3.75 + iy * 1.50
        # Moulded square plinth & torus base
        box(col_x, cy, plat_z + 0.16, 0.72, 0.72, 0.32, mid=0)
        cyl(col_x, cy, plat_z + 0.38, 0.34, 0.30, 0.18, segs=14, mid=0)
        # Fluted tapering column shaft (16 segments + vertical fluting grooves via alternating radius)
        m_col = xform @ Matrix.Translation((col_x, cy, plat_z + 0.44 + (col_h - 0.76) * 0.5))
        ret = bmesh.ops.create_cone(
            bm, cap_ends=True, cap_tris=False, segments=24,
            radius1=0.28, radius2=0.23, depth=col_h - 0.76, matrix=m_col
        )
        # Subtle real 3D fluting on alternating vertices!
        inv_m = m_col.inverted()
        for v in ret["verts"]:
            lp = inv_m @ v.co
            ang = math.atan2(lp.y, lp.x)
            flute = 1.0 - 0.075 * (0.5 + 0.5 * math.cos(ang * 12.0))
            lp.x *= flute
            lp.y *= flute
            v.co = m_col @ lp
            for f in v.link_faces:
                f.material_index = 0
        # Ionic/Doric echinus + abacus capital
        cyl(col_x, cy, plat_z + col_h - 0.26, 0.24, 0.35, 0.18, segs=14, mid=0)
        box(col_x, cy, plat_z + col_h - 0.10, 0.72, 0.72, 0.18, mid=0)

    # Return columns connecting portico to cella
    for sy in (-3.75, 3.75):
        cyl(4.15, sy, plat_z + col_h * 0.5, 0.27, 0.23, col_h - 0.4, segs=14, mid=0)
        box(4.15, sy, plat_z + 0.16, 0.68, 0.68, 0.32, mid=0)
        box(4.15, sy, plat_z + col_h - 0.10, 0.68, 0.68, 0.18, mid=0)

    # Portico Architrave, Dentil Cornice & Triangular Pediment
    ped_z = plat_z + col_h
    box(4.35, 0.0, ped_z + 0.28, 2.55, 8.45, 0.56, mid=0)
    # Dentil blocks under cornice
    for iy in range(17):
        dy = -3.95 + iy * 0.495
        box(5.65, dy, ped_z + 0.48, 0.20, 0.22, 0.18, mid=0)
    box(4.45, 0.0, ped_z + 0.66, 2.95, 8.85, 0.22, mid=0)

    # Triangular pediment + terracotta barrel-tiled portico roof!
    portico_origin = xform @ Vector((4.30, 0.0, 0.0))
    bm_add_pitched_tiled_roof(
        bm, portico_origin, length_x=2.70, width_y=8.25,
        eave_z=ped_z + 0.74, ridge_h=1.95, overhang=0.35,
        mat_tile=1, mat_wood=6, mat_gable=0, rot_z=rot_z
    )
    # Gilded Bronze Solar Emblem Medallion inside pediment tympanum!
    cyl(5.68, 0.0, ped_z + 1.48, 0.58, 0.58, 0.16, segs=16, mid=2, ry=math.pi * 0.5)
    # Raking cornice & acroteria ornaments at pediment peak & corners
    cyl(5.72, 0.0, ped_z + 2.95, 0.18, 0.04, 0.55, segs=10, mid=2)

    # Side wing terracotta roofs flanking the central drum
    for sx in (-3.7, 1.7):
        wing_origin = xform @ Vector((sx, 0.0, 0.0))
        bm_add_pitched_tiled_roof(
            bm, wing_origin, length_x=2.7, width_y=7.7,
            eave_z=plat_z + cella_h + 0.28, ridge_h=1.35, overhang=0.25,
            mat_tile=1, mat_wood=6, mat_gable=0, rot_z=rot_z
        )

    # 4. GRAND OCTAGONAL/CIRCULAR DRUM + RIBBED BURNISHED BRONZE DOME!
    drum_x = -1.0
    drum_base_z = plat_z + cella_h + 0.20
    drum_h = 2.45
    drum_r = 3.35
    # Square attic pedestal
    box(drum_x, 0.0, drum_base_z + 0.45, 7.1, 7.1, 0.90, mid=0)
    # Cylindrical stone drum with 12 miniature engaged columns & glowing arched clerestory windows!
    cyl(drum_x, 0.0, drum_base_z + 0.85 + drum_h * 0.5, drum_r, drum_r * 0.98, drum_h, segs=24, mid=0)
    cyl(drum_x, 0.0, drum_base_z + 0.85 + drum_h + 0.14, drum_r + 0.28, drum_r + 0.24, 0.28, segs=24, mid=0)
    for k in range(12):
        ang = k * (math.tau / 12.0)
        # Engaged colonnette
        cx = drum_x + math.cos(ang) * (drum_r + 0.06)
        cy = math.sin(ang) * (drum_r + 0.06)
        cyl(cx, cy, drum_base_z + 0.85 + drum_h * 0.5, 0.14, 0.12, drum_h - 0.15, segs=10, mid=0)
        # Glowing clerestory window midway between columns
        ang_w = ang + math.pi / 12.0
        wx = drum_x + math.cos(ang_w) * (drum_r - 0.01)
        wy = math.sin(ang_w) * (drum_r - 0.01)
        box(wx, wy, drum_base_z + 0.85 + drum_h * 0.52, 0.16, 0.62, 1.25, mid=3, rz=ang_w)

    # True 3D Ribbed Burnished Bronze Cupola Dome!
    dome_z = drum_base_z + 0.85 + drum_h + 0.22
    dome_r = 3.25
    dome_h = 3.15
    rings = 14
    segs = 32
    dome_verts = []
    for ir in range(rings + 1):
        phi = (ir / rings) * (math.pi * 0.49)
        rr = dome_r * math.cos(phi)
        zz = dome_z + dome_h * math.sin(phi)
        row = []
        for iseg in range(segs):
            th = (iseg / segs) * math.tau
            # Slight subtle scalloped melon-dome curvature between the 16 structural ribs!
            rib_bump = 1.0 + 0.025 * abs(math.cos(th * 8.0))
            v = bm.verts.new(xform @ Vector((drum_x + rr * rib_bump * math.cos(th), rr * rib_bump * math.sin(th), zz)))
            row.append(v)
        dome_verts.append(row)
    for ir in range(rings):
        for iseg in range(segs):
            jn = (iseg + 1) % segs
            f = bm.faces.new((dome_verts[ir][iseg], dome_verts[ir][jn], dome_verts[ir + 1][jn], dome_verts[ir + 1][iseg]))
            f.material_index = 2
            f.smooth = True

    # Raised metallic bronze structural ribs curving cleanly up the dome!
    for k in range(16):
        th = (k / 16.0) * math.tau
        for ir in range(rings):
            phi0 = (ir / rings) * (math.pi * 0.48)
            phi1 = ((ir + 1) / rings) * (math.pi * 0.48)
            pm = 0.5 * (phi0 + phi1)
            rr = (dome_r + 0.06) * math.cos(pm)
            zz = dome_z + (dome_h + 0.05) * math.sin(pm)
            seg_len = math.hypot((dome_r * (math.cos(phi0) - math.cos(phi1))), (dome_h * (math.sin(phi1) - math.sin(phi0))))
            tilt = math.atan2(dome_r * math.sin(pm), dome_h * math.cos(pm))
            box(
                drum_x + rr * math.cos(th), rr * math.sin(th), zz,
                0.13, 0.11, seg_len + 0.06, mid=2, ry=-tilt, rz=th
            )

    # Crown Cupola Lantern & Gilded Finial Spire
    lan_z = dome_z + dome_h
    cyl(drum_x, 0.0, lan_z + 0.35, 0.72, 0.68, 0.70, segs=12, mid=0)
    cyl(drum_x, 0.0, lan_z + 0.35, 0.58, 0.58, 0.52, segs=12, mid=3)  # glowing lantern core
    cyl(drum_x, 0.0, lan_z + 0.88, 0.82, 0.15, 0.48, segs=12, mid=2)  # miniature bronze cupola
    cyl(drum_x, 0.0, lan_z + 1.45, 0.09, 0.02, 0.90, segs=8, mid=2)   # spire
    # Sun orb finial
    ret_orb = bmesh.ops.create_icosphere(
        bm, subdivisions=2, radius=0.22,
        matrix=xform @ Matrix.Translation((drum_x, 0.0, lan_z + 1.75))
    )
    for v in ret_orb["verts"]:
        for f in v.link_faces:
            f.material_index = 2
            f.smooth = True

    obj = create_mesh_obj("Acropolis_Sanctuary", bm, col_city, mat_list, smooth=False)
    add_bevel(obj, width=0.025, segments=1)
    return obj


def build_grand_stairway_and_terrace_wall(col_city, mats, lights_out):
    """Build the Acropolis retaining parapet wall & grand marble staircase down to the Agora."""
    bm = bmesh.new()
    mat_list = [mats["marble_temple"], mats["limestone_ashlar"], mats["bronze"], mats["forge_fire"]]

    # Grand staircase descending from (S=-7.8, T=7.5, Z=5.65) to (S=-7.2, T=1.2, Z=1.85)
    p_top = Vector((*st_to_xy(-7.8, 7.6), terrain_height_st(-7.8, 7.6, False)))
    p_bot = Vector((*st_to_xy(-7.2, 1.0), terrain_height_st(-7.2, 1.0, False)))
    dv = p_bot - p_top
    horiz_len = math.hypot(dv.x, dv.y)
    yaw = math.atan2(dv.y, dv.x)
    xform = Matrix.Translation(p_top) @ Matrix.Rotation(yaw, 4, "Z")

    n_steps = 20
    stair_w = 3.8
    dz = p_top.z - p_bot.z
    for i in range(n_steps):
        u0 = i / n_steps
        u1 = (i + 1) / n_steps
        cx = (u0 + u1) * 0.5 * horiz_len
        sz_top = -u0 * dz
        # Deep solid stair block reaching into cliff underneath
        h_blk = 2.6 + (1.0 - u0) * 1.4
        m = xform @ Matrix.Translation((cx, 0.0, sz_top - h_blk * 0.5)) @ Matrix.Diagonal((horiz_len / n_steps + 0.08, stair_w, h_blk, 1.0))
        ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
        for v in ret["verts"]:
            for f in v.link_faces:
                f.material_index = 0

    # Stepped marble balustrades on both sides + lower landing piers with bronze braziers
    for side in (-1.0, 1.0):
        for seg in range(5):
            u0 = seg / 5.0
            u1 = (seg + 1) / 5.0
            cx = (u0 + u1) * 0.5 * horiz_len
            cz = -u0 * dz + 0.45
            m = xform @ Matrix.Translation((cx, side * (stair_w * 0.5 + 0.26), cz - 0.8)) @ Matrix.Diagonal((horiz_len / 5.0 + 0.1, 0.52, 2.6, 1.0))
            ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
            for v in ret["verts"]:
                for f in v.link_faces:
                    f.material_index = 0
        # Bottom gateway pier + glowing brazier
        pier_pos = xform @ Vector((horiz_len + 0.15, side * (stair_w * 0.5 + 0.35), -dz + 0.72))
        bm_add_box(bm, pier_pos, (0.85, 0.85, 1.75), mat_idx=0, rot_z=yaw)
        bm_add_cyl(bm, pier_pos + Vector((0, 0, 1.02)), 0.28, 0.38, 0.30, segs=10, mat_idx=2)
        bm_add_cyl(bm, pier_pos + Vector((0, 0, 1.24)), 0.20, 0.03, 0.28, segs=8, mat_idx=3)
        lights_out.append({
            "name": f"stair_brazier_{'L' if side < 0 else 'R'}",
            "pos": [round(pier_pos.x, 3), round(pier_pos.y, 3), round(pier_pos.z + 1.4, 3)],
            "color": [1.0, 0.62, 0.22],
            "radius": 8.0,
            "intensity": 1.15,
            "flicker": 0.18,
        })

    # Low stone parapet edging the south/east Acropolis rim
    for i in range(18):
        ang = -math.pi * 0.92 + (i / 17.0) * (math.pi * 1.18)
        if -1.55 < ang < -0.58:
            continue
        r_warp = 1.0 + 0.08 * math.cos(ang * 3.0 + 0.6)
        s = -10.2 + math.cos(ang) * 9.0 * r_warp
        t = 15.0 + math.sin(ang) * 6.9 * r_warp
        x, y = st_to_xy(s, t)
        z = terrain_height_st(s, t, False)
        bm_add_box(bm, (x, y, z + 0.35), (1.35, 0.50, 1.15), mat_idx=1, rot_z=st_angle_to_world_yaw(ang + math.pi * 0.5))

    obj = create_mesh_obj("Acropolis_Stairway", bm, col_city, mat_list, smooth=False)
    add_bevel(obj, width=0.025, segments=1)
    return obj


def build_stone_arch_bridge(col_city, mats, lights_out):
    """
    HERO CENTERPIECE: True 3D Multi-Arch Classical Stone River Bridge!
    - 3 vaulted semicircular/segmental arches (central navigable arch: 6.8m clear span, Z=4.2m crown!)
    - Individual 3D beveled radiating cut-stone voussoirs framing both faces of every arch
    - Pointed triangular cutwater piers planted deep into riverbed (Z=-2.4m)
    - Gently arched cobblestone roadway, coped stone parapets & 4 wrought-iron glowing bridge lanterns
    - Completely HOLLOW dark vaulted tunnel underneath for 0px pixel-exact boat occlusion!
    """
    t0 = BRIDGE_T
    s0 = river_center_s(t0)
    x0, y0 = st_to_xy(s0, t0)

    # Orient bridge perpendicular to river tangent at t0
    ts, tt = river_tangent_st(t0)
    # Perpendicular direction in (S, T): (+tt, -ts)
    theta_bridge_st = math.atan2(-ts, tt)
    rot_z = st_angle_to_world_yaw(theta_bridge_st)
    xform = Matrix.Translation((x0, y0, 0.0)) @ Matrix.Rotation(rot_z, 4, "Z")

    mat_list = [
        mats["bridge_stone"],      # 0 main masonry
        mats["marble_temple"],     # 1 cut voussoirs & coping trim
        mats["iron"],              # 2 lantern frames
        mats["lantern_glow"],      # 3 glowing lantern glass
        mats["limestone_ashlar"],  # 4 cobblestone roadbed
    ]
    bm = bmesh.new()

    bridge_w = 4.10  # Road width (narrow enough that 30 deg camera sees 1.8m clear water right through central arch!)
    half_w = bridge_w * 0.5

    # Define 3 arches along local X (bridge span axis):
    #   Center arch: x in [-3.4, +3.4] (span 6.8m), spring Z=0.80, crown Z=4.20 (elliptical r_x=3.4, r_z=3.4!)
    #   Piers:       x in [-4.95, -3.4] and [+3.4, +4.95] (width 1.55m each)
    #   Side arches: x in [-8.75, -4.95] and [+4.95, +8.75] (span 3.8m), spring Z=0.80, crown Z=3.20
    #   Abutments:   x in [-11.8, -8.75] and [+8.75, +11.8]
    arches = [
        {"cx": 0.0,   "rx": 3.40, "rz": 3.40, "spring": 0.80, "segs": 20},
        {"cx": -6.85, "rx": 1.90, "rz": 2.40, "spring": 0.80, "segs": 14},
        {"cx":  6.85, "rx": 1.90, "rz": 2.40, "spring": 0.80, "segs": 14},
    ]

    def deck_z(lx):
        """Graceful camelback classical bridge deck profile."""
        u = min(1.0, abs(lx) / 11.8)
        return 4.82 - 1.15 * (u ** 1.75)

    def add_extruded_strip(x_a, x_b, z_bot_a, z_bot_b, z_top_a, z_top_b, y_min, y_max, mid=0):
        pts = [
            Vector((x_a, y_min, z_bot_a)), Vector((x_b, y_min, z_bot_b)),
            Vector((x_b, y_min, z_top_b)), Vector((x_a, y_min, z_top_a)),
            Vector((x_a, y_max, z_bot_a)), Vector((x_b, y_max, z_bot_b)),
            Vector((x_b, y_max, z_top_b)), Vector((x_a, y_max, z_top_a)),
        ]
        vs = [bm.verts.new(xform @ p) for p in pts]
        faces = [
            (0, 1, 2, 3), (7, 6, 5, 4),
            (0, 4, 5, 1), (3, 2, 6, 7),
            (0, 3, 7, 4), (1, 5, 6, 2),
        ]
        for fi in faces:
            try:
                f = bm.faces.new([vs[k] for k in fi])
                f.material_index = mid
            except ValueError:
                pass

    # 1. Build true 3D vaulted spandrel walls & arch barrel ceilings for all 3 arches!
    for ar in arches:
        cx, rx, rz, sp, segs = ar["cx"], ar["rx"], ar["rz"], ar["spring"], ar["segs"]
        for i in range(segs):
            a0 = math.pi * (1.0 - i / segs)
            a1 = math.pi * (1.0 - (i + 1) / segs)
            xa = cx + rx * math.cos(a0)
            xb = cx + rx * math.cos(a1)
            za_arch = sp + rz * math.sin(a0)
            zb_arch = sp + rz * math.sin(a1)
            # Solid stone masonry spandrel ABOVE the curved arch vault up to road deck (100% HOLLOW underneath!)
            add_extruded_strip(xa, xb, za_arch, zb_arch, deck_z(xa), deck_z(xb), -half_w, half_w, mid=0)

            # Radiating cut-stone VOUSSOIR RING projecting slightly proud on both bridge faces!
            am = 0.5 * (a0 + a1)
            vx = cx + (rx + 0.20) * math.cos(am)
            vz = sp + (rz + 0.20) * math.sin(am)
            seg_arc = math.hypot((xb - xa), (zb_arch - za_arch))
            ang_t = math.atan2(rz * math.cos(am), -rx * math.sin(am))
            for sy in (-half_w - 0.05, half_w + 0.05):
                m_v = (
                    xform
                    @ Matrix.Translation((vx, sy, vz))
                    @ Matrix.Rotation(-ang_t, 4, "Y")
                    @ Matrix.Diagonal((seg_arc * 0.94, 0.22, 0.44, 1.0))
                )
                ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m_v)
                for v in ret["verts"]:
                    for f in v.link_faces:
                        f.material_index = 1

    # 2. Solid Piers & Pointed Triangular Cutwaters planted deep into the riverbed (-2.6m)
    pier_spans = [(-4.95, -3.40), (3.40, 4.95)]
    for xa, xb in pier_spans:
        add_extruded_strip(xa, xb, -2.6, -2.6, deck_z(xa), deck_z(xb), -half_w, half_w, mid=0)
        # Triangular pointed cutwaters projecting upstream (+Y) and downstream (-Y)
        px = 0.5 * (xa + xb)
        pw = (xb - xa) * 0.54
        cw_top = 2.65
        for side_y in (-1.0, 1.0):
            y_base = side_y * half_w
            y_tip = side_y * (half_w + 1.45)
            v_b0 = bm.verts.new(xform @ Vector((px - pw, y_base, -2.6)))
            v_b1 = bm.verts.new(xform @ Vector((px + pw, y_base, -2.6)))
            v_bt = bm.verts.new(xform @ Vector((px,      y_tip,  -2.6)))
            v_t0 = bm.verts.new(xform @ Vector((px - pw, y_base, cw_top)))
            v_t1 = bm.verts.new(xform @ Vector((px + pw, y_base, cw_top)))
            v_tt = bm.verts.new(xform @ Vector((px,      y_tip,  cw_top)))
            v_pk = bm.verts.new(xform @ Vector((px,      y_base, cw_top + 0.72)))
            for fv, mid in [
                ((v_b0, v_bt, v_tt, v_t0), 0),
                ((v_bt, v_b1, v_t1, v_tt), 0),
                ((v_t0, v_tt, v_pk), 1),
                ((v_tt, v_t1, v_pk), 1),
            ]:
                try:
                    f = bm.faces.new(fv)
                    f.material_index = mid
                except ValueError:
                    pass

        # Vertical stone buttress pilaster rising from cutwater to parapet + Bridge Lantern!
        for side_y in (-1.0, 1.0):
            m_pil = xform @ Matrix.Translation((px, side_y * (half_w + 0.14), (deck_z(px) + 0.85) * 0.5 + 1.0)) @ Matrix.Diagonal((0.86, 0.42, deck_z(px) + 0.85 - 2.0, 1.0))
            ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m_pil)
            for v in ret["verts"]:
                for f in v.link_faces:
                    f.material_index = 1
            # Wrought-iron lantern post & glowing amber lantern on parapet pedestal
            lz = deck_z(px) + 1.05
            l_base = xform @ Vector((px, side_y * (half_w - 0.15), lz))
            bm_add_box(bm, l_base, (0.68, 0.68, 0.36), mat_idx=1, rot_z=rot_z)
            bm_add_cyl(bm, l_base + Vector((0, 0, 0.75)), 0.06, 0.045, 1.25, segs=8, mat_idx=2)
            bm_add_box(bm, l_base + Vector((0, 0, 1.52)), (0.28, 0.28, 0.36), mat_idx=3, rot_z=rot_z)
            bm_add_cyl(bm, l_base + Vector((0, 0, 1.82)), 0.24, 0.03, 0.24, segs=6, mat_idx=2)
            lights_out.append({
                "name": f"bridge_lantern_{'W' if px < 0 else 'E'}_{'S' if side_y < 0 else 'N'}",
                "pos": [round(l_base.x, 3), round(l_base.y, 3), round(l_base.z + 1.55, 3)],
                "color": [1.0, 0.72, 0.30],
                "radius": 9.0,
                "intensity": 1.15,
                "flicker": 0.08,
            })

    # 3. Solid End Abutments & Sloped Approach Ramps anchoring seamlessly into both banks!
    for side_x in (-1.0, 1.0):
        x_in = side_x * 8.75
        x_out = side_x * 11.9
        xa, xb = (min(x_in, x_out), max(x_in, x_out))
        add_extruded_strip(xa, xb, -1.8, -1.8, deck_z(xa), deck_z(xb), -half_w - 0.2, half_w + 0.2, mid=0)
        # Flared stone approach ramp descending from abutment deck down into ground
        r_steps = 8
        for rs in range(r_steps):
            u0 = rs / r_steps
            u1 = (rs + 1) / r_steps
            rx0 = side_x * (11.8 + u0 * 4.6)
            rx1 = side_x * (11.8 + u1 * 4.6)
            xa_r, xb_r = min(rx0, rx1), max(rx0, rx1)
            za_r = deck_z(11.8) * (1.0 - u0) + 1.65 * u0
            zb_r = deck_z(11.8) * (1.0 - u1) + 1.65 * u1
            if side_x < 0:
                za_r, zb_r = zb_r, za_r
            add_extruded_strip(xa_r, xb_r, -0.5, -0.5, za_r, zb_r, -half_w - 0.25, half_w + 0.25, mid=0)
            # Low sloping ramp parapets
            for sy in (-half_w - 0.10, half_w + 0.10):
                add_extruded_strip(xa_r, xb_r, za_r - 0.05, zb_r - 0.05, za_r + 0.75, zb_r + 0.75, sy - 0.22, sy + 0.22, mid=1)

    # 4. Continuous Stone Parapet Walls, Coping Stones & Moulded Cornice Stringcourse along full bridge!
    n_seg = 24
    for i in range(n_seg):
        xa = -11.8 + 23.6 * (i / n_seg)
        xb = -11.8 + 23.6 * ((i + 1) / n_seg)
        za = deck_z(xa)
        zb = deck_z(xb)
        # Cobblestone road deck surface slightly raised
        add_extruded_strip(xa, xb, za - 0.12, zb - 0.12, za + 0.06, zb + 0.06, -half_w + 0.35, half_w - 0.35, mid=4)
        for side_y in (-1.0, 1.0):
            # Projecting cornice ledge below parapet
            yc = side_y * (half_w + 0.04)
            add_extruded_strip(xa, xb, za - 0.22, zb - 0.22, za + 0.04, zb + 0.04, yc - 0.22, yc + 0.22, mid=1)
            # Stone parapet wall
            yp = side_y * (half_w - 0.14)
            add_extruded_strip(xa, xb, za, zb, za + 0.88, zb + 0.88, yp - 0.22, yp + 0.22, mid=0)
            # Wider beveled coping stone cap
            add_extruded_strip(xa, xb, za + 0.86, zb + 0.86, za + 1.04, zb + 1.04, yp - 0.28, yp + 0.28, mid=1)

    obj = create_mesh_obj("Hero_StoneBridge", bm, col_city, mat_list, smooth=False)
    add_bevel(obj, width=0.025, segments=1)
    return obj


def build_classical_townhouse(name, s, t, length_x, width_y, wall_h, rot_st,
                              col_city, mats, rng,
                              wall_mat_key="plaster_warm", roof_mat_key="roof_terracotta",
                              has_balcony=False, has_wing=False, has_chimney=True,
                              stories=2, z_override=None):
    """
    Build a genuinely detailed classical Mediterranean stone townhouse:
      - Deep foundation skirt snapped flush into sloped terrain (zero floating!)
      - Rusticated cut-stone lower plinth + upper plastered/ashlar masonry
      - True 3D alternating corner quoins (cut stone blocks wrapping all 4 corners!)
      - Stone horizontal stringcourse cornice between stories
      - Recessed 3D arched doorway + recessed multi-pane glowing windows with stone sills & angled shutters
      - True 3D terracotta barrel-tiled pitched roof with exposed timber rafters
      - Optional timber loggia balcony, L-wing annex, stone chimney, clay amphorae & wall lantern
    """
    x, y = st_to_xy(s, t)
    # Sample lowest and center terrain around footprint so foundation always buries cleanly
    z_c = terrain_height_st(s, t, False) if z_override is None else z_override
    rot_z = st_angle_to_world_yaw(rot_st)
    xform = Matrix.Translation((x, y, z_c)) @ Matrix.Rotation(rot_z, 4, "Z")

    mat_list = [
        mats[wall_mat_key],       # 0 main wall
        mats[roof_mat_key],       # 1 barrel tile roof
        mats["wood_dark"],        # 2 timber rafters/doors/mullions
        mats["window_warm"],      # 3 warm glowing window glass
        mats["shutter_teal"],     # 4 angled wooden shutters
        mats["limestone_ashlar"], # 5 stone plinth, quoins, sills, foundation
        mats["dark_recess"],      # 6 recessed door arch
    ]
    bm = bmesh.new()

    def box(cx, cy, cz, sx, sy, sz, mid=0, rx=0.0, ry=0.0, rz=0.0):
        m = (
            xform
            @ Matrix.Translation((cx, cy, cz))
            @ Euler((rx, ry, rz), "XYZ").to_matrix().to_4x4()
            @ Matrix.Diagonal((sx, sy, sz, 1.0))
        )
        ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
        for v in ret["verts"]:
            for f in v.link_faces:
                f.material_index = mid

    # 1. Deep cut-stone foundation plinth (buries 1.8m down into slopes -> 0 floating!)
    plinth_h = 0.72
    box(0.0, 0.0, -0.90 + plinth_h * 0.5, length_x + 0.18, width_y + 0.18, 1.80 + plinth_h, mid=5)

    # 2. Main masonry volume
    box(0.0, 0.0, wall_h * 0.5, length_x, width_y, wall_h, mid=0)

    # Horizontal stone stringcourse cornice between stories + under eaves
    if stories >= 2:
        box(0.0, 0.0, wall_h * 0.50, length_x + 0.18, width_y + 0.18, 0.16, mid=5)
    box(0.0, 0.0, wall_h - 0.08, length_x + 0.22, width_y + 0.22, 0.18, mid=5)

    # 3. REAL 3D CORNER QUOINS (alternating long/short cut stone blocks on all 4 corners!)
    n_q = max(4, int(wall_h / 0.44))
    qh = (wall_h - 0.30) / n_q
    for sx_s in (-1.0, 1.0):
        for sy_s in (-1.0, 1.0):
            for iq in range(n_q):
                long_x = (iq % 2 == 0)
                qx = 0.44 if long_x else 0.26
                qy = 0.26 if long_x else 0.44
                cz = 0.25 + (iq + 0.5) * qh
                box(
                    sx_s * (length_x * 0.5 - qx * 0.5 + 0.055),
                    sy_s * (width_y * 0.5 - qy * 0.5 + 0.055),
                    cz, qx, qy, qh * 0.88, mid=5
                )

    # 4. Recessed Arched Doorway & Multi-story Windows on front (-Y) and back (+Y) walls
    n_win = max(2, int(length_x / 1.95))
    for side_y in (-1.0, 1.0):
        wy = side_y * (width_y * 0.5)
        for iw in range(n_win):
            wx = -length_x * 0.32 + (length_x * 0.64) * (iw / max(1, n_win - 1))
            # Ground floor: doorway on front middle/left bay, windows elsewhere
            if side_y < 0 and iw == 0:
                # Stone arched doorway with wooden door & stone stoop
                box(wx, wy - 0.04, 0.92, 1.15, 0.16, 1.84, mid=5)
                box(wx, wy - 0.06, 0.88, 0.84, 0.14, 1.66, mid=2)
                box(wx, wy - 0.32, 0.14, 1.35, 0.55, 0.28, mid=5)  # doorstep
            else:
                bm_add_window_assembly(
                    bm, xform, wx, wy, 1.18, 0.66, 0.92, face_normal_y=side_y,
                    mat_stone=5, mat_wood=2, mat_glass=3, mat_shutter=4,
                    arched=(rng.random() < 0.65), shutters=(rng.random() < 0.75)
                )
            # Upper story windows
            if stories >= 2:
                bm_add_window_assembly(
                    bm, xform, wx, wy, wall_h * 0.74, 0.68, 0.96, face_normal_y=side_y,
                    mat_stone=5, mat_wood=2, mat_glass=3, mat_shutter=4,
                    arched=True, shutters=True
                )

    # Side gable wall windows (+X / -X faces)
    xform_side = xform @ Matrix.Rotation(math.pi * 0.5, 4, "Z")
    for side_x in (-1.0, 1.0):
        bm_add_window_assembly(
            bm, xform_side, 0.0, side_x * (length_x * 0.5),
            wall_h * (0.72 if stories >= 2 else 0.52),
            0.66, 0.90, face_normal_y=side_x,
            mat_stone=5, mat_wood=2, mat_glass=3, mat_shutter=4,
            arched=True, shutters=True
        )

    # 5. Optional Timber Balcony / Upper Loggia
    if has_balcony and stories >= 2:
        bz = wall_h * 0.50
        bw = length_x * 0.55
        by = -width_y * 0.5 - 0.48
        box(0.0, by, bz, bw, 0.92, 0.14, mid=2)
        # Corbel brackets
        for bx in (-bw * 0.42, 0.0, bw * 0.42):
            box(bx, by + 0.12, bz - 0.24, 0.14, 0.65, 0.36, mid=2)
        # Wooden balustrade railing
        box(0.0, by - 0.40, bz + 0.68, bw, 0.10, 0.10, mid=2)
        for ib in range(7):
            px = -bw * 0.46 + bw * 0.92 * (ib / 6.0)
            box(px, by - 0.40, bz + 0.35, 0.08, 0.08, 0.66, mid=2)

    # 6. TRUE 3D TERRACOTTA BARREL-TILED ROOF!
    ridge_h = max(1.15, width_y * 0.34)
    bm_add_pitched_tiled_roof(
        bm, Vector((x, y, z_c)), length_x, width_y,
        eave_z=wall_h, ridge_h=ridge_h, overhang=0.38,
        mat_tile=1, mat_wood=2, mat_gable=0, rot_z=rot_z
    )

    # 7. Stone Chimney with terracotta chimney pots
    if has_chimney:
        ch_x = length_x * 0.28 * (1 if rng.random() > 0.5 else -1)
        ch_y = width_y * 0.20
        ch_z = wall_h + ridge_h * 0.72
        box(ch_x, ch_y, ch_z, 0.62, 0.62, 1.45, mid=5)
        box(ch_x, ch_y, ch_z + 0.76, 0.76, 0.76, 0.14, mid=5)
        bm_add_cyl(bm, xform @ Vector((ch_x, ch_y, ch_z + 0.98)), 0.14, 0.11, 0.34, segs=8, mat_idx=1)

    # 8. Optional L-shaped Lower Wing / Courtyard Annex (breaks rectangular box silhouettes!)
    if has_wing:
        wx_len = width_y * 0.85
        wy_wid = length_x * 0.52
        wh = wall_h * 0.62
        off_local = Vector((length_x * 0.5 + wy_wid * 0.42, -width_y * 0.15, 0.0))
        wing_origin = xform @ off_local
        m_wb = Matrix.Translation(wing_origin) @ Matrix.Rotation(rot_z + math.pi * 0.5, 4, "Z")
        bm_add_box(bm, wing_origin + Vector((0, 0, -0.8 + wh * 0.5)), (wx_len, wy_wid, wh + 1.6), mat_idx=0, rot_z=rot_z + math.pi * 0.5)
        bm_add_pitched_tiled_roof(
            bm, wing_origin, wx_len, wy_wid,
            eave_z=wh, ridge_h=max(0.85, wy_wid * 0.32), overhang=0.32,
            mat_tile=1, mat_wood=2, mat_gable=0, rot_z=rot_z + math.pi * 0.5
        )
        bm_add_window_assembly(
            bm, m_wb, 0.0, -wy_wid * 0.5, wh * 0.56, 0.62, 0.82, face_normal_y=-1.0,
            mat_stone=5, mat_wood=2, mat_glass=3, mat_shutter=4, arched=True, shutters=True
        )

    obj = create_mesh_obj(name, bm, col_city, mat_list, smooth=False)
    add_bevel(obj, width=0.02, segments=1)
    return obj


def build_agora_fountain_and_market(col_city, col_props, mats, lights_out, rng):
    """Build central octagonal stone Agora fountain + 4 draped-fabric classical market stalls & cargo props."""
    # 1. Octagonal Classical Stone Fountain in center of Agora Plaza (S=-9.2, T=-2.4)
    fs, ft = -9.2, -2.4
    fx, fy = st_to_xy(fs, ft)
    fz = terrain_height_st(fs, ft, False)
    bm = bmesh.new()
    mat_list = [mats["marble_temple"], mats["water_beauty"], mats["bronze"]]
    bm_add_cyl(bm, (fx, fy, fz - 0.25), 2.35, 2.25, 0.85, segs=8, mat_idx=0)   # stepped base
    bm_add_cyl(bm, (fx, fy, fz + 0.42), 1.85, 1.92, 0.65, segs=8, mat_idx=0)   # outer basin wall
    bm_add_cyl(bm, (fx, fy, fz + 0.62), 1.55, 1.55, 0.16, segs=12, mat_idx=1)  # shimmering water pool
    bm_add_cyl(bm, (fx, fy, fz + 1.10), 0.42, 0.30, 1.35, segs=8, mat_idx=0)   # central pedestal
    bm_add_cyl(bm, (fx, fy, fz + 1.72), 0.78, 0.92, 0.24, segs=12, mat_idx=0)  # upper bowl
    bm_add_cyl(bm, (fx, fy, fz + 2.08), 0.22, 0.08, 0.55, segs=10, mat_idx=2)  # bronze spout finial
    create_mesh_obj("Agora_Fountain", bm, col_city, mat_list, smooth=False)

    # 2. Draped-Canopy Classical Market Stalls around the Agora
    stalls = [
        (-13.2, -1.6, 0.18, "cloth_crimson"),
        (-11.4, -5.6, -0.25, "cloth_indigo"),
        (-5.6,  -5.4, 0.35, "cloth_ochre"),
        (-6.2,   0.8, -0.62, "cloth_crimson"),
    ]
    for idx, (ss, st, rot_st, cloth_k) in enumerate(stalls):
        sx, sy = st_to_xy(ss, st)
        sz = terrain_height_st(ss, st, False)
        rz = st_angle_to_world_yaw(rot_st)
        xf = Matrix.Translation((sx, sy, sz)) @ Matrix.Rotation(rz, 4, "Z")
        bm_s = bmesh.new()
        ml = [mats["wood_warm"], mats[cloth_k], mats["roof_terracotta"], mats["cloth_linen"]]

        # 4 timber corner posts
        for px in (-1.15, 1.15):
            for py in (-0.78, 0.78):
                h_p = 2.25 if py > 0 else 1.88
                bm_add_cyl(bm_s, xf @ Vector((px, py, h_p * 0.5 - 0.15)), 0.075, 0.065, h_p + 0.3, segs=6, mat_idx=0)
        # Wooden counter table + wares (amphorae, baskets, folded linen bolts)
        bm_add_box(bm_s, xf @ Vector((0.0, -0.25, 0.46)), (2.15, 0.82, 0.92), mat_idx=0, rot_z=rz)
        for k in range(4):
            ax = -0.78 + k * 0.52
            bm_add_cyl(bm_s, xf @ Vector((ax, -0.22, 1.15)), 0.13, 0.16, 0.42, segs=8, mat_idx=2)
            bm_add_cyl(bm_s, xf @ Vector((ax, -0.22, 1.42)), 0.10, 0.07, 0.16, segs=8, mat_idx=2)
        # Wooden crate & barrel beside counter
        bm_add_box(bm_s, xf @ Vector((-1.45, -0.35, 0.34)), (0.62, 0.62, 0.68), mat_idx=0, rot_z=rz + 0.25)
        bm_add_cyl(bm_s, xf @ Vector((1.48, -0.28, 0.42)), 0.28, 0.26, 0.84, segs=10, mat_idx=0)

        # Sagging curved fabric awning canopy (subdivided cloth mesh with authentic catenary sag!)
        nx_c, ny_c = 10, 6
        cverts = []
        for iy in range(ny_c + 1):
            vy = -0.95 + 1.90 * (iy / ny_c)
            z_slope = 1.92 + 0.38 * (iy / ny_c)
            row = []
            for ix in range(nx_c + 1):
                vx = -1.32 + 2.64 * (ix / nx_c)
                sag = -0.14 * math.sin(math.pi * (ix / nx_c)) * math.sin(math.pi * (iy / ny_c))
                # Wavy cloth edge valance
                if iy == 0:
                    sag -= 0.22 + 0.05 * math.sin(ix * 2.2)
                row.append(bm_s.verts.new(xf @ Vector((vx, vy, z_slope + sag))))
            cverts.append(row)
        for iy in range(ny_c):
            for ix in range(nx_c):
                f = bm_s.faces.new((cverts[iy][ix], cverts[iy][ix + 1], cverts[iy + 1][ix + 1], cverts[iy + 1][ix]))
                f.material_index = 1
                f.smooth = True

        create_mesh_obj(f"MarketStall_{idx}", bm_s, col_props, ml, smooth=False)

    # 3. Warm Plaza Street Lanterns
    lantern_spots = [(-11.5, 0.2), (-6.2, -2.8), (-2.2, -3.2), (-15.5, -6.0), (-11.0, -9.8)]
    for idx, (ls, lt) in enumerate(lantern_spots):
        lx, ly = st_to_xy(ls, lt)
        lz = terrain_height_st(ls, lt, False)
        bm_l = bmesh.new()
        bm_add_cyl(bm_l, (lx, ly, lz + 0.25), 0.24, 0.18, 0.70, segs=6, mat_idx=0)
        bm_add_cyl(bm_l, (lx, ly, lz + 1.55), 0.055, 0.045, 2.20, segs=8, mat_idx=1)
        bm_add_box(bm_l, (lx, ly, lz + 2.75), (0.28, 0.28, 0.38), mat_idx=2)
        bm_add_cyl(bm_l, (lx, ly, lz + 3.05), 0.24, 0.02, 0.24, segs=6, mat_idx=1)
        create_mesh_obj(f"StreetLantern_{idx}", bm_l, col_props,
                        [mats["limestone_ashlar"], mats["iron"], mats["lantern_glow"]])
        lights_out.append({
            "name": f"street_lantern_{idx}",
            "pos": [round(lx, 3), round(ly, 3), round(lz + 2.8, 3)],
            "color": [1.0, 0.70, 0.28],
            "radius": 8.2,
            "intensity": 1.05,
            "flicker": 0.06,
        })


def build_artisan_forge(col_city, mats, lights_out):
    """Build a heavy stone classical blacksmith & bronze foundry with glowing molten furnace hearth."""
    fs, ft = -18.6, -13.6
    fx, fy = st_to_xy(fs, ft)
    fz = terrain_height_st(fs, ft, False)
    rz = st_angle_to_world_yaw(0.10)
    xf = Matrix.Translation((fx, fy, fz)) @ Matrix.Rotation(rz, 4, "Z")

    ml = [mats["forge_stone"], mats["roof_dark_clay"], mats["wood_dark"], mats["forge_fire"], mats["iron"]]
    bm = bmesh.new()

    def box(cx, cy, cz, sx, sy, sz, mid=0, rx=0.0, rz_l=0.0):
        m = xf @ Matrix.Translation((cx, cy, cz)) @ Euler((rx, 0.0, rz_l), "XYZ").to_matrix().to_4x4() @ Matrix.Diagonal((sx, sy, sz, 1.0))
        ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
        for v in ret["verts"]:
            for f in v.link_faces:
                f.material_index = mid

    # Main heavy stone hall + deep foundation
    box(0.0, 0.0, 0.75, 5.4, 4.2, 4.3, mid=0)
    # Tall tapering stone smelter chimney stack on back corner
    box(-1.6, 1.1, 3.6, 1.65, 1.65, 5.8, mid=0)
    box(-1.6, 1.1, 6.55, 1.96, 1.96, 0.30, mid=0)
    # Glowing molten furnace hearth opening facing front (-Y) right toward camera!
    box(0.35, -2.05, 1.05, 1.95, 0.55, 1.85, mid=0)
    box(0.35, -2.24, 0.92, 1.32, 0.42, 1.30, mid=3)  # blazing orange-gold forge fire!
    # Open glowing coal brazier beside anvil yard
    bm_add_cyl(bm, xf @ Vector((-1.55, -2.95, 0.52)), 0.45, 0.55, 0.55, segs=10, mat_idx=4)
    bm_add_cyl(bm, xf @ Vector((-1.55, -2.95, 0.88)), 0.38, 0.12, 0.35, segs=10, mat_idx=3)
    # Open timber lean-to posts framing the anvil yard
    for px in (-2.2, 2.2):
        box(px, -3.55, 1.15, 0.22, 0.22, 2.5, mid=2)
    box(0.0, -2.95, 2.52, 5.4, 1.55, 0.16, mid=1, rx=0.22)
    # Iron anvil on tree stump
    bm_add_cyl(bm, xf @ Vector((1.45, -3.10, 0.38)), 0.30, 0.26, 0.76, segs=8, mat_idx=2)
    box(1.45, -3.10, 0.88, 0.75, 0.32, 0.28, mid=4)
    # Main pitched terracotta roof
    bm_add_pitched_tiled_roof(
        bm, Vector((fx, fy, fz)), 5.4, 4.2, eave_z=2.90, ridge_h=1.55, overhang=0.36,
        mat_tile=1, mat_wood=2, mat_gable=0, rot_z=rz
    )

    fire_wpos = xf @ Vector((0.1, -2.85, 1.35))
    lights_out.append({
        "name": "artisan_forge_hearth",
        "pos": [round(fire_wpos.x, 3), round(fire_wpos.y, 3), round(fire_wpos.z, 3)],
        "color": [1.0, 0.38, 0.06],
        "radius": 13.0,
        "intensity": 2.05,
        "flicker": 0.28,
    })

    obj = create_mesh_obj("Artisan_Forge", bm, col_city, ml, smooth=False)
    add_bevel(obj, width=0.025, segments=1)
    return obj


def build_city_wall_and_watchtower(col_city, mats, lights_out):
    """Build crenellated limestone curtain wall and corner square watchtower framing the NW ridge."""
    ml = [mats["limestone_ashlar"], mats["roof_sienna"], mats["wood_dark"], mats["window_warm"], mats["bronze"], mats["forge_fire"]]
    bm = bmesh.new()

    # Curtain wall segments along western perimeter from (-27, -6) -> (-26, +6) -> (-23, +16) -> (-17, +21)
    pts_st = [(-27.5, -7.0), (-26.5, 4.5), (-23.2, 14.8), (-16.8, 21.5)]
    for i in range(len(pts_st) - 1):
        s0, t0 = pts_st[i]
        s1, t1 = pts_st[i + 1]
        p0 = Vector((*st_to_xy(s0, t0), terrain_height_st(s0, t0, False)))
        p1 = Vector((*st_to_xy(s1, t1), terrain_height_st(s1, t1, False)))
        dv = p1 - p0
        seg_len = math.hypot(dv.x, dv.y)
        yaw = math.atan2(dv.y, dv.x)
        n_sub = max(5, int(seg_len / 1.45))
        for k in range(n_sub):
            u = (k + 0.5) / n_sub
            sc = s0 + (s1 - s0) * u
            tc = t0 + (t1 - t0) * u
            xc, yc = st_to_xy(sc, tc)
            zc = terrain_height_st(sc, tc, False)
            # Thick stone wall body + parapet + merlon crenellations
            bm_add_box(bm, (xc, yc, zc + 1.15), (seg_len / n_sub + 0.12, 1.15, 4.10), mat_idx=0, rot_z=yaw)
            # Merlon tooth on outer edge
            off_out = Vector((-math.sin(yaw), math.cos(yaw), 0.0)) * 0.42
            bm_add_box(bm, Vector((xc, yc, zc + 3.45)) + off_out, (0.78, 0.36, 0.72), mat_idx=0, rot_z=yaw)

    # Tall Square Defensive Watchtower at corner (-25.8, +5.2)
    ts, tt = -25.8, 5.2
    tx, ty = st_to_xy(ts, tt)
    tz = terrain_height_st(ts, tt, False)
    trz = st_angle_to_world_yaw(0.18)
    xf = Matrix.Translation((tx, ty, tz)) @ Matrix.Rotation(trz, 4, "Z")

    bm_add_box(bm, (tx, ty, tz + 2.75), (3.8, 3.8, 7.6), mat_idx=0, rot_z=trz)
    # Projecting corbeled machicolation gallery near top
    bm_add_box(bm, (tx, ty, tz + 6.45), (4.25, 4.25, 0.55), mat_idx=0, rot_z=trz)
    # Corner crenellated piers & glowing window slits
    for side in (-1.0, 1.0):
        bm_add_box(bm, xf @ Vector((0.0, side * 1.92, 4.55)), (0.48, 0.14, 1.05), mat_idx=3, rot_z=trz)
        bm_add_box(bm, xf @ Vector((side * 1.92, 0.0, 4.55)), (0.14, 0.48, 1.05), mat_idx=3, rot_z=trz)
    # Pyramidal terracotta tower roof
    bm_add_pitched_tiled_roof(
        bm, Vector((tx, ty, tz)), 3.9, 3.9, eave_z=6.72, ridge_h=1.95, overhang=0.40,
        mat_tile=1, mat_wood=2, mat_gable=0, rot_z=trz
    )
    # Signal brazier on wall beside tower
    bs_p = xf @ Vector((2.6, -0.3, 3.65))
    bm_add_cyl(bm, bs_p, 0.34, 0.44, 0.36, segs=10, mat_idx=4)
    bm_add_cyl(bm, bs_p + Vector((0, 0, 0.25)), 0.24, 0.03, 0.36, segs=8, mat_idx=5)
    lights_out.append({
        "name": "watchtower_beacon",
        "pos": [round(bs_p.x, 3), round(bs_p.y, 3), round(bs_p.z + 0.5, 3)],
        "color": [1.0, 0.54, 0.14],
        "radius": 9.5,
        "intensity": 1.25,
        "flicker": 0.24,
    })

    obj = create_mesh_obj("CityWall_Watchtower", bm, col_city, ml, smooth=False)
    add_bevel(obj, width=0.025, segments=1)
    return obj


def build_stone_windmill(col_city, mats):
    """Build iconic Mediterranean stone round tower windmill with timber-and-canvas lattice sails on East Hill."""
    ws, wt = 23.5, 11.5
    wx, wy = st_to_xy(ws, wt)
    wz = terrain_height_st(ws, wt, False)
    rz = st_angle_to_world_yaw(-0.55)  # sails angled attractively toward viewer/sun!
    xf = Matrix.Translation((wx, wy, wz)) @ Matrix.Rotation(rz, 4, "Z")

    ml = [mats["plaster_cream"], mats["limestone_ashlar"], mats["roof_sienna"],
          mats["wood_dark"], mats["cloth_linen"], mats["window_warm"]]
    bm = bmesh.new()

    # Stepped stone circular foundation + slightly tapering plastered stone tower
    bm_add_cyl(bm, (wx, wy, wz - 0.3), 2.85, 2.70, 1.5, segs=18, mat_idx=1)
    bm_add_cyl(bm, (wx, wy, wz + 2.65), 2.35, 1.85, 5.2, segs=20, mat_idx=0)
    bm_add_cyl(bm, (wx, wy, wz + 5.28), 1.98, 1.98, 0.24, segs=20, mat_idx=1)
    # Conical tiled/wooden cap
    bm_add_cyl(bm, (wx, wy, wz + 6.35), 2.15, 0.08, 2.05, segs=16, mat_idx=2)
    # Doorway & warm glowing round mill window
    bm_add_box(bm, xf @ Vector((0.0, -2.22, 0.95)), (0.98, 0.30, 1.75), mat_idx=3, rot_z=rz)
    bm_add_box(bm, xf @ Vector((1.15, -1.78, 3.15)), (0.58, 0.25, 0.78), mat_idx=5, rot_z=rz + 0.5)

    # Sail hub projecting from upper cap + 4 classic Mediterranean lattice timber & cloth sails!
    hub_pos = xf @ Vector((0.0, -2.05, 5.25))
    bm_add_cyl(bm, hub_pos, 0.28, 0.22, 0.95, segs=10, mat_idx=3, rot_euler=(math.pi * 0.5, 0.0, rz))
    hub_tip = xf @ Vector((0.0, -2.48, 5.25))
    for k in range(4):
        ang = k * math.pi * 0.5 + 0.42
        s_xf = Matrix.Translation(hub_tip) @ Matrix.Rotation(rz, 4, "Z") @ Matrix.Rotation(ang, 4, "Y")
        # Main wooden spar
        m_sp = s_xf @ Matrix.Translation((0.0, 0.0, 2.15)) @ Matrix.Diagonal((0.12, 0.10, 4.30, 1.0))
        ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m_sp)
        for v in ret["verts"]:
            for f in v.link_faces:
                f.material_index = 3
        # Canvas sail cloth attached along one side of the lattice frame
        m_cl = s_xf @ Matrix.Translation((0.46, 0.04, 2.45)) @ Matrix.Rotation(0.14, 4, "Z") @ Matrix.Diagonal((0.86, 0.035, 3.25, 1.0))
        ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m_cl)
        for v in ret["verts"]:
            for f in v.link_faces:
                f.material_index = 4
        # Cross wooden battens across sail
        for ib in range(6):
            bz = 1.05 + ib * 0.58
            m_b = s_xf @ Matrix.Translation((0.45, -0.02, bz)) @ Matrix.Diagonal((0.92, 0.055, 0.06, 1.0))
            ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m_b)
            for v in ret["verts"]:
                for f in v.link_faces:
                    f.material_index = 3

    obj = create_mesh_obj("EastHill_Windmill", bm, col_city, ml, smooth=False)
    add_bevel(obj, width=0.02, segments=1)
    return obj


def build_river_quay_and_jetty(col_city, col_props, mats):
    """Build cut-stone riverside quay wall, steps, timber loading pier, wooden crane & moored skiff."""
    # Positioned cleanly on west bank south of the bridge (T = -15 .. -9)
    ml = [mats["bridge_stone"], mats["wood_dark"], mats["wood_warm"], mats["roof_terracotta"], mats["cloth_linen"]]
    bm = bmesh.new()

    # Stone quay embankment wall hugging west riverbank
    for i in range(6):
        tq = -15.2 + i * 1.25
        sq = river_center_s(tq) - river_half_width(tq) + 0.15
        qx, qy = st_to_xy(sq, tq)
        ts, tt = river_tangent_st(tq)
        qrz = st_angle_to_world_yaw(math.atan2(tt, ts))
        bm_add_box(bm, (qx, qy, 0.35), (1.38, 2.30, 2.50), mat_idx=0, rot_z=qrz)
        # Stone mooring bollards along quay lip
        if i % 2 == 0:
            bm_add_cyl(bm, (qx, qy, 1.82), 0.18, 0.15, 0.52, segs=8, mat_idx=0)

    # Weathered timber jetty jutting out into calm river at T = -12.6
    tj = -12.6
    sj = river_center_s(tj) - river_half_width(tj) + 1.65
    jx, jy = st_to_xy(sj, tj)
    ts, tt = river_tangent_st(tj)
    jrz = st_angle_to_world_yaw(math.atan2(-ts, tt))
    jxf = Matrix.Translation((jx, jy, 0.0)) @ Matrix.Rotation(jrz, 4, "Z")

    # Wooden pilings driven into riverbed
    for px in (-1.4, -0.2, 1.0, 2.2):
        for py in (-0.85, 0.85):
            bm_add_cyl(bm, jxf @ Vector((px, py, -0.35)), 0.14, 0.13, 3.0, segs=8, mat_idx=1)
    # Individual timber deck planks
    for ip in range(14):
        px = -1.6 + ip * 0.29
        bm_add_box(bm, jxf @ Vector((px, 0.0, 0.78)), (0.24, 2.15, 0.10), mat_idx=2, rot_z=jrz)
    # Timber cargo crane arm on quay head
    bm_add_cyl(bm, jxf @ Vector((-1.1, 0.3, 2.25)), 0.14, 0.12, 3.1, segs=8, mat_idx=1)
    m_boom = jxf @ Matrix.Translation((-0.2, 0.3, 3.35)) @ Matrix.Rotation(-0.55, 4, "Y") @ Matrix.Diagonal((2.4, 0.14, 0.16, 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m_boom)
    for v in ret["verts"]:
        for f in v.link_faces:
            f.material_index = 2
    # Stacked cargo crates, barrels & amphorae on quay
    bm_add_box(bm, jxf @ Vector((-1.8, -0.95, 1.25)), (0.85, 0.85, 0.85), mat_idx=2, rot_z=jrz + 0.2)
    bm_add_cyl(bm, jxf @ Vector((-0.8, -1.05, 1.25)), 0.32, 0.30, 0.90, segs=10, mat_idx=2)
    bm_add_cyl(bm, jxf @ Vector((-0.2, -1.10, 1.15)), 0.16, 0.19, 0.58, segs=8, mat_idx=3)
    bm_add_cyl(bm, jxf @ Vector((0.25, -0.98, 1.15)), 0.16, 0.19, 0.58, segs=8, mat_idx=3)

    # Moored wooden rowboat gently bobbing beside the jetty (Z=0.12m)
    bx, by = st_to_xy(sj + 1.4, tj - 2.4)
    brz = st_angle_to_world_yaw(math.atan2(tt, ts) + 0.15)
    bxf = Matrix.Translation((bx, by, 0.10)) @ Matrix.Rotation(brz, 4, "Z")
    # Sculpted curved wooden boat hull
    ret_h = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    for v in ret_h["verts"]:
        p = v.co
        p.x *= 1.45
        p.y *= 0.52
        p.z = p.z * 0.36
        if p.z > 0.08:
            p.z = 0.08
            p.x *= 0.88
            p.y *= 0.85
        v.co = bxf @ p
        for f in v.link_faces:
            f.material_index = 1
    bm_add_box(bm, bxf @ Vector((0.0, 0.0, 0.12)), (0.28, 0.82, 0.06), mat_idx=2, rot_z=brz)

    create_mesh_obj("River_Quay_Jetty", bm, col_city, ml, smooth=False)


def build_terrace_retaining_walls(col_city, mats):
    """Build weathered Mediterranean dry-stone retaining walls along East terraces & courtyard gardens."""
    bm = bmesh.new()
    # 3 curved dry-stone agricultural terrace walls on the East hillside
    for tier, s_off in enumerate((5.2, 9.8, 14.2)):
        pts = []
        for k in range(11):
            t = -18.5 + k * 2.9
            s = river_center_s(t) + river_half_width(t) + s_off + 0.8 * math.sin(t * 0.25 + tier)
            # Leave gap for east bridge road
            if -9.2 < t < -4.2 and tier < 2:
                pts.append(None)
            else:
                pts.append((s, t))
        for k in range(len(pts) - 1):
            if pts[k] is None or pts[k + 1] is None:
                continue
            s0, t0 = pts[k]
            s1, t1 = pts[k + 1]
            p0 = Vector((*st_to_xy(s0, t0), terrain_height_st(s0, t0, False)))
            p1 = Vector((*st_to_xy(s1, t1), terrain_height_st(s1, t1, False)))
            mid = (p0 + p1) * 0.5
            seg_len = math.hypot(p1.x - p0.x, p1.y - p0.y)
            yaw = math.atan2(p1.y - p0.y, p1.x - p0.x)
            bm_add_box(bm, (mid.x, mid.y, mid.z + 0.10), (seg_len + 0.15, 0.48, 1.35), mat_idx=0, rot_z=yaw)

    obj = create_mesh_obj("Terrace_StoneWalls", bm, col_city, mats["limestone_ashlar"], smooth=False)
    add_bevel(obj, width=0.02, segments=1)
    return obj


# =============================================================================
# 8. TRUE ORGANIC MULTI-SPECIES VEGETATION (ZERO SPHERE/CONE LOLLIPOPS!)
# =============================================================================
def _add_branch_tube(bm, p0, p1, r0, r1, segs=6, mat_idx=0):
    dv = p1 - p0
    length = dv.length
    if length < 1e-4:
        return
    z_axis = dv.normalized()
    up = Vector((0, 0, 1)) if abs(z_axis.z) < 0.92 else Vector((1, 0, 0))
    x_axis = up.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()
    ring0, ring1 = [], []
    for i in range(segs):
        a = (i / segs) * math.tau
        ca, sa = math.cos(a), math.sin(a)
        off = x_axis * ca + y_axis * sa
        ring0.append(bm.verts.new(p0 + off * r0))
        ring1.append(bm.verts.new(p1 + off * r1))
    for i in range(segs):
        jn = (i + 1) % segs
        f = bm.faces.new((ring0[i], ring0[jn], ring1[jn], ring1[i]))
        f.material_index = mat_idx
        f.smooth = True


def _add_leaf_tuft_cluster(bm, center, radius, rng, mat_idx=1, n_leaves=9):
    """
    Create an airy, ruffled, multi-angled cluster of small diamond/rhombus leaf fronds
    (NOT a sphere! Breaks up light & silhouette into authentic organic foliage texture!).
    """
    for _ in range(n_leaves):
        # Random small offset within cluster
        off = Vector((
            rng.uniform(-radius, radius),
            rng.uniform(-radius, radius),
            rng.uniform(-radius * 0.65, radius * 0.72),
        ))
        if off.length > radius * 1.15:
            off = off.normalized() * radius
        pos = center + off
        lw = rng.uniform(0.24, 0.44) * (radius / 0.75)
        ll = lw * rng.uniform(1.25, 1.85)
        rot = Euler((
            rng.uniform(-0.85, 0.85),
            rng.uniform(-0.85, 0.85),
            rng.uniform(0.0, math.tau),
        ), "XYZ").to_matrix()
        # Slightly folded 3D leaf-sprig quad (catches varied sunlight & AO!)
        v0 = bm.verts.new(pos + rot @ Vector((0.0, -ll * 0.5, 0.0)))
        v1 = bm.verts.new(pos + rot @ Vector(( lw * 0.5, 0.0, lw * 0.14)))
        v2 = bm.verts.new(pos + rot @ Vector((0.0,  ll * 0.5, -lw * 0.08)))
        v3 = bm.verts.new(pos + rot @ Vector((-lw * 0.5, 0.0, lw * 0.14)))
        try:
            f = bm.faces.new((v0, v1, v2, v3))
            f.material_index = mat_idx
        except ValueError:
            pass


def add_olive_or_oak_tree(bm, x, y, z, scale, rng, foliage_mat_idx=1):
    """Gnarled branching Mediterranean olive / oak / stone-pine tree with real limbs & fine leaf sprigs."""
    p0 = Vector((x, y, z - 0.25))
    lean = Vector((rng.uniform(-0.22, 0.22), rng.uniform(-0.22, 0.22), 0.0)) * scale
    p1 = Vector((x, y, z + 0.95 * scale)) + lean * 0.5
    p2 = Vector((x, y, z + 1.85 * scale)) + lean
    _add_branch_tube(bm, p0, p1, 0.24 * scale, 0.19 * scale, segs=6, mat_idx=0)
    _add_branch_tube(bm, p1, p2, 0.19 * scale, 0.14 * scale, segs=6, mat_idx=0)

    n_limbs = rng.randint(4, 6)
    for il in range(n_limbs):
        ang = (il / n_limbs) * math.tau + rng.uniform(-0.35, 0.35)
        limb_len = rng.uniform(1.15, 1.85) * scale
        elev = rng.uniform(0.45, 0.95)
        d = Vector((math.cos(ang), math.sin(ang), elev)).normalized()
        tip = p2 + d * limb_len
        mid = p2 + d * (limb_len * 0.55) + Vector((0, 0, 0.15 * scale))
        _add_branch_tube(bm, p2, mid, 0.12 * scale, 0.075 * scale, segs=5, mat_idx=0)
        _add_branch_tube(bm, mid, tip, 0.075 * scale, 0.04 * scale, segs=5, mat_idx=0)

        # Sub-twigs & lush layered leaf tufts around each branch tip!
        for sub in range(3):
            s_ang = ang + rng.uniform(-0.85, 0.85)
            s_dir = Vector((math.cos(s_ang), math.sin(s_ang), rng.uniform(0.15, 0.70))).normalized()
            twig_tip = mid.lerp(tip, rng.uniform(0.45, 1.0)) + s_dir * (0.65 * scale)
            _add_branch_tube(bm, mid, twig_tip, 0.05 * scale, 0.025 * scale, segs=4, mat_idx=0)
            _add_leaf_tuft_cluster(bm, twig_tip, 0.82 * scale, rng, mat_idx=foliage_mat_idx, n_leaves=18)
        _add_leaf_tuft_cluster(bm, tip + Vector((0, 0, 0.24 * scale)), 0.92 * scale, rng, mat_idx=foliage_mat_idx, n_leaves=20)

    # Crown canopy tufts filling upper forks naturally
    _add_leaf_tuft_cluster(bm, p2 + Vector((0, 0, 1.48 * scale)), 0.96 * scale, rng, mat_idx=foliage_mat_idx, n_leaves=22)


def add_cypress_tree(bm, x, y, z, height, rng, foliage_mat_idx=2):
    """Slender Italian cypress built from stacked feathery irregular frond sprigs (NEVER a cone!)."""
    p0 = Vector((x, y, z - 0.2))
    p_top = Vector((x, y, z + height * 0.92))
    _add_branch_tube(bm, p0, p_top, 0.12, 0.03, segs=5, mat_idx=0)

    n_tiers = int(height * 4.5)
    for it in range(n_tiers):
        u = it / max(1, n_tiers - 1)  # 0 at lower crown, 1 at pointed spire
        cz = z + 0.55 + u * (height - 0.55)
        # Organic flame profile: bulges gently near u=0.25, tapers delicately to wispy spire
        profile = math.sin(math.pow(u, 0.72) * math.pi)
        rad = (0.14 + 0.54 * profile) * (height / 5.4)
        n_fronds = max(4, int(5 + 7 * profile))
        for jf in range(n_fronds):
            ang = (jf / n_fronds) * math.tau + it * 0.75 + rng.uniform(-0.3, 0.3)
            r_j = rad * rng.uniform(0.55, 1.15)
            pos = Vector((x + math.cos(ang) * r_j, y + math.sin(ang) * r_j, cz + rng.uniform(-0.12, 0.14)))
            # Upward-sweeping feathery cypress leaf sprig
            lw = rng.uniform(0.18, 0.34) * (0.65 + 0.5 * profile)
            lh = lw * rng.uniform(1.6, 2.4)
            rot = Euler((0.28 + rng.uniform(-0.2, 0.2), rng.uniform(-0.25, 0.25), ang), "XYZ").to_matrix()
            v0 = bm.verts.new(pos + rot @ Vector((0.0, 0.0, -lh * 0.4)))
            v1 = bm.verts.new(pos + rot @ Vector(( lw * 0.5, 0.06, 0.0)))
            v2 = bm.verts.new(pos + rot @ Vector((0.0, 0.12,  lh * 0.6)))
            v3 = bm.verts.new(pos + rot @ Vector((-lw * 0.5, 0.06, 0.0)))
            try:
                f = bm.faces.new((v0, v1, v2, v3))
                f.material_index = foliage_mat_idx
            except ValueError:
                pass


def build_vegetation(col_wild, col_city_trees, mats, rng, forbidden_zones):
    """Populate realistic olive groves, cypress rows, golden autumn trees, hillside scrub & river reeds."""
    ml = [mats["bark"], mats["foliage_olive"], mats["foliage_cypress"], mats["foliage_autumn"], mats["foliage_pine"]]
    bm_wild = bmesh.new()
    bm_city_t = bmesh.new()

    def is_blocked(s, t, margin=1.0):
        if river_dist_signed(s, t) < 0.8:
            return True
        for (fs, ft, fr) in forbidden_zones:
            if math.hypot(s - fs, t - ft) < (fr + margin):
                return True
        return False

    # 1. Iconic Italian Cypresses flanking the Acropolis Sanctuary, Stairway, Villa & Foreground Road!
    cypress_spots = [
        (-16.2, 16.5, 6.2), (-15.0, 18.8, 5.4), (-4.2, 18.2, 6.0), (-3.0, 16.2, 5.2),
        (-11.2, 7.6, 4.9), (-4.2, 6.2, 5.1),
        (17.8, -1.8, 5.8), (23.6, -2.2, 6.3), (24.5, -5.8, 5.2),
        (19.6, 9.8, 5.5), (27.2, 12.2, 5.0),
        (-21.2, 2.2, 5.4), (-22.6, -15.5, 5.8),
        (16.5, -21.0, 5.6), (18.2, -23.5, 4.9), (26.5, -24.0, 5.8),
    ]
    for (cs, ct, ch) in cypress_spots:
        cx, cy = st_to_xy(cs, ct)
        cz = terrain_height_st(cs, ct)
        add_cypress_tree(bm_city_t, cx, cy, cz, ch, rng, foliage_mat_idx=2)

    # 2. Gnarled Mediterranean Olive & Stone Pine Groves (richly filling all 4 frame quadrants!)
    olive_clusters = [
        # Foreground-left olive grove & road border
        (-31.5, -21.5, 1.35, 4), (-28.0, -24.5, 1.30, 1), (-24.5, -27.5, 1.38, 4),
        (-19.2, -23.8, 1.22, 1), (-15.5, -27.0, 1.32, 3), (-10.2, -23.5, 1.25, 1),
        (-6.8, -27.2, 1.35, 4), (-3.2, -22.2, 1.15, 1), (-29.5, -16.5, 1.30, 3),
        (-26.0, -19.2, 1.18, 1), (-33.0, -8.5, 1.40, 1), (-31.0, 2.0, 1.38, 4),
        # Acropolis hillside flanks & NW forest backdrop
        (-28.0, 12.0, 1.40, 4), (-26.5, 18.5, 1.35, 1), (-22.0, 23.5, 1.45, 4),
        (-14.5, 25.8, 1.30, 1), (-5.5, 25.0, 1.40, 3), (0.8, 22.8, 1.28, 1),
        (2.8, 16.5, 1.18, 1), (3.5, 9.8, 1.12, 1), (2.2, 29.0, 1.35, 4),
        # East bank olive terraces, windmill hillside & lush foreground-right grove!
        (17.2, 16.8, 1.35, 1), (21.5, 18.2, 1.28, 3), (27.8, 17.5, 1.40, 4),
        (29.5, 8.2, 1.35, 1), (28.2, 2.5, 1.25, 1), (27.8, -9.8, 1.32, 4),
        (23.2, -13.5, 1.22, 1), (18.5, -16.8, 1.28, 3), (14.5, -21.5, 1.32, 1),
        (10.2, -25.8, 1.28, 4), (21.5, -23.0, 1.35, 1), (26.5, -19.5, 1.32, 1),
        (30.5, -15.5, 1.38, 3), (31.5, -22.5, 1.40, 4), (23.8, -28.5, 1.35, 1),
        (14.5, -29.0, 1.25, 1), (14.5, 3.2, 1.08, 1), (16.8, 7.5, 1.05, 1),
        # Inner town courtyard olive trees (adds lush life among terracotta roofs!)
        (-13.8, 2.8, 0.92, 1), (-4.2, 1.5, 0.88, 1), (-17.5, -3.2, 0.95, 3),
        (-14.5, -16.2, 1.00, 1),
    ]
    for (os_, ot_, osc, fidx) in olive_clusters:
        if river_dist_signed(os_, ot_) < 1.0:
            continue
        ox, oy = st_to_xy(os_, ot_)
        oz = terrain_height_st(os_, ot_)
        add_olive_or_oak_tree(bm_wild, ox, oy, oz, osc, rng, foliage_mat_idx=fidx)

    # 3. Low Mediterranean Scrub Bushes & Cliff-ledge Shrubs + Riverbank Reeds
    for i in range(115):
        s = rng.uniform(-34.0, 35.0)
        t = rng.uniform(-33.0, 31.0)
        if is_blocked(s, t, margin=0.8):
            continue
        x, y = st_to_xy(s, t)
        z = terrain_height_st(s, t)
        rad = rng.uniform(0.45, 0.92)
        fidx = 1 if (i % 4 != 0) else 4
        _add_leaf_tuft_cluster(bm_wild, Vector((x, y, z + rad * 0.42)), rad, rng, mat_idx=fidx, n_leaves=13)

    # Riverside reed tufts along shallow shorelines
    for i in range(75):
        t = rng.uniform(-32.0, 32.0)
        side = -1.0 if (i % 2 == 0) else 1.0
        s = river_center_s(t) + side * (river_half_width(t) + rng.uniform(-0.55, 0.45))
        if -5.5 < s < 2.5 and -16.5 < t < -6.5:
            continue
        x, y = st_to_xy(s, t)
        z = terrain_height_st(s, t)
        if z < -0.35 or z > 0.75:
            continue
        for b in range(6):
            ang = rng.uniform(0, math.tau)
            bx = x + rng.uniform(-0.32, 0.32)
            by = y + rng.uniform(-0.32, 0.32)
            h_r = rng.uniform(0.45, 0.95)
            lean = Vector((math.cos(ang) * 0.18, math.sin(ang) * 0.18, h_r))
            v0 = bm_wild.verts.new((bx - 0.04, by, z - 0.05))
            v1 = bm_wild.verts.new((bx + 0.04, by, z - 0.05))
            v2 = bm_wild.verts.new(Vector((bx, by, z)) + lean)
            try:
                f = bm_wild.faces.new((v0, v1, v2))
                f.material_index = 1
            except ValueError:
                pass

    create_mesh_obj("Wild_Vegetation", bm_wild, col_wild, ml, smooth=False)
    create_mesh_obj("City_Cypresses", bm_city_t, col_city_trees, ml, smooth=False)


# =============================================================================
# 9. ASSEMBLE THE COMPLETE DIORAMA SCENE
# =============================================================================
def build_diorama_scene(scene):
    rng = random.Random(20260409)

    col_terrain = get_or_create_collection("Col_Terrain")
    col_water = get_or_create_collection("Col_Water")
    col_wild = get_or_create_collection("Col_WildNature")
    col_city = get_or_create_collection("Col_CityArchitecture")
    col_props = get_or_create_collection("Col_CityProps")

    mats = build_materials()
    lights_out = []

    # 1. Sculpted 3D Terrain & River Water
    terrain_obj, water_obj = build_terrain_and_water(col_terrain, col_water, mats)
    build_cliff_and_river_rocks(col_wild, mats, rng)

    # 2. Hero Landmarks: Acropolis Bronze-Domed Sanctuary, Grand Stairway, 3-Arch Stone Bridge
    build_acropolis_sanctuary(col_city, mats, lights_out)
    build_grand_stairway_and_terrace_wall(col_city, mats, lights_out)
    build_stone_arch_bridge(col_city, mats, lights_out)
    build_artisan_forge(col_city, mats, lights_out)
    build_city_wall_and_watchtower(col_city, mats, lights_out)
    build_stone_windmill(col_city, mats)
    build_river_quay_and_jetty(col_city, col_props, mats)
    build_terrace_retaining_walls(col_city, mats)
    build_agora_fountain_and_market(col_city, col_props, mats, lights_out, rng)

    # 3. Tightly-knit Classical Old Town Quarters (varied cross-gable orientations & open Agora heart!)
    # Format: (name, s, t, len_x, wid_y, wall_h, rot_st, wall_mat, roof_mat, balcony, wing, stories)
    buildings = [
        # North-West Old Town block hugging Agora & Acropolis foot (cross-gable variety!)
        ("House_NW_1", -17.8,  3.4, 5.2, 3.8, 3.8,  0.08, "plaster_warm",    "roof_terracotta", True,  True,  2),
        ("House_NW_2", -22.2, -0.6, 4.4, 3.5, 3.4,  1.52, "plaster_ochre",   "roof_sienna",     False, False, 2),
        ("House_NW_3", -17.6, -2.0, 4.8, 3.6, 4.1, -0.06, "plaster_cream",   "roof_terracotta", True,  False, 2),
        ("House_NW_4", -13.0,  3.8, 4.2, 3.3, 3.2,  1.48, "limestone_ashlar","roof_sienna",     False, False, 2),

        # East-of-Agora Merchant Quarter leading to the Stone Bridge!
        ("House_NE_1",  -3.0,  4.4, 4.6, 3.6, 3.8, -0.18, "plaster_warm",    "roof_terracotta", True,  False, 2),
        ("House_NE_2",  -1.8,  0.6, 4.2, 3.3, 3.3,  1.38, "plaster_ochre",   "roof_sienna",     False, True,  2),

        # South Old Town Quarter framing Agora & overlooking the River Quay
        ("House_SW_1", -13.2, -9.8, 5.0, 3.6, 3.8,  0.10, "plaster_warm",    "roof_terracotta", True,  False, 2),
        ("House_SW_2",  -7.4, -9.2, 4.5, 3.4, 3.5,  1.46, "plaster_cream",   "roof_sienna",     True,  False, 2),
        ("House_SW_3",  -4.0,-12.6, 4.8, 3.5, 3.3, -0.32, "limestone_ashlar","roof_terracotta", False, False, 2),
        ("House_SW_4", -11.2,-14.8, 4.4, 3.4, 2.9,  0.18, "plaster_ochre",   "roof_terracotta", False, False, 2),
        ("House_SW_6", -22.8, -6.5, 4.5, 3.4, 3.4,  1.65, "plaster_cream",   "roof_dark_clay",  False, False, 2),
        ("House_SW_7",  -6.8,-16.0, 3.9, 3.1, 2.5, -0.18, "plaster_warm",    "roof_terracotta", False, False, 1),

        # East Bank Hillside Noble Villa, Wine Barn & Foreground Farmhouse overlooking the Bridge!
        ("Villa_East_Main", 20.5, -4.5, 6.0, 4.2, 4.1, -0.28, "plaster_cream",   "roof_terracotta", True, True,  2),
        ("Villa_East_Barn", 25.2, -8.2, 4.2, 3.2, 2.7,  1.28, "limestone_ashlar","roof_sienna",     False, False, 1),
        ("Farm_SouthEast",  20.8,-16.5, 4.4, 3.3, 2.7, -0.38, "plaster_ochre",   "roof_sienna",     False, False, 1),
    ]
    forbidden_zones = [
        (-10.5, 15.2, 8.8),  # Acropolis sanctuary
        (-7.5,   4.5, 3.5),  # Grand stairs
        (-9.2,  -2.4, 5.5),  # Agora plaza
        (-18.6,-13.6, 4.8),  # Forge
        (-25.8,  5.2, 3.5),  # Watchtower
        (23.5,  11.5, 4.2),  # Windmill
        (river_center_s(BRIDGE_T), BRIDGE_T, 7.5),  # Bridge approaches
    ]
    for b in buildings:
        (bname, bs, bt, blx, bwy, bwh, brot, bwm, brm, bbal, bwing, bst) = b
        build_classical_townhouse(
            bname, bs, bt, blx, bwy, bwh, brot, col_city, mats, rng,
            wall_mat_key=bwm, roof_mat_key=brm,
            has_balcony=bbal, has_wing=bwing, stories=bst
        )
        forbidden_zones.append((bs, bt, max(blx, bwy) * 0.65 + 0.8))

    # 4. Organic Multi-Species Mediterranean Vegetation
    build_vegetation(col_wild, col_city, mats, rng, forbidden_zones)

    return {
        "terrain": terrain_obj,
        "water": water_obj,
        "col_water": col_water,
        "col_city": col_city,
        "col_props": col_props,
        "mats": mats,
        "lights": lights_out,
    }


# =============================================================================
# 10. STRICT 2:1 ORTHOGRAPHIC CAMERA, SKY & CYCLES RENDER PIPELINE
# =============================================================================
def setup_camera_and_lighting(scene):
    # Strict 2:1 Orthographic Isometric Camera:
    # Euler XYZ = (60 deg, 0, 45 deg) -> elevation 30 deg above horizon, azimuth 45 deg
    cam_data = bpy.data.cameras.new("IsoCam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = ORTHO_SCALE
    cam_data.clip_start = 1.0
    cam_data.clip_end = 300.0

    cam_obj = bpy.data.objects.new("IsoCam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    rot_euler = Euler((math.radians(60.0), 0.0, math.radians(45.0)), "XYZ")
    cam_obj.rotation_euler = rot_euler
    rot_mat = rot_euler.to_matrix()
    cam_right = rot_mat @ Vector((1, 0, 0))
    cam_up = rot_mat @ Vector((0, 1, 0))
    cam_back = rot_mat @ Vector((0, 0, 1))
    cam_forward = -cam_back

    # Target framed so ENTIRE Acropolis Bronze Dome, lantern & sun orb finial have generous top margin!
    tx, ty = st_to_xy(-0.6, 4.4)
    target = Vector((tx, ty, 3.4))
    cam_obj.location = target + cam_back * CAM_DIST

    # Calibrated Physical Mediterranean Sky (ambient cobalt sky fill) + Warm Golden Sun Lamp!
    world = bpy.data.worlds.new("MediterraneanWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "NISHITA"
    sky.sun_disc = False
    sky.sun_elevation = math.radians(38.0)
    sky.sun_rotation = math.radians(125.0)
    sky.altitude = 180.0
    sky.air_density = 1.15
    sky.dust_density = 1.2
    sky.ozone_density = 1.7
    bg.inputs["Strength"].default_value = 0.085  # Crisp Mediterranean azure ambient bounce in shadows
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Dedicated warm Mediterranean Sun Lamp shining from NW (upper-left) toward SE (lower-right)
    sun_data = bpy.data.lights.new("MedSun", type="SUN")
    sun_data.energy = 5.4
    sun_data.color = (1.0, 0.91, 0.76)
    sun_data.angle = math.radians(1.3)
    sun_obj = bpy.data.objects.new("MedSun", sun_data)
    scene.collection.objects.link(sun_obj)
    sun_dir_world = Vector((0.70, -0.30, -0.65)).normalized()
    sun_obj.rotation_euler = sun_dir_world.to_track_quat("-Z", "Y").to_euler()

    return {
        "cam_obj": cam_obj,
        "cam_pos": [cam_obj.location.x, cam_obj.location.y, cam_obj.location.z],
        "cam_right": [cam_right.x, cam_right.y, cam_right.z],
        "cam_up": [cam_up.x, cam_up.y, cam_up.z],
        "cam_forward": [cam_forward.x, cam_forward.y, cam_forward.z],
        "ortho_scale": ORTHO_SCALE,
    }


def configure_cycles(scene, args):
    w, h = [int(x) for x in args.res.lower().split("x")]
    scene.render.engine = "CYCLES"
    scene.render.resolution_x = w
    scene.render.resolution_y = h
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False

    # Color management (AgX for beauty filmic rendering)
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.view_transform = "Filmic"
    scene.view_settings.exposure = 0.15

    # Cycles CPU vs GPU setup
    prefs = bpy.context.preferences.addons["cycles"].preferences
    if args.gpu:
        gpu_ready = False
        for backend in ("OPTIX", "CUDA", "HIP", "ONEAPI"):
            try:
                prefs.compute_device_type = backend
                prefs.get_devices()
                devs = [d for d in prefs.devices if d.type == backend]
                if devs:
                    for d in prefs.devices:
                        d.use = (d.type == backend)
                    scene.cycles.device = "GPU"
                    gpu_ready = True
                    print(f"[Cycles] GPU enabled via {backend}: {[d.name for d in devs]}")
                    break
            except Exception:
                continue
        if not gpu_ready:
            print("[Cycles] No GPU found, falling back to CPU.")
            scene.cycles.device = "CPU"
    else:
        scene.cycles.device = "CPU"

    scene.cycles.samples = args.samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    scene.cycles.max_bounces = 5
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 3
    scene.cycles.transmission_bounces = 4
    scene.cycles.transparent_max_bounces = 4
    scene.cycles.sample_clamp_direct = 10.0
    scene.cycles.sample_clamp_indirect = 5.0
    scene.cycles.caustics_reflective = False
    scene.cycles.caustics_refractive = False

    # Check if native OpenImageDenoise is compiled into this Blender binary
    has_oidn = False
    try:
        enum_ids = [e.identifier for e in scene.cycles.bl_rna.properties["denoiser"].enum_items]
        if "OPENIMAGEDENOISE" in enum_ids:
            scene.cycles.use_denoising = True
            scene.cycles.denoiser = "OPENIMAGEDENOISE"
            scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
            has_oidn = True
        else:
            scene.cycles.use_denoising = False
    except Exception:
        scene.cycles.use_denoising = False

    print(f"[Cycles] Device={scene.cycles.device} Res={w}x{h} Samples={args.samples} NativeOIDN={has_oidn}")

    # Enable ViewLayer Passes + Shader AOVs
    vl = scene.view_layers[0]
    vl.use_pass_combined = True
    vl.use_pass_normal = True
    vl.use_pass_z = True
    vl.use_pass_ambient_occlusion = True
    # Increase Cycles AO distance slightly for lush architectural contact occlusion
    scene.world.light_settings.distance = 3.2 if hasattr(scene.world, "light_settings") else 3.2

    for aov_name in ("AOV_Albedo", "AOV_Aux", "AOV_Emissive"):
        if aov_name not in [a.name for a in vl.aovs]:
            aov = vl.aovs.add()
            aov.name = aov_name
            aov.type = "COLOR"

    return w, h, has_oidn


def setup_compositor_exr(scene, out_dir, passes_map):
    """Route Render Layer passes into 32-bit float OpenEXR files for exact lossless extraction."""
    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")
    fo = nt.nodes.new("CompositorNodeOutputFile")
    fo.base_path = out_dir
    fo.format.file_format = "OPEN_EXR"
    fo.format.color_depth = "32"
    fo.format.exr_codec = "ZIP"
    fo.file_slots.clear()
    for slot_name, rl_socket in passes_map:
        fo.file_slots.new(slot_name)
        nt.links.new(rl.outputs[rl_socket], fo.inputs[slot_name])
    return nt


# =============================================================================
# 11. NUMPY / PIL POST-PROCESSING: A-TROUS G-BUFFER DENOISER & CHANNEL PACKING
# =============================================================================
def load_exr_np(path, w, h):
    """Load 32-bit float EXR from Blender into top-down (H, W, 4) float32 numpy array."""
    img = bpy.data.images.load(path, check_existing=False)
    arr = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(arr)
    bpy.data.images.remove(img)
    return arr.reshape((h, w, 4))[::-1].copy()


def atrous_guided_denoise(img_rgb, normal_xyz, albedo_rgb, depth_1d, iterations=3,
                          sigma_c=0.45, sigma_n=0.22, sigma_a=0.18, sigma_d=0.65):
    """
    Edge-stopping A-Trous wavelet filter guided by noise-free G-Buffer Normal + Albedo + Depth.
    Eliminates Cycles Monte Carlo noise while preserving 1px brick joints, roof tile ribs & leaf edges!
    """
    cur = img_rgb.astype(np.float32).copy()
    h, w = cur.shape[:2]
    # Normalize luminance scale so sigma_c adapts cleanly
    nrm = normal_xyz.astype(np.float32)
    alb = albedo_rgb.astype(np.float32)
    dep = depth_1d.astype(np.float32)

    offsets = [(-1, -1), (0, -1), (1, -1), (-1, 0), (0, 0), (1, 0), (-1, 1), (0, 1), (1, 1)]
    k_weights = [1/16, 2/16, 1/16, 2/16, 4/16, 2/16, 1/16, 2/16, 1/16]

    for it in range(iterations):
        step = 1 << it
        acc = np.zeros_like(cur)
        wsum = np.zeros((h, w, 1), dtype=np.float32)
        sc = sigma_c * (0.65 ** it)

        # Pad once for fast vectorized shifting
        pad = step
        p_cur = np.pad(cur, ((pad, pad), (pad, pad), (0, 0)), mode="edge")
        p_nrm = np.pad(nrm, ((pad, pad), (pad, pad), (0, 0)), mode="edge")
        p_alb = np.pad(alb, ((pad, pad), (pad, pad), (0, 0)), mode="edge")
        p_dep = np.pad(dep, ((pad, pad), (pad, pad)), mode="edge")

        for (ox, oy), kw in zip(offsets, k_weights):
            sy = pad + oy * step
            sx = pad + ox * step
            c_n = p_cur[sy : sy + h, sx : sx + w]
            n_n = p_nrm[sy : sy + h, sx : sx + w]
            a_n = p_alb[sy : sy + h, sx : sx + w]
            d_n = p_dep[sy : sy + h, sx : sx + w]

            dc = np.sum((cur - c_n) ** 2, axis=-1, keepdims=True)
            dn = np.sum((nrm - n_n) ** 2, axis=-1, keepdims=True)
            da = np.sum((alb - a_n) ** 2, axis=-1, keepdims=True)
            dd = ((dep - d_n) ** 2)[..., None]

            wt = kw * np.exp(
                -dc / (sc * sc + 1e-6)
                -dn / (sigma_n * sigma_n + 1e-6)
                -da / (sigma_a * sigma_a + 1e-6)
                -dd / (sigma_d * sigma_d + 1e-6)
            )
            acc += c_n * wt
            wsum += wt
        cur = acc / np.maximum(wsum, 1e-6)
    return cur


def linear_to_srgb(x):
    x = np.clip(x, 0.0, 1.0)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(np.maximum(x, 1e-7), 1.0 / 2.4) - 0.055)


def aces_filmic(x):
    """Cinematic ACES Filmic tone mapping curve (Narkowicz fit) for beauty reference."""
    x = np.maximum(x, 0.0)
    a, b, c, d, e = 2.51, 0.03, 2.43, 0.59, 0.14
    return np.clip((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0)


def save_rgb_webp(arr_01, path, lossless=False, quality=94):
    u8 = np.clip(np.round(arr_01 * 255.0), 0, 255).astype(np.uint8)
    Image.fromarray(u8, mode="RGB").save(path, format="WEBP", lossless=lossless, quality=quality, method=6)


def build_navigation_and_meta(cam_info, depth_near, depth_far, z_min, z_max, w, h, lights):
    """Export exact 3D river spline passing straight under central bridge arch + street patrol paths."""
    # River navigation spline from foreground T=-34 -> directly under bridge arch (T=-5) -> upstream T=+34
    river_spline = []
    for i in range(49):
        t = -34.0 + 68.0 * (i / 48.0)
        s = river_center_s(t)
        x, y = st_to_xy(s, t)
        river_spline.append([round(x, 3), round(y, 3), round(WATER_Z, 3)])

    # Street citizen patrol paths (Agora loop, Bridge crossing, Quay walk, Acropolis stairs!)
    def st_path_to_3d(pts_st, z_lift=0.0):
        out = []
        for (s, t) in pts_st:
            x, y = st_to_xy(s, t)
            z = terrain_height_st(s, t, False) + z_lift
            out.append([round(x, 3), round(y, 3), round(z, 3)])
        return out

    # Bridge deck path (follows exact camelback bridge curve!)
    t0 = BRIDGE_T
    s0 = river_center_s(t0)
    x0, y0 = st_to_xy(s0, t0)
    ts, tt = river_tangent_st(t0)
    theta_b = math.atan2(-ts, tt)
    rot_z = st_angle_to_world_yaw(theta_b)
    b_xf = Matrix.Translation((x0, y0, 0.0)) @ Matrix.Rotation(rot_z, 4, "Z")
    bridge_path = []
    for lx in (-15.5, -12.0, -8.0, -4.0, 0.0, 4.0, 8.0, 12.0, 15.5):
        u = min(1.0, abs(lx) / 11.8)
        if abs(lx) <= 11.8:
            dz = 4.88 - 1.15 * (u ** 1.75)
        else:
            frac = min(1.0, (abs(lx) - 11.8) / 4.6)
            dz = (4.88 - 1.15) * (1.0 - frac) + 1.85 * frac
        wp = b_xf @ Vector((lx, 0.0, dz))
        bridge_path.append([round(wp.x, 3), round(wp.y, 3), round(wp.z, 3)])

    citizen_paths = [
        {
            "name": "agora_loop",
            "loop": True,
            "points": st_path_to_3d([
                (-11.8, -0.5), (-6.8, -0.4), (-5.2, -3.5), (-8.5, -5.8), (-12.5, -4.2)
            ], 0.05),
        },
        {
            "name": "bridge_crossing",
            "loop": False,
            "pingpong": True,
            "points": bridge_path,
        },
        {
            "name": "grand_stairs",
            "loop": False,
            "pingpong": True,
            "points": st_path_to_3d([
                (-7.2, 0.6), (-7.4, 3.0), (-7.6, 5.4), (-7.8, 7.6), (-8.5, 9.2)
            ], 0.08),
        },
        {
            "name": "quay_road",
            "loop": False,
            "pingpong": True,
            "points": st_path_to_3d([
                (-15.5, -7.2), (-10.5, -6.2), (-5.5, -7.5), (-1.5, -11.5), (-0.5, -14.5)
            ], 0.05),
        },
    ]

    return {
        "resolution": [w, h],
        "camera": {
            "type": "ORTHO_2_1_ISO",
            "pos": [round(v, 5) for v in cam_info["cam_pos"]],
            "right": [round(v, 6) for v in cam_info["cam_right"]],
            "up": [round(v, 6) for v in cam_info["cam_up"]],
            "forward": [round(v, 6) for v in cam_info["cam_forward"]],
            "orthoScaleX": round(cam_info["ortho_scale"], 4),
            "orthoScaleY": round(cam_info["ortho_scale"] * (h / w), 4),
            "depthNear": round(float(depth_near), 5),
            "depthFar": round(float(depth_far), 5),
            "worldZMin": round(float(z_min), 4),
            "worldZMax": round(float(z_max), 4),
            "waterZ": WATER_Z,
        },
        "normalConvention": "World-space unit normal (Blender Z-up right-handed: +X=SE, +Y=NE, +Z=UP) encoded linearly as RGB = N*0.5 + 0.5",
        "depthConvention": "RG16 linear camera distance in meters (R=high byte, G=low byte, NEAREST filter); B=normalized world Z elevation",
        "riverSpline": river_spline,
        "bridgeCenterST": [round(s0, 3), round(t0, 3)],
        "citizenPaths": citizen_paths,
        "cityLights": lights,
    }


# =============================================================================
# 12. MAIN EXECUTION PIPELINE
# =============================================================================
def main():
    t_start = time.time()
    args = parse_args()

    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)
    own_tmp = not bool(args.work_dir)
    tmp_dir = os.path.abspath(args.work_dir) if args.work_dir else tempfile.mkdtemp(prefix="starfire_gbuf_")
    os.makedirs(tmp_dir, exist_ok=True)
    stage = args.stage

    try:
        scene = reset_scene()
        info = build_diorama_scene(scene)
        cam_info = setup_camera_and_lighting(scene)
        w, h, has_oidn = configure_cycles(scene, args)

        if args.save_blend:
            bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out_dir, "poc_scene.blend"))

        guide_npz = os.path.join(tmp_dir, f"guides_{w}x{h}.npz")
        meta_path = os.path.join(out_dir, "scene_meta.json")

        # ---------------------------------------------------------------------
        # STAGE: GBUFFER (PASS 1 Solid G-Buffer + PASS 3 Water Mask + scene_meta.json)
        # ---------------------------------------------------------------------
        if stage in ("all", "gbuffer"):
            print("\n=== PASS 1/4: Rendering Solid G-Buffer (Albedo, Normal, Depth, AO, Aux, Emissive) ===")
            info["water"].hide_render = True
            p1_dir = os.path.join(tmp_dir, "pass1")
            os.makedirs(p1_dir, exist_ok=True)
            setup_compositor_exr(scene, p1_dir, [
                ("normal", "Normal"),
                ("depth", "Depth"),
                ("ao", "AO"),
                ("albedo", "AOV_Albedo"),
                ("aux", "AOV_Aux"),
                ("emissive", "AOV_Emissive"),
            ])
            scene.cycles.max_bounces = 0
            scene.cycles.diffuse_bounces = 0
            scene.cycles.glossy_bounces = 0
            scene.cycles.samples = args.samples if stage == "gbuffer" else max(10, int(args.samples * 0.70))
            t0 = time.time()
            bpy.ops.render.render(write_still=False)
            print(f"Pass 1 done in {time.time() - t0:.1f}s")

            albedo_lin = load_exr_np(os.path.join(p1_dir, "albedo0001.exr"), w, h)[..., :3]
            normal_raw = load_exr_np(os.path.join(p1_dir, "normal0001.exr"), w, h)[..., :3]
            depth_solid = load_exr_np(os.path.join(p1_dir, "depth0001.exr"), w, h)[..., 0]
            ao_raw = load_exr_np(os.path.join(p1_dir, "ao0001.exr"), w, h)[..., :3]
            aux_raw = load_exr_np(os.path.join(p1_dir, "aux0001.exr"), w, h)[..., :3]
            emissive_lin = load_exr_np(os.path.join(p1_dir, "emissive0001.exr"), w, h)[..., :3]

            n_len = np.linalg.norm(normal_raw, axis=-1, keepdims=True)
            normal_unit = np.where(n_len > 1e-5, normal_raw / np.maximum(n_len, 1e-5), np.array([0.0, 0.0, 1.0], dtype=np.float32))

            valid_mask = depth_solid < 500.0
            d_min_val = float(np.min(depth_solid[valid_mask]))
            d_max_val = float(np.max(depth_solid[valid_mask]))
            depth_near = max(1.0, d_min_val - 1.5)
            depth_far = d_max_val + 1.5
            depth_clamped = np.where(valid_mask, depth_solid, depth_far)

            u_grid = (np.arange(w, dtype=np.float32) + 0.5) / w - 0.5
            v_grid = 0.5 - (np.arange(h, dtype=np.float32) + 0.5) / h
            uu, vv = np.meshgrid(u_grid, v_grid)
            ortho_x = cam_info["ortho_scale"]
            ortho_y = ortho_x * (h / w)
            cam_p = cam_info["cam_pos"]
            cam_r = cam_info["cam_right"]
            cam_u = cam_info["cam_up"]
            cam_f = cam_info["cam_forward"]
            world_z = cam_p[2] + (uu * ortho_x) * cam_r[2] + (vv * ortho_y) * cam_u[2] + depth_clamped * cam_f[2]
            z_min = float(np.min(world_z[valid_mask]))
            z_max = float(np.max(world_z[valid_mask]))

            if not has_oidn:
                ao_clean = atrous_guided_denoise(
                    ao_raw, normal_unit, np.clip(albedo_lin, 0.0, 1.0), depth_clamped,
                    iterations=3, sigma_c=0.35, sigma_n=0.22, sigma_a=0.18, sigma_d=0.55
                )
            else:
                ao_clean = ao_raw

            # Save guide arrays for subsequent beauty/wild stages!
            np.savez(guide_npz, normal_unit=normal_unit, albedo_lin=albedo_lin, depth_clamped=depth_clamped)

            # PASS 3: Exact Water Visibility & Vertical Depth Mask (2 samples, 0 bounces)
            print("\n=== PASS 3/4: Rendering Exact Water Coverage & Depth Mask ===")
            info["water"].hide_render = False
            info["water"].data.materials[0] = info["mats"]["water_mask_marker"]
            p3_dir = os.path.join(tmp_dir, "pass3")
            os.makedirs(p3_dir, exist_ok=True)
            setup_compositor_exr(scene, p3_dir, [("water_depth", "Depth"), ("water_id", "AOV_Albedo")])
            scene.cycles.max_bounces = 0
            scene.cycles.diffuse_bounces = 0
            scene.cycles.glossy_bounces = 0
            scene.cycles.samples = 2
            scene.cycles.use_adaptive_sampling = False
            t0 = time.time()
            bpy.ops.render.render(write_still=False)
            print(f"Pass 3 done in {time.time() - t0:.1f}s")

            water_depth_pass = load_exr_np(os.path.join(p3_dir, "water_depth0001.exr"), w, h)[..., 0]
            water_id = load_exr_np(os.path.join(p3_dir, "water_id0001.exr"), w, h)
            is_water = ((water_id[..., 0] > 0.85) & (water_id[..., 2] > 0.85) & (water_id[..., 1] < 0.15))
            depth_gap = depth_clamped - water_depth_pass
            water_cov = np.where(is_water & (depth_gap > 0.01), 1.0, 0.0).astype(np.float32)

            vert_water_depth = np.clip((WATER_Z - world_z) / 2.4, 0.0, 1.0) * water_cov
            shallow_foam = np.clip(1.0 - vert_water_depth * 5.2, 0.0, 1.0) * water_cov
            gx = np.abs(np.diff(water_cov, axis=1, prepend=water_cov[:, :1]))
            gy = np.abs(np.diff(water_cov, axis=0, prepend=water_cov[:1, :]))
            edge_foam = np.clip((gx + gy) * 1.2, 0.0, 1.0)
            for _ in range(2):
                edge_foam = np.maximum(
                    edge_foam,
                    0.72 * np.maximum(
                        np.maximum(np.roll(edge_foam, 1, 0), np.roll(edge_foam, -1, 0)),
                        np.maximum(np.roll(edge_foam, 1, 1), np.roll(edge_foam, -1, 1)),
                    ),
                )
            foam_ch = np.clip(np.maximum(shallow_foam * 0.55, edge_foam * water_cov), 0.0, 1.0)
            water_mask_rgb = np.stack([water_cov, vert_water_depth, foam_ch], axis=-1)

            # Save G-Buffer textures & scene_meta.json
            save_rgb_webp(linear_to_srgb(albedo_lin), os.path.join(out_dir, "albedo.webp"), lossless=False, quality=95)
            ao_gray = np.clip(np.mean(ao_clean, axis=-1, keepdims=True), 0.0, 1.0)
            save_rgb_webp(np.repeat(ao_gray, 3, axis=-1), os.path.join(out_dir, "ao.webp"), lossless=False, quality=94)
            save_rgb_webp(np.clip(normal_unit * 0.5 + 0.5, 0.0, 1.0), os.path.join(out_dir, "normal.webp"), lossless=True)

            d_norm = np.clip((depth_clamped - depth_near) / max(1e-4, depth_far - depth_near), 0.0, 1.0)
            q16 = np.round(d_norm * 65535.0).astype(np.uint32)
            depth_rgb = np.stack([
                ((q16 >> 8) & 0xFF).astype(np.uint8),
                (q16 & 0xFF).astype(np.uint8),
                np.round(np.clip((world_z - z_min) / max(1e-4, z_max - z_min), 0.0, 1.0) * 255.0).astype(np.uint8),
            ], axis=-1)
            Image.fromarray(depth_rgb, mode="RGB").save(os.path.join(out_dir, "depth.png"), format="PNG", compress_level=6)

            save_rgb_webp(np.clip(aux_raw, 0.0, 1.0), os.path.join(out_dir, "material_aux.webp"), lossless=True)
            save_rgb_webp(linear_to_srgb(np.clip(emissive_lin, 0.0, 1.0)), os.path.join(out_dir, "emissive.webp"), lossless=False, quality=94)
            save_rgb_webp(np.clip(water_mask_rgb, 0.0, 1.0), os.path.join(out_dir, "water_mask.webp"), lossless=True)

            meta = build_navigation_and_meta(cam_info, depth_near, depth_far, z_min, z_max, w, h, info["lights"])
            meta["hasWildMorph"] = os.path.exists(os.path.join(out_dir, "wild_albedo.webp"))
            meta["depthStats"] = {"rawMin": round(d_min_val, 4), "rawMax": round(d_max_val, 4)}
            with open(meta_path, "w", encoding="utf-8") as fp:
                json.dump(meta, fp, indent=2)
        else:
            # Load cached G-Buffer guides for edge-stopping denoising!
            if os.path.exists(guide_npz):
                gd = np.load(guide_npz)
                normal_unit = gd["normal_unit"]
                albedo_lin = gd["albedo_lin"]
                depth_clamped = gd["depth_clamped"]
            else:
                normal_unit = np.zeros((h, w, 3), dtype=np.float32)
                normal_unit[..., 2] = 1.0
                albedo_lin = np.full((h, w, 3), 0.5, dtype=np.float32)
                depth_clamped = np.full((h, w), 80.0, dtype=np.float32)

        # ---------------------------------------------------------------------
        # STAGE: BEAUTY (PASS 2 Full Cycles GI Reference With Refractive Water!)
        # ---------------------------------------------------------------------
        if stage in ("all", "beauty"):
            print("\n=== PASS 2/4: Rendering Full Cycles Ray-Traced Beauty Reference (With Water) ===")
            info["water"].hide_render = False
            info["water"].data.materials[0] = info["mats"]["water_beauty"]
            p2_dir = os.path.join(tmp_dir, "pass2")
            os.makedirs(p2_dir, exist_ok=True)
            setup_compositor_exr(scene, p2_dir, [("beauty", "Image")])
            scene.cycles.max_bounces = 3
            scene.cycles.diffuse_bounces = 2
            scene.cycles.glossy_bounces = 2
            scene.cycles.transmission_bounces = 2
            scene.cycles.use_adaptive_sampling = True
            scene.cycles.samples = args.samples
            t0 = time.time()
            bpy.ops.render.render(write_still=False)
            print(f"Pass 2 done in {time.time() - t0:.1f}s")

            beauty_lin = load_exr_np(os.path.join(p2_dir, "beauty0001.exr"), w, h)[..., :3]
            if not has_oidn:
                beauty_lin = atrous_guided_denoise(
                    beauty_lin, normal_unit, np.clip(albedo_lin, 0.0, 1.0), depth_clamped,
                    iterations=3, sigma_c=0.36, sigma_n=0.20, sigma_a=0.16, sigma_d=0.55
                )
            lum_b = 0.2126 * beauty_lin[..., 0] + 0.7152 * beauty_lin[..., 1] + 0.0722 * beauty_lin[..., 2]
            print(f"[Exposure] Beauty linear luminance p50={np.percentile(lum_b,50):.3f}, p95={np.percentile(lum_b,95):.3f}, p99={np.percentile(lum_b,99):.3f}")
            beauty_srgb = linear_to_srgb(aces_filmic(beauty_lin * 1.48))
            save_rgb_webp(beauty_srgb, os.path.join(out_dir, "beauty.webp"), lossless=False, quality=95)

        # ---------------------------------------------------------------------
        # STAGE: WILD (PASS 4 Bonus 0-Seam Wilderness Morph Pass!)
        # ---------------------------------------------------------------------
        if (stage == "wild") or (stage == "all" and not args.skip_wild):
            print("\n=== PASS 4/4 (Bonus): Rendering 0-Seam Wilderness Morph Pass ===")
            info["water"].hide_render = True
            info["col_city"].hide_render = True
            info["col_props"].hide_render = True
            p4_dir = os.path.join(tmp_dir, "pass4")
            os.makedirs(p4_dir, exist_ok=True)
            setup_compositor_exr(scene, p4_dir, [
                ("wild_albedo", "AOV_Albedo"),
                ("wild_normal", "Normal"),
                ("wild_ao", "AO"),
            ])
            scene.cycles.max_bounces = 0
            scene.cycles.diffuse_bounces = 0
            scene.cycles.glossy_bounces = 0
            scene.cycles.samples = args.samples if stage == "wild" else max(8, args.samples // 3)
            scene.cycles.use_adaptive_sampling = True
            t0 = time.time()
            bpy.ops.render.render(write_still=False)
            print(f"Pass 4 done in {time.time() - t0:.1f}s")

            w_alb = load_exr_np(os.path.join(p4_dir, "wild_albedo0001.exr"), w, h)[..., :3]
            w_nrm = load_exr_np(os.path.join(p4_dir, "wild_normal0001.exr"), w, h)[..., :3]
            w_ao = load_exr_np(os.path.join(p4_dir, "wild_ao0001.exr"), w, h)[..., :3]
            wn_len = np.linalg.norm(w_nrm, axis=-1, keepdims=True)
            w_nrm_u = np.where(wn_len > 1e-5, w_nrm / np.maximum(wn_len, 1e-5), np.array([0.0, 0.0, 1.0], dtype=np.float32))
            if not has_oidn:
                w_ao = atrous_guided_denoise(w_ao, w_nrm_u, np.clip(w_alb, 0, 1), depth_clamped, iterations=2)
            save_rgb_webp(linear_to_srgb(w_alb), os.path.join(out_dir, "wild_albedo.webp"), lossless=False, quality=93)
            save_rgb_webp(np.clip(w_nrm_u * 0.5 + 0.5, 0.0, 1.0), os.path.join(out_dir, "wild_normal.webp"), lossless=True)
            save_rgb_webp(np.clip(w_ao, 0.0, 1.0), os.path.join(out_dir, "wild_ao.webp"), lossless=False, quality=92)
            # Mark hasWildMorph = true inside scene_meta.json!
            if os.path.exists(meta_path):
                with open(meta_path, "r", encoding="utf-8") as fp:
                    meta = json.load(fp)
                meta["hasWildMorph"] = True
                with open(meta_path, "w", encoding="utf-8") as fp:
                    json.dump(meta, fp, indent=2)

        print(f"\nSTAGE '{stage}' COMPLETE in {time.time() - t_start:.1f}s -> {out_dir}")
        for fn in sorted(os.listdir(out_dir)):
            sz = os.path.getsize(os.path.join(out_dir, fn))
            print(f"  - {fn:20s}  {sz/1024:7.1f} KB")

    finally:
        if own_tmp:
            shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
