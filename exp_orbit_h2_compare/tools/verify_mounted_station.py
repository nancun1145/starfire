#!/usr/bin/env python3
"""
Starfire-I Orbital Station (Experiment 06 / H2 Compare)
Independent Mounted Station & Cowl Geometry Verifier (Pure Python 3.12 Stdlib + Pillow ONLY).

Zero NumPy, zero OpenCV, zero hardcoded user-home-only paths.

Independently parses binary glTF 2.0 GLB assets (honoring full glTF node transform
hierarchies AND applying fit.json's local_to_station_row_major = T(0, 0, +126.0 m) ONCE
for replaceable cowls) and verifies:

  1. Exact byte SHA-256 of all pinned upstream freeze manifests, fit/spec contracts,
     candidate cowl GLBs, and station GLBs.
  2. Exact raw POSITION, INDEX, TEXCOORD_0, and node_matrix SHA-256 parity proving:
       P (cowl_v1/cowl.glb == P_cowl_v1.glb) == R_manual == R_transfer
       and G_cleaned != P.
  3. Exact analytic Z-slab-clipped triangle-level face-to-axis minimum distance for each
     mounted cowl (z in [126, 158] m):
       - >= 16.00 m hard floor (design 16.20 m)
       - radial clearance over hub_fixed_body_formal.glb outer liner (15.95 m) + exact 2D
         octagonal barrel non-intersection test
       - radial clearance over nominal docking bore (14.50 m)
       - radial clearance over Fritsch-Carlson PCHIP shuttle swept envelope (t=6.0..9.1 s,
         exact 9.9415 m, plus fit.json prose conservative 10.52 m)
       - 0 axial bore ray hits (41 rays inside r <= 14.2 m)
       - 0 collisions / overlap with cargo_pod_formal.glb (z in [71.78, 104.23] m)
       - 0 intrusion into rear hub interface keepout halfspace (z < 125.6 m)
  4. Station-wide assembly verification:
       - hub_fixed_body_formal.glb has 0 bore plug hits across z in [115.5, 158.0] m
         (exact min face r = 14.53 m >= 14.50 m; rear bulkhead at z = 115.0 m -> 3.0 m
         clear behind shuttle nose z = 118.0 m), proving H1's z = 124.5 +/- 1.2 m solid
         rib cap bug is fixed in H2A.
       - cargo_shuttle_formal.glb, cargo_pod_formal.glb, habitat_ring_formal.glb (LOD0),
         and habitat_ring_lod1.glb (LOD1) geometry, clearances, LOD reduction, and Pillow
         embedded PBR texture decode integrity.
  5. Explicit counterexample catches (MUST FAIL with structured diagnostics):
       (a) err_encroach_liner_15_8m.glb (vertex_r=17.1018 m fools vertex checks, yet exact
           face_r=15.8000 m < 16.00 m hard floor & encroaches 15.95 m liner!)
       (b) Synthetic in-memory double-translation test: P translated by T(0, 0, +252.0 m)
           -> z in [252, 284] m -> 0 triangles in [126, 158] m -> null (never 1e9) + FAIL!
       (c) H1 legacy fixed_occluder_proxy.glb (z in [115.5, 158.0] m) -> caught bore plug
           at z = 123.3 & 125.7 m (exact face_r = 0.0 m) + lamp protrusion 14.40 m!

Usage:
  python3 exp_orbit_h2_compare/tools/verify_mounted_station.py \\
      --h1-dir /path/to/exp_orbit_station_h1 \\
      --h2a-dir /path/to/exp_orbit_h2a \\
      --h2b-dir /path/to/exp_orbit_h2b
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import struct
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PIL import Image


# ---------------------------------------------------------------------------
# Authoritative Pinned SHA-256 Digests
# ---------------------------------------------------------------------------
PINNED_SHA256: Dict[str, str] = {
    "station_spec.json": "6ed289413f5c29c13e3946ac4b74f0609c3b20eee0f1cf3f37892d5b52dd9a4b",
    "station_v1/freeze.json": "c1dc5880db964c17e4d398329b90a51412e6893952f9fbfd0e3c9034f780d382",
    "cowl_v1/freeze.json": "6ea252907e514a5f05ca0e9c7557e25bbc7b36322a757868168fe39400971397",
    "candidates_v1/freeze.json": "71a710c3ff7a3852ba3b49d9cac7ef49fca1a15294a03a419525415b1046f64e",
    "cowl_v1/fit.json": "f1c728528220f8eaa102d0b2e74ae2c97c812cd6facbe30a6abfcf0b4b03992b",
    "cowl_v1/cowl.glb": "af4f6fc204e9a0fdd6b6dac0f7602fa11288a4d5090876bb40fa76c5f578b9b3",
    "candidates_v1/P_cowl_v1.glb": "af4f6fc204e9a0fdd6b6dac0f7602fa11288a4d5090876bb40fa76c5f578b9b3",
    "candidates_v1/R_manual.glb": "0fd5dfeedd0ac865119105fca3d889914c197cf1caffccb45a8f385365eb6678",
    "candidates_v1/R_transfer.glb": "49933bff17a33c1496f9cf3007f94ae4db958315e3b73303779c825ed1599802",
    "candidates_v1/G_cleaned.glb": "70fad8b59fd51c55cf58159e4cc463ad9ebef7424823a12734707e2df83f29d5",
    "candidates_v1/counterexamples/err_encroach_liner_15_8m.glb": "424ebb198112e4a5c38c9f9784a87863db397305308bcdc48d6f95f12989851e",
    "station_v1/assets/meshes/hub_fixed_body_formal.glb": "26043dec21ce8265af560768b212d09c11afea04625f97e7d817be0d2cd10f83",
    "station_v1/assets/meshes/cargo_shuttle_formal.glb": "0a9162551e4a2bb30e86f6ec4a97c20dc7722af0e5573d14aabcd306082853ac",
    "station_v1/assets/meshes/cargo_pod_formal.glb": "9b7f3c9f52c96a36824047d2be4967b4b062783ad5cae25361f3f0a6f9475951",
    "station_v1/assets/meshes/habitat_ring_formal.glb": "f4c9e5341847009472b1e21e7078321142797b56274458662c471dd502bedcd9",
    "station_v1/assets/meshes/habitat_ring_lod1.glb": "d03ede59c44ae64a8ee23a594ececd985d8b92ef6a3352ca90f0c61dcc12f947",
    "h1/assets/meshes/fixed_occluder_proxy.glb": "a5c4007e968d4d3af6be6866ab9795cbc6f152331a13cd07c73b0a2572c6c8c9",
}

Mat4 = Tuple[
    Tuple[float, float, float, float],
    Tuple[float, float, float, float],
    Tuple[float, float, float, float],
    Tuple[float, float, float, float],
]
Vec3 = Tuple[float, float, float]
Vec2 = Tuple[float, float]


# ---------------------------------------------------------------------------
# Path Discovery & Hashing Helpers (Zero Hardcoded User Paths)
# ---------------------------------------------------------------------------
def discover_compare_root() -> Path:
    here = Path(__file__).resolve()
    for p in here.parents:
        if p.name == "exp_orbit_h2_compare" or ((p / "tools").is_dir() and (p / "deliverables").is_dir()):
            return p
    return here.parents[1]


def discover_repo_root(compare_root: Path) -> Path:
    env_repo = os.environ.get("STARFIRE_REPO_ROOT")
    if env_repo:
        return Path(env_repo).expanduser().resolve()
    for candidate in (compare_root.parent, *compare_root.parents):
        if (candidate / ".git").exists() or (candidate / "exp_orbit_station_h1").is_dir():
            return candidate
    return compare_root.parent


def default_input_dir(compare_root: Path, repo_root: Path, env_key: str, subdir_name: str) -> Path:
    env_val = os.environ.get(env_key)
    if env_val:
        return Path(env_val).expanduser().resolve()
    pinned_base = Path(
        os.environ.get("STARFIRE_PINNED_INPUTS_DIR", str(compare_root / ".pinned_inputs"))
    ).expanduser()
    for cand in (pinned_base / subdir_name, repo_root / subdir_name):
        if cand.exists():
            return cand.resolve()
    return (repo_root / subdir_name).resolve()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Pure-Python 4x4 Matrix Math (Row-Major Float64)
# ---------------------------------------------------------------------------
def mat4_identity() -> Mat4:
    return (
        (1.0, 0.0, 0.0, 0.0),
        (0.0, 1.0, 0.0, 0.0),
        (0.0, 0.0, 1.0, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    )


def mat4_from_list(rows: Sequence[Sequence[float]]) -> Mat4:
    return (
        (float(rows[0][0]), float(rows[0][1]), float(rows[0][2]), float(rows[0][3])),
        (float(rows[1][0]), float(rows[1][1]), float(rows[1][2]), float(rows[1][3])),
        (float(rows[2][0]), float(rows[2][1]), float(rows[2][2]), float(rows[2][3])),
        (float(rows[3][0]), float(rows[3][1]), float(rows[3][2]), float(rows[3][3])),
    )


def mat4_from_col_major(vals: Sequence[float]) -> Mat4:
    # glTF node.matrix is 16 floats in column-major order -> transpose to row-major
    return (
        (float(vals[0]), float(vals[4]), float(vals[8]), float(vals[12])),
        (float(vals[1]), float(vals[5]), float(vals[9]), float(vals[13])),
        (float(vals[2]), float(vals[6]), float(vals[10]), float(vals[14])),
        (float(vals[3]), float(vals[7]), float(vals[11]), float(vals[15])),
    )


def mat4_to_col_major_f32_bytes(m: Mat4) -> bytes:
    return struct.pack(
        "<16f",
        m[0][0], m[1][0], m[2][0], m[3][0],
        m[0][1], m[1][1], m[2][1], m[3][1],
        m[0][2], m[1][2], m[2][2], m[3][2],
        m[0][3], m[1][3], m[2][3], m[3][3],
    )


def mat4_mul(a: Mat4, b: Mat4) -> Mat4:
    out: List[Tuple[float, float, float, float]] = []
    for r in range(4):
        ar0, ar1, ar2, ar3 = a[r]
        out.append((
            ar0 * b[0][0] + ar1 * b[1][0] + ar2 * b[2][0] + ar3 * b[3][0],
            ar0 * b[0][1] + ar1 * b[1][1] + ar2 * b[2][1] + ar3 * b[3][1],
            ar0 * b[0][2] + ar1 * b[1][2] + ar2 * b[2][2] + ar3 * b[3][2],
            ar0 * b[0][3] + ar1 * b[1][3] + ar2 * b[2][3] + ar3 * b[3][3],
        ))
    return (out[0], out[1], out[2], out[3])


def mat4_from_trs(t: Sequence[float], q: Sequence[float], s: Sequence[float]) -> Mat4:
    qx, qy, qz, qw = float(q[0]), float(q[1]), float(q[2]), float(q[3])
    x2, y2, z2 = qx + qx, qy + qy, qz + qz
    xx, xy, xz = qx * x2, qx * y2, qx * z2
    yy, yz, zz = qy * y2, qy * z2, qz * z2
    wx, wy, wz = qw * x2, qw * y2, qw * z2
    sx, sy, sz = float(s[0]), float(s[1]), float(s[2])
    return (
        ((1.0 - (yy + zz)) * sx, (xy - wz) * sy, (xz + wy) * sz, float(t[0])),
        ((xy + wz) * sx, (1.0 - (xx + zz)) * sy, (yz - wx) * sz, float(t[1])),
        ((xz - wy) * sx, (yz + wx) * sy, (1.0 - (xx + yy)) * sz, float(t[2])),
        (0.0, 0.0, 0.0, 1.0),
    )


def mat4_transform_points(m: Mat4, pts: Sequence[Vec3]) -> List[Vec3]:
    r00, r01, r02, tx = m[0]
    r10, r11, r12, ty = m[1]
    r20, r21, r22, tz = m[2]
    # Fast path for pure translation
    if (
        r00 == 1.0 and r01 == 0.0 and r02 == 0.0
        and r10 == 0.0 and r11 == 1.0 and r12 == 0.0
        and r20 == 0.0 and r21 == 0.0 and r22 == 1.0
    ):
        if tx == 0.0 and ty == 0.0 and tz == 0.0:
            return list(pts)
        return [(x + tx, y + ty, z + tz) for (x, y, z) in pts]
    return [
        (
            r00 * x + r01 * y + r02 * z + tx,
            r10 * x + r11 * y + r12 * z + ty,
            r20 * x + r21 * y + r22 * z + tz,
        )
        for (x, y, z) in pts
    ]


def mat4_to_json_rows(m: Mat4) -> List[List[float]]:
    return [[round(v, 6) for v in row] for row in m]


# ---------------------------------------------------------------------------
# Pure-Python Binary glTF 2.0 (GLB) Parser + Pillow Embedded Texture Auditor
# ---------------------------------------------------------------------------
_COMP_STRUCT: Dict[int, Tuple[str, int]] = {
    5120: ("b", 1),  # BYTE
    5121: ("B", 1),  # UNSIGNED_BYTE
    5122: ("h", 2),  # SHORT
    5123: ("H", 2),  # UNSIGNED_SHORT
    5125: ("I", 4),  # UNSIGNED_INT
    5126: ("f", 4),  # FLOAT
}
_TYPE_NC: Dict[str, int] = {
    "SCALAR": 1,
    "VEC2": 2,
    "VEC3": 3,
    "VEC4": 4,
    "MAT2": 4,
    "MAT3": 9,
    "MAT4": 16,
}


def parse_glb_pure_python(path: Path) -> Dict[str, Any]:
    raw = path.read_bytes()
    file_len = len(raw)
    if file_len < 28 or file_len % 4 != 0:
        raise ValueError(f"Invalid GLB length {file_len}: {path}")
    magic, version, total_len = struct.unpack_from("<4sII", raw, 0)
    if magic != b"glTF" or version != 2 or total_len != file_len:
        raise ValueError(
            f"Invalid GLB header magic={magic!r} version={version} total_len={total_len}/{file_len}: {path}"
        )

    off = 12
    gltf: Optional[Dict[str, Any]] = None
    bin_data = b""
    while off + 8 <= total_len:
        clen, ctype = struct.unpack_from("<II", raw, off)
        off += 8
        if off + clen > total_len:
            raise ValueError(f"Chunk overflow at offset {off} len {clen} > {total_len}: {path}")
        chunk = raw[off : off + clen]
        off += clen
        if ctype == 0x4E4F534A:  # JSON
            gltf = json.loads(chunk.decode("utf-8"))
        elif ctype == 0x004E4942:  # BIN
            bin_data = chunk
    if gltf is None:
        raise ValueError(f"Missing JSON chunk in GLB: {path}")

    # Validate bufferViews against BIN length
    bin_len = len(bin_data)
    bv_errors: List[str] = []
    buffer_views = gltf.get("bufferViews", [])
    for bvi, bv in enumerate(buffer_views):
        bv_off = bv.get("byteOffset", 0)
        bv_len = bv["byteLength"]
        if bv_off < 0 or bv_off + bv_len > bin_len:
            bv_errors.append(f"bufferView[{bvi}] out of BIN bounds ({bv_off}+{bv_len} > {bin_len})")

    accessors = gltf.get("accessors", [])

    def read_accessor(acc_idx: int) -> Tuple[List[Any], bytes]:
        acc = accessors[acc_idx]
        bv = buffer_views[acc["bufferView"]]
        start = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
        ct_fmt, ct_size = _COMP_STRUCT[acc["componentType"]]
        nc = _TYPE_NC[acc["type"]]
        elem_sz = ct_size * nc
        stride = bv.get("byteStride") or elem_sz
        count = int(acc["count"])
        fmt = "<" + (ct_fmt * nc)

        if stride == elem_sz:
            end = start + count * elem_sz
            raw_slice = bin_data[start:end]
            if nc == 1:
                vals = [v[0] for v in struct.iter_unpack(fmt, raw_slice)]
            else:
                vals = list(struct.iter_unpack(fmt, raw_slice))
            return vals, raw_slice

        # Strided accessor fallback
        buf = bytearray(count * elem_sz)
        vals = []
        unpack_fn = struct.Struct(fmt).unpack_from
        for i in range(count):
            pos_b = start + i * stride
            buf[i * elem_sz : (i + 1) * elem_sz] = bin_data[pos_b : pos_b + elem_sz]
            tup = unpack_fn(bin_data, pos_b)
            vals.append(tup[0] if nc == 1 else tup)
        return vals, bytes(buf)

    # Walk glTF scene graph honoring both node.matrix and TRS
    nodes = gltf.get("nodes", [])
    scenes = gltf.get("scenes", [])
    if scenes:
        scene = scenes[gltf.get("scene", 0)]
        root_nodes = scene.get("nodes", list(range(len(nodes))))
    else:
        root_nodes = list(range(len(nodes)))

    world_mats: Dict[int, Mat4] = {}

    def walk(ni: int, parent_m: Mat4) -> None:
        nd = nodes[ni]
        if "matrix" in nd:
            local_m = mat4_from_col_major(nd["matrix"])
        else:
            t = nd.get("translation", (0.0, 0.0, 0.0))
            q = nd.get("rotation", (0.0, 0.0, 0.0, 1.0))
            s = nd.get("scale", (1.0, 1.0, 1.0))
            local_m = mat4_from_trs(t, q, s)
        wm = mat4_mul(parent_m, local_m)
        world_mats[ni] = wm
        for ch in nd.get("children", []):
            walk(ch, wm)

    for rn in root_nodes:
        walk(rn, mat4_identity())

    mesh_entries: List[Tuple[int, Mat4]] = []
    if nodes:
        for ni in sorted(world_mats.keys()):
            nd = nodes[ni]
            if "mesh" in nd:
                mesh_entries.append((nd["mesh"], world_mats[ni]))
    else:
        for mi in range(len(gltf.get("meshes", []))):
            mesh_entries.append((mi, mat4_identity()))

    all_pos: List[Vec3] = []
    all_nrm: List[Vec3] = []
    all_uv: List[Vec2] = []
    all_idx: List[int] = []

    pos_hasher = hashlib.sha256()
    idx_hasher = hashlib.sha256()
    uv_hasher = hashlib.sha256()
    mat_hasher = hashlib.sha256()

    has_uv0 = False
    has_tangent = False
    has_color0 = False
    has_part_id = False
    non_finite_positions = 0
    non_finite_normals = 0
    max_normal_len_err = 0.0
    max_tangent_orth_err = 0.0
    index_errors: List[str] = []
    primitive_count = 0
    vbase = 0

    for mi, wm in mesh_entries:
        mat_hasher.update(mat4_to_col_major_f32_bytes(wm))
        mesh = gltf["meshes"][mi]
        for p_i, prim in enumerate(mesh.get("primitives", [])):
            primitive_count += 1
            attrs = prim.get("attributes", {})
            pos_raw_vals, pos_raw_bytes = read_accessor(attrs["POSITION"])
            pos_hasher.update(pos_raw_bytes)
            n_v = len(pos_raw_vals)

            # Check finiteness & apply node world matrix
            for x, y, z in pos_raw_vals:
                if not (math.isfinite(x) and math.isfinite(y) and math.isfinite(z)):
                    non_finite_positions += 1
            pos_w = mat4_transform_points(wm, pos_raw_vals)
            all_pos.extend(pos_w)

            if "NORMAL" in attrs:
                nrm_vals, _ = read_accessor(attrs["NORMAL"])
                for nx, ny, nz in nrm_vals:
                    if not (math.isfinite(nx) and math.isfinite(ny) and math.isfinite(nz)):
                        non_finite_normals += 1
                    else:
                        err = abs(math.sqrt(nx * nx + ny * ny + nz * nz) - 1.0)
                        if err > max_normal_len_err:
                            max_normal_len_err = err
                all_nrm.extend(nrm_vals)
            else:
                all_nrm.extend([(0.0, 0.0, 1.0)] * n_v)

            if "TANGENT" in attrs:
                has_tangent = True
                tan_vals, _ = read_accessor(attrs["TANGENT"])
                if "NORMAL" in attrs:
                    for (tx, ty, tz, _tw), (nx, ny, nz) in zip(tan_vals, nrm_vals):
                        if math.isfinite(tx) and math.isfinite(ty) and math.isfinite(tz):
                            oerr = abs(tx * nx + ty * ny + tz * nz)
                            if oerr > max_tangent_orth_err:
                                max_tangent_orth_err = oerr

            if "TEXCOORD_0" in attrs:
                has_uv0 = True
                uv_vals, uv_raw_bytes = read_accessor(attrs["TEXCOORD_0"])
                uv_hasher.update(uv_raw_bytes)
                all_uv.extend(uv_vals)
            else:
                all_uv.extend([(0.0, 0.0)] * n_v)

            if "COLOR_0" in attrs:
                has_color0 = True
            if "_PART_ID" in attrs:
                has_part_id = True

            if "indices" in prim:
                idx_vals, idx_raw_bytes = read_accessor(prim["indices"])
                idx_hasher.update(idx_raw_bytes)
                if len(idx_vals) == 0 or len(idx_vals) % 3 != 0:
                    index_errors.append(f"prim[{p_i}] index count {len(idx_vals)} not multiple of 3")
                for iv in idx_vals:
                    if iv < 0 or iv >= n_v:
                        index_errors.append(f"prim[{p_i}] index {iv} out of range [0,{n_v})")
                        break
                all_idx.extend([iv + vbase for iv in idx_vals])
            else:
                all_idx.extend(range(vbase, vbase + n_v))
            vbase += n_v

    # Embedded PBR material & Pillow texture audit
    mats = gltf.get("materials", [])
    texs = gltf.get("textures", [])
    imgs = gltf.get("images", [])
    mat_names = [m.get("name", f"mat_{i}") for i, m in enumerate(mats)]

    embedded_images_audit: List[Dict[str, Any]] = []
    corrupt_images = 0
    for img_i, img_def in enumerate(imgs):
        if "bufferView" in img_def:
            bv = buffer_views[img_def["bufferView"]]
            bv_off = bv.get("byteOffset", 0)
            bv_len = bv["byteLength"]
            img_bytes = bin_data[bv_off : bv_off + bv_len]
            try:
                with Image.open(io.BytesIO(img_bytes)) as im:
                    im_fmt = im.format
                    im_size = list(im.size)
                    im_mode = im.mode
                    im.verify()
                embedded_images_audit.append({
                    "index": img_i,
                    "name": img_def.get("name"),
                    "mimeType": img_def.get("mimeType"),
                    "bytes": bv_len,
                    "format": im_fmt,
                    "size": im_size,
                    "mode": im_mode,
                    "valid": True,
                })
            except Exception as exc:
                corrupt_images += 1
                embedded_images_audit.append({
                    "index": img_i,
                    "name": img_def.get("name"),
                    "bytes": bv_len,
                    "valid": False,
                    "error": str(exc),
                })

    pbr_channels = {
        "has_baseColorTexture": any("baseColorTexture" in m.get("pbrMetallicRoughness", {}) for m in mats),
        "has_metallicRoughnessTexture": any(
            "metallicRoughnessTexture" in m.get("pbrMetallicRoughness", {}) for m in mats
        ),
        "has_normalTexture": any("normalTexture" in m for m in mats),
        "has_emissiveTexture": any("emissiveTexture" in m for m in mats),
        "texture_count": len(texs),
        "image_count": len(imgs),
        "pillow_verified_images": len(embedded_images_audit) - corrupt_images,
        "pillow_corrupt_images": corrupt_images,
        "image_resolutions": sorted({f"{e['size'][0]}x{e['size'][1]}" for e in embedded_images_audit if e.get("valid")}),
        "material_names": mat_names,
    }

    return {
        "file_path": str(path),
        "file_bytes": file_len,
        "file_sha256": sha256_bytes(raw),
        "node_count": len(nodes),
        "mesh_entry_count": len(mesh_entries),
        "primitive_count": primitive_count,
        "positions": all_pos,
        "normals": all_nrm,
        "uvs": all_uv,
        "indices": all_idx,
        "integrity": {
            "buffer_view_errors": bv_errors,
            "index_errors": index_errors,
            "non_finite_positions": non_finite_positions,
            "non_finite_normals": non_finite_normals,
            "max_normal_len_err": round(max_normal_len_err, 6),
            "max_tangent_orth_err": round(max_tangent_orth_err, 6),
        },
        "attributes": {
            "has_uv0": has_uv0,
            "has_tangent": has_tangent,
            "has_color0": has_color0,
            "has_part_id": has_part_id,
        },
        "pbr_channels": pbr_channels,
        "geometry_hashes": {
            "position_sha256": pos_hasher.hexdigest(),
            "index_sha256": idx_hasher.hexdigest(),
            "uv0_sha256": uv_hasher.hexdigest(),
            "node_matrices_sha256": mat_hasher.hexdigest(),
        },
    }


# ---------------------------------------------------------------------------
# Pure-Python Exact Analytic Geometry (Z-Clipped Face-to-Axis, Rays, Octagon)
# ---------------------------------------------------------------------------
def _seg_dist_to_origin_2d(ax: float, ay: float, bx: float, by: float) -> float:
    dx = bx - ax
    dy = by - ay
    l2 = dx * dx + dy * dy
    if l2 < 1e-14:
        return math.hypot(ax, ay)
    t = ((-ax) * dx + (-ay) * dy) / l2
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    return math.hypot(ax + t * dx, ay + t * dy)


def tri_min_dist_to_z_axis_2d(a: Vec3, b: Vec3, c: Vec3) -> float:
    """
    Exact minimum perpendicular Euclidean distance from 3D triangle ABC to the Z-axis
    (x=0, y=0), checking both interior (origin inside XY projection) and all 3 edges.
    """
    ax, ay = a[0], a[1]
    bx, by = b[0], b[1]
    cx, cy = c[0], c[1]

    c1 = (bx - ax) * (-ay) - (by - ay) * (-ax)
    c2 = (cx - bx) * (-by) - (cy - by) * (-bx)
    c3 = (ax - cx) * (-cy) - (ay - cy) * (-cx)
    area2 = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)

    has_neg = (c1 < -1e-9) or (c2 < -1e-9) or (c3 < -1e-9)
    has_pos = (c1 > 1e-9) or (c2 > 1e-9) or (c3 > 1e-9)
    if (not (has_neg and has_pos)) and abs(area2) > 1e-10:
        return 0.0

    d1 = _seg_dist_to_origin_2d(ax, ay, bx, by)
    d2 = _seg_dist_to_origin_2d(bx, by, cx, cy)
    d3 = _seg_dist_to_origin_2d(cx, cy, ax, ay)
    return min(d1, d2, d3)


def clip_tri_to_z_slab(a: Vec3, b: Vec3, c: Vec3, z_lo: float, z_hi: float) -> List[Vec3]:
    """Sutherland-Hodgman polygon clip of triangle ABC against z_lo <= z <= z_hi."""
    poly: List[Vec3] = [a, b, c]
    for z_plane, keep_above in ((z_lo, True), (z_hi, False)):
        if not poly:
            return []
        nxt: List[Vec3] = []
        m = len(poly)
        for i in range(m):
            p0 = poly[i]
            p1 = poly[(i + 1) % m]
            in0 = (p0[2] >= z_plane) if keep_above else (p0[2] <= z_plane)
            in1 = (p1[2] >= z_plane) if keep_above else (p1[2] <= z_plane)
            if in0:
                nxt.append(p0)
            if in0 != in1:
                dz = p1[2] - p0[2]
                t = (z_plane - p0[2]) / dz if abs(dz) > 1e-12 else 0.0
                nxt.append((
                    p0[0] + (p1[0] - p0[0]) * t,
                    p0[1] + (p1[1] - p0[1]) * t,
                    z_plane,
                ))
        poly = nxt
    return poly


def clipped_tri_min_dist_to_z_axis(a: Vec3, b: Vec3, c: Vec3, z_lo: float, z_hi: float) -> Optional[float]:
    """Exact minimum face-to-Z-axis distance for the portion of triangle ABC inside z in [z_lo, z_hi]."""
    zmin = min(a[2], b[2], c[2])
    zmax = max(a[2], b[2], c[2])
    if zmax < z_lo or zmin > z_hi:
        return None
    if zmin >= z_lo and zmax <= z_hi:
        return tri_min_dist_to_z_axis_2d(a, b, c)
    poly = clip_tri_to_z_slab(a, b, c, z_lo, z_hi)
    if len(poly) < 3:
        return None
    best = float("inf")
    p0 = poly[0]
    for k in range(1, len(poly) - 1):
        d = tri_min_dist_to_z_axis_2d(p0, poly[k], poly[k + 1])
        if d < best:
            best = d
    return best if math.isfinite(best) else None


# Exact 2D regular octagon (8 flat normals at k*45 deg, corners at 22.5 + k*45 deg)
_OCT_NORMALS: List[Tuple[float, float]] = [
    (math.cos(k * math.pi / 4.0), math.sin(k * math.pi / 4.0)) for k in range(8)
]


def _tri_intersects_octagon_2d(a: Vec3, b: Vec3, c: Vec3, flat_inradius: float, eps: float = 1e-5) -> bool:
    """
    Exact 2D convex clipping test: returns True iff the XY projection of triangle ABC
    penetrates strictly inside the regular octagon { (x,y) : x*nx + y*ny <= flat_inradius - eps }.
    """
    limit = flat_inradius - eps
    poly: List[Tuple[float, float]] = [(a[0], a[1]), (b[0], b[1]), (c[0], c[1])]
    for nx, ny in _OCT_NORMALS:
        nxt: List[Tuple[float, float]] = []
        m = len(poly)
        for i in range(m):
            p0 = poly[i]
            p1 = poly[(i + 1) % m]
            d0 = p0[0] * nx + p0[1] * ny - limit
            d1 = p1[0] * nx + p1[1] * ny - limit
            in0 = d0 <= 0.0
            in1 = d1 <= 0.0
            if in0:
                nxt.append(p0)
            if in0 != in1:
                denom = d0 - d1
                t = d0 / denom if abs(denom) > 1e-14 else 0.0
                nxt.append((p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t))
        poly = nxt
        if len(poly) < 3:
            return False
    # Verify non-zero clipped polygon area
    area2 = 0.0
    m = len(poly)
    for i in range(m):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % m]
        area2 += x0 * y1 - x1 * y0
    return abs(area2) > 1e-6


def build_axial_bore_rays() -> List[Tuple[float, float]]:
    """41 axial rays strictly inside the 14.50 m nominal docking bore."""
    rays: List[Tuple[float, float]] = [(0.0, 0.0)]
    for rr in (4.0, 8.0, 12.0, 13.8, 14.2):
        for k in range(8):
            ang = k * math.pi / 4.0
            rays.append((rr * math.cos(ang), rr * math.sin(ang)))
    return rays


def cast_axial_bore_rays(
    rays: Sequence[Tuple[float, float]],
    tris: Sequence[Tuple[int, Vec3, Vec3, Vec3]],
    z_lo: float,
    z_hi: float,
    max_records: int = 128,
) -> List[Dict[str, Any]]:
    """Cast +Z parallel rays through the docking corridor; return unique hit triangles in [z_lo, z_hi]."""
    hits: List[Dict[str, Any]] = []
    seen_tris = set()
    for ti, a, b, c in tris:
        ax, ay, az = a
        bx, by, bz = b
        cx, cy, cz = c
        v0x, v0y = cx - ax, cy - ay
        v1x, v1y = bx - ax, by - ay
        denom = v0x * v1y - v1x * v0y
        if abs(denom) <= 1e-10:
            continue
        inv_d = 1.0 / denom
        # Quick XY bounding box cull for rays (max ray radius 14.25m)
        if min(ax, bx, cx) > 14.25 or max(ax, bx, cx) < -14.25:
            continue
        if min(ay, by, cy) > 14.25 or max(ay, by, cy) < -14.25:
            continue
        for rx, ry in rays:
            v2x = rx - ax
            v2y = ry - ay
            u = (v2x * v1y - v1x * v2y) * inv_d
            if u < -1e-7 or u > 1.0 + 1e-7:
                continue
            v = (v0x * v2y - v2x * v0y) * inv_d
            if v < -1e-7 or (u + v) > 1.0 + 1e-7:
                continue
            zhit = az + u * (cz - az) + v * (bz - az)
            if z_lo <= zhit <= z_hi and ti not in seen_tris:
                seen_tris.add(ti)
                hits.append({
                    "tri": int(ti),
                    "ray_xy": [round(rx, 2), round(ry, 2)],
                    "hit_z": round(zhit, 4),
                })
                if len(hits) >= max_records:
                    return hits
                break
    return hits


def aabb_distance_3d(min_a: Sequence[float], max_a: Sequence[float], min_b: Sequence[float], max_b: Sequence[float]) -> Tuple[bool, float]:
    """Return (overlaps, min_euclidean_distance_m) between two 3D axis-aligned bounding boxes."""
    sq = 0.0
    overlaps = True
    for k in range(3):
        if max_a[k] < min_b[k]:
            d = min_b[k] - max_a[k]
            sq += d * d
            overlaps = False
        elif max_b[k] < min_a[k]:
            d = min_a[k] - max_b[k]
            sq += d * d
            overlaps = False
    return overlaps, math.sqrt(sq)


# ---------------------------------------------------------------------------
# Pure-Python Fritsch-Carlson PCHIP Shuttle Trajectory & Swept Envelope
# (Matches exp_orbit_station_h1/js/station_math.js evaluateShuttleState)
# ---------------------------------------------------------------------------
def pchip_slopes(ts: Sequence[float], ys: Sequence[float]) -> List[float]:
    n = len(ts)
    if n < 2:
        return [0.0] * n
    h = [ts[i + 1] - ts[i] for i in range(n - 1)]
    d = [(ys[i + 1] - ys[i]) / max(1e-12, h[i]) for i in range(n - 1)]
    if n == 2:
        return [d[0], d[0]]
    m = [0.0] * n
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


def pchip_eval(ts: Sequence[float], ys: Sequence[float], ms: Sequence[float], t: float) -> float:
    if t <= ts[0]:
        return ys[0]
    if t >= ts[-1]:
        return ys[-1]
    for i in range(len(ts) - 1):
        if ts[i] <= t <= ts[i + 1]:
            h = max(1e-12, ts[i + 1] - ts[i])
            s = (t - ts[i]) / h
            s2 = s * s
            s3 = s2 * s
            return (
                (2.0 * s3 - 3.0 * s2 + 1.0) * ys[i]
                + (s3 - 2.0 * s2 + s) * h * ms[i]
                + (-2.0 * s3 + 3.0 * s2) * ys[i + 1]
                + (s3 - s2) * h * ms[i + 1]
            )
    return ys[-1]


def euler_yxz_rot3(yaw_deg: float, pitch_deg: float, roll_deg: float) -> Tuple[Vec3, Vec3, Vec3]:
    cy, sy = math.cos(math.radians(yaw_deg)), math.sin(math.radians(yaw_deg))
    cx, sx = math.cos(math.radians(pitch_deg)), math.sin(math.radians(pitch_deg))
    cz, sz = math.cos(math.radians(roll_deg)), math.sin(math.radians(roll_deg))
    return (
        (cy * cz + sy * sx * sz, -cy * sz + sy * sx * cz, sy * cx),
        (cx * sz, cx * cz, -sx),
        (-sy * cz + cy * sx * sz, sy * sz + cy * sx * cz, cy * cx),
    )


def compute_shuttle_swept_envelope(shuttle_parsed: Dict[str, Any], station_spec: Dict[str, Any]) -> Dict[str, Any]:
    kfs = station_spec["playback"]["shuttle_keyframes"]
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

    # Deduplicate vertices to speed up dense sweep with zero loss of exactness
    sh_pos = list(set(shuttle_parsed["positions"]))
    sh_max_r_xy = max(math.hypot(x, y) for (x, y, _z) in sh_pos)
    sh_z_min = min(z for (_x, _y, z) in sh_pos)
    sh_z_max = max(z for (_x, _y, z) in sh_pos)

    max_r_in_bore = 0.0
    max_r_at_mouth = 0.0
    deepest_nose_z = float("inf")
    t_samples = [round(6.0 + 0.05 * i, 4) for i in range(63)]  # 6.00 .. 9.10s (63 samples)

    for t in t_samples:
        px = pchip_eval(ts, ch["px"], sl["px"], t)
        py = pchip_eval(ts, ch["py"], sl["py"], t)
        pz = pchip_eval(ts, ch["pz"], sl["pz"], t)
        yaw = pchip_eval(ts, ch["yaw"], sl["yaw"], t)
        pitch = pchip_eval(ts, ch["pitch"], sl["pitch"], t)
        roll = pchip_eval(ts, ch["roll"], sl["roll"], t)
        r0, r1, r2 = euler_yxz_rot3(yaw, pitch, roll)
        for lx, ly, lz in sh_pos:
            wx = r0[0] * lx + r0[1] * ly + r0[2] * lz + px
            wy = r1[0] * lx + r1[1] * ly + r1[2] * lz + py
            wz = r2[0] * lx + r2[1] * ly + r2[2] * lz + pz
            if wz < deepest_nose_z:
                deepest_nose_z = wz
            if 115.0 <= wz <= 158.5:
                wr = math.hypot(wx, wy)
                if wr > max_r_in_bore:
                    max_r_in_bore = wr
            if 156.0 <= wz <= 160.0:
                wr = math.hypot(wx, wy)
                if wr > max_r_at_mouth:
                    max_r_at_mouth = wr

    prose_conservative_r = 10.52
    return {
        "method": "Exact pure-Python Fritsch-Carlson PCHIP (63 samples across t=6.0..9.1 s, matches station_math.js)",
        "shuttle_glb_sha256": shuttle_parsed["file_sha256"],
        "shuttle_local_max_r_xy_m": round(sh_max_r_xy, 4),
        "shuttle_local_z_span_m": [round(sh_z_min, 4), round(sh_z_max, 4)],
        "t_range_s": [6.0, 9.1],
        "sample_count": len(t_samples),
        "swept_max_r_inside_bay_m": round(max_r_in_bore, 4),
        "swept_max_r_at_mouth_m": round(max_r_at_mouth, 4),
        "swept_deepest_nose_z_m": round(deepest_nose_z, 4),
        "fit_json_prose_conservative_r_m": prose_conservative_r,
        "prose_minus_measured_delta_m": round(prose_conservative_r - max_r_in_bore, 4),
    }


# ---------------------------------------------------------------------------
# Welded Topology & UV Metrics (Pure Python)
# ---------------------------------------------------------------------------
def compute_topology_and_uv(
    pos: Sequence[Vec3],
    uvs: Sequence[Vec2],
    indices: Sequence[int],
    z_mid: float,
    compute_welded: bool = True,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    ntris = len(indices) // 3
    degen_tris = 0
    signed_vol6 = 0.0

    uv_u_min, uv_u_max = float("inf"), float("-inf")
    uv_v_min, uv_v_max = float("inf"), float("-inf")
    uv_oob = 0
    for u, v in uvs:
        if u < uv_u_min:
            uv_u_min = u
        if u > uv_u_max:
            uv_u_max = u
        if v < uv_v_min:
            uv_v_min = v
        if v > uv_v_max:
            uv_v_max = v
        if u < -0.01 or u > 1.01 or v < -0.01 or v > 1.01:
            uv_oob += 1

    uv_total_area = 0.0
    degen_uv_tris = 0
    flipped_uv_tris = 0

    for t_i in range(ntris):
        i0 = indices[3 * t_i]
        i1 = indices[3 * t_i + 1]
        i2 = indices[3 * t_i + 2]
        ax, ay, az = pos[i0]
        bx, by, bz = pos[i1]
        cx, cy, cz = pos[i2]

        # Signed volume relative to (0, 0, z_mid)
        a0z, b0z, c0z = az - z_mid, bz - z_mid, cz - z_mid
        signed_vol6 += (
            ax * (by * c0z - b0z * cy)
            + ay * (b0z * cx - bx * c0z)
            + a0z * (bx * cy - by * cx)
        )

        # Triangle area
        abx, aby, abz = bx - ax, by - ay, bz - az
        acx, acy, acz = cx - ax, cy - ay, cz - az
        crx = aby * acz - abz * acy
        cry = abz * acx - abx * acz
        crz = abx * acy - aby * acx
        area = 0.5 * math.sqrt(crx * crx + cry * cry + crz * crz)
        if area < 1e-8:
            degen_tris += 1

        # UV triangle area & winding
        u0, v0 = uvs[i0]
        u1, v1 = uvs[i1]
        u2, v2 = uvs[i2]
        suv2 = (u1 - u0) * (v2 - v0) - (u2 - u0) * (v1 - v0)
        uarea = 0.5 * abs(suv2)
        uv_total_area += uarea
        if uarea < 1e-9:
            degen_uv_tris += 1
        elif suv2 < 0.0:
            flipped_uv_tris += 1

    welded_verts = 0
    non_manifold_edges = 0
    open_boundary_edges = 0
    components = 0
    top_comp_sizes: List[int] = []

    if compute_welded and pos:
        quant_map: Dict[Tuple[int, int, int], int] = {}
        v_to_w: List[int] = [0] * len(pos)
        for vi, (x, y, z) in enumerate(pos):
            key = (int(round(x * 1000.0)), int(round(y * 1000.0)), int(round(z * 1000.0)))
            wid = quant_map.get(key)
            if wid is None:
                wid = len(quant_map)
                quant_map[key] = wid
            v_to_w[vi] = wid
        welded_verts = len(quant_map)

        edge_counts: Dict[Tuple[int, int], int] = {}
        for t_i in range(ntris):
            w0 = v_to_w[indices[3 * t_i]]
            w1 = v_to_w[indices[3 * t_i + 1]]
            w2 = v_to_w[indices[3 * t_i + 2]]
            for p_a, p_b in ((w0, w1), (w1, w2), (w2, w0)):
                if p_a == p_b:
                    continue
                ek = (p_a, p_b) if p_a < p_b else (p_b, p_a)
                edge_counts[ek] = edge_counts.get(ek, 0) + 1

        parent = list(range(welded_verts))

        def uf_find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for (ea, eb), cnt in edge_counts.items():
            if cnt > 2:
                non_manifold_edges += 1
            elif cnt == 1:
                open_boundary_edges += 1
            ra, rb = uf_find(ea), uf_find(eb)
            if ra != rb:
                parent[rb] = ra

        comp_counts: Dict[int, int] = {}
        for i in range(welded_verts):
            r = uf_find(i)
            comp_counts[r] = comp_counts.get(r, 0) + 1
        components = len(comp_counts)
        top_comp_sizes = sorted(comp_counts.values(), reverse=True)[:8]

    topo = {
        "triangles": ntris,
        "vertices": len(pos),
        "welded_vertices": welded_verts,
        "connected_components": components,
        "top_component_vertex_counts": top_comp_sizes,
        "degenerate_tris": degen_tris,
        "non_manifold_edges": non_manifold_edges,
        "open_boundary_edges": open_boundary_edges,
        "signed_volume_m3": round(signed_vol6 / 6.0, 2),
    }
    uv_metrics = {
        "uv_u_span": round(uv_u_max - uv_u_min, 4) if uvs else 0.0,
        "uv_v_span": round(uv_v_max - uv_v_min, 4) if uvs else 0.0,
        "uv_total_area": round(uv_total_area, 4),
        "uv_degenerate_tris": degen_uv_tris,
        "uv_collapsed_ratio": round(degen_uv_tris / max(1, ntris), 4),
        "uv_flipped_ratio": round(flipped_uv_tris / max(1, ntris), 4),
        "uv_oob_verts": uv_oob,
    }
    return topo, uv_metrics


# ---------------------------------------------------------------------------
# Mounted Cowl Audit Engine
# ---------------------------------------------------------------------------
def audit_mounted_cowl(
    label: str,
    parsed: Dict[str, Any],
    ext_mat4: Mat4,
    transform_source: str,
    fit_spec: Dict[str, Any],
    swept_env: Dict[str, Any],
    hub_outer_liner_r_m: float,
    cargo_pod_bbox: Tuple[List[float], List[float]],
    rays: Sequence[Tuple[float, float]],
    is_synthetic_double_translation: bool = False,
) -> Dict[str, Any]:
    pos = mat4_transform_points(ext_mat4, parsed["positions"])
    uvs = parsed["uvs"]
    indices = parsed["indices"]
    ntris = len(indices) // 3

    z_min_target, z_max_target = (
        float(fit_spec["axial_span_station_m"][0]),
        float(fit_spec["axial_span_station_m"][1]),
    )
    r_bore_nominal = float(fit_spec["keepout"]["nominal_bore_radius_m"])  # 14.50 m
    r_liner_outer_spec = float(fit_spec["keepout"]["fixed_core_barrel_outer_flat_radius_m"])  # 15.95 m
    r_cowl_hard_floor = float(fit_spec["keepout"]["cowl_min_inner_face_radius_m"])  # 16.00 m
    r_cowl_design = float(fit_spec["keepout"]["cowl_design_inner_face_radius_m"])  # 16.20 m
    r_outer_max_allowed = float(fit_spec["envelope"]["max_outer_radius_m"])  # 26.20 m
    rear_keepout_z_max = 125.6
    for kv in fit_spec["keepout"].get("keepout_volumes", []):
        if kv.get("id") == "hub_rear_interface_and_cargo_port":
            rear_keepout_z_max = float(kv["z_station_max_m"])

    axial_tol = float(fit_spec["tolerances"]["axial_mating_tol_m"])  # 0.40 m
    coax_tol = float(fit_spec["tolerances"]["coaxial_centroid_tol_m"])  # 0.50 m
    tilt_tol = float(fit_spec["tolerances"]["axis_tilt_tol_deg"])  # 0.50 deg
    min_shuttle_clr = float(fit_spec["tolerances"]["min_shuttle_swept_clearance_m"])  # 4.50 m

    xs = [p[0] for p in pos]
    ys = [p[1] for p in pos]
    zs = [p[2] for p in pos]
    bbox_min = [min(xs), min(ys), min(zs)]
    bbox_max = [max(xs), max(ys), max(zs)]
    max_outer_r = max(math.hypot(x, y) for (x, y, _z) in pos)

    # Exact Z-slab-clipped face-to-axis distance over z in [126.0, 158.0] (with 1e-5 endpoint guard)
    slab_lo = z_min_target - 1e-5
    slab_hi = z_max_target + 1e-5

    band_tri_count = 0
    min_vert_r: Optional[float] = None
    min_face_r: Optional[float] = None
    min_face_tri: Optional[int] = None
    plug_cand_tris: List[Tuple[int, Vec3, Vec3, Vec3]] = []
    liner_oct_intersect_tris = 0

    for ti in range(ntris):
        a = pos[indices[3 * ti]]
        b = pos[indices[3 * ti + 1]]
        c = pos[indices[3 * ti + 2]]
        d_face = clipped_tri_min_dist_to_z_axis(a, b, c, slab_lo, slab_hi)
        if d_face is None:
            continue
        band_tri_count += 1
        vr = min(math.hypot(a[0], a[1]), math.hypot(b[0], b[1]), math.hypot(c[0], c[1]))
        if min_vert_r is None or vr < min_vert_r:
            min_vert_r = vr
        if min_face_r is None or d_face < min_face_r:
            min_face_r = d_face
            min_face_tri = ti
        if d_face < 14.3:
            plug_cand_tris.append((ti, a, b, c))
        # Check exact 2D intersection with permanent 15.95 m octagonal structural barrel (z in [126.0, 157.4])
        if min(a[2], b[2], c[2]) <= 157.4 + 1e-4 and max(a[2], b[2], c[2]) >= 126.0 - 1e-4:
            if d_face < hub_outer_liner_r_m / math.cos(math.pi / 8.0) + 1e-4:
                if _tri_intersects_octagon_2d(a, b, c, hub_outer_liner_r_m, eps=1e-4):
                    liner_oct_intersect_tris += 1

    plug_hits = (
        cast_axial_bore_rays(rays, plug_cand_tris, z_min_target - 0.1, z_max_target + 0.1)
        if plug_cand_tris
        else []
    )

    # Coaxial alignment & axis tilt
    center_xy = [0.5 * (bbox_min[0] + bbox_max[0]), 0.5 * (bbox_min[1] + bbox_max[1])]
    xy_offset_m = math.hypot(center_xy[0], center_xy[1])
    z_rear_err_m = abs(bbox_min[2] - z_min_target)
    z_front_err_m = abs(bbox_max[2] - z_max_target)

    aft_pts = [p for p in pos if p[2] <= bbox_min[2] + 3.0]
    fore_pts = [p for p in pos if p[2] >= bbox_max[2] - 3.0]
    if aft_pts:
        aft_c = (
            sum(p[0] for p in aft_pts) / len(aft_pts),
            sum(p[1] for p in aft_pts) / len(aft_pts),
            sum(p[2] for p in aft_pts) / len(aft_pts),
        )
    else:
        aft_c = (center_xy[0], center_xy[1], bbox_min[2])
    if fore_pts:
        fore_c = (
            sum(p[0] for p in fore_pts) / len(fore_pts),
            sum(p[1] for p in fore_pts) / len(fore_pts),
            sum(p[2] for p in fore_pts) / len(fore_pts),
        )
    else:
        fore_c = (center_xy[0], center_xy[1], bbox_max[2])

    aft_xy_err = math.hypot(aft_c[0], aft_c[1])
    fore_xy_err = math.hypot(fore_c[0], fore_c[1])
    ax_dx, ax_dy, ax_dz = fore_c[0] - aft_c[0], fore_c[1] - aft_c[1], fore_c[2] - aft_c[2]
    ax_len = math.sqrt(ax_dx * ax_dx + ax_dy * ax_dy + ax_dz * ax_dz)
    axis_tilt_deg = (
        math.degrees(math.acos(max(-1.0, min(1.0, abs(ax_dz) / ax_len)))) if ax_len > 1e-6 else 90.0
    )

    # Clearances
    liner_clr = (min_face_r - hub_outer_liner_r_m) if min_face_r is not None else None
    bore_clr = (min_face_r - r_bore_nominal) if min_face_r is not None else None
    shuttle_clr_exact = (
        (min_face_r - swept_env["swept_max_r_inside_bay_m"]) if min_face_r is not None else None
    )
    shuttle_clr_prose = (
        (min_face_r - swept_env["fit_json_prose_conservative_r_m"]) if min_face_r is not None else None
    )

    # Cargo pod collision & rear hub interface (z < 125.6 m) check
    pod_min, pod_max = cargo_pod_bbox
    pod_overlaps, pod_aabb_dist_m = aabb_distance_3d(bbox_min, bbox_max, pod_min, pod_max)
    pod_axial_gap_m = bbox_min[2] - pod_max[2]

    rear_intruding_verts = sum(1 for z in zs if z < rear_keepout_z_max - 1e-6)
    rear_intruding_tris = 0
    for ti in range(ntris):
        if min(pos[indices[3 * ti]][2], pos[indices[3 * ti + 1]][2], pos[indices[3 * ti + 2]][2]) < rear_keepout_z_max - 1e-6:
            rear_intruding_tris += 1
    rear_interface_clearance_m = bbox_min[2] - rear_keepout_z_max

    topo, uv_metrics = compute_topology_and_uv(pos, uvs, indices, 0.5 * (z_min_target + z_max_target), compute_welded=True)

    # Required formal material slots
    required_slots = fit_spec.get("material_slots_required", ["mat_cowl_ceramic", "mat_cowl_graphite", "mat_cowl_beacon"])
    missing_slots = [s for s in required_slots if s not in parsed["pbr_channels"]["material_names"]]

    # Hard pass/fail gates
    failures: List[str] = []
    warnings: List[str] = []

    if is_synthetic_double_translation or (bbox_min[2] > z_max_target + 50.0 and abs(bbox_min[2] - 2.0 * z_min_target) < 1.0):
        failures.append(
            f"DOUBLE_TRANSLATION_DETECTED: cowl positioned at z=[{bbox_min[2]:.2f}, {bbox_max[2]:.2f}] m "
            f"(~2x mount translation T(0,0,+252.0) instead of single T(0,0,+126.0) -> expected [{z_min_target:.1f}, {z_max_target:.1f}] m)"
        )

    if band_tri_count == 0 or min_face_r is None:
        failures.append(
            f"NO_TRIANGLES_IN_AXIAL_BAND: 0 triangles intersect station band [{z_min_target:.1f}, {z_max_target:.1f}] m "
            f"(mesh z=[{bbox_min[2]:.2f}, {bbox_max[2]:.2f}] m; reported as null/FAIL, never 1e9)"
        )
    else:
        if len(plug_hits) > 0:
            failures.append(f"BORE_PLUGGED: {len(plug_hits)} axial bore ray hits (e.g. z={plug_hits[0]['hit_z']} m)")
        if min_face_r < r_bore_nominal:
            failures.append(f"BORE_UNDERSIZED: exact face-to-axis {min_face_r:.4f} m < nominal bore {r_bore_nominal:.2f} m")
        if min_face_r < r_cowl_hard_floor or liner_oct_intersect_tris > 0:
            encroach = max(0.0, hub_outer_liner_r_m - min_face_r)
            failures.append(
                f"LINER_KEEPOUT_ENCROACHMENT: exact face-to-axis {min_face_r:.4f} m < cowl hard floor {r_cowl_hard_floor:.2f} m "
                f"(hub outer liner r={hub_outer_liner_r_m:.2f} m, radial encroachment={encroach:.4f} m, "
                f"octagonal_liner_intersect_tris={liner_oct_intersect_tris}, min_vertex_r={min_vert_r:.4f} m)"
            )
        if shuttle_clr_exact is not None and shuttle_clr_exact < min_shuttle_clr:
            failures.append(
                f"SHUTTLE_CLEARANCE_FAIL: exact PCHIP clearance {shuttle_clr_exact:.4f} m < required {min_shuttle_clr:.2f} m"
            )

    if xy_offset_m > coax_tol or aft_xy_err > coax_tol or fore_xy_err > coax_tol or z_rear_err_m > axial_tol or z_front_err_m > axial_tol:
        failures.append(
            f"FIT_ALIGNMENT_FAIL: xy_bbox={xy_offset_m:.3f}m, aft_xy={aft_xy_err:.3f}m, fore_xy={fore_xy_err:.3f}m (tol {coax_tol}m), "
            f"z_rear_err={z_rear_err_m:.3f}m, z_front_err={z_front_err_m:.3f}m (tol {axial_tol}m)"
        )
    if axis_tilt_deg > tilt_tol:
        failures.append(f"AXIS_TILT_FAIL: axis tilt {axis_tilt_deg:.4f} deg > tol {tilt_tol:.2f} deg")
    if max_outer_r > r_outer_max_allowed + 1e-4:
        failures.append(f"OUTER_ENVELOPE_EXCEEDED: max_outer_r {max_outer_r:.4f} m > {r_outer_max_allowed:.2f} m")
    if pod_overlaps:
        failures.append(f"CARGO_POD_COLLISION: AABB overlaps cargo_pod_formal.glb (axial_gap={pod_axial_gap_m:.3f} m)")
    if rear_intruding_verts > 0 or rear_intruding_tris > 0:
        failures.append(
            f"REAR_HUB_INTERFACE_INTRUSION: {rear_intruding_verts} verts / {rear_intruding_tris} tris below z={rear_keepout_z_max:.1f} m"
        )
    if not parsed["attributes"]["has_uv0"] or uv_metrics["uv_collapsed_ratio"] > 0.15 or uv_metrics["uv_u_span"] < 0.25 or uv_metrics["uv_v_span"] < 0.25:
        failures.append("UV_INTEGRITY_FAIL: missing or collapsed UV0")
    if topo["non_manifold_edges"] > 0:
        failures.append(f"NON_MANIFOLD_EDGES: {topo['non_manifold_edges']}")
    if topo["open_boundary_edges"] == 0 and topo["non_manifold_edges"] == 0 and topo["signed_volume_m3"] <= 0.0:
        failures.append(f"INVERTED_SHELL_WINDING: signed_volume={topo['signed_volume_m3']} m3 <= 0")
    if parsed["pbr_channels"]["pillow_corrupt_images"] > 0:
        failures.append(f"CORRUPT_EMBEDDED_IMAGES: {parsed['pbr_channels']['pillow_corrupt_images']}")
    if parsed["integrity"]["buffer_view_errors"] or parsed["integrity"]["index_errors"] or parsed["integrity"]["non_finite_positions"] > 0:
        failures.append("GLB_BINARY_INTEGRITY_FAIL")
    if missing_slots:
        warnings.append(f"MISSING_FORMAL_MATERIAL_SLOTS: {missing_slots}")

    passed = len(failures) == 0
    return {
        "label": label,
        "file": parsed["file_path"],
        "file_bytes": parsed["file_bytes"],
        "file_sha256": parsed["file_sha256"],
        "applied_transform": {
            "source": transform_source,
            "row_major": mat4_to_json_rows(ext_mat4),
        },
        "bbox_station_m": {
            "min": [round(v, 4) for v in bbox_min],
            "max": [round(v, 4) for v in bbox_max],
        },
        "max_outer_r_m": round(max_outer_r, 4),
        "band_tri_count": band_tri_count,
        "fit_errors": {
            "xy_center_offset_m": round(xy_offset_m, 4),
            "aft_centroid_xy_err_m": round(aft_xy_err, 4),
            "fore_centroid_xy_err_m": round(fore_xy_err, 4),
            "axis_tilt_deg": round(axis_tilt_deg, 4),
            "z_rear_err_m": round(z_rear_err_m, 4),
            "z_front_err_m": round(z_front_err_m, 4),
        },
        "clearance_m": {
            "nominal_bore_radius_m": r_bore_nominal,
            "hub_outer_liner_measured_flat_r_m": round(hub_outer_liner_r_m, 4),
            "hub_outer_liner_spec_flat_r_m": r_liner_outer_spec,
            "cowl_hard_floor_radius_m": r_cowl_hard_floor,
            "cowl_design_inner_radius_m": r_cowl_design,
            "min_vertex_radius_m": round(min_vert_r, 4) if min_vert_r is not None else None,
            "exact_min_face_to_axis_m": round(min_face_r, 4) if min_face_r is not None else None,
            "min_face_tri_idx": min_face_tri,
            "radial_clearance_over_hub_liner_m": round(liner_clr, 4) if liner_clr is not None else None,
            "hub_octagonal_liner_intersect_tris": liner_oct_intersect_tris,
            "radial_clearance_over_bore_m": round(bore_clr, 4) if bore_clr is not None else None,
            "shuttle_swept_max_r_exact_pchip_m": swept_env["swept_max_r_inside_bay_m"],
            "shuttle_clearance_exact_pchip_m": round(shuttle_clr_exact, 4) if shuttle_clr_exact is not None else None,
            "shuttle_swept_max_r_prose_conservative_m": swept_env["fit_json_prose_conservative_r_m"],
            "shuttle_clearance_prose_conservative_m": round(shuttle_clr_prose, 4) if shuttle_clr_prose is not None else None,
            "axial_bore_ray_count": len(rays),
            "axial_bore_ray_hits_count": len(plug_hits),
            "axial_bore_ray_hits_sample": plug_hits[:6],
        },
        "interface_and_collision": {
            "cargo_pod_z_span_m": [round(pod_min[2], 4), round(pod_max[2], 4)],
            "cargo_pod_aabb_overlap": pod_overlaps,
            "cargo_pod_axial_gap_m": round(pod_axial_gap_m, 4),
            "cargo_pod_min_aabb_dist_3d_m": round(pod_aabb_dist_m, 4),
            "rear_hub_keepout_z_max_m": rear_keepout_z_max,
            "rear_hub_intruding_verts": rear_intruding_verts,
            "rear_hub_intruding_tris": rear_intruding_tris,
            "rear_hub_axial_clearance_m": round(rear_interface_clearance_m, 4),
        },
        "topology": topo,
        "uv_and_pbr": {
            **parsed["attributes"],
            **parsed["pbr_channels"],
            **uv_metrics,
            "missing_formal_material_slots": missing_slots,
        },
        "geometry_hashes": parsed["geometry_hashes"],
        "integrity": parsed["integrity"],
        "pass": passed,
        "status": "PASS" if passed else ("UNTESTED_EMPTY_BAND" if band_tri_count == 0 else "FAIL"),
        "failures": failures,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# Hub / H1 Bore Plug & Station Mesh Audits
# ---------------------------------------------------------------------------
def audit_hub_or_h1_bore(
    label: str,
    parsed: Dict[str, Any],
    swept_env: Dict[str, Any],
    rays: Sequence[Tuple[float, float]],
    z_bore_lo: float = 115.5,
    z_bore_hi: float = 158.0,
    nominal_bore_r: float = 14.50,
    is_formal_h2a_hub: bool = False,
) -> Dict[str, Any]:
    pos = parsed["positions"]
    indices = parsed["indices"]
    ntris = len(indices) // 3
    xs = [p[0] for p in pos]
    ys = [p[1] for p in pos]
    zs = [p[2] for p in pos]
    bbox_min = [min(xs), min(ys), min(zs)]
    bbox_max = [max(xs), max(ys), max(zs)]

    # 1. Exact bore check across z in [115.5, 158.0] (excludes rear pressurized bulkhead at z=115.0)
    band_tris = 0
    min_vert_r: Optional[float] = None
    min_face_r: Optional[float] = None
    min_face_tri: Optional[int] = None
    plug_cand_tris: List[Tuple[int, Vec3, Vec3, Vec3]] = []

    # 2. Separate fore mouth band z in [126.0, 158.0] (catches H1 14.40 m guide lamp protrusion)
    fore_min_face_r: Optional[float] = None
    # 3. Rear pressurized bulkhead at z = 115.0 +/- 0.1 m
    bulkhead_tris_z115 = 0
    # 4. Outer structural liner barrel in z in (126.05, 157.5] (for formal H2A hub)
    outer_barrel_flat_rs: List[float] = []
    outer_barrel_max_vert_r = 0.0
    # 5. Bearing stator max radius in z in [-24.0, 24.0]
    bearing_stator_max_r = 0.0
    # 6. Rear radiators max z for z < -100.0
    radiator_max_z: Optional[float] = None

    for x, y, z in pos:
        r = math.hypot(x, y)
        if z > 126.05 and z <= 157.5 and r > outer_barrel_max_vert_r:
            outer_barrel_max_vert_r = r
        if -24.0 <= z <= 24.0 and r > bearing_stator_max_r:
            bearing_stator_max_r = r
        if z < -100.0 and r > 26.0:
            if radiator_max_z is None or z > radiator_max_z:
                radiator_max_z = z

    for ti in range(ntris):
        a = pos[indices[3 * ti]]
        b = pos[indices[3 * ti + 1]]
        c = pos[indices[3 * ti + 2]]
        zmin = min(a[2], b[2], c[2])
        zmax = max(a[2], b[2], c[2])

        # Rear bulkhead at z=115.0 m
        if abs(zmin - 115.0) < 0.05 and abs(zmax - 115.0) < 0.05:
            if tri_min_dist_to_z_axis_2d(a, b, c) < 1.0:
                bulkhead_tris_z115 += 1

        # Main bore z in [115.5, 158.0]
        d_bore = clipped_tri_min_dist_to_z_axis(a, b, c, z_bore_lo, z_bore_hi)
        if d_bore is not None:
            band_tris += 1
            vr = min(math.hypot(a[0], a[1]), math.hypot(b[0], b[1]), math.hypot(c[0], c[1]))
            if min_vert_r is None or vr < min_vert_r:
                min_vert_r = vr
            if min_face_r is None or d_bore < min_face_r:
                min_face_r = d_bore
                min_face_tri = ti
            if d_bore < 14.3:
                plug_cand_tris.append((ti, a, b, c))

        # Fore mouth z in [126.0, 158.0]
        d_fore = clipped_tri_min_dist_to_z_axis(a, b, c, 126.0, 158.0)
        if d_fore is not None:
            if fore_min_face_r is None or d_fore < fore_min_face_r:
                fore_min_face_r = d_fore

        # Measure outer flat barrel wall in z in [126.0, 157.5] (radial outward faces with r_vert > 16.0 and <= 17.5)
        if is_formal_h2a_hub and zmin >= 126.0 - 1e-4 and zmax <= 157.5 and zmax > 126.5:
            ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
            vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
            nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            nl = math.sqrt(nx * nx + ny * ny + nz * nz)
            if nl > 1e-9:
                nx, ny, nz = nx / nl, ny / nl, nz / nl
                if abs(nz) < 0.05:
                    cx, cy = (a[0] + b[0] + c[0]) / 3.0, (a[1] + b[1] + c[1]) / 3.0
                    if nx * cx + ny * cy > 0.0:
                        plane_r = abs(nx * a[0] + ny * a[1])
                        if plane_r > 15.0:
                            outer_barrel_flat_rs.append(plane_r)

    plug_hits = cast_axial_bore_rays(rays, plug_cand_tris, z_bore_lo, z_bore_hi) if plug_cand_tris else []
    plug_hit_z_levels = sorted({round(h["hit_z"], 2) for h in plug_hits})
    measured_outer_liner_flat_r = round(max(outer_barrel_flat_rs), 4) if outer_barrel_flat_rs else None

    shuttle_clr_exact = (min_face_r - swept_env["swept_max_r_inside_bay_m"]) if min_face_r is not None else None
    rear_bulkhead_nose_clearance_m = round(swept_env["swept_deepest_nose_z_m"] - 115.0, 4)

    failures: List[str] = []
    if len(plug_hits) > 0:
        failures.append(
            f"BORE_PLUGGED: {len(plug_hits)} axial bore ray hits in z=[{z_bore_lo:.1f}, {z_bore_hi:.1f}] m "
            f"at z={plug_hit_z_levels} (H1 z=124.5+/-1.2m solid rib cap bug)"
        )
    if min_face_r is None or min_face_r < nominal_bore_r:
        failures.append(
            f"BORE_UNDERSIZED: exact face-to-axis {min_face_r if min_face_r is not None else -1.0:.4f} m "
            f"< nominal bore {nominal_bore_r:.2f} m in z=[{z_bore_lo:.1f}, {z_bore_hi:.1f}] m"
        )
    if fore_min_face_r is not None and fore_min_face_r < nominal_bore_r:
        failures.append(
            f"FORE_BORE_PROTRUSION: z=[126.0, 158.0] m exact face-to-axis {fore_min_face_r:.4f} m "
            f"< nominal bore {nominal_bore_r:.2f} m (guide lamp/rail protrusion)"
        )
    if shuttle_clr_exact is None or shuttle_clr_exact < 3.5:
        failures.append(
            f"SHUTTLE_BORE_CLEARANCE_FAIL: exact PCHIP clearance "
            f"{shuttle_clr_exact if shuttle_clr_exact is not None else -999.0:.4f} m < 3.50 m"
        )
    if is_formal_h2a_hub and parsed["pbr_channels"]["pillow_corrupt_images"] > 0:
        failures.append(f"CORRUPT_EMBEDDED_IMAGES: {parsed['pbr_channels']['pillow_corrupt_images']}")

    passed = len(failures) == 0
    return {
        "label": label,
        "file": parsed["file_path"],
        "file_bytes": parsed["file_bytes"],
        "file_sha256": parsed["file_sha256"],
        "triangles": ntris,
        "vertices": len(pos),
        "bbox_station_m": {
            "min": [round(v, 4) for v in bbox_min],
            "max": [round(v, 4) for v in bbox_max],
        },
        "bore_audit_z_range_m": [z_bore_lo, z_bore_hi],
        "bore_band_tri_count": band_tris,
        "bore_min_vertex_radius_m": round(min_vert_r, 4) if min_vert_r is not None else None,
        "bore_exact_min_face_to_axis_m": round(min_face_r, 4) if min_face_r is not None else None,
        "bore_min_face_tri_idx": min_face_tri,
        "fore_z126_158_exact_min_face_r_m": round(fore_min_face_r, 4) if fore_min_face_r is not None else None,
        "axial_bore_ray_count": len(rays),
        "axial_bore_plug_hits_count": len(plug_hits),
        "axial_bore_plug_hit_z_levels_m": plug_hit_z_levels,
        "axial_bore_plug_hits_sample": plug_hits[:8],
        "shuttle_clearance_exact_pchip_m": round(shuttle_clr_exact, 4) if shuttle_clr_exact is not None else None,
        "rear_bulkhead_z115_tris": bulkhead_tris_z115,
        "rear_bulkhead_nose_clearance_m": rear_bulkhead_nose_clearance_m,
        "outer_structural_liner_barrel": {
            "measured_flat_inradius_m": measured_outer_liner_flat_r,
            "measured_corner_circumradius_m": round(outer_barrel_max_vert_r, 4) if outer_barrel_max_vert_r > 0 else None,
            "fore_end_z_m": round(bbox_max[2], 4),
        },
        "bearing_stator_max_r_m": round(bearing_stator_max_r, 4),
        "radiator_wings_max_z_m": round(radiator_max_z, 4) if radiator_max_z is not None else None,
        "pbr_channels": parsed["pbr_channels"],
        "geometry_hashes": parsed["geometry_hashes"],
        "pass": passed,
        "status": "PASS" if passed else "FAIL",
        "failures": failures,
    }


def audit_generic_station_mesh(label: str, parsed: Dict[str, Any]) -> Dict[str, Any]:
    pos = parsed["positions"]
    indices = parsed["indices"]
    ntris = len(indices) // 3
    xs = [p[0] for p in pos]
    ys = [p[1] for p in pos]
    zs = [p[2] for p in pos]
    bbox_min = [min(xs), min(ys), min(zs)]
    bbox_max = [max(xs), max(ys), max(zs)]
    rs = [math.hypot(x, y) for (x, y, _z) in pos]
    return {
        "label": label,
        "file": parsed["file_path"],
        "file_bytes": parsed["file_bytes"],
        "file_sha256": parsed["file_sha256"],
        "triangles": ntris,
        "vertices": len(pos),
        "primitives": parsed["primitive_count"],
        "bbox_station_m": {
            "min": [round(v, 4) for v in bbox_min],
            "max": [round(v, 4) for v in bbox_max],
        },
        "min_vertex_r_xy_m": round(min(rs), 4),
        "max_vertex_r_xy_m": round(max(rs), 4),
        "pbr_channels": parsed["pbr_channels"],
        "attributes": parsed["attributes"],
        "integrity": parsed["integrity"],
        "geometry_hashes": parsed["geometry_hashes"],
    }


# ---------------------------------------------------------------------------
# Freeze Manifest Verification
# ---------------------------------------------------------------------------
def verify_freeze_manifest_full(freeze_path: Path, expected_sha: str) -> Dict[str, Any]:
    actual_sha = sha256_file(freeze_path)
    freeze_ok = actual_sha == expected_sha
    data = json.loads(freeze_path.read_text(encoding="utf-8"))
    base = freeze_path.parent
    files = data.get("files", [])
    checked = len(files)
    passed = 0
    mismatches: List[Dict[str, Any]] = []
    for item in files:
        fp = base / item["path"]
        if not fp.is_file():
            mismatches.append({"path": item["path"], "error": "MISSING"})
            continue
        sha = sha256_file(fp)
        sz = fp.stat().st_size
        if sha != item["sha256"] or (item.get("bytes") is not None and sz != item["bytes"]):
            mismatches.append({
                "path": item["path"],
                "expected_sha256": item["sha256"],
                "actual_sha256": sha,
                "expected_bytes": item.get("bytes"),
                "actual_bytes": sz,
            })
        else:
            passed += 1
    return {
        "path": str(freeze_path),
        "expected_sha256": expected_sha,
        "actual_sha256": actual_sha,
        "freeze_sha256_match": freeze_ok,
        "manifest_files_checked": checked,
        "manifest_files_passed": passed,
        "manifest_mismatches": mismatches,
        "passed": freeze_ok and (passed == checked),
    }


# ---------------------------------------------------------------------------
# Main CLI Entry Point
# ---------------------------------------------------------------------------
def main() -> int:
    t0 = time.perf_counter()
    compare_root = discover_compare_root()
    repo_root = discover_repo_root(compare_root)

    default_h1 = default_input_dir(compare_root, repo_root, "STARFIRE_H1_DIR", "exp_orbit_station_h1")
    default_h2a = default_input_dir(compare_root, repo_root, "STARFIRE_H2A_DIR", "exp_orbit_h2a")
    default_h2b = default_input_dir(compare_root, repo_root, "STARFIRE_H2B_DIR", "exp_orbit_h2b")
    default_out = Path(
        os.environ.get(
            "STARFIRE_AUDIT_OUT_JSON",
            str(compare_root / "deliverables" / "mounted_geometry_audit.json"),
        )
    ).expanduser()

    parser = argparse.ArgumentParser(
        description=(
            "Independent pure-Python 3.12 (stdlib + Pillow) mounted station & cowl geometry "
            "auditor for Starfire-I Experiment 06 (H2 Compare)."
        )
    )
    parser.add_argument("--h1-dir", type=Path, default=default_h1, help="Path to exp_orbit_station_h1 (env: STARFIRE_H1_DIR)")
    parser.add_argument("--h2a-dir", type=Path, default=default_h2a, help="Path to exp_orbit_h2a (env: STARFIRE_H2A_DIR)")
    parser.add_argument("--h2b-dir", type=Path, default=default_h2b, help="Path to exp_orbit_h2b (env: STARFIRE_H2B_DIR)")
    parser.add_argument(
        "--out-json",
        type=Path,
        default=default_out,
        help="Output path for structured audit JSON (default: exp_orbit_h2_compare/deliverables/mounted_geometry_audit.json)",
    )
    args = parser.parse_args()

    h1_dir = args.h1_dir.expanduser().resolve()
    h2a_dir = args.h2a_dir.expanduser().resolve()
    h2b_dir = args.h2b_dir.expanduser().resolve()
    out_json = args.out_json.expanduser().resolve()

    cowl_v1_dir = h2a_dir / "exchange" / "cowl_v1"
    station_v1_dir = h2a_dir / "exchange" / "station_v1"
    station_meshes_dir = station_v1_dir / "assets" / "meshes"
    candidates_dir = h2b_dir / "exchange" / "candidates_v1"

    # 1. Verify ALL pinned upstream freeze manifests & file SHA-256 digests
    pinned_paths: Dict[str, Tuple[Path, str]] = {
        "h1/station_spec.json": (h1_dir / "station_spec.json", PINNED_SHA256["station_spec.json"]),
        "station_v1/station_spec.json": (station_v1_dir / "station_spec.json", PINNED_SHA256["station_spec.json"]),
        "station_v1/freeze.json": (station_v1_dir / "freeze.json", PINNED_SHA256["station_v1/freeze.json"]),
        "cowl_v1/freeze.json": (cowl_v1_dir / "freeze.json", PINNED_SHA256["cowl_v1/freeze.json"]),
        "candidates_v1/freeze.json": (candidates_dir / "freeze.json", PINNED_SHA256["candidates_v1/freeze.json"]),
        "cowl_v1/fit.json": (cowl_v1_dir / "fit.json", PINNED_SHA256["cowl_v1/fit.json"]),
        "candidates_v1/fit_ref.json": (candidates_dir / "fit_ref.json", PINNED_SHA256["cowl_v1/fit.json"]),
        "station_v1/cowl_v1_fit_ref.json": (station_v1_dir / "cowl_v1_fit_ref.json", PINNED_SHA256["cowl_v1/fit.json"]),
        "cowl_v1/cowl.glb": (cowl_v1_dir / "cowl.glb", PINNED_SHA256["cowl_v1/cowl.glb"]),
        "station_v1/assets/meshes/cowl_replaceable_v1.glb": (
            station_meshes_dir / "cowl_replaceable_v1.glb",
            PINNED_SHA256["cowl_v1/cowl.glb"],
        ),
        "candidates_v1/P_cowl_v1.glb": (candidates_dir / "P_cowl_v1.glb", PINNED_SHA256["candidates_v1/P_cowl_v1.glb"]),
        "candidates_v1/R_manual.glb": (candidates_dir / "R_manual.glb", PINNED_SHA256["candidates_v1/R_manual.glb"]),
        "candidates_v1/R_transfer.glb": (candidates_dir / "R_transfer.glb", PINNED_SHA256["candidates_v1/R_transfer.glb"]),
        "candidates_v1/G_cleaned.glb": (candidates_dir / "G_cleaned.glb", PINNED_SHA256["candidates_v1/G_cleaned.glb"]),
        "candidates_v1/counterexamples/err_encroach_liner_15_8m.glb": (
            candidates_dir / "counterexamples" / "err_encroach_liner_15_8m.glb",
            PINNED_SHA256["candidates_v1/counterexamples/err_encroach_liner_15_8m.glb"],
        ),
        "station_v1/assets/meshes/hub_fixed_body_formal.glb": (
            station_meshes_dir / "hub_fixed_body_formal.glb",
            PINNED_SHA256["station_v1/assets/meshes/hub_fixed_body_formal.glb"],
        ),
        "station_v1/assets/meshes/cargo_shuttle_formal.glb": (
            station_meshes_dir / "cargo_shuttle_formal.glb",
            PINNED_SHA256["station_v1/assets/meshes/cargo_shuttle_formal.glb"],
        ),
        "cowl_v1/shuttle_collision_ref.glb": (
            cowl_v1_dir / "shuttle_collision_ref.glb",
            PINNED_SHA256["station_v1/assets/meshes/cargo_shuttle_formal.glb"],
        ),
        "station_v1/assets/meshes/cargo_pod_formal.glb": (
            station_meshes_dir / "cargo_pod_formal.glb",
            PINNED_SHA256["station_v1/assets/meshes/cargo_pod_formal.glb"],
        ),
        "station_v1/assets/meshes/habitat_ring_formal.glb": (
            station_meshes_dir / "habitat_ring_formal.glb",
            PINNED_SHA256["station_v1/assets/meshes/habitat_ring_formal.glb"],
        ),
        "station_v1/assets/meshes/habitat_ring_lod1.glb": (
            station_meshes_dir / "habitat_ring_lod1.glb",
            PINNED_SHA256["station_v1/assets/meshes/habitat_ring_lod1.glb"],
        ),
        "h1/assets/meshes/fixed_occluder_proxy.glb": (
            h1_dir / "assets" / "meshes" / "fixed_occluder_proxy.glb",
            PINNED_SHA256["h1/assets/meshes/fixed_occluder_proxy.glb"],
        ),
    }

    sha_checks: Dict[str, Any] = {}
    for key, (fpath, exp_sha) in pinned_paths.items():
        if not fpath.is_file():
            sha_checks[key] = {
                "path": str(fpath),
                "exists": False,
                "expected_sha256": exp_sha,
                "actual_sha256": None,
                "bytes": None,
                "passed": False,
            }
        else:
            act_sha = sha256_file(fpath)
            sha_checks[key] = {
                "path": str(fpath),
                "exists": True,
                "expected_sha256": exp_sha,
                "actual_sha256": act_sha,
                "bytes": fpath.stat().st_size,
                "passed": act_sha == exp_sha,
            }

    freeze_manifests = {
        "cowl_v1": verify_freeze_manifest_full(cowl_v1_dir / "freeze.json", PINNED_SHA256["cowl_v1/freeze.json"]),
        "station_v1": verify_freeze_manifest_full(station_v1_dir / "freeze.json", PINNED_SHA256["station_v1/freeze.json"]),
        "candidates_v1": verify_freeze_manifest_full(candidates_dir / "freeze.json", PINNED_SHA256["candidates_v1/freeze.json"]),
    }

    all_sha_ok = all(v["passed"] for v in sha_checks.values()) and all(v["passed"] for v in freeze_manifests.values())

    # 2. Load authoritative JSON contracts & verify single-application mount matrix T(0,0,+126.0)
    station_spec = json.loads((h1_dir / "station_spec.json").read_text(encoding="utf-8"))
    fit_spec = json.loads((cowl_v1_dir / "fit.json").read_text(encoding="utf-8"))
    local_to_station_h2b = json.loads((candidates_dir / "local_to_station_matrix.json").read_text(encoding="utf-8"))
    swap_iface = json.loads((station_v1_dir / "cowl_swap_interface.json").read_text(encoding="utf-8"))

    mat_fit_once = mat4_from_list(fit_spec["transform"]["local_to_station_row_major"])
    mat_h2b_once = mat4_from_list(local_to_station_h2b["local_to_station_row_major"])
    mat_swap_once = mat4_from_col_major(swap_iface["local_to_station_mat4_col_major"])
    mount_matrix_consistent = (
        mat_fit_once == mat_h2b_once == mat_swap_once
        and mat_fit_once[0][3] == 0.0
        and mat_fit_once[1][3] == 0.0
        and mat_fit_once[2][3] == 126.0
    )
    mat_double_translation = mat4_mul(mat_fit_once, mat_fit_once)  # T(0, 0, +252.0)

    # 3. Independently parse ALL target binary GLBs in pure Python
    parsed_p_03 = parse_glb_pure_python(cowl_v1_dir / "cowl.glb")
    parsed_p_cand = parse_glb_pure_python(candidates_dir / "P_cowl_v1.glb")
    parsed_r_manual = parse_glb_pure_python(candidates_dir / "R_manual.glb")
    parsed_r_transfer = parse_glb_pure_python(candidates_dir / "R_transfer.glb")
    parsed_g_cleaned = parse_glb_pure_python(candidates_dir / "G_cleaned.glb")

    parsed_hub = parse_glb_pure_python(station_meshes_dir / "hub_fixed_body_formal.glb")
    parsed_shuttle = parse_glb_pure_python(station_meshes_dir / "cargo_shuttle_formal.glb")
    parsed_pod = parse_glb_pure_python(station_meshes_dir / "cargo_pod_formal.glb")
    parsed_ring_lod0 = parse_glb_pure_python(station_meshes_dir / "habitat_ring_formal.glb")
    parsed_ring_lod1 = parse_glb_pure_python(station_meshes_dir / "habitat_ring_lod1.glb")

    parsed_ce_15_8 = parse_glb_pure_python(candidates_dir / "counterexamples" / "err_encroach_liner_15_8m.glb")
    parsed_h1_proxy = parse_glb_pure_python(h1_dir / "assets" / "meshes" / "fixed_occluder_proxy.glb")

    # 4. Exact Raw POSITION / INDEX / TEXCOORD_0 / node_matrix Parity Proof
    gh_p03 = parsed_p_03["geometry_hashes"]
    gh_pcand = parsed_p_cand["geometry_hashes"]
    gh_rm = parsed_r_manual["geometry_hashes"]
    gh_rt = parsed_r_transfer["geometry_hashes"]
    gh_gc = parsed_g_cleaned["geometry_hashes"]

    parity_proof = {
        "hashes_by_candidate": {
            "P_cowl_v1_03": {"file_sha256": parsed_p_03["file_sha256"], **gh_p03},
            "P_cowl_v1_candidates": {"file_sha256": parsed_p_cand["file_sha256"], **gh_pcand},
            "R_manual": {"file_sha256": parsed_r_manual["file_sha256"], **gh_rm},
            "R_transfer": {"file_sha256": parsed_r_transfer["file_sha256"], **gh_rt},
            "G_cleaned": {"file_sha256": parsed_g_cleaned["file_sha256"], **gh_gc},
        },
        "assertions": {
            "P_03_byte_equals_P_candidates": parsed_p_03["file_sha256"] == parsed_p_cand["file_sha256"],
            "P_equals_R_manual_position": gh_p03["position_sha256"] == gh_rm["position_sha256"],
            "P_equals_R_manual_index": gh_p03["index_sha256"] == gh_rm["index_sha256"],
            "P_equals_R_manual_uv0": gh_p03["uv0_sha256"] == gh_rm["uv0_sha256"],
            "P_equals_R_manual_node_matrices": gh_p03["node_matrices_sha256"] == gh_rm["node_matrices_sha256"],
            "P_equals_R_transfer_position": gh_p03["position_sha256"] == gh_rt["position_sha256"],
            "P_equals_R_transfer_index": gh_p03["index_sha256"] == gh_rt["index_sha256"],
            "P_equals_R_transfer_uv0": gh_p03["uv0_sha256"] == gh_rt["uv0_sha256"],
            "P_equals_R_transfer_node_matrices": gh_p03["node_matrices_sha256"] == gh_rt["node_matrices_sha256"],
            "P_equals_R_manual_equals_R_transfer_all_geometry_uv_transforms": (
                gh_p03 == gh_pcand == gh_rm == gh_rt
            ),
            "G_cleaned_differs_from_P_position": gh_gc["position_sha256"] != gh_p03["position_sha256"],
            "G_cleaned_differs_from_P_index": gh_gc["index_sha256"] != gh_p03["index_sha256"],
            "G_cleaned_differs_from_P_uv0": gh_gc["uv0_sha256"] != gh_p03["uv0_sha256"],
            "G_cleaned_differs_from_P": (
                gh_gc["position_sha256"] != gh_p03["position_sha256"]
                and gh_gc["index_sha256"] != gh_p03["index_sha256"]
                and gh_gc["uv0_sha256"] != gh_p03["uv0_sha256"]
            ),
        },
    }
    parity_proof["passed"] = all(parity_proof["assertions"].values())

    # 5. Shuttle PCHIP Swept Envelope
    swept_env = compute_shuttle_swept_envelope(parsed_shuttle, station_spec)

    # 6. Station Meshes Audit (hub, shuttle, cargo pod, habitat ring LOD0 & LOD1)
    rays = build_axial_bore_rays()
    hub_audit = audit_hub_or_h1_bore(
        label="hub_fixed_body_formal",
        parsed=parsed_hub,
        swept_env=swept_env,
        rays=rays,
        z_bore_lo=115.5,
        z_bore_hi=158.0,
        nominal_bore_r=float(fit_spec["keepout"]["nominal_bore_radius_m"]),
        is_formal_h2a_hub=True,
    )
    hub_outer_liner_r = (
        hub_audit["outer_structural_liner_barrel"]["measured_flat_inradius_m"]
        or float(fit_spec["keepout"]["fixed_core_barrel_outer_flat_radius_m"])
    )

    pod_audit = audit_generic_station_mesh("cargo_pod_formal", parsed_pod)
    shuttle_audit = audit_generic_station_mesh("cargo_shuttle_formal", parsed_shuttle)
    ring_lod0_audit = audit_generic_station_mesh("habitat_ring_formal", parsed_ring_lod0)
    ring_lod1_audit = audit_generic_station_mesh("habitat_ring_lod1", parsed_ring_lod1)

    # Cross-component station assembly clearances
    ring_lod0_max_z = ring_lod0_audit["bbox_station_m"]["max"][2]
    ring_lod0_min_z = ring_lod0_audit["bbox_station_m"]["min"][2]
    ring_lod1_max_z = ring_lod1_audit["bbox_station_m"]["max"][2]
    ring_lod1_min_z = ring_lod1_audit["bbox_station_m"]["min"][2]
    pod_min_z = pod_audit["bbox_station_m"]["min"][2]
    pod_max_z = pod_audit["bbox_station_m"]["max"][2]
    rad_max_z = hub_audit["radiator_wings_max_z_m"]

    bearing_stator_max_r = hub_audit["bearing_stator_max_r_m"]
    ring_lod0_min_r = ring_lod0_audit["min_vertex_r_xy_m"]
    ring_lod1_min_r = ring_lod1_audit["min_vertex_r_xy_m"]
    bearing_clr_lod0 = round(ring_lod0_min_r - bearing_stator_max_r, 4)
    bearing_clr_lod1 = round(ring_lod1_min_r - bearing_stator_max_r, 4)
    pod_to_ring_axial_clr = round(pod_min_z - ring_lod0_max_z, 4)
    rad_to_ring_axial_clr = round(ring_lod0_min_z - rad_max_z, 4) if rad_max_z is not None else None
    lod_reduction_pct = round(
        100.0 * (1.0 - ring_lod1_audit["triangles"] / max(1, ring_lod0_audit["triangles"])), 2
    )

    station_assembly_checks = {
        "hub_bore_z115_5_to_158_zero_plug_hits": hub_audit["axial_bore_plug_hits_count"] == 0,
        "hub_bore_min_face_r_ge_14_50m": (
            hub_audit["bore_exact_min_face_to_axis_m"] is not None
            and hub_audit["bore_exact_min_face_to_axis_m"] >= 14.50
        ),
        "hub_outer_liner_measured_15_95m": abs(hub_outer_liner_r - 15.95) < 1e-3,
        "hub_rear_bulkhead_nose_clearance_ge_3m": hub_audit["rear_bulkhead_nose_clearance_m"] >= 3.0 - 1e-4,
        "bearing_radial_clearance_lod0_ge_3_5m": bearing_clr_lod0 >= 3.5 - 1e-3,
        "bearing_radial_clearance_lod1_ge_3_5m": bearing_clr_lod1 >= 3.5 - 1e-3,
        "cargo_pod_to_ring_axial_clearance_ge_50m": pod_to_ring_axial_clr >= 50.0,
        "radiator_to_ring_axial_clearance_ge_100m": rad_to_ring_axial_clr is not None and rad_to_ring_axial_clr >= 100.0,
        "habitat_ring_lod0_outer_r_le_148m": ring_lod0_audit["max_vertex_r_xy_m"] <= 148.0 + 1e-3,
        "habitat_ring_lod1_outer_r_le_148m": ring_lod1_audit["max_vertex_r_xy_m"] <= 148.0 + 1e-3,
        "habitat_ring_lod_z_spans_match": (
            abs(ring_lod0_min_z - ring_lod1_min_z) < 1e-3 and abs(ring_lod0_max_z - ring_lod1_max_z) < 1e-3
        ),
        "all_station_embedded_textures_valid_pillow": all(
            m["pbr_channels"]["pillow_corrupt_images"] == 0
            for m in (hub_audit, pod_audit, shuttle_audit, ring_lod0_audit, ring_lod1_audit)
        ),
    }
    station_assembly_summary = {
        "bearing_stator_max_r_m": bearing_stator_max_r,
        "habitat_ring_lod0_min_r_m": ring_lod0_min_r,
        "habitat_ring_lod1_min_r_m": ring_lod1_min_r,
        "bearing_radial_clearance_lod0_m": bearing_clr_lod0,
        "bearing_radial_clearance_lod1_m": bearing_clr_lod1,
        "cargo_pod_z_span_m": [pod_min_z, pod_max_z],
        "cargo_pod_to_ring_axial_clearance_m": pod_to_ring_axial_clr,
        "radiator_to_ring_axial_clearance_m": rad_to_ring_axial_clr,
        "habitat_ring_lod0_triangles": ring_lod0_audit["triangles"],
        "habitat_ring_lod1_triangles": ring_lod1_audit["triangles"],
        "habitat_ring_lod1_reduction_pct": lod_reduction_pct,
        "checks": station_assembly_checks,
        "passed": hub_audit["pass"] and all(station_assembly_checks.values()),
    }

    # 7. Mounted Cowl Candidates Audit (fit.json T(0,0,+126.0) applied ONCE!)
    pod_bbox = (pod_audit["bbox_station_m"]["min"], pod_audit["bbox_station_m"]["max"])
    mounted_cowls: Dict[str, Any] = {
        "P": audit_mounted_cowl(
            label="P (cowl_v1/cowl.glb == P_cowl_v1.glb)",
            parsed=parsed_p_cand,
            ext_mat4=mat_fit_once,
            transform_source="fit.json:transform.local_to_station_row_major (applied ONCE)",
            fit_spec=fit_spec,
            swept_env=swept_env,
            hub_outer_liner_r_m=hub_outer_liner_r,
            cargo_pod_bbox=pod_bbox,
            rays=rays,
        ),
        "R_manual": audit_mounted_cowl(
            label="R_manual",
            parsed=parsed_r_manual,
            ext_mat4=mat_fit_once,
            transform_source="fit.json:transform.local_to_station_row_major (applied ONCE)",
            fit_spec=fit_spec,
            swept_env=swept_env,
            hub_outer_liner_r_m=hub_outer_liner_r,
            cargo_pod_bbox=pod_bbox,
            rays=rays,
        ),
        "R_transfer": audit_mounted_cowl(
            label="R_transfer",
            parsed=parsed_r_transfer,
            ext_mat4=mat_fit_once,
            transform_source="fit.json:transform.local_to_station_row_major (applied ONCE)",
            fit_spec=fit_spec,
            swept_env=swept_env,
            hub_outer_liner_r_m=hub_outer_liner_r,
            cargo_pod_bbox=pod_bbox,
            rays=rays,
        ),
        "G_cleaned": audit_mounted_cowl(
            label="G_cleaned",
            parsed=parsed_g_cleaned,
            ext_mat4=mat_fit_once,
            transform_source="fit.json:transform.local_to_station_row_major (applied ONCE)",
            fit_spec=fit_spec,
            swept_env=swept_env,
            hub_outer_liner_r_m=hub_outer_liner_r,
            cargo_pod_bbox=pod_bbox,
            rays=rays,
        ),
    }
    all_cowls_passed = all(c["pass"] for c in mounted_cowls.values())

    # 8. Counterexamples (MUST ALL BE CAUGHT WITH EXPLICIT FAIL DIAGNOSTICS)
    ce_encroach = audit_mounted_cowl(
        label="CE_a_err_encroach_liner_15_8m",
        parsed=parsed_ce_15_8,
        ext_mat4=mat_fit_once,
        transform_source="fit.json:transform.local_to_station_row_major (applied ONCE)",
        fit_spec=fit_spec,
        swept_env=swept_env,
        hub_outer_liner_r_m=hub_outer_liner_r,
        cargo_pod_bbox=pod_bbox,
        rays=rays,
    )
    ce_encroach_caught = (
        (not ce_encroach["pass"])
        and ce_encroach["clearance_m"]["min_vertex_radius_m"] is not None
        and ce_encroach["clearance_m"]["min_vertex_radius_m"] > 16.0
        and ce_encroach["clearance_m"]["exact_min_face_to_axis_m"] is not None
        and ce_encroach["clearance_m"]["exact_min_face_to_axis_m"] < 16.0
        and any("LINER_KEEPOUT_ENCROACHMENT" in f for f in ce_encroach["failures"])
    )

    ce_double_trans = audit_mounted_cowl(
        label="CE_b_synthetic_double_translation_P_T0_0_252",
        parsed=parsed_p_cand,
        ext_mat4=mat_double_translation,
        transform_source="SYNTHETIC_IN_MEMORY_DOUBLE_TRANSLATION: M_fit @ M_fit = T(0, 0, +252.0)",
        fit_spec=fit_spec,
        swept_env=swept_env,
        hub_outer_liner_r_m=hub_outer_liner_r,
        cargo_pod_bbox=pod_bbox,
        rays=rays,
        is_synthetic_double_translation=True,
    )
    ce_double_trans_caught = (
        (not ce_double_trans["pass"])
        and ce_double_trans["band_tri_count"] == 0
        and ce_double_trans["clearance_m"]["exact_min_face_to_axis_m"] is None
        and abs(ce_double_trans["bbox_station_m"]["min"][2] - 252.0) < 1e-3
        and abs(ce_double_trans["bbox_station_m"]["max"][2] - 284.0) < 1e-3
        and any("DOUBLE_TRANSLATION_DETECTED" in f for f in ce_double_trans["failures"])
        and any("NO_TRIANGLES_IN_AXIAL_BAND" in f for f in ce_double_trans["failures"])
    )

    ce_h1_proxy = audit_hub_or_h1_bore(
        label="CE_c_h1_fixed_occluder_proxy_z115_158_bore_plug",
        parsed=parsed_h1_proxy,
        swept_env=swept_env,
        rays=rays,
        z_bore_lo=115.5,
        z_bore_hi=158.0,
        nominal_bore_r=float(fit_spec["keepout"]["nominal_bore_radius_m"]),
        is_formal_h2a_hub=False,
    )
    ce_h1_proxy_caught = (
        (not ce_h1_proxy["pass"])
        and ce_h1_proxy["axial_bore_plug_hits_count"] > 0
        and ce_h1_proxy["bore_exact_min_face_to_axis_m"] == 0.0
        and any("BORE_PLUGGED" in f for f in ce_h1_proxy["failures"])
    )

    counterexamples = {
        "err_encroach_liner_15_8m": {
            "expected_pass": False,
            "caught": ce_encroach_caught,
            "audit": ce_encroach,
        },
        "synthetic_double_translation_P_z252_284": {
            "expected_pass": False,
            "caught": ce_double_trans_caught,
            "audit": ce_double_trans,
        },
        "h1_fixed_occluder_proxy_bore_plug": {
            "expected_pass": False,
            "caught": ce_h1_proxy_caught,
            "audit": ce_h1_proxy,
        },
    }
    all_counterexamples_caught = ce_encroach_caught and ce_double_trans_caught and ce_h1_proxy_caught

    overall_passed = (
        all_sha_ok
        and mount_matrix_consistent
        and parity_proof["passed"]
        and all_cowls_passed
        and station_assembly_summary["passed"]
        and all_counterexamples_caught
    )

    elapsed_s = round(time.perf_counter() - t0, 3)

    report: Dict[str, Any] = {
        "schema_version": "1.0.0",
        "tool": "verify_mounted_station.py",
        "implementation": "Pure Python 3.12 (stdlib + Pillow only; zero NumPy, zero OpenCV)",
        "elapsed_s": elapsed_s,
        "inputs_resolved": {
            "h1_dir": str(h1_dir),
            "h2a_dir": str(h2a_dir),
            "h2b_dir": str(h2b_dir),
        },
        "mount_transform_contract": {
            "fit_json_local_to_station_row_major": mat4_to_json_rows(mat_fit_once),
            "matches_h2b_local_to_station_matrix_json": mat_fit_once == mat_h2b_once,
            "matches_h2a_cowl_swap_interface_json": mat_fit_once == mat_swap_once,
            "single_application_translation_m": [0.0, 0.0, 126.0],
            "passed": mount_matrix_consistent,
        },
        "upstream_sha256_verification": {
            "all_passed": all_sha_ok,
            "files": sha_checks,
            "freeze_manifests": freeze_manifests,
        },
        "geometry_parity_proof": parity_proof,
        "shuttle_swept_envelope": swept_env,
        "mounted_cowls": mounted_cowls,
        "station_meshes": {
            "hub_fixed_body_formal": hub_audit,
            "cargo_shuttle_formal": shuttle_audit,
            "cargo_pod_formal": pod_audit,
            "habitat_ring_formal": ring_lod0_audit,
            "habitat_ring_lod1": ring_lod1_audit,
            "assembly_summary": station_assembly_summary,
        },
        "h2a_vs_h1_bore_fix_comparison": {
            "h2a_hub_fixed_body_formal_z115_5_to_158": {
                "axial_bore_plug_hits_count": hub_audit["axial_bore_plug_hits_count"],
                "exact_min_face_to_axis_m": hub_audit["bore_exact_min_face_to_axis_m"],
                "fore_z126_158_exact_min_face_r_m": hub_audit["fore_z126_158_exact_min_face_r_m"],
                "pass": hub_audit["pass"],
            },
            "h1_fixed_occluder_proxy_z115_5_to_158": {
                "axial_bore_plug_hits_count": ce_h1_proxy["axial_bore_plug_hits_count"],
                "plug_hit_z_levels_m": ce_h1_proxy["axial_bore_plug_hit_z_levels_m"],
                "exact_min_face_to_axis_m": ce_h1_proxy["bore_exact_min_face_to_axis_m"],
                "fore_z126_158_exact_min_face_r_m": ce_h1_proxy["fore_z126_158_exact_min_face_r_m"],
                "pass": ce_h1_proxy["pass"],
            },
            "h1_solid_rib_cap_bug_proven_fixed_in_h2a": hub_audit["pass"] and ce_h1_proxy_caught,
        },
        "counterexamples": counterexamples,
        "summary_gates": {
            "upstream_sha256_all_verified": all_sha_ok,
            "mount_transform_single_application_consistent": mount_matrix_consistent,
            "geometry_parity_P_eq_R_manual_eq_R_transfer_and_G_differs": parity_proof["passed"],
            "all_4_mounted_cowls_passed": all_cowls_passed,
            "station_assembly_and_hub_bore_passed": station_assembly_summary["passed"],
            "all_3_counterexamples_caught": all_counterexamples_caught,
            "overall_audit_passed": overall_passed,
        },
    }

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Print clean structured summary
    print("=" * 84)
    print("Starfire-I Experiment 06 (H2 Compare) — Mounted Station Geometry Audit Summary")
    print("=" * 84)
    print(f"  Runtime (Pure Python 3.12 + Pillow) : {elapsed_s:.3f} s")
    print(f"  Upstream SHA-256 & 3 Freeze Manifests: {'PASS' if all_sha_ok else 'FAIL'}")
    print(
        f"  Raw Geometry/UV/Matrix Parity       : {'PASS' if parity_proof['passed'] else 'FAIL'} "
        f"(P == R_manual == R_transfer, G_cleaned != P)"
    )
    print(
        f"  Shuttle PCHIP Swept Envelope        : max_r={swept_env['swept_max_r_inside_bay_m']:.4f} m "
        f"(prose 10.52 m, delta +{swept_env['prose_minus_measured_delta_m']:.4f} m), "
        f"deepest nose z={swept_env['swept_deepest_nose_z_m']:.2f} m"
    )
    print("-" * 84)
    print("  Mounted Cowl Candidates (fit.json T(0,0,+126.0 m) applied ONCE):")
    for cname, rep in mounted_cowls.items():
        cl = rep["clearance_m"]
        ic = rep["interface_and_collision"]
        print(
            f"    [{cname:10s}] tris={rep['topology']['triangles']:5d} | "
            f"z=[{rep['bbox_station_m']['min'][2]:6.2f},{rep['bbox_station_m']['max'][2]:6.2f}] | "
            f"face_r={cl['exact_min_face_to_axis_m']:.4f}m (vert={cl['min_vertex_radius_m']:.4f}m) | "
            f"liner+{cl['radial_clearance_over_hub_liner_m']:.4f}m | "
            f"shuttle+{cl['shuttle_clearance_exact_pchip_m']:.4f}m | "
            f"rays={cl['axial_bore_ray_hits_count']} | "
            f"pod_gap={ic['cargo_pod_axial_gap_m']:.2f}m | "
            f"{rep['status']}"
        )
    print("-" * 84)
    print("  Station Assembly & Hub Bore Fix Verification:")
    print(
        f"    [hub_formal] z=[115.5,158.0] plug_hits={hub_audit['axial_bore_plug_hits_count']} | "
        f"bore_face_r={hub_audit['bore_exact_min_face_to_axis_m']:.4f}m (>=14.50m) | "
        f"outer_liner={hub_outer_liner_r:.4f}m | nose_clr={hub_audit['rear_bulkhead_nose_clearance_m']:.2f}m | "
        f"{hub_audit['status']}"
    )
    print(
        f"    [ring LODs ] LOD0={ring_lod0_audit['triangles']} tris, LOD1={ring_lod1_audit['triangles']} tris "
        f"(-{lod_reduction_pct:.2f}%) | bearing_clr=+{bearing_clr_lod0:.2f}m | "
        f"pod_clr=+{pod_to_ring_axial_clr:.2f}m | rad_clr=+{rad_to_ring_axial_clr:.2f}m"
    )
    print("-" * 84)
    print("  Counterexample Catch Proofs (ALL MUST FAIL & BE CAUGHT):")
    for ce_key, ce_entry in counterexamples.items():
        au = ce_entry["audit"]
        tag = "CAUGHT (PASS)" if ce_entry["caught"] else "MISSED (FAIL)"
        first_fail = au["failures"][0] if au["failures"] else "NONE"
        print(f"    [{ce_key:40s}] {tag} -> {first_fail}")
    print("=" * 84)
    print(f"  OVERALL MOUNTED GEOMETRY AUDIT : {'PASS' if overall_passed else 'FAIL'}")
    print(f"  Output JSON written to         : {out_json}")
    print("=" * 84)

    return 0 if overall_passed else 1


if __name__ == "__main__":
    sys.exit(main())
