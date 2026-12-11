#!/usr/bin/env python3
"""
Blender 4.0 Painterly 24fps Bronze-Age Worker & Blacksmith Pipeline
for 《星火》(Starfire) — exp_anim_lab.

Outputs to: exp_anim_lab/assets/blender_worker/
  - worker_walk_carry_24f.webp         & worker_walk_carry_24f_normal.webp
  - worker_walk_empty_24f.webp         & worker_walk_empty_24f_normal.webp
  - worker_work_cycle_24f.webp         & worker_work_cycle_24f_normal.webp
  - worker_turn_180_16f.webp           & worker_turn_180_16f_normal.webp
  - smith_hammer_24f.webp              & smith_hammer_24f_normal.webp
  - worker_24f_meta.json

Normal map convention:
  Camera-space unit normals encoded to RGB:
    R = Nx * 0.5 + 0.5  (+X = screen right)
    G = Ny * 0.5 + 0.5  (+Y = screen UP)
    B = Nz * 0.5 + 0.5  (+Z = toward camera)
  Lossless WebP with alpha matching exact final albedo alpha.

Usage:
  python3 exp_anim_lab/tools/build_blender_worker_24f.py
  python3 exp_anim_lab/tools/build_blender_worker_24f.py --preview
  python3 exp_anim_lab/tools/build_blender_worker_24f.py --actions walk_carry,smith_hammer
"""

import os
import sys
import json
import math
import time
import shutil
import argparse
import subprocess
from pathlib import Path

# ---------------------------------------------------------------------------
# Action specifications (shared between outer orchestrator and Blender worker)
# ---------------------------------------------------------------------------
ACTIONS_SPEC = {
    "walk_carry": {
        "sheet": "worker_walk_carry_24f.webp",
        "normalSheet": "worker_walk_carry_24f_normal.webp",
        "frames": 24,
        "cols": 6,
        "rows": 4,
        "fps": 24,
        "loop": True,
        "facing": "right",
        "yawDeg": 15.0,
    },
    "walk_empty": {
        "sheet": "worker_walk_empty_24f.webp",
        "normalSheet": "worker_walk_empty_24f_normal.webp",
        "frames": 24,
        "cols": 6,
        "rows": 4,
        "fps": 24,
        "loop": True,
        "facing": "right",
        "yawDeg": 15.0,
    },
    "work_cycle": {
        "sheet": "worker_work_cycle_24f.webp",
        "normalSheet": "worker_work_cycle_24f_normal.webp",
        "frames": 24,
        "cols": 6,
        "rows": 4,
        "fps": 18,
        "loop": True,
        "facing": "right",
        "yawDeg": 18.0,
    },
    "turn_180": {
        "sheet": "worker_turn_180_16f.webp",
        "normalSheet": "worker_turn_180_16f_normal.webp",
        "frames": 16,
        "cols": 4,
        "rows": 4,
        "fps": 24,
        "loop": False,
        "facing": "turn",
        "yawStartDeg": 15.0,
        "yawMidDeg": 90.0,
        "yawEndDeg": 165.0,
    },
    "smith_hammer": {
        "sheet": "smith_hammer_24f.webp",
        "normalSheet": "smith_hammer_24f_normal.webp",
        "frames": 24,
        "cols": 6,
        "rows": 4,
        "fps": 24,
        "loop": True,
        "facing": "right",
        "yawDeg": 18.0,
        "strikeFrames": [11, 12],
    },
}

CELL_SIZE = 256
RENDER_ALBEDO_SIZE = 384   # 1.5x supersampled Cycles albedo -> painterly pass -> crisp 256
RENDER_NORMAL_SIZE = 256   # 1 spp pure camera-space normal pass at exact cell size
ANCHOR_PX = [128, 232]     # Feet (0,0,0) locked strictly to pixel (128, 232)
CAM_PITCH_DOWN_DEG = 4.9
CAM_FOCAL_MM = 50.0
CAM_DIST_M = 3.70          # Yields ~168px for 1.75m figure + headroom for hammer overhead


# ===========================================================================
# BLENDER WORKER MODE (runs inside `blender --background --python`)
# ===========================================================================
def run_blender_worker(worker_args):
    import bpy
    import bmesh
    import array
    from mathutils import Vector, Matrix, Euler
    from bpy_extras.object_utils import world_to_camera_view

    t_start = time.time()
    work_dir = Path(worker_args.work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    actions_to_render = [a.strip() for a in worker_args.actions.split(",") if a.strip()]
    preview_mode = worker_args.preview
    albedo_samples = worker_args.samples

    # -----------------------------------------------------------------------
    # 1. Reset scene & configure Cycles CPU
    # -----------------------------------------------------------------------
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.03
    scene.cycles.max_bounces = 3
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 1
    scene.cycles.transmission_bounces = 0
    scene.cycles.volume_bounces = 0
    scene.cycles.transparent_max_bounces = 2
    scene.cycles.sample_clamp_indirect = 4.0
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.look = "None"
    scene.view_settings.exposure = -0.15
    scene.view_settings.gamma = 1.0

    # -----------------------------------------------------------------------
    # 2. Painterly Oil-Impasto Procedural Materials (Bronze-Age Palette)
    # -----------------------------------------------------------------------
    def srgb_to_linear(hex_str):
        h = hex_str.lstrip("#")
        vals = [int(h[i:i+2], 16) / 255.0 for i in (0, 2, 4)]
        out = []
        for c in vals:
            out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
        return (out[0], out[1], out[2], 1.0)

    def make_painterly_material(
        name,
        col_light_hex,
        col_mid_hex,
        col_dark_hex,
        ao_tint_hex="#4A2E1C",
        ao_dist=0.18,
        ao_strength=0.42,
        noise_scale=9.0,
        brush_stretch=(1.0, 2.8, 1.0),
        bump_strength=0.14,
        bump_scale=24.0,
        roughness=0.76,
        metallic=0.0,
        specular=0.25,
        weave_strength=0.0,
        weave_scale=65.0,
        emission_hex=None,
        emission_strength=0.0,
    ):
        mat = bpy.data.materials.new(name=name)
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()

        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
        if "Specular IOR Level" in bsdf.inputs:
            bsdf.inputs["Specular IOR Level"].default_value = specular
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

        # Object-space coordinates (locked to mesh -> zero animation flicker!)
        tex_coord = nt.nodes.new("ShaderNodeTexCoord")
        mapping = nt.nodes.new("ShaderNodeMapping")
        mapping.inputs["Scale"].default_value = brush_stretch
        nt.links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])

        # Macro painterly pigment noise
        noise_macro = nt.nodes.new("ShaderNodeTexNoise")
        noise_macro.inputs["Scale"].default_value = noise_scale
        noise_macro.inputs["Detail"].default_value = 5.0
        noise_macro.inputs["Roughness"].default_value = 0.62
        noise_macro.inputs["Distortion"].default_value = 0.35
        nt.links.new(mapping.outputs["Vector"], noise_macro.inputs["Vector"])

        # 3-stop painterly color ramp (warm highlight / midtone / rich shadow pigment)
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.interpolation = "B_SPLINE"
        e0 = ramp.color_ramp.elements[0]
        e0.position = 0.28
        e0.color = srgb_to_linear(col_dark_hex)
        e1 = ramp.color_ramp.elements[1]
        e1.position = 0.74
        e1.color = srgb_to_linear(col_light_hex)
        em = ramp.color_ramp.elements.new(0.51)
        em.color = srgb_to_linear(col_mid_hex)
        nt.links.new(noise_macro.outputs["Fac"], ramp.inputs["Fac"])

        # Ambient Occlusion warm umber crevice shading
        ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao.samples = 8
        ao.inputs["Distance"].default_value = ao_dist
        nt.links.new(ramp.outputs["Color"], ao.inputs["Color"])

        ao_power = nt.nodes.new("ShaderNodeMath")
        ao_power.operation = "POWER"
        ao_power.inputs[1].default_value = 1.6
        nt.links.new(ao.outputs["AO"], ao_power.inputs[0])

        ao_dark_mix = nt.nodes.new("ShaderNodeMix")
        ao_dark_mix.data_type = "RGBA"
        ao_dark_mix.blend_type = "MULTIPLY"
        ao_dark_mix.inputs["Factor"].default_value = ao_strength
        ao_dark_mix.inputs["B"].default_value = srgb_to_linear(ao_tint_hex)
        nt.links.new(ramp.outputs["Color"], ao_dark_mix.inputs["A"])

        # Blend base color and AO-darkened color by AO factor
        final_col = nt.nodes.new("ShaderNodeMix")
        final_col.data_type = "RGBA"
        final_col.blend_type = "MIX"
        nt.links.new(ao_power.outputs["Value"], final_col.inputs["Factor"])
        nt.links.new(ao_dark_mix.outputs["Result"], final_col.inputs["A"])
        nt.links.new(ramp.outputs["Color"], final_col.inputs["B"])

        # Subtle woven linen / potter's wheel micro-striation if requested
        bump_src = None
        noise_bump = nt.nodes.new("ShaderNodeTexNoise")
        noise_bump.inputs["Scale"].default_value = bump_scale
        noise_bump.inputs["Detail"].default_value = 6.0
        noise_bump.inputs["Roughness"].default_value = 0.58
        noise_bump.inputs["Distortion"].default_value = 0.22
        nt.links.new(mapping.outputs["Vector"], noise_bump.inputs["Vector"])
        bump_src = noise_bump.outputs["Fac"]

        if weave_strength > 0.0:
            wave = nt.nodes.new("ShaderNodeTexWave")
            wave.wave_type = "BANDS"
            wave.bands_direction = "Z"
            wave.inputs["Scale"].default_value = weave_scale
            wave.inputs["Distortion"].default_value = 1.2
            wave.inputs["Detail"].default_value = 2.0
            nt.links.new(tex_coord.outputs["Object"], wave.inputs["Vector"])

            mix_bump = nt.nodes.new("ShaderNodeMath")
            mix_bump.operation = "ADD"
            mul_w = nt.nodes.new("ShaderNodeMath")
            mul_w.operation = "MULTIPLY"
            mul_w.inputs[1].default_value = weave_strength
            nt.links.new(wave.outputs["Fac"], mul_w.inputs[0])
            nt.links.new(noise_bump.outputs["Fac"], mix_bump.inputs[0])
            nt.links.new(mul_w.outputs["Value"], mix_bump.inputs[1])
            bump_src = mix_bump.outputs["Value"]

        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = bump_strength
        bump.inputs["Distance"].default_value = 0.015
        nt.links.new(bump_src, bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
        nt.links.new(final_col.outputs["Result"], bsdf.inputs["Base Color"])

        if emission_hex and emission_strength > 0.0:
            if "Emission Color" in bsdf.inputs:
                bsdf.inputs["Emission Color"].default_value = srgb_to_linear(emission_hex)
                bsdf.inputs["Emission Strength"].default_value = emission_strength
            elif "Emission" in bsdf.inputs:
                bsdf.inputs["Emission"].default_value = srgb_to_linear(emission_hex)
                bsdf.inputs["Emission Strength"].default_value = emission_strength

        return mat

    # Exact Starfire Bronze-Age Mediterranean Oil-Painting Palette
    mat_skin = make_painterly_material(
        "Mat_Skin",
        col_light_hex="#D29368",
        col_mid_hex="#AF6F49",
        col_dark_hex="#824C30",
        ao_tint_hex="#5A2F1C",
        ao_dist=0.16,
        ao_strength=0.48,
        noise_scale=9.0,
        brush_stretch=(1.2, 2.2, 1.0),
        bump_strength=0.05,
        bump_scale=28.0,
        roughness=0.68,
        specular=0.20,
    )
    mat_hair = make_painterly_material(
        "Mat_Hair",
        col_light_hex="#543625",
        col_mid_hex="#382216",
        col_dark_hex="#21130C",
        ao_tint_hex="#180D08",
        ao_dist=0.12,
        ao_strength=0.58,
        noise_scale=16.0,
        brush_stretch=(1.0, 1.0, 4.0),
        bump_strength=0.16,
        bump_scale=36.0,
        roughness=0.72,
        specular=0.25,
    )
    mat_eye_dark = make_painterly_material(
        "Mat_EyeDark",
        col_light_hex="#2E1C13",
        col_mid_hex="#1F120C",
        col_dark_hex="#140B07",
        ao_strength=0.2,
        bump_strength=0.02,
        roughness=0.35,
    )
    mat_tunic = make_painterly_material(
        "Mat_LinenTunic",
        col_light_hex="#CCB489",
        col_mid_hex="#AD946A",
        col_dark_hex="#826B48",
        ao_tint_hex="#4F3B24",
        ao_dist=0.24,
        ao_strength=0.56,
        noise_scale=11.0,
        brush_stretch=(1.4, 1.4, 2.8),
        bump_strength=0.08,
        bump_scale=32.0,
        roughness=0.88,
        specular=0.10,
        weave_strength=0.08,
        weave_scale=68.0,
    )
    mat_tunic_trim = make_painterly_material(
        "Mat_TunicTrim",
        col_light_hex="#9B4E2E",
        col_mid_hex="#7A3A1F",
        col_dark_hex="#522412",
        ao_tint_hex="#34160A",
        ao_strength=0.48,
        noise_scale=14.0,
        bump_strength=0.08,
        roughness=0.84,
    )
    mat_leather = make_painterly_material(
        "Mat_Leather",
        col_light_hex="#68452E",
        col_mid_hex="#4A2F1D",
        col_dark_hex="#2F1C11",
        ao_tint_hex="#1E1008",
        ao_dist=0.14,
        ao_strength=0.52,
        noise_scale=13.0,
        bump_strength=0.12,
        bump_scale=32.0,
        roughness=0.56,
        specular=0.30,
    )
    mat_bronze = make_painterly_material(
        "Mat_Bronze",
        col_light_hex="#C89850",
        col_mid_hex="#9B6E32",
        col_dark_hex="#66451C",
        ao_tint_hex="#3A250E",
        ao_strength=0.45,
        noise_scale=15.0,
        bump_strength=0.09,
        roughness=0.38,
        metallic=0.78,
        specular=0.55,
    )
    mat_terracotta = make_painterly_material(
        "Mat_Terracotta",
        col_light_hex="#BF633C",
        col_mid_hex="#994827",
        col_dark_hex="#6F3018",
        ao_tint_hex="#421A0C",
        ao_dist=0.22,
        ao_strength=0.52,
        noise_scale=9.5,
        brush_stretch=(1.6, 1.6, 2.0),
        bump_strength=0.10,
        bump_scale=28.0,
        roughness=0.78,
        specular=0.20,
        weave_strength=0.12,
        weave_scale=36.0,
    )
    mat_terracotta_dark = make_painterly_material(
        "Mat_TerracottaInterior",
        col_light_hex="#3F1C10",
        col_mid_hex="#2B1209",
        col_dark_hex="#1B0A05",
        ao_strength=0.3,
        bump_strength=0.06,
        roughness=0.92,
    )
    mat_wood = make_painterly_material(
        "Mat_OakWood",
        col_light_hex="#875D3B",
        col_mid_hex="#684428",
        col_dark_hex="#462C18",
        ao_tint_hex="#29180C",
        ao_strength=0.48,
        noise_scale=12.0,
        brush_stretch=(1.0, 1.0, 6.0),
        bump_strength=0.14,
        bump_scale=35.0,
        roughness=0.78,
    )
    mat_iron = make_painterly_material(
        "Mat_WroughtIron",
        col_light_hex="#5E5A58",
        col_mid_hex="#413E3E",
        col_dark_hex="#272627",
        ao_tint_hex="#151415",
        ao_strength=0.52,
        noise_scale=14.0,
        bump_strength=0.12,
        bump_scale=30.0,
        roughness=0.46,
        metallic=0.74,
        specular=0.55,
    )
    mat_stone = make_painterly_material(
        "Mat_Limestone",
        col_light_hex="#B5A180",
        col_mid_hex="#928063",
        col_dark_hex="#6B5C45",
        ao_tint_hex="#403526",
        ao_dist=0.28,
        ao_strength=0.58,
        noise_scale=7.5,
        bump_strength=0.18,
        bump_scale=18.0,
        roughness=0.90,
        specular=0.08,
    )
    mat_hot_ingot = make_painterly_material(
        "Mat_HotBronzeIngot",
        col_light_hex="#FFBA47",
        col_mid_hex="#F06818",
        col_dark_hex="#B8360C",
        ao_strength=0.1,
        noise_scale=18.0,
        bump_strength=0.08,
        roughness=0.42,
        metallic=0.30,
        emission_hex="#FF6A14",
        emission_strength=2.2,
    )
    mat_sparks = make_painterly_material(
        "Mat_Sparks",
        col_light_hex="#FFE27A",
        col_mid_hex="#FF9524",
        col_dark_hex="#FF5A0F",
        ao_strength=0.0,
        bump_strength=0.0,
        roughness=0.2,
        emission_hex="#FFA82B",
        emission_strength=5.5,
    )

    # -----------------------------------------------------------------------
    # 3. Sculpted Lofted Geometry Helpers
    # -----------------------------------------------------------------------
    def create_mesh_obj(name, bm, material, subsurf_levels=1):
        mesh = bpy.data.meshes.new(name)
        bm.normal_update()
        bm.to_mesh(mesh)
        bm.free()
        for p in mesh.polygons:
            p.use_smooth = True
        obj = bpy.data.objects.new(name, mesh)
        scene.collection.objects.link(obj)
        if material is not None:
            obj.data.materials.append(material)
        if subsurf_levels > 0:
            mod = obj.modifiers.new("Subsurf", "SUBSURF")
            mod.levels = subsurf_levels
            mod.render_levels = subsurf_levels
        return obj

    def build_loft_bm(rings, closed_caps=(True, True)):
        """
        rings: list of ring point lists, each ring has N Vector((x,y,z)).
        All rings must have equal length N >= 3.
        """
        bm = bmesh.new()
        bm_rings = []
        for pts in rings:
            bm_rings.append([bm.verts.new(p) for p in pts])
        bm.verts.ensure_lookup_table()
        n = len(bm_rings[0])
        for r in range(len(bm_rings) - 1):
            r0 = bm_rings[r]
            r1 = bm_rings[r + 1]
            for i in range(n):
                ni = (i + 1) % n
                bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
        if closed_caps[0]:
            center = sum((v.co for v in bm_rings[0]), Vector((0, 0, 0))) / n
            vc = bm.verts.new(center)
            for i in range(n):
                ni = (i + 1) % n
                bm.faces.new((bm_rings[0][ni], bm_rings[0][i], vc))
        if closed_caps[1]:
            center = sum((v.co for v in bm_rings[-1]), Vector((0, 0, 0))) / n
            vc = bm.verts.new(center)
            for i in range(n):
                ni = (i + 1) % n
                bm.faces.new((bm_rings[-1][i], bm_rings[-1][ni], vc))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        return bm

    # -----------------------------------------------------------------------
    # 4. Rest Skeleton Constants (Height = 1.75 m, Forward = +X, Left = +Y, Up = +Z)
    # -----------------------------------------------------------------------
    Z_SOLE = 0.000
    Z_ANKLE = 0.085
    Z_KNEE = 0.495
    Z_HIP = 0.925
    Z_PELVIS = 0.945
    Z_WAIST = 1.075
    Z_CHEST = 1.375
    Z_SHOULDER = 1.395
    Z_NECK = 1.465
    Z_HEAD = 1.545
    Z_CROWN = 1.750

    Y_HIP = 0.095
    Y_SHOULDER = 0.215
    L_THIGH = Z_HIP - Z_KNEE          # 0.430 m
    L_SHIN = Z_KNEE - Z_ANKLE         # 0.410 m
    L_UPPER_ARM = 0.300
    L_FOREARM = 0.265
    L_HAND = 0.120

    # Rest arm hangs naturally down along -Z (with slight outward angle)
    REST_SHOULDER_L = Vector((-0.01, +Y_SHOULDER, Z_SHOULDER))
    REST_ELBOW_L = Vector((-0.02, +Y_SHOULDER + 0.045, Z_SHOULDER - L_UPPER_ARM))
    REST_WRIST_L = Vector((+0.00, +Y_SHOULDER + 0.065, Z_SHOULDER - L_UPPER_ARM - L_FOREARM))
    REST_HAND_L = Vector((+0.01, +Y_SHOULDER + 0.065, Z_SHOULDER - L_UPPER_ARM - L_FOREARM - L_HAND))

    REST_SHOULDER_R = Vector((-0.01, -Y_SHOULDER, Z_SHOULDER))
    REST_ELBOW_R = Vector((-0.02, -Y_SHOULDER - 0.045, Z_SHOULDER - L_UPPER_ARM))
    REST_WRIST_R = Vector((+0.00, -Y_SHOULDER - 0.065, Z_SHOULDER - L_UPPER_ARM - L_FOREARM))
    REST_HAND_R = Vector((+0.01, -Y_SHOULDER - 0.065, Z_SHOULDER - L_UPPER_ARM - L_FOREARM - L_HAND))

    # -----------------------------------------------------------------------
    # 5. Build Hierarchical Armature with Deterministic Rest Bases
    # -----------------------------------------------------------------------
    arm_data = bpy.data.armatures.new("WorkerRigData")
    arm_obj = bpy.data.objects.new("WorkerRig", arm_data)
    scene.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")

    # (name, head, tail, parent_name, x_hint)
    # Note: bone local +Y always points from head -> tail.
    # We record rest orthonormal basis (X, Y, Z) for every bone so pose transforms are exact!
    BONE_DEFS = [
        ("root",        Vector((0, 0, 0)),              Vector((0, 0, 0.20)),         None,          Vector((1, 0, 0))),
        ("pelvis",      Vector((0, 0, Z_PELVIS)),       Vector((0, 0, Z_WAIST)),      "root",        Vector((1, 0, 0))),
        ("spine_lower", Vector((0, 0, Z_WAIST)),        Vector((0, 0, 1.225)),        "pelvis",      Vector((1, 0, 0))),
        ("spine_upper", Vector((0, 0, 1.225)),          Vector((0, 0, Z_NECK)),       "spine_lower", Vector((1, 0, 0))),
        ("neck",        Vector((0, 0, Z_NECK)),         Vector((0, 0, Z_HEAD)),       "spine_upper", Vector((1, 0, 0))),
        ("head",        Vector((0, 0, Z_HEAD)),         Vector((0, 0, Z_CROWN)),      "neck",        Vector((1, 0, 0))),

        ("upper_arm_L", REST_SHOULDER_L,                REST_ELBOW_L,                 "spine_upper", Vector((1, 0, 0))),
        ("forearm_L",   REST_ELBOW_L,                   REST_WRIST_L,                 "upper_arm_L", Vector((1, 0, 0))),
        ("hand_L",      REST_WRIST_L,                   REST_HAND_L,                  "forearm_L",   Vector((1, 0, 0))),

        ("upper_arm_R", REST_SHOULDER_R,                REST_ELBOW_R,                 "spine_upper", Vector((1, 0, 0))),
        ("forearm_R",   REST_ELBOW_R,                   REST_WRIST_R,                 "upper_arm_R", Vector((1, 0, 0))),
        ("hand_R",      REST_WRIST_R,                   REST_HAND_R,                  "forearm_R",   Vector((1, 0, 0))),

        ("thigh_L",     Vector((0, +Y_HIP, Z_HIP)),     Vector((0, +Y_HIP, Z_KNEE)),  "pelvis",      Vector((1, 0, 0))),
        ("shin_L",      Vector((0, +Y_HIP, Z_KNEE)),    Vector((0, +Y_HIP, Z_ANKLE)), "thigh_L",     Vector((1, 0, 0))),
        ("foot_L",      Vector((0, +Y_HIP, Z_ANKLE)),   Vector((0.17, +Y_HIP, 0.025)),"shin_L",      Vector((0, 0, 1))),

        ("thigh_R",     Vector((0, -Y_HIP, Z_HIP)),     Vector((0, -Y_HIP, Z_KNEE)),  "pelvis",      Vector((1, 0, 0))),
        ("shin_R",      Vector((0, -Y_HIP, Z_KNEE)),    Vector((0, -Y_HIP, Z_ANKLE)), "thigh_R",     Vector((1, 0, 0))),
        ("foot_R",      Vector((0, -Y_HIP, Z_ANKLE)),   Vector((0.17, -Y_HIP, 0.025)),"shin_R",      Vector((0, 0, 1))),

        # Tunic skirt secondary swing bones
        ("skirt_F",     Vector((+0.11, 0.0, 0.99)),     Vector((+0.16, 0.0, 0.56)),   "pelvis",      Vector((1, 0, 0))),
        ("skirt_B",     Vector((-0.11, 0.0, 0.99)),     Vector((-0.16, 0.0, 0.56)),   "pelvis",      Vector((1, 0, 0))),
        ("skirt_L",     Vector((0.0, +0.14, 0.99)),     Vector((0.0, +0.20, 0.56)),   "pelvis",      Vector((1, 0, 0))),
        ("skirt_R",     Vector((0.0, -0.14, 0.99)),     Vector((0.0, -0.20, 0.56)),   "pelvis",      Vector((1, 0, 0))),

        # Props bones
        ("amphora",     Vector((0, 0, 0)),              Vector((0, 0, 0.50)),         "root",        Vector((1, 0, 0))),
        ("hammer",      REST_HAND_R,                    REST_HAND_R + Vector((0.35, 0, 0)), "hand_R", Vector((0, 0, 1))),
        ("tongs",       REST_HAND_L,                    REST_HAND_L + Vector((0.35, 0, 0)), "hand_L", Vector((0, 0, 1))),
    ]

    def make_bone_matrix(head, tail, x_hint):
        y_axis = (tail - head).normalized()
        # Orthogonalize x_hint against y_axis
        x_proj = x_hint - y_axis * x_hint.dot(y_axis)
        if x_proj.length < 1e-5:
            alt = Vector((0, 1, 0)) if abs(y_axis.y) < 0.9 else Vector((0, 0, 1))
            x_proj = alt - y_axis * alt.dot(y_axis)
        x_axis = x_proj.normalized()
        z_axis = x_axis.cross(y_axis).normalized()
        m = Matrix((
            (x_axis.x, y_axis.x, z_axis.x, head.x),
            (x_axis.y, y_axis.y, z_axis.y, head.y),
            (x_axis.z, y_axis.z, z_axis.z, head.z),
            (0.0,      0.0,      0.0,      1.0),
        ))
        return m

    eb_map = {}
    rest_mats = {}
    for bname, bhead, btail, parent_name, x_hint in BONE_DEFS:
        eb = arm_data.edit_bones.new(bname)
        eb.head = bhead
        eb.tail = btail
        eb.use_connect = False
        m_rest = make_bone_matrix(bhead, btail, x_hint)
        eb.matrix = m_rest
        if parent_name:
            eb.parent = eb_map[parent_name]
        eb_map[bname] = eb
        rest_mats[bname] = m_rest

    bpy.ops.object.mode_set(mode="OBJECT")

    def bind_to_rig(obj, weight_fn):
        """Attach object to WorkerRig with Dual-Quaternion Preserve-Volume LBS."""
        obj.parent = arm_obj
        mod = obj.modifiers.new("Armature", "ARMATURE")
        mod.object = arm_obj
        mod.use_deform_preserve_volume = True
        vg_cache = {}
        for v in obj.data.vertices:
            weights = weight_fn(v.co)
            total = sum(w for _, w in weights if w > 1e-5)
            if total <= 1e-6:
                weights = [("pelvis", 1.0)]
                total = 1.0
            for bname, w in weights:
                if w <= 1e-5:
                    continue
                if bname not in vg_cache:
                    vg_cache[bname] = obj.vertex_groups.new(name=bname)
                vg_cache[bname].add([v.index], w / total, "REPLACE")

    def smoothstep(edge0, edge1, x):
        if edge1 == edge0:
            return 0.0 if x < edge0 else 1.0
        t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
        return t * t * (3.0 - 2.0 * t)

    # -----------------------------------------------------------------------
    # 6. Build Anatomically Sculpted Heroic Bronze-Age Character Meshes
    # -----------------------------------------------------------------------

    # --- 6A. Sculpted Muscular Torso + Neck ---
    def build_torso():
        # Profile: (z, rx_front, rx_back, ry_half, x_off, pec_groove, spine_groove, trap_bump)
        slices = [
            (0.84, 0.115, 0.125, 0.155, -0.005, 0.000, 0.005, 0.0),
            (0.92, 0.118, 0.128, 0.168, -0.005, 0.000, 0.008, 0.0),
            (1.00, 0.110, 0.112, 0.152,  0.000, 0.000, 0.010, 0.0),
            (1.08, 0.108, 0.106, 0.148,  0.004, 0.002, 0.012, 0.0),
            (1.16, 0.118, 0.112, 0.164,  0.008, 0.005, 0.012, 0.0),
            (1.24, 0.132, 0.120, 0.188,  0.012, 0.011, 0.014, 0.0),
            (1.32, 0.138, 0.124, 0.212,  0.010, 0.013, 0.012, 0.0),
            (1.39, 0.122, 0.114, 0.218,  0.002, 0.006, 0.008, 0.012),
            (1.44, 0.092, 0.092, 0.155, -0.004, 0.002, 0.004, 0.016),
            (1.48, 0.068, 0.068, 0.078, -0.002, 0.000, 0.002, 0.005),
            (1.53, 0.062, 0.060, 0.064,  0.002, 0.000, 0.002, 0.000),
            (1.58, 0.060, 0.060, 0.062,  0.004, 0.000, 0.000, 0.000),
        ]
        n = 28
        rings = []
        for z, rxf, rxb, ry, xoff, pec, sp, trap in slices:
            ring = []
            for i in range(n):
                ang = 2.0 * math.pi * i / n
                ca = math.cos(ang)
                sa = math.sin(ang)
                rx = rxf if ca >= 0 else rxb
                # Anatomical chest/back furrow shaping
                if ca > 0:
                    # Slight sternum dip + rounded pectoral swells at ±35 deg
                    pec_swell = pec * math.sin(2.0 * ang) ** 2 - pec * 0.45 * (ca ** 6)
                    rx += pec_swell
                else:
                    # Spine furrow at back center + latissimus fullness
                    rx -= sp * ((-ca) ** 6)
                # Shoulder fullness on upper chest
                z_local = z + trap * (abs(sa) ** 1.5)
                x = xoff + rx * ca
                y = ry * sa
                ring.append(Vector((x, y, z_local)))
            rings.append(ring)
        bm = build_loft_bm(rings, closed_caps=(True, True))
        obj = create_mesh_obj("Worker_Torso", bm, mat_skin, subsurf_levels=1)

        def torso_weights(co):
            z = co.z
            if z < 0.98:
                t = smoothstep(0.88, 1.02, z)
                return [("pelvis", 1.0 - t), ("spine_lower", t)]
            elif z < 1.24:
                t = smoothstep(1.06, 1.26, z)
                return [("spine_lower", 1.0 - t), ("spine_upper", t)]
            elif z < 1.46:
                t = smoothstep(1.38, 1.50, z)
                return [("spine_upper", 1.0 - t), ("neck", t)]
            else:
                t = smoothstep(1.50, 1.57, z)
                return [("neck", 1.0 - t), ("head", t)]

        bind_to_rig(obj, torso_weights)
        return obj

    # --- 6B. Sculpted Mediterranean Head + Nose + Brow + Ears + Wavy Hair + Short Beard ---
    def build_head_and_hair():
        # Base sculpted cranium & jaw (UV-sphere deformed parametrically)
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=22, radius=1.0)
        head_center = Vector((0.008, 0.0, 1.638))
        for v in bm.verts:
            p = v.co.copy()
            # Base cranial proportions: taller Z, deeper X, narrower Y
            x = p.x * 0.106
            y = p.y * 0.086
            z = p.z * 0.116

            # Back cranium fullness
            if p.x < 0 and p.z > -0.15:
                x -= 0.014 * (-p.x) * max(0.0, 1.0 - abs(p.z - 0.25))
            # Jawline taper below cheek level (p.z < -0.15)
            if p.z < -0.10:
                t_jaw = smoothstep(-0.10, -0.92, p.z)
                y *= (1.0 - 0.36 * t_jaw)
                # Strong masculine chin projection
                if p.x > 0.2:
                    x += 0.015 * smoothstep(-0.55, -0.88, p.z) * smoothstep(0.2, 0.85, p.x)
                    # Slight square chin flattening
                    y *= (1.0 + 0.08 * smoothstep(-0.65, -0.95, p.z))
                if p.x < -0.1:
                    # Tuck under back of skull into neck
                    x += 0.022 * t_jaw * (-p.x)
            # Brow ridge protrusion
            brow = math.exp(-((p.z - 0.14) / 0.14) ** 2) * smoothstep(0.35, 0.90, p.x)
            x += 0.010 * brow
            # Subtle eye socket recess
            eye_y = abs(abs(p.y) - 0.38)
            eye_rec = math.exp(-((p.z - 0.02) / 0.11) ** 2) * math.exp(-(eye_y / 0.18) ** 2) * smoothstep(0.45, 0.85, p.x)
            x -= 0.011 * eye_rec
            # Cheekbone prominence
            cheek = math.exp(-((p.z + 0.14) / 0.16) ** 2) * math.exp(-((abs(p.y) - 0.56) / 0.22) ** 2) * smoothstep(0.15, 0.75, p.x)
            y += math.copysign(0.008 * cheek, p.y)
            x += 0.006 * cheek
            # Subtle lips / mouth mound
            mouth = math.exp(-((p.z + 0.44) / 0.12) ** 2) * math.exp(-(p.y / 0.32) ** 2) * smoothstep(0.55, 0.95, p.x)
            x += 0.009 * mouth

            v.co = head_center + Vector((x, y, z))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        head_obj = create_mesh_obj("Worker_Head", bm, mat_skin, subsurf_levels=1)

        # Sculpted Aquiline Mediterranean Nose
        nose_rings = []
        nose_prof = [
            # (z, x_front, x_back, half_y)
            (1.652, 0.114, 0.095, 0.012),
            (1.635, 0.124, 0.098, 0.013),
            (1.616, 0.132, 0.100, 0.016),
            (1.604, 0.128, 0.100, 0.019),
            (1.598, 0.114, 0.098, 0.014),
        ]
        for nz, xf, xb, hy in nose_prof:
            pts = []
            for i in range(12):
                a = 2.0 * math.pi * i / 12
                ca, sa = math.cos(a), math.sin(a)
                x = xf if ca >= 0 else xb
                # Rounded bridge front
                xm = 0.5 * (xf + xb) + 0.5 * (xf - xb) * ca
                pts.append(Vector((xm, hy * sa, nz)))
            nose_rings.append(pts)
        nose_bm = build_loft_bm(nose_rings, closed_caps=(True, True))
        nose_obj = create_mesh_obj("Worker_Nose", nose_bm, mat_skin, subsurf_levels=1)

        # Ears (Left & Right)
        ear_objs = []
        for side, sname in ((+1, "L"), (-1, "R")):
            ebm = bmesh.new()
            bmesh.ops.create_uvsphere(ebm, u_segments=12, v_segments=10, radius=1.0)
            for v in ebm.verts:
                v.co = Vector((
                    -0.008 + v.co.x * 0.018,
                    side * (0.084 + v.co.y * 0.011),
                    1.622 + v.co.z * 0.030,
                ))
            ear_objs.append(create_mesh_obj(f"Worker_Ear_{sname}", ebm, mat_skin, subsurf_levels=1))

        # Sculpted Eyes & Expressive Dark Eyebrows
        eye_bm = bmesh.new()
        for side in (+1, -1):
            # Dark eyeball/lash accent seated inside eye socket
            ret = bmesh.ops.create_uvsphere(eye_bm, u_segments=10, v_segments=8, radius=0.011)
            for v in ret["verts"]:
                v.co.x *= 0.85
                v.co += Vector((0.095, side * 0.031, 1.638))
            # Sculpted dark brow arch
            ret_b = bmesh.ops.create_uvsphere(eye_bm, u_segments=10, v_segments=8, radius=1.0)
            for v in ret_b["verts"]:
                lx, ly, lz = v.co.x, v.co.y, v.co.z
                v.co = Vector((
                    0.105 + lx * 0.009 - abs(ly) * 0.008,
                    side * (0.032 + ly * 0.022),
                    1.656 + lz * 0.0065 - (ly * 0.005),
                ))
        eye_obj = create_mesh_obj("Worker_EyesBrows", eye_bm, mat_eye_dark, subsurf_levels=1)

        # Stylized Wavy Mediterranean Hair (Multi-Lock Sculpted Volume!)
        hair_bm = bmesh.new()
        # Main sculpted hair cap covering crown, temples, and back
        ret = bmesh.ops.create_uvsphere(hair_bm, u_segments=26, v_segments=20, radius=1.0)
        for v in ret["verts"]:
            p = v.co.copy()
            # Keep upper & back hemisphere, tuck front hairline cleanly above forehead
            x = p.x * 0.118
            y = p.y * 0.098
            z = p.z * 0.116
            # Push hairline back on forehead so face stays completely open
            if p.x > 0.15 and p.z < 0.42:
                recede = smoothstep(0.42, -0.35, p.z) * smoothstep(0.15, 0.85, p.x)
                x -= 0.068 * recede
                z += 0.045 * recede
            # Sculpted wavy hair ridges across crown & sides
            wave = 0.0075 * math.sin(p.y * 14.0 + p.x * 6.0) * math.cos(p.z * 7.0)
            x += wave * (1.0 if p.x < 0.2 else 0.3)
            y += math.copysign(abs(wave) * 0.9, p.y)
            z += 0.006 * math.sin(p.x * 12.0 + p.y * 8.0)
            # Nape taper
            if p.z < -0.35 and p.x < 0:
                y *= 0.86
                z += 0.028 * smoothstep(-0.35, -0.95, p.z)
            v.co = Vector((-0.004, 0.0, 1.656)) + Vector((x, y, z))

        # Add 14 sculpted flowing hair locks around forehead, crown, temples, and nape
        lock_specs = [
            # (base_pos, tip_pos, rx, ry)
            ((0.065,  0.000, 1.752), ( 0.105,  0.010, 1.698), 0.026, 0.032),
            ((0.055,  0.042, 1.744), ( 0.095,  0.055, 1.682), 0.024, 0.026),
            ((0.055, -0.042, 1.744), ( 0.095, -0.055, 1.682), 0.024, 0.026),
            ((0.015,  0.075, 1.725), ( 0.042,  0.088, 1.648), 0.025, 0.022),
            ((0.015, -0.075, 1.725), ( 0.042, -0.088, 1.648), 0.025, 0.022),
            ((-0.035, 0.082, 1.710), (-0.028,  0.088, 1.612), 0.028, 0.022),
            ((-0.035,-0.082, 1.710), (-0.028, -0.088, 1.612), 0.028, 0.022),
            ((-0.075, 0.055, 1.690), (-0.088,  0.062, 1.568), 0.030, 0.026),
            ((-0.075,-0.055, 1.690), (-0.088, -0.062, 1.568), 0.030, 0.026),
            ((-0.090, 0.000, 1.685), (-0.096,  0.000, 1.555), 0.032, 0.034),
            ((0.000,  0.000, 1.762), (-0.065,  0.015, 1.748), 0.034, 0.042),
            ((0.010,  0.045, 1.750), (-0.058,  0.062, 1.725), 0.028, 0.030),
            ((0.010, -0.045, 1.750), (-0.058, -0.062, 1.725), 0.028, 0.030),
            ((-0.055, 0.000, 1.752), (-0.115,  0.000, 1.685), 0.030, 0.038),
        ]
        for p0, p1, rx, ry in lock_specs:
            v0, v1 = Vector(p0), Vector(p1)
            mid = 0.5 * (v0 + v1) + (0.5 * (v0 + v1) - Vector((0, 0, 1.65))).normalized() * 0.014
            ret_l = bmesh.ops.create_uvsphere(hair_bm, u_segments=10, v_segments=8, radius=1.0)
            axis = (v1 - v0)
            length = axis.length
            dir_v = axis.normalized()
            side_v = dir_v.cross(Vector((0, 0, 1)))
            if side_v.length < 1e-4:
                side_v = Vector((0, 1, 0))
            side_v.normalize()
            up_v = side_v.cross(dir_v).normalized()
            for v in ret_l["verts"]:
                t = (v.co.z + 1.0) * 0.5  # 0 at base, 1 at tip
                taper = math.sin(t * math.pi) ** 0.72 * (1.0 - 0.35 * t)
                center_pt = (1 - t) ** 2 * v0 + 2 * (1 - t) * t * mid + t ** 2 * v1
                v.co = center_pt + side_v * (v.co.x * rx * taper) + up_v * (v.co.y * ry * taper)

        # Short Groomed Mediterranean Beard & Mustache (hugging jawline cleanly)
        beard_specs = [
            # Chin beard volume
            (Vector((0.072,  0.000, 1.546)), Vector((0.048, 0.046, 0.038))),
            # Lower jaw left/right sides + sideburns
            (Vector((0.042,  0.048, 1.564)), Vector((0.048, 0.026, 0.034))),
            (Vector((0.042, -0.048, 1.564)), Vector((0.048, 0.026, 0.034))),
            (Vector((0.016,  0.068, 1.594)), Vector((0.028, 0.018, 0.036))),
            (Vector((0.016, -0.068, 1.594)), Vector((0.028, 0.018, 0.036))),
            # Mustache arches
            (Vector((0.104,  0.018, 1.588)), Vector((0.016, 0.024, 0.011))),
            (Vector((0.104, -0.018, 1.588)), Vector((0.016, 0.024, 0.011))),
        ]
        for bc, bscale in beard_specs:
            ret_bd = bmesh.ops.create_uvsphere(hair_bm, u_segments=12, v_segments=10, radius=1.0)
            for v in ret_bd["verts"]:
                p = v.co
                v.co = bc + Vector((p.x * bscale.x, p.y * bscale.y, p.z * bscale.z))

        bmesh.ops.recalc_face_normals(hair_bm, faces=hair_bm.faces)
        hair_obj = create_mesh_obj("Worker_HairBeard", hair_bm, mat_hair, subsurf_levels=1)

        head_weight = lambda co: [("head", 1.0)]
        for obj in [head_obj, nose_obj, eye_obj, hair_obj] + ear_objs:
            bind_to_rig(obj, head_weight)

    # --- 6C. Sculpted Continuous Muscular Arms (Deltoid -> Bicep -> Forearm -> Sculpted Hand) ---
    def build_arm(side):
        sname = "L" if side > 0 else "R"
        s0 = REST_SHOULDER_L if side > 0 else REST_SHOULDER_R
        e0 = REST_ELBOW_L if side > 0 else REST_ELBOW_R
        w0 = REST_WRIST_L if side > 0 else REST_WRIST_R
        h0 = REST_HAND_L if side > 0 else REST_HAND_R

        # Parameterized centerline from shoulder cap -> elbow -> wrist -> hand tip
        # (t_seg, seg_id, rx_frontback, ry_inout, x_shift)
        # seg_id: 0 = shoulder->elbow, 1 = elbow->wrist, 2 = wrist->hand
        stations = [
            (0, -0.14, 0.056, 0.050,  0.000),  # deltoid top cap
            (0,  0.00, 0.064, 0.058,  0.002),  # deltoid swell
            (0,  0.22, 0.056, 0.052,  0.004),  # upper bicep
            (0,  0.48, 0.055, 0.048,  0.006),  # bicep peak
            (0,  0.76, 0.048, 0.043,  0.002),  # lower bicep taper
            (0,  0.96, 0.044, 0.040, -0.002),  # elbow joint
            (1,  0.14, 0.048, 0.043,  0.004),  # brachioradialis bulge
            (1,  0.36, 0.046, 0.041,  0.003),  # mid forearm
            (1,  0.66, 0.038, 0.034,  0.001),  # lower forearm
            (1,  0.95, 0.032, 0.028,  0.000),  # slim wrist
            (2,  0.20, 0.044, 0.025,  0.005),  # palm base
            (2,  0.55, 0.048, 0.023,  0.008),  # knuckles
            (2,  0.92, 0.042, 0.019,  0.010),  # curled fingers
            (2,  1.22, 0.030, 0.015,  0.006),  # fingertips
        ]
        n = 18
        rings = []
        for seg, t, rx, ry, xsh in stations:
            if seg == 0:
                c = s0.lerp(e0, t)
            elif seg == 1:
                c = e0.lerp(w0, t)
            else:
                c = w0.lerp(h0, t)
            ring = []
            for i in range(n):
                a = 2.0 * math.pi * i / n
                ca, sa = math.cos(a), math.sin(a)
                ring.append(Vector((c.x + xsh + rx * ca, c.y + ry * sa, c.z)))
            rings.append(ring)
        bm = build_loft_bm(rings, closed_caps=(True, True))

        # Sculpted Thumb attached smoothly to palm
        thumb_rings = []
        tb = w0.lerp(h0, 0.30) + Vector((0.036, -side * 0.016, 0.005))
        tt = w0.lerp(h0, 0.78) + Vector((0.056, -side * 0.022, -0.010))
        for k, rad in enumerate((0.016, 0.014, 0.012, 0.009)):
            tk = k / 3.0
            tc = tb.lerp(tt, tk)
            pts = []
            for i in range(10):
                a = 2.0 * math.pi * i / 10
                pts.append(Vector((tc.x + rad * math.cos(a), tc.y + rad * math.sin(a), tc.z)))
            thumb_rings.append(pts)
        tbm = build_loft_bm(thumb_rings, closed_caps=(True, True))
        # Merge thumb into arm bm
        tmp_mesh = bpy.data.meshes.new("_tmp_thumb")
        tbm.to_mesh(tmp_mesh)
        tbm.free()
        bm.from_mesh(tmp_mesh)
        bpy.data.meshes.remove(tmp_mesh)

        obj = create_mesh_obj(f"Worker_Arm_{sname}", bm, mat_skin, subsurf_levels=1)

        def arm_weights(co):
            z = co.z
            u_name = f"upper_arm_{sname}"
            f_name = f"forearm_{sname}"
            h_name = f"hand_{sname}"
            if z > s0.z - 0.02:
                t = smoothstep(s0.z + 0.04, s0.z - 0.06, z)
                return [("spine_upper", 1.0 - t), (u_name, t)]
            elif z > e0.z - 0.04:
                t = smoothstep(e0.z + 0.045, e0.z - 0.045, z)
                return [(u_name, 1.0 - t), (f_name, t)]
            elif z > w0.z - 0.025:
                t = smoothstep(w0.z + 0.03, w0.z - 0.025, z)
                return [(f_name, 1.0 - t), (h_name, t)]
            else:
                return [(h_name, 1.0)]

        bind_to_rig(obj, arm_weights)

    # --- 6D. Sculpted Muscular Legs + Anatomical Feet + Strapped Leather Sandals ---
    def build_leg_and_sandal(side):
        sname = "L" if side > 0 else "R"
        cy = side * Y_HIP

        # Muscular leg loft: upper thigh -> quad sweep -> knee -> gastrocnemius calf -> Achilles -> ankle -> heel
        leg_slices = [
            # (z, rx_front, rx_back, ry_half, x_off, calf_sculpt)
            (0.95, 0.088, 0.094, 0.086, -0.004, 0.0),
            (0.86, 0.088, 0.090, 0.084,  0.002, 0.0),
            (0.74, 0.082, 0.078, 0.076,  0.005, 0.0),
            (0.62, 0.070, 0.066, 0.064,  0.006, 0.0),
            (0.51, 0.058, 0.056, 0.055,  0.008, 0.0),   # knee patella
            (0.42, 0.056, 0.066, 0.058, -0.002, 0.010), # upper calf
            (0.34, 0.054, 0.072, 0.062, -0.006, 0.015), # muscular gastrocnemius peak
            (0.24, 0.046, 0.054, 0.048, -0.004, 0.006), # lower calf taper
            (0.14, 0.040, 0.042, 0.038, -0.002, 0.0),   # Achilles/ankle taper
            (0.085,0.042, 0.044, 0.039,  0.000, 0.0),   # ankle malleoli
            (0.038,0.048, 0.050, 0.040,  0.005, 0.0),   # heel base
        ]
        n = 20
        rings = []
        for z, rxf, rxb, ry, xoff, calf in leg_slices:
            ring = []
            for i in range(n):
                a = 2.0 * math.pi * i / n
                ca, sa = math.cos(a), math.sin(a)
                rx = rxf if ca >= 0 else rxb
                # Subtle calf definition on posterior-lateral aspect
                if ca < 0:
                    rx += calf * ((-ca) ** 2)
                ring.append(Vector((xoff + rx * ca, cy + ry * sa, z)))
            rings.append(ring)
        bm = build_loft_bm(rings, closed_caps=(True, True))

        # Sculpted Anatomical Foot (heel at x=-0.055, toes at x=+0.195, bottom at z=0.018 above sandal sole)
        foot_slices = [
            # (x, z_bot, z_top, half_y)
            (-0.055, 0.022, 0.065, 0.034),
            (-0.010, 0.018, 0.088, 0.040),
            ( 0.045, 0.018, 0.076, 0.042),
            ( 0.105, 0.018, 0.058, 0.046),
            ( 0.155, 0.018, 0.046, 0.045),
            ( 0.192, 0.020, 0.036, 0.034),
        ]
        f_rings = []
        for fx, zb, zt, hy in foot_slices:
            zc = 0.5 * (zb + zt)
            hz = 0.5 * (zt - zb)
            pts = []
            for i in range(16):
                a = 2.0 * math.pi * i / 16
                ca, sa = math.cos(a), math.sin(a)
                # Flatten sole bottom cleanly
                zz = zc + hz * sa
                if sa < 0:
                    zz = zb + (zz - zb) * 0.35
                pts.append(Vector((fx, cy + hy * ca, zz)))
            f_rings.append(pts)
        fbm = build_loft_bm(f_rings, closed_caps=(True, True))
        tmp_f = bpy.data.meshes.new("_tmp_foot")
        fbm.to_mesh(tmp_f)
        fbm.free()
        bm.from_mesh(tmp_f)
        bpy.data.meshes.remove(tmp_f)

        leg_obj = create_mesh_obj(f"Worker_Leg_{sname}", bm, mat_skin, subsurf_levels=1)

        def leg_weights(co):
            z = co.z
            t_name = f"thigh_{sname}"
            s_name = f"shin_{sname}"
            f_name = f"foot_{sname}"
            if z > Z_KNEE + 0.05:
                return [(t_name, 1.0)]
            elif z > Z_KNEE - 0.05:
                t = smoothstep(Z_KNEE + 0.05, Z_KNEE - 0.05, z)
                return [(t_name, 1.0 - t), (s_name, t)]
            elif z > Z_ANKLE + 0.035:
                return [(s_name, 1.0)]
            elif z > Z_ANKLE - 0.025 and co.x < 0.06:
                t = smoothstep(Z_ANKLE + 0.035, Z_ANKLE - 0.025, z)
                return [(s_name, 1.0 - t), (f_name, t)]
            else:
                return [(f_name, 1.0)]

        bind_to_rig(leg_obj, leg_weights)

        # --- Strapped Dark-Walnut Leather Sandal (Bottom strictly at Z = 0.000!) ---
        sbm = bmesh.new()
        # 1. Thick leather sandal sole (Z = 0.000 to Z = 0.019)
        sole_outline = [
            (-0.062, 0.037),
            (-0.015, 0.043),
            ( 0.050, 0.044),
            ( 0.115, 0.050),
            ( 0.168, 0.049),
            ( 0.204, 0.034),
        ]
        sole_rings = []
        for fx, hy in sole_outline:
            pts = []
            for i in range(14):
                a = 2.0 * math.pi * i / 14
                ca, sa = math.cos(a), math.sin(a)
                zz = 0.0095 + 0.0095 * sa
                pts.append(Vector((fx, cy + hy * ca, zz)))
            sole_rings.append(pts)
        sole_sub = build_loft_bm(sole_rings, closed_caps=(True, True))
        tmp_s = bpy.data.meshes.new("_tmp_sole")
        sole_sub.to_mesh(tmp_s)
        sole_sub.free()
        sbm.from_mesh(tmp_s)
        bpy.data.meshes.remove(tmp_s)

        # 2. Forefoot, Instep & Ankle Leather Straps (sculpted rings hugging the foot!)
        strap_specs = [
            # Forefoot strap (x=0.13)
            (0.132, 0.016, 0.056, 0.049, 0.016),
            # Mid-instep strap (x=0.065)
            (0.065, 0.016, 0.075, 0.047, 0.015),
        ]
        for sx, zb, zt, hy, width_x in strap_specs:
            # Arch over top of foot
            strap_rings = []
            for k in range(11):
                ang = math.pi * k / 10.0  # 0 (right sole edge) -> pi (left sole edge)
                py = cy + hy * math.cos(ang)
                pz = zb + (zt - zb) * math.sin(ang) ** 0.78
                ring_p = []
                for j in range(8):
                    b = 2.0 * math.pi * j / 8
                    dx = width_x * 0.5 * math.cos(b)
                    dr = 0.0055 * math.sin(b)
                    ring_p.append(Vector((sx + dx, py + dr * math.cos(ang), pz + dr * math.sin(ang))))
                strap_rings.append(ring_p)
            sub_st = build_loft_bm(strap_rings, closed_caps=(True, True))
            tmp_st = bpy.data.meshes.new("_tmp_st")
            sub_st.to_mesh(tmp_st)
            sub_st.free()
            sbm.from_mesh(tmp_st)
            bpy.data.meshes.remove(tmp_st)

        # Ankle wrap leather strap (around Z = 0.115)
        ank_rings = []
        for kz, rz in ((0.102, 0.045), (0.124, 0.044)):
            pts = []
            for i in range(16):
                a = 2.0 * math.pi * i / 16
                pts.append(Vector((rz * math.cos(a), cy + (rz - 0.003) * math.sin(a), kz)))
            ank_rings.append(pts)
        # Make ankle strap a closed ring tube
        abm = bmesh.new()
        r_outer = [abm.verts.new(Vector((0.046 * math.cos(2*math.pi*i/16), cy + 0.043 * math.sin(2*math.pi*i/16), 0.102))) for i in range(16)]
        r_top = [abm.verts.new(Vector((0.045 * math.cos(2*math.pi*i/16), cy + 0.042 * math.sin(2*math.pi*i/16), 0.125))) for i in range(16)]
        r_in_t = [abm.verts.new(Vector((0.036 * math.cos(2*math.pi*i/16), cy + 0.034 * math.sin(2*math.pi*i/16), 0.125))) for i in range(16)]
        r_in_b = [abm.verts.new(Vector((0.037 * math.cos(2*math.pi*i/16), cy + 0.035 * math.sin(2*math.pi*i/16), 0.102))) for i in range(16)]
        for i in range(16):
            ni = (i + 1) % 16
            abm.faces.new((r_outer[i], r_outer[ni], r_top[ni], r_top[i]))
            abm.faces.new((r_top[i], r_top[ni], r_in_t[ni], r_in_t[i]))
            abm.faces.new((r_in_t[i], r_in_t[ni], r_in_b[ni], r_in_b[i]))
            abm.faces.new((r_in_b[i], r_in_b[ni], r_outer[ni], r_outer[i]))
        bmesh.ops.recalc_face_normals(abm, faces=abm.faces)
        tmp_a = bpy.data.meshes.new("_tmp_ank")
        abm.to_mesh(tmp_a)
        abm.free()
        sbm.from_mesh(tmp_a)
        bpy.data.meshes.remove(tmp_a)

        sandal_obj = create_mesh_obj(f"Worker_Sandal_{sname}", sbm, mat_leather, subsurf_levels=1)

        def sandal_weights(co):
            if co.z > 0.095:
                return [(f"shin_{sname}", 0.75), (f"foot_{sname}", 0.25)]
            return [(f"foot_{sname}", 1.0)]

        bind_to_rig(sandal_obj, sandal_weights)

    # --- 6E. Pleated Bronze-Age Linen Tunic (Bodice + Short Sleeves + Flowing Draped Skirt) ---
    def build_tunic_and_belt():
        # 1. Upper Tunic Bodice (Z = 1.03 to Z = 1.445, open Mediterranean V-neck collar!)
        bodice_slices = [
            # (z, rxf, rxb, ry, xoff, pleat_amp)
            (1.03, 0.124, 0.124, 0.168,  0.002, 0.007),
            (1.09, 0.132, 0.126, 0.175,  0.006, 0.009),  # bloused above belt!
            (1.17, 0.136, 0.128, 0.184,  0.008, 0.007),
            (1.26, 0.148, 0.134, 0.206,  0.011, 0.006),
            (1.35, 0.150, 0.136, 0.228,  0.008, 0.005),
            (1.425,0.122, 0.118, 0.215,  0.000, 0.004),
            (1.455,0.088, 0.092, 0.140, -0.004, 0.002),  # collar rim
        ]
        n_b = 36
        b_rings = []
        for idx, (z, rxf, rxb, ry, xoff, pamp) in enumerate(bodice_slices):
            ring = []
            for i in range(n_b):
                a = 2.0 * math.pi * i / n_b
                ca, sa = math.cos(a), math.sin(a)
                rx = rxf if ca >= 0 else rxb
                pleat = pamp * (math.sin(9.0 * a + 0.4) + 0.45 * math.sin(15.0 * a))
                # Carve V-neck dip at front collar on top 2 rings
                zz = z
                if idx >= len(bodice_slices) - 2 and ca > 0.35:
                    v_dip = 0.068 * ((ca - 0.35) / 0.65) ** 1.5 * (1.0 if idx == len(bodice_slices) - 1 else 0.45)
                    zz -= v_dip
                ring.append(Vector((xoff + (rx + pleat) * ca, (ry + pleat) * sa, zz)))
            b_rings.append(ring)
        bbm = build_loft_bm(b_rings, closed_caps=(False, False))
        bodice_obj = create_mesh_obj("Worker_TunicBodice", bbm, mat_tunic, subsurf_levels=1)
        sol_b = bodice_obj.modifiers.new("Solidify", "SOLIDIFY")
        sol_b.thickness = 0.009
        sol_b.offset = 1.0

        def bodice_weights(co):
            z = co.z
            if z < 1.18:
                t = smoothstep(1.04, 1.22, z)
                return [("pelvis", 0.35 * (1.0 - t)), ("spine_lower", 0.65 + 0.35 * t)]
            else:
                t = smoothstep(1.16, 1.32, z)
                return [("spine_lower", 1.0 - t), ("spine_upper", t)]

        bind_to_rig(bodice_obj, bodice_weights)

        # 2. Draped Short Linen Sleeves (Left & Right, covering shoulder & upper bicep)
        for side, sname in ((+1, "L"), (-1, "R")):
            s0 = REST_SHOULDER_L if side > 0 else REST_SHOULDER_R
            e0 = REST_ELBOW_L if side > 0 else REST_ELBOW_R
            sl_stations = [
                (-0.08, 0.080, 0.072, 0.004),
                ( 0.08, 0.082, 0.076, 0.006),
                ( 0.28, 0.076, 0.070, 0.007),
                ( 0.50, 0.078, 0.074, 0.009),  # slight flared draped cuff
            ]
            sl_rings = []
            for t, rx, ry, pamp in sl_stations:
                c = s0.lerp(e0, t)
                pts = []
                for i in range(20):
                    a = 2.0 * math.pi * i / 20
                    dr = pamp * math.sin(6.0 * a + side * 0.5)
                    pts.append(Vector((c.x + (rx + dr) * math.cos(a), c.y + (ry + dr) * math.sin(a), c.z)))
                sl_rings.append(pts)
            sl_bm = build_loft_bm(sl_rings, closed_caps=(True, False))
            sl_obj = create_mesh_obj(f"Worker_Sleeve_{sname}", sl_bm, mat_tunic, subsurf_levels=1)
            sol_s = sl_obj.modifiers.new("Solidify", "SOLIDIFY")
            sol_s.thickness = 0.008
            sol_s.offset = 1.0

            def sl_weights(co, _s0=s0, _sname=sname):
                t = smoothstep(_s0.z + 0.03, _s0.z - 0.07, co.z)
                return [("spine_upper", 1.0 - t), (f"upper_arm_{_sname}", t)]

            bind_to_rig(sl_obj, sl_weights)

        # 3. Draped Pleated Knee-Length Tunic Skirt (Z = 1.04 down to Z = 0.54, rich pleats!)
        n_sk = 48
        sk_levels = 12
        sk_rings = []
        for lv in range(sk_levels):
            f = lv / (sk_levels - 1)  # 0 at belt waist (1.04), 1 at flared hem (0.54)
            z = 1.04 - f * 0.50
            # Generous flared silhouette with extra forward fullness so deep squats NEVER clip thighs!
            rx_front = 0.138 + 0.145 * (f ** 0.85)
            rx_back  = 0.128 + 0.125 * (f ** 0.92)
            ry_base  = 0.172 + 0.095 * (f ** 0.95)
            pleat_depth = 0.006 + 0.020 * (f ** 1.1)
            ring = []
            for i in range(n_sk):
                a = 2.0 * math.pi * i / n_sk
                ca, sa = math.cos(a), math.sin(a)
                rx_base = rx_front if ca >= 0 else rx_back
                # Organic asymmetric Bronze-Age linen pleats (deep vertical folds!)
                pleat = pleat_depth * (
                    0.62 * math.sin(10.0 * a + 0.35)
                    + 0.28 * math.sin(16.0 * a - 0.8)
                    + 0.14 * math.cos(5.0 * a + 1.1)
                )
                # Subtle organic hem wave
                z_hem = z + 0.010 * f * math.sin(10.0 * a + 0.35)
                x = (rx_base + pleat) * ca
                y = (ry_base + pleat) * sa
                ring.append(Vector((x, y, z_hem)))
            sk_rings.append(ring)

        sk_bm = build_loft_bm(sk_rings, closed_caps=(False, False))
        skirt_obj = create_mesh_obj("Worker_TunicSkirt", sk_bm, mat_tunic, subsurf_levels=1)
        sol_sk = skirt_obj.modifiers.new("Solidify", "SOLIDIFY")
        sol_sk.thickness = 0.009
        sol_sk.offset = 1.0

        # Decorative woven terracotta border band along bottom hem of tunic skirt!
        trim_rings = [
            [Vector((p.x * 1.015, p.y * 1.015, p.z + 0.026)) for p in sk_rings[-2]],
            [Vector((p.x * 1.018, p.y * 1.018, p.z + 0.002)) for p in sk_rings[-1]],
        ]
        tr_bm = build_loft_bm(trim_rings, closed_caps=(False, False))
        trim_obj = create_mesh_obj("Worker_TunicHemTrim", tr_bm, mat_tunic_trim, subsurf_levels=1)
        sol_tr = trim_obj.modifiers.new("Solidify", "SOLIDIFY")
        sol_tr.thickness = 0.005
        sol_tr.offset = 1.0

        def skirt_weights(co):
            # f = 0 at waist (1.04), 1 at hem (0.54)
            f = smoothstep(1.04, 0.56, co.z)
            # Pelvis anchors top waist; thighs + skirt_F drive generous knee clearance in deep squats!
            w_pelvis = (1.0 - f) ** 1.55 * 0.88 + 0.06
            # Left/right split smoothly across y = 0
            lr = smoothstep(-0.070, 0.070, co.y)  # 0 on R, 1 on L
            front_boost = 1.0 + 0.35 * smoothstep(0.0, 0.14, co.x)
            w_thigh_L = f * 0.72 * front_boost * lr
            w_thigh_R = f * 0.72 * front_boost * (1.0 - lr)
            # Directional secondary swing bones for flowing cloth lag
            w_sk_F = f * 0.42 * max(0.0, smoothstep(-0.03, 0.14, co.x))
            w_sk_B = f * 0.34 * max(0.0, smoothstep(0.04, -0.14, co.x))
            w_sk_L = f * 0.22 * max(0.0, smoothstep(0.02, 0.18, co.y))
            w_sk_R = f * 0.22 * max(0.0, smoothstep(-0.02, -0.18, co.y))
            return [
                ("pelvis", w_pelvis),
                ("thigh_L", w_thigh_L),
                ("thigh_R", w_thigh_R),
                ("skirt_F", w_sk_F),
                ("skirt_B", w_sk_B),
                ("skirt_L", w_sk_L),
                ("skirt_R", w_sk_R),
            ]

        bind_to_rig(skirt_obj, skirt_weights)
        bind_to_rig(trim_obj, skirt_weights)

        # 4. Dark Walnut Leather Waist Belt + Bronze Buckle + Hip Side Pouch
        belt_rings = []
        for bz, rx, ry in ((1.012, 0.136, 0.178), (1.045, 0.142, 0.182), (1.078, 0.136, 0.178)):
            pts = []
            for i in range(32):
                a = 2.0 * math.pi * i / 32
                pts.append(Vector((rx * math.cos(a), ry * math.sin(a), bz)))
            belt_rings.append(pts)
        belt_bm = build_loft_bm(belt_rings, closed_caps=(False, False))
        belt_obj = create_mesh_obj("Worker_Belt", belt_bm, mat_leather, subsurf_levels=1)
        sol_belt = belt_obj.modifiers.new("Solidify", "SOLIDIFY")
        sol_belt.thickness = 0.016
        sol_belt.offset = 1.0
        bind_to_rig(belt_obj, lambda co: [("pelvis", 0.65), ("spine_lower", 0.35)])

        # Hammered Bronze Belt Buckle at front (+X)
        bk_bm = bmesh.new()
        bmesh.ops.create_cube(bk_bm, size=1.0)
        for v in bk_bm.verts:
            v.co = Vector((0.150 + v.co.x * 0.018, v.co.y * 0.068, 1.045 + v.co.z * 0.060))
        bmesh.ops.bevel(bk_bm, geom=bk_bm.edges[:], offset=0.006, segments=2, affect="EDGES")
        buckle_obj = create_mesh_obj("Worker_Buckle", bk_bm, mat_bronze, subsurf_levels=1)
        bind_to_rig(buckle_obj, lambda co: [("pelvis", 0.65), ("spine_lower", 0.35)])

        # Sculpted Leather Side Pouch hanging at right hip (-Y)
        pbm = bmesh.new()
        bmesh.ops.create_uvsphere(pbm, u_segments=14, v_segments=12, radius=1.0)
        for v in pbm.verts:
            p = v.co
            # Flattened hanging saddlebag pouch shape
            sx = 0.056 * (1.0 + 0.18 * max(0.0, -p.z))
            sy = 0.028 * (1.0 + 0.15 * max(0.0, -p.z))
            sz = 0.068
            v.co = Vector((-0.025 + p.x * sx, -0.188 + p.y * sy, 0.965 + p.z * sz))
        pouch_obj = create_mesh_obj("Worker_Pouch", pbm, mat_leather, subsurf_levels=1)
        bind_to_rig(pouch_obj, lambda co: [("pelvis", 0.85), ("thigh_R", 0.15)])

    # -----------------------------------------------------------------------
    # 7. Build Heroic Props: Terracotta Amphora, Hammer, Tongs, Stone Anvil + Glowing Ingot
    # -----------------------------------------------------------------------
    def build_amphora():
        """
        Two-handled curved Bronze-Age Mediterranean terracotta amphora.
        Local origin at bottom foot tip (Z = 0.0), height = 0.64 m along +Z,
        handles positioned in the Y-Z plane (at +Y and -Y) so gripping both handles is natural!
        """
        # Lathe profile: (z, radius) — heroic Bronze-Age transport amphora matching Starfire dock props!
        sc = 1.15
        prof = [
            (0.000 * sc, 0.030 * sc),
            (0.024 * sc, 0.045 * sc),
            (0.055 * sc, 0.062 * sc),
            (0.115 * sc, 0.104 * sc),
            (0.195 * sc, 0.150 * sc),
            (0.275 * sc, 0.168 * sc),  # generous classic belly
            (0.345 * sc, 0.154 * sc),
            (0.405 * sc, 0.112 * sc),
            (0.445 * sc, 0.068 * sc),
            (0.500 * sc, 0.061 * sc),
            (0.532 * sc, 0.076 * sc),
            (0.556 * sc, 0.088 * sc),  # rolled rim
            (0.562 * sc, 0.076 * sc),
            (0.545 * sc, 0.058 * sc),
            (0.470 * sc, 0.046 * sc),
        ]
        n = 28
        rings = []
        for z, r in prof:
            pts = [Vector((r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), z)) for i in range(n)]
            rings.append(pts)
        bm = build_loft_bm(rings, closed_caps=(True, True))
        mesh = bpy.data.meshes.new("Prop_Amphora")
        bm.normal_update()
        bm.to_mesh(mesh)
        bm.free()
        for p in mesh.polygons:
            p.use_smooth = True
        amp_obj = bpy.data.objects.new("Prop_Amphora", mesh)
        scene.collection.objects.link(amp_obj)
        amp_obj.data.materials.append(mat_terracotta)
        amp_obj.data.materials.append(mat_terracotta_dark)
        for poly in amp_obj.data.polygons:
            if poly.center.z > 0.45 * sc and math.hypot(poly.center.x, poly.center.y) < 0.060 * sc:
                poly.material_index = 1

        # Two graceful curved loop handles (at +Y and -Y!)
        hbm = bmesh.new()
        for side in (+1, -1):
            p0 = Vector((0.0, side * 0.120 * sc, 0.378 * sc))
            p1 = Vector((0.0, side * 0.184 * sc, 0.425 * sc))
            p2 = Vector((0.0, side * 0.168 * sc, 0.518 * sc))
            p3 = Vector((0.0, side * 0.060 * sc, 0.516 * sc))
            h_rings = []
            steps = 14
            for k in range(steps + 1):
                t = k / steps
                pt = (1-t)**3*p0 + 3*(1-t)**2*t*p1 + 3*(1-t)*t**2*p2 + t**3*p3
                dp = 3*(1-t)**2*(p1-p0) + 6*(1-t)*t*(p2-p1) + 3*t**2*(p3-p2)
                tang = dp.normalized()
                n_x = Vector((1, 0, 0))
                n_r = tang.cross(n_x).normalized()
                ring = []
                for j in range(10):
                    a = 2.0 * math.pi * j / 10
                    ring.append(pt + n_x * (0.017 * math.cos(a)) + n_r * (0.012 * math.sin(a)))
                h_rings.append(ring)
            sub_h = build_loft_bm(h_rings, closed_caps=(True, True))
            tmp_h = bpy.data.meshes.new("_tmp_h")
            sub_h.to_mesh(tmp_h)
            sub_h.free()
            hbm.from_mesh(tmp_h)
            bpy.data.meshes.remove(tmp_h)

        handles_obj = create_mesh_obj("Prop_AmphoraHandles", hbm, mat_terracotta, subsurf_levels=1)
        mod_a = amp_obj.modifiers.new("Subsurf", "SUBSURF")
        mod_a.levels = 1
        mod_a.render_levels = 1

        for o in (amp_obj, handles_obj):
            bind_to_rig(o, lambda co: [("amphora", 1.0)])
        return [amp_obj, handles_obj]

    def build_smith_props():
        """
        Blacksmith hammer (attached to `hammer` bone), forging tongs (attached to `tongs` bone),
        stone pedestal + iron anvil + glowing hot bronze ingot + spark burst (world props).
        """
        smith_objs = []

        # 1. Heavy Bronze-Age Smithing Hammer (aligned along bone local +Y = REST_HAND_R -> +X)
        hb = REST_HAND_R
        h_rings = []
        for dx, rx, rz in ((-0.09, 0.018, 0.022), (0.00, 0.016, 0.020), (0.17, 0.015, 0.019), (0.31, 0.018, 0.023)):
            pts = [hb + Vector((dx, rx * math.cos(2*math.pi*i/12), rz * math.sin(2*math.pi*i/12))) for i in range(12)]
            h_rings.append(pts)
        h_bm = build_loft_bm(h_rings, closed_caps=(True, True))
        hammer_handle = create_mesh_obj("Prop_HammerHandle", h_bm, mat_wood, subsurf_levels=1)

        # Heavy Beveled Iron Hammer Head at end of handle (x = +0.30, striking face down -Z, cross-peen +Z)
        head_bm = bmesh.new()
        bmesh.ops.create_cube(head_bm, size=1.0)
        for v in head_bm.verts:
            p = v.co
            sx = 0.088 * (0.65 if p.z > 0 else 1.0)
            sy = 0.072 * (0.85 if p.z > 0 else 1.0)
            sz = 0.162
            v.co = hb + Vector((0.30 + p.x * sx, p.y * sy, p.z * sz))
        bmesh.ops.bevel(head_bm, geom=head_bm.edges[:], offset=0.010, segments=2, affect="EDGES")
        hammer_head = create_mesh_obj("Prop_HammerHead", head_bm, mat_iron, subsurf_levels=1)

        for o in (hammer_handle, hammer_head):
            bind_to_rig(o, lambda co: [("hammer", 1.0)])
            smith_objs.append(o)

        # 2. Iron Forging Tongs (in left hand, extending along +X from REST_HAND_L)
        tb = REST_HAND_L
        tbm = bmesh.new()
        for jaw_s in (+1, -1):
            pts_c = [
                tb + Vector((-0.06, jaw_s * 0.016, 0.0)),
                tb + Vector(( 0.14, jaw_s * 0.012, 0.0)),
                tb + Vector(( 0.28, jaw_s * 0.005, 0.0)),
                tb + Vector(( 0.36, jaw_s * 0.022, 0.0)),
                tb + Vector(( 0.43, jaw_s * 0.014, 0.0)),
            ]
            t_rings = []
            for p in pts_c:
                t_rings.append([p + Vector((0, 0.007 * math.cos(2*math.pi*i/8), 0.007 * math.sin(2*math.pi*i/8))) for i in range(8)])
            sub_t = build_loft_bm(t_rings, closed_caps=(True, True))
            tmp_t = bpy.data.meshes.new("_tmp_tongs")
            sub_t.to_mesh(tmp_t)
            sub_t.free()
            tbm.from_mesh(tmp_t)
            bpy.data.meshes.remove(tmp_t)
        tongs_obj = create_mesh_obj("Prop_Tongs", tbm, mat_iron, subsurf_levels=1)
        bind_to_rig(tongs_obj, lambda co: [("tongs", 1.0)])
        smith_objs.append(tongs_obj)

        # 3. Stone Pedestal + Mounted Wrought-Iron Anvil + Glowing Bronze Ingot
        ANVIL_X = 0.54
        ANVIL_Y = -0.02

        st_prof = [
            (0.000, 0.23, 0.21),
            (0.050, 0.22, 0.20),
            (0.320, 0.20, 0.185),
            (0.580, 0.19, 0.175),
            (0.620, 0.18, 0.165),
        ]
        st_rings = []
        for sz, rx, ry in st_prof:
            pts = []
            for i in range(16):
                a = 2.0 * math.pi * i / 16
                ca, sa = math.cos(a), math.sin(a)
                sx = math.copysign(abs(ca) ** 0.55, ca) * rx
                sy = math.copysign(abs(sa) ** 0.55, sa) * ry
                pts.append(Vector((ANVIL_X + sx, ANVIL_Y + sy, sz)))
            st_rings.append(pts)
        st_bm = build_loft_bm(st_rings, closed_caps=(True, True))
        stone_obj = create_mesh_obj("Prop_AnvilStone", st_bm, mat_stone, subsurf_levels=1)
        smith_objs.append(stone_obj)

        av_prof = [
            (0.615, -0.17,  0.17, 0.115),
            (0.660, -0.14,  0.14, 0.095),
            (0.730, -0.09,  0.09, 0.068),
            (0.790, -0.17,  0.15, 0.088),
            (0.855, -0.22,  0.18, 0.096),
        ]
        av_rings = []
        for az, xmin, xmax, hy in av_prof:
            xc = 0.5 * (xmin + xmax)
            hx = 0.5 * (xmax - xmin)
            pts = []
            for i in range(16):
                a = 2.0 * math.pi * i / 16
                ca, sa = math.cos(a), math.sin(a)
                sx = math.copysign(abs(ca) ** 0.50, ca) * hx
                sy = math.copysign(abs(sa) ** 0.50, sa) * hy
                pts.append(Vector((ANVIL_X + xc + sx, ANVIL_Y + sy, az)))
            av_rings.append(pts)
        av_bm = build_loft_bm(av_rings, closed_caps=(True, True))

        horn_rings = []
        for k, (dx, rx, ry, dz) in enumerate(((0.16, 0.055, 0.068, 0.822), (0.26, 0.036, 0.044, 0.828), (0.36, 0.012, 0.015, 0.834))):
            horn_rings.append([Vector((ANVIL_X + dx, ANVIL_Y + ry * math.cos(2*math.pi*i/12), dz + rx * math.sin(2*math.pi*i/12))) for i in range(12)])
        h_av = build_loft_bm(horn_rings, closed_caps=(True, True))
        tmp_hn = bpy.data.meshes.new("_tmp_horn")
        h_av.to_mesh(tmp_hn)
        h_av.free()
        av_bm.from_mesh(tmp_hn)
        bpy.data.meshes.remove(tmp_hn)

        anvil_obj = create_mesh_obj("Prop_AnvilIron", av_bm, mat_iron, subsurf_levels=1)
        smith_objs.append(anvil_obj)

        ing_bm = bmesh.new()
        bmesh.ops.create_cube(ing_bm, size=1.0)
        for v in ing_bm.verts:
            p = v.co
            v.co = Vector((ANVIL_X - 0.02 + p.x * 0.145, ANVIL_Y + p.y * 0.068, 0.878 + p.z * 0.044))
        bmesh.ops.bevel(ing_bm, geom=ing_bm.edges[:], offset=0.010, segments=2, affect="EDGES")
        ingot_obj = create_mesh_obj("Prop_HotIngot", ing_bm, mat_hot_ingot, subsurf_levels=1)
        smith_objs.append(ingot_obj)

        sp_bm = bmesh.new()
        spark_dirs = [
            (-0.35, -0.12, 0.88), (-0.65, -0.22, 0.58), (-0.82, 0.10, 0.25),
            ( 0.42, -0.18, 0.82), ( 0.72, -0.05, 0.48), ( 0.86, 0.12, 0.20),
            (-0.18, -0.35, 0.92), ( 0.20, -0.30, 0.90), (-0.52, -0.30, 0.35),
            ( 0.55, -0.28, 0.38), (-0.12,  0.22, 0.95), ( 0.15,  0.25, 0.85),
        ]
        for idx, sd in enumerate(spark_dirs):
            dv = Vector(sd).normalized()
            dist = 0.07 + 0.11 * ((idx * 37 % 10) / 10.0)
            slen = 0.065 + 0.045 * ((idx * 19 % 10) / 10.0)
            p_start = Vector((ANVIL_X - 0.02, ANVIL_Y, 0.905)) + dv * dist
            p_end = p_start + dv * slen
            side1 = dv.cross(Vector((0, 1, 0)))
            if side1.length < 1e-4:
                side1 = dv.cross(Vector((1, 0, 0)))
            side1.normalize()
            side2 = dv.cross(side1).normalized()
            r0 = [p_start + (side1 * math.cos(a) + side2 * math.sin(a)) * 0.010 for a in [0, 1.57, 3.14, 4.71]]
            r1 = [p_end + (side1 * math.cos(a) + side2 * math.sin(a)) * 0.0035 for a in [0, 1.57, 3.14, 4.71]]
            sub_sp = build_loft_bm([r0, r1], closed_caps=(True, True))
            tmp_sp = bpy.data.meshes.new("_tmp_sp")
            sub_sp.to_mesh(tmp_sp)
            sub_sp.free()
            sp_bm.from_mesh(tmp_sp)
            bpy.data.meshes.remove(tmp_sp)
        sparks_obj = create_mesh_obj("Prop_ImpactSparks", sp_bm, mat_sparks, subsurf_levels=0)
        smith_objs.append(sparks_obj)

        return smith_objs, ingot_obj, sparks_obj, Vector((ANVIL_X - 0.02, ANVIL_Y, 0.905))

    # Build character + props
    build_torso()
    build_head_and_hair()
    build_arm(+1)
    build_arm(-1)
    build_leg_and_sandal(+1)
    build_leg_and_sandal(-1)
    build_tunic_and_belt()
    amphora_objs = build_amphora()
    smith_objs, ingot_obj, sparks_obj, anvil_hit_pt = build_smith_props()

    # -----------------------------------------------------------------------
    # 8. Studio Painterly Diffuse Lighting + Calibrated 4.9° Pitch Camera
    # -----------------------------------------------------------------------
    # Soft neutral warm-Mediterranean studio world
    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    w_bg = world.node_tree.nodes["Background"]
    w_bg.inputs["Color"].default_value = (0.52, 0.48, 0.44, 1.0)
    w_bg.inputs["Strength"].default_value = 0.45

    def add_area_light(name, loc, target, energy, size, color_hex):
        ldata = bpy.data.lights.new(name=name, type="AREA")
        ldata.energy = energy
        ldata.size = size
        ldata.shape = "DISK"
        c = srgb_to_linear(color_hex)
        ldata.color = (c[0], c[1], c[2])
        lobj = bpy.data.objects.new(name=name, object_data=ldata)
        scene.collection.objects.link(lobj)
        lobj.location = Vector(loc)
        direction = Vector(target) - lobj.location
        lobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        return lobj

    # Warm sunlit key from front-upper-left (sculptural warm modeling, zero harsh black shadows!)
    add_area_light("KeyLight_Warm", (-2.2, -3.4, 3.6), (0.0, 0.0, 0.95), energy=265.0, size=2.6, color_hex="#FFEAD0")
    # Cool Aegean sky fill from front-upper-right
    add_area_light("FillLight_Cool", (2.8, -2.6, 2.5), (0.0, 0.0, 0.95), energy=105.0, size=3.2, color_hex="#BDD8EE")
    # Warm sunlit wooden-dock bounce from below-front
    add_area_light("BounceLight_Dock", (0.2, -2.2, -0.5), (0.0, 0.0, 0.85), energy=48.0, size=3.0, color_hex="#D9B480")
    # Subtle warm rim from back-top to separate silhouette cleanly
    add_area_light("RimLight_Sun", (-1.4, 2.8, 2.8), (0.0, 0.0, 1.10), energy=105.0, size=2.2, color_hex="#FFD9A3")

    # Dynamic warm fiery orange point light at hot bronze ingot (only enabled during smith_hammer!)
    ingot_ldata = bpy.data.lights.new(name="IngotGlow", type="POINT")
    ingot_ldata.energy = 0.0
    ingot_ldata.shadow_soft_size = 0.16
    ic = srgb_to_linear("#FF5A12")
    ingot_ldata.color = (ic[0], ic[1], ic[2])
    ingot_light = bpy.data.objects.new("IngotGlow", ingot_ldata)
    scene.collection.objects.link(ingot_light)
    ingot_light.location = anvil_hit_pt + Vector((-0.05, -0.10, 0.08))

    # Calibrated Camera: pitchDown = 4.9°, focal = 50mm, feet (0,0,0) locked at pixel (128, 232)
    cam_data = bpy.data.cameras.new("MainCam")
    cam_data.lens = CAM_FOCAL_MM
    cam_data.sensor_width = 36.0
    cam_data.sensor_fit = "HORIZONTAL"
    cam_obj = bpy.data.objects.new("MainCam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    scene.render.resolution_x = CELL_SIZE
    scene.render.resolution_y = CELL_SIZE

    alpha_rad = math.radians(CAM_PITCH_DOWN_DEG)
    target_v = 1.0 - (ANCHOR_PX[1] / float(CELL_SIZE))  # Blender bottom-up V = 24/256 = 0.09375

    # Binary search Z_look so (0, 0, 0) projects EXACTLY to (128.0, 232.0)!
    lo_z, hi_z = 0.4, 1.8
    for _ in range(30):
        mid_z = 0.5 * (lo_z + hi_z)
        cam_obj.location = Vector((0.0, -CAM_DIST_M * math.cos(alpha_rad), mid_z + CAM_DIST_M * math.sin(alpha_rad)))
        direction = Vector((0.0, 0.0, mid_z)) - cam_obj.location
        cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        bpy.context.view_layer.update()
        co_ndc = world_to_camera_view(scene, cam_obj, Vector((0.0, 0.0, 0.0)))
        if co_ndc.y > target_v:
            lo_z = mid_z
        else:
            hi_z = mid_z

    bpy.context.view_layer.update()
    co_foot = world_to_camera_view(scene, cam_obj, Vector((0.0, 0.0, 0.0)))
    co_head = world_to_camera_view(scene, cam_obj, Vector((0.0, 0.0, Z_CROWN)))
    char_height_px = (co_head.y - co_foot.y) * CELL_SIZE
    co_x1 = world_to_camera_view(scene, cam_obj, Vector((1.0, 0.0, 0.0)))
    pixels_per_meter = (co_x1.x - co_foot.x) * CELL_SIZE
    print(f"[Camera] Foot NDC=({co_foot.x*CELL_SIZE:.2f}, {(1-co_foot.y)*CELL_SIZE:.2f}) "
          f"CharHeight={char_height_px:.2f}px  PxPerMeter={pixels_per_meter:.2f}")

    # -----------------------------------------------------------------------
    # 9. Exact 2-Bone Analytical IK & Pose Application Engine
    # -----------------------------------------------------------------------
    def solve_2bone_ik(root_pt, target_pt, len1, len2, pole_hint):
        """
        Analytical 2-bone IK returning mid joint position (knee or elbow).
        Guarantees zero hyperextension snap and smooth anatomical bend toward pole_hint.
        """
        delta = target_pt - root_pt
        d = delta.length
        max_d = (len1 + len2) * 0.996
        min_d = abs(len1 - len2) + 0.02
        if d < 1e-5:
            dir_v = Vector((0, 0, -1))
            d = min_d
        else:
            dir_v = delta / d
        d_clamped = max(min_d, min(max_d, d))
        cos_a = (len1 * len1 + d_clamped * d_clamped - len2 * len2) / (2.0 * len1 * d_clamped)
        cos_a = max(-1.0, min(1.0, cos_a))
        sin_a = math.sqrt(max(0.0, 1.0 - cos_a * cos_a))

        # Bend plane normal from pole_hint orthogonalized against dir_v
        pole = pole_hint - dir_v * pole_hint.dot(dir_v)
        if pole.length < 1e-5:
            pole = Vector((1, 0, 0)) - dir_v * dir_v.x
        pole.normalize()
        mid_pt = root_pt + dir_v * (len1 * cos_a) + pole * (len1 * sin_a)
        eff_target = root_pt + dir_v * d_clamped
        return mid_pt, eff_target

    def apply_pose(bone_targets):
        """
        bone_targets: dict[bname] = (head_vec, tail_vec, x_hint_vec) in Armature space.
        Applies exact world-space orthonormal poses cleanly in parent-to-child order!
        """
        pbones = arm_obj.pose.bones
        # Compute desired Armature-space matrices
        pose_mats = {}
        for bname, _, _, _, _ in BONE_DEFS:
            if bname in bone_targets:
                h, t, xh = bone_targets[bname]
                pose_mats[bname] = make_bone_matrix(h, t, xh)
            else:
                pose_mats[bname] = rest_mats[bname].copy()

        # Assign matrix_basis cleanly from parent-child rest & pose matrices
        # In Blender: M_pose = M_parent_pose @ M_parent_rest^-1 @ M_rest @ M_basis
        # => M_basis = M_rest^-1 @ M_parent_rest @ M_parent_pose^-1 @ M_pose
        for bname, _, _, parent_name, _ in BONE_DEFS:
            pb = pbones[bname]
            pb.rotation_mode = "QUATERNION"
            if parent_name is None:
                m_basis = rest_mats[bname].inverted() @ pose_mats[bname]
            else:
                m_local_rest = rest_mats[parent_name].inverted() @ rest_mats[bname]
                m_local_pose = pose_mats[parent_name].inverted() @ pose_mats[bname]
                m_basis = m_local_rest.inverted() @ m_local_pose
            pb.matrix_basis = m_basis
        bpy.context.view_layer.update()

    def build_human_pose(
        yaw_rad,
        pelvis_pos,
        pelvis_pitch=0.0,
        pelvis_roll=0.0,
        pelvis_yaw_off=0.0,
        spine_pitch=0.0,
        spine_yaw=0.0,
        spine_roll=0.0,
        head_pitch=0.0,
        head_yaw=0.0,
        head_roll=0.0,
        # Feet specified in CHARACTER-LOCAL or WORLD space (always world space here!)
        ankle_L=None,
        foot_pitch_L=0.0,
        foot_yaw_L=None,
        ankle_R=None,
        foot_pitch_R=0.0,
        foot_yaw_R=None,
        # Hands specified either by FK angles or exact 3D world IK targets
        hand_L_ik=None,
        elbow_pole_L=None,
        hand_L_fk=None,  # (upper_pitch, upper_abduct, elbow_bend)
        hand_R_ik=None,
        elbow_pole_R=None,
        hand_R_fk=None,
        # Secondary tunic skirt swing (forward/back/side tilt in radians)
        skirt_swing_F=0.0,
        skirt_swing_B=0.0,
        skirt_swing_L=0.0,
        skirt_swing_R=0.0,
        # Props
        amphora_pos=None,
        amphora_axis=None,
        amphora_x_hint=None,
        hammer_dir=None,
        hammer_up=None,
        tongs_dir=None,
        tongs_up=None,
    ):
        """
        Builds exact bone_targets dict for every bone in the rig.
        yaw_rad: character heading around +Z (0 = +X right, -15deg = right-3/4 toward cam, -90deg = facing cam, -165deg = left-3/4).
        """
        def rot_z(a):
            return Matrix.Rotation(a, 3, "Z")

        # Forward, Left, Up basis for pelvis
        R_yaw = rot_z(yaw_rad + pelvis_yaw_off)
        R_pelvis = R_yaw @ Euler((pelvis_roll, pelvis_pitch, 0.0), "XYZ").to_matrix()
        p_fwd = R_pelvis @ Vector((1, 0, 0))
        p_left = R_pelvis @ Vector((0, 1, 0))
        p_up = R_pelvis @ Vector((0, 0, 1))

        # Pelvis -> Spine Lower -> Spine Upper -> Neck -> Head
        pelvis_tail = pelvis_pos + p_up * (Z_WAIST - Z_PELVIS)

        R_sp_lo = R_pelvis @ Euler((spine_roll * 0.45, spine_pitch * 0.45, spine_yaw * 0.45), "XYZ").to_matrix()
        sp_lo_tail = pelvis_tail + (R_sp_lo @ Vector((0, 0, 1))) * (1.225 - Z_WAIST)

        R_sp_up = R_pelvis @ Euler((spine_roll, spine_pitch, spine_yaw), "XYZ").to_matrix()
        sp_up_fwd = R_sp_up @ Vector((1, 0, 0))
        sp_up_left = R_sp_up @ Vector((0, 1, 0))
        sp_up_up = R_sp_up @ Vector((0, 0, 1))
        sp_up_tail = sp_lo_tail + sp_up_up * (Z_NECK - 1.225)

        R_neck = R_sp_up @ Euler((head_roll * 0.4, head_pitch * 0.4, head_yaw * 0.4), "XYZ").to_matrix()
        neck_tail = sp_up_tail + (R_neck @ Vector((0, 0, 1))) * (Z_HEAD - Z_NECK)

        R_head = R_sp_up @ Euler((head_roll, head_pitch, head_yaw), "XYZ").to_matrix()
        head_tail = neck_tail + (R_head @ Vector((0, 0, 1))) * (Z_CROWN - Z_HEAD)

        # Hip sockets on pelvis
        hip_L = pelvis_pos + p_left * Y_HIP + p_up * (Z_HIP - Z_PELVIS)
        hip_R = pelvis_pos - p_left * Y_HIP + p_up * (Z_HIP - Z_PELVIS)

        # Default standing ankles if not specified
        if ankle_L is None:
            ankle_L = Vector((hip_L.x, hip_L.y, Z_ANKLE))
        if ankle_R is None:
            ankle_R = Vector((hip_R.x, hip_R.y, Z_ANKLE))

        fy_L = yaw_rad if foot_yaw_L is None else foot_yaw_L
        fy_R = yaw_rad if foot_yaw_R is None else foot_yaw_R

        # 2-Bone Analytical Leg IK (knees always point cleanly forward along foot heading!)
        knee_pole_L = rot_z(fy_L) @ Vector((1.0, 0.14, 0.0))
        knee_pole_R = rot_z(fy_R) @ Vector((1.0, -0.14, 0.0))
        knee_L, ankle_L_eff = solve_2bone_ik(hip_L, ankle_L, L_THIGH, L_SHIN, knee_pole_L)
        knee_R, ankle_R_eff = solve_2bone_ik(hip_R, ankle_R, L_THIGH, L_SHIN, knee_pole_R)

        # Foot forward vectors (tilted by foot_pitch: positive = toe up / heel strike, negative = toe down / push-off)
        R_ft_L = rot_z(fy_L) @ Matrix.Rotation(-foot_pitch_L, 3, "Y")
        R_ft_R = rot_z(fy_R) @ Matrix.Rotation(-foot_pitch_R, 3, "Y")
        foot_tail_L = ankle_L_eff + R_ft_L @ Vector((0.17, 0.0, -0.060))
        foot_tail_R = ankle_R_eff + R_ft_R @ Vector((0.17, 0.0, -0.060))
        foot_up_L = R_ft_L @ Vector((0, 0, 1))
        foot_up_R = R_ft_R @ Vector((0, 0, 1))

        # Shoulder joints on upper torso
        sh_L = sp_lo_tail + sp_up_up * (Z_SHOULDER - 1.225) + sp_up_left * Y_SHOULDER - sp_up_fwd * 0.01
        sh_R = sp_lo_tail + sp_up_up * (Z_SHOULDER - 1.225) - sp_up_left * Y_SHOULDER - sp_up_fwd * 0.01

        # Left Arm (IK or FK)
        if hand_L_ik is not None:
            pole_L = elbow_pole_L if elbow_pole_L is not None else (-sp_up_fwd * 0.7 + sp_up_left * 0.7 - Vector((0, 0, 0.3)))
            elb_L, wr_L = solve_2bone_ik(sh_L, hand_L_ik, L_UPPER_ARM, L_FOREARM, pole_L)
            h_dir_L = (wr_L - elb_L).normalized()
            hd_L = wr_L + h_dir_L * L_HAND
        else:
            up_p, up_ab, elb_b = hand_L_fk if hand_L_fk is not None else (0.0, 0.14, 0.22)
            # Right-hand rule around +X: +angle swings (0,0,-1) toward +Y (outward for Left arm!)
            u_dir = (R_sp_up @ (Matrix.Rotation(-up_p, 3, "Y") @ Matrix.Rotation(+up_ab, 3, "X") @ Vector((0, 0, -1)))).normalized()
            elb_L = sh_L + u_dir * L_UPPER_ARM
            f_dir = (R_sp_up @ (Matrix.Rotation(-(up_p + elb_b), 3, "Y") @ Matrix.Rotation(+up_ab * 0.55, 3, "X") @ Vector((0, 0, -1)))).normalized()
            wr_L = elb_L + f_dir * L_FOREARM
            hd_L = wr_L + f_dir * L_HAND

        # Right Arm (IK or FK)
        if hand_R_ik is not None:
            pole_R = elbow_pole_R if elbow_pole_R is not None else (-sp_up_fwd * 0.7 - sp_up_left * 0.7 - Vector((0, 0, 0.3)))
            elb_R, wr_R = solve_2bone_ik(sh_R, hand_R_ik, L_UPPER_ARM, L_FOREARM, pole_R)
            h_dir_R = (wr_R - elb_R).normalized()
            hd_R = wr_R + h_dir_R * L_HAND
        else:
            up_p, up_ab, elb_b = hand_R_fk if hand_R_fk is not None else (0.0, 0.14, 0.22)
            # Right-hand rule around +X: -angle swings (0,0,-1) toward -Y (outward for Right arm!)
            u_dir = (R_sp_up @ (Matrix.Rotation(-up_p, 3, "Y") @ Matrix.Rotation(-up_ab, 3, "X") @ Vector((0, 0, -1)))).normalized()
            elb_R = sh_R + u_dir * L_UPPER_ARM
            f_dir = (R_sp_up @ (Matrix.Rotation(-(up_p + elb_b), 3, "Y") @ Matrix.Rotation(-up_ab * 0.55, 3, "X") @ Vector((0, 0, -1)))).normalized()
            wr_R = elb_R + f_dir * L_FOREARM
            hd_R = wr_R + f_dir * L_HAND

        # Secondary Tunic Skirt Bones
        sk_F_h = pelvis_pos + p_fwd * 0.11 + p_up * 0.045
        sk_F_t = sk_F_h + (R_pelvis @ Matrix.Rotation(-skirt_swing_F, 3, "Y") @ Vector((0.05, 0.0, -0.43)))
        sk_B_h = pelvis_pos - p_fwd * 0.11 + p_up * 0.045
        sk_B_t = sk_B_h + (R_pelvis @ Matrix.Rotation(-skirt_swing_B, 3, "Y") @ Vector((-0.05, 0.0, -0.43)))
        sk_L_h = pelvis_pos + p_left * 0.14 + p_up * 0.045
        sk_L_t = sk_L_h + (R_pelvis @ Matrix.Rotation(-skirt_swing_L, 3, "X") @ Vector((0.0, 0.06, -0.43)))
        sk_R_h = pelvis_pos - p_left * 0.14 + p_up * 0.045
        sk_R_t = sk_R_h + (R_pelvis @ Matrix.Rotation(+skirt_swing_R, 3, "X") @ Vector((0.0, -0.06, -0.43)))

        targets = {
            "root":        (Vector((0, 0, 0)), Vector((0, 0, 0.20)), Vector((1, 0, 0))),
            "pelvis":      (pelvis_pos, pelvis_tail, p_fwd),
            "spine_lower": (pelvis_tail, sp_lo_tail, R_sp_lo @ Vector((1, 0, 0))),
            "spine_upper": (sp_lo_tail, sp_up_tail, sp_up_fwd),
            "neck":        (sp_up_tail, neck_tail, R_neck @ Vector((1, 0, 0))),
            "head":        (neck_tail, head_tail, R_head @ Vector((1, 0, 0))),

            "upper_arm_L": (sh_L, elb_L, sp_up_fwd),
            "forearm_L":   (elb_L, wr_L, sp_up_fwd),
            "hand_L":      (wr_L, hd_L, sp_up_fwd),

            "upper_arm_R": (sh_R, elb_R, sp_up_fwd),
            "forearm_R":   (elb_R, wr_R, sp_up_fwd),
            "hand_R":      (wr_R, hd_R, sp_up_fwd),

            "thigh_L":     (hip_L, knee_L, rot_z(fy_L) @ Vector((1, 0, 0))),
            "shin_L":      (knee_L, ankle_L_eff, rot_z(fy_L) @ Vector((1, 0, 0))),
            "foot_L":      (ankle_L_eff, foot_tail_L, foot_up_L),

            "thigh_R":     (hip_R, knee_R, rot_z(fy_R) @ Vector((1, 0, 0))),
            "shin_R":      (knee_R, ankle_R_eff, rot_z(fy_R) @ Vector((1, 0, 0))),
            "foot_R":      (ankle_R_eff, foot_tail_R, foot_up_R),

            "skirt_F":     (sk_F_h, sk_F_t, p_fwd),
            "skirt_B":     (sk_B_h, sk_B_t, p_fwd),
            "skirt_L":     (sk_L_h, sk_L_t, p_fwd),
            "skirt_R":     (sk_R_h, sk_R_t, p_fwd),
        }

        if amphora_pos is not None and amphora_axis is not None:
            ax = amphora_axis.normalized()
            xh = amphora_x_hint if amphora_x_hint is not None else p_fwd
            targets["amphora"] = (amphora_pos, amphora_pos + ax * 0.50, xh)
        else:
            targets["amphora"] = (Vector((0, 0, -5.0)), Vector((0, 0, -4.5)), Vector((1, 0, 0)))

        if hammer_dir is not None:
            hd = hammer_dir.normalized()
            hu = hammer_up if hammer_up is not None else Vector((0, 0, 1))
            targets["hammer"] = (hd_R, hd_R + hd * 0.35, hu)
        else:
            targets["hammer"] = (hd_R, hd_R + sp_up_fwd * 0.35, Vector((0, 0, 1)))

        if tongs_dir is not None:
            td = tongs_dir.normalized()
            tu = tongs_up if tongs_up is not None else Vector((0, 0, 1))
            targets["tongs"] = (hd_L, hd_L + td * 0.35, tu)
        else:
            targets["tongs"] = (hd_L, hd_L + sp_up_fwd * 0.35, Vector((0, 0, 1)))

        return targets, {
            "sh_L": sh_L, "sh_R": sh_R, "sp_up_fwd": sp_up_fwd, "sp_up_left": sp_up_left, "sp_up_up": sp_up_up,
            "ankle_L": ankle_L_eff, "ankle_R": ankle_R_eff, "hd_L": hd_L, "hd_R": hd_R,
        }

    # -----------------------------------------------------------------------
    # 10. Five Genuine Biomechanical Animations!
    # -----------------------------------------------------------------------

    def eval_walk_gait(phase, stride_len, heavy=True):
        """
        Biomechanical 2-step gait cycle (`phase` in [0, 1)):
          - Left foot contacts at phase 0.00, lifts at phase 0.56 (stance = 56% -> realistic double support!)
          - Right foot contacts at phase 0.50, lifts at phase 0.06
        CRITICAL FOR ZERO FOOT SKATE:
          During stance, the planted foot's X position moves backward strictly at the
          exact integral of instantaneous forward ground speed v(phase) > 0!
          Thus BOTH feet in double support have the EXACT same ground velocity -> 0.00px foot skate!
        """
        # Subtle organic human gait speed modulation (faster push-off, slight compression dip at down)
        # Integral of (1 + amp * cos(4*pi*u - phi)) over [0, 1] is strictly 1.0!
        speed_amp = 0.14 if heavy else 0.10
        speed_phi = 0.65

        def belt_pos(u):
            # Monotonic integral of v(u) = stride_len * (1 + speed_amp * cos(4*pi*u - speed_phi))
            return stride_len * (u + (speed_amp / (4.0 * math.pi)) * (math.sin(4.0 * math.pi * u - speed_phi) + math.sin(speed_phi)))

        stance_frac = 0.56

        def single_foot(u_foot, y_side):
            """
            u_foot in [0, 1): 0.0 = heel strike (contact), stance_frac = toe-off (lift).
            Returns: (ankle_vec, foot_pitch, is_stance, contact_world_pt)
            """
            u_foot = u_foot % 1.0
            # Reference stance center so foot sweeps symmetrically around X = 0!
            stance_travel = stride_len * stance_frac
            x_front = +0.52 * stance_travel
            x_back = x_front - stance_travel

            if u_foot < stance_frac:
                # STANCE PHASE: glued strictly to Z_SOLE = 0.000!
                # Compute exact belt displacement since heel strike at u_foot = 0
                # Note: belt_pos(phase) advances identically for both feet!
                # Here we map u_foot directly through exact periodic belt displacement:
                u_s = u_foot / stance_frac  # 0..1 within stance
                # Exact belt integral matched to global cycle phase!
                b_now = belt_pos(u_foot)
                b_end = belt_pos(stance_frac)
                x = x_front - (b_now / b_end) * stance_travel

                # Realistic heel-strike -> flat-foot -> heel-lift toe-roll!
                if u_s < 0.12:
                    # Heel strike settling flat
                    t_hs = 1.0 - smoothstep(0.0, 0.12, u_s)
                    pitch = +0.20 * t_hs  # toe slightly up at contact
                    z_ank = Z_ANKLE + 0.012 * t_hs
                elif u_s > 0.78:
                    # Push-off roll onto ball of foot!
                    t_po = smoothstep(0.78, 1.0, u_s)
                    pitch = -0.34 * t_po  # heel lifts as toe pushes off!
                    z_ank = Z_ANKLE + 0.042 * t_po
                else:
                    pitch = 0.0
                    z_ank = Z_ANKLE
                return Vector((x, y_side, z_ank)), pitch, True, Vector((x, y_side, 0.0))
            else:
                # SWING PHASE: smooth bell-curve swing forward + clear ground lift!
                u_w = (u_foot - stance_frac) / (1.0 - stance_frac)  # 0..1
                # Smooth S-curve X advance from x_back -> x_front
                s_x = u_w - math.sin(2.0 * math.pi * u_w) / (2.0 * math.pi)
                x = x_back + (x_front - x_back) * s_x
                # Ground clearance arc (peaks around passing u_w ~ 0.45)
                lift_h = 0.105 if heavy else 0.125
                z_arc = lift_h * (math.sin(math.pi * u_w) ** 1.35)
                # Push-off plantarflexion transitions into dorsiflexed heel-strike prep
                pitch = -0.34 * (1.0 - smoothstep(0.0, 0.35, u_w)) + 0.20 * smoothstep(0.65, 1.0, u_w)
                z_ank = Z_ANKLE + 0.042 * (1.0 - smoothstep(0.0, 0.35, u_w)) + z_arc
                return Vector((x, y_side, z_ank)), pitch, False, Vector((x, y_side, 0.0))

        # Slight natural 15° oblique open body angle while walking strictly along +X dock axis!
        yaw_body = math.radians(-15.0)
        # Feet stay aligned mostly along +X walk direction (slight 6° natural turnout)
        ankle_L, pitch_L, stance_L, contact_L = single_foot(phase, +Y_HIP * 1.04)
        ankle_R, pitch_R, stance_R, contact_R = single_foot(phase + 0.5, -Y_HIP * 1.04)

        # Contact(0.0) -> Down/Compression(0.14) -> Passing(0.26) -> Up/Push-off(0.38) -> Next Contact(0.50)
        # Pelvis vertical bob (2 cycles per full stride!)
        bob_amp = 0.036 if heavy else 0.044
        pelvis_z = (0.900 if heavy else 0.922) - bob_amp * math.sin(4.0 * math.pi * phase + 0.35)
        # Slight lateral weight shift onto stance leg!
        pelvis_y = (0.022 if heavy else 0.016) * math.sin(2.0 * math.pi * phase + 0.15)
        # Subtle forward-back surge
        pelvis_x = 0.014 * math.cos(4.0 * math.pi * phase)

        # Hip counter-yaw & pelvic roll (Trendelenburg drop on swing side!)
        pelvis_yaw_off = 0.11 * math.cos(2.0 * math.pi * phase)
        pelvis_roll = 0.065 * math.sin(2.0 * math.pi * phase)

        # Upper torso counter-twist & forward lean (carrying weight leans slightly forward!)
        spine_pitch = (0.14 if heavy else 0.065) + 0.032 * math.sin(4.0 * math.pi * phase)
        spine_yaw = -0.16 * math.cos(2.0 * math.pi * phase)
        spine_roll = -0.055 * math.sin(2.0 * math.pi * phase)

        # Head counter-stabilizes to look proudly forward along the dock!
        head_pitch = -spine_pitch * 0.65 + 0.02 * math.sin(4.0 * math.pi * phase - 0.5)
        head_yaw = -spine_yaw * 0.55 + math.radians(6.0)

        # Tunic skirt secondary lag (swings slightly out with striding legs + 20% phase lag!)
        leg_swing_sig = math.cos(2.0 * math.pi * (phase - 0.07))
        skirt_F = 0.24 * abs(leg_swing_sig) + 0.08
        skirt_B = -0.22 * abs(leg_swing_sig) - 0.06
        skirt_L = 0.10 * math.sin(2.0 * math.pi * (phase - 0.06))
        skirt_R = -0.10 * math.sin(2.0 * math.pi * (phase - 0.06))

        if heavy:
            # --- WALK_CARRY: Terracotta amphora resting on far/left shoulder, left hand grips rim/neck, right arm counter-swings! ---
            # Free right arm counter-swings vigorously in opposition to right leg (right leg forward at phase=0.5 -> right arm forward at phase=0.0!)
            arm_R_pitch = 0.44 * math.cos(2.0 * math.pi * (phase - 0.04))
            arm_R_elbow = 0.34 + 0.26 * max(0.0, math.cos(2.0 * math.pi * (phase - 0.04)))
            arm_R_abduct = 0.14 + 0.04 * abs(math.sin(2.0 * math.pi * phase))

            # First get shoulder frame via preliminary call to place amphora accurately on left shoulder!
            _, aux = build_human_pose(
                yaw_rad=yaw_body,
                pelvis_pos=Vector((pelvis_x, pelvis_y, pelvis_z)),
                pelvis_roll=pelvis_roll,
                pelvis_yaw_off=pelvis_yaw_off,
                spine_pitch=spine_pitch,
                spine_yaw=spine_yaw,
                spine_roll=spine_roll,
                head_pitch=head_pitch,
                head_yaw=head_yaw,
                ankle_L=ankle_L, foot_pitch_L=pitch_L, foot_yaw_L=math.radians(-6.0),
                ankle_R=ankle_R, foot_pitch_R=pitch_R, foot_yaw_R=math.radians(-8.0),
            )
            sh_L = aux["sh_L"]
            fwd = aux["sp_up_fwd"]
            left = aux["sp_up_left"]
            up = aux["sp_up_up"]

            # Weighty amphora inertia lag (lags pelvis vertical bob by ~0.08 cycle!)
            amp_lag_z = 0.016 * math.sin(4.0 * math.pi * (phase - 0.08) + 0.35)
            amp_lag_pitch = 0.045 * math.sin(4.0 * math.pi * (phase - 0.10))

            # Amphora rests heroically across far/left shoulder (belly protruding behind head, lip forward-up, head & beard 100% clear!)
            amp_axis = (fwd * 0.92 + up * (0.38 + amp_lag_pitch) - left * 0.04).normalized()
            amp_pos = sh_L + up * (0.162 + amp_lag_z) + left * 0.082 - amp_axis * 0.35

            # Left hand grips amphora neck/front handle cleanly via exact 2-bone IK!
            hand_L_target = amp_pos + amp_axis * 0.56 - up * 0.055 + left * 0.020
            elbow_pole_L = fwd * 0.55 + left * 0.80 - up * 0.45

            targets, _ = build_human_pose(
                yaw_rad=yaw_body,
                pelvis_pos=Vector((pelvis_x, pelvis_y, pelvis_z)),
                pelvis_roll=pelvis_roll,
                pelvis_yaw_off=pelvis_yaw_off,
                spine_pitch=spine_pitch,
                spine_yaw=spine_yaw,
                spine_roll=spine_roll,
                head_pitch=head_pitch,
                head_yaw=head_yaw,
                ankle_L=ankle_L, foot_pitch_L=pitch_L, foot_yaw_L=math.radians(-6.0),
                ankle_R=ankle_R, foot_pitch_R=pitch_R, foot_yaw_R=math.radians(-8.0),
                hand_L_ik=hand_L_target,
                elbow_pole_L=elbow_pole_L,
                hand_R_fk=(arm_R_pitch, arm_R_abduct, arm_R_elbow),
                skirt_swing_F=skirt_F, skirt_swing_B=skirt_B, skirt_swing_L=skirt_L, skirt_swing_R=skirt_R,
                amphora_pos=amp_pos,
                amphora_axis=amp_axis,
                amphora_x_hint=up,
            )
        else:
            # --- WALK_EMPTY: Brisk upright energetic stride, BOTH arms swinging freely in natural opposition! ---
            arm_L_pitch = -0.52 * math.cos(2.0 * math.pi * (phase - 0.03))
            arm_L_elbow = 0.30 + 0.30 * max(0.0, -math.cos(2.0 * math.pi * (phase - 0.03)))
            arm_R_pitch = +0.52 * math.cos(2.0 * math.pi * (phase - 0.03))
            arm_R_elbow = 0.30 + 0.30 * max(0.0, +math.cos(2.0 * math.pi * (phase - 0.03)))

            targets, _ = build_human_pose(
                yaw_rad=yaw_body,
                pelvis_pos=Vector((pelvis_x, pelvis_y, pelvis_z)),
                pelvis_roll=pelvis_roll,
                pelvis_yaw_off=pelvis_yaw_off,
                spine_pitch=spine_pitch,
                spine_yaw=spine_yaw,
                spine_roll=spine_roll,
                head_pitch=head_pitch,
                head_yaw=head_yaw,
                ankle_L=ankle_L, foot_pitch_L=pitch_L, foot_yaw_L=math.radians(-6.0),
                ankle_R=ankle_R, foot_pitch_R=pitch_R, foot_yaw_R=math.radians(-8.0),
                hand_L_fk=(arm_L_pitch, 0.14, arm_L_elbow),
                hand_R_fk=(arm_R_pitch, 0.14, arm_R_elbow),
                skirt_swing_F=skirt_F, skirt_swing_B=skirt_B, skirt_swing_L=skirt_L, skirt_swing_R=skirt_R,
            )

        # Return active stance foot contact point for exact camera-projected root motion!
        return targets, {
            "stance_L": stance_L,
            "stance_R": stance_R,
            "contact_L": contact_L,
            "contact_R": contact_R,
        }

    def eval_work_cycle(frame_idx, total_frames=24):
        """
        Tactile 24-frame micro-narrative loop (amphora starts upright on ground in front of worker!):
          Frames  0..5 : Anticipation & Deep Squat — knees bend, spine leans forward, both hands grip amphora handles
          Frames  6..11: Weighty Hoist — legs drive upward, heave amphora past chest onto left shoulder with settle bounce!
          Frames 12..17: Controlled Set-Down — lean forward, smoothly lower amphora back onto dock planks!
          Frames 18..23: Straighten, Wipe Brow & Breathe — stand tall, raise right forearm across forehead to wipe sweat, breathe deep!
        """
        yaw_body = math.radians(-18.0)
        # Planted athletic stance (left foot slightly forward, right foot braced back)
        ankle_L = Vector(( 0.12, +0.13, Z_ANKLE))
        ankle_R = Vector((-0.11, -0.13, Z_ANKLE))
        fy_L = math.radians(-12.0)
        fy_R = math.radians(-24.0)

        # Ground resting position of amphora directly in front of worker
        amp_ground_pos = Vector((0.42, -0.02, 0.000))
        amp_ground_axis = Vector((0.04, 0.0, 1.0)).normalized()

        def lerp_v(a, b, t):
            return a.lerp(b, max(0.0, min(1.0, t)))

        def ease_io(t):
            t = max(0.0, min(1.0, t))
            return t * t * (3.0 - 2.0 * t)

        pelvis_x, pelvis_z = 0.0, 0.925
        spine_pitch = 0.06
        spine_yaw = 0.0
        head_pitch = 0.0
        head_yaw = 0.0
        amp_pos = amp_ground_pos.copy()
        amp_axis = amp_ground_axis.copy()
        amp_x_hint = Vector((1, 0, 0))
        grip_blend = 0.0
        wipe_blend = 0.0
        skirt_F, skirt_B = 0.14, -0.08

        if frame_idx <= 5:
            # --- Phase 1 (0..5): Anticipation & Deep Squat to Grip Amphora ---
            t = ease_io(frame_idx / 5.0)
            antic = -0.025 * math.sin(math.pi * min(1.0, frame_idx / 2.0))
            pelvis_z = 0.925 - 0.30 * t - antic
            pelvis_x = -0.09 * t
            spine_pitch = 0.08 + 0.64 * t
            head_pitch = -0.22 * t
            grip_blend = ease_io(max(0.0, (frame_idx - 1.5) / 3.5))
            # Push front tunic hem well over bent knees -> ZERO knee clipping!
            skirt_F = 0.14 + 0.78 * t
            skirt_B = -0.08 - 0.28 * t
        elif frame_idx <= 11:
            # --- Phase 2 (6..11): Weighty Hoist Past Chest onto Shoulder + Settle Bounce ---
            t = (frame_idx - 5.0) / 6.0
            s_lift = ease_io(min(1.0, t * 1.15))
            bounce = -0.036 * math.sin(math.pi * max(0.0, (t - 0.68) / 0.32))
            pelvis_z = 0.625 + 0.295 * s_lift + bounce
            pelvis_x = -0.09 * (1.0 - s_lift) - 0.02 * s_lift
            spine_pitch = 0.72 * (1.0 - s_lift) + 0.04 * s_lift - 0.08 * math.sin(math.pi * t)
            spine_yaw = 0.14 * math.sin(math.pi * t)
            head_pitch = -0.22 * (1.0 - s_lift) + 0.06 * s_lift
            grip_blend = 1.0
            skirt_F = 0.92 * (1.0 - s_lift) + 0.14
            skirt_B = -0.36 * (1.0 - s_lift) - 0.08

            p_mid = Vector((0.30, 0.05, 0.88))
            p_sh = Vector((-0.06, 0.26, 1.38 + bounce))
            if t < 0.48:
                u = ease_io(t / 0.48)
                amp_pos = lerp_v(amp_ground_pos, p_mid, u)
                amp_axis = lerp_v(amp_ground_axis, Vector((0.35, 0.05, 0.93)).normalized(), u).normalized()
            else:
                u = ease_io((t - 0.48) / 0.52)
                amp_pos = lerp_v(p_mid, p_sh, u)
                amp_axis = lerp_v(Vector((0.35, 0.05, 0.93)).normalized(), Vector((0.88, -0.18, 0.44)).normalized(), u).normalized()
            amp_x_hint = Vector((0, 0, 1))
        elif frame_idx <= 17:
            # --- Phase 3 (12..17): Controlled Set-Down back onto Dock Planks ---
            t = (frame_idx - 11.0) / 6.0
            s_down = ease_io(t)
            pelvis_z = 0.920 - 0.295 * s_down
            pelvis_x = -0.02 - 0.07 * s_down
            spine_pitch = 0.04 + 0.68 * s_down
            head_pitch = 0.06 - 0.28 * s_down
            grip_blend = 1.0 if frame_idx <= 16 else 0.72
            skirt_F = 0.14 + 0.78 * s_down
            skirt_B = -0.08 - 0.28 * s_down

            p_sh = Vector((-0.06, 0.26, 1.38))
            p_mid = Vector((0.32, 0.04, 0.82))
            if t < 0.45:
                u = ease_io(t / 0.45)
                amp_pos = lerp_v(p_sh, p_mid, u)
                amp_axis = lerp_v(Vector((0.88, -0.18, 0.44)).normalized(), Vector((0.30, 0.02, 0.95)).normalized(), u).normalized()
            else:
                u = ease_io((t - 0.45) / 0.55)
                amp_pos = lerp_v(p_mid, amp_ground_pos, u)
                amp_axis = lerp_v(Vector((0.30, 0.02, 0.95)).normalized(), amp_ground_axis, u).normalized()
            amp_x_hint = Vector((0, 0, 1))
        else:
            # --- Phase 4 (18..23): Stand Tall, Wipe Brow with Forearm & Deep Harbor Breath ---
            t = (frame_idx - 17.0) / 6.0
            s_up = ease_io(min(1.0, t / 0.36))
            pelvis_z = 0.625 + 0.300 * s_up + 0.016 * math.sin(math.pi * max(0.0, (t - 0.35) / 0.65))
            pelvis_x = -0.09 * (1.0 - s_up)
            breath = math.sin(math.pi * max(0.0, min(1.0, (t - 0.28) / 0.56)))
            spine_pitch = 0.72 * (1.0 - s_up) + 0.05 * s_up - 0.12 * breath
            head_pitch = -0.22 * (1.0 - s_up) - 0.14 * breath
            head_yaw = -0.20 * breath
            grip_blend = max(0.0, 1.0 - t * 3.4)
            wipe_blend = math.sin(math.pi * max(0.0, min(1.0, (t - 0.14) / 0.72)))
            skirt_F = 0.92 * (1.0 - s_up) + 0.14
            skirt_B = -0.36 * (1.0 - s_up) - 0.08

        # Amphora handle grip positions (scaled by 1.15x matching build_amphora!)
        amp_mat = make_bone_matrix(amp_pos, amp_pos + amp_axis * 0.50, amp_x_hint)
        handle_L_local = Vector((0.0, 0.52, -0.165))
        handle_R_local = Vector((0.0, 0.52, +0.165))
        hL_amp = amp_mat @ handle_L_local
        hR_amp = amp_mat @ handle_R_local

        _, aux = build_human_pose(
            yaw_rad=yaw_body,
            pelvis_pos=Vector((pelvis_x, 0.0, pelvis_z)),
            spine_pitch=spine_pitch,
            spine_yaw=spine_yaw,
            head_pitch=head_pitch,
            head_yaw=head_yaw,
            ankle_L=ankle_L, foot_yaw_L=fy_L,
            ankle_R=ankle_R, foot_yaw_R=fy_R,
            hand_L_fk=(0.15, 0.16, 0.35),
            hand_R_fk=(0.15, 0.16, 0.35),
        )

        hand_L_ik = None
        hand_R_ik = None
        elb_pole_L = None
        elb_pole_R = None

        if grip_blend > 0.01:
            hand_L_ik = lerp_v(aux["hd_L"], hL_amp, grip_blend)
            hand_R_ik = lerp_v(aux["hd_R"], hR_amp, grip_blend)
            elb_pole_L = Vector((-0.3, +0.9, -0.2))
            elb_pole_R = Vector((-0.3, -0.9, -0.2))

        if wipe_blend > 0.01:
            # Unmistakable heroic brow-wipe silhouette: elbow angled slightly down-forward so forearm sweeps cleanly across brow in 3/4 view!
            sweep = max(0.0, min(1.0, (frame_idx - 19.0) / 3.0))
            forehead_pt = Vector((0.15, 0.04 - 0.12 * sweep, 1.67))
            hand_R_ik = lerp_v(aux["hd_R"], forehead_pt, wipe_blend)
            elb_pole_R = Vector((0.55, -0.35, -0.75))
            # Left hand rests casually on hip while wiping brow!
            hip_rest = Vector((-0.02, 0.21, 1.06))
            hand_L_ik = lerp_v(aux["hd_L"], hip_rest, wipe_blend)
            elb_pole_L = Vector((-0.35, 0.95, 0.05))

        targets, _ = build_human_pose(
            yaw_rad=yaw_body,
            pelvis_pos=Vector((pelvis_x, 0.0, pelvis_z)),
            spine_pitch=spine_pitch,
            spine_yaw=spine_yaw,
            head_pitch=head_pitch,
            head_yaw=head_yaw,
            ankle_L=ankle_L, foot_yaw_L=fy_L,
            ankle_R=ankle_R, foot_yaw_R=fy_R,
            hand_L_ik=hand_L_ik,
            elbow_pole_L=elb_pole_L,
            hand_L_fk=(0.12, 0.16, 0.32),
            hand_R_ik=hand_R_ik,
            elbow_pole_R=elb_pole_R,
            hand_R_fk=(0.12, 0.16, 0.32),
            skirt_swing_F=skirt_F, skirt_swing_B=skirt_B,
            amphora_pos=amp_pos,
            amphora_axis=amp_axis,
            amphora_x_hint=amp_x_hint,
        )
        return targets

    def eval_turn_180(frame_idx, total_frames=16):
        """
        True 3D continuous 180° body pivot (16 frames):
          - Starts at right-facing azimuth 15° (yaw = -15°),
          - Pivots smoothly through front-3/4 azimuth 90° (yaw = -90°, chest facing camera!),
          - Finishes cleanly at left-facing azimuth 165° (yaw = -165°)!
        Natural head-leads -> shoulders -> hips -> stepping pivot feet!
        Amphora remains physically anchored to the SAME left shoulder throughout the entire 3D turn!
        """
        t = frame_idx / float(total_frames - 1)
        s = t * t * (3.0 - 2.0 * t)

        az_pelvis = 15.0 + 150.0 * s
        s_head = min(1.0, t * 1.18)
        s_head = s_head * s_head * (3.0 - 2.0 * s_head)
        s_chest = min(1.0, t * 1.08)
        s_chest = s_chest * s_chest * (3.0 - 2.0 * s_chest)

        az_chest = 15.0 + 150.0 * s_chest
        az_head = 15.0 + 150.0 * s_head

        yaw_pelvis = math.radians(-az_pelvis)
        spine_yaw = math.radians(-(az_chest - az_pelvis))
        head_yaw = math.radians(-(az_head - az_chest))

        def step_arc(t_val, t0, t1):
            if t_val <= t0:
                return 0.0, 0.0
            if t_val >= t1:
                return 1.0, 0.0
            u = (t_val - t0) / (t1 - t0)
            su = u * u * (3.0 - 2.0 * u)
            lift = 0.085 * math.sin(math.pi * u)
            return su, lift

        sr, lift_R = step_arc(t, 0.12, 0.54)
        sl, lift_L = step_arc(t, 0.50, 0.92)

        ang_R = math.radians(-105.0 - 150.0 * sr)
        ang_L = math.radians(+75.0 - 150.0 * sl)
        rad_step = 0.135
        ankle_R = Vector((rad_step * math.cos(ang_R), rad_step * math.sin(ang_R), Z_ANKLE + lift_R))
        ankle_L = Vector((rad_step * math.cos(ang_L), rad_step * math.sin(ang_L), Z_ANKLE + lift_L))

        fy_R = math.radians(-(15.0 + 150.0 * sr))
        fy_L = math.radians(-(15.0 + 150.0 * sl))

        pelvis_z = 0.905 - 0.032 * math.sin(math.pi * t) - 0.015 * math.sin(2.0 * math.pi * t)
        spine_pitch = 0.12 + 0.04 * math.sin(math.pi * t)

        # Free right arm opens naturally outward to side for balance (keeps tunic & belt buckle 100% clear!)
        bal = math.sin(math.pi * t)
        arm_R_fk = (-0.08 + 0.14 * bal, 0.18 + 0.24 * bal, 0.28 + 0.14 * bal)

        _, aux = build_human_pose(
            yaw_rad=yaw_pelvis,
            pelvis_pos=Vector((0.0, 0.0, pelvis_z)),
            spine_pitch=spine_pitch,
            spine_yaw=spine_yaw,
            head_yaw=head_yaw,
            ankle_L=ankle_L, foot_yaw_L=fy_L,
            ankle_R=ankle_R, foot_yaw_R=fy_R,
        )
        sh_L = aux["sh_L"]
        fwd = aux["sp_up_fwd"]
        left = aux["sp_up_left"]
        up = aux["sp_up_up"]

        # Exact same physical left shoulder mount as walk_carry -> smooth transition & face stays clear at 165°!
        amp_axis = (fwd * 0.92 + up * 0.38 - left * 0.04).normalized()
        amp_pos = sh_L + up * 0.162 + left * 0.088 - amp_axis * 0.35
        hand_L_target = amp_pos + amp_axis * 0.56 - up * 0.055 + left * 0.020
        elbow_pole_L = fwd * 0.55 + left * 0.80 - up * 0.45

        skirt_lag = 0.22 * math.sin(math.pi * t)
        targets, _ = build_human_pose(
            yaw_rad=yaw_pelvis,
            pelvis_pos=Vector((0.0, 0.0, pelvis_z)),
            spine_pitch=spine_pitch,
            spine_yaw=spine_yaw,
            head_pitch=-0.06,
            head_yaw=head_yaw,
            ankle_L=ankle_L, foot_yaw_L=fy_L,
            ankle_R=ankle_R, foot_yaw_R=fy_R,
            hand_L_ik=hand_L_target,
            elbow_pole_L=elbow_pole_L,
            hand_R_fk=arm_R_fk,
            skirt_swing_F=0.16, skirt_swing_B=-0.12,
            skirt_swing_L=skirt_lag, skirt_swing_R=-skirt_lag,
            amphora_pos=amp_pos,
            amphora_axis=amp_axis,
            amphora_x_hint=up,
        )
        return targets

    def eval_smith_hammer(frame_idx, total_frames=24):
        """
        Heavy Bronze-Age Blacksmith Hammering Cycle (24 frames, explosive game-feel timing!):
          Frames  0..7 : Slow weighty coiled overhead wind-up (torso arches back, elbow cocked high behind head, plenty of headroom!)
          Frames  8..10: Explosive 3-frame snap downswing!
          Frames 11..12: 2-frame Anvil Hit-Stop & Impact Compression + fiery orange-gold ember flash & sparks!
          Frames 13..23: Heavy rebound, tired arm drop & exhale settle back to ready stance!
        """
        base_x = -0.22
        yaw_body = math.radians(-18.0)

        ankle_L = Vector((base_x + 0.16, +0.16, Z_ANKLE))
        ankle_R = Vector((base_x - 0.14, -0.15, Z_ANKLE))
        fy_L = math.radians(-10.0)
        fy_R = math.radians(-28.0)

        def ease_io(t):
            t = max(0.0, min(1.0, t))
            return t * t * (3.0 - 2.0 * t)

        def ease_out(t):
            t = max(0.0, min(1.0, t))
            return 1.0 - (1.0 - t) ** 3

        # Coiled athletic hammer arc:
        # At wind-up peak, wrist sits just behind/above crown (`Z=1.74`) and hammer head tilts back over shoulder (`Z~1.96`) -> 24px headroom + massive kinetic coil!
        p_ready   = Vector((base_x + 0.40, -0.11, 1.06))
        p_wind_hi = Vector((base_x - 0.08, -0.20, 1.72))
        p_strike  = Vector((anvil_hit_pt.x - 0.30, anvil_hit_pt.y - 0.02, anvil_hit_pt.z + 0.095))
        p_rebound = Vector((base_x + 0.35, -0.14, 1.24))

        d_ready   = Vector(( 0.88,  0.08,  0.46)).normalized()
        d_wind_hi = Vector((-0.82, -0.04,  0.57)).normalized()
        d_strike  = Vector(( 0.99,  0.04, -0.09)).normalized()
        d_rebound = Vector(( 0.78,  0.06,  0.62)).normalized()

        impact_intensity = 0.0

        if frame_idx <= 7:
            # --- Frames 0..7: Slow Weighty Coiled Overhead Wind-Up ---
            t = frame_idx / 7.0
            s = ease_out(t)
            arc_mid = Vector((base_x + 0.24, -0.26, 1.54))
            hand_R_pos = (1-s)**2 * p_ready + 2*(1-s)*s * arc_mid + s**2 * p_wind_hi
            ham_dir = (d_ready.lerp(d_wind_hi, s)).normalized()

            pelvis_z = 0.890 + 0.028 * s
            pelvis_x = base_x - 0.050 * s
            spine_pitch = 0.16 - 0.36 * s
            spine_yaw = -0.34 * s
            head_pitch = -0.08 * s
            head_yaw = 0.26 * s
            skirt_F = 0.18 + 0.10 * s
            skirt_B = -0.12 - 0.10 * s
        elif frame_idx <= 10:
            # --- Frames 8..10: EXPLOSIVE 3-Frame Snap Downswing! ---
            t = (frame_idx - 7.0) / 3.0
            s = t ** 1.45
            arc_slam = Vector((base_x + 0.42, -0.12, 1.60))
            hand_R_pos = (1-s)**2 * p_wind_hi + 2*(1-s)*s * arc_slam + s**2 * p_strike
            ham_dir = (d_wind_hi.lerp(d_strike, s)).normalized()

            pelvis_z = 0.918 - 0.108 * s
            pelvis_x = base_x - 0.050 + 0.120 * s
            spine_pitch = -0.20 + 0.58 * s
            spine_yaw = -0.34 + 0.56 * s
            head_pitch = -0.08 + 0.24 * s
            head_yaw = 0.26 - 0.36 * s
            skirt_F = 0.28 + 0.26 * s
            skirt_B = -0.22 - 0.10 * s
            impact_intensity = 0.35 if frame_idx == 10 else 0.0
        elif frame_idx <= 12:
            # --- Frames 11..12: 2-Frame Hit-Stop & Impact Compression! ---
            comp = 1.0 if frame_idx == 11 else 0.88
            hand_R_pos = p_strike + Vector((0.0, 0.0, -0.012 * comp))
            ham_dir = d_strike
            pelvis_z = 0.805 - 0.020 * comp
            pelvis_x = base_x + 0.072
            spine_pitch = 0.40 + 0.04 * comp
            spine_yaw = 0.24
            head_pitch = 0.18
            head_yaw = -0.12
            skirt_F = 0.56
            skirt_B = -0.32
            impact_intensity = 1.0 if frame_idx == 11 else 0.78
        else:
            # --- Frames 13..23: Heavy Rebound, Exhale & Settle Back to Ready ---
            t = (frame_idx - 12.0) / 11.0
            if t < 0.32:
                u = ease_out(t / 0.32)
                hand_R_pos = p_strike.lerp(p_rebound, u)
                ham_dir = d_strike.lerp(d_rebound, u).normalized()
            else:
                u = ease_io((t - 0.32) / 0.68)
                hand_R_pos = p_rebound.lerp(p_ready, u)
                ham_dir = d_rebound.lerp(d_ready, u).normalized()

            s_rec = ease_io(t)
            pelvis_z = 0.805 + 0.085 * s_rec
            pelvis_x = base_x + 0.072 * (1.0 - s_rec)
            spine_pitch = 0.40 * (1.0 - s_rec) + 0.16 * s_rec
            spine_yaw = 0.24 * (1.0 - s_rec)
            head_pitch = 0.18 * (1.0 - s_rec)
            head_yaw = -0.12 * (1.0 - s_rec)
            skirt_F = 0.56 * (1.0 - s_rec) + 0.18 * s_rec
            skirt_B = -0.32 * (1.0 - s_rec) - 0.12 * s_rec
            impact_intensity = 0.32 if frame_idx == 13 else 0.0

        recoil = Vector((-0.014, 0.0, -0.012)) * impact_intensity
        tongs_hand_pt = anvil_hit_pt + Vector((-0.38, 0.08, 0.02)) + recoil
        tongs_dir = (anvil_hit_pt - tongs_hand_pt).normalized()

        # Coiled elbow bends cleanly forward-outward during overhead wind-up!
        elbow_pole_R = Vector((0.55, -0.82, 0.22)) if frame_idx <= 7 else Vector((-0.20, -0.95, -0.15))
        elbow_pole_L = Vector((-0.35, +0.85, -0.40))

        targets, _ = build_human_pose(
            yaw_rad=yaw_body,
            pelvis_pos=Vector((pelvis_x, 0.0, pelvis_z)),
            spine_pitch=spine_pitch,
            spine_yaw=spine_yaw,
            head_pitch=head_pitch,
            head_yaw=head_yaw,
            ankle_L=ankle_L, foot_yaw_L=fy_L,
            ankle_R=ankle_R, foot_yaw_R=fy_R,
            hand_L_ik=tongs_hand_pt,
            elbow_pole_L=elbow_pole_L,
            hand_R_ik=hand_R_pos,
            elbow_pole_R=elbow_pole_R,
            skirt_swing_F=skirt_F, skirt_swing_B=skirt_B,
            hammer_dir=ham_dir,
            hammer_up=Vector((0, 0, 1)),
            tongs_dir=tongs_dir,
            tongs_up=Vector((0, 0, 1)),
        )
        return targets, impact_intensity

    # -----------------------------------------------------------------------
    # 11. Two-Pass Render Loop (Pass 1: 16spp Albedo PNG, Pass 2: 1spp Camera-Space Normal EXR -> .f32)
    # -----------------------------------------------------------------------
    def set_visibility(objs, visible):
        for o in objs:
            o.hide_render = not visible
            o.hide_viewport = not visible

    # Pre-configure Compositor for Pass 2 EXR Normal Export
    scene.use_nodes = True
    nt_comp = scene.node_tree
    nt_comp.nodes.clear()
    rl_node = nt_comp.nodes.new("CompositorNodeRLayers")
    comp_out = nt_comp.nodes.new("CompositorNodeComposite")
    nt_comp.links.new(rl_node.outputs["Image"], comp_out.inputs["Image"])

    norm_fout = nt_comp.nodes.new("CompositorNodeOutputFile")
    norm_fout.format.file_format = "OPEN_EXR"
    norm_fout.format.color_depth = "32"
    norm_fout.base_path = str(work_dir)
    norm_fout.file_slots[0].path = "tmp_norm_"
    norm_link = None

    cam_rot_inv = cam_obj.matrix_world.to_3x3().inverted()

    def render_dual_pass(action_name, frame_idx, out_albedo_png, out_norm_f32):
        # --- PASS 1: Painterly Cycles Albedo (16 spp, supersampled) ---
        bpy.context.view_layer.use_pass_normal = False
        norm_fout.mute = True
        scene.cycles.samples = albedo_samples
        scene.render.resolution_x = RENDER_ALBEDO_SIZE
        scene.render.resolution_y = RENDER_ALBEDO_SIZE
        scene.render.filepath = str(out_albedo_png)
        bpy.ops.render.render(write_still=True)

        # --- PASS 2: Pure 1-spp Camera-Space 3D Normal Pass via Compositor EXR ---
        bpy.context.view_layer.use_pass_normal = True
        norm_fout.mute = False
        norm_fout.file_slots[0].path = f"exr_{action_name}_{frame_idx:03d}_"
        # Ensure Normal socket is linked
        if not norm_fout.inputs[0].is_linked:
            nt_comp.links.new(rl_node.outputs["Normal"], norm_fout.inputs[0])
        scene.cycles.samples = 1
        scene.render.resolution_x = RENDER_NORMAL_SIZE
        scene.render.resolution_y = RENDER_NORMAL_SIZE
        scene.frame_set(1)
        scene.render.filepath = str(work_dir / "_tmp_nrgb.png")
        bpy.ops.render.render(write_still=True)

        exr_path = work_dir / f"exr_{action_name}_{frame_idx:03d}_0001.exr"
        img = bpy.data.images.load(str(exr_path), check_existing=False)
        n_floats = len(img.pixels)
        raw_buf = array.array("f", [0.0] * n_floats)
        img.pixels.foreach_get(raw_buf)
        bpy.data.images.remove(img)
        if exr_path.exists():
            exr_path.unlink()

        # Transform World-space Normal -> Camera-space Normal (+X right, +Y up, +Z toward camera)
        # Matrix multiplication inlined for speed (zero numpy dependency inside Blender!)
        m00, m01, m02 = cam_rot_inv[0][0], cam_rot_inv[0][1], cam_rot_inv[0][2]
        m10, m11, m12 = cam_rot_inv[1][0], cam_rot_inv[1][1], cam_rot_inv[1][2]
        m20, m21, m22 = cam_rot_inv[2][0], cam_rot_inv[2][1], cam_rot_inv[2][2]

        out_buf = array.array("f", [0.0] * n_floats)
        for p in range(0, n_floats, 4):
            wx = raw_buf[p]
            wy = raw_buf[p + 1]
            wz = raw_buf[p + 2]
            if wx == 0.0 and wy == 0.0 and wz == 0.0:
                continue
            cx = m00 * wx + m01 * wy + m02 * wz
            cy = m10 * wx + m11 * wy + m12 * wz
            cz = m20 * wx + m21 * wy + m22 * wz
            ln = math.sqrt(cx * cx + cy * cy + cz * cz)
            if ln > 1e-6:
                inv_l = 1.0 / ln
                out_buf[p]     = cx * inv_l
                out_buf[p + 1] = cy * inv_l
                out_buf[p + 2] = cz * inv_l
                out_buf[p + 3] = 1.0

        with open(out_norm_f32, "wb") as f:
            out_buf.tofile(f)

    # -----------------------------------------------------------------------
    # 12. Execute Requested Actions & Measure Exact Camera-Projected Root Motion
    # -----------------------------------------------------------------------
    meta_out = {
        "cellSize": CELL_SIZE,
        "anchorPx": ANCHOR_PX,
        "charHeightPx": round(char_height_px, 2),
        "pixelsPerMeter": round(pixels_per_meter, 3),
        "camera": {
            "pitchDownDeg": CAM_PITCH_DOWN_DEG,
            "focalMm": CAM_FOCAL_MM,
            "distanceM": CAM_DIST_M,
        },
        "normalConvention": "+X_right_+Y_up_+Z_cam",
        "actions": {},
    }

    for action_name in actions_to_render:
        spec = ACTIONS_SPEC[action_name]
        n_frames = spec["frames"]
        t_act = time.time()

        # Select frames (all frames normally, or 4 representative key poses in --preview!)
        if preview_mode:
            if action_name == "turn_180":
                frame_list = [0, 5, 10, 15]
            elif action_name == "smith_hammer":
                frame_list = [0, 6, 11, 17]
            elif action_name == "work_cycle":
                frame_list = [4, 10, 15, 21]
            else:
                frame_list = [0, 6, 12, 18]
        else:
            frame_list = list(range(n_frames))

        # Toggle prop visibility per action
        show_amphora = action_name in ("walk_carry", "work_cycle", "turn_180")
        show_smith = action_name == "smith_hammer"
        set_visibility(amphora_objs, show_amphora)
        set_visibility(smith_objs, show_smith)
        set_visibility([sparks_obj], False)
        ingot_ldata.energy = 0.0

        # Precompute gait foot contact points across ALL n_frames for exact rootMotionDxPx!
        root_dx_px = [0.0] * n_frames
        foot_events = {}
        if action_name in ("walk_carry", "walk_empty"):
            heavy = action_name == "walk_carry"
            stride_len = 1.18 if heavy else 1.40
            contacts = []
            for fi in range(n_frames):
                _, info = eval_walk_gait(fi / float(n_frames), stride_len, heavy=heavy)
                contacts.append(info)

            # Exact camera-projected screen-X displacement of the planted stance foot from frame fi -> (fi+1)%N
            for fi in range(n_frames):
                c0 = contacts[fi]
                c1 = contacts[(fi + 1) % n_frames]
                # Pick foot that is in stance at BOTH fi and fi+1 (guaranteed by 56% stance double-support!)
                if c0["stance_L"] and c1["stance_L"]:
                    p0, p1 = c0["contact_L"], c1["contact_L"]
                elif c0["stance_R"] and c1["stance_R"]:
                    p0, p1 = c0["contact_R"], c1["contact_R"]
                else:
                    # Fallback to whichever is in stance at fi
                    p0, p1 = (c0["contact_L"], c1["contact_L"]) if c0["stance_L"] else (c0["contact_R"], c1["contact_R"])
                x0 = world_to_camera_view(scene, cam_obj, p0).x * CELL_SIZE
                x1 = world_to_camera_view(scene, cam_obj, p1).x * CELL_SIZE
                dx = max(0.01, x0 - x1)
                root_dx_px[fi] = round(dx, 3)

            foot_events = {
                "leftContact": [0],
                "rightLift": [1],
                "rightContact": [12],
                "leftLift": [13],
            }
        elif action_name == "work_cycle":
            foot_events = {"squatPlant": [0, 5], "hoistDrive": [6, 11], "setDown": [12, 17], "wipeBrow": [18, 23]}
        elif action_name == "turn_180":
            foot_events = {"rightPivotStep": [2, 8], "leftPivotStep": [8, 14]}
        elif action_name == "smith_hammer":
            foot_events = {"brace": [6, 10], "impact": [11, 12]}

        act_dir = work_dir / action_name
        act_dir.mkdir(parents=True, exist_ok=True)

        for fi in frame_list:
            if action_name in ("walk_carry", "walk_empty"):
                heavy = action_name == "walk_carry"
                stride_len = 1.18 if heavy else 1.40
                targets, _ = eval_walk_gait(fi / float(n_frames), stride_len, heavy=heavy)
            elif action_name == "work_cycle":
                targets = eval_work_cycle(fi, n_frames)
            elif action_name == "turn_180":
                targets = eval_turn_180(fi, n_frames)
            elif action_name == "smith_hammer":
                targets, impact_k = eval_smith_hammer(fi, n_frames)
                # Flare glowing ingot light + ember spark burst on impact frames 11..13!
                set_visibility([sparks_obj], fi in (11, 12, 13))
                if fi in (11, 12, 13):
                    s_scale = 1.0 if fi == 11 else (1.28 if fi == 12 else 1.50)
                    sparks_obj.scale = (s_scale, s_scale, s_scale)
                ingot_ldata.energy = 16.0 + 40.0 * impact_k
                # Modulate ingot shader emission intensity on impact!
                for node in mat_hot_ingot.node_tree.nodes:
                    if node.type == "BSDF_PRINCIPLED" and "Emission Strength" in node.inputs:
                        node.inputs["Emission Strength"].default_value = 2.2 + 4.2 * impact_k
            else:
                raise ValueError(f"Unknown action: {action_name}")

            apply_pose(targets)
            out_albedo = act_dir / f"albedo_{fi:03d}.png"
            out_norm = act_dir / f"norm_{fi:03d}.f32"
            render_dual_pass(action_name, fi, out_albedo, out_norm)

        cycle_dist = round(sum(root_dx_px), 3)
        act_meta = dict(spec)
        act_meta["cycleDistancePx"] = cycle_dist
        act_meta["rootMotionDxPx"] = root_dx_px
        act_meta["footEvents"] = foot_events
        if action_name == "work_cycle":
            act_meta["phases"] = {"squat": [0, 5], "hoist": [6, 11], "setDown": [12, 17], "wipeBrow": [18, 23]}
        elif action_name == "smith_hammer":
            act_meta["phases"] = {"windUp": [0, 7], "downswing": [8, 10], "hitStop": [11, 12], "rebound": [13, 23]}
        meta_out["actions"][action_name] = act_meta
        print(f"[Blender] Finished {action_name} ({len(frame_list)} frames) in {time.time()-t_act:.1f}s | cycleDistancePx={cycle_dist}")

    with open(work_dir / "blender_meta.json", "w", encoding="utf-8") as f:
        json.dump(meta_out, f, indent=2)
    print(f"[Blender] Total render time: {time.time()-t_start:.1f}s")


# ===========================================================================
# OUTER PYTHON ORCHESTRATOR + PAINTERLY OIL-IMPASTO POST-PASS & PACKER
# ===========================================================================
def painterly_oil_postpass(albedo_rgba_hi, norm_cam_256):
    """
    Transforms supersampled Cycles albedo + 1-spp camera-space normal into:
      1. Hand-painted Bronze-Age oil-impasto 256×256 RGBA sprite matching Starfire's `l3_river_clean/base.webp`!
      2. Clean dilated, unit-length 256×256 camera-space Normal Map RGBA matching exact final alpha!
    """
    import cv2
    import numpy as np

    # --- 1. Unpremultiply & Bleed Foreground RGB into Transparent Margin (prevents black halo!) ---
    rgb_hi = albedo_rgba_hi[:, :, :3].astype(np.float32)
    alpha_hi = albedo_rgba_hi[:, :, 3].astype(np.float32) / 255.0

    fg_mask = (alpha_hi > 0.25).astype(np.uint8)
    if np.any(fg_mask):
        _, labels = cv2.distanceTransformWithLabels(1 - fg_mask, cv2.DIST_L2, 3, labelType=cv2.DIST_LABEL_PIXEL)
        fg_coords = np.argwhere(fg_mask > 0)
        nearest_idx = np.clip(labels - 1, 0, len(fg_coords) - 1)
        nearest_y = fg_coords[nearest_idx, 0]
        nearest_x = fg_coords[nearest_idx, 1]
        rgb_bleed = rgb_hi[nearest_y, nearest_x]
        solid = (alpha_hi > 0.85)[:, :, None]
        rgb_clean = np.where(solid, rgb_hi, rgb_bleed)
    else:
        rgb_clean = rgb_hi

    # --- 2. Edge-Preserving Oil-Impasto Brushstroke Stylization (at supersampled resolution!) ---
    bgr_u8 = np.clip(rgb_clean[:, :, ::-1], 0, 255).astype(np.uint8)

    # Multi-pass bilateral oil-plane consolidation (creamy painted brushwork + crisp anatomy edges!)
    oil = cv2.bilateralFilter(bgr_u8, d=7, sigmaColor=22, sigmaSpace=6)
    oil = cv2.bilateralFilter(oil, d=5, sigmaColor=16, sigmaSpace=5)

    # Subtle painterly impasto clarity (lifts sculpted planes & brush edges)
    blur_s = cv2.GaussianBlur(oil, (0, 0), sigmaX=1.5)
    impasto = cv2.addWeighted(oil, 1.24, blur_s, -0.24, 0)

    # --- 3. Warm Sunlit / Rich Umber Shadow Bronze-Age Oil Color Grade ---
    rgb_f = impasto[:, :, ::-1].astype(np.float32) / 255.0
    lum = 0.299 * rgb_f[:, :, 0] + 0.587 * rgb_f[:, :, 1] + 0.114 * rgb_f[:, :, 2]

    # Balanced S-curve contrast matching AgX painterly dynamic range (zero blown yellows!)
    rgb_graded = np.clip((rgb_f - 0.48) * 1.12 + 0.495, 0.0, 1.0)
    hi_w = np.clip((lum - 0.50) / 0.50, 0.0, 1.0)[:, :, None]
    sh_w = np.clip((0.46 - lum) / 0.46, 0.0, 1.0)[:, :, None]
    rgb_graded[:, :, 0:1] = np.clip(rgb_graded[:, :, 0:1] + 0.022 * hi_w + 0.016 * sh_w, 0.0, 1.0)
    rgb_graded[:, :, 1:2] = np.clip(rgb_graded[:, :, 1:2] + 0.008 * hi_w - 0.004 * sh_w, 0.0, 1.0)
    rgb_graded[:, :, 2:3] = np.clip(rgb_graded[:, :, 2:3] - 0.012 * hi_w - 0.012 * sh_w, 0.0, 1.0)

    # Rich Mediterranean oil pigment saturation (+14% to harmonize with l3_river_clean/base.webp)
    lum_g = (0.299 * rgb_graded[:, :, 0] + 0.587 * rgb_graded[:, :, 1] + 0.114 * rgb_graded[:, :, 2])[:, :, None]
    rgb_graded = np.clip(lum_g + (rgb_graded - lum_g) * 1.15, 0.0, 1.0)

    # --- 4. Crisp Downsample to 256×256 ---
    rgb_256 = cv2.resize(rgb_graded, (CELL_SIZE, CELL_SIZE), interpolation=cv2.INTER_AREA)
    alpha_256 = cv2.resize(alpha_hi, (CELL_SIZE, CELL_SIZE), interpolation=cv2.INTER_AREA)

    # --- 5. Process 1-spp Camera-Space 3D Normal Map (+X right, +Y up, +Z cam) ---
    n_xyz = norm_cam_256[:, :, :3].copy()
    n_valid = (norm_cam_256[:, :, 3] > 0.5).astype(np.uint8)

    if np.any(n_valid):
        _, n_labels = cv2.distanceTransformWithLabels(1 - n_valid, cv2.DIST_L2, 3, labelType=cv2.DIST_LABEL_PIXEL)
        n_coords = np.argwhere(n_valid > 0)
        n_idx = np.clip(n_labels - 1, 0, len(n_coords) - 1)
        ny_map = n_coords[n_idx, 0]
        nx_map = n_coords[n_idx, 1]
        n_filled = n_xyz[ny_map, nx_map]
        n_xyz = np.where(n_valid[:, :, None] > 0, n_xyz, n_filled)
    else:
        n_xyz[:, :, 0] = 0.0
        n_xyz[:, :, 1] = 0.0
        n_xyz[:, :, 2] = 1.0

    n_xyz[:, :, 2] = np.maximum(n_xyz[:, :, 2], 0.04)
    n_len = np.linalg.norm(n_xyz, axis=2, keepdims=True)
    n_xyz = np.divide(n_xyz, np.maximum(n_len, 1e-6))

    # --- 6. Subtle Hand-Inked Warm-Umber Interior Creases (from 3D Normal Discontinuity!) ---
    gx = cv2.Sobel(n_xyz, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(n_xyz, cv2.CV_32F, 0, 1, ksize=3)
    n_grad = np.sqrt(np.sum(gx * gx + gy * gy, axis=2))
    interior_mask = (alpha_256 > 0.78).astype(np.float32)
    # Detect pure incandescent molten sparks/ingot core so ink never darkens fiery sparks (while preserving forearm contour!)
    lum_256 = 0.299 * rgb_256[:, :, 0] + 0.587 * rgb_256[:, :, 1] + 0.114 * rgb_256[:, :, 2]
    emissive_suppress = np.clip((lum_256 - 0.90) / 0.08, 0.0, 1.0)
    crease = np.clip((n_grad - 1.05) / 1.95, 0.0, 1.0) * interior_mask * (1.0 - emissive_suppress) * 0.36
    ink_col = np.array([38.0 / 255.0, 23.0 / 255.0, 15.0 / 255.0], dtype=np.float32)
    rgb_inked = rgb_256 * (1.0 - crease[:, :, None]) + ink_col * crease[:, :, None]

    # --- 7. Crisp 1px Dark Warm-Umber Silhouette Contour Outline (sparks stay fiery gold!) ---
    kernel_3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    dilated_a = cv2.dilate(alpha_256, kernel_3, iterations=1)
    eroded_a = cv2.erode(alpha_256, kernel_3, iterations=1)
    # Dilate emissive mask slightly so outer border of sparks doesn't get dark umber ink
    spark_guard = cv2.dilate(emissive_suppress, kernel_3, iterations=1)

    rim_outer = np.clip(dilated_a - alpha_256, 0.0, 1.0) * (1.0 - spark_guard)
    rim_inner = np.clip(alpha_256 - eroded_a, 0.0, 1.0) * 0.36 * (1.0 - spark_guard)
    outline_mix = np.clip(rim_outer * 0.90 + rim_inner * 0.50, 0.0, 0.86)

    final_alpha = np.clip(alpha_256 + rim_outer * 0.82, 0.0, 1.0)
    final_rgb = rgb_inked * (1.0 - outline_mix[:, :, None]) + ink_col * outline_mix[:, :, None]

    final_alpha = np.where(final_alpha < 0.02, 0.0, final_alpha)
    final_rgb = np.where(final_alpha[:, :, None] > 0.0, final_rgb, 0.0)

    albedo_out = np.zeros((CELL_SIZE, CELL_SIZE, 4), dtype=np.uint8)
    albedo_out[:, :, :3] = np.clip(np.round(final_rgb * 255.0), 0, 255).astype(np.uint8)
    albedo_out[:, :, 3] = np.clip(np.round(final_alpha * 255.0), 0, 255).astype(np.uint8)

    # --- 8. Encode Normal Map RGBA (neutral (128,128,255) outside alpha, exact albedo alpha!) ---
    norm_rgb_f = np.clip(n_xyz * 0.5 + 0.5, 0.0, 1.0)
    norm_out = np.zeros((CELL_SIZE, CELL_SIZE, 4), dtype=np.uint8)
    vis = (albedo_out[:, :, 3] > 0)[:, :, None]
    enc_u8 = np.clip(np.round(norm_rgb_f * 255.0), 0, 255).astype(np.uint8)
    neutral = np.array([128, 128, 255], dtype=np.uint8)
    norm_out[:, :, :3] = np.where(vis, enc_u8, neutral)
    norm_out[:, :, 3] = albedo_out[:, :, 3]

    return albedo_out, norm_out


def run_orchestrator(args):
    import numpy as np
    from PIL import Image

    repo_root = Path(__file__).resolve().parents[2]
    out_dir = repo_root / "exp_anim_lab" / "assets" / "blender_worker"
    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir = Path("/tmp/starfire_blender_worker")
    if work_dir.exists() and not args.skip_render:
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    actions = [a.strip() for a in args.actions.split(",") if a.strip()]
    for a in actions:
        if a not in ACTIONS_SPEC:
            raise SystemExit(f"Unknown action '{a}'. Valid: {list(ACTIONS_SPEC.keys())}")

    t0 = time.time()
    if not args.skip_render:
        cmd = [
            "blender",
            "--background",
            "--python",
            str(Path(__file__).resolve()),
            "--",
            "--blender-worker",
            "--work-dir", str(work_dir),
            "--actions", ",".join(actions),
            "--samples", str(args.samples),
        ]
        if args.preview:
            cmd.append("--preview")
        print("[Pipeline] Launching Blender 4.0:", " ".join(cmd))
        proc = subprocess.run(cmd, check=False)
        if proc.returncode != 0:
            raise SystemExit(f"Blender worker failed with exit code {proc.returncode}")

    t_post = time.time()
    bmeta_path = work_dir / "blender_meta.json"
    with open(bmeta_path, "r", encoding="utf-8") as f:
        bmeta = json.load(f)

    if args.preview:
        # Pack a diagnostic 4-column × len(actions)-row preview sheet (both albedo and normal!)
        preview_dir = Path("/tmp/starfire_blender_worker_preview")
        preview_dir.mkdir(parents=True, exist_ok=True)
        rows = len(actions)
        cols = 4
        sheet_alb = Image.new("RGBA", (cols * CELL_SIZE, rows * CELL_SIZE), (0, 0, 0, 0))
        sheet_nrm = Image.new("RGBA", (cols * CELL_SIZE, rows * CELL_SIZE), (0, 0, 0, 0))
        for r_idx, act in enumerate(actions):
            act_dir = work_dir / act
            albedo_files = sorted(act_dir.glob("albedo_*.png"))
            for c_idx, af in enumerate(albedo_files[:cols]):
                fi = int(af.stem.split("_")[1])
                nf = act_dir / f"norm_{fi:03d}.f32"
                alb_hi = np.array(Image.open(af).convert("RGBA"))
                n_raw = np.fromfile(nf, dtype=np.float32).reshape((RENDER_NORMAL_SIZE, RENDER_NORMAL_SIZE, 4))
                n_topdown = n_raw[::-1, :, :]  # flip Blender bottom-up -> top-down!
                alb_256, nrm_256 = painterly_oil_postpass(alb_hi, n_topdown)
                sheet_alb.paste(Image.fromarray(alb_256), (c_idx * CELL_SIZE, r_idx * CELL_SIZE))
                sheet_nrm.paste(Image.fromarray(nrm_256), (c_idx * CELL_SIZE, r_idx * CELL_SIZE))
        p_alb = preview_dir / "preview_albedo.png"
        p_nrm = preview_dir / "preview_normal.png"
        sheet_alb.save(p_alb)
        sheet_nrm.save(p_nrm)
        print(f"[Preview] Saved diagnostic sheets:\n  {p_alb}\n  {p_nrm}")
        print(f"[Preview] Total elapsed: {time.time()-t0:.1f}s")
        return

    # Production pack: merge with existing worker_24f_meta.json if running a subset of actions!
    meta_path = out_dir / "worker_24f_meta.json"
    if meta_path.exists():
        with open(meta_path, "r", encoding="utf-8") as f:
            final_meta = json.load(f)
    else:
        final_meta = {"version": "1.0", "generator": "exp_anim_lab/tools/build_blender_worker_24f.py", "actions": {}}

    for k in ("cellSize", "anchorPx", "charHeightPx", "pixelsPerMeter", "camera", "normalConvention"):
        final_meta[k] = bmeta[k]

    for act in actions:
        spec = ACTIONS_SPEC[act]
        n_frames = spec["frames"]
        cols = spec["cols"]
        rows = spec["rows"]
        sheet_alb = Image.new("RGBA", (cols * CELL_SIZE, rows * CELL_SIZE), (0, 0, 0, 0))
        sheet_nrm = Image.new("RGBA", (cols * CELL_SIZE, rows * CELL_SIZE), (0, 0, 0, 0))
        act_dir = work_dir / act

        for fi in range(n_frames):
            af = act_dir / f"albedo_{fi:03d}.png"
            nf = act_dir / f"norm_{fi:03d}.f32"
            alb_hi = np.array(Image.open(af).convert("RGBA"))
            n_raw = np.fromfile(nf, dtype=np.float32).reshape((RENDER_NORMAL_SIZE, RENDER_NORMAL_SIZE, 4))
            n_topdown = n_raw[::-1, :, :]  # Blender bottom-up -> top-down!
            alb_256, nrm_256 = painterly_oil_postpass(alb_hi, n_topdown)
            gx = (fi % cols) * CELL_SIZE
            gy = (fi // cols) * CELL_SIZE
            sheet_alb.paste(Image.fromarray(alb_256), (gx, gy))
            sheet_nrm.paste(Image.fromarray(nrm_256), (gx, gy))

        alb_path = out_dir / spec["sheet"]
        nrm_path = out_dir / spec["normalSheet"]
        # High-quality painterly WebP for albedo; strictly LOSSLESS WebP for normal maps!
        sheet_alb.save(alb_path, format="WEBP", quality=92, method=6)
        sheet_nrm.save(nrm_path, format="WEBP", lossless=True, quality=100, method=6)

        final_meta["actions"][act] = bmeta["actions"][act]
        print(f"[Pack] {act}: {alb_path.name} ({alb_path.stat().st_size/1024:.1f} KB) | "
              f"{nrm_path.name} ({nrm_path.stat().st_size/1024:.1f} KB) | "
              f"cycleDistancePx={bmeta['actions'][act]['cycleDistancePx']}")

    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(final_meta, f, indent=2)
    print(f"[Meta] Wrote {meta_path} ({meta_path.stat().st_size} bytes)")
    print(f"[Pipeline] Post-pass & pack time: {time.time()-t_post:.1f}s | Total time: {time.time()-t0:.1f}s")

    if not args.keep_tmp and work_dir.exists():
        shutil.rmtree(work_dir)


def main():
    # Split args after `--` when invoked inside Blender
    if "--" in sys.argv:
        argv = sys.argv[sys.argv.index("--") + 1:]
    else:
        argv = sys.argv[1:]

    parser = argparse.ArgumentParser(description="Starfire Blender 4.0 24fps Painterly Worker Pipeline")
    parser.add_argument("--blender-worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--work-dir", default="/tmp/starfire_blender_worker", help="Temporary scratch dir")
    parser.add_argument("--actions", default="walk_carry,walk_empty,work_cycle,turn_180,smith_hammer")
    parser.add_argument("--samples", type=int, default=16, help="Cycles samples per pixel for albedo pass")
    parser.add_argument("--preview", action="store_true", help="Render 4 key poses per action into /tmp preview sheets")
    parser.add_argument("--skip-render", action="store_true", help="Re-run post-pass only on existing /tmp renders")
    parser.add_argument("--keep-tmp", action="store_true", help="Keep temporary /tmp render directory")
    args = parser.parse_args(argv)

    if args.blender_worker:
        run_blender_worker(args)
    else:
        run_orchestrator(args)


if __name__ == "__main__":
    main()
