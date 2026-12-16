#!/usr/bin/env python3
"""
Starfire Experiment H5c (04-H5c-GpuBenchAndCoast) — Automated 4-Tier Coast-to-Ring
Evaluation, Stress-QA & Real-Device GPU Benchmark Suite Harness.

Pure Python 3.12 + Playwright + Pillow (zero numpy/scipy dependency).
Strictly works inside exp_elevator_h5c/ without modifying any upstream directories.

Supports:
  --phase checks : Runs all 6 functional, isolation, progressive-loading, 3-round reuse,
                   mid-crossing <-> coast round-trip, slow-net (900 ms) hold/abort/CE-H5C-1,
                   coast 404/SHA fallbacks, swappable H6b pack, forbidden 403, and interactive
                   HUD + H5b/H4d fallback link checks. Saves frames to deliverables/frames/
                   and caches check results in deliverables/_h5c_checks_cache.json.
  --phase bench  : Runs SOLO on CPU via the real ?bench=1&w=1280&h=720&benchFrames=6&syncRounds=2&syncFrames=5
                   URL entry, captures h5c_ui_hud_bench_done.png, exports
                   deliverables/h5c_gpu_bench_swiftshader.json, validates the
                   h5c_gpu_bench_report_v1 schema, runs disposeAndVerify(), merges
                   _h5c_checks_cache.json + bench results into deliverables/h5c_eval_report.json,
                   and cleans up _h5c_checks_cache.json.
  --phase all    : Runs checks then bench and writes deliverables/h5c_eval_report.json (default).
"""

from __future__ import annotations

import argparse
import base64
import importlib.metadata
import io
import json
import math
import platform
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageChops, ImageStat
from playwright.sync_api import Page, Playwright, sync_playwright

ROOT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[2]
DELIVERABLES_DIR = ROOT_DIR / "deliverables"
FRAMES_DIR = DELIVERABLES_DIR / "frames"
CHECKS_CACHE_PATH = DELIVERABLES_DIR / "_h5c_checks_cache.json"
BENCH_JSON_PATH = DELIVERABLES_DIR / "h5c_gpu_bench_swiftshader.json"
EVAL_REPORT_PATH = DELIVERABLES_DIR / "h5c_eval_report.json"
SPEC_PATH = ROOT_DIR / "h5c_gpu_coast_spec.json"
SERVE_SCRIPT = ROOT_DIR / "web" / "serve.py"

CHROMIUM_ARGS = [
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-webgl",
    "--enable-unsafe-swiftshader",
    "--ignore-gpu-blocklist",
    "--no-sandbox",
    "--disable-dev-shm-usage",
]

# Expected exact progressive byte budgets from h5c_gpu_coast_spec.json
EXPECTED_TIER1_BOOT_BYTES = 141356
EXPECTED_COAST_SHOT1_BYTES = 1683140
EXPECTED_COAST_SHOT2_BYTES = 1627766
EXPECTED_COAST_BOTH_BYTES = EXPECTED_COAST_SHOT1_BYTES + EXPECTED_COAST_SHOT2_BYTES
EXPECTED_TIER2_BYTES = 4738477
EXPECTED_TIER3_BYTES = 3117820
EXPECTED_RING_STRUCT_BYTES = 322516
EXPECTED_TOTAL_ALL_BYTES = (
    EXPECTED_TIER1_BOOT_BYTES
    + EXPECTED_COAST_BOTH_BYTES
    + EXPECTED_TIER2_BYTES
    + EXPECTED_TIER3_BYTES
    + EXPECTED_RING_STRUCT_BYTES
)

H6_SHOT1_REL = "exchange/elevator_h6_v1/media/frames/h6_shot1_final_unmarked_720p.png"
H6_SHOT2_REL = "exchange/elevator_h6_v1/media/frames/h6_shot2_final_unmarked_720p.png"
H6_SHOT1_SHA256 = "659b0c4e838efb629a7cbc3499a337697e455152fe4f37896daecabea6f00298"
H6_SHOT2_SHA256 = "b0d9853786255fbd07855b77b5a5a7c50efe30fdb072da1366bcb21167813e78"


# =============================================================================
# 1. Upstream Auto-Discovery, JSON Sanitization & Pure-Pillow Image Helpers
# =============================================================================


def _resolve_optional_dir(
    cli_val: Optional[str], dir_name: str, ref_folder: str
) -> Optional[Path]:
    if cli_val is not None:
        if not cli_val.strip():
            return None
        cand = Path(cli_val).expanduser().resolve()
        return cand if cand.is_dir() else None
    in_repo = (REPO_ROOT / dir_name).resolve()
    if in_repo.is_dir():
        return in_repo
    upstream_ref = (REPO_ROOT.parent / "upstream_refs" / ref_folder / dir_name).resolve()
    if upstream_ref.is_dir():
        return upstream_ref
    return None


def resolve_h4c_dir(cli_h4c_dir: Optional[str]) -> Optional[Path]:
    return _resolve_optional_dir(cli_h4c_dir, "exp_elevator_h4c", "h4c_c73b071")


def resolve_h5_dir(cli_h5_dir: Optional[str]) -> Optional[Path]:
    return _resolve_optional_dir(cli_h5_dir, "exp_elevator_h5", "h5_f2287c4")


def resolve_h6_dir(cli_h6_dir: Optional[str]) -> Optional[Path]:
    return _resolve_optional_dir(cli_h6_dir, "exp_elevator_h6", "h6_630eb63")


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


def decode_data_url_to_rgb(data_url: str) -> Image.Image:
    prefix = "base64,"
    idx = data_url.find(prefix)
    if idx < 0:
        raise ValueError("Invalid canvas data URL (missing base64 payload)")
    raw = base64.b64decode(data_url[idx + len(prefix) :])
    with Image.open(io.BytesIO(raw)) as im:
        return im.convert("RGB")


def save_rgb_png(img: Image.Image, path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, format="PNG")
    return str(path)


def save_rgb_jpeg(img: Image.Image, path: Path, quality: int = 90) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(path, format="JPEG", quality=quality, subsampling=0, optimize=True)
    return str(path)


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


def image_mean_luma(img: Image.Image) -> float:
    return float(ImageStat.Stat(img.convert("L")).mean[0])


def compact_ring_weights(per_ring_table: Sequence[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for r in per_ring_table:
        out[str(r["id"])] = {
            "effectiveWeight": round(float(r.get("effectiveWeight", 0.0)), 4),
            "diamFracH": round(float(r.get("diamFracH", 0.0)), 4),
            "isHealthyRing": bool(r.get("isHealthyRing", True)),
        }
    return out


# =============================================================================
# 2. Local Multi-Mount Static Server & Playwright H5cPageDriver
# =============================================================================


def start_local_server(
    port: int,
    h4c_dir: Optional[Path] = None,
    h5_dir: Optional[Path] = None,
    h6_dir: Optional[Path] = None,
) -> subprocess.Popen:
    cmd = [sys.executable, str(SERVE_SCRIPT), "--host", "127.0.0.1", "--port", str(port)]
    if h4c_dir is not None:
        cmd.extend(["--h4c-dir", str(h4c_dir)])
    if h5_dir is not None:
        cmd.extend(["--h5-dir", str(h5_dir)])
    if h6_dir is not None:
        cmd.extend(["--h6-dir", str(h6_dir)])
    proc = subprocess.Popen(
        cmd, cwd=str(ROOT_DIR), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    probe_url = f"http://127.0.0.1:{port}/exp_elevator_h5c/h5c_gpu_coast_spec.json"
    deadline = time.perf_counter() + 15.0
    last_err: Optional[Exception] = None
    while time.perf_counter() < deadline:
        if proc.poll() is not None:
            out, err = proc.communicate(timeout=2)
            raise RuntimeError(f"serve.py exited early (rc={proc.returncode}): {out}\n{err}")
        try:
            with urllib.request.urlopen(probe_url, timeout=1.0) as resp:
                if resp.status == 200:
                    return proc
        except Exception as exc:
            last_err = exc
            time.sleep(0.1)
    proc.terminate()
    raise RuntimeError(f"Timed out waiting for serve.py on port {port}: {last_err}")


def check_http_status(url: str) -> Dict[str, Any]:
    try:
        with urllib.request.urlopen(url, timeout=4.0) as resp:
            return {"url": url, "status": resp.status, "ok": 200 <= resp.status < 300}
    except urllib.error.HTTPError as exc:
        return {"url": url, "status": exc.code, "ok": False}
    except Exception as exc:
        return {"url": url, "status": -1, "error": str(exc), "ok": False}


def check_forbidden_fault_map_403(port: int) -> Dict[str, Any]:
    url = f"http://127.0.0.1:{port}/exp_elevator_h4c/assets/baked/coupling_ring_fail_climber_shadow_1024.png"
    res = check_http_status(url)
    return {"url": url, "status": res["status"], "blocked_403": res["status"] == 403}


class H5cPageDriver:
    def __init__(self, page: Page, label: str = "h5c_headless") -> None:
        self.page = page
        self.label = label
        self.console_errors: List[str] = []
        self.console_warnings: List[str] = []
        self.page_errors: List[str] = []
        self.failed_requests: List[str] = []
        self.http_errors: List[str] = []
        self.expected_404_events: List[str] = []
        self.asset_requests: List[Dict[str, Any]] = []
        self.gl_errors: List[Dict[str, Any]] = []
        self.allow_missing_coast_404: bool = False
        self.allow_missing_ring_404: bool = False

        page.on("console", self._on_console)
        page.on("pageerror", self._on_pageerror)
        page.on("requestfailed", self._on_requestfailed)
        page.on("response", self._on_response)

    def _on_console(self, msg: Any) -> None:
        txt = msg.text
        if msg.type == "error":
            if self.allow_missing_coast_404 and ("__missing_coast_plate_test__" in txt or "404" in txt):
                self.expected_404_events.append(f"console: {txt}")
                return
            if self.allow_missing_ring_404 and ("__missing_ring_struct_test__" in txt or "404" in txt):
                self.expected_404_events.append(f"console: {txt}")
                return
            self.console_errors.append(txt)
        elif msg.type == "warning":
            self.console_warnings.append(txt)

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
                "delay_header": resp.headers.get("x-h5c-simulated-delay-ms"),
            })
        if resp.status >= 400:
            if (
                self.allow_missing_coast_404
                and "__missing_coast_plate_test__.png" in url
                and resp.status == 404
            ):
                self.expected_404_events.append(f"HTTP {resp.status} {url}")
                return
            if (
                self.allow_missing_ring_404
                and "__missing_ring_struct_test__.png" in url
                and resp.status == 404
            ):
                self.expected_404_events.append(f"HTTP {resp.status} {url}")
                return
            self.http_errors.append(f"HTTP {resp.status} {url}")

    def goto_and_wait_ready(self, url: str, timeout_ms: int = 45000) -> float:
        t0 = time.perf_counter()
        self.page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        self.page.wait_for_function(
            "() => Boolean((window.__ELEVATOR_H5C__ && window.__ELEVATOR_H5C__.ready) || window.__h5cElevatorBootError)",
            timeout=timeout_ms,
        )
        boot_err = self.page.evaluate("() => window.__h5cElevatorBootError || null")
        if boot_err:
            raise RuntimeError(f"H5c app boot error ({self.label}): {boot_err}")
        return round((time.perf_counter() - t0) * 1000.0, 2)

    def navigate_to_tier(self, tier: str, opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate(
            "async ([t, o]) => await window.__ELEVATOR_H5C__.navigateToTier(t, o)",
            [tier, opts or {}],
        )

    def start_navigate_nonblocking(self, key: str, tier: str, opts: Optional[Dict[str, Any]] = None) -> None:
        self.page.evaluate(
            """([k, t, o]) => {
                window.__h5cPendingNavs = window.__h5cPendingNavs || {};
                window.__h5cPendingNavs[k] = window.__ELEVATOR_H5C__.navigateToTier(t, o);
            }""",
            [key, tier, opts or {}],
        )

    def await_nonblocking_nav(self, key: str) -> Dict[str, Any]:
        return self.page.evaluate(
            """async (k) => {
                const p = window.__h5cPendingNavs && window.__h5cPendingNavs[k];
                if (!p) return null;
                return await p;
            }""",
            key,
        )

    def set_state(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        return self.page.evaluate(
            "async (p) => await window.__ELEVATOR_H5C__.setH5cState(p)",
            patch,
        )

    def set_coast_asset_pack(self, pack: Dict[str, Any], opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate(
            "async ([pk, o]) => await window.__ELEVATOR_H5C__.setCoastAssetPack(pk, o)",
            [pack, opts or {}],
        )

    def render_now(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5C__.renderNow()")

    def wait_for_ring_ready(self, timeout_ms: int = 15000) -> Dict[str, Any]:
        return self.page.evaluate(
            "async (ms) => await window.__ELEVATOR_H5C__.waitForRingStructReady(ms)",
            timeout_ms,
        )

    def get_telemetry(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5C__.getH5cTelemetry()")

    def get_loading_report(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5C__.getLoadingReport()")

    def get_gpu_handles(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5C__.getGpuHandleStats()")

    def get_ring_audit(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5C__.player.getRingStructAudit()")

    def project_global_anchor(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5C__.projectGlobalAnchorToScreen()")

    def click_global_anchor(self, opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate(
            "async (o) => await window.__ELEVATOR_H5C__.clickGlobalAnchor(o)",
            opts or {},
        )

    def play_transport(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5C__.playTransport()")

    def pause_transport(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5C__.pauseTransport()")

    def get_live_climber_body_count(self) -> Dict[str, int]:
        return self.page.evaluate(
            """() => {
                const p = window.__ELEVATOR_H5C__.player;
                const curInst = Array.isArray(p._currentInstances) ? p._currentInstances : [];
                const evalClimber = (p._currentEval && Array.isArray(p._currentEval.climberInstances))
                    ? p._currentEval.climberInstances : [];
                return {
                    inCurrentInstances: curInst.filter((x) => x && x.prototype === 'climber_body').length,
                    inEvalClimberInstances: evalClimber.filter((x) => x && x.prototype === 'climber_body').length,
                    totalCurrentInstances: curInst.length,
                };
            }"""
        )

    def get_env(self) -> Dict[str, Any]:
        return self.page.evaluate(
            "() => window.H5cGpuBench.classifyBackend(window.__ELEVATOR_H5C__.player.gl, window.__ELEVATOR_H5C__.player.canvas)"
        )

    def capture_canvas_rgb(self, filename: Optional[str] = None) -> Image.Image:
        data_url = self.page.evaluate("() => window.__ELEVATOR_H5C__.getDataUrl()")
        img = decode_data_url_to_rgb(data_url)
        if filename:
            out_path = FRAMES_DIR / filename
            if out_path.suffix.lower() in (".jpg", ".jpeg"):
                save_rgb_jpeg(img, out_path, quality=90)
            else:
                save_rgb_png(img, out_path)
        return img

    def check_gl_error(self, label: str) -> int:
        err = int(
            self.page.evaluate(
                "() => window.__ELEVATOR_H5C__ && window.__ELEVATOR_H5C__.player && window.__ELEVATOR_H5C__.player.gl ? window.__ELEVATOR_H5C__.player.gl.getError() : 0"
            )
        )
        if err != 0:
            self.gl_errors.append({"label": label, "gl_error": err})
        return err

    def dispose_and_verify(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5C__.disposeAndVerify()")

    def error_summary(self) -> Dict[str, Any]:
        return {
            "console_errors": list(self.console_errors),
            "page_errors": list(self.page_errors),
            "failed_requests": list(self.failed_requests),
            "http_errors": list(self.http_errors),
            "gl_errors": list(self.gl_errors),
            "expected_404_events": list(self.expected_404_events),
            "zero_unexpected_errors": (
                len(self.console_errors) == 0
                and len(self.page_errors) == 0
                and len(self.failed_requests) == 0
                and len(self.http_errors) == 0
                and len(self.gl_errors) == 0
            ),
        }


def collect_environment_info(drv: H5cPageDriver, cold_load_ms: float) -> Dict[str, Any]:
    env_gl = drv.get_env()
    try:
        pw_ver = importlib.metadata.version("playwright")
    except Exception:
        pw_ver = "unknown"
    try:
        pil_ver = importlib.metadata.version("pillow")
    except Exception:
        pil_ver = "unknown"
    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "playwright_version": pw_ver,
        "pillow_version": pil_ver,
        "user_agent": env_gl.get("userAgent"),
        "webgl_renderer": env_gl.get("effectiveRenderer"),
        "webgl_vendor": env_gl.get("effectiveVendor"),
        "webgl_version": env_gl.get("webglVersion"),
        "backend_class": env_gl.get("backendClass"),
        "real_hardware_gpu_tested": bool(env_gl.get("hardwareGpuMeasured")),
        "timer_query_supported": bool(env_gl.get("timerQuerySupported")),
        "cold_boot_stage1_ms": cold_load_ms,
    }


# =============================================================================
# 3. Phase 1 (`--phase checks`): 6 Comprehensive Functional & Stress Checks
# =============================================================================


def run_checks(
    pw: Playwright,
    h5c_base_url: str,
    port: int,
    h4c_dir: Optional[Path],
    h5_dir: Optional[Path],
    h6_dir: Optional[Path],
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    saved_frames: List[str] = []
    gates: Dict[str, bool] = {}
    dispose_records: Dict[str, Any] = {}
    error_records: Dict[str, Any] = {}

    if h6_dir is None:
        raise RuntimeError("H6 directory could not be resolved; pass --h6-dir or verify ../upstream_refs/h6_630eb63/exp_elevator_h6")

    h6_shot1_path = h6_dir / H6_SHOT1_REL
    h6_shot2_path = h6_dir / H6_SHOT2_REL
    if not h6_shot1_path.is_file() or not h6_shot2_path.is_file():
        raise RuntimeError(f"Missing read-only H6 unmarked coast PNGs: {h6_shot1_path} / {h6_shot2_path}")

    with Image.open(h6_shot1_path) as im1:
        h6_ref_shot1 = im1.convert("RGB")
    with Image.open(h6_shot2_path) as im2:
        h6_ref_shot2 = im2.convert("RGB")

    fault_map_403 = check_forbidden_fault_map_403(port)

    browser = pw.chromium.launch(headless=True, args=CHROMIUM_ARGS)
    try:
        # ---------------------------------------------------------------------
        # 1. Cold Tier 1 Boot + Clickable Anchor Jump (T1 -> T0) + Zero Orbital GLB Isolation
        # ---------------------------------------------------------------------
        print("[H5c-Checks] (1/6) Cold Tier 1 boot + clickable anchor jump (T1->T0) + zero orbital GLB isolation...", flush=True)
        ctx_main = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p_main = ctx_main.new_page()
        drv = H5cPageDriver(p_main, label="checks_main_4tier")

        boot_url = (
            f"{h5c_base_url}?headless=1&w=1280&h=720"
            "&tier=tier1_global&tier1U=0.0&display=display_enhanced&ringMode=RingAuto"
        )
        cold_ms = drv.goto_and_wait_ready(boot_url)
        env_info = collect_environment_info(drv, cold_ms)

        tel_boot = drv.get_telemetry()
        rep_boot = drv.get_loading_report()
        glb_reqs_boot = [r for r in drv.asset_requests if r["path"].endswith(".glb")]
        h6_reqs_boot = [r for r in drv.asset_requests if "/exp_elevator_h6/" in r["path"]]
        h4c_reqs_boot = [r for r in drv.asset_requests if "coupling_ring_struct_b_1024.png" in r["path"]]

        anchor_proj = drv.project_global_anchor()
        drv.capture_canvas_rgb("h5c_t1_global_anchor.png")
        saved_frames.append(str(FRAMES_DIR / "h5c_t1_global_anchor.png"))

        boot_ok = (
            rep_boot["initialBootDownloadBytes"] == EXPECTED_TIER1_BOOT_BYTES
            and len(glb_reqs_boot) == 0
            and len(h6_reqs_boot) == 0
            and len(h4c_reqs_boot) == 0
            and rep_boot["gpuHandles"]["livePrototypes"] == 0
            and tel_boot["drawCalls"] == 1
            and anchor_proj["visible"] is True
            and abs(float(anchor_proj["xPx"]) - 640.0) <= 3.0
            and abs(float(anchor_proj["yPx"]) - 508.8) <= 5.0
        )

        # Jump to Tier 0 Shot 1 via clickGlobalAnchor()
        click_res = drv.click_global_anchor()
        tel_t0_s1 = drv.get_telemetry()
        rep_t0_s1 = drv.get_loading_report()
        glb_reqs_t0_s1 = [r for r in drv.asset_requests if r["path"].endswith(".glb")]
        img_t0_s1 = drv.capture_canvas_rgb(None)
        diff_t0_s1 = compute_image_diff(h6_ref_shot1, img_t0_s1)
        save_rgb_jpeg(img_t0_s1, FRAMES_DIR / "h5c_t0_coast_shot1.jpg", quality=90)
        saved_frames.append(str(FRAMES_DIR / "h5c_t0_coast_shot1.jpg"))

        t0_s1_ok = (
            click_res.get("hit") is True
            and (click_res.get("navigation") or {}).get("switched") is True
            and tel_t0_s1["activeTier"] == "tier0_coast"
            and tel_t0_s1["coastShot"] == "coast_establishing"
            and tel_t0_s1["coastStatus"] == "ready"
            and rep_t0_s1["coastDownloadBytes"] == EXPECTED_COAST_SHOT1_BYTES
            and rep_t0_s1["orbitalGlbDownloadBytes"] == 0
            and len(glb_reqs_t0_s1) == 0
            and rep_t0_s1["gpuHandles"]["livePrototypes"] == 0
            and tel_t0_s1["ringStructLoaded"] is False
            and diff_t0_s1["mae"] <= 1.5
        )

        # Switch to Tier 0 Shot 2 (coast_waterline_upward)
        tel_t0_s2 = drv.set_state({"activeTier": "tier0_coast", "coastShot": "coast_waterline_upward"})
        rep_t0_s2 = drv.get_loading_report()
        glb_reqs_t0_s2 = [r for r in drv.asset_requests if r["path"].endswith(".glb")]
        img_t0_s2 = drv.capture_canvas_rgb(None)
        diff_t0_s2 = compute_image_diff(h6_ref_shot2, img_t0_s2)
        save_rgb_jpeg(img_t0_s2, FRAMES_DIR / "h5c_t0_coast_shot2.jpg", quality=90)
        saved_frames.append(str(FRAMES_DIR / "h5c_t0_coast_shot2.jpg"))

        shot2_delta = rep_t0_s2["coastDownloadBytes"] - rep_t0_s1["coastDownloadBytes"]
        t0_s2_ok = (
            tel_t0_s2["activeTier"] == "tier0_coast"
            and tel_t0_s2["coastShot"] == "coast_waterline_upward"
            and tel_t0_s2["coastStatus"] == "ready"
            and shot2_delta == EXPECTED_COAST_SHOT2_BYTES
            and rep_t0_s2["coastDownloadBytes"] == EXPECTED_COAST_BOTH_BYTES
            and rep_t0_s2["orbitalGlbDownloadBytes"] == 0
            and len(glb_reqs_t0_s2) == 0
            and rep_t0_s2["gpuHandles"]["livePrototypes"] == 0
            and tel_t0_s2["ringStructLoaded"] is False
            and diff_t0_s2["mae"] <= 1.5
        )

        check1_pass = boot_ok and t0_s1_ok and t0_s2_ok
        gates["cold_boot_anchor_jump_and_zero_glb_isolation"] = check1_pass
        print(
            f"  -> boot={rep_boot['initialBootDownloadBytes']}B anchor=({anchor_proj['xPx']},{anchor_proj['yPx']}) "
            f"| S1={rep_t0_s1['coastDownloadBytes']}B MAE={diff_t0_s1['mae']:.3f} glb={rep_t0_s1['orbitalGlbDownloadBytes']} "
            f"| S2=+{shot2_delta}B MAE={diff_t0_s2['mae']:.3f} glb={rep_t0_s2['orbitalGlbDownloadBytes']} pass={check1_pass}",
            flush=True,
        )

        # ---------------------------------------------------------------------
        # 2. Full 4-Tier Progressive Loading + 3-Round All-4-Tier Reuse
        # ---------------------------------------------------------------------
        print("[H5c-Checks] (2/6) Full 4-tier progressive loading + 3-round all-4-tier reuse...", flush=True)

        # Tier 2 Approach (key_1800m)
        drv.set_state({"tier2Preset": "key_1800m"})
        nav_t2 = drv.navigate_to_tier("tier2_approach")
        tel_t2 = drv.get_telemetry()
        rep_t2 = drv.get_loading_report()
        drv.capture_canvas_rgb("h5c_t2_approach_1800m.png")
        saved_frames.append(str(FRAMES_DIR / "h5c_t2_approach_1800m.png"))

        # Tier 3 Local Overview (tLocal=1.0 -> 0 B H4c ring tex)
        drv.set_state({"tLocal": 1.0, "camera": "cam_scale_tracking_10s", "ringStructMode": "RingAuto"})
        nav_t3 = drv.navigate_to_tier("tier3_local")
        tel_t3_ov = drv.get_telemetry()
        rep_t3_ov = drv.get_loading_report()
        h4c_reqs_t3_ov = [r for r in drv.asset_requests if "coupling_ring_struct_b_1024.png" in r["path"]]

        # Tier 3 Crossing (tLocal=4.8 -> lazy H4c ring tex, ring0_w == 1.0)
        drv.set_state({"tLocal": 4.8, "ringStructMode": "RingAuto"})
        aud_t48 = drv.wait_for_ring_ready(15000)
        tel_t48 = drv.render_now()
        rep_t48 = drv.get_loading_report()
        w_t48 = compact_ring_weights(aud_t48["perRingTable"])
        ring0_w_t48 = (w_t48.get("ring_0") or {}).get("effectiveWeight", 0.0)
        drv.capture_canvas_rgb("h5c_t3_cross_t48.png")
        saved_frames.append(str(FRAMES_DIR / "h5c_t3_cross_t48.png"))

        # Tier 3 Docked Hold (tLocal=9.6)
        drv.set_state({"tLocal": 9.6, "ringStructMode": "RingAuto"})
        drv.wait_for_ring_ready(15000)
        tel_t96 = drv.render_now()
        rep_t96 = drv.get_loading_report()
        drv.capture_canvas_rgb("h5c_t3_dock_t96.png")
        saved_frames.append(str(FRAMES_DIR / "h5c_t3_dock_t96.png"))

        # Baseline handles & GPU bytes once all 4 tiers + both coast shots + ring tex are resident
        baseline_handles = rep_t96["gpuHandles"]["totalHandles"]
        baseline_gpu_bytes = rep_t96["gpuHandles"]["totalGpuBytes"]
        baseline_dl_bytes = rep_t96["totalDownloadBytes"]
        peak_handles = baseline_handles
        peak_gpu_bytes = baseline_gpu_bytes

        # 3 full rounds: T0(shot1) -> T0(shot2) -> T1 -> T2 -> T3 -> T0(shot1)
        round_records: List[Dict[str, Any]] = []
        all_reused = True
        zero_extra_dl = True
        cycle_steps = [
            ("tier0_coast", {"coastShot": "coast_establishing"}),
            ("tier0_coast", {"coastShot": "coast_waterline_upward"}),
            ("tier1_global", {}),
            ("tier2_approach", {}),
            ("tier3_local", {}),
            ("tier0_coast", {"coastShot": "coast_establishing"}),
        ]

        for rnd in range(1, 4):
            step_rows = []
            for target_tier, nav_opts in cycle_steps:
                nr = drv.navigate_to_tier(target_tier, nav_opts)
                gh = drv.get_gpu_handles()
                rep = drv.get_loading_report()
                peak_handles = max(peak_handles, gh["totalHandles"])
                peak_gpu_bytes = max(peak_gpu_bytes, gh["totalGpuBytes"])
                if not nr.get("reused", False):
                    all_reused = False
                if nr.get("downloadDeltaBytes", 0) != 0 or rep["totalDownloadBytes"] != baseline_dl_bytes:
                    zero_extra_dl = False
                step_rows.append({
                    "target": target_tier,
                    "coastShot": nav_opts.get("coastShot"),
                    "reused": nr.get("reused"),
                    "downloadDeltaBytes": nr.get("downloadDeltaBytes"),
                    "gpuHandles": gh["totalHandles"],
                    "gpuBytes": gh["totalGpuBytes"],
                })
            round_records.append({"round": rnd, "steps": step_rows})

        post_3rnd_gh = drv.get_gpu_handles()
        post_3rnd_rep = drv.get_loading_report()
        handles_stable_3rnd = (
            peak_handles == baseline_handles
            and post_3rnd_gh["totalHandles"] == baseline_handles
            and peak_gpu_bytes == baseline_gpu_bytes
            and post_3rnd_gh["totalGpuBytes"] == baseline_gpu_bytes
            and post_3rnd_rep["totalDownloadBytes"] == baseline_dl_bytes
        )

        check2_pass = (
            nav_t2["downloadDeltaBytes"] == EXPECTED_TIER2_BYTES
            and rep_t2["gpuHandles"]["livePrototypes"] == 4
            and tel_t2["ringStructLoaded"] is False
            and nav_t3["downloadDeltaBytes"] == EXPECTED_TIER3_BYTES
            and rep_t3_ov["gpuHandles"]["livePrototypes"] == 7
            and tel_t3_ov["ringStructLoaded"] is False
            and tel_t3_ov["ringStructDownloadBytes"] == 0
            and len(h4c_reqs_t3_ov) == 0
            and aud_t48["ringStructLoaded"] is True
            and aud_t48["ringStructDownloadBytes"] == EXPECTED_RING_STRUCT_BYTES
            and ring0_w_t48 >= 0.99
            and abs(float(tel_t96["y"]) - 28.0) < 1e-4
            and abs(float(tel_t96.get("brakeGapM") or 0.0)) < 1e-6
            and tel_t96["phase"] == "arrived_hold"
            and baseline_dl_bytes == EXPECTED_TOTAL_ALL_BYTES
            and all_reused
            and zero_extra_dl
            and handles_stable_3rnd
        )
        gates["progressive_4tier_loading_and_3round_reuse"] = check2_pass
        print(
            f"  -> T2=+{nav_t2['downloadDeltaBytes']}B(4p) T3=+{nav_t3['downloadDeltaBytes']}B(7p,ring=False) "
            f"Ring=+{aud_t48['ringStructDownloadBytes']}B(r0w={ring0_w_t48}) Dock(y={tel_t96['y']},phase={tel_t96['phase']}) "
            f"| 3rnd reuse={all_reused} handles={peak_handles}/{baseline_handles} pass={check2_pass}",
            flush=True,
        )

        # ---------------------------------------------------------------------
        # 3. Mid-Crossing (Tier 3 t=4.60 s) <-> Tier 0 Coast Bidirectional Round-Trip
        # ---------------------------------------------------------------------
        print("[H5c-Checks] (3/6) Mid-crossing (t=4.60s) <-> Tier 0 Coast round-trip (paused + live clock)...", flush=True)
        drv.set_state({
            "activeTier": "tier3_local",
            "tLocal": 4.6,
            "camera": "cam_scale_tracking_10s",
            "ringStructMode": "RingAuto",
            "transportPlaying": False,
        })
        drv.wait_for_ring_ready(15000)
        tel_mc_before = drv.render_now()
        img_mc_before = drv.capture_canvas_rgb("h5c_midcross_before.png")
        saved_frames.append(str(FRAMES_DIR / "h5c_midcross_before.png"))

        # Jump paused to Tier 0 Coast (coast_establishing)
        drv.navigate_to_tier("tier0_coast", {"coastShot": "coast_establishing"})
        tel_mc_coast = drv.get_telemetry()

        # Return to Tier 3 Local
        drv.navigate_to_tier("tier3_local")
        drv.wait_for_ring_ready(15000)
        tel_mc_after = drv.render_now()
        img_mc_after = drv.capture_canvas_rgb("h5c_midcross_after.png")
        saved_frames.append(str(FRAMES_DIR / "h5c_midcross_after.png"))
        mc_diff = compute_image_diff(img_mc_before, img_mc_after)
        climber_paused = drv.get_live_climber_body_count()

        # Live transport clock during Tier 0 Coast visit (420 ms)
        drv.set_state({"activeTier": "tier3_local", "tLocal": 4.6, "transportPlaying": False})
        drv.play_transport()
        drv.navigate_to_tier("tier0_coast", {"coastShot": "coast_establishing"})
        p_main.wait_for_timeout(420)
        tel_live_coast = drv.get_telemetry()
        drv.navigate_to_tier("tier3_local")
        drv.pause_transport()
        tel_live_t3 = drv.render_now()
        climber_live = drv.get_live_climber_body_count()

        check3_pass = (
            tel_mc_coast["activeTier"] == "tier0_coast"
            and tel_mc_coast["facilityId"] == "sf_orbital_elevator_eq01"
            and tel_mc_coast["transportTaskId"] == "trip_h4b_seg0_to_seg1_local56m"
            and abs(float(tel_mc_coast["t"]) - 4.6) < 1e-4
            and abs(float(tel_mc_coast["y"]) - (-1.8065)) < 0.05
            and abs(float(tel_mc_coast["y"]) - float(tel_mc_before["y"])) < 1e-4
            and mc_diff["max_rgb_diff"] == 0
            and climber_paused["inCurrentInstances"] == 1
            and climber_paused["inEvalClimberInstances"] == 1
            and float(tel_live_coast["t"]) > 4.6
            and float(tel_live_t3["t"]) > 4.65
            and float(tel_live_t3["y"]) > -1.5
            and tel_live_t3["transportTaskId"] == "trip_h4b_seg0_to_seg1_local56m"
            and climber_live["inCurrentInstances"] == 1
            and climber_live["inEvalClimberInstances"] == 1
        )
        gates["mid_crossing_to_coast_roundtrip_and_live_clock"] = check3_pass
        print(
            f"  -> paused diff={mc_diff['max_rgb_diff']} y_coast={tel_mc_coast['y']:.4f} body={climber_paused['inCurrentInstances']} "
            f"| live t: 4.60 -> coast:{tel_live_coast['t']:.2f} -> T3:{tel_live_t3['t']:.2f} (y={tel_live_t3['y']:.2f}m) pass={check3_pass}",
            flush=True,
        )

        drv.check_gl_error("checks_main_pre_dispose")
        dispose_records["main_4tier"] = drv.dispose_and_verify()
        error_records["main_4tier"] = drv.error_summary()
        p_main.close()
        ctx_main.close()

        # ---------------------------------------------------------------------
        # 4. Slow-Net (900 ms) Hold-Previous-Frame (T1->T0 & T0->T3), Rapid Abort & CE-H5C-1
        # ---------------------------------------------------------------------
        print("[H5c-Checks] (4/6) Slow-Net 900ms hold (T1->T0 & T0->T3), rapid abort & CE-H5C-1...", flush=True)

        # 4a: T1 -> T0 slow-net hold
        ctx_4a = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p_4a = ctx_4a.new_page()
        drv_4a = H5cPageDriver(p_4a, label="slownet_t1_to_t0")
        url_t1_slow = f"{h5c_base_url}?headless=1&w=1280&h=720&tier=tier1_global&delay_ms=900"
        drv_4a.goto_and_wait_ready(url_t1_slow)
        img_4a_pre = drv_4a.capture_canvas_rgb(None)

        drv_4a.start_navigate_nonblocking("t0_slow", "tier0_coast")
        p_4a.wait_for_timeout(250)
        tel_4a_mid = drv_4a.get_telemetry()
        img_4a_hold = drv_4a.capture_canvas_rgb("h5c_slownet_t1_to_t0_hold.png")
        saved_frames.append(str(FRAMES_DIR / "h5c_slownet_t1_to_t0_hold.png"))
        diff_4a_hold = compute_image_diff(img_4a_pre, img_4a_hold)

        nav_4a_done = drv_4a.await_nonblocking_nav("t0_slow")
        tel_4a_landed = drv_4a.get_telemetry()
        img_4a_landed = drv_4a.capture_canvas_rgb(None)
        diff_4a_h6 = compute_image_diff(h6_ref_shot1, img_4a_landed)
        save_rgb_jpeg(img_4a_landed, FRAMES_DIR / "h5c_slownet_t1_to_t0_landed.jpg", quality=90)
        saved_frames.append(str(FRAMES_DIR / "h5c_slownet_t1_to_t0_landed.jpg"))

        pass_4a = (
            bool((tel_4a_mid.get("pendingLoadState") or {}).get("active")) is True
            and tel_4a_mid["activeTier"] == "tier1_global"
            and diff_4a_hold["max_rgb_diff"] == 0
            and nav_4a_done["switched"] is True
            and tel_4a_landed["activeTier"] == "tier0_coast"
            and diff_4a_h6["mae"] <= 1.5
        )
        drv_4a.check_gl_error("slownet_4a_pre_dispose")
        dispose_records["slownet_t1_to_t0"] = drv_4a.dispose_and_verify()
        error_records["slownet_t1_to_t0"] = drv_4a.error_summary()
        p_4a.close()
        ctx_4a.close()

        # 4b: T0 -> T3 slow-net hold (booted directly on Tier 0 so 0 orbital GLBs loaded!)
        ctx_4b = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p_4b = ctx_4b.new_page()
        drv_4b = H5cPageDriver(p_4b, label="slownet_t0_to_t3")
        url_t0_slow = (
            f"{h5c_base_url}?headless=1&w=1280&h=720"
            "&tier=tier0_coast&coastShot=coast_establishing&delay_ms=900"
        )
        drv_4b.goto_and_wait_ready(url_t0_slow)
        rep_4b_boot = drv_4b.get_loading_report()
        img_4b_pre = drv_4b.capture_canvas_rgb(None)

        drv_4b.start_navigate_nonblocking("t3_slow", "tier3_local")
        p_4b.wait_for_timeout(250)
        tel_4b_mid = drv_4b.get_telemetry()
        img_4b_hold = drv_4b.capture_canvas_rgb(None)
        diff_4b_hold = compute_image_diff(img_4b_pre, img_4b_hold)
        save_rgb_jpeg(img_4b_hold, FRAMES_DIR / "h5c_slownet_t0_to_t3_hold.jpg", quality=90)
        saved_frames.append(str(FRAMES_DIR / "h5c_slownet_t0_to_t3_hold.jpg"))

        nav_4b_done = drv_4b.await_nonblocking_nav("t3_slow")
        tel_4b_landed = drv_4b.get_telemetry()
        img_4b_landed = drv_4b.capture_canvas_rgb("h5c_slownet_t0_to_t3_landed.png")
        saved_frames.append(str(FRAMES_DIR / "h5c_slownet_t0_to_t3_landed.png"))
        luma_4b_landed = image_mean_luma(img_4b_landed)

        pass_4b = (
            rep_4b_boot["orbitalGlbDownloadBytes"] == 0
            and rep_4b_boot["gpuHandles"]["livePrototypes"] == 0
            and bool((tel_4b_mid.get("pendingLoadState") or {}).get("active")) is True
            and tel_4b_mid["activeTier"] == "tier0_coast"
            and diff_4b_hold["max_rgb_diff"] == 0
            and nav_4b_done["switched"] is True
            and tel_4b_landed["activeTier"] == "tier3_local"
            and luma_4b_landed > 15.0
        )
        drv_4b.check_gl_error("slownet_4b_pre_dispose")
        dispose_records["slownet_t0_to_t3"] = drv_4b.dispose_and_verify()
        error_records["slownet_t0_to_t3"] = drv_4b.error_summary()
        p_4b.close()
        ctx_4b.close()

        # 4c-1: Rapid back-and-forth abort (T1 -> slow T0 -> T1)
        ctx_4c1 = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p_4c1 = ctx_4c1.new_page()
        drv_4c1 = H5cPageDriver(p_4c1, label="rapid_abort_t1_t0_t1")
        drv_4c1.goto_and_wait_ready(url_t1_slow)
        img_4c1_ref = drv_4c1.capture_canvas_rgb(None)

        drv_4c1.start_navigate_nonblocking("t0_abort", "tier0_coast")
        p_4c1.wait_for_timeout(200)
        drv_4c1.navigate_to_tier("tier1_global")
        p_4c1.wait_for_timeout(1300)
        res_4c1_stale = drv_4c1.await_nonblocking_nav("t0_abort")
        tel_4c1_final = drv_4c1.get_telemetry()
        rep_4c1_final = drv_4c1.get_loading_report()
        img_4c1_final = drv_4c1.capture_canvas_rgb(None)
        diff_4c1 = compute_image_diff(img_4c1_ref, img_4c1_final)

        pass_4c1 = (
            res_4c1_stale["abortedStale"] is True
            and res_4c1_stale["switched"] is False
            and rep_4c1_final["staleHijackOccurred"] is False
            and rep_4c1_final["abortedStaleSwitches"] >= 1
            and tel_4c1_final["activeTier"] == "tier1_global"
            and diff_4c1["max_rgb_diff"] == 0
        )
        drv_4c1.check_gl_error("rapid_abort_4c1_pre_dispose")
        dispose_records["rapid_abort_t1_t0_t1"] = drv_4c1.dispose_and_verify()
        error_records["rapid_abort_t1_t0_t1"] = drv_4c1.error_summary()
        p_4c1.close()
        ctx_4c1.close()

        # 4c-2: Rapid back-and-forth abort (T0 -> slow T3 -> T0)
        ctx_4c2 = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p_4c2 = ctx_4c2.new_page()
        drv_4c2 = H5cPageDriver(p_4c2, label="rapid_abort_t0_t3_t0")
        drv_4c2.goto_and_wait_ready(url_t0_slow)
        img_4c2_ref = drv_4c2.capture_canvas_rgb(None)

        drv_4c2.start_navigate_nonblocking("t3_abort", "tier3_local")
        p_4c2.wait_for_timeout(200)
        drv_4c2.navigate_to_tier("tier0_coast")
        p_4c2.wait_for_timeout(2200)
        res_4c2_stale = drv_4c2.await_nonblocking_nav("t3_abort")
        tel_4c2_final = drv_4c2.get_telemetry()
        rep_4c2_final = drv_4c2.get_loading_report()
        img_4c2_final = drv_4c2.capture_canvas_rgb(None)
        diff_4c2 = compute_image_diff(img_4c2_ref, img_4c2_final)

        pass_4c2 = (
            res_4c2_stale["abortedStale"] is True
            and res_4c2_stale["switched"] is False
            and rep_4c2_final["staleHijackOccurred"] is False
            and rep_4c2_final["abortedStaleSwitches"] >= 1
            and tel_4c2_final["activeTier"] == "tier0_coast"
            and diff_4c2["max_rgb_diff"] == 0
        )
        drv_4c2.check_gl_error("rapid_abort_4c2_pre_dispose")
        dispose_records["rapid_abort_t0_t3_t0"] = drv_4c2.dispose_and_verify()
        error_records["rapid_abort_t0_t3_t0"] = drv_4c2.error_summary()
        p_4c2.close()
        ctx_4c2.close()

        # 4d: CE-H5C-1 Stale-Load Hijack Caught (T1 -> slow T0 -> T1 with ceHijack=1)
        ctx_4d = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p_4d = ctx_4d.new_page()
        drv_4d = H5cPageDriver(p_4d, label="ce_h5c1_hijack")
        url_ce = f"{h5c_base_url}?headless=1&w=1280&h=720&tier=tier1_global&delay_ms=900&ceHijack=1"
        drv_4d.goto_and_wait_ready(url_ce)

        drv_4d.start_navigate_nonblocking("t0_ce", "tier0_coast")
        p_4d.wait_for_timeout(200)
        drv_4d.navigate_to_tier("tier1_global")
        p_4d.wait_for_timeout(1300)
        res_4d_ce = drv_4d.await_nonblocking_nav("t0_ce")
        tel_4d_final = drv_4d.get_telemetry()
        rep_4d_final = drv_4d.get_loading_report()
        drv_4d.capture_canvas_rgb("h5c_ce_h5c1_hijacked.jpg")
        saved_frames.append(str(FRAMES_DIR / "h5c_ce_h5c1_hijacked.jpg"))

        pass_4d = (
            res_4d_ce["staleHijack"] is True
            and rep_4d_final["staleHijackOccurred"] is True
            and rep_4d_final["staleHijackCount"] >= 1
            and tel_4d_final["activeTier"] == "tier0_coast"
        )
        drv_4d.check_gl_error("ce_h5c1_pre_dispose")
        dispose_records["ce_h5c1"] = drv_4d.dispose_and_verify()
        error_records["ce_h5c1"] = drv_4d.error_summary()
        p_4d.close()
        ctx_4d.close()

        check4_pass = pass_4a and pass_4b and pass_4c1 and pass_4c2 and pass_4d
        gates["slownet_hold_rapid_abort_and_ce_h5c1_caught"] = check4_pass
        print(
            f"  -> 4a(T1->T0 hold={diff_4a_hold['max_rgb_diff']},MAE={diff_4a_h6['mae']:.2f})={pass_4a} "
            f"| 4b(T0->T3 hold={diff_4b_hold['max_rgb_diff']},luma={luma_4b_landed:.1f})={pass_4b} "
            f"| 4c1={pass_4c1} 4c2={pass_4c2} | 4d(CE-H5C-1 caught={pass_4d})",
            flush=True,
        )

        # ---------------------------------------------------------------------
        # 5. Coast Safe Fallbacks (404 + SHA Mismatch) + Swappable Pack + Forbidden 403
        # ---------------------------------------------------------------------
        print("[H5c-Checks] (5/6) Coast safe fallbacks (404 + SHA mismatch), swappable H6b pack & 403...", flush=True)
        ctx_fb = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p_fb = ctx_fb.new_page()
        drv_fb = H5cPageDriver(p_fb, label="coast_fallbacks_and_swap")
        url_fb = f"{h5c_base_url}?headless=1&w=1280&h=720&tier=tier0_coast&coastShot=coast_establishing"
        drv_fb.goto_and_wait_ready(url_fb)

        # 5a: Missing Coast URL (404)
        drv_fb.allow_missing_coast_404 = True
        pe_before_404 = len(drv_fb.page_errors)
        tel_404 = drv_fb.set_state({"simulateMissingCoastUrl": True})
        img_404 = drv_fb.capture_canvas_rgb(None)
        luma_404 = image_mean_luma(img_404)
        pe_after_404 = len(drv_fb.page_errors)
        drv_fb.allow_missing_coast_404 = False
        tel_404_rest = drv_fb.set_state({"simulateMissingCoastUrl": False})

        fb_404_ok = (
            tel_404["coastStatus"] == "fallback_missing"
            and tel_404["coastFallbackActive"] is True
            and luma_404 > 10.0
            and pe_after_404 == pe_before_404
            and tel_404_rest["coastStatus"] == "ready"
            and tel_404_rest["coastFallbackActive"] is False
        )

        # 5b: Coast SHA-256 mismatch
        pe_before_sha = len(drv_fb.page_errors)
        tel_sha = drv_fb.set_state({"simulateCoastHashMismatch": True})
        img_sha = drv_fb.capture_canvas_rgb(None)
        luma_sha = image_mean_luma(img_sha)
        pe_after_sha = len(drv_fb.page_errors)
        tel_sha_rest = drv_fb.set_state({"simulateCoastHashMismatch": False})

        fb_sha_ok = (
            tel_sha["coastStatus"] == "fallback_hash_mismatch"
            and tel_sha["coastFallbackActive"] is True
            and luma_sha > 10.0
            and pe_after_sha == pe_before_sha
            and tel_sha_rest["coastStatus"] == "ready"
            and tel_sha_rest["coastFallbackActive"] is False
        )

        # 5c: Swappable Asset-Pack Verification (mock H6b pack pointing Shot 1 -> Shot 2 URL & SHA)
        mock_h6b_pack = {
            "asset_pack_id": "h6b_art_polish_mock_swap_v1",
            "asset_pack_grade": "art_polish_mock_swap",
            "asset_pack_grade_zh": "H6b 精修替换模拟验证包",
            "swappable_contract": True,
            "shots": {
                "coast_establishing": {
                    "id": "coast_establishing",
                    "h6_camera_id": "Cam_H6_Shot1_CoastEstablish",
                    "label_zh": "海岸建立镜 (H6b Swap)",
                    "label_en": "Coast Establishing (H6b Swap)",
                    "url": "/exp_elevator_h6/exchange/elevator_h6_v1/media/frames/h6_shot2_final_unmarked_720p.png",
                    "bytes": EXPECTED_COAST_SHOT2_BYTES,
                    "sha256": H6_SHOT2_SHA256,
                    "width": 1280,
                    "height": 720,
                }
            },
        }
        drv_fb.set_coast_asset_pack(mock_h6b_pack)
        tel_swap = drv_fb.render_now()
        img_swap = drv_fb.capture_canvas_rgb(None)
        diff_swap_vs_s2 = compute_image_diff(h6_ref_shot2, img_swap)

        # Restore canonical H6 pack
        default_pack = {
            "asset_pack_id": "h6_coast_anchor_v1_placeholder",
            "asset_pack_grade": "engineering_layout_and_spatial_validation_placeholder",
            "asset_pack_grade_zh": "工程布局与空间验证占位稿（可无缝替换 H6b 精修资产）",
            "swappable_contract": True,
            "shots": {
                "coast_establishing": {
                    "id": "coast_establishing",
                    "h6_camera_id": "Cam_H6_Shot1_CoastEstablish",
                    "label_zh": "海岸建立镜 (Shot 1)",
                    "label_en": "Coast Establishing (Shot 1)",
                    "url": "/exp_elevator_h6/exchange/elevator_h6_v1/media/frames/h6_shot1_final_unmarked_720p.png",
                    "bytes": EXPECTED_COAST_SHOT1_BYTES,
                    "sha256": H6_SHOT1_SHA256,
                    "width": 1280,
                    "height": 720,
                },
                "coast_waterline_upward": {
                    "id": "coast_waterline_upward",
                    "h6_camera_id": "Cam_H6_Shot2_LocalUpward",
                    "label_zh": "临水仰看镜 (Shot 2)",
                    "label_en": "Waterline Upward (Shot 2)",
                    "url": "/exp_elevator_h6/exchange/elevator_h6_v1/media/frames/h6_shot2_final_unmarked_720p.png",
                    "bytes": EXPECTED_COAST_SHOT2_BYTES,
                    "sha256": H6_SHOT2_SHA256,
                    "width": 1280,
                    "height": 720,
                },
            },
        }
        drv_fb.set_coast_asset_pack(default_pack)
        tel_swap_rest = drv_fb.render_now()
        img_swap_rest = drv_fb.capture_canvas_rgb(None)
        diff_rest_vs_s1 = compute_image_diff(h6_ref_shot1, img_swap_rest)

        swap_ok = (
            tel_swap["coastAssetPackId"] == "h6b_art_polish_mock_swap_v1"
            and tel_swap["coastStatus"] == "ready"
            and diff_swap_vs_s2["mae"] <= 1.5
            and tel_swap_rest["coastStatus"] == "ready"
            and diff_rest_vs_s1["mae"] <= 1.5
        )

        drv_fb.check_gl_error("coast_fallbacks_pre_dispose")
        dispose_records["coast_fallbacks_and_swap"] = drv_fb.dispose_and_verify()
        error_records["coast_fallbacks_and_swap"] = drv_fb.error_summary()
        p_fb.close()
        ctx_fb.close()

        check5_pass = fb_404_ok and fb_sha_ok and swap_ok and fault_map_403["blocked_403"]
        gates["coast_fallbacks_swappable_pack_and_403"] = check5_pass
        print(
            f"  -> 404fb={fb_404_ok}(luma={luma_404:.1f}) shaFb={fb_sha_ok}(luma={luma_sha:.1f}) "
            f"swapH6b={swap_ok}(MAE_vs_S2={diff_swap_vs_s2['mae']:.3f}) 403={fault_map_403['blocked_403']}",
            flush=True,
        )

        # ---------------------------------------------------------------------
        # 6. Interactive HUD Captures + Untouched H5b & H4d Fallback Links
        # ---------------------------------------------------------------------
        print("[H5c-Checks] (6/6) Interactive HUD captures + untouched H5b & H4d fallback links...", flush=True)
        ctx_hud = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p_hud = ctx_hud.new_page()
        drv_hud = H5cPageDriver(p_hud, label="interactive_hud")
        hud_url = f"{h5c_base_url}?tier=tier1_global&tier1U=0.0&display=display_enhanced&ringMode=RingAuto"
        hud_load_ms = drv_hud.goto_and_wait_ready(hud_url)
        p_hud.wait_for_timeout(150)

        hotspot_info = p_hud.evaluate(
            """() => {
                const el = document.getElementById('globalAnchorHotspot');
                if (!el) return { exists: false };
                const r = el.getBoundingClientRect();
                return {
                    exists: true,
                    visibleClass: el.classList.contains('visible'),
                    styleLeftPx: parseFloat(el.style.left || 'NaN'),
                    styleTopPx: parseFloat(el.style.top || 'NaN'),
                    rectWidth: r.width,
                    rectHeight: r.height,
                };
            }"""
        )

        fallback_hrefs = p_hud.evaluate(
            "() => Array.from(document.querySelectorAll('a.fallback-link')).map((a) => a.getAttribute('href'))"
        )
        h5b_fb_http = check_http_status(f"http://127.0.0.1:{port}/exp_elevator_h5b/web/index.html")
        h4d_fb_http = check_http_status(f"http://127.0.0.1:{port}/exp_elevator_h4d/web/index.html")

        hud_t1_png = FRAMES_DIR / "h5c_ui_hud_tier1_anchor.png"
        p_hud.screenshot(path=str(hud_t1_png))
        saved_frames.append(str(hud_t1_png))

        # Navigate interactive HUD to Tier 0 Coast (Shot 1) and capture Anchor Contract card + orbital progress bar
        drv_hud.navigate_to_tier("tier0_coast", {"coastShot": "coast_establishing"})
        p_hud.wait_for_timeout(150)
        hud_t0_png = FRAMES_DIR / "h5c_ui_hud_tier0_coast.png"
        p_hud.screenshot(path=str(hud_t0_png))
        saved_frames.append(str(hud_t0_png))

        drv_hud.check_gl_error("interactive_hud_pre_dispose")
        dispose_records["interactive_hud"] = {**drv_hud.dispose_and_verify(), "hud_load_ms": hud_load_ms}
        error_records["interactive_hud"] = drv_hud.error_summary()
        p_hud.close()
        ctx_hud.close()

        hotspot_ok = (
            hotspot_info.get("exists") is True
            and hotspot_info.get("visibleClass") is True
            and hotspot_info.get("rectWidth", 0) > 10
            and hotspot_info.get("rectHeight", 0) > 10
            and abs(float(hotspot_info.get("styleLeftPx", -999)) - 640.0) <= 5.0
            and abs(float(hotspot_info.get("styleTopPx", -999)) - 508.8) <= 6.0
        )
        fallback_links_ok = (
            "/exp_elevator_h5b/web/index.html" in fallback_hrefs
            and "/exp_elevator_h4d/web/index.html" in fallback_hrefs
            and h5b_fb_http["status"] == 200
            and h4d_fb_http["status"] == 200
        )
        check6_pass = hotspot_ok and fallback_links_ok and hud_t1_png.is_file() and hud_t0_png.is_file()
        gates["interactive_hud_hotspot_and_h5b_h4d_fallbacks"] = check6_pass
        print(
            f"  -> hotspot={hotspot_ok}({hotspot_info.get('styleLeftPx')},{hotspot_info.get('styleTopPx')}) "
            f"fallbacks(H5b={h5b_fb_http['status']},H4d={h4d_fb_http['status']})={fallback_links_ok}",
            flush=True,
        )

        # Global zero-leak & zero-error gates across ALL check pages
        zero_leak_all = all(
            d["before"]["totalHandles"] > 0
            and d["totalRemainingHandles"] == 0
            and d["activeRafCount"] == 0
            and d["zeroLeak"] is True
            for d in dispose_records.values()
        )
        zero_errors_all = all(e["zero_unexpected_errors"] is True for e in error_records.values())
        gates["zero_leak_dispose_all_check_pages"] = zero_leak_all
        gates["zero_unexpected_errors_all_check_pages"] = zero_errors_all

        checks_elapsed_s = round(time.perf_counter() - t0, 2)
        checks_pass = all(gates.values())
        print(
            f"[H5c-Checks] All 6 check groups completed in {checks_elapsed_s:.2f}s -> "
            f"{'PASS' if checks_pass else 'FAIL'}",
            flush=True,
        )

        return sanitize_json({
            "checks_elapsed_s": checks_elapsed_s,
            "checks_pass": checks_pass,
            "port": port,
            "h4c_dir": str(h4c_dir) if h4c_dir else None,
            "h5_dir": str(h5_dir) if h5_dir else None,
            "h6_dir": str(h6_dir) if h6_dir else None,
            "gates": gates,
            "environment": env_info,
            "check1_boot_anchor_and_zero_glb_isolation": {
                "boot": {
                    "initialBootDownloadBytes": rep_boot["initialBootDownloadBytes"],
                    "glbRequests": len(glb_reqs_boot),
                    "h6PngRequests": len(h6_reqs_boot),
                    "h4cRingRequests": len(h4c_reqs_boot),
                    "livePrototypes": rep_boot["gpuHandles"]["livePrototypes"],
                    "draws": tel_boot["drawCalls"],
                    "anchorProjection": anchor_proj,
                    "pass": boot_ok,
                },
                "tier0_shot1_via_clickGlobalAnchor": {
                    "clickHit": click_res.get("hit"),
                    "activeTier": tel_t0_s1["activeTier"],
                    "coastShot": tel_t0_s1["coastShot"],
                    "coastStatus": tel_t0_s1["coastStatus"],
                    "coastDownloadBytes": rep_t0_s1["coastDownloadBytes"],
                    "orbitalGlbDownloadBytes": rep_t0_s1["orbitalGlbDownloadBytes"],
                    "glbRequests": len(glb_reqs_t0_s1),
                    "livePrototypes": rep_t0_s1["gpuHandles"]["livePrototypes"],
                    "ringStructLoaded": tel_t0_s1["ringStructLoaded"],
                    "srgbFidelityVsH6": diff_t0_s1,
                    "pass": t0_s1_ok,
                },
                "tier0_shot2_lazy": {
                    "activeTier": tel_t0_s2["activeTier"],
                    "coastShot": tel_t0_s2["coastShot"],
                    "coastStatus": tel_t0_s2["coastStatus"],
                    "incrementalCoastBytes": shot2_delta,
                    "totalCoastDownloadBytes": rep_t0_s2["coastDownloadBytes"],
                    "orbitalGlbDownloadBytes": rep_t0_s2["orbitalGlbDownloadBytes"],
                    "glbRequests": len(glb_reqs_t0_s2),
                    "livePrototypes": rep_t0_s2["gpuHandles"]["livePrototypes"],
                    "ringStructLoaded": tel_t0_s2["ringStructLoaded"],
                    "srgbFidelityVsH6": diff_t0_s2,
                    "pass": t0_s2_ok,
                },
                "pass": check1_pass,
            },
            "check2_progressive_4tier_and_3round_reuse": {
                "tier2_tower": {
                    "downloadDeltaBytes": nav_t2["downloadDeltaBytes"],
                    "livePrototypes": rep_t2["gpuHandles"]["livePrototypes"],
                    "ringStructLoaded": tel_t2["ringStructLoaded"],
                    "firstValidFrameWaitMs": nav_t2["firstValidFrameWaitMs"],
                },
                "tier3_overview_t1p0": {
                    "downloadDeltaBytes": nav_t3["downloadDeltaBytes"],
                    "livePrototypes": rep_t3_ov["gpuHandles"]["livePrototypes"],
                    "ringStructLoaded": tel_t3_ov["ringStructLoaded"],
                    "ringStructDownloadBytes": tel_t3_ov["ringStructDownloadBytes"],
                    "h4cRingRequests": len(h4c_reqs_t3_ov),
                    "firstValidFrameWaitMs": nav_t3["firstValidFrameWaitMs"],
                },
                "tier3_crossing_t4p8": {
                    "ringStructLoaded": aud_t48["ringStructLoaded"],
                    "ringStructDownloadBytes": aud_t48["ringStructDownloadBytes"],
                    "ring0_effectiveWeight": ring0_w_t48,
                    "totalDownloadBytes": rep_t48["totalDownloadBytes"],
                },
                "tier3_docked_t9p6": {
                    "y": tel_t96["y"],
                    "v": tel_t96["v"],
                    "brakeGapM": tel_t96.get("brakeGapM"),
                    "phase": tel_t96["phase"],
                },
                "round_trips_3x": {
                    "baselineHandles": baseline_handles,
                    "baselineGpuBytes": baseline_gpu_bytes,
                    "peakHandles": peak_handles,
                    "peakGpuBytes": peak_gpu_bytes,
                    "post3RoundResidentHandles": post_3rnd_gh["totalHandles"],
                    "post3RoundResidentGpuBytes": post_3rnd_gh["totalGpuBytes"],
                    "all_reused": all_reused,
                    "zero_extra_download": zero_extra_dl,
                    "handles_and_vram_stable": handles_stable_3rnd,
                    "rounds": round_records,
                },
                "pass": check2_pass,
            },
            "check3_midcross_coast_roundtrip": {
                "paused_before_t": tel_mc_before["t"],
                "paused_before_y": tel_mc_before["y"],
                "during_coast_facilityId": tel_mc_coast["facilityId"],
                "during_coast_taskId": tel_mc_coast["transportTaskId"],
                "during_coast_t": tel_mc_coast["t"],
                "during_coast_y": tel_mc_coast["y"],
                "before_vs_after_diff": mc_diff,
                "climberBodyCountPaused": climber_paused,
                "live_clock": {
                    "during_coast_after_420ms_t": tel_live_coast["t"],
                    "returned_t3_t": tel_live_t3["t"],
                    "returned_t3_y": tel_live_t3["y"],
                    "returned_taskId": tel_live_t3["transportTaskId"],
                    "climberBodyCountLive": climber_live,
                },
                "pass": check3_pass,
            },
            "check4_slownet_abort_and_ce_h5c1": {
                "step4a_t1_to_t0_hold": {
                    "midPendingActive": bool((tel_4a_mid.get("pendingLoadState") or {}).get("active")),
                    "midActiveTier": tel_4a_mid["activeTier"],
                    "holdMaxRgbDiff": diff_4a_hold["max_rgb_diff"],
                    "landedActiveTier": tel_4a_landed["activeTier"],
                    "landedMaeVsH6Shot1": diff_4a_h6["mae"],
                    "firstValidFrameWaitMs": nav_4a_done["firstValidFrameWaitMs"],
                    "pass": pass_4a,
                },
                "step4b_t0_to_t3_hold": {
                    "bootOrbitalGlbBytes": rep_4b_boot["orbitalGlbDownloadBytes"],
                    "midPendingActive": bool((tel_4b_mid.get("pendingLoadState") or {}).get("active")),
                    "midActiveTier": tel_4b_mid["activeTier"],
                    "holdMaxRgbDiff": diff_4b_hold["max_rgb_diff"],
                    "landedActiveTier": tel_4b_landed["activeTier"],
                    "landedMeanLuma": round(luma_4b_landed, 2),
                    "firstValidFrameWaitMs": nav_4b_done["firstValidFrameWaitMs"],
                    "pass": pass_4b,
                },
                "step4c_rapid_abort_t1_t0_t1": {
                    "abortedStale": res_4c1_stale["abortedStale"],
                    "staleHijackOccurred": rep_4c1_final["staleHijackOccurred"],
                    "abortedStaleSwitches": rep_4c1_final["abortedStaleSwitches"],
                    "finalTier": tel_4c1_final["activeTier"],
                    "finalMaxRgbDiffVsT1": diff_4c1["max_rgb_diff"],
                    "pass": pass_4c1,
                },
                "step4c_rapid_abort_t0_t3_t0": {
                    "abortedStale": res_4c2_stale["abortedStale"],
                    "staleHijackOccurred": rep_4c2_final["staleHijackOccurred"],
                    "abortedStaleSwitches": rep_4c2_final["abortedStaleSwitches"],
                    "finalTier": tel_4c2_final["activeTier"],
                    "finalMaxRgbDiffVsT0": diff_4c2["max_rgb_diff"],
                    "pass": pass_4c2,
                },
                "step4d_ce_h5c1_hijack": {
                    "staleHijack": res_4d_ce["staleHijack"],
                    "staleHijackOccurred": rep_4d_final["staleHijackOccurred"],
                    "staleHijackCount": rep_4d_final["staleHijackCount"],
                    "finalTier": tel_4d_final["activeTier"],
                    "caughtAutomatically": pass_4d,
                    "pass": pass_4d,
                },
                "pass": check4_pass,
            },
            "check5_coast_fallbacks_and_swap": {
                "missing_url_404": {
                    "fallbackStatus": tel_404["coastStatus"],
                    "fallbackMeanLuma": round(luma_404, 2),
                    "uncaughtErrorsDelta": pe_after_404 - pe_before_404,
                    "recoveredStatus": tel_404_rest["coastStatus"],
                    "pass": fb_404_ok,
                },
                "sha_mismatch": {
                    "fallbackStatus": tel_sha["coastStatus"],
                    "fallbackMeanLuma": round(luma_sha, 2),
                    "uncaughtErrorsDelta": pe_after_sha - pe_before_sha,
                    "recoveredStatus": tel_sha_rest["coastStatus"],
                    "pass": fb_sha_ok,
                },
                "swappable_asset_pack_h6b_mock": {
                    "swappedPackId": tel_swap["coastAssetPackId"],
                    "swappedMaeVsH6Shot2": diff_swap_vs_s2["mae"],
                    "restoredStatus": tel_swap_rest["coastStatus"],
                    "restoredMaeVsH6Shot1": diff_rest_vs_s1["mae"],
                    "pass": swap_ok,
                },
                "forbidden_fault_map_403": fault_map_403,
                "pass": check5_pass,
            },
            "check6_interactive_hud_and_fallbacks": {
                "hotspot": hotspot_info,
                "fallbackHrefs": fallback_hrefs,
                "fallbackH5bHttp": h5b_fb_http,
                "fallbackH4dHttp": h4d_fb_http,
                "hudTier1Png": str(hud_t1_png),
                "hudTier0Png": str(hud_t0_png),
                "pass": check6_pass,
            },
            "zero_leak_dispose": {
                "pages": dispose_records,
                "pass": zero_leak_all,
            },
            "errors": {
                "pages": error_records,
                "pass": zero_errors_all,
            },
            "saved_frames": saved_frames,
        })
    finally:
        browser.close()


# =============================================================================
# 4. Phase 2 (`--phase bench`): Solo Real-URL `?bench=1` GPU Benchmark Suite
# =============================================================================


def validate_bench_report_schema(report: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
    if not isinstance(report, dict):
        return False, {"error": "Bench report is not a JSON object"}

    raf_rows = report.get("frameIntervals_raf_continuous")
    sync_rows = report.get("frameIntervals_readpixels_sync_h5b_matched")
    backend_cls = report.get("backendClassification") or {}
    compile_obj = report.get("shaderCompileMs") or {}
    load_waits = report.get("progressiveLoadWaitsMs")
    vram_life = report.get("vramAndHandleLifecycle") or {}

    def _find_row(rows: Any, sid: str) -> Optional[Dict[str, Any]]:
        if not isinstance(rows, list):
            return None
        for r in rows:
            if isinstance(r, dict) and r.get("scenarioId") == sid:
                return r
        return None

    raf_off = _find_row(raf_rows, "tier3_crossing_t4p8_ringOff")
    raf_auto = _find_row(raf_rows, "tier3_crossing_t4p8_ringAuto")
    sync_off = _find_row(sync_rows, "tier3_crossing_t4p8_ringOff")
    sync_auto = _find_row(sync_rows, "tier3_crossing_t4p8_ringAuto")

    raf_draws_matched = bool(
        raf_off is not None
        and raf_auto is not None
        and raf_off.get("mainDraws") == raf_auto.get("mainDraws")
        and raf_off.get("totalDraws") == raf_auto.get("totalDraws")
    )
    sync_draws_matched = bool(
        sync_off is not None
        and sync_auto is not None
        and sync_off.get("mainDraws") == sync_auto.get("mainDraws")
        and sync_off.get("globalShadowDraws") == sync_auto.get("globalShadowDraws")
        and sync_off.get("localShadowDraws") == sync_auto.get("localShadowDraws")
        and sync_off.get("totalDraws") == sync_auto.get("totalDraws")
    )

    checks = {
        "schemaVersion_is_h5c_gpu_bench_report_v1": report.get("schemaVersion") == "h5c_gpu_bench_report_v1",
        "backendClass_is_software_swiftshader": backend_cls.get("backendClass") == "software_swiftshader",
        "realHardwareGpuTested_is_false": report.get("realHardwareGpuTested") is False,
        "shaderCompileMs_totalCompileLinkMs_gt_0": (
            isinstance(compile_obj.get("totalCompileLinkMs"), (int, float))
            and float(compile_obj["totalCompileLinkMs"]) > 0.0
        ),
        "raf_continuous_has_7_rows": isinstance(raf_rows, list) and len(raf_rows) == 7,
        "readpixels_sync_has_7_rows": isinstance(sync_rows, list) and len(sync_rows) == 7,
        "matched_ringOff_vs_ringAuto_draws_t4p8": raf_draws_matched and sync_draws_matched,
        "progressiveLoadWaitsMs_present": isinstance(load_waits, dict) and len(load_waits) > 0,
        "vramAndHandleLifecycle_present": (
            isinstance(vram_life, dict)
            and int(vram_life.get("peakGpuHandles") or 0) > 0
            and int(vram_life.get("peakEstimatedVramBytes") or 0) > 0
        ),
    }
    return all(checks.values()), {
        "checks": checks,
        "raf_t4p8_ringOff_draws": raf_off.get("draws") if raf_off else None,
        "raf_t4p8_ringAuto_draws": raf_auto.get("draws") if raf_auto else None,
        "sync_t4p8_ringOff_draws": sync_off.get("draws") if sync_off else None,
        "sync_t4p8_ringAuto_draws": sync_auto.get("draws") if sync_auto else None,
    }


def run_bench(
    pw: Playwright,
    h5c_base_url: str,
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    bench_url = f"{h5c_base_url}?bench=1&w=1280&h=720&benchFrames=6&syncRounds=2&syncFrames=5"
    print(f"[H5c-Bench] Launching solo ?bench=1 run: {bench_url}", flush=True)

    browser = pw.chromium.launch(headless=True, args=CHROMIUM_ARGS)
    try:
        ctx = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        page = ctx.new_page()
        page.set_default_timeout(300000)
        drv = H5cPageDriver(page, label="solo_gpu_bench")

        cold_ms = drv.goto_and_wait_ready(bench_url, timeout_ms=60000)

        # Wait up to 300s for the real ?bench=1 suite promise to complete
        page.wait_for_function(
            "() => Boolean((window.__ELEVATOR_H5C__ && window.__ELEVATOR_H5C__.getLastBenchReport()) || window.__h5cBenchError)",
            timeout=300000,
        )
        bench_err = page.evaluate("() => window.__h5cBenchError || null")
        if bench_err:
            raise RuntimeError(f"H5c ?bench=1 failed inside browser: {bench_err}")

        # Ensure benchPromise settled cleanly
        page.evaluate(
            "async () => { if (window.__ELEVATOR_H5C__.benchPromise) await window.__ELEVATOR_H5C__.benchPromise; }"
        )
        page.evaluate(
            """() => {
                const wrap = document.getElementById('benchSummaryWrap');
                if (wrap) wrap.scrollIntoView({ block: 'center' });
            }"""
        )
        page.wait_for_timeout(150)

        hud_bench_png = FRAMES_DIR / "h5c_ui_hud_bench_done.png"
        page.screenshot(path=str(hud_bench_png))

        report = page.evaluate("() => window.__ELEVATOR_H5C__.getLastBenchReport()")
        schema_ok, schema_details = validate_bench_report_schema(report)

        drv.check_gl_error("solo_bench_pre_dispose")
        post_bench_dispose = drv.dispose_and_verify()
        err_bench = drv.error_summary()

        # Attach postBenchDispose cleanly and persist exported h5c_gpu_bench_swiftshader.json
        if isinstance(report, dict):
            report["postBenchDispose"] = post_bench_dispose
            if isinstance(report.get("vramAndHandleLifecycle"), dict):
                report["vramAndHandleLifecycle"]["postBenchDispose"] = post_bench_dispose

        BENCH_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
        BENCH_JSON_PATH.write_text(json.dumps(sanitize_json(report), indent=2) + "\n", encoding="utf-8")

        page.close()
        ctx.close()

        bench_elapsed_s = round(time.perf_counter() - t0, 2)
        bench_pass = (
            schema_ok
            and bool(post_bench_dispose.get("zeroLeak"))
            and bool(err_bench.get("zero_unexpected_errors"))
            and hud_bench_png.is_file()
        )
        print(
            f"[H5c-Bench] Completed in {bench_elapsed_s:.2f}s | schema={schema_ok} "
            f"zeroLeak={post_bench_dispose.get('zeroLeak')} zeroErr={err_bench.get('zero_unexpected_errors')} "
            f"-> {BENCH_JSON_PATH}",
            flush=True,
        )

        return sanitize_json({
            "bench_elapsed_s": bench_elapsed_s,
            "bench_url": bench_url,
            "cold_boot_ms": cold_ms,
            "bench_json_path": str(BENCH_JSON_PATH),
            "hud_bench_done_png": str(hud_bench_png),
            "schema_validation_pass": schema_ok,
            "schema_validation_details": schema_details,
            "bench_pass": bench_pass,
            "report_summary": {
                "schemaVersion": report.get("schemaVersion") if isinstance(report, dict) else None,
                "backendClassification": report.get("backendClassification") if isinstance(report, dict) else None,
                "realHardwareGpuTested": report.get("realHardwareGpuTested") if isinstance(report, dict) else None,
                "shaderCompileMs": report.get("shaderCompileMs") if isinstance(report, dict) else None,
                "pairedRingAutoDelta": report.get("pairedRingAutoDelta") if isinstance(report, dict) else None,
                "progressiveLoadWaitsMs": report.get("progressiveLoadWaitsMs") if isinstance(report, dict) else None,
                "vramAndHandleLifecycle": report.get("vramAndHandleLifecycle") if isinstance(report, dict) else None,
                "frameIntervals_raf_continuous": report.get("frameIntervals_raf_continuous") if isinstance(report, dict) else None,
                "frameIntervals_readpixels_sync_h5b_matched": report.get("frameIntervals_readpixels_sync_h5b_matched") if isinstance(report, dict) else None,
            },
            "postBenchDispose": post_bench_dispose,
            "errors": err_bench,
        })
    finally:
        browser.close()


# =============================================================================
# 5. Final Eval Report Assembly
# =============================================================================


def assemble_eval_report(
    checks_data: Dict[str, Any],
    bench_data: Dict[str, Any],
    port: int,
    h4c_dir: Optional[Path],
    h5_dir: Optional[Path],
    h6_dir: Optional[Path],
) -> Tuple[Dict[str, Any], bool]:
    gates = dict(checks_data["gates"])
    gates["gpu_bench_schema_and_matched_draws"] = bool(bench_data["schema_validation_pass"])
    gates["gpu_bench_post_dispose_zero_leak"] = bool(bench_data["postBenchDispose"]["zeroLeak"])
    gates["gpu_bench_zero_unexpected_errors"] = bool(bench_data["errors"]["zero_unexpected_errors"])

    overall_pass = all(gates.values())
    total_elapsed_s = round(
        float(checks_data["checks_elapsed_s"]) + float(bench_data["bench_elapsed_s"]), 2
    )

    saved_all_frames = list(checks_data.get("saved_frames") or [])
    if bench_data.get("hud_bench_done_png"):
        saved_all_frames.append(str(bench_data["hud_bench_done_png"]))

    report = sanitize_json({
        "schema_version": "1.0.0",
        "experiment_id": "H5C_GPU_BENCH_AND_COAST_ANCHOR",
        "task_id": "04-H5c-GpuBenchAndCoast",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "port": port,
        "h4c_dir": str(h4c_dir) if h4c_dir else None,
        "h5_dir": str(h5_dir) if h5_dir else None,
        "h6_dir": str(h6_dir) if h6_dir else None,
        "total_elapsed_s": total_elapsed_s,
        "checks_elapsed_s": checks_data["checks_elapsed_s"],
        "bench_elapsed_s": bench_data["bench_elapsed_s"],
        "overall_pass": overall_pass,
        "gates": gates,
        "environment": checks_data["environment"],
        "check1_boot_anchor_and_zero_glb_isolation": checks_data["check1_boot_anchor_and_zero_glb_isolation"],
        "check2_progressive_4tier_and_3round_reuse": checks_data["check2_progressive_4tier_and_3round_reuse"],
        "check3_midcross_coast_roundtrip": checks_data["check3_midcross_coast_roundtrip"],
        "check4_slownet_abort_and_ce_h5c1": checks_data["check4_slownet_abort_and_ce_h5c1"],
        "check5_coast_fallbacks_and_swap": checks_data["check5_coast_fallbacks_and_swap"],
        "check6_interactive_hud_and_fallbacks": checks_data["check6_interactive_hud_and_fallbacks"],
        "gpu_bench_swiftshader": bench_data,
        "zero_leak_dispose": {
            "pages": {
                **checks_data["zero_leak_dispose"]["pages"],
                "solo_gpu_bench": bench_data["postBenchDispose"],
            },
            "pass": (
                bool(checks_data["zero_leak_dispose"]["pass"])
                and bool(bench_data["postBenchDispose"]["zeroLeak"])
            ),
        },
        "errors": {
            "pages": {
                **checks_data["errors"]["pages"],
                "solo_gpu_bench": bench_data["errors"],
            },
            "pass": (
                bool(checks_data["errors"]["pass"])
                and bool(bench_data["errors"]["zero_unexpected_errors"])
            ),
        },
        "saved_frames": saved_all_frames,
    })

    EVAL_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVAL_REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(f"\n=== H5c Evaluation Summary ({total_elapsed_s:.2f}s) ===", flush=True)
    for k, v in gates.items():
        print(f"  [{'PASS' if v else 'FAIL'}] {k}", flush=True)
    print(f"  H5c OVERALL: {'PASS' if overall_pass else 'FAIL'} -> {EVAL_REPORT_PATH}", flush=True)
    return report, overall_pass


# =============================================================================
# 6. CLI Entry Point
# =============================================================================


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Starfire H5c Automated 4-Tier Coast-to-Ring Evaluation & GPU Benchmark Suite"
    )
    ap.add_argument(
        "--phase",
        choices=("checks", "bench", "all"),
        default="all",
        help="Execution phase: checks, bench, or all (default: all)",
    )
    ap.add_argument(
        "--port",
        type=int,
        default=8174,
        help="Local HTTP port for exp_elevator_h5c/web/serve.py (default: 8174)",
    )
    ap.add_argument(
        "--h4c-dir",
        default=None,
        help="Optional read-only exp_elevator_h4c path (auto-discovered matching serve.py if omitted)",
    )
    ap.add_argument(
        "--h5-dir",
        default=None,
        help="Optional read-only exp_elevator_h5 path (auto-discovered matching serve.py if omitted)",
    )
    ap.add_argument(
        "--h6-dir",
        default=None,
        help="Optional read-only exp_elevator_h6 path (auto-discovered matching serve.py if omitted)",
    )
    args = ap.parse_args()

    h4c_dir = resolve_h4c_dir(args.h4c_dir)
    h5_dir = resolve_h5_dir(args.h5_dir)
    h6_dir = resolve_h6_dir(args.h6_dir)

    server_proc = start_local_server(
        args.port, h4c_dir=h4c_dir, h5_dir=h5_dir, h6_dir=h6_dir
    )
    h5c_base_url = f"http://127.0.0.1:{args.port}/exp_elevator_h5c/web/index.html"

    try:
        with sync_playwright() as pw:
            if args.phase == "checks":
                checks_data = run_checks(pw, h5c_base_url, args.port, h4c_dir, h5_dir, h6_dir)
                CHECKS_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
                CHECKS_CACHE_PATH.write_text(
                    json.dumps(checks_data, indent=2) + "\n", encoding="utf-8"
                )
                return 0 if checks_data["checks_pass"] else 1

            if args.phase == "bench":
                if not CHECKS_CACHE_PATH.exists():
                    raise SystemExit(
                        f"Missing {CHECKS_CACHE_PATH}; run --phase checks first."
                    )
                checks_data = json.loads(CHECKS_CACHE_PATH.read_text(encoding="utf-8"))
                bench_data = run_bench(pw, h5c_base_url)
                _, ok = assemble_eval_report(
                    checks_data, bench_data, args.port, h4c_dir, h5_dir, h6_dir
                )
                try:
                    CHECKS_CACHE_PATH.unlink()
                except OSError:
                    pass
                return 0 if ok else 1

            # --phase all
            checks_data = run_checks(pw, h5c_base_url, args.port, h4c_dir, h5_dir, h6_dir)
            bench_data = run_bench(pw, h5c_base_url)
            _, ok = assemble_eval_report(
                checks_data, bench_data, args.port, h4c_dir, h5_dir, h6_dir
            )
            return 0 if ok else 1
    finally:
        if server_proc.poll() is None:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server_proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
