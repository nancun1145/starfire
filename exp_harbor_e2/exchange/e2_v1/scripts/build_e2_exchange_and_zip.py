#!/opt/pyenv/shims/python3
"""
Assemble frozen E2 exchange package (exp_harbor_e2/exchange/e2_v1/) with strict freeze.json
schema, run empty-directory deterministic reproduction test, audit zero hardcoded local paths,
and create downloadable ZIP (<workspace_parent>/exp_harbor_e2_v1.zip by default).
"""
import argparse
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

EXPECTED_E1_SHA256 = {
    "camera.json": "2c56ba2f975908587f78d2d898d6c08973f3adbc57abab22034ad2774ee34215",
    "surfaces.json": "0a236feb23ffc53d5e6b112b0f448f7c7b2e8f5bb8153289c485b28a7ddc2632",
    "motion.json": "559efa2814c60cce83cac9ed0d377f0b633d214c778e51fd262792518fa966a2",
}

EXCHANGE_KEYFRAMES = [0, 107, 120, 121, 122, 123, 125, 130, 136, 156, 204, 239]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_file(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def capture_version(cmd: list[str]) -> str:
    try:
        out = subprocess.check_output(cmd, stderr=subprocess.STDOUT, text=True, timeout=15)
        return out.strip().splitlines()[0] if out.strip() else "unknown"
    except Exception:
        return "unavailable"


def build_deps_lock(e2_dir: Path) -> dict:
    browser_qa_path = e2_dir / "qa" / "e2_browser_qa.json"
    chromium_ver = "unknown"
    if browser_qa_path.exists():
        bqa = json.loads(browser_qa_path.read_text(encoding="utf-8"))
        chromium_ver = bqa.get("environment", {}).get("browserVersion", "unknown")
    return {
        "schema": "starfire.e2_deps_lock.v1",
        "os": platform.platform(),
        "architecture": platform.machine(),
        "blender": capture_version(["/usr/bin/blender", "--version"]),
        "systemPython": capture_version(["/usr/bin/python3", "--version"]),
        "systemNumpy": capture_version(["/usr/bin/python3", "-c", "import numpy; print(numpy.__version__)"]),
        "qaPython": sys.version.splitlines()[0],
        "pillow": capture_version([sys.executable, "-c", "import PIL; print(PIL.__version__)"]),
        "pyav": capture_version([sys.executable, "-c", "import av; print(av.__version__)"]),
        "node": capture_version(["node", "--version"]),
        "playwright": capture_version([sys.executable, "-c", "import importlib.metadata as m; print(m.version('playwright'))"]),
        "chromium": chromium_ver,
    }


def infer_role(rel: str) -> str:
    if rel == "motion_e2.json":
        return "240-frame E2 worker/hand/crate/ship motion truth with vzReleaseMps erratum and crate_01 continuous identity"
    if rel == "camera.json":
        return "Locked Cam_E0_Work 35mm intrinsics/extrinsics inherited read-only from E1"
    if rel == "surfaces.json":
        return "Locked world-space jetty/berth/T7-bench surfaces inherited read-only from E1"
    if rel == "deps_lock.json":
        return "Locked toolchain and library versions used for deterministic reproduction"
    if rel == "HANDOFF_E3.md":
        return "Downstream 05/E3 integration contract, erratum, and relighting instructions"
    if rel == "movies/e2_unloading_unmarked.mp4":
        return "Unmarked 10-second 24fps H.264 action playback video (no HUD or debug overlay)"
    if rel.startswith("replay/"):
        if rel.endswith("state_gate_e2.js"):
            return "Hardened read-only D-gate state validator with async out-of-order race guard"
        return "SHA-256 verified read-only D/E1/E2 sample snapshot bundle (8 samples incl. C01_river_locked_s0)"
    if rel.startswith("scene/"):
        if rel.endswith(".blend"):
            return "Full 240-frame animated Blender 4.0.2 scene for relighting/with-vs-without-worker recomputation"
        if rel.endswith("worker_e2.glb"):
            return "Re-lightable articulated Bronze-Age worker GLB with palm/fingers/thumb proxy and 240f animation"
        if rel.endswith("crate_01.glb"):
            return "Re-lightable wooden crate (0.54x0.40x0.36m) GLB with 240f animation"
        if rel.endswith("hero_ship_lod.glb"):
            return "Locked T7 hero ship GLB (9.0m LOA, 0.36m draft) for independent recoloring/relighting"
        return "Camera/object/world transforms, glTF-to-Blender 4x4 matrix, and receiver-to-sun unit vector"
    if rel == "layers/layers_manifest.json":
        return "Unified positive camera-axis meter depth, alpha/color/coverage/ID manifest and 240f ROI frame map"
    if rel.startswith("layers/static/"):
        return "Clean static harbor background layer (RGB / positive meter depth u16 / validMask / E0 ID / fg occluders)"
    if rel.startswith("layers/keyframes/relight_proof/"):
        return "Same-jetty lighting recomputation verification pair (with worker vs without worker)"
    if rel.startswith("layers/keyframes/shadow_on_deck/"):
        return "Independent toggleable cast-shadow-on-deck RGBA keyframe pass"
    if rel.startswith("layers/keyframes/"):
        return "Full-frame 1344x756 independent shadowless dynamic keyframe layer (RGBA / meter depth u16 / non-conflicting ID / AA coverage)"
    if rel.startswith("scripts/"):
        return "Parameterized deterministic generator / verifier script (zero hardcoded host paths)"
    if rel.startswith("qa/"):
        return "Automated QA verification JSON record"
    return "E2 exchange artifact"


def run_empty_dir_repro_test(e1_dir: Path, e2_dir: Path) -> dict:
    """Execute the deterministic generator script into a brand-new empty directory and verify parity."""
    tmp_out = Path(tempfile.mkdtemp(prefix="e2_empty_repro_"))
    t0 = time.time()
    try:
        script = e2_dir / "scripts" / "build_e2_scene_and_layers.py"
        cmd = [
            "/usr/bin/blender", "--background", "--python-exit-code", "1",
            "--python", str(script), "--",
            "--e1-dir", str(e1_dir), "--out-dir", str(tmp_out),
            "--mode", "keyframes", "--samples", "4",
        ]
        # Strip pyenv shims/version bins from child env so system Blender 4.0.2 uses system dist-packages (numpy)
        import os
        clean_env = {k: v for k, v in os.environ.items() if "PYENV" not in k}
        clean_env["PATH"] = ":".join(p for p in clean_env.get("PATH", "/usr/bin:/bin").split(":") if "pyenv" not in p)
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, env=clean_env)
        elapsed = round(time.time() - t0, 2)

        checks = {}
        files_to_compare = [
            "scene/transforms_and_lighting.json",
            "qa/hand_contact_f112_140.json",
            "qa/swept_collision_and_rigging_qa.json",
            "layers/static/bg_clean.png",
            "layers/static/bg_depth_m_u16.png",
            "layers/static/bg_valid_mask.png",
            "layers/static/bg_id.png",
            "layers/keyframes/worker/f120_id.png",
            "layers/keyframes/crate/f120_id.png",
            "layers/keyframes/crate/f136_id.png",
            "layers/keyframes/ship/f120_depth_m_u16.png",
            "layers/keyframes/worker/f120_rgba.png",
            "layers/keyframes/crate/f120_rgba.png",
        ]
        all_match = (proc.returncode == 0)
        for rel in files_to_compare:
            p_orig = e2_dir / rel
            p_repro = tmp_out / rel
            exists = p_repro.exists()
            sha_o = sha256_file(p_orig) if p_orig.exists() else None
            sha_r = sha256_file(p_repro) if exists else None
            match = (exists and sha_o == sha_r)
            if not match:
                all_match = False
            checks[rel] = {"exists": exists, "origSha256": sha_o, "reproSha256": sha_r, "exactByteMatch": match}

        result = {
            "schema": "starfire.e2_empty_dir_repro_qa.v1",
            "commandTemplate": "/usr/bin/blender --background --python exp_harbor_e2/scripts/build_e2_scene_and_layers.py -- --e1-dir <E1_DIR> --out-dir <EMPTY_DIR> --mode keyframes --samples 4",
            "returnCode": proc.returncode,
            "elapsedSec": elapsed,
            "allCheckedFilesByteIdentical": all_match,
            "pass": bool(all_match),
            "checkedFiles": checks,
        }
        return result
    finally:
        shutil.rmtree(tmp_out, ignore_errors=True)


def check_no_hardcoded_host_paths(e2_dir: Path, ex_dir: Path | None = None) -> dict:
    """Ensure NO script, replay code, or exchange text file embeds machine-specific host paths."""
    forbidden = "/home/" + "antigravity"
    offenders = []
    scan_paths = (
        list((e2_dir / "scripts").glob("*"))
        + list((e2_dir / "replay").glob("*.js"))
        + list((e2_dir / "replay").glob("*.html"))
    )
    if ex_dir is not None and ex_dir.exists():
        for ext in ("*.json", "*.md", "*.py", "*.js", "*.html"):
            scan_paths.extend(ex_dir.rglob(ext))
    seen = set()
    for p in scan_paths:
        if not p.is_file() or p.name == "e2_replay_bundle.js":
            continue
        rp = p.resolve()
        if rp in seen:
            continue
        seen.add(rp)
        txt = p.read_text(encoding="utf-8", errors="ignore")
        for lineno, line in enumerate(txt.splitlines(), 1):
            if forbidden in line:
                offenders.append({"file": str(p.relative_to(e2_dir)), "line": lineno, "text": line.strip()[:120]})
    return {"pass": len(offenders) == 0, "offenders": offenders}


def pack_zip(e2_dir: Path, zip_out: Path):
    zip_out = zip_out.resolve()
    zip_out.parent.mkdir(parents=True, exist_ok=True)
    t_z0 = time.time()
    n_zip = 0
    with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(e2_dir.rglob("*")):
            if not p.is_file():
                continue
            rel_in_e2 = p.relative_to(e2_dir).as_posix()
            if "composite_240f_tmp/" in rel_in_e2 or "__pycache__/" in rel_in_e2:
                continue
            zf.write(p, arcname=f"exp_harbor_e2/{rel_in_e2}")
            n_zip += 1
    zip_sha = sha256_file(zip_out)
    print(f"[ZIP] Wrote {zip_out} ({n_zip} files, {zip_out.stat().st_size / (1024*1024):.2f} MB, {time.time() - t_z0:.1f}s)", flush=True)
    print(f"[ZIP] SHA-256 = {zip_sha}", flush=True)
    return zip_sha


def main():
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="Build frozen E2 exchange/e2_v1, run empty-dir repro, and pack ZIP.")
    parser.add_argument("--e1-dir", type=Path, default=repo_root / "exp_harbor_e1")
    parser.add_argument("--e2-dir", type=Path, default=repo_root / "exp_harbor_e2")
    parser.add_argument("--zip-out", type=Path, default=repo_root.parents[1] / "exp_harbor_e2_v1.zip")
    parser.add_argument("--skip-repro", action="store_true")
    parser.add_argument("--skip-zip", action="store_true")
    parser.add_argument("--zip-only", action="store_true", help="Only build downloadable ZIP without modifying frozen exchange/e2_v1.")
    args = parser.parse_args()

    e1_dir = args.e1_dir.resolve()
    e2_dir = args.e2_dir.resolve()
    ex_dir = e2_dir / "exchange" / "e2_v1"

    if args.zip_only:
        freeze_path = ex_dir / "freeze.json"
        if not freeze_path.exists():
            raise RuntimeError("Missing exchange/e2_v1/freeze.json before --zip-only!")
        print(f"[ZIP-ONLY] Preserving existing freeze.json SHA-256 = {sha256_file(freeze_path)}", flush=True)
        pack_zip(e2_dir, args.zip_out)
        return

    # 1. Empty-directory deterministic repro test
    repro_path = e2_dir / "qa" / "empty_dir_repro.json"
    if not args.skip_repro:
        print("[REPRO] Running empty-directory deterministic reproduction test...", flush=True)
        repro_res = run_empty_dir_repro_test(e1_dir, e2_dir)
        repro_path.write_text(json.dumps(repro_res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"[REPRO] pass={repro_res['pass']} ({repro_res['elapsedSec']}s) -> {repro_path}", flush=True)
        if not repro_res["pass"]:
            raise RuntimeError("Empty-directory deterministic reproduction check FAILED!")

    # 2. Clean & populate exp_harbor_e2/exchange/e2_v1/
    if ex_dir.exists():
        shutil.rmtree(ex_dir)
    ex_dir.mkdir(parents=True, exist_ok=True)

    # Core contracts
    copy_file(e2_dir / "motion_e2.json", ex_dir / "motion_e2.json")
    copy_file(e1_dir / "data" / "camera.json", ex_dir / "camera.json")
    copy_file(e1_dir / "data" / "surfaces.json", ex_dir / "surfaces.json")
    if (e2_dir / "HANDOFF_E3.md").exists():
        copy_file(e2_dir / "HANDOFF_E3.md", ex_dir / "HANDOFF_E3.md")
    (ex_dir / "deps_lock.json").write_text(json.dumps(build_deps_lock(e2_dir), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Read-only D-gate contract & unmarked video
    for rname in ("state_gate_e2.js", "e2_samples.json"):
        src = e2_dir / "replay" / rname
        if src.exists():
            copy_file(src, ex_dir / "replay" / rname)
    mp4_src = e2_dir / "movies" / "e2_unloading_unmarked.mp4"
    if mp4_src.exists():
        copy_file(mp4_src, ex_dir / "movies" / "e2_unloading_unmarked.mp4")

    # Re-lightable scene assets
    for fname in ("scene_e2.blend", "worker_e2.glb", "crate_01.glb", "hero_ship_lod.glb", "transforms_and_lighting.json"):
        src = e2_dir / "scene" / fname
        if src.exists():
            copy_file(src, ex_dir / "scene" / fname)

    # Layers manifest, static base, relight proof, and selected full-frame keyframes
    copy_file(e2_dir / "layers" / "layers_manifest.json", ex_dir / "layers" / "layers_manifest.json")
    for p in sorted((e2_dir / "layers" / "static").glob("*.png")):
        copy_file(p, ex_dir / "layers" / "static" / p.name)
    for lname in ("worker", "crate", "ship"):
        for f in EXCHANGE_KEYFRAMES:
            for suf in ("rgba.png", "depth_m_u16.png", "id.png", "coverage.png"):
                src = e2_dir / "layers" / "keyframes" / lname / f"f{f:03d}_{suf}"
                if src.exists():
                    copy_file(src, ex_dir / "layers" / "keyframes" / lname / src.name)
    for f in EXCHANGE_KEYFRAMES:
        src = e2_dir / "layers" / "keyframes" / "shadow_on_deck" / f"f{f:03d}_shadow_rgba.png"
        if src.exists():
            copy_file(src, ex_dir / "layers" / "keyframes" / "shadow_on_deck" / src.name)
    for p in sorted((e2_dir / "layers" / "keyframes" / "relight_proof").glob("*.png")):
        copy_file(p, ex_dir / "layers" / "keyframes" / "relight_proof" / p.name)

    # Parameterized deterministic scripts
    for sname in (
        "build_e2_scene_and_layers.py", "composite_e2_sequence.py", "verify_e2_qa.py",
        "build_e2_samples.py", "verify_state_gate_e2.js", "build_e2_replay_bundle.py",
        "verify_e2_replay_browser.py", "build_e2_exchange_and_zip.py",
    ):
        src = e2_dir / "scripts" / sname
        if src.exists():
            copy_file(src, ex_dir / "scripts" / sname)

    # QA summary JSONs
    for qname in (
        "state_gate_e2_qa.json", "hand_contact_f112_140.json", "swept_collision_and_rigging_qa.json",
        "foot_lock_e2_qa.json", "fault_injections_qa.json", "ablation_and_visibility_qa.json",
        "layer_off_identity_qa.json", "e2_browser_qa.json", "empty_dir_repro.json",
    ):
        src = e2_dir / "qa" / qname
        if src.exists():
            copy_file(src, ex_dir / "qa" / qname)

    # 3. Audit zero hardcoded host paths across scripts, replay, and exchange/e2_v1
    path_audit = check_no_hardcoded_host_paths(e2_dir, ex_dir)
    print(f"[PATH AUDIT] zero hardcoded host paths pass={path_audit['pass']} (offenders={len(path_audit['offenders'])})", flush=True)
    if not path_audit["pass"]:
        for off in path_audit["offenders"][:10]:
            print(f"  OFFENDER: {off}", flush=True)
        raise RuntimeError("Hardcoded host path detected in scripts or exchange/e2_v1!")

    # 4. Build freeze.json with EXACT required top-level fields: version, status, inputs, conventions, files (excluding freeze.json itself!)
    manifest = json.loads((e2_dir / "layers" / "layers_manifest.json").read_text(encoding="utf-8"))
    transforms = json.loads((e2_dir / "scene" / "transforms_and_lighting.json").read_text(encoding="utf-8"))
    e2_samples = json.loads((e2_dir / "replay" / "e2_samples.json").read_text(encoding="utf-8"))

    file_entries = []
    for p in sorted(ex_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ex_dir).as_posix()
        if rel == "freeze.json":
            continue
        file_entries.append({
            "path": rel,
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
            "role": infer_role(rel),
        })

    upstream_hashes = {
        "exp_harbor_e1/data/camera.json": EXPECTED_E1_SHA256["camera.json"],
        "exp_harbor_e1/data/surfaces.json": EXPECTED_E1_SHA256["surfaces.json"],
        "exp_harbor_e1/data/motion.json": EXPECTED_E1_SHA256["motion.json"],
        "exp_harbor_e1/data/e1_samples.json": e2_samples["sources"]["e1SamplesSha256"],
        "exp_visual_states_d/data/d1_samples.json": e2_samples["sources"]["d1SamplesSha256"],
        "exp_harbor_e1/assets_ro/exp_ai_pipeline/exp3_t7_ship/hero_ship_lod.glb": transforms["objects"]["hero_ship_lod"]["sha256"],
    }
    for up_rel in ("HANDOFF_E2.md", "REPORT.md"):
        up_p = e1_dir / up_rel
        if up_p.exists():
            upstream_hashes[f"exp_harbor_e1/{up_rel}"] = sha256_file(up_p)

    freeze_doc = {
        "version": "e2_v1",
        "status": "FROZEN_FOR_E3_HANDOFF",
        "inputs": {
            "repository": "nancun1145/starfire",
            "parentBranch": "exp/harbor-e1",
            "parentCommit": "527d246b96fbe31cb5b63cf31165407db6607922",
            "upstreamHandoffFilesSha256": upstream_hashes,
            "erratumCorrections": {
                "vzReleaseMps": {
                    "wrongInE1Handoff": -0.2525,
                    "authoritativeValue": 0.870,
                    "formulaFromReleaseT0": "z = 2.25 + 0.870*t - 4.905*t^2",
                }
            },
        },
        "conventions": {
            "world": transforms["worldConvention"],
            "time": {"fps": 24, "totalFrames": 240, "durationSec": 10.0, "frameIndexRange": [0, 239]},
            "camera": {
                "name": "Cam_E0_Work",
                "resolutionPx": [1344, 756],
                "focalMm": 35.0,
                "sensorMm": [36.0, 20.25],
                "pixelOrigin": "top-left",
                "pixelCenterOffset": [0.5, 0.5],
            },
            "depthAndLayers": manifest["conventions"],
            "gltfToBlenderAxisMatrix4x4": transforms["gltfToBlenderAxisMatrix4x4"],
            "sunDirectionWorldUnit_ReceiverToSun": transforms["lighting"]["sunDirectionWorldUnit_ReceiverToSun"],
        },
        "files": file_entries,
    }

    freeze_path = ex_dir / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(freeze_path)
    total_ex_bytes = sum(f["bytes"] for f in file_entries) + freeze_path.stat().st_size
    print(f"[FREEZE] Wrote {freeze_path} ({len(file_entries)} files, {total_ex_bytes / (1024*1024):.2f} MB)", flush=True)
    print(f"[FREEZE] freeze.json SHA-256 = {freeze_sha}", flush=True)

    # 5. Build downloadable ZIP outside git repository
    if not args.skip_zip:
        pack_zip(e2_dir, args.zip_out)


if __name__ == "__main__":
    main()
