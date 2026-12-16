#!/usr/bin/env python3
"""
Starfire Experiment G1 — Step 5:
Encodes unmarked 1280x720 24fps H.264 MP4 (`movies/g1_ocean_harbor_swimmer_f000_059_720p_unmarked.mp4`)
from the 60 lossless composited frames (`layers/g1_composited_full/f000..f059.png`) using PyAV
(`/opt/pyenv/shims/python3`), verifies exact decoded frame count (60) + pure-aquatic color redline
on decoded video frames, and writes `data/g1_movies_manifest.json`.
"""
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import av
from PIL import Image

OUT_W, OUT_H = 1280, 720
FPS = 24
N_FRAMES = 60
OUT_DIR = Path("exp_ocean_g1")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_ocean_warm_im(im: Image.Image):
    raw = im.tobytes()
    warm = 0
    mag = 0
    for i in range(0, len(raw), 3):
        r = raw[i]
        g = raw[i + 1]
        b = raw[i + 2]
        if r >= 40:
            mgb = g if g >= b else b
            if r > mgb * 1.15 and (r - mgb) >= 18:
                warm += 1
            if r >= 140 and b >= 140:
                mrb = r if r <= b else b
                if g <= mrb * 0.55:
                    mag += 1
    return warm, mag


def main():
    t0 = time.perf_counter()
    comp_dir = OUT_DIR / "layers/g1_composited_full"
    out_mp4 = OUT_DIR / "movies/g1_ocean_harbor_swimmer_f000_059_720p_unmarked.mp4"
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    imgs = []
    for f in range(N_FRAMES):
        im = Image.open(comp_dir / f"f{f:03d}.png").convert("RGB")
        imgs.append(im.resize((OUT_W, OUT_H), Image.Resampling.LANCZOS))

    with av.open(str(out_mp4), mode="w", options={"movflags": "faststart"}) as container:
        stream = container.add_stream("libx264", rate=FPS)
        stream.width = OUT_W
        stream.height = OUT_H
        stream.pix_fmt = "yuv420p"
        stream.options = {"crf": "17", "preset": "slow"}
        for im in imgs:
            vf = av.VideoFrame.from_image(im).reformat(width=OUT_W, height=OUT_H, format="yuv420p")
            for pkt in stream.encode(vf):
                container.mux(pkt)
        for pkt in stream.encode():
            container.mux(pkt)

    # Readback decode verification + pure-aquatic redline check on decoded YUV420P->RGB frames
    dec_frames = 0
    max_warm_px = 0
    max_mag_px = 0
    with av.open(str(out_mp4)) as c:
        for frame in c.decode(video=0):
            dec_frames += 1
            im_dec = frame.to_image().convert("RGB")
            w_px, m_px = check_ocean_warm_im(im_dec)
            if w_px > max_warm_px:
                max_warm_px = w_px
            if m_px > max_mag_px:
                max_mag_px = m_px

    if dec_frames != N_FRAMES:
        raise RuntimeError(f"Decoded frame count mismatch: {dec_frames} != {N_FRAMES}")
    if max_warm_px != 0 or max_mag_px != 0:
        raise RuntimeError(f"Decoded MP4 failed pure-aquatic check: warm={max_warm_px}, mag={max_mag_px}")

    manifest = {
        "schema": "starfire.ocean.g1.movies_manifest.v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "codec": "libx264 (yuv420p, crf=17, preset=slow, +faststart)",
        "movies": [
            {
                "file": out_mp4.name,
                "rel_path": str(out_mp4.relative_to(OUT_DIR)),
                "resolution": [OUT_W, OUT_H],
                "fps": FPS,
                "decoded_frames": dec_frames,
                "duration_sec": round(dec_frames / float(FPS), 4),
                "unmarked": True,
                "decoded_max_warm_px": max_warm_px,
                "decoded_max_magenta_px": max_mag_px,
                "pure_aquatic_pass": True,
                "bytes": out_mp4.stat().st_size,
                "sha256": sha256_file(out_mp4),
            }
        ],
    }
    (OUT_DIR / "data/g1_movies_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
