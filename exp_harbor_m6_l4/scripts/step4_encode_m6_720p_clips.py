#!/usr/bin/env python3
"""
Starfire Experiment M6-L4 — Step 4:
Uses PyAV (/opt/pyenv/shims/python3) to:
  1. Extract 24 locked L3 Work frames (f060..f083 from M5 cutA unmarked 720p MP4) and 24 locked
     L3 Shelter frames (f111..f134 from M4b Tier C unmarked MP4) into replay/frames/l3_work/ and
     replay/frames/l3_shelter/ (1280x720) for offline L3->L4 interactive cut review.
  2. Encode TWO unmarked 1280x720 24fps H.264 MP4 clips (yuv420p, crf=17, preset=slow, +faststart):
       - movies/m6_l4_warehouse_f000_059_720p_unmarked.mp4   (60f, 2.50s)
       - movies/m6_l3_to_l4_transition_720p_unmarked.mp4    (108f, 4.50s: 24f L3 Work -> 24f L3 Shelter -> 60f L4 Warehouse)
  3. Read back both MP4s with PyAV to verify exact decoded frame counts & SHA-256, and save
     data/m6_movies_manifest.json and data/m6_l3_to_l4_schedule.json.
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
OUT_DIR = Path("exp_harbor_m6_l4")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def extract_mp4_frames(mp4_path: Path, count: int, dst_dir: Path, start_idx: int = 0) -> list[Image.Image]:
    dst_dir.mkdir(parents=True, exist_ok=True)
    imgs = []
    with av.open(str(mp4_path)) as c:
        stream = c.streams.video[0]
        for idx, frame in enumerate(c.decode(stream)):
            if idx < start_idx:
                continue
            if len(imgs) >= count:
                break
            im = frame.to_image().convert("RGB")
            if im.size != (OUT_W, OUT_H):
                im = im.resize((OUT_W, OUT_H), Image.Resampling.LANCZOS)
            out_p = dst_dir / f"f{len(imgs):03d}.jpg"
            im.save(out_p, quality=92, subsampling=0)
            imgs.append(im)
    if len(imgs) != count:
        raise RuntimeError(f"Expected {count} frames from {mp4_path}, got {len(imgs)}")
    return imgs


def encode_mp4(images: list[Image.Image], out_path: Path) -> dict:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with av.open(str(out_path), mode="w", options={"movflags": "faststart"}) as container:
        stream = container.add_stream("libx264", rate=FPS)
        stream.width = OUT_W
        stream.height = OUT_H
        stream.pix_fmt = "yuv420p"
        stream.options = {"crf": "17", "preset": "slow"}
        for im in images:
            if im.size != (OUT_W, OUT_H):
                im = im.resize((OUT_W, OUT_H), Image.Resampling.LANCZOS)
            vf = av.VideoFrame.from_image(im).reformat(width=OUT_W, height=OUT_H, format="yuv420p")
            for pkt in stream.encode(vf):
                container.mux(pkt)
        for pkt in stream.encode():
            container.mux(pkt)

    # Decode verification
    dec = 0
    with av.open(str(out_path)) as c:
        for _ in c.decode(video=0):
            dec += 1
    if dec != len(images):
        raise RuntimeError(f"Decode count mismatch for {out_path}: {dec} != {len(images)}")
    return {
        "file": out_path.name,
        "rel_path": str(out_path.relative_to(OUT_DIR)),
        "resolution": [OUT_W, OUT_H],
        "fps": FPS,
        "decoded_frames": dec,
        "duration_sec": round(dec / float(FPS), 4),
        "unmarked": True,
        "bytes": out_path.stat().st_size,
        "sha256": sha256_file(out_path),
    }


def main():
    t0 = time.perf_counter()

    # 1. Extract locked upstream L3 Work (f060..f083 = 24f) & L3 Shelter (f111..f134 = 24f)
    m5_work_mp4 = Path("exp_harbor_m5/exchange/harbor_m5_v1/movies/m5_cutA_2cam_f060_161_720p_unmarked.mp4")
    m4b_sh_mp4 = Path("exp_harbor_m4b/exchange/shelter_m4b_v1/movies/m4b_tierC_ship_water_worker_f111_161_unmarked.mp4")

    l3_work_imgs = extract_mp4_frames(m5_work_mp4, 24, OUT_DIR / "replay/frames/l3_work", start_idx=0)
    l3_shelter_imgs = extract_mp4_frames(m4b_sh_mp4, 24, OUT_DIR / "replay/frames/l3_shelter", start_idx=0)

    # 2. Load 60 lossless full-res L4 frames (downscaled cleanly to 1280x720 Lanczos)
    l4_imgs = []
    for f in range(60):
        im = Image.open(OUT_DIR / f"layers/l4_composited_full/f{f:03d}.png").convert("RGB")
        l4_imgs.append(im.resize((OUT_W, OUT_H), Image.Resampling.LANCZOS))

    # 3. Encode both unmarked 720p MP4s
    m_l4 = encode_mp4(l4_imgs, OUT_DIR / "movies/m6_l4_warehouse_f000_059_720p_unmarked.mp4")
    m_tr = encode_mp4(l3_work_imgs + l3_shelter_imgs + l4_imgs, OUT_DIR / "movies/m6_l3_to_l4_transition_720p_unmarked.mp4")

    # 4. Write schedule & movies manifests
    schedule = {
        "schema": "starfire.harbor.m6_l4.l3_to_l4_schedule.v1",
        "fps": FPS,
        "total_frames": 108,
        "duration_sec": 4.5,
        "segments": [
            {
                "id": "L3_Work",
                "camera": "Cam_E0_Work",
                "clip_frame_range": [0, 23],
                "upstream_world_frames": [60, 83],
                "time_sec_range": [0.0, 1.0],
                "frame_dir": "frames/l3_work",
                "note": "Locked M5/M3 L3 outdoor jetty carry — establishes E5 porter costume, E0_Wooden_Crate scale & SUN_DIR=(0.551,-0.521,0.652).",
            },
            {
                "id": "L3_Shelter",
                "camera": "Cam_M4_Shelter",
                "clip_frame_range": [24, 47],
                "upstream_world_frames": [111, 134],
                "time_sec_range": [1.0, 2.0],
                "frame_dir": "frames/l3_shelter",
                "note": "Locked M4b L3 right-bank timber shelter view — establishes 4-post shelter, stone quay, turquoise river & bridge visible outside L4 window.",
            },
            {
                "id": "L4_Warehouse",
                "camera": "Cam_L4_Warehouse",
                "clip_frame_range": [48, 107],
                "l4_local_frames": [0, 59],
                "time_sec_range": [2.0, 4.5],
                "frame_dir": "frames/l4",
                "store_event_clip_frame": 48 + 38,
                "store_event_l4_frame": 38,
                "note": "New M6-L4 harbor warehouse interior — porter crosses sunlit doorway threshold behind FG timber post, smoothly enters cool interior shadow, sets crate flush on wooden cargo bench (f038 / clip f086), and looks back toward sunlit harbor.",
            },
        ],
    }
    (OUT_DIR / "data/m6_l3_to_l4_schedule.json").write_text(json.dumps(schedule, indent=2, ensure_ascii=False) + "\n")

    manifest = {
        "schema": "starfire.harbor.m6_l4.movies_manifest.v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "honesty_notice": "Pre-encoded 720p unmarked editorial review MP4s from 0-LSB-verified composited frames. Do NOT represent real-time GPU framerate.",
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "clips": {
            "l4_warehouse_only": m_l4,
            "l3_to_l4_transition": m_tr,
        },
    }
    (OUT_DIR / "data/m6_movies_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
