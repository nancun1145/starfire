#!/usr/bin/env python3
"""
W2b Step 4: Render UI-free 12s 24fps H.264 drying evolution video (S2 -> S3 -> S4)
for the winning combination (Stone D + Wood D) using strictly the 4 locked E6 Cut-B
frames (f111, f130, f136, f161) on an independent clock from the weathering dry clock.

Also saves native S2 / S3 / S4 stills on f161 and verifies ffmpeg CPU decode speed.

Outputs:
  - exp_weathering_w2b/movies/w2b_S2_S3_S4_drying_evolution.mp4
  - exp_weathering_w2b/shots/e6_f161_{S2,S3,S4}_D.png
  - exp_weathering_w2b/data/w2b_video_stats.json
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from step3_composite_e6_and_verify import (  # noqa: E402
    IMG_H,
    IMG_W,
    apply_weathering_combo,
    composite_e6_over_plate,
    decode_rg16_depth_filled,
)


def smoothstep_scalar(a: float, b: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - a) / max(b - a, 1e-6)))
    return t * t * (3.0 - 2.0 * t)


def render_drying_video(w2b_repo: Path, m1b_repo: Path, e6_repo: Path) -> dict[str, Any]:
    t0 = time.perf_counter()
    w2b_dir = w2b_repo / "exp_weathering_w2b"
    w2_dir = w2b_repo / "exp_weathering_w2"
    p1_dir = w2b_repo / "exp_harbor_work_art/exchange/plate_v1"
    m1b_st = m1b_repo / "exp_harbor_m1b/exchange/work_bridge_m1b_v1/static"
    e6_dir = e6_repo / "exp_harbor_e6"
    e6_layers = e6_dir / "layers"
    e6_ra = e6_layers / "replay_assets"

    m1b_plate = np.asarray(Image.open(m1b_st / "work_bridge_plate.png").convert("RGB"), dtype=np.uint8)
    m1b_rg16 = np.asarray(Image.open(m1b_st / "static_rg16_id.png").convert("RGBA"), dtype=np.uint8)
    m1b_water = np.asarray(Image.open(m1b_st / "water.png").convert("L")) > 127
    m1b_shd = np.asarray(Image.open(m1b_st / "static_shadow_mask.png").convert("L")) > 127
    orig_deck = np.asarray(Image.open(p1_dir / "receiver_deck.png").convert("L")) > 127
    static_deck_allowed = orig_deck & (~m1b_shd)

    bundle_txt = (e6_dir / "replay/e6_replay_bundle.js").read_text(encoding="utf-8")
    bundle = json.loads(bundle_txt.split("=", 1)[1].rstrip(";\n "))
    DEPTH_SCALE = float(bundle["depthScaleM"])
    Z_TOL = float(bundle["depthEpsM"])
    DECK_ROI = bundle["deckRoi"]
    WATER_ROI = bundle["waterRoi"]
    SHD_FLOOR = tuple(bundle["shadowFloorLin"])

    u16_s = (m1b_rg16[:, :, 0].astype(np.uint16) << 8) | m1b_rg16[:, :, 1].astype(np.uint16)
    z_static = np.where(u16_s > 0, u16_s.astype(np.float32) * DEPTH_SCALE, 1e9)

    surfaces_cfg = {}
    for sid in ("stone_quay", "wood_jetty"):
        w2_sp = json.loads((w2_dir / f"data/{sid}_v1.json").read_text(encoding="utf-8"))
        w2b_sp = json.loads((w2b_dir / f"data/{sid}_w2b.json").read_text(encoding="utf-8"))
        mC = np.asarray(Image.open(w2_dir / f"layers/{sid}_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
        mD = np.asarray(Image.open(w2b_dir / f"layers/{sid}_D_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
        surfaces_cfg[sid] = {
            "roi_xywh": w2b_sp["roi_xywh"],
            "mat_C": w2_sp["material_params"],
            "mat_D": w2b_sp["material_params_D"],
            "mask_C": mC,
            "mask_D": mD,
        }

    # Preload ONLY the 4 locked E6 Cut-B frames (f111, f130, f136, f161)
    e6_cache = {}
    for f in (111, 130, 136, 161):
        fm = bundle["frames"][f]
        fk = f"f{f:03d}"
        deck_a = np.asarray(Image.open(e6_layers / f"deck_A_T3_alpha_e6/{fk}.png").convert("L"), dtype=np.uint8)
        wat_rgba = np.asarray(Image.open(e6_ra / f"e4/water_V2_rgba/{fk}.png").convert("RGBA"), dtype=np.uint8)
        sf = int(fm["shipAssetF"])
        ship_rgba = np.asarray(Image.open(e6_ra / f"e3/ship_f1_rgba/f{sf:03d}.png").convert("RGBA"), dtype=np.uint8)
        ship_rg16 = np.asarray(Image.open(e6_ra / f"e3/rg16_depth/ship/f{sf:03d}.png").convert("RGBA"), dtype=np.uint8)
        w_rgba = np.asarray(Image.open(e6_layers / f"worker_e6_f1_rgba/{fk}.png").convert("RGBA"), dtype=np.uint8)
        w_rg16 = np.asarray(Image.open(e6_layers / f"worker_e6_f1_rg16_id/{fk}.png").convert("RGBA"), dtype=np.uint8)
        if fm["crateUseE6B"]:
            c_rgba = np.asarray(Image.open(e6_layers / f"crate_e6_f1_rgba/{fk}.png").convert("RGBA"), dtype=np.uint8)
            c_rg16 = np.asarray(Image.open(e6_layers / f"crate_e6_f1_rg16_id/{fk}.png").convert("RGBA"), dtype=np.uint8)
            c_roi = fm["crateRoiB"]
        else:
            cf = int(fm["crateAssetFA"])
            c_rgba = np.asarray(Image.open(e6_ra / f"e3/crate_painterly_rgba/f{cf:03d}.png").convert("RGBA"), dtype=np.uint8)
            c_rg16 = np.asarray(Image.open(e6_ra / f"e3/rg16_depth/crate/f{cf:03d}.png").convert("RGBA"), dtype=np.uint8)
            c_roi = fm["crateRoiA"]
        actors = [
            {"name": "ship", "prio": 2, "roi": fm["shipRoi"], "rgba": ship_rgba, "z_m": decode_rg16_depth_filled(ship_rg16, ship_rgba[:, :, 3], DEPTH_SCALE)},
            {"name": "worker", "prio": 1, "roi": fm["workerRoiB"], "rgba": w_rgba, "z_m": decode_rg16_depth_filled(w_rg16, w_rgba[:, :, 3], DEPTH_SCALE)},
            {"name": "crate", "prio": 0, "roi": c_roi, "rgba": c_rgba, "z_m": decode_rg16_depth_filled(c_rg16, c_rgba[:, :, 3], DEPTH_SCALE)},
        ]
        e6_cache[f] = (deck_a, wat_rgba, actors)

    # Save exact S2 (0 min), S3 (28 min), S4 (90 min) stills on f161 for reference
    shots_dir = w2b_dir / "shots"
    shots_dir.mkdir(parents=True, exist_ok=True)
    for tag, dt in (("S2", 0.0), ("S3", 28.0), ("S4", 90.0)):
        pl = apply_weathering_combo(m1b_plate, surfaces_cfg, {"stone_quay": "D", "wood_jetty": "D"}, enabled=True, rain_wetness=1.0, dry_time_min=dt)
        d_a, w_r, acts = e6_cache[161]
        comp, _ = composite_e6_over_plate(pl, z_static, static_deck_allowed, m1b_water, DECK_ROI, d_a, WATER_ROI, w_r, acts, SHD_FLOOR, Z_TOL)
        Image.fromarray(comp, mode="RGB").save(shots_dir / f"e6_f161_{tag}_D.png", optimize=True)

    # Render 12.0s 24fps (288 frames) UI-free H.264 MP4 demonstrating decoupled dry clock (S2->S3->S4)
    # and E6 Cut-B 4-frame action sequence (f111 -> f130 -> f136 -> f161)
    movies_dir = w2b_dir / "movies"
    movies_dir.mkdir(parents=True, exist_ok=True)
    mp4_path = movies_dir / "w2b_S2_S3_S4_drying_evolution.mp4"

    fps = 24
    n_frames = 288  # 12.0 s
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{IMG_W}x{IMG_H}", "-pix_fmt", "rgb24", "-r", str(fps),
        "-i", "-",
        "-an", "-vcodec", "libx264", "-pix_fmt", "yuv420p",
        "-crf", "18", "-preset", "medium", "-movflags", "+faststart",
        str(mp4_path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    # Cache static weathered plates for hold segments so encoding is crisp & fast
    plate_cache: dict[float, np.ndarray] = {}
    for i in range(n_frames):
        t_sec = i / float(fps)
        # Weathering dry clock (independent of E6 frame!):
        #   0.0..1.8s: S2 hold (0 min)
        #   1.8..4.8s: smooth S2 -> S3 (0 -> 28 min)
        #   4.8..7.8s: S3 hold (28 min) while E6 worker moves across f111 -> f130 -> f136 -> f161!
        #   7.8..10.6s: smooth S3 -> S4 (28 -> 90 min)
        #   10.6..12.0s: S4 hold (90 min, exact dry baseline)
        if t_sec < 1.8:
            dry_min = 0.0
        elif t_sec < 4.8:
            dry_min = 28.0 * smoothstep_scalar(1.8, 4.8, t_sec)
        elif t_sec < 7.8:
            dry_min = 28.0
        elif t_sec < 10.6:
            dry_min = 28.0 + 62.0 * smoothstep_scalar(7.8, 10.6, t_sec)
        else:
            dry_min = 90.0

        # Independent E6 action clock (cycles strictly among locked 4 frames f111/f130/f136/f161):
        #   0.0..4.8s: f111 -> f130
        #   4.8..7.8s (during S3 constant 28 min!): steps through f111 -> f130 -> f136 -> f161 (proving zero ground drift!)
        #   7.8..12.0s: f161 (max wood occlusion frame drying to S4!)
        if t_sec < 2.4:
            e6_f = 111
        elif t_sec < 4.8:
            e6_f = 130
        elif t_sec < 5.55:
            e6_f = 111
        elif t_sec < 6.30:
            e6_f = 130
        elif t_sec < 7.05:
            e6_f = 136
        else:
            e6_f = 161

        key_dt = round(dry_min, 3)
        if key_dt not in plate_cache:
            plate_cache[key_dt] = apply_weathering_combo(
                m1b_plate, surfaces_cfg, {"stone_quay": "D", "wood_jetty": "D"},
                enabled=True, rain_wetness=1.0, dry_time_min=dry_min,
            )
        d_a, w_r, acts = e6_cache[e6_f]
        frame_u8, _ = composite_e6_over_plate(
            plate_cache[key_dt], z_static, static_deck_allowed, m1b_water,
            DECK_ROI, d_a, WATER_ROI, w_r, acts, SHD_FLOOR, Z_TOL,
        )
        proc.stdin.write(frame_u8.tobytes())

    proc.stdin.close()
    rc = proc.wait()
    assert rc == 0, f"ffmpeg encode failed with rc={rc}"

    # Verify decode & measure ffmpeg CPU decode FPS
    td0 = time.perf_counter()
    dec = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(mp4_path), "-f", "null", "-"],
        capture_output=True, text=True, check=False,
    )
    dec_ms = (time.perf_counter() - td0) * 1000.0
    assert dec.returncode == 0 and dec.stderr.strip() == "", f"ffmpeg decode failed: {dec.stderr}"

    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
         "-show_entries", "stream=width,height,r_frame_rate,nb_read_frames,duration",
         "-of", "json", str(mp4_path)],
        capture_output=True, text=True, check=True,
    )
    st = json.loads(probe.stdout)["streams"][0]

    stats = {
        "schema": "starfire_w2b_video_stats_v1",
        "winning_combo": {"stone_quay": "D", "wood_jetty": "D"},
        "mp4_file": "movies/w2b_S2_S3_S4_drying_evolution.mp4",
        "mp4_bytes": mp4_path.stat().st_size,
        "width": int(st["width"]),
        "height": int(st["height"]),
        "fps": fps,
        "frames": int(st["nb_read_frames"]),
        "duration_s": round(float(st["duration"]), 3),
        "e6_frames_used": [111, 130, 136, 161],
        "decoupled_clocks_note": "Weathering clock runs S2(0m)->S3(28m)->S4(90m) independently while E6 action clock steps across f111/f130/f136/f161 during the constant-28m S3 hold to visually prove zero static-ground drift.",
        "ffmpeg_cpu_decode_ok": True,
        "ffmpeg_cpu_decode_ms": round(dec_ms, 2),
        "ffmpeg_cpu_decode_fps": round(int(st["nb_read_frames"]) / max(dec_ms / 1000.0, 1e-6), 1),
        "render_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (w2b_dir / "data/w2b_video_stats.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return stats


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--w2b-repo", type=Path, default=Path("/home/antigravity/starfire_w2b"))
    ap.add_argument("--m1b-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m1b"))
    ap.add_argument("--e6-repo", type=Path, default=Path("/home/antigravity/starfire_ro_e6"))
    args = ap.parse_args()
    print(json.dumps(render_drying_video(args.w2b_repo, args.m1b_repo, args.e6_repo), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
