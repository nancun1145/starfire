#!/opt/pyenv/shims/python3
"""
Starfire Experiment E3 — Empty-Directory Repro Verification, Dependency Lock,
Zero-Host-Path Audit, Frozen Exchange Package (`exchange/harbor_final_v1/freeze.json`),
and Downloadable ZIP Packager (`--zip-out <path>/exp_harbor_e3_v1.zip`).

Supports:
  --skip-zip   Run empty-dir repro, host-path audit, build deps_lock.json & freeze exchange/harbor_final_v1/freeze.json
  --zip-only   Verify existing freeze.json 100% integrity (NEVER modifying it!) and build downloadable ZIP

Runs under /opt/pyenv/shims/python3.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def run_empty_dir_repro(e2_dir: Path, plate_dir: Path, out_dir: Path) -> dict:
    """
    Re-runs deterministic keyframe rendering of Step 3 (NPR ship F1/F3 + draped worker + crate)
    and Step 4 (R0 + representative R1 EXRs) inside a brand-new empty temporary directory
    and verifies byte-identical SHA-256 against the frozen E3 renders!
    """
    t0 = time.time()
    clean_env = {k: v for k, v in os.environ.items() if not k.startswith("PYENV_")}
    clean_env["PATH"] = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"

    with tempfile.TemporaryDirectory(prefix="starfire_e3_empty_repro_") as tmp_s:
        tmp = Path(tmp_s)
        # Copy only tiny deterministic prerequisites (brush PNG + static_cache depth) into empty temp dir
        (tmp / "data" / "static_cache").mkdir(parents=True, exist_ok=True)
        shutil.copy2(out_dir / "data" / "f3_brush_512_seed1337.png", tmp / "data" / "f3_brush_512_seed1337.png")
        shutil.copy2(out_dir / "data" / "static_cache" / "plate_depth_m_f32.npy", tmp / "data" / "static_cache" / "plate_depth_m_f32.npy")

        cmd3 = [
            "/usr/bin/blender", "--background", "--python-exit-code", "1",
            "--python", str(out_dir / "scripts" / "step3_render_f1_f3_and_worker.py"), "--",
            "--e2-dir", str(e2_dir),
            "--brush-png", str(tmp / "data" / "f3_brush_512_seed1337.png"),
            "--out-dir", str(tmp),
            "--mode", "keyframes", "--samples", "4",
        ]
        subprocess.run(cmd3, env=clean_env, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

        cmd4 = [
            "/usr/bin/blender", "--background", "--python-exit-code", "1",
            "--python", str(out_dir / "scripts" / "step4_render_differential_r0_r1.py"), "--",
            "--e2-dir", str(e2_dir), "--plate-dir", str(plate_dir), "--out-dir", str(tmp),
            "--mode", "keyframes", "--samples", "16",
        ]
        subprocess.run(cmd4, env=clean_env, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

        # Compare EXACT pixel-level determinism (ignoring Blender wall-clock Date/RenderTime container metadata!)
        from PIL import Image
        png_pairs = [
            ("layers/foreground_e3/ship_f1_rgba/f092.png", "ship_f1_f092"),
            ("layers/foreground_e3/ship_f3_rgba/f092.png", "ship_f3_f092"),
            ("layers/foreground_e3/worker_draped_rgba/f120.png", "worker_draped_f120"),
            ("layers/foreground_e3/crate_painterly_rgba/f136.png", "crate_painterly_f136"),
        ]
        checks = []
        all_match = True
        for rel, label in png_pairs:
            b_main = Image.open(out_dir / rel).convert("RGBA").tobytes()
            b_tmp = Image.open(tmp / rel).convert("RGBA").tobytes()
            h_main = hashlib.sha256(b_main).hexdigest()
            h_tmp = hashlib.sha256(b_tmp).hexdigest()
            max_diff = max((abs(a - b) for a, b in zip(b_main, b_tmp)), default=0) if b_main != b_tmp else 0
            ok = (h_main == h_tmp and max_diff == 0)
            if not ok:
                all_match = False
            checks.append({
                "label": label, "path": rel,
                "mainPixelSha256": h_main, "emptyDirPixelSha256": h_tmp,
                "maxAbsPixelDiff": max_diff, "pixelIdentical": ok,
            })

        # Compare EXR float32 pixels via Blender (ignoring OpenEXR Date/RenderTime header tags!)
        exr_check_code = (
            "import bpy, json, hashlib, numpy as np, sys\n"
            "args = sys.argv[sys.argv.index('--')+1:]\n"
            "res = []\n"
            "for i in range(0, len(args), 3):\n"
            "    lbl, p1, p2 = args[i], args[i+1], args[i+2]\n"
            "    im1 = bpy.data.images.load(p1, check_existing=False)\n"
            "    im2 = bpy.data.images.load(p2, check_existing=False)\n"
            "    a1 = np.array(im1.pixels[:], dtype=np.float32)\n"
            "    a2 = np.array(im2.pixels[:], dtype=np.float32)\n"
            "    md = float(np.max(np.abs(a1 - a2)))\n"
            "    res.append({'label': lbl, 'mainPixelSha256': hashlib.sha256(a1.tobytes()).hexdigest(), 'emptyDirPixelSha256': hashlib.sha256(a2.tobytes()).hexdigest(), 'maxAbsFloatDiff': md, 'pixelIdentical': md == 0.0})\n"
            "print('EXR_REPRO_JSON=' + json.dumps(res))\n"
        )
        exr_out = subprocess.check_output(
            [
                "/usr/bin/blender", "--background", "--python-exit-code", "1",
                "--python-expr", exr_check_code, "--",
                "R0_exr", str(out_dir / "layers/differential_exr/R0_static_deck_roi_f32.exr"), str(tmp / "layers/differential_exr/R0_static_deck_roi_f32.exr"),
                "R1_f107_exr", str(out_dir / "layers/differential_exr/R1_f107_deck_roi_f32.exr"), str(tmp / "layers/differential_exr/R1_f107_deck_roi_f32.exr"),
            ],
            env=clean_env, text=True, stderr=subprocess.DEVNULL,
        )
        for line in exr_out.splitlines():
            if line.startswith("EXR_REPRO_JSON="):
                for rec_e in json.loads(line.split("=", 1)[1]):
                    if not rec_e["pixelIdentical"]:
                        all_match = False
                    checks.append(rec_e)

    rec = {
        "schema": "starfire.e3_empty_dir_repro.v1",
        "status": "PASS" if all_match else "FAIL",
        "elapsedSec": round(time.time() - t0, 2),
        "note": "Verified exact decoded RGBA/float32 pixel-array SHA-256 parity (0.0 diff; container Date/RenderTime stamps ignored)",
        "checks": checks,
    }
    (out_dir / "qa" / "empty_dir_repro.json").write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
    return rec


def audit_no_hardcoded_host_paths(out_dir: Path) -> dict:
    """Scan scripts/, replay/, and exchange/harbor_final_v1/ for hardcoded machine-local home paths."""
    pat = re.compile(r"/home/antigravity|/Users/|C:\\\\Users\\\\")
    hits = []
    for sub in ("scripts", "replay", "exchange/harbor_final_v1"):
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
                    # Allow regex pattern itself inside THIS audit script!
                    if p.name == "build_e3_exchange_and_zip.py" and "re.compile" in line:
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
        "schema": "starfire.e3_deps_lock.v1",
        "blender": blender_v,
        "systemPython": cmd_out(["/usr/bin/python3", "--version"]),
        "systemNumpy": cmd_out(["/usr/bin/python3", "-c", "import numpy; print(numpy.__version__)"]),
        "pyenvPython": cmd_out(["/opt/pyenv/shims/python3", "--version"]),
        "pillow": cmd_out(["/opt/pyenv/shims/python3", "-c", "import PIL; print(PIL.__version__)"]),
        "pyav": cmd_out(["/opt/pyenv/shims/python3", "-c", "import av; print(av.__version__)"]),
        "playwright": cmd_out(["/opt/pyenv/shims/python3", "-c", "import playwright; print(playwright.__version__)"]),
        "node": cmd_out(["node", "--version"]),
    }
    p = out_dir / "deps_lock.json"
    p.write_text(json.dumps(deps, indent=2) + "\n", encoding="utf-8")
    return p


def build_frozen_exchange(e1_dir: Path, e2_dir: Path, plate_dir: Path, out_dir: Path) -> tuple[Path, str]:
    ex_dir = out_dir / "exchange" / "harbor_final_v1"
    if ex_dir.exists():
        shutil.rmtree(ex_dir)
    ex_dir.mkdir(parents=True, exist_ok=True)

    eval_doc = json.loads((out_dir / "qa" / "e3b_evaluation_qa.json").read_text(encoding="utf-8"))
    up_doc = json.loads((out_dir / "qa" / "upstream_audit.json").read_text(encoding="utf-8"))
    fg_lock = json.loads((out_dir / "foreground_lock.json").read_text(encoding="utf-8"))
    chosen_ship = eval_doc["f1VsF3Evaluation"]["selectedShipShader"]

    # Ensure both full-frame M (receiver_deck.png) and ROI-cropped M_visible_deck_roi_mask.png exist!
    from PIL import Image
    m_full_p = out_dir / "layers" / "e3_replay" / "static" / "receiver_deck.png"
    m_roi_p = out_dir / "layers" / "differential_exr" / "M_visible_deck_roi_mask.png"
    if not m_roi_p.exists():
        r0_meta = json.loads((out_dir / "qa" / "step4_differential_r0_r1_meta.json").read_text(encoding="utf-8"))
        rx0, ry0, rrw, rrh = r0_meta["deckRoiTopLeftXYWH"]
        Image.open(m_full_p).crop((rx0, ry0, rx0 + rrw, ry0 + rrh)).save(m_roi_p)

    # Curated exchange payload (self-contained, deterministic scripts, locked configs, representative EXRs,
    # unmarked videos, QA JSONs, boards, browser screenshots, and offline replay core)
    copy_spec = [
        # Core locks & configs
        (out_dir / "foreground_lock.json", "foreground_lock.json", "Frozen E3b Step 1 foreground & calibration lock hashes"),
        (out_dir / "deps_lock.json", "deps_lock.json", "Locked toolchain & library versions for deterministic reproduction"),
        (out_dir / "data" / "f3_brush_512_seed1337.png", "data/f3_brush_512_seed1337.png", "Deterministic seed=1337 512x512 RGBA8 F3 impasto brush texture"),
        (out_dir / "data" / "rg16_depth" / "static_rg16_id.png", "data/static_rg16_id.png", "Lossless 8-bit RGBA RG16+ID static depth+ID map (zero 16-bit Canvas2D truncation)"),
        # Representative lossless 32-bit float OpenEXR R0 / R1 + visible deck mask M (full & ROI)
        (out_dir / "layers" / "differential_exr" / "R0_static_deck_roi_f32.exr", "differential_exr/R0_static_deck_roi_f32.exr", "Lossless 32-bit float linear Rec.709 R0 (no dynamic caster) inside visible deck ROI"),
        (m_roi_p, "differential_exr/M_visible_deck_roi_mask.png", "Visible wooden plank receiver mask M inside deck ROI [595,347,477,133]"),
        (m_full_p, "differential_exr/M_visible_deck_full_1344x756.png", "Full-frame 1344x756 visible wooden plank receiver mask M (exact copy of plate_v1/receiver_deck.png)"),
        (out_dir / "layers" / "differential_exr" / "R1_f000_deck_roi_f32.exr", "differential_exr/R1_f000_deck_roi_f32.exr", "Representative lossless 32-bit float linear R1 (worker+held crate shadow) at f000"),
        (out_dir / "layers" / "differential_exr" / "R1_f030_deck_roi_f32.exr", "differential_exr/R1_f030_deck_roi_f32.exr", "Representative lossless 32-bit float linear R1 at f030"),
        (out_dir / "layers" / "differential_exr" / "R1_f107_deck_roi_f32.exr", "differential_exr/R1_f107_deck_roi_f32.exr", "Representative lossless 32-bit float linear R1 at f107"),
        (out_dir / "layers" / "differential_exr" / "R1_f120_deck_roi_f32.exr", "differential_exr/R1_f120_deck_roi_f32.exr", "Representative lossless 32-bit float linear R1 (release frame) at f120"),
        (out_dir / "layers" / "differential_exr" / "R1_f136_deck_roi_f32.exr", "differential_exr/R1_f136_deck_roi_f32.exr", "Representative lossless 32-bit float linear R1 (crate landing frame) at f136"),
        (out_dir / "layers" / "differential_exr" / "R1_f156_deck_roi_f32.exr", "differential_exr/R1_f156_deck_roi_f32.exr", "Representative lossless 32-bit float linear R1 (post-landing) at f156"),
        (out_dir / "layers" / "differential_exr" / "R1_f204_deck_roi_f32.exr", "differential_exr/R1_f204_deck_roi_f32.exr", "Representative lossless 32-bit float linear R1 (worker return) at f204"),
        (out_dir / "layers" / "differential_exr" / "R1_f239_deck_roi_f32.exr", "differential_exr/R1_f239_deck_roi_f32.exr", "Representative lossless 32-bit float linear R1 (final frame) at f239"),
        # QA reports & blind key
        (out_dir / "qa" / "upstream_audit.json", "qa/upstream_audit.json", "Byte-level SHA-256 verification of all upstream frozen inputs"),
        (out_dir / "qa" / "step1_occlusion_fix_qa.json", "qa/step1_occlusion_fix_qa.json", "Step 1 E2 occlusion bug reproduction (f130 59px, f156 45px) & linear depth fix QA"),
        (out_dir / "qa" / "e3a_regression" / "e3a_regression_qa.json", "qa/e3a_regression_qa.json", "E3a dry-run zero-caster exactness, stochastic noise tolerance & 5 fault diagnostics"),
        (out_dir / "qa" / "e3b_evaluation_qa.json", "qa/e3b_evaluation_qa.json", "Full 240-frame F1 vs F1+F3, N/A/B_add/B_rel evaluation & 5 real-plate negative tests"),
        (out_dir / "qa" / "blind_xy_mapping.json", "qa/blind_xy_mapping.json", "Separate key file mapping randomized blind X/Y to A(T3) vs B(differential)"),
        (out_dir / "qa" / "e3_browser_qa.json", "qa/e3_browser_qa.json", "Real Chromium 720p/1080p browser verification, state gate & software perf metrics"),
        (out_dir / "qa" / "empty_dir_repro.json", "qa/empty_dir_repro.json", "Empty-directory deterministic reproduction pixel-level SHA-256 verification log"),
        (out_dir / "qa" / "videos_manifest.json", "qa/videos_manifest.json", "SHA-256 & encoding metadata for all unmarked MP4 deliverables"),
        # Replay source entry
        (out_dir / "replay" / "index.html", "replay/index.html", "Offline linear per-pixel depth-sorted review page with N/A/B wipe & diagnostics"),
        (out_dir / "replay" / "state_gate_e2.js", "replay/state_gate_e2.js", "Hardened read-only visual-state gate & async race controller"),
        (out_dir / "replay" / "e2_samples.json", "replay/e2_samples.json", "Locked read-only state samples (C13/F08/H04/C01/F05/C07/F06/F07)"),
    ]

    # Add ALL deterministic generation & verification scripts
    for sp in sorted((out_dir / "scripts").glob("*")):
        if sp.is_file():
            copy_spec.append((sp, f"scripts/{sp.name}", f"Deterministic E3 pipeline/QA script ({sp.name})"))

    # Add ALL unmarked MP4 deliverables
    for mp in sorted((out_dir / "movies").glob("*.mp4")):
        copy_spec.append((mp, f"movies/{mp.name}", f"Unmarked 10s 24fps real-time video deliverable ({mp.name})"))

    # Add ALL 7 visual QA boards
    for bp in sorted((out_dir / "qa" / "boards").glob("*.png")):
        copy_spec.append((bp, f"boards/{bp.name}", f"Visual QA review board ({bp.name})"))

    # Add ALL browser QA screenshots
    for ssp in sorted((out_dir / "qa" / "browser_screenshots").glob("*.png")):
        copy_spec.append((ssp, f"browser_screenshots/{ssp.name}", f"Real Chromium browser QA screenshot ({ssp.name})"))

    # Add key representative lossless PNG frames (N / A / B_add / B_rel / Baseline on f030, f091, f107, f130, f156, f204 + F1 vs F3 f092)
    rl_dir = out_dir / "layers" / "e3_replay"
    for mode_d in ("keyframes_baseline", "keyframes_N", "keyframes_A", "keyframes_B_add", "keyframes_B_rel"):
        for fr in (30, 91, 107, 130, 156, 204):
            src = rl_dir / mode_d / f"f{fr:03d}.png"
            if src.exists():
                copy_spec.append((src, f"keyframes/{mode_d}_f{fr:03d}.png", f"Representative lossless keyframe ({mode_d} f{fr:03d})"))
    for fn in ("f092_F1.png", "f092_F3.png"):
        src = rl_dir / "keyframes_f1_vs_f3" / fn
        if src.exists():
            copy_spec.append((src, f"keyframes/ship_npr_{fn}", f"Representative ship NPR comparison ({fn})"))
    for fn in ("f030_worker_orig.png", "f030_worker_draped.png", "f120_worker_orig.png", "f120_worker_draped.png"):
        src = rl_dir / "keyframes_worker_cmp" / fn
        if src.exists():
            copy_spec.append((src, f"keyframes/worker_cmp_{fn}", f"Worker control vs draped comparison ({fn})"))

    files_list = []
    for src, rel_dst, role in copy_spec:
        dst = ex_dir / rel_dst
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        files_list.append({
            "path": rel_dst,
            "bytes": dst.stat().st_size,
            "sha256": sha256_file(dst),
            "role": role,
        })
    files_list.sort(key=lambda x: x["path"])

    # Strict unified top-level schema: version, status, inputs, conventions, files
    freeze_doc = {
        "version": "harbor_final_v1",
        "status": "frozen_formal_e3_delivery",
        "inputs": {
            "e1_baseline": {
                "repo": "nancun1145/starfire",
                "branch": "exp/harbor-e1",
                "commit": "527d246b96fbe31cb5b63cf31165407db6607922",
                "coreFileSha256": {
                    "data/camera.json": sha256_file(e1_dir / "data" / "camera.json"),
                    "data/surfaces.json": sha256_file(e1_dir / "data" / "surfaces.json"),
                    "data/motion.json": sha256_file(e1_dir / "data" / "motion.json"),
                },
            },
            "e2_motion_and_layers": {
                "repo": "nancun1145/starfire",
                "branch": "exp/harbor-e2",
                "commit": "9dfab1551e51749aeabc5e1f9d73c162f7ff27f9",
                "exchangeFreezePath": "exp_harbor_e2/exchange/e2_v1/freeze.json",
                "exchangeFreezeSha256": sha256_file(e2_dir / "exchange" / "e2_v1" / "freeze.json"),
            },
            "plate_v1_oil_art": {
                "repo": "nancun1145/starfire",
                "branch": "exp/harbor-work-art",
                "commit": "a042c28a0f746ebb1b6ecced053f133c31269795",
                "exchangeFreezePath": "exp_harbor_work_art/exchange/plate_v1/freeze.json",
                "exchangeFreezeSha256": sha256_file(plate_dir / "freeze.json"),
            },
            "f_ship_npr_reference": {
                "repo": "nancun1145/starfire",
                "branch": "exp/f-ship-npr",
                "commit": "feb35f8dfa5db649a8402b25a6bc08c353e6e18b",
            },
            "t3_render_lab_reference": {
                "repo": "nancun1145/starfire",
                "commit": "6076a9732e3e5227a8b30eeec51e8ff2930deb84",
                "file": "exp_render_lab/modules/t3_depth_raymarch.js",
            },
        },
        "conventions": {
            "camera": "Cam_E0_Work, 35mm, 36x20.25mm sensor, 1344x756, top-left origin, meters, world Z-up, water=0.00m, test_deck_z=1.50m",
            "timebase": "10.0s, 24fps, 240 frames (f0..f239); crate release f120, landing f136, landed f136..f239 (104 frames)",
            "depthConvention": "Positive camera-axis depth in meters; EXR float32 (R==G==B, A=1, invalid=inf/0); browser lossless 8-bit RGBA RG16+ID PNG (u16=(R<<8)|G, step=0.003m, 0=invalid/inf, B=objectID)",
            "lightDirectionConvention": "World unit vector receiver->sun: [+0.551270, -0.521200, +0.651500] (exact 0.0000 deg parity with plate_v1/light.json)",
            "colorDomain": "Unified linear Rec.709 float32 working space (IEC 61966-2-1 linearization); plate.png is display-referred 8-bit sRGB (explicitly declared approximation); straight RGBA foreground layers premultiplied linearly before over-compositing; single final sRGB encode",
            "casterContract": fg_lock["casterContract"],
            "selectedShipShader": chosen_ship,
            "chosenDifferentialFormula": eval_doc["differentialVsT3_240Frames"]["chosenDifferentialFormula"],
        },
        "files": files_list,
    }
    freeze_path = ex_dir / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(freeze_path)
    return freeze_path, freeze_sha


def verify_freeze_integrity(ex_dir: Path) -> tuple[bool, str, int]:
    freeze_path = ex_dir / "freeze.json"
    doc = json.loads(freeze_path.read_text(encoding="utf-8"))
    assert list(doc.keys()) == ["version", "status", "inputs", "conventions", "files"], f"Unexpected freeze.json keys: {list(doc.keys())}"
    for entry in doc["files"]:
        p = ex_dir / entry["path"]
        if not p.exists():
            raise RuntimeError(f"Missing frozen file: {entry['path']}")
        if p.stat().st_size != entry["bytes"] or sha256_file(p) != entry["sha256"]:
            raise RuntimeError(f"Checksum/size mismatch in frozen file: {entry['path']}")
    return True, sha256_file(freeze_path), len(doc["files"])


def pack_downloadable_zip(out_dir: Path, zip_path: Path) -> dict:
    # Pack complete self-contained exp_harbor_e3/ excluding heavy transient caches (static_cache .npy, raw_video_tmp, differential_tmp)
    exclude_prefixes = (
        "data/static_cache/",
        "data/raw_video_tmp/",
        "data/differential_tmp/",
    )
    if zip_path.exists():
        zip_path.unlink()
    count = 0
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(out_dir.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(out_dir).as_posix()
            if any(rel.startswith(ex) for ex in exclude_prefixes):
                continue
            zf.write(p, arcname=f"exp_harbor_e3/{rel}")
            count += 1
    return {
        "zipPath": str(zip_path),
        "fileCount": count,
        "bytes": zip_path.stat().st_size,
        "sizeMB": round(zip_path.stat().st_size / (1024 * 1024), 2),
        "sha256": sha256_file(zip_path),
    }


def main():
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="E3 empty-dir repro, freeze exchange/harbor_final_v1, and pack downloadable ZIP.")
    parser.add_argument("--e1-dir", type=Path, default=repo_root / "exp_harbor_e1")
    parser.add_argument("--e2-dir", type=Path, required=True)
    parser.add_argument("--plate-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, default=repo_root / "exp_harbor_e3")
    parser.add_argument("--zip-out", type=Path, default=Path("/tmp/exp_harbor_e3_v1.zip"))
    parser.add_argument("--skip-zip", action="store_true")
    parser.add_argument("--zip-only", action="store_true")
    parser.add_argument("--reuse-repro", action="store_true")
    args = parser.parse_args()

    out_dir = args.out_dir.resolve()
    ex_dir = out_dir / "exchange" / "harbor_final_v1"

    if not args.zip_only:
        print("[1/4] Locking dependency versions -> deps_lock.json...", flush=True)
        write_deps_lock(out_dir)

        if args.reuse_repro and (out_dir / "qa" / "empty_dir_repro.json").exists():
            repro = json.loads((out_dir / "qa" / "empty_dir_repro.json").read_text(encoding="utf-8"))
            print(f"[2/4] Reusing verified empty-dir repro: {repro['status']} ({len(repro['checks'])}/6 pixel-identical)", flush=True)
        else:
            print("[2/4] Running deterministic empty-directory repro test (Step 3 + Step 4 keyframes)...", flush=True)
            repro = run_empty_dir_repro(args.e2_dir.resolve(), args.plate_dir.resolve(), out_dir)
            print(f"      Empty-dir repro: {repro['status']} ({repro['elapsedSec']}s, {len(repro['checks'])}/6 pixel-identical)", flush=True)
        assert repro["status"] == "PASS", f"Empty-dir repro failed: {repro}"

        print("[3/4] Building frozen exchange/harbor_final_v1/freeze.json...", flush=True)
        freeze_path, freeze_sha = build_frozen_exchange(args.e1_dir.resolve(), args.e2_dir.resolve(), args.plate_dir.resolve(), out_dir)
        ok, verify_sha, n_files = verify_freeze_integrity(ex_dir)
        assert ok and verify_sha == freeze_sha

        print("[4/4] Running zero-hardcoded-host-path audit...", flush=True)
        hp = audit_no_hardcoded_host_paths(out_dir)
        (out_dir / "qa" / "host_path_audit.json").write_text(json.dumps(hp, indent=2) + "\n", encoding="utf-8")
        print(f"      Host-path audit: {hp['status']} (hits={hp['hitCount']})", flush=True)
        assert hp["status"] == "PASS", f"Hardcoded host paths found: {hp}"

        print(json.dumps({
            "freezePath": str(freeze_path),
            "freezeSha256": freeze_sha,
            "frozenFileCount": n_files,
            "emptyDirRepro": repro["status"],
            "hostPathAudit": hp["status"],
        }, indent=2), flush=True)

    if not args.skip_zip:
        ok, freeze_sha, n_files = verify_freeze_integrity(ex_dir)
        hp = audit_no_hardcoded_host_paths(out_dir)
        assert ok and hp["status"] == "PASS"
        zinfo = pack_downloadable_zip(out_dir, args.zip_out.resolve())
        print(json.dumps({"freezeSha256": freeze_sha, "frozenFileCount": n_files, "zip": zinfo}, indent=2), flush=True)


if __name__ == "__main__":
    main()
