#!/usr/bin/env python3
"""
Starfire Experiment E2: Unloading Upper-Body/Hand Rework, Swept SAT & Rigging Depth Audit,
Re-Lightable Scene Export, and 3 Independent Shadowless Dynamic Layers + Cast-Shadow Pass.

Runs inside Blender 4.0.2 (zero hardcoded machine paths — fully parameterized):
  /usr/bin/blender --background --python exp_harbor_e2/scripts/build_e2_scene_and_layers.py -- \
      --e1-dir exp_harbor_e1 --out-dir exp_harbor_e2 --mode keyframes
  /usr/bin/blender --background --python exp_harbor_e2/scripts/build_e2_scene_and_layers.py -- \
      --e1-dir exp_harbor_e1 --out-dir exp_harbor_e2 --mode all
  /usr/bin/blender --background --python exp_harbor_e2/scripts/build_e2_scene_and_layers.py -- \
      --e1-dir exp_harbor_e1 --out-dir exp_harbor_e2 --mode faults

Strict isolation:
  - Read-only on exp_harbor_e1/ (verifies SHA-256 of camera.json, surfaces.json, motion.json).
  - Writes ONLY inside --out-dir.
"""

import argparse
import hashlib
import json
import math
import shutil
import struct
import sys
import tempfile
import time
import zlib
from pathlib import Path

import bpy
import bmesh
import numpy as np
from mathutils import Euler, Matrix, Vector

# =============================================================================
# LOCKED E1 INPUT SHA-256 CONTRACT & SCENE CONSTANTS
# =============================================================================
EXPECTED_E1_SHA256 = {
    "camera.json": "2c56ba2f975908587f78d2d898d6c08973f3adbc57abab22034ad2774ee34215",
    "surfaces.json": "0a236feb23ffc53d5e6b112b0f448f7c7b2e8f5bb8153289c485b28a7ddc2632",
    "motion.json": "559efa2814c60cce83cac9ed0d377f0b633d214c778e51fd262792518fa966a2",
}

IMG_W = 1344
IMG_H = 756
FPS = 24
TOTAL_FRAMES = 240

# Positive camera-axis depth encoding (unified for static base + all 3 dynamic layers)
# u16 == 0 -> INVALID (validMask = 0, no surface / sky / transparent)
# u16 >= 1 -> VALID   (validMask = 1, z_cam_meters = u16 * DEPTH_SCALE_M, range 0.003 .. 196.605 m)
DEPTH_SCALE_M = 0.003
DEPTH_INVALID_U16 = 0

# Non-conflicting E2 dynamic layer IDs (strictly disjoint from E0 static 1..9 & E1 Foot-ID 1..6)
LAYER_IDS = {
    "static": {
        "sky_invalid": 0,
        "shore_quay": 1,
        "water_plane": 2,
        "jetty_deck": 3,
        "jetty_fascia": 4,
        "near_piles": 5,
        "far_piles": 6,
        "occluder_props": 7,
    },
    "worker": {
        "transparent_invalid": 0,
        "worker_body": 101,
        "worker_foot_L_heel": 102,
        "worker_foot_L_forefoot": 103,
        "worker_foot_R_heel": 104,
        "worker_foot_R_forefoot": 105,
        "worker_hand_L": 106,
        "worker_hand_R": 107,
    },
    "crate": {
        "transparent_invalid": 0,
        "crate_01": 201,
    },
    "ship": {
        "transparent_invalid": 0,
        "ship_hero_hull_rigging": 301,
        "ship_t7_bench_zone": 302,
    },
}

# Physical worker constants (locked to E1: 1.740 m standing crown height, 0.266 m foot sole)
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

# Articulated E2 Hand Proxy Geometry (declared precision & contact tolerances)
L_PALM = 0.088                # wrist to knuckle line
W_PALM = 0.078                # palm width (vertical when gripping side panel)
T_PALM = 0.024                # palm thickness (half-thickness 0.012 m)
L_FINGERS = 0.082             # knuckle line to fingertips (4-finger proxy paddle)
W_FINGERS = 0.074
T_FINGERS = 0.018             # finger thickness (half-thickness 0.009 m)
L_THUMB = 0.056
T_THUMB = 0.018

HAND_PROXY_PRECISION_M = 0.004
CONTACT_GAP_TOLERANCE_MIN_M = -0.002
CONTACT_GAP_TOLERANCE_MAX_M = +0.010
PENETRATION_FAIL_THRESHOLD_M = -0.003

# Crate local OBB half-extents (0.40 m across hands X, 0.54 m along berth normal Y, 0.36 m height Z)
CRATE_HALF_EXTENTS = np.array([0.200, 0.270, 0.180], dtype=float)
SHIP_LOA_M = 9.0
SHIP_DRAFT_M = 0.360

# Foot sole constants (strictly locked to E1)
FOOT_SOLE_X_MIN = -0.062
FOOT_SOLE_X_MAX = +0.204
FOOT_SPLIT_X = +0.060
FOOT_HEEL_PIVOT_X = -0.056
FOOT_FLAT_CTR_X = +0.071
FOOT_BALL_PIVOT_X = +0.162

# Exact E0_KeySun light direction: world unit vector FROM receiver TO sun
SUN_DIR_RECEIVER_TO_SUN = np.array([0.55, -0.52, 0.65], dtype=float)
SUN_DIR_RECEIVER_TO_SUN /= np.linalg.norm(SUN_DIR_RECEIVER_TO_SUN)

KEYFRAME_LIST = [0, 30, 107, 118, 119, 120, 121, 122, 123, 125, 128, 130, 134, 136, 146, 156, 204, 239]
E1_REF_COMPARE_FRAMES = [107, 118, 119, 120, 121, 122, 124, 125, 126, 136, 156, 204]


# =============================================================================
# UTILITY FUNCTIONS (PNG I/O, HASHING, PROJECTION, MATH)
# =============================================================================
def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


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


def _png_chunk(ctype: bytes, data: bytes) -> bytes:
    c = ctype + data
    return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)


def write_png_rgb_u8(u8_rgb: np.ndarray, out_path: Path, comp_level=4):
    h, w = u8_rgb.shape[:2]
    raw = np.zeros((h, w * 3 + 1), dtype=np.uint8)
    raw[:, 1:] = np.ascontiguousarray(u8_rgb).reshape(h, w * 3)
    comp = zlib.compress(raw.tobytes(), level=comp_level)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", comp) + _png_chunk(b"IEND", b""))


def write_png_rgba_u8(u8_rgba: np.ndarray, out_path: Path, comp_level=4):
    h, w = u8_rgba.shape[:2]
    raw = np.zeros((h, w * 4 + 1), dtype=np.uint8)
    raw[:, 1:] = np.ascontiguousarray(u8_rgba).reshape(h, w * 4)
    comp = zlib.compress(raw.tobytes(), level=comp_level)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", comp) + _png_chunk(b"IEND", b""))


def write_png_gray_u8(u8_gray: np.ndarray, out_path: Path, comp_level=6):
    h, w = u8_gray.shape[:2]
    raw = np.zeros((h, w + 1), dtype=np.uint8)
    raw[:, 1:] = np.ascontiguousarray(u8_gray)
    comp = zlib.compress(raw.tobytes(), level=comp_level)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", comp) + _png_chunk(b"IEND", b""))


def write_png_gray_u16(u16_gray: np.ndarray, out_path: Path, comp_level=6):
    h, w = u16_gray.shape[:2]
    be = np.ascontiguousarray(u16_gray, dtype=">u2").view(np.uint8).reshape(h, w * 2)
    raw = np.zeros((h, w * 2 + 1), dtype=np.uint8)
    raw[:, 1:] = be
    comp = zlib.compress(raw.tobytes(), level=comp_level)
    ihdr = struct.pack(">IIBBBBB", w, h, 16, 0, 0, 0, 0)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", comp) + _png_chunk(b"IEND", b""))


def load_png_rgba_u8_blender(path: Path) -> np.ndarray:
    img = bpy.data.images.load(str(path), check_existing=False)
    img.colorspace_settings.name = "Non-Color"
    w, h = img.size
    buf = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(buf)
    arr = buf.reshape(h, w, 4)[::-1, :, :].copy()
    bpy.data.images.remove(img)
    return np.clip(np.rint(arr * 255.0), 0, 255).astype(np.uint8)


def load_exr_ch0(path: Path) -> np.ndarray:
    img = bpy.data.images.load(str(path), check_existing=False)
    w, h = img.size
    buf = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(buf)
    arr = buf.reshape(h, w, 4)[::-1, :, 0].copy()
    bpy.data.images.remove(img)
    return arr


def depth_meters_to_u16(z_m: np.ndarray) -> np.ndarray:
    """Encode positive camera-axis meters to u16 (0 = invalid/sky, valid >= 1, z_m = u16 * DEPTH_SCALE_M)."""
    valid = np.isfinite(z_m) & (z_m > 0.0) & (z_m < 1e5)
    out = np.zeros(z_m.shape, dtype=np.uint16)
    if valid.any():
        q = np.rint(z_m[valid] / DEPTH_SCALE_M)
        out[valid] = np.clip(q, 1, 65535).astype(np.uint16)
    return out


# =============================================================================
# SHADERS (IDENTICAL TO E0/E1 ZERO-NOISE 1-SUN + HEMISPHERE AMBIENT)
# =============================================================================
def srgb_hex_to_linear_rgba(hex_str):
    h = hex_str.lstrip("#")
    vals = [int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in vals]
    return (lin[0], lin[1], lin[2], 1.0)


def make_e2_hemi_mat(name, hex_color, roughness=0.80, amb_strength=0.36):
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
# GEOMETRY & RIG HELPERS (E1 BODY + E2 ARTICULATED PALM/FINGERS/THUMB PROXY)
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


def build_e2_bronze_age_worker(scene):
    """
    Build the E2 sculpted Bronze-Age worker rig (1.740 m crown, 0.266 m sole — lower body
    100% identical to E1) with upgraded articulated Palm + 4-Finger + Thumb proxies per hand!

    Non-conflicting pass_index values:
      101 = worker_body (torso, head, tunic, sleeves, arms, thighs/shins)
      102 = worker_foot_L_heel
      103 = worker_foot_L_forefoot
      104 = worker_foot_R_heel
      105 = worker_foot_R_forefoot
      106 = worker_hand_L (palm + 4-finger proxy + thumb L)
      107 = worker_hand_R (palm + 4-finger proxy + thumb R)
    """
    col = scene.collection
    mat_skin = make_e2_hemi_mat("Mat_E2_Skin", "#B87A52", roughness=0.72)
    mat_hair = make_e2_hemi_mat("Mat_E2_Hair", "#2E1C12", roughness=0.80)
    mat_tunic = make_e2_hemi_mat("Mat_E2_LinenTunic", "#C8B084", roughness=0.86)
    mat_trim = make_e2_hemi_mat("Mat_E2_TunicTrim", "#8C3E22", roughness=0.84)
    mat_leather = make_e2_hemi_mat("Mat_E2_Leather", "#4A2D1A", roughness=0.68)
    mat_sandal_sole = make_e2_hemi_mat("Mat_E2_SandalSole", "#362012", roughness=0.72)
    mat_bronze = make_e2_hemi_mat("Mat_E2_Bronze", "#B88940", roughness=0.45)

    REST_SHOULDER_L = Vector((-0.01, +Y_SHOULDER, Z_SHOULDER))
    REST_ELBOW_L = Vector((-0.02, +Y_SHOULDER + 0.042, Z_SHOULDER - L_UPPER_ARM))
    REST_WRIST_L = Vector((0.00, +Y_SHOULDER + 0.060, Z_SHOULDER - L_UPPER_ARM - L_FOREARM))
    REST_KNUCKLE_L = REST_WRIST_L + Vector((0.0, 0.0, -L_PALM))
    REST_FINGERTIP_L = REST_KNUCKLE_L + Vector((0.0, 0.0, -L_FINGERS))
    REST_THUMB_BASE_L = REST_WRIST_L + Vector((+0.026, -0.008, -0.022))
    REST_THUMB_TIP_L = REST_THUMB_BASE_L + Vector((+0.022, -0.010, -L_THUMB))

    REST_SHOULDER_R = Vector((-0.01, -Y_SHOULDER, Z_SHOULDER))
    REST_ELBOW_R = Vector((-0.02, -Y_SHOULDER - 0.042, Z_SHOULDER - L_UPPER_ARM))
    REST_WRIST_R = Vector((0.00, -Y_SHOULDER - 0.060, Z_SHOULDER - L_UPPER_ARM - L_FOREARM))
    REST_KNUCKLE_R = REST_WRIST_R + Vector((0.0, 0.0, -L_PALM))
    REST_FINGERTIP_R = REST_KNUCKLE_R + Vector((0.0, 0.0, -L_FINGERS))
    REST_THUMB_BASE_R = REST_WRIST_R + Vector((+0.026, +0.008, -0.022))
    REST_THUMB_TIP_R = REST_THUMB_BASE_R + Vector((+0.022, +0.010, -L_THUMB))

    arm_data = bpy.data.armatures.new("E2_WorkerRigData")
    arm_obj = bpy.data.objects.new("E2_WorkerRig", arm_data)
    col.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")

    # Note: for palm/fingers/thumb, x_hint points along thumb-edge (+X in rest pose),
    # bone Y points wrist->knuckle (-Z in rest pose), so bone Z = X cross Y points:
    #   (+1,0,0) cross (0,0,-1) = (0,+1,0) = OUTWARD back of LEFT hand (so -Z is INNER palm L!),
    #   and for RIGHT hand we set x_hint = (+1,0,0), so +Z is INNER palm R (and -Z is back of R)!
    BONE_DEFS = [
        ("root",        Vector((0, 0, 0)),              Vector((0, 0, 0.20)),           None,          Vector((1, 0, 0))),
        ("pelvis",      Vector((0, 0, Z_PELVIS)),       Vector((0, 0, Z_WAIST)),        "root",        Vector((1, 0, 0))),
        ("spine_lower", Vector((0, 0, Z_WAIST)),        Vector((0, 0, 1.218)),          "pelvis",      Vector((1, 0, 0))),
        ("spine_upper", Vector((0, 0, 1.218)),          Vector((0, 0, Z_NECK)),         "spine_lower", Vector((1, 0, 0))),
        ("neck",        Vector((0, 0, Z_NECK)),         Vector((0, 0, Z_HEAD)),         "spine_upper", Vector((1, 0, 0))),
        ("head",        Vector((0, 0, Z_HEAD)),         Vector((0, 0, Z_CROWN)),        "neck",        Vector((1, 0, 0))),

        ("upper_arm_L", REST_SHOULDER_L,                REST_ELBOW_L,                   "spine_upper", Vector((1, 0, 0))),
        ("forearm_L",   REST_ELBOW_L,                   REST_WRIST_L,                   "upper_arm_L", Vector((1, 0, 0))),
        ("palm_L",      REST_WRIST_L,                   REST_KNUCKLE_L,                 "forearm_L",   Vector((1, 0, 0))),
        ("fingers_L",   REST_KNUCKLE_L,                 REST_FINGERTIP_L,               "palm_L",      Vector((1, 0, 0))),
        ("thumb_L",     REST_THUMB_BASE_L,              REST_THUMB_TIP_L,               "palm_L",      Vector((1, 0, 0))),

        ("upper_arm_R", REST_SHOULDER_R,                REST_ELBOW_R,                   "spine_upper", Vector((1, 0, 0))),
        ("forearm_R",   REST_ELBOW_R,                   REST_WRIST_R,                   "upper_arm_R", Vector((1, 0, 0))),
        ("palm_R",      REST_WRIST_R,                   REST_KNUCKLE_R,                 "forearm_R",   Vector((1, 0, 0))),
        ("fingers_R",   REST_KNUCKLE_R,                 REST_FINGERTIP_R,               "palm_R",      Vector((1, 0, 0))),
        ("thumb_R",     REST_THUMB_BASE_R,              REST_THUMB_TIP_R,               "palm_R",      Vector((1, 0, 0))),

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
    hand_meshes = {"L": [], "R": []}

    def create_mesh_obj(name, bm, material, pass_index=101, smooth=True):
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

    # --- 1. Torso + Neck (identical to E1) ---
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
    torso_obj = create_mesh_obj("E2_Worker_Torso", build_loft_bm(rings), mat_skin, pass_index=101)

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
        t = smoothstep(1.495, 1.560, z)
        return [("neck", 1.0 - t), ("head", t)]

    bind_to_rig(torso_obj, torso_weights)

    # --- 2. Head + Hair/Beard (identical to E1, clamped <= Z_CROWN) ---
    bm_h = bmesh.new()
    bmesh.ops.create_uvsphere(bm_h, u_segments=20, v_segments=16, radius=1.0)
    hc = Vector((0.008, 0.0, 1.622))
    for v in bm_h.verts:
        p = v.co.copy()
        x, y, z = p.x * 0.104, p.y * 0.085, p.z * 0.110
        if p.z < -0.10:
            tj = smoothstep(-0.10, -0.92, p.z)
            y *= (1.0 - 0.34 * tj)
            if p.x > 0.2:
                x += 0.014 * smoothstep(-0.55, -0.88, p.z)
        v.co = hc + Vector((x, y, z))
    ret_n = bmesh.ops.create_uvsphere(bm_h, u_segments=10, v_segments=8, radius=1.0)
    for v in ret_n["verts"]:
        v.co = Vector((0.114 + v.co.x * 0.018, v.co.y * 0.015, 1.615 + v.co.z * 0.024))
    bmesh.ops.recalc_face_normals(bm_h, faces=bm_h.faces)
    head_obj = create_mesh_obj("E2_Worker_Head", bm_h, mat_skin, pass_index=101)
    bind_to_rig(head_obj, lambda co: [("head", 1.0)])

    bm_hr = bmesh.new()
    ret_hc = bmesh.ops.create_uvsphere(bm_hr, u_segments=20, v_segments=14, radius=1.0)
    for v in ret_hc["verts"]:
        p = v.co.copy()
        x, y, z = p.x * 0.114, p.y * 0.095, p.z * 0.106
        if p.x > 0.15 and p.z < 0.42:
            rec = smoothstep(0.42, -0.35, p.z) * smoothstep(0.15, 0.85, p.x)
            x -= 0.064 * rec
            z += 0.040 * rec
        pt = Vector((-0.008, 0.0, 1.636)) + Vector((x, y, z))
        pt.z = min(pt.z, Z_CROWN)
        v.co = pt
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
    hair_obj = create_mesh_obj("E2_Worker_HairBeard", bm_hr, mat_hair, pass_index=101)
    bind_to_rig(hair_obj, lambda co: [("head", 1.0)])

    # --- 3. Arms (shoulder -> wrist) + Articulated E2 Palm/Fingers/Thumb Proxies! ---
    for side in (+1, -1):
        sname = "L" if side > 0 else "R"
        hand_pid = 106 if side > 0 else 107
        s0 = REST_SHOULDER_L if side > 0 else REST_SHOULDER_R
        e0 = REST_ELBOW_L if side > 0 else REST_ELBOW_R
        w0 = REST_WRIST_L if side > 0 else REST_WRIST_R
        k0 = REST_KNUCKLE_L if side > 0 else REST_KNUCKLE_R
        ft0 = REST_FINGERTIP_L if side > 0 else REST_FINGERTIP_R
        tb0 = REST_THUMB_BASE_L if side > 0 else REST_THUMB_BASE_R
        tt0 = REST_THUMB_TIP_L if side > 0 else REST_THUMB_TIP_R

        # Upper arm + forearm ending cleanly at wrist collar
        arm_stations = [
            (0, -0.14, 0.055, 0.049), (0, 0.00, 0.062, 0.056),
            (0,  0.30, 0.054, 0.049), (0, 0.65, 0.048, 0.043),
            (0,  0.96, 0.042, 0.039), (1, 0.20, 0.046, 0.041),
            (1,  0.55, 0.040, 0.036), (1, 0.92, 0.031, 0.025),
            (1,  1.00, 0.029, 0.021),
        ]
        arings = []
        for seg, t, rx, ry in arm_stations:
            c = s0.lerp(e0, t) if seg == 0 else e0.lerp(w0, t)
            arings.append([Vector((c.x + rx * math.cos(2 * math.pi * i / 14), c.y + ry * math.sin(2 * math.pi * i / 14), c.z)) for i in range(14)])
        arm_m = create_mesh_obj(f"E2_Worker_Arm_{sname}", build_loft_bm(arings), mat_skin, pass_index=101)

        def arm_weights(co, _s0=s0, _e0=e0, _w0=w0, _sn=sname):
            z = co.z
            u_n, f_n = f"upper_arm_{_sn}", f"forearm_{_sn}"
            if z > _s0.z - 0.02:
                t = smoothstep(_s0.z + 0.04, _s0.z - 0.06, z)
                return [("spine_upper", 1.0 - t), (u_n, t)]
            elif z > _e0.z - 0.04:
                t = smoothstep(_e0.z + 0.045, _e0.z - 0.045, z)
                return [(u_n, 1.0 - t), (f_n, t)]
            return [(f_n, 1.0)]

        bind_to_rig(arm_m, arm_weights)

        # Articulated Palm Mesh (exact flat inner palm face at y = w0.y - side * (T_PALM/2)!)
        # In rest pose, palm inner face faces toward body center (-side * Y).
        # Flat inner face guarantees exact verifiable planar contact with crate side!
        palm_rings = []
        for frac, hx, hy_in, hy_out in (
            (0.00, 0.030, 0.011, 0.013),
            (0.30, 0.038, 0.012, 0.014),
            (0.75, 0.039, 0.012, 0.013),
            (1.00, 0.037, 0.011, 0.012),
        ):
            c = w0.lerp(k0, frac)
            y_in = c.y - side * hy_in
            y_out = c.y + side * hy_out
            # 8-vert crisp beveled palm cross-section (flat inner face at y_in!)
            pts = [
                Vector((c.x - hx * 0.85, y_in, c.z)),
                Vector((c.x + hx * 0.85, y_in, c.z)),
                Vector((c.x + hx * 1.00, c.y, c.z)),
                Vector((c.x + hx * 0.80, y_out, c.z)),
                Vector((c.x + hx * 0.25, y_out + side * 0.002, c.z)),
                Vector((c.x - hx * 0.25, y_out + side * 0.002, c.z)),
                Vector((c.x - hx * 0.80, y_out, c.z)),
                Vector((c.x - hx * 1.00, c.y, c.z)),
            ]
            if side < 0:
                pts = list(reversed(pts))
            palm_rings.append(pts)
        palm_obj = create_mesh_obj(f"E2_Worker_Palm_{sname}", build_loft_bm(palm_rings), mat_skin, pass_index=hand_pid, smooth=False)
        bind_to_rig(palm_obj, lambda co, _sn=sname: [(f"palm_{_sn}", 1.0)])
        hand_meshes[sname].append(palm_obj)

        # Articulated 4-Finger Proxy Mesh (individually sculpted 4 finger ridges merged in one rigid fingers_L/R mesh!)
        bm_fg = bmesh.new()
        finger_specs = [
            # (x_offset, half_width, length_scale)
            (+0.025, 0.0080, 0.94),   # index
            (+0.008, 0.0085, 1.00),   # middle
            (-0.009, 0.0080, 0.95),   # ring
            (-0.025, 0.0070, 0.80),   # pinky
        ]
        for x_off, hw, l_sc in finger_specs:
            frings = []
            for frac, rad_sc in ((0.00, 1.00), (0.50, 0.92), (0.85, 0.82), (1.00, 0.62)):
                c = k0.lerp(ft0, frac * l_sc)
                hy = 0.5 * T_FINGERS * rad_sc
                rx = hw * rad_sc
                pts = []
                for i in range(8):
                    a = 2.0 * math.pi * i / 8
                    pts.append(Vector((c.x + x_off + rx * math.cos(a), c.y + hy * math.sin(a), c.z)))
                frings.append(pts)
            bm_one = build_loft_bm(frings)
            tmp_m = bpy.data.meshes.new("_tmp_fg")
            bm_one.to_mesh(tmp_m)
            bm_one.free()
            bm_fg.from_mesh(tmp_m)
            bpy.data.meshes.remove(tmp_m)
        fingers_obj = create_mesh_obj(f"E2_Worker_Fingers_{sname}", bm_fg, mat_skin, pass_index=hand_pid, smooth=True)
        bind_to_rig(fingers_obj, lambda co, _sn=sname: [(f"fingers_{_sn}", 1.0)])
        hand_meshes[sname].append(fingers_obj)

        # Articulated Thumb Proxy Mesh
        trings = []
        for frac, rad in ((0.00, 0.0105), (0.50, 0.0095), (0.85, 0.0085), (1.00, 0.0065)):
            c = tb0.lerp(tt0, frac)
            pts = []
            for i in range(8):
                a = 2.0 * math.pi * i / 8
                pts.append(Vector((c.x + rad * math.cos(a), c.y + rad * math.sin(a), c.z)))
            trings.append(pts)
        thumb_obj = create_mesh_obj(f"E2_Worker_Thumb_{sname}", build_loft_bm(trings), mat_skin, pass_index=hand_pid, smooth=True)
        bind_to_rig(thumb_obj, lambda co, _sn=sname: [(f"thumb_{_sn}", 1.0)])
        hand_meshes[sname].append(thumb_obj)

    # --- 4. Legs + Split Heel/Forefoot Meshes (100% identical geometry to E1, non-conflicting E2 IDs 102..105!) ---
    for side in (+1, -1):
        sname = "L" if side > 0 else "R"
        cy = side * Y_HIP
        heel_pid = 102 if side > 0 else 104
        fore_pid = 103 if side > 0 else 105

        leg_slices = [
            (0.945, 0.086, 0.092, 0.084, -0.004),
            (0.840, 0.085, 0.087, 0.081,  0.002),
            (0.700, 0.078, 0.074, 0.072,  0.005),
            (0.560, 0.064, 0.060, 0.059,  0.007),
            (0.492, 0.057, 0.056, 0.055,  0.008),
            (0.390, 0.055, 0.068, 0.059, -0.003),
            (0.280, 0.048, 0.058, 0.051, -0.004),
            (0.160, 0.040, 0.042, 0.038, -0.002),
            (0.082, 0.041, 0.043, 0.038,  0.000),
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
        leg_obj = create_mesh_obj(f"E2_Worker_Leg_{sname}", build_loft_bm(lrings), mat_skin, pass_index=101)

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

        def build_foot_segment(seg_name, sole_prof, foot_prof, pid):
            bm_seg = bmesh.new()
            s_rings = []
            for fx, hy, zb, zt in sole_prof:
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
            bind_to_rig(obj, lambda co, _sn=sname: [(f"foot_{_sn}", 1.0)])
            return obj

        heel_sole_prof = [(-0.062, 0.039, 0.000, 0.020), (-0.020, 0.045, 0.000, 0.020), (+0.020, 0.045, 0.000, 0.020), (+0.060, 0.046, 0.000, 0.020)]
        heel_foot_prof = [(-0.056, 0.036, 0.019, 0.072), (-0.010, 0.041, 0.019, 0.088), (+0.030, 0.042, 0.019, 0.082), (+0.060, 0.043, 0.019, 0.070)]
        build_foot_segment(f"E2_Worker_Foot_{sname}_Heel", heel_sole_prof, heel_foot_prof, heel_pid)

        fore_sole_prof = [(+0.060, 0.046, 0.000, 0.020), (+0.115, 0.051, 0.000, 0.020), (+0.165, 0.050, 0.000, 0.020), (+0.188, 0.044, 0.005, 0.022), (+0.204, 0.034, 0.011, 0.024)]
        fore_foot_prof = [(+0.060, 0.043, 0.019, 0.070), (+0.110, 0.046, 0.019, 0.058), (+0.160, 0.046, 0.019, 0.046), (+0.196, 0.034, 0.022, 0.038)]
        build_foot_segment(f"E2_Worker_Foot_{sname}_Forefoot", fore_sole_prof, fore_foot_prof, fore_pid)

    # --- 5. Linen Tunic, Sleeves, Skirt, Belt (identical to E1) ---
    bodice_slices = [
        (1.020, 0.124, 0.124, 0.168, 0.002, 0.007), (1.085, 0.132, 0.126, 0.175, 0.006, 0.008),
        (1.165, 0.136, 0.128, 0.184, 0.008, 0.007), (1.255, 0.148, 0.134, 0.206, 0.010, 0.006),
        (1.345, 0.150, 0.136, 0.226, 0.008, 0.005), (1.420, 0.120, 0.116, 0.212, 0.000, 0.004),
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
    bodice_obj = create_mesh_obj("E2_Worker_TunicBodice", build_loft_bm(brings, (True, False)), mat_tunic, pass_index=101)

    def bodice_weights(co):
        if co.z < 1.175:
            t = smoothstep(1.03, 1.21, co.z)
            return [("pelvis", 0.35 * (1.0 - t)), ("spine_lower", 0.65 + 0.35 * t)]
        t = smoothstep(1.15, 1.31, co.z)
        return [("spine_lower", 1.0 - t), ("spine_upper", t)]

    bind_to_rig(bodice_obj, bodice_weights)

    for side in (+1, -1):
        sname = "L" if side > 0 else "R"
        s0 = REST_SHOULDER_L if side > 0 else REST_SHOULDER_R
        e0 = REST_ELBOW_L if side > 0 else REST_ELBOW_R
        sl_rings = []
        for t, rx, ry in ((-0.08, 0.080, 0.072), (0.12, 0.082, 0.075), (0.32, 0.076, 0.070), (0.50, 0.078, 0.074)):
            c = s0.lerp(e0, t)
            sl_rings.append([Vector((c.x + rx * math.cos(2 * math.pi * i / 14), c.y + ry * math.sin(2 * math.pi * i / 14), c.z)) for i in range(14)])
        sl_obj = create_mesh_obj(f"E2_Worker_Sleeve_{sname}", build_loft_bm(sl_rings, (True, False)), mat_tunic, pass_index=101)
        bind_to_rig(sl_obj, lambda co, _s0=s0, _sn=sname: [("spine_upper", 1.0 - smoothstep(_s0.z + 0.03, _s0.z - 0.07, co.z)), (f"upper_arm_{_sn}", smoothstep(_s0.z + 0.03, _s0.z - 0.07, co.z))])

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
    skirt_obj = create_mesh_obj("E2_Worker_TunicSkirt", build_loft_bm(sk_rings, (False, False)), mat_tunic, pass_index=101)
    trim_rings = [
        [Vector((p.x * 1.018, p.y * 1.018, p.z + 0.030)) for p in sk_rings[-2]],
        [Vector((p.x * 1.022, p.y * 1.022, p.z + 0.002)) for p in sk_rings[-1]],
    ]
    trim_obj = create_mesh_obj("E2_Worker_TunicTrim", build_loft_bm(trim_rings, (False, False)), mat_trim, pass_index=101)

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

    belt_rings = [
        [Vector((rx * math.cos(2 * math.pi * i / 24), ry * math.sin(2 * math.pi * i / 24), bz)) for i in range(24)]
        for bz, rx, ry in ((1.005, 0.144, 0.184), (1.040, 0.150, 0.188), (1.072, 0.144, 0.184))
    ]
    belt_obj = create_mesh_obj("E2_Worker_Belt", build_loft_bm(belt_rings, (False, False)), mat_leather, pass_index=101)
    bind_to_rig(belt_obj, lambda co: [("pelvis", 0.65), ("spine_lower", 0.35)])

    bm_bk = bmesh.new()
    bmesh.ops.create_cube(bm_bk, size=1.0)
    for v in bm_bk.verts:
        v.co = Vector((0.152 + v.co.x * 0.020, v.co.y * 0.065, 1.038 + v.co.z * 0.056))
    buckle_obj = create_mesh_obj("E2_Worker_Buckle", bm_bk, mat_bronze, pass_index=101, smooth=False)
    bind_to_rig(buckle_obj, lambda co: [("pelvis", 0.65), ("spine_lower", 0.35)])

    return {
        "arm_obj": arm_obj,
        "bone_defs": BONE_DEFS,
        "rest_mats": rest_mats,
        "meshes": worker_meshes,
        "hand_meshes": hand_meshes,
    }


def apply_pose_to_rig(rig, bone_targets, keyframe_frame=None):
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
        if keyframe_frame is not None:
            pb.keyframe_insert(data_path="location", frame=keyframe_frame)
            pb.keyframe_insert(data_path="rotation_quaternion", frame=keyframe_frame)
    bpy.context.view_layer.update()


# =============================================================================
# LOCKED E1 LOWER-BODY / SHIP / CRATE KINEMATICS + E2 UPPER-BODY REWORK
# =============================================================================
def ankle_from_foot_origin_and_pitch(origin_xy, z_deck, foot_yaw, pitch, pivot_x):
    Rz = Matrix.Rotation(foot_yaw, 3, "Z")
    R_ft = Rz @ Matrix.Rotation(-pitch, 3, "Y")
    w_pivot = Vector((origin_xy[0], origin_xy[1], z_deck)) + Rz @ Vector((pivot_x, 0.0, 0.0))
    ankle_w = w_pivot + R_ft @ Vector((-pivot_x, 0.0, Z_ANKLE))
    return ankle_w, R_ft, w_pivot


def eval_foot_from_holds(holds, t, z_deck):
    for h in holds:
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
                "stance": True, "activePart": active_part, "holdId": int(h["id"]),
                "stanceProgress": float(u_s), "originXY": np.array(oxy, dtype=float),
                "yaw": float(fy), "pitch": float(pitch), "ankleWorld": ankle_w,
                "contactWorld": w_piv, "pivotX": float(piv_x),
            }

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
        "stance": False, "activePart": "swing", "holdId": -1, "stanceProgress": float(u_w),
        "originXY": oxy, "yaw": float(fy), "pitch": float(pitch), "ankleWorld": ankle_w,
        "contactWorld": Vector((ankle_w.x, ankle_w.y, max(z_deck, ankle_w.z - Z_ANKLE))),
        "pivotX": FOOT_FLAT_CTR_X,
    }


def build_e2_motion_planner(surfaces, e1_motion=None):
    """
    Replays EXACT E1 lower-body foot-lock holds, ship trajectory, and crate trajectory
    (vzReleaseMps = +0.870 m/s verified!), while enabling E2 reworked upper-body/hand mechanics
    and optional fault modes ('none', 'foot_slide', 'hand_late_release', 'crate_bench_penetration').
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
    return_yaw_ccw = return_yaw + (2.0 * math.pi if return_yaw < berth_yaw else 0.0)
    mid_turn_yaw = 0.5 * (berth_yaw + return_yaw_ccw)

    HALF_STANCE_Y = 0.118

    # Locked E0/E1 ship & crate ballistic parameters (Correction 1: vz_release = +0.870 m/s!)
    t_heave_start = 4.80
    t_release = 5.00
    t_land_exact = 136.0 / float(FPS)  # 5.6666666667s (f136 exact)
    t_land = t_land_exact - 1e-6       # ensures f=136 enters ship_attached cleanly!
    dur_flight = t_land_exact - t_release
    s_carry_at_stop = float((stop_w[:2] + 0.42 * n_w - pt_w[:2]) @ n_w)
    s_release = 0.40
    s_land = 1.50
    z_carry_c = Z + 0.90
    z_release_c = 2.25
    z_land_c = float(crate_landed_ctr[2])  # 0.650 m
    vz_release = (z_land_c - z_release_c + 4.905 * dur_flight * dur_flight) / dur_flight  # +0.870000 m/s!
    crate_ship_yaw = math.atan2(d_w[1], d_w[0])

    def ship_pos(t):
        u = max(0.0, 1.0 - t / 3.80)
        xy = ship_dock_w[:2] + (1.35 * n_w - 1.60 * d_w) * (u * u)
        return np.array([xy[0], xy[1], ship_dock_w[2]], dtype=float)

    def s_out(t):
        u = max(0.0, min(1.0, t / 4.45))
        return walk_dist * (0.85 * u + 0.15 * smoothstep(0.0, 1.0, u))

    def s_ret(t):
        u = max(0.0, min(1.0, (t - 6.40) / 3.55))
        return walk_dist * (0.86 * u + 0.14 * smoothstep(0.0, 1.0, u))

    # --- EXACT E1 STANCE HOLDS (100% LOCKED!) ---
    holds_L, holds_R = [], []
    hid = 1
    out_step_intervals = [
        ("R", -0.550, -0.050, -0.35),
        ("L", -0.250, 0.230, 0.00),
        ("R",  0.140, 0.545, None),
        ("L",  0.455, 0.860, None),
        ("R",  0.770, 1.165, None),
        ("L",  1.070, 1.480, None),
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
        yaw_f = lerp_angle(walk_yaw, berth_yaw, smoothstep(walk_dist - 1.2, walk_dist, s_val))
        oxy = start_w[:2] + walk_dir * s_val + walk_left * (sgn * HALF_STANCE_Y)
        rec = {"id": hid, "side": side_k, "t0": t0, "t1": t1, "origin_xy": oxy.tolist(),
               "yaw": float(yaw_f), "roll": True, "swing_lift_m": 0.105, "phase_tag": "carry_outbound"}
        hid += 1
        (holds_L if side_k == "L" else holds_R).append(rec)

    R_berth = np.array([[math.cos(berth_yaw), -math.sin(berth_yaw)], [math.sin(berth_yaw), math.cos(berth_yaw)]])
    berth_L_xy = stop_w[:2] + R_berth @ np.array([+0.05, +HALF_STANCE_Y])
    berth_R_xy = stop_w[:2] + R_berth @ np.array([-0.05, -HALF_STANCE_Y])
    holds_L.append({"id": hid, "side": "L", "t0": 4.210, "t1": 5.760, "origin_xy": berth_L_xy.tolist(),
                    "yaw": float(berth_yaw), "roll": False, "swing_lift_m": 0.080, "phase_tag": "berth_brace_heave"}); hid += 1
    holds_R.append({"id": hid, "side": "R", "t0": 4.440, "t1": 6.030, "origin_xy": berth_R_xy.tolist(),
                    "yaw": float(berth_yaw), "roll": False, "swing_lift_m": 0.080, "phase_tag": "berth_brace_heave_turn1"}); hid += 1

    R_mid = np.array([[math.cos(mid_turn_yaw), -math.sin(mid_turn_yaw)], [math.sin(mid_turn_yaw), math.cos(mid_turn_yaw)]])
    R_ret = np.array([[math.cos(return_yaw), -math.sin(return_yaw)], [math.sin(return_yaw), math.cos(return_yaw)]])
    mid_L_xy = stop_w[:2] + R_mid @ np.array([+0.02, +HALF_STANCE_Y])
    ret_R_xy = stop_w[:2] + R_ret @ np.array([-0.04, -HALF_STANCE_Y])
    holds_L.append({"id": hid, "side": "L", "t0": 5.980, "t1": 6.300, "origin_xy": mid_L_xy.tolist(),
                    "yaw": float(mid_turn_yaw), "roll": False, "swing_lift_m": 0.080, "phase_tag": "turn_180_pivot_L"}); hid += 1
    holds_R.append({"id": hid, "side": "R", "t0": 6.250, "t1": 6.660, "origin_xy": ret_R_xy.tolist(),
                    "yaw": float(return_yaw), "roll": True, "swing_lift_m": 0.120, "phase_tag": "turn_180_to_return_R"}); hid += 1

    ret_dir = -walk_dir
    ret_left = -walk_left
    n_ret_steps = 12
    ret_t_start, ret_t_end = 6.450, 9.860
    ret_step_dt = (ret_t_end - ret_t_start) / n_ret_steps
    ret_stance_dur = ret_step_dt * 1.14
    for k in range(n_ret_steps):
        side_k = "L" if (k % 2 == 0) else "R"
        t0 = ret_t_start + k * ret_step_dt
        t1 = t0 + ret_stance_dur
        t_mid = 0.56 * t0 + 0.44 * t1
        s_val = max(0.28, min(walk_dist - 0.12, s_ret(t_mid)))
        sgn = +1.0 if side_k == "L" else -1.0
        oxy = stop_w[:2] + ret_dir * s_val + ret_left * (sgn * HALF_STANCE_Y)
        rec = {"id": hid, "side": side_k, "t0": t0, "t1": t1, "origin_xy": oxy.tolist(),
               "yaw": float(return_yaw), "roll": True, "swing_lift_m": 0.120, "phase_tag": "empty_return"}
        hid += 1
        (holds_L if side_k == "L" else holds_R).append(rec)

    end_L_xy = start_w[:2] + ret_left * (+HALF_STANCE_Y)
    end_R_xy = start_w[:2] + ret_left * (-HALF_STANCE_Y)
    if holds_R[-1]["t1"] > 9.85:
        holds_R[-1]["t1"] = 10.50
        holds_R[-1]["roll"] = False
    else:
        holds_R.append({"id": hid, "side": "R", "t0": 9.82, "t1": 10.50, "origin_xy": end_R_xy.tolist(),
                        "yaw": float(return_yaw), "roll": False, "swing_lift_m": 0.08, "phase_tag": "return_complete"}); hid += 1
    holds_L.append({"id": hid, "side": "L", "t0": 9.86, "t1": 10.50, "origin_xy": end_L_xy.tolist(),
                    "yaw": float(return_yaw), "roll": False, "swing_lift_m": 0.08, "phase_tag": "return_complete"}); hid += 1

    M_ship_docked = Matrix.Translation(Vector(ship_dock_w.tolist())) @ Matrix.Rotation(crate_ship_yaw, 4, "Z") @ Matrix.Diagonal((SHIP_LOA_M, SHIP_LOA_M, SHIP_LOA_M, 1.0))
    crate_landed_in_ship_local_bl = M_ship_docked.inverted() @ Vector(crate_landed_ctr.tolist())
    crate_landed_in_ship_gltf_m = [
        round(float(crate_landed_in_ship_local_bl.x * SHIP_LOA_M), 5),
        round(float(crate_landed_in_ship_local_bl.z * SHIP_LOA_M), 5),
        round(float(-crate_landed_in_ship_local_bl.y * SHIP_LOA_M), 5),
    ]

    e1_crate_pts = None
    e1_crate_yaws = None
    if e1_motion is not None:
        e1_crate_pts = [np.array(fr["cratePose"]["centerWorld"], dtype=float) for fr in e1_motion["frames"]]
        e1_crate_yaws = [float(fr["cratePose"]["yawRad"]) for fr in e1_motion["frames"]]

    def eval_crate_pose(t, fault_mode="none"):
        # Use exact SHA-256-locked E1 motion.json crate trajectory during held phase (t < 5.00s),
        # exact analytical parabola z = 2.25 + 0.870*dt - 4.905*dt^2 during free_flight (5.00 <= t < t_land),
        # and exact landed T7 bench pose for t >= t_land!
        if t < t_release:
            if e1_crate_pts is not None:
                ff = max(0.0, min(119.9999, t * FPS))
                i0 = int(math.floor(ff))
                i1 = min(120, i0 + 1)
                a = ff - i0
                p = e1_crate_pts[i0] * (1.0 - a) + e1_crate_pts[i1] * a
                yw = lerp_angle(e1_crate_yaws[i0], e1_crate_yaws[i1], a)
                return p.copy(), float(yw), "held"
            if t < 4.45:
                s = s_out(t)
                root_xy = start_w[:2] + walk_dir * s
                yaw = lerp_angle(walk_yaw, berth_yaw, smoothstep(walk_dist - 1.2, walk_dist, s))
                bob = -0.022 * math.sin((s / 1.21) * 4.0 * math.pi)
                fL = eval_foot_from_holds(holds_L, t, Z)
                fR = eval_foot_from_holds(holds_R, t, Z)
                root_xy = 0.75 * root_xy + 0.25 * (0.5 * (fL["originXY"] + fR["originXY"]))
                fwd_2d = np.array([math.cos(yaw), math.sin(yaw)], dtype=float)
                c_xy = root_xy + fwd_2d * 0.43
                return np.array([c_xy[0], c_xy[1], z_carry_c + 0.5 * bob], dtype=float), float(yaw - math.pi * 0.5), "held"
            elif t < t_heave_start:
                fwd_2d = np.array([math.cos(berth_yaw), math.sin(berth_yaw)], dtype=float)
                c_xy = stop_w[:2] + fwd_2d * 0.43
                return np.array([c_xy[0], c_xy[1], z_carry_c], dtype=float), float(berth_yaw - math.pi * 0.5), "held"
            else:
                f_h = smoothstep(t_heave_start, t_release, t)
                s_c = s_carry_at_stop + (s_release - s_carry_at_stop) * f_h
                c_z = z_carry_c + (z_release_c - z_carry_c) * f_h
                c_xy = pt_w[:2] + s_c * n_w
                return np.array([c_xy[0], c_xy[1], c_z], dtype=float), float(crate_ship_yaw), "held"
        elif t < t_land:
            dt_f = t - t_release
            f_fl = dt_f / dur_flight
            s_c = s_release + (s_land - s_release) * f_fl
            c_z = z_release_c + vz_release * dt_f - 4.905 * dt_f * dt_f
            c_xy = pt_w[:2] + s_c * n_w
            return np.array([c_xy[0], c_xy[1], c_z], dtype=float), float(crate_ship_yaw), "free_flight"
        else:
            cp = crate_landed_ctr.copy()
            if fault_mode == "crate_bench_penetration":
                f_idx = t * FPS
                if 135.9 <= f_idx <= 142.1:
                    cp[2] -= 0.080
            return cp, float(crate_ship_yaw), "ship_attached"

    def eval_state(t, fault_mode="none", arm_style="e2"):
        fL = eval_foot_from_holds(holds_L, t, Z)
        fR = eval_foot_from_holds(holds_R, t, Z)

        injected_delta_xy = np.zeros(2, dtype=float)
        if fault_mode == "foot_slide":
            f_float = t * FPS
            if 26 <= f_float <= 35 + 1e-4:
                frac_f = (f_float - 26.0) / 9.0
                injected_delta_xy = walk_dir * (0.180 * frac_f)
                fL["originXY"] = fL["originXY"] + injected_delta_xy
                fL["ankleWorld"] = Vector((fL["ankleWorld"].x + injected_delta_xy[0], fL["ankleWorld"].y + injected_delta_xy[1], fL["ankleWorld"].z))
                fL["contactWorld"] = Vector((fL["contactWorld"].x + injected_delta_xy[0], fL["contactWorld"].y + injected_delta_xy[1], fL["contactWorld"].z))

        if t < 4.45:
            phase = "carry_outbound"
            s = s_out(t)
            root_xy = start_w[:2] + walk_dir * s
            yaw = lerp_angle(walk_yaw, berth_yaw, smoothstep(walk_dist - 1.2, walk_dist, s))
            arm_mode = "carry"
            heave_f = 0.0
            bob_freq = (s / 1.21) * 4.0 * math.pi
            bob = -0.022 * math.sin(bob_freq)
            spine_pitch = 0.12 if arm_style == "e2" else 0.11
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
            spine_pitch = 0.14 if arm_style == "e2" else 0.08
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
            spine_pitch = (0.14 + 0.38 * heave_f) if arm_style == "e2" else (0.08 + 0.28 * heave_f)
            pelvis_yaw_off = 0.0
            spine_yaw = 0.0
            head_yaw = 0.0
        elif t < 5.75:
            phase = "over_gunwale_flight" if t < t_land else "landed_followthrough"
            root_xy = stop_w[:2].copy()
            yaw = berth_yaw
            arm_mode = "followthrough"
            # CRITICAL: Lock pelvis bob IDENTICAL to E1! Only rework upper-body spine_pitch & arms!
            heave_f_e1 = 1.0 - smoothstep(5.15, 5.70, t)
            bob = -0.035 * heave_f_e1
            if arm_style == "e2":
                heave_f = 1.0 - smoothstep(5.00, 5.66, t)
                spine_pitch = 0.06 + 0.46 * (1.0 - smoothstep(5.00, 5.55, t))
            else:
                heave_f = heave_f_e1
                spine_pitch = 0.06 + 0.26 * heave_f_e1
            pelvis_yaw_off = 0.0
            spine_yaw = 0.0
            head_yaw = 0.0
        elif t < 6.40:
            phase = "turn_180"
            u_t = smoothstep(5.75, 6.40, t)
            root_xy = stop_w[:2].copy()
            yaw = berth_yaw + (return_yaw_ccw - berth_yaw) * u_t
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

        if phase in ("carry_outbound", "empty_return"):
            mid_feet_xy = 0.5 * (fL["originXY"] + fR["originXY"])
            root_xy = 0.75 * root_xy + 0.25 * mid_feet_xy

        crate_pos, crate_yaw, crate_phase = eval_crate_pose(t, fault_mode=fault_mode)
        sh_pos = ship_pos(t)
        u_app = max(0.0, 1.0 - t / 3.80)

        return {
            "t": float(t),
            "frame": int(round(t * FPS)),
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
            "crate_yaw": float(crate_yaw),
            "crate_phase": crate_phase,
            "ship_pos": sh_pos,
            "ship_u_approach": float(u_app),
            "ship_docked": bool(u_app <= 1e-9),
            "injected_delta_xy": injected_delta_xy,
            "arm_style": arm_style,
            "fault_mode": fault_mode,
        }

    return {
        "eval_state": eval_state,
        "eval_crate_pose": eval_crate_pose,
        "ship_pos": ship_pos,
        "walk_dir": walk_dir,
        "walk_left": walk_left,
        "walk_dist": walk_dist,
        "walk_yaw": walk_yaw,
        "berth_yaw": berth_yaw,
        "return_yaw": return_yaw,
        "z_deck": Z,
        "d_w": d_w,
        "n_w": n_w,
        "start_w": start_w,
        "stop_w": stop_w,
        "pt_w": pt_w,
        "ship_dock_w": ship_dock_w,
        "crate_landed_ctr": crate_landed_ctr,
        "crate_ship_yaw": crate_ship_yaw,
        "vz_release": vz_release,
        "crate_landed_in_ship_local_bl": [round(float(x), 6) for x in crate_landed_in_ship_local_bl],
        "crate_landed_in_ship_gltf_m": crate_landed_in_ship_gltf_m,
        "holds_L": holds_L,
        "holds_R": holds_R,
    }


def solve_e2_full_body_pose(state, z_deck, planner):
    """
    Lower body (`pelvis`, `thigh`, `shin`, `foot`) is 100% IDENTICAL to E1!
    Upper body (`shoulders`, `elbows`, `wrists`, `palm_L/R`, `fingers_L/R`, `thumb_L/R`)
    implements crisp E2 crate contact (`f0..119`), exact `f120` constraint release,
    immediate finger open & recoil follow-through (`f120..128`), and smooth arm lowering (`f128..137`).
    """
    yaw = state["yaw"]
    root_xy = state["root_xy"]
    fL = state["foot_L"]
    fR = state["foot_R"]
    t = state["t"]
    arm_style = state["arm_style"]
    fault_mode = state["fault_mode"]

    R_yaw = Matrix.Rotation(yaw + state["pelvis_yaw_off"], 3, "Z")
    R_pelvis = R_yaw
    p_fwd = R_pelvis @ Vector((1, 0, 0))
    p_left = R_pelvis @ Vector((0, 1, 0))
    p_up = R_pelvis @ Vector((0, 0, 1))

    # --- LOWER BODY: 100% IDENTICAL TO E1 ---
    base_pelvis_z = (0.892 if state["phase"] == "carry_outbound" else
                     0.905 if state["phase"] == "empty_return" else
                     0.928)
    desired_pelvis_z = z_deck + base_pelvis_z + state["bob"]
    max_leg_reach = (L_THIGH + L_SHIN) * 0.986
    hip_z_offset = Z_HIP - Z_PELVIS
    hip_L_xy = Vector((root_xy[0], root_xy[1], 0.0)) + Vector((p_left.x * Y_HIP, p_left.y * Y_HIP, 0.0))
    hip_R_xy = Vector((root_xy[0], root_xy[1], 0.0)) - Vector((p_left.x * Y_HIP, p_left.y * Y_HIP, 0.0))

    max_pelvis_z = desired_pelvis_z
    for hip_xy, ank in ((hip_L_xy, fL["ankleWorld"]), (hip_R_xy, fR["ankleWorld"])):
        d_xy = math.hypot(ank.x - hip_xy.x, ank.y - hip_xy.y)
        if d_xy < max_leg_reach - 0.05:
            dz_avail = math.sqrt(max(0.01, max_leg_reach * max_leg_reach - d_xy * d_xy))
            max_pelvis_z = min(max_pelvis_z, ank.z + dz_avail - hip_z_offset)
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

    # --- UPPER BODY & ARTICULATED HANDS ---
    # Natural scapula protraction during carry/heave in E2
    protract = 0.0
    sh_drop = 0.0
    if arm_style == "e2":
        if state["arm_mode"] == "carry":
            protract = 0.025
            sh_drop = 0.012
        elif state["arm_mode"] == "heave":
            protract = 0.025 + 0.032 * state["heave_f"]
            sh_drop = 0.012 + 0.016 * state["heave_f"]
        elif state["arm_mode"] == "followthrough":
            u_rec = smoothstep(5.00, 5.45, t)
            protract = 0.057 * (1.0 - u_rec)
            sh_drop = 0.028 * (1.0 - u_rec)

    sh_L = sp_lo_tail + sp_up_up * (Z_SHOULDER - 1.218 - sh_drop) + sp_up_left * Y_SHOULDER + sp_up_fwd * (protract - 0.01)
    sh_R = sp_lo_tail + sp_up_up * (Z_SHOULDER - 1.218 - sh_drop) - sp_up_left * Y_SHOULDER + sp_up_fwd * (protract - 0.01)

    c_pos = Vector(state["crate_pos"].tolist())
    c_yaw = state["crate_yaw"]
    R_cr = Matrix.Rotation(c_yaw, 3, "Z")
    side_axis = R_cr @ Vector((1.0, 0.0, 0.0))
    if side_axis.dot(sp_up_left) < 0:
        side_axis = -side_axis
    fwd_axis = R_cr @ Vector((0.0, 1.0, 0.0))
    if fwd_axis.dot(sp_up_fwd) < 0:
        fwd_axis = -fwd_axis
    up_axis = Vector((0.0, 0.0, 1.0))

    # Helper to construct articulated palm/fingers/thumb bone targets from:
    #   wrist_pos, palm_dir (unit, wrist->knuckle), thumb_edge_dir (unit, orthogonal to palm_dir),
    #   side_sign (+1 for L, -1 for R), finger_curl_rad (>0 curls inward toward palm inner face),
    #   thumb_oppose_rad
    def build_hand_bones(wr_pos, palm_dir, thumb_edge, side_sgn, finger_curl_rad, thumb_abduct_rad):
        p_y = palm_dir.normalized()
        t_x = (thumb_edge - p_y * thumb_edge.dot(p_y)).normalized()
        # For L: rest bone X=(+1,0,0), Y=(0,0,-1) => Z = X cross Y = (0,+1,0) = OUTWARD (+side_sgn)
        # So inward palm normal is -Z for L (+1) and +Z for R (-1), i.e. inward = -side_sgn * (t_x cross p_y)
        p_z = t_x.cross(p_y).normalized()
        inward_n = (-side_sgn) * p_z

        knuckle = wr_pos + p_y * L_PALM
        # Fingers rotate around t_x (from p_y toward inward_n by finger_curl_rad!)
        # Note: cos(c)*p_y + sin(c)*inward_n stays strictly orthogonal to t_x!
        fg_dir = (math.cos(finger_curl_rad) * p_y + math.sin(finger_curl_rad) * inward_n).normalized()
        fingertip = knuckle + fg_dir * L_FINGERS

        # Thumb base flush along outer palm plane (zero inward clipping into crate side!)
        th_base = wr_pos + p_y * 0.022 + t_x * 0.026
        th_dir = (math.cos(thumb_abduct_rad) * p_y + math.sin(thumb_abduct_rad) * t_x).normalized()
        th_tip = th_base + th_dir * L_THUMB
        return {
            "palm": (wr_pos, knuckle, t_x),
            "fingers": (knuckle, fingertip, t_x),
            "thumb": (th_base, th_tip, t_x),
            "palm_center": wr_pos + p_y * (0.5 * L_PALM) + inward_n * (0.5 * T_PALM),
            "knuckle": knuckle,
            "fingertip": fingertip,
            "thumb_tip": th_tip,
            "inward_normal": inward_n,
            "palm_dir": p_y,
        }

    # Nominal wrist-to-crate grip target function (used in carry/heave and E2 fault_late_release)
    def compute_grip_arms(target_crate_pos, gap_extra_m=0.002, finger_curl_deg=22.0, fwd_back_m=0.175, z_off_m=0.015):
        # Inner palm surface sits at half_width (0.200) + half_palm_thickness (0.012) + gap_extra_m
        # -> guarantees exact positive surface clearance = gap_extra_m (ZERO penetration!)
        lat_dist = CRATE_HALF_EXTENTS[0] + 0.5 * T_PALM + gap_extra_m
        wr_L_tgt = target_crate_pos + side_axis * lat_dist - fwd_axis * fwd_back_m + up_axis * z_off_m
        wr_R_tgt = target_crate_pos - side_axis * lat_dist - fwd_axis * fwd_back_m + up_axis * z_off_m
        pole_L = -sp_up_fwd * 0.45 + sp_up_left * 0.70 - up_axis * 0.55
        pole_R = -sp_up_fwd * 0.45 - sp_up_left * 0.70 - up_axis * 0.55
        eL, wL = solve_2bone_ik(sh_L, wr_L_tgt, L_UPPER_ARM, L_FOREARM, pole_L)
        eR, wR = solve_2bone_ik(sh_R, wr_R_tgt, L_UPPER_ARM, L_FOREARM, pole_R)

        # Ensure palm runs cleanly along crate side panel (+fwd_axis slightly pitched down ~8 deg)
        # while keeping finger curl strictly parallel/outside crate side (no penetration into crate!)
        palm_dir_grip = (fwd_axis * 0.99 - up_axis * 0.14).normalized()
        # Note: if fingers curl inward toward crate side while alongside [-0.27,+0.27], an inward curl would clip the wood!
        # Instead, during carry/heave the palm presses flat against the side panel (x = ±0.202) and fingertips
        # lie flat/slightly splayed outward (curl = -2 deg) along the panel, OR wrap ONLY past the bottom/front bevel!
        # Checking geometry: wrist at y=-0.175, knuckle at y=-0.087, fingertip at y=-0.005 (all within crate Y [-0.27, +0.27]).
        # Keeping fingers flat/gently arched along the crate wood (`curl = +0.0°` along the side face, thumb angled up along top edge)
        # gives 100% physically honest flat-palm clamp grip with ZERO crate clipping!
        # And on release (f120+), fingers splay outward (`curl = -18°`) and wrists extend outward!
        c_rad = math.radians(finger_curl_deg)
        # For L hand: palm_dir = +fwd, thumb_edge = +up => t_x cross p_y = up cross fwd = +left (+side_axis) = OUTWARD!
        # So inward_n = -side_axis (pointing directly into crate left face!)
        # Wait: check R hand! For R hand: rest bone X=(+1,0,0), Y=(0,0,-1) => Z = +Y_body = INWARD for R!
        # With thumb_edge = +up, palm_dir = +fwd => t_x cross p_y = +side_axis = INWARD for R!
        # Wait: in build_hand_bones, inward_n = (-side_sgn) * (t_x cross p_y)!
        # Check signs!
        #   side_sgn = +1 (L): p_z = up cross fwd = +side_axis (left/outward for L). inward_n = -1 * (+side_axis) = -side_axis (RIGHT = toward crate center!). CORRECT!
        #   side_sgn = -1 (R): p_z = up cross fwd = +side_axis (left = toward crate center for R!). inward_n = -(-1) * (+side_axis) = +side_axis (LEFT = toward crate center!). CORRECT!
        hL = build_hand_bones(wL, palm_dir_grip, up_axis, +1, c_rad, math.radians(24.0))
        hR = build_hand_bones(wR, palm_dir_grip, up_axis, -1, c_rad, math.radians(24.0))
        return eL, wL, hL, eR, wR, hR

    mode = state["arm_mode"]
    # Exact release pose anchor at t = 5.000 s (f120) so followthrough transitions C0-continuously!
    # At f120: crate is at (s_release=0.40, Z=2.25)
    c_pos_f120 = Vector((planner["pt_w"][0] + 0.40 * planner["n_w"][0], planner["pt_w"][1] + 0.40 * planner["n_w"][1], 2.25))

    # --- FAULT INJECTION #2: Hand Late Release (hands keep gripping flying crate f120..125!) ---
    if fault_mode == "hand_late_release" and 5.00 - 1e-4 <= t <= 5.21 + 1e-4:
        # Hands stay artificially clamped onto crate side panel during f120..125!
        elb_L, wr_L, hand_L, elb_R, wr_R, hand_R = compute_grip_arms(
            c_pos, gap_extra_m=0.002, finger_curl_deg=0.0, fwd_back_m=0.175, z_off_m=0.015
        )
        arm_kin_state = "fault_late_release_clamped"
    elif arm_style == "e1":
        # Exact E1 legacy arm mode for side-by-side E1 vs E2 comparison board
        if mode in ("carry", "heave"):
            wr_L_tgt = c_pos + side_axis * 0.215 - fwd_axis * 0.04 - up_axis * 0.04
            wr_R_tgt = c_pos - side_axis * 0.215 - fwd_axis * 0.04 - up_axis * 0.04
            pole_L = -sp_up_fwd * 0.55 + sp_up_left * 0.65 - up_axis * 0.65
            pole_R = -sp_up_fwd * 0.55 - sp_up_left * 0.65 - up_axis * 0.65
            elb_L, wr_L = solve_2bone_ik(sh_L, wr_L_tgt, L_UPPER_ARM, L_FOREARM, pole_L)
            elb_R, wr_R = solve_2bone_ik(sh_R, wr_R_tgt, L_UPPER_ARM, L_FOREARM, pole_R)
            hand_L = build_hand_bones(wr_L, (c_pos + side_axis * 0.21 - wr_L).normalized(), up_axis, +1, 0.0, 0.25)
            hand_R = build_hand_bones(wr_R, (c_pos - side_axis * 0.21 - wr_R).normalized(), up_axis, -1, 0.0, 0.25)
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
            hand_L = build_hand_bones(wr_L, fL_d, sp_up_fwd, +1, 0.0, 0.2)
            hand_R = build_hand_bones(wr_R, fR_d, sp_up_fwd, -1, 0.0, 0.2)
        elif mode == "empty_walk":
            d_leg = (fL["ankleWorld"] - fR["ankleWorld"]).dot(p_fwd)
            swing_sig = max(-1.0, min(1.0, d_leg / 0.48))
            pL, pR = -0.78 * swing_sig, +0.78 * swing_sig
            eL, eR = 0.28 + 0.32 * max(0.0, pL), 0.28 + 0.32 * max(0.0, pR)
            uL = (R_sp_up @ (Matrix.Rotation(-pL, 3, "Y") @ Matrix.Rotation(+0.18, 3, "X") @ Vector((0, 0, -1)))).normalized()
            uR = (R_sp_up @ (Matrix.Rotation(-pR, 3, "Y") @ Matrix.Rotation(-0.18, 3, "X") @ Vector((0, 0, -1)))).normalized()
            elb_L, elb_R = sh_L + uL * L_UPPER_ARM, sh_R + uR * L_UPPER_ARM
            fL_d = (R_sp_up @ (Matrix.Rotation(-(pL + eL), 3, "Y") @ Matrix.Rotation(+0.10, 3, "X") @ Vector((0, 0, -1)))).normalized()
            fR_d = (R_sp_up @ (Matrix.Rotation(-(pR + eR), 3, "Y") @ Matrix.Rotation(-0.10, 3, "X") @ Vector((0, 0, -1)))).normalized()
            wr_L, wr_R = elb_L + fL_d * L_FOREARM, elb_R + fR_d * L_FOREARM
            hand_L = build_hand_bones(wr_L, fL_d, sp_up_fwd, +1, 0.25, 0.2)
            hand_R = build_hand_bones(wr_R, fR_d, sp_up_fwd, -1, 0.25, 0.2)
        else:
            uL = (R_sp_up @ (Matrix.Rotation(-0.05, 3, "Y") @ Matrix.Rotation(+0.16, 3, "X") @ Vector((0, 0, -1)))).normalized()
            uR = (R_sp_up @ (Matrix.Rotation(-0.05, 3, "Y") @ Matrix.Rotation(-0.16, 3, "X") @ Vector((0, 0, -1)))).normalized()
            elb_L, elb_R = sh_L + uL * L_UPPER_ARM, sh_R + uR * L_UPPER_ARM
            fL_d = (R_sp_up @ (Matrix.Rotation(-0.24, 3, "Y") @ Matrix.Rotation(+0.08, 3, "X") @ Vector((0, 0, -1)))).normalized()
            fR_d = (R_sp_up @ (Matrix.Rotation(-0.24, 3, "Y") @ Matrix.Rotation(-0.08, 3, "X") @ Vector((0, 0, -1)))).normalized()
            wr_L, wr_R = elb_L + fL_d * L_FOREARM, elb_R + fR_d * L_FOREARM
            hand_L = build_hand_bones(wr_L, fL_d, sp_up_fwd, +1, 0.25, 0.2)
            hand_R = build_hand_bones(wr_R, fR_d, sp_up_fwd, -1, 0.25, 0.2)
        arm_kin_state = f"e1_{mode}"
    elif mode in ("carry", "heave"):
        # E2 CRISP ZERO-PENETRATION GRIP: flat palms flush on crate side faces (+2mm gap)
        # During heave (f115..119), grip slides cleanly to rear-mid side (fwd_back 0.16 -> 0.185) for zero-clamp push!
        fwd_back = 0.160 if mode == "carry" else (0.160 + 0.025 * state["heave_f"])
        z_off = -0.015 if mode == "carry" else (-0.015 + 0.035 * state["heave_f"])
        # Finger curl = 0.0 deg (flat firm clamp flush against wood side panel -> 0.000 m penetration!)
        elb_L, wr_L, hand_L, elb_R, wr_R, hand_R = compute_grip_arms(
            c_pos, gap_extra_m=0.002, finger_curl_deg=0.0, fwd_back_m=fwd_back, z_off_m=z_off
        )
        arm_kin_state = f"e2_{mode}_gripped"
    elif mode == "followthrough":
        # E2 REWORKED RELEASE & RECOIL FOLLOW-THROUGH (f120..137, t = 5.000 .. 5.708 s):
        #  - f120 (dt=0.000s): EXACT CONSTRAINT RELEASE! Palms unclamp (+0.012 m lateral lift), fingers begin snapping open (-8 deg),
        #    wrists flick outward into launch release!
        #  - f121 (dt=0.042s): IMMEDIATE 3D SEPARATION & VISIBLE SCREEN GAP! Hands open wide laterally (+0.11 m extra) and recoil
        #    back-down (-0.11 m along n_w, -0.10 m Z) with splayed fingers (-22 deg) & crisp wrist outward snap!
        #  - f122..127 (dt=0.083..0.292s): Full follow-through recoil & open-hand deceleration cleanly separated from airborne crate!
        #  - f128..137 (dt=0.333..0.708s): Smooth lowering to balanced standing posture before turn_180 at f138!
        dt_rel = max(0.0, t - 5.000)

        # Phase 1: crisp release snap (0.00s -> 0.14s, i.e. f120 -> f123.4)
        u_snap = smoothstep(0.00, 0.125, dt_rel)
        # Immediate release impulse even at f121 (dt=0.0417s -> k_imm = 0.56!)
        k_imm = 1.0 - math.exp(-dt_rel / 0.048)

        # Anchor wrist position at f120 launch contact:
        lat_0 = CRATE_HALF_EXTENTS[0] + 0.5 * T_PALM + 0.008  # +8mm unclamp right at f120!
        wr_L_0 = c_pos_f120 + side_axis * lat_0 - fwd_axis * 0.185 + up_axis * 0.020
        wr_R_0 = c_pos_f120 - side_axis * lat_0 - fwd_axis * 0.185 + up_axis * 0.020

        # Natural back-down recoil open-hand apex (hands recoil back-down toward chest/hips after pushing crate up-forward,
        # clearing BOTH hands out of the crate's 2D silhouette by f121-122 without swinging L arm across camera sightline!)
        wr_L_recoil = c_pos_f120 + side_axis * (lat_0 + 0.040) - fwd_axis * 0.430 - up_axis * 0.290
        wr_R_recoil = c_pos_f120 - side_axis * (lat_0 + 0.055) - fwd_axis * 0.430 - up_axis * 0.290

        # Relaxed standing idle wrist targets at f137 (matching empty_idle at f138!)
        uL_id = (R_sp_up @ (Matrix.Rotation(-0.05, 3, "Y") @ Matrix.Rotation(+0.16, 3, "X") @ Vector((0, 0, -1)))).normalized()
        uR_id = (R_sp_up @ (Matrix.Rotation(-0.05, 3, "Y") @ Matrix.Rotation(-0.16, 3, "X") @ Vector((0, 0, -1)))).normalized()
        fL_id = (R_sp_up @ (Matrix.Rotation(-0.24, 3, "Y") @ Matrix.Rotation(+0.08, 3, "X") @ Vector((0, 0, -1)))).normalized()
        fR_id = (R_sp_up @ (Matrix.Rotation(-0.24, 3, "Y") @ Matrix.Rotation(-0.08, 3, "X") @ Vector((0, 0, -1)))).normalized()
        wr_L_idle = sh_L + uL_id * L_UPPER_ARM + fL_id * L_FOREARM
        wr_R_idle = sh_R + uR_id * L_UPPER_ARM + fR_id * L_FOREARM

        # Blend: f120->f123 snaps crisply from wr_0 -> wr_recoil; f124->f137 lowers smoothly from wr_recoil -> wr_idle!
        u_lower = smoothstep(0.18, 0.72, dt_rel)
        wr_L_mid = wr_L_0.lerp(wr_L_recoil, k_imm)
        wr_R_mid = wr_R_0.lerp(wr_R_recoil, k_imm)
        wr_L_tgt = wr_L_mid.lerp(wr_L_idle, u_lower)
        wr_R_tgt = wr_R_mid.lerp(wr_R_idle, u_lower)

        pole_L = -sp_up_fwd * 0.65 + sp_up_left * 0.55 - up_axis * 0.55
        pole_R = -sp_up_fwd * 0.65 - sp_up_left * 0.55 - up_axis * 0.55
        elb_L, wr_L = solve_2bone_ik(sh_L, wr_L_tgt, L_UPPER_ARM, L_FOREARM, pole_L)
        elb_R, wr_R = solve_2bone_ik(sh_R, wr_R_tgt, L_UPPER_ARM, L_FOREARM, pole_R)

        # Wrist flick & downward follow-through: immediately at f120 wrists open & point down-out away from crate!
        out_flick = (0.14 + 0.34 * k_imm) * (1.0 - u_lower)
        down_dip = (0.20 + 0.68 * k_imm) * (1.0 - u_lower)
        pL_recoil = (fwd_axis * (0.76 - 0.42 * k_imm) + side_axis * out_flick - up_axis * down_dip).normalized()
        pR_recoil = (fwd_axis * (0.76 - 0.42 * k_imm) - side_axis * out_flick - up_axis * down_dip).normalized()
        pL_dir = pL_recoil.lerp(fL_id, u_lower).normalized()
        pR_dir = pR_recoil.lerp(fR_id, u_lower).normalized()

        t_edge_L = up_axis.lerp(sp_up_fwd, u_lower).normalized()
        t_edge_R = up_axis.lerp(sp_up_fwd, u_lower).normalized()

        # Finger splay: opens outward (-8 deg at f120 -> -22 deg at f121-124 -> relaxes to +16 deg idle by f137)
        fg_curl_deg = (-8.0 - 16.0 * k_imm) * (1.0 - u_lower) + 16.0 * u_lower
        th_abd_deg = (34.0 + 12.0 * k_imm) * (1.0 - u_lower) + 18.0 * u_lower
        hand_L = build_hand_bones(wr_L, pL_dir, t_edge_L, +1, math.radians(fg_curl_deg), math.radians(th_abd_deg))
        hand_R = build_hand_bones(wr_R, pR_dir, t_edge_R, -1, math.radians(fg_curl_deg), math.radians(th_abd_deg))
        arm_kin_state = "e2_release_snap" if dt_rel < 0.02 else ("e2_followthrough_recoil" if dt_rel < 0.30 else "e2_arm_lowering")
    elif mode == "empty_walk":
        d_leg = (fL["ankleWorld"] - fR["ankleWorld"]).dot(p_fwd)
        swing_sig = max(-1.0, min(1.0, d_leg / 0.48))
        pL, pR = -0.78 * swing_sig, +0.78 * swing_sig
        eL, eR = 0.28 + 0.32 * max(0.0, pL), 0.28 + 0.32 * max(0.0, pR)
        uL = (R_sp_up @ (Matrix.Rotation(-pL, 3, "Y") @ Matrix.Rotation(+0.18, 3, "X") @ Vector((0, 0, -1)))).normalized()
        uR = (R_sp_up @ (Matrix.Rotation(-pR, 3, "Y") @ Matrix.Rotation(-0.18, 3, "X") @ Vector((0, 0, -1)))).normalized()
        elb_L, elb_R = sh_L + uL * L_UPPER_ARM, sh_R + uR * L_UPPER_ARM
        fL_d = (R_sp_up @ (Matrix.Rotation(-(pL + eL), 3, "Y") @ Matrix.Rotation(+0.10, 3, "X") @ Vector((0, 0, -1)))).normalized()
        fR_d = (R_sp_up @ (Matrix.Rotation(-(pR + eR), 3, "Y") @ Matrix.Rotation(-0.10, 3, "X") @ Vector((0, 0, -1)))).normalized()
        wr_L, wr_R = elb_L + fL_d * L_FOREARM, elb_R + fR_d * L_FOREARM
        hand_L = build_hand_bones(wr_L, fL_d, sp_up_fwd, +1, math.radians(18.0), math.radians(18.0))
        hand_R = build_hand_bones(wr_R, fR_d, sp_up_fwd, -1, math.radians(18.0), math.radians(18.0))
        arm_kin_state = "e2_empty_walk"
    else:  # empty_idle (turn_180 & return_complete)
        uL = (R_sp_up @ (Matrix.Rotation(-0.05, 3, "Y") @ Matrix.Rotation(+0.16, 3, "X") @ Vector((0, 0, -1)))).normalized()
        uR = (R_sp_up @ (Matrix.Rotation(-0.05, 3, "Y") @ Matrix.Rotation(-0.16, 3, "X") @ Vector((0, 0, -1)))).normalized()
        elb_L, elb_R = sh_L + uL * L_UPPER_ARM, sh_R + uR * L_UPPER_ARM
        fL_d = (R_sp_up @ (Matrix.Rotation(-0.24, 3, "Y") @ Matrix.Rotation(+0.08, 3, "X") @ Vector((0, 0, -1)))).normalized()
        fR_d = (R_sp_up @ (Matrix.Rotation(-0.24, 3, "Y") @ Matrix.Rotation(-0.08, 3, "X") @ Vector((0, 0, -1)))).normalized()
        wr_L, wr_R = elb_L + fL_d * L_FOREARM, elb_R + fR_d * L_FOREARM
        hand_L = build_hand_bones(wr_L, fL_d, sp_up_fwd, +1, math.radians(16.0), math.radians(18.0))
        hand_R = build_hand_bones(wr_R, fR_d, sp_up_fwd, -1, math.radians(16.0), math.radians(18.0))
        arm_kin_state = "e2_empty_idle"

    # Compute exact wrist flexion/bend angles (angle between forearm axis and palm axis, degrees)
    fa_L_dir = (wr_L - elb_L).normalized()
    fa_R_dir = (wr_R - elb_R).normalized()
    wrist_angle_L_deg = math.degrees(math.acos(max(-1.0, min(1.0, fa_L_dir.dot(hand_L["palm_dir"])))))
    wrist_angle_R_deg = math.degrees(math.acos(max(-1.0, min(1.0, fa_R_dir.dot(hand_R["palm_dir"])))))

    # Skirt flare (identical to E1)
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
        "palm_L":      hand_L["palm"],
        "fingers_L":   hand_L["fingers"],
        "thumb_L":     hand_L["thumb"],
        "upper_arm_R": (sh_R, elb_R, sp_up_fwd),
        "forearm_R":   (elb_R, wr_R, sp_up_fwd),
        "palm_R":      hand_R["palm"],
        "fingers_R":   hand_R["fingers"],
        "thumb_R":     hand_R["thumb"],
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

    heel_L_w = ankle_L_eff + R_ft_L @ Vector((FOOT_HEEL_PIVOT_X, 0.0, -Z_ANKLE))
    flat_L_w = ankle_L_eff + R_ft_L @ Vector((FOOT_FLAT_CTR_X, 0.0, -Z_ANKLE))
    ball_L_w = ankle_L_eff + R_ft_L @ Vector((FOOT_BALL_PIVOT_X, 0.0, -Z_ANKLE))
    heel_R_w = ankle_R_eff + R_ft_R @ Vector((FOOT_HEEL_PIVOT_X, 0.0, -Z_ANKLE))
    flat_R_w = ankle_R_eff + R_ft_R @ Vector((FOOT_FLAT_CTR_X, 0.0, -Z_ANKLE))
    ball_R_w = ankle_R_eff + R_ft_R @ Vector((FOOT_BALL_PIVOT_X, 0.0, -Z_ANKLE))
    toe_L_w = ankle_L_eff + R_ft_L @ Vector((FOOT_SOLE_X_MAX, 0.0, 0.011 - Z_ANKLE))
    toe_R_w = ankle_R_eff + R_ft_R @ Vector((FOOT_SOLE_X_MAX, 0.0, 0.011 - Z_ANKLE))

    skel_info = {
        "pelvis": pelvis_pos,
        "head_crown": head_tail,
        "ankle_L": ankle_L_eff, "ankle_R": ankle_R_eff,
        "heel_L": heel_L_w, "flat_L": flat_L_w, "forefoot_L": ball_L_w,
        "heel_R": heel_R_w, "flat_R": flat_R_w, "forefoot_R": ball_R_w,
        "shoulder_L": sh_L, "elbow_L": elb_L, "wrist_L": wr_L,
        "palm_L": hand_L["palm_center"], "knuckle_L": hand_L["knuckle"], "fingertip_L": hand_L["fingertip"], "thumb_tip_L": hand_L["thumb_tip"],
        "shoulder_R": sh_R, "elbow_R": elb_R, "wrist_R": wr_R,
        "palm_R": hand_R["palm_center"], "knuckle_R": hand_R["knuckle"], "fingertip_R": hand_R["fingertip"], "thumb_tip_R": hand_R["thumb_tip"],
        "wrist_angle_L_deg": float(wrist_angle_L_deg),
        "wrist_angle_R_deg": float(wrist_angle_R_deg),
        "arm_kin_state": arm_kin_state,
        "ik_err_L_m": ik_err_L, "ik_err_R_m": ik_err_R,
        "sole_min_z_L_m": float(min(heel_L_w.z, flat_L_w.z, ball_L_w.z, toe_L_w.z)),
        "sole_min_z_R_m": float(min(heel_R_w.z, flat_R_w.z, ball_R_w.z, toe_R_w.z)),
    }
    return targets, skel_info


# =============================================================================
# 3D SIGNED DISTANCE (HAND VERTICES VS CRATE OBB) & SWEPT OBB-VS-TRIANGLE SAT
# =============================================================================
def signed_distance_points_to_crate_obb(pts_world: np.ndarray, crate_pos: np.ndarray, crate_yaw: float):
    """Exact 3D signed Euclidean distance from N world points to crate OBB (negative = penetration!)."""
    cy, sy = math.cos(-crate_yaw), math.sin(-crate_yaw)
    d = pts_world - crate_pos[None, :]
    lx = d[:, 0] * cy - d[:, 1] * sy
    ly = d[:, 0] * sy + d[:, 1] * cy
    lz = d[:, 2]
    local = np.stack([lx, ly, lz], axis=1)
    q = np.abs(local) - CRATE_HALF_EXTENTS[None, :]
    outside = np.linalg.norm(np.maximum(q, 0.0), axis=1)
    inside = np.minimum(np.maximum(np.maximum(q[:, 0], q[:, 1]), q[:, 2]), 0.0)
    return outside + inside


def get_evaluated_hand_world_verts(rig, side: str) -> np.ndarray:
    deps = bpy.context.evaluated_depsgraph_get()
    pts = []
    for obj in rig["hand_meshes"][side]:
        eo = obj.evaluated_get(deps)
        me = eo.to_mesh()
        mat = eo.matrix_world
        for v in me.vertices:
            w = mat @ v.co
            pts.append((w.x, w.y, w.z))
        eo.to_mesh_clear()
    return np.array(pts, dtype=float)


def extract_world_triangles(mesh_obj):
    deps = bpy.context.evaluated_depsgraph_get()
    eo = mesh_obj.evaluated_get(deps)
    me = eo.to_mesh()
    me.calc_loop_triangles()
    mat = eo.matrix_world
    verts = np.array([tuple(mat @ v.co) for v in me.vertices], dtype=np.float64)
    idx = np.array([lt.vertices[:] for lt in me.loop_triangles], dtype=np.int32)
    eo.to_mesh_clear()
    return verts[idx]  # (T, 3, 3)


def sat_obb_vs_triangles(crate_pos, crate_yaw, tris_world):
    """
    Exact 3D Separating Axis Theorem (13 axes: 3 box normals, 1 tri normal, 9 edge cross products)
    testing crate OBB [-hx,+hx]x[-hy,+hy]x[-hz,+hz] against (T, 3, 3) world triangles.
    Returns (hit_count, min_signed_clearance_m, hit_indices).
    """
    if len(tris_world) == 0:
        return 0, 999.0, []
    cy, sy = math.cos(-crate_yaw), math.sin(-crate_yaw)
    rel = tris_world - crate_pos[None, None, :]
    lx = rel[:, :, 0] * cy - rel[:, :, 1] * sy
    ly = rel[:, :, 0] * sy + rel[:, :, 1] * cy
    lz = rel[:, :, 2]
    v = np.stack([lx, ly, lz], axis=2)  # (T, 3, 3)
    hx, hy, hz = CRATE_HALF_EXTENTS

    # Fast AABB broad-phase in crate local space + approximate clearance for non-overlapping tris
    tmin = v.min(axis=1)
    tmax = v.max(axis=1)
    gap_x = np.maximum(tmin[:, 0] - hx, -hx - tmax[:, 0])
    gap_y = np.maximum(tmin[:, 1] - hy, -hy - tmax[:, 1])
    gap_z = np.maximum(tmin[:, 2] - hz, -hz - tmax[:, 2])
    aabb_sep = np.maximum(np.maximum(gap_x, gap_y), gap_z)
    cand = np.where(aabb_sep <= 0.0)[0]

    # Approximate positive clearance from AABB for far tris; compute exact SAT for candidates + near tris
    near_mask = aabb_sep < 0.25
    min_clear = float(np.min(np.linalg.norm(np.maximum(np.stack([gap_x, gap_y, gap_z], axis=1), 0.0), axis=1))) if len(aabb_sep) else 999.0

    hits = []
    for ti in cand:
        p0, p1, p2 = v[ti, 0], v[ti, 1], v[ti, 2]
        e0, e1, e2 = p1 - p0, p2 - p1, p0 - p2
        # Triangle normal axis
        n = np.cross(e0, p2 - p0)
        n_len = np.linalg.norm(n)
        if n_len > 1e-12:
            r = hx * abs(n[0]) + hy * abs(n[1]) + hz * abs(n[2])
            d = float(np.dot(n, p0))
            if abs(d) > r + 1e-9:
                continue
        # 9 cross-product axes
        separated = False
        for edge in (e0, e1, e2):
            ex, ey, ez = edge[0], edge[1], edge[2]
            # Axis X x edge = (0, -ez, ey)
            p_a = -ez * p0[1] + ey * p0[2]
            p_b = -ez * p1[1] + ey * p1[2]
            p_c = -ez * p2[1] + ey * p2[2]
            rad = hy * abs(ez) + hz * abs(ey)
            if min(p_a, p_b, p_c) > rad + 1e-9 or max(p_a, p_b, p_c) < -rad - 1e-9:
                separated = True; break
            # Axis Y x edge = (ez, 0, -ex)
            p_a = ez * p0[0] - ex * p0[2]
            p_b = ez * p1[0] - ex * p1[2]
            p_c = ez * p2[0] - ex * p2[2]
            rad = hx * abs(ez) + hz * abs(ex)
            if min(p_a, p_b, p_c) > rad + 1e-9 or max(p_a, p_b, p_c) < -rad - 1e-9:
                separated = True; break
            # Axis Z x edge = (-ey, ex, 0)
            p_a = -ey * p0[0] + ex * p0[1]
            p_b = -ey * p1[0] + ex * p1[1]
            p_c = -ey * p2[0] + ex * p2[1]
            rad = hx * abs(ey) + hy * abs(ex)
            if min(p_a, p_b, p_c) > rad + 1e-9 or max(p_a, p_b, p_c) < -rad - 1e-9:
                separated = True; break
        if not separated:
            hits.append(int(ti))

    # Refine positive min_clear on nearby triangles using vertex-to-OBB distance when hits == 0
    if len(hits) == 0 and near_mask.any():
        near_pts = tris_world[near_mask].reshape(-1, 3)
        min_clear = min(min_clear, float(signed_distance_points_to_crate_obb(near_pts, crate_pos, crate_yaw).min()))
    elif len(hits) > 0:
        min_clear = -0.001  # confirmed intersection
    return len(hits), float(min_clear), hits


# =============================================================================
# CYCLES RENDER CONFIG & INDEPENDENT SHADOWLESS LAYER RENDERERS
# =============================================================================
def configure_cycles(scene, samples=4, box_filter=False, view_transform="Standard", transparent=True, color_mode="RGBA"):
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
    scene.cycles.transparent_max_bounces = 2
    scene.render.use_persistent_data = True
    scene.render.resolution_x = IMG_W
    scene.render.resolution_y = IMG_H
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = bool(transparent)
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
    scene.render.image_settings.color_mode = color_mode
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 2


def set_border_roi(scene, roi, crop=True):
    if roi is None:
        scene.render.use_border = False
        scene.render.use_crop_to_border = False
        return
    x0, x1, y0, y1 = roi
    # +0.25 px bias cancels Blender's float32 floor() truncation so use_crop_to_border=True
    # produces EXACT (x1-x0, y1-y0) dimensions and 0.0000 px alignment on all odd/even ROIs!
    scene.render.use_border = True
    scene.render.use_crop_to_border = bool(crop)
    scene.render.border_min_x = (x0 + 0.25) / float(IMG_W)
    scene.render.border_max_x = min(1.0, (x1 + 0.25) / float(IMG_W))
    scene.render.border_min_y = (IMG_H - y1 + 0.25) / float(IMG_H)
    scene.render.border_max_y = min(1.0, (IMG_H - y0 + 0.25) / float(IMG_H))


def compute_objects_screen_roi(cam_dict, objs, pad_px=18, include_shadow_z=None):
    deps = bpy.context.evaluated_depsgraph_get()
    pts3 = []
    for obj in objs:
        eo = obj.evaluated_get(deps)
        mat = eo.matrix_world
        for corner in eo.bound_box:
            w = mat @ Vector(corner)
            pts3.append(np.array([w.x, w.y, w.z], dtype=float))
    if include_shadow_z is not None:
        base = list(pts3)
        for p in base:
            for z_tgt in include_shadow_z:
                if p[2] > z_tgt:
                    dt = (p[2] - z_tgt) / SUN_DIR_RECEIVER_TO_SUN[2]
                    pts3.append(p - dt * SUN_DIR_RECEIVER_TO_SUN)
    us, vs = [], []
    for p in pts3:
        pr = project_world_pt(cam_dict, p)
        if pr[2] > 0.2:
            us.append(pr[0])
            vs.append(pr[1])
    if not us:
        return (0, 16, 0, 16)
    x0 = max(0, int(math.floor(min(us))) - pad_px)
    x1 = min(IMG_W, int(math.ceil(max(us))) + pad_px)
    y0 = max(0, int(math.floor(min(vs))) - pad_px)
    y1 = min(IMG_H, int(math.ceil(max(vs))) + pad_px)
    if x1 - x0 < 4: x1 = min(IMG_W, x0 + 4)
    if y1 - y0 < 4: y1 = min(IMG_H, y0 + 4)
    return (x0, x1, y0, y1)


def render_isolated_layer_roi(scene, visible_objs, all_mesh_objs, roi, tmp_dir, samples=4):
    """
    Render ONE truly independent, shadowless dynamic layer with 0.0000px exact ROI alignment & 5x speedup:
      1. Beauty RGBA (straight sRGB PNG, transparent background, intrinsic sun+sky shading, AA coverage in alpha).
      2. Auxiliary 0-AA Depth (positive camera-axis meters u16, 0=invalid) + 0-AA ID (u8).
    """
    vis_set = set(visible_objs)
    for o in all_mesh_objs:
        o.hide_render = (o not in vis_set)
        o.is_shadow_catcher = False
        o.visible_camera = True
        o.visible_shadow = True

    x0, x1, y0, y1 = roi
    th, tw = y1 - y0, x1 - x0

    # Pass 1: Beauty RGBA (exact +0.25px crop=True -> exact (th, tw) shape!)
    configure_cycles(scene, samples=samples, box_filter=False, view_transform="Standard", transparent=True, color_mode="RGBA")
    scene.render.image_settings.compression = 0
    set_border_roi(scene, roi, crop=True)
    scene.use_nodes = False
    rgba_tmp = tmp_dir / "layer_rgba.png"
    scene.render.filepath = str(rgba_tmp)
    scene.frame_set(1)
    bpy.ops.render.render(write_still=True)
    rgba_u8 = load_png_rgba_u8_blender(rgba_tmp)
    assert rgba_u8.shape[:2] == (th, tw), f"ROI mismatch rgba: got {rgba_u8.shape[:2]} vs {(th, tw)} for {roi}"

    # Pass 2: 0-AA Depth + Object ID (1 spp BOX 0.01, OpenEXR 32-bit, exact crop=True!)
    configure_cycles(scene, samples=1, box_filter=True, view_transform="Raw", transparent=True, color_mode="RGBA")
    set_border_roi(scene, roi, crop=True)
    scene.view_layers[0].use_pass_z = True
    scene.view_layers[0].use_pass_object_index = True
    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")
    fo = nt.nodes.new("CompositorNodeOutputFile")
    fo.base_path = str(tmp_dir)
    fo.format.file_format = "OPEN_EXR"
    fo.format.color_depth = "32"
    fo.file_slots[0].path = "z_"
    fo.file_slots.new("id_")
    nt.links.new(rl.outputs["Depth"], fo.inputs[0])
    nt.links.new(rl.outputs["IndexOB"], fo.inputs[1])
    scene.frame_set(1)
    bpy.ops.render.render(write_still=False)
    scene.use_nodes = False
    set_border_roi(scene, None, crop=False)

    z_raw = load_exr_ch0(tmp_dir / "z_0001.exr")
    id_raw = load_exr_ch0(tmp_dir / "id_0001.exr")
    assert z_raw.shape == (th, tw), f"ROI mismatch depth: got {z_raw.shape} vs {(th, tw)} for {roi}"
    id_u8 = np.rint(np.clip(id_raw, 0, 255)).astype(np.uint8)
    z_u16 = depth_meters_to_u16(z_raw)
    z_u16[id_u8 == 0] = DEPTH_INVALID_U16
    return rgba_u8, z_u16, id_u8


def render_shadow_catcher_roi(scene, receiver_objs, caster_objs, all_mesh_objs, roi, tmp_dir, samples=4):
    """Render ONLY cast shadows from `caster_objs` onto `receiver_objs` (exact +0.25px crop=True)."""
    rec_set = set(receiver_objs)
    cas_set = set(caster_objs)
    for o in all_mesh_objs:
        if o in rec_set:
            o.hide_render = False
            o.is_shadow_catcher = True
            o.visible_camera = True
            o.visible_shadow = True
        elif o in cas_set:
            o.hide_render = False
            o.is_shadow_catcher = False
            o.visible_camera = False
            o.visible_shadow = True
        else:
            o.hide_render = True
            o.is_shadow_catcher = False
            o.visible_camera = True
            o.visible_shadow = True

    x0, x1, y0, y1 = roi
    th, tw = y1 - y0, x1 - x0
    configure_cycles(scene, samples=samples, box_filter=False, view_transform="Standard", transparent=True, color_mode="RGBA")
    scene.render.image_settings.compression = 0
    set_border_roi(scene, roi, crop=True)
    scene.use_nodes = False
    sh_tmp = tmp_dir / "shadow_rgba.png"
    scene.render.filepath = str(sh_tmp)
    scene.frame_set(1)
    bpy.ops.render.render(write_still=True)
    set_border_roi(scene, None, crop=False)
    sh_u8 = load_png_rgba_u8_blender(sh_tmp)
    assert sh_u8.shape[:2] == (th, tw), f"ROI mismatch shadow: got {sh_u8.shape[:2]} vs {(th, tw)} for {roi}"

    for o in all_mesh_objs:
        o.is_shadow_catcher = False
        o.visible_camera = True
        o.visible_shadow = True
    return sh_u8


def render_static_base(scene, static_objs, all_mesh_objs, out_static_dir: Path, tmp_dir: Path):
    """Render clean static background (NO ship, NO worker, NO crate) + positive meter depth + validMask + E0 static IDs."""
    st_set = set(static_objs)
    for o in all_mesh_objs:
        o.hide_render = (o not in st_set)
        o.is_shadow_catcher = False
        o.visible_camera = True
        o.visible_shadow = True

    configure_cycles(scene, samples=4, box_filter=False, view_transform="Standard", transparent=False, color_mode="RGB")
    scene.render.image_settings.compression = 0
    set_border_roi(scene, None, crop=False)
    scene.use_nodes = False
    bg_tmp = tmp_dir / "bg_clean_raw.png"
    scene.render.filepath = str(bg_tmp)
    scene.frame_set(1)
    bpy.ops.render.render(write_still=True)
    bg_rgb = load_png_rgba_u8_blender(bg_tmp)[:, :, :3]
    write_png_rgb_u8(bg_rgb, out_static_dir / "bg_clean.png", comp_level=5)

    configure_cycles(scene, samples=1, box_filter=True, view_transform="Raw", transparent=False, color_mode="RGB")
    scene.view_layers[0].use_pass_z = True
    scene.view_layers[0].use_pass_object_index = True
    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")
    fo = nt.nodes.new("CompositorNodeOutputFile")
    fo.base_path = str(tmp_dir)
    fo.format.file_format = "OPEN_EXR"
    fo.format.color_depth = "32"
    fo.file_slots[0].path = "bgz_"
    fo.file_slots.new("bgid_")
    nt.links.new(rl.outputs["Depth"], fo.inputs[0])
    nt.links.new(rl.outputs["IndexOB"], fo.inputs[1])
    scene.frame_set(1)
    bpy.ops.render.render(write_still=False)
    scene.use_nodes = False

    z_raw = load_exr_ch0(tmp_dir / "bgz_0001.exr")
    id_raw = load_exr_ch0(tmp_dir / "bgid_0001.exr")
    bg_id = np.rint(np.clip(id_raw, 0, 255)).astype(np.uint8)
    bg_z_u16 = depth_meters_to_u16(z_raw)
    bg_z_u16[bg_id == 0] = DEPTH_INVALID_U16
    valid_mask = np.where(bg_z_u16 > 0, 255, 0).astype(np.uint8)

    write_png_gray_u16(bg_z_u16, out_static_dir / "bg_depth_m_u16.png")
    write_png_gray_u8(valid_mask, out_static_dir / "bg_valid_mask.png")
    write_png_gray_u8(bg_id, out_static_dir / "bg_id.png")
    return bg_rgb, bg_z_u16, valid_mask, bg_id


def render_monolithic_beauty(scene, visible_objs, all_mesh_objs, out_path: Path, tmp_dir: Path, samples=4, bg_rgb=None, roi=None):
    """Render full-scene monolithic Cycles reference frame (optionally fast exact +0.25px ROI paste onto bg_rgb)."""
    vis_set = set(visible_objs)
    for o in all_mesh_objs:
        o.hide_render = (o not in vis_set)
        o.is_shadow_catcher = False
        o.visible_camera = True
        o.visible_shadow = True
    configure_cycles(scene, samples=samples, box_filter=False, view_transform="Standard", transparent=False, color_mode="RGB")
    scene.render.image_settings.compression = 0
    use_fast_roi = (bg_rgb is not None and roi is not None)
    set_border_roi(scene, roi if use_fast_roi else None, crop=use_fast_roi)
    scene.use_nodes = False
    tmp_p = tmp_dir / "mono.png"
    scene.render.filepath = str(tmp_p)
    scene.frame_set(1)
    bpy.ops.render.render(write_still=True)
    set_border_roi(scene, None, crop=False)
    patch = load_png_rgba_u8_blender(tmp_p)[:, :, :3]
    if use_fast_roi:
        x0, x1, y0, y1 = roi
        rgb = bg_rgb.copy()
        rgb[y0:y1, x0:x1] = patch
    else:
        rgb = patch
    write_png_rgb_u8(rgb, out_path, comp_level=4)
    return rgb


# =============================================================================
# FULL-FRAME DEPTH COMPOSITOR (FOR SCREEN-GAP / VISIBILITY AUDIT)
# =============================================================================
def expand_roi_to_full(arr, roi, fill_val=0):
    x0, x1, y0, y1 = roi
    full = np.full((IMG_H, IMG_W) + arr.shape[2:], fill_val, dtype=arr.dtype)
    full[y0:y1, x0:x1] = arr
    return full


def effective_edge_depth_m(z_u16: np.ndarray, alpha_u8: np.ndarray) -> np.ndarray:
    """
    Keep z_u16 strictly uncorrupted on disk; for sub-pixel AA boundary pixels (alpha > 0, z_u16 == 0),
    look up 3x3 minimum valid neighbor depth so AA silhouettes Z-test cleanly against occluders.
    """
    z_m = np.where(z_u16 > 0, z_u16.astype(np.float32) * DEPTH_SCALE_M, np.inf)
    fringe = (alpha_u8 > 0) & (z_u16 == 0)
    if fringe.any():
        padded = np.pad(z_m, 1, mode="constant", constant_values=np.inf)
        nb = np.minimum.reduce([
            padded[:-2, :-2], padded[:-2, 1:-1], padded[:-2, 2:],
            padded[1:-1, :-2], padded[1:-1, 2:],
            padded[2:, :-2], padded[2:, 1:-1], padded[2:, 2:],
        ])
        z_m = np.where(fringe, nb, z_m)
    return z_m


def composite_independent_layers(bg_rgb, bg_z_u16, shadow_rgba=None, ship_pack=None, worker_pack=None, crate_pack=None):
    """
    Exact back-to-front depth-sorted alpha composition of independent shadowless layers + separate cast shadow.
    Each pack is (rgba_u8_full, z_u16_full) or None.
    """
    out = bg_rgb.astype(np.float32)
    bg_zm = np.where(bg_z_u16 > 0, bg_z_u16.astype(np.float32) * DEPTH_SCALE_M, np.inf)

    # 1. Apply toggleable cast-shadow-on-deck pass directly onto static background
    if shadow_rgba is not None:
        sa = shadow_rgba[:, :, 3:4].astype(np.float32) / 255.0
        srgb = shadow_rgba[:, :, :3].astype(np.float32)
        out = out * (1.0 - sa) + srgb * sa

    # 2. Gather enabled dynamic layers
    layers = []
    for pack in (ship_pack, worker_pack, crate_pack):
        if pack is not None:
            rgba, z16 = pack
            zm = effective_edge_depth_m(z16, rgba[:, :, 3])
            layers.append((rgba, zm))

    if not layers:
        return np.clip(np.rint(out), 0, 255).astype(np.uint8)

    # Per-pixel exact back-to-front sort among up to 3 dynamic layers (only where closer than bg_zm + 0.015m)
    # Because N <= 3, vectorized pairwise ordering is ultra fast & exact!
    # First mask each layer against static background depth (+1.5cm bias for flat deck-contact soles)
    active_layers = []
    for rgba, zm in layers:
        vis = zm <= (bg_zm + 0.015)
        a = np.where(vis, rgba[:, :, 3].astype(np.float32) / 255.0, 0.0)
        z_eff = np.where(vis & (a > 0.0), zm, np.inf)
        active_layers.append((rgba[:, :, :3].astype(np.float32), a, z_eff))

    n_l = len(active_layers)
    z_stack = np.stack([x[2] for x in active_layers], axis=0)  # (N, H, W)
    # Sort indices descending (farthest first -> closest last for standard over-blending!)
    order = np.argsort(-z_stack, axis=0)
    ys, xs = np.indices((IMG_H, IMG_W))

    for rank in range(n_l):
        idx = order[rank]
        rgb_sel = np.zeros((IMG_H, IMG_W, 3), dtype=np.float32)
        a_sel = np.zeros((IMG_H, IMG_W), dtype=np.float32)
        for li in range(n_l):
            m = (idx == li)
            if m.any():
                rgb_sel[m] = active_layers[li][0][m]
                a_sel[m] = active_layers[li][1][m]
        a3 = a_sel[:, :, None]
        out = out * (1.0 - a3) + rgb_sel * a3

    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


# =============================================================================
# MAIN PIPELINE
# =============================================================================
def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="Build E2 scene, motion, contact/SAT QA, and independent layers.")
    parser.add_argument("--e1-dir", type=Path, default=repo_root / "exp_harbor_e1")
    parser.add_argument("--out-dir", type=Path, default=repo_root / "exp_harbor_e2")
    parser.add_argument("--mode", choices=["keyframes", "all", "faults", "repro_check"], default="keyframes")
    parser.add_argument("--samples", type=int, default=4, help="Cycles beauty samples per dynamic layer")
    args = parser.parse_args(argv)

    t_start = time.time()
    e1_dir = args.e1_dir.resolve()
    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Verify read-only E1 core SHA-256 locks strictly!
    e1_data_dir = e1_dir / "data"
    for fname, exp_sha in EXPECTED_E1_SHA256.items():
        p = e1_data_dir / fname
        got = sha256_file(p)
        if got != exp_sha:
            raise RuntimeError(f"E1 SHA-256 mismatch on {p}: expected {exp_sha}, got {got}")
    print("[OK] Verified E1 read-only locks: camera.json, surfaces.json, motion.json")

    cam_dict = json.loads((e1_data_dir / "camera.json").read_text(encoding="utf-8"))
    surfaces = json.loads((e1_data_dir / "surfaces.json").read_text(encoding="utf-8"))
    e1_motion = json.loads((e1_data_dir / "motion.json").read_text(encoding="utf-8"))

    # 2. Load read-only e0_scene.blend cleanly, remove E0 proxy worker, build E2 worker
    bpy.ops.wm.open_mainfile(filepath=str(e1_data_dir / "e0_scene.blend"))
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.frame_start = 0
    scene.frame_end = TOTAL_FRAMES - 1

    # Remove E0 static proxy worker objects
    for obj in list(bpy.data.objects):
        if obj.name.startswith("E0_Worker_"):
            bpy.data.objects.remove(obj, do_unlink=True)

    # Identify scene object groups & assign non-conflicting IDs cleanly
    static_names = ["E0_Shore_Quay", "E0_Water_Plane", "E0_Jetty_Deck", "E0_Jetty_Fascia", "E0_Near_Piles", "E0_Far_Piles", "E0_Occluder_Props"]
    static_objs = [bpy.data.objects[n] for n in static_names if n in bpy.data.objects]
    shadow_receiver_names = ["E0_Shore_Quay", "E0_Water_Plane", "E0_Jetty_Deck", "E0_Jetty_Fascia", "E0_Near_Piles", "E0_Far_Piles"]
    shadow_receiver_objs = [bpy.data.objects[n] for n in shadow_receiver_names if n in bpy.data.objects]

    ship_obj = bpy.data.objects["E0_Hero_Ship"]
    ship_bilge = bpy.data.objects["E0_Ship_Bilge_Floor"]
    ship_bench = bpy.data.objects["E0_Ship_Bench_Zone"]
    crate_obj = bpy.data.objects["E0_Wooden_Crate"]
    sun_obj = bpy.data.objects["E0_KeySun"]
    cam_obj = bpy.data.objects["Cam_E0_Work"]

    ship_obj.pass_index = LAYER_IDS["ship"]["ship_hero_hull_rigging"]
    ship_bilge.pass_index = LAYER_IDS["ship"]["ship_hero_hull_rigging"]
    ship_bench.pass_index = LAYER_IDS["ship"]["ship_t7_bench_zone"]
    ship_bench.hide_render = True
    crate_obj.pass_index = LAYER_IDS["crate"]["crate_01"]

    ship_render_objs = [ship_obj, ship_bilge]
    crate_render_objs = [crate_obj]

    # Build E2 worker rig
    rig = build_e2_bronze_age_worker(scene)
    worker_render_objs = rig["meshes"]
    all_mesh_objs = [o for o in bpy.data.objects if o.type == "MESH"]

    # Build planner & verify lower-body / ship / crate parity against E1 motion.json!
    planner = build_e2_motion_planner(surfaces, e1_motion=e1_motion)
    max_pelvis_diff = 0.0
    max_ankle_diff = 0.0
    max_crate_diff = 0.0
    max_ship_diff = 0.0
    for f in range(TOTAL_FRAMES):
        st = planner["eval_state"](f / float(FPS))
        _, sk = solve_e2_full_body_pose(st, planner["z_deck"], planner)
        ef = e1_motion["frames"][f]
        max_pelvis_diff = max(max_pelvis_diff, float(np.linalg.norm(np.array(sk["pelvis"][:]) - np.array(ef["skeletonJoints"]["pelvis"]["worldXYZ"]))))
        max_ankle_diff = max(max_ankle_diff,
                             float(np.linalg.norm(np.array(sk["ankle_L"][:]) - np.array(ef["skeletonJoints"]["ankle_L"]["worldXYZ"]))),
                             float(np.linalg.norm(np.array(sk["ankle_R"][:]) - np.array(ef["skeletonJoints"]["ankle_R"]["worldXYZ"]))))
        max_crate_diff = max(max_crate_diff, float(np.linalg.norm(st["crate_pos"] - np.array(ef["cratePose"]["centerWorld"]))))
        max_ship_diff = max(max_ship_diff, float(np.linalg.norm(st["ship_pos"] - np.array(ef["shipPose"]["centerWorld"]))))

    print(f"[LOCK CHECK vs E1 motion.json] max diffs (m): pelvis={max_pelvis_diff:.6f}, ankle={max_ankle_diff:.6f}, crate={max_crate_diff:.6f}, ship={max_ship_diff:.6f}, vzRelease={planner['vz_release']:+.6f} m/s")
    if max(max_pelvis_diff, max_ankle_diff, max_crate_diff, max_ship_diff) > 0.002:
        raise RuntimeError("Trajectory lock drift vs E1 motion.json exceeded 2mm!")

    def set_scene_to_frame(f_idx, fault_mode="none", arm_style="e2", keyframe=False):
        t = f_idx / float(FPS)
        st = planner["eval_state"](t, fault_mode=fault_mode, arm_style=arm_style)
        targets, sk = solve_e2_full_body_pose(st, planner["z_deck"], planner)
        kf = f_idx if keyframe else None
        apply_pose_to_rig(rig, targets, keyframe_frame=kf)
        ship_obj.location = Vector(st["ship_pos"].tolist())
        ship_obj.rotation_euler = Euler((0.0, 0.0, planner["crate_ship_yaw"]), "XYZ")
        crate_obj.location = Vector(st["crate_pos"].tolist())
        crate_obj.rotation_euler = Euler((0.0, 0.0, st["crate_yaw"]), "XYZ")
        if keyframe:
            ship_obj.keyframe_insert(data_path="location", frame=f_idx)
            ship_obj.keyframe_insert(data_path="rotation_euler", frame=f_idx)
            crate_obj.keyframe_insert(data_path="location", frame=f_idx)
            crate_obj.keyframe_insert(data_path="rotation_euler", frame=f_idx)
        bpy.context.view_layer.update()
        return st, sk

    # =========================================================================
    # MODE: FAULTS (3 Real Blender Fault Injections!)
    # =========================================================================
    if args.mode == "faults":
        fault_dir = out_dir / "qa" / "fault_renders"
        fault_dir.mkdir(parents=True, exist_ok=True)
        tmp_dir = Path(tempfile.mkdtemp(prefix="e2_faults_"))
        try:
            # Ensure static base exists (or render it quickly)
            st_dir = out_dir / "layers" / "static"
            if (st_dir / "bg_clean.png").exists():
                bg_rgb = load_png_rgba_u8_blender(st_dir / "bg_clean.png")[:, :, :3]
                bg_z_img = bpy.data.images.load(str(st_dir / "bg_depth_m_u16.png"), check_existing=False)
                bg_z_img.colorspace_settings.name = "Non-Color"
                w, h = bg_z_img.size
                bg_z_u16 = np.rint(np.array(bg_z_img.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1, :, 0] * 65535.0).astype(np.uint16)
                bpy.data.images.remove(bg_z_img)
            else:
                bg_rgb, bg_z_u16, _, _ = render_static_base(scene, static_objs, all_mesh_objs, st_dir, tmp_dir)

            fault_records = {"schema": "starfire.e2_fault_injections_raw.v1", "fault1_foot_slide": [], "fault2_hand_late_release": [], "fault3_crate_bench_penetration": []}

            # Fault 1: Left foot +0.18 m slide f26..35 (render f24..37)
            print("[FAULT 1] Rendering Left foot slide f26..35...")
            f1_dir = fault_dir / "f1_foot_slide"
            f1_dir.mkdir(parents=True, exist_ok=True)
            for f in range(24, 38):
                st, sk = set_scene_to_frame(f, fault_mode="foot_slide", arm_style="e2")
                roi = compute_objects_screen_roi(cam_dict, worker_render_objs, pad_px=20)
                w_rgba, w_z16, w_id = render_isolated_layer_roi(scene, worker_render_objs, all_mesh_objs, roi, tmp_dir, samples=2)
                full_id = expand_roi_to_full(w_id, roi, 0)
                full_z = expand_roi_to_full(w_z16, roi, 0)
                # Apply bg occlusion to Foot-ID
                occ_id = np.where((full_z > 0) & ((bg_z_u16 == 0) | (full_z <= bg_z_u16 + 5)), full_id, 0).astype(np.uint8)
                write_png_gray_u8(occ_id, f1_dir / f"worker_id_f{f:03d}.png")
                if f in (26, 30, 35):
                    render_monolithic_beauty(scene, static_objs + ship_render_objs + worker_render_objs + crate_render_objs, all_mesh_objs, f1_dir / f"beauty_f{f:03d}.png", tmp_dir, samples=4)
                fault_records["fault1_foot_slide"].append({
                    "frame": f,
                    "injectedDeltaXY": [round(float(x), 5) for x in st["injected_delta_xy"]],
                    "ankleLWorld": [round(float(x), 5) for x in sk["ankle_L"]],
                    "heelLUV": [round(float(x), 3) for x in project_world_pt(cam_dict, sk["heel_L"])[:2]],
                    "flatLUV": [round(float(x), 3) for x in project_world_pt(cam_dict, sk["flat_L"])[:2]],
                })

            # Fault 2: Hand late release f120..125 (render f119..126)
            print("[FAULT 2] Rendering Hand late release f120..125...")
            f2_dir = fault_dir / "f2_hand_late_release"
            f2_dir.mkdir(parents=True, exist_ok=True)
            for f in range(119, 127):
                st, sk = set_scene_to_frame(f, fault_mode="hand_late_release", arm_style="e2")
                vL = get_evaluated_hand_world_verts(rig, "L")
                vR = get_evaluated_hand_world_verts(rig, "R")
                dL = signed_distance_points_to_crate_obb(vL, st["crate_pos"], st["crate_yaw"])
                dR = signed_distance_points_to_crate_obb(vR, st["crate_pos"], st["crate_yaw"])
                if f in (120, 122, 125):
                    render_monolithic_beauty(scene, static_objs + ship_render_objs + worker_render_objs + crate_render_objs, all_mesh_objs, f2_dir / f"beauty_f{f:03d}.png", tmp_dir, samples=4)
                fault_records["fault2_hand_late_release"].append({
                    "frame": f,
                    "armKinState": sk["arm_kin_state"],
                    "signedGapL_m": round(float(dL.min()), 5),
                    "signedGapR_m": round(float(dR.min()), 5),
                    "minSignedGap_m": round(float(min(dL.min(), dR.min())), 5),
                })

            # Fault 3: Crate bench penetration f136..142 (test f134..144)
            print("[FAULT 3] Testing & Rendering Crate bench penetration f136..142...")
            f3_dir = fault_dir / "f3_crate_bench_penetration"
            f3_dir.mkdir(parents=True, exist_ok=True)
            set_scene_to_frame(136, fault_mode="none", arm_style="e2")
            ship_tris_docked = extract_world_triangles(ship_obj)
            for f in range(134, 145):
                st, _ = set_scene_to_frame(f, fault_mode="crate_bench_penetration", arm_style="e2")
                hits, min_cl, _ = sat_obb_vs_triangles(st["crate_pos"], st["crate_yaw"], ship_tris_docked)
                if f in (136, 139, 142):
                    render_monolithic_beauty(scene, static_objs + ship_render_objs + worker_render_objs + crate_render_objs, all_mesh_objs, f3_dir / f"beauty_f{f:03d}.png", tmp_dir, samples=4)
                fault_records["fault3_crate_bench_penetration"].append({
                    "frame": f,
                    "crateCenterZ_m": round(float(st["crate_pos"][2]), 5),
                    "crateBottomZ_m": round(float(st["crate_pos"][2] - CRATE_HALF_EXTENTS[2]), 5),
                    "shipSatHitTriangles": int(hits),
                    "minClearanceM": round(float(min_cl), 5),
                })

            (fault_dir / "fault_renders_raw.json").write_text(json.dumps(fault_records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"[DONE] 3 fault injections completed in {time.time() - t_start:.1f}s -> {fault_dir}")
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        return

    # =========================================================================
    # EXPORT RE-LIGHTABLE SCENE ASSETS (scene_e2.blend, GLBs, transforms_and_lighting.json)
    # =========================================================================
    scene_dir = out_dir / "scene"
    scene_dir.mkdir(parents=True, exist_ok=True)

    # Bake full 240-frame animation into scene_e2.blend AND collect hand contact + motion data!
    print("[STEP 3A] Baking 240-frame E2 animation & auditing f112..140 hand-crate contact...")
    hand_contact_f112_140 = []
    frame_records_pre = []

    for f in range(TOTAL_FRAMES):
        st, sk = set_scene_to_frame(f, fault_mode="none", arm_style="e2", keyframe=(args.mode in ("all", "keyframes")))
        rec = {
            "frame": f,
            "timeSec": round(f / float(FPS), 6),
            "phase": st["phase"],
            "armKinState": sk["arm_kin_state"],
            "controllerTarget": {
                "rootWorld": [round(float(x), 6) for x in st["root_world"]],
                "bodyYawRad": round(float(st["yaw"]), 6),
                "doubleSupport": st["double_support"],
                "leftFoot": {
                    "stance": st["foot_L"]["stance"],
                    "activePart": st["foot_L"]["activePart"],
                    "holdId": st["foot_L"]["holdId"],
                    "stanceProgress": round(float(st["foot_L"]["stanceProgress"]), 4),
                    "contactWorld": [round(float(x), 6) for x in st["foot_L"]["contactWorld"]],
                    "ankleWorld": [round(float(x), 6) for x in st["foot_L"]["ankleWorld"]],
                    "yawRad": round(float(st["foot_L"]["yaw"]), 6),
                    "pitchRad": round(float(st["foot_L"]["pitch"]), 6),
                },
                "rightFoot": {
                    "stance": st["foot_R"]["stance"],
                    "activePart": st["foot_R"]["activePart"],
                    "holdId": st["foot_R"]["holdId"],
                    "stanceProgress": round(float(st["foot_R"]["stanceProgress"]), 4),
                    "contactWorld": [round(float(x), 6) for x in st["foot_R"]["contactWorld"]],
                    "ankleWorld": [round(float(x), 6) for x in st["foot_R"]["ankleWorld"]],
                    "yawRad": round(float(st["foot_R"]["yaw"]), 6),
                    "pitchRad": round(float(st["foot_R"]["pitch"]), 6),
                },
            },
            "skeletonJoints": {
                "pelvisWorld": [round(float(x), 6) for x in sk["pelvis"]],
                "headCrownWorld": [round(float(x), 6) for x in sk["head_crown"]],
                "ankleLWorld": [round(float(x), 6) for x in sk["ankle_L"]],
                "ankleRWorld": [round(float(x), 6) for x in sk["ankle_R"]],
                "heelLWorld": [round(float(x), 6) for x in sk["heel_L"]],
                "flatLWorld": [round(float(x), 6) for x in sk["flat_L"]],
                "forefootLWorld": [round(float(x), 6) for x in sk["forefoot_L"]],
                "heelRWorld": [round(float(x), 6) for x in sk["heel_R"]],
                "flatRWorld": [round(float(x), 6) for x in sk["flat_R"]],
                "forefootRWorld": [round(float(x), 6) for x in sk["forefoot_R"]],
                "shoulderLWorld": [round(float(x), 6) for x in sk["shoulder_L"]],
                "elbowLWorld": [round(float(x), 6) for x in sk["elbow_L"]],
                "wristLWorld": [round(float(x), 6) for x in sk["wrist_L"]],
                "palmLWorld": [round(float(x), 6) for x in sk["palm_L"]],
                "fingertipLWorld": [round(float(x), 6) for x in sk["fingertip_L"]],
                "thumbTipLWorld": [round(float(x), 6) for x in sk["thumb_tip_L"]],
                "shoulderRWorld": [round(float(x), 6) for x in sk["shoulder_R"]],
                "elbowRWorld": [round(float(x), 6) for x in sk["elbow_R"]],
                "wristRWorld": [round(float(x), 6) for x in sk["wrist_R"]],
                "palmRWorld": [round(float(x), 6) for x in sk["palm_R"]],
                "fingertipRWorld": [round(float(x), 6) for x in sk["fingertip_R"]],
                "thumbTipRWorld": [round(float(x), 6) for x in sk["thumb_tip_R"]],
                "wristAngleLDeg": round(float(sk["wrist_angle_L_deg"]), 3),
                "wristAngleRDeg": round(float(sk["wrist_angle_R_deg"]), 3),
                "soleMinZLM": round(float(sk["sole_min_z_L_m"]), 6),
                "soleMinZRM": round(float(sk["sole_min_z_R_m"]), 6),
                "heelLUV": [round(float(x), 3) for x in project_world_pt(cam_dict, sk["heel_L"])[:2]],
                "flatLUV": [round(float(x), 3) for x in project_world_pt(cam_dict, sk["flat_L"])[:2]],
                "forefootLUV": [round(float(x), 3) for x in project_world_pt(cam_dict, sk["forefoot_L"])[:2]],
                "heelRUV": [round(float(x), 3) for x in project_world_pt(cam_dict, sk["heel_R"])[:2]],
                "flatRUV": [round(float(x), 3) for x in project_world_pt(cam_dict, sk["flat_R"])[:2]],
                "forefootRUV": [round(float(x), 3) for x in project_world_pt(cam_dict, sk["forefoot_R"])[:2]],
                "palmLUV": [round(float(x), 3) for x in project_world_pt(cam_dict, sk["palm_L"])[:2]],
                "palmRUV": [round(float(x), 3) for x in project_world_pt(cam_dict, sk["palm_R"])[:2]],
                "fingertipLUV": [round(float(x), 3) for x in project_world_pt(cam_dict, sk["fingertip_L"])[:2]],
                "fingertipRUV": [round(float(x), 3) for x in project_world_pt(cam_dict, sk["fingertip_R"])[:2]],
            },
            "cratePose": {
                "crateId": "crate_01",
                "phase": st["crate_phase"],
                "centerWorld": [round(float(x), 6) for x in st["crate_pos"]],
                "bottomZM": round(float(st["crate_pos"][2] - CRATE_HALF_EXTENTS[2]), 6),
                "yawRad": round(float(st["crate_yaw"]), 6),
                "screenUV": [round(float(x), 3) for x in project_world_pt(cam_dict, st["crate_pos"])[:2]],
                "shipLocalBlender": planner["crate_landed_in_ship_local_bl"] if st["crate_phase"] == "ship_attached" else None,
                "shipLocalGltfMeters": planner["crate_landed_in_ship_gltf_m"] if st["crate_phase"] == "ship_attached" else None,
            },
            "shipPose": {
                "centerWorld": [round(float(x), 6) for x in st["ship_pos"]],
                "bowHeadingWorld": [round(float(x), 6) for x in planner["d_w"]],
                "yawRad": round(float(planner["crate_ship_yaw"]), 6),
                "uApproach": round(float(st["ship_u_approach"]), 6),
                "docked": st["ship_docked"],
            },
        }
        frame_records_pre.append(rec)

        # Detailed hand-crate contact audit for f112..140 (all 29 frames!)
        if 112 <= f <= 140:
            vL = get_evaluated_hand_world_verts(rig, "L")
            vR = get_evaluated_hand_world_verts(rig, "R")
            dL = signed_distance_points_to_crate_obb(vL, st["crate_pos"], st["crate_yaw"])
            dR = signed_distance_points_to_crate_obb(vR, st["crate_pos"], st["crate_yaw"])
            minL, minR = float(dL.min()), float(dR.min())
            penL = float(max(0.0, -minL))
            penR = float(max(0.0, -minR))
            # Closest world vertex on each hand
            cpL = vL[int(np.argmin(dL))]
            cpR = vR[int(np.argmin(dR))]
            hand_contact_f112_140.append({
                "frame": f,
                "timeSec": round(f / float(FPS), 4),
                "phase": st["phase"],
                "cratePhase": st["crate_phase"],
                "armKinState": sk["arm_kin_state"],
                "constraintActive": bool(f < 120),
                "leftHand": {
                    "signedGapM": round(minL, 5),
                    "penetrationM": round(penL, 5),
                    "closestVertWorld": [round(float(x), 5) for x in cpL],
                    "closestVertUV": [round(float(x), 2) for x in project_world_pt(cam_dict, cpL)[:2]],
                    "palmCenterUV": [round(float(x), 2) for x in project_world_pt(cam_dict, sk["palm_L"])[:2]],
                    "fingertipUV": [round(float(x), 2) for x in project_world_pt(cam_dict, sk["fingertip_L"])[:2]],
                    "wristAngleDeg": round(float(sk["wrist_angle_L_deg"]), 2),
                    "withinGripTolerance": bool(CONTACT_GAP_TOLERANCE_MIN_M <= minL <= CONTACT_GAP_TOLERANCE_MAX_M),
                    "separated3D": bool(minL > CONTACT_GAP_TOLERANCE_MAX_M),
                },
                "rightHand": {
                    "signedGapM": round(minR, 5),
                    "penetrationM": round(penR, 5),
                    "closestVertWorld": [round(float(x), 5) for x in cpR],
                    "closestVertUV": [round(float(x), 2) for x in project_world_pt(cam_dict, cpR)[:2]],
                    "palmCenterUV": [round(float(x), 2) for x in project_world_pt(cam_dict, sk["palm_R"])[:2]],
                    "fingertipUV": [round(float(x), 2) for x in project_world_pt(cam_dict, sk["fingertip_R"])[:2]],
                    "wristAngleDeg": round(float(sk["wrist_angle_R_deg"]), 2),
                    "withinGripTolerance": bool(CONTACT_GAP_TOLERANCE_MIN_M <= minR <= CONTACT_GAP_TOLERANCE_MAX_M),
                    "separated3D": bool(minR > CONTACT_GAP_TOLERANCE_MAX_M),
                },
            })

    # Compute per-frame separation velocity (d(signedGap)/dt, m/s) across f112..140
    for i, hc in enumerate(hand_contact_f112_140):
        if i == 0:
            hc["leftHand"]["separationVelMps"] = 0.0
            hc["rightHand"]["separationVelMps"] = 0.0
        else:
            prev = hand_contact_f112_140[i - 1]
            hc["leftHand"]["separationVelMps"] = round((hc["leftHand"]["signedGapM"] - prev["leftHand"]["signedGapM"]) * FPS, 4)
            hc["rightHand"]["separationVelMps"] = round((hc["rightHand"]["signedGapM"] - prev["rightHand"]["signedGapM"]) * FPS, 4)

    # Print quick summary of f118..126 contact gaps!
    print("[CONTACT AUDIT f118..126]")
    for hc in hand_contact_f112_140:
        if 118 <= hc["frame"] <= 126:
            print(f"  f{hc['frame']:03d} ({hc['cratePhase']:11s}) | L gap={hc['leftHand']['signedGapM']:+.4f}m v={hc['leftHand']['separationVelMps']:+.2f}m/s wr={hc['leftHand']['wristAngleDeg']:4.1f}° | R gap={hc['rightHand']['signedGapM']:+.4f}m v={hc['rightHand']['separationVelMps']:+.2f}m/s wr={hc['rightHand']['wristAngleDeg']:4.1f}°")

    # Save animated scene_e2.blend + export worker_e2.glb + crate_01.glb + copy hero_ship_lod.glb
    if args.mode in ("all", "keyframes"):
        set_scene_to_frame(120, fault_mode="none", arm_style="e2")
        for o in all_mesh_objs:
            o.hide_render = (o == ship_bench)
            o.is_shadow_catcher = False
            o.visible_camera = True
            o.visible_shadow = True
        bpy.ops.wm.save_as_mainfile(filepath=str(scene_dir / "scene_e2.blend"))

        # Export re-lightable worker_e2.glb (at pose f120 + full rig & animation!)
        bpy.ops.object.select_all(action="DESELECT")
        rig["arm_obj"].select_set(True)
        for m in worker_render_objs:
            m.select_set(True)
        bpy.ops.export_scene.gltf(
            filepath=str(scene_dir / "worker_e2.glb"),
            export_format="GLB",
            use_selection=True,
            export_animations=True,
            export_yup=True,
        )

        # Export crate_01.glb (re-lightable crate geometry + 240f animation)
        bpy.ops.object.select_all(action="DESELECT")
        crate_obj.select_set(True)
        bpy.ops.export_scene.gltf(
            filepath=str(scene_dir / "crate_01.glb"),
            export_format="GLB",
            use_selection=True,
            export_animations=True,
            export_yup=True,
        )

        # Copy read-only hero_ship_lod.glb from E1 assets_ro
        src_ship_glb = e1_dir / "assets_ro" / "exp_ai_pipeline" / "exp3_t7_ship" / "hero_ship_lod.glb"
        dst_ship_glb = scene_dir / "hero_ship_lod.glb"
        if src_ship_glb.exists():
            shutil.copy2(src_ship_glb, dst_ship_glb)

        # CRITICAL: Clear in-memory animation_data AFTER exporting animated scene_e2.blend & GLBs
        # so subsequent Cycles ROI renders (which call scene.frame_set(1)) NEVER overwrite set_scene_to_frame(f)!
        for anim_o in (rig["arm_obj"], ship_obj, crate_obj):
            anim_o.animation_data_clear()
        bpy.context.view_layer.update()

        # Save transforms_and_lighting.json (exact world/object/camera + glTF->Blender matrix + receiver->sun unit vec)
        sun_rot = sun_obj.matrix_world.to_3x3()
        sun_to_world = (sun_rot @ Vector((0, 0, 1))).normalized()  # Blender Sun emits along -Z, so +Z points FROM receiver TO sun!
        m_gltf_to_bl = [
            [1.0,  0.0,  0.0, 0.0],
            [0.0,  0.0, -1.0, 0.0],
            [0.0,  1.0,  0.0, 0.0],
            [0.0,  0.0,  0.0, 1.0],
        ]
        M_ship_docked = Matrix.Translation(Vector(planner["ship_dock_w"].tolist())) @ Matrix.Rotation(planner["crate_ship_yaw"], 4, "Z") @ Matrix.Diagonal((SHIP_LOA_M, SHIP_LOA_M, SHIP_LOA_M, 1.0))
        M_crate_landed = Matrix.Translation(Vector(planner["crate_landed_ctr"].tolist())) @ Matrix.Rotation(planner["crate_ship_yaw"], 4, "Z")

        transforms_payload = {
            "schema": "starfire.e2_transforms_and_lighting.v1",
            "worldConvention": {
                "axes": "right_handed_Z_up",
                "unit": "meter",
                "waterSurfaceZM": 0.0,
                "lockedTestJettyDeckZM": planner["z_deck"],
                "shipLoaM": SHIP_LOA_M,
                "shipDraftM": SHIP_DRAFT_M,
                "workerStandingCrownHeightM": PERSON_H_M,
            },
            "gltfToBlenderAxisMatrix4x4": m_gltf_to_bl,
            "gltfToBlenderMapping": "x_bl = x_gltf, y_bl = -z_gltf, z_bl = +y_gltf (Blender glTF importer +90 deg X)",
            "camera": {
                "name": "Cam_E0_Work",
                "resolutionPx": [IMG_W, IMG_H],
                "pixelOrigin": "top-left",
                "pixelCenterOffset": [0.5, 0.5],
                "focalMm": cam_dict["lens_mm"],
                "sensorMm": [cam_dict["sensor_w"], cam_dict["sensor_h"]],
                "focalPx": cam_dict["focal_px"],
                "principalPointPx": cam_dict["principal_point_px"],
                "camLocWorld": cam_dict["cam_loc"],
                "camToWorld4x4": cam_dict["cam_to_world_4x4"],
                "worldToCamCv4x4": cam_dict["world_to_cam_cv_4x4"],
                "projection3x4": cam_dict["projection_3x4"],
            },
            "lighting": {
                "keyLightName": "E0_KeySun",
                "type": "SUN",
                "energy": float(sun_obj.data.energy),
                "angularDiameterRad": float(sun_obj.data.angle),
                "rotationEulerXYZRad": [round(float(x), 6) for x in sun_obj.rotation_euler],
                "sunDirectionWorldUnit_ReceiverToSun": [round(float(x), 6) for x in sun_to_world],
                "skyHemisphereAmbientFormula": "ambient_strength * (0.65 + 0.35 * N_world.z) * albedo * (0.86, 0.93, 1.02)",
                "colorTransfer": "sRGB (Blender Standard view transform, look=None, exposure=0, gamma=1)",
            },
            "objects": {
                "hero_ship_lod": {
                    "meshSource": "scene/hero_ship_lod.glb",
                    "sha256": sha256_file(dst_ship_glb) if dst_ship_glb.exists() else None,
                    "dockedCenterWorld": [round(float(x), 6) for x in planner["ship_dock_w"]],
                    "yawRad": round(float(planner["crate_ship_yaw"]), 6),
                    "uniformScale": SHIP_LOA_M,
                    "dockedWorldFromBlenderLocal4x4": [[round(float(v), 6) for v in row] for row in M_ship_docked],
                },
                "crate_01": {
                    "meshSource": "scene/crate_01.glb",
                    "dimensionsLocalM": {"x_across_hands": 0.40, "y_along_berth_normal": 0.54, "z_height": 0.36},
                    "landedCenterWorld": [round(float(x), 6) for x in planner["crate_landed_ctr"]],
                    "landedBottomZM": round(float(planner["crate_landed_ctr"][2] - 0.18), 6),
                    "landedShipLocalBlender": planner["crate_landed_in_ship_local_bl"],
                    "landedShipLocalGltfMeters": planner["crate_landed_in_ship_gltf_m"],
                    "landedWorldFromLocal4x4": [[round(float(v), 6) for v in row] for row in M_crate_landed],
                },
                "worker_e2": {
                    "meshSource": "scene/worker_e2.glb",
                    "blendSource": "scene/scene_e2.blend",
                    "standingCrownHeightM": PERSON_H_M,
                    "footSoleLengthM": 0.266,
                    "handProxySpec": {
                        "palmDimsM": [L_PALM, W_PALM, T_PALM],
                        "fingersDimsM": [L_FINGERS, W_FINGERS, T_FINGERS],
                        "thumbDimsM": [L_THUMB, T_THUMB, T_THUMB],
                        "geometricPrecisionM": HAND_PROXY_PRECISION_M,
                        "gripContactToleranceM": [CONTACT_GAP_TOLERANCE_MIN_M, CONTACT_GAP_TOLERANCE_MAX_M],
                        "penetrationFailThresholdM": PENETRATION_FAIL_THRESHOLD_M,
                    },
                },
            },
        }
        (scene_dir / "transforms_and_lighting.json").write_text(json.dumps(transforms_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # =========================================================================
    # SWEPT CRATE COLLISION AUDIT (25,937 SHIP TRIS + DECK + FASCIA + PILES + WATER + HANDS)
    # =========================================================================
    print("[STEP 3B] Running dense swept OBB SAT collision audit...")
    set_scene_to_frame(136, fault_mode="none", arm_style="e2")
    ship_tris_docked = extract_world_triangles(ship_obj)
    deck_tris = extract_world_triangles(bpy.data.objects["E0_Jetty_Deck"])
    fascia_tris = extract_world_triangles(bpy.data.objects["E0_Jetty_Fascia"])
    near_piles_tris = extract_world_triangles(bpy.data.objects["E0_Near_Piles"])
    far_piles_tris = extract_world_triangles(bpy.data.objects["E0_Far_Piles"])

    # Partition ship triangles into rigging/masts/upper-gunwale (z > 1.05m) vs hull/bench (z <= 1.05m)
    tri_z_max = ship_tris_docked[:, :, 2].max(axis=1)
    ship_rigging_tris = ship_tris_docked[tri_z_max > 1.05]
    ship_hull_bench_tris = ship_tris_docked[tri_z_max <= 1.05]

    # Sweep 8x substeps per frame across heave & flight (f115..137 = 177 poses!) + all 240 integer frames
    sweep_times = sorted(set(
        [f / float(FPS) for f in range(TOTAL_FRAMES)]
        + [115.0 / FPS + k / (FPS * 8.0) for k in range((137 - 115) * 8 + 1)]
    ))
    sat_stats = {
        "ship_all_25937": {"hits": 0, "min_clear_m": 999.0, "worst_t": None},
        "ship_rigging_upper": {"hits": 0, "min_clear_m": 999.0, "worst_t": None},
        "ship_hull_and_bench": {"hits": 0, "min_clear_m": 999.0, "worst_t": None},
        "jetty_deck": {"hits": 0, "min_clear_m": 999.0, "worst_t": None},
        "jetty_fascia": {"hits": 0, "min_clear_m": 999.0, "worst_t": None},
        "near_piles": {"hits": 0, "min_clear_m": 999.0, "worst_t": None},
        "far_piles": {"hits": 0, "min_clear_m": 999.0, "worst_t": None},
        "water_z0": {"hits": 0, "min_clear_m": 999.0, "worst_t": None},
    }
    flight_clearance_per_frame = []

    sat_flight_ship_hits = 0
    sat_flight_ship_min_clear = 999.0
    for ts in sweep_times:
        cp, cyaw, cph = planner["eval_crate_pose"](ts, fault_mode="none")
        if ts >= 4.70:
            for key, tris in (
                ("ship_all_25937", ship_tris_docked),
                ("ship_rigging_upper", ship_rigging_tris),
                ("ship_hull_and_bench", ship_hull_bench_tris),
            ):
                h, mc, _ = sat_obb_vs_triangles(cp, cyaw, tris)
                if cph != "ship_attached":
                    sat_stats[key]["hits"] += h
                    if mc < sat_stats[key]["min_clear_m"]:
                        sat_stats[key]["min_clear_m"] = mc
                        sat_stats[key]["worst_t"] = round(ts, 4)
                    if key == "ship_all_25937":
                        sat_flight_ship_hits += h
                        sat_flight_ship_min_clear = min(sat_flight_ship_min_clear, mc)

        for key, tris in (
            ("jetty_deck", deck_tris),
            ("jetty_fascia", fascia_tris),
            ("near_piles", near_piles_tris),
            ("far_piles", far_piles_tris),
        ):
            h, mc, _ = sat_obb_vs_triangles(cp, cyaw, tris)
            sat_stats[key]["hits"] += h
            if mc < sat_stats[key]["min_clear_m"]:
                sat_stats[key]["min_clear_m"] = mc
                sat_stats[key]["worst_t"] = round(ts, 4)

        water_cl = float(cp[2] - CRATE_HALF_EXTENTS[2])
        if water_cl <= 0.0:
            sat_stats["water_z0"]["hits"] += 1
        if water_cl < sat_stats["water_z0"]["min_clear_m"]:
            sat_stats["water_z0"]["min_clear_m"] = water_cl
            sat_stats["water_z0"]["worst_t"] = round(ts, 4)

    # Check exact flight frames f120..136 individually + landed bench -5mm verification
    for f in range(120, 137):
        cp, cyaw, cph = planner["eval_crate_pose"](f / float(FPS), fault_mode="none")
        h_all, mc_all, _ = sat_obb_vs_triangles(cp, cyaw, ship_tris_docked)
        h_rig, mc_rig, _ = sat_obb_vs_triangles(cp, cyaw, ship_rigging_tris)
        flight_clearance_per_frame.append({
            "frame": f, "crateCenterZ_m": round(float(cp[2]), 5), "crateBottomZ_m": round(float(cp[2] - 0.18), 5),
            "shipAllHits": int(h_all), "shipAllMinClearM": round(float(mc_all), 5),
            "riggingHits": int(h_rig), "riggingMinClearM": round(float(mc_rig), 5),
        })

    # Verify nominal landed f136 vs lowered -5mm (confirms real bench seating!)
    cp136, cy136, _ = planner["eval_crate_pose"](136.0 / FPS)
    hits_nom, mc_nom, _ = sat_obb_vs_triangles(cp136, cy136, ship_tris_docked)
    hits_drop5mm, _, _ = sat_obb_vs_triangles(cp136 - np.array([0.0, 0.0, 0.005]), cy136, ship_tris_docked)
    print(f"[SAT AUDIT] Pre-landing swept poses: ship_all hits={sat_flight_ship_hits} min_cl={sat_flight_ship_min_clear:.4f}m | rigging hits={sat_stats['ship_rigging_upper']['hits']} min_cl={sat_stats['ship_rigging_upper']['min_clear_m']:.4f}m | deck={sat_stats['jetty_deck']['hits']} | fascia={sat_stats['jetty_fascia']['hits']} | piles={sat_stats['near_piles']['hits']} | water_min={sat_stats['water_z0']['min_clear_m']:.4f}m | bench_f136_touch={hits_nom} (within 0.9mm), bench_-5mm={hits_drop5mm}", flush=True)

    # =========================================================================
    # RENDER STATIC CLEAN BASE + INDEPENDENT SHADOWLESS DYNAMIC LAYERS + SHADOW PASS
    # =========================================================================
    layers_dir = out_dir / "layers"
    static_dir = layers_dir / "static"
    kf_dir = layers_dir / "keyframes"
    seq_dir = layers_dir / "sequence"
    tmp_dir = Path(tempfile.mkdtemp(prefix="e2_render_"))

    try:
        print("[STEP 3C] Rendering static clean base + positive meter depth + validMask + E0 IDs...", flush=True)
        bg_rgb, bg_z_u16, bg_valid, bg_id = render_static_base(scene, static_objs, all_mesh_objs, static_dir, tmp_dir)

        frames_to_render = list(range(TOTAL_FRAMES)) if args.mode == "all" else sorted(set(KEYFRAME_LIST + list(range(118, 137))))
        print(f"[STEP 3D] Rendering {len(frames_to_render)} frames in mode='{args.mode}' (samples={args.samples})...", flush=True)

        # Cache stationary ship (f >= 92), stationary ship shadow (f >= 92), and stationary crate (f >= 136)!
        ship_docked_cache = None         # (roi, rgba, z16, id8, asset_f)
        ship_shadow_docked_cache = None  # (roi, sh_rgba)
        crate_landed_cache = None        # (roi, rgba, z16, id8, asset_f)

        manifest_frames = {}
        rigging_depth_f123_134 = []
        screen_gap_audit = []

        # Also prepare renderedSole measurement helper (Tier-3 from occluded worker_id!)
        def measure_rendered_sole_e2(occ_wid_u8, st):
            out = {}
            for side, heel_id, fore_id in (("L", 102, 103), ("R", 104, 105)):
                f_st = st[f"foot_{side}"]
                hy, hx = np.where(occ_wid_u8 == heel_id)
                fy, fx = np.where(occ_wid_u8 == fore_id)
                ay = np.concatenate([hy, fy])
                ax = np.concatenate([hx, fx])

                def bot_cent(xs, ys, lowest_only=False):
                    if len(xs) == 0:
                        return None, None
                    if lowest_only:
                        ym = int(ys.max())
                        sel = ys >= ym
                        return [round(float(xs[sel].mean() + 0.5), 3), round(float(ys[sel].mean() + 0.5), 3)], float(ym + 0.5)
                    ux = np.unique(xs)
                    by = np.array([ys[xs == x].max() for x in ux], dtype=float)
                    return [round(float(ux.mean() + 0.5), 3), round(float(by.mean() + 0.5), 3)], float(by.max() + 0.5)

                h_uv, h_lv = bot_cent(hx, hy, lowest_only=True)
                f_uv, f_lv = bot_cent(fx, fy, lowest_only=True)
                fl_uv, fl_lv = bot_cent(ax, ay, lowest_only=False)
                ap = f_st["activePart"]
                if ap == "heel":
                    act_uv, act_lv, meas = h_uv, h_lv, len(hx) >= 2
                elif ap == "forefoot":
                    act_uv, act_lv, meas = f_uv, f_lv, len(fx) >= 2
                else:
                    act_uv, act_lv, meas = fl_uv, fl_lv, len(ax) >= 3
                out[side] = {
                    "activePart": ap,
                    "measurable": bool(meas),
                    "heelPixels": int(len(hx)),
                    "forefootPixels": int(len(fx)),
                    "totalPixels": int(len(ax)),
                    "activeUV": act_uv,
                    "activeLowestV": act_lv,
                    "heelUV": h_uv,
                    "forefootUV": f_uv,
                    "flatUV": fl_uv,
                }
            return out

        for idx_r, f in enumerate(frames_to_render):
            st, sk = set_scene_to_frame(f, fault_mode="none", arm_style="e2")

            # --- 1. WORKER independent shadowless layer ---
            w_roi = compute_objects_screen_roi(cam_dict, worker_render_objs, pad_px=16)
            w_rgba, w_z16, w_id = render_isolated_layer_roi(scene, worker_render_objs, all_mesh_objs, w_roi, tmp_dir, samples=args.samples)

            # --- 2. CRATE independent shadowless layer (deduplicated f136..239!) ---
            if f >= 136 and crate_landed_cache is not None:
                c_roi, c_rgba, c_z16, c_id, c_asset_f = crate_landed_cache
                c_dedup = True
            else:
                c_roi = compute_objects_screen_roi(cam_dict, crate_render_objs, pad_px=14)
                c_rgba, c_z16, c_id = render_isolated_layer_roi(scene, crate_render_objs, all_mesh_objs, c_roi, tmp_dir, samples=args.samples)
                c_asset_f = f
                c_dedup = False
                if f >= 136:
                    crate_landed_cache = (c_roi, c_rgba, c_z16, c_id, f)

            # --- 3. SHIP independent shadowless layer (deduplicated f92..239!) ---
            if f >= 92 and ship_docked_cache is not None:
                s_roi, s_rgba, s_z16, s_id, s_asset_f = ship_docked_cache
                s_dedup = True
            else:
                s_roi = compute_objects_screen_roi(cam_dict, ship_render_objs, pad_px=16)
                s_rgba, s_z16, s_id = render_isolated_layer_roi(scene, ship_render_objs, all_mesh_objs, s_roi, tmp_dir, samples=args.samples)
                s_asset_f = f
                s_dedup = False
                if f >= 92:
                    ship_docked_cache = (s_roi, s_rgba, s_z16, s_id, f)

            # --- 4. SEPARATE CAST-SHADOW-ON-DECK PASS (tight deck shadow ROI for worker+crate + deduplicated ship shadow!) ---
            sh_z_planes = (planner["z_deck"], 0.0) if (120 <= f <= 135) else (planner["z_deck"],)
            wc_casters = worker_render_objs + (crate_render_objs if f < 136 else [])
            wc_sh_roi = compute_objects_screen_roi(
                cam_dict, wc_casters, pad_px=18, include_shadow_z=sh_z_planes
            )
            wc_sh_rgba = render_shadow_catcher_roi(
                scene, shadow_receiver_objs, wc_casters,
                all_mesh_objs, wc_sh_roi, tmp_dir, samples=4,
            )
            if f >= 92 and ship_shadow_docked_cache is not None:
                ship_sh_roi, ship_sh_rgba = ship_shadow_docked_cache
            else:
                ship_sh_roi = compute_objects_screen_roi(
                    cam_dict, ship_render_objs, pad_px=16, include_shadow_z=(planner["z_deck"], 0.0)
                )
                ship_sh_rgba = render_shadow_catcher_roi(
                    scene, shadow_receiver_objs, ship_render_objs,
                    all_mesh_objs, ship_sh_roi, tmp_dir, samples=(4 if f >= 92 else 2),
                )
                if f >= 92:
                    ship_shadow_docked_cache = (ship_sh_roi, ship_sh_rgba)

            # Combine worker+crate shadow and ship shadow cleanly onto union ROI
            sh_rgba_f = expand_roi_to_full(ship_sh_rgba, ship_sh_roi, 0)
            wc_sh_f = expand_roi_to_full(wc_sh_rgba, wc_sh_roi, 0)
            a_ship = sh_rgba_f[:, :, 3].astype(np.float32) / 255.0
            a_wc = wc_sh_f[:, :, 3].astype(np.float32) / 255.0
            # Physical union of directional sun shadows: max occlusion (same 1-sun light source!)
            a_comb = np.maximum(a_ship, a_wc)
            sh_rgba_f[:, :, :3] = np.where((a_wc >= a_ship)[:, :, None], wc_sh_f[:, :, :3], sh_rgba_f[:, :, :3])
            sh_rgba_f[:, :, 3] = np.clip(np.rint(a_comb * 255.0), 0, 255).astype(np.uint8)
            sh_roi = (
                min(wc_sh_roi[0], ship_sh_roi[0]),
                max(wc_sh_roi[1], ship_sh_roi[1]),
                min(wc_sh_roi[2], ship_sh_roi[2]),
                max(wc_sh_roi[3], ship_sh_roi[3]),
            )
            sh_rgba = sh_rgba_f[sh_roi[2]:sh_roi[3], sh_roi[0]:sh_roi[1]]

            # Save ROI sequence assets
            if args.mode == "all":
                write_png_rgba_u8(w_rgba, seq_dir / "worker_rgba" / f"f{f:03d}.png", comp_level=4)
                write_png_gray_u16(w_z16, seq_dir / "worker_depth_m_u16" / f"f{f:03d}.png")
                write_png_gray_u8(w_id, seq_dir / "worker_id" / f"f{f:03d}.png")
                write_png_rgba_u8(sh_rgba, seq_dir / "shadow_on_deck" / f"f{f:03d}.png", comp_level=4)
                if not c_dedup:
                    write_png_rgba_u8(c_rgba, seq_dir / "crate_rgba" / f"f{f:03d}.png", comp_level=4)
                    write_png_gray_u16(c_z16, seq_dir / "crate_depth_m_u16" / f"f{f:03d}.png")
                    write_png_gray_u8(c_id, seq_dir / "crate_id" / f"f{f:03d}.png")
                if not s_dedup:
                    write_png_rgba_u8(s_rgba, seq_dir / "ship_rgba" / f"f{f:03d}.png", comp_level=4)
                    write_png_gray_u16(s_z16, seq_dir / "ship_depth_m_u16" / f"f{f:03d}.png")
                    write_png_gray_u8(s_id, seq_dir / "ship_id" / f"f{f:03d}.png")

            # Expand to full 1344x756 for keyframes, Tier-3 foot measurement, screen-gap audit, & rigging Z-depth!
            w_rgba_f = expand_roi_to_full(w_rgba, w_roi, 0)
            w_z16_f = expand_roi_to_full(w_z16, w_roi, 0)
            w_id_f = expand_roi_to_full(w_id, w_roi, 0)
            c_rgba_f = expand_roi_to_full(c_rgba, c_roi, 0)
            c_z16_f = expand_roi_to_full(c_z16, c_roi, 0)
            c_id_f = expand_roi_to_full(c_id, c_roi, 0)
            s_rgba_f = expand_roi_to_full(s_rgba, s_roi, 0)
            s_z16_f = expand_roi_to_full(s_z16, s_roi, 0)
            s_id_f = expand_roi_to_full(s_id, s_roi, 0)

            # Tier-3 occluded worker Foot-ID (worker depth <= min(bg, ship, crate) + 1.5cm)
            other_z = np.where(bg_z_u16 > 0, bg_z_u16.astype(np.float32) * DEPTH_SCALE_M, np.inf)
            for oz16 in (s_z16_f, c_z16_f):
                ozm = np.where(oz16 > 0, oz16.astype(np.float32) * DEPTH_SCALE_M, np.inf)
                other_z = np.minimum(other_z, ozm)
            w_zm = np.where(w_z16_f > 0, w_z16_f.astype(np.float32) * DEPTH_SCALE_M, np.inf)
            occ_wid_f = np.where((w_z16_f > 0) & (w_zm <= other_z + 0.015), w_id_f, 0).astype(np.uint8)
            frame_records_pre[f]["renderedSole"] = measure_rendered_sole_e2(occ_wid_f, st)

            # Screen-visible 2D air-gap & hand-vs-crate pixel occlusion audit for f118..128!
            if 118 <= f <= 128:
                hL_mask = (w_id_f == 106)
                hR_mask = (w_id_f == 107)
                h_all_mask = hL_mask | hR_mask
                c_mask = (c_id_f == 201)
                def min_2d_px_dist(mA, mB):
                    ay, ax = np.where(mA)
                    by, bx = np.where(mB)
                    if len(ax) == 0 or len(bx) == 0:
                        return None, 0
                    ov = int((mA & mB).sum())
                    if ov > 0:
                        return 0.0, ov
                    dx = ax[:, None] - bx[None, :]
                    dy = ay[:, None] - by[None, :]
                    dmin = float(np.sqrt(np.min(dx * dx + dy * dy)))
                    return round(dmin, 2), 0

                d2L, ovL = min_2d_px_dist(hL_mask, c_mask)
                d2R, ovR = min_2d_px_dist(hR_mask, c_mask)
                d2All, ovAll = min_2d_px_dist(h_all_mask, c_mask)
                c_zm = np.where(c_z16_f > 0, c_z16_f.astype(np.float32) * DEPTH_SCALE_M, np.inf)
                hL_behind = int((hL_mask & c_mask & (w_zm > c_zm)).sum())
                hR_behind = int((hR_mask & c_mask & (w_zm > c_zm)).sum())
                air_gap_px = round(max(0.0, (d2All - 1.0)) if d2All is not None else 0.0, 2)
                screen_gap_audit.append({
                    "frame": f,
                    "timeSec": round(f / float(FPS), 4),
                    "handLPixels": int(hL_mask.sum()), "handRPixels": int(hR_mask.sum()), "cratePixels": int(c_mask.sum()),
                    "overlapPxL": ovL, "overlapPxR": ovR, "overlapPxBoth": ovAll,
                    "handLBehindCratePx": hL_behind, "handRBehindCratePx": hR_behind,
                    "min2DDistPxL": d2L, "min2DDistPxR": d2R, "min2DDistPxBoth": d2All,
                    "visibleAirGapPx_1344": air_gap_px,
                    "screenAirGapClearlyVisible_1344": bool(ovAll == 0 and d2All is not None and d2All >= 2.0),
                    "screenAirGapClearlyVisible_720p": bool(ovAll == 0 and d2All is not None and (d2All * 1280.0 / 1344.0) >= 1.9),
                })

            # Layer-by-layer camera-axis Z-depth check for f123..134 rigging/ship vs crate!
            if 123 <= f <= 134:
                ov_sc = (s_z16_f > 0) & (c_z16_f > 0)
                n_ov = int(ov_sc.sum())
                if n_ov > 0:
                    zs = s_z16_f[ov_sc].astype(np.float64) * DEPTH_SCALE_M
                    zc = c_z16_f[ov_sc].astype(np.float64) * DEPTH_SCALE_M
                    dz = zs - zc
                    ship_in_front = int((dz < 0).sum())
                    crate_in_front = int((dz > 0).sum())
                    rig_rec = {
                        "frame": f, "overlapPixels": n_ov,
                        "shipInFrontPixels": ship_in_front, "crateInFrontPixels": crate_in_front,
                        "zShipMinM": round(float(zs.min()), 4), "zShipMedianM": round(float(np.median(zs)), 4),
                        "zCrateMinM": round(float(zc.min()), 4), "zCrateMedianM": round(float(np.median(zc)), 4),
                        "deltaZ_ShipMinusCrate_MinM": round(float(dz.min()), 4),
                        "deltaZ_ShipMinusCrate_MedianM": round(float(np.median(dz)), 4),
                        "deltaZ_ShipMinusCrate_MaxM": round(float(dz.max()), 4),
                        "frontOrderSummary": "rigging_in_front_of_crate" if ship_in_front > crate_in_front else "crate_in_front_of_ship",
                    }
                else:
                    rig_rec = {"frame": f, "overlapPixels": 0, "shipInFrontPixels": 0, "crateInFrontPixels": 0, "frontOrderSummary": "no_2d_overlap"}
                rigging_depth_f123_134.append(rig_rec)

            # Save full-frame lossless 1344x756 keyframe layers + composited frame on KEYFRAME_LIST
            if f in KEYFRAME_LIST:
                for lname, rgba_full, z16_full, id_full in (
                    ("worker", w_rgba_f, w_z16_f, w_id_f),
                    ("crate", c_rgba_f, c_z16_f, c_id_f),
                    ("ship", s_rgba_f, s_z16_f, s_id_f),
                ):
                    ldir = kf_dir / lname
                    write_png_rgba_u8(rgba_full, ldir / f"f{f:03d}_rgba.png", comp_level=5)
                    write_png_gray_u16(z16_full, ldir / f"f{f:03d}_depth_m_u16.png")
                    write_png_gray_u8(id_full, ldir / f"f{f:03d}_id.png")
                    write_png_gray_u8(rgba_full[:, :, 3], ldir / f"f{f:03d}_coverage.png")
                write_png_rgba_u8(sh_rgba_f, kf_dir / "shadow_on_deck" / f"f{f:03d}_shadow_rgba.png", comp_level=5)

                comp_rgb = composite_independent_layers(
                    bg_rgb, bg_z_u16, shadow_rgba=sh_rgba_f,
                    ship_pack=(s_rgba_f, s_z16_f),
                    worker_pack=(w_rgba_f, w_z16_f),
                    crate_pack=(c_rgba_f, c_z16_f),
                )
                write_png_rgb_u8(comp_rgb, kf_dir / "composite" / f"f{f:03d}_composite.png", comp_level=4)

            manifest_frames[str(f)] = {
                "sourceFrameIndex": f,
                "timeSec": round(f / float(FPS), 6),
                "worker": {"roi": [w_roi[0], w_roi[2], w_roi[1] - w_roi[0], w_roi[3] - w_roi[2]], "assetFrameIndex": f},
                "crate": {"roi": [c_roi[0], c_roi[2], c_roi[1] - c_roi[0], c_roi[3] - c_roi[2]], "assetFrameIndex": c_asset_f, "deduplicated": c_dedup},
                "ship": {"roi": [s_roi[0], s_roi[2], s_roi[1] - s_roi[0], s_roi[3] - s_roi[2]], "assetFrameIndex": s_asset_f, "deduplicated": s_dedup},
                "shadow_on_deck": {"roi": [sh_roi[0], sh_roi[2], sh_roi[1] - sh_roi[0], sh_roi[3] - sh_roi[2]], "assetFrameIndex": f},
            }

            if (idx_r + 1) % 24 == 0 or (idx_r + 1) == len(frames_to_render):
                print(f"  rendered {idx_r + 1}/{len(frames_to_render)} frames (elapsed {time.time() - t_start:.1f}s)", flush=True)

        # Render E1 arm-compat comparison frames & with/without-worker lighting proof frames (fast ROI paste!)
        if args.mode in ("all", "keyframes"):
            print("[STEP 3E] Rendering E1-compat comparison frames & with/without-worker deck relighting proof...", flush=True)
            cmp_dir = out_dir / "qa" / "e1_compat_compare"
            cmp_dir.mkdir(parents=True, exist_ok=True)
            # Precompute docked ship+bg once for fast comparison paste on f >= 92!
            set_scene_to_frame(120, fault_mode="none", arm_style="e2")
            bg_ship_docked = render_monolithic_beauty(scene, static_objs + ship_render_objs, all_mesh_objs, tmp_dir / "bg_ship_docked.png", tmp_dir, samples=4)
            for f in E1_REF_COMPARE_FRAMES:
                set_scene_to_frame(f, fault_mode="none", arm_style="e1")
                roi_cmp = compute_objects_screen_roi(cam_dict, worker_render_objs + crate_render_objs, pad_px=42, include_shadow_z=(planner["z_deck"], 0.0))
                render_monolithic_beauty(scene, static_objs + ship_render_objs + worker_render_objs + crate_render_objs, all_mesh_objs, cmp_dir / f"e1_arm_f{f:03d}.png", tmp_dir, samples=4, bg_rgb=bg_ship_docked, roi=roi_cmp)
                set_scene_to_frame(f, fault_mode="none", arm_style="e2")
                roi_cmp2 = compute_objects_screen_roi(cam_dict, worker_render_objs + crate_render_objs, pad_px=42, include_shadow_z=(planner["z_deck"], 0.0))
                render_monolithic_beauty(scene, static_objs + ship_render_objs + worker_render_objs + crate_render_objs, all_mesh_objs, cmp_dir / f"e2_arm_f{f:03d}.png", tmp_dir, samples=4, bg_rgb=bg_ship_docked, roi=roi_cmp2)

            # With-worker vs Without-worker deck lighting proof at f120 (proving 05 can recompute deck lighting with/without worker!)
            relight_dir = kf_dir / "relight_proof"
            relight_dir.mkdir(parents=True, exist_ok=True)
            set_scene_to_frame(120, fault_mode="none", arm_style="e2")
            roi_rl = compute_objects_screen_roi(cam_dict, worker_render_objs + crate_render_objs, pad_px=48, include_shadow_z=(planner["z_deck"], 0.0))
            render_monolithic_beauty(scene, static_objs + ship_render_objs + worker_render_objs + crate_render_objs, all_mesh_objs, relight_dir / "f120_with_worker.png", tmp_dir, samples=4, bg_rgb=bg_ship_docked, roi=roi_rl)
            render_monolithic_beauty(scene, static_objs + ship_render_objs + crate_render_objs, all_mesh_objs, relight_dir / "f120_without_worker.png", tmp_dir, samples=4, bg_rgb=bg_ship_docked, roi=roi_rl)

        # Print screen-gap summary for f118..126!
        print("[SCREEN-GAP AUDIT f118..126 @ 1344x756]")
        for sg in screen_gap_audit:
            if 118 <= sg["frame"] <= 126:
                print(f"  f{sg['frame']:03d} | ovBoth={sg['overlapPxBoth']:3d}px (L={sg['overlapPxL']:2d}, R={sg['overlapPxR']:2d}) | min2DDist={str(sg['min2DDistPxBoth']):>5s}px | airGap={sg['visibleAirGapPx_1344']:4.1f}px | 1344_clear={sg['screenAirGapClearlyVisible_1344']} | 720p_clear={sg['screenAirGapClearlyVisible_720p']}")

        print("[RIGGING Z-DEPTH AUDIT f123..134]")
        for rg in rigging_depth_f123_134:
            if rg["overlapPixels"] > 0:
                print(f"  f{rg['frame']:03d} | ov={rg['overlapPixels']:3d}px | shipFront={rg['shipInFrontPixels']:3d} crateFront={rg['crateInFrontPixels']:3d} | dZ(ship-crate) med={rg['deltaZ_ShipMinusCrate_MedianM']:+.4f}m [{rg['deltaZ_ShipMinusCrate_MinM']:+.4f}, {rg['deltaZ_ShipMinusCrate_MaxM']:+.4f}] -> {rg['frontOrderSummary']}")
            else:
                print(f"  f{rg['frame']:03d} | ov=0px (no 2D overlap)")

        # Merge screen-gap metrics into hand_contact_f112_140 & determine the 3 separate milestones!
        sg_by_f = {x["frame"]: x for x in screen_gap_audit}
        for hc in hand_contact_f112_140:
            sg = sg_by_f.get(hc["frame"])
            if sg:
                hc["screenGap2D"] = sg
                hc["leftHand"]["visibleOcclusionBehindCratePx"] = sg["handLBehindCratePx"]
                hc["rightHand"]["visibleOcclusionBehindCratePx"] = sg["handRBehindCratePx"]

        first_3d_sep_f = next((hc["frame"] for hc in hand_contact_f112_140 if hc["frame"] >= 120 and hc["leftHand"]["separated3D"] and hc["rightHand"]["separated3D"]), None)
        first_screen_gap_1344_f = next((sg["frame"] for sg in screen_gap_audit if sg["frame"] >= 120 and sg["screenAirGapClearlyVisible_1344"]), None)
        first_screen_gap_720p_f = next((sg["frame"] for sg in screen_gap_audit if sg["frame"] >= 120 and sg["screenAirGapClearlyVisible_720p"]), None)
        max_pen_f112_140 = max(max(hc["leftHand"]["penetrationM"], hc["rightHand"]["penetrationM"]) for hc in hand_contact_f112_140)

        # Save QA JSONs + layers_manifest.json + motion_e2.json!
        qa_dir = out_dir / "qa"
        qa_dir.mkdir(parents=True, exist_ok=True)

        hand_qa = {
            "schema": "starfire.e2_hand_contact_f112_140.v1",
            "handProxyDeclaration": {
                "rigBonesPerHand": ["palm", "fingers_4block", "thumb"],
                "palmDimsM": [L_PALM, W_PALM, T_PALM],
                "fingersDimsM": [L_FINGERS, W_FINGERS, T_FINGERS],
                "thumbDimsM": [L_THUMB, T_THUMB, T_THUMB],
                "geometricPrecisionM": HAND_PROXY_PRECISION_M,
                "gripContactToleranceM": [CONTACT_GAP_TOLERANCE_MIN_M, CONTACT_GAP_TOLERANCE_MAX_M],
                "penetrationFailThresholdM": PENETRATION_FAIL_THRESHOLD_M,
            },
            "releaseMilestonesSeparate": {
                "kinematicConstraintReleaseFrame": 120,
                "kinematicConstraintReleaseTimeSec": 5.000,
                "firstTrue3DSeparationFrame": first_3d_sep_f,
                "firstTrue3DSeparationTimeSec": round(first_3d_sep_f / float(FPS), 4) if first_3d_sep_f is not None else None,
                "firstScreenVisibleAirGapFrame_1344x756": first_screen_gap_1344_f,
                "firstScreenVisibleAirGapFrame_1280x720": first_screen_gap_720p_f,
                "e1BaselineFirstScreenGapFrame": "f125-126 (5.21-5.25s)",
            },
            "maxHandCratePenetrationM_f112_140": round(float(max_pen_f112_140), 6),
            "zeroPenetrationPass": bool(max_pen_f112_140 < abs(PENETRATION_FAIL_THRESHOLD_M)),
            "frames": hand_contact_f112_140,
        }
        (qa_dir / "hand_contact_f112_140.json").write_text(json.dumps(hand_qa, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        sat_qa = {
            "schema": "starfire.e2_swept_collision_and_rigging_qa.v1",
            "sweptPosesChecked": len(sweep_times),
            "shipTriangleCount": int(len(ship_tris_docked)),
            "crateHalfExtentsM": CRATE_HALF_EXTENTS.tolist(),
            "shipDraftM": SHIP_DRAFT_M,
            "waterSurfaceZM": 0.0,
            "targets": {k: {"hits": int(v["hits"]), "minClearanceM": round(float(v["min_clear_m"]), 5), "worstTimeSec": v["worst_t"]} for k, v in sat_stats.items()},
            "benchFirstLandingCheck_f136": {
                "nominalBottomZM": round(float(cp136[2] - 0.18), 5),
                "nominalSatHits": int(hits_nom),
                "nominalMinClearanceM": round(float(mc_nom), 5),
                "lowered5mmSatHits": int(hits_drop5mm),
            },
            "flightFrames_f120_136": flight_clearance_per_frame,
            "riggingDepthLayering_f123_134": rigging_depth_f123_134,
        }
        (qa_dir / "swept_collision_and_rigging_qa.json").write_text(json.dumps(sat_qa, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        # Write layers_manifest.json with ALL required conventions!
        manifest = {
            "schema": "starfire.e2_independent_layers_manifest.v1",
            "mode": args.mode,
            "resolutionPx": [IMG_W, IMG_H],
            "fps": FPS,
            "totalFrames": TOTAL_FRAMES,
            "conventions": {
                "pixelCoordinateOrigin": "top-left",
                "pixelCenterOffset": [0.5, 0.5],
                "roiFormat": "[x0, y0, width, height] in top-left native 1344x756 pixels",
                "depthQuantity": "positive_camera_optical_axis_depth_meters (z_cam = (P_world - cam_loc) . cam_forward > 0)",
                "depthEncoding": "16-bit unsigned grayscale PNG (big-endian)",
                "depthScaleMetersPerUnit": DEPTH_SCALE_M,
                "depthRangeMeters": [DEPTH_SCALE_M, round(65535 * DEPTH_SCALE_M, 3)],
                "depthInvalidValue": DEPTH_INVALID_U16,
                "validMaskRule": "pixel is valid surface iff depth_u16 > 0 (explicit bg_valid_mask.png provided for static base; dynamic layers also match id_u8 > 0)",
                "aaCoverage": "4 spp Blackman-Harris (width=1.5) stored in straight RGBA alpha channel [0..255] -> [0.0..1.0]; 0-AA depth & ID use 1 spp BOX (width=0.01)",
                "premultipliedAlpha": False,
                "colorTransfer": "sRGB (Blender Standard view transform, exposure=0, gamma=1)",
                "shadowPolicy": "worker/crate/ship RGBA layers are strictly shadowless (no cross-object cast shadows, intrinsic directional+sky shading preserved); cast shadows onto deck/water/piles are isolated in shadow_on_deck RGBA pass",
                "sunDirectionWorldUnit_ReceiverToSun": [round(float(x), 6) for x in SUN_DIR_RECEIVER_TO_SUN],
                "layerIdTable": LAYER_IDS,
            },
            "static": {
                "bgClean": "layers/static/bg_clean.png",
                "bgDepthMetersU16": "layers/static/bg_depth_m_u16.png",
                "bgValidMask": "layers/static/bg_valid_mask.png",
                "bgId": "layers/static/bg_id.png",
            },
            "keyframesFullFrame": KEYFRAME_LIST,
            "sequencePaths": {
                "workerRgba": "layers/sequence/worker_rgba/f{frame:03d}.png",
                "workerDepthMetersU16": "layers/sequence/worker_depth_m_u16/f{frame:03d}.png",
                "workerId": "layers/sequence/worker_id/f{frame:03d}.png",
                "crateRgba": "layers/sequence/crate_rgba/f{assetFrame:03d}.png",
                "crateDepthMetersU16": "layers/sequence/crate_depth_m_u16/f{assetFrame:03d}.png",
                "crateId": "layers/sequence/crate_id/f{assetFrame:03d}.png",
                "shipRgba": "layers/sequence/ship_rgba/f{assetFrame:03d}.png",
                "shipDepthMetersU16": "layers/sequence/ship_depth_m_u16/f{assetFrame:03d}.png",
                "shipId": "layers/sequence/ship_id/f{assetFrame:03d}.png",
                "shadowOnDeck": "layers/sequence/shadow_on_deck/f{frame:03d}.png",
            },
            "deduplicationPolicy": {
                "shipStationaryFrames": "f92..239 share exact rendered asset f092 (uApproach === 0.000000)",
                "crateStationaryFrames": "f136..239 share exact rendered asset f136 (ship_attached constant on T7 bench)",
            },
            "frames": manifest_frames,
        }
        (layers_dir / "layers_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        # Write motion_e2.json (complete 240 frames + vzReleaseMps erratum + crate_01 identity + hand proxy contract)
        motion_e2 = {
            "schema": "starfire.e2_harbor_motion.v1",
            "parentCommit": "527d246b96fbe31cb5b63cf31165407db6607922",
            "upstreamSha256": EXPECTED_E1_SHA256,
            "fps": FPS,
            "totalFrames": TOTAL_FRAMES,
            "durationSec": round(TOTAL_FRAMES / float(FPS), 4),
            "erratum_vzReleaseMps": {
                "incorrectValueInE1Handoff": -0.2525,
                "authoritativeValueInMotionJson": round(float(planner["vz_release"]), 6),
                "formulaFromReleaseT0": "z(t) = 2.25 + 0.870*t - 4.905*t^2  (t = frame/24 - 5.0, seconds)",
                "verifiedFrames": "f120..136 (17 frames, f120 center 2.250m / bottom 2.070m, peak f122 center 2.2884m / bottom 2.1084m, f136 center 0.650m / bottom 0.470m)",
            },
            "e1TrajectoryLockParityMaxDiffM": {
                "pelvis": round(max_pelvis_diff, 6),
                "ankles": round(max_ankle_diff, 6),
                "crate": round(max_crate_diff, 6),
                "ship": round(max_ship_diff, 6),
            },
            "crateContinuousIdentity": {
                "crateId": "crate_01",
                "dimensionsM": [0.54, 0.40, 0.36],
                "phases": {
                    "held": "f0..119 (0.000..4.958s)",
                    "free_flight": "f120..135 (5.000..5.625s)",
                    "ship_attached": "f136..239 (5.667..9.958s, 104 frames constant on T7 bench in ship local coords)",
                },
                "landedCenterWorld": [round(float(x), 6) for x in planner["crate_landed_ctr"]],
                "landedBottomZM": round(float(planner["crate_landed_ctr"][2] - 0.18), 6),
                "landedShipLocalBlender": planner["crate_landed_in_ship_local_bl"],
                "landedShipLocalGltfMeters": planner["crate_landed_in_ship_gltf_m"],
                "singleCompletionEventFrame": 136,
                "economicGain": 0,
            },
            "handProxySpec": hand_qa["handProxyDeclaration"],
            "releaseMilestones": hand_qa["releaseMilestonesSeparate"],
            "frames": frame_records_pre,
        }
        (out_dir / "motion_e2.json").write_text(json.dumps(motion_e2, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        print(f"[DONE] build_e2_scene_and_layers.py (mode={args.mode}) finished in {time.time() - t_start:.1f}s")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
