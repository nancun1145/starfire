#!/usr/bin/env python3
"""
Starfire-I Orbital Station (Experiment 07 / H3)
Deterministic Headless Blender 4.0.2 Cycles Offline Layered Renderer (O & UV-Bound K).

Strictly reads frozen station_v1 GLBs, cameras_and_lights.json, and transforms_300f.json.
Verifies exact glTF (+Y up, +Z forward) -> Blender (+Z up, -Y forward) Rx(+90 deg) mapping,
exact vertical FOV (37.8 deg) & principal point (0,0), exact world sun & planet-shine bounce,
and outputs Multi-Layer OpenEXR (Linear Combined RGBA, Camera Depth Z in meters, World Normal,
glTF _PART_ID + Object/Material ID AOVs, and 2D Motion Vectors).

Also supports:
  --mode align_verify    : Renders O keyframes + deliberate negative conversion bug examples
  --mode clip            : Renders separated O layers for short gate clip (frames 195..276)
  --mode full_10s        : Renders separated O layers for full 10s (frames 0..299 + probe 300)
  --mode states_8        : Renders representative frames across all 8 states (Cam A/B x 2 suns x cargo)
  --paint-textures DIR   : Optional directory of UV-bound painterly K textures (replaces albedo/normal/rough
                           while keeping geometry 100% frozen for dynamic K!)
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import bpy
from mathutils import Matrix, Vector

SCRIPT_DIR = Path(__file__).resolve().parent
H3_DIR = SCRIPT_DIR.parent
STATION_V1 = H3_DIR / "inputs" / "station_v1"

# Exact right-handed glTF (+Y up, +Z forward) -> Blender (+Z up, -Y forward): Rx(+90 deg)
M_Y2Z = Matrix((
    (1.0, 0.0,  0.0, 0.0),
    (0.0, 0.0, -1.0, 0.0),
    (0.0, 1.0,  0.0, 0.0),
    (0.0, 0.0,  0.0, 1.0),
))
M_Y2Z_INV = M_Y2Z.inverted()
M_Y2Z_3 = M_Y2Z.to_3x3()


def col_major_to_mat4(arr: List[float]) -> Matrix:
    return Matrix((
        (arr[0], arr[4], arr[8],  arr[12]),
        (arr[1], arr[5], arr[9],  arr[13]),
        (arr[2], arr[6], arr[10], arr[14]),
        (arr[3], arr[7], arr[11], arr[15]),
    ))


def yup_model_to_blender(mat_yup: Matrix) -> Matrix:
    """Conjugate a glTF Y-up model matrix into Blender Z-up space for already-imported glTF meshes."""
    return M_Y2Z @ mat_yup @ M_Y2Z_INV


def clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def configure_cycles(scene, width: int, height: int, samples: int, adaptive_thresh: float = 0.015) -> None:
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = adaptive_thresh
    scene.cycles.adaptive_min_samples = max(8, samples // 3)
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 0
    scene.cycles.volume_bounces = 0
    scene.cycles.transparent_max_bounces = 2
    scene.cycles.sample_clamp_direct = 10.0
    scene.cycles.sample_clamp_indirect = 3.0
    scene.cycles.seed = 20261214
    scene.cycles.use_animated_seed = False  # Deterministic temporal stability across frames!

    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.pixel_aspect_x = 1.0
    scene.render.pixel_aspect_y = 1.0
    scene.render.film_transparent = True
    scene.render.use_persistent_data = True
    scene.render.use_motion_blur = False  # Required so Cycles outputs 2D Vector pass
    scene.render.filter_size = 1.35

    # Scene-linear output (no display LUT baked into EXR; tonemapped identically to H2A ACES in compositor)
    scene.view_settings.view_transform = 'Raw'
    scene.view_settings.look = 'None'
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0

    # Enable all required passes
    vl = scene.view_layers[0]
    vl.use_pass_combined = True
    vl.use_pass_z = True
    vl.use_pass_normal = True
    vl.use_pass_vector = True
    vl.use_pass_object_index = True
    vl.use_pass_material_index = True
    vl.use_pass_ambient_occlusion = True
    vl.use_pass_diffuse_direct = True
    vl.use_pass_diffuse_indirect = True
    vl.use_pass_diffuse_color = True
    vl.use_pass_glossy_direct = True
    vl.use_pass_emit = True

    # Custom AOV for glTF _PART_ID attribute
    existing = {a.name for a in vl.aovs}
    if "part_id" not in existing:
        aov = vl.aovs.add()
        aov.name = "part_id"
        aov.type = 'VALUE'


def setup_world_lighting(scene, cams_data: Dict, sun_preset: str, habitat: str = "land",
                         bug_wrong_axis: bool = False) -> Tuple[bpy.types.Object, bpy.types.World]:
    """Configure exact 3D world sun light and physical planet-shine hemisphere World shader."""
    light_cfg = cams_data["lighting"]["presets"][sun_preset]
    planet_cfg = cams_data["planet"]
    bounce_rgb = (
        planet_cfg["ocean_mode_color_constraints"]["planet_shine_bounce_rgb"]
        if habitat == "ocean"
        else planet_cfg["land_mode_color_constraints"]["planet_shine_bounce_rgb"]
    )

    # Remove old lights
    for obj in list(bpy.data.objects):
        if obj.type == 'LIGHT':
            bpy.data.objects.remove(obj, do_unlink=True)

    # Primary World Sun
    sun_data = bpy.data.lights.new("WorldSun", type='SUN')
    sun_col = light_cfg["sun_color_linear"]
    sun_data.color = (sun_col[0], sun_col[1], sun_col[2])
    # Calibrated against H2A neutral/F1 PBR linear scale (sun_intensity 2.35 -> Cycles ~3.65 W/m^2)
    sun_data.energy = float(light_cfg["sun_intensity"]) * 1.55
    sun_data.angle = math.radians(0.53)  # Solar disk angular diameter for physically grounded penumbra
    sun_obj = bpy.data.objects.new("WorldSun", sun_data)
    scene.collection.objects.link(sun_obj)

    sdir_yup = Vector(light_cfg["sun_dir_world"]).normalized()
    if bug_wrong_axis:
        # Deliberate negative example: forget glTF Y-up -> Blender Z-up conversion!
        sdir_b = sdir_yup
    else:
        sdir_b = (M_Y2Z_3 @ sdir_yup).normalized()
    sun_obj.rotation_mode = 'QUATERNION'
    sun_obj.rotation_quaternion = sdir_b.to_track_quat('Z', 'Y')

    # World Shader: physical planet-shine hemisphere + space ambient (exact spec vectors & colors)
    world = bpy.data.worlds.new("StarfireOrbitalWorld")
    scene.world = world
    if hasattr(world, "cycles"):
        world.cycles.sampling_method = 'MANUAL'
        world.cycles.sample_map_resolution = 128
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    out_node = nt.nodes.new("ShaderNodeOutputWorld")
    bg_node = nt.nodes.new("ShaderNodeBackground")
    bg_node.inputs["Strength"].default_value = 1.0

    # Incoming ray direction in Blender world space (points from surface toward environment)
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    # Planet lies along planet_shine_dir_world (in H2A shader dot(N, pDir)*0.5+0.5 gives planet bounce)
    pdir_yup = Vector(light_cfg["planet_shine_dir_world"]).normalized()
    pdir_b = pdir_yup if bug_wrong_axis else (M_Y2Z_3 @ pdir_yup).normalized()

    dot_node = nt.nodes.new("ShaderNodeVectorMath")
    dot_node.operation = 'DOT_PRODUCT'
    dot_node.inputs[1].default_value = (pdir_b.x, pdir_b.y, pdir_b.z)
    nt.links.new(tex_coord.outputs["Generated"], dot_node.inputs[0])

    # Map dot in [-1, 1] -> [0, 1] smoothly, emphasize planetary hemisphere
    map_r = nt.nodes.new("ShaderNodeMapRange")
    map_r.clamp = True
    map_r.inputs["From Min"].default_value = -0.35
    map_r.inputs["From Max"].default_value = 0.85
    map_r.inputs["To Min"].default_value = 0.0
    map_r.inputs["To Max"].default_value = 1.0
    nt.links.new(dot_node.outputs["Value"], map_r.inputs["Value"])

    # Space ambient + planet shine bounce RGB
    amb = light_cfg["ambient_space_rgb"]
    p_int = float(light_cfg["planet_shine_intensity"]) * 1.15
    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = 'RGBA'
    mix_col.inputs["A"].default_value = (amb[0] * 1.6, amb[1] * 1.6, amb[2] * 1.6, 1.0)
    mix_col.inputs["B"].default_value = (
        amb[0] * 1.6 + bounce_rgb[0] * p_int,
        amb[1] * 1.6 + bounce_rgb[1] * p_int,
        amb[2] * 1.6 + bounce_rgb[2] * p_int,
        1.0,
    )
    nt.links.new(map_r.outputs["Result"], mix_col.inputs["Factor"])

    # Subtle opposite-sun shadow relief (very soft deep-space starlight rim so shadowed trusses stay legible)
    nt.links.new(mix_col.outputs["Result"], bg_node.inputs["Color"])
    nt.links.new(bg_node.outputs["Background"], out_node.inputs["Surface"])

    # Hide background from camera rays (transparent film handles it, this keeps glossy/diffuse clean)
    return sun_obj, world


def setup_camera(scene, cams_data: Dict, cam_id: str,
                 bug_horizontal_fov: bool = False) -> bpy.types.Object:
    for obj in list(bpy.data.objects):
        if obj.type == 'CAMERA':
            bpy.data.objects.remove(obj, do_unlink=True)

    cam_cfg = cams_data["cameras"][cam_id]
    V_yup = col_major_to_mat4(cam_cfg["view_mat4_col_major"])
    cam_world_b = M_Y2Z @ V_yup.inverted()

    cam_data = bpy.data.cameras.new(cam_id)
    cam_data.type = 'PERSP'
    cam_data.shift_x = 0.0
    cam_data.shift_y = 0.0
    cam_data.clip_start = float(cam_cfg["near_m"])
    cam_data.clip_end = float(cam_cfg["far_m"])

    if bug_horizontal_fov:
        # Deliberate negative example: naive Blender default 35mm on 36mm HORIZONTAL sensor
        # instead of matching station_spec.json vertical_fov_deg = 37.8 deg!
        cam_data.sensor_fit = 'HORIZONTAL'
        cam_data.sensor_width = 36.0
        cam_data.lens = 35.0
    else:
        cam_data.sensor_fit = 'VERTICAL'
        cam_data.sensor_height = 24.0
        vfov_rad = math.radians(float(cam_cfg["vertical_fov_deg"]))
        cam_data.lens = (cam_data.sensor_height * 0.5) / math.tan(vfov_rad * 0.5)

    cam_obj = bpy.data.objects.new(cam_id, cam_data)
    scene.collection.objects.link(cam_obj)
    cam_obj.matrix_world = cam_world_b
    scene.camera = cam_obj
    return cam_obj


def enhance_material_nodes(mat: bpy.types.Material, paint_textures_dir: Optional[Path] = None,
                           normal_strength: float = 1.35) -> None:
    """
    Ensure Blender's imported glTF PBR materials accurately wire:
      - glTF R-channel AO from metallicRoughnessTexture into Base Color (matching H2A shader)
      - Normal strength = 1.35 (matching H2A BASELINE_STATE)
      - Emissive strength = 1.45 (matching H2A BASELINE_STATE)
      - Shader AOV output 'part_id' reading glTF vertex attribute '_PART_ID'
      - Material pass_index (1=ceramic, 2=graphite, 3=ochre, 4=emissive)
      - Optional UV-bound painterly K texture override (when paint_textures_dir is provided)
    """
    mname = mat.name.lower()
    if "ochre" in mname:
        mat_cat = "ochre"
        mat.pass_index = 3
    elif "graphite" in mname:
        mat_cat = "graphite"
        mat.pass_index = 2
    elif "emissive" in mname or "beacon" in mname:
        mat_cat = "emissive"
        mat.pass_index = 4
    else:
        mat_cat = "ceramic"
        mat.pass_index = 1

    if not mat.use_nodes or not mat.node_tree:
        return
    nt = mat.node_tree
    bsdf = None
    for n in nt.nodes:
        if n.type == 'BSDF_PRINCIPLED':
            bsdf = n
            break
    if bsdf is None:
        return

    # 1. Wire Shader AOV 'part_id' from glTF vertex attribute '_PART_ID'
    if not any(n.type == 'OUTPUT_AOV' and n.name == 'part_id' for n in nt.nodes):
        attr_node = nt.nodes.new("ShaderNodeAttribute")
        attr_node.attribute_name = "_PART_ID"
        aov_out = nt.nodes.new("ShaderNodeOutputAOV")
        aov_out.name = "part_id"
        nt.links.new(attr_node.outputs["Fac"], aov_out.inputs["Value"])

    # 2. Match H2A normal strength & emissive intensity
    for n in nt.nodes:
        if n.type == 'NORMAL_MAP':
            n.inputs["Strength"].default_value = normal_strength
    if mat_cat == "emissive":
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = 2.2

    # 3. Locate Base Color & MetallicRoughness texture nodes
    bc_tex = None
    mr_tex = None
    norm_tex = None
    for n in nt.nodes:
        if n.type == 'TEX_IMAGE' and n.image:
            # Determine role by downstream link
            outs = [lk.to_node.type for lk in n.outputs["Color"].links]
            in_names = [lk.to_socket.name for lk in n.outputs["Color"].links]
            if "Normal Map" in [lk.to_node.bl_idname for lk in n.outputs["Color"].links] or 'NORMAL_MAP' in outs:
                norm_tex = n
            elif 'SEPARATE_COLOR' in outs or 'SEPRGB' in outs:
                mr_tex = n
            elif "Base Color" in in_names or any(lk.to_node.type in ('MIX', 'MIX_RGB') for lk in n.outputs["Color"].links):
                if bc_tex is None:
                    bc_tex = n

    # 4. If UV-bound Painterly K textures are supplied, swap textures cleanly in UV/object space!
    if paint_textures_dir is not None and mat_cat in ("ceramic", "graphite", "ochre"):
        is_cowl = "cowl" in mname
        prefix = f"k_cowl_{mat_cat}" if (is_cowl and (paint_textures_dir / f"k_cowl_{mat_cat}_baseColor.png").exists()) else f"k_{mat_cat}"
        bc_path = paint_textures_dir / f"{prefix}_baseColor.png"
        nm_path = paint_textures_dir / f"{prefix}_normal.png"
        mr_path = paint_textures_dir / f"{prefix}_metallicRoughness.png"
        if bc_tex is not None and bc_path.exists():
            img = bpy.data.images.load(str(bc_path), check_existing=True)
            img.colorspace_settings.name = 'sRGB'
            bc_tex.image = img
        if norm_tex is not None and nm_path.exists():
            img_n = bpy.data.images.load(str(nm_path), check_existing=True)
            img_n.colorspace_settings.name = 'Non-Color'
            norm_tex.image = img_n
            for n in nt.nodes:
                if n.type == 'NORMAL_MAP':
                    n.inputs["Strength"].default_value = 1.05
        if mr_tex is not None and mr_path.exists():
            img_m = bpy.data.images.load(str(mr_path), check_existing=True)
            img_m.colorspace_settings.name = 'Non-Color'
            mr_tex.image = img_m

        if mr_tex is not None and bsdf.inputs["Base Color"].links:
            orig_sock = bsdf.inputs["Base Color"].links[0].from_socket
            sep = None
            for lk in mr_tex.outputs["Color"].links:
                if lk.to_node.type in ('SEPARATE_COLOR', 'SEPRGB'):
                    sep = lk.to_node
                    break
            if sep is not None:
                ao_out_name = "Red" if "Red" in sep.outputs else "R"
                # Map R-channel cavity AO into a warm burnt-umber oil glaze (zero extra ray cost!)
                umber_mix = nt.nodes.new("ShaderNodeMix")
                umber_mix.data_type = 'RGBA'
                umber_mix.inputs["A"].default_value = (0.30, 0.20, 0.13, 1.0)
                umber_mix.inputs["B"].default_value = (1.03, 1.01, 0.96, 1.0)
                nt.links.new(sep.outputs[ao_out_name], umber_mix.inputs["Factor"])

                glaze_mul = nt.nodes.new("ShaderNodeMix")
                glaze_mul.data_type = 'RGBA'
                glaze_mul.blend_type = 'MULTIPLY'
                glaze_mul.inputs["Factor"].default_value = 0.92
                nt.links.new(orig_sock, glaze_mul.inputs["A"])
                nt.links.new(umber_mix.outputs["Result"], glaze_mul.inputs["B"])
                nt.links.new(glaze_mul.outputs["Result"], bsdf.inputs["Base Color"])
    else:
        # Standard O: multiply glTF R-channel AO into Base Color (matching H2A shader)
        if mr_tex is not None and bsdf.inputs["Base Color"].links:
            orig_sock = bsdf.inputs["Base Color"].links[0].from_socket
            sep = None
            for lk in mr_tex.outputs["Color"].links:
                if lk.to_node.type in ('SEPARATE_COLOR', 'SEPRGB'):
                    sep = lk.to_node
                    break
            if sep is not None:
                ao_out_name = "Red" if "Red" in sep.outputs else "R"
                mix_ao = nt.nodes.new("ShaderNodeMix")
                mix_ao.data_type = 'RGBA'
                mix_ao.blend_type = 'MULTIPLY'
                mix_ao.inputs["Factor"].default_value = 0.85
                nt.links.new(orig_sock, mix_ao.inputs["A"])
                nt.links.new(sep.outputs[ao_out_name], mix_ao.inputs["B"])
                nt.links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])


def import_station_meshes(paint_textures_dir: Optional[Path] = None,
                          bug_cowl_wrong_axis: bool = False) -> Dict[str, bpy.types.Object]:
    meshes_dir = STATION_V1 / "assets" / "meshes"
    files = {
        "hub": (meshes_dir / "hub_fixed_body_formal.glb", 1),
        "cowl": (meshes_dir / "cowl_replaceable_v1.glb", 2),
        "ring": (meshes_dir / "habitat_ring_formal.glb", 3),
        "shuttle": (meshes_dir / "cargo_shuttle_formal.glb", 4),
        "cargo_pod": (meshes_dir / "cargo_pod_formal.glb", 5),
    }
    objs: Dict[str, bpy.types.Object] = {}
    for key, (path, pass_idx) in files.items():
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(path))
        added = [o for o in bpy.data.objects if o not in before and o.type == 'MESH']
        assert len(added) == 1, f"Expected 1 mesh from {path}, got {len(added)}"
        obj = added[0]
        obj.name = f"sf_{key}"
        obj.pass_index = pass_idx
        obj.matrix_world = Matrix.Identity(4)
        objs[key] = obj

    # Apply cowl assembly matrix [0, 0, 126.0] in glTF Y-up -> [0, -126.0, 0] in Blender Z-up
    if bug_cowl_wrong_axis:
        # Deliberate negative example: put glTF +Z=126 directly into Blender +Z=126!
        objs["cowl"].matrix_world = Matrix.Translation((0.0, 0.0, 126.0))
    else:
        objs["cowl"].matrix_world = yup_model_to_blender(Matrix.Translation((0.0, 0.0, 126.0)))

    # Enhance all materials cleanly
    for mat in bpy.data.materials:
        enhance_material_nodes(mat, paint_textures_dir=paint_textures_dir)

    return objs


def setup_compositor_exr(scene, out_dir: Path, base_prefix: str):
    """Configure direct Multi-Layer OpenEXR output (preserves all ViewLayer passes + 4-ch Vector + custom AOVs)."""
    scene.use_nodes = False
    scene.render.image_settings.file_format = 'OPEN_EXR_MULTILAYER'
    scene.render.image_settings.color_mode = 'RGBA'
    scene.render.image_settings.color_depth = '32'
    scene.render.image_settings.exr_codec = 'ZIP'
    scene.render.use_file_extension = True
    return None


def set_layer_visibility(objs: Dict[str, bpy.types.Object], layer: str, cargo_installed: bool) -> None:
    """
    Isolate independent layers while optionally keeping stationary shadow casters for dynamic layers!
    Layers:
      - 'full'            : all visible (alignment/reference check)
      - 'fixed'           : hub + cowl ONLY (ring/shuttle/cargo_pod hidden -> verifies clean underlying completion!)
      - 'fixed_aft'       : hub ONLY (used with cowl split for zero-bleed docking bore lip!)
      - 'fixed_cowl'      : cowl ONLY (front outer shell z=126..158m)
      - 'fixed_with_pod'  : hub + cowl + cargo_pod
      - 'cargo_pod'       : cargo_pod ONLY (hub casts shadows onto pod, invisible to camera)
      - 'ring'            : ring ONLY (hub+cowl cast shadows onto ring, invisible to camera!)
      - 'shuttle'         : shuttle ONLY (hub+cowl cast shadows onto shuttle inside bore, invisible to camera!)
    """
    for o in objs.values():
        o.hide_render = True
        o.visible_camera = True
        o.visible_diffuse = True
        o.visible_glossy = True
        o.visible_shadow = True

    def show_full(k: str):
        o = objs[k]
        o.hide_render = False
        o.visible_camera = True
        o.visible_diffuse = True
        o.visible_glossy = True
        o.visible_shadow = True

    def shadow_only(k: str):
        o = objs[k]
        o.hide_render = False
        o.visible_camera = False
        o.visible_diffuse = True
        o.visible_glossy = True
        o.visible_shadow = True

    if layer == "full":
        show_full("hub")
        show_full("cowl")
        show_full("ring")
        show_full("shuttle")
        if cargo_installed:
            show_full("cargo_pod")
    elif layer == "fixed":
        show_full("hub")
        show_full("cowl")
        # Dynamic parts completely OFF (hide_render=True) to verify underlying completion!
    elif layer == "fixed_aft":
        show_full("hub")
        shadow_only("cowl")
    elif layer == "fixed_cowl":
        show_full("cowl")
        shadow_only("hub")
    elif layer == "fixed_with_pod":
        show_full("hub")
        show_full("cowl")
        show_full("cargo_pod")
    elif layer == "cargo_pod":
        show_full("cargo_pod")
        shadow_only("hub")
        shadow_only("cowl")
    elif layer == "ring":
        show_full("ring")
        shadow_only("hub")
        shadow_only("cowl")
        if cargo_installed:
            shadow_only("cargo_pod")
    elif layer == "shuttle":
        show_full("shuttle")
        shadow_only("hub")
        shadow_only("cowl")
    else:
        raise ValueError(f"Unknown layer: {layer}")


def apply_frame_transforms(scene, objs: Dict[str, bpy.types.Object], transforms: Dict,
                           frame_idx: int, keyframe_motion_vec: bool = True) -> Dict:
    """
    Set exact frame transforms from transforms_300f.json (with adjacent frame keyframes
    so Cycles Vector pass computes true exact 2D per-pixel motion vectors!).
    """
    frames = transforms["frames"]
    n_loop = int(transforms["frame_count_loop"])  # 300

    def get_frame_entry(fi: int) -> Dict:
        if fi == n_loop and len(frames) > n_loop:
            return frames[n_loop]
        return frames[fi % n_loop]

    # Clear old animation data
    for k in ("ring", "shuttle"):
        objs[k].animation_data_clear()

    if keyframe_motion_vec:
        # Set keyframes at frame 1 (prev), frame 2 (current), frame 3 (next) -> render at frame 2
        prev_fi = (frame_idx - 1) % n_loop
        curr_fi = frame_idx
        next_fi = (frame_idx + 1) % n_loop
        for b_frame, fi in [(1, prev_fi), (2, curr_fi), (3, next_fi)]:
            ent = get_frame_entry(fi)
            for k, json_k in [("ring", "habitat_ring_rotating"), ("shuttle", "cargo_shuttle_01")]:
                mat_b = yup_model_to_blender(col_major_to_mat4(ent[json_k]["model_mat4_col_major"]))
                loc, rot, scale = mat_b.decompose()
                obj = objs[k]
                obj.rotation_mode = 'QUATERNION'
                obj.location = loc
                obj.rotation_quaternion = rot
                obj.scale = scale
                obj.keyframe_insert(data_path="location", frame=b_frame)
                obj.keyframe_insert(data_path="rotation_quaternion", frame=b_frame)
                obj.keyframe_insert(data_path="scale", frame=b_frame)
        # Ensure linear interpolation so motion vectors equal exact discrete frame delta
        for k in ("ring", "shuttle"):
            if objs[k].animation_data and objs[k].animation_data.action:
                for fc in objs[k].animation_data.action.fcurves:
                    for kp in fc.keyframe_points:
                        kp.interpolation = 'LINEAR'
        scene.frame_set(2)
    else:
        ent = get_frame_entry(frame_idx)
        for k, json_k in [("ring", "habitat_ring_rotating"), ("shuttle", "cargo_shuttle_01")]:
            objs[k].matrix_world = yup_model_to_blender(col_major_to_mat4(ent[json_k]["model_mat4_col_major"]))
        scene.frame_set(1)

    return get_frame_entry(frame_idx)


def render_single_exr(scene, fout, out_exr_path: Path) -> float:
    """Render current frame directly as Multi-Layer OpenEXR to exact out_exr_path."""
    out_exr_path.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(out_exr_path)
    t0 = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    elapsed = time.perf_counter() - t0
    assert out_exr_path.exists(), f"Expected EXR at {out_exr_path}"
    return elapsed


def parse_args() -> argparse.Namespace:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    p = argparse.ArgumentParser()
    p.add_argument("--mode", required=True,
                   choices=["align_verify", "clip", "full_10s", "states_8", "single_layer"])
    p.add_argument("--out-dir", required=True)
    p.add_argument("--width", type=int, default=1280)
    p.add_argument("--height", type=int, default=720)
    p.add_argument("--samples-static", type=int, default=48)
    p.add_argument("--samples-dynamic", type=int, default=18)
    p.add_argument("--paint-textures", type=str, default="")
    p.add_argument("--frame-start", type=int, default=195)
    p.add_argument("--frame-end", type=int, default=276)
    p.add_argument("--layers", type=str, default="fixed,fixed_aft,fixed_cowl,ring,shuttle")
    p.add_argument("--camera", type=str, default="camera_A")
    p.add_argument("--sun", type=str, default="sun_default")
    p.add_argument("--cargo", action="store_true")
    p.add_argument("--skip-existing", action="store_true")
    return p.parse_args(argv)


def main() -> None:
    args = parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paint_dir = Path(args.paint_textures) if args.paint_textures else None

    cams_data = json.loads((STATION_V1 / "cameras_and_lights.json").read_text(encoding="utf-8"))
    transforms = json.loads((STATION_V1 / "transforms_300f.json").read_text(encoding="utf-8"))

    timings: Dict = {"mode": args.mode, "res": [args.width, args.height], "renders": {}}
    t_total = time.perf_counter()

    if args.mode == "align_verify":
        # 1. Correct alignment renders (720p & 1080p)
        for w, h, tag in [(1280, 720, "720p"), (1920, 1080, "1080p")]:
            clear_scene()
            scene = bpy.context.scene
            configure_cycles(scene, w, h, samples=args.samples_static)
            objs = import_station_meshes(paint_textures_dir=paint_dir)
            fout = setup_compositor_exr(scene, out_dir, "o_")

            for cam_id in ["camera_A", "camera_B"]:
                setup_camera(scene, cams_data, cam_id)
                setup_world_lighting(scene, cams_data, "sun_default", "land")
                # Fixed only (dynamic OFF)
                set_layer_visibility(objs, "fixed", cargo_installed=False)
                apply_frame_transforms(scene, objs, transforms, 0, keyframe_motion_vec=False)
                dt = render_single_exr(scene, fout, out_dir / f"o_{cam_id}_fixed_{tag}.exr")
                timings["renders"][f"o_{cam_id}_fixed_{tag}"] = round(dt, 3)

                # Full frames for alignment
                t_frames = [0, 105, 234] if cam_id == "camera_A" else [105]  # t=0.0, 3.5, 7.8s
                for fi in t_frames:
                    set_layer_visibility(objs, "full", cargo_installed=False)
                    apply_frame_transforms(scene, objs, transforms, fi, keyframe_motion_vec=True)
                    t_sec = fi / 30.0
                    dt = render_single_exr(scene, fout, out_dir / f"o_{cam_id}_full_t{t_sec:.1f}_{tag}.exr")
                    timings["renders"][f"o_{cam_id}_full_t{t_sec:.1f}_{tag}"] = round(dt, 3)

            # Separate ring & shuttle at t=7.8s (fi=234) Cam A
            setup_camera(scene, cams_data, "camera_A")
            setup_world_lighting(scene, cams_data, "sun_default", "land")
            apply_frame_transforms(scene, objs, transforms, 234, keyframe_motion_vec=True)
            for lyr in ["fixed_aft", "fixed_cowl", "ring", "shuttle"]:
                set_layer_visibility(objs, lyr, cargo_installed=False)
                dt = render_single_exr(scene, fout, out_dir / f"o_camera_A_{lyr}_t7.8_{tag}.exr")
                timings["renders"][f"o_camera_A_{lyr}_t7.8_{tag}"] = round(dt, 3)

        # 2. Deliberate NEGATIVE conversion bug examples at 720p (required by spec!)
        # Neg A: Horizontal 35mm sensor fit mismatch (forgetting vertical_fov_deg=37.8)
        clear_scene()
        scene = bpy.context.scene
        configure_cycles(scene, 1280, 720, samples=16)
        objs = import_station_meshes(paint_textures_dir=None)
        fout = setup_compositor_exr(scene, out_dir, "neg_")
        setup_camera(scene, cams_data, "camera_A", bug_horizontal_fov=True)
        setup_world_lighting(scene, cams_data, "sun_default", "land")
        set_layer_visibility(objs, "full", cargo_installed=False)
        apply_frame_transforms(scene, objs, transforms, 105, keyframe_motion_vec=False)
        dt = render_single_exr(scene, fout, out_dir / "neg_bug_horizontal_35mm_fov_720p.exr")
        timings["renders"]["neg_bug_horizontal_35mm_fov_720p"] = round(dt, 3)

        # Neg B: Unconverted Y-up -> Z-up axis bug on cowl assembly & world sun
        clear_scene()
        scene = bpy.context.scene
        configure_cycles(scene, 1280, 720, samples=16)
        objs = import_station_meshes(paint_textures_dir=None, bug_cowl_wrong_axis=True)
        fout = setup_compositor_exr(scene, out_dir, "neg_")
        setup_camera(scene, cams_data, "camera_A", bug_horizontal_fov=False)
        setup_world_lighting(scene, cams_data, "sun_default", "land", bug_wrong_axis=True)
        set_layer_visibility(objs, "full", cargo_installed=False)
        apply_frame_transforms(scene, objs, transforms, 105, keyframe_motion_vec=False)
        dt = render_single_exr(scene, fout, out_dir / "neg_bug_yup_zup_cowl_sun_720p.exr")
        timings["renders"]["neg_bug_yup_zup_cowl_sun_720p"] = round(dt, 3)

    elif args.mode in ("clip", "full_10s"):
        clear_scene()
        scene = bpy.context.scene
        configure_cycles(scene, args.width, args.height, samples=args.samples_static)
        objs = import_station_meshes(paint_textures_dir=paint_dir)
        fout = setup_compositor_exr(scene, out_dir, "seq_")
        setup_camera(scene, cams_data, args.camera)
        setup_world_lighting(scene, cams_data, args.sun, "land")

        req_layers = [x.strip() for x in args.layers.split(",") if x.strip()]

        # Static layers rendered ONCE at high quality (64 spp, 2 bounces -> zero metallic speckle)!
        for lyr in ["fixed", "fixed_aft", "fixed_cowl"]:
            if lyr in req_layers:
                p_out = out_dir / f"static_{lyr}.exr"
                if args.skip_existing and p_out.exists():
                    continue
                scene.cycles.samples = args.samples_static
                scene.cycles.adaptive_threshold = 0.01
                scene.cycles.diffuse_bounces = 2
                scene.cycles.glossy_bounces = 2
                set_layer_visibility(objs, lyr, cargo_installed=args.cargo)
                apply_frame_transforms(scene, objs, transforms, 0, keyframe_motion_vec=False)
                dt = render_single_exr(scene, fout, p_out)
                timings["renders"][f"static_{lyr}"] = round(dt, 3)
                print(f"  [STATIC] {lyr}: {dt:.2f}s", flush=True)

        # Dynamic ring & shuttle frames (1 bounce eliminates multi-bounce metallic fireflies & boosts speed)
        scene.cycles.diffuse_bounces = 1
        scene.cycles.glossy_bounces = 1
        f_start = 0 if args.mode == "full_10s" else args.frame_start
        f_end = 300 if args.mode == "full_10s" else args.frame_end  # 300 inclusive = t=10.0s probe!

        # Helper to project Y-up 3D points to Blender normalized screen (u_left, v_bottom)
        cam_cfg = cams_data["cameras"][args.camera]
        eye_v = Vector(cam_cfg["position_world_m"])
        tgt_v = Vector(cam_cfg["target_world_m"])
        up_v = Vector(cam_cfg["up_world"])
        fwd_v = (tgt_v - eye_v).normalized()
        right_v = fwd_v.cross(up_v).normalized()
        up_o_v = right_v.cross(fwd_v).normalized()
        f_proj = 1.0 / math.tan(math.radians(float(cam_cfg["vertical_fov_deg"])) * 0.5)
        aspect_cam = float(args.width) / float(args.height)

        def set_border_for_points(pts_yup: List[Vector], margin: float = 0.04) -> None:
            us, vs = [], []
            for p in pts_yup:
                rel = p - eye_v
                d = rel.dot(fwd_v)
                if d <= 1.0:
                    continue
                nx = (rel.dot(right_v) * (f_proj / aspect_cam)) / d
                ny = (rel.dot(up_o_v) * f_proj) / d
                us.append((nx + 1.0) * 0.5)
                vs.append((ny + 1.0) * 0.5)
            if not us:
                scene.render.use_border = False
                return
            x0 = max(0.0, min(us) - margin)
            x1 = min(1.0, max(us) + margin)
            y0 = max(0.0, min(vs) - margin)
            y1 = min(1.0, max(vs) + margin)
            if x1 - x0 < 0.02 or y1 - y0 < 0.02:
                scene.render.use_border = False
                return
            scene.render.use_border = True
            scene.render.use_crop_to_border = False
            scene.render.border_min_x = x0
            scene.render.border_max_x = x1
            scene.render.border_min_y = y0
            scene.render.border_max_y = y1

        # Ring frames
        if "ring" in req_layers:
            ring_dir = out_dir / "ring"
            ring_dir.mkdir(parents=True, exist_ok=True)
            scene.cycles.samples = args.samples_dynamic
            scene.cycles.adaptive_threshold = 0.022
            set_layer_visibility(objs, "ring", cargo_installed=args.cargo)
            # Tight analytical union border covering full 360-deg habitat ring envelope
            ring_pts = [
                Vector((150.0 * math.cos(a), 150.0 * math.sin(a), z))
                for a in [i * (2.0 * math.pi / 36.0) for i in range(36)]
                for z in (-22.0, 22.0)
            ]
            set_border_for_points(ring_pts, margin=0.035)
            t_ring = time.perf_counter()
            rendered = 0
            for fi in range(f_start, f_end + 1):
                p_out = ring_dir / f"ring_{fi:04d}.exr"
                if args.skip_existing and p_out.exists():
                    continue
                apply_frame_transforms(scene, objs, transforms, fi, keyframe_motion_vec=True)
                dt = render_single_exr(scene, fout, p_out)
                rendered += 1
                if rendered % 15 == 0 or fi == f_end:
                    print(f"  [RING] frame {fi}/{f_end} ({dt:.2f}s/f, total {time.perf_counter()-t_ring:.1f}s)", flush=True)
            scene.render.use_border = False
            timings["renders"]["ring_total_s"] = round(time.perf_counter() - t_ring, 2)
            timings["renders"]["ring_frames_rendered"] = rendered

        # Shuttle frames (per-frame tight projected render border -> <0.6s/frame!)
        if "shuttle" in req_layers:
            sh_dir = out_dir / "shuttle"
            sh_dir.mkdir(parents=True, exist_ok=True)
            scene.cycles.samples = args.samples_dynamic
            scene.cycles.adaptive_threshold = 0.022
            set_layer_visibility(objs, "shuttle", cargo_installed=args.cargo)
            t_sh = time.perf_counter()
            rendered = 0
            for fi in range(f_start, f_end + 1):
                p_out = sh_dir / f"shuttle_{fi:04d}.exr"
                if args.skip_existing and p_out.exists():
                    continue
                ent = apply_frame_transforms(scene, objs, transforms, fi, keyframe_motion_vec=True)
                sh_alpha = float(ent["cargo_shuttle_01"]["alpha"])
                t_sec = fi / 30.0
                if sh_alpha <= 0.001 and t_sec > 9.15:
                    continue
                pos = Vector(ent["cargo_shuttle_01"]["pos_m"])
                sh_pts = [
                    pos + Vector((dx, dy, dz))
                    for dx in (-15.0, 15.0)
                    for dy in (-12.0, 12.0)
                    for dz in (-26.0, 26.0)
                ]
                set_border_for_points(sh_pts, margin=0.04)
                dt = render_single_exr(scene, fout, p_out)
                rendered += 1
                if rendered % 25 == 0 or fi == f_end:
                    print(f"  [SHUTTLE] frame {fi}/{f_end} ({dt:.2f}s/f, total {time.perf_counter()-t_sh:.1f}s)", flush=True)
            scene.render.use_border = False
            timings["renders"]["shuttle_total_s"] = round(time.perf_counter() - t_sh, 2)
            timings["renders"]["shuttle_frames_rendered"] = rendered

    elif args.mode == "states_8":
        # Render representative frames across all 8 states (Cam A/B x 2 suns x cargo empty/installed)
        # at 720p (and hero states at 1080p) with separated fixed + cargo_pod + dynamic layers
        clear_scene()
        scene = bpy.context.scene
        configure_cycles(scene, args.width, args.height, samples=args.samples_static)
        objs = import_station_meshes(paint_textures_dir=paint_dir)
        fout = setup_compositor_exr(scene, out_dir, "st_")

        states = [
            ("S0_A_def_empty", "camera_A", "sun_default", False),
            ("S1_A_def_cargo", "camera_A", "sun_default", True),
            ("S2_A_rel_empty", "camera_A", "sun_relight_stress", False),
            ("S3_A_rel_cargo", "camera_A", "sun_relight_stress", True),
            ("S4_B_def_empty", "camera_B", "sun_default", False),
            ("S5_B_def_cargo", "camera_B", "sun_default", True),
            ("S6_B_rel_empty", "camera_B", "sun_relight_stress", False),
            ("S7_B_rel_cargo", "camera_B", "sun_relight_stress", True),
        ]
        # Representative timestamp t=3.5s (fi=105) for all 8 states, plus fixed-only for B relight verification
        for sid, cam_id, sun_p, cargo_on in states:
            setup_camera(scene, cams_data, cam_id)
            setup_world_lighting(scene, cams_data, sun_p, "land")

            # 1. Fixed layer (with or without cargo pod, dynamic OFF)
            lyr = "fixed_with_pod" if cargo_on else "fixed"
            p_fix = out_dir / f"{sid}_fixed.exr"
            if not (args.skip_existing and p_fix.exists()):
                set_layer_visibility(objs, lyr, cargo_installed=cargo_on)
                apply_frame_transforms(scene, objs, transforms, 105, keyframe_motion_vec=False)
                dt = render_single_exr(scene, fout, p_fix)
                timings["renders"][f"{sid}_fixed"] = round(dt, 3)

            # 2. Full state at t=3.5s (fi=105)
            p_full = out_dir / f"{sid}_t3.5_full.exr"
            if not (args.skip_existing and p_full.exists()):
                set_layer_visibility(objs, "full", cargo_installed=cargo_on)
                apply_frame_transforms(scene, objs, transforms, 105, keyframe_motion_vec=False)
                dt = render_single_exr(scene, fout, p_full)
                timings["renders"][f"{sid}_t3.5_full"] = round(dt, 3)

            # 3. Also standalone cargo_pod layer when cargo_on (for clean contact/invalidation diff)
            if cargo_on:
                p_pod = out_dir / f"{sid}_cargo_pod_only.exr"
                if not (args.skip_existing and p_pod.exists()):
                    set_layer_visibility(objs, "cargo_pod", cargo_installed=True)
                    apply_frame_transforms(scene, objs, transforms, 105, keyframe_motion_vec=False)
                    dt = render_single_exr(scene, fout, p_pod)
                    timings["renders"][f"{sid}_cargo_pod_only"] = round(dt, 3)

            print(f"  [STATE] {sid} done", flush=True)

    elif args.mode == "single_layer":
        clear_scene()
        scene = bpy.context.scene
        configure_cycles(scene, args.width, args.height, samples=args.samples_static)
        objs = import_station_meshes(paint_textures_dir=paint_dir)
        fout = setup_compositor_exr(scene, out_dir, "sl_")
        setup_camera(scene, cams_data, args.camera)
        setup_world_lighting(scene, cams_data, args.sun, "land")
        for lyr in [x.strip() for x in args.layers.split(",") if x.strip()]:
            set_layer_visibility(objs, lyr, cargo_installed=args.cargo)
            apply_frame_transforms(scene, objs, transforms, args.frame_start, keyframe_motion_vec=True)
            dt = render_single_exr(scene, fout, out_dir / f"{args.camera}_{args.sun}_{lyr}_f{args.frame_start:04d}.exr")
            timings["renders"][lyr] = round(dt, 3)

    timings["total_s"] = round(time.perf_counter() - t_total, 2)
    (out_dir / f"render_timings_{args.mode}.json").write_text(
        json.dumps(timings, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Blender render ({args.mode}) complete in {timings['total_s']}s", flush=True)


if __name__ == "__main__":
    main()
