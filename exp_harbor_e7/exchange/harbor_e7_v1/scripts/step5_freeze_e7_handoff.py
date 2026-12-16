#!/usr/bin/env python3
"""
E7 Step 5: Freeze handoff bundle `exp_harbor_e7/exchange/harbor_e7_v1/`,
write `data/e7_cost_and_env.json`, `exchange/harbor_e7_v1/freeze.json` (strictly excluding itself),
and top-level `exp_harbor_e7/SHA256SUMS`.

Usage (/usr/bin/python3):
  /usr/bin/python3 exp_harbor_e7/scripts/step5_freeze_e7_handoff.py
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


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def dir_bytes(path: Path) -> tuple[int, int]:
    if not path.exists():
        return 0, 0
    files = [p for p in path.rglob("*") if p.is_file()]
    return sum(p.stat().st_size for p in files), len(files)


def purpose_for_rel(rel: str) -> str:
    if rel.startswith("layers/role2_work/rgba/"):
        return "Cam_E0_Work tight-ROI Role 2 F1 straight-sRGB RGBA runtime frame."
    if rel.startswith("layers/role2_work/rg16_id/"):
        return "Cam_E0_Work tight-ROI 0-AA RG16+ID runtime depth/ID frame (depthStepM=0.003, IDs 101..108)."
    if rel.startswith("layers/role2_work/deck_t3_alpha/"):
        return "Cam_E0_Work updated T3 analytical deck shadow alpha reflecting Role 2 hat/apron/mallet silhouette."
    if rel.startswith("layers/role2_lookback/rgba/"):
        return "Cam_M1_Lookback tight-ROI Role 2 F1 straight-sRGB RGBA runtime frame."
    if rel.startswith("layers/role2_lookback/rg16_id/"):
        return "Cam_M1_Lookback tight-ROI 0-AA RG16+ID runtime depth/ID frame."
    if rel.startswith("layers/role2_lookback/deck_t3_alpha/"):
        return "Cam_M1_Lookback Cycles raytraced differential T3 deck shadow alpha."
    fixed = {
        "scene/scene_e7_second_role.blend": "Editable Blender 4.0.2 master scene with unmodified 26-bone E2_WorkerRig + 17 E5_Base_* + 6 new E7_Role2_* modules + 60f E7_Role2Action + dual cameras.",
        "movies/e7_role2_work_f000_059_720p_unmarked.mp4": "Cam_E0_Work Role 2 unmarked 720p 24fps 60f (2.50s) H.264 clip.",
        "movies/e7_role2_lookback_f000_059_720p_unmarked.mp4": "Cam_M1_Lookback Role 2 unmarked 720p 24fps 60f (2.50s) H.264 clip.",
        "meta/e7_geometry_and_contact_audit.json": "3D zero-drift reuse proof, 60f hand-mallet SDF contact, apron-leg clip audit, sole ground contact, and foot holds.",
        "meta/e7_gray_silhouette_metrics.json": "Cam_E0_Work native-scale gray silhouette bbox, opaque area & top-20% head/hat width ratios vs E5 Porter.",
        "meta/e7_role2_layers_manifest.json": "Per-frame tight ROI, opaque pixel count, mean luma & runtime byte totals for both cameras.",
        "meta/e7_full_qa_audit.json": "Full QA metrics: E6-standard stance foot-slip, luma redline, temporal jitter, 0-LSB layer-off, dual co-presence f111/136/161, and 2 error traps.",
        "meta/e7_reuse_savings_ledger.json": "Structured E5-vs-E7 reuse savings ledger and Roles 3-5 scaling bottleneck & manual-review joint analysis.",
        "meta/e7_movies_manifest.json": "PyAV decode-verified metadata & SHA-256 for both unmarked 720p MP4 clips.",
        "meta/e7_browser_qa_report.json": "Headless Chromium 720p & 1080p automated review bench QA report (0 errors, C01/missing-id 0-alpha clear, simDispatch=0).",
        "meta/e7_cost_and_env.json": "Structured runtime byte sizes, wall-clock generation/debug timings, manual tweaks, rework count, and software environment.",
        "qa_boards/e7_board1_gray_silhouette_audit.png": "QA Board 1: Step-1 gray-clay silhouette comparison (E5 Porter vs E7 Carpenter at 1x Work pixels + 4-view close turnaround).",
        "qa_boards/e7_board2_dualcam_f1_keyframes.png": "QA Board 2: Dual-camera F1 painterly integration keyframes (Work & Lookback + close-up crops + T3 shadows).",
        "qa_boards/e7_board3_dual_copresence_f111_136_161.png": "QA Board 3: Dual-character co-presence (E6 Porter + E7 Carpenter on f111/136/161, >4.1m apart, max() shadow union).",
        "qa_boards/e7_board4_error_traps_and_metrics.png": "QA Board 4: Machine-catchable error traps (stale depth/shadow & +140mm detached mallet) + quantitative gate summary.",
        "qa_boards/e7_board5_browser_qa_proof.png": "QA Board 5: Live Headless Chromium 1080p verification proof of review bench, co-presence, fault trap & C01 clear.",
        "replay/index.html": "Standalone offline interactive E7 review bench (copy of exp_harbor_e7/replay/index.html).",
        "replay/state_gate_e2.js": "Locked M3b read-only E2 visual-state gate (SHA-256 38031399...).",
        "replay/e2_samples.json": "Locked M3/E2 sample snapshot registry (SHA-256 ef34ea87...).",
        "docs/REPORT.md": "Full Chinese E7 experiment report with normal-frame conclusion, E5-vs-E7 savings ledger, Roles 3-5 bottleneck & 4-way evidence split.",
        "docs/HANDOFF.md": "Handoff & reproduction guide separating standalone clean-directory review from upstream-restored full reproduction.",
        "docs/README.md": "Quick-start review entry points and directory map for exp_harbor_e7/.",
    }
    return fixed.get(rel, "E7 reproducible build / audit / freeze script.")


def main():
    e7_dir = Path(__file__).resolve().parents[1]
    ex_dir = e7_dir / "exchange/harbor_e7_v1"

    geom = json.loads((e7_dir / "data/e7_geometry_and_contact_audit.json").read_text(encoding="utf-8"))
    layers_m = json.loads((e7_dir / "data/e7_role2_layers_manifest.json").read_text(encoding="utf-8"))
    movies = json.loads((e7_dir / "data/e7_movies_manifest.json").read_text(encoding="utf-8"))
    bqa = json.loads((e7_dir / "data/e7_browser_qa_report.json").read_text(encoding="utf-8"))
    ledger = json.loads((e7_dir / "data/e7_reuse_savings_ledger.json").read_text(encoding="utf-8"))

    rw_b, rw_n = dir_bytes(e7_dir / "layers/role2_work")
    rl_b, rl_n = dir_bytes(e7_dir / "layers/role2_lookback")
    rev_b, rev_n = dir_bytes(e7_dir / "layers/review_frames_720p")
    mov_b, mov_n = dir_bytes(e7_dir / "movies")
    brd_b, brd_n = dir_bytes(e7_dir / "qa/boards")
    rep_b, rep_n = dir_bytes(e7_dir / "replay")
    dat_b, dat_n = dir_bytes(e7_dir / "data")
    scr_b, scr_n = dir_bytes(e7_dir / "scripts")
    scn_b, scn_n = dir_bytes(e7_dir / "scene")

    cost_env = {
        "schema": "starfire.harbor.e7.cost_and_env.v1",
        "generatedAtUtc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "environment": {
            "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
            "blender": "4.0.2 (CPU Cycles, no GPU)",
            "pythonSystem": sys.version.split()[0],
            "numpy": np.__version__,
            "pillow": PIL.__version__,
            "chromiumHeadless": bqa.get("browserVersion", "unknown"),
            "pyavVideoCodec": "libx264 (yuv420p, crf=17, preset=slow, +faststart)",
            "externalApiCalls": 0,
            "newAiArtCalls": 0,
        },
        "storageBytes": {
            "role2WorkRuntime60f": {"files": rw_n, "bytes": rw_b, "mib": round(rw_b / 1048576, 2)},
            "role2LookbackRuntime60f": {"files": rl_n, "bytes": rl_b, "mib": round(rl_b / 1048576, 2)},
            "role2DualCamRuntimeTotal": {"files": rw_n + rl_n, "bytes": rw_b + rl_b, "mib": round((rw_b + rl_b) / 1048576, 2)},
            "reviewFrames720p": {"files": rev_n, "bytes": rev_b, "mib": round(rev_b / 1048576, 2)},
            "movies720pUnmarked": {"files": mov_n, "bytes": mov_b, "mib": round(mov_b / 1048576, 2)},
            "qaBoards": {"files": brd_n, "bytes": brd_b, "mib": round(brd_b / 1048576, 2)},
            "sceneBlend": {"files": scn_n, "bytes": scn_b, "mib": round(scn_b / 1048576, 2)},
            "replayStandaloneCode": {"files": rep_n, "bytes": rep_b, "mib": round(rep_b / 1048576, 2)},
            "metadataJson": {"files": dat_n, "bytes": dat_b, "mib": round(dat_b / 1048576, 2)},
            "scripts": {"files": scr_n, "bytes": scr_b, "mib": round(scr_b / 1048576, 2)},
        },
        "timingsSec": {
            "step1_build_role2_and_gray_audit_round1": 16.71,
            "step1_build_role2_and_gray_audit_round2_final": geom.get("step1BuildAndGrayElapsedSec", 16.58),
            "step2_render_60f_dualcam_rgba_rg16_sunvis_and_fault": ledger["comparison"]["E7_second_role_carpenter"]["dualCam60fRenderSec"],
            "step3_pack_composite_copresence_and_boards": 85.53,
            "step4_encode_2_unmarked_720p_mp4s": movies.get("elapsedSec", 15.85),
            "step5_chromium_720p_1080p_qa": 13.5,
            "singlePassProductionPipelineSec": round(
                geom.get("step1BuildAndGrayElapsedSec", 16.58)
                + ledger["comparison"]["E7_second_role_carpenter"]["dualCam60fRenderSec"]
                + 85.53
                + movies.get("elapsedSec", 15.85)
                + 13.5,
                2,
            ),
        },
        "processAccounting": {
            "humanManualInterventions": 0,
            "modelingAndPoseIterations": 2,
            "modelingReworkReason": "Round 1 gray-silhouette & 3D audit caught +49.56mm stance foot lift from pelvis reach cap, sideways mallet orientation, and slightly wide rear under-tunic hem -> Round 2 fixed all 3 cleanly (sole delta 0.006mm, vertical mallet arc, sleek back hem).",
            "scriptDebugReworks": 2,
            "scriptDebugReworkReasons": [
                "Aligned m3_replay_bundle.js parser regex to window.__M3_BUNDLE__ and M3 berthed ship asset frame to f092.",
                "Shortened Board 1/Board 4 tile captions by 4 chars for crisp visual spacing."
            ],
        },
    }
    (e7_dir / "data/e7_cost_and_env.json").write_text(json.dumps(cost_env, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Cleanly remove temporary gray_audit PNGs if any so repo stays super crisp (keep only formal boards!)
    gray_tmp = e7_dir / "qa/gray_audit"
    if gray_tmp.exists():
        shutil.rmtree(gray_tmp)

    # Rebuild exchange/harbor_e7_v1/
    if ex_dir.exists():
        shutil.rmtree(ex_dir)
    for sub in ["scene", "movies", "meta", "qa_boards", "replay", "scripts", "docs"]:
        (ex_dir / sub).mkdir(parents=True, exist_ok=True)

    # Copy compact runtime layers (1.23 MiB total) so handoff bundle is directly usable by runtime integrators!
    shutil.copytree(e7_dir / "layers/role2_work", ex_dir / "layers/role2_work")
    shutil.copytree(e7_dir / "layers/role2_lookback", ex_dir / "layers/role2_lookback")

    single_copies = [
        ("scene/scene_e7_second_role.blend", "scene/scene_e7_second_role.blend"),
        ("movies/e7_role2_work_f000_059_720p_unmarked.mp4", "movies/e7_role2_work_f000_059_720p_unmarked.mp4"),
        ("movies/e7_role2_lookback_f000_059_720p_unmarked.mp4", "movies/e7_role2_lookback_f000_059_720p_unmarked.mp4"),
        ("data/e7_geometry_and_contact_audit.json", "meta/e7_geometry_and_contact_audit.json"),
        ("data/e7_gray_silhouette_metrics.json", "meta/e7_gray_silhouette_metrics.json"),
        ("data/e7_role2_layers_manifest.json", "meta/e7_role2_layers_manifest.json"),
        ("data/e7_full_qa_audit.json", "meta/e7_full_qa_audit.json"),
        ("data/e7_reuse_savings_ledger.json", "meta/e7_reuse_savings_ledger.json"),
        ("data/e7_movies_manifest.json", "meta/e7_movies_manifest.json"),
        ("data/e7_browser_qa_report.json", "meta/e7_browser_qa_report.json"),
        ("data/e7_cost_and_env.json", "meta/e7_cost_and_env.json"),
        ("qa/boards/e7_board1_gray_silhouette_audit.png", "qa_boards/e7_board1_gray_silhouette_audit.png"),
        ("qa/boards/e7_board2_dualcam_f1_keyframes.png", "qa_boards/e7_board2_dualcam_f1_keyframes.png"),
        ("qa/boards/e7_board3_dual_copresence_f111_136_161.png", "qa_boards/e7_board3_dual_copresence_f111_136_161.png"),
        ("qa/boards/e7_board4_error_traps_and_metrics.png", "qa_boards/e7_board4_error_traps_and_metrics.png"),
        ("qa/boards/e7_board5_browser_qa_proof.png", "qa_boards/e7_board5_browser_qa_proof.png"),
        ("replay/index.html", "replay/index.html"),
        ("replay/state_gate_e2.js", "replay/state_gate_e2.js"),
        ("replay/e2_samples.json", "replay/e2_samples.json"),
        ("scripts/step1_build_e7_role2_and_gray_audit.py", "scripts/step1_build_e7_role2_and_gray_audit.py"),
        ("scripts/step1b_make_gray_silhouette_board.py", "scripts/step1b_make_gray_silhouette_board.py"),
        ("scripts/step2_render_e7_dualcam_f1.py", "scripts/step2_render_e7_dualcam_f1.py"),
        ("scripts/step3_pack_composite_and_audit_e7.py", "scripts/step3_pack_composite_and_audit_e7.py"),
        ("scripts/step4_encode_e7_720p_clips.py", "scripts/step4_encode_e7_720p_clips.py"),
        ("scripts/verify_e7_replay_browser.py", "scripts/verify_e7_replay_browser.py"),
        ("scripts/serve_replay.py", "scripts/serve_replay.py"),
        ("scripts/step5_freeze_e7_handoff.py", "scripts/step5_freeze_e7_handoff.py"),
        ("REPORT.md", "docs/REPORT.md"),
        ("HANDOFF.md", "docs/HANDOFF.md"),
        ("README.md", "docs/README.md"),
    ]
    for s_rel, d_rel in single_copies:
        src = e7_dir / s_rel
        assert src.exists(), f"Missing {src}"
        shutil.copy2(src, ex_dir / d_rel)

    file_entries = []
    bundle_bytes = 0
    for p in sorted(ex_dir.rglob("*")):
        if not p.is_file() or p.name == "freeze.json":
            continue
        rel = p.relative_to(ex_dir).as_posix()
        sz = p.stat().st_size
        bundle_bytes += sz
        file_entries.append({
            "relPath": rel,
            "repoRelPath": f"exp_harbor_e7/exchange/harbor_e7_v1/{rel}",
            "purpose": purpose_for_rel(rel),
            "bytes": sz,
            "sha256": sha256_file(p),
        })

    freeze_doc = {
        "schema": "starfire.harbor.e7.freeze.v1",
        "bundleId": "harbor_e7_v1",
        "generatedAtUtc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "branch": "exp/harbor-e7",
        "baseCommit": "4f3ab5e14198159aa823f7c2eb2ee277c08cce16",
        "experimentDir": "exp_harbor_e7",
        "handoffDir": "exp_harbor_e7/exchange/harbor_e7_v1",
        "secondRoleIdentity": "河港围裙木匠 (Dockyard Apron Carpenter): 6 E7_Role2_* modules on strictly unmodified 26-bone E2_WorkerRig + 17 E5_Base_* (1.7400 m).",
        "lockedUpstreamInputs": {
            "E5": {
                "repo": "https://github.com/nancun1145/starfire",
                "commit": "41dbe3a21f3f94d7215de690f44ecbf0f21b7f07",
                "relPath": "exp_harbor_e5/",
                "freezeJsonSha256": "793b5b849f1da15fb8f0ba77d4083f8a26cae8a6c855713eef078bf682a8cc4d",
                "usage": "Unmodified 26-bone E2_WorkerRig, 17 E5_Base_* body meshes (1.7400 m, pass_index 102..107), F1 analytical shader kernel & first-build cost baseline."
            },
            "E6": {
                "repo": "https://github.com/nancun1145/starfire",
                "commit": "221eaa2eb2c922604f6b8ea26715df07c496b0e1",
                "relPath": "exp_harbor_e6/exchange/motion_e6_v1/",
                "freezeJsonSha256": "266ab0b94a84548fec6c921b5f603fab3a5614e1a17e8d3bc66b64a57545d85d",
                "usage": "scene_e6_motion.blend, foot-lock 2-bone IK methodology, stance foot-slip metric, and locked Porter trajectory for f111/136/161 dual co-presence."
            },
            "M1b": {
                "repo": "https://github.com/nancun1145/starfire",
                "commit": "58be51168c2d30f4ef295117f5536641922d4895",
                "relPath": "exp_harbor_m1b/exchange/work_bridge_m1b_v1/static/",
                "freezeJsonSha256": "a77dfe634119f1138ae13baf29a4d4381dde7e6515113063c13383aba4d3267a",
                "usage": "Locked bridged Work plate & static occlusion masks (read via M3 runtime pack)."
            },
            "M3": {
                "repo": "https://github.com/nancun1145/starfire",
                "commit": "55e01c79e48a570c1396add3c42a07bddcfd76d3",
                "relPath": "exp_harbor_m3/",
                "freezeJsonSha256": "b6b29c9f622ed6720f84eed3e5d9fff945c9e6caeff7c1177c21ed0c6cfd1516",
                "usage": "Cam_E0_Work & Cam_M1_Lookback static plates/RG16/masks, water/ship/porter/crate runtime layers, and T3 deck shadow conventions."
            },
            "M3b": {
                "repo": "https://github.com/nancun1145/starfire",
                "commit": "ab4ad8cb577a515cbabdf0e9cc99353669fc0161",
                "relPath": "exp_harbor_m3b/replay/state_gate_e2.js",
                "freezeJsonSha256": "30b768ab570a2721cd75f90d7d58d5f1207a065155afe7d7bc552dfb6b0bd9a5",
                "stateGateJsSha256": "380313990afe5289b0d09268e19bc6d5ded020671de3d3c9db75b9110a2fe4de",
                "usage": "Hardened read-only E2 visual-state gate & C01/missing-id clear enforcement."
            },
            "M5": {
                "repo": "https://github.com/nancun1145/starfire",
                "commit": "4f3ab5e14198159aa823f7c2eb2ee277c08cce16",
                "relPath": "exp_harbor_m5/exchange/harbor_m5_v1/meta/",
                "freezeJsonSha256": "1e03d4d8ae0a5a696e831099a45649a38138df450181b7ab8d5a444ed078ac9e",
                "presentOnBranchAncestry": True,
                "usage": "Unified dual-camera f060..f161 world-frame & spatial reference."
            }
        },
        "dependencyRecovery": {
            "note": "Read-only detached worktrees for full upstream Blender reproduction (NEVER merge branches). M5 already exists on exp/harbor-e7 ancestry.",
            "commands": [
                "git worktree add --detach ../starfire_ref_e5 41dbe3a21f3f94d7215de690f44ecbf0f21b7f07",
                "git worktree add --detach ../starfire_ref_e6 221eaa2eb2c922604f6b8ea26715df07c496b0e1",
                "git worktree add --detach ../starfire_ref_m3 55e01c79e48a570c1396add3c42a07bddcfd76d3",
                "git worktree add --detach ../starfire_ref_m3b ab4ad8cb577a515cbabdf0e9cc99353669fc0161"
            ]
        },
        "conventions": {
            "clipTimeline": "Role 2 loop/work clip f000..f059 (60 frames, 24 fps, 2.5000 s). Dual co-presence references M3/M5 world frames f111 / f136 / f161 paired with Role 2 f008 / f025 / f054.",
            "coordinateSystem": "Blender right-handed Z-up meters (1 unit = 1 m); jetty deck Z = 1.500 m; base body height strictly 1.7400 m; image origin top-left (0,0) at 1344x756 lossless / 1280x720 review & MP4.",
            "passIndices": "101=body/garments, 102=L_heel, 103=L_forefoot, 104=R_heel, 105=R_forefoot, 106=L_hand, 107=R_hand, 108=E7_Role2_BronzeMallet.",
            "colorAndDepth": "Straight 8-bit sRGB RGBA (Cycles Standard, Narkowicz ACES analytical F1 shader); 0-AA RG16+ID (depthStepM=0.003, zTol=0.008, tieBreak=1e-4, neighbor8 Work=True / Lookback=False); Work T3 shadow floor [0.022,0.017,0.012], Lookback T3 tint [0.30,0.36,0.42]; dual shadow union via pixel-wise max()."
        },
        "entryPoints": {
            "standaloneReviewEntry": {
                "requiresUpstreamRecovery": False,
                "worksInCleanDirectoryOfExpHarborE7": True,
                "launchCommand": "python3 exp_harbor_e7/scripts/serve_replay.py --port 8797",
                "browserUrl": "http://127.0.0.1:8797/exp_harbor_e7/replay/",
                "directMp4Paths": [
                    "exp_harbor_e7/movies/e7_role2_work_f000_059_720p_unmarked.mp4",
                    "exp_harbor_e7/movies/e7_role2_lookback_f000_059_720p_unmarked.mp4"
                ],
                "note": "Clean directory containing exp_harbor_e7/ runs the full interactive review bench (dual-cam, layer-off, co-presence, fault traps, MP4s, boards) with ZERO upstream recovery. exchange/harbor_e7_v1/ alone ships the complete Role 2 runtime layers (1.23 MiB), editable .blend, both 720p MP4s, all 5 QA boards, metadata & docs."
            },
            "upstreamRestoredReproductionEntry": {
                "requiresUpstreamRecovery": True,
                "commands": [
                    "env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin /usr/bin/blender --background --python-exit-code 1 --python exp_harbor_e7/scripts/step1_build_e7_role2_and_gray_audit.py -- --e5-dir ../starfire_ref_e5/exp_harbor_e5 --e6-dir ../starfire_ref_e6/exp_harbor_e6 --out-dir ./exp_harbor_e7",
                    "/usr/bin/python3 exp_harbor_e7/scripts/step1b_make_gray_silhouette_board.py",
                    "env -u PYENV_VERSION -u PYENV_ROOT PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin /usr/bin/blender --background --python-exit-code 1 --python exp_harbor_e7/scripts/step2_render_e7_dualcam_f1.py -- --scene ./exp_harbor_e7/scene/scene_e7_second_role.blend --raw-dir /tmp/e7_raw_renders --out-dir ./exp_harbor_e7",
                    "/usr/bin/python3 exp_harbor_e7/scripts/step3_pack_composite_and_audit_e7.py --raw-dir /tmp/e7_raw_renders --m3-dir ../starfire_ref_m3/exp_harbor_m3 --e5-dir ../starfire_ref_e5/exp_harbor_e5 --e6-dir ../starfire_ref_e6/exp_harbor_e6 --comp-cache /tmp/e7_comp_cache",
                    "/opt/pyenv/shims/python3 exp_harbor_e7/scripts/step4_encode_e7_720p_clips.py --comp-cache /tmp/e7_comp_cache",
                    "/opt/pyenv/shims/python3 exp_harbor_e7/scripts/verify_e7_replay_browser.py",
                    "/usr/bin/python3 exp_harbor_e7/scripts/step5_freeze_e7_handoff.py"
                ]
            }
        },
        "manifestExcludesSelf": True,
        "fileCount": len(file_entries),
        "totalBytes": bundle_bytes,
        "totalMib": round(bundle_bytes / 1048576, 2),
        "files": file_entries,
    }

    fz_path = ex_dir / "freeze.json"
    fz_path.write_text(json.dumps(freeze_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Top-level SHA256SUMS across entire exp_harbor_e7/ (excluding SHA256SUMS itself)
    lines = []
    tot_b, tot_n = 0, 0
    for p in sorted(e7_dir.rglob("*")):
        if not p.is_file() or p.name == "SHA256SUMS":
            continue
        lines.append(f"{sha256_file(p)}  {p.relative_to(e7_dir).as_posix()}")
        tot_b += p.stat().st_size
        tot_n += 1
    (e7_dir / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"[E7 Freeze] exchange/harbor_e7_v1/: {len(file_entries)} files, {bundle_bytes:,} B ({freeze_doc['totalMib']} MiB)")
    print(f"[E7 Freeze] freeze.json SHA-256 = {sha256_file(fz_path)}")
    print(f"[E7 Freeze] Full exp_harbor_e7/: {tot_n} files, {tot_b:,} B ({tot_b / 1048576:.2f} MiB)")


if __name__ == "__main__":
    main()
