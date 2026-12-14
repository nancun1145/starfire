#!/usr/bin/env python3
"""
Starfire Experiment H4 (T8) — Automated Headless WebGL2 QA & Serial Benchmark Suite.

Pure Python 3.12 + Playwright + Pillow (NO numpy).
Launches a local static server (`web/serve.py`) on an unused port, drives
`window.__h4Elevator` in headless Chromium (WebGL2 SwiftShader), captures all
43 curated PNG frames into `deliverables/qa_frames/`, validates all 5 QA stages,
runs strictly serial `benchmarkSync` sweeps (720p & 1080p) + zero-leak `disposeAndVerify()`,
and emits `deliverables/elevator_qa_report.json`.

Exit code 0 iff `overall_pass == True`, else non-zero.
"""

from __future__ import annotations

import argparse
import base64
import importlib.metadata
import io
import json
import math
import os
import platform
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageChops, ImageStat
from playwright.sync_api import Page, sync_playwright

ROOT_DIR = Path(__file__).resolve().parents[1]
DELIVERABLES_DIR = ROOT_DIR / "deliverables"
QA_FRAMES_DIR = DELIVERABLES_DIR / "qa_frames"
REPORT_PATH = DELIVERABLES_DIR / "elevator_qa_report.json"
SPEC_PATH = ROOT_DIR / "elevator_spec.json"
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


# ---------------------------------------------------------------------------
# Pure Pillow Image & ROI Math Helpers (Zero numpy)
# ---------------------------------------------------------------------------


def decode_data_url_to_rgb(data_url: str) -> Image.Image:
    prefix = "base64,"
    idx = data_url.find(prefix)
    if idx < 0:
        raise ValueError("Invalid canvas data URL (missing base64 payload)")
    raw = base64.b64decode(data_url[idx + len(prefix) :])
    with Image.open(io.BytesIO(raw)) as im:
        return im.convert("RGB")


def save_rgb_png(img: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, format="PNG")


def clamp_box(
    box: Tuple[int, int, int, int], width: int, height: int
) -> Optional[Tuple[int, int, int, int]]:
    x0 = max(0, min(width, int(box[0])))
    y0 = max(0, min(height, int(box[1])))
    x1 = max(0, min(width, int(box[2])))
    y1 = max(0, min(height, int(box[3])))
    if x1 <= x0 or y1 <= y0:
        return None
    return (x0, y0, x1, y1)


def image_mean_luma(img: Image.Image) -> float:
    luma = img.convert("L")
    return float(ImageStat.Stat(luma).mean[0])


def image_mean_rgb(img: Image.Image) -> List[float]:
    return [round(float(v), 4) for v in ImageStat.Stat(img).mean]


def compute_image_diff(
    img_a: Image.Image,
    img_b: Image.Image,
    roi: Optional[Tuple[int, int, int, int]] = None,
) -> Dict[str, Any]:
    if img_a.size != img_b.size:
        raise ValueError(f"Image size mismatch: {img_a.size} vs {img_b.size}")
    a = img_a
    b = img_b
    used_roi = None
    if roi is not None:
        clamped = clamp_box(roi, img_a.width, img_a.height)
        if clamped is None:
            return {
                "width": 0,
                "height": 0,
                "total_pixels": 0,
                "mad_rgb": 0.0,
                "max_rgb_diff": 0,
                "changed_px_gt0": 0,
                "changed_px_gt3": 0,
                "changed_px_gt8": 0,
                "mean_luma_a": 0.0,
                "mean_luma_b": 0.0,
                "luma_delta": 0.0,
                "roi": None,
            }
        used_roi = list(clamped)
        a = img_a.crop(clamped)
        b = img_b.crop(clamped)

    diff = ImageChops.difference(a, b)
    extrema = diff.getextrema()
    max_rgb_diff = int(max(mx for _, mx in extrema))
    stat = ImageStat.Stat(diff)
    mad_rgb = float(sum(stat.mean) / 3.0)

    r, g, bl = diff.split()
    max_ch = ImageChops.lighter(ImageChops.lighter(r, g), bl)
    hist = max_ch.histogram()
    total_px = a.width * a.height
    changed_gt0 = int(sum(hist[1:]))
    changed_gt3 = int(sum(hist[4:]))
    changed_gt8 = int(sum(hist[9:]))

    luma_a = image_mean_luma(a)
    luma_b = image_mean_luma(b)

    res: Dict[str, Any] = {
        "width": a.width,
        "height": a.height,
        "total_pixels": total_px,
        "mad_rgb": round(mad_rgb, 6),
        "max_rgb_diff": max_rgb_diff,
        "changed_px_gt0": changed_gt0,
        "changed_px_gt3": changed_gt3,
        "changed_px_gt8": changed_gt8,
        "changed_pct_gt3": round(100.0 * changed_gt3 / max(1, total_px), 4),
        "mean_luma_a": round(luma_a, 4),
        "mean_luma_b": round(luma_b, 4),
        "luma_delta": round(luma_b - luma_a, 4),
    }
    if used_roi is not None:
        res["roi"] = used_roi
    return res


def mask_from_diag6_image(mask_img: Image.Image) -> Image.Image:
    """
    Converts a diagMode=6 part-mask capture (magenta 255,0,255 on black 0,0,0)
    into a binary 'L' mask (255 inside part, 0 outside).
    """
    r, g, b = mask_img.split()
    # Highlighted pixels have R>160, B>160, G<80
    min_rb = ImageChops.darker(r, b)
    clean = ImageChops.subtract(min_rb, g)
    return clean.point(lambda v: 255 if v > 120 else 0, mode="L")


def compute_masked_diff_and_rgb(
    img_a: Image.Image, img_b: Image.Image, mask_l: Image.Image
) -> Dict[str, Any]:
    """
    Computes exact pixel diff and mean RGB statistics strictly on mask_l > 0 pixels.
    Pure Pillow C operations.
    """
    m_hist = mask_l.histogram()
    mask_px = int(sum(m_hist[128:]))
    if mask_px == 0:
        return {
            "mask_pixels": 0,
            "mad_rgb": 0.0,
            "max_rgb_diff": 0,
            "changed_px_gt0": 0,
            "changed_px_gt3": 0,
            "mean_rgb_a": [0.0, 0.0, 0.0],
            "mean_rgb_b": [0.0, 0.0, 0.0],
            "mean_luma_a": 0.0,
            "mean_luma_b": 0.0,
        }

    diff = ImageChops.difference(img_a, img_b)
    r, g, bl = diff.split()
    max_ch = ImageChops.lighter(ImageChops.lighter(r, g), bl)
    masked_max = ImageChops.darker(max_ch, mask_l)
    hist = masked_max.histogram()
    changed_gt0 = int(sum(hist[1:]))
    changed_gt3 = int(sum(hist[4:]))
    max_diff = 0
    for val in range(255, -1, -1):
        if hist[val] > 0:
            max_diff = val
            break

    stat_diff = ImageStat.Stat(diff, mask_l)
    stat_a = ImageStat.Stat(img_a, mask_l)
    stat_b = ImageStat.Stat(img_b, mask_l)
    luma_a = float(ImageStat.Stat(img_a.convert("L"), mask_l).mean[0])
    luma_b = float(ImageStat.Stat(img_b.convert("L"), mask_l).mean[0])
    bbox = mask_l.getbbox()

    return {
        "mask_pixels": mask_px,
        "mask_bbox": list(bbox) if bbox else None,
        "mad_rgb": round(float(sum(stat_diff.mean) / 3.0), 6),
        "max_rgb_diff": int(max_diff),
        "changed_px_gt0": changed_gt0,
        "changed_px_gt3": changed_gt3,
        "changed_pct_gt3": round(100.0 * changed_gt3 / max(1, mask_px), 4),
        "mean_rgb_a": [round(float(v), 4) for v in stat_a.mean],
        "mean_rgb_b": [round(float(v), 4) for v in stat_b.mean],
        "mean_luma_a": round(luma_a, 4),
        "mean_luma_b": round(luma_b, 4),
        "luma_delta": round(luma_b - luma_a, 4),
    }


def signed_patch_residual_mad(
    img_a1: Image.Image,
    img_b1: Image.Image,
    cx1: float,
    cy1: float,
    img_a2: Image.Image,
    img_b2: Image.Image,
    cx2: float,
    cy2: float,
    half_size: int = 18,
) -> float:
    """
    Computes mean absolute difference between two signed F3-F1 residual patches:
      R1 = (img_a1 - img_b1) around (cx1, cy1)
      R2 = (img_a2 - img_b2) around (cx2, cy2)
    Small patch (~36x36 = 1296 px), so pure Python byte iteration takes <1 ms.
    """
    w, h = img_a1.size
    ix1 = max(half_size, min(w - half_size - 1, int(round(cx1))))
    iy1 = max(half_size, min(h - half_size - 1, int(round(cy1))))
    ix2 = max(half_size, min(w - half_size - 1, int(round(cx2))))
    iy2 = max(half_size, min(h - half_size - 1, int(round(cy2))))

    box1 = (ix1 - half_size, iy1 - half_size, ix1 + half_size, iy1 + half_size)
    box2 = (ix2 - half_size, iy2 - half_size, ix2 + half_size, iy2 + half_size)

    p_a1 = img_a1.crop(box1).tobytes()
    p_b1 = img_b1.crop(box1).tobytes()
    p_a2 = img_a2.crop(box2).tobytes()
    p_b2 = img_b2.crop(box2).tobytes()

    total = 0
    n = len(p_a1)
    for i in range(n):
        r1 = p_a1[i] - p_b1[i]
        r2 = p_a2[i] - p_b2[i]
        d = r1 - r2
        total += -d if d < 0 else d
    return total / max(1, n)


# ---------------------------------------------------------------------------
# Local Static Server Management
# ---------------------------------------------------------------------------


def start_static_server(host: str, port: int) -> subprocess.Popen:
    cmd = [sys.executable, str(SERVE_SCRIPT), "--host", host, "--port", str(port)]
    proc = subprocess.Popen(
        cmd,
        cwd=str(ROOT_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    probe_url = f"http://{host}:{port}/elevator_spec.json"
    deadline = time.monotonic() + 12.0
    last_err: Optional[Exception] = None
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            out, err = proc.communicate(timeout=2)
            raise RuntimeError(
                f"Static server exited prematurely (rc={proc.returncode}): stdout={out!r} stderr={err!r}"
            )
        try:
            with urllib.request.urlopen(probe_url, timeout=1.5) as resp:
                if resp.status == 200:
                    return proc
        except Exception as exc:
            last_err = exc
            time.sleep(0.15)
    proc.terminate()
    raise RuntimeError(f"Timed out waiting for static server at {probe_url}: {last_err}")


def stop_static_server(proc: Optional[subprocess.Popen]) -> None:
    if proc is None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=5)
    except Exception:
        try:
            proc.kill()
            proc.wait(timeout=2)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Browser / Renderer Driver Wrapper
# ---------------------------------------------------------------------------


class ElevatorDriver:
    def __init__(self, page: Page) -> None:
        self.page = page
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

    def _on_console(self, msg) -> None:
        t = msg.type
        txt = msg.text
        if t == "error":
            self.console_errors.append(txt)
        elif t == "warning":
            self.console_warnings.append(txt)

    def _on_pageerror(self, err) -> None:
        self.page_errors.append(str(err))

    def _on_requestfailed(self, req) -> None:
        self.failed_requests.append(f"{req.method} {req.url} ({req.failure})")

    def _on_response(self, resp) -> None:
        if resp.status >= 400:
            self.http_errors.append(f"HTTP {resp.status} {resp.url}")

    def check_gl_error(self, label: str) -> int:
        err = int(
            self.page.evaluate(
                "() => window.__h4Elevator && window.__h4Elevator.renderer && window.__h4Elevator.renderer.gl ? window.__h4Elevator.renderer.gl.getError() : -1"
            )
        )
        if err != 0:
            self.gl_errors.append({"label": label, "gl_error": err})
        return err

    def wait_ready(self, timeout_ms: int = 30000) -> float:
        t0 = time.perf_counter()
        self.page.wait_for_function(
            "() => (window.__h4Elevator && window.__h4Elevator.ready === true) || Boolean(window.__h4ElevatorBootError)",
            timeout=timeout_ms,
        )
        boot_err = self.page.evaluate("() => window.__h4ElevatorBootError || null")
        if boot_err:
            raise RuntimeError(f"ElevatorApp boot error: {boot_err}")
        return (time.perf_counter() - t0) * 1000.0

    def set_state(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        return self.page.evaluate("(p) => window.__h4Elevator.setState(p)", patch)

    def reset_baseline(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__h4Elevator.resetBaseline()")

    def render_frame(self, t: Optional[float] = None) -> Dict[str, Any]:
        if t is None:
            return self.page.evaluate("() => window.__h4Elevator.renderFrame()")
        return self.page.evaluate("(t) => window.__h4Elevator.renderFrame(t)", float(t))

    def scrub_to(self, t: float) -> Dict[str, Any]:
        return self.page.evaluate("(t) => window.__h4Elevator.scrubTo(t)", float(t))

    def play(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__h4Elevator.play()")

    def pause(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__h4Elevator.pause()")

    def reset_trip(self, autoplay: bool = False) -> Dict[str, Any]:
        return self.page.evaluate(
            "(ap) => window.__h4Elevator.resetTrip({ autoplay: ap })", bool(autoplay)
        )

    def resize(self, w: int, h: int) -> Dict[str, Any]:
        return self.page.evaluate(
            "([w, h]) => window.__h4Elevator.resize(w, h)", [int(w), int(h)]
        )

    def get_state(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__h4Elevator.getState()")

    def get_assembly_metrics(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__h4Elevator.getAssemblyMetrics()")

    def get_gpu_handle_stats(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__h4Elevator.getGpuHandleStats()")

    def get_telemetry_env(self) -> Dict[str, Any]:
        return self.page.evaluate(
            "() => window.__h4Elevator.renderer.getTelemetryEnv()"
        )

    def project_world_point(self, pt: List[float]) -> Dict[str, Any]:
        return self.page.evaluate(
            "(pt) => window.__h4Elevator.projectWorldPoint(pt)",
            [float(pt[0]), float(pt[1]), float(pt[2])],
        )

    def project_world_aabb_roi(
        self,
        aabb_min: List[float],
        aabb_max: List[float],
        pad_px: int = 0,
    ) -> Optional[Tuple[int, int, int, int]]:
        xs = [aabb_min[0], aabb_max[0]]
        ys = [aabb_min[1], aabb_max[1]]
        zs = [aabb_min[2], aabb_max[2]]
        pts = [[x, y, z] for x in xs for y in ys for z in zs]
        proj = self.page.evaluate(
            "(pts) => pts.map(p => window.__h4Elevator.projectWorldPoint(p))", pts
        )
        valid = [p for p in proj if p and p.get("depth", 0) > 0]
        if not valid:
            return None
        min_x = min(p["sx"] for p in valid) - pad_px
        max_x = max(p["sx"] for p in valid) + pad_px
        min_y = min(p["sy"] for p in valid) - pad_px
        max_y = max(p["sy"] for p in valid) + pad_px
        return (int(math.floor(min_x)), int(math.floor(min_y)), int(math.ceil(max_x)), int(math.ceil(max_y)))

    def pick_at_screen(
        self, sx: float, sy: float, opts: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        if opts is None:
            return self.page.evaluate(
                "([x, y]) => window.__h4Elevator.pickAtScreen(x, y)",
                [float(sx), float(sy)],
            )
        return self.page.evaluate(
            "([x, y, o]) => window.__h4Elevator.pickAtScreen(x, y, o)",
            [float(sx), float(sy), opts],
        )

    def capture_canvas_rgb(self, save_name: Optional[str] = None) -> Image.Image:
        data_url = self.page.evaluate("() => window.__h4Elevator.getDataUrl()")
        img = decode_data_url_to_rgb(data_url)
        if save_name is not None:
            save_rgb_png(img, QA_FRAMES_DIR / save_name)
        return img

    def capture_part_mask(self, highlight_part_id: str) -> Image.Image:
        prev = self.get_state()
        self.set_state({"diagMode": 6, "highlightPartId": highlight_part_id})
        mask_rgb = self.capture_canvas_rgb(None)
        self.set_state(
            {
                "diagMode": int(prev.get("diagMode", 0)),
                "highlightPartId": prev.get("highlightPartId", None),
            }
        )
        return mask_from_diag6_image(mask_rgb)

    def flush_gl_barrier(self) -> None:
        self.page.evaluate(
            """() => {
                const r = window.__h4Elevator && window.__h4Elevator.renderer;
                if (r && r.gl) {
                    const px = new Uint8Array(4);
                    r.gl.readPixels(0, 0, 1, 1, r.gl.RGBA, r.gl.UNSIGNED_BYTE, px);
                }
            }"""
        )

    def benchmark_sync(self, opts: Dict[str, Any]) -> Dict[str, Any]:
        return self.page.evaluate("(o) => window.__h4Elevator.benchmarkSync(o)", opts)

    def dispose_and_verify(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__h4Elevator.disposeAndVerify()")


def sanitize_json(obj: Any) -> Any:
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    if isinstance(obj, dict):
        return {k: sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize_json(v) for v in obj]
    if isinstance(obj, tuple):
        return [sanitize_json(v) for v in obj]
    return obj


# ---------------------------------------------------------------------------
# Serial Benchmark Helpers
# ---------------------------------------------------------------------------


def run_serial_benchmark_case(
    drv: ElevatorDriver,
    name: str,
    width: int,
    height: int,
    state_patch: Dict[str, Any],
    warmup_frames: int = 3,
    repeats: int = 2,
    frames_per_repeat: int = 8,
) -> Dict[str, Any]:
    drv.reset_baseline()
    drv.resize(width, height)
    if state_patch:
        drv.set_state(state_patch)

    repeat_results: List[Dict[str, Any]] = []
    all_samples: List[float] = []
    for rep in range(repeats):
        # Drain any queued trailing restore renderFrame() before starting repeat measurement
        drv.flush_gl_barrier()
        w_frames = warmup_frames if rep == 0 else 0
        res = drv.benchmark_sync(
            {
                "warmupFrames": w_frames,
                "sampleFrames": frames_per_repeat,
                "width": width,
                "height": height,
                "advanceTime": True,
            }
        )
        repeat_results.append(
            {
                "repeat_index": rep + 1,
                "warmup_frames": w_frames,
                "sample_frames": frames_per_repeat,
                "median_ms": res["medianMs"],
                "p95_ms": res["p95Ms"],
                "min_ms": res["minMs"],
                "max_ms": res["maxMs"],
                "mean_ms": res["meanMs"],
                "est_fps_median": res["estFpsMedian"],
                "samples_ms": res["samplesMs"],
            }
        )
        all_samples.extend(float(x) for x in res["samplesMs"])

    sorted_all = sorted(all_samples)
    n = len(sorted_all)
    mid = n // 2
    pooled_median = (
        sorted_all[mid]
        if (n % 2 == 1)
        else round((sorted_all[mid - 1] + sorted_all[mid]) * 0.5, 3)
    )
    p95_idx = min(n - 1, int(math.floor(0.95 * (n - 1))))
    pooled_p95 = round(sorted_all[p95_idx], 3)
    pooled_mean = round(sum(all_samples) / max(1, n), 3)
    pooled_min = round(sorted_all[0], 3)
    pooled_max = round(sorted_all[-1], 3)
    pooled_fps = round(1000.0 / max(0.01, pooled_median), 2)

    m = drv.get_assembly_metrics()
    last_frame = m.get("lastFrame") or {}

    return {
        "case": name,
        "resolution": f"{width}x{height}",
        "width": width,
        "height": height,
        "state_patch": state_patch,
        "warmup_frames": warmup_frames,
        "repeats": repeats,
        "frames_per_repeat": frames_per_repeat,
        "total_measured_frames": n,
        "sync_method": "1x1 gl.readPixels barrier",
        "pooled_median_ms": pooled_median,
        "pooled_p95_ms": pooled_p95,
        "pooled_mean_ms": pooled_mean,
        "pooled_min_ms": pooled_min,
        "pooled_max_ms": pooled_max,
        "pooled_est_fps_median": pooled_fps,
        "draw_calls": last_frame.get("drawCalls", m.get("drawCalls", 0)),
        "main_draws": last_frame.get("mainDraws", 0),
        "triangles": last_frame.get("triangles", m.get("triangles", 0)),
        "live_instances": m.get("liveInstances", 0),
        "live_prototypes": m.get("livePrototypes", 0),
        "gpu_handles": m["gpuHandles"]["totalHandles"],
        "gpu_bytes": m["gpuHandles"]["totalGpuBytes"],
        "repeat_results": repeat_results,
    }


# ---------------------------------------------------------------------------
# Main QA Execution Flow
# ---------------------------------------------------------------------------


def run_qa(host: str, port: int) -> Dict[str, Any]:
    t_suite_start = time.perf_counter()
    QA_FRAMES_DIR.mkdir(parents=True, exist_ok=True)

    with open(SPEC_PATH, "r", encoding="utf-8") as fh:
        spec = json.load(fh)

    server_proc = start_static_server(host, port)
    base_url = f"http://{host}:{port}/web/index.html"
    headless_url = f"{base_url}?headless=1&w=1280&h=720"
    interactive_ui_url = f"{base_url}?w=1280&h=720&t=4.8&mode=f3&camera=cam_hero_oblique&sun=sun_default"

    report: Dict[str, Any] = {}
    gates: Dict[str, bool] = {}

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=CHROMIUM_ARGS)
            context = browser.new_context(viewport={"width": 1280, "height": 720})
            page = context.new_page()
            drv = ElevatorDriver(page)

            # ---------------------------------------------------------------
            # Cold Page Boot & Environment Inventory
            # ---------------------------------------------------------------
            print("[QA] Booting headless ElevatorRenderer...", flush=True)
            t_goto0 = time.perf_counter()
            page.goto(headless_url, wait_until="domcontentloaded", timeout=30000)
            drv.wait_ready(timeout_ms=30000)
            cold_page_load_ms = round((time.perf_counter() - t_goto0) * 1000.0, 2)

            user_agent = str(page.evaluate("() => navigator.userAgent"))
            gl_env = drv.get_telemetry_env()
            init_metrics = drv.get_assembly_metrics()
            drv.check_gl_error("post_init")

            try:
                pw_ver = importlib.metadata.version("playwright")
            except Exception:
                pw_ver = "unknown"

            try:
                import PIL

                pil_ver = getattr(PIL, "__version__", "unknown")
            except Exception:
                pil_ver = "unknown"

            environment = {
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "os": platform.platform(),
                "os_system": platform.system(),
                "os_release": platform.release(),
                "cpu_arch": platform.machine(),
                "cpu_count": os.cpu_count(),
                "python_version": platform.python_version(),
                "playwright_version": pw_ver,
                "pillow_version": pil_ver,
                "chromium_user_agent": user_agent,
                "webgl2_renderer": gl_env["rendererString"],
                "webgl2_vendor": gl_env["vendorString"],
                "webgl2_version": gl_env["webglVersion"],
                "hardware_gpu_tested": False,
                "render_backend_class": "software_webgl2_swiftshader_only",
                "cold_page_load_ms": cold_page_load_ms,
                "init_timing_ms": init_metrics.get("initTimingMs", {}),
            }
            report["environment"] = environment

            # Check strict baseline lazy load
            init_protos = init_metrics["livePrototypeIds"]
            strict_lazy_init_pass = (
                init_metrics["livePrototypes"] == 7
                and init_metrics["liveInstances"] == 19
                and "cladding_ochre_service_v1" not in init_protos
                and "ce_coupling_ring_shrunk_bore" not in init_protos
            )
            gates["strict_lazy_init_7_prototypes"] = strict_lazy_init_pass

            # ---------------------------------------------------------------
            # STAGE 1: Clay Renders & Playback / Kinematics Verification
            # ---------------------------------------------------------------
            print("[QA] Stage 1: Clay renders, scrub determinism, no-teleport, roller rotation & brake clamp...", flush=True)
            drv.reset_baseline()
            drv.set_state({"shadingMode": "clay", "camera": "cam_hero_oblique", "sunPreset": "sun_default", "t": 0.0})
            clay_hero_t00 = drv.capture_canvas_rgb("clay_hero_t00.png")
            tel_clay_t00 = drv.get_assembly_metrics()["lastFrame"]

            tel_clay_t48_direct = drv.scrub_to(4.8)
            clay_hero_t48 = drv.capture_canvas_rgb("clay_hero_t48.png")

            tel_clay_t96 = drv.scrub_to(9.6)
            clay_hero_t96 = drv.capture_canvas_rgb("clay_hero_t96.png")

            # Scrub determinism: 0.0 -> 8.5 -> 2.0 -> 4.8 vs direct 4.8
            drv.scrub_to(0.0)
            drv.scrub_to(8.5)
            drv.scrub_to(2.0)
            tel_clay_t48_scrubbed = drv.scrub_to(4.8)
            clay_hero_t48_scrubbed = drv.capture_canvas_rgb(None)
            scrub_diff = compute_image_diff(clay_hero_t48, clay_hero_t48_scrubbed)
            scrub_determinism_pass = (
                scrub_diff["max_rgb_diff"] == 0
                and abs(tel_clay_t48_direct["y"] - tel_clay_t48_scrubbed["y"]) == 0.0
                and abs(tel_clay_t48_direct["wheelRadRight"] - tel_clay_t48_scrubbed["wheelRadRight"]) == 0.0
                and abs(tel_clay_t48_direct["brakeClamp"] - tel_clay_t48_scrubbed["brakeClamp"]) == 0.0
            )
            gates["stage1_scrub_determinism"] = scrub_determinism_pass

            # No end-frame teleport: t=9.2 vs t=10.0 + play() at t=10.0 stays playing=false, t=10.0
            tel_92 = drv.scrub_to(9.2)
            img_92 = drv.capture_canvas_rgb(None)
            tel_100 = drv.scrub_to(10.0)
            img_100 = drv.capture_canvas_rgb(None)
            end_hold_diff = compute_image_diff(img_92, img_100)

            tel_play_at_100 = drv.play()
            time.sleep(0.15)
            st_after_play_at_100 = drv.get_state()
            tel_after_play_at_100 = drv.get_assembly_metrics()["lastFrame"]

            no_end_teleport_pass = (
                end_hold_diff["max_rgb_diff"] == 0
                and abs(tel_92["y"] - 28.0) < 1e-6
                and abs(tel_100["y"] - 28.0) < 1e-6
                and abs(tel_100["brakeClamp"] - 1.0) < 1e-6
                and abs(tel_100["v"]) < 1e-6
                and st_after_play_at_100["playing"] is False
                and abs(st_after_play_at_100["t"] - 10.0) < 1e-6
                and abs(tel_after_play_at_100["y"] - 28.0) < 1e-6
            )
            gates["stage1_no_end_frame_teleport"] = no_end_teleport_pass

            # Explicit resetTrip() returns t=0.0, climberY=-28.0, bit-exact match vs clay_hero_t00
            tel_reset = drv.reset_trip(autoplay=False)
            img_reset_t00 = drv.capture_canvas_rgb(None)
            reset_trip_diff = compute_image_diff(clay_hero_t00, img_reset_t00)
            reset_trip_pass = (
                abs(tel_reset["t"] - 0.0) < 1e-9
                and abs(tel_reset["y"] - (-28.0)) < 1e-6
                and abs(tel_reset["brakeClamp"] - 1.0) < 1e-6
                and tel_reset["playing"] is False
                and reset_trip_diff["max_rgb_diff"] == 0
            )
            gates["stage1_explicit_reset_trip"] = reset_trip_pass

            # Remaining Clay camera views
            drv.set_state({"shadingMode": "clay", "camera": "cam_diag_closeup", "sunPreset": "sun_default", "t": 4.8})
            clay_diag_closeup_t48 = drv.capture_canvas_rgb("clay_diag_closeup_t48.png")

            drv.set_state({"shadingMode": "clay", "camera": "cam_rear_diag", "sunPreset": "sun_default", "t": 4.8})
            clay_rear_diag_t48 = drv.capture_canvas_rgb("clay_rear_diag_t48.png")

            # Roller macro in clay: t=5.5, t=5.8 (in-memory for clay rotation check), t=9.6
            tel_macro_55 = drv.set_state({"shadingMode": "clay", "camera": "cam_roller_macro", "sunPreset": "sun_default", "t": 5.5})
            clay_roller_macro_t55 = drv.capture_canvas_rgb("clay_roller_macro_t55.png")

            # Project upper +X roller wheel AABB & capture exact part mask on cam_roller_macro
            y55 = tel_macro_55["y"]
            roller_upper_roi = drv.project_world_aabb_roi(
                [2.40, y55 + 3.50, -0.36],
                [3.80, y55 + 4.90, 0.36],
                pad_px=4,
            )
            roller_upper_mask = drv.capture_part_mask("roller_posX_upper")

            # Brake caliper upper +X union ROI (covering open z=[1.07,1.57] & clamped z=[0.85,1.35])
            brake_upper_roi = drv.project_world_aabb_roi(
                [3.60, y55 + 0.65, 0.85],
                [4.70, y55 + 2.55, 1.57],
                pad_px=8,
            )
            brake_mask_t55 = drv.capture_part_mask("brake_posX_upper_posZ")

            tel_macro_58 = drv.scrub_to(5.8)
            clay_roller_macro_t58 = drv.capture_canvas_rgb(None)

            tel_macro_96 = drv.scrub_to(9.6)
            clay_roller_macro_t96 = drv.capture_canvas_rgb("clay_roller_macro_t96.png")
            brake_mask_t96 = drv.capture_part_mask("brake_posX_upper_posZ")
            brake_mask_union = ImageChops.lighter(brake_mask_t55, brake_mask_t96)
            brake_mask_xor = ImageChops.difference(brake_mask_t55, brake_mask_t96)
            brake_mask_shift_px = int(sum(brake_mask_xor.histogram()[128:]))

            roller_rot_bbox_clay = compute_image_diff(clay_roller_macro_t55, clay_roller_macro_t58, roi=roller_upper_roi)
            roller_rot_mask_clay = compute_masked_diff_and_rgb(clay_roller_macro_t55, clay_roller_macro_t58, roller_upper_mask)
            brake_clamp_bbox_clay = compute_image_diff(clay_roller_macro_t55, clay_roller_macro_t96, roi=brake_upper_roi)
            brake_clamp_mask_clay = compute_masked_diff_and_rgb(clay_roller_macro_t55, clay_roller_macro_t96, brake_mask_union)

            delta_wheel_rad_55_58 = tel_macro_58["wheelRadRight"] - tel_macro_55["wheelRadRight"]
            expected_delta_rad = -(tel_macro_58["y"] - tel_macro_55["y"]) / 0.70

            roller_rotation_clay_pass = (
                roller_rot_bbox_clay["changed_px_gt3"] > 500
                and roller_rot_mask_clay["changed_px_gt3"] > 500
                and abs(delta_wheel_rad_55_58 - expected_delta_rad) < 1e-5
                and abs(delta_wheel_rad_55_58) > 1.0
            )
            brake_movement_clay_pass = (
                brake_clamp_bbox_clay["changed_px_gt3"] > 500
                and brake_clamp_mask_clay["changed_px_gt3"] > 500
                and brake_mask_shift_px > 200
                and abs(tel_macro_55["brakeClamp"] - 0.0) < 1e-6
                and abs(tel_macro_96["brakeClamp"] - 1.0) < 1e-6
                and abs(tel_macro_55["brakeGapM"] - 0.22) < 1e-6
                and abs(tel_macro_96["brakeGapM"] - 0.0) < 1e-6
            )
            gates["stage1_roller_rotation_visual_proof"] = roller_rotation_clay_pass
            gates["stage1_brake_clamp_movement_proof"] = brake_movement_clay_pass
            drv.check_gl_error("stage1_end")

            # ---------------------------------------------------------------
            # STAGE 2: Shading (F1 / F3 / F3-auto 720p & 1080p) & Relight
            # ---------------------------------------------------------------
            print("[QA] Stage 2: F1/F3/F3-auto (720p & 1080p), sun relight, object-space vs screen-locked, & interactive HUD...", flush=True)
            drv.reset_baseline()

            # 720p Hero Oblique at t=4.8 (f1, f3, f3_closeup_auto)
            drv.set_state({"camera": "cam_hero_oblique", "shadingMode": "f1", "sunPreset": "sun_default", "t": 4.8})
            f1_hero_720p_t48 = drv.capture_canvas_rgb("f1_hero_720p_t48.png")

            drv.set_state({"shadingMode": "f3"})
            f3_hero_720p_t48 = drv.capture_canvas_rgb("f3_hero_720p_t48.png")

            drv.set_state({"shadingMode": "f3_closeup_auto"})
            f3auto_hero_720p_t48 = drv.capture_canvas_rgb("f3auto_hero_720p_t48.png")

            # Additional F3 hero timeline shots (t=0.0, t=2.5, t=7.2, t=9.6)
            drv.set_state({"shadingMode": "f3", "t": 0.0})
            f3_hero_t00 = drv.capture_canvas_rgb("f3_hero_t00.png")
            drv.scrub_to(2.5)
            f3_hero_t25 = drv.capture_canvas_rgb("f3_hero_t25.png")
            drv.scrub_to(7.2)
            f3_hero_t72 = drv.capture_canvas_rgb("f3_hero_t72.png")
            drv.scrub_to(9.6)
            f3_hero_t96 = drv.capture_canvas_rgb("f3_hero_t96.png")

            # Hero Relight Stress at t=4.8
            drv.set_state({"camera": "cam_hero_oblique", "shadingMode": "f3", "sunPreset": "sun_relight_stress", "t": 4.8})
            f3_hero_relight_t48 = drv.capture_canvas_rgb("f3_hero_relight_t48.png")

            # 1080p Hero Oblique at t=4.8 (f1, f3)
            drv.set_state({"camera": "cam_hero_oblique", "shadingMode": "f1", "sunPreset": "sun_default", "t": 4.8, "width": 1920, "height": 1080})
            f1_hero_1080p_t48 = drv.capture_canvas_rgb("f1_hero_1080p_t48.png")

            drv.set_state({"shadingMode": "f3"})
            f3_hero_1080p_t48 = drv.capture_canvas_rgb("f3_hero_1080p_t48.png")

            # Restore 1280x720 for remaining 720p shots
            drv.resize(1280, 720)

            # Rear Diag F3 at t=4.8
            drv.set_state({"camera": "cam_rear_diag", "shadingMode": "f3", "sunPreset": "sun_default", "t": 4.8})
            f3_rear_diag_t48 = drv.capture_canvas_rgb("f3_rear_diag_t48.png")

            # Diag Closeup at t=4.8: f1, f3, f3_closeup_auto (in-memory), relight_stress
            drv.set_state({"camera": "cam_diag_closeup", "shadingMode": "f1", "sunPreset": "sun_default", "t": 4.8})
            f1_diag_closeup_t48 = drv.capture_canvas_rgb("f1_diag_closeup_t48.png")

            drv.set_state({"shadingMode": "f3"})
            f3_diag_closeup_t48 = drv.capture_canvas_rgb("f3_diag_closeup_t48.png")

            drv.set_state({"shadingMode": "f3_closeup_auto"})
            f3auto_diag_closeup_t48 = drv.capture_canvas_rgb(None)

            drv.set_state({"shadingMode": "f3", "sunPreset": "sun_relight_stress"})
            f3_diag_relight_t48 = drv.capture_canvas_rgb("f3_diag_relight_t48.png")

            # Directional luminance flip proof on cam_diag_closeup (and cam_hero_oblique)
            # In cam_diag_closeup (eye [-16.5, 11.2, 24.5], target [0, 0.8, 0]):
            # - Project ring_0 +X outer/upper surface & -X outer/upper surface
            drv.set_state({"camera": "cam_diag_closeup", "shadingMode": "f3", "sunPreset": "sun_default", "t": 4.8})
            diag_posX_roi = drv.project_world_aabb_roi([6.2, -3.4, 0.0], [12.4, 3.4, 12.4], pad_px=0)
            diag_negX_roi = drv.project_world_aabb_roi([-12.4, -3.4, -12.4], [-6.2, 3.4, 0.0], pad_px=0)
            # Also capture ring_0 + climber mask in diag closeup for left-vs-right structure luminance
            ring0_diag_mask = drv.capture_part_mask("ring_0")
            # Split ring0_diag_mask at ring center screen X
            ring0_center_proj = drv.project_world_point([0.0, 0.0, 0.0])
            cx_ring = int(round(ring0_center_proj["sx"]))
            ring_left_mask = ring0_diag_mask.copy()
            ring_right_mask = ring0_diag_mask.copy()
            # Zero out right half on ring_left_mask and left half on ring_right_mask
            ring_left_mask.paste(0, (cx_ring, 0, ring_left_mask.width, ring_left_mask.height))
            ring_right_mask.paste(0, (0, 0, cx_ring, ring_right_mask.height))

            diag_luma_left_default = float(ImageStat.Stat(f3_diag_closeup_t48.convert("L"), ring_left_mask).mean[0])
            diag_luma_right_default = float(ImageStat.Stat(f3_diag_closeup_t48.convert("L"), ring_right_mask).mean[0])
            diag_luma_left_relight = float(ImageStat.Stat(f3_diag_relight_t48.convert("L"), ring_left_mask).mean[0])
            diag_luma_right_relight = float(ImageStat.Stat(f3_diag_relight_t48.convert("L"), ring_right_mask).mean[0])

            # On cam_hero_oblique, check front-right (+X) cladding luminance drop under relight stress
            drv.set_state({"camera": "cam_hero_oblique", "shadingMode": "f3", "sunPreset": "sun_default", "t": 4.8})
            seg1_clad_hero_mask = drv.capture_part_mask("seg_1_cladding")
            hero_clad_luma_default = float(ImageStat.Stat(f3_hero_720p_t48.convert("L"), seg1_clad_hero_mask).mean[0])
            hero_clad_luma_relight = float(ImageStat.Stat(f3_hero_relight_t48.convert("L"), seg1_clad_hero_mask).mean[0])

            # Also check planet limb left vs right half flip on cam_hero_oblique (lower 35% of screen)
            planet_left_roi = (0, 480, 640, 720)
            planet_right_roi = (640, 480, 1280, 720)
            planet_l_def = image_mean_luma(f3_hero_720p_t48.crop(planet_left_roi))
            planet_r_def = image_mean_luma(f3_hero_720p_t48.crop(planet_right_roi))
            planet_l_rel = image_mean_luma(f3_hero_relight_t48.crop(planet_left_roi))
            planet_r_rel = image_mean_luma(f3_hero_relight_t48.crop(planet_right_roi))

            relight_hero_diff = compute_image_diff(f3_hero_720p_t48, f3_hero_relight_t48)
            relight_diag_diff = compute_image_diff(f3_diag_closeup_t48, f3_diag_relight_t48)

            # Directional flip:
            # 1) On ring_0 in diag closeup: (right - left) drops dramatically / flips from default (+X sun) to relight (-X sun),
            #    AND right-side luminance drops while left-side luminance rises or right-left delta shifts negatively by > 15!
            # 2) On cam_hero_oblique: front-right (+X) seg_1 cladding drops significantly (sun moves behind -X/-Z),
            #    AND planet limb right-minus-left flips sign (right brighter under default, left brighter under relight)!
            diag_rl_default = diag_luma_right_default - diag_luma_left_default
            diag_rl_relight = diag_luma_right_relight - diag_luma_left_relight
            planet_rl_default = planet_r_def - planet_l_def
            planet_rl_relight = planet_r_rel - planet_l_rel

            relight_directional_flip_pass = (
                relight_hero_diff["changed_px_gt3"] > 50000
                and relight_diag_diff["changed_px_gt3"] > 50000
                and (diag_rl_default - diag_rl_relight) > 15.0
                and (hero_clad_luma_default - hero_clad_luma_relight) > 15.0
                and (planet_rl_default > 0.0 and planet_rl_relight < 0.0)
            )
            gates["stage2_sun_relight_directional_flip"] = relight_directional_flip_pass

            # Object-space F3 (f3Mode=0) vs Screen-locked counterexample (f3Mode=2) verification
            # Pan cam_diag_closeup laterally (+1.4m along camera right) across the unoccluded sunlit ceramic top deck
            # of ring_0 at [4.0, 3.4, 8.8] so lighting & shadows stay invariant while the surface shifts ~57 px on screen.
            drv.set_state({"camera": "cam_diag_closeup", "shadingMode": "f1", "sunPreset": "sun_default", "f3Mode": 0, "t": 4.8})
            pt_ring_deck = [4.0, 3.4, 8.8]
            scr_pan0 = drv.project_world_point(pt_ring_deck)
            f1_pan0 = drv.capture_canvas_rgb(None)

            drv.set_state({"shadingMode": "f3", "f3Mode": 0})
            f3_obj_pan0 = drv.capture_canvas_rgb(None)

            drv.set_state({"shadingMode": "f3", "f3Mode": 2})
            f3_scr_pan0 = drv.capture_canvas_rgb(None)

            # Pure lateral shift +1.4m along camera right vector
            page.evaluate(
                """() => {
                    const r = window.__h4Elevator.renderer;
                    const c = r._resolveActiveCamera(r.lastFrameTelemetry.y);
                    const b = r.M.getCameraBasis(c);
                    const shift = r.M.vec3Scale(b.right, 1.4);
                    r.setCameraOverride({
                        ...c,
                        position_world_m: r.M.vec3Add(c.position_world_m, shift),
                        target_world_m: r.M.vec3Add(c.target_world_m, shift),
                    });
                }"""
            )
            drv.set_state({"shadingMode": "f1", "f3Mode": 0})
            scr_pan1 = drv.project_world_point(pt_ring_deck)
            f1_pan1 = drv.capture_canvas_rgb(None)

            drv.set_state({"shadingMode": "f3", "f3Mode": 0})
            f3_obj_pan1 = drv.capture_canvas_rgb(None)

            drv.set_state({"shadingMode": "f3", "f3Mode": 2})
            f3_scr_pan1 = drv.capture_canvas_rgb(None)

            # Reset camera override & f3Mode cleanly
            page.evaluate("() => window.__h4Elevator.renderer.resetCameraOrbit()")
            drv.set_state({"camera": "cam_diag_closeup", "shadingMode": "f3", "f3Mode": 0})

            f3_obj_vs_scr_diff = compute_image_diff(f3_obj_pan0, f3_scr_pan0)
            obj_tracked_mad = signed_patch_residual_mad(
                f3_obj_pan0, f1_pan0, scr_pan0["sx"], scr_pan0["sy"],
                f3_obj_pan1, f1_pan1, scr_pan1["sx"], scr_pan1["sy"],
                half_size=22,
            )
            scr_tracked_mad = signed_patch_residual_mad(
                f3_scr_pan0, f1_pan0, scr_pan0["sx"], scr_pan0["sy"],
                f3_scr_pan1, f1_pan1, scr_pan1["sx"], scr_pan1["sy"],
                half_size=22,
            )
            mid_x = 0.5 * (scr_pan0["sx"] + scr_pan1["sx"])
            mid_y = 0.5 * (scr_pan0["sy"] + scr_pan1["sy"])
            obj_screenfixed_mad = signed_patch_residual_mad(
                f3_obj_pan0, f1_pan0, mid_x, mid_y,
                f3_obj_pan1, f1_pan1, mid_x, mid_y,
                half_size=18,
            )
            scr_screenfixed_mad = signed_patch_residual_mad(
                f3_scr_pan0, f1_pan0, mid_x, mid_y,
                f3_scr_pan1, f1_pan1, mid_x, mid_y,
                half_size=18,
            )

            f3_object_space_anchor_pass = (
                f3_obj_vs_scr_diff["changed_px_gt3"] > 1000
                and f3_obj_vs_scr_diff["max_rgb_diff"] > 10
                and obj_tracked_mad < scr_tracked_mad * 0.65
                and scr_screenfixed_mad < obj_screenfixed_mad * 0.65
                and obj_tracked_mad < obj_screenfixed_mad
                and scr_screenfixed_mad < scr_tracked_mad
            )
            gates["stage2_f3_object_space_vs_screen_locked"] = f3_object_space_anchor_pass

            # Roller Macro in F1 & F3 (t=5.5, t=5.8, t=9.6)
            drv.set_state({"camera": "cam_roller_macro", "shadingMode": "f1", "sunPreset": "sun_default", "t": 5.5})
            f1_roller_macro_t55 = drv.capture_canvas_rgb("f1_roller_macro_t55.png")

            drv.set_state({"shadingMode": "f3"})
            f3_roller_macro_t55 = drv.capture_canvas_rgb("f3_roller_macro_t55.png")

            drv.set_state({"shadingMode": "f3_closeup_auto"})
            f3auto_roller_macro_t55 = drv.capture_canvas_rgb(None)

            drv.set_state({"shadingMode": "f3", "t": 5.8})
            f3_roller_macro_t58 = drv.capture_canvas_rgb("f3_roller_macro_t58.png")

            drv.scrub_to(9.6)
            f3_roller_macro_t96 = drv.capture_canvas_rgb("f3_roller_macro_t96.png")

            # Also verify F3 roller rotation & brake clamp visually
            roller_rot_bbox_f3 = compute_image_diff(f3_roller_macro_t55, f3_roller_macro_t58, roi=roller_upper_roi)
            roller_rot_mask_f3 = compute_masked_diff_and_rgb(f3_roller_macro_t55, f3_roller_macro_t58, roller_upper_mask)
            brake_clamp_bbox_f3 = compute_image_diff(f3_roller_macro_t55, f3_roller_macro_t96, roi=brake_upper_roi)

            # Shading comparison diffs
            diff_roller_f1_f3 = compute_image_diff(f1_roller_macro_t55, f3_roller_macro_t55)
            diff_roller_f1_f3auto = compute_image_diff(f1_roller_macro_t55, f3auto_roller_macro_t55)
            diff_roller_f3_f3auto = compute_image_diff(f3_roller_macro_t55, f3auto_roller_macro_t55)

            diff_diag_f1_f3 = compute_image_diff(f1_diag_closeup_t48, f3_diag_closeup_t48)
            diff_diag_f1_f3auto = compute_image_diff(f1_diag_closeup_t48, f3auto_diag_closeup_t48)
            diff_diag_f3_f3auto = compute_image_diff(f3_diag_closeup_t48, f3auto_diag_closeup_t48)

            diff_hero720_f1_f3 = compute_image_diff(f1_hero_720p_t48, f3_hero_720p_t48)
            diff_hero720_f1_f3auto = compute_image_diff(f1_hero_720p_t48, f3auto_hero_720p_t48)
            diff_hero720_f3_f3auto = compute_image_diff(f3_hero_720p_t48, f3auto_hero_720p_t48)

            diff_hero1080_f1_f3 = compute_image_diff(f1_hero_1080p_t48, f3_hero_1080p_t48)

            shading_diffs_pass = (
                diff_roller_f1_f3["changed_px_gt3"] > 1000
                and diff_diag_f1_f3["changed_px_gt3"] > 1000
                and diff_hero720_f1_f3["changed_px_gt3"] > 500
                and diff_hero1080_f1_f3["changed_px_gt3"] > 1000
                and abs(diff_roller_f1_f3["luma_delta"]) < 6.0
                and abs(diff_diag_f1_f3["luma_delta"]) < 6.0
                and abs(diff_hero720_f1_f3["luma_delta"]) < 4.0
                and abs(diff_hero1080_f1_f3["luma_delta"]) < 4.0
                and diff_hero720_f1_f3auto["mad_rgb"] < diff_hero720_f1_f3["mad_rgb"]
                and diff_roller_f3_f3auto["max_rgb_diff"] == 0
                and roller_rot_bbox_f3["changed_px_gt3"] > 500
                and brake_clamp_bbox_f3["changed_px_gt3"] > 500
            )
            gates["stage2_f1_f3_f3auto_diffs_and_exposure_parity"] = shading_diffs_pass

            # Capture full interactive UI screenshot WITH HUD visible (`ui_interactive_hud.png`)
            ui_page = context.new_page()
            ui_drv = ElevatorDriver(ui_page)
            ui_page.goto(interactive_ui_url, wait_until="domcontentloaded", timeout=30000)
            ui_drv.wait_ready(timeout_ms=30000)
            time.sleep(0.2)
            ui_hud_check = ui_page.evaluate(
                """() => {
                    const hud = document.getElementById('hud');
                    const lblTime = document.getElementById('lblTime');
                    const telY = document.getElementById('telClimberY');
                    const rect = hud ? hud.getBoundingClientRect() : null;
                    return {
                        hudVisible: Boolean(hud && !hud.classList.contains('collapsed') && rect && rect.width > 200),
                        lblTime: lblTime ? lblTime.textContent : '',
                        telClimberY: telY ? telY.textContent : '',
                        headlessBody: document.body.classList.contains('headless'),
                    };
                }"""
            )
            ui_page.screenshot(path=str(QA_FRAMES_DIR / "ui_interactive_hud.png"), type="png")
            ui_dispose = ui_drv.dispose_and_verify()
            ui_page.close()
            ui_hud_pass = (
                ui_hud_check["hudVisible"] is True
                and ui_hud_check["headlessBody"] is False
                and "4.80s" in ui_hud_check["lblTime"]
                and ui_dispose["zeroLeak"] is True
                and len(ui_drv.console_errors) == 0
                and len(ui_drv.page_errors) == 0
            )
            gates["stage2_interactive_ui_hud_capture"] = ui_hud_pass
            drv.check_gl_error("stage2_end")

            # ---------------------------------------------------------------
            # STAGE 3: 3 Single-Variable Changes & Restore (2 FULL CYCLES EACH)
            # ---------------------------------------------------------------
            print("[QA] Stage 3: 3 Single-Variable Changes & Restore (2 full cycles each)...", flush=True)
            drv.reset_baseline()
            drv.resize(1280, 720)
            base_m_t00 = drv.get_assembly_metrics()
            base_gpu_handles = base_m_t00["gpuHandles"]["totalHandles"]
            base_gpu_bytes = base_m_t00["gpuHandles"]["totalGpuBytes"]
            base_live_instances = base_m_t00["liveInstances"]
            base_live_prototypes = base_m_t00["livePrototypes"]
            base_main_draws = base_m_t00["lastFrame"]["mainDraws"]
            base_tris = base_m_t00["triangles"]
            base_apply_draws_t00 = base_m_t00["drawCalls"]
            base_joint0_y = base_m_t00["joints"][0]["nominalY"]
            base_rail_bounds = list(base_m_t00["railBoundsY"])

            base_tel_t48 = drv.scrub_to(4.8)
            base_hero_t48 = drv.capture_canvas_rgb("base_hero_t48.png")
            base_y_t48 = base_tel_t48["y"]

            # Project seg_2 center [0, 72, 0] and off-tether seg_2 point [6.0, 72.0, 0.0] & seg_2 AABB ROI on cam_hero_oblique
            seg2_center_scr = drv.project_world_point([0.0, 72.0, 0.0])
            seg2_truss_scr = drv.project_world_point([6.0, 72.0, 0.0])
            seg2_roi = drv.project_world_aabb_roi([-9.75, 48.0, -8.12], [9.75, 96.0, 8.12], pad_px=6)

            base_pick_seg2_excl_tether = drv.pick_at_screen(
                seg2_center_scr["sx"], seg2_center_scr["sy"], {"excludeIds": ["tether_0"]}
            )
            base_pick_seg2_raw_center = drv.pick_at_screen(
                seg2_center_scr["sx"], seg2_center_scr["sy"]
            )
            base_pick_seg2_truss = drv.pick_at_screen(
                seg2_truss_scr["sx"], seg2_truss_scr["sy"]
            )

            base_tel_t96 = drv.scrub_to(9.6)
            base_hero_t96 = drv.capture_canvas_rgb("base_hero_t96.png")
            base_y_t96 = base_tel_t96["y"]

            # Exact mask of seg_1_cladding on baseline cam_hero_oblique for Change 2 warm ochre RGB shift
            drv.scrub_to(4.8)
            seg1_cladding_mask_hero = drv.capture_part_mask("seg_1_cladding")

            stage3_baseline_ref = {
                "camera": "cam_hero_oblique",
                "shading_mode": "f3",
                "sun_preset": "sun_default",
                "live_instances": base_live_instances,
                "live_prototypes": base_live_prototypes,
                "live_prototype_ids": base_m_t00["livePrototypeIds"],
                "gpu_handles": base_gpu_handles,
                "gpu_bytes": base_gpu_bytes,
                "draw_calls_post_sync": base_apply_draws_t00,
                "main_draws": base_main_draws,
                "triangles": base_tris,
                "rail_bounds_y": base_rail_bounds,
                "joint0_nominal_y": base_joint0_y,
                "climber_y_t48": base_y_t48,
                "climber_y_t96": base_y_t96,
                "seg2_center_screen": {
                    "sx": round(seg2_center_scr["sx"], 3),
                    "sy": round(seg2_center_scr["sy"], 3),
                    "visible": seg2_center_scr["visible"],
                },
                "seg2_roi": list(seg2_roi) if seg2_roi else None,
                "base_pick_seg2_center_excluding_tether": base_pick_seg2_excl_tether,
                "base_pick_seg2_center_unfiltered": base_pick_seg2_raw_center,
                "base_pick_seg2_truss_unfiltered": base_pick_seg2_truss,
            }

            # ---- CHANGE 1: numSegments=3 (2 FULL CYCLES) ----
            change1_cycles: List[Dict[str, Any]] = []
            for cyc in (1, 2):
                drv.reset_baseline()
                drv.set_state({"numSegments": 3})
                m_c1 = drv.get_assembly_metrics()

                tel_c1_t48 = drv.scrub_to(4.8)
                img_c1_t48 = drv.capture_canvas_rgb("chg1_hero_seg2_t48.png" if cyc == 1 else None)

                pick_c1_center_excl = drv.pick_at_screen(
                    seg2_center_scr["sx"], seg2_center_scr["sy"], {"excludeIds": ["tether_0"]}
                )
                pick_c1_center_raw = drv.pick_at_screen(
                    seg2_center_scr["sx"], seg2_center_scr["sy"]
                )
                pick_c1_truss = drv.pick_at_screen(
                    seg2_truss_scr["sx"], seg2_truss_scr["sy"]
                )

                c1_full_diff = compute_image_diff(base_hero_t48, img_c1_t48)
                c1_seg2_roi_diff = compute_image_diff(base_hero_t48, img_c1_t48, roi=seg2_roi)

                # Independent trial climb +28 -> +72 on cam_ext_segment
                tel_tr_00 = drv.set_state(
                    {
                        "numSegments": 3,
                        "startY": 28.0,
                        "targetStopY": 72.0,
                        "camera": "cam_ext_segment",
                        "shadingMode": "f3",
                        "t": 0.0,
                    }
                )
                drv.capture_canvas_rgb("chg1_ext_trial_t00.png" if cyc == 1 else None)

                tel_tr_48 = drv.scrub_to(4.8)
                drv.capture_canvas_rgb("chg1_ext_trial_t48.png" if cyc == 1 else None)

                tel_tr_96 = drv.scrub_to(9.6)
                drv.capture_canvas_rgb("chg1_ext_trial_t96.png" if cyc == 1 else None)
                tel_tr_100 = drv.scrub_to(10.0)

                trial_stop_err = abs(tel_tr_96["y"] - 72.0)
                trial_pass = (
                    abs(tel_tr_00["y"] - 28.0) < 1e-6
                    and abs(tel_tr_00["brakeClamp"] - 1.0) < 1e-6
                    and 44.0 <= tel_tr_48["y"] <= 56.0
                    and abs(tel_tr_48["brakeClamp"] - 0.0) < 1e-6
                    and trial_stop_err == 0.0
                    and abs(tel_tr_96["brakeClamp"] - 1.0) < 1e-6
                    and abs(tel_tr_100["y"] - 72.0) < 1e-6
                    and abs(tel_tr_100["brakeClamp"] - 1.0) < 1e-6
                )

                # Restore Baseline & Verify
                drv.reset_baseline()
                m_c1_rest = drv.get_assembly_metrics()
                tel_c1_rest_48 = drv.scrub_to(4.8)
                img_c1_rest_48 = drv.capture_canvas_rgb("chg1_restored_hero_t48.png" if cyc == 1 else None)

                pick_c1_rest_center_excl = drv.pick_at_screen(
                    seg2_center_scr["sx"], seg2_center_scr["sy"], {"excludeIds": ["tether_0"]}
                )
                pick_c1_rest_truss = drv.pick_at_screen(
                    seg2_truss_scr["sx"], seg2_truss_scr["sy"]
                )

                c1_rest_full_diff = compute_image_diff(base_hero_t48, img_c1_rest_48)
                c1_rest_seg2_roi_diff = compute_image_diff(base_hero_t48, img_c1_rest_48, roi=seg2_roi)

                handle_delta = m_c1_rest["gpuHandles"]["totalHandles"] - base_gpu_handles
                gpu_bytes_delta = m_c1_rest["gpuHandles"]["totalGpuBytes"] - base_gpu_bytes
                anchor_drift_m = max(
                    abs(m_c1_rest["joints"][0]["nominalY"] - base_joint0_y),
                    abs(m_c1_rest["railBoundsY"][0] - base_rail_bounds[0]),
                    abs(m_c1_rest["railBoundsY"][1] - base_rail_bounds[1]),
                    abs(tel_c1_rest_48["y"] - base_y_t48),
                )

                cyc_pass = (
                    sorted(m_c1["addedNodeIds"]) == ["ring_1", "seg_2", "seg_2_cladding"]
                    and sorted(m_c1["rebuiltNodeIds"]) == ["ring_1", "seg_2", "seg_2_cladding"]
                    and m_c1["removedNodeIds"] == []
                    and len(m_c1["unchangedNodeIds"]) == 19
                    and len(m_c1["reusedPrototypeIds"]) == 7
                    and m_c1["newlyDownloadedPrototypes"] == []
                    and m_c1["downloadDeltaBytes"] == 0
                    and m_c1["liveInstances"] == 22
                    and m_c1["livePrototypes"] == 7
                    and m_c1["allJointsWithinTolerance"] is True
                    and len(m_c1["joints"]) == 2
                    and base_pick_seg2_excl_tether["hit"] is False
                    and base_pick_seg2_truss["hit"] is False
                    and pick_c1_center_excl["hit"] is True
                    and pick_c1_center_excl["instanceId"] in ("seg_2", "seg_2_cladding")
                    and pick_c1_center_raw["hit"] is True
                    and pick_c1_center_raw["instanceId"] in ("seg_2", "seg_2_cladding")
                    and pick_c1_truss["hit"] is True
                    and pick_c1_truss["instanceId"] in ("seg_2", "seg_2_cladding")
                    and c1_seg2_roi_diff["max_rgb_diff"] > 20
                    and c1_seg2_roi_diff["changed_px_gt3"] > 1000
                    and abs(tel_c1_t48["y"] - base_y_t48) == 0.0
                    and trial_pass
                    and pick_c1_rest_center_excl["hit"] is False
                    and pick_c1_rest_truss["hit"] is False
                    and c1_rest_full_diff["max_rgb_diff"] == 0
                    and c1_rest_seg2_roi_diff["max_rgb_diff"] == 0
                    and handle_delta == 0
                    and gpu_bytes_delta == 0
                    and anchor_drift_m == 0.0
                )

                change1_cycles.append(
                    {
                        "cycle": cyc,
                        "parameter_diff": {"numSegments": {"from": 2, "to": 3}},
                        "added_nodes": m_c1["addedNodeIds"],
                        "rebuilt_nodes": m_c1["rebuiltNodeIds"],
                        "removed_nodes": m_c1["removedNodeIds"],
                        "unchanged_nodes_count": len(m_c1["unchangedNodeIds"]),
                        "reused_prototypes_count": len(m_c1["reusedPrototypeIds"]),
                        "added_or_modified_reused_prototypes": m_c1["lastChangeDiff"]["addedOrModifiedReusedPrototypeIds"],
                        "newly_downloaded_prototypes": m_c1["newlyDownloadedPrototypes"],
                        "download_delta_bytes": m_c1["downloadDeltaBytes"],
                        "draw_calls": m_c1["drawCalls"],
                        "main_draws": m_c1["lastFrame"]["mainDraws"],
                        "triangles": m_c1["triangles"],
                        "live_instances": m_c1["liveInstances"],
                        "live_prototypes": m_c1["livePrototypes"],
                        "gpu_handles": m_c1["gpuHandles"]["totalHandles"],
                        "gpu_bytes": m_c1["gpuHandles"]["totalGpuBytes"],
                        "op_time_ms": m_c1["opTimeMs"],
                        "joints": m_c1["joints"],
                        "all_joints_within_tolerance": m_c1["allJointsWithinTolerance"],
                        "visual_and_pick_proof": {
                            "full_frame_diff_vs_baseline": c1_full_diff,
                            "seg2_roi_diff_vs_baseline": c1_seg2_roi_diff,
                            "pick_seg2_center_excl_tether_base": base_pick_seg2_excl_tether,
                            "pick_seg2_center_excl_tether_active": pick_c1_center_excl,
                            "pick_seg2_center_excl_tether_restored": pick_c1_rest_center_excl,
                            "pick_seg2_center_unfiltered_active": pick_c1_center_raw,
                            "pick_seg2_truss_unfiltered_base": base_pick_seg2_truss,
                            "pick_seg2_truss_unfiltered_active": pick_c1_truss,
                            "pick_seg2_truss_unfiltered_restored": pick_c1_rest_truss,
                        },
                        "trial_climb_28_to_72": {
                            "t00_y": tel_tr_00["y"],
                            "t00_brake_clamp": tel_tr_00["brakeClamp"],
                            "t48_y": tel_tr_48["y"],
                            "t48_v": tel_tr_48["v"],
                            "t48_brake_clamp": tel_tr_48["brakeClamp"],
                            "stop_y": tel_tr_96["y"],
                            "stop_err": trial_stop_err,
                            "brakeClamp": tel_tr_96["brakeClamp"],
                            "t100_y": tel_tr_100["y"],
                            "t100_brake_clamp": tel_tr_100["brakeClamp"],
                            "pass": trial_pass,
                        },
                        "restore_verification": {
                            "removed_nodes_on_restore": m_c1_rest["removedNodeIds"],
                            "live_instances_restored": m_c1_rest["liveInstances"],
                            "live_prototypes_restored": m_c1_rest["livePrototypes"],
                            "gpu_handles_restored": m_c1_rest["gpuHandles"]["totalHandles"],
                            "handle_retention_delta": handle_delta,
                            "gpu_bytes_delta": gpu_bytes_delta,
                            "anchor_drift_m": anchor_drift_m,
                            "restored_full_frame_diff_vs_base": c1_rest_full_diff,
                            "restored_seg2_roi_diff_vs_base": c1_rest_seg2_roi_diff,
                            "restored_max_rgb_diff": c1_rest_full_diff["max_rgb_diff"],
                            "restore_op_time_ms": m_c1_rest["opTimeMs"],
                        },
                        "pass": cyc_pass,
                    }
                )
            gates["stage3_change1_2_cycles"] = all(c["pass"] for c in change1_cycles)

            # ---- CHANGE 2: seg_1 -> cladding_ochre_service_v1 (2 FULL CYCLES) ----
            change2_cycles: List[Dict[str, Any]] = []
            for cyc in (1, 2):
                drv.reset_baseline()
                drv.set_state({"claddingOverrides": {"seg_1": "cladding_ochre_service_v1"}})
                m_c2 = drv.get_assembly_metrics()

                tel_c2_t48 = drv.scrub_to(4.8)
                img_c2_hero_t48 = drv.capture_canvas_rgb("chg2_hero_ochre_t48.png" if cyc == 1 else None)
                tel_c2_t96 = drv.scrub_to(9.6)
                drv.scrub_to(4.8)

                c2_full_diff = compute_image_diff(base_hero_t48, img_c2_hero_t48)
                c2_clad_masked = compute_masked_diff_and_rgb(
                    base_hero_t48, img_c2_hero_t48, seg1_cladding_mask_hero
                )
                base_r, base_g, base_b = c2_clad_masked["mean_rgb_a"]
                ochre_r, ochre_g, ochre_b = c2_clad_masked["mean_rgb_b"]
                warmth_base = base_r - base_b
                warmth_ochre = ochre_r - ochre_b
                warmth_shift = round(warmth_ochre - warmth_base, 4)

                # Close-up shot on cam_diag_closeup
                drv.set_state({"camera": "cam_diag_closeup", "t": 4.8})
                img_c2_diag_t48 = drv.capture_canvas_rgb("chg2_diag_ochre_t48.png" if cyc == 1 else None)
                c2_diag_diff = compute_image_diff(f3_diag_closeup_t48, img_c2_diag_t48)

                # Restore Baseline & Verify zero resource retention
                drv.reset_baseline()
                m_c2_rest = drv.get_assembly_metrics()
                tel_c2_rest_48 = drv.scrub_to(4.8)
                img_c2_rest_48 = drv.capture_canvas_rgb("chg2_restored_hero_t48.png" if cyc == 1 else None)
                c2_rest_diff = compute_image_diff(base_hero_t48, img_c2_rest_48)

                handle_delta = m_c2_rest["gpuHandles"]["totalHandles"] - base_gpu_handles
                gpu_bytes_delta = m_c2_rest["gpuHandles"]["totalGpuBytes"] - base_gpu_bytes
                traj_drift_m = max(
                    abs(tel_c2_t48["y"] - base_y_t48),
                    abs(tel_c2_t96["y"] - base_y_t96),
                )
                anchor_drift_m = max(
                    abs(m_c2_rest["joints"][0]["nominalY"] - base_joint0_y),
                    abs(m_c2_rest["railBoundsY"][0] - base_rail_bounds[0]),
                    abs(m_c2_rest["railBoundsY"][1] - base_rail_bounds[1]),
                    abs(tel_c2_rest_48["y"] - base_y_t48),
                )

                cyc_pass = (
                    m_c2["addedNodeIds"] == []
                    and m_c2["rebuiltNodeIds"] == ["seg_1_cladding"]
                    and m_c2["removedNodeIds"] == []
                    and len(m_c2["unchangedNodeIds"]) == 18
                    and len(m_c2["reusedPrototypeIds"]) == 7
                    and m_c2["newlyDownloadedPrototypes"] == ["cladding_ochre_service_v1"]
                    and m_c2["downloadDeltaBytes"] == 1176552
                    and m_c2["liveInstances"] == 19
                    and m_c2["livePrototypes"] == 8
                    and c2_clad_masked["changed_px_gt3"] > 500
                    and warmth_shift > 15.0
                    and ochre_b < base_b - 15.0
                    and traj_drift_m == 0.0
                    and "cladding_ochre_service_v1" in m_c2_rest["releasedPrototypeIds"]
                    and "cladding_ochre_service_v1" not in m_c2_rest["livePrototypeIds"]
                    and m_c2_rest["livePrototypes"] == 7
                    and handle_delta == 0
                    and gpu_bytes_delta == 0
                    and anchor_drift_m == 0.0
                    and c2_rest_diff["max_rgb_diff"] == 0
                )

                change2_cycles.append(
                    {
                        "cycle": cyc,
                        "parameter_diff": {
                            "claddingOverrides": {
                                "from": {},
                                "to": {"seg_1": "cladding_ochre_service_v1"},
                            }
                        },
                        "added_nodes": m_c2["addedNodeIds"],
                        "rebuilt_nodes": m_c2["rebuiltNodeIds"],
                        "removed_nodes": m_c2["removedNodeIds"],
                        "unchanged_nodes_count": len(m_c2["unchangedNodeIds"]),
                        "reused_prototypes_count": len(m_c2["reusedPrototypeIds"]),
                        "newly_downloaded_prototypes": m_c2["newlyDownloadedPrototypes"],
                        "download_delta_bytes": m_c2["downloadDeltaBytes"],
                        "draw_calls": m_c2["drawCalls"],
                        "main_draws": m_c2["lastFrame"]["mainDraws"],
                        "triangles": m_c2["triangles"],
                        "live_instances": m_c2["liveInstances"],
                        "live_prototypes": m_c2["livePrototypes"],
                        "gpu_handles": m_c2["gpuHandles"]["totalHandles"],
                        "gpu_bytes": m_c2["gpuHandles"]["totalGpuBytes"],
                        "op_time_ms": m_c2["opTimeMs"],
                        "visual_and_invariant_proof": {
                            "full_frame_diff_vs_baseline": c2_full_diff,
                            "seg1_cladding_masked_diff": c2_clad_masked,
                            "seg1_warmth_r_minus_b_base": round(warmth_base, 4),
                            "seg1_warmth_r_minus_b_ochre": round(warmth_ochre, 4),
                            "seg1_warmth_shift_r_minus_b": warmth_shift,
                            "diag_closeup_diff_vs_baseline": c2_diag_diff,
                            "climber_trajectory_drift_m": traj_drift_m,
                            "joints_within_tolerance": m_c2["allJointsWithinTolerance"],
                        },
                        "restore_verification": {
                            "released_prototype_ids": m_c2_rest["releasedPrototypeIds"],
                            "live_instances_restored": m_c2_rest["liveInstances"],
                            "live_prototypes_restored": m_c2_rest["livePrototypes"],
                            "gpu_handles_restored": m_c2_rest["gpuHandles"]["totalHandles"],
                            "handle_retention_delta": handle_delta,
                            "gpu_bytes_delta": gpu_bytes_delta,
                            "anchor_drift_m": anchor_drift_m,
                            "restored_full_frame_diff_vs_base": c2_rest_diff,
                            "restored_max_rgb_diff": c2_rest_diff["max_rgb_diff"],
                            "restore_op_time_ms": m_c2_rest["opTimeMs"],
                        },
                        "pass": cyc_pass,
                    }
                )
            gates["stage3_change2_2_cycles"] = all(c["pass"] for c in change2_cycles)

            # ---- CHANGE 3: targetStopY=14.0 (2 FULL CYCLES) ----
            change3_cycles: List[Dict[str, Any]] = []
            for cyc in (1, 2):
                drv.reset_baseline()
                drv.set_state({"targetStopY": 14.0})
                m_c3 = drv.get_assembly_metrics()

                tel_c3_92 = drv.scrub_to(9.2)
                tel_c3_96 = drv.scrub_to(9.6)
                img_c3_hero_96 = drv.capture_canvas_rgb("chg3_hero_stop14_t96.png" if cyc == 1 else None)
                tel_c3_100 = drv.scrub_to(10.0)
                c3_full_diff_96 = compute_image_diff(base_hero_t96, img_c3_hero_96)

                drv.set_state({"camera": "cam_diag_closeup", "t": 9.6})
                drv.capture_canvas_rgb("chg3_diag_stop14_t96.png" if cyc == 1 else None)

                # Restore Baseline & Verify
                drv.reset_baseline()
                m_c3_rest = drv.get_assembly_metrics()
                tel_c3_rest_96 = drv.scrub_to(9.6)
                img_c3_rest_96 = drv.capture_canvas_rgb("chg3_restored_hero_t96.png" if cyc == 1 else None)
                c3_rest_diff_96 = compute_image_diff(base_hero_t96, img_c3_rest_96)

                stop_err_14 = abs(tel_c3_96["y"] - 14.0)
                handle_delta = m_c3_rest["gpuHandles"]["totalHandles"] - base_gpu_handles
                gpu_bytes_delta = m_c3_rest["gpuHandles"]["totalGpuBytes"] - base_gpu_bytes
                anchor_drift_m = max(
                    abs(m_c3_rest["joints"][0]["nominalY"] - base_joint0_y),
                    abs(m_c3_rest["railBoundsY"][0] - base_rail_bounds[0]),
                    abs(m_c3_rest["railBoundsY"][1] - base_rail_bounds[1]),
                    abs(tel_c3_rest_96["y"] - base_y_t96),
                )

                cyc_pass = (
                    m_c3["addedNodeIds"] == []
                    and m_c3["rebuiltNodeIds"] == []
                    and m_c3["removedNodeIds"] == []
                    and len(m_c3["unchangedNodeIds"]) == 19
                    and len(m_c3["reusedPrototypeIds"]) == 7
                    and m_c3["newlyDownloadedPrototypes"] == []
                    and m_c3["downloadDeltaBytes"] == 0
                    and m_c3["lastFrame"]["mainDraws"] == base_main_draws
                    and m_c3["triangles"] == base_tris
                    and m_c3["liveInstances"] == 19
                    and m_c3["livePrototypes"] == 7
                    and stop_err_14 == 0.0
                    and abs(tel_c3_92["y"] - 14.0) < 1e-6
                    and abs(tel_c3_100["y"] - 14.0) < 1e-6
                    and abs(tel_c3_96["brakeClamp"] - 1.0) < 1e-6
                    and abs(tel_c3_96["v"]) < 1e-6
                    and c3_full_diff_96["max_rgb_diff"] > 20
                    and c3_full_diff_96["changed_px_gt3"] > 500
                    and abs(tel_c3_rest_96["y"] - 28.0) < 1e-6
                    and abs(tel_c3_rest_96["brakeClamp"] - 1.0) < 1e-6
                    and handle_delta == 0
                    and gpu_bytes_delta == 0
                    and anchor_drift_m == 0.0
                    and c3_rest_diff_96["max_rgb_diff"] == 0
                )

                change3_cycles.append(
                    {
                        "cycle": cyc,
                        "parameter_diff": {"targetStopY": {"from": 28.0, "to": 14.0}},
                        "added_nodes": m_c3["addedNodeIds"],
                        "rebuilt_nodes": m_c3["rebuiltNodeIds"],
                        "removed_nodes": m_c3["removedNodeIds"],
                        "unchanged_nodes_count": len(m_c3["unchangedNodeIds"]),
                        "reused_prototypes_count": len(m_c3["reusedPrototypeIds"]),
                        "newly_downloaded_prototypes": m_c3["newlyDownloadedPrototypes"],
                        "download_delta_bytes": m_c3["downloadDeltaBytes"],
                        "draw_calls": m_c3["drawCalls"],
                        "main_draws": m_c3["lastFrame"]["mainDraws"],
                        "triangles": m_c3["triangles"],
                        "draws_and_tris_unchanged_vs_baseline": (
                            m_c3["lastFrame"]["mainDraws"] == base_main_draws
                            and m_c3["triangles"] == base_tris
                        ),
                        "live_instances": m_c3["liveInstances"],
                        "live_prototypes": m_c3["livePrototypes"],
                        "gpu_handles": m_c3["gpuHandles"]["totalHandles"],
                        "gpu_bytes": m_c3["gpuHandles"]["totalGpuBytes"],
                        "op_time_ms": m_c3["opTimeMs"],
                        "stop_verification": {
                            "t92_y": tel_c3_92["y"],
                            "t96_y": tel_c3_96["y"],
                            "t100_y": tel_c3_100["y"],
                            "stop_err_m": stop_err_14,
                            "brakeClamp": tel_c3_96["brakeClamp"],
                            "t96_v": tel_c3_96["v"],
                            "full_frame_diff_t96_vs_baseline": c3_full_diff_96,
                        },
                        "restore_verification": {
                            "live_instances_restored": m_c3_rest["liveInstances"],
                            "live_prototypes_restored": m_c3_rest["livePrototypes"],
                            "gpu_handles_restored": m_c3_rest["gpuHandles"]["totalHandles"],
                            "handle_retention_delta": handle_delta,
                            "gpu_bytes_delta": gpu_bytes_delta,
                            "anchor_drift_m": anchor_drift_m,
                            "restored_t96_y": tel_c3_rest_96["y"],
                            "restored_full_frame_diff_vs_base_t96": c3_rest_diff_96,
                            "restored_max_rgb_diff": c3_rest_diff_96["max_rgb_diff"],
                            "restore_op_time_ms": m_c3_rest["opTimeMs"],
                        },
                        "pass": cyc_pass,
                    }
                )
            gates["stage3_change3_2_cycles"] = all(c["pass"] for c in change3_cycles)
            drv.check_gl_error("stage3_end")

            # ---------------------------------------------------------------
            # STAGE 4: Counterexamples (CE1 Shrunk Bore, CE2 Misaligned Rail)
            # ---------------------------------------------------------------
            print("[QA] Stage 4: Counterexamples CE1 & CE2 + clean restore...", flush=True)

            # CE1: Shrunk Ring Bore
            drv.reset_baseline()
            drv.set_state({"ceShrunkRingBore": True})
            m_ce1 = drv.get_assembly_metrics()

            drv.set_state({"camera": "cam_diag_closeup", "shadingMode": "clay", "t": 4.8})
            ce1_clay_diag = drv.capture_canvas_rgb("ce1_shrunk_bore_clay_diag.png")
            ce1_clay_diff = compute_image_diff(clay_diag_closeup_t48, ce1_clay_diag)

            drv.set_state({"shadingMode": "f3"})
            ce1_f3_diag = drv.capture_canvas_rgb("ce1_shrunk_bore_f3_diag.png")
            ce1_f3_diff = compute_image_diff(f3_diag_closeup_t48, ce1_f3_diag)

            drv.reset_baseline()
            m_ce1_rest = drv.get_assembly_metrics()
            drv.scrub_to(4.8)
            ce1_rest_img = drv.capture_canvas_rgb(None)
            ce1_rest_diff = compute_image_diff(base_hero_t48, ce1_rest_img)
            ce1_handle_delta = m_ce1_rest["gpuHandles"]["totalHandles"] - base_gpu_handles
            ce1_bytes_delta = m_ce1_rest["gpuHandles"]["totalGpuBytes"] - base_gpu_bytes

            ce1_pass = (
                m_ce1["rebuiltNodeIds"] == ["ring_0"]
                and m_ce1["newlyDownloadedPrototypes"] == ["ce_coupling_ring_shrunk_bore"]
                and m_ce1["downloadDeltaBytes"] == 715460
                and m_ce1["joints"][0]["ringPrototype"] == "ce_coupling_ring_shrunk_bore"
                and ce1_clay_diff["max_rgb_diff"] > 20
                and ce1_clay_diff["changed_px_gt3"] > 1000
                and ce1_f3_diff["max_rgb_diff"] > 20
                and ce1_f3_diff["changed_px_gt3"] > 1000
                and "ce_coupling_ring_shrunk_bore" in m_ce1_rest["releasedPrototypeIds"]
                and "ce_coupling_ring_shrunk_bore" not in m_ce1_rest["livePrototypeIds"]
                and ce1_handle_delta == 0
                and ce1_bytes_delta == 0
                and ce1_rest_diff["max_rgb_diff"] == 0
            )
            gates["stage4_ce1_shrunk_ring_bore"] = ce1_pass

            # CE2: Misaligned Rail
            drv.reset_baseline()
            drv.set_state({"ceMisalignedRail": True})
            m_ce2 = drv.get_assembly_metrics()

            drv.set_state({"camera": "cam_diag_closeup", "shadingMode": "clay", "t": 4.8})
            ce2_clay_diag = drv.capture_canvas_rgb("ce2_misaligned_rail_clay_diag.png")
            ce2_clay_diff = compute_image_diff(clay_diag_closeup_t48, ce2_clay_diag)

            drv.set_state({"shadingMode": "f3"})
            ce2_f3_diag = drv.capture_canvas_rgb("ce2_misaligned_rail_f3_diag.png")
            ce2_f3_diff = compute_image_diff(f3_diag_closeup_t48, ce2_f3_diag)

            drv.reset_baseline()
            m_ce2_rest = drv.get_assembly_metrics()
            drv.scrub_to(4.8)
            ce2_rest_img = drv.capture_canvas_rgb(None)
            ce2_rest_diff = compute_image_diff(base_hero_t48, ce2_rest_img)
            ce2_handle_delta = m_ce2_rest["gpuHandles"]["totalHandles"] - base_gpu_handles
            ce2_bytes_delta = m_ce2_rest["gpuHandles"]["totalGpuBytes"] - base_gpu_bytes

            j0_ce2 = m_ce2["joints"][0]
            ce2_pass = (
                m_ce2["allJointsWithinTolerance"] is False
                and j0_ce2["withinTolerance"] is False
                and abs(j0_ce2["endpointMisalignmentM"] - 0.65) < 1e-4
                and abs(j0_ce2["tangentDeviationDeg"] - 3.5) < 1e-3
                and m_ce2["downloadDeltaBytes"] == 0
                and ce2_clay_diff["max_rgb_diff"] > 20
                and ce2_clay_diff["changed_px_gt3"] > 1000
                and ce2_f3_diff["max_rgb_diff"] > 20
                and ce2_f3_diff["changed_px_gt3"] > 1000
                and m_ce2_rest["allJointsWithinTolerance"] is True
                and ce2_handle_delta == 0
                and ce2_bytes_delta == 0
                and ce2_rest_diff["max_rgb_diff"] == 0
            )
            gates["stage4_ce2_misaligned_rail"] = ce2_pass
            drv.check_gl_error("stage4_end")

            # ---------------------------------------------------------------
            # STAGE 5: Strictly Serial Benchmarks (720p & 1080p) + Spike + Zero-Leak Dispose
            # ---------------------------------------------------------------
            print("[QA] Stage 5: Serial benchmarks (720p x8, 1080p x2), planet cache miss spike, & disposeAndVerify...", flush=True)
            serial_bench_cases = [
                # 1280x720 (8 cases)
                ("clay", 1280, 720, {"camera": "cam_hero_oblique", "shadingMode": "clay", "sunPreset": "sun_default"}),
                ("f1", 1280, 720, {"camera": "cam_hero_oblique", "shadingMode": "f1", "sunPreset": "sun_default"}),
                ("f3", 1280, 720, {"camera": "cam_hero_oblique", "shadingMode": "f3", "sunPreset": "sun_default"}),
                ("f3_closeup_auto", 1280, 720, {"camera": "cam_hero_oblique", "shadingMode": "f3_closeup_auto", "sunPreset": "sun_default"}),
                ("chg1_3seg_f3", 1280, 720, {"camera": "cam_hero_oblique", "shadingMode": "f3", "numSegments": 3}),
                ("chg2_ochre_f3", 1280, 720, {"camera": "cam_hero_oblique", "shadingMode": "f3", "claddingOverrides": {"seg_1": "cladding_ochre_service_v1"}}),
                ("chg3_stop14_f3", 1280, 720, {"camera": "cam_hero_oblique", "shadingMode": "f3", "targetStopY": 14.0}),
                ("diag_closeup_f3", 1280, 720, {"camera": "cam_diag_closeup", "shadingMode": "f3", "sunPreset": "sun_default"}),
                # 1920x1080 (2 cases)
                ("f1_1080p", 1920, 1080, {"camera": "cam_hero_oblique", "shadingMode": "f1", "sunPreset": "sun_default"}),
                ("f3_1080p", 1920, 1080, {"camera": "cam_hero_oblique", "shadingMode": "f3", "sunPreset": "sun_default"}),
            ]

            benchmarks_720p: Dict[str, Any] = {}
            benchmarks_1080p: Dict[str, Any] = {}
            for name, w, h, patch in serial_bench_cases:
                print(f"  [Bench] {name} ({w}x{h})...", flush=True)
                res = run_serial_benchmark_case(
                    drv,
                    name=name,
                    width=w,
                    height=h,
                    state_patch=patch,
                    warmup_frames=3,
                    repeats=2,
                    frames_per_repeat=8,
                )
                if w == 1280 and h == 720:
                    benchmarks_720p[name] = res
                else:
                    benchmarks_1080p[name] = res

            # Camera-switch planet-cache miss spike (1280x720, f3) measured inside browser with 1x1 gl.readPixels
            drv.reset_baseline()
            drv.resize(1280, 720)
            drv.set_state({"camera": "cam_hero_oblique", "shadingMode": "f3", "t": 4.8})
            planet_spike = page.evaluate(
                """async () => {
                    const api = window.__h4Elevator;
                    const r = api.renderer;
                    const gl = r.gl;
                    const px = new Uint8Array(4);
                    // Warm steady state on cam_hero_oblique
                    r.renderFrame(4.8);
                    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
                    const tSteady0 = performance.now();
                    r.renderFrame(4.9);
                    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
                    const steadyHeroMs = performance.now() - tSteady0;

                    // Switch to cam_diag_closeup WITHOUT rendering first, then time the first frame (planet cache miss)
                    await r.setState({ camera: 'cam_diag_closeup', _skipRender: true });
                    const tMiss0 = performance.now();
                    const telMiss = r.renderFrame(4.9);
                    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
                    const missFrameMs = performance.now() - tMiss0;

                    // Next frame on same cam_diag_closeup (planet cache hit)
                    const tHit0 = performance.now();
                    const telHit = r.renderFrame(5.0);
                    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
                    const postMissHitMs = performance.now() - tHit0;

                    return {
                        steady_hero_cached_ms: Number(steadyHeroMs.toFixed(3)),
                        camera_switch_planet_miss_frame_ms: Number(missFrameMs.toFixed(3)),
                        post_switch_cached_frame_ms: Number(postMissHitMs.toFixed(3)),
                        planet_cache_miss_spike_delta_ms: Number((missFrameMs - postMissHitMs).toFixed(3)),
                        miss_planet_draws: telMiss.planetDraws,
                        hit_planet_draws: telHit.planetDraws,
                    };
                }"""
            )

            drv.check_gl_error("pre_dispose")
            dispose_result = drv.dispose_and_verify()
            post_dispose_gl_err = int(
                page.evaluate(
                    "() => window.__h4Elevator && window.__h4Elevator.renderer && window.__h4Elevator.renderer.gl ? window.__h4Elevator.renderer.gl.getError() : 0"
                )
            )
            if post_dispose_gl_err != 0:
                drv.gl_errors.append({"label": "post_dispose", "gl_error": post_dispose_gl_err})

            zero_leak_pass = (
                dispose_result["before"]["totalHandles"] > 0
                and dispose_result["totalRemainingHandles"] == 0
                and dispose_result["activeRafCount"] == 0
                and dispose_result["zeroLeak"] is True
            )
            bench_sanity_pass = (
                len(benchmarks_720p) == 8
                and len(benchmarks_1080p) == 2
                and all(b["pooled_median_ms"] > 0 for b in benchmarks_720p.values())
                and all(b["pooled_median_ms"] > 0 for b in benchmarks_1080p.values())
                and planet_spike["miss_planet_draws"] == 3
                and planet_spike["hit_planet_draws"] == 2
            )
            gates["stage5_serial_benchmarks_completed"] = bench_sanity_pass
            gates["stage5_zero_leak_dispose"] = zero_leak_pass

            zero_console_and_page_errors = (
                len(drv.console_errors) == 0
                and len(drv.page_errors) == 0
                and len(drv.failed_requests) == 0
                and len(drv.http_errors) == 0
            )
            zero_gl_errors = len(drv.gl_errors) == 0
            gates["zero_console_and_page_errors"] = zero_console_and_page_errors
            gates["zero_gl_errors"] = zero_gl_errors

            browser.close()

        # Verify all 43 required PNG files exist and have expected dimensions
        required_pngs: List[Tuple[str, Tuple[int, int]]] = [
            # Stage 1 Clay (7)
            ("clay_hero_t00.png", (1280, 720)),
            ("clay_hero_t48.png", (1280, 720)),
            ("clay_hero_t96.png", (1280, 720)),
            ("clay_diag_closeup_t48.png", (1280, 720)),
            ("clay_rear_diag_t48.png", (1280, 720)),
            ("clay_roller_macro_t55.png", (1280, 720)),
            ("clay_roller_macro_t96.png", (1280, 720)),
            # Stage 2 Shading & Relight (19)
            ("f1_hero_720p_t48.png", (1280, 720)),
            ("f3_hero_720p_t48.png", (1280, 720)),
            ("f3auto_hero_720p_t48.png", (1280, 720)),
            ("f1_hero_1080p_t48.png", (1920, 1080)),
            ("f3_hero_1080p_t48.png", (1920, 1080)),
            ("f1_diag_closeup_t48.png", (1280, 720)),
            ("f3_diag_closeup_t48.png", (1280, 720)),
            ("f1_roller_macro_t55.png", (1280, 720)),
            ("f3_roller_macro_t55.png", (1280, 720)),
            ("f3_roller_macro_t58.png", (1280, 720)),
            ("f3_roller_macro_t96.png", (1280, 720)),
            ("f3_hero_relight_t48.png", (1280, 720)),
            ("f3_diag_relight_t48.png", (1280, 720)),
            ("f3_rear_diag_t48.png", (1280, 720)),
            ("f3_hero_t00.png", (1280, 720)),
            ("f3_hero_t25.png", (1280, 720)),
            ("f3_hero_t72.png", (1280, 720)),
            ("f3_hero_t96.png", (1280, 720)),
            ("ui_interactive_hud.png", (1280, 720)),
            # Stage 3 Changes & Restore (13)
            ("base_hero_t48.png", (1280, 720)),
            ("base_hero_t96.png", (1280, 720)),
            ("chg1_hero_seg2_t48.png", (1280, 720)),
            ("chg1_ext_trial_t00.png", (1280, 720)),
            ("chg1_ext_trial_t48.png", (1280, 720)),
            ("chg1_ext_trial_t96.png", (1280, 720)),
            ("chg1_restored_hero_t48.png", (1280, 720)),
            ("chg2_hero_ochre_t48.png", (1280, 720)),
            ("chg2_diag_ochre_t48.png", (1280, 720)),
            ("chg2_restored_hero_t48.png", (1280, 720)),
            ("chg3_hero_stop14_t96.png", (1280, 720)),
            ("chg3_diag_stop14_t96.png", (1280, 720)),
            ("chg3_restored_hero_t96.png", (1280, 720)),
            # Stage 4 Counterexamples (4)
            ("ce1_shrunk_bore_clay_diag.png", (1280, 720)),
            ("ce1_shrunk_bore_f3_diag.png", (1280, 720)),
            ("ce2_misaligned_rail_clay_diag.png", (1280, 720)),
            ("ce2_misaligned_rail_f3_diag.png", (1280, 720)),
        ]

        frame_inventory: List[Dict[str, Any]] = []
        all_frames_valid = True
        for fname, exp_size in required_pngs:
            fpath = QA_FRAMES_DIR / fname
            if not fpath.exists():
                all_frames_valid = False
                frame_inventory.append({"file": fname, "exists": False, "expected_size": list(exp_size)})
                continue
            with Image.open(fpath) as im:
                sz = im.size
            ok = sz == exp_size and fpath.stat().st_size > 1000
            if not ok:
                all_frames_valid = False
            frame_inventory.append(
                {
                    "file": fname,
                    "exists": True,
                    "size": list(sz),
                    "expected_size": list(exp_size),
                    "bytes": fpath.stat().st_size,
                    "pass": ok,
                }
            )
        gates["all_43_qa_frames_verified"] = all_frames_valid

        # Assemble structured report
        report["schema_version"] = "1.0.0"
        report["experiment_id"] = spec.get("experiment_id", "H4_SPACE_ELEVATOR_T8")
        report["task_id"] = spec.get("task_id", "T8")
        report["elapsed_s"] = round(time.perf_counter() - t_suite_start, 2)

        report["stage1_clay_and_playback"] = {
            "zero_console_and_page_errors": zero_console_and_page_errors,
            "zero_gl_errors": zero_gl_errors,
            "console_errors": drv.console_errors,
            "console_warnings_count": len(drv.console_warnings),
            "console_warnings_sample": drv.console_warnings[:10],
            "page_errors": drv.page_errors,
            "failed_requests": drv.failed_requests,
            "http_errors": drv.http_errors,
            "gl_errors": drv.gl_errors,
            "strict_lazy_init": {
                "live_prototypes": init_metrics["livePrototypes"],
                "live_instances": init_metrics["liveInstances"],
                "live_prototype_ids": init_protos,
                "pass": strict_lazy_init_pass,
            },
            "scrub_determinism": {
                "sequence": "direct t=4.8 vs 0.0 -> 8.5 -> 2.0 -> 4.8",
                "pixel_diff": scrub_diff,
                "y_direct": tel_clay_t48_direct["y"],
                "y_scrubbed": tel_clay_t48_scrubbed["y"],
                "wheel_rad_right_direct": tel_clay_t48_direct["wheelRadRight"],
                "wheel_rad_right_scrubbed": tel_clay_t48_scrubbed["wheelRadRight"],
                "pass": scrub_determinism_pass,
            },
            "no_end_frame_teleport": {
                "t92_vs_t100_pixel_diff": end_hold_diff,
                "t92_climber_y": tel_92["y"],
                "t100_climber_y": tel_100["y"],
                "t100_brake_clamp": tel_100["brakeClamp"],
                "t100_velocity": tel_100["v"],
                "play_at_t100_playing": st_after_play_at_100["playing"],
                "play_at_t100_t": st_after_play_at_100["t"],
                "play_at_t100_climber_y": tel_after_play_at_100["y"],
                "pass": no_end_teleport_pass,
            },
            "explicit_reset_trip": {
                "t_after_reset": tel_reset["t"],
                "climber_y_after_reset": tel_reset["y"],
                "brake_clamp_after_reset": tel_reset["brakeClamp"],
                "playing_after_reset": tel_reset["playing"],
                "diff_vs_original_t00": reset_trip_diff,
                "pass": reset_trip_pass,
            },
            "roller_rotation_visual_proof": {
                "camera": "cam_roller_macro",
                "t_a": 5.5,
                "t_b": 5.8,
                "climber_y_a": tel_macro_55["y"],
                "climber_y_b": tel_macro_58["y"],
                "wheel_rad_right_a": tel_macro_55["wheelRadRight"],
                "wheel_rad_right_b": tel_macro_58["wheelRadRight"],
                "delta_wheel_rad_measured": round(delta_wheel_rad_55_58, 6),
                "delta_wheel_rad_expected": round(expected_delta_rad, 6),
                "roller_upper_bbox": list(roller_upper_roi) if roller_upper_roi else None,
                "clay_bbox_diff": roller_rot_bbox_clay,
                "clay_exact_roller_mask_diff": roller_rot_mask_clay,
                "f3_bbox_diff": roller_rot_bbox_f3,
                "f3_exact_roller_mask_diff": roller_rot_mask_f3,
                "pass": roller_rotation_clay_pass,
            },
            "brake_clamp_movement_proof": {
                "camera": "cam_roller_macro",
                "t_open": 5.5,
                "t_clamped": 9.6,
                "open_brake_clamp": tel_macro_55["brakeClamp"],
                "open_gap_m": tel_macro_55["brakeGapM"],
                "open_inner_z_m": tel_macro_55["brakePadInnerZ"],
                "clamped_brake_clamp": tel_macro_96["brakeClamp"],
                "clamped_gap_m": tel_macro_96["brakeGapM"],
                "clamped_inner_z_m": tel_macro_96["brakePadInnerZ"],
                "brake_upper_bbox": list(brake_upper_roi) if brake_upper_roi else None,
                "brake_mask_xor_shift_px": brake_mask_shift_px,
                "clay_bbox_diff": brake_clamp_bbox_clay,
                "clay_mask_union_diff": brake_clamp_mask_clay,
                "f3_bbox_diff": brake_clamp_bbox_f3,
                "pass": brake_movement_clay_pass,
            },
            "pass": (
                zero_console_and_page_errors
                and zero_gl_errors
                and strict_lazy_init_pass
                and scrub_determinism_pass
                and no_end_teleport_pass
                and reset_trip_pass
                and roller_rotation_clay_pass
                and brake_movement_clay_pass
            ),
        }

        report["stage2_shading_and_relight"] = {
            "f1_vs_f3_vs_f3auto": {
                "cam_roller_macro_720p_t55": {
                    "f1_vs_f3": diff_roller_f1_f3,
                    "f1_vs_f3_closeup_auto": diff_roller_f1_f3auto,
                    "f3_vs_f3_closeup_auto": diff_roller_f3_f3auto,
                },
                "cam_diag_closeup_720p_t48": {
                    "f1_vs_f3": diff_diag_f1_f3,
                    "f1_vs_f3_closeup_auto": diff_diag_f1_f3auto,
                    "f3_vs_f3_closeup_auto": diff_diag_f3_f3auto,
                },
                "cam_hero_oblique_720p_t48": {
                    "f1_vs_f3": diff_hero720_f1_f3,
                    "f1_vs_f3_closeup_auto": diff_hero720_f1_f3auto,
                    "f3_vs_f3_closeup_auto": diff_hero720_f3_f3auto,
                },
                "cam_hero_oblique_1080p_t48": {
                    "f1_vs_f3": diff_hero1080_f1_f3,
                },
                "pass": shading_diffs_pass,
            },
            "sun_relight_stress": {
                "cam_hero_oblique_diff": relight_hero_diff,
                "cam_diag_closeup_diff": relight_diag_diff,
                "directional_luminance_flip_proof": {
                    "diag_ring0_left_luma_default": round(diag_luma_left_default, 4),
                    "diag_ring0_right_luma_default": round(diag_luma_right_default, 4),
                    "diag_ring0_right_minus_left_default": round(diag_rl_default, 4),
                    "diag_ring0_left_luma_relight": round(diag_luma_left_relight, 4),
                    "diag_ring0_right_luma_relight": round(diag_luma_right_relight, 4),
                    "diag_ring0_right_minus_left_relight": round(diag_rl_relight, 4),
                    "diag_ring0_rl_shift": round(diag_rl_relight - diag_rl_default, 4),
                    "hero_seg1_cladding_luma_default": round(hero_clad_luma_default, 4),
                    "hero_seg1_cladding_luma_relight": round(hero_clad_luma_relight, 4),
                    "hero_planet_left_luma_default": round(planet_l_def, 4),
                    "hero_planet_right_luma_default": round(planet_r_def, 4),
                    "hero_planet_right_minus_left_default": round(planet_rl_default, 4),
                    "hero_planet_left_luma_relight": round(planet_l_rel, 4),
                    "hero_planet_right_luma_relight": round(planet_r_rel, 4),
                    "hero_planet_right_minus_left_relight": round(planet_rl_relight, 4),
                    "pass": relight_directional_flip_pass,
                },
                "pass": relight_directional_flip_pass,
            },
            "object_space_f3_vs_screen_locked_ce": {
                "f3Mode_exposed_in_setState": True,
                "probe_method": "lateral_camera_pan_1.4m_on_unoccluded_ring0_ceramic_deck",
                "direct_diff_f3Mode0_vs_f3Mode2_diag_t48": f3_obj_vs_scr_diff,
                "tracked_ring0_deck_world_m": pt_ring_deck,
                "tracked_ring0_deck_pan0_screen": [round(scr_pan0["sx"], 2), round(scr_pan0["sy"], 2)],
                "tracked_ring0_deck_pan1_screen": [round(scr_pan1["sx"], 2), round(scr_pan1["sy"], 2)],
                "screen_shift_px": round(abs(scr_pan1["sx"] - scr_pan0["sx"]), 2),
                "object_space_f3Mode0_object_tracked_residual_mad": round(obj_tracked_mad, 4),
                "screen_locked_f3Mode2_object_tracked_residual_mad": round(scr_tracked_mad, 4),
                "object_space_f3Mode0_screen_fixed_residual_mad": round(obj_screenfixed_mad, 4),
                "screen_locked_f3Mode2_screen_fixed_residual_mad": round(scr_screenfixed_mad, 4),
                "proof_summary": "Object-space F3 strokes track rigidly with the 3D surface across a 57px lateral camera pan (low object-tracked residual MAD, high screen-fixed MAD), whereas screen-locked f3Mode=2 stays glued to screen coordinates (low screen-fixed MAD, high object-tracked swimming MAD).",
                "pass": f3_object_space_anchor_pass,
            },
            "interactive_ui_hud_screenshot": {
                "file": "ui_interactive_hud.png",
                **ui_hud_check,
                "ui_page_dispose_zero_leak": ui_dispose["zeroLeak"],
                "pass": ui_hud_pass,
            },
            "pass": (
                shading_diffs_pass
                and relight_directional_flip_pass
                and f3_object_space_anchor_pass
                and ui_hud_pass
            ),
        }

        report["stage3_three_changes_and_restore_cycles"] = {
            "baseline_reference": stage3_baseline_ref,
            "change_1_extend_segment": {
                "cycles_run": len(change1_cycles),
                "cycles": change1_cycles,
                "pass": gates["stage3_change1_2_cycles"],
            },
            "change_2_swap_cladding": {
                "cycles_run": len(change2_cycles),
                "cycles": change2_cycles,
                "pass": gates["stage3_change2_2_cycles"],
            },
            "change_3_relocate_stop": {
                "cycles_run": len(change3_cycles),
                "cycles": change3_cycles,
                "pass": gates["stage3_change3_2_cycles"],
            },
            "pass": (
                gates["stage3_change1_2_cycles"]
                and gates["stage3_change2_2_cycles"]
                and gates["stage3_change3_2_cycles"]
            ),
        }

        report["stage4_counterexamples"] = {
            "ce1_shrunk_ring_bore": {
                "rebuilt_nodes": m_ce1["rebuiltNodeIds"],
                "newly_downloaded_prototypes": m_ce1["newlyDownloadedPrototypes"],
                "download_delta_bytes": m_ce1["downloadDeltaBytes"],
                "ring0_prototype": m_ce1["joints"][0]["ringPrototype"],
                "clay_diag_diff_vs_baseline": ce1_clay_diff,
                "f3_diag_diff_vs_baseline": ce1_f3_diff,
                "restore_released_prototypes": m_ce1_rest["releasedPrototypeIds"],
                "restore_handle_delta": ce1_handle_delta,
                "restore_gpu_bytes_delta": ce1_bytes_delta,
                "restore_max_rgb_diff": ce1_rest_diff["max_rgb_diff"],
                "pass": ce1_pass,
            },
            "ce2_misaligned_rail": {
                "rebuilt_nodes": m_ce2["rebuiltNodeIds"],
                "download_delta_bytes": m_ce2["downloadDeltaBytes"],
                "all_joints_within_tolerance": m_ce2["allJointsWithinTolerance"],
                "joint_0": j0_ce2,
                "clay_diag_diff_vs_baseline": ce2_clay_diff,
                "f3_diag_diff_vs_baseline": ce2_f3_diff,
                "restore_all_joints_within_tolerance": m_ce2_rest["allJointsWithinTolerance"],
                "restore_handle_delta": ce2_handle_delta,
                "restore_gpu_bytes_delta": ce2_bytes_delta,
                "restore_max_rgb_diff": ce2_rest_diff["max_rgb_diff"],
                "pass": ce2_pass,
            },
            "pass": ce1_pass and ce2_pass,
        }

        report["stage5_serial_benchmarks_and_zero_leak"] = {
            "cold_page_load_ms": cold_page_load_ms,
            "init_timing_ms": init_metrics.get("initTimingMs", {}),
            "camera_switch_planet_cache_miss_spike": planet_spike,
            "benchmarks_1280x720": benchmarks_720p,
            "benchmarks_1920x1080": benchmarks_1080p,
            "dispose_and_verify": dispose_result,
            "post_dispose_gl_error": post_dispose_gl_err,
            "pass": bench_sanity_pass and zero_leak_pass,
        }

        report["qa_frames_inventory"] = {
            "directory": str(QA_FRAMES_DIR),
            "required_count": len(required_pngs),
            "verified_count": sum(1 for item in frame_inventory if item.get("pass")),
            "all_valid": all_frames_valid,
            "frames": frame_inventory,
        }

        overall_pass = all(gates.values())
        report["gates"] = gates
        report["overall_pass"] = overall_pass

        DELIVERABLES_DIR.mkdir(parents=True, exist_ok=True)
        sanitized = sanitize_json(report)
        with open(REPORT_PATH, "w", encoding="utf-8") as fh:
            json.dump(sanitized, fh, indent=2, allow_nan=False)

        return sanitized
    finally:
        stop_static_server(server_proc)


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Starfire H4 (T8) Orbital Space Elevator Headless QA & Serial Benchmark Suite"
    )
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8134)
    args = ap.parse_args()

    report = run_qa(args.host, args.port)
    print("\n================ H4 ELEVATOR QA SUMMARY ================", flush=True)
    for k, v in report["gates"].items():
        status = "PASS" if v else "FAIL"
        print(f"  [{status}] {k}", flush=True)
    print(f"  Elapsed: {report['elapsed_s']}s", flush=True)
    print(f"  Report:  {REPORT_PATH}", flush=True)
    print(f"  Frames:  {report['qa_frames_inventory']['verified_count']}/{report['qa_frames_inventory']['required_count']} in {QA_FRAMES_DIR}", flush=True)
    print(f"  OVERALL: {'PASS' if report['overall_pass'] else 'FAIL'}", flush=True)
    print("========================================================\n", flush=True)
    return 0 if report["overall_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
