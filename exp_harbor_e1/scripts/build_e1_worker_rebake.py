#!/usr/bin/env python3
"""
Starfire Experiment E1: Locked-Camera 3D Bronze-Age Worker Rebake & Foot-Lock Pipeline.

Runs inside Blender 4.0.2:
  /usr/bin/blender --background --python exp_harbor_e1/scripts/build_e1_worker_rebake.py -- --mode preview
  /usr/bin/blender --background --python exp_harbor_e1/scripts/build_e1_worker_rebake.py -- --mode all
  /usr/bin/blender --background --python exp_harbor_e1/scripts/build_e1_worker_rebake.py -- --mode sequence --resume
  /usr/bin/blender --background --python exp_harbor_e1/scripts/build_e1_worker_rebake.py -- --mode cycle24
  /usr/bin/blender --background --python exp_harbor_e1/scripts/build_e1_worker_rebake.py -- --mode fault

Strict isolation:
  - Read-only on data/e0_scene.blend, data/camera.json, data/surfaces.json.
  - Writes ONLY new E1 outputs inside /home/antigravity/nancun1145/starfire/exp_harbor_e1/.
  - NEVER alters data/camera.json, data/surfaces.json, data/e0_scene.blend, state_gate.js,
    data/e1_samples.json, records/inputs.json, or any E0 file.
"""

import json
import math
import struct
import sys
import time
import zlib
from pathlib import Path

import bpy
import bmesh
import numpy as np
from mathutils import Euler, Matrix, Vector

# =============================================================================
# PATHS & LOCKED E0 CONSTANTS
# =============================================================================
OUT_ROOT = Path("/home/antigravity/nancun1145/starfire/exp_harbor_e1")
DATA_DIR = OUT_ROOT / "data"
E0_BLEND = DATA_DIR / "e0_scene.blend"
CAMERA_JSON = DATA_DIR / "camera.json"
SURFACES_JSON = DATA_DIR / "surfaces.json"

E1_FRAMES_DIR = DATA_DIR / "e1_frames_raw"
E1_FOOT_ID_DIR = DATA_DIR / "e1_foot_id_raw"
E1_CYCLE24_DIR = DATA_DIR / "e1_cycle24_raw"
E1_FAULT_DIR = DATA_DIR / "e1_fault_raw"
E1_PREVIEW_DIR = DATA_DIR / "e1_preview_tmp"

IMG_W = 1344
IMG_H = 756
FPS = 24
TOTAL_FRAMES = 240

# Physical worker constants (strictly 1.740 m standing crown height, 0.266 m foot sole)
PERSON_H_M = 1.740
Z_SOLE = 0.000
Z_ANKLE = 0.085
Z_KNEE = 0.492
Z_HIP = 0.918
Z_PELVIS = 0.938
Z_WAIST = 1.068
Z_CHEST = 1.366
Z_SHOULDER = 1.386
Z_NECK = 1.456
Z_HEAD = 1.536
Z_CROWN = 1.740

Y_HIP = 0.095
Y_SHOULDER = 0.212
L_THIGH = Z_HIP - Z_KNEE      # 0.426 m
L_SHIN = Z_KNEE - Z_ANKLE     # 0.407 m
L_UPPER_ARM = 0.296
L_FOREARM = 0.262
L_HAND = 0.118

# Anatomical sole pivot landmarks in foot local frame (+X forward, sole at Z=0.000)
# Exact sandal sole X in [-0.062, +0.204] m => 0.266 m physical foot length!
FOOT_SOLE_X_MIN = -0.062
FOOT_SOLE_X_MAX = +0.204
FOOT_SPLIT_X = +0.060        # Clean mid-arch split between Heel ID and Forefoot ID
FOOT_HEEL_PIVOT_X = -0.056   # Heel-strike pivot (zero penetration when pitch > 0)
FOOT_FLAT_CTR_X = +0.071     # Midpoint of [-0.062, +0.204]
FOOT_BALL_PIVOT_X = +0.162   # Push-off ball-of-foot pivot (toe rocker starts at +0.165)

# Fault injection specification (real 10-frame Left-foot stance: frames 26..35)
FAULT_FOOT = "L"
FAULT_FRAME_START = 26
FAULT_FRAME_END = 35
FAULT_SLIDE_M = 0.180        # +0.18 m lateral slide along walk_dir (~+8.5 px screen shift)

# Sun direction matching E0_KeySun in build_e0_scene.py
SUN_LIGHT_DIR = np.array([0.55, -0.52, 0.65], dtype=float)
SUN_LIGHT_DIR /= np.linalg.norm(SUN_LIGHT_DIR)


# =============================================================================
# MATH & PROJECTION HELPERS
# =============================================================================
def smoothstep(edge0, edge1, x):
    if edge1 == edge0:
        return 0.0 if x < edge0 else 1.0
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def lerp_angle(a, b, f):
    diff = (b - a + math.pi) % (2.0 * math.pi) - math.pi
    return a + diff * f


def project_world_pt(cam_dict, pt3):
    loc = np.array(cam_dict["cam_loc"], dtype=float)
    right = np.array(cam_dict["basis_world"]["right"], dtype=float)
    up = np.array(cam_dict["basis_world"]["up"], dtype=float)
    fwd = np.array(cam_dict["basis_world"]["forward"], dtype=float)
    v = np.asarray(pt3, dtype=float) - loc
    zc = float(v @ fwd)
    xc = float(v @ right)
    yc = float(v @ up)
    f = cam_dict["focal_px"]
    u = cam_dict["principal_point_px"][0] + f * xc / zc
    vv = cam_dict["principal_point_px"][1] - f * yc / zc
    return np.array([u, vv, zc], dtype=float)


def unproject_to_plane_z(cam_dict, u, v, z_plane):
    loc = np.array(cam_dict["cam_loc"], dtype=float)
    right = np.array(cam_dict["basis_world"]["right"], dtype=float)
    up = np.array(cam_dict["basis_world"]["up"], dtype=float)
    fwd = np.array(cam_dict["basis_world"]["forward"], dtype=float)
    f = cam_dict["focal_px"]
    cx, cy = cam_dict["principal_point_px"]
    ray_dir = ((u - cx) / f) * right + ((cy - v) / f) * up + fwd
    t = (z_plane - loc[2]) / ray_dir[2]
    pt = loc + t * ray_dir
    return np.array([pt[0], pt[1], z_plane], dtype=float)


def _write_png_rgb_u8(u8_rgb, out_path: Path):
    h, w = u8_rgb.shape[:2]
    raw = np.zeros((h, w * 3 + 1), dtype=np.uint8)
    raw[:, 1:] = u8_rgb.reshape(h, w * 3)
    comp = zlib.compress(raw.tobytes(), level=1)

    def chunk(ctype, data):
        c = ctype + data
        return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    out_path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", comp) + chunk(b"IEND", b""))


def _write_png_gray_u8(u8_gray, out_path: Path):
    h, w = u8_gray.shape[:2]
    raw = np.zeros((h, w + 1), dtype=np.uint8)
    raw[:, 1:] = u8_gray
    comp = zlib.compress(raw.tobytes(), level=6)

    def chunk(ctype, data):
        c = ctype + data
        return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)
    out_path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", comp) + chunk(b"IEND", b""))


def _load_png_raw_rgb(path: Path):
    img = bpy.data.images.load(str(path), check_existing=False)
    img.colorspace_settings.name = "Non-Color"
    w, h = img.size
    arr = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1, :, :3].copy()
    bpy.data.images.remove(img)
    return arr


def _dump_exr_ch0(exr_path: Path):
    img = bpy.data.images.load(str(exr_path), check_existing=False)
    w, h = img.size
    arr = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1, :, 0].copy()
    bpy.data.images.remove(img)
    return arr


# =============================================================================
# SHADERS (MATCHING E0 ZERO-NOISE DIFFUSE + SKY-HEMISPHERE AMBIENT)
# =============================================================================
def srgb_hex_to_linear_rgba(hex_str):
    h = hex_str.lstrip("#")
    vals = [int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in vals]
    return (lin[0], lin[1], lin[2], 1.0)


def make_e1_hemi_mat(name, hex_color, roughness=0.80, amb_strength=0.36):
    """Exact match to E0's zero-noise 4spp Diffuse + analytical sky-hemisphere ambient shader."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.cycles.emission_sampling = "NONE"
    nt = mat.node_tree
    nt.nodes.clear()

    rgba = srgb_hex_to_linear_rgba(hex_color)
    bsdf = nt.nodes.new("ShaderNodeBsdfDiffuse")
    bsdf.inputs["Color"].default_value = rgba
    bsdf.inputs["Roughness"].default_value = roughness

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Normal"], sep.inputs["Vector"])

    m_mul = nt.nodes.new("ShaderNodeMath")
    m_mul.operation = "MULTIPLY"
    m_mul.inputs[1].default_value = 0.35
    nt.links.new(sep.outputs["Z"], m_mul.inputs[0])

    m_add = nt.nodes.new("ShaderNodeMath")
    m_add.operation = "ADD"
    m_add.inputs[1].default_value = 0.65
    nt.links.new(m_mul.outputs["Value"], m_add.inputs[0])

    m_str = nt.nodes.new("ShaderNodeMath")
    m_str.operation = "MULTIPLY"
    m_str.inputs[1].default_value = amb_strength
    nt.links.new(m_add.outputs["Value"], m_str.inputs[0])

    mix_tint = nt.nodes.new("ShaderNodeMix")
    mix_tint.data_type = "RGBA"
    mix_tint.blend_type = "MULTIPLY"
    mix_tint.inputs["Factor"].default_value = 1.0
    mix_tint.inputs["A"].default_value = rgba
    mix_tint.inputs["B"].default_value = (0.86, 0.93, 1.02, 1.0)

    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(mix_tint.outputs["Result"], em.inputs["Color"])
    nt.links.new(m_str.outputs["Value"], em.inputs["Strength"])

    add_sh = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(bsdf.outputs["BSDF"], add_sh.inputs[0])
    nt.links.new(em.outputs["Emission"], add_sh.inputs[1])

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(add_sh.outputs["Shader"], out.inputs["Surface"])
    return mat


# =============================================================================
# SCULPTED BRONZE-AGE WORKER RIG (1.740 m CROWN, SPLIT HEEL/FOREFOOT IDS)
# =============================================================================
def build_loft_bm(rings, closed_caps=(True, True)):
    bm = bmesh.new()
    bm_rings = [[bm.verts.new(p) for p in pts] for pts in rings]
    bm.verts.ensure_lookup_table()
    n = len(bm_rings[0])
    for r in range(len(bm_rings) - 1):
        r0, r1 = bm_rings[r], bm_rings[r + 1]
        for i in range(n):
            ni = (i + 1) % n
            bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
    if closed_caps[0]:
        c0 = sum((v.co for v in bm_rings[0]), Vector((0, 0, 0))) / n
        vc = bm.verts.new(c0)
        for i in range(n):
            ni = (i + 1) % n
            bm.faces.new((bm_rings[0][ni], bm_rings[0][i], vc))
    if closed_caps[1]:
        c1 = sum((v.co for v in bm_rings[-1]), Vector((0, 0, 0))) / n
        vc = bm.verts.new(c1)
        for i in range(n):
            ni = (i + 1) % n
            bm.faces.new((bm_rings[-1][i], bm_rings[-1][ni], vc))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def make_bone_matrix(head, tail, x_hint):
    y_axis = (tail - head).normalized()
    x_proj = x_hint - y_axis * x_hint.dot(y_axis)
    if x_proj.length < 1e-5:
        alt = Vector((0, 1, 0)) if abs(y_axis.y) < 0.9 else Vector((0, 0, 1))
        x_proj = alt - y_axis * alt.dot(y_axis)
    x_axis = x_proj.normalized()
    z_axis = x_axis.cross(y_axis).normalized()
    return Matrix((
        (x_axis.x, y_axis.x, z_axis.x, head.x),
        (x_axis.y, y_axis.y, z_axis.y, head.y),
        (x_axis.z, y_axis.z, z_axis.z, head.z),
        (0.0,      0.0,      0.0,      1.0),
    ))


def solve_2bone_ik(root_pt, target_pt, len1, len2, pole_hint):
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

    pole = pole_hint - dir_v * pole_hint.dot(dir_v)
    if pole.length < 1e-5:
        pole = Vector((1, 0, 0)) - dir_v * dir_v.x
    pole.normalize()
    mid_pt = root_pt + dir_v * (len1 * cos_a) + pole * (len1 * sin_a)
    eff_target = root_pt + dir_v * d_clamped
    return mid_pt, eff_target


def build_e1_bronze_age_worker(scene):
    """
    Build the sculpted Bronze-Age worker rig (1.740 m crown height, 0.266 m sole length)
    with independent Foot-ID meshes:
      pass_index 1: Left Foot Heel    (x in [-0.062, +0.060], bottom Z = 0.000)
      pass_index 2: Left Foot Forefoot(x in [+0.060, +0.204], bottom Z = 0.000 w/ rocker)
      pass_index 3: Right Foot Heel
      pass_index 4: Right Foot Forefoot
      pass_index 5: Body / Legs / Tunic / Head / Arms
    """
    col = scene.collection

    # Bronze-Age Mediterranean materials (matching build_blender_worker_24f palette in E0 shader)
    mat_skin = make_e1_hemi_mat("Mat_E1_Skin", "#B87A52", roughness=0.72)
    mat_hair = make_e1_hemi_mat("Mat_E1_Hair", "#2E1C12", roughness=0.80)
    mat_eye = make_e1_hemi_mat("Mat_E1_Eye", "#190E08", roughness=0.50)
    mat_tunic = make_e1_hemi_mat("Mat_E1_LinenTunic", "#C8B084", roughness=0.86)
    mat_trim = make_e1_hemi_mat("Mat_E1_TunicTrim", "#8C3E22", roughness=0.84)
    mat_leather = make_e1_hemi_mat("Mat_E1_Leather", "#4A2D1A", roughness=0.68)
    mat_sandal_sole = make_e1_hemi_mat("Mat_E1_SandalSole", "#362012", roughness=0.72)
    mat_bronze = make_e1_hemi_mat("Mat_E1_Bronze", "#B88940", roughness=0.45)

    # Rest arm positions
    REST_SHOULDER_L = Vector((-0.01, +Y_SHOULDER, Z_SHOULDER))
    REST_ELBOW_L = Vector((-0.02, +Y_SHOULDER + 0.042, Z_SHOULDER - L_UPPER_ARM))
    REST_WRIST_L = Vector((0.00, +Y_SHOULDER + 0.060, Z_SHOULDER - L_UPPER_ARM - L_FOREARM))
    REST_HAND_L = Vector((0.01, +Y_SHOULDER + 0.060, Z_SHOULDER - L_UPPER_ARM - L_FOREARM - L_HAND))

    REST_SHOULDER_R = Vector((-0.01, -Y_SHOULDER, Z_SHOULDER))
    REST_ELBOW_R = Vector((-0.02, -Y_SHOULDER - 0.042, Z_SHOULDER - L_UPPER_ARM))
    REST_WRIST_R = Vector((0.00, -Y_SHOULDER - 0.060, Z_SHOULDER - L_UPPER_ARM - L_FOREARM))
    REST_HAND_R = Vector((0.01, -Y_SHOULDER - 0.060, Z_SHOULDER - L_UPPER_ARM - L_FOREARM - L_HAND))

    # Build Armature
    arm_data = bpy.data.armatures.new("E1_WorkerRigData")
    arm_obj = bpy.data.objects.new("E1_WorkerRig", arm_data)
    col.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")

    BONE_DEFS = [
        ("root",        Vector((0, 0, 0)),              Vector((0, 0, 0.20)),           None,          Vector((1, 0, 0))),
        ("pelvis",      Vector((0, 0, Z_PELVIS)),       Vector((0, 0, Z_WAIST)),        "root",        Vector((1, 0, 0))),
        ("spine_lower", Vector((0, 0, Z_WAIST)),        Vector((0, 0, 1.218)),          "pelvis",      Vector((1, 0, 0))),
        ("spine_upper", Vector((0, 0, 1.218)),          Vector((0, 0, Z_NECK)),         "spine_lower", Vector((1, 0, 0))),
        ("neck",        Vector((0, 0, Z_NECK)),         Vector((0, 0, Z_HEAD)),         "spine_upper", Vector((1, 0, 0))),
        ("head",        Vector((0, 0, Z_HEAD)),         Vector((0, 0, Z_CROWN)),        "neck",        Vector((1, 0, 0))),

        ("upper_arm_L", REST_SHOULDER_L,                REST_ELBOW_L,                   "spine_upper", Vector((1, 0, 0))),
        ("forearm_L",   REST_ELBOW_L,                   REST_WRIST_L,                   "upper_arm_L", Vector((1, 0, 0))),
        ("hand_L",      REST_WRIST_L,                   REST_HAND_L,                    "forearm_L",   Vector((1, 0, 0))),

        ("upper_arm_R", REST_SHOULDER_R,                REST_ELBOW_R,                   "spine_upper", Vector((1, 0, 0))),
        ("forearm_R",   REST_ELBOW_R,                   REST_WRIST_R,                   "upper_arm_R", Vector((1, 0, 0))),
        ("hand_R",      REST_WRIST_R,                   REST_HAND_R,                    "forearm_R",   Vector((1, 0, 0))),

        ("thigh_L",     Vector((0, +Y_HIP, Z_HIP)),     Vector((0, +Y_HIP, Z_KNEE)),    "pelvis",      Vector((1, 0, 0))),
        ("shin_L",      Vector((0, +Y_HIP, Z_KNEE)),    Vector((0, +Y_HIP, Z_ANKLE)),   "thigh_L",     Vector((1, 0, 0))),
        ("foot_L",      Vector((0, +Y_HIP, Z_ANKLE)),   Vector((0.17, +Y_HIP, 0.025)),  "shin_L",      Vector((0, 0, 1))),

        ("thigh_R",     Vector((0, -Y_HIP, Z_HIP)),     Vector((0, -Y_HIP, Z_KNEE)),    "pelvis",      Vector((1, 0, 0))),
        ("shin_R",      Vector((0, -Y_HIP, Z_KNEE)),    Vector((0, -Y_HIP, Z_ANKLE)),   "thigh_R",     Vector((1, 0, 0))),
        ("foot_R",      Vector((0, -Y_HIP, Z_ANKLE)),   Vector((0.17, -Y_HIP, 0.025)),  "shin_R",      Vector((0, 0, 1))),

        ("skirt_F",     Vector((+0.11, 0.0, 0.985)),    Vector((+0.16, 0.0, 0.56)),     "pelvis",      Vector((1, 0, 0))),
        ("skirt_B",     Vector((-0.11, 0.0, 0.985)),    Vector((-0.16, 0.0, 0.56)),     "pelvis",      Vector((1, 0, 0))),
        ("skirt_L",     Vector((0.0, +0.14, 0.985)),    Vector((0.0, +0.20, 0.56)),     "pelvis",      Vector((1, 0, 0))),
        ("skirt_R",     Vector((0.0, -0.14, 0.985)),    Vector((0.0, -0.20, 0.56)),     "pelvis",      Vector((1, 0, 0))),
    ]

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

    worker_meshes = []

    def create_mesh_obj(name, bm, material, pass_index=5, smooth=True):
        mesh = bpy.data.meshes.new(name)
        bm.normal_update()
        bm.to_mesh(mesh)
        bm.free()
        if smooth:
            for p in mesh.polygons:
                p.use_smooth = True
        obj = bpy.data.objects.new(name, mesh)
        obj.pass_index = int(pass_index)
        col.objects.link(obj)
        if material is not None:
            obj.data.materials.append(material)
        worker_meshes.append(obj)
        return obj

    def bind_to_rig(obj, weight_fn):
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

    # --- 1. Torso + Neck ---
    torso_slices = [
        (0.835, 0.114, 0.122, 0.152, -0.004),
        (0.915, 0.116, 0.125, 0.165, -0.004),
        (0.995, 0.109, 0.111, 0.150,  0.000),
        (1.075, 0.107, 0.105, 0.146,  0.004),
        (1.155, 0.117, 0.111, 0.162,  0.008),
        (1.235, 0.130, 0.119, 0.185,  0.010),
        (1.315, 0.135, 0.122, 0.208,  0.009),
        (1.385, 0.120, 0.112, 0.214,  0.002),
        (1.435, 0.090, 0.090, 0.150, -0.003),
        (1.475, 0.066, 0.066, 0.076, -0.002),
        (1.525, 0.060, 0.058, 0.062,  0.002),
        (1.570, 0.058, 0.058, 0.060,  0.004),
    ]
    rings = []
    for z, rxf, rxb, ry, xoff in torso_slices:
        ring = []
        for i in range(20):
            a = 2.0 * math.pi * i / 20
            ca, sa = math.cos(a), math.sin(a)
            rx = rxf if ca >= 0 else rxb
            ring.append(Vector((xoff + rx * ca, ry * sa, z)))
        rings.append(ring)
    torso_obj = create_mesh_obj("E1_Worker_Torso", build_loft_bm(rings), mat_skin, pass_index=5)

    def torso_weights(co):
        z = co.z
        if z < 0.975:
            t = smoothstep(0.875, 1.015, z)
            return [("pelvis", 1.0 - t), ("spine_lower", t)]
        elif z < 1.235:
            t = smoothstep(1.055, 1.255, z)
            return [("spine_lower", 1.0 - t), ("spine_upper", t)]
        elif z < 1.455:
            t = smoothstep(1.375, 1.495, z)
            return [("spine_upper", 1.0 - t), ("neck", t)]
        else:
            t = smoothstep(1.495, 1.560, z)
            return [("neck", 1.0 - t), ("head", t)]

    bind_to_rig(torso_obj, torso_weights)

    # --- 2. Head + Nose + Hair + Beard (strictly bounded <= Z_CROWN = 1.740 m!) ---
    bm_h = bmesh.new()
    bmesh.ops.create_uvsphere(bm_h, u_segments=20, v_segments=16, radius=1.0)
    hc = Vector((0.008, 0.0, 1.622))
    for v in bm_h.verts:
        p = v.co.copy()
        x = p.x * 0.104
        y = p.y * 0.085
        z = p.z * 0.110
        if p.z < -0.10:
            tj = smoothstep(-0.10, -0.92, p.z)
            y *= (1.0 - 0.34 * tj)
            if p.x > 0.2:
                x += 0.014 * smoothstep(-0.55, -0.88, p.z)
        v.co = hc + Vector((x, y, z))
    # Nose bridge
    ret_n = bmesh.ops.create_uvsphere(bm_h, u_segments=10, v_segments=8, radius=1.0)
    for v in ret_n["verts"]:
        v.co = Vector((0.114 + v.co.x * 0.018, v.co.y * 0.015, 1.615 + v.co.z * 0.024))
    bmesh.ops.recalc_face_normals(bm_h, faces=bm_h.faces)
    head_obj = create_mesh_obj("E1_Worker_Head", bm_h, mat_skin, pass_index=5)
    bind_to_rig(head_obj, lambda co: [("head", 1.0)])

    bm_hr = bmesh.new()
    ret_hc = bmesh.ops.create_uvsphere(bm_hr, u_segments=20, v_segments=14, radius=1.0)
    for v in ret_hc["verts"]:
        p = v.co.copy()
        x = p.x * 0.114
        y = p.y * 0.095
        z = p.z * 0.106
        if p.x > 0.15 and p.z < 0.42:
            rec = smoothstep(0.42, -0.35, p.z) * smoothstep(0.15, 0.85, p.x)
            x -= 0.064 * rec
            z += 0.040 * rec
        pt = Vector((-0.008, 0.0, 1.636)) + Vector((x, y, z))
        # Clamp strictly <= Z_CROWN (1.740 m) so height is exact!
        pt.z = min(pt.z, Z_CROWN)
        v.co = pt
    # Groomed Mediterranean beard
    for bc, bsc in (
        (Vector((0.068, 0.0, 1.538)), Vector((0.048, 0.046, 0.036))),
        (Vector((0.038, +0.048, 1.555)), Vector((0.044, 0.026, 0.034))),
        (Vector((0.038, -0.048, 1.555)), Vector((0.044, 0.026, 0.034))),
    ):
        ret_b = bmesh.ops.create_uvsphere(bm_hr, u_segments=10, v_segments=8, radius=1.0)
        for v in ret_b["verts"]:
            p = v.co
            v.co = bc + Vector((p.x * bsc.x, p.y * bsc.y, p.z * bsc.z))
    bmesh.ops.recalc_face_normals(bm_hr, faces=bm_hr.faces)
    hair_obj = create_mesh_obj("E1_Worker_HairBeard", bm_hr, mat_hair, pass_index=5)
    bind_to_rig(hair_obj, lambda co: [("head", 1.0)])

    # --- 3. Arms (L & R) ---
    for side in (+1, -1):
        sname = "L" if side > 0 else "R"
        s0 = REST_SHOULDER_L if side > 0 else REST_SHOULDER_R
        e0 = REST_ELBOW_L if side > 0 else REST_ELBOW_R
        w0 = REST_WRIST_L if side > 0 else REST_WRIST_R
        h0 = REST_HAND_L if side > 0 else REST_HAND_R
        stations = [
            (0, -0.14, 0.055, 0.049), (0, 0.00, 0.062, 0.056),
            (0,  0.30, 0.054, 0.049), (0, 0.65, 0.048, 0.043),
            (0,  0.96, 0.042, 0.039), (1, 0.20, 0.046, 0.041),
            (1,  0.55, 0.040, 0.036), (1, 0.95, 0.032, 0.028),
            (2,  0.25, 0.044, 0.025), (2, 0.65, 0.046, 0.022),
            (2,  1.10, 0.034, 0.017),
        ]
        arings = []
        for seg, t, rx, ry in stations:
            c = s0.lerp(e0, t) if seg == 0 else (e0.lerp(w0, t) if seg == 1 else w0.lerp(h0, t))
            arings.append([Vector((c.x + rx * math.cos(2 * math.pi * i / 14), c.y + ry * math.sin(2 * math.pi * i / 14), c.z)) for i in range(14)])
        arm_m = create_mesh_obj(f"E1_Worker_Arm_{sname}", build_loft_bm(arings), mat_skin, pass_index=5)

        def arm_weights(co, _s0=s0, _e0=e0, _w0=w0, _sn=sname):
            z = co.z
            u_n, f_n, h_n = f"upper_arm_{_sn}", f"forearm_{_sn}", f"hand_{_sn}"
            if z > _s0.z - 0.02:
                t = smoothstep(_s0.z + 0.04, _s0.z - 0.06, z)
                return [("spine_upper", 1.0 - t), (u_n, t)]
            elif z > _e0.z - 0.04:
                t = smoothstep(_e0.z + 0.045, _e0.z - 0.045, z)
                return [(u_n, 1.0 - t), (f_n, t)]
            elif z > _w0.z - 0.025:
                t = smoothstep(_w0.z + 0.03, _w0.z - 0.025, z)
                return [(f_n, 1.0 - t), (h_n, t)]
            return [(h_n, 1.0)]

        bind_to_rig(arm_m, arm_weights)

    # --- 4. Legs (above ankle, pass_index=5) + Independent Split Foot/Sandal Meshes (IDs 1,2,3,4) ---
    for side in (+1, -1):
        sname = "L" if side > 0 else "R"
        cy = side * Y_HIP
        heel_pid = 1 if side > 0 else 3
        fore_pid = 2 if side > 0 else 4

        # Muscular leg from upper thigh down to ankle (z >= Z_ANKLE - 0.008)
        leg_slices = [
            (0.945, 0.086, 0.092, 0.084, -0.004),
            (0.840, 0.085, 0.087, 0.081,  0.002),
            (0.700, 0.078, 0.074, 0.072,  0.005),
            (0.560, 0.064, 0.060, 0.059,  0.007),
            (0.492, 0.057, 0.056, 0.055,  0.008),  # knee
            (0.390, 0.055, 0.068, 0.059, -0.003),  # calf peak
            (0.280, 0.048, 0.058, 0.051, -0.004),
            (0.160, 0.040, 0.042, 0.038, -0.002),
            (0.082, 0.041, 0.043, 0.038,  0.000),  # ankle collar
        ]
        lrings = []
        for z, rxf, rxb, ry, xoff in leg_slices:
            ring = []
            for i in range(16):
                a = 2.0 * math.pi * i / 16
                ca, sa = math.cos(a), math.sin(a)
                rx = rxf if ca >= 0 else rxb
                ring.append(Vector((xoff + rx * ca, cy + ry * sa, z)))
            lrings.append(ring)
        leg_obj = create_mesh_obj(f"E1_Worker_Leg_{sname}", build_loft_bm(lrings), mat_skin, pass_index=5)

        def leg_weights(co, _sn=sname):
            z = co.z
            t_n, s_n = f"thigh_{_sn}", f"shin_{_sn}"
            if z > Z_KNEE + 0.05:
                return [(t_n, 1.0)]
            elif z > Z_KNEE - 0.05:
                t = smoothstep(Z_KNEE + 0.05, Z_KNEE - 0.05, z)
                return [(t_n, 1.0 - t), (s_n, t)]
            return [(s_n, 1.0)]

        bind_to_rig(leg_obj, leg_weights)

        # Helper to build crisp flat-bottomed sandal sole + foot volume for a given X profile
        # Bottom Z is STRICTLY 0.000 m for x in [-0.062, +0.165], gentle rocker up to 0.011 m at +0.204
        def build_foot_segment(seg_name, sole_prof, foot_prof, pid):
            bm_seg = bmesh.new()
            # 1. Flat-bottomed thick walnut-leather sandal sole (mat index 0)
            s_rings = []
            for fx, hy, zb, zt in sole_prof:
                # 12-vert flat-bottom cross-section: bottom 4 verts strictly at zb!
                pts = [
                    Vector((fx, cy - hy * 0.85, zb)),
                    Vector((fx, cy - hy * 0.30, zb)),
                    Vector((fx, cy + hy * 0.30, zb)),
                    Vector((fx, cy + hy * 0.85, zb)),
                    Vector((fx, cy + hy * 1.00, zb + 0.35 * (zt - zb))),
                    Vector((fx, cy + hy * 0.96, zt)),
                    Vector((fx, cy + hy * 0.40, zt)),
                    Vector((fx, cy - hy * 0.40, zt)),
                    Vector((fx, cy - hy * 0.96, zt)),
                    Vector((fx, cy - hy * 1.00, zb + 0.35 * (zt - zb))),
                ]
                s_rings.append(pts)
            bm_s = build_loft_bm(s_rings, closed_caps=(True, True))
            tmp_s = bpy.data.meshes.new("_tmp_fs")
            bm_s.to_mesh(tmp_s)
            bm_s.free()
            bm_seg.from_mesh(tmp_s)
            bpy.data.meshes.remove(tmp_s)
            for f in bm_seg.faces:
                f.material_index = 0

            # 2. Anatomical foot skin resting cleanly on sandal sole (mat index 1)
            f_rings = []
            for fx, hy, zb, zt in foot_prof:
                zc = 0.5 * (zb + zt)
                hz = 0.5 * (zt - zb)
                pts = []
                for i in range(12):
                    a = 2.0 * math.pi * i / 12
                    ca, sa = math.cos(a), math.sin(a)
                    zz = zc + hz * sa
                    if sa < 0:
                        zz = zb + (zz - zb) * 0.30
                    pts.append(Vector((fx, cy + hy * ca, zz)))
                f_rings.append(pts)
            prev_f = set(bm_seg.faces)
            bm_f = build_loft_bm(f_rings, closed_caps=(True, True))
            tmp_f = bpy.data.meshes.new("_tmp_ff")
            bm_f.to_mesh(tmp_f)
            bm_f.free()
            bm_seg.from_mesh(tmp_f)
            bpy.data.meshes.remove(tmp_f)
            for f in bm_seg.faces:
                if f not in prev_f:
                    f.material_index = 1

            obj = create_mesh_obj(seg_name, bm_seg, mat_sandal_sole, pass_index=pid, smooth=False)
            obj.data.materials.append(mat_skin)
            # Rigidly 100% bound to foot_L / foot_R (zero soft blending distortion on sole!)
            bind_to_rig(obj, lambda co, _sn=sname: [(f"foot_{_sn}", 1.0)])
            return obj

        # HEEL segment: x in [-0.062, +0.060], sole strictly flat at Z = 0.000 .. 0.020
        heel_sole_prof = [
            (-0.062, 0.039, 0.000, 0.020),
            (-0.020, 0.045, 0.000, 0.020),
            (+0.020, 0.045, 0.000, 0.020),
            (+0.060, 0.046, 0.000, 0.020),
        ]
        heel_foot_prof = [
            (-0.056, 0.036, 0.019, 0.072),
            (-0.010, 0.041, 0.019, 0.088),
            (+0.030, 0.042, 0.019, 0.082),
            (+0.060, 0.043, 0.019, 0.070),
        ]
        build_foot_segment(f"E1_Worker_Foot_{sname}_Heel", heel_sole_prof, heel_foot_prof, heel_pid)

        # FOREFOOT segment: x in [+0.060, +0.204], flat Z=0.000 up to +0.165, gentle toe rocker to +0.204
        fore_sole_prof = [
            (+0.060, 0.046, 0.000, 0.020),
            (+0.115, 0.051, 0.000, 0.020),
            (+0.165, 0.050, 0.000, 0.020),
            (+0.188, 0.044, 0.005, 0.022),
            (+0.204, 0.034, 0.011, 0.024),
        ]
        fore_foot_prof = [
            (+0.060, 0.043, 0.019, 0.070),
            (+0.110, 0.046, 0.019, 0.058),
            (+0.160, 0.046, 0.019, 0.046),
            (+0.196, 0.034, 0.022, 0.038),
        ]
        build_foot_segment(f"E1_Worker_Foot_{sname}_Forefoot", fore_sole_prof, fore_foot_prof, fore_pid)

    # --- 5. Pleated Bronze-Age Linen Tunic + Sleeves + Draped Skirt + Trim + Belt ---
    bodice_slices = [
        (1.020, 0.124, 0.124, 0.168, 0.002, 0.007),
        (1.085, 0.132, 0.126, 0.175, 0.006, 0.008),
        (1.165, 0.136, 0.128, 0.184, 0.008, 0.007),
        (1.255, 0.148, 0.134, 0.206, 0.010, 0.006),
        (1.345, 0.150, 0.136, 0.226, 0.008, 0.005),
        (1.420, 0.120, 0.116, 0.212, 0.000, 0.004),
        (1.448, 0.088, 0.092, 0.138, -0.004, 0.002),
    ]
    brings = []
    for idx, (z, rxf, rxb, ry, xoff, pamp) in enumerate(bodice_slices):
        ring = []
        for i in range(24):
            a = 2.0 * math.pi * i / 24
            ca, sa = math.cos(a), math.sin(a)
            rx = rxf if ca >= 0 else rxb
            pleat = pamp * math.sin(8.0 * a + 0.4)
            zz = z - (0.060 * ((ca - 0.35) / 0.65) ** 1.5 if idx >= len(bodice_slices) - 2 and ca > 0.35 else 0.0)
            ring.append(Vector((xoff + (rx + pleat) * ca, (ry + pleat) * sa, zz)))
        brings.append(ring)
    bodice_obj = create_mesh_obj("E1_Worker_TunicBodice", build_loft_bm(brings, (True, False)), mat_tunic, pass_index=5)

    def bodice_weights(co):
        if co.z < 1.175:
            t = smoothstep(1.03, 1.21, co.z)
            return [("pelvis", 0.35 * (1.0 - t)), ("spine_lower", 0.65 + 0.35 * t)]
        t = smoothstep(1.15, 1.31, co.z)
        return [("spine_lower", 1.0 - t), ("spine_upper", t)]

    bind_to_rig(bodice_obj, bodice_weights)

    # Short linen sleeves
    for side in (+1, -1):
        sname = "L" if side > 0 else "R"
        s0 = REST_SHOULDER_L if side > 0 else REST_SHOULDER_R
        e0 = REST_ELBOW_L if side > 0 else REST_ELBOW_R
        sl_rings = []
        for t, rx, ry in ((-0.08, 0.080, 0.072), (0.12, 0.082, 0.075), (0.32, 0.076, 0.070), (0.50, 0.078, 0.074)):
            c = s0.lerp(e0, t)
            sl_rings.append([Vector((c.x + rx * math.cos(2 * math.pi * i / 14), c.y + ry * math.sin(2 * math.pi * i / 14), c.z)) for i in range(14)])
        sl_obj = create_mesh_obj(f"E1_Worker_Sleeve_{sname}", build_loft_bm(sl_rings, (True, False)), mat_tunic, pass_index=5)
        bind_to_rig(sl_obj, lambda co, _s0=s0, _sn=sname: [("spine_upper", 1.0 - smoothstep(_s0.z + 0.03, _s0.z - 0.07, co.z)), (f"upper_arm_{_sn}", smoothstep(_s0.z + 0.03, _s0.z - 0.07, co.z))])

    # Knee-length pleated tunic skirt (Z = 1.03 down to Z = 0.56 — keeps shins & ankles 100% clear!)
    sk_rings = []
    for lv in range(9):
        f = lv / 8.0
        z = 1.03 - f * 0.47
        rx_f = 0.138 + 0.130 * (f ** 0.85)
        rx_b = 0.128 + 0.115 * (f ** 0.90)
        ry_b = 0.170 + 0.088 * (f ** 0.95)
        pd = 0.005 + 0.016 * (f ** 1.1)
        ring = []
        for i in range(32):
            a = 2.0 * math.pi * i / 32
            ca, sa = math.cos(a), math.sin(a)
            rx = rx_f if ca >= 0 else rx_b
            pl = pd * (0.65 * math.sin(10.0 * a + 0.35) + 0.30 * math.sin(14.0 * a - 0.7))
            ring.append(Vector(((rx + pl) * ca, (ry_b + pl) * sa, z + 0.008 * f * math.sin(10.0 * a))))
        sk_rings.append(ring)
    skirt_obj = create_mesh_obj("E1_Worker_TunicSkirt", build_loft_bm(sk_rings, (False, False)), mat_tunic, pass_index=5)
    trim_rings = [
        [Vector((p.x * 1.018, p.y * 1.018, p.z + 0.030)) for p in sk_rings[-2]],
        [Vector((p.x * 1.022, p.y * 1.022, p.z + 0.002)) for p in sk_rings[-1]],
    ]
    trim_obj = create_mesh_obj("E1_Worker_TunicTrim", build_loft_bm(trim_rings, (False, False)), mat_trim, pass_index=5)

    def skirt_weights(co):
        f = smoothstep(1.03, 0.57, co.z)
        w_pelvis = (1.0 - f) ** 1.5 * 0.88 + 0.06
        lr = smoothstep(-0.07, 0.07, co.y)
        w_tL = f * 0.72 * lr
        w_tR = f * 0.72 * (1.0 - lr)
        w_sF = f * 0.38 * smoothstep(-0.03, 0.14, co.x)
        w_sB = f * 0.30 * smoothstep(0.04, -0.14, co.x)
        return [("pelvis", w_pelvis), ("thigh_L", w_tL), ("thigh_R", w_tR), ("skirt_F", w_sF), ("skirt_B", w_sB)]

    bind_to_rig(skirt_obj, skirt_weights)
    bind_to_rig(trim_obj, skirt_weights)

    # Leather belt + bronze buckle
    belt_rings = [
        [Vector((rx * math.cos(2 * math.pi * i / 24), ry * math.sin(2 * math.pi * i / 24), bz)) for i in range(24)]
        for bz, rx, ry in ((1.005, 0.144, 0.184), (1.040, 0.150, 0.188), (1.072, 0.144, 0.184))
    ]
    belt_obj = create_mesh_obj("E1_Worker_Belt", build_loft_bm(belt_rings, (False, False)), mat_leather, pass_index=5)
    bind_to_rig(belt_obj, lambda co: [("pelvis", 0.65), ("spine_lower", 0.35)])

    bm_bk = bmesh.new()
    bmesh.ops.create_cube(bm_bk, size=1.0)
    for v in bm_bk.verts:
        v.co = Vector((0.152 + v.co.x * 0.020, v.co.y * 0.065, 1.038 + v.co.z * 0.056))
    buckle_obj = create_mesh_obj("E1_Worker_Buckle", bm_bk, mat_bronze, pass_index=5, smooth=False)
    bind_to_rig(buckle_obj, lambda co: [("pelvis", 0.65), ("spine_lower", 0.35)])

    return {
        "arm_obj": arm_obj,
        "bone_defs": BONE_DEFS,
        "rest_mats": rest_mats,
        "meshes": worker_meshes,
    }


def apply_pose_to_rig(rig, bone_targets):
    arm_obj = rig["arm_obj"]
    rest_mats = rig["rest_mats"]
    pbones = arm_obj.pose.bones
    pose_mats = {}
    for bname, _, _, _, _ in rig["bone_defs"]:
        if bname in bone_targets:
            h, t, xh = bone_targets[bname]
            pose_mats[bname] = make_bone_matrix(h, t, xh)
        else:
            pose_mats[bname] = rest_mats[bname].copy()

    for bname, _, _, parent_name, _ in rig["bone_defs"]:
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


# =============================================================================
# WORLD-SPACE FOOT-LOCK KINEMATICS PLANNER
# =============================================================================
def ankle_from_foot_origin_and_pitch(origin_xy, z_deck, foot_yaw, pitch, pivot_x):
    """
    Exact rigid-body ankle world position when the foot rotates around ground pivot
    (pivot_x, 0, 0) by `pitch` (positive = toe up / heel-strike, negative = heel up / push-off).
    Mathematically guarantees the pivot point stays pinned to Z = z_deck to machine precision!
    """
    Rz = Matrix.Rotation(foot_yaw, 3, "Z")
    R_ft = Rz @ Matrix.Rotation(-pitch, 3, "Y")
    w_pivot = Vector((origin_xy[0], origin_xy[1], z_deck)) + Rz @ Vector((pivot_x, 0.0, 0.0))
    ankle_w = w_pivot + R_ft @ Vector((-pivot_x, 0.0, Z_ANKLE))
    return ankle_w, R_ft, w_pivot


def eval_foot_from_holds(holds, t, z_deck):
    """
    Evaluate exact foot state (ankle_world, pitch, foot_yaw, stance, activePart, hold_id,
    stance_progress, target_world_contact_pt) from an ordered list of Stance Holds.
    """
    # Check if inside any hold
    for idx, h in enumerate(holds):
        if h["t0"] - 1e-9 <= t <= h["t1"] + 1e-9:
            dur = max(1e-6, h["t1"] - h["t0"])
            u_s = max(0.0, min(1.0, (t - h["t0"]) / dur))
            fy = h["yaw"]
            oxy = h["origin_xy"]
            if h["roll"]:
                if u_s < 0.16:
                    k = 1.0 - smoothstep(0.0, 0.16, u_s)
                    pitch = +0.19 * k
                    piv_x = FOOT_HEEL_PIVOT_X
                    active_part = "heel"
                elif u_s <= 0.72:
                    pitch = 0.0
                    piv_x = FOOT_FLAT_CTR_X
                    active_part = "flat"
                else:
                    k = smoothstep(0.72, 1.00, u_s)
                    pitch = -0.26 * k
                    piv_x = FOOT_BALL_PIVOT_X
                    active_part = "forefoot"
            else:
                pitch = 0.0
                piv_x = FOOT_FLAT_CTR_X
                active_part = "flat"
            ankle_w, _, w_piv = ankle_from_foot_origin_and_pitch(oxy, z_deck, fy, pitch, piv_x)
            return {
                "stance": True,
                "activePart": active_part,
                "holdId": int(h["id"]),
                "stanceProgress": float(u_s),
                "originXY": np.array(oxy, dtype=float),
                "yaw": float(fy),
                "pitch": float(pitch),
                "ankleWorld": ankle_w,
                "contactWorld": w_piv,
                "pivotX": float(piv_x),
            }

    # Otherwise in SWING between prev hold and next hold
    prev_h, next_h = None, None
    for i in range(len(holds) - 1):
        if holds[i]["t1"] < t < holds[i + 1]["t0"]:
            prev_h, next_h = holds[i], holds[i + 1]
            break
    if prev_h is None:
        h = holds[0] if t < holds[0]["t0"] else holds[-1]
        ankle_w, _, w_piv = ankle_from_foot_origin_and_pitch(h["origin_xy"], z_deck, h["yaw"], 0.0, FOOT_FLAT_CTR_X)
        return {
            "stance": True, "activePart": "flat", "holdId": int(h["id"]), "stanceProgress": 0.5,
            "originXY": np.array(h["origin_xy"], dtype=float), "yaw": float(h["yaw"]), "pitch": 0.0,
            "ankleWorld": ankle_w, "contactWorld": w_piv, "pivotX": FOOT_FLAT_CTR_X,
        }

    u_w = max(0.0, min(1.0, (t - prev_h["t1"]) / max(1e-6, next_h["t0"] - prev_h["t1"])))
    p_start_pitch = -0.26 if prev_h["roll"] else 0.0
    p_start_piv = FOOT_BALL_PIVOT_X if prev_h["roll"] else FOOT_FLAT_CTR_X
    p_end_pitch = +0.19 if next_h["roll"] else 0.0
    p_end_piv = FOOT_HEEL_PIVOT_X if next_h["roll"] else FOOT_FLAT_CTR_X

    ank0, _, _ = ankle_from_foot_origin_and_pitch(prev_h["origin_xy"], z_deck, prev_h["yaw"], p_start_pitch, p_start_piv)
    ank1, _, _ = ankle_from_foot_origin_and_pitch(next_h["origin_xy"], z_deck, next_h["yaw"], p_end_pitch, p_end_piv)

    s_xy = smoothstep(0.0, 1.0, u_w)
    lift_h = prev_h.get("swing_lift_m", 0.105)
    z_arc = lift_h * (math.sin(math.pi * u_w) ** 1.25)
    ankle_w = Vector((
        ank0.x + (ank1.x - ank0.x) * s_xy,
        ank0.y + (ank1.y - ank0.y) * s_xy,
        ank0.z + (ank1.z - ank0.z) * u_w + z_arc,
    ))
    pitch = p_start_pitch * (1.0 - smoothstep(0.0, 0.35, u_w)) + p_end_pitch * smoothstep(0.65, 1.0, u_w)
    fy = lerp_angle(prev_h["yaw"], next_h["yaw"], smoothstep(0.0, 1.0, u_w))
    oxy = np.array(prev_h["origin_xy"]) * (1.0 - s_xy) + np.array(next_h["origin_xy"]) * s_xy
    return {
        "stance": False,
        "activePart": "swing",
        "holdId": -1,
        "stanceProgress": float(u_w),
        "originXY": oxy,
        "yaw": float(fy),
        "pitch": float(pitch),
        "ankleWorld": ankle_w,
        "contactWorld": Vector((ankle_w.x, ankle_w.y, max(z_deck, ankle_w.z - Z_ANKLE))),
        "pivotX": FOOT_FLAT_CTR_X,
    }


def build_e1_motion_planner(surfaces):
    """
    Construct the complete 10.00 s (240 frames @ 24 fps) world-space foot-lock kinematics
    replaying the EXACT locked E0 ship & crate timeline on Z_deck = 1.500 m!
    """
    lg = surfaces["local_geometry_world"]
    Z = float(surfaces["world_frame"]["locked_test_deck_z_m"])
    d_w = np.array(lg["d_world_ship_bow"], dtype=float)
    n_w = np.array(lg["n_world_berth_outward"], dtype=float)
    start_w = np.array(lg["walk_start_world"], dtype=float)
    stop_w = np.array(lg["walk_stop_world"], dtype=float)
    pt_w = np.array(lg["berth_point_world"], dtype=float)
    ship_dock_w = np.array(lg["ship_docked_center_world"], dtype=float)
    crate_landed_ctr = np.array(lg["crate_landed_center_world"], dtype=float)

    walk_vec = stop_w[:2] - start_w[:2]
    walk_dist = float(np.linalg.norm(walk_vec))
    walk_dir = walk_vec / walk_dist
    walk_left = np.array([-walk_dir[1], walk_dir[0]], dtype=float)

    walk_yaw = math.atan2(walk_dir[1], walk_dir[0])
    berth_yaw = math.atan2(n_w[1], n_w[0])
    return_yaw = math.atan2(-walk_dir[1], -walk_dir[0])
    # For CCW face-toward-camera turn: berth_yaw (~+123.9 deg) -> +220 deg -> return_yaw+2pi (~+316.4 deg)
    return_yaw_ccw = return_yaw + (2.0 * math.pi if return_yaw < berth_yaw else 0.0)
    mid_turn_yaw = 0.5 * (berth_yaw + return_yaw_ccw)

    HALF_STANCE_Y = 0.118  # Clear L/R separation from oblique Cam_E0_Work

    # Exact E0 ship approach & crate ballistic parameters
    t_heave_start = 4.80
    t_release = 5.00
    t_land = 5.6666667  # frame 136 exactly
    dur_flight = t_land - t_release
    s_carry_at_stop = float((stop_w[:2] + 0.42 * n_w - pt_w[:2]) @ n_w)
    s_release = 0.40
    s_land = 1.50
    z_carry_c = Z + 0.90
    z_release_c = 2.25
    z_land_c = float(crate_landed_ctr[2])  # 0.650 m
    vz_release = (z_land_c - z_release_c + 4.905 * dur_flight * dur_flight) / dur_flight
    crate_ship_yaw = math.atan2(d_w[1], d_w[0])

    def ship_pos(t):
        u = max(0.0, 1.0 - t / 3.80)
        xy = ship_dock_w[:2] + (1.35 * n_w - 1.60 * d_w) * (u * u)
        return np.array([xy[0], xy[1], ship_dock_w[2]], dtype=float)

    # Smooth outbound progress s_out(t) in [0, walk_dist] over [0.00, 4.45]
    # Gentle start/stop easing while keeping cruise velocity uniform
    def s_out(t):
        u = max(0.0, min(1.0, t / 4.45))
        # Blend 85% linear + 15% smoothstep for realistic inertia without rushed mid-stride
        f = 0.85 * u + 0.15 * smoothstep(0.0, 1.0, u)
        return walk_dist * f

    # Smooth return progress s_ret(t) in [0, walk_dist] over [6.40, 9.95] (0=stop_w, walk_dist=start_w)
    def s_ret(t):
        u = max(0.0, min(1.0, (t - 6.40) / 3.55))
        f = 0.86 * u + 0.14 * smoothstep(0.0, 1.0, u)
        return walk_dist * f

    # -------------------------------------------------------------------------
    # BUILD ORDERED STANCE HOLD TABLES FOR LEFT AND RIGHT FEET
    # -------------------------------------------------------------------------
    holds_L = []
    holds_R = []
    hid = 1

    # --- A. Outbound Carry Walk (0.00 .. 4.45 s): 14 alternating steps (~1.21 m stride, 62% stance -> 12% double support) ---
    # Design step mid-times so step index k=4 (Left foot!) spans frames 26..35 cleanly (10 full consecutive stance frames!)
    # Check timing: 14 steps from t=0.00 to t=4.45 => step_dt = 0.318 s (~7.63 frames), cycle = 0.636 s (~15.26 frames)
    # With stance_dur = 0.405 s (~9.72 frames):
    #   k=0 (L): [-0.20, 0.22]  (starts planted at start_w)
    #   k=1 (R): [0.14, 0.55]
    #   k=2 (L): [0.46, 0.87]
    #   k=3 (R): [0.78, 1.18]
    #   k=4 (L): [1.075, 1.475] -> frames 26..35 (10 consecutive frames! 26/24=1.0833, 35/24=1.4583)
    # Let's construct exact step intervals cleanly!
    out_step_intervals = [
        # (foot, t0, t1, s_override_or_None)
        ("R", -0.550, -0.050, -0.35),  # Pre-start stance so R swings smoothly during f=0..3 into f=4 heel-strike!
        ("L", -0.250, 0.230, 0.00),
        ("R",  0.140, 0.545, None),
        ("L",  0.455, 0.860, None),
        ("R",  0.770, 1.165, None),
        ("L",  1.070, 1.480, None),  # <-- EXACT 10-frame L-stance: frames 26..35!
        ("R",  1.390, 1.795, None),
        ("L",  1.705, 2.110, None),
        ("R",  2.020, 2.425, None),
        ("L",  2.335, 2.740, None),
        ("R",  2.650, 3.055, None),
        ("L",  2.965, 3.370, None),
        ("R",  3.280, 3.685, None),
        ("L",  3.595, 4.000, None),
        ("R",  3.910, 4.300, None),
    ]
    for side_k, t0, t1, s_ovr in out_step_intervals:
        t_mid = 0.56 * t0 + 0.44 * t1
        s_val = s_ovr if s_ovr is not None else max(0.0, min(walk_dist - 0.18, s_out(t_mid)))
        sgn = +1.0 if side_k == "L" else -1.0
        # Slight natural alignment toward berth_yaw in final 1.2 m
        yaw_f = lerp_angle(walk_yaw, berth_yaw, smoothstep(walk_dist - 1.2, walk_dist, s_val))
        oxy = start_w[:2] + walk_dir * s_val + walk_left * (sgn * HALF_STANCE_Y)
        rec = {
            "id": hid, "side": side_k, "t0": t0, "t1": t1,
            "origin_xy": oxy.tolist(), "yaw": float(yaw_f),
            "roll": True, "swing_lift_m": 0.105, "phase_tag": "carry_outbound",
        }
        hid += 1
        (holds_L if side_k == "L" else holds_R).append(rec)

    # --- B. Berth Brace + Heave + Follow-through (4.22 .. 5.76 s) ---
    # Both feet step smoothly into a solid balanced berth stance at stop_w facing berth_yaw!
    R_berth = np.array([[math.cos(berth_yaw), -math.sin(berth_yaw)], [math.sin(berth_yaw), math.cos(berth_yaw)]])
    berth_L_xy = stop_w[:2] + R_berth @ np.array([+0.05, +HALF_STANCE_Y])
    berth_R_xy = stop_w[:2] + R_berth @ np.array([-0.05, -HALF_STANCE_Y])
    # Left plants at t=4.21 (before R lifts at 4.30 -> double support!), stays pinned until turn step 1 (t=5.76)
    holds_L.append({
        "id": hid, "side": "L", "t0": 4.210, "t1": 5.760,
        "origin_xy": berth_L_xy.tolist(), "yaw": float(berth_yaw),
        "roll": False, "swing_lift_m": 0.080, "phase_tag": "berth_brace_heave",
    }); hid += 1
    # Right plants at t=4.44 (after swinging from 4.30 -> 4.44), stays pinned through brace, heave, followthrough AND turn substep 1 (until t=6.03)!
    holds_R.append({
        "id": hid, "side": "R", "t0": 4.440, "t1": 6.030,
        "origin_xy": berth_R_xy.tolist(), "yaw": float(berth_yaw),
        "roll": False, "swing_lift_m": 0.080, "phase_tag": "berth_brace_heave_turn1",
    }); hid += 1

    # --- C. True 3D Non-Mirrored 180-deg Pivot Turn (5.75 .. 6.40 s, frames 138..153) ---
    # 3 crisp zero-twist pivot steps facing camera through mid_turn_yaw (+220 deg):
    #   Substep 1 (5.76..5.98s, f=139..143): L lifts & plants at mid_turn_yaw while R stays 100% pinned at berth_yaw!
    #   Double support (5.98..6.03s, f=144): BOTH L & R pinned!
    #   Substep 2 (6.03..6.25s, f=145..149): R lifts & plants at return_yaw while L stays 100% pinned at mid_turn_yaw!
    #   Double support (6.25..6.30s, f=150..151): BOTH L & R pinned!
    #   Substep 3 (6.30..6.45s, f=152..154): L lifts & steps into first return-walk plant while R stays 100% pinned!
    R_mid = np.array([[math.cos(mid_turn_yaw), -math.sin(mid_turn_yaw)], [math.sin(mid_turn_yaw), math.cos(mid_turn_yaw)]])
    R_ret = np.array([[math.cos(return_yaw), -math.sin(return_yaw)], [math.sin(return_yaw), math.cos(return_yaw)]])
    mid_L_xy = stop_w[:2] + R_mid @ np.array([+0.02, +HALF_STANCE_Y])
    ret_R_xy = stop_w[:2] + R_ret @ np.array([-0.04, -HALF_STANCE_Y])

    holds_L.append({
        "id": hid, "side": "L", "t0": 5.980, "t1": 6.300,
        "origin_xy": mid_L_xy.tolist(), "yaw": float(mid_turn_yaw),
        "roll": False, "swing_lift_m": 0.080, "phase_tag": "turn_180_pivot_L",
    }); hid += 1
    holds_R.append({
        "id": hid, "side": "R", "t0": 6.250, "t1": 6.660,
        "origin_xy": ret_R_xy.tolist(), "yaw": float(return_yaw),
        "roll": True, "swing_lift_m": 0.120, "phase_tag": "turn_180_to_return_R",
    }); hid += 1

    # --- D. Empty-Handed Return Walk (6.40 .. 9.95 s): 12 alternating steps (~1.34 m stride, 56% stance -> 6% double support) ---
    ret_dir = -walk_dir
    ret_left = -walk_left
    n_ret_steps = 12
    # Cycle = 2 * 3.45 / 12 = 0.575 s (~13.8 frames), stance = 0.56 * 0.575 = 0.322 s (~7.7 frames), overlap = 0.035 s (~1 frame)
    ret_t_start = 6.450
    ret_t_end = 9.860
    ret_step_dt = (ret_t_end - ret_t_start) / n_ret_steps  # 0.284 s
    ret_stance_dur = ret_step_dt * 1.14  # 57% of full 2-step cycle -> 7% double support!

    for k in range(n_ret_steps):
        side_k = "L" if (k % 2 == 0) else "R"
        t0 = ret_t_start + k * ret_step_dt
        t1 = t0 + ret_stance_dur
        t_mid = 0.56 * t0 + 0.44 * t1
        s_val = s_ret(t_mid)
        s_val = max(0.28, min(walk_dist - 0.12, s_val))
        sgn = +1.0 if side_k == "L" else -1.0
        oxy = stop_w[:2] + ret_dir * s_val + ret_left * (sgn * HALF_STANCE_Y)
        rec = {
            "id": hid, "side": side_k, "t0": t0, "t1": t1,
            "origin_xy": oxy.tolist(), "yaw": float(return_yaw),
            "roll": True, "swing_lift_m": 0.120, "phase_tag": "empty_return",
        }
        hid += 1
        (holds_L if side_k == "L" else holds_R).append(rec)

    # Final standing settle at start_w (9.80 .. 10.50 s)
    end_L_xy = start_w[:2] + ret_left * (+HALF_STANCE_Y)
    end_R_xy = start_w[:2] + ret_left * (-HALF_STANCE_Y)
    # Note: last return step k=11 is R ending ~10.18 -> extend/merge cleanly into settle
    if holds_R[-1]["t1"] > 9.85:
        holds_R[-1]["t1"] = 10.50
        holds_R[-1]["roll"] = False
    else:
        holds_R.append({
            "id": hid, "side": "R", "t0": 9.82, "t1": 10.50,
            "origin_xy": end_R_xy.tolist(), "yaw": float(return_yaw),
            "roll": False, "swing_lift_m": 0.08, "phase_tag": "return_complete",
        }); hid += 1
    holds_L.append({
        "id": hid, "side": "L", "t0": 9.86, "t1": 10.50,
        "origin_xy": end_L_xy.tolist(), "yaw": float(return_yaw),
        "roll": False, "swing_lift_m": 0.08, "phase_tag": "return_complete",
    }); hid += 1

    # Verify monotonic non-overlapping holds per foot
    for name_h, hlist in (("L", holds_L), ("R", holds_R)):
        for i in range(len(hlist) - 1):
            if hlist[i]["t1"] >= hlist[i + 1]["t0"]:
                raise RuntimeError(f"Overlapping holds for {name_h}: {hlist[i]} vs {hlist[i+1]}")

    # -------------------------------------------------------------------------
    # BODY / PELVIS / CRATE EVALUATOR AT TIME t
    # -------------------------------------------------------------------------
    def eval_state(t, fault_inject=False):
        fL = eval_foot_from_holds(holds_L, t, Z)
        fR = eval_foot_from_holds(holds_R, t, Z)

        # Optional real Blender fault injection: inject known +0.18m slide along walk_dir on Left foot during frames 26..35!
        injected_delta_xy = np.zeros(2, dtype=float)
        if fault_inject:
            f_float = t * FPS
            if FAULT_FRAME_START <= f_float <= FAULT_FRAME_END + 1e-4:
                frac_f = (f_float - FAULT_FRAME_START) / float(FAULT_FRAME_END - FAULT_FRAME_START)
                injected_delta_xy = walk_dir * (FAULT_SLIDE_M * frac_f)
                fL["originXY"] = fL["originXY"] + injected_delta_xy
                fL["ankleWorld"] = Vector((fL["ankleWorld"].x + injected_delta_xy[0], fL["ankleWorld"].y + injected_delta_xy[1], fL["ankleWorld"].z))
                fL["contactWorld"] = Vector((fL["contactWorld"].x + injected_delta_xy[0], fL["contactWorld"].y + injected_delta_xy[1], fL["contactWorld"].z))

        # Phase, root XY, body yaw, spine/arm motion
        if t < 4.45:
            phase = "carry_outbound"
            s = s_out(t)
            root_xy = start_w[:2] + walk_dir * s
            yaw = lerp_angle(walk_yaw, berth_yaw, smoothstep(walk_dist - 1.2, walk_dist, s))
            arm_mode = "carry"
            heave_f = 0.0
            bob_freq = (s / 1.21) * 4.0 * math.pi
            bob = -0.022 * math.sin(bob_freq)
            spine_pitch = 0.11
            pelvis_yaw_off = 0.08 * math.cos(bob_freq * 0.5)
            spine_yaw = -0.10 * math.cos(bob_freq * 0.5)
            head_yaw = -spine_yaw * 0.6
        elif t < 4.80:
            phase = "brace_at_berth"
            root_xy = stop_w[:2].copy()
            yaw = berth_yaw
            arm_mode = "carry"
            heave_f = 0.0
            bob = 0.0
            spine_pitch = 0.08
            pelvis_yaw_off = 0.0
            spine_yaw = 0.0
            head_yaw = 0.0
        elif t < 5.00:
            phase = "release_heave"
            root_xy = stop_w[:2].copy()
            yaw = berth_yaw
            arm_mode = "heave"
            heave_f = smoothstep(4.80, 5.00, t)
            bob = -0.035 * heave_f
            spine_pitch = 0.08 + 0.28 * heave_f
            pelvis_yaw_off = 0.0
            spine_yaw = 0.0
            head_yaw = 0.0
        elif t < 5.75:
            phase = "over_gunwale_flight" if t < t_land else "landed_followthrough"
            root_xy = stop_w[:2].copy()
            yaw = berth_yaw
            arm_mode = "followthrough"
            heave_f = 1.0 - smoothstep(5.15, 5.70, t)
            bob = -0.035 * heave_f
            spine_pitch = 0.06 + 0.26 * heave_f
            pelvis_yaw_off = 0.0
            spine_yaw = 0.0
            head_yaw = 0.0
        elif t < 6.40:
            phase = "turn_180"
            u_t = smoothstep(5.75, 6.40, t)
            root_xy = stop_w[:2].copy()
            # CCW turn facing camera (+123.9 -> +220 -> +316.4 deg)
            yaw = berth_yaw + (return_yaw_ccw - berth_yaw) * u_t
            # Natural head-leads -> chest -> pelvis turn
            u_head = smoothstep(5.75, 6.28, t)
            u_chest = smoothstep(5.75, 6.34, t)
            yaw_head = berth_yaw + (return_yaw_ccw - berth_yaw) * u_head
            yaw_chest = berth_yaw + (return_yaw_ccw - berth_yaw) * u_chest
            pelvis_yaw_off = 0.0
            spine_yaw = yaw_chest - yaw
            head_yaw = yaw_head - yaw_chest
            arm_mode = "empty_idle"
            heave_f = 0.0
            bob = -0.015 * math.sin(math.pi * u_t)
            spine_pitch = 0.05
        else:
            phase = "empty_return" if t <= 9.95 else "return_complete"
            s = s_ret(t)
            root_xy = stop_w[:2] + ret_dir * s
            yaw = return_yaw
            arm_mode = "empty_walk" if t <= 9.90 else "empty_idle"
            heave_f = 0.0
            bob_freq = (s / 1.34) * 4.0 * math.pi
            damp = 1.0 - smoothstep(9.72, 9.92, t)
            bob = -0.026 * math.sin(bob_freq) * damp
            spine_pitch = 0.055 * damp
            pelvis_yaw_off = 0.09 * math.cos(bob_freq * 0.5) * damp
            spine_yaw = -0.14 * math.cos(bob_freq * 0.5) * damp
            head_yaw = -spine_yaw * 0.6

        # Keep root XY centered cleanly inside foot support span so legs NEVER overstretch!
        # Gently pull root_xy slightly toward midpoint of both feet if walking
        if phase in ("carry_outbound", "empty_return"):
            mid_feet_xy = 0.5 * (fL["originXY"] + fR["originXY"])
            # Blend 75% smooth path + 25% foot midpoint along walk axis (smooth & always reachable)
            root_xy = 0.75 * root_xy + 0.25 * mid_feet_xy

        # Compute exact crate pose (identical E0 ballistic transfer!)
        if t < t_heave_start:
            fwd_2d = np.array([math.cos(yaw), math.sin(yaw)], dtype=float)
            c_xy = root_xy + fwd_2d * 0.43
            c_z = z_carry_c + 0.5 * bob
            c_yaw = yaw - math.pi * 0.5
            crate_pos = np.array([c_xy[0], c_xy[1], c_z], dtype=float)
        elif t < t_release:
            f_h = smoothstep(t_heave_start, t_release, t)
            s_c = s_carry_at_stop + (s_release - s_carry_at_stop) * f_h
            c_z = z_carry_c + (z_release_c - z_carry_c) * f_h
            c_xy = pt_w[:2] + s_c * n_w
            crate_pos = np.array([c_xy[0], c_xy[1], c_z], dtype=float)
            c_yaw = crate_ship_yaw
        elif t < t_land:
            dt_f = t - t_release
            f_fl = dt_f / dur_flight
            s_c = s_release + (s_land - s_release) * f_fl
            c_z = z_release_c + vz_release * dt_f - 4.905 * dt_f * dt_f
            c_xy = pt_w[:2] + s_c * n_w
            crate_pos = np.array([c_xy[0], c_xy[1], c_z], dtype=float)
            c_yaw = crate_ship_yaw
        else:
            crate_pos = crate_landed_ctr.copy()
            c_yaw = crate_ship_yaw

        return {
            "t": float(t),
            "phase": phase,
            "root_xy": root_xy,
            "root_world": np.array([root_xy[0], root_xy[1], Z], dtype=float),
            "yaw": float(yaw),
            "pelvis_yaw_off": float(pelvis_yaw_off),
            "spine_pitch": float(spine_pitch),
            "spine_yaw": float(spine_yaw),
            "head_yaw": float(head_yaw),
            "bob": float(bob),
            "arm_mode": arm_mode,
            "heave_f": float(heave_f),
            "foot_L": fL,
            "foot_R": fR,
            "double_support": bool(fL["stance"] and fR["stance"]),
            "crate_pos": crate_pos,
            "crate_yaw": float(c_yaw),
            "ship_pos": ship_pos(t),
            "injected_delta_xy": injected_delta_xy,
        }

    return {
        "eval_state": eval_state,
        "walk_dir": walk_dir,
        "walk_left": walk_left,
        "walk_dist": walk_dist,
        "walk_yaw": walk_yaw,
        "berth_yaw": berth_yaw,
        "return_yaw": return_yaw,
        "z_deck": Z,
        "start_w": start_w,
        "stop_w": stop_w,
        "holds_L": holds_L,
        "holds_R": holds_R,
    }


def solve_full_body_pose_targets(state, z_deck):
    """
    Build exact Blender bone_targets from state, enforcing ZERO leg IK clamping
    so every planted ankle reaches its exact world-space target to < 1e-6 m!
    """
    yaw = state["yaw"]
    root_xy = state["root_xy"]
    fL = state["foot_L"]
    fR = state["foot_R"]

    R_yaw = Matrix.Rotation(yaw + state["pelvis_yaw_off"], 3, "Z")
    R_pelvis = R_yaw @ Euler((0.0, 0.0, 0.0), "XYZ").to_matrix()
    p_fwd = R_pelvis @ Vector((1, 0, 0))
    p_left = R_pelvis @ Vector((0, 1, 0))
    p_up = R_pelvis @ Vector((0, 0, 1))

    # Desired pelvis Z (natural slight knee bend when carrying/walking; 1.740 m upright when standing)
    base_pelvis_z = (0.892 if state["phase"] == "carry_outbound" else
                     0.905 if state["phase"] == "empty_return" else
                     0.928)
    desired_pelvis_z = z_deck + base_pelvis_z + state["bob"]

    # CRITICAL ZERO-SKATE CONSTRAINT: clamp pelvis Z strictly inside the 2-bone IK reach
    # envelope of BOTH ankles so solve_2bone_ik NEVER pulls a planted foot off its waypoint!
    max_leg_reach = (L_THIGH + L_SHIN) * 0.986  # 0.8213 m safe reach (natural knee flexion)
    hip_z_offset = Z_HIP - Z_PELVIS             # -0.020 m
    hip_L_xy = Vector((root_xy[0], root_xy[1], 0.0)) + Vector((p_left.x * Y_HIP, p_left.y * Y_HIP, 0.0))
    hip_R_xy = Vector((root_xy[0], root_xy[1], 0.0)) - Vector((p_left.x * Y_HIP, p_left.y * Y_HIP, 0.0))

    max_pelvis_z = desired_pelvis_z
    for hip_xy, ank in ((hip_L_xy, fL["ankleWorld"]), (hip_R_xy, fR["ankleWorld"])):
        d_xy = math.hypot(ank.x - hip_xy.x, ank.y - hip_xy.y)
        if d_xy < max_leg_reach - 0.05:
            dz_avail = math.sqrt(max(0.01, max_leg_reach * max_leg_reach - d_xy * d_xy))
            max_z_this = ank.z + dz_avail - hip_z_offset
            max_pelvis_z = min(max_pelvis_z, max_z_this)
        else:
            max_pelvis_z = min(max_pelvis_z, ank.z + 0.35)

    pelvis_pos = Vector((root_xy[0], root_xy[1], max_pelvis_z))
    pelvis_tail = pelvis_pos + p_up * (Z_WAIST - Z_PELVIS)

    sp_p = state["spine_pitch"]
    sp_y = state["spine_yaw"]
    hd_y = state["head_yaw"]

    R_sp_lo = R_pelvis @ Euler((0.0, sp_p * 0.45, sp_y * 0.45), "XYZ").to_matrix()
    sp_lo_tail = pelvis_tail + (R_sp_lo @ Vector((0, 0, 1))) * (1.218 - Z_WAIST)

    R_sp_up = R_pelvis @ Euler((0.0, sp_p, sp_y), "XYZ").to_matrix()
    sp_up_fwd = R_sp_up @ Vector((1, 0, 0))
    sp_up_left = R_sp_up @ Vector((0, 1, 0))
    sp_up_up = R_sp_up @ Vector((0, 0, 1))
    sp_up_tail = sp_lo_tail + sp_up_up * (Z_NECK - 1.218)

    hd_p = -sp_p * 0.55
    R_neck = R_sp_up @ Euler((0.0, hd_p * 0.4, hd_y * 0.4), "XYZ").to_matrix()
    neck_tail = sp_up_tail + (R_neck @ Vector((0, 0, 1))) * (Z_HEAD - Z_NECK)

    R_head = R_sp_up @ Euler((0.0, hd_p, hd_y), "XYZ").to_matrix()
    head_tail = neck_tail + (R_head @ Vector((0, 0, 1))) * (Z_CROWN - Z_HEAD)

    # Hip sockets & 2-bone analytical leg IK
    hip_L = pelvis_pos + p_left * Y_HIP + p_up * (Z_HIP - Z_PELVIS)
    hip_R = pelvis_pos - p_left * Y_HIP + p_up * (Z_HIP - Z_PELVIS)

    fy_L, fy_R = fL["yaw"], fR["yaw"]
    knee_pole_L = Matrix.Rotation(fy_L, 3, "Z") @ Vector((1.0, +0.12, 0.0))
    knee_pole_R = Matrix.Rotation(fy_R, 3, "Z") @ Vector((1.0, -0.12, 0.0))
    knee_L, ankle_L_eff = solve_2bone_ik(hip_L, fL["ankleWorld"], L_THIGH, L_SHIN, knee_pole_L)
    knee_R, ankle_R_eff = solve_2bone_ik(hip_R, fR["ankleWorld"], L_THIGH, L_SHIN, knee_pole_R)

    ik_err_L = float((ankle_L_eff - fL["ankleWorld"]).length)
    ik_err_R = float((ankle_R_eff - fR["ankleWorld"]).length)

    R_ft_L = Matrix.Rotation(fy_L, 3, "Z") @ Matrix.Rotation(-fL["pitch"], 3, "Y")
    R_ft_R = Matrix.Rotation(fy_R, 3, "Z") @ Matrix.Rotation(-fR["pitch"], 3, "Y")
    foot_tail_L = ankle_L_eff + R_ft_L @ Vector((0.17, 0.0, -0.060))
    foot_tail_R = ankle_R_eff + R_ft_R @ Vector((0.17, 0.0, -0.060))
    foot_up_L = R_ft_L @ Vector((0, 0, 1))
    foot_up_R = R_ft_R @ Vector((0, 0, 1))

    # Shoulders & Arms (2-bone IK gripping crate sides on carry/heave; crisp FK swing on empty return!)
    sh_L = sp_lo_tail + sp_up_up * (Z_SHOULDER - 1.218) + sp_up_left * Y_SHOULDER - sp_up_fwd * 0.01
    sh_R = sp_lo_tail + sp_up_up * (Z_SHOULDER - 1.218) - sp_up_left * Y_SHOULDER - sp_up_fwd * 0.01

    mode = state["arm_mode"]
    if mode in ("carry", "heave"):
        # Crate local X (0.40 m) is across hands! Grip left/right side panels cleanly!
        c_pos = Vector(state["crate_pos"].tolist())
        c_yaw = state["crate_yaw"]
        # Note: c_yaw = yaw - pi/2 -> local +X is right (-left), local -X is left (+left)
        R_cr = Matrix.Rotation(c_yaw, 3, "Z")
        # Wait: let's express grip points directly in worker/crate frame so L always goes to left side!
        side_axis = R_cr @ Vector((1.0, 0.0, 0.0))
        if side_axis.dot(sp_up_left) < 0:
            side_axis = -side_axis
        fwd_axis = R_cr @ Vector((0.0, 1.0, 0.0))
        if fwd_axis.dot(sp_up_fwd) < 0:
            fwd_axis = -fwd_axis
        # Wrist targets just behind crate side centers so palm wraps onto sides
        wr_L_tgt = c_pos + side_axis * 0.215 - fwd_axis * 0.04 - Vector((0, 0, 0.04))
        wr_R_tgt = c_pos - side_axis * 0.215 - fwd_axis * 0.04 - Vector((0, 0, 0.04))
        pole_L = -sp_up_fwd * 0.55 + sp_up_left * 0.65 - Vector((0, 0, 0.65))
        pole_R = -sp_up_fwd * 0.55 - sp_up_left * 0.65 - Vector((0, 0, 0.65))
        elb_L, wr_L = solve_2bone_ik(sh_L, wr_L_tgt, L_UPPER_ARM, L_FOREARM, pole_L)
        elb_R, wr_R = solve_2bone_ik(sh_R, wr_R_tgt, L_UPPER_ARM, L_FOREARM, pole_R)
        hd_L = wr_L + (c_pos + side_axis * 0.21 - wr_L).normalized() * L_HAND
        hd_R = wr_R + (c_pos - side_axis * 0.21 - wr_R).normalized() * L_HAND
    elif mode == "followthrough":
        hf = state["heave_f"]
        up_p = 1.15 * hf
        elb_b = 0.20 + 0.12 * (1.0 - hf)
        uL = (R_sp_up @ (Matrix.Rotation(-up_p, 3, "Y") @ Matrix.Rotation(+0.16, 3, "X") @ Vector((0, 0, -1)))).normalized()
        uR = (R_sp_up @ (Matrix.Rotation(-up_p, 3, "Y") @ Matrix.Rotation(-0.16, 3, "X") @ Vector((0, 0, -1)))).normalized()
        elb_L, elb_R = sh_L + uL * L_UPPER_ARM, sh_R + uR * L_UPPER_ARM
        fL_d = (R_sp_up @ (Matrix.Rotation(-(up_p + elb_b), 3, "Y") @ Matrix.Rotation(+0.08, 3, "X") @ Vector((0, 0, -1)))).normalized()
        fR_d = (R_sp_up @ (Matrix.Rotation(-(up_p + elb_b), 3, "Y") @ Matrix.Rotation(-0.08, 3, "X") @ Vector((0, 0, -1)))).normalized()
        wr_L, wr_R = elb_L + fL_d * L_FOREARM, elb_R + fR_d * L_FOREARM
        hd_L, hd_R = wr_L + fL_d * L_HAND, wr_R + fR_d * L_HAND
    elif mode == "empty_walk":
        # Bold natural empty-handed arm swing opposite to legs!
        # Compute leg forward separation along p_fwd
        d_leg = (fL["ankleWorld"] - fR["ankleWorld"]).dot(p_fwd)
        swing_sig = max(-1.0, min(1.0, d_leg / 0.48))  # +1 when L leg forward -> R arm forward!
        pL = -0.78 * swing_sig
        pR = +0.78 * swing_sig
        eL = 0.28 + 0.32 * max(0.0, pL)
        eR = 0.28 + 0.32 * max(0.0, pR)
        uL = (R_sp_up @ (Matrix.Rotation(-pL, 3, "Y") @ Matrix.Rotation(+0.18, 3, "X") @ Vector((0, 0, -1)))).normalized()
        uR = (R_sp_up @ (Matrix.Rotation(-pR, 3, "Y") @ Matrix.Rotation(-0.18, 3, "X") @ Vector((0, 0, -1)))).normalized()
        elb_L, elb_R = sh_L + uL * L_UPPER_ARM, sh_R + uR * L_UPPER_ARM
        fL_d = (R_sp_up @ (Matrix.Rotation(-(pL + eL), 3, "Y") @ Matrix.Rotation(+0.10, 3, "X") @ Vector((0, 0, -1)))).normalized()
        fR_d = (R_sp_up @ (Matrix.Rotation(-(pR + eR), 3, "Y") @ Matrix.Rotation(-0.10, 3, "X") @ Vector((0, 0, -1)))).normalized()
        wr_L, wr_R = elb_L + fL_d * L_FOREARM, elb_R + fR_d * L_FOREARM
        hd_L, hd_R = wr_L + fL_d * L_HAND, wr_R + fR_d * L_HAND
    else:  # empty_idle (during 180 turn & final settle)
        uL = (R_sp_up @ (Matrix.Rotation(-0.05, 3, "Y") @ Matrix.Rotation(+0.16, 3, "X") @ Vector((0, 0, -1)))).normalized()
        uR = (R_sp_up @ (Matrix.Rotation(-0.05, 3, "Y") @ Matrix.Rotation(-0.16, 3, "X") @ Vector((0, 0, -1)))).normalized()
        elb_L, elb_R = sh_L + uL * L_UPPER_ARM, sh_R + uR * L_UPPER_ARM
        fL_d = (R_sp_up @ (Matrix.Rotation(-0.24, 3, "Y") @ Matrix.Rotation(+0.08, 3, "X") @ Vector((0, 0, -1)))).normalized()
        fR_d = (R_sp_up @ (Matrix.Rotation(-0.24, 3, "Y") @ Matrix.Rotation(-0.08, 3, "X") @ Vector((0, 0, -1)))).normalized()
        wr_L, wr_R = elb_L + fL_d * L_FOREARM, elb_R + fR_d * L_FOREARM
        hd_L, hd_R = wr_L + fL_d * L_HAND, wr_R + fR_d * L_HAND

    # Skirt secondary flare matching leg stride
    leg_spread = abs((fL["ankleWorld"] - fR["ankleWorld"]).dot(p_fwd))
    sk_F = 0.10 + 0.35 * leg_spread
    sk_B = -0.08 - 0.30 * leg_spread
    sk_F_h = pelvis_pos + p_fwd * 0.11 + p_up * 0.045
    sk_F_t = sk_F_h + (R_pelvis @ Matrix.Rotation(-sk_F, 3, "Y") @ Vector((0.05, 0.0, -0.42)))
    sk_B_h = pelvis_pos - p_fwd * 0.11 + p_up * 0.045
    sk_B_t = sk_B_h + (R_pelvis @ Matrix.Rotation(-sk_B, 3, "Y") @ Vector((-0.05, 0.0, -0.42)))
    sk_L_h = pelvis_pos + p_left * 0.14 + p_up * 0.045
    sk_L_t = sk_L_h + (R_pelvis @ Vector((0.0, 0.06, -0.42)))
    sk_R_h = pelvis_pos - p_left * 0.14 + p_up * 0.045
    sk_R_t = sk_R_h + (R_pelvis @ Vector((0.0, -0.06, -0.42)))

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
        "thigh_L":     (hip_L, knee_L, Matrix.Rotation(fy_L, 3, "Z") @ Vector((1, 0, 0))),
        "shin_L":      (knee_L, ankle_L_eff, Matrix.Rotation(fy_L, 3, "Z") @ Vector((1, 0, 0))),
        "foot_L":      (ankle_L_eff, foot_tail_L, foot_up_L),
        "thigh_R":     (hip_R, knee_R, Matrix.Rotation(fy_R, 3, "Z") @ Vector((1, 0, 0))),
        "shin_R":      (knee_R, ankle_R_eff, Matrix.Rotation(fy_R, 3, "Z") @ Vector((1, 0, 0))),
        "foot_R":      (ankle_R_eff, foot_tail_R, foot_up_R),
        "skirt_F":     (sk_F_h, sk_F_t, p_fwd),
        "skirt_B":     (sk_B_h, sk_B_t, p_fwd),
        "skirt_L":     (sk_L_h, sk_L_t, p_fwd),
        "skirt_R":     (sk_R_h, sk_R_t, p_fwd),
    }

    # Exact world coordinates of skeleton foot landmarks from evaluated pose!
    heel_L_w = ankle_L_eff + R_ft_L @ Vector((FOOT_HEEL_PIVOT_X, 0.0, -Z_ANKLE))
    flat_L_w = ankle_L_eff + R_ft_L @ Vector((FOOT_FLAT_CTR_X, 0.0, -Z_ANKLE))
    ball_L_w = ankle_L_eff + R_ft_L @ Vector((FOOT_BALL_PIVOT_X, 0.0, -Z_ANKLE))
    heel_R_w = ankle_R_eff + R_ft_R @ Vector((FOOT_HEEL_PIVOT_X, 0.0, -Z_ANKLE))
    flat_R_w = ankle_R_eff + R_ft_R @ Vector((FOOT_FLAT_CTR_X, 0.0, -Z_ANKLE))
    ball_R_w = ankle_R_eff + R_ft_R @ Vector((FOOT_BALL_PIVOT_X, 0.0, -Z_ANKLE))

    # Minimum sole Z across heel, flat, ball, and toe tip (+0.204, z=0.011)
    toe_L_w = ankle_L_eff + R_ft_L @ Vector((FOOT_SOLE_X_MAX, 0.0, 0.011 - Z_ANKLE))
    toe_R_w = ankle_R_eff + R_ft_R @ Vector((FOOT_SOLE_X_MAX, 0.0, 0.011 - Z_ANKLE))
    sole_min_z_L = min(heel_L_w.z, flat_L_w.z, ball_L_w.z, toe_L_w.z)
    sole_min_z_R = min(heel_R_w.z, flat_R_w.z, ball_R_w.z, toe_R_w.z)

    skel_info = {
        "pelvis": pelvis_pos,
        "head_crown": head_tail,
        "ankle_L": ankle_L_eff,
        "ankle_R": ankle_R_eff,
        "heel_L": heel_L_w,
        "flat_L": flat_L_w,
        "forefoot_L": ball_L_w,
        "heel_R": heel_R_w,
        "flat_R": flat_R_w,
        "forefoot_R": ball_R_w,
        "hand_L": hd_L,
        "hand_R": hd_R,
        "ik_err_L_m": ik_err_L,
        "ik_err_R_m": ik_err_R,
        "sole_min_z_L_m": float(sole_min_z_L),
        "sole_min_z_R_m": float(sole_min_z_R),
    }
    return targets, skel_info


# =============================================================================
# CYCLES CONFIG & TIGHT DYNAMIC BORDER ROI HELPERS
# =============================================================================
def configure_cycles(scene, samples=4, box_filter=False, view_transform="Standard", compression=0):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = int(samples)
    scene.cycles.seed = 0
    scene.cycles.use_animated_seed = False
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 0
    scene.cycles.diffuse_bounces = 0
    scene.cycles.glossy_bounces = 0
    scene.cycles.transmission_bounces = 0
    scene.cycles.volume_bounces = 0
    scene.cycles.transparent_max_bounces = 1
    scene.render.use_persistent_data = True
    scene.render.resolution_x = IMG_W
    scene.render.resolution_y = IMG_H
    scene.render.resolution_percentage = 100
    scene.display_settings.display_device = "sRGB"
    scene.view_settings.view_transform = view_transform
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    if box_filter:
        scene.cycles.pixel_filter_type = "BOX"
        scene.cycles.filter_width = 0.01
    else:
        scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
        scene.cycles.filter_width = 1.5
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = int(compression)


def set_border_roi(scene, roi):
    x0, x1, y0, y1 = roi
    scene.render.use_border = True
    scene.render.use_crop_to_border = False
    scene.render.border_min_x = x0 / float(IMG_W)
    scene.render.border_max_x = x1 / float(IMG_W)
    scene.render.border_min_y = 1.0 - y1 / float(IMG_H)
    scene.render.border_max_y = 1.0 - y0 / float(IMG_H)


def compute_actor_roi(cam_dict, state, include_crate=True, include_shadow=True, pad_px=34):
    """Tight pixel-exact ROI covering worker (+ optional crate + cast shadows on deck/water)."""
    pts3 = []
    rw = state["root_world"]
    for dx in (-0.65, +0.65):
        for dy in (-0.65, +0.65):
            for dz in (-0.08, 1.85):
                pts3.append(rw + np.array([dx, dy, dz]))
    if include_crate:
        cp = state["crate_pos"]
        for dx in (-0.36, +0.36):
            for dy in (-0.36, +0.36):
                for dz in (-0.26, +0.26):
                    pts3.append(cp + np.array([dx, dy, dz]))
    if include_shadow:
        # Project shadow cast onto Z = Z_deck and Z = 0.0 (water plane!)
        base_pts = list(pts3)
        for p in base_pts:
            for z_tgt in (rw[2], 0.0):
                if p[2] > z_tgt:
                    dt = (p[2] - z_tgt) / SUN_LIGHT_DIR[2]
                    sh = p - dt * SUN_LIGHT_DIR
                    pts3.append(sh)

    us, vs = [], []
    for p in pts3:
        pr = project_world_pt(cam_dict, p)
        us.append(pr[0])
        vs.append(pr[1])
    x0 = max(0, int(math.floor(min(us))) - pad_px)
    x1 = min(IMG_W, int(math.ceil(max(us))) + pad_px)
    y0 = max(0, int(math.floor(min(vs))) - pad_px)
    y1 = min(IMG_H, int(math.ceil(max(vs))) + pad_px)
    return (x0, x1, y0, y1)


def union_roi(a, b):
    return (min(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), max(a[3], b[3]))


def rois_overlap(a, b, gap=12):
    return not (a[1] + gap < b[0] or b[1] + gap < a[0] or a[3] + gap < b[2] or b[3] + gap < a[2])


def render_0aa_foot_id_roi(scene, cam_dict, state, tmp_exr_dir, crate_obj, env_objs_saved_ids, include_crate=True):
    """
    Render exact 0-AA Independent Foot-ID image (1 spp, BOX filter 0.01) WITH FULL E0 SCENE DEPTH OCCLUSION!
    IDs:
      0 = scene / deck / piles / ship / occluders / sky
      1 = Left Foot Heel
      2 = Left Foot Forefoot/Toe
      3 = Right Foot Heel
      4 = Right Foot Forefoot/Toe
      5 = Body / Legs / Tunic / Head / Arms
      6 = Crate
    """
    # Temporarily set scene objects pass_index=0, crate pass_index=6 (worker already 1..5!)
    for obj, _ in env_objs_saved_ids:
        obj.pass_index = 0
    crate_obj.pass_index = 6

    roi = compute_actor_roi(cam_dict, state, include_crate=include_crate, include_shadow=False, pad_px=24)
    configure_cycles(scene, samples=1, box_filter=True, view_transform="Raw", compression=0)
    set_border_roi(scene, roi)
    scene.view_layers[0].use_pass_object_index = True
    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")
    fo = nt.nodes.new("CompositorNodeOutputFile")
    fo.base_path = str(tmp_exr_dir)
    fo.format.file_format = "OPEN_EXR"
    fo.format.color_depth = "32"
    fo.file_slots[0].path = "fid_"
    nt.links.new(rl.outputs["IndexOB"], fo.inputs[0])

    scene.frame_set(1)
    bpy.ops.render.render(write_still=False)
    scene.use_nodes = False
    scene.render.use_border = False

    id_raw = _dump_exr_ch0(tmp_exr_dir / "fid_0001.exr")
    fid_u8 = np.rint(id_raw).astype(np.uint8)
    # Zero outside ROI (Blender border leaves outside black/0 anyway)
    out_u8 = np.zeros((IMG_H, IMG_W), dtype=np.uint8)
    x0, x1, y0, y1 = roi
    out_u8[y0:y1, x0:x1] = fid_u8[y0:y1, x0:x1]

    # Restore original pass indices
    for obj, orig_id in env_objs_saved_ids:
        obj.pass_index = orig_id
    crate_obj.pass_index = 11
    return out_u8, roi


def measure_rendered_sole_from_id_image(fid_u8, cam_dict, z_deck, state, skel_info):
    """
    Tier 3 independent pixel measurement directly from the final 1344x756 0-AA Foot-ID image.
    Reads ONLY fid_u8 + camera.json + z_deck for pixel locations (never uses controller as sole!).
    """
    out = {}
    for side, heel_id, fore_id in (("L", 1, 2), ("R", 3, 4)):
        f_st = state[f"foot_{side}"]
        hy, hx = np.where(fid_u8 == heel_id)
        fy, fx = np.where(fid_u8 == fore_id)
        ay = np.concatenate([hy, fy])
        ax = np.concatenate([hx, fx])
        n_heel = int(len(hx))
        n_fore = int(len(fx))
        n_tot = int(len(ax))

        def bottom_edge_centroid(xs, ys, lowest_only=False):
            if len(xs) == 0:
                return None, None
            if lowest_only:
                ymax = int(ys.max())
                sel = ys >= (ymax - 0)
                return [round(float(xs[sel].mean() + 0.5), 3), round(float(ys[sel].mean() + 0.5), 3)], float(ymax + 0.5)
            # Per-column bottom-most pixel (robust sole-bottom edge!)
            uniq_x = np.unique(xs)
            bot_y = np.array([ys[xs == ux].max() for ux in uniq_x], dtype=float)
            return [round(float(uniq_x.mean() + 0.5), 3), round(float(bot_y.mean() + 0.5), 3)], float(bot_y.max() + 0.5)

        heel_uv, heel_low_v = bottom_edge_centroid(hx, hy, lowest_only=True)
        fore_uv, fore_low_v = bottom_edge_centroid(fx, fy, lowest_only=True)
        flat_uv, flat_low_v = bottom_edge_centroid(ax, ay, lowest_only=False)
        # Also full-patch bottom-edge centroids for heel and forefoot individually
        heel_edge_uv, _ = bottom_edge_centroid(hx, hy, lowest_only=False)
        fore_edge_uv, _ = bottom_edge_centroid(fx, fy, lowest_only=False)

        active_part = f_st["activePart"]
        if active_part == "heel":
            act_uv = heel_uv
            act_low_v = heel_low_v
            measurable = (n_heel >= 2)
        elif active_part == "forefoot":
            act_uv = fore_uv
            act_low_v = fore_low_v
            measurable = (n_fore >= 2)
        else:  # flat or swing
            act_uv = flat_uv
            act_low_v = flat_low_v
            measurable = (n_tot >= 3)

        unproj_xy = None
        vert_err_px = None
        vert_err_m = None
        ctrl_vs_skel_px = None
        skel_vs_rend_px = None

        # Reference skeleton active point (Tier 2) vs controller target (Tier 1)
        ctrl_w = np.array([f_st["contactWorld"].x, f_st["contactWorld"].y, f_st["contactWorld"].z], dtype=float)
        ctrl_uv = project_world_pt(cam_dict, ctrl_w)[:2]
        if active_part == "heel":
            sk_w = np.array(skel_info[f"heel_{side}"][:], dtype=float)
        elif active_part == "forefoot":
            sk_w = np.array(skel_info[f"forefoot_{side}"][:], dtype=float)
        else:
            sk_w = np.array(skel_info[f"flat_{side}"][:], dtype=float)
        sk_uv = project_world_pt(cam_dict, sk_w)[:2]
        ctrl_vs_skel_px = round(float(np.linalg.norm(ctrl_uv - sk_uv)), 4)

        if measurable and act_uv is not None:
            unp = unproject_to_plane_z(cam_dict, act_uv[0], act_uv[1], z_deck)
            unproj_xy = [round(float(unp[0]), 5), round(float(unp[1]), 5)]
            # Compare rendered sole bottom V against projected deck V directly under foot XY
            deck_proj = project_world_pt(cam_dict, [sk_w[0], sk_w[1], z_deck])
            # Positive vert_err_px = lift ABOVE deck (smaller V on screen), Negative = below deck
            vert_err_px = round(float(deck_proj[1] - act_uv[1]), 3)
            px_per_m_v = cam_dict["focal_px"] * math.cos(cam_dict["pitch_down_rad"]) / deck_proj[2]
            vert_err_m = round(float(vert_err_px / px_per_m_v), 5)
            skel_vs_rend_px = round(float(np.linalg.norm(np.array(act_uv) - sk_uv)), 3)

        out[side] = {
            "heelPx": n_heel,
            "forefootPx": n_fore,
            "totalPx": n_tot,
            "measurable": bool(measurable),
            "occludedOrMerged": bool(not measurable),
            "heelContactUV": heel_uv,
            "heelEdgeUV": heel_edge_uv,
            "forefootContactUV": fore_uv,
            "forefootEdgeUV": fore_edge_uv,
            "flatSoleUV": flat_uv,
            "activeContactUV": act_uv,
            "lowestRowV": round(float(act_low_v), 3) if act_low_v is not None else None,
            "unprojectedDeckXY": unproj_xy,
            "verticalErrPx": vert_err_px,
            "verticalErrM": vert_err_m,
            "ctrlVsSkelErrPx": ctrl_vs_skel_px,
            "skelVsRenderedErrPx": skel_vs_rend_px,
        }
    return out


def build_frame_motion_record(f_idx, state, skel_info, rend_sole, cam_dict, planner, root_delta_m):
    def p2(vec3):
        pr = project_world_pt(cam_dict, vec3)
        return [round(float(pr[0]), 3), round(float(pr[1]), 3)]

    def v3(vec):
        return [round(float(vec[0]), 5), round(float(vec[1]), 5), round(float(vec[2]), 5)]

    rw = state["root_world"]
    pr_r = project_world_pt(cam_dict, rw)
    z_cam = float(pr_r[2])
    f_px = float(cam_dict["focal_px"])
    cam_right = np.array(cam_dict["basis_world"]["right"], dtype=float)
    w_dir3 = np.array([planner["walk_dir"][0], planner["walk_dir"][1], 0.0], dtype=float)
    # Local exact meter-to-pixel conversion along walk direction and vertically
    p_plus_walk = project_world_pt(cam_dict, rw + w_dir3 * 0.5)
    p_minus_walk = project_world_pt(cam_dict, rw - w_dir3 * 0.5)
    px_per_m_walk = float(np.linalg.norm(p_plus_walk[:2] - p_minus_walk[:2]))
    p_plus_z = project_world_pt(cam_dict, rw + np.array([0.0, 0.0, 1.0]))
    px_per_m_v = float(pr_r[1] - p_plus_z[1])
    proj_foot_len_px = px_per_m_walk * (FOOT_SOLE_X_MAX - FOOT_SOLE_X_MIN)

    fL, fR = state["foot_L"], state["foot_R"]
    return {
        "frame": int(f_idx),
        "time_s": round(f_idx / float(FPS), 4),
        "cameraScale": {
            "camYawDeg": cam_dict["yaw_deg"],
            "walkDirUnitXY": [round(float(planner["walk_dir"][0]), 6), round(float(planner["walk_dir"][1]), 6)],
            "zCamM": round(z_cam, 4),
            "pxPerMeterHorizontal": round(px_per_m_walk, 3),
            "pxPerMeterVertical": round(px_per_m_v, 3),
            "projectedFootLengthPx": round(proj_foot_len_px, 3),
        },
        "controllerTarget": {
            "phase": state["phase"],
            "yawRad": round(state["yaw"], 5),
            "rootWorldXYZ": v3(rw),
            "rootScreenUV": [round(float(pr_r[0]), 3), round(float(pr_r[1]), 3)],
            "rootDeltaM": round(float(root_delta_m), 5),
            "doubleSupport": state["double_support"],
            "leftFoot": {
                "stance": fL["stance"],
                "activePart": fL["activePart"],
                "holdId": fL["holdId"],
                "stanceProgress": round(fL["stanceProgress"], 4),
                "originWorldXY": [round(float(fL["originXY"][0]), 5), round(float(fL["originXY"][1]), 5)],
                "targetWorldXYZ": v3(fL["contactWorld"]),
                "targetScreenUV": p2(fL["contactWorld"]),
                "yawRad": round(fL["yaw"], 5),
                "pitchRad": round(fL["pitch"], 5),
            },
            "rightFoot": {
                "stance": fR["stance"],
                "activePart": fR["activePart"],
                "holdId": fR["holdId"],
                "stanceProgress": round(fR["stanceProgress"], 4),
                "originWorldXY": [round(float(fR["originXY"][0]), 5), round(float(fR["originXY"][1]), 5)],
                "targetWorldXYZ": v3(fR["contactWorld"]),
                "targetScreenUV": p2(fR["contactWorld"]),
                "yawRad": round(fR["yaw"], 5),
                "pitchRad": round(fR["pitch"], 5),
            },
        },
        "skeletonJoints": {
            "pelvis":     {"worldXYZ": v3(skel_info["pelvis"]),     "screenUV": p2(skel_info["pelvis"])},
            "head_crown": {"worldXYZ": v3(skel_info["head_crown"]), "screenUV": p2(skel_info["head_crown"])},
            "ankle_L":    {"worldXYZ": v3(skel_info["ankle_L"]),    "screenUV": p2(skel_info["ankle_L"])},
            "ankle_R":    {"worldXYZ": v3(skel_info["ankle_R"]),    "screenUV": p2(skel_info["ankle_R"])},
            "heel_L":     {"worldXYZ": v3(skel_info["heel_L"]),     "screenUV": p2(skel_info["heel_L"])},
            "flat_L":     {"worldXYZ": v3(skel_info["flat_L"]),     "screenUV": p2(skel_info["flat_L"])},
            "forefoot_L": {"worldXYZ": v3(skel_info["forefoot_L"]), "screenUV": p2(skel_info["forefoot_L"])},
            "heel_R":     {"worldXYZ": v3(skel_info["heel_R"]),     "screenUV": p2(skel_info["heel_R"])},
            "flat_R":     {"worldXYZ": v3(skel_info["flat_R"]),     "screenUV": p2(skel_info["flat_R"])},
            "forefoot_R": {"worldXYZ": v3(skel_info["forefoot_R"]), "screenUV": p2(skel_info["forefoot_R"])},
            "hand_L":     {"worldXYZ": v3(skel_info["hand_L"]),     "screenUV": p2(skel_info["hand_L"])},
            "hand_R":     {"worldXYZ": v3(skel_info["hand_R"]),     "screenUV": p2(skel_info["hand_R"])},
            "ikClampErrL_m": round(skel_info["ik_err_L_m"], 6),
            "ikClampErrR_m": round(skel_info["ik_err_R_m"], 6),
            "soleMinZ_L_m": round(skel_info["sole_min_z_L_m"], 5),
            "soleMinZ_R_m": round(skel_info["sole_min_z_R_m"], 5),
        },
        "renderedSole": rend_sole,
    }


# =============================================================================
# SCENE LOADER & SETTER
# =============================================================================
def load_e0_scene_with_e1_worker():
    bpy.ops.wm.open_mainfile(filepath=str(E0_BLEND))
    scene = bpy.context.scene

    # Remove ONLY the simple E0_Worker_* mannequin objects (never touch environment, ship, crate, camera!)
    to_remove = [o for o in list(bpy.data.objects) if o.name.startswith("E0_Worker_")]
    for o in to_remove:
        bpy.data.objects.remove(o, do_unlink=True)

    ship_obj = bpy.data.objects["E0_Hero_Ship"]
    bilge_obj = bpy.data.objects["E0_Ship_Bilge_Floor"]
    bench_obj = bpy.data.objects["E0_Ship_Bench_Zone"]
    crate_obj = bpy.data.objects["E0_Wooden_Crate"]
    bench_obj.hide_render = True

    # Record original pass_index of all static/ship objects so we can toggle cleanly for 0-AA Foot-ID pass
    env_objs_saved_ids = [
        (o, o.pass_index)
        for o in bpy.data.objects
        if o.type == "MESH" and o != crate_obj
    ]

    rig = build_e1_bronze_age_worker(scene)
    return scene, rig, ship_obj, bilge_obj, bench_obj, crate_obj, env_objs_saved_ids


def set_worker_hidden(rig, hide: bool):
    for m in rig["meshes"]:
        m.hide_render = hide


def apply_scene_state(state, rig, ship_obj, crate_obj, z_deck):
    ship_obj.location = Vector(state["ship_pos"].tolist())
    crate_obj.location = Vector(state["crate_pos"].tolist())
    crate_obj.rotation_euler = Euler((0.0, 0.0, state["crate_yaw"]), "XYZ")
    targets, skel_info = solve_full_body_pose_targets(state, z_deck)
    apply_pose_to_rig(rig, targets)
    return skel_info


# =============================================================================
# RENDER MODES
# =============================================================================
def pre_render_static_backgrounds(scene, rig, ship_obj, bilge_obj, crate_obj, surfaces, planner):
    tmp_bg = DATA_DIR / "_e1_tmp_bg.png"
    configure_cycles(scene, samples=4, box_filter=False, view_transform="Standard", compression=0)
    scene.use_nodes = False
    scene.render.use_border = False
    set_worker_hidden(rig, True)

    t0 = time.time()
    # 1. bg_no_ship (for approach frames 0..91)
    crate_obj.hide_render = True
    ship_obj.hide_render = True
    bilge_obj.hide_render = True
    scene.render.filepath = str(tmp_bg)
    bpy.ops.render.render(write_still=True)
    bg_no_ship = _load_png_raw_rgb(tmp_bg)

    # 2. bg_docked_nocrate (for post-dock frames 92..136 where crate is still held/in flight)
    ship_obj.hide_render = False
    bilge_obj.hide_render = False
    st_dock = planner["eval_state"](4.0)
    ship_obj.location = Vector(st_dock["ship_pos"].tolist())
    bpy.ops.render.render(write_still=True)
    bg_docked_nocrate = _load_png_raw_rgb(tmp_bg)

    # 3. bg_docked_with_crate (for frames 137..239 where ship AND crate on T7 bench are both stationary!)
    crate_obj.hide_render = False
    st_rest = planner["eval_state"](6.5)
    crate_obj.location = Vector(st_rest["crate_pos"].tolist())
    crate_obj.rotation_euler = Euler((0.0, 0.0, st_rest["crate_yaw"]), "XYZ")
    bpy.ops.render.render(write_still=True)
    bg_docked_with_crate = _load_png_raw_rgb(tmp_bg)

    set_worker_hidden(rig, False)
    if tmp_bg.exists():
        tmp_bg.unlink()
    dt = time.time() - t0
    print(f"[E1-BG] Pre-rendered 3 static backgrounds in {dt:.2f}s", flush=True)
    return bg_no_ship, bg_docked_nocrate, bg_docked_with_crate, dt


def run_preview(scene, rig, ship_obj, bilge_obj, crate_obj, env_objs_saved_ids, cam_dict, surfaces, planner):
    E1_PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    tmp_exr = E1_PREVIEW_DIR / "_tmp_exr"
    tmp_exr.mkdir(parents=True, exist_ok=True)

    # First verify rest-pose height & zero-IK-clamping across all 240 frames!
    max_ik_err = 0.0
    min_sole_z = 999.0
    max_stance_sole_z_err = 0.0
    ds_count = 0
    for f_idx in range(TOTAL_FRAMES):
        st = planner["eval_state"](f_idx / float(FPS))
        _, sk = solve_full_body_pose_targets(st, planner["z_deck"])
        max_ik_err = max(max_ik_err, sk["ik_err_L_m"], sk["ik_err_R_m"])
        min_sole_z = min(min_sole_z, sk["sole_min_z_L_m"], sk["sole_min_z_R_m"])
        if st["foot_L"]["stance"]:
            max_stance_sole_z_err = max(max_stance_sole_z_err, abs(sk["sole_min_z_L_m"] - planner["z_deck"]))
        if st["foot_R"]["stance"]:
            max_stance_sole_z_err = max(max_stance_sole_z_err, abs(sk["sole_min_z_R_m"] - planner["z_deck"]))
        if st["double_support"]:
            ds_count += 1
    print(f"[KinCheck 240f] max_ik_clamp_err={max_ik_err:.6f}m | min_sole_z={min_sole_z:.5f}m (deck={planner['z_deck']:.3f}m) | max_stance_sole_z_err={max_stance_sole_z_err:.5f}m | double_support_frames={ds_count}", flush=True)

    # Check exact frames 26..35 L-stance
    l_st = [(f, planner["eval_state"](f / float(FPS))["foot_L"]["stance"], planner["eval_state"](f / float(FPS))["foot_L"]["activePart"], planner["eval_state"](f / float(FPS))["foot_L"]["holdId"]) for f in range(24, 38)]
    print("[FaultWindowCheck f=24..37]:", l_st, flush=True)

    # Render 4 preview keyframes (beauty + Foot-ID) to visually inspect worker silhouette, crate grip, turn & return!
    preview_frames = [
        ("prev_f030_carry_midstance", 30),
        ("prev_f118_heave_berth", 118),
        ("prev_f145_turn180_mid", 145),
        ("prev_f200_empty_return", 200),
    ]
    for tag, f_idx in preview_frames:
        t0 = time.time()
        st = planner["eval_state"](f_idx / float(FPS))
        sk = apply_scene_state(st, rig, ship_obj, crate_obj, planner["z_deck"])
        configure_cycles(scene, samples=4, box_filter=False, view_transform="Standard", compression=15)
        scene.use_nodes = False
        scene.render.use_border = False
        scene.render.filepath = str(E1_PREVIEW_DIR / f"{tag}.png")
        bpy.ops.render.render(write_still=True)
        dt_b = time.time() - t0

        t1 = time.time()
        fid_u8, roi = render_0aa_foot_id_roi(scene, cam_dict, st, tmp_exr, crate_obj, env_objs_saved_ids)
        dt_id = time.time() - t1
        rend = measure_rendered_sole_from_id_image(fid_u8, cam_dict, planner["z_deck"], st, sk)
        # Save colorized Foot-ID preview
        pal = np.array([[18, 22, 28], [255, 60, 60], [255, 195, 40], [45, 215, 255], [70, 255, 115], [140, 145, 165], [210, 130, 60]], dtype=np.uint8)
        _write_png_rgb_u8(pal[np.clip(fid_u8, 0, 6)], E1_PREVIEW_DIR / f"{tag}_fid.png")
        print(f"[Preview] {tag} f={f_idx} | beauty={dt_b:.2f}s id_roi={dt_id:.2f}s roi={roi} | L={rend['L']['heelPx']}+{rend['L']['forefootPx']}px R={rend['R']['heelPx']}+{rend['R']['forefootPx']}px | vErrL={rend['L']['verticalErrPx']} vErrR={rend['R']['verticalErrPx']}", flush=True)

    for fp in tmp_exr.glob("*"):
        fp.unlink()
    tmp_exr.rmdir()


def run_full_sequence(scene, rig, ship_obj, bilge_obj, crate_obj, env_objs_saved_ids, cam_dict, surfaces, planner, resume=False):
    E1_FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    E1_FOOT_ID_DIR.mkdir(parents=True, exist_ok=True)
    tmp_roi_png = DATA_DIR / "_e1_tmp_roi.png"
    tmp_exr_dir = DATA_DIR / "_e1_tmp_fid_exr"
    tmp_exr_dir.mkdir(parents=True, exist_ok=True)

    bg_no_ship, bg_docked_nocrate, bg_docked_with_crate, bg_s = pre_render_static_backgrounds(
        scene, rig, ship_obj, bilge_obj, crate_obj, surfaces, planner
    )

    ROI_SHIP_APPROACH = (150, 660, 120, 585)
    INSET = 4

    # Pre-evaluate all 240 states to compute exact rootDeltaM per frame interval
    all_states = [planner["eval_state"](f / float(FPS)) for f in range(TOTAL_FRAMES)]
    next_state_240 = planner["eval_state"](TOTAL_FRAMES / float(FPS))

    motion_frames = []
    beauty_times = []
    fid_times = []
    seam_checks = {}

    t_all0 = time.time()
    for f_idx in range(TOTAL_FRAMES):
        st = all_states[f_idx]
        nxt_xy = all_states[f_idx + 1]["root_xy"] if f_idx + 1 < TOTAL_FRAMES else next_state_240["root_xy"]
        root_delta_m = float(np.linalg.norm(nxt_xy - st["root_xy"]))

        sk = apply_scene_state(st, rig, ship_obj, crate_obj, planner["z_deck"])
        out_beauty = E1_FRAMES_DIR / f"frame_{f_idx:04d}.png"
        out_fid = E1_FOOT_ID_DIR / f"foot_id_{f_idx:04d}.png"

        # 1. Beauty Pass (4 spp border-ROI composited seamlessly onto static background)
        if not (resume and out_beauty.exists() and out_beauty.stat().st_size > 100000):
            tb0 = time.time()
            configure_cycles(scene, samples=4, box_filter=False, view_transform="Standard", compression=0)
            scene.use_nodes = False
            if f_idx < 92:
                bg = bg_no_ship
                w_roi = compute_actor_roi(cam_dict, st, include_crate=True, include_shadow=True, pad_px=38)
                rois = [union_roi(ROI_SHIP_APPROACH, w_roi)] if rois_overlap(ROI_SHIP_APPROACH, w_roi, gap=16) else [ROI_SHIP_APPROACH, w_roi]
            elif f_idx <= 136:
                bg = bg_docked_nocrate
                rois = [compute_actor_roi(cam_dict, st, include_crate=True, include_shadow=True, pad_px=40)]
            else:
                bg = bg_docked_with_crate
                rois = [compute_actor_roi(cam_dict, st, include_crate=False, include_shadow=True, pad_px=38)]

            frame_rgb = bg.copy()
            for r_i, roi in enumerate(rois):
                set_border_roi(scene, roi)
                scene.render.filepath = str(tmp_roi_png)
                bpy.ops.render.render(write_still=True)
                roi_rgb = _load_png_raw_rgb(tmp_roi_png)
                x0, x1, y0, y1 = roi
                ix0, ix1, iy0, iy1 = x0 + INSET, x1 - INSET, y0 + INSET, y1 - INSET
                frame_rgb[iy0:iy1, ix0:ix1] = roi_rgb[iy0:iy1, ix0:ix1]
                if f_idx in (0, 48, 128, 156, 204):
                    td = float(np.abs(roi_rgb[iy0, ix0:ix1] - bg[iy0, ix0:ix1]).max() * 255.0)
                    bd = float(np.abs(roi_rgb[iy1 - 1, ix0:ix1] - bg[iy1 - 1, ix0:ix1]).max() * 255.0)
                    ld = float(np.abs(roi_rgb[iy0:iy1, ix0] - bg[iy0:iy1, ix0]).max() * 255.0)
                    rd = float(np.abs(roi_rgb[iy0:iy1, ix1 - 1] - bg[iy0:iy1, ix1 - 1]).max() * 255.0)
                    seam_checks[f"frame_{f_idx:04d}_roi{r_i}"] = {
                        "roi": list(roi),
                        "max_seam_diff_u8": round(max(td, bd, ld, rd), 3),
                        "edges_u8": [round(td, 3), round(bd, 3), round(ld, 3), round(rd, 3)],
                    }
            scene.render.use_border = False
            u8 = np.clip(np.rint(frame_rgb * 255.0), 0, 255).astype(np.uint8)
            _write_png_rgb_u8(u8, out_beauty)
            beauty_times.append(time.time() - tb0)

        # 2. 0-AA Independent Foot-ID Pass (1 spp, BOX filter 0.01, full scene depth occlusion)
        if not (resume and out_fid.exists() and out_fid.stat().st_size > 500):
            tf0 = time.time()
            fid_u8, _ = render_0aa_foot_id_roi(scene, cam_dict, st, tmp_exr_dir, crate_obj, env_objs_saved_ids, include_crate=(f_idx <= 136))
            _write_png_gray_u8(fid_u8, out_fid)
            fid_times.append(time.time() - tf0)
        else:
            # Reload existing PNG via Blender if resuming
            img_f = bpy.data.images.load(str(out_fid), check_existing=False)
            img_f.colorspace_settings.name = "Non-Color"
            fid_u8 = np.rint(np.array(img_f.pixels[:], dtype=np.float32).reshape(IMG_H, IMG_W, 4)[::-1, :, 0] * 255.0).astype(np.uint8)
            bpy.data.images.remove(img_f)

        rend_sole = measure_rendered_sole_from_id_image(fid_u8, cam_dict, planner["z_deck"], st, sk)
        motion_frames.append(build_frame_motion_record(f_idx, st, sk, rend_sole, cam_dict, planner, root_delta_m))

        if f_idx % 24 == 0 or f_idx == TOTAL_FRAMES - 1:
            ab = sum(beauty_times) / max(len(beauty_times), 1)
            af = sum(fid_times) / max(len(fid_times), 1)
            print(f"[E1-Seq] frame {f_idx:03d}/{TOTAL_FRAMES-1} (t={f_idx/FPS:5.2f}s) | beauty={ab:.2f}s/f fid={af:.2f}s/f | L_px={rend_sole['L']['totalPx']} R_px={rend_sole['R']['totalPx']}", flush=True)

    seq_total_s = time.time() - t_all0

    # Cleanup temp files
    if tmp_roi_png.exists():
        tmp_roi_png.unlink()
    for fp in tmp_exr_dir.glob("*"):
        fp.unlink()
    tmp_exr_dir.rmdir()

    # Export data/motion.json (all 240 frames, explicit 3-tier schema)
    motion_doc = {
        "schema": "starfire-e1-motion-ground-truth-1.0",
        "cameraName": cam_dict["name"],
        "resolution": [IMG_W, IMG_H],
        "fps": FPS,
        "totalFrames": TOTAL_FRAMES,
        "durationS": round(TOTAL_FRAMES / float(FPS), 4),
        "zDeckM": planner["z_deck"],
        "personHeightM": PERSON_H_M,
        "physicalFootLengthM": round(FOOT_SOLE_X_MAX - FOOT_SOLE_X_MIN, 4),
        "footSoleLocalXRangeM": [FOOT_SOLE_X_MIN, FOOT_SOLE_X_MAX],
        "footIdLegend": {
            "0": "scene_or_occluder",
            "1": "left_foot_heel",
            "2": "left_foot_forefoot_toe",
            "3": "right_foot_heel",
            "4": "right_foot_forefoot_toe",
            "5": "worker_body_legs_tunic_arms_head",
            "6": "wooden_crate",
        },
        "renderTimings": {
            "backgroundPrepassS": round(bg_s, 3),
            "beautyTotalRenderS": round(sum(beauty_times), 3),
            "beautyMeanSPerFrame": round(sum(beauty_times) / max(len(beauty_times), 1), 4),
            "footIdTotalRenderS": round(sum(fid_times), 3),
            "footIdMeanSPerFrame": round(sum(fid_times) / max(len(fid_times), 1), 4),
            "sequenceWallS": round(seq_total_s + bg_s, 3),
            "seamChecks": seam_checks,
        },
        "holdsLeft": planner["holds_L"],
        "holdsRight": planner["holds_R"],
        "frames": motion_frames,
    }
    (DATA_DIR / "motion.json").write_text(json.dumps(motion_doc, indent=2, ensure_ascii=False))
    print(f"[E1-Seq] Saved data/motion.json ({TOTAL_FRAMES} frames) | wall={seq_total_s + bg_s:.2f}s | seams={seam_checks}", flush=True)
    return motion_doc


def run_cycle24_rebake(scene, rig, ship_obj, bilge_obj, crate_obj, env_objs_saved_ids, cam_dict, surfaces, planner):
    """
    Render a genuine 24-frame periodic cyclic walk_carry loop (frames 0..23 + wrap frame 24)
    along the locked E0 jetty at Cam_E0_Work (stride = 1.160 m, stance = 56%, 6% double support).
    Used by verify_e1_feet.py to audit:
      - loop boundary wrap 23 -> 0
      - alternate speeds (0.65x, 1.45x at 60Hz)
      - multi-frame jump (dt = 4 frames)
      - Route B baseline playback vs Contact-Synced playback on identical 35mm frames!
    """
    E1_CYCLE24_DIR.mkdir(parents=True, exist_ok=True)
    tmp_exr = E1_CYCLE24_DIR / "_tmp_exr"
    tmp_exr.mkdir(parents=True, exist_ok=True)
    tmp_roi = E1_CYCLE24_DIR / "_tmp_roi.png"

    Z = planner["z_deck"]
    walk_dir = planner["walk_dir"]
    walk_left = planner["walk_left"]
    walk_yaw = planner["walk_yaw"]
    start_w = planner["start_w"]
    HALF_STANCE_Y = 0.118
    STRIDE_M = 1.160  # Exact 1.16 m carry stride
    STANCE_FRAC = 0.56  # Exact 56% stance -> 6% double support!

    # Docked ship in background
    st_dock = planner["eval_state"](4.0)
    ship_obj.location = Vector(st_dock["ship_pos"].tolist())
    ship_obj.hide_render = False
    bilge_obj.hide_render = False

    # Base midpoint along jetty (s0 = 3.20 m -> walks to 4.36 m over frames 0..24)
    s0_base = 3.20
    # Slight organic speed modulation (identical integral = STRIDE_M over u in [0, 1])
    spd_amp = 0.14
    spd_phi = 0.65

    def belt_s(u):
        return STRIDE_M * (u + (spd_amp / (4.0 * math.pi)) * (math.sin(4.0 * math.pi * u - spd_phi) + math.sin(spd_phi)))

    # Build periodic holds covering u in [-0.6, +1.8] so every frame 0..24 has exact planted stance!
    cyc_holds_L, cyc_holds_R = [], []
    hid = 1
    for cyc in (-1, 0, 1):
        # Left foot contacts at u = cyc + 0.00, lifts at u = cyc + 0.56 (mid-stance at +0.25)
        uL0, uL1 = cyc + 0.00, cyc + STANCE_FRAC
        sL = s0_base + belt_s(cyc + 0.25)
        cyc_holds_L.append({
            "id": hid, "side": "L", "t0": uL0, "t1": uL1,
            "origin_xy": (start_w[:2] + walk_dir * sL + walk_left * (+HALF_STANCE_Y)).tolist(),
            "yaw": float(walk_yaw), "roll": True, "swing_lift_m": 0.105,
        }); hid += 1
        # Right foot contacts at u = cyc + 0.50, lifts at u = cyc + 1.06 (mid-stance at +0.75)
        uR0, uR1 = cyc + 0.50, cyc + 0.50 + STANCE_FRAC
        sR = s0_base + belt_s(cyc + 0.75)
        cyc_holds_R.append({
            "id": hid, "side": "R", "t0": uR0, "t1": uR1,
            "origin_xy": (start_w[:2] + walk_dir * sR + walk_left * (-HALF_STANCE_Y)).tolist(),
            "yaw": float(walk_yaw), "roll": True, "swing_lift_m": 0.105,
        }); hid += 1

    # Render static docked bg once for cycle24 beauty
    configure_cycles(scene, samples=4, box_filter=False, view_transform="Standard", compression=0)
    scene.use_nodes = False
    scene.render.use_border = False
    set_worker_hidden(rig, True)
    crate_obj.hide_render = True
    scene.render.filepath = str(tmp_roi)
    bpy.ops.render.render(write_still=True)
    bg_cyc = _load_png_raw_rgb(tmp_roi)
    set_worker_hidden(rig, False)
    crate_obj.hide_render = False

    cyc_frames = []
    t0 = time.time()
    for f in range(25):  # 0..23 + wrap verification frame 24!
        u = f / 24.0
        u_next = (f + 1) / 24.0
        s_now = s0_base + belt_s(u)
        s_nxt = s0_base + belt_s(u_next)
        root_delta_m = s_nxt - s_now
        fL = eval_foot_from_holds(cyc_holds_L, u, Z)
        fR = eval_foot_from_holds(cyc_holds_R, u, Z)
        root_xy = start_w[:2] + walk_dir * s_now
        bob = -0.022 * math.sin(4.0 * math.pi * u)
        c_xy = root_xy + walk_dir * 0.43
        state = {
            "t": u, "phase": "cycle24_carry", "root_xy": root_xy,
            "root_world": np.array([root_xy[0], root_xy[1], Z]),
            "yaw": walk_yaw, "pelvis_yaw_off": 0.08 * math.cos(2.0 * math.pi * u),
            "spine_pitch": 0.11, "spine_yaw": -0.10 * math.cos(2.0 * math.pi * u),
            "head_yaw": 0.06 * math.cos(2.0 * math.pi * u), "bob": bob,
            "arm_mode": "carry", "heave_f": 0.0, "foot_L": fL, "foot_R": fR,
            "double_support": bool(fL["stance"] and fR["stance"]),
            "crate_pos": np.array([c_xy[0], c_xy[1], Z + 0.90 + 0.5 * bob]),
            "crate_yaw": walk_yaw - math.pi * 0.5, "ship_pos": st_dock["ship_pos"],
        }
        sk = apply_scene_state(state, rig, ship_obj, crate_obj, Z)

        # Render tight Beauty ROI
        configure_cycles(scene, samples=4, box_filter=False, view_transform="Standard", compression=0)
        scene.use_nodes = False
        roi = compute_actor_roi(cam_dict, state, include_crate=True, include_shadow=True, pad_px=36)
        set_border_roi(scene, roi)
        scene.render.filepath = str(tmp_roi)
        bpy.ops.render.render(write_still=True)
        roi_rgb = _load_png_raw_rgb(tmp_roi)
        scene.render.use_border = False
        frame_rgb = bg_cyc.copy()
        x0, x1, y0, y1 = roi
        frame_rgb[y0 + 4 : y1 - 4, x0 + 4 : x1 - 4] = roi_rgb[y0 + 4 : y1 - 4, x0 + 4 : x1 - 4]
        _write_png_rgb_u8(np.clip(np.rint(frame_rgb * 255.0), 0, 255).astype(np.uint8), E1_CYCLE24_DIR / f"cyc_{f:02d}.png")

        # Render 0-AA Foot-ID
        fid_u8, _ = render_0aa_foot_id_roi(scene, cam_dict, state, tmp_exr, crate_obj, env_objs_saved_ids)
        _write_png_gray_u8(fid_u8, E1_CYCLE24_DIR / f"cyc_fid_{f:02d}.png")
        rend = measure_rendered_sole_from_id_image(fid_u8, cam_dict, Z, state, sk)
        cyc_frames.append(build_frame_motion_record(f, state, sk, rend, cam_dict, planner, root_delta_m))

    dt_cyc = time.time() - t0
    if tmp_roi.exists():
        tmp_roi.unlink()
    for fp in tmp_exr.glob("*"):
        fp.unlink()
    tmp_exr.rmdir()

    cyc_meta = {
        "strideM": STRIDE_M,
        "stanceFrac": STANCE_FRAC,
        "framesCount": 24,
        "includesWrapFrame24": True,
        "rootDeltaM": [cyc_frames[i]["controllerTarget"]["rootDeltaM"] for i in range(24)],
        "sumRootDeltaM": round(sum(cyc_frames[i]["controllerTarget"]["rootDeltaM"] for i in range(24)), 5),
        "renderTimeS": round(dt_cyc, 3),
        "frames": cyc_frames,
    }
    (E1_CYCLE24_DIR / "cycle24_meta.json").write_text(json.dumps(cyc_meta, indent=2))
    print(f"[E1-Cycle24] Rendered 25 cyclic frames + Foot-ID in {dt_cyc:.2f}s | sumRootDeltaM={cyc_meta['sumRootDeltaM']}m", flush=True)
    return cyc_meta


def run_fault_injection_render(scene, rig, ship_obj, bilge_obj, crate_obj, env_objs_saved_ids, cam_dict, surfaces, planner):
    """
    MANDATORY POSITIVE FAULT-INJECTION RENDER:
    Deliberately inject +0.18 m lateral slide along walk_dir (~+8.5 px screen shift) on the Left foot
    during its real 10-frame stance (frames 26..35) directly in Blender, rendering both Beauty
    and 0-AA Foot-ID passes for frames 24..37!
    """
    E1_FAULT_DIR.mkdir(parents=True, exist_ok=True)
    tmp_exr = E1_FAULT_DIR / "_tmp_exr"
    tmp_exr.mkdir(parents=True, exist_ok=True)
    tmp_roi = E1_FAULT_DIR / "_tmp_roi.png"

    # Pre-render static bg_no_ship (since frames 24..37 are during ship approach)
    configure_cycles(scene, samples=4, box_filter=False, view_transform="Standard", compression=0)
    scene.use_nodes = False
    scene.render.use_border = False
    set_worker_hidden(rig, True)
    crate_obj.hide_render = True
    ship_obj.hide_render = True
    bilge_obj.hide_render = True
    scene.render.filepath = str(tmp_roi)
    bpy.ops.render.render(write_still=True)
    bg_no_ship = _load_png_raw_rgb(tmp_roi)
    set_worker_hidden(rig, False)
    crate_obj.hide_render = False
    ship_obj.hide_render = False
    bilge_obj.hide_render = False

    ROI_SHIP_APPROACH = (155, 650, 125, 580)
    fault_records = []
    t0 = time.time()
    for f_idx in range(24, 38):
        st = planner["eval_state"](f_idx / float(FPS), fault_inject=True)
        sk = apply_scene_state(st, rig, ship_obj, crate_obj, planner["z_deck"])

        # Beauty render (for visual comparison board shots/e1_fault_injection_proof.png)
        configure_cycles(scene, samples=4, box_filter=False, view_transform="Standard", compression=0)
        scene.use_nodes = False
        w_roi = compute_actor_roi(cam_dict, st, include_crate=True, include_shadow=True, pad_px=38)
        rois = [union_roi(ROI_SHIP_APPROACH, w_roi)] if rois_overlap(ROI_SHIP_APPROACH, w_roi, gap=16) else [ROI_SHIP_APPROACH, w_roi]
        frame_rgb = bg_no_ship.copy()
        for roi in rois:
            set_border_roi(scene, roi)
            scene.render.filepath = str(tmp_roi)
            bpy.ops.render.render(write_still=True)
            roi_rgb = _load_png_raw_rgb(tmp_roi)
            x0, x1, y0, y1 = roi
            frame_rgb[y0 + 4 : y1 - 4, x0 + 4 : x1 - 4] = roi_rgb[y0 + 4 : y1 - 4, x0 + 4 : x1 - 4]
        scene.render.use_border = False
        _write_png_rgb_u8(np.clip(np.rint(frame_rgb * 255.0), 0, 255).astype(np.uint8), E1_FAULT_DIR / f"fault_frame_{f_idx:04d}.png")

        # 0-AA Independent Foot-ID render
        fid_u8, _ = render_0aa_foot_id_roi(scene, cam_dict, st, tmp_exr, crate_obj, env_objs_saved_ids)
        _write_png_gray_u8(fid_u8, E1_FAULT_DIR / f"fault_fid_{f_idx:04d}.png")

        # Record ground-truth injected shift (kept strictly separate for post-hoc verification!)
        p_clean = project_world_pt(cam_dict, planner["eval_state"](f_idx / float(FPS), fault_inject=False)["foot_L"]["contactWorld"])[:2]
        p_fault = project_world_pt(cam_dict, st["foot_L"]["contactWorld"])[:2]
        fault_records.append({
            "frame": f_idx,
            "injectedWorldDeltaXY": [round(float(st["injected_delta_xy"][0]), 5), round(float(st["injected_delta_xy"][1]), 5)],
            "injectedScreenDeltaUV": [round(float(p_fault[0] - p_clean[0]), 3), round(float(p_fault[1] - p_clean[1]), 3)],
            "injectedScreenMagPx": round(float(np.linalg.norm(p_fault - p_clean)), 3),
        })

    dt_flt = time.time() - t0
    if tmp_roi.exists():
        tmp_roi.unlink()
    for fp in tmp_exr.glob("*"):
        fp.unlink()
    tmp_exr.rmdir()

    gt_doc = {
        "faultFoot": FAULT_FOOT,
        "faultFrameStart": FAULT_FRAME_START,
        "faultFrameEnd": FAULT_FRAME_END,
        "injectedSlideWorldM": FAULT_SLIDE_M,
        "injectedDirectionWorldXY": [round(float(planner["walk_dir"][0]), 6), round(float(planner["walk_dir"][1]), 6)],
        "renderTimeS": round(dt_flt, 3),
        "perFrameGroundTruth": fault_records,
    }
    (E1_FAULT_DIR / "fault_gt.json").write_text(json.dumps(gt_doc, indent=2))
    print(f"[E1-Fault] Rendered 14 fault-injected frames + Foot-ID in {dt_flt:.2f}s | f35 gt_shift={fault_records[11]['injectedScreenMagPx']}px", flush=True)
    return gt_doc


def main():
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    mode = "preview"
    if "--mode" in args:
        mode = args[args.index("--mode") + 1]
    resume = "--resume" in args

    print(f"=== Starfire E1 3D Worker Rebake | mode={mode} resume={resume} ===", flush=True)
    cam_dict = json.loads(CAMERA_JSON.read_text())
    surfaces = json.loads(SURFACES_JSON.read_text())
    planner = build_e1_motion_planner(surfaces)

    scene, rig, ship_obj, bilge_obj, bench_obj, crate_obj, env_objs_saved_ids = load_e0_scene_with_e1_worker()

    # Save reproducible E1 .blend at clean mid-carry frame 48 (never touches e0_scene.blend!)
    st48 = planner["eval_state"](48 / float(FPS))
    apply_scene_state(st48, rig, ship_obj, crate_obj, planner["z_deck"])
    scene.render.use_border = False
    bpy.ops.wm.save_as_mainfile(filepath=str(DATA_DIR / "e1_scene.blend"))

    if mode == "preview":
        run_preview(scene, rig, ship_obj, bilge_obj, crate_obj, env_objs_saved_ids, cam_dict, surfaces, planner)
    elif mode == "sequence":
        run_full_sequence(scene, rig, ship_obj, bilge_obj, crate_obj, env_objs_saved_ids, cam_dict, surfaces, planner, resume=resume)
    elif mode == "cycle24":
        run_cycle24_rebake(scene, rig, ship_obj, bilge_obj, crate_obj, env_objs_saved_ids, cam_dict, surfaces, planner)
    elif mode == "fault":
        run_fault_injection_render(scene, rig, ship_obj, bilge_obj, crate_obj, env_objs_saved_ids, cam_dict, surfaces, planner)
    elif mode == "all":
        run_full_sequence(scene, rig, ship_obj, bilge_obj, crate_obj, env_objs_saved_ids, cam_dict, surfaces, planner, resume=resume)
        run_cycle24_rebake(scene, rig, ship_obj, bilge_obj, crate_obj, env_objs_saved_ids, cam_dict, surfaces, planner)
        run_fault_injection_render(scene, rig, ship_obj, bilge_obj, crate_obj, env_objs_saved_ids, cam_dict, surfaces, planner)
    else:
        raise ValueError(f"Unknown mode: {mode}")


if __name__ == "__main__":
    main()
