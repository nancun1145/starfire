#!/usr/bin/env python3
"""
exp_harbor_e5 / scripts / build_e5_replay_bundle.py
Runs under /usr/bin/python3 (numpy + PIL):
  /usr/bin/python3 exp_harbor_e5/scripts/build_e5_replay_bundle.py \
    --e1-dir /path/to/exp_harbor_e1 \
    --e2-dir /path/to/exp_harbor_e2 \
    --e3-dir /path/to/exp_harbor_e3 \
    --out-dir exp_harbor_e5

Generates:
  1. layers/deck_A_T3_alpha_e5_f1/f{000..239}.png  (compact 8-bit grayscale shadow-alpha ROI, ~300 KB total vs 38 MB RGB!)
  2. layers/keyframes_e5/f{030,118,120,121,130,136,156,198,204}.png (unmarked keyframe composite references for browser pixel-exact QA)
  3. replay/state_gate_e2.js & replay/e2_samples.json (verbatim read-only copy from E3)
  4. replay/e5_replay_bundle.js (per-frame ROI + asset frame mapping + samplesPayload for standalone offline replay/index.html)
"""
import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from composite_e5_A_T3 import (
    DECK_ROI,
    IMG_H,
    IMG_W,
    compute_t3_deck_shadow_roi,
    load_e3_bundle_frames,
    place_roi,
)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--e1-dir", type=Path, required=True)
    ap.add_argument("--e2-dir", type=Path, required=True)
    ap.add_argument("--e3-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    e1_dir = args.e1_dir.resolve()
    e2_dir = args.e2_dir.resolve()
    e3_dir = args.e3_dir.resolve()
    out_dir = args.out_dir.resolve()

    cam = json.loads((e1_dir / "data/camera.json").read_text())
    motion_e2 = json.loads((e2_dir / "motion_e2.json").read_text())
    e3_bundle = load_e3_bundle_frames(e3_dir)
    w_man = json.loads((out_dir / "data/worker_e5_f1_manifest.json").read_text())
    qa_comp = json.loads((out_dir / "data/comp_e5_f1_qa.json").read_text())

    M_full = np.array(Image.open(e3_dir / "layers/e3_replay/static/receiver_deck.png").convert("L"), dtype=np.uint8) > 127
    static_sh_full = np.array(Image.open(e3_dir / "layers/e3_replay/static/static_shadow_mask.png").convert("L"), dtype=np.uint8) > 127
    dx0, dy0, drw, drh = DECK_ROI
    M_roi = M_full[dy0 : dy0 + drh, dx0 : dx0 + drw]
    static_sh_roi = static_sh_full[dy0 : dy0 + drh, dx0 : dx0 + drw]

    alpha_dir = out_dir / "layers/deck_A_T3_alpha_e5_f1"
    alpha_dir.mkdir(parents=True, exist_ok=True)

    crate_cache = {}

    def get_crate_alpha(cf):
        if cf not in crate_cache:
            rgba = np.array(Image.open(e3_dir / f"layers/foreground_e3/crate_painterly_rgba/f{cf:03d}.png").convert("RGBA"), dtype=np.uint8)
            crate_cache[cf] = rgba[..., 3]
        return crate_cache[cf]

    frames_out = []
    total_alpha_bytes = 0
    for f_idx in range(240):
        fb = e3_bundle["frames"][f_idx]
        m_fr = motion_e2["frames"][f_idx]
        w_rec = w_man["frames"][f"{f_idx:03d}"]

        w_roi = w_rec["workerRoi"]
        w_rgba = np.array(Image.open(out_dir / f"layers/worker_e5_f1_rgba/f{f_idx:03d}.png").convert("RGBA"), dtype=np.uint8)
        w_a_full = np.zeros((IMG_H, IMG_W), dtype=np.float32)
        place_roi(w_a_full, w_roi, w_rgba[..., 3].astype(np.float32) / 255.0)

        caster_alpha = w_a_full
        if f_idx <= 119:
            c_a = get_crate_alpha(int(fb["crateAssetF"])).astype(np.float32) / 255.0
            c_full = np.zeros((IMG_H, IMG_W), dtype=np.float32)
            place_roi(c_full, fb["crateRoi"], c_a)
            caster_alpha = np.maximum(caster_alpha, c_full)

        fl_w = m_fr["skeletonJoints"]["flatLWorld"]
        fr_w = m_fr["skeletonJoints"]["flatRWorld"]
        shd_a = compute_t3_deck_shadow_roi(caster_alpha, fl_w, fr_w, 1.50, cam, DECK_ROI, M_roi, static_sh_roi, 1.74)
        shd_u8 = np.clip(np.rint(shd_a * 255.0), 0, 255).astype(np.uint8)
        out_p = alpha_dir / f"f{f_idx:03d}.png"
        Image.fromarray(shd_u8, mode="L").save(out_p, optimize=True)
        total_alpha_bytes += out_p.stat().st_size

        frames_out.append({
            "f": f_idx,
            "shipAssetF": int(fb["shipAssetF"]),
            "shipRoi": fb["shipRoi"],
            "crateAssetF": int(fb["crateAssetF"]),
            "crateRoi": fb["crateRoi"],
            "e3WorkerRoi": fb["workerRoi"],
            "e5WorkerRoi": w_roi,
            "e5WorkerAlphaPx": int(w_rec["alphaPx"]),
            "handGapMm": w_rec.get("handCrateSignedGapMm"),
        })

    # Copy keyframe composite references for browser pixel-exact verification
    kf_dir = out_dir / "layers/keyframes_e5"
    kf_dir.mkdir(parents=True, exist_ok=True)
    for kf in (30, 118, 120, 121, 130, 136, 156, 198, 204):
        src = out_dir / f"layers/comp_e5_f1/f{kf:03d}.png"
        if src.exists():
            Image.open(src).convert("RGB").save(kf_dir / f"f{kf:03d}.png", optimize=True)

    # Copy read-only gate script & samples json from E3 into exp_harbor_e5/replay/
    rep_dir = out_dir / "replay"
    rep_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(e3_dir / "replay/state_gate_e2.js", rep_dir / "state_gate_e2.js")
    shutil.copy2(e3_dir / "replay/e2_samples.json", rep_dir / "e2_samples.json")

    clay_frames = sorted(json.loads((out_dir / "data/worker_e5_clay_manifest.json").read_text())["frames_rendered"])
    chalk_frames = sorted(json.loads((out_dir / "data/worker_e5_fail_chalk_manifest.json").read_text())["frames_rendered"])

    bundle = {
        "schema": "starfire_e5_replay_bundle_v1",
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "width": IMG_W,
        "height": IMG_H,
        "fps": 24,
        "totalFrames": 240,
        "depthScaleM": 0.003,
        "depthEpsM": 0.008,
        "deckRoi": DECK_ROI,
        "shadowFloorLin": [0.022, 0.017, 0.012],
        "upstreamReadOnlyRef": {
            "e3RelativeRoot": "../../exp_harbor_e3",
            "e3Commit": "9901620953a02327b86d47400652cd495a568bad",
            "plateCommit": "a042c28a0f746ebb1b6ecced053f133c31269795",
            "e2Commit": "9dfab1551e51749aeabc5e1f9d73c162f7ff27f9",
        },
        "summaryMetrics": {
            "e5LumaMean": qa_comp["e5_worker_mean_srgb_luma"],
            "e5LumaP90": qa_comp["e5_worker_p90_srgb_luma"],
            "e3LumaMean": qa_comp["e3_worker_mean_srgb_luma_ref"],
            "e3LumaP90": qa_comp["e3_worker_p90_srgb_luma_ref"],
            "plateDeckLuma": qa_comp["plate_deck_mean_srgb_luma"],
            "layerOffMaxDiff": qa_comp["layer_off_max_channel_diff_vs_plate"],
            "deckShadowAlphaTotalBytes": total_alpha_bytes,
        },
        "clayFrames": clay_frames,
        "chalkFrames": chalk_frames,
        "samplesPayload": e3_bundle["samplesPayload"],
        "frames": frames_out,
    }
    js_str = "window.__E5_BUNDLE__ = " + json.dumps(bundle, separators=(",", ":"), ensure_ascii=False) + ";\n"
    (rep_dir / "e5_replay_bundle.js").write_text(js_str)

    print(json.dumps({
        "status": "OK",
        "deck_shadow_alpha_frames": 240,
        "deck_shadow_alpha_total_bytes": total_alpha_bytes,
        "bundle_js_bytes": len(js_str.encode("utf-8")),
    }, indent=2))


if __name__ == "__main__":
    main()
