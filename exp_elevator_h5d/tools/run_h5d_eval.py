#!/usr/bin/env python3
"""
Starfire Experiment H5d (04-H5d-CoastSwapAndStateSync) — Automated 4-Tier H6b Coast Swap,
Cross-Tier Facility Build-State Sync, Cold-Entry Profiling & Real-Device GPU Comparison Harness.

Pure Python 3.12 + Playwright + Pillow (zero numpy/scipy dependency).
Strictly operates inside exp_elevator_h5d/ without modifying any upstream directories.

Anti-Duplication Invariant:
  - Every unmarked Tier 0 H6b capture is FIRST compared losslessly in memory (RGB MAE == 0.0,
    max_rgb_diff == 0) against the read-only upstream H6b PNG, and ONLY saved to
    exp_elevator_h5d/deliverables/frames/ as compact 1280x720 JPEG Q=90 (subsampling=0, optimize=True).
  - 3D WebGL2 and interactive HUD captures are saved as lossless PNGs.

Supports:
  --phase checks : Runs all 5 functional, isolation, 1080p lazy/release, cross-4-tier
                   facilityBuildState sync, Tier-2 4-phase cold-entry profiler, 3-round reuse,
                   slow-net (900 ms) hold/abort/CE-H5D-1, invalid/spoofed JSON rejection,
                   and interactive HUD + 3-fallback link checks. Saves temporary cache
                   deliverables/_h5d_checks_cache.json + frames under deliverables/frames/.
  --phase bench  : Runs SOLO on CPU via real ?bench=1&w=1280&h=720&benchFrames=6&syncRounds=2&syncFrames=5,
                   exports deliverables/h5d_gpu_bench_swiftshader.json, invokes live UI
                   loadRtx3050ArchiveAndCompare(), exports
                   deliverables/h5d_bench_comparison_rtx3050_vs_swiftshader.json, captures
                   h5d_ui_hud_bench_compare_rtx3050.png, verifies zero-leak dispose, merges
                   _h5d_checks_cache.json + bench results into deliverables/h5d_eval_report.json,
                   and deletes _h5d_checks_cache.json.
  --phase all    : Runs checks then bench and writes deliverables/h5d_eval_report.json (default).
"""

from __future__ import annotations

import argparse
import base64
import copy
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
CHECKS_CACHE_PATH = DELIVERABLES_DIR / "_h5d_checks_cache.json"
BENCH_JSON_PATH = DELIVERABLES_DIR / "h5d_gpu_bench_swiftshader.json"
COMPARE_JSON_PATH = DELIVERABLES_DIR / "h5d_bench_comparison_rtx3050_vs_swiftshader.json"
EVAL_REPORT_PATH = DELIVERABLES_DIR / "h5d_eval_report.json"
SPEC_PATH = ROOT_DIR / "h5d_coast_sync_spec.json"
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

# Exact verified upstream byte sizes (from h5d_coast_sync_spec.json & H6b freeze.json)
EXPECTED_TIER1_BOOT_BYTES = 141356
EXPECTED_H6B_TIERC_S1_BASE_720P_BYTES = 1727244
EXPECTED_H6B_TIERC_S1_BASE_1080P_BYTES = 3351055
EXPECTED_H6B_TIERC_S1_UP8M_720P_BYTES = 1722048
EXPECTED_H6B_TIERC_S2_BASE_720P_BYTES = 1742293
EXPECTED_H6B_TIERC_S2_UP8M_720P_BYTES = 1726787
EXPECTED_H6B_TIERB_S1_BASE_720P_BYTES = 1703869
EXPECTED_H6B_TIERB_S1_BASE_1080P_BYTES = 3345838
EXPECTED_H6B_TIERB_S1_UP8M_720P_BYTES = 1705929
EXPECTED_H6B_TIERB_S2_BASE_720P_BYTES = 1689624
EXPECTED_H6B_TIERB_S2_UP8M_720P_BYTES = 1692680
EXPECTED_OCHRE_GLB_BYTES = 1176552
EXPECTED_RING_STRUCT_BYTES = 322516

H6B_MEDIA_REL = "exchange/elevator_h6b_v1/media/frames"
H6B_FRAME_FILES = {
    "C:coast_establishing:base_18_5m:720p": f"{H6B_MEDIA_REL}/h6b_shot1_tierC_controlledF2_720p.png",
    "C:coast_establishing:base_18_5m:1080p": f"{H6B_MEDIA_REL}/h6b_shot1_tierC_controlledF2_1080p.png",
    "C:coast_establishing:upgraded_26_5m:720p": f"{H6B_MEDIA_REL}/h6b_shot1_tierC_localEdit_deckUp8m_720p.png",
    "C:coast_waterline_upward:base_18_5m:720p": f"{H6B_MEDIA_REL}/h6b_shot2_tierC_controlledF2_720p.png",
    "C:coast_waterline_upward:upgraded_26_5m:720p": f"{H6B_MEDIA_REL}/h6b_shot2_tierC_localEdit_deckUp8m_720p.png",
    "B:coast_establishing:base_18_5m:720p": f"{H6B_MEDIA_REL}/h6b_shot1_tierB_unmarked_720p.png",
    "B:coast_establishing:base_18_5m:1080p": f"{H6B_MEDIA_REL}/h6b_shot1_tierB_unmarked_1080p.png",
    "B:coast_establishing:upgraded_26_5m:720p": f"{H6B_MEDIA_REL}/h6b_shot1_tierB_localEdit_deckUp8m_720p.png",
    "B:coast_waterline_upward:base_18_5m:720p": f"{H6B_MEDIA_REL}/h6b_shot2_tierB_unmarked_720p.png",
    "B:coast_waterline_upward:upgraded_26_5m:720p": f"{H6B_MEDIA_REL}/h6b_shot2_tierB_localEdit_deckUp8m_720p.png",
}

RTX3050_ARCHIVE_FILENAME = "h5c_gpu_bench_hardware_gpu_2026-12-16T04-20-50-660Z.json"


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


def resolve_h4c_dir(cli_val: Optional[str]) -> Optional[Path]:
    return _resolve_optional_dir(cli_val, "exp_elevator_h4c", "h4c_c73b071")


def resolve_h5_dir(cli_val: Optional[str]) -> Optional[Path]:
    return _resolve_optional_dir(cli_val, "exp_elevator_h5", "h5_f2287c4")


def resolve_h6_dir(cli_val: Optional[str]) -> Optional[Path]:
    return _resolve_optional_dir(cli_val, "exp_elevator_h6", "h6_630eb63")


def resolve_h6b_dir(cli_val: Optional[str]) -> Optional[Path]:
    return _resolve_optional_dir(cli_val, "exp_elevator_h6b", "h6b_3fce90c")


def resolve_hw_bench_dir(cli_val: Optional[str]) -> Optional[Path]:
    return _resolve_optional_dir(cli_val, "exp_gpu_bench_hw", "hw_bench_3532398")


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


def load_h6b_reference_rgb(h6b_dir: Path, variant_key: str) -> Image.Image:
    rel = H6B_FRAME_FILES[variant_key]
    full_path = h6b_dir / rel
    if not full_path.is_file():
        raise FileNotFoundError(f"Missing read-only H6b reference frame ({variant_key}): {full_path}")
    with Image.open(full_path) as im:
        return im.convert("RGB")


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
# 2. Local Multi-Mount Static Server & Playwright H5dPageDriver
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
        cmd, cwd=str(ROOT_DIR), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    probe_url = f"http://127.0.0.1:{port}/exp_elevator_h5d/h5d_coast_sync_spec.json"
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


class H5dPageDriver:
    def __init__(self, page: Page, label: str = "h5d_headless") -> None:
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

        page.on("console", self._on_console)
        page.on("pageerror", self._on_pageerror)
        page.on("requestfailed", self._on_requestfailed)
        page.on("response", self._on_response)

    def _on_console(self, msg: Any) -> None:
        txt = msg.text
        if msg.type == "error":
            if self.allow_missing_coast_404 and (
                "__missing_h6b_coast_plate_test__" in txt
                or "__missing_coast_plate_test__" in txt
                or "404" in txt
            ):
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
                "delay_header": resp.headers.get("x-h5d-simulated-delay-ms"),
            })
        if resp.status >= 400:
            if (
                self.allow_missing_coast_404
                and ("__missing_h6b_coast_plate_test__.png" in url or "__missing_coast_plate_test__.png" in url)
                and resp.status == 404
            ):
                self.expected_404_events.append(f"HTTP {resp.status} {url}")
                return
            self.http_errors.append(f"HTTP {resp.status} {url}")

    def goto_and_wait_ready(self, url: str, timeout_ms: int = 45000) -> float:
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

    def navigate_to_tier(self, tier: str, opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate(
            "async ([t, o]) => await window.__ELEVATOR_H5D__.navigateToTier(t, o)",
            [tier, opts or {}],
        )

    def set_state(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        return self.page.evaluate(
            "async (p) => await window.__ELEVATOR_H5D__.setH5dState(p)",
            patch,
        )

    def set_coast_variant(self, patch: Dict[str, Any], opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate(
            "async ([p, o]) => await window.__ELEVATOR_H5D__.setCoastVariant(p, o)",
            [patch, opts or {}],
        )

    def set_facility_build_state(
        self, patch: Dict[str, Any], opts: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        return self.page.evaluate(
            "async ([p, o]) => await window.__ELEVATOR_H5D__.setFacilityBuildState(p, o)",
            [patch, opts or {}],
        )

    def get_facility_build_state(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5D__.getFacilityBuildState()")

    def start_facility_state_nonblocking(
        self, key: str, patch: Dict[str, Any], opts: Optional[Dict[str, Any]] = None
    ) -> None:
        self.page.evaluate(
            """([k, p, o]) => {
                window.__h5dPendingOps = window.__h5dPendingOps || {};
                window.__h5dPendingOps[k] = window.__ELEVATOR_H5D__.setFacilityBuildState(p, o);
            }""",
            [key, patch, opts or {}],
        )

    def start_coast_variant_nonblocking(
        self, key: str, patch: Dict[str, Any], opts: Optional[Dict[str, Any]] = None
    ) -> None:
        self.page.evaluate(
            """([k, p, o]) => {
                window.__h5dPendingOps = window.__h5dPendingOps || {};
                window.__h5dPendingOps[k] = window.__ELEVATOR_H5D__.setCoastVariant(p, o);
            }""",
            [key, patch, opts or {}],
        )

    def await_nonblocking_op(self, key: str) -> Any:
        return self.page.evaluate(
            """async (k) => {
                const p = window.__h5dPendingOps && window.__h5dPendingOps[k];
                if (!p) return null;
                return await p;
            }""",
            key,
        )

    def release_1080p_textures(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5D__.release1080pTextures()")

    def resize_canvas(self, width: int, height: int) -> Dict[str, Any]:
        return self.page.evaluate(
            "([w, h]) => window.__ELEVATOR_H5D__.resize(w, h)",
            [int(width), int(height)],
        )

    def render_now(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5D__.renderNow()")

    def wait_for_ring_ready(self, timeout_ms: int = 15000) -> Dict[str, Any]:
        return self.page.evaluate(
            "async (ms) => await window.__ELEVATOR_H5D__.waitForRingStructReady(ms)",
            timeout_ms,
        )

    def get_telemetry(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5D__.getH5dTelemetry()")

    def get_loading_report(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5D__.getLoadingReport()")

    def get_gpu_handles(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5D__.getGpuHandleStats()")

    def get_tier2_breakdown(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5D__.getTier2Breakdown()")

    def get_parallel_shader_compile_info(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5D__.getParallelShaderCompileInfo()")

    def project_global_anchor(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5D__.projectGlobalAnchorToScreen()")

    def click_global_anchor(self, opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate(
            "async (o) => await window.__ELEVATOR_H5D__.clickGlobalAnchor(o)",
            opts or {},
        )

    def import_and_validate_bench_json(
        self, raw_payload: Any, opts: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        return self.page.evaluate(
            "async ([raw, o]) => await window.__ELEVATOR_H5D__.importAndValidateBenchJson(raw, o)",
            [raw_payload, opts or {}],
        )

    def load_rtx3050_archive_and_compare(self, opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate(
            "async (o) => await window.__ELEVATOR_H5D__.loadRtx3050ArchiveAndCompare(o)",
            opts or {},
        )

    def play_transport(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5D__.playTransport()")

    def pause_transport(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5D__.pauseTransport()")

    def get_cladding_and_climber_audit(self) -> Dict[str, Any]:
        return self.page.evaluate(
            """() => {
                const p = window.__ELEVATOR_H5D__.player;
                const curInst = Array.isArray(p._currentInstances) ? p._currentInstances : [];
                const evalClimber = (p._currentEval && Array.isArray(p._currentEval.climberInstances))
                    ? p._currentEval.climberInstances : [];
                const overrides = (p.state && p.state.claddingOverrides) ? { ...p.state.claddingOverrides } : {};
                return {
                    claddingOverrides: overrides,
                    ochreInPrototypeCache: Boolean(p.prototypeCache && p.prototypeCache.has('cladding_ochre_service_v1')),
                    inCurrentInstances: curInst.filter((x) => x && x.prototype === 'climber_body').length,
                    inEvalClimberInstances: evalClimber.filter((x) => x && x.prototype === 'climber_body').length,
                    totalCurrentInstances: curInst.length,
                };
            }"""
        )

    def get_env(self) -> Dict[str, Any]:
        return self.page.evaluate(
            "() => window.H5cGpuBench.classifyBackend(window.__ELEVATOR_H5D__.player.gl, window.__ELEVATOR_H5D__.player.canvas)"
        )

    def capture_canvas_rgb(self, filename: Optional[str] = None, jpeg_quality: int = 90) -> Image.Image:
        data_url = self.page.evaluate("() => window.__ELEVATOR_H5D__.getDataUrl()")
        img = decode_data_url_to_rgb(data_url)
        if filename:
            out_path = FRAMES_DIR / filename
            if out_path.suffix.lower() in (".jpg", ".jpeg"):
                save_rgb_jpeg(img, out_path, quality=jpeg_quality)
            else:
                save_rgb_png(img, out_path)
        return img

    def check_gl_error(self, label: str) -> int:
        err = int(
            self.page.evaluate(
                "() => window.__ELEVATOR_H5D__ && window.__ELEVATOR_H5D__.player && window.__ELEVATOR_H5D__.player.gl ? window.__ELEVATOR_H5D__.player.gl.getError() : 0"
            )
        )
        if err != 0:
            self.gl_errors.append({"label": label, "gl_error": err})
        return err

    def dispose_and_verify(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5D__.disposeAndVerify()")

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


def collect_environment_info(drv: H5dPageDriver, cold_load_ms: float) -> Dict[str, Any]:
    env_gl = drv.get_env()
    psc_info = drv.get_parallel_shader_compile_info()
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
        "parallel_shader_compile": psc_info,
        "cold_boot_stage1_ms": cold_load_ms,
    }


def _hero1080p_bytes(obj: Dict[str, Any]) -> int:
    if "coast1080pDownloadBytes" in obj:
        return int(obj["coast1080pDownloadBytes"] or 0)
    return int(obj.get("hero1080pDownloadBytes") or 0)


# =============================================================================
# 3. Phase 1 (`--phase checks`): 5 Comprehensive Functional & Stress Checks
# =============================================================================


def run_checks(
    pw: Playwright,
    h5d_base_url: str,
    port: int,
    h4c_dir: Optional[Path],
    h5_dir: Optional[Path],
    h6_dir: Optional[Path],
    h6b_dir: Optional[Path],
    hw_bench_dir: Optional[Path],
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    saved_frames: List[str] = []
    gates: Dict[str, bool] = {}
    dispose_records: Dict[str, Any] = {}
    error_records: Dict[str, Any] = {}

    if h6b_dir is None:
        raise RuntimeError(
            "H6b directory could not be resolved; pass --h6b-dir or verify ../upstream_refs/h6b_3fce90c/exp_elevator_h6b"
        )
    if hw_bench_dir is None:
        raise RuntimeError(
            "HW benchmark directory could not be resolved; pass --hw-bench-dir or verify ../upstream_refs/hw_bench_3532398/exp_gpu_bench_hw"
        )

    rtx_archive_path = hw_bench_dir / RTX3050_ARCHIVE_FILENAME
    if not rtx_archive_path.is_file():
        raise RuntimeError(f"Missing read-only RTX 3050 benchmark archive: {rtx_archive_path}")
    rtx_ref_obj = json.loads(rtx_archive_path.read_text(encoding="utf-8"))

    # Lazy in-memory cache of read-only H6b reference RGB frames (strictly read-only, never copied as PNGs!)
    h6b_refs: Dict[str, Image.Image] = {}

    def get_h6b_ref(variant_key: str) -> Image.Image:
        if variant_key not in h6b_refs:
            h6b_refs[variant_key] = load_h6b_reference_rgb(h6b_dir, variant_key)
        return h6b_refs[variant_key]

    fault_map_403 = check_forbidden_fault_map_403(port)

    browser = pw.chromium.launch(headless=True, args=CHROMIUM_ARGS)
    try:
        # =====================================================================
        # CHECK 1: H6b Hot-Swap (Tier C/B, Shot 1/2) & Lazy 1080p Hero + Release
        # =====================================================================
        print("[H5d-Checks] (1/5) H6b hot-swap (Tier C/B, Shot 1/2), zero orbital GLB isolation & lazy 1080p release...", flush=True)
        ctx_main = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p_main = ctx_main.new_page()
        drv = H5dPageDriver(p_main, label="checks_main_4tier")

        boot_url = (
            f"{h5d_base_url}?headless=1&w=1280&h=720"
            "&tier=tier1_global&tier1U=0.0&display=display_enhanced&ringMode=RingAuto"
        )
        cold_ms = drv.goto_and_wait_ready(boot_url)
        env_info = collect_environment_info(drv, cold_ms)

        tel_boot = drv.get_telemetry()
        rep_boot = drv.get_loading_report()
        glb_reqs_boot = [r for r in drv.asset_requests if r["path"].endswith(".glb")]
        h6b_reqs_boot = [r for r in drv.asset_requests if "/exp_elevator_h6b/" in r["path"]]
        h4c_reqs_boot = [r for r in drv.asset_requests if "coupling_ring_struct_b_1024.png" in r["path"]]

        anchor_proj = drv.project_global_anchor()
        drv.capture_canvas_rgb("h5d_t1_global_anchor.png")
        saved_frames.append(str(FRAMES_DIR / "h5d_t1_global_anchor.png"))

        boot_ok = (
            rep_boot["initialBootDownloadBytes"] == EXPECTED_TIER1_BOOT_BYTES
            and len(glb_reqs_boot) == 0
            and len(h6b_reqs_boot) == 0
            and len(h4c_reqs_boot) == 0
            and rep_boot["gpuHandles"]["livePrototypes"] == 0
            and tel_boot["drawCalls"] == 1
            and anchor_proj["visible"] is True
            and abs(float(anchor_proj["xPx"]) - 640.0) <= 3.0
            and abs(float(anchor_proj["yPx"]) - 508.8) <= 5.0
        )

        # Click anchor -> lands on Tier 0 H6b Tier C Shot 1 (base_18_5m, 720p)
        click_res = drv.click_global_anchor()
        tel_c_s1 = drv.get_telemetry()
        rep_c_s1 = drv.get_loading_report()
        glb_reqs_c_s1 = [r for r in drv.asset_requests if r["path"].endswith(".glb")]
        img_c_s1 = drv.capture_canvas_rgb(None)
        diff_c_s1 = compute_image_diff(get_h6b_ref("C:coast_establishing:base_18_5m:720p"), img_c_s1)
        save_rgb_jpeg(img_c_s1, FRAMES_DIR / "h5d_t0_h6b_tierC_shot1_base.jpg", quality=90)
        saved_frames.append(str(FRAMES_DIR / "h5d_t0_h6b_tierC_shot1_base.jpg"))

        c_s1_ok = (
            click_res.get("hit") is True
            and (click_res.get("navigation") or {}).get("switched") is True
            and tel_c_s1["activeTier"] == "tier0_coast"
            and tel_c_s1["coastQualityTier"] == "C"
            and tel_c_s1["coastShot"] == "coast_establishing"
            and tel_c_s1["coastStatus"] == "ready"
            and rep_c_s1["coastDownloadBytes"] == EXPECTED_H6B_TIERC_S1_BASE_720P_BYTES
            and _hero1080p_bytes(rep_c_s1) == 0
            and rep_c_s1["orbitalGlbDownloadBytes"] == 0
            and len(glb_reqs_c_s1) == 0
            and rep_c_s1["gpuHandles"]["livePrototypes"] == 0
            and tel_c_s1["ringStructLoaded"] is False
            and diff_c_s1["mae"] == 0.0
            and diff_c_s1["max_rgb_diff"] == 0
        )

        # Switch to Tier C Shot 2 (base_18_5m, 720p)
        drv.set_coast_variant({"tier": "C", "shot": "coast_waterline_upward"})
        tel_c_s2 = drv.get_telemetry()
        rep_c_s2 = drv.get_loading_report()
        img_c_s2 = drv.capture_canvas_rgb(None)
        diff_c_s2 = compute_image_diff(get_h6b_ref("C:coast_waterline_upward:base_18_5m:720p"), img_c_s2)
        save_rgb_jpeg(img_c_s2, FRAMES_DIR / "h5d_t0_h6b_tierC_shot2_base.jpg", quality=90)
        saved_frames.append(str(FRAMES_DIR / "h5d_t0_h6b_tierC_shot2_base.jpg"))
        delta_c_s2 = rep_c_s2["coastDownloadBytes"] - rep_c_s1["coastDownloadBytes"]

        c_s2_ok = (
            tel_c_s2["coastQualityTier"] == "C"
            and tel_c_s2["coastShot"] == "coast_waterline_upward"
            and delta_c_s2 == EXPECTED_H6B_TIERC_S2_BASE_720P_BYTES
            and _hero1080p_bytes(rep_c_s2) == 0
            and rep_c_s2["orbitalGlbDownloadBytes"] == 0
            and rep_c_s2["gpuHandles"]["livePrototypes"] == 0
            and diff_c_s2["mae"] == 0.0
            and diff_c_s2["max_rgb_diff"] == 0
        )

        # Switch to Tier B Shot 1 (base_18_5m, 720p)
        drv.set_coast_variant({"tier": "B", "shot": "coast_establishing"})
        tel_b_s1 = drv.get_telemetry()
        rep_b_s1 = drv.get_loading_report()
        img_b_s1 = drv.capture_canvas_rgb(None)
        diff_b_s1 = compute_image_diff(get_h6b_ref("B:coast_establishing:base_18_5m:720p"), img_b_s1)
        save_rgb_jpeg(img_b_s1, FRAMES_DIR / "h5d_t0_h6b_tierB_shot1_base.jpg", quality=90)
        saved_frames.append(str(FRAMES_DIR / "h5d_t0_h6b_tierB_shot1_base.jpg"))
        delta_b_s1 = rep_b_s1["coastDownloadBytes"] - rep_c_s2["coastDownloadBytes"]

        b_s1_ok = (
            tel_b_s1["coastQualityTier"] == "B"
            and tel_b_s1["coastShot"] == "coast_establishing"
            and delta_b_s1 == EXPECTED_H6B_TIERB_S1_BASE_720P_BYTES
            and _hero1080p_bytes(rep_b_s1) == 0
            and rep_b_s1["orbitalGlbDownloadBytes"] == 0
            and rep_b_s1["gpuHandles"]["livePrototypes"] == 0
            and diff_b_s1["mae"] == 0.0
            and diff_b_s1["max_rgb_diff"] == 0
        )

        # Switch to Tier B Shot 2 (base_18_5m, 720p)
        drv.set_coast_variant({"tier": "B", "shot": "coast_waterline_upward"})
        tel_b_s2 = drv.get_telemetry()
        rep_b_s2 = drv.get_loading_report()
        img_b_s2 = drv.capture_canvas_rgb(None)
        diff_b_s2 = compute_image_diff(get_h6b_ref("B:coast_waterline_upward:base_18_5m:720p"), img_b_s2)
        delta_b_s2 = rep_b_s2["coastDownloadBytes"] - rep_b_s1["coastDownloadBytes"]

        b_s2_ok = (
            tel_b_s2["coastQualityTier"] == "B"
            and tel_b_s2["coastShot"] == "coast_waterline_upward"
            and delta_b_s2 == EXPECTED_H6B_TIERB_S2_BASE_720P_BYTES
            and _hero1080p_bytes(rep_b_s2) == 0
            and rep_b_s2["orbitalGlbDownloadBytes"] == 0
            and rep_b_s2["gpuHandles"]["livePrototypes"] == 0
            and diff_b_s2["mae"] == 0.0
            and diff_b_s2["max_rgb_diff"] == 0
        )

        # 1080p Hero Lazy Load & Explicit Handle Release on Tier C Shot 1
        drv.set_coast_variant({"tier": "C", "shot": "coast_establishing", "hero1080p": False})
        rep_pre_1080p = drv.get_loading_report()
        gh_pre_1080p = drv.get_gpu_handles()
        handles_before_1080p = int(gh_pre_1080p["totalHandles"])
        vram_before_1080p = int(gh_pre_1080p["coastVramBytes"])
        hero_bytes_before_1080p = _hero1080p_bytes(rep_pre_1080p)

        drv.set_coast_variant({"tier": "C", "shot": "coast_establishing", "hero1080p": True})
        rep_with_1080p = drv.get_loading_report()
        gh_with_1080p = drv.get_gpu_handles()
        handles_with_1080p = int(gh_with_1080p["totalHandles"])
        delta_1080p_bytes = rep_with_1080p["coastDownloadBytes"] - rep_pre_1080p["coastDownloadBytes"]
        hero_bytes_with_1080p = _hero1080p_bytes(rep_with_1080p)

        # Native 1920x1080 lossless sRGB check (strictly in memory, never saved as PNG!)
        drv.resize_canvas(1920, 1080)
        img_1080p = drv.capture_canvas_rgb(None)
        diff_c_s1_1080p = compute_image_diff(get_h6b_ref("C:coast_establishing:base_18_5m:1080p"), img_1080p)
        drv.resize_canvas(1280, 720)

        # Disable 1080p -> immediate gl.deleteTexture release
        drv.set_coast_variant({"hero1080p": False})
        rep_after_rel = drv.get_loading_report()
        gh_after_rel = drv.get_gpu_handles()
        handles_after_rel = int(gh_after_rel["totalHandles"])
        vram_after_rel = int(gh_after_rel["coastVramBytes"])
        released_1080p_count = int(gh_after_rel.get("released1080pTexCount") or 0)
        coast_1080p_handles_after = int(gh_after_rel.get("coast1080pTexHandles") or 0)

        hero1080p_ok = (
            hero_bytes_before_1080p == 0
            and delta_1080p_bytes == EXPECTED_H6B_TIERC_S1_BASE_1080P_BYTES
            and hero_bytes_with_1080p == EXPECTED_H6B_TIERC_S1_BASE_1080P_BYTES
            and rep_with_1080p["orbitalGlbDownloadBytes"] == 0
            and handles_with_1080p == handles_before_1080p + 1
            and int(gh_with_1080p.get("coast1080pTexHandles") or 0) == 1
            and diff_c_s1_1080p["width"] == 1920
            and diff_c_s1_1080p["height"] == 1080
            and diff_c_s1_1080p["mae"] == 0.0
            and diff_c_s1_1080p["max_rgb_diff"] == 0
            and handles_after_rel == handles_before_1080p
            and vram_after_rel == vram_before_1080p
            and released_1080p_count >= 1
            and coast_1080p_handles_after == 0
        )

        check1_pass = boot_ok and c_s1_ok and c_s2_ok and b_s1_ok and b_s2_ok and hero1080p_ok
        gates["check1_h6b_hotswap_and_1080p_lazy"] = check1_pass
        print(
            f"  -> boot={rep_boot['initialBootDownloadBytes']}B | C(S1/S2) MAE={diff_c_s1['mae']}/{diff_c_s2['mae']} "
            f"| B(S1/S2) MAE={diff_b_s1['mae']}/{diff_b_s2['mae']} "
            f"| 1080p +{delta_1080p_bytes}B MAE={diff_c_s1_1080p['mae']} handles {handles_before_1080p}->{handles_with_1080p}->{handles_after_rel} "
            f"rel={released_1080p_count} glb=0 pass={check1_pass}",
            flush=True,
        )

        # =====================================================================
        # CHECK 2: Unified facilityBuildState Sync, Cold T2 Profiler, Mid-Cross & 3-Round Reuse
        # =====================================================================
        print("[H5d-Checks] (2/5) Unified facilityBuildState sync, Tier-2 4-phase profiler, mid-cross & 3-round reuse...", flush=True)

        # Toggle orbitCladdingState='seg5_ochre_upgrade' while on Tier 0 -> STRICTLY 0 orbital GLB bytes!
        drv.set_facility_build_state({"orbitCladdingState": "seg5_ochre_upgrade"})
        fbs_after_ochre_t0 = drv.get_facility_build_state()
        rep_after_ochre_t0 = drv.get_loading_report()
        glb_reqs_ochre_t0 = [r for r in drv.asset_requests if r["path"].endswith(".glb")]

        ochre_t0_iso_ok = (
            fbs_after_ochre_t0["orbitCladdingState"] == "seg5_ochre_upgrade"
            and rep_after_ochre_t0["orbitalGlbDownloadBytes"] == 0
            and len(glb_reqs_ochre_t0) == 0
            and rep_after_ochre_t0["gpuHandles"]["livePrototypes"] == 0
        )

        # Toggle coastDeckState='upgraded_26_5m' on Tier 0 Tier C Shot 1 (+1,722,048 B, MAE=0.0)
        coast_bytes_pre_up = rep_after_ochre_t0["coastDownloadBytes"]
        drv.set_facility_build_state({"coastDeckState": "upgraded_26_5m"})
        rep_c_s1_up = drv.get_loading_report()
        img_c_s1_up = drv.capture_canvas_rgb(None)
        diff_c_s1_up = compute_image_diff(get_h6b_ref("C:coast_establishing:upgraded_26_5m:720p"), img_c_s1_up)
        save_rgb_jpeg(img_c_s1_up, FRAMES_DIR / "h5d_t0_h6b_tierC_shot1_deckUp8m.jpg", quality=90)
        saved_frames.append(str(FRAMES_DIR / "h5d_t0_h6b_tierC_shot1_deckUp8m.jpg"))
        delta_c_s1_up = rep_c_s1_up["coastDownloadBytes"] - coast_bytes_pre_up

        # Verify Tier C Shot 2 upgraded_26_5m (+1,726,787 B, MAE=0.0)
        drv.set_coast_variant({"tier": "C", "shot": "coast_waterline_upward"})
        rep_c_s2_up = drv.get_loading_report()
        img_c_s2_up = drv.capture_canvas_rgb(None)
        diff_c_s2_up = compute_image_diff(get_h6b_ref("C:coast_waterline_upward:upgraded_26_5m:720p"), img_c_s2_up)
        save_rgb_jpeg(img_c_s2_up, FRAMES_DIR / "h5d_t0_h6b_tierC_shot2_deckUp8m.jpg", quality=90)
        saved_frames.append(str(FRAMES_DIR / "h5d_t0_h6b_tierC_shot2_deckUp8m.jpg"))
        delta_c_s2_up = rep_c_s2_up["coastDownloadBytes"] - rep_c_s1_up["coastDownloadBytes"]

        # Verify Tier B Shot 2 upgraded_26_5m (+1,692,680 B, MAE=0.0)
        drv.set_coast_variant({"tier": "B", "shot": "coast_waterline_upward"})
        rep_b_s2_up = drv.get_loading_report()
        img_b_s2_up = drv.capture_canvas_rgb(None)
        diff_b_s2_up = compute_image_diff(get_h6b_ref("B:coast_waterline_upward:upgraded_26_5m:720p"), img_b_s2_up)
        save_rgb_jpeg(img_b_s2_up, FRAMES_DIR / "h5d_t0_h6b_tierB_shot2_deckUp8m.jpg", quality=90)
        saved_frames.append(str(FRAMES_DIR / "h5d_t0_h6b_tierB_shot2_deckUp8m.jpg"))
        delta_b_s2_up = rep_b_s2_up["coastDownloadBytes"] - rep_c_s2_up["coastDownloadBytes"]

        deck_up_t0_ok = (
            delta_c_s1_up == EXPECTED_H6B_TIERC_S1_UP8M_720P_BYTES
            and diff_c_s1_up["mae"] == 0.0
            and diff_c_s1_up["max_rgb_diff"] == 0
            and delta_c_s2_up == EXPECTED_H6B_TIERC_S2_UP8M_720P_BYTES
            and diff_c_s2_up["mae"] == 0.0
            and diff_c_s2_up["max_rgb_diff"] == 0
            and delta_b_s2_up == EXPECTED_H6B_TIERB_S2_UP8M_720P_BYTES
            and diff_b_s2_up["mae"] == 0.0
            and diff_b_s2_up["max_rgb_diff"] == 0
            and rep_b_s2_up["orbitalGlbDownloadBytes"] == 0
        )

        # Jump to Tier 1 Global: state preserved & STILL 0 orbital GLBs!
        drv.navigate_to_tier("tier1_global")
        fbs_t1 = drv.get_facility_build_state()
        rep_t1_sync = drv.get_loading_report()
        t1_sync_ok = (
            fbs_t1["coastDeckState"] == "upgraded_26_5m"
            and fbs_t1["orbitCladdingState"] == "seg5_ochre_upgrade"
            and rep_t1_sync["orbitalGlbDownloadBytes"] == 0
            and rep_t1_sync["gpuHandles"]["livePrototypes"] == 0
        )

        # Jump to Tier 2 Approach (key_1800m): triggers cold Stage 2 4-phase profiler + ochre GLB on demand!
        drv.set_state({"tier2Preset": "key_1800m"})
        nav_t2 = drv.navigate_to_tier("tier2_approach")
        t2_breakdown = drv.get_tier2_breakdown()
        t2_audit = drv.get_cladding_and_climber_audit()
        fbs_t2 = drv.get_facility_build_state()
        drv.capture_canvas_rgb("h5d_t2_approach_seg5_ochre.png")
        saved_frames.append(str(FRAMES_DIR / "h5d_t2_approach_seg5_ochre.png"))

        t2_ochre_and_prof_ok = (
            t2_breakdown.get("measured") is True
            and float(t2_breakdown.get("totalTier2FirstEntryMs") or 0.0) > 0.0
            and float(t2_breakdown.get("networkFetchMs") or 0.0) > 0.0
            and float(t2_breakdown.get("shaderCompileMs") or 0.0) > 0.0
            and (t2_audit.get("claddingOverrides") or {}).get("seg_5") == "cladding_ochre_service_v1"
            and t2_audit.get("ochreInPrototypeCache") is True
            and fbs_t2["coastDeckState"] == "upgraded_26_5m"
            and fbs_t2["orbitCladdingState"] == "seg5_ochre_upgrade"
        )

        # Jump to Tier 3 Local (tLocal = 4.60 s, paused, RingAuto ready)
        drv.set_state({
            "activeTier": "tier3_local",
            "tLocal": 4.6,
            "camera": "cam_scale_tracking_10s",
            "ringStructMode": "RingAuto",
            "transportPlaying": False,
        })
        drv.wait_for_ring_ready(15000)
        tel_mc_before = drv.render_now()
        t3_audit_before = drv.get_cladding_and_climber_audit()
        fbs_t3_before = drv.get_facility_build_state()
        img_mc_before = drv.capture_canvas_rgb("h5d_t3_midcross_before.png")
        saved_frames.append(str(FRAMES_DIR / "h5d_t3_midcross_before.png"))

        # Paused round-trip: Tier 3 (4.60 s) -> Tier 0 Coast -> Tier 3
        drv.navigate_to_tier("tier0_coast", {"coastShot": "coast_establishing", "coastQualityTier": "C"})
        tel_mc_coast = drv.get_telemetry()
        fbs_mc_coast = drv.get_facility_build_state()

        drv.navigate_to_tier("tier3_local")
        drv.wait_for_ring_ready(15000)
        tel_mc_after = drv.render_now()
        t3_audit_after = drv.get_cladding_and_climber_audit()
        fbs_mc_after = drv.get_facility_build_state()
        img_mc_after = drv.capture_canvas_rgb("h5d_t3_midcross_after.png")
        saved_frames.append(str(FRAMES_DIR / "h5d_t3_midcross_after.png"))
        mc_diff = compute_image_diff(img_mc_before, img_mc_after)

        # Live clock round-trip: playTransport() at t=4.60 -> Tier 0 Coast -> wait 420ms -> Tier 3 -> pause
        drv.set_state({"activeTier": "tier3_local", "tLocal": 4.6, "transportPlaying": False})
        drv.play_transport()
        drv.navigate_to_tier("tier0_coast", {"coastShot": "coast_establishing", "coastQualityTier": "C"})
        p_main.wait_for_timeout(420)
        tel_live_coast = drv.get_telemetry()
        drv.navigate_to_tier("tier3_local")
        drv.pause_transport()
        tel_live_t3 = drv.render_now()
        t3_audit_live = drv.get_cladding_and_climber_audit()
        fbs_live_t3 = drv.get_facility_build_state()

        midcross_ok = (
            (t3_audit_before.get("claddingOverrides") or {}).get("seg_5") == "cladding_ochre_service_v1"
            and fbs_t3_before["coastDeckState"] == "upgraded_26_5m"
            and fbs_mc_coast["coastDeckState"] == "upgraded_26_5m"
            and fbs_mc_coast["orbitCladdingState"] == "seg5_ochre_upgrade"
            and abs(float(tel_mc_coast["t"]) - 4.6) < 1e-4
            and abs(float(tel_mc_coast["y"]) - (-1.8065)) < 0.05
            and mc_diff["max_rgb_diff"] == 0
            and t3_audit_after["inCurrentInstances"] == 1
            and t3_audit_after["inEvalClimberInstances"] == 1
            and fbs_mc_after["coastDeckState"] == "upgraded_26_5m"
            and fbs_mc_after["orbitCladdingState"] == "seg5_ochre_upgrade"
            and float(tel_live_coast["t"]) > 4.6
            and float(tel_live_t3["t"]) > 4.65
            and float(tel_live_t3["y"]) > -1.5
            and t3_audit_live["inCurrentInstances"] == 1
            and t3_audit_live["inEvalClimberInstances"] == 1
            and fbs_live_t3["coastDeckState"] == "upgraded_26_5m"
            and fbs_live_t3["orbitCladdingState"] == "seg5_ochre_upgrade"
        )

        # Capture Tier 3 Crossing t=4.8s & Docked Hold t=9.6s
        drv.set_state({"activeTier": "tier3_local", "tLocal": 4.8, "ringStructMode": "RingAuto", "transportPlaying": False})
        aud_t48 = drv.wait_for_ring_ready(15000)
        drv.render_now()
        w_t48 = compact_ring_weights(aud_t48["perRingTable"])
        ring0_w_t48 = (w_t48.get("ring_0") or {}).get("effectiveWeight", 0.0)
        drv.capture_canvas_rgb("h5d_t3_cross_t48.png")
        saved_frames.append(str(FRAMES_DIR / "h5d_t3_cross_t48.png"))

        drv.set_state({"activeTier": "tier3_local", "tLocal": 9.6, "ringStructMode": "RingAuto", "transportPlaying": False})
        drv.wait_for_ring_ready(15000)
        tel_t96 = drv.render_now()
        drv.capture_canvas_rgb("h5d_t3_dock_t96.png")
        saved_frames.append(str(FRAMES_DIR / "h5d_t3_dock_t96.png"))

        t3_key_ok = (
            aud_t48["ringStructLoaded"] is True
            and aud_t48["ringStructDownloadBytes"] == EXPECTED_RING_STRUCT_BYTES
            and ring0_w_t48 >= 0.99
            and abs(float(tel_t96["y"]) - 28.0) < 1e-4
            and abs(float(tel_t96.get("brakeGapM") or 0.0)) < 1e-6
            and tel_t96["phase"] == "arrived_hold"
        )

        # Toggle orbitCladdingState default_ceramic -> seg5_ochre_upgrade cleanly on Tier 3
        drv.set_facility_build_state({"orbitCladdingState": "default_ceramic"})
        aud_ceramic = drv.get_cladding_and_climber_audit()
        drv.set_facility_build_state({"orbitCladdingState": "seg5_ochre_upgrade"})
        aud_ochre_back = drv.get_cladding_and_climber_audit()
        cladding_toggle_ok = (
            "seg_5" not in (aud_ceramic.get("claddingOverrides") or {})
            and (aud_ochre_back.get("claddingOverrides") or {}).get("seg_5") == "cladding_ochre_service_v1"
        )

        # 3 full rounds of all 4 tiers + state switches:
        # T0(C,base) -> T0(C,up8m) -> T0(B,base) -> T1 -> T2 -> T3 -> T0(C,base) x3
        # First ensure we stand cleanly on a known resident state and snapshot baseline
        drv.navigate_to_tier("tier0_coast", {"coastQualityTier": "C", "coastShot": "coast_establishing", "coastDeckState": "base_18_5m"})
        rep_pre_3rnd = drv.get_loading_report()
        gh_pre_3rnd = drv.get_gpu_handles()
        baseline_handles = int(gh_pre_3rnd["totalHandles"])
        baseline_gpu_bytes = int(gh_pre_3rnd["totalGpuBytes"])
        baseline_dl_bytes = int(rep_pre_3rnd["totalDownloadBytes"])
        peak_handles = baseline_handles
        peak_gpu_bytes = baseline_gpu_bytes

        cycle_steps: List[Tuple[str, Dict[str, Any]]] = [
            ("tier0_coast", {"coastQualityTier": "C", "coastShot": "coast_establishing", "coastDeckState": "base_18_5m"}),
            ("tier0_coast", {"coastQualityTier": "C", "coastShot": "coast_establishing", "coastDeckState": "upgraded_26_5m"}),
            ("tier0_coast", {"coastQualityTier": "B", "coastShot": "coast_establishing", "coastDeckState": "base_18_5m"}),
            ("tier1_global", {}),
            ("tier2_approach", {}),
            ("tier3_local", {}),
            ("tier0_coast", {"coastQualityTier": "C", "coastShot": "coast_establishing", "coastDeckState": "base_18_5m"}),
        ]
        round_records: List[Dict[str, Any]] = []
        all_reused = True
        zero_extra_dl = True

        for rnd in range(1, 4):
            step_rows = []
            for target_tier, nav_opts in cycle_steps:
                nr = drv.navigate_to_tier(target_tier, nav_opts)
                gh = drv.get_gpu_handles()
                rep = drv.get_loading_report()
                peak_handles = max(peak_handles, int(gh["totalHandles"]))
                peak_gpu_bytes = max(peak_gpu_bytes, int(gh["totalGpuBytes"]))
                if not nr.get("reused", False):
                    all_reused = False
                if int(nr.get("downloadDeltaBytes") or 0) != 0 or int(rep["totalDownloadBytes"]) != baseline_dl_bytes:
                    zero_extra_dl = False
                step_rows.append({
                    "target": target_tier,
                    "variantKey": nr.get("activeVariantKey") if target_tier == "tier0_coast" else None,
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
            and int(post_3rnd_gh["totalHandles"]) == baseline_handles
            and peak_gpu_bytes == baseline_gpu_bytes
            and int(post_3rnd_gh["totalGpuBytes"]) == baseline_gpu_bytes
            and int(post_3rnd_rep["totalDownloadBytes"]) == baseline_dl_bytes
        )

        drv.check_gl_error("checks_main_pre_dispose")
        dispose_records["main_4tier"] = drv.dispose_and_verify()
        error_records["main_4tier"] = drv.error_summary()
        p_main.close()
        ctx_main.close()

        check2_pass = (
            ochre_t0_iso_ok
            and deck_up_t0_ok
            and t1_sync_ok
            and t2_ochre_and_prof_ok
            and midcross_ok
            and t3_key_ok
            and cladding_toggle_ok
            and all_reused
            and zero_extra_dl
            and handles_stable_3rnd
            and bool(dispose_records["main_4tier"].get("zeroLeak"))
        )
        gates["check2_facility_build_state_sync_and_3round"] = check2_pass
        print(
            f"  -> ochreT0Iso={ochre_t0_iso_ok} deckUp={deck_up_t0_ok} T2Prof={t2_breakdown.get('totalTier2FirstEntryMs')}ms "
            f"midCrossDiff={mc_diff['max_rgb_diff']} liveT={tel_live_t3['t']:.2f}s "
            f"3rndReuse={all_reused} handles={peak_handles}/{baseline_handles} zeroLeak={dispose_records['main_4tier'].get('zeroLeak')} pass={check2_pass}",
            flush=True,
        )

        # =====================================================================
        # CHECK 3: Slow-Net (900 ms) Coast Variant Hold, Rapid Abort & CE-H5D-1 + 403
        # =====================================================================
        print("[H5d-Checks] (3/5) Slow-Net 900ms hold (base->up8m & C->B), rapid abort, CE-H5D-1 & 403...", flush=True)

        # 3a & 3b: Slow-Net 900ms base_18_5m -> upgraded_26_5m, then C -> B on same page
        ctx_3ab = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p_3ab = ctx_3ab.new_page()
        drv_3ab = H5dPageDriver(p_3ab, label="slownet_3ab_deck_and_tier")
        url_t0_slow = f"{h5d_base_url}?headless=1&w=1280&h=720&tier=tier0_coast&delay_ms=900"
        drv_3ab.goto_and_wait_ready(url_t0_slow)

        # 3a: base_18_5m -> upgraded_26_5m
        img_3a_pre = drv_3ab.capture_canvas_rgb(None)
        drv_3ab.start_facility_state_nonblocking("deck_up_slow", {"coastDeckState": "upgraded_26_5m"})
        p_3ab.wait_for_timeout(250)
        tel_3a_mid = drv_3ab.get_telemetry()
        img_3a_hold = drv_3ab.capture_canvas_rgb(None)
        diff_3a_hold = compute_image_diff(img_3a_pre, img_3a_hold)
        save_rgb_jpeg(img_3a_hold, FRAMES_DIR / "h5d_slownet_deck_hold.jpg", quality=90)
        saved_frames.append(str(FRAMES_DIR / "h5d_slownet_deck_hold.jpg"))

        res_3a_done = drv_3ab.await_nonblocking_op("deck_up_slow")
        tel_3a_landed = drv_3ab.get_telemetry()
        img_3a_landed = drv_3ab.capture_canvas_rgb(None)
        diff_3a_h6b = compute_image_diff(get_h6b_ref("C:coast_establishing:upgraded_26_5m:720p"), img_3a_landed)
        save_rgb_jpeg(img_3a_landed, FRAMES_DIR / "h5d_slownet_deck_landed.jpg", quality=90)
        saved_frames.append(str(FRAMES_DIR / "h5d_slownet_deck_landed.jpg"))

        pass_3a = (
            bool((tel_3a_mid.get("pendingLoadState") or {}).get("active")) is True
            and tel_3a_mid["coastDeckState"] == "base_18_5m"
            and diff_3a_hold["max_rgb_diff"] == 0
            and bool((res_3a_done.get("navigation") or {}).get("switched")) is True
            and tel_3a_landed["coastDeckState"] == "upgraded_26_5m"
            and diff_3a_h6b["mae"] == 0.0
            and diff_3a_h6b["max_rgb_diff"] == 0
        )

        # 3b: C -> B tier switch on same page (currently at upgraded_26_5m!)
        img_3b_pre = drv_3ab.capture_canvas_rgb(None)
        drv_3ab.start_coast_variant_nonblocking("tier_b_slow", {"tier": "B"})
        p_3ab.wait_for_timeout(250)
        tel_3b_mid = drv_3ab.get_telemetry()
        img_3b_hold = drv_3ab.capture_canvas_rgb(None)
        diff_3b_hold = compute_image_diff(img_3b_pre, img_3b_hold)

        res_3b_done = drv_3ab.await_nonblocking_op("tier_b_slow")
        tel_3b_landed = drv_3ab.get_telemetry()
        img_3b_landed = drv_3ab.capture_canvas_rgb(None)
        diff_3b_h6b = compute_image_diff(get_h6b_ref("B:coast_establishing:upgraded_26_5m:720p"), img_3b_landed)

        pass_3b = (
            bool((tel_3b_mid.get("pendingLoadState") or {}).get("active")) is True
            and tel_3b_mid["coastQualityTier"] == "C"
            and diff_3b_hold["max_rgb_diff"] == 0
            and bool((res_3b_done.get("navigation") or {}).get("switched")) is True
            and tel_3b_landed["coastQualityTier"] == "B"
            and diff_3b_h6b["mae"] == 0.0
            and diff_3b_h6b["max_rgb_diff"] == 0
        )

        drv_3ab.check_gl_error("slownet_3ab_pre_dispose")
        dispose_records["slownet_3ab_deck_and_tier"] = drv_3ab.dispose_and_verify()
        error_records["slownet_3ab_deck_and_tier"] = drv_3ab.error_summary()
        p_3ab.close()
        ctx_3ab.close()

        # 3c-1: Rapid back-and-forth abort (base -> slow upgraded -> base)
        ctx_3c1 = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p_3c1 = ctx_3c1.new_page()
        drv_3c1 = H5dPageDriver(p_3c1, label="rapid_abort_deck")
        drv_3c1.goto_and_wait_ready(url_t0_slow)
        img_3c1_ref = drv_3c1.capture_canvas_rgb(None)

        drv_3c1.start_facility_state_nonblocking("deck_stale", {"coastDeckState": "upgraded_26_5m"})
        p_3c1.wait_for_timeout(200)
        drv_3c1.set_facility_build_state({"coastDeckState": "base_18_5m"})
        p_3c1.wait_for_timeout(1300)
        res_3c1_stale = drv_3c1.await_nonblocking_op("deck_stale")
        nav_3c1_stale = (res_3c1_stale or {}).get("navigation") or {}
        tel_3c1_final = drv_3c1.get_telemetry()
        rep_3c1_final = drv_3c1.get_loading_report()
        img_3c1_final = drv_3c1.capture_canvas_rgb(None)
        diff_3c1 = compute_image_diff(img_3c1_ref, img_3c1_final)

        pass_3c1 = (
            nav_3c1_stale.get("abortedStale") is True
            and nav_3c1_stale.get("switched") is False
            and rep_3c1_final["staleHijackOccurred"] is False
            and rep_3c1_final["abortedStaleSwitches"] >= 1
            and tel_3c1_final["coastDeckState"] == "base_18_5m"
            and diff_3c1["max_rgb_diff"] == 0
        )

        # 3c-2: Rapid back-and-forth abort (C -> slow B -> C) on same clean page
        img_3c2_ref = drv_3c1.capture_canvas_rgb(None)
        drv_3c1.start_coast_variant_nonblocking("tierB_stale", {"tier": "B"})
        p_3c1.wait_for_timeout(200)
        drv_3c1.set_coast_variant({"tier": "C"})
        p_3c1.wait_for_timeout(1300)
        res_3c2_stale = drv_3c1.await_nonblocking_op("tierB_stale")
        nav_3c2_stale = (res_3c2_stale or {}).get("navigation") or {}
        tel_3c2_final = drv_3c1.get_telemetry()
        rep_3c2_final = drv_3c1.get_loading_report()
        img_3c2_final = drv_3c1.capture_canvas_rgb(None)
        diff_3c2 = compute_image_diff(img_3c2_ref, img_3c2_final)

        pass_3c2 = (
            nav_3c2_stale.get("abortedStale") is True
            and nav_3c2_stale.get("switched") is False
            and rep_3c2_final["staleHijackOccurred"] is False
            and rep_3c2_final["abortedStaleSwitches"] >= 2
            and tel_3c2_final["coastQualityTier"] == "C"
            and diff_3c2["max_rgb_diff"] == 0
        )

        drv_3c1.check_gl_error("rapid_abort_3c_pre_dispose")
        dispose_records["rapid_abort_deck_and_tier"] = drv_3c1.dispose_and_verify()
        error_records["rapid_abort_deck_and_tier"] = drv_3c1.error_summary()
        p_3c1.close()
        ctx_3c1.close()

        # 3d: CE-H5D-1 Stale Coast Variant Hijack Caught
        ctx_3d = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p_3d = ctx_3d.new_page()
        drv_3d = H5dPageDriver(p_3d, label="ce_h5d1_hijack")
        url_ce = f"{h5d_base_url}?headless=1&w=1280&h=720&tier=tier0_coast&delay_ms=900&ceHijack=1"
        drv_3d.goto_and_wait_ready(url_ce)

        drv_3d.start_facility_state_nonblocking("deck_ce", {"coastDeckState": "upgraded_26_5m"})
        p_3d.wait_for_timeout(200)
        drv_3d.set_facility_build_state({"coastDeckState": "base_18_5m"})
        p_3d.wait_for_timeout(1300)
        res_3d_ce = drv_3d.await_nonblocking_op("deck_ce")
        nav_3d_ce = (res_3d_ce or {}).get("navigation") or {}
        tel_3d_final = drv_3d.get_telemetry()
        rep_3d_final = drv_3d.get_loading_report()
        img_3d_hijacked = drv_3d.capture_canvas_rgb(None)
        diff_3d_vs_up8m = compute_image_diff(get_h6b_ref("C:coast_establishing:upgraded_26_5m:720p"), img_3d_hijacked)
        save_rgb_jpeg(img_3d_hijacked, FRAMES_DIR / "h5d_ce_h5d1_hijacked.jpg", quality=90)
        saved_frames.append(str(FRAMES_DIR / "h5d_ce_h5d1_hijacked.jpg"))

        pass_3d = (
            nav_3d_ce.get("staleHijack") is True
            and rep_3d_final["staleHijackOccurred"] is True
            and rep_3d_final["staleHijackCount"] >= 1
            and tel_3d_final["coastDeckState"] == "upgraded_26_5m"
            and diff_3d_vs_up8m["mae"] == 0.0
        )

        drv_3d.check_gl_error("ce_h5d1_pre_dispose")
        dispose_records["ce_h5d1"] = drv_3d.dispose_and_verify()
        error_records["ce_h5d1"] = drv_3d.error_summary()
        p_3d.close()
        ctx_3d.close()

        check3_pass = pass_3a and pass_3b and pass_3c1 and pass_3c2 and pass_3d and fault_map_403["blocked_403"]
        gates["check3_slownet_variant_abort_and_ce_h5d1"] = check3_pass
        print(
            f"  -> 3a(deck hold={diff_3a_hold['max_rgb_diff']},MAE={diff_3a_h6b['mae']})={pass_3a} "
            f"| 3b(C->B hold={diff_3b_hold['max_rgb_diff']},MAE={diff_3b_h6b['mae']})={pass_3b} "
            f"| 3c(deck={pass_3c1},tier={pass_3c2}) | 3d(CE-H5D-1 caught={pass_3d}) | 403={fault_map_403['blocked_403']}",
            flush=True,
        )

        # =====================================================================
        # CHECK 4: Benchmark JSON Validator Negative Rejection & Parallel Shader Compile Info
        # =====================================================================
        print("[H5d-Checks] (4/5) Benchmark JSON validation (5 negative/anti-spoofing cases) & KHR_parallel_shader_compile...", flush=True)
        ctx_val = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p_val = ctx_val.new_page()
        drv_val = H5dPageDriver(p_val, label="bench_compare_validation")
        drv_val.goto_and_wait_ready(f"{h5d_base_url}?headless=1&w=1280&h=720&tier=tier1_global")

        psc_info = drv_val.get_parallel_shader_compile_info()

        # Case 1: Corrupted JSON string
        neg_1 = drv_val.import_and_validate_bench_json("{bad json")

        # Case 2: Wrong schema
        bad_schema_obj = copy.deepcopy(rtx_ref_obj)
        bad_schema_obj["schema"] = "fake_v99"
        bad_schema_obj["schemaVersion"] = "fake_v99"
        neg_2 = drv_val.import_and_validate_bench_json(bad_schema_obj)

        # Case 3: Spoofed hardware JSON (claims hardware_gpu + realHardwareGpuTested=True with SwiftShader renderer)
        spoof_obj = copy.deepcopy(rtx_ref_obj)
        spoof_obj["realHardwareGpuTested"] = True
        spoof_obj["backendClassification"]["backendClass"] = "hardware_gpu"
        spoof_obj["backendClassification"]["unmaskedRenderer"] = "ANGLE (SwiftShader)"
        spoof_obj["backendClassification"]["effectiveRenderer"] = "ANGLE (SwiftShader)"
        spoof_obj["environment"]["unmaskedRenderer"] = "ANGLE (SwiftShader)"
        spoof_obj["environment"]["effectiveRenderer"] = "ANGLE (SwiftShader)"
        neg_3 = drv_val.import_and_validate_bench_json(spoof_obj)

        # Case 4: Missing scenarios (only 2 instead of 7)
        missing_sc_obj = copy.deepcopy(rtx_ref_obj)
        missing_sc_obj["frameIntervals_raf_continuous"] = missing_sc_obj["frameIntervals_raf_continuous"][:2]
        missing_sc_obj["frameIntervals_readpixels_sync_h5b_matched"] = missing_sc_obj["frameIntervals_readpixels_sync_h5b_matched"][:2]
        neg_4 = drv_val.import_and_validate_bench_json(missing_sc_obj)

        # Case 5: Negative p50Ms (-5.0)
        neg_p50_obj = copy.deepcopy(rtx_ref_obj)
        neg_p50_obj["frameIntervals_readpixels_sync_h5b_matched"][0]["p50Ms"] = -5.0
        neg_5 = drv_val.import_and_validate_bench_json(neg_p50_obj)

        drv_val.check_gl_error("bench_val_pre_dispose")
        dispose_records["bench_compare_validation"] = drv_val.dispose_and_verify()
        error_records["bench_compare_validation"] = drv_val.error_summary()
        p_val.close()
        ctx_val.close()

        check4_pass = (
            neg_1.get("ok") is False
            and neg_2.get("ok") is False
            and neg_3.get("ok") is False
            and neg_3.get("errorCode") == "SPOOFED_HARDWARE_BACKEND"
            and neg_4.get("ok") is False
            and neg_5.get("ok") is False
            and isinstance(psc_info.get("supported"), bool)
        )
        gates["check4_bench_compare_rtx3050_and_reject_invalid"] = check4_pass
        print(
            f"  -> neg1={neg_1.get('errorCode')} neg2={neg_2.get('errorCode')} neg3={neg_3.get('errorCode')} "
            f"neg4={neg_4.get('errorCode')} neg5={neg_5.get('errorCode')} psc.supported={psc_info.get('supported')} pass={check4_pass}",
            flush=True,
        )

        # =====================================================================
        # CHECK 5: Interactive HUD Captures (Tier 1 Sync + Tier 0 H6b Sync) & 3 Fallbacks
        # =====================================================================
        print("[H5d-Checks] (5/5) Interactive HUD sync captures & untouched H5c/H5b/H4d fallback links...", flush=True)
        ctx_hud = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p_hud = ctx_hud.new_page()
        drv_hud = H5dPageDriver(p_hud, label="interactive_hud")
        hud_url = (
            f"{h5d_base_url}?tier=tier1_global&tier1U=0.0&display=display_enhanced&ringMode=RingAuto"
            "&deckState=upgraded_26_5m&claddingState=seg5_ochre_upgrade"
        )
        hud_load_ms = drv_hud.goto_and_wait_ready(hud_url)
        p_hud.wait_for_timeout(180)

        hotspot_info = p_hud.evaluate(
            """() => {
                const el = document.getElementById('globalAnchorHotspot');
                const meta = document.getElementById('anchorHotspotMeta');
                if (!el) return { exists: false };
                const r = el.getBoundingClientRect();
                return {
                    exists: true,
                    visibleClass: el.classList.contains('visible'),
                    styleLeftPx: parseFloat(el.style.left || 'NaN'),
                    styleTopPx: parseFloat(el.style.top || 'NaN'),
                    rectWidth: r.width,
                    rectHeight: r.height,
                    metaText: meta ? meta.textContent.trim() : '',
                };
            }"""
        )

        fallback_hrefs = p_hud.evaluate(
            "() => Array.from(document.querySelectorAll('a.fallback-link')).map((a) => a.getAttribute('href'))"
        )
        h5c_fb_http = check_http_status(f"http://127.0.0.1:{port}/exp_elevator_h5c/web/index.html")
        h5b_fb_http = check_http_status(f"http://127.0.0.1:{port}/exp_elevator_h5b/web/index.html")
        h4d_fb_http = check_http_status(f"http://127.0.0.1:{port}/exp_elevator_h4d/web/index.html")

        hud_t1_png = FRAMES_DIR / "h5d_ui_hud_tier1_sync.png"
        p_hud.screenshot(path=str(hud_t1_png))
        saved_frames.append(str(hud_t1_png))

        # Navigate interactive HUD to Tier 0 Coast (C tier, Shot 1, upgraded_26_5m)
        drv_hud.navigate_to_tier(
            "tier0_coast",
            {"coastQualityTier": "C", "coastShot": "coast_establishing", "coastDeckState": "upgraded_26_5m"},
        )
        p_hud.wait_for_timeout(180)

        t0_hud_readouts = p_hud.evaluate(
            """() => ({
                deckText: (document.getElementById('coastDeckStateVal') || {}).textContent || '',
                orbitCladdingEcho: (document.getElementById('coastOrbitCladdingEcho') || {}).textContent || '',
                gradeBadge: (document.getElementById('coastGradeBadge') || {}).textContent || '',
                statusBadge: (document.getElementById('coastStatusBadge') || {}).textContent || '',
            })"""
        )

        hud_t0_png = FRAMES_DIR / "h5d_ui_hud_tier0_h6b_sync.png"
        p_hud.screenshot(path=str(hud_t0_png))
        saved_frames.append(str(hud_t0_png))

        drv_hud.check_gl_error("interactive_hud_pre_dispose")
        dispose_records["interactive_hud"] = {**drv_hud.dispose_and_verify(), "hud_load_ms": hud_load_ms}
        error_records["interactive_hud"] = drv_hud.error_summary()
        p_hud.close()
        ctx_hud.close()

        meta_txt = str(hotspot_info.get("metaText") or "")
        hotspot_ok = (
            hotspot_info.get("exists") is True
            and hotspot_info.get("visibleClass") is True
            and hotspot_info.get("rectWidth", 0) > 10
            and hotspot_info.get("rectHeight", 0) > 10
            and abs(float(hotspot_info.get("styleLeftPx", -999)) - 640.0) <= 5.0
            and abs(float(hotspot_info.get("styleTopPx", -999)) - 508.8) <= 6.0
            and "26.5" in meta_txt
            and ("seg_5" in meta_txt or "赭金" in meta_txt)
        )
        t0_hud_ok = (
            "26.5" in str(t0_hud_readouts.get("deckText") or "")
            and ("seg_5" in str(t0_hud_readouts.get("orbitCladdingEcho") or "") or "赭金" in str(t0_hud_readouts.get("orbitCladdingEcho") or ""))
        )
        fallback_links_ok = (
            "/exp_elevator_h5c/web/index.html" in fallback_hrefs
            and "/exp_elevator_h5b/web/index.html" in fallback_hrefs
            and "/exp_elevator_h4d/web/index.html" in fallback_hrefs
            and h5c_fb_http["status"] == 200
            and h5b_fb_http["status"] == 200
            and h4d_fb_http["status"] == 200
        )

        check5_pass = hotspot_ok and t0_hud_ok and fallback_links_ok and hud_t1_png.is_file() and hud_t0_png.is_file()
        gates["check5_interactive_hud_and_fallbacks"] = check5_pass
        print(
            f"  -> hotspot={hotspot_ok}({meta_txt}) t0Hud={t0_hud_ok} "
            f"fallbacks(H5c={h5c_fb_http['status']},H5b={h5b_fb_http['status']},H4d={h4d_fb_http['status']})={fallback_links_ok}",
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
            f"[H5d-Checks] All 5 check groups completed in {checks_elapsed_s:.2f}s -> "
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
            "h6b_dir": str(h6b_dir) if h6b_dir else None,
            "hw_bench_dir": str(hw_bench_dir) if hw_bench_dir else None,
            "gates": gates,
            "environment": env_info,
            "check1_h6b_hotswap_and_1080p_lazy": {
                "boot": {
                    "initialBootDownloadBytes": rep_boot["initialBootDownloadBytes"],
                    "glbRequests": len(glb_reqs_boot),
                    "h6bPngRequests": len(h6b_reqs_boot),
                    "h4cRingRequests": len(h4c_reqs_boot),
                    "livePrototypes": rep_boot["gpuHandles"]["livePrototypes"],
                    "draws": tel_boot["drawCalls"],
                    "anchorProjection": anchor_proj,
                    "pass": boot_ok,
                },
                "tierC_shot1_base_720p": {
                    "clickHit": click_res.get("hit"),
                    "coastQualityTier": tel_c_s1["coastQualityTier"],
                    "coastDownloadBytes": rep_c_s1["coastDownloadBytes"],
                    "hero1080pDownloadBytes": _hero1080p_bytes(rep_c_s1),
                    "orbitalGlbDownloadBytes": rep_c_s1["orbitalGlbDownloadBytes"],
                    "glbRequests": len(glb_reqs_c_s1),
                    "livePrototypes": rep_c_s1["gpuHandles"]["livePrototypes"],
                    "srgbFidelityVsH6b": diff_c_s1,
                    "pass": c_s1_ok,
                },
                "tierC_shot2_base_720p": {
                    "incrementalBytes": delta_c_s2,
                    "hero1080pDownloadBytes": _hero1080p_bytes(rep_c_s2),
                    "orbitalGlbDownloadBytes": rep_c_s2["orbitalGlbDownloadBytes"],
                    "srgbFidelityVsH6b": diff_c_s2,
                    "pass": c_s2_ok,
                },
                "tierB_shot1_base_720p": {
                    "incrementalBytes": delta_b_s1,
                    "hero1080pDownloadBytes": _hero1080p_bytes(rep_b_s1),
                    "orbitalGlbDownloadBytes": rep_b_s1["orbitalGlbDownloadBytes"],
                    "srgbFidelityVsH6b": diff_b_s1,
                    "pass": b_s1_ok,
                },
                "tierB_shot2_base_720p": {
                    "incrementalBytes": delta_b_s2,
                    "hero1080pDownloadBytes": _hero1080p_bytes(rep_b_s2),
                    "orbitalGlbDownloadBytes": rep_b_s2["orbitalGlbDownloadBytes"],
                    "srgbFidelityVsH6b": diff_b_s2,
                    "pass": b_s2_ok,
                },
                "hero_1080p_lazy_and_release": {
                    "hero1080pBytesBeforeToggle": hero_bytes_before_1080p,
                    "incremental1080pBytes": delta_1080p_bytes,
                    "hero1080pDownloadBytesAfterToggle": hero_bytes_with_1080p,
                    "orbitalGlbDownloadBytes": rep_with_1080p["orbitalGlbDownloadBytes"],
                    "handlesBefore1080p": handles_before_1080p,
                    "handlesWith1080p": handles_with_1080p,
                    "handlesAfterRelease1080p": handles_after_rel,
                    "vramBefore1080p": vram_before_1080p,
                    "vramAfterRelease1080p": vram_after_rel,
                    "released1080pTexCount": released_1080p_count,
                    "coast1080pTexHandlesAfterRelease": coast_1080p_handles_after,
                    "native1080pSrgbFidelityVsH6b": diff_c_s1_1080p,
                    "pass": hero1080p_ok,
                },
                "pass": check1_pass,
            },
            "check2_facility_build_state_sync_and_3round": {
                "orbit_cladding_on_tier0_zero_glb": {
                    "facilityBuildState": fbs_after_ochre_t0,
                    "orbitalGlbDownloadBytes": rep_after_ochre_t0["orbitalGlbDownloadBytes"],
                    "glbRequests": len(glb_reqs_ochre_t0),
                    "pass": ochre_t0_iso_ok,
                },
                "coast_deck_upgraded_26_5m": {
                    "tierC_shot1_deltaBytes": delta_c_s1_up,
                    "tierC_shot1_srgbDiff": diff_c_s1_up,
                    "tierC_shot2_deltaBytes": delta_c_s2_up,
                    "tierC_shot2_srgbDiff": diff_c_s2_up,
                    "tierB_shot2_deltaBytes": delta_b_s2_up,
                    "tierB_shot2_srgbDiff": diff_b_s2_up,
                    "orbitalGlbDownloadBytes": rep_b_s2_up["orbitalGlbDownloadBytes"],
                    "pass": deck_up_t0_ok,
                },
                "tier1_sync_preserved": {
                    "facilityBuildState": fbs_t1,
                    "orbitalGlbDownloadBytes": rep_t1_sync["orbitalGlbDownloadBytes"],
                    "pass": t1_sync_ok,
                },
                "tier2_cold_entry_and_ochre_applied": {
                    "firstValidFrameWaitMs": nav_t2["firstValidFrameWaitMs"],
                    "tier2ColdEntryBreakdown": t2_breakdown,
                    "claddingAudit": t2_audit,
                    "facilityBuildState": fbs_t2,
                    "pass": t2_ochre_and_prof_ok,
                },
                "tier3_midcross_roundtrip_and_live_clock": {
                    "before_t": tel_mc_before["t"],
                    "before_y": tel_mc_before["y"],
                    "during_coast_t": tel_mc_coast["t"],
                    "during_coast_y": tel_mc_coast["y"],
                    "during_coast_facilityBuildState": fbs_mc_coast,
                    "paused_before_vs_after_diff": mc_diff,
                    "climberAuditPaused": t3_audit_after,
                    "live_during_coast_t": tel_live_coast["t"],
                    "live_returned_t3_t": tel_live_t3["t"],
                    "live_returned_t3_y": tel_live_t3["y"],
                    "climberAuditLive": t3_audit_live,
                    "live_facilityBuildState": fbs_live_t3,
                    "pass": midcross_ok,
                },
                "tier3_crossing_t48_and_dock_t96": {
                    "ring0_effectiveWeight_t48": ring0_w_t48,
                    "ringStructDownloadBytes": aud_t48["ringStructDownloadBytes"],
                    "dock_y": tel_t96["y"],
                    "dock_brakeGapM": tel_t96.get("brakeGapM"),
                    "dock_phase": tel_t96["phase"],
                    "pass": t3_key_ok,
                },
                "cladding_toggle_ceramic_and_back": {
                    "afterDefaultCeramic": aud_ceramic.get("claddingOverrides"),
                    "afterSeg5OchreBack": aud_ochre_back.get("claddingOverrides"),
                    "pass": cladding_toggle_ok,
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
            "check3_slownet_variant_abort_and_ce_h5d1": {
                "step3a_slownet_base_to_up8m": {
                    "midPendingActive": bool((tel_3a_mid.get("pendingLoadState") or {}).get("active")),
                    "midCoastDeckState": tel_3a_mid["coastDeckState"],
                    "holdMaxRgbDiff": diff_3a_hold["max_rgb_diff"],
                    "landedCoastDeckState": tel_3a_landed["coastDeckState"],
                    "landedMaeVsH6bUp8m": diff_3a_h6b["mae"],
                    "pass": pass_3a,
                },
                "step3b_slownet_C_to_B": {
                    "midPendingActive": bool((tel_3b_mid.get("pendingLoadState") or {}).get("active")),
                    "midCoastQualityTier": tel_3b_mid["coastQualityTier"],
                    "holdMaxRgbDiff": diff_3b_hold["max_rgb_diff"],
                    "landedCoastQualityTier": tel_3b_landed["coastQualityTier"],
                    "landedMaeVsH6bTierB": diff_3b_h6b["mae"],
                    "pass": pass_3b,
                },
                "step3c_rapid_abort_deck": {
                    "abortedStale": nav_3c1_stale.get("abortedStale"),
                    "staleHijackOccurred": rep_3c1_final["staleHijackOccurred"],
                    "finalCoastDeckState": tel_3c1_final["coastDeckState"],
                    "finalMaxRgbDiff": diff_3c1["max_rgb_diff"],
                    "pass": pass_3c1,
                },
                "step3c_rapid_abort_tier": {
                    "abortedStale": nav_3c2_stale.get("abortedStale"),
                    "staleHijackOccurred": rep_3c2_final["staleHijackOccurred"],
                    "finalCoastQualityTier": tel_3c2_final["coastQualityTier"],
                    "finalMaxRgbDiff": diff_3c2["max_rgb_diff"],
                    "pass": pass_3c2,
                },
                "step3d_ce_h5d1_hijack": {
                    "staleHijack": nav_3d_ce.get("staleHijack"),
                    "staleHijackOccurred": rep_3d_final["staleHijackOccurred"],
                    "staleHijackCount": rep_3d_final["staleHijackCount"],
                    "finalCoastDeckState": tel_3d_final["coastDeckState"],
                    "caughtAutomatically": pass_3d,
                    "pass": pass_3d,
                },
                "forbidden_fault_map_403": fault_map_403,
                "pass": check3_pass,
            },
            "check4_bench_compare_rtx3050_and_reject_invalid": {
                "parallelShaderCompile": psc_info,
                "negative_cases": {
                    "case1_corrupted_json": neg_1,
                    "case2_wrong_schema": neg_2,
                    "case3_spoofed_hardware_swiftshader": neg_3,
                    "case4_missing_scenarios": neg_4,
                    "case5_negative_p50ms": neg_5,
                },
                "pass": check4_pass,
            },
            "check5_interactive_hud_and_fallbacks": {
                "hotspot": hotspot_info,
                "tier0HudReadouts": t0_hud_readouts,
                "fallbackHrefs": fallback_hrefs,
                "fallbackH5cHttp": h5c_fb_http,
                "fallbackH5bHttp": h5b_fb_http,
                "fallbackH4dHttp": h4d_fb_http,
                "hudTier1SyncPng": str(hud_t1_png),
                "hudTier0H6bSyncPng": str(hud_t0_png),
                "pass": check5_pass,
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
# 4. Phase 2 (`--phase bench`): Solo `?bench=1` + Live RTX 3050 Archive Compare
# =============================================================================


def validate_h5d_bench_report_schema(report: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
    if not isinstance(report, dict):
        return False, {"error": "Bench report is not a JSON object"}

    raf_rows = report.get("frameIntervals_raf_continuous")
    sync_rows = report.get("frameIntervals_readpixels_sync_h5b_matched")
    backend_cls = report.get("backendClassification") or {}
    compile_obj = report.get("shaderCompileMs") or {}
    load_waits = report.get("progressiveLoadWaitsMs")
    vram_life = report.get("vramAndHandleLifecycle") or {}
    h5d_diag = report.get("h5dDiagnostics") or {}
    psc = h5d_diag.get("parallelShaderCompile") or {}
    t2_bd = h5d_diag.get("tier2ColdEntryBreakdown") or {}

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
        "h5dDiagnostics_parallelShaderCompile_present": isinstance(psc.get("supported"), bool),
        "h5dDiagnostics_tier2ColdEntryBreakdown_measured": (
            t2_bd.get("measured") is True
            and float(t2_bd.get("totalTier2FirstEntryMs") or 0.0) > 0.0
            and float(t2_bd.get("networkFetchMs") or 0.0) >= 0.0
            and float(t2_bd.get("shaderCompileMs") or 0.0) > 0.0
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
    h5d_base_url: str,
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    bench_url = f"{h5d_base_url}?bench=1&w=1280&h=720&benchFrames=6&syncRounds=2&syncFrames=5"
    print(f"[H5d-Bench] Launching solo ?bench=1 run: {bench_url}", flush=True)

    browser = pw.chromium.launch(headless=True, args=CHROMIUM_ARGS)
    try:
        ctx = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        page = ctx.new_page()
        page.set_default_timeout(480000)
        drv = H5dPageDriver(page, label="solo_gpu_bench")

        cold_ms = drv.goto_and_wait_ready(bench_url, timeout_ms=60000)

        # Wait up to 480s with ZERO Playwright IPC perturbation during the solo benchmark
        try:
            page.wait_for_function(
                "() => Boolean((window.__ELEVATOR_H5D__ && window.__ELEVATOR_H5D__.getLastBenchReport()) || window.__h5dBenchError)",
                timeout=480000,
            )
        except Exception as exc:
            diag = {}
            try:
                diag = page.evaluate(
                    """() => ({
                        err: window.__h5dBenchError || null,
                        prog: (document.getElementById('benchProgress') && document.getElementById('benchProgress').textContent) || '',
                        boot: (document.getElementById('bootStatus') && document.getElementById('bootStatus').textContent) || ''
                    })"""
                )
            except Exception:
                pass
            raise RuntimeError(
                f"H5d ?bench=1 wait failed ({exc}); diag={diag}; errors={drv.error_summary()}"
            ) from exc
        bench_err = page.evaluate("() => window.__h5dBenchError || null")
        if bench_err:
            raise RuntimeError(f"H5d ?bench=1 failed inside browser: {bench_err}")

        page.evaluate(
            "async () => { if (window.__ELEVATOR_H5D__.benchPromise) await window.__ELEVATOR_H5D__.benchPromise; }"
        )

        report = page.evaluate("() => window.__ELEVATOR_H5D__.getLastBenchReport()")
        schema_ok, schema_details = validate_h5d_bench_report_schema(report)

        # Invoke live UI RTX 3050 Archive Compare against the freshly measured SwiftShader baseline!
        comparison = drv.load_rtx3050_archive_and_compare()
        compare_ok = (
            isinstance(comparison, dict)
            and comparison.get("ok") is True
            and float((comparison.get("resolutionScaling") or {}).get("pixelCountRatio") or 0.0) == 3.65
            and len(comparison.get("scenarios") or []) == 7
            and (comparison.get("imported") or {}).get("backendClass") == "hardware_gpu"
            and (comparison.get("imported") or {}).get("realHardwareGpuTested") is True
            and (comparison.get("baseline") or {}).get("backendClass") == "software_swiftshader"
        )

        # Scroll Section 4 comparison table into view and capture interactive HUD proof!
        page.evaluate(
            """() => {
                const wrap = document.getElementById('benchCompareWrap') || document.getElementById('benchSummaryWrap');
                if (wrap) wrap.scrollIntoView({ block: 'center' });
            }"""
        )
        page.wait_for_timeout(180)

        hud_bench_compare_png = FRAMES_DIR / "h5d_ui_hud_bench_compare_rtx3050.png"
        page.screenshot(path=str(hud_bench_compare_png))

        drv.check_gl_error("solo_bench_pre_dispose")
        post_bench_dispose = drv.dispose_and_verify()
        err_bench = drv.error_summary()

        # Persist exported SwiftShader benchmark JSON and side-by-side RTX 3050 comparison JSON
        if isinstance(report, dict):
            report["postBenchDispose"] = post_bench_dispose
            if isinstance(report.get("vramAndHandleLifecycle"), dict):
                report["vramAndHandleLifecycle"]["postBenchDispose"] = post_bench_dispose

        BENCH_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
        BENCH_JSON_PATH.write_text(json.dumps(sanitize_json(report), indent=2) + "\n", encoding="utf-8")

        COMPARE_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
        COMPARE_JSON_PATH.write_text(json.dumps(sanitize_json(comparison), indent=2) + "\n", encoding="utf-8")

        page.close()
        ctx.close()

        bench_elapsed_s = round(time.perf_counter() - t0, 2)
        bench_pass = (
            schema_ok
            and compare_ok
            and bool(post_bench_dispose.get("zeroLeak"))
            and bool(err_bench.get("zero_unexpected_errors"))
            and hud_bench_compare_png.is_file()
        )
        print(
            f"[H5d-Bench] Completed in {bench_elapsed_s:.2f}s | schema={schema_ok} compareRtx3050={compare_ok} "
            f"zeroLeak={post_bench_dispose.get('zeroLeak')} zeroErr={err_bench.get('zero_unexpected_errors')} "
            f"-> {BENCH_JSON_PATH}",
            flush=True,
        )

        return sanitize_json({
            "bench_elapsed_s": bench_elapsed_s,
            "bench_url": bench_url,
            "cold_boot_ms": cold_ms,
            "bench_json_path": str(BENCH_JSON_PATH),
            "comparison_json_path": str(COMPARE_JSON_PATH),
            "hud_bench_compare_png": str(hud_bench_compare_png),
            "schema_validation_pass": schema_ok,
            "schema_validation_details": schema_details,
            "rtx3050_comparison_pass": compare_ok,
            "rtx3050_comparison_summary": {
                "resolutionScaling": comparison.get("resolutionScaling") if isinstance(comparison, dict) else None,
                "speedupSummary": comparison.get("speedupSummary") if isinstance(comparison, dict) else None,
                "shaderCompileComparison": comparison.get("shaderCompileComparison") if isinstance(comparison, dict) else None,
                "pairedRingAutoComparison": comparison.get("pairedRingAutoComparison") if isinstance(comparison, dict) else None,
                "hardwareCoverage": comparison.get("hardwareCoverage") if isinstance(comparison, dict) else None,
            },
            "bench_pass": bench_pass,
            "report_summary": {
                "schemaVersion": report.get("schemaVersion") if isinstance(report, dict) else None,
                "backendClassification": report.get("backendClassification") if isinstance(report, dict) else None,
                "realHardwareGpuTested": report.get("realHardwareGpuTested") if isinstance(report, dict) else None,
                "shaderCompileMs": report.get("shaderCompileMs") if isinstance(report, dict) else None,
                "pairedRingAutoDelta": report.get("pairedRingAutoDelta") if isinstance(report, dict) else None,
                "progressiveLoadWaitsMs": report.get("progressiveLoadWaitsMs") if isinstance(report, dict) else None,
                "vramAndHandleLifecycle": report.get("vramAndHandleLifecycle") if isinstance(report, dict) else None,
                "h5dDiagnostics": report.get("h5dDiagnostics") if isinstance(report, dict) else None,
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
    h6b_dir: Optional[Path],
    hw_bench_dir: Optional[Path],
) -> Tuple[Dict[str, Any], bool]:
    gates = dict(checks_data["gates"])
    gates["gpu_bench_schema_h5d_diagnostics_and_matched_draws"] = bool(bench_data["schema_validation_pass"])
    gates["gpu_bench_rtx3050_live_comparison"] = bool(bench_data["rtx3050_comparison_pass"])
    gates["gpu_bench_post_dispose_zero_leak"] = bool(bench_data["postBenchDispose"]["zeroLeak"])
    gates["gpu_bench_zero_unexpected_errors"] = bool(bench_data["errors"]["zero_unexpected_errors"])

    overall_pass = all(gates.values())
    total_elapsed_s = round(
        float(checks_data["checks_elapsed_s"]) + float(bench_data["bench_elapsed_s"]), 2
    )

    saved_all_frames = list(checks_data.get("saved_frames") or [])
    if bench_data.get("hud_bench_compare_png"):
        saved_all_frames.append(str(bench_data["hud_bench_compare_png"]))

    report = sanitize_json({
        "schema_version": "1.0.0",
        "experiment_id": "H5D_COAST_SWAP_AND_STATE_SYNC",
        "task_id": "04-H5d-CoastSwapAndStateSync",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "port": port,
        "h4c_dir": str(h4c_dir) if h4c_dir else None,
        "h5_dir": str(h5_dir) if h5_dir else None,
        "h6_dir": str(h6_dir) if h6_dir else None,
        "h6b_dir": str(h6b_dir) if h6b_dir else None,
        "hw_bench_dir": str(hw_bench_dir) if hw_bench_dir else None,
        "total_elapsed_s": total_elapsed_s,
        "checks_elapsed_s": checks_data["checks_elapsed_s"],
        "bench_elapsed_s": bench_data["bench_elapsed_s"],
        "overall_pass": overall_pass,
        "gates": gates,
        "environment": checks_data["environment"],
        "check1_h6b_hotswap_and_1080p_lazy": checks_data["check1_h6b_hotswap_and_1080p_lazy"],
        "check2_facility_build_state_sync_and_3round": checks_data["check2_facility_build_state_sync_and_3round"],
        "check3_slownet_variant_abort_and_ce_h5d1": checks_data["check3_slownet_variant_abort_and_ce_h5d1"],
        "check4_bench_compare_rtx3050_and_reject_invalid": checks_data["check4_bench_compare_rtx3050_and_reject_invalid"],
        "check5_interactive_hud_and_fallbacks": checks_data["check5_interactive_hud_and_fallbacks"],
        "gpu_bench_swiftshader_and_rtx3050_compare": bench_data,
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

    print(f"\n=== H5d Evaluation Summary ({total_elapsed_s:.2f}s) ===", flush=True)
    for k, v in gates.items():
        print(f"  [{'PASS' if v else 'FAIL'}] {k}", flush=True)
    print(f"  H5d OVERALL: {'PASS' if overall_pass else 'FAIL'} -> {EVAL_REPORT_PATH}", flush=True)
    return report, overall_pass


# =============================================================================
# 6. CLI Entry Point
# =============================================================================


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Starfire H5d Automated H6b Coast Swap, State Sync & GPU Compare Evaluation Harness"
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
        default=8184,
        help="Local HTTP port for exp_elevator_h5d/web/serve.py (default: 8184)",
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
    ap.add_argument(
        "--h6b-dir",
        default=None,
        help="Optional read-only exp_elevator_h6b path (auto-discovered matching serve.py if omitted)",
    )
    ap.add_argument(
        "--hw-bench-dir",
        default=None,
        help="Optional read-only exp_gpu_bench_hw path (auto-discovered matching serve.py if omitted)",
    )
    args = ap.parse_args()

    h4c_dir = resolve_h4c_dir(args.h4c_dir)
    h5_dir = resolve_h5_dir(args.h5_dir)
    h6_dir = resolve_h6_dir(args.h6_dir)
    h6b_dir = resolve_h6b_dir(args.h6b_dir)
    hw_bench_dir = resolve_hw_bench_dir(args.hw_bench_dir)

    server_proc = start_local_server(
        args.port,
        h4c_dir=h4c_dir,
        h5_dir=h5_dir,
        h6_dir=h6_dir,
        h6b_dir=h6b_dir,
        hw_bench_dir=hw_bench_dir,
    )
    h5d_base_url = f"http://127.0.0.1:{args.port}/exp_elevator_h5d/web/index.html"

    try:
        with sync_playwright() as pw:
            if args.phase == "checks":
                checks_data = run_checks(
                    pw, h5d_base_url, args.port, h4c_dir, h5_dir, h6_dir, h6b_dir, hw_bench_dir
                )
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
                bench_data = run_bench(pw, h5d_base_url)
                _, ok = assemble_eval_report(
                    checks_data,
                    bench_data,
                    args.port,
                    h4c_dir,
                    h5_dir,
                    h6_dir,
                    h6b_dir,
                    hw_bench_dir,
                )
                try:
                    CHECKS_CACHE_PATH.unlink()
                except OSError:
                    pass
                return 0 if ok else 1

            # --phase all
            checks_data = run_checks(
                pw, h5d_base_url, args.port, h4c_dir, h5_dir, h6_dir, h6b_dir, hw_bench_dir
            )
            bench_data = run_bench(pw, h5d_base_url)
            _, ok = assemble_eval_report(
                checks_data,
                bench_data,
                args.port,
                h4c_dir,
                h5_dir,
                h6_dir,
                h6b_dir,
                hw_bench_dir,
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
