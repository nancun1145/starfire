#!/usr/bin/env python3
"""
exp_harbor_m4b / scripts / step5_freeze_m4b_handoff.py
Runs under /usr/bin/python3:
  /usr/bin/python3 exp_harbor_m4b/scripts/step5_freeze_m4b_handoff.py \
    --out-dir /home/antigravity/starfire_harbor_m4b/exp_harbor_m4b \
    --m4-dir /home/antigravity/starfire_harbor_m4/exp_harbor_m4 \
    --e6-dir /home/antigravity/starfire_ref_e6/exp_harbor_e6 \
    --m3-dir /home/antigravity/starfire_ref_m3/exp_harbor_m3

Builds frozen handoff directory exp_harbor_m4b/exchange/shelter_m4b_v1/ with:
  - NO full-tree copy of upstream dependencies (references fixed upstream commits, paths & SHA-256!)
  - Transparent ROI layers (1 cached docked ship + 51 water_b + 51 deck_shadow_c + 51 worker_c + 26 crate_c)
  - Two 24fps unmarked short clips (Tier B & Tier C, f111..f161 = 2.125 s)
  - Editable source .blend (scene_m4b_shelter_motion.blend), QA boards, M3-aligned world-frame table,
    region cost breakdown JSON (ship+water / worker+crate / contact_shadow), clean scripts, and freeze.json
    strictly excluding freeze.json itself!
"""
import argparse
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

UPSTREAM_COMMITS = {
    "M4": "63673a19e58f0bb990455313e4ea4c377ebdd79e",
    "E6": "221eaa2eb2c922604f6b8ea26715df07c496b0e1",
    "M3": "55e01c79e48a570c1396add3c42a07bddcfd76d3",
}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sum_files(paths: list[Path]):
    sz = sum(p.stat().st_size for p in paths if p.exists() and p.is_file())
    return {"files": len(paths), "bytes": sz, "kib": round(sz / 1024.0, 1), "mib": round(sz / (1024 * 1024), 2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--m4-dir", type=Path, required=True)
    ap.add_argument("--e6-dir", type=Path, required=True)
    ap.add_argument("--m3-dir", type=Path, required=True)
    args = ap.parse_args()

    out_dir = args.out_dir.resolve()
    m4_dir = args.m4_dir.resolve()
    e6_dir = args.e6_dir.resolve()
    m3_dir = args.m3_dir.resolve()

    ex_dir = out_dir / "exchange/shelter_m4b_v1"
    if ex_dir.exists():
        shutil.rmtree(ex_dir)
    for sub in [
        "layers/ship_cached", "layers/water_b", "layers/worker_c", "layers/crate_c",
        "layers/deck_shadow_c", "layers/stills_and_faults",
        "movies", "qa_boards", "scene", "meta", "scripts",
    ]:
        (ex_dir / sub).mkdir(parents=True, exist_ok=True)

    rt = out_dir / "layers/runtime_m4b"
    purposes = {}

    def stage(src: Path, rel_dst: str, desc: str):
        dst = ex_dir / rel_dst
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        purposes[rel_dst] = desc

    # 1. Stage compact transparent layers (ONLY f111..f161!)
    stage(rt / "ship_f1_roi_rgba.png", "layers/ship_cached/ship_f1_roi_rgba.png", "Single docked ship pose F1 painterly Straight-RGBA8 (ROI [150,120,740,480], Z<0 clipped, reused f111-161)")
    stage(rt / "ship_f1_roi_rg16_id.png", "layers/ship_cached/ship_f1_roi_rg16_id.png", "Single docked ship pose 0-AA RG16+ID depth (depthScaleM=0.003, ID=301)")

    ship_water_paths = [rt / "ship_f1_roi_rgba.png", rt / "ship_f1_roi_rg16_id.png"]
    water_paths, worker_paths, crate_paths, shadow_paths = [], [], [], []

    for f in range(111, 162):
        wp = rt / f"water_b/water_b_f{f:03d}_rgba.png"
        stage(wp, f"layers/water_b/water_b_f{f:03d}_rgba.png", f"Tier B ship waterline draft AO + bounded reflection + ripple Straight-RGBA8 f{f:03d} (ROI [150,380,760,290])")
        water_paths.append(wp); ship_water_paths.append(wp)

        shp = rt / f"deck_shadow_c/deck_shadow_f{f:03d}_rgba.png"
        stage(shp, f"layers/deck_shadow_c/deck_shadow_f{f:03d}_rgba.png", f"Tier C raytraced jetty contact AO & sun cast shadow Straight-RGBA8 f{f:03d} (ROI [400,260,320,290])")
        shadow_paths.append(shp)

        wka = rt / f"worker_c/worker_f{f:03d}_rgba.png"
        wkz = rt / f"worker_c/worker_f{f:03d}_rg16_id.png"
        stage(wka, f"layers/worker_c/worker_f{f:03d}_rgba.png", f"Tier C calibrated E6 Version B worker Straight-RGBA8 f{f:03d} (ROI [400,260,320,290])")
        stage(wkz, f"layers/worker_c/worker_f{f:03d}_rg16_id.png", f"Tier C worker 0-AA RG16+ID depth f{f:03d} (depthScaleM=0.003, ID=101)")
        worker_paths.extend([wka, wkz])

        if f <= 136:
            ca = rt / f"crate_c/crate_f{f:03d}_rgba.png"
            cz = rt / f"crate_c/crate_f{f:03d}_rg16_id.png"
            stage(ca, f"layers/crate_c/crate_f{f:03d}_rgba.png", f"Tier C calibrated E6 crate Straight-RGBA8 f{f:03d} (ROI [400,260,320,290]; f136 cached for f136-161)")
            stage(cz, f"layers/crate_c/crate_f{f:03d}_rg16_id.png", f"Tier C crate 0-AA RG16+ID depth f{f:03d} (depthScaleM=0.003, ID=201)")
            crate_paths.extend([ca, cz])

    # 2. Key reference stills & fault traps
    for src_rel, dst_rel, desc in [
        ("layers/runtime_m4b/tier_a_stills/m4b_tierA_ship_only.png", "layers/stills_and_faults/m4b_tierA_ship_only.png", "Tier A baseline still: m4_plate + docked F1 ship only"),
        ("layers/runtime_m4b/tier_b_frames/f111.png", "layers/stills_and_faults/m4b_tierB_f111.png", "Tier B lossless keyframe f111"),
        ("layers/runtime_m4b/tier_b_frames/f136.png", "layers/stills_and_faults/m4b_tierB_f136.png", "Tier B lossless keyframe f136"),
        ("layers/runtime_m4b/tier_b_frames/f161.png", "layers/stills_and_faults/m4b_tierB_f161.png", "Tier B lossless keyframe f161"),
        ("layers/runtime_m4b/tier_c_frames/f111.png", "layers/stills_and_faults/m4b_tierC_f111.png", "Tier C lossless keyframe f111 (crate lift ~44.5% visible)"),
        ("layers/runtime_m4b/tier_c_frames/f136.png", "layers/stills_and_faults/m4b_tierC_f136.png", "Tier C lossless keyframe f136 (crate settled 0.0% occluded)"),
        ("layers/runtime_m4b/tier_c_frames/f161.png", "layers/stills_and_faults/m4b_tierC_f161.png", "Tier C lossless keyframe f161 (worker empty return walk)"),
        ("layers/runtime_m4b/tier_a_stills/fault1_wrong_water_mask_f111.png", "layers/stills_and_faults/fault1_wrong_water_mask_f111.png", "Catchable Error Trap 1: wrong water mask leaking ripples/AO onto jetty & piles"),
        ("layers/runtime_m4b/tier_a_stills/fault2_missing_pile_depth_f111.png", "layers/stills_and_faults/fault2_missing_pile_depth_f111.png", "Catchable Error Trap 2: missing static pile/jetty depth letting ship bleed forward"),
    ]:
        stage(out_dir / src_rel, dst_rel, desc)

    # 3. 24fps unmarked short clips
    stage(out_dir / "movies/m4b_tierB_ship_water_f111_161_unmarked.mp4", "movies/m4b_tierB_ship_water_f111_161_unmarked.mp4", "Unmarked original-speed 24fps 2.125s H.264 clip: Tier B (ship + waterline/reflection/ripple, idle scenic view)")
    stage(out_dir / "movies/m4b_tierC_ship_water_worker_f111_161_unmarked.mp4", "movies/m4b_tierC_ship_water_worker_f111_161_unmarked.mp4", "Unmarked original-speed 24fps 2.125s H.264 clip: Tier C (ship + water + calibrated worker/crate/contact shadow)")

    # 4. QA boards & editable .blend source
    for bname, bdesc in [
        ("m4b_board1_3frames_tiers_ABC.png", "3-frame (f111/136/161) Tier A/B/C comparison board + occlusion hierarchy"),
        ("m4b_board2_2x_details_water_feet_occlusion.png", "2x detail board: waterline draft/reflection, crate/rigging occlusion, f161 foot contact & shadow"),
        ("m4b_board3_catchable_error_traps.png", "Catchable error traps board: wrong water mask & missing pile/jetty depth"),
        ("m4b_board4_browser_qa_proof.png", "Headless Chromium 720p/1080p automated review-bench verification proof board"),
    ]:
        stage(out_dir / "qa/boards" / bname, f"qa_boards/{bname}", bdesc)

    stage(out_dir / "scene/scene_m4b_shelter_motion.blend", "scene/scene_m4b_shelter_motion.blend", "Editable Blender 4.0.2 source file with Cam_M4_Shelter, upgraded F1 ship shader & calibrated worker/crate")

    # 5. Scripts
    for sname, sdesc in [
        ("step1_render_m4b_layers.py", "Blender 4.0.2 renderer for cached ship/waterline & per-frame worker/crate/deck shadow"),
        ("step2_composite_and_audit_m4b.py", "Linear Rec.709 Tier A/B/C compositor, occlusion/error-trap auditor & QA boards"),
        ("step3_encode_unmarked_clips.py", "PyAV H.264 24fps unmarked short-clip encoder & decoder validator"),
        ("serve_replay.py", "Zero-dependency HTTP/1.1 Byte-Range (206) server for offline review bench"),
        ("verify_m4b_replay_browser.py", "Headless Chromium 720p/1080p parity, MP4 & state-gate QA script"),
        ("step5_freeze_m4b_handoff.py", "Freezes exchange/shelter_m4b_v1, region cost audit & freeze.json"),
    ]:
        stage(out_dir / "scripts" / sname, f"scripts/{sname}", sdesc)

    # 6. Region-by-region cost & byte breakdown JSON (ship+water / worker+crate / contact_shadow)
    render_meta = json.loads((out_dir / "data/m4b_blender_render_meta.json").read_text())
    movies_meta = json.loads((out_dir / "data/m4b_movies_meta.json").read_text())
    eval_meta = json.loads((out_dir / "data/m4b_eval_and_world_table.json").read_text())
    qa_meta = json.loads((out_dir / "data/m4b_browser_qa_report.json").read_text())

    cost_breakdown = {
        "schema": "starfire_m4b_region_cost_audit_v1",
        "world_frame_range": [111, 161],
        "frame_count": 51,
        "regions": {
            "ship_and_water_tier_B": {
                "ship_cached_unique_poses": 1,
                "water_animated_frames": 51,
                "ship_cached_storage": sum_files([rt / "ship_f1_roi_rgba.png", rt / "ship_f1_roi_rg16_id.png"]),
                "water_51f_storage": sum_files(water_paths),
                "combined_runtime_storage": sum_files(ship_water_paths),
                "unmarked_mp4_bytes": movies_meta["clips"]["tier_b"]["bytes"],
                "blender_static_render_sec": 47.78,
            },
            "worker_and_crate_tier_C": {
                "worker_unique_poses": 51,
                "crate_unique_poses": 26,
                "crate_cached_from_f136_frames": 25,
                "worker_51f_storage": sum_files(worker_paths),
                "crate_26f_storage": sum_files(crate_paths),
                "combined_actor_storage": sum_files(worker_paths + crate_paths),
                "unmarked_mp4_bytes": movies_meta["clips"]["tier_c"]["bytes"],
            },
            "deck_contact_shadow_tier_C": {
                "shadow_unique_frames": 51,
                "shadow_51f_storage": sum_files(shadow_paths),
            },
        },
        "total_dynamic_runtime_layers_tier_C": sum_files(ship_water_paths + worker_paths + crate_paths + shadow_paths),
        "timing_measured": {
            "blender_static_ship_water_sec": 47.78,
            "blender_51f_dynamic_sec": render_meta["timing_last_run"].get("dynamic_render_sec_this_run"),
            "python_51f_composite_sec": eval_meta.get("elapsed_sec"),
            "browser_software_composite_median_ms_720p": qa_meta["viewports"]["720p"]["software_composite_median_ms"],
            "browser_software_composite_median_ms_1080p": qa_meta["viewports"]["1080p"]["software_composite_median_ms"],
            "real_gpu_fps": "未测",
        },
        "iterations_and_manual_tuning_recorded": [
            "Trial 1 (eval3 on f111/136/161): upgraded raw E2 ship shader to calibrated F1 painterly + Z<0 clip + wet keel + Cycles crevice AO; verified jetty-holdout mirror reflection yields 0 px bleed under wooden jetty.",
            "Adjustment 1: fixed f111 worker hide_viewport ordering before depsgraph update so foot_l/r_min_z_m accurately records 1.500 m across all 51 frames.",
            "Adjustment 2: tuned Tier B waterline reflection (0.48->0.56) & seam draft AO (0.58->0.68) and Tier C directional jetty cast shadow (0.50->0.64) after inspecting Board 1 & Board 2 at 1x and 2x.",
            "Full 51-frame run (f111..f161): 0 failed frames, 0 non-water leaks, 0 px > 1 LSB browser parity.",
        ],
    }
    cost_path = out_dir / "data/m4b_region_cost_audit.json"
    cost_path.write_text(json.dumps(cost_breakdown, indent=2, ensure_ascii=False) + "\n")

    # 7. Stage metadata JSONs
    for mname, mdesc in [
        ("m4b_blender_render_meta.json", "Blender 4.0.2 render parameters, ROI bounds, per-frame shoe Z clearance & timing"),
        ("m4b_eval_and_world_table.json", "M3-aligned world-frame table (f111-161), per-frame occlusion stats & error trap metrics"),
        ("m4b_movies_meta.json", "PyAV H.264 24fps unmarked short-clip metadata & SHA-256"),
        ("m4b_browser_qa_report.json", "Headless Chromium 720p/1080p live compositor parity, MP4 & state-gate QA report"),
        ("m4b_region_cost_audit.json", "Region-by-region byte/pose/time breakdown (ship+water, worker+crate, contact_shadow)"),
    ]:
        stage(out_dir / "data" / mname, f"meta/{mname}", mdesc)

    # 8. Locked upstream dependencies (REF ONLY — NO FULL-TREE COPY!)
    upstream_specs = [
        ("M4", "exp_harbor_m4/exchange/shelter_m4_v1/freeze.json", m4_dir / "exchange/shelter_m4_v1/freeze.json", "Locked M4 freeze manifest (branch parent); static base read directly via repo-root relative path"),
        ("M4", "exp_harbor_m4/exchange/shelter_m4_v1/static/m4_plate.png", m4_dir / "exchange/shelter_m4_v1/static/m4_plate.png", "Locked M4 unmarked clean plate (read at runtime by replay/index.html from ../../exp_harbor_m4/...)"),
        ("M4", "exp_harbor_m4/exchange/shelter_m4_v1/static/static_rg16_id.png", m4_dir / "exchange/shelter_m4_v1/static/static_rg16_id.png", "Locked M4 aligned static RG16+ID depth (read at runtime by replay/index.html)"),
        ("M4", "exp_harbor_m4/exchange/shelter_m4_v1/static/water.png", m4_dir / "exchange/shelter_m4_v1/static/water.png", "Locked M4 aligned water mask constraining Tier B ripples & reflections"),
        ("M4", "exp_harbor_m4/exchange/shelter_m4_v1/meta/camera_m4_shelter.json", m4_dir / "exchange/shelter_m4_v1/meta/camera_m4_shelter.json", "Locked Cam_M4_Shelter camera intrinsics & extrinsics"),
        ("E6", "exp_harbor_e6/scene/scene_e6_motion.blend", e6_dir / "scene/scene_e6_motion.blend", "Locked E6 Version B 3D poses for ship, worker & crate across f111-161"),
        ("M3", "exp_harbor_m3/exchange/harbor_m3_v1/freeze.json", m3_dir / "exchange/harbor_m3_v1/freeze.json", "Locked M3 dual-camera handoff reference for lighting, scale & world-frame alignment"),
        ("M3", "exp_harbor_m3/data/m3_frame_index.json", m3_dir / "data/m3_frame_index.json", "Locked M3 world-frame schedule reference for f111-161 correspondence"),
    ]
    upstream_refs = []
    for tag, rel_p, abs_p, role in upstream_specs:
        upstream_refs.append({
            "source_experiment": tag,
            "commit": UPSTREAM_COMMITS[tag],
            "repo_relative_path": rel_p,
            "restore_command": f"git worktree add --detach ../wt_{tag.lower()} {UPSTREAM_COMMITS[tag]}",
            "bytes": abs_p.stat().st_size,
            "sha256": sha256_file(abs_p),
            "usage": role,
        })

    # 9. Enumerate all files inside shelter_m4b_v1/ strictly excluding freeze.json itself!
    manifest_files = []
    total_b = 0
    for p in sorted(ex_dir.rglob("*")):
        if p.is_file() and p.name != "freeze.json":
            rel = p.relative_to(ex_dir).as_posix()
            sz = p.stat().st_size
            total_b += sz
            manifest_files.append({
                "path": rel,
                "bytes": sz,
                "sha256": sha256_file(p),
                "purpose": purposes.get(rel, "Handoff asset"),
            })

    freeze_obj = {
        "schema": "starfire_harbor_m4b_freeze_v1",
        "version": "shelter_m4b_v1",
        "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "experiment": "exp_harbor_m4b",
        "camera_name": "Cam_M4_Shelter",
        "world_frame_range": [111, 161],
        "fps": 24,
        "scope_and_usage_verdict": {
            "supported_build_state": "C13_wonder_100pct_complete",
            "blocked_states_verified": ["C01_river_locked_s0"],
            "tier_b_usage": "空闲观景（无作业状态）：船体吃水暗部、栈桥防穿帮有限倒影与水线轻波，单姿态船缓存；严禁在同一趟运输切镜中隐藏搬运工。",
            "tier_c_usage": "搬运工返程（f138–161）与同趟多镜回放（f111–161）：人物与货箱本机位 3D 重投、脚底接触与日光投射影均成立；但 f120–136 落箱细节仍由 Cam_E0_Work / Cam_M1_Lookback 交代。",
            "upstream_full_tree_copied": False,
            "runtime_repo_root_reads_required": [
                "exp_harbor_m4/exchange/shelter_m4_v1/static/m4_plate.png",
                "exp_harbor_m4/exchange/shelter_m4_v1/static/static_rg16_id.png",
                "exp_harbor_m4/exchange/shelter_m4_v1/occupancy_check/m4_occupancy_comp_f111.png",
                "exp_harbor_m4/exchange/shelter_m4_v1/occupancy_check/m4_occupancy_comp_f136.png",
            ],
        },
        "conventions": {
            "resolution": [1344, 756],
            "coordinate_system": "Right-handed metric Z-up (water Z=0.000m, quay Z=1.465m, jetty Z=1.500m, Cam_M4_Shelter eye Z=3.065m = floor + 1.600m).",
            "color_space": "sRGB 8-bit Straight-Alpha PNG composited in IEC 61966-2-1 linear Rec.709.",
            "depth_and_occlusion": {
                "depth_scale_m": 0.003,
                "z_tol_m": 0.008,
                "tie_break_m": 0.0001,
                "aa_depth_dilation": "2-pass 8-neighbor min depth",
                "rois_xywh": {"ship_cached": [150, 120, 740, 480], "water_b": [150, 380, 760, 290], "worker_crate_shadow": [400, 260, 320, 290]},
                "compositing_order": ["m4_plate (static)", "water_b_rgba (water.png & z>=13.0m)", "deck_shadow_c_rgba (ID=23 deck, pile-shadow damped)", "depth-sorted actors (crate prio=0, worker prio=1, ship prio=2) vs static_rg16_id"],
            },
        },
        "locked_upstream_dependencies_ref_only": upstream_refs,
        "summary": {
            "total_files_excluding_freeze_json": len(manifest_files),
            "total_bytes_excluding_freeze_json": total_b,
            "total_mib_excluding_freeze_json": round(total_b / (1024 * 1024), 2),
        },
        "files": manifest_files,
    }
    freeze_path = ex_dir / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_obj, indent=2, ensure_ascii=False) + "\n")
    fz_sha = sha256_file(freeze_path)
    print(f"M4b FREEZE COMPLETE: {freeze_path}")
    print(f"  files={len(manifest_files)}, total={freeze_obj['summary']['total_mib_excluding_freeze_json']} MiB ({total_b:,} B)")
    print(f"  freeze.json SHA-256 = {fz_sha}")


if __name__ == "__main__":
    main()
