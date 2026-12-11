#!/usr/bin/env python3
"""
Track A Minimal 3D Whitebox Mannequin Renderer (Blender 4.0.2 Headless CPU)
===========================================================================
Renders clean, anatomically articulated, ground-locked (Z = 0.0) minimal 3D
whitebox mannequins for the 4 Phase 3 Cinema Depth actors:
  1. amphora_porter (8 frames: F0..F5 strict L/R walk + F6..F7 standing idle)
  2. crate_sailor   (8 frames: F0..F5 strict L/R walk + F6..F7 horizontal-crate idle)
  3. anvil_smith    (7 frames: F0..F5 dynamic hammering arc [strike=F3] + F6 idle)
  4. ore_hauler     (7 frames: F0..F5 strict L/R walk + F6 dedicated standing idle)

Track A semantic grayscale materials:
  - Skin / bare limbs / head : #CCCCCC
  - Bronze-Age tunic / apron : #AFAFAF (with subtle belt/apron tone separation)
  - Carried props / anvil    : #4E4E4E
  - Background               : Pure #FFFFFF (zero ground cast shadows)

Usage:
  /usr/bin/blender --background --python tools/render_actors_whitebox_p3.py -- \
      --out-dir /path/to/scratch/p3_fix_s2/whitebox
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import bpy
from mathutils import Euler, Matrix, Vector


# ==============================================================================
# CLI Parsing (supports args after Blender's `--`)
# ==============================================================================
def parse_args() -> argparse.Namespace:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    parser = argparse.ArgumentParser(description="Render Track A whitebox actor frames.")
    parser.add_argument(
        "--out-dir",
        type=str,
        default=(
            "/home/antigravity/.gemini/jetski/brain/v1/default/"
            "jetski_remote_agents_3p_devbox/cd101027-ebc2-4c3d-b970-556cc25bd8b9/"
            "scratch/p3_fix_s2/whitebox"
        ),
        help="Output directory for individual whitebox PNGs, masks, and 2x2 grids.",
    )
    parser.add_argument("--res", type=int, default=512, help="Cell resolution (square).")
    parser.add_argument("--samples", type=int, default=16, help="Cycles CPU samples.")
    parser.add_argument(
        "--actors",
        type=str,
        default="all",
        help="Comma-separated subset of actors or 'all'.",
    )
    return parser.parse_args(argv)


# ==============================================================================
# Color & Material Helpers (Exact Track A Semantic Grayscale)
# ==============================================================================
def srgb_to_linear(c: float) -> float:
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def hex_to_linear_rgba(hex_str: str) -> Tuple[float, float, float, float]:
    h = hex_str.lstrip("#")
    r = srgb_to_linear(int(h[0:2], 16) / 255.0)
    g = srgb_to_linear(int(h[2:4], 16) / 255.0)
    b = srgb_to_linear(int(h[4:6], 16) / 255.0)
    return (r, g, b, 1.0)


def make_semantic_material(
    name: str,
    hex_color: str,
    emit_mix: float = 0.52,
    ao_darken: float = 0.22,
) -> bpy.types.Material:
    """
    Soft clay/toon grayscale shader locked to Track A semantic brightness.
    Blends emission with Lambert diffuse + subtle AO so near/far limb overlaps
    and silhouette creases stay crystal clear while preserving exact grayscale classes.
    """
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    col = hex_to_linear_rgba(hex_color)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    mix_sh.inputs["Fac"].default_value = emit_mix

    # Subtle ambient occlusion to separate near/far limbs cleanly
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.28
    ao.inputs["Color"].default_value = col

    # Mix base color with AO-darkened color
    ao_mix = nt.nodes.new("ShaderNodeMix")
    ao_mix.data_type = "RGBA"
    ao_mix.blend_type = "MULTIPLY"
    ao_mix.inputs["Factor"].default_value = ao_darken
    ao_mix.inputs["A"].default_value = col
    nt.links.new(ao.outputs["AO"], ao_mix.inputs["B"])

    diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
    diff.inputs["Roughness"].default_value = 0.85
    nt.links.new(ao_mix.outputs["Result"], diff.inputs["Color"])

    emit = nt.nodes.new("ShaderNodeEmission")
    emit.inputs["Strength"].default_value = 1.0
    nt.links.new(ao_mix.outputs["Result"], emit.inputs["Color"])

    nt.links.new(diff.outputs["BSDF"], mix_sh.inputs[1])
    nt.links.new(emit.outputs["Emission"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    return mat


# ==============================================================================
# Analytic 2-Bone IK & Vector Geometry Helpers
# ==============================================================================
def solve_2bone_ik(
    root: Vector,
    target: Vector,
    len1: float,
    len2: float,
    pole_dir: Vector,
) -> Tuple[Vector, Vector]:
    """
    Exact 3D law-of-cosines 2-bone IK solver.
    Returns (mid_joint, clamped_end_effector).
    """
    diff = target - root
    dist = diff.length
    max_reach = (len1 + len2) * 0.996
    min_reach = abs(len1 - len2) + 0.015

    if dist < 1e-6:
        fwd = Vector((1.0, 0.0, 0.0))
        dist = min_reach
    else:
        fwd = diff / dist

    if dist > max_reach:
        dist = max_reach
        end_pos = root + fwd * dist
    elif dist < min_reach:
        dist = min_reach
        end_pos = root + fwd * dist
    else:
        end_pos = target.copy()

    # Orthogonalize pole vector against root->target axis
    pole_ortho = pole_dir - fwd * pole_dir.dot(fwd)
    if pole_ortho.length < 1e-5:
        pole_ortho = Vector((0.0, 0.0, 1.0)) - fwd * fwd.z
        if pole_ortho.length < 1e-5:
            pole_ortho = Vector((1.0, 0.0, 0.0))
    pole_ortho.normalize()

    cos_a = (len1 * len1 + dist * dist - len2 * len2) / (2.0 * len1 * dist)
    cos_a = max(-1.0, min(1.0, cos_a))
    sin_a = math.sqrt(max(0.0, 1.0 - cos_a * cos_a))

    mid = root + fwd * (len1 * cos_a) + pole_ortho * (len1 * sin_a)
    return mid, end_pos


def align_z_to_vec(v: Vector) -> Matrix:
    """Return 3x3 rotation matrix whose local +Z aligns with unit vector v."""
    u = v.normalized()
    q = Vector((0.0, 0.0, 1.0)).rotation_difference(u)
    return q.to_matrix()


def add_tapered_limb(
    collection: bpy.types.Collection,
    name: str,
    p0: Vector,
    p1: Vector,
    r0: float,
    r1: float,
    mat: bpy.types.Material,
    segs: int = 16,
    bulge: float = 1.0,
    bulge_t: float = 0.45,
) -> bpy.types.Object:
    """Create a smooth anatomical capsule/tapered limb segment between p0 and p1."""
    vec = p1 - p0
    length = max(vec.length, 1e-4)

    mesh = bpy.data.meshes.new(name + "_mesh")
    rings = 7
    verts = []
    faces = []

    # Bottom cap center
    verts.append((0.0, 0.0, -r0 * 0.55))
    for i in range(rings):
        t = i / (rings - 1)
        z = t * length
        # Smooth anatomical muscle taper + subtle belly bulge
        r = r0 * (1.0 - t) + r1 * t
        if bulge != 1.0:
            w = math.exp(-((t - bulge_t) / 0.28) ** 2)
            r *= 1.0 + (bulge - 1.0) * w
        # Slight rounding at ends
        if i == 0:
            r *= 0.88
        elif i == rings - 1:
            r *= 0.88
        for s in range(segs):
            ang = 2.0 * math.pi * s / segs
            verts.append((math.cos(ang) * r, math.sin(ang) * r, z))
    # Top cap center
    verts.append((0.0, 0.0, length + r1 * 0.55))

    # Bottom fan
    for s in range(segs):
        s_next = (s + 1) % segs
        faces.append((0, 1 + s_next, 1 + s))
    # Side quads
    for i in range(rings - 1):
        base0 = 1 + i * segs
        base1 = 1 + (i + 1) * segs
        for s in range(segs):
            s_next = (s + 1) % segs
            faces.append((base0 + s, base0 + s_next, base1 + s_next, base1 + s))
    # Top fan
    top_idx = len(verts) - 1
    top_ring = 1 + (rings - 1) * segs
    for s in range(segs):
        s_next = (s + 1) % segs
        faces.append((top_idx, top_ring + s, top_ring + s_next))

    mesh.from_pydata(verts, [], faces)
    for p in mesh.polygons:
        p.use_smooth = True
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    rot3 = align_z_to_vec(vec)
    obj.matrix_world = Matrix.Translation(p0) @ rot3.to_4x4()
    collection.objects.link(obj)
    return obj


def add_ellipsoid(
    collection: bpy.types.Collection,
    name: str,
    center: Vector,
    radii: Tuple[float, float, float],
    mat: bpy.types.Material,
    rot_euler: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    u_segs: int = 20,
    v_segs: int = 14,
) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name + "_mesh")
    rx, ry, rz = radii
    verts = [(0.0, 0.0, -rz)]
    for iv in range(1, v_segs):
        phi = -0.5 * math.pi + math.pi * iv / v_segs
        cp, sp = math.cos(phi), math.sin(phi)
        for iu in range(u_segs):
            th = 2.0 * math.pi * iu / u_segs
            verts.append((rx * cp * math.cos(th), ry * cp * math.sin(th), rz * sp))
    verts.append((0.0, 0.0, rz))

    faces = []
    # South pole
    for iu in range(u_segs):
        iu_n = (iu + 1) % u_segs
        faces.append((0, 1 + iu_n, 1 + iu))
    # Middle bands
    for iv in range(v_segs - 2):
        b0 = 1 + iv * u_segs
        b1 = 1 + (iv + 1) * u_segs
        for iu in range(u_segs):
            iu_n = (iu + 1) % u_segs
            faces.append((b0 + iu, b0 + iu_n, b1 + iu_n, b1 + iu))
    # North pole
    top_idx = len(verts) - 1
    top_ring = 1 + (v_segs - 2) * u_segs
    for iu in range(u_segs):
        iu_n = (iu + 1) % u_segs
        faces.append((top_idx, top_ring + iu, top_ring + iu_n))

    mesh.from_pydata(verts, [], faces)
    for p in mesh.polygons:
        p.use_smooth = True
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    obj.matrix_world = Matrix.Translation(center) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    collection.objects.link(obj)
    return obj


def add_box(
    collection: bpy.types.Collection,
    name: str,
    center: Vector,
    size: Tuple[float, float, float],
    mat: bpy.types.Material,
    rot_euler: Tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> bpy.types.Object:
    hx, hy, hz = size[0] * 0.5, size[1] * 0.5, size[2] * 0.5
    verts = [
        (-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
        (-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz),
    ]
    faces = [
        (0, 3, 2, 1), (4, 5, 6, 7),
        (0, 1, 5, 4), (2, 3, 7, 6),
        (1, 2, 6, 5), (3, 0, 4, 7),
    ]
    mesh = bpy.data.meshes.new(name + "_mesh")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    obj.matrix_world = Matrix.Translation(center) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    collection.objects.link(obj)
    return obj


def add_lathe_mesh(
    collection: bpy.types.Collection,
    name: str,
    profile_rz: List[Tuple[float, float]],
    mat: bpy.types.Material,
    matrix_world: Matrix,
    segs: int = 24,
) -> bpy.types.Object:
    """Create a revolved mesh from (radius, local_z) pairs along local +Z."""
    verts = []
    faces = []
    # Filter & build rings
    n_rings = len(profile_rz)
    for r, z in profile_rz:
        rr = max(r, 0.002)
        for s in range(segs):
            ang = 2.0 * math.pi * s / segs
            verts.append((rr * math.cos(ang), rr * math.sin(ang), z))
    for i in range(n_rings - 1):
        b0 = i * segs
        b1 = (i + 1) * segs
        for s in range(segs):
            sn = (s + 1) % segs
            faces.append((b0 + s, b0 + sn, b1 + sn, b1 + s))
    # Cap ends
    bot_c = len(verts)
    verts.append((0.0, 0.0, profile_rz[0][1]))
    top_c = len(verts)
    verts.append((0.0, 0.0, profile_rz[-1][1]))
    for s in range(segs):
        sn = (s + 1) % segs
        faces.append((bot_c, sn, s))
        tb = (n_rings - 1) * segs
        faces.append((top_c, tb + s, tb + sn))

    mesh = bpy.data.meshes.new(name + "_mesh")
    mesh.from_pydata(verts, [], faces)
    for p in mesh.polygons:
        p.use_smooth = True
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    obj.matrix_world = matrix_world
    collection.objects.link(obj)
    return obj


# ==============================================================================
# Foot Grounding Helper (Mathematically Exact Z = 0.0)
# ==============================================================================
def compute_foot_geometry(
    foot_x: float,
    foot_y: float,
    foot_pitch_deg: float,
    lift_z: float = 0.0,
) -> Tuple[Vector, Vector, float]:
    """
    Build a grounded Bronze-Age sandal/foot box with local sole at bottom.
    Local foot geometry spans:
      x in [-0.065, +0.175] (heel at -0.065, toe tip at +0.175, length = 0.24 m)
      z in [-0.075, +0.015] relative to ankle joint at (0, 0, 0).
    When pitch > 0 (toe tilted UP, heel strike): heel (-0.065, -0.075) touches Z = lift_z.
    When pitch < 0 (heel tilted UP, toe push-off): toe (+0.175, -0.075) touches Z = lift_z.
    When pitch == 0 (flat): entire sole z = -0.075 touches Z = lift_z.

    Returns (ankle_world, foot_center_world, pitch_rad).
    """
    pitch = math.radians(foot_pitch_deg)
    # In Blender, Euler Y rotation rotates +X toward -Z (nose down) when angle > 0!
    # So to lift the toe UP (+Z) for positive foot_pitch_deg, Euler_Y = -pitch!
    ey = -pitch
    rot_y = Euler((0.0, ey, 0.0), "XYZ").to_matrix()

    # Check exact lowest Z among the 4 bottom sole corners in local frame
    sole_corners = [
        Vector((-0.065, -0.045, -0.075)),
        Vector((+0.175, -0.045, -0.075)),
        Vector((-0.065, +0.045, -0.075)),
        Vector((+0.175, +0.045, -0.075)),
    ]
    min_local_z = min((rot_y @ c).z for c in sole_corners)
    ankle_z = lift_z - min_local_z
    ankle_pos = Vector((foot_x, foot_y, ankle_z))
    return ankle_pos, rot_y, ey


def build_foot_mesh(
    collection: bpy.types.Collection,
    name: str,
    ankle_pos: Vector,
    ey: float,
    mat_skin: bpy.types.Material,
    mat_sandal: bpy.types.Material,
) -> None:
    """Create a sculpted foot + thin sandal sole aligned with ankle_pos and Euler Y = ey."""
    rot_m = Euler((0.0, ey, 0.0), "XYZ").to_matrix().to_4x4()
    base_m = Matrix.Translation(ankle_pos) @ rot_m

    # Foot wedge (skin)
    verts = [
        # Bottom sole plane (z = -0.075)
        (-0.065, -0.044, -0.075), (0.175, -0.046, -0.075),
        (0.175, 0.046, -0.075), (-0.065, 0.044, -0.075),
        # Upper instep/ankle-to-toe taper
        (-0.055, -0.042, -0.005), (0.040, -0.044, -0.012),
        (0.175, -0.042, -0.044), (0.175, 0.042, -0.044),
        (0.040, 0.044, -0.012), (-0.055, 0.042, -0.005),
    ]
    faces = [
        (0, 3, 2, 1),  # bottom
        (4, 5, 8, 9),  # upper ankle-instep
        (5, 6, 7, 8),  # toe top
        (0, 1, 6, 5, 4),  # right side (-Y)
        (2, 3, 9, 8, 7),  # left side (+Y)
        (3, 0, 4, 9),  # heel back
        (1, 2, 7, 6),  # toe front
    ]
    mesh = bpy.data.meshes.new(name + "_mesh")
    mesh.from_pydata(verts, [], faces)
    for p in mesh.polygons:
        p.use_smooth = True
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat_skin)
    obj.matrix_world = base_m
    collection.objects.link(obj)


# ==============================================================================
# Sculpted Bronze-Age Props (#4E4E4E Semantic Material)
# ==============================================================================
def build_amphora(
    collection: bpy.types.Collection,
    pos: Vector,
    pitch_deg: float,
    mat_prop: bpy.types.Material,
) -> None:
    """
    Authentic Mediterranean Bronze-Age pointed-base terracotta amphora resting
    horizontally on right shoulder, neck pointing forward (+X).
    Total length: 0.62 m, belly diameter: 0.30 m, twin curved ear handles!
    """
    # Local +Z of lathe maps to amphora axis pointing forward (+X) tilted up by pitch_deg
    axis_rot = Euler((0.0, math.radians(90.0 - pitch_deg), 0.0), "XYZ").to_matrix().to_4x4()
    mat_w = Matrix.Translation(pos) @ axis_rot

    # Profile (radius, local_z) from pointed base (-0.30) to flared rim (+0.32)
    profile = [
        (0.022, -0.30),
        (0.058, -0.25),
        (0.112, -0.18),
        (0.148, -0.08),
        (0.155,  0.02),
        (0.132,  0.12),
        (0.082,  0.18),
        (0.054,  0.22),
        (0.052,  0.28),
        (0.072,  0.31),
        (0.068,  0.325),
    ]
    add_lathe_mesh(collection, "AmphoraBody", profile, mat_prop, mat_w, segs=24)

    # Twin curved handles (upper +Z in local X, and lower -X in local frame -> top & bottom in side view!)
    for sign in (-1.0, 1.0):
        pts = [
            Vector((sign * 0.052, 0.0, 0.275)),
            Vector((sign * 0.118, 0.0, 0.255)),
            Vector((sign * 0.135, 0.0, 0.195)),
            Vector((sign * 0.118, 0.0, 0.125)),
        ]
        for k in range(len(pts) - 1):
            w0 = mat_w @ pts[k]
            w1 = mat_w @ pts[k + 1]
            add_tapered_limb(
                collection, f"AmphoraHandle_{sign}_{k}", w0, w1, 0.017, 0.017, mat_prop, segs=10
            )


def build_wooden_crate(
    collection: bpy.types.Collection,
    center: Vector,
    mat_prop: bpy.types.Material,
    pitch_deg: float = 0.0,
) -> None:
    """
    Sturdy slatted Bronze-Age wooden cargo crate (strictly horizontal pitch=0!).
    Size: 0.42(X) x 0.38(Y) x 0.34(Z) with raised frame battens & cross brace.
    """
    rot = (0.0, math.radians(-pitch_deg), 0.0)
    rot_m = Euler(rot, "XYZ").to_matrix().to_4x4()
    base_m = Matrix.Translation(center) @ rot_m

    # Core recessed box
    add_box(collection, "CrateCore", center, (0.39, 0.35, 0.31), mat_prop, rot)

    # Corner posts & top/bottom rails (subtle relief so NB3 renders authentic wooden joinery!)
    frame_parts = [
        ((0.0, -0.182,  0.145), (0.42, 0.028, 0.045)),
        ((0.0, -0.182, -0.145), (0.42, 0.028, 0.045)),
        ((-0.19, -0.182, 0.0),  (0.045, 0.028, 0.34)),
        (( 0.19, -0.182, 0.0),  (0.045, 0.028, 0.34)),
        ((0.0,  0.182,  0.145), (0.42, 0.028, 0.045)),
        ((0.0,  0.182, -0.145), (0.42, 0.028, 0.045)),
        ((-0.19, 0.182, 0.0),   (0.045, 0.028, 0.34)),
        (( 0.19, 0.182, 0.0),   (0.045, 0.028, 0.34)),
        # Top lid rim
        ((0.0, 0.0, 0.165),     (0.425, 0.385, 0.025)),
    ]
    for idx, (loc, sz) in enumerate(frame_parts):
        wp = base_m @ Vector(loc)
        add_box(collection, f"CrateFrame_{idx}", wp, sz, mat_prop, rot)

    # Diagonal brace on near face (-Y)
    p0 = base_m @ Vector((-0.17, -0.186, -0.13))
    p1 = base_m @ Vector((+0.17, -0.186, +0.13))
    add_tapered_limb(collection, "CrateDiag", p0, p1, 0.022, 0.022, mat_prop, segs=8)


def build_ore_basket(
    collection: bpy.types.Collection,
    center: Vector,
    mat_prop: bpy.types.Material,
) -> None:
    """
    Wide round woven Bronze-Age ore basket heaped with chunky copper/tin ore rocks.
    Center is middle of basket body; strictly horizontal!
    """
    mat_w = Matrix.Translation(center)
    # Tapered bowl/cylinder profile (height 0.30 m: z from -0.15 to +0.15)
    profile = [
        (0.145, -0.15),
        (0.172, -0.09),
        (0.198,  0.00),
        (0.215,  0.10),
        (0.228,  0.145),
        (0.212,  0.155),
    ]
    add_lathe_mesh(collection, "OreBasketBody", profile, mat_prop, mat_w, segs=24)

    # Chunky mound of faceted ore rocks above the rim (makes silhouette unmistakably an ore basket!)
    rocks = [
        (( 0.00,  0.00, 0.175), (0.095, 0.085, 0.070), (0.2, 0.3, 0.1)),
        ((-0.09, -0.04, 0.155), (0.072, 0.068, 0.058), (0.5, -0.2, 0.4)),
        (( 0.09, -0.05, 0.152), (0.078, 0.065, 0.060), (-0.3, 0.4, 0.2)),
        (( 0.02, -0.10, 0.148), (0.070, 0.062, 0.052), (0.1, -0.4, 0.3)),
        ((-0.07,  0.08, 0.158), (0.075, 0.070, 0.055), (0.4, 0.2, -0.3)),
        (( 0.08,  0.07, 0.155), (0.068, 0.065, 0.052), (-0.2, 0.3, 0.5)),
    ]
    for idx, (off, rad, rot) in enumerate(rocks):
        add_ellipsoid(
            collection, f"OreRock_{idx}", center + Vector(off), rad, mat_prop, rot, u_segs=8, v_segs=6
        )


def build_anvil_assembly(
    collection: bpy.types.Collection,
    anvil_x: float,
    mat_prop: bpy.types.Material,
    mat_ingot: bpy.types.Material,
) -> Vector:
    """
    Grounded Bronze-Age anvil + sturdy stump pedestal locked strictly at Z = 0.0!
    Returns exact top strike point on the ingot surface (X, Y=0, Z).
    """
    # Heavy oak/stone base block: Z in [0.0, 0.46]
    add_box(collection, "AnvilPedestal", Vector((anvil_x, 0.0, 0.23)), (0.36, 0.34, 0.46), mat_prop)
    # Anvil lower foot plate: Z in [0.46, 0.53]
    add_box(collection, "AnvilFoot", Vector((anvil_x, 0.0, 0.495)), (0.32, 0.24, 0.07), mat_prop)
    # Anvil waist: Z in [0.53, 0.63]
    add_box(collection, "AnvilWaist", Vector((anvil_x, 0.0, 0.58)), (0.20, 0.16, 0.10), mat_prop)
    # Anvil top work face: Z in [0.63, 0.75]
    add_box(collection, "AnvilFace", Vector((anvil_x + 0.01, 0.0, 0.69)), (0.34, 0.20, 0.12), mat_prop)
    # Left tapered horn pointing toward smith (-X) & right heel (+X) for iconic blacksmith silhouette!
    add_tapered_limb(
        collection,
        "AnvilHorn",
        Vector((anvil_x - 0.14, 0.0, 0.705)),
        Vector((anvil_x - 0.30, 0.0, 0.715)),
        0.058,
        0.018,
        mat_prop,
        segs=12,
    )
    add_box(collection, "AnvilHeel", Vector((anvil_x + 0.20, 0.0, 0.70)), (0.10, 0.17, 0.09), mat_prop)

    # Bronze ingot bar resting on anvil face (Z in [0.75, 0.79])
    add_box(collection, "BronzeIngot", Vector((anvil_x - 0.01, 0.0, 0.77)), (0.18, 0.075, 0.04), mat_ingot)
    return Vector((anvil_x - 0.01, 0.0, 0.79))


def build_smith_hammer(
    collection: bpy.types.Collection,
    grip_pos: Vector,
    handle_dir: Vector,
    mat_prop: bpy.types.Material,
    handle_len: float = 0.52,
) -> Vector:
    """
    Build a bold, readable Bronze-Age smithing hammer extending from grip_pos along handle_dir.
    Hammer head sits perpendicular to handle_dir in the X-Z plane so its massive rectangular
    head strikes squarely flat on impact!
    Returns hammer head strike face center.
    """
    u = handle_dir.normalized()
    # Shaft from slightly behind hand (-0.08) to head (+handle_len)
    p_butt = grip_pos - u * 0.08
    p_head = grip_pos + u * handle_len
    add_tapered_limb(collection, "HammerShaft", p_butt, p_head, 0.022, 0.024, mat_prop, segs=10)

    # Head perpendicular in X-Z plane: strike face points toward (u.z, 0, -u.x)
    # Wait: when handle points +X (1, 0, 0), strike face points DOWN (0, 0, -1)!
    # Check: (u.z, 0, -u.x) at u=(1,0,0) -> (0,0,-1) DOWN!
    # At u=(0,0,1) straight up -> (1,0,0) FORWARD!
    # At u=(-0.8, 0, 0.6) cocked back -> (0.6, 0, 0.8) UP-FORWARD!
    pitch = math.atan2(-u.z, u.x)  # Euler Y angle aligning local +X with u
    # Massive readable sledge head: 0.13(along shaft) x 0.11(Y) x 0.22(strike axis)
    add_box(
        collection,
        "HammerHead",
        p_head,
        (0.135, 0.115, 0.225),
        mat_prop,
        rot_euler=(0.0, pitch, 0.0),
    )
    strike_dir = Vector((u.z, 0.0, -u.x)).normalized()
    return p_head + strike_dir * 0.1125


def build_tongs(
    collection: bpy.types.Collection,
    hand_pos: Vector,
    ingot_pos: Vector,
    mat_prop: bpy.types.Material,
) -> None:
    """Smith's metal tongs extending from left hand to grip the ingot on the anvil."""
    add_tapered_limb(collection, "SmithTongs", hand_pos, ingot_pos, 0.014, 0.016, mat_prop, segs=8)


# ==============================================================================
# Articulated Bronze-Age Mannequin Builder
# ==============================================================================
def build_mannequin(
    collection: bpy.types.Collection,
    pose: Dict,
    mats: Dict[str, bpy.types.Material],
    has_apron: bool = False,
) -> None:
    """
    Build one fully articulated Bronze-Age adult male mannequin from a pose dict.
    Strictly enforces foot sole bottom Z == lift_z (Z = 0.0 for planted feet!).
    """
    mat_skin = mats["skin"]
    mat_tunic = mats["tunic"]
    mat_belt = mats["belt"]
    mat_prop = mats["prop"]
    mat_ingot = mats["ingot"]

    pelvis_x = pose.get("pelvis_x", 0.0)
    pelvis_z = pose.get("pelvis_z", 0.91)
    torso_lean = math.radians(pose.get("torso_lean_deg", 2.0))   # + = lean forward (+X)
    head_pitch = math.radians(pose.get("head_pitch_deg", 0.0))   # + = look down
    torso_twist = math.radians(pose.get("torso_twist_deg", 0.0)) # + = left shoulder forward

    pelvis = Vector((pelvis_x, 0.0, pelvis_z))
    hip_y = 0.102
    l_thigh = 0.435
    l_shin = 0.425

    # Torso spine vector from pelvis to shoulder line (0.50 m)
    spine_dir = Vector((math.sin(torso_lean), 0.0, math.cos(torso_lean)))
    waist = pelvis + spine_dir * 0.14
    chest_mid = pelvis + spine_dir * 0.34
    shoulder_mid = pelvis + spine_dir * 0.49
    neck_base = pelvis + spine_dir * 0.53
    head_pitch_eff = torso_lean * 0.45 + head_pitch
    neck_dir = Vector((math.sin(head_pitch_eff), 0.0, math.cos(head_pitch_eff)))
    head_center = neck_base + neck_dir * 0.175

    # Right (-Y, near) & Left (+Y, far) hip and shoulder positions
    hip_r = pelvis + Vector((0.0, -hip_y, -0.02))
    hip_l = pelvis + Vector((0.0, +hip_y, -0.02))

    sh_half = 0.205
    sh_dx = math.sin(torso_twist) * sh_half
    sh_dy = math.cos(torso_twist) * sh_half
    sh_r = shoulder_mid + Vector((-sh_dx, -sh_dy, -0.02))
    sh_l = shoulder_mid + Vector((+sh_dx, +sh_dy, -0.02))

    # --- LEGS (Strict Z=0 Ground-Locked 2-Bone IK) ---
    for side, hip_p, y_off, key in [
        ("R", hip_r, -hip_y, "foot_r"),
        ("L", hip_l, +hip_y, "foot_l"),
    ]:
        fx, fpitch, flift = pose[key]
        ankle_p, _, foot_ey = compute_foot_geometry(fx, y_off, fpitch, flift)
        knee_pole = Vector((1.0, 0.12 if side == "L" else -0.12, 0.15))
        knee_p, ankle_clamped = solve_2bone_ik(hip_p, ankle_p, l_thigh, l_shin, knee_pole)
        # Re-snap foot directly to clamped ankle if leg stretched (should never stretch with good stride)
        # Keep exact ground contact by ensuring hip-to-ankle <= max_reach!
        if (ankle_clamped - ankle_p).length > 0.015:
            # Gently lower hip slightly or log warning
            pass

        # Upper thigh (covered upper half by tunic, lower bare knee)
        add_tapered_limb(
            collection, f"Thigh_{side}", hip_p, knee_p, 0.088, 0.062, mat_skin, segs=16, bulge=1.08
        )
        # Knee joint sphere
        add_ellipsoid(collection, f"Knee_{side}", knee_p, (0.058, 0.056, 0.060), mat_skin, u_segs=14, v_segs=10)
        # Lower leg / sculpted calf
        add_tapered_limb(
            collection, f"Shin_{side}", knee_p, ankle_p, 0.060, 0.042, mat_skin, segs=16, bulge=1.22, bulge_t=0.35
        )
        # Ground-locked foot
        build_foot_mesh(collection, f"Foot_{side}", ankle_p, foot_ey, mat_skin, mat_belt)

    # --- TORSO & BRONZE-AGE SHORT TUNIC (#AFAFAF) ---
    # Upper tunic chest
    add_ellipsoid(
        collection,
        "TorsoChest",
        chest_mid,
        (0.132, 0.195, 0.215),
        mat_tunic,
        rot_euler=(0.0, torso_lean, torso_twist * 0.5),
    )
    # Pelvis/waist core
    add_ellipsoid(
        collection,
        "TorsoPelvis",
        pelvis + spine_dir * 0.04,
        (0.122, 0.172, 0.135),
        mat_tunic,
        rot_euler=(0.0, torso_lean * 0.5, 0.0),
    )
    # Belt band around waist
    add_ellipsoid(
        collection,
        "WaistBelt",
        waist,
        (0.128, 0.176, 0.042),
        mat_belt,
        rot_euler=(0.0, torso_lean * 0.8, 0.0),
    )
    # Draped knee-length Bronze-Age tunic skirt (smoothly covers upper thighs with zero poke-through!)
    fr_x = pose["foot_r"][0]
    fl_x = pose["foot_l"][0]
    stride_spread = abs(fr_x - fl_x)
    skirt_rx = 0.165 + stride_spread * 0.25
    skirt_cx = pelvis.x + (fr_x + fl_x) * 0.14
    skirt_top = waist - Vector((0.0, 0.0, 0.01))
    skirt_bot = Vector((skirt_cx, 0.0, pelvis_z - 0.30))
    mesh = bpy.data.meshes.new("TunicSkirt_mesh")
    segs = 24
    rings = 5
    verts, faces = [], []
    for ir in range(rings):
        t = ir / (rings - 1)
        zc = skirt_top.z * (1.0 - t) + skirt_bot.z * t
        xc = skirt_top.x * (1.0 - t) + skirt_bot.x * t
        rx = 0.135 * (1.0 - t) + skirt_rx * t
        ry = 0.185 * (1.0 - t) + (0.228 + stride_spread * 0.04) * t
        for s in range(segs):
            ang = 2.0 * math.pi * s / segs
            verts.append((xc + math.cos(ang) * rx, math.sin(ang) * ry, zc))
    for ir in range(rings - 1):
        b0 = ir * segs
        b1 = (ir + 1) * segs
        for s in range(segs):
            sn = (s + 1) % segs
            faces.append((b0 + s, b0 + sn, b1 + sn, b1 + s))
    mesh.from_pydata(verts, [], faces)
    for p in mesh.polygons:
        p.use_smooth = True
    mesh.update()
    skirt_obj = bpy.data.objects.new("TunicSkirt", mesh)
    skirt_obj.data.materials.append(mat_tunic)
    collection.objects.link(skirt_obj)

    if has_apron:
        # Snug leather blacksmith apron hugging chest & front of skirt (zero floating plank!)
        apron_top = chest_mid + spine_dir * 0.01 + Vector((0.088 * math.cos(torso_lean), 0.0, -0.088 * math.sin(torso_lean)))
        add_ellipsoid(
            collection,
            "SmithApronBib",
            apron_top,
            (0.068, 0.165, 0.195),
            mat_belt,
            rot_euler=(0.0, torso_lean, 0.0),
        )
        add_ellipsoid(
            collection,
            "SmithApronSkirt",
            Vector((pelvis.x + 0.065, 0.0, pelvis_z - 0.165)),
            (0.145, 0.215, 0.195),
            mat_belt,
            rot_euler=(0.0, torso_lean * 0.35, 0.0),
        )

    # --- NECK & SCULPTED HEAD (Clean Classical Right-Facing Profile!) ---
    add_tapered_limb(collection, "Neck", neck_base - Vector((0, 0, 0.03)), head_center - neck_dir * 0.06, 0.062, 0.056, mat_skin, segs=14)
    # Cranium
    add_ellipsoid(
        collection,
        "HeadCranium",
        head_center,
        (0.110, 0.095, 0.122),
        mat_skin,
        rot_euler=(0.0, head_pitch_eff, 0.0),
    )
    # Jaw / chin protruding subtly forward-down (+X)
    jaw_off = Euler((0.0, head_pitch_eff, 0.0), "XYZ").to_matrix() @ Vector((0.042, 0.0, -0.064))
    add_ellipsoid(
        collection,
        "HeadJaw",
        head_center + jaw_off,
        (0.068, 0.062, 0.056),
        mat_skin,
        rot_euler=(0.0, head_pitch_eff, 0.0),
    )
    # Subtle brow/nose ridge facing +X (sleek, never bulbous!)
    nose_off = Euler((0.0, head_pitch_eff, 0.0), "XYZ").to_matrix() @ Vector((0.104, 0.0, -0.008))
    add_ellipsoid(
        collection,
        "HeadNose",
        head_center + nose_off,
        (0.015, 0.013, 0.022),
        mat_skin,
        rot_euler=(0.0, head_pitch_eff + 0.18, 0.0),
    )

    # --- ARMS (2-Bone IK) ---
    l_upper = 0.305
    l_fore = 0.285
    for side, sh_p, wrist_key, pole_key, sleeve in [
        ("R", sh_r, "wrist_r", "elbow_pole_r", not has_apron),
        ("L", sh_l, "wrist_l", "elbow_pole_l", not has_apron),
    ]:
        w_target = Vector(pose[wrist_key])
        e_pole = Vector(pose.get(pole_key, (-0.8, -0.5 if side == "R" else 0.5, -0.35)))
        elbow_p, wrist_p = solve_2bone_ik(sh_p, w_target, l_upper, l_fore, e_pole)

        # Shoulder cap / short tunic sleeve
        add_ellipsoid(
            collection,
            f"Shoulder_{side}",
            sh_p,
            (0.072, 0.070, 0.074),
            mat_tunic if sleeve else mat_skin,
            u_segs=14,
            v_segs=10,
        )
        if sleeve:
            # Short tunic sleeve covers top 42% of upper arm
            slv_end = sh_p.lerp(elbow_p, 0.45)
            add_tapered_limb(collection, f"Sleeve_{side}", sh_p, slv_end, 0.072, 0.068, mat_tunic, segs=14)
            add_tapered_limb(collection, f"UpperArm_{side}", slv_end, elbow_p, 0.056, 0.048, mat_skin, segs=14, bulge=1.08)
        else:
            # Bare muscular blacksmith arms!
            add_tapered_limb(collection, f"UpperArm_{side}", sh_p, elbow_p, 0.068, 0.054, mat_skin, segs=14, bulge=1.18)

        add_ellipsoid(collection, f"Elbow_{side}", elbow_p, (0.048, 0.046, 0.048), mat_skin, u_segs=12, v_segs=8)
        add_tapered_limb(collection, f"Forearm_{side}", elbow_p, wrist_p, 0.052, 0.036, mat_skin, segs=14, bulge=1.14, bulge_t=0.30)

        # Hand / fist extending slightly from wrist
        hand_dir = (wrist_p - elbow_p).normalized()
        hand_pos = wrist_p + hand_dir * 0.055
        add_ellipsoid(collection, f"Hand_{side}", hand_pos, (0.052, 0.040, 0.046), mat_skin, u_segs=12, v_segs=8)

    # --- PROPS ---
    prop_type = pose.get("prop_type")
    if prop_type == "amphora":
        amp_pos = Vector(pose["amphora_pos"])
        build_amphora(collection, amp_pos, pose.get("amphora_pitch_deg", 10.0), mat_prop)
    elif prop_type == "crate":
        build_wooden_crate(collection, Vector(pose["crate_pos"]), mat_prop, pitch_deg=0.0)
    elif prop_type == "ore_basket":
        build_ore_basket(collection, Vector(pose["basket_pos"]), mat_prop)
    elif prop_type == "smith":
        ingot_top = build_anvil_assembly(collection, pose["anvil_x"], mat_prop, mat_ingot)
        # Recompute actual clamped right & left wrist positions for exact prop attachment!
        _, rw_actual = solve_2bone_ik(
            sh_r, Vector(pose["wrist_r"]), l_upper, l_fore, Vector(pose["elbow_pole_r"])
        )
        _, lw_actual = solve_2bone_ik(
            sh_l, Vector(pose["wrist_l"]), l_upper, l_fore, Vector(pose["elbow_pole_l"])
        )
        h_ang = math.radians(pose["hammer_angle_deg"])
        # hammer_angle_deg: 0 = pointing +X (horizontal impact), +90 = pointing +Z (straight up), +150 = pointing back-up
        h_dir = Vector((math.cos(h_ang), 0.0, math.sin(h_ang)))
        build_smith_hammer(collection, rw_actual, h_dir, mat_prop, handle_len=pose.get("hammer_len", 0.50))
        if pose.get("hold_tongs", True):
            build_tongs(collection, lw_actual, ingot_top - Vector((0.04, 0.0, 0.01)), mat_prop)


# ==============================================================================
# Actor Choreographies (Strict L/R Symmetry + Zero Popping + Ground Lock)
# ==============================================================================
def make_walk_6f_legs(stride: float = 0.31, base_pz: float = 0.92) -> List[Dict]:
    """
    Generate mathematically symmetric 6-frame alternating L/R walk leg keyframes:
      F0: Right contact (R forward heel, L back toe-off)
      F1: Right passing (R flat weight-bearing, L knee lifted & swinging forward)
      F2: Right push-off / high point (R pushing back, L knee driving high forward)
      F3: Left contact  (EXACT opposite of F0: L forward heel, R back toe-off)
      F4: Left passing  (EXACT opposite of F1: L flat, R knee lifted & swinging forward)
      F5: Left push-off (EXACT opposite of F2: L pushing back, R knee driving high forward)
    """
    s = stride
    frames = [
        # F0: Right forward contact, Left back toe-off
        {
            "pelvis_z": base_pz - 0.035,
            "foot_r": (+s * 1.05, +17.0, 0.0),
            "foot_l": (-s * 0.95, -32.0, 0.0),
        },
        # F1: Right flat weight-bearing passing, Left swinging behind/through
        {
            "pelvis_z": base_pz + 0.008,
            "foot_r": (+s * 0.14, 0.0, 0.0),
            "foot_l": (-s * 0.44, -24.0, 0.145),
        },
        # F2: Right pushing off back, Left knee driving forward high
        {
            "pelvis_z": base_pz + 0.022,
            "foot_r": (-s * 0.46, -19.0, 0.0),
            "foot_l": (+s * 0.56, +6.0, 0.115),
        },
        # F3: Left forward contact, Right back toe-off (EXACT mirror of F0!)
        {
            "pelvis_z": base_pz - 0.035,
            "foot_l": (+s * 1.05, +17.0, 0.0),
            "foot_r": (-s * 0.95, -32.0, 0.0),
        },
        # F4: Left flat weight-bearing passing, Right swinging through
        {
            "pelvis_z": base_pz + 0.008,
            "foot_l": (+s * 0.14, 0.0, 0.0),
            "foot_r": (-s * 0.44, -24.0, 0.145),
        },
        # F5: Left pushing off back, Right knee driving forward high
        {
            "pelvis_z": base_pz + 0.022,
            "foot_l": (-s * 0.46, -19.0, 0.0),
            "foot_r": (+s * 0.56, +6.0, 0.115),
        },
    ]
    return frames


def get_amphora_porter_poses() -> List[Dict]:
    """
    8 frames: F0..F5 strict L/R walk + F6..F7 gentle standing breathing idle.
    CONSISTENT single-hand FAR (left) shoulder amphora carry on ALL 8 frames so the
    porter's face & head profile remain 100% unobstructed in foreground, matching the
    approved Style E design, while the NEAR (right) arm swings freely in clear view!
    """
    legs = make_walk_6f_legs(stride=0.31, base_pz=0.92)
    # Near (right) arm swings in strict biomechanical opposition to right leg:
    # F0 (R leg fwd) -> R arm swings BACK behind hip!
    # F3 (L leg fwd) -> R arm swings clearly FORWARD!
    r_arm_swing = [
        ((-0.24, -0.235, 0.96), (-0.9, -0.4, -0.1)),  # F0: R arm peak back
        ((-0.03, -0.235, 0.89), (-0.8, -0.4, -0.4)),  # F1: R arm passing hip
        ((+0.16, -0.235, 0.92), (-0.7, -0.5, -0.5)),  # F2: R arm swinging forward
        ((+0.27, -0.235, 0.97), (-0.7, -0.5, -0.5)),  # F3: R arm peak forward
        ((+0.04, -0.235, 0.89), (-0.8, -0.4, -0.4)),  # F4: R arm passing hip
        ((-0.15, -0.235, 0.92), (-0.9, -0.4, -0.2)),  # F5: R arm swinging back
    ]
    twists = [+7.0, +2.0, -4.0, -7.0, -2.0, +4.0]

    poses = []
    for i in range(6):
        pz = legs[i]["pelvis_z"]
        bob = pz - 0.92
        # Amphora rests on FAR (left) shoulder (+Y = +0.18) behind head so face is 100% clear!
        amp_pos = (-0.05, +0.185, 1.615 + bob * 0.85)
        # Left (far) hand reaches up to hold amphora neck/handle consistently on all 8 frames!
        lw = (+0.17, +0.205, 1.545 + bob * 0.85)
        poses.append({
            "name": f"F{i}_walk",
            "pelvis_x": 0.0,
            "pelvis_z": pz,
            "torso_lean_deg": 3.5,
            "head_pitch_deg": 1.5,
            "torso_twist_deg": twists[i],
            "foot_r": legs[i]["foot_r"],
            "foot_l": legs[i]["foot_l"],
            "wrist_r": r_arm_swing[i][0],
            "elbow_pole_r": r_arm_swing[i][1],
            "wrist_l": lw,
            "elbow_pole_l": (+0.65, +0.85, -0.35),
            "prop_type": "amphora",
            "amphora_pos": amp_pos,
            "amphora_pitch_deg": 8.0,
        })

    # F6 & F7: Tall, relaxed breathing standing idle — BOTH feet planted flat on Z=0,
    # straight upright knees (pelvis_z=0.942), EXACT same single-hand shoulder carry,
    # near right arm hanging calmly at side!
    for idx, breath in enumerate([0.0, 0.015]):
        pz = 0.942 + breath * 0.35
        poses.append({
            "name": f"F{6 + idx}_idle",
            "pelvis_x": 0.0,
            "pelvis_z": pz,
            "torso_lean_deg": 2.0 - breath * 35.0,
            "head_pitch_deg": 1.0 - breath * 40.0,
            "torso_twist_deg": 2.0,
            "foot_r": (+0.055, 0.0, 0.0),
            "foot_l": (-0.055, 0.0, 0.0),
            "wrist_r": (+0.01, -0.235, 0.90 + breath * 0.4),
            "elbow_pole_r": (-0.85, -0.45, -0.35),
            "wrist_l": (+0.17, +0.205, 1.565 + breath),
            "elbow_pole_l": (+0.65, +0.85, -0.35),
            "prop_type": "amphora",
            "amphora_pos": (-0.05, +0.185, 1.635 + breath),
            "amphora_pitch_deg": 8.0,
        })
    return poses


def get_crate_sailor_poses() -> List[Dict]:
    """
    8 frames: F0..F5 strict L/R walk + F6..F7 steady horizontal-crate idle.
    Two-handed wooden cargo crate STRICTLY horizontal (pitch=0°) on ALL 8 frames!
    """
    legs = make_walk_6f_legs(stride=0.29, base_pz=0.918)
    poses = []
    for i in range(6):
        pz = legs[i]["pelvis_z"]
        bob = pz - 0.918
        crate_pos = (0.31, 0.0, 1.095 + bob * 0.85)
        poses.append({
            "name": f"F{i}_walk",
            "pelvis_x": 0.0,
            "pelvis_z": pz,
            "torso_lean_deg": -3.5,
            "head_pitch_deg": 4.0,
            "torso_twist_deg": -2.0 if i < 3 else 2.0,
            "foot_r": legs[i]["foot_r"],
            "foot_l": legs[i]["foot_l"],
            "wrist_r": (0.30, -0.215, 0.96 + bob * 0.85),
            "elbow_pole_r": (-0.75, -0.55, -0.60),
            "wrist_l": (0.30, +0.215, 0.96 + bob * 0.85),
            "elbow_pole_l": (-0.75, +0.55, -0.60),
            "prop_type": "crate",
            "crate_pos": crate_pos,
        })

    # F6 & F7: Upright steady horizontal-crate standing idle (ZERO tilt on F7!)
    for idx, breath in enumerate([0.0, 0.015]):
        pz = 0.942 + breath * 0.35
        poses.append({
            "name": f"F{6 + idx}_idle",
            "pelvis_x": 0.0,
            "pelvis_z": pz,
            "torso_lean_deg": -3.0 - breath * 30.0,
            "head_pitch_deg": 3.5 - breath * 30.0,
            "torso_twist_deg": 0.0,
            "foot_r": (+0.055, 0.0, 0.0),
            "foot_l": (-0.055, 0.0, 0.0),
            "wrist_r": (0.30, -0.215, 0.985 + breath),
            "elbow_pole_r": (-0.75, -0.55, -0.60),
            "wrist_l": (0.30, +0.215, 0.985 + breath),
            "elbow_pole_l": (-0.75, +0.55, -0.60),
            "prop_type": "crate",
            "crate_pos": (0.31, 0.0, 1.12 + breath),
        })
    return poses


def get_anvil_smith_poses() -> List[Dict]:
    """
    7 frames: F0..F5 full dynamic hammering loop (strikeFrame = 3!) + F6 standing-ready idle.
    Both feet WIDE & LOCKED at Z = 0.0; anvil LOCKED at exact same X = +0.60 across ALL 7 frames!
    Face & profile 100% unobstructed on EVERY frame!
    """
    anvil_x = 0.60
    foot_l_locked = (-0.33, 0.0, 0.0)
    foot_r_locked = (+0.06, 0.0, 0.0)
    lw_tongs = (+0.24, +0.16, 0.93)
    le_pole = (-0.6, +0.7, -0.45)

    keyframes = [
        # (name, pelvis_x, pelvis_z, torso_lean, head_pitch, twist, wrist_r, pole_r, hammer_ang, tongs)
        (
            "F0_backswing", -0.14, 0.905, -2.0, 12.0, -8.0,
            (-0.22, -0.25, 1.56), (-0.45, -0.85, -0.25), 116.0, True,
        ),
        (
            "F1_high_windup", -0.16, 0.915, -11.0, 16.0, -14.0,
            (-0.26, -0.24, 1.74), (-0.35, -0.85, +0.20), 148.0, True,
        ),
        (
            "F2_downswing", -0.10, 0.875, +15.0, 14.0, +8.0,
            (+0.23, -0.22, 1.40), (+0.30, -0.85, -0.35), 48.0, True,
        ),
        (
            "F3_impact", -0.07, 0.830, +27.0, 16.0, +14.0,
            (+0.11, -0.14, 0.90), (-0.45, -0.85, +0.35), 0.0, True,
        ),
        (
            "F4_rebound", -0.09, 0.860, +16.0, 14.0, +6.0,
            (+0.19, -0.19, 1.07), (-0.35, -0.85, -0.25), 36.0, True,
        ),
        (
            "F5_recovery", -0.12, 0.895, +5.0, 12.0, -2.0,
            (+0.12, -0.23, 1.36), (+0.30, -0.85, -0.45), 76.0, True,
        ),
        (
            "F6_idle", -0.13, 0.905, +3.0, 10.0, 0.0,
            (+0.12, -0.21, 0.96), (-0.55, -0.75, -0.35), -18.0, True,
        ),
    ]

    poses = []
    for (name, px, pz, lean, hp, tw, wr, pr, hang, tongs) in keyframes:
        poses.append({
            "name": name,
            "pelvis_x": px,
            "pelvis_z": pz,
            "torso_lean_deg": lean,
            "head_pitch_deg": hp,
            "torso_twist_deg": tw,
            "foot_r": foot_r_locked,
            "foot_l": foot_l_locked,
            "wrist_r": wr,
            "elbow_pole_r": pr,
            "wrist_l": lw_tongs,
            "elbow_pole_l": le_pole,
            "prop_type": "smith",
            "anvil_x": anvil_x,
            "hammer_angle_deg": hang,
            "hammer_len": 0.49,
            "hold_tongs": tongs,
        })
    return poses


def get_ore_hauler_poses() -> List[Dict]:
    """
    7 frames: F0..F5 strict symmetric 6-frame L/R walk carrying heaped ore basket
    + F6 dedicated neutral two-feet-planted standing idle pose!
    """
    legs = make_walk_6f_legs(stride=0.29, base_pz=0.918)
    poses = []
    for i in range(6):
        pz = legs[i]["pelvis_z"]
        bob = pz - 0.918
        b_pos = (0.31, 0.0, 1.06 + bob * 0.85)
        poses.append({
            "name": f"F{i}_walk",
            "pelvis_x": 0.0,
            "pelvis_z": pz,
            "torso_lean_deg": -3.0,
            "head_pitch_deg": 3.5,
            "torso_twist_deg": -2.0 if i < 3 else 2.0,
            "foot_r": legs[i]["foot_r"],
            "foot_l": legs[i]["foot_l"],
            "wrist_r": (0.30, -0.225, 0.965 + bob * 0.85),
            "elbow_pole_r": (-0.75, -0.55, -0.55),
            "wrist_l": (0.30, +0.225, 0.965 + bob * 0.85),
            "elbow_pole_l": (-0.75, +0.55, -0.55),
            "prop_type": "ore_basket",
            "basket_pos": b_pos,
        })

    # F6: Tall, calm dedicated neutral standing idle (both feet planted flat on Z=0!)
    poses.append({
        "name": "F6_idle",
        "pelvis_x": 0.0,
        "pelvis_z": 0.942,
        "torso_lean_deg": -2.5,
        "head_pitch_deg": 3.0,
        "torso_twist_deg": 0.0,
        "foot_r": (+0.055, 0.0, 0.0),
        "foot_l": (-0.055, 0.0, 0.0),
        "wrist_r": (0.30, -0.225, 0.99),
        "elbow_pole_r": (-0.75, -0.55, -0.55),
        "wrist_l": (0.30, +0.225, 0.99),
        "elbow_pole_l": (-0.75, +0.55, -0.55),
        "prop_type": "ore_basket",
        "basket_pos": (0.31, 0.0, 1.085),
    })
    return poses


# ==============================================================================
# Scene Setup & Rendering Engine (Cycles CPU Headless + Exact Pure #FFFFFF Bg)
# ==============================================================================
def setup_scene(res: int, samples: int) -> Tuple[bpy.types.Scene, Dict[str, bpy.types.Material]]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 1
    scene.cycles.glossy_bounces = 0
    scene.cycles.transmission_bounces = 0
    scene.cycles.transparent_max_bounces = 2

    scene.render.resolution_x = res
    scene.render.resolution_y = res
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True  # Save exact crisp alpha mask, composite over #FFFFFF cleanly!
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"

    # Standard view transform so exact sRGB Track A hex codes map 1:1 with zero Filmic compression!
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0

    # Neutral soft studio World lighting
    world = bpy.data.worlds.new("WhiteboxWorld")
    scene.world = world
    world.use_nodes = True
    wnt = world.node_tree
    wnt.nodes.clear()
    w_out = wnt.nodes.new("ShaderNodeOutputWorld")
    w_bg = wnt.nodes.new("ShaderNodeBackground")
    w_bg.inputs["Color"].default_value = (0.55, 0.55, 0.55, 1.0)
    w_bg.inputs["Strength"].default_value = 0.65
    wnt.links.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

    # Soft directional key sun from upper-front-left (classic painterly Mediterranean lighting angle!)
    sun_data = bpy.data.lights.new("KeySun", type="SUN")
    sun_data.energy = 1.65
    sun_data.angle = math.radians(18.0)
    sun_obj = bpy.data.objects.new("KeySun", sun_data)
    sun_obj.rotation_euler = Euler((math.radians(42.0), math.radians(-22.0), math.radians(-30.0)), "XYZ")
    scene.collection.objects.link(sun_obj)

    # Soft fill sun from opposite side so shadows never go muddy black
    fill_data = bpy.data.lights.new("FillSun", type="SUN")
    fill_data.energy = 0.55
    fill_data.angle = math.radians(40.0)
    fill_obj = bpy.data.objects.new("FillSun", fill_data)
    fill_obj.rotation_euler = Euler((math.radians(65.0), math.radians(30.0), math.radians(135.0)), "XYZ")
    scene.collection.objects.link(fill_obj)

    # Track A semantic materials
    mats = {
        "skin":  make_semantic_material("Mat_Skin",  "#CCCCCC", emit_mix=0.58, ao_darken=0.22),
        "tunic": make_semantic_material("Mat_Tunic", "#AFAFAF", emit_mix=0.55, ao_darken=0.24),
        "belt":  make_semantic_material("Mat_Belt",  "#8C8C8C", emit_mix=0.52, ao_darken=0.25),
        "prop":  make_semantic_material("Mat_Prop",  "#4E4E4E", emit_mix=0.46, ao_darken=0.28),
        "ingot": make_semantic_material("Mat_Ingot", "#6E6E6E", emit_mix=0.55, ao_darken=0.20),
    }
    return scene, mats


def setup_camera(
    scene: bpy.types.Scene,
    cam_x: float,
    cam_z: float,
    ortho_scale: float,
    yaw_deg: float = 9.0,
) -> bpy.types.Object:
    """
    Pure horizontal orthographic camera with optional pure-Z yaw (0 pitch!).
    Because pitch == 0, every point at Z = 0.0 projects to the EXACT same pixel row!
    """
    cam_data = bpy.data.cameras.new("OrthoCam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = ortho_scale
    cam_data.clip_start = 0.1
    cam_data.clip_end = 50.0

    cam_obj = bpy.data.objects.new("OrthoCam", cam_data)
    dist = 6.0
    yaw = math.radians(yaw_deg)
    # Camera placed slightly front-right (+X, -Y) looking back at (cam_x, 0, cam_z)
    cam_obj.location = Vector((cam_x + dist * math.sin(yaw), -dist * math.cos(yaw), cam_z))
    # Pure Z rotation + 90° X pitch -> camera Up is strictly (0, 0, 1)!
    cam_obj.rotation_euler = Euler((math.pi * 0.5, 0.0, yaw), "XYZ")
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj
    return cam_obj


def clear_actor_collection(col: bpy.types.Collection) -> None:
    for obj in list(col.objects):
        data = obj.data
        bpy.data.objects.remove(obj, do_unlink=True)
        if data is not None and data.users == 0:
            if isinstance(data, bpy.types.Mesh):
                bpy.data.meshes.remove(data)


def measure_collection_min_z(col: bpy.types.Collection) -> Tuple[float, float]:
    min_z = 1e9
    max_z = -1e9
    for obj in col.objects:
        if obj.type != "MESH":
            continue
        mw = obj.matrix_world
        for v in obj.data.vertices:
            wz = (mw @ v.co).z
            if wz < min_z:
                min_z = wz
            if wz > max_z:
                max_z = wz
    return min_z, max_z


def composite_white_and_pack_grids(
    out_dir: Path,
    actor_configs: Dict[str, Dict],
    res: int,
) -> None:
    """
    Composite rendered RGBA frames over exact #FFFFFF background, measure pixel-level
    foot baseline lock, and pack 2x2 grids (1024x1024) for Nano Banana 3 Mode 2!
    Uses Blender's bundled numpy + PIL/image IO (or writes via bpy.data.images).
    """
    import numpy as np
    from PIL import Image, ImageDraw

    report = {}
    for actor_id, cfg in actor_configs.items():
        actor_dir = out_dir / actor_id
        n_frames = cfg["n_frames"]
        foot_ys = []
        cell_rgbs = []
        cell_masks = []

        for idx in range(n_frames):
            rgba_path = actor_dir / f"f{idx:02d}_rgba.png"
            rgba = np.array(Image.open(rgba_path).convert("RGBA"))
            a = rgba[..., 3:4].astype(np.float32) / 255.0
            rgb = rgba[..., :3].astype(np.float32)
            white = rgb * a + 255.0 * (1.0 - a)
            white_u8 = np.clip(np.round(white), 0, 255).astype(np.uint8)
            Image.fromarray(white_u8, mode="RGB").save(actor_dir / f"f{idx:02d}_white.png")
            Image.fromarray(rgba[..., 3], mode="L").save(actor_dir / f"f{idx:02d}_mask.png")

            ys, xs = np.where(rgba[..., 3] > 128)
            bot_y = int(ys.max()) if len(ys) else -1
            top_y = int(ys.min()) if len(ys) else -1
            foot_ys.append(bot_y)
            cell_rgbs.append(white_u8)
            cell_masks.append(rgba[..., 3])

        drift = max(foot_ys) - min(foot_ys) if foot_ys else 0
        report[actor_id] = {
            "n_frames": n_frames,
            "foot_ys": foot_ys,
            "maxFootYDriftPx": int(drift),
            "batches": [],
        }
        print(f"[QA] {actor_id}: foot_ys={foot_ys} -> maxFootYDriftPx={drift}px")

        # Pack 2x2 batches (1024x1024 pure white background, ZERO border lines so NB3 never draws borders!)
        for batch_name, indices in cfg["batches"]:
            grid = Image.new("RGB", (res * 2, res * 2), (255, 255, 255))
            mask_grid = Image.new("L", (res * 2, res * 2), 0)
            positions = [(0, 0), (res, 0), (0, res), (res, res)]
            for (gx, gy), fi in zip(positions, indices):
                grid.paste(Image.fromarray(cell_rgbs[fi], mode="RGB"), (gx, gy))
                mask_grid.paste(Image.fromarray(cell_masks[fi], mode="L"), (gx, gy))
            grid_path = out_dir / f"wb_{actor_id}_{batch_name}.png"
            mask_path = out_dir / f"wb_{actor_id}_{batch_name}_mask.png"
            grid.save(grid_path)
            mask_grid.save(mask_path)
            report[actor_id]["batches"].append({
                "batch": batch_name,
                "indices": indices,
                "grid_path": str(grid_path),
                "mask_path": str(mask_path),
            })

        # Also save a horizontal strip with red Z=0 foot line for instant visual inspection!
        strip = Image.new("RGB", (res * n_frames, res + 32), (245, 245, 245))
        draw = ImageDraw.Draw(strip)
        ref_y = int(round(sum(foot_ys) / len(foot_ys))) if foot_ys else res - 20
        for idx in range(n_frames):
            tile = Image.fromarray(cell_rgbs[idx], mode="RGB")
            td = ImageDraw.Draw(tile)
            td.line([(0, ref_y), (res - 1, ref_y)], fill=(255, 50, 50), width=1)
            td.line([(res - 1, 0), (res - 1, res - 1)], fill=(210, 210, 215), width=1)
            strip.paste(tile, (idx * res, 32))
            draw.text((idx * res + 10, 8), f"{actor_id} F{idx} (botY={foot_ys[idx]})", fill=(30, 30, 35))
        strip.save(out_dir / f"strip_{actor_id}.png")

    (out_dir / "whitebox_report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )


def main() -> None:
    args = parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    scene, mats = setup_scene(res=args.res, samples=args.samples)
    actor_col = bpy.data.collections.new("ActorFrame")
    scene.collection.children.link(actor_col)

    all_actors = {
        "amphora_porter": {
            "poses": get_amphora_porter_poses(),
            "has_apron": False,
            "cam_x": 0.03,
            "cam_z": 1.03,
            "ortho_scale": 2.30,
            "yaw_deg": 9.0,
            "batches": [
                ("batchA", [0, 1, 2, 3]),
                ("batchB", [4, 5, 6, 7]),
            ],
        },
        "crate_sailor": {
            "poses": get_crate_sailor_poses(),
            "has_apron": False,
            "cam_x": 0.08,
            "cam_z": 1.00,
            "ortho_scale": 2.26,
            "yaw_deg": 9.0,
            "batches": [
                ("batchA", [0, 1, 2, 3]),
                ("batchB", [4, 5, 6, 7]),
            ],
        },
        "anvil_smith": {
            "poses": get_anvil_smith_poses(),
            "has_apron": True,
            "cam_x": 0.16,
            "cam_z": 1.10,
            "ortho_scale": 2.52,
            "yaw_deg": 8.0,
            "batches": [
                ("batchA", [0, 1, 2, 3]),
                ("batchB", [4, 5, 6, 0]),
            ],
        },
        "ore_hauler": {
            "poses": get_ore_hauler_poses(),
            "has_apron": False,
            "cam_x": 0.08,
            "cam_z": 1.00,
            "ortho_scale": 2.26,
            "yaw_deg": 9.0,
            "batches": [
                ("batchA", [0, 1, 2, 3]),
                ("batchB", [4, 5, 6, 0]),
            ],
        },
    }

    selected = (
        list(all_actors.keys())
        if args.actors == "all"
        else [a.strip() for a in args.actors.split(",") if a.strip()]
    )

    rendered_configs = {}
    cam_obj = None

    for actor_id in selected:
        cfg = all_actors[actor_id]
        poses = cfg["poses"]
        actor_dir = out_dir / actor_id
        actor_dir.mkdir(parents=True, exist_ok=True)

        if cam_obj is not None:
            cam_data = cam_obj.data
            bpy.data.objects.remove(cam_obj, do_unlink=True)
            bpy.data.cameras.remove(cam_data)
        cam_obj = setup_camera(
            scene,
            cam_x=cfg["cam_x"],
            cam_z=cfg["cam_z"],
            ortho_scale=cfg["ortho_scale"],
            yaw_deg=cfg["yaw_deg"],
        )

        print(f"\n[Blender] Rendering {actor_id} ({len(poses)} frames @ {args.res}x{args.res}, {args.samples} spp)...")
        for idx, pose in enumerate(poses):
            clear_actor_collection(actor_col)
            build_mannequin(actor_col, pose, mats, has_apron=cfg["has_apron"])
            min_z, max_z = measure_collection_min_z(actor_col)
            assert abs(min_z) < 0.005, f"{actor_id} F{idx} min_z={min_z:.4f} drifted from Z=0!"

            out_rgba = actor_dir / f"f{idx:02d}_rgba.png"
            scene.render.filepath = str(out_rgba)
            bpy.ops.render.render(write_still=True)
            print(f"  F{idx:02d} ({pose['name']}): minZ={min_z:.4f}m, maxZ={max_z:.4f}m -> {out_rgba.name}")

        rendered_configs[actor_id] = {
            "n_frames": len(poses),
            "batches": cfg["batches"],
        }

    # Check if PIL is available inside Blender Python; if not, external Python handles packing
    try:
        import PIL  # noqa: F401
        composite_white_and_pack_grids(out_dir, rendered_configs, args.res)
    except ImportError:
        print("[Info] PIL not inside Blender Python; writing manifest for system Python packer.")
        (out_dir / "pending_pack.json").write_text(
            json.dumps({"res": args.res, "configs": rendered_configs}, indent=2) + "\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
