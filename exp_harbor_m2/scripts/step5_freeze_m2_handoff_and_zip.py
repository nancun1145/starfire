#!/usr/bin/env python3
"""
exp_harbor_m2 / scripts / step5_freeze_m2_handoff_and_zip.py
1. Computes exact apples-to-apples M1 vs M2 storage & cost breakdown (reused vs rebaked,
   runtime-required vs production/review-only over the exact same 109-frame scope).
2. Populates exchange/dual_motion_m2_v1/ and generates freeze.json (version, input commits &
   hashes, coordinate & color conventions, supported scope, relative paths, bytes, SHA-256,
   and purpose — strictly excluding freeze.json itself).
3. Archives parity reference PNGs for the 5 browser QA frames into qa/parity_refs/ and removes
   redundant temporary full-frame PNG caches (data/_comp_*) before packing the standalone ZIP.
4. Packs downloadable ZIP (--zip-out), verifies testzip() == None, and prints exact SHA-256.
"""
import argparse
import hashlib
import json
import platform
import shutil
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import av
import numpy as np
import PIL

ALL_109_FRAMES = [0, 30] + list(range(60, 165)) + [204, 239]
CRATE_PRE_62 = [f for f in ALL_109_FRAMES if f <= 119]
CRATE_POST_17 = list(range(120, 137))
SHIP_35 = sorted(set(min(f, 92) for f in ALL_109_FRAMES))


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def dir_bytes(p: Path) -> int:
    if not p.exists():
        return 0
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def files_bytes(d: Path, names: list[str]) -> int:
    return sum((d / n).stat().st_size for n in names if (d / n).exists())


def copy_file(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def copy_tree_files(src_dir: Path, dst_dir: Path):
    for p in sorted(src_dir.rglob("*")):
        if p.is_file():
            rel = p.relative_to(src_dir)
            copy_file(p, dst_dir / rel)


def purpose_for(rel_str: str) -> str:
    if rel_str.startswith("scene/"):
        return "Unified dual-camera Blender scene (M1 shared proxy + E5 worker + E6 26-bone & crate actions)"
    if rel_str.startswith("m2_lookback_dynamic/worker_rgba/"):
        return "Rebaked Cam_M1_Lookback E6 worker 4-spp straight RGBA (runtime-required)"
    if rel_str.startswith("m2_lookback_dynamic/worker_rg16/"):
        return "Rebaked Cam_M1_Lookback E6 worker 0-AA RG16+ID depth/ID (runtime-required)"
    if rel_str.startswith("m2_lookback_dynamic/crate_rgba/"):
        return "Rebaked Cam_M1_Lookback E6 pre-release crate (f000,f030,f060..f119) 4-spp straight RGBA (runtime-required)"
    if rel_str.startswith("m2_lookback_dynamic/crate_rg16/"):
        return "Rebaked Cam_M1_Lookback E6 pre-release crate (f000,f030,f060..f119) 0-AA RG16+ID (runtime-required)"
    if rel_str.startswith("m2_lookback_dynamic/deck_A_T3_alpha/"):
        return "Rebaked Cam_M1_Lookback T3 union raytraced deck shadow alpha (runtime-required, zero double-shadow)"
    if rel_str.startswith("meta/"):
        return "Frozen audit, camera, manifest, browser QA, storage/cost, or environment lock metadata"
    if rel_str.startswith("movies/"):
        return "Unmarked 1.0x (24 fps) H.264 review movie (review-only, not shipped as game runtime)"
    if rel_str.startswith("stills/"):
        return "Sampled standalone still frame (f000/f030/f204/f239, review-only)"
    if rel_str.startswith("qa/boards/"):
        return "Visual inspection comparison board or failure-case proof (review-only)"
    if rel_str.startswith("qa/failure_case_e2_f111/"):
        return "Deliberate legacy-E2 f111 failure-case pose detection record (QA evidence)"
    if rel_str.startswith("replay/"):
        return "Standalone offline dual-camera interactive replay entry & config"
    if rel_str.startswith("scripts/"):
        return "Zero-hardcoded-path reproducible M2 pipeline script"
    return "Frozen M2 handoff artifact"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--m1-dir", type=Path, required=True)
    ap.add_argument("--e6-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--zip-out", type=Path, required=True)
    ap.add_argument("--skip-clean-tmp", action="store_true")
    args = ap.parse_args()

    m1_dir = args.m1_dir.resolve()
    e6_dir = args.e6_dir.resolve()
    out_dir = args.out_dir.resolve()
    zip_out = args.zip_out.resolve()

    m1_v1 = m1_dir / "exchange/lookback_m1_v1"
    e6_v1 = e6_dir / "exchange/motion_e6_v1"

    # 1. Preserve 5-frame browser parity refs into qa/parity_refs/ before optionally cleaning temporary _comp_* caches
    parity_dir = out_dir / "qa/parity_refs"
    parity_dir.mkdir(parents=True, exist_ok=True)
    for f in (111, 120, 130, 136, 161):
        p_w = out_dir / f"data/_comp_e6_work/f{f:03d}.png"
        p_l = out_dir / f"data/_comp_m2_lookback/f{f:03d}.png"
        if p_w.exists():
            copy_file(p_w, parity_dir / f"work_f{f:03d}.png")
        if p_l.exists():
            copy_file(p_l, parity_dir / f"lookback_f{f:03d}.png")

    if not args.skip_clean_tmp:
        for tmp_name in ("_comp_m2_lookback", "_comp_e6_work", "_comp_m1_old_lookback"):
            tp = out_dir / "data" / tmp_name
            if tp.exists():
                shutil.rmtree(tp)

    # 2. Exact apples-to-apples M1 vs M2 storage & cost metrics (same 109-frame scope!)
    m1_cost = json.loads((m1_v1 / "meta/m1_storage_and_cost_metrics.json").read_text(encoding="utf-8"))
    m1_man = json.loads((m1_v1 / "meta/m1_dynamic_manifest.json").read_text(encoding="utf-8"))
    m2_ren = json.loads((out_dir / "data/m2_render_manifest.json").read_text(encoding="utf-8"))
    m2_in = json.loads((out_dir / "qa/m2_input_and_camera_audit.json").read_text(encoding="utf-8"))
    m2_f109 = json.loads((out_dir / "qa/m2_full109_audit.json").read_text(encoding="utf-8"))
    m2_bqa = json.loads((out_dir / "qa/m2_browser_qa.json").read_text(encoding="utf-8"))

    m2_dyn = out_dir / "layers/m2_lookback_dynamic"
    staged = out_dir / "layers/replay_staged"

    # Lookback camera (109f) exact breakdown: REBAKED vs REUSED
    lb_rebaked = {
        "worker_rgba_109f": dir_bytes(m2_dyn / "worker_rgba"),
        "worker_rg16_109f": dir_bytes(m2_dyn / "worker_rg16"),
        "crate_pre_rgba_62f": dir_bytes(m2_dyn / "crate_rgba"),
        "crate_pre_rg16_62f": dir_bytes(m2_dyn / "crate_rg16"),
        "deck_A_T3_alpha_109f": dir_bytes(m2_dyn / "deck_A_T3_alpha"),
    }
    lb_rebaked_total = sum(lb_rebaked.values())

    lb_reused = {
        "static_plate_png": (staged / "m1_static/m1_plate.png").stat().st_size,
        "static_rg16_id_png": (staged / "m1_static/static_rg16_id.png").stat().st_size,
        "ship_rgba_35f": dir_bytes(staged / "m1_reused_dynamic/ship_rgba"),
        "ship_rg16_35f": dir_bytes(staged / "m1_reused_dynamic/ship_rg16"),
        "water_V2_rgba_109f": dir_bytes(staged / "m1_reused_dynamic/water_V2_rgba"),
        "crate_post_rgba_17f": dir_bytes(staged / "m1_reused_dynamic/crate_post_rgba"),
        "crate_post_rg16_17f": dir_bytes(staged / "m1_reused_dynamic/crate_post_rg16"),
    }
    lb_reused_total = sum(lb_reused.values())
    lb_full_runtime_total = lb_rebaked_total + lb_reused_total

    # Work camera (Cam_E0_Work, 109f) breakdown for completeness (already delivered in E6; 0 extra download if player has E6!)
    wk_e6_motion_delta_109f = {
        "worker_rgba_109f": dir_bytes(staged / "work_e6_dynamic/worker_rgba"),
        "worker_rg16_109f": dir_bytes(staged / "work_e6_dynamic/worker_rg16"),
        "crate_pre_rgba_62f": dir_bytes(staged / "work_e6_dynamic/crate_pre_rgba"),
        "crate_pre_rg16_62f": dir_bytes(staged / "work_e6_dynamic/crate_pre_rg16"),
        "deck_A_T3_alpha_109f": dir_bytes(staged / "work_e6_dynamic/deck_A_T3_alpha"),
    }
    wk_e6_reused_109f = {
        "static_plate_png": (staged / "work_e6_static/plate.png").stat().st_size,
        "static_rg16_id_png": (staged / "work_e6_static/static_rg16_id.png").stat().st_size,
        "ship_rgba_35f": dir_bytes(staged / "work_e6_dynamic/ship_rgba"),
        "ship_rg16_35f": dir_bytes(staged / "work_e6_dynamic/ship_rg16"),
        "water_V2_rgba_109f": dir_bytes(staged / "work_e6_dynamic/water_V2_rgba"),
        "crate_post_rgba_17f": dir_bytes(staged / "work_e6_dynamic/crate_post_rgba"),
        "crate_post_rg16_17f": dir_bytes(staged / "work_e6_dynamic/crate_post_rg16"),
    }

    # Non-shipped production & review-only bytes
    review_and_prod = {
        "scene_m2_dual_motion_blend": dir_bytes(out_dir / "scene/scene_m2_dual_motion.blend"),
        "raw_deck_r0_r1_passes": dir_bytes(out_dir / "layers/m2_raw_deck"),
        "review_movies_6_mp4": dir_bytes(out_dir / "movies"),
        "sampled_stills_8_png": dir_bytes(out_dir / "stills"),
        "qa_boards_screenshots_and_failure_case": dir_bytes(out_dir / "qa"),
        "replay_m1_old_compare_7kf": dir_bytes(staged / "m1_old_compare_7kf"),
        "replay_ui_and_bundle": dir_bytes(out_dir / "replay"),
    }

    m1_109f_total = m1_cost["game_incremental_download_m1_109f_bytes"]["total_game_download_109f_bytes"]
    m1_109f_dyn_motion_equiv = (
        m1_cost["game_incremental_download_m1_109f_bytes"]["dynamic_layers_breakdown"]["worker_rgba_109f"]
        + m1_cost["game_incremental_download_m1_109f_bytes"]["dynamic_layers_breakdown"]["worker_rg16_109f"]
        + m1_cost["game_incremental_download_m1_109f_bytes"]["dynamic_layers_breakdown"]["crate_rgba_79f"]
        + m1_cost["game_incremental_download_m1_109f_bytes"]["dynamic_layers_breakdown"]["crate_rg16_79f"]
        + m1_cost["game_incremental_download_m1_109f_bytes"]["dynamic_layers_breakdown"]["deck_A_T3_alpha_109f"]
    )
    m1_109f_crate_pre_only = (
        files_bytes(m1_v1 / "m1_dynamic/crate_rgba", [f"f{f:03d}.png" for f in CRATE_PRE_62])
        + files_bytes(m1_v1 / "m1_dynamic/crate_rg16", [f"f{f:03d}.png" for f in CRATE_PRE_62])
    )
    m1_109f_exact_replaced_equiv = (
        m1_cost["game_incremental_download_m1_109f_bytes"]["dynamic_layers_breakdown"]["worker_rgba_109f"]
        + m1_cost["game_incremental_download_m1_109f_bytes"]["dynamic_layers_breakdown"]["worker_rg16_109f"]
        + m1_109f_crate_pre_only
        + m1_cost["game_incremental_download_m1_109f_bytes"]["dynamic_layers_breakdown"]["deck_A_T3_alpha_109f"]
    )

    storage_cost = {
        "schema": "starfire_m2_storage_and_cost_metrics_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "109 frames (f060..f164 continuous 105f + 4 stills f000,f030,f204,f239), PNG lossless baseline",
        "lookback_m2_runtime_109f_bytes": {
            "rebaked_motion_patch_breakdown": lb_rebaked,
            "rebaked_motion_patch_subtotal_bytes": lb_rebaked_total,
            "rebaked_motion_patch_subtotal_mib": round(lb_rebaked_total / (1024 * 1024), 2),
            "reused_from_m1_breakdown": lb_reused,
            "reused_from_m1_subtotal_bytes": lb_reused_total,
            "reused_from_m1_subtotal_mib": round(lb_reused_total / (1024 * 1024), 2),
            "lookback_total_runtime_109f_bytes": lb_full_runtime_total,
            "lookback_total_runtime_109f_mib": round(lb_full_runtime_total / (1024 * 1024), 2),
            "reused_fraction_of_lookback_runtime_pct": round(100.0 * lb_reused_total / lb_full_runtime_total, 2),
            "rebaked_fraction_of_lookback_runtime_pct": round(100.0 * lb_rebaked_total / lb_full_runtime_total, 2),
        },
        "dual_camera_future_single_motion_swap_109f_bytes": {
            "cam_e0_work_motion_delta_109f_breakdown": wk_e6_motion_delta_109f,
            "cam_e0_work_motion_delta_109f_bytes": sum(wk_e6_motion_delta_109f.values()),
            "cam_e0_work_motion_delta_109f_mib": round(sum(wk_e6_motion_delta_109f.values()) / (1024 * 1024), 2),
            "cam_m1_lookback_motion_delta_109f_bytes": lb_rebaked_total,
            "cam_m1_lookback_motion_delta_109f_mib": round(lb_rebaked_total / (1024 * 1024), 2),
            "both_cameras_combined_motion_patch_109f_bytes": sum(wk_e6_motion_delta_109f.values()) + lb_rebaked_total,
            "both_cameras_combined_motion_patch_109f_mib": round((sum(wk_e6_motion_delta_109f.values()) + lb_rebaked_total) / (1024 * 1024), 2),
            "both_cameras_reused_static_ship_water_postcrate_109f_bytes": sum(wk_e6_reused_109f.values()) + lb_reused_total,
            "both_cameras_reused_static_ship_water_postcrate_109f_mib": round((sum(wk_e6_reused_109f.values()) + lb_reused_total) / (1024 * 1024), 2),
            "m2_incremental_download_if_player_already_has_e6_and_m1_bytes": lb_rebaked_total,
            "m2_incremental_download_if_player_already_has_e6_and_m1_mib": round(lb_rebaked_total / (1024 * 1024), 2),
        },
        "m1_vs_m2_same_109f_scope_comparison": {
            "m1_total_game_download_109f_bytes": m1_109f_total,
            "m1_total_game_download_109f_mib": round(m1_109f_total / (1024 * 1024), 2),
            "m2_full_lookback_runtime_109f_bytes": lb_full_runtime_total,
            "m2_full_lookback_runtime_109f_mib": round(lb_full_runtime_total / (1024 * 1024), 2),
            "m2_net_storage_delta_vs_m1_bytes": lb_full_runtime_total - m1_109f_total,
            "m1_replaced_layers_equiv_bytes": m1_109f_exact_replaced_equiv,
            "m2_rebaked_patch_bytes": lb_rebaked_total,
            "m1_all_worker_crate_deck_bytes": m1_109f_dyn_motion_equiv,
            "m1_blender_render_sec": m1_man["timings_sec"]["total_s"],
            "m2_blender_render_sec": m2_ren["cumulative_timings_sec"]["total_blender_s"],
            "blender_time_saved_pct": round(100.0 * (1.0 - m2_ren["cumulative_timings_sec"]["total_blender_s"] / m1_man["timings_sec"]["total_s"]), 1),
            "m1_ai_plate_regen_count": 1,
            "m2_ai_plate_regen_count": 0,
            "m1_ship_and_water_rebake_sec": round(m1_man["timings_sec"]["ship_rgba_and_rg16_s"] + m1_man["timings_sec"]["water_mirror_ao_sunvis_s"], 2),
            "m2_ship_and_water_rebake_sec": 0.0,
        },
        "non_runtime_production_and_review_bytes": {
            **review_and_prod,
            "subtotal_bytes": sum(review_and_prod.values()),
            "subtotal_mib": round(sum(review_and_prod.values()) / (1024 * 1024), 2),
            "note": "Source .blend, raw R0/R1 passes, 6 review MP4s, 8 stills, QA boards/screenshots, and 7-frame old comparison pack are NOT required for game runtime.",
        },
    }
    (out_dir / "data/m2_storage_and_cost_metrics.json").write_text(json.dumps(storage_cost, indent=2, ensure_ascii=False) + "\n")

    # 3. Environment & dependency lock
    deps_lock = {
        "schema": "starfire_m2_deps_lock_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "os": platform.platform(),
        "python": sys.version.split()[0],
        "blender": "4.0.2",
        "packages": {
            "numpy": np.__version__,
            "Pillow": PIL.__version__,
            "av": av.__version__,
            "browser": m2_bqa["environment"]["browser"],
        },
        "upstream_read_only_commits": {
            "exp_harbor_m1": "c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431",
            "exp_harbor_e6": "221eaa2eb2c922604f6b8ea26715df07c496b0e1",
            "exp_harbor_work_art": "a042c28a0f746ebb1b6ecced053f133c31269795",
            "exp_harbor_e3": "9901620953a02327b86d47400652cd495a568bad",
            "exp_harbor_e4": "14c41cef36c703a18ac28b4341dcab21c4096641",
        },
    }

    # 4. Populate exchange/dual_motion_m2_v1/ cleanly
    ex_dir = out_dir / "exchange/dual_motion_m2_v1"
    if ex_dir.exists():
        shutil.rmtree(ex_dir)
    ex_dir.mkdir(parents=True, exist_ok=True)

    copy_file(out_dir / "scene/scene_m2_dual_motion.blend", ex_dir / "scene/scene_m2_dual_motion.blend")
    copy_tree_files(m2_dyn, ex_dir / "m2_lookback_dynamic")
    copy_file(m1_v1 / "meta/camera_m1_lookback.json", ex_dir / "meta/camera_m1_lookback.json")
    copy_file(out_dir / "qa/m2_input_and_camera_audit.json", ex_dir / "meta/m2_input_and_camera_audit.json")
    copy_file(out_dir / "data/m2_render_manifest.json", ex_dir / "meta/m2_render_manifest.json")
    copy_file(out_dir / "qa/m2_trial7_audit.json", ex_dir / "meta/m2_trial7_audit.json")
    copy_file(out_dir / "qa/m2_full109_audit.json", ex_dir / "meta/m2_full109_audit.json")
    copy_file(out_dir / "qa/m2_browser_qa.json", ex_dir / "meta/m2_browser_qa.json")
    copy_file(out_dir / "data/m2_storage_and_cost_metrics.json", ex_dir / "meta/m2_storage_and_cost_metrics.json")
    (ex_dir / "meta/deps_lock.json").write_text(json.dumps(deps_lock, indent=2, ensure_ascii=False) + "\n")

    for mp4_name in ("m2_dual_roundtrip_cut_1080p_unmarked.mp4", "m2_lookback_e6_1080p_unmarked.mp4"):
        copy_file(out_dir / "movies" / mp4_name, ex_dir / "movies" / mp4_name)
    copy_tree_files(out_dir / "stills", ex_dir / "stills")
    copy_tree_files(out_dir / "qa/boards", ex_dir / "qa/boards")
    copy_file(out_dir / "qa/failure_case_e2_f111/failure_pose_check.json", ex_dir / "qa/failure_case_e2_f111/failure_pose_check.json")
    copy_tree_files(out_dir / "replay", ex_dir / "replay")
    for sp in sorted((out_dir / "scripts").glob("*.py")):
        copy_file(sp, ex_dir / "scripts" / sp.name)

    # 5. Build exchange/dual_motion_m2_v1/freeze.json (EXCLUDING freeze.json itself!)
    file_entries = []
    for p in sorted(ex_dir.rglob("*")):
        if not p.is_file() or p.name == "freeze.json":
            continue
        rel = p.relative_to(ex_dir).as_posix()
        file_entries.append({
            "path": rel,
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
            "purpose": purpose_for(rel),
        })

    freeze_doc = {
        "schema": "starfire_dual_motion_m2_freeze_v1",
        "version": "dual_motion_m2_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "input_commits_and_hashes": {
            "exp_harbor_m1": {
                "branch": "exp/harbor-m1",
                "commit": "c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431",
                "freeze_json_sha256": m2_in["upstream_locks"]["exp_harbor_m1_freeze"]["freeze_sha256"],
            },
            "exp_harbor_e6": {
                "branch": "exp/harbor-e6",
                "commit": "221eaa2eb2c922604f6b8ea26715df07c496b0e1",
                "freeze_json_sha256": m2_in["upstream_locks"]["exp_harbor_e6_freeze"]["freeze_sha256"],
            },
            "exp_harbor_work_art": {
                "commit": "a042c28a0f746ebb1b6ecced053f133c31269795",
                "plate_v1_png_sha256": m2_in["reused_upstream_hashes"]["work_clean_plate_v1_png"]["sha256"],
                "camera_v1_json_sha256": m2_in["reused_upstream_hashes"]["work_camera_v1_json"]["sha256"],
            },
            "m1_clean_plate_png_sha256": m2_in["reused_upstream_hashes"]["m1_clean_plate_png"]["sha256"],
            "m1_ship_rgba_35f_combined_sha256": m2_in["reused_upstream_hashes"]["m1_ship_rgba_35f"]["combined_sha256"],
            "m1_water_V2_rgba_109f_combined_sha256": m2_in["reused_upstream_hashes"]["m1_water_V2_rgba_109f"]["combined_sha256"],
            "m1_crate_post_rgba_17f_combined_sha256": m2_in["reused_upstream_hashes"]["m1_crate_post_rgba_17f"]["combined_sha256"],
        },
        "coordinate_and_color_conventions": {
            "units": "meters",
            "handedness": "Blender right-handed Z-up",
            "water_level_z_m": 0.0,
            "jetty_deck_z_m": 1.50,
            "resolution": [1344, 756],
            "lens_mm": 35.0,
            "fps": 24,
            "cameras": {
                "Cam_E0_Work": {"loc_m": [-24.5, 90.0, 10.8], "yaw_deg": -23.6294, "pitch_down_deg": 20.1054},
                "Cam_M1_Lookback": {"loc_m": [-36.5, 75.5, 14.8], "yaw_deg": -26.0, "pitch_down_deg": 7.6},
            },
            "color_pipeline": "IEC 61966-2-1 sRGB -> Linear Rec.709 straight-alpha compositing -> single sRGB encode (Standard view transform)",
            "depth_encoding": "RG16+ID (0.003 m/step, zTol=0.008 m, 2-pass AA fringe fill)",
        },
        "supported_scope": {
            "build_state_allowed": "C13_wonder_100pct_complete",
            "build_state_blocked": "C01_river_locked_s0",
            "continuous_loading_segment": [60, 164],
            "sampled_stills": [0, 30, 204, 239],
            "total_frames": 109,
            "motion_provider": "exp_harbor_e6/exchange/motion_e6_v1 (E6_WorkerAction + E6_CrateAction f000..f119; f120..f239 locked)",
            "reused_without_rebake": [
                "Cam_E0_Work entire E6 B layers & plate_v1",
                "Cam_M1_Lookback m1_static/* (m1_plate.png, static_rg16_id.png, masks)",
                "Cam_M1_Lookback m1_dynamic/ship_{rgba,rg16} (35f)",
                "Cam_M1_Lookback m1_dynamic/water_V2_rgba (109f)",
                "Cam_M1_Lookback m1_dynamic/crate_{rgba,rg16} post-release f120..f136 (17f, verified 0/266 px diff)",
            ],
            "known_upstream_static_limitation": "Cam_E0_Work plate_v1 omits rear 3-arch bridge piers (handled independently by Starfire 03; static inputs kept replaceable via m2_replay_bundle.js).",
        },
        "file_count": len(file_entries),
        "total_bytes": sum(e["bytes"] for e in file_entries),
        "excludes_self": True,
        "files": file_entries,
    }
    freeze_p = ex_dir / "freeze.json"
    freeze_p.write_text(json.dumps(freeze_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(freeze_p)

    # 6. Pack clean standalone ZIP of exp_harbor_m2/
    zip_out.parent.mkdir(parents=True, exist_ok=True)
    if zip_out.exists():
        zip_out.unlink()
    zip_file_count = 0
    with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(out_dir.rglob("*")):
            if not p.is_file():
                continue
            if "__pycache__" in p.parts or p.suffix in (".pyc", ".blend1", ".tmp"):
                continue
            arc = Path("exp_harbor_m2") / p.relative_to(out_dir)
            zf.write(p, arc.as_posix())
            zip_file_count += 1
    with zipfile.ZipFile(zip_out, "r") as zf:
        bad = zf.testzip()
        assert bad is None, f"Corrupt ZIP entry: {bad}"
    zip_sha = sha256_file(zip_out)
    zip_bytes = zip_out.stat().st_size

    print(json.dumps({
        "status": "OK",
        "freeze_json_path": str(freeze_p),
        "freeze_json_sha256": freeze_sha,
        "freeze_file_count": len(file_entries),
        "freeze_total_bytes": freeze_doc["total_bytes"],
        "zip_path": str(zip_out),
        "zip_files": zip_file_count,
        "zip_bytes": zip_bytes,
        "zip_mib": round(zip_bytes / (1024 * 1024), 2),
        "zip_sha256": zip_sha,
        "lookback_m2_rebaked_mib": storage_cost["lookback_m2_runtime_109f_bytes"]["rebaked_motion_patch_subtotal_mib"],
        "lookback_m2_reused_mib": storage_cost["lookback_m2_runtime_109f_bytes"]["reused_from_m1_subtotal_mib"],
        "lookback_m2_total_mib": storage_cost["lookback_m2_runtime_109f_bytes"]["lookback_total_runtime_109f_mib"],
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
