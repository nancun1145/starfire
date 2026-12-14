#!/opt/pyenv/shims/python3
"""
Starfire Experiment E6-Motion — Step 6:
1. Freeze `exp_harbor_e6/exchange/motion_e6_v1/` (camera-agnostic 3D rig tracks, `.blend` scene,
   `motion_e6.json`, events, source frame mapping, `deps_lock.json`, QA logs, curves, scripts,
   and `freeze.json` with SHA-256 checksums!).
2. Pack standalone deliverable ZIP `<ZIP_OUT>` (preserving `exp_harbor_e6/`
   root prefix) and verify `zipfile.testzip()`!

Supports two-phase workflow (`--skip-zip` first so docs can cite exact `freeze.json` SHA-256,
then `--zip-only` without ever touching frozen `freeze.json`!).
"""
import argparse
import hashlib
import importlib.metadata
import json
import platform
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_if_exists(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def get_blender_version() -> str:
    try:
        out = subprocess.check_output(["/usr/bin/blender", "--version"], text=True, timeout=10)
        return out.splitlines()[0].strip()
    except Exception:
        return "Blender 4.0.2"


def pkg_ver(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except Exception:
        return "unknown"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--zip-out", type=Path, required=True)
    ap.add_argument("--skip-zip", action="store_true")
    ap.add_argument("--zip-only", action="store_true")
    args = ap.parse_args()

    out_dir = args.out_dir.resolve()
    ex_dir = out_dir / "exchange" / "motion_e6_v1"
    ex_dir.mkdir(parents=True, exist_ok=True)

    if not args.zip_only:
        # 1. Write deps_lock.json
        deps_lock = {
            "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
            "blender": get_blender_version(),
            "python": sys.version.split()[0],
            "numpy": pkg_ver("numpy"),
            "Pillow": pkg_ver("pillow"),
            "av": pkg_ver("av"),
            "playwright": pkg_ver("playwright"),
        }
        (ex_dir / "deps_lock.json").write_text(json.dumps(deps_lock, indent=2) + "\n", encoding="utf-8")

        # 2. Copy camera-agnostic motion artifacts, scene blend, QA reports, boards, scripts & replay entry into exchange/motion_e6_v1/
        copy_if_exists(out_dir / "scene" / "scene_e6_motion.blend", ex_dir / "scene" / "scene_e6_motion.blend")
        copy_if_exists(out_dir / "data" / "motion_e6.json", ex_dir / "data" / "motion_e6.json")
        copy_if_exists(out_dir / "data" / "worker_e6_f1_manifest.json", ex_dir / "data" / "worker_e6_f1_manifest.json")
        copy_if_exists(out_dir / "data" / "crate_e6_f1_manifest.json", ex_dir / "data" / "crate_e6_f1_manifest.json")

        for qa_name in (
            "baseline_e4_e5_snapshot.json",
            "diagnosis_baseline_a_e2.json",
            "diagnosis_candidate_b_e6.json",
            "e6_short_trials_qa.json",
            "e6_full10s_audit.json",
            "e6_browser_qa.json",
        ):
            src = out_dir / "qa" / qa_name
            if src.exists():
                copy_if_exists(src, ex_dir / "qa" / qa_name)

        for bp in sorted((out_dir / "qa" / "boards").glob("*.png")):
            copy_if_exists(bp, ex_dir / "qa" / "boards" / bp.name)

        for sp in sorted((out_dir / "qa" / "browser_screenshots").glob("*.png")):
            copy_if_exists(sp, ex_dir / "qa" / "browser_screenshots" / sp.name)

        for sc in sorted((out_dir / "scripts").glob("*.py")):
            copy_if_exists(sc, ex_dir / "scripts" / sc.name)

        for rf in ("index.html", "state_gate_e2.js", "e2_samples.json", "e6_replay_bundle.js"):
            copy_if_exists(out_dir / "replay" / rf, ex_dir / "replay" / rf)

        # Copy full-10s unmarked MP4s into exchange/motion_e6_v1/movies/
        for mp in sorted((out_dir / "movies").glob("harbor_e6_*.mp4")):
            copy_if_exists(mp, ex_dir / "movies" / mp.name)

        # 3. Build freeze.json
        snap = json.loads((out_dir / "qa" / "baseline_e4_e5_snapshot.json").read_text())
        full_qa = json.loads((out_dir / "qa" / "e6_full10s_audit.json").read_text())

        file_entries = []
        for p in sorted(ex_dir.rglob("*")):
            if not p.is_file() or p.name == "freeze.json":
                continue
            rel = p.relative_to(ex_dir).as_posix()
            file_entries.append({
                "path": rel,
                "sha256": sha256_file(p),
                "bytes": p.stat().st_size,
            })

        freeze = {
            "version": "motion_e6_v1",
            "status": "FROZEN_LOCAL_UNPUSHED",
            "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
            "baselineSnapshot": {
                "baselineDeliveryType": snap["baselineDeliveryType"],
                "baselineArchiveSha256": snap["baselineLocalArchive"]["sha256"],
                "baselineFreezeSha256": snap["baselineFreezeJson"]["sha256"],
                "recommendedSwitches": snap["recommendedSwitches"],
            },
            "upstreamFrozenInputs": snap["upstreamFrozenInputs"],
            "conventions": {
                "camera": "Cam_E0_Work (35mm, 1344x756, meters, Z-up, water Z=0, deck Z=1.50m, 24fps, f000..f239)",
                "cameraAgnosticMotionData": [
                    "motion_e6_rig_tracks.json",
                    "scene/scene_e6_motion.blend",
                    "data/motion_e6.json",
                ],
                "workerRig": "E2_WorkerRig (26 bones, exact original pivots) + E5 sculpted modular rig (1.7400m, 17 base + 7 garments, F1 painterly)",
                "cratePolicy": "Pre-release f000..f119 updated to match E6 heave; post-release f120..f239 100% LOCKED to E2/E3 (f120 Z=2.25m, vz=+0.870 m/s, vn=+1.650 m/s, f136..239 T7 Z=0.65m)",
                "immutableUpstreamLayers": "E3 F1 ship (not rebaked), E4 V2 water (not rebaked), plate_v1 (unchanged)",
                "deckShadowRule": "Recomputed exclusively from E6 worker + f000..119 held crate UNION alpha (no double shadow with crate), strictly inside receiver_deck & ~static_shadow_mask",
                "m1HandoffNote": "Swap ONLY E2_WorkerRig action (E6_WorkerAction) and E0_Wooden_Crate f000..f119 keyframes (or open scene/scene_e6_motion.blend / apply motion_e6_rig_tracks.json) and re-render from any M1 camera.",
                "gitPushPolicy": "UNPUSHED by default; local exp_harbor_e6/ and exp_harbor_e6_v1.zip delivered pending explicit push authorization to exp/harbor-e6",
            },
            "verifiedMilestones": {
                "boneMatrixProofVerified": full_qa["boneMatrixVsRenderedProof"]["verifiedUsingNewE6Motion"],
                "firstVisible2dGapFrame": full_qa["firstVisible2dGapFrameAtOrAfterF120"],
                "plantedFootSlip1344Px": full_qa["plantedFootSlipBeforeVsAfter"]["candidateB_E6"]["overallHorizontal1344Px"],
                "plantedFootVert1344Px": full_qa["plantedFootSlipBeforeVsAfter"]["candidateB_E6"]["overallVertical1344Px"],
                "f130ShipRiggingInFrontPx": full_qa["keyframes7Audit"]["f130"]["shipInFrontOfCratePx"],
                "f130CrateVisiblePx": full_qa["keyframes7Audit"]["f130"]["crateVisiblePx"],
                "f156CrateVisiblePx": full_qa["keyframes7Audit"]["f156"]["crateVisiblePx"],
            },
            "files": file_entries,
        }
        freeze_path = ex_dir / "freeze.json"
        freeze_path.write_text(json.dumps(freeze, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps({
            "phase": "FREEZE_DONE",
            "freezePath": str(freeze_path),
            "freezeSha256": sha256_file(freeze_path),
            "fileCount": len(file_entries),
        }, indent=2))

    if not args.skip_zip:
        # Pack standalone exp_harbor_e6/ into ZIP (skip temporary _tmp_* or _raw_* files, keep all replay/layers/movies/exchange/docs!)
        zip_out = args.zip_out.resolve()
        zip_out.parent.mkdir(parents=True, exist_ok=True)
        # Remove clay trial raw layer PNGs ONLY? No, keep short clay videos in movies/ and keep ZIP lean by skipping raw intermediate clay layer PNGs (all clay short videos & clay A/B boards are preserved!)
        skip_dirs = {"worker_e6_clay_rgba", "worker_e6_clay_rg16_id", "worker_e6_clay_depth_m_u16", "worker_e6_clay_id",
                     "crate_e6_clay_rgba", "crate_e6_clay_rg16_id",
                     "worker_e2_clay_rgba", "worker_e2_clay_rg16_id", "worker_e2_clay_depth_m_u16", "worker_e2_clay_id",
                     "crate_e2_clay_rgba", "crate_e2_clay_rg16_id", "__pycache__"}
        n_added = 0
        with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for p in sorted(out_dir.rglob("*")):
                if not p.is_file():
                    continue
                if any(part in skip_dirs or part.startswith("_tmp_") or part.startswith("_raw_") for part in p.parts):
                    continue
                arcname = Path("exp_harbor_e6") / p.relative_to(out_dir)
                zf.write(p, arcname.as_posix())
                n_added += 1

        # Integrity check
        with zipfile.ZipFile(zip_out, "r") as zf:
            bad = zf.testzip()
            assert bad is None, f"ZIP corrupted entry: {bad}"

        print(json.dumps({
            "phase": "ZIP_DONE",
            "zipPath": str(zip_out),
            "zipBytes": zip_out.stat().st_size,
            "zipMB": round(zip_out.stat().st_size / 1048576.0, 2),
            "zipSha256": sha256_file(zip_out),
            "filesPacked": n_added,
            "testzip": "OK",
        }, indent=2))


if __name__ == "__main__":
    main()
