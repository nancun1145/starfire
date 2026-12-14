#!/usr/bin/env python3
"""
exp_harbor_m1b / scripts / encode_movies_pyav.py
Runs under /opt/pyenv/shims/python3 (PyAV + PIL, zero numpy needed!):
  /opt/pyenv/shims/python3 exp_harbor_m1b/scripts/encode_movies_pyav.py \
    --out-dir /home/antigravity/starfire_harbor_m1b/exp_harbor_m1b

Encodes pure unmarked review MP4s (H.264 yuv420p +faststart, 24 fps) from data/_tmp_vid_*
and cleans up the temporary PNG directories after verifying frame counts & decode.
"""
import argparse
import hashlib
import json
import shutil
from pathlib import Path

import av
from PIL import Image


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def encode_seq(png_dir: Path, out_mp4: Path, width: int, height: int, fps: int = 24, crf: int = 18):
    files = sorted(png_dir.glob("frame_*.png"))
    assert len(files) > 0, f"No frames in {png_dir}"
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    container = av.open(str(out_mp4), mode="w", options={"movflags": "+faststart"})
    stream = container.add_stream("libx264", rate=fps)
    stream.width = width
    stream.height = height
    stream.pix_fmt = "yuv420p"
    stream.options = {"crf": str(crf), "preset": "medium"}

    for fp in files:
        im = Image.open(fp).convert("RGB")
        if im.size != (width, height):
            im = im.resize((width, height), Image.Resampling.LANCZOS)
        frame = av.VideoFrame.from_image(im)
        for pkt in stream.encode(frame):
            container.mux(pkt)
    for pkt in stream.encode():
        container.mux(pkt)
    container.close()

    # Verify decode integrity
    vc = av.open(str(out_mp4), mode="r")
    vs = vc.streams.video[0]
    n_dec = sum(1 for _ in vc.decode(video=0))
    vc.close()
    assert n_dec == len(files), f"Decoded {n_dec} != {len(files)}"
    return {
        "file": out_mp4.name,
        "width": width,
        "height": height,
        "fps": fps,
        "frames": n_dec,
        "duration_s": round(n_dec / fps, 3),
        "bytes": out_mp4.stat().st_size,
        "sha256": sha256_file(out_mp4),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--keep-tmp", action="store_true")
    args = ap.parse_args()

    out_dir = args.out_dir.resolve()
    tmp_rt = out_dir / "data/_tmp_vid_roundtrip"
    tmp_e6 = out_dir / "data/_tmp_vid_e6_b"
    mov_dir = out_dir / "movies"

    meta = {
        "schema": "starfire_m1b_movies_meta_v1",
        "movies": {
            "roundtrip_old_motion_1080p": encode_seq(tmp_rt, mov_dir / "m1b_roundtrip_old_motion_1080p.mp4", 1920, 1080, 24, 18),
            "roundtrip_old_motion_720p": encode_seq(tmp_rt, mov_dir / "m1b_roundtrip_old_motion_720p.mp4", 1280, 720, 24, 19),
            "e6_B_patched_work_1080p": encode_seq(tmp_e6, mov_dir / "m1b_e6_B_patched_work_1080p.mp4", 1920, 1080, 24, 18),
        },
        "notes": {
            "roundtrip_old_motion": "Pure unmarked 105f (f060..f094 Cam_E0_Work patched -> f095..f144 Cam_M1_Lookback -> f145..f164 Cam_E0_Work patched) strictly using M1's matched old motion (zero E6/E2 mixing).",
            "e6_B_patched_work": "Pure unmarked 105f (f060..f164) of Team 01 E6 Version B dynamic layers running cleanly over patched work_bridge_plate.png + updated static channels.",
        },
    }
    (out_dir / "data/m1b_movies_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(meta, indent=2, ensure_ascii=False))

    if not args.keep_tmp:
        shutil.rmtree(tmp_rt, ignore_errors=True)
        shutil.rmtree(tmp_e6, ignore_errors=True)


if __name__ == "__main__":
    main()
