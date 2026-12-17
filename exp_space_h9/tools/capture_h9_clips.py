#!/usr/bin/env python3
"""
Starfire Experiment H9 (04-H9-DysonStyleEAlignAndSpaceUnified) — Unlabeled 720p@30fps Hero Clip
Capture & Independent PyAV Verification Script.

Captures 1 strictly UNLABELED (`?headless=1&scene=dyson&w=1280&h=720`, ZERO HUD/overlays)
1280x720@30fps H.264 MP4 clip via PyAV bundled `libx264` (`yuv420p`, `-crf 18`, `-preset medium`,
`movflags=+faststart`, ZERO system `ffmpeg` CLI) into `exp_space_h9/deliverables/clips/`:

  `dyson_styleE` -> `h9_space_unified_dyson_styleE_720p30.mp4` (120 frames = 4.000 s @ 30 fps):
    - f000..f039 (1.333 s): View A Far (`view_a_far`, `S3_8192`, `lod='auto'` -> `LOD2_FAR_BAND`,
                            `aa=True`, `guideRings=True`, `beams=True`, `t = i/30.0`) —
                            H8b Shot 1 rule-of-thirds negative space, fibrous amber corona,
                            twin bone-white ceramic guide rings, shimmer-free 4-band hex LOD 2.
    - f040..f074 (1.167 s): View B Mid (`view_b_mid`, `S2_2048`, `lod='auto'` -> `LOD1_MID_INSTANCED`) —
                            Sector 3 sweeps `buildProgress = 0.0 -> 1.0` via localized
                            `gl.bufferSubData` (`24,576 B`, `0 B` untouched, `0` rebuilds),
                            extending BOTH bone-white guide rails and copper-gold hex sails.
    - f075..f119 (1.500 s): View C Hero (`view_c_hero`, `S3_8192`, `lod='auto'` -> `LOD0_HERO_INSTANCED`) —
                            H8b Shot 2-aligned upward-diagonal fly-by past bone-white ceramic
                            cathedral truss arch & dark-graphite-rimmed copper-gold hex sails;
                            at `f100..f119`, Sector 0 swaps coating to Ceramic Radiator
                            (`coatingVariant=1`, `32,784 B` localized `gl.bufferSubData`, `0 B` untouched).

Features:
  - Resumable per-frame PNG + JSON cache under `/tmp/h9_clip_cache/<clip_key>/frame_XXXX.{png,json}`.
  - Independent PyAV CPU decode integrity audit (`independent_pyav_decode_fps`,
    `faststart_moov_before_mdat`, `bytes`, `sha256`, `decoded_integrity_ok`).
  - Merges cleanly into `exp_space_h9/deliverables/clips/clip_manifest.json` (`all_gates_passed`).
  - Decoded PyAV 2x4 (8-tile) sample contact strip at `/tmp/h9_clip_sample_strip.png`
    sampling `[0, 20, 42, 65, 78, 92, 106, 119]` with dark header bands strictly ABOVE frames.
  - Strict `disposeAndVerify()` (`zeroLeak == True`) & zero console/page/HTTP/GL errors.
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
import platform
import shutil
import struct
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple
import urllib.request

import av
import PIL
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageStat
from playwright.sync_api import Page, sync_playwright

EXP_ROOT = Path(__file__).resolve().parents[1]
SERVE_SCRIPT = EXP_ROOT / "web" / "serve.py"
DEFAULT_OUT_DIR = EXP_ROOT / "deliverables" / "clips"
DEFAULT_CACHE_DIR = Path("/tmp/h9_clip_cache")
SAMPLE_STRIP_PATH = Path("/tmp/h9_clip_sample_strip.png")

WIDTH = 1280
HEIGHT = 720
FPS = 30

CHROMIUM_ARGS = [
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-webgl",
    "--enable-unsafe-swiftshader",
    "--ignore-gpu-blocklist",
    "--no-sandbox",
    "--disable-dev-shm-usage",
]

CLIP_ORDER = ("dyson_styleE",)
CLIP_SPECS: Dict[str, Dict[str, Any]] = {
    "dyson_styleE": {
        "filename": "h9_space_unified_dyson_styleE_720p30.mp4",
        "total_frames": 120,
        "duration_s": 4.0,
        "description": (
            "Unlabeled 4.000 s (120f @ 30fps) H9 Dyson Style E hero reel: "
            "f000..f039 View A Far S3 (8,192, LOD2 + fibrous corona + guide rings) -> "
            "f040..f074 View B Mid S2 (2,048, Sector 3 build 0->100% via 24,576 B bufferSubData) -> "
            "f075..f119 View C Hero S3 (8,192, LOD0 fly-by + Sector 0 ceramic swap at f100 via 32,784 B bufferSubData)."
        ),
        "sample_indices": [0, 20, 42, 65, 78, 92, 106, 119],
    },
}


# =============================================================================
# 1. Pure-Python / Pillow Helpers
# =============================================================================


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


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def decode_data_url_to_rgb(data_url: str) -> Image.Image:
    prefix = "base64,"
    idx = data_url.find(prefix)
    if idx < 0:
        raise ValueError("Invalid canvas data URL (missing base64 payload)")
    raw = base64.b64decode(data_url[idx + len(prefix) :])
    with Image.open(io.BytesIO(raw)) as im:
        return im.convert("RGB")


def compute_image_diff(img_a: Image.Image, img_b: Image.Image) -> Dict[str, Any]:
    if img_a.size != img_b.size:
        raise ValueError(f"Image size mismatch: {img_a.size} vs {img_b.size}")
    diff = ImageChops.difference(img_a, img_b)
    max_rgb_diff = int(max(mx for _, mx in diff.getextrema()))
    mad_rgb = float(sum(ImageStat.Stat(diff).mean) / 3.0)
    r, g, b = diff.split()
    max_ch = ImageChops.lighter(ImageChops.lighter(r, g), b)
    hist = max_ch.histogram()
    total_px = img_a.width * img_a.height
    return {
        "width": img_a.width,
        "height": img_a.height,
        "total_pixels": total_px,
        "mae": round(mad_rgb, 6),
        "max_rgb_diff": max_rgb_diff,
        "diff_px_gt0": int(sum(hist[1:])),
        "diff_px_gt2": int(sum(hist[3:])),
        "diff_px_gt10": int(sum(hist[11:])),
        "diff_px_gt20": int(sum(hist[21:])),
    }


def check_mp4_faststart(mp4_path: Path) -> bool:
    """Walk top-level ISO BMFF boxes and verify `moov` appears strictly before `mdat`."""
    moov_pos: Optional[int] = None
    mdat_pos: Optional[int] = None
    file_size = mp4_path.stat().st_size
    offset = 0
    with mp4_path.open("rb") as fh:
        while offset + 8 <= file_size:
            fh.seek(offset)
            hdr = fh.read(8)
            if len(hdr) < 8:
                break
            size, box_type = struct.unpack(">I4s", hdr)
            if box_type == b"moov" and moov_pos is None:
                moov_pos = offset
            elif box_type == b"mdat" and mdat_pos is None:
                mdat_pos = offset
            if size == 1:
                ext = fh.read(8)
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


# =============================================================================
# 2. Local H9 Static Server & Headless Playwright Page Driver
# =============================================================================


def start_local_server(port: int) -> subprocess.Popen:
    cmd = [sys.executable, str(SERVE_SCRIPT), "--host", "127.0.0.1", "--port", str(port)]
    proc = subprocess.Popen(
        cmd,
        cwd=str(EXP_ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    url = f"http://127.0.0.1:{port}/exp_space_h9/h9_space_unified_spec.json"
    deadline = time.perf_counter() + 15.0
    last_err: Optional[Exception] = None
    while time.perf_counter() < deadline:
        if proc.poll() is not None:
            out, err = proc.communicate(timeout=2)
            raise RuntimeError(f"H9 serve.py exited early (rc={proc.returncode}): {out}\n{err}")
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status == 200:
                    return proc
        except Exception as exc:
            last_err = exc
            time.sleep(0.1)
    proc.terminate()
    raise RuntimeError(f"Timed out waiting for H9 serve.py on port {port}: {last_err}")


class H9ClipPageDriver:
    def __init__(self, page: Page, label: str = "h9_clips_headless") -> None:
        self.page = page
        self.label = label
        self.console_errors: List[str] = []
        self.console_warnings: List[str] = []
        self.page_errors: List[str] = []
        self.failed_requests: List[str] = []
        self.http_errors: List[str] = []
        self.gl_errors: List[Dict[str, Any]] = []

        page.on("console", self._on_console)
        page.on("pageerror", self._on_pageerror)
        page.on("requestfailed", self._on_requestfailed)
        page.on("response", self._on_response)

    def _on_console(self, msg: Any) -> None:
        if msg.type == "error":
            self.console_errors.append(msg.text)
        elif msg.type == "warning":
            self.console_warnings.append(msg.text)

    def _on_pageerror(self, exc: Any) -> None:
        self.page_errors.append(str(exc))

    def _on_requestfailed(self, req: Any) -> None:
        self.failed_requests.append(f"{req.method} {req.url} ({req.failure})")

    def _on_response(self, resp: Any) -> None:
        if resp.status >= 400:
            self.http_errors.append(f"HTTP {resp.status} {resp.url}")

    def goto_and_wait_ready(self, url: str, timeout_ms: int = 60000) -> float:
        t0 = time.perf_counter()
        self.page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        self.page.wait_for_function(
            "() => Boolean(window.__SPACE_H9__ && window.__SPACE_H9__.ready)",
            timeout=timeout_ms,
        )
        return round((time.perf_counter() - t0) * 1000.0, 2)

    def set_dyson_state(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        return self.page.evaluate(
            """(p) => {
                const api = window.__SPACE_H9__;
                if (!api) throw new Error('window.__SPACE_H9__ missing');
                const tel = api.setDysonState(p);
                return tel || api.getTelemetry();
            }""",
            patch,
        )

    def capture_canvas_frame_and_gl_check(self, tag: str) -> Tuple[Image.Image, int]:
        res = self.page.evaluate(
            """() => {
                const api = window.__SPACE_H9__;
                const dataUrl = api.getDataUrl('image/png');
                const ren = api.getDysonRenderer ? api.getDysonRenderer() : null;
                const gl = ren && ren.gl ? ren.gl : null;
                const glError = gl ? gl.getError() : -1;
                return { dataUrl, glError };
            }"""
        )
        gl_err = int(res.get("glError", -1))
        if gl_err != 0:
            self.gl_errors.append({"tag": tag, "gl_error": gl_err})
        img = decode_data_url_to_rgb(str(res["dataUrl"]))
        if img.size != (WIDTH, HEIGHT):
            raise RuntimeError(f"Expected {WIDTH}x{HEIGHT} frame for {tag}, got {img.size}")
        return img, gl_err

    def get_env(self) -> Dict[str, Any]:
        return self.page.evaluate(
            """() => {
                const api = window.__SPACE_H9__;
                const ren = api && api.getDysonRenderer ? api.getDysonRenderer() : null;
                const gl = ren && ren.gl ? ren.gl : null;
                const info = (window.SpaceH9Bench && gl) ? window.SpaceH9Bench.classifyBackend(gl, api.canvas) : null;
                return {
                    userAgent: navigator.userAgent,
                    activeScene: api ? api.getActiveScene() : null,
                    canvasWidth: api && api.canvas ? api.canvas.width : 0,
                    canvasHeight: api && api.canvas ? api.canvas.height : 0,
                    backendClass: info ? info.backendClass : null,
                    effectiveRenderer: info ? info.effectiveRenderer : null,
                };
            }"""
        )

    def dispose_and_verify(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__SPACE_H9__.disposeAndVerify()")

    def error_summary(self) -> Dict[str, Any]:
        total = (
            len(self.console_errors)
            + len(self.page_errors)
            + len(self.failed_requests)
            + len(self.http_errors)
            + len(self.gl_errors)
        )
        return {
            "label": self.label,
            "console_errors": list(self.console_errors),
            "console_warnings_count": len(self.console_warnings),
            "page_errors": list(self.page_errors),
            "failed_requests": list(self.failed_requests),
            "http_errors": list(self.http_errors),
            "gl_errors": list(self.gl_errors),
            "unexpected_error_count": total,
            "zero_unexpected_errors": total == 0,
        }


# =============================================================================
# 3. Resumable Per-Frame Cache Helpers
# =============================================================================


def cache_frame_paths(clip_cache_dir: Path, frame_index: int) -> Tuple[Path, Path]:
    stem = f"frame_{frame_index:04d}"
    return clip_cache_dir / f"{stem}.png", clip_cache_dir / f"{stem}.json"


def try_load_cached_frame(clip_cache_dir: Path, clip_key: str, frame_index: int) -> Optional[Dict[str, Any]]:
    png_p, json_p = cache_frame_paths(clip_cache_dir, frame_index)
    if not (png_p.is_file() and json_p.is_file()):
        return None
    try:
        meta = json.loads(json_p.read_text(encoding="utf-8"))
        if (
            meta.get("clip_key") == clip_key
            and int(meta.get("frame_index", -1)) == frame_index
            and int(meta.get("width", 0)) == WIDTH
            and int(meta.get("height", 0)) == HEIGHT
            and png_p.stat().st_size > 100
        ):
            return meta
    except Exception:
        return None
    return None


def write_cached_frame(clip_cache_dir: Path, frame_index: int, img: Image.Image, meta: Dict[str, Any]) -> None:
    png_p, json_p = cache_frame_paths(clip_cache_dir, frame_index)
    tmp_png = clip_cache_dir / f".frame_{frame_index:04d}.tmp.png"
    tmp_json = clip_cache_dir / f".frame_{frame_index:04d}.tmp.json"
    img.save(tmp_png, format="PNG")
    tmp_json.write_text(json.dumps(sanitize_json(meta), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp_png, png_p)
    os.replace(tmp_json, json_p)


def count_missing_cache_frames(clip_cache_dir: Path, clip_key: str, total_frames: int) -> int:
    missing = 0
    for i in range(total_frames):
        if try_load_cached_frame(clip_cache_dir, clip_key, i) is None:
            missing += 1
    return missing


def compact_frame_meta(
    clip_key: str,
    frame_index: int,
    segment_tag: str,
    scheduled_params: Dict[str, Any],
    tel: Dict[str, Any],
    gl_error: int,
) -> Dict[str, Any]:
    sectors = tel.get("sectors") or []
    sec0 = sectors[0] if len(sectors) > 0 and isinstance(sectors[0], dict) else {}
    sec3 = sectors[3] if len(sectors) > 3 and isinstance(sectors[3], dict) else {}
    gpu_h = tel.get("gpuHandles") or {}
    return {
        "clip_key": clip_key,
        "frame_index": int(frame_index),
        "segment": segment_tag,
        "width": WIDTH,
        "height": HEIGHT,
        "scheduled": scheduled_params,
        "sceneId": tel.get("sceneId", "dyson"),
        "viewId": tel.get("viewId"),
        "scaleTier": tel.get("scaleTier"),
        "activeLod": tel.get("activeLod"),
        "activeInstances": int(tel.get("activeInstances", 0) or 0),
        "drawCalls": int(tel.get("drawCalls", 0) or 0),
        "maxTextureUnitsUsed": int(tel.get("maxTextureUnitsUsed", 0) or 0),
        "trianglesRendered": int(tel.get("trianglesRendered", 0) or 0),
        "enableDistanceAA": bool(tel.get("enableDistanceAA", False)),
        "guideRingsEnabled": bool(tel.get("guideRingsEnabled", True)),
        "beamsEnabled": bool(tel.get("beamsEnabled", False)),
        "t": round(float(tel.get("t", 0.0) or 0.0), 6),
        "sector0BuildProgress": round(float(sec0.get("buildProgress", 1.0)), 6),
        "sector0CoatingVariant": int(sec0.get("coatingVariant", 0)),
        "sector3BuildProgress": round(float(sec3.get("buildProgress", 1.0)), 6),
        "sector3CoatingVariant": int(sec3.get("coatingVariant", 0)),
        "lastSubDataBytes": int(tel.get("lastSubDataBytes", 0) or 0),
        "lastSubDataUntouchedSectorsBytes": int(tel.get("lastSubDataUntouchedSectorsBytes", 0) or 0),
        "vboRebuildCount": int(tel.get("vboRebuildCount", 0) or 0),
        "vaoRebuildCount": int(tel.get("vaoRebuildCount", 0) or 0),
        "totalHandles": int(gpu_h.get("totalHandles", 0) or 0),
        "gl_error": int(gl_error),
    }


# =============================================================================
# 4. PyAV Bundled libx264 Encoder & Independent PyAV CPU Decode Audit
# =============================================================================


def encode_frames_with_pyav(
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
    with av.open(str(tmp_mp4), mode="w", options={"movflags": "+faststart"}) as container:
        stream = container.add_stream("libx264", rate=FPS)
        stream.width = WIDTH
        stream.height = HEIGHT
        stream.pix_fmt = "yuv420p"
        stream.options = {"crf": str(int(crf)), "preset": str(preset)}

        for i in range(total_frames):
            png_p, _ = cache_frame_paths(clip_cache_dir, i)
            with Image.open(png_p) as im:
                rgb = im.convert("RGB")
                if rgb.size != (WIDTH, HEIGHT):
                    raise RuntimeError(f"Cached frame {png_p} size {rgb.size} != {WIDTH}x{HEIGHT}")
                vf = av.VideoFrame.from_image(rgb)
                vf.pts = i
                for pkt in stream.encode(vf):
                    container.mux(pkt)

        for pkt in stream.encode():
            container.mux(pkt)

    os.replace(tmp_mp4, out_mp4)
    return round(time.perf_counter() - t0, 3)


def verify_and_decode_mp4_pyav(
    mp4_path: Path,
    expected_frames: int,
    capture_indices: Sequence[int] = (),
) -> Tuple[Dict[str, Any], Dict[int, Image.Image]]:
    wanted = set(int(idx) for idx in capture_indices)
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
            "independent_pyav_decode_fps measures pure-CPU H.264 video decode throughput only; "
            "it is strictly distinct from offline_capture_wall_s, pyav_encode_wall_s, "
            "SwiftShader WebGL2 benchmarks, and real hardware GPU measurements (ALL real hardware GPUs for H9 remain 未测)."
        ),
        "decoded_integrity_ok": integrity_ok,
    }
    return info, captured_imgs


# =============================================================================
# 5. Per-Frame Deterministic 3-Segment Schedule & Capture Routine
# =============================================================================


def build_frame_schedule(clip_key: str, frame_index: int) -> Tuple[str, Dict[str, Any], Dict[str, Any]]:
    """
    Returns `(segment_tag, state_patch, scheduled_summary)` for `(clip_key, frame_index)`.
    Orbital clock `t = frame_index / 30.0` advances monotonically at 30 fps (`dt = 1/30 s`).

    Segments for `dyson_styleE` (120 frames = 4.000 s):
      - f000..f039 (40f = 1.333 s): View A Far (`S3_8192`, `LOD2_FAR_BAND`, `aa=True`, `guideRings=True`, `beams=True`)
      - f040..f074 (35f = 1.167 s): View B Mid (`S2_2048`, `LOD1_MID_INSTANCED`), Sector 3 sweeps `buildProgress = 0.0 -> 1.0`
      - f075..f099 (25f = 0.833 s): View C Hero (`S3_8192`, `LOD0_HERO_INSTANCED`), ochre-gold hex sails fly-by
      - f100..f119 (20f = 0.667 s): View C Hero (`S3_8192`, `LOD0_HERO_INSTANCED`), Sector 0 swaps to Ceramic Radiator (`coatingVariant=1`)
    """
    if clip_key != "dyson_styleE":
        raise ValueError(f"Unknown clip_key: {clip_key}")

    t_sec = round(frame_index / float(FPS), 6)
    base_common: Dict[str, Any] = {
        "lodMode": "auto",
        "enableDistanceAA": True,
        "guideRingsEnabled": True,
        "beamsEnabled": True,
        "playing": False,
        "t": t_sec,
    }

    if 0 <= frame_index <= 39:
        patch: Dict[str, Any] = {
            **base_common,
            "viewId": "view_a_far",
            "scaleTier": "S3_8192",
        }
        if frame_index == 0:
            patch["sectors"] = [
                {"id": 0, "buildProgress": 1.0, "coatingVariant": 0},
                {"id": 3, "buildProgress": 1.0, "coatingVariant": 0},
            ]
        return (
            "viewA_far_lod2_orbit",
            patch,
            {
                "viewId": "view_a_far",
                "scaleTier": "S3_8192",
                "expectedLod": "LOD2_FAR_BAND",
                "expectedInstances": 8192,
                "guideRingsEnabled": True,
                "t": t_sec,
                "local_idx": frame_index,
            },
        )

    if 40 <= frame_index <= 74:
        sub_i = frame_index - 40
        build_u = round(sub_i / 34.0, 6)
        patch = {
            **base_common,
            "viewId": "view_b_mid",
            "scaleTier": "S2_2048",
            "sectors": [
                {"id": 3, "buildProgress": build_u, "coatingVariant": 0},
            ],
        }
        return (
            "viewB_s2_expand_sec3",
            patch,
            {
                "viewId": "view_b_mid",
                "scaleTier": "S2_2048",
                "expectedLod": "LOD1_MID_INSTANCED",
                "expectedInstances": 2048,
                "sector3BuildProgress": build_u,
                "expectedSubDataBytes": 24576,
                "guideRingsEnabled": True,
                "t": t_sec,
                "local_idx": sub_i,
            },
        )

    if 75 <= frame_index <= 99:
        sub_i = frame_index - 75
        patch = {
            **base_common,
            "viewId": "view_c_hero",
            "scaleTier": "S3_8192",
        }
        if frame_index == 75:
            patch["sectors"] = [
                {"id": 3, "buildProgress": 1.0, "coatingVariant": 0},
                {"id": 0, "buildProgress": 1.0, "coatingVariant": 0},
            ]
        return (
            "viewC_hero_ochre_flyby",
            patch,
            {
                "viewId": "view_c_hero",
                "scaleTier": "S3_8192",
                "expectedLod": "LOD0_HERO_INSTANCED",
                "expectedInstances": 8192,
                "sector0CoatingVariant": 0,
                "guideRingsEnabled": True,
                "t": t_sec,
                "local_idx": sub_i,
            },
        )

    if 100 <= frame_index <= 119:
        sub_i = frame_index - 100
        patch = {
            **base_common,
            "viewId": "view_c_hero",
            "scaleTier": "S3_8192",
        }
        if frame_index == 100:
            patch["sectors"] = [
                {"id": 0, "buildProgress": 1.0, "coatingVariant": 1},
            ]
        return (
            "viewC_hero_ceramic_swap",
            patch,
            {
                "viewId": "view_c_hero",
                "scaleTier": "S3_8192",
                "expectedLod": "LOD0_HERO_INSTANCED",
                "expectedInstances": 8192,
                "sector0CoatingVariant": 1,
                "expectedSubDataBytes": 32784 if frame_index == 100 else None,
                "guideRingsEnabled": True,
                "t": t_sec,
                "local_idx": sub_i,
            },
        )

    raise ValueError(f"Frame index {frame_index} out of range (0..119) for {clip_key}")


def capture_single_clip(
    clip_key: str,
    drv: Optional[H9ClipPageDriver],
    out_dir: Path,
    cache_root: Path,
    crf: int,
    preset: str,
) -> Dict[str, Any]:
    spec = CLIP_SPECS[clip_key]
    total_frames = int(spec["total_frames"])
    out_mp4 = out_dir / str(spec["filename"])
    clip_cache_dir = cache_root / clip_key
    clip_cache_dir.mkdir(parents=True, exist_ok=True)

    frame_metas: List[Dict[str, Any]] = []
    cached_hits = 0
    newly_rendered = 0

    missing_before = count_missing_cache_frames(clip_cache_dir, clip_key, total_frames)
    print(
        f"[H9-Clips:{clip_key}] total={total_frames} frames "
        f"(cached={total_frames - missing_before}, to_render={missing_before})",
        flush=True,
    )

    t_cap0 = time.perf_counter()

    for i in range(total_frames):
        seg_tag, patch, sched = build_frame_schedule(clip_key, i)
        cached = try_load_cached_frame(clip_cache_dir, clip_key, i)
        if cached is not None:
            frame_metas.append(cached)
            cached_hits += 1
            continue

        if drv is None:
            raise RuntimeError(f"Missing cached frame {i} for {clip_key}, but browser driver is None")

        tel = drv.set_dyson_state(patch)
        img, gl_err = drv.capture_canvas_frame_and_gl_check(f"{clip_key}_f{i:04d}")
        meta = compact_frame_meta(
            clip_key=clip_key,
            frame_index=i,
            segment_tag=seg_tag,
            scheduled_params=sched,
            tel=tel,
            gl_error=gl_err,
        )
        write_cached_frame(clip_cache_dir, i, img, meta)
        frame_metas.append(meta)
        newly_rendered += 1

        if (i + 1) % 15 == 0 or (i + 1) == total_frames:
            print(
                f"  [{clip_key}] frame {i + 1:03d}/{total_frames:03d} "
                f"(seg={seg_tag}, view={meta['viewId']}, tier={meta['scaleTier']}, "
                f"lod={meta['activeLod']}, draws={meta['drawCalls']}, "
                f"subB={meta['lastSubDataBytes']}, vboReb={meta['vboRebuildCount']}, t={meta['t']:.3f}s)",
                flush=True,
            )

    offline_capture_wall_s = round(time.perf_counter() - t_cap0, 3)

    print(
        f"[H9-Clips:{clip_key}] Encoding {out_mp4.name} via PyAV libx264 (crf={crf}, preset={preset})...",
        flush=True,
    )
    pyav_encode_wall_s = encode_frames_with_pyav(
        clip_cache_dir=clip_cache_dir,
        out_mp4=out_mp4,
        total_frames=total_frames,
        crf=crf,
        preset=preset,
    )

    decode_indices = list(spec["sample_indices"])
    decode_audit, _ = verify_and_decode_mp4_pyav(
        mp4_path=out_mp4,
        expected_frames=total_frames,
        capture_indices=decode_indices,
    )

    zero_clip_gl_errors = all(int(m.get("gl_error", 0)) == 0 for m in frame_metas)

    seg_va = frame_metas[0:40]
    seg_vb = frame_metas[40:75]
    seg_vc_ochre = frame_metas[75:100]
    seg_vc_cer = frame_metas[100:120]

    all_budgets_ok = all(
        int(m.get("drawCalls", 99)) <= 8
        and int(m.get("maxTextureUnitsUsed", 99)) <= 16
        and int(m.get("vboRebuildCount", 99)) == 0
        and int(m.get("vaoRebuildCount", 99)) == 0
        and int(m.get("lastSubDataUntouchedSectorsBytes", 99)) == 0
        for m in frame_metas
    )
    va_ok = all(
        m.get("viewId") == "view_a_far"
        and m.get("scaleTier") == "S3_8192"
        and int(m.get("activeInstances", 0)) == 8192
        and m.get("activeLod") == "LOD2_FAR_BAND"
        and bool(m.get("enableDistanceAA", False))
        and bool(m.get("guideRingsEnabled", False))
        for m in seg_va
    )
    vb_ok = (
        all(
            m.get("viewId") == "view_b_mid"
            and m.get("scaleTier") == "S2_2048"
            and int(m.get("activeInstances", 0)) == 2048
            and m.get("activeLod") == "LOD1_MID_INSTANCED"
            and int(m.get("lastSubDataBytes", 0)) == 24576
            for m in seg_vb
        )
        and abs(float(seg_vb[0].get("sector3BuildProgress", -1.0))) <= 1e-4
        and abs(float(seg_vb[-1].get("sector3BuildProgress", -1.0)) - 1.0) <= 1e-4
    )
    vc_ochre_ok = all(
        m.get("viewId") == "view_c_hero"
        and m.get("scaleTier") == "S3_8192"
        and int(m.get("activeInstances", 0)) == 8192
        and m.get("activeLod") == "LOD0_HERO_INSTANCED"
        and int(m.get("sector0CoatingVariant", -1)) == 0
        for m in seg_vc_ochre
    )
    vc_cer_ok = (
        all(
            m.get("viewId") == "view_c_hero"
            and m.get("scaleTier") == "S3_8192"
            and int(m.get("activeInstances", 0)) == 8192
            and m.get("activeLod") == "LOD0_HERO_INSTANCED"
            and int(m.get("sector0CoatingVariant", -1)) == 1
            for m in seg_vc_cer
        )
        and int(seg_vc_cer[0].get("lastSubDataBytes", 0)) == 32784
    )

    # Verify visible motion, expansion & ceramic swap from lossless cached frames
    f0_p, _ = cache_frame_paths(clip_cache_dir, 0)
    f35_p, _ = cache_frame_paths(clip_cache_dir, 35)
    f40_p, _ = cache_frame_paths(clip_cache_dir, 40)
    f74_p, _ = cache_frame_paths(clip_cache_dir, 74)
    f75_p, _ = cache_frame_paths(clip_cache_dir, 75)
    f99_p, _ = cache_frame_paths(clip_cache_dir, 99)
    f105_p, _ = cache_frame_paths(clip_cache_dir, 105)
    with (
        Image.open(f0_p) as im0,
        Image.open(f35_p) as im35,
        Image.open(f40_p) as im40,
        Image.open(f74_p) as im74,
        Image.open(f75_p) as im75,
        Image.open(f99_p) as im99,
        Image.open(f105_p) as im105,
    ):
        diff_va_orbit = compute_image_diff(im0.convert("RGB"), im35.convert("RGB"))
        diff_vb_expand = compute_image_diff(im40.convert("RGB"), im74.convert("RGB"))
        diff_vc_flyby = compute_image_diff(im75.convert("RGB"), im99.convert("RGB"))
        diff_vc_ceramic = compute_image_diff(im99.convert("RGB"), im105.convert("RGB"))

    visibly_animated = (
        int(diff_va_orbit.get("diff_px_gt10", 0)) > 0
        and int(diff_vb_expand.get("diff_px_gt10", 0)) > 0
        and int(diff_vc_flyby.get("diff_px_gt10", 0)) > 0
        and int(diff_vc_ceramic.get("diff_px_gt10", 0)) > 0
    )

    max_draws_seen = max((int(m.get("drawCalls", 0)) for m in frame_metas), default=0)
    max_tex_seen = max((int(m.get("maxTextureUnitsUsed", 0)) for m in frame_metas), default=0)

    checkpoints: Dict[str, Any] = {
        "viewA_far_lod2_f000": frame_metas[0],
        "viewA_far_lod2_f039": frame_metas[39],
        "viewB_s2_expand_start_f040": frame_metas[40],
        "viewB_s2_expand_end_f074": frame_metas[74],
        "viewC_hero_ochre_f075": frame_metas[75],
        "viewC_hero_ceramic_swap_f100": frame_metas[100],
        "viewC_hero_ceramic_end_f119": frame_metas[119],
        "max_draw_calls_seen": max_draws_seen,
        "max_texture_units_seen": max_tex_seen,
        "all_hard_budgets_and_zero_rebuilds_ok": all_budgets_ok,
        "seg_viewA_far_8192_lod2_ok": va_ok,
        "seg_viewB_s2_2048_sector3_build_0_to_1_ok": vb_ok,
        "seg_viewC_hero_ochre_ok": vc_ochre_ok,
        "seg_viewC_hero_ceramic_swap_ok": vc_cer_ok,
        "diff_f000_vs_f035_viewA_orbit": diff_va_orbit,
        "diff_f040_vs_f074_viewB_sec3_expand": diff_vb_expand,
        "diff_f075_vs_f099_viewC_flyby": diff_vc_flyby,
        "diff_f099_vs_f105_viewC_ceramic_swap": diff_vc_ceramic,
        "visibly_animated": visibly_animated,
    }

    clip_verif_ok = bool(
        decode_audit["decoded_integrity_ok"]
        and zero_clip_gl_errors
        and all_budgets_ok
        and va_ok
        and vb_ok
        and vc_ochre_ok
        and vc_cer_ok
        and visibly_animated
    )

    print(
        f"[H9-Clips:{clip_key}] DONE {out_mp4.name} | {decode_audit['bytes']:,} B | "
        f"{decode_audit['decoded_frames']}f @ {decode_audit['width']}x{decode_audit['height']} | "
        f"PyAV decode={decode_audit['independent_pyav_decode_fps']} fps | "
        f"maxDraws={max_draws_seen} maxTex={max_tex_seen} | verif={'PASS' if clip_verif_ok else 'FAIL'}",
        flush=True,
    )

    return {
        "clip_key": clip_key,
        "file": out_mp4.name,
        "rel_path": decode_audit["rel_path"],
        "unlabeled_clean_canvas": True,
        "description": spec["description"],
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
            "pyav_encode_wall_s": pyav_encode_wall_s,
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
# 6. Decoded PyAV 2x4 (8-Tile) Sample Strip Builder (/tmp/h9_clip_sample_strip.png)
# =============================================================================


def build_decoded_sample_strip(out_dir: Path, strip_path: Path) -> Dict[str, Any]:
    """
    Independently decodes 8 key-sampled frames `[0, 20, 42, 65, 78, 92, 106, 119]` from
    `h9_space_unified_dyson_styleE_720p30.mp4` via PyAV and composes `/tmp/h9_clip_sample_strip.png`
    (2 rows x 4 cols = 8 tiles) with dark header bands strictly ABOVE frames (ZERO overlay on imagery).
    """
    clip_key = "dyson_styleE"
    spec = CLIP_SPECS[clip_key]
    mp4_path = out_dir / str(spec["filename"])
    if not mp4_path.is_file():
        return {"written": False, "path": str(strip_path), "rows": 0, "cols": 0, "tiles": 0}

    indices = list(spec["sample_indices"])  # [0, 20, 42, 65, 78, 92, 106, 119]
    tile_labels = {
        0: "f000 | View A S3 LOD2 + Corona",
        20: "f020 | View A S3 LOD2 Orbit",
        42: "f042 | View B S2 Sec3 ~6%",
        65: "f065 | View B S2 Sec3 ~74%",
        78: "f078 | View C Hero Ochre Arch",
        92: "f092 | View C Hero Fly-By",
        106: "f106 | View C Sec0 Ceramic Swap",
        119: "f119 | View C Hero Ceramic End",
    }

    _, imgs_by_idx = verify_and_decode_mp4_pyav(
        mp4_path=mp4_path,
        expected_frames=int(spec["total_frames"]),
        capture_indices=indices,
    )

    tiles: List[Tuple[str, Image.Image, Tuple[int, int, int]]] = []
    for idx in indices:
        if idx not in imgs_by_idx:
            continue
        hdr_bg = (18, 34, 58) if idx <= 39 else ((20, 44, 36) if idx <= 74 else ((52, 36, 18) if idx < 100 else (34, 44, 58)))
        tiles.append((tile_labels.get(idx, f"f{idx:03d}"), imgs_by_idx[idx], hdr_bg))

    if not tiles:
        return {"written": False, "path": str(strip_path), "rows": 0, "cols": 0, "tiles": 0}

    rows_n = 2
    cols_n = 4
    tile_w = 400
    tile_h = 225
    header_h = 28
    pad = 6

    canvas_w = cols_n * (tile_w + pad) + pad
    canvas_h = rows_n * (tile_h + header_h + pad) + pad
    strip = Image.new("RGB", (canvas_w, canvas_h), (10, 18, 34))
    draw = ImageDraw.Draw(strip)
    font = load_strip_font(12)

    placed = 0
    for t_idx, (label, img, hdr_bg) in enumerate(tiles[: rows_n * cols_n]):
        r_idx = t_idx // cols_n
        c_idx = t_idx % cols_n
        x0 = pad + c_idx * (tile_w + pad)
        y0 = pad + r_idx * (tile_h + header_h + pad)
        draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + header_h - 1], fill=hdr_bg)
        draw.text((x0 + 8, y0 + 7), label, fill=(238, 244, 250), font=font)
        resized = img.resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        strip.paste(resized, (x0, y0 + header_h))
        draw.rectangle(
            [x0, y0, x0 + tile_w - 1, y0 + header_h + tile_h - 1],
            outline=(76, 100, 136),
            width=1,
        )
        placed += 1

    strip_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_strip = strip_path.parent / f".{strip_path.name}.tmp.png"
    strip.save(tmp_strip, format="PNG")
    os.replace(tmp_strip, strip_path)
    print(
        f"[H9-Clips] Wrote decoded PyAV 2x4 sample strip -> {strip_path} ({rows_n} rows x {cols_n} cols, {placed} tiles)",
        flush=True,
    )
    return {
        "written": True,
        "path": str(strip_path),
        "source": "independent_pyav_decoded_mp4_frames",
        "rows": rows_n,
        "cols": cols_n,
        "tiles": placed,
        "sample_indices": indices,
        "width": canvas_w,
        "height": canvas_h,
        "clips_included": [clip_key],
    }


# =============================================================================
# 7. Manifest Merge & CLI Entry Point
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
        total_encode_s += float(tb.get("pyav_encode_wall_s", 0.0) or 0.0)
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
        "total_pyav_encode_wall_s": round(total_encode_s, 3),
        "per_mp4": per_mp4,
    }


def main() -> int:
    ap = argparse.ArgumentParser(
        description=(
            "Capture the unlabeled 1280x720@30fps H.264 hero clip for Starfire H9 "
            "(dyson_styleE: 120 frames = 4.000s, View A Far LOD2 -> View B S2 Sector 3 expand -> "
            "View C Hero fly-by + Sector 0 ceramic swap) via PyAV bundled libx264, run independent "
            "PyAV CPU decode audit, and build /tmp/h9_clip_sample_strip.png (2x4)."
        )
    )
    ap.add_argument(
        "--clip",
        choices=("dyson_styleE", "all"),
        default="all",
        help="Clip to capture: dyson_styleE | all (default: all)",
    )
    ap.add_argument(
        "--port",
        type=int,
        default=8216,
        help="Local HTTP port for exp_space_h9/web/serve.py (default: 8216)",
    )
    ap.add_argument(
        "--clean-cache",
        action="store_true",
        help="Remove cached PNG/JSON frames under /tmp/h9_clip_cache before capture",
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
        help=f"Output directory for MP4 clip and clip_manifest.json (default: {DEFAULT_OUT_DIR})",
    )
    ap.add_argument("--crf", type=int, default=18, help="PyAV libx264 CRF quality factor (default: 18)")
    ap.add_argument("--preset", default="medium", help="PyAV libx264 preset (default: medium)")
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
                print(f"[H9-Clips] Cleaned frame cache: {cdir}", flush=True)

    total_missing = sum(
        count_missing_cache_frames(cache_root / ck, ck, int(CLIP_SPECS[ck]["total_frames"]))
        for ck in selected_clips
    )

    existing = load_existing_manifest(manifest_path)
    clips_dict: Dict[str, Any] = dict(existing.get("clips", {})) if isinstance(existing.get("clips"), dict) else {}
    env_info: Dict[str, Any] = dict(existing.get("environment", {})) if isinstance(existing.get("environment"), dict) else {}
    env_info.update({
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "pyav_version": av.__version__,
        "pillow_version": PIL.__version__,
        "chromium_args": list(CHROMIUM_ARGS),
        "frame_cache_root": str(cache_root),
        "capture_backend_note": (
            "Offline deterministic capture runs on SwiftShader CPU WebGL2 (1280x720); "
            "ALL real hardware GPUs (RTX 3050 pending local run, iGPU, Apple Silicon, mobile GPU) for H9 remain 未测."
        ),
    })

    runtime_errors: Dict[str, Any] = {
        "console_errors": [],
        "page_errors": [],
        "failed_requests": [],
        "http_errors": [],
        "gl_errors": [],
        "zero_unexpected_errors": True,
    }
    dispose_audit: Dict[str, Any] = (
        dict(existing.get("dispose_audit", {}))
        if isinstance(existing.get("dispose_audit"), dict)
        else {"zeroLeak": True, "skipped_fully_cached": True}
    )

    server_proc: Optional[subprocess.Popen] = None
    try:
        if total_missing > 0:
            server_proc = start_local_server(port=args.port)
            base_url = (
                f"http://127.0.0.1:{args.port}/exp_space_h9/web/index.html"
                f"?headless=1&scene=dyson&w={WIDTH}&h={HEIGHT}&t=0.0"
            )
            print(f"[H9-Clips] Started H9 serve.py on port {args.port}; launching Chromium...", flush=True)

            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True, args=list(CHROMIUM_ARGS))
                context = browser.new_context(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
                page = context.new_page()
                drv = H9ClipPageDriver(page, label="h9_clips_headless")
                try:
                    boot_ms = drv.goto_and_wait_ready(base_url, timeout_ms=60000)
                    env_info["browser_env"] = drv.get_env()
                    env_info["boot_ms"] = boot_ms
                    print(f"[H9-Clips] H9 headless app ready in {boot_ms:.1f} ms", flush=True)

                    for ck in selected_clips:
                        clips_dict[ck] = capture_single_clip(
                            clip_key=ck,
                            drv=drv,
                            out_dir=out_dir,
                            cache_root=cache_root,
                            crf=args.crf,
                            preset=args.preset,
                        )

                    dispose_audit = drv.dispose_and_verify()
                    runtime_errors = drv.error_summary()
                finally:
                    try:
                        context.close()
                    except Exception:
                        pass
                    try:
                        browser.close()
                    except Exception:
                        pass
        else:
            print(f"[H9-Clips] All frames cached for {selected_clips}; encoding directly from cache...", flush=True)
            for ck in selected_clips:
                clips_dict[ck] = capture_single_clip(
                    clip_key=ck,
                    drv=None,
                    out_dir=out_dir,
                    cache_root=cache_root,
                    crf=args.crf,
                    preset=args.preset,
                )
    finally:
        if server_proc is not None:
            try:
                server_proc.terminate()
                server_proc.wait(timeout=5)
            except Exception:
                try:
                    server_proc.kill()
                except Exception:
                    pass

    strip_info = build_decoded_sample_strip(out_dir=out_dir, strip_path=SAMPLE_STRIP_PATH)
    summary = rebuild_summary(clips_dict)

    zero_leak_ok = bool(dispose_audit.get("zeroLeak", False))
    zero_runtime_errors = bool(runtime_errors.get("zero_unexpected_errors", False))
    all_gates_passed = bool(
        summary["all_clips_recorded"]
        and summary["all_clip_verifications_passed"]
        and summary["all_decode_integrity_passed"]
        and zero_leak_ok
        and zero_runtime_errors
        and bool(strip_info.get("written", False))
    )
    summary["all_gates_passed"] = all_gates_passed

    manifest = {
        "schema_version": "1.0.0",
        "experiment_id": "H9_DYSON_STYLE_E_ALIGN_AND_SPACE_UNIFIED",
        "task_id": "04-H9-DysonStyleEAlignAndSpaceUnified",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "encoder": {
            "library": "PyAV bundled libx264 (zero system ffmpeg CLI)",
            "pyav_version": av.__version__,
            "codec": "libx264",
            "pix_fmt": "yuv420p",
            "crf": int(args.crf),
            "preset": str(args.preset),
            "movflags": "+faststart",
            "resolution": [WIDTH, HEIGHT],
            "fps": FPS,
            "unlabeled_clean_canvas": True,
        },
        "environment": env_info,
        "clips": {ck: clips_dict[ck] for ck in CLIP_ORDER if ck in clips_dict},
        "sample_strip": strip_info,
        "dispose_audit": dispose_audit,
        "runtime_errors": runtime_errors,
        "summary": summary,
        "all_gates_passed": all_gates_passed,
    }

    tmp_mf = manifest_path.parent / f".{manifest_path.name}.tmp.json"
    tmp_mf.write_text(json.dumps(sanitize_json(manifest), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp_mf, manifest_path)

    print(
        f"[H9-Clips] Manifest written -> {manifest_path} | "
        f"clips={summary['recorded_clips']}/{summary['expected_clips']} | "
        f"zeroLeak={zero_leak_ok} | zeroErrors={zero_runtime_errors} | "
        f"all_gates_passed={all_gates_passed}",
        flush=True,
    )
    return 0 if all_gates_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
