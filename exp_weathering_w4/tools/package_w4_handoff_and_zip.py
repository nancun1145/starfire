#!/usr/bin/env python3
"""
W4 Step 5: Populate exchange/weathering_w4_v1/, write freeze.json (STRICTLY excluding self),
write exp_weathering_w4/SHA256SUMS (STRICTLY excluding self), remove any __pycache__,
and build /home/antigravity/exp_weathering_w4_v1.zip.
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
    ("data/presets_w4.json", "presets_w4.json", "共用参数：W4 四阶段独立时间态预设（T0/T1/T2/T3 + 联调 S3），短/长期与维护正交解耦"),
    ("data/w4_shared_facade_state.json", "w4_shared_facade_state.json", "共用参数：桥身共享 3D 局部坐标系、分水尖挑檐浮雕、材料着色参数与双镜推荐运行配置"),
    ("data/w4_facade_3d_audit.json", "w4_facade_3d_audit.json", "实测审计：步骤 1 高占屏立面三层分区（16.50% vs W1 2.24%）、原画登记、B=0 核查与跨镜共视"),
    ("data/w4_eval_metrics.json", "w4_eval_metrics.json", "实测审计：步骤 2 等均值 A/B/C 公平对照（误差≤0.003/255）、四态解耦、跨镜相关性与 M1 降级账单"),
    ("data/w4_m3_joint_verify_audit.json", "w4_m3_joint_verify_audit.json", "实测审计：步骤 3 M3 f111/136/161 联用 0-LSB 对位/回零/零越界、船桅压力测试与双故障门禁"),
    ("data/w4_browser_qa_report.json", "w4_browser_qa_report.json", "实测审计：干净目录离线 Headless Chromium 720p/1080p 零报错 QA 报告"),
    ("data/blind_w4_answer_key.json", "blind_w4_answer_key.json", "Cam_E0_Work f136 720p 无字盲切样本答案键（T2 与 T1）"),
    ("layers/e0_bridge_C_mask_rgba.png", "e0_bridge_C_mask_rgba.png", "E0 主桥立面全分辨率运行图（C_full，Linear RGBA8，B 严格恒 0，8px 外扩）"),
    ("layers/e0_bridge_waterline_persist_l8.png", "e0_bridge_waterline_persist_l8.png", "E0 主桥近水 Z=0→+1.2m 潮差持久化辅助图（L8，控制水线青苔色相与 T3 维护留痕）"),
    ("layers/e0_bridge_protected_roi.png", "e0_bridge_protected_roi.png", "E0 主桥立面不可写保护区 ROI 回归真值（河水/远岸码头 id=11/石岸/木栈桥/2px 保护边）"),
    ("layers/m1_bridge_C_halfres_rgba.png", "m1_bridge_C_halfres_rgba.png", "M1 远距桥身推荐降级运行图（0.5× 半分辨率 RG，B=0，比全清省 64.2% 字节）"),
    ("layers/m1_bridge_waterline_halfres_l8.png", "m1_bridge_waterline_halfres_l8.png", "M1 远距桥身半分辨率水线持久化辅助图（L8）"),
    ("layers/m1_bridge_B_writable_l8.png", "m1_bridge_B_writable_l8.png", "M1 远距桥身原生分辨率可写边界掩码（L8，配 C_halfres 保持锐利边缘并隔离 id=9 火盆）"),
    ("layers/m1_bridge_protected_roi.png", "m1_bridge_protected_roi.png", "M1 远距桥身不可写保护区 ROI 回归真值"),
    ("shots/board0_w4_facade_zones_and_tricam.png", "board0_w4_facade_zones_and_tricam.png", "图板 0：高占屏石桥三层立面分区覆盖图与原画砖缝登记"),
    ("shots/board1_w4_e0_ABC_and_4states.png", "board1_w4_e0_ABC_and_4states.png", "图板 1：Cam_E0_Work f136 A/B/C 公平对照与 T0–T3 四态解耦（720p + 1:1）"),
    ("shots/board2_w4_cross_cam_and_m1_tiers.png", "board2_w4_cross_cam_and_m1_tiers.png", "图板 2：E0 ↔ M1 跨机位 3D 一致性与 M1 远距降级对照"),
    ("shots/board3_w4_m3_joint_3frames_and_mast_guard.png", "board3_w4_m3_joint_3frames_and_mast_guard.png", "图板 3：W4 立面 + W3b 地表三帧联用核查与船桅跨桥墩压力保护"),
    ("shots/board4_w4_catchable_faults.png", "board4_w4_catchable_faults.png", "图板 4：双可机检拦截故障例（整桥均匀盖黑 + 老垢误绑短期雨钟）"),
    ("tools/step1_audit_bridge_facade_3d.py", "step1_audit_bridge_facade_3d.py", "复现脚本：步骤 1 3D 桥面分区、原画登记、B=0 核查与跨镜共视"),
    ("tools/step2_build_w4_facade_and_eval.py", "step2_build_w4_facade_and_eval.py", "复现脚本：步骤 2 共享多时间尺度掩码、等均值 A/B/C 与 M1 降级消融"),
    ("tools/step3_composite_m3_w4_and_verify.py", "step3_composite_m3_w4_and_verify.py", "复现脚本：步骤 3 M3 联调、零越界/船桅压力测试与双故障门禁"),
    ("tools/run_w4_browser_qa.py", "run_w4_browser_qa.py", "复现脚本：干净目录离线 Headless Chromium 720p/1080p QA"),
]

STATIC_DOC_PURPOSES = {
    "CHANNEL_SPEC.md": "v4 第三章立面多通道规范、B=0 诚实核查、坐标/色彩约定与 M3 联用合成顺序",
    "FACADE_REUSE_AND_THRESHOLD_GUIDE.md": "高占屏立面结构遮罩投入价值、W1→W4 占屏/视距分级阈值与省通道护栏",
}


def package_all(w4_repo: Path, zip_out: Path) -> dict:
    w4_dir = w4_repo / "exp_weathering_w4"
    ex_dir = w4_dir / "exchange/weathering_w4_v1"
    ex_dir.mkdir(parents=True, exist_ok=True)

    purposes = dict(STATIC_DOC_PURPOSES)
    for src_rel, dst_name, purpose in HANDOFF_COPY_MAP:
        src_p = w4_dir / src_rel
        assert src_p.exists(), f"Missing handoff source: {src_p}"
        shutil.copy2(src_p, ex_dir / dst_name)
        purposes[dst_name] = purpose

    # Build freeze.json STRICTLY excluding freeze.json itself
    entries = []
    for p in sorted(ex_dir.iterdir()):
        if not p.is_file() or p.name == "freeze.json":
            continue
        entries.append({
            "relative_path": p.name,
            "purpose": purposes.get(p.name, "W4 handoff artifact"),
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
        })

    freeze = {
        "schema_version": "starfire_w4_freeze_v1",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "experiment_dir": "exp_weathering_w4",
        "handoff_dir": "exp_weathering_w4/exchange/weathering_w4_v1",
        "target_branch": "exp/weathering-w4",
        "parent_commit": "48b0f931953168ef03fc63da9ef0de5f9c8429be",
        "manifest_self_excluded": True,
        "fixed_upstream_inputs": [
            {
                "id": "w3b_shelter_rain",
                "repo": "nancun1145/starfire",
                "commit": "48b0f931953168ef03fc63da9ef0de5f9c8429be",
                "path": "exp_weathering_w3b/",
                "role": "Parent commit; shared SUN_DIR, Blender Z-up meters, dry_time_min [0..90] rain timeline & ground wetness masks",
                "recovery_cmd": "git worktree add ../starfire_w4 exp/weathering-w4",
            },
            {
                "id": "w1_distant_pier_ref",
                "repo": "nancun1145/starfire",
                "commit": "9ec050f551b360ee30b1efaf32c5ddd48cbb5925",
                "path": "exp_weathering_w1/",
                "role": "Historical reference only (distant 2.24% bridge pier deferred at 720p; B=0 policy baseline)",
                "recovery_cmd": "git worktree add --detach ../starfire_ro_w1 9ec050f551b360ee30b1efaf32c5ddd48cbb5925",
            },
            {
                "id": "work_bridge_m1b",
                "repo": "nancun1145/starfire",
                "commit": "58be51168c2d30f4ef295117f5536641922d4895",
                "path": "exp_harbor_m1b/exchange/work_bridge_m1b_v1/",
                "role": "Cam_E0_Work repaired bridge plate, e0_bridge_painted_stone_mask, bridge_visible_mask, depth_m.exr, id.png, water.png & pinhole camera matrices",
                "recovery_cmd": "git worktree add --detach ../starfire_ro_m1b 58be51168c2d30f4ef295117f5536641922d4895",
            },
            {
                "id": "lookback_m1",
                "repo": "nancun1145/starfire",
                "commit": "c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431",
                "path": "exp_harbor_m1/",
                "role": "Shared 3D proxy geometry (M1_Bridge_Body_Arches id=7, braziers id=9), Cam_M1_Lookback static plate, EXR depth & masks",
                "recovery_cmd": "git worktree add --detach ../starfire_ro_m1 c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431",
            },
            {
                "id": "harbor_m3",
                "repo": "nancun1145/starfire",
                "commit": "55e01c79e48a570c1396add3c42a07bddcfd76d3",
                "path": "exp_harbor_m3/",
                "role": "Dual-camera M3 dynamic layers (f111/f136/f161 ship, worker, crate, water, deck shadow) & Linear Rec.709 compositor + qa_parity_refs",
                "recovery_cmd": "git worktree add --detach ../starfire_ro_m3 55e01c79e48a570c1396add3c42a07bddcfd76d3",
            },
        ],
        "frame_coordinate_and_color_conventions": {
            "resolution_and_fps": "1344x756 (16:9), 24 fps, verified keyframes f111/f136/f161; dry_time_min [0..90], age [0..1], maintenance [0..1] orthogonal and decoupled from action frame f",
            "world_coordinates": "Blender Z-up right-handed meters (water Z=0.0m, tidal band Z=0..+1.2m, bridge span D_B=[+0.836225,-0.548387], front normal N_B=[-0.548387,-0.836225], Pier1->Pier2=21.65m)",
            "sun_vector": "Blender Cycles SUN_DIR = (+0.55127, -0.52120, +0.65150) at 40.65 deg elevation (synced with W3b)",
            "image_coordinates": "Top-left origin (0,0), OpenCV pinhole P=K[R|t]",
            "plates_and_output_color": "sRGB 8-bit",
            "facade_masks_color": "Linear Non-sRGB (RGBA8 with B strictly 0 + L8 waterline persistence, 8px zero-alpha RGB dilation)",
            "compositing_working_space": "Linear Rec.709 (W4 facade + W3b ground on Layer 0 BEFORE M3 deck shadow, water V2, and depth-sorted ship/worker/crate)",
        },
        "clean_directory_read_boundaries": {
            "standalone_review_entry": "exp_weathering_w4/index.html (100% self-contained inside exp_weathering_w4/; verified in isolated /tmp clean directory with zero parent/upstream reads)",
            "downstream_compositor_handoff": "exp_weathering_w4/exchange/weathering_w4_v1/ (minimal parameters, masks & specs; cannot standalone-play full M3 sequences without upstream layers)",
            "offline_regeneration_scripts": "tools/step1..3 require read-only worktrees of fixed_upstream_inputs above",
        },
        "recommended_runtime_config": {
            "Cam_E0_Work_facade": {
                "tier": "C_full (16.50% screen share, 7.4x W1; clear 720p advantage over equal-mean B)",
                "files": ["e0_bridge_C_mask_rgba.png", "e0_bridge_waterline_persist_l8.png"],
                "runtime_bytes": 175758,
                "channel_B": 0,
            },
            "Cam_M1_Lookback_facade": {
                "tier": "C_halfres_recommended (0.5x RG + 0.5x WL + native L8 edge; saves 64.2% vs C_full at 0.135/255 720p diff)",
                "files": ["m1_bridge_C_halfres_rgba.png", "m1_bridge_waterline_halfres_l8.png", "m1_bridge_B_writable_l8.png"],
                "runtime_bytes": 65897,
                "channel_B": 0,
            },
        },
        "files_count": len(entries),
        "total_bytes_excluding_freeze_json": sum(e["bytes"] for e in entries),
        "files": entries,
    }
    freeze_p = ex_dir / "freeze.json"
    freeze_p.write_text(json.dumps(freeze, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(freeze_p)

    # Clean __pycache__ and build exp_weathering_w4/SHA256SUMS (strictly excluding SHA256SUMS itself!)
    for pc in w4_dir.rglob("__pycache__"):
        shutil.rmtree(pc, ignore_errors=True)
    for pyc in w4_dir.rglob("*.pyc"):
        pyc.unlink(missing_ok=True)

    sum_lines = []
    all_files = sorted(p for p in w4_dir.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    for p in all_files:
        rel = p.relative_to(w4_dir).as_posix()
        sum_lines.append(f"{sha256_file(p)}  {rel}")
    sums_p = w4_dir / "SHA256SUMS"
    sums_p.write_text("\n".join(sum_lines) + "\n", encoding="utf-8")

    # Build clean ZIP archive at /home/antigravity/exp_weathering_w4_v1.zip
    zip_out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(w4_dir.rglob("*")):
            if p.is_file():
                zf.write(p, arcname=f"exp_weathering_w4/{p.relative_to(w4_dir).as_posix()}")

    return {
        "freeze_json_path": str(freeze_p),
        "freeze_json_bytes": freeze_p.stat().st_size,
        "freeze_json_sha256": freeze_sha,
        "handoff_files_count": len(entries),
        "total_w4_files_hashed": len(all_files),
        "sha256sums_bytes": sums_p.stat().st_size,
        "zip_path": str(zip_out),
        "zip_bytes": zip_out.stat().st_size,
        "zip_sha256": sha256_file(zip_out),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--w4-repo", type=Path, default=Path("/home/antigravity/starfire_w4"))
    ap.add_argument("--zip-out", type=Path, default=Path("/home/antigravity/exp_weathering_w4_v1.zip"))
    args = ap.parse_args()
    print(json.dumps(package_all(args.w4_repo, args.zip_out), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
