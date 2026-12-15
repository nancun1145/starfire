#!/usr/bin/env python3
"""
Starfire Experiment H4d — Upstream Input Integrity, Zero-Duplication, Fault-Map Isolation,
and Deterministic Per-Ring RingAuto Weight & Multi-Ring Camera Auditor.

Verifies:
  1. Exact byte size and SHA-256 of EVERY pinned upstream file in elevator_h4d_spec.json
     across exp_elevator_h4, exp_elevator_h4b, and exp_elevator_h4c.
  2. ZERO duplicated upstream binaries (.glb/.gltf/.png/.webp/.jpg/.jpeg) under exp_elevator_h4d/assets/.
  3. Forbidden fault map coupling_ring_fail_climber_shadow_1024.png is explicitly denylisted and
     NEVER referenced as an active asset anywhere in elevator_h4d_spec.json.
  4. Exact per-ring distances, diamFracH, 720p/1080p projected outer diameters, frustum/screen
     visibility, and RingAuto C2 quintic weights across all 9 rings (ring_0..ring_8) on:
       - cam_scale_tracking_10s at t = 0.5, 2.5, 2.9, 3.2, 3.6, 4.6, 4.8, 5.6, 7.6, 9.2, 9.6 s
       - cam_diag_closeup at t = 4.8 s
       - cam_multiring_oblique at t = 4.8 s (verifying simultaneous near w=1.0, mid 0<w<1, far w=0.0!)
  5. Cross-checks Python camera & local-shadow math against exp_elevator_h4b/web/js/elevator_h4b_math.js
     via Node (when available) to guarantee numerical parity.

Writes deliverables/h4d_inputs_audit.json and exits 0 only when overall_pass == true.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

EPS = 1e-12
DEG2RAD = math.pi / 180.0
FORBIDDEN_FAULT_MAP_BASENAME = "coupling_ring_fail_climber_shadow_1024.png"
BINARY_ASSET_EXTS = {".glb", ".gltf", ".png", ".webp", ".jpg", ".jpeg"}
SCALE_AUDIT_TIMES_S = [0.5, 2.5, 2.9, 3.2, 3.6, 4.6, 4.8, 5.6, 7.6, 9.2, 9.6]


# =============================================================================
# 1. Exact H4b/H4d Math Port (Parity with elevator_h4b_math.js)
# =============================================================================

def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def quintic_step(u: float) -> float:
    x = clamp(u, 0.0, 1.0)
    return x * x * x * (10.0 + x * (-15.0 + 6.0 * x))


def quintic_step_integral(u: float) -> float:
    x = clamp(u, 0.0, 1.0)
    x4 = x * x * x * x
    return x4 * (2.5 + x * (-3.0 + x))


def vec3_sub(a: list[float], b: list[float]) -> list[float]:
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def vec3_dot(a: list[float], b: list[float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def vec3_cross(a: list[float], b: list[float]) -> list[float]:
    return [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]


def vec3_len(v: list[float]) -> float:
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def vec3_normalize(v: list[float]) -> list[float]:
    l = vec3_len(v)
    if l < EPS:
        return [0.0, 0.0, 0.0]
    inv = 1.0 / l
    return [v[0] * inv, v[1] * inv, v[2] * inv]


def vec3_dist(a: list[float], b: list[float]) -> float:
    dx = a[0] - b[0]
    dy = a[1] - b[1]
    dz = a[2] - b[2]
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def mat4_mul(a: list[float], b: list[float]) -> list[float]:
    out = [0.0] * 16
    a00, a10, a20, a30 = a[0], a[1], a[2], a[3]
    a01, a11, a21, a31 = a[4], a[5], a[6], a[7]
    a02, a12, a22, a32 = a[8], a[9], a[10], a[11]
    a03, a13, a23, a33 = a[12], a[13], a[14], a[15]
    for col in range(4):
        off = col * 4
        b0, b1, b2, b3 = b[off], b[off + 1], b[off + 2], b[off + 3]
        out[off] = a00 * b0 + a01 * b1 + a02 * b2 + a03 * b3
        out[off + 1] = a10 * b0 + a11 * b1 + a12 * b2 + a13 * b3
        out[off + 2] = a20 * b0 + a21 * b1 + a22 * b2 + a23 * b3
        out[off + 3] = a30 * b0 + a31 * b1 + a32 * b2 + a33 * b3
    return out


def mat4_perspective(vfov_deg: float, aspect: float, near: float, far: float) -> list[float]:
    out = [0.0] * 16
    f = 1.0 / math.tan((vfov_deg * DEG2RAD) * 0.5)
    nf = 1.0 / (near - far)
    out[0] = f / aspect
    out[5] = f
    out[10] = (far + near) * nf
    out[11] = -1.0
    out[14] = (2.0 * far * near) * nf
    return out


def build_camera_basis(eye: list[float], target: list[float], up_hint: list[float]) -> dict[str, Any]:
    forward = vec3_normalize(vec3_sub(target, eye))
    if vec3_len(forward) < EPS:
        forward = [0.0, 0.0, -1.0]
    right_raw = vec3_cross(forward, up_hint)
    if vec3_len(right_raw) < 1e-8:
        alt_up = [0.0, 1.0, 0.0] if abs(forward[1]) < 0.9 else [0.0, 0.0, -1.0]
        right_raw = vec3_cross(forward, alt_up)
    right = vec3_normalize(right_raw)
    up_ortho = vec3_normalize(vec3_cross(right, forward))
    view = [
        right[0], up_ortho[0], -forward[0], 0.0,
        right[1], up_ortho[1], -forward[1], 0.0,
        right[2], up_ortho[2], -forward[2], 0.0,
        -vec3_dot(right, eye), -vec3_dot(up_ortho, eye), vec3_dot(forward, eye), 1.0,
    ]
    return {
        "eye": eye,
        "target": target,
        "forward": forward,
        "right": right,
        "up_ortho": up_ortho,
        "view": view,
    }


def extract_frustum_planes(view_proj: list[float]) -> list[list[float]]:
    m = view_proj
    r0 = [m[0], m[4], m[8], m[12]]
    r1 = [m[1], m[5], m[9], m[13]]
    r2 = [m[2], m[6], m[10], m[14]]
    r3 = [m[3], m[7], m[11], m[15]]
    raw = [
        [r3[0] + r0[0], r3[1] + r0[1], r3[2] + r0[2], r3[3] + r0[3]],
        [r3[0] - r0[0], r3[1] - r0[1], r3[2] - r0[2], r3[3] - r0[3]],
        [r3[0] + r1[0], r3[1] + r1[1], r3[2] + r1[2], r3[3] + r1[3]],
        [r3[0] - r1[0], r3[1] - r1[1], r3[2] - r1[2], r3[3] - r1[3]],
        [r3[0] + r2[0], r3[1] + r2[1], r3[2] + r2[2], r3[3] + r2[3]],
        [r3[0] - r2[0], r3[1] - r2[1], r3[2] - r2[2], r3[3] - r2[3]],
    ]
    planes: list[list[float]] = []
    for p in raw:
        l = math.sqrt(p[0] * p[0] + p[1] * p[1] + p[2] * p[2])
        inv = (1.0 / l) if l > EPS else 1.0
        planes.append([p[0] * inv, p[1] * inv, p[2] * inv, p[3] * inv])
    return planes


def is_aabb_in_frustum(planes: list[list[float]], lo: list[float], hi: list[float]) -> bool:
    for a, b, c, d in planes:
        px = hi[0] if a >= 0.0 else lo[0]
        py = hi[1] if b >= 0.0 else lo[1]
        pz = hi[2] if c >= 0.0 else lo[2]
        if a * px + b * py + c * pz + d < 0.0:
            return False
    return True


def project_world_to_screen(
    pt: list[float],
    basis: dict[str, Any],
    vfov_deg: float,
    near: float,
    far: float,
    width: float,
    height: float,
) -> dict[str, Any]:
    aspect = width / height
    rel = vec3_sub(pt, basis["eye"])
    vx = vec3_dot(rel, basis["right"])
    vy = vec3_dot(rel, basis["up_ortho"])
    depth = vec3_dot(rel, basis["forward"])
    if depth <= 1e-6:
        return {
            "sx": width * 0.5,
            "sy": height * 0.5,
            "ndc_x": 0.0,
            "ndc_y": 0.0,
            "depth": depth,
            "visible": False,
        }
    f = 1.0 / math.tan((vfov_deg * DEG2RAD) * 0.5)
    ndc_x = (vx * (f / aspect)) / depth
    ndc_y = (vy * f) / depth
    sx = (ndc_x + 1.0) * 0.5 * width
    sy = (1.0 - ndc_y) * 0.5 * height
    visible = (near <= depth <= far) and (-1.0 <= ndc_x <= 1.0) and (-1.0 <= ndc_y <= 1.0)
    return {
        "sx": sx,
        "sy": sy,
        "ndc_x": ndc_x,
        "ndc_y": ndc_y,
        "depth": depth,
        "visible": visible,
    }


def compute_pchip_slopes(xs: list[float], ys: list[float]) -> list[float]:
    n = len(xs)
    hs = [xs[i + 1] - xs[i] for i in range(n - 1)]
    ds = [((ys[i + 1] - ys[i]) / hs[i]) if abs(hs[i]) > EPS else 0.0 for i in range(n - 1)]
    ms = [0.0] * n
    for k in range(1, n - 1):
        if ds[k - 1] * ds[k] <= 0.0:
            ms[k] = 0.0
        else:
            w1 = 2.0 * hs[k] + hs[k - 1]
            w2 = hs[k] + 2.0 * hs[k - 1]
            ms[k] = (w1 + w2) / (w1 / ds[k - 1] + w2 / ds[k])
    return ms


def eval_pchip(t: float, xs: list[float], ys: list[float], ms: list[float]) -> float:
    if t <= xs[0]:
        return ys[0]
    if t >= xs[-1]:
        return ys[-1]
    for i in range(len(xs) - 1):
        if t <= xs[i + 1]:
            h = xs[i + 1] - xs[i]
            if h <= EPS:
                return ys[i + 1]
            u = (t - xs[i]) / h
            u2 = u * u
            u3 = u2 * u
            return (
                (2.0 * u3 - 3.0 * u2 + 1.0) * ys[i]
                + (u3 - 2.0 * u2 + u) * h * ms[i]
                + (-2.0 * u3 + 3.0 * u2) * ys[i + 1]
                + (u3 - u2) * h * ms[i + 1]
            )
    return ys[-1]


def eval_baseline_trip_y(t_sec: float, h4b_spec: dict[str, Any]) -> float:
    bt = h4b_spec["kinematics_and_operations"]["baseline_trip"]
    y0 = float(bt["start_y_m"])
    y1 = float(bt["stop_y_m"])
    delta_y = y1 - y0
    duration_s = float(bt["duration_s"])
    t_start = float(bt["start_hold_s"])
    t_stop = duration_s - float(bt["end_hold_s"])
    accel_dur = float(bt["profile"]["accel_duration_s"])
    decel_dur = float(bt["profile"]["decel_duration_s"])
    cruise_dur = max(0.0, (t_stop - t_start) - accel_dur - decel_dur)
    t_accel_end = t_start + accel_dur
    t_decel_start = t_stop - decel_dur
    eff_dur = 0.5 * accel_dur + cruise_dur + 0.5 * decel_dur
    v_cruise = delta_y / eff_dur
    d_accel_end = 0.5 * v_cruise * accel_dur
    d_cruise_end = d_accel_end + v_cruise * cruise_dur

    t = clamp(t_sec, 0.0, duration_s)
    if t <= t_start:
        return y0
    if t < t_accel_end:
        u = (t - t_start) / accel_dur
        return y0 + v_cruise * accel_dur * quintic_step_integral(u)
    if t <= t_decel_start:
        return y0 + d_accel_end + v_cruise * (t - t_accel_end)
    if t < t_stop:
        u = (t - t_decel_start) / decel_dur
        return y0 + d_cruise_end + v_cruise * decel_dur * (u - quintic_step_integral(u))
    return y1


def eval_scale_camera(t_sec: float, h4b_spec: dict[str, Any]) -> dict[str, Any]:
    rail = h4b_spec["cameras"]["presets"]["cam_scale_tracking_10s"]
    knots = rail["control_knots"]
    ts = [float(k["t"]) for k in knots]
    ln_rs = [math.log(max(1.0, float(k["radius_xz_m"]))) for k in knots]
    phis = [float(k["azimuth_deg"]) for k in knots]
    e_ys = [float(k["eye_y_m"]) for k in knots]
    t_ys = [float(k["target_y_m"]) for k in knots]
    fovs = [float(k["fov_deg"]) for k in knots]

    t = clamp(t_sec, 0.0, 10.0)
    radius_xz = math.exp(eval_pchip(t, ts, ln_rs, compute_pchip_slopes(ts, ln_rs)))
    phi_rad = eval_pchip(t, ts, phis, compute_pchip_slopes(ts, phis)) * DEG2RAD
    eye_y = eval_pchip(t, ts, e_ys, compute_pchip_slopes(ts, e_ys))
    tgt_y = eval_pchip(t, ts, t_ys, compute_pchip_slopes(ts, t_ys))
    fov_deg = eval_pchip(t, ts, fovs, compute_pchip_slopes(ts, fovs))

    eye = [radius_xz * math.sin(phi_rad), eye_y, radius_xz * math.cos(phi_rad)]
    target = [0.0, tgt_y, 0.0]
    return {
        "id": "cam_scale_tracking_10s",
        "position_world_m": eye,
        "target_world_m": target,
        "up_world": [0.0, 1.0, 0.0],
        "vertical_fov_deg": fov_deg,
        "near_m": float(rail.get("near_m", 1.0)),
        "far_m": float(rail.get("far_m", 20000.0)),
    }


def compute_local_shadow_weight(cam_dist_to_climber: float, h4b_spec: dict[str, Any]) -> float:
    lsc = h4b_spec["render_modes"]["C_instanced_local_shadow"]["local_shadow_cascade"]
    fade_start = float(lsc["distance_activation_fade_start_m"])
    fade_full = float(lsc["distance_activation_fade_full_m"])
    if cam_dist_to_climber >= fade_start:
        return 0.0
    if cam_dist_to_climber <= fade_full:
        return 1.0
    u = (fade_start - cam_dist_to_climber) / max(EPS, fade_start - fade_full)
    return quintic_step(u)


def compute_ring_auto_weight(diam_frac_h: float, policy: dict[str, Any]) -> float:
    fade_start = float(policy["fade_start_frac"])
    fade_full = float(policy["fade_full_frac"])
    if diam_frac_h <= fade_start:
        return 0.0
    if diam_frac_h >= fade_full:
        return 1.0
    u = (diam_frac_h - fade_start) / max(EPS, fade_full - fade_start)
    return quintic_step(u)


# =============================================================================
# 2. File & Spec Auditors
# =============================================================================

def sha256_and_size(path: Path) -> tuple[int, str]:
    data = path.read_bytes()
    return len(data), hashlib.sha256(data).hexdigest()


def resolve_h4c_dir(repo_root: Path, cli_h4c_dir: str | None) -> Path | None:
    if cli_h4c_dir:
        cand = Path(cli_h4c_dir).expanduser().resolve()
        return cand if cand.is_dir() else None
    in_repo = (repo_root / "exp_elevator_h4c").resolve()
    if in_repo.is_dir():
        return in_repo
    upstream_ref = (repo_root.parent / "upstream_refs" / "h4c_c73b071" / "exp_elevator_h4c").resolve()
    if upstream_ref.is_dir():
        return upstream_ref
    return None


def verify_pinned_inputs(
    h4d_spec: dict[str, Any],
    repo_root: Path,
    h4c_dir: Path | None,
) -> dict[str, Any]:
    up = h4d_spec["upstream_pinning"]
    group_roots = {
        "exp_elevator_h4": repo_root / "exp_elevator_h4",
        "exp_elevator_h4b": repo_root / "exp_elevator_h4b",
        "exp_elevator_h4c": h4c_dir,
    }
    results: list[dict[str, Any]] = []
    all_pass = True
    checked_by_id: dict[str, dict[str, Any]] = {}

    for group_key, group_root in group_roots.items():
        grp = up[group_key]
        commit_sha = grp["pinned_commit_sha"]
        for entry in grp["files"]:
            repo_rel = entry["repo_rel_path"]
            prefix = f"{group_key}/"
            if not repo_rel.startswith(prefix):
                results.append({
                    "group": group_key,
                    "id": entry["id"],
                    "repo_rel_path": repo_rel,
                    "pass": False,
                    "error": f"repo_rel_path does not start with {prefix}",
                })
                all_pass = False
                continue

            sub_rel = repo_rel[len(prefix):]
            if group_root is None:
                results.append({
                    "group": group_key,
                    "pinned_commit_sha": commit_sha,
                    "id": entry["id"],
                    "repo_rel_path": repo_rel,
                    "resolved_path": None,
                    "pass": False,
                    "error": f"Upstream root for {group_key} not found (pass --h4c-dir)",
                })
                all_pass = False
                continue

            fpath = (group_root / sub_rel).resolve()
            if not fpath.is_file():
                results.append({
                    "group": group_key,
                    "pinned_commit_sha": commit_sha,
                    "id": entry["id"],
                    "repo_rel_path": repo_rel,
                    "resolved_path": str(fpath),
                    "pass": False,
                    "error": "File does not exist",
                })
                all_pass = False
                continue

            actual_bytes, actual_sha = sha256_and_size(fpath)
            expected_bytes = int(entry["bytes"])
            expected_sha = str(entry["sha256"]).lower()
            ok = (actual_bytes == expected_bytes) and (actual_sha == expected_sha)
            if not ok:
                all_pass = False
            rec = {
                "group": group_key,
                "pinned_commit_sha": commit_sha,
                "id": entry["id"],
                "repo_rel_path": repo_rel,
                "resolved_path": str(fpath),
                "expected_bytes": expected_bytes,
                "actual_bytes": actual_bytes,
                "expected_sha256": expected_sha,
                "actual_sha256": actual_sha,
                "pass": ok,
            }
            results.append(rec)
            checked_by_id[entry["id"]] = rec

    # Cross-check ring_material_group pinned hashes against verified upstream hashes
    rmg = h4d_spec["ring_material_group"]
    proto_rec = checked_by_id.get("coupling_ring", {})
    tex_rec = checked_by_id.get("h4c_coupling_ring_struct_B_1024", {})
    proto_pin_match = (
        proto_rec.get("pass", False)
        and rmg.get("pinned_prototype_sha256", "").lower() == proto_rec.get("actual_sha256", "")
    )
    tex_pin_match = (
        tex_rec.get("pass", False)
        and rmg.get("pinned_texture_sha256", "").lower() == tex_rec.get("actual_sha256", "")
    )
    if not (proto_pin_match and tex_pin_match):
        all_pass = False

    return {
        "pass": all_pass,
        "total_pinned_files": len(results),
        "verified_count": sum(1 for r in results if r["pass"]),
        "failed_count": sum(1 for r in results if not r["pass"]),
        "ring_material_group_hash_cross_check": {
            "prototype_sha256_matches_h4": proto_pin_match,
            "texture_sha256_matches_h4c": tex_pin_match,
        },
        "h4c_dir_resolved": str(h4c_dir) if h4c_dir is not None else None,
        "files": results,
    }


def verify_zero_binary_duplication(h4d_dir: Path) -> dict[str, Any]:
    assets_dir = h4d_dir / "assets"
    found_binaries: list[str] = []
    if assets_dir.exists():
        for p in sorted(assets_dir.rglob("*")):
            if p.is_file() and p.suffix.lower() in BINARY_ASSET_EXTS:
                found_binaries.append(str(p.relative_to(h4d_dir)))
    return {
        "pass": len(found_binaries) == 0,
        "scanned_dir": str(assets_dir),
        "assets_dir_exists": assets_dir.exists(),
        "duplicated_binary_count": len(found_binaries),
        "duplicated_binaries": found_binaries,
    }


def verify_forbidden_fault_map_isolation(h4d_spec: dict[str, Any]) -> dict[str, Any]:
    forbidden_list = h4d_spec.get("upstream_pinning", {}).get("forbidden_fault_maps", [])
    declared_in_denylist = any(FORBIDDEN_FAULT_MAP_BASENAME in str(x) for x in forbidden_list)

    active_hits: list[str] = []

    def walk(node: Any, path_str: str) -> None:
        if path_str == "upstream_pinning.forbidden_fault_maps":
            return
        if isinstance(node, dict):
            for k, v in node.items():
                child_path = f"{path_str}.{k}" if path_str else str(k)
                if FORBIDDEN_FAULT_MAP_BASENAME in str(k).lower():
                    active_hits.append(f"key:{child_path}")
                walk(v, child_path)
        elif isinstance(node, list):
            for idx, item in enumerate(node):
                walk(item, f"{path_str}[{idx}]")
        elif isinstance(node, str):
            if FORBIDDEN_FAULT_MAP_BASENAME in node.lower():
                active_hits.append(f"value:{path_str}={node}")

    walk(h4d_spec, "")
    passed = declared_in_denylist and (len(active_hits) == 0)
    return {
        "pass": passed,
        "forbidden_fault_map": FORBIDDEN_FAULT_MAP_BASENAME,
        "declared_in_forbidden_fault_maps": declared_in_denylist,
        "active_reference_count": len(active_hits),
        "active_references": active_hits,
    }


# =============================================================================
# 3. Per-Ring Metrics & Camera Evaluation
# =============================================================================

def evaluate_rings_for_camera(
    cam: dict[str, Any],
    t_sec: float,
    climber_y: float,
    h4b_spec: dict[str, Any],
    h4d_spec: dict[str, Any],
) -> dict[str, Any]:
    policy = h4d_spec["ring_material_group"]["auto_weight_policy"]
    r_outer = float(policy["ring_outer_radius_m"])
    prefetch_trig = float(policy["prefetch_trigger_frac"])
    ring_ys = [float(y) for y in h4d_spec["ten_segment_rings_reference"]["ring_y_world_m"]]
    aabb_min_local = h4d_spec["ten_segment_rings_reference"]["ring_local_aabb_min_m"]
    aabb_max_local = h4d_spec["ten_segment_rings_reference"]["ring_local_aabb_max_m"]

    eye = [float(v) for v in cam["position_world_m"]]
    target = [float(v) for v in cam["target_world_m"]]
    up = [float(v) for v in cam.get("up_world", [0.0, 1.0, 0.0])]
    vfov_deg = float(cam["vertical_fov_deg"])
    near_m = float(cam.get("near_m", 1.0))
    far_m = float(cam.get("far_m", 20000.0))

    aspect = 16.0 / 9.0
    basis = build_camera_basis(eye, target, up)
    proj = mat4_perspective(vfov_deg, aspect, near_m, far_m)
    view_proj = mat4_mul(proj, basis["view"])
    planes = extract_frustum_planes(view_proj)
    tan_half = math.tan((vfov_deg * DEG2RAD) * 0.5)

    cam_dist_climber = vec3_dist(eye, [0.0, climber_y, 0.0])
    local_shadow_w = compute_local_shadow_weight(cam_dist_climber, h4b_spec)

    rings: list[dict[str, Any]] = []
    max_diam_frac = 0.0
    active_count = 0
    in_frustum_count = 0
    center_vis_count = 0

    for idx, ry in enumerate(ring_ys):
        center = [0.0, ry, 0.0]
        dist_m = vec3_dist(eye, center)
        diam_frac_h = r_outer / (dist_m * tan_half)
        if diam_frac_h > max_diam_frac:
            max_diam_frac = diam_frac_h
        w = compute_ring_auto_weight(diam_frac_h, policy)
        if w > 0.0:
            active_count += 1
        w_min = [aabb_min_local[0], ry + aabb_min_local[1], aabb_min_local[2]]
        w_max = [aabb_max_local[0], ry + aabb_max_local[1], aabb_max_local[2]]
        in_f = is_aabb_in_frustum(planes, w_min, w_max)
        if in_f:
            in_frustum_count += 1
        pr720 = project_world_to_screen(center, basis, vfov_deg, near_m, far_m, 1280.0, 720.0)
        if pr720["visible"]:
            center_vis_count += 1
        if w >= 1.0 - 1e-9:
            regime = "close_full"
        elif w > 1e-9:
            regime = "mid_blend"
        else:
            regime = "far_off"

        rings.append({
            "ring_id": f"ring_{idx}",
            "y_world_m": ry,
            "dist_m": round(dist_m, 6),
            "diam_frac_h": round(diam_frac_h, 6),
            "proj_diam_720p_px": round(diam_frac_h * 720.0, 2),
            "proj_diam_1080p_px": round(diam_frac_h * 1080.0, 2),
            "ring_auto_weight": round(w, 6),
            "regime": regime,
            "prefetch_triggered": diam_frac_h >= prefetch_trig,
            "in_frustum_16x9": in_f,
            "center_visible_16x9": pr720["visible"],
            "center_screen_720p_px": [round(pr720["sx"], 2), round(pr720["sy"], 2)],
            "center_ndc_y": round(pr720["ndc_y"], 6),
        })

    return {
        "camera_id": cam["id"],
        "t_s": t_sec,
        "eye_world_m": [round(v, 6) for v in eye],
        "target_world_m": [round(v, 6) for v in target],
        "vertical_fov_deg": round(vfov_deg, 6),
        "climber_y_m": round(climber_y, 6),
        "cam_dist_to_climber_m": round(cam_dist_climber, 6),
        "local_shadow_weight": round(local_shadow_w, 6),
        "ce_d1_buggy_global_ring_weight": round(local_shadow_w, 6),
        "max_diam_frac_h": round(max_diam_frac, 6),
        "prefetch_triggered_any_ring": max_diam_frac >= prefetch_trig,
        "active_ring_count": active_count,
        "in_frustum_ring_count": in_frustum_count,
        "center_visible_ring_count": center_vis_count,
        "rings": rings,
    }


def check_node_math_parity(repo_root: Path, scale_evals: list[dict[str, Any]]) -> dict[str, Any]:
    node_bin = shutil.which("node")
    if not node_bin:
        return {"ran": False, "pass": True, "note": "node not found on PATH; skipped parity cross-check"}

    js_script = r"""
const fs = require("fs");
const M = require("./exp_elevator_h4b/web/js/elevator_h4b_math.js");
const spec = JSON.parse(fs.readFileSync("./exp_elevator_h4b/elevator_h4b_spec.json", "utf8"));
const trip = M.buildTripProfile(-28.0, 28.0);
const times = JSON.parse(process.argv[1]);
const out = {};
for (const t of times) {
  const te = trip.evaluate(t);
  const cam = M.evaluateScaleCamera(t, te, spec);
  out[String(t)] = {
    climber_y_m: te.y,
    eye_world_m: cam.eye,
    vertical_fov_deg: cam.vertical_fov_deg,
    cam_dist_to_climber_m: cam.camDistToClimber,
    local_shadow_weight: cam.localShadowWeight,
  };
}
process.stdout.write(JSON.stringify(out));
"""
    proc = subprocess.run(
        [node_bin, "-e", js_script, json.dumps(SCALE_AUDIT_TIMES_S)],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return {
            "ran": True,
            "pass": False,
            "error": proc.stderr.strip() or f"node exited with {proc.returncode}",
        }

    js_data = json.loads(proc.stdout)
    max_eye_err = 0.0
    max_fov_err = 0.0
    max_climber_err = 0.0
    max_shadow_err = 0.0

    for ev in scale_evals:
        ref = js_data[str(ev["t_s"])]
        for i in range(3):
            max_eye_err = max(max_eye_err, abs(ev["eye_world_m"][i] - ref["eye_world_m"][i]))
        max_fov_err = max(max_fov_err, abs(ev["vertical_fov_deg"] - ref["vertical_fov_deg"]))
        max_climber_err = max(max_climber_err, abs(ev["climber_y_m"] - ref["climber_y_m"]))
        max_shadow_err = max(max_shadow_err, abs(ev["local_shadow_weight"] - ref["local_shadow_weight"]))

    tol = 1e-4
    passed = (
        max_eye_err < tol
        and max_fov_err < tol
        and max_climber_err < tol
        and max_shadow_err < tol
    )
    return {
        "ran": True,
        "pass": passed,
        "tolerance": tol,
        "max_eye_err_m": round(max_eye_err, 8),
        "max_fov_err_deg": round(max_fov_err, 8),
        "max_climber_y_err_m": round(max_climber_err, 8),
        "max_local_shadow_weight_err": round(max_shadow_err, 8),
    }


def main() -> int:
    h4d_dir = Path(__file__).resolve().parents[1]
    repo_root = Path(__file__).resolve().parents[2]

    ap = argparse.ArgumentParser(description="Verify H4d pinned inputs, zero duplication, fault-map isolation, and per-ring RingAuto metrics.")
    ap.add_argument(
        "--h4c-dir",
        default=None,
        help="Optional path to exp_elevator_h4c (defaults to <repo_root>/exp_elevator_h4c or ../upstream_refs/h4c_c73b071/exp_elevator_h4c)",
    )
    ap.add_argument(
        "--spec",
        default=str(h4d_dir / "elevator_h4d_spec.json"),
        help="Path to elevator_h4d_spec.json",
    )
    ap.add_argument(
        "--output",
        default=str(h4d_dir / "deliverables" / "h4d_inputs_audit.json"),
        help="Path to output audit JSON",
    )
    args = ap.parse_args()

    spec_path = Path(args.spec).expanduser().resolve()
    out_path = Path(args.output).expanduser().resolve()
    h4b_spec_path = (repo_root / "exp_elevator_h4b" / "elevator_h4b_spec.json").resolve()
    h4c_dir = resolve_h4c_dir(repo_root, args.h4c_dir)

    h4d_spec = json.loads(spec_path.read_text(encoding="utf-8"))
    h4b_spec = json.loads(h4b_spec_path.read_text(encoding="utf-8"))

    # 1. Verify pinned upstream inputs
    pinned_audit = verify_pinned_inputs(h4d_spec, repo_root, h4c_dir)

    # 2. Verify zero duplicated binaries under exp_elevator_h4d/assets/
    dup_audit = verify_zero_binary_duplication(h4d_dir)

    # 3. Verify forbidden fault map is not referenced as an active asset
    fault_map_audit = verify_forbidden_fault_map_isolation(h4d_spec)

    # 4. Evaluate per-ring weights across all required cameras and timestamps
    scale_evals: list[dict[str, Any]] = []
    for t_s in SCALE_AUDIT_TIMES_S:
        climber_y = eval_baseline_trip_y(t_s, h4b_spec)
        cam = eval_scale_camera(t_s, h4b_spec)
        scale_evals.append(evaluate_rings_for_camera(cam, t_s, climber_y, h4b_spec, h4d_spec))

    climber_y_48 = eval_baseline_trip_y(4.8, h4b_spec)
    diag_cam = h4b_spec["cameras"]["presets"]["cam_diag_closeup"]
    diag_eval = evaluate_rings_for_camera(diag_cam, 4.8, climber_y_48, h4b_spec, h4d_spec)

    multi_cam = h4d_spec["cameras_extra"]["cam_multiring_oblique"]
    multi_eval = evaluate_rings_for_camera(multi_cam, 4.8, climber_y_48, h4b_spec, h4d_spec)

    # Compute screen separation between ring_0 top-front outer rim and ring_1 bottom center on cam_multiring_oblique
    m_eye = [float(v) for v in multi_cam["position_world_m"]]
    m_tgt = [float(v) for v in multi_cam["target_world_m"]]
    m_up = [float(v) for v in multi_cam.get("up_world", [0.0, 1.0, 0.0])]
    m_fov = float(multi_cam["vertical_fov_deg"])
    m_basis = build_camera_basis(m_eye, m_tgt, m_up)
    m_rad_xz = math.hypot(m_eye[0], m_eye[2])
    m_dir_x, m_dir_z = m_eye[0] / m_rad_xz, m_eye[2] / m_rad_xz
    p_r0_top_front = project_world_to_screen([m_dir_x * 12.4, 3.4, m_dir_z * 12.4], m_basis, m_fov, 1.0, 20000.0, 1280.0, 720.0)
    p_r1_bot_center = project_world_to_screen([0.0, 44.6, 0.0], m_basis, m_fov, 1.0, 20000.0, 1280.0, 720.0)
    multi_ring0_ring1_gap_px = round(p_r0_top_front["sy"] - p_r1_bot_center["sy"], 2)

    # Index scale evaluations by timestamp for policy assertions
    by_t = {ev["t_s"]: ev for ev in scale_evals}

    r0_m = multi_eval["rings"][0]
    r1_m = multi_eval["rings"][1]
    far_rings_m = multi_eval["rings"][2:]
    far_rings_2_to_5 = multi_eval["rings"][2:6]

    policy_checks = {
        "far_overview_t0p5_zero_prefetch_zero_weight": (
            (not by_t[0.5]["prefetch_triggered_any_ring"])
            and by_t[0.5]["active_ring_count"] == 0
        ),
        "glide_t2p5_prefetch_triggered_before_activation": (
            by_t[2.5]["prefetch_triggered_any_ring"]
            and by_t[2.5]["active_ring_count"] == 0
        ),
        "mid_t2p9_decoupled_from_local_shadow": (
            by_t[2.9]["local_shadow_weight"] > 0.90
            and by_t[2.9]["active_ring_count"] == 0
        ),
        "transition_t3p2_ring0_smooth_intermediate": (
            0.0 < by_t[3.2]["rings"][0]["ring_auto_weight"] < 1.0
        ),
        "closeup_t4p6_t4p8_t5p6_ring0_full_weight_in_frustum": all(
            by_t[ts]["rings"][0]["ring_auto_weight"] == 1.0 and by_t[ts]["rings"][0]["in_frustum_16x9"]
            for ts in (4.6, 4.8, 5.6)
        ),
        "arrived_hold_t9p2_t9p6_deterministic_parity": (
            [r["ring_auto_weight"] for r in by_t[9.2]["rings"]]
            == [r["ring_auto_weight"] for r in by_t[9.6]["rings"]]
        ),
        "diag_closeup_t4p8_ring0_full_weight_visible": (
            diag_eval["rings"][0]["ring_auto_weight"] == 1.0
            and diag_eval["rings"][0]["in_frustum_16x9"]
            and diag_eval["rings"][0]["center_visible_16x9"]
        ),
        "multiring_oblique_ring0_close_full_visible": (
            r0_m["ring_auto_weight"] == 1.0
            and r0_m["in_frustum_16x9"]
            and r0_m["center_visible_16x9"]
        ),
        "multiring_oblique_ring1_intermediate_visible": (
            (0.0 < r1_m["ring_auto_weight"] < 1.0)
            and r1_m["in_frustum_16x9"]
            and r1_m["center_visible_16x9"]
        ),
        "multiring_oblique_ring2_to_ring5_far_zero_visible": all(
            (r["ring_auto_weight"] == 0.0) and r["in_frustum_16x9"] and r["center_visible_16x9"]
            for r in far_rings_2_to_5
        ),
        "multiring_oblique_all_far_ring2_to_ring8_zero_weight": all(
            r["ring_auto_weight"] == 0.0 for r in far_rings_m
        ),
        "multiring_oblique_non_overlapping_ring0_ring1_gap": multi_ring0_ring1_gap_px > 20.0,
        "multiring_oblique_catches_ce_d1_climber_coupling": (
            multi_eval["local_shadow_weight"] == 1.0
            and all(r["ring_auto_weight"] == 0.0 for r in far_rings_2_to_5)
        ),
    }
    policy_pass = all(policy_checks.values())

    # 5. Cross-check math parity with H4b JS module via Node
    parity_audit = check_node_math_parity(repo_root, scale_evals)

    overall_pass = (
        pinned_audit["pass"]
        and dup_audit["pass"]
        and fault_map_audit["pass"]
        and policy_pass
        and parity_audit["pass"]
    )

    audit = {
        "schema_version": "1.0.0",
        "experiment_id": h4d_spec["experiment_id"],
        "task_id": h4d_spec["task_id"],
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "overall_pass": overall_pass,
        "checks_summary": {
            "pinned_inputs_integrity": pinned_audit["pass"],
            "zero_binary_duplication": dup_audit["pass"],
            "forbidden_fault_map_isolation": fault_map_audit["pass"],
            "ring_auto_and_camera_policy": policy_pass,
            "node_h4b_math_parity": parity_audit["pass"],
        },
        "pinned_inputs_integrity": pinned_audit,
        "zero_binary_duplication": dup_audit,
        "forbidden_fault_map_isolation": fault_map_audit,
        "node_h4b_math_parity": parity_audit,
        "ring_auto_policy_checks": policy_checks,
        "evaluations": {
            "cam_scale_tracking_10s": scale_evals,
            "cam_diag_closeup_t4p8": diag_eval,
            "cam_multiring_oblique": {
                **multi_eval,
                "ring0_top_front_to_ring1_bot_center_gap_720p_px": multi_ring0_ring1_gap_px,
                "camera_radial_xz_clearance_m": round(m_rad_xz, 4),
            },
        },
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Concise CLI report
    print(f"[H4d Input Audit] overall_pass={overall_pass}")
    print(
        f"  pinned_inputs: {pinned_audit['verified_count']}/{pinned_audit['total_pinned_files']} OK "
        f"(h4c_dir={pinned_audit['h4c_dir_resolved']})"
    )
    print(f"  zero_binary_duplication: pass={dup_audit['pass']} (found={dup_audit['duplicated_binary_count']})")
    print(
        f"  forbidden_fault_map_isolation: pass={fault_map_audit['pass']} "
        f"(declared={fault_map_audit['declared_in_forbidden_fault_maps']}, active_refs={fault_map_audit['active_reference_count']})"
    )
    print(f"  ring_auto_and_camera_policy: pass={policy_pass} ({sum(policy_checks.values())}/{len(policy_checks)} OK)")
    print(f"  node_h4b_math_parity: pass={parity_audit['pass']} (ran={parity_audit['ran']})")
    print(f"  cam_multiring_oblique (eye={multi_eval['eye_world_m']}, tgt={multi_eval['target_world_m']}, fov={multi_eval['vertical_fov_deg']} deg, gap01={multi_ring0_ring1_gap_px}px):")
    for r in multi_eval["rings"]:
        print(
            f"    {r['ring_id']} (y={r['y_world_m']:5.1f}m): dist={r['dist_m']:6.2f}m "
            f"diamFracH={r['diam_frac_h']:.4f} ({r['proj_diam_720p_px']:5.1f}px@720p / {r['proj_diam_1080p_px']:6.1f}px@1080p) "
            f"w={r['ring_auto_weight']:.4f} [{r['regime']:10s}] inF={r['in_frustum_16x9']} vis={r['center_visible_16x9']} sy={r['center_screen_720p_px'][1]:5.1f}"
        )
    print(f"  audit_json={out_path}")

    return 0 if overall_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
