#!/usr/bin/env python3
"""
exp_harbor_m1 / scripts / step6_freeze_and_audit.py
Runs under /usr/bin/python3:
  /usr/bin/python3 exp_harbor_m1/scripts/step6_freeze_and_audit.py \
    --out-dir /home/antigravity/starfire_harbor_m1/exp_harbor_m1

Populates frozen `exchange/lookback_m1_v1/` + `freeze.json` (SHA-256 of every frozen file
excluding `freeze.json` itself) and computes exact byte/storage breakdowns separating
raw production assets, review videos, and actual incremental game download size!
"""
import argparse
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for blk in iter(lambda: f.read(65536), b""):
            h.update(blk)
    return h.hexdigest()


def dir_size_bytes(p: Path) -> int:
    if not p.exists():
        return 0
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def copy_clean(src: Path, dst: Path):
    if dst.exists():
        if dst.is_dir():
            shutil.rmtree(dst)
        else:
            dst.unlink()
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dst)
    else:
        shutil.copy2(src, dst)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()
    out_dir = args.out_dir.resolve()

    ex_dir = out_dir / "exchange/lookback_m1_v1"
    if ex_dir.exists():
        shutil.rmtree(ex_dir)
    ex_dir.mkdir(parents=True, exist_ok=True)

    # 1. Copy metadata JSONs
    for jname in (
        "camera_m1_lookback.json",
        "m1_space_audit_and_anchors.json",
        "m1_proxy_inventory.json",
        "m1_static_channels_meta.json",
        "m1_ai_generation_log.json",
        "m1_plate_residual_eval.json",
        "m1_dynamic_manifest.json",
        "m1_step4_composite_audit.json",
    ):
        src = out_dir / "data" / jname
        if src.exists():
            copy_clean(src, ex_dir / "meta" / jname)

    # 2. Copy static clean plate + 0-AA geometry/masks (exclude huge normal_world.exr from lightweight handoff, keep depth_m.exr + normal_cam.png!)
    st_src = out_dir / "layers/m1_static"
    st_keep = [
        "m1_plate.png",
        "m1_white_model.png",
        "m1_reproj_visible.png",
        "m1_missing_and_grazing_mask.png",
        "depth_m.exr",
        "depth_valid_mask.png",
        "depth_16bit_log_static.png",
        "static_rg16_id.png",
        "normal_cam.png",
        "id.png",
        "water.png",
        "shore_land.png",
        "receiver_deck.png",
        "fg_occluders.png",
        "static_shadow_mask.png",
    ]
    for fn in st_keep:
        if (st_src / fn).exists():
            copy_clean(st_src / fn, ex_dir / "m1_static" / fn)

    # 3. Copy decoupled dynamic layers (Cam_M1_Lookback ONLY)
    copy_clean(out_dir / "layers/m1_dynamic", ex_dir / "m1_dynamic")

    # 4. Copy rebuild scripts
    for sname in (
        "step1_build_shared_proxy_scene.py",
        "step1_topdown_map_and_anchors.py",
        "step3_export_m1_static_channels.py",
        "step3b_eval_plate_residuals.py",
        "step4_render_m1_dynamic_and_water.py",
        "step4_composite_m1.py",
    ):
        copy_clean(out_dir / "scripts" / sname, ex_dir / "scripts" / sname)

    # 5. Compute exact storage & incremental download breakdown
    dyn = out_dir / "layers/m1_dynamic"
    st = out_dir / "layers/m1_static"
    runtime_static_bytes = (
        (st / "m1_plate.png").stat().st_size
        + (st / "static_rg16_id.png").stat().st_size
    )
    runtime_dynamic_breakdown = {
        "ship_rgba_35f": dir_size_bytes(dyn / "ship_rgba"),
        "ship_rg16_35f": dir_size_bytes(dyn / "ship_rg16"),
        "crate_rgba_79f": dir_size_bytes(dyn / "crate_rgba"),
        "crate_rg16_79f": dir_size_bytes(dyn / "crate_rg16"),
        "worker_rgba_109f": dir_size_bytes(dyn / "worker_rgba"),
        "worker_rg16_109f": dir_size_bytes(dyn / "worker_rg16"),
        "water_V2_rgba_109f": dir_size_bytes(dyn / "water_V2_rgba"),
        "deck_A_T3_alpha_109f": dir_size_bytes(dyn / "deck_A_T3_alpha"),
    }
    runtime_dynamic_total = sum(runtime_dynamic_breakdown.values())
    runtime_game_download_109f = runtime_static_bytes + runtime_dynamic_total

    # Extrapolated full-10s (240f) estimate: ship (93f vs 35f), crate (137f vs 79f), worker/water/deck (240f vs 109f)
    est_240f_dynamic = int(
        (runtime_dynamic_breakdown["ship_rgba_35f"] + runtime_dynamic_breakdown["ship_rg16_35f"]) * (93 / 35)
        + (runtime_dynamic_breakdown["crate_rgba_79f"] + runtime_dynamic_breakdown["crate_rg16_79f"]) * (137 / 79)
        + (
            runtime_dynamic_breakdown["worker_rgba_109f"]
            + runtime_dynamic_breakdown["worker_rg16_109f"]
            + runtime_dynamic_breakdown["water_V2_rgba_109f"]
            + runtime_dynamic_breakdown["deck_A_T3_alpha_109f"]
        ) * (240 / 109)
    )

    storage = {
        "schema": "starfire_m1_storage_and_cost_metrics_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "game_incremental_download_m1_109f_bytes": {
            "static_plate_png": (st / "m1_plate.png").stat().st_size,
            "static_rg16_id_png": (st / "static_rg16_id.png").stat().st_size,
            "static_runtime_subtotal": runtime_static_bytes,
            "dynamic_layers_breakdown": runtime_dynamic_breakdown,
            "dynamic_runtime_subtotal_109f": runtime_dynamic_total,
            "total_game_download_109f_bytes": runtime_game_download_109f,
            "total_game_download_109f_mb": round(runtime_game_download_109f / (1024 * 1024), 2),
            "estimated_full_10s_240f_game_download_mb": round((runtime_static_bytes + est_240f_dynamic) / (1024 * 1024), 2),
            "note": "PNG lossless baseline; converting m1_plate.png to WebP q90 (~0.25 MB) + actor atlases reduces actual shipped game download further.",
        },
        "raw_production_and_review_not_shipped_bytes": {
            "shared_proxy_blend": dir_size_bytes(out_dir / "scene/scene_m1_shared_proxy.blend"),
            "static_production_channels_exr_masks": dir_size_bytes(st) - runtime_static_bytes,
            "raw_water_and_deck_passes": dir_size_bytes(out_dir / "layers/m1_raw_water") + dir_size_bytes(out_dir / "layers/m1_raw_deck"),
            "review_movies_mp4": dir_size_bytes(out_dir / "movies"),
            "qa_boards_and_keyframes": dir_size_bytes(out_dir / "qa"),
            "work_e0_replay_snapshot": dir_size_bytes(out_dir / "replay/work_e0_layers"),
        },
    }
    (out_dir / "data/m1_storage_and_cost_metrics.json").write_text(json.dumps(storage, indent=2, ensure_ascii=False) + "\n")
    copy_clean(out_dir / "data/m1_storage_and_cost_metrics.json", ex_dir / "meta/m1_storage_and_cost_metrics.json")

    # 6. Build freeze.json with SHA-256 of EVERY file inside exchange/lookback_m1_v1/ (excluding freeze.json itself)
    files_index = {}
    total_frozen_bytes = 0
    for fpath in sorted(p for p in ex_dir.rglob("*") if p.is_file() and p.name != "freeze.json"):
        rel = fpath.relative_to(ex_dir).as_posix()
        sz = fpath.stat().st_size
        total_frozen_bytes += sz
        files_index[rel] = {"bytes": sz, "sha256": sha256_file(fpath)}

    freeze = {
        "schema": "starfire_lookback_m1_v1_freeze",
        "package_name": "lookback_m1_v1",
        "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "branch": "exp/harbor-m1",
        "parent_commit": "a042c28a0f746ebb1b6ecced053f133c31269795",
        "upstream_locked_inputs": {
            "exp_harbor_work_art": "a042c28a0f746ebb1b6ecced053f133c31269795",
            "l3_coherent_nb3_png_sha256": "450455226e03425f2413b771cb4ea950bde31931f573c6314630bbc737d1f8cb",
            "exp_ai_pipeline_and_proxy": "0061284fb0228e5b521bb60feac5420ca502f799",
            "exp_harbor_e1": "527d246b96fbe31cb5b63cf31165407db6607922",
            "exp_harbor_e2": "9dfab1551e51749aeabc5e1f9d73c162f7ff27f9",
            "exp_harbor_e3": "9901620953a02327b86d47400652cd495a568bad",
            "exp_harbor_e4": "14c41cef36c703a18ac28b4341dcab21c4096641",
            "exp_harbor_e5": "41dbe3a21f3f94d7215de690f44ecbf0f21b7f07",
            "exp_visual_states_d_C13": "d350222a176836585f67b86a150e873ce919b9ac",
        },
        "decoupled_motion_upgrade_guide": {
            "current_motion_source": "exp_harbor_e2 (e2_v1) + exp_harbor_e5 (worker_e5_v1)",
            "future_upgrade_target": "exp_harbor_e6",
            "static_plate_unchanged_on_e6_upgrade": True,
            "must_update_on_e6_motion_swap": [
                "m1_dynamic/worker_rgba/*",
                "m1_dynamic/worker_rg16/*",
                "m1_dynamic/crate_rgba/*",
                "m1_dynamic/crate_rg16/*",
                "m1_dynamic/deck_A_T3_alpha/*",
                "meta/m1_dynamic_manifest.json",
            ],
            "unchanged_if_ship_berth_path_unchanged": [
                "m1_static/*",
                "m1_dynamic/ship_rgba/*",
                "m1_dynamic/ship_rg16/*",
                "m1_dynamic/water_V2_rgba/*",
            ],
        },
        "file_count": len(files_index),
        "total_bytes": total_frozen_bytes,
        "total_mb": round(total_frozen_bytes / (1024 * 1024), 2),
        "files": files_index,
    }
    (ex_dir / "freeze.json").write_text(json.dumps(freeze, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({
        "status": "OK",
        "frozen_dir": str(ex_dir),
        "file_count": len(files_index),
        "total_mb": freeze["total_mb"],
        "game_download_109f_mb": storage["game_incremental_download_m1_109f_bytes"]["total_game_download_109f_mb"],
        "estimated_full_10s_240f_mb": storage["game_incremental_download_m1_109f_bytes"]["estimated_full_10s_240f_game_download_mb"],
    }, indent=2))


if __name__ == "__main__":
    main()
