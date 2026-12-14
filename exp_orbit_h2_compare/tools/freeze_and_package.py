#!/usr/bin/env python3
"""
Starfire 06 H2 Compare — Formal Exchange Freeze (`exchange/h2_eval_v1/`) & ZIP Packager.

Strictly enforces distribution policy:
  - Copies ONLY clean-license deliverables, rendered comparison boards/frames/masks/videos,
    reports, paired_input.json, DECISION.md, fallback_to_P_config.json, and standalone
    review_page.html into `exchange/h2_eval_v1/`.
  - NEVER copies unknown-license Hunyuan models or textures (`R_transfer.glb`, `G_cleaned.glb`,
    `r_transfer_textures/`, `g_cleaned_textures/`).
  - Generates `exchange/h2_eval_v1/freeze.json` with exact schema:
      version, status, inputs, conventions, files: [{path, bytes, sha256, role}]
    excluding itself, plus `freeze.json.sha256`.
  - Packages `/home/antigravity/exp_orbit_h2_compare.zip` and verifies `testzip() == None`.
"""

import hashlib
import json
import shutil
import zipfile
from pathlib import Path

COMPARE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = COMPARE_ROOT.parent
EXCHANGE_DIR = COMPARE_ROOT / "exchange" / "h2_eval_v1"
OUT_ZIP = REPO_ROOT.parent / "exp_orbit_h2_compare.zip"

# Also import review HTML generator to write self-contained review_page.html inside exchange/h2_eval_v1/
import sys
sys.path.insert(0, str(COMPARE_ROOT / "tools"))
from build_review_and_boards import generate_review_html


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def infer_role(rel: str) -> str:
    p = rel.replace("\\", "/")
    if p == "paired_input.json":
        return "paired_06_07_input_contract"
    if p == "DECISION.md":
        return "realtime_route_and_cowl_decision"
    if p == "fallback_to_P_config.json":
        return "one_switch_fallback_to_P_config"
    if p == "review_page.html":
        return "standalone_same_frame_review_page"
    if p.startswith("reports/"):
        return "verified_json_audit_or_benchmark_report"
    if p.startswith("media/videos/"):
        return "unlabeled_10s_720p_30fps_comparison_video"
    if p.startswith("media/masks/"):
        return "depth_tested_cowl_visibility_mask_png"
    if "board_" in p:
        return "visual_comparison_contact_board_png"
    if "ce_" in p or "h1_defect_" in p or "worst_" in p:
        return "worst_frame_or_failure_counterexample_png"
    if p.startswith("media/renders/"):
        return "same_frame_comparison_render_png"
    return "supporting_exchange_artifact"


def populate_exchange():
    if EXCHANGE_DIR.exists():
        shutil.rmtree(EXCHANGE_DIR)
    (EXCHANGE_DIR / "media" / "renders").mkdir(parents=True, exist_ok=True)
    (EXCHANGE_DIR / "media" / "masks").mkdir(parents=True, exist_ok=True)
    (EXCHANGE_DIR / "media" / "videos").mkdir(parents=True, exist_ok=True)
    (EXCHANGE_DIR / "reports").mkdir(parents=True, exist_ok=True)

    # 1. Core decision & pairing artifacts
    shutil.copy2(COMPARE_ROOT / "paired_input.json", EXCHANGE_DIR / "paired_input.json")
    shutil.copy2(COMPARE_ROOT / "DECISION.md", EXCHANGE_DIR / "DECISION.md")

    # 2. Explicit 1-switch fallback-to-P runtime config
    fallback_cfg = {
        "schema_version": "1.0.0",
        "purpose": "Guaranteed zero-risk fallback to frozen 03 P (cowl_v1) baseline",
        "launch_url_relative": "../../web/index.html?candidate=P&shader=f3&cam=camera_A&sun=sun_default",
        "fallback_candidate": "P",
        "cowl_glb_source": "exp/orbit-h2a @ 443d8d039347bc47b483b5efac0e88765240a850 -> exp_orbit_h2a/exchange/cowl_v1/cowl.glb",
        "cowl_glb_sha256": "af4f6fc204e9a0fdd6b6dac0f7602fa11288a4d5090876bb40fa76c5f578b9b3",
        "recommended_clean_upgrade": {
            "candidate": "R_manual",
            "source": "exp/orbit-h2b @ fe8a59e480ac133b9f795b15b197887a2cad8368 -> exp_orbit_h2b/exchange/candidates_v1/r_manual_textures/",
            "glb_sha256": "0fd5dfeedd0ac865119105fca3d889914c197cf1caffccb45a8f385365eb6678",
            "same_mesh_as_P": True,
            "revert_action": "Set cowlCandidate='P' or launch with ?candidate=P (0 mesh reload, <1 frame swap)",
        },
        "excluded_internal_only_assets": [
            "R_transfer.glb and r_transfer_textures/* (Hunyuan-derived, unknown redistribution license)",
            "G_cleaned.glb and g_cleaned_textures/* (Hunyuan-derived, unknown redistribution license)",
        ],
    }
    (EXCHANGE_DIR / "fallback_to_P_config.json").write_text(json.dumps(fallback_cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # 3. Verified JSON reports
    for jf in ("mounted_geometry_audit.json", "compare_qa_report.json", "benchmark_report.json"):
        src = COMPARE_ROOT / "deliverables" / jf
        if src.exists():
            shutil.copy2(src, EXCHANGE_DIR / "reports" / jf)
    vm = COMPARE_ROOT / "deliverables" / "videos" / "videos_manifest.json"
    if vm.exists():
        shutil.copy2(vm, EXCHANGE_DIR / "reports" / "videos_manifest.json")

    # 4. Copy renders referenced by review_page.html (boards + interactive wipe frames + worst/CE frames)
    renders_src = COMPARE_ROOT / "deliverables" / "renders"
    keep_renders = [
        "board_01_h1_concept_P.png",
        "board_02_f1_vs_f3_ablation.png",
        "board_03_pbr_probes_and_replace.png",
        "board_04_prg_clay_and_materials.png",
        "board_05_8state_matrix_P.png",
        "board_06_shuttle_docking_and_masks.png",
        "board_07_worst_and_counterexamples.png",
        "ref_concept_art_hero.png",
        "h1_camA_default_t0_1080p.png",
        "h1_defect_camB_plates_relight.png",
        "layer_fixed_camB_rel_t35.png",
        "ce_01_camB_wrong_light.png",
        "ce_02_cowl_double_translate.png",
        "ce_03_ochre_static_freeze.png",
        "worst_occluded_P_camA_720p.png",
        "clay_P_cowl_hero.png",
        "clay_G_cleaned_cowl_hero.png",
    ]
    for c in ("P", "R_manual", "R_transfer", "G_cleaned"):
        keep_renders.extend([
            f"cand_{c}_camA_def_t0_1080p.png",
            f"cand_{c}_camA_rel_t0_1080p.png",
            f"cand_{c}_cowl_hero_rel_720p.png",
            f"cand_{c}_cowl_hero_def_720p.png",
            f"cand_{c}_cowl_rear_rel_720p.png",
        ])
    for name in keep_renders:
        sp = renders_src / name
        if sp.exists():
            shutil.copy2(sp, EXCHANGE_DIR / "media" / "renders" / name)

    # 5. Copy part masks
    for mp in sorted((COMPARE_ROOT / "deliverables" / "masks").glob("*.png")):
        shutil.copy2(mp, EXCHANGE_DIR / "media" / "masks" / mp.name)

    # 6. Copy unlabeled clean 10s videos (H1, P, R_manual)
    for vp in sorted((COMPARE_ROOT / "deliverables" / "videos").glob("*.mp4")):
        shutil.copy2(vp, EXCHANGE_DIR / "media" / "videos" / vp.name)

    # 7. Standalone self-contained review_page.html referencing pure relative ./media/*
    qa = json.loads((COMPARE_ROOT / "deliverables" / "compare_qa_report.json").read_text(encoding="utf-8"))
    generate_review_html(EXCHANGE_DIR / "review_page.html", "./media", qa)

    # 8. Build freeze.json (excluding itself & .sha256)
    entries = []
    for fp in sorted(EXCHANGE_DIR.rglob("*")):
        if not fp.is_file() or fp.name in ("freeze.json", "freeze.json.sha256"):
            continue
        rel = fp.relative_to(EXCHANGE_DIR).as_posix()
        entries.append({
            "path": rel,
            "bytes": fp.stat().st_size,
            "sha256": sha256_file(fp),
            "role": infer_role(rel),
        })

    freeze = {
        "version": "h2_eval_v1",
        "status": "frozen_verified_pass_real_gpu_untested",
        "inputs": {
            "h1_baseline_commit": "ffa143041e01e9a947411b73df37603da393df59",
            "h1_station_spec_sha256": "6ed289413f5c29c13e3946ac4b74f0609c3b20eee0f1cf3f37892d5b52dd9a4b",
            "h2a_03_commit": "443d8d039347bc47b483b5efac0e88765240a850",
            "h2a_station_v1_freeze_sha256": "c1dc5880db964c17e4d398329b90a51412e6893952f9fbfd0e3c9034f780d382",
            "h2a_cowl_v1_freeze_sha256": "6ea252907e514a5f05ca0e9c7557e25bbc7b36322a757868168fe39400971397",
            "h2a_cowl_glb_sha256": "af4f6fc204e9a0fdd6b6dac0f7602fa11288a4d5090876bb40fa76c5f578b9b3",
            "h2b_04_commit": "fe8a59e480ac133b9f795b15b197887a2cad8368",
            "h2b_candidates_v1_freeze_sha256": "71a710c3ff7a3852ba3b49d9cac7ef49fca1a15294a03a419525415b1046f64e",
            "f_ship_npr_commit": "feb35f8dfa5db649a8402b25a6bc08c353e6e18b",
            "external_07_input": "NOT_PRESENT_IN_REPO_YET",
        },
        "conventions": {
            "coordinate_system": "right-handed, meters, +Y up, +Z forward docking; cowl local z=[0,32] mounted ONCE via T(0,0,+126) -> station z=[126,158]",
            "color_space": "baseColor/emissive decoded sRGB->linear (IEC 61966-2-1); metallicRoughness (R=AO,G=Rough,B=Metal) & normalMap strictly linear; ACES -> sRGB",
            "camera_and_lighting": "H1 station_spec.json Camera A/B (vfov=37.8 deg), world-space sun_default & sun_relight_stress, locked exposure 1.00 (1.12 fixedOnly)",
            "time_convention": "10.0 s deterministic PCHIP loop @ 30 fps (300 frames, t=10.0s exact wrap probe)",
            "distribution_policy": "ONLY clean-license deliverables and comparison renders/videos included; unknown-license Hunyuan models/textures (R_transfer.glb, G_cleaned.glb, *_textures) are strictly EXCLUDED from exchange/h2_eval_v1/ and public ZIP",
        },
        "files": entries,
    }
    freeze_path = EXCHANGE_DIR / "freeze.json"
    freeze_path.write_text(json.dumps(freeze, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    f_sha = sha256_file(freeze_path)
    (EXCHANGE_DIR / "freeze.json.sha256").write_text(f"{f_sha}  freeze.json\n", encoding="utf-8")
    print(f"FROZEN {freeze_path} ({len(entries)} files), SHA-256 = {f_sha}")
    return f_sha


def package_zip():
    files = []
    for fp in sorted(COMPARE_ROOT.rglob("*")):
        if not fp.is_file():
            continue
        rel = fp.relative_to(COMPARE_ROOT)
        parts = rel.parts
        if "__pycache__" in parts or ".pinned_inputs" in parts or fp.name.endswith(".pyc"):
            continue
        # Defensive guard: never accidentally include any .glb or Hunyuan raw files
        if fp.suffix.lower() == ".glb":
            raise RuntimeError(f"Unexpected GLB inside exp_orbit_h2_compare/: {fp}")
        files.append(fp)

    with zipfile.ZipFile(OUT_ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for fp in files:
            arc = Path("exp_orbit_h2_compare") / fp.relative_to(COMPARE_ROOT)
            zf.write(fp, arc.as_posix())

    with zipfile.ZipFile(OUT_ZIP, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise RuntimeError(f"Corrupt ZIP entry: {bad}")
        count = len(zf.namelist())
    z_sha = sha256_file(OUT_ZIP)
    print(f"ZIP OK: {OUT_ZIP} ({count} files, {OUT_ZIP.stat().st_size:,} B, sha256={z_sha})")
    return z_sha


def main():
    populate_exchange()
    package_zip()


if __name__ == "__main__":
    main()
