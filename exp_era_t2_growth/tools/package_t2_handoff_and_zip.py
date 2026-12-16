#!/usr/bin/env python3
"""
T2 Step 6: Populate exp_era_t2_growth/exchange/era_t2_growth_v1/,
write freeze.json (STRICTLY excluding self), write exp_era_t2_growth/SHA256SUMS
(STRICTLY excluding self), clean any __pycache__, and build /home/antigravity/exp_era_t2_growth_v1.zip.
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
    ("REPORT.md", "REPORT.md", "T2 与青铜→铁器时代局部升级主报告（首屏结论、实测/估算/主观/未测分栏、成本账本与复现命令）"),
    ("HANDOFF.md", "HANDOFF.md", "T2 下游交接说明与独立审片入口清单"),
    ("t2_era_resolver.js", "t2_era_resolver.js", "统一只读时代与 T2 裁决器 resolveEraVisualState(snapshot)（UMD：Node + 浏览器，铁器未建 S0 锁裸坡，simDispatchCount=0）"),
    ("data/t2_era_state.json", "t2_era_state.json", "T2 生长与青铜/铁器双时代状态表（ROI、色彩约定、门禁与跨时代成本摘要）"),
    ("data/t2_samples_curated.json", "t2_samples_curated.json", "离线精选快照集（12 份跨时代/T2/陌生与真实 d1 样本）"),
    ("data/t2_growth_audit.json", "t2_growth_audit.json", "实测审计：实验一单张生长图、36 帧 S0→S1→S2、逆向拆除 0 LSB 与 A/B 对比指标"),
    ("data/t2_iron_era_audit.json", "t2_iron_era_audit.json", "实测审计：实验二铁器 S2 切片边界、色温跃迁、36 帧改建过渡、时代回退与字节账本"),
    ("data/t2_resolver_and_faults_audit.json", "t2_resolver_and_faults_audit.json", "实测审计：61 实样 + 14 跨时代/陌生压测回归与双故障机检拦截结果"),
    ("data/t2_browser_qa.json", "t2_browser_qa.json", "实测审计：隔离干净目录 Headless Chromium 720p/1080p 12/12 零报错 QA 报告"),
    ("layers/foundry_growth_order_l8.png", "foundry_growth_order_l8.png", "T2 唯一生长顺序图（406x183 L8，12,312 B；14..238 编码高度场，246..255 编码炉口点火门）"),
    ("layers/foundry_s2_iron_crop.png", "foundry_s2_iron_crop.png", "铁器时代 S2 炼铁高炉与鼓风风箱局部切片（ROI [0,266,406,183]，RGBA8，A=0 清零，掩码外 0 LSB）"),
    ("layers/foundry_s2_iron_picking_id.png", "foundry_s2_iron_picking_id.png", "铁器时代 S2 拾取 ID 掩码（L8，ID 6 = 30,514 px）"),
    ("layers/foundry_s2_iron_weathering_rgba.png", "foundry_s2_iron_weathering_rgba.png", "铁器时代左岸轻量煤烟/降雨风化掩码（ROI [0,280,408,170]，RGBA8，严格 B=0，严保炉火与火盆）"),
    ("layers/foundry_s2_iron_thermal_l8.png", "foundry_s2_iron_thermal_l8.png", "铁器时代高炉炉口与熔铁出铁槽持久热源掩码（L8）"),
    ("shots/board0_t2_ab_growth_keyframes.png", "board0_t2_ab_growth_keyframes.png", "审片板 0：实验一 A 档 vs B 档 6 关键帧公平对照与单张生长顺序图"),
    ("shots/board1_era_bronze_vs_iron_and_retrofit.png", "board1_era_bronze_vs_iron_and_retrofit.png", "审片板 1：实验二青铜 vs 铁器全幅与 1:1 对比、铁器掩码与 6 改建关键帧"),
    ("shots/board2_era_matrix_and_catchable_faults.png", "board2_era_matrix_and_catchable_faults.png", "审片板 2：61+14 跨时代零剧透回归与双故障机检拦截反例"),
    ("videos/t2_ab_textfree_720p24.mp4", "t2_ab_textfree_720p24.mp4", "无字 720p24 对照视频：左=A 档朴素 Alpha，右=B 档 T2 结构生长（252 帧 / 10.50 s）"),
    ("videos/t2_bronze_to_iron_textfree_720p24.mp4", "t2_bronze_to_iron_textfree_720p24.mp4", "无字 720p24 跨时代演进视频：全幅首都锚定演进 + 1:1 焦距青铜→铁器改建（252 帧 / 10.50 s）"),
    ("tools/step1_build_t2_growth_and_videos.py", "step1_build_t2_growth_and_videos.py", "复现脚本：步骤 1 T2 生长顺序图、36 帧刚性与逆拆校验、图板 0 与无字 A/B 视频"),
    ("tools/step2_build_iron_era_and_retrofit.py", "step2_build_iron_era_and_retrofit.py", "复现脚本：步骤 2 铁器 S2 切片、轻量风化/热源、改建与回退、图板 1 与跨时代视频"),
    ("tools/step3_verify_era_resolver_and_faults.py", "step3_verify_era_resolver_and_faults.py", "复现脚本：步骤 3 61+14 只读时代解析回归、双故障门禁与图板 2"),
    ("tools/run_t2_browser_qa.py", "run_t2_browser_qa.py", "复现脚本：隔离干净目录 Headless Chromium 720p/1080p 12 项 QA"),
]

STATIC_DOC_PURPOSES = {
    "T2_GROWTH_AND_ERA_SPEC.md": "T2 程序化施工生长与青铜→铁器局部时代切片、零剧透门禁与故障规范",
    "ERA_UPGRADE_COST_GUIDE.md": "单区 S1 vs T2 生长图 vs 铁器 S2 局部切片成本账本与整座首都 MiB 预算指南",
}


def package_all(t2_repo: Path, zip_out: Path) -> dict:
    t2_dir = t2_repo / "exp_era_t2_growth"
    ex_dir = t2_dir / "exchange/era_t2_growth_v1"
    ex_dir.mkdir(parents=True, exist_ok=True)

    purposes = dict(STATIC_DOC_PURPOSES)
    for src_rel, dst_name, purpose in HANDOFF_COPY_MAP:
        src_p = t2_dir / src_rel
        assert src_p.exists(), f"Missing handoff source: {src_p}"
        shutil.copy2(src_p, ex_dir / dst_name)
        purposes[dst_name] = purpose

    entries = []
    for p in sorted(ex_dir.iterdir()):
        if not p.is_file() or p.name == "freeze.json":
            continue
        entries.append({
            "relative_path": p.name,
            "purpose": purposes.get(p.name, "T2 handoff artifact"),
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
        })

    freeze = {
        "schema_version": "starfire_t2_freeze_v1",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "experiment_dir": "exp_era_t2_growth",
        "handoff_dir": "exp_era_t2_growth/exchange/era_t2_growth_v1",
        "target_branch": "exp/era-t2-growth",
        "parent_commit": "2956858e84e654143df093613df5bf7ad81abd9c",
        "manifest_self_excluded": True,
        "fixed_upstream_inputs": [
            {
                "id": "visual_states_s1",
                "repo": "nancun1145/starfire",
                "commit": "2956858e84e654143df093613df5bf7ad81abd9c",
                "path": "exp_visual_states_s1/exchange/visual_states_s1_v1/",
                "role": "Parent commit; read-only reuse of locked Foundry S0/S1/S2 & Summit S0/S1/S2 tight crops, picking IDs, S2 water bounce, W5 left-bank 26,621 B masks (from ancestor 17de272f), and S1 resolver baseline",
                "recovery_cmd": "git worktree add ../starfire_t2 exp/era-t2-growth",
            },
            {
                "id": "d_35mm_foundry",
                "repo": "nancun1145/starfire",
                "commit": "0c307a743ea1f672ce8543a44f3c9740e5f10c5a",
                "path": "exp_d_35mm_foundry/",
                "role": "Read-only upstream L3 coherent & bare plates, 16-bit l3_depth_3d.png, l3_object_id.png, l3_water_mask_3d.png, foundry_union_mask.png, foundry_fg_protected_mask.png, brazier flame masks, and 61 real d1_samples.json snapshots",
                "recovery_cmd": "git worktree add --detach ../starfire_ro_foundry 0c307a743ea1f672ce8543a44f3c9740e5f10c5a",
            },
        ],
        "frame_coordinate_and_color_conventions": {
            "resolution_and_origin": "1344x756 (16:9), top-left origin (0,0); focal crop [0,218,480,488] (480x270); A/B split crop [0,175,400,625] (400x450 -> 640x720)",
            "rois_xywh": {
                "foundry": [0, 266, 406, 183],
                "summit": [455, 98, 194, 110],
                "w5_and_iron_weathering": [0, 280, 408, 170],
                "s2_water_bounce": [0, 550, 240, 140],
            },
            "plates_and_output_color": "sRGB 8-bit; 720p24 MP4 encoded H.264 yuv420p CRF 18",
            "masks_color": "Linear Non-sRGB (L8 growth_order_l8 [14..238 build, 246..255 hearth gate]; RGBA8 iron weathering STRICT B==0)",
            "compositing_working_space": "Linear Rec.709",
            "t2_and_era_gates": "36 frames / 1.50 s @ 24 fps per segment; 0 LSB exterior rigidity & endpoint closure; p<0.95 zero fire/smoke/water; Iron era + S0 unbuilt strictly 0 LSB bare slope; Iron->Bronze->S1->S0 0 LSB reversible",
        },
        "clean_directory_read_boundaries": {
            "standalone_review_entry": "exp_era_t2_growth/index.html (100% self-contained inside exp_era_t2_growth/; verified in isolated /tmp clean dir at 1280x720 & 1920x1080 with 12/12 pass, 0 console/page/HTTP/external errors)",
            "offline_videos_and_boards": "exp_era_t2_growth/videos/t2_*_textfree_720p24.mp4 & shots/board0..2_*.png (100% standalone viewable)",
            "downstream_handoff_dir": "exp_era_t2_growth/exchange/era_t2_growth_v1/ (minimal single growth map, Iron S2 slice & masks, t2_era_resolver.js, state table, videos, boards & specs)",
            "upstream_regeneration_scripts": "tools/step1..3 require read-only worktree of 0c307a743ea1f672ce8543a44f3c9740e5f10c5a plus parent S1/W5 handoff directories inside this branch",
        },
        "runtime_cost_summary": {
            "t2_single_growth_order_l8_bytes": (t2_dir / "layers/foundry_growth_order_l8.png").stat().st_size,
            "t2_single_growth_order_l8_kib": round((t2_dir / "layers/foundry_growth_order_l8.png").stat().st_size / 1024.0, 2),
            "iron_s2_incremental_image_bytes": 119572,
            "iron_s2_incremental_image_kib": 116.77,
            "t2_plus_iron_image_bytes": 131884,
            "t2_plus_iron_image_kib": 128.79,
            "t2_era_state_json_bytes": (t2_dir / "data/t2_era_state.json").stat().st_size,
            "t2_era_resolver_js_bytes": (t2_dir / "t2_era_resolver.js").stat().st_size,
            "s1_same_zone_reference_bytes": 113837,
        },
        "files_count": len(entries),
        "total_bytes_excluding_freeze_json": sum(e["bytes"] for e in entries),
        "files": entries,
    }
    freeze_p = ex_dir / "freeze.json"
    freeze_p.write_text(json.dumps(freeze, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(freeze_p)

    # Clean any __pycache__ or .pyc before hashing
    for pc in t2_dir.rglob("__pycache__"):
        shutil.rmtree(pc, ignore_errors=True)
    for pyc in t2_dir.rglob("*.pyc"):
        pyc.unlink(missing_ok=True)

    # Write exp_era_t2_growth/SHA256SUMS (STRICTLY excluding self)
    sum_lines = []
    all_files = sorted(p for p in t2_dir.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    for p in all_files:
        rel = p.relative_to(t2_dir).as_posix()
        sum_lines.append(f"{sha256_file(p)}  {rel}")
    sums_p = t2_dir / "SHA256SUMS"
    sums_p.write_text("\n".join(sum_lines) + "\n", encoding="utf-8")
    sums_sha = sha256_file(sums_p)

    # Build downloadable ZIP archive
    zip_out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(t2_dir.rglob("*")):
            if p.is_file():
                zf.write(p, arcname=f"exp_era_t2_growth/{p.relative_to(t2_dir).as_posix()}")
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
    ap.add_argument("--t2-repo", type=Path, default=Path("/home/antigravity/starfire_t2"))
    ap.add_argument("--zip-out", type=Path, default=Path("/home/antigravity/exp_era_t2_growth_v1.zip"))
    args = ap.parse_args()
    print(json.dumps(package_all(args.t2_repo, args.zip_out), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
