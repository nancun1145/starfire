#!/usr/bin/env python3
"""
Build exp_harbor_e2/replay/e2_samples.json from read-only E1 and D1 sources.
Parameterized CLI — zero hardcoded machine-specific paths.
"""
import argparse
import hashlib
import json
from pathlib import Path


def stable_stringify(obj):
    if obj is None or not isinstance(obj, (dict, list)):
        return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    if isinstance(obj, list):
        return "[" + ",".join(stable_stringify(x) for x in obj) + "]"
    keys = sorted(obj.keys())
    return "{" + ",".join(
        json.dumps(k, ensure_ascii=False) + ":" + stable_stringify(obj[k])
        for k in keys
    ) + "}"


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="Build locked E2 read-only samples JSON.")
    parser.add_argument(
        "--e1-samples",
        type=Path,
        default=repo_root / "exp_harbor_e1" / "data" / "e1_samples.json",
        help="Path to read-only E1 e1_samples.json",
    )
    default_d1 = repo_root.parents[1] / "worktrees" / "states_d" / "exp_visual_states_d" / "data" / "d1_samples.json"
    parser.add_argument(
        "--d1-samples",
        type=Path,
        default=default_d1,
        help="Path to read-only D1 d1_samples.json containing C01_river_locked_s0",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=repo_root / "exp_harbor_e2" / "replay" / "e2_samples.json",
        help="Output path for e2_samples.json",
    )
    args = parser.parse_args()

    e1_data = json.loads(args.e1_samples.read_text(encoding="utf-8"))
    d1_data = json.loads(args.d1_samples.read_text(encoding="utf-8"))

    e1_samples = e1_data["samples"]
    c01_matches = [s for s in d1_data["samples"] if s.get("id") == "C01_river_locked_s0"]
    if len(c01_matches) != 1:
        raise RuntimeError(f"Expected exactly 1 C01_river_locked_s0 in D1 samples, found {len(c01_matches)}")

    c01 = dict(c01_matches[0])
    c01["e2Role"] = "blocked_river_locked_s0"
    c01["expectedE2GateVerdict"] = "L2_SAFE_FALLBACK"
    c01["expectedCanPlayHarborDemo"] = False

    out_samples = []
    role_map = {
        "C13_wonder_100pct_complete": ("default_controlled_demo", "ALLOWED", True, "动作演示"),
        "F08_fresh_era2_wonder_complete": ("fresh_start_demo", "ALLOWED", True, "动作演示"),
        "H04_c_art_all_s2_demo": ("handcrafted_demo_only", "ALLOWED_HANDCRAFTED_DEMO_ONLY", True, "手填演示"),
        "F06_fresh_era2_watermill_s2_no_wharf": ("blocked_watermill_no_wharf", "L2_SAFE_FALLBACK", False, "禁止装卸"),
        "C07_case_B_wharf_s2_no_watermill": ("blocked_missing_zones", "L2_SAFE_FALLBACK", False, "禁止装卸"),
        "F07_fresh_era2_wonder_25pct": ("blocked_wonder_under_construction", "L2_SAFE_FALLBACK", False, "禁止装卸"),
        "F05_fresh_era2_bronze_harbor_no_wonder": ("blocked_harbor_no_wonder", "L2_SAFE_FALLBACK", False, "禁止装卸"),
    }

    for s in e1_samples:
        entry = dict(s)
        sid = entry["id"]
        calc_sha = sha256_text(stable_stringify(entry["snapshot"]))
        if calc_sha != entry.get("snapshotSha256"):
            raise RuntimeError(f"Hash mismatch for {sid}: expected {entry.get('snapshotSha256')}, got {calc_sha}")
        e2_role, exp_verdict, exp_play, badge = role_map[sid]
        entry["e2Role"] = e2_role
        entry["expectedE2GateVerdict"] = exp_verdict
        entry["expectedCanPlayHarborDemo"] = exp_play
        entry["e2DisplayBadge"] = badge
        entry["snapshotSha256Reverified"] = True
        out_samples.append(entry)

    # Verify C01_river_locked_s0 snapshot hash verbatim
    c01_calc = sha256_text(stable_stringify(c01["snapshot"]))
    if c01_calc != c01.get("snapshotSha256"):
        raise RuntimeError(f"Hash mismatch for C01_river_locked_s0: expected {c01.get('snapshotSha256')}, got {c01_calc}")
    c01["e2DisplayBadge"] = "禁止装卸"
    c01["snapshotSha256Reverified"] = True
    out_samples.append(c01)

    payload = {
        "schema": "starfire.e2_harbor_samples.v1",
        "parentCommit": "527d246b96fbe31cb5b63cf31165407db6607922",
        "sources": {
            "e1SamplesRel": "exp_harbor_e1/data/e1_samples.json",
            "e1SamplesSha256": sha256_file(args.e1_samples),
            "d1SamplesBranch": "exp/visual-states-d",
            "d1SamplesCommit": "d350222a176836585f67b86a150e873ce919b9ac",
            "d1SamplesSha256": sha256_file(args.d1_samples),
        },
        "simCoreRelease": e1_data.get("simCoreRelease", "V3.2"),
        "snapshotSchemaVersion": e1_data.get("snapshotSchemaVersion", "3.0.0"),
        "defaultNoParamSampleId": "C13_wonder_100pct_complete",
        "lockedPolicies": {
            "readOnly": True,
            "simDispatchAllowed": False,
            "zeroEconomicGain": True,
            "singleFireCompletionEvent": True,
            "noFallbackToC13OnExplicitInvalidInput": True,
            "clearCanvasOnAnyBlockedOrRejectedInput": True,
        },
        "sampleCount": len(out_samples),
        "samples": out_samples,
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {args.out} ({len(out_samples)} samples, all SHA-256 verified)")
    for s in out_samples:
        print(f"  - {s['id']}: sha={s['snapshotSha256'][:16]}... play={s['expectedCanPlayHarborDemo']} badge={s['e2DisplayBadge']}")


if __name__ == "__main__":
    main()
