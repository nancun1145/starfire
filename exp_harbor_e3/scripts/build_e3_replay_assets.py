#!/opt/pyenv/shims/python3
"""
Build self-contained E3 offline replay assets & JS bundle:
  - Copies read-only state_gate_e2.js & e2_samples.json into exp_harbor_e3/replay/
  - Copies plate_v1/plate.png & receiver_deck.png into exp_harbor_e3/layers/e3_replay/static/
    so exp_harbor_e3/ is 100% self-contained when opened standalone or unzipped!
  - Writes exp_harbor_e3/replay/e3_replay_bundle.js embedding manifest, motion, samples,
    blind mapping, deck ROI, and keyframe metadata for offline file:// and HTTP replay.
"""
import argparse
import json
import shutil
from pathlib import Path


def main():
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="Build self-contained E3 replay bundle and static copies.")
    parser.add_argument("--e2-dir", type=Path, required=True)
    parser.add_argument("--plate-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, default=repo_root / "exp_harbor_e3")
    args = parser.parse_args()

    e2_dir = args.e2_dir.resolve()
    plate_dir = args.plate_dir.resolve()
    out_dir = args.out_dir.resolve()
    replay_dir = out_dir / "replay"
    static_dir = out_dir / "layers" / "e3_replay" / "static"
    replay_dir.mkdir(parents=True, exist_ok=True)
    static_dir.mkdir(parents=True, exist_ok=True)

    # Self-contained copies (read-only upstream never modified!)
    shutil.copy2(e2_dir / "replay" / "state_gate_e2.js", replay_dir / "state_gate_e2.js")
    shutil.copy2(e2_dir / "replay" / "e2_samples.json", replay_dir / "e2_samples.json")
    shutil.copy2(plate_dir / "plate.png", static_dir / "plate.png")
    shutil.copy2(plate_dir / "receiver_deck.png", static_dir / "receiver_deck.png")
    shutil.copy2(plate_dir / "occlusion" / "static_shadow_mask.png", static_dir / "static_shadow_mask.png")
    shutil.copy2(e2_dir / "layers" / "static" / "bg_clean.png", static_dir / "e2_bg_clean.png")
    shutil.copy2(e2_dir / "layers" / "static" / "bg_fg_occluders.png", static_dir / "e2_bg_fg_occluders.png")
    shutil.copy2(out_dir / "data" / "rg16_depth" / "static_rg16_id.png", static_dir / "static_rg16_id.png")

    # Copy compact E2 baseline shadow_on_deck ROI PNGs for self-contained Baseline mode
    sh_dst = out_dir / "layers" / "e3_replay" / "baseline_shadow"
    sh_dst.mkdir(parents=True, exist_ok=True)
    sh_src = e2_dir / "layers" / "sequence" / "shadow_on_deck"
    for f in range(240):
        shutil.copy2(sh_src / f"f{f:03d}.png", sh_dst / f"f{f:03d}.png")

    manifest = json.loads((e2_dir / "layers" / "layers_manifest.json").read_text(encoding="utf-8"))
    motion_e2 = json.loads((e2_dir / "motion_e2.json").read_text(encoding="utf-8"))
    samples = json.loads((replay_dir / "e2_samples.json").read_text(encoding="utf-8"))
    eval_doc = json.loads((out_dir / "qa" / "e3b_evaluation_qa.json").read_text(encoding="utf-8"))
    r0_meta = json.loads((out_dir / "qa" / "step4_differential_r0_r1_meta.json").read_text(encoding="utf-8"))
    blind_map = json.loads((out_dir / "qa" / "blind_xy_mapping.json").read_text(encoding="utf-8"))
    fg_lock = json.loads((out_dir / "foreground_lock.json").read_text(encoding="utf-8"))

    # Compact per-frame metadata (only ROIs + assetFrameIndex + cratePhase + per-frame diff metrics)
    compact_frames = []
    for f in range(240):
        fm = manifest["frames"][str(f)]
        mfr = motion_e2["frames"][f]
        pm = eval_doc["perFrameMetrics"][f]
        compact_frames.append({
            "f": f,
            "t": round(f / 24.0, 4),
            "cratePhase": mfr["cratePose"]["phase"],
            "shipRoi": fm["ship"]["roi"],
            "shipAssetF": fm["ship"]["assetFrameIndex"],
            "workerRoi": fm["worker"]["roi"],
            "crateRoi": fm["crate"]["roi"],
            "crateAssetF": fm["crate"]["assetFrameIndex"],
            "shadowRoi": fm["shadow_on_deck"]["roi"],
            "metrics": {
                "A": pm["A_T3"],
                "B_add": pm["B_add"],
                "B_rel": pm["B_rel"],
            },
        })

    bundle = {
        "schema": "starfire.e3_replay_bundle.v1",
        "renderMode": "PRE_BAKED_LINEAR_DEPTH_CANVAS2D",
        "width": 1344,
        "height": 756,
        "fps": 24,
        "totalFrames": 240,
        "depthScaleM": 0.003,
        "deckRoi": r0_meta["deckRoiTopLeftXYWH"],
        "selectedShipShader": eval_doc["f1VsF3Evaluation"]["selectedShipShader"],
        "chosenDiffFormula": eval_doc["differentialVsT3_240Frames"]["chosenDifferentialFormula"],
        "blindAssignment": {"X": blind_map["X"], "Y": blind_map["Y"]},
        "foregroundLockSummary": fg_lock["fixedCalibration"],
        "negativeTestsSummary": eval_doc["fiveNegativeStressTestsOnRealPlate"],
        "f1VsF3Summary": eval_doc["f1VsF3Evaluation"],
        "samplesPayload": samples,
        "frames": compact_frames,
    }
    out_js = replay_dir / "e3_replay_bundle.js"
    out_js.write_text("window.__E3_BUNDLE__ = " + json.dumps(bundle, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    print(f"[BUNDLE] Wrote {out_js} ({out_js.stat().st_size / 1024:.1f} KB) + self-contained static/rg16/shadow/gate files", flush=True)


if __name__ == "__main__":
    main()
