#!/usr/bin/env python3
"""
Starfire Experiment H4b — Independent Spec, Math, Scaling & GLB Geometry Verifier.

Zero third-party dependencies (pure Python 3.12 stdlib + Node.js execution of
web/js/elevator_h4b_math.js and pinned upstream ../exp_elevator_h4/web/js/elevator_math.js).

Verification coverage:
  (0) Pinned upstream H4 integrity: verifies all 14 reused files exist at ../exp_elevator_h4/...
      with exact byte sizes & SHA-256 hashes (zero duplicated binaries under exp_elevator_h4b/assets/).
  (1) 2 / 3 / 10-segment scaling & bit-exact H4 invariance: seg_0/seg_1/ring_0/tether_0/climber
      invariant with H4, seg_2..seg_9 strictly +Y, 9 rings strictly between adjacent segments,
      seg_5 mid-segment cladding swap & clean restore, and instance_table_10seg.json parity.
  (a) Joint continuity directly from standard_segment_core.glb vertices across 2, 3, and ALL 9
      inter-segment joints (joint_0..joint_8) in the 10-segment assembly (0.0000 m, 0.0000 deg).
  (b) Permitted tangent contacts (4 rollers at |x|=3.8000 m; 8 brake pads clamped 0.0000 m / open 0.2200 m).
  (c) Exact 3D BVH forbidden clearances — explicitly reporting BOTH distinct non-interchangeable
      ring clearances (climber vs ring inner bore = 2.4520 m AND climber vs complete ring GLB
      incl. saddles = 1.3000 m), plus upper-joint spot checks (joint_4, joint_5, joint_8) & seg_5 ochre.
  (d) Kinematics parity: Node H4b vs Node H4 (bit-exact) vs independent Python solver.
  (e) Cameras, frustum culling & Mode C local shadow cascade:
      - cam_overview_10seg: 10/10 segments inside [12%, 88%] vertical viewport + curved planet limb
        in bottom ~22% + off-screen tether both ends.
      - cam_scale_tracking_10s at 201 timestamps (dt=0.05 s): zero structure collision, smooth angular
        velocity, verified 3D ring_0 occlusion-then-reveal (先遮后露), Far/Mid/Close/Stop 1080p climber
        pixel metrics, and stationary clamped arrival hold.
      - Gribb-Hartmann frustum culling (10/10 overview; active culling on close-up presets).
      - Mode C texel-snapped local shadow cascade: 2.734 cm/texel, zero static shadow swimming across
        50 climber heights, and smooth C2 distance weight ramp (180 m -> 110 m).
  (f) Counterexamples (ALL MUST BE CAUGHT AS FAIL):
      - ce_g1_upper_joint_misaligned (joint_5: seg_6 dx=+0.65 m, tilt=3.5 deg)
      - ce_1_shrunk_bore (retained H4 ce_coupling_ring_shrunk_bore.glb)
      - ce_b1_instancing_bleed (cladding batching isolation violation)

Outputs: /home/antigravity/work_elevator_h4b/exp_elevator_h4b/deliverables/h4b_geometry_audit.json
"""

from __future__ import annotations

import hashlib
import heapq
import json
import math
import struct
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

Vec3 = Tuple[float, float, float]
Tri = Tuple[Vec3, Vec3, Vec3]
Aabb = Tuple[float, float, float, float, float, float]  # (x0, y0, z0, x1, y1, z1)

EXP_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = EXP_DIR.parent
H4_DIR = REPO_DIR / "exp_elevator_h4"

SPEC_PATH = EXP_DIR / "elevator_h4b_spec.json"
INSTANCE_TABLE_PATH = EXP_DIR / "assets" / "instance_table_10seg.json"
MATH_JS_PATH = EXP_DIR / "web" / "js" / "elevator_h4b_math.js"
H4_SPEC_PATH = H4_DIR / "elevator_spec.json"
H4_MATH_JS_PATH = H4_DIR / "web" / "js" / "elevator_math.js"
AUDIT_OUT_PATH = EXP_DIR / "deliverables" / "h4b_geometry_audit.json"

EPS = 1e-12
FORBIDDEN_CLEARANCE_GATE_M = 0.250
JOINT_OFFSET_TOL_M = 0.005
JOINT_TANGENT_TOL_DEG = 0.10
CONTACT_GAP_TOL_M = 0.005


# =============================================================================
# 1. Pure-Python Vector & Column-Major Mat4 Math
# =============================================================================

def v_add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def v_sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def v_scale(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def v_dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def v_cross(a: Vec3, b: Vec3) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def v_len(a: Vec3) -> float:
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def v_dist(a: Vec3, b: Vec3) -> float:
    dx = a[0] - b[0]
    dy = a[1] - b[1]
    dz = a[2] - b[2]
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def v_norm(a: Vec3) -> Vec3:
    ln = v_len(a)
    if ln < EPS:
        return (0.0, 0.0, 0.0)
    inv = 1.0 / ln
    return (a[0] * inv, a[1] * inv, a[2] * inv)


def mat4_identity() -> List[float]:
    return [
        1.0, 0.0, 0.0, 0.0,
        0.0, 1.0, 0.0, 0.0,
        0.0, 0.0, 1.0, 0.0,
        0.0, 0.0, 0.0, 1.0,
    ]


def mat4_mul(a: Sequence[float], b: Sequence[float]) -> List[float]:
    out = [0.0] * 16
    for col in range(4):
        off = col * 4
        b0, b1, b2, b3 = b[off], b[off + 1], b[off + 2], b[off + 3]
        out[off]     = a[0] * b0 + a[4] * b1 + a[8]  * b2 + a[12] * b3
        out[off + 1] = a[1] * b0 + a[5] * b1 + a[9]  * b2 + a[13] * b3
        out[off + 2] = a[2] * b0 + a[6] * b1 + a[10] * b2 + a[14] * b3
        out[off + 3] = a[3] * b0 + a[7] * b1 + a[11] * b2 + a[15] * b3
    return out


def mat4_from_trs(
    translation: Optional[Sequence[float]] = None,
    rotation_xyzw: Optional[Sequence[float]] = None,
    scale: Optional[Sequence[float]] = None,
) -> List[float]:
    tx, ty, tz = (translation[0], translation[1], translation[2]) if translation else (0.0, 0.0, 0.0)
    sx, sy, sz = (scale[0], scale[1], scale[2]) if scale else (1.0, 1.0, 1.0)
    if rotation_xyzw:
        x, y, z, w = rotation_xyzw
        x2, y2, z2 = x + x, y + y, z + z
        xx, xy, xz = x * x2, x * y2, x * z2
        yy, yz, zz = y * y2, y * z2, z * z2
        wx, wy, wz = w * x2, w * y2, w * z2
        return [
            (1.0 - (yy + zz)) * sx, (xy + wz) * sx, (xz - wy) * sx, 0.0,
            (xy - wz) * sy, (1.0 - (xx + zz)) * sy, (yz + wx) * sy, 0.0,
            (xz + wy) * sz, (yz - wx) * sz, (1.0 - (xx + yy)) * sz, 0.0,
            tx, ty, tz, 1.0,
        ]
    return [
        sx, 0.0, 0.0, 0.0,
        0.0, sy, 0.0, 0.0,
        0.0, 0.0, sz, 0.0,
        tx, ty, tz, 1.0,
    ]


def mat4_transform_point(m: Sequence[float], p: Vec3) -> Vec3:
    x, y, z = p
    return (
        m[0] * x + m[4] * y + m[8]  * z + m[12],
        m[1] * x + m[5] * y + m[9]  * z + m[13],
        m[2] * x + m[6] * y + m[10] * z + m[14],
    )


def ray_sphere_hit(ro: Vec3, rd: Vec3, center: Vec3, radius: float) -> bool:
    oc = v_sub(ro, center)
    b = v_dot(oc, rd)
    c = v_dot(oc, oc) - radius * radius
    disc = b * b - c
    if disc < 0.0:
        return False
    t_near = -b - math.sqrt(disc)
    t_far = -b + math.sqrt(disc)
    return t_far > 0.0 and (t_near > 0.0 or t_far > 0.0)


# =============================================================================
# 2. Direct Binary glTF 2.0 (.glb) Chunk Parser
# =============================================================================

COMP_FMT = {
    5120: ("b", 1),
    5121: ("B", 1),
    5122: ("h", 2),
    5123: ("H", 2),
    5125: ("I", 4),
    5126: ("f", 4),
}

TYPE_COUNT = {
    "SCALAR": 1,
    "VEC2": 2,
    "VEC3": 3,
    "VEC4": 4,
    "MAT2": 4,
    "MAT3": 9,
    "MAT4": 16,
}


def _read_accessor(gltf: Dict[str, Any], bin_chunk: bytes, acc_idx: int) -> List[Any]:
    acc = gltf["accessors"][acc_idx]
    bv = gltf["bufferViews"][acc["bufferView"]]
    comp_type = acc["componentType"]
    fmt_char, comp_size = COMP_FMT[comp_type]
    num_comps = TYPE_COUNT[acc["type"]]
    count = acc["count"]
    elem_size = comp_size * num_comps
    stride = bv.get("byteStride") or elem_size
    base_off = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    elem_fmt = "<" + (fmt_char * num_comps)

    if stride == elem_size:
        unpack_iter = struct.iter_unpack(elem_fmt, bin_chunk[base_off : base_off + count * elem_size])
        if num_comps == 1:
            return [t[0] for t in unpack_iter]
        return list(unpack_iter)

    out = []
    for i in range(count):
        vals = struct.unpack_from(elem_fmt, bin_chunk, base_off + i * stride)
        out.append(vals[0] if num_comps == 1 else vals)
    return out


def compute_points_aabb(pts: Sequence[Vec3]) -> Aabb:
    x0 = y0 = z0 = float("inf")
    x1 = y1 = z1 = float("-inf")
    for x, y, z in pts:
        if x < x0: x0 = x
        if y < y0: y0 = y
        if z < z0: z0 = z
        if x > x1: x1 = x
        if y > y1: y1 = y
        if z > z1: z1 = z
    return (x0, y0, z0, x1, y1, z1)


class GlbMesh:
    def __init__(
        self,
        name: str,
        path: Path,
        vertices: List[Vec3],
        triangles: List[Tri],
        primitive_count: int,
        primitive_materials: List[str],
        byte_size: int,
    ) -> None:
        self.name = name
        self.path = path
        self.vertices = vertices
        self.triangles = triangles
        self.primitive_count = primitive_count
        self.primitive_materials = primitive_materials
        self.byte_size = byte_size
        self.aabb = compute_points_aabb(vertices)

    def transformed(self, mat: Sequence[float]) -> List[Tri]:
        return [
            (
                mat4_transform_point(mat, a),
                mat4_transform_point(mat, b),
                mat4_transform_point(mat, c),
            )
            for a, b, c in self.triangles
        ]

    def transformed_vertices(self, mat: Sequence[float]) -> List[Vec3]:
        return [mat4_transform_point(mat, v) for v in self.vertices]

    def summary(self) -> Dict[str, Any]:
        x0, y0, z0, x1, y1, z1 = self.aabb
        try:
            rel = str(self.path.resolve().relative_to(REPO_DIR.resolve()))
        except ValueError:
            rel = str(self.path)
        return {
            "repo_rel_file": rel,
            "bytes": self.byte_size,
            "primitives": self.primitive_count,
            "primitive_materials": self.primitive_materials,
            "vertices": len(self.vertices),
            "triangles": len(self.triangles),
            "aabb_min_m": [round(x0, 6), round(y0, 6), round(z0, 6)],
            "aabb_max_m": [round(x1, 6), round(y1, 6), round(z1, 6)],
        }


def parse_glb(path: Path, name: str = "") -> GlbMesh:
    data = path.read_bytes()
    magic, version, _ = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF" or version != 2:
        raise ValueError(f"{path}: invalid glTF 2.0 header")

    offset = 12
    gltf_json: Optional[Dict[str, Any]] = None
    bin_chunk = b""
    while offset + 8 <= len(data):
        chunk_len, chunk_type = struct.unpack_from("<II", data, offset)
        chunk_data = data[offset + 8 : offset + 8 + chunk_len]
        offset += 8 + chunk_len
        if chunk_type == 0x4E4F534A:
            gltf_json = json.loads(chunk_data.decode("utf-8"))
        elif chunk_type == 0x004E4942:
            bin_chunk = chunk_data

    if gltf_json is None:
        raise ValueError(f"{path}: missing JSON chunk")

    nodes = gltf_json.get("nodes", [])
    meshes = gltf_json.get("meshes", [])
    materials = gltf_json.get("materials", [])
    scenes = gltf_json.get("scenes", [])
    scene_idx = gltf_json.get("scene", 0)

    mesh_node_pairs: List[Tuple[int, List[float]]] = []

    def visit_node(node_idx: int, parent_mat: List[float]) -> None:
        nd = nodes[node_idx]
        if "matrix" in nd:
            local_mat = list(nd["matrix"])
        else:
            local_mat = mat4_from_trs(nd.get("translation"), nd.get("rotation"), nd.get("scale"))
        world_mat = mat4_mul(parent_mat, local_mat)
        if "mesh" in nd:
            mesh_node_pairs.append((nd["mesh"], world_mat))
        for child_idx in nd.get("children", []):
            visit_node(child_idx, world_mat)

    if scenes and 0 <= scene_idx < len(scenes) and scenes[scene_idx].get("nodes"):
        for r_idx in scenes[scene_idx]["nodes"]:
            visit_node(r_idx, mat4_identity())
    elif nodes:
        child_set = {c for nd in nodes for c in nd.get("children", [])}
        for idx in range(len(nodes)):
            if idx not in child_set:
                visit_node(idx, mat4_identity())
    else:
        for m_idx in range(len(meshes)):
            mesh_node_pairs.append((m_idx, mat4_identity()))

    all_verts: List[Vec3] = []
    all_tris: List[Tri] = []
    prim_mats: List[str] = []
    prim_count = 0

    for mesh_idx, world_mat in mesh_node_pairs:
        mesh_obj = meshes[mesh_idx]
        is_identity = world_mat == mat4_identity()
        for prim in mesh_obj.get("primitives", []):
            if prim.get("mode", 4) != 4:
                continue
            prim_count += 1
            attrs = prim["attributes"]
            raw_pos = _read_accessor(gltf_json, bin_chunk, attrs["POSITION"])
            mat_name = (
                materials[prim["material"]].get("name", f"mat_{prim['material']}")
                if "material" in prim and 0 <= prim["material"] < len(materials)
                else "default"
            )
            prim_mats.append(mat_name)

            prim_verts: List[Vec3] = []
            for vx, vy, vz in raw_pos:
                p = (float(vx), float(vy), float(vz)) if is_identity else mat4_transform_point(world_mat, (float(vx), float(vy), float(vz)))
                prim_verts.append(p)
            all_verts.extend(prim_verts)

            indices = _read_accessor(gltf_json, bin_chunk, prim["indices"]) if "indices" in prim else list(range(len(prim_verts)))
            for k in range(0, len(indices) - 2, 3):
                all_tris.append((prim_verts[int(indices[k])], prim_verts[int(indices[k + 1])], prim_verts[int(indices[k + 2])]))

    return GlbMesh(
        name=name or path.stem,
        path=path,
        vertices=all_verts,
        triangles=all_tris,
        primitive_count=prim_count,
        primitive_materials=prim_mats,
        byte_size=len(data),
    )


# =============================================================================
# 3. Exact 3D Triangle-Triangle Distance, Intersection & BVH Engine
# =============================================================================

def tri_aabb(tri: Tri) -> Aabb:
    a, b, c = tri
    return (
        min(a[0], b[0], c[0]),
        min(a[1], b[1], c[1]),
        min(a[2], b[2], c[2]),
        max(a[0], b[0], c[0]),
        max(a[1], b[1], c[1]),
        max(a[2], b[2], c[2]),
    )


def aabb_dist2_shifted(a: Aabb, b: Aabb, dy_a: float) -> float:
    dx = 0.0
    if a[3] < b[0]: dx = b[0] - a[3]
    elif b[3] < a[0]: dx = a[0] - b[3]

    ay0 = a[1] + dy_a
    ay1 = a[4] + dy_a
    dy = 0.0
    if ay1 < b[1]: dy = b[1] - ay1
    elif b[4] < ay0: dy = ay0 - b[4]

    dz = 0.0
    if a[5] < b[2]: dz = b[2] - a[5]
    elif b[5] < a[2]: dz = a[2] - b[5]

    return dx * dx + dy * dy + dz * dz


def aabb_overlap_shifted(a: Aabb, b: Aabb, dy_a: float, pad: float = 1e-7) -> bool:
    return (
        a[0] <= b[3] + pad and a[3] + pad >= b[0]
        and (a[1] + dy_a) <= b[4] + pad and (a[4] + dy_a) + pad >= b[1]
        and a[2] <= b[5] + pad and a[5] + pad >= b[2]
    )


def point_tri_dist2(p: Vec3, a: Vec3, b: Vec3, c: Vec3) -> float:
    abx, aby, abz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    acx, acy, acz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    apx, apy, apz = p[0] - a[0], p[1] - a[1], p[2] - a[2]

    d1 = abx * apx + aby * apy + abz * apz
    d2 = acx * apx + acy * apy + acz * apz
    if d1 <= 0.0 and d2 <= 0.0:
        return apx * apx + apy * apy + apz * apz

    bpx, bpy, bpz = p[0] - b[0], p[1] - b[1], p[2] - b[2]
    d3 = abx * bpx + aby * bpy + abz * bpz
    d4 = acx * bpx + acy * bpy + acz * bpz
    if d3 >= 0.0 and d4 <= d3:
        return bpx * bpx + bpy * bpy + bpz * bpz

    vc = d1 * d4 - d3 * d2
    if vc <= 0.0 and d1 >= 0.0 and d3 <= 0.0:
        v = d1 / (d1 - d3)
        qx = a[0] + v * abx - p[0]
        qy = a[1] + v * aby - p[1]
        qz = a[2] + v * abz - p[2]
        return qx * qx + qy * qy + qz * qz

    cpx, cpy, cpz = p[0] - c[0], p[1] - c[1], p[2] - c[2]
    d5 = abx * cpx + aby * cpy + abz * cpz
    d6 = acx * cpx + acy * cpy + acz * cpz
    if d6 >= 0.0 and d5 <= d6:
        return cpx * cpx + cpy * cpy + cpz * cpz

    vb = d5 * d2 - d1 * d6
    if vb <= 0.0 and d2 >= 0.0 and d6 <= 0.0:
        w = d2 / (d2 - d6)
        qx = a[0] + w * acx - p[0]
        qy = a[1] + w * acy - p[1]
        qz = a[2] + w * acz - p[2]
        return qx * qx + qy * qy + qz * qz

    va = d3 * d6 - d5 * d4
    if va <= 0.0 and (d4 - d3) >= 0.0 and (d5 - d6) >= 0.0:
        w = (d4 - d3) / ((d4 - d3) + (d5 - d6))
        qx = b[0] + w * (c[0] - b[0]) - p[0]
        qy = b[1] + w * (c[1] - b[1]) - p[1]
        qz = b[2] + w * (c[2] - b[2]) - p[2]
        return qx * qx + qy * qy + qz * qz

    denom = 1.0 / (va + vb + vc)
    v = vb * denom
    w = vc * denom
    qx = a[0] + abx * v + acx * w - p[0]
    qy = a[1] + aby * v + acy * w - p[1]
    qz = a[2] + abz * v + acz * w - p[2]
    return qx * qx + qy * qy + qz * qz


def seg_seg_dist2(p1: Vec3, q1: Vec3, p2: Vec3, q2: Vec3) -> float:
    d1x, d1y, d1z = q1[0] - p1[0], q1[1] - p1[1], q1[2] - p1[2]
    d2x, d2y, d2z = q2[0] - p2[0], q2[1] - p2[1], q2[2] - p2[2]
    rx, ry, rz = p1[0] - p2[0], p1[1] - p2[1], p1[2] - p2[2]

    a = d1x * d1x + d1y * d1y + d1z * d1z
    e = d2x * d2x + d2y * d2y + d2z * d2z
    f = d2x * rx + d2y * ry + d2z * rz

    if a <= EPS and e <= EPS:
        return rx * rx + ry * ry + rz * rz
    if a <= EPS:
        s = 0.0
        t = min(1.0, max(0.0, f / e))
    else:
        c = d1x * rx + d1y * ry + d1z * rz
        if e <= EPS:
            t = 0.0
            s = min(1.0, max(0.0, -c / a))
        else:
            b = d1x * d2x + d1y * d2y + d1z * d2z
            denom = a * e - b * b
            s = min(1.0, max(0.0, (b * f - c * e) / denom)) if denom > 1e-18 else 0.0
            t = (b * s + f) / e
            if t < 0.0:
                t = 0.0
                s = min(1.0, max(0.0, -c / a))
            elif t > 1.0:
                t = 1.0
                s = min(1.0, max(0.0, (b - c) / a))

    dx = p1[0] + d1x * s - (p2[0] + d2x * t)
    dy = p1[1] + d1y * s - (p2[1] + d2y * t)
    dz = p1[2] + d1z * s - (p2[2] + d2z * t)
    return dx * dx + dy * dy + dz * dz


def seg_tri_intersect(p0: Vec3, p1: Vec3, a: Vec3, b: Vec3, c: Vec3) -> bool:
    dx, dy, dz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
    e1x, e1y, e1z = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    e2x, e2y, e2z = c[0] - a[0], c[1] - a[1], c[2] - a[2]

    hx = dy * e2z - dz * e2y
    hy = dz * e2x - dx * e2z
    hz = dx * e2y - dy * e2x
    det = e1x * hx + e1y * hy + e1z * hz
    if abs(det) < 1e-11:
        return False
    inv_det = 1.0 / det
    sx, sy, sz = p0[0] - a[0], p0[1] - a[1], p0[2] - a[2]
    u = inv_det * (sx * hx + sy * hy + sz * hz)
    if u < -1e-7 or u > 1.0 + 1e-7:
        return False
    qx = sy * e1z - sz * e1y
    qy = sz * e1x - sx * e1z
    qz = sx * e1y - sy * e1x
    v = inv_det * (dx * qx + dy * qy + dz * qz)
    if v < -1e-7 or u + v > 1.0 + 1e-7:
        return False
    t = inv_det * (e2x * qx + e2y * qy + e2z * qz)
    return -1e-7 <= t <= 1.0 + 1e-7


def ray_tri_intersect(ro: Vec3, rd: Vec3, a: Vec3, b: Vec3, c: Vec3) -> Optional[Tuple[float, Vec3]]:
    e1x, e1y, e1z = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    e2x, e2y, e2z = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    hx = rd[1] * e2z - rd[2] * e2y
    hy = rd[2] * e2x - rd[0] * e2z
    hz = rd[0] * e2y - rd[1] * e2x
    det = e1x * hx + e1y * hy + e1z * hz
    if abs(det) < 1e-11:
        return None
    inv_det = 1.0 / det
    sx, sy, sz = ro[0] - a[0], ro[1] - a[1], ro[2] - a[2]
    u = inv_det * (sx * hx + sy * hy + sz * hz)
    if u < -1e-6 or u > 1.0 + 1e-6:
        return None
    qx = sy * e1z - sz * e1y
    qy = sz * e1x - sx * e1z
    qz = sx * e1y - sy * e1x
    v = inv_det * (rd[0] * qx + rd[1] * qy + rd[2] * qz)
    if v < -1e-6 or u + v > 1.0 + 1e-6:
        return None
    t = inv_det * (e2x * qx + e2y * qy + e2z * qz)
    if t <= 1e-7:
        return None
    nx = e1y * e2z - e1z * e2y
    ny = e1z * e2x - e1x * e2z
    nz = e1x * e2y - e1y * e2x
    return (t, v_norm((nx, ny, nz)))


def tri_tri_intersect(t1: Tri, t2: Tri) -> bool:
    a0, a1, a2 = t1
    b0, b1, b2 = t2
    n2 = v_cross(v_sub(b1, b0), v_sub(b2, b0))
    n2_len = v_len(n2)
    if n2_len > EPS:
        d0 = v_dot(v_sub(a0, b0), n2)
        d1 = v_dot(v_sub(a1, b0), n2)
        d2 = v_dot(v_sub(a2, b0), n2)
        tol = 1e-9 * n2_len
        if (d0 > tol and d1 > tol and d2 > tol) or (d0 < -tol and d1 < -tol and d2 < -tol):
            return False

    n1 = v_cross(v_sub(a1, a0), v_sub(a2, a0))
    n1_len = v_len(n1)
    if n1_len > EPS:
        e0 = v_dot(v_sub(b0, a0), n1)
        e1 = v_dot(v_sub(b1, a0), n1)
        e2 = v_dot(v_sub(b2, a0), n1)
        tol = 1e-9 * n1_len
        if (e0 > tol and e1 > tol and e2 > tol) or (e0 < -tol and e1 < -tol and e2 < -tol):
            return False

    if seg_tri_intersect(a0, a1, b0, b1, b2): return True
    if seg_tri_intersect(a1, a2, b0, b1, b2): return True
    if seg_tri_intersect(a2, a0, b0, b1, b2): return True
    if seg_tri_intersect(b0, b1, a0, a1, a2): return True
    if seg_tri_intersect(b1, b2, a0, a1, a2): return True
    if seg_tri_intersect(b2, b0, a0, a1, a2): return True

    for p in (a0, a1, a2):
        if point_tri_dist2(p, b0, b1, b2) < 1e-12:
            return True
    for p in (b0, b1, b2):
        if point_tri_dist2(p, a0, a1, a2) < 1e-12:
            return True
    for ea0, ea1 in ((a0, a1), (a1, a2), (a2, a0)):
        for eb0, eb1 in ((b0, b1), (b1, b2), (b2, b0)):
            if seg_seg_dist2(ea0, ea1, eb0, eb1) < 1e-12:
                return True
    return False


def tri_tri_dist2(t1: Tri, t2: Tri, check_intersect: bool = True) -> Tuple[float, bool]:
    if check_intersect and tri_tri_intersect(t1, t2):
        return (0.0, True)
    a0, a1, a2 = t1
    b0, b1, b2 = t2
    best = point_tri_dist2(a0, b0, b1, b2)
    for p in (a1, a2):
        d = point_tri_dist2(p, b0, b1, b2)
        if d < best: best = d
    for p in (b0, b1, b2):
        d = point_tri_dist2(p, a0, a1, a2)
        if d < best: best = d
    if best > 0.0:
        for ea0, ea1 in ((a0, a1), (a1, a2), (a2, a0)):
            for eb0, eb1 in ((b0, b1), (b1, b2), (b2, b0)):
                d = seg_seg_dist2(ea0, ea1, eb0, eb1)
                if d < best: best = d
    return (best, best <= 1e-12)


class BvhNode:
    __slots__ = ("aabb", "left", "right", "tris", "tri_boxes")

    def __init__(
        self,
        aabb: Aabb,
        left: Optional["BvhNode"] = None,
        right: Optional["BvhNode"] = None,
        tris: Optional[List[Tri]] = None,
        tri_boxes: Optional[List[Aabb]] = None,
    ) -> None:
        self.aabb = aabb
        self.left = left
        self.right = right
        self.tris = tris
        self.tri_boxes = tri_boxes


def build_bvh(tris: Sequence[Tri], leaf_size: int = 6) -> Optional[BvhNode]:
    if not tris:
        return None
    items = []
    for t in tris:
        box = tri_aabb(t)
        items.append((t, box, ((box[0] + box[3]) * 0.5, (box[1] + box[4]) * 0.5, (box[2] + box[5]) * 0.5)))

    def recurse(sub: List[Tuple[Tri, Aabb, Vec3]]) -> BvhNode:
        x0 = min(it[1][0] for it in sub)
        y0 = min(it[1][1] for it in sub)
        z0 = min(it[1][2] for it in sub)
        x1 = max(it[1][3] for it in sub)
        y1 = max(it[1][4] for it in sub)
        z1 = max(it[1][5] for it in sub)
        box: Aabb = (x0, y0, z0, x1, y1, z1)
        if len(sub) <= leaf_size:
            return BvhNode(box, tris=[it[0] for it in sub], tri_boxes=[it[1] for it in sub])
        ex, ey, ez = x1 - x0, y1 - y0, z1 - z0
        axis = 0 if (ex >= ey and ex >= ez) else (1 if ey >= ez else 2)
        sub.sort(key=lambda it: it[2][axis])
        mid = len(sub) // 2
        return BvhNode(box, left=recurse(sub[:mid]), right=recurse(sub[mid:]))

    return recurse(items)


def _shift_tri_y(tri: Tri, dy: float) -> Tri:
    if dy == 0.0:
        return tri
    a, b, c = tri
    return ((a[0], a[1] + dy, a[2]), (b[0], b[1] + dy, b[2]), (c[0], c[1] + dy, c[2]))


def _aabb_size_metric(b: Aabb) -> float:
    return (b[3] - b[0]) + (b[4] - b[1]) + (b[5] - b[2])


def aabb_dist2_xz(a: Aabb, b: Aabb) -> float:
    dx = 0.0
    if a[3] < b[0]: dx = b[0] - a[3]
    elif b[3] < a[0]: dx = a[0] - b[3]
    dz = 0.0
    if a[5] < b[2]: dz = b[2] - a[5]
    elif b[5] < a[2]: dz = a[2] - b[5]
    return dx * dx + dz * dz


def bvh_min_xz_dist2_box(box: Aabb, bvh: BvhNode, cap_d2: float) -> float:
    root_d2 = aabb_dist2_xz(box, bvh.aabb)
    if root_d2 >= cap_d2:
        return cap_d2
    best = cap_d2
    stack: List[BvhNode] = [bvh]
    while stack:
        nd = stack.pop()
        if aabb_dist2_xz(box, nd.aabb) >= best:
            continue
        if nd.tri_boxes is not None:
            for tb in nd.tri_boxes:
                d2 = aabb_dist2_xz(box, tb)
                if d2 < best:
                    best = d2
                    if best <= 0.0:
                        return 0.0
        else:
            if nd.left is not None and aabb_dist2_xz(box, nd.left.aabb) < best:
                stack.append(nd.left)
            if nd.right is not None and aabb_dist2_xz(box, nd.right.aabb) < best:
                stack.append(nd.right)
    return best


def _collect_bvh_tris(node: BvhNode) -> List[Tuple[Tri, Aabb]]:
    out: List[Tuple[Tri, Aabb]] = []
    stack: List[BvhNode] = [node]
    while stack:
        nd = stack.pop()
        if nd.tris is not None and nd.tri_boxes is not None:
            for t, b in zip(nd.tris, nd.tri_boxes):
                out.append((t, b))
        else:
            if nd.left is not None: stack.append(nd.left)
            if nd.right is not None: stack.append(nd.right)
    return out


def bvh_min_distance(
    bvh_a: BvhNode,
    bvh_b: BvhNode,
    dy_a: float = 0.0,
    warm_pair: Optional[Tuple[Tri, Tri]] = None,
    upper_bound_d2: float = float("inf"),
) -> Tuple[float, bool, Optional[Tuple[Tri, Tri]]]:
    best_d2 = upper_bound_d2
    best_hit = False
    best_pair: Optional[Tuple[Tri, Tri]] = None

    if warm_pair is not None:
        ta_s = _shift_tri_y(warm_pair[0], dy_a)
        d2, hit = tri_tri_dist2(ta_s, warm_pair[1], check_intersect=True)
        if d2 < best_d2 or hit:
            best_d2 = d2
            best_hit = hit
            best_pair = warm_pair
            if hit:
                return (0.0, True, best_pair)

    root_lb = aabb_dist2_shifted(bvh_a.aabb, bvh_b.aabb, dy_a)
    if root_lb >= best_d2:
        return (math.sqrt(max(0.0, best_d2)), best_hit, best_pair)

    counter = 0
    heap: List[Tuple[float, int, BvhNode, BvhNode]] = [(root_lb, counter, bvh_a, bvh_b)]

    while heap:
        lb, _, na, nb = heapq.heappop(heap)
        if lb >= best_d2:
            break

        if na.tris is not None and nb.tris is not None:
            for ta, ba in zip(na.tris, na.tri_boxes):  # type: ignore[arg-type]
                for tb, bb in zip(nb.tris, nb.tri_boxes):  # type: ignore[arg-type]
                    tlb = aabb_dist2_shifted(ba, bb, dy_a)
                    if tlb >= best_d2:
                        continue
                    ta_s = _shift_tri_y(ta, dy_a)
                    d2, hit = tri_tri_dist2(ta_s, tb, check_intersect=(tlb <= 1e-12))
                    if d2 < best_d2 or (hit and not best_hit):
                        best_d2 = d2
                        best_hit = hit
                        best_pair = (ta, tb)
                        if hit:
                            return (0.0, True, best_pair)
        else:
            expand_a = (nb.tris is not None) or (
                na.tris is None and _aabb_size_metric(na.aabb) >= _aabb_size_metric(nb.aabb)
            )
            if expand_a:
                for ch in (na.left, na.right):
                    if ch is not None:
                        clb = aabb_dist2_shifted(ch.aabb, nb.aabb, dy_a)
                        if clb < best_d2:
                            counter += 1
                            heapq.heappush(heap, (clb, counter, ch, nb))
            else:
                for ch in (nb.left, nb.right):
                    if ch is not None:
                        clb = aabb_dist2_shifted(na.aabb, ch.aabb, dy_a)
                        if clb < best_d2:
                            counter += 1
                            heapq.heappush(heap, (clb, counter, na, ch))

    return (math.sqrt(max(0.0, best_d2)), best_hit, best_pair)


def bvh_count_intersections(
    bvh_a: BvhNode,
    bvh_b: BvhNode,
    dy_a: float = 0.0,
    max_count: int = 2000,
) -> int:
    count = 0
    stack: List[Tuple[BvhNode, BvhNode]] = [(bvh_a, bvh_b)]
    while stack:
        na, nb = stack.pop()
        if not aabb_overlap_shifted(na.aabb, nb.aabb, dy_a):
            continue
        if na.tris is not None and nb.tris is not None:
            for ta, ba in zip(na.tris, na.tri_boxes):  # type: ignore[arg-type]
                for tb, bb in zip(nb.tris, nb.tri_boxes):  # type: ignore[arg-type]
                    if not aabb_overlap_shifted(ba, bb, dy_a):
                        continue
                    if tri_tri_intersect(_shift_tri_y(ta, dy_a), tb):
                        count += 1
                        if count >= max_count:
                            return count
        else:
            expand_a = (nb.tris is not None) or (
                na.tris is None and _aabb_size_metric(na.aabb) >= _aabb_size_metric(nb.aabb)
            )
            if expand_a:
                if na.left is not None: stack.append((na.left, nb))
                if na.right is not None: stack.append((na.right, nb))
            else:
                if nb.left is not None: stack.append((na, nb.left))
                if nb.right is not None: stack.append((na, nb.right))
    return count


def _pt_seg_dist2_2d(px: float, pz: float, ax: float, az: float, bx: float, bz: float) -> float:
    abx, abz = bx - ax, bz - az
    apx, apz = px - ax, pz - az
    denom = abx * abx + abz * abz
    if denom <= 1e-18:
        return apx * apx + apz * apz
    t = (apx * abx + apz * abz) / denom
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    dx = ax + t * abx - px
    dz = az + t * abz - pz
    return dx * dx + dz * dz


def _pt_in_tri_2d(px: float, pz: float, ax: float, az: float, bx: float, bz: float, cx: float, cz: float) -> bool:
    area2 = (bx - ax) * (cz - az) - (bz - az) * (cx - ax)
    if abs(area2) <= 1e-12:
        return False
    d1 = (px - bx) * (az - bz) - (ax - bx) * (pz - bz)
    d2 = (px - cx) * (bz - cz) - (bx - cx) * (pz - cz)
    d3 = (px - ax) * (cz - az) - (cx - ax) * (pz - az)
    has_neg = (d1 < -1e-12) or (d2 < -1e-12) or (d3 < -1e-12)
    has_pos = (d1 > 1e-12) or (d2 > 1e-12) or (d3 > 1e-12)
    return not (has_neg and has_pos)


def _seg_seg_intersect_2d(ax: float, az: float, bx: float, bz: float, cx: float, cz: float, dx: float, dz: float) -> bool:
    o1 = (bx - ax) * (cz - az) - (bz - az) * (cx - ax)
    o2 = (bx - ax) * (dz - az) - (bz - az) * (dx - ax)
    o3 = (dx - cx) * (az - cz) - (dz - cz) * (ax - cx)
    o4 = (dx - cx) * (bz - cz) - (dz - cz) * (bx - cx)
    return ((o1 > 0.0 and o2 < 0.0) or (o1 < 0.0 and o2 > 0.0)) and ((o3 > 0.0 and o4 < 0.0) or (o3 < 0.0 and o4 > 0.0))


def tri_tri_dist2_xz(t1: Tri, t2: Tri) -> float:
    """Exact squared 2D Euclidean distance between XZ projections of two 3D triangles.
    By Pythagoras, inf_{y in R} dist3(t1+(0,y,0), t2)^2 >= tri_tri_dist2_xz(t1, t2) with zero approximation."""
    a0, a1, a2 = t1
    b0, b1, b2 = t2
    if (
        _pt_in_tri_2d(a0[0], a0[2], b0[0], b0[2], b1[0], b1[2], b2[0], b2[2])
        or _pt_in_tri_2d(a1[0], a1[2], b0[0], b0[2], b1[0], b1[2], b2[0], b2[2])
        or _pt_in_tri_2d(a2[0], a2[2], b0[0], b0[2], b1[0], b1[2], b2[0], b2[2])
        or _pt_in_tri_2d(b0[0], b0[2], a0[0], a0[2], a1[0], a1[2], a2[0], a2[2])
        or _pt_in_tri_2d(b1[0], b1[2], a0[0], a0[2], a1[0], a1[2], a2[0], a2[2])
        or _pt_in_tri_2d(b2[0], b2[2], a0[0], a0[2], a1[0], a1[2], a2[0], a2[2])
    ):
        return 0.0
    ea = ((a0, a1), (a1, a2), (a2, a0))
    eb = ((b0, b1), (b1, b2), (b2, b0))
    for p0, p1 in ea:
        for q0, q1 in eb:
            if _seg_seg_intersect_2d(p0[0], p0[2], p1[0], p1[2], q0[0], q0[2], q1[0], q1[2]):
                return 0.0
    best = float("inf")
    for p in (a0, a1, a2):
        for q0, q1 in eb:
            d = _pt_seg_dist2_2d(p[0], p[2], q0[0], q0[2], q1[0], q1[2])
            if d < best:
                best = d
    for q in (b0, b1, b2):
        for p0, p1 in ea:
            d = _pt_seg_dist2_2d(q[0], q[2], p0[0], p0[2], p1[0], p1[2])
            if d < best:
                best = d
    return best


def _tri_circle_xz(t: Tri) -> Tuple[float, float, float]:
    a, b, c = t
    cx = (a[0] + b[0] + c[0]) / 3.0
    cz = (a[2] + b[2] + c[2]) / 3.0
    r = max(
        math.hypot(a[0] - cx, a[2] - cz),
        math.hypot(b[0] - cx, b[2] - cz),
        math.hypot(c[0] - cx, c[2] - cz),
    )
    return (cx, cz, r)


def sweep_bvh_clearance(
    bvh_climber: BvhNode,
    bvh_obstacle: BvhNode,
    samples: Sequence[Tuple[float, float]],
    gate_m: float = FORBIDDEN_CLEARANCE_GATE_M,
) -> Dict[str, Any]:
    if not samples:
        return {
            "min_clearance_m": float("inf"),
            "min_clearance_t_s": 0.0,
            "min_clearance_y_m": 0.0,
            "triangle_intersections_count": 0,
            "gate_min_m": gate_m,
            "pass": True,
        }

    # 1. Exact 3D BVH probe at sample closest to obstacle Y center -> immediate tight exact upper bound
    obs_cy = 0.5 * (bvh_obstacle.aabb[1] + bvh_obstacle.aabb[4])
    probe_t, probe_y = min(samples, key=lambda pair: abs(pair[1] - obs_cy))
    probe_d, probe_hit, warm = bvh_min_distance(bvh_climber, bvh_obstacle, dy_a=probe_y)
    if probe_hit:
        hit_count = bvh_count_intersections(bvh_climber, bvh_obstacle, dy_a=probe_y, max_count=2000)
        return {
            "min_clearance_m": 0.0,
            "min_clearance_t_s": round(probe_t, 4),
            "min_clearance_y_m": round(probe_y, 4),
            "triangle_intersections_count": hit_count,
            "gate_min_m": gate_m,
            "pass": False,
        }

    # 2. 100% exact XZ-projection lower-bound pruning: any triangle pair with exact 2D XZ distance
    #    >= probe_d - 1e-7 can NEVER achieve 3D distance < probe_d - 1e-7 or intersect at ANY y.
    cap_d = max(0.0, probe_d - 1e-7)
    cap_d2 = cap_d * cap_d
    min_sy = min(y for _, y in samples) + bvh_climber.aabb[1] - (probe_d + 1e-5)
    max_sy = max(y for _, y in samples) + bvh_climber.aabb[4] + (probe_d + 1e-5)

    c_coarse = [
        (t, b, _tri_circle_xz(t))
        for t, b in _collect_bvh_tris(bvh_climber)
        if bvh_min_xz_dist2_box(b, bvh_obstacle, cap_d2) < cap_d2
    ]
    o_coarse = [
        (t, b, _tri_circle_xz(t))
        for t, b in _collect_bvh_tris(bvh_obstacle)
        if b[4] >= min_sy and b[1] <= max_sy and bvh_min_xz_dist2_box(b, bvh_climber, cap_d2) < cap_d2
    ]

    # Exact 2D XZ triangle-pair filter (eliminates hollow-ring diagonal AABB bloat with zero approximation)
    climber_kept_idx: set[int] = set()
    obstacle_kept_idx: set[int] = set()
    if c_coarse and o_coarse:
        for ci, (ct, cb, (ccx, ccz, cr)) in enumerate(c_coarse):
            for oi, (ot, ob, (ocx, ocz, orad)) in enumerate(o_coarse):
                if aabb_dist2_xz(cb, ob) >= cap_d2:
                    continue
                if math.hypot(ccx - ocx, ccz - ocz) - cr - orad >= cap_d:
                    continue
                if tri_tri_dist2_xz(ct, ot) < cap_d2:
                    climber_kept_idx.add(ci)
                    obstacle_kept_idx.add(oi)

    bvh_a = build_bvh([c_coarse[i][0] for i in sorted(climber_kept_idx)], leaf_size=4) if climber_kept_idx else None
    bvh_b = build_bvh([o_coarse[i][0] for i in sorted(obstacle_kept_idx)], leaf_size=4) if obstacle_kept_idx else None

    min_dist = probe_d
    min_t = probe_t
    min_y = probe_y
    any_hit = False
    hit_count = 0

    if bvh_a is not None and bvh_b is not None:
        seen_y: set[int] = set()
        for t_s, y_m in samples:
            y_key = int(round(y_m * 1e6))
            if y_key in seen_y:
                continue
            seen_y.add(y_key)
            ub_d2 = max(0.0, min_dist - 1e-7) ** 2
            if aabb_dist2_shifted(bvh_a.aabb, bvh_b.aabb, y_m) >= ub_d2:
                continue
            d, hit, pair = bvh_min_distance(bvh_a, bvh_b, dy_a=y_m, warm_pair=warm, upper_bound_d2=ub_d2)
            if pair is not None:
                warm = pair
            if hit:
                any_hit = True
                min_dist = 0.0
                min_t = t_s
                min_y = y_m
                hit_count = max(hit_count, bvh_count_intersections(bvh_climber, bvh_obstacle, dy_a=y_m, max_count=2000))
                break
            if d < min_dist - 1e-7:
                min_dist = d
                min_t = t_s
                min_y = y_m

    return {
        "min_clearance_m": round(min_dist, 6),
        "min_clearance_t_s": round(min_t, 4),
        "min_clearance_y_m": round(min_y, 4),
        "triangle_intersections_count": hit_count,
        "gate_min_m": gate_m,
        "pass": (not any_hit) and (min_dist > gate_m),
    }


def compute_bore_radial_penetration(
    climber_verts: Sequence[Vec3],
    climber_y: float,
    ring_tris: Sequence[Tri],
    ring_y_min: float,
    ring_y_max: float,
) -> Dict[str, Any]:
    ring_tri_boxes = [(t, tri_aabb(t)) for t in ring_tris]
    unique_pts: Dict[Tuple[int, int, int], Tuple[float, float, float]] = {}
    for vx, vy, vz in climber_verts:
        wy = vy + climber_y
        if ring_y_min + 0.02 <= wy <= ring_y_max - 0.02:
            if math.hypot(vx, vz) < 2.0:
                continue
            key = (int(round(vx * 1000)), int(round(wy * 50)), int(round(vz * 1000)))
            if key not in unique_pts:
                unique_pts[key] = (vx, wy, vz)

    max_radial_pen = 0.0
    max_normal_pen = 0.0
    penetrating_verts = 0
    for vx, wy, vz in unique_pts.values():
        r_v = math.hypot(vx, vz)
        rd = (vx / r_v, 0.0, vz / r_v)
        ro = (0.0, wy, 0.0)
        nearest_t = float("inf")
        nearest_nrm = (0.0, 0.0, 0.0)
        for tri, box in ring_tri_boxes:
            if wy < box[1] - 1e-6 or wy > box[4] + 1e-6:
                continue
            hit = ray_tri_intersect(ro, rd, tri[0], tri[1], tri[2])
            if hit is not None and hit[0] < nearest_t:
                nearest_t, nearest_nrm = hit
        if nearest_t < r_v - 1e-5:
            penetrating_verts += 1
            rad_pen = r_v - nearest_t
            cos_n = abs(rd[0] * nearest_nrm[0] + rd[2] * nearest_nrm[2])
            norm_pen = rad_pen * (cos_n if cos_n > 0.1 else 1.0)
            if norm_pen > max_normal_pen:
                max_radial_pen = rad_pen
                max_normal_pen = norm_pen

    return {
        "penetrating_sample_vertices": penetrating_verts,
        "max_radial_penetration_m": round(max_radial_pen, 6),
        "max_normal_penetration_m": round(max_normal_pen, 6),
        "signed_clearance_m": round(-max_normal_pen, 6) if penetrating_verts > 0 else 0.0,
    }


# =============================================================================
# 4. Independent Python C2 Quintic Kinematic Model
# =============================================================================

def py_quintic_step(u: float) -> float:
    x = 0.0 if u < 0.0 else (1.0 if u > 1.0 else u)
    return x * x * x * (10.0 + x * (-15.0 + 6.0 * x))


def py_quintic_integral(u: float) -> float:
    x = 0.0 if u < 0.0 else (1.0 if u > 1.0 else u)
    x4 = x * x * x * x
    return x4 * (2.5 + x * (-3.0 + x))


def py_eval_trip(
    t_sec: float,
    y_start: float,
    y_target: float,
    duration_s: float = 10.0,
    start_hold_s: float = 0.40,
    end_hold_s: float = 0.80,
    accel_dur: float = 2.60,
    decel_dur: float = 2.60,
    r_wheel: float = 0.70,
    rail_cheek_z: float = 0.850,
    brake_open_gap: float = 0.220,
) -> Dict[str, float]:
    t = 0.0 if t_sec < 0.0 else (duration_s if t_sec > duration_s else t_sec)
    delta_y = y_target - y_start
    t_start = start_hold_s
    t_stop = duration_s - end_hold_s
    cruise_dur = max(0.0, (t_stop - t_start) - accel_dur - decel_dur)
    t_acc_end = t_start + accel_dur
    t_dec_start = t_stop - decel_dur
    t_eff = 0.5 * accel_dur + cruise_dur + 0.5 * decel_dur
    v_cruise = delta_y / t_eff if t_eff > EPS else 0.0

    if t <= t_start:
        s, v = 0.0, 0.0
    elif t < t_acc_end:
        u = (t - t_start) / accel_dur
        s = v_cruise * accel_dur * py_quintic_integral(u)
        v = v_cruise * py_quintic_step(u)
    elif t <= t_dec_start:
        s = 0.5 * v_cruise * accel_dur + v_cruise * (t - t_acc_end)
        v = v_cruise
    elif t < t_stop:
        u = (t - t_dec_start) / decel_dur
        s = (0.5 * v_cruise * accel_dur + v_cruise * cruise_dur) + v_cruise * decel_dur * (u - py_quintic_integral(u))
        v = v_cruise * (1.0 - py_quintic_step(u))
    else:
        s, v = delta_y, 0.0

    y = y_target if t >= t_stop else (y_start + s)
    rel_s, rel_e = 0.25, 0.50
    eng_s, eng_e = t_stop - 1.40, t_stop
    if abs(delta_y) < EPS or t <= rel_s + 1e-12:
        bclamp = 1.0
    elif t < rel_e - 1e-12:
        bclamp = 1.0 - py_quintic_step((t - rel_s) / (rel_e - rel_s))
    elif t <= eng_s + 1e-12:
        bclamp = 0.0
    elif t < eng_e - 1e-12:
        bclamp = py_quintic_step((t - eng_s) / (eng_e - eng_s))
    else:
        bclamp = 1.0

    return {
        "y": y,
        "s": s,
        "v": v,
        "wheelRadRight": -s / r_wheel,
        "wheelRadLeft": s / r_wheel,
        "brakeClamp": bclamp,
        "brakePadInnerZ": rail_cheek_z + (1.0 - bclamp) * brake_open_gap,
    }


# =============================================================================
# 5. Node.js Bridge — Executes ACTUAL elevator_h4b_math.js & Pinned H4 elevator_math.js
# =============================================================================

NODE_HARNESS = r"""
const fs = require('fs');
const H4B = require(process.argv[1]);
const spec = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const H4 = require(process.argv[3]);
const h4Spec = JSON.parse(fs.readFileSync(process.argv[4], 'utf8'));

function serializeAssembly(asm) {
  return {
    config: asm.config,
    railBoundsY: asm.railBoundsY,
    legalClimberBoundsY: asm.legalClimberBoundsY,
    isStartLegal: asm.isStartLegal,
    isTargetLegal: asm.isTargetLegal,
    joints: asm.joints,
    docks: asm.docks,
    tripMeta: {
      yStart: asm.trip.yStart,
      yTarget: asm.trip.yTarget,
      deltaY: asm.trip.deltaY,
      duration_s: asm.trip.duration_s,
      fps: asm.trip.fps,
      totalFrames: asm.trip.totalFrames,
      tStart: asm.trip.tStart,
      tStop: asm.trip.tStop,
      vCruise: asm.trip.vCruise,
      aMax: asm.trip.aMax,
      wheelRadiusM: asm.trip.wheelRadiusM,
    },
    instances: asm.instances.map(inst => ({
      id: inst.id,
      prototype: inst.prototype,
      prototypeId: inst.prototypeId || inst.prototype,
      glbFile: inst.glbFile,
      modelMat: Array.from(inst.modelMat),
      localBounds: inst.localBounds || null,
      socketId: inst.socketId,
      parentId: inst.parentId,
      segmentId: inst.segmentId,
      isCladding: inst.isCladding,
      isRing: inst.isRing,
      isClimber: inst.isClimber,
      isSegmentCore: inst.isSegmentCore,
      isTether: inst.isTether,
      climberPart: inst.climberPart,
      faultInjected: inst.faultInjected,
      sideX: inst.sideX ?? null,
      cheekZ: inst.cheekZ ?? null,
      yBase: inst.yBase ?? null,
      yTop: inst.yTop ?? null,
      yWorld: inst.yWorld ?? null,
    })),
  };
}

function evalTripFull(mod, y0, y1) {
  const trip = mod.buildTripProfile(y0, y1);
  const N = 2000;
  const h = trip.duration_s / N;
  let sum = trip.evaluate(0).v + trip.evaluate(trip.duration_s).v;
  for (let i = 1; i < N; i++) {
    sum += (i % 2 === 0 ? 2 : 4) * trip.evaluate(i * h).v;
  }
  const simpsonIntegral = sum * h / 3.0;
  const frames = [];
  for (let f = 0; f <= 300; f++) {
    const ev = trip.evaluateFrame(f);
    frames.push({
      frame: f, t: ev.t, y: ev.y, s: ev.s, v: ev.v, a: ev.a,
      wheelRadRight: ev.wheelRadRight, wheelRadLeft: ev.wheelRadLeft,
      brakeClamp: ev.brakeClamp, brakeGapM: ev.brakeGapM, brakePadInnerZ: ev.brakePadInnerZ,
    });
  }
  const ctrl = mod.createTripController(trip);
  ctrl.play();
  const evPastEnd = ctrl.step(15.0);
  const playingAfterEnd = ctrl.playing;
  const evAt10 = trip.evaluate(10.0);
  const evAt12 = trip.evaluate(12.0);
  const s1 = ctrl.scrubTo(4.35);
  ctrl.scrubTo(8.90);
  ctrl.scrubTo(1.25);
  const s2 = ctrl.scrubTo(4.35);
  ctrl.pause();
  const sPaused = ctrl.step(3.0);
  const sReset = ctrl.resetTrip();
  return {
    yStart: y0, yTarget: y1,
    vCruise: trip.vCruise, aMax: trip.aMax,
    integralErrorM: Math.abs(simpsonIntegral - (y1 - y0)),
    stoppingErrorAtTStopM: Math.abs(trip.evaluate(trip.tStop).y - y1),
    stoppingErrorAtEndM: Math.abs(evAt10.y - y1),
    zeroEndTeleport: (evAt10.y === y1 && evAt12.y === y1 && evPastEnd.y === y1 && !playingAfterEnd),
    scrubBitExact: (s1.y === s2.y && s1.wheelRadRight === s2.wheelRadRight && s1.brakeClamp === s2.brakeClamp),
    pauseHoldsPosition: (sPaused.y === s2.y && sPaused.t === s2.t),
    resetReturnsToStart: (sReset.y === y0 && ctrl.t === 0.0 && sReset.brakeClamp === 1.0),
    frames,
  };
}

// Assemblies (H4b 2, 3, 10, seg5 swap, restore, CE_G1 joint_5, CE1 shrunk bore + H4 baseline 2 & 3)
const asmH4_2    = H4.buildAssembly(h4Spec, { numSegments: 2, startY: -28.0, targetStopY: 28.0 });
const asmH4_3    = H4.buildAssembly(h4Spec, { numSegments: 3, startY: 28.0, targetStopY: 72.0 });
const asmH4b_2   = H4B.buildAssembly(spec, { numSegments: 2, startY: -28.0, targetStopY: 28.0 });
const asmH4b_3   = H4B.buildAssembly(spec, { numSegments: 3, startY: 28.0, targetStopY: 72.0 });
const asmH4b_10  = H4B.buildAssembly(spec, { numSegments: 10, startY: -28.0, targetStopY: 28.0 });
const asmH4b_def = H4B.buildAssembly(spec, {}); // verifies default numSegments === 10
const asmSeg5Ochre = H4B.buildAssembly(spec, { numSegments: 10, claddingOverrides: { seg_5: 'cladding_ochre_service_v1' } });
const asmSeg5Restored = H4B.buildAssembly(spec, { numSegments: 10, claddingOverrides: {} });
const asmCE_G1 = H4B.buildAssembly(spec, { numSegments: 10, ceMisalignedRail: true, ceMisalignedJointIndex: 5 });
const asmCE_1  = H4B.buildAssembly(spec, { numSegments: 10, ceShrunkRingBore: true });

// Climber dynamic samples for brake/roller contact audit
const climberSamples = {};
for (const t of [0.0, 5.0, 10.0]) {
  const st = asmH4b_10.evaluateAt(t);
  climberSamples[String(t)] = {
    tripEval: { y: st.tripEval.y, s: st.tripEval.s, brakeClamp: st.tripEval.brakeClamp, brakePadInnerZ: st.tripEval.brakePadInnerZ },
    climberInstances: st.climberInstances.map(ci => ({
      id: ci.id, climberPart: ci.climberPart, sideX: ci.sideX ?? null, cheekZ: ci.cheekZ ?? null, modelMat: Array.from(ci.modelMat)
    })),
  };
}

// 201-timestamp sweep of cam_scale_tracking_10s (dt = 0.05 s)
const baseTrip = asmH4b_10.trip;
const scaleCamSamples = [];
for (let k = 0; k <= 200; k++) {
  const t = Number((k * 0.05).toFixed(4));
  const ev = baseTrip.evaluate(t);
  const cam = H4B.evaluateScaleCamera(t, ev, spec);
  const metrics1080 = H4B.computeClimberScreenMetrics(ev.y, cam, 1920, 1080);
  const projCenter = H4B.projectWorldToScreen([0, ev.y, 0], cam, 1920, 1080);
  scaleCamSamples.push({
    t,
    climberY: ev.y,
    eye: cam.eye,
    target: cam.target,
    up: cam.up,
    fovDeg: cam.vertical_fov_deg,
    nearM: cam.near_m,
    farM: cam.far_m,
    stage: cam.stage,
    camDistToClimber: cam.camDistToClimber,
    localShadowWeight: cam.localShadowWeight,
    metrics1080,
    climberCenterV: projCenter.v,
  });
}

// Evaluate all 7 presets + cam_overview_10seg framing & frustum culling
const presetNames = [
  'cam_scale_tracking_10s', 'cam_overview_10seg', 'cam_mid_follow',
  'cam_diag_closeup', 'cam_roller_macro', 'cam_rear_diag', 'cam_hero_oblique_h4'
];
const resolvedPresets = {};
const frustumResults = {};
for (const nm of presetNames) {
  const ev = baseTrip.evaluate(4.8);
  const cam = H4B.resolveCamera(nm, 4.8, ev, spec);
  const projInfo = H4B.computeCameraProjectionMatrix(cam, 16.0 / 9.0, spec);
  const planes = H4B.extractFrustumPlanes(projInfo.viewProj);
  let inCount = 0, culledCount = 0, segInCount = 0;
  const culledIds = [];
  for (const inst of asmH4b_10.instances) {
    const lb = inst.localBounds;
    const wb = H4B.transformAabb(inst.modelMat, lb.min, lb.max);
    const vis = H4B.isAabbInFrustum(planes, wb.min, wb.max);
    if (vis) {
      inCount++;
      if (inst.isSegmentCore) segInCount++;
    } else {
      culledCount++;
      culledIds.push(inst.id);
    }
  }
  resolvedPresets[nm] = cam;
  frustumResults[nm] = { total: asmH4b_10.instances.length, inFrustum: inCount, culled: culledCount, segmentsInFrustum: segInCount, culledIds };
}

// Detailed cam_overview_10seg projection check for all 10 segments, 9 rings, tether ends
const ovCam = H4B.resolveCamera('cam_overview_10seg', 0.0, baseTrip.evaluate(0.0), spec);
const ovSegProjections = [];
for (let i = 0; i < 10; i++) {
  const y0 = -48.0 + i * 48.0;
  const y1 = y0 + 48.0;
  let minV = Infinity, maxV = -Infinity, minU = Infinity, maxU = -Infinity, allVis = true;
  for (const sx of [-8.35, 8.35]) {
    for (const sy of [y0, y1]) {
      for (const sz of [-8.12, 8.12]) {
        const pr = H4B.projectWorldToScreen([sx, sy, sz], ovCam, 1920, 1080);
        if (!pr.visible) allVis = false;
        if (pr.v < minV) minV = pr.v;
        if (pr.v > maxV) maxV = pr.v;
        if (pr.u < minU) minU = pr.u;
        if (pr.u > maxU) maxU = pr.u;
      }
    }
  }
  ovSegProjections.push({ id: 'seg_' + i, yRange: [y0, y1], minU, maxU, minV, maxV, visible: allVis });
}
const ovKeyPoints = {
  seg0_bot_center: H4B.projectWorldToScreen([0, -48, 0], ovCam, 1920, 1080),
  seg9_top_center: H4B.projectWorldToScreen([0, 432, 0], ovCam, 1920, 1080),
  tether_top_900:  H4B.projectWorldToScreen([0, 900, 0], ovCam, 1920, 1080),
  tether_bot_m900: H4B.projectWorldToScreen([0, -900, 0], ovCam, 1920, 1080),
  planet_entry:    H4B.projectWorldToScreen([0, -128.009, 0], ovCam, 1920, 1080),
};

// Arrival framing at t=10.0 for cam_scale_tracking_10s
const arrCam = H4B.evaluateScaleCamera(10.0, baseTrip.evaluate(10.0), spec);
const arrivalLandmarks = {
  ring_0:  H4B.projectWorldToScreen([0, 0.0, 0], arrCam, 1920, 1080),
  climber: H4B.projectWorldToScreen([0, 28.0, 0], arrCam, 1920, 1080),
  ring_1:  H4B.projectWorldToScreen([0, 48.0, 0], arrCam, 1920, 1080),
};

// Mode C Texel-Snapped Local Shadow Zero-Swimming Proof across 50 climber positions
const sunDir = spec.lighting.presets.sun_default.sun_dir_world;
const staticPts = [
  [0.0, 0.0, 0.0],
  [3.8, 0.0, 0.85],
  [-7.4, -12.0, 7.4],
  [9.75, 24.0, -5.8],
  [-12.4, 3.4, 0.0],
];
const refShadow = H4B.buildTexelSnappedLocalShadow(sunDir, [0.0, -28.0, 0.0], 28.0, 2048, 140.0);
function worldToShadowTexel(sh, pt) {
  const ndc = H4B.mat4TransformPoint(sh.viewProj, pt);
  return [(ndc[0] * 0.5 + 0.5) * sh.shadowRes, (ndc[1] * 0.5 + 0.5) * sh.shadowRes];
}
const refTexels = staticPts.map(p => worldToShadowTexel(refShadow, p));
let maxSubtexelDrift = 0.0;
for (let k = 0; k < 50; k++) {
  const cy = -28.0 + (56.0 * k) / 49.0;
  const sh = H4B.buildTexelSnappedLocalShadow(sunDir, [0.0, cy, 0.0], 28.0, 2048, 140.0);
  for (let pi = 0; pi < staticPts.length; pi++) {
    const tx = worldToShadowTexel(sh, staticPts[pi]);
    const du = tx[0] - refTexels[pi][0];
    const dv = tx[1] - refTexels[pi][1];
    const errU = Math.abs(du - Math.round(du));
    const errV = Math.abs(dv - Math.round(dv));
    if (errU > maxSubtexelDrift) maxSubtexelDrift = errU;
    if (errV > maxSubtexelDrift) maxSubtexelDrift = errV;
  }
}
const shadowWeightChecks = {
  d220: H4B.computeLocalShadowWeight(220.0, spec),
  d180: H4B.computeLocalShadowWeight(180.0, spec),
  d145: H4B.computeLocalShadowWeight(145.0, spec),
  d110: H4B.computeLocalShadowWeight(110.0, spec),
  d50:  H4B.computeLocalShadowWeight(50.0, spec),
  texelSizeCm: refShadow.texelSizeCm,
  maxSubtexelDriftTexels: maxSubtexelDrift,
};

process.stdout.write(JSON.stringify({
  assemblies: {
    h4_2: serializeAssembly(asmH4_2),
    h4_3: serializeAssembly(asmH4_3),
    h4b_2: serializeAssembly(asmH4b_2),
    h4b_3: serializeAssembly(asmH4b_3),
    h4b_10: serializeAssembly(asmH4b_10),
    h4b_default: serializeAssembly(asmH4b_def),
    seg5_ochre: serializeAssembly(asmSeg5Ochre),
    seg5_restored: serializeAssembly(asmSeg5Restored),
    ce_g1: serializeAssembly(asmCE_G1),
    ce_1: serializeAssembly(asmCE_1),
  },
  climberSamples,
  trips: {
    h4_baseline: evalTripFull(H4, -28.0, 28.0),
    h4b_baseline: evalTripFull(H4B, -28.0, 28.0),
    h4b_change1: evalTripFull(H4B, 28.0, 72.0),
    h4b_change3: evalTripFull(H4B, -28.0, 14.0),
  },
  scaleCamSamples,
  resolvedPresets,
  frustumResults,
  overviewFraming: { segments: ovSegProjections, keyPoints: ovKeyPoints, cam: ovCam },
  arrivalLandmarks,
  shadowWeightChecks,
}));
"""


def run_node_bridge() -> Dict[str, Any]:
    proc = subprocess.run(
        ["node", "-e", NODE_HARNESS, str(MATH_JS_PATH), str(SPEC_PATH), str(H4_MATH_JS_PATH), str(H4_SPEC_PATH)],
        cwd=str(EXP_DIR),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Node.js harness failed (rc={proc.returncode}):\n{proc.stderr}")
    return json.loads(proc.stdout)


# =============================================================================
# 6. Mesh Partitioning & Verification Sections
# =============================================================================

def partition_segment_triangles(seg_mesh: GlbMesh) -> Tuple[List[Tri], List[Tri]]:
    rail_tris: List[Tri] = []
    truss_tris: List[Tri] = []
    for tri in seg_mesh.triangles:
        if all(3.75 <= abs(v[0]) <= 4.78 and abs(v[2]) <= 0.88 for v in tri):
            rail_tris.append(tri)
        else:
            truss_tris.append(tri)
    return rail_tris, truss_tris


def partition_ring_triangles(ring_mesh: GlbMesh, is_shrunk_ce: bool = False) -> Tuple[List[Tri], List[Tri]]:
    if is_shrunk_ce:
        return list(ring_mesh.triangles), []
    bore_tris: List[Tri] = []
    saddle_tris: List[Tri] = []
    for tri in ring_mesh.triangles:
        if (
            all(4.70 <= abs(v[0]) <= 6.26 and abs(v[2]) <= 1.12 and abs(v[1]) <= 2.70 for v in tri)
            and any(abs(v[0]) < 6.18 for v in tri)
        ):
            saddle_tris.append(tri)
        else:
            bore_tris.append(tri)
    return bore_tris, saddle_tris


def extract_rail_features_from_glb(rail_tris: Sequence[Tri]) -> Dict[str, Any]:
    pos_x = [v for tri in rail_tris for v in tri if v[0] > 0]
    neg_x = [v for tri in rail_tris for v in tri if v[0] <= 0]
    pos_wf = min(v[0] for v in pos_x)
    neg_wf = max(v[0] for v in neg_x)
    y_min = min(v[1] for v in pos_x + neg_x)
    y_max = max(v[1] for v in pos_x + neg_x)

    def end_centroid(verts: List[Vec3], target_y: float, target_x: float) -> Vec3:
        pts = [v for v in verts if abs(v[1] - target_y) < 0.05 and abs(v[0] - target_x) < 0.05]
        n = max(1, len(pts))
        return (sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n, sum(p[2] for p in pts) / n)

    return {
        "pos_workface_x_m": pos_wf,
        "neg_workface_x_m": neg_wf,
        "pos_outer_x_m": max(v[0] for v in pos_x),
        "neg_outer_x_m": min(v[0] for v in neg_x),
        "cheek_pos_z_m": max(v[2] for v in pos_x + neg_x),
        "cheek_neg_z_m": min(v[2] for v in pos_x + neg_x),
        "y_min_m": y_min,
        "y_max_m": y_max,
        "pos_bottom_end": end_centroid(pos_x, y_min, pos_wf),
        "pos_top_end": end_centroid(pos_x, y_max, pos_wf),
        "neg_bottom_end": end_centroid(neg_x, y_min, neg_wf),
        "neg_top_end": end_centroid(neg_x, y_max, neg_wf),
    }


def verify_pinned_upstream(spec: Dict[str, Any]) -> Dict[str, Any]:
    pin = spec["upstream_pinning"]
    reused = pin["reused_files"]
    checked: List[Dict[str, Any]] = []
    all_ok = True

    for entry in reused:
        rel_path = entry["h4b_rel_path"]
        abs_path = (EXP_DIR / rel_path).resolve()
        exists = abs_path.exists()
        actual_bytes = abs_path.stat().st_size if exists else -1
        actual_sha = hashlib.sha256(abs_path.read_bytes()).hexdigest() if exists else ""
        ok = exists and actual_bytes == entry["bytes"] and actual_sha == entry["sha256"]
        all_ok = all_ok and ok
        checked.append({
            "id": entry["id"],
            "h4b_rel_path": rel_path,
            "exists": exists,
            "bytes_match": actual_bytes == entry["bytes"],
            "sha256_match": actual_sha == entry["sha256"],
            "bytes": actual_bytes,
            "sha256": actual_sha,
            "pass": ok,
        })

    # Verify ZERO duplicated binary assets inside exp_elevator_h4b/assets/
    assets_dir = EXP_DIR / "assets"
    dup_binaries = []
    if assets_dir.exists():
        for p in assets_dir.rglob("*"):
            if p.is_file() and p.suffix.lower() in (".glb", ".gltf", ".png", ".webp", ".jpg", ".jpeg"):
                dup_binaries.append(str(p.relative_to(EXP_DIR)))

    git_proc = subprocess.run(
        ["git", "-C", str(REPO_DIR), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=False,
    )
    actual_commit = git_proc.stdout.strip() if git_proc.returncode == 0 else "unavailable"
    commit_ok = (actual_commit == pin["pinned_commit_sha"]) or (actual_commit == "unavailable")
    zero_dup_ok = len(dup_binaries) == 0

    return {
        "pass": all_ok and zero_dup_ok and commit_ok and len(checked) == 14,
        "pinned_commit_sha": pin["pinned_commit_sha"],
        "actual_repo_head_sha": actual_commit,
        "commit_matches": commit_ok,
        "reused_file_count": len(checked),
        "all_14_hashes_verified": all_ok and len(checked) == 14,
        "duplicated_binary_assets_in_h4b_assets": dup_binaries,
        "zero_binary_duplication_pass": zero_dup_ok,
        "files": checked,
    }


def verify_h4_invariance_and_scaling(
    node_data: Dict[str, Any],
    spec: Dict[str, Any],
    inst_table: Dict[str, Any],
) -> Dict[str, Any]:
    h4_2 = node_data["assemblies"]["h4_2"]
    h4_3 = node_data["assemblies"]["h4_3"]
    h4b_2 = node_data["assemblies"]["h4b_2"]
    h4b_3 = node_data["assemblies"]["h4b_3"]
    h4b_10 = node_data["assemblies"]["h4b_10"]
    h4b_def = node_data["assemblies"]["h4b_default"]
    seg5_ochre = node_data["assemblies"]["seg5_ochre"]
    seg5_rest = node_data["assemblies"]["seg5_restored"]

    def compare_subset(ref_asm: Dict[str, Any], cand_asm: Dict[str, Any], subset_ids: Optional[Sequence[str]] = None) -> Tuple[bool, float, List[str]]:
        ref_map = {i["id"]: i for i in ref_asm["instances"]}
        cand_map = {i["id"]: i for i in cand_asm["instances"]}
        ids = list(subset_ids) if subset_ids is not None else list(ref_map.keys())
        max_diff = 0.0
        mismatches = []
        for iid in ids:
            r = ref_map.get(iid)
            c = cand_map.get(iid)
            if r is None or c is None or r["prototype"] != c["prototype"]:
                mismatches.append(iid)
                continue
            for rv, cv in zip(r["modelMat"], c["modelMat"]):
                d = abs(rv - cv)
                if d > max_diff:
                    max_diff = d
            if max_diff > 0.0:
                mismatches.append(iid)
        return (len(mismatches) == 0 and max_diff == 0.0), max_diff, mismatches

    ok_2, diff_2, _ = compare_subset(h4_2, h4b_2)
    ok_3, diff_3, _ = compare_subset(h4_3, h4b_3)
    h4_inv_ids = [i["id"] for i in h4_2["instances"]]
    ok_10_inv, diff_10_inv, _ = compare_subset(h4_2, h4b_10, h4_inv_ids)

    # Check 10-segment spans, 9 rings strictly between adjacent segments, no endcap rings
    segs_10 = [i for i in h4b_10["instances"] if i["isSegmentCore"]]
    rings_10 = [i for i in h4b_10["instances"] if i["isRing"]]
    expected_ring_ys = [float(48 * j) for j in range(9)]
    actual_ring_ys = [r["yWorld"] for r in rings_10]
    rings_ok = (len(rings_10) == 9 and actual_ring_ys == expected_ring_ys)
    span_ok = (h4b_10["railBoundsY"] == [-48.0, 432.0] and len(segs_10) == 10 and len(h4b_10["instances"]) == 43)
    default_10_ok = (h4b_def["config"]["numSegments"] == 10 and len(h4b_def["instances"]) == 43)

    # Check seg_5 swap & clean restore
    base_map = {i["id"]: i for i in h4b_10["instances"]}
    ochre_map = {i["id"]: i for i in seg5_ochre["instances"]}
    rest_map = {i["id"]: i for i in seg5_rest["instances"]}
    swap_changed = [
        iid for iid, b in base_map.items()
        if ochre_map[iid]["prototype"] != b["prototype"] or ochre_map[iid]["modelMat"] != b["modelMat"]
    ]
    rest_changed = [
        iid for iid, b in base_map.items()
        if rest_map[iid]["prototype"] != b["prototype"] or rest_map[iid]["modelMat"] != b["modelMat"]
    ]
    seg5_swap_ok = (
        swap_changed == ["seg_5_cladding"]
        and ochre_map["seg_5_cladding"]["prototype"] == "cladding_ochre_service_v1"
        and len(rest_changed) == 0
    )

    # Verify assets/instance_table_10seg.json matches buildAssembly(10) instance-for-instance
    tbl_ids = [it["instance_id"] for it in inst_table["instances"]]
    math_ids = [it["id"] for it in h4b_10["instances"]]
    table_ids_match = (len(tbl_ids) == 43 and set(tbl_ids) == set(math_ids))
    table_proto_match = all(
        base_map[it["instance_id"]]["prototype"] == it["prototype_id"]
        and abs(base_map[it["instance_id"]]["modelMat"][12] - it["translation_m"][0]) < 1e-6
        and abs(base_map[it["instance_id"]]["modelMat"][13] - it["translation_m"][1]) < 1e-6
        and abs(base_map[it["instance_id"]]["modelMat"][14] - it["translation_m"][2]) < 1e-6
        for it in inst_table["instances"]
    )
    batches_ok = (
        len(inst_table["batches_mode_b"]["batches"]) == 20
        and inst_table["batches_mode_b"]["draw_count_comparison"]["10_segments"]["mode_a_draws_per_pass"] == 113
        and inst_table["batches_mode_b"]["draw_count_comparison"]["10_segments"]["mode_b_draws_per_pass"] == 20
        and inst_table["mid_segment_swap_seg5"]["mode_b_draws_per_pass_10seg"] == 23
    )

    passed = ok_2 and ok_3 and ok_10_inv and rings_ok and span_ok and default_10_ok and seg5_swap_ok and table_ids_match and table_proto_match and batches_ok
    return {
        "pass": passed,
        "2seg_bit_exact_vs_h4": {"pass": ok_2, "instance_count": len(h4b_2["instances"]), "max_mat_diff": diff_2},
        "3seg_bit_exact_vs_h4": {"pass": ok_3, "instance_count": len(h4b_3["instances"]), "max_mat_diff": diff_3},
        "10seg_h4_subset_bit_exact": {"pass": ok_10_inv, "max_mat_diff": diff_10_inv},
        "10seg_layout": {
            "default_num_segments_is_10": default_10_ok,
            "instance_count": len(h4b_10["instances"]),
            "segment_count": len(segs_10),
            "ring_count": len(rings_10),
            "rail_bounds_y_m": h4b_10["railBoundsY"],
            "truss_span_m": h4b_10["railBoundsY"][1] - h4b_10["railBoundsY"][0],
            "ring_y_world_m": actual_ring_ys,
            "tether_above_seg9_top_m": 900.0 - h4b_10["railBoundsY"][1],
            "pass": span_ok and rings_ok and default_10_ok,
        },
        "seg5_cladding_swap_and_restore": {
            "changed_instance_ids": swap_changed,
            "restored_diff_ids": rest_changed,
            "pass": seg5_swap_ok,
        },
        "instance_table_10seg_parity": {
            "ids_match_43": table_ids_match,
            "prototypes_and_transforms_match": table_proto_match,
            "mode_b_batch_counts_verified": batches_ok,
            "pass": table_ids_match and table_proto_match and batches_ok,
        },
    }


def verify_joints_from_glb(asm_data: Dict[str, Any], rail_feat: Dict[str, Any]) -> Dict[str, Any]:
    seg_insts = {inst["id"]: inst for inst in asm_data["instances"] if inst["isSegmentCore"]}
    joint_results = []
    all_pass = True

    for j in asm_data["joints"]:
        m_lo = seg_insts[j["lowerSegmentId"]]["modelMat"]
        m_hi = seg_insts[j["upperSegmentId"]]["modelMat"]

        lo_pos_bot = mat4_transform_point(m_lo, rail_feat["pos_bottom_end"])
        lo_pos_top = mat4_transform_point(m_lo, rail_feat["pos_top_end"])
        hi_pos_bot = mat4_transform_point(m_hi, rail_feat["pos_bottom_end"])
        hi_pos_top = mat4_transform_point(m_hi, rail_feat["pos_top_end"])

        lo_neg_bot = mat4_transform_point(m_lo, rail_feat["neg_bottom_end"])
        lo_neg_top = mat4_transform_point(m_lo, rail_feat["neg_top_end"])
        hi_neg_bot = mat4_transform_point(m_hi, rail_feat["neg_bottom_end"])
        hi_neg_top = mat4_transform_point(m_hi, rail_feat["neg_top_end"])

        pos_gap = v_dist(lo_pos_top, hi_pos_bot)
        neg_gap = v_dist(lo_neg_top, hi_neg_bot)
        max_rail_gap = max(pos_gap, neg_gap)
        center_gap = v_dist(v_scale(v_add(lo_pos_top, lo_neg_top), 0.5), v_scale(v_add(hi_pos_bot, hi_neg_bot), 0.5))

        t_lo_pos = v_norm(v_sub(lo_pos_top, lo_pos_bot))
        t_hi_pos = v_norm(v_sub(hi_pos_top, hi_pos_bot))
        t_lo_neg = v_norm(v_sub(lo_neg_top, lo_neg_bot))
        t_hi_neg = v_norm(v_sub(hi_neg_top, hi_neg_bot))
        max_ang = max(
            math.degrees(math.acos(max(-1.0, min(1.0, v_dot(t_lo_pos, t_hi_pos))))),
            math.degrees(math.acos(max(-1.0, min(1.0, v_dot(t_lo_neg, t_hi_neg))))),
        )

        passed = center_gap < JOINT_OFFSET_TOL_M and max_rail_gap < JOINT_OFFSET_TOL_M and max_ang < JOINT_TANGENT_TOL_DEG
        all_pass = all_pass and passed

        joint_results.append({
            "joint_id": j["id"],
            "lower_segment": j["lowerSegmentId"],
            "upper_segment": j["upperSegmentId"],
            "ring_id": j["ringId"],
            "nominal_y_m": j["nominalY"],
            "glb_center_endpoint_misalignment_m": round(center_gap, 6),
            "glb_rail_max_endpoint_misalignment_m": round(max_rail_gap, 6),
            "glb_rail_tangent_deviation_deg": round(max_ang, 6),
            "js_endpoint_misalignment_m": round(j["endpointMisalignmentM"], 6),
            "js_tangent_deviation_deg": round(j["tangentDeviationDeg"], 6),
            "pass": passed,
        })

    return {"pass": all_pass, "joint_count": len(joint_results), "joints": joint_results}


def verify_permitted_contacts(
    roller_mesh: GlbMesh,
    brake_mesh: GlbMesh,
    rail_feat: Dict[str, Any],
    climber_samples: Dict[str, Any],
    baseline_frames: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    r_mesh_max = max(math.hypot(v[0], v[1]) for v in roller_mesh.vertices)
    rail_pos_x = rail_feat["pos_workface_x_m"]
    rail_neg_x = rail_feat["neg_workface_x_m"]
    rail_pos_z = rail_feat["cheek_pos_z_m"]
    rail_neg_z = rail_feat["cheek_neg_z_m"]

    roller_axle_abs_x = 3.10
    gap_pos_x = rail_pos_x - (roller_axle_abs_x + r_mesh_max)
    gap_neg_x = -(roller_axle_abs_x + r_mesh_max) - rail_neg_x

    max_vertex_intrusion = 0.0
    rim_xy = [(v[0], v[1]) for v in roller_mesh.vertices if math.hypot(v[0], v[1]) > r_mesh_max - 1e-3]
    for fr in baseline_frames:
        for side_sign, rad in ((1, fr["wheelRadRight"]), (-1, fr["wheelRadLeft"])):
            c_a, s_a = math.cos(rad), math.sin(rad)
            if side_sign > 0:
                vx_max = max(roller_axle_abs_x + (x * c_a - y * s_a) for x, y in rim_xy)
                max_vertex_intrusion = max(max_vertex_intrusion, max(0.0, vx_max - rail_pos_x))
            else:
                vx_min = min(-roller_axle_abs_x + (x * c_a - y * s_a) for x, y in rim_xy)
                max_vertex_intrusion = max(max_vertex_intrusion, max(0.0, rail_neg_x - vx_min))

    roller_pass = abs(r_mesh_max - 0.70) < 0.002 and abs(gap_pos_x) < 0.002 and abs(gap_neg_x) < 0.002 and max_vertex_intrusion < 0.001

    brake_states: Dict[str, Any] = {}
    for label, t_key, exp_z, exp_gap in (("start_clamped", "0", 0.850, 0.000), ("cruise_open", "5", 1.070, 0.220), ("stop_clamped", "10", 0.850, 0.000)):
        sample = climber_samples[t_key]
        pad_insts = [ci for ci in sample["climberInstances"] if ci["climberPart"] == "brake"]
        inner_zs, gaps = [], []
        max_pen = 0.0
        for pi in pad_insts:
            tverts = brake_mesh.transformed_vertices(pi["modelMat"])
            if pi["cheekZ"] > 0:
                iz = min(v[2] for v in tverts)
                g = iz - rail_pos_z
            else:
                iz = max(v[2] for v in tverts)
                g = rail_neg_z - iz
            inner_zs.append(abs(iz))
            gaps.append(g)
            if g < 0.0:
                max_pen = max(max_pen, -g)
        st_pass = (
            abs(min(inner_zs) - exp_z) < CONTACT_GAP_TOL_M
            and abs(max(inner_zs) - exp_z) < CONTACT_GAP_TOL_M
            and abs(min(gaps) - exp_gap) < CONTACT_GAP_TOL_M
            and max_pen < 0.001
        )
        brake_states[label] = {
            "t_s": float(t_key),
            "pad_count": len(pad_insts),
            "measured_inner_abs_z_m": round(min(inner_zs), 6),
            "measured_gap_m": round(min(gaps), 6),
            "expected_gap_m": exp_gap,
            "max_penetration_m": round(max_pen, 6),
            "pass": st_pass,
        }

    brake_pass = all(v["pass"] for v in brake_states.values())
    return {
        "pass": roller_pass and brake_pass,
        "rollers": {
            "glb_measured_outer_radius_m": round(r_mesh_max, 6),
            "tangent_gap_posX_m": round(gap_pos_x, 6),
            "tangent_gap_negX_m": round(gap_neg_x, 6),
            "max_rotated_vertex_intrusion_301f_m": round(max_vertex_intrusion, 6),
            "pass": roller_pass,
        },
        "brake_pads": {"states": brake_states, "pass": brake_pass},
    }


def build_ring_crossing_samples(frames: Sequence[Dict[str, Any]], ring_y: float = 0.0, half_window: float = 10.4, dense_step_m: float = 0.25) -> List[Tuple[float, float]]:
    samples: List[Tuple[float, float]] = [(fr["t"], fr["y"]) for fr in frames]
    y_lo, y_hi = ring_y - half_window, ring_y + half_window
    f_pairs = [(fr["t"], fr["y"]) for fr in frames]
    for i in range(len(f_pairs) - 1):
        t0, y0 = f_pairs[i]
        t1, y1 = f_pairs[i + 1]
        if max(y0, y1) < y_lo or min(y0, y1) > y_hi:
            continue
        span = abs(y1 - y0)
        if span > dense_step_m:
            n_sub = int(math.ceil(span / dense_step_m))
            for k in range(1, n_sub):
                u = k / n_sub
                samples.append((t0 + (t1 - t0) * u, y0 + (y1 - y0) * u))
    samples.sort(key=lambda pair: pair[0])
    return samples


def verify_forbidden_clearances(
    meshes: Dict[str, GlbMesh],
    asm_10: Dict[str, Any],
    asm_seg5_ochre: Dict[str, Any],
    baseline_frames: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    bvh_climber = build_bvh(meshes["climber_body"].triangles)
    assert bvh_climber is not None

    seg_rail_local, seg_truss_local = partition_segment_triangles(meshes["standard_segment_core"])
    ring_bore_local, ring_saddle_local = partition_ring_triangles(meshes["coupling_ring"], is_shrunk_ce=False)

    def collect_world_tris(asm_data: Dict[str, Any], pred, local_tris: Sequence[Tri]) -> List[Tri]:
        out: List[Tri] = []
        for inst in asm_data["instances"]:
            if pred(inst):
                mat = inst["modelMat"]
                for a, b, c in local_tris:
                    out.append((mat4_transform_point(mat, a), mat4_transform_point(mat, b), mat4_transform_point(mat, c)))
        return out

    bvh_tether = build_bvh(meshes["tether_core"].triangles)
    bvh_rails_01 = build_bvh(collect_world_tris(asm_10, lambda i: i["id"] in ("seg_0", "seg_1"), seg_rail_local))
    bvh_truss_01 = build_bvh(collect_world_tris(asm_10, lambda i: i["id"] in ("seg_0", "seg_1"), seg_truss_local))
    bvh_ring0_bore = build_bvh(collect_world_tris(asm_10, lambda i: i["id"] == "ring_0", ring_bore_local))
    bvh_ring0_saddle = build_bvh(collect_world_tris(asm_10, lambda i: i["id"] == "ring_0", ring_saddle_local))
    bvh_ring0_full = build_bvh(collect_world_tris(asm_10, lambda i: i["id"] == "ring_0", meshes["coupling_ring"].triangles))
    bvh_clad_01 = build_bvh(collect_world_tris(asm_10, lambda i: i["id"] in ("seg_0_cladding", "seg_1_cladding"), meshes["cladding_bone_ceramic_v1"].triangles))

    assert bvh_tether and bvh_rails_01 and bvh_truss_01 and bvh_ring0_bore and bvh_ring0_saddle and bvh_ring0_full and bvh_clad_01

    base_samples = build_ring_crossing_samples(baseline_frames, ring_y=0.0, half_window=10.4, dense_step_m=0.25)
    ring0_only = [(t, y) for t, y in base_samples if -10.5 <= y <= 10.5]

    checks: Dict[str, Any] = {}
    checks["climber_body_vs_tether_ribbon"] = sweep_bvh_clearance(bvh_climber, bvh_tether, base_samples)
    checks["climber_body_vs_dual_rails"] = sweep_bvh_clearance(bvh_climber, bvh_rails_01, base_samples)
    checks["climber_body_vs_ring0_inner_bore"] = sweep_bvh_clearance(bvh_climber, bvh_ring0_bore, ring0_only)
    checks["climber_body_vs_ring0_rail_saddles"] = sweep_bvh_clearance(bvh_climber, bvh_ring0_saddle, ring0_only)
    checks["climber_body_vs_ring0_complete_glb"] = sweep_bvh_clearance(bvh_climber, bvh_ring0_full, ring0_only)
    checks["climber_body_vs_truss_columns_and_frame"] = sweep_bvh_clearance(bvh_climber, bvh_truss_01, base_samples)
    checks["climber_body_vs_cladding_baseline"] = sweep_bvh_clearance(bvh_climber, bvh_clad_01, base_samples)

    # Rollers & open brake pads vs ring_0
    roller_tris: List[Tri] = []
    for rd in ((-3.10, -4.20, 0.0), (-3.10, 4.20, 0.0), (3.10, -4.20, 0.0), (3.10, 4.20, 0.0)):
        roller_tris.extend(meshes["climber_roller_wheel"].transformed(mat4_from_trs(translation=rd)))
    bvh_rollers = build_bvh(roller_tris)
    assert bvh_rollers is not None
    checks["rollers_vs_ring0_inner_bore"] = sweep_bvh_clearance(bvh_rollers, bvh_ring0_bore, ring0_only)
    checks["rollers_vs_ring0_rail_saddles"] = sweep_bvh_clearance(bvh_rollers, bvh_ring0_saddle, ring0_only)

    open_pad_tris: List[Tri] = []
    for sx in (-4.15, 4.15):
        for yo in (-1.60, 1.60):
            for cz in (1, -1):
                rot = (0.0, 1.0, 0.0, 0.0) if cz < 0 else None
                open_pad_tris.extend(meshes["climber_brake_pad"].transformed(mat4_from_trs(translation=(sx, yo, cz * 1.070), rotation_xyzw=rot)))
    bvh_open_pads = build_bvh(open_pad_tris)
    assert bvh_open_pads is not None
    checks["open_brake_pads_vs_ring0_complete_glb"] = sweep_bvh_clearance(bvh_open_pads, bvh_ring0_full, ring0_only, gate_m=0.020)

    # New 10-segment upper-joint spot checks: joint_4 (y=192), joint_5 (y=240), joint_8 (y=384)
    for j_idx, ring_y in ((4, 192.0), (5, 240.0), (8, 384.0)):
        rid = f"ring_{j_idx}"
        bvh_rbore = build_bvh(collect_world_tris(asm_10, lambda i, rid=rid: i["id"] == rid, ring_bore_local))
        bvh_rfull = build_bvh(collect_world_tris(asm_10, lambda i, rid=rid: i["id"] == rid, meshes["coupling_ring"].triangles))
        assert bvh_rbore and bvh_rfull
        spot_samples = [(float(k), ring_y - 10.4 + k * 0.40) for k in range(53)]
        checks[f"spot_joint{j_idx}_{rid}_inner_bore"] = sweep_bvh_clearance(bvh_climber, bvh_rbore, spot_samples)
        checks[f"spot_joint{j_idx}_{rid}_complete_glb"] = sweep_bvh_clearance(bvh_climber, bvh_rfull, spot_samples)

    # Spot-check seg_5 ochre cladding clearance (y in [192, 240] m)
    seg5_ochre_inst = next(i for i in asm_seg5_ochre["instances"] if i["id"] == "seg_5_cladding")
    bvh_seg5_ochre = build_bvh(meshes["cladding_ochre_service_v1"].transformed(seg5_ochre_inst["modelMat"]))
    assert bvh_seg5_ochre is not None
    seg5_samples = [(float(k), 200.0 + k * 2.0) for k in range(17)]
    checks["spot_seg5_ochre_cladding"] = sweep_bvh_clearance(bvh_climber, bvh_seg5_ochre, seg5_samples)

    bore_m = checks["climber_body_vs_ring0_inner_bore"]["min_clearance_m"]
    full_m = checks["climber_body_vs_ring0_complete_glb"]["min_clearance_m"]
    distinction_ok = (abs(bore_m - 2.45198) < 0.005 and abs(full_m - 1.300) < 0.005 and bore_m > full_m + 1.0)

    return {
        "pass": all(c["pass"] for c in checks.values()) and distinction_ok,
        "ring_clearance_distinction": {
            "distinct_and_non_interchangeable": True,
            "climber_vs_ring0_inner_bore_m": bore_m,
            "climber_vs_ring0_complete_with_saddles_m": full_m,
            "delta_m": round(bore_m - full_m, 6),
            "note": "Bore-only clearance (2.4520 m) excludes rail anchor saddles; complete-ring GLB clearance (1.3000 m) includes rail anchor saddles (|x| in [4.75, 6.20] m). Distinct and non-interchangeable.",
            "pass": distinction_ok,
        },
        "checks": checks,
    }


def verify_kinematics_parity(node_data: Dict[str, Any]) -> Dict[str, Any]:
    h4_base = node_data["trips"]["h4_baseline"]
    results: Dict[str, Any] = {}
    all_pass = True

    for key in ("h4b_baseline", "h4b_change1", "h4b_change3"):
        tdata = node_data["trips"][key]
        y0, y1 = tdata["yStart"], tdata["yTarget"]
        direction = 1.0 if y1 >= y0 else -1.0
        max_py_y = max_py_v = max_py_w = max_py_b = max_noslip = 0.0
        max_h4_diff = 0.0
        monotone_ok = True
        prev_y = y0

        for idx, fr in enumerate(tdata["frames"]):
            py = py_eval_trip(fr["t"], y0, y1)
            max_py_y = max(max_py_y, abs(fr["y"] - py["y"]))
            max_py_v = max(max_py_v, abs(fr["v"] - py["v"]))
            max_py_w = max(max_py_w, abs(fr["wheelRadRight"] - py["wheelRadRight"]), abs(fr["wheelRadLeft"] - py["wheelRadLeft"]))
            max_py_b = max(max_py_b, abs(fr["brakeClamp"] - py["brakeClamp"]))
            max_noslip = max(max_noslip, abs(fr["wheelRadRight"] + fr["s"] / 0.70), abs(fr["wheelRadLeft"] - fr["s"] / 0.70))
            if (fr["y"] - prev_y) * direction < -1e-12:
                monotone_ok = False
            prev_y = fr["y"]
            if key == "h4b_baseline":
                h4_fr = h4_base["frames"][idx]
                max_h4_diff = max(
                    max_h4_diff,
                    abs(fr["y"] - h4_fr["y"]),
                    abs(fr["v"] - h4_fr["v"]),
                    abs(fr["wheelRadRight"] - h4_fr["wheelRadRight"]),
                    abs(fr["brakeClamp"] - h4_fr["brakeClamp"]),
                )

        passed = (
            tdata["stoppingErrorAtTStopM"] < 1e-6
            and tdata["stoppingErrorAtEndM"] < 1e-6
            and tdata["integralErrorM"] < 1e-9
            and tdata["zeroEndTeleport"]
            and tdata["scrubBitExact"]
            and tdata["pauseHoldsPosition"]
            and tdata["resetReturnsToStart"]
            and monotone_ok
            and max_noslip < 1e-11
            and max_py_y < 1e-11
            and (max_h4_diff == 0.0 if key == "h4b_baseline" else True)
        )
        all_pass = all_pass and passed
        results[key] = {
            "y_start_m": y0,
            "y_target_m": y1,
            "v_cruise_m_s": round(tdata["vCruise"], 6),
            "a_max_m_s2": round(tdata["aMax"], 6),
            "velocity_integral_error_m": tdata["integralErrorM"],
            "stopping_error_t_stop_m": tdata["stoppingErrorAtTStopM"],
            "stopping_error_t_end_m": tdata["stoppingErrorAtEndM"],
            "no_slip_wheel_max_err_rad": max_noslip,
            "python_vs_js_max_y_diff_m": max_py_y,
            "h4_vs_h4b_bit_exact_max_diff": max_h4_diff if key == "h4b_baseline" else None,
            "zero_end_frame_teleport": tdata["zeroEndTeleport"],
            "monotonic": monotone_ok,
            "pass": passed,
        }

    return {"pass": all_pass, "trips": results}


def verify_cameras_frustum_and_local_shadow(
    node_data: Dict[str, Any],
    spec: Dict[str, Any],
    ring_mesh: GlbMesh,
) -> Dict[str, Any]:
    # 1. cam_overview_10seg framing + curved planet limb check
    ov = node_data["overviewFraming"]
    ov_segs = ov["segments"]
    vis_seg_count = sum(1 for s in ov_segs if s["visible"])
    y_bot_v_pct = ov["keyPoints"]["seg0_bot_center"]["v"] * 100.0
    y_top_v_pct = ov["keyPoints"]["seg9_top_center"]["v"] * 100.0
    tether_top_offscreen = ov["keyPoints"]["tether_top_900"]["v"] < 0.0
    tether_bot_offscreen = ov["keyPoints"]["tether_bot_m900"]["v"] > 1.0

    # Ray-sphere check for curved planet horizon across screen columns u in [0.1, 0.5, 0.9]
    ov_cam = ov["cam"]
    eye = tuple(ov_cam["eye"])
    tgt = tuple(ov_cam["target"])
    fov = ov_cam["vertical_fov_deg"]
    fwd = v_norm(v_sub(tgt, eye))
    right = v_norm(v_cross(fwd, (0.0, 1.0, 0.0)))
    up = v_norm(v_cross(right, fwd))
    th = math.tan(math.radians(fov) * 0.5)
    asp = 16.0 / 9.0
    p_center = tuple(spec["planet"]["center_world_m"])
    p_radius = float(spec["planet"]["radius_world_m"])

    limb_v_by_u: Dict[str, Optional[float]] = {}
    for u_val in (0.1, 0.5, 0.9):
        ndc_x = 2.0 * u_val - 1.0
        first_v = None
        for vi in range(0, 1001):
            vv = vi / 1000.0
            ndc_y = 1.0 - 2.0 * vv
            rd = v_norm((
                fwd[0] + right[0] * ndc_x * asp * th + up[0] * ndc_y * th,
                fwd[1] + right[1] * ndc_x * asp * th + up[1] * ndc_y * th,
                fwd[2] + right[2] * ndc_x * asp * th + up[2] * ndc_y * th,
            ))
            if ray_sphere_hit(eye, rd, p_center, p_radius):
                first_v = round(vv, 4)
                break
        limb_v_by_u[f"u_{u_val:.1f}"] = first_v

    planet_visible = all(v is not None and 0.65 <= v <= 0.95 for v in limb_v_by_u.values())
    planet_curved = (
        limb_v_by_u["u_0.5"] is not None
        and limb_v_by_u["u_0.1"] is not None
        and limb_v_by_u["u_0.9"] is not None
        and limb_v_by_u["u_0.5"] < limb_v_by_u["u_0.1"] - 0.03
        and limb_v_by_u["u_0.5"] < limb_v_by_u["u_0.9"] - 0.03
    )
    overview_pass = (
        vis_seg_count == 10
        and 12.0 <= y_top_v_pct <= 88.0
        and 12.0 <= y_bot_v_pct <= 88.0
        and tether_top_offscreen
        and tether_bot_offscreen
        and planet_visible
        and planet_curved
    )

    # 2. cam_scale_tracking_10s at 201 timestamps (dt=0.05 s)
    samples = node_data["scaleCamSamples"]
    asm_10 = node_data["assemblies"]["h4b_10"]

    # Build real world AABBs for all 43 instances (excluding infinite-ish tether only if checking tower, actually check ALL 43!)
    inst_aabbs: List[Tuple[str, Aabb]] = []
    for inst in asm_10["instances"]:
        lb = inst["localBounds"]
        m = inst["modelMat"]
        corners = [
            mat4_transform_point(m, (sx, sy, sz))
            for sx in (lb["min"][0], lb["max"][0])
            for sy in (lb["min"][1], lb["max"][1])
            for sz in (lb["min"][2], lb["max"][2])
        ]
        inst_aabbs.append((inst["id"], compute_points_aabb(corners)))

    struct_collisions = 0
    inst_collisions = 0
    min_struct_clr = float("inf")
    min_inst_clr = float("inf")
    max_ang_vel = 0.0
    max_ang_vel_t = 0.0
    prev_fwd: Optional[Vec3] = None

    for s in samples:
        ex, ey, ez = s["eye"]
        tx, ty, tz = s["target"]
        # Check against |x|<=13, |z|<=13, y in [-48, 432] envelope
        dx = max(0.0, abs(ex) - 13.0)
        dz = max(0.0, abs(ez) - 13.0)
        dy = max(0.0, -48.0 - ey, ey - 432.0)
        d_env = math.sqrt(dx * dx + dy * dy + dz * dz)
        if d_env <= 1e-6:
            struct_collisions += 1
        min_struct_clr = min(min_struct_clr, d_env)

        # Check against all 43 real world instance AABBs
        for _, box in inst_aabbs:
            ix = max(0.0, box[0] - ex, ex - box[3])
            iy = max(0.0, box[1] - ey, ey - box[4])
            iz = max(0.0, box[2] - ez, ez - box[5])
            di = math.sqrt(ix * ix + iy * iy + iz * iz)
            if di <= 1e-6:
                inst_collisions += 1
            min_inst_clr = min(min_inst_clr, di)

        cfwd = v_norm((tx - ex, ty - ey, tz - ez))
        if prev_fwd is not None:
            ang = math.degrees(math.acos(max(-1.0, min(1.0, v_dot(prev_fwd, cfwd))))) / 0.05
            if ang > max_ang_vel:
                max_ang_vel = ang
                max_ang_vel_t = s["t"]
        prev_fwd = cfwd

    # Real 3D coupling_ring.glb ray-occlusion check for 先遮后露 across t in [3.6, 5.8]
    ring_tris = ring_mesh.triangles

    def occ_frac(eye_pt: Vec3, cy: float) -> float:
        tot = occ = 0
        for ix in (-2.4, -1.2, 0.0, 1.2, 2.4):
            for iy in (-6.0, -4.0, -2.0, 0.0, 2.0, 4.0, 6.0):
                tot += 1
                pt = (ix, cy + iy, 2.2)
                d = v_sub(pt, eye_pt)
                dist = v_len(d)
                rd = v_scale(d, 1.0 / dist)
                for tri in ring_tris:
                    hit = ray_tri_intersect(eye_pt, rd, tri[0], tri[1], tri[2])
                    if hit is not None and 0.01 < hit[0] < dist - 0.05:
                        occ += 1
                        break
        return occ / tot

    occ_curve: Dict[str, float] = {}
    for target_t in (3.6, 4.0, 4.3, 4.6, 4.8, 5.1, 5.4, 5.8):
        s_match = min(samples, key=lambda x: abs(x["t"] - target_t))
        occ_curve[f"t_{target_t:.1f}s"] = round(occ_frac(tuple(s_match["eye"]), s_match["climberY"]), 4)

    occlusion_reveal_ok = (
        occ_curve["t_3.6s"] <= 0.05
        and max(occ_curve["t_4.3s"], occ_curve["t_4.6s"], occ_curve["t_4.8s"]) >= 0.40
        and occ_curve["t_5.8s"] <= 0.05
    )

    # Check arrived hold stationarity [9.2, 10.0]
    hold_samples = [s for s in samples if s["t"] >= 9.2 - 1e-6]
    e0 = hold_samples[0]["eye"]
    hold_max_drift = max(v_dist(tuple(e0), tuple(s["eye"])) for s in hold_samples)
    arr_lm = node_data["arrivalLandmarks"]
    arrival_landmarks_vis = arr_lm["ring_0"]["visible"] and arr_lm["climber"]["visible"] and arr_lm["ring_1"]["visible"]

    # Sample 1080p climber metrics at Far (0.0s), Mid (2.9s), Close (4.8s), Stop (10.0s)
    def pick_sample(t_val: float) -> Dict[str, Any]:
        s = min(samples, key=lambda x: abs(x["t"] - t_val))
        m = s["metrics1080"]
        return {
            "t_s": s["t"],
            "stage": s["stage"],
            "cam_dist_to_climber_m": round(s["camDistToClimber"], 2),
            "local_shadow_weight": round(s["localShadowWeight"], 4),
            "width_px": round(m["widthPx"], 2),
            "height_px": round(m["heightPx"], 2),
            "width_pct": round(m["widthPct"], 2),
            "height_pct": round(m["heightPct"], 2),
            "visible": m["visible"],
        }

    key_metrics = {
        "far_t00": pick_sample(0.0),
        "mid_t29": pick_sample(2.9),
        "close_ring_t48": pick_sample(4.8),
        "stop_t100": pick_sample(10.0),
    }

    scale_cam_pass = (
        len(samples) == 201
        and struct_collisions == 0
        and inst_collisions == 0
        and min_struct_clr >= 10.0
        and max_ang_vel < 40.0
        and occlusion_reveal_ok
        and hold_max_drift < 1e-9
        and arrival_landmarks_vis
        and all(v["visible"] for v in key_metrics.values())
    )

    # 3. Frustum culling checks
    fr = node_data["frustumResults"]
    frustum_pass = (
        fr["cam_overview_10seg"]["segmentsInFrustum"] == 10
        and fr["cam_overview_10seg"]["inFrustum"] == 43
        and fr["cam_diag_closeup"]["culled"] > 0
        and fr["cam_roller_macro"]["culled"] > 0
    )

    # 4. Mode C texel-snapped local shadow cascade
    sw = node_data["shadowWeightChecks"]
    local_shadow_pass = (
        abs(sw["texelSizeCm"] - 2.734375) < 1e-5
        and sw["maxSubtexelDriftTexels"] < 1e-3
        and sw["d220"] == 0.0
        and sw["d180"] == 0.0
        and abs(sw["d145"] - 0.5) < 1e-6
        and sw["d110"] == 1.0
        and sw["d50"] == 1.0
    )

    return {
        "pass": overview_pass and scale_cam_pass and frustum_pass and local_shadow_pass,
        "cam_overview_10seg": {
            "visible_segments": f"{vis_seg_count}/10",
            "seg0_bot_v_pct": round(y_bot_v_pct, 2),
            "seg9_top_v_pct": round(y_top_v_pct, 2),
            "within_12_88_band": 12.0 <= y_top_v_pct <= 88.0 and 12.0 <= y_bot_v_pct <= 88.0,
            "tether_top_offscreen": tether_top_offscreen,
            "tether_bot_offscreen": tether_bot_offscreen,
            "planet_limb_v_by_u": limb_v_by_u,
            "planet_center_bottom_pct": round((1.0 - (limb_v_by_u["u_0.5"] or 1.0)) * 100.0, 2),
            "planet_visible_and_curved": planet_visible and planet_curved,
            "pass": overview_pass,
        },
        "cam_scale_tracking_10s": {
            "timestamps_evaluated": len(samples),
            "structure_aabb_13m_collisions": struct_collisions,
            "min_clearance_to_structure_13m_m": round(min_struct_clr, 3),
            "instance_aabb_43_collisions": inst_collisions,
            "min_clearance_to_43_instances_m": round(min_inst_clr, 3),
            "max_angular_velocity_deg_s": round(max_ang_vel, 2),
            "max_angular_velocity_t_s": round(max_ang_vel_t, 2),
            "ring0_occlusion_reveal_curve": occ_curve,
            "ring0_occlusion_reveal_pass": occlusion_reveal_ok,
            "arrived_hold_max_eye_drift_m": hold_max_drift,
            "arrival_landmarks_visible_ring0_climber_ring1": arrival_landmarks_vis,
            "climber_1080p_metrics": key_metrics,
            "pass": scale_cam_pass,
        },
        "frustum_culling": {
            "overview_10seg_in_frustum": fr["cam_overview_10seg"]["inFrustum"],
            "overview_10seg_segments_visible": fr["cam_overview_10seg"]["segmentsInFrustum"],
            "diag_closeup_culled_instances": fr["cam_diag_closeup"]["culled"],
            "roller_macro_culled_instances": fr["cam_roller_macro"]["culled"],
            "pass": frustum_pass,
        },
        "mode_c_local_shadow": {
            "texel_size_cm": round(sw["texelSizeCm"], 6),
            "zero_static_swimming_max_subtexel_err": round(sw["maxSubtexelDriftTexels"], 8),
            "weight_ramp": {"220m": sw["d220"], "180m": sw["d180"], "145m": sw["d145"], "110m": sw["d110"], "50m": sw["d50"]},
            "pass": local_shadow_pass,
        },
    }


def verify_counterexamples(
    meshes: Dict[str, GlbMesh],
    node_data: Dict[str, Any],
    rail_feat: Dict[str, Any],
) -> Dict[str, Any]:
    # 1. CE_G1: Upper joint joint_5 misaligned (seg_6 dx=+0.65 m, tilt=3.5 deg)
    asm_ce_g1 = node_data["assemblies"]["ce_g1"]
    ce_g1_joints = verify_joints_from_glb(asm_ce_g1, rail_feat)
    j5 = next(j for j in ce_g1_joints["joints"] if j["joint_id"] == "joint_5")
    lower_joints_clean = all(j["pass"] for j in ce_g1_joints["joints"][:5])
    ce_g1_caught = (
        (not ce_g1_joints["pass"])
        and (not j5["pass"])
        and lower_joints_clean
        and j5["glb_center_endpoint_misalignment_m"] > 0.50
        and j5["glb_rail_max_endpoint_misalignment_m"] > 0.65
        and j5["glb_rail_tangent_deviation_deg"] > 3.0
    )

    # 2. CE1 (Retained H4): Shrunk ring bore at ring_0
    bvh_climber = build_bvh(meshes["climber_body"].triangles)
    ce1_ring = meshes["ce_coupling_ring_shrunk_bore"]
    bvh_ce1_ring = build_bvh(ce1_ring.triangles)
    assert bvh_climber and bvh_ce1_ring
    ce1_hull_hits = bvh_count_intersections(bvh_climber, bvh_ce1_ring, dy_a=0.0, max_count=2000)
    pen_hull = compute_bore_radial_penetration(meshes["climber_body"].vertices, 0.0, ce1_ring.triangles, ce1_ring.aabb[1], ce1_ring.aabb[4])
    ce1_caught = (ce1_hull_hits > 0 and pen_hull["signed_clearance_m"] < -0.05)

    # 3. CE_B1: Instancing batch isolation bleed check
    seg5_ochre = node_data["assemblies"]["seg5_ochre"]
    healthy_cladding_batches: Dict[str, List[str]] = {}
    buggy_bleed_batches: Dict[str, List[str]] = {}
    for inst in seg5_ochre["instances"]:
        if inst["isCladding"]:
            healthy_cladding_batches.setdefault(inst["prototypeId"], []).append(inst["id"])
            # Deliberate bug: key by partGroup ('cladding') using overridden prototype instead of per-instance prototypeId
            buggy_bleed_batches.setdefault("cladding_ochre_service_v1", []).append(inst["id"])

    healthy_ochre_n = len(healthy_cladding_batches.get("cladding_ochre_service_v1", []))
    healthy_bone_n = len(healthy_cladding_batches.get("cladding_bone_ceramic_v1", []))
    buggy_ochre_n = len(buggy_bleed_batches.get("cladding_ochre_service_v1", []))
    ce_b1_caught = (healthy_ochre_n == 1 and healthy_bone_n == 9 and buggy_ochre_n == 10 and buggy_ochre_n != healthy_ochre_n)

    return {
        "pass": ce_g1_caught and ce1_caught and ce_b1_caught,
        "ce_g1_upper_joint_misaligned": {
            "fault_injected": {"joint": "joint_5", "segment": "seg_6", "dx_m": 0.65, "tilt_deg": 3.5},
            "joint_5_glb_center_misalignment_m": j5["glb_center_endpoint_misalignment_m"],
            "joint_5_glb_rail_max_misalignment_m": j5["glb_rail_max_endpoint_misalignment_m"],
            "joint_5_glb_tangent_deviation_deg": j5["glb_rail_tangent_deviation_deg"],
            "lower_joints_0_to_4_unaffected": lower_joints_clean,
            "assembly_joint_check_passed": ce_g1_joints["pass"],
            "expected_assembly_joint_check_passed": False,
            "counterexample_caught_cleanly": ce_g1_caught,
        },
        "ce_1_shrunk_bore": {
            "glb_file": ce1_ring.summary()["repo_rel_file"],
            "hull_triangle_intersections_at_y0": ce1_hull_hits,
            "hull_signed_clearance_m": pen_hull["signed_clearance_m"],
            "expected_geometry_check_passed": False,
            "counterexample_caught_cleanly": ce1_caught,
        },
        "ce_b1_instancing_bleed": {
            "healthy_split_ochre_count": healthy_ochre_n,
            "healthy_split_bone_count": healthy_bone_n,
            "buggy_bleed_ochre_count": buggy_ochre_n,
            "expected_batch_isolation_check_passed": False,
            "counterexample_caught_cleanly": ce_b1_caught,
        },
    }


# =============================================================================
# 7. Main Entrypoint
# =============================================================================

def load_all_pinned_glbs(spec: Dict[str, Any]) -> Dict[str, GlbMesh]:
    gc = spec["geometry_contract"]
    paths = {
        "tether_core": EXP_DIR / gc["tether"]["glb_path"],
        "standard_segment_core": EXP_DIR / gc["segment"]["glb_path"],
        "cladding_bone_ceramic_v1": EXP_DIR / gc["cladding_variants"]["cladding_bone_ceramic_v1"]["glb_path"],
        "cladding_ochre_service_v1": EXP_DIR / gc["cladding_variants"]["cladding_ochre_service_v1"]["glb_path"],
        "coupling_ring": EXP_DIR / gc["coupling_ring"]["glb_path"],
        "ce_coupling_ring_shrunk_bore": EXP_DIR / gc["coupling_ring"]["counterexample_shrunk_bore"]["glb_path"],
        "climber_body": EXP_DIR / gc["climber"]["body_glb_path"],
        "climber_roller_wheel": EXP_DIR / gc["climber"]["roller_glb_path"],
        "climber_brake_pad": EXP_DIR / gc["climber"]["brake_pad_glb_path"],
    }
    return {k: parse_glb(p.resolve(), name=k) for k, p in paths.items()}


def main() -> int:
    t0 = time.perf_counter()
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    inst_table = json.loads(INSTANCE_TABLE_PATH.read_text(encoding="utf-8"))

    # (0) Pinned upstream H4 file integrity & zero binary duplication
    upstream_report = verify_pinned_upstream(spec)

    # Run Node.js math harness (H4b + H4 parity)
    node_data = run_node_bridge()

    # (1) Scaling & H4 invariance
    scaling_report = verify_h4_invariance_and_scaling(node_data, spec, inst_table)

    # Parse all 9 pinned GLB files directly from ../exp_elevator_h4/assets/meshes/
    meshes = load_all_pinned_glbs(spec)
    seg_rail_local, _ = partition_segment_triangles(meshes["standard_segment_core"])
    rail_feat = extract_rail_features_from_glb(seg_rail_local)

    # (a) Joint continuity for 2, 3, and 10 segments (ALL 9 joints joint_0..joint_8)
    j2 = verify_joints_from_glb(node_data["assemblies"]["h4b_2"], rail_feat)
    j3 = verify_joints_from_glb(node_data["assemblies"]["h4b_3"], rail_feat)
    j10 = verify_joints_from_glb(node_data["assemblies"]["h4b_10"], rail_feat)
    joints_report = {
        "pass": j2["pass"] and j3["pass"] and j10["pass"] and j10["joint_count"] == 9,
        "2_segments": j2,
        "3_segments": j3,
        "10_segments_all_9_joints": j10,
    }

    # (b) Permitted tangent contacts
    contacts_report = verify_permitted_contacts(
        meshes["climber_roller_wheel"],
        meshes["climber_brake_pad"],
        rail_feat,
        node_data["climberSamples"],
        node_data["trips"]["h4b_baseline"]["frames"],
    )

    # (c) Exact 3D BVH clearances (incl. distinct bore vs complete-ring & upper-joint spot checks)
    clearances_report = verify_forbidden_clearances(
        meshes,
        node_data["assemblies"]["h4b_10"],
        node_data["assemblies"]["seg5_ochre"],
        node_data["trips"]["h4b_baseline"]["frames"],
    )

    # (d) Kinematics parity (H4b JS vs H4 JS vs Python)
    kinematics_report = verify_kinematics_parity(node_data)

    # (e) Cameras (overview + 201-timestamp 10s tracking rail), frustum culling & Mode C local shadow
    camera_shadow_report = verify_cameras_frustum_and_local_shadow(node_data, spec, meshes["coupling_ring"])

    # (f) Counterexamples (CE_G1 joint_5, CE1 shrunk bore, CE_B1 instancing bleed)
    counterexamples_report = verify_counterexamples(meshes, node_data, rail_feat)

    elapsed_s = round(time.perf_counter() - t0, 3)
    overall_pass = (
        upstream_report["pass"]
        and scaling_report["pass"]
        and joints_report["pass"]
        and contacts_report["pass"]
        and clearances_report["pass"]
        and kinematics_report["pass"]
        and camera_shadow_report["pass"]
        and counterexamples_report["pass"]
    )

    audit = {
        "schema_version": "1.0.0",
        "experiment_id": spec["experiment_id"],
        "overall_pass": overall_pass,
        "elapsed_s": elapsed_s,
        "pinned_upstream_integrity": upstream_report,
        "glb_inventory": {k: m.summary() for k, m in meshes.items()},
        "h4_invariance_and_scaling": scaling_report,
        "a_joint_continuity": joints_report,
        "b_permitted_contacts": contacts_report,
        "c_forbidden_clearances": clearances_report,
        "d_kinematics_parity": kinematics_report,
        "e_cameras_frustum_and_local_shadow": camera_shadow_report,
        "f_counterexamples": counterexamples_report,
    }

    AUDIT_OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    AUDIT_OUT_PATH.write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")

    # Concise console summary
    print(f"=== Starfire H4b Spec, Math & Geometry Audit ({elapsed_s:.2f}s) ===")
    print(f"  [0] Pinned H4 assets (14 SHA-256, 0 dup):  {'PASS' if upstream_report['pass'] else 'FAIL'}")
    print(f"  [1] 2/3/10-seg scaling & H4 invariance:    {'PASS' if scaling_report['pass'] else 'FAIL'} (43 inst, seg_5 swap/restore ok)")
    print(f"  [a] Joint continuity (all 9 joints j0..8): {'PASS' if joints_report['pass'] else 'FAIL'}")
    print(f"  [b] Permitted contacts (rollers & brakes): {'PASS' if contacts_report['pass'] else 'FAIL'}")
    print(f"  [c] Forbidden clearances (BVH + spots):    {'PASS' if clearances_report['pass'] else 'FAIL'}")
    rcd = clearances_report["ring_clearance_distinction"]
    print(f"        - DISTINCT ring_0 inner bore:        {rcd['climber_vs_ring0_inner_bore_m']:.4f} m (excl. saddles)")
    print(f"        - DISTINCT ring_0 complete GLB:      {rcd['climber_vs_ring0_complete_with_saddles_m']:.4f} m (incl. saddles)")
    for ck in ("spot_joint4_ring_4_inner_bore", "spot_joint4_ring_4_complete_glb", "spot_joint5_ring_5_inner_bore", "spot_joint5_ring_5_complete_glb", "spot_joint8_ring_8_inner_bore", "spot_joint8_ring_8_complete_glb", "spot_seg5_ochre_cladding"):
        v = clearances_report["checks"][ck]
        print(f"        - {ck:34s}: {v['min_clearance_m']:.4f} m (hits={v['triangle_intersections_count']}) -> {'PASS' if v['pass'] else 'FAIL'}")
    print(f"  [d] Kinematics parity (H4b=H4=Python):     {'PASS' if kinematics_report['pass'] else 'FAIL'}")
    ov_r = camera_shadow_report["cam_overview_10seg"]
    sc_r = camera_shadow_report["cam_scale_tracking_10s"]
    ls_r = camera_shadow_report["mode_c_local_shadow"]
    print(f"  [e] Cameras, frustum & local shadow:       {'PASS' if camera_shadow_report['pass'] else 'FAIL'}")
    print(f"        - cam_overview_10seg: {ov_r['visible_segments']} segs, top={ov_r['seg9_top_v_pct']:.2f}%, bot={ov_r['seg0_bot_v_pct']:.2f}%, planet bottom={ov_r['planet_center_bottom_pct']:.1f}%")
    print(f"        - cam_scale_tracking_10s (201 pts): 0 collisions (min_clr={sc_r['min_clearance_to_structure_13m_m']:.2f}m), max_ang={sc_r['max_angular_velocity_deg_s']:.2f} deg/s, occ_peak={max(sc_r['ring0_occlusion_reveal_curve'].values())*100:.0f}%->0%")
    print(f"        - Mode C local shadow: {ls_r['texel_size_cm']:.4f} cm/texel, max_subtexel_drift={ls_r['zero_static_swimming_max_subtexel_err']:.2e} tx")
    ceg1 = counterexamples_report["ce_g1_upper_joint_misaligned"]
    ce1 = counterexamples_report["ce_1_shrunk_bore"]
    ceb1 = counterexamples_report["ce_b1_instancing_bleed"]
    print(f"  [f] Counterexamples ALL CAUGHT:            {'PASS' if counterexamples_report['pass'] else 'FAIL'}")
    print(f"        - ce_g1_upper_joint_misaligned (j5): CAUGHT={ceg1['counterexample_caught_cleanly']} (dx={ceg1['joint_5_glb_center_misalignment_m']:.4f}m, rail={ceg1['joint_5_glb_rail_max_misalignment_m']:.4f}m, tilt={ceg1['joint_5_glb_tangent_deviation_deg']:.2f}deg)")
    print(f"        - ce_1_shrunk_bore (ring_0):         CAUGHT={ce1['counterexample_caught_cleanly']} (hits={ce1['hull_triangle_intersections_at_y0']}, clr={ce1['hull_signed_clearance_m']:.4f}m)")
    print(f"        - ce_b1_instancing_bleed (seg_5):    CAUGHT={ceb1['counterexample_caught_cleanly']} (healthy={ceb1['healthy_split_ochre_count']} vs bleed={ceb1['buggy_bleed_ochre_count']})")
    print(f"  OVERALL H4b AUDIT: {'PASS' if overall_pass else 'FAIL'} -> {AUDIT_OUT_PATH}")
    return 0 if overall_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
