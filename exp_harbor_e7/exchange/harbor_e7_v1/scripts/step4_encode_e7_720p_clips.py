#!/usr/bin/env python3
"""
E7 Step 4: Encode unmarked 720p (1280x720) 24fps H.264 MP4 clips (60f = 2.50s) for BOTH
Cam_E0_Work and Cam_M1_Lookback from the lossless 1344x756 Step 3 composite cache via PyAV.

Usage (/opt/pyenv/shims/python3):
  /opt/pyenv/shims/python3 exp_harbor_e7/scripts/step4_encode_e7_720p_clips.py \
    --comp-cache /tmp/e7_comp_cache
"""

import argparse
import hashlib
import json
import time
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

import av
from PIL import Image

TARGET_W, TARGET_H = 1280, 720
FPS = 24
E7_FRAMES = 60


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def encode_seq(src_dir: Path, out_mp4: Path, n_frames: int = E7_FRAMES):
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    container = av.open(str(out_mp4), mode="w", format="mp4")
    stream = container.add_stream("libx264", rate=FPS)
    stream.width = TARGET_W
    stream.height = TARGET_H
    stream.pix_fmt = "yuv420p"
    stream.time_base = Fraction(1, FPS)
    stream.options = {"crf": "17", "preset": "slow", "profile": "high", "movflags": "+faststart"}

    for f in range(n_frames):
        im = Image.open(src_dir / f"f{f:03d}.png").convert("RGB").resize((TARGET_W, TARGET_H), Image.Resampling.LANCZOS)
        fr = av.VideoFrame.from_image(im)
        fr.pts = f
        for pkt in stream.encode(fr):
            container.mux(pkt)
    for pkt in stream.encode():
        container.mux(pkt)
    container.close()

    # Decode verification
    dec_n, dw, dh = 0, 0, 0
    with av.open(str(out_mp4)) as rd:
        vs = rd.streams.video[0]
        rate = float(vs.average_rate) if vs.average_rate else float(FPS)
        for fr in rd.decode(vs):
            if dec_n == 0:
                dw, dh = fr.width, fr.height
            dec_n += 1
        dur_s = round(dec_n / rate, 4)

    assert dec_n == n_frames and (dw, dh) == (TARGET_W, TARGET_H)
    return {
        "file": out_mp4.name,
        "relPath": f"movies/{out_mp4.name}",
        "decodedFrames": dec_n,
        "fps": FPS,
        "durationSec": dur_s,
        "resolution": [dw, dh],
        "unmarked": True,
        "bytes": out_mp4.stat().st_size,
        "sha256": sha256_file(out_mp4),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--comp-cache", type=Path, default=Path("/tmp/e7_comp_cache"))
    args = ap.parse_args()

    t0 = time.perf_counter()
    e7_dir = Path(__file__).resolve().parents[1]
    cache = args.comp_cache.resolve()
    mov_dir = e7_dir / "movies"

    clips = {
        "work_solo_60f": encode_seq(cache / "work", mov_dir / "e7_role2_work_f000_059_720p_unmarked.mp4"),
        "lookback_solo_60f": encode_seq(cache / "lookback", mov_dir / "e7_role2_lookback_f000_059_720p_unmarked.mp4"),
    }
    manifest = {
        "schema": "starfire.harbor.e7.movies_manifest.v1",
        "generatedAtUtc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "elapsedSec": round(time.perf_counter() - t0, 2),
        "clips": clips,
    }
    (e7_dir / "data/e7_movies_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"[E7 Step 4] Encoded 2 unmarked 720p MP4 clips in {manifest['elapsedSec']}s")
    for k, v in clips.items():
        print(f"  {k}: {v['file']} ({v['decodedFrames']}f, {v['durationSec']}s, {v['bytes']:,} B, sha256={v['sha256'][:12]})")


if __name__ == "__main__":
    main()
