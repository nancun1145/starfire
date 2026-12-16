#!/usr/bin/env python3
"""
W5 Step 5: Populate exchange/weathering_w5_v1/, write freeze.json (STRICTLY excluding self),
write exp_weathering_w5/SHA256SUMS (STRICTLY excluding self), clean any __pycache__,
and build /home/antigravity/exp_weathering_w5_v1.zip.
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
    ("data/presets_w5.json", "presets_w5.json", "共用参数：S0 未建成门禁与 F0–F4/F2b 五态预设及等均值 B 乘子"),
    ("data/w5_shared_foundry_state.json", "w5_shared_foundry_state.json", "共用参数：底图版本、ROI、风向、线性材质着色参数与 L3/近景双档配置"),
    ("data/w5_foundry_zone_audit.json", "w5_foundry_zone_audit.json", "实测审计：步骤 1 铸坊分区、炉火芯保护与可核实金属占屏 (0.118%)"),
    ("data/w5_eval_metrics.json", "w5_eval_metrics.json", "实测审计：步骤 2 五态解耦、热源速干、等均值 A/B/C 与 B 通道 ON/OFF 消融"),
    ("data/w5_gates_and_faults_audit.json", "w5_gates_and_faults_audit.json", "实测审计：步骤 3 全保护区零越界、三通道正交矩阵与双可机检故障门禁"),
    ("data/w5_browser_qa_report.json", "w5_browser_qa_report.json", "实测审计：干净目录离线 Headless Chromium 720p/1080p 零报错 QA 报告"),
    ("data/blind_w5_answer_key.json", "blind_w5_answer_key.json", "720p 无字盲切 12 样本（L3 全幅 + 1:1 焦距 × F1/F3）答案键"),
    ("layers/w5_foundry_leftbank_B0_rgba.png", "w5_foundry_leftbank_B0_rgba.png", "L3 常规远距推荐运行图（ROI [0,280,408,170]，RG+A，B 严格恒 0，比完整 RGB 省 16.35%）"),
    ("layers/w5_foundry_leftbank_thermal_l8.png", "w5_foundry_leftbank_thermal_l8.png", "L3 常规远距热源速干与 F4 炉口留痕辅助图（L8）"),
    ("layers/w5_foundry_RGB_mask_rgba.png", "w5_foundry_RGB_mask_rgba.png", "近景/L4 完整三通道运行图（ROI [0,280,720,170]，B>0 仅限 1,195 px 真金属，非金属 B=0）"),
    ("layers/w5_foundry_thermal_persist_l8.png", "w5_foundry_thermal_persist_l8.png", "完整 ROI 热源持久化辅助图（L8）"),
    ("layers/w5_foundry_protected_roi.png", "w5_foundry_protected_roi.png", "不可写保护区 ROI 回归真值（严保炉火/焰芯 2,401 px 与全非可写区）"),
    ("shots/board0_w5_foundry_zones_and_metal_audit.png", "board0_w5_foundry_zones_and_metal_audit.png", "图板 0：铸坊分区、火芯保护与 4× 真金属占屏核查"),
    ("shots/board1_w5_5states_and_thermal_dry.png", "board1_w5_5states_and_thermal_dry.png", "图板 1：S0/F0–F4 五态对照、三通道可视化与 F2b 炉旁热源速干"),
    ("shots/board2_w5_ABC_and_B_channel_roi.png", "board2_w5_ABC_and_B_channel_roi.png", "图板 2：等均值 A/B/C 公平对照与 B 通道 ON vs OFF 收益/字节实证"),
    ("shots/board3_w5_gates_and_catchable_faults.png", "board3_w5_gates_and_catchable_faults.png", "图板 3：生产状态门禁、双可机检故障反例与全保护区零越界"),
    ("tools/step1_audit_foundry_zones.py", "step1_audit_foundry_zones.py", "复现脚本：步骤 1 铸坊分区、火芯与真金属登记"),
    ("tools/step2_build_w5_3ch_and_eval.py", "step2_build_w5_3ch_and_eval.py", "复现脚本：步骤 2 三通道正交掩码、五态、等均值 A/B/C 与 B 消融"),
    ("tools/step3_verify_w5_gates_and_faults.py", "step3_verify_w5_gates_and_faults.py", "复现脚本：步骤 3 保护区零越界、正交矩阵与双故障门禁"),
    ("tools/run_w5_browser_qa.py", "run_w5_browser_qa.py", "复现脚本：干净目录离线 Headless Chromium 720p/1080p QA"),
]

STATIC_DOC_PURPOSES = {
    "CHANNEL_SPEC.md": "v4 第三章青铜铸坊三通道正交规范、S0 未建成门禁与色彩约定",
    "BRONZE_B_CHANNEL_THRESHOLD_GUIDE.md": "B 通道收益诚实裁决与 W1→W4→W5 二维启用阈值指南",
}


def package_all(w5_repo: Path, zip_out: Path) -> dict:
    w5_dir = w5_repo / "exp_weathering_w5"
    ex_dir = w5_dir / "exchange/weathering_w5_v1"
    ex_dir.mkdir(parents=True, exist_ok=True)

    purposes = dict(STATIC_DOC_PURPOSES)
    for src_rel, dst_name, purpose in HANDOFF_COPY_MAP:
        src_p = w5_dir / src_rel
        assert src_p.exists(), f"Missing handoff source: {src_p}"
        shutil.copy2(src_p, ex_dir / dst_name)
        purposes[dst_name] = purpose

    entries = []
    for p in sorted(ex_dir.iterdir()):
        if not p.is_file() or p.name == "freeze.json":
            continue
        entries.append({
            "relative_path": p.name,
            "purpose": purposes.get(p.name, "W5 handoff artifact"),
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
        })

    freeze = {
        "schema_version": "starfire_w5_freeze_v1",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "experiment_dir": "exp_weathering_w5",
        "handoff_dir": "exp_weathering_w5/exchange/weathering_w5_v1",
        "target_branch": "exp/weathering-w5",
        "parent_commit": "706a028b41ff6991d1166d82213c5515560467dc",
        "manifest_self_excluded": True,
        "fixed_upstream_inputs": [
            {
                "id": "w4_facade_weathering",
                "repo": "nancun1145/starfire",
                "commit": "706a028b41ff6991d1166d82213c5515560467dc",
                "path": "exp_weathering_w4/exchange/weathering_w4_v1/",
                "role": "Parent commit; Linear Rec.709 math, <=0.02/255 equal-mean protocol, SUN_DIR, dry_time_min [0..90] & facade screen-share tiers",
                "recovery_cmd": "git worktree add ../starfire_w5 exp/weathering-w5",
            },
            {
                "id": "d_35mm_foundry",
                "repo": "nancun1145/starfire",
                "commit": "0c307a743ea1f672ce8543a44f3c9740e5f10c5a",
                "path": "exp_d_35mm_foundry/",
                "role": "Selected L3 bronze foundry plate (l3_coherent_nb3.png), bare slope S0 plate (native_1344x756_bare.png), unlit plate, object ID, depth, water mask, foundry union/fg masks & emissive map",
                "recovery_cmd": "git worktree add --detach ../starfire_ro_foundry 0c307a743ea1f672ce8543a44f3c9740e5f10c5a",
            },
        ],
        "frame_coordinate_and_color_conventions": {
            "resolution_and_crop": "1344x756 (16:9), top-left origin (0,0); 1:1 focal crop [0,218,480,488] (480x270, zero AI repainting)",
            "timelines_and_gates": "dry_time_min [0..90] (W3b/W4 synced); smelt_load, metal_age, maintenance [0..1] orthogonal; S0_Unbuilt (is_built=false) strictly 0 LSB",
            "wind_and_sun": "Prevailing wind WIND_DIR_2D=(+0.78,-0.62) from painted plumes; SUN_DIR=(+0.55127,-0.52120,+0.65150)",
            "plates_and_output_color": "sRGB 8-bit",
            "masks_color": "Linear Non-sRGB (RGBA8 with 8px R/G dilation, STRICT B==0 on all 19,581 non-metal px + L8 thermal_persist)",
            "compositing_working_space": "Linear Rec.709 (R soot -> B verifiable metal -> G rain/heat-dry; 2,401 px fire cores & flames strictly 0 px)",
        },
        "clean_directory_read_boundaries": {
            "standalone_review_entry": "exp_weathering_w5/index.html (100% self-contained inside exp_weathering_w5/; verified in isolated /tmp clean directory with zero parent/upstream reads)",
            "downstream_compositor_handoff": "exp_weathering_w5/exchange/weathering_w5_v1/ (minimal parameters, masks & specs; pairs with upstream foundry plates)",
            "offline_regeneration_scripts": "tools/step1..3 require read-only worktree of exp_d_35mm_foundry @ 0c307a743ea1f672ce8543a44f3c9740e5f10c5a",
        },
        "recommended_runtime_config": {
            "L3_wide_distance_foundry_B0": {
                "tier": "RG+A (B=0) + thermal L8 on tight left-bank ROI [0,280,408,170] (saves 16.35% vs 3-ch RGB; full-frame 720p B diff only 0.0132/255)",
                "files": ["w5_foundry_leftbank_B0_rgba.png", "w5_foundry_leftbank_thermal_l8.png"],
                "runtime_bytes": 26621,
                "channel_B": 0,
            },
            "closeup_hero_or_L4_metal_foundry_RGB": {
                "tier": "Full 3-channel RGB+A + thermal L8 on ROI [0,280,720,170] (enable when verifiable metal >= 1.5%-2.0% of viewport)",
                "files": ["w5_foundry_RGB_mask_rgba.png", "w5_foundry_thermal_persist_l8.png"],
                "runtime_bytes": 31823,
                "channel_B_non_metal": 0,
            },
        },
        "files_count": len(entries),
        "total_bytes_excluding_freeze_json": sum(e["bytes"] for e in entries),
        "files": entries,
    }
    freeze_p = ex_dir / "freeze.json"
    freeze_p.write_text(json.dumps(freeze, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(freeze_p)

    for pc in w5_dir.rglob("__pycache__"):
        shutil.rmtree(pc, ignore_errors=True)
    for pyc in w5_dir.rglob("*.pyc"):
        pyc.unlink(missing_ok=True)

    sum_lines = []
    all_files = sorted(p for p in w5_dir.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    for p in all_files:
        rel = p.relative_to(w5_dir).as_posix()
        sum_lines.append(f"{sha256_file(p)}  {rel}")
    sums_p = w5_dir / "SHA256SUMS"
    sums_p.write_text("\n".join(sum_lines) + "\n", encoding="utf-8")

    zip_out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(w5_dir.rglob("*")):
            if p.is_file():
                zf.write(p, arcname=f"exp_weathering_w5/{p.relative_to(w5_dir).as_posix()}")

    return {
        "freeze_json_path": str(freeze_p),
        "freeze_json_bytes": freeze_p.stat().st_size,
        "freeze_json_sha256": freeze_sha,
        "handoff_files_count": len(entries),
        "total_w5_files_hashed": len(all_files),
        "sha256sums_bytes": sums_p.stat().st_size,
        "zip_path": str(zip_out),
        "zip_bytes": zip_out.stat().st_size,
        "zip_sha256": sha256_file(zip_out),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--w5-repo", type=Path, default=Path("/home/antigravity/starfire_w5"))
    ap.add_argument("--zip-out", type=Path, default=Path("/home/antigravity/exp_weathering_w5_v1.zip"))
    args = ap.parse_args()
    print(json.dumps(package_all(args.w5_repo, args.zip_out), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
