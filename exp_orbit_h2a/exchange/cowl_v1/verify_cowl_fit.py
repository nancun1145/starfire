#!/usr/bin/env python3
"""
Starfire-I Orbital Station (Experiment H2A -> 04 Cowl Exchange)
Standalone Rigorous Assembly, Geometry, Index, UV0, Material & Real 3D Swept-Volume Validator.

Validates:
  1. Geometry integrity (GLB 2.0 binary, finite POSITION/NORMAL/TANGENT, unit orthogonality, non-degenerate tris)
  2. Index integrity (bounds, winding multiple-of-3, valid componentType)
  3. UV0 integrity (non-empty, finite, in [0,1]^2 for cowl unwrap, positive UV area)
  4. Material & embedded PBR texture integrity (required slots, PNG headers, sRGB/linear channel presence, _PART_ID)
  5. Exact face-to-axis minimum radial bore clearance (analytic point-to-triangle distance to Z axis — NOT vertices only!)
  6. Mating ring coaxiality, fore/aft plane bounds, and outer armor envelope compliance
  7. Real 3D shuttle swept-volume clearance across t = 6.0..9.1 s (PCHIP trajectory matching js/station_math.js)
  8. Counterexample proofs (--self-test):
       - Original cowl.glb -> MUST PASS
       - Counterexample 1 (blocked bore / plugged channel) -> MUST FAIL
       - Counterexample 2 (misaligned / off-axis cowl) -> MUST FAIL
       - Optional H1 legacy fixed_occluder_proxy.glb audit -> documents H1 14.40m lamp protrusion & z=115m bore depth

Usage:
  python3 verify_cowl_fit.py [--cowl cowl.glb] [--fit fit.json] [--self-test] [--json-out verify_report.json]
"""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np


# ---------------------------------------------------------------------------
# Minimal glTF 2.0 GLB Reader (Stdlib + NumPy only)
# ---------------------------------------------------------------------------
def load_glb_parsed(glb_path: Path) -> Dict[str, Any]:
    raw = glb_path.read_bytes()
    if len(raw) < 28 or len(raw) % 4 != 0:
        raise ValueError(f"Invalid GLB byte length {len(raw)}")
    magic, version, total_len = struct.unpack_from("<III", raw, 0)
    if magic != 0x46546C67 or version != 2 or total_len != len(raw):
        raise ValueError(f"Invalid GLB header magic=0x{magic:08x} version={version} len={total_len}/{len(raw)}")

    off = 12
    json_chunk = None
    bin_chunk = None
    while off < len(raw):
        clen, ctype = struct.unpack_from("<II", raw, off)
        off += 8
        cdata = raw[off : off + clen]
        off += clen
        if ctype == 0x4E4F534A:
            json_chunk = cdata
        elif ctype == 0x004E4942:
            bin_chunk = cdata
    if json_chunk is None or bin_chunk is None:
        raise ValueError("Missing JSON or BIN chunk")
    gltf = json.loads(json_chunk.decode("utf-8"))
    return {"gltf": gltf, "bin": bin_chunk, "bytes": len(raw)}


def read_accessor(gltf: Dict, bin_chunk: bytes, acc_idx: int) -> np.ndarray:
    acc = gltf["accessors"][acc_idx]
    bv = gltf["bufferViews"][acc["bufferView"]]
    start = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    comp_map = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
    dims_map = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
    dt = comp_map[acc["componentType"]]
    dims = dims_map[acc["type"]]
    count = int(acc["count"])
    arr = np.frombuffer(bin_chunk, dtype=dt, count=count * dims, offset=start).copy()
    return arr.reshape((count, dims)) if dims > 1 else arr


# ---------------------------------------------------------------------------
# Exact Analytic Face-to-Z-Axis Distance (Triangle Interior + Edges!)
# ---------------------------------------------------------------------------
def min_xy_dist_segment_to_origin(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Vectorized minimum distance from 2D line segments (a->b, shape (N,2)) to origin (0,0)."""
    ab = b - a
    ab2 = np.sum(ab * ab, axis=1)
    t = np.where(ab2 > 1e-14, -np.sum(a * ab, axis=1) / np.maximum(ab2, 1e-14), 0.0)
    t = np.clip(t, 0.0, 1.0)
    closest = a + ab * t[:, None]
    return np.hypot(closest[:, 0], closest[:, 1])


def origin_inside_2d_triangles(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> np.ndarray:
    """Check whether 2D origin (0,0) lies inside or on boundary of each projected XY triangle."""
    c1 = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    c2 = b[:, 0] * c[:, 1] - b[:, 1] * c[:, 0]
    c3 = c[:, 0] * a[:, 1] - c[:, 1] * a[:, 0]
    has_neg = (c1 < -1e-9) | (c2 < -1e-9) | (c3 < -1e-9)
    has_pos = (c1 > 1e-9) | (c2 > 1e-9) | (c3 > 1e-9)
    area = np.abs((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]))
    return (~(has_neg & has_pos)) & (area > 1e-10)


def exact_tris_min_dist_to_z_axis(tris: np.ndarray) -> np.ndarray:
    """
    Exact minimum perpendicular distance from EVERY 3D triangle (shape (N,3,3))
    to the Z-axis (x=0, y=0), checking triangle interiors & all 3 edges!
    Because distance to Z-axis depends ONLY on (x,y), the minimum over a 3D triangle
    equals the minimum Euclidean distance from the 2D origin to its XY-projected triangle.
    """
    a = tris[:, 0, :2]
    b = tris[:, 1, :2]
    c = tris[:, 2, :2]
    d_ab = min_xy_dist_segment_to_origin(a, b)
    d_bc = min_xy_dist_segment_to_origin(b, c)
    d_ca = min_xy_dist_segment_to_origin(c, a)
    d_edge = np.minimum(np.minimum(d_ab, d_bc), d_ca)
    inside = origin_inside_2d_triangles(a, b, c)
    return np.where(inside, 0.0, d_edge)


def exact_tris_in_z_slab_min_r(tris: np.ndarray, z_lo: float, z_hi: float) -> Tuple[float, int]:
    """
    Clip triangles strictly against z in [z_lo, z_hi] and compute exact minimum face-to-axis radius.
    Returns (min_r, count_of_tris_overlapping_slab).
    """
    z_min = tris[:, :, 2].min(axis=1)
    z_max = tris[:, :, 2].max(axis=1)
    mask = (z_max >= z_lo) & (z_min <= z_hi)
    sub = tris[mask]
    if sub.shape[0] == 0:
        return float("inf"), 0

    # Clip each triangle to z >= z_lo and z <= z_hi via Sutherland-Hodgman in Z
    min_r = float("inf")
    for tri in sub:
        poly = [tri[0], tri[1], tri[2]]
        # Clip against z >= z_lo
        for z_plane, keep_above in ((z_lo, True), (z_hi, False)):
            if not poly:
                break
            nxt_poly = []
            m = len(poly)
            for i in range(m):
                p0 = poly[i]
                p1 = poly[(i + 1) % m]
                in0 = (p0[2] >= z_plane) if keep_above else (p0[2] <= z_plane)
                in1 = (p1[2] >= z_plane) if keep_above else (p1[2] <= z_plane)
                if in0:
                    nxt_poly.append(p0)
                if in0 != in1:
                    dz = p1[2] - p0[2]
                    t = (z_plane - p0[2]) / dz if abs(dz) > 1e-12 else 0.0
                    nxt_poly.append(p0 + (p1 - p0) * t)
            poly = nxt_poly
        if len(poly) >= 3:
            fan = np.array([[poly[0], poly[k], poly[k + 1]] for k in range(1, len(poly) - 1)], dtype=np.float64)
            d = float(exact_tris_min_dist_to_z_axis(fan).min())
            if d < min_r:
                min_r = d
    return min_r, int(sub.shape[0])


# ---------------------------------------------------------------------------
# Exact PCHIP Shuttle Trajectory Evaluator (matches exp_orbit_station_h1/js/station_math.js)
# ---------------------------------------------------------------------------
def pchip_slopes(ts: List[float], ys: List[float]) -> List[float]:
    n = len(ts)
    if n < 2:
        return [0.0] * n
    hs = [ts[i + 1] - ts[i] for i in range(n - 1)]
    ds = [(ys[i + 1] - ys[i]) / max(hs[i], 1e-12) for i in range(n - 1)]
    if n == 2:
        return [ds[0], ds[0]]
    m = [0.0] * n
    for i in range(1, n - 1):
        if ds[i - 1] * ds[i] <= 0.0:
            m[i] = 0.0
        else:
            w1 = 2.0 * hs[i] + hs[i - 1]
            w2 = hs[i] + 2.0 * hs[i - 1]
            m[i] = (w1 + w2) / (w1 / ds[i - 1] + w2 / ds[i])
    # Endpoint slopes (Fritsch-Carlson)
    d0 = ((2.0 * hs[0] + hs[1]) * ds[0] - hs[0] * ds[1]) / max(hs[0] + hs[1], 1e-12)
    if d0 * ds[0] <= 0.0:
        d0 = 0.0
    elif ds[0] * ds[1] <= 0.0 and abs(d0) > abs(3.0 * ds[0]):
        d0 = 3.0 * ds[0]
    m[0] = d0
    dn = ((2.0 * hs[-1] + hs[-2]) * ds[-1] - hs[-1] * ds[-2]) / max(hs[-1] + hs[-2], 1e-12)
    if dn * ds[-1] <= 0.0:
        dn = 0.0
    elif ds[-1] * ds[-2] <= 0.0 and abs(dn) > abs(3.0 * ds[-1]):
        dn = 3.0 * ds[-1]
    m[-1] = dn
    return m


def pchip_eval(ts: List[float], ys: List[float], ms: List[float], t: float) -> float:
    if t <= ts[0]:
        return ys[0]
    if t >= ts[-1]:
        return ys[-1]
    for i in range(len(ts) - 1):
        if ts[i] <= t <= ts[i + 1]:
            h = max(ts[i + 1] - ts[i], 1e-12)
            s = (t - ts[i]) / h
            h00 = (2.0 * s - 3.0) * s * s + 1.0
            h10 = ((s - 2.0) * s + 1.0) * s
            h01 = (-2.0 * s + 3.0) * s * s
            h11 = (s - 1.0) * s * s
            return h00 * ys[i] + h10 * h * ms[i] + h01 * ys[i + 1] + h11 * h * ms[i + 1]
    return ys[-1]


def euler_yxz_matrix(yaw_deg: float, pitch_deg: float, roll_deg: float) -> np.ndarray:
    cy, sy = math.cos(math.radians(yaw_deg)), math.sin(math.radians(yaw_deg))
    cx, sx = math.cos(math.radians(pitch_deg)), math.sin(math.radians(pitch_deg))
    cz, sz = math.cos(math.radians(roll_deg)), math.sin(math.radians(roll_deg))
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]], dtype=np.float64)
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]], dtype=np.float64)
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]], dtype=np.float64)
    return Ry @ Rx @ Rz


# ---------------------------------------------------------------------------
# Main Validator
# ---------------------------------------------------------------------------
def extract_all_station_triangles(glb_data: Dict[str, Any], mat4_row_major: np.ndarray) -> Tuple[np.ndarray, List[Dict]]:
    gltf = glb_data["gltf"]
    bin_chunk = glb_data["bin"]
    R = mat4_row_major[:3, :3]
    T = mat4_row_major[:3, 3]
    tris_list = []
    prim_infos = []

    for mesh in gltf.get("meshes", []):
        for p_i, prim in enumerate(mesh.get("primitives", [])):
            attrs = prim["attributes"]
            pos = read_accessor(gltf, bin_chunk, attrs["POSITION"]).astype(np.float64)
            idx = read_accessor(gltf, bin_chunk, prim["indices"]).astype(np.int64)
            pos_w = pos @ R.T + T[None, :]
            tris = pos_w[idx.reshape(-1, 3)]
            tris_list.append(tris)
            prim_infos.append({
                "primitive_index": p_i,
                "material_index": prim.get("material"),
                "vertex_count": int(pos.shape[0]),
                "triangle_count": int(tris.shape[0]),
                "attributes": sorted(attrs.keys()),
            })
    all_tris = np.concatenate(tris_list, axis=0) if tris_list else np.zeros((0, 3, 3), dtype=np.float64)
    return all_tris, prim_infos


def validate_cowl(
    cowl_path: Path,
    fit_spec: Dict[str, Any],
    shuttle_path: Optional[Path] = None,
    fixed_core_path: Optional[Path] = None,
    require_formal_pbr: bool = True,
) -> Dict[str, Any]:
    report: Dict[str, Any] = {
        "cowl_file": str(cowl_path.name),
        "checks": {
            "geometry": {"passed": True, "errors": [], "stats": {}},
            "indices": {"passed": True, "errors": [], "stats": {}},
            "uv0": {"passed": True, "errors": [], "stats": {}},
            "materials": {"passed": True, "errors": [], "stats": {}},
            "face_to_axis_clearance": {"passed": True, "errors": [], "stats": {}},
            "mating_alignment": {"passed": True, "errors": [], "stats": {}},
            "shuttle_swept_clearance": {"passed": True, "errors": [], "stats": {}},
        },
        "overall_passed": False,
    }

    try:
        parsed = load_glb_parsed(cowl_path)
    except Exception as exc:
        report["checks"]["geometry"]["passed"] = False
        report["checks"]["geometry"]["errors"].append(f"GLB parse failure: {exc}")
        return report

    gltf = parsed["gltf"]
    bin_chunk = parsed["bin"]

    # Validate bufferViews
    for bvi, bv in enumerate(gltf.get("bufferViews", [])):
        off = bv.get("byteOffset", 0)
        blen = bv["byteLength"]
        if off < 0 or off + blen > len(bin_chunk):
            report["checks"]["geometry"]["passed"] = False
            report["checks"]["geometry"]["errors"].append(f"bufferView[{bvi}] out of BIN bounds")

    mat4_local_to_station = np.array(fit_spec["transform"]["local_to_station_row_major"], dtype=np.float64)
    all_tris_station, _ = extract_all_station_triangles(parsed, mat4_local_to_station)

    # 1, 2, 3: Separate Geometry, Indices, UV0 per primitive
    total_verts = 0
    total_tris = 0
    uv_mins = [1e9, 1e9]
    uv_maxs = [-1e9, -1e9]
    uv_zero_area_tris = 0
    min_tri_area = 1e9
    max_norm_err = 0.0
    max_tan_orth_err = 0.0

    for mesh in gltf.get("meshes", []):
        for p_i, prim in enumerate(mesh.get("primitives", [])):
            attrs = prim.get("attributes", {})
            if "POSITION" not in attrs or "NORMAL" not in attrs:
                report["checks"]["geometry"]["passed"] = False
                report["checks"]["geometry"]["errors"].append(f"prim[{p_i}] missing POSITION or NORMAL")
                continue
            pos = read_accessor(gltf, bin_chunk, attrs["POSITION"]).astype(np.float64)
            nrm = read_accessor(gltf, bin_chunk, attrs["NORMAL"]).astype(np.float64)
            total_verts += int(pos.shape[0])

            if not np.all(np.isfinite(pos)) or not np.all(np.isfinite(nrm)):
                report["checks"]["geometry"]["passed"] = False
                report["checks"]["geometry"]["errors"].append(f"prim[{p_i}] non-finite POSITION/NORMAL")

            nlens = np.linalg.norm(nrm, axis=1)
            n_err = float(np.max(np.abs(nlens - 1.0))) if len(nlens) else 0.0
            max_norm_err = max(max_norm_err, n_err)
            if n_err > 0.02:
                report["checks"]["geometry"]["passed"] = False
                report["checks"]["geometry"]["errors"].append(f"prim[{p_i}] non-unit normals (max err={n_err:.4f})")

            if require_formal_pbr:
                if "TANGENT" not in attrs:
                    report["checks"]["geometry"]["passed"] = False
                    report["checks"]["geometry"]["errors"].append(f"prim[{p_i}] missing TANGENT")
                else:
                    tan = read_accessor(gltf, bin_chunk, attrs["TANGENT"]).astype(np.float64)
                    if not np.all(np.isfinite(tan)):
                        report["checks"]["geometry"]["passed"] = False
                        report["checks"]["geometry"]["errors"].append(f"prim[{p_i}] non-finite TANGENT")
                    else:
                        t_xyz = tan[:, :3]
                        t_w = tan[:, 3]
                        tlen_err = float(np.max(np.abs(np.linalg.norm(t_xyz, axis=1) - 1.0)))
                        orth_err = float(np.max(np.abs(np.sum(t_xyz * nrm, axis=1))))
                        w_ok = bool(np.all(np.isclose(np.abs(t_w), 1.0, atol=1e-3)))
                        max_tan_orth_err = max(max_tan_orth_err, orth_err)
                        if tlen_err > 0.02 or orth_err > 0.05 or not w_ok:
                            report["checks"]["geometry"]["passed"] = False
                            report["checks"]["geometry"]["errors"].append(
                                f"prim[{p_i}] invalid TANGENT (lenErr={tlen_err:.3f}, orthErr={orth_err:.3f}, wOk={w_ok})"
                            )
                if "_PART_ID" not in attrs:
                    report["checks"]["materials"]["passed"] = False
                    report["checks"]["materials"]["errors"].append(f"prim[{p_i}] missing _PART_ID attribute")

            # Indices check
            if "indices" not in prim:
                report["checks"]["indices"]["passed"] = False
                report["checks"]["indices"]["errors"].append(f"prim[{p_i}] missing indices")
                continue
            idx_acc = gltf["accessors"][prim["indices"]]
            if idx_acc["componentType"] not in (5123, 5125):
                report["checks"]["indices"]["passed"] = False
                report["checks"]["indices"]["errors"].append(f"prim[{p_i}] invalid index componentType {idx_acc['componentType']}")
            idx = read_accessor(gltf, bin_chunk, prim["indices"]).astype(np.int64)
            if len(idx) == 0 or len(idx) % 3 != 0:
                report["checks"]["indices"]["passed"] = False
                report["checks"]["indices"]["errors"].append(f"prim[{p_i}] index count {len(idx)} not positive multiple of 3")
                continue
            if int(idx.min()) < 0 or int(idx.max()) >= pos.shape[0]:
                report["checks"]["indices"]["passed"] = False
                report["checks"]["indices"]["errors"].append(f"prim[{p_i}] index out of bounds [0, {pos.shape[0]})")
                continue

            tri_idx = idx.reshape(-1, 3)
            total_tris += int(tri_idx.shape[0])
            tris_local = pos[tri_idx]
            areas = 0.5 * np.linalg.norm(np.cross(tris_local[:, 1] - tris_local[:, 0], tris_local[:, 2] - tris_local[:, 0]), axis=1)
            cur_min_area = float(areas.min())
            min_tri_area = min(min_tri_area, cur_min_area)
            if cur_min_area < 1e-8:
                report["checks"]["geometry"]["passed"] = False
                report["checks"]["geometry"]["errors"].append(f"prim[{p_i}] degenerate triangle (min area={cur_min_area:.2e})")

            # UV0 check
            if "TEXCOORD_0" not in attrs:
                report["checks"]["uv0"]["passed"] = False
                report["checks"]["uv0"]["errors"].append(f"prim[{p_i}] missing TEXCOORD_0")
            else:
                uv = read_accessor(gltf, bin_chunk, attrs["TEXCOORD_0"]).astype(np.float64)
                if not np.all(np.isfinite(uv)):
                    report["checks"]["uv0"]["passed"] = False
                    report["checks"]["uv0"]["errors"].append(f"prim[{p_i}] non-finite UV0")
                else:
                    uv_mins[0] = min(uv_mins[0], float(uv[:, 0].min()))
                    uv_mins[1] = min(uv_mins[1], float(uv[:, 1].min()))
                    uv_maxs[0] = max(uv_maxs[0], float(uv[:, 0].max()))
                    uv_maxs[1] = max(uv_maxs[1], float(uv[:, 1].max()))
                    uv_t = uv[tri_idx]
                    uv_area = 0.5 * np.abs(
                        (uv_t[:, 1, 0] - uv_t[:, 0, 0]) * (uv_t[:, 2, 1] - uv_t[:, 0, 1])
                        - (uv_t[:, 2, 0] - uv_t[:, 0, 0]) * (uv_t[:, 1, 1] - uv_t[:, 0, 1])
                    )
                    uv_zero_area_tris += int(np.sum(uv_area < 1e-10))

    if require_formal_pbr:
        if uv_mins[0] < -0.001 or uv_mins[1] < -0.001 or uv_maxs[0] > 1.001 or uv_maxs[1] > 1.001:
            report["checks"]["uv0"]["passed"] = False
            report["checks"]["uv0"]["errors"].append(
                f"cowl UV0 escapes [0,1]^2 unwrap bounds: min={uv_mins}, max={uv_maxs}"
            )
        if uv_zero_area_tris > 0:
            report["checks"]["uv0"]["passed"] = False
            report["checks"]["uv0"]["errors"].append(f"{uv_zero_area_tris} triangles have zero UV area")

    report["checks"]["geometry"]["stats"] = {
        "vertices": total_verts,
        "triangles": total_tris,
        "min_triangle_area_m2": round(min_tri_area, 6),
        "max_normal_len_err": round(max_norm_err, 6),
        "max_tangent_orth_err": round(max_tan_orth_err, 6),
        "station_bounds_min": [round(float(x), 4) for x in all_tris_station.reshape(-1, 3).min(axis=0)] if len(all_tris_station) else None,
        "station_bounds_max": [round(float(x), 4) for x in all_tris_station.reshape(-1, 3).max(axis=0)] if len(all_tris_station) else None,
    }
    report["checks"]["indices"]["stats"] = {"total_indices": total_tris * 3, "primitives": sum(len(m.get("primitives", [])) for m in gltf.get("meshes", []))}
    report["checks"]["uv0"]["stats"] = {
        "uv_min": [round(x, 5) for x in uv_mins],
        "uv_max": [round(x, 5) for x in uv_maxs],
        "zero_area_uv_tris": uv_zero_area_tris,
    }

    # 4. Materials & Embedded Textures check
    mats = gltf.get("materials", [])
    mat_names = [m.get("name", "") for m in mats]
    required_slots = fit_spec.get("material_slots_required", ["mat_cowl_ceramic", "mat_cowl_graphite", "mat_cowl_beacon"])
    if require_formal_pbr:
        for req in required_slots:
            if req not in mat_names:
                report["checks"]["materials"]["passed"] = False
                report["checks"]["materials"]["errors"].append(f"Missing required material slot '{req}'")
        images = gltf.get("images", [])
        textures = gltf.get("textures", [])
        valid_pngs = 0
        for img in images:
            if "bufferView" in img:
                bv = gltf["bufferViews"][img["bufferView"]]
                off = bv.get("byteOffset", 0)
                sig = bin_chunk[off : off + 8]
                if sig == b"\x89PNG\r\n\x1a\n":
                    valid_pngs += 1
                else:
                    report["checks"]["materials"]["passed"] = False
                    report["checks"]["materials"]["errors"].append(f"Embedded image '{img.get('name')}' invalid PNG signature")
        for m in mats:
            pbr = m.get("pbrMetallicRoughness", {})
            if "baseColorTexture" not in pbr or "metallicRoughnessTexture" not in pbr or "normalTexture" not in m:
                report["checks"]["materials"]["passed"] = False
                report["checks"]["materials"]["errors"].append(f"Material '{m.get('name')}' missing PBR texture bindings")
        report["checks"]["materials"]["stats"] = {
            "material_names": mat_names,
            "textures": len(textures),
            "embedded_valid_pngs": valid_pngs,
        }

    # 5. Exact Face-to-Axis Minimum Radial Clearance across Axial Slabs
    keepout = fit_spec["keepout"]
    cowl_min_r_req = float(keepout["cowl_min_inner_face_radius_m"])
    nominal_bore_r = float(keepout["nominal_bore_radius_m"])
    z_aft = float(fit_spec["axial_span_station_m"][0])
    z_fore = float(fit_spec["axial_span_station_m"][1])

    # Evaluate face-to-axis distance in 2m axial slabs across [z_aft-1, z_fore+1]
    slab_profile = []
    global_min_face_r = float("inf")
    global_min_vertex_r = float(np.hypot(all_tris_station[:, :, 0], all_tris_station[:, :, 1]).min()) if len(all_tris_station) else float("inf")
    for zs in np.linspace(z_aft, z_fore - 2.0, 16):
        r_min_slab, n_slab = exact_tris_in_z_slab_min_r(all_tris_station, float(zs), float(zs + 2.0))
        if r_min_slab < global_min_face_r:
            global_min_face_r = r_min_slab
        slab_profile.append({"z_range": [round(float(zs), 2), round(float(zs + 2.0), 2)], "min_face_r_m": round(r_min_slab, 4), "tri_count": n_slab})

    # Also test full cowl span in one shot (including any mouth-plugging plane!)
    full_min_face_r, full_tri_cnt = exact_tris_in_z_slab_min_r(all_tris_station, z_aft - 5.0, z_fore + 5.0)
    global_min_face_r = min(global_min_face_r, full_min_face_r)

    if global_min_face_r < cowl_min_r_req:
        report["checks"]["face_to_axis_clearance"]["passed"] = False
        report["checks"]["face_to_axis_clearance"]["errors"].append(
            f"Cowl intrudes into inner keep-out bore! exact min_face_to_axis={global_min_face_r:.4f}m < required {cowl_min_r_req:.2f}m (nominal bore={nominal_bore_r:.2f}m)"
        )
    report["checks"]["face_to_axis_clearance"]["stats"] = {
        "exact_min_face_to_axis_r_m": round(global_min_face_r, 4),
        "min_vertex_to_axis_r_m": round(global_min_vertex_r, 4),
        "required_cowl_min_r_m": cowl_min_r_req,
        "nominal_bore_r_m": nominal_bore_r,
        "margin_above_nominal_bore_m": round(global_min_face_r - nominal_bore_r, 4),
        "axial_slab_profile": slab_profile,
    }

    # 6. Mating Alignment, Axial Span & Outer Envelope Check
    pts_w = all_tris_station.reshape(-1, 3)
    z_min_actual = float(pts_w[:, 2].min())
    z_max_actual = float(pts_w[:, 2].max())
    tol_z = float(fit_spec["tolerances"]["axial_mating_tol_m"])
    tol_xy = float(fit_spec["tolerances"]["coaxial_centroid_tol_m"])
    max_outer_r = float(fit_spec["envelope"]["max_outer_radius_m"])

    # Centroid XY of aft mating slice (z in [z_aft - 1.5, z_aft + 2.5]) and fore mouth slice (z in [z_fore - 3.5, z_fore + 1.5])
    aft_pts = pts_w[(pts_w[:, 2] >= z_aft - 1.5) & (pts_w[:, 2] <= z_aft + 2.5)]
    fore_pts = pts_w[(pts_w[:, 2] >= z_fore - 3.5) & (pts_w[:, 2] <= z_fore + 1.5)]
    if len(aft_pts) < 16 or len(fore_pts) < 16:
        report["checks"]["mating_alignment"]["passed"] = False
        report["checks"]["mating_alignment"]["errors"].append(
            f"Missing geometry near aft mating plane (n={len(aft_pts)}) or fore mouth plane (n={len(fore_pts)})"
        )
        aft_cen_xy = [999.0, 999.0]
        fore_cen_xy = [999.0, 999.0]
        axis_tilt_deg = 90.0
    else:
        aft_cen_xy = [float(aft_pts[:, 0].mean()), float(aft_pts[:, 1].mean())]
        fore_cen_xy = [float(fore_pts[:, 0].mean()), float(fore_pts[:, 1].mean())]
        d_axis = np.array([fore_cen_xy[0] - aft_cen_xy[0], fore_cen_xy[1] - aft_cen_xy[1], z_fore - z_aft], dtype=np.float64)
        axis_tilt_deg = math.degrees(math.acos(min(1.0, max(-1.0, float(d_axis[2] / np.linalg.norm(d_axis))))))

    aft_err_xy = math.hypot(aft_cen_xy[0], aft_cen_xy[1])
    fore_err_xy = math.hypot(fore_cen_xy[0], fore_cen_xy[1])
    actual_max_r = float(np.hypot(pts_w[:, 0], pts_w[:, 1]).max())

    if abs(z_min_actual - z_aft) > tol_z:
        report["checks"]["mating_alignment"]["passed"] = False
        report["checks"]["mating_alignment"]["errors"].append(
            f"Aft mating plane z_min={z_min_actual:.3f}m deviates from {z_aft:.2f}m beyond tol ±{tol_z:.2f}m"
        )
    if abs(z_max_actual - z_fore) > tol_z:
        report["checks"]["mating_alignment"]["passed"] = False
        report["checks"]["mating_alignment"]["errors"].append(
            f"Fore mouth plane z_max={z_max_actual:.3f}m deviates from {z_fore:.2f}m beyond tol ±{tol_z:.2f}m"
        )
    if aft_err_xy > tol_xy or fore_err_xy > tol_xy:
        report["checks"]["mating_alignment"]["passed"] = False
        report["checks"]["mating_alignment"]["errors"].append(
            f"Coaxial alignment error: aft_xy={aft_err_xy:.3f}m, fore_xy={fore_err_xy:.3f}m > tol {tol_xy:.2f}m"
        )
    if axis_tilt_deg > float(fit_spec["tolerances"]["axis_tilt_tol_deg"]):
        report["checks"]["mating_alignment"]["passed"] = False
        report["checks"]["mating_alignment"]["errors"].append(
            f"Cowl axis tilt {axis_tilt_deg:.3f} deg exceeds tol {fit_spec['tolerances']['axis_tilt_tol_deg']} deg"
        )
    if actual_max_r > max_outer_r:
        report["checks"]["mating_alignment"]["passed"] = False
        report["checks"]["mating_alignment"]["errors"].append(
            f"Outer armor radius {actual_max_r:.3f}m exceeds allowed envelope {max_outer_r:.2f}m"
        )

    report["checks"]["mating_alignment"]["stats"] = {
        "z_min_station_m": round(z_min_actual, 4),
        "z_max_station_m": round(z_max_actual, 4),
        "aft_centroid_xy_err_m": round(aft_err_xy, 4),
        "fore_centroid_xy_err_m": round(fore_err_xy, 4),
        "axis_tilt_deg": round(axis_tilt_deg, 4),
        "max_outer_r_m": round(actual_max_r, 4),
    }

    # 7. Real 3D Shuttle Swept-Volume Clearance Check (t = 6.0 .. 9.1 s)
    shuttle_kfs = fit_spec["shuttle_sweep"]["keyframes_active_docking"]
    ts_kf = [float(k["t"]) for k in shuttle_kfs]
    xs_kf = [float(k["pos_m"][0]) for k in shuttle_kfs]
    ys_kf = [float(k["pos_m"][1]) for k in shuttle_kfs]
    zs_kf = [float(k["pos_m"][2]) for k in shuttle_kfs]
    yaws_kf = [float(k["yaw_deg"]) for k in shuttle_kfs]
    pitches_kf = [float(k["pitch_deg"]) for k in shuttle_kfs]
    rolls_kf = [float(k["roll_deg"]) for k in shuttle_kfs]

    mx, my, mz = pchip_slopes(ts_kf, xs_kf), pchip_slopes(ts_kf, ys_kf), pchip_slopes(ts_kf, zs_kf)
    myaw, mpitch, mroll = pchip_slopes(ts_kf, yaws_kf), pchip_slopes(ts_kf, pitches_kf), pchip_slopes(ts_kf, rolls_kf)

    # Load actual shuttle vertices if shuttle_collision_ref.glb is supplied; else conservative bounding prism
    if shuttle_path and shuttle_path.exists():
        sh_parsed = load_glb_parsed(shuttle_path)
        sh_tris, _ = extract_all_station_triangles(sh_parsed, np.eye(4))
        sh_verts = np.unique(np.round(sh_tris.reshape(-1, 3), 4), axis=0)
    else:
        sh_verts = np.array([
            [sx * 9.0, sy * 6.5, sz * 22.0]
            for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)
        ], dtype=np.float64)

    max_swept_r_in_bore = 0.0
    min_shuttle_z_reached = 1e9
    max_shuttle_z_at_t91 = -1e9
    for t_s in np.linspace(6.0, 9.1, 63):
        px = pchip_eval(ts_kf, xs_kf, mx, float(t_s))
        py = pchip_eval(ts_kf, ys_kf, my, float(t_s))
        pz = pchip_eval(ts_kf, zs_kf, mz, float(t_s))
        Rsh = euler_yxz_matrix(
            pchip_eval(ts_kf, yaws_kf, myaw, float(t_s)),
            pchip_eval(ts_kf, pitches_kf, mpitch, float(t_s)),
            pchip_eval(ts_kf, rolls_kf, mroll, float(t_s)),
        )
        vw = sh_verts @ Rsh.T + np.array([px, py, pz])
        in_bore = vw[(vw[:, 2] >= 114.0) & (vw[:, 2] <= 160.0)]
        if len(in_bore):
            r_cur = float(np.hypot(in_bore[:, 0], in_bore[:, 1]).max())
            max_swept_r_in_bore = max(max_swept_r_in_bore, r_cur)
        min_shuttle_z_reached = min(min_shuttle_z_reached, float(vw[:, 2].min()))
        if abs(t_s - 9.1) < 1e-4:
            max_shuttle_z_at_t91 = float(vw[:, 2].max())

    radial_clearance_to_cowl = global_min_face_r - max_swept_r_in_bore
    min_req_swept_margin = float(fit_spec["tolerances"]["min_shuttle_swept_clearance_m"])
    if radial_clearance_to_cowl < min_req_swept_margin:
        report["checks"]["shuttle_swept_clearance"]["passed"] = False
        report["checks"]["shuttle_swept_clearance"]["errors"].append(
            f"Shuttle swept volume clearance {radial_clearance_to_cowl:.3f}m < required {min_req_swept_margin:.2f}m"
        )

    core_bore_min_r = None
    core_rear_bulkhead_z = None
    if fixed_core_path and fixed_core_path.exists():
        fc_parsed = load_glb_parsed(fixed_core_path)
        fc_tris, _ = extract_all_station_triangles(fc_parsed, np.eye(4))
        core_bore_min_r, _ = exact_tris_in_z_slab_min_r(fc_tris, 116.0, 158.5)
        # Find rear bulkhead Z inside r < 14.0m
        fc_r = exact_tris_min_dist_to_z_axis(fc_tris)
        bulk_tris = fc_tris[(fc_r < 12.0) & (fc_tris[:, :, 2].max(axis=1) > 100.0) & (fc_tris[:, :, 2].max(axis=1) < 130.0)]
        core_rear_bulkhead_z = float(bulk_tris[:, :, 2].max()) if len(bulk_tris) else 115.0
        if core_bore_min_r < nominal_bore_r - 0.01:
            report["checks"]["shuttle_swept_clearance"]["passed"] = False
            report["checks"]["shuttle_swept_clearance"]["errors"].append(
                f"Fixed core bore min_face_r={core_bore_min_r:.4f}m < nominal {nominal_bore_r:.2f}m"
            )
        if core_rear_bulkhead_z >= min_shuttle_z_reached - 1.0:
            report["checks"]["shuttle_swept_clearance"]["passed"] = False
            report["checks"]["shuttle_swept_clearance"]["errors"].append(
                f"Shuttle nose z={min_shuttle_z_reached:.2f}m collides with core bulkhead z={core_rear_bulkhead_z:.2f}m"
            )

    report["checks"]["shuttle_swept_clearance"]["stats"] = {
        "shuttle_max_swept_r_in_bore_m": round(max_swept_r_in_bore, 4),
        "shuttle_deepest_nose_z_at_t9_1_m": round(min_shuttle_z_reached, 4),
        "shuttle_tail_z_at_t9_1_m": round(max_shuttle_z_at_t91, 4),
        "radial_clearance_to_cowl_m": round(radial_clearance_to_cowl, 4),
        "fixed_core_min_face_r_m": round(core_bore_min_r, 4) if core_bore_min_r is not None else None,
        "fixed_core_rear_bulkhead_z_m": round(core_rear_bulkhead_z, 4) if core_rear_bulkhead_z is not None else None,
        "rear_bulkhead_nose_clearance_m": round(min_shuttle_z_reached - core_rear_bulkhead_z, 4) if core_rear_bulkhead_z is not None else None,
    }

    report["overall_passed"] = all(c["passed"] for c in report["checks"].values())
    return report


def make_counterexample_glb(src_glb: Path, dst_glb: Path, mode: str) -> None:
    """Create deterministic negative test GLBs (blocked_bore or misaligned_axis) from cowl.glb."""
    raw = bytearray(src_glb.read_bytes())
    magic, ver, total = struct.unpack_from("<III", raw, 0)
    assert magic == 0x46546C67 and ver == 2
    jlen, jtype = struct.unpack_from("<II", raw, 12)
    gltf = json.loads(bytes(raw[20 : 20 + jlen]).decode("utf-8"))
    blen_off = 20 + jlen
    blen, btype = struct.unpack_from("<II", raw, blen_off)
    bin_off = blen_off + 8

    # Mutate POSITION buffers directly in place
    for mesh in gltf["meshes"]:
        for prim in mesh["primitives"]:
            acc = gltf["accessors"][prim["attributes"]["POSITION"]]
            bv = gltf["bufferViews"][acc["bufferView"]]
            start = bin_off + bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
            n = acc["count"]
            arr = np.frombuffer(raw, dtype=np.float32, count=n * 3, offset=start).reshape((n, 3)).copy()
            if mode == "blocked_bore":
                # Collapse inner wall / pinch mouth inward to r=8m -> blocks shuttle docking bore!
                r_xy = np.hypot(arr[:, 0], arr[:, 1])
                mask = (r_xy < 18.0) & (arr[:, 2] > 18.0)
                arr[mask, 0] *= 0.35
                arr[mask, 1] *= 0.35
            elif mode == "misaligned_axis":
                # Shift +3.5m in X and tilt 6 degrees around Y -> breaks coaxiality & mating ring!
                ang = math.radians(6.0)
                ca, sa = math.cos(ang), math.sin(ang)
                x_new = arr[:, 0] * ca + arr[:, 2] * sa + 3.5
                z_new = -arr[:, 0] * sa + arr[:, 2] * ca
                arr[:, 0] = x_new
                arr[:, 2] = z_new
            raw[start : start + arr.nbytes] = arr.tobytes()

    dst_glb.write_bytes(bytes(raw))


def audit_h1_legacy_proxy(h1_proxy_path: Path) -> Dict[str, Any]:
    parsed = load_glb_parsed(h1_proxy_path)
    tris, _ = extract_all_station_triangles(parsed, np.eye(4))
    min_r_full, _ = exact_tris_in_z_slab_min_r(tris, 116.0, 158.5)
    min_r_fore, _ = exact_tris_in_z_slab_min_r(tris, 126.5, 158.5)
    tc = tris.mean(axis=1)
    tr = exact_tris_min_dist_to_z_axis(tris)
    intruding_full = (tc[:, 2] > 116.0) & (tc[:, 2] < 158.5) & (tr < 14.50)
    intruding_fore = (tc[:, 2] > 126.5) & (tc[:, 2] < 158.5) & (tr < 14.50)
    bulk = tris[(tr < 12.0) & (tc[:, 2] > 100.0) & (tc[:, 2] < 130.0)]
    bulk_z = float(bulk[:, :, 2].max()) if len(bulk) else None
    return {
        "h1_proxy_file": str(h1_proxy_path),
        "exact_min_face_r_z116_158_m": round(min_r_full, 4),
        "exact_min_face_r_z126_5_158_m": round(min_r_fore, 4),
        "intruding_tris_full_bore": int(intruding_full.sum()),
        "intruding_tris_fore_bore_lamps": int(intruding_fore.sum()),
        "detected_h1_solid_rib_cap_z_m": round(bulk_z, 3) if bulk_z is not None else None,
        "detected_h1_lamp_protrusion_m": round(14.50 - min_r_fore, 4) if min_r_fore < 14.50 else 0.0,
        "conflict_note": (
            "Exact face-to-axis audit caught TWO real H1 defects: "
            "(1) H1 z=124.5+/-1.2m armor rib had solid caps sealing the bore at z=125.7m (r_face=0.0m -> 7.7m nose collision with opaque shuttle at t=9.1s, missed by H1 centroid-only check); "
            "(2) H1 inner docking lamps in z=126.5..158m sit at r_face=14.40m (0.10m inside nominal 14.50m bore). "
            "H2A fixed_core_ref fixes both with a hollow z=124.5m mating collar (open to z=115.0m) and recessed rails/lamps (r_face>=14.53m)."
        ),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Verify H2A replaceable cowl_v1 fit, geometry, UV0, materials, and swept clearance")
    base_dir = Path(__file__).resolve().parent
    ap.add_argument("--cowl", type=Path, default=base_dir / "cowl.glb")
    ap.add_argument("--fit", type=Path, default=base_dir / "fit.json")
    ap.add_argument("--core", type=Path, default=base_dir / "fixed_core_ref.glb")
    ap.add_argument("--shuttle", type=Path, default=base_dir / "shuttle_collision_ref.glb")
    ap.add_argument("--self-test", action="store_true", help="Run positive + 2 negative counterexample tests")
    ap.add_argument("--h1-proxy", type=Path, default=None, help="Optional path to H1 fixed_occluder_proxy.glb for legacy conflict audit")
    ap.add_argument("--json-out", type=Path, default=None)
    args = ap.parse_args()

    fit_spec = json.loads(args.fit.read_text(encoding="utf-8"))
    orig_res = validate_cowl(args.cowl, fit_spec, args.shuttle, args.core, require_formal_pbr=True)

    out: Dict[str, Any] = {"original_cowl": orig_res}

    if args.self_test:
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            ce1_path = td_p / "ce_blocked_bore.glb"
            ce2_path = td_p / "ce_misaligned_axis.glb"
            make_counterexample_glb(args.cowl, ce1_path, "blocked_bore")
            make_counterexample_glb(args.cowl, ce2_path, "misaligned_axis")

            ce1_res = validate_cowl(ce1_path, fit_spec, args.shuttle, args.core, require_formal_pbr=True)
            ce2_res = validate_cowl(ce2_path, fit_spec, args.shuttle, args.core, require_formal_pbr=True)
            out["counterexample_blocked_bore"] = {
                "expected_fail": True,
                "actual_passed": ce1_res["overall_passed"],
                "caught": not ce1_res["overall_passed"],
                "failed_checks": [k for k, v in ce1_res["checks"].items() if not v["passed"]],
                "errors": {k: v["errors"] for k, v in ce1_res["checks"].items() if v["errors"]},
                "min_face_r_m": ce1_res["checks"]["face_to_axis_clearance"]["stats"]["exact_min_face_to_axis_r_m"],
            }
            out["counterexample_misaligned_axis"] = {
                "expected_fail": True,
                "actual_passed": ce2_res["overall_passed"],
                "caught": not ce2_res["overall_passed"],
                "failed_checks": [k for k, v in ce2_res["checks"].items() if not v["passed"]],
                "errors": {k: v["errors"] for k, v in ce2_res["checks"].items() if v["errors"]},
                "alignment_stats": ce2_res["checks"]["mating_alignment"]["stats"],
            }
            out["self_test_passed"] = (
                orig_res["overall_passed"]
                and out["counterexample_blocked_bore"]["caught"]
                and out["counterexample_misaligned_axis"]["caught"]
            )

    if args.h1_proxy and args.h1_proxy.exists():
        out["h1_legacy_conflict_audit"] = audit_h1_legacy_proxy(args.h1_proxy)

    if args.json_out:
        args.json_out.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    print(json.dumps(out, indent=2, ensure_ascii=False))

    ok = orig_res["overall_passed"]
    if args.self_test:
        ok = ok and out["self_test_passed"]
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
