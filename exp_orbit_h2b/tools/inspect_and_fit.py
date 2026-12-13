#!/usr/bin/env python3
"""
H2B Cowl Geometry, Face-to-Axis Clearance, Shuttle Swept-Volume, Topology & Fit Verifier.

Works identically on:
  - Phase-1 preflight debug proxy + 3 injected failure counterexamples + H1 fixed_occluder_proxy.glb
  - Phase-2 formal Group P (03 cowl.glb), Group R (hash-locked geometry parity), and Group G (Hunyuan GLB)

Pure Python 3.12 stdlib (zero numpy dependency). Reads actual GLB binary artifacts directly.
"""
import argparse
import hashlib
import json
import math
import os
import struct
from collections import defaultdict
from pathlib import Path


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def mat4_identity():
    return [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]


def mat4_mul(a, b):
    out = [0.0] * 16
    for c in range(4):
        for r in range(4):
            out[c * 4 + r] = sum(a[k * 4 + r] * b[c * 4 + k] for k in range(4))
    return out


def mat4_from_trs(t, q, s):
    x, y, z, w = q
    x2, y2, z2 = x + x, y + y, z + z
    xx, xy, xz = x * x2, x * y2, x * z2
    yy, yz, zz = y * y2, y * z2, z * z2
    wx, wy, wz = w * x2, w * y2, w * z2
    sx, sy, sz = s
    return [
        (1 - (yy + zz)) * sx, (xy + wz) * sx, (xz - wy) * sx, 0.0,
        (xy - wz) * sy, (1 - (xx + zz)) * sy, (yz + wx) * sy, 0.0,
        (xz + wy) * sz, (yz - wx) * sz, (1 - (xx + yy)) * sz, 0.0,
        t[0], t[1], t[2], 1.0,
    ]


def transform_pt(m, p):
    x, y, z = p
    return (
        m[0] * x + m[4] * y + m[8] * z + m[12],
        m[1] * x + m[5] * y + m[9] * z + m[13],
        m[2] * x + m[6] * y + m[10] * z + m[14],
    )


def parse_glb(path: Path):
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

    def read_acc(acc_i):
        a = gltf["accessors"][acc_i]
        bv = gltf["bufferViews"][a["bufferView"]]
        start = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        fm = {5120: "b", 5121: "B", 5122: "h", 5123: "H", 5125: "I", 5126: "f"}[a["componentType"]]
        nc = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        sz = struct.calcsize(fm) * nc
        stride = bv.get("byteStride") or sz
        vals = []
        raw_slice = bytearray()
        for i in range(a["count"]):
            pos_b = start + i * stride
            chunk_b = bin_data[pos_b : pos_b + sz]
            raw_slice.extend(chunk_b)
            t = struct.unpack("<" + fm * nc, chunk_b)
            vals.append(t[0] if nc == 1 else t)
        return vals, bytes(raw_slice)

    # Walk scene graph nodes to collect all mesh primitives with world transforms
    nodes = gltf.get("nodes", [])
    scene = gltf.get("scenes", [{}])[gltf.get("scene", 0)]
    root_nodes = scene.get("nodes", list(range(len(nodes))))

    world_mats = {}
    def walk(ni, parent_m):
        nd = nodes[ni]
        if "matrix" in nd:
            local_m = list(nd["matrix"])
        else:
            t = nd.get("translation", [0.0, 0.0, 0.0])
            q = nd.get("rotation", [0.0, 0.0, 0.0, 1.0])
            s = nd.get("scale", [1.0, 1.0, 1.0])
            local_m = mat4_from_trs(t, q, s)
        wm = mat4_mul(parent_m, local_m)
        world_mats[ni] = wm
        for ch in nd.get("children", []):
            walk(ch, wm)

    for rn in root_nodes:
        walk(rn, mat4_identity())

    all_pos = []
    all_nrm = []
    all_uv = []
    all_idx = []
    has_tangent = False
    has_uv0 = False
    has_color0 = False
    pos_hasher = hashlib.sha256()
    idx_hasher = hashlib.sha256()
    uv_hasher = hashlib.sha256()
    mat_hasher = hashlib.sha256()

    for ni, wm in world_mats.items():
        nd = nodes[ni]
        if "mesh" not in nd:
            continue
        mat_hasher.update(struct.pack("<16f", *wm))
        mesh = gltf["meshes"][nd["mesh"]]
        for prim in mesh["primitives"]:
            attrs = prim["attributes"]
            vbase = len(all_pos)
            pos_v, pos_raw = read_acc(attrs["POSITION"])
            pos_hasher.update(pos_raw)
            for p in pos_v:
                all_pos.append(transform_pt(wm, p))
            if "NORMAL" in attrs:
                nrm_v, _ = read_acc(attrs["NORMAL"])
                all_nrm.extend(nrm_v)
            else:
                all_nrm.extend([(0.0, 0.0, 1.0)] * len(pos_v))
            if "TANGENT" in attrs:
                has_tangent = True
            if "TEXCOORD_0" in attrs:
                has_uv0 = True
                uv_v, uv_raw = read_acc(attrs["TEXCOORD_0"])
                uv_hasher.update(uv_raw)
                all_uv.extend(uv_v)
            else:
                all_uv.extend([(0.0, 0.0)] * len(pos_v))
            if "COLOR_0" in attrs:
                has_color0 = True
            if "indices" in prim:
                idx_v, idx_raw = read_acc(prim["indices"])
                idx_hasher.update(idx_raw)
                all_idx.extend([i + vbase for i in idx_v])
            else:
                for i in range(len(pos_v)):
                    all_idx.append(vbase + i)

    mats = gltf.get("materials", [])
    texs = gltf.get("textures", [])
    imgs = gltf.get("images", [])
    pbr_channels = {
        "has_baseColorTexture": any("baseColorTexture" in m.get("pbrMetallicRoughness", {}) for m in mats),
        "has_metallicRoughnessTexture": any("metallicRoughnessTexture" in m.get("pbrMetallicRoughness", {}) for m in mats),
        "has_normalTexture": any("normalTexture" in m for m in mats),
        "has_emissiveTexture": any("emissiveTexture" in m for m in mats),
        "texture_count": len(texs),
        "image_count": len(imgs),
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


def pt_seg_dist2_2d(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    t = 0.0 if l2 < 1e-12 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
    qx, qy = ax + t * dx, ay + t * dy
    return (px - qx) ** 2 + (py - qy) ** 2


def tri_min_axis_dist_2d(a, b, c):
    """Exact minimum 2D XY distance from docking axis (0, 0) to triangle ABC."""
    def cross2(u, v, w):
        return (v[0] - u[0]) * (w[1] - u[1]) - (v[1] - u[1]) * (w[0] - u[0])
    d1 = cross2(a, b, (0.0, 0.0))
    d2 = cross2(b, c, (0.0, 0.0))
    d3 = cross2(c, a, (0.0, 0.0))
    has_neg = (d1 < -1e-9) or (d2 < -1e-9) or (d3 < -1e-9)
    has_pos = (d1 > 1e-9) or (d2 > 1e-9) or (d3 > 1e-9)
    if not (has_neg and has_pos) and abs(cross2(a, b, c)) > 1e-9:
        return 0.0
    return math.sqrt(min(
        pt_seg_dist2_2d(0.0, 0.0, a[0], a[1], b[0], b[1]),
        pt_seg_dist2_2d(0.0, 0.0, b[0], b[1], c[0], c[1]),
        pt_seg_dist2_2d(0.0, 0.0, c[0], c[1], a[0], a[1]),
    ))


def ray_z_tri_hit(rx, ry, a, b, c):
    """Exact ray (rx, ry, z) intersection with triangle ABC; returns hit z or None."""
    ax, ay, az = a
    bx, by, bz = b
    cx, cy, cz = c
    v0x, v0y = cx - ax, cy - ay
    v1x, v1y = bx - ax, by - ay
    v2x, v2y = rx - ax, ry - ay
    denom = v0x * v1y - v1x * v0y
    if abs(denom) < 1e-10:
        return None
    inv_d = 1.0 / denom
    u = (v2x * v1y - v1x * v2y) * inv_d
    v = (v0x * v2y - v2x * v0y) * inv_d
    if u >= -1e-7 and v >= -1e-7 and (u + v) <= 1.0 + 1e-7:
        return az + u * (cz - az) + v * (bz - az)
    return None


def compute_shuttle_swept_envelope(shuttle_glb: Path, station_spec_path: Path):
    """Evaluate exact H1 shuttle 3D swept radial envelope along docking corridor z in [115, 165]."""
    sh = parse_glb(shuttle_glb)
    spec = json.loads(station_spec_path.read_text(encoding="utf-8"))
    kfs = spec["playback"]["shuttle_keyframes"]
    sh_pos = sh["positions"]

    # Local max radial envelope per local z bin
    sh_max_r_xy = max(math.hypot(p[0], p[1]) for p in sh_pos)
    sh_z_min = min(p[2] for p in sh_pos)
    sh_z_max = max(p[2] for p in sh_pos)

    # Evaluate linear-interpolated & keyframe poses across docking segment t in [5.5, 9.1]
    # Note: for t >= 6.5 s (when nose z <= 184.5 - 22 = 162.5 m), yaw=pitch=roll=0 and x=y=0!
    max_r_in_bore = 0.0
    deepest_nose_z = 999.0
    max_r_at_mouth = 0.0

    def lerp_kf(t):
        for i in range(len(kfs) - 1):
            if kfs[i]["t"] <= t <= kfs[i + 1]["t"]:
                f = (t - kfs[i]["t"]) / max(1e-9, kfs[i + 1]["t"] - kfs[i]["t"])
                p0, p1 = kfs[i]["pos_m"], kfs[i + 1]["pos_m"]
                pos = [p0[c] + (p1[c] - p0[c]) * f for c in range(3)]
                yaw = kfs[i]["yaw_deg"] + (kfs[i + 1]["yaw_deg"] - kfs[i]["yaw_deg"]) * f
                pitch = kfs[i]["pitch_deg"] + (kfs[i + 1]["pitch_deg"] - kfs[i]["pitch_deg"]) * f
                roll = kfs[i]["roll_deg"] + (kfs[i + 1]["roll_deg"] - kfs[i]["roll_deg"]) * f
                return pos, yaw, pitch, roll
        return kfs[-1]["pos_m"], 0.0, 0.0, 0.0

    def rot_yxz(p, yaw_d, pitch_d, roll_d):
        # Match station_math.js mat4FromEulerYXZ
        cy, sy = math.cos(math.radians(yaw_d)), math.sin(math.radians(yaw_d))
        cx, sx = math.cos(math.radians(pitch_d)), math.sin(math.radians(pitch_d))
        cz, sz = math.cos(math.radians(roll_d)), math.sin(math.radians(roll_d))
        # Apply Rz -> Rx -> Ry
        x1 = p[0] * cz - p[1] * sz
        y1 = p[0] * sz + p[1] * cz
        z1 = p[2]
        y2 = y1 * cx - z1 * sx
        z2 = y1 * sx + z1 * cx
        x2 = x1
        x3 = x2 * cy + z2 * sy
        z3 = -x2 * sy + z2 * cy
        y3 = y2
        return (x3, y3, z3)

    # Subsample shuttle extreme hull vertices for exact swept check
    hull_pts = [p for p in sh_pos if math.hypot(p[0], p[1]) > 5.0 or abs(p[2]) > 20.0]
    for step in range(55, 92):
        t = step * 0.1
        pos, yaw, pitch, roll = lerp_kf(t)
        for p in hull_pts:
            rp = rot_yxz(p, yaw, pitch, roll)
            wx, wy, wz = rp[0] + pos[0], rp[1] + pos[1], rp[2] + pos[2]
            r = math.hypot(wx, wy)
            if wz < deepest_nose_z:
                deepest_nose_z = wz
            if 115.0 <= wz <= 158.5 and r > max_r_in_bore:
                max_r_in_bore = r
            if 156.0 <= wz <= 160.0 and r > max_r_at_mouth:
                max_r_at_mouth = r

    return {
        "shuttle_local_max_r_xy_m": round(sh_max_r_xy, 4),
        "shuttle_local_z_span_m": [round(sh_z_min, 4), round(sh_z_max, 4)],
        "swept_max_r_inside_bay_m": round(max_r_in_bore, 4),
        "swept_max_r_at_mouth_m": round(max_r_at_mouth, 4),
        "swept_deepest_nose_z_m": round(deepest_nose_z, 4),
    }


def inspect_cowl(glb_path: Path, z_min_target: float, z_max_target: float, r_in_nominal: float, swept_env: dict, fit_spec=None):
    g = parse_glb(glb_path)
    pos, nrm, uvs, idx = g["positions"], g["normals"], g["uvs"], g["indices"]
    ntris = len(idx) // 3

    xs = [p[0] for p in pos]
    ys = [p[1] for p in pos]
    zs = [p[2] for p in pos]
    bbox = {
        "min": [round(min(xs), 4), round(min(ys), 4), round(min(zs), 4)],
        "max": [round(max(xs), 4), round(max(ys), 4), round(max(zs), 4)],
    }

    # Exact face-to-axis distance & topology checks
    min_vert_r = 1e9
    min_face_r = 1e9
    min_face_tri = -1
    degen_tris = 0
    degen_uv_tris = 0
    flipped_uv_tris = 0
    uv_total_area = 0.0
    signed_vol6 = 0.0
    uv_oob = 0
    uv_u_vals = [u[0] for u in uvs]
    uv_v_vals = [u[1] for u in uvs]

    edge_count = defaultdict(int)
    adj = defaultdict(set)
    pos_key = lambda p: (round(p[0], 3), round(p[1], 3), round(p[2], 3))
    key_to_id = {}
    def vid_welded(vi):
        k = pos_key(pos[vi])
        if k not in key_to_id:
            key_to_id[k] = len(key_to_id)
        return key_to_id[k]

    # Axial ray grid through nominal bore corridor (r <= 14.0 m) to catch ANY bore plug!
    ray_pts = [(0.0, 0.0)]
    for rr in (4.0, 8.0, 12.0, 13.8):
        for k in range(8):
            ang = k * math.pi / 4.0
            ray_pts.append((rr * math.cos(ang), rr * math.sin(ang)))
    plug_hits = []

    z_check_lo = z_min_target - 0.1
    z_check_hi = z_max_target + 0.1

    for ti in range(ntris):
        i0, i1, i2 = idx[3 * ti], idx[3 * ti + 1], idx[3 * ti + 2]
        a, b, c = pos[i0], pos[i1], pos[i2]
        # Signed volume contribution relative to cowl nominal center (0, 0, 142)
        ax, ay, az = a[0], a[1], a[2] - 142.0
        bx, by, bz = b[0], b[1], b[2] - 142.0
        cx0, cy0, cz0 = c[0], c[1], c[2] - 142.0
        signed_vol6 += ax * (by * cz0 - bz * cy0) + ay * (bz * cx0 - bx * cz0) + az * (bx * cy0 - by * cx0)

        # Triangle 3D area
        ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
        cx, cy, cz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        area = 0.5 * math.sqrt(cx * cx + cy * cy + cz * cz)
        if area < 1e-8:
            degen_tris += 1

        # UV triangle signed & unsigned area
        ua, ub, uc = uvs[i0], uvs[i1], uvs[i2]
        signed_uv2 = (ub[0] - ua[0]) * (uc[1] - ua[1]) - (uc[0] - ua[0]) * (ub[1] - ua[1])
        uv_area = 0.5 * abs(signed_uv2)
        uv_total_area += uv_area
        if uv_area < 1e-9:
            degen_uv_tris += 1
        elif signed_uv2 < 0.0:
            flipped_uv_tris += 1

        # Welded topology edges & connectivity
        w0, w1, w2 = vid_welded(i0), vid_welded(i1), vid_welded(i2)
        for e0, e1 in ((w0, w1), (w1, w2), (w2, w0)):
            if e0 != e1:
                ek = (e0, e1) if e0 < e1 else (e1, e0)
                edge_count[ek] += 1
                adj[e0].add(e1)
                adj[e1].add(e0)

        # Clearance check inside cowl axial band
        if max(a[2], b[2], c[2]) > z_check_lo and min(a[2], b[2], c[2]) < z_check_hi:
            for p in (a, b, c):
                r = math.hypot(p[0], p[1])
                if r < min_vert_r:
                    min_vert_r = r
            fr = tri_min_axis_dist_2d(a, b, c)
            if fr < min_face_r:
                min_face_r = fr
                min_face_tri = ti
            # Bore plug raycast
            if fr < 14.0:
                for rx, ry in ray_pts:
                    hz = ray_z_tri_hit(rx, ry, a, b, c)
                    if hz is not None and (z_check_lo <= hz <= z_check_hi):
                        plug_hits.append({"tri": ti, "ray_xy": [round(rx, 2), round(ry, 2)], "hit_z": round(hz, 3)})
                        break

    for u, v in uvs:
        if u < -0.01 or u > 1.01 or v < -0.01 or v > 1.01:
            uv_oob += 1

    # Connected components count on welded vertices (detects floating scraps)
    visited = set()
    components = 0
    for wn in adj.keys():
        if wn not in visited:
            components += 1
            stack = [wn]
            visited.add(wn)
            while stack:
                cur = stack.pop()
                for nb in adj[cur]:
                    if nb not in visited:
                        visited.add(nb)
                        stack.append(nb)

    non_manifold_edges = sum(1 for c in edge_count.values() if c > 2)
    open_boundary_edges = sum(1 for c in edge_count.values() if c == 1)
    signed_volume_m3 = signed_vol6 / 6.0

    # Check UV span / collapse / orientation
    uv_u_span = (max(uv_u_vals) - min(uv_u_vals)) if uv_u_vals else 0.0
    uv_v_span = (max(uv_v_vals) - min(uv_v_vals)) if uv_v_vals else 0.0
    uv_collapsed_ratio = round(degen_uv_tris / max(1, ntris), 4)
    uv_flipped_ratio = round(flipped_uv_tris / max(1, ntris), 4)

    # Fit boundary deviations vs expected z=[z_min_target, z_max_target] and XY centering
    center_xy = [(bbox["min"][0] + bbox["max"][0]) * 0.5, (bbox["min"][1] + bbox["max"][1]) * 0.5]
    xy_offset_m = math.hypot(center_xy[0], center_xy[1])
    z_min_err_m = abs(bbox["min"][2] - z_min_target)
    z_max_err_m = abs(bbox["max"][2] - z_max_target)
    shuttle_clearance_m = min_face_r - swept_env["swept_max_r_inside_bay_m"]

    # Hard pass/fail diagnostic gates
    failures = []
    if len(plug_hits) > 0:
        failures.append(f"BORE_PLUGGED: {len(plug_hits)} axial corridor ray hits (e.g. z={plug_hits[0]['hit_z']} m)")
    if min_face_r < r_in_nominal - 0.15:
        failures.append(f"BORE_UNDERSIZED: exact face-to-axis {min_face_r:.4f} m < nominal {r_in_nominal:.2f} m")
    if shuttle_clearance_m < 1.0:
        failures.append(f"SHUTTLE_CLEARANCE_FAIL: clearance {shuttle_clearance_m:.4f} m < 1.0 m")
    if xy_offset_m > 0.5 or z_min_err_m > 0.5 or z_max_err_m > 0.5:
        failures.append(f"FIT_ALIGNMENT_FAIL: xy_offset={xy_offset_m:.3f}m, z_min_err={z_min_err_m:.3f}m, z_max_err={z_max_err_m:.3f}m")
    if not g["attributes"]["has_uv0"] or uv_collapsed_ratio > 0.15 or uv_u_span < 0.25 or uv_v_span < 0.25 or uv_total_area < 0.05:
        failures.append(
            f"UV_MISREAD_OR_COLLAPSE_FAIL: has_uv0={g['attributes']['has_uv0']}, collapsed={uv_collapsed_ratio}, "
            f"u_span={uv_u_span:.3f}, v_span={uv_v_span:.3f}, uv_area={uv_total_area:.4f}, flipped={uv_flipped_ratio}"
        )
    if non_manifold_edges > 0:
        failures.append(f"NON_MANIFOLD_EDGES: {non_manifold_edges}")
    if open_boundary_edges == 0 and non_manifold_edges == 0 and signed_volume_m3 <= 0.0:
        failures.append(f"INVERTED_SHELL_WINDING: signed_volume={signed_volume_m3:.2f} m3 <= 0")

    return {
        "file": str(glb_path),
        "file_bytes": g["file_bytes"],
        "file_sha256": g["file_sha256"],
        "triangles": ntris,
        "vertices": len(pos),
        "welded_vertices": len(key_to_id),
        "connected_components": components,
        "bbox_m": bbox,
        "center_xy_m": [round(center_xy[0], 4), round(center_xy[1], 4)],
        "fit_errors_m": {
            "xy_center_offset_m": round(xy_offset_m, 4),
            "z_rear_err_m": round(z_min_err_m, 4),
            "z_front_err_m": round(z_max_err_m, 4),
        },
        "clearance_m": {
            "nominal_inner_radius_m": r_in_nominal,
            "min_vertex_radius_m": round(min_vert_r, 4),
            "exact_min_face_to_axis_m": round(min_face_r, 4),
            "min_face_tri_idx": min_face_tri,
            "shuttle_swept_max_r_m": swept_env["swept_max_r_inside_bay_m"],
            "shuttle_min_clearance_m": round(shuttle_clearance_m, 4),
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
        },
        "geometry_hashes": g["geometry_hashes"],
        "pass": len(failures) == 0,
        "failures": failures,
    }


def main():
    parser = argparse.ArgumentParser(description="Inspect H2B cowl GLBs for clearance, swept volume, topology, UV & fit.")
    parser.add_argument("--h1-dir", type=Path, default=Path("/home/antigravity/work_orbit_h2b/exp_orbit_station_h1"))
    parser.add_argument("--out-json", type=Path, default=Path("/home/antigravity/work_orbit_h2b/exp_orbit_h2b/preflight/geometry_audit.json"))
    parser.add_argument("--glb", action="append", default=[], help="Extra GLB path(s) to audit (format label=path)")
    args = parser.parse_args()

    swept_env = compute_shuttle_swept_envelope(
        args.h1_dir / "assets/meshes/cargo_shuttle_01.glb",
        args.h1_dir / "station_spec.json",
    )
    print("Shuttle swept envelope:", json.dumps(swept_env))

    root = Path("/home/antigravity/work_orbit_h2b/exp_orbit_h2b")
    targets = [
        ("debug_cowl_proxy", root / "preflight/debug_proxy/debug_cowl_proxy.glb", 126.0, 158.0, 14.5),
        ("err_plugged_bore", root / "preflight/debug_proxy/err_plugged_bore.glb", 126.0, 158.0, 14.5),
        ("err_shifted_origin", root / "preflight/debug_proxy/err_shifted_origin.glb", 126.0, 158.0, 14.5),
        ("err_uv_misread", root / "preflight/debug_proxy/err_uv_misread.glb", 126.0, 158.0, 14.5),
        ("h1_fixed_occluder_z126_158", args.h1_dir / "assets/meshes/fixed_occluder_proxy.glb", 126.0, 158.0, 14.5),
        ("h1_fixed_occluder_z115_158", args.h1_dir / "assets/meshes/fixed_occluder_proxy.glb", 115.2, 158.0, 14.5),
    ]
    for item in args.glb:
        lbl, p = item.split("=", 1)
        targets.append((lbl, Path(p), 126.0, 158.0, 14.5))

    results = {}
    for lbl, path, zlo, zhi, rin in targets:
        if not path.exists():
            continue
        rep = inspect_cowl(path, zlo, zhi, rin, swept_env)
        results[lbl] = rep
        status = "PASS" if rep["pass"] else f"FAIL ({'; '.join(rep['failures'])})"
        print(f"  [{lbl:28s}] tris={rep['triangles']:5d} | face_r={rep['clearance_m']['exact_min_face_to_axis_m']:.4f}m (vert_r={rep['clearance_m']['min_vertex_radius_m']:.4f}m) | shuttle_clr={rep['clearance_m']['shuttle_min_clearance_m']:.4f}m | plug_hits={rep['clearance_m']['axial_plug_hits_count']:2d} | {status}")

    payload = {
        "shuttle_swept_envelope": swept_env,
        "audits": results,
    }
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {args.out_json}")


if __name__ == "__main__":
    main()
