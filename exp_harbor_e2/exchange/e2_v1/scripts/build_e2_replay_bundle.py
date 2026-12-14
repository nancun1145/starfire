#!/usr/bin/env python3
"""
Pack E2 read-only JSON data (samples, manifest, hand contact, compact 240f motion)
into exp_harbor_e2/replay/e2_replay_bundle.js so replay/index.html works 100% offline
on BOTH file:// and local HTTP servers without CORS failures.
"""
import argparse
import json
from pathlib import Path


def main():
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="Build offline JS data bundle for E2 replay reviewer.")
    parser.add_argument("--e2-dir", type=Path, default=repo_root / "exp_harbor_e2")
    args = parser.parse_args()

    e2_dir = args.e2_dir.resolve()
    samples = json.loads((e2_dir / "replay" / "e2_samples.json").read_text(encoding="utf-8"))
    manifest = json.loads((e2_dir / "layers" / "layers_manifest.json").read_text(encoding="utf-8"))
    motion = json.loads((e2_dir / "motion_e2.json").read_text(encoding="utf-8"))
    hand_qa = json.loads((e2_dir / "qa" / "hand_contact_f112_140.json").read_text(encoding="utf-8"))

    # Compact per-frame motion summary for fast browser load
    compact_frames = []
    for fr in motion["frames"]:
        sk = fr["skeletonJoints"]
        ct = fr["controllerTarget"]
        cp = fr["cratePose"]
        compact_frames.append({
            "frame": fr["frame"],
            "timeSec": fr["timeSec"],
            "phase": fr["phase"],
            "armKinState": fr["armKinState"],
            "cratePhase": cp["phase"],
            "crateCenterWorld": cp["centerWorld"],
            "crateBottomZM": cp["bottomZM"],
            "crateUV": cp["screenUV"],
            "shipDocked": fr["shipPose"]["docked"],
            "palmLUV": sk["palmLUV"],
            "palmRUV": sk["palmRUV"],
            "fingertipLUV": sk["fingertipLUV"],
            "fingertipRUV": sk["fingertipRUV"],
            "flatLUV": sk["flatLUV"],
            "flatRUV": sk["flatRUV"],
            "wristAngleLDeg": sk["wristAngleLDeg"],
            "wristAngleRDeg": sk["wristAngleRDeg"],
            "stanceL": ct["leftFoot"]["stance"],
            "stanceR": ct["rightFoot"]["stance"],
            "doubleSupport": ct["doubleSupport"],
        })

    # Detect which ship_rigging_fg overlay PNGs exist (f125..134)
    rig_fg_frames = {}
    rig_dir = e2_dir / "layers" / "sequence" / "ship_rigging_fg"
    if rig_dir.exists():
        # Store bounding box offsets from rigging pixels via layers_manifest or compute directly?
        # Even simpler: check image sizes via PNG IHDR (or keep full-frame/bbox in bundle!)
        pass

    bundle = {
        "samplesPayload": samples,
        "manifest": manifest,
        "handContact": hand_qa,
        "motionSummary": {
            "fps": motion["fps"],
            "totalFrames": motion["totalFrames"],
            "erratum_vzReleaseMps": motion["erratum_vzReleaseMps"],
            "crateContinuousIdentity": motion["crateContinuousIdentity"],
            "releaseMilestones": motion["releaseMilestones"],
            "frames": compact_frames,
        },
    }

    out_js = e2_dir / "replay" / "e2_replay_bundle.js"
    out_js.write_text(
        "window.STARFIRE_E2_BUNDLE = " + json.dumps(bundle, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )
    print(f"Wrote {out_js} ({out_js.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
