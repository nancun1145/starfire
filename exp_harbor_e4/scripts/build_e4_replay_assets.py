#!/opt/pyenv/shims/python3
"""
Starfire Experiment E4 — Build Self-Contained Offline Replay Bundle & Runtime Download Budget:
  - Copies minimal locked upstream E3/plate_v1 static, deck_A_T3, foreground_e3 & rg16_depth subsets
    into exp_harbor_e4/layers/e4_replay/upstream_e3/ so exp_harbor_e4/ opens 100% standalone
    directly from the delivered folder or unzipped archive!
  - Copies hardened read-only state_gate_e2.js & e2_samples.json into exp_harbor_e4/replay/.
  - Generates exp_harbor_e4/replay/e4_replay_bundle.js (zero hardcoded host paths).
  - Measures EXACT real on-disk byte counts separating:
      (1) 原始制作量 (raw Blender 3D passes + intermediate eval + review clips/boards)
      (2) 游戏运行时新增下载量 (1 single standalone straight-alpha RGBA water-contact layer:
          93 unique approach poses f000..092 + 1 docked f092 pose, measured in lossless PNG AND WebP!)
"""
import argparse
import json
import shutil
import tempfile
from pathlib import Path

from PIL import Image


def dir_bytes(p: Path) -> int:
    if not p.exists():
        return 0
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def main():
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="Build self-contained E4 replay assets, bundle JS & download budget.")
    parser.add_argument("--e2-dir", type=Path, required=True)
    parser.add_argument("--plate-dir", type=Path, required=True)
    parser.add_argument("--e3-dir", type=Path, default=repo_root / "exp_harbor_e3")
    parser.add_argument("--out-dir", type=Path, default=repo_root / "exp_harbor_e4")
    parser.add_argument("--winner", choices=["V1", "V2", "V3_wake"], default="V2")
    args = parser.parse_args()

    e2_dir = args.e2_dir.resolve()
    plate_dir = args.plate_dir.resolve()
    e3_dir = args.e3_dir.resolve()
    out_dir = args.out_dir.resolve()

    replay_dir = out_dir / "replay"
    up_dir = out_dir / "layers" / "e4_replay" / "upstream_e3"
    replay_dir.mkdir(parents=True, exist_ok=True)

    # 1. Read-only state gate + samples
    shutil.copy2(e2_dir / "replay" / "state_gate_e2.js", replay_dir / "state_gate_e2.js")
    shutil.copy2(e2_dir / "replay" / "e2_samples.json", replay_dir / "e2_samples.json")

    # 2. Self-contained minimal upstream E3 + plate_v1 subset (never touches upstream!)
    st_dst = up_dir / "static"
    st_dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(plate_dir / "plate.png", st_dst / "plate.png")
    shutil.copy2(plate_dir / "water.png", st_dst / "water.png")
    shutil.copy2(plate_dir / "receiver_deck.png", st_dst / "receiver_deck.png")
    shutil.copy2(e3_dir / "data" / "rg16_depth" / "static_rg16_id.png", st_dst / "static_rg16_id.png")

    def sync_dir(src: Path, dst: Path):
        dst.mkdir(parents=True, exist_ok=True)
        for fp in sorted(src.glob("*.png")):
            tp = dst / fp.name
            if not tp.exists() or tp.stat().st_size != fp.stat().st_size:
                shutil.copy2(fp, tp)

    sync_dir(e3_dir / "layers" / "e3_replay" / "deck_A_T3", up_dir / "deck_A_T3")
    sync_dir(e3_dir / "layers" / "foreground_e3" / "ship_f1_rgba", up_dir / "foreground_e3" / "ship_f1_rgba")
    sync_dir(e3_dir / "layers" / "foreground_e3" / "worker_draped_rgba", up_dir / "foreground_e3" / "worker_draped_rgba")
    sync_dir(e3_dir / "layers" / "foreground_e3" / "crate_painterly_rgba", up_dir / "foreground_e3" / "crate_painterly_rgba")
    sync_dir(e3_dir / "data" / "rg16_depth" / "ship", up_dir / "rg16_depth" / "ship")
    sync_dir(e3_dir / "data" / "rg16_depth" / "worker", up_dir / "rg16_depth" / "worker")
    sync_dir(e3_dir / "data" / "rg16_depth" / "crate", up_dir / "rg16_depth" / "crate")

    # 3. Build compact e4_replay_bundle.js
    manifest = json.loads((e2_dir / "layers" / "layers_manifest.json").read_text(encoding="utf-8"))
    motion_e2 = json.loads((e2_dir / "motion_e2.json").read_text(encoding="utf-8"))
    samples = json.loads((replay_dir / "e2_samples.json").read_text(encoding="utf-8"))
    step0 = json.loads((out_dir / "qa" / "step0_upstream_water_audit.json").read_text(encoding="utf-8"))
    r0_meta = json.loads((e3_dir / "qa" / "step4_differential_r0_r1_meta.json").read_text(encoding="utf-8"))
    full_qa = json.loads((out_dir / "qa" / "e4_full10s_eval_qa.json").read_text(encoding="utf-8"))

    stats_by_f = {r["frame"]: r for r in full_qa["perFrameStats"]}
    compact_frames = []
    for f in range(240):
        fm = manifest["frames"][str(f)]
        mfr = motion_e2["frames"][f]
        st = stats_by_f[f]
        compact_frames.append({
            "f": f,
            "t": round(f / 24.0, 4),
            "shipSpeedMS": round(float(step0["shipSpeedProfileMS"][f]), 4),
            "docked": bool(mfr["shipPose"]["docked"]),
            "wakeAmp": st["wakeAmp"],
            "cratePhase": mfr["cratePose"]["phase"],
            "shipRoi": fm["ship"]["roi"],
            "shipAssetF": fm["ship"]["assetFrameIndex"],
            "workerRoi": fm["worker"]["roi"],
            "crateRoi": fm["crate"]["roi"],
            "crateAssetF": fm["crate"]["assetFrameIndex"],
        })

    bundle = {
        "schema": "starfire.e4_replay_bundle.v1",
        "renderMode": "PRE_BAKED_LINEAR_DEPTH_SINGLE_WATER_RGBA",
        "width": 1344,
        "height": 756,
        "fps": 24,
        "totalFrames": 240,
        "depthScaleM": 0.003,
        "deckRoi": r0_meta["deckRoiTopLeftXYWH"],
        "waterRoi": full_qa["waterRoiTopLeftXYWH"],
        "selectedWinner": args.winner,
        "e5IntegrationContract": {
            "e4Domain": "plate_v1/water.png (791,615 px)",
            "e5DeckDomain": "plate_v1/receiver_deck.png (24,001 px)",
            "domainOverlapPx": 0,
            "supportedStates": ["E3", "E4_ONLY", "E5_ONLY", "E4_E5"],
            "e5Received": False,
        },
        "samplesPayload": samples,
        "frames": compact_frames,
    }
    out_js = replay_dir / "e4_replay_bundle.js"
    out_js.write_text("window.__E4_BUNDLE__ = " + json.dumps(bundle, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")

    # 4. Measure EXACT raw production size vs extra game runtime download size!
    win_rgba_dir = out_dir / "layers" / "e4_replay" / f"water_{args.winner}_rgba"
    win_240_png_bytes = dir_bytes(win_rgba_dir)
    win_93_unique_png_bytes = sum((win_rgba_dir / f"f{f:03d}.png").stat().st_size for f in range(93))
    win_1_docked_png_bytes = (win_rgba_dir / "f092.png").stat().st_size

    # Measure REAL WebP (lossy q=88 alpha_q=95 + lossless) sizes on the 93 unique poses (never guessed!)
    webp_lossy_93_bytes = 0
    webp_lossless_93_bytes = 0
    webp_lossy_1_docked_bytes = 0
    with tempfile.TemporaryDirectory(prefix="e4_webp_bench_") as tmp_s:
        tmp = Path(tmp_s)
        for f in range(93):
            im = Image.open(win_rgba_dir / f"f{f:03d}.png").convert("RGBA")
            p_ly = tmp / f"ly_{f:03d}.webp"
            p_ll = tmp / f"ll_{f:03d}.webp"
            im.save(p_ly, format="WEBP", quality=88, method=4)
            im.save(p_ll, format="WEBP", lossless=True, method=4)
            sz_ly = p_ly.stat().st_size
            webp_lossy_93_bytes += sz_ly
            webp_lossless_93_bytes += p_ll.stat().st_size
            if f == 92:
                webp_lossy_1_docked_bytes = sz_ly

    budget = {
        "schema": "starfire.e4_runtime_download_budget.v1",
        "selectedWinner": args.winner,
        "addedRuntimeLayerCount": 1,
        "addedRuntimeLayerFormat": "Straight-Alpha RGBA8 ROI [210,320,520,420], Linear Rec.709 over plate.png inside water.png",
        "rawProductionStorageBytes": {
            "rawBlender3DPasses_93poses_4passes": dir_bytes(out_dir / "layers" / "raw_water_passes"),
            "staticWaterCache": dir_bytes(out_dir / "data" / "static_water_cache"),
            "all4VariantReplayRgba_240f_each": sum(
                dir_bytes(out_dir / "layers" / "e4_replay" / f"water_{v}_rgba")
                for v in ("V1", "V2", "V2_ao_only", "V3_wake")
            ),
            "keyframesCompare_50png": dir_bytes(out_dir / "layers" / "e4_replay" / "keyframes_compare"),
            "selfContainedUpstreamE3Copies": dir_bytes(up_dir),
            "unmarkedMoviesAll": dir_bytes(out_dir / "movies"),
            "qaBoardsAndFailures": dir_bytes(out_dir / "qa"),
        },
        "extraGameRuntimeDownloadBytes": {
            "full240Frames_LosslessPNG": win_240_png_bytes,
            "dedup93ApproachPoses_LosslessPNG": win_93_unique_png_bytes,
            "dedup93ApproachPoses_WebPLossless": webp_lossless_93_bytes,
            "dedup93ApproachPoses_WebPQ88": webp_lossy_93_bytes,
            "dockedStaticPosePlusShaderRipple_1frame_PNG": win_1_docked_png_bytes,
            "dockedStaticPosePlusShaderRipple_1frame_WebPQ88": webp_lossy_1_docked_bytes,
            "note": "Ship moves only f000..f092 (93 unique poses); f092..f239 berthed frames reuse f092 + lightweight shader micro-ripple.",
        },
        "externalDependenciesWhenOpenedFromDeliveryDir": {
            "standaloneFromExpHarborE4": True,
            "requiredRuntimeExternalFiles": [],
            "offlineRegenerationUpstreamInputs": [
                "exp_harbor_e2 (9dfab1551e51749aeabc5e1f9d73c162f7ff27f9, e2_v1)",
                "exp_harbor_work_art (a042c28a0f746ebb1b6ecced053f133c31269795, plate_v1)",
                "exp_harbor_e3 (9901620953a02327b86d47400652cd495a568bad, harbor_final_v1)",
            ],
        },
    }
    (out_dir / "qa" / "runtime_download_budget.json").write_text(
        json.dumps(budget, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({
        "bundleKB": round(out_js.stat().st_size / 1024, 1),
        "rawPassesMB": round(budget["rawProductionStorageBytes"]["rawBlender3DPasses_93poses_4passes"] / 1048576, 2),
        "runtime93PosesPNG_MB": round(win_93_unique_png_bytes / 1048576, 2),
        "runtime93PosesWebPQ88_MB": round(webp_lossy_93_bytes / 1048576, 2),
        "docked1FrameWebPQ88_KB": round(webp_lossy_1_docked_bytes / 1024, 1),
    }, indent=2), flush=True)


if __name__ == "__main__":
    main()
