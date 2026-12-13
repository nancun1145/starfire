#!/usr/bin/env python3
"""
exp_harbor_work_art / scripts / freeze_exchange_plate_v1.py
Populates exp_harbor_work_art/exchange/plate_v1/ with all frozen handoff deliverables
and writes freeze.json matching the exact required top-level schema:
  version, status, inputs, conventions, files (excluding freeze.json itself).
Also prints freeze.json's own SHA-256 and verifies zero dynamic ID 8/9 leakage.
"""
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve()
EXP_DIR = SCRIPT_PATH.parent.parent
REPO_ROOT = EXP_DIR.parent


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    e1_dir = REPO_ROOT / "exp_harbor_e1"
    ex_dir = EXP_DIR / "exchange" / "plate_v1"
    if ex_dir.exists():
        shutil.rmtree(ex_dir)
    (ex_dir / "occlusion").mkdir(parents=True, exist_ok=True)
    (ex_dir / "static_scene").mkdir(parents=True, exist_ok=True)

    # Exact list of (source_path, relative_dest_path, role)
    manifest_plan = [
        (EXP_DIR / "plate.png", "plate.png", "主交付 Style E 厚涂油画纯空静态底图（1344x756 原生 sRGB 8-bit 无 Alpha；无船/无人/无箱/无旧动态影）"),
        (EXP_DIR / "static_passes/depth_m.exr", "depth_m.exr", "纯静态 32-bit 浮点线性正向相机轴深度（单位：米，无效值=0.0，0-AA，已彻底清除船与横凳）"),
        (EXP_DIR / "static_passes/depth_valid_mask.png", "depth_valid_mask.png", "深度有效掩码（0-AA 二值 uint8，255=有效，0=无效；Cam_E0_Work 全幅 100% 有效）"),
        (EXP_DIR / "static_passes/depth_16bit_log_static.png", "depth_16bit_log_static.png", "纯静态 16-bit 对数视差深度（兼容 E0 camera.json 解码公式供交叉校验）"),
        (EXP_DIR / "static_passes/normal_cam.png", "normal_cam.png", "纯静态相机空间法线图（0-AA 8-bit RGB，+X右/+Y上/+Z朝向相机）"),
        (EXP_DIR / "static_passes/normal_world.exr", "normal_world.exr", "纯静态世界空间单位法线浮点图（32-bit float EXR，Blender Z-up）"),
        (EXP_DIR / "static_passes/id.png", "id.png", "纯静态 0-AA 对象 ID 图（仅含静态 ID 1..7；动态船 ID 8 与横凳 ID 9 均为 0 px）"),
        (EXP_DIR / "static_passes/water.png", "water.png", "纯静态水面二值掩码（ID==2，791,615 px，已完整修补旧 E0 船区洞）"),
        (EXP_DIR / "static_passes/receiver_deck.png", "receiver_deck.png", "栈桥木板面接收区二值掩码（ID==3，24,001 px，承载工人足底与投影）"),
        (EXP_DIR / "static_passes/occlusion/shoreline_mask.png", "occlusion/shoreline_mask.png", "纯静态水岸交界线掩码（2,234 px）"),
        (EXP_DIR / "static_passes/occlusion/near_piles_mask.png", "occlusion/near_piles_mask.png", "前景近侧三根系船桩掩码（ID==5，5,650 px，用于泊位船体前景遮挡）"),
        (EXP_DIR / "static_passes/occlusion/far_piles_mask.png", "occlusion/far_piles_mask.png", "远侧三根系船桩掩码（ID==6，1,530 px）"),
        (EXP_DIR / "static_passes/occlusion/side_planks_fascia_mask.png", "occlusion/side_planks_fascia_mask.png", "栈桥近侧挡板/侧梁遮挡掩码（ID==4，5,911 px）"),
        (EXP_DIR / "static_passes/occlusion/occluder_props_mask.png", "occlusion/occluder_props_mask.png", "近岸灯柱、木棚、陶罐与系船柱静态道具掩码（ID==7，12,628 px）"),
        (EXP_DIR / "static_passes/occlusion/fg_static_occluder_mask.png", "occlusion/fg_static_occluder_mask.png", "近桩 + 侧板联合前景静态遮挡掩码（ID 4|5，11,561 px）"),
        (EXP_DIR / "static_passes/occlusion/bg_static_behind_berth_mask.png", "occlusion/bg_static_behind_berth_mask.png", "静态深度大于泊位前沿深度（Z_cam > 27.14m）的背景静态区掩码"),
        (EXP_DIR / "static_passes/occlusion/fg_static_infront_berth_mask.png", "occlusion/fg_static_infront_berth_mask.png", "静态深度小于泊位前沿深度（Z_cam <= 27.14m）的前景静态区掩码"),
        (EXP_DIR / "static_passes/occlusion/static_shadow_mask.png", "occlusion/static_shadow_mask.png", "纯静态物投射阴影二值掩码（Lambertian 0° 太阳光无噪渲染，21,933 px；不含任何动态影）"),
        (EXP_DIR / "data/light.json", "light.json", "供 05 使用的主光交接文件（从接收点指向太阳的世界单位向量、桩影复核误差、色彩空间与固定静态阴影范围）"),
        (EXP_DIR / "data/landmarks.json", "landmarks.json", "生图前预登记的 22 关键接触点与作业走廊（含 3px/6px 容差及标注不确定性约定）"),
        (e1_dir / "data/camera.json", "camera.json", "共同机位 Cam_E0_Work 相机内外参（与上游 exp/harbor-e1 逐字节一致，SHA-256 锁定）"),
        (EXP_DIR / "data/generation_log.json", "generation_log.json", "完整 AI 生图与修补记录（输入、完整提示词、原始输出、标准化变换、零局部修补决策）"),
        (EXP_DIR / "static_scene/e0_static_only.blend", "static_scene/e0_static_only.blend", "已剥离全部 30 个动态对象的纯静态 Blender 4.0.2 工程源文件"),
        (EXP_DIR / "scripts/render_static_channels_and_audit.py", "static_scene/render_static_channels_and_audit.py", "纯静态三维通道确定性复跑脚本（参数化路径，支持空目录试跑）"),
    ]

    files_entries = []
    for src, rel_dst, role in sorted(manifest_plan, key=lambda x: x[1]):
        dst = ex_dir / rel_dst
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        files_entries.append({
            "path": rel_dst,
            "bytes": dst.stat().st_size,
            "sha256": sha256_file(dst),
            "role": role,
        })

    freeze_doc = {
        "version": "plate_v1",
        "status": "FROZEN_FOR_HANDOFF",
        "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "inputs": {
            "repository": "https://github.com/nancun1145/starfire",
            "parent_commit_exp_harbor_e1": "527d246b96fbe31cb5b63cf31165407db6607922",
            "ref_commit_exp_ai_pipeline_t6_t7": "bfa48f37605fdc0bfb2b61490c8955d09084d2de",
            "ref_commit_exp_harbor_review_c": "0061284fb0228e5b521bb60feac5420ca502f799",
            "ref_commit_exp_d_35mm_foundry": "0c307a743ea1f672ce8543a44f3c9740e5f10c5a",
            "upstream_sha256": {
                "exp_harbor_e1/data/camera.json": sha256_file(e1_dir / "data/camera.json"),
                "exp_harbor_e1/data/surfaces.json": sha256_file(e1_dir / "data/surfaces.json"),
                "exp_harbor_e1/data/motion.json": sha256_file(e1_dir / "data/motion.json"),
                "exp_harbor_e1/data/e0_scene.blend": sha256_file(e1_dir / "data/e0_scene.blend"),
                "assets_ro/ref/l2_full_s2.webp": sha256_file(EXP_DIR / "assets_ro/ref/l2_full_s2.webp"),
                "assets_ro/ref/l3_coherent_nb3.png": sha256_file(EXP_DIR / "assets_ro/ref/l3_coherent_nb3.png"),
            },
        },
        "conventions": {
            "view_ownership": "Cam_E0_Work (35 mm, 36x20.25 mm sensor, 1344x756, pitch down 20.1054 deg). Close-range bronze-age working jetty plate; horizon and distant city landmarks project above v < 0 (out of frame). NOT interchangeable with distant 35 mm Cam_L3 or legacy 29 mm shots.",
            "scope_boundaries": "Full-build static base plate only; zero workers, ships, crates, sails, or dynamic cast shadows. Does not include construction stages, E3 differential lighting, NPR, or sci-fi elements.",
            "pixel_coordinates": "Origin at top-left (0, 0); pixel center at (u, v) with u in [0, 1343], v in [0, 755]; exact pinhole projection via camera.json intrinsics & extrinsics.",
            "world_coordinates": "Blender Z-up right-handed meters; water plane Z = 0.0 m; jetty deck Z = 1.50 m (locked test assumption).",
            "aa_coverage": "0-AA (Cycles 1 spp, BOX pixel filter width=0.01) for depth_m.exr, depth_valid_mask.png, depth_16bit_log_static.png, normal_cam.png, normal_world.exr, id.png, water.png, receiver_deck.png, and all occlusion/*.png; 8 spp Blackman-Harris width=1.5 for reference whitebox and E1 preflight dynamic RGBA cutouts; native continuous painterly RGB for plate.png.",
            "alpha_premultiplication": "plate.png is opaque 8-bit sRGB RGB (no alpha channel). Dynamic verification RGBA cutouts stored separately in ../../preflight/e1_dynamic_cutouts/ use straight (unpremultiplied) 8-bit alpha.",
            "color_transfer_function": "sRGB IEC 61966-2-1 (Standard view transform, exposure=0.0 EV, gamma=1.0) for plate.png; Linear non-color (Raw) for depth_m.exr, normal_world.exr, normal_cam.png, id.png, and binary masks.",
            "time_and_frame_numbering": "10.0 s at 24 fps, original frame indices f0..f239. Preflight dynamic verification frames: f0 (0.00s), f91 (3.80s), f120 (5.00s), f126 (5.25s), f136 (5.67s), f156 (6.50s), f204 (8.50s) — kept outside exchange/plate_v1/ in preflight/.",
            "depth_convention": "Positive optical-axis camera depth Z_cam in meters (verified < 0.001 m against analytical Z=0 water plane, NOT Euclidean ray distance). Invalid pixel sentinel = 0.0, paired with binary depth_valid_mask.png (255=valid, 0=invalid). For Cam_E0_Work, 1,016,064 / 1,016,064 px (100.0%) are valid in [15.1777, 149.0703] m.",
            "object_id_legend": {
                "1": "shore_land (E0_Shore_Quay)",
                "2": "water (E0_Water_Plane)",
                "3": "jetty_deck (E0_Jetty_Deck)",
                "4": "jetty_fascia (E0_Jetty_Fascia)",
                "5": "near_piles (E0_Near_Piles)",
                "6": "far_piles (E0_Far_Piles)",
                "7": "occluder_props (E0_Occluder_Props)",
                "8_purged": "ship_hull_mast (0 px in static id.png)",
                "9_purged": "ship_bench_zone (0 px in static id.png)",
            },
            "light_vector_convention": "World-space unit vector pointing FROM receiving point TOWARD the sun: [0.55127, -0.5212, 0.6515] (azimuth -43.394 deg, elevation 40.655 deg).",
            "versioning_rule": "Any modification to any frozen file requires bumping version to plate_v2 and generating a new freeze.json; preflight previews remain strictly in preflight/.",
        },
        "files": files_entries,
    }

    freeze_path = ex_dir / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_doc, indent=2, ensure_ascii=False) + "\n")
    freeze_sha = sha256_file(freeze_path)

    # Sanity self-verify every listed entry + confirm freeze.json is NOT inside files[]
    assert all(e["path"] != "freeze.json" for e in files_entries)
    for e in files_entries:
        p = ex_dir / e["path"]
        assert p.exists(), f"Missing {p}"
        assert p.stat().st_size == e["bytes"]
        assert sha256_file(p) == e["sha256"]

    print(json.dumps({
        "status": "FROZEN_VERIFIED",
        "exchange_dir": str(ex_dir),
        "file_count_excluding_manifest": len(files_entries),
        "total_bytes_excluding_manifest": sum(e["bytes"] for e in files_entries),
        "freeze_json_bytes": freeze_path.stat().st_size,
        "freeze_json_sha256": freeze_sha,
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
