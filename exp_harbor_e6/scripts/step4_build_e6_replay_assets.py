#!/opt/pyenv/shims/python3
"""
Starfire Experiment E6-Motion — Step 4:
Stage minimal locked upstream assets into `exp_harbor_e6/layers/replay_assets/` and build
`exp_harbor_e6/replay/e6_replay_bundle.js` so `exp_harbor_e6/replay/index.html` opens directly
from the standalone delivery directory or unzipped archive with ZERO external runtime dependencies!

Note: E6's own rendered layers (`layers/worker_e6_f1_*`, `layers/crate_e6_f1_*`, `layers/deck_A_T3_alpha_e6`)
are referenced directly in-place (zero duplicate copies inside the delivery folder or ZIP!).
"""
import argparse
import json
import shutil
from pathlib import Path


def sync_png_dir(src: Path, dst: Path, max_frame: int | None = None):
    dst.mkdir(parents=True, exist_ok=True)
    for fp in sorted(src.glob("*.png")):
        if max_frame is not None and fp.stem.startswith("f") and fp.stem[1:].isdigit():
            if int(fp.stem[1:]) > max_frame:
                continue
        tp = dst / fp.name
        if not tp.exists() or tp.stat().st_size != fp.stat().st_size:
            shutil.copy2(fp, tp)


def main():
    ap = argparse.ArgumentParser(description="Stage standalone E6 A/B motion review assets & bundle.")
    ap.add_argument("--e2-dir", type=Path, required=True)
    ap.add_argument("--plate-dir", type=Path, required=True)
    ap.add_argument("--e3-dir", type=Path, required=True)
    ap.add_argument("--e4-dir", type=Path, required=True)
    ap.add_argument("--e5-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    e2_dir = args.e2_dir.resolve()
    plate_dir = args.plate_dir.resolve()
    e3_dir = args.e3_dir.resolve()
    e4_dir = args.e4_dir.resolve()
    e5_ex = args.e5_dir.resolve() / "exchange" / "worker_e5_v1"
    out_dir = args.out_dir.resolve()

    replay_dir = out_dir / "replay"
    ra_dir = out_dir / "layers" / "replay_assets"
    replay_dir.mkdir(parents=True, exist_ok=True)

    # 1. Read-only state gate + samples
    shutil.copy2(e2_dir / "replay" / "state_gate_e2.js", replay_dir / "state_gate_e2.js")
    shutil.copy2(e2_dir / "replay" / "e2_samples.json", replay_dir / "e2_samples.json")

    # 2. Static masks & plate
    st_dst = ra_dir / "static"
    st_dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(plate_dir / "plate.png", st_dst / "plate.png")
    shutil.copy2(plate_dir / "water.png", st_dst / "water.png")
    shutil.copy2(plate_dir / "receiver_deck.png", st_dst / "receiver_deck.png")
    shutil.copy2(plate_dir / "occlusion" / "static_shadow_mask.png", st_dst / "static_shadow_mask.png")
    shutil.copy2(e3_dir / "data" / "rg16_depth" / "static_rg16_id.png", st_dst / "static_rg16_id.png")

    # 3. Immutable E3 ship (f000..f092) + E3 painterly crate (f000..f136: f0..119 for Baseline A/Failure, f120..136 locked for BOTH!)
    sync_png_dir(e3_dir / "layers" / "foreground_e3" / "ship_f1_rgba", ra_dir / "e3" / "ship_f1_rgba", max_frame=92)
    sync_png_dir(e3_dir / "data" / "rg16_depth" / "ship", ra_dir / "e3" / "rg16_depth" / "ship", max_frame=92)
    sync_png_dir(e3_dir / "layers" / "foreground_e3" / "crate_painterly_rgba", ra_dir / "e3" / "crate_painterly_rgba", max_frame=136)
    sync_png_dir(e3_dir / "data" / "rg16_depth" / "crate", ra_dir / "e3" / "rg16_depth" / "crate", max_frame=136)

    # 4. Immutable E4 V2 water (f000..f239)
    sync_png_dir(e4_dir / "layers" / "e4_replay" / "water_V2_rgba", ra_dir / "e4" / "water_V2_rgba")

    # 5. Baseline A (E5 sculpted worker + old E2 motion + E5 deck shadow alpha, f000..f239)
    sync_png_dir(e5_ex / "worker_rgba", ra_dir / "e5_baseline_a" / "worker_rgba")
    sync_png_dir(e5_ex / "worker_rg16_id", ra_dir / "e5_baseline_a" / "worker_rg16_id")
    sync_png_dir(e5_ex / "deck_A_T3_alpha", ra_dir / "e5_baseline_a" / "deck_A_T3_alpha")

    # 6. Build compact JS bundle containing ROIs, asset frame mapping, events & motion summary
    e2_man = json.loads((e2_dir / "layers" / "layers_manifest.json").read_text(encoding="utf-8"))
    e5_man = json.loads((e5_ex / "worker_e5_manifest.json").read_text(encoding="utf-8"))
    e6_w_man = json.loads((out_dir / "data" / "worker_e6_f1_manifest.json").read_text(encoding="utf-8"))
    e6_c_man = json.loads((out_dir / "data" / "crate_e6_f1_manifest.json").read_text(encoding="utf-8"))
    motion_e6 = json.loads((out_dir / "data" / "motion_e6.json").read_text(encoding="utf-8"))
    samples = json.loads((replay_dir / "e2_samples.json").read_text(encoding="utf-8"))

    frames = []
    for f in range(240):
        fm2 = e2_man["frames"][str(f)]
        fm5 = e5_man["frames"][f"{f:03d}"]
        fm6w = e6_w_man["frames"][f"{f:03d}"]
        c_e6_roi = e6_c_man["frames"][f"{f:03d}"]["crateRoi"] if f <= 119 else fm2["crate"]["roi"]
        frames.append({
            "f": f,
            "t": round(f / 24.0, 4),
            "phaseE6": motion_e6["frames"][f]["phase"],
            "shipRoi": fm2["ship"]["roi"],
            "shipAssetF": fm2["ship"]["assetFrameIndex"],
            "crateRoiA": fm2["crate"]["roi"],
            "crateAssetFA": fm2["crate"]["assetFrameIndex"],
            "crateRoiB": c_e6_roi,
            "crateUseE6B": bool(f <= 119),
            "workerRoiA": fm5["workerRoi"],
            "workerRoiB": fm6w["workerRoi"],
        })

    bundle = {
        "schema": "starfire.e6_motion_replay_bundle.v1",
        "width": 1344,
        "height": 756,
        "fps": 24,
        "totalFrames": 240,
        "depthScaleM": 0.003,
        "depthEpsM": 0.008,
        "deckRoi": [595, 347, 477, 133],
        "waterRoi": [210, 320, 520, 420],
        "shadowFloorLin": [0.022, 0.017, 0.012],
        "landingFrame": 136,
        "releaseFrame": 120,
        "shortSegments": [
            {"id": "seg1", "label": "段1 f090–140 蓄力送箱", "f0": 90, "f1": 140},
            {"id": "seg2", "label": "段2 f138–177 转身空返", "f0": 138, "f1": 177},
            {"id": "seg3", "label": "段3 f220–239 末段收步", "f0": 220, "f1": 239},
            {"id": "full", "label": "完整 10 秒 (f000–239)", "f0": 0, "f1": 239},
        ],
        "samplesPayload": samples,
        "frames": frames,
    }
    out_js = replay_dir / "e6_replay_bundle.js"
    out_js.write_text("window.__E6_BUNDLE__ = " + json.dumps(bundle, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")

    total_assets_mb = sum(p.stat().st_size for p in ra_dir.rglob("*") if p.is_file()) / 1048576
    print(json.dumps({
        "bundleKB": round(out_js.stat().st_size / 1024, 1),
        "stagedUpstreamAssetsMB": round(total_assets_mb, 2),
        "e4WaterFrames": len(list((ra_dir / "e4" / "water_V2_rgba").glob("*.png"))),
        "baselineAWorkerFrames": len(list((ra_dir / "e5_baseline_a" / "worker_rgba").glob("*.png"))),
        "e6WorkerFrames": len(list((out_dir / "layers" / "worker_e6_f1_rgba").glob("*.png"))),
        "e6CratePreReleaseFrames": len(list((out_dir / "layers" / "crate_e6_f1_rgba").glob("*.png"))),
    }, indent=2), flush=True)


if __name__ == "__main__":
    main()
