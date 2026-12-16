#!/usr/bin/env python3
"""
Starfire H6b — Style E Coastal Anchor Polish Builder, Multi-Pass Cycles Renderer & Deterministic F1 Compositor (Tier B).

Inherits 100% immutable contracts from read-only exp_elevator_h6/h6_coast_spec.json:
  - Locked site anchor_eq_coast_01 [0,0,0], +Y zenith tether, sun [0.780146, 0.340064, 0.525098]
  - Locked cameras Cam_H6_Shot1_CoastEstablish & Cam_H6_Shot2_LocalUpward
  - Immutable read-only oil matte plates exp_elevator_h6/assets/mattes/h6_shot{1,2}_oil_coast_matte.png
  - Read-only H4 precision interfaces (tether_core.glb, coupling_ring.glb, standard_segment_core.glb, f3_impasto_brush_512.png)

Fixes R13 Defects #1 and #2 inside editable scene:
  exp_elevator_h6b/assets/scenes/h6b_coast_anchor_station_styleE.blend

Modes:
  --mode build_and_guides : Build upgraded Style E .blend + 3D clay proxies.
  --mode render_passes    : Render separated 720p Cycles passes for Shot 1 & Shot 2 (wavy sea holdout,
                            Z<-4.2m clipped water reflection, true 3D waterline immersion mask,
                            contact shadow ON/OFF, and +8.0 m maint_deck_01 local edit).
  --mode composite_b      : Deterministic Style E F1 hybrid compositor producing Tier B 720p unmarked shots,
                            Shadow OFF comparisons, and +8.0 m local edit comparisons.
  --mode hero_1080p       : ONLY after 2-shot 720p gate passes, render Shot 1 1920x1080 Tier B hero.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import bpy
import mathutils
import numpy as np
from PIL import Image, ImageFilter

SCRIPT_DIR = Path(__file__).resolve().parent
H6B_ROOT = SCRIPT_DIR.parent
REPO_ROOT = H6B_ROOT.parent
H6_ROOT = REPO_ROOT / "exp_elevator_h6"
H4_MESH_DIR = REPO_ROOT / "exp_elevator_h4/assets/meshes"
H4_TEX_DIR = REPO_ROOT / "exp_elevator_h4/assets/textures"
H6_SPEC_PATH = H6_ROOT / "h6_coast_spec.json"
MATTES_DIR = H6_ROOT / "assets/mattes"
MASKS_DIR = H6B_ROOT / "assets/masks"
SCENES_DIR = H6B_ROOT / "assets/scenes"
PASSES_DIR = H6B_ROOT / "deliverables/passes"
FRAMES_DIR = H6B_ROOT / "deliverables/frames"


# ---------------------------------------------------------------------------
# Coordinate & Camera Helpers (Locked Right-Handed Starfire -> Blender)
# ---------------------------------------------------------------------------
def sf_to_bl(v: Sequence[float]) -> mathutils.Vector:
    return mathutils.Vector((float(v[0]), -float(v[2]), float(v[1])))


def set_camera_sf(
    cam_obj: bpy.types.Object,
    pos_sf: Sequence[float],
    tgt_sf: Sequence[float],
    fov_v_deg: float,
    width: int,
    height: int,
    mirror_water_y: Optional[float] = None,
) -> None:
    p = list(map(float, pos_sf))
    t = list(map(float, tgt_sf))
    up_bl = mathutils.Vector((0.0, 0.0, 1.0))
    if mirror_water_y is not None:
        p[1] = 2.0 * mirror_water_y - p[1]
        t[1] = 2.0 * mirror_water_y - t[1]
        up_bl = mathutils.Vector((0.0, 0.0, -1.0))

    pos_bl = sf_to_bl(p)
    tgt_bl = sf_to_bl(t)
    cam_obj.location = pos_bl
    fwd = (tgt_bl - pos_bl).normalized()
    right = fwd.cross(up_bl).normalized()
    cup = right.cross(fwd).normalized()
    rot_m = mathutils.Matrix((
        (right.x, cup.x, -fwd.x),
        (right.y, cup.y, -fwd.y),
        (right.z, cup.z, -fwd.z),
    ))
    cam_obj.rotation_euler = rot_m.to_euler()
    cam = cam_obj.data
    cam.type = "PERSP"
    cam.sensor_fit = "VERTICAL"
    cam.sensor_height = 24.0
    cam.sensor_width = 24.0 * (float(width) / float(height))
    cam.angle_y = math.radians(fov_v_deg)
    cam.clip_start = 0.5
    cam.clip_end = 12000.0


def set_sun_sf(sun_obj: bpy.types.Object, sun_dir_sf: Sequence[float]) -> None:
    s_bl = sf_to_bl(sun_dir_sf).normalized()
    sun_obj.rotation_euler = (-s_bl).to_track_quat("-Z", "Y").to_euler()


def configure_cycles(scene: bpy.types.Scene, width: int, height: int, samples: int = 36, transparent: bool = True) -> None:
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.014
    scene.cycles.use_denoising = True
    try:
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 0
    scene.cycles.transparent_max_bounces = 8
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = transparent
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA" if transparent else "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.view_settings.view_transform = "AgX" if "AgX" in [e.identifier for e in scene.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = 0.14


# ---------------------------------------------------------------------------
# Style E F1 Painterly PBR+NPR Shader Builder (with Tidal Weathering + Underwater Reflection Clip!)
# ---------------------------------------------------------------------------
def _s2l(c: float) -> float:
    return ((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92


def _add_underwater_clip_wrapper(nt: bpy.types.NodeTree, shader_out_socket, out_node: bpy.types.Node, sea_y: float = -4.2) -> None:
    """
    Wrap any material's surface output with a controllable Z < sea_y transparent clip node ('ClipBelowSea').
    When ClipBelowSea == 0.0 (normal render), passes 100% normal shader.
    When ClipBelowSea == 1.0 (planar water reflection render), hides underwater faces (Z_bl < -4.2 m)
    so submerged caisson/pier bottoms NEVER occlude the reflected upper anchor!
    """
    clip_val = nt.nodes.new("ShaderNodeValue")
    clip_val.name = "ClipBelowSea"
    clip_val.outputs[0].default_value = 0.0

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Position"], sep.inputs["Vector"])

    lt = nt.nodes.new("ShaderNodeMath")
    lt.operation = "LESS_THAN"
    lt.inputs[1].default_value = sea_y - 0.02
    nt.links.new(sep.outputs["Z"], lt.inputs[0])

    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    nt.links.new(lt.outputs["Value"], mul.inputs[0])
    nt.links.new(clip_val.outputs["Value"], mul.inputs[1])

    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(mul.outputs["Value"], mix_sh.inputs["Fac"])
    nt.links.new(shader_out_socket, mix_sh.inputs[1])
    nt.links.new(transp.outputs["BSDF"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out_node.inputs["Surface"])


def set_all_materials_underwater_clip(enabled: bool) -> None:
    val = 1.0 if enabled else 0.0
    for mat in bpy.data.materials:
        if not mat.use_nodes:
            continue
        nd = mat.node_tree.nodes.get("ClipBelowSea")
        if nd is not None:
            nd.outputs[0].default_value = val


def make_style_e_mat(
    name: str,
    base_rgb_srgb: Tuple[float, float, float],
    roughness: float = 0.68,
    metallic: float = 0.08,
    brush_scale: float = 0.10,
    brush_contrast: float = 0.30,
    bump_strength: float = 0.30,
    enable_tidal_zone: bool = False,
    ao_darkening: float = 0.48,
    edge_wear_strength: float = 0.22,
    emissive_rgb: Optional[Tuple[float, float, float]] = None,
    emissive_strength: float = 0.0,
    sea_y: float = -4.2,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = metallic

    lin = (_s2l(base_rgb_srgb[0]), _s2l(base_rgb_srgb[1]), _s2l(base_rgb_srgb[2]))
    # Style E Warm-Highlight / Cool-Shadow paint pigments (richer chroma separation than flat grey scaling!)
    cool_dark = (
        lin[0] * (1.0 - brush_contrast * 1.15),
        lin[1] * (1.0 - brush_contrast * 0.96),
        min(1.0, lin[2] * (1.0 - brush_contrast * 0.72) + 0.012),
        1.0,
    )
    warm_light = (
        min(1.0, lin[0] * (1.0 + brush_contrast * 0.85) + 0.015),
        min(1.0, lin[1] * (1.0 + brush_contrast * 0.72) + 0.008),
        min(1.0, lin[2] * (1.0 + brush_contrast * 0.45)),
        1.0,
    )

    tc = nt.nodes.new("ShaderNodeTexCoord")
    geom = nt.nodes.new("ShaderNodeNewGeometry")

    # Dual-scale H4 impasto oil brushstroke texture (macro palette-knife + fine bristle grain!)
    img = bpy.data.images.load(str(H4_TEX_DIR / "f3_impasto_brush_512.png"), check_existing=True)

    mp_macro = nt.nodes.new("ShaderNodeMapping")
    mp_macro.inputs["Scale"].default_value = (brush_scale * 0.42, brush_scale * 0.42, brush_scale * 0.42)
    nt.links.new(tc.outputs["Object"], mp_macro.inputs["Vector"])
    tex_macro = nt.nodes.new("ShaderNodeTexImage")
    tex_macro.image = img
    tex_macro.projection = "BOX"
    tex_macro.projection_blend = 0.28
    nt.links.new(mp_macro.outputs["Vector"], tex_macro.inputs["Vector"])

    mp_fine = nt.nodes.new("ShaderNodeMapping")
    mp_fine.inputs["Scale"].default_value = (brush_scale * 1.45, brush_scale * 1.45, brush_scale * 1.45)
    nt.links.new(tc.outputs["Object"], mp_fine.inputs["Vector"])
    tex_fine = nt.nodes.new("ShaderNodeTexImage")
    tex_fine.image = img
    tex_fine.projection = "BOX"
    tex_fine.projection_blend = 0.22
    nt.links.new(mp_fine.outputs["Vector"], tex_fine.inputs["Vector"])

    # Macro weathering noise
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = brush_scale * 0.55
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.65
    nt.links.new(geom.outputs["Position"], noise.inputs["Vector"])

    # Combine macro strokes (55%) + fine strokes (25%) + weathering noise (20%)
    mix_b1 = nt.nodes.new("ShaderNodeMix")
    mix_b1.data_type = "FLOAT"
    mix_b1.inputs["Factor"].default_value = 0.35
    nt.links.new(tex_macro.outputs["Color"], mix_b1.inputs["A"])
    nt.links.new(tex_fine.outputs["Color"], mix_b1.inputs["B"])

    mix_b2 = nt.nodes.new("ShaderNodeMix")
    mix_b2.data_type = "FLOAT"
    mix_b2.inputs["Factor"].default_value = 0.28
    nt.links.new(mix_b1.outputs["Result"], mix_b2.inputs["A"])
    nt.links.new(noise.outputs["Fac"], mix_b2.inputs["B"])

    # Base painterly color mix (cool dark <-> warm light)
    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = "RGBA"
    mix_col.inputs["A"].default_value = cool_dark
    mix_col.inputs["B"].default_value = warm_light
    nt.links.new(mix_b2.outputs["Result"], mix_col.inputs["Factor"])
    cur_col = mix_col.outputs["Result"]

    # Pointiness edge-wear highlight (sun-bleached ceramic/metal chamfer edges!)
    if edge_wear_strength > 0.0:
        pt_ramp = nt.nodes.new("ShaderNodeMapRange")
        pt_ramp.inputs["From Min"].default_value = 0.515
        pt_ramp.inputs["From Max"].default_value = 0.575
        pt_ramp.inputs["To Min"].default_value = 0.0
        pt_ramp.inputs["To Max"].default_value = edge_wear_strength
        nt.links.new(geom.outputs["Pointiness"], pt_ramp.inputs["Value"])
        mix_edge = nt.nodes.new("ShaderNodeMix")
        mix_edge.data_type = "RGBA"
        mix_edge.inputs["B"].default_value = (
            min(1.0, warm_light[0] * 1.25 + 0.06),
            min(1.0, warm_light[1] * 1.20 + 0.05),
            min(1.0, warm_light[2] * 1.10 + 0.02),
            1.0,
        )
        nt.links.new(pt_ramp.outputs["Result"], mix_edge.inputs["Factor"])
        nt.links.new(cur_col, mix_edge.inputs["A"])
        cur_col = mix_edge.outputs["Result"]

    # Physical Cycles Ambient Occlusion darkening crevices & masonry seams into cool deep slate!
    if ao_darkening > 0.0:
        ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao.samples = 4
        ao.inputs["Distance"].default_value = 3.2
        ao_pow = nt.nodes.new("ShaderNodeMath")
        ao_pow.operation = "POWER"
        ao_pow.inputs[1].default_value = 1.65
        nt.links.new(ao.outputs["AO"], ao_pow.inputs[0])

        ao_fac = nt.nodes.new("ShaderNodeMapRange")
        ao_fac.inputs["From Min"].default_value = 0.0
        ao_fac.inputs["From Max"].default_value = 1.0
        ao_fac.inputs["To Min"].default_value = ao_darkening
        ao_fac.inputs["To Max"].default_value = 0.0
        nt.links.new(ao_pow.outputs["Value"], ao_fac.inputs["Value"])

        mix_ao = nt.nodes.new("ShaderNodeMix")
        mix_ao.data_type = "RGBA"
        mix_ao.inputs["B"].default_value = (0.015, 0.028, 0.055, 1.0)  # deep marine indigo-slate crevice!
        nt.links.new(ao_fac.outputs["Result"], mix_ao.inputs["Factor"])
        nt.links.new(cur_col, mix_ao.inputs["A"])
        cur_col = mix_ao.outputs["Result"]

    # Height-driven Marine Tidal Splash Zone (0..1.7 m above sea_y = -4.2 m):
    # dark glistening wet stone + greenish-brown marine algae tide line + white salt crust!
    cur_rough_mr = nt.nodes.new("ShaderNodeMapRange")
    cur_rough_mr.inputs["To Min"].default_value = max(0.18, roughness - 0.16)
    cur_rough_mr.inputs["To Max"].default_value = min(0.96, roughness + 0.15)
    nt.links.new(mix_b2.outputs["Result"], cur_rough_mr.inputs["Value"])
    cur_rough = cur_rough_mr.outputs["Result"]

    if enable_tidal_zone:
        sep_z = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(geom.outputs["Position"], sep_z.inputs["Vector"])

        # Wave-splash noise perturbing the tide height by +-0.40 m organically!
        n_tide = nt.nodes.new("ShaderNodeTexNoise")
        n_tide.inputs["Scale"].default_value = 0.18
        n_tide.inputs["Detail"].default_value = 6.0
        nt.links.new(geom.outputs["Position"], n_tide.inputs["Vector"])

        tide_jit = nt.nodes.new("ShaderNodeMapRange")
        tide_jit.inputs["From Min"].default_value = 0.0
        tide_jit.inputs["From Max"].default_value = 1.0
        tide_jit.inputs["To Min"].default_value = -0.38
        tide_jit.inputs["To Max"].default_value = 0.42
        nt.links.new(n_tide.outputs["Fac"], tide_jit.inputs["Value"])

        h_above = nt.nodes.new("ShaderNodeMath")
        h_above.operation = "SUBTRACT"
        h_above.inputs[1].default_value = sea_y
        nt.links.new(sep_z.outputs["Z"], h_above.inputs[0])

        h_pert = nt.nodes.new("ShaderNodeMath")
        h_pert.operation = "ADD"
        nt.links.new(h_above.outputs["Value"], h_pert.inputs[0])
        nt.links.new(tide_jit.outputs["Result"], h_pert.inputs[1])

        h_norm = nt.nodes.new("ShaderNodeMapRange")
        h_norm.inputs["From Min"].default_value = 0.0
        h_norm.inputs["From Max"].default_value = 2.4
        nt.links.new(h_pert.outputs["Value"], h_norm.inputs["Value"])

        # 1) Salt-crust weathered pale band strictly at h in 1.1..2.0 m (0.0 at top so dry deck stays clean!)
        salt_r = nt.nodes.new("ShaderNodeValToRGB")
        salt_r.color_ramp.elements[0].position = 0.0
        salt_r.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
        salt_r.color_ramp.elements[-1].position = 0.92
        salt_r.color_ramp.elements[-1].color = (0.0, 0.0, 0.0, 1.0)
        e_s1 = salt_r.color_ramp.elements.new(0.45)
        e_s1.color = (0.0, 0.0, 0.0, 1.0)
        e_s2 = salt_r.color_ramp.elements.new(0.66)
        e_s2.color = (0.28, 0.28, 0.28, 1.0)
        nt.links.new(h_norm.outputs["Result"], salt_r.inputs["Fac"])

        mix_salt = nt.nodes.new("ShaderNodeMix")
        mix_salt.data_type = "RGBA"
        mix_salt.inputs["B"].default_value = (0.58, 0.56, 0.50, 1.0)
        nt.links.new(salt_r.outputs["Color"], mix_salt.inputs["Factor"])
        nt.links.new(cur_col, mix_salt.inputs["A"])
        cur_col = mix_salt.outputs["Result"]

        # 2) Greenish-brown marine algae/barnacle band strictly at h in 0.0..1.15 m (0.0 above 1.2 m!)
        alg_r = nt.nodes.new("ShaderNodeValToRGB")
        alg_r.color_ramp.elements[0].position = 0.0
        alg_r.color_ramp.elements[0].color = (0.35, 0.35, 0.35, 1.0)
        alg_r.color_ramp.elements[-1].position = 0.52
        alg_r.color_ramp.elements[-1].color = (0.0, 0.0, 0.0, 1.0)
        e_a1 = alg_r.color_ramp.elements.new(0.24)
        e_a1.color = (0.62, 0.62, 0.62, 1.0)
        nt.links.new(h_norm.outputs["Result"], alg_r.inputs["Fac"])

        mix_alg = nt.nodes.new("ShaderNodeMix")
        mix_alg.data_type = "RGBA"
        mix_alg.inputs["B"].default_value = (0.036, 0.058, 0.034, 1.0)  # dark wet marine moss/kelp band at sea level ONLY!
        nt.links.new(alg_r.outputs["Color"], mix_alg.inputs["Factor"])
        nt.links.new(cur_col, mix_alg.inputs["A"])
        cur_col = mix_alg.outputs["Result"]

        # 3) Wet darkened splash zone (0..1.55 m above sea) — darkens albedo strongly & adds wet glaze!
        wet_fac = nt.nodes.new("ShaderNodeMapRange")
        wet_fac.inputs["From Min"].default_value = 0.0
        wet_fac.inputs["From Max"].default_value = 1.55
        wet_fac.inputs["To Min"].default_value = 0.74
        wet_fac.inputs["To Max"].default_value = 0.0
        nt.links.new(h_pert.outputs["Value"], wet_fac.inputs["Value"])

        mix_wet = nt.nodes.new("ShaderNodeMix")
        mix_wet.data_type = "RGBA"
        mix_wet.inputs["B"].default_value = (0.016, 0.028, 0.034, 1.0)  # deep glistening wet charcoal-teal basalt
        nt.links.new(wet_fac.outputs["Result"], mix_wet.inputs["Factor"])
        nt.links.new(cur_col, mix_wet.inputs["A"])
        cur_col = mix_wet.outputs["Result"]

        mix_r_wet = nt.nodes.new("ShaderNodeMix")
        mix_r_wet.data_type = "FLOAT"
        mix_r_wet.inputs["B"].default_value = 0.16
        nt.links.new(wet_fac.outputs["Result"], mix_r_wet.inputs["Factor"])
        nt.links.new(cur_rough, mix_r_wet.inputs["A"])
        cur_rough = mix_r_wet.outputs["Result"]

    nt.links.new(cur_col, bsdf.inputs["Base Color"])
    nt.links.new(cur_rough, bsdf.inputs["Roughness"])

    # Sculptural impasto brushstroke bump
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.12
    nt.links.new(mix_b1.outputs["Result"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    if emissive_rgb is not None and emissive_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = (_s2l(emissive_rgb[0]), _s2l(emissive_rgb[1]), _s2l(emissive_rgb[2]), 1.0)
        bsdf.inputs["Emission Strength"].default_value = emissive_strength

    _add_underwater_clip_wrapper(nt, bsdf.outputs["BSDF"], out, sea_y=sea_y)
    return mat


# ---------------------------------------------------------------------------
# Geometry Helpers (Strict local-pivot transform_apply!)
# ---------------------------------------------------------------------------
def add_box(
    col: bpy.types.Collection,
    name: str,
    center_sf: Sequence[float],
    size_sf: Sequence[float],
    mat: bpy.types.Material,
    rot_sf_euler_deg: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    parent: Optional[bpy.types.Object] = None,
    bevel_w: float = 0.06,
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=sf_to_bl(center_sf))
    o = bpy.context.active_object
    o.name = name
    o.scale = (float(size_sf[0]), float(size_sf[2]), float(size_sf[1]))
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    rx, ry, rz = [math.radians(a) for a in rot_sf_euler_deg]
    o.rotation_euler = (rx, -rz, ry)
    if bevel_w > 0.0:
        mod = o.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel_w
        mod.segments = 2
    o.data.materials.append(mat)
    for c in list(o.users_collection):
        c.objects.unlink(o)
    col.objects.link(o)
    if parent is not None:
        o.parent = parent
    return o


def add_cylinder_between_sf(
    col: bpy.types.Collection,
    name: str,
    p0_sf: Sequence[float],
    p1_sf: Sequence[float],
    radius: float,
    mat: bpy.types.Material,
    vertices: int = 8,
    parent: Optional[bpy.types.Object] = None,
) -> bpy.types.Object:
    a = sf_to_bl(p0_sf)
    b = sf_to_bl(p1_sf)
    diff = b - a
    length = diff.length
    mid = (a + b) * 0.5
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=length, location=mid)
    o = bpy.context.active_object
    o.name = name
    o.rotation_euler = diff.normalized().to_track_quat("Z", "Y").to_euler()
    o.data.materials.append(mat)
    for c in list(o.users_collection):
        c.objects.unlink(o)
    col.objects.link(o)
    if parent is not None:
        o.parent = parent
    return o


def add_riprap_boulder(
    col: bpy.types.Collection,
    name: str,
    center_sf: Sequence[float],
    scale_sf: Sequence[float],
    mat: bpy.types.Material,
    rng: random.Random,
) -> bpy.types.Object:
    """Create angular, faceted coastal volcanic basalt armor boulder (non-smooth painterly silhouette!)."""
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.0, location=sf_to_bl(center_sf))
    o = bpy.context.active_object
    o.name = name
    # Deterministic angular rock vertex jitter (gives genuine faceted coastal boulder planes catching sunlight!)
    for v in o.data.vertices:
        nx, ny, nz = v.co.x, v.co.y, v.co.z
        f = 0.78 + 0.42 * math.sin(nx * 3.7 + rng.uniform(0, 0.2)) * math.cos(ny * 2.9 - nz * 4.1)
        f += rng.uniform(-0.18, 0.18)
        v.co.x *= scale_sf[0] * f
        v.co.y *= scale_sf[2] * f
        v.co.z *= scale_sf[1] * (0.75 + 0.35 * max(0.0, nz + 0.4)) * f
    o.rotation_euler = (rng.uniform(-0.25, 0.25), rng.uniform(-0.25, 0.25), rng.uniform(0, math.tau))
    # Flat-shaded facets give authentic impasto knife-plane coastal rock look!
    for poly in o.data.polygons:
        poly.use_smooth = False
    o.data.materials.append(mat)
    for c in list(o.users_collection):
        c.objects.unlink(o)
    col.objects.link(o)
    return o


def _import_glb_meshes(glb_path: Path, tag: str) -> List[bpy.types.Mesh]:
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(glb_path))
    added = [o for o in bpy.data.objects if o not in before]
    bpy.context.view_layer.update()
    meshes: List[bpy.types.Mesh] = []
    for o in added:
        if o.type == "MESH":
            m = o.data.copy()
            m.name = f"H4_{tag}_{len(meshes)}"
            m.transform(o.matrix_world)
            meshes.append(m)
    for o in added:
        bpy.data.objects.remove(o, do_unlink=True)
    return meshes


# ---------------------------------------------------------------------------
# Build Master Upgraded Style E Parametric Coastal Anchor Scene (.blend)
# ---------------------------------------------------------------------------
def build_h6b_style_e_blend(h6_spec: dict, save_path: Path) -> Dict[str, object]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = "H6b_Coast_Anchor_StyleE"

    sea_y = float(h6_spec["facility_and_site"]["sea_level_y_m"])
    scene["facility_id"] = h6_spec["facility_and_site"]["facility_id"]
    scene["anchor_id"] = h6_spec["facility_and_site"]["anchor_id"]
    scene["maint_deck_y_m"] = float(h6_spec["parametric_anchor_components"]["independent_ground_structures"]["maint_deck_01"]["default_y_m"])
    scene["sea_level_y_m"] = sea_y

    # -----------------------------------------------------------------------
    # Style E Chiaroscuro Equatorial Daylight Lighting (Strong Warm Right Key vs Cool Cobalt Left Shadow!)
    # -----------------------------------------------------------------------
    world = bpy.data.worlds.new("StyleE_Equatorial_Coast_Sky")
    scene.world = world
    world.use_nodes = True
    wn = world.node_tree.nodes
    wl = world.node_tree.links
    wn.clear()
    w_out = wn.new("ShaderNodeOutputWorld")
    w_bg = wn.new("ShaderNodeBackground")
    w_bg.inputs["Strength"].default_value = 0.40  # Controlled cool sky fill so shadow side keeps rich painterly depth!
    tc = wn.new("ShaderNodeTexCoord")
    sep = wn.new("ShaderNodeSeparateXYZ")
    ramp = wn.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.42
    ramp.color_ramp.elements[0].color = (0.03, 0.14, 0.22, 1.0)   # deep turquoise ocean ambient below
    e_mid = ramp.color_ramp.elements.new(0.52)
    e_mid.color = (0.20, 0.42, 0.64, 1.0)                          # cool marine horizon blue
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = (0.04, 0.15, 0.44, 1.0)    # deep cobalt zenith
    mr = wn.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = -1.0
    mr.inputs["From Max"].default_value = 1.0
    wl.new(tc.outputs["Generated"], sep.inputs["Vector"])
    wl.new(sep.outputs["Z"], mr.inputs["Value"])
    wl.new(mr.outputs["Result"], ramp.inputs["Fac"])
    wl.new(ramp.outputs["Color"], w_bg.inputs["Color"])
    wl.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

    # Primary Warm Golden Sun — strictly locked to H5/H4b/H6 sun_dir_world = [0.780146, 0.340064, 0.525098]
    sun_data = bpy.data.lights.new("Sun_Starfire_Equatorial", type="SUN")
    sun_data.energy = 8.4
    sun_data.angle = math.radians(0.85)
    sun_data.color = (1.0, 0.89, 0.70)
    sun_obj = bpy.data.objects.new("Sun_Starfire_Equatorial", sun_data)
    scene.collection.objects.link(sun_obj)
    set_sun_sf(sun_obj, h6_spec["lighting_and_palette"]["sun_dir_world_sf"])

    # Focused Seaward Right-Below Turquoise Sun-Glint Bounce (ONLY illuminates right-seaward underside, NEVER washes out left shadow!)
    sea_fill = bpy.data.lights.new("Sea_Turquoise_Glint_Bounce", type="SUN")
    sea_fill.energy = 0.45
    sea_fill.angle = math.radians(38.0)
    sea_fill.color = (0.28, 0.78, 0.88)
    sea_fill.use_shadow = False
    sf_obj = bpy.data.objects.new("Sea_Turquoise_Glint_Bounce", sea_fill)
    scene.collection.objects.link(sf_obj)
    set_sun_sf(sf_obj, [0.76, -0.55, 0.35])

    # -----------------------------------------------------------------------
    # Style E F1 Materials (Unified with H4/H4d Palette + Impasto Brush + Tidal Weathering!)
    # -----------------------------------------------------------------------
    mat_ceramic = make_style_e_mat("Mat_StyleE_BoneCeramic", (0.885, 0.855, 0.782), roughness=0.68, metallic=0.05, brush_scale=0.11, brush_contrast=0.30, bump_strength=0.30, ao_darkening=0.52, edge_wear_strength=0.26, sea_y=sea_y)
    mat_graphite = make_style_e_mat("Mat_StyleE_GraphiteSteel", (0.225, 0.252, 0.290), roughness=0.44, metallic=0.72, brush_scale=0.15, brush_contrast=0.30, bump_strength=0.24, ao_darkening=0.55, edge_wear_strength=0.30, sea_y=sea_y)
    mat_ochre = make_style_e_mat("Mat_StyleE_OchreMaint", (0.835, 0.585, 0.185), roughness=0.38, metallic=0.38, brush_scale=0.16, brush_contrast=0.32, bump_strength=0.26, ao_darkening=0.46, edge_wear_strength=0.28, sea_y=sea_y)
    mat_basalt_deck = make_style_e_mat("Mat_StyleE_BasaltQuay", (0.40, 0.38, 0.34), roughness=0.84, metallic=0.02, brush_scale=0.055, brush_contrast=0.40, bump_strength=0.48, enable_tidal_zone=True, ao_darkening=0.58, edge_wear_strength=0.24, sea_y=sea_y)
    mat_basalt_wall = make_style_e_mat("Mat_StyleE_BasaltSeawall", (0.31, 0.315, 0.30), roughness=0.78, metallic=0.03, brush_scale=0.065, brush_contrast=0.42, bump_strength=0.55, enable_tidal_zone=True, ao_darkening=0.62, edge_wear_strength=0.22, sea_y=sea_y)
    mat_riprap = make_style_e_mat("Mat_StyleE_VolcanicRiprap", (0.27, 0.26, 0.24), roughness=0.82, metallic=0.02, brush_scale=0.12, brush_contrast=0.46, bump_strength=0.62, enable_tidal_zone=True, ao_darkening=0.65, edge_wear_strength=0.25, sea_y=sea_y)
    mat_concrete = make_style_e_mat("Mat_StyleE_VaultConcrete", (0.64, 0.61, 0.545), roughness=0.82, metallic=0.03, brush_scale=0.085, brush_contrast=0.32, bump_strength=0.36, enable_tidal_zone=True, ao_darkening=0.54, edge_wear_strength=0.20, sea_y=sea_y)
    mat_rubber = make_style_e_mat("Mat_StyleE_HarborFender", (0.11, 0.12, 0.14), roughness=0.72, metallic=0.05, brush_scale=0.20, brush_contrast=0.22, bump_strength=0.20, enable_tidal_zone=True, ao_darkening=0.50, sea_y=sea_y)
    mat_timber = make_style_e_mat("Mat_StyleE_MarineTimber", (0.46, 0.36, 0.24), roughness=0.80, metallic=0.02, brush_scale=0.14, brush_contrast=0.38, bump_strength=0.42, enable_tidal_zone=True, ao_darkening=0.55, sea_y=sea_y)
    mat_beacon = make_style_e_mat("Mat_StyleE_AmberBeacon", (0.98, 0.84, 0.54), roughness=0.22, metallic=0.1, emissive_rgb=(1.0, 0.80, 0.42), emissive_strength=6.5, sea_y=sea_y)
    mat_kiosk_warm = make_style_e_mat("Mat_StyleE_KioskInteriorGlow", (0.95, 0.76, 0.42), roughness=0.20, metallic=0.1, emissive_rgb=(1.0, 0.78, 0.40), emissive_strength=2.8, sea_y=sea_y)
    mat_dark_void = make_style_e_mat("Mat_StyleE_VaultPortal", (0.045, 0.062, 0.095), roughness=0.88, metallic=0.08, sea_y=sea_y)
    mat_glass = make_style_e_mat("Mat_StyleE_TintedGlass", (0.12, 0.24, 0.34), roughness=0.12, metallic=0.68, brush_contrast=0.10, bump_strength=0.03, sea_y=sea_y)
    mat_tether = make_style_e_mat("Mat_StyleE_CarbonTether", (0.13, 0.155, 0.20), roughness=0.40, metallic=0.55, brush_scale=0.25, brush_contrast=0.18, bump_strength=0.10, sea_y=sea_y)

    # Clean Semantic Collections
    col_quay = bpy.data.collections.new("01_Quay_Piers_Riprap_SeaContact")
    col_anchor = bpy.data.collections.new("02_Anchor_Structure_And_H4_Interfaces")
    col_maint = bpy.data.collections.new("03_Maint_Deck_Ochre_Editable")
    col_service = bpy.data.collections.new("04_Service_Scale_Reference")
    col_tether = bpy.data.collections.new("05_Vertical_Tether_Zenith")
    col_env = bpy.data.collections.new("06_Env_WavyOceanHoldout_And_Guides")
    for c in [col_quay, col_anchor, col_maint, col_service, col_tether, col_env]:
        scene.collection.children.link(c)

    rng = random.Random(20261216)

    # -----------------------------------------------------------------------
    # 1. Stepped Octagonal Basalt Marine Caisson + Masonry Grooves + Riprap Armor Boulders!
    # -----------------------------------------------------------------------
    # Extends deep to y = -8.5 m so wavy sea holdout at y = -4.2 m slices it cleanly!
    for idx, (rad, y_bot, y_top, m_use) in enumerate([
        (39.4, -8.5, -3.1, mat_basalt_wall),
        (37.0, -3.1, -1.9, mat_basalt_wall),
        (35.1, -1.9, -0.85, mat_basalt_deck),
        (33.6, -0.85, 0.0, mat_basalt_deck),
    ]):
        h_c = y_top - y_bot
        bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=rad, depth=h_c, location=sf_to_bl([0.0, 0.5 * (y_bot + y_top), 0.0]))
        co = bpy.context.active_object
        co.name = f"Quay_Caisson_Tier_{idx}"
        co.rotation_euler = (0.0, 0.0, math.radians(22.5))
        be = co.modifiers.new("Bevel", "BEVEL"); be.width = 0.20; be.segments = 2
        co.data.materials.append(m_use)
        scene.collection.objects.unlink(co); col_quay.objects.link(co)

    # Vertical stone-masonry buttress ribs & dark rubber harbor fenders around the octagonal seawall!
    for side_i in range(8):
        ang = math.radians(side_i * 45.0)
        nx, nz = math.cos(ang), math.sin(ang)
        tx, tz = -nz, nx
        for off in [-9.0, 0.0, 9.0]:
            fx = nx * 36.6 + tx * off
            fz = nz * 36.6 + tz * off
            # Skip causeway attachment face on left-front (-X/+Z)
            if fx < -24.0 and fz > 10.0:
                continue
            add_box(col_quay, f"Seawall_Fender_{side_i}_{int(off)}", [fx, -2.5, fz], [0.85, 3.4, 0.95], mat_rubber, rot_sf_euler_deg=(0.0, -side_i * 45.0, 0.0), bevel_w=0.08)
            add_box(col_quay, f"Seawall_ButtressRib_{side_i}_{int(off)}", [nx * 35.4 + tx * (off + 4.5), -1.4, nz * 35.4 + tz * (off + 4.5)], [1.1, 2.5, 1.4], mat_basalt_wall, rot_sf_euler_deg=(0.0, -side_i * 45.0, 0.0), bevel_w=0.08)

    # Mooring bollards & perimeter safety stanchion railings around quay apron!
    for ang_deg in range(0, 360, 45):
        ar = math.radians(ang_deg + 22.5)
        bx, bz = 30.8 * math.cos(ar), 30.8 * math.sin(ar)
        add_box(col_quay, f"Bollard_Base_{ang_deg}", [bx, 0.25, bz], [1.4, 0.5, 1.4], mat_graphite, bevel_w=0.06)
        add_cylinder_between_sf(col_quay, f"Bollard_Post_{ang_deg}", [bx, 0.3, bz], [bx, 1.25, bz], radius=0.38, mat=mat_graphite, vertices=8)
        # Perimeter handrail stanchions between corners (skipping causeway entry gap)
        ar2 = math.radians(ang_deg + 67.5)
        p_a = [32.4 * math.cos(ar), 0.0, 32.4 * math.sin(ar)]
        p_b = [32.4 * math.cos(ar2), 0.0, 32.4 * math.sin(ar2)]
        mid_x, mid_z = 0.5 * (p_a[0] + p_b[0]), 0.5 * (p_a[2] + p_b[2])
        if mid_x < -20.0 and mid_z > 8.0:
            continue
        for k in range(5):
            t = (k + 0.5) / 5.0
            sx = p_a[0] + (p_b[0] - p_a[0]) * t
            sz = p_a[2] + (p_b[2] - p_a[2]) * t
            add_cylinder_between_sf(col_quay, f"Quay_RailPost_{ang_deg}_{k}", [sx, 0.0, sz], [sx, 1.15, sz], radius=0.08, mat=mat_graphite, vertices=6)
        add_cylinder_between_sf(col_quay, f"Quay_TopRail_{ang_deg}", [p_a[0], 1.12, p_a[2]], [p_b[0], 1.12, p_b[2]], radius=0.07, mat=mat_graphite, vertices=6)
        add_cylinder_between_sf(col_quay, f"Quay_MidRail_{ang_deg}", [p_a[0], 0.62, p_a[2]], [p_b[0], 0.62, p_b[2]], radius=0.05, mat=mat_graphite, vertices=6)

    # 68 Faceted Wet Volcanic Basalt Coastal Riprap Armor Boulders interlocking tightly against the seawall waterline!
    for bi in range(68):
        ang = (bi / 68.0) * math.tau + rng.uniform(-0.04, 0.04)
        rad = rng.uniform(35.8, 41.2)
        bx, bz = rad * math.cos(ang), rad * math.sin(ang)
        # Leave clear channel directly under causeway water span
        if bx < -28.0 and 14.0 < bz < 32.0:
            continue
        by = rng.uniform(-4.45, -2.85)
        sx = rng.uniform(2.2, 4.5)
        sy = rng.uniform(1.6, 3.1)
        sz = rng.uniform(2.2, 4.3)
        add_riprap_boulder(col_quay, f"Caisson_Riprap_{bi:02d}", [bx, by, bz], [sx, sy, sz], mat_riprap, rng)

    # -----------------------------------------------------------------------
    # 1B. Elevated Marine Concrete Viaduct Causeway + 6 Pairs of Submerged Bridge Piers + Shore Abutment!
    # -----------------------------------------------------------------------
    cw_ang = math.radians(14.0)
    cw_ux, cw_uz = -math.cos(cw_ang), math.sin(cw_ang)
    cw_nx, cw_nz = math.sin(cw_ang), math.cos(cw_ang)
    cw_len = 90.0
    cw_start = (-26.0, 18.0)
    cw_mid_x = cw_start[0] + cw_ux * (cw_len * 0.5)
    cw_mid_z = cw_start[1] + cw_uz * (cw_len * 0.5)

    # Elevated bridge deck slab (y = -0.80..0.0 m) + box-girder beam (y = -1.65..-0.80 m)
    # Leaves 2.55 m open wave & pier clearance above y = -4.2 m sea level!
    add_box(col_quay, "Causeway_Deck_Roadway", [cw_mid_x, -0.40, cw_mid_z], [cw_len, 0.80, 14.4], mat_basalt_deck, rot_sf_euler_deg=(0.0, 14.0, 0.0), bevel_w=0.10)
    add_box(col_quay, "Causeway_BoxGirder_Core", [cw_mid_x, -1.22, cw_mid_z], [cw_len, 0.88, 11.2], mat_basalt_wall, rot_sf_euler_deg=(0.0, 14.0, 0.0), bevel_w=0.10)
    add_box(col_quay, "Causeway_Curb_Front", [cw_mid_x + cw_nx * 6.85, 0.25, cw_mid_z + cw_nz * 6.85], [cw_len, 0.52, 0.65], mat_concrete, rot_sf_euler_deg=(0.0, 14.0, 0.0), bevel_w=0.05)
    add_box(col_quay, "Causeway_Curb_Back",  [cw_mid_x - cw_nx * 6.85, 0.25, cw_mid_z - cw_nz * 6.85], [cw_len, 0.52, 0.65], mat_concrete, rot_sf_euler_deg=(0.0, 14.0, 0.0), bevel_w=0.05)

    # Continuous Causeway Steel Guardrails & Stanchions
    for side_s, sign in [("Front", 1.0), ("Back", -1.0)]:
        r_p0 = [cw_start[0] + cw_nx * 7.0 * sign, 1.18, cw_start[1] + cw_nz * 7.0 * sign]
        r_p1 = [cw_start[0] + cw_ux * cw_len + cw_nx * 7.0 * sign, 1.18, cw_start[1] + cw_uz * cw_len + cw_nz * 7.0 * sign]
        add_cylinder_between_sf(col_quay, f"Causeway_TopRail_{side_s}", r_p0, r_p1, radius=0.08, mat=mat_graphite, vertices=6)
        r_m0 = [r_p0[0], 0.74, r_p0[2]]
        r_m1 = [r_p1[0], 0.74, r_p1[2]]
        add_cylinder_between_sf(col_quay, f"Causeway_MidRail_{side_s}", r_m0, r_m1, radius=0.055, mat=mat_graphite, vertices=6)
        for pi in range(18):
            dist = 4.0 + pi * 4.7
            px = cw_start[0] + cw_ux * dist + cw_nx * 7.0 * sign
            pz = cw_start[1] + cw_uz * dist + cw_nz * 7.0 * sign
            add_cylinder_between_sf(col_quay, f"Causeway_RailPost_{side_s}_{pi}", [px, 0.45, pz], [px, 1.22, pz], radius=0.075, mat=mat_graphite, vertices=6)

    # 6 Pairs of Massive Fluted Reinforced-Concrete Marine Bridge Piers plunging deep to y = -9.0 m!
    for pier_i, dist in enumerate([11.0, 22.0, 33.5, 45.0, 56.5, 68.0]):
        cx = cw_start[0] + cw_ux * dist
        cz = cw_start[1] + cw_uz * dist
        add_box(col_quay, f"Causeway_PierCapBeam_{pier_i}", [cx, -1.80, cz], [3.6, 1.05, 13.4], mat_concrete, rot_sf_euler_deg=(0.0, 14.0, 0.0), bevel_w=0.10)
        for leg_s, sgn in [("Sea", 1.0), ("Cove", -1.0)]:
            px = cx + cw_nx * 4.4 * sgn
            pz = cz + cw_nz * 4.4 * sgn
            # Upper concrete pier shaft (-1.8..-4.2 m)
            add_box(col_quay, f"Causeway_PierCol_{pier_i}_{leg_s}", [px, -3.1, pz], [2.9, 3.0, 3.1], mat_basalt_wall, rot_sf_euler_deg=(0.0, 14.0, 0.0), bevel_w=0.16)
            # Flared octagonal marine pile footing (-3.6..-9.0 m) sliced cleanly by wavy ocean at y=-4.2 m!
            bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=2.65, depth=5.6, location=sf_to_bl([px, -6.2, pz]))
            pf = bpy.context.active_object
            pf.name = f"Causeway_PierFoot_{pier_i}_{leg_s}"
            pf.data.materials.append(mat_basalt_wall)
            scene.collection.objects.unlink(pf); col_quay.objects.link(pf)
            # 3 riprap armor boulders hugging each pier base
            for ri in range(3):
                ra = rng.uniform(0, math.tau)
                rr = rng.uniform(2.2, 3.2)
                add_riprap_boulder(col_quay, f"Pier_Riprap_{pier_i}_{leg_s}_{ri}", [px + rr * math.cos(ra), rng.uniform(-4.45, -3.55), pz + rr * math.sin(ra)], [rng.uniform(1.1, 1.9), rng.uniform(0.9, 1.4), rng.uniform(1.1, 1.9)], mat_riprap, rng)

    # Stepped Coastal Stone Landing Abutment + Shore Riprap Revetment (strictly below deck y = -0.95 m -> ZERO Z-fighting!)
    ab_dist = 76.0
    ab_x = cw_start[0] + cw_ux * ab_dist
    ab_z = cw_start[1] + cw_uz * ab_dist
    add_box(col_quay, "Causeway_Shore_Abutment_Wall", [ab_x, -3.95, ab_z], [18.0, 6.0, 17.8], mat_basalt_wall, rot_sf_euler_deg=(0.0, 14.0, 0.0), bevel_w=0.22)
    add_box(col_quay, "Causeway_Shore_Abutment_WingF", [ab_x + cw_nx * 9.8, -3.7, ab_z + cw_nz * 9.8], [14.0, 5.4, 4.2], mat_basalt_wall, rot_sf_euler_deg=(0.0, 28.0, 0.0), bevel_w=0.20)
    add_box(col_quay, "Causeway_Shore_Abutment_WingB", [ab_x - cw_nx * 9.8, -3.7, ab_z - cw_nz * 9.8], [14.0, 5.4, 4.2], mat_basalt_wall, rot_sf_euler_deg=(0.0, -2.0, 0.0), bevel_w=0.20)
    for sri in range(20):
        along = rng.uniform(-12.0, 12.0)
        across = rng.choice([-1.0, 1.0]) * rng.uniform(7.2, 13.0)
        rx = ab_x + cw_ux * along + cw_nx * across
        rz = ab_z + cw_uz * along + cw_nz * across
        add_riprap_boulder(col_quay, f"Shore_Abutment_Riprap_{sri:02d}", [rx, rng.uniform(-4.4, -2.4), rz], [rng.uniform(1.8, 3.8), rng.uniform(1.4, 2.8), rng.uniform(1.8, 3.6)], mat_riprap, rng)

    # -----------------------------------------------------------------------
    # 1C. Pile-Supported Cove Boat-Landing Jetty + Moored Harbor Workboat (ZERO Unsupported Floating Strip!)
    # -----------------------------------------------------------------------
    # Shorter sturdy marine wharf (-34..-52 m, z=-7..-12 m) visibly standing on 5 pairs of submerged pilings!
    j_ang = math.radians(-12.0)
    j_ux, j_uz = -math.cos(j_ang), math.sin(j_ang)
    j_nx, j_nz = math.sin(j_ang), math.cos(j_ang)
    j_start = (-33.0, -7.5)
    j_len = 20.0
    j_mid_x = j_start[0] + j_ux * (j_len * 0.5)
    j_mid_z = j_start[1] + j_uz * (j_len * 0.5)
    add_box(col_quay, "Cove_Jetty_TimberDeck", [j_mid_x, -2.15, j_mid_z], [j_len, 0.55, 5.2], mat_timber, rot_sf_euler_deg=(0.0, -12.0, 0.0), bevel_w=0.06)
    add_box(col_quay, "Cove_Jetty_SteelBeamF", [j_mid_x + j_nx * 2.3, -2.55, j_mid_z + j_nz * 2.3], [j_len, 0.55, 0.45], mat_graphite, rot_sf_euler_deg=(0.0, -12.0, 0.0), bevel_w=0.04)
    add_box(col_quay, "Cove_Jetty_SteelBeamB", [j_mid_x - j_nx * 2.3, -2.55, j_mid_z - j_nz * 2.3], [j_len, 0.55, 0.45], mat_graphite, rot_sf_euler_deg=(0.0, -12.0, 0.0), bevel_w=0.04)
    for jp in range(5):
        jd = 2.5 + jp * 4.2
        jcx, jcz = j_start[0] + j_ux * jd, j_start[1] + j_uz * jd
        p_f = [jcx + j_nx * 2.15, -2.2, jcz + j_nz * 2.15]
        p_b = [jcx - j_nx * 2.15, -2.2, jcz - j_nz * 2.15]
        add_cylinder_between_sf(col_quay, f"Jetty_Piling_{jp}_F", [p_f[0], -8.5, p_f[2]], [p_f[0], -1.35, p_f[2]], radius=0.45, mat=mat_basalt_wall, vertices=8)
        add_cylinder_between_sf(col_quay, f"Jetty_Piling_{jp}_B", [p_b[0], -8.5, p_b[2]], [p_b[0], -1.35, p_b[2]], radius=0.45, mat=mat_basalt_wall, vertices=8)
        # Diagonal cross-brace between pilings
        add_cylinder_between_sf(col_quay, f"Jetty_CrossBrace_{jp}", [p_f[0], -3.9, p_f[2]], [p_b[0], -2.4, p_b[2]], radius=0.14, mat=mat_graphite, vertices=6)
        add_cylinder_between_sf(col_quay, f"Jetty_Bollard_{jp}", [p_f[0], -1.9, p_f[2]], [p_f[0], -1.2, p_f[2]], radius=0.22, mat=mat_ochre, vertices=8)

    # Small Moored Harbor Service Launch Boat beside the piled jetty (gives realistic coastal harbor life & waterline proof!)
    bx_b, bz_b = -46.0, -15.5
    add_box(col_quay, "Workboat_Hull", [bx_b, -3.95, bz_b], [8.2, 1.6, 3.1], mat_ceramic, rot_sf_euler_deg=(0.0, -14.0, 0.0), bevel_w=0.25)
    add_box(col_quay, "Workboat_Gunwale", [bx_b, -3.15, bz_b], [8.4, 0.35, 3.25], mat_ochre, rot_sf_euler_deg=(0.0, -14.0, 0.0), bevel_w=0.06)
    add_box(col_quay, "Workboat_Cabin", [bx_b + 0.8, -2.45, bz_b - 0.2], [3.0, 1.4, 2.2], mat_ceramic, rot_sf_euler_deg=(0.0, -14.0, 0.0), bevel_w=0.10)
    add_box(col_quay, "Workboat_Glass", [bx_b + 1.0, -2.30, bz_b - 0.2], [3.1, 0.65, 2.28], mat_glass, rot_sf_euler_deg=(0.0, -14.0, 0.0), bevel_w=0.03)

    # -----------------------------------------------------------------------
    # 2. Central Anchor Tension Vault + Imported H4 Precision Interfaces + Architectural Buttresses!
    # -----------------------------------------------------------------------
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=13.2, depth=8.2, location=sf_to_bl([0.0, 4.1, 0.0]))
    vo = bpy.context.active_object
    vo.name = "Anchor_Tension_Vault_Base"
    vo.rotation_euler = (0.0, 0.0, math.radians(22.5))
    be = vo.modifiers.new("Bevel", "BEVEL"); be.width = 0.28; be.segments = 2
    vo.data.materials.append(mat_concrete)
    scene.collection.objects.unlink(vo); col_anchor.objects.link(vo)

    # Vault cornice lip + recessed panel ribs
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=13.7, depth=0.85, location=sf_to_bl([0.0, 8.2, 0.0]))
    vc = bpy.context.active_object
    vc.name = "Anchor_Vault_Cornice"
    vc.rotation_euler = (0.0, 0.0, math.radians(22.5))
    vc.data.materials.append(mat_graphite)
    scene.collection.objects.unlink(vc); col_anchor.objects.link(vc)

    add_box(col_anchor, "Vault_Portal_Frame", [0.0, 3.2, 12.1], [9.6, 6.6, 2.4], mat_graphite, bevel_w=0.14)
    add_box(col_anchor, "Vault_Portal_Opening", [0.0, 2.8, 12.9], [7.2, 5.2, 1.2], mat_dark_void, bevel_w=0.05)
    add_box(col_anchor, "Vault_Portal_LintelLight", [0.0, 5.75, 13.35], [6.4, 0.28, 0.22], mat_beacon, bevel_w=0.02)

    # Import canonical read-only H4 precision interfaces
    h4_core_meshes = _import_glb_meshes(H4_MESH_DIR / "standard_segment_core.glb", "standard_segment_core")
    for i, m in enumerate(h4_core_meshes):
        o = bpy.data.objects.new(f"H4_Core_GuideTruss_{i}", m)
        o.location = sf_to_bl([0.0, 0.0, 0.0])
        col_anchor.objects.link(o)

    h4_ring_meshes = _import_glb_meshes(H4_MESH_DIR / "coupling_ring.glb", "coupling_ring")
    for i, m in enumerate(h4_ring_meshes):
        o = bpy.data.objects.new(f"H4_Upper_Tension_Collar_y38_{i}", m)
        o.location = sf_to_bl([0.0, 38.0, 0.0])
        col_anchor.objects.link(o)

    bpy.ops.mesh.primitive_torus_add(
        major_radius=11.4, minor_radius=1.65, major_segments=8, minor_segments=8,
        location=sf_to_bl([0.0, 27.5, 0.0]),
    )
    mid_ring = bpy.context.active_object
    mid_ring.name = "Anchor_Buttress_Crown_Ring_y27p5"
    mid_ring.rotation_euler = (0.0, 0.0, math.radians(22.5))
    mid_ring.data.materials.append(mat_graphite)
    scene.collection.objects.unlink(mid_ring); col_anchor.objects.link(mid_ring)

    # 4 Flared Monumental Architectural Buttress Legs (layered H-beam ribs + gusset shoes + hydraulic dampers!)
    for leg_i, az_deg in enumerate([42.0, 138.0, 222.0, 318.0]):
        ar = math.radians(az_deg)
        ux, uz = math.sin(ar), math.cos(ar)
        tx, tz = math.cos(ar), -math.sin(ar)  # lateral tangent across leg
        p_foot = [ux * 25.2, 0.0, uz * 25.2]
        p_top = [ux * 10.6, 28.2, uz * 10.6]

        # Multi-tiered anchor shoe baseplate + structural gussets
        add_box(col_anchor, f"Buttress_Shoe_Plinth_{leg_i}", [ux * 25.4, 0.55, uz * 25.4], [9.2, 1.1, 9.2], mat_basalt_wall, rot_sf_euler_deg=(0.0, -az_deg, 0.0), bevel_w=0.14)
        add_box(col_anchor, f"Buttress_Shoe_Housing_{leg_i}", [ux * 25.2, 2.75, uz * 25.2], [7.6, 4.4, 7.6], mat_graphite, rot_sf_euler_deg=(0.0, -az_deg, 0.0), bevel_w=0.22)
        add_box(col_anchor, f"Buttress_Shoe_Cap_{leg_i}", [ux * 24.4, 5.1, uz * 24.4], [6.2, 0.85, 6.2], mat_ceramic, rot_sf_euler_deg=(0.0, -az_deg, 0.0), bevel_w=0.10)
        # Twin outer structural damper pistons flanking each shoe!
        for ds in [-1.0, 1.0]:
            add_cylinder_between_sf(
                col_anchor, f"Buttress_Damper_{leg_i}_{int(ds)}",
                [ux * 27.6 + tx * 2.8 * ds, 0.8, uz * 27.6 + tz * 2.8 * ds],
                [ux * 21.8 + tx * 2.3 * ds, 9.6, uz * 21.8 + tz * 2.3 * ds],
                radius=0.52, mat=mat_graphite, vertices=8,
            )

        # Heavy graphite structural core + twin exposed side H-beam flange rails!
        add_cylinder_between_sf(col_anchor, f"Buttress_Core_{leg_i}", p_foot, p_top, radius=2.30, mat=mat_graphite, vertices=4)
        for fs in [-1.0, 1.0]:
            add_cylinder_between_sf(
                col_anchor, f"Buttress_FlangeRail_{leg_i}_{int(fs)}",
                [p_foot[0] + tx * 2.45 * fs, p_foot[1] + 2.5, p_foot[2] + tz * 2.45 * fs],
                [p_top[0] + tx * 1.95 * fs, p_top[1] - 0.5, p_top[2] + tz * 1.95 * fs],
                radius=0.45, mat=mat_graphite, vertices=4,
            )

        # 4 articulated bone-white ceramic weather-armor shields with crisp shadow gaps & graphite clamp bands!
        for seg_j, (t0, t1, r_sh) in enumerate([(0.16, 0.36, 2.85), (0.39, 0.58, 2.74), (0.61, 0.79, 2.63), (0.82, 0.96, 2.52)]):
            pa = [p_foot[k] + (p_top[k] - p_foot[k]) * t0 for k in range(3)]
            pb = [p_foot[k] + (p_top[k] - p_foot[k]) * t1 for k in range(3)]
            pa_o = [pa[0] + ux * 0.82, pa[1] + 0.55, pa[2] + uz * 0.82]
            pb_o = [pb[0] + ux * 0.82, pb[1] + 0.55, pb[2] + uz * 0.82]
            add_cylinder_between_sf(col_anchor, f"Buttress_CeramicShield_{leg_i}_{seg_j}", pa_o, pb_o, radius=r_sh, mat=mat_ceramic, vertices=4)
            # Dark graphite collar band between armor panels
            if seg_j < 3:
                pc = [p_foot[k] + (p_top[k] - p_foot[k]) * (t1 + 0.015) for k in range(3)]
                pd = [p_foot[k] + (p_top[k] - p_foot[k]) * (t1 + 0.025) for k in range(3)]
                add_cylinder_between_sf(col_anchor, f"Buttress_ClampBand_{leg_i}_{seg_j}", pc, pd, radius=r_sh + 0.15, mat=mat_graphite, vertices=4)

        p_mid = [0.5 * (p_foot[k] + p_top[k]) for k in range(3)]
        p_in = [ux * 9.8, 12.0, uz * 9.8]
        add_cylinder_between_sf(col_anchor, f"Buttress_InnerBrace_{leg_i}", p_mid, p_in, radius=0.88, mat=mat_graphite, vertices=6)

    for col_i, az_deg in enumerate([42.0, 138.0, 222.0, 318.0]):
        ar = math.radians(az_deg)
        ux, uz = math.sin(ar), math.cos(ar)
        add_cylinder_between_sf(col_anchor, f"Upper_Collar_Strut_{col_i}", [ux * 10.6, 27.5, uz * 10.6], [ux * 10.6, 38.0, uz * 10.6], radius=1.18, mat=mat_graphite, vertices=4)

    # -----------------------------------------------------------------------
    # 3. Editable Ochre-Gold Cantilevered Maintenance Platform (Root_maint_deck_01 — Upgraded Warren Truss!)
    # -----------------------------------------------------------------------
    maint_root = bpy.data.objects.new("Root_maint_deck_01", None)
    maint_y_default = float(h6_spec["parametric_anchor_components"]["independent_ground_structures"]["maint_deck_01"]["default_y_m"])
    maint_root.location = sf_to_bl([0.0, maint_y_default, 0.0])
    col_maint.objects.link(maint_root)

    add_box(col_maint, "MaintDeck_MainPlate", [21.5, 0.0, 0.0], [25.2, 1.30, 11.4], mat_ochre, parent=maint_root, bevel_w=0.08)
    add_box(col_maint, "MaintDeck_DeckGrate", [21.8, 0.68, 0.0], [24.2, 0.16, 10.2], mat_graphite, parent=maint_root, bevel_w=0.03)
    add_box(col_maint, "MaintDeck_SubFrame",  [21.0, -1.10, 0.0], [23.8, 0.90, 9.4], mat_graphite, parent=maint_root, bevel_w=0.06)

    # Open Warren Diagonal Steel Truss Lattice underneath the cantilevered platform!
    for dz in [-4.2, 4.2]:
        add_cylinder_between_sf(col_maint, f"MaintDeck_StrutMain_{dz}", [9.2, -9.8, dz], [32.6, -0.7, dz], radius=0.68, mat=mat_ochre, vertices=6, parent=maint_root)
        add_cylinder_between_sf(col_maint, f"MaintDeck_LowerChord_{dz}", [9.2, -5.2, dz], [26.0, -2.5, dz], radius=0.40, mat=mat_ochre, vertices=6, parent=maint_root)
        # 4 Warren diagonal truss web struts
        xs_w = [11.5, 16.5, 21.5, 26.5, 31.0]
        for wi in range(len(xs_w) - 1):
            x0, x1 = xs_w[wi], xs_w[wi + 1]
            y_bot0 = -9.8 + (x0 - 9.2) / (32.6 - 9.2) * 9.1
            y_bot1 = -9.8 + (x1 - 9.2) / (32.6 - 9.2) * 9.1
            add_cylinder_between_sf(col_maint, f"MaintDeck_WebV_{dz}_{wi}", [x0, y_bot0, dz], [x0, -0.7, dz], radius=0.28, mat=mat_graphite, vertices=6, parent=maint_root)
            add_cylinder_between_sf(col_maint, f"MaintDeck_WebD_{dz}_{wi}", [x0, y_bot0, dz], [x1, -0.7, dz], radius=0.26, mat=mat_ochre, vertices=6, parent=maint_root)

    add_box(col_maint, "MaintDeck_RootHousing", [11.0, 2.8, 0.0], [4.8, 4.8, 8.8], mat_ochre, parent=maint_root, bevel_w=0.10)
    add_box(col_maint, "MaintDeck_HousingWindow", [11.8, 3.3, 4.42], [2.4, 1.4, 0.15], mat_glass, parent=maint_root, bevel_w=0.02)

    # Open handrail stanchions + top/mid rails (no solid wall slab!)
    for r_y, r_rad, tag_r in [(1.85, 0.09, "Top"), (1.18, 0.06, "Mid")]:
        add_cylinder_between_sf(col_maint, f"MaintDeck_RailFront_{tag_r}", [9.2, r_y, 5.55], [33.9, r_y, 5.55], radius=r_rad, mat=mat_ochre, vertices=6, parent=maint_root)
        add_cylinder_between_sf(col_maint, f"MaintDeck_RailBack_{tag_r}",  [9.2, r_y, -5.55], [33.9, r_y, -5.55], radius=r_rad, mat=mat_ochre, vertices=6, parent=maint_root)
        add_cylinder_between_sf(col_maint, f"MaintDeck_RailTip_{tag_r}",   [33.9, r_y, -5.55], [33.9, r_y, 5.55], radius=r_rad, mat=mat_ochre, vertices=6, parent=maint_root)
    for pi in range(9):
        rx = 10.5 + pi * 2.92
        for sz in [-5.55, 5.55]:
            add_cylinder_between_sf(col_maint, f"MaintDeck_Post_{pi}_{int(sz)}", [rx, 0.65, sz], [rx, 1.92, sz], radius=0.08, mat=mat_ochre, vertices=6, parent=maint_root)

    # Detailed twin deck jib cranes with cab, counterweight, boom lattice & hoist cable!
    for ci, (cx, cz) in enumerate([(20.5, 2.5), (27.4, -2.3)]):
        add_box(col_maint, f"MaintDeck_CranePedestal_{ci}", [cx, 1.8, cz], [1.9, 2.4, 1.9], mat_graphite, parent=maint_root, bevel_w=0.06)
        add_box(col_maint, f"MaintDeck_CraneCab_{ci}", [cx - 0.3, 4.1, cz], [2.2, 2.2, 1.8], mat_ochre, parent=maint_root, bevel_w=0.08)
        add_box(col_maint, f"MaintDeck_CraneGlass_{ci}", [cx + 0.55, 4.3, cz], [0.65, 1.1, 1.55], mat_glass, parent=maint_root, bevel_w=0.02)
        add_cylinder_between_sf(col_maint, f"MaintDeck_CraneMast_{ci}", [cx, 4.8, cz], [cx, 7.6, cz], radius=0.42, mat=mat_ochre, vertices=6, parent=maint_root)
        add_cylinder_between_sf(col_maint, f"MaintDeck_CraneBoomA_{ci}", [cx, 6.8, cz - 0.35], [cx + 7.2, 8.6, cz], radius=0.26, mat=mat_ochre, vertices=6, parent=maint_root)
        add_cylinder_between_sf(col_maint, f"MaintDeck_CraneBoomB_{ci}", [cx, 6.8, cz + 0.35], [cx + 7.2, 8.6, cz], radius=0.26, mat=mat_ochre, vertices=6, parent=maint_root)
        add_cylinder_between_sf(col_maint, f"MaintDeck_CraneStay_{ci}", [cx - 1.2, 7.5, cz], [cx + 7.0, 8.6, cz], radius=0.09, mat=mat_graphite, vertices=6, parent=maint_root)
        add_cylinder_between_sf(col_maint, f"MaintDeck_CraneCable_{ci}", [cx + 6.9, 8.5, cz], [cx + 6.9, 3.6, cz], radius=0.06, mat=mat_graphite, vertices=6, parent=maint_root)
    for bi, (bx, bz) in enumerate([(33.8, 5.4), (33.8, -5.4), (22.5, 5.4)]):
        add_box(col_maint, f"MaintDeck_Beacon_{bi}", [bx, 2.35, bz], [0.58, 0.58, 0.58], mat_beacon, parent=maint_root, bevel_w=0.04)

    # -----------------------------------------------------------------------
    # 4. Detailed Waterfront Service Facility (Human/Engineering Scale Reference — Zero Plain Blocks!)
    # -----------------------------------------------------------------------
    # A. Port Control Kiosk (-22.0, 0.0, 20.5) with shade roof overhang, rafters, mullions, interior warm glow, door, stairs & radar dome!
    kx, kz = -22.0, 20.5
    k_rot = (0.0, 10.0, 0.0)
    add_box(col_service, "Service_Kiosk_Plinth", [kx, 0.25, kz], [8.4, 0.5, 5.8], mat_basalt_wall, rot_sf_euler_deg=k_rot, bevel_w=0.06)
    add_box(col_service, "Service_Kiosk_Body", [kx, 2.15, kz], [7.5, 3.4, 5.0], mat_ceramic, rot_sf_euler_deg=k_rot, bevel_w=0.08)
    add_box(col_service, "Service_Kiosk_InnerGlow", [kx, 2.55, kz], [7.1, 1.25, 4.6], mat_kiosk_warm, rot_sf_euler_deg=k_rot, bevel_w=0.02)
    add_box(col_service, "Service_Kiosk_GlassBand", [kx, 2.55, kz], [7.62, 1.30, 5.12], mat_glass, rot_sf_euler_deg=k_rot, bevel_w=0.02)
    # Crisp window mullions & cantilevered shade roof overhang
    for mx_off in [-2.6, -0.8, 1.0, 2.8]:
        add_box(col_service, f"Service_Kiosk_Mullion_{mx_off}", [kx + mx_off, 2.55, kz + 2.55], [0.22, 1.45, 0.22], mat_graphite, rot_sf_euler_deg=k_rot, bevel_w=0.02)
    add_box(col_service, "Service_Kiosk_RoofSlab", [kx, 4.05, kz], [9.4, 0.36, 6.8], mat_graphite, rot_sf_euler_deg=k_rot, bevel_w=0.06)
    add_box(col_service, "Service_Kiosk_RoofFascia", [kx, 4.28, kz], [9.5, 0.22, 6.9], mat_ochre, rot_sf_euler_deg=k_rot, bevel_w=0.03)
    add_box(col_service, "Service_Kiosk_HVAC", [kx + 1.8, 4.65, kz - 0.6], [1.8, 0.75, 1.4], mat_ceramic, rot_sf_euler_deg=k_rot, bevel_w=0.05)
    add_cylinder_between_sf(col_service, "Service_Kiosk_Mast", [kx - 2.4, 4.2, kz - 1.2], [kx - 2.4, 9.2, kz - 1.2], radius=0.14, mat=mat_graphite, vertices=6)
    add_box(col_service, "Service_Kiosk_Radar", [kx - 2.4, 8.9, kz - 1.2], [1.6, 0.25, 0.45], mat_ceramic, rot_sf_euler_deg=(0.0, 35.0, 0.0), bevel_w=0.03)
    add_box(col_service, "Service_Kiosk_Door", [kx + 3.78, 1.65, kz + 0.4], [0.18, 2.3, 1.15], mat_graphite, rot_sf_euler_deg=k_rot, bevel_w=0.02)

    # B. Detailed Ochre Dockside Utility Truck (-11.5, 0.0, 23.0) with cab, hood, bumper, tires & cargo crates!
    tx_c, tz_c = -11.5, 23.0
    t_rot = (0.0, 8.0, 0.0)
    add_box(col_service, "Service_Truck_Chassis", [tx_c, 0.65, tz_c], [5.4, 0.38, 1.95], mat_graphite, rot_sf_euler_deg=t_rot, bevel_w=0.04)
    add_box(col_service, "Service_Truck_Flatbed", [tx_c - 1.0, 1.08, tz_c + 0.14], [3.35, 0.52, 2.18], mat_ochre, rot_sf_euler_deg=t_rot, bevel_w=0.05)
    add_box(col_service, "Service_Truck_CargoCrateA", [tx_c - 1.5, 1.68, tz_c + 0.22], [1.35, 0.78, 1.55], mat_ceramic, rot_sf_euler_deg=t_rot, bevel_w=0.05)
    add_box(col_service, "Service_Truck_CargoCrateB", [tx_c - 0.3, 1.55, tz_c + 0.04], [0.90, 0.55, 1.35], mat_graphite, rot_sf_euler_deg=t_rot, bevel_w=0.04)
    add_box(col_service, "Service_Truck_CabLower", [tx_c + 1.45, 1.38, tz_c - 0.20], [1.75, 1.05, 2.08], mat_ochre, rot_sf_euler_deg=t_rot, bevel_w=0.08)
    add_box(col_service, "Service_Truck_CabUpper", [tx_c + 1.30, 2.12, tz_c - 0.18], [1.40, 0.85, 1.96], mat_ochre, rot_sf_euler_deg=t_rot, bevel_w=0.08)
    add_box(col_service, "Service_Truck_Windshield", [tx_c + 1.55, 2.12, tz_c - 0.22], [1.18, 0.62, 2.02], mat_glass, rot_sf_euler_deg=t_rot, bevel_w=0.02)
    add_box(col_service, "Service_Truck_Hood", [tx_c + 2.48, 1.24, tz_c - 0.35], [0.75, 0.78, 1.94], mat_ochre, rot_sf_euler_deg=t_rot, bevel_w=0.08)
    add_box(col_service, "Service_Truck_Bumper", [tx_c + 2.92, 0.82, tz_c - 0.42], [0.28, 0.32, 2.12], mat_graphite, rot_sf_euler_deg=t_rot, bevel_w=0.04)
    add_box(col_service, "Service_Truck_Beacon", [tx_c + 1.30, 2.65, tz_c - 0.18], [0.35, 0.24, 0.35], mat_beacon, rot_sf_euler_deg=t_rot, bevel_w=0.03)
    for wi, (wx, wz) in enumerate([(tx_c - 1.65, tz_c + 1.12), (tx_c - 1.65, tz_c - 0.78), (tx_c + 1.65, tz_c + 0.66), (tx_c + 1.65, tz_c - 1.24)]):
        add_cylinder_between_sf(col_service, f"Service_Truck_Tire_{wi}", [wx, 0.50, wz - 0.22], [wx, 0.50, wz + 0.22], radius=0.50, mat=mat_rubber, vertices=12)

    # C. Detailed Starboard Pier Jib Crane (+21.5, 0.0, +20.5 m)
    pcx, pcz = 21.5, 20.5
    add_box(col_service, "Pier_Crane_Pedestal", [pcx, 0.75, pcz], [3.6, 1.5, 3.6], mat_graphite, rot_sf_euler_deg=(0.0, -28.0, 0.0), bevel_w=0.08)
    add_box(col_service, "Pier_Crane_TurretCab", [pcx, 2.55, pcz], [3.0, 2.1, 2.5], mat_ochre, rot_sf_euler_deg=(0.0, -28.0, 0.0), bevel_w=0.08)
    add_box(col_service, "Pier_Crane_Glass", [pcx + 0.65, 2.75, pcz - 0.4], [1.4, 0.95, 2.56], mat_glass, rot_sf_euler_deg=(0.0, -28.0, 0.0), bevel_w=0.02)
    add_cylinder_between_sf(col_service, "Pier_Crane_BoomA", [pcx, 3.2, pcz - 0.35], [pcx + 6.8, 10.6, pcz - 3.2], radius=0.24, mat=mat_ochre, vertices=6)
    add_cylinder_between_sf(col_service, "Pier_Crane_BoomB", [pcx, 3.2, pcz + 0.35], [pcx + 6.8, 10.6, pcz - 3.2], radius=0.24, mat=mat_ochre, vertices=6)
    add_cylinder_between_sf(col_service, "Pier_Crane_Cable", [pcx + 6.6, 10.5, pcz - 3.1], [pcx + 6.6, 3.4, pcz - 3.1], radius=0.06, mat=mat_graphite, vertices=6)

    # Coastal Pier Light Poles with twin arm heads (cleanly flanking kiosk without obstructing it!)
    for li, (lx, lz) in enumerate([(-35.5, 25.8), (24.5, 17.5)]):
        add_cylinder_between_sf(col_service, f"Pier_LightPole_{li}", [lx, 0.0, lz], [lx, 9.2, lz], radius=0.14, mat=mat_graphite, vertices=6)
        add_box(col_service, f"Pier_LightArm_{li}", [lx, 9.15, lz], [1.2, 0.16, 0.18], mat_graphite, bevel_w=0.02)
        add_box(col_service, f"Pier_LightLamp_{li}", [lx, 9.05, lz], [0.85, 0.24, 0.32], mat_beacon, bevel_w=0.03)

    # -----------------------------------------------------------------------
    # 5. Continuous Vertical +Y Carbon Tether (Exact 1.30 m H4 tether_core.glb!)
    # -----------------------------------------------------------------------
    h4_tether_meshes = _import_glb_meshes(H4_MESH_DIR / "tether_core.glb", "tether_core")
    for ti, y_c in enumerate([900.0, 2700.0]):
        for mi, m in enumerate(h4_tether_meshes):
            m_copy = m.copy()
            m_copy.materials.clear()
            m_copy.materials.append(mat_tether)
            o = bpy.data.objects.new(f"H4_Tether_True1p30m_{ti}_{mi}", m_copy)
            o.location = sf_to_bl([0.0, y_c, 0.0])
            col_tether.objects.link(o)

    # Wrap imported H4 GLB materials with Style E AO & underwater clip too, and keep beacons crisp!
    for mat in bpy.data.materials:
        if not mat.use_nodes:
            continue
        if mat.node_tree.nodes.get("ClipBelowSea") is not None:
            continue
        nt = mat.node_tree
        out_n = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        bsdf_n = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf_n is not None:
            em = bsdf_n.inputs.get("Emission Strength")
            if em and em.default_value > 0.1:
                em.default_value = max(em.default_value, 4.0)
        if out_n is not None and bsdf_n is not None:
            _add_underwater_clip_wrapper(nt, bsdf_n.outputs["BSDF"], out_n, sea_y=sea_y)

    # -----------------------------------------------------------------------
    # 6. True 3D Wavy Ocean Surface Holdout Plane + Inland Headland Guides!
    # -----------------------------------------------------------------------
    mat_sea_guide = make_style_e_mat("Mat_Guide_Sea", (0.14, 0.56, 0.66), roughness=0.22, metallic=0.05, sea_y=sea_y)
    mat_cliff_guide = make_style_e_mat("Mat_Guide_Headland", (0.34, 0.44, 0.22), roughness=0.90, metallic=0.0, sea_y=sea_y)

    # Subdivided Wavy Ocean Holdout Mesh around the coastal anchor (-180..+120 m) + outer flat horizon apron (8,000 m)
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=140, y_subdivisions=140, size=320.0, location=sf_to_bl([-35.0, sea_y, 10.0]))
    wavy_sea = bpy.context.active_object
    wavy_sea.name = "Env_Ocean_WavyHoldout_Near"
    for v in wavy_sea.data.vertices:
        wx = v.co.x - 35.0
        wz = -(v.co.y - 10.0)
        # Gentle physical equatorial coastal waves (+-0.22 m) lapping irregularly around caisson & bridge piers!
        wave_h = (
            0.14 * math.sin(wx * 0.26 + wz * 0.18)
            + 0.08 * math.cos(wx * 0.54 - wz * 0.42)
            + 0.04 * math.sin(wx * 1.15 + wz * 0.90)
        )
        v.co.z = wave_h
    bpy.ops.object.shade_smooth()
    wavy_sea.data.materials.append(mat_sea_guide)
    scene.collection.objects.unlink(wavy_sea); col_env.objects.link(wavy_sea)

    bpy.ops.mesh.primitive_plane_add(size=8000.0, location=sf_to_bl([0.0, sea_y - 0.08, 0.0]))
    far_sea = bpy.context.active_object
    far_sea.name = "Env_Ocean_Plane_Far"
    far_sea.data.materials.append(mat_sea_guide)
    scene.collection.objects.unlink(far_sea); col_env.objects.link(far_sea)

    # Background headland bluff guides (strictly for water_mask holdout & clay proxy; foreground Shot 1 uses exact painted contour mask!)
    cliff_specs = [
        ("Env_Headland_MidLeft", [-155.0, 18.0,  15.0], [110.0, 56.0, 115.0]),
        ("Env_Headland_FarBack", [-220.0, 26.0, -140.0], [190.0, 82.0, 150.0]),
        ("Env_Headland_Ridge",   [-120.0, 14.0, -185.0], [140.0, 48.0, 95.0]),
    ]
    for cname, cpos, cdim in cliff_specs:
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=0.5, location=sf_to_bl(cpos))
        co = bpy.context.active_object
        co.name = cname
        co.scale = (cdim[0], cdim[2], cdim[1])
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        bpy.ops.object.shade_smooth()
        co.data.materials.append(mat_cliff_guide)
        scene.collection.objects.unlink(co); col_env.objects.link(co)

    # -----------------------------------------------------------------------
    # 7. Exact Locked Cameras from H6 (Zero Camera Drift!)
    # -----------------------------------------------------------------------
    cam_handles: Dict[str, bpy.types.Object] = {}
    for cam_key, cspec in h6_spec["cameras"].items():
        cd = bpy.data.cameras.new(cspec["id"])
        co = bpy.data.objects.new(cspec["id"], cd)
        scene.collection.objects.link(co)
        set_camera_sf(co, cspec["pos_sf_m"], cspec["tgt_sf_m"], cspec["fov_v_deg"], 1280, 720)
        cam_handles[cam_key] = co
    scene.camera = cam_handles["shot1_coast_establish"]

    configure_cycles(scene, 1280, 720, samples=36, transparent=False)
    save_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(save_path))
    print(f"[H6b] Saved upgraded Style E editable .blend -> {save_path}")

    return {
        "scene": scene,
        "cams": cam_handles,
        "cols": {
            "quay": col_quay,
            "anchor": col_anchor,
            "maint": col_maint,
            "service": col_service,
            "tether": col_tether,
            "env": col_env,
        },
    }


# ---------------------------------------------------------------------------
# Separated Multi-Pass Cycles Renderer
# ---------------------------------------------------------------------------
SKIP_EXISTING = False


def render_blender_to(scene: bpy.types.Scene, out_path: Path) -> None:
    if SKIP_EXISTING and out_path.exists() and out_path.stat().st_size > 1000:
        print(f"[H6b Skip] Reusing existing pass -> {out_path.name}")
        return
    out_path.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)


def _make_waterline_band_material(sea_y: float = -4.2) -> bpy.types.Material:
    """
    Pure emission mask shader highlighting ONLY exact 3D stone-meets-sea geometry within
    y_sf in [sea_y - 0.15, sea_y + 1.15 m] (peak 1.0 at exact sea_y = -4.2 m, 0.0 above -3.05 m!).
    Eliminates H6's fake upper-structure halo completely!
    """
    mat = bpy.data.materials.new("Mat_Waterline_Immersion_Mask")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 1.0

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Position"], sep.inputs["Vector"])

    # Height above sea_y: 0.0 at sea_y -> 1.0 at sea_y + 1.15 m
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = sea_y - 0.10
    mr.inputs["From Max"].default_value = sea_y + 1.25
    mr.inputs["To Min"].default_value = 1.0
    mr.inputs["To Max"].default_value = 0.0
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])

    # Only positive where Z >= sea_y - 0.15
    gt = nt.nodes.new("ShaderNodeMath")
    gt.operation = "GREATER_THAN"
    gt.inputs[1].default_value = sea_y - 0.25
    nt.links.new(sep.outputs["Z"], gt.inputs[0])

    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    nt.links.new(mr.outputs["Result"], mul.inputs[0])
    nt.links.new(gt.outputs["Value"], mul.inputs[1])

    nt.links.new(mul.outputs["Value"], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def run_build_and_guides(h6_spec: dict) -> None:
    t0 = time.perf_counter()
    blend_path = SCENES_DIR / "h6b_coast_anchor_station_styleE.blend"
    h = build_h6b_style_e_blend(h6_spec, blend_path)
    scene: bpy.types.Scene = h["scene"]  # type: ignore
    cols: Dict[str, bpy.types.Collection] = h["cols"]  # type: ignore
    cams: Dict[str, bpy.types.Object] = h["cams"]  # type: ignore

    mat_clay = bpy.data.materials.new("Mat_Proxy_Clay_H6b")
    mat_clay.use_nodes = True
    mat_clay.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.62, 0.64, 0.68, 1.0)
    mat_clay.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.78

    for shot_key, short in [("shot1_coast_establish", "shot1"), ("shot2_local_upward", "shot2")]:
        cspec = h6_spec["cameras"][shot_key]
        cam_obj = cams[shot_key]
        scene.camera = cam_obj
        set_camera_sf(cam_obj, cspec["pos_sf_m"], cspec["tgt_sf_m"], cspec["fov_v_deg"], 1280, 720)
        for c in cols.values():
            c.hide_render = False
        configure_cycles(scene, 1280, 720, samples=20, transparent=False)
        scene.view_layers[0].material_override = mat_clay
        render_blender_to(scene, PASSES_DIR / f"{short}_proxy_clay_720p.png")
        scene.view_layers[0].material_override = None

    print(f"[H6b Guides] Built Style E .blend + Clay Proxies in {time.perf_counter()-t0:.2f} s")


def render_passes_for_shot(
    h6_spec: dict,
    blend_path: Path,
    shot_key: str,
    short: str,
    width: int,
    height: int,
    samples: int = 36,
    render_shadow_off: bool = True,
    render_local_edit: bool = True,
) -> dict:
    t0 = time.perf_counter()
    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    scene = bpy.context.scene
    cspec = h6_spec["cameras"][shot_key]
    cam_obj = bpy.data.objects[cspec["id"]]
    scene.camera = cam_obj
    maint_root = bpy.data.objects["Root_maint_deck_01"]

    col_quay = bpy.data.collections["01_Quay_Piers_Riprap_SeaContact"]
    col_anchor = bpy.data.collections["02_Anchor_Structure_And_H4_Interfaces"]
    col_maint = bpy.data.collections["03_Maint_Deck_Ochre_Editable"]
    col_service = bpy.data.collections["04_Service_Scale_Reference"]
    col_tether = bpy.data.collections["05_Vertical_Tether_Zenith"]
    col_env = bpy.data.collections["06_Env_WavyOceanHoldout_And_Guides"]

    wavy_sea = bpy.data.objects["Env_Ocean_WavyHoldout_Near"]
    far_sea = bpy.data.objects["Env_Ocean_Plane_Far"]

    tag = f"{short}_{height}p"
    sea_y = float(h6_spec["facility_and_site"]["sea_level_y_m"])

    def setup_facility_with_wavy_sea_holdout():
        """Render facility cleanly SLICED by the 3D wavy ocean surface at y = -4.2 m!"""
        set_all_materials_underwater_clip(False)
        for c in [col_quay, col_anchor, col_maint, col_service, col_tether]:
            c.hide_render = False
            for o in c.objects:
                o.is_holdout = False
                o.is_shadow_catcher = False
                o.visible_camera = True
                o.visible_shadow = True
        col_env.hide_render = False
        for o in col_env.objects:
            if o.name in {"Env_Ocean_WavyHoldout_Near", "Env_Ocean_Plane_Far"}:
                o.hide_render = False
                o.is_holdout = True
                o.visible_shadow = False  # Sea holdout never blocks sunlight!
            else:
                o.hide_render = True
                o.is_holdout = False

    def setup_facility_for_reflection():
        """Render mirrored planar reflection strictly clipping underwater Z < -4.2 m!"""
        set_all_materials_underwater_clip(True)
        for c in [col_quay, col_anchor, col_maint, col_service, col_tether]:
            c.hide_render = False
            for o in c.objects:
                o.is_holdout = False
                o.is_shadow_catcher = False
                o.visible_camera = True
                o.visible_shadow = True
        col_env.hide_render = True

    # A. Main 3D Facility RGBA (Wavy Sea Holdout Slicing + Contact Shadows ON!)
    setup_facility_with_wavy_sea_holdout()
    set_camera_sf(cam_obj, cspec["pos_sf_m"], cspec["tgt_sf_m"], cspec["fov_v_deg"], width, height)
    configure_cycles(scene, width, height, samples=samples, transparent=True)
    render_blender_to(scene, PASSES_DIR / f"{tag}_facility_shadowON_rgba.png")

    # B. Pure Isolated 3D Contact Shadow Catcher Pass (quay/viaduct deck receives cast shadows from upper anchor/service!)
    for o in col_quay.objects:
        o.is_shadow_catcher = True
    for c in [col_anchor, col_maint, col_service, col_tether]:
        for o in c.objects:
            o.visible_camera = False
    configure_cycles(scene, width, height, samples=max(16, samples // 2), transparent=True)
    render_blender_to(scene, PASSES_DIR / f"{tag}_contact_shadow_catcher.png")
    for o in col_quay.objects:
        o.is_shadow_catcher = False
    for c in [col_anchor, col_maint, col_service, col_tether]:
        for o in c.objects:
            o.visible_camera = True

    # C. Same-Camera Contact Shadow OFF Pass
    if render_shadow_off:
        setup_facility_with_wavy_sea_holdout()
        for c in [col_anchor, col_maint, col_service, col_tether]:
            for o in c.objects:
                o.visible_shadow = False
        configure_cycles(scene, width, height, samples=samples, transparent=True)
        render_blender_to(scene, PASSES_DIR / f"{tag}_facility_shadowOFF_rgba.png")
        for c in [col_anchor, col_maint, col_service, col_tether]:
            for o in c.objects:
                o.visible_shadow = True

    # D. True 3D Waterline Immersion Contact Mask (STRICTLY on 01_Quay/Piers/Riprap/Jetty within 0..1.2 m of y=-4.2 m!)
    setup_facility_with_wavy_sea_holdout()
    mat_wl = _make_waterline_band_material(sea_y=sea_y)
    # Upper anchor/maint/service/tether act as black holdouts so they never emit waterline glow!
    for c in [col_anchor, col_maint, col_service, col_tether]:
        for o in c.objects:
            o.is_holdout = True
    scene.view_layers[0].material_override = mat_wl
    configure_cycles(scene, width, height, samples=10, transparent=True)
    render_blender_to(scene, PASSES_DIR / f"{tag}_waterline_contact_mask.png")
    scene.view_layers[0].material_override = None

    # E. True 3D Planar Water Reflection Pass (Mirrored across y = -4.2 m, with Z < -4.2 m underwater clipped!)
    setup_facility_for_reflection()
    set_camera_sf(cam_obj, cspec["pos_sf_m"], cspec["tgt_sf_m"], cspec["fov_v_deg"], width, height, mirror_water_y=sea_y)
    configure_cycles(scene, width, height, samples=max(20, samples // 2), transparent=True)
    render_blender_to(scene, PASSES_DIR / f"{tag}_water_refl_raw_rgba.png")

    # F. Semantic Ocean Water Surface Mask (where ocean sits unoccluded by inland headland)
    set_all_materials_underwater_clip(False)
    set_camera_sf(cam_obj, cspec["pos_sf_m"], cspec["tgt_sf_m"], cspec["fov_v_deg"], width, height)
    for c in [col_quay, col_anchor, col_maint, col_service, col_tether]:
        c.hide_render = True
    col_env.hide_render = False
    for o in col_env.objects:
        o.hide_render = False
        o.is_holdout = (o.name not in {"Env_Ocean_WavyHoldout_Near", "Env_Ocean_Plane_Far"})
    configure_cycles(scene, width, height, samples=8, transparent=True)
    render_blender_to(scene, PASSES_DIR / f"{tag}_water_mask_rgba.png")
    for o in col_env.objects:
        o.is_holdout = False

    # G. Local Edit Comparison: Move ONLY Root_maint_deck_01 (+8.0 m upward: y = 18.5 -> 26.5 m)
    if render_local_edit:
        edit_y = float(h6_spec["parametric_anchor_components"]["independent_ground_structures"]["maint_deck_01"]["local_edit_variant_y_m"])
        maint_root.location = sf_to_bl([0.0, edit_y, 0.0])

        setup_facility_with_wavy_sea_holdout()
        set_camera_sf(cam_obj, cspec["pos_sf_m"], cspec["tgt_sf_m"], cspec["fov_v_deg"], width, height)
        configure_cycles(scene, width, height, samples=samples, transparent=True)
        render_blender_to(scene, PASSES_DIR / f"{tag}_localEdit_facility_rgba.png")

        # Updated contact shadow catcher for moved deck
        for o in col_quay.objects:
            o.is_shadow_catcher = True
        for c in [col_anchor, col_maint, col_service, col_tether]:
            for o in c.objects:
                o.visible_camera = False
        configure_cycles(scene, width, height, samples=max(16, samples // 2), transparent=True)
        render_blender_to(scene, PASSES_DIR / f"{tag}_localEdit_contact_shadow_catcher.png")

        # Updated clipped planar water reflection for moved deck
        setup_facility_for_reflection()
        set_camera_sf(cam_obj, cspec["pos_sf_m"], cspec["tgt_sf_m"], cspec["fov_v_deg"], width, height, mirror_water_y=sea_y)
        configure_cycles(scene, width, height, samples=max(20, samples // 2), transparent=True)
        render_blender_to(scene, PASSES_DIR / f"{tag}_localEdit_water_refl_raw_rgba.png")

    wall = round(time.perf_counter() - t0, 2)
    print(f"[H6b Passes] Rendered all Style E passes for {tag} in {wall:.2f} s")
    return {"tag": tag, "width": width, "height": height, "wall_s": wall}


# ---------------------------------------------------------------------------
# Style E F1 Deterministic Hybrid Compositor (Tier B)
# ---------------------------------------------------------------------------
def _load_brush_tile(width: int, height: int, tile_scale: float = 0.65) -> np.ndarray:
    """Tile canonical H4 f3_impasto_brush_512.png deterministically to image size for painterly foam & brush tooth."""
    b_im = Image.open(H4_TEX_DIR / "f3_impasto_brush_512.png").convert("L")
    tw = max(64, int(round(b_im.width * tile_scale * (width / 1280.0))))
    th = max(64, int(round(b_im.height * tile_scale * (height / 720.0))))
    b_rs = np.asarray(b_im.resize((tw, th), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    reps_y = (height + th - 1) // th
    reps_x = (width + tw - 1) // tw
    return np.tile(b_rs, (reps_y, reps_x))[:height, :width]


def composite_tier_b_shot(
    matte_path: Path,
    facility_rgba_path: Path,
    water_refl_raw_path: Path,
    water_mask_path: Path,
    waterline_mask_path: Path,
    fg_foliage_mask_path: Optional[Path],
    out_path: Path,
    width: int,
    height: int,
    tether_axis_x_frac: float,
    contact_shadow_darken: float = 0.16,
    contact_shadow_catcher_path: Optional[Path] = None,
    enable_fg_foliage_occlusion: bool = True,
    atmospheric_aerial_haze: float = 0.06,
) -> None:
    """
    Deterministic Style E F1 Compositor:
      1. Untouched read-only oil matte plate (ZERO matte edits outside 3D/water/foliage!)
      2. Strengthened, Z-clipped true 3D planar water reflection with multi-frequency painterly sea ripples
      3. Real 3D waterline wet dark contact shadow + impasto brush-modulated crashing surf foam strictly along y=-4.2m sea contact!
      4. Style E F1 directional warm-sun (+X) / cool-shadow (-X) chiaroscuro & subtle canvas brush-tooth grain strictly inside 3D facility alpha!
      5. Isolated 3D pier contact shadow reinforcement
      6. Pixel-accurate painted lower-left palm/bush foreground occlusion mask (Shot 1 only; ZERO ghost sand blur!)
    """
    matte = np.asarray(Image.open(matte_path).convert("RGB").resize((width, height), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    fac_im = np.asarray(Image.open(facility_rgba_path).convert("RGBA").resize((width, height), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    fac_rgb = fac_im[..., :3].copy()
    fac_a = fac_im[..., 3:4]

    wmask = np.asarray(Image.open(water_mask_path).convert("RGBA").resize((width, height), Image.Resampling.LANCZOS), dtype=np.float32)[..., 3] / 255.0
    wl_im = np.asarray(Image.open(waterline_mask_path).convert("RGBA").resize((width, height), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    wl_sig = wl_im[..., 0] * wl_im[..., 3]  # 0..1 peak strictly at exact y = -4.2 m stone-sea contact!

    brush = _load_brush_tile(width, height, tile_scale=0.58)
    yy, xx = np.meshgrid(np.arange(height, dtype=np.float32), np.arange(width, dtype=np.float32), indexing="ij")
    scale_f = float(height) / 720.0

    comp = matte.copy()

    # 1. Z-Clipped True 3D Planar Water Reflection (horizontally un-mirrored for up=-Z right-handed mirror camera)
    refl_raw = np.asarray(Image.open(water_refl_raw_path).convert("RGBA").resize((width, height), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    refl_raw = refl_raw[:, ::-1, :]

    # Painterly horizontal wave-ripple distortion modulated by brush texture
    ripple_dx = (
        np.sin(yy * 0.32 / scale_f + xx * 0.016 / scale_f) * 4.2
        + np.sin(yy * 0.78 / scale_f - xx * 0.038 / scale_f) * 2.2
        + (brush - 0.5) * 4.5
    ) * scale_f
    ripple_dy = np.cos(xx * 0.045 / scale_f + yy * 0.22 / scale_f) * 1.1 * scale_f
    sx = np.clip(np.rint(xx + ripple_dx).astype(np.int32), 0, width - 1)
    sy = np.clip(np.rint(yy + ripple_dy).astype(np.int32), 0, height - 1)
    refl_rip = refl_raw[sy, sx]

    refl_pil = Image.fromarray(np.rint(np.clip(refl_rip * 255.0, 0, 255)).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius=1.6 * scale_f))
    refl_rip = np.asarray(refl_pil, dtype=np.float32) / 255.0

    # Deep dark water reflection shadow right under caisson & piers + rich Fresnel color reflection!
    refl_mask = refl_rip[..., 3] * wmask * (1.0 - fac_a[..., 0])
    # Slightly darken sea beneath overhangs/piers so piers visually sink into the ocean!
    comp = comp * (1.0 - refl_mask[..., None] * 0.24)
    water_tint = np.array([0.74, 0.92, 0.96], dtype=np.float32)[None, None, :]
    refl_blend = refl_mask * (0.56 + 0.14 * brush)
    comp = comp * (1.0 - refl_blend[..., None]) + (refl_rip[..., :3] * water_tint) * refl_blend[..., None]

    # 2. True 3D Stone-Meets-Sea Contact Darkening + Painterly Impasto Crashing Surf Foam (STRICTLY along waterline_mask!)
    # Dilate true 3D waterline belt outward into ocean water (ONLY inside wmask — ZERO upper-structure halo!)
    wl_u8 = np.rint(np.clip(wl_sig * 255.0, 0, 255)).astype(np.uint8)
    wl_tight = np.asarray(Image.fromarray(wl_u8).filter(ImageFilter.MaxFilter(int(7 * scale_f) | 1)).filter(ImageFilter.GaussianBlur(radius=2.2 * scale_f)), dtype=np.float32) / 255.0
    wl_wide = np.asarray(Image.fromarray(wl_u8).filter(ImageFilter.MaxFilter(int(17 * scale_f) | 1)).filter(ImageFilter.GaussianBlur(radius=5.2 * scale_f)), dtype=np.float32) / 255.0

    # Dark wet ambient occlusion ring hugging the exact sea-stone contact in the water!
    water_ao = np.clip(wl_tight - wl_sig * 0.2, 0.0, 1.0) * wmask * (1.0 - fac_a[..., 0])
    comp = comp * (1.0 - water_ao[..., None] * 0.42)

    # Organic painterly impasto white sea-foam & surf spray wrapping caisson armor boulders & every bridge pier!
    foam_break = np.clip(
        0.55 * brush
        + 0.30 * (0.5 + 0.5 * np.sin(xx * 0.075 / scale_f + yy * 0.24 / scale_f))
        + 0.25 * (0.5 + 0.5 * np.cos(xx * 0.032 / scale_f - yy * 0.15 / scale_f)),
        0.0, 1.0,
    )
    foam_core = np.clip(wl_tight * 1.35 * (foam_break > 0.34).astype(np.float32) * foam_break, 0.0, 1.0)
    foam_spray = np.clip(wl_wide * 0.85 * np.maximum(0.0, foam_break - 0.42) * 1.8, 0.0, 1.0)
    foam_water_a = np.clip((foam_core * 0.86 + foam_spray * 0.60) * wmask * (1.0 - fac_a[..., 0]), 0.0, 0.90)
    foam_col = np.array([0.94, 0.965, 0.96], dtype=np.float32)[None, None, :]  # warm sunlit sea-foam cream-white
    comp = comp * (1.0 - foam_water_a[..., None]) + foam_col * foam_water_a[..., None]

    # 3. Style E F1 Painterly Finishing Pass STRICTLY inside 3D Facility Alpha!
    #    - Warm right-sunlit key boost vs cool left-shadow compression (matching Concept A/B chiaroscuro!)
    #    - Subtle H4 oil-brushstroke canvas tooth relief so 3D planes share the painted matte's tactile grain!
    lum_f = 0.299 * fac_rgb[..., 0] + 0.587 * fac_rgb[..., 1] + 0.114 * fac_rgb[..., 2]
    axis_x = tether_axis_x_frac * float(width)
    # Directional warm/cool atmospheric sunlight bias along X relative to anchor axis (-1 left shadow .. +1 right sunlit)
    x_bias = np.clip((xx - axis_x) / (0.16 * float(width)), -1.0, 1.0)
    # Only modulate mid/lit tones subtly; keep shadows rich cool slate-cobalt, sunlit right warm cream-gold!
    right_key = np.clip(x_bias, 0.0, 1.0)[..., None]
    left_shd = np.clip(-x_bias, 0.0, 1.0)[..., None]
    # Warm sunlit right-side enhancement (+8% warm sunlight lift on sunlit flank)
    fac_rgb = fac_rgb * (1.0 + right_key * np.array([0.11, 0.085, 0.03], np.float32)[None, None, :])
    # Cool shadow left-side compression (-9% value, slight marine-blue shadow tint matching Concept B!)
    fac_rgb = fac_rgb * (1.0 - left_shd * np.array([0.11, 0.075, 0.02], np.float32)[None, None, :])

    # Subtle impasto brushstroke micro-texture strictly on 3D facility surfaces (ZERO blur of sharp tether!)
    brush_mod = 1.0 + (brush[..., None] - 0.5) * 0.11
    fac_rgb = np.clip(fac_rgb * brush_mod, 0.0, 1.0)

    # Subtle sunlit surf-splash mist kissing the lowest 0.5 m of the 3D stone waterline itself
    stone_splash = np.clip(wl_sig * np.maximum(0.0, foam_break - 0.48) * 1.4, 0.0, 0.52)[..., None]
    fac_rgb = fac_rgb * (1.0 - stone_splash) + foam_col * stone_splash

    # Gentle coastal aerial perspective lift on deepest crevices so shadows share oil-painting atmospheric depth
    if atmospheric_aerial_haze > 0.0:
        haze_col = np.array([0.46, 0.64, 0.78], dtype=np.float32)[None, None, :]
        fac_rgb = fac_rgb * (1.0 - atmospheric_aerial_haze) + haze_col * atmospheric_aerial_haze * (0.30 + 0.70 * (1.0 - fac_rgb))

    # 4. Composite 3D Facility over oil-painted sea/sky + reflection + surf foam
    comp = fac_rgb * fac_a + comp * (1.0 - fac_a)

    # 5. Isolated 3D Contact Shadow Catcher Grounding Reinforcement (strictly on pier/viaduct deck!)
    if contact_shadow_darken > 0.0 and contact_shadow_catcher_path is not None and contact_shadow_catcher_path.exists():
        sh_im = np.asarray(Image.open(contact_shadow_catcher_path).convert("RGBA").resize((width, height), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
        sh_a = sh_im[..., 3:4] * fac_a
        # Tint reinforced contact shadow slightly cool marine slate-indigo (Style E oil-paint shadow harmony!)
        shadow_tint = np.array([0.76, 0.83, 0.95], dtype=np.float32)[None, None, :]
        comp = comp * (1.0 - sh_a * contact_shadow_darken) + (comp * shadow_tint) * (sh_a * contact_shadow_darken * 0.25)

    # 6. Pixel-Accurate Painted Palm/Bush Foreground Occlusion (Shot 1 ONLY — ZERO smooth ellipsoid ghosting!)
    if enable_fg_foliage_occlusion and fg_foliage_mask_path is not None and fg_foliage_mask_path.exists():
        fg_m = np.asarray(Image.open(fg_foliage_mask_path).convert("RGBA").resize((width, height), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
        fg_a = fg_m[..., 3:4]
        comp = matte * fg_a + comp * (1.0 - fg_a)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.rint(np.clip(comp, 0.0, 1.0) * 255.0).astype(np.uint8)).save(out_path)


def run_composite_tier_b(include_1080p: bool = False) -> dict:
    t0 = time.perf_counter()
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    jobs = [
        ("shot1", 1280, 720, MATTES_DIR / "h6_shot1_oil_coast_matte.png", MASKS_DIR / "shot1_fg_painted_foliage_mask_720p.png", True, 702.5 / 1280.0),
        ("shot2", 1280, 720, MATTES_DIR / "h6_shot2_oil_coast_matte.png", None, False, 624.8 / 1280.0),
    ]
    if include_1080p:
        jobs.append(("shot1", 1920, 1080, MATTES_DIR / "h6_shot1_oil_coast_matte.png", MASKS_DIR / "shot1_fg_painted_foliage_mask_1080p.png", True, 702.5 / 1280.0))

    for short, W, H, matte_p, fg_mask_p, use_fg, axis_frac in jobs:
        tag = f"{short}_{H}p"
        composite_tier_b_shot(
            matte_p,
            PASSES_DIR / f"{tag}_facility_shadowON_rgba.png",
            PASSES_DIR / f"{tag}_water_refl_raw_rgba.png",
            PASSES_DIR / f"{tag}_water_mask_rgba.png",
            PASSES_DIR / f"{tag}_waterline_contact_mask.png",
            fg_mask_p,
            FRAMES_DIR / f"h6b_{short}_tierB_unmarked_{H}p.png",
            W, H,
            tether_axis_x_frac=axis_frac,
            contact_shadow_darken=0.18,
            contact_shadow_catcher_path=PASSES_DIR / f"{tag}_contact_shadow_catcher.png",
            enable_fg_foliage_occlusion=use_fg,
            atmospheric_aerial_haze=0.06 if short == "shot1" else 0.035,
        )
        if H == 720:
            composite_tier_b_shot(
                matte_p,
                PASSES_DIR / f"{tag}_facility_shadowOFF_rgba.png",
                PASSES_DIR / f"{tag}_water_refl_raw_rgba.png",
                PASSES_DIR / f"{tag}_water_mask_rgba.png",
                PASSES_DIR / f"{tag}_waterline_contact_mask.png",
                fg_mask_p,
                FRAMES_DIR / f"h6b_{short}_tierB_shadowOFF_720p.png",
                W, H,
                tether_axis_x_frac=axis_frac,
                contact_shadow_darken=0.0,
                contact_shadow_catcher_path=None,
                enable_fg_foliage_occlusion=use_fg,
                atmospheric_aerial_haze=0.06 if short == "shot1" else 0.035,
            )
            composite_tier_b_shot(
                matte_p,
                PASSES_DIR / f"{tag}_localEdit_facility_rgba.png",
                PASSES_DIR / f"{tag}_localEdit_water_refl_raw_rgba.png",
                PASSES_DIR / f"{tag}_water_mask_rgba.png",
                PASSES_DIR / f"{tag}_waterline_contact_mask.png",
                fg_mask_p,
                FRAMES_DIR / f"h6b_{short}_tierB_localEdit_deckUp8m_720p.png",
                W, H,
                tether_axis_x_frac=axis_frac,
                contact_shadow_darken=0.18,
                contact_shadow_catcher_path=PASSES_DIR / f"{tag}_localEdit_contact_shadow_catcher.png",
                enable_fg_foliage_occlusion=use_fg,
                atmospheric_aerial_haze=0.06 if short == "shot1" else 0.035,
            )

    wall = round(time.perf_counter() - t0, 2)
    print(f"[H6b Composite Tier B] Composited (include_1080p={include_1080p}) in {wall:.2f} s")
    return {"wall_s": wall, "include_1080p": include_1080p}


def main() -> None:
    global SKIP_EXISTING
    argv = sys.argv
    argv = argv[argv.index("--") + 1 :] if "--" in argv else []
    parser = argparse.ArgumentParser(description="Starfire H6b Style E Coastal Anchor Builder & Compositor")
    parser.add_argument("--mode", choices=["build_blend_only", "build_and_guides", "render_passes", "composite_b", "hero_1080p"], required=True)
    parser.add_argument("--shot", choices=["all", "shot1", "shot2"], default="all")
    parser.add_argument("--skip-existing", action="store_true")
    args = parser.parse_args(argv)
    SKIP_EXISTING = bool(args.skip_existing)

    h6_spec = json.loads(H6_SPEC_PATH.read_text(encoding="utf-8"))
    blend_path = SCENES_DIR / "h6b_coast_anchor_station_styleE.blend"

    if args.mode == "build_blend_only":
        build_h6b_style_e_blend(h6_spec, blend_path)
    elif args.mode == "build_and_guides":
        run_build_and_guides(h6_spec)
    elif args.mode == "render_passes":
        timing_p = PASSES_DIR / "render_passes_720p_timing.json"
        timing = json.loads(timing_p.read_text(encoding="utf-8")) if timing_p.exists() else {}
        if args.shot in {"all", "shot1"}:
            timing["shot1"] = render_passes_for_shot(h6_spec, blend_path, "shot1_coast_establish", "shot1", 1280, 720, samples=28, render_shadow_off=True, render_local_edit=True)
        if args.shot in {"all", "shot2"}:
            timing["shot2"] = render_passes_for_shot(h6_spec, blend_path, "shot2_local_upward", "shot2", 1280, 720, samples=28, render_shadow_off=True, render_local_edit=True)
        timing_p.write_text(json.dumps(timing, indent=2) + "\n", encoding="utf-8")
    elif args.mode == "composite_b":
        run_composite_tier_b(include_1080p=False)
    elif args.mode == "hero_1080p":
        t1080 = render_passes_for_shot(h6_spec, blend_path, "shot1_coast_establish", "shot1", 1920, 1080, samples=36, render_shadow_off=False, render_local_edit=False)
        run_composite_tier_b(include_1080p=True)
        (PASSES_DIR / "render_hero_1080p_timing.json").write_text(json.dumps(t1080, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
