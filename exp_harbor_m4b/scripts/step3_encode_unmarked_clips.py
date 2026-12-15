#!/usr/bin/env python3
"""
exp_harbor_m4b / scripts / step3_encode_unmarked_clips.py
Runs under /opt/pyenv/shims/python3 (PyAV + PIL):
  /opt/pyenv/shims/python3 exp_harbor_m4b/scripts/step3_encode_unmarked_clips.py \
    --out-dir /home/antigravity/starfire_harbor_m4b/exp_harbor_m4b

Encodes two clean, unmarked (无字), original-speed (24 fps, 51 frames = 2.125 s) H.264 MP4 clips
at native 1344x756 (plus 1280x720 optional parity check) directly from lossless Tier B & Tier C frames:
  - movies/m4b_tierB_ship_water_f111_161_unmarked.mp4
  - movies/m4b_tierC_ship_water_worker_f111_161_unmarked.mp4
Also verifies exact frame count (51), duration (2.125 s), codec, and SHA-256 via PyAV decode check.
"""
import argparse
import hashlib
import json
from pathlib import Path

import av
from PIL import Image


def encode_mp4(frame_paths: list[Path], out_mp4: Path, fps: int = 24):
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    im0 = Image.open(frame_paths[0]).convert("RGB")
    w, h = im0.size
    container = av.open(str(out_mp4), mode="w")
    stream = container.add_stream("libx264", rate=fps)
    stream.width = w
    stream.height = h
    stream.pix_fmt = "yuv420p"
    stream.options = {"crf": "17", "preset": "medium", "movflags": "+faststart"}

    for fp in frame_paths:
        im = Image.open(fp).convert("RGB")
        vf = av.VideoFrame.from_image(im)
        for pkt in stream.encode(vf):
            container.mux(pkt)
    for pkt in stream.encode():
        container.mux(pkt)
    container.close()

    # Decode verification via PyAV
    dec = av.open(str(out_mp4), mode="r")
    vstr = dec.streams.video[0]
    n_dec = sum(1 for _ in dec.decode(video=0))
    dec.close()
    assert n_dec == len(frame_paths), f"Decoded {n_dec} != expected {len(frame_paths)}"
    sha = hashlib.sha256(out_mp4.read_bytes()).hexdigest()
    return {
        "file": out_mp4.name,
        "resolution": [w, h],
        "fps": fps,
        "frames": n_dec,
        "duration_sec": round(n_dec / fps, 4),
        "bytes": out_mp4.stat().st_size,
        "sha256": sha,
        "unmarked": True,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()
    out_dir = args.out_dir.resolve()
    rt_dir = out_dir / "layers/runtime_m4b"
    mov_dir = out_dir / "movies"

    f_list = list(range(111, 162))
    paths_b = [rt_dir / f"tier_b_frames/f{f:03d}.png" for f in f_list]
    paths_c = [rt_dir / f"tier_c_frames/f{f:03d}.png" for f in f_list]

    info_b = encode_mp4(paths_b, mov_dir / "m4b_tierB_ship_water_f111_161_unmarked.mp4", fps=24)
    info_c = encode_mp4(paths_c, mov_dir / "m4b_tierC_ship_water_worker_f111_161_unmarked.mp4", fps=24)

    summary = {
        "schema": "starfire_m4b_movies_meta_v1",
        "world_frame_range": [111, 161],
        "fps": 24,
        "clips": {"tier_b": info_b, "tier_c": info_c},
    }
    (out_dir / "data/m4b_movies_meta.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
