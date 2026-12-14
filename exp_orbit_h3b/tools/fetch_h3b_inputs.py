#!/usr/bin/env python3
"""
Starfire-I Orbital Station (Experiment 05-H3b / Hub Real-Time Material Bake)
Deterministic Pinned Upstream Input Fetcher & SHA-256 Verifier (Pure Python 3 Stdlib).

Fetches ONLY the strictly required read-only inputs for H3b (NO H2B R_manual/G_cleaned,
NO E6/M1, NO modification of H3 v1 or H2 v2):
  - H1   (ffa143041e01e9a947411b73df37603da393df59): station_spec.json, concept_art_hero.webp (already in repo)
  - H2A  (443d8d039347bc47b483b5efac0e88765240a850): exchange/station_v1/ & exchange/cowl_v1/
  - H2v2 (d038e3a0a41a059a11b6ce3049193d21c999c9f2): exp_orbit_h2_compare/ (already parent commit of exp/orbit-h3b!)
  - H3v1 (51071c104312ddd06ef3cbc891cfa801a1393735): paired_input.json, full_O/K/old_P videos,
         board_h3_shuttle_bore_opaque.png, paint_sources/, scripts/build_k_uv_textures.py
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import subprocess
import tarfile
from pathlib import Path
from typing import Dict, List

TOOLS_DIR = Path(__file__).resolve().parent
H3B_DIR = TOOLS_DIR.parent
REPO_ROOT = H3B_DIR.parent
CACHE_DIR = H3B_DIR / ".pinned_inputs"

PINNED = {
    "h1": {
        "commit": "ffa143041e01e9a947411b73df37603da393df59",
        "branch": "exp/orbit-station-h1",
    },
    "h2a": {
        "commit": "443d8d039347bc47b483b5efac0e88765240a850",
        "branch": "exp/orbit-h2a",
        "paths": [
            "exp_orbit_h2a/exchange/station_v1",
            "exp_orbit_h2a/exchange/cowl_v1",
        ],
    },
    "h2_v2": {
        "commit": "d038e3a0a41a059a11b6ce3049193d21c999c9f2",
        "branch": "exp/orbit-h2-compare",
    },
    "h3_v1": {
        "commit": "51071c104312ddd06ef3cbc891cfa801a1393735",
        "branch": "exp/orbit-h3",
        "paths": [
            "exp_orbit_h3/paired_input.json",
            "exp_orbit_h3/exchange/h3_eval_v1/freeze.json",
            "exp_orbit_h3/exchange/h3_eval_v1/deliverables/full_O_10s_720p.mp4",
            "exp_orbit_h3/exchange/h3_eval_v1/deliverables/full_K_10s_720p.mp4",
            "exp_orbit_h3/exchange/h3_eval_v1/deliverables/full_P_10s_720p.mp4",
            "exp_orbit_h3/exchange/h3_eval_v1/deliverables/board_h3_shuttle_bore_opaque.png",
            "exp_orbit_h3/exchange/h3_eval_v1/deliverables/qa_report_h3.json",
            "exp_orbit_h3/exchange/h3_eval_v1/keyframes_and_layers/keyframes",
            "exp_orbit_h3/exchange/h3_eval_v1/paint_sources",
            "exp_orbit_h3/exchange/h3_eval_v1/scripts/build_k_uv_textures.py",
        ],
    },
}

EXPECTED_HASHES: Dict[str, tuple[Path, str]] = {
    "h1_station_spec": (
        REPO_ROOT / "exp_orbit_station_h1/station_spec.json",
        "6ed289413f5c29c13e3946ac4b74f0609c3b20eee0f1cf3f37892d5b52dd9a4b",
    ),
    "h1_concept_art_hero": (
        REPO_ROOT / "exp_orbit_station_h1/assets/concept/concept_art_hero.webp",
        "336dd0e5e05181120fab0561eb7436dea759a5407ce42e955b685a7c96f557c8",
    ),
    "h2a_cowl_glb": (
        CACHE_DIR / "exp_orbit_h2a/exchange/cowl_v1/cowl.glb",
        "af4f6fc204e9a0fdd6b6dac0f7602fa11288a4d5090876bb40fa76c5f578b9b3",
    ),
    "h2a_station_v1_freeze": (
        CACHE_DIR / "exp_orbit_h2a/exchange/station_v1/freeze.json",
        "c1dc5880db964c17e4d398329b90a51412e6893952f9fbfd0e3c9034f780d382",
    ),
    "h2a_cowl_v1_freeze": (
        CACHE_DIR / "exp_orbit_h2a/exchange/cowl_v1/freeze.json",
        "6ea252907e514a5f05ca0e9c7557e25bbc7b36322a757868168fe39400971397",
    ),
    "h2_v2_freeze": (
        REPO_ROOT / "exp_orbit_h2_compare/exchange/h2_eval_v2/freeze.json",
        "ea73228cc2210ce0d3a69ee3cea0121daa1ba84e91afd0bf3be37271ce310805",
    ),
    "h3_v1_freeze": (
        CACHE_DIR / "exp_orbit_h3/exchange/h3_eval_v1/freeze.json",
        "68b69b243f809eb6059433963639c780ef8b8423d7f30dedd5878d725b528131",
    ),
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_commit(commit: str, fetch_missing: bool) -> None:
    r = subprocess.run(["git", "-C", str(REPO_ROOT), "cat-file", "-t", commit], capture_output=True, text=True)
    if r.returncode == 0 and r.stdout.strip() == "commit":
        return
    if not fetch_missing:
        raise RuntimeError(f"Missing commit {commit}; re-run with --fetch-missing")
    subprocess.run(["git", "-C", str(REPO_ROOT), "fetch", "origin", commit], check=True)


def extract_paths(commit: str, paths: List[str]) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cmd = ["git", "-C", str(REPO_ROOT), "archive", "--format=tar", commit, "--"] + paths
    proc = subprocess.run(cmd, capture_output=True, check=True)
    with tarfile.open(fileobj=io.BytesIO(proc.stdout), mode="r:") as tf:
        tf.extractall(path=CACHE_DIR, filter="data")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch-missing", action="store_true", help="Fetch pinned commits from origin if absent locally")
    args = parser.parse_args()

    for key in ("h2a", "h3_v1"):
        cfg = PINNED[key]
        ensure_commit(cfg["commit"], fetch_missing=args.fetch_missing)
        extract_paths(cfg["commit"], cfg["paths"])
        print(f"[OK] Extracted pinned {key} ({cfg['commit'][:10]}) into {CACHE_DIR}", flush=True)

    verified = {}
    for k, (path, expected) in EXPECTED_HASHES.items():
        if not path.is_file():
            raise FileNotFoundError(f"Required pinned input missing: {path}")
        actual = sha256_file(path)
        if actual != expected:
            raise ValueError(f"SHA-256 mismatch for {k} ({path}): expected {expected}, got {actual}")
        verified[k] = {"path": str(path.relative_to(REPO_ROOT)), "bytes": path.stat().st_size, "sha256": actual}
        print(f"  [VERIFIED] {k}: {actual[:16]}... ({path.stat().st_size:,} B)", flush=True)

    # Also record SHA-256 of the key paired videos (without duplicating them!)
    extra_videos = {
        "h2_v2_P_clean_video": REPO_ROOT / "exp_orbit_h2_compare/exchange/h2_eval_v2/media/videos/P_10s_720p_clean_v2.mp4",
        "h3_v1_O_video": CACHE_DIR / "exp_orbit_h3/exchange/h3_eval_v1/deliverables/full_O_10s_720p.mp4",
        "h3_v1_K_video": CACHE_DIR / "exp_orbit_h3/exchange/h3_eval_v1/deliverables/full_K_10s_720p.mp4",
        "h3_v1_old_P_fail_video": CACHE_DIR / "exp_orbit_h3/exchange/h3_eval_v1/deliverables/full_P_10s_720p.mp4",
    }
    for k, vp in extra_videos.items():
        verified[k] = {"path": str(vp.relative_to(REPO_ROOT)), "bytes": vp.stat().st_size, "sha256": sha256_file(vp)}

    out = CACHE_DIR / "verified_inputs.json"
    out.write_text(json.dumps(verified, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved verification summary to {out}", flush=True)


if __name__ == "__main__":
    main()
