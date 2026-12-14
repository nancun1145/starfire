#!/usr/bin/env python3
"""
Starfire Experiment H4 (T8) — Independent GLB Geometry, Swept-Envelope & Kinematics Verifier.

Zero third-party dependencies (pure Python 3.12 stdlib + Node.js parity execution of
web/js/elevator_math.js). Reads ACTUAL binary glTF 2.0 (.glb) chunks under assets/meshes/
and elevator_spec.json, and writes deliverables/elevator_geometry_audit.json.

Verification coverage:
  (a) Segment joint endpoint misalignment (< 0.005 m) & rail tangent angle deviation (< 0.10 deg)
      for both 2-segment baseline & 3-segment Change 1, measured on ACTUAL parsed GLB rail vertices.
  (b) Permitted tangent contacts:
      - 4 guide roller treads at exact |x| = 3.8000 m (gap = 0.0000 m, zero rail penetration)
      - 8 opposing brake pads at |z| = 1.070 m open (0.220 m gap) and |z| = 0.850 m clamped (0.000 m)
  (c) Forbidden surface minimum clearances across the ENTIRE 300-frame trajectory (t = 0..10 s)
      plus dense ring crossing (y in [-10.4, +10.4] m) via exact 3D BVH triangle-triangle distance:
      climber body & yokes vs tether ribbon, dual rails, coupling ring inner bore, ring rail-saddles,
      truss columns/frame, and cladding (plus rollers & open brake pads vs ring bore/saddles).
  (d) Kinematic verification via Node.js on web/js/elevator_math.js + independent Python parity:
      stopping error (< 1e-6 m), velocity integral (< 1e-9 m), no-slip wheel parity (|theta|=|s|/0.70),
      monotonicity, zero end-frame teleport (y(10.0) == yTarget), pause/scrub/reset determinism,
      and Change 1 / Change 2 / Change 3 automatic solver & modular invariance checks.
  (e) Injected failure counterexamples (BOTH MUST FAIL cleanly):
      - ce_shrunk_ring_bore: reads actual ce_coupling_ring_shrunk_bore.glb and catches negative
        clearance + exact 3D triangle-triangle intersection with climber hull & rollers.
      - ce_misaligned_rail: injects dx=+0.65 m + 3.5 deg tilt on seg_1 and catches joint mismatch,
        rail tangent angle violation, and roller/hull rail contact failure.
"""

from __future__ import annotations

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
SPEC_PATH = EXP_DIR / "elevator_spec.json"
MATH_JS_PATH = EXP_DIR / "web" / "js" / "elevator_math.js"
AUDIT_OUT_PATH = EXP_DIR / "deliverables" / "elevator_geometry_audit.json"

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


def mat4_invert_rigid(m: Sequence[float]) -> List[float]:
    r00, r10, r20 = m[0], m[1], m[2]
    r01, r11, r21 = m[4], m[5], m[6]
    r02, r12, r22 = m[8], m[9], m[10]
    tx, ty, tz = m[12], m[13], m[14]
    return [
        r00, r01, r02, 0.0,
        r10, r11, r12, 0.0,
        r20, r21, r22, 0.0,
        -(r00 * tx + r10 * ty + r20 * tz),
        -(r01 * tx + r11 * ty + r21 * tz),
        -(r02 * tx + r12 * ty + r22 * tz),
        1.0,
    ]


# =============================================================================
# 2. Direct Binary glTF 2.0 (.glb) Chunk Parser (Zero Mocking)
# =============================================================================

COMP_FMT = {
    5120: ("b", 1),  # BYTE
    5121: ("B", 1),  # UNSIGNED_BYTE
    5122: ("h", 2),  # SHORT
    5123: ("H", 2),  # UNSIGNED_SHORT
    5125: ("I", 4),  # UNSIGNED_INT
    5126: ("f", 4),  # FLOAT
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


class GlbMesh:
    """Parsed raw triangle mesh directly from a .glb binary file."""

    def __init__(
        self,
        name: str,
        path: Path,
        vertices: List[Vec3],
        triangles: List[Tri],
        tri_part_ids: List[float],
        tri_materials: List[str],
        primitive_count: int,
        byte_size: int,
    ) -> None:
        self.name = name
        self.path = path
        self.vertices = vertices
        self.triangles = triangles
        self.tri_part_ids = tri_part_ids
        self.tri_materials = tri_materials
        self.primitive_count = primitive_count
        self.byte_size = byte_size
        self.aabb = compute_points_aabb(vertices)

    def transformed(self, mat: Sequence[float]) -> List[Tri]:
        out: List[Tri] = []
        for a, b, c in self.triangles:
            out.append((
                mat4_transform_point(mat, a),
                mat4_transform_point(mat, b),
                mat4_transform_point(mat, c),
            ))
        return out

    def transformed_vertices(self, mat: Sequence[float]) -> List[Vec3]:
        return [mat4_transform_point(mat, v) for v in self.vertices]

    def summary(self) -> Dict[str, Any]:
        x0, y0, z0, x1, y1, z1 = self.aabb
        return {
            "file": str(self.path.relative_to(EXP_DIR)) if self.path.is_relative_to(EXP_DIR) else str(self.path),
            "bytes": self.byte_size,
            "primitives": self.primitive_count,
            "vertices": len(self.vertices),
            "triangles": len(self.triangles),
            "aabb_min_m": [round(x0, 6), round(y0, 6), round(z0, 6)],
            "aabb_max_m": [round(x1, 6), round(y1, 6), round(z1, 6)],
        }


def parse_glb(path: Path, name: str = "") -> GlbMesh:
    data = path.read_bytes()
    if len(data) < 20:
        raise ValueError(f"{path}: truncated GLB (< 20 bytes)")
    magic, version, total_len = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF" or version != 2:
        raise ValueError(f"{path}: invalid glTF 2.0 header (magic={magic!r}, version={version})")

    offset = 12
    gltf_json: Optional[Dict[str, Any]] = None
    bin_chunk = b""
    while offset + 8 <= len(data):
        chunk_len, chunk_type = struct.unpack_from("<II", data, offset)
        chunk_data = data[offset + 8 : offset + 8 + chunk_len]
        offset += 8 + chunk_len
        if chunk_type == 0x4E4F534A:  # JSON
            gltf_json = json.loads(chunk_data.decode("utf-8"))
        elif chunk_type == 0x004E4942:  # BIN\0
            bin_chunk = chunk_data

    if gltf_json is None:
        raise ValueError(f"{path}: missing JSON chunk")

    nodes = gltf_json.get("nodes", [])
    meshes = gltf_json.get("meshes", [])
    materials = gltf_json.get("materials", [])
    scenes = gltf_json.get("scenes", [])
    scene_idx = gltf_json.get("scene", 0)

    # Determine root nodes and compose world transforms for every mesh node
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
    all_parts: List[float] = []
    all_mats: List[str] = []
    prim_count = 0

    for mesh_idx, world_mat in mesh_node_pairs:
        mesh_obj = meshes[mesh_idx]
        is_identity = world_mat == mat4_identity()
        for prim in mesh_obj.get("primitives", []):
            mode = prim.get("mode", 4)
            if mode != 4:
                continue  # only TRIANGLES
            prim_count += 1
            attrs = prim["attributes"]
            if "POSITION" not in attrs:
                raise ValueError(f"{path}: primitive missing POSITION attribute")
            raw_pos = _read_accessor(gltf_json, bin_chunk, attrs["POSITION"])
            if "NORMAL" in attrs:
                raw_nrm = _read_accessor(gltf_json, bin_chunk, attrs["NORMAL"])
                for nx, ny, nz in raw_nrm:
                    if not (math.isfinite(nx) and math.isfinite(ny) and math.isfinite(nz)):
                        raise ValueError(f"{path}: non-finite NORMAL detected")

            raw_part = _read_accessor(gltf_json, bin_chunk, attrs["_PART_ID"]) if "_PART_ID" in attrs else None
            mat_name = (
                materials[prim["material"]].get("name", f"mat_{prim['material']}")
                if "material" in prim and 0 <= prim["material"] < len(materials)
                else "default"
            )

            prim_verts: List[Vec3] = []
            for vx, vy, vz in raw_pos:
                if not (math.isfinite(vx) and math.isfinite(vy) and math.isfinite(vz)):
                    raise ValueError(f"{path}: non-finite POSITION detected")
                p = (float(vx), float(vy), float(vz)) if is_identity else mat4_transform_point(world_mat, (float(vx), float(vy), float(vz)))
                prim_verts.append(p)
            all_verts.extend(prim_verts)

            if "indices" in prim:
                indices = _read_accessor(gltf_json, bin_chunk, prim["indices"])
            else:
                indices = list(range(len(prim_verts)))

            nv = len(prim_verts)
            for k in range(0, len(indices) - 2, 3):
                i0, i1, i2 = int(indices[k]), int(indices[k + 1]), int(indices[k + 2])
                if not (0 <= i0 < nv and 0 <= i1 < nv and 0 <= i2 < nv):
                    raise ValueError(f"{path}: out-of-range triangle index ({i0}, {i1}, {i2}) >= {nv}")
                all_tris.append((prim_verts[i0], prim_verts[i1], prim_verts[i2]))
                all_parts.append(float(raw_part[i0]) if raw_part is not None else -1.0)
                all_mats.append(mat_name)

    if not all_tris:
        raise ValueError(f"{path}: parsed zero triangles")

    return GlbMesh(
        name=name or path.stem,
        path=path,
        vertices=all_verts,
        triangles=all_tris,
        tri_part_ids=all_parts,
        tri_materials=all_mats,
        primitive_count=prim_count,
        byte_size=len(data),
    )


# =============================================================================
# 3. Exact 3D Triangle-Triangle Distance, Intersection & BVH Engine
# =============================================================================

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
    if a[3] < b[0]:
        dx = b[0] - a[3]
    elif b[3] < a[0]:
        dx = a[0] - b[3]

    ay0 = a[1] + dy_a
    ay1 = a[4] + dy_a
    dy = 0.0
    if ay1 < b[1]:
        dy = b[1] - ay1
    elif b[4] < ay0:
        dy = ay0 - b[4]

    dz = 0.0
    if a[5] < b[2]:
        dz = b[2] - a[5]
    elif b[5] < a[2]:
        dz = a[2] - b[5]

    return dx * dx + dy * dy + dz * dz


def aabb_overlap_shifted(a: Aabb, b: Aabb, dy_a: float, pad: float = 1e-7) -> bool:
    return (
        a[0] <= b[3] + pad and a[3] + pad >= b[0]
        and (a[1] + dy_a) <= b[4] + pad and (a[4] + dy_a) + pad >= b[1]
        and a[2] <= b[5] + pad and a[5] + pad >= b[2]
    )


def point_tri_dist2(p: Vec3, a: Vec3, b: Vec3, c: Vec3) -> float:
    """Exact squared Euclidean distance from point p to triangle (a, b, c) (Ericson Sec 5.1.5)."""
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
    """Exact squared Euclidean distance between segments [p1,q1] and [p2,q2] (Ericson Sec 5.1.9)."""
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
            if denom > 1e-18:
                s = min(1.0, max(0.0, (b * f - c * e) / denom))
            else:
                s = 0.0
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
    """Moller-Trumbore exact segment [p0,p1] vs triangle (a,b,c) intersection test."""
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
    """Moller-Trumbore ray (ro + t*rd, t > 0) vs triangle (a,b,c). Returns (t, unit_normal) or None."""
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
    """Exact 3D triangle-triangle intersection test."""
    a0, a1, a2 = t1
    b0, b1, b2 = t2
    # Quick separating check on plane of t2
    n2 = v_cross(v_sub(b1, b0), v_sub(b2, b0))
    n2_len = v_len(n2)
    if n2_len > EPS:
        d0 = v_dot(v_sub(a0, b0), n2)
        d1 = v_dot(v_sub(a1, b0), n2)
        d2 = v_dot(v_sub(a2, b0), n2)
        tol = 1e-9 * n2_len
        if (d0 > tol and d1 > tol and d2 > tol) or (d0 < -tol and d1 < -tol and d2 < -tol):
            return False

    # Quick separating check on plane of t1
    n1 = v_cross(v_sub(a1, a0), v_sub(a2, a0))
    n1_len = v_len(n1)
    if n1_len > EPS:
        e0 = v_dot(v_sub(b0, a0), n1)
        e1 = v_dot(v_sub(b1, a0), n1)
        e2 = v_dot(v_sub(b2, a0), n1)
        tol = 1e-9 * n1_len
        if (e0 > tol and e1 > tol and e2 > tol) or (e0 < -tol and e1 < -tol and e2 < -tol):
            return False

    # Edge-vs-triangle piercing checks (6 edges)
    if seg_tri_intersect(a0, a1, b0, b1, b2): return True
    if seg_tri_intersect(a1, a2, b0, b1, b2): return True
    if seg_tri_intersect(a2, a0, b0, b1, b2): return True
    if seg_tri_intersect(b0, b1, a0, a1, a2): return True
    if seg_tri_intersect(b1, b2, a0, a1, a2): return True
    if seg_tri_intersect(b2, b0, a0, a1, a2): return True

    # Coplanar / touching fallback: exact distance < 1e-12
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
    """Exact squared Euclidean distance between two 3D triangles + intersection flag."""
    if check_intersect and tri_tri_intersect(t1, t2):
        return (0.0, True)

    a0, a1, a2 = t1
    b0, b1, b2 = t2

    best = point_tri_dist2(a0, b0, b1, b2)
    d = point_tri_dist2(a1, b0, b1, b2)
    if d < best: best = d
    d = point_tri_dist2(a2, b0, b1, b2)
    if d < best: best = d
    d = point_tri_dist2(b0, a0, a1, a2)
    if d < best: best = d
    d = point_tri_dist2(b1, a0, a1, a2)
    if d < best: best = d
    d = point_tri_dist2(b2, a0, a1, a2)
    if d < best: best = d

    if best > 0.0:
        edges_a = ((a0, a1), (a1, a2), (a2, a0))
        edges_b = ((b0, b1), (b1, b2), (b2, b0))
        for ea0, ea1 in edges_a:
            for eb0, eb1 in edges_b:
                d = seg_seg_dist2(ea0, ea1, eb0, eb1)
                if d < best:
                    best = d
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
        cx = (box[0] + box[3]) * 0.5
        cy = (box[1] + box[4]) * 0.5
        cz = (box[2] + box[5]) * 0.5
        items.append((t, box, (cx, cy, cz)))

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
    return (
        (a[0], a[1] + dy, a[2]),
        (b[0], b[1] + dy, b[2]),
        (c[0], c[1] + dy, c[2]),
    )


def _aabb_size_metric(b: Aabb) -> float:
    return (b[3] - b[0]) + (b[4] - b[1]) + (b[5] - b[2])


def aabb_dist2_xz(a: Aabb, b: Aabb) -> float:
    dx = 0.0
    if a[3] < b[0]:
        dx = b[0] - a[3]
    elif b[3] < a[0]:
        dx = a[0] - b[3]
    dz = 0.0
    if a[5] < b[2]:
        dz = b[2] - a[5]
    elif b[5] < a[2]:
        dz = a[2] - b[5]
    return dx * dx + dz * dz


def bvh_min_xz_dist2_box(box: Aabb, bvh: BvhNode, cap_d2: float) -> float:
    """Exact minimum squared XZ AABB distance from `box` to any triangle AABB in `bvh`, capped at `cap_d2`."""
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


def bvh_min_distance(
    bvh_a: BvhNode,
    bvh_b: BvhNode,
    dy_a: float = 0.0,
    warm_pair: Optional[Tuple[Tri, Tri]] = None,
    upper_bound_d2: float = float("inf"),
) -> Tuple[float, bool, Optional[Tuple[Tri, Tri]]]:
    """
    Exact global minimum Euclidean distance between two triangle meshes (A shifted by +dy_a along Y).
    Uses dual-tree best-first branch-and-bound with optional exact upper_bound_d2 cap.
    """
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
    """Counts exact 3D triangle-triangle intersections between BVH A (shifted by dy_a) and BVH B."""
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


def compute_bore_radial_penetration(
    climber_verts: Sequence[Vec3],
    climber_y: float,
    ring_tris: Sequence[Tri],
    ring_y_min: float,
    ring_y_max: float,
) -> Dict[str, Any]:
    """
    Directly from actual parsed ring GLB triangles, shoots radial rays from (0, v_y, 0)
    outward through climber vertices overlapping the ring Y span (preserving 2cm Y bins
    so end chamfers never mask the main bore wall) to measure exact radial and normal
    penetration depth into the ring inner bore.
    """
    ring_tri_boxes = [(t, tri_aabb(t)) for t in ring_tris]
    # Deduplicate (vx, wy, vz) with 1mm XZ and 2cm Y resolution so every bore Y-band is checked
    unique_pts: Dict[Tuple[int, int, int], Tuple[float, float, float]] = {}
    for vx, vy, vz in climber_verts:
        wy = vy + climber_y
        if ring_y_min + 0.02 <= wy <= ring_y_max - 0.02:
            r = math.hypot(vx, vz)
            if r < 2.0:
                continue
            key = (int(round(vx * 1000)), int(round(wy * 50)), int(round(vz * 1000)))
            if key not in unique_pts:
                unique_pts[key] = (vx, wy, vz)

    max_radial_pen = 0.0
    max_normal_pen = 0.0
    worst_vertex: Optional[List[float]] = None
    worst_bore_hit_r: Optional[float] = None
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
                worst_vertex = [round(vx, 4), round(wy, 4), round(vz, 4)]
                worst_bore_hit_r = round(nearest_t, 4)

    return {
        "penetrating_sample_vertices": penetrating_verts,
        "max_radial_penetration_m": round(max_radial_pen, 6),
        "max_normal_penetration_m": round(max_normal_pen, 6),
        "signed_clearance_m": round(-max_normal_pen, 6) if penetrating_verts > 0 else 0.0,
        "worst_vertex_world_m": worst_vertex,
        "bore_wall_radius_at_worst_ray_m": worst_bore_hit_r,
    }


# =============================================================================
# 4. Independent Python C2 Quintic Kinematic Model (for JS Parity Cross-Check)
# =============================================================================

def py_quintic_step(u: float) -> float:
    x = 0.0 if u < 0.0 else (1.0 if u > 1.0 else u)
    return x * x * x * (10.0 + x * (-15.0 + 6.0 * x))


def py_quintic_deriv(u: float) -> float:
    x = 0.0 if u < 0.0 else (1.0 if u > 1.0 else u)
    omx = 1.0 - x
    return 30.0 * x * x * omx * omx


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
        s, v, a = 0.0, 0.0, 0.0
    elif t < t_acc_end:
        u = (t - t_start) / accel_dur
        s = v_cruise * accel_dur * py_quintic_integral(u)
        v = v_cruise * py_quintic_step(u)
        a = (v_cruise / accel_dur) * py_quintic_deriv(u)
    elif t <= t_dec_start:
        s = 0.5 * v_cruise * accel_dur + v_cruise * (t - t_acc_end)
        v = v_cruise
        a = 0.0
    elif t < t_stop:
        u = (t - t_dec_start) / decel_dur
        s = (0.5 * v_cruise * accel_dur + v_cruise * cruise_dur) + v_cruise * decel_dur * (u - py_quintic_integral(u))
        v = v_cruise * (1.0 - py_quintic_step(u))
        a = -(v_cruise / decel_dur) * py_quintic_deriv(u)
    else:
        s, v, a = delta_y, 0.0, 0.0

    y = y_target if t >= t_stop else (y_start + s)
    rel_s, rel_e = 0.25, 0.50
    eng_s, eng_e = t_stop - 1.40, t_stop
    if abs(delta_y) < EPS:
        bclamp = 1.0
    elif t <= rel_s + 1e-12:
        bclamp = 1.0
    elif t < rel_e - 1e-12:
        bclamp = 1.0 - py_quintic_step((t - rel_s) / (rel_e - rel_s))
    elif t <= eng_s + 1e-12:
        bclamp = 0.0
    elif t < eng_e - 1e-12:
        bclamp = py_quintic_step((t - eng_s) / (eng_e - eng_s))
    else:
        bclamp = 1.0

    gap = (1.0 - bclamp) * brake_open_gap
    return {
        "t": t,
        "y": y,
        "s": s,
        "v": v,
        "a": a,
        "wheelRadRight": -s / r_wheel,
        "wheelRadLeft": s / r_wheel,
        "brakeClamp": bclamp,
        "brakePadInnerZ": rail_cheek_z + gap,
    }


# =============================================================================
# 5. Node.js Bridge — Executes ACTUAL web/js/elevator_math.js
# =============================================================================

NODE_HARNESS = r"""
const fs = require('fs');
const EM = require(process.argv[1]);
const spec = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));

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
      tAccelEnd: asm.trip.tAccelEnd,
      tDecelStart: asm.trip.tDecelStart,
      tStop: asm.trip.tStop,
      vCruise: asm.trip.vCruise,
      aMax: asm.trip.aMax,
      wheelRadiusM: asm.trip.wheelRadiusM,
    },
    instances: asm.instances.map(inst => ({
      id: inst.id,
      prototype: inst.prototype,
      glbFile: inst.glbFile,
      modelMat: Array.from(inst.modelMat),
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
      axleLocal: inst.axleLocal ?? null,
      yBase: inst.yBase ?? null,
      yTop: inst.yTop ?? null,
      yWorld: inst.yWorld ?? null,
    })),
  };
}

function evalTripFull(y0, y1) {
  const trip = EM.buildTripProfile(y0, y1);
  // Simpson integral check over 2000 sub-intervals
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
      frame: f,
      t: ev.t,
      y: ev.y,
      s: ev.s,
      v: ev.v,
      a: ev.a,
      wheelRadRight: ev.wheelRadRight,
      wheelRadLeft: ev.wheelRadLeft,
      brakeClamp: ev.brakeClamp,
      brakeGapM: ev.brakeGapM,
      brakePadInnerZ: ev.brakePadInnerZ,
      phase: ev.phase,
    });
  }

  // Controller tests: pause, scrub determinism, zero end-frame teleport, explicit resetTrip
  const ctrl = EM.createTripController(trip);
  ctrl.play();
  const evPastEnd = ctrl.step(15.0);
  const playingAfterEnd = ctrl.playing;
  const evAt10 = trip.evaluate(10.0);
  const evAt12 = trip.evaluate(12.0);
  const sFwd1 = ctrl.scrubTo(4.35);
  ctrl.scrubTo(8.90);
  ctrl.scrubTo(1.25);
  const sFwd2 = ctrl.scrubTo(4.35);
  ctrl.pause();
  const sPaused = ctrl.step(3.0);
  const sReset = ctrl.resetTrip();

  return {
    yStart: y0,
    yTarget: y1,
    vCruise: trip.vCruise,
    aMax: trip.aMax,
    simpsonIntegral,
    integralErrorM: Math.abs(simpsonIntegral - (y1 - y0)),
    stoppingErrorAtTStopM: Math.abs(trip.evaluate(trip.tStop).y - y1),
    stoppingErrorAtEndM: Math.abs(evAt10.y - y1),
    zeroEndTeleport: (evAt10.y === y1 && evAt12.y === y1 && evPastEnd.y === y1 && !playingAfterEnd),
    scrubBitExact: (sFwd1.y === sFwd2.y && sFwd1.wheelRadRight === sFwd2.wheelRadRight && sFwd1.brakeClamp === sFwd2.brakeClamp),
    pauseHoldsPosition: (sPaused.y === sFwd2.y && sPaused.t === sFwd2.t),
    resetReturnsToStart: (sReset.y === y0 && ctrl.t === 0.0 && sReset.brakeClamp === 1.0),
    frames,
  };
}

const asmBaseline = EM.buildAssembly(spec, { numSegments: 2, startY: -28.0, targetStopY: 28.0 });
const asmChange1  = EM.buildAssembly(spec, { numSegments: 3, startY: 28.0, targetStopY: 72.0 });
const asmChange2  = EM.buildAssembly(spec, { numSegments: 2, startY: -28.0, targetStopY: 28.0, claddingOverrides: { seg_1: 'cladding_ochre_service_v1' } });
const asmChange3  = EM.buildAssembly(spec, { numSegments: 2, startY: -28.0, targetStopY: 14.0 });
const asmCE1      = EM.buildAssembly(spec, { numSegments: 2, startY: -28.0, targetStopY: 28.0, ceShrunkRingBore: true });
const asmCE2      = EM.buildAssembly(spec, { numSegments: 2, startY: -28.0, targetStopY: 28.0, ceMisalignedRail: true });

// Sample climber dynamic transforms at key timestamps for roller & brake verification
function sampleClimberAt(asm, times) {
  const out = {};
  for (const t of times) {
    const st = asm.evaluateAt(t);
    out[String(t)] = {
      tripEval: {
        t: st.tripEval.t,
        y: st.tripEval.y,
        s: st.tripEval.s,
        wheelRadRight: st.tripEval.wheelRadRight,
        wheelRadLeft: st.tripEval.wheelRadLeft,
        brakeClamp: st.tripEval.brakeClamp,
        brakeGapM: st.tripEval.brakeGapM,
        brakePadInnerZ: st.tripEval.brakePadInnerZ,
      },
      climberInstances: st.climberInstances.map(ci => ({
        id: ci.id,
        prototype: ci.prototype,
        climberPart: ci.climberPart,
        sideX: ci.sideX ?? null,
        cheekZ: ci.cheekZ ?? null,
        axleLocal: ci.axleLocal ?? null,
        axleWorld: ci.axleWorld ?? null,
        wheelAngleRad: ci.wheelAngleRad ?? null,
        modelMat: Array.from(ci.modelMat),
      })),
    };
  }
  return out;
}

const payload = {
  assemblies: {
    baseline: serializeAssembly(asmBaseline),
    change1: serializeAssembly(asmChange1),
    change2: serializeAssembly(asmChange2),
    change3: serializeAssembly(asmChange3),
    ce1: serializeAssembly(asmCE1),
    ce2: serializeAssembly(asmCE2),
  },
  climberSamples: sampleClimberAt(asmBaseline, [0.0, 0.25, 0.375, 0.5, 2.5, 5.0, 7.8, 8.5, 9.2, 10.0]),
  trips: {
    baseline: evalTripFull(-28.0, 28.0),
    change1: evalTripFull(28.0, 72.0),
    change3: evalTripFull(-28.0, 14.0),
    reverse: evalTripFull(28.0, -28.0),
  },
};

process.stdout.write(JSON.stringify(payload));
"""


def run_node_bridge() -> Dict[str, Any]:
    proc = subprocess.run(
        ["node", "-e", NODE_HARNESS, str(MATH_JS_PATH), str(SPEC_PATH)],
        cwd=str(EXP_DIR),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Node.js elevator_math.js harness failed (rc={proc.returncode}):\n{proc.stderr}")
    return json.loads(proc.stdout)


# =============================================================================
# 6. Mesh Partitioning Helpers (Directly on Parsed GLB Triangles)
# =============================================================================

def partition_segment_triangles(seg_mesh: GlbMesh) -> Tuple[List[Tri], List[Tri]]:
    """
    Splits standard_segment_core.glb triangles into:
      - rail_tris: dual precision guide rails (|x| in [3.75, 4.78], |z| <= 0.88)
      - truss_tris: corner columns, X-bracing, end rings, tie beams (everything outside rails)
    """
    rail_tris: List[Tri] = []
    truss_tris: List[Tri] = []
    for tri in seg_mesh.triangles:
        if all(3.75 <= abs(v[0]) <= 4.78 and abs(v[2]) <= 0.88 for v in tri):
            rail_tris.append(tri)
        else:
            truss_tris.append(tri)
    return rail_tris, truss_tris


def partition_ring_triangles(ring_mesh: GlbMesh, is_shrunk_ce: bool = False) -> Tuple[List[Tri], List[Tri]]:
    """
    Splits coupling_ring.glb triangles into:
      - bore_and_body_tris: main octagonal ring armor + inner bore wall
      - saddle_tris: rail anchor saddles (|x| in [4.70, 6.25], |z| <= 1.12, |y| <= 2.68, min|x| < 6.18)
    For ce_coupling_ring_shrunk_bore.glb (R_bore = 3.60 m), all triangles are ring body/bore.
    """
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
    """Measures exact rail workface |x|, brake cheek |z|, and bottom/top endpoints from GLB vertices."""
    pos_x_verts: List[Vec3] = []
    neg_x_verts: List[Vec3] = []
    for tri in rail_tris:
        for v in tri:
            if v[0] > 0:
                pos_x_verts.append(v)
            else:
                neg_x_verts.append(v)

    if not pos_x_verts or not neg_x_verts:
        raise RuntimeError("standard_segment_core.glb rail partition is empty!")

    pos_workface_x = min(v[0] for v in pos_x_verts)
    neg_workface_x = max(v[0] for v in neg_x_verts)
    pos_outer_x = max(v[0] for v in pos_x_verts)
    neg_outer_x = min(v[0] for v in neg_x_verts)
    cheek_pos_z = max(v[2] for v in pos_x_verts + neg_x_verts)
    cheek_neg_z = min(v[2] for v in pos_x_verts + neg_x_verts)
    y_min = min(v[1] for v in pos_x_verts + neg_x_verts)
    y_max = max(v[1] for v in pos_x_verts + neg_x_verts)

    def end_centroid(verts: List[Vec3], target_y: float, target_x: float) -> Vec3:
        pts = [v for v in verts if abs(v[1] - target_y) < 0.05 and abs(v[0] - target_x) < 0.05]
        if not pts:
            pts = [v for v in verts if abs(v[1] - target_y) < 0.25]
        n = max(1, len(pts))
        return (
            sum(p[0] for p in pts) / n,
            sum(p[1] for p in pts) / n,
            sum(p[2] for p in pts) / n,
        )

    return {
        "pos_workface_x_m": pos_workface_x,
        "neg_workface_x_m": neg_workface_x,
        "pos_outer_x_m": pos_outer_x,
        "neg_outer_x_m": neg_outer_x,
        "cheek_pos_z_m": cheek_pos_z,
        "cheek_neg_z_m": cheek_neg_z,
        "y_min_m": y_min,
        "y_max_m": y_max,
        "pos_bottom_end": end_centroid(pos_x_verts, y_min, pos_workface_x),
        "pos_top_end": end_centroid(pos_x_verts, y_max, pos_workface_x),
        "neg_bottom_end": end_centroid(neg_x_verts, y_min, neg_workface_x),
        "neg_top_end": end_centroid(neg_x_verts, y_max, neg_workface_x),
    }


# =============================================================================
# 7. Audit Suite Checks (a) through (e)
# =============================================================================

def verify_joints_from_glb(
    asm_data: Dict[str, Any],
    rail_feat: Dict[str, Any],
) -> Dict[str, Any]:
    """Check (a): Verifies segment joint endpoint alignment & rail tangent deviation using ACTUAL GLB rail vertices."""
    seg_insts = {
        inst["id"]: inst
        for inst in asm_data["instances"]
        if inst["isSegmentCore"]
    }
    joint_results = []
    all_pass = True

    for j in asm_data["joints"]:
        m_lo = seg_insts[j["lowerSegmentId"]]["modelMat"]
        m_hi = seg_insts[j["upperSegmentId"]]["modelMat"]

        # Transform ACTUAL GLB rail workface endpoints & compute actual GLB rail axis tangents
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

        lo_center_top = v_scale(v_add(lo_pos_top, lo_neg_top), 0.5)
        hi_center_bot = v_scale(v_add(hi_pos_bot, hi_neg_bot), 0.5)
        center_gap = v_dist(lo_center_top, hi_center_bot)

        t_lo_pos = v_norm(v_sub(lo_pos_top, lo_pos_bot))
        t_hi_pos = v_norm(v_sub(hi_pos_top, hi_pos_bot))
        t_lo_neg = v_norm(v_sub(lo_neg_top, lo_neg_bot))
        t_hi_neg = v_norm(v_sub(hi_neg_top, hi_neg_bot))

        ang_pos = math.degrees(math.acos(max(-1.0, min(1.0, v_dot(t_lo_pos, t_hi_pos)))))
        ang_neg = math.degrees(math.acos(max(-1.0, min(1.0, v_dot(t_lo_neg, t_hi_neg)))))
        max_ang = max(ang_pos, ang_neg)

        passed = (
            center_gap < JOINT_OFFSET_TOL_M
            and max_rail_gap < JOINT_OFFSET_TOL_M
            and max_ang < JOINT_TANGENT_TOL_DEG
        )
        all_pass = all_pass and passed

        joint_results.append({
            "joint_id": j["id"],
            "lower_segment": j["lowerSegmentId"],
            "upper_segment": j["upperSegmentId"],
            "ring_id": j["ringId"],
            "ring_prototype": j["ringPrototype"],
            "glb_center_endpoint_misalignment_m": round(center_gap, 6),
            "glb_rail_posX_endpoint_misalignment_m": round(pos_gap, 6),
            "glb_rail_negX_endpoint_misalignment_m": round(neg_gap, 6),
            "glb_rail_max_endpoint_misalignment_m": round(max_rail_gap, 6),
            "glb_rail_tangent_deviation_deg": round(max_ang, 6),
            "js_endpoint_misalignment_m": round(j["endpointMisalignmentM"], 6),
            "js_tangent_deviation_deg": round(j["tangentDeviationDeg"], 6),
            "tolerance_offset_m": JOINT_OFFSET_TOL_M,
            "tolerance_tangent_deg": JOINT_TANGENT_TOL_DEG,
            "pass": passed,
        })

    return {"pass": all_pass, "joints": joint_results}


def verify_permitted_contacts(
    roller_mesh: GlbMesh,
    brake_mesh: GlbMesh,
    rail_feat: Dict[str, Any],
    climber_samples: Dict[str, Any],
    baseline_frames: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Check (b): Verifies permitted tangent contacts using ACTUAL GLB vertices:
      - Roller treads tangent to |x| = 3.8000 m (gap = 0.0000 m, zero rail penetration across 301 frames)
      - Brake pads at |z| = 1.070 m open (0.220 m gap) and |z| = 0.850 m clamped (0.000 m contact)
    """
    # 1. Roller GLB measurements
    r_mesh_max = max(math.hypot(v[0], v[1]) for v in roller_mesh.vertices)
    r_z_min = min(v[2] for v in roller_mesh.vertices)
    r_z_max = max(v[2] for v in roller_mesh.vertices)

    rail_pos_x = rail_feat["pos_workface_x_m"]
    rail_neg_x = rail_feat["neg_workface_x_m"]
    rail_pos_z = rail_feat["cheek_pos_z_m"]
    rail_neg_z = rail_feat["cheek_neg_z_m"]

    # Check exact analytical tread radius contact & discrete rotated vertex non-penetration
    roller_axle_abs_x = 3.10
    envelope_pos_x = roller_axle_abs_x + r_mesh_max
    envelope_neg_x = -(roller_axle_abs_x + r_mesh_max)
    gap_pos_x = rail_pos_x - envelope_pos_x
    gap_neg_x = envelope_neg_x - rail_neg_x

    # Verify rotated vertices across sampled poses & full 301 frames (worst intrusion into rail)
    max_vertex_intrusion_m = 0.0
    max_vertex_chord_gap_m = 0.0
    # Sample rim vertices (r > 0.99 * r_mesh_max) for ultra-fast exact 301-frame rotation check
    rim_xy = [(v[0], v[1]) for v in roller_mesh.vertices if math.hypot(v[0], v[1]) > r_mesh_max - 1e-3]
    for fr in baseline_frames:
        for side_sign, rad in ((1, fr["wheelRadRight"]), (-1, fr["wheelRadLeft"])):
            c_ang = math.cos(rad)
            s_ang = math.sin(rad)
            if side_sign > 0:
                vx_max = max(roller_axle_abs_x + (x * c_ang - y * s_ang) for x, y in rim_xy)
                intrusion = max(0.0, vx_max - rail_pos_x)
                chord_gap = max(0.0, rail_pos_x - vx_max)
            else:
                vx_min = min(-roller_axle_abs_x + (x * c_ang - y * s_ang) for x, y in rim_xy)
                intrusion = max(0.0, rail_neg_x - vx_min)
                chord_gap = max(0.0, vx_min - rail_neg_x)
            if intrusion > max_vertex_intrusion_m:
                max_vertex_intrusion_m = intrusion
            if chord_gap > max_vertex_chord_gap_m:
                max_vertex_chord_gap_m = chord_gap

    roller_pass = (
        abs(r_mesh_max - 0.70) < 0.002
        and abs(gap_pos_x) < 0.002
        and abs(gap_neg_x) < 0.002
        and max_vertex_intrusion_m < 0.001
    )

    # 2. Brake pad GLB contact checks at start hold (t=0.0), open cruise (t=5.0), arrived hold (t=10.0)
    brake_states: Dict[str, Any] = {}
    for label, t_key, expected_z, expected_gap in (
        ("start_clamped", "0", 0.850, 0.000),
        ("cruise_open", "5", 1.070, 0.220),
        ("stop_clamped", "10", 0.850, 0.000),
    ):
        sample = climber_samples[t_key]
        pad_insts = [ci for ci in sample["climberInstances"] if ci["climberPart"] == "brake"]
        pad_inner_zs: List[float] = []
        pad_gaps: List[float] = []
        max_pen = 0.0
        for pi in pad_insts:
            tverts = brake_mesh.transformed_vertices(pi["modelMat"])
            if pi["cheekZ"] > 0:
                inner_z = min(v[2] for v in tverts)
                gap = inner_z - rail_pos_z
            else:
                inner_z = max(v[2] for v in tverts)
                gap = rail_neg_z - inner_z
            pad_inner_zs.append(abs(inner_z))
            pad_gaps.append(gap)
            if gap < 0.0:
                max_pen = max(max_pen, -gap)

        min_inner_z = min(pad_inner_zs)
        max_inner_z = max(pad_inner_zs)
        min_gap = min(pad_gaps)
        max_gap = max(pad_gaps)
        st_pass = (
            abs(min_inner_z - expected_z) < CONTACT_GAP_TOL_M
            and abs(max_inner_z - expected_z) < CONTACT_GAP_TOL_M
            and abs(min_gap - expected_gap) < CONTACT_GAP_TOL_M
            and max_pen < 0.001
        )
        brake_states[label] = {
            "t_s": float(t_key),
            "pad_count": len(pad_insts),
            "measured_inner_abs_z_min_m": round(min_inner_z, 6),
            "measured_inner_abs_z_max_m": round(max_inner_z, 6),
            "expected_inner_abs_z_m": expected_z,
            "measured_gap_min_m": round(min_gap, 6),
            "measured_gap_max_m": round(max_gap, 6),
            "expected_gap_m": expected_gap,
            "max_penetration_m": round(max_pen, 6),
            "pass": st_pass,
        }

    brake_pass = all(v["pass"] for v in brake_states.values())

    return {
        "pass": roller_pass and brake_pass,
        "rollers": {
            "glb_measured_outer_radius_m": round(r_mesh_max, 6),
            "glb_axial_z_range_m": [round(r_z_min, 6), round(r_z_max, 6)],
            "glb_rail_workface_posX_m": round(rail_pos_x, 6),
            "glb_rail_workface_negX_m": round(rail_neg_x, 6),
            "tread_envelope_posX_m": round(envelope_pos_x, 6),
            "tread_envelope_negX_m": round(envelope_neg_x, 6),
            "tangent_gap_posX_m": round(gap_pos_x, 6),
            "tangent_gap_negX_m": round(gap_neg_x, 6),
            "max_rotated_vertex_intrusion_301f_m": round(max_vertex_intrusion_m, 6),
            "max_polygon_chord_sagitta_301f_m": round(max_vertex_chord_gap_m, 6),
            "pass": roller_pass,
        },
        "brake_pads": {
            "glb_rail_cheek_posZ_m": round(rail_pos_z, 6),
            "glb_rail_cheek_negZ_m": round(rail_neg_z, 6),
            "states": brake_states,
            "pass": brake_pass,
        },
    }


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


def sweep_bvh_clearance(
    bvh_climber: BvhNode,
    bvh_obstacle: BvhNode,
    samples: Sequence[Tuple[float, float]],
    gate_m: float = FORBIDDEN_CLEARANCE_GATE_M,
) -> Dict[str, Any]:
    """
    Sweeps climber BVH along (t_s, y_m) samples against static obstacle BVH using
    exact dual-tree branch-and-bound. Uses a 100% exact mathematical XZ-distance
    lower bound (||p_a + (0,y,0) - p_b||_3D >= ||p_a - p_b||_XZ) after probing the
    nearest sample to prune triangles that can never improve the global minimum.
    """
    if not samples:
        return {
            "min_clearance_m": float("inf"),
            "min_clearance_t_s": 0.0,
            "min_clearance_y_m": 0.0,
            "triangle_intersections_count": 0,
            "gate_min_m": gate_m,
            "pass": True,
        }

    # 1. Probe sample closest to obstacle Y-center to get an immediate tight exact upper bound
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

    # 2. Exact XZ-lower-bound triangle pruning: any triangle whose XZ distance to the
    #    other mesh exceeds probe_d can NEVER achieve 3D distance <= probe_d at ANY y.
    cap_d2 = (probe_d + 1e-6) * (probe_d + 1e-6)
    climber_kept = [
        t for t, b in _collect_bvh_tris(bvh_climber)
        if bvh_min_xz_dist2_box(b, bvh_obstacle, cap_d2) < cap_d2
    ]
    obstacle_kept = [
        t for t, b in _collect_bvh_tris(bvh_obstacle)
        if bvh_min_xz_dist2_box(b, bvh_climber, cap_d2) < cap_d2
    ]
    bvh_a = build_bvh(climber_kept, leaf_size=4) if climber_kept else None
    bvh_b = build_bvh(obstacle_kept, leaf_size=4) if obstacle_kept else None

    min_dist = probe_d
    min_t = probe_t
    min_y = probe_y
    any_hit = False
    hit_count = 0

    if bvh_a is not None and bvh_b is not None:
        # Sweep all chronological samples (skipping duplicate hold-window y values)
        seen_y: set[int] = set()
        for t_s, y_m in samples:
            y_key = int(round(y_m * 1e6))
            if y_key in seen_y:
                continue
            seen_y.add(y_key)

            ub_d2 = (min_dist + 1e-9) * (min_dist + 1e-9)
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
            if d < min_dist - 1e-9 or (abs(d - min_dist) <= 1e-9 and t_s < min_t):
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


def build_ring_crossing_samples(
    frames: Sequence[Dict[str, Any]],
    ring_y: float = 0.0,
    half_window: float = 10.4,
    dense_step_m: float = 0.20,
) -> List[Tuple[float, float]]:
    """
    Combines all 301 discrete trajectory frames (t = 0..10 s) with dense spatial sub-samples
    across the exact ring crossing window y in [ring_y - 10.4, ring_y + 10.4] m.
    """
    samples: List[Tuple[float, float]] = [(fr["t"], fr["y"]) for fr in frames]

    # Interpolate exact timestamps for dense Y steps inside ring crossing
    y_lo = ring_y - half_window
    y_hi = ring_y + half_window
    f_pairs = [(fr["t"], fr["y"]) for fr in frames]
    # Add dense sub-samples whenever trajectory traverses [y_lo, y_hi]
    for i in range(len(f_pairs) - 1):
        t0, y0 = f_pairs[i]
        t1, y1 = f_pairs[i + 1]
        seg_min = min(y0, y1)
        seg_max = max(y0, y1)
        if seg_max < y_lo or seg_min > y_hi:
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
    asm_baseline: Dict[str, Any],
    asm_change1: Dict[str, Any],
    asm_change2: Dict[str, Any],
    baseline_frames: Sequence[Dict[str, Any]],
    change1_frames: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """Check (c): Exact 3D BVH swept-envelope clearance audit across all 300 frames + ring crossings."""
    bvh_climber = build_bvh(meshes["climber_body"].triangles)
    assert bvh_climber is not None

    # Partition segment & ring triangles directly from GLB meshes
    seg_rail_local, seg_truss_local = partition_segment_triangles(meshes["standard_segment_core"])
    ring_bore_local, ring_saddle_local = partition_ring_triangles(meshes["coupling_ring"], is_shrunk_ce=False)

    # Assemble world-space static obstacle BVHs for Baseline (seg_0 + seg_1 + ring_0 + tether_0 + cladding)
    def collect_world_tris(asm_data: Dict[str, Any], pred, local_tris: Sequence[Tri]) -> List[Tri]:
        out: List[Tri] = []
        for inst in asm_data["instances"]:
            if pred(inst):
                mat = inst["modelMat"]
                for a, b, c in local_tris:
                    out.append((
                        mat4_transform_point(mat, a),
                        mat4_transform_point(mat, b),
                        mat4_transform_point(mat, c),
                    ))
        return out

    bvh_tether = build_bvh(meshes["tether_core"].triangles)
    bvh_rails_base = build_bvh(collect_world_tris(asm_baseline, lambda i: i["isSegmentCore"], seg_rail_local))
    bvh_truss_base = build_bvh(collect_world_tris(asm_baseline, lambda i: i["isSegmentCore"], seg_truss_local))
    bvh_ring0_bore = build_bvh(collect_world_tris(asm_baseline, lambda i: i["isRing"], ring_bore_local))
    bvh_ring0_saddle = build_bvh(collect_world_tris(asm_baseline, lambda i: i["isRing"], ring_saddle_local))
    bvh_ring0_full = build_bvh(collect_world_tris(asm_baseline, lambda i: i["isRing"], meshes["coupling_ring"].triangles))
    bvh_clad_bone = build_bvh(collect_world_tris(asm_baseline, lambda i: i["isCladding"], meshes["cladding_bone_ceramic_v1"].triangles))

    # Change 2 ochre cladding on seg_1
    ochre_tris_ch2 = []
    for inst in asm_change2["instances"]:
        if inst["isCladding"]:
            m = meshes[inst["prototype"]]
            ochre_tris_ch2.extend(m.transformed(inst["modelMat"]))
    bvh_clad_ch2 = build_bvh(ochre_tris_ch2)

    assert bvh_tether and bvh_rails_base and bvh_truss_base and bvh_ring0_bore and bvh_ring0_full and bvh_clad_bone and bvh_clad_ch2

    base_samples = build_ring_crossing_samples(baseline_frames, ring_y=0.0, half_window=10.4, dense_step_m=0.20)
    ring0_only = [(t, y) for t, y in base_samples if -10.5 <= y <= 10.5]

    checks: Dict[str, Any] = {}
    checks["climber_body_vs_tether_ribbon"] = sweep_bvh_clearance(bvh_climber, bvh_tether, base_samples)
    checks["climber_body_vs_dual_rails"] = sweep_bvh_clearance(bvh_climber, bvh_rails_base, base_samples)
    checks["climber_body_vs_ring0_inner_bore"] = sweep_bvh_clearance(bvh_climber, bvh_ring0_bore, base_samples)
    if bvh_ring0_saddle is not None:
        checks["climber_body_vs_ring0_rail_saddles"] = sweep_bvh_clearance(bvh_climber, bvh_ring0_saddle, base_samples)
    checks["climber_body_vs_ring0_complete_glb"] = sweep_bvh_clearance(bvh_climber, bvh_ring0_full, base_samples)
    checks["climber_body_vs_truss_columns_and_frame"] = sweep_bvh_clearance(bvh_climber, bvh_truss_base, base_samples)
    checks["climber_body_vs_cladding_baseline"] = sweep_bvh_clearance(bvh_climber, bvh_clad_bone, base_samples)
    checks["climber_body_vs_cladding_change2_ochre"] = sweep_bvh_clearance(bvh_climber, bvh_clad_ch2, base_samples)

    # Also verify 4 guide rollers vs ring0 bore, ring0 rail-saddles, and tether during ring crossing!
    # Build combined 4-roller local cluster at their axle positions (rotationally invariant outer cylinder envelope
    # plus exact rotated check at ring crossing y=0 & y=±4.2)
    roller_cluster_tris: List[Tri] = []
    for rd in (
        (-3.10, -4.20, 0.0),
        (-3.10, +4.20, 0.0),
        (+3.10, -4.20, 0.0),
        (+3.10, +4.20, 0.0),
    ):
        rmat = mat4_from_trs(translation=rd)
        roller_cluster_tris.extend(meshes["climber_roller_wheel"].transformed(rmat))
    bvh_rollers = build_bvh(roller_cluster_tris)
    assert bvh_rollers is not None

    checks["rollers_vs_ring0_inner_bore"] = sweep_bvh_clearance(bvh_rollers, bvh_ring0_bore, ring0_only)
    if bvh_ring0_saddle is not None:
        checks["rollers_vs_ring0_rail_saddles"] = sweep_bvh_clearance(bvh_rollers, bvh_ring0_saddle, ring0_only)
    checks["rollers_vs_tether_ribbon"] = sweep_bvh_clearance(bvh_rollers, bvh_tether, ring0_only)

    # Open brake pads during ring crossing (innerZ = 1.070 m) vs ring0_full
    open_pad_tris: List[Tri] = []
    for side_x in (-4.15, 4.15):
        for y_off in (-1.60, 1.60):
            for cheek_z in (1, -1):
                rot = (0.0, 1.0, 0.0, 0.0) if cheek_z < 0 else None  # 180 deg around Y
                pmat = mat4_from_trs(translation=(side_x, y_off, cheek_z * 1.070), rotation_xyzw=rot)
                open_pad_tris.extend(meshes["climber_brake_pad"].transformed(pmat))
    bvh_open_pads = build_bvh(open_pad_tris)
    assert bvh_open_pads is not None
    # Note: open brake pads intentionally straddle rails right next to saddles (|x|<=4.70 vs saddle 4.75, |z|>=1.07 vs saddle 1.05 -> 0.05m+ positive clearance, zero intersection!)
    checks["open_brake_pads_vs_ring0_complete_glb"] = sweep_bvh_clearance(
        bvh_open_pads, bvh_ring0_full, ring0_only, gate_m=0.020
    )

    # Change 1: 3-segment extended climb (+28 -> +72 across ring_1 at y = +48.0 m)
    bvh_ring1_full = build_bvh(
        collect_world_tris(asm_change1, lambda i: i["id"] == "ring_1", meshes["coupling_ring"].triangles)
    )
    assert bvh_ring1_full is not None
    ch1_samples = build_ring_crossing_samples(change1_frames, ring_y=48.0, half_window=10.4, dense_step_m=0.20)
    checks["change1_climber_body_vs_ring1_complete_glb"] = sweep_bvh_clearance(bvh_climber, bvh_ring1_full, ch1_samples)

    all_pass = all(c["pass"] for c in checks.values())
    return {
        "pass": all_pass,
        "baseline_samples_evaluated": len(base_samples),
        "ring0_crossing_samples_evaluated": len(ring0_only),
        "checks": checks,
    }


def verify_kinematics_parity(node_data: Dict[str, Any]) -> Dict[str, Any]:
    """Check (d): Verifies Node.js elevator_math.js kinematics & independent Python parity."""
    results: Dict[str, Any] = {}
    all_pass = True

    for key, tdata in node_data["trips"].items():
        y0 = tdata["yStart"]
        y1 = tdata["yTarget"]
        direction = 1.0 if y1 >= y0 else -1.0
        frames = tdata["frames"]

        max_y_diff = 0.0
        max_v_diff = 0.0
        max_theta_diff = 0.0
        max_noslip_err = 0.0
        max_brake_diff = 0.0
        monotone_ok = True
        prev_y = y0

        for fr in frames:
            py = py_eval_trip(fr["t"], y0, y1)
            max_y_diff = max(max_y_diff, abs(fr["y"] - py["y"]))
            max_v_diff = max(max_v_diff, abs(fr["v"] - py["v"]))
            max_theta_diff = max(
                max_theta_diff,
                abs(fr["wheelRadRight"] - py["wheelRadRight"]),
                abs(fr["wheelRadLeft"] - py["wheelRadLeft"]),
            )
            max_noslip_err = max(
                max_noslip_err,
                abs(fr["wheelRadRight"] - (-fr["s"] / 0.70)),
                abs(fr["wheelRadLeft"] - (fr["s"] / 0.70)),
                abs(abs(fr["wheelRadRight"]) - abs(fr["s"]) / 0.70),
            )
            max_brake_diff = max(max_brake_diff, abs(fr["brakeClamp"] - py["brakeClamp"]))
            if (fr["y"] - prev_y) * direction < -1e-12:
                monotone_ok = False
            prev_y = fr["y"]

        passed = (
            tdata["stoppingErrorAtTStopM"] < 1e-6
            and tdata["stoppingErrorAtEndM"] < 1e-6
            and tdata["integralErrorM"] < 1e-9
            and tdata["zeroEndTeleport"]
            and tdata["scrubBitExact"]
            and tdata["pauseHoldsPosition"]
            and tdata["resetReturnsToStart"]
            and monotone_ok
            and max_noslip_err < 1e-11
            and max_y_diff < 1e-11
            and max_theta_diff < 1e-11
            and max_brake_diff < 1e-11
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
            "no_slip_wheel_parity_max_err_rad": max_noslip_err,
            "monotonic": monotone_ok,
            "zero_end_frame_teleport": tdata["zeroEndTeleport"],
            "scrub_bit_exact_deterministic": tdata["scrubBitExact"],
            "pause_holds_position": tdata["pauseHoldsPosition"],
            "reset_returns_to_start": tdata["resetReturnsToStart"],
            "python_vs_js_max_y_diff_m": max_y_diff,
            "python_vs_js_max_v_diff_m_s": max_v_diff,
            "python_vs_js_max_wheel_diff_rad": max_theta_diff,
            "python_vs_js_max_brake_diff": max_brake_diff,
            "pass": passed,
        }

    return {"pass": all_pass, "trips": results}


def verify_modular_changes(node_data: Dict[str, Any]) -> Dict[str, Any]:
    """Verifies Change 1 (+1 seg), Change 2 (cladding swap invariance), Change 3 (relocated stop)."""
    base = node_data["assemblies"]["baseline"]
    ch1 = node_data["assemblies"]["change1"]
    ch2 = node_data["assemblies"]["change2"]
    ch3 = node_data["assemblies"]["change3"]

    # Change 1: +1 segment (seg_2, ring_1, seg_2_cladding, dock_seg2_upper)
    ch1_ids = {i["id"] for i in ch1["instances"]}
    ch1_ok = (
        len(ch1["joints"]) == 2
        and all(j["withinTolerance"] for j in ch1["joints"])
        and "seg_2" in ch1_ids
        and "ring_1" in ch1_ids
        and "seg_2_cladding" in ch1_ids
        and ch1["isStartLegal"]
        and ch1["isTargetLegal"]
    )

    # Change 2: ONLY seg_1_cladding prototype changes; every other instance is bit-exact invariant
    base_map = {i["id"]: i for i in base["instances"]}
    ch2_map = {i["id"]: i for i in ch2["instances"]}
    changed_ids = []
    for iid, binst in base_map.items():
        cinst = ch2_map.get(iid)
        if cinst is None or cinst["prototype"] != binst["prototype"] or cinst["modelMat"] != binst["modelMat"]:
            changed_ids.append(iid)
    ch2_ok = (
        set(base_map.keys()) == set(ch2_map.keys())
        and changed_ids == ["seg_1_cladding"]
        and ch2_map["seg_1_cladding"]["prototype"] == "cladding_ochre_service_v1"
        and ch2_map["seg_0_cladding"]["prototype"] == "cladding_bone_ceramic_v1"
    )

    # Change 3: Relocate target stop -28 -> +14 without altering static assembly
    base_static = [(i["id"], i["prototype"], i["modelMat"]) for i in base["instances"] if not i["isClimber"]]
    ch3_static = [(i["id"], i["prototype"], i["modelMat"]) for i in ch3["instances"] if not i["isClimber"]]
    ch3_ok = (
        base_static == ch3_static
        and ch3["tripMeta"]["yStart"] == -28.0
        and ch3["tripMeta"]["yTarget"] == 14.0
        and ch3["isStartLegal"]
        and ch3["isTargetLegal"]
    )

    return {
        "pass": ch1_ok and ch2_ok and ch3_ok,
        "change_1_extend_segment": {
            "num_segments": ch1["config"]["numSegments"],
            "joint_count": len(ch1["joints"]),
            "has_seg_2_and_ring_1": ("seg_2" in ch1_ids and "ring_1" in ch1_ids),
            "target_legal": ch1["isTargetLegal"],
            "pass": ch1_ok,
        },
        "change_2_swap_cladding": {
            "changed_instance_ids": changed_ids,
            "seg_0_cladding_prototype": ch2_map["seg_0_cladding"]["prototype"],
            "seg_1_cladding_prototype": ch2_map["seg_1_cladding"]["prototype"],
            "pass": ch2_ok,
        },
        "change_3_relocate_stop": {
            "static_assembly_bit_exact_invariant": base_static == ch3_static,
            "trip_start_y_m": ch3["tripMeta"]["yStart"],
            "trip_target_y_m": ch3["tripMeta"]["yTarget"],
            "target_legal": ch3["isTargetLegal"],
            "pass": ch3_ok,
        },
    }


def verify_counterexamples(
    meshes: Dict[str, GlbMesh],
    node_data: Dict[str, Any],
    rail_feat: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Check (e): BOTH injected failure counterexamples MUST FAIL cleanly!
      - CE1 (ce_shrunk_ring_bore): reads actual ce_coupling_ring_shrunk_bore.glb and catches
        triangle-triangle intersections + negative bore clearance with climber hull & rollers.
      - CE2 (ce_misaligned_rail): dx=+0.65m + 3.5deg on seg_1 and catches joint mismatch +
        rail tangent angle + roller rail-contact failure (air gap detachment & rail penetration).
    """
    bvh_climber = build_bvh(meshes["climber_body"].triangles)
    assert bvh_climber is not None

    # ---- CE1: Shrunk Ring Bore (ce_coupling_ring_shrunk_bore.glb) ----
    ce1_ring = meshes["ce_coupling_ring_shrunk_bore"]
    bvh_ce1_ring = build_bvh(ce1_ring.triangles)
    assert bvh_ce1_ring is not None

    base_frames = node_data["trips"]["baseline"]["frames"]
    ring0_samples = build_ring_crossing_samples(base_frames, ring_y=0.0, half_window=10.4, dense_step_m=0.50)
    ring0_samples = [(t, y) for t, y in ring0_samples if -10.5 <= y <= 10.5]

    ce1_max_hits = 0
    ce1_worst_t = 0.0
    ce1_worst_y = 0.0
    for t_s, y_m in ring0_samples:
        hits = bvh_count_intersections(bvh_climber, bvh_ce1_ring, dy_a=y_m, max_count=2000)
        if hits > ce1_max_hits:
            ce1_max_hits = hits
            ce1_worst_t = t_s
            ce1_worst_y = y_m

    # Also sweep ALL 4 guide rollers across ring0_samples against shrunk ring bore!
    roller_cluster_tris_ce1: List[Tri] = []
    roller_cluster_verts_ce1: List[Vec3] = []
    for rd in ((-3.10, -4.20, 0.0), (-3.10, +4.20, 0.0), (+3.10, -4.20, 0.0), (+3.10, +4.20, 0.0)):
        rmat = mat4_from_trs(translation=rd)
        roller_cluster_tris_ce1.extend(meshes["climber_roller_wheel"].transformed(rmat))
        roller_cluster_verts_ce1.extend(meshes["climber_roller_wheel"].transformed_vertices(rmat))
    bvh_rollers_ce1 = build_bvh(roller_cluster_tris_ce1)
    assert bvh_rollers_ce1 is not None

    ce1_roller_max_hits = 0
    ce1_roller_worst_t = 0.0
    ce1_roller_worst_y = 0.0
    for t_s, y_m in ring0_samples:
        rhits = bvh_count_intersections(bvh_rollers_ce1, bvh_ce1_ring, dy_a=y_m, max_count=2000)
        if rhits > ce1_roller_max_hits:
            ce1_roller_max_hits = rhits
            ce1_roller_worst_t = t_s
            ce1_roller_worst_y = y_m

    # Measure exact radial & surface-normal penetration depth directly from ce_coupling_ring_shrunk_bore.glb
    ce1_ring_y0 = ce1_ring.aabb[1]
    ce1_ring_y1 = ce1_ring.aabb[4]
    pen_hull = compute_bore_radial_penetration(
        meshes["climber_body"].vertices, ce1_worst_y, ce1_ring.triangles, ce1_ring_y0, ce1_ring_y1
    )
    pen_rollers = compute_bore_radial_penetration(
        roller_cluster_verts_ce1, ce1_roller_worst_y, ce1_ring.triangles, ce1_ring_y0, ce1_ring_y1
    )
    min_signed_clearance = min(pen_hull["signed_clearance_m"], pen_rollers["signed_clearance_m"])

    ce1_geometry_passed = (
        ce1_max_hits == 0
        and ce1_roller_max_hits == 0
        and min_signed_clearance > FORBIDDEN_CLEARANCE_GATE_M
    )
    ce1_caught_cleanly = (
        (not ce1_geometry_passed)
        and ce1_max_hits > 0
        and ce1_roller_max_hits > 0
        and pen_hull["signed_clearance_m"] < -0.05
        and pen_rollers["signed_clearance_m"] < -0.10
    )

    ce1_report = {
        "glb_file": ce1_ring.summary()["file"],
        "glb_triangles": len(ce1_ring.triangles),
        "worst_hull_collision_t_s": round(ce1_worst_t, 4),
        "worst_hull_collision_y_m": round(ce1_worst_y, 4),
        "climber_hull_triangle_intersections_count": ce1_max_hits,
        "worst_roller_collision_t_s": round(ce1_roller_worst_t, 4),
        "worst_roller_collision_y_m": round(ce1_roller_worst_y, 4),
        "roller_triangle_intersections_count": ce1_roller_max_hits,
        "hull_bore_penetration": pen_hull,
        "roller_bore_penetration": pen_rollers,
        "min_signed_clearance_m": round(min_signed_clearance, 6),
        "geometry_check_passed": ce1_geometry_passed,
        "expected_geometry_check_passed": False,
        "counterexample_caught_cleanly": ce1_caught_cleanly,
    }

    # ---- CE2: Misaligned Rail (dx = +0.65 m, tilt = 3.5 deg on seg_1) ----
    asm_ce2 = node_data["assemblies"]["ce2"]
    ce2_joints = verify_joints_from_glb(asm_ce2, rail_feat)
    j0 = ce2_joints["joints"][0]

    # Measure roller rail-contact failure on misaligned seg_1 (both detachment air gap & penetration!)
    seg1_inst = next(i for i in asm_ce2["instances"] if i["id"] == "seg_1")
    m_seg1 = seg1_inst["modelMat"]
    inv_seg1 = mat4_invert_rigid(m_seg1)
    r_mesh_max = max(math.hypot(v[0], v[1]) for v in meshes["climber_roller_wheel"].vertices)
    rail_pos_x = rail_feat["pos_workface_x_m"]
    rail_neg_x = rail_feat["neg_workface_x_m"]

    max_air_gap_m = 0.0
    max_rail_pen_m = 0.0
    worst_contact_y = 0.0
    worst_contact_t = 0.0

    for fr in base_frames:
        y_c = fr["y"]
        for ax_x, ax_y in ((-3.10, -4.20), (-3.10, 4.20), (3.10, -4.20), (3.10, 4.20)):
            wy = y_c + ax_y
            if wy <= 0.5:
                continue  # only rollers traveling on misaligned seg_1
            loc = mat4_transform_point(inv_seg1, (ax_x, wy, 0.0))
            if ax_x > 0:
                # Right roller tread outer X in seg_1 local space = loc[0] + R_wheel vs rail_pos_x
                gap = rail_pos_x - (loc[0] + r_mesh_max)
            else:
                # Left roller tread outer X in seg_1 local space = loc[0] - R_wheel vs rail_neg_x
                gap = (loc[0] - r_mesh_max) - rail_neg_x
            if gap > max_air_gap_m:
                max_air_gap_m = gap
                worst_contact_y = y_c
                worst_contact_t = fr["t"]
            if -gap > max_rail_pen_m:
                max_rail_pen_m = -gap
                worst_contact_y = y_c
                worst_contact_t = fr["t"]

    # Also run exact 3D BVH intersection count between climber_body + rollers and tilted seg_1 rails
    seg_rail_local, _ = partition_segment_triangles(meshes["standard_segment_core"])
    seg1_rail_world = [
        (mat4_transform_point(m_seg1, a), mat4_transform_point(m_seg1, b), mat4_transform_point(m_seg1, c))
        for a, b, c in seg_rail_local
    ]
    bvh_seg1_rail = build_bvh(seg1_rail_world)
    assert bvh_seg1_rail is not None
    ce2_hull_rail_hits = bvh_count_intersections(bvh_climber, bvh_seg1_rail, dy_a=28.0, max_count=2000)

    roller_cluster_tris: List[Tri] = []
    for rd in ((-3.10, -4.20, 0.0), (-3.10, +4.20, 0.0), (+3.10, -4.20, 0.0), (+3.10, +4.20, 0.0)):
        roller_cluster_tris.extend(meshes["climber_roller_wheel"].transformed(mat4_from_trs(translation=rd)))
    bvh_rollers = build_bvh(roller_cluster_tris)
    assert bvh_rollers is not None
    ce2_roller_rail_hits = bvh_count_intersections(bvh_rollers, bvh_seg1_rail, dy_a=28.0, max_count=2000)

    joint_failed = not ce2_joints["pass"]
    roller_contact_failed = (max_air_gap_m > 0.05 or max_rail_pen_m > 0.05 or ce2_roller_rail_hits > 0)
    ce2_geometry_passed = (not joint_failed) and (not roller_contact_failed) and (ce2_hull_rail_hits == 0)
    ce2_caught_cleanly = (
        joint_failed
        and j0["glb_center_endpoint_misalignment_m"] > 0.50
        and j0["glb_rail_tangent_deviation_deg"] > 3.0
        and roller_contact_failed
    )

    ce2_report = {
        "fault_injected": {"segment": "seg_1", "dx_m": 0.65, "tilt_deg": 3.5},
        "joint_0_glb_center_misalignment_m": j0["glb_center_endpoint_misalignment_m"],
        "joint_0_glb_rail_max_misalignment_m": j0["glb_rail_max_endpoint_misalignment_m"],
        "joint_0_glb_tangent_deviation_deg": j0["glb_rail_tangent_deviation_deg"],
        "joint_check_passed": ce2_joints["pass"],
        "roller_max_detachment_air_gap_m": round(max_air_gap_m, 6),
        "roller_max_rail_penetration_m": round(max_rail_pen_m, 6),
        "worst_contact_t_s": round(worst_contact_t, 4),
        "worst_contact_y_m": round(worst_contact_y, 4),
        "roller_vs_misaligned_rail_intersections_at_y28m": ce2_roller_rail_hits,
        "climber_hull_vs_misaligned_rail_intersections_at_y28m": ce2_hull_rail_hits,
        "roller_contact_check_passed": not roller_contact_failed,
        "geometry_check_passed": ce2_geometry_passed,
        "expected_geometry_check_passed": False,
        "counterexample_caught_cleanly": ce2_caught_cleanly,
    }

    return {
        "pass": ce1_caught_cleanly and ce2_caught_cleanly,
        "ce_shrunk_ring_bore": ce1_report,
        "ce_misaligned_rail": ce2_report,
    }


# =============================================================================
# 8. Main Entrypoint
# =============================================================================

def load_all_required_glbs(spec: Dict[str, Any]) -> Tuple[Dict[str, GlbMesh], List[str]]:
    gc = spec["geometry_contract"]
    required = {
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
    missing = [f"{k}: {p}" for k, p in required.items() if not p.exists()]
    if missing:
        return {}, missing

    meshes: Dict[str, GlbMesh] = {}
    for proto_id, path in required.items():
        meshes[proto_id] = parse_glb(path, name=proto_id)
    return meshes, []


def main() -> int:
    t0 = time.perf_counter()
    if not SPEC_PATH.exists():
        print(f"[ERROR] Missing spec file: {SPEC_PATH}", file=sys.stderr)
        return 2
    if not MATH_JS_PATH.exists():
        print(f"[ERROR] Missing JS math module: {MATH_JS_PATH}", file=sys.stderr)
        return 2

    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))

    # Always run Node.js math parity first (works even before GLBs exist)
    node_data = run_node_bridge()
    kinematics_report = verify_kinematics_parity(node_data)
    changes_report = verify_modular_changes(node_data)

    meshes, missing = load_all_required_glbs(spec)
    if missing:
        print("[BLOCKED] Cannot complete full GLB geometry audit; missing GLB files:", file=sys.stderr)
        for item in missing:
            print(f"  - {item}", file=sys.stderr)
        print(
            f"[INFO] Node kinematics parity check: {'PASS' if kinematics_report['pass'] else 'FAIL'} "
            f"| Modular changes check: {'PASS' if changes_report['pass'] else 'FAIL'}",
            file=sys.stderr,
        )
        return 3

    # Extract actual rail geometry features from standard_segment_core.glb
    seg_rail_local, _ = partition_segment_triangles(meshes["standard_segment_core"])
    rail_feat = extract_rail_features_from_glb(seg_rail_local)

    # (a) Segment joint continuity (Baseline 2-seg & Change 1 3-seg)
    joints_baseline = verify_joints_from_glb(node_data["assemblies"]["baseline"], rail_feat)
    joints_change1 = verify_joints_from_glb(node_data["assemblies"]["change1"], rail_feat)
    joints_report = {
        "pass": joints_baseline["pass"] and joints_change1["pass"],
        "glb_measured_rail_features": {
            "workface_posX_m": round(rail_feat["pos_workface_x_m"], 6),
            "workface_negX_m": round(rail_feat["neg_workface_x_m"], 6),
            "outer_posX_m": round(rail_feat["pos_outer_x_m"], 6),
            "outer_negX_m": round(rail_feat["neg_outer_x_m"], 6),
            "brake_cheek_posZ_m": round(rail_feat["cheek_pos_z_m"], 6),
            "brake_cheek_negZ_m": round(rail_feat["cheek_neg_z_m"], 6),
            "y_local_range_m": [round(rail_feat["y_min_m"], 6), round(rail_feat["y_max_m"], 6)],
        },
        "baseline_2_segments": joints_baseline,
        "change_1_3_segments": joints_change1,
    }

    # (b) Permitted tangent contacts
    contacts_report = verify_permitted_contacts(
        meshes["climber_roller_wheel"],
        meshes["climber_brake_pad"],
        rail_feat,
        node_data["climberSamples"],
        node_data["trips"]["baseline"]["frames"],
    )

    # (c) Forbidden surface minimum clearances across 300 frames + ring crossing
    clearances_report = verify_forbidden_clearances(
        meshes,
        node_data["assemblies"]["baseline"],
        node_data["assemblies"]["change1"],
        node_data["assemblies"]["change2"],
        node_data["trips"]["baseline"]["frames"],
        node_data["trips"]["change1"]["frames"],
    )

    # (e) Injected failure counterexamples (BOTH MUST FAIL cleanly)
    counterexamples_report = verify_counterexamples(meshes, node_data, rail_feat)

    elapsed_s = round(time.perf_counter() - t0, 3)
    overall_pass = (
        joints_report["pass"]
        and contacts_report["pass"]
        and clearances_report["pass"]
        and kinematics_report["pass"]
        and changes_report["pass"]
        and counterexamples_report["pass"]
    )

    audit = {
        "schema_version": "1.0.0",
        "experiment_id": spec.get("experiment_id", "H4_SPACE_ELEVATOR_T8"),
        "overall_pass": overall_pass,
        "elapsed_s": elapsed_s,
        "glb_inventory": {k: m.summary() for k, m in meshes.items()},
        "a_joint_continuity": joints_report,
        "b_permitted_contacts": contacts_report,
        "c_forbidden_clearances": clearances_report,
        "d_kinematics_parity": kinematics_report,
        "modular_changes": changes_report,
        "e_counterexamples": counterexamples_report,
    }

    AUDIT_OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    AUDIT_OUT_PATH.write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")

    # Concise human-readable console summary
    print(f"=== Starfire H4 Geometry & Kinematics Audit ({elapsed_s:.2f}s) ===")
    print(f"  [a] Joint continuity (2-seg & 3-seg):   {'PASS' if joints_report['pass'] else 'FAIL'}")
    print(f"  [b] Permitted contacts (rollers/brake): {'PASS' if contacts_report['pass'] else 'FAIL'}")
    print(f"  [c] Forbidden clearances (300f+ring):   {'PASS' if clearances_report['pass'] else 'FAIL'}")
    for ck_name, ck in clearances_report["checks"].items():
        print(
            f"        - {ck_name:44s}: min={ck['min_clearance_m']:.4f} m @ t={ck['min_clearance_t_s']:.2f}s "
            f"(y={ck['min_clearance_y_m']:+.2f}m, hits={ck['triangle_intersections_count']}) -> {'PASS' if ck['pass'] else 'FAIL'}"
        )
    print(f"  [d] Kinematics parity (Node vs Python): {'PASS' if kinematics_report['pass'] else 'FAIL'}")
    print(f"  [+] Modular changes (Ch1/Ch2/Ch3):      {'PASS' if changes_report['pass'] else 'FAIL'}")
    ce1 = counterexamples_report["ce_shrunk_ring_bore"]
    ce2 = counterexamples_report["ce_misaligned_rail"]
    print(
        f"  [e] CE1 shrunk bore caught:             {'PASS (CAUGHT)' if ce1['counterexample_caught_cleanly'] else 'FAIL'} "
        f"(hull_clr={ce1['hull_bore_penetration']['signed_clearance_m']:.4f} m [{ce1['climber_hull_triangle_intersections_count']} hits], "
        f"roller_clr={ce1['roller_bore_penetration']['signed_clearance_m']:.4f} m [{ce1['roller_triangle_intersections_count']} hits])"
    )
    print(
        f"  [e] CE2 misaligned rail caught:         {'PASS (CAUGHT)' if ce2['counterexample_caught_cleanly'] else 'FAIL'} "
        f"(dx={ce2['joint_0_glb_center_misalignment_m']:.4f} m, tilt={ce2['joint_0_glb_tangent_deviation_deg']:.4f} deg, "
        f"roller_gap={ce2['roller_max_detachment_air_gap_m']:.4f} m, roller_pen={ce2['roller_max_rail_penetration_m']:.4f} m)"
    )
    print(f"  OVERALL AUDIT: {'PASS' if overall_pass else 'FAIL'} -> {AUDIT_OUT_PATH}")
    return 0 if overall_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
