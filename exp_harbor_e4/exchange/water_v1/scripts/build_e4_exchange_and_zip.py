#!/opt/pyenv/shims/python3
"""
Starfire Experiment E4 — Dependency Lock, Zero-Host-Path Audit,
Frozen Exchange Package (`exchange/water_v1/freeze.json`), and Downloadable ZIP Packager.

Supports:
  --skip-zip   Run host-path audit, build deps_lock.json & freeze exchange/water_v1/freeze.json
  --zip-only   Verify existing freeze.json 100% integrity (NEVER modifying it!) and build downloadable ZIP

Runs under /opt/pyenv/shims/python3 (zero hardcoded host paths).
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import zipfile
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def audit_no_hardcoded_host_paths(out_dir: Path) -> dict:
    pat = re.compile(r"/home/antigravity|/Users/|C:\\\\Users\\\\")
    hits = []
    for sub in ("scripts", "replay", "exchange/water_v1"):
        base = out_dir / sub
        if not base.exists():
            continue
        for p in sorted(base.rglob("*")):
            if not p.is_file():
                continue
            if p.suffix.lower() not in (".py", ".js", ".mjs", ".html", ".json", ".md", ".glsl", ".txt"):
                continue
            txt = p.read_text(encoding="utf-8", errors="ignore")
            for idx, line in enumerate(txt.splitlines(), 1):
                if pat.search(line):
                    if p.name == "build_e4_exchange_and_zip.py" and "re.compile" in line:
                        continue
                    hits.append({"file": str(p.relative_to(out_dir)), "line": idx, "snippet": line.strip()[:120]})
    return {"status": "PASS" if not hits else "FAIL", "hitCount": len(hits), "hits": hits}


def write_deps_lock(out_dir: Path) -> Path:
    def cmd_out(cmd):
        try:
            return subprocess.check_output(cmd, text=True, stderr=subprocess.STDOUT).strip().splitlines()[0]
        except Exception as e:
            return f"unknown ({e})"

    clean_env = {k: v for k, v in os.environ.items() if not k.startswith("PYENV_")}
    clean_env["PATH"] = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
    blender_v = subprocess.check_output(["/usr/bin/blender", "--version"], env=clean_env, text=True).splitlines()[0]
    deps = {
        "schema": "starfire.e4_deps_lock.v1",
        "blender": blender_v,
        "systemPython": cmd_out(["/usr/bin/python3", "--version"]),
        "systemNumpy": cmd_out(["/usr/bin/python3", "-c", "import numpy; print(numpy.__version__)"]),
        "pyenvPython": cmd_out(["/opt/pyenv/shims/python3", "--version"]),
        "pillow": cmd_out(["/opt/pyenv/shims/python3", "-c", "import PIL; print(PIL.__version__)"]),
        "pyav": cmd_out(["/opt/pyenv/shims/python3", "-c", "import av; print(av.__version__)"]),
        "playwright": cmd_out(["/opt/pyenv/shims/python3", "-c", "import importlib.metadata as m; print(m.version('playwright'))"]),
        "node": cmd_out(["node", "--version"]),
    }
    p = out_dir / "deps_lock.json"
    p.write_text(json.dumps(deps, indent=2) + "\n", encoding="utf-8")
    return p


def build_frozen_exchange(out_dir: Path, winner: str) -> tuple[Path, str]:
    ex_dir = out_dir / "exchange" / "water_v1"
    if ex_dir.exists():
        shutil.rmtree(ex_dir)
    ex_dir.mkdir(parents=True, exist_ok=True)

    step0 = json.loads((out_dir / "qa" / "step0_upstream_water_audit.json").read_text(encoding="utf-8"))
    full_qa = json.loads((out_dir / "qa" / "e4_full10s_eval_qa.json").read_text(encoding="utf-8"))

    copy_spec = [
        (out_dir / "deps_lock.json", "deps_lock.json", "Locked toolchain & library versions for E4 reproduction"),
        # QA reports
        (out_dir / "qa" / "step0_upstream_water_audit.json", "qa/step0_upstream_water_audit.json", "Upstream SHA-256 lock verification & static water/shore/pile mask audit"),
        (out_dir / "qa" / "step1_water_passes_meta.json", "qa/step1_water_passes_meta.json", "Blender 3D mirror reflection, height, contact AO & sunvis render metadata"),
        (out_dir / "qa" / "e4_clips_eval_qa.json", "qa/e4_clips_eval_qa.json", "Short-clip V0/V1/V2/V2_ao_only/V3_wake quantitative evaluation & zero-leak audit"),
        (out_dir / "qa" / "e4_full10s_eval_qa.json", "qa/e4_full10s_eval_qa.json", "Full 240-frame 10s evaluation & zero-leak invariants"),
        (out_dir / "qa" / "videos_manifest.json", "qa/videos_manifest.json", "Unmarked MP4 deliverable manifest with scaling ratios & SHA-256"),
        (out_dir / "qa" / "e4_browser_qa.json", "qa/e4_browser_qa.json", "Real Chromium 720p/1080p standalone delivery-dir QA, zero-leak, sync-ship-off & perf"),
        (out_dir / "qa" / "runtime_download_budget.json", "qa/runtime_download_budget.json", "Exact measured raw production storage vs extra game runtime download size"),
        # Replay core
        (out_dir / "replay" / "index.html", "replay/index.html", "Offline linear Rec.709 E4 review page with V0/V1/V2/AO/Wake wipe & E5 4-state slot"),
        (out_dir / "replay" / "state_gate_e2.js", "replay/state_gate_e2.js", "Hardened read-only visual-state gate & async race controller"),
        (out_dir / "replay" / "e2_samples.json", "replay/e2_samples.json", "Locked read-only state gate samples"),
    ]

    # Representative standalone single-layer transparent water-contact RGBA patches
    win_dir = out_dir / "layers" / "e4_replay" / f"water_{winner}_rgba"
    for f in (0, 36, 60, 80, 91, 92, 120, 156, 239):
        p = win_dir / f"f{f:03d}.png"
        if p.exists():
            copy_spec.append((p, f"water_layer_samples/water_{winner}_rgba_f{f:03d}.png", f"Standalone straight-alpha RGBA water-contact layer ({winner}) at f{f:03d}"))

    # Representative raw 3D mirror & AO source passes at f060 & f091
    for pass_name in ("ship_mirror_rgba", "ship_mirror_height", "ship_water_contact_ao", "ship_water_sunvis"):
        for f in (60, 91):
            p = out_dir / "layers" / "raw_water_passes" / pass_name / f"f{f:03d}.png"
            if p.exists():
                copy_spec.append((p, f"raw_passes_samples/{pass_name}_f{f:03d}.png", f"Raw 3D Blender source pass {pass_name} at f{f:03d}"))

    # All deterministic scripts
    for sp in sorted((out_dir / "scripts").glob("*.py")):
        copy_spec.append((sp, f"scripts/{sp.name}", f"Deterministic E4 pipeline/QA script ({sp.name})"))

    # All full-10s unmarked MP4s + representative clip MP4s
    for mp in sorted((out_dir / "movies").glob("*.mp4")):
        copy_spec.append((mp, f"movies/{mp.name}", f"Unmarked 10s 24fps real-time video deliverable ({mp.name})"))
    for mp in sorted((out_dir / "movies" / "clips").glob("*_1080p_unmarked.mp4")):
        copy_spec.append((mp, f"movies/clips/{mp.name}", f"Unmarked 2.50s short-clip 1080p comparison ({mp.name})"))

    # All QA boards, failure examples & browser screenshots
    for bp in sorted((out_dir / "qa" / "boards").glob("*.png")):
        copy_spec.append((bp, f"qa/boards/{bp.name}", f"E4 visual comparison & diagnostic board ({bp.name})"))
    for fp in sorted((out_dir / "qa" / "failure_examples").glob("*.png")):
        copy_spec.append((fp, f"qa/failure_examples/{fp.name}", f"Necessary E4 negative failure case ({fp.name})"))
    for ss in sorted((out_dir / "qa" / "browser_screenshots").glob("*.png")):
        copy_spec.append((ss, f"qa/browser_screenshots/{ss.name}", f"Real Chromium standalone review screenshot ({ss.name})"))

    files_entries = []
    for src, rel, role in copy_spec:
        if not src.exists():
            raise FileNotFoundError(f"Missing required E4 exchange file: {src}")
        dst = ex_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        files_entries.append({
            "path": rel,
            "sha256": sha256_file(dst),
            "bytes": dst.stat().st_size,
            "role": role,
        })

    freeze_doc = {
        "version": "water_v1",
        "status": "FROZEN",
        "inputs": {
            "e2_v1_commit": "9dfab1551e51749aeabc5e1f9d73c162f7ff27f9",
            "e2_v1_freeze_sha256": step0["upstreamLocks"]["e2_v1"]["actual"],
            "plate_v1_commit": "a042c28a0f746ebb1b6ecced053f133c31269795",
            "plate_v1_freeze_sha256": step0["upstreamLocks"]["plate_v1"]["actual"],
            "e3_harbor_final_v1_commit": "9901620953a02327b86d47400652cd495a568bad",
            "e3_harbor_final_v1_freeze_sha256": step0["upstreamLocks"]["e3_harbor_final_v1"]["actual"],
        },
        "conventions": {
            "camera": "Cam_E0_Work (35mm, 1344x756, meters, Z-up, 24fps, f0..239)",
            "formalBaseline": "E3 A_T3 (plate.png + deck_A_T3 inside receiver_deck.png + F1 ship + draped worker + painterly crate)",
            "selectedWaterVariant": winner,
            "addedRuntimeLayerCount": 1,
            "waterRoiTopLeftXYWH": full_qa["waterRoiTopLeftXYWH"],
            "reflectionGeometry": "Exact 3D planar mirror camera Cam_E0_Mirror across Z=0.000m (det=+1, vertical flip, <0.001 px waterline error) clipped to Z>=0 & static plate_v1/water.png",
            "alphaPremultiplication": "Standalone water layer saved as straight-alpha RGBA8 PNG; composited in linear Rec.709 via C_lin * a + P_plate_lin * (1 - a) strictly inside water.png; dynamic foregrounds composited on top via E3 front-to-back premultiplied linear depth sort (RG16+ID, 0.003m scale, zTol=0.008m)",
            "colorSpace": "IEC 61966-2-1 inverse sRGB -> linear Rec.709 working space (display-referred 8-bit sRGB plate.png approximation) -> single final sRGB encode",
            "synchronousShipRemovedRule": "When ship layer is disabled or moved away, dynamic water contact layer is synchronously suppressed (0 diff px back to clean plate / E3 A_T3)",
            "e5AntiDoubleShadowBoundary": "E4 strictly confined to water.png (791,615 px); wooden deck shadow strictly confined to receiver_deck.png (24,001 px); intersection = 0 px",
            "scalingNote": "Native 1344x756; 720p MP4 scaled 0.9524x (1280x720 Lanczos); 1080p MP4 scaled 1.4286x (1920x1080 Lanczos)",
            "gitPushPolicy": "UNPUSHED by default; local exp_harbor_e4/ and exp_harbor_e4_v1.zip delivered pending explicit user push authorization to exp/harbor-e4",
        },
        "files": files_entries,
    }
    freeze_path = ex_dir / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return freeze_path, sha256_file(freeze_path)


def verify_existing_freeze(out_dir: Path) -> tuple[Path, str, int]:
    ex_dir = out_dir / "exchange" / "water_v1"
    freeze_path = ex_dir / "freeze.json"
    doc = json.loads(freeze_path.read_text(encoding="utf-8"))
    for entry in doc["files"]:
        p = ex_dir / entry["path"]
        assert p.exists(), f"Missing frozen file: {p}"
        assert p.stat().st_size == entry["bytes"], f"Size mismatch: {p}"
        assert sha256_file(p) == entry["sha256"], f"SHA mismatch: {p}"
    return freeze_path, sha256_file(freeze_path), len(doc["files"])


def pack_zip(out_dir: Path, zip_out: Path) -> dict:
    zip_out.parent.mkdir(parents=True, exist_ok=True)
    if zip_out.exists():
        zip_out.unlink()
    file_count = 0
    total_raw = 0
    with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(out_dir.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(out_dir).as_posix()
            # Exclude transient raw video buffers or __pycache__
            if rel.startswith("data/raw_video_tmp/") or "__pycache__" in rel:
                continue
            arc = f"{out_dir.name}/{rel}"
            zf.write(p, arcname=arc)
            file_count += 1
            total_raw += p.stat().st_size
    return {
        "zipPath": str(zip_out),
        "zipBytes": zip_out.stat().st_size,
        "zipMB": round(zip_out.stat().st_size / 1048576, 2),
        "rawBytes": total_raw,
        "fileCount": file_count,
        "zipSha256": sha256_file(zip_out),
    }


def main():
    t0 = time.time()
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="Build E4 frozen exchange package and downloadable ZIP.")
    parser.add_argument("--out-dir", type=Path, default=repo_root / "exp_harbor_e4")
    parser.add_argument("--winner", choices=["V1", "V2", "V3_wake"], default="V2")
    parser.add_argument("--zip-out", type=Path, default=None)
    parser.add_argument("--skip-zip", action="store_true")
    parser.add_argument("--zip-only", action="store_true")
    args = parser.parse_args()

    out_dir = args.out_dir.resolve()
    if args.zip_only:
        fp, fsha, fcnt = verify_existing_freeze(out_dir)
        assert args.zip_out is not None, "--zip-out is required with --zip-only"
        zinfo = pack_zip(out_dir, args.zip_out.resolve())
        print(json.dumps({
            "mode": "zip-only",
            "freezeVerified": True,
            "freezeFileCount": fcnt,
            "freezeSha256": fsha,
            **zinfo,
            "elapsedSec": round(time.time() - t0, 2),
        }, indent=2), flush=True)
        return

    write_deps_lock(out_dir)
    fp, fsha = build_frozen_exchange(out_dir, args.winner)
    hp_audit = audit_no_hardcoded_host_paths(out_dir)
    (out_dir / "qa" / "host_path_audit.json").write_text(json.dumps(hp_audit, indent=2) + "\n", encoding="utf-8")
    assert hp_audit["status"] == "PASS", f"Hardcoded host path detected: {hp_audit}"

    res = {
        "mode": "freeze-only" if args.skip_zip else "freeze-and-zip",
        "freezePath": str(fp),
        "freezeSha256": fsha,
        "hostPathAudit": hp_audit,
        "elapsedSec": round(time.time() - t0, 2),
    }
    if not args.skip_zip and args.zip_out is not None:
        res["zip"] = pack_zip(out_dir, args.zip_out.resolve())
    print(json.dumps(res, indent=2), flush=True)


if __name__ == "__main__":
    main()
