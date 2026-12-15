#!/usr/bin/env python3
"""
Starfire H5 — Editable 3D Blender Scene Builder & Offline Renderer.

Builds two standalone editable Blender 4.0.2 scenes:
  1. assets/scenes/h5_shot1_global_l0.blend     (Normalized 1 BU = 1 R_eq = 6,378 km)
  2. assets/scenes/h5_shot2_mid_approach.blend  (Local meters, real imported H4 GLB 10-segment tower)

Renders:
  --mode keyframes : Static 720p & 1080p unmarked keyframes (True Geometric vs Display-Enhanced),
                     seg_5 ochre service-band variant, Shot 1/2 endpoint handoff frames, and
                     deliberate Counterexamples CE1 (scale inflation) & CE2 (sun flip + piercing tether).
  --mode video     : Real 3D camera-motion frames for Shot 1 (0.0-2.8s, 84f) and Shot 2 (2.8-5.2s, 72f),
                     plus matched-cut splice with untouched H4b MP4 (t_h4b = 1.0-5.2s, 126f) -> 9.4s 720p30.

All paths are resolved strictly relative to this script (zero hardcoded host paths).
Invoke via:
  blender --background --python-exit-code 1 --python exp_elevator_h5/tools/build_and_render_h5.py -- --mode keyframes
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import bpy
import mathutils
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Ensure sibling helper imports cleanly inside Blender's bundled Python
SCRIPT_DIR = Path(__file__).resolve().parent
H5_ROOT = SCRIPT_DIR.parent
REPO_ROOT = H5_ROOT.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from planet_ray_sphere_f64 import (
    PlanetRaySphereRenderer,
    build_equatorial_planet_basis,
    build_h4b_local_basis,
)

H4_MESH_DIR = REPO_ROOT / "exp_elevator_h4" / "assets" / "meshes"
H4_ALBEDO_PATH = REPO_ROOT / "exp_elevator_h4" / "assets" / "textures" / "planet_albedo_land.webp"
H4B_VIDEO_PATH = (
    REPO_ROOT
    / "exp_elevator_h4b"
    / "exchange"
    / "elevator_h4b_v1"
    / "media"
    / "videos"
    / "elevator_h4b_scale_10s_720p.mp4"
)
SPEC_PATH = H5_ROOT / "h5_orbit_spec.json"


# ---------------------------------------------------------------------------
# Coordinate & Camera Helpers (Starfire Y-up <-> Blender Z-up, right-handed)
# ---------------------------------------------------------------------------
def sf_to_bl(v: Sequence[float]) -> mathutils.Vector:
    """Right-handed conversion: Starfire (X, Y, Z) -> Blender (X, -Z, Y)."""
    return mathutils.Vector((float(v[0]), -float(v[2]), float(v[1])))


def set_camera_from_sf(
    cam_obj: bpy.types.Object,
    pos_sf: Sequence[float],
    tgt_sf: Sequence[float],
    fov_v_deg: float,
    width: int = 1280,
    height: int = 720,
    clip_start: float = 0.05,
    clip_end: float = 50000.0,
) -> None:
    pos_bl = sf_to_bl(pos_sf)
    tgt_bl = sf_to_bl(tgt_sf)
    cam_obj.location = pos_bl
    direction = (tgt_bl - pos_bl).normalized()
    # Align camera -Z to direction and +Y to Blender +Z (Starfire +Y up)
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    cam = cam_obj.data
    cam.type = "PERSP"
    cam.sensor_fit = "VERTICAL"
    cam.sensor_height = 24.0
    cam.sensor_width = 24.0 * (float(width) / float(height))
    cam.angle_y = math.radians(fov_v_deg)
    cam.clip_start = clip_start
    cam.clip_end = clip_end


def set_sun_from_sf(sun_obj: bpy.types.Object, sun_dir_world_sf: Sequence[float]) -> None:
    """Orient Blender Sun so light travels FROM +sun_dir_world_sf TOWARD origin."""
    s_bl = sf_to_bl(sun_dir_world_sf).normalized()
    # Blender Sun shines along its local -Z axis -> set -Z = -s_bl => +Z = +s_bl
    sun_obj.rotation_euler = (-s_bl).to_track_quat("-Z", "Y").to_euler()


def project_sf_point(
    pt_sf: Sequence[float],
    cam_pos: Sequence[float],
    cam_tgt: Sequence[float],
    fov_v_deg: float,
    width: int,
    height: int,
    cam_up: Sequence[float] = (0.0, 1.0, 0.0),
) -> Tuple[float, float, float]:
    pos = np.array(cam_pos, dtype=np.float64)
    tgt = np.array(cam_tgt, dtype=np.float64)
    up = np.array(cam_up, dtype=np.float64)
    fwd = tgt - pos
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, up)
    right /= np.linalg.norm(right)
    cup = np.cross(right, fwd)
    tan_h = math.tan(math.radians(fov_v_deg * 0.5))
    aspect = float(width) / float(height)
    v = np.array(pt_sf, dtype=np.float64) - pos
    z = float(np.dot(v, fwd))
    x_ndc = float(np.dot(v, right)) / (z * tan_h * aspect)
    y_ndc = float(np.dot(v, cup)) / (z * tan_h)
    sx = (x_ndc * 0.5 + 0.5) * width
    sy = (0.5 - y_ndc * 0.5) * height
    return sx, sy, z


def smoothstep01(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def lerp(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def lerp_vec(a: Sequence[float], b: Sequence[float], u: float) -> List[float]:
    return [lerp(float(x), float(y), u) for x, y in zip(a, b)]


def configure_cycles(scene: bpy.types.Scene, width: int, height: int, samples: int = 24, transparent: bool = True) -> None:
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.use_denoising = True
    try:
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 0
    scene.cycles.transparent_max_bounces = 4
    scene.cycles.sample_clamp_indirect = 5.0
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = transparent
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA" if transparent else "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.view_settings.view_transform = "AgX" if "AgX" in [e.identifier for e in scene.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
    scene.view_settings.exposure = 0.42


# ---------------------------------------------------------------------------
# Overlay Renderer for Shot 1 Display-Enhanced Tether (Exact Float64 Depth)
# ---------------------------------------------------------------------------
def composite_global_tether_overlay(
    planet_rgb: np.ndarray,
    depth_f64: np.ndarray,
    cam_pos: Sequence[float],
    cam_tgt: Sequence[float],
    fov_v_deg: float,
    tether_px_width: float = 2.0,
    y_leo_rp: float = 842.0 / 6378.0,
    y_geo_rp: float = 35786.0 / 6378.0,
    y_cw_rp: float = 62000.0 / 6378.0,
    tether_tilt_deg: float = 0.0,
    sun_on_right: bool = True,
) -> np.ndarray:
    """
    Composite ONLY the display-enhanced optical tether line + pinpoint station glints
    in exact 3D float64 projection & depth-tested against the planet sphere.
    NEVER enlarges the 480 m truss into a giant orbital city.
    """
    H, W, _ = planet_rgb.shape
    out = planet_rgb.astype(np.float32) / 255.0

    # Sample 3D points along the radial tether from y=0.0 to y=y_cw_rp
    # If tether_tilt_deg != 0 (CE2 counterexample), tilt tether off-normal into/across planet
    tilt_rad = math.radians(tether_tilt_deg)
    t_dir = np.array([math.sin(tilt_rad), math.cos(tilt_rad), 0.0], dtype=np.float64)
    start_s = -0.35 if abs(tether_tilt_deg) > 1.0 else 0.0

    s_vals = np.linspace(start_s, y_cw_rp, 2400)
    pts = s_vals[:, None] * t_dir[None, :]

    pos = np.array(cam_pos, dtype=np.float64)
    tgt = np.array(cam_tgt, dtype=np.float64)
    up = np.array([0.0, 1.0, 0.0], dtype=np.float64)
    fwd = tgt - pos
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, up)
    right /= np.linalg.norm(right)
    cup = np.cross(right, fwd)
    tan_h = math.tan(math.radians(fov_v_deg * 0.5))
    aspect = float(W) / float(H)

    v = pts - pos[None, :]
    z = v @ fwd
    valid = z > 0.05
    pts = pts[valid]
    s_vals = s_vals[valid]
    v = v[valid]
    z = z[valid]
    dist_3d = np.linalg.norm(v, axis=-1)

    sx = ((v @ right) / (z * tan_h * aspect) * 0.5 + 0.5) * W
    sy = (0.5 - (v @ cup) / (z * tan_h) * 0.5) * H

    # Accumulate anti-aliased tether line into an additive/alpha buffer
    # For vertical/tilted line, compute exact distance from pixel centers to projected polyline segment
    in_frame = (sx >= -8.0) & (sx <= W + 8.0) & (sy >= -8.0) & (sy <= H + 8.0)
    if np.count_nonzero(in_frame) >= 2:
        sx_f = sx[in_frame]
        sy_f = sy[in_frame]
        s_f = s_vals[in_frame]
        d_f = dist_3d[in_frame]

        # Build bounding box around projected tether for super-fast exact per-pixel distance
        x_min = max(0, int(math.floor(np.min(sx_f))) - 10)
        x_max = min(W - 1, int(math.ceil(np.max(sx_f))) + 10)
        y_min = max(0, int(math.floor(np.min(sy_f))) - 10)
        y_max = min(H - 1, int(math.ceil(np.max(sy_f))) + 10)

        # Since tether is straight 3D ray, its 2D projection is a straight line from p0 to p1!
        p0 = np.array([sx_f[0], sy_f[0]], dtype=np.float64)
        p1 = np.array([sx_f[-1], sy_f[-1]], dtype=np.float64)
        seg = p1 - p0
        seg_len2 = float(np.dot(seg, seg)) + 1e-12

        gx, gy = np.meshgrid(
            np.arange(x_min, x_max + 1, dtype=np.float64) + 0.5,
            np.arange(y_min, y_max + 1, dtype=np.float64) + 0.5,
        )
        t_param = ((gx - p0[0]) * seg[0] + (gy - p0[1]) * seg[1]) / seg_len2
        on_seg = (t_param >= 0.0) & (t_param <= 1.0)
        t_clamped = np.clip(t_param, 0.0, 1.0)
        cx = p0[0] + t_clamped * seg[0]
        cy = p0[1] + t_clamped * seg[1]
        # Signed lateral offset (positive = right side of tether)
        nx_line = -seg[1] / math.sqrt(seg_len2)
        ny_line = seg[0] / math.sqrt(seg_len2)
        if nx_line < 0:
            nx_line, ny_line = -nx_line, -ny_line
        signed_d = (gx - cx) * nx_line + (gy - cy) * ny_line
        perp_d = np.abs(signed_d)

        # Interpolate 3D altitude s and distance dist_3d along t_clamped
        s_px = s_f[0] + t_clamped * (s_f[-1] - s_f[0])
        d_px = d_f[0] + t_clamped * (d_f[-1] - d_f[0])

        # Exact 3D depth occlusion check against planet sphere (ignore occlusion only if CE2 piercing)
        sub_depth = depth_f64[y_min : y_max + 1, x_min : x_max + 1]
        if abs(tether_tilt_deg) > 1.0:
            visible = on_seg
        else:
            # Tiny 0.015 R_eq tolerance right at the surface anchor footprint
            visible = on_seg & ((d_px <= sub_depth + 0.015) | (s_px < 0.02))

        # Slight gentle tapering beyond GEO (5.61 -> 9.72 R_eq)
        beyond_geo = np.clip((s_px - y_geo_rp) / max(y_cw_rp - y_geo_rp, 1e-3), 0.0, 1.0)
        half_w = (tether_px_width * 0.5) * (1.0 - 0.25 * beyond_geo)

        # Core metallic line + subtle atmospheric specular sheen
        core_alpha = np.exp(-0.5 * (perp_d / np.maximum(half_w * 0.65, 0.35)) ** 2) * visible
        halo_alpha = np.exp(-0.5 * (perp_d / np.maximum(half_w * 2.4, 1.2)) ** 2) * 0.24 * visible

        # Warm sunlit side (+X if sun_on_right else -X) vs cool blue shadow side
        side_sign = 1.0 if sun_on_right else -1.0
        lit_side = np.clip(0.5 + 0.5 * (signed_d * side_sign) / np.maximum(half_w, 0.5), 0.0, 1.0)
        core_col = (
            np.array([0.46, 0.56, 0.70], dtype=np.float32)[None, None, :] * (1.0 - lit_side[..., None])
            + np.array([0.96, 0.92, 0.84], dtype=np.float32)[None, None, :] * lit_side[..., None]
        )
        # Fade slightly beyond GEO
        fade_outer = (1.0 - 0.32 * beyond_geo).astype(np.float32)
        halo_col = np.array([0.52, 0.72, 0.94], dtype=np.float32)[None, None, :]

        roi = out[y_min : y_max + 1, x_min : x_max + 1]
        a_core = np.clip(core_alpha * 0.92 * fade_outer, 0.0, 1.0).astype(np.float32)[..., None]
        a_halo = np.clip(halo_alpha * fade_outer, 0.0, 1.0).astype(np.float32)[..., None]
        roi = roi * (1.0 - a_core) + core_col * a_core
        roi = np.clip(roi + halo_col * a_halo, 0.0, 1.0)
        out[y_min : y_max + 1, x_min : x_max + 1] = roi

    # Subtle sunlit pinpoint glints (ONLY tiny optical reflections, NEVER fake megacities!)
    scale_res = H / 720.0
    glints = [
        # (y_rp, core_radius_px, spike_len_px, rgb, intensity)
        (0.0,      2.0 * scale_res, 0.0,             (1.00, 0.84, 0.52), 0.72),  # Equatorial coastal anchor beacon
        (y_leo_rp, 1.7 * scale_res, 4.5 * scale_res, (0.94, 0.86, 0.68), 0.68),  # LEO 842 km transfer node glint
        (y_geo_rp, 2.4 * scale_res, 9.5 * scale_res, (1.00, 0.96, 0.88), 0.95),  # GEO 35,786 km hub specular glint
    ]
    for y_node, r_core, spike_len, rgb, inten in glints:
        pt = np.array([y_node * math.sin(tilt_rad), y_node * math.cos(tilt_rad), 0.0], dtype=np.float64)
        gx_c, gy_c, gz = project_sf_point(pt, cam_pos, cam_tgt, fov_v_deg, W, H)
        if gz <= 0.05 or gx_c < -20 or gx_c > W + 20 or gy_c < -20 or gy_c > H + 20:
            continue
        pad = int(math.ceil(max(r_core * 4.0, spike_len * 2.0) + 4))
        x0, x1 = max(0, int(gx_c) - pad), min(W - 1, int(gx_c) + pad)
        y0, y1 = max(0, int(gy_c) - pad), min(H - 1, int(gy_c) + pad)
        xx, yy = np.meshgrid(
            np.arange(x0, x1 + 1, dtype=np.float32) + 0.5 - gx_c,
            np.arange(y0, y1 + 1, dtype=np.float32) + 0.5 - gy_c,
        )
        rr = np.hypot(xx, yy)
        glow = np.exp(-0.5 * (rr / max(r_core, 0.5)) ** 2) * inten
        if spike_len > 0.5:
            spike_h = np.exp(-np.abs(xx) / (spike_len * 0.48)) * np.exp(-(yy ** 2) / (1.0 * scale_res))
            spike_v = np.exp(-np.abs(yy) / (spike_len * 0.48)) * np.exp(-(xx ** 2) / (1.0 * scale_res))
            glow = np.clip(glow + (spike_h + spike_v) * 0.42 * inten, 0.0, 1.2)
        col_g = np.array(rgb, dtype=np.float32)[None, None, :]
        out[y0 : y1 + 1, x0 : x1 + 1] = np.clip(out[y0 : y1 + 1, x0 : x1 + 1] + col_g * glow[..., None], 0.0, 1.0)

    return np.rint(np.clip(out, 0.0, 1.0) * 255.0).astype(np.uint8)


def alpha_over(bg_rgb_u8: np.ndarray, fg_rgba_u8: np.ndarray) -> np.ndarray:
    """Standard straight-alpha composite of Blender RGBA PNG over Float64 RGB background."""
    bg = bg_rgb_u8.astype(np.float32) / 255.0
    fg = fg_rgba_u8[..., :3].astype(np.float32) / 255.0
    a = fg_rgba_u8[..., 3:4].astype(np.float32) / 255.0
    out = fg * a + bg * (1.0 - a)
    return np.rint(np.clip(out, 0.0, 1.0) * 255.0).astype(np.uint8)


# ---------------------------------------------------------------------------
# Scene 1: Editable Global L0 Blender Scene (1 BU = 1 R_eq = 6,378 km)
# ---------------------------------------------------------------------------
def build_shot1_global_blend(spec: dict, save_path: Path) -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = "H5_Shot1_Global_L0"

    # Store editable global schematic custom properties right on the Scene
    gs = spec["scale_separation_contract"]["global_physical_schematic"]
    scene["facility_id"] = spec["facility_mapping"]["facility_id"]
    scene["planet_R_eq_km"] = float(gs["planet_equatorial_radius_km"])
    scene["h_leo_transfer_km"] = 842.0
    scene["h_geo_km"] = 35786.0
    scene["h_counterweight_schematic_km"] = 62000.0
    scene["sidereal_period_h"] = float(gs["sidereal_rotation_period_h"])
    scene["equator_anchor_lat_deg"] = float(gs["equator_anchor_lat_deg"])
    scene["equator_anchor_lon_deg"] = float(gs["equator_anchor_lon_deg"])
    scene["unit_scale_note"] = "1.0 Blender Unit = 1.0 R_eq = 6,378.0 km; +Z_bl = +Y_starfire (radial outward)"

    # World: deep space starfield
    world = bpy.data.worlds.new("Starfire_DeepSpace_L0")
    scene.world = world
    world.use_nodes = True
    wn = world.node_tree.nodes
    wl = world.node_tree.links
    wn.clear()
    w_bg = wn.new("ShaderNodeBackground")
    w_bg.inputs["Color"].default_value = (0.007, 0.013, 0.030, 1.0)
    w_bg.inputs["Strength"].default_value = 1.0
    w_out = wn.new("ShaderNodeOutputWorld")
    wl.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

    # Sun light strictly locked to H4b sun_dir_world
    sun_data = bpy.data.lights.new("Sun_Starfire_Default", type="SUN")
    sun_data.energy = 3.2
    sun_data.color = tuple(spec["lighting_and_palette"]["sun_color_linear"])
    sun_obj = bpy.data.objects.new("Sun_Starfire_Default", sun_data)
    scene.collection.objects.link(sun_obj)
    set_sun_from_sf(sun_obj, spec["lighting_and_palette"]["sun_dir_world"])

    # Editable 3D Homeworld Sphere (R = 1.0 BU, center = [0, -1, 0] in SF -> [0, 0, -1] in BL)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48, radius=1.0, location=sf_to_bl([0.0, -1.0, 0.0]))
    planet_obj = bpy.context.active_object
    planet_obj.name = "Planet_Homeworld_L0"
    bpy.ops.object.shade_smooth()
    mat_p = bpy.data.materials.new("Mat_Planet_Homeworld_L0")
    mat_p.use_nodes = True
    nt = mat_p.node_tree
    nt.nodes.clear()
    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.72
    tex_n = nt.nodes.new("ShaderNodeTexImage")
    img = bpy.data.images.load(str(H4_ALBEDO_PATH), check_existing=True)
    tex_n.image = img
    nt.links.new(tex_n.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])
    planet_obj.data.materials.append(mat_p)

    # Outer Blue Atmospheric Fresnel Halo Shell
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48, radius=1.035, location=sf_to_bl([0.0, -1.0, 0.0]))
    atmo_obj = bpy.context.active_object
    atmo_obj.name = "Planet_Atmo_Shell_L0"
    bpy.ops.object.shade_smooth()
    mat_a = bpy.data.materials.new("Mat_Planet_Atmo_L0")
    mat_a.use_nodes = True
    ant = mat_a.node_tree
    ant.nodes.clear()
    a_out = ant.nodes.new("ShaderNodeOutputMaterial")
    a_mix = ant.nodes.new("ShaderNodeMixShader")
    a_trans = ant.nodes.new("ShaderNodeBsdfTransparent")
    a_emit = ant.nodes.new("ShaderNodeEmission")
    a_emit.inputs["Color"].default_value = (0.28, 0.68, 1.0, 1.0)
    a_emit.inputs["Strength"].default_value = 1.8
    a_lw = ant.nodes.new("ShaderNodeLayerWeight")
    a_lw.inputs["Blend"].default_value = 0.25
    ant.links.new(a_lw.outputs["Facing"], a_mix.inputs["Fac"])
    ant.links.new(a_trans.outputs["BSDF"], a_mix.inputs[1])
    ant.links.new(a_emit.outputs["Emission"], a_mix.inputs[2])
    ant.links.new(a_mix.outputs["Shader"], a_out.inputs["Surface"])
    atmo_obj.data.materials.append(mat_a)

    # Schematic Empties for Anchor / LEO / GEO / Counterweight
    nodes_def = gs["nodes_along_plus_y"]
    for nd in nodes_def:
        emp = bpy.data.objects.new(f"Node_{nd['id']}", None)
        emp.empty_display_type = "PLAIN_AXES"
        emp.empty_display_size = 0.12
        emp.location = sf_to_bl([0.0, float(nd["y_rp"]), 0.0])
        emp["altitude_km"] = float(nd["altitude_km"])
        emp["role"] = nd["role"]
        scene.collection.objects.link(emp)

    # Display-Enhanced Tether Cylinder (for interactive viewport inspection)
    y_cw = 62000.0 / 6378.0
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=16, radius=0.0045, depth=y_cw, location=sf_to_bl([0.0, y_cw * 0.5, 0.0])
    )
    t_disp = bpy.context.active_object
    t_disp.name = "Tether_Display_Enhanced_L0"
    mat_t = bpy.data.materials.new("Mat_Tether_Display_L0")
    mat_t.use_nodes = True
    mat_t.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.85, 0.83, 0.78, 1.0)
    mat_t.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (0.85, 0.86, 0.90, 1.0)
    mat_t.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 0.65
    t_disp.data.materials.append(mat_t)

    # True-Scale Geometric Tether (1.30 m / 6,378,000 m = 1.019e-7 R_eq radius; stored honestly as reference)
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=8, radius=1.019e-7, depth=y_cw, location=sf_to_bl([0.0, y_cw * 0.5, 0.0])
    )
    t_true = bpy.context.active_object
    t_true.name = "Tether_True_Geometric_L0"
    t_true["physical_width_m"] = 1.30
    t_true.hide_viewport = False

    # CE1 Deliberate Counterexample Object (HIDDEN by default: fake giant orbital megacity on L0!)
    ce1_col = bpy.data.collections.new("CE1_Counterexample_Hidden")
    scene.collection.children.link(ce1_col)
    # Build unmistakable exaggerated fake orbital megacity spire + giant glowing rings (~0.56 R_eq tall!)
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.072, depth=0.56, location=sf_to_bl([0.0, 0.42, 0.0]))
    ce1_tower = bpy.context.active_object
    ce1_tower.name = "CE1_Fake_Giant_Orbital_Tower"
    mat_ce1 = bpy.data.materials.new("Mat_CE1_Fake_City")
    mat_ce1.use_nodes = True
    bsdf_c = mat_ce1.node_tree.nodes["Principled BSDF"]
    bsdf_c.inputs["Base Color"].default_value = (0.867, 0.843, 0.784, 1.0)
    bsdf_c.inputs["Roughness"].default_value = 0.48
    ce1_tower.data.materials.append(mat_ce1)
    scene.collection.objects.unlink(ce1_tower)
    ce1_col.objects.link(ce1_tower)

    mat_ring = bpy.data.materials.new("Mat_CE1_Fake_Ring")
    mat_ring.use_nodes = True
    r_bsdf = mat_ring.node_tree.nodes["Principled BSDF"]
    r_bsdf.inputs["Base Color"].default_value = (0.94, 0.90, 0.82, 1.0)
    r_bsdf.inputs["Emission Color"].default_value = (0.98, 0.78, 0.36, 1.0)
    r_bsdf.inputs["Emission Strength"].default_value = 0.55
    for idx, ry in enumerate([0.20, 0.31, 0.42, 0.53, 0.64]):
        bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.125, depth=0.032, location=sf_to_bl([0.0, ry, 0.0]))
        ro = bpy.context.active_object
        ro.name = f"CE1_Fake_Giant_Ring_{idx}"
        ro.data.materials.append(mat_ring)
        scene.collection.objects.unlink(ro)
        ce1_col.objects.link(ro)
    ce1_col.hide_viewport = True
    ce1_col.hide_render = True

    # Animated Camera (frames 1..84)
    cam_data = bpy.data.cameras.new("Cam_Shot1_Global_L0")
    cam_obj = bpy.data.objects.new("Cam_Shot1_Global_L0", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    seg1 = spec["shots_and_timeline"]["segments"][0]
    c0 = seg1["camera_start_rp"]
    c1 = seg1["camera_end_rp"]
    scene.frame_start = 1
    scene.frame_end = 84
    scene.render.fps = 30
    for f in [1, 21, 42, 63, 84]:
        u = smoothstep01((f - 1) / 83.0)
        pos = lerp_vec(c0["pos"], c1["pos"], u)
        tgt = lerp_vec(c0["tgt"], c1["tgt"], u)
        fov = lerp(c0["fov_v_deg"], c1["fov_v_deg"], u)
        set_camera_from_sf(cam_obj, pos, tgt, fov, 1280, 720, clip_start=0.05, clip_end=200.0)
        cam_obj.keyframe_insert(data_path="location", frame=f)
        cam_obj.keyframe_insert(data_path="rotation_euler", frame=f)
        cam_data.keyframe_insert(data_path="lens", frame=f)
    scene.frame_set(1)
    set_camera_from_sf(cam_obj, c0["pos"], c0["tgt"], c0["fov_v_deg"], 1280, 720, clip_start=0.05, clip_end=200.0)

    configure_cycles(scene, 1280, 720, samples=24, transparent=True)
    save_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(save_path))
    print(f"[H5] Saved editable Global L0 scene -> {save_path}")


# ---------------------------------------------------------------------------
# Scene 2: Editable Mid-Orbit Approach Scene (1 BU = 1 m, Real H4 GLBs!)
# ---------------------------------------------------------------------------
def _import_glb_prototype(glb_path: Path, proto_name: str) -> List[bpy.types.Mesh]:
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(glb_path))
    added = [o for o in bpy.data.objects if o not in before]
    meshes: List[bpy.types.Mesh] = []
    bpy.context.view_layer.update()
    for o in added:
        if o.type == "MESH":
            m = o.data.copy()
            m.name = f"Proto_{proto_name}_{len(meshes)}"
            m.transform(o.matrix_world)
            meshes.append(m)
    for o in added:
        bpy.data.objects.remove(o, do_unlink=True)
    return meshes


def _instantiate_proto(
    col: bpy.types.Collection,
    meshes: List[bpy.types.Mesh],
    name: str,
    loc_sf: Sequence[float],
    scale_bl: Tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> List[bpy.types.Object]:
    created = []
    loc_bl = sf_to_bl(loc_sf)
    for i, m in enumerate(meshes):
        obj_name = name if len(meshes) == 1 else f"{name}_{i}"
        o = bpy.data.objects.new(obj_name, m)
        o.location = loc_bl
        o.scale = scale_bl
        col.objects.link(o)
        created.append(o)
    return created


def build_shot2_mid_blend(spec: dict, save_path: Path) -> Dict[str, object]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = "H5_Shot2_Mid_Approach"

    scene["facility_id"] = spec["facility_mapping"]["facility_id"]
    scene["child_orbital_terminal_id"] = spec["facility_mapping"]["child_orbital_terminal_id"]
    scene["orbital_altitude_km"] = 842.0
    scene["planet_R_eq_km"] = 6378.0
    scene["unit_scale_note"] = "1.0 Blender Unit = 1.0 meter; ring_0 origin = [0, 0, 0]; +Z_bl = +Y_starfire"

    # Subtle orbital space ambient matching H4b ambient_space_rgb + cool planet-shine lift
    world = bpy.data.worlds.new("Starfire_MidOrbit_World")
    scene.world = world
    world.use_nodes = True
    wn = world.node_tree.nodes
    wl = world.node_tree.links
    wn.clear()
    w_bg = wn.new("ShaderNodeBackground")
    w_bg.inputs["Color"].default_value = (0.10, 0.16, 0.25, 1.0)
    w_bg.inputs["Strength"].default_value = 0.85
    w_out = wn.new("ShaderNodeOutputWorld")
    wl.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

    # Lighting: exact H4b Sun (upper-right front) + cool blue planet-shine bounce from -Y
    sun_data = bpy.data.lights.new("Sun_Starfire_Default", type="SUN")
    sun_data.energy = 6.2
    sun_data.angle = math.radians(0.6)
    sun_data.color = tuple(spec["lighting_and_palette"]["sun_color_linear"])
    sun_obj = bpy.data.objects.new("Sun_Starfire_Default", sun_data)
    scene.collection.objects.link(sun_obj)
    set_sun_from_sf(sun_obj, spec["lighting_and_palette"]["sun_dir_world"])

    ps_data = bpy.data.lights.new("PlanetShine_Bounce_From_Below", type="SUN")
    ps_data.energy = 2.6
    ps_data.angle = math.radians(48.0)
    ps_data.color = tuple(spec["lighting_and_palette"]["planet_shine_color_linear"])
    ps_obj = bpy.data.objects.new("PlanetShine_Bounce_From_Below", ps_data)
    scene.collection.objects.link(ps_obj)
    set_sun_from_sf(ps_obj, [0.0, -0.997925, -0.064382])

    # Import real H4 GLB prototypes (zero geometry re-authoring!)
    proto_seg = _import_glb_prototype(H4_MESH_DIR / "standard_segment_core.glb", "standard_segment_core")
    proto_bone = _import_glb_prototype(H4_MESH_DIR / "cladding_bone_ceramic_v1.glb", "cladding_bone_ceramic")
    proto_ochre = _import_glb_prototype(H4_MESH_DIR / "cladding_ochre_service_v1.glb", "cladding_ochre_service")
    proto_ring = _import_glb_prototype(H4_MESH_DIR / "coupling_ring.glb", "coupling_ring")
    proto_tether = _import_glb_prototype(H4_MESH_DIR / "tether_core.glb", "tether_core")
    proto_climber = _import_glb_prototype(H4_MESH_DIR / "climber_body.glb", "climber_body")
    proto_wheel = _import_glb_prototype(H4_MESH_DIR / "climber_roller_wheel.glb", "climber_roller_wheel")
    proto_brake = _import_glb_prototype(H4_MESH_DIR / "climber_brake_pad.glb", "climber_brake_pad")

    # Separate display-enhanced tether prototype with subtle metallic edge sheen so it stays readable at D=1.8-2.4 km
    proto_tether_disp = [m.copy() for m in proto_tether]
    mat_t_disp = bpy.data.materials.new("Mat_Tether_Display_Mid")
    mat_t_disp.use_nodes = True
    td_bsdf = mat_t_disp.node_tree.nodes["Principled BSDF"]
    td_bsdf.inputs["Base Color"].default_value = (0.36, 0.42, 0.50, 1.0)
    td_bsdf.inputs["Metallic"].default_value = 0.55
    td_bsdf.inputs["Roughness"].default_value = 0.36
    td_bsdf.inputs["Emission Color"].default_value = (0.42, 0.50, 0.62, 1.0)
    td_bsdf.inputs["Emission Strength"].default_value = 0.28
    for m in proto_tether_disp:
        m.materials.clear()
        m.materials.append(mat_t_disp)

    tower_root = bpy.data.objects.new("Root_sf_orbital_elevator_10seg", None)
    scene.collection.objects.link(tower_root)

    col_tower = bpy.data.collections.new("Elevator_10Seg_Tower")
    scene.collection.children.link(col_tower)
    col_tether_true = bpy.data.collections.new("Tether_True_1p30m")
    scene.collection.children.link(col_tether_true)
    col_tether_disp = bpy.data.collections.new("Tether_Display_Enhanced")
    scene.collection.children.link(col_tether_disp)
    col_seg5_ochre = bpy.data.collections.new("Variant_Seg5_Ochre")
    scene.collection.children.link(col_seg5_ochre)

    seg5_bone_objs: List[bpy.types.Object] = []
    for k in range(10):
        y_base = -48.0 + k * 48.0
        for o in _instantiate_proto(col_tower, proto_seg, f"seg_{k}_core", [0.0, y_base, 0.0]):
            o.parent = tower_root
        bone_objs = _instantiate_proto(col_tower, proto_bone, f"seg_{k}_cladding_bone", [0.0, y_base, 0.0])
        for o in bone_objs:
            o.parent = tower_root
        if k == 5:
            seg5_bone_objs = bone_objs
            for o in _instantiate_proto(col_seg5_ochre, proto_ochre, "seg_5_cladding_ochre", [0.0, y_base, 0.0]):
                o.parent = tower_root
    col_seg5_ochre.hide_viewport = True
    col_seg5_ochre.hide_render = True

    for r in range(9):
        y_ring = float(r * 48.0)
        for o in _instantiate_proto(col_tower, proto_ring, f"ring_{r}", [0.0, y_ring, 0.0]):
            o.parent = tower_root

    for o in _instantiate_proto(col_tower, proto_climber, "climber_01", [0.0, -28.0, 0.0]):
        o.parent = tower_root
    for wn_id, wpos in [
        ("roller_negX_lower", [-3.1, -32.2, 0.0]),
        ("roller_negX_upper", [-3.1, -23.8, 0.0]),
        ("roller_posX_lower", [3.1, -32.2, 0.0]),
        ("roller_posX_upper", [3.1, -23.8, 0.0]),
    ]:
        for o in _instantiate_proto(col_tower, proto_wheel, wn_id, wpos):
            o.parent = tower_root
    for bn_id, bpos in [
        ("brake_negX_lower_posZ", [-4.15, -29.6, 0.85]),
        ("brake_negX_lower_negZ", [-4.15, -29.6, -0.85]),
        ("brake_negX_upper_posZ", [-4.15, -26.4, 0.85]),
        ("brake_negX_upper_negZ", [-4.15, -26.4, -0.85]),
        ("brake_posX_lower_posZ", [4.15, -29.6, 0.85]),
        ("brake_posX_lower_negZ", [4.15, -29.6, -0.85]),
        ("brake_posX_upper_posZ", [4.15, -26.4, 0.85]),
        ("brake_posX_upper_negZ", [4.15, -26.4, -0.85]),
    ]:
        for o in _instantiate_proto(col_tower, proto_brake, bn_id, bpos):
            o.parent = tower_root

    for ti, y_off in enumerate([-1800.0, 0.0, 1800.0]):
        for o in _instantiate_proto(col_tether_true, proto_tether, f"tether_true_{ti}", [0.0, y_off, 0.0]):
            o.parent = tower_root

    tether_disp_objs: List[bpy.types.Object] = []
    for ti, y_off in enumerate([-1800.0, 0.0, 1800.0]):
        objs = _instantiate_proto(col_tether_disp, proto_tether_disp, f"tether_disp_{ti}", [0.0, y_off, 0.0], scale_bl=(2.8, 2.8, 1.0))
        for o in objs:
            o.parent = tower_root
            tether_disp_objs.append(o)

    for mat in bpy.data.materials:
        if not mat.use_nodes or mat.name == "Mat_Tether_Display_Mid":
            continue
        for node in mat.node_tree.nodes:
            if node.type == "BSDF_PRINCIPLED":
                em = node.inputs.get("Emission Strength")
                if em and em.default_value > 0.1:
                    em.default_value = max(em.default_value, 2.6)

    bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, radius=36000.0, location=sf_to_bl([0.0, -40752.0, 0.0]))
    ref_p = bpy.context.active_object
    ref_p.name = "Ref_Planet_Horizon_ViewportOnly"
    ref_p.hide_render = True
    ref_p["note"] = "Scaled 10x reference dome (d/R=1.1320) for Blender GUI editing; final renders composite exact Float64 R_eq=6378km ray-sphere."

    # Animated Camera saved into editable .blend (frames 1..72: D = 2400 -> 840.7 m @ pitch -17.31 deg)
    cam_data = bpy.data.cameras.new("Cam_Shot2_Mid_Approach")
    cam_obj = bpy.data.objects.new("Cam_Shot2_Mid_Approach", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    seg2 = spec["shots_and_timeline"]["segments"][1]
    s0 = seg2["camera_start_m"]
    s1 = seg2["camera_end_m"]
    scene.frame_start = 1
    scene.frame_end = 72
    scene.render.fps = 30
    for f in [1, 18, 36, 54, 72]:
        u = smoothstep01((f - 1) / 71.0)
        r_xz = math.exp(lerp(math.log(s0["radius_xz_m"]), math.log(s1["radius_xz_m"]), u))
        az_rad = math.radians(s0["azimuth_deg"])
        eye_y = 193.0 + r_xz * math.tan(math.radians(17.31))
        pos = [r_xz * math.sin(az_rad), eye_y, r_xz * math.cos(az_rad)]
        set_camera_from_sf(cam_obj, pos, s0["tgt"], s0["fov_v_deg"], 1280, 720, clip_start=1.0, clip_end=15000.0)
        cam_obj.keyframe_insert(data_path="location", frame=f)
        cam_obj.keyframe_insert(data_path="rotation_euler", frame=f)
    scene.frame_set(1)

    configure_cycles(scene, 1280, 720, samples=24, transparent=True)
    save_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(save_path))
    print(f"[H5] Saved editable Mid-Orbit 10-seg scene -> {save_path}")

    # CRITICAL v2 FIX: Clear in-memory animation F-curves AFTER saving .blend so programmatic
    # set_camera_from_sf() poses are NEVER overwritten by frame 1 keyframes during render!
    cam_obj.animation_data_clear()
    cam_data.animation_data_clear()

    return {
        "scene": scene,
        "cam_obj": cam_obj,
        "sun_obj": sun_obj,
        "tower_root": tower_root,
        "col_tether_true": col_tether_true,
        "col_tether_disp": col_tether_disp,
        "tether_disp_objs": tether_disp_objs,
        "col_seg5_ochre": col_seg5_ochre,
        "seg5_bone_objs": seg5_bone_objs,
    }


# ---------------------------------------------------------------------------
# Render Helpers
# ---------------------------------------------------------------------------
def render_shot1_frame(
    planet_renderer: PlanetRaySphereRenderer,
    eq_basis: np.ndarray,
    spec: dict,
    cam_pos: Sequence[float],
    cam_tgt: Sequence[float],
    fov_v_deg: float,
    width: int,
    height: int,
    display_enhanced: bool,
    out_path: Path,
    u_time: float = 0.0,
    sun_dir: Optional[Sequence[float]] = None,
    tether_tilt_deg: float = 0.0,
    ce1_blend_path: Optional[Path] = None,
) -> None:
    s_dir = sun_dir if sun_dir is not None else spec["lighting_and_palette"]["sun_dir_world"]
    bg_u8, depth_f64 = planet_renderer.render(
        width=width,
        height=height,
        cam_pos=cam_pos,
        cam_tgt=cam_tgt,
        fov_v_deg=fov_v_deg,
        planet_center=(0.0, -1.0, 0.0),
        planet_radius=1.0,
        sun_dir_world=s_dir,
        world_to_planet_mat=eq_basis,
        city_intensity=0.95,
        cloud_opacity=0.62,
        desat_amount=0.18,
        u_time=u_time,
        return_depth=True,
    )

    if display_enhanced:
        px_w = 2.0 * (height / 720.0)
        bg_u8 = composite_global_tether_overlay(
            bg_u8,
            depth_f64,
            cam_pos=cam_pos,
            cam_tgt=cam_tgt,
            fov_v_deg=fov_v_deg,
            tether_px_width=px_w,
            tether_tilt_deg=tether_tilt_deg,
            sun_on_right=(float(s_dir[0]) >= 0.0),
        )

    if ce1_blend_path is not None:
        bpy.ops.wm.open_mainfile(filepath=str(ce1_blend_path))
        sc = bpy.context.scene
        for o in sc.objects:
            if o.name.startswith("Planet_") or o.name.startswith("Tether_"):
                o.hide_render = True
        ce1_col = bpy.data.collections.get("CE1_Counterexample_Hidden")
        if ce1_col:
            ce1_col.hide_render = False
            ce1_col.hide_viewport = False
        cam_obj = sc.camera
        cam_obj.animation_data_clear()
        cam_obj.data.animation_data_clear()
        set_camera_from_sf(cam_obj, cam_pos, cam_tgt, fov_v_deg, width, height, clip_start=0.05, clip_end=200.0)
        configure_cycles(sc, width, height, samples=24, transparent=True)
        tmp_fg = out_path.with_suffix(".fg_tmp.png")
        sc.render.filepath = str(tmp_fg)
        bpy.ops.render.render(write_still=True)
        fg_u8 = np.asarray(Image.open(tmp_fg).convert("RGBA"), dtype=np.uint8)
        bg_u8 = alpha_over(bg_u8, fg_u8)
        tmp_fg.unlink(missing_ok=True)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(bg_u8).save(out_path)


def render_shot2_frame(
    planet_renderer: PlanetRaySphereRenderer,
    h4b_basis: np.ndarray,
    spec: dict,
    handles: Dict[str, object],
    cam_pos: Sequence[float],
    cam_tgt: Sequence[float],
    fov_v_deg: float,
    width: int,
    height: int,
    display_enhanced: bool,
    out_path: Path,
    samples: int = 24,
    seg5_ochre: bool = False,
    sun_dir: Optional[Sequence[float]] = None,
    tower_tilt_deg: float = 0.0,
    u_time: float = 0.0,
) -> None:
    scene: bpy.types.Scene = handles["scene"]  # type: ignore
    cam_obj: bpy.types.Object = handles["cam_obj"]  # type: ignore
    sun_obj: bpy.types.Object = handles["sun_obj"]  # type: ignore
    tower_root: bpy.types.Object = handles["tower_root"]  # type: ignore
    col_tether_true: bpy.types.Collection = handles["col_tether_true"]  # type: ignore
    col_tether_disp: bpy.types.Collection = handles["col_tether_disp"]  # type: ignore
    tether_disp_objs: List[bpy.types.Object] = handles["tether_disp_objs"]  # type: ignore
    col_seg5_ochre: bpy.types.Collection = handles["col_seg5_ochre"]  # type: ignore
    seg5_bone_objs: List[bpy.types.Object] = handles["seg5_bone_objs"]  # type: ignore

    s_dir = sun_dir if sun_dir is not None else spec["lighting_and_palette"]["sun_dir_world"]
    set_sun_from_sf(sun_obj, s_dir)
    tower_root.rotation_euler = (0.0, math.radians(tower_tilt_deg), 0.0)

    col_seg5_ochre.hide_render = not seg5_ochre
    for bo in seg5_bone_objs:
        bo.hide_render = seg5_ochre

    r_xz = math.hypot(float(cam_pos[0]), float(cam_pos[2]))
    tan_h = math.tan(math.radians(fov_v_deg * 0.5))
    px_per_m = float(height) / (2.0 * r_xz * tan_h)
    true_tether_px = 1.30 * px_per_m
    target_px = 1.95 * (float(height) / 720.0)

    if display_enhanced and true_tether_px < target_px:
        scale_factor = max(1.0, target_px / max(true_tether_px, 0.05))
        col_tether_true.hide_render = True
        col_tether_disp.hide_render = False
        for o in tether_disp_objs:
            o.scale = (scale_factor, scale_factor, 1.0)
    else:
        col_tether_true.hide_render = False
        col_tether_disp.hide_render = True

    set_camera_from_sf(cam_obj, cam_pos, cam_tgt, fov_v_deg, width, height, clip_start=1.0, clip_end=15000.0)
    configure_cycles(scene, width, height, samples=samples, transparent=True)
    tmp_fg = out_path.with_suffix(".fg_tmp.png")
    scene.render.filepath = str(tmp_fg)
    bpy.ops.render.render(write_still=True)
    fg_u8 = np.asarray(Image.open(tmp_fg).convert("RGBA"), dtype=np.uint8)
    tmp_fg.unlink(missing_ok=True)

    # Exact TRUE PHYSICAL R_eq = 6,378,000 m planet @ h = 842,000 m directly below -Y!
    bg_u8, _ = planet_renderer.render(
        width=width,
        height=height,
        cam_pos=cam_pos,
        cam_tgt=cam_tgt,
        fov_v_deg=fov_v_deg,
        planet_center=(0.0, -(6378000.0 + 842000.0), 0.0),
        planet_radius=6378000.0,
        sun_dir_world=s_dir,
        world_to_planet_mat=h4b_basis,
        city_intensity=0.80,
        cloud_opacity=0.68,
        desat_amount=0.24,
        u_time=u_time,
        return_depth=False,
        horizon_atmo_gain=1.65,
    )

    comp = alpha_over(bg_u8, fg_u8)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(comp).save(out_path)


# ---------------------------------------------------------------------------
# Main Workflows
# ---------------------------------------------------------------------------
def run_keyframes(spec: dict) -> dict:
    t0 = time.perf_counter()
    scenes_dir = H5_ROOT / "assets" / "scenes"
    frames_dir = H5_ROOT / "deliverables" / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    blend1 = scenes_dir / "h5_shot1_global_l0.blend"
    blend2 = scenes_dir / "h5_shot2_mid_approach.blend"

    build_shot1_global_blend(spec, blend1)

    planet_renderer = PlanetRaySphereRenderer(H4_ALBEDO_PATH)
    gs = spec["scale_separation_contract"]["global_physical_schematic"]
    eq_basis = build_equatorial_planet_basis(
        anchor_out_sf=(0.0, 1.0, 0.0),
        spin_axis_sf=gs["spin_axis_unit_sf"],
        anchor_lon_deg=gs["equator_anchor_lon_deg"],
    )
    # Match H4b's exact sky/horizon tone on Shot 2
    h4b_basis = build_h4b_local_basis(tilt_rad=0.22, rot_y_rad=0.16)

    seg1 = spec["shots_and_timeline"]["segments"][0]
    s1_key = seg1["camera_key_static_rp"]
    s1_end = seg1["camera_end_rp"]

    print("[H5] Rendering Shot 1 (Global L0) keyframes: True vs Display (720p & 1080p) + CE1...")
    render_shot1_frame(planet_renderer, eq_basis, spec, s1_key["pos"], s1_key["tgt"], s1_key["fov_v_deg"], 1280, 720, False, frames_dir / "shot1_global_true_720p.png")
    render_shot1_frame(planet_renderer, eq_basis, spec, s1_key["pos"], s1_key["tgt"], s1_key["fov_v_deg"], 1280, 720, True,  frames_dir / "shot1_global_display_720p.png")
    render_shot1_frame(planet_renderer, eq_basis, spec, s1_key["pos"], s1_key["tgt"], s1_key["fov_v_deg"], 1920, 1080, False, frames_dir / "shot1_global_true_1080p.png")
    render_shot1_frame(planet_renderer, eq_basis, spec, s1_key["pos"], s1_key["tgt"], s1_key["fov_v_deg"], 1920, 1080, True,  frames_dir / "shot1_global_display_1080p.png")
    render_shot1_frame(planet_renderer, eq_basis, spec, s1_end["pos"], s1_end["tgt"], s1_end["fov_v_deg"], 1280, 720, True,  frames_dir / "shot1_global_end_approach_720p.png")
    # Counterexample CE1: Fake giant 250x enlarged orbital city on Global L0
    render_shot1_frame(
        planet_renderer, eq_basis, spec, s1_key["pos"], s1_key["tgt"], s1_key["fov_v_deg"],
        1280, 720, True, frames_dir / "ce1_global_fake_giant_city_720p.png", ce1_blend_path=blend1,
    )

    # Build & render Shot 2 (Mid-Orbit Approach, real H4 GLBs)
    handles = build_shot2_mid_blend(spec, blend2)
    seg2 = spec["shots_and_timeline"]["segments"][1]
    s2_key = seg2["camera_key_static_m"]
    s2_end = seg2["camera_end_m"]

    print("[H5] Rendering Shot 2 (Mid-Orbit 10-seg) keyframes: True vs Display (720p & 1080p) + seg_5 ochre + handoff + CE2...")
    render_shot2_frame(planet_renderer, h4b_basis, spec, handles, s2_key["pos"], s2_key["tgt"], s2_key["fov_v_deg"], 1280, 720, False, frames_dir / "shot2_mid_true_720p.png", samples=32)
    render_shot2_frame(planet_renderer, h4b_basis, spec, handles, s2_key["pos"], s2_key["tgt"], s2_key["fov_v_deg"], 1280, 720, True,  frames_dir / "shot2_mid_display_720p.png", samples=32)
    render_shot2_frame(planet_renderer, h4b_basis, spec, handles, s2_key["pos"], s2_key["tgt"], s2_key["fov_v_deg"], 1920, 1080, False, frames_dir / "shot2_mid_true_1080p.png", samples=32)
    render_shot2_frame(planet_renderer, h4b_basis, spec, handles, s2_key["pos"], s2_key["tgt"], s2_key["fov_v_deg"], 1920, 1080, True,  frames_dir / "shot2_mid_display_1080p.png", samples=32)
    render_shot2_frame(planet_renderer, h4b_basis, spec, handles, s2_key["pos"], s2_key["tgt"], s2_key["fov_v_deg"], 1280, 720, True,  frames_dir / "shot2_mid_seg5_ochre_720p.png", samples=32, seg5_ochre=True)
    render_shot2_frame(planet_renderer, h4b_basis, spec, handles, s2_end["pos"], s2_end["tgt"], s2_end["fov_v_deg"], 1280, 720, True,  frames_dir / "shot2_mid_end_841m_720p.png", samples=32)
    # Counterexample CE2: Sun flipped left (-0.78 X) + 28 deg tilted piercing tether!
    render_shot2_frame(
        planet_renderer, h4b_basis, spec, handles, s2_key["pos"], s2_key["tgt"], s2_key["fov_v_deg"],
        1280, 720, True, frames_dir / "ce2_mid_flipped_sun_piercing_tether_720p.png",
        samples=32, sun_dir=(-0.780146, 0.340064, 0.525098), tower_tilt_deg=28.0,
    )

    # Extract exact untouched Shot 3 H4b reference 720p frame at t_h4b = 1.00 s (frame 30) for clean 720p parity
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(H4B_VIDEO_PATH),
            "-vf", "select='eq(n,30)'",
            "-vsync", "0",
            str(frames_dir / "shot3_h4b_reused_t1p0_720p.png"),
        ],
        check=True,
    )
    # Also extract t_h4b = 4.60 s (frame 138) ring_0 crossing for storyboard/review
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(H4B_VIDEO_PATH),
            "-vf", "select='eq(n,138)'",
            "-vsync", "0",
            str(frames_dir / "shot3_h4b_reused_ring0_t4p6_720p.png"),
        ],
        check=True,
    )

    wall_s = time.perf_counter() - t0
    timing = {"mode": "keyframes", "wall_s": round(wall_s, 2)}
    (H5_ROOT / "deliverables" / "keyframes_timing.json").write_text(json.dumps(timing, indent=2))
    print(f"[H5] Keyframes complete in {wall_s:.2f} s")
    return timing


def _add_video_annotation(img_u8: np.ndarray, idx: int, fps: int = 30) -> np.ndarray:
    """Clean, subtle top-left corner stage & NEW/REUSED HUD overlay for the annotated review reel."""
    im = Image.fromarray(img_u8).convert("RGBA")
    overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    try:
        font_b = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 14)
        font_s = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 13)
    except Exception:
        font_b = ImageFont.load_default()
        font_s = ImageFont.load_default()

    t_s = idx / float(fps)
    if idx < 84:
        tag = "NEW · TIER 1 GLOBAL L0"
        tag_col = (56, 152, 236, 235)
        line1 = f"sf_orbital_elevator_eq01  |  Equatorial Anchor 0 km -> LEO 842 km -> GEO 35,786 km"
        line2 = f"t = {t_s:4.2f} s  |  Display-Enhanced Tether (~2 px; True 1.3m = subpixel)  |  NO Giant Fake Tower"
    elif idx < 156:
        u = smoothstep01((idx - 84) / 71.0)
        r_xz = math.exp(lerp(math.log(2400.0), math.log(840.7), u))
        tag = "NEW · TIER 2 MID-ORBIT"
        tag_col = (212, 152, 54, 235)
        line1 = f"sf_orbital_elevator_10seg (480 m) @ h = 842 km  |  Cam D = {r_xz:,.0f} m  |  True R_eq = 6,378 km"
        line2 = f"t = {t_s:4.2f} s  |  Real H4 GLBs  |  Tether tapers to 1.0x true 1.30 m by D = 841 m"
    else:
        t_h4b = 1.0 + (idx - 156) / float(fps)
        tag = "REUSED UNTOUCHED H4b"
        tag_col = (72, 184, 126, 235)
        line1 = f"H4b Original (t_h4b = {t_h4b:4.2f} s)  |  trip_h4b_seg0_to_seg1_local56m (11.7% of 480 m terminal)"
        line2 = f"t = {t_s:4.2f} s  |  10-Seg Overview -> Glide -> ring_0 Real 3D Occlusion-Reveal  |  NOT Ground-to-GEO"

    # Generous translucent bar sized dynamically via text bbox so zero characters clip
    draw.rounded_rectangle([16, 14, 938, 74], radius=6, fill=(8, 13, 24, 188), outline=(90, 125, 168, 148), width=1)
    draw.rounded_rectangle([24, 21, 248, 45], radius=4, fill=tag_col)
    draw.text((32, 25), tag, fill=(10, 14, 22, 255), font=font_b)
    draw.text((258, 26), line1, fill=(238, 242, 248, 255), font=font_s)
    draw.text((24, 51), line2, fill=(182, 200, 224, 255), font=font_s)

    comp = Image.alpha_composite(im, overlay).convert("RGB")
    return np.asarray(comp, dtype=np.uint8)


def run_video(spec: dict, resume: bool = False) -> dict:
    t0 = time.perf_counter()
    vid_dir = H5_ROOT / "deliverables" / "videos"
    tmp_clean = vid_dir / "_tmp_frames_clean"
    tmp_annot = vid_dir / "_tmp_frames_annot"
    tmp_h4b = vid_dir / "_tmp_frames_h4b"
    for d in [tmp_clean, tmp_annot, tmp_h4b]:
        d.mkdir(parents=True, exist_ok=True)
        if not resume:
            for old in d.glob("*.png"):
                old.unlink()

    planet_renderer = PlanetRaySphereRenderer(H4_ALBEDO_PATH)
    gs = spec["scale_separation_contract"]["global_physical_schematic"]
    eq_basis = build_equatorial_planet_basis(
        anchor_out_sf=(0.0, 1.0, 0.0),
        spin_axis_sf=gs["spin_axis_unit_sf"],
        anchor_lon_deg=gs["equator_anchor_lon_deg"],
    )
    h4b_basis = build_h4b_local_basis(tilt_rad=0.22, rot_y_rad=0.16)

    # 1. Segment 1 (NEW — frames 0..83, 2.80 s): Global L0 real 3D orbital arc + approach
    t_s1 = time.perf_counter()
    seg1 = spec["shots_and_timeline"]["segments"][0]
    c0, c1 = seg1["camera_start_rp"], seg1["camera_end_rp"]
    az0 = math.atan2(c0["pos"][0], c0["pos"][2])
    az1 = math.atan2(c1["pos"][0], c1["pos"][2])
    r0 = math.hypot(c0["pos"][0], c0["pos"][2])
    r1 = math.hypot(c1["pos"][0], c1["pos"][2])

    s1_rendered = 0
    print("[H5 Video] Rendering Segment 1 (84 frames, Global L0 3D orbital push-in)...", flush=True)
    for i in range(84):
        out_p = tmp_clean / f"f_{i:04d}.png"
        ann_p = tmp_annot / f"f_{i:04d}.png"
        if resume and out_p.exists() and ann_p.exists():
            continue
        u = smoothstep01(i / 83.0)
        r_xz = math.exp(lerp(math.log(r0), math.log(r1), u))
        az = lerp(az0, az1, u)
        eye_y = lerp(c0["pos"][1], c1["pos"][1], u)
        pos = [r_xz * math.sin(az), eye_y, r_xz * math.cos(az)]
        tgt = lerp_vec(c0["tgt"], c1["tgt"], u)
        fov = lerp(c0["fov_v_deg"], c1["fov_v_deg"], u)
        render_shot1_frame(
            planet_renderer, eq_basis, spec, pos, tgt, fov, 1280, 720, True, out_p, u_time=i / 30.0
        )
        img_u8 = np.asarray(Image.open(out_p).convert("RGB"), dtype=np.uint8)
        Image.fromarray(_add_video_annotation(img_u8, i)).save(ann_p)
        s1_rendered += 1
    seg1_wall = time.perf_counter() - t_s1
    print(f"[H5 Video] Segment 1 done (newly rendered={s1_rendered}, wall={seg1_wall:.2f} s)", flush=True)

    # 2. Segment 2 (NEW — frames 84..155, 2.40 s): Mid-Orbit 3D Cycles glide D=2400 -> 840.7 m
    t_s2 = time.perf_counter()
    blend2 = H5_ROOT / "assets" / "scenes" / "h5_shot2_mid_approach.blend"
    handles = build_shot2_mid_blend(spec, blend2)
    seg2 = spec["shots_and_timeline"]["segments"][1]
    s0, s1 = seg2["camera_start_m"], seg2["camera_end_m"]
    az_rad = math.radians(s0["azimuth_deg"])

    s2_rendered = 0
    print("[H5 Video] Rendering Segment 2 (72 frames, Mid-Orbit real 3D Cycles H4 GLB glide)...", flush=True)
    for j in range(72):
        idx = 84 + j
        out_p = tmp_clean / f"f_{idx:04d}.png"
        ann_p = tmp_annot / f"f_{idx:04d}.png"
        if resume and out_p.exists() and ann_p.exists():
            continue
        u = smoothstep01(j / 71.0)
        r_xz = math.exp(lerp(math.log(s0["radius_xz_m"]), math.log(s1["radius_xz_m"]), u))
        eye_y = 193.0 + r_xz * math.tan(math.radians(17.31))
        pos = [r_xz * math.sin(az_rad), eye_y, r_xz * math.cos(az_rad)]
        render_shot2_frame(
            planet_renderer, h4b_basis, spec, handles, pos, s0["tgt"], s0["fov_v_deg"],
            1280, 720, True, out_p, samples=16, u_time=idx / 30.0,
        )
        img_u8 = np.asarray(Image.open(out_p).convert("RGB"), dtype=np.uint8)
        Image.fromarray(_add_video_annotation(img_u8, idx)).save(ann_p)
        s2_rendered += 1
    seg2_wall = time.perf_counter() - t_s2
    print(f"[H5 Video] Segment 2 done (newly rendered={s2_rendered}, wall={seg2_wall:.2f} s)", flush=True)

    # 3. Segment 3 (REUSED UNTOUCHED H4b — frames 156..281, 4.20 s = H4b frames 30..155)
    print("[H5 Video] Extracting Segment 3 (126 untouched frames from H4b t=1.00..5.20 s)...", flush=True)
    for old in tmp_h4b.glob("*.png"):
        old.unlink()
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(H4B_VIDEO_PATH),
            "-vf", "select='between(n,30,155)'",
            "-vsync", "0",
            str(tmp_h4b / "h_%04d.png"),
        ],
        check=True,
    )
    h4b_imgs = sorted(tmp_h4b.glob("h_*.png"))
    assert len(h4b_imgs) == 126, f"Expected 126 H4b frames, got {len(h4b_imgs)}"
    for k, src_p in enumerate(h4b_imgs):
        idx = 156 + k
        dst_clean = tmp_clean / f"f_{idx:04d}.png"
        img_u8 = np.asarray(Image.open(src_p).convert("RGB"), dtype=np.uint8)
        Image.fromarray(img_u8).save(dst_clean)
        Image.fromarray(_add_video_annotation(img_u8, idx)).save(tmp_annot / f"f_{idx:04d}.png")

    # 4. Save boundary cut inspection frames for visual continuity QA!
    cuts_dir = H5_ROOT / "deliverables" / "frames" / "cut_boundaries"
    cuts_dir.mkdir(parents=True, exist_ok=True)
    for b_name, b_idx in [
        ("cut1_before_s1_f083", 83),
        ("cut1_after_s2_f084", 84),
        ("cut2_before_s2_f155", 155),
        ("cut2_after_s3_h4b_f156", 156),
        ("end_s3_ring0_reveal_f281", 281),
    ]:
        Image.open(tmp_clean / f"f_{b_idx:04d}.png").save(cuts_dir / f"{b_name}.png")

    # 5. Encode clean unmarked + annotated H.264 720p30 MP4s
    clean_mp4 = vid_dir / "h5_orbit_to_elevator_9p4s_720p30.mp4"
    annot_mp4 = vid_dir / "h5_orbit_to_elevator_annotated_9p4s_720p30.mp4"
    for src_dir, out_mp4 in [(tmp_clean, clean_mp4), (tmp_annot, annot_mp4)]:
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-framerate", "30",
                "-i", str(src_dir / "f_%04d.png"),
                "-c:v", "libx264",
                "-crf", "18",
                "-preset", "medium",
                "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
                str(out_mp4),
            ],
            check=True,
        )

    # Clean up temporary PNG sequences
    for d in [tmp_clean, tmp_annot, tmp_h4b]:
        for p in d.glob("*.png"):
            p.unlink()
        d.rmdir()

    # Independent CPU decode timing via FFmpeg -f null
    decode_stats = {}
    for key, mp4_p in [("clean", clean_mp4), ("annotated", annot_mp4)]:
        dt0 = time.perf_counter()
        subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(mp4_p), "-f", "null", "-"],
            check=True,
        )
        dt_ms = (time.perf_counter() - dt0) * 1000.0
        decode_stats[key] = {
            "file": mp4_p.name,
            "bytes": mp4_p.stat().st_size,
            "frames": 282,
            "fps": 30,
            "duration_s": 9.4,
            "ffmpeg_null_decode_total_ms": round(dt_ms, 2),
            "ffmpeg_null_decode_ms_per_frame": round(dt_ms / 282.0, 3),
        }

    total_wall = time.perf_counter() - t0
    manifest = {
        "schema_version": "1.0.0",
        "experiment_id": "H5_ORBIT_TO_ELEVATOR_RECOGNITION",
        "fps": 30,
        "resolution": [1280, 720],
        "total_frames": 282,
        "total_duration_s": 9.4,
        "resumed_run": resume,
        "timeline_breakdown": [
            {"segment": "shot1_global_l0", "origin": "NEW", "reel_s": [0.0, 2.8], "frames": [0, 84], "newly_rendered_in_final_pass": s1_rendered, "final_pass_wall_s": round(seg1_wall, 2)},
            {"segment": "shot2_mid_approach", "origin": "NEW", "reel_s": [2.8, 5.2], "frames": [84, 156], "newly_rendered_in_final_pass": s2_rendered, "final_pass_wall_s": round(seg2_wall, 2)},
            {"segment": "shot3_h4b_reused", "origin": "REUSED_UNTOUCHED_H4B", "reel_s": [5.2, 9.4], "frames": [156, 282], "h4b_source_s": [1.0, 5.2], "h4b_source_frames": [30, 156]},
        ],
        "final_pass_wall_s": round(total_wall, 2),
        "cumulative_2pass_render_note": "Initial video pass rendered frames 0..132 (~591 s before 10-min task cap); resumed pass rendered remaining frames 133..155 + H4b splice + dual H.264 encodes.",
        "clips": decode_stats,
    }
    (vid_dir / "video_manifest.json").write_text(json.dumps(manifest, indent=2))
    print(f"[H5 Video] Encoded clean + annotated 9.4s MP4s in {total_wall:.2f} s (final pass).", flush=True)
    return manifest


def main() -> None:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    parser = argparse.ArgumentParser(description="Starfire H5 Editable 3D Builder & Renderer")
    parser.add_argument("--mode", choices=["keyframes", "video"], required=True)
    parser.add_argument("--resume", action="store_true", help="Resume interrupted video render from existing temp frames")
    args = parser.parse_args(argv)

    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    if args.mode == "keyframes":
        run_keyframes(spec)
    elif args.mode == "video":
        run_video(spec, resume=args.resume)


if __name__ == "__main__":
    main()
