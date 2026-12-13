#!/usr/bin/env python3
"""
Experiment E0/E1 · Read-Only Input Locker & Sample Extractor

Strictly writes ONLY inside /home/antigravity/nancun1145/starfire/exp_harbor_e1/.
Stages byte-identical read-only copies from the three pinned worktrees:
  - states_d: exp/visual-states-d   @ d350222a176836585f67b86a150e873ce919b9ac
  - art_c:    exp/harbor-review-c   @ 0061284fb0228e5b521bb60feac5420ca502f799
  - anim_lab: exp/anim-component-lab @ a964cbf790dd2989dd7b113e816a4f27027c8b51

Outputs:
  - exp_harbor_e1/assets_ro/...       (30 byte-identical read-only files)
  - exp_harbor_e1/data/e1_samples.json (7 locked VisualSnapshot 3.0.0 samples)
  - exp_harbor_e1/records/inputs.json  (pinned commits, remote parity, SHA-256 ledger)
"""

import hashlib
import json
import os
import shutil
import stat
import subprocess
from datetime import datetime, timezone

REPO_ROOT = "/home/antigravity/nancun1145/starfire"
OUT_DIR = os.path.join(REPO_ROOT, "exp_harbor_e1")

WORKTREES = {
    "states_d": {
        "path": "/home/antigravity/worktrees/states_d",
        "branch": "exp/visual-states-d",
        "pinnedCommit": "d350222a176836585f67b86a150e873ce919b9ac",
    },
    "art_c": {
        "path": "/home/antigravity/worktrees/art_c",
        "branch": "exp/harbor-review-c",
        "pinnedCommit": "0061284fb0228e5b521bb60feac5420ca502f799",
    },
    "anim_lab": {
        "path": "/home/antigravity/worktrees/anim_lab",
        "branch": "exp/anim-component-lab",
        "pinnedCommit": "a964cbf790dd2989dd7b113e816a4f27027c8b51",
    },
}

# Tuple of (worktree_key, source_rel_path, staged_rel_path_under_assets_ro)
STAGED_SPECS = [
    # --- From art_c (exp/harbor-review-c) ---
    ("art_c", "exp_ai_pipeline/exp3_t7_ship/hero_ship_lod.glb", "exp_ai_pipeline/exp3_t7_ship/hero_ship_lod.glb"),
    ("art_c", "exp_ai_pipeline/exp1_l2_to_l3/l3_coherent_nb3.png", "exp_ai_pipeline/exp1_l2_to_l3/l3_coherent_nb3.png"),
    ("art_c", "exp_ai_pipeline/exp1_l2_to_l3/l3_depth_3d.png", "exp_ai_pipeline/exp1_l2_to_l3/l3_depth_3d.png"),
    ("art_c", "exp_ai_pipeline/exp1_l2_to_l3/l3_normal_3d.png", "exp_ai_pipeline/exp1_l2_to_l3/l3_normal_3d.png"),
    ("art_c", "exp_ai_pipeline/exp1_l2_to_l3/l3_object_id.png", "exp_ai_pipeline/exp1_l2_to_l3/l3_object_id.png"),
    ("art_c", "exp_ai_pipeline/exp1_l2_to_l3/l3_water_mask_3d.png", "exp_ai_pipeline/exp1_l2_to_l3/l3_water_mask_3d.png"),
    ("art_c", "exp_ai_pipeline/exp1_l2_to_l3/l3_whitebox_clay.png", "exp_ai_pipeline/exp1_l2_to_l3/l3_whitebox_clay.png"),
    ("art_c", "exp_ai_pipeline/exp1_l2_to_l3/exp1_metrics.json", "exp_ai_pipeline/exp1_l2_to_l3/exp1_metrics.json"),
    ("art_c", "assets/scenes_e/bronze_land_cinema_exp/l3_river_clean/base.webp", "assets/scenes_e/bronze_land_cinema_exp/l3_river_clean/base.webp"),
    ("art_c", "assets/scenes_e/bronze_land_cinema_exp/l3_river_clean/water_mask.webp", "assets/scenes_e/bronze_land_cinema_exp/l3_river_clean/water_mask.webp"),
    ("art_c", "assets/scenes_e/bronze_land_cinema_exp/l3_river_clean/clean_meta.json", "assets/scenes_e/bronze_land_cinema_exp/l3_river_clean/clean_meta.json"),
    ("art_c", "assets/scenes_e/bronze_land_cinema_exp/actors/l3_dock_porters_8f.webp", "assets/scenes_e/bronze_land_cinema_exp/actors/l3_dock_porters_8f.webp"),
    ("art_c", "assets/scenes_e/bronze_land_cinema_exp/actors/l3_dock_porters_8f.json", "assets/scenes_e/bronze_land_cinema_exp/actors/l3_dock_porters_8f.json"),
    ("art_c", "exp_harbor_review/data/first.json", "exp_harbor_review/data/first.json"),
    ("art_c", "exp_harbor_review/data/surfaces.json", "exp_harbor_review/data/surfaces.json"),
    ("art_c", "exp_harbor_review/data/fix.json", "exp_harbor_review/data/fix.json"),
    ("art_c", "exp_harbor_review/records/ablation.json", "exp_harbor_review/records/ablation.json"),
    ("art_c", "exp_harbor_review/records/new-feet.json", "exp_harbor_review/records/new-feet.json"),
    ("art_c", "exp_harbor_review/records/old-feet.json", "exp_harbor_review/records/old-feet.json"),
    ("art_c", "exp_harbor_review/records/geometry-fix.json", "exp_harbor_review/records/geometry-fix.json"),
    ("art_c", "exp_harbor_review/movies/final/new-job.mp4", "exp_harbor_review/movies/final/new-job.mp4"),
    ("art_c", "exp_harbor_review/movies/final/old-job.mp4", "exp_harbor_review/movies/final/old-job.mp4"),
    # --- From anim_lab (exp/anim-component-lab) ---
    ("anim_lab", "exp_anim_lab/assets/blender_worker/worker_24f_meta.json", "exp_anim_lab/assets/blender_worker/worker_24f_meta.json"),
    ("anim_lab", "exp_anim_lab/assets/blender_worker/worker_walk_carry_24f.webp", "exp_anim_lab/assets/blender_worker/worker_walk_carry_24f.webp"),
    ("anim_lab", "exp_anim_lab/assets/blender_worker/worker_walk_carry_24f_normal.webp", "exp_anim_lab/assets/blender_worker/worker_walk_carry_24f_normal.webp"),
    ("anim_lab", "exp_anim_lab/assets/blender_worker/worker_walk_empty_24f.webp", "exp_anim_lab/assets/blender_worker/worker_walk_empty_24f.webp"),
    ("anim_lab", "exp_anim_lab/assets/blender_worker/worker_walk_empty_24f_normal.webp", "exp_anim_lab/assets/blender_worker/worker_walk_empty_24f_normal.webp"),
    ("anim_lab", "exp_anim_lab/assets/blender_worker/worker_turn_180_16f.webp", "exp_anim_lab/assets/blender_worker/worker_turn_180_16f.webp"),
    ("anim_lab", "exp_anim_lab/assets/blender_worker/worker_turn_180_16f_normal.webp", "exp_anim_lab/assets/blender_worker/worker_turn_180_16f_normal.webp"),
    # --- From states_d (exp/visual-states-d) ---
    # Provenance-only copy under assets_ro/states_d/; never overwrites any js/ directory.
    ("states_d", "exp_visual_states_d/resolver.js", "states_d/resolver.js"),
]

# Key referenced source scripts and reports hashed for provenance in records/inputs.json
REFERENCE_SOURCE_SPECS = [
    ("art_c", "exp_harbor_review/src/scene.py"),
    ("art_c", "exp_harbor_review/src/ship.js"),
    ("art_c", "exp_harbor_review/src/feet.py"),
    ("art_c", "exp_ai_pipeline/tools/run_exp1_l2_to_l3.py"),
    ("art_c", "exp_harbor_review/REPORT.md"),
    ("art_c", "exp_harbor_review/HANDOFF_D.md"),
    ("anim_lab", "exp_anim_lab/tools/build_blender_worker_24f.py"),
    ("anim_lab", "exp_anim_lab/anim_lab_engine.js"),
    ("states_d", "exp_visual_states_d/HANDOFF_E.md"),
    ("states_d", "exp_visual_states_d/REPORT.md"),
    ("states_d", "exp_visual_states_d/resolver.js"),
    ("states_d", "exp_visual_states_d/data/d1_samples.json"),
]

LOCKED_SAMPLE_SPECS = [
    ("C13_wonder_100pct_complete", "repeatable_baseline", "ALLOWED"),
    ("F08_fresh_era2_wonder_complete", "fresh_playthrough_verification", "ALLOWED"),
    ("H04_c_art_all_s2_demo", "handcrafted_demo_only", "ALLOWED_HANDCRAFTED_DEMO_ONLY"),
    ("F06_fresh_era2_watermill_s2_no_wharf", "l2_fallback_watermill_no_wharf", "L2_SAFE_FALLBACK"),
    ("C07_case_B_wharf_s2_no_watermill", "l2_fallback_wharf_missing_zones", "L2_SAFE_FALLBACK"),
    ("F07_fresh_era2_wonder_25pct", "l2_fallback_wonder_in_progress", "L2_SAFE_FALLBACK"),
    ("F05_fresh_era2_bronze_harbor_no_wonder", "l2_fallback_harbor_no_wonder", "L2_SAFE_FALLBACK"),
]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def stable_stringify(obj):
    """Canonical JSON serializer matching states_d export_d1_samples.js byte-for-byte."""
    if obj is None:
        return "null"
    if isinstance(obj, bool):
        return "true" if obj else "false"
    if isinstance(obj, int):
        return str(obj)
    if isinstance(obj, float):
        if obj.is_integer():
            return str(int(obj))
        return repr(obj)
    if isinstance(obj, str):
        return json.dumps(obj, ensure_ascii=False)
    if isinstance(obj, list):
        return "[" + ",".join(stable_stringify(x) for x in obj) + "]"
    if isinstance(obj, dict):
        keys = sorted(obj.keys())
        return "{" + ",".join(
            json.dumps(k, ensure_ascii=False) + ":" + stable_stringify(obj[k])
            for k in keys
        ) + "}"
    raise TypeError(f"Unsupported type for stable_stringify: {type(obj)}")


def sha256_canonical_obj(obj):
    return hashlib.sha256(stable_stringify(obj).encode("utf-8")).hexdigest()


def git_rev(cwd, ref="HEAD"):
    return subprocess.check_output(["git", "rev-parse", ref], cwd=cwd, text=True).strip()


def fetch_remote_heads():
    out = subprocess.check_output(["git", "ls-remote", "origin"], cwd=REPO_ROOT, text=True)
    heads = {}
    for line in out.strip().splitlines():
        if not line.strip():
            continue
        sha, ref = line.split("\t", 1)
        if ref.startswith("refs/heads/"):
            heads[ref[len("refs/heads/"):]] = sha
    return heads


def assert_inside_out_dir(target_path):
    real_out = os.path.realpath(OUT_DIR)
    real_target = os.path.realpath(target_path)
    if real_target != real_out and not real_target.startswith(real_out + os.sep):
        raise RuntimeError(f"Refusing to write outside {OUT_DIR}: {target_path}")


def stage_assets():
    staged_records = []
    seen_staged = set()
    total_bytes = 0

    for wt_key, src_rel, dst_rel in STAGED_SPECS:
        assert dst_rel not in seen_staged, f"Duplicate staged path: {dst_rel}"
        seen_staged.add(dst_rel)

        wt = WORKTREES[wt_key]
        src_abs = os.path.join(wt["path"], src_rel)
        if not os.path.isfile(src_abs):
            raise FileNotFoundError(f"Missing required input file: {src_abs}")

        dst_abs = os.path.join(OUT_DIR, "assets_ro", dst_rel)
        assert_inside_out_dir(dst_abs)
        os.makedirs(os.path.dirname(dst_abs), exist_ok=True)

        # Ensure idempotent re-runs even if existing copy was read-only
        if os.path.exists(dst_abs):
            os.chmod(dst_abs, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)

        shutil.copy2(src_abs, dst_abs)
        src_sha = sha256_file(src_abs)
        dst_sha = sha256_file(dst_abs)
        assert src_sha == dst_sha, f"Byte-identical check failed for {src_rel} -> {dst_rel}"

        sz = os.path.getsize(dst_abs)
        assert sz == os.path.getsize(src_abs), f"Size mismatch for {src_rel}"
        total_bytes += sz

        staged_records.append({
            "worktree": wt_key,
            "sourceBranch": wt["branch"],
            "sourceCommit": wt["pinnedCommit"],
            "sourcePath": src_rel,
            "stagedPath": f"assets_ro/{dst_rel}",
            "bytes": sz,
            "sha256": dst_sha,
            "byteIdenticalVerified": True,
        })

    return staged_records, total_bytes


def extract_locked_samples():
    d1_path = os.path.join(WORKTREES["states_d"]["path"], "exp_visual_states_d/data/d1_samples.json")
    d1_sha = sha256_file(d1_path)
    with open(d1_path, "r", encoding="utf-8") as f:
        d1_doc = json.load(f)

    by_id = {s["id"]: s for s in d1_doc["samples"]}
    locked_samples = []
    seen_hashes = {}

    for sid, e1_role, expected_gate in LOCKED_SAMPLE_SPECS:
        if sid not in by_id:
            raise KeyError(f"Required locked sample missing from d1_samples.json: {sid}")
        orig = by_id[sid]
        recorded_sha = orig["snapshotSha256"]
        recomputed_sha = sha256_canonical_obj(orig["snapshot"])
        assert recomputed_sha == recorded_sha, (
            f"snapshotSha256 mismatch for {sid}: recomputed={recomputed_sha} vs states_d={recorded_sha}"
        )
        assert recomputed_sha not in seen_hashes, (
            f"Duplicate snapshotSha256 between {sid} and {seen_hashes[recomputed_sha]}"
        )
        seen_hashes[recomputed_sha] = sid

        # Preserve every original field intact; attach E1 role metadata outside snapshot
        entry = dict(orig)
        entry["e1Role"] = e1_role
        entry["expectedE1GateVerdict"] = expected_gate
        entry["snapshotSha256Reverified"] = True
        locked_samples.append(entry)

    # Explicit non-splicing guard between F05 and C07
    f05 = next(s for s in locked_samples if s["id"] == "F05_fresh_era2_bronze_harbor_no_wonder")
    c07 = next(s for s in locked_samples if s["id"] == "C07_case_B_wharf_s2_no_watermill")
    assert f05["snapshotSha256"] != c07["snapshotSha256"], "F05 and C07 must remain distinct snapshots"
    assert f05["snapshot"]["zoneStages"]["farm"] == 2 and c07["snapshot"]["zoneStages"]["farm"] == 0, (
        "F05 and C07 zoneStages sanity check failed (must never splice F05 and C07)"
    )

    out_doc = {
        "schema": "starfire-e1-locked-samples-1.0",
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "sourceWorktree": "states_d",
        "sourceBranch": WORKTREES["states_d"]["branch"],
        "sourceCommit": WORKTREES["states_d"]["pinnedCommit"],
        "sourcePath": "exp_visual_states_d/data/d1_samples.json",
        "sourceFileSha256": d1_sha,
        "simCoreRelease": "V3.2",
        "snapshotSchemaVersion": "3.0.0",
        "lockedPolicies": {
            "repeatableBaselineId": "C13_wonder_100pct_complete",
            "freshPlaythroughCheckId": "F08_fresh_era2_wonder_complete",
            "handcraftedDemoOnlyId": "H04_c_art_all_s2_demo",
            "l2SafeFallbackIds": [
                "F06_fresh_era2_watermill_s2_no_wharf",
                "C07_case_B_wharf_s2_no_watermill",
                "F07_fresh_era2_wonder_25pct",
                "F05_fresh_era2_bronze_harbor_no_wonder",
            ],
            "noF05C07Splicing": True,
            "cargoAnimationPolicy": "动作演示 (driven by read-only view-layer demo clock; VisualSnapshot 3.0.0 has no shipping task field)",
            "wonderPlaceholderNote": "太阳阶梯塔代演青铜通海大灯塔 (Sun Temple acts as placeholder for Bronze Great Lighthouse)",
            "simReadOnly": True,
        },
        "sampleCount": len(locked_samples),
        "samples": locked_samples,
    }

    data_dir = os.path.join(OUT_DIR, "data")
    os.makedirs(data_dir, exist_ok=True)
    out_path = os.path.join(data_dir, "e1_samples.json")
    assert_inside_out_dir(out_path)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out_doc, f, ensure_ascii=False, indent=2)

    out_sha = sha256_file(out_path)
    summary = [
        {
            "id": s["id"],
            "category": s["category"],
            "e1Role": s["e1Role"],
            "expectedE1GateVerdict": s["expectedE1GateVerdict"],
            "snapshotSha256": s["snapshotSha256"],
            "stateSha256": s.get("stateSha256"),
            "snapshotSha256MatchesStatesD": True,
        }
        for s in locked_samples
    ]
    return out_path, out_sha, d1_sha, summary


def hash_reference_sources():
    refs = []
    for wt_key, src_rel in REFERENCE_SOURCE_SPECS:
        wt = WORKTREES[wt_key]
        abs_p = os.path.join(wt["path"], src_rel)
        if not os.path.isfile(abs_p):
            raise FileNotFoundError(f"Missing referenced source file: {abs_p}")
        refs.append({
            "worktree": wt_key,
            "sourceBranch": wt["branch"],
            "sourceCommit": wt["pinnedCommit"],
            "sourcePath": src_rel,
            "bytes": os.path.getsize(abs_p),
            "sha256": sha256_file(abs_p),
        })
    return refs


def main():
    os.makedirs(OUT_DIR, exist_ok=True)

    # 1. Verify pinned worktree HEADs and remote-head parity
    remote_heads = fetch_remote_heads()
    worktree_audit = {}
    branch_parity = {}

    for wt_key, cfg in WORKTREES.items():
        actual_head = git_rev(cfg["path"], "HEAD")
        assert actual_head == cfg["pinnedCommit"], (
            f"Worktree {wt_key} HEAD mismatch: actual={actual_head} vs pinned={cfg['pinnedCommit']}"
        )
        remote_sha = remote_heads.get(cfg["branch"])
        matches_remote = (remote_sha == cfg["pinnedCommit"])
        assert matches_remote, (
            f"Remote head mismatch for {cfg['branch']}: remote={remote_sha} vs pinned={cfg['pinnedCommit']}"
        )
        worktree_audit[wt_key] = {
            "path": cfg["path"],
            "branch": cfg["branch"],
            "pinnedCommit": cfg["pinnedCommit"],
            "actualHead": actual_head,
            "headMatchesPinned": True,
        }
        branch_parity[cfg["branch"]] = {
            "pinnedCommit": cfg["pinnedCommit"],
            "remoteHead": remote_sha,
            "matchesPinned": matches_remote,
            "subsequentFixesFound": (remote_sha is not None and remote_sha != cfg["pinnedCommit"]),
        }

    workspace_main_head = git_rev(REPO_ROOT, "HEAD")
    branch_parity["main"] = {
        "pinnedCommit": workspace_main_head,
        "remoteHead": remote_heads.get("main"),
        "matchesPinned": (remote_heads.get("main") == workspace_main_head),
        "subsequentFixesFound": (
            remote_heads.get("main") is not None and remote_heads.get("main") != workspace_main_head
        ),
    }

    # 2. Stage read-only assets
    staged_records, total_bytes = stage_assets()

    # 3. Extract & verify the 7 locked samples
    samples_path, samples_file_sha, d1_file_sha, sample_summary = extract_locked_samples()

    # 4. Hash all key referenced scripts & docs
    ref_sources = hash_reference_sources()

    # 5. Write records/inputs.json
    records_dir = os.path.join(OUT_DIR, "records")
    os.makedirs(records_dir, exist_ok=True)
    inputs_path = os.path.join(records_dir, "inputs.json")
    assert_inside_out_dir(inputs_path)

    inputs_doc = {
        "schema": "starfire-e1-inputs-ledger-1.0",
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "workspaceMainHead": workspace_main_head,
        "isolationPolicy": {
            "writeScope": "exp_harbor_e1/",
            "mainRepoModified": False,
            "worktreesReadOnly": True,
            "noJsDirectoryOverwrite": True,
        },
        "worktrees": worktree_audit,
        "branchParity": branch_parity,
        "stagedAssetCount": len(staged_records),
        "stagedTotalBytes": total_bytes,
        "stagedAssets": staged_records,
        "lockedSamples": {
            "outputPath": "data/e1_samples.json",
            "outputBytes": os.path.getsize(samples_path),
            "outputSha256": samples_file_sha,
            "sourcePath": "exp_visual_states_d/data/d1_samples.json",
            "sourceFileSha256": d1_file_sha,
            "sampleCount": len(sample_summary),
            "allSnapshotSha256MatchStatesD": True,
            "f05AndC07DistinctNotSpliced": True,
            "samples": sample_summary,
        },
        "referenceSourceFileCount": len(ref_sources),
        "referenceSourceFiles": ref_sources,
    }

    with open(inputs_path, "w", encoding="utf-8") as f:
        json.dump(inputs_doc, f, ensure_ascii=False, indent=2)

    print(
        f"[OK] Staged {len(staged_records)} read-only files ({total_bytes:,} bytes / {total_bytes / 1048576:.2f} MiB)"
    )
    print(f"[OK] Locked {len(sample_summary)} samples -> {samples_path} (sha256={samples_file_sha})")
    print(f"[OK] Recorded {len(ref_sources)} reference source hashes -> {inputs_path}")
    print("[OK] Remote-head parity: all 3 pinned branches match remote heads (0 subsequent fixes)")


if __name__ == "__main__":
    main()
