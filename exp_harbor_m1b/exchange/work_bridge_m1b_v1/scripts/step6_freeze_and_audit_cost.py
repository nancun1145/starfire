#!/usr/bin/env python3
"""
exp_harbor_m1b / scripts / step6_freeze_and_audit_cost.py
Runs under /usr/bin/python3:
  /usr/bin/python3 exp_harbor_m1b/scripts/step6_freeze_and_audit_cost.py \
    --work-art-dir /home/antigravity/starfire_harbor_work_art/exp_harbor_work_art \
    --m1-dir /home/antigravity/starfire_harbor_m1/exp_harbor_m1 \
    --e6-dir /home/antigravity/starfire_ref_e6/exp_harbor_e6 \
    --out-dir /home/antigravity/starfire_harbor_m1b/exp_harbor_m1b

Populates the frozen handoff directory exchange/work_bridge_m1b_v1/, computes exact storage &
runtime incremental byte costs, writes data/m1b_storage_and_cost.json, writes
exchange/work_bridge_m1b_v1/freeze.json (strictly excluding freeze.json itself), and validates
every file hash & relative path inside freeze.json.
"""
import argparse
import datetime
import hashlib
import json
import shutil
from pathlib import Path


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def dir_size(p: Path) -> int:
    if not p.exists():
        return 0
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work-art-dir", type=Path, required=True)
    ap.add_argument("--m1-dir", type=Path, required=True)
    ap.add_argument("--e6-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    work_art = args.work_art_dir.resolve()
    m1_dir = args.m1_dir.resolve()
    e6_dir = args.e6_dir.resolve()
    out_dir = args.out_dir.resolve()

    ex_dir = out_dir / "exchange/work_bridge_m1b_v1"
    if ex_dir.exists():
        shutil.rmtree(ex_dir)
    for sub in ["static", "inpaint_pack", "meta", "scripts"]:
        (ex_dir / sub).mkdir(parents=True, exist_ok=True)

    # 1. Compute exact runtime & storage cost metrics FIRST so m1b_storage_and_cost.json goes into meta/!
    orig_plate_p = work_art / "exchange/plate_v1/plate.png"
    orig_water_p = work_art / "exchange/plate_v1/water.png"
    orig_deck_p = work_art / "exchange/plate_v1/receiver_deck.png"
    orig_shd_p = work_art / "exchange/plate_v1/occlusion/static_shadow_mask.png"
    orig_fg_p = work_art / "exchange/plate_v1/occlusion/fg_static_occluder_mask.png"
    e6_rg16_p = e6_dir / "layers/replay_assets/static/static_rg16_id.png"

    patched_dir = out_dir / "layers/e0_patched_static"
    runtime_old_bytes = (
        orig_plate_p.stat().st_size
        + e6_rg16_p.stat().st_size
        + orig_water_p.stat().st_size
        + orig_shd_p.stat().st_size
        + orig_deck_p.stat().st_size
    )
    # If Team 01 swaps the 4 updated static channels (keeping receiver_deck unchanged, AND keeping orig_plate only if A/B toggle is shipped)
    runtime_new_swap_bytes = (
        (patched_dir / "work_bridge_plate.png").stat().st_size
        + (patched_dir / "static_rg16_id.png").stat().st_size
        + (patched_dir / "water.png").stat().st_size
        + (patched_dir / "static_shadow_mask.png").stat().st_size
        + orig_deck_p.stat().st_size
    )
    runtime_delta_swap_bytes = runtime_new_swap_bytes - runtime_old_bytes
    runtime_delta_with_toggle_bytes = runtime_new_swap_bytes + orig_plate_p.stat().st_size - runtime_old_bytes

    cost_metrics = {
        "schema": "starfire_m1b_storage_and_cost_v1",
        "evidence_tags": {
            "measured_bytes_and_attempts": "实测",
            "estimated_manual_and_machine_minutes": "估算（按本轮实际工作流记录整理）",
            "real_device_gpu_cost": "未测",
        },
        "ai_generation": {
            "attempts_total": 1,
            "attempts_failed": 0,
            "attempts_adopted": 1,
            "output_resolution": [1344, 756],
            "external_paid_api_cost_usd": 0.0,
            "note": "严格遵守单次局部精绘约束（精绘只试一处）；单次命中，掩膜外 0 LSB 逐像素回贴原清底。",
        },
        "runtime_static_package_bytes": {
            "e6_original_5_static_files_bytes": runtime_old_bytes,
            "m1b_patched_5_static_files_bytes": runtime_new_swap_bytes,
            "net_delta_if_replacing_plate_bytes": runtime_delta_swap_bytes,
            "net_delta_if_keeping_orig_plate_for_instant_toggle_bytes": runtime_delta_with_toggle_bytes,
            "per_file_bytes": {
                "orig_plate.png": orig_plate_p.stat().st_size,
                "work_bridge_plate.png": (patched_dir / "work_bridge_plate.png").stat().st_size,
                "orig_static_rg16_id.png": e6_rg16_p.stat().st_size,
                "patched_static_rg16_id.png": (patched_dir / "static_rg16_id.png").stat().st_size,
                "orig_water.png": orig_water_p.stat().st_size,
                "patched_water.png": (patched_dir / "water.png").stat().st_size,
                "orig_static_shadow_mask.png": orig_shd_p.stat().st_size,
                "patched_static_shadow_mask.png": (patched_dir / "static_shadow_mask.png").stat().st_size,
                "receiver_deck.png_unchanged": orig_deck_p.stat().st_size,
            },
            "e6_dynamic_layers_rerender_cost": {
                "worker_e6_f1_frames_to_rerender": 0,
                "crate_frames_to_rerender": 0,
                "ship_f1_frames_to_rerender": 0,
                "deck_A_T3_alpha_e6_frames_to_rebake": 0,
                "water_V2_rgba_frames_to_rebake": 0,
                "summary": "100% E6 成片 B 动层零重渲、零重烘；仅替换 4 个静态贴图（plate / static_rg16_id / water / static_shadow_mask）并沿用原 receiver_deck.png。",
            },
        },
        "workflow_effort_log": {
            "manual_adjustments": [
                "修复 step1 俯视图右侧裁切与 M1 旧写死标签溯源",
                "修正 step1 脚本中 ship ID uint8 溢出（301->45）为 int32 复验",
                "微调 step3 羽化掩膜：在水面边缘加入 14px 余弦衰减消除 y=320/347 硬切缝，并为切水尖补足 1.0 不透明石材支撑",
                "修正 step4 静态遮罩路径（plate_v1/occlusion/）并补充 240f 工人像素级 alpha 重叠检验",
                "修正 replay/index.html 15 锚点叠加字段读取（projections[activeCam].{u,v}）并重跑 Chromium QA",
            ],
            "script_runs_failed_and_fixed": 4,
            "machine_wait_wallclock_summary_sec_est": {
                "blender_part1_part2_static_and_bvh_s": 42,
                "single_shot_localized_inpaint_s": 134,
                "step4_e6_11kf_plus_210f_composite_and_pyav_mp4_s": 212,
                "step5_headless_chromium_720p_1080p_qa_s": 24,
            },
            "manual_intervention_minutes_est": 25,
        },
        "directory_sizes_bytes": {
            "layers_e0_patched_static": dir_size(patched_dir),
            "layers_e0_inpaint_pack": dir_size(out_dir / "layers/e0_inpaint_pack"),
            "layers_e0_unified_static": dir_size(out_dir / "layers/e0_unified_static"),
            "movies": dir_size(out_dir / "movies"),
            "qa": dir_size(out_dir / "qa"),
            "replay": dir_size(out_dir / "replay"),
        },
    }
    (out_dir / "data/m1b_storage_and_cost.json").write_text(json.dumps(cost_metrics, indent=2, ensure_ascii=False) + "\n")

    # 2. Copy all frozen handoff files with explicit descriptions
    copy_spec = [
        # static/
        (patched_dir / "work_bridge_plate.png", "static/work_bridge_plate.png", "补绘候选作业清底（1344×756 sRGB PNG，掩膜外与原画 0 LSB 逐像素一致）"),
        (orig_plate_p, "static/orig_plate.png", "原始锁定作业清底副本（来自 plate_v1/plate.png，供 01 切回原画开关使用）"),
        (patched_dir / "edit_diff_mask.png", "static/edit_diff_mask.png", "羽化局部编辑权重遮罩（L8，0=原画不变，255=完全补绘）"),
        (patched_dir / "edit_diff_binary.png", "static/edit_diff_binary.png", "实际发生像素改动的二值区域遮罩（335,263 px = 33.00%）"),
        (out_dir / "layers/e0_inpaint_pack/e0_bridge_painted_stone_mask.png", "static/e0_bridge_painted_stone_mask.png", "补绘实心石材占据区（三拱桥墩/拱脚/切水尖+内河港石台+远岸，198,874 px）"),
        (patched_dir / "static_rg16_id.png", "static/static_rg16_id.png", "更新后 16-bit 线性深度+ID 通道（depthScaleM=0.003m；石材外与 E6 原件逐字节一致，石材内写入统一代理深度与 B=17/11/12）"),
        (patched_dir / "water.png", "static/water.png", "更新后静态水域掩膜（扣除 198,874 px 补绘石材，阻止水波/倒影爬石）"),
        (patched_dir / "static_shadow_mask.png", "static/static_shadow_mask.png", "更新后静态阴影掩膜（补充上游河面桥影，receiver_deck & ~static_shadow_mask 保持 100% 不变）"),
        (patched_dir / "id.png", "static/id.png", "统一空间 Cam_E0_Work 语义 ID 图（含切水尖，ID=7 三拱桥 / ID=11 内河港 / ID=1 远岸）"),
        (patched_dir / "depth_m.exr", "static/depth_m.exr", "统一空间 Cam_E0_Work 32-bit 浮点线性深度图（米）"),
        (out_dir / "layers/e0_unified_static/e0_unified_white_model.png", "static/e0_unified_white_model.png", "同机位 Cam_E0_Work 无演员统一白模参考渲染"),
        (out_dir / "layers/e0_unified_static/bridge_visible_mask.png", "static/bridge_visible_mask.png", "3D 代理实裁 Cam_E0_Work 可见三拱桥掩膜（175,924 px = 17.31%）"),
        # inpaint_pack/
        (out_dir / "layers/e0_inpaint_pack/e0_bridge_inpaint_guide.png", "inpaint_pack/e0_bridge_inpaint_guide.png", "单次局部补绘输入引导图（原画+同机位白模直嵌）"),
        (out_dir / "layers/e0_inpaint_pack/e0_bridge_edit_mask_feathered.png", "inpaint_pack/e0_bridge_edit_mask_feathered.png", "局部编辑羽化保护掩膜（水区/甲板影区/前景石岸 0 px 侵入）"),
        (out_dir / "layers/e0_inpaint_pack/e0_bridge_edit_mask_binary.png", "inpaint_pack/e0_bridge_edit_mask_binary.png", "局部编辑支撑域二值掩膜（380,345 px = 37.43%）"),
        (out_dir / "layers/e0_inpaint_pack/prompt_v1.txt", "inpaint_pack/prompt_v1.txt", "单次局部定点编辑完整提示词与输入图顺序说明"),
        # meta/
        (work_art / "exchange/plate_v1/camera.json", "meta/camera_e0_work.json", "锁定原作业近景 Cam_E0_Work 内外参（来自 plate_v1）"),
        (m1_dir / "exchange/lookback_m1_v1/meta/camera_m1_lookback.json", "meta/camera_m1_lookback.json", "正式回望机位 Cam_M1_Lookback (-36.5,75.5,14.8) 单一真值源"),
        (out_dir / "data/m1b_unified_anchors_audit.json", "meta/m1b_unified_anchors_audit.json", "统一 15 锚点单一真值源及 M1 旧报告/俯视图错配溯源"),
        (out_dir / "data/m1b_part1_part2_audit.json", "meta/m1b_part1_part2_audit.json", "Part 1 渲染相机 EXR/ID 零误差核验 + Part 2 实裁面积与 93 帧 3D BVH 净空"),
        (out_dir / "data/m1b_patch_eval.json", "meta/m1b_patch_eval.json", "Part 3 单次补绘质量、掩膜外 0 LSB、轮廓边缘距与 93 帧船重叠评测"),
        (out_dir / "data/m1b_e6_compat_audit.json", "meta/m1b_e6_compat_audit.json", "Part 4 E6 成片 B 11 帧对照、240 帧边界与可检水波爬石错误反例"),
        (out_dir / "data/m1b_browser_qa_report.json", "meta/m1b_browser_qa_report.json", "Part 5 Headless Chromium 720p/1080p 交互审片实测报告"),
        (out_dir / "data/m1b_storage_and_cost.json", "meta/m1b_storage_and_cost.json", "运行时增量字节、复用成本与工作量账单"),
    ]
    # Add all reproducible scripts
    for sc in sorted((out_dir / "scripts").glob("*.py")):
        copy_spec.append((sc, f"scripts/{sc.name}", f"可复跑脚本：{sc.name}"))

    entries = []
    for src, rel, purpose in copy_spec:
        assert src.exists(), f"Missing handoff source: {src}"
        dst = ex_dir / rel
        shutil.copy2(src, dst)
        entries.append({
            "path": rel,
            "bytes": dst.stat().st_size,
            "sha256": sha256_file(dst),
            "purpose": purpose,
        })

    # 3. Write freeze.json (strictly excluding freeze.json itself!)
    freeze = {
        "schema": "starfire_harbor_work_bridge_m1b_freeze_v1",
        "version": "work_bridge_m1b_v1",
        "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "verdict": "采纳局部补绘 (adopt_localized_bridge_patch)",
        "supported_scope": {
            "allowed_build_states": ["C13_wonder_100pct_complete"],
            "blocked_build_states": ["C01_river_locked_s0", "any_unbuilt_or_unknown_state"],
            "rule": "只展示 C13 满建终态；C01 河港未建态严格阻断并清空全部建成桥墩与动态层（simDispatch=0）。",
            "toggle_to_original_plate": "提供 static/orig_plate.png 与审片台一键瞬切开关（T 键），可随时无损切回原清底。",
        },
        "coordinate_and_color_conventions": {
            "resolution_px": [1344, 756],
            "fps": 24,
            "focal_length_mm": 35.0,
            "world_axis": "Right-handed metric Z-up (water Z=0.000 m, jetty deck Z=1.500 m)",
            "color_space_plates": "sRGB 8-bit PNG (composite in Linear Rec.709 matching Team 01 E6 shader)",
            "depth_encoding_rg16_id": {
                "formula": "depth_m = ((R << 8) | G) * 0.003",
                "depth_scale_m": 0.003,
                "depth_eps_m": 0.008,
                "channel_b_ids": {
                    "1..7": "Preserved 100% byte-identical from locked E6 static_rg16_id.png outside painted stone",
                    "17": "Bridge_3Arch (including chamfered cutwater base extension)",
                    "11": "Inner_Harbor_Quay (visible through Arch 2)",
                    "12": "Far_Bank_Sliver (visible through Arch 3)",
                },
            },
            "shadow_floor_lin_rec709": [0.022, 0.017, 0.012],
        },
        "locked_upstream_inputs": {
            "exp_harbor_m1": {
                "branch": "exp/harbor-m1",
                "commit": "c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431",
                "camera_m1_lookback_sha256": sha256_file(m1_dir / "exchange/lookback_m1_v1/meta/camera_m1_lookback.json"),
                "m1_plate_sha256": sha256_file(m1_dir / "exchange/lookback_m1_v1/m1_static/m1_plate.png"),
                "m1_freeze_sha256": sha256_file(m1_dir / "exchange/lookback_m1_v1/freeze.json"),
            },
            "exp_harbor_e6": {
                "branch": "exp/harbor-e6",
                "commit": "221eaa2eb2c922604f6b8ea26715df07c496b0e1",
                "mode": "B_E6",
                "e6_freeze_sha256": sha256_file(e6_dir / "exchange/motion_e6_v1/freeze.json"),
                "e6_static_rg16_id_sha256": sha256_file(e6_rg16_p),
            },
            "exp_harbor_work_art": {
                "branch": "exp/harbor-work-art",
                "commit": "a042c28a0f746ebb1b6ecced053f133c31269795",
                "plate_png_sha256": sha256_file(orig_plate_p),
                "camera_json_sha256": sha256_file(work_art / "exchange/plate_v1/camera.json"),
            },
        },
        "unchanged_upstream_channel_refs": {
            "receiver_deck.png": {
                "source_repo_path": "exp_harbor_work_art/exchange/plate_v1/receiver_deck.png",
                "commit": "a042c28a0f746ebb1b6ecced053f133c31269795",
                "bytes": orig_deck_p.stat().st_size,
                "sha256": sha256_file(orig_deck_p),
                "status": "UNCHANGED_REUSE_DIRECTLY",
            },
            "fg_static_occluder_mask.png": {
                "source_repo_path": "exp_harbor_work_art/exchange/plate_v1/occlusion/fg_static_occluder_mask.png",
                "commit": "a042c28a0f746ebb1b6ecced053f133c31269795",
                "bytes": orig_fg_p.stat().st_size,
                "sha256": sha256_file(orig_fg_p),
                "status": "UNCHANGED_REUSE_DIRECTLY",
            },
        },
        "e6_b_integration_summary": {
            "swap_static_files": [
                "static/work_bridge_plate.png (replaces plate.png; keep orig_plate.png if exposing toggle)",
                "static/static_rg16_id.png",
                "static/water.png",
                "static/static_shadow_mask.png",
            ],
            "keep_unchanged_static_files": ["receiver_deck.png", "fg_static_occluder_mask.png"],
            "reuse_e6_b_dynamic_layers_verbatim": [
                "layers/worker_e6_f1_rgba + worker_e6_f1_rg16_id",
                "layers/crate_e6_f1_rgba + crate_e6_f1_rg16_id (f000..f119) & replay_assets/e3/crate_painterly_rgba (f120..f239)",
                "layers/deck_A_T3_alpha_e6",
                "layers/replay_assets/e3/ship_f1_rgba + rg16_depth/ship",
                "layers/replay_assets/e4/water_V2_rgba",
            ],
        },
        "file_count": len(entries),
        "total_bytes_excluding_freeze_json": sum(e["bytes"] for e in entries),
        "files": entries,
    }
    freeze_path = ex_dir / "freeze.json"
    freeze_path.write_text(json.dumps(freeze, indent=2, ensure_ascii=False) + "\n")

    # Self-verify every entry in freeze.json & ensure freeze.json is NOT listed inside itself
    loaded = json.loads(freeze_path.read_text())
    for e in loaded["files"]:
        assert e["path"] != "freeze.json"
        fp = ex_dir / e["path"]
        assert fp.exists() and fp.stat().st_size == e["bytes"] and sha256_file(fp) == e["sha256"]
    print(f"FREEZE VERIFIED OK: {loaded['file_count']} files, {loaded['total_bytes_excluding_freeze_json']:,} bytes")
    print(f"freeze.json SHA-256: {sha256_file(freeze_path)}")


if __name__ == "__main__":
    main()
