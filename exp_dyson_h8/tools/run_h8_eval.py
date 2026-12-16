#!/usr/bin/env python3
"""
Starfire Experiment H8 (04-H8-DysonSectorAndFarLod) — Automated Verification & Solo Benchmark Harness.

Verifies:
  1. Scale tiers S1 (512) / S2 (2,048) / S3 (8,192) across Views A/B/C with hard budgets
     (drawCalls <= 8, maxTextureUnitsUsed <= 16, gl.getError() == 0), localized single-sector
     gl.bufferSubData updates (24,576 B in S2, 32,784 B in S3, 0 B untouched sectors, 0 VBO/VAO
     rebuilds), and CE-H8-2 naive VBO leak detection + cleanup.
  2. Far View A (Dist=14.0, 8,192 instances) LOD 2 merged band shell vs full LOD 0 geometry
     macroscopic consistency (~853x triangle reduction) + 24-frame orbital rotation temporal
     shimmer audit proving CE-H8-1 (LOD OFF + Distance AA OFF) exhibits elevated high-frequency
     flicker vs Healthy (LOD ON + Distance AA ON), saved to deliverables/h8_shimmer_temporal_audit.json.
  3. Monotonic navigationToken stale view-switch abort + 3-round all-view/tier/sector-edit
     zero handle growth + disposeAndVerify() zero leak.
  4. Interactive non-headless HUD captures (Views A/B/C), untouched H5e fallback HTTP 200,
     forbidden H4c fault-map HTTP 403 guard, and KHR_parallel_shader_compile diagnostics.
  5. Solo ?bench=1 dual-methodology GPU benchmark (6 Dyson scenarios + single-sector
     gl.bufferSubData micro-benchmark + forward-compatible h5c_gpu_bench_report_v1 JSON).

Pure Python 3.12 + Playwright + Pillow (ZERO numpy/scipy dependency).
Strictly operates inside exp_dyson_h8/ without modifying any upstream directories.

CLI:
  --phase checks : Runs checks 1..4, writes deliverables/h8_shimmer_temporal_audit.json,
                   check frames under deliverables/frames/, and temporary
                   deliverables/_h8_checks_cache.json.
  --phase bench  : Runs SOLO ?bench=1&w=1280&h=720&benchFrames=6&syncRounds=2&syncFrames=5
                   (zero Playwright polling perturbation, 480000 ms timeout), captures
                   h8_ui_hud_bench_results.png, writes deliverables/h8_gpu_bench_swiftshader.json,
                   merges _h8_checks_cache.json into deliverables/h8_eval_report.json, and removes
                   _h8_checks_cache.json.
  --phase all    : Runs checks then bench and writes all deliverables (default).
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

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageStat
from playwright.sync_api import Page, Playwright, sync_playwright

ROOT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[2]
DELIVERABLES_DIR = ROOT_DIR / "deliverables"
FRAMES_DIR = DELIVERABLES_DIR / "frames"
CHECKS_CACHE_PATH = DELIVERABLES_DIR / "_h8_checks_cache.json"
SHIMMER_AUDIT_PATH = DELIVERABLES_DIR / "h8_shimmer_temporal_audit.json"
BENCH_JSON_PATH = DELIVERABLES_DIR / "h8_gpu_bench_swiftshader.json"
EVAL_REPORT_PATH = DELIVERABLES_DIR / "h8_eval_report.json"
SPEC_PATH = ROOT_DIR / "h8_dyson_sector_spec.json"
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

EXPECTED_BENCH_SCENARIOS = (
    "dyson_s1_512_viewB",
    "dyson_s2_2048_viewB",
    "dyson_s3_8192_viewA_lodOff",
    "dyson_s3_8192_viewA_lodOn",
    "dyson_s3_8192_viewB_lodAuto",
    "dyson_s3_8192_viewC_hero",
)

EXPECTED_SAVED_FRAMES = (
    "h8_viewB_mid_s1_512.png",
    "h8_viewB_mid_s2_2048.png",
    "h8_viewB_mid_s3_8192.png",
    "h8_viewC_hero_closeup.png",
    "h8_viewB_mid_sector3_build50pct.png",
    "h8_viewB_mid_sector0_ceramic_swap.png",
    "h8_viewC_hero_ceramic_variant.png",
    "h8_viewA_far_8192_lodOn.png",
    "h8_viewA_far_8192_lodOff.png",
    "h8_viewA_ce_h8_1_shimmer_noAA.png",
    "h8_ui_hud_viewA_far.png",
    "h8_ui_hud_viewB_sector_expand.png",
    "h8_ui_hud_viewC_hero.png",
    "h8_ui_hud_bench_results.png",
)

# High-pass 3x3 Laplacian filter (centered at 128, scaled by 1/4 so +/-512 fits cleanly in uint8)
LAPLACIAN_3X3_KERNEL = ImageFilter.Kernel(
    size=(3, 3),
    kernel=(0, -1, 0, -1, 4, -1, 0, -1, 0),
    scale=4,
    offset=128,
)


# =============================================================================
# 1. JSON Sanitization, HTTP & Pure-Pillow Image Analysis Helpers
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


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(sanitize_json(payload), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def round3(v: Any) -> float:
    return round(float(v or 0.0), 3)


def round2(v: Any) -> float:
    return round(float(v or 0.0), 2)


def round4(v: Any) -> float:
    return round(float(v or 0.0), 4)


def decode_data_url_to_rgb(data_url: str) -> Image.Image:
    prefix = "base64,"
    idx = data_url.find(prefix)
    if idx < 0:
        raise ValueError("Invalid canvas data URL (missing base64 payload)")
    raw = base64.b64decode(data_url[idx + len(prefix) :])
    with Image.open(io.BytesIO(raw)) as im:
        return im.convert("RGB")


def save_rgb_png(img: Image.Image, filename: str) -> Path:
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    out = FRAMES_DIR / filename
    img.convert("RGB").save(out, format="PNG")
    return out


def compute_image_diff(img_a: Image.Image, img_b: Image.Image) -> Dict[str, Any]:
    if img_a.size != img_b.size:
        raise ValueError(f"Image size mismatch: {img_a.size} vs {img_b.size}")
    diff = ImageChops.difference(img_a, img_b)
    max_rgb_diff = int(max(mx for _, mx in diff.getextrema()))
    mae = float(sum(ImageStat.Stat(diff).mean) / 3.0)
    r, g, b = diff.split()
    max_ch = ImageChops.lighter(ImageChops.lighter(r, g), b)
    hist = max_ch.histogram()
    total_px = img_a.width * img_a.height
    return {
        "width": img_a.width,
        "height": img_a.height,
        "total_pixels": total_px,
        "mae": round(mae, 6),
        "max_rgb_diff": max_rgb_diff,
        "diff_px_gt0": int(sum(hist[1:])),
        "diff_px_gt10": int(sum(hist[11:])),
        "diff_px_gt20": int(sum(hist[21:])),
        "diff_pct_gt10": round4((sum(hist[11:]) / max(1, total_px)) * 100.0),
    }


def build_view_a_swarm_annulus_crop_and_mask(
    width: int = 1280,
    height: int = 720,
    inner_r: int = 88,
    outer_r: int = 305,
) -> Tuple[Tuple[int, int, int, int], Image.Image, int]:
    """
    Build crop box & binary L mask covering the View A Dyson swarm annulus around the central Star:
      - View A eye=(0, 4.10, 13.386), target=(0, 0, 0), Dist=14.0, fov=38 deg
      - Star R=1.0 projects to ~75 px radius centered at (640, 360) -> inner_r=88 excludes Star disk
      - Dyson Swarm R=3.2..3.63 projects to ~240..275 px radius -> outer_r=305 bounds full swarm cleanly
    """
    cx = width // 2
    cy = height // 2
    pad = outer_r + 5
    box = (max(0, cx - pad), max(0, cy - pad), min(width, cx + pad), min(height, cy + pad))
    cw = box[2] - box[0]
    ch = box[3] - box[1]
    lcx = cx - box[0]
    lcy = cy - box[1]

    mask = Image.new("L", (cw, ch), 0)
    draw = ImageDraw.Draw(mask)
    draw.ellipse((lcx - outer_r, lcy - outer_r, lcx + outer_r, lcy + outer_r), fill=255)
    draw.ellipse((lcx - inner_r, lcy - inner_r, lcx + inner_r, lcy + inner_r), fill=0)

    annulus_px = int(sum(mask.histogram()[1:]))
    return box, mask, annulus_px


def analyze_view_a_macro_appearance(
    img: Image.Image,
    crop_box: Tuple[int, int, int, int],
    annulus_mask: Image.Image,
    annulus_px: int,
) -> Dict[str, Any]:
    """
    Compute macroscopic visual readability metrics inside View A's Dyson swarm annulus:
      - mean luminance & RGB means
      - foreground swarm coverage (pixels brighter than deep-space background threshold)
      - warm sunlit vs cool shadowed quadrant balance
    """
    crop = img.crop(crop_box)
    black_rgb = Image.new("RGB", crop.size, (0, 0, 0))
    masked_rgb = ImageChops.composite(crop, black_rgb, annulus_mask)
    crop_px = crop.width * crop.height
    scale = crop_px / max(1, annulus_px)

    r_mean, g_mean, b_mean = [m * scale for m in ImageStat.Stat(masked_rgb).mean]
    luma_crop = crop.convert("L")
    masked_luma = ImageChops.composite(luma_crop, Image.new("L", crop.size, 0), annulus_mask)
    mean_luma = ImageStat.Stat(masked_luma).mean[0] * scale

    # Foreground swarm coverage: annulus pixels with luminance > 26 (deep space bg is ~6..18)
    hist_l = masked_luma.histogram()
    fg_px = int(sum(hist_l[27:]))
    fg_coverage_pct = round3((fg_px / max(1, annulus_px)) * 100.0)

    # Quadrant mean luminance (top-left, top-right, bottom-left, bottom-right inside annulus)
    hw = crop.width // 2
    hh = crop.height // 2
    quad_boxes = {
        "top_left": (0, 0, hw, hh),
        "top_right": (hw, 0, crop.width, hh),
        "bottom_left": (0, hh, hw, crop.height),
        "bottom_right": (hw, hh, crop.width, crop.height),
    }
    quad_luma: Dict[str, float] = {}
    for qname, qbox in quad_boxes.items():
        q_mask = annulus_mask.crop(qbox)
        q_px = int(sum(q_mask.histogram()[1:]))
        q_l = masked_luma.crop(qbox)
        q_area = q_l.width * q_l.height
        quad_luma[qname] = round3(ImageStat.Stat(q_l).mean[0] * (q_area / max(1, q_px)))

    return {
        "annulus_pixels": annulus_px,
        "annulus_mean_rgb": [round3(r_mean), round3(g_mean), round3(b_mean)],
        "annulus_mean_luma": round3(mean_luma),
        "annulus_warm_minus_cool_rb": round3(r_mean - b_mean),
        "foreground_swarm_pixels": fg_px,
        "foreground_swarm_coverage_pct": fg_coverage_pct,
        "quadrant_mean_luma": quad_luma,
    }


def compute_temporal_shimmer_metrics(
    frames_rgb: Sequence[Image.Image],
    crop_box: Tuple[int, int, int, int],
    annulus_mask: Image.Image,
    annulus_px: int,
) -> Dict[str, Any]:
    """
    Compute consecutive-frame temporal shimmer metrics across N orbital rotation frames
    strictly inside the Dyson swarm annulus (pure Pillow C ops, zero numpy dependency):
      - `mean_abs_frame_diff`: mean |RGB_{t+1} - RGB_t| over annulus pixels
      - `high_freq_laplacian_diff_rms`: RMS of |Laplacian(L_{t+1} - L_t)| over annulus pixels
        (removes smooth macro motion, isolating sub-pixel thin-line moire/specular flicker!)
      - `flicker_px_gt20_pct`: % of annulus pixels jumping > 20 RGB levels between 0.1s frames
      - `peak_px_diff`: max per-pixel RGB channel jump across all pairs
    """
    if len(frames_rgb) < 2:
        raise ValueError("Need at least 2 frames for temporal shimmer analysis")

    cw = crop_box[2] - crop_box[0]
    ch = crop_box[3] - crop_box[1]
    crop_px = cw * ch
    area_scale = crop_px / max(1, annulus_px)
    rms_scale = math.sqrt(area_scale)

    black_rgb = Image.new("RGB", (cw, ch), (0, 0, 0))
    black_l = Image.new("L", (cw, ch), 0)

    cropped_rgb = [im.crop(crop_box) for im in frames_rgb]
    cropped_hf = [im.convert("L").filter(LAPLACIAN_3X3_KERNEL) for im in cropped_rgb]

    pair_metrics: List[Dict[str, Any]] = []
    sum_mean_abs = 0.0
    sum_lap_rms = 0.0
    sum_flicker_pct = 0.0
    max_lap_rms = 0.0
    max_flicker_pct = 0.0
    peak_px_diff = 0

    for idx in range(len(cropped_rgb) - 1):
        # 1. Masked RGB difference over annulus
        diff_rgb = ImageChops.difference(cropped_rgb[idx], cropped_rgb[idx + 1])
        masked_diff = ImageChops.composite(diff_rgb, black_rgb, annulus_mask)
        mean_abs = (sum(ImageStat.Stat(masked_diff).mean) / 3.0) * area_scale

        r, g, b = masked_diff.split()
        max_ch = ImageChops.lighter(ImageChops.lighter(r, g), b)
        hist = max_ch.histogram()
        pair_peak = 0
        for lvl in range(255, 0, -1):
            if hist[lvl] > 0:
                pair_peak = lvl
                break
        if pair_peak > peak_px_diff:
            peak_px_diff = pair_peak

        gt20_px = int(sum(hist[21:]))
        flicker_pct = (gt20_px / max(1, annulus_px)) * 100.0

        # 2. High-frequency spatial Laplacian of temporal luminance diff:
        #    |hf_{t+1} - hf_t| * 4 == |Laplacian(L_{t+1} - L_t)|
        hf_diff = ImageChops.difference(cropped_hf[idx], cropped_hf[idx + 1])
        masked_hf_diff = ImageChops.composite(hf_diff, black_l, annulus_mask)
        lap_rms = ImageStat.Stat(masked_hf_diff).rms[0] * rms_scale * 4.0

        sum_mean_abs += mean_abs
        sum_lap_rms += lap_rms
        sum_flicker_pct += flicker_pct
        if lap_rms > max_lap_rms:
            max_lap_rms = lap_rms
        if flicker_pct > max_flicker_pct:
            max_flicker_pct = flicker_pct

        pair_metrics.append({
            "pair_index": idx,
            "mean_abs_frame_diff": round4(mean_abs),
            "high_freq_laplacian_diff_rms": round4(lap_rms),
            "flicker_px_gt20_pct": round4(flicker_pct),
            "peak_px_diff": int(pair_peak),
        })

    n_pairs = len(pair_metrics)
    return {
        "frame_count": len(frames_rgb),
        "pair_count": n_pairs,
        "annulus_pixels": annulus_px,
        "mean_abs_frame_diff": round4(sum_mean_abs / n_pairs),
        "high_freq_laplacian_diff_rms": round4(sum_lap_rms / n_pairs),
        "max_pair_laplacian_diff_rms": round4(max_lap_rms),
        "flicker_px_gt20_pct": round4(sum_flicker_pct / n_pairs),
        "max_pair_flicker_px_gt20_pct": round4(max_flicker_pct),
        "peak_px_diff": int(peak_px_diff),
        "per_pair": pair_metrics,
    }


def start_server(port: int) -> subprocess.Popen:
    cmd = [sys.executable, str(SERVE_SCRIPT), "--host", "127.0.0.1", "--port", str(port)]
    proc = subprocess.Popen(
        cmd, cwd=str(ROOT_DIR), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    probe_url = f"http://127.0.0.1:{port}/exp_dyson_h8/h8_dyson_sector_spec.json"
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


def stop_server(proc: Optional[subprocess.Popen]) -> None:
    if proc is None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=5)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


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


# =============================================================================
# 2. Playwright Driver for window.__DYSON_H8__
# =============================================================================


class DysonH8PageDriver:
    def __init__(self, page: Page, label: str = "h8") -> None:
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

    def goto_and_wait_ready(self, url: str, timeout_ms: int = 45000) -> float:
        t0 = time.perf_counter()
        self.page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        self.page.wait_for_function(
            "() => Boolean(window.__DYSON_H8__ && window.__DYSON_H8__.ready)",
            timeout=timeout_ms,
        )
        return round((time.perf_counter() - t0) * 1000.0, 2)

    def set_state(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        return self.page.evaluate("(p) => window.__DYSON_H8__.setState(p)", patch)

    def set_view(self, view_id: str, opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate("([v, o]) => window.__DYSON_H8__.setView(v, o)", [view_id, opts or {}])

    def set_scale_tier(self, tier_id: str, opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate("([t, o]) => window.__DYSON_H8__.setScaleTier(t, o)", [tier_id, opts or {}])

    def set_lod_mode(self, mode: str, opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate("([m, o]) => window.__DYSON_H8__.setLodMode(m, o)", [mode, opts or {}])

    def set_distance_aa(self, enabled: bool, opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate("([e, o]) => window.__DYSON_H8__.setDistanceAA(e, o)", [enabled, opts or {}])

    def update_sector_incremental(
        self, sector_idx: int, patch: Dict[str, Any], opts: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        return self.page.evaluate(
            "([s, p, o]) => window.__DYSON_H8__.updateSectorIncremental(s, p, o)",
            [sector_idx, patch, opts or {}],
        )

    def set_time(self, t_val: float, opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate("([t, o]) => window.__DYSON_H8__.setTime(t, o)", [t_val, opts or {}])

    def render_now(self, t_override: Optional[float] = None) -> Dict[str, Any]:
        if t_override is None:
            return self.page.evaluate("() => window.__DYSON_H8__.renderNow()")
        return self.page.evaluate("(t) => window.__DYSON_H8__.renderNow(t)", t_override)

    def get_telemetry(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__DYSON_H8__.getTelemetry()")

    def get_gpu_handles(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__DYSON_H8__.getGpuHandleStats()")

    def get_parallel_compile_diag(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__DYSON_H8__.getParallelCompileDiagnostics()")

    def simulate_naive_rebuild_leak(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__DYSON_H8__.simulateNaiveRebuildLeak()")

    def cleanup_simulated_leaks(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__DYSON_H8__.cleanupSimulatedLeaks()")

    def check_gl_error(self, tag: str = "") -> int:
        code = int(
            self.page.evaluate(
                "() => { const gl = window.__DYSON_H8__?.renderer?.gl; return gl ? gl.getError() : -1; }"
            )
        )
        if code != 0:
            self.gl_errors.append({"tag": tag, "gl_error": code})
        return code

    def capture_canvas_rgb(self) -> Image.Image:
        data_url = self.page.evaluate("() => window.__DYSON_H8__.getDataUrl('image/png')")
        return decode_data_url_to_rgb(data_url)

    def get_last_bench_report(self) -> Optional[Dict[str, Any]]:
        return self.page.evaluate("() => window.__DYSON_H8__.getLastBenchReport()")

    def dispose_and_verify(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__DYSON_H8__.disposeAndVerify()")

    def error_summary(self) -> Dict[str, Any]:
        unexpected_total = (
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
            "unexpected_error_count": unexpected_total,
            "clean": unexpected_total == 0,
        }


def launch_browser_and_context(pw: Playwright, width: int = 1280, height: int = 720):
    browser = pw.chromium.launch(headless=True, args=CHROMIUM_ARGS)
    context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1)
    return browser, context


# =============================================================================
# 3. Check 1: Scale Tiers (S1/S2/S3), Hard Draw/Sampler Budgets, Single-Sector
#             gl.bufferSubData & Counterexample CE-H8-2 Leak Guard
# =============================================================================


def run_check1_scale_and_subdata(pw: Playwright, port: int) -> Tuple[Dict[str, Any], List[str], Dict[str, Any]]:
    saved: List[str] = []
    browser, context = launch_browser_and_context(pw, 1280, 720)
    try:
        page = context.new_page()
        drv = DysonH8PageDriver(page, label="check1_scale_subdata")
        url = (
            f"http://127.0.0.1:{port}/exp_dyson_h8/web/index.html"
            "?headless=1&w=1280&h=720&view=view_b_mid&tier=S1_512&lod=auto&aa=1&beams=1&t=1.2"
        )
        boot_ms = drv.goto_and_wait_ready(url)

        # 1. Step through all 3 Scale Tiers x 3 Views verifying drawCalls <= 8, texUnits <= 16, instances, glError == 0
        tier_specs = [
            ("S1_512", 512),
            ("S2_2048", 2048),
            ("S3_8192", 8192),
        ]
        views = ("view_a_far", "view_b_mid", "view_c_hero")
        matrix_rows: List[Dict[str, Any]] = []
        max_draws_seen = 0
        max_tex_seen = 0
        all_budgets_ok = True
        all_instance_counts_ok = True

        for tier_id, expected_inst in tier_specs:
            drv.set_scale_tier(tier_id)
            for v in views:
                tel = drv.set_state({"view": v, "lod": "auto", "aa": True, "beams": True, "t": 1.2})
                gl_err = drv.check_gl_error(f"{tier_id}:{v}")
                draws = int(tel["drawCalls"])
                tex_u = int(tel["maxTextureUnitsUsed"])
                inst = int(tel["activeInstances"])
                if draws > max_draws_seen:
                    max_draws_seen = draws
                if tex_u > max_tex_seen:
                    max_tex_seen = tex_u
                if draws > 8 or tex_u > 16 or gl_err != 0:
                    all_budgets_ok = False
                if inst != expected_inst:
                    all_instance_counts_ok = False
                matrix_rows.append({
                    "tier": tier_id,
                    "view": v,
                    "activeLod": tel["activeLod"],
                    "activeInstances": inst,
                    "expectedInstances": expected_inst,
                    "drawCalls": draws,
                    "maxTextureUnitsUsed": tex_u,
                    "trianglesRendered": int(tel["trianglesRendered"]),
                    "glError": gl_err,
                })

        # 2. Capture baseline lossless PNGs at t=1.2
        drv.set_state({"tier": "S1_512", "view": "view_b_mid", "lod": "auto", "aa": True, "beams": True, "t": 1.2})
        img_s1 = drv.capture_canvas_rgb()
        save_rgb_png(img_s1, "h8_viewB_mid_s1_512.png")
        saved.append("h8_viewB_mid_s1_512.png")

        drv.set_state({"tier": "S2_2048", "view": "view_b_mid", "lod": "auto", "aa": True, "beams": True, "t": 1.2})
        img_s2 = drv.capture_canvas_rgb()
        save_rgb_png(img_s2, "h8_viewB_mid_s2_2048.png")
        saved.append("h8_viewB_mid_s2_2048.png")

        drv.set_state({"tier": "S3_8192", "view": "view_b_mid", "lod": "auto", "aa": True, "beams": True, "t": 1.2})
        img_s3 = drv.capture_canvas_rgb()
        save_rgb_png(img_s3, "h8_viewB_mid_s3_8192.png")
        saved.append("h8_viewB_mid_s3_8192.png")

        drv.set_state({"tier": "S3_8192", "view": "view_c_hero", "lod": "auto", "aa": True, "beams": True, "t": 1.2})
        img_hero_ochre = drv.capture_canvas_rgb()
        save_rgb_png(img_hero_ochre, "h8_viewC_hero_closeup.png")
        saved.append("h8_viewC_hero_closeup.png")

        # 3. Single-Sector Incremental gl.bufferSubData Audit (S2 Sector 3 buildProgress=0.50 -> 24,576 B)
        drv.set_state({"tier": "S2_2048", "view": "view_b_mid", "lod": "auto", "aa": True, "beams": True, "t": 1.2})
        handles_before_s2 = int(drv.get_gpu_handles()["totalHandles"])
        sub_s2_rec = drv.update_sector_incremental(3, {"buildProgress": 0.50})
        tel_s2_edit = drv.get_telemetry()
        handles_after_s2 = int(drv.get_gpu_handles()["totalHandles"])
        gl_err_s2 = drv.check_gl_error("subdata_s2_sec3")
        img_s2_sec3 = drv.capture_canvas_rgb()
        save_rgb_png(img_s2_sec3, "h8_viewB_mid_sector3_build50pct.png")
        saved.append("h8_viewB_mid_sector3_build50pct.png")
        diff_s2_sec3 = compute_image_diff(img_s2, img_s2_sec3)
        # Restore Sector 3 to 1.0 before S3 coating test
        drv.update_sector_incremental(3, {"buildProgress": 1.0})

        s2_subdata_ok = (
            int(sub_s2_rec["bytesUploaded"]) == 24576
            and int(tel_s2_edit["lastSubDataBytes"]) == 24576
            and int(tel_s2_edit["lastSubDataUntouchedSectorsBytes"]) == 0
            and int(tel_s2_edit["vboRebuildCount"]) == 0
            and int(tel_s2_edit["vaoRebuildCount"]) == 0
            and handles_after_s2 == handles_before_s2
            and gl_err_s2 == 0
            and diff_s2_sec3["diff_px_gt10"] > 100
        )

        # 4. Single-Sector Incremental gl.bufferSubData Audit (S3 Sector 0 ceramic coating -> 32,784 B = 8.3374%)
        drv.set_state({"tier": "S3_8192", "view": "view_b_mid", "lod": "auto", "aa": True, "beams": True, "t": 1.2})
        handles_before_s3 = int(drv.get_gpu_handles()["totalHandles"])
        sub_s3_rec = drv.update_sector_incremental(0, {"coatingVariant": 1})
        tel_s3_edit = drv.get_telemetry()
        handles_after_s3 = int(drv.get_gpu_handles()["totalHandles"])
        gl_err_s3 = drv.check_gl_error("subdata_s3_sec0_ceramic")

        img_s3_sec0_ceramic = drv.capture_canvas_rgb()
        save_rgb_png(img_s3_sec0_ceramic, "h8_viewB_mid_sector0_ceramic_swap.png")
        saved.append("h8_viewB_mid_sector0_ceramic_swap.png")
        diff_s3_sec0_mid = compute_image_diff(img_s3, img_s3_sec0_ceramic)

        drv.set_state({"tier": "S3_8192", "view": "view_c_hero", "lod": "auto", "aa": True, "beams": True, "t": 1.2})
        img_hero_ceramic = drv.capture_canvas_rgb()
        save_rgb_png(img_hero_ceramic, "h8_viewC_hero_ceramic_variant.png")
        saved.append("h8_viewC_hero_ceramic_variant.png")
        diff_hero_ceramic = compute_image_diff(img_hero_ochre, img_hero_ceramic)

        s3_subdata_ok = (
            int(sub_s3_rec["bytesUploaded"]) == 32784
            and int(tel_s3_edit["lastSubDataBytes"]) == 32784
            and int(tel_s3_edit["lastSubDataUntouchedSectorsBytes"]) == 0
            and int(tel_s3_edit["vboRebuildCount"]) == 0
            and int(tel_s3_edit["vaoRebuildCount"]) == 0
            and handles_after_s3 == handles_before_s3
            and gl_err_s3 == 0
            and diff_s3_sec0_mid["diff_px_gt10"] > 100
            and diff_hero_ceramic["diff_px_gt10"] > 500
        )

        # 5. Counterexample CE-H8-2: Naive Full-VBO Rebuild Leak Guard
        handles_before_ce2 = int(drv.get_gpu_handles()["totalHandles"])
        leak_res = drv.simulate_naive_rebuild_leak()
        handles_during_ce2 = int(drv.get_gpu_handles()["totalHandles"])
        leaked_handles = handles_during_ce2 - handles_before_ce2
        cleanup_res = drv.cleanup_simulated_leaks()
        handles_after_cleanup = int(drv.get_gpu_handles()["totalHandles"])
        ce_h8_2_caught = (
            leaked_handles > 0
            and int(leak_res["simulatedLeakCount"]) >= 1
            and int(cleanup_res["cleaned"]) >= 1
            and handles_after_cleanup == handles_before_ce2
        )

        dispose_res = drv.dispose_and_verify()
        err_sum = drv.error_summary()

        passed = (
            all_budgets_ok
            and all_instance_counts_ok
            and s2_subdata_ok
            and s3_subdata_ok
            and ce_h8_2_caught
            and bool(dispose_res["zeroLeak"])
            and err_sum["clean"]
        )

        report = {
            "passed": passed,
            "boot_ready_ms": boot_ms,
            "max_draw_calls_seen": max_draws_seen,
            "max_texture_units_seen": max_tex_seen,
            "all_budgets_ok": all_budgets_ok,
            "all_instance_counts_ok": all_instance_counts_ok,
            "tier_view_matrix": matrix_rows,
            "single_sector_subdata_s2_sector3_build50": {
                "passed": s2_subdata_ok,
                "record": sub_s2_rec,
                "handles_before": handles_before_s2,
                "handles_after": handles_after_s2,
                "visual_diff_vs_s2_base": diff_s2_sec3,
            },
            "single_sector_subdata_s3_sector0_ceramic": {
                "passed": s3_subdata_ok,
                "record": sub_s3_rec,
                "handles_before": handles_before_s3,
                "handles_after": handles_after_s3,
                "visual_diff_viewB_vs_ochre": diff_s3_sec0_mid,
                "visual_diff_viewC_vs_ochre": diff_hero_ceramic,
            },
            "ce_h8_2_naive_vbo_leak_guard": {
                "caught": ce_h8_2_caught,
                "handles_before": handles_before_ce2,
                "handles_during_leak": handles_during_ce2,
                "leaked_handles_detected": leaked_handles,
                "cleaned_buffers": int(cleanup_res["cleaned"]),
                "handles_after_cleanup": handles_after_cleanup,
            },
            "dispose": dispose_res,
            "errors": err_sum,
        }
        return report, saved, err_sum
    finally:
        context.close()
        browser.close()


# =============================================================================
# 4. Check 2: Far View A LOD 2 vs Full LOD 0 Consistency & 24-Frame Shimmer
#             Temporal Audit (Counterexample CE-H8-1)
# =============================================================================


def run_check2_far_lod_and_shimmer(
    pw: Playwright, port: int
) -> Tuple[Dict[str, Any], Dict[str, Any], List[str], Dict[str, Any]]:
    saved: List[str] = []
    browser, context = launch_browser_and_context(pw, 1280, 720)
    try:
        page = context.new_page()
        drv = DysonH8PageDriver(page, label="check2_lod_shimmer")
        url = (
            f"http://127.0.0.1:{port}/exp_dyson_h8/web/index.html"
            "?headless=1&w=1280&h=720&view=view_a_far&tier=S3_8192&lod=auto&aa=1&beams=1&t=1.2"
        )
        drv.goto_and_wait_ready(url)

        crop_box, annulus_mask, annulus_px = build_view_a_swarm_annulus_crop_and_mask(1280, 720)

        # 1. Static View A captures at t=1.2: LOD ON (LOD2), LOD OFF + AA (LOD0), CE-H8-1 (LOD OFF + AA OFF)
        tel_lod_on = drv.set_state({
            "view": "view_a_far", "tier": "S3_8192", "lod": "auto", "aa": True, "beams": True, "t": 1.2
        })
        img_lod_on = drv.capture_canvas_rgb()
        save_rgb_png(img_lod_on, "h8_viewA_far_8192_lodOn.png")
        saved.append("h8_viewA_far_8192_lodOn.png")

        tel_lod_off = drv.set_state({
            "view": "view_a_far", "tier": "S3_8192", "lod": "lod_off_full_geo", "aa": True, "beams": True, "t": 1.2
        })
        img_lod_off = drv.capture_canvas_rgb()
        save_rgb_png(img_lod_off, "h8_viewA_far_8192_lodOff.png")
        saved.append("h8_viewA_far_8192_lodOff.png")

        tel_ce_noaa = drv.set_state({
            "view": "view_a_far", "tier": "S3_8192", "lod": "lod_off_full_geo", "aa": False, "beams": True, "t": 1.2
        })
        img_ce_noaa = drv.capture_canvas_rgb()
        save_rgb_png(img_ce_noaa, "h8_viewA_ce_h8_1_shimmer_noAA.png")
        saved.append("h8_viewA_ce_h8_1_shimmer_noAA.png")

        # Macroscopic consistency between LOD ON (LOD2) vs LOD OFF (Full LOD0)
        full_diff = compute_image_diff(img_lod_on, img_lod_off)
        macro_on = img_lod_on.resize((32, 18), Image.Resampling.BOX)
        macro_off = img_lod_off.resize((32, 18), Image.Resampling.BOX)
        macro_32x18_diff = compute_image_diff(macro_on, macro_off)

        appear_lod_on = analyze_view_a_macro_appearance(img_lod_on, crop_box, annulus_mask, annulus_px)
        appear_lod_off = analyze_view_a_macro_appearance(img_lod_off, crop_box, annulus_mask, annulus_px)
        appear_ce_noaa = analyze_view_a_macro_appearance(img_ce_noaa, crop_box, annulus_mask, annulus_px)

        swarm_tris_lod_on = int(tel_lod_on["swarmDrawTriangles"])
        swarm_tris_lod_off = int(tel_lod_off["swarmDrawTriangles"])
        swarm_tri_reduction_x = round2(swarm_tris_lod_off / max(1, swarm_tris_lod_on))
        total_tri_reduction_x = round2(
            int(tel_lod_off["trianglesRendered"]) / max(1, int(tel_lod_on["trianglesRendered"]))
        )

        # 2. 24-Frame Orbital Rotation Temporal Shimmer Audit (t = 0.0 .. 2.3 s, dt = 0.10 s)
        n_frames = 24
        dt_s = 0.10
        mode_defs = [
            ("healthy_lodOn_aaOn", "auto", True, "Healthy: View A LOD 2 Merged Band + Distance AA ON"),
            ("fullGeo_lodOff_aaOn", "lod_off_full_geo", True, "Full Geo: View A 8,192 LOD 0 + Distance AA ON"),
            ("ce_h8_1_lodOff_aaOff", "lod_off_full_geo", False, "CE-H8-1: View A 8,192 LOD 0 + Distance AA OFF"),
        ]
        shimmer_modes: Dict[str, Any] = {}

        for mode_key, lod_mode, aa_on, desc in mode_defs:
            drv.set_state({
                "view": "view_a_far",
                "tier": "S3_8192",
                "lod": lod_mode,
                "aa": aa_on,
                "beams": True,
                "t": 0.0,
            })
            frames_buf: List[Image.Image] = []
            last_t = None
            for fi in range(n_frames):
                t_val = round(fi * dt_s, 3)
                last_t = drv.set_time(t_val)
                frames_buf.append(drv.capture_canvas_rgb())
            gl_err = drv.check_gl_error(f"shimmer:{mode_key}")
            metrics = compute_temporal_shimmer_metrics(frames_buf, crop_box, annulus_mask, annulus_px)
            metrics["mode_key"] = mode_key
            metrics["description"] = desc
            metrics["lod_mode"] = lod_mode
            metrics["active_lod"] = last_t["activeLod"] if last_t else None
            metrics["enable_distance_aa"] = aa_on
            metrics["draw_calls"] = int(last_t["drawCalls"]) if last_t else 0
            metrics["triangles_rendered"] = int(last_t["trianglesRendered"]) if last_t else 0
            metrics["gl_error"] = gl_err
            shimmer_modes[mode_key] = metrics

        m_healthy = shimmer_modes["healthy_lodOn_aaOn"]
        m_full_aa = shimmer_modes["fullGeo_lodOff_aaOn"]
        m_ce = shimmer_modes["ce_h8_1_lodOff_aaOff"]

        lap_ratio_ce_vs_healthy = round3(
            m_ce["high_freq_laplacian_diff_rms"] / max(1e-6, m_healthy["high_freq_laplacian_diff_rms"])
        )
        mean_diff_ratio_ce_vs_healthy = round3(
            m_ce["mean_abs_frame_diff"] / max(1e-6, m_healthy["mean_abs_frame_diff"])
        )
        flicker_ratio_ce_vs_healthy = round3(
            m_ce["flicker_px_gt20_pct"] / max(1e-6, m_healthy["flicker_px_gt20_pct"])
            if m_healthy["flicker_px_gt20_pct"] > 0
            else (999.0 if m_ce["flicker_px_gt20_pct"] > 0 else 1.0)
        )
        lap_ratio_ce_vs_full_aa = round3(
            m_ce["high_freq_laplacian_diff_rms"] / max(1e-6, m_full_aa["high_freq_laplacian_diff_rms"])
        )

        ce_h8_1_caught = (
            m_ce["high_freq_laplacian_diff_rms"] > m_healthy["high_freq_laplacian_diff_rms"] * 1.25
            and (
                m_ce["flicker_px_gt20_pct"] > m_healthy["flicker_px_gt20_pct"]
                or m_ce["mean_abs_frame_diff"] > m_healthy["mean_abs_frame_diff"] * 1.15
            )
        )

        # Verify macroscopic readability (non-empty foreground swarm & reasonable macro consistency)
        lod2_macro_ok = (
            swarm_tris_lod_on == 1920
            and swarm_tri_reduction_x >= 500.0
            and appear_lod_on["foreground_swarm_coverage_pct"] >= 8.0
            and appear_lod_off["foreground_swarm_coverage_pct"] >= 5.0
            and macro_32x18_diff["mae"] <= 28.0
        )

        dispose_res = drv.dispose_and_verify()
        err_sum = drv.error_summary()

        shimmer_audit_doc = {
            "schema_version": "1.0.0",
            "experiment_id": "H8_DYSON_SECTOR_AND_FAR_LOD",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "view_id": "view_a_far",
            "scale_tier": "S3_8192",
            "active_instances": 8192,
            "resolution": "1280x720",
            "orbital_sequence": {
                "frame_count": n_frames,
                "t_start_s": 0.0,
                "t_step_s": dt_s,
                "t_end_s": round((n_frames - 1) * dt_s, 3),
            },
            "annulus_roi": {
                "crop_box_xyxy": list(crop_box),
                "inner_radius_px": 88,
                "outer_radius_px": 305,
                "annulus_pixels": annulus_px,
            },
            "modes": shimmer_modes,
            "comparisons": {
                "ce_h8_1_vs_healthy_laplacian_rms_ratio": lap_ratio_ce_vs_healthy,
                "ce_h8_1_vs_healthy_mean_abs_diff_ratio": mean_diff_ratio_ce_vs_healthy,
                "ce_h8_1_vs_healthy_flicker_gt20_ratio": flicker_ratio_ce_vs_healthy,
                "ce_h8_1_vs_fullGeo_aaOn_laplacian_rms_ratio": lap_ratio_ce_vs_full_aa,
                "ce_h8_1_caught": ce_h8_1_caught,
            },
        }
        write_json(SHIMMER_AUDIT_PATH, shimmer_audit_doc)

        passed = (
            lod2_macro_ok
            and ce_h8_1_caught
            and bool(dispose_res["zeroLeak"])
            and err_sum["clean"]
        )

        check2_report = {
            "passed": passed,
            "lod2_macro_consistency_ok": lod2_macro_ok,
            "ce_h8_1_caught": ce_h8_1_caught,
            "lod_on_telemetry": {
                "activeLod": tel_lod_on["activeLod"],
                "drawCalls": int(tel_lod_on["drawCalls"]),
                "swarmDrawTriangles": swarm_tris_lod_on,
                "trianglesRendered": int(tel_lod_on["trianglesRendered"]),
            },
            "lod_off_telemetry": {
                "activeLod": tel_lod_off["activeLod"],
                "drawCalls": int(tel_lod_off["drawCalls"]),
                "swarmDrawTriangles": swarm_tris_lod_off,
                "trianglesRendered": int(tel_lod_off["trianglesRendered"]),
            },
            "ce_h8_1_telemetry": {
                "activeLod": tel_ce_noaa["activeLod"],
                "enableDistanceAA": bool(tel_ce_noaa["enableDistanceAA"]),
                "drawCalls": int(tel_ce_noaa["drawCalls"]),
                "trianglesRendered": int(tel_ce_noaa["trianglesRendered"]),
            },
            "swarm_triangle_reduction_x": swarm_tri_reduction_x,
            "total_triangle_reduction_x": total_tri_reduction_x,
            "lodOn_vs_lodOff_full_frame_diff": full_diff,
            "lodOn_vs_lodOff_macro_32x18_diff": macro_32x18_diff,
            "appearance": {
                "lodOn": appear_lod_on,
                "lodOff": appear_lod_off,
                "ce_h8_1_noAA": appear_ce_noaa,
            },
            "temporal_shimmer_summary": {
                "shimmer_audit_json": str(SHIMMER_AUDIT_PATH.relative_to(REPO_ROOT)),
                "healthy_lodOn_aaOn": {
                    k: m_healthy[k]
                    for k in (
                        "mean_abs_frame_diff",
                        "high_freq_laplacian_diff_rms",
                        "flicker_px_gt20_pct",
                        "peak_px_diff",
                    )
                },
                "fullGeo_lodOff_aaOn": {
                    k: m_full_aa[k]
                    for k in (
                        "mean_abs_frame_diff",
                        "high_freq_laplacian_diff_rms",
                        "flicker_px_gt20_pct",
                        "peak_px_diff",
                    )
                },
                "ce_h8_1_lodOff_aaOff": {
                    k: m_ce[k]
                    for k in (
                        "mean_abs_frame_diff",
                        "high_freq_laplacian_diff_rms",
                        "flicker_px_gt20_pct",
                        "peak_px_diff",
                    )
                },
                "ce_h8_1_vs_healthy_laplacian_rms_ratio": lap_ratio_ce_vs_healthy,
                "ce_h8_1_vs_healthy_mean_abs_diff_ratio": mean_diff_ratio_ce_vs_healthy,
                "ce_h8_1_vs_healthy_flicker_gt20_ratio": flicker_ratio_ce_vs_healthy,
                "ce_h8_1_caught": ce_h8_1_caught,
            },
            "dispose": dispose_res,
            "errors": err_sum,
        }
        return check2_report, shimmer_audit_doc, saved, err_sum
    finally:
        context.close()
        browser.close()


# =============================================================================
# 5. Check 3: Monotonic navigationToken Guard, 3-Round Stability & Zero-Leak
# =============================================================================


def run_check3_nav_token_3round_zero_leak(pw: Playwright, port: int) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    browser, context = launch_browser_and_context(pw, 1280, 720)
    try:
        page = context.new_page()
        drv = DysonH8PageDriver(page, label="check3_nav_3round_leak")
        url = (
            f"http://127.0.0.1:{port}/exp_dyson_h8/web/index.html"
            "?headless=1&w=1280&h=720&view=view_b_mid&tier=S3_8192&lod=auto&aa=1&beams=1&t=0.5"
        )
        drv.goto_and_wait_ready(url)

        # 1. Monotonic navigationToken guard via navigateViewWithDelay
        nav_guard_res = page.evaluate(
            """async () => {
              const api = window.__DYSON_H8__;
              api.setView('view_b_mid');
              const slowPromise = api.navigateViewWithDelay('view_a_far', 420);
              await new Promise(r => setTimeout(r, 110));
              api.setView('view_c_hero');
              const slowRes = await slowPromise;
              const finalTel = api.getTelemetry();
              return {
                slowRes,
                finalViewId: finalTel.viewId,
                abortedStaleViews: finalTel.abortedStaleViews,
                staleHijackCount: finalTel.staleHijackCount,
              };
            }"""
        )
        nav_guard_ok = (
            bool(nav_guard_res["slowRes"]["abortedStale"])
            and not bool(nav_guard_res["slowRes"]["applied"])
            and not bool(nav_guard_res["slowRes"].get("staleHijackOccurred", False))
            and nav_guard_res["finalViewId"] == "view_c_hero"
            and int(nav_guard_res["abortedStaleViews"]) >= 1
        )

        # 2. Pre-warm all 4 shader pipelines once (View A=LOD2, View B=LOD1, View C=LOD0, beams=ON)
        #    so lazy SwiftShader program compile completes before Round 1 baseline measurement
        for v in ("view_a_far", "view_b_mid", "view_c_hero"):
            drv.set_state({"view": v, "tier": "S3_8192", "lod": "auto", "beams": True, "t": 0.5})
        baseline_handles = drv.get_gpu_handles()

        # 3. 3 full rounds of Views A->B->C + Tiers S1->S2->S3->S1->S3 + Sector 0/3 subData edits
        round_snapshots: List[Dict[str, Any]] = []
        for r_idx in range(1, 4):
            for v in ("view_a_far", "view_b_mid", "view_c_hero"):
                drv.set_view(v)
            for tier_id in ("S1_512", "S2_2048", "S3_8192", "S1_512", "S3_8192"):
                drv.set_scale_tier(tier_id)
            sub0 = drv.update_sector_incremental(
                0, {"buildProgress": round(0.4 + r_idx * 0.2, 2), "coatingVariant": r_idx % 2}
            )
            sub3 = drv.update_sector_incremental(
                3, {"buildProgress": round(0.5 + r_idx * 0.15, 2), "coatingVariant": (r_idx + 1) % 2}
            )
            tel = drv.render_now()
            h_now = drv.get_gpu_handles()
            gl_err = drv.check_gl_error(f"round_{r_idx}")
            round_snapshots.append({
                "round": r_idx,
                "totalHandles": int(h_now["totalHandles"]),
                "estimatedVramBytes": int(h_now["estimatedVramBytes"]),
                "vboRebuildCount": int(tel["vboRebuildCount"]),
                "vaoRebuildCount": int(tel["vaoRebuildCount"]),
                "sub0Bytes": int(sub0["bytesUploaded"]),
                "sub3Bytes": int(sub3["bytesUploaded"]),
                "glError": gl_err,
            })

        r1_handles = round_snapshots[0]["totalHandles"]
        r3_handles = round_snapshots[-1]["totalHandles"]
        handles_no_growth = (
            r1_handles == int(baseline_handles["totalHandles"])
            and all(s["totalHandles"] == r1_handles for s in round_snapshots)
            and all(s["vboRebuildCount"] == 0 and s["vaoRebuildCount"] == 0 for s in round_snapshots)
            and all(s["glError"] == 0 for s in round_snapshots)
        )

        # 4. Zero-leak teardown audit
        dispose_res = drv.dispose_and_verify()
        zero_leak_ok = (
            bool(dispose_res["zeroLeak"])
            and int(dispose_res["totalRemainingHandles"]) == 0
            and int(dispose_res["activeRafCount"]) == 0
        )

        err_sum = drv.error_summary()
        passed = nav_guard_ok and handles_no_growth and zero_leak_ok and err_sum["clean"]

        report = {
            "passed": passed,
            "navigation_token_guard": {
                "passed": nav_guard_ok,
                "result": nav_guard_res,
            },
            "three_round_stability": {
                "passed": handles_no_growth,
                "baselineHandles": baseline_handles,
                "round1Handles": r1_handles,
                "round3Handles": r3_handles,
                "handlesNoGrowth": handles_no_growth,
                "rounds": round_snapshots,
            },
            "dispose": dispose_res,
            "errors": err_sum,
        }
        return report, err_sum
    finally:
        context.close()
        browser.close()


# =============================================================================
# 6. Check 4: Interactive HUD Captures, H5e Fallback Link & 403 Guard
# =============================================================================


def run_check4_hud_and_fallbacks(pw: Playwright, port: int) -> Tuple[Dict[str, Any], List[str], Dict[str, Any]]:
    saved: List[str] = []
    browser, context = launch_browser_and_context(pw, 1280, 720)
    try:
        page = context.new_page()
        drv = DysonH8PageDriver(page, label="check4_hud_fallbacks")
        url = (
            f"http://127.0.0.1:{port}/exp_dyson_h8/web/index.html"
            "?view=view_a_far&tier=S3_8192&lod=auto&aa=1&beams=1&t=1.2"
        )
        drv.goto_and_wait_ready(url)

        # 1. Interactive HUD View A Far
        page.wait_for_timeout(120)
        page.screenshot(path=str(FRAMES_DIR / "h8_ui_hud_viewA_far.png"))
        saved.append("h8_ui_hud_viewA_far.png")

        # 2. Interactive HUD View B Mid with staggered sector expansion & ceramic contrast
        drv.set_state({"view": "view_b_mid", "tier": "S3_8192", "lod": "auto", "aa": True, "beams": True, "t": 1.2})
        drv.update_sector_incremental(0, {"buildProgress": 1.0, "coatingVariant": 0}, {"skipRender": True})
        drv.update_sector_incremental(1, {"buildProgress": 0.78, "coatingVariant": 1}, {"skipRender": True})
        drv.update_sector_incremental(2, {"buildProgress": 0.55, "coatingVariant": 0}, {"skipRender": True})
        drv.update_sector_incremental(3, {"buildProgress": 0.35, "coatingVariant": 1}, {"skipRender": False})
        page.wait_for_timeout(120)
        page.screenshot(path=str(FRAMES_DIR / "h8_ui_hud_viewB_sector_expand.png"))
        saved.append("h8_ui_hud_viewB_sector_expand.png")

        # 3. Interactive HUD View C Hero Skim (restore Sector 0 ochre 100%)
        drv.update_sector_incremental(0, {"buildProgress": 1.0, "coatingVariant": 0}, {"skipRender": True})
        drv.set_state({"view": "view_c_hero", "tier": "S3_8192", "lod": "auto", "aa": True, "beams": True, "t": 1.2})
        page.wait_for_timeout(120)
        page.screenshot(path=str(FRAMES_DIR / "h8_ui_hud_viewC_hero.png"))
        saved.append("h8_ui_hud_viewC_hero.png")

        # 4. Verify untouched H5e fallback link exists in DOM & returns HTTP 200
        dom_fallback_href = page.evaluate(
            "() => document.getElementById('linkFallbackH5e')?.getAttribute('href') || null"
        )
        h5e_http = check_http_status(f"http://127.0.0.1:{port}/exp_elevator_h5e/web/index.html")
        h5e_fallback_ok = (dom_fallback_href == "/exp_elevator_h5e/web/index.html") and bool(h5e_http["ok"])

        # 5. Verify forbidden fault map returns HTTP 403
        forbidden_403 = check_forbidden_fault_map_403(port)

        # 6. Parallel shader compile diagnostics recorded cleanly
        parallel_diag = drv.get_parallel_compile_diag()
        parallel_diag_ok = (
            isinstance(parallel_diag, dict)
            and parallel_diag.get("extensionName") == "KHR_parallel_shader_compile"
            and isinstance(parallel_diag.get("supported"), bool)
        )

        # Verify HUD visible (not hidden in non-headless mode)
        hud_visible = bool(
            page.evaluate(
                "() => { const el = document.getElementById('hudPanel'); return Boolean(el && getComputedStyle(el).display !== 'none'); }"
            )
        )

        drv.check_gl_error("check4_end")
        dispose_res = drv.dispose_and_verify()
        err_sum = drv.error_summary()

        passed = (
            hud_visible
            and h5e_fallback_ok
            and bool(forbidden_403["blocked_403"])
            and parallel_diag_ok
            and bool(dispose_res["zeroLeak"])
            and err_sum["clean"]
        )

        report = {
            "passed": passed,
            "hud_visible": hud_visible,
            "h5e_fallback_dom_href": dom_fallback_href,
            "h5e_fallback_http": h5e_http,
            "h5e_fallback_ok": h5e_fallback_ok,
            "forbidden_fault_map_403": forbidden_403,
            "parallel_shader_compile": parallel_diag,
            "dispose": dispose_res,
            "errors": err_sum,
        }
        return report, saved, err_sum
    finally:
        context.close()
        browser.close()


# =============================================================================
# 7. Phase Bench: Solo ?bench=1 Execution, Schema Validation & UI Capture
# =============================================================================


def validate_h8_bench_report(report: Dict[str, Any]) -> Dict[str, Any]:
    reasons: List[str] = []
    if not isinstance(report, dict):
        return {"ok": False, "reasons": ["Report is not a JSON object"]}

    if report.get("schemaVersion") != "h5c_gpu_bench_report_v1":
        reasons.append(f"Unexpected schemaVersion: {report.get('schemaVersion')}")

    backend = report.get("backendClassification") or {}
    if backend.get("backendClass") != "software_swiftshader":
        reasons.append(f"Expected software_swiftshader on cloud CPU, got: {backend.get('backendClass')}")
    if report.get("realHardwareGpuTested") is not False:
        reasons.append("realHardwareGpuTested must be false on SwiftShader")

    raf_rows = report.get("frameIntervals_raf_continuous") or []
    sync_rows = report.get("frameIntervals_readpixels_sync_h5b_matched") or []
    raf_by_id = {r.get("scenarioId"): r for r in raf_rows if isinstance(r, dict)}
    sync_by_id = {r.get("scenarioId"): r for r in sync_rows if isinstance(r, dict)}

    for sc_id in EXPECTED_BENCH_SCENARIOS:
        if sc_id not in raf_by_id:
            reasons.append(f"Missing Method A scenario: {sc_id}")
        else:
            r = raf_by_id[sc_id]
            if not (isinstance(r.get("p50Ms"), (int, float)) and r["p50Ms"] > 0):
                reasons.append(f"Invalid Method A p50Ms for {sc_id}")
            if int(r.get("drawCalls", 99)) > 8:
                reasons.append(f"Draw budget exceeded in {sc_id}: {r.get('drawCalls')}")
            if int(r.get("maxTextureUnitsUsed", 99)) > 16:
                reasons.append(f"Texture unit budget exceeded in {sc_id}: {r.get('maxTextureUnitsUsed')}")
        if sc_id not in sync_by_id:
            reasons.append(f"Missing Method B scenario: {sc_id}")
        else:
            s = sync_by_id[sc_id]
            if not (isinstance(s.get("p50Ms"), (int, float)) and s["p50Ms"] > 0):
                reasons.append(f"Invalid Method B p50Ms for {sc_id}")
            if int(s.get("drawCalls", 99)) > 8:
                reasons.append(f"Sync draw budget exceeded in {sc_id}: {s.get('drawCalls')}")

    h8 = report.get("h8DysonBench") or {}
    pair = h8.get("pairedViewA8192LodComparison") or {}
    if float(pair.get("triangleReductionX") or 0.0) < 500.0:
        reasons.append(f"Expected LOD2 triangleReductionX >= 500x, got {pair.get('triangleReductionX')}")
    if float(pair.get("syncSpeedupX") or 0.0) <= 1.0:
        reasons.append(f"Expected LOD2 syncSpeedupX > 1.0x, got {pair.get('syncSpeedupX')}")

    sub = h8.get("singleSectorSubDataMicroBench") or {}
    s3_sub = sub.get("s3_8192_sector0") or {}
    s2_sub = sub.get("s2_2048_sector0") or {}
    if int(s3_sub.get("bytesPerUpdate") or 0) != 32784:
        reasons.append(f"Expected S3 sector 0 subData == 32784 B, got {s3_sub.get('bytesPerUpdate')}")
    if int(s2_sub.get("bytesPerUpdate") or 0) != 24576:
        reasons.append(f"Expected S2 sector 0 subData == 24576 B, got {s2_sub.get('bytesPerUpdate')}")
    untouched_s3 = s3_sub.get("untouchedSectorsBytesTotal")
    if untouched_s3 is None or int(untouched_s3) != 0:
        reasons.append(f"S3 subData microbench reported non-zero untouched sector bytes: {untouched_s3}")
    if not bool(sub.get("zeroRebuilds")):
        reasons.append("subData microbench reported VBO/VAO rebuilds")
    if not bool(sub.get("zeroHandleGrowth")):
        reasons.append("subData microbench reported handle growth")

    sc = report.get("shaderCompileMs") or {}
    if not (isinstance(sc.get("coldRecompileTotalMs"), (int, float)) and sc["coldRecompileTotalMs"] > 0):
        reasons.append("Missing positive coldRecompileTotalMs")

    return {"ok": len(reasons) == 0, "reasons": reasons}


def run_solo_bench(pw: Playwright, port: int) -> Tuple[Dict[str, Any], List[str], Dict[str, Any]]:
    saved: List[str] = []
    browser, context = launch_browser_and_context(pw, 1280, 720)
    try:
        page = context.new_page()
        drv = DysonH8PageDriver(page, label="solo_bench")
        url = (
            f"http://127.0.0.1:{port}/exp_dyson_h8/web/index.html"
            "?bench=1&w=1280&h=720&benchFrames=6&syncRounds=2&syncFrames=5"
        )
        t0 = time.perf_counter()
        drv.goto_and_wait_ready(url, timeout_ms=60000)

        # Wait cleanly for ?bench=1 completion with ZERO Playwright polling perturbation
        page.wait_for_function(
            "() => Boolean(window.__DYSON_H8__ && window.__DYSON_H8__.getLastBenchReport())",
            timeout=480000,
        )
        bench_wall_s = round(time.perf_counter() - t0, 3)

        bench_report = drv.get_last_bench_report()
        if not isinstance(bench_report, dict):
            raise RuntimeError("window.__DYSON_H8__.getLastBenchReport() returned null/non-object")

        # Scroll Section 4 benchmark summary into view and capture interactive HUD bench screenshot
        page.evaluate(
            """() => {
              const el = document.getElementById('benchSummaryWrap');
              if (el) el.scrollIntoView({ block: 'end' });
            }"""
        )
        page.wait_for_timeout(150)
        page.screenshot(path=str(FRAMES_DIR / "h8_ui_hud_bench_results.png"))
        saved.append("h8_ui_hud_bench_results.png")

        drv.check_gl_error("bench_end")
        dispose_res = drv.dispose_and_verify()
        err_sum = drv.error_summary()

        bench_report["postBenchDispose"] = dispose_res
        if isinstance(bench_report.get("vramAndHandleLifecycle"), dict):
            bench_report["vramAndHandleLifecycle"]["disposeAuditStatus"] = (
                "verified_zero_leak" if dispose_res.get("zeroLeak") else "LEAK_DETECTED"
            )
            bench_report["vramAndHandleLifecycle"]["postDisposeRemainingHandles"] = int(
                dispose_res.get("totalRemainingHandles", -1)
            )
        write_json(BENCH_JSON_PATH, bench_report)

        validation = validate_h8_bench_report(bench_report)
        passed = bool(validation["ok"]) and bool(dispose_res["zeroLeak"]) and err_sum["clean"]

        summary = {
            "passed": passed,
            "bench_wall_s": bench_wall_s,
            "bench_json_path": str(BENCH_JSON_PATH.relative_to(REPO_ROOT)),
            "validation": validation,
            "backendClassification": bench_report.get("backendClassification"),
            "realHardwareGpuTested": bench_report.get("realHardwareGpuTested"),
            "shaderCompileMs": bench_report.get("shaderCompileMs"),
            "pairedViewA8192LodComparison": (bench_report.get("h8DysonBench") or {}).get(
                "pairedViewA8192LodComparison"
            ),
            "singleSectorSubDataMicroBench": (bench_report.get("h8DysonBench") or {}).get(
                "singleSectorSubDataMicroBench"
            ),
            "resourceBudgetChecks": (bench_report.get("h8DysonBench") or {}).get("resourceBudgetChecks"),
            "frameIntervals_raf_continuous": bench_report.get("frameIntervals_raf_continuous"),
            "frameIntervals_readpixels_sync_h5b_matched": bench_report.get(
                "frameIntervals_readpixels_sync_h5b_matched"
            ),
            "dispose": dispose_res,
            "errors": err_sum,
        }
        return summary, saved, err_sum
    finally:
        context.close()
        browser.close()


# =============================================================================
# 8. Main Orchestrator (--phase checks | bench | all)
# =============================================================================


def collect_environment_info() -> Dict[str, Any]:
    try:
        pw_ver = importlib.metadata.version("playwright")
    except Exception:
        pw_ver = "unknown"
    try:
        pil_ver = importlib.metadata.version("pillow")
    except Exception:
        pil_ver = "unknown"
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "playwright": pw_ver,
        "pillow": pil_ver,
        "chromium_args": list(CHROMIUM_ARGS),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def build_final_eval_report(
    checks_payload: Dict[str, Any],
    bench_payload: Dict[str, Any],
    bench_saved: List[str],
    bench_elapsed_s: float,
) -> Dict[str, Any]:
    c1 = checks_payload["check1_scale_draw_sampler_and_single_sector_subdata"]
    c2 = checks_payload["check2_far_lod2_vs_fullgeo_and_shimmer_ce_h8_1"]
    c3 = checks_payload["check3_navigation_token_3round_and_zero_leak"]
    c4 = checks_payload["check4_hud_captures_and_h5e_fallback"]

    all_errors = list(checks_payload.get("errors", []))
    all_errors.append(bench_payload["errors"])
    unexpected_errors_total = sum(int(e.get("unexpected_error_count", 0)) for e in all_errors)

    all_disposes = {
        "check1": c1["dispose"],
        "check2": c2["dispose"],
        "check3": c3["dispose"],
        "check4": c4["dispose"],
        "bench": bench_payload["dispose"],
    }
    all_zero_leak = all(
        bool(d.get("zeroLeak")) and int(d.get("totalRemainingHandles", -1)) == 0
        for d in all_disposes.values()
    )

    saved_frames = list(checks_payload.get("saved_frames", [])) + list(bench_saved)
    all_14_frames_exist = all((FRAMES_DIR / fn).is_file() for fn in EXPECTED_SAVED_FRAMES) and (
        len(saved_frames) == len(EXPECTED_SAVED_FRAMES)
    )

    gates = {
        "scale_tiers_and_draw_tex_budgets": bool(c1["all_budgets_ok"] and c1["all_instance_counts_ok"]),
        "single_sector_subdata_s2_24576b": bool(c1["single_sector_subdata_s2_sector3_build50"]["passed"]),
        "single_sector_subdata_s3_32784b": bool(c1["single_sector_subdata_s3_sector0_ceramic"]["passed"]),
        "ce_h8_2_naive_vbo_leak_caught": bool(c1["ce_h8_2_naive_vbo_leak_guard"]["caught"]),
        "far_lod2_macro_consistency_and_reduction": bool(c2["lod2_macro_consistency_ok"]),
        "ce_h8_1_temporal_shimmer_caught": bool(c2["ce_h8_1_caught"]),
        "navigation_token_stale_abort": bool(c3["navigation_token_guard"]["passed"]),
        "three_round_zero_handle_growth": bool(c3["three_round_stability"]["passed"]),
        "interactive_hud_and_h5e_fallback_200": bool(c4["hud_visible"] and c4["h5e_fallback_ok"]),
        "forbidden_fault_map_403": bool(c4["forbidden_fault_map_403"]["blocked_403"]),
        "gpu_bench_swiftshader_schema_and_speedup": bool(bench_payload["passed"]),
        "zero_leak_dispose_all_sessions": all_zero_leak,
        "zero_unexpected_console_page_http_gl_errors": unexpected_errors_total == 0,
        "all_14_deliverable_frames_present": all_14_frames_exist,
    }
    overall_pass = all(gates.values())

    checks_elapsed_s = float(checks_payload.get("checks_elapsed_s", 0.0))
    return {
        "overall_pass": overall_pass,
        "gates": gates,
        "checks_elapsed_s": round3(checks_elapsed_s),
        "bench_elapsed_s": round3(bench_elapsed_s),
        "total_elapsed_s": round3(checks_elapsed_s + bench_elapsed_s),
        "environment": collect_environment_info(),
        "check1_scale_draw_sampler_and_single_sector_subdata": c1,
        "check2_far_lod2_vs_fullgeo_and_shimmer_ce_h8_1": c2,
        "check3_navigation_token_3round_and_zero_leak": c3,
        "check4_hud_captures_and_h5e_fallback": c4,
        "gpu_bench_swiftshader": bench_payload,
        "zero_leak_dispose": {
            "all_zero_leak": all_zero_leak,
            "sessions": all_disposes,
        },
        "errors": {
            "unexpected_errors_total": unexpected_errors_total,
            "per_session": all_errors,
        },
        "saved_frames": saved_frames,
    }


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Starfire H8 (04-H8-DysonSectorAndFarLod) Automated Verification & Solo GPU Benchmark Harness"
    )
    ap.add_argument(
        "--phase",
        choices=("checks", "bench", "all"),
        default="all",
        help="Execution phase: 'checks' (functional + shimmer audit), 'bench' (solo ?bench=1 + merge), or 'all'",
    )
    ap.add_argument("--port", type=int, default=8204, help="Local port for exp_dyson_h8/web/serve.py (default: 8204)")
    args = ap.parse_args()

    DELIVERABLES_DIR.mkdir(parents=True, exist_ok=True)
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)

    server_proc: Optional[subprocess.Popen] = None
    try:
        server_proc = start_server(args.port)
        with sync_playwright() as pw:
            checks_payload: Optional[Dict[str, Any]] = None

            if args.phase in ("checks", "all"):
                t_c0 = time.perf_counter()
                print("[H8 eval] Running check 1/4: scale tiers, draw/tex budgets, single-sector subData & CE-H8-2...", flush=True)
                c1, saved1, err1 = run_check1_scale_and_subdata(pw, args.port)
                print(f"  -> check1 passed={c1['passed']} (maxDraws={c1['max_draw_calls_seen']}, maxTex={c1['max_texture_units_seen']}, CE-H8-2={c1['ce_h8_2_naive_vbo_leak_guard']['caught']})", flush=True)

                print("[H8 eval] Running check 2/4: Far View A LOD2 vs LOD0 & 24-frame temporal shimmer (CE-H8-1)...", flush=True)
                c2, _shimmer_doc, saved2, err2 = run_check2_far_lod_and_shimmer(pw, args.port)
                print(f"  -> check2 passed={c2['passed']} (triRed={c2['swarm_triangle_reduction_x']}x, CE-H8-1={c2['ce_h8_1_caught']}, lapRatio={c2['temporal_shimmer_summary']['ce_h8_1_vs_healthy_laplacian_rms_ratio']}x)", flush=True)

                print("[H8 eval] Running check 3/4: navigationToken stale-abort, 3-round stability & zero-leak...", flush=True)
                c3, err3 = run_check3_nav_token_3round_zero_leak(pw, args.port)
                print(f"  -> check3 passed={c3['passed']} (r1={c3['three_round_stability']['round1Handles']}, r3={c3['three_round_stability']['round3Handles']}, zeroLeak={c3['dispose']['zeroLeak']})", flush=True)

                print("[H8 eval] Running check 4/4: interactive HUD captures, H5e fallback & 403 guard...", flush=True)
                c4, saved4, err4 = run_check4_hud_and_fallbacks(pw, args.port)
                print(f"  -> check4 passed={c4['passed']} (h5e200={c4['h5e_fallback_ok']}, 403={c4['forbidden_fault_map_403']['blocked_403']})", flush=True)

                checks_elapsed_s = round(time.perf_counter() - t_c0, 3)
                checks_payload = {
                    "checks_elapsed_s": checks_elapsed_s,
                    "check1_scale_draw_sampler_and_single_sector_subdata": c1,
                    "check2_far_lod2_vs_fullgeo_and_shimmer_ce_h8_1": c2,
                    "check3_navigation_token_3round_and_zero_leak": c3,
                    "check4_hud_captures_and_h5e_fallback": c4,
                    "errors": [err1, err2, err3, err4],
                    "saved_frames": saved1 + saved2 + saved4,
                }
                write_json(CHECKS_CACHE_PATH, checks_payload)
                print(f"[H8 eval] Phase checks complete in {checks_elapsed_s:.2f}s -> cached at {CHECKS_CACHE_PATH}", flush=True)

                if args.phase == "checks":
                    checks_ok = all(
                        bool(checks_payload[k]["passed"])
                        for k in (
                            "check1_scale_draw_sampler_and_single_sector_subdata",
                            "check2_far_lod2_vs_fullgeo_and_shimmer_ce_h8_1",
                            "check3_navigation_token_3round_and_zero_leak",
                            "check4_hud_captures_and_h5e_fallback",
                        )
                    )
                    if not checks_ok:
                        sys.exit(1)
                    return

            if args.phase in ("bench", "all"):
                if checks_payload is None:
                    if not CHECKS_CACHE_PATH.is_file():
                        raise SystemExit(
                            f"[H8 eval] ERROR: missing checks cache {CHECKS_CACHE_PATH}; run --phase checks first."
                        )
                    checks_payload = json.loads(CHECKS_CACHE_PATH.read_text(encoding="utf-8"))

                print("[H8 eval] Running SOLO ?bench=1 (6 scenarios + single-sector subData microbench)...", flush=True)
                t_b0 = time.perf_counter()
                bench_payload, bench_saved, _bench_err = run_solo_bench(pw, args.port)
                bench_elapsed_s = round(time.perf_counter() - t_b0, 3)
                pair = bench_payload.get("pairedViewA8192LodComparison") or {}
                print(
                    f"  -> bench passed={bench_payload['passed']} in {bench_elapsed_s:.2f}s "
                    f"(LOD2 syncSpeedup={pair.get('syncSpeedupX')}x, triRed={pair.get('triangleReductionX')}x)",
                    flush=True,
                )

                final_report = build_final_eval_report(
                    checks_payload=checks_payload,
                    bench_payload=bench_payload,
                    bench_saved=bench_saved,
                    bench_elapsed_s=bench_elapsed_s,
                )
                write_json(EVAL_REPORT_PATH, final_report)

                if CHECKS_CACHE_PATH.is_file():
                    CHECKS_CACHE_PATH.unlink()

                print(
                    f"[H8 eval] DONE overall_pass={final_report['overall_pass']} "
                    f"({sum(1 for v in final_report['gates'].values() if v)}/{len(final_report['gates'])} gates) "
                    f"-> {EVAL_REPORT_PATH}",
                    flush=True,
                )
                if not final_report["overall_pass"]:
                    failed_gates = [k for k, v in final_report["gates"].items() if not v]
                    print(f"[H8 eval] FAILED GATES: {failed_gates}", file=sys.stderr, flush=True)
                    sys.exit(1)
    finally:
        stop_server(server_proc)


if __name__ == "__main__":
    main()
