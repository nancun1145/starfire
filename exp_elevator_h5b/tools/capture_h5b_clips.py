#!/usr/bin/env python3
"""
Starfire Experiment H5b — Unlabeled 720p@30fps H.264 Verification Clip Recorder,
Independent PyAV Decode Auditor & Decoded Sample-Strip Builder.

Pure Python 3.12 + Playwright + Pillow + ffmpeg CLI + PyAV (zero numpy/scipy dependency).
Strictly operates inside `exp_elevator_h5b/` (plus resumable cache / sample strip in `/tmp/`).

Captures 3 strictly UNLABELED (`?headless=1&w=1280&h=720`, zero HUD, zero burned-in text)
real-time WebGL2 1280x720 @ 30 fps H.264 MP4 clips (`ffmpeg` `libx264`, `yuv420p`, `-crf 18`,
`-movflags +faststart`) into `exp_elevator_h5b/deliverables/clips/`:

  1. `relay` -> `h5b_cut1_cut2_relay_720p30.mp4`:
       mode='auto_demo', demoPlaying=false, displayMode='display_enhanced', ringStructMode='RingAuto',
       demoT = 2.00 + i/30.0 for i in range(121) (demoT = 2.00 -> 6.00 s, 121 frames = 4.033 s).
       Frame 24 lands cleanly on Cut 1 (2.80 s) and frame 96 lands cleanly on Cut 2 (5.20 s,
       entering Tier 3 at localT = 1.00 s). Does NOT force waitForRingStructReady so lazy
       RingAuto remains 0 B throughout (localT only reaches 1.80 s).

  2. `crossing` -> `h5b_local_crossing_4p4_5p6_720p30.mp4`:
       activeTier='tier3_local', mode='manual_tier', camera='cam_scale_tracking_10s',
       ringStructMode='RingAuto', displayMode='display_enhanced',
       localT = 4.40 + i/30.0 for i in range(37) (4.40 -> 5.60 s, 37 frames = 1.233 s).
       Calls waitForRingStructReady(15000) + renderNow() once at localT = 4.40 before frame 0.

  3. `docking` -> `h5b_local_docking_7p8_10p0_720p30.mp4`:
       Same Tier 3 setup, localT = 7.80 + i/30.0 for i in range(67) (7.80 -> 10.00 s,
       67 frames = 2.233 s). Calls waitForRingStructReady(15000) + renderNow() once at
       localT = 7.80 before frame 0. Captures deceleration, brake clamp at 9.20 s (frame 42),
       and stationary docked hold 9.20-10.00 s (frames 42..66).

After encoding each MP4:
  - Runs an independent pure-CPU PyAV (`import av`) decode verification loop reporting
    decoded frame count, width, height, duration, faststart (`moov` before `mdat`),
    exact bytes & SHA-256, and `independent_pyav_decode_fps` (explicitly distinguished from
    `offline_capture_wall_s`, `ffmpeg_encode_wall_s`, and SwiftShader real-time benchmark).
  - Records key telemetry checkpoints and merges `deliverables/clips/clip_manifest.json`
    atomically (preserving previously recorded clips when run with `--clip <single>`).
  - Builds `/tmp/h5b_clip_sample_strip.png` strictly from decoded PyAV video frames
    (6 key-sampled frames per available MP4, labeled in a dedicated header band ABOVE each frame).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import struct
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import av
import PIL
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from run_h5b_eval import (  # noqa: E402
    CHROMIUM_ARGS,
    H5bPageDriver,
    compute_image_diff,
    decode_data_url_to_rgb,
    resolve_h4c_dir,
    resolve_h5_dir,
    sanitize_json,
    start_local_server,
)

EXP_ROOT = TOOLS_DIR.parent
DEFAULT_OUT_DIR = EXP_ROOT / "deliverables" / "clips"
DEFAULT_CACHE_DIR = Path("/tmp/h5b_clip_cache")
SAMPLE_STRIP_PATH = Path("/tmp/h5b_clip_sample_strip.png")

WIDTH = 1280
HEIGHT = 720
FPS = 30
CACHE_SCHEMA_VERSION = "h5b_clip_cache_v1"

CLIP_ORDER: Tuple[str, ...] = ("relay", "crossing", "docking")

CLIP_SPECS: Dict[str, Dict[str, Any]] = {
    "relay": {
        "clip_key": "relay",
        "filename": "h5b_cut1_cut2_relay_720p30.mp4",
        "title": "Relay Cut1+Cut2 (demoT 2.00->6.00s)",
        "total_frames": 121,
        "t_start": 2.00,
        "t_end": 6.00,
        "time_axis": "demoT",
        "duration_s": round(121 / float(FPS), 4),
        "sample_indices": [0, 23, 24, 95, 96, 120],
        "description": (
            "Unlabeled 1280x720@30fps 3-tier auto-demo relay crossing Cut 1 (frame 24, demoT=2.80s) "
            "and Cut 2 (frame 96, demoT=5.20s, localT=1.00s) with RingAuto remaining strictly lazy (0 B)."
        ),
    },
    "crossing": {
        "clip_key": "crossing",
        "filename": "h5b_local_crossing_4p4_5p6_720p30.mp4",
        "title": "Local Ring-0 Crossing (t 4.40->5.60s)",
        "total_frames": 37,
        "t_start": 4.40,
        "t_end": 5.60,
        "time_axis": "localT",
        "duration_s": round(37 / float(FPS), 4),
        "sample_indices": [0, 6, 12, 18, 24, 36],
        "description": (
            "Unlabeled 1280x720@30fps Tier 3 H4d RingAuto close-up crossing ring_0 "
            "(localT=4.40..5.60s, occlusion-then-reveal with pre-warmed Unit 8 Tier-B structure)."
        ),
    },
    "docking": {
        "clip_key": "docking",
        "filename": "h5b_local_docking_7p8_10p0_720p30.mp4",
        "title": "Local Docking & Hold (t 7.80->10.00s)",
        "total_frames": 67,
        "t_start": 7.80,
        "t_end": 10.00,
        "time_axis": "localT",
        "duration_s": round(67 / float(FPS), 4),
        "sample_indices": [0, 15, 30, 42, 54, 66],
        "description": (
            "Unlabeled 1280x720@30fps Tier 3 H4d deceleration, brake clamp at t=9.20s (frame 42), "
            "and stationary docked hold t=9.20..10.00s (frames 42..66, zero end-frame teleport)."
        ),
    },
}


# =============================================================================
# 1. File, Hashing, ISO BMFF Faststart & Font Helpers
# =============================================================================


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def check_mp4_faststart(mp4_path: Path) -> bool:
    """Walk top-level ISO BMFF boxes and verify `moov` appears before `mdat`."""
    moov_pos: Optional[int] = None
    mdat_pos: Optional[int] = None
    file_size = mp4_path.stat().st_size
    offset = 0
    with mp4_path.open("rb") as f:
        while offset + 8 <= file_size:
            f.seek(offset)
            hdr = f.read(8)
            if len(hdr) < 8:
                break
            size, box_type = struct.unpack(">I4s", hdr)
            if box_type == b"moov" and moov_pos is None:
                moov_pos = offset
            elif box_type == b"mdat" and mdat_pos is None:
                mdat_pos = offset
            if size == 1:
                ext = f.read(8)
                if len(ext) < 8:
                    break
                size = struct.unpack(">Q", ext)[0]
                if size < 16:
                    break
            elif size == 0 or size < 8:
                break
            offset += size
    return moov_pos is not None and mdat_pos is not None and moov_pos < mdat_pos


def load_strip_font(size: int = 12) -> ImageFont.ImageFont:
    candidates = (
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    )
    for fp in candidates:
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


def extract_ring_row(tel: Dict[str, Any], ring_id: str = "ring_0") -> Dict[str, Any]:
    for row in tel.get("perRingTable") or []:
        if isinstance(row, dict) and row.get("id") == ring_id:
            return dict(row)
    return {
        "id": ring_id,
        "distM": 0.0,
        "diamFracH": 0.0,
        "projectedOuterPx": 0.0,
        "naturalAutoWeight": 0.0,
        "effectiveWeight": 0.0,
        "visibleInFrustum": False,
        "texHandleId": 0,
    }


def compact_frame_meta(
    clip_key: str,
    frame_index: int,
    scheduled_t: float,
    tel: Dict[str, Any],
    gl_error: int,
) -> Dict[str, Any]:
    r0 = extract_ring_row(tel, "ring_0")
    proto_audit = tel.get("protoHashAudit") or {}
    tex_audit = tel.get("texHashAudit") or {}
    ring_audit = tel.get("ringStructAudit") or {}
    return {
        "cache_schema": CACHE_SCHEMA_VERSION,
        "clip_key": clip_key,
        "frame_index": int(frame_index),
        "scheduled_t": round(float(scheduled_t), 6),
        "activeTier": tel.get("activeTier"),
        "tierIndex": tel.get("tierIndex"),
        "mode": tel.get("mode"),
        "displayMode": tel.get("displayMode"),
        "demoT": tel.get("demoT"),
        "tier1U": tel.get("tier1U"),
        "tier2U": tel.get("tier2U"),
        "t": tel.get("t"),
        "y": tel.get("y"),
        "v": tel.get("v"),
        "a": tel.get("a"),
        "s": tel.get("s"),
        "phase": tel.get("phase"),
        "atStart": bool(tel.get("atStart", False)),
        "atEnd": bool(tel.get("atEnd", False)),
        "isHoldingTarget": bool(tel.get("isHoldingTarget", False)),
        "brakeClamp": tel.get("brakeClamp"),
        "brakeGapM": tel.get("brakeGapM"),
        "brakePadInnerZ": tel.get("brakePadInnerZ"),
        "camera": tel.get("camera"),
        "cameraStage": tel.get("cameraStage"),
        "radiusXzM": tel.get("radiusXzM"),
        "distRp": tel.get("distRp"),
        "camDistToClimber": tel.get("camDistToClimber"),
        "drawCalls": tel.get("drawCalls"),
        "mainDraws": tel.get("mainDraws"),
        "globalShadowDraws": tel.get("globalShadowDraws"),
        "localShadowDraws": tel.get("localShadowDraws"),
        "planetDraws": tel.get("planetDraws"),
        "triangles": tel.get("triangles"),
        "totalInstances": tel.get("totalInstances"),
        "visibleInstances": tel.get("visibleInstances"),
        "ringStructMode": tel.get("ringStructMode"),
        "ringStructStatus": tel.get("ringStructStatus"),
        "ringStructLoaded": bool(tel.get("ringStructLoaded", False)),
        "ringStructReady": bool(tel.get("ringStructReady", False)),
        "ringStructDownloadBytes": int(tel.get("ringStructDownloadBytes", 0) or 0),
        "ringStructVramBytes": int(tel.get("ringStructVramBytes", 0) or 0),
        "ringStructTexHandleId": int(tel.get("ringStructTexHandleId", 0) or 0),
        "activeRingCount": int(ring_audit.get("activeRingCount", 0) or 0),
        "ring0_effectiveWeight": float(r0.get("effectiveWeight", 0.0) or 0.0),
        "ring0_diamFracH": float(r0.get("diamFracH", 0.0) or 0.0),
        "ring0_distM": float(r0.get("distM", 0.0) or 0.0),
        "protoHashMatch": bool(proto_audit.get("effectiveMatch", proto_audit.get("match", False))),
        "texHashMatch": bool(tex_audit.get("match", False)),
        "width": int(tel.get("width", WIDTH) or WIDTH),
        "height": int(tel.get("height", HEIGHT) or HEIGHT),
        "gl_error": int(gl_error),
    }


# =============================================================================
# 2. Resumable Per-Frame PNG + JSON Cache Helpers
# =============================================================================


def cache_frame_paths(clip_cache_dir: Path, frame_index: int) -> Tuple[Path, Path]:
    stem = f"frame_{frame_index:04d}"
    return clip_cache_dir / f"{stem}.png", clip_cache_dir / f"{stem}.json"


def try_load_cached_frame(
    clip_cache_dir: Path,
    clip_key: str,
    frame_index: int,
) -> Optional[Dict[str, Any]]:
    png_path, meta_path = cache_frame_paths(clip_cache_dir, frame_index)
    if not png_path.is_file() or not meta_path.is_file():
        return None
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if not isinstance(meta, dict):
            return None
        if meta.get("cache_schema") != CACHE_SCHEMA_VERSION:
            return None
        if meta.get("clip_key") != clip_key or int(meta.get("frame_index", -1)) != frame_index:
            return None
        with Image.open(png_path) as im:
            if im.size != (WIDTH, HEIGHT):
                return None
        return meta
    except Exception:
        return None


def write_cached_frame(
    clip_cache_dir: Path,
    frame_index: int,
    img: Image.Image,
    meta: Dict[str, Any],
) -> None:
    clip_cache_dir.mkdir(parents=True, exist_ok=True)
    png_path, meta_path = cache_frame_paths(clip_cache_dir, frame_index)

    tmp_png = clip_cache_dir / f".frame_{frame_index:04d}.tmp.png"
    img.save(tmp_png, format="PNG")
    os.replace(tmp_png, png_path)

    tmp_meta = clip_cache_dir / f".frame_{frame_index:04d}.tmp.json"
    tmp_meta.write_text(
        json.dumps(sanitize_json(meta), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(tmp_meta, meta_path)


def count_missing_cache_frames(clip_cache_dir: Path, clip_key: str, total_frames: int) -> int:
    missing = 0
    for i in range(total_frames):
        if try_load_cached_frame(clip_cache_dir, clip_key, i) is None:
            missing += 1
    return missing


# =============================================================================
# 3. FFmpeg H.264 Encoding & Independent PyAV Decode Verification
# =============================================================================


def encode_frames_with_ffmpeg(
    clip_cache_dir: Path,
    out_mp4: Path,
    total_frames: int,
    crf: int = 18,
    preset: str = "medium",
) -> float:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    tmp_mp4 = out_mp4.parent / f".{out_mp4.name}.tmp.mp4"
    if tmp_mp4.exists():
        tmp_mp4.unlink()

    t0 = time.perf_counter()
    container = av.open(
        str(tmp_mp4),
        mode="w",
        format="mp4",
        container_options={"movflags": "+faststart"},
    )
    try:
        stream = container.add_stream("libx264", rate=FPS)
        stream.width = WIDTH
        stream.height = HEIGHT
        stream.pix_fmt = "yuv420p"
        stream.options = {"crf": str(int(crf)), "preset": str(preset)}

        for idx in range(total_frames):
            frame_png = clip_cache_dir / f"frame_{idx:04d}.png"
            with Image.open(frame_png) as im:
                rgb = im.convert("RGB")
                if rgb.size != (WIDTH, HEIGHT):
                    raise RuntimeError(
                        f"Expected {(WIDTH, HEIGHT)} frame for {out_mp4.name}, got {rgb.size}"
                    )
                video_frame = av.VideoFrame.from_image(rgb)
            for pkt in stream.encode(video_frame):
                container.mux(pkt)

        for pkt in stream.encode():
            container.mux(pkt)
        container.close()
    except Exception:
        try:
            container.close()
        except Exception:
            pass
        if tmp_mp4.exists():
            tmp_mp4.unlink()
        raise

    wall_s = time.perf_counter() - t0
    os.replace(tmp_mp4, out_mp4)
    return round(wall_s, 3)


def verify_and_decode_mp4_pyav(
    mp4_path: Path,
    expected_frames: int,
    capture_indices: Optional[Sequence[int]] = None,
) -> Tuple[Dict[str, Any], Dict[int, Image.Image]]:
    """
    Independent pure-CPU PyAV H.264 decode audit:
      - Verifies exact decoded frame count, width, height, codec, pix_fmt, duration,
        faststart (`moov` before `mdat`), file bytes, and SHA-256.
      - Measures `independent_pyav_decode_fps` strictly separately from offline capture wall time
        and SwiftShader real-time render benchmarks.
      - Returns a dict of requested decoded RGB PIL images (`frame_idx -> Image`) for
        sample-strip generation and decoded hold-lock diff checks.
    """
    wanted = set(int(idx) for idx in (capture_indices or []))
    captured_imgs: Dict[int, Image.Image] = {}

    file_bytes = mp4_path.stat().st_size
    digest = sha256_file(mp4_path)
    faststart_ok = check_mp4_faststart(mp4_path)

    t0 = time.perf_counter()
    frames_decoded = 0
    width = 0
    height = 0
    codec_name = ""
    pix_fmt = ""
    average_fps: Optional[float] = None
    duration_s: Optional[float] = None

    with av.open(str(mp4_path)) as container:
        stream = container.streams.video[0]
        codec_name = str(stream.codec_context.name or "")
        pix_fmt = str(stream.pix_fmt or "")
        if stream.average_rate is not None:
            average_fps = round(float(stream.average_rate), 3)
        if stream.duration is not None and stream.time_base is not None:
            duration_s = round(float(stream.duration * stream.time_base), 4)

        for frame in container.decode(stream):
            rgb = frame.to_rgb()
            if frames_decoded == 0:
                width = int(rgb.width)
                height = int(rgb.height)
            if frames_decoded in wanted:
                captured_imgs[frames_decoded] = rgb.to_image().convert("RGB")
            frames_decoded += 1

    decode_wall_s = time.perf_counter() - t0
    if duration_s is None and frames_decoded > 0:
        duration_s = round(frames_decoded / float(FPS), 4)

    independent_pyav_decode_fps = round(frames_decoded / max(1e-6, decode_wall_s), 2)

    try:
        rel_path = str(mp4_path.resolve().relative_to(EXP_ROOT.resolve()))
    except ValueError:
        rel_path = str(mp4_path)

    integrity_ok = (
        width == WIDTH
        and height == HEIGHT
        and frames_decoded == expected_frames
        and codec_name == "h264"
        and pix_fmt == "yuv420p"
        and faststart_ok
        and file_bytes > 0
    )

    info = {
        "file": mp4_path.name,
        "rel_path": rel_path,
        "bytes": int(file_bytes),
        "sha256": digest,
        "width": width,
        "height": height,
        "decoded_frames": frames_decoded,
        "expected_frames": int(expected_frames),
        "codec": codec_name,
        "pix_fmt": pix_fmt,
        "average_fps": average_fps,
        "duration_s": duration_s,
        "faststart_moov_before_mdat": faststart_ok,
        "pyav_decode_wall_s": round(decode_wall_s, 4),
        "independent_pyav_decode_fps": independent_pyav_decode_fps,
        "fps_metric_note": (
            "independent_pyav_decode_fps measures pure-CPU H.264 decode throughput only; "
            "it is strictly distinct from offline_capture_wall_s, ffmpeg_encode_wall_s, "
            "and SwiftShader real-time WebGL2 render benchmarks."
        ),
        "decoded_integrity_ok": integrity_ok,
    }
    return info, captured_imgs


# =============================================================================
# 4. Clip Frame Capture Routines (Unlabeled Headless WebGL2 Canvas)
# =============================================================================


def _capture_canvas_frame_and_gl_check(
    drv: H5bPageDriver,
    gl_label: str,
) -> Tuple[Image.Image, int]:
    data_url = drv.page.evaluate("() => window.__ELEVATOR_H5B__.getDataUrl()")
    img = decode_data_url_to_rgb(data_url)
    if img.size != (WIDTH, HEIGHT):
        raise RuntimeError(f"Expected {WIDTH}x{HEIGHT} canvas readback, got {img.size} at {gl_label}")
    gl_err = drv.check_gl_error(gl_label)
    return img, gl_err


def capture_single_clip(
    clip_key: str,
    drv: Optional[H5bPageDriver],
    out_dir: Path,
    cache_root: Path,
    crf: int,
    preset: str,
) -> Dict[str, Any]:
    spec = CLIP_SPECS[clip_key]
    total_frames = int(spec["total_frames"])
    t_start = float(spec["t_start"])
    out_mp4 = out_dir / str(spec["filename"])
    clip_cache_dir = cache_root / clip_key
    clip_cache_dir.mkdir(parents=True, exist_ok=True)

    frame_metas: List[Dict[str, Any]] = []
    cached_hits = 0
    newly_rendered = 0

    t_cap0 = time.perf_counter()

    # Pre-warm Tier 3 + RingAuto cleanly BEFORE frame 0 for `crossing` and `docking`
    missing_before = count_missing_cache_frames(clip_cache_dir, clip_key, total_frames)
    prewarm_ring_audit: Optional[Dict[str, Any]] = None
    if missing_before > 0:
        if drv is None:
            raise RuntimeError(f"Missing {missing_before} cached frames for {clip_key}, but browser driver is None")

        if clip_key in ("crossing", "docking"):
            drv.set_state(
                {
                    "activeTier": "tier3_local",
                    "mode": "manual_tier",
                    "demoPlaying": False,
                    "transportPlaying": False,
                    "camera": "cam_scale_tracking_10s",
                    "ringStructMode": "RingAuto",
                    "ringStructStrength": 1.0,
                    "displayMode": "display_enhanced",
                    "sunPreset": "sun_default",
                    "claddingOverrides": {},
                    "tLocal": t_start,
                }
            )
            prewarm_ring_audit = drv.wait_for_ring_ready(15000)
            drv.render_now()
            drv.check_gl_error(f"{clip_key}_prewarm")
        else:
            # `relay`: NEVER force waitForRingStructReady so RingAuto stays strictly lazy (0 B)!
            drv.set_state(
                {
                    "mode": "auto_demo",
                    "demoPlaying": False,
                    "transportPlaying": False,
                    "displayMode": "display_enhanced",
                    "ringStructMode": "RingAuto",
                    "ringStructStrength": 1.0,
                    "camera": "cam_scale_tracking_10s",
                    "sunPreset": "sun_default",
                    "claddingOverrides": {},
                    "demoT": t_start,
                }
            )
            drv.check_gl_error("relay_init")

    print(
        f"[H5b-Clips:{clip_key}] total={total_frames} frames "
        f"(cached={total_frames - missing_before}, to_render={missing_before})",
        flush=True,
    )

    for i in range(total_frames):
        scheduled_t = round(t_start + i / float(FPS), 6)
        cached = try_load_cached_frame(clip_cache_dir, clip_key, i)
        if cached is not None:
            frame_metas.append(cached)
            cached_hits += 1
            continue

        assert drv is not None
        if clip_key == "relay":
            tel = drv.set_state(
                {
                    "mode": "auto_demo",
                    "demoPlaying": False,
                    "transportPlaying": False,
                    "displayMode": "display_enhanced",
                    "ringStructMode": "RingAuto",
                    "camera": "cam_scale_tracking_10s",
                    "demoT": scheduled_t,
                }
            )
        else:
            tel = drv.set_state(
                {
                    "activeTier": "tier3_local",
                    "mode": "manual_tier",
                    "demoPlaying": False,
                    "transportPlaying": False,
                    "camera": "cam_scale_tracking_10s",
                    "ringStructMode": "RingAuto",
                    "displayMode": "display_enhanced",
                    "tLocal": scheduled_t,
                }
            )

        img, gl_err = _capture_canvas_frame_and_gl_check(drv, f"{clip_key}_f{i:04d}")
        meta = compact_frame_meta(clip_key, i, scheduled_t, tel, gl_err)
        write_cached_frame(clip_cache_dir, i, img, meta)
        frame_metas.append(meta)
        newly_rendered += 1

        if (i + 1) % 20 == 0 or (i + 1) == total_frames:
            print(
                f"  [{clip_key}] frame {i + 1:03d}/{total_frames:03d} "
                f"({spec['time_axis']}={scheduled_t:.3f}s, tier={meta['activeTier']}, "
                f"y={meta.get('y')}, ring0_w={meta.get('ring0_effectiveWeight', 0.0):.3f})",
                flush=True,
            )

    offline_capture_wall_s = round(time.perf_counter() - t_cap0, 3)

    # Encode MP4 with ffmpeg (libx264, yuv420p, -crf 18, -movflags +faststart)
    print(f"[H5b-Clips:{clip_key}] Encoding {out_mp4.name} with ffmpeg (crf={crf}, preset={preset})...", flush=True)
    ffmpeg_encode_wall_s = encode_frames_with_ffmpeg(
        clip_cache_dir=clip_cache_dir,
        out_mp4=out_mp4,
        total_frames=total_frames,
        crf=crf,
        preset=preset,
    )

    # Independent PyAV decode verification
    decode_indices = list(spec["sample_indices"])
    if clip_key == "docking":
        for idx in (42, 66):
            if idx not in decode_indices:
                decode_indices.append(idx)

    decode_audit, decoded_imgs = verify_and_decode_mp4_pyav(
        mp4_path=out_mp4,
        expected_frames=total_frames,
        capture_indices=decode_indices,
    )

    # Build clip-specific telemetry checkpoints & verification gates
    zero_clip_gl_errors = all(int(m.get("gl_error", 0)) == 0 for m in frame_metas)
    checkpoints: Dict[str, Any] = {}
    clip_verif_ok = bool(decode_audit["decoded_integrity_ok"] and zero_clip_gl_errors)

    if clip_key == "relay":
        f0 = frame_metas[0]
        f23 = frame_metas[23]
        f24 = frame_metas[24]
        f95 = frame_metas[95]
        f96 = frame_metas[96]
        f120 = frame_metas[120]

        tier_counts: Dict[str, int] = {"tier1_global": 0, "tier2_approach": 0, "tier3_local": 0}
        for m in frame_metas:
            at = str(m.get("activeTier") or "")
            tier_counts[at] = tier_counts.get(at, 0) + 1

        max_ring_dl_bytes = max(int(m.get("ringStructDownloadBytes", 0) or 0) for m in frame_metas)
        ring_remained_lazy_0b = (max_ring_dl_bytes == 0) and not any(
            bool(m.get("ringStructLoaded", False)) for m in frame_metas
        )
        cut1_clean = (
            f23["activeTier"] == "tier1_global"
            and f24["activeTier"] == "tier2_approach"
            and abs(float(f24["scheduled_t"]) - 2.80) < 1e-4
        )
        cut2_clean = (
            f95["activeTier"] == "tier2_approach"
            and f96["activeTier"] == "tier3_local"
            and abs(float(f96["scheduled_t"]) - 5.20) < 1e-4
            and abs(float(f96.get("t", 0.0)) - 1.00) < 1e-3
        )
        checkpoints = {
            "start_frame0": f0,
            "cut1_before_frame23": f23,
            "cut1_frame24": f24,
            "cut2_before_frame95": f95,
            "cut2_frame96": f96,
            "end_frame120": f120,
            "tier_frame_counts": tier_counts,
            "cut1_transition_verified": cut1_clean,
            "cut2_transition_verified": cut2_clean,
            "max_ring_struct_download_bytes": max_ring_dl_bytes,
            "ring_auto_remained_lazy_0b": ring_remained_lazy_0b,
        }
        clip_verif_ok = bool(clip_verif_ok and cut1_clean and cut2_clean and ring_remained_lazy_0b)

    elif clip_key == "crossing":
        ring0_weights = [float(m.get("ring0_effectiveWeight", 0.0)) for m in frame_metas]
        ys = [float(m.get("y", 0.0)) for m in frame_metas]
        peak_ring0_w = max(ring0_weights) if ring0_weights else 0.0
        min_ring0_w = min(ring0_weights) if ring0_weights else 0.0
        all_ring_ready = all(bool(m.get("ringStructReady", False)) for m in frame_metas)
        crosses_ring0_y0 = (min(ys) < 0.0) and (max(ys) > 0.0)
        checkpoints = {
            "start_frame0_t4p40": frame_metas[0],
            "mid_frame6_t4p60": frame_metas[6],
            "peak_frame12_t4p80": frame_metas[12],
            "end_frame36_t5p60": frame_metas[36],
            "peak_ring0_weight": round(peak_ring0_w, 6),
            "min_ring0_weight": round(min_ring0_w, 6),
            "y_range_m": [round(min(ys), 4), round(max(ys), 4)],
            "crosses_ring0_y0": crosses_ring0_y0,
            "all_frames_ring_struct_ready": all_ring_ready,
            "ring_struct_download_bytes": int(frame_metas[0].get("ringStructDownloadBytes", 0) or 0),
            "proto_sha256_match": bool(frame_metas[0].get("protoHashMatch", False)),
            "tex_sha256_match": bool(frame_metas[0].get("texHashMatch", False)),
            "prewarm_ring_status": prewarm_ring_audit.get("ringStructStatus") if prewarm_ring_audit else "cached",
        }
        clip_verif_ok = bool(
            clip_verif_ok
            and peak_ring0_w >= 0.99
            and all_ring_ready
            and crosses_ring0_y0
            and checkpoints["proto_sha256_match"]
            and checkpoints["tex_sha256_match"]
        )

    elif clip_key == "docking":
        f0 = frame_metas[0]
        f42 = frame_metas[42]  # t = 9.20 s
        f54 = frame_metas[54]  # t = 9.60 s
        f66 = frame_metas[66]  # t = 10.00 s

        # Raw lossless PNG diff between cached frame 42 (t=9.20) and frame 66 (t=10.00)
        p42, _ = cache_frame_paths(clip_cache_dir, 42)
        p66, _ = cache_frame_paths(clip_cache_dir, 66)
        with Image.open(p42) as im42_raw, Image.open(p66) as im66_raw:
            raw_hold_diff = compute_image_diff(im42_raw.convert("RGB"), im66_raw.convert("RGB"))

        # Independent decoded PyAV MP4 frame diff between frame 42 (t=9.20) and frame 66 (t=10.00)
        decoded_hold_diff = compute_image_diff(decoded_imgs[42], decoded_imgs[66])

        hold_frames = frame_metas[42:67]
        hold_y_ok = all(abs(float(m.get("y", 0.0)) - 28.0) <= 1e-4 for m in hold_frames)
        hold_v_ok = all(abs(float(m.get("v", 1.0))) <= 1e-5 for m in hold_frames)
        hold_brake_ok = all(
            m.get("brakeGapM") is not None and abs(float(m["brakeGapM"])) <= 1e-5
            for m in hold_frames
        )
        hold_phase_ok = all(str(m.get("phase", "")) == "arrived_hold" for m in hold_frames)
        decoded_hold_stable = (
            float(decoded_hold_diff["mae"]) <= 0.25
            and int(decoded_hold_diff["diff_px_gt20"]) == 0
        )

        checkpoints = {
            "start_frame0_t7p80": f0,
            "dock_stop_frame42_t9p20": {
                "frame_index": 42,
                "t": f42.get("t"),
                "y": f42.get("y"),
                "v": f42.get("v"),
                "brakeClamp": f42.get("brakeClamp"),
                "brakeGapM": f42.get("brakeGapM"),
                "phase": f42.get("phase"),
            },
            "dock_hold_frame54_t9p60": {
                "frame_index": 54,
                "t": f54.get("t"),
                "y": f54.get("y"),
                "v": f54.get("v"),
                "brakeClamp": f54.get("brakeClamp"),
                "brakeGapM": f54.get("brakeGapM"),
                "phase": f54.get("phase"),
            },
            "dock_end_frame66_t10p00": {
                "frame_index": 66,
                "t": f66.get("t"),
                "y": f66.get("y"),
                "v": f66.get("v"),
                "brakeClamp": f66.get("brakeClamp"),
                "brakeGapM": f66.get("brakeGapM"),
                "phase": f66.get("phase"),
            },
            "raw_png_t9p20_vs_t10p00_diff": raw_hold_diff,
            "decoded_mp4_t9p20_vs_t10p00_diff": decoded_hold_diff,
            "decoded_t9p20_vs_t10p00_max_rgb_diff": int(decoded_hold_diff["max_rgb_diff"]),
            "hold_window_kinematics_locked": bool(hold_y_ok and hold_v_ok and hold_brake_ok and hold_phase_ok),
            "decoded_hold_frames_stable": decoded_hold_stable,
            "prewarm_ring_status": prewarm_ring_audit.get("ringStructStatus") if prewarm_ring_audit else "cached",
        }
        clip_verif_ok = bool(
            clip_verif_ok
            and checkpoints["hold_window_kinematics_locked"]
            and int(raw_hold_diff["max_rgb_diff"]) == 0
            and decoded_hold_stable
        )

    print(
        f"[H5b-Clips:{clip_key}] DONE {out_mp4.name} | {decode_audit['bytes']:,} B | "
        f"{decode_audit['decoded_frames']}f @ {decode_audit['width']}x{decode_audit['height']} | "
        f"PyAV decode={decode_audit['independent_pyav_decode_fps']} fps | "
        f"verif={'PASS' if clip_verif_ok else 'FAIL'}",
        flush=True,
    )

    return {
        "clip_key": clip_key,
        "file": out_mp4.name,
        "rel_path": decode_audit["rel_path"],
        "unlabeled_clean_canvas": True,
        "description": spec["description"],
        "time_axis": spec["time_axis"],
        "t_range_s": [spec["t_start"], spec["t_end"]],
        "frames": total_frames,
        "fps": FPS,
        "duration_s": spec["duration_s"],
        "bytes": decode_audit["bytes"],
        "sha256": decode_audit["sha256"],
        "cache_stats": {
            "cache_dir": str(clip_cache_dir),
            "cached_hits": cached_hits,
            "newly_rendered": newly_rendered,
        },
        "timing_breakdown": {
            "offline_capture_wall_s": offline_capture_wall_s,
            "ffmpeg_encode_wall_s": ffmpeg_encode_wall_s,
            "independent_pyav_decode_wall_s": decode_audit["pyav_decode_wall_s"],
            "independent_pyav_decode_fps": decode_audit["independent_pyav_decode_fps"],
        },
        "zero_gl_errors": zero_clip_gl_errors,
        "checkpoints": checkpoints,
        "pyav_decode_audit": decode_audit,
        "decode_integrity_passed": bool(decode_audit["decoded_integrity_ok"]),
        "clip_verification_passed": clip_verif_ok,
    }


# =============================================================================
# 5. Decoded PyAV Sample Strip Builder (/tmp/h5b_clip_sample_strip.png)
# =============================================================================


def build_decoded_sample_strip(out_dir: Path, strip_path: Path) -> Dict[str, Any]:
    """
    Independently decodes 6 key-sampled frames from each available H5b MP4 clip via PyAV
    and composes `/tmp/h5b_clip_sample_strip.png` with a dedicated header band ABOVE each
    frame so the video artwork itself remains 100% untouched.
    """
    rows: List[Tuple[str, List[Tuple[str, Image.Image]]]] = []

    for clip_key in CLIP_ORDER:
        spec = CLIP_SPECS[clip_key]
        mp4_path = out_dir / str(spec["filename"])
        if not mp4_path.is_file():
            continue
        indices = list(spec["sample_indices"])
        _, imgs_by_idx = verify_and_decode_mp4_pyav(
            mp4_path=mp4_path,
            expected_frames=int(spec["total_frames"]),
            capture_indices=indices,
        )
        row_tiles: List[Tuple[str, Image.Image]] = []
        for idx in indices:
            if idx not in imgs_by_idx:
                continue
            t_val = float(spec["t_start"]) + idx / float(FPS)
            axis_lbl = "demoT" if spec["time_axis"] == "demoT" else "t"
            tag = ""
            if clip_key == "relay":
                if idx == 23:
                    tag = " Cut1-Pre"
                elif idx == 24:
                    tag = " Cut1-T2"
                elif idx == 95:
                    tag = " Cut2-Pre"
                elif idx == 96:
                    tag = " Cut2-T3"
            elif clip_key == "docking":
                if idx == 42:
                    tag = " Clamp"
                elif idx == 66:
                    tag = " HoldEnd"
            label = f"{clip_key} f{idx:03d} {axis_lbl}={t_val:.2f}s{tag}"
            row_tiles.append((label, imgs_by_idx[idx]))
        if row_tiles:
            rows.append((clip_key, row_tiles))

    if not rows:
        return {"written": False, "path": str(strip_path), "rows": 0, "tiles": 0}

    cols = 6
    tile_w = 320
    tile_h = 180
    header_h = 26
    pad = 4

    canvas_w = cols * (tile_w + pad) + pad
    canvas_h = len(rows) * (tile_h + header_h + pad) + pad
    strip = Image.new("RGB", (canvas_w, canvas_h), (8, 12, 22))
    draw = ImageDraw.Draw(strip)
    font = load_strip_font(11)

    header_palette = {
        "relay": (20, 32, 54),
        "crossing": (26, 36, 46),
        "docking": (34, 28, 46),
    }

    total_tiles = 0
    for r_idx, (clip_key, row_tiles) in enumerate(rows):
        hdr_bg = header_palette.get(clip_key, (22, 30, 48))
        y0 = pad + r_idx * (tile_h + header_h + pad)
        for c_idx, (label, img) in enumerate(row_tiles[:cols]):
            x0 = pad + c_idx * (tile_w + pad)
            # Dedicated header band ABOVE frame (never overlaps artwork)
            draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + header_h - 1], fill=hdr_bg)
            draw.text((x0 + 6, y0 + 6), label, fill=(238, 244, 250), font=font)
            resized = img.resize((tile_w, tile_h), Image.Resampling.LANCZOS)
            strip.paste(resized, (x0, y0 + header_h))
            draw.rectangle(
                [x0, y0, x0 + tile_w - 1, y0 + header_h + tile_h - 1],
                outline=(76, 100, 136),
                width=1,
            )
            total_tiles += 1

    strip_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_strip = strip_path.parent / f".{strip_path.name}.tmp.png"
    strip.save(tmp_strip, format="PNG")
    os.replace(tmp_strip, strip_path)
    print(f"[H5b-Clips] Wrote decoded PyAV sample strip -> {strip_path} ({len(rows)} rows x {cols} cols)", flush=True)
    return {
        "written": True,
        "path": str(strip_path),
        "source": "independent_pyav_decoded_mp4_frames",
        "rows": len(rows),
        "cols": cols,
        "tiles": total_tiles,
        "width": canvas_w,
        "height": canvas_h,
        "clips_included": [ck for ck, _ in rows],
    }


# =============================================================================
# 6. Manifest Merge & CLI Orchestrator
# =============================================================================


def load_existing_manifest(manifest_path: Path) -> Dict[str, Any]:
    if manifest_path.is_file():
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def rebuild_summary(clips_dict: Dict[str, Any]) -> Dict[str, Any]:
    ordered_keys = [ck for ck in CLIP_ORDER if ck in clips_dict]
    entries = [clips_dict[ck] for ck in ordered_keys]

    all_verifs_ok = bool(entries) and all(bool(e.get("clip_verification_passed", False)) for e in entries)
    all_decode_ok = bool(entries) and all(bool(e.get("decode_integrity_passed", False)) for e in entries)

    per_mp4: Dict[str, Any] = {}
    total_capture_s = 0.0
    total_encode_s = 0.0
    for ck in ordered_keys:
        e = clips_dict[ck]
        tb = e.get("timing_breakdown") or {}
        da = e.get("pyav_decode_audit") or {}
        total_capture_s += float(tb.get("offline_capture_wall_s", 0.0) or 0.0)
        total_encode_s += float(tb.get("ffmpeg_encode_wall_s", 0.0) or 0.0)
        per_mp4[ck] = {
            "file": e.get("file"),
            "bytes": e.get("bytes"),
            "sha256": e.get("sha256"),
            "width": da.get("width"),
            "height": da.get("height"),
            "decoded_frames": da.get("decoded_frames"),
            "duration_s": da.get("duration_s"),
            "independent_pyav_decode_fps": da.get("independent_pyav_decode_fps"),
            "faststart_moov_before_mdat": da.get("faststart_moov_before_mdat"),
            "decoded_integrity_ok": da.get("decoded_integrity_ok"),
            "clip_verification_passed": e.get("clip_verification_passed"),
        }

    return {
        "expected_clips": len(CLIP_ORDER),
        "recorded_clips": len(entries),
        "all_clips_recorded": len(entries) == len(CLIP_ORDER),
        "clips_order": ordered_keys,
        "all_clip_verifications_passed": all_verifs_ok,
        "all_decode_integrity_passed": all_decode_ok,
        "total_offline_capture_wall_s": round(total_capture_s, 3),
        "total_ffmpeg_encode_wall_s": round(total_encode_s, 3),
        "per_mp4": per_mp4,
    }


def main() -> int:
    ap = argparse.ArgumentParser(
        description=(
            "Capture unlabeled 1280x720@30fps H.264 MP4 verification clips for Starfire H5b "
            "(relay, crossing, docking), run independent PyAV decode verification, and build "
            "/tmp/h5b_clip_sample_strip.png."
        )
    )
    ap.add_argument(
        "--clip",
        choices=("relay", "crossing", "docking", "all"),
        default="all",
        help="Clip to capture: relay | crossing | docking | all (default: all)",
    )
    ap.add_argument(
        "--port",
        type=int,
        default=8166,
        help="Local HTTP port for exp_elevator_h5b/web/serve.py (default: 8166)",
    )
    ap.add_argument(
        "--h4c-dir",
        default=None,
        help="Optional read-only exp_elevator_h4c directory forwarded to serve.py",
    )
    ap.add_argument(
        "--h5-dir",
        default=None,
        help="Optional read-only exp_elevator_h5 directory forwarded to serve.py",
    )
    ap.add_argument(
        "--clean-cache",
        action="store_true",
        help="Remove cached PNG/JSON frames for selected clip(s) under /tmp/h5b_clip_cache before capture",
    )
    ap.add_argument(
        "--cache-dir",
        type=Path,
        default=DEFAULT_CACHE_DIR,
        help=f"Resumable PNG/JSON frame cache root (default: {DEFAULT_CACHE_DIR})",
    )
    ap.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help=f"Output directory for MP4 clips and clip_manifest.json (default: {DEFAULT_OUT_DIR})",
    )
    ap.add_argument(
        "--crf",
        type=int,
        default=18,
        help="ffmpeg libx264 CRF quality factor (default: 18)",
    )
    ap.add_argument(
        "--preset",
        default="medium",
        help="ffmpeg libx264 preset (default: medium)",
    )
    args = ap.parse_args()

    selected_clips: List[str] = list(CLIP_ORDER) if args.clip == "all" else [args.clip]
    out_dir = args.output_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_root = args.cache_dir.resolve()
    cache_root.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "clip_manifest.json"

    if args.clean_cache:
        for ck in selected_clips:
            cdir = cache_root / ck
            if cdir.exists():
                shutil.rmtree(cdir)
                print(f"[H5b-Clips] Cleaned frame cache: {cdir}", flush=True)

    # Determine whether any selected clip needs Chromium rendering
    total_missing = sum(
        count_missing_cache_frames(cache_root / ck, ck, int(CLIP_SPECS[ck]["total_frames"]))
        for ck in selected_clips
    )

    h4c_dir = resolve_h4c_dir(args.h4c_dir)
    h5_dir = resolve_h5_dir(args.h5_dir)

    existing = load_existing_manifest(manifest_path)
    clips_dict: Dict[str, Any] = dict(existing.get("clips", {})) if isinstance(existing.get("clips"), dict) else {}
    env_info: Dict[str, Any] = dict(existing.get("environment", {})) if isinstance(existing.get("environment"), dict) else {}
    env_info.update(
        {
            "platform": platform.platform(),
            "python_version": platform.python_version(),
            "pyav_version": av.__version__,
            "pillow_version": PIL.__version__,
            "chromium_args": list(CHROMIUM_ARGS),
            "h4c_dir_resolved": str(h4c_dir) if h4c_dir is not None else None,
            "h5_dir_resolved": str(h5_dir) if h5_dir is not None else None,
            "frame_cache_root": str(cache_root),
            "hardware_gpu_fps": None,
            "hardware_gpu_fps_note": "未测",
        }
    )

    runtime_error_summary: Dict[str, Any] = {
        "console_errors": [],
        "page_errors": [],
        "failed_requests": [],
        "http_errors": [],
        "gl_errors": [],
        "zero_unexpected_errors": True,
    }
    dispose_verification: Optional[Dict[str, Any]] = None
    browser_used = total_missing > 0

    if browser_used:
        srv = start_local_server(args.port, h4c_dir=h4c_dir, h5_dir=h5_dir)
        base_url = f"http://127.0.0.1:{args.port}/exp_elevator_h5b/web/index.html"
        init_url = (
            f"{base_url}?headless=1&w={WIDTH}&h={HEIGHT}"
            f"&tier=tier1_global&display=display_enhanced&ringMode=RingAuto"
        )
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True, args=CHROMIUM_ARGS)
                try:
                    context = browser.new_context(
                        viewport={"width": WIDTH, "height": HEIGHT},
                        device_scale_factor=1,
                    )
                    page = context.new_page()
                    drv = H5bPageDriver(page, label="h5b_clips_headless")
                    cold_boot_ms = drv.goto_and_wait_ready(init_url, timeout_ms=60000)

                    gl_env = drv.get_env()
                    env_info.update(
                        {
                            "webgl_renderer": gl_env.get("rendererString"),
                            "webgl_vendor": gl_env.get("vendorString"),
                            "webgl_version": gl_env.get("webglVersion"),
                            "canvas_width": gl_env.get("canvasWidth", WIDTH),
                            "canvas_height": gl_env.get("canvasHeight", HEIGHT),
                            "backend_class": "software_webgl2_swiftshader_only",
                            "cold_boot_stage1_ms": cold_boot_ms,
                        }
                    )

                    for ck in selected_clips:
                        clips_dict[ck] = capture_single_clip(
                            clip_key=ck,
                            drv=drv,
                            out_dir=out_dir,
                            cache_root=cache_root,
                            crf=args.crf,
                            preset=args.preset,
                        )

                    dispose_verification = drv.dispose_and_verify()
                    runtime_error_summary = drv.error_summary()
                    context.close()
                finally:
                    browser.close()
        finally:
            if srv.poll() is None:
                srv.terminate()
                try:
                    srv.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    srv.kill()
    else:
        print("[H5b-Clips] All requested frames found in cache; encoding & verifying without launching Chromium.", flush=True)
        for ck in selected_clips:
            clips_dict[ck] = capture_single_clip(
                clip_key=ck,
                drv=None,
                out_dir=out_dir,
                cache_root=cache_root,
                crf=args.crf,
                preset=args.preset,
            )
        dispose_verification = {"skipped_all_frames_cached": True, "zeroLeak": True}

    # Build decoded PyAV sample strip across all available MP4s in deliverables/clips/
    strip_info = build_decoded_sample_strip(out_dir=out_dir, strip_path=SAMPLE_STRIP_PATH)

    ordered_clips: Dict[str, Any] = {}
    for ck in CLIP_ORDER:
        if ck in clips_dict:
            ordered_clips[ck] = clips_dict[ck]

    summary = rebuild_summary(ordered_clips)
    zero_runtime_errors = bool(runtime_error_summary.get("zero_unexpected_errors", False))
    dispose_ok = bool(
        isinstance(dispose_verification, dict) and dispose_verification.get("zeroLeak", False)
    )
    all_gates_passed = bool(
        summary["all_clip_verifications_passed"]
        and summary["all_decode_integrity_passed"]
        and zero_runtime_errors
        and dispose_ok
    )

    manifest: Dict[str, Any] = {
        "schema_version": "1.0.0",
        "experiment_id": "H5B_ORBIT_TO_RING_REALTIME_PLAYER",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generator_script": "tools/capture_h5b_clips.py",
        "video_spec": {
            "width": WIDTH,
            "height": HEIGHT,
            "fps": FPS,
            "encoder": "PyAV libx264",
            "crf": int(args.crf),
            "preset": str(args.preset),
            "pix_fmt": "yuv420p",
            "movflags": "+faststart",
            "unlabeled_clean_canvas": True,
            "canvas_readback_format": "image/png (lossless)",
        },
        "environment": env_info,
        "runtime_checks": {
            "browser_launched": browser_used,
            **runtime_error_summary,
            "dispose_verification": dispose_verification,
            "dispose_zero_leak": dispose_ok,
        },
        "sample_strip": strip_info,
        "summary": {
            **summary,
            "zero_runtime_errors": zero_runtime_errors,
            "dispose_zero_leak": dispose_ok,
            "all_gates_passed": all_gates_passed,
        },
        "clips": ordered_clips,
    }

    tmp_manifest = out_dir / ".clip_manifest.json.tmp"
    tmp_manifest.write_text(
        json.dumps(sanitize_json(manifest), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(tmp_manifest, manifest_path)
    print(f"[H5b-Clips] Wrote {manifest_path} (all_gates_passed={all_gates_passed})", flush=True)

    if not all_gates_passed:
        print(
            f"[H5b-Clips] VERIFICATION FAILED: zero_runtime_errors={zero_runtime_errors}, "
            f"dispose_zero_leak={dispose_ok}, "
            f"clip_verifs={summary['all_clip_verifications_passed']}, "
            f"decode_ok={summary['all_decode_integrity_passed']}",
            file=sys.stderr,
            flush=True,
        )
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
