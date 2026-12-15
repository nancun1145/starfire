#!/usr/bin/env python3
"""
Starfire Experiment H4b (T8: Orbital Space Elevator — 10-Segment Scale, Instancing & Dual-Cascade Shadows)
720p@30fps H.264 Video Capture & Independent PyAV H.264 Decode Benchmark.

Pure Python 3.12 + playwright + Pillow + PyAV (NO numpy).

Captures 2 H.264 MP4 deliverables under `deliverables/videos/` using lossless
`glCanvas.toDataURL('image/png')` readback into PyAV `libx264`
(`crf=18`, `preset=medium`, `pix_fmt=yuv420p`, `movflags=+faststart`) with atomic `.tmp.mp4` replace:

  1. `scale_10s` -> `elevator_h4b_scale_10s_720p.mp4`:
       300 frames (10.00 s @ 30 fps), 1280x720 clean unlabeled canvas (NO HUD overlays),
       `numSegments=10`, `renderMode='C_instanced_local_shadow'`, `frustumCulling=True`,
       `camera='cam_scale_tracking_10s'`, `shadingMode='f3'`, `sunPreset='sun_default'`,
       `t = i / 30.0` (i = 0..299).
       Verifies `max_rgb_diff_hold_window == 0` over frames 276..299 (t=9.20..9.967s) AND
       t=10.000s probe == 0, exact stop y=+28.000m, brakeClamp=1.0, start_vs_end_diff > 0,
       and start_vs_mid_diff > 0 (zero end-frame teleport).

  2. `c_threshold` -> `elevator_h4b_c_threshold_transition.mp4`:
       60 frames (2.00 s @ 30 fps), 1280x720 side-by-side split comparison across Mode C's
       local shadow activation threshold (`t = 2.00 + i / 30.0`, i = 0..59, covering
       `t = 2.00..3.97 s` as `camDistToClimber` glides across 180 m -> 110 m -> 35 m and
       `localShadowWeight` ramps 0.0 -> 1.0):
         - Left half  (638x680 center-cropped from 1280x720): Mode B (`B_instanced`, global ~24.1 cm/tx)
         - Right half (638x680 center-cropped from 1280x720): Mode C (`C_instanced_local_shadow`, local 2.73 cm/tx)
         - Crisp top header + bottom live telemetry bar (`t`, `D`, `wC`, `localTexelCm`).

For each MP4, runs an independent PyAV H.264 decode benchmark (total decode ms, mean ms/frame,
P50/P95 RGB conversion ms, decode FPS, exact dimensions/frame count/bytes/SHA-256, and
ISO BMFF faststart moov-before-mdat check), strictly separating offline SwiftShader capture wall
time from real-time H.264 decode FPS, and writes/merges `deliverables/videos/video_manifest.json`.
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
from PIL import Image, ImageChops, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

EXP_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT_DIR = EXP_ROOT / "deliverables" / "videos"

WIDTH = 1280
HEIGHT = 720
FPS = 30

# Clip 1 (scale_10s) hold & mid verification frame indices
SCALE_TOTAL_FRAMES = 300
SCALE_DURATION_S = SCALE_TOTAL_FRAMES / float(FPS)
SCALE_MID_FRAME = 144       # t = 4.800 s (ring_0 open-bore crossing)
SCALE_HOLD_START_FRAME = 276  # t = 9.200 s
SCALE_HOLD_END_FRAME = 299    # t = 9.9667 s

# Clip 2 (c_threshold) geometry & timing
THRESH_TOTAL_FRAMES = 60
THRESH_DURATION_S = THRESH_TOTAL_FRAMES / float(FPS)
THRESH_T_START = 2.00
SPLIT_HALF_W = 638
SPLIT_DIV_W = 4
SPLIT_VIEW_H = 680
SPLIT_TOP_H = 20
SPLIT_BOT_H = 20

CHROMIUM_ARGS = [
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-webgl",
    "--ignore-gpu-blocklist",
    "--no-sandbox",
]

CLIP_SPECS: list[dict[str, Any]] = [
    {
        "clip_id": "scale_10s",
        "kind": "clean_single_trip",
        "aliases": [
            "scale_10s",
            "scale",
            "main",
            "10s",
            "elevator_h4b_scale_10s_720p",
            "elevator_h4b_scale_10s_720p.mp4",
        ],
        "filename": "elevator_h4b_scale_10s_720p.mp4",
        "frames": SCALE_TOTAL_FRAMES,
        "duration_s": SCALE_DURATION_S,
        "description": (
            "10-segment (480 m) clean unlabeled 10s scale-to-closeup showcase in "
            "cam_scale_tracking_10s with Mode C (C_instanced_local_shadow), frustumCulling=true, "
            "F1+F3 shading, and sun_default (t=0.00..9.967s). Verifies zero end-frame teleport "
            "over arrived hold frames 276..299 + t=10.000s probe at y=+28.000 m."
        ),
        "state_patch": {
            "numSegments": 10,
            "renderMode": "C_instanced_local_shadow",
            "frustumCulling": True,
            "claddingOverrides": {},
            "startY": -28.0,
            "targetStopY": 28.0,
            "t": 0.0,
            "playing": False,
            "camera": "cam_scale_tracking_10s",
            "shadingMode": "f3",
            "sunPreset": "sun_default",
            "diagMode": 0,
            "ceInstancingBleed": False,
            "ceShrunkRingBore": False,
            "ceMisalignedRail": False,
        },
        "expected_start_y_m": -28.0,
        "expected_target_stop_y_m": 28.0,
        "crossing_ring_id": "ring_0",
        "crossing_ring_y_m": 0.0,
    },
    {
        "clip_id": "c_threshold",
        "kind": "split_threshold_bc",
        "aliases": [
            "c_threshold",
            "threshold",
            "transition",
            "bc_split",
            "elevator_h4b_c_threshold_transition",
            "elevator_h4b_c_threshold_transition.mp4",
        ],
        "filename": "elevator_h4b_c_threshold_transition.mp4",
        "frames": THRESH_TOTAL_FRAMES,
        "duration_s": THRESH_DURATION_S,
        "t_start_s": THRESH_T_START,
        "description": (
            "60-frame (2.00 s @ 30 fps) 1280x720 side-by-side split comparison across Mode C's "
            "near-climber local shadow activation threshold (t=2.00..3.97s, camDist 180m -> 110m -> 35m, "
            "wC 0.0 -> 1.0): Left = Mode B (global ~24.1 cm/texel), Right = Mode C (local 2.73 cm/texel)."
        ),
        "base_state_patch": {
            "numSegments": 10,
            "renderMode": "B_instanced",
            "frustumCulling": True,
            "claddingOverrides": {},
            "startY": -28.0,
            "targetStopY": 28.0,
            "t": THRESH_T_START,
            "playing": False,
            "camera": "cam_scale_tracking_10s",
            "shadingMode": "f3",
            "sunPreset": "sun_default",
            "diagMode": 0,
            "ceInstancingBleed": False,
            "ceShrunkRingBore": False,
            "ceMisalignedRail": False,
        },
    },
]

CLIP_BY_ID: dict[str, dict[str, Any]] = {spec["clip_id"]: spec for spec in CLIP_SPECS}

JS_RENDER_AND_CAPTURE_PNG = """
(t) => {
  const tel = window.__h4bElevator.renderFrame(t);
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
    renderMode: tel.renderMode,
    cameraStage: tel.cameraStage,
    camDistToClimber: tel.camDistToClimber,
    localShadowWeight: tel.localShadowWeight,
    localShadowActive: Boolean(tel.localShadowActive),
    globalShadowTexelCm: tel.globalShadowTexelCm,
    localShadowTexelCm: tel.localShadowTexelCm,
    drawCalls: tel.drawCalls,
    mainDraws: tel.mainDraws,
    globalShadowDraws: tel.globalShadowDraws,
    localShadowDraws: tel.localShadowDraws,
    triangles: tel.triangles,
    visibleInstances: tel.visibleInstances,
    totalInstances: tel.totalInstances,
    width: tel.width,
    height: tel.height,
  };
}
"""

JS_SET_MODE_AND_CAPTURE_PNG = """
async ({ renderMode, t }) => {
  const tel = await window.__h4bElevator.setState({ renderMode, t });
  const canvas = document.getElementById('glCanvas');
  if (!canvas) {
    throw new Error('Missing #glCanvas during split frame capture');
  }
  const dataUrl = canvas.toDataURL('image/png');
  return {
    dataUrl,
    t: tel.t,
    y: tel.y,
    v: tel.v,
    s: tel.s,
    renderMode: tel.renderMode,
    cameraStage: tel.cameraStage,
    camDistToClimber: tel.camDistToClimber,
    localShadowWeight: tel.localShadowWeight,
    localShadowActive: Boolean(tel.localShadowActive),
    globalShadowTexelCm: tel.globalShadowTexelCm,
    localShadowTexelCm: tel.localShadowTexelCm,
    drawCalls: tel.drawCalls,
    mainDraws: tel.mainDraws,
    globalShadowDraws: tel.globalShadowDraws,
    localShadowDraws: tel.localShadowDraws,
    triangles: tel.triangles,
    width: tel.width,
    height: tel.height,
  };
}
"""

_FONT_CACHE: dict[tuple[bool, bool, int], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}


def get_font(sz: int, bold: bool = False, mono: bool = False):
    key = (bold, mono, sz)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    if mono:
        candidates = (
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
            if bold
            else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
            if bold
            else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        )
    else:
        candidates = (
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
            if bold
            else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        )
    for fp in candidates:
        if Path(fp).exists():
            font = ImageFont.truetype(fp, sz)
            _FONT_CACHE[key] = font
            return font
    font = ImageFont.load_default()
    _FONT_CACHE[key] = font
    return font


def draw_centered_bar_text(
    draw: ImageDraw.ImageDraw,
    x0: int,
    y0: int,
    box_w: int,
    box_h: int,
    text: str,
    fill: tuple[int, int, int],
    start_sz: int = 12,
    bold: bool = False,
    mono: bool = False,
    align: str = "center",
) -> None:
    sz = start_sz
    font = get_font(sz, bold=bold, mono=mono)
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = int(bbox[2] - bbox[0]), int(bbox[3] - bbox[1])
    while (tw > box_w - 12 or th > box_h - 2) and sz > 9:
        sz -= 1
        font = get_font(sz, bold=bold, mono=mono)
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = int(bbox[2] - bbox[0]), int(bbox[3] - bbox[1])
    if align == "left":
        tx = x0 + 8
    elif align == "right":
        tx = x0 + max(4, box_w - tw - 8)
    else:
        tx = x0 + max(4, (box_w - tw) // 2)
    ty = y0 + (box_h - th) // 2 - int(bbox[1])
    draw.text((tx, ty), text, fill=fill, font=font)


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


def benchmark_video_decode(mp4_path: Path, expected_frames: int) -> dict[str, Any]:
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
        and frames == expected_frames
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
        "expected_frames": expected_frames,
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


def _extract_scale_frame_summary(frame_res: dict[str, Any]) -> dict[str, Any]:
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
        "camera_stage": str(frame_res.get("cameraStage", "")),
        "cam_dist_to_climber_m": round(float(frame_res.get("camDistToClimber", 0.0)), 3),
        "local_shadow_weight": round(float(frame_res.get("localShadowWeight", 0.0)), 6),
        "local_shadow_active": bool(frame_res.get("localShadowActive", False)),
        "draw_calls": int(frame_res["drawCalls"]),
        "main_draws": int(frame_res.get("mainDraws", 0)),
        "global_shadow_draws": int(frame_res.get("globalShadowDraws", 0)),
        "local_shadow_draws": int(frame_res.get("localShadowDraws", 0)),
        "triangles": int(frame_res["triangles"]),
    }


def compose_threshold_split_frame(
    im_b: Image.Image,
    im_c: Image.Image,
    tel_b: dict[str, Any],
    tel_c: dict[str, Any],
    b_vs_c_max_diff: int,
) -> Image.Image:
    """Composes a 1280x720 side-by-side Mode B vs Mode C threshold frame (638x680 crops + top/bottom bars)."""
    if im_b.size != (WIDTH, HEIGHT) or im_c.size != (WIDTH, HEIGHT):
        raise RuntimeError(f"Expected 1280x720 inputs, got B={im_b.size}, C={im_c.size}")

    crop_x0 = (WIDTH - SPLIT_HALF_W) // 2
    crop_y0 = (HEIGHT - SPLIT_VIEW_H) // 2
    crop_box = (crop_x0, crop_y0, crop_x0 + SPLIT_HALF_W, crop_y0 + SPLIT_VIEW_H)

    left_crop = im_b.crop(crop_box)
    right_crop = im_c.crop(crop_box)

    out = Image.new("RGB", (WIDTH, HEIGHT), (8, 12, 20))
    out.paste(left_crop, (0, SPLIT_TOP_H))
    out.paste(right_crop, (SPLIT_HALF_W + SPLIT_DIV_W, SPLIT_TOP_H))

    draw = ImageDraw.Draw(out)

    # Top header bar (20px)
    draw.rectangle([0, 0, SPLIT_HALF_W - 1, SPLIT_TOP_H - 1], fill=(16, 26, 42))
    draw.rectangle([SPLIT_HALF_W + SPLIT_DIV_W, 0, WIDTH - 1, SPLIT_TOP_H - 1], fill=(38, 30, 14))
    draw.line([(0, SPLIT_TOP_H - 1), (WIDTH - 1, SPLIT_TOP_H - 1)], fill=(64, 88, 122), width=1)

    g_cm = float(tel_b.get("globalShadowTexelCm", 24.1))
    l_cm = float(tel_c.get("localShadowTexelCm", 2.734375))
    draw_centered_bar_text(
        draw,
        0,
        0,
        SPLIT_HALF_W,
        SPLIT_TOP_H,
        f"MODE B: Global Shadow ({g_cm:.1f} cm/texel)",
        fill=(226, 236, 248),
        start_sz=12,
        bold=True,
    )
    draw_centered_bar_text(
        draw,
        SPLIT_HALF_W + SPLIT_DIV_W,
        0,
        SPLIT_HALF_W,
        SPLIT_TOP_H,
        f"MODE C: Local Cascade Shadow ({l_cm:.2f} cm/texel)",
        fill=(244, 198, 98),
        start_sz=12,
        bold=True,
    )

    # Center 4px gold divider spanning top bar + viewport
    draw.rectangle(
        [SPLIT_HALF_W, 0, SPLIT_HALF_W + SPLIT_DIV_W - 1, SPLIT_TOP_H + SPLIT_VIEW_H - 1],
        fill=(209, 152, 54),
    )

    # Bottom telemetry bar (20px)
    bot_y0 = SPLIT_TOP_H + SPLIT_VIEW_H
    draw.rectangle([0, bot_y0, WIDTH - 1, HEIGHT - 1], fill=(11, 17, 29))
    draw.line([(0, bot_y0), (WIDTH - 1, bot_y0)], fill=(64, 88, 122), width=1)

    t_val = float(tel_c.get("t", 0.0))
    d_val = float(tel_c.get("camDistToClimber", 0.0))
    wc_val = float(tel_c.get("localShadowWeight", 0.0))
    state_tag = "ACTIVE" if wc_val > 0.001 else "GLOBAL_ONLY"
    bar_text = (
        f"t = {t_val:5.2f} s   |   D = {d_val:6.2f} m   |   wC = {wc_val:5.3f} ({state_tag})   |   "
        f"globalTexel = {g_cm:.2f} cm   |   localTexel = {l_cm:.2f} cm   |   "
        f"B vs C max_diff = {b_vs_c_max_diff}"
    )
    draw_centered_bar_text(
        draw,
        0,
        bot_y0,
        WIDTH,
        SPLIT_BOT_H,
        bar_text,
        fill=(96, 224, 154) if wc_val > 0.001 else (178, 198, 224),
        start_sz=12,
        bold=True,
        mono=True,
    )
    return out


def capture_scale_10s_clip(
    page: Any,
    clip_spec: dict[str, Any],
    out_dir: Path,
    crf: int,
    preset: str,
    frame_cache_dir: Path | None = None,
    max_new_frames: int = 0,
) -> dict[str, Any] | None:
    clip_id = clip_spec["clip_id"]
    total_frames = int(clip_spec["frames"])
    duration_s = float(clip_spec["duration_s"])
    out_mp4 = out_dir / clip_spec["filename"]
    tmp_mp4 = out_dir / f".{clip_spec['filename']}.tmp.mp4"
    if tmp_mp4.exists():
        tmp_mp4.unlink()

    cache_clip_dir: Path | None = None
    if frame_cache_dir is not None:
        cache_clip_dir = frame_cache_dir / clip_id
        cache_clip_dir.mkdir(parents=True, exist_ok=True)

    print(f"[{clip_id}] Resetting baseline and applying state for {out_mp4.name}...", flush=True)
    page.evaluate("async () => await window.__h4bElevator.resetBaseline()")
    page.evaluate(
        "async (patch) => await window.__h4bElevator.setState(patch)",
        clip_spec["state_patch"],
    )

    assembly_snapshot = page.evaluate(
        """
        () => {
          const m = window.__h4bElevator.getAssemblyMetrics();
          return {
            numSegments: m.state.numSegments,
            renderMode: m.state.renderMode,
            frustumCulling: Boolean(m.state.frustumCulling),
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

    # Resumable per-frame PNG+JSON cache stage
    if cache_clip_dir is not None:
        new_rendered = 0
        for fi in range(total_frames):
            fp_png = cache_clip_dir / f"frame_{fi:03d}.png"
            fp_meta = cache_clip_dir / f"frame_{fi:03d}.json"
            if fp_png.is_file() and fp_meta.is_file():
                continue
            if max_new_frames > 0 and new_rendered >= max_new_frames:
                elapsed = time.perf_counter() - t_wall0
                print(
                    f"[{clip_id}] CHUNK_COMPLETE: rendered {new_rendered} fresh frames "
                    f"(next missing frame={fi}/{total_frames}, wall={elapsed:.1f}s)",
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
                    f"  [{clip_id}] cached {fi + 1}/{total_frames} (new={new_rendered}, "
                    f"t={ts:.2f}s, y={float(meta_obj['y']):+.2f}m, "
                    f"wC={float(meta_obj.get('localShadowWeight', 0.0)):.2f}, wall={elapsed:.1f}s)",
                    flush=True,
                )

    frame0_img: Image.Image | None = None
    mid_img: Image.Image | None = None
    crossing_img: Image.Image | None = None
    hold_ref_img: Image.Image | None = None
    frame0_summary: dict[str, Any] | None = None
    mid_summary: dict[str, Any] | None = None
    frame276_summary: dict[str, Any] | None = None
    frame299_summary: dict[str, Any] | None = None

    min_y = float("inf")
    max_y = float("-inf")
    peak_v = 0.0
    best_ring_dist = float("inf")
    ring_crossing_sample: dict[str, Any] | None = None

    min_cam_dist = float("inf")
    max_cam_dist = float("-inf")
    min_wc = float("inf")
    max_wc = float("-inf")
    local_active_frames = 0
    global_texel_cm = 0.0
    local_texel_cm = 0.0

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

        for fi in range(total_frames):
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
            cd_val = float(frame_res.get("camDistToClimber", 0.0))
            wc_val = float(frame_res.get("localShadowWeight", 0.0))
            if bool(frame_res.get("localShadowActive", False)):
                local_active_frames += 1
            global_texel_cm = float(frame_res.get("globalShadowTexelCm", global_texel_cm))
            local_texel_cm = float(frame_res.get("localShadowTexelCm", local_texel_cm))

            if y_val < min_y:
                min_y = y_val
            if y_val > max_y:
                max_y = y_val
            if abs(v_val) > peak_v:
                peak_v = abs(v_val)
            if cd_val < min_cam_dist:
                min_cam_dist = cd_val
            if cd_val > max_cam_dist:
                max_cam_dist = cd_val
            if wc_val < min_wc:
                min_wc = wc_val
            if wc_val > max_wc:
                max_wc = wc_val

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
                    "cam_dist_to_climber_m": round(cd_val, 3),
                    "local_shadow_weight": round(wc_val, 4),
                }

            if fi == 0:
                frame0_img = im
                frame0_summary = _extract_scale_frame_summary(frame_res)

            if fi == SCALE_MID_FRAME:
                mid_img = im
                mid_summary = _extract_scale_frame_summary(frame_res)

            if fi == SCALE_HOLD_START_FRAME:
                hold_ref_img = im
                frame276_summary = _extract_scale_frame_summary(frame_res)

            if fi >= SCALE_HOLD_START_FRAME:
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

            if fi == SCALE_HOLD_END_FRAME:
                frame299_summary = _extract_scale_frame_summary(frame_res)

            video_frame = av.VideoFrame.from_image(im)
            for pkt in stream.encode(video_frame):
                container.mux(pkt)
            encode_decode_s += time.perf_counter() - t_e0

            if (fi + 1) % 60 == 0:
                elapsed = time.perf_counter() - t_wall0
                print(
                    f"  [{clip_id}] encoded {fi + 1}/{total_frames} frames "
                    f"(t={ts:.2f}s, y={y_val:+.2f}m, D={cd_val:.1f}m, wC={wc_val:.2f}, wall={elapsed:.1f}s)",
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

    offline_wall_s = (
        (render_readback_s + encode_decode_s)
        if cache_clip_dir is not None
        else (time.perf_counter() - t_wall0)
    )

    # Probe exact t = 10.000 s (not muxed; verifies zero end-frame teleport)
    t10_res = page.evaluate(JS_RENDER_AND_CAPTURE_PNG, duration_s)
    t10_img = decode_png_data_url(t10_res["dataUrl"])
    assert hold_ref_img is not None and frame0_img is not None
    t10_vs_hold_diff = max_rgb_diff(hold_ref_img, t10_img)
    start_vs_end_diff = max_rgb_diff(frame0_img, hold_ref_img)
    start_vs_mid_diff = max_rgb_diff(frame0_img, mid_img) if mid_img is not None else 0
    start_vs_crossing_diff = max_rgb_diff(frame0_img, crossing_img) if crossing_img is not None else 0
    motion_verified = (start_vs_end_diff > 0) and (start_vs_mid_diff > 0)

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
        f"hold_diff={max_hold_rgb_diff}, t10_diff={t10_vs_hold_diff}, "
        f"start_vs_end={start_vs_end_diff}, start_vs_mid={start_vs_mid_diff}, "
        f"hold_pass={hold_passed}. Running independent PyAV decode benchmark...",
        flush=True,
    )

    decode_bench = benchmark_video_decode(out_mp4, expected_frames=total_frames)
    print(
        f"  [{clip_id}] Decode benchmark: {decode_bench['width']}x{decode_bench['height']} "
        f"x {decode_bench['frames']}f, {decode_bench['bytes']:,} B, "
        f"decode_fps={decode_bench['decode_fps']} fps, faststart={decode_bench['faststart_moov_before_mdat']}",
        flush=True,
    )

    try:
        rel_path = str(out_mp4.resolve().relative_to(EXP_ROOT.resolve()))
    except ValueError:
        rel_path = str(out_mp4)

    return {
        "clip_id": clip_id,
        "kind": clip_spec["kind"],
        "file": out_mp4.name,
        "rel_path": rel_path,
        "description": clip_spec["description"],
        "config": dict(clip_spec["state_patch"]),
        "assembly_metrics_snapshot": assembly_snapshot,
        "frames": total_frames,
        "fps": FPS,
        "duration_s": duration_s,
        "time_range_s": [0.0, round((total_frames - 1) / float(FPS), 4)],
        "capture_and_encode_wall_s": round(offline_wall_s, 2),
        "offline_capture_timing": {
            "total_wall_s": round(offline_wall_s, 2),
            "render_and_png_readback_s": round(render_readback_s, 2),
            "png_decode_and_x264_encode_s": round(encode_decode_s, 2),
            "mean_offline_ms_per_frame": round((offline_wall_s * 1000.0) / total_frames, 2),
            "offline_capture_fps": round(total_frames / max(1e-6, offline_wall_s), 2),
            "note": (
                "Offline headless SwiftShader WebGL2 render + lossless PNG readback + "
                "libx264 CRF=18 encode wall time; strictly separate from independent "
                "PyAV H.264 decode_fps."
            ),
        },
        "mode_c_scale_telemetry": {
            "min_cam_dist_to_climber_m": round(min_cam_dist, 3),
            "max_cam_dist_to_climber_m": round(max_cam_dist, 3),
            "min_local_shadow_weight": round(min_wc, 6),
            "max_local_shadow_weight": round(max_wc, 6),
            "local_shadow_active_frames": local_active_frames,
            "global_shadow_texel_cm": round(global_texel_cm, 4),
            "local_shadow_texel_cm": round(local_texel_cm, 6),
        },
        "kinematics_telemetry": {
            "frame_0": frame0_summary,
            "frame_144_mid": mid_summary,
            "ring_crossing_sample": ring_crossing_sample,
            "frame_276": frame276_summary,
            "frame_299": frame299_summary,
            "expected_start_y_m": expected_start_y,
            "expected_target_stop_y_m": expected_target_y,
            "min_y_m": round(min_y, 6),
            "max_y_m": round(max_y, 6),
            "peak_abs_v_m_s": round(peak_v, 6),
            "start_vs_end_max_rgb_diff": int(start_vs_end_diff),
            "start_vs_mid_max_rgb_diff": int(start_vs_mid_diff),
            "start_vs_crossing_max_rgb_diff": int(start_vs_crossing_diff),
            "non_empty_motion_verified": bool(motion_verified),
        },
        "max_rgb_diff_hold_window": int(max_hold_rgb_diff),
        "hold_verification": {
            "hold_frame_range": [SCALE_HOLD_START_FRAME, SCALE_HOLD_END_FRAME],
            "hold_frame_count": SCALE_HOLD_END_FRAME - SCALE_HOLD_START_FRAME + 1,
            "hold_time_range_s": [
                round(SCALE_HOLD_START_FRAME / float(FPS), 4),
                round(SCALE_HOLD_END_FRAME / float(FPS), 4),
            ],
            "expected_target_stop_y_m": expected_target_y,
            "max_target_y_err_m": round(max_target_y_err, 9),
            "max_hold_abs_v_m_s": round(max_hold_abs_v, 9),
            "min_hold_brake_clamp": round(min_hold_brake_clamp, 9),
            "all_hold_phase_arrived": all_hold_phase_arrived,
            "all_hold_flag_true": all_hold_flag_true,
            "max_rgb_diff_hold_window": int(max_hold_rgb_diff),
            "t10_probe": {
                "t_s": duration_s,
                "y_m": round(float(t10_res["y"]), 6),
                "v_m_s": round(float(t10_res["v"]), 6),
                "brake_clamp": round(float(t10_res["brakeClamp"]), 6),
                "phase": str(t10_res["phase"]),
                "max_rgb_diff_vs_frame_276": int(t10_vs_hold_diff),
            },
            "zero_end_frame_teleport": bool(max_hold_rgb_diff == 0 and t10_vs_hold_diff == 0),
            "passed": hold_passed,
        },
        "clip_verification_passed": bool(hold_passed),
        "decode_benchmark": decode_bench,
    }


def capture_c_threshold_clip(
    page: Any,
    clip_spec: dict[str, Any],
    out_dir: Path,
    crf: int,
    preset: str,
    frame_cache_dir: Path | None = None,
    max_new_frames: int = 0,
) -> dict[str, Any] | None:
    clip_id = clip_spec["clip_id"]
    total_frames = int(clip_spec["frames"])
    duration_s = float(clip_spec["duration_s"])
    t_start = float(clip_spec["t_start_s"])
    out_mp4 = out_dir / clip_spec["filename"]
    tmp_mp4 = out_dir / f".{clip_spec['filename']}.tmp.mp4"
    if tmp_mp4.exists():
        tmp_mp4.unlink()

    cache_clip_dir: Path | None = None
    if frame_cache_dir is not None:
        cache_clip_dir = frame_cache_dir / clip_id
        cache_clip_dir.mkdir(parents=True, exist_ok=True)

    print(f"[{clip_id}] Resetting baseline and preparing Mode B|C threshold split for {out_mp4.name}...", flush=True)
    page.evaluate("async () => await window.__h4bElevator.resetBaseline()")
    page.evaluate(
        "async (patch) => await window.__h4bElevator.setState(patch)",
        clip_spec["base_state_patch"],
    )

    t_wall0 = time.perf_counter()
    render_readback_s = 0.0
    encode_decode_s = 0.0

    def _capture_one_split_frame(fi: int) -> tuple[Image.Image, dict[str, Any], float]:
        ts = t_start + fi / float(FPS)
        tr0 = time.perf_counter()
        res_b = page.evaluate(JS_SET_MODE_AND_CAPTURE_PNG, {"renderMode": "B_instanced", "t": ts})
        res_c = page.evaluate(JS_SET_MODE_AND_CAPTURE_PNG, {"renderMode": "C_instanced_local_shadow", "t": ts})
        dt_r = time.perf_counter() - tr0
        im_b = decode_png_data_url(res_b["dataUrl"])
        im_c = decode_png_data_url(res_c["dataUrl"])
        b_vs_c_diff = max_rgb_diff(im_b, im_c)
        composed = compose_threshold_split_frame(im_b, im_c, res_b, res_c, b_vs_c_diff)
        meta = {
            "frame_index": fi,
            "t_s": round(ts, 4),
            "y_m": round(float(res_c["y"]), 6),
            "cam_dist_to_climber_m": round(float(res_c["camDistToClimber"]), 3),
            "local_shadow_weight": round(float(res_c["localShadowWeight"]), 6),
            "local_shadow_active": bool(res_c["localShadowActive"]),
            "global_shadow_texel_cm": round(float(res_b["globalShadowTexelCm"]), 4),
            "local_shadow_texel_cm": round(float(res_c["localShadowTexelCm"]), 6),
            "mode_b_vs_c_max_rgb_diff": int(b_vs_c_diff),
            "mode_b_main_draws": int(res_b["mainDraws"]),
            "mode_c_main_draws": int(res_c["mainDraws"]),
            "mode_c_local_shadow_draws": int(res_c["localShadowDraws"]),
            "_render_readback_s": round(dt_r, 6),
        }
        return composed, meta, dt_r

    if cache_clip_dir is not None:
        new_rendered = 0
        for fi in range(total_frames):
            fp_png = cache_clip_dir / f"frame_{fi:03d}.png"
            fp_meta = cache_clip_dir / f"frame_{fi:03d}.json"
            if fp_png.is_file() and fp_meta.is_file():
                continue
            if max_new_frames > 0 and new_rendered >= max_new_frames:
                elapsed = time.perf_counter() - t_wall0
                print(
                    f"[{clip_id}] CHUNK_COMPLETE: rendered {new_rendered} fresh split frames "
                    f"(next missing frame={fi}/{total_frames}, wall={elapsed:.1f}s)",
                    flush=True,
                )
                return None
            composed, meta, dt_r = _capture_one_split_frame(fi)
            render_readback_s += dt_r
            tmp_png = cache_clip_dir / f".frame_{fi:03d}.png.tmp"
            composed.save(tmp_png, format="PNG")
            os.replace(tmp_png, fp_png)
            tmp_meta = cache_clip_dir / f".frame_{fi:03d}.json.tmp"
            tmp_meta.write_text(json.dumps(meta), encoding="utf-8")
            os.replace(tmp_meta, fp_meta)
            new_rendered += 1
            if (fi + 1) % 15 == 0 or new_rendered == max_new_frames:
                elapsed = time.perf_counter() - t_wall0
                print(
                    f"  [{clip_id}] cached {fi + 1}/{total_frames} (new={new_rendered}, "
                    f"t={meta['t_s']:.2f}s, D={meta['cam_dist_to_climber_m']:.1f}m, "
                    f"wC={meta['local_shadow_weight']:.3f}, wall={elapsed:.1f}s)",
                    flush=True,
                )

    frame_metas: list[dict[str, Any]] = []
    first_img: Image.Image | None = None
    last_img: Image.Image | None = None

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

        for fi in range(total_frames):
            if cache_clip_dir is not None:
                fp_png = cache_clip_dir / f"frame_{fi:03d}.png"
                fp_meta = cache_clip_dir / f"frame_{fi:03d}.json"
                meta = json.loads(fp_meta.read_text(encoding="utf-8"))
                render_readback_s += float(meta.get("_render_readback_s", 0.0))
                t_e0 = time.perf_counter()
                im = Image.open(fp_png).convert("RGB")
            else:
                im, meta, dt_r = _capture_one_split_frame(fi)
                render_readback_s += dt_r
                t_e0 = time.perf_counter()

            if im.size != (WIDTH, HEIGHT):
                raise RuntimeError(
                    f"[{clip_id}] Split frame {fi} size mismatch: expected {(WIDTH, HEIGHT)}, got {im.size}"
                )

            frame_metas.append({k: v for k, v in meta.items() if k != "_render_readback_s"})
            if fi == 0:
                first_img = im
            if fi == total_frames - 1:
                last_img = im

            video_frame = av.VideoFrame.from_image(im)
            for pkt in stream.encode(video_frame):
                container.mux(pkt)
            encode_decode_s += time.perf_counter() - t_e0

            if (fi + 1) % 20 == 0:
                elapsed = time.perf_counter() - t_wall0
                print(
                    f"  [{clip_id}] encoded {fi + 1}/{total_frames} frames "
                    f"(t={meta['t_s']:.2f}s, D={meta['cam_dist_to_climber_m']:.1f}m, "
                    f"wC={meta['local_shadow_weight']:.3f}, wall={elapsed:.1f}s)",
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

    offline_wall_s = (
        (render_readback_s + encode_decode_s)
        if cache_clip_dir is not None
        else (time.perf_counter() - t_wall0)
    )

    weights = [float(m["local_shadow_weight"]) for m in frame_metas]
    dists = [float(m["cam_dist_to_climber_m"]) for m in frame_metas]
    monotonic_wc = all(weights[i + 1] >= weights[i] - 1e-6 for i in range(len(weights) - 1))
    inactive_diffs = [int(m["mode_b_vs_c_max_rgb_diff"]) for m in frame_metas if float(m["local_shadow_weight"]) <= 0.001]
    active_diffs = [int(m["mode_b_vs_c_max_rgb_diff"]) for m in frame_metas if float(m["local_shadow_weight"]) > 0.001]
    start_vs_end_diff = max_rgb_diff(first_img, last_img) if (first_img is not None and last_img is not None) else 0

    threshold_passed = (
        len(frame_metas) == total_frames
        and weights[0] <= 0.001
        and weights[-1] >= 0.999
        and monotonic_wc
        and (max(inactive_diffs) <= 1 if inactive_diffs else True)
        and (max(active_diffs) > 0 if active_diffs else False)
        and start_vs_end_diff > 0
    )

    print(
        f"  [{clip_id}] Capture complete: offline_wall={offline_wall_s:.2f}s, "
        f"D={dists[0]:.1f}m->{dists[-1]:.1f}m, wC={weights[0]:.3f}->{weights[-1]:.3f}, "
        f"monotonic={monotonic_wc}, threshold_pass={threshold_passed}. Running PyAV decode benchmark...",
        flush=True,
    )

    decode_bench = benchmark_video_decode(out_mp4, expected_frames=total_frames)
    print(
        f"  [{clip_id}] Decode benchmark: {decode_bench['width']}x{decode_bench['height']} "
        f"x {decode_bench['frames']}f, {decode_bench['bytes']:,} B, "
        f"decode_fps={decode_bench['decode_fps']} fps, faststart={decode_bench['faststart_moov_before_mdat']}",
        flush=True,
    )

    try:
        rel_path = str(out_mp4.resolve().relative_to(EXP_ROOT.resolve()))
    except ValueError:
        rel_path = str(out_mp4)

    return {
        "clip_id": clip_id,
        "kind": clip_spec["kind"],
        "file": out_mp4.name,
        "rel_path": rel_path,
        "description": clip_spec["description"],
        "config": dict(clip_spec["base_state_patch"]),
        "frames": total_frames,
        "fps": FPS,
        "duration_s": duration_s,
        "time_range_s": [round(t_start, 4), round(t_start + (total_frames - 1) / float(FPS), 4)],
        "capture_and_encode_wall_s": round(offline_wall_s, 2),
        "offline_capture_timing": {
            "total_wall_s": round(offline_wall_s, 2),
            "render_and_png_readback_s": round(render_readback_s, 2),
            "png_decode_and_x264_encode_s": round(encode_decode_s, 2),
            "mean_offline_ms_per_frame": round((offline_wall_s * 1000.0) / total_frames, 2),
            "offline_capture_fps": round(total_frames / max(1e-6, offline_wall_s), 2),
            "note": (
                "Offline headless SwiftShader dual-mode (B + C) WebGL2 render + lossless PNG readback + "
                "split composite + libx264 CRF=18 encode wall time; strictly separate from PyAV decode_fps."
            ),
        },
        "threshold_verification": {
            "first_frame": frame_metas[0] if frame_metas else None,
            "mid_frame": frame_metas[len(frame_metas) // 2] if frame_metas else None,
            "last_frame": frame_metas[-1] if frame_metas else None,
            "start_cam_dist_m": dists[0] if dists else None,
            "end_cam_dist_m": dists[-1] if dists else None,
            "start_wC": weights[0] if weights else None,
            "end_wC": weights[-1] if weights else None,
            "monotonic_wC_ramp": monotonic_wc,
            "inactive_frame_count": len(inactive_diffs),
            "active_frame_count": len(active_diffs),
            "max_b_vs_c_diff_when_inactive": max(inactive_diffs) if inactive_diffs else None,
            "max_b_vs_c_diff_when_active": max(active_diffs) if active_diffs else None,
            "start_vs_end_max_rgb_diff": int(start_vs_end_diff),
            "passed": threshold_passed,
        },
        "clip_verification_passed": bool(threshold_passed),
        "decode_benchmark": decode_bench,
    }


def rebuild_summary(clips_dict: dict[str, Any]) -> dict[str, Any]:
    ordered_ids = [s["clip_id"] for s in CLIP_SPECS if s["clip_id"] in clips_dict]
    recorded_entries = [clips_dict[cid] for cid in ordered_ids]

    scale_entry = clips_dict.get("scale_10s", {})
    thresh_entry = clips_dict.get("c_threshold", {})

    all_clip_verifs_ok = bool(recorded_entries) and all(
        bool(entry.get("clip_verification_passed", False))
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
        per_clip_summary[cid] = {
            "file": entry.get("file"),
            "bytes": db.get("bytes"),
            "sha256": db.get("sha256"),
            "width": db.get("width"),
            "height": db.get("height"),
            "frames": db.get("frames"),
            "duration_s": entry.get("duration_s"),
            "offline_capture_wall_s": entry.get("capture_and_encode_wall_s"),
            "decode_fps": db.get("decode_fps"),
            "clip_verification_passed": entry.get("clip_verification_passed"),
            "decode_integrity_ok": db.get("decoded_integrity_ok"),
        }

    return {
        "expected_clips": len(CLIP_SPECS),
        "recorded_clips": len(recorded_entries),
        "all_clips_recorded": len(recorded_entries) == len(CLIP_SPECS),
        "clips_order": ordered_ids,
        "all_clip_verifications_passed": all_clip_verifs_ok,
        "scale_10s_hold_passed": bool(scale_entry.get("hold_verification", {}).get("passed", False))
        if scale_entry
        else None,
        "scale_10s_max_rgb_diff_hold_window": scale_entry.get("max_rgb_diff_hold_window"),
        "c_threshold_transition_passed": bool(
            thresh_entry.get("threshold_verification", {}).get("passed", False)
        )
        if thresh_entry
        else None,
        "all_decode_integrity_passed": all_decode_ok,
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
            "Capture 1280x720@30fps H.264 MP4 videos for Starfire H4b (T8) 10-Segment Orbital "
            "Space Elevator (scale_10s + c_threshold) and run independent PyAV H.264 decode benchmarks."
        )
    )
    ap.add_argument(
        "--port",
        type=int,
        default=8146,
        help="Local HTTP port for web/serve.py (default: 8146)",
    )
    ap.add_argument(
        "--only",
        action="append",
        default=None,
        help=(
            "Capture only specific clip(s): scale_10s, c_threshold "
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
        help="Exit 0 even if hold/threshold or decode integrity verification reports a failure.",
    )
    ap.add_argument(
        "--frame-cache-dir",
        type=Path,
        default=None,
        help="Optional directory to cache lossless per-frame PNG+JSON so long CPU renders can resume cleanly.",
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
            bench = benchmark_video_decode(mp4_path, expected_frames=int(spec["frames"]))
            entry = dict(clips_dict.get(cid, {}))
            entry["clip_id"] = cid
            entry["file"] = mp4_path.name
            entry["frames"] = int(spec["frames"])
            entry["duration_s"] = float(spec["duration_s"])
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
        srv_env = {k: v for k, v in os.environ.items() if k not in ("H4B_VERBOSE", "H4_VERBOSE")}
        srv = subprocess.Popen(
            srv_cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            env=srv_env,
        )
        probe_url = f"http://127.0.0.1:{args.port}/exp_elevator_h4b/web/index.html"
        page_url = f"http://127.0.0.1:{args.port}/exp_elevator_h4b/web/index.html?headless=1&w={WIDTH}&h={HEIGHT}"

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
                        "() => Boolean((window.__h4bElevator && window.__h4bElevator.ready === true) || window.__h4bElevatorBootError)",
                        timeout=60000,
                    )
                    boot_err = page.evaluate("() => window.__h4bElevatorBootError || null")
                    if boot_err:
                        raise RuntimeError(f"ElevatorH4bApp boot failed: {boot_err}")

                    gl_env = page.evaluate(
                        "() => window.__h4bElevator.renderer.getTelemetryEnv()"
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
                        if spec["kind"] == "clean_single_trip":
                            clip_entry = capture_scale_10s_clip(
                                page=page,
                                clip_spec=spec,
                                out_dir=out_dir,
                                crf=args.crf,
                                preset=args.preset,
                                frame_cache_dir=frame_cache_dir,
                                max_new_frames=args.max_new_frames,
                            )
                        else:
                            clip_entry = capture_c_threshold_clip(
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
                            "() => window.__h4bElevator.disposeAndVerify()"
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
        "experiment_id": "H4B_SPACE_ELEVATOR_SCALE",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generator_script": "tools/capture_h4b_videos.py",
        "video_spec": {
            "width": WIDTH,
            "height": HEIGHT,
            "fps": FPS,
            "codec": "libx264",
            "crf": args.crf,
            "preset": args.preset,
            "pix_fmt": "yuv420p",
            "movflags": "+faststart",
            "canvas_readback_format": "image/png (lossless)",
            "clips": {
                "scale_10s": "300 frames (10.00 s) clean unlabeled canvas (headless=1, no HUD)",
                "c_threshold": "60 frames (2.00 s) Mode B|C side-by-side split across 180m->110m local shadow threshold",
            },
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

    failed_reasons: list[str] = []
    if page_errors:
        failed_reasons.append(f"page_errors={len(page_errors)}")
    if console_errors:
        failed_reasons.append(f"console_errors={len(console_errors)}")
    for spec in selected_clips:
        cid = spec["clip_id"]
        entry = ordered_clips.get(cid, {})
        if not args.decode_only and not entry.get("clip_verification_passed", False):
            failed_reasons.append(f"{cid}: clip_verification_passed=False")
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
