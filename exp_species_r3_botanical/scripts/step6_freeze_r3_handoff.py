#!/usr/bin/env python3
"""
Starfire Experiment R3 — Step 6:
Builds 100% self-contained frozen offline handoff package `exp_species_r3_botanical/exchange/species_r3_v1/`
with `review_page.html` directly at handoff root (zero upstream dependency, zero file duplication!),
strictly self-excluding `freeze.json`, and `SHA256SUMS`.
"""
import argparse
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image

R3_DIR = Path("/home/antigravity/starfire_species_r3/exp_species_r3_botanical")
PLATE_V1 = Path("/home/antigravity/starfire_harbor_work_art/exp_harbor_work_art/exchange/plate_v1")
EXCH_DIR = R3_DIR / "exchange/species_r3_v1"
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


def describe_role(rel: str) -> str:
    if rel == "review_page.html":
        return "Standalone offline interactive review bench (60f harbor compositor, R3/Shadow/E5 toggles, 0 LSB, 3 states, 2 traps, 2 MP4s, 4 boards, 3-family matrix)"
    if rel == "REPORT.md":
        return "Chinese technical report: normal-frame verdict, kept/dropped options, 4-way evidence ledger, and 3-body-family 23-species reuse cost matrix"
    if rel == "HANDOFF.md":
        return "Handoff guide separating standalone offline review from upstream-restored full reproduction"
    if rel == "README.md":
        return "Quick overview and entry points for exp_species_r3_botanical"
    if rel.startswith("movies/"):
        return "Unmarked 1280x720 24fps 60f (2.50s) H.264 showcase clip"
    if rel.startswith("boards/"):
        return "High-resolution QA audit board (zero overlapping text)"
    if rel.startswith("lookdev/"):
        return "Close-up F1 vs ORCO F3+AO or 3-state communication proof still"
    if rel.startswith("key_stills/"):
        return "Lossless 1344x756 hero composited harbor keyframe still"
    if rel.startswith("data/"):
        return "Structured machine-readable contact, lookdev, harbor composite, browser QA, or 3-body-family ledger JSON"
    if rel.startswith("static/"):
        return "Lossless 720p L3 harbor clean plate for 0 LSB Layer-OFF browser verification"
    if rel.startswith("traps/"):
        return "Machine-caught error trap visual proof (Trap 1 foot penetration/slip or Trap 2 tendril clip/biped mismatch)"
    if rel.startswith("replay_frames/"):
        return "Pre-composited 720p interactive review frame (solo_shadow_on / solo_shadow_off / copresence_e5)"
    return "Frozen handoff artifact"


def build_handoff(write_freeze: bool = True):
    if EXCH_DIR.exists():
        shutil.rmtree(EXCH_DIR)
    EXCH_DIR.mkdir(parents=True, exist_ok=True)

    # Top-level review page & docs
    copy_file(R3_DIR / "replay/review_page.html", EXCH_DIR / "review_page.html")
    for doc in ("REPORT.md", "HANDOFF.md", "README.md"):
        p = R3_DIR / doc
        if p.exists():
            copy_file(p, EXCH_DIR / doc)

    # Lossless 720p harbor plate for exact 0 LSB Layer-OFF verification inside standalone package
    (EXCH_DIR / "static").mkdir(parents=True, exist_ok=True)
    Image.open(PLATE_V1 / "plate.png").convert("RGB").resize((OUT_720_W, OUT_720_H), Image.Resampling.LANCZOS).save(
        EXCH_DIR / "static/harbor_plate_720p.png", compress_level=6
    )

    # Movies (2 unmarked 720p24 MP4s)
    for mp in sorted((R3_DIR / "movies").glob("*.mp4")):
        copy_file(mp, EXCH_DIR / "movies" / mp.name)

    # 4 High-Res QA Boards
    for bp in sorted((R3_DIR / "qa/boards").glob("r3_board*.png")):
        copy_file(bp, EXCH_DIR / "boards" / bp.name)

    # Lookdev & 3-state close-ups for Tab 2
    for fn in (
        "closeup_f010_f1_base.png",
        "closeup_f010_orco_f3.png",
        "state1_carry_f010.png",
        "state2_handoff_f029.png",
        "state3_return_f048.png",
    ):
        copy_file(R3_DIR / "layers/r3_orco_lookdev" / fn, EXCH_DIR / "lookdev" / fn)

    # Hero lossless 1344x756 harbor stills
    for sp in sorted((R3_DIR / "layers/r3_key_stills").glob("*.png")):
        copy_file(sp, EXCH_DIR / "key_stills" / sp.name)

    # Structured JSONs
    for jp in sorted((R3_DIR / "data").glob("*.json")):
        copy_file(jp, EXCH_DIR / "data" / jp.name)
    copy_file(R3_DIR / "layers/r3_runtime/r3_runtime_manifest.json", EXCH_DIR / "data/r3_runtime_manifest.json")

    # Replay 720p frames & traps
    shutil.copytree(R3_DIR / "replay/frames", EXCH_DIR / "replay_frames")
    shutil.copytree(R3_DIR / "replay/traps", EXCH_DIR / "traps")

    if not write_freeze:
        print(f"[STAGE HANDOFF] Staged standalone package in {EXCH_DIR} (pre-freeze for Chromium QA)")
        return

    # Enumerate all files (strictly excluding freeze.json & SHA256SUMS!)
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
        "schema": "starfire.species.r3.freeze.v1",
        "experiment": "R3 — Body Family #3 Botanical/Mycelial Tripod Carrier, Style E ORCO F3+AO & 3-Body-Family 23-Species Reuse Boundary",
        "branch": "exp/species-r3-botanical",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fixed_inputs_and_upstream_baselines": {
            "base_commit_ocean_g2": "55e2dfcd43cbc88f28df5c1f85a57cfd2fd0ac8f",
            "l3_harbor_plate_v1_commit": "a042c28a0f746ebb1b6ecced053f133c31269795",
            "l3_harbor_e2_v1_commit": "9dfab1551e51749aeabc5e1f9d73c162f7ff27f9",
            "e5_humanoid_copresence_ref_commit": "41dbe3a21f3f94d7215de690f44ecbf0f21b7f07",
            "e7_humanoid_reuse_ref_commit": "e001a45e5ab84d235bfbec0609a9aa67d7845ce9",
            "humanoid_e2_rig_reused": False,
            "aquatic_g1_rig_reused": False,
            "older_directories_modified": False,
        },
        "dependency_restoration": {
            "standalone_offline_review": "Zero upstream checkout required! Serve `exchange/species_r3_v1/` via `python3 exp_species_r3_botanical/scripts/serve_replay.py --dir exp_species_r3_botanical/exchange/species_r3_v1 --port 8767` and open `http://127.0.0.1:8767/review_page.html`.",
            "full_pipeline_reproduction": "Requires read-only worktree/checkout of `a042c28a` (`plate_v1`), `9dfab155` (`e2_v1`) and `41dbe3a2` (`worker_e5_v1`) for L3 harbor plate, depth, static deck scene and E5 co-presence layers; editable 35-bone R3 rig & 60f animation live directly in `exp_species_r3_botanical/assets/r3_botanical_carrier.blend`.",
        },
        "frame_coordinate_and_color_conventions": {
            "camera": "Cam_E0_Work (35mm, 36x20.25mm sensor, 1344x756, Z-up meters)",
            "jetty_deck_z_m": 1.500,
            "standard_crate_dims_m": [0.54, 0.40, 0.36],
            "sun_dir_receiver_to_sun": [0.55127, -0.52120, 0.65150],
            "fps": 24,
            "frame_range": "f000..f059 (60 frames, 2.50s: Carry f000-018, Handoff f019-035, Return f036-059)",
            "depth_encoding": "0-AA RG16+ID (16-bit big-endian positive optical-axis depth Z_cam with depthStepM=0.003m, semantic ID in B)",
            "semantic_ids": {
                "1..7": "Locked L3 Bronze Harbor Static IDs (3=jetty_deck, 4=jetty_fascia, 5=near_piles)",
                "131..138": "R3 Botanical Carrier (CormAndStipe, RootLegs_Tripod, CanopyCradle, MossMantle, GillLamellae, Tendril_L/R, SporeRing)",
                "201": "R3_Crate_01 (0.54 x 0.40 x 0.36 m standard harbor crate)",
            },
            "color_space": "Rec.709 sRGB <-> Linear-Light compositing, straight alpha, max() T3 sun shadow union",
            "style_e_palette": "Classical naturalist botanical oil palette (ochre bark, forest moss, cream gills, restrained warm-gold spore glow; ZERO cyber-neon)",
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
    ap.add_argument("--stage-only", action="store_true")
    args = ap.parse_args()
    build_handoff(write_freeze=not args.stage_only)


if __name__ == "__main__":
    main()
