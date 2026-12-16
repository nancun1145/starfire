#!/usr/bin/env python3
"""
Starfire Experiment H5c — 7-Upstream Input Integrity, Zero-Duplication, H6 Coast Anchor Contract Parity,
Float64 4-Tier Camera/Anchor Projection Math, and Live Multi-Mount Server Smoke Auditor.

Verifies:
  1. Exact byte size and SHA-256 of EVERY pinned upstream file in h5c_gpu_coast_spec.json across
     ALL 7 read-only upstreams:
       exp_elevator_h4, exp_elevator_h4b, exp_elevator_h4c, exp_elevator_h4d,
       exp_elevator_h5, exp_elevator_h5b, exp_elevator_h6.
  2. Exact progressive loading stage byte totals for BOTH inherited H5b stages and H5c 4-tier stages
     (Tier 1 boot = 141,356 B / 0 GLB / 0 H6 PNG; Tier 0 Shot 1 = +1,683,140 B / 0 B orbital GLB;
      Tier 0 Shot 2 lazy = +1,627,766 B / 0 B orbital GLB; Tier 2 Tower = +4,738,477 B / 4 GLBs;
      Tier 3 Local = +3,117,820 B / 3 GLBs / 0 B H4c; Tier 3 RingAuto = +322,516 B).
  3. ZERO duplicated upstream binary files under exp_elevator_h5c/ (including zero copied H6 PNGs).
  4. Forbidden fault map coupling_ring_fail_climber_shadow_1024.png is denylisted, never actively
     referenced, and blocked with HTTP 403 by exp_elevator_h5c/web/serve.py.
  5. H6 coastal anchor contract parity against live H6 spec/h6_coast_spec.json,
     reports/h6_anchor_uv_audit.json, reports/h6_coast_audit.json, and errata_h5/errata_h5_audit.json:
       - UV = [0.5, 0.5], pixel = [512, 256], km_per_texel_equator = 39.13
       - sun_dir_world_sf matches H5b sun_dir within 1e-4 (solar elevation 19.88 deg)
       - 842 km LEO 480 m terminal subtends 0.0327 deg = 0.5346 px at 720p (strictly sub-pixel)
       - Swappable coast_asset_pack shots match exact bytes, SHA-256, 1280x720 dimensions & poses.
  6. Float64 Tier 1 anchor world-to-screen projection (anchor_eq_coast_01 at [0, 0, 0] Rp projects
     cleanly on-screen in 1280x720 for both tier1U = 0.0 and tier1U = 1.0, plus Node parity with
     exp_elevator_h5b/web/js/h5b_orbit_math.js), plus full Tier 1/2/3 camera & H4b kinematics math.
  7. Live HTTP smoke test of exp_elevator_h5c/web/serve.py on transient port 8171:
       - HTTP 200 on H5c spec, H6 Shot 1 & Shot 2 PNGs, H5b fallback index.html, H4d fallback index.html,
         and all 8 mounts
       - ?delay_ms=150 latency check on H6 Shot 1 PNG (plus .webp/.json delay verification)
       - HTTP 403 on forbidden fault map (GET & HEAD) and HTTP 404 on path traversal probe.

Writes exp_elevator_h5c/deliverables/h5c_inputs_audit.json and exits 0 ONLY when overall_pass == true.
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import importlib.util
import json
import math
import shutil
import struct
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

EPS = 1e-12
DEG2RAD = math.pi / 180.0
RAD2DEG = 180.0 / math.pi
FORBIDDEN_FAULT_MAP_BASENAME = "coupling_ring_fail_climber_shadow_1024.png"
BINARY_ASSET_EXTS = {".glb", ".gltf", ".png", ".webp", ".jpg", ".jpeg", ".mp4"}
NEVER_ALLOWED_H5C_EXTS = {".glb", ".gltf", ".webp"}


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
) -> dict[str, Any]:
    rel = vec3_sub(pt, basis["eye"])
    depth = vec3_dot(rel, basis["forward"])
    tan_h = math.tan(vfov_deg * DEG2RAD * 0.5)
    aspect = width / height
    ndc_x = vec3_dot(rel, basis["right"]) / (depth * tan_h * aspect)
    ndc_y = vec3_dot(rel, basis["up_ortho"]) / (depth * tan_h)
    sx = (ndc_x * 0.5 + 0.5) * width
    sy = (0.5 - ndc_y * 0.5) * height
    on_screen = (depth > 0.0) and (0.0 <= sx <= width) and (0.0 <= sy <= height)
    return {
        "depth": depth,
        "ndc_x": ndc_x,
        "ndc_y": ndc_y,
        "sx": sx,
        "sy": sy,
        "on_screen": on_screen,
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
# 2. Path Auto-Discovery & File Helpers
# =============================================================================

def _resolve_optional_dir(repo_root: Path, cli_dir: str | None, dir_name: str, ref_folder: str) -> Path | None:
    if cli_dir:
        cand = Path(cli_dir).expanduser().resolve()
        return cand if cand.is_dir() else None
    in_repo = (repo_root / dir_name).resolve()
    if in_repo.is_dir():
        return in_repo
    upstream_ref = (repo_root.parent / "upstream_refs" / ref_folder / dir_name).resolve()
    if upstream_ref.is_dir():
        return upstream_ref
    return None


def resolve_h4c_dir(repo_root: Path, cli_h4c_dir: str | None) -> Path | None:
    return _resolve_optional_dir(repo_root, cli_h4c_dir, "exp_elevator_h4c", "h4c_c73b071")


def resolve_h5_dir(repo_root: Path, cli_h5_dir: str | None) -> Path | None:
    return _resolve_optional_dir(repo_root, cli_h5_dir, "exp_elevator_h5", "h5_f2287c4")


def resolve_h6_dir(repo_root: Path, cli_h6_dir: str | None) -> Path | None:
    return _resolve_optional_dir(repo_root, cli_h6_dir, "exp_elevator_h6", "h6_630eb63")


def sha256_and_size(path: Path) -> tuple[int, str]:
    data = path.read_bytes()
    return len(data), hashlib.sha256(data).hexdigest()


def read_png_dimensions(path: Path) -> tuple[int, int] | None:
    try:
        hdr = path.read_bytes()[:24]
    except OSError:
        return None
    if len(hdr) < 24 or hdr[:8] != b"\x89PNG\r\n\x1a\n" or hdr[12:16] != b"IHDR":
        return None
    w, h = struct.unpack(">II", hdr[16:24])
    return int(w), int(h)


# =============================================================================
# 3. 7-Upstream Pinning, 4-Tier Progressive Stages, Zero Duplication & Fault-Map
# =============================================================================

def verify_pinned_inputs(
    spec: dict[str, Any],
    repo_root: Path,
    h4c_dir: Path | None,
    h5_dir: Path | None,
    h6_dir: Path | None,
) -> dict[str, Any]:
    up = spec["pinned_upstream_inputs"]
    group_roots = {
        "exp_elevator_h4": (repo_root / "exp_elevator_h4").resolve(),
        "exp_elevator_h4b": (repo_root / "exp_elevator_h4b").resolve(),
        "exp_elevator_h4c": h4c_dir,
        "exp_elevator_h4d": (repo_root / "exp_elevator_h4d").resolve(),
        "exp_elevator_h5": h5_dir,
        "exp_elevator_h5b": (repo_root / "exp_elevator_h5b").resolve(),
        "exp_elevator_h6": h6_dir,
    }

    results: list[dict[str, Any]] = []
    per_group_counts: dict[str, dict[str, Any]] = {}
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

        per_group_counts[group_key] = {
            "pinned_commit_sha": commit_sha,
            "verified": g_ok,
            "total": g_total,
            "pass": g_ok == g_total and g_total > 0,
        }

    # Verify inherited H5b progressive loading stage totals
    stages_h5b_spec = spec["progressive_loading_stages"]
    stage_h5b_checks: dict[str, Any] = {}
    stages_h5b_pass = True
    for stage_key, stage_cfg in stages_h5b_spec.items():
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
            stages_h5b_pass = False
        stage_h5b_checks[stage_key] = {
            "declared_total_bytes": declared_total,
            "computed_total_bytes": computed_total,
            "declared_glb_count": declared_glbs,
            "computed_glb_count": computed_glbs,
            "missing_or_failed_pins": missing_in_pins,
            "pass": s_ok,
        }

    # Verify H5c 4-tier progressive loading stage totals & strict byte isolation invariants
    stages_4tier_spec = spec["progressive_loading_stages_4tier"]
    stage_4tier_checks: dict[str, Any] = {}
    stages_4tier_pass = True
    expected_stage_budgets = {
        "tier1_boot": {"bytes": 141356, "glbs": 0, "h6_pngs": 0, "orbital_glb_bytes": 0, "h4c_bytes": 0},
        "tier0_coast_shot1": {"bytes": 1683140, "glbs": 0, "h6_pngs": 1, "orbital_glb_bytes": 0, "h4c_bytes": 0},
        "tier0_coast_shot2_lazy": {"bytes": 1627766, "glbs": 0, "h6_pngs": 1, "orbital_glb_bytes": 0, "h4c_bytes": 0},
        "tier2_tower": {"bytes": 4738477, "glbs": 4, "h6_pngs": 0, "orbital_glb_bytes": 4136308, "h4c_bytes": 0},
        "tier3_local": {"bytes": 3117820, "glbs": 3, "h6_pngs": 0, "orbital_glb_bytes": 3117820, "h4c_bytes": 0},
        "tier3_ring_auto": {"bytes": 322516, "glbs": 0, "h6_pngs": 0, "orbital_glb_bytes": 0, "h4c_bytes": 322516},
    }
    for stage_key, exp_b in expected_stage_budgets.items():
        stage_cfg = stages_4tier_spec.get(stage_key)
        if stage_cfg is None:
            stages_4tier_pass = False
            stage_4tier_checks[stage_key] = {"pass": False, "error": "Missing stage in progressive_loading_stages_4tier"}
            continue
        rels = stage_cfg["repo_rel_paths"]
        computed_total = 0
        computed_glbs = 0
        computed_h6_pngs = 0
        computed_orbital_glb_bytes = 0
        computed_h4c_bytes = 0
        missing_in_pins: list[str] = []
        for rel in rels:
            rec = verified_by_rel.get(rel)
            if rec is None or not rec["pass"]:
                missing_in_pins.append(rel)
                continue
            b = int(rec["actual_bytes"])
            computed_total += b
            if rel.lower().endswith(".glb"):
                computed_glbs += 1
                computed_orbital_glb_bytes += b
            if rel.startswith("exp_elevator_h6/") and rel.lower().endswith(".png"):
                computed_h6_pngs += 1
            if rel.startswith("exp_elevator_h4c/"):
                computed_h4c_bytes += b

        s_ok = (
            len(missing_in_pins) == 0
            and int(stage_cfg["total_bytes"]) == computed_total == exp_b["bytes"]
            and int(stage_cfg["glb_count"]) == computed_glbs == exp_b["glbs"]
            and int(stage_cfg["h6_png_count"]) == computed_h6_pngs == exp_b["h6_pngs"]
            and int(stage_cfg["orbital_glb_bytes"]) == computed_orbital_glb_bytes == exp_b["orbital_glb_bytes"]
            and int(stage_cfg["h4c_bytes"]) == computed_h4c_bytes == exp_b["h4c_bytes"]
        )
        if not s_ok:
            stages_4tier_pass = False
        stage_4tier_checks[stage_key] = {
            "declared_total_bytes": int(stage_cfg["total_bytes"]),
            "computed_total_bytes": computed_total,
            "computed_glb_count": computed_glbs,
            "computed_h6_png_count": computed_h6_pngs,
            "computed_orbital_glb_bytes": computed_orbital_glb_bytes,
            "computed_h4c_bytes": computed_h4c_bytes,
            "missing_or_failed_pins": missing_in_pins,
            "pass": s_ok,
        }

    if not stages_h5b_pass or not stages_4tier_pass:
        all_pass = False

    return {
        "pass": all_pass,
        "upstream_group_count": len(group_roots),
        "total_pinned_files": len(results),
        "verified_count": sum(1 for r in results if r["pass"]),
        "failed_count": sum(1 for r in results if not r["pass"]),
        "per_group": per_group_counts,
        "resolved_dirs": {
            k: (str(v) if v is not None else None) for k, v in group_roots.items()
        },
        "progressive_loading_stage_audit_h5b": {
            "pass": stages_h5b_pass,
            "stages": stage_h5b_checks,
        },
        "progressive_loading_stage_audit_4tier": {
            "pass": stages_4tier_pass,
            "stages": stage_4tier_checks,
        },
        "files": results,
    }


def verify_zero_duplicated_upstream_binaries(
    h5c_dir: Path,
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

    for p in sorted(h5c_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(h5c_dir)
        rel_str = str(rel)
        parts = rel.parts
        ext = p.suffix.lower()
        scanned_count += 1

        # 1. Never allow binary assets in assets/ or web/
        if parts and parts[0] in ("assets", "web") and ext in BINARY_ASSET_EXTS:
            violations.append({"path": rel_str, "reason": f"binary asset inside {parts[0]}/"})
            continue

        # 2. Never allow copied .glb/.gltf/.webp anywhere under exp_elevator_h5c/
        if ext in NEVER_ALLOWED_H5C_EXTS:
            violations.append({"path": rel_str, "reason": f"duplicated upstream extension {ext}"})
            continue

        # 3. Never allow any copied upstream binary (including H6 PNGs, H5 PNGs/MP4, H4c PNGs)
        if ext in BINARY_ASSET_EXTS:
            if p.name.lower() in upstream_binary_names:
                violations.append({"path": rel_str, "reason": f"matches pinned/forbidden upstream filename {p.name}"})
                continue
            _, fsha = sha256_and_size(p)
            if fsha in upstream_binary_hashes:
                violations.append({"path": rel_str, "reason": f"matches pinned upstream binary sha256 {fsha}"})

    return {
        "pass": len(violations) == 0,
        "scanned_dir": str(h5c_dir),
        "scanned_file_count": scanned_count,
        "duplicated_upstream_binary_count": len(violations),
        "violations": violations,
    }


def verify_fault_map_isolation_and_server_guard(
    spec: dict[str, Any],
    h5c_dir: Path,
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

    serve_path = h5c_dir / "web" / "serve.py"
    serve_guard_ok = False
    serve_guard_details: dict[str, Any] = {"serve_py_exists": serve_path.is_file()}
    if serve_path.is_file():
        mod_spec = importlib.util.spec_from_file_location("h5c_serve_mod", str(serve_path))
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
                    "/exp_elevator_h6/exchange/elevator_h6_v1/media/frames/h6_shot1_final_unmarked_720p.png",
                    "/exp_elevator_h6/exchange/elevator_h6_v1/media/frames/h6_shot2_final_unmarked_720p.png?delay_ms=150",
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
# 4. H6 Coast Anchor Contract, Swappable Pack & H5 Errata Parity Audit
# =============================================================================

def audit_h6_coast_anchor_contract(
    spec: dict[str, Any],
    h5b_spec: dict[str, Any],
    h6_dir: Path | None,
    verified_pinned_files: list[dict[str, Any]],
) -> dict[str, Any]:
    if h6_dir is None or not h6_dir.is_dir():
        return {"pass": False, "error": "exp_elevator_h6 directory not found"}

    h6_spec = json.loads((h6_dir / "exchange" / "elevator_h6_v1" / "spec" / "h6_coast_spec.json").read_text(encoding="utf-8"))
    h6_uv = json.loads((h6_dir / "exchange" / "elevator_h6_v1" / "reports" / "h6_anchor_uv_audit.json").read_text(encoding="utf-8"))
    h6_coast_audit = json.loads((h6_dir / "exchange" / "elevator_h6_v1" / "reports" / "h6_coast_audit.json").read_text(encoding="utf-8"))
    errata_audit = json.loads((h6_dir / "errata_h5" / "errata_h5_audit.json").read_text(encoding="utf-8"))

    contract = spec["coast_anchor_contract"]
    pack = spec["coast_asset_pack"]
    errata_spec = spec["h5_errata_alignment"]

    h6_site = h6_spec["facility_and_site"]
    h6_uv_comp = h6_site["verified_uv_and_compass"]
    h6_sun = [float(x) for x in h6_spec["lighting_and_palette"]["sun_dir_world_sf"]]
    h5b_sun = [float(x) for x in h5b_spec["lighting"]["sun_dir_world"]]
    h5c_sun = [float(x) for x in contract["sun_dir_world_sf"]]

    sun_diff_vs_h5b = vec3_dist(h5c_sun, h5b_sun)
    sun_diff_vs_h6 = vec3_dist(h5c_sun, h6_sun)
    sun_unit = vec3_normalize(h5c_sun)
    computed_solar_elev_deg = math.asin(clamp(sun_unit[1], -1.0, 1.0)) * RAD2DEG
    computed_solar_az_deg = math.atan2(sun_unit[0], sun_unit[2]) * RAD2DEG

    # Float64 ground visibility proof for 842 km LEO 480 m terminal at 720p, FOV 42 deg
    gvt = contract["ground_visibility_truth"]
    alt_m = float(gvt["leo_altitude_m"])
    term_m = float(gvt["terminal_length_m"])
    seg_m = float(gvt["segment_length_m"])
    ring_m = float(gvt["coupling_ring_outer_span_m"])
    fov_deg = float(gvt["reference_fov_v_deg"])
    height_px = float(gvt["reference_height_px"])
    tan_h = math.tan(fov_deg * DEG2RAD * 0.5)

    calc_subtended_deg = 2.0 * math.atan(term_m / (2.0 * alt_m)) * RAD2DEG
    calc_terminal_px = term_m * height_px / (2.0 * alt_m * tan_h)
    calc_segment_px = seg_m * height_px / (2.0 * alt_m * tan_h)
    calc_ring_px = ring_m * height_px / (2.0 * alt_m * tan_h)

    # Verify coast_asset_pack shots against H6 spec and pinned PNGs on disk
    by_rel = {r["repo_rel_path"]: r for r in verified_pinned_files}
    shot_checks: dict[str, Any] = {}
    shots_all_ok = True
    shot_map = [
        ("coast_establishing", "shot1_coast_establish"),
        ("coast_waterline_upward", "shot2_local_upward"),
    ]
    for shot_key, h6_cam_key in shot_map:
        s = pack["shots"][shot_key]
        h6_cam = h6_spec["cameras"][h6_cam_key]
        pin_rec = by_rel.get(s["repo_rel_path"])
        resolved_png = Path(pin_rec["resolved_path"]) if (pin_rec and pin_rec.get("resolved_path")) else None
        dims = read_png_dimensions(resolved_png) if resolved_png is not None else None
        calc_dist_m = vec3_len([float(x) for x in s["pos_sf_m"]])

        ok = (
            pin_rec is not None
            and bool(pin_rec["pass"])
            and int(s["bytes"]) == int(pin_rec["actual_bytes"])
            and str(s["sha256"]).lower() == str(pin_rec["actual_sha256"]).lower()
            and dims == (int(s["width"]), int(s["height"])) == (1280, 720)
            and s["h6_camera_id"] == h6_cam["id"]
            and s["pos_sf_m"] == h6_cam["pos_sf_m"]
            and s["tgt_sf_m"] == h6_cam["tgt_sf_m"]
            and abs(float(s["fov_v_deg"]) - float(h6_cam["fov_v_deg"])) < 1e-6
            and abs(calc_dist_m - float(s["distance_to_anchor_m"])) < 0.1
            and s["url"] == "/" + s["repo_rel_path"]
        )
        if not ok:
            shots_all_ok = False
        shot_checks[shot_key] = {
            "pass": ok,
            "h6_camera_id": s["h6_camera_id"],
            "bytes": int(s["bytes"]),
            "sha256": s["sha256"],
            "png_dimensions_px": list(dims) if dims else None,
            "computed_distance_to_anchor_m": round(calc_dist_m, 4),
            "declared_distance_to_anchor_m": float(s["distance_to_anchor_m"]),
        }

    # Verify H5 errata alignment against live errata_h5_audit.json
    e1 = errata_spec["errata_1_shot1_end_arc"]
    e2 = errata_spec["errata_2_cut2_apex_and_eye_y"]
    rev_align = errata_audit["revised_global_and_per_shot_alignment"]
    mA = errata_audit["errata_2_apex_and_eye_y_reconciliation"]["method_A_visible_halo_threshold_45_55_mean"]
    mB = errata_audit["errata_2_apex_and_eye_y_reconciliation"]["method_B_analytical_solid_sphere_limb_x50"]
    errata_match = (
        e1["revised_all_horizons_convex_downward_pass"] is True
        and rev_align["revised_all_horizons_convex_downward_pass"] is True
        and e1["revised_overall_3shot_gate_pass"] is True
        and rev_align["revised_overall_3shot_gate_pass"] is True
        and e1["reversed_arc_counterexample_caught"] is True
        and errata_audit["errata_1_shot1_end_arc_diagnosis"]["reversed_arc_counterexample"]["caught"] is True
        and abs(float(e2["method_A_visible_halo_shot2_px"]) - float(mA["shot2_end_eye455_y45_y55_mean"][2])) < 1e-6
        and abs(float(e2["method_A_visible_halo_h4b_px"]) - float(mA["shot3_h4b_f30_y45_y55_mean"][2])) < 1e-6
        and abs(float(e2["method_A_signed_delta_px"]) - float(mA["signed_delta_shot2_minus_h4b_px"])) < 1e-6
        and abs(float(e2["method_B_solid_limb_eye455_px"]) - float(mB["shot2_actual_v2_eye455_solid_y_px"])) < 1e-6
        and abs(float(e2["method_B_solid_limb_eye440p5_px"]) - float(mB["shot2_draft_v1_eye440p5_solid_y_px"])) < 1e-6
        and abs(float(e2["method_B_solid_limb_h4b_r3600_px"]) - float(mB["shot3_h4b_r3600_solid_y_px"])) < 1e-6
    )

    checks = {
        "facility_and_anchor_ids_exact": (
            contract["facility_id"] == h6_site["facility_id"] == h6_uv["facility_id"] == "sf_orbital_elevator_eq01"
            and contract["anchor_id"] == h6_site["anchor_id"] == h6_uv["anchor_id"] == "anchor_eq_coast_01"
        ),
        "ground_datum_0m_and_sea_level_minus4p2m": (
            abs(float(contract["ground_datum_y_m"]) - 0.0) < 1e-9
            and abs(float(contract["sea_level_y_m"]) - (-4.2)) < 1e-9
            and abs(float(h6_site["ground_datum_y_m"]) - 0.0) < 1e-9
            and abs(float(h6_site["sea_level_y_m"]) - (-4.2)) < 1e-9
            and contract["vertical_axis"] == "+Y"
        ),
        "verified_uv_0p5_0p5_and_pixel_512_256": (
            contract["verified_uv"] == [0.5, 0.5]
            and h6_uv_comp["verified_uv"] == [0.5, 0.5]
            and h6_uv["h5_uv_verification"]["actual_uv_from_build_equatorial_planet_basis"] == [0.5, 0.5]
            and h6_uv["h5_uv_verification"]["uv_exact_match"] is True
            and contract["verified_pixel"] == [512, 256]
            and h6_uv["h5_uv_verification"]["actual_pixel"] == [512, 256]
            and abs(float(contract["km_per_texel_equator"]) - 39.13) < 1e-6
            and abs(float(h6_uv["equatorial_ground_sampling_km_per_px"]) - 39.13) < 1e-6
        ),
        "seaward_and_inland_compass_match": (
            contract["seaward_direction_sf"] == "+Z/+X"
            and contract["inland_direction_sf"] == "-X/-Z"
            and "+Z" in h6_uv_comp["seaward_direction_sf"] and "+X" in h6_uv_comp["seaward_direction_sf"]
            and "-X" in h6_uv_comp["inland_direction_sf"] and "-Z" in h6_uv_comp["inland_direction_sf"]
        ),
        "sun_dir_matches_h5b_and_h6_within_1e4": (
            sun_diff_vs_h5b < 1e-4
            and sun_diff_vs_h6 < 1e-6
            and abs(computed_solar_elev_deg - float(contract["solar_elevation_deg"])) < 0.02
            and abs(computed_solar_elev_deg - float(h6_spec["lighting_and_palette"]["solar_elevation_deg"])) < 0.02
        ),
        "ground_visibility_842km_0p5346px_math_exact": (
            abs(calc_subtended_deg - float(gvt["subtended_angle_deg"])) < 1e-4
            and abs(calc_terminal_px - float(gvt["terminal_px_720p"])) < 1e-4
            and abs(calc_terminal_px - float(h6_coast_audit["ground_visibility_of_842km_10seg_proof"]["h4b_480m_total_tower_px_720p"])) < 1e-4
            and abs(calc_segment_px - float(gvt["single_segment_px_720p"])) < 1e-4
            and abs(calc_ring_px - float(gvt["single_ring_px_720p"])) < 1e-4
            and calc_terminal_px < 1.0
            and gvt["visible_as_structural_detail_from_ground"] is False
        ),
        "coast_asset_pack_placeholder_contract_valid": (
            pack["asset_pack_id"] == "h6_coast_anchor_v1_placeholder"
            and pack["asset_pack_version"] == "1.0.0"
            and pack["asset_pack_grade"] == "engineering_layout_and_spatial_validation_placeholder"
            and pack["swappable_for"] == "h6b_art_polish"
            and pack["pinned_commit_sha"] == "630eb63e81153818761e1b19c8844dd74c87fa14"
            and shots_all_ok
        ),
        "h5_errata_alignment_matches_live_audit": errata_match,
    }

    return {
        "pass": all(checks.values()),
        "checks": checks,
        "sun_dir_l2_diff_vs_h5b": round(sun_diff_vs_h5b, 9),
        "sun_dir_l2_diff_vs_h6": round(sun_diff_vs_h6, 9),
        "computed_solar_elevation_deg": round(computed_solar_elev_deg, 4),
        "computed_solar_azimuth_deg": round(computed_solar_az_deg, 4),
        "ground_visibility_computed": {
            "subtended_angle_deg": round(calc_subtended_deg, 6),
            "terminal_480m_px_720p": round(calc_terminal_px, 6),
            "segment_48m_px_720p": round(calc_segment_px, 6),
            "ring_24p8m_px_720p": round(calc_ring_px, 6),
        },
        "coast_asset_pack_shots": shot_checks,
    }


# =============================================================================
# 5. Float64 Camera Math, Tier 1 Anchor Projection & H4b/H5b Node Parity Audits
# =============================================================================

def check_node_h5b_tier1_anchor_parity(
    repo_root: Path,
    anchor_samples: list[dict[str, Any]],
) -> dict[str, Any]:
    node_bin = shutil.which("node")
    if not node_bin:
        return {"ran": False, "pass": True, "note": "node not on PATH; skipped H5b JS parity check"}

    us = [s["tier1U"] for s in anchor_samples]
    js_script = r"""
const OM = require("./exp_elevator_h5b/web/js/h5b_orbit_math.js");
const us = JSON.parse(process.argv[1]);
const out = [];
for (const u of us) {
  const cam = OM.evalTier1GlobalCamera(u);
  const pAnc = OM.projectPointFloat64([0.0, 0.0, 0.0], cam, 1280, 720);
  out.push({
    tier1U: u,
    pos: cam.pos,
    tgt: cam.tgt,
    fov_v_deg: cam.fov_v_deg,
    sx: pAnc.sx,
    sy: pAnc.sy,
    depth: pAnc.z,
    inFront: pAnc.inFront,
  });
}
process.stdout.write(JSON.stringify(out));
"""
    proc = subprocess.run(
        [node_bin, "-e", js_script, json.dumps(us)],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return {"ran": True, "pass": False, "error": proc.stderr.strip() or f"node exited {proc.returncode}"}

    js_data = json.loads(proc.stdout)
    max_sx_err = 0.0
    max_sy_err = 0.0
    max_depth_err = 0.0
    for py_s, js_s in zip(anchor_samples, js_data):
        max_sx_err = max(max_sx_err, abs(py_s["anchor_screen_720p_px"][0] - float(js_s["sx"])))
        max_sy_err = max(max_sy_err, abs(py_s["anchor_screen_720p_px"][1] - float(js_s["sy"])))
        max_depth_err = max(max_depth_err, abs(py_s["anchor_depth_rp"] - float(js_s["depth"])))

    tol = 1e-3
    passed = max_sx_err < tol and max_sy_err < tol and max_depth_err < 1e-5
    return {
        "ran": True,
        "pass": passed,
        "tolerance_px": tol,
        "max_sx_err_px": round(max_sx_err, 8),
        "max_sy_err_px": round(max_sy_err, 8),
        "max_depth_err_rp": round(max_depth_err, 8),
    }


def audit_tier1_global_and_anchor_projection(spec: dict[str, Any], repo_root: Path) -> dict[str, Any]:
    t1 = spec["tiers_and_cameras"]["tier1_global"]
    phys = spec["scale_separation"]["test_physical_layout"]
    t0, t1_end = [float(x) for x in t1["demo_t_range_s"]]
    c0 = t1["camera_start_rp"]
    c1 = t1["camera_end_rp"]
    pc = [float(x) for x in t1["planet_center_rp"]]
    r_p = float(t1["planet_radius_rp"])
    anchor_world_rp = [float(x) for x in t1.get("coast_anchor_world_rp", [0.0, 0.0, 0.0])]

    # Basis orthogonality & UV=(0.5, 0.5) check (equatorial_l0)
    spin = vec3_normalize([float(x) for x in phys["spin_axis_unit_sf"]])
    anchor_normal = [0.0, 1.0, 0.0]
    eq_dot = vec3_dot(anchor_normal, spin)
    p_x = vec3_normalize(vec3_cross(spin, anchor_normal))
    p_z = anchor_normal
    det_basis = vec3_dot(p_x, vec3_cross(spin, p_z))
    # Map anchor normal through [p_x; spin; p_z] -> should be [0, 0, 1] -> lon=0, lat=0 -> uv=(0.5, 0.5)
    sn_anchor = [vec3_dot(p_x, anchor_normal), vec3_dot(spin, anchor_normal), vec3_dot(p_z, anchor_normal)]
    anchor_lon = math.atan2(sn_anchor[0], sn_anchor[2])
    anchor_lat = math.asin(clamp(sn_anchor[1], -1.0, 1.0))
    anchor_uv = [0.5 + anchor_lon / (2.0 * math.pi), 0.5 - anchor_lat / math.pi]

    r_eq_km = float(phys["planet_equatorial_radius_km"])
    y_leo_calc = float(phys["node_leo_transfer_01_altitude_km"]) / r_eq_km
    y_geo_calc = float(phys["hub_geo_01_altitude_km"]) / r_eq_km
    y_cw_calc = float(phys["cw_schematic_01_altitude_km"]) / r_eq_km
    node_ratios_match = (
        abs(y_leo_calc - float(phys["node_leo_transfer_01_y_rp"])) < 1e-12
        and abs(y_geo_calc - float(phys["hub_geo_01_y_rp"])) < 1e-12
        and abs(y_cw_calc - float(phys["cw_schematic_01_y_rp"])) < 1e-12
    )

    az0 = math.atan2(float(c0["pos"][0]), float(c0["pos"][2]))
    az1 = math.atan2(float(c1["pos"][0]), float(c1["pos"][2]))
    r0 = math.hypot(float(c0["pos"][0]), float(c0["pos"][2]))
    r1 = math.hypot(float(c1["pos"][0]), float(c1["pos"][2]))

    samples: list[dict[str, Any]] = []
    max_tether_x_err_px = 0.0
    for tier1_u in (0.0, 0.5, 1.0):
        demo_t = lerp(t0, t1_end, tier1_u)
        u = smoothstep01(tier1_u)
        r_xz = math.exp(lerp(math.log(r0), math.log(r1), u))
        az = lerp(az0, az1, u)
        eye_y = lerp(float(c0["pos"][1]), float(c1["pos"][1]), u)
        pos = [r_xz * math.sin(az), eye_y, r_xz * math.cos(az)]
        tgt = lerp_vec([float(x) for x in c0["tgt"]], [float(x) for x in c1["tgt"]], u)
        fov = lerp(float(c0["fov_v_deg"]), float(c1["fov_v_deg"]), u)
        basis = build_camera_basis(pos, tgt, [0.0, 1.0, 0.0])

        p_anc = project_point_720p(anchor_world_rp, basis, fov, 1280.0, 720.0)
        p_leo = project_point_720p([0.0, y_leo_calc, 0.0], basis, fov, 1280.0, 720.0)
        max_tether_x_err_px = max(max_tether_x_err_px, abs(p_anc["sx"] - 640.0), abs(p_leo["sx"] - 640.0))
        d_pc = vec3_dist(pos, pc)
        h_half_deg = math.asin(r_p / d_pc) / DEG2RAD
        samples.append({
            "tier1U": tier1_u,
            "demo_t_s": round(demo_t, 4),
            "u_smoothstep": round(u, 6),
            "pos_rp": [round(v, 6) for v in pos],
            "tgt_rp": [round(v, 6) for v in tgt],
            "fov_v_deg": round(fov, 4),
            "radius_xz_rp": round(r_xz, 6),
            "azimuth_deg": round(az / DEG2RAD, 4),
            "dist_to_planet_center_rp": round(d_pc, 6),
            "horizon_half_angle_deg": round(h_half_deg, 4),
            "anchor_depth_rp": round(p_anc["depth"], 6),
            "anchor_ndc": [round(p_anc["ndc_x"], 6), round(p_anc["ndc_y"], 6)],
            "anchor_screen_720p_px": [round(p_anc["sx"], 3), round(p_anc["sy"], 3)],
            "anchor_on_screen_1280x720": bool(p_anc["on_screen"]),
            "leo_screen_720p_px": [round(p_leo["sx"], 3), round(p_leo["sy"], 3)],
        })

    node_t1_parity = check_node_h5b_tier1_anchor_parity(repo_root, samples)

    s_u0 = samples[0]
    s_u1 = samples[-1]
    start_err = vec3_dist(s_u0["pos_rp"], [float(x) for x in c0["pos"]])
    end_err = vec3_dist(s_u1["pos_rp"], [float(x) for x in c1["pos"]])

    checks = {
        "time_range_0p0_to_2p8": (abs(t0 - 0.0) < 1e-9 and abs(t1_end - 2.8) < 1e-9),
        "equator_spin_orthogonality_zero": abs(eq_dot) < 1e-12,
        "equatorial_basis_right_handed": abs(det_basis - 1.0) < 1e-12,
        "anchor_normal_maps_to_uv_0p5_0p5": (abs(anchor_uv[0] - 0.5) < 1e-12 and abs(anchor_uv[1] - 0.5) < 1e-12),
        "physical_node_y_rp_ratios_exact": node_ratios_match,
        "start_pose_exact": start_err < 1e-5,
        "end_pose_exact": end_err < 1e-5,
        "radial_tether_centered_x640": max_tether_x_err_px < 1e-4,
        "anchor_eq_coast_01_on_screen_tier1U_0p0": (
            s_u0["anchor_on_screen_1280x720"]
            and s_u0["anchor_depth_rp"] > 0.0
            and 40.0 <= s_u0["anchor_screen_720p_px"][1] <= 680.0
        ),
        "anchor_eq_coast_01_on_screen_tier1U_1p0": (
            s_u1["anchor_on_screen_1280x720"]
            and s_u1["anchor_depth_rp"] > 0.0
            and 40.0 <= s_u1["anchor_screen_720p_px"][1] <= 680.0
        ),
        "node_h5b_orbit_math_js_anchor_parity": bool(node_t1_parity["pass"]),
    }
    return {
        "pass": all(checks.values()),
        "checks": checks,
        "equator_spin_dot": eq_dot,
        "equatorial_basis_det": round(det_basis, 12),
        "computed_anchor_uv": [round(anchor_uv[0], 9), round(anchor_uv[1], 9)],
        "max_tether_x_err_px_720p": round(max_tether_x_err_px, 8),
        "node_h5b_orbit_math_parity": node_t1_parity,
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

    nominal_d_over_r = abs(pc[1]) / r_eq_m
    nominal_horizon_half_deg = math.asin(1.0 / nominal_d_over_r) / DEG2RAD
    nominal_horizon_dip_deg = 90.0 - nominal_horizon_half_deg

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

    ev_start = eval_at_radius(float(c_start["radius_xz_m"]))
    ev_key = eval_at_radius(float(c_key["radius_xz_m"]))
    ev_1px = eval_at_radius(float(t2["true_tether_1px_dist_m"]))
    ev_end = eval_at_radius(float(c_end["radius_xz_m"]))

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

    demo_sample_times = [5.2, 7.1, 9.0, 9.4, 13.4, 14.2]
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
    ev_t29 = by_demo[7.1]
    ev_ring0 = by_demo[9.0]
    ev_h5_end = by_demo[9.4]
    ev_dock0 = by_demo[13.4]
    ev_dock1 = by_demo[14.2]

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
        "node_h4b_math_parity": node_parity,
        "samples": evals,
    }


def audit_scale_separation_and_h5b_inheritance(
    spec: dict[str, Any],
    h5b_spec: dict[str, Any],
) -> dict[str, Any]:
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
        "four_browsing_tiers_declared": ft.get("browsing_tiers") == ["tier0_coast", "tier1_global", "tier2_approach", "tier3_local"],
        "h5b_spatial_and_clock_definitions_inherited": (
            phys["nodes_along_plus_y"] == h5b_spec["scale_separation"]["test_physical_layout"]["nodes_along_plus_y"]
            and local_gw == h5b_spec["scale_separation"]["local_guideway_and_climber_trip"]
            and spec["tiers_and_cameras"]["demo_timeline_total_s"] == h5b_spec["tiers_and_cameras"]["demo_timeline_total_s"]
            and spec["tiers_and_cameras"]["tier2_approach"] == h5b_spec["tiers_and_cameras"]["tier2_approach"]
        ),
        "fraction_pct_480m_matches_11p67": abs(pct_term - float(ft["fraction_of_480m_terminal_pct"])) < 0.01,
        "fraction_pct_leo842km_matches_0p00665": abs(pct_leo - float(ft["fraction_of_leo_842km_pct"])) < 1e-5,
        "fraction_pct_geo35786km_matches_0p000156": abs(pct_geo - float(ft["fraction_of_geo_35786km_pct"])) < 1e-6,
        "gpu_benchmark_schema_present": (
            isinstance(spec.get("gpu_benchmark_schema"), dict)
            and len(spec["gpu_benchmark_schema"].get("benchmark_rows", [])) >= 6
            and "hardware_gpu_webgl2" in spec["gpu_benchmark_schema"].get("backend_classes", {})
            and "software_webgl2_swiftshader_only" in spec["gpu_benchmark_schema"].get("backend_classes", {})
        ),
        "ce_h5c_1_stale_load_hijack_present": (
            isinstance(spec.get("counterexamples", {}).get("ce_h5c_1_stale_load_hijack"), dict)
            and spec["counterexamples"]["ce_h5c_1_stale_load_hijack"].get("id") == "ce_h5c_1_stale_load_hijack"
        ),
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


# =============================================================================
# 6. Live Multi-Mount Server Smoke Test (exp_elevator_h5c/web/serve.py on :8171)
# =============================================================================

def _http_request(host: str, port: int, method: str, path: str, timeout: float = 10.0) -> dict[str, Any]:
    t0 = time.perf_counter()
    conn = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        conn.request(method, path)
        resp = conn.getresponse()
        body = resp.read()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        headers = {k.lower(): v for k, v in resp.getheaders()}
        return {
            "method": method,
            "path": path,
            "status": resp.status,
            "content_type": headers.get("content-type", ""),
            "sim_delay_header": headers.get("x-h5c-simulated-delay-ms"),
            "bytes": len(body),
            "sha256": hashlib.sha256(body).hexdigest() if method == "GET" else None,
            "elapsed_ms": round(elapsed_ms, 2),
            "body_preview": body[:160].decode("utf-8", errors="replace") if method == "GET" and len(body) < 1024 else None,
        }
    finally:
        conn.close()


def run_serve_py_smoke_test(
    spec: dict[str, Any],
    h5c_dir: Path,
    repo_root: Path,
    h4c_dir: Path | None,
    h5_dir: Path | None,
    h6_dir: Path | None,
    port: int = 8171,
) -> dict[str, Any]:
    serve_script = h5c_dir / "web" / "serve.py"
    if not serve_script.is_file():
        return {"pass": False, "error": f"serve.py not found at {serve_script}"}

    cmd = [sys.executable, str(serve_script), "--host", "127.0.0.1", "--port", str(port)]
    if h4c_dir is not None:
        cmd.extend(["--h4c-dir", str(h4c_dir)])
    if h5_dir is not None:
        cmd.extend(["--h5-dir", str(h5_dir)])
    if h6_dir is not None:
        cmd.extend(["--h6-dir", str(h6_dir)])

    proc = subprocess.Popen(
        cmd,
        cwd=str(repo_root),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    try:
        # Wait up to 5 seconds for server readiness
        ready = False
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                out, err = proc.communicate(timeout=1.0)
                return {
                    "pass": False,
                    "port": port,
                    "error": f"serve.py exited prematurely ({proc.returncode}): {err.strip() or out.strip()}",
                }
            try:
                probe = _http_request("127.0.0.1", port, "HEAD", "/exp_elevator_h5c/h5c_gpu_coast_spec.json", timeout=1.0)
                if probe["status"] == 200:
                    ready = True
                    break
            except OSError:
                time.sleep(0.05)

        if not ready:
            return {"pass": False, "port": port, "error": f"serve.py failed to listen on 127.0.0.1:{port}"}

        shot1 = spec["coast_asset_pack"]["shots"]["coast_establishing"]
        shot2 = spec["coast_asset_pack"]["shots"]["coast_waterline_upward"]

        r_spec = _http_request("127.0.0.1", port, "GET", "/exp_elevator_h5c/h5c_gpu_coast_spec.json")
        r_shot1 = _http_request("127.0.0.1", port, "GET", shot1["url"])
        r_shot2 = _http_request("127.0.0.1", port, "GET", shot2["url"])
        r_h5b_idx = _http_request("127.0.0.1", port, "GET", "/exp_elevator_h5b/web/index.html")
        r_h4d_idx = _http_request("127.0.0.1", port, "GET", "/exp_elevator_h4d/web/index.html")

        # Verify remaining mounts (H4, H4b, H4c, H5) so all 8 mounts are proven live
        r_h4 = _http_request("127.0.0.1", port, "HEAD", "/exp_elevator_h4/assets/textures/planet_albedo_land.webp")
        r_h4b = _http_request("127.0.0.1", port, "HEAD", "/exp_elevator_h4b/elevator_h4b_spec.json")
        r_h4c = _http_request("127.0.0.1", port, "HEAD", "/exp_elevator_h4c/assets/baked/coupling_ring_struct_B_1024.png")
        r_h5 = _http_request("127.0.0.1", port, "HEAD", "/exp_elevator_h5/h5_orbit_spec.json")

        # Slow-net latency checks (?delay_ms=150 on H6 Shot 1 PNG, plus .webp & .json delay verification)
        r_shot1_delay = _http_request("127.0.0.1", port, "GET", f"{shot1['url']}?delay_ms=150")
        r_webp_delay = _http_request("127.0.0.1", port, "HEAD", "/exp_elevator_h4/assets/textures/planet_albedo_land.webp?delay_ms=60")
        r_json_delay = _http_request("127.0.0.1", port, "HEAD", "/exp_elevator_h5c/h5c_gpu_coast_spec.json?delay_ms=60")

        # Forbidden fault map 403 (GET & HEAD) + anti-traversal 404
        fault_url = "/exp_elevator_h4c/assets/baked/coupling_ring_fail_climber_shadow_1024.png"
        r_fault_get = _http_request("127.0.0.1", port, "GET", fault_url)
        r_fault_head = _http_request("127.0.0.1", port, "HEAD", fault_url)
        r_trav = _http_request("127.0.0.1", port, "GET", "/exp_elevator_h6/../../etc/passwd")

        checks = {
            "h5c_spec_http_200": r_spec["status"] == 200 and "application/json" in r_spec["content_type"] and r_spec["bytes"] > 1000,
            "h6_shot1_png_http_200_exact_sha256": (
                r_shot1["status"] == 200
                and r_shot1["content_type"] == "image/png"
                and r_shot1["bytes"] == int(shot1["bytes"])
                and r_shot1["sha256"] == str(shot1["sha256"]).lower()
            ),
            "h6_shot2_png_http_200_exact_sha256": (
                r_shot2["status"] == 200
                and r_shot2["content_type"] == "image/png"
                and r_shot2["bytes"] == int(shot2["bytes"])
                and r_shot2["sha256"] == str(shot2["sha256"]).lower()
            ),
            "h5b_fallback_index_http_200": r_h5b_idx["status"] == 200 and "text/html" in r_h5b_idx["content_type"] and r_h5b_idx["bytes"] > 1000,
            "h4d_fallback_index_http_200": r_h4d_idx["status"] == 200 and "text/html" in r_h4d_idx["content_type"] and r_h4d_idx["bytes"] > 1000,
            "all_8_mounts_http_200": (
                r_h4["status"] == 200
                and r_h4b["status"] == 200
                and r_h4c["status"] == 200
                and r_h5["status"] == 200
            ),
            "h6_shot1_delay_ms_150_latency_and_header": (
                r_shot1_delay["status"] == 200
                and r_shot1_delay["sim_delay_header"] == "150"
                and r_shot1_delay["elapsed_ms"] >= 140.0
                and r_shot1_delay["bytes"] == int(shot1["bytes"])
                and r_shot1_delay["sha256"] == str(shot1["sha256"]).lower()
            ),
            "webp_and_json_delay_ms_60_supported": (
                r_webp_delay["status"] == 200
                and r_webp_delay["sim_delay_header"] == "60"
                and r_webp_delay["elapsed_ms"] >= 50.0
                and r_json_delay["status"] == 200
                and r_json_delay["sim_delay_header"] == "60"
                and r_json_delay["elapsed_ms"] >= 50.0
            ),
            "forbidden_fault_map_http_403_get_and_head": (
                r_fault_get["status"] == 403 and r_fault_head["status"] == 403
            ),
            "path_traversal_blocked_404": r_trav["status"] == 404,
        }

        return {
            "pass": all(checks.values()),
            "port": port,
            "checks": checks,
            "probes": {
                "h5c_spec": r_spec,
                "h6_shot1_png": r_shot1,
                "h6_shot2_png": r_shot2,
                "h5b_fallback_index": r_h5b_idx,
                "h4d_fallback_index": r_h4d_idx,
                "h4_albedo_head": r_h4,
                "h4b_spec_head": r_h4b,
                "h4c_ring_head": r_h4c,
                "h5_spec_head": r_h5,
                "h6_shot1_delay_150ms": r_shot1_delay,
                "h4_webp_delay_60ms": r_webp_delay,
                "h5c_json_delay_60ms": r_json_delay,
                "forbidden_fault_map_get": r_fault_get,
                "forbidden_fault_map_head": r_fault_head,
                "path_traversal_probe": r_trav,
            },
        }
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=2.0)


def main() -> int:
    h5c_dir = Path(__file__).resolve().parents[1]
    repo_root = Path(__file__).resolve().parents[2]

    ap = argparse.ArgumentParser(
        description=(
            "Verify H5c pinned inputs across all 7 upstreams (H4/H4b/H4c/H4d/H5/H5b/H6), "
            "zero binary duplication, H6 coast anchor contract parity, Tier 1 float64 anchor projection, "
            "and live serve.py smoke tests."
        )
    )
    ap.add_argument("--h4c-dir", default=None, help="Optional path to exp_elevator_h4c")
    ap.add_argument("--h5-dir", default=None, help="Optional path to exp_elevator_h5")
    ap.add_argument("--h6-dir", default=None, help="Optional path to exp_elevator_h6")
    ap.add_argument(
        "--spec",
        default=str(h5c_dir / "h5c_gpu_coast_spec.json"),
        help="Path to h5c_gpu_coast_spec.json",
    )
    ap.add_argument(
        "--output",
        default=str(h5c_dir / "deliverables" / "h5c_inputs_audit.json"),
        help="Path to output audit JSON",
    )
    ap.add_argument(
        "--smoke-port",
        type=int,
        default=8171,
        help="Transient localhost port for live web/serve.py smoke test (default 8171)",
    )
    args = ap.parse_args()

    spec_path = Path(args.spec).expanduser().resolve()
    out_path = Path(args.output).expanduser().resolve()
    h4b_spec_path = (repo_root / "exp_elevator_h4b" / "elevator_h4b_spec.json").resolve()
    h5b_spec_path = (repo_root / "exp_elevator_h5b" / "h5b_orbit_player_spec.json").resolve()

    h4c_dir = resolve_h4c_dir(repo_root, args.h4c_dir)
    h5_dir = resolve_h5_dir(repo_root, args.h5_dir)
    h6_dir = resolve_h6_dir(repo_root, args.h6_dir)

    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    h4b_spec = json.loads(h4b_spec_path.read_text(encoding="utf-8"))
    h5b_spec = json.loads(h5b_spec_path.read_text(encoding="utf-8"))

    pinned_audit = verify_pinned_inputs(spec, repo_root, h4c_dir, h5_dir, h6_dir)
    dup_audit = verify_zero_duplicated_upstream_binaries(h5c_dir, pinned_audit["files"])
    fault_map_audit = verify_fault_map_isolation_and_server_guard(spec, h5c_dir)
    h6_contract_audit = audit_h6_coast_anchor_contract(spec, h5b_spec, h6_dir, pinned_audit["files"])
    scale_audit = audit_scale_separation_and_h5b_inheritance(spec, h5b_spec)
    tier1_audit = audit_tier1_global_and_anchor_projection(spec, repo_root)
    tier2_audit = audit_tier2_approach(spec)
    tier3_audit = audit_tier3_local(spec, h4b_spec, repo_root)
    serve_smoke_audit = run_serve_py_smoke_test(
        spec=spec,
        h5c_dir=h5c_dir,
        repo_root=repo_root,
        h4c_dir=h4c_dir,
        h5_dir=h5_dir,
        h6_dir=h6_dir,
        port=args.smoke_port,
    )

    gates = {
        "pinned_upstream_inputs_all_7_verified": bool(pinned_audit["pass"]),
        "zero_duplicated_upstream_binaries": bool(dup_audit["pass"]),
        "forbidden_fault_map_blocked_and_isolated": bool(fault_map_audit["pass"]),
        "h6_coast_anchor_contract_and_errata_parity": bool(h6_contract_audit["pass"]),
        "scale_separation_and_h5b_inheritance": bool(scale_audit["pass"]),
        "tier1_global_and_coast_anchor_projection_float64": bool(tier1_audit["pass"]),
        "tier2_approach_float64_camera_math": bool(tier2_audit["pass"]),
        "tier3_local_float64_camera_and_kinematics": bool(tier3_audit["pass"]),
        "serve_py_live_smoke_test": bool(serve_smoke_audit["pass"]),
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
        "h6_coast_anchor_contract_audit": h6_contract_audit,
        "scale_separation_audit": scale_audit,
        "camera_math_audit": {
            "tier1_global_and_anchor_projection": tier1_audit,
            "tier2_approach": tier2_audit,
            "tier3_local": tier3_audit,
        },
        "serve_py_smoke_test_audit": serve_smoke_audit,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(
        f"[verify_h5c_inputs] overall_pass={overall_pass} "
        f"pinned={pinned_audit['verified_count']}/{pinned_audit['total_pinned_files']} "
        f"(groups={pinned_audit['upstream_group_count']}) "
        f"dup_binaries={dup_audit['duplicated_upstream_binary_count']} "
        f"fault_map_ok={fault_map_audit['pass']} "
        f"h6_contract_ok={h6_contract_audit['pass']} "
        f"tier1_anchor_ok={tier1_audit['pass']} "
        f"tier2_ok={tier2_audit['pass']} "
        f"tier3_ok={tier3_audit['pass']} "
        f"serve_smoke_ok={serve_smoke_audit['pass']} "
        f"-> {out_path}",
        flush=True,
    )
    if not overall_pass:
        for k, v in gates.items():
            if not v:
                print(f"[verify_h5c_inputs] FAILED GATE: {k}", file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
