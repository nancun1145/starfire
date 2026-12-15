#!/usr/bin/env python3
"""
Starfire Experiment H5b — Upstream Input Integrity, Zero-Duplication, Fault-Map Isolation,
and Float64 3-Tier Camera & Kinematics Auditor.

Verifies:
  1. Exact byte size and SHA-256 of EVERY pinned upstream file in h5b_orbit_player_spec.json
     across ALL 5 upstreams: exp_elevator_h4, exp_elevator_h4b, exp_elevator_h4c,
     exp_elevator_h4d, and exp_elevator_h5.
  2. Exact progressive loading stage byte totals (Stage 1 Global = 141,356 B & 0 GLBs,
     Stage 2 Approach = 4,738,477 B, Stage 3 Local = 3,117,820 B, Stage 3 RingAuto Lazy = 322,516 B).
  3. ZERO duplicated upstream binary files under exp_elevator_h5b/.
  4. Forbidden fault map coupling_ring_fail_climber_shadow_1024.png is blocked by web/serve.py,
     explicitly denylisted, and NEVER referenced as an active asset.
  5. Exact float64 camera & geometry math across all 3 tiers:
       - Tier 1 Global (demo_t = 0.0..2.8 s): equatorial_l0 basis, vertical +Y tether alignment, orbital push-in.
       - Tier 2 Approach (demo_t = 2.8..5.2 s): confirms eye_end = [351, 455, 764] (ignoring legacy 440.5 m
         advice), physical R_eq = 6,378 km @ h = 842 km (d/R = 1.1320163, physical horizon half-angle 62.0528 deg /
         dip 27.9472 deg), 720p horizon apex continuity, and 1.30 m tether 1-px distance (1,241 m).
       - Tier 3 Local (demo_t = 5.2..14.2 s -> local_t = 1.0..10.0 s): confirms demo_t = 9.4 s (local_t = 5.2 s)
         is H5 offline reel end & UNDOCKED (y = +3.6129 m, cruise) vs demo_t = 13.4..14.2 s (local_t = 9.2..10.0 s)
         is DOCKED HOLD (y = +28.0 m, v = 0, brakes clamped), plus Node parity check against elevator_h4b_math.js.

Writes deliverables/h5b_inputs_audit.json and exits 0 ONLY when overall_pass == true.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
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
BINARY_ASSET_EXTS = {".glb", ".gltf", ".png", ".webp", ".jpg", ".jpeg", ".mp4"}
NEVER_ALLOWED_H5B_EXTS = {".glb", ".gltf", ".webp"}


# =============================================================================
# 1. Float64 Vector, Projection, Trajectory & H4b Kinematics Math
# =============================================================================

def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def smoothstep01(t: float) -> float:
    x = clamp(t, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def quintic_step(u: float) -> float:
    x = clamp(u, 0.0, 1.0)
    return x * x * x * (10.0 + x * (-15.0 + 6.0 * x))


def quintic_step_integral(u: float) -> float:
    x = clamp(u, 0.0, 1.0)
    x4 = x * x * x * x
    return x4 * (2.5 + x * (-3.0 + x))


def lerp(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def lerp_vec(a: list[float], b: list[float], u: float) -> list[float]:
    return [lerp(float(x), float(y), u) for x, y in zip(a, b)]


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
    return vec3_len(vec3_sub(a, b))


def build_camera_basis(eye: list[float], target: list[float], up_hint: list[float]) -> dict[str, list[float]]:
    fwd = vec3_normalize(vec3_sub(target, eye))
    right = vec3_normalize(vec3_cross(fwd, up_hint))
    up_ortho = vec3_normalize(vec3_cross(right, fwd))
    return {"eye": eye, "target": target, "forward": fwd, "right": right, "up_ortho": up_ortho}


def project_point_720p(
    pt: list[float],
    basis: dict[str, list[float]],
    vfov_deg: float,
    width: float = 1280.0,
    height: float = 720.0,
) -> dict[str, float]:
    rel = vec3_sub(pt, basis["eye"])
    depth = vec3_dot(rel, basis["forward"])
    tan_h = math.tan(vfov_deg * DEG2RAD * 0.5)
    aspect = width / height
    ndc_x = vec3_dot(rel, basis["right"]) / (depth * tan_h * aspect)
    ndc_y = vec3_dot(rel, basis["up_ortho"]) / (depth * tan_h)
    return {
        "depth": depth,
        "ndc_x": ndc_x,
        "ndc_y": ndc_y,
        "sx": (ndc_x * 0.5 + 0.5) * width,
        "sy": (0.5 - ndc_y * 0.5) * height,
    }


def compute_horizon_apex_y_px(
    eye: list[float],
    target: list[float],
    up_hint: list[float],
    vfov_deg: float,
    planet_center: list[float],
    planet_radius: float,
    height: float = 720.0,
) -> dict[str, float]:
    basis = build_camera_basis(eye, target, up_hint)
    to_pc = vec3_sub(planet_center, eye)
    d_pc = vec3_len(to_pc)
    to_pc_unit = [v / d_pc for v in to_pc]
    d_over_r = d_pc / planet_radius
    horizon_half_rad = math.asin(clamp(1.0 / d_over_r, -1.0, 1.0))
    horizon_half_deg = horizon_half_rad / DEG2RAD
    horizon_dip_deg = 90.0 - horizon_half_deg
    cos_h = math.cos(horizon_half_rad)
    tan_h = math.tan(vfov_deg * DEG2RAD * 0.5)

    # Exact center-column (x_ndc = 0) tangent ray solving dot(ray, to_pc_unit) = cos(horizon_half)
    lo, hi = -2.0, 2.0
    for _ in range(90):
        mid = 0.5 * (lo + hi)
        ray = vec3_normalize([
            basis["forward"][i] + mid * tan_h * basis["up_ortho"][i]
            for i in range(3)
        ])
        if vec3_dot(ray, to_pc_unit) > cos_h:
            lo = mid
        else:
            hi = mid
    y_ndc_apex = 0.5 * (lo + hi)
    sy_apex = (0.5 - 0.5 * y_ndc_apex) * height
    return {
        "d_to_planet_center": d_pc,
        "d_over_R": d_over_r,
        "horizon_half_angle_deg": horizon_half_deg,
        "horizon_dip_angle_deg": horizon_dip_deg,
        "apex_y_ndc": y_ndc_apex,
        "apex_y_px_720p": sy_apex,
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


def eval_h4b_trip(t_sec: float, h4b_spec: dict[str, Any]) -> dict[str, Any]:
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

    br_rel_0, br_rel_1 = [float(x) for x in bt["profile"]["brake_release_window_s"]]
    br_eng_0, br_eng_1 = [float(x) for x in bt["profile"]["brake_engage_window_s"]]

    t = clamp(t_sec, 0.0, duration_s)
    if t <= t_start:
        y = y0
        v = 0.0
        phase = "start_hold"
    elif t < t_accel_end:
        u = (t - t_start) / accel_dur
        y = y0 + v_cruise * accel_dur * quintic_step_integral(u)
        v = v_cruise * quintic_step(u)
        phase = "accel"
    elif t <= t_decel_start:
        y = y0 + d_accel_end + v_cruise * (t - t_accel_end)
        v = v_cruise
        phase = "cruise"
    elif t < t_stop:
        u = (t - t_decel_start) / decel_dur
        y = y0 + d_cruise_end + v_cruise * decel_dur * (u - quintic_step_integral(u))
        v = v_cruise * (1.0 - quintic_step(u))
        phase = "decel"
    else:
        y = y1
        v = 0.0
        phase = "arrived_hold"

    if t <= br_rel_0:
        brake_clamp = 1.0
    elif t < br_rel_1:
        brake_clamp = 1.0 - quintic_step((t - br_rel_0) / max(EPS, br_rel_1 - br_rel_0))
    elif t <= br_eng_0:
        brake_clamp = 0.0
    elif t < br_eng_1:
        brake_clamp = quintic_step((t - br_eng_0) / max(EPS, br_eng_1 - br_eng_0))
    else:
        brake_clamp = 1.0

    return {
        "local_t_s": round(t, 6),
        "climber_y_m": y,
        "velocity_m_s": v,
        "progress": (y - y0) / delta_y,
        "phase": phase,
        "brake_clamp": brake_clamp,
        "is_docked": (phase == "arrived_hold") and (abs(y - y1) < 1e-6) and (abs(v) < 1e-6) and (brake_clamp >= 1.0 - 1e-6),
    }


def eval_h4b_scale_camera(t_sec: float, h4b_spec: dict[str, Any]) -> dict[str, Any]:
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
        "eye": eye,
        "target": target,
        "vertical_fov_deg": fov_deg,
        "radius_xz_m": radius_xz,
        "azimuth_deg": phi_rad / DEG2RAD,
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


def compute_ring_auto_weight(diam_frac_h: float, fade_start: float, fade_full: float) -> float:
    if diam_frac_h <= fade_start:
        return 0.0
    if diam_frac_h >= fade_full:
        return 1.0
    return quintic_step((diam_frac_h - fade_start) / max(EPS, fade_full - fade_start))


# =============================================================================
# 2. Path Auto-Discovery (Matches web/serve.py)
# =============================================================================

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


def resolve_h5_dir(repo_root: Path, cli_h5_dir: str | None) -> Path | None:
    if cli_h5_dir:
        cand = Path(cli_h5_dir).expanduser().resolve()
        return cand if cand.is_dir() else None
    in_repo = (repo_root / "exp_elevator_h5").resolve()
    if in_repo.is_dir():
        return in_repo
    upstream_ref = (repo_root.parent / "upstream_refs" / "h5_f2287c4" / "exp_elevator_h5").resolve()
    if upstream_ref.is_dir():
        return upstream_ref
    return None


def sha256_and_size(path: Path) -> tuple[int, str]:
    data = path.read_bytes()
    return len(data), hashlib.sha256(data).hexdigest()


# =============================================================================
# 3. Upstream Pinning, Progressive Stages, Zero Duplication & Fault-Map Audits
# =============================================================================

def verify_pinned_inputs(
    spec: dict[str, Any],
    repo_root: Path,
    h4c_dir: Path | None,
    h5_dir: Path | None,
) -> dict[str, Any]:
    up = spec["pinned_upstream_inputs"]
    group_roots = {
        "exp_elevator_h4": (repo_root / "exp_elevator_h4").resolve(),
        "exp_elevator_h4b": (repo_root / "exp_elevator_h4b").resolve(),
        "exp_elevator_h4c": h4c_dir,
        "exp_elevator_h4d": (repo_root / "exp_elevator_h4d").resolve(),
        "exp_elevator_h5": h5_dir,
    }

    results: list[dict[str, Any]] = []
    per_group_counts: dict[str, dict[str, int]] = {}
    verified_by_rel: dict[str, dict[str, Any]] = {}
    all_pass = True

    for group_key, group_root in group_roots.items():
        grp = up[group_key]
        commit_sha = grp["pinned_commit_sha"]
        g_ok = 0
        g_total = 0
        for entry in grp["files"]:
            g_total += 1
            repo_rel = entry["repo_rel_path"]
            prefix = f"{group_key}/"
            if not repo_rel.startswith(prefix):
                results.append({
                    "group": group_key,
                    "pinned_commit_sha": commit_sha,
                    "id": entry["id"],
                    "repo_rel_path": repo_rel,
                    "pass": False,
                    "error": f"repo_rel_path does not start with {prefix}",
                })
                all_pass = False
                continue

            sub_rel = repo_rel[len(prefix):]
            if group_root is None or not group_root.is_dir():
                results.append({
                    "group": group_key,
                    "pinned_commit_sha": commit_sha,
                    "id": entry["id"],
                    "repo_rel_path": repo_rel,
                    "resolved_path": None,
                    "pass": False,
                    "error": f"Upstream directory for {group_key} not found",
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
            if ok:
                g_ok += 1
            else:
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
            verified_by_rel[repo_rel] = rec

        per_group_counts[group_key] = {"verified": g_ok, "total": g_total, "pass": g_ok == g_total}

    # Verify progressive loading stage totals against verified pinned files
    stages_spec = spec["progressive_loading_stages"]
    stage_checks: dict[str, Any] = {}
    stages_all_pass = True
    for stage_key, stage_cfg in stages_spec.items():
        rels = stage_cfg["repo_rel_paths"]
        declared_total = int(stage_cfg["total_bytes"])
        declared_glbs = int(stage_cfg["glb_count"])
        computed_total = 0
        computed_glbs = 0
        missing_in_pins: list[str] = []
        for rel in rels:
            rec = verified_by_rel.get(rel)
            if rec is None or not rec["pass"]:
                missing_in_pins.append(rel)
            else:
                computed_total += int(rec["actual_bytes"])
            if rel.lower().endswith(".glb"):
                computed_glbs += 1
        s_ok = (
            len(missing_in_pins) == 0
            and computed_total == declared_total
            and computed_glbs == declared_glbs
        )
        if stage_key == "stage_tier1_global" and computed_glbs != 0:
            s_ok = False
        if not s_ok:
            stages_all_pass = False
        stage_checks[stage_key] = {
            "declared_total_bytes": declared_total,
            "computed_total_bytes": computed_total,
            "declared_glb_count": declared_glbs,
            "computed_glb_count": computed_glbs,
            "missing_or_failed_pins": missing_in_pins,
            "pass": s_ok,
        }

    if not stages_all_pass:
        all_pass = False

    return {
        "pass": all_pass,
        "total_pinned_files": len(results),
        "verified_count": sum(1 for r in results if r["pass"]),
        "failed_count": sum(1 for r in results if not r["pass"]),
        "per_group": per_group_counts,
        "resolved_dirs": {
            k: (str(v) if v is not None else None) for k, v in group_roots.items()
        },
        "progressive_loading_stage_audit": {
            "pass": stages_all_pass,
            "stages": stage_checks,
        },
        "files": results,
    }


def verify_zero_duplicated_upstream_binaries(
    h5b_dir: Path,
    pinned_files: list[dict[str, Any]],
) -> dict[str, Any]:
    upstream_binary_hashes = {
        str(r["actual_sha256"]).lower()
        for r in pinned_files
        if r.get("pass") and Path(r["repo_rel_path"]).suffix.lower() in BINARY_ASSET_EXTS
    }
    upstream_binary_names = {
        Path(r["repo_rel_path"]).name.lower()
        for r in pinned_files
        if Path(r["repo_rel_path"]).suffix.lower() in BINARY_ASSET_EXTS
    }
    upstream_binary_names.add(FORBIDDEN_FAULT_MAP_BASENAME.lower())

    violations: list[dict[str, str]] = []
    scanned_count = 0

    for p in sorted(h5b_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(h5b_dir)
        rel_str = str(rel)
        parts = rel.parts
        ext = p.suffix.lower()
        scanned_count += 1

        # 1. Never allow binary assets in assets/ or web/
        if parts and parts[0] in ("assets", "web") and ext in BINARY_ASSET_EXTS:
            violations.append({"path": rel_str, "reason": f"binary asset inside {parts[0]}/"})
            continue

        # 2. Never allow copied .glb/.gltf/.webp anywhere under exp_elevator_h5b/
        if ext in NEVER_ALLOWED_H5B_EXTS:
            violations.append({"path": rel_str, "reason": f"duplicated upstream extension {ext}"})
            continue

        # 3. Check if any binary file anywhere in exp_elevator_h5b/ duplicates a pinned upstream binary name or SHA-256
        if ext in BINARY_ASSET_EXTS:
            if p.name.lower() in upstream_binary_names:
                violations.append({"path": rel_str, "reason": f"matches pinned/forbidden upstream filename {p.name}"})
                continue
            _, fsha = sha256_and_size(p)
            if fsha in upstream_binary_hashes:
                violations.append({"path": rel_str, "reason": f"matches pinned upstream binary sha256 {fsha}"})

    return {
        "pass": len(violations) == 0,
        "scanned_dir": str(h5b_dir),
        "scanned_file_count": scanned_count,
        "duplicated_upstream_binary_count": len(violations),
        "violations": violations,
    }


def verify_fault_map_isolation_and_server_guard(
    spec: dict[str, Any],
    h5b_dir: Path,
) -> dict[str, Any]:
    top_forbidden = spec.get("pinned_upstream_inputs", {}).get("forbidden_fault_maps", [])
    h4c_forbidden = spec.get("pinned_upstream_inputs", {}).get("exp_elevator_h4c", {}).get("forbidden_fault_maps", [])
    declared_in_denylist = (
        any(FORBIDDEN_FAULT_MAP_BASENAME in str(x) for x in top_forbidden)
        and any(FORBIDDEN_FAULT_MAP_BASENAME in str(x) for x in h4c_forbidden)
    )

    allowed_denylist_paths = {
        "pinned_upstream_inputs.forbidden_fault_maps",
        "pinned_upstream_inputs.exp_elevator_h4c.forbidden_fault_maps",
    }
    active_hits: list[str] = []

    def walk(node: Any, path_str: str) -> None:
        if path_str in allowed_denylist_paths:
            return
        if isinstance(node, dict):
            for k, v in node.items():
                child = f"{path_str}.{k}" if path_str else str(k)
                if FORBIDDEN_FAULT_MAP_BASENAME in str(k).lower():
                    active_hits.append(f"key:{child}")
                walk(v, child)
        elif isinstance(node, list):
            for idx, item in enumerate(node):
                walk(item, f"{path_str}[{idx}]")
        elif isinstance(node, str):
            if FORBIDDEN_FAULT_MAP_BASENAME in node.lower():
                active_hits.append(f"value:{path_str}={node}")

    walk(spec, "")

    # Load web/serve.py and directly test its forbidden fault-map predicate
    serve_path = h5b_dir / "web" / "serve.py"
    serve_guard_ok = False
    serve_guard_details: dict[str, Any] = {"serve_py_exists": serve_path.is_file()}
    if serve_path.is_file():
        mod_spec = importlib.util.spec_from_file_location("h5b_serve_mod", str(serve_path))
        if mod_spec and mod_spec.loader:
            prev_no_pyc = sys.dont_write_bytecode
            sys.dont_write_bytecode = True
            try:
                mod = importlib.util.module_from_spec(mod_spec)
                mod_spec.loader.exec_module(mod)
            finally:
                sys.dont_write_bytecode = prev_no_pyc
            fn = getattr(mod, "is_forbidden_fault_map_path", None)
            if callable(fn):
                blocked_probes = [
                    "/exp_elevator_h4c/assets/baked/coupling_ring_fail_climber_shadow_1024.png",
                    "/exp_elevator_h4c/assets/baked/coupling_ring_fail_climber_shadow_1024.png?delay_ms=200",
                    "/exp_elevator_h4c/assets/baked/coupling_ring_fail%5Fclimber%5Fshadow%5F1024.png",
                    "/exp_elevator_h4c/assets/baked/coupling_ring_fail%255Fclimber_shadow_1024.png",
                ]
                allowed_probes = [
                    "/exp_elevator_h4c/assets/baked/coupling_ring_struct_B_1024.png",
                    "/exp_elevator_h4c/assets/baked/coupling_ring_struct_B_1024.png?delay_ms=200",
                ]
                blocked_results = {p: bool(fn(p)) for p in blocked_probes}
                allowed_results = {p: (not bool(fn(p))) for p in allowed_probes}
                serve_guard_ok = all(blocked_results.values()) and all(allowed_results.values())
                serve_guard_details["blocked_probes_all_true"] = all(blocked_results.values())
                serve_guard_details["allowed_probes_all_false"] = all(allowed_results.values())

    passed = declared_in_denylist and (len(active_hits) == 0) and serve_guard_ok
    return {
        "pass": passed,
        "forbidden_fault_map": FORBIDDEN_FAULT_MAP_BASENAME,
        "declared_in_denylist": declared_in_denylist,
        "active_reference_count": len(active_hits),
        "active_references": active_hits,
        "serve_py_guard": serve_guard_details,
    }


# =============================================================================
# 4. Float64 Camera Math & Timeline Audit Across Tier 1 / Tier 2 / Tier 3
# =============================================================================

def audit_tier1_global(spec: dict[str, Any]) -> dict[str, Any]:
    t1 = spec["tiers_and_cameras"]["tier1_global"]
    phys = spec["scale_separation"]["test_physical_layout"]
    t0, t1_end = [float(x) for x in t1["demo_t_range_s"]]
    c0 = t1["camera_start_rp"]
    c1 = t1["camera_end_rp"]
    pc = [float(x) for x in t1["planet_center_rp"]]
    r_p = float(t1["planet_radius_rp"])

    # Basis orthogonality check (equatorial_l0)
    spin = vec3_normalize([float(x) for x in phys["spin_axis_unit_sf"]])
    anchor = [0.0, 1.0, 0.0]
    eq_dot = vec3_dot(anchor, spin)
    p_x = vec3_normalize(vec3_cross(spin, anchor))
    p_z = anchor
    det_basis = vec3_dot(p_x, vec3_cross(spin, p_z))

    # Node altitudes in R_eq
    r_eq_km = float(phys["planet_equatorial_radius_km"])
    y_leo_calc = float(phys["node_leo_transfer_01_altitude_km"]) / r_eq_km
    y_geo_calc = float(phys["hub_geo_01_altitude_km"]) / r_eq_km
    y_cw_calc = float(phys["cw_schematic_01_altitude_km"]) / r_eq_km
    node_ratios_match = (
        abs(y_leo_calc - float(phys["node_leo_transfer_01_y_rp"])) < 1e-12
        and abs(y_geo_calc - float(phys["hub_geo_01_y_rp"])) < 1e-12
        and abs(y_cw_calc - float(phys["cw_schematic_01_y_rp"])) < 1e-12
    )

    # Evaluate trajectory at start, mid, end matching H5 build_and_render_h5.py Segment 1
    az0 = math.atan2(float(c0["pos"][0]), float(c0["pos"][2]))
    az1 = math.atan2(float(c1["pos"][0]), float(c1["pos"][2]))
    r0 = math.hypot(float(c0["pos"][0]), float(c0["pos"][2]))
    r1 = math.hypot(float(c1["pos"][0]), float(c1["pos"][2]))

    samples: list[dict[str, Any]] = []
    max_tether_x_err_px = 0.0
    for demo_t in (t0, 0.5 * (t0 + t1_end), t1_end):
        u = smoothstep01((demo_t - t0) / max(EPS, t1_end - t0))
        r_xz = math.exp(lerp(math.log(r0), math.log(r1), u))
        az = lerp(az0, az1, u)
        eye_y = lerp(float(c0["pos"][1]), float(c1["pos"][1]), u)
        pos = [r_xz * math.sin(az), eye_y, r_xz * math.cos(az)]
        tgt = lerp_vec([float(x) for x in c0["tgt"]], [float(x) for x in c1["tgt"]], u)
        fov = lerp(float(c0["fov_v_deg"]), float(c1["fov_v_deg"]), u)
        basis = build_camera_basis(pos, tgt, [0.0, 1.0, 0.0])
        # Check tether anchor [0,0,0] and LEO [0,y_leo,0] project onto x = 640.0 px (ndc_x = 0)
        p_anc = project_point_720p([0.0, 0.0, 0.0], basis, fov)
        p_leo = project_point_720p([0.0, y_leo_calc, 0.0], basis, fov)
        max_tether_x_err_px = max(max_tether_x_err_px, abs(p_anc["sx"] - 640.0), abs(p_leo["sx"] - 640.0))
        d_pc = vec3_dist(pos, pc)
        h_half_deg = math.asin(r_p / d_pc) / DEG2RAD
        samples.append({
            "demo_t_s": round(demo_t, 4),
            "u_smoothstep": round(u, 6),
            "pos_rp": [round(v, 6) for v in pos],
            "tgt_rp": [round(v, 6) for v in tgt],
            "fov_v_deg": round(fov, 4),
            "radius_xz_rp": round(r_xz, 6),
            "azimuth_deg": round(az / DEG2RAD, 4),
            "dist_to_planet_center_rp": round(d_pc, 6),
            "horizon_half_angle_deg": round(h_half_deg, 4),
            "anchor_screen_720p_px": [round(p_anc["sx"], 3), round(p_anc["sy"], 3)],
            "leo_screen_720p_px": [round(p_leo["sx"], 3), round(p_leo["sy"], 3)],
        })

    start_err = vec3_dist(samples[0]["pos_rp"], [float(x) for x in c0["pos"]])
    end_err = vec3_dist(samples[-1]["pos_rp"], [float(x) for x in c1["pos"]])
    checks = {
        "time_range_0p0_to_2p8": (abs(t0 - 0.0) < 1e-9 and abs(t1_end - 2.8) < 1e-9),
        "equator_spin_orthogonality_zero": abs(eq_dot) < 1e-12,
        "equatorial_basis_right_handed": abs(det_basis - 1.0) < 1e-12,
        "physical_node_y_rp_ratios_exact": node_ratios_match,
        "start_pose_exact": start_err < 1e-5,
        "end_pose_exact": end_err < 1e-5,
        "radial_tether_centered_x640": max_tether_x_err_px < 1e-4,
    }
    return {
        "pass": all(checks.values()),
        "checks": checks,
        "equator_spin_dot": eq_dot,
        "equatorial_basis_det": round(det_basis, 12),
        "max_tether_x_err_px_720p": round(max_tether_x_err_px, 8),
        "samples": samples,
    }


def audit_tier2_approach(spec: dict[str, Any]) -> dict[str, Any]:
    t2 = spec["tiers_and_cameras"]["tier2_approach"]
    t_start, t_end = [float(x) for x in t2["demo_t_range_s"]]
    c_start = t2["camera_start_m"]
    c_key = t2["camera_key_m"]
    c_end = t2["camera_end_m"]
    pc = [float(x) for x in t2["planet_center_m"]]
    r_eq_m = float(t2["planet_radius_m"])
    h_leo_m = abs(pc[1]) - r_eq_m

    # Nominal physical LEO d/R and horizon angles
    nominal_d_over_r = abs(pc[1]) / r_eq_m
    nominal_horizon_half_deg = math.asin(1.0 / nominal_d_over_r) / DEG2RAD
    nominal_horizon_dip_deg = 90.0 - nominal_horizon_half_deg

    # Evaluate exact H5 Segment 2 formula at start, key, 1-px threshold, and end
    az_rad = float(c_start["azimuth_deg"]) * DEG2RAD
    pitch_abs_rad = abs(float(c_start["pitch_deg"])) * DEG2RAD
    fov = float(c_start["fov_v_deg"])
    tgt = [float(x) for x in c_start["tgt"]]
    tan_h = math.tan(fov * DEG2RAD * 0.5)

    def eval_at_radius(r_xz: float) -> dict[str, Any]:
        eye_y = tgt[1] + r_xz * math.tan(pitch_abs_rad)
        pos = [r_xz * math.sin(az_rad), eye_y, r_xz * math.cos(az_rad)]
        hor = compute_horizon_apex_y_px(pos, tgt, [0.0, 1.0, 0.0], fov, pc, r_eq_m, 720.0)
        true_tether_px_720 = 1.30 * 720.0 / (2.0 * r_xz * tan_h)
        return {
            "radius_xz_m": round(r_xz, 4),
            "pos_formula_m": [round(v, 4) for v in pos],
            "d_over_R": round(hor["d_over_R"], 7),
            "horizon_half_angle_deg": round(hor["horizon_half_angle_deg"], 4),
            "horizon_dip_angle_deg": round(hor["horizon_dip_angle_deg"], 4),
            "horizon_apex_y_px_720p": round(hor["apex_y_px_720p"], 2),
            "true_tether_1p3m_px_720p": round(true_tether_px_720, 6),
        }

    # Trajectory time samples (2.8, 4.0, 5.2 s)
    r0 = float(c_start["radius_xz_m"])
    r1 = float(c_end["radius_xz_m"])
    traj_samples: list[dict[str, Any]] = []
    for demo_t in (t_start, 0.5 * (t_start + t_end), t_end):
        u = smoothstep01((demo_t - t_start) / max(EPS, t_end - t_start))
        r_xz = math.exp(lerp(math.log(r0), math.log(r1), u))
        rec = eval_at_radius(r_xz)
        rec["demo_t_s"] = round(demo_t, 4)
        rec["u_smoothstep"] = round(u, 6)
        traj_samples.append(rec)

    # Named H5 key landmarks
    ev_start = eval_at_radius(float(c_start["radius_xz_m"]))
    ev_key = eval_at_radius(float(c_key["radius_xz_m"]))
    ev_1px = eval_at_radius(float(t2["true_tether_1px_dist_m"]))
    ev_end = eval_at_radius(float(c_end["radius_xz_m"]))

    # Direct check on exact spec eye_end = [351.0, 455.0, 764.0]
    end_pos_spec = [float(x) for x in c_end["pos"]]
    hor_end_spec = compute_horizon_apex_y_px(end_pos_spec, tgt, [0.0, 1.0, 0.0], fov, pc, r_eq_m, 720.0)
    end_formula_err_m = vec3_dist(end_pos_spec, ev_end["pos_formula_m"])

    checks = {
        "time_range_2p8_to_5p2": (abs(t_start - 2.8) < 1e-9 and abs(t_end - 5.2) < 1e-9),
        "eye_end_is_exact_351_455_764": (
            abs(end_pos_spec[0] - 351.0) < 1e-9
            and abs(end_pos_spec[1] - 455.0) < 1e-9
            and abs(end_pos_spec[2] - 764.0) < 1e-9
        ),
        "legacy_440p5_advice_ignored": abs(end_pos_spec[1] - 440.5) > 10.0,
        "physical_planet_6378km_at_842km_leo": (
            abs(r_eq_m - 6378000.0) < 1e-6
            and abs(h_leo_m - 842000.0) < 1e-6
            and pc == [0.0, -7220000.0, 0.0]
        ),
        "nominal_d_over_R_equals_1p1320163": abs(nominal_d_over_r - 1.1320163) < 1e-6,
        "physical_horizon_half_angle_62p05_deg": abs(nominal_horizon_half_deg - 62.0528) < 0.01,
        "end_formula_consistent_within_0p2m": end_formula_err_m < 0.2,
        "end_horizon_apex_matches_h5_h4b_within_4px": abs(hor_end_spec["apex_y_px_720p"] - 541.0) < 4.0,
        "true_tether_1px_at_1241m": abs(ev_1px["true_tether_1p3m_px_720p"] - 1.0) < 0.005,
        "true_tether_above_1px_at_841m_handoff": ev_end["true_tether_1p3m_px_720p"] > 1.45,
    }
    return {
        "pass": all(checks.values()),
        "checks": checks,
        "nominal_leo_d_over_R": round(nominal_d_over_r, 7),
        "nominal_physical_horizon_half_angle_deg": round(nominal_horizon_half_deg, 4),
        "nominal_physical_horizon_dip_angle_deg": round(nominal_horizon_dip_deg, 4),
        "eye_end_spec_m": end_pos_spec,
        "eye_end_horizon_apex_y_px_720p": round(hor_end_spec["apex_y_px_720p"], 2),
        "eye_end_formula_err_m": round(end_formula_err_m, 4),
        "landmarks": {
            "start_2400m": ev_start,
            "key_1800m": ev_key,
            "tether_1px_1241m": ev_1px,
            "end_840p7m": ev_end,
        },
        "trajectory_samples": traj_samples,
    }


def check_node_h4b_parity(
    repo_root: Path,
    local_evals: list[dict[str, Any]],
) -> dict[str, Any]:
    node_bin = shutil.which("node")
    if not node_bin:
        return {"ran": False, "pass": True, "note": "node not on PATH; skipped parity cross-check"}

    local_times = [ev["local_t_s"] for ev in local_evals]
    js_script = r"""
const fs = require("fs");
const M = require("./exp_elevator_h4b/web/js/elevator_h4b_math.js");
const spec = JSON.parse(fs.readFileSync("./exp_elevator_h4b/elevator_h4b_spec.json", "utf8"));
const trip = M.buildTripProfile(-28.0, 28.0);
const times = JSON.parse(process.argv[1]);
const out = [];
for (const t of times) {
  const te = trip.evaluate(t);
  const cam = M.evaluateScaleCamera(t, te, spec);
  out.push({
    t,
    climber_y_m: te.y,
    velocity_m_s: te.v,
    phase: te.phase,
    brake_clamp: te.brakeClamp,
    eye: cam.eye,
    vertical_fov_deg: cam.vertical_fov_deg,
    local_shadow_weight: cam.localShadowWeight,
  });
}
process.stdout.write(JSON.stringify(out));
"""
    proc = subprocess.run(
        [node_bin, "-e", js_script, json.dumps(local_times)],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return {"ran": True, "pass": False, "error": proc.stderr.strip() or f"node exited {proc.returncode}"}

    js_data = json.loads(proc.stdout)
    max_eye_err = 0.0
    max_fov_err = 0.0
    max_y_err = 0.0
    max_v_err = 0.0
    max_brake_err = 0.0
    max_shadow_err = 0.0
    phase_all_match = True

    for ev, ref in zip(local_evals, js_data):
        for i in range(3):
            max_eye_err = max(max_eye_err, abs(ev["eye_world_m"][i] - ref["eye"][i]))
        max_fov_err = max(max_fov_err, abs(ev["vertical_fov_deg"] - ref["vertical_fov_deg"]))
        max_y_err = max(max_y_err, abs(ev["climber_y_m"] - ref["climber_y_m"]))
        max_v_err = max(max_v_err, abs(ev["velocity_m_s"] - ref["velocity_m_s"]))
        max_brake_err = max(max_brake_err, abs(ev["brake_clamp"] - ref["brake_clamp"]))
        max_shadow_err = max(max_shadow_err, abs(ev["local_shadow_weight"] - ref["local_shadow_weight"]))
        if ev["phase"] != ref["phase"]:
            phase_all_match = False

    tol = 1e-4
    passed = (
        phase_all_match
        and max_eye_err < tol
        and max_fov_err < tol
        and max_y_err < tol
        and max_v_err < tol
        and max_brake_err < tol
        and max_shadow_err < tol
    )
    return {
        "ran": True,
        "pass": passed,
        "tolerance": tol,
        "phase_all_match": phase_all_match,
        "max_eye_err_m": round(max_eye_err, 8),
        "max_fov_err_deg": round(max_fov_err, 8),
        "max_climber_y_err_m": round(max_y_err, 8),
        "max_velocity_err_m_s": round(max_v_err, 8),
        "max_brake_clamp_err": round(max_brake_err, 8),
        "max_local_shadow_weight_err": round(max_shadow_err, 8),
    }


def audit_tier3_local(
    spec: dict[str, Any],
    h4b_spec: dict[str, Any],
    repo_root: Path,
) -> dict[str, Any]:
    t3 = spec["tiers_and_cameras"]["tier3_local"]
    d_start, d_end = [float(x) for x in t3["demo_t_range_s"]]
    local_entry = float(t3["local_t_entry_s"])
    local_h5_end = float(t3["local_t_h5_end_s"])
    local_dock_start = float(t3["local_t_dock_start_s"])
    local_end = float(t3["local_t_end_s"])

    prefetch_frac = float(t3["ring_auto_prefetch_frac"])
    fade_start = float(t3["ring_auto_fade_start_frac"])
    fade_full = float(t3["ring_auto_fade_full_frac"])
    r_outer = float(spec["scale_separation"]["local_guideway_and_climber_trip"]["ring_outer_radius_m"])
    ring_ys = [float(y) for y in spec["scale_separation"]["local_guideway_and_climber_trip"]["ring_y_world_m"]]

    demo_sample_times = [5.2, 6.7, 7.1, 7.4, 8.8, 9.0, 9.4, 13.4, 14.2]
    evals: list[dict[str, Any]] = []
    for demo_t in demo_sample_times:
        local_t = round(local_entry + (demo_t - d_start), 6)
        trip = eval_h4b_trip(local_t, h4b_spec)
        cam = eval_h4b_scale_camera(local_t, h4b_spec)
        eye = cam["eye"]
        fov = cam["vertical_fov_deg"]
        tan_h = math.tan(fov * DEG2RAD * 0.5)
        cam_dist_climber = vec3_dist(eye, [0.0, trip["climber_y_m"], 0.0])
        lsw = compute_local_shadow_weight(cam_dist_climber, h4b_spec)

        ring_weights: list[float] = []
        ring_diam_fracs: list[float] = []
        for ry in ring_ys:
            d_ring = vec3_dist(eye, [0.0, ry, 0.0])
            df = r_outer / (d_ring * tan_h)
            ring_diam_fracs.append(round(df, 6))
            ring_weights.append(round(compute_ring_auto_weight(df, fade_start, fade_full), 6))

        evals.append({
            "demo_t_s": demo_t,
            "local_t_s": local_t,
            "climber_y_m": round(trip["climber_y_m"], 6),
            "velocity_m_s": round(trip["velocity_m_s"], 6),
            "trip_progress_pct": round(trip["progress"] * 100.0, 3),
            "phase": trip["phase"],
            "brake_clamp": round(trip["brake_clamp"], 6),
            "is_docked": trip["is_docked"],
            "eye_world_m": [round(v, 6) for v in eye],
            "target_world_m": [round(v, 6) for v in cam["target"]],
            "vertical_fov_deg": round(fov, 6),
            "local_shadow_weight": round(lsw, 6),
            "max_ring_diam_frac_h": round(max(ring_diam_fracs), 6),
            "ring_auto_prefetch_triggered": max(ring_diam_fracs) >= prefetch_frac,
            "ring0_diam_frac_h": ring_diam_fracs[0],
            "ring0_weight": ring_weights[0],
            "active_ring_count": sum(1 for w in ring_weights if w > 0.0),
            "ring_weights": ring_weights,
        })

    by_demo = {ev["demo_t_s"]: ev for ev in evals}
    ev_entry = by_demo[5.2]
    ev_t29 = by_demo[7.1]      # localT = 2.9 s
    ev_ring0 = by_demo[9.0]    # localT = 4.8 s
    ev_h5_end = by_demo[9.4]   # localT = 5.2 s (H5 offline end -> UNDOCKED!)
    ev_dock0 = by_demo[13.4]   # localT = 9.2 s (docked hold start)
    ev_dock1 = by_demo[14.2]   # localT = 10.0 s (docked hold end)

    node_parity = check_node_h4b_parity(repo_root, evals)

    checks = {
        "time_range_5p2_to_14p2_maps_to_local_1p0_to_10p0": (
            abs(d_start - 5.2) < 1e-9
            and abs(d_end - 14.2) < 1e-9
            and abs(local_entry - 1.0) < 1e-9
            and abs(local_end - 10.0) < 1e-9
            and abs((local_entry + (9.4 - d_start)) - local_h5_end) < 1e-9
            and abs((local_entry + (13.4 - d_start)) - local_dock_start) < 1e-9
        ),
        "entry_demo5p2_local1p0_no_ring_prefetch": (
            not ev_entry["ring_auto_prefetch_triggered"]
            and ev_entry["active_ring_count"] == 0
        ),
        "demo7p1_local2p9_ring_auto_decoupled_from_local_shadow": (
            ev_t29["local_shadow_weight"] > 0.90
            and ev_t29["active_ring_count"] == 0
        ),
        "demo9p0_local4p8_ring0_crossing_full_weight": (
            abs(ev_ring0["climber_y_m"]) < 1e-5
            and ev_ring0["ring0_weight"] == 1.0
            and all(w == 0.0 for w in ev_ring0["ring_weights"][3:])
        ),
        "demo9p4_local5p2_h5_end_is_undocked_mid_cruise": (
            abs(ev_h5_end["local_t_s"] - 5.2) < 1e-6
            and (not ev_h5_end["is_docked"])
            and ev_h5_end["phase"] == "cruise"
            and ev_h5_end["velocity_m_s"] > 9.0
            and ev_h5_end["climber_y_m"] < 5.0
            and ev_h5_end["brake_clamp"] == 0.0
        ),
        "demo13p4_to_14p2_local9p2_to_10p0_is_docked_hold": (
            ev_dock0["is_docked"]
            and ev_dock1["is_docked"]
            and abs(ev_dock0["climber_y_m"] - 28.0) < 1e-6
            and abs(ev_dock1["climber_y_m"] - 28.0) < 1e-6
            and ev_dock0["velocity_m_s"] == 0.0
            and ev_dock1["velocity_m_s"] == 0.0
            and ev_dock0["brake_clamp"] == 1.0
            and ev_dock1["brake_clamp"] == 1.0
            and ev_dock0["eye_world_m"] == ev_dock1["eye_world_m"]
            and ev_dock0["ring_weights"] == ev_dock1["ring_weights"]
        ),
        "node_h4b_math_js_parity": bool(node_parity["pass"]),
    }

    return {
        "pass": all(checks.values()),
        "checks": checks,
        "h5_end_vs_docked_hold_summary": {
            "demo_t_9p4_h5_end": {
                "local_t_s": ev_h5_end["local_t_s"],
                "climber_y_m": ev_h5_end["climber_y_m"],
                "velocity_m_s": ev_h5_end["velocity_m_s"],
                "phase": ev_h5_end["phase"],
                "brake_clamp": ev_h5_end["brake_clamp"],
                "is_docked": ev_h5_end["is_docked"],
            },
            "demo_t_13p4_dock_start": {
                "local_t_s": ev_dock0["local_t_s"],
                "climber_y_m": ev_dock0["climber_y_m"],
                "velocity_m_s": ev_dock0["velocity_m_s"],
                "phase": ev_dock0["phase"],
                "brake_clamp": ev_dock0["brake_clamp"],
                "is_docked": ev_dock0["is_docked"],
            },
            "demo_t_14p2_dock_end": {
                "local_t_s": ev_dock1["local_t_s"],
                "climber_y_m": ev_dock1["climber_y_m"],
                "velocity_m_s": ev_dock1["velocity_m_s"],
                "phase": ev_dock1["phase"],
                "brake_clamp": ev_dock1["brake_clamp"],
                "is_docked": ev_dock1["is_docked"],
            },
        },
        "node_h4b_math_parity": node_parity,
        "samples": evals,
    }


def audit_scale_separation_and_task_honesty(spec: dict[str, Any]) -> dict[str, Any]:
    ft = spec["facility_and_task"]
    ss = spec["scale_separation"]
    phys = ss["test_physical_layout"]
    h4b_sph = ss["h4b_local_framing_sphere"]
    local_gw = ss["local_guideway_and_climber_trip"]

    trip_m = float(ft["local_trip_distance_m"])
    term_m = float(ft["terminal_length_m"])
    leo_m = float(phys["node_leo_transfer_01_altitude_km"]) * 1000.0
    geo_m = float(phys["hub_geo_01_altitude_km"]) * 1000.0

    pct_term = (trip_m / term_m) * 100.0
    pct_leo = (trip_m / leo_m) * 100.0
    pct_geo = (trip_m / geo_m) * 100.0

    checks = {
        "test_physical_layout_marked_non_canon": phys.get("is_canon") is False,
        "h4b_framing_sphere_strictly_tier3_only": (
            h4b_sph.get("allowed_tier_only") == "tier3_local"
            and abs(float(h4b_sph["radius_world_m"]) - 3600.0) < 1e-6
            and h4b_sph["center_world_m"] == [0.0, -3720.0, -240.0]
        ),
        "transport_task_decoupled_from_camera": ft.get("decoupled_from_active_camera") is True,
        "trip_56m_span_matches_minus28_to_plus28": (
            abs(float(ft["local_trip_start_y_m"]) - (-28.0)) < 1e-9
            and abs(float(ft["local_trip_stop_y_m"]) - 28.0) < 1e-9
            and abs(trip_m - 56.0) < 1e-9
        ),
        "terminal_480m_span_matches_minus48_to_plus432": (
            abs(term_m - 480.0) < 1e-9
            and ft["terminal_y_range_m"] == [-48.0, 432.0]
            and local_gw["guideway_y_range_m"] == [-48.0, 432.0]
        ),
        "fraction_pct_480m_matches_11p67": abs(pct_term - float(ft["fraction_of_480m_terminal_pct"])) < 0.01,
        "fraction_pct_leo842km_matches_0p00665": abs(pct_leo - float(ft["fraction_of_leo_842km_pct"])) < 1e-5,
        "fraction_pct_geo35786km_matches_0p000156": abs(pct_geo - float(ft["fraction_of_geo_35786km_pct"])) < 1e-6,
    }
    return {
        "pass": all(checks.values()),
        "checks": checks,
        "computed_fractions_pct": {
            "of_480m_terminal_pct": round(pct_term, 4),
            "of_842km_leo_pct": round(pct_leo, 6),
            "of_35786km_geo_pct": round(pct_geo, 7),
        },
    }


def main() -> int:
    h5b_dir = Path(__file__).resolve().parents[1]
    repo_root = Path(__file__).resolve().parents[2]

    ap = argparse.ArgumentParser(
        description="Verify H5b pinned inputs across H4/H4b/H4c/H4d/H5, zero duplication, fault-map isolation, and float64 3-tier camera math."
    )
    ap.add_argument(
        "--h4c-dir",
        default=None,
        help="Optional path to exp_elevator_h4c (defaults to <repo_root>/exp_elevator_h4c or ../upstream_refs/h4c_c73b071/exp_elevator_h4c)",
    )
    ap.add_argument(
        "--h5-dir",
        default=None,
        help="Optional path to exp_elevator_h5 (defaults to <repo_root>/exp_elevator_h5 or ../upstream_refs/h5_f2287c4/exp_elevator_h5)",
    )
    ap.add_argument(
        "--spec",
        default=str(h5b_dir / "h5b_orbit_player_spec.json"),
        help="Path to h5b_orbit_player_spec.json",
    )
    ap.add_argument(
        "--output",
        default=str(h5b_dir / "deliverables" / "h5b_inputs_audit.json"),
        help="Path to output audit JSON",
    )
    args = ap.parse_args()

    spec_path = Path(args.spec).expanduser().resolve()
    out_path = Path(args.output).expanduser().resolve()
    h4b_spec_path = (repo_root / "exp_elevator_h4b" / "elevator_h4b_spec.json").resolve()
    h4c_dir = resolve_h4c_dir(repo_root, args.h4c_dir)
    h5_dir = resolve_h5_dir(repo_root, args.h5_dir)

    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    h4b_spec = json.loads(h4b_spec_path.read_text(encoding="utf-8"))

    pinned_audit = verify_pinned_inputs(spec, repo_root, h4c_dir, h5_dir)
    dup_audit = verify_zero_duplicated_upstream_binaries(h5b_dir, pinned_audit["files"])
    fault_map_audit = verify_fault_map_isolation_and_server_guard(spec, h5b_dir)
    scale_audit = audit_scale_separation_and_task_honesty(spec)
    tier1_audit = audit_tier1_global(spec)
    tier2_audit = audit_tier2_approach(spec)
    tier3_audit = audit_tier3_local(spec, h4b_spec, repo_root)

    gates = {
        "pinned_upstream_inputs_all_5_verified": bool(pinned_audit["pass"]),
        "zero_duplicated_upstream_binaries": bool(dup_audit["pass"]),
        "forbidden_fault_map_blocked_and_isolated": bool(fault_map_audit["pass"]),
        "scale_separation_and_task_honesty": bool(scale_audit["pass"]),
        "tier1_global_float64_camera_math": bool(tier1_audit["pass"]),
        "tier2_approach_float64_camera_math": bool(tier2_audit["pass"]),
        "tier3_local_float64_camera_and_kinematics": bool(tier3_audit["pass"]),
    }
    overall_pass = all(gates.values())

    report = {
        "schema_version": "1.0.0",
        "experiment_id": spec["experiment_id"],
        "task_id": spec["task_id"],
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "overall_pass": overall_pass,
        "gates": gates,
        "pinned_upstream_inputs_audit": pinned_audit,
        "zero_binary_duplication_audit": dup_audit,
        "forbidden_fault_map_audit": fault_map_audit,
        "scale_separation_audit": scale_audit,
        "camera_math_audit": {
            "tier1_global": tier1_audit,
            "tier2_approach": tier2_audit,
            "tier3_local": tier3_audit,
        },
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(
        f"[verify_h5b_inputs] overall_pass={overall_pass} "
        f"pinned={pinned_audit['verified_count']}/{pinned_audit['total_pinned_files']} "
        f"dup_binaries={dup_audit['duplicated_upstream_binary_count']} "
        f"fault_map_ok={fault_map_audit['pass']} "
        f"tier1={tier1_audit['pass']} tier2={tier2_audit['pass']} tier3={tier3_audit['pass']} "
        f"-> {out_path}",
        flush=True,
    )
    if not overall_pass:
        for k, v in gates.items():
            if not v:
                print(f"[verify_h5b_inputs] FAILED GATE: {k}", file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
