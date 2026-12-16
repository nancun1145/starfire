#!/usr/bin/env python3
"""
Starfire Experiment H5d (04-H5d-CoastSwapAndStateSync) — Unlabeled 720p@30fps H.264
Verification Clip Recorder, Independent PyAV Decode Auditor & Decoded Sample-Strip Builder.

Pure Python 3.12 + Playwright + Pillow + PyAV (`import av`, bundled `libx264`, ZERO system `ffmpeg` CLI,
ZERO `numpy`/`scipy` dependency). Strictly operates inside `exp_elevator_h5d/` (plus resumable cache and
decoded sample strip under `/tmp/`).

Captures 2 strictly UNLABELED (`?headless=1&w=1280&h=720`, zero HUD/overlays, zero burned-in text)
real-time WebGL2 1280x720 @ 30 fps H.264 MP4 clips (`libx264`, `yuv420p`, `crf=18`, `preset=medium`,
`movflags=+faststart`) into `exp_elevator_h5d/deliverables/clips/`:

  1. `h6b_4tier_relay` -> `h5d_h6b_tierC_4tier_relay_720p30.mp4` (120 frames = 4.000 s @ 30 fps):
       - Frames 0..14   (15f): Tier 0 H6b Tier C Shot 1 (`coast_establishing`, `base_18_5m`)
       - Frames 15..29  (15f): Tier 0 H6b Tier C Shot 2 (`coast_waterline_upward`, `base_18_5m`)
       - Frames 30..59  (30f): Tier 1 Global L0 (`tier1U = i/29` from 0.0 -> 1.0, `display_enhanced`)
       - Frames 60..89  (30f): Tier 2 Approach (`tier2U = i/29` from 0.0 -> 1.0, D=2400->841 m, `display_enhanced`)
       - Frames 90..119 (30f): Tier 3 Local Ring-0 Crossing (`localT = 4.40 + i/30.0` from 4.40 -> 5.367 s,
                               `cam_scale_tracking_10s`, `RingAuto`, pre-warmed once with
                               `waitForRingStructReady(15000)` at frame 90 so `ring_0` is crisp with zero pop-in)

  2. `state_sync_roundtrip` -> `h5d_state_sync_deck8m_ochre_roundtrip_720p30.mp4` (75 frames = 2.500 s @ 30 fps):
       H6b Tier C default + synced `facilityBuildState`:
       - Frames 0..14   (15f): Tier 0 H6b Tier C Shot 1 `base_18_5m` (with `orbitCladdingState='seg5_ochre_upgrade'`)
       - Frames 15..29  (15f): Tier 0 H6b Tier C Shot 1 `upgraded_26_5m` (+8.0 m deck local edit)
       - Frames 30..44  (15f): Tier 2 Approach `1800 m` (`key_1800m`) with synced `seg_5` ochre cladding
       - Frames 45..59  (15f): Tier 3 Crossing (`localT = 4.40 + i/30.0`, 4.40 -> 4.867 s) with synced `seg_5` ochre
                               + pre-warmed `RingAuto` (crosses `ring_0` cleanly, `climber_body == 1`)
       - Frames 60..74  (15f): Return to Tier 0 H6b Tier C Shot 1 `upgraded_26_5m` proving build state persisted
                               deterministically across all 4 tiers (`max_rgb_diff == 0` vs f15..29)

After encoding each MP4:
  - Runs an independent pure-CPU PyAV (`import av`) decode audit reporting decoded frame count,
    width, height, codec, pix_fmt, duration, `faststart_moov_before_mdat`, exact bytes & SHA-256,
    `independent_pyav_decode_fps` (strictly distinct from WebGL2 render timing & hardware GPU FPS),
    and `decoded_integrity_ok`.
  - Merges `exp_elevator_h5d/deliverables/clips/clip_manifest.json` atomically (`all_gates_passed: true`).
  - Builds `/tmp/h5d_clip_sample_strip.png` strictly from independent PyAV decoded MP4 frames
    (2 rows x 6 cols, header bands strictly ABOVE frames, zero text overlaid on artwork).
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
DEFAULT_CACHE_DIR = Path("/tmp/h5d_clip_cache")
SAMPLE_STRIP_PATH = Path("/tmp/h5d_clip_sample_strip.png")

WIDTH = 1280
HEIGHT = 720
FPS = 30
CACHE_SCHEMA_VERSION = "h5d_clip_cache_v1"

CHROMIUM_ARGS: Tuple[str, ...] = (
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-webgl",
    "--enable-unsafe-swiftshader",
    "--ignore-gpu-blocklist",
    "--no-sandbox",
    "--disable-dev-shm-usage",
)

CLIP_ORDER: Tuple[str, ...] = ("h6b_4tier_relay", "state_sync_roundtrip")

CLIP_SPECS: Dict[str, Dict[str, Any]] = {
    "h6b_4tier_relay": {
        "clip_key": "h6b_4tier_relay",
        "filename": "h5d_h6b_tierC_4tier_relay_720p30.mp4",
        "title": "H6b Tier C 4-Tier Coast-to-Ring Relay (4.000s @ 30fps)",
        "total_frames": 120,
        "duration_s": round(120 / float(FPS), 4),
        "sample_indices": [0, 20, 30, 60, 90, 119],
        "description": (
            "Unlabeled 1280x720@30fps 4-tier relay with H6b Style E Tier C default coast plates: "
            "Tier 0 H6b C Shot 1 base_18_5m (f0..14) -> Tier 0 H6b C Shot 2 base_18_5m (f15..29) -> "
            "Tier 1 Global L0 u=0..1 (f30..59) -> Tier 2 Approach 2400->841m (f60..89) -> "
            "Tier 3 Local Ring-0 Crossing tLocal=4.40->5.367s with pre-warmed RingAuto (f90..119)."
        ),
    },
    "state_sync_roundtrip": {
        "clip_key": "state_sync_roundtrip",
        "filename": "h5d_state_sync_deck8m_ochre_roundtrip_720p30.mp4",
        "title": "Cross-Scale Facility Build-State Sync Round-Trip (+8.0m Deck & seg_5 Ochre, 2.500s @ 30fps)",
        "total_frames": 75,
        "duration_s": round(75 / float(FPS), 4),
        "sample_indices": [0, 15, 30, 45, 57, 74],
        "description": (
            "Unlabeled 1280x720@30fps cross-4-tier facilityBuildState synchronization showcase (H6b Tier C): "
            "Tier 0 C Shot 1 base_18_5m (f0..14) -> Tier 0 C Shot 1 upgraded_26_5m +8.0m deck (f15..29) -> "
            "Tier 2 Approach 1800m with synced seg_5 ochre cladding (f30..44) -> "
            "Tier 3 Crossing tLocal=4.40->4.867s with synced seg_5 ochre + pre-warmed RingAuto (f45..59) -> "
            "Return to Tier 0 C Shot 1 upgraded_26_5m proving build state persisted across all 4 tiers (f60..74)."
        ),
    },
}


# =============================================================================
# 1. Path Discovery, JSON Sanitization, Hashing, Faststart & Image Helpers
# =============================================================================


def _resolve_optional_upstream(cli_dir: Optional[str], dir_name: str, ref_folder: str) -> Optional[Path]:
    if cli_dir is not None:
        if not cli_dir.strip():
            return None
        cand = Path(cli_dir).expanduser().resolve()
        return cand if cand.is_dir() else None
    in_repo = (REPO_ROOT / dir_name).resolve()
    if in_repo.is_dir():
        return in_repo
    upstream_ref = (REPO_ROOT.parent / "upstream_refs" / ref_folder / dir_name).resolve()
    if upstream_ref.is_dir():
        return upstream_ref
    return None


def resolve_h4c_dir(cli_h4c_dir: Optional[str]) -> Optional[Path]:
    return _resolve_optional_upstream(cli_h4c_dir, "exp_elevator_h4c", "h4c_c73b071")


def resolve_h5_dir(cli_h5_dir: Optional[str]) -> Optional[Path]:
    return _resolve_optional_upstream(cli_h5_dir, "exp_elevator_h5", "h5_f2287c4")


def resolve_h6_dir(cli_h6_dir: Optional[str]) -> Optional[Path]:
    return _resolve_optional_upstream(cli_h6_dir, "exp_elevator_h6", "h6_630eb63")


def resolve_h6b_dir(cli_h6b_dir: Optional[str]) -> Optional[Path]:
    return _resolve_optional_upstream(cli_h6b_dir, "exp_elevator_h6b", "h6b_3fce90c")


def resolve_hw_bench_dir(cli_hw_bench_dir: Optional[str]) -> Optional[Path]:
    return _resolve_optional_upstream(cli_hw_bench_dir, "exp_gpu_bench_hw", "hw_bench_3532398")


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
# 2. Local H5d Static Server & Headless Playwright Page Driver
# =============================================================================


def start_local_server(
    port: int,
    h4c_dir: Optional[Path] = None,
    h5_dir: Optional[Path] = None,
    h6_dir: Optional[Path] = None,
    h6b_dir: Optional[Path] = None,
    hw_bench_dir: Optional[Path] = None,
) -> subprocess.Popen:
    cmd = [sys.executable, str(SERVE_SCRIPT), "--host", "127.0.0.1", "--port", str(port)]
    if h4c_dir is not None:
        cmd.extend(["--h4c-dir", str(h4c_dir)])
    if h5_dir is not None:
        cmd.extend(["--h5-dir", str(h5_dir)])
    if h6_dir is not None:
        cmd.extend(["--h6-dir", str(h6_dir)])
    if h6b_dir is not None:
        cmd.extend(["--h6b-dir", str(h6b_dir)])
    if hw_bench_dir is not None:
        cmd.extend(["--hw-bench-dir", str(hw_bench_dir)])
    proc = subprocess.Popen(
        cmd,
        cwd=str(EXP_ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    url = f"http://127.0.0.1:{port}/exp_elevator_h5d/h5d_coast_sync_spec.json"
    deadline = time.perf_counter() + 15.0
    last_err: Optional[Exception] = None
    while time.perf_counter() < deadline:
        if proc.poll() is not None:
            out, err = proc.communicate(timeout=2)
            raise RuntimeError(f"H5d serve.py exited early (rc={proc.returncode}): {out}\n{err}")
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status == 200:
                    return proc
        except Exception as exc:
            last_err = exc
            time.sleep(0.1)
    proc.terminate()
    raise RuntimeError(f"Timed out waiting for H5d serve.py on port {port}: {last_err}")


class H5dClipPageDriver:
    def __init__(self, page: Page, label: str = "h5d_clips_headless") -> None:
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
        if any(parsed_path.endswith(ext) for ext in (".glb", ".webp", ".png")):
            self.asset_requests.append({
                "url": url,
                "path": parsed_path,
                "status": resp.status,
                "delay_header": resp.headers.get("x-h5d-simulated-delay-ms"),
            })
        if resp.status >= 400:
            self.http_errors.append(f"HTTP {resp.status} {url}")

    def goto_and_wait_ready(self, url: str, timeout_ms: int = 60000) -> float:
        t0 = time.perf_counter()
        self.page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        self.page.wait_for_function(
            "() => Boolean((window.__ELEVATOR_H5D__ && window.__ELEVATOR_H5D__.ready) || window.__h5dElevatorBootError)",
            timeout=timeout_ms,
        )
        boot_err = self.page.evaluate("() => window.__h5dElevatorBootError || null")
        if boot_err:
            raise RuntimeError(f"H5d app boot error ({self.label}): {boot_err}")
        return round((time.perf_counter() - t0) * 1000.0, 2)

    def set_state(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        return self.page.evaluate(
            "async (p) => await window.__ELEVATOR_H5D__.setH5dState(p)",
            patch,
        )

    def get_build_state(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5D__.getFacilityBuildState()")

    def render_now(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5D__.renderNow()")

    def wait_for_ring_ready(self, timeout_ms: int = 15000) -> Dict[str, Any]:
        return self.page.evaluate(
            "async (ms) => await window.__ELEVATOR_H5D__.waitForRingStructReady(ms)",
            timeout_ms,
        )

    def get_env(self) -> Dict[str, Any]:
        return self.page.evaluate(
            """() => {
                const api = window.__ELEVATOR_H5D__;
                const p = api.player;
                const env = p.getTelemetryEnv ? p.getTelemetryEnv() : {};
                const cls = window.H5cGpuBench ? window.H5cGpuBench.classifyBackend(p.gl, p.canvas) : {};
                const psc = api.getParallelShaderCompileInfo ? api.getParallelShaderCompileInfo() : null;
                return { ...env, benchEnv: cls, parallelShaderCompile: psc };
            }"""
        )

    def get_live_instance_audit(self) -> Dict[str, Any]:
        return self.page.evaluate(
            """() => {
                const p = window.__ELEVATOR_H5D__ && window.__ELEVATOR_H5D__.player;
                if (!p) return { climberBodyCount: 0, seg5OchreOverride: false, ochreInstanceCount: 0 };
                const insts = Array.isArray(p._currentInstances)
                    ? p._currentInstances
                    : ((p._currentEval && Array.isArray(p._currentEval.instances)) ? p._currentEval.instances : []);
                let cb = 0;
                let ochre = 0;
                for (let i = 0; i < insts.length; i++) {
                    const it = insts[i];
                    if (!it) continue;
                    if (it.prototype === 'climber_body') cb++;
                    if (it.prototype === 'cladding_ochre_service_v1') ochre++;
                }
                const overrides = (p.state && p.state.claddingOverrides) || {};
                const seg5OchreOverride = overrides.seg_5 === 'cladding_ochre_service_v1';
                return {
                    climberBodyCount: cb,
                    seg5OchreOverride,
                    ochreInstanceCount: ochre,
                };
            }"""
        )

    def check_gl_error(self, label: str) -> int:
        err = int(
            self.page.evaluate(
                "() => window.__ELEVATOR_H5D__ && window.__ELEVATOR_H5D__.player && window.__ELEVATOR_H5D__.player.gl ? window.__ELEVATOR_H5D__.player.gl.getError() : 0"
            )
        )
        if err != 0:
            self.gl_errors.append({"label": label, "gl_error": err})
        return err

    def capture_canvas_frame_and_gl_check(self, gl_label: str) -> Tuple[Image.Image, int]:
        data_url = self.page.evaluate("() => window.__ELEVATOR_H5D__.getDataUrl()")
        img = decode_data_url_to_rgb(data_url)
        if img.size != (WIDTH, HEIGHT):
            raise RuntimeError(f"Expected {WIDTH}x{HEIGHT} canvas readback, got {img.size} at {gl_label}")
        gl_err = self.check_gl_error(gl_label)
        return img, gl_err

    def dispose_and_verify(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5D__.disposeAndVerify()")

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
    segment_tag: str,
    scheduled_params: Dict[str, Any],
    tel: Dict[str, Any],
    inst_audit: Dict[str, Any],
    gl_error: int,
) -> Dict[str, Any]:
    r0 = extract_ring_row(tel, "ring_0")
    proto_audit = tel.get("protoHashAudit") or {}
    tex_audit = tel.get("texHashAudit") or {}
    ring_audit = tel.get("ringStructAudit") or {}
    build_state = tel.get("facilityBuildState") or {}
    live_cb = int(inst_audit.get("climberBodyCount", 0) or 0)
    return {
        "cache_schema": CACHE_SCHEMA_VERSION,
        "clip_key": clip_key,
        "frame_index": int(frame_index),
        "segment_tag": segment_tag,
        "scheduled": scheduled_params,
        "activeTier": tel.get("activeTier"),
        "tierIndex": tel.get("tierIndex"),
        "mode": tel.get("mode"),
        "displayMode": tel.get("displayMode"),
        "coastShot": tel.get("coastShot"),
        "coastQualityTier": tel.get("coastQualityTier"),
        "coastActiveResolution": tel.get("coastActiveResolution"),
        "coastActiveVariantKey": tel.get("coastActiveVariantKey"),
        "coastAssetPackId": tel.get("coastAssetPackId"),
        "coastStatus": tel.get("coastStatus"),
        "coastFallbackActive": bool(tel.get("coastFallbackActive", False)),
        "coastDeckState": tel.get("coastDeckState") or build_state.get("coastDeckState"),
        "orbitCladdingState": tel.get("orbitCladdingState") or build_state.get("orbitCladdingState"),
        "seg5OchreOverride": bool(inst_audit.get("seg5OchreOverride", False)),
        "ochreInstanceCount": int(inst_audit.get("ochreInstanceCount", 0) or 0),
        "coastDownloadBytes": int(tel.get("coastDownloadBytes", 0) or 0),
        "orbitalGlbDownloadBytes": int(tel.get("orbitalGlbDownloadBytes", 0) or 0),
        "tier1U": tel.get("tier1U"),
        "tier2Preset": tel.get("tier2Preset"),
        "tier2U": tel.get("tier2U"),
        "t": tel.get("t"),
        "y": tel.get("y"),
        "v": tel.get("v"),
        "phase": tel.get("phase"),
        "brakeClamp": tel.get("brakeClamp"),
        "brakeGapM": tel.get("brakeGapM"),
        "camera": tel.get("camera"),
        "cameraStage": tel.get("cameraStage"),
        "drawCalls": tel.get("drawCalls"),
        "coastDraws": tel.get("coastDraws"),
        "planetDraws": tel.get("planetDraws"),
        "mainDraws": tel.get("mainDraws"),
        "globalShadowDraws": tel.get("globalShadowDraws"),
        "localShadowDraws": tel.get("localShadowDraws"),
        "triangles": tel.get("triangles"),
        "climberBodyCount": int(tel.get("climberBodyCount", live_cb) or live_cb),
        "liveClimberBodyCount": live_cb,
        "ringStructMode": tel.get("ringStructMode"),
        "ringStructStatus": tel.get("ringStructStatus"),
        "ringStructLoaded": bool(tel.get("ringStructLoaded", False)),
        "ringStructReady": bool(tel.get("ringStructReady", False)),
        "ringStructDownloadBytes": int(tel.get("ringStructDownloadBytes", 0) or 0),
        "activeRingCount": int(ring_audit.get("activeRingCount", 0) or 0),
        "ring0_effectiveWeight": float(r0.get("effectiveWeight", 0.0) or 0.0),
        "ring0_diamFracH": float(r0.get("diamFracH", 0.0) or 0.0),
        "protoHashMatch": bool(proto_audit.get("effectiveMatch", proto_audit.get("match", False))),
        "texHashMatch": bool(tex_audit.get("match", False)),
        "width": int(tel.get("width", WIDTH) or WIDTH),
        "height": int(tel.get("height", HEIGHT) or HEIGHT),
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
      - Measures `independent_pyav_decode_fps` strictly separately from offline capture wall time,
        SwiftShader WebGL2 benchmarks, and real hardware GPU measurements (RTX 3050 archive).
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
            "it is strictly distinct from offline_capture_wall_s, pyav_encode_wall_s, "
            "SwiftShader WebGL2 benchmarks, and real hardware GPU measurements (RTX 3050 archive; "
            "integrated/Apple Silicon/mobile GPUs remain 未测)."
        ),
        "decoded_integrity_ok": integrity_ok,
    }
    return info, captured_imgs


# =============================================================================
# 5. Per-Frame Deterministic Schedules & Clip Capture Routines
# =============================================================================


def build_frame_schedule(clip_key: str, frame_index: int) -> Tuple[str, Dict[str, Any], Dict[str, Any]]:
    """
    Returns `(segment_tag, state_patch, scheduled_summary)` for a given `(clip_key, frame_index)`.
    """
    base_common: Dict[str, Any] = {
        "mode": "manual_tier",
        "demoPlaying": False,
        "transportPlaying": False,
        "displayMode": "display_enhanced",
        "ringStructMode": "RingAuto",
        "ringStructStrength": 1.0,
        "camera": "cam_scale_tracking_10s",
        "sunPreset": "sun_default",
        "coastQualityTier": "C",
        "coastHero1080p": False,
        "simulateMissingCoastUrl": False,
        "simulateCoastHashMismatch": False,
        "ceStaleLoadHijack": False,
    }

    if clip_key == "h6b_4tier_relay":
        relay_common = {
            **base_common,
            "coastDeckState": "base_18_5m",
            "orbitCladdingState": "default_ceramic",
        }
        if 0 <= frame_index <= 14:
            patch = {
                **relay_common,
                "activeTier": "tier0_coast",
                "coastShot": "coast_establishing",
                "tLocal": 4.40,
            }
            return (
                "t0_h6b_c_shot1",
                patch,
                {
                    "tier": "tier0_coast",
                    "coastQualityTier": "C",
                    "coastShot": "coast_establishing",
                    "coastDeckState": "base_18_5m",
                    "local_idx": frame_index,
                },
            )
        if 15 <= frame_index <= 29:
            patch = {
                **relay_common,
                "activeTier": "tier0_coast",
                "coastShot": "coast_waterline_upward",
                "tLocal": 4.40,
            }
            return (
                "t0_h6b_c_shot2",
                patch,
                {
                    "tier": "tier0_coast",
                    "coastQualityTier": "C",
                    "coastShot": "coast_waterline_upward",
                    "coastDeckState": "base_18_5m",
                    "local_idx": frame_index - 15,
                },
            )
        if 30 <= frame_index <= 59:
            sub_i = frame_index - 30
            u1 = round(sub_i / 29.0, 6)
            patch = {
                **relay_common,
                "activeTier": "tier1_global",
                "tier1U": u1,
                "tLocal": 4.40,
            }
            return "t1_global", patch, {"tier": "tier1_global", "tier1U": u1, "local_idx": sub_i}
        if 60 <= frame_index <= 89:
            sub_i = frame_index - 60
            u2 = round(sub_i / 29.0, 6)
            patch = {
                **relay_common,
                "activeTier": "tier2_approach",
                "tier2Preset": "custom",
                "tier2U": u2,
                "tLocal": 4.40,
            }
            return "t2_approach", patch, {"tier": "tier2_approach", "tier2U": u2, "local_idx": sub_i}
        if 90 <= frame_index <= 119:
            sub_i = frame_index - 90
            t_loc = round(4.40 + (sub_i / float(FPS)), 6)
            patch = {
                **relay_common,
                "activeTier": "tier3_local",
                "tLocal": t_loc,
            }
            return "t3_crossing", patch, {"tier": "tier3_local", "tLocal": t_loc, "local_idx": sub_i}
        raise ValueError(f"Frame index {frame_index} out of range for h6b_4tier_relay")

    if clip_key == "state_sync_roundtrip":
        sync_common = {
            **base_common,
            "orbitCladdingState": "seg5_ochre_upgrade",
        }
        if 0 <= frame_index <= 14:
            patch = {
                **sync_common,
                "activeTier": "tier0_coast",
                "coastShot": "coast_establishing",
                "coastDeckState": "base_18_5m",
                "tLocal": 4.40,
            }
            return (
                "t0_c_base_18_5m",
                patch,
                {
                    "tier": "tier0_coast",
                    "coastQualityTier": "C",
                    "coastShot": "coast_establishing",
                    "coastDeckState": "base_18_5m",
                    "orbitCladdingState": "seg5_ochre_upgrade",
                    "local_idx": frame_index,
                },
            )
        if 15 <= frame_index <= 29:
            patch = {
                **sync_common,
                "activeTier": "tier0_coast",
                "coastShot": "coast_establishing",
                "coastDeckState": "upgraded_26_5m",
                "tLocal": 4.40,
            }
            return (
                "t0_c_upgraded_26_5m",
                patch,
                {
                    "tier": "tier0_coast",
                    "coastQualityTier": "C",
                    "coastShot": "coast_establishing",
                    "coastDeckState": "upgraded_26_5m",
                    "orbitCladdingState": "seg5_ochre_upgrade",
                    "local_idx": frame_index - 15,
                },
            )
        if 30 <= frame_index <= 44:
            sub_i = frame_index - 30
            patch = {
                **sync_common,
                "activeTier": "tier2_approach",
                "tier2Preset": "key_1800m",
                "coastDeckState": "upgraded_26_5m",
                "tLocal": 4.40,
            }
            return (
                "t2_1800m_ochre",
                patch,
                {
                    "tier": "tier2_approach",
                    "tier2Preset": "key_1800m",
                    "coastDeckState": "upgraded_26_5m",
                    "orbitCladdingState": "seg5_ochre_upgrade",
                    "local_idx": sub_i,
                },
            )
        if 45 <= frame_index <= 59:
            sub_i = frame_index - 45
            t_loc = round(4.40 + (sub_i / float(FPS)), 6)
            patch = {
                **sync_common,
                "activeTier": "tier3_local",
                "coastDeckState": "upgraded_26_5m",
                "tLocal": t_loc,
            }
            return (
                "t3_cross_ochre",
                patch,
                {
                    "tier": "tier3_local",
                    "tLocal": t_loc,
                    "coastDeckState": "upgraded_26_5m",
                    "orbitCladdingState": "seg5_ochre_upgrade",
                    "local_idx": sub_i,
                },
            )
        if 60 <= frame_index <= 74:
            sub_i = frame_index - 60
            t_last = round(4.40 + (14 / float(FPS)), 6)
            patch = {
                **sync_common,
                "activeTier": "tier0_coast",
                "coastShot": "coast_establishing",
                "coastDeckState": "upgraded_26_5m",
                "tLocal": t_last,
            }
            return (
                "t0_c_return_26_5m",
                patch,
                {
                    "tier": "tier0_coast",
                    "coastQualityTier": "C",
                    "coastShot": "coast_establishing",
                    "coastDeckState": "upgraded_26_5m",
                    "orbitCladdingState": "seg5_ochre_upgrade",
                    "local_idx": sub_i,
                },
            )
        raise ValueError(f"Frame index {frame_index} out of range for state_sync_roundtrip")

    raise ValueError(f"Unknown clip_key: {clip_key}")


def capture_single_clip(
    clip_key: str,
    drv: Optional[H5dClipPageDriver],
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
    prewarm_ring_audit: Optional[Dict[str, Any]] = None
    ring_prewarmed = False
    state_persist_check_f60: Optional[Dict[str, Any]] = None
    prev_rendered_idx = -2

    missing_before = count_missing_cache_frames(clip_cache_dir, clip_key, total_frames)
    print(
        f"[H5d-Clips:{clip_key}] total={total_frames} frames "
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

        # For state_sync_roundtrip f60 (contiguous transition from f59), verify build state persisted
        # BEFORE touching coastDeckState/orbitCladdingState, and navigate back using tier/shot only!
        effective_patch = dict(patch)
        if clip_key == "state_sync_roundtrip" and i == 60 and prev_rendered_idx == 59:
            pre_bs = drv.get_build_state()
            effective_patch.pop("coastDeckState", None)
            effective_patch.pop("orbitCladdingState", None)
            tel = drv.set_state(effective_patch)
            post_bs = drv.get_build_state()
            state_persist_check_f60 = {
                "checked_contiguous_without_repassing_build_state": True,
                "before_return_build_state": pre_bs,
                "after_return_build_state": post_bs,
                "persisted_exact": (
                    pre_bs.get("coastDeckState") == "upgraded_26_5m"
                    and pre_bs.get("orbitCladdingState") == "seg5_ochre_upgrade"
                    and post_bs.get("coastDeckState") == "upgraded_26_5m"
                    and post_bs.get("orbitCladdingState") == "seg5_ochre_upgrade"
                ),
            }
        else:
            tel = drv.set_state(effective_patch)

        # Pre-warm RingAuto texture cleanly once on first Tier 3 frame rendered in this clip so ring_0 has zero pop-in
        if patch.get("activeTier") == "tier3_local" and not ring_prewarmed:
            prewarm_ring_audit = drv.wait_for_ring_ready(15000)
            tel = drv.render_now()
            drv.check_gl_error(f"{clip_key}_ring_prewarm_f{i:04d}")
            ring_prewarmed = True

        img, gl_err = drv.capture_canvas_frame_and_gl_check(f"{clip_key}_f{i:04d}")
        inst_audit = (
            drv.get_live_instance_audit()
            if patch.get("activeTier") in ("tier2_approach", "tier3_local")
            else {"climberBodyCount": 0, "seg5OchreOverride": False, "ochreInstanceCount": 0}
        )
        meta = compact_frame_meta(
            clip_key=clip_key,
            frame_index=i,
            segment_tag=seg_tag,
            scheduled_params=sched,
            tel=tel,
            inst_audit=inst_audit,
            gl_error=gl_err,
        )
        write_cached_frame(clip_cache_dir, i, img, meta)
        frame_metas.append(meta)
        newly_rendered += 1
        prev_rendered_idx = i

        if (i + 1) % 15 == 0 or (i + 1) == total_frames:
            print(
                f"  [{clip_key}] frame {i + 1:03d}/{total_frames:03d} "
                f"(seg={seg_tag}, tier={meta['activeTier']}, deck={meta.get('coastDeckState')}, "
                f"clad={meta.get('orbitCladdingState')}, t={meta.get('t')}, "
                f"ring0_w={meta.get('ring0_effectiveWeight', 0.0):.3f})",
                flush=True,
            )

    offline_capture_wall_s = round(time.perf_counter() - t_cap0, 3)

    print(
        f"[H5d-Clips:{clip_key}] Encoding {out_mp4.name} via PyAV libx264 (crf={crf}, preset={preset})...",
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
    checkpoints: Dict[str, Any] = {}
    clip_verif_ok = bool(decode_audit["decoded_integrity_ok"] and zero_clip_gl_errors)

    if clip_key == "h6b_4tier_relay":
        tier_counts: Dict[str, int] = {
            "tier0_coast": 0,
            "tier1_global": 0,
            "tier2_approach": 0,
            "tier3_local": 0,
        }
        shot_counts: Dict[str, int] = {"coast_establishing": 0, "coast_waterline_upward": 0}
        for m in frame_metas:
            at = str(m.get("activeTier") or "")
            tier_counts[at] = tier_counts.get(at, 0) + 1
            if at == "tier0_coast":
                cs = str(m.get("coastShot") or "")
                shot_counts[cs] = shot_counts.get(cs, 0) + 1

        t0_frames = frame_metas[0:30]
        t3_frames = frame_metas[90:120]
        t0_all_ready = all(
            str(m.get("coastStatus")) == "ready"
            and not bool(m.get("coastFallbackActive", False))
            and str(m.get("coastQualityTier")) == "C"
            and str(m.get("coastDeckState")) == "base_18_5m"
            for m in t0_frames
        )
        t3_all_ring_ready = all(bool(m.get("ringStructReady", False)) for m in t3_frames)
        t3_ring0_weights = [float(m.get("ring0_effectiveWeight", 0.0)) for m in t3_frames]
        t3_ys = [float(m.get("y", 0.0)) for m in t3_frames]
        peak_ring0_w = max(t3_ring0_weights) if t3_ring0_weights else 0.0
        crosses_ring0_y0 = bool(t3_ys and min(t3_ys) < 0.0 and max(t3_ys) > 0.0)
        t3_climber_body_1 = all(int(m.get("climberBodyCount", 0)) == 1 for m in t3_frames)
        t3_hashes_ok = all(
            bool(m.get("protoHashMatch", False)) and bool(m.get("texHashMatch", False))
            for m in t3_frames
        )
        tier_counts_exact = (
            tier_counts.get("tier0_coast") == 30
            and shot_counts.get("coast_establishing") == 15
            and shot_counts.get("coast_waterline_upward") == 15
            and tier_counts.get("tier1_global") == 30
            and tier_counts.get("tier2_approach") == 30
            and tier_counts.get("tier3_local") == 30
        )

        checkpoints = {
            "t0_h6b_c_shot1_frame0": frame_metas[0],
            "t0_h6b_c_shot2_frame15": frame_metas[15],
            "t1_global_frame30": frame_metas[30],
            "t2_approach_frame60": frame_metas[60],
            "t3_crossing_frame90": frame_metas[90],
            "t3_crossing_frame119": frame_metas[119],
            "tier_frame_counts": tier_counts,
            "coast_shot_frame_counts": shot_counts,
            "tier_counts_exact_30_30_30_30": tier_counts_exact,
            "tier0_h6b_tierC_all_ready_no_fallback": t0_all_ready,
            "tier3_all_ring_struct_ready": t3_all_ring_ready,
            "tier3_peak_ring0_weight": round(peak_ring0_w, 6),
            "tier3_y_range_m": [round(min(t3_ys), 4), round(max(t3_ys), 4)] if t3_ys else [],
            "tier3_crosses_ring0_y0": crosses_ring0_y0,
            "tier3_climber_body_count_is_1": t3_climber_body_1,
            "tier3_sha256_hashes_ok": t3_hashes_ok,
            "prewarm_ring_status": prewarm_ring_audit.get("ringStructStatus") if prewarm_ring_audit else "cached",
        }
        clip_verif_ok = bool(
            clip_verif_ok
            and tier_counts_exact
            and t0_all_ready
            and t3_all_ring_ready
            and peak_ring0_w >= 0.99
            and crosses_ring0_y0
            and t3_climber_body_1
            and t3_hashes_ok
        )

    elif clip_key == "state_sync_roundtrip":
        seg0 = frame_metas[0:15]
        seg1 = frame_metas[15:30]
        seg2 = frame_metas[30:45]
        seg3 = frame_metas[45:60]
        seg4 = frame_metas[60:75]

        tiers_exact = (
            all(m.get("activeTier") == "tier0_coast" for m in seg0)
            and all(m.get("activeTier") == "tier0_coast" for m in seg1)
            and all(m.get("activeTier") == "tier2_approach" for m in seg2)
            and all(m.get("activeTier") == "tier3_local" for m in seg3)
            and all(m.get("activeTier") == "tier0_coast" for m in seg4)
        )
        t0_base_ok = all(
            str(m.get("coastStatus")) == "ready"
            and not bool(m.get("coastFallbackActive", False))
            and str(m.get("coastQualityTier")) == "C"
            and str(m.get("coastDeckState")) == "base_18_5m"
            and str(m.get("orbitCladdingState")) == "seg5_ochre_upgrade"
            for m in seg0
        )
        t0_up_ok = all(
            str(m.get("coastStatus")) == "ready"
            and not bool(m.get("coastFallbackActive", False))
            and str(m.get("coastQualityTier")) == "C"
            and str(m.get("coastDeckState")) == "upgraded_26_5m"
            and str(m.get("orbitCladdingState")) == "seg5_ochre_upgrade"
            for m in seg1
        )
        t2_ochre_ok = all(
            str(m.get("coastDeckState")) == "upgraded_26_5m"
            and str(m.get("orbitCladdingState")) == "seg5_ochre_upgrade"
            and bool(m.get("seg5OchreOverride", False))
            for m in seg2
        )
        t3_ochre_ok = all(
            str(m.get("coastDeckState")) == "upgraded_26_5m"
            and str(m.get("orbitCladdingState")) == "seg5_ochre_upgrade"
            and bool(m.get("seg5OchreOverride", False))
            and bool(m.get("ringStructReady", False))
            and int(m.get("climberBodyCount", 0)) == 1
            for m in seg3
        )
        t3_ts = [float(m.get("t", 0.0)) for m in seg3]
        t3_ys = [float(m.get("y", 0.0)) for m in seg3]
        t3_t_inc = all(t3_ts[k] > t3_ts[k - 1] + 1e-4 for k in range(1, len(t3_ts)))
        t3_y_inc = all(t3_ys[k] > t3_ys[k - 1] + 1e-4 for k in range(1, len(t3_ys)))
        t3_crosses_r0 = bool(t3_ys and min(t3_ys) < 0.0 and max(t3_ys) > 0.0)
        t3_peak_r0_w = max((float(m.get("ring0_effectiveWeight", 0.0)) for m in seg3), default=0.0)
        t0_ret_ok = all(
            str(m.get("coastStatus")) == "ready"
            and not bool(m.get("coastFallbackActive", False))
            and str(m.get("coastQualityTier")) == "C"
            and str(m.get("coastDeckState")) == "upgraded_26_5m"
            and str(m.get("orbitCladdingState")) == "seg5_ochre_upgrade"
            for m in seg4
        )

        # Direct lossless PNG diff checks from cached frames:
        #   1) f0 (base_18_5m) vs f15 (upgraded_26_5m) MUST visibly differ
        #   2) f15 (upgraded_26_5m before orbital tour) vs f60 (upgraded_26_5m after returning) MUST match (max_rgb_diff == 0)
        f0_png, _ = cache_frame_paths(clip_cache_dir, 0)
        f15_png, _ = cache_frame_paths(clip_cache_dir, 15)
        f60_png, _ = cache_frame_paths(clip_cache_dir, 60)
        with Image.open(f0_png) as im0, Image.open(f15_png) as im15, Image.open(f60_png) as im60:
            diff_base_vs_up = compute_image_diff(im0.convert("RGB"), im15.convert("RGB"))
            diff_up_vs_ret = compute_image_diff(im15.convert("RGB"), im60.convert("RGB"))

        deck_visually_shifted = int(diff_base_vs_up.get("diff_px_gt10", 0)) > 0
        return_matches_upgraded_exact = int(diff_up_vs_ret.get("max_rgb_diff", 999)) == 0
        persist_live_ok = (
            True
            if state_persist_check_f60 is None
            else bool(state_persist_check_f60.get("persisted_exact", False))
        )

        checkpoints = {
            "t0_base_frame0": frame_metas[0],
            "t0_deckUp8m_frame15": frame_metas[15],
            "t2_1800m_ochre_frame30": frame_metas[30],
            "t3_cross_ochre_frame45": frame_metas[45],
            "t3_cross_ochre_frame59": frame_metas[59],
            "t0_return_deckUp8m_frame60": frame_metas[60],
            "t0_return_deckUp8m_frame74": frame_metas[74],
            "tier_sequence_15x5_exact": tiers_exact,
            "t0_base_18_5m_ok": t0_base_ok,
            "t0_upgraded_26_5m_ok": t0_up_ok,
            "t2_1800m_ochre_synced_ok": t2_ochre_ok,
            "t3_cross_ochre_and_ringAuto_ok": t3_ochre_ok,
            "t3_t_range_s": [round(t3_ts[0], 4), round(t3_ts[-1], 4)] if t3_ts else [],
            "t3_y_range_m": [round(t3_ys[0], 4), round(t3_ys[-1], 4)] if t3_ys else [],
            "t3_t_strictly_increasing": t3_t_inc,
            "t3_y_strictly_increasing": t3_y_inc,
            "t3_crosses_ring0_y0": t3_crosses_r0,
            "t3_peak_ring0_weight": round(t3_peak_r0_w, 6),
            "t0_return_upgraded_26_5m_ok": t0_ret_ok,
            "diff_f0_base_vs_f15_upgraded": diff_base_vs_up,
            "deck_visually_shifted_gt10": deck_visually_shifted,
            "diff_f15_upgraded_vs_f60_return": diff_up_vs_ret,
            "return_matches_upgraded_max_rgb_diff_0": return_matches_upgraded_exact,
            "live_state_persistence_at_f60": state_persist_check_f60 or {"skipped_cached": True},
            "prewarm_ring_status": prewarm_ring_audit.get("ringStructStatus") if prewarm_ring_audit else "cached",
        }
        clip_verif_ok = bool(
            clip_verif_ok
            and tiers_exact
            and t0_base_ok
            and t0_up_ok
            and t2_ochre_ok
            and t3_ochre_ok
            and t3_t_inc
            and t3_y_inc
            and t3_crosses_r0
            and t3_peak_r0_w >= 0.99
            and t0_ret_ok
            and deck_visually_shifted
            and return_matches_upgraded_exact
            and persist_live_ok
        )

    print(
        f"[H5d-Clips:{clip_key}] DONE {out_mp4.name} | {decode_audit['bytes']:,} B | "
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
# 6. Decoded PyAV Sample Strip Builder (/tmp/h5d_clip_sample_strip.png)
# =============================================================================


def build_decoded_sample_strip(out_dir: Path, strip_path: Path) -> Dict[str, Any]:
    """
    Independently decodes 6 key-sampled frames from each available H5d MP4 clip via PyAV
    and composes `/tmp/h5d_clip_sample_strip.png` (2 rows x 6 cols) with dedicated dark
    header bands strictly ABOVE each frame (zero text overlaid on rendered video frames).
    """
    rows: List[Tuple[str, List[Tuple[str, Image.Image]]]] = []

    relay_labels = {
        0: "relay f000 T0-H6bC-S1",
        20: "relay f020 T0-H6bC-S2",
        30: "relay f030 T1-u0.00",
        60: "relay f060 T2-2400m",
        90: "relay f090 T3-t4.40s",
        119: "relay f119 T3-t5.37s",
    }
    sync_labels = {
        0: "sync f000 T0-C base18.5",
        15: "sync f015 T0-C +8m 26.5",
        30: "sync f030 T2-1800m Ochre",
        45: "sync f045 T3-t4.40 Ochre",
        57: "sync f057 T3-t4.80 r0",
        74: "sync f074 T0-Ret +8m",
    }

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
        lbl_map = relay_labels if clip_key == "h6b_4tier_relay" else sync_labels
        row_tiles: List[Tuple[str, Image.Image]] = []
        for idx in indices:
            if idx not in imgs_by_idx:
                continue
            label = lbl_map.get(idx, f"{clip_key} f{idx:03d}")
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
        "h6b_4tier_relay": (20, 34, 56),
        "state_sync_roundtrip": (34, 30, 50),
    }

    total_tiles = 0
    for r_idx, (clip_key, row_tiles) in enumerate(rows):
        hdr_bg = header_palette.get(clip_key, (22, 30, 48))
        y0 = pad + r_idx * (tile_h + header_h + pad)
        for c_idx, (label, img) in enumerate(row_tiles[:cols]):
            x0 = pad + c_idx * (tile_w + pad)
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
    print(f"[H5d-Clips] Wrote decoded PyAV sample strip -> {strip_path} ({len(rows)} rows x {cols} cols)", flush=True)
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
            "Capture 2 unlabeled 1280x720@30fps H.264 MP4 verification clips for Starfire H5d "
            "(h6b_4tier_relay, state_sync_roundtrip) via PyAV bundled libx264, run independent PyAV "
            "CPU decode audit, and build /tmp/h5d_clip_sample_strip.png."
        )
    )
    ap.add_argument(
        "--clip",
        choices=("h6b_4tier_relay", "state_sync_roundtrip", "all"),
        default="all",
        help="Clip to capture: h6b_4tier_relay | state_sync_roundtrip | all (default: all)",
    )
    ap.add_argument(
        "--port",
        type=int,
        default=8186,
        help="Local HTTP port for exp_elevator_h5d/web/serve.py (default: 8186)",
    )
    ap.add_argument("--h4c-dir", default=None, help="Optional read-only exp_elevator_h4c dir forwarded to serve.py")
    ap.add_argument("--h5-dir", default=None, help="Optional read-only exp_elevator_h5 dir forwarded to serve.py")
    ap.add_argument("--h6-dir", default=None, help="Optional read-only exp_elevator_h6 dir forwarded to serve.py")
    ap.add_argument("--h6b-dir", default=None, help="Optional read-only exp_elevator_h6b dir forwarded to serve.py")
    ap.add_argument("--hw-bench-dir", default=None, help="Optional read-only exp_gpu_bench_hw dir forwarded to serve.py")
    ap.add_argument(
        "--clean-cache",
        action="store_true",
        help="Remove cached PNG/JSON frames for selected clip(s) under /tmp/h5d_clip_cache before capture",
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
                print(f"[H5d-Clips] Cleaned frame cache: {cdir}", flush=True)

    total_missing = sum(
        count_missing_cache_frames(cache_root / ck, ck, int(CLIP_SPECS[ck]["total_frames"]))
        for ck in selected_clips
    )

    h4c_dir = resolve_h4c_dir(args.h4c_dir)
    h5_dir = resolve_h5_dir(args.h5_dir)
    h6_dir = resolve_h6_dir(args.h6_dir)
    h6b_dir = resolve_h6b_dir(args.h6b_dir)
    hw_bench_dir = resolve_hw_bench_dir(args.hw_bench_dir)

    existing = load_existing_manifest(manifest_path)
    clips_dict: Dict[str, Any] = dict(existing.get("clips", {})) if isinstance(existing.get("clips"), dict) else {}
    env_info: Dict[str, Any] = dict(existing.get("environment", {})) if isinstance(existing.get("environment"), dict) else {}
    env_info.update({
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "pyav_version": av.__version__,
        "pillow_version": PIL.__version__,
        "chromium_args": list(CHROMIUM_ARGS),
        "h4c_dir_resolved": str(h4c_dir) if h4c_dir is not None else None,
        "h5_dir_resolved": str(h5_dir) if h5_dir is not None else None,
        "h6_dir_resolved": str(h6_dir) if h6_dir is not None else None,
        "h6b_dir_resolved": str(h6b_dir) if h6b_dir is not None else None,
        "hw_bench_dir_resolved": str(hw_bench_dir) if hw_bench_dir is not None else None,
        "frame_cache_root": str(cache_root),
        "capture_backend_note": (
            "Offline deterministic capture runs on SwiftShader CPU WebGL2; "
            "real hardware GPU baseline is archived separately from RTX 3050 Laptop GPU "
            "(exp_gpu_bench_hw @ 3532398), while integrated/Apple Silicon/mobile GPUs remain 未测."
        ),
    })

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
        srv = start_local_server(
            args.port,
            h4c_dir=h4c_dir,
            h5_dir=h5_dir,
            h6_dir=h6_dir,
            h6b_dir=h6b_dir,
            hw_bench_dir=hw_bench_dir,
        )
        base_url = f"http://127.0.0.1:{args.port}/exp_elevator_h5d/web/index.html"
        init_url = (
            f"{base_url}?headless=1&w={WIDTH}&h={HEIGHT}"
            f"&tier=tier1_global&coastTier=C&display=display_enhanced&ringMode=RingAuto"
        )
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True, args=list(CHROMIUM_ARGS))
                try:
                    context = browser.new_context(
                        viewport={"width": WIDTH, "height": HEIGHT},
                        device_scale_factor=1,
                    )
                    page = context.new_page()
                    drv = H5dClipPageDriver(page, label="h5d_clips_headless")
                    cold_boot_ms = drv.goto_and_wait_ready(init_url, timeout_ms=60000)

                    gl_env = drv.get_env()
                    bench_env = gl_env.get("benchEnv") or {}
                    env_info.update({
                        "webgl_renderer": gl_env.get("rendererString") or bench_env.get("effectiveRenderer"),
                        "webgl_vendor": gl_env.get("vendorString") or bench_env.get("effectiveVendor"),
                        "webgl_version": gl_env.get("webglVersion") or bench_env.get("webglVersion"),
                        "canvas_width": gl_env.get("canvasWidth", WIDTH),
                        "canvas_height": gl_env.get("canvasHeight", HEIGHT),
                        "backend_class": bench_env.get("backendClass", "software_swiftshader"),
                        "parallel_shader_compile": gl_env.get("parallelShaderCompile"),
                        "cold_boot_stage1_ms": cold_boot_ms,
                    })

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
        print("[H5d-Clips] All requested frames found in cache; encoding & verifying without launching Chromium.", flush=True)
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

    strip_info = build_decoded_sample_strip(out_dir=out_dir, strip_path=SAMPLE_STRIP_PATH)

    ordered_clips: Dict[str, Any] = {}
    for ck in CLIP_ORDER:
        if ck in clips_dict:
            ordered_clips[ck] = clips_dict[ck]

    summary = rebuild_summary(ordered_clips)
    zero_runtime_errors = bool(runtime_error_summary.get("zero_unexpected_errors", False))
    dispose_ok = bool(isinstance(dispose_verification, dict) and dispose_verification.get("zeroLeak", False))
    all_gates_passed = bool(
        summary["all_clip_verifications_passed"]
        and summary["all_decode_integrity_passed"]
        and zero_runtime_errors
        and dispose_ok
    )

    manifest: Dict[str, Any] = {
        "schema_version": "1.0.0",
        "experiment_id": "H5D_COAST_SWAP_AND_STATE_SYNC",
        "task_id": "04-H5d-CoastSwapAndStateSync",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generator_script": "tools/capture_h5d_clips.py",
        "video_spec": {
            "width": WIDTH,
            "height": HEIGHT,
            "fps": FPS,
            "encoder": "PyAV bundled libx264 (zero system ffmpeg)",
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
    print(f"[H5d-Clips] Wrote {manifest_path} (all_gates_passed={all_gates_passed})", flush=True)

    if not all_gates_passed:
        print(
            f"[H5d-Clips] VERIFICATION FAILED: zero_runtime_errors={zero_runtime_errors}, "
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
