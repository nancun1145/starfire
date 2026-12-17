#!/usr/bin/env python3
"""
Starfire Experiment H9 (04-H9-DysonStyleEAlignAndSpaceUnified) — Input, H8b Style E Contract,
Dense 2-Band VBO Math, Zero-Duplication Guard & 16-Mount `serve.py` Smoke Auditor.

Verifies:
  1. All pinned in-tree read-only upstream files across 8 groups (`exp_elevator_h4`, `h4b`, `h4d`,
     `h5b`, `h5c`, `h5d`, `h5e`, `exp_dyson_h8`): exact bytes + SHA-256 + PNG IHDR (`512x512` for
     `f3_impasto_brush_512.png`, `1280x720` for H8 View A/C baseline frames).
  2. All pinned external sibling upstream files across 5 groups (`exp_dyson_h8b` 4 files including
     fixed `h6b_shot2_tierC_localEdit_deckUp8m_fixed_720p.png`, `exp_elevator_h6`, `exp_elevator_h6b`
     including legacy flawed `h6b_shot2_tierC_localEdit_deckUp8m_720p.png`, `exp_elevator_h7`, and
     `exp_gpu_bench_hw`): exact bytes + SHA-256 + PNG IHDR (`1280x720` / `1920x1080`) + direct
     parity check against live `h8b_dyson_spec.json` on disk.
  3. Dense 2-band instance VBO non-overlapping math (`8,192 x 48 B = 393,216 B = 384 KiB`, base
     `12x512=6,144`, exp `8x171+4x170=2,048`, 24 contiguous pairwise-disjoint byte slices,
     `S1=512`, `S2=2,048`, `S3=8,192`, `0 B` untouched on other 11 sectors) AND 4-band H8b orbital
     contract + 6 Style E palette anchors + 8 unified `?bench=1` scenario IDs + 16 deliverable frames
     + hard gates + untouched H5e/H8 fallbacks.
  4. ZERO copied upstream binary/texture/JS/spec files anywhere inside `exp_space_h9/`.
  5. Live HTTP smoke test of `exp_space_h9/web/serve.py` on transient port `8211`:
       - `/exp_space_h9/h9_space_unified_spec.json` (HTTP 200 + exact SHA-256)
       - `/exp_dyson_h8b/.../h6b_shot2_tierC_localEdit_deckUp8m_fixed_720p.png` (HTTP 200 + SHA-256)
       - `/exp_dyson_h8b/.../h8b_shot1_tierC_controlledF2_1080p.png` (HTTP 200 + SHA-256)
       - `/exp_elevator_h6b/.../h6b_shot2_tierC_localEdit_deckUp8m_720p.png` (HTTP 200 + SHA-256)
       - `/exp_elevator_h7/deliverables/roi_layers/shot2/roi_manifest.json` (HTTP 200 + SHA-256)
       - `/exp_elevator_h4/assets/textures/f3_impasto_brush_512.png` (HTTP 200 + SHA-256)
       - `/exp_elevator_h5e/web/index.html` & `/exp_dyson_h8/web/index.html` fallbacks (HTTP 200)
       - Worker `.js` MIME (`h5e_glb_worker.js` & shared JS modules -> `application/javascript; charset=utf-8`)
       - `?delay_ms=100` latency (`>= 90 ms`) + `X-H9-Simulated-Delay-Ms` & `X-H5e-Simulated-Delay-Ms`
       - Query-preserving `302` redirect on `/` & `/exp_space_h9/?scene=dyson&bench=1`
       - Path traversal (`..` and `%2e%2e`) -> HTTP 404
       - Forbidden fault map `coupling_ring_fail_climber_shadow_1024.png` -> HTTP 403 (GET & HEAD)

Writes `exp_space_h9/deliverables/h9_inputs_audit.json` (`overall_pass: true`).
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
UPSTREAM_REFS_ROOT = REPO_ROOT.parent / "upstream_refs"
SPEC_PATH = EXP_ROOT / "h9_space_unified_spec.json"
SERVE_SCRIPT = EXP_ROOT / "web" / "serve.py"
DEFAULT_OUT_PATH = EXP_ROOT / "deliverables" / "h9_inputs_audit.json"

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
    "h5e_orbit_launch_player.js",
    "h5e_h7_launch_controller.js",
    "h8b_dyson_spec.json",
    "h8b_shot1_tierc_controlledf2_1080p.png",
    "h8b_shot2_tierc_controlledf2_720p.png",
    "h6b_shot2_tierc_localedit_deckup8m_fixed_720p.png",
    "h6b_shot2_tierc_localedit_deckup8m_720p.png",
    "h5c_gpu_bench_hardware_gpu_2026-12-16t04-20-50-660z.json",
    "h8_dyson_sector_spec.json",
    "h5e_coldstart_launch_spec.json",
    "h5d_coast_sync_spec.json",
    "h5c_gpu_coast_spec.json",
    "elevator_spec.json",
}

EXPECTED_8_BENCH_SCENARIOS = [
    "coast_h5e_fixed_h6b_still",
    "coast_h5e_h7_live_launch",
    "dyson_h9_s1_512_viewB",
    "dyson_h9_s2_2048_viewB",
    "dyson_h9_s3_8192_viewA_lodOff",
    "dyson_h9_s3_8192_viewA_lodOn",
    "dyson_h9_s3_8192_viewB_lodAuto",
    "dyson_h9_s3_8192_viewC_hero",
]

EXPECTED_16_FRAMES = [
    "h9_dyson_viewA_far_8192_lodOn.png",
    "h9_dyson_viewA_far_8192_lodOff.png",
    "h9_dyson_viewA_ce_h8_1_shimmer_noAA.png",
    "h9_dyson_viewB_mid_s1_512.png",
    "h9_dyson_viewB_mid_s2_2048.png",
    "h9_dyson_viewB_mid_s3_8192.png",
    "h9_dyson_viewB_mid_sector3_build50pct.png",
    "h9_dyson_viewB_mid_sector0_ceramic_swap.png",
    "h9_dyson_viewC_hero_closeup.png",
    "h9_dyson_viewC_hero_ceramic_variant.png",
    "h9_coast_shot2_deckUp8m_fixed_h8b.png",
    "h9_coast_shot2_deckUp8m_legacy_h6b.png",
    "h9_coast_h7_live_launch_mid.png",
    "h9_ui_hud_dyson_viewA.png",
    "h9_ui_hud_coast_fixed_h6b.png",
    "h9_ui_hud_unified_bench_8scene.png",
]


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


def resolve_external_file(ref_folder: str, repo_rel: str) -> Path:
    in_repo = (REPO_ROOT / repo_rel).resolve()
    if in_repo.is_file():
        return in_repo
    return (UPSTREAM_REFS_ROOT / ref_folder / repo_rel).resolve()


def _verify_file_entry(fp: Path, item: dict[str, Any], pinned_shas: set[str], failures: list[str]) -> tuple[dict[str, Any], bool]:
    repo_rel = str(item["repo_rel_path"])
    exp_bytes = int(item["bytes"])
    exp_sha = str(item["sha256"]).lower()
    pinned_shas.add(exp_sha)

    if not fp.is_file():
        failures.append(f"Missing upstream file: {repo_rel} (searched {fp})")
        return {"repo_rel_path": repo_rel, "exists": False, "pass": False}, False

    act_bytes = fp.stat().st_size
    act_sha = sha256_file(fp)
    extra: dict[str, Any] = {}
    ihdr_ok = True
    if fp.suffix.lower() == ".png":
        w, h = read_png_ihdr_dimensions(fp)
        extra["png_ihdr"] = [w, h]
        exp_w = item.get("width")
        exp_h = item.get("height")
        if exp_w is not None and exp_h is not None:
            ihdr_ok = (w == int(exp_w) and h == int(exp_h))
        else:
            ihdr_ok = (w > 0 and h > 0)

    ok = (act_bytes == exp_bytes and act_sha == exp_sha and ihdr_ok)
    if not ok:
        failures.append(
            f"Mismatch for {repo_rel}: bytes={act_bytes} (exp {exp_bytes}), "
            f"sha={act_sha} (exp {exp_sha}), ihdr={extra.get('png_ihdr')} (ok={ihdr_ok})"
        )
    return {
        "repo_rel_path": repo_rel,
        "resolved_path": str(fp),
        "expected_bytes": exp_bytes,
        "actual_bytes": act_bytes,
        "expected_sha256": exp_sha,
        "actual_sha256": act_sha,
        "role": item.get("role"),
        **extra,
        "pass": ok,
    }, ok


def audit_pinned_in_tree_upstreams(spec: dict[str, Any], pinned_shas: set[str]) -> dict[str, Any]:
    in_tree = (spec.get("pinned_upstream_inputs") or {}).get("in_tree") or {}
    group_keys = (
        "exp_elevator_h4",
        "exp_elevator_h4b",
        "exp_elevator_h4d",
        "exp_elevator_h5b",
        "exp_elevator_h5c",
        "exp_elevator_h5d",
        "exp_elevator_h5e",
        "exp_dyson_h8",
    )
    groups_report: dict[str, Any] = {}
    total_files = 0
    verified_count = 0
    failures: list[str] = []

    for gkey in group_keys:
        gspec = in_tree.get(gkey) or {}
        files_spec = gspec.get("files") or []
        g_entries: list[dict[str, Any]] = []
        for item in files_spec:
            total_files += 1
            fp = (REPO_ROOT / str(item["repo_rel_path"])).resolve()
            entry, ok = _verify_file_entry(fp, item, pinned_shas, failures)
            if ok:
                verified_count += 1
            g_entries.append(entry)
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
    }


def audit_pinned_external_upstreams(spec: dict[str, Any], pinned_shas: set[str]) -> dict[str, Any]:
    ext = (spec.get("pinned_upstream_inputs") or {}).get("external_sibling_refs") or {}
    group_keys = (
        "exp_dyson_h8b",
        "exp_elevator_h6",
        "exp_elevator_h6b",
        "exp_elevator_h7",
        "exp_gpu_bench_hw",
    )
    groups_report: dict[str, Any] = {}
    total_files = 0
    verified_count = 0
    failures: list[str] = []

    for gkey in group_keys:
        gspec = ext.get(gkey) or {}
        ref_folder = str(gspec.get("upstream_ref_folder", ""))
        files_spec = gspec.get("files") or []
        g_entries: list[dict[str, Any]] = []
        for item in files_spec:
            total_files += 1
            fp = resolve_external_file(ref_folder, str(item["repo_rel_path"]))
            entry, ok = _verify_file_entry(fp, item, pinned_shas, failures)
            if ok:
                verified_count += 1
            g_entries.append(entry)
        groups_report[gkey] = {
            "pinned_commit_sha": gspec.get("pinned_commit_sha"),
            "upstream_ref_folder": ref_folder,
            "file_count": len(g_entries),
            "verified_count": sum(1 for e in g_entries if e.get("pass")),
            "files": g_entries,
        }

    # Verify live H8b spec parity with H9 4-band orbital contract & 6 Style E palette anchors
    h8b_spec_fp = resolve_external_file("h8b_61665ad", "exp_dyson_h8b/exchange/dyson_h8b_v1/h8b_dyson_spec.json")
    h8b_spec_parity_ok = False
    h8b_parity_detail: dict[str, Any] = {}
    if h8b_spec_fp.is_file():
        live_h8b = json.loads(h8b_spec_fp.read_text(encoding="utf-8"))
        live_bands = (live_h8b.get("shared_coordinate_system") or {}).get("orbital_bands") or []
        spec_bands = (spec.get("coordinate_and_orbital_bands_contract") or {}).get("orbital_bands") or []
        bands_match = (len(live_bands) == 4 and len(spec_bands) == 4)
        for lb, sb in zip(live_bands, spec_bands):
            if not (
                lb.get("name") == sb.get("name")
                and abs(float(lb.get("radius", 0)) - float(sb.get("radius", -1))) < 1e-6
                and abs(float(lb.get("inclination_deg", 0)) - float(sb.get("inclination_deg", -999))) < 1e-6
                and abs(float(lb.get("phase_offset_deg", 0)) - float(sb.get("phase_offset_deg", -999))) < 1e-6
            ):
                bands_match = False

        live_pal = (live_h8b.get("color_and_style") or {}).get("palette_anchors") or {}
        spec_pal = (spec.get("style_e_palette_contract") or {}).get("palette_anchors") or {}
        palette_match = (live_pal == spec_pal and len(live_pal) == 6)

        h8b_spec_parity_ok = bands_match and palette_match
        h8b_parity_detail = {
            "orbital_bands_4_exact_match": bands_match,
            "style_e_palette_6_exact_match": palette_match,
        }
        if not h8b_spec_parity_ok:
            failures.append(f"Live h8b_dyson_spec.json parity mismatch: {h8b_parity_detail}")

    # Verify H7 shot1/shot2 active ROI PNG layers exist on disk and match manifest bytes
    h7_roi_ok = True
    h7_roi_summary: dict[str, Any] = {}
    for shot in ("shot1", "shot2"):
        mf_path = resolve_external_file("h7_587c8df", f"exp_elevator_h7/deliverables/roi_layers/{shot}/roi_manifest.json")
        if mf_path.is_file():
            mf = json.loads(mf_path.read_text(encoding="utf-8"))
            h7_root = mf_path.parents[3]
            frames_list = mf.get("frames") or []
            active_pngs = 0
            verified_bytes = 0
            missing_or_bad = 0
            for f in frames_list:
                for lkey in ("climber_roi", "shadow_roi", "refl_roi"):
                    linfo = f.get(lkey)
                    if isinstance(linfo, dict) and linfo.get("file"):
                        active_pngs += 1
                        lfp = (h7_root / str(linfo["file"])).resolve()
                        exp_b = int(linfo.get("bytes", -1))
                        if lfp.is_file() and lfp.stat().st_size == exp_b:
                            verified_bytes += exp_b
                        else:
                            missing_or_bad += 1
            exp_total_b = int((mf.get("runtime_tight_roi_bytes") or {}).get("all_dynamic_layers_total_bytes", -1))
            shot_ok = (active_pngs > 0 and missing_or_bad == 0 and verified_bytes == exp_total_b)
            if not shot_ok:
                h7_roi_ok = False
                failures.append(
                    f"H7 {shot} ROI mismatch: active={active_pngs}, bad={missing_or_bad}, bytes={verified_bytes} (exp {exp_total_b})"
                )
            h7_roi_summary[shot] = {
                "frame_entries": len(frames_list),
                "active_layer_pngs": active_pngs,
                "verified_bytes": verified_bytes,
                "expected_bytes": exp_total_b,
                "pass": shot_ok,
            }
        else:
            h7_roi_ok = False
            failures.append(f"Missing H7 {shot} roi_manifest.json")

    return {
        "upstream_group_count": len(group_keys),
        "total_pinned_files": total_files,
        "verified_count": verified_count,
        "h8b_live_spec_parity": h8b_parity_detail,
        "h7_roi_manifest_summary": h7_roi_summary,
        "failures": failures,
        "groups": groups_report,
        "pass": (
            total_files > 0
            and verified_count == total_files
            and h8b_spec_parity_ok
            and h7_roi_ok
            and len(failures) == 0
        ),
    }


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
        "s1_s2_single_sector_subdata_bytes": 24576,
        "s3_single_sector_subdata_bytes": [32784, 32736],
        "checks": checks,
        "pass": all(checks.values()),
    }


def audit_h9_contracts_and_palette(spec: dict[str, Any]) -> dict[str, Any]:
    coord = spec.get("coordinate_and_orbital_bands_contract", {}) or {}
    bands = coord.get("orbital_bands") or []
    pal = spec.get("style_e_palette_contract", {}) or {}
    colors = pal.get("colors", {}) or {}
    anchors = pal.get("palette_anchors", {}) or {}
    gates = spec.get("hard_gates", {}) or {}
    fb = spec.get("fallback_entries", {}) or {}
    hub = spec.get("unified_space_hub_and_bench_contract", {}) or {}
    hotswap = spec.get("h6b_shot2_fixed_hotswap_contract", {}) or {}

    expected_bands = [
        ("Band_A_Eq", 3.20, 0.0, 0.0),
        ("Band_B_IncP24", 3.06, 24.0, 15.0),
        ("Band_C_IncM28", 3.36, -28.0, -12.0),
        ("Band_D_PolarP52", 3.16, 52.0, 7.5),
    ]
    bands_ok = len(bands) == 4 and all(
        b.get("name") == en
        and abs(float(b.get("radius", 0)) - er) < 1e-6
        and abs(float(b.get("inclination_deg", 0)) - ei) < 1e-6
        and abs(float(b.get("phase_offset_deg", 0)) - ep) < 1e-6
        for b, (en, er, ei, ep) in zip(bands, expected_bands)
    )

    expected_palette = {
        "bone_white_ceramic": ("#ded6c4", [0.87, 0.84, 0.77], "bone_white_ceramic_srgb"),
        "ochre_gold_sail": ("#db9429", [0.86, 0.58, 0.16], "ochre_gold_sail_srgb"),
        "dark_truss_graphite": ("#383d4a", [0.22, 0.24, 0.29], "dark_truss_graphite_srgb"),
        "solar_core": ("#ffe8ad", [1.0, 0.91, 0.68], "solar_core_srgb"),
        "solar_corona_amber": ("#f58524", [0.96, 0.52, 0.14], "solar_corona_amber_srgb"),
        "cosmic_shadow_cobalt": ("#0f2145", [0.06, 0.13, 0.27], "cosmic_shadow_cobalt_srgb"),
    }
    palette_ok = (pal.get("no_neon_cyberpunk") is True) and all(
        str((colors.get(k) or {}).get("hex", "")).lower() == hx
        and (colors.get(k) or {}).get("srgb_norm") == srgb
        and anchors.get(flat_k) == srgb
        for k, (hx, srgb, flat_k) in expected_palette.items()
    )

    bench_ids = [s.get("scenarioId") for s in (hub.get("unified_8_bench_scenarios") or []) if isinstance(s, dict)]
    frames_spec = spec.get("deliverable_frames") or []

    checks = {
        "identity_and_lineage_exact": (
            spec.get("experiment_id") == "H9_DYSON_STYLE_E_ALIGN_AND_SPACE_UNIFIED"
            and spec.get("task_id") == "04-H9-DysonStyleEAlignAndSpaceUnified"
            and spec.get("target_branch") == "exp/space-h9-unified"
            and spec.get("parent_commit") == "bea1faa247257715822f5e69a6d18ebe710391c5"
            and spec.get("coast_parent_commit") == "7ef1871c059fd322dd755de389cd9bfd98ae966e"
        ),
        "four_band_h8b_orbital_contract_exact": (
            bands_ok
            and coord.get("star_center") == [0.0, 0.0, 0.0]
            and float(coord.get("R_star", 0)) == 1.0
            and float(coord.get("R_swarm", 0)) == 3.2
            and int(coord.get("longitude_sectors", 0)) == 12
            and abs(float(coord.get("sector_arc_rad", 0)) - math.pi / 6.0) < 1e-6
        ),
        "six_style_e_palette_anchors_exact_no_neon": palette_ok,
        "h6b_shot2_fixed_hotswap_sha256_exact": (
            (hotswap.get("fixed_h8b_plate") or {}).get("bytes") == 1744808
            and (hotswap.get("fixed_h8b_plate") or {}).get("sha256") == "b529a763f85b0cf0e2d82cd0b51c1f4615113eda9dcb81d1297c3bc085a544f2"
            and (hotswap.get("legacy_h6b_flawed_plate") or {}).get("bytes") == 1726787
        ),
        "hard_gates_exact": (
            int(gates.get("max_draw_calls", 99)) == 8
            and int(gates.get("max_texture_units_per_pass", 99)) == 16
            and int(gates.get("untouched_sector_subdata_bytes", -1)) == 0
            and gates.get("zero_vbo_vao_rebuild_on_sector_edit") is True
            and float(gates.get("viewA_shimmer_laplacian_rms_max", 99)) == 10.0
            and float(gates.get("ce_h8_1_shimmer_ratio_min", 0)) == 10.0
            and float(gates.get("viewA_lod2_speedup_min", 0)) == 10.0
            and float(gates.get("viewA_lod2_tri_reduction_min", 0)) == 10.0
            and gates.get("three_round_coast_dyson_zero_handle_growth") is True
            and gates.get("dispose_zero_leak") is True
            and int(gates.get("bench_scenario_count", 0)) == 8
            and gates.get("bench_schema_version") == "h5c_gpu_bench_report_v1"
        ),
        "unified_8_bench_scenarios_exact": bench_ids == EXPECTED_8_BENCH_SCENARIOS,
        "deliverable_16_frames_exact": frames_spec == EXPECTED_16_FRAMES,
        "untouched_h5e_and_h8_fallbacks_present": (
            fb.get("h5e_realtime_player") == "/exp_elevator_h5e/web/index.html"
            and fb.get("h8_dyson_player") == "/exp_dyson_h8/web/index.html"
        ),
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
                raise RuntimeError(f"H9 serve.py exited early (rc={proc.returncode}): {out}\n{err}")
            try:
                st, _, _, _ = _http_raw_request("127.0.0.1", port, "GET", "/exp_space_h9/h9_space_unified_spec.json")
                if st == 200:
                    ready = True
                    break
            except Exception:
                time.sleep(0.08)
        if not ready:
            raise RuntimeError(f"Timed out waiting for H9 serve.py on port {port}")

        # 1. H9 spec
        spec_sha = sha256_file(SPEC_PATH)
        st_spec, hdr_spec, body_spec, _ = _http_raw_request("127.0.0.1", port, "GET", "/exp_space_h9/h9_space_unified_spec.json")

        # 2. H8b fixed Shot 2 +8m plate & Shot 1 benchmark still
        h8b_fix_rel = "exp_dyson_h8b/exchange/dyson_h8b_v1/media/h6b_shot2_fix/h6b_shot2_tierC_localEdit_deckUp8m_fixed_720p.png"
        h8b_fix_fp = resolve_external_file("h8b_61665ad", h8b_fix_rel)
        st_h8b_fix, hdr_h8b_fix, body_h8b_fix, _ = _http_raw_request("127.0.0.1", port, "GET", "/" + h8b_fix_rel)

        h8b_s1_rel = "exp_dyson_h8b/exchange/dyson_h8b_v1/media/dyson_stills/h8b_shot1_tierC_controlledF2_1080p.png"
        h8b_s1_fp = resolve_external_file("h8b_61665ad", h8b_s1_rel)
        st_h8b_s1, _, body_h8b_s1, _ = _http_raw_request("127.0.0.1", port, "GET", "/" + h8b_s1_rel)

        # 3. Legacy H6b Shot 2 +8m plate
        h6b_leg_rel = "exp_elevator_h6b/exchange/elevator_h6b_v1/media/frames/h6b_shot2_tierC_localEdit_deckUp8m_720p.png"
        h6b_leg_fp = resolve_external_file("h6b_3fce90c", h6b_leg_rel)
        st_h6b_leg, _, body_h6b_leg, _ = _http_raw_request("127.0.0.1", port, "GET", "/" + h6b_leg_rel)

        # 4. H7 Shot 2 ROI manifest
        h7_mf_rel = "exp_elevator_h7/deliverables/roi_layers/shot2/roi_manifest.json"
        h7_mf_fp = resolve_external_file("h7_587c8df", h7_mf_rel)
        st_h7_mf, _, body_h7_mf, _ = _http_raw_request("127.0.0.1", port, "GET", "/" + h7_mf_rel)

        # 5. H4 brush texture
        brush_rel = "exp_elevator_h4/assets/textures/f3_impasto_brush_512.png"
        brush_fp = REPO_ROOT / brush_rel
        st_brush, _, body_brush, _ = _http_raw_request("127.0.0.1", port, "GET", "/" + brush_rel)

        # 6. Untouched H5e & H8 fallback HTMLs
        h5e_fb_rel = "exp_elevator_h5e/web/index.html"
        st_h5e_fb, _, body_h5e_fb, _ = _http_raw_request("127.0.0.1", port, "GET", "/" + h5e_fb_rel)
        h8_fb_rel = "exp_dyson_h8/web/index.html"
        st_h8_fb, _, body_h8_fb, _ = _http_raw_request("127.0.0.1", port, "GET", "/" + h8_fb_rel)

        # 7. Worker JS & shared JS MIME integrity
        js_targets = [
            "exp_elevator_h5e/web/js/h5e_glb_worker.js",
            "exp_elevator_h5e/web/js/h5e_parallel_compile.js",
            "exp_elevator_h5c/web/js/h5c_gpu_bench.js",
            "exp_elevator_h5d/web/js/h5d_bench_compare.js",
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
            js_results[jt] = {
                "status": st_j,
                "content_type": ct,
                "bytes": len(body_j),
                "sha256_match": sha256_bytes(body_j) == exp_s,
                "ok": ok_j,
            }

        # 8. Query-preserving 302 redirects
        st_redir_root, hdr_redir_root, _, _ = _http_raw_request("127.0.0.1", port, "GET", "/?scene=coast")
        st_redir_h9, hdr_redir_h9, _, _ = _http_raw_request("127.0.0.1", port, "GET", "/exp_space_h9/?scene=dyson&bench=1")

        # 9. ?delay_ms=100 latency + both headers
        st_delay, hdr_delay, body_delay, elapsed_delay_ms = _http_raw_request(
            "127.0.0.1", port, "GET", "/" + h8b_fix_rel + "?delay_ms=100"
        )

        # 10. Path traversal -> 404
        st_trav1, _, _, _ = _http_raw_request("127.0.0.1", port, "GET", "/exp_space_h9/../../.git/HEAD")
        st_trav2, _, _, _ = _http_raw_request("127.0.0.1", port, "GET", "/exp_space_h9/%2e%2e/%2e%2e/.git/HEAD")

        # 11. Forbidden fault map -> 403 (GET & HEAD)
        st_403_get, _, _, _ = _http_raw_request(
            "127.0.0.1", port, "GET", "/exp_elevator_h4c/assets/baked/coupling_ring_fail_climber_shadow_1024.png"
        )
        st_403_head, _, _, _ = _http_raw_request(
            "127.0.0.1", port, "HEAD", "/exp_elevator_h4c/assets/baked/coupling_ring_fail_climber_shadow_1024.png"
        )

        checks = {
            "h9_spec_http_200_exact_sha256": (st_spec == 200 and sha256_bytes(body_spec) == spec_sha),
            "h8b_fixed_shot2_deckUp8m_http_200_exact_sha256": (
                st_h8b_fix == 200 and len(body_h8b_fix) == h8b_fix_fp.stat().st_size and sha256_bytes(body_h8b_fix) == sha256_file(h8b_fix_fp)
            ),
            "h8b_shot1_1080p_http_200_exact_sha256": (
                st_h8b_s1 == 200 and len(body_h8b_s1) == h8b_s1_fp.stat().st_size and sha256_bytes(body_h8b_s1) == sha256_file(h8b_s1_fp)
            ),
            "h6b_legacy_shot2_deckUp8m_http_200_exact_sha256": (
                st_h6b_leg == 200 and len(body_h6b_leg) == h6b_leg_fp.stat().st_size and sha256_bytes(body_h6b_leg) == sha256_file(h6b_leg_fp)
            ),
            "h7_shot2_roi_manifest_http_200_exact_sha256": (
                st_h7_mf == 200 and len(body_h7_mf) == h7_mf_fp.stat().st_size and sha256_bytes(body_h7_mf) == sha256_file(h7_mf_fp)
            ),
            "h4_impasto_brush_http_200_exact_sha256": (
                st_brush == 200 and len(body_brush) == brush_fp.stat().st_size and sha256_bytes(body_brush) == sha256_file(brush_fp)
            ),
            "h5e_fallback_http_200_exact_sha256": (
                st_h5e_fb == 200 and sha256_bytes(body_h5e_fb) == sha256_file(REPO_ROOT / h5e_fb_rel)
            ),
            "h8_fallback_http_200_exact_sha256": (
                st_h8_fb == 200 and sha256_bytes(body_h8_fb) == sha256_file(REPO_ROOT / h8_fb_rel)
            ),
            "worker_and_shared_js_application_javascript_mime_and_sha256": all_js_ok,
            "query_preserving_302_redirects": (
                st_redir_root == 302
                and hdr_redir_root.get("location") == "/exp_space_h9/web/index.html?scene=coast"
                and st_redir_h9 == 302
                and hdr_redir_h9.get("location") == "/exp_space_h9/web/index.html?scene=dyson&bench=1"
            ),
            "delay_ms_100_latency_and_x_h9_h5e_headers": (
                st_delay == 200
                and len(body_delay) == h8b_fix_fp.stat().st_size
                and hdr_delay.get("x-h9-simulated-delay-ms") == "100"
                and hdr_delay.get("x-h5e-simulated-delay-ms") == "100"
                and elapsed_delay_ms >= 90.0
            ),
            "path_traversal_blocked_404": (st_trav1 == 404 and st_trav2 == 404),
            "forbidden_fault_map_http_403_get_and_head": (st_403_get == 403 and st_403_head == 403),
        }
        return {
            "port": port,
            "spec_content_type": hdr_spec.get("content-type"),
            "h8b_fixed_content_type": hdr_h8b_fix.get("content-type"),
            "h8b_fixed_bytes": len(body_h8b_fix),
            "worker_and_js_checks": js_results,
            "redirect_locations": [hdr_redir_root.get("location"), hdr_redir_h9.get("location")],
            "delay_ms_100_observed_ms": elapsed_delay_ms,
            "delay_ms_headers": {
                "x-h9-simulated-delay-ms": hdr_delay.get("x-h9-simulated-delay-ms"),
                "x-h5e-simulated-delay-ms": hdr_delay.get("x-h5e-simulated-delay-ms"),
            },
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
    ap = argparse.ArgumentParser(
        description="Verify Starfire H9 pinned in-tree & external refs, H8b Style E contract, dense 2-band VBO math, zero-copy guard & 16-mount serve.py"
    )
    ap.add_argument("--port", type=int, default=8211, help="Transient port for serve.py smoke test (default: 8211)")
    ap.add_argument("--output", type=Path, default=DEFAULT_OUT_PATH, help=f"Output audit JSON path (default: {DEFAULT_OUT_PATH})")
    args = ap.parse_args()

    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    pinned_shas: set[str] = set()

    in_tree_audit = audit_pinned_in_tree_upstreams(spec, pinned_shas)
    external_audit = audit_pinned_external_upstreams(spec, pinned_shas)
    vbo_audit = audit_dense_vbo_math(spec)
    contracts_audit = audit_h9_contracts_and_palette(spec)
    zero_copy_audit = audit_zero_copied_upstreams(pinned_shas)
    serve_audit = smoke_test_serve_py(spec, port=args.port)

    gates = {
        "pinned_in_tree_upstreams_sha256_and_ihdr": in_tree_audit["pass"],
        "pinned_external_h8b_h6_h6b_h7_hw_sha256_ihdr_and_parity": external_audit["pass"],
        "dense_2band_vbo_512_2048_8192_non_overlapping_math": vbo_audit["pass"],
        "h9_4band_style_e_hotswap_8bench_16frames_and_hard_gates": contracts_audit["pass"],
        "zero_copied_upstream_files_in_exp_space_h9": zero_copy_audit["pass"],
        "serve_py_16mount_mime_delay_and_security_smoke": serve_audit["pass"],
    }
    overall_pass = all(gates.values())

    report = {
        "schema_version": "1.0.0",
        "experiment_id": spec.get("experiment_id", "H9_DYSON_STYLE_E_ALIGN_AND_SPACE_UNIFIED"),
        "task_id": spec.get("task_id", "04-H9-DysonStyleEAlignAndSpaceUnified"),
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "overall_pass": overall_pass,
        "gates": gates,
        "in_tree_upstreams_audit": in_tree_audit,
        "external_sibling_upstreams_audit": external_audit,
        "dense_vbo_math_audit": vbo_audit,
        "contracts_and_palette_audit": contracts_audit,
        "zero_duplication_audit": zero_copy_audit,
        "serve_py_smoke_test_audit": serve_audit,
    }

    out_path = args.output.resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"=== Starfire H9 Inputs & Serve Audit ({out_path.relative_to(REPO_ROOT)}) ===", flush=True)
    for k, v in gates.items():
        print(f"  [{'PASS' if v else 'FAIL'}] {k}", flush=True)
    print(
        f"  In-tree pinned: {in_tree_audit['verified_count']}/{in_tree_audit['total_pinned_files']} ({in_tree_audit['upstream_group_count']} groups) | "
        f"External pinned: {external_audit['verified_count']}/{external_audit['total_pinned_files']} ({external_audit['upstream_group_count']} groups) | "
        f"Zero-copy scanned={zero_copy_audit['scanned_files']} violations={len(zero_copy_audit['violations'])} | "
        f"serve.py delay_100ms={serve_audit['delay_ms_100_observed_ms']} ms | "
        f"OVERALL={'PASS' if overall_pass else 'FAIL'}",
        flush=True,
    )
    return 0 if overall_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
