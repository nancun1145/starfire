#!/usr/bin/env python3
"""
W3b Step 5: Populate exchange/weathering_w3b_v1/, write freeze.json (STRICTLY excluding self),
write exp_weathering_w3b/SHA256SUMS (STRICTLY excluding self), verify zero stray __pycache__,
and build /home/antigravity/exp_weathering_w3b_v1.zip.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


HANDOFF_COPY_MAP: list[tuple[str, str, str]] = [
    ("data/presets_w3b.json", "presets_w3b.json", "共用参数：三机位统一天气时钟 5 态（S0-S4）与干燥演化时间轴（独立于动作帧 f）"),
    ("data/w3b_shared_world_state.json", "w3b_shared_world_state.json", "共用参数：Blender Z-up 共享世界几何、材料参数、3D 屋面垂直雨线与精确 3D 棚顶太阳影"),
    ("data/w3b_geometry_and_tricam_audit.json", "w3b_geometry_and_tricam_audit.json", "实测审计：步骤 1 棚檐 3D 几何、M4 画面内干区=0 px 实证、太阳影面积与三镜共视统计"),
    ("data/w3b_eval_metrics.json", "w3b_eval_metrics.json", "实测审计：步骤 2 M4 f161 A/B/C 评测、G 通道省略消融、M1 增量遮雨与三镜相关性"),
    ("data/w3b_tricam_verify_audit.json", "w3b_tricam_verify_audit.json", "实测审计：步骤 3 M4b 四关键帧 0-LSB 对位/回零/保护账单、双故障门禁与每镜增量成本"),
    ("data/w3b_browser_qa_report.json", "w3b_browser_qa_report.json", "实测审计：干净目录离线 Headless Chromium 720p/1080p 零报错 QA 报告"),
    ("data/blind_m4_answer_key.json", "blind_m4_answer_key.json", "Cam_M4_Shelter f161 720p 无字盲切样本答案键"),
    ("layers/m4_stone_quay_B_mask_rgba.png", "m4_stone_quay_B_mask_rgba.png", "M4 石岸推荐运行图（B 档，Linear RGBA8，8px 外扩，含精确 3D 棚顶太阳影）"),
    ("layers/m4_wood_jetty_B_noG_mask_rgba.png", "m4_wood_jetty_B_noG_mask_rgba.png", "M4 木栈桥推荐运行图（B_noG，Linear RGBA8，安全省略 G 省 10,057 B）"),
    ("layers/m4_stone_quay_protected_roi.png", "m4_stone_quay_protected_roi.png", "M4 石岸不可写保护区 ROI 回归真值（立柱/屋面/水/桥/前景遮挡）"),
    ("layers/m4_wood_jetty_protected_roi.png", "m4_wood_jetty_protected_roi.png", "M4 木栈桥不可写保护区 ROI 回归真值（2px 桩/边梁/水缘保护）"),
    ("layers/m1_stone_quay_C_shelter_delta_l8.png", "m1_stone_quay_C_shelter_delta_l8.png", "M1 旧机位共享 3D 遮雨增量对照图（L8，1,124 px 屋下 / 1,239 px 含檐口带）"),
    ("layers/m1_stone_quay_w3b_synced_rgba.png", "m1_stone_quay_w3b_synced_rgba.png", "M1 旧机位可选同步版（将 3D 遮雨折入 A、精确 3D 棚顶影写入 B，零新通道，-1,163 B）"),
    ("layers/fault_m4_sun_shadow_as_roof_stone_rgba.png", "fault_m4_sun_shadow_as_roof_stone_rgba.png", "故障 1 注入回归图（误把棚顶斜向太阳影 34,735 px 当屋面干区）"),
    ("shots/board0_w3b_plan_and_coverage.png", "board0_w3b_plan_and_coverage.png", "图板 0：3D 屋面垂直投影平面图与 Cam_M4_Shelter 彩色覆盖图"),
    ("shots/board1_w3b_m4_f161_ABC_S2_S3_S4.png", "board1_w3b_m4_f161_ABC_S2_S3_S4.png", "图板 1：M4b f161 A/B/C 最小对照（S2/S3/S4 + 1:1 石板与人物脚底）"),
    ("shots/board2_w3b_m1_incremental_shelter_and_corr.png", "board2_w3b_m1_incremental_shelter_and_corr.png", "图板 2：旧机位 M1 共享遮雨增量与 3D 棚顶太阳影同步对照"),
    ("shots/board3_w3b_tricam_sync_and_4frames.png", "board3_w3b_tricam_sync_and_4frames.png", "图板 3：三镜同一时刻对照（f111/136/145/161, S3 28m）与 1:1 四帧细查"),
    ("shots/board4_w3b_catchable_faults.png", "board4_w3b_catchable_faults.png", "图板 4：双自动门禁故障例（把太阳影当屋檐 + 跨相机时钟错开）"),
    ("tools/step1_audit_shelter_geometry_and_tricam.py", "step1_audit_shelter_geometry_and_tricam.py", "复现脚本：步骤 1 棚檐 3D 几何投影、平面覆盖图与三镜共视统计"),
    ("tools/step2_build_w3b_fields_and_eval_ABC.py", "step2_build_w3b_fields_and_eval_ABC.py", "复现脚本：步骤 2 共享遮雨场、M4 掩码构建、f161 A/B/C 与 M1 增量对照"),
    ("tools/step3_composite_m4b_and_tricam_verify.py", "step3_composite_m4b_and_tricam_verify.py", "复现脚本：步骤 3 M4b/M3 三镜四帧合成、保护审计与双故障门禁"),
    ("tools/run_w3b_browser_qa.py", "run_w3b_browser_qa.py", "复现脚本：干净目录离线 Headless Chromium 720p/1080p QA"),
]

STATIC_DOC_PURPOSES = {
    "CHANNEL_SPEC.md": "通道定义、Blender Z-up 坐标/Linear Rec.709 色彩约定、遮雨防重乘与 M4b 合成顺序",
    "REUSE_AND_COST_GUIDE.md": "跨场景复用决策树、三机位增量成本总账与工程避坑指南",
}


def package_all(w3b_repo: Path, zip_out: Path) -> dict:
    w3b_dir = w3b_repo / "exp_weathering_w3b"
    ex_dir = w3b_dir / "exchange/weathering_w3b_v1"
    ex_dir.mkdir(parents=True, exist_ok=True)

    # 1. Copy handoff files into exchange/weathering_w3b_v1/
    purposes = dict(STATIC_DOC_PURPOSES)
    for src_rel, dst_name, purpose in HANDOFF_COPY_MAP:
        src_p = w3b_dir / src_rel
        assert src_p.exists(), f"Missing handoff source: {src_p}"
        shutil.copy2(src_p, ex_dir / dst_name)
        purposes[dst_name] = purpose

    # 2. Build freeze.json (STRICTLY EXCLUDING freeze.json itself!)
    entries = []
    for p in sorted(ex_dir.iterdir()):
        if not p.is_file() or p.name == "freeze.json":
            continue
        entries.append({
            "relative_path": p.name,
            "purpose": purposes.get(p.name, "W3b handoff artifact"),
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
        })

    freeze = {
        "schema_version": "starfire_w3b_freeze_v1",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "experiment_dir": "exp_weathering_w3b",
        "handoff_dir": "exp_weathering_w3b/exchange/weathering_w3b_v1",
        "target_branch": "exp/weathering-w3b",
        "parent_commit": "e4194d08dae191f5b6bda5b6d730d36f7d1e70d7",
        "manifest_self_excluded": True,
        "fixed_upstream_inputs": [
            {
                "id": "w3_rain",
                "repo": "nancun1145/starfire",
                "commit": "e4194d08dae191f5b6bda5b6d730d36f7d1e70d7",
                "path": "exp_weathering_w3/",
                "role": "Parent commit; shared world state, presets, M1 C_noG/B masks, W2b E0 D masks & Linear Rec.709 shader",
                "recovery_cmd": "git worktree add ../starfire_w3b exp/weathering-w3b",
            },
            {
                "id": "shelter_m4b",
                "repo": "nancun1145/starfire",
                "commit": "3ccf586e3d92759fc71463ee90e9e9c3a2a5ed58",
                "path": "exp_harbor_m4b/",
                "role": "Cam_M4_Shelter Tier C motion layers (f111..f161 water_b, deck_shadow_c, worker_c, crate_c, ship_cached), parity stills & Linear compositor",
                "recovery_cmd": "git worktree add --detach ../starfire_ro_m4b 3ccf586e3d92759fc71463ee90e9e9c3a2a5ed58",
            },
            {
                "id": "shelter_m4",
                "repo": "nancun1145/starfire",
                "commit": "63673a19e58f0bb990455313e4ea4c377ebdd79e",
                "path": "exp_harbor_m4/exchange/shelter_m4_v1/",
                "role": "m4_plate.png, static_rg16_id.png, depth_m.exr, id.png, fg_occluders.png, water.png, disoccluded_new_mask, camera_m4_shelter.json & exact Blender roof proxy geometry",
                "recovery_cmd": "git worktree add --detach ../starfire_ro_m4 63673a19e58f0bb990455313e4ea4c377ebdd79e",
            },
            {
                "id": "harbor_m3",
                "repo": "nancun1145/starfire",
                "commit": "55e01c79e48a570c1396add3c42a07bddcfd76d3",
                "path": "exp_harbor_m3/",
                "role": "Dual-camera E0/M1 dynamic runtime layers & Linear Rec.709 compositor for 3-camera same-moment verification",
                "recovery_cmd": "git worktree add --detach ../starfire_ro_m3 55e01c79e48a570c1396add3c42a07bddcfd76d3",
            },
            {
                "id": "lookback_m1",
                "repo": "nancun1145/starfire",
                "commit": "c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431",
                "path": "exp_harbor_m1/",
                "role": "Cam_M1_Lookback EXR depth, static plate & shared 3D proxy world reference",
                "recovery_cmd": "git worktree add --detach ../starfire_ro_m1 c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431",
            },
            {
                "id": "work_bridge_m1b",
                "repo": "nancun1145/starfire",
                "commit": "58be51168c2d30f4ef295117f5536641922d4895",
                "path": "exp_harbor_m1b/exchange/work_bridge_m1b_v1/",
                "role": "Cam_E0_Work & Cam_M1_Lookback pinhole projection matrices",
                "recovery_cmd": "git worktree add --detach ../starfire_ro_m1b 58be51168c2d30f4ef295117f5536641922d4895",
            },
        ],
        "frame_coordinate_and_color_conventions": {
            "resolution_and_fps": "1344x756 (16:9), 24 fps, verified keyframes f111/f136/f145/f161; weather clock dry_time_min [0..90] decoupled from action frame f",
            "world_coordinates": "Blender Z-up right-handed meters (stone_quay Z=1.465m, wood_jetty Z=1.500m, M4_Shelter_Roof_Timber 3.12m x 2.30m sloped Z=3.525..3.845m)",
            "sun_and_rain_vectors": "Gravity rain = (0, 0, -1); Blender Cycles SUN_DIR = (+0.55127, -0.52120, +0.65150) at 40.65 deg elevation",
            "image_coordinates": "Top-left origin (0,0), OpenCV pinhole P=K[R|t]",
            "plates_and_output_color": "sRGB 8-bit",
            "wetness_masks_color": "Linear Non-sRGB (RGBA8 / L8, 8px zero-alpha RGB dilation)",
            "compositing_working_space": "Linear Rec.709 (static surface wetness BEFORE water_b, deck_shadow_c and depth-sorted crate/worker/ship)",
        },
        "clean_directory_read_boundaries": {
            "standalone_review_entry": "exp_weathering_w3b/index.html (100% self-contained inside exp_weathering_w3b/; verified in isolated /tmp clean directory with zero parent/upstream reads)",
            "downstream_compositor_handoff": "exp_weathering_w3b/exchange/weathering_w3b_v1/ (minimal parameters, masks & specs; cannot standalone-play full M3/M4b sequences without upstream layers)",
            "offline_regeneration_scripts": "tools/step1..3 require read-only worktrees of fixed_upstream_inputs above",
        },
        "recommended_runtime_config": {
            "Cam_E0_Work": {"tier": "W2b D+D (fixed reference)", "runtime_mask_bytes": 145145, "w3b_delta_bytes": 0},
            "Cam_M1_Lookback": {"tier": "W3 Stone C_noG + Wood B (optional W3b synced RGBA folds 3D shelter+shadow with 0 new channels, -1,163 B)", "runtime_mask_bytes": 53943, "w3b_delta_bytes": 0},
            "Cam_M4_Shelter": {
                "tier": "W3b B (reuse W3 shared field + exact 3D roof sun shadow; REJECT rain-shelter channel C since 3D vertical roof dry zone is 0 px in-frame -> C==B to 0 LSB)",
                "stone_quay": "m4_stone_quay_B_mask_rgba.png (42,112 B)",
                "wood_jetty": "m4_wood_jetty_B_noG_mask_rgba.png (39,580 B; G omitted saving 10,057 B at S3 mean diff 0.0515/255, p95=0.0)",
                "w3b_incremental_mask_bytes": 81692,
                "rain_shelter_channel_bytes": 0,
            },
        },
        "files_count": len(entries),
        "total_bytes_excluding_freeze_json": sum(e["bytes"] for e in entries),
        "files": entries,
    }
    freeze_p = ex_dir / "freeze.json"
    freeze_p.write_text(json.dumps(freeze, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(freeze_p)

    # 3. Clean any stray __pycache__ / *.pyc and build exp_weathering_w3b/SHA256SUMS (excluding self!)
    for pc in w3b_dir.rglob("__pycache__"):
        shutil.rmtree(pc, ignore_errors=True)
    for pyc in w3b_dir.rglob("*.pyc"):
        pyc.unlink(missing_ok=True)

    sum_lines = []
    all_files = sorted(p for p in w3b_dir.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    for p in all_files:
        rel = p.relative_to(w3b_dir).as_posix()
        sum_lines.append(f"{sha256_file(p)}  {rel}")
    sums_p = w3b_dir / "SHA256SUMS"
    sums_p.write_text("\n".join(sum_lines) + "\n", encoding="utf-8")

    # 4. Build clean ZIP archive at /home/antigravity/exp_weathering_w3b_v1.zip
    zip_out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(w3b_dir.rglob("*")):
            if p.is_file():
                zf.write(p, arcname=f"exp_weathering_w3b/{p.relative_to(w3b_dir).as_posix()}")

    return {
        "freeze_json_path": str(freeze_p),
        "freeze_json_bytes": freeze_p.stat().st_size,
        "freeze_json_sha256": freeze_sha,
        "handoff_files_count": len(entries),
        "total_w3b_files_hashed": len(all_files),
        "sha256sums_bytes": sums_p.stat().st_size,
        "zip_path": str(zip_out),
        "zip_bytes": zip_out.stat().st_size,
        "zip_sha256": sha256_file(zip_out),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--w3b-repo", type=Path, default=Path("/home/antigravity/starfire_w3b"))
    ap.add_argument("--zip-out", type=Path, default=Path("/home/antigravity/exp_weathering_w3b_v1.zip"))
    args = ap.parse_args()
    print(json.dumps(package_all(args.w3b_repo, args.zip_out), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
