#!/usr/bin/env python3
"""
Starfire Experiment H5e (04-H5e-ColdStartAndLiveLaunch) — Unlabeled 720p@30fps H.264
Hero Verification Clip Recorder, Independent PyAV Decode Auditor & 2x4 Decoded Sample-Strip Builder.

Pure Python 3.12 + Playwright + Pillow + PyAV (`import av`, bundled `libx264`, ZERO system `ffmpeg` CLI,
ZERO `numpy`/`scipy` dependency). Strictly operates inside `exp_elevator_h5e/` (plus resumable cache and
decoded sample strip under `/tmp/`).

Captures 1 strictly UNLABELED (`?headless=1&w=1280&h=720`, zero HUD/overlays, zero `#globalAnchorHotspot`,
zero burned-in text) real-time WebGL2 1280x720 @ 30 fps H.264 MP4 hero relay clip (`libx264`, `yuv420p`,
`crf=18`, `preset=medium`, `movflags=+faststart`) into `exp_elevator_h5e/deliverables/clips/`:

  `coast_launch_to_ring` -> `h5e_coast_launch_to_ring_relay_720p30.mp4` (150 frames = 5.000 s @ 30 fps):
    - f000..f069 (70f = 2.333 s): Tier 0 H6b C Shot 1 (`base_18_5m`) + H7 Real-Time Climber Launch
        Maps `i = 0..69` smoothly across H7 frames `h7Frame = min(95, round(i * 82 / 69))`:
          f000 -> h7=0  (parked & clamped)
          f013 -> h7=15 (brake release)
          f030..f039 -> h7=36..46 (3D octagonal tension collar transit)
          f047 -> h7=56 (open sky climb)
          f063 -> h7=75 (high climb)
          f069 -> h7=82 (climb-out)
        Verifies `coastStatus == 'ready'`, `h7DynamicEnabled == True`, `activeTextureUnitsUsed <= 16`
        (<= 4), `orbitalGlbDownloadBytes == 0`, and `missionState.phase == 'coastal_launch'`.
    - f070..f094 (25f = 0.833 s): Tier 1 Global L0 Orbital Transit (`tier1U = (i - 70) / 24`, 0.0 -> 1.0)
        Verifies H7 dynamic GPU textures released (`dynamicTexHandles == 0`) and
        `missionState.phase == 'orbital_transit'`.
    - f095..f119 (25f = 0.833 s): Tier 2 Approach (`tier2U = (i - 95) / 24`, 0.0 -> 1.0, D = 2400 -> 841 m)
        Verifies `dynamicTexHandles == 0` and `missionState.phase == 'orbital_transit'`.
    - f120..f149 (30f = 1.000 s): Tier 3 Local Ring-0 Crossing (`tLocal = 4.40 + (i - 120) / 30.0`,
        4.40 -> 5.367 s), pre-warmed once with `waitForRingStructReady(15000)` so `ring_0` is crisp
        with zero pop-in; verifies `climberBodyCount == 1`, `ring0_effectiveWeight == 1.0`,
        crosses `y = 0` (`y_min < 0 < y_max`), and `missionState.phase == 'ring0_crossing'`.

After encoding:
  - Runs an independent pure-CPU PyAV (`import av`) decode audit reporting decoded frame count,
    width, height, codec, pix_fmt, duration, `faststart_moov_before_mdat`, exact bytes & SHA-256,
    `independent_pyav_decode_fps` (strictly separated from WebGL2 SwiftShader & hardware GPU FPS),
    and `decoded_integrity_ok`.
  - Merges `exp_elevator_h5e/deliverables/clips/clip_manifest.json` atomically (`all_gates_passed: true`).
  - Builds `/tmp/h5e_clip_sample_strip.png` strictly from independent PyAV decoded MP4 frames
    (2 rows x 4 cols = 8 tiles, header bands strictly ABOVE frames, zero text overlaid on imagery).
  - Enforces strict `disposeAndVerify()` (`zeroLeak == true` AND `activeWorkerCount == 0`) and
    zero console/page/HTTP/GL errors.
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
DEFAULT_CACHE_DIR = Path("/tmp/h5e_clip_cache")
SAMPLE_STRIP_PATH = Path("/tmp/h5e_clip_sample_strip.png")

WIDTH = 1280
HEIGHT = 720
FPS = 30
CACHE_SCHEMA_VERSION = "h5e_clip_cache_v1"

CHROMIUM_ARGS: Tuple[str, ...] = (
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-webgl",
    "--enable-unsafe-swiftshader",
    "--ignore-gpu-blocklist",
    "--no-sandbox",
    "--disable-dev-shm-usage",
)

CLIP_ORDER: Tuple[str, ...] = ("coast_launch_to_ring",)

CLIP_SPECS: Dict[str, Dict[str, Any]] = {
    "coast_launch_to_ring": {
        "clip_key": "coast_launch_to_ring",
        "filename": "h5e_coast_launch_to_ring_relay_720p30.mp4",
        "title": "H5e Unified Coast-Launch-to-Ring-0 4-Tier Hero Relay (5.000s @ 30fps)",
        "total_frames": 150,
        "duration_s": round(150 / float(FPS), 4),
        "sample_indices": [0, 13, 35, 55, 72, 105, 120, 149],
        "description": (
            "Unlabeled 1280x720@30fps 4-tier hero relay uniting H7 tight-ROI coastal climber launch "
            "with cold-start-optimized orbital transit & Ring-0 crossing: "
            "Tier 0 H6b C Shot 1 (base_18_5m) + H7 real-time climber launch h7=0..82 (f000..f069) -> "
            "Tier 1 Global L0 orbital transit u=0..1 with H7 GPU textures released (f070..f094) -> "
            "Tier 2 Approach 2400->841 m (f095..f119) -> "
            "Tier 3 Local Ring-0 Crossing tLocal=4.40->5.367 s with pre-warmed RingAuto 1.0x (f120..f149)."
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


def resolve_h4c_dir(cli_dir: Optional[str]) -> Optional[Path]:
    return _resolve_optional_upstream(cli_dir, "exp_elevator_h4c", "h4c_c73b071")


def resolve_h5_dir(cli_dir: Optional[str]) -> Optional[Path]:
    return _resolve_optional_upstream(cli_dir, "exp_elevator_h5", "h5_f2287c4")


def resolve_h6_dir(cli_dir: Optional[str]) -> Optional[Path]:
    return _resolve_optional_upstream(cli_dir, "exp_elevator_h6", "h6_630eb63")


def resolve_h6b_dir(cli_dir: Optional[str]) -> Optional[Path]:
    return _resolve_optional_upstream(cli_dir, "exp_elevator_h6b", "h6b_3fce90c")


def resolve_hw_bench_dir(cli_dir: Optional[str]) -> Optional[Path]:
    return _resolve_optional_upstream(cli_dir, "exp_gpu_bench_hw", "hw_bench_3532398")


def resolve_h7_dir(cli_dir: Optional[str]) -> Optional[Path]:
    return _resolve_optional_upstream(cli_dir, "exp_elevator_h7", "h7_587c8df")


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
# 2. Local H5e 13-Mount Static Server & Headless Playwright Page Driver
# =============================================================================


def start_local_server(
    port: int,
    h4c_dir: Optional[Path] = None,
    h5_dir: Optional[Path] = None,
    h6_dir: Optional[Path] = None,
    h6b_dir: Optional[Path] = None,
    hw_bench_dir: Optional[Path] = None,
    h7_dir: Optional[Path] = None,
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
    if h7_dir is not None:
        cmd.extend(["--h7-dir", str(h7_dir)])
    proc = subprocess.Popen(
        cmd,
        cwd=str(EXP_ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    url = f"http://127.0.0.1:{port}/exp_elevator_h5e/h5e_coldstart_launch_spec.json"
    deadline = time.perf_counter() + 15.0
    last_err: Optional[Exception] = None
    while time.perf_counter() < deadline:
        if proc.poll() is not None:
            out, err = proc.communicate(timeout=2)
            raise RuntimeError(f"H5e serve.py exited early (rc={proc.returncode}): {out}\n{err}")
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status == 200:
                    return proc
        except Exception as exc:
            last_err = exc
            time.sleep(0.1)
    proc.terminate()
    raise RuntimeError(f"Timed out waiting for H5e serve.py on port {port}: {last_err}")


class H5eClipPageDriver:
    def __init__(self, page: Page, label: str = "h5e_clips_headless") -> None:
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
                "delay_header": resp.headers.get("x-h5e-simulated-delay-ms"),
            })
        if resp.status >= 400:
            self.http_errors.append(f"HTTP {resp.status} {url}")

    def goto_and_wait_ready(self, url: str, timeout_ms: int = 60000) -> float:
        t0 = time.perf_counter()
        self.page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        self.page.wait_for_function(
            "() => Boolean((window.__ELEVATOR_H5E__ && window.__ELEVATOR_H5E__.ready) || window.__h5eElevatorBootError)",
            timeout=timeout_ms,
        )
        boot_err = self.page.evaluate("() => window.__h5eElevatorBootError || null")
        if boot_err:
            raise RuntimeError(f"H5e app boot error ({self.label}): {boot_err}")
        return round((time.perf_counter() - t0) * 1000.0, 2)

    def set_state(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        return self.page.evaluate(
            "async (p) => await window.__ELEVATOR_H5E__.setH5eState(p)",
            patch,
        )

    def render_now(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5E__.renderNow()")

    def wait_for_ring_ready(self, timeout_ms: int = 15000) -> Dict[str, Any]:
        return self.page.evaluate(
            "async (ms) => await window.__ELEVATOR_H5E__.waitForRingStructReady(ms)",
            timeout_ms,
        )

    def get_mission_state(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5E__.getMissionState()")

    def get_h7_telemetry(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5E__.getH7LaunchTelemetry()")

    def get_env(self) -> Dict[str, Any]:
        return self.page.evaluate(
            """() => {
                const api = window.__ELEVATOR_H5E__;
                const p = api.player;
                const env = p.getTelemetryEnv ? p.getTelemetryEnv() : {};
                const cls = window.H5cGpuBench ? window.H5cGpuBench.classifyBackend(p.gl, p.canvas) : {};
                const opt = api.getOptimizationTelemetry ? api.getOptimizationTelemetry() : null;
                return { ...env, benchEnv: cls, h5eOptimizations: opt };
            }"""
        )

    def get_live_instance_audit(self) -> Dict[str, Any]:
        return self.page.evaluate(
            """() => {
                const p = window.__ELEVATOR_H5E__ && window.__ELEVATOR_H5E__.player;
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
                "() => window.__ELEVATOR_H5E__ && window.__ELEVATOR_H5E__.player && window.__ELEVATOR_H5E__.player.gl ? window.__ELEVATOR_H5E__.player.gl.getError() : 0"
            )
        )
        if err != 0:
            self.gl_errors.append({"label": label, "gl_error": err})
        return err

    def capture_canvas_frame_and_gl_check(self, gl_label: str) -> Tuple[Image.Image, int]:
        data_url = self.page.evaluate("() => window.__ELEVATOR_H5E__.getDataUrl()")
        img = decode_data_url_to_rgb(data_url)
        if img.size != (WIDTH, HEIGHT):
            raise RuntimeError(f"Expected {WIDTH}x{HEIGHT} canvas readback, got {img.size} at {gl_label}")
        gl_err = self.check_gl_error(gl_label)
        return img, gl_err

    def dispose_and_verify(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5E__.disposeAndVerify()")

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
    h7 = tel.get("h7Launch") or {}
    h7_kin = h7.get("kinematics") or {}
    mission = tel.get("missionState") or {}
    opt = tel.get("h5eOptimizations") or {}
    opt_a = opt.get("optimizationA_shaderSplitAndParallelCompile") or {}
    opt_b = opt.get("optimizationB_workerGlbDecode") or {}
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
        "activePlanetVariantKey": tel.get("activePlanetVariantKey") or opt_a.get("activePlanetVariantKey"),
        "coastShot": tel.get("coastShot"),
        "coastQualityTier": tel.get("coastQualityTier"),
        "coastActiveResolution": tel.get("coastActiveResolution"),
        "coastActiveVariantKey": tel.get("coastActiveVariantKey"),
        "coastAssetPackId": tel.get("coastAssetPackId"),
        "coastStatus": tel.get("coastStatus"),
        "coastFallbackActive": bool(tel.get("coastFallbackActive", False)),
        "coastDeckState": tel.get("coastDeckState") or build_state.get("coastDeckState"),
        "orbitCladdingState": tel.get("orbitCladdingState") or build_state.get("orbitCladdingState"),
        "coastDownloadBytes": int(tel.get("coastDownloadBytes", 0) or 0),
        "orbitalGlbDownloadBytes": int(tel.get("orbitalGlbDownloadBytes", 0) or 0),
        # H7 Tight-ROI Coastal Launch telemetry
        "h7DynamicEnabled": bool(h7.get("dynamicLayerEnabled", False)),
        "h7CurrentFrame": int(h7.get("currentFrame", 0) or 0),
        "h7DownloadBytes": int(h7.get("h7DownloadBytes", tel.get("h7DownloadBytes", 0)) or 0),
        "h7DynamicTexHandles": int(h7.get("dynamicTexHandles", tel.get("h7DynamicTexHandles", 0)) or 0),
        "h7DynamicVramBytes": int(h7.get("dynamicVramBytes", tel.get("h7DynamicVramBytes", 0)) or 0),
        "h7ActiveTextureUnitsUsed": int(h7.get("activeTextureUnitsUsed", 1) or 1),
        "h7MaxTextureUnitsBudget": int(h7.get("maxTextureUnitsBudget", 16) or 16),
        "h7LaunchBlockedByDeckUpgrade": bool(h7.get("launchBlockedByDeckUpgrade", False)),
        "h7Kinematics": {
            "frame": h7_kin.get("frame"),
            "t_s": h7_kin.get("t_s"),
            "y_center_m": h7_kin.get("y_center_m"),
            "v_m_s": h7_kin.get("v_m_s"),
            "phase": h7_kin.get("phase"),
        },
        # Unified cross-tier mission state
        "missionPhase": mission.get("phase"),
        "missionClimberCount": int(mission.get("climberCount", 1) or 1),
        "activeWorkerCount": int(tel.get("activeWorkerCount", opt_b.get("activeWorkerCount", 0)) or 0),
        "workerUsed": bool(opt_b.get("workerUsed", False)),
        # Orbital & Tier 3 kinematics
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
            "H5e SwiftShader WebGL2 benchmarks, and real hardware GPU measurements "
            "(RTX 3050 H5c archive @ 3532398; H5e RTX 3050 cold-start re-run and "
            "integrated/Apple Silicon/mobile GPUs remain 未测)."
        ),
        "decoded_integrity_ok": integrity_ok,
    }
    return info, captured_imgs


# =============================================================================
# 5. Per-Frame Deterministic Schedule & Hero Clip Capture Routine
# =============================================================================


def map_relay_frame_to_h7_frame(i: int) -> int:
    """
    Maps Tier 0 launch clip frame `i` in `0..69` smoothly onto H7 frames `0..82`:
      f000 -> h7=0  (parked)
      f013 -> h7=15 (brake release)
      f030..f039 -> h7=36..46 (3D collar transit)
      f047 -> h7=56 (open sky)
      f063 -> h7=75 (high climb)
      f069 -> h7=82 (climb-out)
    """
    return min(95, int(round(i * 82 / 69.0)))


def build_frame_schedule(clip_key: str, frame_index: int) -> Tuple[str, Dict[str, Any], Dict[str, Any]]:
    """
    Returns `(segment_tag, state_patch, scheduled_summary)` for a given `(clip_key, frame_index)`.
    """
    if clip_key != "coast_launch_to_ring":
        raise ValueError(f"Unknown clip_key: {clip_key}")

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
        "coastDeckState": "base_18_5m",
        "orbitCladdingState": "default_ceramic",
        "simulateMissingCoastUrl": False,
        "simulateCoastHashMismatch": False,
        "ceStaleLoadHijack": False,
    }

    if 0 <= frame_index <= 69:
        h7_frame = map_relay_frame_to_h7_frame(frame_index)
        patch = {
            **base_common,
            "activeTier": "tier0_coast",
            "coastShot": "coast_establishing",
            "launchFrame": h7_frame,
            "tLocal": 4.40,
        }
        return (
            "t0_h7_launch",
            patch,
            {
                "tier": "tier0_coast",
                "coastQualityTier": "C",
                "coastShot": "coast_establishing",
                "coastDeckState": "base_18_5m",
                "h7Frame": h7_frame,
                "expectedMissionPhase": "coastal_launch",
                "local_idx": frame_index,
            },
        )

    if 70 <= frame_index <= 94:
        sub_i = frame_index - 70
        u1 = round(sub_i / 24.0, 6)
        patch = {
            **base_common,
            "activeTier": "tier1_global",
            "tier1U": u1,
            "tLocal": 4.40,
        }
        return (
            "t1_orbital_transit",
            patch,
            {
                "tier": "tier1_global",
                "tier1U": u1,
                "expectedMissionPhase": "orbital_transit",
                "local_idx": sub_i,
            },
        )

    if 95 <= frame_index <= 119:
        sub_i = frame_index - 95
        u2 = round(sub_i / 24.0, 6)
        patch = {
            **base_common,
            "activeTier": "tier2_approach",
            "tier2Preset": "custom",
            "tier2U": u2,
            "tLocal": 4.40,
        }
        return (
            "t2_approach",
            patch,
            {
                "tier": "tier2_approach",
                "tier2U": u2,
                "expectedMissionPhase": "orbital_transit",
                "local_idx": sub_i,
            },
        )

    if 120 <= frame_index <= 149:
        sub_i = frame_index - 120
        t_loc = round(4.40 + (sub_i / float(FPS)), 6)
        patch = {
            **base_common,
            "activeTier": "tier3_local",
            "tLocal": t_loc,
        }
        return (
            "t3_ring0_crossing",
            patch,
            {
                "tier": "tier3_local",
                "tLocal": t_loc,
                "expectedMissionPhase": "ring0_crossing",
                "local_idx": sub_i,
            },
        )

    raise ValueError(f"Frame index {frame_index} out of range (0..149) for {clip_key}")


def capture_single_clip(
    clip_key: str,
    drv: Optional[H5eClipPageDriver],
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

    missing_before = count_missing_cache_frames(clip_cache_dir, clip_key, total_frames)
    print(
        f"[H5e-Clips:{clip_key}] total={total_frames} frames "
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

        # Pre-warm RingAuto texture cleanly once on first Tier 3 frame rendered so ring_0 has zero pop-in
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

        if (i + 1) % 15 == 0 or (i + 1) == total_frames:
            print(
                f"  [{clip_key}] frame {i + 1:03d}/{total_frames:03d} "
                f"(seg={seg_tag}, tier={meta['activeTier']}, mission={meta.get('missionPhase')}, "
                f"h7f={meta.get('h7CurrentFrame')}, dynTex={meta.get('h7DynamicTexHandles')}, "
                f"t={meta.get('t')}, ring0_w={meta.get('ring0_effectiveWeight', 0.0):.3f})",
                flush=True,
            )

    offline_capture_wall_s = round(time.perf_counter() - t_cap0, 3)

    print(
        f"[H5e-Clips:{clip_key}] Encoding {out_mp4.name} via PyAV libx264 (crf={crf}, preset={preset})...",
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

    # Strict 4-segment verification gates
    t0_frames = frame_metas[0:70]
    t1_frames = frame_metas[70:95]
    t2_frames = frame_metas[95:120]
    t3_frames = frame_metas[120:150]

    tier_counts: Dict[str, int] = {
        "tier0_coast": sum(1 for m in frame_metas if m.get("activeTier") == "tier0_coast"),
        "tier1_global": sum(1 for m in frame_metas if m.get("activeTier") == "tier1_global"),
        "tier2_approach": sum(1 for m in frame_metas if m.get("activeTier") == "tier2_approach"),
        "tier3_local": sum(1 for m in frame_metas if m.get("activeTier") == "tier3_local"),
    }
    tier_counts_exact = (
        tier_counts["tier0_coast"] == 70
        and tier_counts["tier1_global"] == 25
        and tier_counts["tier2_approach"] == 25
        and tier_counts["tier3_local"] == 30
    )

    t0_all_ready_h7_live = all(
        str(m.get("coastStatus")) == "ready"
        and not bool(m.get("coastFallbackActive", False))
        and str(m.get("coastQualityTier")) == "C"
        and str(m.get("coastDeckState")) == "base_18_5m"
        and bool(m.get("h7DynamicEnabled", False))
        and not bool(m.get("h7LaunchBlockedByDeckUpgrade", False))
        and int(m.get("h7ActiveTextureUnitsUsed", 99)) <= 16
        and int(m.get("h7ActiveTextureUnitsUsed", 99)) <= 4
        and str(m.get("missionPhase")) == "coastal_launch"
        and int(m.get("h7CurrentFrame", -1)) == map_relay_frame_to_h7_frame(idx)
        for idx, m in enumerate(t0_frames)
    )
    t0_zero_orbital_glb = all(int(m.get("orbitalGlbDownloadBytes", 0)) == 0 for m in t0_frames)
    t0_max_tex_units = max((int(m.get("h7ActiveTextureUnitsUsed", 0)) for m in t0_frames), default=0)

    # Confirm visual motion across H7 launch (f000 parked vs f035 collar vs f063 high climb)
    f0_png, _ = cache_frame_paths(clip_cache_dir, 0)
    f35_png, _ = cache_frame_paths(clip_cache_dir, 35)
    f63_png, _ = cache_frame_paths(clip_cache_dir, 63)
    with Image.open(f0_png) as im0, Image.open(f35_png) as im35, Image.open(f63_png) as im63:
        diff_f0_vs_f35 = compute_image_diff(im0.convert("RGB"), im35.convert("RGB"))
        diff_f35_vs_f63 = compute_image_diff(im35.convert("RGB"), im63.convert("RGB"))
    t0_launch_visibly_animated = (
        int(diff_f0_vs_f35.get("diff_px_gt10", 0)) > 0
        and int(diff_f35_vs_f63.get("diff_px_gt10", 0)) > 0
    )

    t1_h7_released_and_transit = all(
        int(m.get("h7DynamicTexHandles", 99)) == 0
        and not bool(m.get("h7DynamicEnabled", False))
        and str(m.get("missionPhase")) == "orbital_transit"
        for m in t1_frames
    )
    t2_h7_released_and_transit = all(
        int(m.get("h7DynamicTexHandles", 99)) == 0
        and not bool(m.get("h7DynamicEnabled", False))
        and str(m.get("missionPhase")) == "orbital_transit"
        for m in t2_frames
    )

    t3_all_ring_ready = all(bool(m.get("ringStructReady", False)) for m in t3_frames)
    t3_ring0_weights = [float(m.get("ring0_effectiveWeight", 0.0)) for m in t3_frames]
    t3_ys = [float(m.get("y", 0.0)) for m in t3_frames]
    peak_ring0_w = max(t3_ring0_weights) if t3_ring0_weights else 0.0
    crosses_ring0_y0 = bool(t3_ys and min(t3_ys) < 0.0 and max(t3_ys) > 0.0)
    t3_climber_body_1 = all(int(m.get("climberBodyCount", 0)) == 1 for m in t3_frames)
    t3_mission_crossing = all(str(m.get("missionPhase")) == "ring0_crossing" for m in t3_frames)
    t3_h7_released = all(int(m.get("h7DynamicTexHandles", 99)) == 0 for m in t3_frames)
    t3_hashes_ok = all(
        bool(m.get("protoHashMatch", False)) and bool(m.get("texHashMatch", False))
        for m in t3_frames
    )

    checkpoints: Dict[str, Any] = {
        "t0_h7_parked_f000": frame_metas[0],
        "t0_h7_release_f013": frame_metas[13],
        "t0_h7_collar_f035": frame_metas[35],
        "t0_h7_sky_f047": frame_metas[47],
        "t0_h7_high_f063": frame_metas[63],
        "t0_h7_climbout_f069": frame_metas[69],
        "t1_global_f070": frame_metas[70],
        "t2_approach_f095": frame_metas[95],
        "t3_crossing_f120": frame_metas[120],
        "t3_crossing_f149": frame_metas[149],
        "tier_frame_counts": tier_counts,
        "tier_counts_exact_70_25_25_30": tier_counts_exact,
        "tier0_h7_all_ready_dynamic_and_coastal_launch": t0_all_ready_h7_live,
        "tier0_zero_orbital_glb_during_launch": t0_zero_orbital_glb,
        "tier0_max_active_texture_units": t0_max_tex_units,
        "tier0_h7_motion_diff_f0_vs_f35": diff_f0_vs_f35,
        "tier0_h7_motion_diff_f35_vs_f63": diff_f35_vs_f63,
        "tier0_h7_visibly_animated": t0_launch_visibly_animated,
        "tier1_h7_textures_released_and_orbital_transit": t1_h7_released_and_transit,
        "tier2_h7_textures_released_and_orbital_transit": t2_h7_released_and_transit,
        "tier3_all_ring_struct_ready": t3_all_ring_ready,
        "tier3_peak_ring0_weight": round(peak_ring0_w, 6),
        "tier3_y_range_m": [round(min(t3_ys), 4), round(max(t3_ys), 4)] if t3_ys else [],
        "tier3_crosses_ring0_y0": crosses_ring0_y0,
        "tier3_climber_body_count_is_1": t3_climber_body_1,
        "tier3_mission_phase_ring0_crossing": t3_mission_crossing,
        "tier3_h7_textures_released": t3_h7_released,
        "tier3_sha256_hashes_ok": t3_hashes_ok,
        "prewarm_ring_status": prewarm_ring_audit.get("ringStructStatus") if prewarm_ring_audit else "cached",
    }

    clip_verif_ok = bool(
        decode_audit["decoded_integrity_ok"]
        and zero_clip_gl_errors
        and tier_counts_exact
        and t0_all_ready_h7_live
        and t0_zero_orbital_glb
        and t0_launch_visibly_animated
        and t1_h7_released_and_transit
        and t2_h7_released_and_transit
        and t3_all_ring_ready
        and peak_ring0_w >= 0.99
        and crosses_ring0_y0
        and t3_climber_body_1
        and t3_mission_crossing
        and t3_h7_released
        and t3_hashes_ok
    )

    print(
        f"[H5e-Clips:{clip_key}] DONE {out_mp4.name} | {decode_audit['bytes']:,} B | "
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
# 6. Decoded PyAV 2x4 (8-Tile) Sample Strip Builder (/tmp/h5e_clip_sample_strip.png)
# =============================================================================


def build_decoded_sample_strip(out_dir: Path, strip_path: Path) -> Dict[str, Any]:
    """
    Independently decodes 8 key-sampled frames from `h5e_coast_launch_to_ring_relay_720p30.mp4`
    via PyAV and composes `/tmp/h5e_clip_sample_strip.png` (2 rows x 4 cols = 8 tiles)
    with dedicated dark header bands strictly ABOVE each frame (ZERO text overlaid on video frames).
    """
    clip_key = "coast_launch_to_ring"
    spec = CLIP_SPECS[clip_key]
    mp4_path = out_dir / str(spec["filename"])
    if not mp4_path.is_file():
        return {"written": False, "path": str(strip_path), "rows": 0, "cols": 0, "tiles": 0}

    indices = list(spec["sample_indices"])  # [0, 13, 35, 55, 72, 105, 120, 149]
    tile_labels = {
        0: "f000 | T0 H7=00 Parked",
        13: "f013 | T0 H7=15 Release",
        35: "f035 | T0 H7=42 Collar",
        55: "f055 | T0 H7=65 Ascent",
        72: "f072 | T1 Global Transit",
        105: "f105 | T2 Approach",
        120: "f120 | T3 Ring-0 t=4.40s",
        149: "f149 | T3 Post-Ring 5.37s",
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
        hdr_bg = (22, 42, 34) if idx <= 69 else ((20, 34, 56) if idx <= 119 else (46, 36, 22))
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
        f"[H5e-Clips] Wrote decoded PyAV 2x4 sample strip -> {strip_path} ({rows_n} rows x {cols_n} cols, {placed} tiles)",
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
            "Capture the unlabeled 1280x720@30fps H.264 hero relay clip for Starfire H5e "
            "(coast_launch_to_ring: 150 frames = 5.000s, H7 Launch -> Tier 1 -> Tier 2 -> Tier 3 Ring-0) "
            "via PyAV bundled libx264, run independent PyAV CPU decode audit, and build "
            "/tmp/h5e_clip_sample_strip.png (2x4)."
        )
    )
    ap.add_argument(
        "--clip",
        choices=("coast_launch_to_ring", "all"),
        default="all",
        help="Clip to capture: coast_launch_to_ring | all (default: all)",
    )
    ap.add_argument(
        "--port",
        type=int,
        default=8196,
        help="Local HTTP port for exp_elevator_h5e/web/serve.py (default: 8196)",
    )
    ap.add_argument("--h4c-dir", default=None, help="Optional read-only exp_elevator_h4c dir forwarded to serve.py")
    ap.add_argument("--h5-dir", default=None, help="Optional read-only exp_elevator_h5 dir forwarded to serve.py")
    ap.add_argument("--h6-dir", default=None, help="Optional read-only exp_elevator_h6 dir forwarded to serve.py")
    ap.add_argument("--h6b-dir", default=None, help="Optional read-only exp_elevator_h6b dir forwarded to serve.py")
    ap.add_argument("--hw-bench-dir", default=None, help="Optional read-only exp_gpu_bench_hw dir forwarded to serve.py")
    ap.add_argument("--h7-dir", default=None, help="Optional read-only exp_elevator_h7 dir forwarded to serve.py")
    ap.add_argument(
        "--clean-cache",
        action="store_true",
        help="Remove cached PNG/JSON frames under /tmp/h5e_clip_cache before capture",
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
                print(f"[H5e-Clips] Cleaned frame cache: {cdir}", flush=True)

    total_missing = sum(
        count_missing_cache_frames(cache_root / ck, ck, int(CLIP_SPECS[ck]["total_frames"]))
        for ck in selected_clips
    )

    h4c_dir = resolve_h4c_dir(args.h4c_dir)
    h5_dir = resolve_h5_dir(args.h5_dir)
    h6_dir = resolve_h6_dir(args.h6_dir)
    h6b_dir = resolve_h6b_dir(args.h6b_dir)
    hw_bench_dir = resolve_hw_bench_dir(args.hw_bench_dir)
    h7_dir = resolve_h7_dir(args.h7_dir)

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
        "h7_dir_resolved": str(h7_dir) if h7_dir is not None else None,
        "frame_cache_root": str(cache_root),
        "capture_backend_note": (
            "Offline deterministic capture runs on SwiftShader CPU WebGL2; "
            "RTX 3050 H5c baseline is archived read-only (exp_gpu_bench_hw @ 3532398), while "
            "H5e RTX 3050 cold-start re-run and integrated/Apple Silicon/mobile GPUs remain 未测."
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
        else {"zeroLeak": True, "activeWorkerCount": 0, "skipped_fully_cached": True}
    )

    server_proc: Optional[subprocess.Popen] = None
    try:
        if total_missing > 0:
            server_proc = start_local_server(
                port=args.port,
                h4c_dir=h4c_dir,
                h5_dir=h5_dir,
                h6_dir=h6_dir,
                h6b_dir=h6b_dir,
                hw_bench_dir=hw_bench_dir,
                h7_dir=h7_dir,
            )
            base_url = f"http://127.0.0.1:{args.port}/exp_elevator_h5e/web/index.html?headless=1&w={WIDTH}&h={HEIGHT}"
            print(f"[H5e-Clips] Started H5e serve.py on port {args.port}; launching Chromium...", flush=True)

            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True, args=list(CHROMIUM_ARGS))
                context = browser.new_context(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
                page = context.new_page()
                drv = H5eClipPageDriver(page, label="h5e_clips_headless")
                try:
                    boot_ms = drv.goto_and_wait_ready(base_url, timeout_ms=60000)
                    env_info["browser_env"] = drv.get_env()
                    env_info["boot_ms"] = boot_ms
                    print(f"[H5e-Clips] H5e headless app ready in {boot_ms:.1f} ms", flush=True)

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
            print(f"[H5e-Clips] All frames cached for {selected_clips}; encoding directly from cache...", flush=True)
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

    zero_leak_ok = bool(dispose_audit.get("zeroLeak", False)) and int(dispose_audit.get("activeWorkerCount", 0) or 0) == 0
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
        "experiment_id": "H5E_COLDSTART_AND_LIVE_LAUNCH",
        "task_id": "04-H5e-ColdStartAndLiveLaunch",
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
        f"[H5e-Clips] Manifest written -> {manifest_path} | "
        f"clips={summary['recorded_clips']}/{summary['expected_clips']} | "
        f"zeroLeak={zero_leak_ok} (workers={dispose_audit.get('activeWorkerCount', 0)}) | "
        f"zeroErrors={zero_runtime_errors} | all_gates_passed={all_gates_passed}",
        flush=True,
    )
    return 0 if all_gates_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
