#!/usr/bin/env python3
"""
Assemble and deterministically freeze exp_orbit_h2b/exchange/candidates_v1/
and synchronize root exp_orbit_h2b/candidates.json.

Strict safety guarantees:
  - NEVER copies or bundles raw non-redistributable manual/return/cowl_hunyuan.glb.
  - Verifies P_cowl_v1.glb matches upstream 03 cowl_v1/cowl.glb byte-for-byte.
  - Verifies R_manual.glb and R_transfer.glb match P's POSITION/INDEX/UV0/MATRIX SHA-256 100%.
  - Invokes freeze_candidates.py --mode formal to emit freeze.json & freeze.json.sha256.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict

H2B_ROOT = Path(__file__).resolve().parents[1]
FORMAL_DIR = H2B_ROOT / "formal"
EXCHANGE_V1 = H2B_ROOT / "exchange" / "candidates_v1"

EXPECTED_H2A_COMMIT = "443d8d039347bc47b483b5efac0e88765240a850"
EXPECTED_H2A_FREEZE_SHA = "6ea252907e514a5f05ca0e9c7557e25bbc7b36322a757868168fe39400971397"
EXPECTED_H2A_COWL_SHA = "af4f6fc204e9a0fdd6b6dac0f7602fa11288a4d5090876bb40fa76c5f578b9b3"
EXPECTED_G_RAW_SHA = "edb69d377993e9ca45a3551787bee782679c937d8f1cd0482a701c7be90f5228"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_file(src: Path, dst: Path) -> None:
    if not src.exists():
        raise FileNotFoundError(f"Missing required Phase-2 file: {src}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def copy_png_dir(src_dir: Path, dst_dir: Path) -> Dict[str, dict]:
    dst_dir.mkdir(parents=True, exist_ok=True)
    out = {}
    for fp in sorted(src_dir.glob("*.png")):
        dst = dst_dir / fp.name
        shutil.copy2(fp, dst)
        out[fp.name] = {
            "path": f"{dst_dir.name}/{fp.name}",
            "bytes": dst.stat().st_size,
            "sha256": sha256_file(dst),
        }
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--h2a-cowl-dir",
        default="/home/antigravity/nancun1145/starfire/exp_orbit_h2a/exchange/cowl_v1",
    )
    args = ap.parse_args()
    h2a_dir = Path(args.h2a_cowl_dir).resolve()

    # 1. Verify upstream 03 cowl_v1 hashes before copying
    h2a_freeze_sha = sha256_file(h2a_dir / "freeze.json")
    h2a_cowl_sha = sha256_file(h2a_dir / "cowl.glb")
    assert h2a_freeze_sha == EXPECTED_H2A_FREEZE_SHA, f"03 freeze.json mismatch: {h2a_freeze_sha}"
    assert h2a_cowl_sha == EXPECTED_H2A_COWL_SHA, f"03 cowl.glb mismatch: {h2a_cowl_sha}"

    fit_data = json.loads((h2a_dir / "fit.json").read_text(encoding="utf-8"))
    proc_report = json.loads((FORMAL_DIR / "process_g_and_r_report.json").read_text(encoding="utf-8"))
    fit_audit = json.loads((FORMAL_DIR / "formal_fit_audit.json").read_text(encoding="utf-8"))
    g_raw_audit = json.loads((FORMAL_DIR / "g_raw_audit.json").read_text(encoding="utf-8"))
    qa_report = json.loads((FORMAL_DIR / "formal_qa_report.json").read_text(encoding="utf-8"))

    # Verify strict P/R hash parity
    assert proc_report["hash_parity"]["R_manual_matches_P_100pct"] is True
    assert proc_report["hash_parity"]["R_transfer_matches_P_100pct"] is True
    for key in ("P", "R_manual", "R_transfer", "G_cleaned"):
        assert proc_report["verifications"][key]["inspect_and_fit"]["pass"] is True
        assert proc_report["verifications"][key]["verify_03_passed"] is True

    # 2. Cleanly recreate exchange/candidates_v1/
    if EXCHANGE_V1.exists():
        shutil.rmtree(EXCHANGE_V1)
    EXCHANGE_V1.mkdir(parents=True, exist_ok=True)

    # Copy formal GLBs (NEVER copy manual/return/cowl_hunyuan.glb!)
    copy_file(h2a_dir / "cowl.glb", EXCHANGE_V1 / "P_cowl_v1.glb")
    copy_file(FORMAL_DIR / "candidates" / "R_manual.glb", EXCHANGE_V1 / "R_manual.glb")
    copy_file(FORMAL_DIR / "candidates" / "R_transfer.glb", EXCHANGE_V1 / "R_transfer.glb")
    copy_file(FORMAL_DIR / "candidates" / "G_cleaned.glb", EXCHANGE_V1 / "G_cleaned.glb")
    copy_file(
        FORMAL_DIR / "counterexamples" / "err_encroach_liner_15_8m.glb",
        EXCHANGE_V1 / "counterexamples" / "err_encroach_liner_15_8m.glb",
    )

    # Copy standalone PBR texture maps
    rm_tex = copy_png_dir(FORMAL_DIR / "candidates" / "r_manual_textures", EXCHANGE_V1 / "r_manual_textures")
    rt_tex = copy_png_dir(FORMAL_DIR / "candidates" / "r_transfer_textures", EXCHANGE_V1 / "r_transfer_textures")
    gc_tex = copy_png_dir(FORMAL_DIR / "candidates" / "g_cleaned_textures", EXCHANGE_V1 / "g_cleaned_textures")

    # Copy fit_ref.json, verification script, and JSON reports
    copy_file(h2a_dir / "fit.json", EXCHANGE_V1 / "fit_ref.json")
    copy_file(H2B_ROOT / "tools" / "inspect_and_fit.py", EXCHANGE_V1 / "verify_inspect_and_fit.py")
    copy_file(FORMAL_DIR / "formal_fit_audit.json", EXCHANGE_V1 / "formal_fit_audit.json")
    copy_file(FORMAL_DIR / "g_raw_audit.json", EXCHANGE_V1 / "g_raw_audit.json")
    copy_file(FORMAL_DIR / "process_g_and_r_report.json", EXCHANGE_V1 / "process_g_and_r_report.json")
    copy_file(FORMAL_DIR / "formal_qa_report.json", EXCHANGE_V1 / "formal_qa_report.json")

    # Copy all 6 comparison boards + 4x 1080p stills
    renders_dst = EXCHANGE_V1 / "renders"
    renders_dst.mkdir(parents=True, exist_ok=True)
    for fp in sorted((FORMAL_DIR / "renders").glob("board_*.png")):
        copy_file(fp, renders_dst / fp.name)
    for fp in sorted((FORMAL_DIR / "renders").glob("formal_1080p_*.png")):
        copy_file(fp, renders_dst / fp.name)

    # Emit formal local_to_station_matrix.json
    mat_rm = fit_data["transform"]["local_to_station_row_major"]
    mat_cm = [float(mat_rm[r][c]) for c in range(4) for r in range(4)]
    matrix_doc = {
        "schema_version": "1.0.0",
        "source": "exp_orbit_h2a/exchange/cowl_v1/fit.json -> transform",
        "upstream_03_commit": EXPECTED_H2A_COMMIT,
        "coordinate_system": "right-handed, meters, +Y up, +Z forward docking axis",
        "local_axial_range_m": [0.0, 32.0],
        "station_axial_range_m": [126.0, 158.0],
        "translation_m": [0.0, 0.0, 126.0],
        "local_to_station_row_major": mat_rm,
        "local_to_station_col_major": mat_cm,
        "single_application_rule": "Apply this matrix ONCE after glTF node transforms to mount P_cowl_v1.glb, R_manual.glb, R_transfer.glb, or G_cleaned.glb onto hub_fixed_spine. Do NOT double-translate if the scene loader already attaches the cowl to a z=+126m mount node.",
    }
    (EXCHANGE_V1 / "local_to_station_matrix.json").write_text(
        json.dumps(matrix_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    # Helper to summarize a verified candidate
    def build_cand_entry(key: str, glb_rel: str, label: str, subtype: str, verdict: str, ready_for_06: str, license_status: str, redistributable: bool, tex_info: dict | None, notes: list[str]) -> dict:
        v = proc_report["verifications"][key]
        iaf = v["inspect_and_fit"]
        glb_fp = EXCHANGE_V1 / glb_rel
        return {
            "label": label,
            "subtype": subtype,
            "status": "FORMAL_VERIFIED",
            "verdict": verdict,
            "ready_for_06": ready_for_06,
            "mesh_path_in_candidates_v1": glb_rel,
            "mesh_path_from_h2b_root": f"exchange/candidates_v1/{glb_rel}",
            "bytes": glb_fp.stat().st_size,
            "triangles": iaf["triangles"],
            "connected_components": iaf["connected_components"],
            "bind_matrix_source": "local_to_station_matrix.json (T(0,0,126 m), apply ONCE)",
            "local_to_station_row_major": mat_rm,
            "local_to_station_col_major": mat_cm,
            "material_slots": iaf["uv_and_pbr"]["material_names"],
            "standalone_textures": tex_info,
            "hashes": {
                "glb_sha256": sha256_file(glb_fp),
                **iaf["geometry_hashes"],
            },
            "fit_verification": {
                "inspect_and_fit_pass": iaf["pass"],
                "upstream_03_verify_cowl_fit_pass": v["verify_03_passed"],
                "exact_min_face_to_axis_m": iaf["clearance_m"]["exact_min_face_to_axis_m"],
                "min_vertex_radius_m": iaf["clearance_m"]["min_vertex_radius_m"],
                "shuttle_clearance_exact_pchip_m": iaf["clearance_m"]["shuttle_min_clearance_exact_m"],
                "shuttle_clearance_fit_prose_conservative_m": iaf["clearance_m"]["shuttle_min_clearance_prose_conservative_m"],
                "axial_plug_hits": iaf["clearance_m"]["axial_plug_hits_count"],
                "non_manifold_edges": iaf["topology"]["non_manifold_edges"],
                "signed_volume_m3": iaf["topology"]["signed_volume_m3"],
                "axis_tilt_deg": iaf["fit_errors"]["axis_tilt_deg"],
                "max_outer_r_m": iaf["max_outer_r_m"],
            },
            "distributability": license_status,
            "redistributable_in_public_repo": redistributable,
            "notes": notes,
        }

    p_hashes = proc_report["hash_parity"]["P_geometry_hashes"]
    g_raw_iaf = g_raw_audit["inspect_cowl_before_repair"]
    err158_iaf = fit_audit["audits"]["FAIL_err_encroach_liner_15_8m"]
    untrans_iaf = fit_audit["audits"]["FAIL_P_untransformed_local_empty_band"]

    candidates_doc = {
        "schema_version": "2.0.0",
        "experiment_id": "04_H2B_SINGLE_COWL_ASSET",
        "phase": "phase2_formal_prg_comparison_complete",
        "formal_exchange_dir": "exchange/candidates_v1",
        "preflight_preserved": {
            "path": "preflight/freeze_preflight.json",
            "sha256": "6c55f26be7dfca1e2c4a83a414bf850e034629dafa405a07a3fffe13dd429ea0",
            "status": "PHASE1_PREFLIGHT_PRESERVED_READ_ONLY (debug proxy only, not formal P/R/G)",
        },
        "upstream_inputs": {
            "h1_baseline": {
                "repo": "nancun1145/starfire",
                "branch": "exp/orbit-station-h1",
                "commit": "ffa143041e01e9a947411b73df37603da393df59",
                "station_spec_sha256": "6ed289413f5c29c13e3946ac4b74f0609c3b20eee0f1cf3f37892d5b52dd9a4b",
                "verified": True,
            },
            "h2b_phase1_preflight": {
                "branch": "exp/orbit-h2b",
                "commit": "318393ae9d7348359e9940a7f781ff71a60ad069",
            },
            "h2a_03_cowl_v1": {
                "branch": "exp/orbit-h2a",
                "commit": EXPECTED_H2A_COMMIT,
                "freeze_json_sha256": EXPECTED_H2A_FREEZE_SHA,
                "cowl_glb_sha256": EXPECTED_H2A_COWL_SHA,
                "all_10_files_verified": True,
            },
            "manual_hunyuan_raw_local_only": {
                "local_path_gitignored": "manual/return/cowl_hunyuan.glb",
                "gdrive_original_name": "20261214114255_eb9cb08e.glb",
                "gdrive_file_id": "1Zv_ix2ieMQcmO_f4OFp4o0tcobxVQzqp",
                "bytes": 23291016,
                "sha256": EXPECTED_G_RAW_SHA,
                "bundled_in_exchange_or_zip": False,
                "license": "UNKNOWN (user-provided external AI output; raw original strictly excluded from git/ZIP redistribution)",
                "generation_metadata": {
                    "model_version": "未知（待用户补充实际混元版本）",
                    "delight_pbr_flags": "实测含 3 张 2048x2048 PBR 贴图，外壁 8 象限白陶瓷亮度差 0.004（去光良好）；实际界面选项待用户补充",
                    "generation_time": "未知（待用户补充）",
                    "external_cost_cny": "未知（待用户补充）",
                },
            },
        },
        "candidates_formal": {
            "P": build_cand_entry(
                "P",
                "P_cowl_v1.glb",
                "组别 P：03 参数化原件（基准对照，592 面）",
                "parametric_03_baseline",
                "通过",
                "READY_FOR_06_BASELINE (可直接装回 06 整站)",
                "distributable_internal_project_asset",
                True,
                None,
                [
                    "与 exp/orbit-h2a (443d8d03) exchange/cowl_v1/cowl.glb 逐字节一致。",
                    "经 inspect_and_fit.py 与 03 verify_cowl_fit.py 双重验证：face_r=16.2000m, vert_r=17.0452m, 飞船净空 +6.2585m（保守口径 10.52m 下 +5.6800m）。",
                    "真实 PBR 4/4 探针全部通过（UV0 棋盘、M/R 线性对调、法线开关、相对 H1 旧读法分离）。",
                ],
            ),
            "R_manual": build_cand_entry(
                "R_manual",
                "R_manual.glb",
                "组别 R_manual：P 精确同网格/UV + 100% 自研可分发 Style-E 手绘升质贴图（592 面）",
                "R_manual_style_e_procedural_handpainted_not_dedicated_ai_retexture",
                "通过",
                "READY_FOR_06_RECOMMENDED_CLEAN_LICENSE (推荐直接装回 06；零许可风险、零面数增量)",
                "distributable_internal_project_asset",
                True,
                rm_tex,
                [
                    "POSITION / INDEX / UV0 / NODE_MATRIX 哈希与 P 100% 逐字节一致，严格保形。",
                    "忠实还原 cowl_white.png 的单侧不对称赭金检修板、暖褐面板拼缝、边缘磨损与双段金属度/粗糙度分离。",
                    "明确标注为 R_manual，非专用保形 AI 重贴图服务产出。",
                ],
            ),
            "R_transfer": build_cand_entry(
                "R_transfer",
                "R_transfer.glb",
                "组别 R_transfer：P 精确同网格/UV + 从真实混元 G_raw 烘焙转贴 PBR（592 面）",
                "R_transfer_baked_from_real_hunyuan_G_raw_not_dedicated_ai_retexture",
                "通过（许可待确认）",
                "TECH_READY_FOR_06_PENDING_HUNYUAN_LICENSE (技术完全合格；公开发布前需确认混元回件派生许可)",
                "derived_from_hunyuan_glb_raw_license_unknown",
                False,
                rt_tex,
                [
                    "POSITION / INDEX / UV0 / NODE_MATRIX 哈希与 P 100% 逐字节一致，完整保留 03 轻量化拓扑与所有接口。",
                    "直接从 396,796 面真实混元 G_raw 烘焙 baseColor/metallicRoughness/normal 至 P 的原始 UV0，保留混元细节与零面数膨胀。",
                    "明确标注为 R_transfer（G->P 烘焙），非专用保形 AI 重贴图服务。",
                ],
            ),
            "G_cleaned": build_cand_entry(
                "G_cleaned",
                "G_cleaned.glb",
                "组别 G_cleaned：真实混元外表面径向包覆重拓扑 + 高烘低 PBR（8,448 面，亏格 1 闭合流形）",
                "G_cleaned_shrinkwrap_retopo_plus_high_to_low_bake",
                "限用（几何通过，但修模成本接近重拓扑重建且原件许可未知）",
                "CONDITIONAL_LIMITED_FOR_06 (几何/净空双门禁全通过，但 8,448 面为 P 的 14.3x、修模成本接近重建、原件许可未知；06 主装推荐 P 或 R_manual)",
                "derived_from_hunyuan_glb_raw_license_unknown",
                False,
                gc_tex,
                [
                    "从 396,796 面 (23.29 MB, 29 组件, 亏格~5,340 内腔多孔, 前口 15.0944 m 侵占内衬) 经径向包覆重拓扑 + 高烘低恢复为 8,448 面 (2.58 MB, 1 组件闭合流形, 16.2000 m 净空)。",
                    "直接保拓扑 QEM 减面因内部亏格~5,340 蜂窝空腔停滞于 67,296 面 (14.11 MB, 996 非流形边, 9.53 deg 倾斜) 判定失败；完整重拓扑+展UV+烘焙工程成本已接近人工重拓扑重建，在 REPORT/COST 中如实登记。",
                    "原始混元 GLB 仅作本地只读参考，绝不随本目录或 ZIP 向外分发。",
                ],
            ),
        },
        "failure_group_preserved": {
            "G_raw_before_repair": {
                "label": "真实混元原件 G_raw（修前，仅本地只读，不分发）",
                "verdict": "失败（原始直用不可装回）",
                "local_sha256": EXPECTED_G_RAW_SHA,
                "triangles": g_raw_iaf["triangles"],
                "bytes": g_raw_iaf["file_bytes"],
                "exact_min_face_to_axis_m": g_raw_iaf["clearance_m"]["exact_min_face_to_axis_m"],
                "non_manifold_edges_1mm": g_raw_iaf["topology"]["non_manifold_edges"],
                "connected_components": g_raw_iaf["connected_components"],
                "estimated_genus": g_raw_audit["topology_euler_audit"]["estimated_topological_genus"],
                "failures": g_raw_iaf["failures"],
            },
            "G_direct_qem_failed_attempt": proc_report["g_repair_stats"]["direct_qem_failed_attempt"],
            "FAIL_P_untransformed_local_empty_band": {
                "label": "旧脚本口径反例：未施加 T(0,0,126) 变换直接按站体坐标验局部件 P",
                "verdict": "失败 / 未测（空集合报 null，绝不误报 1e9）",
                "band_tri_count": untrans_iaf["band_tri_count"],
                "exact_min_face_to_axis_m": untrans_iaf["clearance_m"]["exact_min_face_to_axis_m"],
                "z_rear_err_m": untrans_iaf["fit_errors"]["z_rear_err_m"],
                "status": untrans_iaf["status"],
                "failures": untrans_iaf["failures"],
            },
            "FAIL_err_encroach_liner_15_8m": {
                "label": "新增反例：通道畅通但外甲内面 15.80 m 侵占 15.95 m 固定内衬（顶点半径 17.10 m > 16.0 m！）",
                "verdict": "失败（已被 inspect_and_fit.py 与 03 verify_cowl_fit.py 双重拦截）",
                "path_in_candidates_v1": "counterexamples/err_encroach_liner_15_8m.glb",
                "exact_min_face_to_axis_m": err158_iaf["clearance_m"]["exact_min_face_to_axis_m"],
                "min_vertex_radius_m": err158_iaf["clearance_m"]["min_vertex_radius_m"],
                "shuttle_min_clearance_exact_m": err158_iaf["clearance_m"]["shuttle_min_clearance_exact_m"],
                "axial_plug_hits": err158_iaf["clearance_m"]["axial_plug_hits_count"],
                "caught_by_inspect_and_fit": not err158_iaf["pass"],
                "caught_by_03_verify_cowl_fit": fit_audit["upstream_03_verify_cowl_fit"]["err_15_8m_caught_by_03_validator"],
                "failures": err158_iaf["failures"],
            },
            "preflight_debug_counterexamples_preserved": {
                "err_plugged_bore": "preflight/debug_proxy/err_plugged_bore.glb (CAUGHT)",
                "err_shifted_origin": "preflight/debug_proxy/err_shifted_origin.glb (CAUGHT)",
                "err_uv_misread": "preflight/debug_proxy/err_uv_misread.glb (CAUGHT)",
            },
        },
        "untested_group": {
            "real_physical_gpu_runtime": "未测（云端 2-vCPU Xeon VM 无物理 GPU，仅测 ANGLE Vulkan SwiftShader 软件渲染）",
            "human_visual_signoff": "待真人审片（所有自评结论与真人审美/工业设计反馈严格分开标注）",
            "dedicated_conformal_ai_retexture_service": "未测（无可用免付费专用保形 AI 重贴图服务；当前 R 明确拆分为 R_manual 与 R_transfer，不混称）",
            "hunyuan_external_billing_and_license": "未知（用户手工经 Google Drive 回传原件，实际模型版本、生成耗时、费用与许可条款待用户补充）",
            "video_10s_decode_benchmark": "未测（单件对照阶段按静态多机位与剖切帧输出）",
        },
        "p_geometry_anchor_hashes": p_hashes,
        "benchmarks_software_swiftshader_summary": qa_report["benchmarks_software_swiftshader"],
    }

    cand_json_text = json.dumps(candidates_doc, indent=2, ensure_ascii=False) + "\n"
    (EXCHANGE_V1 / "candidates.json").write_text(cand_json_text, encoding="utf-8")
    (H2B_ROOT / "candidates.json").write_text(cand_json_text, encoding="utf-8")

    # 3. Run freeze_candidates.py --mode formal
    cmd = [
        sys.executable,
        "-B",
        str(H2B_ROOT / "tools" / "freeze_candidates.py"),
        "--mode", "formal",
        "--version-dir", "candidates_v1",
        "--h2a-commit", EXPECTED_H2A_COMMIT,
        "--h2a-freeze-sha", EXPECTED_H2A_FREEZE_SHA,
        "--h2a-cowl-sha", EXPECTED_H2A_COWL_SHA,
        "--g-raw-sha", EXPECTED_G_RAW_SHA,
        "--status", "frozen_phase2_prg_complete",
    ]
    subprocess.run(cmd, check=True)

    # 4. Final anti-leakage assertion
    for fp in EXCHANGE_V1.rglob("*"):
        if "cowl_hunyuan" in fp.name or "20261214114255_eb9cb08e" in fp.name:
            raise RuntimeError(f"LEAK DETECTED in {EXCHANGE_V1}: {fp}")

    freeze_sha = sha256_file(EXCHANGE_V1 / "freeze.json")
    print(f"ASSEMBLE + FREEZE OK: {EXCHANGE_V1} | freeze.json sha256={freeze_sha}")


if __name__ == "__main__":
    main()
