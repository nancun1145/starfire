#!/usr/bin/env python3
"""
Starfire Experiment H4 (T8: Orbital Space Elevator) — Clean 720p@30fps H.264 Video Capture
& Independent PyAV H.264 Decode Benchmark.

Captures 3 clean, unlabeled 1280x720 @ 30 fps (300 frames, 10.00 s) H.264 MP4 deliverables
under `deliverables/videos/` using lossless `glCanvas.toDataURL('image/png')` readback
into PyAV `libx264` (`crf=18`, `pix_fmt=yuv420p`, `movflags=+faststart`):

  1. `elevator_h4_main_10s_720p.mp4`:
       Baseline (`numSegments=2`, `startY=-28.0`, `targetStopY=+28.0`), `cam_hero_oblique`,
       `shadingMode='f3'`, `sunPreset='sun_default'`. Verifies frames 276..299 (t=9.20..9.967s)
       and t=10.000s hold completely still at y=+28.000 m with max_rgb_diff == 0 (zero teleport).
  2. `elevator_h4_diag_closeup_10s_720p.mp4`:
       Baseline (`-28.0 -> +28.0`), `cam_diag_closeup`, `shadingMode='f3'`, `sunPreset='sun_default'`,
       proving real 3D entry, open-bore passage through `ring_0`, guide-rail seam alignment,
       and climb past `ring_0`.
  3. `elevator_h4_chg1_trial_seg2_10s_720p.mp4`:
       Change 1 (`numSegments=3`, `startY=+28.0`, `targetStopY=+72.0`), `cam_ext_segment`,
       `shadingMode='f3'`, `sunPreset='sun_default'`, proving the independent trial climb onto
       the newly appended segment `seg_2` through `ring_1` (y=+48.0 m) and smooth clamped stop
       at y=+72.000 m.

For each MP4, runs an independent PyAV H.264 decode benchmark (total decode ms, mean ms/frame,
P50/P95 RGB conversion ms, decode FPS, exact width/height/frame count/bytes/SHA-256, and
MP4 faststart moov-before-mdat verification), keeping offline render/encode wall time strictly
separate from real-time H.264 decode FPS, and writes `deliverables/videos/video_manifest.json`.
"""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import time
from typing import Any
import urllib.request

import av
import PIL
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

EXP_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT_DIR = EXP_ROOT / "deliverables" / "videos"

WIDTH = 1280
HEIGHT = 720
FPS = 30
TOTAL_FRAMES = 300
DURATION_S = TOTAL_FRAMES / float(FPS)
HOLD_START_FRAME = 276  # t = 276 / 30.0 = 9.200 s
HOLD_END_FRAME = 299    # t = 299 / 30.0 = 9.9667 s

CHROMIUM_ARGS = [
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-webgl",
    "--ignore-gpu-blocklist",
    "--no-sandbox",
]

CLIP_SPECS: list[dict[str, Any]] = [
    {
        "clip_id": "main",
        "aliases": [
            "main",
            "hero",
            "baseline",
            "elevator_h4_main_10s_720p",
            "elevator_h4_main_10s_720p.mp4",
        ],
        "filename": "elevator_h4_main_10s_720p.mp4",
        "description": (
            "Baseline 10s hero oblique single-trip climb (seg_0 y=-28.0m -> seg_1 y=+28.0m) "
            "through ring_0 in cam_hero_oblique with F1+F3 shading and sun_default, holding "
            "clamped at y=+28.000m over frames 276..299 (t=9.20..9.967s) with zero end-frame teleport."
        ),
        "state_patch": {
            "numSegments": 2,
            "claddingOverrides": {},
            "startY": -28.0,
            "targetStopY": 28.0,
            "t": 0.0,
            "playing": False,
            "camera": "cam_hero_oblique",
            "shadingMode": "f3",
            "sunPreset": "sun_default",
            "diagMode": 0,
            "ceShrunkRingBore": False,
            "ceMisalignedRail": False,
        },
        "expected_start_y_m": -28.0,
        "expected_target_stop_y_m": 28.0,
        "crossing_ring_id": "ring_0",
        "crossing_ring_y_m": 0.0,
    },
    {
        "clip_id": "diag_closeup",
        "aliases": [
            "diag_closeup",
            "diag",
            "closeup",
            "ring0",
            "elevator_h4_diag_closeup_10s_720p",
            "elevator_h4_diag_closeup_10s_720p.mp4",
        ],
        "filename": "elevator_h4_diag_closeup_10s_720p.mp4",
        "description": (
            "Baseline 10s diagnostic close-up (-28.0m -> +28.0m) in cam_diag_closeup with F1+F3 "
            "shading and sun_default, proving real 3D entry, open octagonal bore passage through "
            "ring_0 (y=0.0m), guide-rail seam alignment, and climb past ring_0."
        ),
        "state_patch": {
            "numSegments": 2,
            "claddingOverrides": {},
            "startY": -28.0,
            "targetStopY": 28.0,
            "t": 0.0,
            "playing": False,
            "camera": "cam_diag_closeup",
            "shadingMode": "f3",
            "sunPreset": "sun_default",
            "diagMode": 0,
            "ceShrunkRingBore": False,
            "ceMisalignedRail": False,
        },
        "expected_start_y_m": -28.0,
        "expected_target_stop_y_m": 28.0,
        "crossing_ring_id": "ring_0",
        "crossing_ring_y_m": 0.0,
    },
    {
        "clip_id": "chg1_trial_seg2",
        "aliases": [
            "chg1_trial_seg2",
            "chg1",
            "change1",
            "seg2",
            "trial",
            "ext_segment",
            "elevator_h4_chg1_trial_seg2_10s_720p",
            "elevator_h4_chg1_trial_seg2_10s_720p.mp4",
        ],
        "filename": "elevator_h4_chg1_trial_seg2_10s_720p.mp4",
        "description": (
            "Change 1 extended-segment trial climb (numSegments=3, seg_2 [+48,+96]m + ring_1 "
            "@ y=+48.0m, startY=+28.0m -> targetStopY=+72.0m) in cam_ext_segment with F1+F3 "
            "shading and sun_default, proving real 3D passage through ring_1 and smooth clamped "
            "stop at y=+72.000m."
        ),
        "state_patch": {
            "numSegments": 3,
            "claddingOverrides": {},
            "startY": 28.0,
            "targetStopY": 72.0,
            "t": 0.0,
            "playing": False,
            "camera": "cam_ext_segment",
            "shadingMode": "f3",
            "sunPreset": "sun_default",
            "diagMode": 0,
            "ceShrunkRingBore": False,
            "ceMisalignedRail": False,
        },
        "expected_start_y_m": 28.0,
        "expected_target_stop_y_m": 72.0,
        "crossing_ring_id": "ring_1",
        "crossing_ring_y_m": 48.0,
    },
]

CLIP_BY_ID: dict[str, dict[str, Any]] = {spec["clip_id"]: spec for spec in CLIP_SPECS}

JS_RENDER_AND_CAPTURE_PNG = """
(t) => {
  const tel = window.__h4Elevator.renderFrame(t);
  const canvas = document.getElementById('glCanvas');
  if (!canvas) {
    throw new Error('Missing #glCanvas during frame capture');
  }
  const dataUrl = canvas.toDataURL('image/png');
  return {
    dataUrl,
    t: tel.t,
    y: tel.y,
    v: tel.v,
    s: tel.s,
    wheelRadRight: tel.wheelRadRight,
    wheelRadLeft: tel.wheelRadLeft,
    brakeClamp: tel.brakeClamp,
    brakeGapM: tel.brakeGapM,
    phase: tel.phase,
    isHoldingTarget: Boolean(tel.isHoldingTarget),
    drawCalls: tel.drawCalls,
    triangles: tel.triangles,
    width: tel.width,
    height: tel.height,
  };
}
"""


def decode_png_data_url(data_url: str) -> Image.Image:
    header, b64 = data_url.split(",", 1)
    if "image/png" not in header:
        raise ValueError(f"Expected lossless image/png canvas data URL, got header: {header!r}")
    raw = base64.b64decode(b64)
    return Image.open(io.BytesIO(raw)).convert("RGB")


def max_rgb_diff(im_a: Image.Image, im_b: Image.Image) -> int:
    diff = ImageChops.difference(im_a, im_b)
    return int(max(hi for _, hi in diff.getextrema()))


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
    moov_pos: int | None = None
    mdat_pos: int | None = None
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
            elif size == 0:
                break
            elif size < 8:
                break
            offset += size
    return moov_pos is not None and mdat_pos is not None and moov_pos < mdat_pos


def wait_server(url: str, srv: subprocess.Popen[bytes], timeout: float = 15.0) -> None:
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        rc = srv.poll()
        if rc is not None:
            stderr_txt = ""
            if srv.stderr is not None:
                try:
                    stderr_txt = srv.stderr.read().decode("utf-8", errors="replace")
                except Exception:
                    stderr_txt = ""
            raise RuntimeError(f"web/serve.py exited early with code {rc}: {stderr_txt.strip()}")
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status == 200:
                    return
        except Exception:
            time.sleep(0.12)
    raise RuntimeError(f"Static server did not become ready at {url} within {timeout:.1f}s")


def resolve_selected_clips(only_args: list[str] | None) -> list[dict[str, Any]]:
    if not only_args:
        return list(CLIP_SPECS)

    alias_map: dict[str, dict[str, Any]] = {}
    for spec in CLIP_SPECS:
        for alias in spec["aliases"]:
            alias_map[alias.lower()] = spec

    selected: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw_item in only_args:
        for token in raw_item.split(","):
            key = token.strip().lower()
            if not key:
                continue
            if key == "all":
                for spec in CLIP_SPECS:
                    if spec["clip_id"] not in seen:
                        selected.append(spec)
                        seen.add(spec["clip_id"])
                continue
            if key not in alias_map:
                valid = ", ".join(s["clip_id"] for s in CLIP_SPECS)
                raise ValueError(f"Unknown --only clip selector {token!r}. Valid clip IDs: {valid}")
            spec = alias_map[key]
            if spec["clip_id"] not in seen:
                selected.append(spec)
                seen.add(spec["clip_id"])

    if not selected:
        return list(CLIP_SPECS)
    return selected


def benchmark_video_decode(mp4_path: Path) -> dict[str, Any]:
    """Independent PyAV H.264 decode benchmark + MP4 integrity / SHA-256 verification."""
    digest = sha256_file(mp4_path)
    file_bytes = mp4_path.stat().st_size
    faststart_ok = check_mp4_faststart(mp4_path)

    t0 = time.perf_counter()
    frames = 0
    w = 0
    h = 0
    rgb_conv_times_ms: list[float] = []
    codec_name = ""
    pix_fmt = ""
    average_fps: float | None = None
    duration_s: float | None = None

    with av.open(str(mp4_path)) as container:
        stream = container.streams.video[0]
        codec_name = str(stream.codec_context.name or "")
        pix_fmt = str(stream.pix_fmt or "")
        if stream.average_rate is not None:
            average_fps = round(float(stream.average_rate), 3)
        if stream.duration is not None and stream.time_base is not None:
            duration_s = round(float(stream.duration * stream.time_base), 4)

        for frame in container.decode(stream):
            f0 = time.perf_counter()
            rgb = frame.to_rgb()
            if frames == 0:
                w, h = int(rgb.width), int(rgb.height)
            rgb_conv_times_ms.append((time.perf_counter() - f0) * 1000.0)
            frames += 1

    total_decode_ms = (time.perf_counter() - t0) * 1000.0
    rgb_conv_times_ms.sort()
    p50_ms = rgb_conv_times_ms[len(rgb_conv_times_ms) // 2] if rgb_conv_times_ms else 0.0
    p95_ms = (
        rgb_conv_times_ms[min(len(rgb_conv_times_ms) - 1, int(len(rgb_conv_times_ms) * 0.95))]
        if rgb_conv_times_ms
        else 0.0
    )

    try:
        rel_path = str(mp4_path.resolve().relative_to(EXP_ROOT.resolve()))
    except ValueError:
        rel_path = str(mp4_path)

    integrity_ok = (
        w == WIDTH
        and h == HEIGHT
        and frames == TOTAL_FRAMES
        and codec_name == "h264"
        and pix_fmt == "yuv420p"
        and faststart_ok
        and file_bytes > 0
    )

    return {
        "file": mp4_path.name,
        "rel_path": rel_path,
        "bytes": file_bytes,
        "sha256": digest,
        "width": w,
        "height": h,
        "frames": frames,
        "codec": codec_name,
        "pix_fmt": pix_fmt,
        "average_fps": average_fps,
        "duration_s": duration_s,
        "faststart_moov_before_mdat": faststart_ok,
        "total_decode_ms": round(total_decode_ms, 2),
        "mean_ms_per_frame": round(total_decode_ms / max(1, frames), 3),
        "p50_rgb_conv_ms": round(p50_ms, 3),
        "p95_rgb_conv_ms": round(p95_ms, 3),
        "decode_fps": round(frames / max(1e-6, total_decode_ms / 1000.0), 2),
        "decoded_integrity_ok": integrity_ok,
    }


def _extract_frame_summary(frame_res: dict[str, Any]) -> dict[str, Any]:
    return {
        "t_s": round(float(frame_res["t"]), 4),
        "y_m": round(float(frame_res["y"]), 6),
        "v_m_s": round(float(frame_res["v"]), 6),
        "s_m": round(float(frame_res["s"]), 6),
        "wheel_rad_right": round(float(frame_res["wheelRadRight"]), 6),
        "wheel_rad_left": round(float(frame_res["wheelRadLeft"]), 6),
        "brake_clamp": round(float(frame_res["brakeClamp"]), 6),
        "brake_gap_m": round(float(frame_res["brakeGapM"]), 6),
        "phase": str(frame_res["phase"]),
        "draw_calls": int(frame_res["drawCalls"]),
        "triangles": int(frame_res["triangles"]),
    }


def capture_clip(
    page: Any,
    clip_spec: dict[str, Any],
    out_dir: Path,
    crf: int,
    preset: str,
    frame_cache_dir: Path | None = None,
    max_new_frames: int = 0,
) -> dict[str, Any] | None:
    clip_id = clip_spec["clip_id"]
    out_mp4 = out_dir / clip_spec["filename"]
    tmp_mp4 = out_dir / f".{clip_spec['filename']}.tmp.mp4"
    if tmp_mp4.exists():
        tmp_mp4.unlink()

    cache_clip_dir: Path | None = None
    if frame_cache_dir is not None:
        cache_clip_dir = frame_cache_dir / clip_id
        cache_clip_dir.mkdir(parents=True, exist_ok=True)

    print(f"[{clip_id}] Resetting baseline and applying state for {out_mp4.name}...", flush=True)
    page.evaluate("async () => await window.__h4Elevator.resetBaseline()")
    page.evaluate(
        "async (patch) => await window.__h4Elevator.setState(patch)",
        clip_spec["state_patch"],
    )

    assembly_snapshot = page.evaluate(
        """
        () => {
          const m = window.__h4Elevator.getAssemblyMetrics();
          return {
            numSegments: m.state.numSegments,
            camera: m.state.camera,
            shadingMode: m.state.shadingMode,
            sunPreset: m.state.sunPreset,
            startY: m.state.startY,
            targetStopY: m.state.targetStopY,
            liveInstances: m.liveInstances,
            livePrototypes: m.livePrototypes,
            railBoundsY: m.railBoundsY,
            isStartLegal: Boolean(m.isStartLegal),
            isTargetLegal: Boolean(m.isTargetLegal),
            allJointsWithinTolerance: Boolean(m.allJointsWithinTolerance),
          };
        }
        """
    )

    expected_start_y = float(clip_spec["expected_start_y_m"])
    expected_target_y = float(clip_spec["expected_target_stop_y_m"])
    ring_id = str(clip_spec["crossing_ring_id"])
    ring_y = float(clip_spec["crossing_ring_y_m"])

    t_wall0 = time.perf_counter()
    render_readback_s = 0.0
    encode_decode_s = 0.0

    # If resumable cache is active and incomplete, render missing frames up to max_new_frames first
    if cache_clip_dir is not None:
        new_rendered = 0
        for fi in range(TOTAL_FRAMES):
            fp_png = cache_clip_dir / f"frame_{fi:03d}.png"
            fp_meta = cache_clip_dir / f"frame_{fi:03d}.json"
            if fp_png.is_file() and fp_meta.is_file():
                continue
            if max_new_frames > 0 and new_rendered >= max_new_frames:
                elapsed = time.perf_counter() - t_wall0
                print(
                    f"[{clip_id}] CHUNK_COMPLETE: rendered {new_rendered} fresh frames "
                    f"(next missing frame={fi}/{TOTAL_FRAMES}, wall={elapsed:.1f}s)",
                    flush=True,
                )
                return None
            ts = fi / float(FPS)
            t_r0 = time.perf_counter()
            frame_res = page.evaluate(JS_RENDER_AND_CAPTURE_PNG, ts)
            dt_r = time.perf_counter() - t_r0
            render_readback_s += dt_r
            _, b64_part = frame_res["dataUrl"].split(",", 1)
            raw_png = base64.b64decode(b64_part)
            tmp_png = cache_clip_dir / f".frame_{fi:03d}.png.tmp"
            tmp_png.write_bytes(raw_png)
            os.replace(tmp_png, fp_png)
            meta_obj = {k: v for k, v in frame_res.items() if k != "dataUrl"}
            meta_obj["_render_readback_s"] = round(dt_r, 6)
            tmp_meta = cache_clip_dir / f".frame_{fi:03d}.json.tmp"
            tmp_meta.write_text(json.dumps(meta_obj), encoding="utf-8")
            os.replace(tmp_meta, fp_meta)
            new_rendered += 1
            if (fi + 1) % 30 == 0 or new_rendered == max_new_frames:
                elapsed = time.perf_counter() - t_wall0
                print(
                    f"  [{clip_id}] cached {fi + 1}/{TOTAL_FRAMES} (new={new_rendered}, "
                    f"t={ts:.2f}s, y={float(meta_obj['y']):+.2f}m, wall={elapsed:.1f}s)",
                    flush=True,
                )

    frame0_img: Image.Image | None = None
    crossing_img: Image.Image | None = None
    hold_ref_img: Image.Image | None = None
    frame0_summary: dict[str, Any] | None = None
    frame276_summary: dict[str, Any] | None = None
    frame299_summary: dict[str, Any] | None = None

    min_y = float("inf")
    max_y = float("-inf")
    peak_v = 0.0
    best_ring_dist = float("inf")
    ring_crossing_sample: dict[str, Any] | None = None

    max_hold_rgb_diff = 0
    max_target_y_err = 0.0
    max_hold_abs_v = 0.0
    min_hold_brake_clamp = 1.0
    all_hold_phase_arrived = True
    all_hold_flag_true = True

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
        stream.options = {"crf": str(crf), "preset": preset}

        if cache_clip_dir is not None:
            render_readback_s = 0.0

        for fi in range(TOTAL_FRAMES):
            ts = fi / float(FPS)

            if cache_clip_dir is not None:
                fp_png = cache_clip_dir / f"frame_{fi:03d}.png"
                fp_meta = cache_clip_dir / f"frame_{fi:03d}.json"
                frame_res = json.loads(fp_meta.read_text(encoding="utf-8"))
                render_readback_s += float(frame_res.get("_render_readback_s", 0.0))
                t_e0 = time.perf_counter()
                im = Image.open(fp_png).convert("RGB")
            else:
                t_r0 = time.perf_counter()
                frame_res = page.evaluate(JS_RENDER_AND_CAPTURE_PNG, ts)
                render_readback_s += time.perf_counter() - t_r0
                t_e0 = time.perf_counter()
                im = decode_png_data_url(frame_res["dataUrl"])

            if im.size != (WIDTH, HEIGHT):
                raise RuntimeError(
                    f"[{clip_id}] Frame {fi} size mismatch: expected {(WIDTH, HEIGHT)}, got {im.size}"
                )

            y_val = float(frame_res["y"])
            v_val = float(frame_res["v"])
            brake_val = float(frame_res["brakeClamp"])
            phase_val = str(frame_res["phase"])

            if y_val < min_y:
                min_y = y_val
            if y_val > max_y:
                max_y = y_val
            if abs(v_val) > peak_v:
                peak_v = abs(v_val)

            ring_dist = abs(y_val - ring_y)
            if ring_dist < best_ring_dist:
                best_ring_dist = ring_dist
                crossing_img = im
                ring_crossing_sample = {
                    "ring_id": ring_id,
                    "ring_y_m": ring_y,
                    "frame_index": fi,
                    "t_s": round(ts, 4),
                    "y_m": round(y_val, 4),
                    "v_m_s": round(v_val, 4),
                    "phase": phase_val,
                }

            if fi == 0:
                frame0_img = im
                frame0_summary = _extract_frame_summary(frame_res)

            if fi == HOLD_START_FRAME:
                hold_ref_img = im
                frame276_summary = _extract_frame_summary(frame_res)

            if fi >= HOLD_START_FRAME:
                assert hold_ref_img is not None
                diff_val = max_rgb_diff(hold_ref_img, im)
                if diff_val > max_hold_rgb_diff:
                    max_hold_rgb_diff = diff_val
                y_err = abs(y_val - expected_target_y)
                if y_err > max_target_y_err:
                    max_target_y_err = y_err
                if abs(v_val) > max_hold_abs_v:
                    max_hold_abs_v = abs(v_val)
                if brake_val < min_hold_brake_clamp:
                    min_hold_brake_clamp = brake_val
                if phase_val != "arrived_hold":
                    all_hold_phase_arrived = False
                if not bool(frame_res["isHoldingTarget"]):
                    all_hold_flag_true = False

            if fi == HOLD_END_FRAME:
                frame299_summary = _extract_frame_summary(frame_res)

            video_frame = av.VideoFrame.from_image(im)
            for pkt in stream.encode(video_frame):
                container.mux(pkt)
            encode_decode_s += time.perf_counter() - t_e0

            if (fi + 1) % 60 == 0:
                elapsed = time.perf_counter() - t_wall0
                print(
                    f"  [{clip_id}] encoded {fi + 1}/{TOTAL_FRAMES} frames "
                    f"(t={ts:.2f}s, y={y_val:+.2f}m, phase={phase_val}, wall={elapsed:.1f}s)",
                    flush=True,
                )

        t_flush0 = time.perf_counter()
        for pkt in stream.encode():
            container.mux(pkt)
        container.close()
        encode_decode_s += time.perf_counter() - t_flush0
        os.replace(tmp_mp4, out_mp4)
    except Exception:
        try:
            container.close()
        except Exception:
            pass
        if tmp_mp4.exists():
            try:
                tmp_mp4.unlink()
            except Exception:
                pass
        raise

    offline_wall_s = (render_readback_s + encode_decode_s) if cache_clip_dir is not None else (time.perf_counter() - t_wall0)

    # Probe exact end-of-trip timestamp t = 10.000 s (not muxed; verifies zero end-frame teleport)
    t10_res = page.evaluate(JS_RENDER_AND_CAPTURE_PNG, DURATION_S)
    t10_img = decode_png_data_url(t10_res["dataUrl"])
    assert hold_ref_img is not None and frame0_img is not None
    t10_vs_hold_diff = max_rgb_diff(hold_ref_img, t10_img)
    start_vs_end_diff = max_rgb_diff(frame0_img, hold_ref_img)
    start_vs_crossing_diff = max_rgb_diff(frame0_img, crossing_img) if crossing_img is not None else 0
    motion_verified = max(start_vs_end_diff, start_vs_crossing_diff) > 0

    t10_y_err = abs(float(t10_res["y"]) - expected_target_y)
    start_y_err = abs(float(frame0_summary["y_m"]) - expected_start_y) if frame0_summary else float("inf")

    hold_passed = (
        max_hold_rgb_diff == 0
        and t10_vs_hold_diff == 0
        and max_target_y_err <= 1e-5
        and t10_y_err <= 1e-5
        and max_hold_abs_v <= 1e-9
        and min_hold_brake_clamp >= 1.0 - 1e-9
        and all_hold_phase_arrived
        and all_hold_flag_true
        and str(t10_res["phase"]) == "arrived_hold"
        and start_y_err <= 1e-5
        and motion_verified
    )

    print(
        f"  [{clip_id}] Capture complete: offline_wall={offline_wall_s:.2f}s "
        f"(render+png={render_readback_s:.2f}s, decode+x264={encode_decode_s:.2f}s), "
        f"max_rgb_diff_hold_window={max_hold_rgb_diff}, t10_diff={t10_vs_hold_diff}, "
        f"start_vs_crossing_diff={start_vs_crossing_diff}, hold_pass={hold_passed}. Running independent PyAV decode benchmark...",
        flush=True,
    )

    decode_bench = benchmark_video_decode(out_mp4)
    print(
        f"  [{clip_id}] Decode benchmark: {decode_bench['width']}x{decode_bench['height']} "
        f"x {decode_bench['frames']}f, {decode_bench['bytes']:,} B, "
        f"decode_fps={decode_bench['decode_fps']} fps "
        f"(total={decode_bench['total_decode_ms']}ms, mean={decode_bench['mean_ms_per_frame']}ms/f, "
        f"p50_rgb={decode_bench['p50_rgb_conv_ms']}ms, p95_rgb={decode_bench['p95_rgb_conv_ms']}ms), "
        f"faststart={decode_bench['faststart_moov_before_mdat']}",
        flush=True,
    )

    try:
        rel_path = str(out_mp4.resolve().relative_to(EXP_ROOT.resolve()))
    except ValueError:
        rel_path = str(out_mp4)

    return {
        "clip_id": clip_id,
        "file": out_mp4.name,
        "rel_path": rel_path,
        "description": clip_spec["description"],
        "config": dict(clip_spec["state_patch"]),
        "assembly_metrics_snapshot": assembly_snapshot,
        "frames": TOTAL_FRAMES,
        "fps": FPS,
        "duration_s": DURATION_S,
        "time_range_s": [0.0, round((TOTAL_FRAMES - 1) / float(FPS), 4)],
        "capture_and_encode_wall_s": round(offline_wall_s, 2),
        "offline_capture_timing": {
            "total_wall_s": round(offline_wall_s, 2),
            "render_and_png_readback_s": round(render_readback_s, 2),
            "png_decode_and_x264_encode_s": round(encode_decode_s, 2),
            "mean_offline_ms_per_frame": round((offline_wall_s * 1000.0) / TOTAL_FRAMES, 2),
            "offline_capture_fps": round(TOTAL_FRAMES / max(1e-6, offline_wall_s), 2),
            "note": (
                "Offline headless SwiftShader WebGL2 render + lossless PNG readback + "
                "libx264 CRF=18 encode wall time; strictly separate from independent "
                "H.264 decode_fps."
            ),
        },
        "kinematics_telemetry": {
            "frame_0": frame0_summary,
            "ring_crossing_sample": ring_crossing_sample,
            "frame_276": frame276_summary,
            "frame_299": frame299_summary,
            "expected_start_y_m": expected_start_y,
            "expected_target_stop_y_m": expected_target_y,
            "min_y_m": round(min_y, 6),
            "max_y_m": round(max_y, 6),
            "peak_abs_v_m_s": round(peak_v, 6),
            "start_vs_end_max_rgb_diff": int(start_vs_end_diff),
            "start_vs_crossing_max_rgb_diff": int(start_vs_crossing_diff),
            "non_empty_motion_verified": bool(motion_verified),
        },
        "max_rgb_diff_hold_window": int(max_hold_rgb_diff),
        "hold_verification": {
            "hold_frame_range": [HOLD_START_FRAME, HOLD_END_FRAME],
            "hold_frame_count": HOLD_END_FRAME - HOLD_START_FRAME + 1,
            "hold_time_range_s": [
                round(HOLD_START_FRAME / float(FPS), 4),
                round(HOLD_END_FRAME / float(FPS), 4),
            ],
            "expected_target_stop_y_m": expected_target_y,
            "max_target_y_err_m": round(max_target_y_err, 9),
            "max_hold_abs_v_m_s": round(max_hold_abs_v, 9),
            "min_hold_brake_clamp": round(min_hold_brake_clamp, 9),
            "all_hold_phase_arrived": all_hold_phase_arrived,
            "all_hold_flag_true": all_hold_flag_true,
            "max_rgb_diff_hold_window": int(max_hold_rgb_diff),
            "t10_probe": {
                "t_s": DURATION_S,
                "y_m": round(float(t10_res["y"]), 6),
                "v_m_s": round(float(t10_res["v"]), 6),
                "brake_clamp": round(float(t10_res["brakeClamp"]), 6),
                "phase": str(t10_res["phase"]),
                "max_rgb_diff_vs_frame_276": int(t10_vs_hold_diff),
            },
            "zero_end_frame_teleport": bool(max_hold_rgb_diff == 0 and t10_vs_hold_diff == 0),
            "passed": hold_passed,
        },
        "decode_benchmark": decode_bench,
    }


def rebuild_summary(clips_dict: dict[str, Any]) -> dict[str, Any]:
    ordered_ids = [s["clip_id"] for s in CLIP_SPECS if s["clip_id"] in clips_dict]
    recorded_entries = [clips_dict[cid] for cid in ordered_ids]

    hold_diffs = [
        int(entry["max_rgb_diff_hold_window"])
        for entry in recorded_entries
        if "max_rgb_diff_hold_window" in entry
    ]
    all_hold_ok = bool(recorded_entries) and all(
        bool(entry.get("hold_verification", {}).get("passed", False))
        for entry in recorded_entries
    )
    all_decode_ok = bool(recorded_entries) and all(
        bool(entry.get("decode_benchmark", {}).get("decoded_integrity_ok", False))
        for entry in recorded_entries
    )
    total_offline_wall = sum(
        float(entry.get("capture_and_encode_wall_s", 0.0))
        for entry in recorded_entries
    )

    per_clip_summary: dict[str, Any] = {}
    for cid in ordered_ids:
        entry = clips_dict[cid]
        db = entry.get("decode_benchmark", {})
        hv = entry.get("hold_verification", {})
        per_clip_summary[cid] = {
            "file": entry.get("file"),
            "bytes": db.get("bytes"),
            "sha256": db.get("sha256"),
            "width": db.get("width"),
            "height": db.get("height"),
            "frames": db.get("frames"),
            "offline_capture_wall_s": entry.get("capture_and_encode_wall_s"),
            "decode_fps": db.get("decode_fps"),
            "max_rgb_diff_hold_window": entry.get("max_rgb_diff_hold_window"),
            "zero_end_frame_teleport": hv.get("zero_end_frame_teleport"),
            "hold_passed": hv.get("passed"),
            "decode_integrity_ok": db.get("decoded_integrity_ok"),
        }

    return {
        "expected_clips": len(CLIP_SPECS),
        "recorded_clips": len(recorded_entries),
        "all_clips_recorded": len(recorded_entries) == len(CLIP_SPECS),
        "clips_order": ordered_ids,
        "all_hold_verifications_passed": all_hold_ok,
        "all_decode_integrity_passed": all_decode_ok,
        "max_rgb_diff_hold_window_across_all": max(hold_diffs) if hold_diffs else None,
        "total_offline_capture_wall_s": round(total_offline_wall, 2),
        "per_clip": per_clip_summary,
    }


def load_existing_manifest(manifest_path: Path) -> dict[str, Any]:
    if manifest_path.is_file():
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def main() -> int:
    ap = argparse.ArgumentParser(
        description=(
            "Capture clean unlabeled 1280x720@30fps H.264 MP4 videos for Starfire H4 (T8) "
            "Orbital Space Elevator and run independent PyAV H.264 decode benchmarks."
        )
    )
    ap.add_argument(
        "--port",
        type=int,
        default=8136,
        help="Local HTTP port for web/serve.py (default: 8136)",
    )
    ap.add_argument(
        "--only",
        action="append",
        default=None,
        help=(
            "Capture only specific clip(s): main, diag_closeup, chg1_trial_seg2 "
            "(also accepts full filenames or comma-separated lists)."
        ),
    )
    ap.add_argument(
        "--crf",
        type=int,
        default=18,
        help="libx264 CRF quality factor (default: 18)",
    )
    ap.add_argument(
        "--preset",
        default="medium",
        help="libx264 encoder preset (default: medium)",
    )
    ap.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help=f"Output directory for MP4s and video_manifest.json (default: {DEFAULT_OUT_DIR})",
    )
    ap.add_argument(
        "--decode-only",
        action="store_true",
        help="Skip Chromium capture and only run PyAV H.264 decode benchmarks on existing MP4s.",
    )
    ap.add_argument(
        "--allow-verify-fail",
        action="store_true",
        help="Exit 0 even if hold or decode integrity verification reports a failure.",
    )
    ap.add_argument(
        "--frame-cache-dir",
        type=Path,
        default=None,
        help="Optional directory to cache lossless per-frame PNG+JSON so long CPU renders can resume across invocations.",
    )
    ap.add_argument(
        "--max-new-frames",
        type=int,
        default=0,
        help="With --frame-cache-dir, render at most N fresh frames per run then exit 0 cleanly (0 = render all remaining).",
    )
    args = ap.parse_args()

    selected_clips = resolve_selected_clips(args.only)
    out_dir = args.output_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "video_manifest.json"
    frame_cache_dir = args.frame_cache_dir.resolve() if args.frame_cache_dir else None

    existing = load_existing_manifest(manifest_path)
    clips_dict: dict[str, Any] = dict(existing.get("clips", {})) if isinstance(existing.get("clips"), dict) else {}
    env_info: dict[str, Any] = dict(existing.get("environment", {})) if isinstance(existing.get("environment"), dict) else {}
    env_info.update(
        {
            "python_version": sys.version.split()[0],
            "pyav_version": av.__version__,
            "pillow_version": PIL.__version__,
            "chromium_args": list(CHROMIUM_ARGS),
        }
    )

    page_errors: list[str] = []
    console_errors: list[str] = []
    dispose_verification: dict[str, Any] | None = None
    partial_chunk_exit = False

    if args.decode_only:
        for spec in selected_clips:
            cid = spec["clip_id"]
            mp4_path = out_dir / spec["filename"]
            if not mp4_path.is_file():
                raise FileNotFoundError(f"--decode-only requested but missing MP4: {mp4_path}")
            bench = benchmark_video_decode(mp4_path)
            entry = dict(clips_dict.get(cid, {}))
            entry["clip_id"] = cid
            entry["file"] = mp4_path.name
            entry["decode_benchmark"] = bench
            clips_dict[cid] = entry
            print(
                f"[{cid}] Decode-only benchmark: {bench['width']}x{bench['height']} "
                f"x {bench['frames']}f, {bench['bytes']:,} B, decode_fps={bench['decode_fps']} fps",
                flush=True,
            )
    else:
        srv_cmd = [
            sys.executable,
            str(EXP_ROOT / "web" / "serve.py"),
            "--host",
            "127.0.0.1",
            "--port",
            str(args.port),
        ]
        srv_env = {k: v for k, v in os.environ.items() if k != "H4_VERBOSE"}
        srv = subprocess.Popen(
            srv_cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            env=srv_env,
        )
        probe_url = f"http://127.0.0.1:{args.port}/web/index.html"
        page_url = f"http://127.0.0.1:{args.port}/web/index.html?headless=1&w={WIDTH}&h={HEIGHT}"

        try:
            wait_server(probe_url, srv, timeout=15.0)
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True, args=CHROMIUM_ARGS)
                try:
                    page = browser.new_page(
                        viewport={"width": WIDTH, "height": HEIGHT},
                        device_scale_factor=1,
                    )
                    page.on("pageerror", lambda err: page_errors.append(str(err)))
                    page.on(
                        "console",
                        lambda msg: console_errors.append(msg.text)
                        if msg.type == "error"
                        else None,
                    )

                    page.goto(page_url, wait_until="domcontentloaded")
                    page.wait_for_function(
                        "() => Boolean((window.__h4Elevator && window.__h4Elevator.ready === true) || window.__h4ElevatorBootError)",
                        timeout=60000,
                    )
                    boot_err = page.evaluate("() => window.__h4ElevatorBootError || null")
                    if boot_err:
                        raise RuntimeError(f"ElevatorApp boot failed: {boot_err}")

                    gl_env = page.evaluate(
                        "() => window.__h4Elevator.renderer.getTelemetryEnv()"
                    )
                    env_info.update(
                        {
                            "webgl_renderer": gl_env.get("rendererString", ""),
                            "webgl_vendor": gl_env.get("vendorString", ""),
                            "webgl_version": gl_env.get("webglVersion", ""),
                            "canvas_width": gl_env.get("canvasWidth", WIDTH),
                            "canvas_height": gl_env.get("canvasHeight", HEIGHT),
                        }
                    )

                    for spec in selected_clips:
                        clip_entry = capture_clip(
                            page=page,
                            clip_spec=spec,
                            out_dir=out_dir,
                            crf=args.crf,
                            preset=args.preset,
                            frame_cache_dir=frame_cache_dir,
                            max_new_frames=args.max_new_frames,
                        )
                        if clip_entry is None:
                            partial_chunk_exit = True
                            break
                        clips_dict[spec["clip_id"]] = clip_entry

                    try:
                        dispose_verification = page.evaluate(
                            "() => window.__h4Elevator.disposeAndVerify()"
                        )
                    except Exception as exc:
                        dispose_verification = {"error": str(exc)}
                finally:
                    browser.close()
        finally:
            srv.terminate()
            try:
                srv.wait(timeout=3.0)
            except Exception:
                srv.kill()
                try:
                    srv.wait(timeout=2.0)
                except Exception:
                    pass
            if srv.stderr is not None:
                try:
                    srv.stderr.close()
                except Exception:
                    pass

    if partial_chunk_exit:
        return 0

    ordered_clips: dict[str, Any] = {}
    for spec in CLIP_SPECS:
        cid = spec["clip_id"]
        if cid in clips_dict:
            ordered_clips[cid] = clips_dict[cid]

    summary = rebuild_summary(ordered_clips)
    manifest: dict[str, Any] = {
        "schema_version": "1.0.0",
        "experiment_id": "H4_SPACE_ELEVATOR_T8",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generator_script": "tools/capture_elevator_videos.py",
        "video_spec": {
            "width": WIDTH,
            "height": HEIGHT,
            "fps": FPS,
            "frames_per_clip": TOTAL_FRAMES,
            "duration_s": DURATION_S,
            "codec": "libx264",
            "crf": args.crf,
            "preset": args.preset,
            "pix_fmt": "yuv420p",
            "movflags": "+faststart",
            "canvas_readback_format": "image/png (lossless)",
            "hud_overlays": "none (headless=1 clean unlabeled canvas)",
        },
        "environment": env_info,
        "runtime_checks": {
            "page_errors": page_errors,
            "console_errors": console_errors,
            "dispose_verification": dispose_verification,
        },
        "summary": summary,
        "clips": ordered_clips,
    }

    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {manifest_path}", flush=True)

    # Verify selected clips passed hold & decode integrity checks
    failed_reasons: list[str] = []
    if page_errors:
        failed_reasons.append(f"page_errors={len(page_errors)}")
    for spec in selected_clips:
        cid = spec["clip_id"]
        entry = ordered_clips.get(cid, {})
        if not args.decode_only:
            hv = entry.get("hold_verification", {})
            if not hv.get("passed", False):
                failed_reasons.append(
                    f"{cid}: hold_verification failed (max_rgb_diff_hold_window={hv.get('max_rgb_diff_hold_window')})"
                )
        db = entry.get("decode_benchmark", {})
        if not db.get("decoded_integrity_ok", False):
            failed_reasons.append(
                f"{cid}: decode_benchmark integrity failed "
                f"({db.get('width')}x{db.get('height')}x{db.get('frames')}, "
                f"codec={db.get('codec')}, pix_fmt={db.get('pix_fmt')}, "
                f"faststart={db.get('faststart_moov_before_mdat')})"
            )

    if failed_reasons and not args.allow_verify_fail:
        print("VERIFICATION FAILED: " + "; ".join(failed_reasons), file=sys.stderr, flush=True)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
