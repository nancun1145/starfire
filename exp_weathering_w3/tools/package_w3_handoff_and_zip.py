#!/usr/bin/env python3
"""
W3 Step 5: Populate exchange/weathering_w3_v1/, write freeze.json (excluding self),
write exp_weathering_w3/SHA256SUMS (excluding self), and build /home/antigravity/exp_weathering_w3_v1.zip.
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
    # (source_rel_under_w3, dest_name_under_exchange, purpose_zh)
    ("data/presets_w3.json", "presets_w3.json", "共用参数：双机位统一天气时钟 5 态与干燥快进时间轴（独立于 M3 动作帧 f）"),
    ("data/w3_shared_world_state.json", "w3_shared_world_state.json", "共用参数：Blender Z-up 米制世界空间低洼/主缝/排水/日照斜影与石木材料参数"),
    ("data/w3_registration_audit.json", "w3_registration_audit.json", "实测审计：14 点 3D 投影残差（8 参考 0.83px / 6 留出未拟合 1.44px）与可见性分类"),
    ("data/w3_s3_eval_metrics.json", "w3_s3_eval_metrics.json", "实测审计：回望 S3 (28 min) A/B/C 等均值指标、通道省略账单与跨镜重合相关性"),
    ("data/w3_m3_integration_audit.json", "w3_m3_integration_audit.json", "实测审计：M3 0 LSB 干画对位、S0/S1/S4 复原、6 桶保护与双可检出反例门禁"),
    ("data/blind_m1_answer_key.json", "blind_m1_answer_key.json", "回望远景 S3 无标签盲切包（blind_m1_S3_01..03.png）答案键"),
    ("layers/m1_stone_quay_C_noG_mask_rgba.png", "m1_stone_quay_C_noG_mask_rgba.png", "回望石岸推荐运行图（C_noG，Linear RGBA8，省略 G 通道，8px 外扩）"),
    ("layers/m1_stone_quay_C_mask_rgba.png", "m1_stone_quay_C_mask_rgba.png", "回望石岸全 4 通道参考图（C 完整 RGBA8，用于 G 通道省略消融对照）"),
    ("layers/m1_stone_quay_B_writable_l8.png", "m1_stone_quay_B_writable_l8.png", "回望石岸 B 档单通道 L8 可写掩码（降级参考）"),
    ("layers/m1_stone_quay_protected_roi.png", "m1_stone_quay_protected_roi.png", "回望石岸保护区 ROI 回归真值（岩块/橄榄树/挂牌/道具/水/桥石）"),
    ("layers/m1_wood_jetty_B_writable_l8.png", "m1_wood_jetty_B_writable_l8.png", "回望木板推荐运行图（B 均匀单通道 L8 可写掩码，省略全部 R/G/B 通道）"),
    ("layers/m1_wood_jetty_C_mask_rgba.png", "m1_wood_jetty_C_mask_rgba.png", "回望木板 C 档全 4 通道参考图（用于证明 720p 无收益并降级为 B）"),
    ("layers/m1_wood_jetty_protected_roi.png", "m1_wood_jetty_protected_roi.png", "回望木板保护区 ROI 回归真值（1px 桩/水缘保护）"),
    ("shots/board0_w3_cross_camera_registration.png", "board0_w3_cross_camera_registration.png", "展板 0：双机位 3D 重合定位图、可见性分类与 6 留出未拟合点残差"),
    ("shots/board1_w3_m1_s3_ABC_fullframe_and_crops.png", "board1_w3_m1_s3_ABC_fullframe_and_crops.png", "展板 1：回望 S3 (28 min) A/B/C 720p 全幅与 1:1 石岸/木板局部对照"),
    ("shots/board2_w3_dual_camera_s3_continuity.png", "board2_w3_dual_camera_s3_continuity.png", "展板 2：S3 双机位跨镜湿润连续性与世界空间热力场 W(X,Y)"),
    ("shots/board3_w3_roundtrip_cuts_and_4frames.png", "board3_w3_roundtrip_cuts_and_4frames.png", "展板 3：M3 S3 往返切镜（f115→f116, f137→f138）与四关键帧双镜核查"),
    ("shots/board4_w3_catchable_faults.png", "board4_w3_catchable_faults.png", "展板 4：可检出反例验证（时钟错步 + 世界石缝错位投影）"),
    ("tools/step1_audit_registration.py", "step1_audit_registration.py", "可复现脚本：步骤 1 纯 3D 投影对位与可见性分类"),
    ("tools/step2_build_w3_world_and_eval_s3.py", "step2_build_w3_world_and_eval_s3.py", "可复现脚本：步骤 2 3D 世界场构建、M1 掩码生成与 S3 A/B/C 评测"),
    ("tools/step3_composite_m3_and_verify.py", "step3_composite_m3_and_verify.py", "可复现脚本：步骤 3 M3 双机位合成、6 桶保护、双视频编码与反例门禁"),
    ("tools/run_w3_browser_qa.py", "run_w3_browser_qa.py", "可复现脚本：步骤 4 干净目录 Headless Chromium 720p/1080p QA"),
]

STATIC_DOC_PURPOSES = {
    "CHANNEL_SPEC.md": "通道定义、Blender Z-up 坐标/Linear Rec.709 色彩约定与 M3 双镜合成顺序",
    "REUSE_AND_OMIT_GUIDE.md": "分表面推荐档位、共用/专属/省通道字节账单与 01 团队直读清单",
}


def package_all(w3_repo: Path, zip_out: Path) -> dict:
    w3_dir = w3_repo / "exp_weathering_w3"
    ex_dir = w3_dir / "exchange/weathering_w3_v1"
    ex_dir.mkdir(parents=True, exist_ok=True)

    # 1. Copy handoff files into exchange/weathering_w3_v1/
    purposes = dict(STATIC_DOC_PURPOSES)
    for src_rel, dst_name, purpose in HANDOFF_COPY_MAP:
        src_p = w3_dir / src_rel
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
            "purpose": purposes.get(p.name, "W3 handoff artifact"),
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
        })

    freeze = {
        "schema_version": "starfire_w3_freeze_v1",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "experiment_dir": "exp_weathering_w3",
        "handoff_dir": "exp_weathering_w3/exchange/weathering_w3_v1",
        "target_branch": "exp/weathering-w3",
        "parent_commit": "e01107a2e837e45ab7fda5f01d2112c04e83ba93",
        "manifest_self_excluded": True,
        "fixed_upstream_inputs": [
            {
                "id": "w2b_wetness",
                "repo": "nancun1145/starfire",
                "commit": "e01107a2e837e45ab7fda5f01d2112c04e83ba93",
                "path": "exp_weathering_w2b/",
                "role": "Parent commit; Cam_E0_Work D masks, shared material_params_D, presets & Linear Rec.709 formula",
                "recovery_cmd": "git worktree add ../starfire_w3 exp/weathering-w3",
            },
            {
                "id": "harbor_m3",
                "repo": "nancun1145/starfire",
                "commit": "55e01c79e48a570c1396add3c42a07bddcfd76d3",
                "path": "exp_harbor_m3/",
                "role": "Sunny dual-camera runtime layers (109 frames), m3_replay_bundle.js, Linear Rec.709 compositor & qa_parity_refs",
                "recovery_cmd": "git worktree add --detach ../starfire_ro_m3 55e01c79e48a570c1396add3c42a07bddcfd76d3",
            },
            {
                "id": "lookback_m1",
                "repo": "nancun1145/starfire",
                "commit": "c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431",
                "path": "exp_harbor_m1/",
                "role": "Lookback static plate, EXR depth, semantic ID, water/fg/deck/shadow masks & shared 3D proxy blend",
                "recovery_cmd": "git worktree add --detach ../starfire_ro_m1 c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431",
            },
            {
                "id": "work_bridge_m1b",
                "repo": "nancun1145/starfire",
                "commit": "58be51168c2d30f4ef295117f5536641922d4895",
                "path": "exp_harbor_m1b/exchange/work_bridge_m1b_v1/",
                "role": "Cam_E0_Work & Cam_M1_Lookback camera matrices, bridge-repaired Work plate & bridge stone protection mask",
                "recovery_cmd": "git worktree add --detach ../starfire_ro_m1b 58be51168c2d30f4ef295117f5536641922d4895",
            },
            {
                "id": "plate_v1_depth",
                "repo": "nancun1145/starfire",
                "commit": "a042c28a0f746ebb1b6ecced053f133c31269795",
                "path": "exp_harbor_work_art/exchange/plate_v1/depth_m.exr",
                "role": "Work camera EXR depth map (already present in parent commit tree)",
                "recovery_cmd": "Included in parent commit e01107a2e837e45ab7fda5f01d2112c04e83ba93",
            },
        ],
        "coordinate_and_color_conventions": {
            "world_coordinates": "Blender Z-up right-handed meters (stone_quay Z=1.465m, wood_jetty Z=1.500m)",
            "image_coordinates": "Top-left origin (0,0), 1344x756, OpenCV pinhole P=K[R|t]",
            "plates_and_output_color": "sRGB 8-bit",
            "wetness_masks_color": "Linear Non-sRGB (RGBA8 / L8, 8px zero-alpha RGB dilation)",
            "compositing_working_space": "Linear Rec.709 (wetness applied to static surface BEFORE M3 Layer 1 deck shadow, Layer 2 water V2, Layer 3 depth-sorted actors)",
        },
        "clean_directory_read_boundaries": {
            "standalone_review_root": "exp_weathering_w3/ (100% self-contained for browser review & clean-dir HTTP open; zero parent repo reads)",
            "m3_runtime_integration_inputs": "exchange/weathering_w3_v1/ (minimal handoff bundle) + W2b Cam_E0_Work D masks",
            "offline_regeneration_only": "Requires read-only worktrees of fixed_upstream_inputs above",
        },
        "recommended_runtime_config": {
            "Cam_E0_Work": {"stone_quay": "W2b D (103,849 B reused)", "wood_jetty": "W2b D (41,296 B reused)", "w3_added_bytes": 0},
            "Cam_M1_Lookback": {
                "stone_quay": "C_noG (m1_stone_quay_C_noG_mask_rgba.png, 53,409 B; G channel omitted)",
                "wood_jetty": "B uniform scalar (m1_wood_jetty_B_writable_l8.png, 534 B or 0 B reusing receiver_deck.png; R/G/B omitted; A off also allowed)",
                "w3_added_mask_bytes": 53943,
            },
        },
        "files_count": len(entries),
        "total_bytes_excluding_freeze_json": sum(e["bytes"] for e in entries),
        "files": entries,
    }
    freeze_p = ex_dir / "freeze.json"
    freeze_p.write_text(json.dumps(freeze, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(freeze_p)

    # 3. Clean any stray __pycache__ and build exp_weathering_w3/SHA256SUMS (excluding SHA256SUMS itself!)
    for pc in w3_dir.rglob("__pycache__"):
        shutil.rmtree(pc, ignore_errors=True)
    for pyc in w3_dir.rglob("*.pyc"):
        pyc.unlink(missing_ok=True)

    sum_lines = []
    all_files = sorted(p for p in w3_dir.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    for p in all_files:
        rel = p.relative_to(w3_dir).as_posix()
        sum_lines.append(f"{sha256_file(p)}  {rel}")
    sums_p = w3_dir / "SHA256SUMS"
    sums_p.write_text("\n".join(sum_lines) + "\n", encoding="utf-8")

    # 4. Build clean ZIP archive at /home/antigravity/exp_weathering_w3_v1.zip
    zip_out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(w3_dir.rglob("*")):
            if p.is_file():
                zf.write(p, arcname=f"exp_weathering_w3/{p.relative_to(w3_dir).as_posix()}")

    return {
        "freeze_json_path": str(freeze_p),
        "freeze_json_bytes": freeze_p.stat().st_size,
        "freeze_json_sha256": freeze_sha,
        "handoff_files_count": len(entries),
        "total_w3_files_hashed": len(all_files),
        "sha256sums_bytes": sums_p.stat().st_size,
        "zip_path": str(zip_out),
        "zip_bytes": zip_out.stat().st_size,
        "zip_sha256": sha256_file(zip_out),
        "presets_w3_bytes": (w3_dir / "data/presets_w3.json").stat().st_size,
        "shared_world_state_bytes": (w3_dir / "data/w3_shared_world_state.json").stat().st_size,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--w3-repo", type=Path, default=Path("/home/antigravity/starfire_w3"))
    ap.add_argument("--zip-out", type=Path, default=Path("/home/antigravity/exp_weathering_w3_v1.zip"))
    args = ap.parse_args()
    print(json.dumps(package_all(args.w3_repo, args.zip_out), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
