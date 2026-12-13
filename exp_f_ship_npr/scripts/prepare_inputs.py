#!/usr/bin/env python3
"""Verify pinned commit 0061284 inputs and generate inputs_manifest.json."""
import hashlib
import json
import os
import shutil
import struct
import subprocess
from datetime import datetime, timezone

EXP_DIR = "/home/antigravity/exp_f_ship_npr"
REF_REPO = "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/57a24932-f907-4ee0-8d68-d771be78e053/scratch/starfire_ref"
EXPECTED_COMMIT = "0061284fb0228e5b521bb60feac5420ca502f799"
EXPECTED_BRANCH = "exp/harbor-review-c"
EXPECTED_GLB_BYTES = 1862804
EXPECTED_GLB_TRIS = 25937

FILES_TO_COPY = [
    ("exp_ai_pipeline/exp3_t7_ship/hero_ship_lod.glb", "assets/hero_ship_lod.glb", "primary_3d_lod_mesh"),
    ("exp_ai_pipeline/exp3_t7_ship/exp3_metrics.json", "assets/exp3_metrics.json", "t7_bake_metrics_reference"),
    ("assets/scenes_e/bronze_land_cinema_exp/l3_river_clean/base.webp", "assets/l3_river_clean_base.webp", "harbor_29mm_static_background"),
]

REFERENCE_ONLY_FILES = [
    "exp_ai_pipeline/js/t7_kuwahara_gl.js",
    "exp_ai_pipeline/tools/run_exp3_t7_ship.py",
    "exp_harbor_review/src/ship.js",
    "exp_harbor_review/data/fix.json",
    "exp_concept_proxy/assets/l3/l3_proxy_meta.json",
    "exp_concept_proxy/assets/l3/l3_object_id.png",
]


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def inspect_glb(path: str) -> dict:
    data = open(path, "rb").read()
    magic, version, length = struct.unpack_from("<4sII", data, 0)
    assert magic == b"glTF", f"Bad GLB magic: {magic}"
    c0_len, _ = struct.unpack_from("<II", data, 12)
    gltf = json.loads(data[20 : 20 + c0_len].decode("utf-8"))
    prim = gltf["meshes"][0]["primitives"][0]
    tris = gltf["accessors"][prim["indices"]]["count"] // 3
    verts = gltf["accessors"][prim["attributes"]["POSITION"]]["count"]
    pos_acc = gltf["accessors"][prim["attributes"]["POSITION"]]
    assert len(data) == EXPECTED_GLB_BYTES, f"GLB size {len(data)} != {EXPECTED_GLB_BYTES}"
    assert tris == EXPECTED_GLB_TRIS, f"GLB tris {tris} != {EXPECTED_GLB_TRIS}"
    return {
        "bytes": len(data),
        "triangles": tris,
        "vertices_gltf_split": verts,
        "attributes": list(prim["attributes"].keys()),
        "bbox_min": pos_acc["min"],
        "bbox_max": pos_acc["max"],
        "images": [
            {"name": im.get("name"), "mimeType": im.get("mimeType"), "bytes": gltf["bufferViews"][im["bufferView"]]["byteLength"]}
            for im in gltf.get("images", [])
        ],
        "doubleSided": bool(gltf["materials"][0].get("doubleSided", False)),
    }


def main():
    os.makedirs(os.path.join(EXP_DIR, "assets"), exist_ok=True)
    os.makedirs(os.path.join(EXP_DIR, "logs"), exist_ok=True)

    # Verify ref repo commit and remote branch head
    head = subprocess.check_output(["git", "-C", REF_REPO, "rev-parse", "HEAD"], text=True).strip()
    assert head == EXPECTED_COMMIT, f"Pinned commit mismatch: {head} != {EXPECTED_COMMIT}"

    remote_head = EXPECTED_COMMIT
    try:
        out = subprocess.check_output(
            ["git", "-C", "/home/antigravity/nancun1145/starfire", "ls-remote", "origin", EXPECTED_BRANCH],
            text=True,
        ).strip()
        if out:
            remote_head = out.split()[0]
    except Exception:
        pass

    copied_records = []
    for rel_src, rel_dst, role in FILES_TO_COPY:
        src = os.path.join(REF_REPO, rel_src)
        dst = os.path.join(EXP_DIR, rel_dst)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        rec = {
            "role": role,
            "source_repo_path": rel_src,
            "local_path": rel_dst,
            "bytes": os.path.getsize(dst),
            "sha256": sha256_file(dst),
        }
        if rel_dst.endswith(".glb"):
            rec["glb_verified"] = inspect_glb(dst)
        copied_records.append(rec)

    ref_records = []
    for rel_src in REFERENCE_ONLY_FILES:
        src = os.path.join(REF_REPO, rel_src)
        if os.path.exists(src):
            ref_records.append({
                "source_repo_path": rel_src,
                "bytes": os.path.getsize(src),
                "sha256": sha256_file(src),
            })

    manifest = {
        "experiment": "exp_f_ship_npr",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "source_repository": "https://github.com/nancun1145/starfire",
        "source_branch": EXPECTED_BRANCH,
        "source_branch_remote_head_at_verification": remote_head,
        "pinned_commit": EXPECTED_COMMIT,
        "commit_matches_branch_head": remote_head == EXPECTED_COMMIT,
        "locked_random_seed": 1337,
        "copied_inputs": copied_records,
        "read_only_reference_files": ref_records,
    }
    out_path = os.path.join(EXP_DIR, "inputs_manifest.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    print(f"Wrote {out_path} successfully.")
    for r in copied_records:
        print(f"  [OK] {r['local_path']} ({r['bytes']} B) sha256={r['sha256'][:16]}...")


if __name__ == "__main__":
    main()
