#!/usr/bin/env python3
"""
Starfire Experiment R3 — Step 5:
Encodes TWO unmarked 1280x720 24fps H.264 MP4 showcase clips using PyAV (`/opt/pyenv/shims/python3`,
pure PIL + PyAV — NO numpy dependency):
  1. `movies/r3_harbor_carry_handoff_60f_720p24_unmarked.mp4`
     (L3 Bronze Harbor 60f Carry -> Crate Handoff -> Spore Signal -> Empty Return, unmarked 720p24)
  2. `movies/r3_closeup_turntable_and_states_720p24_unmarked.mp4`
     (Close-Up Orbiting Daylight Showcase of 3 Communication States & Zero-Swim ORCO F3+AO, unmarked 720p24)
Verifies exact 60 decoded frames on each MP4 and writes `data/r3_movies_manifest.json`.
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
R3_DIR = Path("exp_species_r3_botanical")
CLOSEUP_CLIP_DIR = Path("/tmp/r3_closeup_clip")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def encode_and_verify(frame_paths, out_mp4: Path, desc: str):
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    imgs = [Image.open(p).convert("RGB").resize((OUT_W, OUT_H), Image.Resampling.LANCZOS) for p in frame_paths]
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

    dec_frames = 0
    w_dec, h_dec = 0, 0
    with av.open(str(out_mp4)) as c:
        for frame in c.decode(video=0):
            dec_frames += 1
            w_dec, h_dec = frame.width, frame.height

    if dec_frames != N_FRAMES or (w_dec, h_dec) != (OUT_W, OUT_H):
        raise RuntimeError(f"{out_mp4.name}: decoded {dec_frames}f {w_dec}x{h_dec} != {N_FRAMES}f {OUT_W}x{OUT_H}")

    return {
        "file": out_mp4.name,
        "rel_path": str(out_mp4.relative_to(R3_DIR)),
        "description": desc,
        "resolution": [w_dec, h_dec],
        "fps": FPS,
        "decoded_frames": dec_frames,
        "duration_sec": round(dec_frames / float(FPS), 4),
        "unmarked": True,
        "bytes": out_mp4.stat().st_size,
        "sha256": sha256_file(out_mp4),
    }


def main():
    t0 = time.perf_counter()
    solo_paths = [R3_DIR / f"layers/r3_composited_solo/f{f:03d}.png" for f in range(N_FRAMES)]
    close_paths = [CLOSEUP_CLIP_DIR / f"f{f:03d}.png" for f in range(N_FRAMES)]

    m1 = encode_and_verify(
        solo_paths,
        R3_DIR / "movies/r3_harbor_carry_handoff_60f_720p24_unmarked.mp4",
        "L3 Bronze River Harbor 60f Carry -> Crate Handoff -> Spore Signal -> Empty Return, unmarked 720p24",
    )
    m2 = encode_and_verify(
        close_paths,
        R3_DIR / "movies/r3_closeup_turntable_and_states_720p24_unmarked.mp4",
        "Close-Up Orbiting Daylight Showcase of 3 Non-Facial Comm States & Rest-Locked ORCO F3+AO, unmarked 720p24",
    )

    manifest = {
        "schema": "starfire.species.r3.movies_manifest.v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "codec": "libx264 (yuv420p, crf=17, preset=slow, +faststart)",
        "movies": [m1, m2],
    }
    (R3_DIR / "data/r3_movies_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
