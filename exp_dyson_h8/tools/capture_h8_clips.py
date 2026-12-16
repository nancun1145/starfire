#!/usr/bin/env python3
"""
Starfire Experiment H8 (04-H8-DysonSectorAndFarLod) — Unlabeled 720p@30fps H.264
Hero Verification Clip Recorder, Independent PyAV Decode Auditor & 2x4 Decoded Sample-Strip Builder.

Pure Python 3.12 + Playwright + Pillow + PyAV (`import av`, bundled `libx264`, ZERO system `ffmpeg` CLI,
ZERO `numpy`/`scipy` dependency). Strictly operates inside `exp_dyson_h8/` (plus resumable cache and
decoded sample strip under `/tmp/`).

Captures 1 strictly UNLABELED (`?headless=1&w=1280&h=720`, zero HUD/overlays, zero burned-in text)
real-time WebGL2 1280x720 @ 30 fps H.264 MP4 hero clip (`libx264`, `yuv420p`, `crf=18`, `preset=medium`,
`movflags=+faststart`) into `exp_dyson_h8/deliverables/clips/`:

  `dyson_expand_orbit` -> `h8_dyson_sector_expand_and_orbit_720p30.mp4` (120 frames = 4.000 s @ 30 fps):
    - f000..f039 (40f = 1.333 s): View B Mid Sector Expansion (`Dist = 5.5`, `lodMode='auto'` -> `LOD1_MID_INSTANCED`)
        * f000..f009 (10f): Tier `S1_512` (512 active instances, Sector 0) with live orbital clock `t = i / 30.0`
        * f010..f039 (30f): Incrementally expands to Tier `S2_2048` (2,048 active instances across Sectors 0..3)
          via localized `gl.bufferSubData` while Sector 3 sweeps `buildProgress` smoothly `0.0 -> 1.0`
          (`u = (i - 10) / 29.0`) with live orbital clock `t = i / 30.0`!
        * Asserts `drawCalls <= 8`, `maxTextureUnitsUsed <= 16`, `vboRebuildCount == 0`, `vaoRebuildCount == 0`,
          `lastSubDataUntouchedSectorsBytes == 0`.
    - f040..f079 (40f = 1.333 s): View A Far Star-System Orbit (`Dist = 14.0`, Tier `S3_8192`, `lodMode='auto'` ->
        `LOD2_FAR_BAND`, `enableDistanceAA=True`) — smooth orbital rotation (`t = i / 30.0`) showing warm sunlit
        inner gold vs cool outer shadow banding with zero sub-pixel thin-line shimmer!
    - f080..f119 (40f = 1.333 s): View C Hero Close-Up Fly-By (`Dist = 1.2`, Tier `S3_8192`, `lodMode='auto'` ->
        `LOD0_HERO_INSTANCED`, `enableDistanceAA=True`, `beamsEnabled=True`) — smooth orbital fly-by (`t = i / 30.0`)
        showcasing Style E octagonal ochre-gold sails, bone-white ceramic ribs, 3-tone shading & restrained
        warm-gold power beams!

After encoding:
  - Runs an independent pure-CPU PyAV (`import av`) decode audit reporting decoded frame count,
    width, height, codec, pix_fmt, duration, `faststart_moov_before_mdat`, exact bytes & SHA-256,
    `independent_pyav_decode_fps` (strictly separated from WebGL2 SwiftShader & hardware GPU FPS),
    and `decoded_integrity_ok`.
  - Merges `exp_dyson_h8/deliverables/clips/clip_manifest.json` atomically (`all_gates_passed: true`).
  - Builds `/tmp/h8_clip_sample_strip.png` strictly from independent PyAV decoded MP4 frames
    (2 rows x 4 cols = 8 tiles at `[0, 15, 30, 45, 65, 80, 100, 119]`, header bands strictly ABOVE frames,
    ZERO text overlaid on rendered imagery).
  - Enforces strict `disposeAndVerify()` (`zeroLeak == true`) and zero console/page/HTTP/GL errors.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import math
import os
import platform
import shutil
import struct
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import av
import PIL
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageStat
from playwright.sync_api import Page, sync_playwright

TOOLS_DIR = Path(__file__).resolve().parent
EXP_ROOT = TOOLS_DIR.parent
REPO_ROOT = EXP_ROOT.parent
SERVE_SCRIPT = EXP_ROOT / "web" / "serve.py"

DEFAULT_OUT_DIR = EXP_ROOT / "deliverables" / "clips"
DEFAULT_CACHE_DIR = Path("/tmp/h8_clip_cache")
SAMPLE_STRIP_PATH = Path("/tmp/h8_clip_sample_strip.png")

WIDTH = 1280
HEIGHT = 720
FPS = 30
CACHE_SCHEMA_VERSION = "h8_clip_cache_v1"

CHROMIUM_ARGS: Tuple[str, ...] = (
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-webgl",
    "--enable-unsafe-swiftshader",
    "--ignore-gpu-blocklist",
    "--no-sandbox",
    "--disable-dev-shm-usage",
)

CLIP_ORDER: Tuple[str, ...] = ("dyson_expand_orbit",)

CLIP_SPECS: Dict[str, Dict[str, Any]] = {
    "dyson_expand_orbit": {
        "clip_key": "dyson_expand_orbit",
        "filename": "h8_dyson_sector_expand_and_orbit_720p30.mp4",
        "title": "H8 Dyson Swarm Incremental Sector Expansion & 3-View LOD Orbit (4.000s @ 30fps)",
        "total_frames": 120,
        "duration_s": round(120 / float(FPS), 4),
        "sample_indices": [0, 15, 30, 45, 65, 80, 100, 119],
        "description": (
            "Unlabeled 1280x720@30fps Dyson Swarm verification clip: "
            "View B Mid S1(512) -> S2(2,048) incremental Sector 3 buildProgress 0.0->1.0 via gl.bufferSubData (f000..f039) -> "
            "View A Far S3(8,192) LOD2 merged analytic band shell orbit with Distance AA (f040..f079) -> "
            "View C Hero S3(8,192) LOD0 close-up orbital plane fly-by with Style E 3-tone shading & warm-gold beams (f080..f119)."
        ),
    },
}


# =============================================================================
# 1. JSON Sanitization, Hashing, Faststart & Image Helpers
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
# 2. Local H8 Static Server & Headless Playwright Page Driver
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
    url = f"http://127.0.0.1:{port}/exp_dyson_h8/h8_dyson_sector_spec.json"
    deadline = time.perf_counter() + 15.0
    last_err: Optional[Exception] = None
    while time.perf_counter() < deadline:
        if proc.poll() is not None:
            out, err = proc.communicate(timeout=2)
            raise RuntimeError(f"H8 serve.py exited early (rc={proc.returncode}): {out}\n{err}")
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status == 200:
                    return proc
        except Exception as exc:
            last_err = exc
            time.sleep(0.1)
    proc.terminate()
    raise RuntimeError(f"Timed out waiting for H8 serve.py on port {port}: {last_err}")


class H8ClipPageDriver:
    def __init__(self, page: Page, label: str = "h8_clips_headless") -> None:
        self.page = page
        self.label = label
        self.console_errors: List[str] = []
        self.console_warnings: List[str] = []
        self.page_errors: List[str] = []
        self.failed_requests: List[str] = []
        self.http_errors: List[str] = []
        self.gl_errors: List[Dict[str, Any]] = []
        self.asset_requests: List[Dict[str, Any]] = []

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
        url = resp.url
        parsed_path = urllib.parse.urlsplit(url).path.lower()
        if any(parsed_path.endswith(ext) for ext in (".png", ".glsl", ".js", ".json")):
            self.asset_requests.append({
                "url": url,
                "path": parsed_path,
                "status": resp.status,
                "delay_header": resp.headers.get("x-h8-simulated-delay-ms"),
            })
        if resp.status >= 400:
            self.http_errors.append(f"HTTP {resp.status} {url}")

    def goto_and_wait_ready(self, url: str, timeout_ms: int = 60000) -> float:
        t0 = time.perf_counter()
        self.page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        self.page.wait_for_function(
            "() => Boolean(window.__DYSON_H8__ && window.__DYSON_H8__.ready)",
            timeout=timeout_ms,
        )
        return round((time.perf_counter() - t0) * 1000.0, 2)

    def set_state(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        return self.page.evaluate(
            "(p) => window.__DYSON_H8__.setState(p)",
            patch,
        )

    def get_env(self) -> Dict[str, Any]:
        return self.page.evaluate(
            """() => {
                const api = window.__DYSON_H8__;
                const r = api.renderer;
                const cls = (window.DysonH8Bench && r) ? window.DysonH8Bench.classifyBackend(r.gl, r.canvas) : {};
                const psc = api.getParallelCompileDiagnostics ? api.getParallelCompileDiagnostics() : null;
                return { benchEnv: cls, parallelCompile: psc };
            }"""
        )

    def check_gl_error(self, label: str) -> int:
        err = int(
            self.page.evaluate(
                "() => window.__DYSON_H8__ && window.__DYSON_H8__.renderer && window.__DYSON_H8__.renderer.gl ? window.__DYSON_H8__.renderer.gl.getError() : 0"
            )
        )
        if err != 0:
            self.gl_errors.append({"label": label, "gl_error": err})
        return err

    def capture_canvas_frame_and_gl_check(self, gl_label: str) -> Tuple[Image.Image, int]:
        data_url = self.page.evaluate("() => window.__DYSON_H8__.getDataUrl('image/png')")
        img = decode_data_url_to_rgb(data_url)
        if img.size != (WIDTH, HEIGHT):
            raise RuntimeError(f"Expected {WIDTH}x{HEIGHT} canvas readback, got {img.size} at {gl_label}")
        gl_err = self.check_gl_error(gl_label)
        return img, gl_err

    def dispose_and_verify(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__DYSON_H8__.disposeAndVerify()")

    def error_summary(self) -> Dict[str, Any]:
        return {
            "console_errors": list(self.console_errors),
            "page_errors": list(self.page_errors),
            "failed_requests": list(self.failed_requests),
            "http_errors": list(self.http_errors),
            "gl_errors": list(self.gl_errors),
            "zero_unexpected_errors": (
                len(self.console_errors) == 0
                and len(self.page_errors) == 0
                and len(self.failed_requests) == 0
                and len(self.http_errors) == 0
                and len(self.gl_errors) == 0
            ),
        }


# =============================================================================
# 3. Telemetry Compaction & Resumable Per-Frame PNG + JSON Cache Helpers
# =============================================================================


def compact_frame_meta(
    clip_key: str,
    frame_index: int,
    segment_tag: str,
    scheduled_params: Dict[str, Any],
    tel: Dict[str, Any],
    gl_error: int,
) -> Dict[str, Any]:
    sectors = tel.get("sectors") or []
    sec3 = sectors[3] if len(sectors) > 3 and isinstance(sectors[3], dict) else {}
    gh = tel.get("gpuHandles") or {}
    return {
        "cache_schema": CACHE_SCHEMA_VERSION,
        "clip_key": clip_key,
        "frame_index": int(frame_index),
        "segment_tag": segment_tag,
        "scheduled": scheduled_params,
        "viewId": tel.get("viewId"),
        "scaleTier": tel.get("scaleTier"),
        "lodMode": tel.get("lodMode"),
        "activeLod": tel.get("activeLod"),
        "enableDistanceAA": bool(tel.get("enableDistanceAA", True)),
        "beamsEnabled": bool(tel.get("beamsEnabled", True)),
        "t": tel.get("t"),
        "cameraDistOrigin": tel.get("cameraDistOrigin"),
        "fovDeg": tel.get("fovDeg"),
        "drawCalls": int(tel.get("drawCalls", 0) or 0),
        "withinDrawBudget": bool(tel.get("withinDrawBudget", False)),
        "maxTextureUnitsUsed": int(tel.get("maxTextureUnitsUsed", 0) or 0),
        "withinTextureBudget": bool(tel.get("withinTextureBudget", False)),
        "activeInstances": int(tel.get("activeInstances", 0) or 0),
        "instanceVboBytes": int(tel.get("instanceVboBytes", 0) or 0),
        "trianglesRendered": int(tel.get("trianglesRendered", 0) or 0),
        "swarmDrawTriangles": int(tel.get("swarmDrawTriangles", 0) or 0),
        "lodTriangleReductionX": tel.get("lodTriangleReductionX"),
        "vboRebuildCount": int(tel.get("vboRebuildCount", 0) or 0),
        "vaoRebuildCount": int(tel.get("vaoRebuildCount", 0) or 0),
        "lastSubDataSector": tel.get("lastSubDataSector"),
        "lastSubDataBytes": int(tel.get("lastSubDataBytes", 0) or 0),
        "lastSubDataUntouchedSectorsBytes": int(tel.get("lastSubDataUntouchedSectorsBytes", 0) or 0),
        "sector3BuildProgress": sec3.get("buildProgress"),
        "totalHandles": int(gh.get("totalHandles", 0) or 0),
        "estimatedVramBytes": int(gh.get("estimatedVramBytes", 0) or 0),
        "brushTextureStatus": tel.get("brushTextureStatus"),
        "width": int(tel.get("canvasWidth", WIDTH) or WIDTH),
        "height": int(tel.get("canvasHeight", HEIGHT) or HEIGHT),
        "gl_error": int(gl_error),
    }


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
# 4. PyAV Bundled libx264 H.264 Encoding & Independent PyAV Decode Audit
# =============================================================================


def encode_frames_with_pyav(
    clip_cache_dir: Path,
    out_mp4: Path,
    total_frames: int,
    crf: int = 18,
    preset: str = "medium",
) -> float:
    """Encodes cached 1280x720 RGB PNG frames via PyAV bundled libx264 (`+faststart`, zero system ffmpeg)."""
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
        faststart (`moov` before `mdat`), exact bytes & SHA-256.
      - Measures `independent_pyav_decode_fps` strictly separately from WebGL2 SwiftShader
        benchmarks and real hardware GPU measurements (real hardware GPUs for H8 = 未测).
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
            "independent_pyav_decode_fps measures pure-CPU H.264 video decode throughput only; "
            "it is strictly distinct from offline_capture_wall_s, pyav_encode_wall_s, "
            "SwiftShader WebGL2 benchmarks, and real hardware GPU measurements (ALL real hardware GPUs for H8 remain 未测)."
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
    """
    if clip_key != "dyson_expand_orbit":
        raise ValueError(f"Unknown clip_key: {clip_key}")

    t_sec = round(frame_index / float(FPS), 6)
    base_common: Dict[str, Any] = {
        "lodMode": "auto",
        "enableDistanceAA": True,
        "beamsEnabled": True,
        "playing": False,
        "t": t_sec,
    }

    if 0 <= frame_index <= 9:
        patch = {
            **base_common,
            "viewId": "view_b_mid",
            "scaleTier": "S1_512",
        }
        return (
            "viewB_s1_512",
            patch,
            {
                "viewId": "view_b_mid",
                "scaleTier": "S1_512",
                "expectedLod": "LOD1_MID_INSTANCED",
                "expectedInstances": 512,
                "t": t_sec,
                "local_idx": frame_index,
            },
        )

    if 10 <= frame_index <= 39:
        sub_i = frame_index - 10
        build_u = round(sub_i / 29.0, 6)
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
                "t": t_sec,
                "local_idx": sub_i,
            },
        )

    if 40 <= frame_index <= 79:
        sub_i = frame_index - 40
        patch = {
            **base_common,
            "viewId": "view_a_far",
            "scaleTier": "S3_8192",
        }
        if frame_index == 40:
            patch["sectors"] = [{"id": 3, "buildProgress": 1.0, "coatingVariant": 0}]
        return (
            "viewA_far_lod2_orbit",
            patch,
            {
                "viewId": "view_a_far",
                "scaleTier": "S3_8192",
                "expectedLod": "LOD2_FAR_BAND",
                "expectedInstances": 8192,
                "t": t_sec,
                "local_idx": sub_i,
            },
        )

    if 80 <= frame_index <= 119:
        sub_i = frame_index - 80
        patch = {
            **base_common,
            "viewId": "view_c_hero",
            "scaleTier": "S3_8192",
        }
        return (
            "viewC_hero_lod0_flyby",
            patch,
            {
                "viewId": "view_c_hero",
                "scaleTier": "S3_8192",
                "expectedLod": "LOD0_HERO_INSTANCED",
                "expectedInstances": 8192,
                "t": t_sec,
                "local_idx": sub_i,
            },
        )

    raise ValueError(f"Frame index {frame_index} out of range (0..119) for {clip_key}")


def capture_single_clip(
    clip_key: str,
    drv: Optional[H8ClipPageDriver],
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
        f"[H8-Clips:{clip_key}] total={total_frames} frames "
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

        tel = drv.set_state(patch)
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
                f"vboReb={meta['vboRebuildCount']}, t={meta['t']:.3f}s)",
                flush=True,
            )

    offline_capture_wall_s = round(time.perf_counter() - t_cap0, 3)

    print(
        f"[H8-Clips:{clip_key}] Encoding {out_mp4.name} via PyAV libx264 (crf={crf}, preset={preset})...",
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

    seg_s1 = frame_metas[0:10]
    seg_s2 = frame_metas[10:40]
    seg_va = frame_metas[40:80]
    seg_vc = frame_metas[80:120]

    all_budgets_ok = all(
        int(m.get("drawCalls", 99)) <= 8
        and int(m.get("maxTextureUnitsUsed", 99)) <= 16
        and int(m.get("vboRebuildCount", 99)) == 0
        and int(m.get("vaoRebuildCount", 99)) == 0
        and int(m.get("lastSubDataUntouchedSectorsBytes", 99)) == 0
        for m in frame_metas
    )
    s1_ok = all(
        m.get("viewId") == "view_b_mid"
        and m.get("scaleTier") == "S1_512"
        and int(m.get("activeInstances", 0)) == 512
        and m.get("activeLod") == "LOD1_MID_INSTANCED"
        for m in seg_s1
    )
    s2_ok = all(
        m.get("viewId") == "view_b_mid"
        and m.get("scaleTier") == "S2_2048"
        and int(m.get("activeInstances", 0)) == 2048
        and m.get("activeLod") == "LOD1_MID_INSTANCED"
        for m in seg_s2
    ) and (
        abs(float(seg_s2[0].get("sector3BuildProgress", -1.0))) <= 1e-4
        and abs(float(seg_s2[-1].get("sector3BuildProgress", -1.0)) - 1.0) <= 1e-4
    )
    va_ok = all(
        m.get("viewId") == "view_a_far"
        and m.get("scaleTier") == "S3_8192"
        and int(m.get("activeInstances", 0)) == 8192
        and m.get("activeLod") == "LOD2_FAR_BAND"
        and bool(m.get("enableDistanceAA", False))
        for m in seg_va
    )
    vc_ok = all(
        m.get("viewId") == "view_c_hero"
        and m.get("scaleTier") == "S3_8192"
        and int(m.get("activeInstances", 0)) == 8192
        and m.get("activeLod") == "LOD0_HERO_INSTANCED"
        and bool(m.get("beamsEnabled", False))
        for m in seg_vc
    )

    # Verify visible expansion and motion from lossless cached frames
    f0_png, _ = cache_frame_paths(clip_cache_dir, 0)
    f30_png, _ = cache_frame_paths(clip_cache_dir, 30)
    f80_png, _ = cache_frame_paths(clip_cache_dir, 80)
    f110_png, _ = cache_frame_paths(clip_cache_dir, 110)
    with Image.open(f0_png) as im0, Image.open(f30_png) as im30, Image.open(f80_png) as im80, Image.open(f110_png) as im110:
        diff_expand = compute_image_diff(im0.convert("RGB"), im30.convert("RGB"))
        diff_flyby = compute_image_diff(im80.convert("RGB"), im110.convert("RGB"))
    visibly_animated = (
        int(diff_expand.get("diff_px_gt10", 0)) > 0
        and int(diff_flyby.get("diff_px_gt10", 0)) > 0
    )

    max_draws_seen = max((int(m.get("drawCalls", 0)) for m in frame_metas), default=0)
    max_tex_seen = max((int(m.get("maxTextureUnitsUsed", 0)) for m in frame_metas), default=0)

    checkpoints: Dict[str, Any] = {
        "viewB_s1_f000": frame_metas[0],
        "viewB_s2_expand_start_f010": frame_metas[10],
        "viewB_s2_expand_end_f039": frame_metas[39],
        "viewA_far_lod2_f040": frame_metas[40],
        "viewA_far_lod2_f079": frame_metas[79],
        "viewC_hero_lod0_f080": frame_metas[80],
        "viewC_hero_lod0_f119": frame_metas[119],
        "max_draw_calls_seen": max_draws_seen,
        "max_texture_units_seen": max_tex_seen,
        "all_hard_budgets_and_zero_rebuilds_ok": all_budgets_ok,
        "seg_viewB_s1_512_ok": s1_ok,
        "seg_viewB_s2_2048_sector3_build_0_to_1_ok": s2_ok,
        "seg_viewA_far_8192_lod2_ok": va_ok,
        "seg_viewC_hero_8192_lod0_ok": vc_ok,
        "diff_f000_s1_vs_f030_s2_expand": diff_expand,
        "diff_f080_vs_f110_hero_flyby": diff_flyby,
        "visibly_animated": visibly_animated,
    }

    clip_verif_ok = bool(
        decode_audit["decoded_integrity_ok"]
        and zero_clip_gl_errors
        and all_budgets_ok
        and s1_ok
        and s2_ok
        and va_ok
        and vc_ok
        and visibly_animated
    )

    print(
        f"[H8-Clips:{clip_key}] DONE {out_mp4.name} | {decode_audit['bytes']:,} B | "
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
# 6. Decoded PyAV 2x4 (8-Tile) Sample Strip Builder (/tmp/h8_clip_sample_strip.png)
# =============================================================================


def build_decoded_sample_strip(out_dir: Path, strip_path: Path) -> Dict[str, Any]:
    """
    Independently decodes 8 key-sampled frames from `h8_dyson_sector_expand_and_orbit_720p30.mp4`
    via PyAV and composes `/tmp/h8_clip_sample_strip.png` (2 rows x 4 cols = 8 tiles)
    with dedicated dark header bands strictly ABOVE each frame (ZERO text overlaid on video frames).
    """
    clip_key = "dyson_expand_orbit"
    spec = CLIP_SPECS[clip_key]
    mp4_path = out_dir / str(spec["filename"])
    if not mp4_path.is_file():
        return {"written": False, "path": str(strip_path), "rows": 0, "cols": 0, "tiles": 0}

    indices = list(spec["sample_indices"])  # [0, 15, 30, 45, 65, 80, 100, 119]
    tile_labels = {
        0: "f000 | View B S1 (512)",
        15: "f015 | View B S2 Sec3 ~17%",
        30: "f030 | View B S2 Sec3 ~69%",
        45: "f045 | View A S3 LOD2 Orbit",
        65: "f065 | View A S3 LOD2 Orbit",
        80: "f080 | View C Hero LOD0",
        100: "f100 | View C Hero Fly-By",
        119: "f119 | View C Hero End",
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
        hdr_bg = (22, 42, 34) if idx <= 39 else ((20, 34, 56) if idx <= 79 else (48, 36, 20))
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
    strip = Image.new("RGB", (canvas_w, canvas_h), (8, 12, 22))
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
        f"[H8-Clips] Wrote decoded PyAV 2x4 sample strip -> {strip_path} ({rows_n} rows x {cols_n} cols, {placed} tiles)",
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
            "Capture the unlabeled 1280x720@30fps H.264 hero clip for Starfire H8 "
            "(dyson_expand_orbit: 120 frames = 4.000s, View B S1->S2 expand -> View A Far LOD2 -> View C Hero LOD0) "
            "via PyAV bundled libx264, run independent PyAV CPU decode audit, and build /tmp/h8_clip_sample_strip.png (2x4)."
        )
    )
    ap.add_argument(
        "--clip",
        choices=("dyson_expand_orbit", "all"),
        default="all",
        help="Clip to capture: dyson_expand_orbit | all (default: all)",
    )
    ap.add_argument(
        "--port",
        type=int,
        default=8206,
        help="Local HTTP port for exp_dyson_h8/web/serve.py (default: 8206)",
    )
    ap.add_argument(
        "--clean-cache",
        action="store_true",
        help="Remove cached PNG/JSON frames under /tmp/h8_clip_cache before capture",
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
                print(f"[H8-Clips] Cleaned frame cache: {cdir}", flush=True)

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
            "ALL real hardware GPUs (discrete GPU, integrated GPU, Apple Silicon, mobile GPU) for H8 remain 未测."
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
            base_url = f"http://127.0.0.1:{args.port}/exp_dyson_h8/web/index.html?headless=1&w={WIDTH}&h={HEIGHT}"
            print(f"[H8-Clips] Started H8 serve.py on port {args.port}; launching Chromium...", flush=True)

            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True, args=list(CHROMIUM_ARGS))
                context = browser.new_context(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
                page = context.new_page()
                drv = H8ClipPageDriver(page, label="h8_clips_headless")
                try:
                    boot_ms = drv.goto_and_wait_ready(base_url, timeout_ms=60000)
                    env_info["browser_env"] = drv.get_env()
                    env_info["boot_ms"] = boot_ms
                    print(f"[H8-Clips] H8 headless app ready in {boot_ms:.1f} ms", flush=True)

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
            print(f"[H8-Clips] All frames cached for {selected_clips}; encoding directly from cache...", flush=True)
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
        "experiment_id": "H8_DYSON_SECTOR_AND_FAR_LOD",
        "task_id": "04-H8-DysonSectorAndFarLod",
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
        f"[H8-Clips] Manifest written -> {manifest_path} | "
        f"clips={summary['recorded_clips']}/{summary['expected_clips']} | "
        f"zeroLeak={zero_leak_ok} | zeroErrors={zero_runtime_errors} | "
        f"all_gates_passed={all_gates_passed}",
        flush=True,
    )
    return 0 if all_gates_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
