#!/usr/bin/env python3
"""
exp_harbor_m1 / scripts / step4b_encode_m1_movies.py
Runs under pyenv python3 (with PyAV `av` + PIL):
  /opt/pyenv/shims/python3 exp_harbor_m1/scripts/step4b_encode_m1_movies.py \
    --out-dir /home/antigravity/starfire_harbor_m1/exp_harbor_m1

Encodes 3 crisp unmarked H.264/yuv420p/faststart 1.0x (24 fps) MP4 movies:
  1. movies/m1_lookback_loading_720p_unmarked.mp4   (1280x720, f060..f164, 105f = 4.375s)
  2. movies/m1_lookback_loading_1080p_unmarked.mp4  (1920x1080, f060..f164, 105f = 4.375s)
  3. movies/m1_dual_cut_demo_1080p.mp4              (1920x1080, f060..f164 live round-trip cut:
                                                     Cam_E0_Work [f060..f094] -> Cam_M1_Lookback [f095..f144] -> Cam_E0_Work [f145..f164])
"""
import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import av
from PIL import Image


def encode_mp4(frame_paths: list[Path], out_mp4: Path, width: int, height: int, fps: int = 24, crf: int = 18):
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    container = av.open(str(out_mp4), mode="w", options={"movflags": "faststart"})
    stream = container.add_stream("libx264", rate=fps)
    stream.width = width
    stream.height = height
    stream.pix_fmt = "yuv420p"
    stream.options = {"crf": str(crf), "preset": "medium"}
    for p in frame_paths:
        im = Image.open(p).convert("RGB")
        if im.size != (width, height):
            im = im.resize((width, height), Image.Resampling.LANCZOS)
        frame = av.VideoFrame.from_image(im)
        for pkt in stream.encode(frame):
            container.mux(pkt)
    for pkt in stream.encode():
        container.mux(pkt)
    container.close()
    return {
        "path": str(out_mp4),
        "frames": len(frame_paths),
        "fps": fps,
        "duration_s": round(len(frame_paths) / fps, 3),
        "resolution": [width, height],
        "bytes": out_mp4.stat().st_size,
    }


def main():
    t0 = time.time()
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()
    out_dir = args.out_dir.resolve()
    m1_dir = out_dir / "data/_tmp_m1_comp"
    e0_dir = out_dir / "data/_tmp_e0_comp"
    mov_dir = out_dir / "movies"

    loading_frames = list(range(60, 165))  # 105 frames = 4.375 s at 24 fps
    m1_paths = [m1_dir / f"f{f:03d}.png" for f in loading_frames]
    dual_paths = [
        (e0_dir if (f < 95 or f >= 145) else m1_dir) / f"f{f:03d}.png"
        for f in loading_frames
    ]

    r720 = encode_mp4(m1_paths, mov_dir / "m1_lookback_loading_720p_unmarked.mp4", 1280, 720, fps=24, crf=18)
    r1080 = encode_mp4(m1_paths, mov_dir / "m1_lookback_loading_1080p_unmarked.mp4", 1920, 1080, fps=24, crf=18)
    rdual = encode_mp4(dual_paths, mov_dir / "m1_dual_cut_demo_1080p.mp4", 1920, 1080, fps=24, crf=18)
    rdual["cut_schedule"] = {
        "Cam_E0_Work_part1": "f060..f094 (2.50s..3.92s, ship docks at f092)",
        "Cam_M1_Lookback_mid": "f095..f144 (3.96s..6.00s, carry arrival -> f120 release -> f130 flight -> f136 T7 landing)",
        "Cam_E0_Work_part2": "f145..f164 (6.04s..6.83s, turnaround & empty return, crate stays on T7 bench)",
    }

    meta = {
        "schema": "starfire_m1_movies_meta_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_s": round(time.time() - t0, 2),
        "movies": {
            "m1_720p_unmarked": r720,
            "m1_1080p_unmarked": r1080,
            "dual_cut_1080p_unmarked": rdual,
        },
    }
    (out_dir / "data/m1_movies_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(meta, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
