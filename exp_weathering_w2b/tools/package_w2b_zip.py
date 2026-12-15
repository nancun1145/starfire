#!/usr/bin/env python3
"""
Freeze exp_weathering_w2b/exchange/weathering_w2b_v1/ with freeze.json
(excluding freeze.json itself and zero upstream tree duplication), generate
exp_weathering_w2b/SHA256SUMS, and build /home/antigravity/exp_weathering_w2b_v1.zip.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import zipfile
from pathlib import Path


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def freeze_and_package(w2b_repo: Path, zip_out: Path) -> dict:
    w2b_dir = w2b_repo / "exp_weathering_w2b"
    ex_dir = w2b_dir / "exchange/weathering_w2b_v1"
    ex_dir.mkdir(parents=True, exist_ok=True)

    copies = [
        (w2b_dir / "data/stone_quay_w2b.json", ex_dir / "stone_quay_w2b.json", "surface_config", False, "石岸 D 档精简表面配置（宏微分离参数、等均值校准干燥曲线与 2 处定点坐标）"),
        (w2b_dir / "data/wood_jetty_w2b.json", ex_dir / "wood_jetty_w2b.json", "surface_config", False, "木栈桥 D 档精简表面配置（复用同生成器零代码改动；含 2 处定点坐标）"),
        (w2b_dir / "data/presets_w2b.json", ex_dir / "presets_w2b.json", "runtime_state_config", True, "5 态顺序无关确定性干湿参数与 S2→S4 独立时钟时间轴（长期沉积固定 0）"),
        (w2b_dir / "data/blind_answer_key.json", ex_dir / "blind_answer_key.json", "review_answer_key", False, "S3 28 min 无标签盲切图（blind_S3_01..03.png）B/C/D 对应答案键"),
        (w2b_dir / "layers/stone_quay_D_mask_rgba.png", ex_dir / "stone_quay_D_mask_rgba.png", "runtime_mask", True, "石岸 D 档最少单张线性 RGBA8 运行图（R宏微积水/G排水/B日照/A可写，8px 扩边）"),
        (w2b_dir / "layers/wood_jetty_D_mask_rgba.png", ex_dir / "wood_jetty_D_mask_rgba.png", "runtime_mask", True, "木栈桥 D 档最少单张线性 RGBA8 运行图（可选第二材质；去掉可省 41,296 B）"),
        (w2b_dir / "layers/stone_quay_D_macro_contrib.png", ex_dir / "stone_quay_D_macro_contrib.png", "diagnostic_explain_map", False, "石岸 D 大结构贡献图（大块低洼 + 8-连通主石缝）"),
        (w2b_dir / "layers/stone_quay_D_detail_contrib.png", ex_dir / "stone_quay_D_detail_contrib.png", "diagnostic_explain_map", False, "石岸 D 细节贡献图（仅湿润大结构内门控介入，干石心为 0）"),
        (w2b_dir / "layers/wood_jetty_D_macro_contrib.png", ex_dir / "wood_jetty_D_macro_contrib.png", "diagnostic_explain_map", False, "木栈桥 D 大结构贡献图（板面低洼 + 8-连通木板缝）"),
        (w2b_dir / "layers/wood_jetty_D_detail_contrib.png", ex_dir / "wood_jetty_D_detail_contrib.png", "diagnostic_explain_map", False, "木栈桥 D 细节贡献图（仅湿润板缝/低洼内门控介入）"),
        (w2b_dir / "layers/stone_quay_protected_roi.png", ex_dir / "stone_quay_protected_roi.png", "qa_truth_mask", False, "石岸保护区真值图（叠加 M1b 水域/桥石/道具/草，供自动化无损回归）"),
        (w2b_dir / "layers/wood_jetty_protected_roi.png", ex_dir / "wood_jetty_protected_roi.png", "qa_truth_mask", False, "木栈桥保护区真值图（叠加 M1b 水域/桥石/木桩/绳/侧板）"),
        (w2b_dir / "tools/generate_w2b_surfaces.py", ex_dir / "generate_w2b_surfaces.py", "reusable_tool", False, "石/木共用宏微分离 D 档遮罩生成器（0 行材质特化分支）"),
        (w2b_dir / "tools/verify_w2b_s3.py", ex_dir / "verify_w2b_s3.py", "reusable_tool", False, "Linear Rec.709 湿润合成器与 S3 分材质 B/C/D 等均值评测脚本"),
        (w2b_dir / "tools/step3_composite_e6_and_verify.py", ex_dir / "step3_composite_e6_and_verify.py", "reusable_tool", False, "M1b 精确四层合成器、E6 四帧保护/零漂移与故意越界故障校验脚本"),
        (w2b_dir / "shots/board0_m1b_w2_overlap_audit.png", ex_dir / "board0_m1b_w2_overlap_audit.png", "review_board", False, "W2 可写面与 M1b 新底图相交审计图（0 px 冲突实证）"),
        (w2b_dir / "shots/board1_w2b_macro_vs_detail_explain.png", ex_dir / "board1_w2b_macro_vs_detail_explain.png", "review_board", False, "C 原结构 vs D 大结构/细节贡献与去除黑斑对比解释板"),
        (w2b_dir / "shots/board2_w2b_s3_four_spots_CD.png", ex_dir / "board2_w2b_s3_four_spots_CD.png", "review_board", False, "S3 28 min 四处定点（石心/主缝/木板/钉缝）A/B/C/D 局部对照板"),
        (w2b_dir / "shots/board5_w2b_e6_four_frames_dry_vs_wet.png", ex_dir / "board5_w2b_e6_four_frames_dry_vs_wet.png", "review_board", False, "E6 成片 B 四帧（f111/130/136/161）同帧干湿对照总览板"),
    ]
    meta_map = {
        "CHANNEL_SPEC.md": ("spec_doc", False, "W2b 通道表、宏微分离约定与 M1b/E6 四层合成顺序规范"),
        "REUSE_AND_01_INPUTS.md": ("spec_doc", False, "分表面选档建议、去掉第二材质省字节账单与 01 下轮直读清单"),
    }
    for src, dst, scope, req, purpose in copies:
        assert src.exists(), f"Missing exchange source: {src}"
        shutil.copy2(src, dst)
        meta_map[dst.name] = (scope, req, purpose)

    ex_files = []
    runtime_both_bytes = 0
    wood_mask_bytes = 0
    for p in sorted(ex_dir.iterdir()):
        if not p.is_file() or p.name == "freeze.json":
            continue
        sz = p.stat().st_size
        scope, req, purpose = meta_map[p.name]
        if req:
            runtime_both_bytes += sz
        if p.name == "wood_jetty_D_mask_rgba.png":
            wood_mask_bytes = sz
        ex_files.append({
            "path": p.name,
            "bytes": sz,
            "sha256": sha256_file(p),
            "scope": scope,
            "game_runtime_required": req,
            "purpose": purpose,
        })

    freeze_doc = {
        "version": "weathering_w2b_v1",
        "status": "FROZEN_FOR_HANDOFF",
        "recommendation": {
            "stone_quay": "D (strongly recommended: -73.1% sunlit speckle HF energy, 0.0009/255 B/C/D spread)",
            "wood_jetty": "D (recommended: -70.9% sunlit speckle HF energy, 0.0036/255 B/C/D spread; optional drop to A dry saves exact 41,296 B runtime mask)",
            "runtime_bytes_both_stone_D_and_wood_D": runtime_both_bytes,
            "runtime_bytes_stone_D_only_drop_wood": runtime_both_bytes - wood_mask_bytes,
            "bytes_saved_by_dropping_second_material_runtime": wood_mask_bytes,
        },
        "fixed_upstream_inputs": {
            "repository": "https://github.com/nancun1145/starfire",
            "w2_parent_commit": "652829af98ea6bf3226b31b67161d87684361816",
            "w2_freeze_sha256": "e5d47b1993464e3ceaf88209abe02dd6ce623e8d6cffc04b31617e18834fa7cb",
            "m1b_commit": "58be51168c2d30f4ef295117f5536641922d4895",
            "m1b_work_bridge_plate_rel": "exp_harbor_m1b/exchange/work_bridge_m1b_v1/static/work_bridge_plate.png",
            "m1b_work_bridge_plate_sha256": "8c664d320cd928d97b67428025f27f2a62d7197bc6b3a8483bf0ceea01f106b7",
            "e6_commit": "221eaa2eb2c922604f6b8ea26715df07c496b0e1",
            "e6_cut": "B_E6 (frames f111, f130, f136, f161 only)",
            "e6_freeze_sha256": "266ab0b94a84548fec6c921b5f603fab3a5614e1a17e8d3bc66b64a57545d85d",
            "plate_v1_commit": "a042c28a0f746ebb1b6ecced053f133c31269795",
            "plate_v1_plate_sha256": "42f62933fa336d2147a976fc8428f71311ee354b55c40ee1385cf85736f65bfb",
            "plate_v1_camera_sha256": "2c56ba2f975908587f78d2d898d6c08973f3adbc57abab22034ad2774ee34215",
            "upstream_trees_bundled_in_exchange": False,
        },
        "conventions": {
            "camera": "Cam_E0_Work, 35mm, 1344x756, top-left origin (0,0), Z-up meters (water Z=0, deck Z=1.50m)",
            "color_space": "Base plates sRGB IEC 61966-2-1; weathering and E6 compositing in Linear Rec.709; masks Linear Non-sRGB RGBA8 with 8px RGB edge dilation into A==0",
            "layer_order": "Layer 0: M1b work_bridge_plate + W2b Weathering -> Layer 1: E6 deck_A_T3_alpha_e6 -> Layer 2: E6 water_V2_rgba (M1b water) -> Layer 3: Front-to-back depth-sorted ship/worker/crate (M1b static_rg16_id)",
            "clock_separation": "Weathering dry_time_min clock is strictly decoupled from E6 action frame clock; long_term_grime fixed at 0.0; S0_off, S1_dry, and S4_dried restore exact dry baseline (0 LSB)",
        },
        "supported_scope": {
            "camera_scope": "Cam_E0_Work ONLY (single work-harbor camera; no M3 changes, no lookback expansion, no rain particles, no relighting)",
            "included_surfaces": ["stone_quay (135,522 px / 13.34%)", "wood_jetty (22,085 px / 2.17%, optional)"],
            "e6_verified_frames": ["f111", "f130", "f136", "f161"],
            "explicitly_excluded": [
                "M1b bridge stone (198,874 px), updated river water (592,741 px), M1b inpainted area (380,345 px)",
                "Opaque dynamic actors (ship, worker, crate: 0 px changed; semi-transparent anti-aliased edges reported separately)",
                "M3, lookback camera M1, rain particles, specular mirror overlays, global relighting",
            ],
        },
        "files_excluding_self": ex_files,
    }
    freeze_p = ex_dir / "freeze.json"
    freeze_p.write_text(json.dumps(freeze_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Build clean SHA256SUMS & deliverable ZIP
    def is_clean(p: Path) -> bool:
        if not p.is_file():
            return False
        if "__pycache__" in p.parts or p.suffix == ".pyc" or p.name.startswith("_tmp_"):
            return False
        if p.name == "SHA256SUMS":
            return False
        return True

    all_files = sorted(p for p in w2b_dir.rglob("*") if is_clean(p))
    sums_p = w2b_dir / "SHA256SUMS"
    sums_p.write_text("\n".join(f"{sha256_file(p)}  {p.relative_to(w2b_dir).as_posix()}" for p in all_files) + "\n", encoding="utf-8")

    zip_files = all_files + [sums_p]
    with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in zip_files:
            zf.write(p, arcname=f"exp_weathering_w2b/{p.relative_to(w2b_dir).as_posix()}")

    return {
        "exchange_files_excluding_freeze": len(ex_files),
        "runtime_bytes_both": runtime_both_bytes,
        "runtime_bytes_stone_only": runtime_both_bytes - wood_mask_bytes,
        "bytes_saved_dropping_wood": wood_mask_bytes,
        "freeze_json_sha256": sha256_file(freeze_p),
        "total_packaged_files": len(zip_files),
        "sha256sums_sha256": sha256_file(sums_p),
        "zip_path": str(zip_out),
        "zip_bytes": zip_out.stat().st_size,
        "zip_sha256": sha256_file(zip_out),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--w2b-repo", type=Path, default=Path("/home/antigravity/starfire_w2b"))
    ap.add_argument("--zip-out", type=Path, default=Path("/home/antigravity/exp_weathering_w2b_v1.zip"))
    args = ap.parse_args()
    print(json.dumps(freeze_and_package(args.w2b_repo, args.zip_out), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
