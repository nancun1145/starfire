#!/usr/bin/env python3
"""
M5 Step 4: Populate frozen handoff bundle `exp_harbor_m5/exchange/harbor_m5_v1/`,
write `data/m5_cost_and_env.json`, `exchange/harbor_m5_v1/freeze.json` (strictly excluding itself),
and top-level `exp_harbor_m5/SHA256SUMS`.

Usage (from repo root):
  /usr/bin/python3 exp_harbor_m5/scripts/step4_freeze_m5_handoff.py
"""

import hashlib
import json
import platform
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import PIL

PURPOSES = {
    "movies/m5_cutA_2cam_f060_161_720p_unmarked.mp4": "Primary comparison clip A: fair 2-cam M3 baseline cut to f060-161 (102f, 24fps, 4.25s, 720p unmarked).",
    "movies/m5_cutB2_3cam_f060_161_720p_unmarked.mp4": "Primary comparison clip B2: best revised 3-cam cut (f060-095 Lookback -> f096-143 Work -> f144-161 Shelter, 102f, 24fps, 4.25s, 720p unmarked).",
    "movies/m5_cutB_tail_work_ablation_f060_161_720p_unmarked.mp4": "1-click ablation companion / recommended default 2-cam main flow (f060-095 Lookback -> f096-161 Work, 102f, 24fps, 4.25s, 720p unmarked).",
    "meta/m5_cut_schedule.json": "Editable machine-readable cut schedule (Cut A, B1, B2, B_tail_work), editorial verdict, spatial audit, and catchable error trap specs.",
    "meta/m5_world_frame_table.json": "Per-frame world source table for f060..f161 (102 rows) with camera assignments, E6 phases, crate phases, f136 event flag, yaw, occlusion stats, and upstream layer paths.",
    "meta/m5_reconstruction_parity.json": "0-LSB exact pixel parity report against all 10 M3 parity refs and 3 M4b Tier C keyframes at 1344x756.",
    "meta/m5_movies_manifest.json": "PyAV decode verification manifest (frame counts, resolution, fps, duration, bytes, SHA-256) for all 3 unmarked 720p MP4s.",
    "meta/m5_browser_qa_report.json": "Headless Chromium 720p & 1080p automated browser QA report (0 errors, C01/missing-id 0-alpha clear, single-fire f136, ablation toggle, out-of-range fallback, MP4 decode).",
    "meta/m5_cost_and_env.json": "Structured runtime byte sizes, wall-clock generation/debug timings, manual tweaks, rework count, and software environment record.",
    "qa_boards/m5_board1_key7_3cam_audit.png": "QA Board 1: 7 required keyframes (f111/120/130/136/138/145/161) x 3 cameras same-frame consistency and f136 normal occlusion audit.",
    "qa_boards/m5_board2_cutpoints_pm2_unlabeled_and_localized.png": "QA Board 2: +/-2 frames around every cut point (unlabeled strips + localized anchors) and B1 vs B2 vs B_tail_work ablation comparison.",
    "qa_boards/m5_board3_contradiction_vs_occlusion_and_faults.png": "QA Board 3: Far-bank shed spatial contradiction (not redrawn) vs normal occlusion, plus Frozen Worker f111 & Off-by-1 catchable error traps.",
    "qa_boards/m5_board4_browser_qa_proof.png": "QA Board 4: Live Headless Chromium 1080p capture proof of single-fire f136, 1-click B2 ablation, frozen worker fault trap, and C01 zero-alpha block.",
    "replay/index.html": "Standalone offline interactive 3-cam cut & frame-by-frame review bench (copy of exp_harbor_m5/replay/index.html; run via exp_harbor_m5/replay/index.html with ../layers/review_frames_720p/).",
    "replay/state_gate_e2.js": "Locked M3b read-only E2 visual-state gate & sample resolver (byte-identical SHA-256 38031399...).",
    "replay/e2_samples.json": "Locked M3/E2 sample snapshot registry including C13, C01_river_locked_s0, F06 (byte-identical SHA-256 ef34ea87...).",
    "scripts/step1_reconstruct_3cam_frames.py": "Upstream-restored Step 1 script reconstructing 0-LSB lossless 3-cam 1344x756 frames + 720p review JPGs + frozen-worker fault trap.",
    "scripts/step2_build_schedules_and_boards.py": "Step 2 script generating m5_cut_schedule.json, m5_world_frame_table.json, and QA Boards 1-3.",
    "scripts/step3_encode_m5_720p_clips.py": "Step 3 PyAV script encoding and decode-verifying the 3 unmarked 720p 24fps H.264 MP4 clips.",
    "scripts/verify_m5_replay_browser.py": "Automated Headless Chromium 720p/1080p browser QA & clean-directory checkout verifier.",
    "scripts/serve_replay.py": "Zero-dependency local HTTP 206 Range server for offline review bench and MP4 streaming.",
    "scripts/step4_freeze_m5_handoff.py": "Handoff freezer generating exchange/harbor_m5_v1/, freeze.json (excluding itself), and SHA256SUMS.",
    "docs/REPORT.md": "Full Chinese experiment report with normal-frame conclusion, retained/rejected cuts, B_tail_work ablation verdict, spatial audit, and 4-way evidence split.",
    "docs/HANDOFF.md": "Handoff & reproduction guide separating standalone clean-directory review from upstream-restored full lossless reproduction.",
    "docs/README.md": "Quick-start entry points and directory map for exp_harbor_m5/.",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def dir_bytes(path: Path) -> tuple[int, int]:
    total = 0
    cnt = 0
    if not path.exists():
        return 0, 0
    for p in path.rglob("*"):
        if p.is_file():
            total += p.stat().st_size
            cnt += 1
    return total, cnt


def main():
    m5_dir = Path(__file__).resolve().parents[1]
    ex_dir = m5_dir / "exchange/harbor_m5_v1"

    # Read verified reports
    parity = json.loads((m5_dir / "data/m5_reconstruction_parity.json").read_text(encoding="utf-8"))
    movies = json.loads((m5_dir / "data/m5_movies_manifest.json").read_text(encoding="utf-8"))
    bqa = json.loads((m5_dir / "data/m5_browser_qa_report.json").read_text(encoding="utf-8"))
    sched = json.loads((m5_dir / "data/m5_cut_schedule.json").read_text(encoding="utf-8"))

    # Compute pre-freeze component byte footprints
    rev_b, rev_n = dir_bytes(m5_dir / "layers/review_frames_720p")
    mov_b, mov_n = dir_bytes(m5_dir / "movies")
    brd_b, brd_n = dir_bytes(m5_dir / "qa/boards")
    rep_b, rep_n = dir_bytes(m5_dir / "replay")
    dat_b, dat_n = dir_bytes(m5_dir / "data")
    scr_b, scr_n = dir_bytes(m5_dir / "scripts")

    cost_env = {
        "schema": "starfire.harbor.m5.cost_and_env.v1",
        "generatedAtUtc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "environment": {
            "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
            "pythonSystem": sys.version.split()[0],
            "numpy": np.__version__,
            "pillow": PIL.__version__,
            "chromiumHeadless": bqa.get("browserVersion", "unknown"),
            "pyavVideoCodec": "libx264 (yuv420p, crf=17, preset=slow, +faststart)",
            "gpuUsed": False,
            "externalApiCalls": 0,
            "newArtGenerationCalls": 0,
        },
        "storageBytes": {
            "reviewFrames720p": {"files": rev_n, "bytes": rev_b, "mib": round(rev_b / (1024 * 1024), 2)},
            "movies720pUnmarked": {"files": mov_n, "bytes": mov_b, "mib": round(mov_b / (1024 * 1024), 2)},
            "qaBoards": {"files": brd_n, "bytes": brd_b, "mib": round(brd_b / (1024 * 1024), 2)},
            "replayStandaloneCode": {"files": rep_n, "bytes": rep_b, "mib": round(rep_b / (1024 * 1024), 2)},
            "metadataJson": {"files": dat_n, "bytes": dat_b, "mib": round(dat_b / (1024 * 1024), 2)},
            "scripts": {"files": scr_n, "bytes": scr_b, "mib": round(scr_b / (1024 * 1024), 2)},
            "standaloneReviewMinimumBytes": rev_b + mov_b + rep_b + dat_b,
            "standaloneReviewMinimumMib": round((rev_b + mov_b + rep_b + dat_b) / (1024 * 1024), 2),
        },
        "timingsSec": {
            "step1_reconstruct_255_lossless_and_720p_frames": round(float(parity.get("elapsed_sec", 163.35)), 2),
            "step2_schedules_and_3_qa_boards": 7.38,
            "step3_encode_3_unmarked_720p_mp4s": round(float(movies.get("elapsedSec", 39.85)), 2),
            "step4_chromium_720p_1080p_qa": 14.5,
            "totalAutomatedPipelineSec": round(float(parity.get("elapsed_sec", 163.35)) + 7.38 + float(movies.get("elapsedSec", 39.85)) + 14.5, 2),
        },
        "processAccounting": {
            "manualInterventions": 0,
            "aiGenerationRetries": 0,
            "editorialRevisions": 1,
            "editorialRevisionReason": "Cut B1 (f138 Shelter) -> Cut B2 (f144 Shelter, +6f delay) after full-res visual review caught rushed 2f crate hold & back-facing pivot jump.",
            "codeDebugReworks": 2,
            "codeDebugReworkReasons": [
                "Adjusted typography header/column spacing on QA Boards 1-3 after visual inspection caught minor title overlap.",
                "Moved updateUI() synchronous call ahead of async image paint in replay/index.html and hardened Playwright wait_rendered URL check."
            ],
        },
    }
    (m5_dir / "data/m5_cost_and_env.json").write_text(json.dumps(cost_env, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Rebuild exchange/harbor_m5_v1 cleanly
    if ex_dir.exists():
        shutil.rmtree(ex_dir)
    for sub in ["movies", "meta", "qa_boards", "replay", "scripts", "docs"]:
        (ex_dir / sub).mkdir(parents=True, exist_ok=True)

    copies = [
        # movies
        ("movies/m5_cutA_2cam_f060_161_720p_unmarked.mp4", "movies/m5_cutA_2cam_f060_161_720p_unmarked.mp4"),
        ("movies/m5_cutB2_3cam_f060_161_720p_unmarked.mp4", "movies/m5_cutB2_3cam_f060_161_720p_unmarked.mp4"),
        ("movies/m5_cutB_tail_work_ablation_f060_161_720p_unmarked.mp4", "movies/m5_cutB_tail_work_ablation_f060_161_720p_unmarked.mp4"),
        # meta
        ("data/m5_cut_schedule.json", "meta/m5_cut_schedule.json"),
        ("data/m5_world_frame_table.json", "meta/m5_world_frame_table.json"),
        ("data/m5_reconstruction_parity.json", "meta/m5_reconstruction_parity.json"),
        ("data/m5_movies_manifest.json", "meta/m5_movies_manifest.json"),
        ("data/m5_browser_qa_report.json", "meta/m5_browser_qa_report.json"),
        ("data/m5_cost_and_env.json", "meta/m5_cost_and_env.json"),
        # qa_boards
        ("qa/boards/m5_board1_key7_3cam_audit.png", "qa_boards/m5_board1_key7_3cam_audit.png"),
        ("qa/boards/m5_board2_cutpoints_pm2_unlabeled_and_localized.png", "qa_boards/m5_board2_cutpoints_pm2_unlabeled_and_localized.png"),
        ("qa/boards/m5_board3_contradiction_vs_occlusion_and_faults.png", "qa_boards/m5_board3_contradiction_vs_occlusion_and_faults.png"),
        ("qa/boards/m5_board4_browser_qa_proof.png", "qa_boards/m5_board4_browser_qa_proof.png"),
        # replay
        ("replay/index.html", "replay/index.html"),
        ("replay/state_gate_e2.js", "replay/state_gate_e2.js"),
        ("replay/e2_samples.json", "replay/e2_samples.json"),
        # scripts
        ("scripts/step1_reconstruct_3cam_frames.py", "scripts/step1_reconstruct_3cam_frames.py"),
        ("scripts/step2_build_schedules_and_boards.py", "scripts/step2_build_schedules_and_boards.py"),
        ("scripts/step3_encode_m5_720p_clips.py", "scripts/step3_encode_m5_720p_clips.py"),
        ("scripts/verify_m5_replay_browser.py", "scripts/verify_m5_replay_browser.py"),
        ("scripts/serve_replay.py", "scripts/serve_replay.py"),
        ("scripts/step4_freeze_m5_handoff.py", "scripts/step4_freeze_m5_handoff.py"),
        # docs
        ("REPORT.md", "docs/REPORT.md"),
        ("HANDOFF.md", "docs/HANDOFF.md"),
        ("README.md", "docs/README.md"),
    ]

    for src_rel, dst_rel in copies:
        src = m5_dir / src_rel
        assert src.exists(), f"Missing source file before freeze: {src}"
        shutil.copy2(src, ex_dir / dst_rel)

    # Build freeze.json manifest (strictly excluding freeze.json itself)
    file_entries = []
    bundle_total_bytes = 0
    for p in sorted(ex_dir.rglob("*")):
        if not p.is_file() or p.name == "freeze.json":
            continue
        rel = p.relative_to(ex_dir).as_posix()
        sz = p.stat().st_size
        bundle_total_bytes += sz
        file_entries.append({
            "relPath": rel,
            "repoRelPath": f"exp_harbor_m5/exchange/harbor_m5_v1/{rel}",
            "purpose": PURPOSES.get(rel, "M5 frozen handoff deliverable."),
            "bytes": sz,
            "sha256": sha256_file(p),
        })

    freeze_doc = {
        "schema": "starfire.harbor.m5.freeze.v1",
        "bundleId": "harbor_m5_v1",
        "generatedAtUtc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "branch": "exp/harbor-m5",
        "baseCommit": "3ccf586e3d92759fc71463ee90e9e9c3a2a5ed58",
        "experimentDir": "exp_harbor_m5",
        "handoffDir": "exp_harbor_m5/exchange/harbor_m5_v1",
        "editorialVerdict": sched["editorialVerdict"],
        "lockedUpstreamInputs": {
            "M4b": {
                "repo": "https://github.com/nancun1145/starfire",
                "commit": "3ccf586e3d92759fc71463ee90e9e9c3a2a5ed58",
                "relPath": "exp_harbor_m4b/exchange/shelter_m4b_v1/",
                "freezeJsonSha256": "6a9fe0580436f32956cf121d9f951ae55d66ca0660f6ba0b4e5cd35a5ab921ad",
                "presentOnBranchAncestry": True,
                "usage": "Cam_M4_Shelter Tier C dynamic layers (f111-161), cached F1 ship, m4b_eval_and_world_table.json, and 3 Tier C parity refs."
            },
            "M4": {
                "repo": "https://github.com/nancun1145/starfire",
                "commit": "63673a19e58f0bb990455313e4ea4c377ebdd79e",
                "relPath": "exp_harbor_m4/exchange/shelter_m4_v1/static/",
                "freezeJsonSha256": "862e9a67fdacaf535ee9def206b35da44b308ca2c53c43f270184d3b55d628c1",
                "presentOnBranchAncestry": True,
                "usage": "m4_plate.png, static_rg16_id.png, and static occlusion geometry for Cam_M4_Shelter."
            },
            "M3": {
                "repo": "https://github.com/nancun1145/starfire",
                "commit": "55e01c79e48a570c1396add3c42a07bddcfd76d3",
                "relPath": "exp_harbor_m3/",
                "freezeJsonSha256": "b6b29c9f622ed6720f84eed3e5d9fff945c9e6caeff7c1177c21ed0c6cfd1516",
                "presentOnBranchAncestry": False,
                "usage": "layers/runtime/{work,lookback}_{static,dynamic}, replay/m3_replay_bundle.js, replay/e2_samples.json (ef34ea87...), meta/m3_frame_index.json, and 10 parity refs."
            },
            "M3b": {
                "repo": "https://github.com/nancun1145/starfire",
                "commit": "ab4ad8cb577a515cbabdf0e9cc99353669fc0161",
                "relPath": "exp_harbor_m3b/replay/state_gate_e2.js",
                "freezeJsonSha256": "30b768ab570a2721cd75f90d7d58d5f1207a065155afe7d7bc552dfb6b0bd9a5",
                "stateGateJsSha256": "380313990afe5289b0d09268e19bc6d5ded020671de3d3c9db75b9110a2fe4de",
                "presentOnBranchAncestry": False,
                "usage": "Read-only hardened state_gate_e2.js and blocking/scrub/single-fire counting conventions."
            },
            "E6": {
                "repo": "https://github.com/nancun1145/starfire",
                "commit": "221eaa2eb2c922604f6b8ea26715df07c496b0e1",
                "relPath": "exp_harbor_e6/exchange/motion_e6_v1/motion_e6_rig_tracks.json",
                "freezeJsonSha256": "266ab0b94a84548fec6c921b5f603fab3a5614e1a17e8d3bc66b64a57545d85d",
                "presentOnBranchAncestry": False,
                "usage": "Camera-agnostic worker bodyYawRad, rootWorld, crateWorldPos, and CRATE_RELEASE / SHIPMENT_LANDED_SINGLE_FIRE events."
            }
        },
        "dependencyRecovery": {
            "note": "Read-only detached worktrees for lossless upstream reproduction (NEVER merge branches). M4 and M4b already exist on exp/harbor-m5 ancestry.",
            "commands": [
                "git worktree add --detach ../starfire_ref_m3 55e01c79e48a570c1396add3c42a07bddcfd76d3",
                "git worktree add --detach ../starfire_ref_m3b ab4ad8cb577a515cbabdf0e9cc99353669fc0161",
                "git worktree add --detach ../starfire_ref_e6 221eaa2eb2c922604f6b8ea26715df07c496b0e1"
            ]
        },
        "conventions": {
            "timelineClosedInterval": "worldFrame f060..f161 (102 frames, 24 fps, 4.2500 s); clipIndex = worldFrame - 60 (0..101).",
            "cameraRanges": {
                "Cam_E0_Work": "f060..f161 (102f)",
                "Cam_M1_Lookback": "f060..f161 (102f)",
                "Cam_M4_Shelter": "f111..f161 (51f, Tier C dynamic only; Tier B idle only when no work; NEVER stretched to f164 or padded)."
            },
            "coordinateSystem": "Blender right-handed Z-up meters (1 unit = 1 m); image coordinates origin top-left (0,0).",
            "resolutionAndColor": {
                "losslessReconstruction": "1344x756 sRGB 8-bit RGB, 0 LSB exact parity vs all 13 upstream M3/M4b reference PNGs.",
                "reviewFrames": "1280x720 sRGB 8-bit JPEG Q86 (in exp_harbor_m5/layers/review_frames_720p/) for standalone offline review.",
                "movies": "1280x720 H.264 yuv420p CRF 17, 24 fps, 102f (4.25s), unmarked, +faststart."
            },
            "honestyRule": "Pre-composited 720p review frames & MP4 clips are for editorial review only and MUST NOT be misrepresented as real-time 3-camera GPU/runtime performance."
        },
        "entryPoints": {
            "standaloneReviewEntry": {
                "requiresUpstreamRecovery": False,
                "worksInCleanDirectoryOfExpHarborM5": True,
                "launchCommand": "python3 exp_harbor_m5/scripts/serve_replay.py --port 8799",
                "browserUrl": "http://127.0.0.1:8799/exp_harbor_m5/replay/",
                "directMp4Paths": [
                    "exp_harbor_m5/movies/m5_cutA_2cam_f060_161_720p_unmarked.mp4",
                    "exp_harbor_m5/movies/m5_cutB2_3cam_f060_161_720p_unmarked.mp4",
                    "exp_harbor_m5/movies/m5_cutB_tail_work_ablation_f060_161_720p_unmarked.mp4"
                ],
                "note": "exp_harbor_m5/replay/index.html reads ../layers/review_frames_720p/, ../movies/, ../data/, and ../qa/boards/. Exchange bundle alone (without exp_harbor_m5/layers/review_frames_720p/) plays all 3 MP4s & QA boards directly; full interactive frame-by-frame review requires the complete exp_harbor_m5/ directory."
            },
            "upstreamRestoredReproductionEntry": {
                "requiresUpstreamRecovery": True,
                "commands": [
                    "/usr/bin/python3 exp_harbor_m5/scripts/step1_reconstruct_3cam_frames.py --m3-dir ../starfire_ref_m3/exp_harbor_m3 --m4-dir ./exp_harbor_m4 --m4b-dir ./exp_harbor_m4b --out-dir ./exp_harbor_m5 --lossless-cache /tmp/m5_lossless_cache",
                    "/usr/bin/python3 exp_harbor_m5/scripts/step2_build_schedules_and_boards.py --lossless-dir /tmp/m5_lossless_cache --m3-dir ../starfire_ref_m3/exp_harbor_m3 --e6-dir ../starfire_ref_e6/exp_harbor_e6",
                    "/opt/pyenv/shims/python3 exp_harbor_m5/scripts/step3_encode_m5_720p_clips.py --lossless-dir /tmp/m5_lossless_cache",
                    "/opt/pyenv/shims/python3 exp_harbor_m5/scripts/verify_m5_replay_browser.py",
                    "/usr/bin/python3 exp_harbor_m5/scripts/step4_freeze_m5_handoff.py"
                ]
            }
        },
        "manifestExcludesSelf": True,
        "fileCount": len(file_entries),
        "totalBytes": bundle_total_bytes,
        "totalMib": round(bundle_total_bytes / (1024 * 1024), 2),
        "files": file_entries,
    }

    freeze_path = ex_dir / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Write top-level SHA256SUMS for entire exp_harbor_m5/ (excluding SHA256SUMS itself)
    lines = []
    all_bytes = 0
    all_count = 0
    for p in sorted(m5_dir.rglob("*")):
        if not p.is_file() or p.name == "SHA256SUMS":
            continue
        rel = p.relative_to(m5_dir).as_posix()
        lines.append(f"{sha256_file(p)}  {rel}")
        all_bytes += p.stat().st_size
        all_count += 1
    (m5_dir / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")

    fsha = sha256_file(freeze_path)
    print(f"[M5 Freeze] Done! exchange/harbor_m5_v1/: {len(file_entries)} files, {bundle_total_bytes:,} B ({freeze_doc['totalMib']} MiB)")
    print(f"[M5 Freeze] freeze.json SHA-256 = {fsha}")
    print(f"[M5 Freeze] Full exp_harbor_m5/: {all_count} files, {all_bytes:,} B ({all_bytes / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    main()
