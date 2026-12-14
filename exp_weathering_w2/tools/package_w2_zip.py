#!/usr/bin/env python3
"""
Freeze exchange/weathering_w2_v1/ with freeze.json (excluding freeze.json itself),
generate exp_weathering_w2/SHA256SUMS, and build clean deliverable ZIP
/home/antigravity/exp_weathering_w2_v1.zip.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import zipfile
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def freeze_and_package(repo_root: Path, zip_out: Path) -> dict:
    w2_dir = repo_root / "exp_weathering_w2"
    ex_dir = w2_dir / "exchange" / "weathering_w2_v1"
    ex_dir.mkdir(parents=True, exist_ok=True)

    copies = [
        (w2_dir / "data" / "stone_quay_v1.json", ex_dir / "stone_quay_v1.json", "shot_specific_annotation", False, "前景石板岸路三层表面标注（石缝、低点、排水边、斜向阴影、草/道具保护与石材干燥参数）"),
        (w2_dir / "data" / "wood_jetty_v1.json", ex_dir / "wood_jetty_v1.json", "shot_specific_annotation", False, "木栈桥板面表面标注（复用同生成器零代码改动；板向缝、低点、排水边、桩影与木材干燥参数）"),
        (w2_dir / "data" / "presets.json", ex_dir / "presets.json", "transferable_rule_or_tool", True, "5 组顺序无关确定性状态参数（全关/干燥/刚停雨/局部残湿/干透，长期沉积固定 0）"),
        (w2_dir / "layers" / "stone_quay_mask_rgba.png", ex_dir / "stone_quay_mask_rgba.png", "shot_specific_pixel_asset", True, "石岸最少单张线性 RGBA8 运行图（R积水/G排水距/B日照暴露/A可写，含 8px 扩边）"),
        (w2_dir / "layers" / "wood_jetty_mask_rgba.png", ex_dir / "wood_jetty_mask_rgba.png", "shot_specific_pixel_asset", True, "木栈桥最少单张线性 RGBA8 运行图（R积水/G排水距/B日照暴露/A可写，含 8px 扩边）"),
        (w2_dir / "layers" / "stone_quay_protected_roi.png", ex_dir / "stone_quay_protected_roi.png", "shot_specific_pixel_asset", False, "石岸保护区二值真值图（水/柱/棚/罐/草，用于无损自动化回归）"),
        (w2_dir / "layers" / "wood_jetty_protected_roi.png", ex_dir / "wood_jetty_protected_roi.png", "shot_specific_pixel_asset", False, "木栈桥保护区二值真值图（水/近远桩/桩绳/侧挡板，用于无损自动化回归）"),
        (w2_dir / "tools" / "exr_reader.py", ex_dir / "exr_reader.py", "transferable_rule_or_tool", False, "零外部依赖纯 Python ZIP-EXR 浮点读取器（读取 depth_m.exr / normal_world.exr）"),
        (w2_dir / "tools" / "generate_w2_surfaces.py", ex_dir / "generate_w2_surfaces.py", "transferable_rule_or_tool", False, "通用水平表面风化遮罩生成器（石岸与木栈桥共用，0 行材质特化分支）"),
        (w2_dir / "tools" / "verify_w2_weathering.py", ex_dir / "verify_w2_weathering.py", "transferable_rule_or_tool", False, "线性光参考合成器与全套无损/分材质等均值/越界故障自动化测试"),
        (w2_dir / "shots" / "board2_w2_abc_stone_quay.png", ex_dir / "board2_w2_abc_stone_quay.png", "review_comparison", False, "石岸同帧 A/B/C 等均值公平对照图"),
        (w2_dir / "shots" / "board3_w2_abc_wood_jetty.png", ex_dir / "board3_w2_abc_wood_jetty.png", "review_comparison", False, "木栈桥同帧 A/B/C 等均值公平对照图"),
    ]
    meta_map = {
        "CHANNEL_SPEC.md": ("transferable_rule_or_tool", False, "最少运行图通道表、色彩空间、预留图层槽位与图集零 Alpha/防串色规范"),
        "REUSE_GUIDE.md": ("transferable_rule_or_tool", False, "石岸/木板最终建议、跨表面零代码复用清单与下一块地重标指南"),
    }
    for src, dst, scope, req, purpose in copies:
        assert src.exists(), f"Missing exchange source: {src}"
        shutil.copy2(src, dst)
        meta_map[dst.name] = (scope, req, purpose)

    ex_files = []
    runtime_bytes = 0
    for p in sorted(ex_dir.iterdir()):
        if not p.is_file() or p.name == "freeze.json":
            continue
        sz = p.stat().st_size
        scope, req, purpose = meta_map[p.name]
        if req:
            runtime_bytes += sz
        ex_files.append({
            "path": p.name,
            "bytes": sz,
            "sha256": sha256_file(p),
            "scope": scope,
            "game_runtime_required": req,
            "purpose": purpose,
        })

    freeze_doc = {
        "version": "weathering_w2_v1",
        "status": "FROZEN_FOR_HANDOFF",
        "inputs": {
            "repository": "https://github.com/nancun1145/starfire",
            "parent_commit_plate_v1": "a042c28a0f746ebb1b6ecced053f133c31269795",
            "reused_w1_commit": "9ec050f551b360ee30b1efaf32c5ddd48cbb5925",
            "base_plate": {
                "repo_rel_path": "exp_harbor_work_art/exchange/plate_v1/plate.png",
                "sha256": "42f62933fa336d2147a976fc8428f71311ee354b55c40ee1385cf85736f65bfb",
                "bundled_in_exchange": False,
                "retrieval_note": "Read-only upstream plate at commit a042c28a0f746ebb1b6ecced053f133c31269795; verify SHA-256 before use.",
            },
        },
        "conventions": {
            "camera": "Cam_E0_Work, 35mm lens, 36x20.25mm sensor, 1344x756, top-left pixel origin (0,0)",
            "world_coordinates": "Blender Z-up right-handed meters; water plane Z = 0.0 m; stone quay & wood deck top Z = 1.50 m",
            "color_space": "plate.png is sRGB IEC 61966-2-1; weathering compositing runs in Linear Rec.709; masks are Linear Non-sRGB straight-alpha RGBA8 with 8px RGB edge dilation into A==0",
            "layer_order_slot": "Layer 0: plate.png (static) -> Layer 1: W2 Weathering Surface Layer -> Layer 2: [Reserved Dynamic Slot for E4/E5/E6, not composited here]",
            "post_rain_vs_grime_separation": "Post-rain state (rain_wetness, dry_time_min) is strictly decoupled from W1 long_term_grime (fixed at 0.0 here); S0_off, S1_dry, and S4_dried all restore bit-identical plate.png",
        },
        "supported_scope": {
            "included_surfaces": ["stone_quay (135,522 px / 13.34%)", "wood_jetty (22,085 px / 2.17%)"],
            "lighting_context": "Post-rain clearing afternoon sun matching plate_v1/light.json",
            "explicitly_excluded": [
                "River water, reflections, ripples, and shoreline immersion (0 px modified)",
                "Ships, workers, crates, dynamic cast shadows, E4/E5/E6 compositing",
                "Full-screen rain streaks, fake mirror speculars, global weather relighting",
                "Mooring bollard, lamp post, barrel, awning, amphorae, jetty piles, ropes, fascia, and grass tufts",
            ],
        },
        "game_runtime_incremental_bytes": runtime_bytes,
        "files_excluding_self": ex_files,
    }
    freeze_path = ex_dir / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Clean SHA256SUMS & deliverable ZIP
    def is_clean(p: Path) -> bool:
        if not p.is_file():
            return False
        if "__pycache__" in p.parts or p.suffix == ".pyc" or p.name.startswith("_tmp_"):
            return False
        if p.name == "SHA256SUMS":
            return False
        return True

    all_files = sorted(p for p in w2_dir.rglob("*") if is_clean(p))
    sums_path = w2_dir / "SHA256SUMS"
    sums_path.write_text("\n".join(f"{sha256_file(p)}  {p.relative_to(w2_dir).as_posix()}" for p in all_files) + "\n", encoding="utf-8")

    zip_files = all_files + [sums_path]
    with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in zip_files:
            zf.write(p, arcname=f"exp_weathering_w2/{p.relative_to(w2_dir).as_posix()}")

    return {
        "exchange_files_excluding_freeze": len(ex_files),
        "game_runtime_incremental_bytes": runtime_bytes,
        "freeze_json_sha256": sha256_file(freeze_path),
        "total_packaged_files": len(zip_files),
        "sha256sums_sha256": sha256_file(sums_path),
        "zip_path": str(zip_out),
        "zip_bytes": zip_out.stat().st_size,
        "zip_sha256": sha256_file(zip_out),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Freeze exchange/weathering_w2_v1 and package deliverable ZIP.")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--zip-out", type=Path, default=Path("/home/antigravity/exp_weathering_w2_v1.zip"))
    args = parser.parse_args()
    print(json.dumps(freeze_and_package(args.repo_root, args.zip_out), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
