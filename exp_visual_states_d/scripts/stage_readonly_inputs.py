#!/usr/bin/env python3
"""Stage read-only art assets from isolated art_c worktree and lock SHA-256 hashes of pinned inputs."""
import hashlib
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone

REPO_ROOT = "/home/antigravity/nancun1145/starfire"
OUT_DIR = os.path.join(REPO_ROOT, "exp_visual_states_d")
ART_WT = "/home/antigravity/worktrees/art_c"
SIM_WT = "/home/antigravity/worktrees/sim_v3"
T2_WT = "/home/antigravity/worktrees/render_t2"

PINNED = {
    "exp/harbor-review-c": "0061284fb0228e5b521bb60feac5420ca502f799",
    "feat/sim-core-v3": "dba16a53f2fee08301b48b70e4e9090eb637ff45",
    "exp/render-lab-t1-t5": "6076a9732e3e5227a8b30eeec51e8ff2930deb84",
}

ART_ASSETS_TO_STAGE = [
    # L2 manifests
    "assets/scenes_e/bronze_land/scene_manifest.json",
    "assets/scenes_e/bronze_land_cinema_exp/cinema_exp_manifest.json",
    "assets/scenes_e/bronze_land_cinema_exp/stages/stages_manifest.json",
    # L2 base wild
    "assets/scenes_e/bronze_land/base_wild.webp",
    "assets/scenes_e/bronze_land/base_wild_depth.png",
    "assets/scenes_e/bronze_land/base_wild_normal.webp",
    "assets/scenes_e/bronze_land/base_wild_emissive.webp",
    "assets/scenes_e/bronze_land/water_mask.webp",
    "assets/scenes_e/bronze_land/wind_mask.webp",
    # L2 sky & far mountains & cutouts
    "assets/scenes_e/bronze_land_cinema_exp/sky_clouds_tile.webp",
    "assets/scenes_e/bronze_land_cinema_exp/far_mountains_plane1.webp",
    "assets/scenes_e/bronze_land_cinema_exp/mid_cutout_masks.webp",
    "assets/scenes_e/bronze_land_cinema_exp/mid_cutout_wonder.webp",
    "assets/scenes_e/bronze_land_cinema_exp/stages/mid_cutout_stage1_masks.webp",
    # L2 clean-people variants
    "assets/scenes_e/bronze_land_cinema_exp/l2_river_clean_people.webp",
    "assets/scenes_e/bronze_land_cinema_exp/l2_industry_clean_people.webp",
    # L2 S2 zones (albedo, depth, emissive, normal, wind, water)
    "assets/scenes_e/bronze_land/zone_quarry.webp",
    "assets/scenes_e/bronze_land/zone_quarry_depth.png",
    "assets/scenes_e/bronze_land/zone_quarry_emissive.webp",
    "assets/scenes_e/bronze_land/zone_farm.webp",
    "assets/scenes_e/bronze_land/zone_farm_depth.png",
    "assets/scenes_e/bronze_land/zone_farm_emissive.webp",
    "assets/scenes_e/bronze_land/zone_center.webp",
    "assets/scenes_e/bronze_land/zone_center_depth.png",
    "assets/scenes_e/bronze_land/zone_center_emissive.webp",
    "assets/scenes_e/bronze_land/zone_industry.webp",
    "assets/scenes_e/bronze_land/zone_industry_depth.png",
    "assets/scenes_e/bronze_land/zone_industry_emissive.webp",
    "assets/scenes_e/bronze_land/zone_river.webp",
    "assets/scenes_e/bronze_land/zone_river_depth.png",
    "assets/scenes_e/bronze_land/zone_river_emissive.webp",
    "assets/scenes_e/bronze_land/zone_river_water.webp",
    "assets/scenes_e/bronze_land/zone_wonder_bronze.webp",
    "assets/scenes_e/bronze_land/zone_wonder_bronze_depth.png",
    "assets/scenes_e/bronze_land/zone_wonder_bronze_emissive.webp",
    # L2 S1 zones (albedo, depth, emissive, water)
    "assets/scenes_e/bronze_land_cinema_exp/stages/zone_quarry_s1.webp",
    "assets/scenes_e/bronze_land_cinema_exp/stages/zone_quarry_s1_depth.png",
    "assets/scenes_e/bronze_land_cinema_exp/stages/zone_quarry_s1_emissive.webp",
    "assets/scenes_e/bronze_land_cinema_exp/stages/zone_farm_s1.webp",
    "assets/scenes_e/bronze_land_cinema_exp/stages/zone_farm_s1_depth.png",
    "assets/scenes_e/bronze_land_cinema_exp/stages/zone_farm_s1_emissive.webp",
    "assets/scenes_e/bronze_land_cinema_exp/stages/zone_center_s1.webp",
    "assets/scenes_e/bronze_land_cinema_exp/stages/zone_center_s1_depth.png",
    "assets/scenes_e/bronze_land_cinema_exp/stages/zone_center_s1_emissive.webp",
    "assets/scenes_e/bronze_land_cinema_exp/stages/zone_industry_s1.webp",
    "assets/scenes_e/bronze_land_cinema_exp/stages/zone_industry_s1_depth.png",
    "assets/scenes_e/bronze_land_cinema_exp/stages/zone_industry_s1_emissive.webp",
    "assets/scenes_e/bronze_land_cinema_exp/stages/zone_river_s1.webp",
    "assets/scenes_e/bronze_land_cinema_exp/stages/zone_river_s1_depth.png",
    "assets/scenes_e/bronze_land_cinema_exp/stages/zone_river_s1_emissive.webp",
    "assets/scenes_e/bronze_land_cinema_exp/stages/zone_river_s1_water.webp",
    "assets/scenes_e/bronze_land_cinema_exp/stages/zone_wonder_bronze_s1.webp",
    "assets/scenes_e/bronze_land_cinema_exp/stages/zone_wonder_bronze_s1_depth.png",
    "assets/scenes_e/bronze_land_cinema_exp/stages/zone_wonder_bronze_s1_emissive.webp",
    # L2 proxy object ID (read-only picking reference)
    "exp_concept_proxy/assets/l2/l2_object_id.png",
    # L3 New 35mm full-S2 coherent view + masks/ids
    "exp_ai_pipeline/exp1_l2_to_l3/l3_coherent_nb3.png",
    "exp_ai_pipeline/exp1_l2_to_l3/l3_object_id.png",
    "exp_ai_pipeline/exp1_l2_to_l3/l3_depth_3d.png",
    "exp_ai_pipeline/exp1_l2_to_l3/l3_water_mask_3d.png",
    "exp_ai_pipeline/exp1_l2_to_l3/l2_full_s2.webp",
    # L3 Old 29mm clean view (dock unloading reference ONLY, not unbuilt fallback)
    "assets/scenes_e/bronze_land_cinema_exp/l3_river_clean/base.webp",
    "assets/scenes_e/bronze_land_cinema_exp/l3_river_clean/clean_meta.json",
    "assets/scenes_e/bronze_land_cinema_exp/l3_river_clean/l3_occluder_masks.webp",
    # Exp C annotations & baked map
    "exp_harbor_review/data/surfaces.json",
    "exp_harbor_review/data/fix.json",
    "exp_harbor_review/shots/baked.png",
]

ART_REF_DOCS = [
    "exp_harbor_review/REPORT.md",
    "exp_harbor_review/HANDOFF_D.md",
    "js/world/world_manager.js",
    "exp_concept_proxy/painterly_cinema_proxy_exp.js",
]

SIM_REF_FILES = [
    "js/sim/index.js",
    "js/sim/engine.js",
    "js/sim/visibility.js",
    "js/sim/formulas.js",
    "js/data/resources.js",
    "js/data/buildings.js",
    "js/data/techs.js",
    "js/data/mechanics.js",
    "tools/balance_sim/invariants.test.js",
]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def git_rev(cwd, ref="HEAD"):
    return subprocess.check_output(["git", "rev-parse", ref], cwd=cwd, text=True).strip()


def main():
    remote_heads = {}
    out = subprocess.check_output(["git", "ls-remote", "origin"], cwd=REPO_ROOT, text=True)
    for line in out.strip().splitlines():
        sha, ref = line.split("\t")
        if ref.startswith("refs/heads/"):
            b = ref[len("refs/heads/"):]
            if b in PINNED or b == "main":
                remote_heads[b] = sha

    branch_checks = {}
    for b, pinned_sha in PINNED.items():
        remote_sha = remote_heads.get(b)
        branch_checks[b] = {
            "pinnedCommit": pinned_sha,
            "remoteHead": remote_sha,
            "matchesPinned": (remote_sha == pinned_sha),
            "subsequentFixesFound": (remote_sha is not None and remote_sha != pinned_sha),
        }

    staged_assets = []
    total_bytes = 0
    for rel in ART_ASSETS_TO_STAGE:
        src = os.path.join(ART_WT, rel)
        dst = os.path.join(OUT_DIR, "assets_ro", rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        src_sha = sha256_file(src)
        dst_sha = sha256_file(dst)
        assert src_sha == dst_sha, f"Hash mismatch after staging {rel}"
        sz = os.path.getsize(dst)
        total_bytes += sz
        staged_assets.append({
            "sourceBranch": "exp/harbor-review-c",
            "sourceCommit": PINNED["exp/harbor-review-c"],
            "sourcePath": rel,
            "stagedPath": f"assets_ro/{rel}",
            "bytes": sz,
            "sha256": dst_sha,
        })

    ref_files = []
    for rel in ART_REF_DOCS:
        p = os.path.join(ART_WT, rel)
        ref_files.append({
            "sourceBranch": "exp/harbor-review-c",
            "sourceCommit": PINNED["exp/harbor-review-c"],
            "sourcePath": rel,
            "bytes": os.path.getsize(p),
            "sha256": sha256_file(p),
        })
    for rel in SIM_REF_FILES:
        p = os.path.join(SIM_WT, rel)
        ref_files.append({
            "sourceBranch": "feat/sim-core-v3",
            "sourceCommit": PINNED["feat/sim-core-v3"],
            "sourcePath": rel,
            "bytes": os.path.getsize(p),
            "sha256": sha256_file(p),
        })

    doc = {
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "workspaceMainHead": git_rev(REPO_ROOT, "HEAD"),
        "worktrees": {
            "art_c": {"path": ART_WT, "head": git_rev(ART_WT, "HEAD")},
            "sim_v3": {"path": SIM_WT, "head": git_rev(SIM_WT, "HEAD")},
            "render_t2": {"path": T2_WT, "head": git_rev(T2_WT, "HEAD"), "readStatus": "DEFERRED_UNTIL_STATIC_PASS"},
        },
        "branchParity": branch_checks,
        "stagedAssetCount": len(staged_assets),
        "stagedTotalBytes": total_bytes,
        "stagedAssets": staged_assets,
        "referenceSourceFiles": ref_files,
        "t2ReferenceFiles": [],
    }
    out_path = os.path.join(OUT_DIR, "data", "inputs.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
    print(f"Staged {len(staged_assets)} read-only art files ({total_bytes/1024/1024:.2f} MiB) -> {out_path}")
    print("Branch parity:", json.dumps(branch_checks, ensure_ascii=False))


if __name__ == "__main__":
    main()
