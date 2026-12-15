#!/usr/bin/env python3
"""
M5 Step 3: Encode same-length unmarked 720p (1280x720) 24fps H.264 MP4 clips (f060..f161 = 102f = 4.25s)
directly from the 0-LSB-verified lossless 1344x756 cache, reading cut schedules from data/m5_cut_schedule.json.

Must be run with a Python environment providing PyAV (`av`) and Pillow (`PIL`), e.g.:
  /opt/pyenv/shims/python3 exp_harbor_m5/scripts/step3_encode_m5_720p_clips.py \
      --lossless-dir /tmp/m5_lossless_cache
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

CAM_TO_DIR = {
    "Cam_E0_Work": "work",
    "Cam_M1_Lookback": "lookback",
    "Cam_M4_Shelter": "shelter",
}

TARGET_W = 1280
TARGET_H = 720
FPS = 24


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def encode_clip(world_rows: list, cam_col: str, lossless_dir: Path, out_mp4: Path):
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    container = av.open(str(out_mp4), mode="w", format="mp4")
    stream = container.add_stream("libx264", rate=FPS)
    stream.width = TARGET_W
    stream.height = TARGET_H
    stream.pix_fmt = "yuv420p"
    stream.time_base = Fraction(1, FPS)
    stream.options = {
        "crf": "17",
        "preset": "slow",
        "profile": "high",
        "movflags": "+faststart",
    }

    for idx, row in enumerate(world_rows):
        wf = int(row["worldFrame"])
        cam = row[cam_col]
        src = lossless_dir / CAM_TO_DIR[cam] / f"f{wf:03d}.png"
        img = Image.open(src).convert("RGB").resize((TARGET_W, TARGET_H), Image.Resampling.LANCZOS)
        frame = av.VideoFrame.from_image(img)
        frame.pts = idx
        for pkt in stream.encode(frame):
            container.mux(pkt)

    for pkt in stream.encode():
        container.mux(pkt)
    container.close()

    # Decode verification via PyAV
    dec_count = 0
    dec_w = 0
    dec_h = 0
    with av.open(str(out_mp4)) as rd:
        vs = rd.streams.video[0]
        rate = float(vs.average_rate) if vs.average_rate else float(FPS)
        for fr in rd.decode(vs):
            if dec_count == 0:
                dec_w, dec_h = fr.width, fr.height
            dec_count += 1
        dur_s = round(dec_count / rate, 4)

    assert dec_count == len(world_rows), f"Decoded {dec_count} != {len(world_rows)}"
    assert (dec_w, dec_h) == (TARGET_W, TARGET_H), f"Resolution mismatch {dec_w}x{dec_h}"

    return {
        "file": out_mp4.name,
        "relPath": f"movies/{out_mp4.name}",
        "decodedFrames": dec_count,
        "fps": FPS,
        "durationSec": dur_s,
        "resolution": [dec_w, dec_h],
        "unmarked": True,
        "bytes": out_mp4.stat().st_size,
        "sha256": sha256_file(out_mp4),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lossless-dir", type=Path, default=Path("/tmp/m5_lossless_cache"))
    args = parser.parse_args()

    t0 = time.perf_counter()
    m5_dir = Path(__file__).resolve().parents[1]
    table = json.loads((m5_dir / "data/m5_world_frame_table.json").read_text(encoding="utf-8"))
    rows = table["frames"]
    assert len(rows) == 102 and rows[0]["worldFrame"] == 60 and rows[-1]["worldFrame"] == 161

    movies_dir = m5_dir / "movies"
    specs = [
        ("cutA_2cam", "cutA_cam", "m5_cutA_2cam_f060_161_720p_unmarked.mp4", "primary_pair_A_baseline_2cam"),
        ("cutB2_3cam_revised", "cutB2_cam", "m5_cutB2_3cam_f060_161_720p_unmarked.mp4", "primary_pair_B2_best_3cam"),
        ("cutB_tail_work_ablation", "cutB_tail_work_cam", "m5_cutB_tail_work_ablation_f060_161_720p_unmarked.mp4", "ablation_recommended_default_2cam"),
    ]

    results = {}
    for cut_id, col, fname, role in specs:
        info = encode_clip(rows, col, args.lossless_dir, movies_dir / fname)
        info["cutId"] = cut_id
        info["role"] = role
        results[cut_id] = info
        print(f"  Encoded {fname}: {info['decodedFrames']}f @ {info['fps']}fps ({info['durationSec']}s), {info['bytes']:,} B, sha256={info['sha256'][:12]}")

    manifest = {
        "schema": "starfire.harbor.m5.movies_manifest.v1",
        "generatedAtUtc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "honestyNotice": "Pre-encoded 720p unmarked editorial review MP4s from 0-LSB-verified M3/M4b composited frames. Do NOT represent real-time 3-camera runtime/GPU performance.",
        "primaryPair": ["cutA_2cam", "cutB2_3cam_revised"],
        "ablationCompanion": "cutB_tail_work_ablation",
        "elapsedSec": round(time.perf_counter() - t0, 2),
        "clips": results,
    }
    out_meta = m5_dir / "data/m5_movies_manifest.json"
    out_meta.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[M5 Step 3] Encoded all 3 clips in {manifest['elapsedSec']}s -> {out_meta.relative_to(m5_dir)}")


if __name__ == "__main__":
    main()
