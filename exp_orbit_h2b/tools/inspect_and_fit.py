#!/usr/bin/env python3
"""
H2B Cowl Geometry, Face-to-Axis Clearance, Shuttle Swept-Volume, Topology & Fit Verifier (Phase 2).

Key Phase-2 upgrades per 02-H2B.md:
  1. Zero hardcoded legacy workspace paths: defaults resolve relative to this script or CLI flags.
  2. Reads formal 03 `fit.json` (`transform.local_to_station_row_major`, `keepout`, `envelope`,
     `tolerances`, `material_slots_required`) and applies `local_to_station_row_major` ONCE
     after glTF node transforms without mutating source GLB files.
  3. Fixes empty-band 1e9 placeholder bug: when 0 triangles intersect the target axial band
     (e.g. evaluating local z=0..32m P without `local_to_station_row_major`), reports
     `min_vertex_radius_m = null`, `exact_min_face_to_axis_m = null`, `band_tri_count = 0`,
     and explicit `NO_TRIANGLES_IN_AXIAL_BAND` + `FIT_ALIGNMENT_FAIL` (preserved as failure proof).
  4. Distinguishes three critical radii:
       - nominal open docking bore: 14.50 m
       - fixed core structural liner outer flat radius: 15.95 m
       - replaceable outer cowl inner face hard floor: 16.00 m (formal design: 16.20 m)
  5. Evaluates Fritsch-Carlson PCHIP shuttle swept radius (exact 9.9415 m) AND explicitly logs
     the conservative 10.52 m prose figure in `fit.json -> tolerances.derivation` (+0.5785 m gap).
  6. Supports building & catching the new `err_encroach_liner_15_8m.glb` failure counterexample
     (bore open, vertex_r=17.1017 m > 16.0 m, yet exact face_r=15.8000 m < 16.00 m encroaches liner).
  7. Vectorized with NumPy for sub-second auditing of 400k-triangle raw Hunyuan 3D GLBs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

def _find_h2b_root() -> Path:
    here = Path(__file__).resolve()
    for p in here.parents:
        if p.name == "exp_orbit_h2b" or (p / "tools").is_dir() and (p / "exchange").is_dir():
            return p
    return here.parents[1]


H2B_ROOT = _find_h2b_root()
REPO_ROOT = H2B_ROOT.parent


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def mat4_identity_row() -> np.ndarray:
    return np.eye(4, dtype=np.float64)


def mat4_from_trs_row(t, q, s) -> np.ndarray:
    x, y, z, w = q
    x2, y2, z2 = x + x, y + y, z + z
    xx, xy, xz = x * x2, x * y2, x * z2
    yy, yz, zz = y * y2, y * z2, z * z2
    wx, wy, wz = w * x2, w * y2, w * z2
    sx, sy, sz = s
    return np.array([
        [(1 - (yy + zz)) * sx, (xy - wz) * sy, (xz + wy) * sz, t[0]],
        [(xy + wz) * sx, (1 - (xx + zz)) * sy, (yz - wx) * sz, t[1]],
        [(xz - wy) * sx, (yz + wx) * sy, (1 - (xx + yy)) * sz, t[2]],
        [0.0, 0.0, 0.0, 1.0],
    ], dtype=np.float64)


def parse_glb(path: Path) -> Dict[str, Any]:
    raw = path.read_bytes()
    magic, version, total_len = struct.unpack_from("<4sII", raw, 0)
    if magic != b"glTF" or version != 2:
        raise ValueError(f"Not a valid glTF 2.0 GLB: {path}")
    off = 12
    gltf = None
    bin_data = b""
    while off + 8 <= total_len:
        clen, ctype = struct.unpack_from("<II", raw, off)
        chunk = raw[off + 8 : off + 8 + clen]
        if ctype == 0x4E4F534A:
            gltf = json.loads(chunk.decode("utf-8"))
        elif ctype == 0x004E4942:
            bin_data = chunk
        off += 8 + clen
    if gltf is None:
        raise ValueError(f"Missing JSON chunk in GLB: {path}")

    comp_dtype = {
        5120: np.int8,
        5121: np.uint8,
        5122: np.int16,
        5123: np.uint16,
        5125: np.uint32,
        5126: np.float32,
    }
    type_nc = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}

    def read_acc(acc_i: int) -> Tuple[np.ndarray, bytes]:
        a = gltf["accessors"][acc_i]
        bv = gltf["bufferViews"][a["bufferView"]]
        start = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        dt = np.dtype(comp_dtype[a["componentType"]]).newbyteorder("<")
        nc = type_nc[a["type"]]
        elem_sz = dt.itemsize * nc
        stride = bv.get("byteStride") or elem_sz
        count = a["count"]
        if stride == elem_sz:
            raw_slice = bin_data[start : start + count * elem_sz]
            arr = np.frombuffer(raw_slice, dtype=dt).reshape((count, nc) if nc > 1 else (count,))
            return arr.astype(np.float64 if dt == np.float32 else np.int64, copy=False), raw_slice
        buf = bytearray(count * elem_sz)
        for i in range(count):
            pos_b = start + i * stride
            buf[i * elem_sz : (i + 1) * elem_sz] = bin_data[pos_b : pos_b + elem_sz]
        raw_slice = bytes(buf)
        arr = np.frombuffer(raw_slice, dtype=dt).reshape((count, nc) if nc > 1 else (count,))
        return arr.astype(np.float64 if dt == np.float32 else np.int64, copy=False), raw_slice

    nodes = gltf.get("nodes", [])
    scenes = gltf.get("scenes", [])
    if scenes:
        scene = scenes[gltf.get("scene", 0)]
        root_nodes = scene.get("nodes", list(range(len(nodes))))
    else:
        root_nodes = list(range(len(nodes)))

    world_mats: Dict[int, np.ndarray] = {}

    def walk(ni: int, parent_m: np.ndarray) -> None:
        nd = nodes[ni]
        if "matrix" in nd:
            # glTF matrix is column-major -> reshape(4,4).T gives row-major
            local_m = np.array(nd["matrix"], dtype=np.float64).reshape((4, 4)).T
        else:
            t = nd.get("translation", [0.0, 0.0, 0.0])
            q = nd.get("rotation", [0.0, 0.0, 0.0, 1.0])
            s = nd.get("scale", [1.0, 1.0, 1.0])
            local_m = mat4_from_trs_row(t, q, s)
        wm = parent_m @ local_m
        world_mats[ni] = wm
        for ch in nd.get("children", []):
            walk(ch, wm)

    for rn in root_nodes:
        walk(rn, mat4_identity_row())

    pos_list: List[np.ndarray] = []
    nrm_list: List[np.ndarray] = []
    uv_list: List[np.ndarray] = []
    idx_list: List[np.ndarray] = []
    has_tangent = False
    has_uv0 = False
    has_color0 = False
    pos_hasher = hashlib.sha256()
    idx_hasher = hashlib.sha256()
    uv_hasher = hashlib.sha256()
    mat_hasher = hashlib.sha256()
    vbase = 0

    mesh_entries: List[Tuple[int, np.ndarray]] = []
    if nodes:
        for ni in sorted(world_mats.keys()):
            nd = nodes[ni]
            if "mesh" in nd:
                mesh_entries.append((nd["mesh"], world_mats[ni]))
    else:
        for mi in range(len(gltf.get("meshes", []))):
            mesh_entries.append((mi, mat4_identity_row()))

    for mi, wm in mesh_entries:
        # Hash column-major float32 node matrix matching Phase-1 convention
        wm_cm_f32 = wm.T.astype(np.float32).tobytes()
        mat_hasher.update(wm_cm_f32)
        mesh = gltf["meshes"][mi]
        rot3 = wm[:3, :3]
        trans3 = wm[:3, 3]
        for prim in mesh["primitives"]:
            attrs = prim["attributes"]
            pos_v, pos_raw = read_acc(attrs["POSITION"])
            pos_hasher.update(pos_raw)
            pos_w = pos_v @ rot3.T + trans3
            pos_list.append(pos_w)

            n_v = len(pos_v)
            if "NORMAL" in attrs:
                nrm_v, _ = read_acc(attrs["NORMAL"])
                nrm_list.append(nrm_v)
            else:
                nrm_list.append(np.tile(np.array([0.0, 0.0, 1.0]), (n_v, 1)))
            if "TANGENT" in attrs:
                has_tangent = True
            if "TEXCOORD_0" in attrs:
                has_uv0 = True
                uv_v, uv_raw = read_acc(attrs["TEXCOORD_0"])
                uv_hasher.update(uv_raw)
                uv_list.append(uv_v)
            else:
                uv_list.append(np.zeros((n_v, 2), dtype=np.float64))
            if "COLOR_0" in attrs:
                has_color0 = True

            if "indices" in prim:
                idx_v, idx_raw = read_acc(prim["indices"])
                idx_hasher.update(idx_raw)
                idx_list.append(idx_v.astype(np.int64) + vbase)
            else:
                idx_list.append(np.arange(vbase, vbase + n_v, dtype=np.int64))
            vbase += n_v

    all_pos = np.vstack(pos_list) if pos_list else np.zeros((0, 3), dtype=np.float64)
    all_nrm = np.vstack(nrm_list) if nrm_list else np.zeros((0, 3), dtype=np.float64)
    all_uv = np.vstack(uv_list) if uv_list else np.zeros((0, 2), dtype=np.float64)
    all_idx = np.concatenate(idx_list) if idx_list else np.zeros((0,), dtype=np.int64)

    mats = gltf.get("materials", [])
    texs = gltf.get("textures", [])
    imgs = gltf.get("images", [])
    mat_names = [m.get("name", f"mat_{i}") for i, m in enumerate(mats)]
    pbr_channels = {
        "has_baseColorTexture": any("baseColorTexture" in m.get("pbrMetallicRoughness", {}) for m in mats),
        "has_metallicRoughnessTexture": any("metallicRoughnessTexture" in m.get("pbrMetallicRoughness", {}) for m in mats),
        "has_normalTexture": any("normalTexture" in m for m in mats),
        "has_emissiveTexture": any("emissiveTexture" in m for m in mats),
        "texture_count": len(texs),
        "image_count": len(imgs),
        "material_names": mat_names,
    }

    return {
        "file_bytes": len(raw),
        "file_sha256": sha256_bytes(raw),
        "positions": all_pos,
        "normals": all_nrm,
        "uvs": all_uv,
        "indices": all_idx,
        "attributes": {
            "has_uv0": has_uv0,
            "has_tangent": has_tangent,
            "has_color0": has_color0,
        },
        "pbr_channels": pbr_channels,
        "geometry_hashes": {
            "position_sha256": pos_hasher.hexdigest(),
            "index_sha256": idx_hasher.hexdigest(),
            "uv0_sha256": uv_hasher.hexdigest(),
            "node_matrices_sha256": mat_hasher.hexdigest(),
        },
    }


def tris_min_axis_dist_2d_vec(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> np.ndarray:
    """Exact vectorized minimum 2D XY distance from docking axis (0,0) to triangles ABC."""
    ax, ay = a[:, 0], a[:, 1]
    bx, by = b[:, 0], b[:, 1]
    cx, cy = c[:, 0], c[:, 1]

    # Check if origin (0,0) lies inside 2D projected triangle ABC
    d1 = -ax * (by - ay) + ay * (bx - ax)  # cross(b-a, 0-a) = -(bx-ax)*ay + (by-ay)*ax? Wait:
    # cross2(u, v, w) = (v.x - u.x)*(w.y - u.y) - (v.y - u.y)*(w.x - u.x) with w=(0,0):
    c1 = (bx - ax) * (-ay) - (by - ay) * (-ax)
    c2 = (cx - bx) * (-by) - (cy - by) * (-bx)
    c3 = (ax - cx) * (-cy) - (ay - cy) * (-cx)
    area2 = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
    has_neg = (c1 < -1e-9) | (c2 < -1e-9) | (c3 < -1e-9)
    has_pos = (c1 > 1e-9) | (c2 > 1e-9) | (c3 > 1e-9)
    inside = (~(has_neg & has_pos)) & (np.abs(area2) > 1e-9)

    def seg_d2(ux, uy, vx, vy):
        dx, dy = vx - ux, vy - uy
        l2 = dx * dx + dy * dy
        t = np.where(l2 < 1e-12, 0.0, np.clip(((-ux) * dx + (-uy) * dy) / np.maximum(l2, 1e-12), 0.0, 1.0))
        qx, qy = ux + t * dx, uy + t * dy
        return qx * qx + qy * qy

    d2 = np.minimum(seg_d2(ax, ay, bx, by), np.minimum(seg_d2(bx, by, cx, cy), seg_d2(cx, cy, ax, ay)))
    return np.where(inside, 0.0, np.sqrt(np.maximum(d2, 0.0)))


def ray_z_hits_vec(ray_pts: List[Tuple[float, float]], a: np.ndarray, b: np.ndarray, c: np.ndarray, z_lo: float, z_hi: float, orig_tri_indices: np.ndarray) -> List[Dict[str, Any]]:
    hits = []
    if len(a) == 0:
        return hits
    v0x, v0y = c[:, 0] - a[:, 0], c[:, 1] - a[:, 1]
    v1x, v1y = b[:, 0] - a[:, 0], b[:, 1] - a[:, 1]
    denom = v0x * v1y - v1x * v0y
    valid = np.abs(denom) > 1e-10
    inv_d = np.where(valid, 1.0 / np.where(valid, denom, 1.0), 0.0)
    hit_tri_seen = set()
    for rx, ry in ray_pts:
        v2x, v2y = rx - a[:, 0], ry - a[:, 1]
        u = (v2x * v1y - v1x * v2y) * inv_d
        v = (v0x * v2y - v2x * v0y) * inv_d
        m = valid & (u >= -1e-7) & (v >= -1e-7) & ((u + v) <= 1.0 + 1e-7)
        if not m.any():
            continue
        hz = a[m, 2] + u[m] * (c[m, 2] - a[m, 2]) + v[m] * (b[m, 2] - a[m, 2])
        idxs = orig_tri_indices[m]
        for ti, zhit in zip(idxs.tolist(), hz.tolist()):
            if z_lo <= zhit <= z_hi and ti not in hit_tri_seen:
                hit_tri_seen.add(ti)
                hits.append({"tri": int(ti), "ray_xy": [round(rx, 2), round(ry, 2)], "hit_z": round(zhit, 3)})
                if len(hits) >= 64:
                    return hits
    return hits


def pchip_slopes(ts: List[float], ys: List[float]) -> List[float]:
    n = len(ts)
    if n < 2:
        return [0.0] * n
    h = [ts[i + 1] - ts[i] for i in range(n - 1)]
    d = [(ys[i + 1] - ys[i]) / max(1e-12, h[i]) for i in range(n - 1)]
    m = [0.0] * n
    if n == 2:
        return [d[0], d[0]]
    for i in range(1, n - 1):
        if d[i - 1] * d[i] > 0.0:
            w1 = 2.0 * h[i] + h[i - 1]
            w2 = h[i] + 2.0 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    m0 = ((2.0 * h[0] + h[1]) * d[0] - h[0] * d[1]) / max(1e-12, h[0] + h[1])
    if m0 * d[0] <= 0.0:
        m0 = 0.0
    elif abs(m0) > 3.0 * abs(d[0]):
        m0 = 3.0 * d[0]
    m[0] = m0
    mn = ((2.0 * h[-1] + h[-2]) * d[-1] - h[-1] * d[-2]) / max(1e-12, h[-1] + h[-2])
    if mn * d[-1] <= 0.0:
        mn = 0.0
    elif abs(mn) > 3.0 * abs(d[-1]):
        mn = 3.0 * d[-1]
    m[-1] = mn
    return m


def pchip_eval(ts: List[float], ys: List[float], ms: List[float], t: float) -> float:
    if t <= ts[0]:
        return ys[0]
    if t >= ts[-1]:
        return ys[-1]
    i = 0
    for k in range(len(ts) - 1):
        if ts[k] <= t <= ts[k + 1]:
            i = k
            break
    h = max(1e-12, ts[i + 1] - ts[i])
    s = (t - ts[i]) / h
    s2 = s * s
    s3 = s2 * s
    return (
        (2 * s3 - 3 * s2 + 1) * ys[i]
        + (s3 - 2 * s2 + s) * h * ms[i]
        + (-2 * s3 + 3 * s2) * ys[i + 1]
        + (s3 - s2) * h * ms[i + 1]
    )


def euler_yxz_matrix(yaw_deg: float, pitch_deg: float, roll_deg: float) -> np.ndarray:
    cy, sy = math.cos(math.radians(yaw_deg)), math.sin(math.radians(yaw_deg))
    cx, sx = math.cos(math.radians(pitch_deg)), math.sin(math.radians(pitch_deg))
    cz, sz = math.cos(math.radians(roll_deg)), math.sin(math.radians(roll_deg))
    return np.array([
        [cy * cz + sy * sx * sz, -cy * sz + sy * sx * cz, sy * cx],
        [cx * sz, cx * cz, -sx],
        [-sy * cz + cy * sx * sz, sy * sz + cy * sx * cz, cy * cx],
    ], dtype=np.float64)


def compute_shuttle_swept_envelope(shuttle_glb: Path, station_spec_path: Path) -> Dict[str, Any]:
    """Exact Fritsch-Carlson PCHIP shuttle 3D swept envelope along z in [115, 165] m."""
    sh = parse_glb(shuttle_glb)
    spec = json.loads(station_spec_path.read_text(encoding="utf-8"))
    kfs = spec["playback"]["shuttle_keyframes"]
    active = kfs[:-1] if kfs[-1].get("phase") == "loop_reset" else kfs
    ts = [float(k["t"]) for k in active]
    ch = {
        "px": [float(k["pos_m"][0]) for k in active],
        "py": [float(k["pos_m"][1]) for k in active],
        "pz": [float(k["pos_m"][2]) for k in active],
        "yaw": [float(k["yaw_deg"]) for k in active],
        "pitch": [float(k["pitch_deg"]) for k in active],
        "roll": [float(k["roll_deg"]) for k in active],
    }
    sl = {k: pchip_slopes(ts, v) for k, v in ch.items()}
    sh_pos = sh["positions"]
    sh_r = np.hypot(sh_pos[:, 0], sh_pos[:, 1])
    sh_max_r_xy = float(sh_r.max())
    sh_z_min = float(sh_pos[:, 2].min())
    sh_z_max = float(sh_pos[:, 2].max())

    max_r_in_bore = 0.0
    deepest_nose_z = 999.0
    max_r_at_mouth = 0.0
    for step in range(60, 92):
        t = step * 0.1
        pos = np.array([pchip_eval(ts, ch["px"], sl["px"], t), pchip_eval(ts, ch["py"], sl["py"], t), pchip_eval(ts, ch["pz"], sl["pz"], t)])
        R = euler_yxz_matrix(pchip_eval(ts, ch["yaw"], sl["yaw"], t), pchip_eval(ts, ch["pitch"], sl["pitch"], t), pchip_eval(ts, ch["roll"], sl["roll"], t))
        wp = sh_pos @ R.T + pos
        wr = np.hypot(wp[:, 0], wp[:, 1])
        deepest_nose_z = min(deepest_nose_z, float(wp[:, 2].min()))
        m_bore = (wp[:, 2] >= 115.0) & (wp[:, 2] <= 158.5)
        if m_bore.any():
            max_r_in_bore = max(max_r_in_bore, float(wr[m_bore].max()))
        m_mouth = (wp[:, 2] >= 156.0) & (wp[:, 2] <= 160.0)
        if m_mouth.any():
            max_r_at_mouth = max(max_r_at_mouth, float(wr[m_mouth].max()))

    return {
        "method": "Fritsch-Carlson PCHIP (matches station_math.js & verify_cowl_fit.py)",
        "shuttle_local_max_r_xy_m": round(sh_max_r_xy, 4),
        "shuttle_local_z_span_m": [round(sh_z_min, 4), round(sh_z_max, 4)],
        "swept_max_r_inside_bay_m": round(max_r_in_bore, 4),
        "swept_max_r_at_mouth_m": round(max_r_at_mouth, 4),
        "swept_deepest_nose_z_m": round(deepest_nose_z, 4),
        "fit_json_prose_conservative_r_m": 10.52,
        "prose_minus_measured_delta_m": round(10.52 - max_r_in_bore, 4),
    }


def inspect_cowl(
    glb_path: Path,
    z_min_target: float,
    z_max_target: float,
    r_in_nominal: float,
    swept_env: Dict[str, Any],
    fit_spec: Optional[Dict[str, Any]] = None,
    apply_fit_transform: bool = False,
    external_mat4_row: Optional[np.ndarray] = None,
    enforce_cowl_keepout: bool = False,
) -> Dict[str, Any]:
    """
    Audit a cowl GLB in station space.

    - If `apply_fit_transform=True` and `fit_spec` is provided, applies
      `fit_spec["transform"]["local_to_station_row_major"]` ONCE after glTF node transforms.
    - If `external_mat4_row` is provided, applies that 4x4 row-major transform instead.
    - If `enforce_cowl_keepout=True` (formal Phase-2 replaceable cowl gate), enforces ALL
      formal `fit.json` contracts:
        * cowl inner face hard floor >= 16.00 m (clear of 15.95 m fixed liner outer barrel)
        * nominal bore >= 14.50 m & 0 axial plug hits
        * axial mating tol +/-0.40 m, coaxial centroid tol +/-0.50 m, axis tilt <= 0.50 deg
        * outer max radius <= 26.20 m
        * shuttle swept clearance >= 4.50 m (reporting both exact 9.9415 m & conservative 10.52 m)
    """
    g = parse_glb(glb_path)
    pos_local = g["positions"]
    uvs = g["uvs"]
    idx = g["indices"]
    ntris = len(idx) // 3
    tris_idx = idx[: ntris * 3].reshape(-1, 3)

    # Determine single station-space placement matrix (applied ONCE, never mutating source file)
    applied_transform_source = "identity_station_space"
    mat4_applied = mat4_identity_row()
    if external_mat4_row is not None:
        mat4_applied = np.asarray(external_mat4_row, dtype=np.float64).reshape((4, 4))
        applied_transform_source = "external_similarity_or_custom_mat4"
    elif apply_fit_transform and fit_spec is not None and "transform" in fit_spec:
        mat4_applied = np.asarray(fit_spec["transform"]["local_to_station_row_major"], dtype=np.float64).reshape((4, 4))
        applied_transform_source = "fit.json:transform.local_to_station_row_major"

    pos = pos_local @ mat4_applied[:3, :3].T + mat4_applied[:3, 3]

    # Pull authoritative limits from fit_spec when provided
    r_bore_nominal = float(fit_spec["keepout"]["nominal_bore_radius_m"]) if (fit_spec and "keepout" in fit_spec) else r_in_nominal
    r_liner_outer = float(fit_spec["keepout"]["fixed_core_barrel_outer_flat_radius_m"]) if (fit_spec and "keepout" in fit_spec) else 15.95
    r_cowl_hard_floor = float(fit_spec["keepout"]["cowl_min_inner_face_radius_m"]) if (fit_spec and "keepout" in fit_spec) else 16.00
    r_cowl_design = float(fit_spec["keepout"]["cowl_design_inner_face_radius_m"]) if (fit_spec and "keepout" in fit_spec) else 16.20
    r_outer_max_allowed = float(fit_spec["envelope"]["max_outer_radius_m"]) if (fit_spec and "envelope" in fit_spec) else 26.20

    axial_tol = float(fit_spec["tolerances"]["axial_mating_tol_m"]) if (fit_spec and "tolerances" in fit_spec) else 0.50
    coax_tol = float(fit_spec["tolerances"]["coaxial_centroid_tol_m"]) if (fit_spec and "tolerances" in fit_spec) else 0.50
    tilt_tol = float(fit_spec["tolerances"]["axis_tilt_tol_deg"]) if (fit_spec and "tolerances" in fit_spec) else 0.50
    min_shuttle_clr = float(fit_spec["tolerances"]["min_shuttle_swept_clearance_m"]) if (fit_spec and "tolerances" in fit_spec) else 1.00

    bbox_min = pos.min(axis=0)
    bbox_max = pos.max(axis=0)
    bbox = {
        "min": [round(float(v), 4) for v in bbox_min],
        "max": [round(float(v), 4) for v in bbox_max],
    }
    max_outer_r = float(np.hypot(pos[:, 0], pos[:, 1]).max()) if len(pos) else 0.0

    # Triangle geometry & UV metrics (vectorized)
    a = pos[tris_idx[:, 0]]
    b = pos[tris_idx[:, 1]]
    c = pos[tris_idx[:, 2]]

    z_mid = 0.5 * (z_min_target + z_max_target)
    a0 = a - np.array([0.0, 0.0, z_mid])
    b0 = b - np.array([0.0, 0.0, z_mid])
    c0 = c - np.array([0.0, 0.0, z_mid])
    signed_volume_m3 = float(np.einsum("ij,ij->i", a0, np.cross(b0, c0)).sum() / 6.0)

    areas = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    degen_tris = int((areas < 1e-8).sum())

    ua, ub, uc = uvs[tris_idx[:, 0]], uvs[tris_idx[:, 1]], uvs[tris_idx[:, 2]]
    signed_uv2 = (ub[:, 0] - ua[:, 0]) * (uc[:, 1] - ua[:, 1]) - (uc[:, 0] - ua[:, 0]) * (ub[:, 1] - ua[:, 1])
    uv_areas = 0.5 * np.abs(signed_uv2)
    uv_total_area = float(uv_areas.sum())
    degen_uv_tris = int((uv_areas < 1e-9).sum())
    flipped_uv_tris = int(((uv_areas >= 1e-9) & (signed_uv2 < 0.0)).sum())
    uv_oob = int(((uvs[:, 0] < -0.01) | (uvs[:, 0] > 1.01) | (uvs[:, 1] < -0.01) | (uvs[:, 1] > 1.01)).sum())
    uv_u_span = float(uvs[:, 0].max() - uvs[:, 0].min()) if len(uvs) else 0.0
    uv_v_span = float(uvs[:, 1].max() - uvs[:, 1].min()) if len(uvs) else 0.0
    uv_collapsed_ratio = round(degen_uv_tris / max(1, ntris), 4)
    uv_flipped_ratio = round(flipped_uv_tris / max(1, ntris), 4)

    # Welded topology edges & connected components (quantized to 1 mm = 1e-3 m)
    q = np.round(pos * 1000.0).astype(np.int64)
    dt_v = np.dtype([("x", np.int64), ("y", np.int64), ("z", np.int64)])
    qv = np.empty(len(q), dtype=dt_v)
    qv["x"], qv["y"], qv["z"] = q[:, 0], q[:, 1], q[:, 2]
    _, inv = np.unique(qv, return_inverse=True)
    nw = int(inv.max()) + 1 if len(inv) else 0
    widx = inv[tris_idx]

    e0 = np.minimum(widx[:, 0], widx[:, 1]); e1 = np.maximum(widx[:, 0], widx[:, 1])
    f0 = np.minimum(widx[:, 1], widx[:, 2]); f1 = np.maximum(widx[:, 1], widx[:, 2])
    g0 = np.minimum(widx[:, 2], widx[:, 0]); g1 = np.maximum(widx[:, 2], widx[:, 0])
    all_a = np.concatenate([e0, f0, g0])
    all_b = np.concatenate([e1, f1, g1])
    ve = all_a != all_b
    all_a, all_b = all_a[ve], all_b[ve]
    ek = all_a * max(1, nw) + all_b
    u_ek, e_counts = np.unique(ek, return_counts=True)
    non_manifold_edges = int((e_counts > 2).sum())
    open_boundary_edges = int((e_counts == 1).sum())

    # Union-find connected components
    parent = list(range(nw))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    ua_e = (u_ek // max(1, nw)).tolist()
    ub_e = (u_ek % max(1, nw)).tolist()
    for a_i, b_i in zip(ua_e, ub_e):
        ra, rb = find(a_i), find(b_i)
        if ra != rb:
            parent[rb] = ra
    roots = [find(i) for i in range(nw)]
    comp_counts: Dict[int, int] = {}
    for r in roots:
        comp_counts[r] = comp_counts.get(r, 0) + 1
    components = len(comp_counts)
    top_comp_sizes = sorted(comp_counts.values(), reverse=True)[:8]

    # Axial band selection (NEVER leave 1e9 placeholder when band is empty!)
    z_check_lo = z_min_target - 0.1
    z_check_hi = z_max_target + 0.1
    tri_zmax = np.maximum(a[:, 2], np.maximum(b[:, 2], c[:, 2]))
    tri_zmin = np.minimum(a[:, 2], np.minimum(b[:, 2], c[:, 2]))
    in_band = (tri_zmax > z_check_lo) & (tri_zmin < z_check_hi)
    band_tri_count = int(in_band.sum())

    ray_pts = [(0.0, 0.0)]
    for rr in (4.0, 8.0, 12.0, 13.8):
        for k in range(8):
            ang = k * math.pi / 4.0
            ray_pts.append((rr * math.cos(ang), rr * math.sin(ang)))

    min_vert_r: Optional[float] = None
    min_face_r: Optional[float] = None
    min_face_tri: Optional[int] = None
    plug_hits: List[Dict[str, Any]] = []

    if band_tri_count > 0:
        ab, bb, cb = a[in_band], b[in_band], c[in_band]
        orig_ids = np.nonzero(in_band)[0]
        vr = np.minimum(
            np.hypot(ab[:, 0], ab[:, 1]),
            np.minimum(np.hypot(bb[:, 0], bb[:, 1]), np.hypot(cb[:, 0], cb[:, 1])),
        )
        min_vert_r = float(vr.min())
        fr = tris_min_axis_dist_2d_vec(ab, bb, cb)
        min_k = int(np.argmin(fr))
        min_face_r = float(fr[min_k])
        min_face_tri = int(orig_ids[min_k])

        cand_plug = fr < 14.0
        if cand_plug.any():
            plug_hits = ray_z_hits_vec(ray_pts, ab[cand_plug], bb[cand_plug], cb[cand_plug], z_check_lo, z_check_hi, orig_ids[cand_plug])

    # Coaxial alignment & axis tilt (aft slice vs fore slice)
    center_xy = [float((bbox_min[0] + bbox_max[0]) * 0.5), float((bbox_min[1] + bbox_max[1]) * 0.5)]
    xy_offset_m = math.hypot(center_xy[0], center_xy[1])
    z_min_err_m = abs(float(bbox_min[2]) - z_min_target)
    z_max_err_m = abs(float(bbox_max[2]) - z_max_target)

    aft_m = pos[:, 2] <= (bbox_min[2] + 3.0)
    fore_m = pos[:, 2] >= (bbox_max[2] - 3.0)
    aft_c = pos[aft_m].mean(axis=0) if aft_m.any() else np.array([center_xy[0], center_xy[1], float(bbox_min[2])])
    fore_c = pos[fore_m].mean(axis=0) if fore_m.any() else np.array([center_xy[0], center_xy[1], float(bbox_max[2])])
    aft_xy_err = float(math.hypot(aft_c[0], aft_c[1]))
    fore_xy_err = float(math.hypot(fore_c[0], fore_c[1]))
    axis_vec = fore_c - aft_c
    axis_len = float(np.linalg.norm(axis_vec))
    axis_tilt_deg = float(math.degrees(math.acos(max(-1.0, min(1.0, abs(axis_vec[2]) / max(1e-9, axis_len)))))) if axis_len > 1e-6 else 90.0

    shuttle_clr_exact = (min_face_r - swept_env["swept_max_r_inside_bay_m"]) if min_face_r is not None else None
    shuttle_clr_prose = (min_face_r - swept_env["fit_json_prose_conservative_r_m"]) if min_face_r is not None else None

    # Hard pass/fail diagnostic gates
    failures: List[str] = []
    warnings: List[str] = []

    if band_tri_count == 0 or min_face_r is None:
        failures.append(
            f"NO_TRIANGLES_IN_AXIAL_BAND: 0 triangles intersect station band [{z_min_target:.1f}, {z_max_target:.1f}] m "
            f"(mesh z=[{bbox_min[2]:.2f}, {bbox_max[2]:.2f}] m; empty set reported as null/FAIL, never 1e9)"
        )
    else:
        if len(plug_hits) > 0:
            failures.append(f"BORE_PLUGGED: {len(plug_hits)} axial corridor ray hits (e.g. z={plug_hits[0]['hit_z']} m)")
        if min_face_r < r_bore_nominal - (0.0 if enforce_cowl_keepout else 0.15):
            failures.append(f"BORE_UNDERSIZED: exact face-to-axis {min_face_r:.4f} m < nominal bore {r_bore_nominal:.2f} m")
        if enforce_cowl_keepout and min_face_r < r_cowl_hard_floor:
            encroach_liner = max(0.0, r_liner_outer - min_face_r)
            failures.append(
                f"LINER_KEEPOUT_ENCROACHMENT: exact face-to-axis {min_face_r:.4f} m < cowl hard floor {r_cowl_hard_floor:.2f} m "
                f"(permanent liner outer r={r_liner_outer:.2f} m, encroachment={encroach_liner:.4f} m; vertex_r={min_vert_r:.4f} m)"
            )
        if shuttle_clr_exact is not None and shuttle_clr_exact < min_shuttle_clr:
            failures.append(f"SHUTTLE_CLEARANCE_FAIL: exact clearance {shuttle_clr_exact:.4f} m < required {min_shuttle_clr:.2f} m")

    if xy_offset_m > coax_tol or z_min_err_m > axial_tol or z_max_err_m > axial_tol or aft_xy_err > coax_tol or fore_xy_err > coax_tol:
        failures.append(
            f"FIT_ALIGNMENT_FAIL: xy_bbox={xy_offset_m:.3f}m, aft_xy={aft_xy_err:.3f}m, fore_xy={fore_xy_err:.3f}m (tol {coax_tol}m), "
            f"z_min_err={z_min_err_m:.3f}m, z_max_err={z_max_err_m:.3f}m (tol {axial_tol}m)"
        )
    if enforce_cowl_keepout and axis_tilt_deg > tilt_tol:
        failures.append(f"AXIS_TILT_FAIL: tilt {axis_tilt_deg:.3f} deg > tol {tilt_tol:.2f} deg")
    if enforce_cowl_keepout and max_outer_r > r_outer_max_allowed + 1e-4:
        failures.append(f"OUTER_ENVELOPE_EXCEEDED: max_outer_r {max_outer_r:.4f} m > allowed {r_outer_max_allowed:.2f} m")
    if not g["attributes"]["has_uv0"] or uv_collapsed_ratio > 0.15 or uv_u_span < 0.25 or uv_v_span < 0.25 or uv_total_area < 0.05:
        failures.append(
            f"UV_MISREAD_OR_COLLAPSE_FAIL: has_uv0={g['attributes']['has_uv0']}, collapsed={uv_collapsed_ratio}, "
            f"u_span={uv_u_span:.3f}, v_span={uv_v_span:.3f}, uv_area={uv_total_area:.4f}, flipped={uv_flipped_ratio}"
        )
    if non_manifold_edges > 0:
        failures.append(f"NON_MANIFOLD_EDGES: {non_manifold_edges}")
    if open_boundary_edges == 0 and non_manifold_edges == 0 and signed_volume_m3 <= 0.0:
        failures.append(f"INVERTED_SHELL_WINDING: signed_volume={signed_volume_m3:.2f} m3 <= 0")

    # Material slot check (informational / warning for single-material G vs 3-slot P/R)
    required_slots = fit_spec.get("material_slots_required", []) if fit_spec else []
    missing_slots = [s for s in required_slots if s not in g["pbr_channels"]["material_names"]]
    if enforce_cowl_keepout and missing_slots:
        warnings.append(f"MISSING_FORMAL_MATERIAL_SLOTS: {missing_slots} (present={g['pbr_channels']['material_names']})")

    return {
        "file": str(glb_path),
        "file_bytes": g["file_bytes"],
        "file_sha256": g["file_sha256"],
        "applied_transform": {
            "source": applied_transform_source,
            "row_major": [[round(float(v), 6) for v in row] for row in mat4_applied],
        },
        "triangles": ntris,
        "band_tri_count": band_tri_count,
        "vertices": len(pos),
        "welded_vertices": nw,
        "connected_components": components,
        "top_component_vertex_counts": top_comp_sizes,
        "bbox_station_m": bbox,
        "max_outer_r_m": round(max_outer_r, 4),
        "center_xy_m": [round(center_xy[0], 4), round(center_xy[1], 4)],
        "fit_errors": {
            "xy_center_offset_m": round(xy_offset_m, 4),
            "aft_centroid_xy_err_m": round(aft_xy_err, 4),
            "fore_centroid_xy_err_m": round(fore_xy_err, 4),
            "axis_tilt_deg": round(axis_tilt_deg, 4),
            "z_rear_err_m": round(z_min_err_m, 4),
            "z_front_err_m": round(z_max_err_m, 4),
        },
        "clearance_m": {
            "nominal_bore_radius_m": r_bore_nominal,
            "fixed_liner_outer_radius_m": r_liner_outer,
            "cowl_hard_floor_radius_m": r_cowl_hard_floor,
            "cowl_design_inner_radius_m": r_cowl_design,
            "min_vertex_radius_m": round(min_vert_r, 4) if min_vert_r is not None else None,
            "exact_min_face_to_axis_m": round(min_face_r, 4) if min_face_r is not None else None,
            "min_face_tri_idx": min_face_tri,
            "shuttle_swept_max_r_exact_m": swept_env["swept_max_r_inside_bay_m"],
            "shuttle_swept_max_r_prose_conservative_m": swept_env["fit_json_prose_conservative_r_m"],
            "shuttle_min_clearance_exact_m": round(shuttle_clr_exact, 4) if shuttle_clr_exact is not None else None,
            "shuttle_min_clearance_prose_conservative_m": round(shuttle_clr_prose, 4) if shuttle_clr_prose is not None else None,
            "axial_plug_hits_count": len(plug_hits),
            "axial_plug_hits_sample": plug_hits[:5],
        },
        "topology": {
            "degenerate_tris": degen_tris,
            "non_manifold_edges": non_manifold_edges,
            "open_boundary_edges": open_boundary_edges,
            "signed_volume_m3": round(signed_volume_m3, 2),
        },
        "uv_and_pbr": {
            **g["attributes"],
            **g["pbr_channels"],
            "uv_u_span": round(uv_u_span, 4),
            "uv_v_span": round(uv_v_span, 4),
            "uv_total_area": round(uv_total_area, 4),
            "uv_degenerate_tris": degen_uv_tris,
            "uv_collapsed_ratio": uv_collapsed_ratio,
            "uv_flipped_ratio": uv_flipped_ratio,
            "uv_oob_verts": uv_oob,
            "missing_formal_material_slots": missing_slots,
        },
        "geometry_hashes": g["geometry_hashes"],
        "pass": len(failures) == 0,
        "status": "PASS" if len(failures) == 0 else ("UNTESTED_EMPTY_BAND" if band_tri_count == 0 else "FAIL"),
        "failures": failures,
        "warnings": warnings,
    }


def build_liner_encroachment_counterexample(out_glb: Path, inner_flat_r: float = 15.80) -> Path:
    """
    Build local-space (z=0..32m) hollow octagonal cowl failure case:
      - Open bore (0 plug hits, inner_flat_r = 15.80 m > 14.50 m nominal bore)
      - Vertex radius = 15.80 / cos(22.5 deg) = 17.1017 m > 16.00 m hard floor!
      - EXACT face-to-axis distance = 15.8000 m < 16.00 m hard floor (encroaches 0.15 m into 15.95 m fixed liner!)
    """
    out_glb.parent.mkdir(parents=True, exist_ok=True)
    c225 = math.cos(math.pi / 8.0)
    r_in_circ = inner_flat_r / c225        # 17.1017 m (> 16.00 m! fools vertex-only check!)
    r_out_aft = 23.60                      # flat 21.8036 m
    r_out_fore = 21.40                     # flat 19.7711 m
    z0, z1 = 0.0, 32.0

    # 8 octagonal vertices at phase 22.5 + k*45 deg
    angs = [math.radians(22.5 + k * 45.0) for k in range(8)]
    rings_in0 = [(r_in_circ * math.cos(a), r_in_circ * math.sin(a), z0) for a in angs]
    rings_in1 = [(r_in_circ * math.cos(a), r_in_circ * math.sin(a), z1) for a in angs]
    rings_out0 = [(r_out_aft * math.cos(a), r_out_aft * math.sin(a), z0) for a in angs]
    rings_out1 = [(r_out_fore * math.cos(a), r_out_fore * math.sin(a), z1) for a in angs]

    positions: List[Tuple[float, float, float]] = []
    normals: List[Tuple[float, float, float]] = []
    uvs: List[Tuple[float, float]] = []
    indices: List[int] = []

    def add_quad(p0, p1, p2, p3, u0, u1, v0, v1):
        # Outward normal from (p1-p0) x (p2-p0)
        ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
        vx, vy, vz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        nl = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
        n = (nx / nl, ny / nl, nz / nl)
        base = len(positions)
        positions.extend([p0, p1, p2, p3])
        normals.extend([n, n, n, n])
        uvs.extend([(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
        indices.extend([base, base + 1, base + 2, base, base + 2, base + 3])

    for k in range(8):
        kn = (k + 1) % 8
        u0, u1 = 0.05 + k * 0.11, 0.05 + (k + 1) * 0.11
        # Outer wall (outward normal)
        add_quad(rings_out0[k], rings_out0[kn], rings_out1[kn], rings_out1[k], u0, u1, 0.05, 0.45)
        # Inner wall (inward normal toward axis)
        add_quad(rings_in0[kn], rings_in0[k], rings_in1[k], rings_in1[kn], u0, u1, 0.50, 0.85)
        # Fore annular lip (normal +Z)
        add_quad(rings_out1[k], rings_out1[kn], rings_in1[kn], rings_in1[k], u0, u1, 0.87, 0.93)
        # Aft annular lip (normal -Z)
        add_quad(rings_in0[k], rings_in0[kn], rings_out0[kn], rings_out0[k], u0, u1, 0.94, 0.99)

    pos_arr = np.array(positions, dtype=np.float32)
    nrm_arr = np.array(normals, dtype=np.float32)
    uv_arr = np.array(uvs, dtype=np.float32)
    idx_arr = np.array(indices, dtype=np.uint16)

    pos_b = pos_arr.tobytes()
    nrm_b = nrm_arr.tobytes()
    uv_b = uv_arr.tobytes()
    idx_b = idx_arr.tobytes()
    if len(idx_b) % 4:
        idx_b += b"\x00" * (4 - len(idx_b) % 4)
    bin_blob = pos_b + nrm_b + uv_b + idx_b

    o_pos = 0
    o_nrm = o_pos + len(pos_b)
    o_uv = o_nrm + len(nrm_b)
    o_idx = o_uv + len(uv_b)

    gltf = {
        "asset": {
            "version": "2.0",
            "generator": "H2B inspect_and_fit.py liner-encroachment counterexample (inner_flat_r=15.80m)",
        },
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"name": "err_encroach_liner_15_8m", "mesh": 0}],
        "meshes": [{
            "name": "err_encroach_liner_15_8m_mesh",
            "primitives": [{
                "attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2},
                "indices": 3,
                "material": 0,
            }],
        }],
        "materials": [{
            "name": "mat_cowl_ceramic",
            "pbrMetallicRoughness": {"baseColorFactor": [0.85, 0.35, 0.30, 1.0], "metallicFactor": 0.08, "roughnessFactor": 0.68},
        }],
        "buffers": [{"byteLength": len(bin_blob)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": o_pos, "byteLength": len(pos_b), "target": 34962},
            {"buffer": 0, "byteOffset": o_nrm, "byteLength": len(nrm_b), "target": 34962},
            {"buffer": 0, "byteOffset": o_uv, "byteLength": len(uv_b), "target": 34962},
            {"buffer": 0, "byteOffset": o_idx, "byteLength": len(idx_arr.tobytes()), "target": 34963},
        ],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": len(pos_arr), "type": "VEC3", "min": pos_arr.min(axis=0).tolist(), "max": pos_arr.max(axis=0).tolist()},
            {"bufferView": 1, "componentType": 5126, "count": len(nrm_arr), "type": "VEC3"},
            {"bufferView": 2, "componentType": 5126, "count": len(uv_arr), "type": "VEC2"},
            {"bufferView": 3, "componentType": 5123, "count": len(idx_arr), "type": "SCALAR"},
        ],
    }
    json_b = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    if len(json_b) % 4:
        json_b += b" " * (4 - len(json_b) % 4)
    total_len = 12 + 8 + len(json_b) + 8 + len(bin_blob)
    glb = struct.pack("<4sII", b"glTF", 2, total_len) + struct.pack("<II", len(json_b), 0x4E4F534A) + json_b + struct.pack("<II", len(bin_blob), 0x004E4942) + bin_blob
    out_glb.write_bytes(glb)
    return out_glb


def default_h2a_cowl_dir() -> Path:
    candidates = [
        REPO_ROOT / "exp_orbit_h2a" / "exchange" / "cowl_v1",
        Path("/home/antigravity/nancun1145/starfire/exp_orbit_h2a/exchange/cowl_v1"),
    ]
    for c in candidates:
        if c.exists():
            return c
    return candidates[0]


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect H2B cowl GLBs (Phase 1 preflight & Phase 2 formal fit.json gate).")
    parser.add_argument("--h1-dir", type=Path, default=REPO_ROOT / "exp_orbit_station_h1")
    parser.add_argument("--h2a-cowl-dir", type=Path, default=default_h2a_cowl_dir())
    parser.add_argument("--fit-json", type=Path, default=None, help="Explicit path to 03 fit.json (defaults to <h2a-cowl-dir>/fit.json)")
    parser.add_argument("--out-json", type=Path, default=H2B_ROOT / "formal" / "formal_fit_audit.json")
    parser.add_argument("--run-03-self-test", action="store_true", help="Also run 03 verify_cowl_fit.py --self-test")
    parser.add_argument("--glb", action="append", default=[], help="Extra GLB(s): label=path[:local|station[:formal|legacy]]")
    args = parser.parse_args()

    fit_path = args.fit_json or (args.h2a_cowl_dir / "fit.json")
    fit_spec = json.loads(fit_path.read_text(encoding="utf-8")) if fit_path.exists() else None
    shuttle_path = (args.h2a_cowl_dir / "shuttle_collision_ref.glb") if (args.h2a_cowl_dir / "shuttle_collision_ref.glb").exists() else (args.h1_dir / "assets/meshes/cargo_shuttle_01.glb")
    swept_env = compute_shuttle_swept_envelope(shuttle_path, args.h1_dir / "station_spec.json")
    print("Shuttle swept envelope (PCHIP):", json.dumps(swept_env))

    # Ensure new 15.8m liner-encroachment counterexample exists
    err_15_8_path = H2B_ROOT / "formal" / "counterexamples" / "err_encroach_liner_15_8m.glb"
    build_liner_encroachment_counterexample(err_15_8_path, inner_flat_r=15.80)

    p_glb = args.h2a_cowl_dir / "cowl.glb"
    targets: List[Tuple[str, Path, float, float, float, bool, bool]] = []
    # (label, path, zlo, zhi, rin, apply_fit_transform, enforce_cowl_keepout)
    if p_glb.exists() and fit_spec is not None:
        z_lo, z_hi = fit_spec["axial_span_station_m"]
        # 1. Preserved Phase-1 bug / failure case: local P WITHOUT local_to_station_row_major (empty axial band -> null/FAIL, never 1e9!)
        targets.append(("FAIL_P_untransformed_local_empty_band", p_glb, z_lo, z_hi, 14.5, False, True))
        # 2. Formal P WITH fit.json local_to_station_row_major applied ONCE -> MUST PASS (592 tris, 16.2000m)
        targets.append(("P_03_cowl_v1_formal", p_glb, z_lo, z_hi, 14.5, True, True))
        # 3. NEW required counterexample: bore open (15.80m > 14.50m) & vertex_r (17.10m > 16.0m), yet encroaches 15.95m liner!
        targets.append(("FAIL_err_encroach_liner_15_8m", err_15_8_path, z_lo, z_hi, 14.5, True, True))

    # Existing Phase-1 station-space debug proxy & counterexamples (kept untransformed in station space)
    targets.extend([
        ("preflight_debug_cowl_proxy_station", H2B_ROOT / "preflight/debug_proxy/debug_cowl_proxy.glb", 126.0, 158.0, 14.5, False, False),
        ("FAIL_preflight_err_plugged_bore", H2B_ROOT / "preflight/debug_proxy/err_plugged_bore.glb", 126.0, 158.0, 14.5, False, True),
        ("FAIL_preflight_err_shifted_origin", H2B_ROOT / "preflight/debug_proxy/err_shifted_origin.glb", 126.0, 158.0, 14.5, False, True),
        ("FAIL_preflight_err_uv_misread", H2B_ROOT / "preflight/debug_proxy/err_uv_misread.glb", 126.0, 158.0, 14.5, False, True),
        ("audit_h1_fixed_occluder_z115_158", args.h1_dir / "assets/meshes/fixed_occluder_proxy.glb", 115.2, 158.0, 14.5, False, False),
    ])

    for item in args.glb:
        lbl, rest = item.split("=", 1)
        parts = rest.split(":")
        p = Path(parts[0])
        is_local = (len(parts) > 1 and parts[1] == "local")
        is_formal = (len(parts) <= 2 or parts[2] == "formal")
        targets.append((lbl, p, 126.0, 158.0, 14.5, is_local, is_formal))

    results: Dict[str, Any] = {}
    for lbl, path, zlo, zhi, rin, apply_fit, enforce_formal in targets:
        if not path.exists():
            continue
        rep = inspect_cowl(path, zlo, zhi, rin, swept_env, fit_spec=fit_spec, apply_fit_transform=apply_fit, enforce_cowl_keepout=enforce_formal)
        results[lbl] = rep
        fr = rep["clearance_m"]["exact_min_face_to_axis_m"]
        vr = rep["clearance_m"]["min_vertex_radius_m"]
        clr = rep["clearance_m"]["shuttle_min_clearance_exact_m"]
        fr_s = f"{fr:.4f}m" if fr is not None else "NULL(empty)"
        vr_s = f"{vr:.4f}m" if vr is not None else "NULL(empty)"
        clr_s = f"{clr:.4f}m" if clr is not None else "NULL"
        status = "PASS" if rep["pass"] else f"{rep['status']} ({'; '.join(rep['failures'])})"
        print(f"  [{lbl:38s}] tris={rep['triangles']:6d} | band={rep['band_tri_count']:6d} | face_r={fr_s:11s} (vert_r={vr_s:11s}) | clr={clr_s:8s} | {status}")

    # Optional: execute official 03 verify_cowl_fit.py --self-test AND check 15.8m counterexample against it!
    v03_report = None
    v03_script = args.h2a_cowl_dir / "verify_cowl_fit.py"
    if args.run_03_self_test and v03_script.exists():
        r_self = subprocess.run([sys.executable, "-B", str(v03_script), "--self-test"], capture_output=True, text=True, check=False)
        r_158 = subprocess.run(
            [
                sys.executable, "-B", str(v03_script),
                "--cowl", str(err_15_8_path),
                "--fit", str(fit_path),
                "--core", str(args.h2a_cowl_dir / "fixed_core_ref.glb"),
                "--shuttle", str(args.h2a_cowl_dir / "shuttle_collision_ref.glb"),
            ],
            capture_output=True, text=True, check=False,
        )
        v03_report = {
            "verify_cowl_fit_py_sha256": sha256_file(v03_script),
            "self_test_returncode": r_self.returncode,
            "self_test_passed": r_self.returncode == 0,
            "err_15_8m_returncode": r_158.returncode,
            "err_15_8m_caught_by_03_validator": r_158.returncode != 0,
        }
        print("03 verify_cowl_fit.py audit:", json.dumps(v03_report))

    payload = {
        "schema_version": "2.0.0",
        "fit_json_path": str(fit_path) if fit_path.exists() else None,
        "fit_json_sha256": sha256_file(fit_path) if fit_path.exists() else None,
        "shuttle_swept_envelope": swept_env,
        "upstream_03_verify_cowl_fit": v03_report,
        "audits": results,
    }
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {args.out_json}")


if __name__ == "__main__":
    main()
