#!/usr/bin/env python3
"""
Starfire Experiment H4d — 720p@30fps H.264 Verification Clip Recorder & Independent PyAV Decode Auditor.

Pure Python 3.12 + playwright + Pillow + PyAV (NO numpy/scipy dependency).

Captures 3 H.264 MP4 deliverables under `deliverables/clips/` using lossless
`glCanvas.toDataURL('image/png')` readback with resumable per-frame PNG+JSON caching
under `/tmp/h4d_clip_cache` by default (never committing raw PNG sequences into the repo),
and PyAV `libx264` (`crf=18`, `preset=medium`, `pix_fmt=yuv420p`, `movflags=+faststart`)
with atomic `.tmp.mp4` replace:

  1. Ring-Crossing Clip (`--clip crossing`, `3.600..5.800 s` inclusive, 67 frames @ 30 fps = 2.233 s,
     1280x720, `cam_scale_tracking_10s`, Mode C + `frustumCulling=true`, `shading='f3'`, `numSegments=10`):
     Renders matched lossless `RingOff` AND `RingAuto` (after `waitForRingStructReady()`) pairs directly
     from the live WebGL2 canvas (avoiding H.264 compression artifacts from H4b's encoded MP4 while
     cross-checking exact t=4.800s camera/time/Mode-C telemetry against H4b's reference manifest) and
     emits TWO H.264 MP4s from the exact same 67 rendered pairs:
       a) `h4d_ring_crossing_3p6_5p8_auto_720p30.mp4`:
            Clean, unlabeled 1280x720 `RingAuto` clip (no burned-in text) for pure visual review.
       b) `h4d_ring_crossing_3p6_5p8_split_720p30.mp4`:
            1280x720 50/50 split-screen comparison (left half = `RingOff`, crisp 2px vertical center
            divider, right half = `RingAuto`) with neat semi-transparent top pills that never cover
            the coupling ring.
     Verifies `ring_0` `effectiveWeight == 1.0` across all 67 frames, `mainDraws` and `triangles`
     identical between `RingOff` and `RingAuto`, single shared texture handle + SHA-256 verification,
     and zero console/page/HTTP/GL errors.

  2. Threshold Transition Clip (`--clip threshold`, `2.600..3.800 s` inclusive, 37 frames @ 30 fps = 1.233 s,
     1280x720, `cam_scale_tracking_10s`, Mode C + `frustumCulling=true`, `shading='f3'`, `numSegments=10`):
     Captures the smooth `RingAuto` quintic ramp (`ring_0` `w: 0.000 -> 1.000` over `t ~ 2.9..3.4 s`,
     after lazy prefetch triggers at `t ~ 2.4 s` and strictly decoupled from `localShadowWeight` which is
     already ~0.922 at `t = 2.900 s`) and emits:
       - `h4d_ring_threshold_2p6_3p8_auto_720p30.mp4`:
            1280x720 `RingAuto` clip with a compact semi-transparent top telemetry strip showing
            `t`, `ring_0` distance & `diam%H`, `r0 w`, and `localShad w`.
     Verifies `w_start == 0.0`, `w_end == 1.0`, strict monotonicity (`zero backward jump`), smooth
     multi-frame ramp without load pop, strict decoupling from `localShadowWeight` at `t = 2.900 s`,
     and smooth consecutive-frame diffs on raw canvas frames.

  3. Independent PyAV Decode Verification (strictly separated from SwiftShader capture & x264 encode times):
     Independently decodes every output MP4 via `av.open(...)`, recording exact frames, resolution,
     file bytes, SHA-256, `faststart` (`moov` before `mdat`), and pure CPU PyAV decode FPS, and writes
     `deliverables/clips/clip_manifest.json`.
"""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import io
import json
import math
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
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageStat
from playwright.sync_api import sync_playwright

EXP_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = EXP_ROOT.parent
SERVE_SCRIPT = EXP_ROOT / "web" / "serve.py"
DEFAULT_OUT_DIR = EXP_ROOT / "deliverables" / "clips"
DEFAULT_FRAME_CACHE_DIR = Path("/tmp/h4d_clip_cache")

H4B_VIDEO_MANIFEST_PATH = REPO_ROOT / "exp_elevator_h4b" / "deliverables" / "videos" / "video_manifest.json"
H4B_QA_REPORT_PATH = REPO_ROOT / "exp_elevator_h4b" / "deliverables" / "h4b_qa_report.json"

WIDTH = 1280
HEIGHT = 720
FPS = 30
CACHE_SCHEMA_VERSION = "h4d_clip_cache_v1"

# Ring-Crossing Clip: t = 3.600 .. 5.800 s inclusive (67 frames @ 30 fps)
CROSSING_T_START = 3.6
CROSSING_T_END = 5.8
CROSSING_TOTAL_FRAMES = 67  # k = 0..66 -> t_0 = 3.600, t_36 = 4.800, t_66 = 5.800
CROSSING_DURATION_S = round(CROSSING_TOTAL_FRAMES / float(FPS), 4)
CROSSING_T48_INDEX = 36
CROSSING_AUTO_FILENAME = "h4d_ring_crossing_3p6_5p8_auto_720p30.mp4"
CROSSING_SPLIT_FILENAME = "h4d_ring_crossing_3p6_5p8_split_720p30.mp4"

# Threshold Transition Clip: t = 2.600 .. 3.800 s inclusive (37 frames @ 30 fps)
THRESHOLD_T_START = 2.6
THRESHOLD_T_END = 3.8
THRESHOLD_TOTAL_FRAMES = 37  # k = 0..36 -> t_0 = 2.600, t_9 = 2.900, t_36 = 3.800
THRESHOLD_DURATION_S = round(THRESHOLD_TOTAL_FRAMES / float(FPS), 4)
THRESHOLD_T29_INDEX = 9
THRESHOLD_AUTO_FILENAME = "h4d_ring_threshold_2p6_3p8_auto_720p30.mp4"

# Split-screen geometry: exact 50/50 vertical split with 2px center divider (639 + 2 + 639 = 1280)
SPLIT_LEFT_W = 639
SPLIT_DIV_W = 2
SPLIT_RIGHT_X0 = SPLIT_LEFT_W + SPLIT_DIV_W  # 641

CHROMIUM_ARGS = [
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-webgl",
    "--enable-unsafe-swiftshader",
    "--ignore-gpu-blocklist",
    "--no-sandbox",
    "--disable-dev-shm-usage",
]

BASE_CLIP_STATE: dict[str, Any] = {
    "numSegments": 10,
    "renderMode": "C_instanced_local_shadow",
    "frustumCulling": True,
    "claddingOverrides": {},
    "startY": -28.0,
    "targetStopY": 28.0,
    "playing": False,
    "camera": "cam_scale_tracking_10s",
    "shadingMode": "f3",
    "sunPreset": "sun_default",
    "diagMode": 0,
    "ceRingGlobalCoupling": False,
    "simulateProtoHashMismatch": False,
    "simulateMissingRingTex": False,
    "ceInstancingBleed": False,
    "ceShrunkRingBore": False,
    "ceMisalignedRail": False,
}

JS_SET_RING_MODE_AND_CAPTURE_PNG = """
async ({ ringStructMode, ringStructStrength, t }) => {
  const api = window.__ELEVATOR_H4D__;
  const r = api.renderer;
  const patch = { ringStructMode, t };
  if (typeof ringStructStrength === 'number' && isFinite(ringStructStrength)) {
    patch.ringStructStrength = ringStructStrength;
  }
  let tel = await api.setState(patch);
  if (ringStructMode !== 'RingOff' && r._ringStructLoadPromise) {
    await api.waitForRingStructReady(15000);
    tel = api.renderFrame(t);
  }
  const canvas = document.getElementById('glCanvas');
  if (!canvas) {
    throw new Error('Missing #glCanvas during frame capture');
  }
  const dataUrl = canvas.toDataURL('image/png');
  const glError = r.gl ? r.gl.getError() : 0;
  return {
    dataUrl,
    glError,
    tel: {
      t: tel.t,
      y: tel.y,
      v: tel.v,
      s: tel.s,
      phase: tel.phase,
      camera: tel.camera,
      cameraStage: tel.cameraStage,
      renderMode: tel.renderMode,
      frustumCulling: Boolean(tel.frustumCulling),
      shadingMode: tel.shadingMode,
      sunPreset: tel.sunPreset,
      numSegments: tel.numSegments,
      camDistToClimber: tel.camDistToClimber,
      localShadowWeight: tel.localShadowWeight,
      localShadowActive: Boolean(tel.localShadowActive),
      globalShadowTexelCm: tel.globalShadowTexelCm,
      localShadowTexelCm: tel.localShadowTexelCm,
      drawCalls: tel.drawCalls,
      mainDraws: tel.mainDraws,
      globalShadowDraws: tel.globalShadowDraws,
      localShadowDraws: tel.localShadowDraws,
      planetDraws: tel.planetDraws,
      triangles: tel.triangles,
      visibleInstances: tel.visibleInstances,
      totalInstances: tel.totalInstances,
      submittedMainInstances: tel.submittedMainInstances,
      visibleSegmentCount: tel.visibleSegmentCount,
      ringStructMode: tel.ringStructMode,
      ringStructStrength: tel.ringStructStrength,
      ringStructStatus: tel.ringStructStatus,
      ringStructLoaded: Boolean(tel.ringStructLoaded),
      ringStructReady: Boolean(tel.ringStructReady),
      ringStructDownloadBytes: tel.ringStructDownloadBytes,
      ringStructVramBytes: tel.ringStructVramBytes,
      ringStructTexHandleId: tel.ringStructTexHandleId,
      activeRingCount: tel.ringStructAudit ? tel.ringStructAudit.activeRingCount : 0,
      maxHealthyRingDiamFrac: tel.ringStructAudit ? tel.ringStructAudit.maxHealthyRingDiamFrac : 0,
      uniqueRingTexHandlesAcrossActiveRings: tel.uniqueRingTexHandlesAcrossActiveRings,
      allActiveRingsShareSingleTexture: Boolean(tel.allActiveRingsShareSingleTexture),
      protoHashEffectiveMatch: Boolean(tel.protoHashAudit && tel.protoHashAudit.effectiveMatch),
      texHashMatch: Boolean(tel.texHashAudit && tel.texHashAudit.match),
      perRingTable: tel.perRingTable || [],
      width: tel.width,
      height: tel.height,
    },
  };
}
"""

JS_RENDER_AUTO_AND_CAPTURE_PNG = """
async ({ t }) => {
  const api = window.__ELEVATOR_H4D__;
  const r = api.renderer;
  let tel = api.renderFrame(t);
  if (r._ringStructLoadPromise) {
    await api.waitForRingStructReady(15000);
    tel = api.renderFrame(t);
  }
  const canvas = document.getElementById('glCanvas');
  if (!canvas) {
    throw new Error('Missing #glCanvas during threshold frame capture');
  }
  const dataUrl = canvas.toDataURL('image/png');
  const glError = r.gl ? r.gl.getError() : 0;
  return {
    dataUrl,
    glError,
    tel: {
      t: tel.t,
      y: tel.y,
      v: tel.v,
      s: tel.s,
      phase: tel.phase,
      camera: tel.camera,
      cameraStage: tel.cameraStage,
      renderMode: tel.renderMode,
      frustumCulling: Boolean(tel.frustumCulling),
      shadingMode: tel.shadingMode,
      sunPreset: tel.sunPreset,
      numSegments: tel.numSegments,
      camDistToClimber: tel.camDistToClimber,
      localShadowWeight: tel.localShadowWeight,
      localShadowActive: Boolean(tel.localShadowActive),
      globalShadowTexelCm: tel.globalShadowTexelCm,
      localShadowTexelCm: tel.localShadowTexelCm,
      drawCalls: tel.drawCalls,
      mainDraws: tel.mainDraws,
      globalShadowDraws: tel.globalShadowDraws,
      localShadowDraws: tel.localShadowDraws,
      planetDraws: tel.planetDraws,
      triangles: tel.triangles,
      visibleInstances: tel.visibleInstances,
      totalInstances: tel.totalInstances,
      submittedMainInstances: tel.submittedMainInstances,
      visibleSegmentCount: tel.visibleSegmentCount,
      ringStructMode: tel.ringStructMode,
      ringStructStrength: tel.ringStructStrength,
      ringStructStatus: tel.ringStructStatus,
      ringStructLoaded: Boolean(tel.ringStructLoaded),
      ringStructReady: Boolean(tel.ringStructReady),
      ringStructDownloadBytes: tel.ringStructDownloadBytes,
      ringStructVramBytes: tel.ringStructVramBytes,
      ringStructTexHandleId: tel.ringStructTexHandleId,
      activeRingCount: tel.ringStructAudit ? tel.ringStructAudit.activeRingCount : 0,
      maxHealthyRingDiamFrac: tel.ringStructAudit ? tel.ringStructAudit.maxHealthyRingDiamFrac : 0,
      uniqueRingTexHandlesAcrossActiveRings: tel.uniqueRingTexHandlesAcrossActiveRings,
      allActiveRingsShareSingleTexture: Boolean(tel.allActiveRingsShareSingleTexture),
      protoHashEffectiveMatch: Boolean(tel.protoHashAudit && tel.protoHashAudit.effectiveMatch),
      texHashMatch: Boolean(tel.texHashAudit && tel.texHashAudit.match),
      perRingTable: tel.perRingTable || [],
      width: tel.width,
      height: tel.height,
    },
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
            "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf"
            if bold
            else "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
            if bold
            else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        )
    else:
        candidates = (
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
            if bold
            else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
            if bold
            else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        )
    for fp in candidates:
        if Path(fp).exists():
            font = ImageFont.truetype(fp, sz)
            _FONT_CACHE[key] = font
            return font
    font = ImageFont.load_default()
    _FONT_CACHE[key] = font
    return font


def format_strength_label(strength: float) -> str:
    if abs(strength * 10.0 - round(strength * 10.0)) < 1e-6:
        return f"{strength:.1f}x"
    return f"{strength:.2f}x"


def strength_cache_tag(strength: float) -> str:
    return f"s{strength:.2f}".replace(".", "p")


def frame_timestamp(t_start: float, frame_index: int) -> float:
    return round(t_start + frame_index / float(FPS), 6)


def extract_ring_row(tel: dict[str, Any], ring_id: str = "ring_0") -> dict[str, Any]:
    for row in tel.get("perRingTable", []) or []:
        if row.get("id") == ring_id:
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


def decode_png_data_url(data_url: str) -> tuple[Image.Image, bytes]:
    header, b64 = data_url.split(",", 1)
    if "image/png" not in header:
        raise ValueError(f"Expected lossless image/png canvas data URL, got header: {header!r}")
    raw = base64.b64decode(b64)
    with Image.open(io.BytesIO(raw)) as im:
        return im.convert("RGB"), raw


def compute_rgb_diff_metrics(im_a: Image.Image, im_b: Image.Image) -> dict[str, Any]:
    diff = ImageChops.difference(im_a, im_b)
    max_rgb_diff = int(max(hi for _, hi in diff.getextrema()))
    mae = float(sum(ImageStat.Stat(diff).mean) / 3.0)
    return {
        "max_rgb_diff": max_rgb_diff,
        "mae": round(mae, 6),
    }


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


def benchmark_video_decode(mp4_path: Path, expected_frames: int) -> dict[str, Any]:
    """Independent pure-CPU PyAV H.264 decode benchmark + MP4 integrity / SHA-256 verification."""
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


def _draw_top_pill(
    draw: ImageDraw.ImageDraw,
    x0: int,
    y0: int,
    height: int,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    fill_rgba: tuple[int, int, int, int],
    outline_rgba: tuple[int, int, int, int],
    text_rgba: tuple[int, int, int, int],
    pad_x: int = 12,
    radius: int = 7,
    anchor: str = "left",
    dot_rgba: tuple[int, int, int, int] | None = None,
) -> tuple[int, int, int, int]:
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = int(bbox[2] - bbox[0])
    th = int(bbox[3] - bbox[1])
    dot_extra = 14 if dot_rgba is not None else 0
    pill_w = tw + pad_x * 2 + dot_extra
    if anchor == "center":
        px0 = x0 - pill_w // 2
    elif anchor == "right":
        px0 = x0 - pill_w
    else:
        px0 = x0
    px1 = px0 + pill_w
    py1 = y0 + height

    draw.rounded_rectangle(
        [px0, y0, px1, py1],
        radius=radius,
        fill=fill_rgba,
        outline=outline_rgba,
        width=1,
    )
    tx = px0 + pad_x - int(bbox[0])
    if dot_rgba is not None:
        cy = y0 + height // 2
        cx = px0 + pad_x + 4
        draw.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=dot_rgba)
        tx += dot_extra
    ty = y0 + (height - th) // 2 - int(bbox[1])
    draw.text((tx, ty), text, fill=text_rgba, font=font)
    return (px0, y0, px1, py1)


def compose_crossing_split_frame(
    im_off: Image.Image,
    im_auto: Image.Image,
    t_s: float,
    ring0_weight: float,
    strength: float,
) -> Image.Image:
    """Composes a 1280x720 50/50 split-screen RingOff | RingAuto frame with a 2px divider and top pills."""
    if im_off.size != (WIDTH, HEIGHT) or im_auto.size != (WIDTH, HEIGHT):
        raise RuntimeError(f"Expected 1280x720 inputs, got Off={im_off.size}, Auto={im_auto.size}")

    base = Image.new("RGB", (WIDTH, HEIGHT), (8, 12, 20))
    base.paste(im_off.crop((0, 0, SPLIT_LEFT_W, HEIGHT)), (0, 0))
    base.paste(im_auto.crop((SPLIT_RIGHT_X0, 0, WIDTH, HEIGHT)), (SPLIT_RIGHT_X0, 0))

    # Crisp 2px vertical center divider at x = 639..640
    base_draw = ImageDraw.Draw(base)
    base_draw.rectangle(
        [SPLIT_LEFT_W, 0, SPLIT_LEFT_W + SPLIT_DIV_W - 1, HEIGHT - 1],
        fill=(228, 182, 92),
    )

    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    ov_draw = ImageDraw.Draw(overlay)

    pill_y = 10
    pill_h = 26
    font_label = get_font(13, bold=True, mono=False)
    font_tel = get_font(13, bold=True, mono=True)
    strength_lbl = format_strength_label(strength)

    # Top-left pill: RingOff (H4b Mode C)
    _draw_top_pill(
        ov_draw,
        x0=12,
        y0=pill_y,
        height=pill_h,
        text="RingOff (H4b Mode C)",
        font=font_label,
        fill_rgba=(12, 20, 34, 188),
        outline_rgba=(116, 152, 198, 215),
        text_rgba=(228, 238, 250, 255),
        pad_x=11,
        anchor="left",
    )

    # Top-center telemetry pill: t=X.XXs | r0 w=1.00
    _draw_top_pill(
        ov_draw,
        x0=WIDTH // 2,
        y0=pill_y,
        height=pill_h,
        text=f"t={t_s:.2f}s | r0 w={ring0_weight:.2f}",
        font=font_tel,
        fill_rgba=(10, 16, 28, 204),
        outline_rgba=(228, 182, 92, 230),
        text_rgba=(248, 250, 254, 255),
        pad_x=12,
        anchor="center",
    )

    # Top-right pill: RingAuto (H4d + H4c B 1.0x)
    _draw_top_pill(
        ov_draw,
        x0=WIDTH - 12,
        y0=pill_y,
        height=pill_h,
        text=f"RingAuto (H4d + H4c B {strength_lbl})",
        font=font_label,
        fill_rgba=(26, 20, 10, 194),
        outline_rgba=(236, 188, 92, 230),
        text_rgba=(252, 220, 134, 255),
        pad_x=11,
        anchor="right",
    )

    return Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")


def compose_threshold_telemetry_frame(
    im_auto: Image.Image,
    t_s: float,
    ring0_dist_m: float,
    ring0_diam_frac_h: float,
    ring0_weight: float,
    local_shadow_weight: float,
    strength: float,
) -> Image.Image:
    """Overlays a sleek semi-transparent top telemetry strip on the 1280x720 RingAuto ramp frame."""
    if im_auto.size != (WIDTH, HEIGHT):
        raise RuntimeError(f"Expected 1280x720 input, got {im_auto.size}")

    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    ov_draw = ImageDraw.Draw(overlay)
    font_tel = get_font(13, bold=True, mono=True)
    strength_lbl = format_strength_label(strength)

    if ring0_weight <= 0.0005:
        dot_rgba = (138, 174, 218, 255)
        outline_rgba = (114, 150, 196, 215)
        text_rgba = (224, 236, 250, 255)
    elif ring0_weight >= 0.9995:
        dot_rgba = (96, 228, 158, 255)
        outline_rgba = (96, 224, 154, 225)
        text_rgba = (212, 250, 228, 255)
    else:
        dot_rgba = (244, 196, 88, 255)
        outline_rgba = (236, 188, 86, 230)
        text_rgba = (254, 234, 178, 255)

    bar_text = (
        f"RingAuto Smooth Ramp ({strength_lbl}) | "
        f"t={t_s:.2f}s | "
        f"r0 d={ring0_dist_m:5.1f}m ({ring0_diam_frac_h * 100.0:4.1f}%H) | "
        f"r0 w={ring0_weight:.3f} | "
        f"localShad w={local_shadow_weight:.3f}"
    )
    _draw_top_pill(
        ov_draw,
        x0=WIDTH // 2,
        y0=10,
        height=28,
        text=bar_text,
        font=font_tel,
        fill_rgba=(10, 16, 28, 196),
        outline_rgba=outline_rgba,
        text_rgba=text_rgba,
        pad_x=13,
        radius=8,
        anchor="center",
        dot_rgba=dot_rgba,
    )

    return Image.alpha_composite(im_auto.convert("RGBA"), overlay).convert("RGB")


def _load_json_if_exists(path: Path) -> dict[str, Any] | None:
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            return None
    return None


def cross_check_h4b_alignment_t48(t48_off_tel: dict[str, Any]) -> dict[str, Any]:
    """Cross-checks t=4.800s RingOff telemetry against pinned H4b deliverables."""
    result: dict[str, Any] = {
        "t_s": round(float(t48_off_tel.get("t", 0.0)), 4),
        "rationale_fresh_lossless_ringoff": (
            "Fresh lossless WebGL2 RingOff frames are rendered from the same live canvas as RingAuto "
            "(instead of decoding H.264 CRF=18 frames from exp_elevator_h4b/deliverables/videos/elevator_h4b_scale_10s_720p.mp4) "
            "to avoid H.264 compression artifacts in the split comparison while guaranteeing 100% matched "
            "camera, timestamp, Mode C + frustumCulling, shading='f3', and exposure."
        ),
        "h4d_t48_ringoff_snapshot": {
            "camera": t48_off_tel.get("camera"),
            "renderMode": t48_off_tel.get("renderMode"),
            "frustumCulling": bool(t48_off_tel.get("frustumCulling")),
            "shadingMode": t48_off_tel.get("shadingMode"),
            "sunPreset": t48_off_tel.get("sunPreset"),
            "numSegments": int(t48_off_tel.get("numSegments", 0)),
            "y_m": round(float(t48_off_tel.get("y", 0.0)), 6),
            "v_m_s": round(float(t48_off_tel.get("v", 0.0)), 6),
            "cam_dist_to_climber_m": round(float(t48_off_tel.get("camDistToClimber", 0.0)), 3),
            "local_shadow_weight": round(float(t48_off_tel.get("localShadowWeight", 0.0)), 6),
            "main_draws": int(t48_off_tel.get("mainDraws", 0)),
            "triangles": int(t48_off_tel.get("triangles", 0)),
        },
        "checks": {},
        "aligned": True,
    }

    h4b_vid = _load_json_if_exists(H4B_VIDEO_MANIFEST_PATH)
    if h4b_vid:
        scale_clip = (h4b_vid.get("clips") or {}).get("scale_10s") or {}
        h4b_cfg = scale_clip.get("config") or {}
        h4b_mid = (scale_clip.get("kinematics_telemetry") or {}).get("frame_144_mid") or {}
        if h4b_mid:
            snap = result["h4d_t48_ringoff_snapshot"]
            vid_ok = (
                snap["camera"] == h4b_cfg.get("camera")
                and snap["renderMode"] == h4b_cfg.get("renderMode")
                and snap["frustumCulling"] == bool(h4b_cfg.get("frustumCulling"))
                and snap["shadingMode"] == h4b_cfg.get("shadingMode")
                and snap["numSegments"] == int(h4b_cfg.get("numSegments", 10))
                and abs(snap["y_m"] - float(h4b_mid.get("y_m", 0.0))) <= 1e-4
                and abs(snap["v_m_s"] - float(h4b_mid.get("v_m_s", 0.0))) <= 1e-3
                and abs(snap["cam_dist_to_climber_m"] - float(h4b_mid.get("cam_dist_to_climber_m", 0.0))) <= 0.02
                and abs(snap["local_shadow_weight"] - float(h4b_mid.get("local_shadow_weight", 0.0))) <= 1e-5
                and snap["main_draws"] == int(h4b_mid.get("main_draws", -1))
                and snap["triangles"] == int(h4b_mid.get("triangles", -1))
            )
            result["checks"]["h4b_video_manifest_frame_144_mid"] = {
                "ref_file": "exp_elevator_h4b/deliverables/videos/video_manifest.json",
                "h4b_ref": {
                    "camera": h4b_cfg.get("camera"),
                    "renderMode": h4b_cfg.get("renderMode"),
                    "frustumCulling": h4b_cfg.get("frustumCulling"),
                    "shadingMode": h4b_cfg.get("shadingMode"),
                    "numSegments": h4b_cfg.get("numSegments"),
                    "t_s": h4b_mid.get("t_s"),
                    "y_m": h4b_mid.get("y_m"),
                    "v_m_s": h4b_mid.get("v_m_s"),
                    "cam_dist_to_climber_m": h4b_mid.get("cam_dist_to_climber_m"),
                    "local_shadow_weight": h4b_mid.get("local_shadow_weight"),
                    "main_draws": h4b_mid.get("main_draws"),
                    "triangles": h4b_mid.get("triangles"),
                },
                "aligned": vid_ok,
            }
            if not vid_ok:
                result["aligned"] = False

    h4b_qa = _load_json_if_exists(H4B_QA_REPORT_PATH)
    if h4b_qa:
        rep_close = (
            (h4b_qa.get("representative_1080p_and_playback") or {})
            .get("frames_1920x1080", {})
            .get("close_t48")
        )
        if rep_close:
            snap = result["h4d_t48_ringoff_snapshot"]
            qa_ok = (
                abs(snap["y_m"] - float(rep_close.get("climber_y_m", 0.0))) <= 1e-3
                and abs(snap["cam_dist_to_climber_m"] - float(rep_close.get("cam_dist_to_climber_m", 0.0))) <= 0.02
                and abs(snap["local_shadow_weight"] - float(rep_close.get("local_shadow_weight", 0.0))) <= 1e-5
            )
            result["checks"]["h4b_qa_rep_1080p_close_t48"] = {
                "ref_file": "exp_elevator_h4b/deliverables/h4b_qa_report.json",
                "ref_image": rep_close.get("file"),
                "h4b_ref": {
                    "t_s": rep_close.get("t_s"),
                    "climber_y_m": rep_close.get("climber_y_m"),
                    "climber_v_m_s": rep_close.get("climber_v_m_s"),
                    "cam_dist_to_climber_m": rep_close.get("cam_dist_to_climber_m"),
                    "local_shadow_weight": rep_close.get("local_shadow_weight"),
                },
                "aligned": qa_ok,
            }
            if not qa_ok:
                result["aligned"] = False

    return result


def cross_check_h4b_alignment_t29(t29_auto_tel: dict[str, Any]) -> dict[str, Any]:
    """Cross-checks t=2.900s camera/climber/localShadow telemetry against H4b mid_t29 reference."""
    snap = {
        "t_s": round(float(t29_auto_tel.get("t", 0.0)), 4),
        "y_m": round(float(t29_auto_tel.get("y", 0.0)), 4),
        "v_m_s": round(float(t29_auto_tel.get("v", 0.0)), 4),
        "cam_dist_to_climber_m": round(float(t29_auto_tel.get("camDistToClimber", 0.0)), 3),
        "local_shadow_weight": round(float(t29_auto_tel.get("localShadowWeight", 0.0)), 6),
    }
    result: dict[str, Any] = {
        "h4d_t29_snapshot": snap,
        "aligned": True,
    }
    h4b_qa = _load_json_if_exists(H4B_QA_REPORT_PATH)
    if h4b_qa:
        mid_t29 = (
            (h4b_qa.get("representative_1080p_and_playback") or {})
            .get("frames_1920x1080", {})
            .get("mid_t29")
        )
        if mid_t29:
            ok = (
                abs(snap["y_m"] - float(mid_t29.get("climber_y_m", 0.0))) <= 1e-2
                and abs(snap["cam_dist_to_climber_m"] - float(mid_t29.get("cam_dist_to_climber_m", 0.0))) <= 0.02
                and abs(snap["local_shadow_weight"] - float(mid_t29.get("local_shadow_weight", 0.0))) <= 1e-4
            )
            result["h4b_qa_rep_1080p_mid_t29"] = {
                "ref_file": "exp_elevator_h4b/deliverables/h4b_qa_report.json",
                "ref_image": mid_t29.get("file"),
                "h4b_ref": {
                    "t_s": mid_t29.get("t_s"),
                    "climber_y_m": mid_t29.get("climber_y_m"),
                    "cam_dist_to_climber_m": mid_t29.get("cam_dist_to_climber_m"),
                    "local_shadow_weight": mid_t29.get("local_shadow_weight"),
                },
                "aligned": ok,
            }
            result["aligned"] = ok
    return result


def _is_valid_crossing_cache(
    fp_off: Path,
    fp_auto: Path,
    fp_meta: Path,
    expected_t: float,
    expected_strength: float,
) -> bool:
    if not (fp_off.is_file() and fp_auto.is_file() and fp_meta.is_file()):
        return False
    try:
        meta = json.loads(fp_meta.read_text(encoding="utf-8"))
        return (
            meta.get("cache_schema_version") == CACHE_SCHEMA_VERSION
            and abs(float(meta.get("t_target_s", -1.0)) - expected_t) <= 1e-5
            and abs(float(meta.get("ring_struct_strength", -1.0)) - expected_strength) <= 1e-6
        )
    except Exception:
        return False


def _is_valid_threshold_cache(
    fp_auto: Path,
    fp_meta: Path,
    expected_t: float,
    expected_strength: float,
) -> bool:
    if not (fp_auto.is_file() and fp_meta.is_file()):
        return False
    try:
        meta = json.loads(fp_meta.read_text(encoding="utf-8"))
        return (
            meta.get("cache_schema_version") == CACHE_SCHEMA_VERSION
            and abs(float(meta.get("t_target_s", -1.0)) - expected_t) <= 1e-5
            and abs(float(meta.get("ring_struct_strength", -1.0)) - expected_strength) <= 1e-6
        )
    except Exception:
        return False


def _encode_h264_mp4(
    out_mp4: Path,
    frame_iter,
    crf: int,
    preset: str,
) -> float:
    """Encodes an iterable of 1280x720 RGB PIL.Images to H.264 CRF yuv420p +faststart atomically."""
    tmp_mp4 = out_mp4.parent / f".{out_mp4.name}.tmp.mp4"
    if tmp_mp4.exists():
        tmp_mp4.unlink()

    t_enc0 = time.perf_counter()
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

        for im in frame_iter:
            if im.size != (WIDTH, HEIGHT):
                raise RuntimeError(f"Expected {(WIDTH, HEIGHT)} frame for {out_mp4.name}, got {im.size}")
            video_frame = av.VideoFrame.from_image(im)
            for pkt in stream.encode(video_frame):
                container.mux(pkt)

        for pkt in stream.encode():
            container.mux(pkt)
        container.close()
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

    return time.perf_counter() - t_enc0


def capture_crossing_clip(
    page: Any,
    out_dir: Path,
    strength: float,
    crf: int,
    preset: str,
    frame_cache_dir: Path | None,
    max_new_frames: int,
    gl_errors: list[dict[str, Any]],
) -> dict[str, Any] | None:
    clip_id = "crossing"
    total_frames = CROSSING_TOTAL_FRAMES
    out_auto_mp4 = out_dir / CROSSING_AUTO_FILENAME
    out_split_mp4 = out_dir / CROSSING_SPLIT_FILENAME

    cache_clip_dir: Path | None = None
    if frame_cache_dir is not None:
        cache_clip_dir = frame_cache_dir / f"crossing_{strength_cache_tag(strength)}"
        cache_clip_dir.mkdir(parents=True, exist_ok=True)

    print(
        f"[{clip_id}] Resetting baseline & warming RingAuto (strength={strength:.2f}) at t={CROSSING_T_START:.3f}s...",
        flush=True,
    )
    page.evaluate("async () => await window.__ELEVATOR_H4D__.resetBaseline()")
    init_patch = {
        **BASE_CLIP_STATE,
        "ringStructMode": "RingAuto",
        "ringStructStrength": strength,
        "t": CROSSING_T_START,
    }
    page.evaluate("async (patch) => await window.__ELEVATOR_H4D__.setState(patch)", init_patch)
    ready_audit = page.evaluate("async () => await window.__ELEVATOR_H4D__.waitForRingStructReady(15000)")
    if not (ready_audit and ready_audit.get("ringStructLoaded") and ready_audit.get("ringStructReady")):
        raise RuntimeError(
            f"[{clip_id}] Ring structure texture failed to become ready before capture: {ready_audit}"
        )

    assembly_snapshot = page.evaluate(
        """
        () => {
          const m = window.__ELEVATOR_H4D__.getAssemblyMetrics();
          return {
            numSegments: m.state.numSegments,
            renderMode: m.state.renderMode,
            frustumCulling: Boolean(m.state.frustumCulling),
            camera: m.state.camera,
            shadingMode: m.state.shadingMode,
            sunPreset: m.state.sunPreset,
            ringStructMode: m.state.ringStructMode,
            ringStructStrength: m.state.ringStructStrength,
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

    t_wall0 = time.perf_counter()

    def _render_pair(fi: int) -> tuple[Image.Image, bytes, Image.Image, bytes, dict[str, Any]]:
        ts = frame_timestamp(CROSSING_T_START, fi)

        tr0 = time.perf_counter()
        res_off = page.evaluate(
            JS_SET_RING_MODE_AND_CAPTURE_PNG,
            {"ringStructMode": "RingOff", "ringStructStrength": strength, "t": ts},
        )
        dt_off = time.perf_counter() - tr0

        tr1 = time.perf_counter()
        res_auto = page.evaluate(
            JS_SET_RING_MODE_AND_CAPTURE_PNG,
            {"ringStructMode": "RingAuto", "ringStructStrength": strength, "t": ts},
        )
        dt_auto = time.perf_counter() - tr1

        im_off, raw_off = decode_png_data_url(res_off["dataUrl"])
        im_auto, raw_auto = decode_png_data_url(res_auto["dataUrl"])
        diff_stats = compute_rgb_diff_metrics(im_off, im_auto)

        tel_off = res_off["tel"]
        tel_auto = res_auto["tel"]
        r0_off = extract_ring_row(tel_off, "ring_0")
        r0_auto = extract_ring_row(tel_auto, "ring_0")

        gl_err_off = int(res_off.get("glError", 0))
        gl_err_auto = int(res_auto.get("glError", 0))
        if gl_err_off != 0:
            gl_errors.append({"clip": clip_id, "frame": fi, "mode": "RingOff", "gl_error": gl_err_off})
        if gl_err_auto != 0:
            gl_errors.append({"clip": clip_id, "frame": fi, "mode": "RingAuto", "gl_error": gl_err_auto})

        meta: dict[str, Any] = {
            "cache_schema_version": CACHE_SCHEMA_VERSION,
            "frame_index": fi,
            "t_target_s": ts,
            "t_s": round(float(tel_auto["t"]), 6),
            "ring_struct_strength": round(float(strength), 6),
            "y_m": round(float(tel_auto["y"]), 6),
            "v_m_s": round(float(tel_auto["v"]), 6),
            "phase": str(tel_auto["phase"]),
            "camera_stage": str(tel_auto["cameraStage"]),
            "cam_dist_to_climber_m": round(float(tel_auto["camDistToClimber"]), 3),
            "local_shadow_weight": round(float(tel_auto["localShadowWeight"]), 6),
            "local_shadow_active": bool(tel_auto["localShadowActive"]),
            "ring0_off_weight": round(float(r0_off["effectiveWeight"]), 6),
            "ring0_auto_weight": round(float(r0_auto["effectiveWeight"]), 6),
            "ring0_dist_m": round(float(r0_auto["distM"]), 3),
            "ring0_diam_frac_h": round(float(r0_auto["diamFracH"]), 6),
            "ring0_projected_px": round(float(r0_auto["projectedOuterPx"]), 2),
            "ring0_visible": bool(r0_auto["visibleInFrustum"]),
            "main_draws_off": int(tel_off["mainDraws"]),
            "main_draws_auto": int(tel_auto["mainDraws"]),
            "triangles_off": int(tel_off["triangles"]),
            "triangles_auto": int(tel_auto["triangles"]),
            "global_shadow_draws_off": int(tel_off["globalShadowDraws"]),
            "local_shadow_draws_off": int(tel_off["localShadowDraws"]),
            "ring_struct_loaded": bool(tel_auto["ringStructLoaded"]),
            "ring_struct_ready": bool(tel_auto["ringStructReady"]),
            "ring_struct_status": str(tel_auto["ringStructStatus"]),
            "ring_struct_tex_handle_id": int(tel_auto["ringStructTexHandleId"]),
            "active_ring_count": int(tel_auto["activeRingCount"]),
            "unique_ring_tex_handles": int(tel_auto["uniqueRingTexHandlesAcrossActiveRings"]),
            "all_active_rings_share_single_tex": bool(tel_auto["allActiveRingsShareSingleTexture"]),
            "proto_hash_effective_match": bool(tel_auto["protoHashEffectiveMatch"]),
            "tex_hash_match": bool(tel_auto["texHashMatch"]),
            "off_vs_auto_max_rgb_diff": int(diff_stats["max_rgb_diff"]),
            "off_vs_auto_mae": float(diff_stats["mae"]),
            "gl_error_off": gl_err_off,
            "gl_error_auto": gl_err_auto,
            "_render_off_s": round(dt_off, 6),
            "_render_auto_s": round(dt_auto, 6),
        }
        if fi == CROSSING_T48_INDEX:
            meta["_t48_off_tel_snapshot"] = {
                "t": tel_off["t"],
                "y": tel_off["y"],
                "v": tel_off["v"],
                "camera": tel_off["camera"],
                "renderMode": tel_off["renderMode"],
                "frustumCulling": tel_off["frustumCulling"],
                "shadingMode": tel_off["shadingMode"],
                "sunPreset": tel_off["sunPreset"],
                "numSegments": tel_off["numSegments"],
                "camDistToClimber": tel_off["camDistToClimber"],
                "localShadowWeight": tel_off["localShadowWeight"],
                "mainDraws": tel_off["mainDraws"],
                "triangles": tel_off["triangles"],
            }
        return im_off, raw_off, im_auto, raw_auto, meta

    # Stage 1: Resumable lossless PNG+JSON render pass
    in_memory_pairs: list[tuple[Image.Image, Image.Image, dict[str, Any]]] = []
    if cache_clip_dir is not None:
        new_rendered = 0
        for fi in range(total_frames):
            ts = frame_timestamp(CROSSING_T_START, fi)
            fp_off = cache_clip_dir / f"off_{fi:03d}.png"
            fp_auto = cache_clip_dir / f"auto_{fi:03d}.png"
            fp_meta = cache_clip_dir / f"frame_{fi:03d}.json"
            if _is_valid_crossing_cache(fp_off, fp_auto, fp_meta, ts, strength):
                continue
            if max_new_frames > 0 and new_rendered >= max_new_frames:
                elapsed = time.perf_counter() - t_wall0
                print(
                    f"[{clip_id}] CHUNK_COMPLETE: rendered {new_rendered} fresh pairs "
                    f"(next missing frame={fi}/{total_frames}, wall={elapsed:.1f}s)",
                    flush=True,
                )
                return None

            _, raw_off, _, raw_auto, meta = _render_pair(fi)
            tmp_off = cache_clip_dir / f".off_{fi:03d}.png.tmp"
            tmp_off.write_bytes(raw_off)
            os.replace(tmp_off, fp_off)

            tmp_auto = cache_clip_dir / f".auto_{fi:03d}.png.tmp"
            tmp_auto.write_bytes(raw_auto)
            os.replace(tmp_auto, fp_auto)

            tmp_meta = cache_clip_dir / f".frame_{fi:03d}.json.tmp"
            tmp_meta.write_text(json.dumps(meta), encoding="utf-8")
            os.replace(tmp_meta, fp_meta)

            new_rendered += 1
            if (fi + 1) % 15 == 0 or fi == total_frames - 1 or new_rendered == max_new_frames:
                elapsed = time.perf_counter() - t_wall0
                print(
                    f"  [{clip_id}] cached {fi + 1}/{total_frames} (new={new_rendered}, "
                    f"t={meta['t_s']:.3f}s, y={meta['y_m']:+.2f}m, r0_w={meta['ring0_auto_weight']:.2f}, "
                    f"diff={meta['off_vs_auto_max_rgb_diff']}, wall={elapsed:.1f}s)",
                    flush=True,
                )
    else:
        for fi in range(total_frames):
            im_off, _, im_auto, _, meta = _render_pair(fi)
            in_memory_pairs.append((im_off, im_auto, meta))
            if (fi + 1) % 15 == 0 or fi == total_frames - 1:
                elapsed = time.perf_counter() - t_wall0
                print(
                    f"  [{clip_id}] rendered {fi + 1}/{total_frames} "
                    f"(t={meta['t_s']:.3f}s, y={meta['y_m']:+.2f}m, r0_w={meta['ring0_auto_weight']:.2f}, "
                    f"diff={meta['off_vs_auto_max_rgb_diff']}, wall={elapsed:.1f}s)",
                    flush=True,
                )

    # Load all frame metadata & compute aggregate SwiftShader render timings + verification gates
    frame_metas: list[dict[str, Any]] = []
    render_off_s = 0.0
    render_auto_s = 0.0
    t48_off_snapshot: dict[str, Any] | None = None

    if cache_clip_dir is not None:
        for fi in range(total_frames):
            meta = json.loads((cache_clip_dir / f"frame_{fi:03d}.json").read_text(encoding="utf-8"))
            render_off_s += float(meta.get("_render_off_s", 0.0))
            render_auto_s += float(meta.get("_render_auto_s", 0.0))
            if fi == CROSSING_T48_INDEX and isinstance(meta.get("_t48_off_tel_snapshot"), dict):
                t48_off_snapshot = dict(meta["_t48_off_tel_snapshot"])
            frame_metas.append({k: v for k, v in meta.items() if not k.startswith("_")})
    else:
        for fi, (_, _, meta) in enumerate(in_memory_pairs):
            render_off_s += float(meta.get("_render_off_s", 0.0))
            render_auto_s += float(meta.get("_render_auto_s", 0.0))
            if fi == CROSSING_T48_INDEX and isinstance(meta.get("_t48_off_tel_snapshot"), dict):
                t48_off_snapshot = dict(meta["_t48_off_tel_snapshot"])
            frame_metas.append({k: v for k, v in meta.items() if not k.startswith("_")})

    # Stage 2a: Encode clean unlabeled RingAuto MP4
    first_auto_img: Image.Image | None = None
    mid_auto_img: Image.Image | None = None
    last_auto_img: Image.Image | None = None

    def _iter_clean_auto_frames():
        nonlocal first_auto_img, mid_auto_img, last_auto_img
        for fi in range(total_frames):
            if cache_clip_dir is not None:
                with Image.open(cache_clip_dir / f"auto_{fi:03d}.png") as im_raw:
                    im = im_raw.convert("RGB")
            else:
                im = in_memory_pairs[fi][1]
            if fi == 0:
                first_auto_img = im.copy()
            elif fi == CROSSING_T48_INDEX:
                mid_auto_img = im.copy()
            elif fi == total_frames - 1:
                last_auto_img = im.copy()
            yield im

    print(f"  [{clip_id}] Encoding clean unlabeled RingAuto -> {out_auto_mp4.name}...", flush=True)
    auto_encode_s = _encode_h264_mp4(out_auto_mp4, _iter_clean_auto_frames(), crf=crf, preset=preset)

    # Stage 2b: Encode 50/50 split-screen RingOff | RingAuto MP4
    def _iter_split_frames():
        for fi in range(total_frames):
            meta = frame_metas[fi]
            if cache_clip_dir is not None:
                with Image.open(cache_clip_dir / f"off_{fi:03d}.png") as off_raw:
                    im_off = off_raw.convert("RGB")
                with Image.open(cache_clip_dir / f"auto_{fi:03d}.png") as auto_raw:
                    im_auto = auto_raw.convert("RGB")
            else:
                im_off = in_memory_pairs[fi][0]
                im_auto = in_memory_pairs[fi][1]
            yield compose_crossing_split_frame(
                im_off=im_off,
                im_auto=im_auto,
                t_s=float(meta["t_s"]),
                ring0_weight=float(meta["ring0_auto_weight"]),
                strength=strength,
            )

    print(f"  [{clip_id}] Encoding RingOff | RingAuto split -> {out_split_mp4.name}...", flush=True)
    split_encode_s = _encode_h264_mp4(out_split_mp4, _iter_split_frames(), crf=crf, preset=preset)

    # Stage 3: Verification gates
    r0_auto_weights = [float(m["ring0_auto_weight"]) for m in frame_metas]
    r0_off_weights = [float(m["ring0_off_weight"]) for m in frame_metas]
    off_vs_auto_diffs = [int(m["off_vs_auto_max_rgb_diff"]) for m in frame_metas]
    off_vs_auto_maes = [float(m["off_vs_auto_mae"]) for m in frame_metas]

    ring0_all_w1 = len(frame_metas) == total_frames and all(w >= 1.0 - 1e-6 for w in r0_auto_weights)
    ring0_off_all_w0 = len(frame_metas) == total_frames and all(w <= 1e-6 for w in r0_off_weights)
    main_draws_identical = all(int(m["main_draws_off"]) == int(m["main_draws_auto"]) for m in frame_metas)
    triangles_identical = all(int(m["triangles_off"]) == int(m["triangles_auto"]) for m in frame_metas)
    ring_detail_visible_all = bool(off_vs_auto_diffs) and min(off_vs_auto_diffs) > 0
    shared_tex_ok = all(
        bool(m["ring_struct_loaded"])
        and bool(m["ring_struct_ready"])
        and bool(m["all_active_rings_share_single_tex"])
        and int(m["unique_ring_tex_handles"]) == 1
        for m in frame_metas
    )
    hashes_ok = all(bool(m["proto_hash_effective_match"]) and bool(m["tex_hash_match"]) for m in frame_metas)
    zero_clip_gl_errors = all(
        int(m.get("gl_error_off", 0)) == 0 and int(m.get("gl_error_auto", 0)) == 0
        for m in frame_metas
    )
    start_vs_end_diff = (
        max_rgb_diff(first_auto_img, last_auto_img)
        if (first_auto_img is not None and last_auto_img is not None)
        else 0
    )
    start_vs_mid_diff = (
        max_rgb_diff(first_auto_img, mid_auto_img)
        if (first_auto_img is not None and mid_auto_img is not None)
        else 0
    )
    motion_verified = start_vs_end_diff > 0 and start_vs_mid_diff > 0

    h4b_alignment = (
        cross_check_h4b_alignment_t48(t48_off_snapshot)
        if t48_off_snapshot is not None
        else {"aligned": False, "error": "Missing t=4.800s RingOff snapshot"}
    )

    crossing_passed = (
        ring0_all_w1
        and ring0_off_all_w0
        and main_draws_identical
        and triangles_identical
        and ring_detail_visible_all
        and shared_tex_ok
        and hashes_ok
        and zero_clip_gl_errors
        and motion_verified
        and bool(h4b_alignment.get("aligned", False))
    )

    # Stage 4: Independent pure-CPU PyAV H.264 decode benchmarks
    print(f"  [{clip_id}] Running independent PyAV decode benchmarks...", flush=True)
    decode_auto = benchmark_video_decode(out_auto_mp4, expected_frames=total_frames)
    decode_split = benchmark_video_decode(out_split_mp4, expected_frames=total_frames)
    print(
        f"  [{clip_id}] Decode auto: {decode_auto['width']}x{decode_auto['height']}x{decode_auto['frames']}f, "
        f"{decode_auto['bytes']:,} B, {decode_auto['decode_fps']} fps, faststart={decode_auto['faststart_moov_before_mdat']}",
        flush=True,
    )
    print(
        f"  [{clip_id}] Decode split: {decode_split['width']}x{decode_split['height']}x{decode_split['frames']}f, "
        f"{decode_split['bytes']:,} B, {decode_split['decode_fps']} fps, faststart={decode_split['faststart_moov_before_mdat']}",
        flush=True,
    )

    render_total_s = render_off_s + render_auto_s
    sorted_diffs = sorted(off_vs_auto_diffs)
    sorted_maes = sorted(off_vs_auto_maes)

    return {
        "clip_id": clip_id,
        "kind": "ring_crossing_dual_output",
        "description": (
            "67-frame (2.233 s @ 30 fps, t=3.600..5.800 s inclusive) 1280x720 ring_0 open-bore "
            "crossing showcase in cam_scale_tracking_10s (Mode C + frustumCulling=true, F3, 10 segments). "
            "Emits both a clean unlabeled RingAuto clip and a 50/50 vertical split RingOff|RingAuto clip."
        ),
        "config": {
            **BASE_CLIP_STATE,
            "ringStructStrength": strength,
            "modes_rendered": ["RingOff", "RingAuto"],
        },
        "assembly_metrics_snapshot": assembly_snapshot,
        "frames": total_frames,
        "fps": FPS,
        "duration_s": CROSSING_DURATION_S,
        "time_range_s": [
            frame_timestamp(CROSSING_T_START, 0),
            frame_timestamp(CROSSING_T_START, total_frames - 1),
        ],
        "outputs": {
            "auto_clean": {
                "file": out_auto_mp4.name,
                "rel_path": decode_auto["rel_path"],
                "labeled": False,
                "x264_encode_s": round(auto_encode_s, 3),
                "decode_benchmark": decode_auto,
            },
            "split_off_vs_auto": {
                "file": out_split_mp4.name,
                "rel_path": decode_split["rel_path"],
                "labeled": True,
                "layout": "1280x720 50/50 split (left 639px RingOff | 2px gold divider | right 639px RingAuto + top pills)",
                "compose_and_x264_encode_s": round(split_encode_s, 3),
                "decode_benchmark": decode_split,
            },
        },
        "timing_breakdown": {
            "swiftshader_render_and_readback_total_s": round(render_total_s, 3),
            "swiftshader_ring_off_render_s": round(render_off_s, 3),
            "swiftshader_ring_auto_render_s": round(render_auto_s, 3),
            "mean_swiftshader_ms_per_frame_pair": round((render_total_s * 1000.0) / total_frames, 2),
            "x264_encode_auto_clean_s": round(auto_encode_s, 3),
            "compose_and_x264_encode_split_s": round(split_encode_s, 3),
            "total_encode_s": round(auto_encode_s + split_encode_s, 3),
            "note": (
                "Offline headless SwiftShader WebGL2 render + lossless PNG readback time is strictly "
                "separated from CPU Pillow/libx264 encode time and from independent pure-CPU PyAV decode_fps."
            ),
        },
        "h4b_reference_alignment": h4b_alignment,
        "verification": {
            "frame_count": len(frame_metas),
            "expected_frame_count": total_frames,
            "ring0_auto_weight_min": round(min(r0_auto_weights), 6),
            "ring0_auto_weight_max": round(max(r0_auto_weights), 6),
            "ring0_auto_weight_all_1_0": ring0_all_w1,
            "ring0_off_weight_all_0_0": ring0_off_all_w0,
            "main_draws_identical_off_vs_auto": main_draws_identical,
            "triangles_identical_off_vs_auto": triangles_identical,
            "main_draws_range": [
                min(int(m["main_draws_auto"]) for m in frame_metas),
                max(int(m["main_draws_auto"]) for m in frame_metas),
            ],
            "off_vs_auto_max_rgb_diff_min": sorted_diffs[0],
            "off_vs_auto_max_rgb_diff_median": sorted_diffs[len(sorted_diffs) // 2],
            "off_vs_auto_max_rgb_diff_max": sorted_diffs[-1],
            "off_vs_auto_mae_min": round(sorted_maes[0], 6),
            "off_vs_auto_mae_median": round(sorted_maes[len(sorted_maes) // 2], 6),
            "off_vs_auto_mae_max": round(sorted_maes[-1], 6),
            "ring_detail_visible_all_frames": ring_detail_visible_all,
            "single_shared_tex_handle_verified": shared_tex_ok,
            "pinned_hashes_verified": hashes_ok,
            "zero_gl_errors": zero_clip_gl_errors,
            "start_vs_end_auto_max_rgb_diff": int(start_vs_end_diff),
            "start_vs_mid_auto_max_rgb_diff": int(start_vs_mid_diff),
            "motion_verified": motion_verified,
            "h4b_t48_alignment_ok": bool(h4b_alignment.get("aligned", False)),
            "key_frames": {
                "first_t3p6": frame_metas[0],
                "crossing_t4p8": frame_metas[CROSSING_T48_INDEX],
                "last_t5p8": frame_metas[-1],
            },
            "passed": crossing_passed,
        },
        "clip_verification_passed": bool(crossing_passed),
        "decode_integrity_passed": bool(
            decode_auto["decoded_integrity_ok"] and decode_split["decoded_integrity_ok"]
        ),
    }


def capture_threshold_clip(
    page: Any,
    out_dir: Path,
    strength: float,
    crf: int,
    preset: str,
    frame_cache_dir: Path | None,
    max_new_frames: int,
    gl_errors: list[dict[str, Any]],
) -> dict[str, Any] | None:
    clip_id = "threshold"
    total_frames = THRESHOLD_TOTAL_FRAMES
    out_mp4 = out_dir / THRESHOLD_AUTO_FILENAME

    cache_clip_dir: Path | None = None
    if frame_cache_dir is not None:
        cache_clip_dir = frame_cache_dir / f"threshold_{strength_cache_tag(strength)}"
        cache_clip_dir.mkdir(parents=True, exist_ok=True)

    print(
        f"[{clip_id}] Resetting baseline & preparing RingAuto ramp (strength={strength:.2f}) "
        f"over t={THRESHOLD_T_START:.3f}..{THRESHOLD_T_END:.3f}s...",
        flush=True,
    )
    page.evaluate("async () => await window.__ELEVATOR_H4D__.resetBaseline()")
    init_patch = {
        **BASE_CLIP_STATE,
        "ringStructMode": "RingAuto",
        "ringStructStrength": strength,
        "t": THRESHOLD_T_START,
    }
    page.evaluate("async (patch) => await window.__ELEVATOR_H4D__.setState(patch)", init_patch)
    # At t = 2.6 s, ring_0 diamFracH > 0.14 (prefetch triggered around t ~ 2.4 s), while w == 0.000.
    # Await prefetch readiness before frame 0 so no async upload occurs mid-ramp.
    ready_audit = page.evaluate("async () => await window.__ELEVATOR_H4D__.waitForRingStructReady(15000)")
    if not (ready_audit and ready_audit.get("ringStructLoaded") and ready_audit.get("ringStructReady")):
        raise RuntimeError(
            f"[{clip_id}] Ring structure texture failed to prefetch/become ready at t={THRESHOLD_T_START}: {ready_audit}"
        )

    t_wall0 = time.perf_counter()

    def _render_auto_frame(fi: int) -> tuple[Image.Image, bytes, dict[str, Any]]:
        ts = frame_timestamp(THRESHOLD_T_START, fi)
        tr0 = time.perf_counter()
        res = page.evaluate(JS_RENDER_AUTO_AND_CAPTURE_PNG, {"t": ts})
        dt_r = time.perf_counter() - tr0

        im_auto, raw_auto = decode_png_data_url(res["dataUrl"])
        tel = res["tel"]
        r0 = extract_ring_row(tel, "ring_0")
        per_ring = tel.get("perRingTable", []) or []
        max_all_ring_w = max((float(r.get("effectiveWeight", 0.0)) for r in per_ring), default=0.0)

        gl_err = int(res.get("glError", 0))
        if gl_err != 0:
            gl_errors.append({"clip": clip_id, "frame": fi, "mode": "RingAuto", "gl_error": gl_err})

        meta: dict[str, Any] = {
            "cache_schema_version": CACHE_SCHEMA_VERSION,
            "frame_index": fi,
            "t_target_s": ts,
            "t_s": round(float(tel["t"]), 6),
            "ring_struct_strength": round(float(strength), 6),
            "y_m": round(float(tel["y"]), 6),
            "v_m_s": round(float(tel["v"]), 6),
            "phase": str(tel["phase"]),
            "camera_stage": str(tel["cameraStage"]),
            "cam_dist_to_climber_m": round(float(tel["camDistToClimber"]), 3),
            "local_shadow_weight": round(float(tel["localShadowWeight"]), 6),
            "local_shadow_active": bool(tel["localShadowActive"]),
            "ring0_dist_m": round(float(r0["distM"]), 3),
            "ring0_diam_frac_h": round(float(r0["diamFracH"]), 6),
            "ring0_projected_px": round(float(r0["projectedOuterPx"]), 2),
            "ring0_natural_weight": round(float(r0["naturalAutoWeight"]), 6),
            "ring0_effective_weight": round(float(r0["effectiveWeight"]), 6),
            "ring0_visible": bool(r0["visibleInFrustum"]),
            "max_all_rings_effective_weight": round(max_all_ring_w, 6),
            "main_draws": int(tel["mainDraws"]),
            "triangles": int(tel["triangles"]),
            "ring_struct_loaded": bool(tel["ringStructLoaded"]),
            "ring_struct_ready": bool(tel["ringStructReady"]),
            "ring_struct_status": str(tel["ringStructStatus"]),
            "ring_struct_tex_handle_id": int(tel["ringStructTexHandleId"]),
            "active_ring_count": int(tel["activeRingCount"]),
            "unique_ring_tex_handles": int(tel["uniqueRingTexHandlesAcrossActiveRings"]),
            "all_active_rings_share_single_tex": bool(tel["allActiveRingsShareSingleTexture"]),
            "proto_hash_effective_match": bool(tel["protoHashEffectiveMatch"]),
            "tex_hash_match": bool(tel["texHashMatch"]),
            "gl_error": gl_err,
            "_render_auto_s": round(dt_r, 6),
        }
        if fi == THRESHOLD_T29_INDEX:
            meta["_t29_tel_snapshot"] = {
                "t": tel["t"],
                "y": tel["y"],
                "v": tel["v"],
                "camDistToClimber": tel["camDistToClimber"],
                "localShadowWeight": tel["localShadowWeight"],
            }
        return im_auto, raw_auto, meta

    # Stage 1: Resumable lossless raw PNG+JSON render pass
    in_memory_frames: list[tuple[Image.Image, dict[str, Any]]] = []
    if cache_clip_dir is not None:
        new_rendered = 0
        for fi in range(total_frames):
            ts = frame_timestamp(THRESHOLD_T_START, fi)
            fp_auto = cache_clip_dir / f"auto_{fi:03d}.png"
            fp_meta = cache_clip_dir / f"frame_{fi:03d}.json"
            if _is_valid_threshold_cache(fp_auto, fp_meta, ts, strength):
                continue
            if max_new_frames > 0 and new_rendered >= max_new_frames:
                elapsed = time.perf_counter() - t_wall0
                print(
                    f"[{clip_id}] CHUNK_COMPLETE: rendered {new_rendered} fresh frames "
                    f"(next missing frame={fi}/{total_frames}, wall={elapsed:.1f}s)",
                    flush=True,
                )
                return None

            _, raw_auto, meta = _render_auto_frame(fi)
            tmp_auto = cache_clip_dir / f".auto_{fi:03d}.png.tmp"
            tmp_auto.write_bytes(raw_auto)
            os.replace(tmp_auto, fp_auto)

            tmp_meta = cache_clip_dir / f".frame_{fi:03d}.json.tmp"
            tmp_meta.write_text(json.dumps(meta), encoding="utf-8")
            os.replace(tmp_meta, fp_meta)

            new_rendered += 1
            if (fi + 1) % 10 == 0 or fi == total_frames - 1 or new_rendered == max_new_frames:
                elapsed = time.perf_counter() - t_wall0
                print(
                    f"  [{clip_id}] cached {fi + 1}/{total_frames} (new={new_rendered}, "
                    f"t={meta['t_s']:.3f}s, r0_diam={meta['ring0_diam_frac_h']*100:.1f}%, "
                    f"r0_w={meta['ring0_effective_weight']:.3f}, wLocal={meta['local_shadow_weight']:.3f}, "
                    f"wall={elapsed:.1f}s)",
                    flush=True,
                )
    else:
        for fi in range(total_frames):
            im_auto, _, meta = _render_auto_frame(fi)
            in_memory_frames.append((im_auto, meta))
            if (fi + 1) % 10 == 0 or fi == total_frames - 1:
                elapsed = time.perf_counter() - t_wall0
                print(
                    f"  [{clip_id}] rendered {fi + 1}/{total_frames} "
                    f"(t={meta['t_s']:.3f}s, r0_w={meta['ring0_effective_weight']:.3f}, "
                    f"wLocal={meta['local_shadow_weight']:.3f}, wall={elapsed:.1f}s)",
                    flush=True,
                )

    # Load metadata + compute raw consecutive-frame diffs & encode telemetry-labeled MP4
    frame_metas: list[dict[str, Any]] = []
    render_auto_s = 0.0
    t29_snapshot: dict[str, Any] | None = None

    if cache_clip_dir is not None:
        for fi in range(total_frames):
            meta = json.loads((cache_clip_dir / f"frame_{fi:03d}.json").read_text(encoding="utf-8"))
            render_auto_s += float(meta.get("_render_auto_s", 0.0))
            if fi == THRESHOLD_T29_INDEX and isinstance(meta.get("_t29_tel_snapshot"), dict):
                t29_snapshot = dict(meta["_t29_tel_snapshot"])
            frame_metas.append({k: v for k, v in meta.items() if not k.startswith("_")})
    else:
        for fi, (_, meta) in enumerate(in_memory_frames):
            render_auto_s += float(meta.get("_render_auto_s", 0.0))
            if fi == THRESHOLD_T29_INDEX and isinstance(meta.get("_t29_tel_snapshot"), dict):
                t29_snapshot = dict(meta["_t29_tel_snapshot"])
            frame_metas.append({k: v for k, v in meta.items() if not k.startswith("_")})

    consec_steps: list[dict[str, Any]] = []
    first_raw_img: Image.Image | None = None
    last_raw_img: Image.Image | None = None
    prev_raw_img: Image.Image | None = None
    diff_analysis_s = 0.0

    def _iter_threshold_composed_frames():
        nonlocal first_raw_img, last_raw_img, prev_raw_img, diff_analysis_s
        for fi in range(total_frames):
            meta = frame_metas[fi]
            if cache_clip_dir is not None:
                with Image.open(cache_clip_dir / f"auto_{fi:03d}.png") as raw_im:
                    raw_rgb = raw_im.convert("RGB")
            else:
                raw_rgb = in_memory_frames[fi][0]

            if fi == 0:
                first_raw_img = raw_rgb.copy()
            if fi == total_frames - 1:
                last_raw_img = raw_rgb.copy()

            if prev_raw_img is not None:
                td0 = time.perf_counter()
                d_stats = compute_rgb_diff_metrics(prev_raw_img, raw_rgb)
                diff_analysis_s += time.perf_counter() - td0
                w_prev = float(frame_metas[fi - 1]["ring0_effective_weight"])
                w_curr = float(meta["ring0_effective_weight"])
                consec_steps.append(
                    {
                        "from_frame": fi - 1,
                        "to_frame": fi,
                        "t_to_s": float(meta["t_s"]),
                        "w_prev": w_prev,
                        "w_curr": w_curr,
                        "dw": round(w_curr - w_prev, 6),
                        "consec_max_rgb_diff": int(d_stats["max_rgb_diff"]),
                        "consec_mae": float(d_stats["mae"]),
                    }
                )
            prev_raw_img = raw_rgb.copy()

            yield compose_threshold_telemetry_frame(
                im_auto=raw_rgb,
                t_s=float(meta["t_s"]),
                ring0_dist_m=float(meta["ring0_dist_m"]),
                ring0_diam_frac_h=float(meta["ring0_diam_frac_h"]),
                ring0_weight=float(meta["ring0_effective_weight"]),
                local_shadow_weight=float(meta["local_shadow_weight"]),
                strength=strength,
            )

    print(f"  [{clip_id}] Encoding RingAuto threshold ramp -> {out_mp4.name}...", flush=True)
    encode_and_diff_s = _encode_h264_mp4(out_mp4, _iter_threshold_composed_frames(), crf=crf, preset=preset)
    pure_encode_s = max(0.0, encode_and_diff_s - diff_analysis_s)

    # Verification gates
    weights = [float(m["ring0_effective_weight"]) for m in frame_metas]
    local_weights = [float(m["local_shadow_weight"]) for m in frame_metas]
    dws = [weights[i + 1] - weights[i] for i in range(len(weights) - 1)]

    w_start = weights[0]
    w_end = weights[-1]
    max_backward_drop = max((max(0.0, weights[i] - weights[i + 1]) for i in range(len(weights) - 1)), default=0.0)
    monotonic_ok = all(weights[i + 1] >= weights[i] - 1e-6 for i in range(len(weights) - 1))
    intermediate_indices = [i for i, w in enumerate(weights) if 0.001 < w < 0.999]
    max_single_step_dw = max(dws) if dws else 0.0
    smooth_multi_frame_ramp = len(intermediate_indices) >= 5 and max_single_step_dw <= 0.25

    prefetched_before_ramp = all(
        bool(m["ring_struct_loaded"]) and bool(m["ring_struct_ready"])
        for m in frame_metas
    )
    t29_meta = frame_metas[THRESHOLD_T29_INDEX]
    t29_decoupled = (
        float(t29_meta["local_shadow_weight"]) >= 0.85
        and float(t29_meta["ring0_effective_weight"]) <= 1e-6
        and float(t29_meta["max_all_rings_effective_weight"]) <= 1e-6
    )

    pre_ramp_steps = [s for s in consec_steps if s["w_curr"] <= 1e-6 and s["w_prev"] <= 1e-6]
    ramp_steps = [s for s in consec_steps if s["dw"] > 1e-6]
    post_ramp_steps = [s for s in consec_steps if s["w_prev"] >= 1.0 - 1e-6 and s["w_curr"] >= 1.0 - 1e-6]

    pre_ramp_max_mae = max((s["consec_mae"] for s in pre_ramp_steps), default=0.0)
    ramp_peak_mae = max((s["consec_mae"] for s in ramp_steps), default=0.0)
    post_ramp_max_mae = max((s["consec_mae"] for s in post_ramp_steps), default=0.0)
    neighbor_mae_ref = max(pre_ramp_max_mae, post_ramp_max_mae, 1e-6)
    ramp_mae_spike_ratio = round(ramp_peak_mae / neighbor_mae_ref, 4)

    pre_ramp_max_diff = max((s["consec_max_rgb_diff"] for s in pre_ramp_steps), default=0)
    ramp_peak_diff = max((s["consec_max_rgb_diff"] for s in ramp_steps), default=0)
    post_ramp_max_diff = max((s["consec_max_rgb_diff"] for s in post_ramp_steps), default=0)

    # Smooth ramp check: peak consecutive MAE during ramp must not pop dramatically above neighbor motion baseline
    no_ramp_mae_pop_spike = ramp_peak_mae <= max(4.0, 2.5 * neighbor_mae_ref)

    hashes_ok = all(bool(m["proto_hash_effective_match"]) and bool(m["tex_hash_match"]) for m in frame_metas)
    shared_tex_ok = all(bool(m["all_active_rings_share_single_tex"]) for m in frame_metas)
    zero_clip_gl_errors = all(int(m.get("gl_error", 0)) == 0 for m in frame_metas)
    start_vs_end_diff = (
        max_rgb_diff(first_raw_img, last_raw_img)
        if (first_raw_img is not None and last_raw_img is not None)
        else 0
    )

    h4b_alignment = (
        cross_check_h4b_alignment_t29(t29_snapshot)
        if t29_snapshot is not None
        else {"aligned": False, "error": "Missing t=2.900s telemetry snapshot"}
    )

    threshold_passed = (
        len(frame_metas) == total_frames
        and w_start <= 1e-6
        and w_end >= 1.0 - 1e-6
        and monotonic_ok
        and max_backward_drop <= 1e-6
        and smooth_multi_frame_ramp
        and prefetched_before_ramp
        and t29_decoupled
        and no_ramp_mae_pop_spike
        and hashes_ok
        and shared_tex_ok
        and zero_clip_gl_errors
        and start_vs_end_diff > 0
        and bool(h4b_alignment.get("aligned", False))
    )

    print(
        f"  [{clip_id}] Ramp verified: w={w_start:.3f}->{w_end:.3f}, monotonic={monotonic_ok}, "
        f"ramp_frames={len(intermediate_indices)}, max_dw={max_single_step_dw:.4f}, "
        f"t29_decoupled={t29_decoupled} (wLocal={t29_meta['local_shadow_weight']:.3f}, r0_w={t29_meta['ring0_effective_weight']:.3f}), "
        f"pass={threshold_passed}. Running independent PyAV decode benchmark...",
        flush=True,
    )

    decode_bench = benchmark_video_decode(out_mp4, expected_frames=total_frames)
    print(
        f"  [{clip_id}] Decode benchmark: {decode_bench['width']}x{decode_bench['height']}x{decode_bench['frames']}f, "
        f"{decode_bench['bytes']:,} B, {decode_bench['decode_fps']} fps, faststart={decode_bench['faststart_moov_before_mdat']}",
        flush=True,
    )

    ramp_start_t = float(frame_metas[intermediate_indices[0]]["t_s"]) if intermediate_indices else None
    ramp_end_t = float(frame_metas[intermediate_indices[-1]]["t_s"]) if intermediate_indices else None

    return {
        "clip_id": clip_id,
        "kind": "ring_auto_threshold_ramp",
        "file": out_mp4.name,
        "rel_path": decode_bench["rel_path"],
        "description": (
            "37-frame (1.233 s @ 30 fps, t=2.600..3.800 s inclusive) 1280x720 RingAuto smooth threshold "
            "transition clip in cam_scale_tracking_10s (Mode C + frustumCulling=true, F3, 10 segments). "
            "Demonstrates smooth quintic ring_0 weight ramp (0.000 -> 1.000 over t~2.9..3.4 s) strictly "
            "decoupled from climber localShadowWeight (already ~0.922 at t=2.900 s)."
        ),
        "config": {
            **BASE_CLIP_STATE,
            "ringStructMode": "RingAuto",
            "ringStructStrength": strength,
        },
        "frames": total_frames,
        "fps": FPS,
        "duration_s": THRESHOLD_DURATION_S,
        "time_range_s": [
            frame_timestamp(THRESHOLD_T_START, 0),
            frame_timestamp(THRESHOLD_T_START, total_frames - 1),
        ],
        "timing_breakdown": {
            "swiftshader_render_and_readback_s": round(render_auto_s, 3),
            "mean_swiftshader_ms_per_frame": round((render_auto_s * 1000.0) / total_frames, 2),
            "compose_and_x264_encode_s": round(pure_encode_s, 3),
            "consec_diff_analysis_s": round(diff_analysis_s, 3),
            "note": (
                "Offline headless SwiftShader WebGL2 render + lossless PNG readback time is strictly "
                "separated from CPU Pillow/libx264 encode time and from independent pure-CPU PyAV decode_fps."
            ),
        },
        "h4b_reference_alignment": h4b_alignment,
        "threshold_verification": {
            "frame_count": len(frame_metas),
            "expected_frame_count": total_frames,
            "w_start": round(w_start, 6),
            "w_end": round(w_end, 6),
            "w_start_is_0": bool(w_start <= 1e-6),
            "w_end_is_1": bool(w_end >= 1.0 - 1e-6),
            "monotonic_ring0_weight": monotonic_ok,
            "max_backward_drop": round(max_backward_drop, 9),
            "intermediate_ramp_frame_count": len(intermediate_indices),
            "ramp_active_time_window_s": [ramp_start_t, ramp_end_t],
            "max_single_step_dw": round(max_single_step_dw, 6),
            "smooth_multi_frame_ramp": smooth_multi_frame_ramp,
            "prefetched_before_ramp_start": prefetched_before_ramp,
            "t29_decoupling_check": {
                "t_s": float(t29_meta["t_s"]),
                "cam_dist_to_climber_m": float(t29_meta["cam_dist_to_climber_m"]),
                "local_shadow_weight": float(t29_meta["local_shadow_weight"]),
                "ring0_dist_m": float(t29_meta["ring0_dist_m"]),
                "ring0_diam_frac_h": float(t29_meta["ring0_diam_frac_h"]),
                "ring0_effective_weight": float(t29_meta["ring0_effective_weight"]),
                "max_all_rings_effective_weight": float(t29_meta["max_all_rings_effective_weight"]),
                "decoupled_pass": t29_decoupled,
            },
            "local_shadow_weight_range": [round(min(local_weights), 6), round(max(local_weights), 6)],
            "consec_frame_diff_stats": {
                "pre_ramp_max_mae": round(pre_ramp_max_mae, 6),
                "ramp_peak_mae": round(ramp_peak_mae, 6),
                "post_ramp_max_mae": round(post_ramp_max_mae, 6),
                "ramp_mae_spike_ratio": ramp_mae_spike_ratio,
                "no_ramp_mae_pop_spike": no_ramp_mae_pop_spike,
                "pre_ramp_max_rgb_diff": int(pre_ramp_max_diff),
                "ramp_peak_max_rgb_diff": int(ramp_peak_diff),
                "post_ramp_max_rgb_diff": int(post_ramp_max_diff),
                "steps": consec_steps,
            },
            "pinned_hashes_verified": hashes_ok,
            "single_shared_tex_handle_verified": shared_tex_ok,
            "zero_gl_errors": zero_clip_gl_errors,
            "start_vs_end_raw_max_rgb_diff": int(start_vs_end_diff),
            "h4b_t29_alignment_ok": bool(h4b_alignment.get("aligned", False)),
            "per_frame_curve": [
                {
                    "frame_index": int(m["frame_index"]),
                    "t_s": float(m["t_s"]),
                    "ring0_dist_m": float(m["ring0_dist_m"]),
                    "ring0_diam_frac_h": float(m["ring0_diam_frac_h"]),
                    "ring0_effective_weight": float(m["ring0_effective_weight"]),
                    "local_shadow_weight": float(m["local_shadow_weight"]),
                }
                for m in frame_metas
            ],
            "passed": threshold_passed,
        },
        "clip_verification_passed": bool(threshold_passed),
        "decode_integrity_passed": bool(decode_bench["decoded_integrity_ok"]),
        "decode_benchmark": decode_bench,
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


def rebuild_summary(clips_dict: dict[str, Any]) -> dict[str, Any]:
    ordered_ids = [cid for cid in ("crossing", "threshold") if cid in clips_dict]
    entries = [clips_dict[cid] for cid in ordered_ids]

    all_clip_verifs_ok = bool(entries) and all(bool(e.get("clip_verification_passed", False)) for e in entries)
    all_decode_ok = bool(entries) and all(bool(e.get("decode_integrity_passed", False)) for e in entries)

    total_render_s = 0.0
    total_encode_s = 0.0
    mp4_summary: dict[str, Any] = {}

    if "crossing" in clips_dict:
        ce = clips_dict["crossing"]
        tb = ce.get("timing_breakdown", {})
        total_render_s += float(tb.get("swiftshader_render_and_readback_total_s", 0.0))
        total_encode_s += float(tb.get("total_encode_s", 0.0))
        outputs = ce.get("outputs", {})
        for key in ("auto_clean", "split_off_vs_auto"):
            out_obj = outputs.get(key, {})
            db = out_obj.get("decode_benchmark", {})
            if db:
                mp4_summary[f"crossing_{key}"] = {
                    "file": db.get("file"),
                    "bytes": db.get("bytes"),
                    "sha256": db.get("sha256"),
                    "width": db.get("width"),
                    "height": db.get("height"),
                    "frames": db.get("frames"),
                    "duration_s": ce.get("duration_s"),
                    "decode_fps": db.get("decode_fps"),
                    "faststart_moov_before_mdat": db.get("faststart_moov_before_mdat"),
                    "decoded_integrity_ok": db.get("decoded_integrity_ok"),
                }

    if "threshold" in clips_dict:
        te = clips_dict["threshold"]
        tb = te.get("timing_breakdown", {})
        total_render_s += float(tb.get("swiftshader_render_and_readback_s", 0.0))
        total_encode_s += float(tb.get("compose_and_x264_encode_s", 0.0))
        db = te.get("decode_benchmark", {})
        if db:
            mp4_summary["threshold_auto"] = {
                "file": db.get("file"),
                "bytes": db.get("bytes"),
                "sha256": db.get("sha256"),
                "width": db.get("width"),
                "height": db.get("height"),
                "frames": db.get("frames"),
                "duration_s": te.get("duration_s"),
                "decode_fps": db.get("decode_fps"),
                "faststart_moov_before_mdat": db.get("faststart_moov_before_mdat"),
                "decoded_integrity_ok": db.get("decoded_integrity_ok"),
            }

    return {
        "expected_clip_groups": 2,
        "recorded_clip_groups": len(entries),
        "expected_mp4_files": 3,
        "recorded_mp4_files": len(mp4_summary),
        "all_clips_recorded": len(entries) == 2 and len(mp4_summary) == 3,
        "clips_order": ordered_ids,
        "all_clip_verifications_passed": all_clip_verifs_ok,
        "all_decode_integrity_passed": all_decode_ok,
        "crossing_verification_passed": (
            bool(clips_dict["crossing"].get("clip_verification_passed", False))
            if "crossing" in clips_dict
            else None
        ),
        "threshold_verification_passed": (
            bool(clips_dict["threshold"].get("clip_verification_passed", False))
            if "threshold" in clips_dict
            else None
        ),
        "total_swiftshader_render_s": round(total_render_s, 3),
        "total_cpu_x264_encode_s": round(total_encode_s, 3),
        "per_mp4": mp4_summary,
    }


def sanitize_json(obj: Any) -> Any:
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    if isinstance(obj, dict):
        return {str(k): sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize_json(v) for v in obj]
    return obj


def main() -> int:
    ap = argparse.ArgumentParser(
        description=(
            "Capture 1280x720@30fps H.264 MP4 verification clips for Starfire Experiment H4d "
            "(ring-crossing clean + split, threshold smooth ramp) and run independent PyAV decode benchmarks."
        )
    )
    ap.add_argument(
        "--port",
        type=int,
        default=8156,
        help="Local HTTP port for exp_elevator_h4d/web/serve.py (default: 8156)",
    )
    ap.add_argument(
        "--h4c-dir",
        default=None,
        help="Optional read-only exp_elevator_h4c directory path forwarded to serve.py",
    )
    ap.add_argument(
        "--strength",
        type=float,
        default=1.0,
        help="Ring Tier-B structural modulation strength for RingAuto captures (default: 1.0)",
    )
    ap.add_argument(
        "--clip",
        choices=("all", "crossing", "threshold"),
        default="all",
        help="Which clip group to capture: all | crossing | threshold (default: all)",
    )
    ap.add_argument(
        "--frame-cache-dir",
        type=Path,
        default=DEFAULT_FRAME_CACHE_DIR,
        help=(
            "Directory for resumable lossless PNG+JSON frame caching "
            f"(default: {DEFAULT_FRAME_CACHE_DIR}; never committed into repo)"
        ),
    )
    ap.add_argument(
        "--no-frame-cache",
        action="store_true",
        help="Disable disk PNG+JSON caching and stream frames directly in memory.",
    )
    ap.add_argument(
        "--max-new-frames",
        type=int,
        default=0,
        help="With frame caching enabled, render at most N fresh frames per run then exit 0 cleanly (0 = all).",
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
        help=f"Output directory for MP4 clips and clip_manifest.json (default: {DEFAULT_OUT_DIR})",
    )
    ap.add_argument(
        "--decode-only",
        action="store_true",
        help="Skip Chromium capture and only run independent PyAV H.264 decode verification on existing MP4s.",
    )
    ap.add_argument(
        "--allow-verify-fail",
        action="store_true",
        help="Exit 0 even if clip or decode verification gates report a failure.",
    )
    args = ap.parse_args()

    selected_groups = ["crossing", "threshold"] if args.clip == "all" else [args.clip]
    out_dir = args.output_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "clip_manifest.json"
    frame_cache_dir = None if args.no_frame_cache else args.frame_cache_dir.resolve()

    existing = load_existing_manifest(manifest_path)
    clips_dict: dict[str, Any] = dict(existing.get("clips", {})) if isinstance(existing.get("clips"), dict) else {}
    env_info: dict[str, Any] = dict(existing.get("environment", {})) if isinstance(existing.get("environment"), dict) else {}
    env_info.update(
        {
            "python_version": sys.version.split()[0],
            "pyav_version": av.__version__,
            "pillow_version": PIL.__version__,
            "chromium_args": list(CHROMIUM_ARGS),
            "h4c_dir_override": str(args.h4c_dir) if args.h4c_dir else None,
            "strength": float(args.strength),
            "frame_cache_dir": str(frame_cache_dir) if frame_cache_dir is not None else None,
        }
    )

    page_errors: list[str] = []
    console_errors: list[str] = []
    failed_requests: list[str] = []
    http_errors: list[str] = []
    gl_errors: list[dict[str, Any]] = []
    dispose_verification: dict[str, Any] | None = None
    partial_chunk_exit = False

    if args.decode_only:
        if "crossing" in selected_groups:
            p_auto = out_dir / CROSSING_AUTO_FILENAME
            p_split = out_dir / CROSSING_SPLIT_FILENAME
            for p_req in (p_auto, p_split):
                if not p_req.is_file():
                    raise FileNotFoundError(f"--decode-only requested but missing MP4: {p_req}")
            db_auto = benchmark_video_decode(p_auto, expected_frames=CROSSING_TOTAL_FRAMES)
            db_split = benchmark_video_decode(p_split, expected_frames=CROSSING_TOTAL_FRAMES)
            entry = dict(clips_dict.get("crossing", {}))
            entry["clip_id"] = "crossing"
            entry["frames"] = CROSSING_TOTAL_FRAMES
            entry["fps"] = FPS
            entry["duration_s"] = CROSSING_DURATION_S
            outputs = dict(entry.get("outputs", {}))
            outputs["auto_clean"] = {
                **dict(outputs.get("auto_clean", {})),
                "file": p_auto.name,
                "rel_path": db_auto["rel_path"],
                "decode_benchmark": db_auto,
            }
            outputs["split_off_vs_auto"] = {
                **dict(outputs.get("split_off_vs_auto", {})),
                "file": p_split.name,
                "rel_path": db_split["rel_path"],
                "decode_benchmark": db_split,
            }
            entry["outputs"] = outputs
            entry["decode_integrity_passed"] = bool(
                db_auto["decoded_integrity_ok"] and db_split["decoded_integrity_ok"]
            )
            clips_dict["crossing"] = entry
            print(
                f"[crossing] Decode-only: auto={db_auto['decode_fps']} fps ({db_auto['bytes']:,} B), "
                f"split={db_split['decode_fps']} fps ({db_split['bytes']:,} B)",
                flush=True,
            )

        if "threshold" in selected_groups:
            p_thresh = out_dir / THRESHOLD_AUTO_FILENAME
            if not p_thresh.is_file():
                raise FileNotFoundError(f"--decode-only requested but missing MP4: {p_thresh}")
            db_thresh = benchmark_video_decode(p_thresh, expected_frames=THRESHOLD_TOTAL_FRAMES)
            entry = dict(clips_dict.get("threshold", {}))
            entry["clip_id"] = "threshold"
            entry["file"] = p_thresh.name
            entry["rel_path"] = db_thresh["rel_path"]
            entry["frames"] = THRESHOLD_TOTAL_FRAMES
            entry["fps"] = FPS
            entry["duration_s"] = THRESHOLD_DURATION_S
            entry["decode_benchmark"] = db_thresh
            entry["decode_integrity_passed"] = bool(db_thresh["decoded_integrity_ok"])
            clips_dict["threshold"] = entry
            print(
                f"[threshold] Decode-only: auto={db_thresh['decode_fps']} fps ({db_thresh['bytes']:,} B)",
                flush=True,
            )
    else:
        srv_cmd = [
            sys.executable,
            str(SERVE_SCRIPT),
            "--host",
            "127.0.0.1",
            "--port",
            str(args.port),
        ]
        if args.h4c_dir:
            srv_cmd.extend(["--h4c-dir", str(args.h4c_dir)])
        srv_env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("H4D_VERBOSE", "H4B_VERBOSE", "H4_VERBOSE")
        }
        srv = subprocess.Popen(
            srv_cmd,
            cwd=str(EXP_ROOT),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            env=srv_env,
        )
        probe_url = f"http://127.0.0.1:{args.port}/exp_elevator_h4d/elevator_h4d_spec.json"
        page_url = (
            f"http://127.0.0.1:{args.port}/exp_elevator_h4d/web/index.html"
            f"?headless=1&w={WIDTH}&h={HEIGHT}&cam=cam_scale_tracking_10s&ringMode=RingAuto&t=0.5"
        )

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
                    page.on(
                        "requestfailed",
                        lambda req: failed_requests.append(f"{req.method} {req.url} ({req.failure})"),
                    )
                    page.on(
                        "response",
                        lambda resp: http_errors.append(f"HTTP {resp.status} {resp.url}")
                        if resp.status >= 400
                        else None,
                    )

                    page.goto(page_url, wait_until="domcontentloaded", timeout=60000)
                    page.wait_for_function(
                        "() => Boolean((window.__ELEVATOR_H4D__ && window.__ELEVATOR_H4D__.ready === true) || window.__h4dElevatorBootError)",
                        timeout=60000,
                    )
                    boot_err = page.evaluate("() => window.__h4dElevatorBootError || null")
                    if boot_err:
                        raise RuntimeError(f"ElevatorH4dApp boot failed: {boot_err}")

                    gl_env = page.evaluate("() => window.__ELEVATOR_H4D__.renderer.getTelemetryEnv()")
                    env_info.update(
                        {
                            "webgl_renderer": gl_env.get("rendererString", ""),
                            "webgl_vendor": gl_env.get("vendorString", ""),
                            "webgl_version": gl_env.get("webglVersion", ""),
                            "canvas_width": gl_env.get("canvasWidth", WIDTH),
                            "canvas_height": gl_env.get("canvasHeight", HEIGHT),
                            "render_backend_class": "software_webgl2_swiftshader_only",
                        }
                    )

                    for grp in selected_groups:
                        if grp == "crossing":
                            clip_entry = capture_crossing_clip(
                                page=page,
                                out_dir=out_dir,
                                strength=float(args.strength),
                                crf=args.crf,
                                preset=args.preset,
                                frame_cache_dir=frame_cache_dir,
                                max_new_frames=args.max_new_frames,
                                gl_errors=gl_errors,
                            )
                        else:
                            clip_entry = capture_threshold_clip(
                                page=page,
                                out_dir=out_dir,
                                strength=float(args.strength),
                                crf=args.crf,
                                preset=args.preset,
                                frame_cache_dir=frame_cache_dir,
                                max_new_frames=args.max_new_frames,
                                gl_errors=gl_errors,
                            )
                        if clip_entry is None:
                            partial_chunk_exit = True
                            break
                        clips_dict[grp] = clip_entry

                    try:
                        dispose_verification = page.evaluate(
                            "() => window.__ELEVATOR_H4D__.disposeAndVerify()"
                        )
                    except Exception as exc:
                        dispose_verification = {"error": str(exc), "zeroLeak": False}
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
    for cid in ("crossing", "threshold"):
        if cid in clips_dict:
            ordered_clips[cid] = clips_dict[cid]

    summary = rebuild_summary(ordered_clips)
    zero_runtime_errors = (
        len(page_errors) == 0
        and len(console_errors) == 0
        and len(failed_requests) == 0
        and len(http_errors) == 0
        and len(gl_errors) == 0
    )
    dispose_ok = True if args.decode_only else bool(
        isinstance(dispose_verification, dict) and dispose_verification.get("zeroLeak", False)
    )

    manifest: dict[str, Any] = {
        "schema_version": "1.0.0",
        "experiment_id": "H4D_ELEVATOR_RING_SCALE_INTEGRATION",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generator_script": "tools/capture_h4d_clips.py",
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
                "crossing_auto": (
                    f"{CROSSING_AUTO_FILENAME}: {CROSSING_TOTAL_FRAMES} frames ({CROSSING_DURATION_S:.3f} s, "
                    f"t={CROSSING_T_START:.3f}..{CROSSING_T_END:.3f} s) clean unlabeled RingAuto canvas"
                ),
                "crossing_split": (
                    f"{CROSSING_SPLIT_FILENAME}: {CROSSING_TOTAL_FRAMES} frames ({CROSSING_DURATION_S:.3f} s, "
                    f"t={CROSSING_T_START:.3f}..{CROSSING_T_END:.3f} s) 50/50 vertical split RingOff|RingAuto"
                ),
                "threshold_auto": (
                    f"{THRESHOLD_AUTO_FILENAME}: {THRESHOLD_TOTAL_FRAMES} frames ({THRESHOLD_DURATION_S:.3f} s, "
                    f"t={THRESHOLD_T_START:.3f}..{THRESHOLD_T_END:.3f} s) RingAuto smooth ramp with top telemetry pill"
                ),
            },
        },
        "environment": env_info,
        "runtime_checks": {
            "page_errors": page_errors,
            "console_errors": console_errors,
            "failed_requests": failed_requests,
            "http_errors": http_errors,
            "gl_errors": gl_errors,
            "zero_unexpected_errors": zero_runtime_errors,
            "dispose_verification": dispose_verification,
            "dispose_zero_leak": dispose_ok,
        },
        "summary": {
            **summary,
            "zero_runtime_errors": zero_runtime_errors,
            "dispose_zero_leak": dispose_ok,
            "all_gates_passed": bool(
                summary["all_clip_verifications_passed"]
                and summary["all_decode_integrity_passed"]
                and zero_runtime_errors
                and dispose_ok
            ),
        },
        "clips": ordered_clips,
    }

    tmp_manifest = out_dir / ".clip_manifest.json.tmp"
    tmp_manifest.write_text(
        json.dumps(sanitize_json(manifest), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(tmp_manifest, manifest_path)
    print(f"Wrote {manifest_path}", flush=True)

    failed_reasons: list[str] = []
    if page_errors:
        failed_reasons.append(f"page_errors={len(page_errors)}")
    if console_errors:
        failed_reasons.append(f"console_errors={len(console_errors)}")
    if failed_requests:
        failed_reasons.append(f"failed_requests={len(failed_requests)}")
    if http_errors:
        failed_reasons.append(f"http_errors={len(http_errors)}")
    if gl_errors:
        failed_reasons.append(f"gl_errors={len(gl_errors)}")
    if not dispose_ok:
        failed_reasons.append("dispose_zero_leak=False")

    for grp in selected_groups:
        entry = ordered_clips.get(grp, {})
        if not args.decode_only and not entry.get("clip_verification_passed", False):
            failed_reasons.append(f"{grp}: clip_verification_passed=False")
        if not entry.get("decode_integrity_passed", False):
            failed_reasons.append(f"{grp}: decode_integrity_passed=False")

    if failed_reasons and not args.allow_verify_fail:
        print("VERIFICATION FAILED: " + "; ".join(failed_reasons), file=sys.stderr, flush=True)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
