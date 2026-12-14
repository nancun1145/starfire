#!/usr/bin/env python3
"""
Starfire 04 H2B-MV — Single Bounded Light-Cleanup & Direct-QEM Decimation Test on B_multi.

Strict experimental rules (H2B-MV-Gemini.md):
  - ONLY ONE bounded light cleanup attempt (remove unreferenced verts + keep main component
    to drop the detached 6,977-vert bottom plate floater + direct manifold-preserving QEM
    decimation targeting 10,000 tris using existing exp_orbit_h2b/tools/qem_and_bake.cpp).
  - STRICTLY NO inner-wall replacement, NO P inner-sleeve reuse, NO shrinkwrap retopology,
    and NO non-uniform stretching of axial length or bore!
  - Output GLB stays strictly in gitignored `exp_orbit_h2b_mv/local_only/` (unknown license).
  - Audit separately from raw original using BOTH inspect_and_fit.py and 03 verify_cowl_fit.py.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Tuple

import numpy as np

MV_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = MV_ROOT.parent
H2B_ROOT = REPO_ROOT / "exp_orbit_h2b"

sys.path.insert(0, str(H2B_ROOT / "tools"))
sys.path.insert(0, str(MV_ROOT / "tools"))
import inspect_and_fit as iaf  # noqa: E402
import audit_b_multi as abm  # noqa: E402


def compile_qem_exe(work_dir: Path) -> Path:
    src = H2B_ROOT / "tools" / "qem_and_bake.cpp"
    exe = work_dir / "qem_and_bake"
    subprocess.run(["g++", "-O3", "-std=c++17", str(src), "-o", str(exe)], check=True)
    return exe


def write_simple_glb(
    pos: np.ndarray,
    nrm: np.ndarray,
    uv: np.ndarray,
    idx: np.ndarray,
    src_glb: Path,
    out_glb: Path,
) -> None:
    """Write decimated light-cleaned GLB preserving B_multi_raw's original embedded PBR images & material."""
    src_gltf, src_bin = abm.parse_glb_raw(src_glb)
    imgs_bytes = []
    imgs_mimes = []
    for im in src_gltf.get("images", []):
        bv = src_gltf["bufferViews"][im["bufferView"]]
        st = bv.get("byteOffset", 0)
        imgs_bytes.append(src_bin[st : st + bv["byteLength"]])
        imgs_mimes.append(im.get("mimeType", "image/jpeg"))

    pos_f = np.ascontiguousarray(pos, dtype=np.float32)
    nrm_f = np.ascontiguousarray(nrm, dtype=np.float32)
    uv_f = np.ascontiguousarray(uv, dtype=np.float32)
    idx_u = np.ascontiguousarray(idx.ravel(), dtype=np.uint32)

    buf = bytearray()
    bvs = []
    def add_bv(raw_b: bytes, target: int | None = None) -> int:
        while len(buf) % 4 != 0:
            buf.append(0)
        off = len(buf)
        buf.extend(raw_b)
        d = {"buffer": 0, "byteOffset": off, "byteLength": len(raw_b)}
        if target is not None:
            d["target"] = target
        bvs.append(d)
        return len(bvs) - 1

    bv_pos = add_bv(pos_f.tobytes(), 34962)
    bv_nrm = add_bv(nrm_f.tobytes(), 34962)
    bv_uv = add_bv(uv_f.tobytes(), 34962)
    bv_idx = add_bv(idx_u.tobytes(), 34963)
    img_bvs = [add_bv(ib) for ib in imgs_bytes]
    while len(buf) % 4 != 0:
        buf.append(0)

    gltf = {
        "asset": {
            "version": "2.0",
            "generator": "Starfire H2B-MV Light-Cleanup Test (floater strip + direct manifold QEM ONLY; NO inner-wall rebuild)",
        },
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"name": "B_multi_light_clean", "mesh": 0}],
        "meshes": [{
            "name": "B_multi_light_clean_mesh",
            "primitives": [{
                "attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2},
                "indices": 3,
                "material": 0,
            }],
        }],
        "accessors": [
            {
                "bufferView": bv_pos, "componentType": 5126, "count": len(pos_f), "type": "VEC3",
                "min": [float(x) for x in pos_f.min(axis=0)],
                "max": [float(x) for x in pos_f.max(axis=0)],
            },
            {"bufferView": bv_nrm, "componentType": 5126, "count": len(nrm_f), "type": "VEC3"},
            {"bufferView": bv_uv, "componentType": 5126, "count": len(uv_f), "type": "VEC2"},
            {"bufferView": bv_idx, "componentType": 5125, "count": len(idx_u), "type": "SCALAR"},
        ],
        "materials": src_gltf.get("materials", []),
        "textures": src_gltf.get("textures", []),
        "images": [{"bufferView": img_bvs[i], "mimeType": imgs_mimes[i]} for i in range(len(imgs_bytes))],
        "bufferViews": bvs,
        "buffers": [{"byteLength": len(buf)}],
    }

    json_b = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(json_b) % 4 != 0:
        json_b += b" "
    total_len = 12 + 8 + len(json_b) + 8 + len(buf)
    out_glb.parent.mkdir(parents=True, exist_ok=True)
    with out_glb.open("wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, total_len))
        f.write(struct.pack("<II", len(json_b), 0x4E4F534A))
        f.write(json_b)
        f.write(struct.pack("<II", len(buf), 0x004E4942))
        f.write(buf)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-audit", type=Path, default=MV_ROOT / "audit" / "b_multi_raw_audit.json")
    ap.add_argument("--b-raw", type=Path, default=MV_ROOT / "manual" / "return" / "B_multi_raw.glb")
    ap.add_argument("--h2a-cowl-dir", type=Path, default=Path("/home/antigravity/nancun1145/starfire/exp_orbit_h2a/exchange/cowl_v1"))
    ap.add_argument("--target-tris", type=int, default=10000)
    ap.add_argument("--max-qem-err", type=float, default=0.05)
    ap.add_argument("--out-json", type=Path, default=MV_ROOT / "audit" / "b_multi_light_clean_audit.json")
    ap.add_argument("--out-glb", type=Path, default=MV_ROOT / "local_only" / "B_multi_light_clean.glb")
    args = ap.parse_args()

    t0 = time.perf_counter()
    raw_rep = json.loads(args.raw_audit.read_text(encoding="utf-8"))
    M_loc = np.array(raw_rep["calibrations"]["primary_aft_ring_43_6072m_ring_anchor"]["local_row_major"], dtype=np.float64)
    fit_spec = json.loads((args.h2a_cowl_dir / "fit.json").read_text(encoding="utf-8"))
    swept_env = iaf.compute_shuttle_swept_envelope(
        args.h2a_cowl_dir / "shuttle_collision_ref.glb",
        REPO_ROOT / "exp_orbit_station_h1" / "station_spec.json",
    )

    print("[1/4] Applying primary uniform similarity transform (R=I, s=47.9543) & stripping unreferenced verts + detached floater...")
    parsed = iaf.parse_glb(args.b_raw)
    pos_raw = parsed["positions"].astype(np.float64)
    uv_raw = parsed["uvs"].astype(np.float64)
    idx_raw = parsed["indices"].reshape(-1, 3)

    # Transform to local meters [z~0..32.5m] via EXACT primary uniform similarity (NO non-uniform stretching!)
    pos_loc = (pos_raw @ M_loc[:3, :3].T) + M_loc[:3, 3]

    # Weld exact f32 to isolate largest connected component (drops detached 6,977-vert bottom plate & 103 unreferenced verts)
    vq = np.round(pos_loc * 1e4).astype(np.int64)  # 0.1 mm exact weld
    _, inv, counts = np.unique(vq, axis=0, return_inverse=True, return_counts=True)
    nV = len(counts)
    t_w = inv[idx_raw]
    valid_t = (t_w[:, 0] != t_w[:, 1]) & (t_w[:, 1] != t_w[:, 2]) & (t_w[:, 2] != t_w[:, 0])
    parent = np.arange(nV, dtype=np.int32)
    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for a, b, c in t_w[valid_t].tolist():
        ra, rb, rc = find(a), find(b), find(c)
        if ra != rb:
            parent[rb] = ra
        if ra != rc:
            parent[rc] = ra
    roots = np.array([find(i) for i in range(nV)], dtype=np.int32)
    tri_roots = roots[t_w[:, 0]]
    u_r, u_c = np.unique(tri_roots[valid_t], return_counts=True)
    main_root = u_r[int(np.argmax(u_c))]
    keep_tri = valid_t & (tri_roots == main_root)
    idx_main = idx_raw[keep_tri]

    # Compact to only vertices referenced by main component
    u_verts, new_idx_flat = np.unique(idx_main.ravel(), return_inverse=True)
    pos_main = pos_loc[u_verts].astype(np.float32)
    uv_main = uv_raw[u_verts].astype(np.float32)
    idx_main_c = new_idx_flat.reshape(-1, 3).astype(np.int32)
    # Build welded positions for QEM input (qem_and_bake decimate expects pos(f32) + idx(i32))
    # Note: decimate operates on welded positions; we keep UV via nearest-original-vert transfer after decimation
    vq_m = np.round(pos_main.astype(np.float64) * 1e4).astype(np.int64)
    _, inv_m, first_idx = np.unique(vq_m, axis=0, return_inverse=True, return_index=True)
    # Wait: return_index gives one original vertex per welded vertex
    _, first_idx, inv_m = np.unique(vq_m, axis=0, return_index=True, return_inverse=True)
    w_pos = pos_main[first_idx].astype(np.float32)
    w_uv = uv_main[first_idx].astype(np.float32)
    w_idx = inv_m[idx_main_c].astype(np.int32)
    w_valid = (w_idx[:, 0] != w_idx[:, 1]) & (w_idx[:, 1] != w_idx[:, 2]) & (w_idx[:, 2] != w_idx[:, 0])
    w_idx = w_idx[w_valid]
    print(f"  After floater strip: weldedV={len(w_pos):,}, tris={len(w_idx):,} (dropped {len(idx_raw)-len(w_idx):,} tris / floater & deg)")

    print(f"[2/4] Running direct manifold-preserving QEM decimation (target={args.target_tris:,} tris, max_err={args.max_qem_err})...")
    t_qem = time.perf_counter()
    with tempfile.TemporaryDirectory() as tmpd:
        tmp_p = Path(tmpd)
        exe = compile_qem_exe(tmp_p)
        in_bin = tmp_p / "b_main.bin"
        out_bin = tmp_p / "b_dec.bin"
        with in_bin.open("wb") as f:
            f.write(struct.pack("<ii", len(w_pos), len(w_idx)))
            f.write(w_pos.tobytes())
            f.write(w_idx.tobytes())
        qem_proc = subprocess.run(
            [str(exe), "decimate", str(in_bin), str(out_bin), str(args.target_tris), str(args.max_qem_err)],
            capture_output=True, text=True, check=True,
        )
        qem_stdout = qem_proc.stdout.strip()
        print(" ", qem_stdout)
        raw_out = out_bin.read_bytes()
        dNV, dNT = struct.unpack_from("<ii", raw_out, 0)
        off = 8
        dec_pos = np.frombuffer(raw_out, dtype=np.float32, count=dNV * 3, offset=off).reshape(-1, 3).copy()
        off += dNV * 3 * 4
        dec_idx = np.frombuffer(raw_out, dtype=np.int32, count=dNT * 3, offset=off).reshape(-1, 3).copy()
    qem_elapsed = round(time.perf_counter() - t_qem, 3)

    print("[3/4] Recomputing smooth normals, transferring UV0 from nearest original vertex & writing local-only GLB...")
    # Compute smooth vertex normals
    p0, p1, p2 = dec_pos[dec_idx[:, 0]], dec_pos[dec_idx[:, 1]], dec_pos[dec_idx[:, 2]]
    fn = np.cross(p1 - p0, p2 - p0)
    vn = np.zeros_like(dec_pos, dtype=np.float64)
    np.add.at(vn, dec_idx[:, 0], fn)
    np.add.at(vn, dec_idx[:, 1], fn)
    np.add.at(vn, dec_idx[:, 2], fn)
    vn_len = np.linalg.norm(vn, axis=1, keepdims=True)
    dec_nrm = (vn / np.maximum(vn_len, 1e-12)).astype(np.float32)

    # Fast nearest-vertex UV0 lookup via spatial bin hash (1m cells)
    dec_uv = np.zeros((len(dec_pos), 2), dtype=np.float32)
    cell = 1.0
    bmin = w_pos.min(axis=0)
    w_keys = np.floor((w_pos - bmin) / cell).astype(np.int32)
    buckets = {}
    for i, k in enumerate(map(tuple, w_keys.tolist())):
        buckets.setdefault(k, []).append(i)
    d_keys = np.floor((dec_pos - bmin) / cell).astype(np.int32)
    for i in range(len(dec_pos)):
        kx, ky, kz = int(d_keys[i, 0]), int(d_keys[i, 1]), int(d_keys[i, 2])
        cands = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    cands.extend(buckets.get((kx + dx, ky + dy, kz + dz), ()))
        if cands:
            ca = np.array(cands, dtype=np.int32)
            diff = w_pos[ca] - dec_pos[i]
            bi = ca[int(np.argmin(np.einsum("ij,ij->i", diff, diff)))]
            dec_uv[i] = w_uv[bi]

    write_simple_glb(dec_pos, dec_nrm, dec_uv, dec_idx, args.b_raw, args.out_glb)
    glb_bytes = args.out_glb.stat().st_size

    print("[4/4] Running dual fit gates (inspect_and_fit.py & 03 verify_cowl_fit.py) on B_multi_light_clean.glb...")
    iaf_res = iaf.inspect_cowl(
        args.out_glb, 126.0, 158.0, 14.5, swept_env,
        fit_spec=fit_spec, apply_fit_transform=True, enforce_cowl_keepout=True,
    )
    v03_res = abm.run_03_verify_cowl_fit(args.h2a_cowl_dir, args.out_glb)
    split = abm.split_geometry_vs_interface_issues(iaf_res, v03_res)
    topo_1mm = abm.compute_euler_and_components(dec_pos.astype(np.float64), dec_idx, 1000.0)

    out_rep = {
        "schema_version": "1.0.0",
        "experiment": "single_bounded_light_cleanup_direct_qem_no_retopo_no_inner_wall_rebuild",
        "input_raw_tris": int(len(idx_raw)),
        "after_floater_strip_tris": int(len(w_idx)),
        "target_tris": args.target_tris,
        "max_qem_err": args.max_qem_err,
        "qem_stdout": qem_stdout,
        "qem_elapsed_s": qem_elapsed,
        "output_local_only_glb": "exp_orbit_h2b_mv/local_only/B_multi_light_clean.glb (gitignored, NOT redistributed)",
        "output_triangles": int(len(dec_idx)),
        "output_vertices": int(len(dec_pos)),
        "output_bytes": glb_bytes,
        "triangle_reduction_pct": round(100.0 * (1.0 - len(dec_idx) / len(idx_raw)), 2),
        "reached_target_tris": int(len(dec_idx)) <= int(args.target_tris * 1.15),
        "stalled_above_target": int(len(dec_idx)) > int(args.target_tris * 1.15),
        "topology_station_1mm": topo_1mm,
        "inspect_and_fit": iaf_res,
        "verify_03": v03_res,
        "separated_issues": split,
        "stop_loss_triggered": (not split["geometry_pass"]) or (int(len(dec_idx)) > int(args.target_tris * 1.15)),
        "total_elapsed_s": round(time.perf_counter() - t0, 3),
    }
    args.out_json.write_text(json.dumps(out_rep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"LIGHT CLEANUP RESULT: tris={len(dec_idx):,} (target={args.target_tris:,}, stalled={out_rep['stalled_above_target']}) | "
        f"bytes={glb_bytes:,} | face_r={iaf_res['clearance_m']['exact_min_face_to_axis_m']}m | "
        f"iaf={iaf_res['pass']} | v03={v03_res['passed']} | geom_pass={split['geometry_pass']} | "
        f"geom_fails={len(split['geometry_and_fit_failures'])} | iface_fails={len(split['interface_and_contract_issues'])} | "
        f"stop_loss={out_rep['stop_loss_triggered']}"
    )


if __name__ == "__main__":
    main()
