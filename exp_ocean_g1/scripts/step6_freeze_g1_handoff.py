#!/usr/bin/env python3
"""
Starfire Experiment G1 — Step 6:
1. Syncs standalone offline replay assets into `exp_ocean_g1/replay/{static,boards,data,movies}/`.
2. Builds frozen handoff package `exp_ocean_g1/exchange/ocean_g1_v1/` (100% self-contained for
   standalone clean-directory review!) with `freeze.json` (excluding itself) and `SHA256SUMS`.
"""
import argparse
import hashlib
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image

BASE_DIR = Path("/home/antigravity/starfire_ocean_g1/exp_ocean_g1")
EXCH_DIR = BASE_DIR / "exchange/ocean_g1_v1"
OUT_720_W, OUT_720_H = 1280, 720


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_file(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def sync_replay_assets():
    rep = BASE_DIR / "replay"
    # 720p lossless static plate for exact 0 LSB browser comparison
    (rep / "static").mkdir(parents=True, exist_ok=True)
    im_plate = Image.open(BASE_DIR / "static/g1_ocean_plate.png").convert("RGB")
    im_plate.resize((OUT_720_W, OUT_720_H), Image.Resampling.LANCZOS).save(
        rep / "static/g1_ocean_plate_720p.png", compress_level=6
    )

    for fn in ("g1_full_audit.json", "g1_migration_cost_ledger.json"):
        copy_file(BASE_DIR / "data" / fn, rep / "data" / fn)

    for fn in (
        "g1_board1_ocean_proxy_and_pure_aquatic_plate.png",
        "g1_board2_gray_silhouette_and_rig_audit.png",
        "g1_board3_swimmer_motion_fog_and_contacts.png",
        "g1_board4_aquatic_redline_and_error_traps.png",
    ):
        copy_file(BASE_DIR / "qa/boards" / fn, rep / "boards" / fn)

    copy_file(
        BASE_DIR / "movies/g1_ocean_harbor_swimmer_f000_059_720p_unmarked.mp4",
        rep / "movies/g1_ocean_harbor_swimmer_f000_059_720p_unmarked.mp4",
    )
    print("[SYNC REPLAY] Standalone replay assets synced into exp_ocean_g1/replay/")


def describe_role(rel: str) -> str:
    if rel == "REPORT.md":
        return "Chinese technical report: normal-frame verdict, kept/dropped options, 4-way evidence ledger, and Land-vs-DeepSea migration ledger"
    if rel == "HANDOFF.md":
        return "Handoff guide separating standalone offline review from upstream-restored full reproduction"
    if rel == "README.md":
        return "Quick overview and entry points for exp_ocean_g1"
    if rel.startswith("static/g1_ocean_plate"):
        return "1344x756 Style E Deep-Sea Current Harbor L3 clean plate (warm_pct=0.0000%, magenta=0)"
    if rel.startswith("static/g1_static_rg16_id"):
        return "1344x756 0-AA RG16+ID linear depth + semantic ID buffer (depthStepM=0.003m, IDs 51..56)"
    if rel.startswith("static/"):
        return "Static deep-sea mask or locked plate generation prompt"
    if rel.startswith("movies/"):
        return "Unmarked 1280x720 24fps 60f (2.50s) H.264 showcase clip"
    if rel.startswith("boards/"):
        return "High-resolution QA visual audit board"
    if rel.startswith("key_stills/"):
        return "Lossless 1344x756 hero composited keyframe still"
    if rel.startswith("data/"):
        return "Structured machine-readable audit, migration ledger, or camera/runtime metadata JSON"
    if rel == "replay/index.html":
        return "Standalone offline interactive review bench (Pure F mode, 0 LSB toggle, 2 traps, E2 StateGate)"
    if rel.startswith("replay/"):
        return "Self-contained offline replay asset (frames, boards, traps, data, movie, or locked E2 gate)"
    return "Frozen handoff artifact"


def build_freeze():
    if EXCH_DIR.exists():
        shutil.rmtree(EXCH_DIR)
    EXCH_DIR.mkdir(parents=True, exist_ok=True)

    # Top-level docs
    for doc in ("REPORT.md", "HANDOFF.md", "README.md"):
        p = BASE_DIR / doc
        if p.exists():
            copy_file(p, EXCH_DIR / doc)

    # Static assets
    for fn in (
        "g1_ocean_plate.png",
        "g1_static_rg16_id.png",
        "g1_seabed_receiver_mask.png",
        "g1_coral_arch_mask.png",
        "prompt_g1_plate_v1.txt",
    ):
        copy_file(BASE_DIR / "static" / fn, EXCH_DIR / "static" / fn)

    # Unmarked 720p MP4
    copy_file(
        BASE_DIR / "movies/g1_ocean_harbor_swimmer_f000_059_720p_unmarked.mp4",
        EXCH_DIR / "movies/g1_ocean_harbor_swimmer_f000_059_720p_unmarked.mp4",
    )

    # All 5 QA boards
    for bp in sorted((BASE_DIR / "qa/boards").glob("g1_board*.png")):
        copy_file(bp, EXCH_DIR / "boards" / bp.name)

    # Hero lossless stills
    for sp in sorted((BASE_DIR / "layers/g1_key_stills").glob("*.png")):
        copy_file(sp, EXCH_DIR / "key_stills" / sp.name)

    # All structured JSONs
    for jp in sorted((BASE_DIR / "data").glob("*.json")):
        copy_file(jp, EXCH_DIR / "data" / jp.name)
    copy_file(BASE_DIR / "layers/g1_runtime/g1_runtime_manifest.json", EXCH_DIR / "data/g1_runtime_manifest.json")

    # Complete standalone offline replay bench
    shutil.copytree(BASE_DIR / "replay", EXCH_DIR / "replay")

    # Enumerate all files (excluding freeze.json & SHA256SUMS)
    entries = []
    total_bytes = 0
    for p in sorted(EXCH_DIR.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(EXCH_DIR).as_posix()
        if rel in ("freeze.json", "SHA256SUMS"):
            continue
        sz = p.stat().st_size
        total_bytes += sz
        entries.append({
            "rel_path": rel,
            "purpose": describe_role(rel),
            "bytes": sz,
            "sha256": sha256_file(p),
        })

    freeze_doc = {
        "schema": "starfire.ocean.g1.freeze.v1",
        "experiment": "G1 — Deep-Sea Trench Current Harbor L3 & Non-Humanoid Aquatic Carrier First Verification",
        "branch": "exp/ocean-g1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fixed_inputs_and_upstream_baselines": {
            "base_commit_m6_l4": "2374210fcade5dad5410082b6f59022c2d0733ec",
            "e7_role_reuse_baseline": "e001a45e5ab84d235bfbec0609a9aa67d7845ce9",
            "ocean_warm_color_gate_source": "0170398634f01ff3ef1306e65706022320af0138:exp_tech_lab/qa_verify_harness.py",
            "land_biped_e2_rig_reused": False,
            "land_harbor_terrain_reused": False,
        },
        "dependency_restoration": {
            "standalone_offline_review": "Zero upstream checkout required! Serve `exchange/ocean_g1_v1/replay/` (or `exp_ocean_g1/replay/`) via `python3 exp_ocean_g1/scripts/serve_replay.py --dir exp_ocean_g1/exchange/ocean_g1_v1/replay --port 8765` and open `http://127.0.0.1:8765/index.html`.",
            "full_pipeline_reproduction": "Run from repository root on branch `exp/ocean-g1` (which inherits read-only M6-L4 & E7 baseline JSONs for the migration ledger; zero upstream mesh/rig files are needed to reproduce G1 3D proxy, 14-bone aquatic rig, 60f render, compositing, MP4, or QA).",
        },
        "frame_coordinate_and_color_conventions": {
            "camera": "Cam_G1_OceanHarbor",
            "camera_loc_m": [-9.80, -11.40, 4.45],
            "camera_target_m": [0.40, 1.80, 2.55],
            "camera_lens_mm": 28.0,
            "render_resolution": [1344, 756],
            "review_video_resolution": [1280, 720],
            "fps": 24,
            "frame_range": "f000..f059 (60 frames, 2.50s)",
            "dock_event_frame": 38,
            "depth_encoding": "0-AA RG16+ID (16-bit big-endian depth in R,G with depthStepM=0.003m, semantic ID in B)",
            "semantic_ids": {
                "51": "G1_Basalt_Trench",
                "52": "G1_Foreground_Coral_Arch",
                "53": "G1_Mooring_Platform",
                "54": "G1_Floating_Pylons",
                "55": "G1_BioKelp_Buoys",
                "56": "G1_Distant_Reef_Spires",
                "111..115": "G1_Swimmer_* (Mantle, Wings, TailFluke, VentralCradle, Tentacles)",
                "201": "G1_Biolum_CargoPod",
            },
            "color_space": "Rec.709 sRGB <-> Linear-Light compositing, straight alpha",
            "pure_aquatic_hard_redline": {
                "formula": "rRatio=1.15, rDiffMin=18.0, rMin=40.0; magenta: R>=140 & B>=140 & G<=min(R,B)*0.55",
                "requirement": "warm_pct == 0.0000% AND magenta_px == 0 across static plate, all 60 dynamic RGBA frames, all 60 composited frames, and decoded 720p MP4",
            },
            "underwater_optics": {
                "ocean_light_dir": [0.2683, -0.2108, 0.9400],
                "exponential_fog_start_m": 6.5,
                "exponential_fog_beta": 0.052,
                "fog_color_linear": [0.045, 0.165, 0.245],
            },
        },
        "file_count_excluding_self": len(entries),
        "total_bytes_excluding_self": total_bytes,
        "total_mib_excluding_self": round(total_bytes / (1024 * 1024), 3),
        "files": entries,
    }
    freeze_path = EXCH_DIR / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(freeze_path)

    # Write SHA256SUMS covering every file including freeze.json (excluding SHA256SUMS itself)
    sum_lines = []
    for p in sorted(EXCH_DIR.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(EXCH_DIR).as_posix()
        if rel == "SHA256SUMS":
            continue
        sum_lines.append(f"{sha256_file(p)}  {rel}")
    (EXCH_DIR / "SHA256SUMS").write_text("\n".join(sum_lines) + "\n", encoding="utf-8")

    print(json.dumps({
        "handoff_dir": str(EXCH_DIR),
        "files_in_freeze_json": len(entries),
        "total_mib_excluding_self": freeze_doc["total_mib_excluding_self"],
        "freeze_json_sha256": freeze_sha,
        "sha256sums_entries": len(sum_lines),
    }, indent=2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sync-only", action="store_true")
    args = ap.parse_args()
    sync_replay_assets()
    if not args.sync_only:
        build_freeze()


if __name__ == "__main__":
    main()
