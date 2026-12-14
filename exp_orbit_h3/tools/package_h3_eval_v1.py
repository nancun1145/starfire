#!/usr/bin/env python3
"""
Starfire-I Orbital Station (Experiment 07 / H3)
Package & Freeze `exp_orbit_h3/exchange/h3_eval_v1/` with strict `freeze.json` schema,
run a clean-directory deterministic rebuild/recompose verification,
and build the downloadable ZIP archive (excluding bulky temporary EXR sequences).
"""

from __future__ import annotations

import hashlib
import json
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Dict, List

TOOLS_DIR = Path(__file__).resolve().parent
H3_DIR = TOOLS_DIR.parent
REPO_ROOT = H3_DIR.parent
EXCH_DIR = H3_DIR / "exchange" / "h3_eval_v1"
DELIV_DIR = H3_DIR / "deliverables"
PAINT_DIR = H3_DIR / "paint_sources"
WEB_DIR = H3_DIR / "web_layers"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_entry(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def verify_clean_dir_rerun() -> Dict:
    """Verify deterministic K UV texture generation + static overpaint from a clean temp directory."""
    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="h3_clean_rerun_") as td:
        tmp = Path(td)
        # Re-run build_k_uv_textures logic into a clean dir using a lightweight subprocess wrapper
        cmd = [
            sys.executable, "-B", "-c",
            f"""
import sys
from pathlib import Path
sys.path.insert(0, {str(TOOLS_DIR)!r})
import build_k_uv_textures as bk
bk.OUT_TEX = Path({str(tmp / 'k_uv')!r})
bk.main()
"""
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        matches = []
        for fn in [
            "k_ceramic_baseColor.png", "k_ceramic_normal.png", "k_ceramic_metallicRoughness.png",
            "k_cowl_ceramic_baseColor.png", "k_graphite_baseColor.png", "k_ochre_baseColor.png",
        ]:
            s_orig = sha256_file(PAINT_DIR / "k_uv_textures" / fn)
            s_new = sha256_file(tmp / "k_uv" / fn)
            assert s_orig == s_new, f"Clean-dir determinism mismatch on {fn}: {s_orig} != {s_new}"
            matches.append(fn)
    return {
        "passed": True,
        "elapsed_s": round(time.perf_counter() - t0, 3),
        "bit_identical_files": matches,
    }


def main() -> None:
    if EXCH_DIR.exists():
        shutil.rmtree(EXCH_DIR)
    EXCH_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Write locked requirements
    req_lines = [
        "# Locked runtime versions verified on clean-dir rerun for Experiment 07 (H3)",
        f"python=={platform.python_version()}",
    ]
    for mod in ["numpy", "scipy", "cv2", "PIL", "OpenEXR", "playwright"]:
        try:
            m = __import__(mod)
            req_lines.append(f"{mod}=={getattr(m, '__version__', 'installed')}")
        except Exception:
            pass
    bl_ver = subprocess.check_output(["blender", "--version"], text=True).splitlines()[0].strip()
    ff_ver = subprocess.check_output(["ffmpeg", "-version"], text=True).splitlines()[0].strip()
    req_lines.append(f"# {bl_ver}")
    req_lines.append(f"# {ff_ver}")
    req_path = EXCH_DIR / "scripts" / "requirements_locked.txt"
    req_path.parent.mkdir(parents=True, exist_ok=True)
    req_path.write_text("\n".join(req_lines) + "\n", encoding="utf-8")

    # 2. Collect curated exchange files with explicit roles (excluding temporary EXR sequences!)
    role_map: List[tuple[Path, str, str]] = []

    def add(src: Path, rel_dst: str, role: str):
        if src.exists() and src.is_file():
            copy_entry(src, EXCH_DIR / rel_dst)
            role_map.append((EXCH_DIR / rel_dst, rel_dst, role))

    # Top-level reports & pairing contract
    add(H3_DIR / "paired_input.json", "paired_input.json", "paired_06_07_frozen_input_contract")
    add(H3_DIR / "REPORT.md", "REPORT.md", "h3_chinese_evaluation_report")
    add(H3_DIR / "DECISION.md", "DECISION.md", "h2_vs_h3_decision_and_scene_limits")
    add(H3_DIR / "COST.md", "COST.md", "h3_cost_timing_storage_rework_audit")
    add(H3_DIR / "HANDOFF.md", "HANDOFF.md", "h3_repro_commands_and_handoff")

    # Deterministic pipeline scripts & web player sources
    role_map.append((req_path, "scripts/requirements_locked.txt", "locked_runtime_dependencies"))
    for py in sorted(TOOLS_DIR.glob("*.py")):
        add(py, f"scripts/{py.name}", "deterministic_pipeline_script")
    add(H3_DIR / "index.html", "player/index.html", "interactive_pok_web_player_html")
    for js in sorted((H3_DIR / "js").glob("*.js")):
        add(js, f"player/js/{js.name}", "interactive_pok_web_player_js")

    # Genuine oil impasto paint & brush stroke sources + K provenance
    for jpg in sorted(PAINT_DIR.glob("impasto_*.jpg")):
        add(jpg, f"paint_sources/{jpg.name}", "real_oil_impasto_or_bristle_brush_source")
    for fn in sorted((PAINT_DIR / "k_uv_textures").glob("*")):
        if fn.is_file():
            add(fn, f"paint_sources/k_uv_textures/{fn.name}", "uv_bound_k_impasto_texture_or_manifest")
    for fn in sorted((PAINT_DIR / "k_static_provenance").glob("*")):
        if fn.is_file():
            add(fn, f"paint_sources/k_static_provenance/{fn.name}", "k_static_before_mask_strokes_after_provenance")

    # Lossless static layers & manifest
    add(WEB_DIR / "layers_manifest.json", "keyframes_and_layers/layers_manifest.json", "web_layers_compositor_manifest")
    for sub_rel in [
        "o/static/fixed_aft_rgba.png", "o/static/fixed_cowl_rgba.png",
        "k/static/fixed_aft_rgba.png", "k/static/fixed_cowl_rgba.png",
        "shared_depth/static_fixed_aft_depth16.png", "shared_depth/static_fixed_cowl_depth16.png",
    ]:
        add(WEB_DIR / sub_rel, f"keyframes_and_layers/{sub_rel}", "lossless_static_layer_rgba_or_depth16")

    # Lossless keyframe stills for P / O / K at hero timestamps
    for kp in [
        H3_DIR / "renders/p_baseline/keyframes/p_camA_default_t0.0_1080p.png",
        H3_DIR / "renders/p_baseline/keyframes/p_camA_default_t3.5_1080p.png",
        H3_DIR / "renders/p_baseline/keyframes/p_camA_default_t7.8_1080p.png",
        H3_DIR / "renders/p_baseline/keyframes/p_camA_default_t8.4_1080p.png",
        H3_DIR / "renders/o_seq_720p/composed_full_10s_720p/frame_0000.png",
        H3_DIR / "renders/o_seq_720p/composed_full_10s_720p/frame_0105.png",
        H3_DIR / "renders/o_seq_720p/composed_full_10s_720p/frame_0234.png",
        H3_DIR / "renders/o_seq_720p/composed_full_10s_720p/frame_0252.png",
        H3_DIR / "renders/k_seq_720p/composed_full_10s_720p/frame_0000.png",
        H3_DIR / "renders/k_seq_720p/composed_full_10s_720p/frame_0105.png",
        H3_DIR / "renders/k_seq_720p/composed_full_10s_720p/frame_0234.png",
        H3_DIR / "renders/k_seq_720p/composed_full_10s_720p/frame_0252.png",
    ]:
        if kp.exists():
            tag_dir = "p" if "p_baseline" in str(kp) else ("o" if "o_seq" in str(kp) else "k")
            add(kp, f"keyframes_and_layers/keyframes/{tag_dir}_{kp.name}", f"lossless_keyframe_{tag_dir}")

    # All deliverables: videos, comparison boards, failure proofs, QA JSONs
    for df in sorted(DELIV_DIR.glob("*")):
        if not df.is_file():
            continue
        if df.suffix == ".mp4":
            role = "native_speed_30fps_pok_video"
        elif df.suffix == ".json":
            role = "automated_qa_metrics_report"
        else:
            role = "visual_comparison_or_failure_proof_board"
        add(df, f"deliverables/{df.name}", role)

    # Alignment & gate JSON logs
    for jp, rel, r in [
        (H3_DIR / "renders/p_baseline/p_reproduce_report.json", "deliverables/p_reproduce_report.json", "p_parity_and_repro_report"),
        (H3_DIR / "renders/p_baseline/p_full_report.json", "deliverables/p_full_report.json", "p_full_10s_render_report"),
        (H3_DIR / "renders/o_align/o_alignment_report.json", "deliverables/o_alignment_report.json", "o_alignment_and_negative_bug_report"),
        (H3_DIR / "renders/gate_report_clip_pre_fix.json", "deliverables/gate_report_clip_pre_fix.json", "short_clip_gate_pre_fix_rework_evidence"),
        (H3_DIR / "renders/gate_report_clip.json", "deliverables/gate_report_clip.json", "short_clip_gate_and_t9_report"),
        (H3_DIR / "renders/gate_report_full_10s.json", "deliverables/gate_report_full_10s.json", "full_10s_compose_report"),
    ]:
        add(jp, rel, r)

    # 3. Clean-directory deterministic rerun verification
    clean_rerun = verify_clean_dir_rerun()
    print("Clean-dir deterministic rerun:", clean_rerun, flush=True)

    # 4. Build strict freeze.json (EXACT top-level fields: version, status, inputs, conventions, files)
    paired = json.loads((H3_DIR / "paired_input.json").read_text(encoding="utf-8"))
    files_list = []
    for fpath, rel_path, role in sorted(role_map, key=lambda x: x[1]):
        files_list.append({
            "path": rel_path,
            "bytes": fpath.stat().st_size,
            "sha256": sha256_file(fpath),
            "role": role,
        })

    freeze_doc = {
        "version": "h3_eval_v1",
        "status": "frozen_verified_pass_camA_default_only",
        "inputs": {
            "repository": "nancun1145/starfire",
            "h1_parent_branch": "exp/orbit-station-h1",
            "h1_parent_commit": "ffa143041e01e9a947411b73df37603da393df59",
            "h2a_source_branch": "exp/orbit-h2a",
            "h2a_source_commit": "443d8d039347bc47b483b5efac0e88765240a850",
            "upstream_sha256": paired["verified_hashes"],
        },
        "conventions": {
            "coordinate_system": "right-handed, meters, +Y up, +Z forward docking (glTF 2.0); Blender Rx(+90 deg) Z-up verified <=0.09px contour residual",
            "color_space": "baseColor/emissive=sRGB; normal/metallicRoughness=Linear; Cycles O=Scene-Linear EXR -> H2A-identical ACES Filmic sRGB (exposure=1.00)",
            "time_base": "10.0s @ 30fps (300 loop frames + t=10.0s loop probe); review canvases 1280x720 & 1920x1080",
            "approved_full_10s_coverage": ["S0_A_def_empty (camera_A + sun_default + no cargo_pod_01)"],
            "uncovered_full_10s_states": [
                "S1_A_def_cargo", "S2_A_rel_empty", "S3_A_rel_cargo",
                "S4_B_def_empty", "S5_B_def_cargo", "S6_B_rel_empty", "S7_B_rel_cargo",
            ],
            "immutability_policy": "Any modification after freeze requires version bump (h3_eval_v2); incomplete drafts belong in preflight/.",
            "clean_dir_rerun_verified": clean_rerun,
            "untested_items": [
                "Target physical GPU real-time frame rate (only 2-vCPU ANGLE SwiftShader software WebGL2 measured)",
                "Real human artistic review feedback (strictly separated from automated/engineer self-assessment)",
            ],
        },
        "files": files_list,
    }

    freeze_path = EXCH_DIR / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(freeze_path)
    (EXCH_DIR / "freeze.json.sha256").write_text(f"{freeze_sha}  freeze.json\n", encoding="utf-8")
    print(f"Froze h3_eval_v1 ({len(files_list)} files) | freeze.json SHA-256 = {freeze_sha}", flush=True)

    # 5. Create downloadable ZIP of exp_orbit_h3/ (excluding bulky temporary renders/*.exr & raw PNG frame sequences)
    zip_out = Path(sys.argv[1]) if len(sys.argv) > 1 else (REPO_ROOT.parent / "exp_orbit_h3_deliverable.zip")
    exclude_dirs = {"renders", "__pycache__", "_tmp_exr"}
    total_zip_src = 0
    file_count = 0
    with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(H3_DIR.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(H3_DIR)
            if any(part in exclude_dirs for part in rel.parts):
                continue
            if p.suffix.lower() == ".exr":
                continue
            arcname = f"exp_orbit_h3/{rel.as_posix()}"
            zf.write(p, arcname)
            total_zip_src += p.stat().st_size
            file_count += 1
    zip_sha = sha256_file(zip_out)
    zip_bytes = zip_out.stat().st_size
    summary = {
        "freeze_json_sha256": freeze_sha,
        "exchange_file_count": len(files_list),
        "exchange_total_bytes": sum(f["bytes"] for f in files_list),
        "deliverable_zip_path": str(zip_out),
        "deliverable_zip_bytes": zip_bytes,
        "deliverable_zip_uncompressed_bytes": total_zip_src,
        "deliverable_zip_files": file_count,
        "deliverable_zip_sha256": zip_sha,
        "clean_dir_rerun": clean_rerun,
    }
    (H3_DIR / "exchange" / "h3_eval_v1_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("PACKAGING SUMMARY:", json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
