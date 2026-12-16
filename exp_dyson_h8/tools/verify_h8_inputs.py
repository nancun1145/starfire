#!/usr/bin/env python3
"""
Starfire Experiment H8 (04-H8-DysonSectorAndFarLod) — Input, Dense 2-Band VBO Math,
Zero-Duplication Guard & Multi-Mount `serve.py` Smoke Auditor.

Verifies:
  1. All pinned in-tree read-only upstream files across `exp_elevator_h4`, `exp_elevator_h5c`,
     `exp_elevator_h5d`, and `exp_elevator_h5e` (exact bytes + SHA-256 + PNG IHDR `512x512`
     for `f3_impasto_brush_512.png`).
  2. Exact dense 2-band instance VBO byte-range math (`512`, `2,048`, `8,192`; `48 B` stride;
     `393,216 B = 384 KiB`; base band `12 x 512 = 6,144`; expansion band `8*171 + 4*170 = 2,048`;
     single-sector `bufferSubData` `24,576 B` in S1/S2 and `32,784 / 32,736 B` in S3; zero overlaps,
     zero gaps across `[0, 393216)`, `untouched_sectors_bytes == 0`, 3x vec4 = 48 B packing).
  3. Coordinate, Views/LOD, Style E Palette (non-neon hex validity), Hard Gates & Counterexamples
     (`CE-H8-1`, `CE-H8-2`) contract consistency.
  4. ZERO copied upstream binaries, textures, JS modules, or specs anywhere inside `exp_dyson_h8/`.
  5. Live smoke test of `exp_dyson_h8/web/serve.py` on transient port `8201`:
       - Spec HTTP 200 + exact SHA-256
       - `f3_impasto_brush_512.png` HTTP 200 + exact bytes & SHA-256
       - `h5c_gpu_bench.js`, `h5d_bench_compare.js`, `h5e_parallel_compile.js` HTTP 200 +
         `application/javascript; charset=utf-8` MIME + exact SHA-256
       - Untouched H5e fallback `/exp_elevator_h5e/web/index.html` HTTP 200 + exact SHA-256
       - Query-preserving 302 redirect `/exp_dyson_h8/?view=a&lod=auto`
       - `?delay_ms=100` latency + `X-H8-Simulated-Delay-Ms: 100` header on `f3_impasto_brush_512.png`
       - Path traversal (`..` and `%2e%2e`) HTTP 404
       - Forbidden fault map HTTP 403

Writes `exp_dyson_h8/deliverables/h8_inputs_audit.json` (`overall_pass: true`).
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import http.client
import json
import math
from pathlib import Path
import struct
import subprocess
import sys
import time
from typing import Any

EXP_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = EXP_ROOT.parent
SPEC_PATH = EXP_ROOT / "h8_dyson_sector_spec.json"
SERVE_SCRIPT = EXP_ROOT / "web" / "serve.py"
DEFAULT_OUT_PATH = EXP_ROOT / "deliverables" / "h8_inputs_audit.json"

DISALLOWED_UPSTREAM_EXTS = {".glb", ".gltf", ".webp", ".blend"}
DISALLOWED_UPSTREAM_BASENAMES = {
    "f3_impasto_brush_512.png",
    "diag_uv_checker_1024.png",
    "coupling_ring_struct_b_1024.png",
    "coupling_ring_fail_climber_shadow_1024.png",
    "planet_albedo_land.webp",
    "h5c_gpu_bench.js",
    "h5d_bench_compare.js",
    "h5e_parallel_compile.js",
    "h5e_glb_worker.js",
    "h5e_h7_launch_controller.js",
    "h5c_gpu_coast_spec.json",
    "h5d_coast_sync_spec.json",
    "h5e_coldstart_launch_spec.json",
    "elevator_spec.json",
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def read_png_ihdr_dimensions(path: Path) -> tuple[int, int]:
    with path.open("rb") as fh:
        hdr = fh.read(24)
    if len(hdr) < 24 or hdr[:8] != b"\x89PNG\r\n\x1a\n" or hdr[12:16] != b"IHDR":
        raise ValueError(f"Invalid PNG header: {path}")
    w, h = struct.unpack(">II", hdr[16:24])
    return int(w), int(h)


def audit_pinned_upstreams(spec: dict[str, Any]) -> tuple[dict[str, Any], set[str]]:
    up = spec.get("pinned_upstream_inputs", {}) or {}
    group_keys = ("exp_elevator_h4", "exp_elevator_h5c", "exp_elevator_h5d", "exp_elevator_h5e")
    groups_report: dict[str, Any] = {}
    pinned_shas: set[str] = set()
    total_files = 0
    verified_count = 0
    failures: list[str] = []

    for gkey in group_keys:
        gspec = up.get(gkey) or {}
        files_spec = gspec.get("files") or []
        g_entries: list[dict[str, Any]] = []
        for item in files_spec:
            total_files += 1
            repo_rel = str(item["repo_rel_path"])
            exp_bytes = int(item["bytes"])
            exp_sha = str(item["sha256"]).lower()
            pinned_shas.add(exp_sha)
            fp = (REPO_ROOT / repo_rel).resolve()
            if not fp.is_file():
                failures.append(f"Missing upstream file: {repo_rel}")
                g_entries.append({
                    "repo_rel_path": repo_rel,
                    "exists": False,
                    "pass": False,
                })
                continue
            act_bytes = fp.stat().st_size
            act_sha = sha256_file(fp)
            extra: dict[str, Any] = {}
            ihdr_ok = True
            if repo_rel.endswith("f3_impasto_brush_512.png"):
                w, h = read_png_ihdr_dimensions(fp)
                extra["png_ihdr"] = [w, h]
                ihdr_ok = (w == 512 and h == 512)
            ok = (act_bytes == exp_bytes and act_sha == exp_sha and ihdr_ok)
            if ok:
                verified_count += 1
            else:
                failures.append(
                    f"Mismatch for {repo_rel}: bytes={act_bytes} (exp {exp_bytes}), sha={act_sha} (exp {exp_sha}), ihdr_ok={ihdr_ok}"
                )
            g_entries.append({
                "repo_rel_path": repo_rel,
                "expected_bytes": exp_bytes,
                "actual_bytes": act_bytes,
                "expected_sha256": exp_sha,
                "actual_sha256": act_sha,
                "role": item.get("role"),
                **extra,
                "pass": ok,
            })
        groups_report[gkey] = {
            "pinned_commit_sha": gspec.get("pinned_commit_sha"),
            "file_count": len(g_entries),
            "verified_count": sum(1 for e in g_entries if e.get("pass")),
            "files": g_entries,
        }

    return {
        "upstream_group_count": len(group_keys),
        "total_pinned_files": total_files,
        "verified_count": verified_count,
        "failures": failures,
        "groups": groups_report,
        "pass": (total_files > 0 and verified_count == total_files and len(failures) == 0),
    }, pinned_shas


def audit_dense_vbo_math(spec: dict[str, Any]) -> dict[str, Any]:
    vbo = spec.get("instancing_and_incremental_vbo_contract", {}) or {}
    max_inst = int(vbo.get("max_instances", 0))
    stride_f = int(vbo.get("instance_stride_floats", 0))
    stride_b = int(vbo.get("instance_stride_bytes", 0))
    total_b = int(vbo.get("total_instance_vbo_bytes", 0))

    attrs = vbo.get("attribute_layout") or []
    attr_packing_ok = (
        len(attrs) == 3
        and [a.get("name") for a in attrs] == ["aInstOrbit0", "aInstOrbit1", "aInstMeta"]
        and [a.get("byte_offset") for a in attrs] == [0, 16, 32]
        and sum(int(a.get("byte_size", 0)) for a in attrs) == 48
        and all(int(a.get("divisor", 0)) == 1 for a in attrs)
    )

    layout = vbo.get("dense_2band_layout", {}) or {}
    base_band = layout.get("base_band", {}) or {}
    exp_band = layout.get("expansion_band", {}) or {}
    ranges = layout.get("per_sector_ranges") or []

    # Verify exact non-overlapping, gap-free coverage of [0, 393216) across 24 slices (12 base + 12 expansion)
    slices: list[tuple[int, int, int, str]] = []
    per_sector_ok = (len(ranges) == 12)
    exp_cursor = 6144

    for k, rec in enumerate(ranges):
        exp_exp_slots = 171 if k < 8 else 170
        exp_base_slot = k * 512
        exp_base_boff = exp_base_slot * 48
        exp_base_blen = 512 * 48
        exp_exp_boff = exp_cursor * 48
        exp_exp_blen = exp_exp_slots * 48
        exp_tot_slots = 512 + exp_exp_slots
        exp_tot_bytes = exp_base_blen + exp_exp_blen

        row_ok = (
            int(rec.get("sector", -1)) == k
            and int(rec.get("base_slot_start", -1)) == exp_base_slot
            and int(rec.get("base_slot_count", -1)) == 512
            and int(rec.get("base_byte_offset", -1)) == exp_base_boff
            and int(rec.get("base_byte_length", -1)) == exp_base_blen
            and int(rec.get("exp_slot_start", -1)) == exp_cursor
            and int(rec.get("exp_slot_count", -1)) == exp_exp_slots
            and int(rec.get("exp_byte_offset", -1)) == exp_exp_boff
            and int(rec.get("exp_byte_length", -1)) == exp_exp_blen
            and int(rec.get("total_sector_slots", -1)) == exp_tot_slots
            and int(rec.get("total_sector_bytes", -1)) == exp_tot_bytes
        )
        if not row_ok:
            per_sector_ok = False
        slices.append((exp_base_boff, exp_base_boff + exp_base_blen, k, "base"))
        slices.append((exp_exp_boff, exp_exp_boff + exp_exp_blen, k, "expansion"))
        exp_cursor += exp_exp_slots

    slices.sort(key=lambda t: t[0])
    contiguous_non_overlapping = (len(slices) == 24 and slices[0][0] == 0 and slices[-1][1] == 393216)
    for idx in range(1, len(slices)):
        if slices[idx - 1][1] != slices[idx][0]:
            contiguous_non_overlapping = False
            break

    # Verify pairwise disjointness between any two distinct sectors k != j
    disjoint_across_sectors = True
    for i in range(len(slices)):
        s0, e0, k0, _ = slices[i]
        for j in range(i + 1, len(slices)):
            s1, e1, k1, _ = slices[j]
            if k0 != k1 and max(s0, s1) < min(e0, e1):
                disjoint_across_sectors = False
                break

    tiers = vbo.get("scale_tiers", {}) or {}
    s1 = tiers.get("S1", {}) or {}
    s2 = tiers.get("S2", {}) or {}
    s3 = tiers.get("S3", {}) or {}
    tiers_ok = (
        s1.get("active_sectors") == 1
        and s1.get("active_instances") == 512
        and s1.get("dense_slot_range") == [0, 512]
        and s1.get("single_sector_subdata_bytes") == 24576
        and s1.get("untouched_sectors_bytes") == 0
        and s2.get("active_sectors") == 4
        and s2.get("active_instances") == 2048
        and s2.get("dense_slot_range") == [0, 2048]
        and s2.get("single_sector_subdata_bytes") == 24576
        and s2.get("untouched_sectors_bytes") == 0
        and s3.get("active_sectors") == 12
        and s3.get("active_instances") == 8192
        and s3.get("dense_slot_range") == [0, 8192]
        and s3.get("single_sector_subdata_bytes_k0_7") == 32784
        and s3.get("single_sector_subdata_bytes_k8_11") == 32736
        and s3.get("untouched_sectors_bytes") == 0
    )

    checks = {
        "max_instances_8192_stride_48B_total_384KiB": (
            max_inst == 8192 and stride_f == 12 and stride_b == 48 and total_b == 393216 and max_inst * stride_b == total_b
        ),
        "attribute_packing_3x_vec4_48B": attr_packing_ok,
        "base_band_6144_plus_expansion_2048_eq_8192": (
            base_band.get("total_slots") == 6144
            and exp_band.get("total_slots") == 2048
            and exp_cursor == 8192
            and int(base_band.get("total_bytes", 0)) + int(exp_band.get("total_bytes", 0)) == 393216
        ),
        "all_12_sector_slices_exact": per_sector_ok,
        "slices_contiguous_non_overlapping_full_vbo": contiguous_non_overlapping,
        "distinct_sectors_strictly_disjoint_0B_untouched": disjoint_across_sectors,
        "scale_tiers_S1_512_S2_2048_S3_8192_exact": tiers_ok,
    }
    return {
        "max_instances": max_inst,
        "stride_bytes": stride_b,
        "total_vbo_bytes": total_b,
        "base_band_slots": base_band.get("total_slots"),
        "expansion_band_slots": exp_band.get("total_slots"),
        "s1_s2_single_sector_subdata_bytes": 24576,
        "s3_single_sector_subdata_bytes": [32784, 32736],
        "checks": checks,
        "pass": all(checks.values()),
    }


def audit_contracts_and_palette(spec: dict[str, Any]) -> dict[str, Any]:
    coord = spec.get("coordinate_and_scale_contract", {}) or {}
    views = (spec.get("views_and_lod_contract", {}) or {}).get("views", {}) or {}
    pal = spec.get("style_e_palette_contract", {}) or {}
    colors = pal.get("colors", {}) or {}
    gates = spec.get("hard_gates", {}) or {}
    ce = spec.get("counterexamples", {}) or {}
    fb = spec.get("fallback_entries", {}) or {}

    expected_hex = {
        "bone_ceramic": "#ddd7c8",
        "ochre_solar": "#c99235",
        "thermal_core": "#b87c2a",
        "radiator_cool_slate": "#2a3a52",
        "deep_space_shadow_fill": "#26446e",
        "power_beam_warm_gold": "#f2c86b",
    }
    palette_hex_ok = all(
        str((colors.get(k) or {}).get("hex", "")).lower() == v for k, v in expected_hex.items()
    ) and (pal.get("no_neon_cyberpunk") is True)

    checks = {
        "coordinate_contract_exact": (
            coord.get("star_center") == [0.0, 0.0, 0.0]
            and float(coord.get("R_star", 0)) == 1.0
            and float(coord.get("R_swarm", 0)) == 3.2
            and coord.get("swarm_radius_range") == [3.02, 3.38]
            and coord.get("inclination_deg_range") == [-34.0, 34.0]
            and int(coord.get("sector_count", 0)) == 12
            and abs(float(coord.get("sector_arc_rad", 0)) - math.pi / 6.0) < 1e-6
        ),
        "views_a_b_c_contract_exact": (
            float((views.get("view_a_far") or {}).get("dist", 0)) == 14.0
            and float((views.get("view_a_far") or {}).get("fovDeg", 0)) == 38.0
            and float((views.get("view_b_mid") or {}).get("dist", 0)) == 5.5
            and float((views.get("view_b_mid") or {}).get("fovDeg", 0)) == 42.0
            and float((views.get("view_c_hero") or {}).get("dist", 0)) == 1.2
            and float((views.get("view_c_hero") or {}).get("fovDeg", 0)) == 46.0
        ),
        "style_e_palette_exact_no_neon": palette_hex_ok,
        "hard_gates_exact": (
            int(gates.get("max_draw_calls", 99)) == 8
            and int(gates.get("max_texture_units_per_pass", 99)) == 16
            and int(gates.get("untouched_sector_subdata_bytes", -1)) == 0
            and gates.get("zero_vbo_vao_rebuild_on_sector_edit") is True
            and gates.get("three_round_zero_handle_growth") is True
            and gates.get("dispose_zero_leak") is True
            and gates.get("bench_schema_version") == "h5c_gpu_bench_report_v1"
        ),
        "counterexamples_ce_h8_1_and_ce_h8_2_present": (
            "CE-H8-1" in ce and "CE-H8-2" in ce
        ),
        "fallback_h5e_entry_present": fb.get("h5e_realtime_player") == "/exp_elevator_h5e/web/index.html",
    }
    return {"checks": checks, "pass": all(checks.values())}


def audit_zero_copied_upstreams(pinned_shas: set[str]) -> dict[str, Any]:
    violations: list[str] = []
    scanned_count = 0
    for fp in sorted(EXP_ROOT.rglob("*")):
        if not fp.is_file():
            continue
        if "__pycache__" in fp.parts or fp.suffix.lower() == ".pyc":
            continue
        scanned_count += 1
        rel = fp.relative_to(EXP_ROOT).as_posix()
        ext = fp.suffix.lower()
        name_l = fp.name.lower()
        if ext in DISALLOWED_UPSTREAM_EXTS or name_l in DISALLOWED_UPSTREAM_BASENAMES:
            violations.append(f"{rel} (disallowed upstream ext/basename)")
            continue
        if sha256_file(fp) in pinned_shas:
            violations.append(f"{rel} (exact SHA-256 duplicate of pinned upstream file)")
    return {
        "scanned_files": scanned_count,
        "violations": violations,
        "pass": len(violations) == 0,
    }


def _http_raw_request(host: str, port: int, method: str, target: str) -> tuple[int, dict[str, str], bytes, float]:
    t0 = time.perf_counter()
    conn = http.client.HTTPConnection(host, port, timeout=10.0)
    try:
        conn.request(method, target)
        resp = conn.getresponse()
        body = resp.read()
        headers = {k.lower(): v for k, v in resp.getheaders()}
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return resp.status, headers, body, round(elapsed_ms, 2)
    finally:
        conn.close()


def smoke_test_serve_py(spec: dict[str, Any], port: int) -> dict[str, Any]:
    cmd = [sys.executable, str(SERVE_SCRIPT), "--host", "127.0.0.1", "--port", str(port)]
    proc = subprocess.Popen(
        cmd,
        cwd=str(EXP_ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        deadline = time.perf_counter() + 10.0
        ready = False
        while time.perf_counter() < deadline:
            if proc.poll() is not None:
                out, err = proc.communicate(timeout=2)
                raise RuntimeError(f"H8 serve.py exited early (rc={proc.returncode}): {out}\n{err}")
            try:
                st, _, _, _ = _http_raw_request("127.0.0.1", port, "GET", "/exp_dyson_h8/h8_dyson_sector_spec.json")
                if st == 200:
                    ready = True
                    break
            except Exception:
                time.sleep(0.08)
        if not ready:
            raise RuntimeError(f"Timed out waiting for H8 serve.py on port {port}")

        spec_sha = sha256_file(SPEC_PATH)
        st_spec, hdr_spec, body_spec, _ = _http_raw_request("127.0.0.1", port, "GET", "/exp_dyson_h8/h8_dyson_sector_spec.json")

        brush_rel = "exp_elevator_h4/assets/textures/f3_impasto_brush_512.png"
        brush_exp_sha = sha256_file(REPO_ROOT / brush_rel)
        brush_exp_bytes = (REPO_ROOT / brush_rel).stat().st_size
        st_brush, hdr_brush, body_brush, _ = _http_raw_request("127.0.0.1", port, "GET", "/" + brush_rel)

        js_targets = [
            "exp_elevator_h5c/web/js/h5c_gpu_bench.js",
            "exp_elevator_h5d/web/js/h5d_bench_compare.js",
            "exp_elevator_h5e/web/js/h5e_parallel_compile.js",
        ]
        js_results: dict[str, Any] = {}
        all_js_ok = True
        for jt in js_targets:
            exp_s = sha256_file(REPO_ROOT / jt)
            st_j, hdr_j, body_j, _ = _http_raw_request("127.0.0.1", port, "GET", "/" + jt)
            ct = hdr_j.get("content-type", "")
            ok_j = (st_j == 200 and sha256_bytes(body_j) == exp_s and "application/javascript" in ct.lower())
            if not ok_j:
                all_js_ok = False
            js_results[jt] = {"status": st_j, "content_type": ct, "bytes": len(body_j), "sha256_match": sha256_bytes(body_j) == exp_s, "ok": ok_j}

        fb_rel = "exp_elevator_h5e/web/index.html"
        fb_exp_sha = sha256_file(REPO_ROOT / fb_rel)
        st_fb, _, body_fb, _ = _http_raw_request("127.0.0.1", port, "GET", "/" + fb_rel)

        st_redir, hdr_redir, _, _ = _http_raw_request("127.0.0.1", port, "GET", "/exp_dyson_h8/?view=a&lod=auto")

        st_delay, hdr_delay, body_delay, elapsed_delay_ms = _http_raw_request(
            "127.0.0.1", port, "GET", "/" + brush_rel + "?delay_ms=100"
        )

        st_trav1, _, _, _ = _http_raw_request("127.0.0.1", port, "GET", "/exp_dyson_h8/../../.git/HEAD")
        st_trav2, _, _, _ = _http_raw_request("127.0.0.1", port, "GET", "/exp_dyson_h8/%2e%2e/%2e%2e/.git/HEAD")

        st_403_get, _, _, _ = _http_raw_request(
            "127.0.0.1", port, "GET", "/exp_elevator_h4c/assets/baked/coupling_ring_fail_climber_shadow_1024.png"
        )
        st_403_head, _, _, _ = _http_raw_request(
            "127.0.0.1", port, "HEAD", "/exp_elevator_h4c/assets/baked/coupling_ring_fail_climber_shadow_1024.png"
        )

        checks = {
            "h8_spec_http_200_exact_sha256": (st_spec == 200 and sha256_bytes(body_spec) == spec_sha),
            "h4_impasto_brush_http_200_exact_bytes_and_sha256": (
                st_brush == 200 and len(body_brush) == brush_exp_bytes and sha256_bytes(body_brush) == brush_exp_sha
            ),
            "upstream_js_mounts_http_200_application_javascript_and_sha256": all_js_ok,
            "h5e_fallback_http_200_exact_sha256": (st_fb == 200 and sha256_bytes(body_fb) == fb_exp_sha),
            "query_preserving_302_redirect": (
                st_redir == 302 and hdr_redir.get("location") == "/exp_dyson_h8/web/index.html?view=a&lod=auto"
            ),
            "delay_ms_100_latency_and_x_h8_header": (
                st_delay == 200
                and len(body_delay) == brush_exp_bytes
                and hdr_delay.get("x-h8-simulated-delay-ms") == "100"
                and elapsed_delay_ms >= 90.0
            ),
            "path_traversal_blocked_404": (st_trav1 == 404 and st_trav2 == 404),
            "forbidden_fault_map_http_403_get_and_head": (st_403_get == 403 and st_403_head == 403),
        }
        return {
            "port": port,
            "spec_content_type": hdr_spec.get("content-type"),
            "brush_content_type": hdr_brush.get("content-type"),
            "brush_bytes": len(body_brush),
            "upstream_js_checks": js_results,
            "redirect_location": hdr_redir.get("location"),
            "delay_ms_100_observed_ms": elapsed_delay_ms,
            "delay_ms_header": hdr_delay.get("x-h8-simulated-delay-ms"),
            "traversal_statuses": [st_trav1, st_trav2],
            "forbidden_403_statuses": [st_403_get, st_403_head],
            "checks": checks,
            "pass": all(checks.values()),
        }
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify Starfire H8 inputs, dense 2-band VBO math, zero-copy guard & serve.py")
    ap.add_argument("--port", type=int, default=8201, help="Transient port for serve.py smoke test (default: 8201)")
    ap.add_argument("--output", type=Path, default=DEFAULT_OUT_PATH, help=f"Output audit JSON path (default: {DEFAULT_OUT_PATH})")
    args = ap.parse_args()

    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))

    pinned_audit, pinned_shas = audit_pinned_upstreams(spec)
    vbo_audit = audit_dense_vbo_math(spec)
    contracts_audit = audit_contracts_and_palette(spec)
    zero_copy_audit = audit_zero_copied_upstreams(pinned_shas)
    serve_audit = smoke_test_serve_py(spec, port=args.port)

    gates = {
        "pinned_in_tree_upstreams_sha256_and_ihdr": pinned_audit["pass"],
        "dense_2band_vbo_512_2048_8192_non_overlapping_math": vbo_audit["pass"],
        "coordinate_views_style_e_hard_gates_and_counterexamples": contracts_audit["pass"],
        "zero_copied_upstream_files_in_exp_dyson_h8": zero_copy_audit["pass"],
        "serve_py_multi_mount_mime_delay_and_security_smoke": serve_audit["pass"],
    }
    overall_pass = all(gates.values())

    report = {
        "schema_version": "1.0.0",
        "experiment_id": spec.get("experiment_id", "H8_DYSON_SECTOR_AND_FAR_LOD"),
        "task_id": spec.get("task_id", "04-H8-DysonSectorAndFarLod"),
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "overall_pass": overall_pass,
        "gates": gates,
        "pinned_upstream_inputs_audit": pinned_audit,
        "dense_vbo_math_audit": vbo_audit,
        "contracts_and_palette_audit": contracts_audit,
        "zero_duplication_audit": zero_copy_audit,
        "serve_py_smoke_test_audit": serve_audit,
    }

    out_path = args.output.resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"=== Starfire H8 Inputs & Serve Audit ({out_path.relative_to(REPO_ROOT)}) ===", flush=True)
    for k, v in gates.items():
        print(f"  [{'PASS' if v else 'FAIL'}] {k}", flush=True)
    print(
        f"  Pinned upstreams: {pinned_audit['verified_count']}/{pinned_audit['total_pinned_files']} "
        f"across {pinned_audit['upstream_group_count']} in-tree groups | "
        f"Zero-copy scanned={zero_copy_audit['scanned_files']} violations={len(zero_copy_audit['violations'])} | "
        f"serve.py delay_100ms={serve_audit['delay_ms_100_observed_ms']} ms | "
        f"OVERALL={'PASS' if overall_pass else 'FAIL'}",
        flush=True,
    )
    return 0 if overall_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
