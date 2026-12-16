#!/usr/bin/env python3
"""
Starfire Experiment M6-L4 — Step 5:
Populates standalone replay/ sub-assets (so exp_harbor_m6_l4/replay/index.html works offline
with zero parent-path traversals), assembles the frozen handoff package
exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/, generates freeze.json (strictly excluding itself,
listing all locked upstream inputs, restore instructions, coordinate/color conventions, relative
paths, purposes, bytes, and SHA-256), and writes top-level exp_harbor_m6_l4/SHA256SUMS.

Usage (/usr/bin/python3):
  /usr/bin/python3 exp_harbor_m6_l4/scripts/step5_freeze_m6_handoff.py \
    --out-dir exp_harbor_m6_l4 \
    [--stage-replay-only]
"""

import argparse
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

OUT_W, OUT_H = 1280, 720

LOCKED_UPSTREAM_INPUTS = [
    {
        "name": "M1 Shared 3D World Proxy",
        "branch_or_commit": "c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431",
        "repo_rel_path": "exp_harbor_m1/scene/scene_m1_shared_proxy.blend",
        "upstream_freeze_sha256": "f8cf019f11e5c66acfa5c440789199475b1272c0a442635e2cc1e9aa79f83870",
        "role": "Shared metric Z-up world coordinates, right-bank quay, jetty, water Z=0.000m, 3-arch stone bridge, and SUN_DIR=(0.55127,-0.52120,0.65150).",
    },
    {
        "name": "M4 L3 Shelter Static Layer",
        "branch_or_commit": "63673a19e58f0bb990455313e4ea4c377ebdd79e",
        "repo_rel_path": "exp_harbor_m4/exchange/shelter_m4_v1/",
        "upstream_freeze_sha256": "862e9a67fdacaf535ee9def206b35da44b308ca2c53c43f270184d3b55d628c1",
        "role": "Locked scene_m4_shelter_proxy.blend (M1+M4+E5 rig/meshes), m4_plate.png Style E reference, and L3 Shelter static cost baseline.",
    },
    {
        "name": "M4b L3 Shelter Dynamic Layers",
        "branch_or_commit": "3ccf586e3d92759fc71463ee90e9e9c3a2a5ed58",
        "repo_rel_path": "exp_harbor_m4b/exchange/shelter_m4b_v1/",
        "upstream_freeze_sha256": "6a9fe0580436f32956cf121d9f951ae55d66ca0660f6ba0b4e5cd35a5ab921ad",
        "role": "L3 Shelter Tier C unmarked MP4 (f111..f134 for L3->L4 cut) and L3 Shelter dynamic cost baseline.",
    },
    {
        "name": "M5 Three-Camera Editorial Pack",
        "branch_or_commit": "4f3ab5e14198159aa823f7c2eb2ee277c08cce16",
        "repo_rel_path": "exp_harbor_m5/exchange/harbor_m5_v1/",
        "upstream_freeze_sha256": "1e03d4d8ae0a5a696e831099a45649a38138df450181b7ab8d5a444ed078ac9e",
        "role": "L3 Work unmarked MP4 (f060..f083 for L3->L4 cut), world frame convention, and locked state_gate_e2.js / e2_samples.json.",
    },
    {
        "name": "E5 Modular Harbor Worker Prototype",
        "branch_or_commit": "41dbe3a21f3f94d7215de690f44ecbf0f21b7f07",
        "repo_rel_path": "exp_harbor_e5/exchange/worker_e5_v1/",
        "upstream_freeze_sha256": "793b5b849f1da15fb8f0ba77d4083f8a26cae8a6c855713eef078bf682a8cc4d",
        "role": "Unmodified 26-bone E2_WorkerRig, 17 E5_Base_* meshes, 7 E5_Mod_* porter garments, and F1 analytical painterly shader.",
    },
    {
        "name": "E6 Carry Motion & Foot-Lock Standard",
        "branch_or_commit": "221eaa2eb2c922604f6b8ea26715df07c496b0e1",
        "repo_rel_path": "exp_harbor_e6/exchange/motion_e6_v1/",
        "upstream_freeze_sha256": "266ab0b94a84548fec6c921b5f603fab3a5614e1a17e8d3bc66b64a57545d85d",
        "role": "2-bone IK foot-lock & leg-reach pelvis clamp methodology (median <= 1.0px / max <= 2.0px stance slip gate).",
    },
    {
        "name": "E7 Second Role Reuse (Branch Base Commit)",
        "branch_or_commit": "e001a45e5ab84d235bfbec0609a9aa67d7845ce9",
        "repo_rel_path": "exp_harbor_e7/exchange/harbor_e7_v1/",
        "upstream_freeze_sha256": "01c6ae913de15c0ca4eb628ece060b0a1a888d50da1e2a19320a1b891b9dec15",
        "role": "Parent branch base commit for exp/harbor-m6-l4 (untouched).",
    },
]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_file(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def copy_tree_files(src_dir: Path, dst_dir: Path, pattern: str = "*"):
    if not src_dir.exists():
        return
    dst_dir.mkdir(parents=True, exist_ok=True)
    for p in sorted(src_dir.glob(pattern)):
        if p.is_file():
            shutil.copy2(p, dst_dir / p.name)


def stage_replay_local_assets(out_dir: Path):
    """Populates exp_harbor_m6_l4/replay/ with all local assets so it runs 100% standalone offline."""
    rep = out_dir / "replay"
    (rep / "static").mkdir(parents=True, exist_ok=True)
    (rep / "traps").mkdir(parents=True, exist_ok=True)
    (rep / "movies").mkdir(parents=True, exist_ok=True)
    (rep / "boards").mkdir(parents=True, exist_ok=True)
    (rep / "data").mkdir(parents=True, exist_ok=True)

    # 720p lossless PNG clean plate for exact 0-LSB layer-off canvas check
    im_pl = Image.open(out_dir / "static/l4_warehouse_plate.png").convert("RGB")
    im_pl.resize((OUT_W, OUT_H), Image.Resampling.LANCZOS).save(rep / "static/l4_warehouse_plate_720p.png")

    copy_tree_files(out_dir / "layers/l4_traps", rep / "traps", "*_720p.jpg")
    copy_tree_files(out_dir / "movies", rep / "movies", "*.mp4")
    copy_tree_files(out_dir / "qa/boards", rep / "boards", "m6_board[1-4]_*.png")
    for jf in ("m6_l4_full_audit.json", "m6_l3_to_l4_schedule.json", "m6_l4_cost_ledger.json"):
        p = out_dir / "data" / jf
        if p.exists():
            copy_file(p, rep / "data" / jf)


def infer_purpose(rel: str) -> str:
    if rel.startswith("static/"):
        return "L4 Style E static clean plate, 0-AA RG16+ID depth/ID channel, Cycles lighting/clay guides, or prompt"
    if rel.startswith("scene/"):
        return "Editable Blender 4.0.2 scene with shared-world L4 warehouse proxy, unmodified E2_WorkerRig, baked 60f action & spatial F1 shaders"
    if rel.startswith("layers/l4_runtime/actor_rgba/"):
        return "Tight ROI Straight sRGB RGBA8 actor+crate dynamic layer frame (24fps)"
    if rel.startswith("layers/l4_runtime/actor_rg16_id/"):
        return "Tight ROI 0-AA RG16+ID (depthStepM=0.003m, B=IndexOB) dynamic depth/ID frame"
    if rel.startswith("layers/l4_runtime/floor_shadow/"):
        return "Tight ROI Cycles raytraced differential floor+bench shadow & contact AO (masked strictly to ID 41/21/45)"
    if rel.startswith("layers/l4_traps/"):
        return "Machine-catchable error trap reference render (Trap 1 unattenuated outdoor sun indoors / Trap 2 missing ID43 post depth)"
    if rel.startswith("movies/"):
        return "Unmarked 1280x720 24fps H.264 editorial review MP4"
    if rel.startswith("qa_boards/"):
        return "Static multi-panel QA inspection board"
    if rel.startswith("replay/"):
        return "Standalone offline interactive L3->L4 & L4 review bench asset"
    if rel.startswith("meta/"):
        return "Structured measured JSON telemetry, camera pose, audit, or cost ledger"
    if rel.startswith("scripts/"):
        return "Reproducible pipeline, browser QA, or local review server script"
    if rel.startswith("docs/"):
        return "Experiment report, handoff guide, or README"
    return "M6-L4 handoff artifact"


def assemble_freeze_package(out_dir: Path):
    ex = out_dir / "exchange/harbor_m6_l4_v1"
    if ex.exists():
        shutil.rmtree(ex)
    ex.mkdir(parents=True, exist_ok=True)

    # 1. Static clean plate, 0-AA RG16+ID, masks, prompt & Cycles guides
    copy_tree_files(out_dir / "static", ex / "static", "*")
    for gname in ("l4_white_model.png", "l4_lit_color_guide.png", "l4_normal_cam.png", "l4_id_vis.png", "l4_static_sunvis.png"):
        gp = out_dir / "layers/l4_static_raw" / gname
        if gp.exists():
            copy_file(gp, ex / "static/guides" / gname)

    # 2. Editable Blender scene
    copy_file(out_dir / "scene/scene_m6_l4_warehouse.blend", ex / "scene/scene_m6_l4_warehouse.blend")

    # 3. Runtime transparent dynamic layers + key lossless stills + traps
    for sub in ("actor_rgba", "actor_rg16_id", "floor_shadow"):
        copy_tree_files(out_dir / "layers/l4_runtime" / sub, ex / "layers/l4_runtime" / sub, "*.png")
    copy_file(out_dir / "layers/l4_runtime/l4_runtime_manifest.json", ex / "layers/l4_runtime/l4_runtime_manifest.json")
    copy_tree_files(out_dir / "layers/l4_key_stills", ex / "layers/l4_key_stills", "*.png")
    copy_tree_files(out_dir / "layers/l4_traps", ex / "layers/l4_traps", "*.png")

    # 4. Unmarked 720p MP4s & QA boards (1-5)
    copy_tree_files(out_dir / "movies", ex / "movies", "*.mp4")
    copy_tree_files(out_dir / "qa/boards", ex / "qa_boards", "*.png")

    # 5. Complete standalone offline replay/
    shutil.copytree(out_dir / "replay", ex / "replay")

    # 6. Structured JSON metadata, scripts & docs
    copy_tree_files(out_dir / "data", ex / "meta", "*.json")
    copy_tree_files(out_dir / "scripts", ex / "scripts", "*.py")
    for doc in ("REPORT.md", "HANDOFF.md", "README.md"):
        dp = out_dir / doc
        if dp.exists():
            copy_file(dp, ex / "docs" / doc)

    # 7. Build freeze.json strictly excluding itself!
    files_list = []
    total_bytes = 0
    for p in sorted(ex.rglob("*")):
        if not p.is_file() or p.name == "freeze.json":
            continue
        rel = p.relative_to(ex).as_posix()
        sz = p.stat().st_size
        total_bytes += sz
        files_list.append({
            "rel_path": rel,
            "bytes": sz,
            "sha256": sha256_file(p),
            "purpose": infer_purpose(rel),
        })

    freeze = {
        "schema": "starfire.harbor.m6_l4.freeze.v1",
        "experiment": "M6-L4 Harbor Warehouse Interior & L3->L4 Spatial Continuity",
        "branch": "exp/harbor-m6-l4",
        "base_commit": "e001a45e5ab84d235bfbec0609a9aa67d7845ce9",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "conventions": {
            "coordinate_system": "Right-handed metric Z-up (shared M1/M4 world: water Z=0.000m, quay Z=1.465m, warehouse floor & jetty deck Z=1.500m)",
            "sun_dir_locked": [0.55127, -0.52120, 0.65150],
            "sun_drift_deg": 0.0,
            "resolution_render": [1344, 756],
            "resolution_review_720p": [1280, 720],
            "fps": 24,
            "l4_frame_range": [0, 59],
            "l3_to_l4_cut_frames": 108,
            "color_space": "Straight sRGB RGBA8 / Rec.709 linear-light alpha compositing; 0-AA RG16+ID (depthStepM=0.003m, B=IndexOB)",
            "standalone_review_entry": "exchange/harbor_m6_l4_v1/replay/index.html (runs 100% offline with zero upstream restore)",
            "reproduction_requires_upstream": "Re-running step1/step2/step4 requires read-only upstream M4/M4b/M5 files on the same repo tree (see HANDOFF.md).",
        },
        "locked_upstream_inputs": LOCKED_UPSTREAM_INPUTS,
        "summary": {
            "file_count_excluding_self": len(files_list),
            "total_bytes_excluding_self": total_bytes,
            "total_mib_excluding_self": round(total_bytes / (1024 * 1024), 3),
        },
        "files": files_list,
    }
    freeze_path = ex / "freeze.json"
    freeze_path.write_text(json.dumps(freeze, indent=2, ensure_ascii=False) + "\n")
    freeze_sha = sha256_file(freeze_path)

    # 8. Write top-level exp_harbor_m6_l4/SHA256SUMS (covering all files inside exp_harbor_m6_l4 except SHA256SUMS itself!)
    # Remove intermediate heavy raw numpy / full-frame composited PNGs? Keep layers/l4_static_raw cleaned of .npy before hashing!
    sums_lines = []
    for p in sorted(out_dir.rglob("*")):
        if not p.is_file() or p.name == "SHA256SUMS":
            continue
        rel = p.relative_to(out_dir).as_posix()
        sums_lines.append(f"{sha256_file(p)}  {rel}")
    (out_dir / "SHA256SUMS").write_text("\n".join(sums_lines) + "\n")

    print(json.dumps({
        "freeze_path": str(freeze_path),
        "freeze_sha256": freeze_sha,
        "handoff_files_excl_self": len(files_list),
        "handoff_mib_excl_self": freeze["summary"]["total_mib_excluding_self"],
        "top_level_sha256sums_entries": len(sums_lines),
    }, indent=2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=Path("exp_harbor_m6_l4"))
    ap.add_argument("--stage-replay-only", action="store_true")
    args = ap.parse_args()
    out_dir = args.out_dir.resolve()
    stage_replay_local_assets(out_dir)
    if not args.stage_replay_only:
        assemble_freeze_package(out_dir)


if __name__ == "__main__":
    main()
