#!/usr/bin/env python3
"""
exp_harbor_m3 / scripts / step2_stage_m3_replay_and_provenance.py
Stages ONLY the minimal runtime layered PNGs required for the 109 M3 frames
(f060..f164 continuous 105f + 4 stills f000,f030,f204,f239) into exp_harbor_m3/layers/runtime/
without copying full upstream directory trees (no .blend, no unused frames, no upstream qa/movies).
Also generates:
  - data/m3_asset_provenance.json (every staged runtime group mapped to exact upstream commit,
    relative path, file count, total bytes, and combined SHA-256)
  - replay/m3_replay_bundle.js (full 109f dual-camera manifest + optional fallback plate_v1 toggle)
"""
import argparse
import hashlib
import json
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

ALL_109_FRAMES = [0, 30] + list(range(60, 165)) + [204, 239]
LOADING_105_FRAMES = list(range(60, 165))
STILL4_FRAMES = [0, 30, 204, 239]
KEY5_FRAMES = [111, 120, 130, 136, 161]
SHIP_35_FRAMES = sorted(set(min(f, 92) for f in ALL_109_FRAMES))
CRATE_PRE_62_FRAMES = [f for f in ALL_109_FRAMES if f <= 119]
CRATE_POST_17_FRAMES = list(range(120, 137))


def copy_file(src: Path, dst: Path) -> tuple[int, str]:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    b = dst.read_bytes()
    return len(b), hashlib.sha256(b).hexdigest()


def stage_group(items: list[tuple[Path, Path]], upstream_commit: str, upstream_repo_rel: str, purpose: str) -> dict:
    total_b = 0
    h = hashlib.sha256()
    for src, dst in items:
        sz, fsha = copy_file(src, dst)
        total_b += sz
        h.update(dst.name.encode("utf-8"))
        h.update(b":")
        h.update(fsha.encode("ascii"))
    return {
        "upstream_commit": upstream_commit,
        "upstream_path": upstream_repo_rel,
        "file_count": len(items),
        "total_bytes": total_b,
        "total_mib": round(total_b / (1024 * 1024), 3),
        "combined_sha256": h.hexdigest(),
        "purpose": purpose,
    }


def main():
    t0 = time.time()
    ap = argparse.ArgumentParser()
    ap.add_argument("--m2-dir", type=Path, required=True)
    ap.add_argument("--m1b-dir", type=Path, required=True)
    ap.add_argument("--m1-dir", type=Path, required=True)
    ap.add_argument("--e6-dir", type=Path, required=True)
    ap.add_argument("--plate-v1-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    m2_dir = args.m2_dir.resolve()
    m1b_dir = args.m1b_dir.resolve()
    m1_dir = args.m1_dir.resolve()
    e6_dir = args.e6_dir.resolve()
    plate_v1 = args.plate_v1_dir.resolve()
    out_dir = args.out_dir.resolve()

    m1b_st = m1b_dir / "exchange/work_bridge_m1b_v1/static"
    m1_v1 = m1_dir / "exchange/lookback_m1_v1"
    m2_v1 = m2_dir / "exchange/dual_motion_m2_v1"
    m1_man = json.loads((m1_v1 / "meta/m1_dynamic_manifest.json").read_text(encoding="utf-8"))
    e6_bundle = json.loads((e6_dir / "replay/e6_replay_bundle.js").read_text(encoding="utf-8").split("=", 1)[1].strip().rstrip(";"))
    e6_by_f = {int(fr["f"]): fr for fr in e6_bundle["frames"]}

    rt = out_dir / "layers/runtime"
    if rt.exists():
        shutil.rmtree(rt)

    prov = {}

    # 1. Work camera static (M1b repaired bridge + unchanged plate_v1 receiver_deck + optional fallback orig_plate)
    prov["work_static_m1b"] = stage_group(
        [
            (m1b_st / "work_bridge_plate.png", rt / "work_static/work_bridge_plate.png"),
            (m1b_st / "static_rg16_id.png", rt / "work_static/static_rg16_id.png"),
            (m1b_st / "static_shadow_mask.png", rt / "work_static/static_shadow_mask.png"),
            (m1b_st / "water.png", rt / "work_static/water.png"),
        ],
        "58be51168c2d30f4ef295117f5536641922d4895",
        "exp_harbor_m1b/exchange/work_bridge_m1b_v1/static/",
        "Cam_E0_Work M1b bridge-repaired clean plate, hybrid depth/ID, shadow mask & pier-clipped water mask",
    )
    prov["work_static_receiver_deck_plate_v1"] = stage_group(
        [(plate_v1 / "receiver_deck.png", rt / "work_static/receiver_deck.png")],
        "a042c28a0f746ebb1b6ecced053f133c31269795",
        "exp_harbor_work_art/exchange/plate_v1/receiver_deck.png",
        "Cam_E0_Work unchanged deck shadow receiver mask",
    )
    prov["work_static_fallback_orig_plate_v1"] = stage_group(
        [(plate_v1 / "plate.png", rt / "work_static/fallback_orig_plate.png")],
        "a042c28a0f746ebb1b6ecced053f133c31269795",
        "exp_harbor_work_art/exchange/plate_v1/plate.png",
        "Optional old open-water fallback plate (not loaded during normal M3 runtime unless user toggles fallback)",
    )

    # 2. Work camera dynamic (E6 B minimal 109f)
    prov["work_dyn_ship_35f"] = stage_group(
        [(e6_dir / f"layers/replay_assets/e3/ship_f1_rgba/f{f:03d}.png", rt / f"work_dynamic/ship_rgba/f{f:03d}.png") for f in SHIP_35_FRAMES]
        + [(e6_dir / f"layers/replay_assets/e3/rg16_depth/ship/f{f:03d}.png", rt / f"work_dynamic/ship_rg16/f{f:03d}.png") for f in SHIP_35_FRAMES],
        "221eaa2eb2c922604f6b8ea26715df07c496b0e1",
        "exp_harbor_e6/layers/replay_assets/e3/{ship_f1_rgba,rg16_depth/ship}",
        "Cam_E0_Work E3 F1 ship 35 unique poses (via E6)",
    )
    prov["work_dyn_water_v2_109f"] = stage_group(
        [(e6_dir / f"layers/replay_assets/e4/water_V2_rgba/f{f:03d}.png", rt / f"work_dynamic/water_V2_rgba/f{f:03d}.png") for f in ALL_109_FRAMES],
        "221eaa2eb2c922604f6b8ea26715df07c496b0e1",
        "exp_harbor_e6/layers/replay_assets/e4/water_V2_rgba",
        "Cam_E0_Work E4 V2 waterline/reflection contact layer 109f (clipped by M1b water.png)",
    )
    prov["work_dyn_worker_e6_109f"] = stage_group(
        [(e6_dir / f"layers/worker_e6_f1_rgba/f{f:03d}.png", rt / f"work_dynamic/worker_rgba/f{f:03d}.png") for f in ALL_109_FRAMES]
        + [(e6_dir / f"layers/worker_e6_f1_rg16_id/f{f:03d}.png", rt / f"work_dynamic/worker_rg16/f{f:03d}.png") for f in ALL_109_FRAMES],
        "221eaa2eb2c922604f6b8ea26715df07c496b0e1",
        "exp_harbor_e6/layers/worker_e6_f1_{rgba,rg16_id}",
        "Cam_E0_Work E6 B 26-bone E5 worker 109f",
    )
    prov["work_dyn_crate_pre_e6_62f"] = stage_group(
        [(e6_dir / f"layers/crate_e6_f1_rgba/f{f:03d}.png", rt / f"work_dynamic/crate_pre_rgba/f{f:03d}.png") for f in CRATE_PRE_62_FRAMES]
        + [(e6_dir / f"layers/crate_e6_f1_rg16_id/f{f:03d}.png", rt / f"work_dynamic/crate_pre_rg16/f{f:03d}.png") for f in CRATE_PRE_62_FRAMES],
        "221eaa2eb2c922604f6b8ea26715df07c496b0e1",
        "exp_harbor_e6/layers/crate_e6_f1_{rgba,rg16_id}",
        "Cam_E0_Work E6 B pre-release crate 62 poses (f000,f030,f060..f119)",
    )
    prov["work_dyn_crate_post_e3_17f"] = stage_group(
        [(e6_dir / f"layers/replay_assets/e3/crate_painterly_rgba/f{f:03d}.png", rt / f"work_dynamic/crate_post_rgba/f{f:03d}.png") for f in CRATE_POST_17_FRAMES]
        + [(e6_dir / f"layers/replay_assets/e3/rg16_depth/crate/f{f:03d}.png", rt / f"work_dynamic/crate_post_rg16/f{f:03d}.png") for f in CRATE_POST_17_FRAMES],
        "221eaa2eb2c922604f6b8ea26715df07c496b0e1",
        "exp_harbor_e6/layers/replay_assets/e3/{crate_painterly_rgba,rg16_depth/crate}",
        "Cam_E0_Work locked post-release crate 17 poses (f120..f136)",
    )
    prov["work_dyn_deck_t3_e6_109f"] = stage_group(
        [(e6_dir / f"layers/deck_A_T3_alpha_e6/f{f:03d}.png", rt / f"work_dynamic/deck_A_T3_alpha/f{f:03d}.png") for f in ALL_109_FRAMES],
        "221eaa2eb2c922604f6b8ea26715df07c496b0e1",
        "exp_harbor_e6/layers/deck_A_T3_alpha_e6",
        "Cam_E0_Work single-pass union E6 T3 deck shadow alpha 109f",
    )

    # 3. Lookback camera static (M1)
    prov["lookback_static_m1"] = stage_group(
        [(m1_v1 / f"m1_static/{n}", rt / f"lookback_static/{n}") for n in ("m1_plate.png", "static_rg16_id.png", "receiver_deck.png", "static_shadow_mask.png", "water.png")],
        "c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431",
        "exp_harbor_m1/exchange/lookback_m1_v1/m1_static/",
        "Cam_M1_Lookback clean plate, static depth/ID, deck/shadow/water masks",
    )

    # 4. Lookback camera dynamic (M1 reused ship/water/post-crate + M2 E6 worker/pre-crate/deck)
    prov["lookback_dyn_ship_m1_35f"] = stage_group(
        [(m1_v1 / f"m1_dynamic/ship_rgba/f{f:03d}.png", rt / f"lookback_dynamic/ship_rgba/f{f:03d}.png") for f in SHIP_35_FRAMES]
        + [(m1_v1 / f"m1_dynamic/ship_rg16/f{f:03d}.png", rt / f"lookback_dynamic/ship_rg16/f{f:03d}.png") for f in SHIP_35_FRAMES],
        "c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431",
        "exp_harbor_m1/exchange/lookback_m1_v1/m1_dynamic/ship_{rgba,rg16}",
        "Cam_M1_Lookback reused F1 ship 35 unique poses",
    )
    prov["lookback_dyn_water_v2_m1_109f"] = stage_group(
        [(m1_v1 / f"m1_dynamic/water_V2_rgba/f{f:03d}.png", rt / f"lookback_dynamic/water_V2_rgba/f{f:03d}.png") for f in ALL_109_FRAMES],
        "c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431",
        "exp_harbor_m1/exchange/lookback_m1_v1/m1_dynamic/water_V2_rgba",
        "Cam_M1_Lookback reused E4 V2 water reflection/contact layer 109f",
    )
    prov["lookback_dyn_crate_post_m1_17f"] = stage_group(
        [(m1_v1 / f"m1_dynamic/crate_rgba/f{f:03d}.png", rt / f"lookback_dynamic/crate_post_rgba/f{f:03d}.png") for f in CRATE_POST_17_FRAMES]
        + [(m1_v1 / f"m1_dynamic/crate_rg16/f{f:03d}.png", rt / f"lookback_dynamic/crate_post_rg16/f{f:03d}.png") for f in CRATE_POST_17_FRAMES],
        "c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431",
        "exp_harbor_m1/exchange/lookback_m1_v1/m1_dynamic/crate_{rgba,rg16} (f120..f136)",
        "Cam_M1_Lookback verified 0-diff reused post-release crate 17 poses",
    )
    prov["lookback_dyn_worker_m2_109f"] = stage_group(
        [(m2_v1 / f"m2_lookback_dynamic/worker_rgba/f{f:03d}.png", rt / f"lookback_dynamic/worker_rgba/f{f:03d}.png") for f in ALL_109_FRAMES]
        + [(m2_v1 / f"m2_lookback_dynamic/worker_rg16/f{f:03d}.png", rt / f"lookback_dynamic/worker_rg16/f{f:03d}.png") for f in ALL_109_FRAMES],
        "557fe282e9ff2b288d44a83672796771fbd82d71",
        "exp_harbor_m2/exchange/dual_motion_m2_v1/m2_lookback_dynamic/worker_{rgba,rg16}",
        "Cam_M1_Lookback M2 E6 worker 109f",
    )
    prov["lookback_dyn_crate_pre_m2_62f"] = stage_group(
        [(m2_v1 / f"m2_lookback_dynamic/crate_rgba/f{f:03d}.png", rt / f"lookback_dynamic/crate_pre_rgba/f{f:03d}.png") for f in CRATE_PRE_62_FRAMES]
        + [(m2_v1 / f"m2_lookback_dynamic/crate_rg16/f{f:03d}.png", rt / f"lookback_dynamic/crate_pre_rg16/f{f:03d}.png") for f in CRATE_PRE_62_FRAMES],
        "557fe282e9ff2b288d44a83672796771fbd82d71",
        "exp_harbor_m2/exchange/dual_motion_m2_v1/m2_lookback_dynamic/crate_{rgba,rg16}",
        "Cam_M1_Lookback M2 E6 pre-release crate 62 poses",
    )
    prov["lookback_dyn_deck_t3_m2_109f"] = stage_group(
        [(m2_v1 / f"m2_lookback_dynamic/deck_A_T3_alpha/f{f:03d}.png", rt / f"lookback_dynamic/deck_A_T3_alpha/f{f:03d}.png") for f in ALL_109_FRAMES],
        "557fe282e9ff2b288d44a83672796771fbd82d71",
        "exp_harbor_m2/exchange/dual_motion_m2_v1/m2_lookback_dynamic/deck_A_T3_alpha",
        "Cam_M1_Lookback M2 single-pass raytraced T3 deck shadow alpha 109f",
    )

    # Copy read-only state gate & sample definitions
    replay_dir = out_dir / "replay"
    replay_dir.mkdir(parents=True, exist_ok=True)
    copy_file(m2_dir / "replay/state_gate_e2.js", replay_dir / "state_gate_e2.js")
    copy_file(m2_dir / "replay/e2_samples.json", replay_dir / "e2_samples.json")

    # Compute exact runtime byte totals per camera (105f continuous & 109f total, excluding optional fallback plate!)
    def sum_keys(ks):
        return sum(prov[k]["total_bytes"] for k in ks)

    work_109_bytes = sum_keys([
        "work_static_m1b", "work_static_receiver_deck_plate_v1",
        "work_dyn_ship_35f", "work_dyn_water_v2_109f",
        "work_dyn_worker_e6_109f", "work_dyn_crate_pre_e6_62f",
        "work_dyn_crate_post_e3_17f", "work_dyn_deck_t3_e6_109f",
    ])
    lb_109_bytes = sum_keys([
        "lookback_static_m1",
        "lookback_dyn_ship_m1_35f", "lookback_dyn_water_v2_m1_109f",
        "lookback_dyn_crate_post_m1_17f", "lookback_dyn_worker_m2_109f",
        "lookback_dyn_crate_pre_m2_62f", "lookback_dyn_deck_t3_m2_109f",
    ])

    # Exact 105f continuous loading-segment download bytes (excluding 4 out-of-segment stills f000,f030,f204,f239!)
    def exact_105f_cam_bytes(cam: str) -> dict:
        if cam == "Cam_E0_Work":
            static_b = sum((rt / "work_static" / n).stat().st_size for n in ("work_bridge_plate.png", "static_rg16_id.png", "static_shadow_mask.png", "water.png", "receiver_deck.png"))
            ship_fs = sorted(set(min(f, 92) for f in LOADING_105_FRAMES))  # 33 unique poses (f60..92)
            cpre_fs = [f for f in LOADING_105_FRAMES if f <= 119]          # 60 unique poses (f60..119)
            cpost_fs = CRATE_POST_17_FRAMES                                 # 17 unique poses (f120..136)
            dyn_b = (
                sum((rt / f"work_dynamic/ship_rgba/f{f:03d}.png").stat().st_size + (rt / f"work_dynamic/ship_rg16/f{f:03d}.png").stat().st_size for f in ship_fs)
                + sum((rt / f"work_dynamic/water_V2_rgba/f{f:03d}.png").stat().st_size for f in LOADING_105_FRAMES)
                + sum((rt / f"work_dynamic/worker_rgba/f{f:03d}.png").stat().st_size + (rt / f"work_dynamic/worker_rg16/f{f:03d}.png").stat().st_size for f in LOADING_105_FRAMES)
                + sum((rt / f"work_dynamic/crate_pre_rgba/f{f:03d}.png").stat().st_size + (rt / f"work_dynamic/crate_pre_rg16/f{f:03d}.png").stat().st_size for f in cpre_fs)
                + sum((rt / f"work_dynamic/crate_post_rgba/f{f:03d}.png").stat().st_size + (rt / f"work_dynamic/crate_post_rg16/f{f:03d}.png").stat().st_size for f in cpost_fs)
                + sum((rt / f"work_dynamic/deck_A_T3_alpha/f{f:03d}.png").stat().st_size for f in LOADING_105_FRAMES)
            )
            return {"static_bytes": static_b, "dynamic_105f_bytes": dyn_b, "total_105f_bytes": static_b + dyn_b, "total_105f_mib": round((static_b + dyn_b) / 1048576, 2)}
        else:
            static_b = sum((rt / "lookback_static" / n).stat().st_size for n in ("m1_plate.png", "static_rg16_id.png", "static_shadow_mask.png", "water.png", "receiver_deck.png"))
            ship_fs = sorted(set(min(f, 92) for f in LOADING_105_FRAMES))
            cpre_fs = [f for f in LOADING_105_FRAMES if f <= 119]
            cpost_fs = CRATE_POST_17_FRAMES
            dyn_b = (
                sum((rt / f"lookback_dynamic/ship_rgba/f{f:03d}.png").stat().st_size + (rt / f"lookback_dynamic/ship_rg16/f{f:03d}.png").stat().st_size for f in ship_fs)
                + sum((rt / f"lookback_dynamic/water_V2_rgba/f{f:03d}.png").stat().st_size for f in LOADING_105_FRAMES)
                + sum((rt / f"lookback_dynamic/worker_rgba/f{f:03d}.png").stat().st_size + (rt / f"lookback_dynamic/worker_rg16/f{f:03d}.png").stat().st_size for f in LOADING_105_FRAMES)
                + sum((rt / f"lookback_dynamic/crate_pre_rgba/f{f:03d}.png").stat().st_size + (rt / f"lookback_dynamic/crate_pre_rg16/f{f:03d}.png").stat().st_size for f in cpre_fs)
                + sum((rt / f"lookback_dynamic/crate_post_rgba/f{f:03d}.png").stat().st_size + (rt / f"lookback_dynamic/crate_post_rg16/f{f:03d}.png").stat().st_size for f in cpost_fs)
                + sum((rt / f"lookback_dynamic/deck_A_T3_alpha/f{f:03d}.png").stat().st_size for f in LOADING_105_FRAMES)
            )
            return {"static_bytes": static_b, "dynamic_105f_bytes": dyn_b, "total_105f_bytes": static_b + dyn_b, "total_105f_mib": round((static_b + dyn_b) / 1048576, 2)}

    # Build replay/m3_replay_bundle.js
    frames_meta = {}
    for f in ALL_109_FRAMES:
        e6f = e6_by_f[f]
        frames_meta[str(f)] = {
            "f": f,
            "t": round(f / 24.0, 4),
            "phase": e6f.get("phaseE6", "carry"),
            "cratePhase": "held" if f <= 119 else ("free_flight" if f < 136 else "settled_on_T7"),
            "shipAssetF": min(f, 92),
            "crateAssetF": min(f, 136),
            "crateIsPreRelease": f <= 119,
            "workRois": {
                "ship": e6f["shipRoi"],
                "worker": e6f["workerRoiB"],
                "crate": e6f["crateRoiB"] if e6f["crateUseE6B"] else e6f["crateRoiA"],
                "deck": e6_bundle["deckRoi"],
                "water": e6_bundle["waterRoi"],
            },
        }

    bundle = {
        "schema": "starfire.m3_harbor_dual_replay_bundle.v1",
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
        "key5Frames": KEY5_FRAMES,
        "allFrames": ALL_109_FRAMES,
        "staticInputs": {
            "Cam_E0_Work": {
                "plate": "../layers/runtime/work_static/work_bridge_plate.png",
                "fallbackOrigPlate": "../layers/runtime/work_static/fallback_orig_plate.png",
                "staticRg16": "../layers/runtime/work_static/static_rg16_id.png",
                "receiverDeck": "../layers/runtime/work_static/receiver_deck.png",
                "staticShadowMask": "../layers/runtime/work_static/static_shadow_mask.png",
                "waterMask": "../layers/runtime/work_static/water.png",
                "deckMode": "e6_floor",
                "shadowFloorLin": e6_bundle["shadowFloorLin"],
                "neighbor8": True,
                "sourceCommit": "58be51168c2d30f4ef295117f5536641922d4895",
            },
            "Cam_M1_Lookback": {
                "plate": "../layers/runtime/lookback_static/m1_plate.png",
                "staticRg16": "../layers/runtime/lookback_static/static_rg16_id.png",
                "receiverDeck": "../layers/runtime/lookback_static/receiver_deck.png",
                "staticShadowMask": "../layers/runtime/lookback_static/static_shadow_mask.png",
                "waterMask": "../layers/runtime/lookback_static/water.png",
                "deckMode": "m1_tint",
                "deckTintLin": [0.30, 0.36, 0.42],
                "neighbor8": False,
                "sourceCommit": "c3b2e9cfd71e12c2d0e51cb7bc777380d84d6431",
            },
        },
        "lookbackRois": m1_man["roisTopLeftXYWH"],
        "dynamicPaths": {
            "Cam_E0_Work": {
                "shipRgba": "../layers/runtime/work_dynamic/ship_rgba/f{f}.png",
                "shipRg16": "../layers/runtime/work_dynamic/ship_rg16/f{f}.png",
                "waterRgba": "../layers/runtime/work_dynamic/water_V2_rgba/f{f}.png",
                "workerRgba": "../layers/runtime/work_dynamic/worker_rgba/f{f}.png",
                "workerRg16": "../layers/runtime/work_dynamic/worker_rg16/f{f}.png",
                "cratePreRgba": "../layers/runtime/work_dynamic/crate_pre_rgba/f{f}.png",
                "cratePreRg16": "../layers/runtime/work_dynamic/crate_pre_rg16/f{f}.png",
                "cratePostRgba": "../layers/runtime/work_dynamic/crate_post_rgba/f{f}.png",
                "cratePostRg16": "../layers/runtime/work_dynamic/crate_post_rg16/f{f}.png",
                "deckAlpha": "../layers/runtime/work_dynamic/deck_A_T3_alpha/f{f}.png",
            },
            "Cam_M1_Lookback": {
                "shipRgba": "../layers/runtime/lookback_dynamic/ship_rgba/f{f}.png",
                "shipRg16": "../layers/runtime/lookback_dynamic/ship_rg16/f{f}.png",
                "waterRgba": "../layers/runtime/lookback_dynamic/water_V2_rgba/f{f}.png",
                "workerRgba": "../layers/runtime/lookback_dynamic/worker_rgba/f{f}.png",
                "workerRg16": "../layers/runtime/lookback_dynamic/worker_rg16/f{f}.png",
                "cratePreRgba": "../layers/runtime/lookback_dynamic/crate_pre_rgba/f{f}.png",
                "cratePreRg16": "../layers/runtime/lookback_dynamic/crate_pre_rg16/f{f}.png",
                "cratePostRgba": "../layers/runtime/lookback_dynamic/crate_post_rgba/f{f}.png",
                "cratePostRg16": "../layers/runtime/lookback_dynamic/crate_post_rg16/f{f}.png",
                "deckAlpha": "../layers/runtime/lookback_dynamic/deck_A_T3_alpha/f{f}.png",
            },
        },
        "movies": [
            {"id": "roundtrip_720p", "label": "M3 晴天修桥+E6往返切镜 720p 无字原速 (f060–164, 切镜 f116/f138)", "url": "../movies/m3_harbor_dual_roundtrip_720p_unmarked.mp4"},
        ],
        "frames": frames_meta,
    }
    js_p = replay_dir / "m3_replay_bundle.js"
    js_p.write_text("window.__M3_BUNDLE__ = " + json.dumps(bundle, separators=(",", ":"), ensure_ascii=False) + ";\n", encoding="utf-8")

    prov_doc = {
        "schema": "starfire_m3_asset_provenance_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_s": round(time.time() - t0, 2),
        "no_full_upstream_tree_copy": True,
        "runtime_summary_109f": {
            "Cam_E0_Work_109f_bytes": work_109_bytes,
            "Cam_E0_Work_109f_mib": round(work_109_bytes / 1048576, 2),
            "Cam_M1_Lookback_109f_bytes": lb_109_bytes,
            "Cam_M1_Lookback_109f_mib": round(lb_109_bytes / 1048576, 2),
            "dual_camera_109f_total_bytes": work_109_bytes + lb_109_bytes,
            "dual_camera_109f_total_mib": round((work_109_bytes + lb_109_bytes) / 1048576, 2),
            "optional_fallback_orig_plate_bytes": prov["work_static_fallback_orig_plate_v1"]["total_bytes"],
        },
        "runtime_summary_105f_continuous": {
            "Cam_E0_Work": exact_105f_cam_bytes("Cam_E0_Work"),
            "Cam_M1_Lookback": exact_105f_cam_bytes("Cam_M1_Lookback"),
        },
        "groups": prov,
    }
    (out_dir / "data/m3_asset_provenance.json").write_text(json.dumps(prov_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": "OK",
        "runtime_109f": prov_doc["runtime_summary_109f"],
        "runtime_105f": prov_doc["runtime_summary_105f_continuous"],
        "bundle_js_bytes": js_p.stat().st_size,
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
