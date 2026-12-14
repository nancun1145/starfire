#!/usr/bin/env python3
"""
exp_harbor_m2 / scripts / step3_stage_replay_and_build_page.py
Stages compact read-only runtime assets inside exp_harbor_m2/layers/replay_staged/
so exp_harbor_m2/replay/index.html runs 100% offline with zero external path traversal,
strictly separating newly rebaked M2 layers (layers/m2_lookback_dynamic/) from reused
upstream M1/E6 runtime layers (layers/replay_staged/), and generates replay/m2_replay_bundle.js.
"""
import argparse
import json
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

ALL_109_FRAMES = [0, 30] + list(range(60, 165)) + [204, 239]
LOADING_105_FRAMES = list(range(60, 165))
STILL4_FRAMES = [0, 30, 204, 239]
TRIAL7_FRAMES = [103, 111, 120, 123, 130, 136, 161]
SHIP_35_FRAMES = sorted(set(min(f, 92) for f in ALL_109_FRAMES))
CRATE_PRE_62_FRAMES = [f for f in ALL_109_FRAMES if f <= 119]
CRATE_POST_17_FRAMES = list(range(120, 137))


def copy_file(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def main():
    t0 = time.time()
    ap = argparse.ArgumentParser()
    ap.add_argument("--m1-dir", type=Path, required=True)
    ap.add_argument("--e6-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    m1_dir = args.m1_dir.resolve()
    e6_dir = args.e6_dir.resolve()
    out_dir = args.out_dir.resolve()

    m1_v1 = m1_dir / "exchange/lookback_m1_v1"
    m1_man = json.loads((m1_v1 / "meta/m1_dynamic_manifest.json").read_text(encoding="utf-8"))
    e6_bundle_txt = (e6_dir / "replay/e6_replay_bundle.js").read_text(encoding="utf-8")
    e6_bundle = json.loads(e6_bundle_txt.split("=", 1)[1].strip().rstrip(";"))
    e6_by_f = {int(fr["f"]): fr for fr in e6_bundle["frames"]}

    # Clean post-release crate parity test files (>=120) from m2_lookback_dynamic/crate_* so
    # layers/m2_lookback_dynamic/ contains STRICTLY the newly rebaked files (62 pre-release crates,
    # 109 workers, 109 deck shadows) with zero overlap with reused M1 post-release crates!
    m2_dyn = out_dir / "layers/m2_lookback_dynamic"
    for sub in ("crate_rgba", "crate_rg16"):
        for f in CRATE_POST_17_FRAMES:
            p = m2_dyn / sub / f"f{f:03d}.png"
            if p.exists():
                p.unlink()

    staged = out_dir / "layers/replay_staged"
    # 1. Reused M1 Lookback static inputs (replaceable config for future 03 bridge-pier updates!)
    for name in ("m1_plate.png", "static_rg16_id.png", "receiver_deck.png", "static_shadow_mask.png", "water.png"):
        copy_file(m1_v1 / "m1_static" / name, staged / "m1_static" / name)

    # 2. Reused M1 Lookback dynamic layers (ship 35f, water_V2 109f, verified-identical post-release crate 17f)
    for f in SHIP_35_FRAMES:
        copy_file(m1_v1 / f"m1_dynamic/ship_rgba/f{f:03d}.png", staged / f"m1_reused_dynamic/ship_rgba/f{f:03d}.png")
        copy_file(m1_v1 / f"m1_dynamic/ship_rg16/f{f:03d}.png", staged / f"m1_reused_dynamic/ship_rg16/f{f:03d}.png")
    for f in ALL_109_FRAMES:
        copy_file(m1_v1 / f"m1_dynamic/water_V2_rgba/f{f:03d}.png", staged / f"m1_reused_dynamic/water_V2_rgba/f{f:03d}.png")
    for f in CRATE_POST_17_FRAMES:
        copy_file(m1_v1 / f"m1_dynamic/crate_rgba/f{f:03d}.png", staged / f"m1_reused_dynamic/crate_post_rgba/f{f:03d}.png")
        copy_file(m1_v1 / f"m1_dynamic/crate_rg16/f{f:03d}.png", staged / f"m1_reused_dynamic/crate_post_rg16/f{f:03d}.png")

    # 3. Optional 7-keyframe M1 old-motion (E2) comparison layers for in-browser Lookback A/B inspection
    for f in TRIAL7_FRAMES:
        copy_file(m1_v1 / f"m1_dynamic/worker_rgba/f{f:03d}.png", staged / f"m1_old_compare_7kf/worker_rgba/f{f:03d}.png")
        copy_file(m1_v1 / f"m1_dynamic/worker_rg16/f{f:03d}.png", staged / f"m1_old_compare_7kf/worker_rg16/f{f:03d}.png")
        copy_file(m1_v1 / f"m1_dynamic/deck_A_T3_alpha/f{f:03d}.png", staged / f"m1_old_compare_7kf/deck_A_T3_alpha/f{f:03d}.png")
        caf = min(f, 136)
        copy_file(m1_v1 / f"m1_dynamic/crate_rgba/f{caf:03d}.png", staged / f"m1_old_compare_7kf/crate_rgba/f{caf:03d}.png")
        copy_file(m1_v1 / f"m1_dynamic/crate_rg16/f{caf:03d}.png", staged / f"m1_old_compare_7kf/crate_rg16/f{caf:03d}.png")

    # 4. Reused E6 Work-Cam (Cam_E0_Work) static + 109f dynamic runtime layers
    for name in ("plate.png", "static_rg16_id.png", "receiver_deck.png", "static_shadow_mask.png", "water.png"):
        copy_file(e6_dir / "layers/replay_assets/static" / name, staged / "work_e6_static" / name)
    for f in SHIP_35_FRAMES:
        copy_file(e6_dir / f"layers/replay_assets/e3/ship_f1_rgba/f{f:03d}.png", staged / f"work_e6_dynamic/ship_rgba/f{f:03d}.png")
        copy_file(e6_dir / f"layers/replay_assets/e3/rg16_depth/ship/f{f:03d}.png", staged / f"work_e6_dynamic/ship_rg16/f{f:03d}.png")
    for f in ALL_109_FRAMES:
        copy_file(e6_dir / f"layers/replay_assets/e4/water_V2_rgba/f{f:03d}.png", staged / f"work_e6_dynamic/water_V2_rgba/f{f:03d}.png")
        copy_file(e6_dir / f"layers/worker_e6_f1_rgba/f{f:03d}.png", staged / f"work_e6_dynamic/worker_rgba/f{f:03d}.png")
        copy_file(e6_dir / f"layers/worker_e6_f1_rg16_id/f{f:03d}.png", staged / f"work_e6_dynamic/worker_rg16/f{f:03d}.png")
        copy_file(e6_dir / f"layers/deck_A_T3_alpha_e6/f{f:03d}.png", staged / f"work_e6_dynamic/deck_A_T3_alpha/f{f:03d}.png")
    for f in CRATE_PRE_62_FRAMES:
        copy_file(e6_dir / f"layers/crate_e6_f1_rgba/f{f:03d}.png", staged / f"work_e6_dynamic/crate_pre_rgba/f{f:03d}.png")
        copy_file(e6_dir / f"layers/crate_e6_f1_rg16_id/f{f:03d}.png", staged / f"work_e6_dynamic/crate_pre_rg16/f{f:03d}.png")
    for f in CRATE_POST_17_FRAMES:
        copy_file(e6_dir / f"layers/replay_assets/e3/crate_painterly_rgba/f{f:03d}.png", staged / f"work_e6_dynamic/crate_post_rgba/f{f:03d}.png")
        copy_file(e6_dir / f"layers/replay_assets/e3/rg16_depth/crate/f{f:03d}.png", staged / f"work_e6_dynamic/crate_post_rg16/f{f:03d}.png")

    # 5. Copy read-only state gate & sample definitions from E6
    replay_dir = out_dir / "replay"
    replay_dir.mkdir(parents=True, exist_ok=True)
    copy_file(e6_dir / "replay/state_gate_e2.js", replay_dir / "state_gate_e2.js")
    copy_file(e6_dir / "replay/e2_samples.json", replay_dir / "e2_samples.json")

    # 6. Build replay/m2_replay_bundle.js (with clean configurable staticInputs & 109f metadata!)
    frames_meta = {}
    for f in ALL_109_FRAMES:
        e6f = e6_by_f[f]
        saf = min(f, 92)
        caf = min(f, 136)
        frames_meta[str(f)] = {
            "f": f,
            "t": round(f / 24.0, 4),
            "phase": e6f.get("phaseE6", "carry"),
            "cratePhase": "held" if f <= 119 else ("free_flight" if f < 136 else "settled_on_T7"),
            "shipAssetF": saf,
            "crateAssetF": caf,
            "crateIsPreRelease": f <= 119,
            "hasM1OldCompare": f in TRIAL7_FRAMES,
            "workRois": {
                "ship": e6f["shipRoi"],
                "worker": e6f["workerRoiB"],
                "crate": e6f["crateRoiB"],
                "deck": e6_bundle["deckRoi"],
                "water": e6_bundle["waterRoi"],
            },
        }

    bundle = {
        "schema": "starfire.m2_dual_motion_replay_bundle.v1",
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "width": 1344,
        "height": 756,
        "fps": 24,
        "depthStepM": 0.003,
        "zTolM": 0.008,
        "releaseFrame": 120,
        "landingFrame": 136,
        "loadingSegment": [60, 164],
        "sampledStills": STILL4_FRAMES,
        "allFrames": ALL_109_FRAMES,
        "trial7Frames": TRIAL7_FRAMES,
        "motionSource": {
            "provider": "exp_harbor_e6/exchange/motion_e6_v1",
            "commit": "221eaa2eb2c922604f6b8ea26715df07c496b0e1",
            "actionWorker": "E6_WorkerAction",
            "actionCrate": "E6_CrateAction",
        },
        # Static inputs are strictly configurable paths (replaceable when Starfire 03 delivers updated bridge/static packs!)
        "staticInputs": {
            "Cam_E0_Work": {
                "plate": "../layers/replay_staged/work_e6_static/plate.png",
                "staticRg16": "../layers/replay_staged/work_e6_static/static_rg16_id.png",
                "receiverDeck": "../layers/replay_staged/work_e6_static/receiver_deck.png",
                "staticShadowMask": "../layers/replay_staged/work_e6_static/static_shadow_mask.png",
                "waterMask": "../layers/replay_staged/work_e6_static/water.png",
                "deckMode": "e6_floor",
                "shadowFloorLin": e6_bundle["shadowFloorLin"],
                "neighbor8": True,
                "upstreamNote": "plate_v1 (a042c28a); omits rear 3-arch bridge piers (owned by Starfire 03).",
            },
            "Cam_M1_Lookback": {
                "plate": "../layers/replay_staged/m1_static/m1_plate.png",
                "staticRg16": "../layers/replay_staged/m1_static/static_rg16_id.png",
                "receiverDeck": "../layers/replay_staged/m1_static/receiver_deck.png",
                "staticShadowMask": "../layers/replay_staged/m1_static/static_shadow_mask.png",
                "waterMask": "../layers/replay_staged/m1_static/water.png",
                "deckMode": "m1_tint",
                "deckTintLin": [0.30, 0.36, 0.42],
                "neighbor8": False,
                "upstreamNote": "lookback_m1_v1 (c3b2e9cf), camera [-36.5, 75.5, 14.8], yaw=-26.0deg, pitch_down=7.6deg.",
            },
        },
        "lookbackRois": m1_man["roisTopLeftXYWH"],
        "dynamicPaths": {
            "Cam_E0_Work": {
                "shipRgba": "../layers/replay_staged/work_e6_dynamic/ship_rgba/f{f}.png",
                "shipRg16": "../layers/replay_staged/work_e6_dynamic/ship_rg16/f{f}.png",
                "waterRgba": "../layers/replay_staged/work_e6_dynamic/water_V2_rgba/f{f}.png",
                "workerRgba": "../layers/replay_staged/work_e6_dynamic/worker_rgba/f{f}.png",
                "workerRg16": "../layers/replay_staged/work_e6_dynamic/worker_rg16/f{f}.png",
                "cratePreRgba": "../layers/replay_staged/work_e6_dynamic/crate_pre_rgba/f{f}.png",
                "cratePreRg16": "../layers/replay_staged/work_e6_dynamic/crate_pre_rg16/f{f}.png",
                "cratePostRgba": "../layers/replay_staged/work_e6_dynamic/crate_post_rgba/f{f}.png",
                "cratePostRg16": "../layers/replay_staged/work_e6_dynamic/crate_post_rg16/f{f}.png",
                "deckAlpha": "../layers/replay_staged/work_e6_dynamic/deck_A_T3_alpha/f{f}.png",
            },
            "Cam_M1_Lookback": {
                "shipRgba": "../layers/replay_staged/m1_reused_dynamic/ship_rgba/f{f}.png",
                "shipRg16": "../layers/replay_staged/m1_reused_dynamic/ship_rg16/f{f}.png",
                "waterRgba": "../layers/replay_staged/m1_reused_dynamic/water_V2_rgba/f{f}.png",
                "workerRgba": "../layers/m2_lookback_dynamic/worker_rgba/f{f}.png",
                "workerRg16": "../layers/m2_lookback_dynamic/worker_rg16/f{f}.png",
                "cratePreRgba": "../layers/m2_lookback_dynamic/crate_rgba/f{f}.png",
                "cratePreRg16": "../layers/m2_lookback_dynamic/crate_rg16/f{f}.png",
                "cratePostRgba": "../layers/replay_staged/m1_reused_dynamic/crate_post_rgba/f{f}.png",
                "cratePostRg16": "../layers/replay_staged/m1_reused_dynamic/crate_post_rg16/f{f}.png",
                "deckAlpha": "../layers/m2_lookback_dynamic/deck_A_T3_alpha/f{f}.png",
                "oldCompareWorkerRgba": "../layers/replay_staged/m1_old_compare_7kf/worker_rgba/f{f}.png",
                "oldCompareWorkerRg16": "../layers/replay_staged/m1_old_compare_7kf/worker_rg16/f{f}.png",
                "oldCompareCrateRgba": "../layers/replay_staged/m1_old_compare_7kf/crate_rgba/f{f}.png",
                "oldCompareCrateRg16": "../layers/replay_staged/m1_old_compare_7kf/crate_rg16/f{f}.png",
                "oldCompareDeckAlpha": "../layers/replay_staged/m1_old_compare_7kf/deck_A_T3_alpha/f{f}.png",
            },
        },
        "movies": [
            {"id": "roundtrip_1080p", "label": "往返切镜无标记 1080p (f060–164, 切镜 f116/f138)", "url": "../movies/m2_dual_roundtrip_cut_1080p_unmarked.mp4"},
            {"id": "roundtrip_720p", "label": "往返切镜无标记 720p (f060–164, 切镜 f116/f138)", "url": "../movies/m2_dual_roundtrip_cut_720p_unmarked.mp4"},
            {"id": "lookback_m2_1080p", "label": "M2 新动作回望无标记 1080p (f060–164)", "url": "../movies/m2_lookback_e6_1080p_unmarked.mp4"},
            {"id": "lookback_m2_720p", "label": "M2 新动作回望无标记 720p (f060–164)", "url": "../movies/m2_lookback_e6_720p_unmarked.mp4"},
            {"id": "work_e6_1080p", "label": "E6 作业镜 B 无标记 1080p (f060–164)", "url": "../movies/m2_work_e6_1080p_unmarked.mp4"},
            {"id": "lookback_m1_old_1080p", "label": "M1 旧动作(E2)回望对照 1080p (f060–164)", "url": "../movies/m1_lookback_old_e2_1080p_unmarked.mp4"},
        ],
        "samplesPayload": e6_bundle.get("samplesPayload", {}),
        "frames": frames_meta,
    }
    js_p = replay_dir / "m2_replay_bundle.js"
    js_p.write_text("window.__M2_BUNDLE__ = " + json.dumps(bundle, separators=(",", ":"), ensure_ascii=False) + ";\n", encoding="utf-8")

    # Compute exact staged & rebaked byte totals for quick inspection
    def dir_bytes(p: Path) -> int:
        return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.exists() else 0

    summary = {
        "status": "OK",
        "elapsed_s": round(time.time() - t0, 2),
        "m2_lookback_rebaked_bytes": dir_bytes(m2_dyn),
        "m1_reused_static_bytes": dir_bytes(staged / "m1_static"),
        "m1_reused_dynamic_bytes": dir_bytes(staged / "m1_reused_dynamic"),
        "m1_old_compare_7kf_bytes": dir_bytes(staged / "m1_old_compare_7kf"),
        "work_e6_staged_bytes": dir_bytes(staged / "work_e6_static") + dir_bytes(staged / "work_e6_dynamic"),
        "bundle_js_bytes": js_p.stat().st_size,
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
