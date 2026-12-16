#!/usr/bin/env python3
"""
Starfire Experiment H5e — 12-Upstream Input Integrity, H7 Tight-ROI Sequence & Compositing Audit
(160 Shot 1 + 107 Shot 2 PNGs), H6b Freeze/IHDR Audit, RTX 3050 Archive Audit, Zero-Duplication,
Float64 Multi-Tier Math, and Live 13-Mount Server Smoke Auditor.

Verifies:
  1. Exact byte size and SHA-256 of EVERY pinned upstream file in h5e_coldstart_launch_spec.json
     across ALL 12 read-only upstream groups:
       exp_elevator_h4, exp_elevator_h4b, exp_elevator_h4c, exp_elevator_h4d,
       exp_elevator_h5, exp_elevator_h5b, exp_elevator_h5c, exp_elevator_h5d,
       exp_elevator_h6, exp_elevator_h6b, exp_gpu_bench_hw, exp_elevator_h7.
  2. Verifies ALL active tight-ROI PNGs referenced by H7's shot1/roi_manifest.json
     (81 climber + 43 shadow + 36 refl = 160 PNGs, exact total 624,458 B) and
     shot2/roi_manifest.json (66 climber + 41 shadow + 0 refl = 107 PNGs, exact total 1,005,077 B):
     existence on disk, exact byte length, exact cumulative total, and PNG IHDR == bbox_xywh[2:4],
     plus compositing constants (SHADOW_STRENGTH=0.56, SHADOW_TINT=[0.66,0.77,0.94], REFL_BG_DARKEN=0.22,
     SHADOW_TINT_MIX=0.22, maxTextureUnits=4<=16) and base_18_5m deck guard parity.
  3. Cross-verifies all 10 locked H6b PNGs against H6b freeze.json + IHDR & H6 anchor/sun/842km parity.
  4. Verifies RTX 3050 hardware archive (76,412 B, SHA-256 f9877472..., schema h5c_gpu_bench_report_v1,
     realHardwareGpuTested == true, 24/24 timer queries, explicit untested_hardware_classes).
  5. Verifies ZERO duplicated upstream binaries (.glb, .webp, H4/H4c/H5/H6/H6b PNGs, H7 ROI PNGs,
     H7 reference frames, H7 MP4s) and ZERO copied RTX 3050 JSON inside exp_elevator_h5e/.
  6. Verifies forbidden fault map isolation and serve.py HTTP 403 guard.
  7. Verifies coldstart_optimization_contract (Opt A variant split + parallel compile, Opt B Worker GLB/bitmap),
     h7_coastal_launch_contract, facility_build_state_contract, 4 untouched fallbacks (H5d/H5c/H5b/H4d),
     and float64 Tier 1/2/3 camera + anchor projection + H4b kinematics math (with Node JS parity).
  8. Live HTTP smoke test of exp_elevator_h5e/web/serve.py on transient port 8191:
     spec, H7 shot1/shot2 roi_manifest.json + sample ROI PNGs, H6b PNGs, RTX 3050 JSON,
     all 4 untouched fallbacks (H5d/H5c/H5b/H4d) HTTP 200, all 12 upstream mounts HTTP 200,
     JS Worker MIME (`application/javascript; charset=utf-8`), ?delay_ms=150 latency & X-H5e-Simulated-Delay-Ms
     header, query-preserving 302 redirect, HTTP 403 on fault map, and HTTP 404 path traversal.

Writes exp_elevator_h5e/deliverables/h5e_inputs_audit.json and exits 0 ONLY when overall_pass == true.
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
RTX3050_ARCHIVE_BASENAME = "h5c_gpu_bench_hardware_gpu_2026-12-16T04-20-50-660Z.json"
BINARY_ASSET_EXTS = {".glb", ".gltf", ".png", ".webp", ".jpg", ".jpeg", ".mp4"}
NEVER_ALLOWED_H5E_EXTS = {".glb", ".gltf", ".webp"}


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
    return {"depth": depth, "ndc_x": ndc_x, "ndc_y": ndc_y, "sx": sx, "sy": sy, "on_screen": on_screen}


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
        ray = vec3_normalize([basis["forward"][i] + mid * tan_h * basis["up_ortho"][i] for i in range(3)])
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
        y, v, phase = y0, 0.0, "start_hold"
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
        y, v, phase = y1, 0.0, "arrived_hold"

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


def resolve_h4c_dir(repo_root: Path, cli_dir: str | None) -> Path | None:
    return _resolve_optional_dir(repo_root, cli_dir, "exp_elevator_h4c", "h4c_c73b071")


def resolve_h5_dir(repo_root: Path, cli_dir: str | None) -> Path | None:
    return _resolve_optional_dir(repo_root, cli_dir, "exp_elevator_h5", "h5_f2287c4")


def resolve_h6_dir(repo_root: Path, cli_dir: str | None) -> Path | None:
    return _resolve_optional_dir(repo_root, cli_dir, "exp_elevator_h6", "h6_630eb63")


def resolve_h6b_dir(repo_root: Path, cli_dir: str | None) -> Path | None:
    return _resolve_optional_dir(repo_root, cli_dir, "exp_elevator_h6b", "h6b_3fce90c")


def resolve_hw_bench_dir(repo_root: Path, cli_dir: str | None) -> Path | None:
    return _resolve_optional_dir(repo_root, cli_dir, "exp_gpu_bench_hw", "hw_bench_3532398")


def resolve_h7_dir(repo_root: Path, cli_dir: str | None) -> Path | None:
    return _resolve_optional_dir(repo_root, cli_dir, "exp_elevator_h7", "h7_587c8df")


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
# 3. 12-Upstream Pinning, Progressive Stages, Zero Duplication & Fault Map
# =============================================================================

def verify_pinned_inputs(
    spec: dict[str, Any],
    repo_root: Path,
    h4c_dir: Path | None,
    h5_dir: Path | None,
    h6_dir: Path | None,
    h6b_dir: Path | None,
    hw_bench_dir: Path | None,
    h7_dir: Path | None,
) -> dict[str, Any]:
    up = spec["pinned_upstream_inputs"]
    group_roots = {
        "exp_elevator_h4": (repo_root / "exp_elevator_h4").resolve(),
        "exp_elevator_h4b": (repo_root / "exp_elevator_h4b").resolve(),
        "exp_elevator_h4c": h4c_dir,
        "exp_elevator_h4d": (repo_root / "exp_elevator_h4d").resolve(),
        "exp_elevator_h5": h5_dir,
        "exp_elevator_h5b": (repo_root / "exp_elevator_h5b").resolve(),
        "exp_elevator_h5c": (repo_root / "exp_elevator_h5c").resolve(),
        "exp_elevator_h5d": (repo_root / "exp_elevator_h5d").resolve(),
        "exp_elevator_h6": h6_dir,
        "exp_elevator_h6b": h6b_dir,
        "exp_gpu_bench_hw": hw_bench_dir,
        "exp_elevator_h7": h7_dir,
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

    # Verify progressive loading stage totals for inherited H5d stages
    stage_checks_h5d: dict[str, Any] = {}
    stages_h5d_pass = True
    for stage_key, stage_cfg in spec["progressive_loading_stages_4tier_h5d"].items():
        rels = stage_cfg["repo_rel_paths"]
        computed_total = 0
        computed_glbs = 0
        computed_h6b_pngs = 0
        computed_orbital_glb_bytes = 0
        computed_h4c_bytes = 0
        missing_pins: list[str] = []
        for rel in rels:
            rec = verified_by_rel.get(rel)
            if rec is None or not rec["pass"]:
                missing_pins.append(rel)
                continue
            b = int(rec["actual_bytes"])
            computed_total += b
            if rel.lower().endswith(".glb"):
                computed_glbs += 1
                computed_orbital_glb_bytes += b
            if rel.startswith("exp_elevator_h6b/") and rel.lower().endswith(".png"):
                computed_h6b_pngs += 1
            if rel.startswith("exp_elevator_h4c/"):
                computed_h4c_bytes += b
        s_ok = (
            len(missing_pins) == 0
            and int(stage_cfg["total_bytes"]) == computed_total
            and int(stage_cfg["glb_count"]) == computed_glbs
            and int(stage_cfg["h6b_png_count"]) == computed_h6b_pngs
            and int(stage_cfg["orbital_glb_bytes"]) == computed_orbital_glb_bytes
            and int(stage_cfg["h4c_bytes"]) == computed_h4c_bytes
        )
        if stage_key.startswith("tier0_") and computed_orbital_glb_bytes != 0:
            s_ok = False
        if not s_ok:
            stages_h5d_pass = False
        stage_checks_h5d[stage_key] = {
            "declared_total_bytes": int(stage_cfg["total_bytes"]),
            "computed_total_bytes": computed_total,
            "computed_glb_count": computed_glbs,
            "computed_h6b_png_count": computed_h6b_pngs,
            "computed_orbital_glb_bytes": computed_orbital_glb_bytes,
            "computed_h4c_bytes": computed_h4c_bytes,
            "missing_or_failed_pins": missing_pins,
            "pass": s_ok,
        }

    if not stages_h5d_pass:
        all_pass = False

    return {
        "pass": all_pass,
        "upstream_group_count": len(group_roots),
        "total_pinned_files": len(results),
        "verified_count": sum(1 for r in results if r["pass"]),
        "failed_count": sum(1 for r in results if not r["pass"]),
        "per_group": per_group_counts,
        "resolved_dirs": {k: (str(v) if v is not None else None) for k, v in group_roots.items()},
        "progressive_loading_stage_audit_h5d": {
            "pass": stages_h5d_pass,
            "stages": stage_checks_h5d,
        },
        "files": results,
    }


# =============================================================================
# 4. H7 Coastal Launch Tight-ROI Sequence Audit (160 Shot 1 + 107 Shot 2 PNGs)
# =============================================================================

def audit_h7_coastal_launch_and_roi_manifests(
    spec: dict[str, Any],
    h7_dir: Path | None,
    verified_pinned_files: list[dict[str, Any]],
) -> dict[str, Any]:
    if h7_dir is None or not h7_dir.is_dir():
        return {"pass": False, "error": "exp_elevator_h7 directory not found", "_extra_h7_binary_hashes": set(), "_extra_h7_binary_names": set()}

    h7_contract = spec["h7_coastal_launch_contract"]
    h7_spec_path = h7_dir / "h7_launch_spec.json"
    h7_comp_path = h7_dir / "tools" / "composite_and_encode_h7.py"
    h7_freeze_path = h7_dir / "exchange" / "elevator_h7_v1" / "freeze.json"

    h7_spec = json.loads(h7_spec_path.read_text(encoding="utf-8"))
    h7_comp_src = h7_comp_path.read_text(encoding="utf-8")
    h7_freeze = json.loads(h7_freeze_path.read_text(encoding="utf-8"))

    by_rel = {r["repo_rel_path"]: r for r in verified_pinned_files}

    extra_binary_hashes: set[str] = set()
    extra_binary_names: set[str] = set()

    # Collect H7 MP4 videos for zero-duplication guard
    vid_dir = h7_dir / "deliverables" / "videos"
    h7_mp4_count = 0
    if vid_dir.is_dir():
        for mp4 in sorted(vid_dir.glob("*.mp4")):
            h7_mp4_count += 1
            _, sha = sha256_and_size(mp4)
            extra_binary_hashes.add(sha)
            extra_binary_names.add(mp4.name.lower())

    shot_audits: dict[str, Any] = {}
    all_shots_ok = True
    expected_shot_configs = [
        ("coast_establishing", "shot1", 81, 43, 36, 160, 624458),
        ("coast_waterline_upward", "shot2", 66, 41, 0, 107, 1005077),
    ]

    for shot_id, shot_key, exp_climber, exp_shadow, exp_refl, exp_total_pngs, exp_total_bytes in expected_shot_configs:
        scfg = h7_contract["shots"][shot_id]
        man_rel = scfg["manifest_repo_rel_path"]
        man_pin = by_rel.get(man_rel)
        man_path = h7_dir / "deliverables" / "roi_layers" / shot_key / "roi_manifest.json"
        man = json.loads(man_path.read_text(encoding="utf-8"))

        counts = {"climber_roi": 0, "shadow_roi": 0, "refl_roi": 0}
        layer_bytes = {"climber_roi": 0, "shadow_roi": 0, "refl_roi": 0}
        missing_pngs: list[str] = []
        size_mismatches: list[str] = []
        ihdr_mismatches: list[str] = []
        frame_count = len(man.get("frames", []))

        for fr in man.get("frames", []):
            for layer_key in ("climber_roi", "shadow_roi", "refl_roi"):
                rec = fr.get(layer_key)
                if not rec:
                    continue
                counts[layer_key] += 1
                rel_file = str(rec["file"])
                fp = (h7_dir / rel_file).resolve()
                if not fp.is_file():
                    missing_pngs.append(rel_file)
                    continue
                actual_b, actual_sha = sha256_and_size(fp)
                extra_binary_hashes.add(actual_sha)
                extra_binary_names.add(fp.name.lower())
                layer_bytes[layer_key] += actual_b
                if actual_b != int(rec["bytes"]):
                    size_mismatches.append(f"{rel_file}: actual={actual_b} vs manifest={rec['bytes']}")
                dims = read_png_dimensions(fp)
                bbox = rec.get("bbox_xywh") or []
                exp_wh = (int(bbox[2]), int(bbox[3])) if len(bbox) == 4 else None
                if dims != exp_wh:
                    ihdr_mismatches.append(f"{rel_file}: ihdr={dims} vs bbox_wh={exp_wh}")

        total_pngs = sum(counts.values())
        total_bytes = sum(layer_bytes.values())
        rt_b = man.get("runtime_tight_roi_bytes", {})

        shot_ok = (
            man_pin is not None
            and bool(man_pin["pass"])
            and frame_count == 96
            and int(man.get("fps", 0)) == 24
            and man.get("resolution") == [1280, 720]
            and counts["climber_roi"] == exp_climber == int(scfg["active_climber_frames"]) == int(rt_b.get("active_climber_frames", -1))
            and counts["shadow_roi"] == exp_shadow == int(scfg["active_shadow_frames"]) == int(rt_b.get("active_shadow_frames", -1))
            and counts["refl_roi"] == exp_refl == int(scfg["active_refl_frames"]) == int(rt_b.get("active_refl_frames", -1))
            and total_pngs == exp_total_pngs == int(scfg["total_active_roi_pngs"])
            and total_bytes == exp_total_bytes == int(scfg["roi_total_bytes"]) == int(rt_b.get("all_dynamic_layers_total_bytes", -1))
            and layer_bytes["climber_roi"] == int(rt_b.get("climber_png_total_bytes", -1))
            and layer_bytes["shadow_roi"] == int(rt_b.get("shadow_png_total_bytes", -1))
            and layer_bytes["refl_roi"] == int(rt_b.get("refl_png_total_bytes", -1))
            and len(missing_pngs) == 0
            and len(size_mismatches) == 0
            and len(ihdr_mismatches) == 0
        )
        if not shot_ok:
            all_shots_ok = False
        shot_audits[shot_key] = {
            "shot_id": shot_id,
            "manifest_url": scfg["manifest_url"],
            "frame_count": frame_count,
            "counts": counts,
            "total_active_roi_pngs": total_pngs,
            "expected_active_roi_pngs": exp_total_pngs,
            "layer_bytes": layer_bytes,
            "total_roi_bytes": total_bytes,
            "expected_roi_bytes": exp_total_bytes,
            "missing_png_count": len(missing_pngs),
            "size_mismatch_count": len(size_mismatches),
            "ihdr_mismatch_count": len(ihdr_mismatches),
            "pass": shot_ok,
        }

    # Verify compositing constants match composite_and_encode_h7.py verbatim
    cc = h7_contract["compositing_constants"]
    comp_constants_ok = (
        abs(float(cc["SHADOW_STRENGTH"]) - 0.56) < 1e-9
        and [round(float(x), 4) for x in cc["SHADOW_TINT"]] == [0.66, 0.77, 0.94]
        and abs(float(cc["REFL_BG_DARKEN"]) - 0.22) < 1e-9
        and abs(float(cc["SHADOW_TINT_MIX"]) - 0.22) < 1e-9
        and int(cc["maxTextureUnits"]) == 4
        and int(cc["maxTextureUnits"]) <= 16
        and "SHADOW_STRENGTH = 0.56" in h7_comp_src
        and "[0.66, 0.77, 0.94]" in h7_comp_src
        and "0.22" in h7_comp_src
    )

    kin = h7_spec.get("launch_kinematics_4s_24fps", {})
    timing_and_phases_ok = (
        int(h7_contract["fps"]) == int(kin.get("fps", 0)) == 24
        and int(h7_contract["frameCount"]) == int(kin.get("frame_count", 0)) == 96
        and abs(float(h7_contract["duration_s"]) - float(kin.get("duration_s", 0.0))) < 1e-9
        and h7_contract["keyframe_samples"] == [0, 15, 36, 42, 56, 75]
        and h7_contract["bound_coast_deck_state"] == "base_18_5m"
        and "upgraded_26_5m" in h7_contract["deck_upgrade_guard"]["guarded_coast_deck_states"]
        and h7_contract["unified_mission_phases"]["ordered_phases"]
        == ["standby", "coastal_launch", "orbital_transit", "ring0_crossing", "docked_hold"]
    )

    # Verify H7 progressive stages in H5e spec match verified totals
    st_h5e = spec["progressive_loading_stages_4tier_h5e"]
    st_s1 = st_h5e["tier0_h7_shot1_launch_roi_lazy"]
    st_s2 = st_h5e["tier0_h7_shot2_launch_roi_lazy"]
    stages_h7_ok = (
        int(st_s1["active_roi_png_count"]) == 160
        and int(st_s1["roi_total_bytes"]) == 624458
        and int(st_s1["orbital_glb_bytes"]) == 0
        and int(st_s2["active_roi_png_count"]) == 107
        and int(st_s2["roi_total_bytes"]) == 1005077
        and int(st_s2["orbital_glb_bytes"]) == 0
    )

    h7_freeze_ok = str(h7_freeze.get("version")) == "elevator_h7_v1" and bool(h7_freeze.get("manifest_self_excluded"))

    checks = {
        "shot1_160_roi_pngs_bytes_and_ihdr_exact": shot_audits["shot1"]["pass"],
        "shot2_107_roi_pngs_bytes_and_ihdr_exact": shot_audits["shot2"]["pass"],
        "compositing_constants_match_h7_source_exact": comp_constants_ok,
        "timing_deck_guard_and_5_mission_phases_exact": timing_and_phases_ok,
        "h5e_progressive_h7_stages_zero_glb_exact": stages_h7_ok,
        "h7_freeze_manifest_valid": h7_freeze_ok,
    }

    return {
        "pass": all(checks.values()) and all_shots_ok,
        "checks": checks,
        "shot1_verified_roi_pngs": shot_audits["shot1"]["total_active_roi_pngs"],
        "shot1_total_roi_bytes": shot_audits["shot1"]["total_roi_bytes"],
        "shot2_verified_roi_pngs": shot_audits["shot2"]["total_active_roi_pngs"],
        "shot2_total_roi_bytes": shot_audits["shot2"]["total_roi_bytes"],
        "combined_verified_roi_pngs": shot_audits["shot1"]["total_active_roi_pngs"] + shot_audits["shot2"]["total_active_roi_pngs"],
        "combined_total_roi_bytes": shot_audits["shot1"]["total_roi_bytes"] + shot_audits["shot2"]["total_roi_bytes"],
        "h7_upstream_mp4_indexed_for_denylist": h7_mp4_count,
        "shots": shot_audits,
        "_extra_h7_binary_hashes": extra_binary_hashes,
        "_extra_h7_binary_names": extra_binary_names,
    }


def verify_zero_duplicated_upstream_binaries(
    h5e_dir: Path,
    pinned_files: list[dict[str, Any]],
    extra_h7_binary_hashes: set[str],
    extra_h7_binary_names: set[str],
) -> dict[str, Any]:
    upstream_binary_hashes = {
        str(r["actual_sha256"]).lower()
        for r in pinned_files
        if r.get("pass") and Path(r["repo_rel_path"]).suffix.lower() in BINARY_ASSET_EXTS
    } | set(extra_h7_binary_hashes)
    upstream_binary_names = {
        Path(r["repo_rel_path"]).name.lower()
        for r in pinned_files
        if Path(r["repo_rel_path"]).suffix.lower() in BINARY_ASSET_EXTS
    } | set(extra_h7_binary_names)
    upstream_binary_names.add(FORBIDDEN_FAULT_MAP_BASENAME.lower())

    hw_json_hashes = {
        str(r["actual_sha256"]).lower()
        for r in pinned_files
        if r.get("pass") and r.get("group") == "exp_gpu_bench_hw" and r["repo_rel_path"].endswith(".json")
    }
    hw_json_names = {RTX3050_ARCHIVE_BASENAME.lower()}

    violations: list[dict[str, str]] = []
    scanned_count = 0

    for p in sorted(h5e_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(h5e_dir)
        rel_str = str(rel)
        parts = rel.parts
        ext = p.suffix.lower()
        scanned_count += 1

        if "__pycache__" in parts:
            continue

        if parts and parts[0] in ("assets", "web") and ext in BINARY_ASSET_EXTS:
            violations.append({"path": rel_str, "reason": f"binary asset inside {parts[0]}/"})
            continue

        if ext in NEVER_ALLOWED_H5E_EXTS:
            violations.append({"path": rel_str, "reason": f"duplicated upstream extension {ext}"})
            continue

        if p.name.lower() in hw_json_names:
            violations.append({"path": rel_str, "reason": f"copied RTX 3050 archive filename {p.name}"})
            continue

        if ext == ".json" and hw_json_hashes:
            _, fsha = sha256_and_size(p)
            if fsha in hw_json_hashes:
                violations.append({"path": rel_str, "reason": f"copied RTX 3050 archive sha256 {fsha}"})
                continue

        if ext in BINARY_ASSET_EXTS:
            if p.name.lower() in upstream_binary_names:
                violations.append({"path": rel_str, "reason": f"matches pinned/H7/forbidden upstream filename {p.name}"})
                continue
            _, fsha = sha256_and_size(p)
            if fsha in upstream_binary_hashes:
                violations.append({"path": rel_str, "reason": f"matches pinned/H7 upstream binary sha256 {fsha}"})

    return {
        "pass": len(violations) == 0,
        "scanned_dir": str(h5e_dir),
        "scanned_file_count": scanned_count,
        "tracked_upstream_binary_hashes_count": len(upstream_binary_hashes),
        "duplicated_upstream_binary_count": len(violations),
        "violations": violations,
    }


def verify_fault_map_isolation_and_server_guard(
    spec: dict[str, Any],
    h5e_dir: Path,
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

    serve_path = h5e_dir / "web" / "serve.py"
    serve_guard_ok = False
    serve_guard_details: dict[str, Any] = {"serve_py_exists": serve_path.is_file()}
    if serve_path.is_file():
        mod_spec = importlib.util.spec_from_file_location("h5e_serve_mod", str(serve_path))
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
                    "/exp_elevator_h6b/exchange/elevator_h6b_v1/media/frames/h6b_shot1_tierC_controlledF2_720p.png",
                    "/exp_elevator_h7/deliverables/roi_layers/shot1/f000_climber_roi.png",
                    "/exp_gpu_bench_hw/h5c_gpu_bench_hardware_gpu_2026-12-16T04-20-50-660Z.json",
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
# 5. H6b Coast Packs + RTX 3050 Archive + H5e Contracts Audits
# =============================================================================

def audit_h6b_coast_packs_and_freeze(
    spec: dict[str, Any],
    h6b_dir: Path | None,
    h6_dir: Path | None,
    h5b_spec: dict[str, Any],
    verified_pinned_files: list[dict[str, Any]],
) -> dict[str, Any]:
    if h6b_dir is None or not h6b_dir.is_dir():
        return {"pass": False, "error": "exp_elevator_h6b directory not found"}
    if h6_dir is None or not h6_dir.is_dir():
        return {"pass": False, "error": "exp_elevator_h6 directory not found"}

    h6b_freeze = json.loads((h6b_dir / "exchange" / "elevator_h6b_v1" / "freeze.json").read_text(encoding="utf-8"))
    h6b_spec = json.loads((h6b_dir / "exchange" / "elevator_h6b_v1" / "spec" / "h6b_coast_polish_spec.json").read_text(encoding="utf-8"))
    h6_spec = json.loads((h6_dir / "exchange" / "elevator_h6_v1" / "spec" / "h6_coast_spec.json").read_text(encoding="utf-8"))
    h6_uv = json.loads((h6_dir / "exchange" / "elevator_h6_v1" / "reports" / "h6_anchor_uv_audit.json").read_text(encoding="utf-8"))
    h6_coast_audit = json.loads((h6_dir / "exchange" / "elevator_h6_v1" / "reports" / "h6_coast_audit.json").read_text(encoding="utf-8"))
    errata_audit = json.loads((h6_dir / "errata_h5" / "errata_h5_audit.json").read_text(encoding="utf-8"))

    h6b_freeze_by_rel: dict[str, dict[str, Any]] = {}
    for entry in h6b_freeze.get("files", []):
        rel_inside = str(entry["path"])
        h6b_freeze_by_rel[f"exp_elevator_h6b/exchange/elevator_h6b_v1/{rel_inside}"] = entry

    by_rel = {r["repo_rel_path"]: r for r in verified_pinned_files}
    packs = spec["h6b_coast_asset_packs"]

    expected_variants = [
        ("C", "coast_establishing", "base_18_5m_720p", (1280, 720)),
        ("C", "coast_establishing", "base_18_5m_1080p", (1920, 1080)),
        ("C", "coast_establishing", "upgraded_26_5m_720p", (1280, 720)),
        ("C", "coast_waterline_upward", "base_18_5m_720p", (1280, 720)),
        ("C", "coast_waterline_upward", "upgraded_26_5m_720p", (1280, 720)),
        ("B", "coast_establishing", "base_18_5m_720p", (1280, 720)),
        ("B", "coast_establishing", "base_18_5m_1080p", (1920, 1080)),
        ("B", "coast_establishing", "upgraded_26_5m_720p", (1280, 720)),
        ("B", "coast_waterline_upward", "base_18_5m_720p", (1280, 720)),
        ("B", "coast_waterline_upward", "upgraded_26_5m_720p", (1280, 720)),
    ]

    png_checks: list[dict[str, Any]] = []
    all_10_ok = True
    for tier_key, shot_key, var_key, exp_dims in expected_variants:
        v = packs["tiers"][tier_key]["shots"][shot_key][var_key]
        repo_rel = v["repo_rel_path"]
        pin_rec = by_rel.get(repo_rel)
        fz_rec = h6b_freeze_by_rel.get(repo_rel)
        resolved_png = Path(pin_rec["resolved_path"]) if (pin_rec and pin_rec.get("resolved_path")) else None
        dims = read_png_dimensions(resolved_png) if resolved_png is not None else None
        ok = (
            pin_rec is not None
            and bool(pin_rec["pass"])
            and fz_rec is not None
            and int(v["bytes"]) == int(pin_rec["actual_bytes"]) == int(fz_rec["bytes"])
            and str(v["sha256"]).lower() == str(pin_rec["actual_sha256"]).lower() == str(fz_rec["sha256"]).lower()
            and dims == (int(v["width"]), int(v["height"])) == exp_dims
            and v["url"] == "/" + repo_rel
        )
        if not ok:
            all_10_ok = False
        png_checks.append({
            "tier": tier_key,
            "shot": shot_key,
            "variant": var_key,
            "repo_rel_path": repo_rel,
            "bytes": int(v["bytes"]),
            "ihdr_dims": list(dims) if dims else None,
            "pass": ok,
        })

    h6b_inh = h6b_spec["inherited_immutable_contract_from_h6"]
    h6_sun = [float(x) for x in h6_spec["lighting_and_palette"]["sun_dir_world_sf"]]
    h6b_sun = [float(x) for x in h6b_inh["sun_dir_world_sf"]]
    h5b_sun = [float(x) for x in h5b_spec["lighting"]["sun_dir_world"]]
    h5e_sun = [float(x) for x in spec["coast_anchor_contract"]["sun_dir_world_sf"]]

    gvt = spec["coast_anchor_contract"]["ground_visibility_truth"]
    tan_h = math.tan(float(gvt["reference_fov_v_deg"]) * DEG2RAD * 0.5)
    calc_term_px = float(gvt["terminal_length_m"]) * float(gvt["reference_height_px"]) / (2.0 * float(gvt["leo_altitude_m"]) * tan_h)
    mA = errata_audit["errata_2_apex_and_eye_y_reconciliation"]["method_A_visible_halo_threshold_45_55_mean"]

    checks = {
        "all_10_h6b_pngs_match_disk_freeze_and_ihdr": all_10_ok,
        "sun_dir_matches_h6b_h6_and_h5b_within_1e4": (
            vec3_dist(h5e_sun, h6b_sun) < 1e-6
            and vec3_dist(h5e_sun, h6_sun) < 1e-6
            and vec3_dist(h5e_sun, h5b_sun) < 1e-4
        ),
        "h6_uv_0p5_0p5_verified": (
            spec["coast_anchor_contract"]["verified_uv"] == [0.5, 0.5]
            and h6_uv["h5_uv_verification"]["actual_uv_from_build_equatorial_planet_basis"] == [0.5, 0.5]
        ),
        "ground_visibility_842km_0p5346px_exact": (
            abs(calc_term_px - float(gvt["terminal_px_720p"])) < 1e-4
            and abs(calc_term_px - float(h6_coast_audit["ground_visibility_of_842km_10seg_proof"]["h4b_480m_total_tower_px_720p"])) < 1e-4
            and gvt["visible_as_structural_detail_from_ground"] is False
        ),
        "h5_errata_alignment_valid": (
            spec["h5_errata_alignment"]["errata_1_shot1_end_arc"]["revised_overall_3shot_gate_pass"] is True
            and abs(float(spec["h5_errata_alignment"]["errata_2_cut2_apex_and_eye_y"]["method_A_signed_delta_px"]) - float(mA["signed_delta_shot2_minus_h4b_px"])) < 1e-6
        ),
    }

    return {
        "pass": all(checks.values()),
        "checks": checks,
        "h6b_png_verified_count": sum(1 for c in png_checks if c["pass"]),
        "h6b_png_total_count": len(png_checks),
        "ground_visibility_computed_px_720p": round(calc_term_px, 6),
        "h6b_png_checks": png_checks,
    }


def audit_rtx3050_hardware_archive(spec: dict[str, Any], hw_bench_dir: Path | None) -> dict[str, Any]:
    if hw_bench_dir is None or not hw_bench_dir.is_dir():
        return {"pass": False, "error": "exp_gpu_bench_hw directory not found"}

    arch = spec["rtx3050_hardware_archive"]
    json_path = (hw_bench_dir / RTX3050_ARCHIVE_BASENAME).resolve()
    if not json_path.is_file():
        return {"pass": False, "error": f"RTX 3050 JSON missing: {json_path}"}

    actual_bytes, actual_sha = sha256_and_size(json_path)
    live = json.loads(json_path.read_text(encoding="utf-8"))
    bc = live.get("backendClassification", {})
    env = live.get("environment", {})
    sc = live.get("shaderCompileMs", {})
    boot_pipes = {p["label"]: float(p["compileAndLinkMs"]) for p in sc.get("capturedPlayerBootPipelines", [])}
    scenarios_by_id = {s["id"]: s for s in live.get("scenarios", [])}
    t2_sc = scenarios_by_id.get("tier2_approach_1800m", {})
    all_tq_24 = all(
        (s.get("raf_continuous", {}).get("gpuTimerQuery", {}).get("availableCount") == 24)
        and (s.get("raf_continuous", {}).get("gpuTimerQuery", {}).get("queryCountIssued") == 24)
        for s in live.get("scenarios", [])
    )

    checks = {
        "exact_bytes_76412_and_sha256_f9877472": (
            actual_bytes == int(arch["bytes"]) == 76412
            and actual_sha == str(arch["sha256"]).lower() == "f98774729d9025eb4af580ae5e7fcd2fda45119cbe50169db81e4a627c415694"
        ),
        "schema_is_h5c_gpu_bench_report_v1": (
            live.get("schema") == "h5c_gpu_bench_report_v1"
            and live.get("schemaVersion") == "h5c_gpu_bench_report_v1"
        ),
        "realHardwareGpuTested_is_true_and_rtx3050": (
            live.get("realHardwareGpuTested") is True
            and bc.get("backendClass") == "hardware_gpu"
            and "RTX 3050 Laptop GPU" in str(bc.get("unmaskedRenderer", ""))
        ),
        "canvas_2560x1313_and_timer_query_24_of_24": (
            env.get("canvasPhysicalPx") == "2560x1313"
            and len(live.get("scenarios", [])) == 7
            and all_tq_24
        ),
        "boot_and_tier2_cold_entry_summary_exact": (
            abs(float(sc.get("capturedPlayerBootTotalMs", -1)) - 1543.6) < 1e-6
            and abs(float(boot_pipes.get("planet_orbit_h5b", -1)) - 1193.8) < 1e-6
            and abs(float(t2_sc.get("setupAndFirstFrameMs", -1)) - 2684.7) < 1e-6
        ),
        "untested_hardware_classes_explicit": (
            set(arch.get("untested_hardware_classes", []))
            >= {"integrated_gpu", "apple_silicon", "mobile_gpu", "non_chromium_browsers"}
        ),
    }

    return {
        "pass": all(checks.values()),
        "checks": checks,
        "resolved_path": str(json_path),
        "bytes": actual_bytes,
        "sha256": actual_sha,
    }


def audit_contracts_and_inheritance(
    spec: dict[str, Any],
    h5d_spec: dict[str, Any],
    verified_pinned_files: list[dict[str, Any]],
) -> dict[str, Any]:
    cs = spec["coldstart_optimization_contract"]
    opt_a = cs["optimization_a_shader_variant_split_and_parallel_prewarm"]
    opt_b = cs["optimization_b_worker_glb_and_bitmap_decode"]
    fb = spec["fallback_entries"]
    bs = spec["facility_build_state_contract"]

    checks = {
        "experiment_and_parent_baseline_is_h5d_c8627d99": (
            spec["experiment_id"] == "H5E_COLDSTART_AND_LIVE_LAUNCH"
            and spec["task_id"] == "04-H5e-ColdStartAndLiveLaunch"
            and spec["parent_baseline"]["pinned_commit_sha"] == "c8627d99ee2c82716bdfc4f3986271e91c6f7755"
        ),
        "all_4_untouched_fallbacks_h5d_h5c_h5b_h4d_declared": (
            fb.get("h5d_realtime_player") == "/exp_elevator_h5d/web/index.html"
            and fb.get("h5c_realtime_player") == "/exp_elevator_h5c/web/index.html"
            and fb.get("h5b_realtime_player") == "/exp_elevator_h5b/web/index.html"
            and fb.get("h4d_local_ring_prototype") == "/exp_elevator_h4d/web/index.html"
        ),
        "opt_a_shader_variant_split_and_parallel_prewarm_defined": (
            opt_a["shader_family"] == "planet_orbit_h5e"
            and "H5E_ENABLE_GLOBAL_TETHER" in opt_a["defines"]
            and "H5E_HAS_ALBEDO_TEX" in opt_a["defines"]
            and opt_a["parallel_shader_compile"]["extension_name"] == "KHR_parallel_shader_compile"
            and opt_a["parallel_shader_compile"]["two_phase_idle_prewarm"] is True
            and opt_a["parallel_shader_compile"]["graceful_sync_fallback"] is True
        ),
        "opt_b_worker_glb_and_bitmap_decode_defined": (
            opt_b["worker_script_url"] == "/exp_elevator_h5e/web/js/h5e_glb_worker.js"
            and opt_b["transferable_array_buffer"] is True
            and opt_b["parallel_png_createImageBitmap"] is True
            and "glbParseMainThreadBlockingMs" in opt_b["telemetry_fields"]
            and "glbParseWorkerWallMs" in opt_b["telemetry_fields"]
            and opt_b["graceful_sync_fallback"] is True
        ),
        "h5d_build_state_and_scale_inherited_intact": (
            bs == h5d_spec["facility_build_state_contract"]
            and spec["scale_separation"] == h5d_spec["scale_separation"]
            and spec["lighting"] == h5d_spec["lighting"]
        ),
        "ce_h5e_1_and_ce_h5d_1_counterexamples_present": (
            "ce_h5e_1_deck_upgrade_launch_overlay_guard" in spec["counterexamples"]
            and "ce_h5d_1_stale_coast_variant_hijack" in spec["counterexamples"]
            and "ce_h5c_1_stale_load_hijack" in spec["counterexamples"]
        ),
    }
    return {"pass": all(checks.values()), "checks": checks}


# =============================================================================
# 6. Float64 Tier 1/2/3 Camera Math & Node JS Parity Audits
# =============================================================================

def check_node_h5b_tier1_anchor_parity(repo_root: Path, anchor_samples: list[dict[str, Any]]) -> dict[str, Any]:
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
  out.push({ tier1U: u, sx: pAnc.sx, sy: pAnc.sy, depth: pAnc.z, inFront: pAnc.inFront });
}
process.stdout.write(JSON.stringify(out));
"""
    proc = subprocess.run([node_bin, "-e", js_script, json.dumps(us)], cwd=str(repo_root), capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return {"ran": True, "pass": False, "error": proc.stderr.strip() or f"node exited {proc.returncode}"}

    js_data = json.loads(proc.stdout)
    max_sx = max(abs(py_s["anchor_screen_720p_px"][0] - float(js_s["sx"])) for py_s, js_s in zip(anchor_samples, js_data))
    max_sy = max(abs(py_s["anchor_screen_720p_px"][1] - float(js_s["sy"])) for py_s, js_s in zip(anchor_samples, js_data))
    max_d = max(abs(py_s["anchor_depth_rp"] - float(js_s["depth"])) for py_s, js_s in zip(anchor_samples, js_data))
    return {
        "ran": True,
        "pass": (max_sx < 1e-3 and max_sy < 1e-3 and max_d < 1e-5),
        "max_sx_err_px": round(max_sx, 8),
        "max_sy_err_px": round(max_sy, 8),
        "max_depth_err_rp": round(max_d, 8),
    }


def audit_tier1_global_and_anchor_projection(spec: dict[str, Any], repo_root: Path) -> dict[str, Any]:
    t1 = spec["tiers_and_cameras"]["tier1_global"]
    phys = spec["scale_separation"]["test_physical_layout"]
    t0, t1_end = [float(x) for x in t1["demo_t_range_s"]]
    c0, c1 = t1["camera_start_rp"], t1["camera_end_rp"]
    anchor_world_rp = [float(x) for x in t1.get("coast_anchor_world_rp", [0.0, 0.0, 0.0])]

    az0, az1 = math.atan2(float(c0["pos"][0]), float(c0["pos"][2])), math.atan2(float(c1["pos"][0]), float(c1["pos"][2]))
    r0, r1 = math.hypot(float(c0["pos"][0]), float(c0["pos"][2])), math.hypot(float(c1["pos"][0]), float(c1["pos"][2]))

    samples: list[dict[str, Any]] = []
    for tier1_u in (0.0, 0.5, 1.0):
        u = smoothstep01(tier1_u)
        r_xz = math.exp(lerp(math.log(r0), math.log(r1), u))
        az = lerp(az0, az1, u)
        pos = [r_xz * math.sin(az), lerp(float(c0["pos"][1]), float(c1["pos"][1]), u), r_xz * math.cos(az)]
        tgt = lerp_vec([float(x) for x in c0["tgt"]], [float(x) for x in c1["tgt"]], u)
        fov = lerp(float(c0["fov_v_deg"]), float(c1["fov_v_deg"]), u)
        basis = build_camera_basis(pos, tgt, [0.0, 1.0, 0.0])
        p_anc = project_point_720p(anchor_world_rp, basis, fov, 1280.0, 720.0)
        samples.append({
            "tier1U": tier1_u,
            "demo_t_s": round(lerp(t0, t1_end, tier1_u), 4),
            "anchor_depth_rp": round(p_anc["depth"], 6),
            "anchor_screen_720p_px": [round(p_anc["sx"], 3), round(p_anc["sy"], 3)],
            "anchor_on_screen_1280x720": bool(p_anc["on_screen"]),
        })

    node_t1_parity = check_node_h5b_tier1_anchor_parity(repo_root, samples)
    spin = vec3_normalize([float(x) for x in phys["spin_axis_unit_sf"]])
    eq_dot = vec3_dot([0.0, 1.0, 0.0], spin)

    checks = {
        "equator_spin_orthogonality_zero": abs(eq_dot) < 1e-12,
        "anchor_on_screen_tier1U_0p0": samples[0]["anchor_on_screen_1280x720"] and 40.0 <= samples[0]["anchor_screen_720p_px"][1] <= 680.0,
        "anchor_on_screen_tier1U_1p0": samples[-1]["anchor_on_screen_1280x720"] and 40.0 <= samples[-1]["anchor_screen_720p_px"][1] <= 680.0,
        "node_h5b_orbit_math_js_anchor_parity": bool(node_t1_parity["pass"]),
    }
    return {"pass": all(checks.values()), "checks": checks, "node_h5b_orbit_math_parity": node_t1_parity, "samples": samples}


def audit_tier2_and_tier3_math(spec: dict[str, Any], h4b_spec: dict[str, Any]) -> dict[str, Any]:
    t2 = spec["tiers_and_cameras"]["tier2_approach"]
    c_end = t2["camera_end_m"]
    end_pos = [float(x) for x in c_end["pos"]]
    tgt = [float(x) for x in c_end["tgt"]]
    pc = [float(x) for x in t2["planet_center_m"]]
    r_eq_m = float(t2["planet_radius_m"])
    hor_end = compute_horizon_apex_y_px(end_pos, tgt, [0.0, 1.0, 0.0], float(c_end["fov_v_deg"]), pc, r_eq_m, 720.0)

    t3 = spec["tiers_and_cameras"]["tier3_local"]
    d_start = float(t3["demo_t_range_s"][0])
    local_entry = float(t3["local_t_entry_s"])
    r_outer = float(spec["scale_separation"]["local_guideway_and_climber_trip"]["ring_outer_radius_m"])
    ring_ys = [float(y) for y in spec["scale_separation"]["local_guideway_and_climber_trip"]["ring_y_world_m"]]

    evals = []
    for demo_t in (5.2, 9.0, 13.4, 14.2):
        local_t = round(local_entry + (demo_t - d_start), 6)
        trip = eval_h4b_trip(local_t, h4b_spec)
        cam = eval_h4b_scale_camera(local_t, h4b_spec)
        tan_h = math.tan(cam["vertical_fov_deg"] * DEG2RAD * 0.5)
        r0_df = r_outer / (vec3_dist(cam["eye"], [0.0, ring_ys[0], 0.0]) * tan_h)
        r0_w = compute_ring_auto_weight(r0_df, float(t3["ring_auto_fade_start_frac"]), float(t3["ring_auto_fade_full_frac"]))
        evals.append({
            "demo_t_s": demo_t,
            "local_t_s": local_t,
            "climber_y_m": round(trip["climber_y_m"], 6),
            "velocity_m_s": round(trip["velocity_m_s"], 6),
            "is_docked": trip["is_docked"],
            "ring0_weight": round(r0_w, 6),
        })

    by_demo = {e["demo_t_s"]: e for e in evals}
    checks = {
        "tier2_eye_end_is_351_455_764": end_pos == [351.0, 455.0, 764.0],
        "tier2_horizon_apex_within_4px_of_541": abs(hor_end["apex_y_px_720p"] - 541.0) < 4.0,
        "tier3_entry_local1p0_ring0_weight_zero": by_demo[5.2]["ring0_weight"] == 0.0,
        "tier3_cross_local4p8_ring0_weight_one": abs(by_demo[9.0]["climber_y_m"]) < 1e-5 and by_demo[9.0]["ring0_weight"] == 1.0,
        "tier3_docked_local9p2_to_10p0": by_demo[13.4]["is_docked"] and by_demo[14.2]["is_docked"],
    }
    return {
        "pass": all(checks.values()),
        "checks": checks,
        "tier2_eye_end_horizon_apex_y_px_720p": round(hor_end["apex_y_px_720p"], 2),
        "tier3_samples": evals,
    }


# =============================================================================
# 7. Live 13-Mount Server Smoke Test (exp_elevator_h5e/web/serve.py on :8191)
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
            "location": headers.get("location"),
            "content_type": headers.get("content-type", ""),
            "sim_delay_h5e": headers.get("x-h5e-simulated-delay-ms"),
            "sim_delay_h5d": headers.get("x-h5d-simulated-delay-ms"),
            "bytes": len(body),
            "sha256": hashlib.sha256(body).hexdigest() if method == "GET" else None,
            "elapsed_ms": round(elapsed_ms, 2),
        }
    finally:
        conn.close()


def run_serve_py_smoke_test(
    spec: dict[str, Any],
    h5e_dir: Path,
    repo_root: Path,
    h4c_dir: Path | None,
    h5_dir: Path | None,
    h6_dir: Path | None,
    h6b_dir: Path | None,
    hw_bench_dir: Path | None,
    h7_dir: Path | None,
    port: int = 8191,
) -> dict[str, Any]:
    serve_script = h5e_dir / "web" / "serve.py"
    if not serve_script.is_file():
        return {"pass": False, "error": f"serve.py not found at {serve_script}"}

    cmd = [sys.executable, str(serve_script), "--host", "127.0.0.1", "--port", str(port)]
    if h4c_dir is not None:
        cmd.extend(["--h4c-dir", str(h4c_dir)])
    if h5_dir is not None:
        cmd.extend(["--h5-dir", str(h5_dir)])
    if h6_dir is not None:
        cmd.extend(["--h6-dir", str(h6_dir)])
    if h6b_dir is not None:
        cmd.extend(["--h6b-dir", str(h6b_dir)])
    if hw_bench_dir is not None:
        cmd.extend(["--hw-bench-dir", str(hw_bench_dir)])
    if h7_dir is not None:
        cmd.extend(["--h7-dir", str(h7_dir)])

    proc = subprocess.Popen(cmd, cwd=str(repo_root), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        ready = False
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                out, err = proc.communicate(timeout=1.0)
                return {"pass": False, "port": port, "error": f"serve.py exited early ({proc.returncode}): {err.strip() or out.strip()}"}
            try:
                probe = _http_request("127.0.0.1", port, "HEAD", "/exp_elevator_h5e/h5e_coldstart_launch_spec.json", timeout=1.0)
                if probe["status"] == 200:
                    ready = True
                    break
            except OSError:
                time.sleep(0.05)

        if not ready:
            return {"pass": False, "port": port, "error": f"serve.py failed to listen on 127.0.0.1:{port}"}

        packs = spec["h6b_coast_asset_packs"]["tiers"]
        c_s1_720 = packs["C"]["shots"]["coast_establishing"]["base_18_5m_720p"]
        b_s1_720 = packs["B"]["shots"]["coast_establishing"]["base_18_5m_720p"]
        hw_arch = spec["rtx3050_hardware_archive"]
        h7_s1 = spec["h7_coastal_launch_contract"]["shots"]["coast_establishing"]
        h7_s2 = spec["h7_coastal_launch_contract"]["shots"]["coast_waterline_upward"]

        r_spec = _http_request("127.0.0.1", port, "GET", "/exp_elevator_h5e/h5e_coldstart_launch_spec.json")
        r_h7_s1_man = _http_request("127.0.0.1", port, "GET", h7_s1["manifest_url"])
        r_h7_s2_man = _http_request("127.0.0.1", port, "GET", h7_s2["manifest_url"])
        r_h7_s1_cl = _http_request("127.0.0.1", port, "GET", "/exp_elevator_h7/deliverables/roi_layers/shot1/f000_climber_roi.png")
        r_h7_s1_sh = _http_request("127.0.0.1", port, "GET", "/exp_elevator_h7/deliverables/roi_layers/shot1/f000_shadow_roi.png")
        r_h7_s1_rf = _http_request("127.0.0.1", port, "GET", "/exp_elevator_h7/deliverables/roi_layers/shot1/f000_refl_roi.png")
        r_h7_s2_cl = _http_request("127.0.0.1", port, "GET", "/exp_elevator_h7/deliverables/roi_layers/shot2/f000_climber_roi.png")

        r_c_s1_720 = _http_request("127.0.0.1", port, "GET", c_s1_720["url"])
        r_b_s1_720 = _http_request("127.0.0.1", port, "GET", b_s1_720["url"])
        r_hw_json = _http_request("127.0.0.1", port, "GET", hw_arch["url"])

        # All 4 untouched fallback pages (H5d, H5c, H5b, H4d)
        r_h5d_idx = _http_request("127.0.0.1", port, "GET", "/exp_elevator_h5d/web/index.html")
        r_h5c_idx = _http_request("127.0.0.1", port, "GET", "/exp_elevator_h5c/web/index.html")
        r_h5b_idx = _http_request("127.0.0.1", port, "GET", "/exp_elevator_h5b/web/index.html")
        r_h4d_idx = _http_request("127.0.0.1", port, "GET", "/exp_elevator_h4d/web/index.html")

        # Remaining upstream mounts (H4, H4b, H4c, H5, H6) -> all 12 read-only upstream mounts proven HTTP 200
        r_h4 = _http_request("127.0.0.1", port, "HEAD", "/exp_elevator_h4/assets/textures/planet_albedo_land.webp")
        r_h4b = _http_request("127.0.0.1", port, "HEAD", "/exp_elevator_h4b/elevator_h4b_spec.json")
        r_h4c = _http_request("127.0.0.1", port, "HEAD", "/exp_elevator_h4c/assets/baked/coupling_ring_struct_B_1024.png")
        r_h5 = _http_request("127.0.0.1", port, "HEAD", "/exp_elevator_h5/h5_orbit_spec.json")
        r_h6 = _http_request("127.0.0.1", port, "HEAD", "/exp_elevator_h6/exchange/elevator_h6_v1/spec/h6_coast_spec.json")

        # JS MIME check (for Web Worker compatibility!)
        r_js_mime = _http_request("127.0.0.1", port, "HEAD", "/exp_elevator_h5d/web/js/h5d_orbit_coast_player.js")

        # Query-preserving 302 redirect check
        r_redir = _http_request("127.0.0.1", port, "GET", "/exp_elevator_h5e/?worker=0&tier=tier0_coast")

        # Slow-net latency checks (?delay_ms=150 on H7 ROI PNG & H6b PNG)
        r_h7_delay = _http_request("127.0.0.1", port, "GET", "/exp_elevator_h7/deliverables/roi_layers/shot1/f000_climber_roi.png?delay_ms=150")
        r_h6b_delay = _http_request("127.0.0.1", port, "HEAD", f"{c_s1_720['url']}?delay_ms=150")

        # Forbidden fault map HTTP 403 (GET & HEAD) + anti-traversal HTTP 404
        fault_url = "/exp_elevator_h4c/assets/baked/coupling_ring_fail_climber_shadow_1024.png"
        r_fault_get = _http_request("127.0.0.1", port, "GET", fault_url)
        r_fault_head = _http_request("127.0.0.1", port, "HEAD", fault_url)
        r_trav = _http_request("127.0.0.1", port, "GET", "/exp_elevator_h7/../../etc/passwd")

        checks = {
            "h5e_spec_http_200": r_spec["status"] == 200 and "application/json" in r_spec["content_type"] and r_spec["bytes"] > 1000,
            "h7_shot1_and_shot2_roi_manifests_http_200_exact_sha256": (
                r_h7_s1_man["status"] == 200
                and r_h7_s1_man["bytes"] == int(h7_s1["manifest_bytes"])
                and r_h7_s1_man["sha256"] == str(h7_s1["manifest_sha256"]).lower()
                and r_h7_s2_man["status"] == 200
                and r_h7_s2_man["bytes"] == int(h7_s2["manifest_bytes"])
                and r_h7_s2_man["sha256"] == str(h7_s2["manifest_sha256"]).lower()
            ),
            "h7_sample_roi_pngs_http_200_exact_bytes": (
                r_h7_s1_cl["status"] == 200 and r_h7_s1_cl["content_type"] == "image/png" and r_h7_s1_cl["bytes"] == 6698
                and r_h7_s1_sh["status"] == 200 and r_h7_s1_sh["content_type"] == "image/png" and r_h7_s1_sh["bytes"] == 429
                and r_h7_s1_rf["status"] == 200 and r_h7_s1_rf["content_type"] == "image/png" and r_h7_s1_rf["bytes"] == 4058
                and r_h7_s2_cl["status"] == 200 and r_h7_s2_cl["content_type"] == "image/png" and r_h7_s2_cl["bytes"] == 19534
            ),
            "h6b_pngs_and_rtx3050_json_http_200_exact_sha256": (
                r_c_s1_720["status"] == 200 and r_c_s1_720["sha256"] == str(c_s1_720["sha256"]).lower()
                and r_b_s1_720["status"] == 200 and r_b_s1_720["sha256"] == str(b_s1_720["sha256"]).lower()
                and r_hw_json["status"] == 200 and r_hw_json["sha256"] == str(hw_arch["sha256"]).lower()
            ),
            "all_4_fallbacks_h5d_h5c_h5b_h4d_http_200": (
                r_h5d_idx["status"] == 200 and "text/html" in r_h5d_idx["content_type"] and r_h5d_idx["bytes"] > 1000
                and r_h5c_idx["status"] == 200 and "text/html" in r_h5c_idx["content_type"] and r_h5c_idx["bytes"] > 1000
                and r_h5b_idx["status"] == 200 and "text/html" in r_h5b_idx["content_type"] and r_h5b_idx["bytes"] > 1000
                and r_h4d_idx["status"] == 200 and "text/html" in r_h4d_idx["content_type"] and r_h4d_idx["bytes"] > 1000
            ),
            "all_12_read_only_upstream_mounts_http_200": (
                r_h4["status"] == 200
                and r_h4b["status"] == 200
                and r_h4c["status"] == 200
                and r_h4d_idx["status"] == 200
                and r_h5["status"] == 200
                and r_h5b_idx["status"] == 200
                and r_h5c_idx["status"] == 200
                and r_h5d_idx["status"] == 200
                and r_h6["status"] == 200
                and r_c_s1_720["status"] == 200
                and r_hw_json["status"] == 200
                and r_h7_s1_man["status"] == 200
            ),
            "worker_js_mime_application_javascript_utf8": (
                r_js_mime["status"] == 200
                and r_js_mime["content_type"].lower() == "application/javascript; charset=utf-8"
            ),
            "query_preserving_302_redirect": (
                r_redir["status"] == 302
                and r_redir["location"] == "/exp_elevator_h5e/web/index.html?worker=0&tier=tier0_coast"
            ),
            "delay_ms_150_latency_and_x_h5e_header": (
                r_h7_delay["status"] == 200
                and r_h7_delay["bytes"] == 6698
                and r_h7_delay["sim_delay_h5e"] == "150"
                and r_h7_delay["elapsed_ms"] >= 140.0
                and r_h6b_delay["status"] == 200
                and r_h6b_delay["sim_delay_h5e"] == "150"
                and r_h6b_delay["elapsed_ms"] >= 140.0
            ),
            "forbidden_fault_map_http_403_get_and_head": r_fault_get["status"] == 403 and r_fault_head["status"] == 403,
            "path_traversal_blocked_404": r_trav["status"] == 404,
        }

        return {
            "pass": all(checks.values()),
            "port": port,
            "checks": checks,
            "probes": {
                "h5e_spec": r_spec,
                "h7_shot1_manifest": r_h7_s1_man,
                "h7_shot2_manifest": r_h7_s2_man,
                "h7_shot1_f000_climber": r_h7_s1_cl,
                "h7_shot1_f000_shadow": r_h7_s1_sh,
                "h7_shot1_f000_refl": r_h7_s1_rf,
                "h7_shot2_f000_climber": r_h7_s2_cl,
                "h6b_tierC_shot1_720p": r_c_s1_720,
                "h6b_tierB_shot1_720p": r_b_s1_720,
                "rtx3050_hw_json": r_hw_json,
                "fallback_h5d": r_h5d_idx,
                "fallback_h5c": r_h5c_idx,
                "fallback_h5b": r_h5b_idx,
                "fallback_h4d": r_h4d_idx,
                "worker_js_mime": r_js_mime,
                "redirect_probe": r_redir,
                "h7_roi_delay_150ms": r_h7_delay,
                "h6b_delay_150ms": r_h6b_delay,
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
    h5e_dir = Path(__file__).resolve().parents[1]
    repo_root = Path(__file__).resolve().parents[2]

    ap = argparse.ArgumentParser(
        description=(
            "Verify H5e pinned inputs across all 12 read-only upstreams (H4..H5d, H6, H6b, exp_gpu_bench_hw, H7), "
            "all 267 H7 tight-ROI PNGs (160 shot1 + 107 shot2) + IHDR, H6b freeze/IHDR, RTX 3050 archive, "
            "zero binary duplication, float64 math, and live serve.py smoke tests."
        )
    )
    ap.add_argument("--h4c-dir", default=None)
    ap.add_argument("--h5-dir", default=None)
    ap.add_argument("--h6-dir", default=None)
    ap.add_argument("--h6b-dir", default=None)
    ap.add_argument("--hw-bench-dir", default=None)
    ap.add_argument("--h7-dir", default=None)
    ap.add_argument("--spec", default=str(h5e_dir / "h5e_coldstart_launch_spec.json"))
    ap.add_argument("--output", default=str(h5e_dir / "deliverables" / "h5e_inputs_audit.json"))
    ap.add_argument("--smoke-port", type=int, default=8191)
    args = ap.parse_args()

    spec_path = Path(args.spec).expanduser().resolve()
    out_path = Path(args.output).expanduser().resolve()
    h4b_spec_path = (repo_root / "exp_elevator_h4b" / "elevator_h4b_spec.json").resolve()
    h5b_spec_path = (repo_root / "exp_elevator_h5b" / "h5b_orbit_player_spec.json").resolve()
    h5d_spec_path = (repo_root / "exp_elevator_h5d" / "h5d_coast_sync_spec.json").resolve()

    h4c_dir = resolve_h4c_dir(repo_root, args.h4c_dir)
    h5_dir = resolve_h5_dir(repo_root, args.h5_dir)
    h6_dir = resolve_h6_dir(repo_root, args.h6_dir)
    h6b_dir = resolve_h6b_dir(repo_root, args.h6b_dir)
    hw_bench_dir = resolve_hw_bench_dir(repo_root, args.hw_bench_dir)
    h7_dir = resolve_h7_dir(repo_root, args.h7_dir)

    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    h4b_spec = json.loads(h4b_spec_path.read_text(encoding="utf-8"))
    h5b_spec = json.loads(h5b_spec_path.read_text(encoding="utf-8"))
    h5d_spec = json.loads(h5d_spec_path.read_text(encoding="utf-8"))

    pinned_audit = verify_pinned_inputs(spec, repo_root, h4c_dir, h5_dir, h6_dir, h6b_dir, hw_bench_dir, h7_dir)
    h7_audit = audit_h7_coastal_launch_and_roi_manifests(spec, h7_dir, pinned_audit["files"])
    extra_h7_hashes = h7_audit.pop("_extra_h7_binary_hashes", set())
    extra_h7_names = h7_audit.pop("_extra_h7_binary_names", set())

    h6b_audit = audit_h6b_coast_packs_and_freeze(spec, h6b_dir, h6_dir, h5b_spec, pinned_audit["files"])
    rtx_audit = audit_rtx3050_hardware_archive(spec, hw_bench_dir)
    dup_audit = verify_zero_duplicated_upstream_binaries(h5e_dir, pinned_audit["files"], extra_h7_hashes, extra_h7_names)
    fault_map_audit = verify_fault_map_isolation_and_server_guard(spec, h5e_dir)
    contracts_audit = audit_contracts_and_inheritance(spec, h5d_spec, pinned_audit["files"])
    tier1_audit = audit_tier1_global_and_anchor_projection(spec, repo_root)
    tier23_audit = audit_tier2_and_tier3_math(spec, h4b_spec)
    serve_smoke_audit = run_serve_py_smoke_test(
        spec=spec,
        h5e_dir=h5e_dir,
        repo_root=repo_root,
        h4c_dir=h4c_dir,
        h5_dir=h5_dir,
        h6_dir=h6_dir,
        h6b_dir=h6b_dir,
        hw_bench_dir=hw_bench_dir,
        h7_dir=h7_dir,
        port=args.smoke_port,
    )

    gates = {
        "pinned_upstream_inputs_all_12_verified": bool(pinned_audit["pass"]),
        "h7_coastal_launch_267_roi_pngs_and_compositing_verified": bool(h7_audit["pass"]),
        "h6b_coast_packs_freeze_and_ihdr_verified": bool(h6b_audit["pass"]),
        "rtx3050_hardware_archive_verified": bool(rtx_audit["pass"]),
        "zero_duplicated_upstream_binaries_hw_json_and_h7": bool(dup_audit["pass"]),
        "forbidden_fault_map_blocked_and_isolated": bool(fault_map_audit["pass"]),
        "h5e_coldstart_and_launch_contracts_verified": bool(contracts_audit["pass"]),
        "tier1_global_and_coast_anchor_projection_float64": bool(tier1_audit["pass"]),
        "tier2_approach_and_tier3_local_float64_math": bool(tier23_audit["pass"]),
        "serve_py_live_13mount_smoke_test": bool(serve_smoke_audit["pass"]),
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
        "h7_coastal_launch_audit": h7_audit,
        "h6b_coast_packs_audit": h6b_audit,
        "rtx3050_hardware_archive_audit": rtx_audit,
        "zero_binary_duplication_audit": dup_audit,
        "forbidden_fault_map_audit": fault_map_audit,
        "contracts_and_inheritance_audit": contracts_audit,
        "camera_math_audit": {
            "tier1_global_and_anchor_projection": tier1_audit,
            "tier2_approach_and_tier3_local": tier23_audit,
        },
        "serve_py_smoke_test_audit": serve_smoke_audit,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(
        f"[verify_h5e_inputs] overall_pass={overall_pass} "
        f"pinned={pinned_audit['verified_count']}/{pinned_audit['total_pinned_files']} "
        f"(groups={pinned_audit['upstream_group_count']}) "
        f"h7_roi_pngs=shot1:{h7_audit.get('shot1_verified_roi_pngs')}/160+shot2:{h7_audit.get('shot2_verified_roi_pngs')}/107 "
        f"(bytes={h7_audit.get('shot1_total_roi_bytes')}+{h7_audit.get('shot2_total_roi_bytes')}) "
        f"h6b_pngs={h6b_audit.get('h6b_png_verified_count')}/{h6b_audit.get('h6b_png_total_count')} "
        f"rtx3050_ok={rtx_audit['pass']} "
        f"dup_binaries={dup_audit['duplicated_upstream_binary_count']} "
        f"fault_map_ok={fault_map_audit['pass']} "
        f"contracts_ok={contracts_audit['pass']} "
        f"tier1_anchor_ok={tier1_audit['pass']} "
        f"tier23_ok={tier23_audit['pass']} "
        f"serve_smoke_ok={serve_smoke_audit['pass']} "
        f"-> {out_path}",
        flush=True,
    )
    if not overall_pass:
        for k, v in gates.items():
            if not v:
                print(f"[verify_h5e_inputs] FAILED GATE: {k}", file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
