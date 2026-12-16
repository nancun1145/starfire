#!/usr/bin/env python3
"""
Starfire Experiment G2 — Step 6:
1. Syncs standalone offline replay assets into `exp_ocean_g2/replay/{static,boards,data,movies}/`.
2. Builds frozen handoff package `exp_ocean_g2/exchange/ocean_g2_v1/` (100% self-contained for
   standalone clean-directory review!) with `freeze.json` (excluding itself) and `SHA256SUMS`.
"""
import argparse
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image

REPO_ROOT = Path("/home/antigravity/starfire_ocean_g2")
G1_DIR = REPO_ROOT / "exp_ocean_g1"
G2_DIR = REPO_ROOT / "exp_ocean_g2"
EXCH_DIR = G2_DIR / "exchange/ocean_g2_v1"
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
    rep = G2_DIR / "replay"
    (rep / "static").mkdir(parents=True, exist_ok=True)
    # 4 lossless 720p static plates for exact 0 LSB browser comparison across L2/L3 x U0/U1
    for src, name in (
        (G2_DIR / "static/g2_harbor_l3_plate_u1.png", "g2_l3_u1_720p.png"),
        (G1_DIR / "static/g1_ocean_plate.png",        "g2_l3_u0_720p.png"),
        (G2_DIR / "static/g2_basin_l2_plate_u1.png",  "g2_l2_u1_720p.png"),
        (G2_DIR / "static/g2_basin_l2_plate_u0.png",  "g2_l2_u0_720p.png"),
    ):
        Image.open(src).convert("RGB").resize((OUT_720_W, OUT_720_H), Image.Resampling.LANCZOS).save(
            rep / "static" / name, compress_level=6
        )

    for fn in ("g2_full_audit.json", "g2_reuse_savings_ledger.json"):
        copy_file(G2_DIR / "data" / fn, rep / "data" / fn)

    for fn in (
        "g2_board1_basin_l2_and_u0_u1_upgrade_sync.png",
        "g2_board2_role2_gray_silhouette_and_orco_upgrade.png",
        "g2_board3_dual_swimmer_copresence_and_l2_l3_cut.png",
        "g2_board4_redline_and_error_traps.png",
    ):
        copy_file(G2_DIR / "qa/boards" / fn, rep / "boards" / fn)

    for fn in (
        "g2_l2_to_l3_cut_copresence_f000_059_720p_unmarked.mp4",
        "g2_l3_dual_swimmer_copresence_f000_059_720p_unmarked.mp4",
    ):
        copy_file(G2_DIR / "movies" / fn, rep / "movies" / fn)

    print("[SYNC REPLAY] Standalone replay assets synced into exp_ocean_g2/replay/")


def describe_role(rel: str) -> str:
    if rel == "REPORT.md":
        return "Chinese technical report: normal-frame verdict, kept/dropped options, 4-way evidence ledger, and empirical G1-vs-G2 reuse savings ledger"
    if rel == "HANDOFF.md":
        return "Handoff guide separating standalone offline review from upstream-restored full reproduction"
    if rel == "README.md":
        return "Quick overview and entry points for exp_ocean_g2"
    if rel.startswith("static/g2_basin_l2_plate_u0"):
        return "1344x756 Style E Deep-Sea Basin L2 U0 clean plate (warm_pct=0.0000%, magenta=0)"
    if rel.startswith("static/g2_basin_l2_plate_u1") or rel.startswith("static/g2_harbor_l3_plate_u1"):
        return "1344x756 synced U1_CurrentRingBeacon upgraded plate (0 LSB outside U1 footprint)"
    if rel.startswith("static/g2_l2_static_rg16_id"):
        return "1344x756 L2 0-AA RG16+ID linear depth + semantic ID buffer (depthStepM=0.003m, IDs 51..58)"
    if rel.startswith("static/"):
        return "Static L2 mask, guide, or locked plate generation prompt"
    if rel.startswith("movies/"):
        return "Unmarked 1280x720 24fps 60f (2.50s) H.264 showcase clip (decoded warm=0, mag=0)"
    if rel.startswith("boards/"):
        return "High-resolution QA visual audit board"
    if rel.startswith("key_stills/"):
        return "Lossless 1344x756 hero composited keyframe still"
    if rel.startswith("data/"):
        return "Structured machine-readable audit, empirical reuse savings ledger, or camera/runtime metadata JSON"
    if rel == "replay/index.html":
        return "Standalone offline interactive review bench (L2/L3/Cut, U0/U1, 0 LSB, 2 Traps, E2 StateGate, Pure F mode)"
    if rel.startswith("replay/"):
        return "Self-contained offline replay asset (frames, plates, boards, traps, data, movies, or locked E2 gate)"
    return "Frozen handoff artifact"


def build_freeze():
    if EXCH_DIR.exists():
        shutil.rmtree(EXCH_DIR)
    EXCH_DIR.mkdir(parents=True, exist_ok=True)

    for doc in ("REPORT.md", "HANDOFF.md", "README.md"):
        p = G2_DIR / doc
        if p.exists():
            copy_file(p, EXCH_DIR / doc)

    for fn in (
        "g2_basin_l2_plate_u0.png",
        "g2_basin_l2_plate_u1.png",
        "g2_harbor_l3_plate_u1.png",
        "g2_l2_static_rg16_id.png",
        "g2_l2_seabed_receiver_mask.png",
        "g2_l2_u1_beacon_rgba.png",
        "g2_l2_u1_rg16_id.png",
        "g2_l3_u1_beacon_rgba.png",
        "g2_l3_u1_rg16_id.png",
        "prompt_g2_l2_plate_v1.txt",
    ):
        copy_file(G2_DIR / "static" / fn, EXCH_DIR / "static" / fn)

    for mp in sorted((G2_DIR / "movies").glob("*.mp4")):
        copy_file(mp, EXCH_DIR / "movies" / mp.name)

    for bp in sorted((G2_DIR / "qa/boards").glob("g2_board*.png")):
        copy_file(bp, EXCH_DIR / "boards" / bp.name)

    for sp in sorted((G2_DIR / "layers/g2_key_stills").glob("*.png")):
        copy_file(sp, EXCH_DIR / "key_stills" / sp.name)

    for jp in sorted((G2_DIR / "data").glob("*.json")):
        copy_file(jp, EXCH_DIR / "data" / jp.name)
    copy_file(G2_DIR / "layers/g2_runtime/g2_runtime_manifest.json", EXCH_DIR / "data/g2_runtime_manifest.json")

    shutil.copytree(G2_DIR / "replay", EXCH_DIR / "replay")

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
        "schema": "starfire.ocean.g2.freeze.v1",
        "experiment": "G2 — Deep-Sea Basin L2 Cross-Cam Facility Upgrade (U0->U1) & Zero-Drift 14-Bone Role 2 Reuse + Dual-Swimmer Co-Presence",
        "branch": "exp/ocean-g2",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fixed_inputs_and_upstream_baselines": {
            "base_commit_ocean_g1": "b570cfcb24ae26cf4e65ca1cb717630f5206beb6",
            "g1_freeze_json_sha256": "68e0e66c81b2c94a4683770c6b354b6df2b906c9e7f9e0998d4715063d7bd2e9",
            "ocean_warm_color_gate_source": "0170398634f01ff3ef1306e65706022320af0138:exp_tech_lab/qa_verify_harness.py",
            "e8_l4_orco_reference_commit": "93e46b83be77733909c9702eac8a7205d739f52c:exp_l4_closeup_metal_b/",
            "g1_directory_modified": False,
            "g1_aquatic_rig_reused_bones": "14/14 (100%, max rest drift = 0.000000 m)",
            "land_biped_e2_rig_reused": False,
        },
        "dependency_restoration": {
            "standalone_offline_review": "Zero upstream checkout required! Serve `exchange/ocean_g2_v1/replay/` (or `exp_ocean_g2/replay/`) via `python3 exp_ocean_g2/scripts/serve_replay.py --dir exp_ocean_g2/exchange/ocean_g2_v1/replay --port 8766` and open `http://127.0.0.1:8766/index.html`.",
            "full_pipeline_reproduction": "Run from repository root on branch `exp/ocean-g2` (which inherits read-only `exp_ocean_g1/` at commit `b570cfcb` for shared world `.blend`, L3 static plate/RG16, and L3 G1 Carrier runtime layers without duplicating or altering `exp_ocean_g1/`).",
        },
        "frame_coordinate_and_color_conventions": {
            "cameras": {
                "Cam_G1_OceanHarbor_L3": {"loc_m": [-9.80, -11.40, 4.45], "target_m": [0.40, 1.80, 2.55], "lens_mm": 28.0, "fog_start_m": 6.5, "fog_beta": 0.052},
                "Cam_G2_BasinOverview_L2": {"loc_m": [-16.40, -19.60, 12.80], "target_m": [0.80, 2.60, 2.20], "lens_mm": 26.0, "fog_start_m": 14.0, "fog_beta": 0.024},
            },
            "render_resolution": [1344, 756],
            "review_video_resolution": [1280, 720],
            "fps": 24,
            "frame_range": "f000..f059 (60 frames, 2.50s)",
            "l2_to_l3_cut_frame": 24,
            "depth_encoding": "0-AA RG16+ID (16-bit big-endian depth in R,G with depthStepM=0.003m, semantic ID in B)",
            "semantic_ids": {
                "51..56": "Inherited G1 Ocean Harbor Landmarks (0.000000 m drift)",
                "57": "U1_CurrentRingBeacon (Facility Upgrade U0->U1 at [+1.55, +4.10, -0.55])",
                "58": "G2_Basin_Outer_Rim (Supplemental Design outside L3 frustum)",
                "111..115,201": "Inherited G1 Aquatic Carrier + Biolum Cargo Pod",
                "121..126": "G2_Role2_* Beacon Scout (Mantle, SonarCrest, Wings, TailFluke, InspectLantern, ProbeTentacles)",
            },
            "color_space": "Rec.709 sRGB <-> Linear-Light compositing, straight alpha, max() seabed shadow union",
            "pure_aquatic_hard_redline": {
                "formula": "rRatio=1.15, rDiffMin=18.0, rMin=40.0; magenta: R>=140 & B>=140 & G<=min(R,B)*0.55",
                "requirement": "warm_pct == 0.0000% AND magenta_px == 0 across L2/L3 U0/U1 plates, all 60 dynamic RGBA frames, all 60 L2 & L3 composited frames, and both decoded 720p MP4s",
            },
            "r16_quality_upgrade": "Post-Armature Subsurf L1 + Rest-Locked ORCO (Generated) dual-scale impasto brushwork + Cycles AO crevices + actor lit mean luma <= 165 sRGB",
        },
        "file_count_excluding_self": len(entries),
        "total_bytes_excluding_self": total_bytes,
        "total_mib_excluding_self": round(total_bytes / (1024 * 1024), 3),
        "files": entries,
    }
    freeze_path = EXCH_DIR / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(freeze_path)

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
