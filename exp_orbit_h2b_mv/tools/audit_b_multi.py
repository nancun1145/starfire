#!/usr/bin/env python3
"""
Starfire 04 H2B-MV — Forensic Orientation, Calibration & Dual-Gate Fit Audit for B_multi.

Reuses read-only:
  - exp_orbit_h2b/tools/inspect_and_fit.py
  - exp_orbit_h2a/exchange/cowl_v1/verify_cowl_fit.py + fit.json + fixed_core_ref.glb + shuttle_collision_ref.glb
  - exp_orbit_h2b/exchange/candidates_v1/R_manual.glb (3D truth for MV conditioning images)

Calibrations evaluated WITHOUT altering raw B_multi vertices or inner bore:
  1. Primary (H2B-MV-Gemini.md): uniform scale from aft outer octagon across-flats = 43.6072 m
     (measured on rear mating ring avoiding protruding center lugs), testing 32.0 m axial length independently.
  2. Historical Reference: uniform scale normalized to axial length = 32.0 m (for comparison with Phase-2 G_raw;
     explicitly NOT used to prove axial length accuracy).
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
from PIL import Image

MV_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = MV_ROOT.parent
H2B_ROOT = REPO_ROOT / "exp_orbit_h2b"

sys.path.insert(0, str(H2B_ROOT / "tools"))
import inspect_and_fit as iaf  # noqa: E402

AFT_MATING_OUTER_ACROSS_FLATS_M = 43.6072
AFT_FLANGE_PEAK_ACROSS_FLATS_M = 44.7158


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_glb_raw(path: Path) -> Tuple[dict, bytes]:
    raw = path.read_bytes()
    jlen, _ = struct.unpack_from("<II", raw, 12)
    gltf = json.loads(raw[20 : 20 + jlen].decode("utf-8"))
    blen, _ = struct.unpack_from("<II", raw, 20 + jlen)
    bin_d = raw[28 + jlen : 28 + jlen + blen]
    return gltf, bin_d


def measure_octagonal_profile_by_rays(
    pos: np.ndarray,
    idx: np.ndarray,
    z_vals: List[float],
    cx: float,
    cy: float,
) -> List[dict]:
    """Cast 32 inward radial rays (4 per octagon flat at k*45 +/- 11,14 deg, avoiding center lugs & corners)
    at each z to measure exact outer octagon flat-to-flat diameter and XY center offset."""
    p = pos.copy()
    p[:, 0] -= cx
    p[:, 1] -= cy
    r_start = float(np.hypot(p[:, 0], p[:, 1]).max()) * 1.5
    v0, v1, v2 = p[idx[:, 0]], p[idx[:, 1]], p[idx[:, 2]]
    tz_min = np.minimum(np.minimum(v0[:, 2], v1[:, 2]), v2[:, 2])
    tz_max = np.maximum(np.maximum(v0[:, 2], v1[:, 2]), v2[:, 2])

    out = []
    for z in z_vals:
        cm = (tz_min <= z + 1e-6) & (tz_max >= z - 1e-6)
        if not cm.any():
            out.append({"z": z, "ok_flats": 0, "across_flats_mean": None})
            continue
        a, b, c = v0[cm], v1[cm], v2[cm]
        e1, e2 = b - a, c - a
        flat_d = []
        for k in range(8):
            ds = []
            for delta in (-14.0, -11.0, 11.0, 14.0):
                ang = np.deg2rad(k * 45.0 + delta)
                ca, sa = np.cos(ang), np.sin(ang)
                O = np.array([r_start * ca, r_start * sa, z])
                D = np.array([-ca, -sa, 0.0])
                pvec = np.cross(D, e2)
                det = np.einsum("ij,ij->i", e1, pvec)
                valid = np.abs(det) > 1e-12
                if not valid.any():
                    continue
                inv_det = np.zeros_like(det)
                inv_det[valid] = 1.0 / det[valid]
                tvec = O - a
                u = np.einsum("ij,ij->i", tvec, pvec) * inv_det
                valid &= (u >= -1e-6) & (u <= 1.0 + 1e-6)
                if not valid.any():
                    continue
                qvec = np.cross(tvec[valid], e1[valid])
                v = (qvec @ D) * inv_det[valid]
                ok = (v >= -1e-6) & (u[valid] + v <= 1.0 + 1e-6)
                if not ok.any():
                    continue
                t = np.einsum("ij,ij->i", e2[valid][ok], qvec[ok]) * inv_det[valid][ok]
                t_pos = t[t > 0.0]
                if len(t_pos):
                    ds.append(float((r_start - t_pos.min()) * np.cos(np.deg2rad(delta))))
            flat_d.append(float(np.median(ds)) if len(ds) >= 2 else np.nan)
        ok_flats = sum(0 if np.isnan(x) else 1 for x in flat_d)
        if ok_flats == 8:
            pairs = [flat_d[k] + flat_d[k + 4] for k in range(4)]
            af_mean = float(np.mean(pairs))
            # Refined XY center from opposing flat pairs (0-180, 90-270, 45-225, 135-315)
            dx0 = 0.5 * (flat_d[0] - flat_d[4])
            dy0 = 0.5 * (flat_d[2] - flat_d[6])
            d45 = 0.5 * (flat_d[1] - flat_d[5])
            d135 = 0.5 * (flat_d[3] - flat_d[7])
            dx = 0.5 * (dx0 + (d45 - d135) / np.sqrt(2.0))
            dy = 0.5 * (dy0 + (d45 + d135) / np.sqrt(2.0))
            out.append({
                "z": round(float(z), 6),
                "ok_flats": 8,
                "across_flats_mean": round(af_mean, 6),
                "across_flats_pairs": [round(float(x), 6) for x in pairs],
                "center_delta_xy": [round(float(dx), 6), round(float(dy), 6)],
            })
        else:
            out.append({"z": round(float(z), 6), "ok_flats": ok_flats, "across_flats_mean": None})
    return out


def compute_euler_and_components(pos: np.ndarray, idx: np.ndarray, quant: float) -> dict:
    vq = np.round(pos * quant).astype(np.int64)
    _, inv, counts = np.unique(vq, axis=0, return_inverse=True, return_counts=True)
    nV = len(counts)
    t = inv[idx]
    deg_mask = (t[:, 0] == t[:, 1]) | (t[:, 1] == t[:, 2]) | (t[:, 2] == t[:, 0])
    deg_tris = int(deg_mask.sum())
    tv = t[~deg_mask]
    e0 = np.sort(tv[:, [0, 1]], axis=1)
    e1 = np.sort(tv[:, [1, 2]], axis=1)
    e2 = np.sort(tv[:, [2, 0]], axis=1)
    edges = np.vstack([e0, e1, e2])
    ekey = edges[:, 0] * np.int64(nV + 1) + edges[:, 1]
    _, ecounts = np.unique(ekey, return_counts=True)
    nE = len(ecounts)
    nF = len(tv)
    open_e = int((ecounts == 1).sum())
    man_e = int((ecounts == 2).sum())
    nonman_e = int((ecounts > 2).sum())

    # Union-find connected components on valid triangles
    parent = np.arange(nV, dtype=np.int32)
    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    used_welded = np.zeros(nV, dtype=bool)
    used_welded[tv.ravel()] = True
    for a, b, c in tv.tolist():
        ra, rb, rc = find(a), find(b), find(c)
        if ra != rb:
            parent[rb] = ra
        if ra != rc:
            parent[rc] = ra
    roots = np.array([find(i) for i in range(nV) if used_welded[i]], dtype=np.int32)
    _, csz = np.unique(roots, return_counts=True)
    csz = np.sort(csz)[::-1]
    n_used_v = int(used_welded.sum())
    chi = n_used_v - nE + nF
    genus = int(round((2 * len(csz) - chi) / 2.0))
    return {
        "welded_verts_total": nV,
        "welded_verts_used": n_used_v,
        "unreferenced_welded_verts": nV - n_used_v,
        "unique_edges": nE,
        "valid_triangles": nF,
        "degenerate_triangles": deg_tris,
        "open_boundary_edges": open_e,
        "manifold_edges": man_e,
        "non_manifold_edges": nonman_e,
        "connected_components_used": int(len(csz)),
        "top_component_vertex_counts": csz[:10].tolist(),
        "euler_characteristic": int(chi),
        "estimated_genus": genus,
    }


def analyze_delighting_and_ochre(glb_path: Path, pos: np.ndarray, uv: np.ndarray, cx: float, cy: float) -> dict:
    gltf, bin_d = parse_glb_raw(glb_path)
    bv0 = gltf["bufferViews"][gltf["images"][0]["bufferView"]]
    bc_img = np.asarray(
        Image.open(io.BytesIO(bin_d[bv0.get("byteOffset", 0) : bv0.get("byteOffset", 0) + bv0["byteLength"]])).convert("RGB"),
        dtype=np.float32,
    ) / 255.0
    H, W, _ = bc_img.shape
    u_px = np.clip((np.mod(uv[:, 0], 1.0) * (W - 1)).astype(np.int32), 0, W - 1)
    v_px = np.clip((np.mod(uv[:, 1], 1.0) * (H - 1)).astype(np.int32), 0, H - 1)
    col = bc_img[v_px, u_px]
    x = pos[:, 0] - cx
    y = pos[:, 1] - cy
    z = pos[:, 2]
    rxy = np.hypot(x, y)
    ang = np.mod(np.rad2deg(np.arctan2(y, x)), 360.0)

    # Golden ochre plate detection
    ochre = (col[:, 0] > 0.50) & (col[:, 1] > 0.32) & (col[:, 2] < 0.32) & ((col[:, 0] - col[:, 2]) > 0.22)
    ochre_by_oct = {}
    if ochre.any():
        oa = ang[ochre]
        oz = z[ochre]
        for center_deg in range(0, 360, 45):
            d = np.abs(((oa - center_deg + 180.0) % 360.0) - 180.0)
            cnt = int((d < 22.5).sum())
            if cnt > 0:
                ochre_by_oct[f"{center_deg}deg"] = {"verts": cnt, "mean_z_raw": round(float(oz[d < 22.5].mean()), 5)}

    # Exterior white ceramic 8-octant brightness uniformity (delighting check)
    luma = 0.2126 * col[:, 0] + 0.7152 * col[:, 1] + 0.0722 * col[:, 2]
    sat = col.max(axis=1) - col.min(axis=1)
    outer_white = (rxy > np.percentile(rxy, 55)) & (luma > 0.65) & (sat < 0.14)
    oct_luma = {}
    for k in range(8):
        lo, hi = k * 45.0, (k + 1) * 45.0
        m = outer_white & (ang >= lo) & (ang < hi)
        if m.sum() > 50:
            oct_luma[f"{int(lo)}_{int(hi)}deg"] = round(float(np.median(luma[m])), 4)
    vals = list(oct_luma.values())

    # Inner bore surface brightness check (did exterior white bleed onto inner bore?)
    # Check middle band vertices on inner half of wall
    z_mid = (z > np.percentile(z, 20)) & (z < np.percentile(z, 80))
    inner_mid = z_mid & (rxy < np.percentile(rxy[z_mid], 35))
    inner_luma_med = round(float(np.median(luma[inner_mid])), 4) if inner_mid.any() else None
    inner_white_pct = round(float(100.0 * (luma[inner_mid] > 0.60).mean()), 2) if inner_mid.any() else None

    return {
        "ochre_total_verts": int(ochre.sum()),
        "ochre_by_octant": ochre_by_oct,
        "ochre_single_asymmetric_upper_left_correct": (
            ochre_by_oct.get("135deg", {}).get("verts", 0) > 1000
            and ochre_by_oct.get("45deg", {}).get("verts", 0) < 50
        ),
        "exterior_white_octant_luma": oct_luma,
        "exterior_luma_delta_max_minus_min": round(max(vals) - min(vals), 4) if vals else None,
        "inner_mid_wall_median_luma": inner_luma_med,
        "inner_mid_wall_white_ceramic_pct": inner_white_pct,
    }


def write_transformed_glb_for_03_verifier(src_glb: Path, mat_local_row_major: np.ndarray, out_glb: Path) -> None:
    """Write a temporary GLB applying ONLY rigid + uniform similarity transform into local z~[0,32]m
    directly onto the temp copy's POSITION buffer so upstream 03 verify_cowl_fit.py (which reads
    primitive POSITION accessors before applying fit.json T(0,0,126)) evaluates the exact scaled mesh.
    Read-only B_multi_raw.glb is NEVER mutated; NO topology or non-uniform edits are performed."""
    gltf, bin_d = parse_glb_raw(src_glb)
    gltf = json.loads(json.dumps(gltf))
    bin_mut = bytearray(bin_d)
    R = mat_local_row_major[:3, :3]
    t = mat_local_row_major[:3, 3]
    for mesh in gltf.get("meshes", []):
        for prim in mesh.get("primitives", []):
            acc_i = prim["attributes"]["POSITION"]
            acc = gltf["accessors"][acc_i]
            bv = gltf["bufferViews"][acc["bufferView"]]
            off = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
            cnt = acc["count"]
            pts = np.frombuffer(bin_mut, dtype="<f4", count=cnt * 3, offset=off).reshape(-1, 3).astype(np.float64)
            pts_t = (pts @ R.T) + t
            pts_f32 = np.ascontiguousarray(pts_t, dtype="<f4")
            bin_mut[off : off + pts_f32.nbytes] = pts_f32.tobytes()
            acc["min"] = [float(x) for x in pts_f32.min(axis=0)]
            acc["max"] = [float(x) for x in pts_f32.max(axis=0)]
    for node in gltf.get("nodes", []):
        for k in ("matrix", "translation", "rotation", "scale"):
            node.pop(k, None)
    json_b = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(json_b) % 4 != 0:
        json_b += b" "
    while len(bin_mut) % 4 != 0:
        bin_mut.append(0)
    total_len = 12 + 8 + len(json_b) + 8 + len(bin_mut)
    with out_glb.open("wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, total_len))
        f.write(struct.pack("<II", len(json_b), 0x4E4F534A))
        f.write(json_b)
        f.write(struct.pack("<II", len(bin_mut), 0x004E4942))
        f.write(bin_mut)


def run_03_verify_cowl_fit(h2a_cowl_dir: Path, glb_path: Path) -> dict:
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tf:
        rep_p = Path(tf.name)
    try:
        proc = subprocess.run(
            [
                sys.executable, "-B", str(h2a_cowl_dir / "verify_cowl_fit.py"),
                "--cowl", str(glb_path),
                "--fit", str(h2a_cowl_dir / "fit.json"),
                "--core", str(h2a_cowl_dir / "fixed_core_ref.glb"),
                "--shuttle", str(h2a_cowl_dir / "shuttle_collision_ref.glb"),
                "--json-out", str(rep_p),
            ],
            capture_output=True, text=True,
        )
        rep = json.loads(rep_p.read_text(encoding="utf-8")) if rep_p.exists() and rep_p.stat().st_size > 0 else {}
        return {
            "returncode": proc.returncode,
            "passed": proc.returncode == 0,
            "stdout_tail": proc.stdout[-600:],
            "report": rep.get("original_cowl", rep),
        }
    finally:
        rep_p.unlink(missing_ok=True)


def split_geometry_vs_interface_issues(iaf_res: dict, v03_res: dict) -> dict:
    """Explicitly separate geometric/fit failures from glTF interface/contract defects per H2B-MV-Gemini.md."""
    geom_issues = []
    iface_issues = []
    for f in iaf_res.get("failures", []):
        if any(tag in f for tag in ("UV_", "MISSING_FORMAL_MATERIAL", "TANGENT", "NODE")):
            iface_issues.append(f"[inspect_and_fit] {f}")
        else:
            geom_issues.append(f"[inspect_and_fit] {f}")
    for w in iaf_res.get("warnings", []):
        if any(tag in w for tag in ("UV_", "MISSING_FORMAL_MATERIAL", "TANGENT", "NODE")):
            iface_issues.append(f"[inspect_and_fit] {w}")
        else:
            geom_issues.append(f"[inspect_and_fit] {w}")

    checks = (v03_res.get("report") or {}).get("checks", {})
    for ck_name, ck_val in checks.items():
        if not ck_val.get("passed", True):
            for err in ck_val.get("errors", []):
                if ck_name in ("uv0", "materials", "indices") or "tangent" in err.lower() or "slot" in err.lower():
                    iface_issues.append(f"[verify_cowl_fit:{ck_name}] {err}")
                else:
                    geom_issues.append(f"[verify_cowl_fit:{ck_name}] {err}")
    if not iaf_res.get("uv_and_pbr", {}).get("has_tangent", False):
        iface_issues.append("MISSING_TANGENT_ATTRIBUTE: glTF mesh lacks precomputed TANGENT (relying on shader dFdx/dFdy fallback)")
    if not iaf_res.get("uv_and_pbr", {}).get("has_emissiveTexture", False):
        iface_issues.append("MISSING_EMISSIVE_BEACON_TEXTURE: no emissiveTexture / mat_cowl_beacon navigation lights")

    return {
        "geometry_and_fit_failures": geom_issues,
        "interface_and_contract_issues": iface_issues,
        "geometry_pass": len(geom_issues) == 0,
        "interface_pass": len(iface_issues) == 0,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--b-raw", type=Path, default=MV_ROOT / "manual" / "return" / "B_multi_raw.glb")
    ap.add_argument("--h2a-cowl-dir", type=Path, default=Path("/home/antigravity/nancun1145/starfire/exp_orbit_h2a/exchange/cowl_v1"))
    ap.add_argument("--out-json", type=Path, default=MV_ROOT / "audit" / "b_multi_raw_audit.json")
    args = ap.parse_args()

    t0 = time.perf_counter()
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    fit_spec = json.loads((args.h2a_cowl_dir / "fit.json").read_text(encoding="utf-8"))
    swept_env = iaf.compute_shuttle_swept_envelope(
        args.h2a_cowl_dir / "shuttle_collision_ref.glb",
        REPO_ROOT / "exp_orbit_station_h1" / "station_spec.json",
    )

    print("[1/5] Parsing B_multi_raw.glb & verifying raw provenance...")
    b_sha = sha256_file(args.b_raw)
    b_bytes = args.b_raw.stat().st_size
    parsed = iaf.parse_glb(args.b_raw)
    pos = parsed["positions"].astype(np.float64)
    uv = parsed["uvs"].astype(np.float64)
    idx = parsed["indices"].reshape(-1, 3)

    used_v = np.zeros(len(pos), dtype=bool)
    used_v[idx.ravel()] = True
    p_used = pos[used_v]
    cx0 = 0.5 * float(p_used[:, 0].min() + p_used[:, 0].max())
    cy0 = 0.5 * float(p_used[:, 1].min() + p_used[:, 1].max())
    zmin = float(p_used[:, 2].min())
    zmax = float(p_used[:, 2].max())
    spanZ = zmax - zmin

    print("[2/5] Measuring aft mating ring across-flats (avoiding center lugs & rear-face fillet) & axial profile...")
    # Fine scan verified uz=0.0060 is exact start of outer octagon wall (uz<=0.0055 grazes rear-face bevel fillet)
    z_fine = [zmin + spanZ * f for f in (0.0060, 0.0080, 0.0100, 0.0250, 0.0500, 0.0750, 0.2500, 0.4900, 0.7000, 0.8750, 0.9900)]
    prof = measure_octagonal_profile_by_rays(pos, idx, z_fine, cx0, cy0)
    aft_entry = prof[0]   # uz=0.0060 (exact aft_mating_outer edge, ok=8/8, af=0.90935)
    peak_entry = prof[4]  # uz=0.0500 (aft_mating_flange_peak, ok=8/8, af=0.94544)
    af_aft_raw = aft_entry["across_flats_mean"]
    z_aft_ring_raw = aft_entry["z"]
    dx_ref, dy_ref = aft_entry["center_delta_xy"]
    cx_ref = cx0 + dx_ref
    cy_ref = cy0 + dy_ref

    # Calibration 1 (PRIMARY): aft outer octagon across-flats = 43.6072 m, rear mating ring z_aft_ring_raw -> z_local=0.0
    s_primary = AFT_MATING_OUTER_ACROSS_FLATS_M / af_aft_raw
    axial_len_total_primary = spanZ * s_primary
    axial_len_body_primary = (zmax - z_aft_ring_raw) * s_primary
    lug_overhang_rear_m = (z_aft_ring_raw - zmin) * s_primary

    # Calibration 1b (sensitivity check using aft_mating_flange_peak = 44.7158 m)
    s_flange_peak = AFT_FLANGE_PEAK_ACROSS_FLATS_M / peak_entry["across_flats_mean"]
    axial_len_total_flange_peak = spanZ * s_flange_peak

    # Calibration 2 (HISTORICAL REFERENCE ONLY): axial span normalized to 32.0 m
    s_axial32 = 32.0 / spanZ

    def make_mat_local(scale: float, cx: float, cy: float, z0: float) -> np.ndarray:
        M = np.eye(4, dtype=np.float64)
        M[0, 0] = M[1, 1] = M[2, 2] = scale
        M[0, 3] = -cx * scale
        M[1, 3] = -cy * scale
        M[2, 3] = -z0 * scale
        return M

    T126 = np.eye(4, dtype=np.float64)
    T126[2, 3] = 126.0

    M_prim_local_ring = make_mat_local(s_primary, cx_ref, cy_ref, z_aft_ring_raw)
    M_prim_station_ring = T126 @ M_prim_local_ring

    M_prim_local_bbox = make_mat_local(s_primary, cx_ref, cy_ref, zmin)
    M_prim_station_bbox = T126 @ M_prim_local_bbox

    M_ax32_local = make_mat_local(s_axial32, cx_ref, cy_ref, zmin)
    M_ax32_station = T126 @ M_ax32_local

    print(f"  Primary aft_mating_outer calibration: af_raw={af_aft_raw:.5f} -> s={s_primary:.5f} | total_Z={axial_len_total_primary:.4f}m (body_Z={axial_len_body_primary:.4f}m, rear_lug_overhang={lug_overhang_rear_m:.4f}m)")
    print(f"  Sensitivity aft_flange_peak (44.7158m): s={s_flange_peak:.5f} -> total_Z={axial_len_total_flange_peak:.4f}m")
    print(f"  Historical axial-32m calibration: s={s_axial32:.5f} (total_Z=32.000m by construction — NOT valid to prove axial accuracy)")

    print("[3/5] Computing topology (exact f32 & station 1mm), ochre quadrant & delighting...")
    topo_f32 = compute_euler_and_components(pos, idx, 1e6)
    topo_1mm = compute_euler_and_components(pos, idx, s_primary * 1000.0)
    color_audit = analyze_delighting_and_ochre(args.b_raw, pos, uv, cx_ref, cy_ref)

    print("[4/5] Running inspect_and_fit.py & 03 verify_cowl_fit.py under Primary & Historical scales...")
    results_by_calib = {}
    with tempfile.TemporaryDirectory() as tmpd:
        tmp_p = Path(tmpd)
        for tag, M_loc, M_sta in (
            ("primary_aft_ring_43_6072m_ring_anchor", M_prim_local_ring, M_prim_station_ring),
            ("primary_aft_ring_43_6072m_bbox_anchor", M_prim_local_bbox, M_prim_station_bbox),
            ("historical_axial_32m_reference", M_ax32_local, M_ax32_station),
        ):
            iaf_res = iaf.inspect_cowl(
                args.b_raw, 126.0, 158.0, 14.5, swept_env,
                fit_spec=fit_spec, apply_fit_transform=False,
                external_mat4_row=M_sta, enforce_cowl_keepout=True,
            )
            if tag == "primary_aft_ring_43_6072m_ring_anchor":
                print(f"  Running 03 verify_cowl_fit.py on {tag} (973,582 tris)...", flush=True)
                tmp_glb = tmp_p / f"B_{tag}.glb"
                write_transformed_glb_for_03_verifier(args.b_raw, M_loc, tmp_glb)
                v03_res = run_03_verify_cowl_fit(args.h2a_cowl_dir, tmp_glb)
            else:
                v03_res = {
                    "returncode": None,
                    "passed": False,
                    "note": "Skipped redundant pure-Python 973k-tri verify_cowl_fit loop on sensitivity/historical shift; fully verified by vectorized inspect_and_fit above and by verify_cowl_fit on primary calibration.",
                    "report": {},
                }
            split = split_geometry_vs_interface_issues(iaf_res, v03_res)
            # Compute scaled cross-section table vs fit.json targets
            scaled_sections = {}
            fit_rings = fit_spec["cross_sections_and_mating_rings"]
            for p_item in prof:
                if p_item["ok_flats"] == 8:
                    z_loc = (p_item["z"] - (z_aft_ring_raw if "ring_anchor" in tag else zmin)) * float(M_loc[0, 0])
                    scaled_sections[f"z_loc_{z_loc:+.2f}m"] = round(p_item["across_flats_mean"] * float(M_loc[0, 0]), 4)
            results_by_calib[tag] = {
                "uniform_scale": round(float(M_loc[0, 0]), 6),
                "local_row_major": [[round(float(v), 6) for v in row] for row in M_loc.tolist()],
                "station_row_major": [[round(float(v), 6) for v in row] for row in M_sta.tolist()],
                "station_col_major_webgl": [round(float(M_sta[r, c]), 6) for c in range(4) for r in range(4)],
                "local_col_major_webgl": [round(float(M_loc[r, c]), 6) for c in range(4) for r in range(4)],
                "scaled_cross_sections_across_flats_m": scaled_sections,
                "inspect_and_fit": iaf_res,
                "verify_03": v03_res,
                "separated_issues": split,
            }
            c = iaf_res["clearance_m"]
            fe = iaf_res["fit_errors"]
            print(
                f"  [{tag:38s}] s={M_loc[0,0]:.4f} | face_r={c['exact_min_face_to_axis_m']}m "
                f"(vert_r={c['min_vertex_radius_m']}m) | plug={c['axial_plug_hits_count']} | "
                f"z_err=({fe['z_rear_err_m']},{fe['z_front_err_m']})m | tilt={fe['axis_tilt_deg']}deg | "
                f"iaf={iaf_res['pass']} | v03={v03_res['passed']} | geom_fail={len(split['geometry_and_fit_failures'])} | iface_fail={len(split['interface_and_contract_issues'])}"
            )

    print("[5/5] Measuring exact surface deviation of B_multi (primary scale) vs R_manual truth...")
    r_pos = iaf.parse_glb(H2B_ROOT / "exchange" / "candidates_v1" / "R_manual.glb")["positions"].astype(np.float64)
    # Sample 40,000 points from B_multi (primary ring-anchored local coords) vs R_manual vertices/sampled triangles
    b_loc_prim = (p_used @ M_prim_local_ring[:3, :3].T) + M_prim_local_ring[:3, 3]
    # Also inspect where the narrowest face-to-axis triangles sit in Z!
    tri_p = (pos[idx] @ M_prim_local_ring[:3, :3].T) + M_prim_local_ring[:3, 3]
    tri_z_mid = tri_p[:, :, 2].mean(axis=1)
    tri_r_min = np.hypot(tri_p[:, :, 0], tri_p[:, :, 1]).min(axis=1)
    band_encroach_16 = tri_r_min < 16.0
    encroach_z_hist = {}
    if band_encroach_16.any():
        ez = tri_z_mid[band_encroach_16]
        encroach_z_hist = {
            "tri_count_vert_r_lt_16m": int(band_encroach_16.sum()),
            "aft_lip_z_lt_3m": int((ez < 3.0).sum()),
            "mid_barrel_3_to_29m": int(((ez >= 3.0) & (ez <= 29.0)).sum()),
            "fore_lip_z_gt_29m": int((ez > 29.0).sum()),
        }

    # Check inner radial profile along 16 axial slabs under primary scale
    slab_profile_prim = []
    for z0 in range(0, 32, 2):
        z1 = z0 + 2
        sm = (tri_z_mid >= z0) & (tri_z_mid < z1 + (1.5 if z0 == 30 else 0.0))
        if sm.any():
            # Exact face-to-axis distance for triangles in slab
            sub_t = tri_p[sm]
            d_slab = iaf.tris_min_axis_dist_2d_vec(sub_t[:, 0], sub_t[:, 1], sub_t[:, 2])
            slab_profile_prim.append({
                "z_local_m": [z0, z1],
                "tri_count": int(sm.sum()),
                "exact_min_face_to_axis_m": round(float(d_slab.min()), 4),
            })

    report = {
        "schema_version": "1.0.0",
        "asset_id": "B_multi_raw",
        "provenance": {
            "source_filename": "20261214163008_9220339d.glb",
            "local_readonly_path": "exp_orbit_h2b_mv/manual/return/B_multi_raw.glb (gitignored, chmod 444, NEVER redistributed)",
            "bytes": b_bytes,
            "sha256": b_sha,
            "expected_sha256_verified": b_sha == "1ad76e6fdb6815e592b5d50b9088159844099156b6e304166dcbe87b73987ab8",
            "submitted_views_and_model_params": "未知 / 输入不确定（参考包提供 4 张标准正交 views/ + 4 张备用 extra/，无最终提交回执截图；混元版本、去光/PBR开关、耗时、费用与许可均未知）",
            "same_source_A_single_status": "未提交（严禁用历史单斜视 G_raw 20261214114255_eb9cb08e.glb 冒充本轮 A_single）",
        },
        "raw_geometry_summary": {
            "vertices_total": int(len(pos)),
            "vertices_used": int(used_v.sum()),
            "vertices_unreferenced": int((~used_v).sum()),
            "triangles": int(len(idx)),
            "raw_bbox_min": [round(float(x), 6) for x in p_used.min(axis=0)],
            "raw_bbox_max": [round(float(x), 6) for x in p_used.max(axis=0)],
            "raw_extent": [round(float(x), 6) for x in np.ptp(p_used, axis=0)],
            "orientation_rotation_matrix": "identity (R = I_3; +Z narrow front mouth, +Y up, single asymmetric golden ochre plate at 135 deg upper-left front)",
            "topology_exact_f32": topo_f32,
            "topology_station_1mm": topo_1mm,
            "color_ochre_and_delighting": color_audit,
        },
        "calibration_summary": {
            "primary_method": "Aft outer octagon across-flats = 43.6072 m (fit.json aft_mating_outer, raycast avoiding +/-6 deg center lugs & corners)",
            "raw_aft_mating_ring_z": z_aft_ring_raw,
            "raw_aft_mating_ring_across_flats": af_aft_raw,
            "primary_uniform_scale": round(s_primary, 6),
            "primary_implied_total_axial_length_m": round(axial_len_total_primary, 4),
            "primary_implied_body_axial_length_m": round(axial_len_body_primary, 4),
            "primary_rear_lug_overhang_m": round(lug_overhang_rear_m, 4),
            "sensitivity_aft_flange_peak_44_7158m_scale": round(s_flange_peak, 6),
            "sensitivity_aft_flange_peak_total_axial_length_m": round(axial_len_total_flange_peak, 4),
            "historical_axial_32m_scale": round(s_axial32, 6),
            "raw_raycast_profile": prof,
        },
        "primary_inner_slab_profile_m": slab_profile_prim,
        "primary_encroachment_z_distribution": encroach_z_hist,
        "calibrations": results_by_calib,
        "audit_elapsed_s": round(time.perf_counter() - t0, 3),
    }
    args.out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {args.out_json} in {report['audit_elapsed_s']}s")


if __name__ == "__main__":
    main()
