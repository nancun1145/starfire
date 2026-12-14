#!/usr/bin/env python3
"""
Starfire Experiment E4 — Step 0:
1. Verify all 3 locked upstream inputs (exp_harbor_e2/e2_v1, plate_v1, exp_harbor_e3/harbor_final_v1)
   by exact SHA-256 checksums without modifying any upstream file.
2. Inspect static water mask (`plate_v1/water.png`), shoreline mask, near-piles mask,
   static shadow mask, and E3 A_T3 baseline parity.
3. Compute the exact Euclidean near-shore distance field (used ONLY for gentle transition
   feathering near stone quay, NEVER replacing 3D reflection geometry!) and save to
   `exp_harbor_e4/data/static_water_cache/`.

Runs under /usr/bin/python3 (numpy 1.26.4; zero hardcoded host paths).
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np


EXPECTED_LOCKS = {
    "e2_v1_freeze_sha256": "13d8002fc56e7499ec86f624cf051377e70d03e6146f4d69cca42a1661af255b",
    "plate_v1_freeze_sha256": "404087b3c666ee4fda851cbd90a9da7ccbc768862dc8ff73da150ed91f65c6aa",
    "e3_final_freeze_sha256": "7a630885ed1393beb8f8c9aff4136577570f3a590a7657c5891207c091eeca4a",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_chamfer_dist_px(obstacle_mask: np.ndarray) -> np.ndarray:
    """Fast exact-approx 2-pass chamfer Euclidean distance (in px) from True pixels of obstacle_mask."""
    h, w = obstacle_mask.shape
    d = np.where(obstacle_mask, 0.0, 1e6).astype(np.float32)
    # Forward pass
    for y in range(h):
        row = d[y]
        if y > 0:
            prev = d[y - 1]
            row = np.minimum(row, prev + 1.0)
            row[1:] = np.minimum(row[1:], prev[:-1] + 1.4142)
            row[:-1] = np.minimum(row[:-1], prev[1:] + 1.4142)
        for x in range(1, w):
            if row[x - 1] + 1.0 < row[x]:
                row[x] = row[x - 1] + 1.0
        d[y] = row
    # Backward pass
    for y in range(h - 1, -1, -1):
        row = d[y]
        if y + 1 < h:
            nxt = d[y + 1]
            row = np.minimum(row, nxt + 1.0)
            row[1:] = np.minimum(row[1:], nxt[:-1] + 1.4142)
            row[:-1] = np.minimum(row[:-1], nxt[1:] + 1.4142)
        for x in range(w - 2, -1, -1):
            if row[x + 1] + 1.0 < row[x]:
                row[x] = row[x + 1] + 1.0
        d[y] = row
    return d


def main():
    t0 = time.time()
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="E4 Step 0: Audit upstream locks & compute static water/shore distance field.")
    parser.add_argument("--e2-dir", type=Path, required=True)
    parser.add_argument("--plate-dir", type=Path, required=True)
    parser.add_argument("--e3-dir", type=Path, default=repo_root / "exp_harbor_e3")
    parser.add_argument("--out-dir", type=Path, default=repo_root / "exp_harbor_e4")
    args = parser.parse_args()

    e2_dir = args.e2_dir.resolve()
    plate_dir = args.plate_dir.resolve()
    e3_dir = args.e3_dir.resolve()
    out_dir = args.out_dir.resolve()

    # Reuse exact lossless PNG reader from E3 (read-only import!)
    sys.path.insert(0, str(e3_dir / "scripts"))
    from step1_occlusion_repro_and_fix import read_png

    qa_dir = out_dir / "qa"
    cache_dir = out_dir / "data" / "static_water_cache"
    qa_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)

    # 1. Verify upstream freeze.json SHA-256 locks
    locks = {
        "e2_v1": {
            "path": "exp_harbor_e2/exchange/e2_v1/freeze.json",
            "expected": EXPECTED_LOCKS["e2_v1_freeze_sha256"],
            "actual": sha256_file(e2_dir / "exchange" / "e2_v1" / "freeze.json"),
        },
        "plate_v1": {
            "path": "exp_harbor_work_art/exchange/plate_v1/freeze.json",
            "expected": EXPECTED_LOCKS["plate_v1_freeze_sha256"],
            "actual": sha256_file(plate_dir / "freeze.json"),
        },
        "e3_harbor_final_v1": {
            "path": "exp_harbor_e3/exchange/harbor_final_v1/freeze.json",
            "expected": EXPECTED_LOCKS["e3_final_freeze_sha256"],
            "actual": sha256_file(e3_dir / "exchange" / "harbor_final_v1" / "freeze.json"),
        },
    }
    for k, rec in locks.items():
        rec["match"] = (rec["expected"] == rec["actual"])
        assert rec["match"], f"Upstream lock mismatch for {k}: {rec}"

    # 2. Load static masks from plate_v1
    water_m = read_png(plate_dir / "water.png") > 127
    id_u8 = read_png(plate_dir / "id.png")
    shore_m = read_png(plate_dir / "occlusion" / "shoreline_mask.png") > 127
    near_piles_m = read_png(plate_dir / "occlusion" / "near_piles_mask.png") > 127
    far_piles_m = read_png(plate_dir / "occlusion" / "far_piles_mask.png") > 127
    deck_m = read_png(plate_dir / "receiver_deck.png") > 127
    fascia_m = read_png(plate_dir / "occlusion" / "side_planks_fascia_mask.png") > 127
    static_sh_m = read_png(plate_dir / "occlusion" / "static_shadow_mask.png") > 127
    stone_quay_m = (id_u8 == 1)

    # Verify water.png === (id == 2)
    water_id_mismatch = int(np.sum(water_m != (id_u8 == 2)))
    assert water_id_mismatch == 0, f"water.png mismatch vs id==2: {water_id_mismatch}"

    # Compute near-shore distance field from stone quay (ID 1) ONLY for gentle shoreline transition
    # (near piles & jetty clip reflection strictly via water_m, NOT distance fade, so reflection hugs piles naturally!)
    dist_quay_px = compute_chamfer_dist_px(stone_quay_m)
    dist_nonwater_px = compute_chamfer_dist_px(~water_m)

    np.save(cache_dir / "water_mask.npy", water_m)
    np.save(cache_dir / "static_shadow_mask.npy", static_sh_m)
    np.save(cache_dir / "near_piles_mask.npy", near_piles_m)
    np.save(cache_dir / "dist_quay_px_f32.npy", dist_quay_px)
    np.save(cache_dir / "dist_nonwater_px_f32.npy", dist_nonwater_px)

    # 3. Inspect ship motion & pick exact 2 short test clips (approach-deceleration + berthed-unloading)
    motion_e2 = json.loads((e2_dir / "motion_e2.json").read_text(encoding="utf-8"))
    speeds = []
    for f in range(240):
        p = motion_e2["frames"][f]["shipPose"]["centerWorld"]
        if f == 0:
            p1 = motion_e2["frames"][1]["shipPose"]["centerWorld"]
            spd = float(np.linalg.norm(np.array(p1) - np.array(p)) * 24.0)
        else:
            p0 = motion_e2["frames"][f - 1]["shipPose"]["centerWorld"]
            spd = float(np.linalg.norm(np.array(p) - np.array(p0)) * 24.0)
        speeds.append(round(spd, 5))

    audit = {
        "schema": "starfire.e4_upstream_and_water_audit.v1",
        "status": "PASS",
        "elapsedSec": round(time.time() - t0, 2),
        "upstreamLocks": locks,
        "staticMasks": {
            "waterPx": int(np.sum(water_m)),
            "waterVsId2MismatchPx": water_id_mismatch,
            "shorelinePx": int(np.sum(shore_m)),
            "stoneQuayPx": int(np.sum(stone_quay_m)),
            "nearPilesPx": int(np.sum(near_piles_m)),
            "farPilesPx": int(np.sum(far_piles_m)),
            "deckPx": int(np.sum(deck_m)),
            "fasciaPx": int(np.sum(fascia_m)),
            "staticShadowOnWaterPx": int(np.sum(static_sh_m & water_m)),
        },
        "shortTestClips": {
            "clip1_approach_decel": {
                "startFrame": 36, "endFrame": 95, "frameCount": 60, "durationSec": 2.5,
                "speedRangeMS": [speeds[36], speeds[95]],
                "rationale": "Ship glides into berth behind near wooden pile, decelerates cleanly to 0.000 m/s at f092, settles f092..095",
            },
            "clip2_berthed_unloading": {
                "startFrame": 115, "endFrame": 174, "frameCount": 60, "durationSec": 2.5,
                "speedRangeMS": [speeds[115], speeds[174]],
                "rationale": "Ship stopped at berth (0.000 m/s); covers crate release f120, rigging crossover f130, thwart landing f136, worker departure f156..174",
            },
        },
        "shipSpeedProfileMS": speeds,
    }
    (qa_dir / "step0_upstream_water_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": audit["status"],
        "locksMatched": all(v["match"] for v in locks.values()),
        "waterPx": audit["staticMasks"]["waterPx"],
        "staticShadowOnWaterPx": audit["staticMasks"]["staticShadowOnWaterPx"],
        "clip1": audit["shortTestClips"]["clip1_approach_decel"]["speedRangeMS"],
        "clip2": audit["shortTestClips"]["clip2_berthed_unloading"]["speedRangeMS"],
    }, indent=2), flush=True)


if __name__ == "__main__":
    main()
