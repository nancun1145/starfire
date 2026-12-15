#!/usr/bin/env python3
"""
exp_harbor_m4 / scripts / step6_freeze_and_audit_cost.py
Runs under /usr/bin/python3:
  /usr/bin/python3 exp_harbor_m4/scripts/step6_freeze_and_audit_cost.py \
    --out-dir /home/antigravity/starfire_harbor_m4/exp_harbor_m4 \
    --m1b-dir /home/antigravity/starfire_harbor_m1b/exp_harbor_m1b \
    --m1-dir /home/antigravity/starfire_harbor_m1/exp_harbor_m1 \
    --e0-dir /home/antigravity/starfire_harbor_work_art/exp_harbor_work_art \
    --e6-dir /home/antigravity/starfire_ref_e6/exp_harbor_e6

Assembles frozen handoff directory exp_harbor_m4/exchange/shelter_m4_v1/ with:
  - NO full-tree copy of upstream dependencies (references fixed upstream commits, paths & SHA-256!)
  - Complete channel/camera/anchor/cost metadata + editable local proxy + clean scripts
  - freeze.json covering every file inside shelter_m4_v1/ (strictly excluding freeze.json itself!)
"""
import argparse
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

UPSTREAM_COMMITS = {
    "M1b": "58be51168c2d30f4ef295117f5536641922d4895",
    "M1": "c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431",
    "E0": "a042c28a0f746ebb1b6ecced053f133c31269795",
    "E6": "221eaa2eb2c922604f6b8ea26715df07c496b0e1",
}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def dir_stats(root: Path):
    n_files, total_b = 0, 0
    for p in root.rglob("*"):
        if p.is_file():
            n_files += 1
            total_b += p.stat().st_size
    return {"files": n_files, "bytes": total_b, "mib": round(total_b / (1024 * 1024), 2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--m1b-dir", type=Path, required=True)
    ap.add_argument("--m1-dir", type=Path, required=True)
    ap.add_argument("--e0-dir", type=Path, required=True)
    ap.add_argument("--e6-dir", type=Path, required=True)
    args = ap.parse_args()

    out_dir = args.out_dir.resolve()
    m1b_dir = args.m1b_dir.resolve()
    m1_dir = args.m1_dir.resolve()
    e0_dir = args.e0_dir.resolve()
    e6_dir = args.e6_dir.resolve()

    ex_dir = out_dir / "exchange/shelter_m4_v1"
    if ex_dir.exists():
        shutil.rmtree(ex_dir)
    for sub in ["static", "occupancy_check", "gen_pack", "scene", "meta", "scripts"]:
        (ex_dir / sub).mkdir(parents=True, exist_ok=True)

    # 1. Build unified data/m4_anchors.json combining shelter registration + holdout + tri-cam + error-trap anchors
    reg_eval = json.loads((out_dir / "data/m4_step1_registration_eval.json").read_text())
    aln_occ = json.loads((out_dir / "data/m4_aligned_channels_and_occupancy.json").read_text())
    err_trap = json.loads((out_dir / "data/m4_catchable_error_trap.json").read_text())
    m4_anchors = {
        "schema": "starfire_m4_anchors_v1",
        "excluded_upstream_inferred_anchors": ["M1b A11 (brazier inferred)", "M1b A12 (brazier inferred)"],
        "shelter_registration_10_pts": [p for p in reg_eval["points"] if p["group"] == "registration"],
        "shelter_independent_holdout_6_pts": [p for p in reg_eval["points"] if p["group"] == "held_out"],
        "tricam_6_unoccluded_correspondences": aln_occ["tricam_6_correspondences"],
        "m4_cam_independent_unoccluded_holdout_6_pts": err_trap["fault1_deliberate_bad_camera"]["points"],
    }
    (out_dir / "data/m4_anchors.json").write_text(json.dumps(m4_anchors, indent=2, ensure_ascii=False) + "\n")

    # 2. Copy static aligned plate & reusable channels
    static_files = [
        ("layers/m4_static_aligned/m4_plate.png", "Clean unmarked Style E static plate (1344x756 sRGB RGB, 0 dynamic actors, 0 LSB outside cliff fix)"),
        ("layers/m4_static_aligned/depth_m.exr", "Metric linear camera-Z depth (float32 EXR, 1-spp 0-AA)"),
        ("layers/m4_static_aligned/static_rg16_id.png", "Packed RG16 depth (depthScaleM=0.003) + B=Object ID + A=255, aligned to painted overhanging rafters"),
        ("layers/m4_static_aligned/normal_world.exr", "World-space unit normal (float32 EXR, Z-up metric convention)"),
        ("layers/m4_static_aligned/normal_cam.png", "Camera-space normal PNG (8-bit RGB: +X right, +Y up, +Z toward camera mapped to [0,255])"),
        ("layers/m4_static_aligned/id.png", "Aligned 8-bit static object pass_index mask (includes ID=31 posts, 32 roof+rafter tails, 33 amphorae)"),
        ("layers/m4_static_aligned/water.png", "Aligned 8-bit river water mask (trimmed to sunlit rocky shore while preserving dark reflections)"),
        ("layers/m4_static_aligned/fg_occluders.png", "Aligned 8-bit foreground occluder mask (shelter posts + overhanging rafter tails + near jetty piles)"),
        ("layers/m4_static_aligned/walkable_mask.png", "8-bit walkable surface mask (foreground stone quay + wooden jetty deck, minus posts/piles)"),
        ("layers/m4_static_aligned/m4_white_model.png", "Clay white-model guidance render from Cam_M4_Shelter (1344x756)"),
        ("layers/m4_static_aligned/m4_old_plate_reproj.png", "Multi-view E0+M1 old-plate reprojection into Cam_M4_Shelter (42.57% visible)"),
        ("layers/m4_static_aligned/m4_grazing_stretch_mask.png", "8-bit grazing-angle & magnification stretch mask (20.94%)"),
        ("layers/m4_static_aligned/m4_disoccluded_new_mask.png", "8-bit newly exposed disoccluded surface + new sky mask (57.43%)"),
    ]
    purposes = {}
    for rel_src, desc in static_files:
        dst = ex_dir / "static" / Path(rel_src).name
        shutil.copy2(out_dir / rel_src, dst)
        purposes[str(dst.relative_to(ex_dir))] = desc

    # 3. Copy occupancy verification composites
    occ_files = [
        ("layers/m4_occupancy_e6/m4_occupancy_comp_f111.png", "E6 Version B f111 (crate lift) 3D occupancy composite rendered directly from Cam_M4_Shelter"),
        ("layers/m4_occupancy_e6/m4_occupancy_comp_f136.png", "E6 Version B f136 (crate landed in ship hold) 3D occupancy composite rendered directly from Cam_M4_Shelter"),
    ]
    for rel_src, desc in occ_files:
        dst = ex_dir / "occupancy_check" / Path(rel_src).name
        shutil.copy2(out_dir / rel_src, dst)
        purposes[str(dst.relative_to(ex_dir))] = desc

    # 4. Copy generation & single local fix traceability pack
    gen_files = [
        ("layers/m4_gen_pack/m4_plate_cand_v1_raw.png", "Base Style E candidate #1 before localized cliff patch (preserved for traceability)"),
        ("layers/m4_gen_pack/m4_local_fix_mask_feathered.png", "Feathered localized cliff fix mask (11.71% support, hard 0 on real bridge/shelter/jetty)"),
        ("layers/m4_gen_pack/m4_local_fix_guide.png", "Visual guidance input used for single localized phantom-arch removal patch"),
        ("layers/m4_gen_pack/prompt_m4_v1.txt", "Exact Style E base candidate generation prompt"),
        ("layers/m4_gen_pack/prompt_m4_local_fix_v1.txt", "Exact single localized cliff fix prompt"),
    ]
    for rel_src, desc in gen_files:
        dst = ex_dir / "gen_pack" / Path(rel_src).name
        shutil.copy2(out_dir / rel_src, dst)
        purposes[str(dst.relative_to(ex_dir))] = desc

    # 5. Copy editable local shelter proxy scene
    dst_blend = ex_dir / "scene/scene_m4_shelter_proxy.blend"
    shutil.copy2(out_dir / "scene/scene_m4_shelter_proxy.blend", dst_blend)
    purposes["scene/scene_m4_shelter_proxy.blend"] = "Editable local shelter proxy (+980 verts/+788 faces) with locked bridge/jetty/posts untouched (0.000m drift)"

    # 6. Copy scripts
    script_descs = {
        "step1_audit_arch2_and_shelter_blender.py": "Step 1: Arch 2 4-category audit & right-shore shelter 3D extraction",
        "step1b_render_step1_boards.py": "Step 1b: Shelter registration + held-out eval & Step 1A/1B boards",
        "step2_build_refined_shelter_proxy_and_candidates.py": "Step 2: Local shelter detail proxy & 2 eye-height white-model candidates",
        "step3_export_m4_spatial_pack.py": "Step 3: Export 1344x756 spatial channels (depth/normal/id/white-model)",
        "step3b_compute_reproj_and_masks.py": "Step 3b: Multi-view E0+M1 reprojection, stretch & disocclusion masks",
        "step4_render_e6_occupancy_and_occlusion.py": "Step 4: Render E6 Version B f111/f136 ship/worker/crate from Cam_M4_Shelter",
        "step4b_align_channels_and_audit_m4.py": "Step 4b: Composite clean plate, align channels, occupancy & error-trap QA",
        "serve_replay.py": "Zero-dependency HTTP/1.1 Range (206) server for offline review bench",
        "verify_m4_replay_browser.py": "Headless Chromium 720p/1080p automated QA & proof board generator",
        "step6_freeze_and_audit_cost.py": "Step 6: Assemble frozen shelter_m4_v1 handoff, cost audit & freeze.json",
    }
    for sname, sdesc in script_descs.items():
        sp = out_dir / "scripts" / sname
        if sp.exists():
            shutil.copy2(sp, ex_dir / "scripts" / sname)
            purposes[f"scripts/{sname}"] = sdesc

    # 7. Copy metadata JSONs (except storage/cost which we compute right after!)
    meta_files = [
        ("data/camera_m4_shelter.json", "Canonical Cam_M4_Shelter camera intrinsics & extrinsics (28mm, 36x20.25mm, eye 1.60m)"),
        ("data/m4_anchors.json", "Unified M4 anchor catalog (10 reg + 6 shelter holdout + 6 unoccluded tri-cam + 6 M4 holdout)"),
        ("data/m4_step1_3d_audit.json", "Step 1 Arch 2 raycast 4-category audit & shelter geometry facts"),
        ("data/m4_step1_registration_eval.json", "Step 1 shelter registration & held-out error table (math vs paint edge)"),
        ("data/m4_step2_candidates_meta.json", "Step 2 local proxy delta stats & CandA 35mm vs CandB 28mm comparison"),
        ("data/m4_step3_spatial_prep_stats.json", "Step 3 E0+M1 reprojection, grazing stretch & disoccluded new area stats"),
        ("data/m4_aligned_channels_and_occupancy.json", "Step 4 aligned channel stats, tri-cam C1-C6 metrics & E6 B f111/f136 occlusion"),
        ("data/m4_catchable_error_trap.json", "Step 5b deliberate bad-camera & bad-post catchable error trap metrics"),
        ("data/m4_browser_qa_report.json", "Step 5c Headless Chromium 720p/1080p browser QA report"),
    ]
    for rel_src, desc in meta_files:
        dst = ex_dir / "meta" / Path(rel_src).name
        shutil.copy2(out_dir / rel_src, dst)
        purposes[str(dst.relative_to(ex_dir))] = desc

    # 8. Compute exact storage & cost audit JSON (before freeze.json)
    cand_meta = json.loads((out_dir / "data/m4_step2_candidates_meta.json").read_text())
    prep_meta = json.loads((out_dir / "data/m4_step3_spatial_prep_stats.json").read_text())
    sub_sizes = {}
    for sub in ["static", "occupancy_check", "gen_pack", "scene", "meta", "scripts"]:
        sub_sizes[sub] = dir_stats(ex_dir / sub)
    # Estimate storage_and_cost size accurately after writing
    cost_audit = {
        "schema": "starfire_m4_storage_and_cost_v1",
        "proxy_delta": {
            "added_local_verts": cand_meta["added_total_verts"],
            "added_local_faces": cand_meta["added_total_faces"],
            "legacy_replaced_E0_Occluder_Props_verts": cand_meta["legacy_replaced_E0_Occluder_Props"]["verts"],
            "legacy_replaced_E0_Occluder_Props_faces": cand_meta["legacy_replaced_E0_Occluder_Props"]["faces"],
            "locked_bridge_jetty_berth_post_drift_m": 0.0,
        },
        "generation_and_retry_cost": {
            "base_style_e_generations": 1,
            "localized_inpaint_fixes": 1,
            "failed_or_discarded_generations": 0,
            "total_image_gen_calls": 2,
            "white_model_cheap_thumbnails_rendered": 2,
            "local_fix_reason": "Single coarse wedge M1_LeftBank_AbutmentCliff hallucinated as perpendicular stone arch in Candidate #1; patched cleanly inside 11.71% mask with 0 LSB drift outside mask.",
            "script_debugging_iterations_recorded": [
                "Step 1b: added out-of-frame guard for S08_Eave_BR in Cam_E0_Work & aligned H05_Quay_Coping to calibrated limestone rim.",
                "Step 2: fixed double-Z offset on M4_Quay_Coping_Edge & tuned eye-level pitch to frame both posts + rafters.",
                "Step 3b: aligned camera JSON key names (cam_to_world_4x4 / world_to_cam_4x4).",
                "Step 4b: tightened water shoreline rock-trimming via cliff-connected sunlit BFS to keep dark boulder reflections intact, and upgraded C1-C6 & H06-H11 to 100% unoccluded direct line-of-sight points.",
                "Step 5c: added 1x1 pixel readback flush in Playwright benchmark for honest Canvas 2D software latency reporting.",
            ],
        },
        "spatial_reproj_vs_new_surface": {
            "old_plate_visible_pct": prep_meta["old_plate_visible_total_pct"],
            "clean_low_stretch_pct": prep_meta["clean_low_stretch_reproj_pct"],
            "grazing_stretch_pct": prep_meta["grazing_stretch_pct"],
            "disoccluded_new_total_pct": prep_meta["disoccluded_new_total_pct"],
        },
        "handoff_shelter_m4_v1_breakdown": sub_sizes,
        "workspace_exp_harbor_m4_total_pre_freeze": dir_stats(out_dir),
    }
    cost_path = out_dir / "data/m4_storage_and_cost.json"
    cost_path.write_text(json.dumps(cost_audit, indent=2, ensure_ascii=False) + "\n")
    shutil.copy2(cost_path, ex_dir / "meta/m4_storage_and_cost.json")
    purposes["meta/m4_storage_and_cost.json"] = "Proxy vertex/face delta, generation/retry cost log, and handoff byte breakdown"

    # 9. Build locked upstream dependency references (NO full-tree copy!)
    upstream_specs = [
        ("M1b", "exp_harbor_m1b/exchange/work_bridge_m1b_v1/freeze.json", m1b_dir / "exchange/work_bridge_m1b_v1/freeze.json", "Locked M1b work-bridge freeze manifest (branch parent)"),
        ("M1b", "exp_harbor_m1b/exchange/work_bridge_m1b_v1/static/work_bridge_plate.png", m1b_dir / "exchange/work_bridge_m1b_v1/static/work_bridge_plate.png", "Locked M1b bridged work plate (read-only projection & tri-cam ref)"),
        ("M1", "exp_harbor_m1/exchange/lookback_m1_v1/freeze.json", m1_dir / "exchange/lookback_m1_v1/freeze.json", "Locked M1 lookback freeze manifest"),
        ("M1", "exp_harbor_m1/exchange/lookback_m1_v1/m1_static/m1_plate.png", m1_dir / "exchange/lookback_m1_v1/m1_static/m1_plate.png", "Locked M1 lookback clean plate (read-only projection & tri-cam ref)"),
        ("M1", "exp_harbor_m1/scene/scene_m1_shared_proxy.blend", m1_dir / "scene/scene_m1_shared_proxy.blend", "Locked shared harbor+bridge+shelter 3D proxy baseline"),
        ("E0", "exp_harbor_work_art/exchange/plate_v1/freeze.json", e0_dir / "exchange/plate_v1/freeze.json", "Locked E0 original work plate freeze manifest"),
        ("E0", "exp_harbor_work_art/exchange/plate_v1/plate.png", e0_dir / "exchange/plate_v1/plate.png", "Locked E0 original work plate (read-only shelter registration ref)"),
        ("E6", "exp_harbor_e6/scene/scene_e6_motion.blend", e6_dir / "scene/scene_e6_motion.blend", "Locked E6 Version B 3D animation poses for f111 & f136 occupancy test"),
    ]
    upstream_refs = []
    for tag, rel_repo_path, abs_p, role in upstream_specs:
        upstream_refs.append({
            "source_experiment": tag,
            "commit": UPSTREAM_COMMITS[tag],
            "repo_relative_path": rel_repo_path,
            "bytes": abs_p.stat().st_size,
            "sha256": sha256_file(abs_p),
            "usage": role,
        })

    # 10. Enumerate EVERY file inside shelter_m4_v1/ (strictly excluding freeze.json itself!)
    manifest_files = []
    total_handoff_bytes = 0
    for p in sorted(ex_dir.rglob("*")):
        if p.is_file() and p.name != "freeze.json":
            rel = str(p.relative_to(ex_dir))
            sz = p.stat().st_size
            total_handoff_bytes += sz
            manifest_files.append({
                "path": rel,
                "bytes": sz,
                "sha256": sha256_file(p),
                "purpose": purposes.get(rel, "Handoff asset"),
            })

    freeze_obj = {
        "schema": "starfire_harbor_m4_freeze_v1",
        "version": "shelter_m4_v1",
        "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "experiment": "exp_harbor_m4",
        "camera_name": "Cam_M4_Shelter",
        "scope_and_boundary": {
            "supported_build_state": "C13_wonder_100pct_complete",
            "blocked_states_verified": ["C01_river_locked_s0"],
            "validation_scope": "L3 局部走入空间方法验证（从右岸既有木棚内向外望向同一座码头、栈桥、泊位与三拱桥），严禁表述为完整 L4 仓库/全室内生产通过。",
            "dynamic_layers_baked_in_plate": False,
            "upstream_full_tree_copied": False,
        },
        "conventions": {
            "resolution": [1344, 756],
            "coordinate_system": "Right-handed metric Z-up (water Z=0.000m, quay Z=1.465m, jetty Z=1.500m, Cam_M4_Shelter eye Z=3.065m = floor + 1.600m); Blender camera looks along -Z with +Y up.",
            "color_space": "sRGB 8-bit PNG for visual plates/masks; linear float32 EXR for depth_m.exr and normal_world.exr.",
            "depth_encoding": {
                "depth_m.exr": "float32 metric camera-Z depth in meters (1-spp, 0-AA)",
                "static_rg16_id.png": "RGBA 8-bit PNG: R=high byte, G=low byte of uint16(round(depth_m / 0.003)) [depthScaleM=0.003], B=object pass_index, A=255",
            },
            "normal_encoding": {
                "normal_world.exr": "float32 world-space unit normal (Z-up)",
                "normal_cam.png": "8-bit RGB camera-space unit normal (+X right, +Y up, +Z toward camera) mapped via round((n*0.5+0.5)*255)",
            },
            "object_id_table": {
                "0": "sky / background",
                "1": "terrain / left-bank limestone cliff & shore boulders",
                "2": "harbor river water surface",
                "7": "stone three-arch bridge (locked M1_Bridge)",
                "21": "foreground cobblestone stone quay & coping edge",
                "23": "wooden jetty deck (locked E0_Jetty_Deck)",
                "24": "wooden jetty fascia",
                "25": "near mooring piles (E0_Near_Piles)",
                "26": "far water-side mooring piles (E0_Far_Piles)",
                "27": "shore lantern post & barrel/bollard props",
                "31": "M4 local detail: right-shore shelter posts, stone plinths & diagonal knee braces",
                "32": "M4 local detail: right-shore shelter timber roof beams/rafters/slats + aligned overhanging rafter tails (+55,402 px)",
                "33": "M4 local detail: shelter amphorae",
            },
        },
        "locked_upstream_dependencies_ref_only": upstream_refs,
        "summary": {
            "total_files_excluding_freeze_json": len(manifest_files),
            "total_bytes_excluding_freeze_json": total_handoff_bytes,
            "total_mib_excluding_freeze_json": round(total_handoff_bytes / (1024 * 1024), 2),
        },
        "files": manifest_files,
    }
    freeze_path = ex_dir / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_obj, indent=2, ensure_ascii=False) + "\n")
    fz_sha = sha256_file(freeze_path)
    print(f"FREEZE COMPLETE: {freeze_path}")
    print(f"  files={len(manifest_files)}, total={freeze_obj['summary']['total_mib_excluding_freeze_json']} MiB ({total_handoff_bytes:,} B)")
    print(f"  freeze.json SHA-256 = {fz_sha}")


if __name__ == "__main__":
    main()
