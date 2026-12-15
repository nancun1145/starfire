#!/usr/bin/env python3
"""
Starfire H6 — Parametric 3D Coastal Anchor Builder, Multi-Pass Cycles Renderer & Hybrid Oil-Matte Compositor.

Builds standalone editable Blender 4.0.2 scene:
  assets/scenes/h6_coast_anchor_station.blend
Reuses read-only H4 precision assets (zero binary duplication):
  - exp_elevator_h4/assets/meshes/tether_core.glb
  - exp_elevator_h4/assets/meshes/coupling_ring.glb
  - exp_elevator_h4/assets/meshes/standard_segment_core.glb
  - exp_elevator_h4/assets/textures/f3_impasto_brush_512.png

Modes:
  --mode build_and_guides : Build .blend, render 3D proxy/clay shots + 3D horizon/coast layout guides + semantic masks.
  --mode render_passes    : Render separated 3D Cycles passes for Shot 1 (720p) & Shot 2 (720p):
                            facility RGBA (shadow ON & shadow OFF), contact-shadow catcher pass,
                            planar water-reflection pass, and local-edit variant (maint_deck shifted +8.0 m).
  --mode composite        : Composite layered impasto oil-painting environment mattes + 3D passes + contact shadows +
                            water reflections + foreground cliff occlusion -> clean unmarked 720p shots & comparisons.
  --mode hero_1080p       : ONLY after 2-shot 720p gate passes, render 1920x1080 hero Shot 1 Establishing + passes.

Invoke via:
  blender --background --python-exit-code 1 --python exp_elevator_h6/tools/build_and_render_h6.py -- --mode <mode>
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import bpy
import mathutils
import numpy as np
from PIL import Image, ImageFilter

SCRIPT_DIR = Path(__file__).resolve().parent
H6_ROOT = SCRIPT_DIR.parent
REPO_ROOT = H6_ROOT.parent
H4_MESH_DIR = REPO_ROOT / "exp_elevator_h4" / "assets" / "meshes"
H4_TEX_DIR = REPO_ROOT / "exp_elevator_h4" / "assets" / "textures"
SPEC_PATH = H6_ROOT / "h6_coast_spec.json"
SCENES_DIR = H6_ROOT / "assets" / "scenes"
MATTES_DIR = H6_ROOT / "assets" / "mattes"
PASSES_DIR = H6_ROOT / "deliverables" / "passes"
FRAMES_DIR = H6_ROOT / "deliverables" / "frames"


# ---------------------------------------------------------------------------
# Coordinate & Camera Helpers (Starfire Y-up -> Blender Z-up, right-handed)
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
        # True planar reflection across y = mirror_water_y!
        p[1] = 2.0 * mirror_water_y - p[1]
        t[1] = 2.0 * mirror_water_y - t[1]
        up_bl = mathutils.Vector((0.0, 0.0, -1.0))

    pos_bl = sf_to_bl(p)
    tgt_bl = sf_to_bl(t)
    cam_obj.location = pos_bl
    fwd = (tgt_bl - pos_bl).normalized()
    # Build orthonormal camera matrix cleanly supporting both normal (+Z up) and mirrored (-Z up) cameras
    right = fwd.cross(up_bl).normalized()
    cup = right.cross(fwd).normalized()
    # Blender camera looks along -Z, +X right, +Y up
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


def configure_cycles(scene: bpy.types.Scene, width: int, height: int, samples: int = 32, transparent: bool = True) -> None:
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.015
    scene.cycles.use_denoising = True
    try:
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 0
    scene.cycles.transparent_max_bounces = 4
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = transparent
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA" if transparent else "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.view_settings.view_transform = "AgX" if "AgX" in [e.identifier for e in scene.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
    scene.view_settings.exposure = 0.10


# ---------------------------------------------------------------------------
# Painterly Cycles Material Builder (Unified with H4 f3_impasto_brush_512.png!)
# ---------------------------------------------------------------------------
def make_painterly_mat(
    name: str,
    base_rgb_srgb: Tuple[float, float, float],
    roughness: float = 0.68,
    metallic: float = 0.08,
    brush_scale: float = 0.09,
    brush_contrast: float = 0.20,
    bump_strength: float = 0.16,
    emissive_rgb: Optional[Tuple[float, float, float]] = None,
    emissive_strength: float = 0.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = metallic

    # Convert sRGB palette swatch -> linear
    def s2l(c: float) -> float:
        return ((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92

    lin_col = (s2l(base_rgb_srgb[0]), s2l(base_rgb_srgb[1]), s2l(base_rgb_srgb[2]), 1.0)
    dark_col = (lin_col[0] * (1.0 - brush_contrast), lin_col[1] * (1.0 - brush_contrast), lin_col[2] * (1.0 - brush_contrast), 1.0)
    light_col = (min(1.0, lin_col[0] * (1.0 + brush_contrast * 0.65)), min(1.0, lin_col[1] * (1.0 + brush_contrast * 0.65)), min(1.0, lin_col[2] * (1.0 + brush_contrast * 0.65)), 1.0)

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (brush_scale, brush_scale, brush_scale)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    # Load canonical H4 impasto brush texture (zero duplication)
    img = bpy.data.images.load(str(H4_TEX_DIR / "f3_impasto_brush_512.png"), check_existing=True)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.projection = "BOX"
    tex.projection_blend = 0.25
    nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])

    # Macro weathering noise for authentic plein-air tonal variation
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = brush_scale * 0.35
    noise.inputs["Detail"].default_value = 5.0
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])

    mix_fac = nt.nodes.new("ShaderNodeMix")
    mix_fac.data_type = "FLOAT"
    mix_fac.inputs["Factor"].default_value = 0.40
    nt.links.new(tex.outputs["Color"], mix_fac.inputs["A"])
    nt.links.new(noise.outputs["Fac"], mix_fac.inputs["B"])

    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = "RGBA"
    mix_col.inputs["A"].default_value = dark_col
    mix_col.inputs["B"].default_value = light_col
    nt.links.new(mix_fac.outputs["Result"], mix_col.inputs["Factor"])
    nt.links.new(mix_col.outputs["Result"], bsdf.inputs["Base Color"])

    # Roughness modulation from impasto strokes
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = max(0.15, roughness - 0.14)
    mr.inputs["To Max"].default_value = min(0.96, roughness + 0.14)
    nt.links.new(mix_fac.outputs["Result"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

    # Subtle tactile impasto brush bump
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.08
    nt.links.new(tex.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    if emissive_rgb is not None and emissive_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = (s2l(emissive_rgb[0]), s2l(emissive_rgb[1]), s2l(emissive_rgb[2]), 1.0)
        bsdf.inputs["Emission Strength"].default_value = emissive_strength

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def add_box(
    col: bpy.types.Collection,
    name: str,
    center_sf: Sequence[float],
    size_sf: Sequence[float],
    mat: bpy.types.Material,
    rot_sf_euler_deg: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    parent: Optional[bpy.types.Object] = None,
    bevel_w: float = 0.08,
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
# Build Master Editable Parametric Coastal Anchor Scene (.blend)
# ---------------------------------------------------------------------------
def build_coastal_anchor_blend(spec: dict, save_path: Path) -> Dict[str, object]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = "H6_Coast_Anchor_Station"

    # Editable custom properties on Scene
    scene["facility_id"] = spec["facility_and_site"]["facility_id"]
    scene["anchor_id"] = spec["facility_and_site"]["anchor_id"]
    scene["maint_deck_y_m"] = float(spec["parametric_anchor_components"]["independent_ground_structures"]["maint_deck_01"]["default_y_m"])
    scene["sea_level_y_m"] = float(spec["facility_and_site"]["sea_level_y_m"])
    scene["blender_axis_note"] = "Starfire (X,Y,Z) -> Blender (X,-Z,Y); +Z_bl = Zenith, -Y_bl = Seaward, +Y_bl/-X_bl = Inland"

    # Plein-air Equatorial Daylight Sky Environment (for realistic ambient fill on 3D ceramic/graphite!)
    world = bpy.data.worlds.new("Equatorial_Coast_Sky_Light")
    scene.world = world
    world.use_nodes = True
    wn = world.node_tree.nodes
    wl = world.node_tree.links
    wn.clear()
    w_out = wn.new("ShaderNodeOutputWorld")
    w_bg = wn.new("ShaderNodeBackground")
    w_bg.inputs["Strength"].default_value = 0.88
    # Vertical gradient sky: cobalt zenith -> warm sunlit turquoise horizon -> sea bounce below
    tc = wn.new("ShaderNodeTexCoord")
    sep = wn.new("ShaderNodeSeparateXYZ")
    ramp = wn.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.42
    ramp.color_ramp.elements[0].color = (0.08, 0.24, 0.30, 1.0)  # turquoise sea bounce from below
    e_mid = ramp.color_ramp.elements.new(0.52)
    e_mid.color = (0.42, 0.62, 0.78, 1.0)  # bright tropical horizon mist
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = (0.09, 0.26, 0.56, 1.0)  # deep cobalt zenith
    mr = wn.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = -1.0
    mr.inputs["From Max"].default_value = 1.0
    nt_l = wl
    nt_l.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt_l.new(sep.outputs["Z"], mr.inputs["Value"])
    nt_l.new(mr.outputs["Result"], ramp.inputs["Fac"])
    nt_l.new(ramp.outputs["Color"], w_bg.inputs["Color"])
    nt_l.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

    # Primary Sun strictly locked to H5/H4b sun_dir_world = [0.780146, 0.340064, 0.525098] (+19.9 deg elev)
    sun_data = bpy.data.lights.new("Sun_Starfire_Equatorial", type="SUN")
    sun_data.energy = 5.4
    sun_data.angle = math.radians(1.1)
    sun_data.color = (1.0, 0.93, 0.80)
    sun_obj = bpy.data.objects.new("Sun_Starfire_Equatorial", sun_data)
    scene.collection.objects.link(sun_obj)
    set_sun_sf(sun_obj, spec["lighting_and_palette"]["sun_dir_world_sf"])

    # Gentle seaward turquoise bounce fill light (simulates sunlit ocean reflectance onto underside of ochre deck & legs)
    sea_fill = bpy.data.lights.new("Sea_Turquoise_Bounce", type="SUN")
    sea_fill.energy = 0.95
    sea_fill.angle = math.radians(55.0)
    sea_fill.color = (0.36, 0.74, 0.86)
    sea_fill.use_shadow = False
    sf_obj = bpy.data.objects.new("Sea_Turquoise_Bounce", sea_fill)
    scene.collection.objects.link(sf_obj)
    set_sun_sf(sf_obj, [0.25, -0.85, 0.45])

    # Materials inheriting exact H4/H4b/H4d/H5 palette + f3_impasto_brush_512.png!
    mat_ceramic = make_painterly_mat("Mat_BoneWhite_Ceramic_Coast", (0.875, 0.848, 0.780), roughness=0.70, metallic=0.05, brush_scale=0.11, brush_contrast=0.24, bump_strength=0.22)
    mat_graphite = make_painterly_mat("Mat_Graphite_Steel_Coast", (0.239, 0.259, 0.286), roughness=0.46, metallic=0.74, brush_scale=0.14, brush_contrast=0.22, bump_strength=0.16)
    mat_ochre = make_painterly_mat("Mat_OchreGold_Maint_Coast", (0.805, 0.578, 0.205), roughness=0.40, metallic=0.42, brush_scale=0.16, brush_contrast=0.24, bump_strength=0.18)
    mat_basalt = make_painterly_mat("Mat_Basalt_Quay_Deck", (0.37, 0.355, 0.325), roughness=0.84, metallic=0.02, brush_scale=0.045, brush_contrast=0.38, bump_strength=0.40)
    mat_basalt_wet = make_painterly_mat("Mat_Basalt_Quay_WetSeawall", (0.20, 0.245, 0.255), roughness=0.48, metallic=0.05, brush_scale=0.06, brush_contrast=0.36, bump_strength=0.42)
    mat_concrete = make_painterly_mat("Mat_Vault_Concrete", (0.64, 0.615, 0.560), roughness=0.82, metallic=0.04, brush_scale=0.08, brush_contrast=0.28, bump_strength=0.28)
    mat_beacon = make_painterly_mat("Mat_Amber_Beacon", (0.965, 0.835, 0.580), roughness=0.25, metallic=0.1, emissive_rgb=(0.98, 0.82, 0.48), emissive_strength=5.5)
    mat_dark_void = make_painterly_mat("Mat_Vault_DarkPortal", (0.06, 0.08, 0.11), roughness=0.85, metallic=0.1)
    mat_glass = make_painterly_mat("Mat_Kiosk_Glass", (0.14, 0.26, 0.34), roughness=0.14, metallic=0.65, brush_contrast=0.08, bump_strength=0.02)
    mat_tether = make_painterly_mat("Mat_Carbon_Tether_Coast", (0.14, 0.16, 0.20), roughness=0.42, metallic=0.52, brush_scale=0.25, brush_contrast=0.14, bump_strength=0.08)

    # Collections separated cleanly by engineering role!
    col_quay = bpy.data.collections.new("01_Quay_And_Breakwater")
    col_anchor = bpy.data.collections.new("02_Anchor_Structure_And_H4_Interfaces")
    col_maint = bpy.data.collections.new("03_Maint_Deck_Ochre_Editable")
    col_service = bpy.data.collections.new("04_Service_Scale_Reference")
    col_tether = bpy.data.collections.new("05_Vertical_Tether_Zenith")
    col_env = bpy.data.collections.new("06_Env_3D_Layout_Guide_Only")
    for c in [col_quay, col_anchor, col_maint, col_service, col_tether, col_env]:
        scene.collection.children.link(c)

    # -----------------------------------------------------------------------
    # 1. Stepped Octagonal Basalt Marine Breakwater Caisson + Inland Causeway
    # -----------------------------------------------------------------------
    # 4 stepped octagonal marine courses from sea bed (-6 m) up to quay deck datum (0.0 m)
    for idx, (rad, y_bot, y_top, m_use) in enumerate([
        (39.0, -6.5, -3.4, mat_basalt_wet),
        (36.8, -3.4, -2.0, mat_basalt_wet),
        (35.0, -2.0, -0.9, mat_basalt),
        (33.5, -0.9,  0.0, mat_basalt),
    ]):
        h_c = y_top - y_bot
        bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=rad, depth=h_c, location=sf_to_bl([0.0, 0.5 * (y_bot + y_top), 0.0]))
        co = bpy.context.active_object
        co.name = f"Quay_Caisson_Tier_{idx}"
        co.rotation_euler = (0.0, 0.0, math.radians(22.5))
        be = co.modifiers.new("Bevel", "BEVEL"); be.width = 0.18; be.segments = 2
        co.data.materials.append(m_use)
        scene.collection.objects.unlink(co); col_quay.objects.link(co)

    # Protective seawall parapet curb & mooring bollards along seaward front (+Z)
    for ang_deg in range(0, 360, 45):
        ar = math.radians(ang_deg + 22.5)
        bx, bz = 30.8 * math.cos(ar), 30.8 * math.sin(ar)
        add_box(col_quay, f"Bollard_{ang_deg}", [bx, 0.55, bz], [1.1, 1.1, 1.1], mat_graphite, bevel_w=0.06)

    # Inland Causeway Pier connecting basalt caisson straight into -X/+Z coastal headland!
    add_box(col_quay, "Causeway_Deck_Main", [-66.0, -1.6, 28.0], [92.0, 3.2, 14.5], mat_basalt, rot_sf_euler_deg=(0.0, 14.0, 0.0), bevel_w=0.14)
    add_box(col_quay, "Causeway_Seawall_Base", [-66.0, -4.4, 28.0], [93.0, 2.8, 15.6], mat_basalt_wet, rot_sf_euler_deg=(0.0, 14.0, 0.0), bevel_w=0.14)
    add_box(col_quay, "Causeway_Curb_Front", [-66.0, 0.22, 34.5], [90.0, 0.45, 0.55], mat_concrete, rot_sf_euler_deg=(0.0, 14.0, 0.0), bevel_w=0.04)
    add_box(col_quay, "Causeway_Curb_Back",  [-66.0, 0.22, 21.5], [90.0, 0.45, 0.55], mat_concrete, rot_sf_euler_deg=(0.0, 14.0, 0.0), bevel_w=0.04)

    # Small auxiliary boat landing jetty extending into left turquoise cove (-X/-Z)
    add_box(col_quay, "Cove_Service_Jetty", [-44.0, -2.2, -10.0], [32.0, 1.4, 6.0], mat_basalt_wet, rot_sf_euler_deg=(0.0, -14.0, 0.0), bevel_w=0.08)

    # -----------------------------------------------------------------------
    # 2. Central Anchor Tension Vault + Imported H4 Precision Interfaces!
    # -----------------------------------------------------------------------
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=13.2, depth=8.2, location=sf_to_bl([0.0, 4.1, 0.0]))
    vo = bpy.context.active_object
    vo.name = "Anchor_Tension_Vault_Base"
    vo.rotation_euler = (0.0, 0.0, math.radians(22.5))
    be = vo.modifiers.new("Bevel", "BEVEL"); be.width = 0.28; be.segments = 2
    vo.data.materials.append(mat_concrete)
    scene.collection.objects.unlink(vo); col_anchor.objects.link(vo)

    add_box(col_anchor, "Vault_Portal_Frame", [0.0, 3.2, 12.1], [9.2, 6.4, 2.2], mat_graphite, bevel_w=0.14)
    add_box(col_anchor, "Vault_Portal_Opening", [0.0, 2.8, 12.8], [7.2, 5.2, 1.2], mat_dark_void, bevel_w=0.05)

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

    # 4 Flared Monumental Graphite + Bone-White Ceramic Buttress Legs grounded solidly into anchor shoes at y = 0.0 m
    for leg_i, az_deg in enumerate([42.0, 138.0, 222.0, 318.0]):
        ar = math.radians(az_deg)
        ux, uz = math.sin(ar), math.cos(ar)
        p_foot = [ux * 25.2, 0.0, uz * 25.2]
        p_top = [ux * 10.6, 28.2, uz * 10.6]
        add_box(col_anchor, f"Buttress_Shoe_{leg_i}", [ux * 25.4, 2.4, uz * 25.4], [7.8, 5.0, 7.8], mat_graphite, rot_sf_euler_deg=(0.0, -az_deg, 0.0), bevel_w=0.22)
        add_cylinder_between_sf(col_anchor, f"Buttress_Core_{leg_i}", p_foot, p_top, radius=2.35, mat=mat_graphite, vertices=4)
        for seg_j, (t0, t1, r_sh) in enumerate([(0.16, 0.44, 2.85), (0.47, 0.74, 2.70), (0.77, 0.96, 2.55)]):
            pa = [p_foot[k] + (p_top[k] - p_foot[k]) * t0 for k in range(3)]
            pb = [p_foot[k] + (p_top[k] - p_foot[k]) * t1 for k in range(3)]
            pa_o = [pa[0] + ux * 0.75, pa[1] + 0.55, pa[2] + uz * 0.75]
            pb_o = [pb[0] + ux * 0.75, pb[1] + 0.55, pb[2] + uz * 0.75]
            add_cylinder_between_sf(col_anchor, f"Buttress_CeramicShield_{leg_i}_{seg_j}", pa_o, pb_o, radius=r_sh, mat=mat_ceramic, vertices=4)
        p_mid = [0.5 * (p_foot[k] + p_top[k]) for k in range(3)]
        p_in = [ux * 9.8, 12.0, uz * 9.8]
        add_cylinder_between_sf(col_anchor, f"Buttress_InnerBrace_{leg_i}", p_mid, p_in, radius=0.85, mat=mat_graphite, vertices=6)

    for col_i, az_deg in enumerate([42.0, 138.0, 222.0, 318.0]):
        ar = math.radians(az_deg)
        ux, uz = math.sin(ar), math.cos(ar)
        add_cylinder_between_sf(col_anchor, f"Upper_Collar_Strut_{col_i}", [ux * 10.6, 27.5, uz * 10.6], [ux * 10.6, 38.0, uz * 10.6], radius=1.15, mat=mat_graphite, vertices=4)

    # -----------------------------------------------------------------------
    # 3. Editable Ochre-Gold Cantilevered Maintenance Platform (maint_deck_01)
    # -----------------------------------------------------------------------
    maint_root = bpy.data.objects.new("Root_maint_deck_01", None)
    maint_y_default = float(spec["parametric_anchor_components"]["independent_ground_structures"]["maint_deck_01"]["default_y_m"])
    maint_root.location = sf_to_bl([0.0, maint_y_default, 0.0])
    col_maint.objects.link(maint_root)

    # Extended cleanly seaward starboard (+X: 9.0 -> 34.0 m) so it reads boldly clear of right buttress leg!
    add_box(col_maint, "MaintDeck_MainPlate", [21.5, 0.0, 0.0], [25.0, 1.45, 11.2], mat_ochre, parent=maint_root, bevel_w=0.08)
    add_box(col_maint, "MaintDeck_SubFrame",  [21.0, -1.15, 0.0], [23.8, 1.05, 9.4], mat_graphite, parent=maint_root, bevel_w=0.06)
    for dz in [-4.0, 4.0]:
        add_cylinder_between_sf(col_maint, f"MaintDeck_StrutMain_{dz}", [9.2, -9.8, dz], [32.0, -0.7, dz], radius=0.72, mat=mat_ochre, vertices=6, parent=maint_root)
        add_cylinder_between_sf(col_maint, f"MaintDeck_StrutMid_{dz}",  [9.2, -5.0, dz], [21.0, -0.7, dz], radius=0.48, mat=mat_ochre, vertices=6, parent=maint_root)
        add_cylinder_between_sf(col_maint, f"MaintDeck_CrossDiag_{dz}", [21.0, -5.2, dz], [21.0, -0.7, dz], radius=0.40, mat=mat_graphite, vertices=6, parent=maint_root)
    add_box(col_maint, "MaintDeck_RootHousing", [11.0, 2.8, 0.0], [4.6, 4.6, 8.8], mat_ochre, parent=maint_root, bevel_w=0.10)
    add_box(col_maint, "MaintDeck_Rail_Tip",   [33.9, 1.35, 0.0], [0.24, 1.3, 11.0], mat_ochre, parent=maint_root, bevel_w=0.02)
    add_box(col_maint, "MaintDeck_Rail_Front", [21.5, 1.35, 5.45], [24.8, 1.3, 0.24], mat_ochre, parent=maint_root, bevel_w=0.02)
    add_box(col_maint, "MaintDeck_Rail_Back",  [21.5, 1.35, -5.45], [24.8, 1.3, 0.24], mat_ochre, parent=maint_root, bevel_w=0.02)
    for ci, (cx, cz) in enumerate([(20.5, 2.4), (27.0, -2.2)]):
        add_box(col_maint, f"MaintDeck_CraneMast_{ci}", [cx, 4.0, cz], [1.2, 6.8, 1.2], mat_ochre, parent=maint_root, bevel_w=0.05)
        add_cylinder_between_sf(col_maint, f"MaintDeck_CraneBoom_{ci}", [cx, 6.9, cz], [cx + 6.4, 8.0, cz], radius=0.35, mat=mat_ochre, vertices=6, parent=maint_root)
    for bi, (bx, bz) in enumerate([(33.8, 5.2), (33.8, -5.2), (22.5, 5.2)]):
        add_box(col_maint, f"MaintDeck_Beacon_{bi}", [bx, 2.4, bz], [0.62, 0.62, 0.62], mat_beacon, parent=maint_root, bevel_w=0.04)

    # -----------------------------------------------------------------------
    # 4. Small Waterfront Service Facility for Human/Engineering Scale Reference
    # -----------------------------------------------------------------------
    # Port Control Kiosk (7.5 x 3.8 x 5.0 m) on left-front basalt pier
    add_box(col_service, "Service_Kiosk_Body", [-22.0, 1.9, 20.5], [7.5, 3.8, 5.0], mat_ceramic, rot_sf_euler_deg=(0.0, 10.0, 0.0), bevel_w=0.08)
    add_box(col_service, "Service_Kiosk_Roof", [-22.0, 3.95, 20.5], [8.1, 0.45, 5.6], mat_graphite, rot_sf_euler_deg=(0.0, 10.0, 0.0), bevel_w=0.05)
    add_box(col_service, "Service_Kiosk_Glass", [-22.0, 2.35, 20.5], [7.65, 1.25, 5.15], mat_glass, rot_sf_euler_deg=(0.0, 10.0, 0.0), bevel_w=0.02)
    add_cylinder_between_sf(col_service, "Service_Kiosk_Mast", [-24.2, 4.1, 19.2], [-24.2, 8.6, 19.2], radius=0.14, mat=mat_graphite, vertices=6)

    # Ochre Dockside Utility Truck (5.2 x 2.35 x 2.1 m — instant human scale cue!)
    add_box(col_service, "Service_Truck_Bed", [-12.2, 1.05, 23.0], [3.5, 1.15, 2.1], mat_ochre, rot_sf_euler_deg=(0.0, 8.0, 0.0), bevel_w=0.05)
    add_box(col_service, "Service_Truck_Cab", [-9.8, 1.45, 22.65], [1.8, 1.85, 2.0], mat_ochre, rot_sf_euler_deg=(0.0, 8.0, 0.0), bevel_w=0.07)
    add_box(col_service, "Service_Truck_Windshield", [-9.1, 1.78, 22.55], [0.55, 0.72, 1.82], mat_glass, rot_sf_euler_deg=(0.0, 8.0, 0.0), bevel_w=0.02)
    for wi, (wx, wz) in enumerate([(-13.1, 24.0), (-13.1, 22.2), (-10.0, 23.55), (-10.0, 21.75)]):
        add_box(col_service, f"Service_Truck_Wheel_{wi}", [wx, 0.48, wz], [0.92, 0.92, 0.36], mat_graphite, rot_sf_euler_deg=(0.0, 8.0, 0.0), bevel_w=0.06)

    # Small Dockside Service Crane cleanly separated on starboard basalt apron (+21.5, 0, +20.5 m)
    add_box(col_service, "Pier_Crane_Base", [21.5, 1.1, 20.5], [3.2, 2.2, 3.2], mat_ochre, rot_sf_euler_deg=(0.0, -28.0, 0.0), bevel_w=0.08)
    add_cylinder_between_sf(col_service, "Pier_Crane_Boom", [21.5, 2.0, 20.5], [27.5, 9.8, 17.5], radius=0.35, mat=mat_ochre, vertices=6)

    # Coastal Pier Light Poles (9 m tall)
    for li, (lx, lz) in enumerate([(-34.0, 26.0), (-18.0, 26.8), (24.5, 17.5)]):
        add_cylinder_between_sf(col_service, f"Pier_LightPole_{li}", [lx, 0.0, lz], [lx, 9.2, lz], radius=0.14, mat=mat_graphite, vertices=6)
        add_box(col_service, f"Pier_LightLamp_{li}", [lx, 9.25, lz], [0.7, 0.32, 0.35], mat_beacon, bevel_w=0.03)

    # -----------------------------------------------------------------------
    # 5. Continuous Vertical +Y Carbon Tether (Reusing Read-Only H4 tether_core.glb!)
    # -----------------------------------------------------------------------
    h4_tether_meshes = _import_glb_meshes(H4_MESH_DIR / "tether_core.glb", "tether_core")
    # Tile 2 copies covering y = [0..3600] m straight to zenith!
    for ti, y_c in enumerate([900.0, 2700.0]):
        for mi, m in enumerate(h4_tether_meshes):
            # Override material slightly for crisp equatorial daylight readability while keeping 1.30 m exact geometry!
            m_copy = m.copy()
            m_copy.materials.clear()
            m_copy.materials.append(mat_tether)
            o = bpy.data.objects.new(f"H4_Tether_True1p30m_{ti}_{mi}", m_copy)
            o.location = sf_to_bl([0.0, y_c, 0.0])
            col_tether.objects.link(o)

    # Boost emissive beacons on imported H4 coupling_ring.glb
    for mat in bpy.data.materials:
        if not mat.use_nodes:
            continue
        for node in mat.node_tree.nodes:
            if node.type == "BSDF_PRINCIPLED":
                em = node.inputs.get("Emission Strength")
                if em and em.default_value > 0.1 and mat.name != "Mat_Amber_Beacon":
                    em.default_value = max(em.default_value, 3.2)

    # -----------------------------------------------------------------------
    # 6. 3D Layout Guide Environment (Inland Cliffs + Turquoise Sea Plane — used for Clay Proxy,
    #    Horizon/Coast Matte Layout Guides, Water Mask, and Foreground Cliff Occluder!)
    # -----------------------------------------------------------------------
    mat_sea_guide = make_painterly_mat("Mat_Guide_Sea", (0.14, 0.56, 0.66), roughness=0.22, metallic=0.05)
    mat_cliff_guide = make_painterly_mat("Mat_Guide_Headland", (0.34, 0.44, 0.22), roughness=0.90, metallic=0.0)
    mat_sand_guide = make_painterly_mat("Mat_Guide_Beach", (0.76, 0.68, 0.48), roughness=0.92, metallic=0.0)

    # Ocean plane at y = -4.2 m spanning 8,000 m
    bpy.ops.mesh.primitive_plane_add(size=8000.0, location=sf_to_bl([0.0, -4.2, 0.0]))
    sea_obj = bpy.context.active_object
    sea_obj.name = "Env_Ocean_Plane_yNeg4p2"
    sea_obj.data.materials.append(mat_sea_guide)
    scene.collection.objects.unlink(sea_obj); col_env.objects.link(sea_obj)

    # Inland Headland Bluffs (-X / -Z back-left & foreground lower-left promontory aligned with Shot 1 oil matte!)
    cliff_specs = [
        ("Env_Headland_FgLeft",  [-105.0, 10.0,  56.0], [58.0, 26.0, 56.0], mat_cliff_guide),
        ("Env_Headland_MidLeft", [-155.0, 18.0,  15.0], [110.0, 56.0, 115.0], mat_cliff_guide),
        ("Env_Headland_FarBack", [-220.0, 26.0, -140.0], [190.0, 82.0, 150.0], mat_cliff_guide),
        ("Env_Headland_Ridge",   [-120.0, 14.0, -185.0], [140.0, 48.0, 95.0], mat_cliff_guide),
        ("Env_Beach_Cove_Left",  [-102.0, -2.5,  -15.0], [45.0, 5.0, 85.0], mat_sand_guide),
    ]
    for cname, cpos, cdim, cmat in cliff_specs:
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=0.5, location=sf_to_bl(cpos))
        co = bpy.context.active_object
        co.name = cname
        co.scale = (cdim[0], cdim[2], cdim[1])
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        bpy.ops.object.shade_smooth()
        co.data.materials.append(cmat)
        scene.collection.objects.unlink(co); col_env.objects.link(co)

    # -----------------------------------------------------------------------
    # 7. Two Locked 3D Cameras saved cleanly inside .blend!
    # -----------------------------------------------------------------------
    cam_handles: Dict[str, bpy.types.Object] = {}
    for cam_key, cspec in spec["cameras"].items():
        cd = bpy.data.cameras.new(cspec["id"])
        co = bpy.data.objects.new(cspec["id"], cd)
        scene.collection.objects.link(co)
        set_camera_sf(co, cspec["pos_sf_m"], cspec["tgt_sf_m"], cspec["fov_v_deg"], 1280, 720)
        cam_handles[cam_key] = co
    scene.camera = cam_handles["shot1_coast_establish"]

    configure_cycles(scene, 1280, 720, samples=28, transparent=False)
    save_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(save_path))
    print(f"[H6] Saved editable parametric coastal anchor scene -> {save_path}")

    return {
        "scene": scene,
        "cams": cam_handles,
        "sun_obj": sun_obj,
        "maint_root": maint_root,
        "cols": {
            "quay": col_quay,
            "anchor": col_anchor,
            "maint": col_maint,
            "service": col_service,
            "tether": col_tether,
            "env": col_env,
        },
        "sea_obj": sea_obj,
    }


# ---------------------------------------------------------------------------
# Rendering Passes
# ---------------------------------------------------------------------------
def _set_col_render(col: bpy.types.Collection, visible: bool) -> None:
    col.hide_render = not visible


def render_blender_to(scene: bpy.types.Scene, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)


def run_build_and_guides(spec: dict) -> None:
    t0 = time.perf_counter()
    blend_path = SCENES_DIR / "h6_coast_anchor_station.blend"
    h = build_coastal_anchor_blend(spec, blend_path)
    scene: bpy.types.Scene = h["scene"]  # type: ignore
    cols: Dict[str, bpy.types.Collection] = h["cols"]  # type: ignore
    cams: Dict[str, bpy.types.Object] = h["cams"]  # type: ignore

    # Clay material override for clean 3D Proxy inspection
    mat_clay = bpy.data.materials.new("Mat_Proxy_Clay")
    mat_clay.use_nodes = True
    mat_clay.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.62, 0.64, 0.68, 1.0)
    mat_clay.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.78

    for shot_key, short in [("shot1_coast_establish", "shot1"), ("shot2_local_upward", "shot2")]:
        cspec = spec["cameras"][shot_key]
        cam_obj = cams[shot_key]
        scene.camera = cam_obj
        set_camera_sf(cam_obj, cspec["pos_sf_m"], cspec["tgt_sf_m"], cspec["fov_v_deg"], 1280, 720)

        # 1. Full 3D Clay Proxy (all 3D geometry + terrain guide, proving genuine 3D camera geometry!)
        for c in cols.values():
            _set_col_render(c, True)
        configure_cycles(scene, 1280, 720, samples=20, transparent=False)
        scene.view_layers[0].material_override = mat_clay
        render_blender_to(scene, PASSES_DIR / f"{short}_proxy_clay_720p.png")
        scene.view_layers[0].material_override = None

        # 2. Elevator-Free Environment Layout & Horizon Guide (ONLY Env cliffs + sea + sky — ZERO anchor!)
        for k, c in cols.items():
            _set_col_render(c, k == "env")
        configure_cycles(scene, 1280, 720, samples=20, transparent=False)
        render_blender_to(scene, PASSES_DIR / f"{short}_env_layout_guide_720p.png")

        # 3. Foreground Cliff Occluder Mask (for Shot 1 lower-left headland naturally overlapping inland end of causeway)
        for k, c in cols.items():
            _set_col_render(c, False)
        _set_col_render(cols["env"], True)
        for o in cols["env"].objects:
            o.hide_render = (o.name != "Env_Headland_FgLeft")
        configure_cycles(scene, 1280, 720, samples=8, transparent=True)
        render_blender_to(scene, PASSES_DIR / f"{short}_fg_cliff_mask_720p.png")
        for o in cols["env"].objects:
            o.hide_render = False

    print(f"[H6 Guides] Built .blend + Clay Proxies + Layout Guides in {time.perf_counter()-t0:.2f} s")


def render_passes_for_shot(
    spec: dict,
    blend_path: Path,
    shot_key: str,
    short: str,
    width: int,
    height: int,
    samples: int = 32,
    render_shadow_off: bool = True,
    render_local_edit: bool = True,
) -> dict:
    """Render separated Cycles 3D passes for a given shot & resolution from the editable .blend file."""
    t0 = time.perf_counter()
    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    scene = bpy.context.scene
    cspec = spec["cameras"][shot_key]
    cam_obj = bpy.data.objects[cspec["id"]]
    scene.camera = cam_obj
    maint_root = bpy.data.objects["Root_maint_deck_01"]
    col_quay = bpy.data.collections["01_Quay_And_Breakwater"]
    col_anchor = bpy.data.collections["02_Anchor_Structure_And_H4_Interfaces"]
    col_maint = bpy.data.collections["03_Maint_Deck_Ochre_Editable"]
    col_service = bpy.data.collections["04_Service_Scale_Reference"]
    col_tether = bpy.data.collections["05_Vertical_Tether_Zenith"]
    col_env = bpy.data.collections["06_Env_3D_Layout_Guide_Only"]

    tag = f"{short}_{height}p"
    sea_y = float(spec["facility_and_site"]["sea_level_y_m"])

    def enable_facility_only():
        for c in [col_quay, col_anchor, col_maint, col_service, col_tether]:
            c.hide_render = False
        col_env.hide_render = True
        for o in col_quay.objects:
            o.is_shadow_catcher = False

    # A. Clean 3D Facility RGBA Pass (Contact Shadows ON — full physical self-shadowing + pier contact shadows!)
    enable_facility_only()
    set_camera_sf(cam_obj, cspec["pos_sf_m"], cspec["tgt_sf_m"], cspec["fov_v_deg"], width, height)
    configure_cycles(scene, width, height, samples=samples, transparent=True)
    render_blender_to(scene, PASSES_DIR / f"{tag}_facility_shadowON_rgba.png")

    # B. Pure Isolated 3D Contact Shadow Catcher Pass (quay acts as shadow_catcher receiving ONLY cast shadows from anchor/maint/service!)
    for o in col_quay.objects:
        o.is_shadow_catcher = True
    for c in [col_anchor, col_maint, col_service, col_tether]:
        for o in c.objects:
            o.visible_camera = False
    configure_cycles(scene, width, height, samples=max(16, samples // 2), transparent=True)
    render_blender_to(scene, PASSES_DIR / f"{tag}_contact_shadow_catcher.png")
    # Restore visibility
    for o in col_quay.objects:
        o.is_shadow_catcher = False
    for c in [col_anchor, col_maint, col_service, col_tether]:
        for o in c.objects:
            o.visible_camera = True

    # C. Same-Camera Contact Shadows OFF Pass (upper structures cast ZERO shadows onto quay — proving real contact-shadow grounding!)
    if render_shadow_off:
        for c in [col_anchor, col_maint, col_service, col_tether]:
            for o in c.objects:
                o.visible_shadow = False
        configure_cycles(scene, width, height, samples=samples, transparent=True)
        render_blender_to(scene, PASSES_DIR / f"{tag}_facility_shadowOFF_rgba.png")
        for c in [col_anchor, col_maint, col_service, col_tether]:
            for o in c.objects:
                o.visible_shadow = True

    # D. True 3D Planar Water Reflection Pass (exact virtual camera mirrored across sea_level_y = -4.2 m!)
    enable_facility_only()
    set_camera_sf(cam_obj, cspec["pos_sf_m"], cspec["tgt_sf_m"], cspec["fov_v_deg"], width, height, mirror_water_y=sea_y)
    configure_cycles(scene, width, height, samples=max(16, samples // 2), transparent=True)
    render_blender_to(scene, PASSES_DIR / f"{tag}_water_refl_raw_rgba.png")

    # E. Semantic Water-Surface Mask (where ocean plane sits unoccluded by inland headland, for clean reflection masking!)
    set_camera_sf(cam_obj, cspec["pos_sf_m"], cspec["tgt_sf_m"], cspec["fov_v_deg"], width, height)
    for c in [col_quay, col_anchor, col_maint, col_service, col_tether]:
        c.hide_render = True
    col_env.hide_render = False
    for o in col_env.objects:
        o.is_holdout = (o.name != "Env_Ocean_Plane_yNeg4p2")
    configure_cycles(scene, width, height, samples=8, transparent=True)
    render_blender_to(scene, PASSES_DIR / f"{tag}_water_mask_rgba.png")
    for o in col_env.objects:
        o.is_holdout = False

    # F. Foreground Cliff Occluder Mask (at target resolution)
    for o in col_env.objects:
        o.hide_render = (o.name != "Env_Headland_FgLeft")
    configure_cycles(scene, width, height, samples=8, transparent=True)
    render_blender_to(scene, PASSES_DIR / f"{tag}_fg_cliff_mask_rgba.png")
    for o in col_env.objects:
        o.hide_render = False

    # G. Optional Local Edit Comparison: Move ONLY Ochre Maintenance Platform (+8.0 m upward in +Y -> +Z_bl)!
    # Re-renders ONLY 3D facility + contact shadow + water reflection; 2D oil matte is NEVER regenerated!
    if render_local_edit:
        edit_y = float(spec["parametric_anchor_components"]["independent_ground_structures"]["maint_deck_01"]["local_edit_variant_y_m"])
        maint_root.location = sf_to_bl([0.0, edit_y, 0.0])
        enable_facility_only()
        set_camera_sf(cam_obj, cspec["pos_sf_m"], cspec["tgt_sf_m"], cspec["fov_v_deg"], width, height)
        configure_cycles(scene, width, height, samples=samples, transparent=True)
        render_blender_to(scene, PASSES_DIR / f"{tag}_localEdit_facility_rgba.png")
        # Also re-render updated contact shadow catcher for moved deck!
        for o in col_quay.objects:
            o.is_shadow_catcher = True
        for c in [col_anchor, col_maint, col_service, col_tether]:
            for o in c.objects:
                o.visible_camera = False
        configure_cycles(scene, width, height, samples=max(16, samples // 2), transparent=True)
        render_blender_to(scene, PASSES_DIR / f"{tag}_localEdit_contact_shadow_catcher.png")
        for o in col_quay.objects:
            o.is_shadow_catcher = False
        for c in [col_anchor, col_maint, col_service, col_tether]:
            for o in c.objects:
                o.visible_camera = True
        # Also re-render mirrored reflection for moved deck!
        set_camera_sf(cam_obj, cspec["pos_sf_m"], cspec["tgt_sf_m"], cspec["fov_v_deg"], width, height, mirror_water_y=sea_y)
        configure_cycles(scene, width, height, samples=max(16, samples // 2), transparent=True)
        render_blender_to(scene, PASSES_DIR / f"{tag}_localEdit_water_refl_raw_rgba.png")

    wall = round(time.perf_counter() - t0, 2)
    print(f"[H6 Passes] Rendered all 3D passes for {tag} in {wall:.2f} s")
    return {"tag": tag, "width": width, "height": height, "wall_s": wall}


# ---------------------------------------------------------------------------
# Hybrid Oil-Painting Matte + 3D Facility + Contact Shadow + Water Reflection Compositor
# ---------------------------------------------------------------------------
def composite_hybrid_shot(
    matte_path: Path,
    facility_rgba_path: Path,
    water_refl_raw_path: Path,
    water_mask_path: Path,
    fg_cliff_mask_path: Path,
    out_path: Path,
    width: int,
    height: int,
    enable_water_reflection: bool = True,
    enable_fg_cliff_occlusion: bool = True,
    contact_shadow_darken: float = 0.0,
    contact_shadow_catcher_path: Optional[Path] = None,
    atmospheric_aerial_haze: float = 0.08,
) -> None:
    """
    Deterministic compositor fusing:
      1. Elevator-free impasto oil-painting coastal matte plate (sky, clouds, headland, turquoise sea)
      2. Real 3D planar water reflection (horizontally un-mirrored camera pass across y=-4.2 m, ripple-distorted & Fresnel-masked onto water!)
      3. Subtle painterly surf-foam waterline kiss strictly within water_mask right around the basalt caisson base
      4. Real 3D parametric Cycles facility (with H4 f3_impasto_brush_512.png surface grain & exact upper-right sun)
      5. Isolated 3D contact-shadow reinforcement (or clean OFF vs ON comparison)
      6. Real 3D foreground coastal cliff occlusion (lower-left painted headland naturally overlaps inland causeway end!)
    """
    matte = np.asarray(Image.open(matte_path).convert("RGB").resize((width, height), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    fac_im = np.asarray(Image.open(facility_rgba_path).convert("RGBA").resize((width, height), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    fac_rgb = fac_im[..., :3]
    fac_a = fac_im[..., 3:4]

    comp = matte.copy()
    yy, xx = np.meshgrid(np.arange(height, dtype=np.float32), np.arange(width, dtype=np.float32), indexing="ij")

    # 1. Real 3D Planar Water Reflection modulated by painted equatorial sea wave ripples!
    if enable_water_reflection and water_refl_raw_path.exists() and water_mask_path.exists():
        # Right-handed mirrored camera with up=-Z renders vertically right-side-up & horizontally mirrored -> flip X!
        refl_raw = np.asarray(Image.open(water_refl_raw_path).convert("RGBA").resize((width, height), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
        refl_raw = refl_raw[:, ::-1, :]
        wmask_im = np.asarray(Image.open(water_mask_path).convert("RGBA").resize((width, height), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
        wmask = wmask_im[..., 3]

        # Painterly horizontal wave-ripple displacement in screen space
        ripple_dx = (
            np.sin(yy * 0.30 + xx * 0.018) * 3.8
            + np.sin(yy * 0.72 - xx * 0.036) * 2.0
        ) * (width / 1280.0)
        sx = np.clip(np.rint(xx + ripple_dx).astype(np.int32), 0, width - 1)
        sy = np.clip(np.rint(yy).astype(np.int32), 0, height - 1)
        refl_rip = refl_raw[sy, sx]

        # Soft painterly water blur on reflection
        refl_pil = Image.fromarray(np.rint(np.clip(refl_rip * 255.0, 0, 255)).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius=1.8 * (height / 720.0)))
        refl_rip = np.asarray(refl_pil, dtype=np.float32) / 255.0

        # Fresnel-like reflection strength modulated strictly by water mask and outside opaque facility!
        refl_a = refl_rip[..., 3] * wmask * (1.0 - fac_a[..., 0]) * 0.50
        # Tint reflection gently toward warm-turquoise equatorial sea water
        water_tint = np.array([0.78, 0.94, 0.98], dtype=np.float32)[None, None, :]
        comp = comp * (1.0 - refl_a[..., None]) + (refl_rip[..., :3] * water_tint) * refl_a[..., None]

        # Subtle coastal surf-foam contact ring strictly inside water mask hugging the basalt waterline!
        fac_dil_small = np.asarray(
            Image.fromarray(np.rint(fac_a[..., 0] * 255.0).astype(np.uint8)).filter(ImageFilter.MaxFilter(int(9 * height / 720) | 1)),
            dtype=np.float32,
        ) / 255.0
        fac_dil_soft = np.asarray(
            Image.fromarray(np.rint(fac_dil_small * 255.0).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius=3.0 * (height / 720.0))),
            dtype=np.float32,
        ) / 255.0
        foam_band = np.clip(fac_dil_soft - fac_a[..., 0], 0.0, 1.0) * wmask
        # Only below waterline zone (lower 42% of frame) and broken up by organic wave modulation!
        wave_break = np.clip(0.55 + 0.45 * np.sin(xx * 0.08 + yy * 0.25) * np.cos(xx * 0.035 - yy * 0.14), 0.0, 1.0)
        foam_a = foam_band * wave_break * (yy > height * 0.58).astype(np.float32) * 0.62
        foam_col = np.array([0.92, 0.96, 0.97], dtype=np.float32)[None, None, :]
        comp = comp * (1.0 - foam_a[..., None]) + foam_col * foam_a[..., None]

    # 2. Subtle equatorial coastal aerial haze unifying 3D shadows with warm-blue marine atmosphere
    if atmospheric_aerial_haze > 0.0:
        haze_col = np.array([0.52, 0.68, 0.80], dtype=np.float32)[None, None, :]
        fac_rgb = fac_rgb * (1.0 - atmospheric_aerial_haze) + haze_col * atmospheric_aerial_haze * (0.35 + 0.65 * (1.0 - fac_rgb))

    # 3. Composite 3D Facility cleanly over oil-painted sea/sky + reflection + surf foam
    comp = fac_rgb * fac_a + comp * (1.0 - fac_a)

    # 4. Subtle painterly contact-shadow grounding reinforcement right at pier/structure joints
    if contact_shadow_darken > 0.0 and contact_shadow_catcher_path is not None and contact_shadow_catcher_path.exists():
        sh_im = np.asarray(Image.open(contact_shadow_catcher_path).convert("RGBA").resize((width, height), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
        sh_a = sh_im[..., 3:4] * fac_a
        comp = comp * (1.0 - sh_a * contact_shadow_darken)

    # 5. Real 3D Foreground Coastal Cliff Occlusion (lower-left painted headland naturally overlaps inland end of causeway!)
    if enable_fg_cliff_occlusion and fg_cliff_mask_path.exists():
        fg_m = np.asarray(Image.open(fg_cliff_mask_path).convert("RGBA").resize((width, height), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
        fg_a_pil = Image.fromarray(np.rint(fg_m[..., 3] * 255.0).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius=3.5 * (height / 720.0)))
        fg_a = (np.asarray(fg_a_pil, dtype=np.float32) / 255.0)[..., None]
        comp = matte * fg_a + comp * (1.0 - fg_a)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.rint(np.clip(comp, 0.0, 1.0) * 255.0).astype(np.uint8)).save(out_path)


def run_composite_all(spec: dict, include_1080p: bool = False) -> dict:
    t0 = time.perf_counter()
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    jobs = [
        ("shot1", 1280, 720, MATTES_DIR / "h6_shot1_oil_coast_matte.png", True),
        ("shot2", 1280, 720, MATTES_DIR / "h6_shot2_oil_coast_matte.png", False),
    ]
    if include_1080p:
        jobs.append(("shot1", 1920, 1080, MATTES_DIR / "h6_shot1_oil_coast_matte.png", True))

    for short, W, H, matte_p, use_fg_occ in jobs:
        assert matte_p.exists(), f"Missing oil-painting matte plate: {matte_p}"
        tag = f"{short}_{H}p"
        # 1. Final Clean Unmarked Shot (Contact Shadows ON + Water Reflection ON)
        composite_hybrid_shot(
            matte_p,
            PASSES_DIR / f"{tag}_facility_shadowON_rgba.png",
            PASSES_DIR / f"{tag}_water_refl_raw_rgba.png",
            PASSES_DIR / f"{tag}_water_mask_rgba.png",
            PASSES_DIR / f"{tag}_fg_cliff_mask_rgba.png",
            FRAMES_DIR / f"h6_{short}_final_unmarked_{H}p.png",
            W, H,
            enable_water_reflection=True,
            enable_fg_cliff_occlusion=use_fg_occ,
            contact_shadow_darken=0.12,
            contact_shadow_catcher_path=PASSES_DIR / f"{tag}_contact_shadow_catcher.png",
            atmospheric_aerial_haze=0.07 if short == "shot1" else 0.04,
        )
        if H == 720:
            # 2. Same-Camera Contact Shadow OFF Comparison
            composite_hybrid_shot(
                matte_p,
                PASSES_DIR / f"{tag}_facility_shadowOFF_rgba.png",
                PASSES_DIR / f"{tag}_water_refl_raw_rgba.png",
                PASSES_DIR / f"{tag}_water_mask_rgba.png",
                PASSES_DIR / f"{tag}_fg_cliff_mask_rgba.png",
                FRAMES_DIR / f"h6_{short}_shadowOFF_{H}p.png",
                W, H,
                enable_water_reflection=True,
                enable_fg_cliff_occlusion=use_fg_occ,
                contact_shadow_darken=0.0,
                atmospheric_aerial_haze=0.07 if short == "shot1" else 0.04,
            )
            # 3. Same-Camera Local Edit Comparison (maint_deck shifted +8.0 m; oil matte 100% UNCHANGED!)
            composite_hybrid_shot(
                matte_p,
                PASSES_DIR / f"{tag}_localEdit_facility_rgba.png",
                PASSES_DIR / f"{tag}_localEdit_water_refl_raw_rgba.png",
                PASSES_DIR / f"{tag}_water_mask_rgba.png",
                PASSES_DIR / f"{tag}_fg_cliff_mask_rgba.png",
                FRAMES_DIR / f"h6_{short}_localEdit_deckUp8m_{H}p.png",
                W, H,
                enable_water_reflection=True,
                enable_fg_cliff_occlusion=use_fg_occ,
                contact_shadow_darken=0.12,
                contact_shadow_catcher_path=PASSES_DIR / f"{tag}_localEdit_contact_shadow_catcher.png",
                atmospheric_aerial_haze=0.07 if short == "shot1" else 0.04,
            )

    wall = round(time.perf_counter() - t0, 2)
    print(f"[H6 Composite] Composited all shots (include_1080p={include_1080p}) in {wall:.2f} s")
    return {"wall_s": wall, "include_1080p": include_1080p}


def main() -> None:
    argv = sys.argv
    argv = argv[argv.index("--") + 1 :] if "--" in argv else []
    parser = argparse.ArgumentParser(description="Starfire H6 Parametric Coastal Anchor Builder & Compositor")
    parser.add_argument("--mode", choices=["build_and_guides", "render_passes", "composite", "hero_1080p"], required=True)
    args = parser.parse_args(argv)

    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    blend_path = SCENES_DIR / "h6_coast_anchor_station.blend"

    if args.mode == "build_and_guides":
        run_build_and_guides(spec)
    elif args.mode == "render_passes":
        t1 = render_passes_for_shot(spec, blend_path, "shot1_coast_establish", "shot1", 1280, 720, samples=32, render_shadow_off=True, render_local_edit=True)
        t2 = render_passes_for_shot(spec, blend_path, "shot2_local_upward", "shot2", 1280, 720, samples=32, render_shadow_off=True, render_local_edit=True)
        (H6_ROOT / "deliverables/passes/render_passes_720p_timing.json").write_text(json.dumps({"shot1": t1, "shot2": t2}, indent=2))
    elif args.mode == "composite":
        run_composite_all(spec, include_1080p=False)
    elif args.mode == "hero_1080p":
        t1080 = render_passes_for_shot(spec, blend_path, "shot1_coast_establish", "shot1", 1920, 1080, samples=40, render_shadow_off=False, render_local_edit=False)
        run_composite_all(spec, include_1080p=True)
        (H6_ROOT / "deliverables/passes/render_hero_1080p_timing.json").write_text(json.dumps(t1080, indent=2))


if __name__ == "__main__":
    main()
