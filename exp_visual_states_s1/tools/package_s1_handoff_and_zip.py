#!/usr/bin/env python3
"""
S1 Step 6: Populate exp_visual_states_s1/exchange/visual_states_s1_v1/,
write freeze.json (STRICTLY excluding self), write exp_visual_states_s1/SHA256SUMS
(STRICTLY excluding self), clean any __pycache__, and build /home/antigravity/exp_visual_states_s1_v1.zip.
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
    ("REPORT.md", "REPORT.md", "S1 实验主报告（含首屏结论、实测/估算/主观/未测分栏、成本账本与复现命令）"),
    ("HANDOFF.md", "HANDOFF.md", "S1 下游交接说明与独立审片入口清单"),
    ("s1_resolver.js", "s1_resolver.js", "统一只读视觉状态裁决器 resolveVisualState(snapshot)（UMD：Node + 浏览器共用，零剧透回退 S0，simDispatchCount=0）"),
    ("data/s1_staged_build_state.json", "s1_staged_build_state.json", "S1 双区状态表：ROI 坐标、拾取像素数、W5 联动门禁、零剧透契约与成本账本"),
    ("data/s1_samples_curated.json", "s1_samples_curated.json", "离线精选快照集（10 份 d1_samples.json 关键真样 + 3 份陌生/空/未覆盖压测样本）"),
    ("data/s1_foundry_build_audit.json", "s1_foundry_build_audit.json", "实测审计：步骤 1 左岸铸坊 S1 掩码约束、零炉火、拾取像素与字节增量"),
    ("data/s1_9matrix_and_sync_audit.json", "s1_9matrix_and_sync_audit.json", "实测审计：步骤 2 3×3=9 态 0 LSB 刚性、合法拆除 S2→S1→S0 与 W5/施工尘雨/水面暖反同步"),
    ("data/s1_resolver_and_faults_audit.json", "s1_resolver_and_faults_audit.json", "实测审计：步骤 3 61 实样 + 10 陌生零剧透回归与双故障门禁拦截"),
    ("data/s1_browser_qa.json", "s1_browser_qa.json", "实测审计：隔离干净目录 Headless Chromium 720p/1080p 12/12 零报错 QA 报告"),
    ("layers/foundry_s0_bare_crop.png", "foundry_s0_bare_crop.png", "左岸铸坊 S0 空底裸坡紧裁图层（ROI [0,266,406,183]，RGBA8）"),
    ("layers/foundry_s0_picking_id.png", "foundry_s0_picking_id.png", "左岸铸坊 S0 拾取 ID 掩码（L8，ID 6 = 0 px）"),
    ("layers/foundry_s1_construction_crop.png", "foundry_s1_construction_crop.png", "左岸铸坊 S1 在建施工紧裁图层（ROI [0,266,406,183]，半砌石基+脚手架+石料堆，零炉火零烟羽）"),
    ("layers/foundry_s1_picking_id.png", "foundry_s1_picking_id.png", "左岸铸坊 S1 拾取 ID 掩码（L8，ID 6 = 22,185 px）"),
    ("layers/foundry_s1_scaffolding_shadow_l8.png", "foundry_s1_scaffolding_shadow_l8.png", "左岸铸坊 S1 脚手架接触影掩码（L8，12,768 px）"),
    ("layers/foundry_s1_rain_dust_mask_rgba.png", "foundry_s1_rain_dust_mask_rgba.png", "左岸铸坊 S1 施工扬尘与真实降雨掩码（RGBA8，严格 R=0, B=0，杜绝黑烟）"),
    ("layers/foundry_s2_complete_crop.png", "foundry_s2_complete_crop.png", "左岸铸坊 S2 完工运营紧裁图层（ROI [0,266,406,183]，含 43 px 炉口火芯）"),
    ("layers/foundry_s2_picking_id.png", "foundry_s2_picking_id.png", "左岸铸坊 S2 拾取 ID 掩码（L8，ID 6 = 26,938 px）"),
    ("layers/foundry_s2_water_bounce_l8.png", "foundry_s2_water_bounce_l8.png", "左岸铸坊 S2 专属近岸暖色水面反光掩码（L8，ROI [0,550,240,140]，9,885 px 严格限 ID 2 水域）"),
    ("layers/summit_s0_crop.png", "summit_s0_crop.png", "山顶奇观 S0 空底紧裁图层（ROI [455,98,194,110]，只读裁自上游 0c307a74）"),
    ("layers/summit_s0_picking_crop.png", "summit_s0_picking_crop.png", "山顶奇观 S0 拾取 ID 掩码（L8，ID 8 = 0 px）"),
    ("layers/summit_s1_crop.png", "summit_s1_crop.png", "山顶奇观 S1 脚手架在建紧裁图层（ROI [455,98,194,110]）"),
    ("layers/summit_s1_picking_crop.png", "summit_s1_picking_crop.png", "山顶奇观 S1 拾取 ID 掩码（L8，ID 8 = 9,849 px）"),
    ("layers/summit_s2_crop.png", "summit_s2_crop.png", "山顶奇观 S2 完工金殿紧裁图层（ROI [455,98,194,110]）"),
    ("layers/summit_s2_picking_crop.png", "summit_s2_picking_crop.png", "山顶奇观 S2 拾取 ID 掩码（L8，ID 8 = 8,534 px）"),
    ("shots/board0_s1_foundry_construction_and_masks.png", "board0_s1_foundry_construction_and_masks.png", "审片板 0：左岸铸坊 S1 1:1 放大、脚手架影、施工掩码与拾取 ID 核查"),
    ("shots/board1_s1_3x3_matrix_and_rollback.png", "board1_s1_3x3_matrix_and_rollback.png", "审片板 1：山顶×铸坊 3×3=9 态全矩阵与合法拆除 S2→S1→S0 0 LSB 核验"),
    ("shots/board2_s1_stage_weathering_water_sync.png", "board2_s1_stage_weathering_water_sync.png", "审片板 2：S0/S1/S2 与 W5 烟尘、施工扬尘降雨、炉火与近岸暖反联动对照"),
    ("shots/board3_s1_resolver_and_catchable_faults.png", "board3_s1_resolver_and_catchable_faults.png", "审片板 3：61 实样 + 10 陌生零剧透回归与双故障机检拦截反例"),
    ("tools/step1_build_foundry_s1_layer.py", "step1_build_foundry_s1_layer.py", "复现脚本：步骤 1 左岸铸坊 S1 图层、拾取与辅助掩码构建"),
    ("tools/step2_verify_9matrix_and_w5_sync.py", "step2_verify_9matrix_and_w5_sync.py", "复现脚本：步骤 2 3×3=9 态 0 LSB 刚性、合法拆除与 W5/水面联动核验"),
    ("tools/step3_verify_resolver_and_faults.py", "step3_verify_resolver_and_faults.py", "复现脚本：步骤 3 61 实样 + 10 陌生回归与双故障门禁验证"),
    ("tools/run_s1_browser_qa.py", "run_s1_browser_qa.py", "复现脚本：隔离干净目录 Headless Chromium 720p/1080p 自动化 QA"),
]

STATIC_DOC_PURPOSES = {
    "STATE_SYNC_SPEC.md": "S1 分阶段建造三态同步、W5 联动、拾取与零剧透接口规范",
    "STAGED_BUILD_COST_GUIDE.md": "单区 S1 精确成本账本与首都功能区三态/两态配置指南",
}


def package_all(s1_repo: Path, zip_out: Path) -> dict:
    s1_dir = s1_repo / "exp_visual_states_s1"
    ex_dir = s1_dir / "exchange/visual_states_s1_v1"
    ex_dir.mkdir(parents=True, exist_ok=True)

    purposes = dict(STATIC_DOC_PURPOSES)
    for src_rel, dst_name, purpose in HANDOFF_COPY_MAP:
        src_p = s1_dir / src_rel
        assert src_p.exists(), f"Missing handoff source: {src_p}"
        shutil.copy2(src_p, ex_dir / dst_name)
        purposes[dst_name] = purpose

    entries = []
    for p in sorted(ex_dir.iterdir()):
        if not p.is_file() or p.name == "freeze.json":
            continue
        entries.append({
            "relative_path": p.name,
            "purpose": purposes.get(p.name, "S1 handoff artifact"),
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
        })

    freeze = {
        "schema_version": "starfire_s1_freeze_v1",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "experiment_dir": "exp_visual_states_s1",
        "handoff_dir": "exp_visual_states_s1/exchange/visual_states_s1_v1",
        "target_branch": "exp/visual-states-s1",
        "parent_commit": "17de272f0192623948354804057dec1f3021eb31",
        "manifest_self_excluded": True,
        "fixed_upstream_inputs": [
            {
                "id": "w5_foundry_weathering",
                "repo": "nancun1145/starfire",
                "commit": "17de272f0192623948354804057dec1f3021eb31",
                "path": "exp_weathering_w5/exchange/weathering_w5_v1/",
                "role": "Parent commit; read-only reuse of recommended L3 left-bank weathering runtime maps w5_foundry_leftbank_B0_rgba.png (21,792 B) + w5_foundry_leftbank_thermal_l8.png (4,829 B) = 26,621 B & w5_shared_foundry_state.json",
                "recovery_cmd": "git worktree add ../starfire_s1 exp/visual-states-s1",
            },
            {
                "id": "d_35mm_foundry",
                "repo": "nancun1145/starfire",
                "commit": "0c307a743ea1f672ce8543a44f3c9740e5f10c5a",
                "path": "exp_d_35mm_foundry/",
                "role": "Read-only upstream summit 3-stage layers & picking IDs, foundry S0 bare plate, S2 coherent plate, union/fg masks, depth/object_id/water masks, brazier flame zones, and 61 real d1_samples.json snapshots",
                "recovery_cmd": "git worktree add --detach ../starfire_ro_foundry 0c307a743ea1f672ce8543a44f3c9740e5f10c5a",
            },
            {
                "id": "visual_states_d",
                "repo": "nancun1145/starfire",
                "commit": "d350222a176836585f67b86a150e873ce919b9ac",
                "path": "exp_visual_states_d/",
                "role": "VisualSnapshot 3.0.0 schema conventions, read-only zero-spoiler fallback contract, and strict prohibition against borrowing wonder art for academy / uncovered zones",
                "recovery_cmd": "git worktree add --detach ../starfire_ro_vsd d350222a176836585f67b86a150e873ce919b9ac",
            },
        ],
        "frame_coordinate_and_color_conventions": {
            "resolution_and_origin": "1344x756 (16:9), top-left origin (0,0); focal crop [0,218,480,488] (480x270)",
            "rois_xywh": {
                "foundry": [0, 266, 406, 183],
                "summit": [455, 98, 194, 110],
                "w5_leftbank": [0, 280, 408, 170],
                "s2_water_bounce": [0, 550, 240, 140],
            },
            "plates_and_output_color": "sRGB 8-bit",
            "masks_color": "Linear Non-sRGB (RGBA8 / L8; S1 rain/dust mask strictly R==0 & B==0)",
            "compositing_working_space": "Linear Rec.709",
            "pixel_rigidity_contract": "All 9 summit x foundry combinations + S2->S1->S0 legal rollback strictly 0 LSB exterior diff and 0 LSB order invariance",
        },
        "clean_directory_read_boundaries": {
            "standalone_review_entry": "exp_visual_states_s1/index.html (100% self-contained inside exp_visual_states_s1/; verified in isolated /tmp clean dir at 1280x720 and 1920x1080 with 12/12 checks passed and 0 external requests)",
            "offline_boards": "exp_visual_states_s1/shots/board0..3_*.png (viewable standalone with zero dependencies)",
            "downstream_handoff_dir": "exp_visual_states_s1/exchange/visual_states_s1_v1/ (minimal runtime crops, picking IDs, sync masks, s1_resolver.js, state table & specs; pairs with W5 left-bank 26,621 B + upstream base plate)",
            "upstream_regeneration_scripts": "tools/step1..3 require read-only worktrees of 0c307a743ea1f672ce8543a44f3c9740e5f10c5a and parent W5 exp_weathering_w5/exchange/weathering_w5_v1/",
        },
        "runtime_cost_summary": {
            "foundry_s1_incremental_image_bytes": 113837,
            "foundry_s1_incremental_image_kib": 111.17,
            "summit_s1_reference_image_bytes": 40133,
            "summit_s1_reference_image_kib": 39.19,
            "dual_zone_9state_image_plus_w5_bytes": 413494,
            "dual_zone_9state_image_plus_w5_kib": 403.80,
            "s1_staged_build_state_json_bytes": (s1_dir / "data/s1_staged_build_state.json").stat().st_size,
            "s1_resolver_js_bytes": (s1_dir / "s1_resolver.js").stat().st_size,
        },
        "files_count": len(entries),
        "total_bytes_excluding_freeze_json": sum(e["bytes"] for e in entries),
        "files": entries,
    }
    freeze_p = ex_dir / "freeze.json"
    freeze_p.write_text(json.dumps(freeze, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(freeze_p)

    # Clean any __pycache__ or .pyc before hashing
    for pc in s1_dir.rglob("__pycache__"):
        shutil.rmtree(pc, ignore_errors=True)
    for pyc in s1_dir.rglob("*.pyc"):
        pyc.unlink(missing_ok=True)

    # Write exp_visual_states_s1/SHA256SUMS (STRICTLY excluding self)
    sum_lines = []
    all_files = sorted(p for p in s1_dir.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    for p in all_files:
        rel = p.relative_to(s1_dir).as_posix()
        sum_lines.append(f"{sha256_file(p)}  {rel}")
    sums_p = s1_dir / "SHA256SUMS"
    sums_p.write_text("\n".join(sum_lines) + "\n", encoding="utf-8")
    sums_sha = sha256_file(sums_p)

    # Build downloadable ZIP archive
    zip_out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(s1_dir.rglob("*")):
            if p.is_file():
                zf.write(p, arcname=f"exp_visual_states_s1/{p.relative_to(s1_dir).as_posix()}")
    zip_sha = sha256_file(zip_out)

    return {
        "freeze_json_path": str(freeze_p),
        "freeze_json_bytes": freeze_p.stat().st_size,
        "freeze_json_sha256": freeze_sha,
        "handoff_files_count": len(entries),
        "sha256sums_path": str(sums_p),
        "sha256sums_entries": len(sum_lines),
        "sha256sums_sha256": sums_sha,
        "zip_path": str(zip_out),
        "zip_bytes": zip_out.stat().st_size,
        "zip_sha256": zip_sha,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--s1-repo", type=Path, default=Path("/home/antigravity/starfire_s1"))
    ap.add_argument("--zip-out", type=Path, default=Path("/home/antigravity/exp_visual_states_s1_v1.zip"))
    args = ap.parse_args()
    print(json.dumps(package_all(args.s1_repo, args.zip_out), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
