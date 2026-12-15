#!/usr/bin/env python3
"""
Starfire Experiment H4b (T8) — Automated Headless WebGL2 QA & Serial Benchmark Suite.

Pure Python 3.12 + Playwright + Pillow (ZERO numpy).
Launches a local static server (`web/serve.py`) SOLO on `--port` (default 8144),
drives `window.__h4bElevator` in headless Chromium (WebGL2 SwiftShader), captures
all 25 curated PNG frames under `deliverables/qa_frames/`, validates all required
gates (2/3/10 scale matrix, 10->2 restoration x2 cycles, Mode A vs B pixel parity,
seg_5 cladding swap isolation x2 cycles, CE-B1 bleed catch, CE-G1 joint_5 catch,
Mode C local shadow sharpness + threshold ramp + static non-swimming, 1080p
representative metrics & single-trip playback determinism, 16 strictly serial
SwiftShader benchmarks, and zero-leak disposeAndVerify on both headless & HUD pages),
and writes `deliverables/h4b_qa_report.json`.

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
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageChops, ImageStat
from playwright.sync_api import Page, sync_playwright

ROOT_DIR = Path(__file__).resolve().parents[1]
DELIVERABLES_DIR = ROOT_DIR / "deliverables"
QA_FRAMES_DIR = DELIVERABLES_DIR / "qa_frames"
REPORT_PATH = DELIVERABLES_DIR / "h4b_qa_report.json"
SPEC_PATH = ROOT_DIR / "elevator_h4b_spec.json"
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


# =============================================================================
# 1. Pure Pillow Image, Mask & Gradient Helpers (Zero numpy)
# =============================================================================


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


def percentile_from_hist(hist: Sequence[int], frac: float) -> float:
    total = sum(hist)
    if total <= 0:
        return 0.0
    target = frac * total
    acc = 0
    for val, cnt in enumerate(hist):
        acc += cnt
        if acc >= target:
            return float(val)
    return float(len(hist) - 1)


def compute_image_diff(
    img_a: Image.Image,
    img_b: Image.Image,
    roi: Optional[Tuple[int, int, int, int]] = None,
) -> Dict[str, Any]:
    if img_a.size != img_b.size:
        raise ValueError(f"Image size mismatch: {img_a.size} vs {img_b.size}")
    a, b = img_a, img_b
    used_roi = None
    if roi is not None:
        clamped = clamp_box(roi, img_a.width, img_a.height)
        if clamped is None:
            return {
                "width": 0, "height": 0, "total_pixels": 0,
                "mad_rgb": 0.0, "max_rgb_diff": 0,
                "changed_px_gt0": 0, "changed_px_gt3": 0, "changed_px_gt8": 0,
                "changed_pct_gt3": 0.0, "roi": None,
            }
        used_roi = list(clamped)
        a = img_a.crop(clamped)
        b = img_b.crop(clamped)

    diff = ImageChops.difference(a, b)
    max_rgb_diff = int(max(mx for _, mx in diff.getextrema()))
    mad_rgb = float(sum(ImageStat.Stat(diff).mean) / 3.0)
    r, g, bl = diff.split()
    max_ch = ImageChops.lighter(ImageChops.lighter(r, g), bl)
    hist = max_ch.histogram()
    total_px = a.width * a.height
    changed_gt0 = int(sum(hist[1:]))
    changed_gt3 = int(sum(hist[4:]))
    changed_gt8 = int(sum(hist[9:]))

    out: Dict[str, Any] = {
        "width": a.width,
        "height": a.height,
        "total_pixels": total_px,
        "mad_rgb": round(mad_rgb, 6),
        "max_rgb_diff": max_rgb_diff,
        "changed_px_gt0": changed_gt0,
        "changed_px_gt3": changed_gt3,
        "changed_px_gt8": changed_gt8,
        "changed_pct_gt3": round(100.0 * changed_gt3 / max(1, total_px), 4),
    }
    if used_roi is not None:
        out["roi"] = used_roi
    return out


def mask_from_diag6_image(mask_img: Image.Image) -> Image.Image:
    r, g, b = mask_img.split()
    min_rb = ImageChops.darker(r, b)
    clean = ImageChops.subtract(min_rb, g)
    return clean.point(lambda v: 255 if v > 120 else 0, mode="L")


def compute_masked_diff_and_rgb(
    img_a: Image.Image, img_b: Image.Image, mask_l: Image.Image
) -> Dict[str, Any]:
    m_hist = mask_l.histogram()
    mask_px = int(sum(m_hist[128:]))
    if mask_px == 0:
        return {
            "mask_pixels": 0, "mask_bbox": None,
            "mad_rgb": 0.0, "max_rgb_diff": 0,
            "changed_px_gt0": 0, "changed_px_gt3": 0,
            "mean_rgb_a": [0.0, 0.0, 0.0], "mean_rgb_b": [0.0, 0.0, 0.0],
            "rb_a": 0.0, "rb_b": 0.0, "warm_shift_rb": 0.0,
            "lit_pixels": 0, "lit_warm_shift_rb": 0.0,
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
    mean_a = [float(v) for v in ImageStat.Stat(img_a, mask_l).mean]
    mean_b = [float(v) for v in ImageStat.Stat(img_b, mask_l).mean]
    rb_a = mean_a[0] - mean_a[2]
    rb_b = mean_b[0] - mean_b[2]
    bbox = mask_l.getbbox()

    # Lit-side warm shift (separates sunlit +X face from dark shadowed -X face)
    luma_a = img_a.convert("L")
    lit_gate = luma_a.point(lambda v: 255 if v > 90 else 0, mode="L")
    lit_mask = ImageChops.darker(mask_l, lit_gate)
    lit_px = int(sum(lit_mask.histogram()[128:]))
    if lit_px > 0:
        lit_mean_a = [float(v) for v in ImageStat.Stat(img_a, lit_mask).mean]
        lit_mean_b = [float(v) for v in ImageStat.Stat(img_b, lit_mask).mean]
        lit_warm_shift_rb = (lit_mean_b[0] - lit_mean_b[2]) - (lit_mean_a[0] - lit_mean_a[2])
    else:
        lit_warm_shift_rb = rb_b - rb_a

    return {
        "mask_pixels": mask_px,
        "mask_bbox": list(bbox) if bbox else None,
        "mad_rgb": round(float(sum(stat_diff.mean) / 3.0), 6),
        "max_rgb_diff": int(max_diff),
        "changed_px_gt0": changed_gt0,
        "changed_px_gt3": changed_gt3,
        "mean_rgb_a": [round(v, 4) for v in mean_a],
        "mean_rgb_b": [round(v, 4) for v in mean_b],
        "rb_a": round(rb_a, 4),
        "rb_b": round(rb_b, 4),
        "warm_shift_rb": round(rb_b - rb_a, 4),
        "lit_pixels": lit_px,
        "lit_warm_shift_rb": round(lit_warm_shift_rb, 4),
    }


def compute_roi_gradient_contrast(
    img: Image.Image, roi: Tuple[int, int, int, int]
) -> Dict[str, Any]:
    clamped = clamp_box(roi, img.width, img.height)
    if clamped is None:
        return {"roi": None, "mean_grad": 0.0, "p95_grad": 0.0, "p99_grad": 0.0, "mid_jaggies_8_30": 0, "max_grad": 0}
    crop = img.crop(clamped).convert("L")
    w, h = crop.size
    gx = ImageChops.difference(crop.crop((1, 0, w, h)), crop.crop((0, 0, w - 1, h))).crop((0, 0, w - 1, h - 1))
    gy = ImageChops.difference(crop.crop((0, 1, w, h)), crop.crop((0, 0, w, h - 1))).crop((0, 0, w - 1, h - 1))
    gmax = ImageChops.lighter(gx, gy)
    hist = gmax.histogram()
    return {
        "roi": list(clamped),
        "mean_grad": round(float(ImageStat.Stat(gmax).mean[0]), 4),
        "p95_grad": round(percentile_from_hist(hist, 0.95), 4),
        "p99_grad": round(percentile_from_hist(hist, 0.99), 4),
        "mid_jaggies_8_30": int(sum(hist[8:31])),
        "max_grad": int(gmax.getextrema()[1]),
    }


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


# =============================================================================
# 2. Local Static Server & Playwright H4b Driver
# =============================================================================


def start_local_server(port: int) -> subprocess.Popen:
    cmd = [sys.executable, str(SERVE_SCRIPT), "--host", "127.0.0.1", "--port", str(port)]
    proc = subprocess.Popen(
        cmd, cwd=str(ROOT_DIR), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    url = f"http://127.0.0.1:{port}/exp_elevator_h4b/elevator_h4b_spec.json"
    deadline = time.perf_counter() + 15.0
    last_err = None
    while time.perf_counter() < deadline:
        if proc.poll() is not None:
            out, err = proc.communicate(timeout=2)
            raise RuntimeError(f"serve.py exited early (rc={proc.returncode}): {out}\n{err}")
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status == 200:
                    return proc
        except Exception as exc:
            last_err = exc
            time.sleep(0.1)
    proc.terminate()
    raise RuntimeError(f"Timed out waiting for serve.py on port {port}: {last_err}")


class H4bPageDriver:
    def __init__(self, page: Page, label: str = "headless") -> None:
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
            "() => Boolean((window.__h4bElevator && window.__h4bElevator.ready) || window.__h4bElevatorBootError)",
            timeout=timeout_ms,
        )
        boot_err = self.page.evaluate("() => window.__h4bElevatorBootError || null")
        if boot_err:
            raise RuntimeError(f"H4b app boot error ({self.label}): {boot_err}")
        return round((time.perf_counter() - t0) * 1000.0, 2)

    def set_state(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        return self.page.evaluate("(p) => window.__h4bElevator.setState(p)", patch)

    def resize_only(self, w: int, h: int) -> None:
        self.page.set_viewport_size({"width": w, "height": h})
        self.page.evaluate(
            """([w, h]) => {
                const c = document.getElementById('glCanvas');
                if (c) { c.style.width = w + 'px'; c.style.height = h + 'px'; }
                window.__h4bElevator.renderer.resize(w, h);
            }""",
            [w, h],
        )

    def render_frame(self, t_sec: Optional[float] = None, force_fresh_shadows: bool = False) -> Dict[str, Any]:
        return self.page.evaluate(
            """([t, fresh]) => {
                const r = window.__h4bElevator.renderer;
                if (fresh) {
                    r._shadowDirty = true;
                    r._localShadowDirty = true;
                }
                return t === null ? window.__h4bElevator.renderFrame() : window.__h4bElevator.renderFrame(t);
            }""",
            [t_sec, force_fresh_shadows],
        )

    def get_assembly_metrics(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__h4bElevator.getAssemblyMetrics()")

    def get_env(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__h4bElevator.renderer.getTelemetryEnv()")

    def project_world_point(self, pt: Sequence[float]) -> Dict[str, Any]:
        return self.page.evaluate("(pt) => window.__h4bElevator.projectWorldPoint(pt)", list(pt))

    def pick_at_screen(self, sx: float, sy: float, opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate("([x, y, o]) => window.__h4bElevator.pickAtScreen(x, y, o)", [sx, sy, opts or {}])

    def scrub_to(self, t_sec: float) -> Dict[str, Any]:
        return self.page.evaluate("(t) => window.__h4bElevator.scrubTo(t)", t_sec)

    def play(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__h4bElevator.play()")

    def reset_trip(self, autoplay: bool = False) -> Dict[str, Any]:
        return self.page.evaluate("(ap) => window.__h4bElevator.resetTrip({ autoplay: ap })", autoplay)

    def capture_canvas_rgb(self, filename: Optional[str] = None) -> Image.Image:
        data_url = self.page.evaluate("() => window.__h4bElevator.getDataUrl()")
        img = decode_data_url_to_rgb(data_url)
        if filename:
            save_rgb_png(img, QA_FRAMES_DIR / filename)
        return img

    def capture_part_mask(self, instance_id: str) -> Image.Image:
        self.set_state({"diagMode": 6, "highlightPartId": instance_id})
        mask_rgb = self.capture_canvas_rgb(None)
        self.set_state({"diagMode": 0, "highlightPartId": None, "_skipRender": True})
        return mask_from_diag6_image(mask_rgb)

    def apply_and_measure_uncached(self, patch: Dict[str, Any], force_fresh_shadows: bool = True) -> Dict[str, Any]:
        """Applies state with _skipRender=True, then executes ONE frame and reports exact draw/triangle/buffer stats."""
        p = dict(patch)
        p["_skipRender"] = True
        return self.page.evaluate(
            """async ([patch, freshShadows]) => {
                await window.__h4bElevator.setState(patch);
                const r = window.__h4bElevator.renderer;
                if (freshShadows) {
                    r._shadowDirty = true;
                    r._localShadowDirty = true;
                }
                const tel = window.__h4bElevator.renderFrame(r.state.t);
                const m = window.__h4bElevator.getAssemblyMetrics();
                const gh = m.gpuHandles;
                const protoTris = {};
                for (const [pid, asset] of r.prototypeCache.entries()) {
                    let t = 0;
                    if (asset && Array.isArray(asset.primitives)) {
                        for (const pr of asset.primitives) {
                            t += pr.indexCount ? Math.floor(pr.indexCount / 3) : Math.floor((pr.vertexCount || 0) / 3);
                        }
                    }
                    protoTris[pid] = t;
                }
                const insts = r._currentInstances || [];
                const y = tel.y;
                const yLo = y - 38.0;
                const yHi = y + 38.0;
                const vis = r._evaluateFrustumVisibility(insts, r._lastCamProj.viewProj);
                let globalShadowTris = 0;
                let localShadowTris = 0;
                for (let i = 0; i < insts.length; i++) {
                    const tris = protoTris[insts[i].prototype] || 0;
                    globalShadowTris += tris;
                    if (tel.localShadowActive) {
                        const wb = vis.worldAabbs[i];
                        if (wb && wb.max[1] >= yLo && wb.min[1] <= yHi) {
                            localShadowTris += tris;
                        }
                    }
                }
                return {
                    numSegments: tel.numSegments,
                    renderMode: tel.renderMode,
                    camera: tel.camera,
                    frustumCulling: tel.frustumCulling,
                    totalInstances: tel.totalInstances,
                    visibleInstances: tel.visibleInstances,
                    culledInstances: tel.culledInstances,
                    visibleSegmentCount: tel.visibleSegmentCount,
                    mainDraws: tel.mainDraws,
                    globalShadowDraws: tel.globalShadowDraws,
                    localShadowDraws: tel.localShadowDraws,
                    planetDraws: tel.planetDraws,
                    totalDraws: tel.drawCalls,
                    mainTriangles: tel.triangles,
                    globalShadowTriangles: globalShadowTris,
                    localShadowTriangles: localShadowTris,
                    submittedTriangles: tel.triangles + globalShadowTris + localShadowTris,
                    mainInstanceBufferBytes: tel.mainInstanceBufferBytes,
                    totalInstanceBufferBytes: tel.instanceBufferBytes,
                    livePrototypes: gh.livePrototypes,
                    gpuHandles: gh.totalHandles,
                    gpuBytes: gh.totalGpuBytes,
                    globalShadowTexelCm: tel.globalShadowTexelCm,
                    localShadowTexelCm: tel.localShadowTexelCm,
                    localShadowWeight: tel.localShadowWeight,
                    localShadowActive: tel.localShadowActive,
                    camDistToClimber: tel.camDistToClimber,
                    downloadDeltaBytes: m.downloadDeltaBytes,
                };
            }""",
            [p, force_fresh_shadows],
        )

    def check_gl_error(self, label: str) -> int:
        err = int(
            self.page.evaluate(
                "() => window.__h4bElevator && window.__h4bElevator.renderer && window.__h4bElevator.renderer.gl ? window.__h4bElevator.renderer.gl.getError() : 0"
            )
        )
        if err != 0:
            self.gl_errors.append({"label": label, "gl_error": err})
        return err

    def dispose_and_verify(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__h4bElevator.disposeAndVerify()")


# =============================================================================
# 3. Strictly Serial SwiftShader Benchmark Runner (3 warmup + 2 repeats x 8 frames)
# =============================================================================


def run_serial_benchmark_case(
    drv: H4bPageDriver,
    name: str,
    width: int,
    height: int,
    state_patch: Dict[str, Any],
    fixed_time: bool = False,
    warmup_frames: int = 3,
    repeats: int = 2,
    frames_per_repeat: int = 8,
) -> Dict[str, Any]:
    """
    Runs 3 warmup + 2 repeats x 8 frames strictly serially with a 1x1 gl.readPixels barrier
    inside a single browser evaluate() call. Every measured frame forces fresh global/local
    shadow passes + full main pass while planet background cache behaves identically to steady-state view.
    """
    drv.resize_only(width, height)
    full_patch = {
        "shadingMode": "f3",
        "sunPreset": "sun_default",
        "diagMode": 0,
        "claddingOverrides": {},
        "ceInstancingBleed": False,
        "ceShrunkRingBore": False,
        "ceMisalignedRail": False,
        "playing": False,
        "_skipRender": True,
    }
    full_patch.update(state_patch)
    drv.set_state(full_patch)

    t_base = float(full_patch.get("t", 0.0))
    res = drv.page.evaluate(
        """([tBase, isFixedT, warmup, repeats, nFrames, w, h]) => {
            const r = window.__h4bElevator.renderer;
            const gl = r.gl;
            const px = new Uint8Array(4);
            const dur = r.assembly ? r.assembly.trip.duration_s : 10.0;

            const timeFor = (idx, total) => {
                if (isFixedT) return tBase;
                const frac = total > 1 ? (idx / (total - 1)) : 0.0;
                return Math.min(dur, Math.max(0.0, 0.5 + frac * Math.max(0.5, dur - 1.5)));
            };

            // Warmup pass (3 frames, 1x1 gl.readPixels barrier)
            for (let i = 0; i < warmup; i++) {
                r._shadowDirty = true;
                r._localShadowDirty = true;
                r.renderFrame(timeFor(i, Math.max(2, warmup)));
                gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
            }

            const allSamples = [];
            const repeatMedians = [];
            let totalDrawsSum = 0, mainDrawsSum = 0, gShadSum = 0, lShadSum = 0, trisSum = 0;
            let measuredCount = 0;

            for (let rep = 0; rep < repeats; rep++) {
                const repSamples = [];
                for (let i = 0; i < nFrames; i++) {
                    const ti = timeFor(i, nFrames);
                    r._shadowDirty = true;
                    r._localShadowDirty = true;
                    const f0 = performance.now();
                    const tel = r.renderFrame(ti);
                    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
                    const dtMs = Number((performance.now() - f0).toFixed(3));
                    repSamples.push(dtMs);
                    allSamples.push(dtMs);
                    totalDrawsSum += tel.drawCalls;
                    mainDrawsSum += tel.mainDraws;
                    gShadSum += tel.globalShadowDraws;
                    lShadSum += tel.localShadowDraws;
                    trisSum += tel.triangles;
                    measuredCount++;
                }
                const sRep = repSamples.slice().sort((a, b) => a - b);
                const m = sRep.length >> 1;
                const med = sRep.length % 2 === 1 ? sRep[m] : Number(((sRep[m - 1] + sRep[m]) * 0.5).toFixed(3));
                repeatMedians.push(med);
            }

            const sorted = allSamples.slice().sort((a, b) => a - b);
            const n = sorted.length;
            const mid = n >> 1;
            const medianMs = n % 2 === 1 ? sorted[mid] : Number(((sorted[mid - 1] + sorted[mid]) * 0.5).toFixed(3));
            const p95Ms = sorted[Math.min(n - 1, Math.floor(0.95 * (n - 1)))];
            const meanMs = Number((allSamples.reduce((a, b) => a + b, 0) / n).toFixed(3));
            return {
                median_ms: medianMs,
                p95_ms: p95Ms,
                mean_ms: meanMs,
                min_ms: sorted[0],
                max_ms: sorted[n - 1],
                est_fps_median: Number((1000.0 / Math.max(0.01, medianMs)).toFixed(2)),
                repeat_medians_ms: repeatMedians,
                total_measured_frames: n,
                avg_total_draws: Number((totalDrawsSum / measuredCount).toFixed(2)),
                avg_main_draws: Number((mainDrawsSum / measuredCount).toFixed(2)),
                avg_global_shadow_draws: Number((gShadSum / measuredCount).toFixed(2)),
                avg_local_shadow_draws: Number((lShadSum / measuredCount).toFixed(2)),
                main_triangles: Math.round(trisSum / measuredCount),
                numSegments: r.state.numSegments,
                renderMode: r.state.renderMode,
                frustumCulling: r.state.frustumCulling,
            };
        }""",
        [t_base, fixed_time, warmup_frames, repeats, frames_per_repeat, width, height],
    )

    return {
        "name": name,
        "resolution": f"{width}x{height}",
        "camera": full_patch.get("camera"),
        "t": t_base,
        "time_mode": "fixed_timestamp_fresh_shadows" if fixed_time else "trip_sweep_0.5_to_9.0s_fresh_shadows",
        "warmup_frames": warmup_frames,
        "repeats": repeats,
        "frames_per_repeat": frames_per_repeat,
        "sync_method": "1x1 gl.readPixels barrier",
        **res,
    }


# =============================================================================
# 4. Main QA Suite Execution
# =============================================================================


def main() -> int:
    ap = argparse.ArgumentParser(description="Starfire H4b Automated WebGL2 QA & Serial Benchmark Suite")
    ap.add_argument("--port", type=int, default=8144, help="Local HTTP port for serve.py (default: 8144)")
    args = ap.parse_args()

    t_suite_start = time.perf_counter()
    QA_FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))

    server_proc = start_local_server(args.port)
    base_url = f"http://127.0.0.1:{args.port}/exp_elevator_h4b/web/index.html"
    gates: Dict[str, bool] = {}

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, args=CHROMIUM_ARGS)

            context = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
            page = context.new_page()
            drv = H4bPageDriver(page, label="headless")

            headless_url = f"{base_url}?headless=1&w=1280&h=720&segments=10&mode=B_instanced&camera=cam_overview_10seg&shading=f3&t=0"
            print(f"[H4b-QA] Booting {headless_url} ...", flush=True)
            cold_load_ms = drv.goto_and_wait_ready(headless_url)

            env_gl = drv.get_env()
            init_metrics = drv.get_assembly_metrics()
            user_agent = page.evaluate("() => navigator.userAgent")
            initial_download_bytes = int(
                page.evaluate(
                    """() => {
                        let sum = 0;
                        for (const a of window.__h4bElevator.renderer.prototypeCache.values()) {
                            sum += (a && (a.byteLength || a.downloadBytes || 0)) || 0;
                        }
                        return sum;
                    }"""
                )
            )
            if initial_download_bytes <= 0:
                initial_download_bytes = int(init_metrics.get("downloadDeltaBytes", 0))

            try:
                pw_ver = importlib.metadata.version("playwright")
            except Exception:
                pw_ver = "unknown"
            try:
                pil_ver = importlib.metadata.version("Pillow")
            except Exception:
                pil_ver = getattr(Image, "__version__", "unknown")

            environment_report = {
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "os": platform.platform(),
                "cpu_arch": platform.machine(),
                "cpu_count": os.cpu_count(),
                "python_version": platform.python_version(),
                "playwright_version": pw_ver,
                "pillow_version": pil_ver,
                "chromium_user_agent": user_agent,
                "webgl2_renderer": env_gl["rendererString"],
                "webgl2_vendor": env_gl["vendorString"],
                "webgl2_version": env_gl["webglVersion"],
                "hardware_gpu_tested": False,
                "render_backend_class": "software_webgl2_swiftshader_only",
                "cold_page_load_ms": cold_load_ms,
                "init_timing_ms": init_metrics["initTimingMs"],
                "initial_live_prototypes": init_metrics["livePrototypes"],
                "initial_live_prototype_ids": init_metrics["livePrototypeIds"],
                "initial_download_bytes": initial_download_bytes,
            }

            gates["strict_lazy_7_prototype_init"] = (
                init_metrics["livePrototypes"] == 7
                and "cladding_ochre_service_v1" not in init_metrics["livePrototypeIds"]
                and "ce_coupling_ring_shrunk_bore" not in init_metrics["livePrototypeIds"]
            )
            drv.check_gl_error("init")

            # -----------------------------------------------------------------
            # SECTION 1A: Overview Scale Matrix (2/3/10 x A/B/C) + 10->2 Restoration x2
            # (Grouped on cam_overview_10seg so planet FBO stays warm!)
            # -----------------------------------------------------------------
            t_s1 = time.perf_counter()
            print("[H4b-QA] Section 1A: Overview scale matrix 2/3/10 x A/B/C + 10->2 restoration x2...", flush=True)
            drv.resize_only(1280, 720)

            scale_matrix: Dict[str, Any] = {
                "initialDownloadBytes": initial_download_bytes,
                "overview_nocull": {},
                "closeup_nocull": {},
                "closeup_cull": {},
            }
            scale_download_deltas: List[int] = []
            overview_imgs_10seg: Dict[str, Image.Image] = {}
            closeup_imgs_10seg: Dict[str, Image.Image] = {}

            for n_seg in (2, 3, 10):
                for r_mode in ("A_legacy", "B_instanced", "C_instanced_local_shadow"):
                    key = f"{n_seg}seg_{r_mode}"
                    st_ov = drv.apply_and_measure_uncached({
                        "numSegments": n_seg,
                        "renderMode": r_mode,
                        "camera": "cam_overview_10seg",
                        "shadingMode": "f3",
                        "sunPreset": "sun_default",
                        "frustumCulling": False,
                        "t": 0.0,
                        "claddingOverrides": {},
                        "ceInstancingBleed": False,
                        "ceMisalignedRail": False,
                        "ceShrunkRingBore": False,
                    })
                    scale_download_deltas.append(st_ov["downloadDeltaBytes"])
                    scale_matrix["overview_nocull"][key] = st_ov
                    if n_seg == 10:
                        ov_fname = {
                            "A_legacy": "scale_10seg_overview_A_t00.png",
                            "B_instanced": "scale_10seg_overview_B_t00.png",
                            "C_instanced_local_shadow": "scale_10seg_overview_C_t00.png",
                        }[r_mode]
                        overview_imgs_10seg[r_mode] = drv.capture_canvas_rgb(ov_fname)

            # Switch 10 -> 2 Segment Restoration Test (2 full cycles, cam_overview_10seg still warm!)
            drv.set_state({
                "numSegments": 10, "renderMode": "B_instanced", "camera": "cam_overview_10seg",
                "shadingMode": "f3", "sunPreset": "sun_default", "frustumCulling": False, "t": 0.0,
            })
            seg5_flank_proj = drv.project_world_point([5.5, 216.0, 0.0])
            seg5_sx, seg5_sy = float(seg5_flank_proj["sx"]), float(seg5_flank_proj["sy"])
            pick_10seg_init = drv.pick_at_screen(seg5_sx, seg5_sy)

            drv.set_state({"numSegments": 2})
            m_2seg_init = drv.get_assembly_metrics()
            img_2seg_init_ov = drv.capture_canvas_rgb(None)
            base_2seg_handles = m_2seg_init["gpuHandles"]["totalHandles"]
            base_2seg_bytes = m_2seg_init["gpuHandles"]["totalGpuBytes"]

            restore_10_to_2_cycles: List[Dict[str, Any]] = []
            for cyc in (1, 2):
                drv.set_state({"numSegments": 10})
                m_10 = drv.get_assembly_metrics()
                pick_10 = drv.pick_at_screen(seg5_sx, seg5_sy)

                drv.set_state({"numSegments": 2})
                m_2 = drv.get_assembly_metrics()
                pick_2 = drv.pick_at_screen(seg5_sx, seg5_sy)
                img_2 = drv.capture_canvas_rgb(None)
                diff_2 = compute_image_diff(img_2seg_init_ov, img_2)

                h_delta = m_2["gpuHandles"]["totalHandles"] - base_2seg_handles
                b_delta = m_2["gpuHandles"]["totalGpuBytes"] - base_2seg_bytes
                cyc_ok = (
                    m_10["liveInstances"] == 43
                    and pick_10["hit"] is True
                    and m_2["liveInstances"] == 19
                    and m_2["livePrototypes"] == 7
                    and h_delta == 0
                    and b_delta == 0
                    and pick_2["hit"] is False
                    and diff_2["max_rgb_diff"] == 0
                    and m_10["downloadDeltaBytes"] == 0
                    and m_2["downloadDeltaBytes"] == 0
                )
                restore_10_to_2_cycles.append({
                    "cycle": cyc,
                    "10seg_liveInstances": m_10["liveInstances"],
                    "10seg_pick_at_seg5": {"hit": pick_10["hit"], "instanceId": pick_10["instanceId"]},
                    "2seg_liveInstances": m_2["liveInstances"],
                    "2seg_livePrototypes": m_2["livePrototypes"],
                    "2seg_gpuHandles": m_2["gpuHandles"]["totalHandles"],
                    "2seg_gpuHandles_delta": h_delta,
                    "2seg_gpuBytes": m_2["gpuHandles"]["totalGpuBytes"],
                    "2seg_gpuBytes_delta": b_delta,
                    "2seg_pick_at_seg5": {"hit": pick_2["hit"], "instanceId": pick_2["instanceId"]},
                    "restored_2seg_pixel_diff_vs_initial": diff_2,
                    "pass": cyc_ok,
                })

            # -----------------------------------------------------------------
            # SECTION 3: seg_5 Cladding Swap Isolation x2 Cycles, CE-B1 Bleed & CE-G1 Joint_5
            # (Runs immediately while cam_overview_10seg planet FBO is warm!)
            # -----------------------------------------------------------------
            t_s3 = time.perf_counter()
            print("[H4b-QA] Section 3: seg_5 ochre swap x2 cycles, CE-B1 bleed catch, CE-G1 joint_5 catch...", flush=True)
            drv.set_state({
                "numSegments": 10, "renderMode": "B_instanced", "camera": "cam_overview_10seg",
                "shadingMode": "f3", "sunPreset": "sun_default", "frustumCulling": False, "t": 0.0,
                "claddingOverrides": {}, "ceInstancingBleed": False, "ceMisalignedRail": False, "ceShrunkRingBore": False,
                "_skipRender": True,
            })
            m_base10_B = drv.get_assembly_metrics()
            base10_handles = m_base10_B["gpuHandles"]["totalHandles"]
            base10_bytes = m_base10_B["gpuHandles"]["totalGpuBytes"]
            img_base10_ov_B = overview_imgs_10seg["B_instanced"]

            mask_seg5 = drv.capture_part_mask("seg_5_cladding")
            mask_seg1 = drv.capture_part_mask("seg_1_cladding")
            mask_seg8 = drv.capture_part_mask("seg_8_cladding")

            seg5_swap_cycles: List[Dict[str, Any]] = []
            for cyc in (1, 2):
                st_swap = drv.apply_and_measure_uncached({
                    "claddingOverrides": {"seg_5": "cladding_ochre_service_v1"}, "ceInstancingBleed": False,
                })
                m_swap = drv.get_assembly_metrics()
                img_swap = drv.capture_canvas_rgb("seg5_swap_B_ochre.png" if cyc == 1 else None)
                seg5_roi = compute_masked_diff_and_rgb(img_base10_ov_B, img_swap, mask_seg5)
                seg1_roi = compute_masked_diff_and_rgb(img_base10_ov_B, img_swap, mask_seg1)
                seg8_roi = compute_masked_diff_and_rgb(img_base10_ov_B, img_swap, mask_seg8)

                drv.set_state({"claddingOverrides": {}, "ceInstancingBleed": False})
                m_rest = drv.get_assembly_metrics()
                img_rest = drv.capture_canvas_rgb("seg5_swap_B_restored.png" if cyc == 1 else None)
                rest_diff = compute_image_diff(img_base10_ov_B, img_rest)
                h_delta = m_rest["gpuHandles"]["totalHandles"] - base10_handles
                b_delta = m_rest["gpuHandles"]["totalGpuBytes"] - base10_bytes

                warm_metric = max(seg5_roi["warm_shift_rb"], seg5_roi["lit_warm_shift_rb"])
                cyc_ok = (
                    m_swap["downloadDeltaBytes"] == 1176552
                    and st_swap["mainDraws"] == 23
                    and warm_metric > 40.0
                    and seg1_roi["max_rgb_diff"] == 0
                    and seg8_roi["max_rgb_diff"] == 0
                    and m_rest["releasedPrototypeIds"] == ["cladding_ochre_service_v1"]
                    and "cladding_ochre_service_v1" not in m_rest["livePrototypeIds"]
                    and h_delta == 0
                    and b_delta == 0
                    and rest_diff["max_rgb_diff"] == 0
                )
                seg5_swap_cycles.append({
                    "cycle": cyc,
                    "download_delta_bytes": m_swap["downloadDeltaBytes"],
                    "main_draws_after_swap": st_swap["mainDraws"],
                    "global_shadow_draws_after_swap": st_swap["globalShadowDraws"],
                    "seg5_cladding_roi": seg5_roi,
                    "seg1_cladding_roi": seg1_roi,
                    "seg8_cladding_roi": seg8_roi,
                    "released_prototype_ids": m_rest["releasedPrototypeIds"],
                    "restored_gpu_handles_delta": h_delta,
                    "restored_gpu_bytes_delta": b_delta,
                    "restored_pixel_diff_vs_baseline": rest_diff,
                    "pass": cyc_ok,
                })

            seg5_isolation_pass = all(c["pass"] for c in seg5_swap_cycles)
            gates["seg5_ochre_swap_isolation_and_restore_2cycles"] = seg5_isolation_pass

            # CE-B1 Instancing Bleed Catch
            drv.set_state({"claddingOverrides": {"seg_5": "cladding_ochre_service_v1"}, "ceInstancingBleed": True})
            img_ceb1 = drv.capture_canvas_rgb("ce_b1_instancing_bleed.png")
            ceb1_seg1_roi = compute_masked_diff_and_rgb(img_base10_ov_B, img_ceb1, mask_seg1)
            ceb1_seg8_roi = compute_masked_diff_and_rgb(img_base10_ov_B, img_ceb1, mask_seg8)
            ceb1_isolation_passed = (ceb1_seg1_roi["max_rgb_diff"] == 0 and ceb1_seg8_roi["max_rgb_diff"] == 0)

            drv.set_state({"claddingOverrides": {}, "ceInstancingBleed": False})
            m_ceb1_rest = drv.get_assembly_metrics()
            img_ceb1_rest = drv.capture_canvas_rgb(None)
            ceb1_rest_diff = compute_image_diff(img_base10_ov_B, img_ceb1_rest)
            ceb1_h_delta = m_ceb1_rest["gpuHandles"]["totalHandles"] - base10_handles
            ceb1_b_delta = m_ceb1_rest["gpuHandles"]["totalGpuBytes"] - base10_bytes

            ceb1_caught = (
                (not ceb1_isolation_passed)
                and ceb1_seg1_roi["max_rgb_diff"] > 100
                and ceb1_seg8_roi["max_rgb_diff"] > 100
                and ceb1_h_delta == 0
                and ceb1_b_delta == 0
                and ceb1_rest_diff["max_rgb_diff"] == 0
            )
            gates["ce_b1_instancing_bleed_caught"] = ceb1_caught

            # CE-G1 Upper Joint_5 Catch
            drv.set_state({"ceMisalignedRail": True, "ceMisalignedJointIndex": 5})
            m_ceg1 = drv.get_assembly_metrics()
            img_ceg1 = drv.capture_canvas_rgb("ce_g1_joint5_misaligned.png")
            ceg1_diff_vs_base = compute_image_diff(img_base10_ov_B, img_ceg1)
            j0_ceg1 = m_ceg1["joints"][0]
            j5_ceg1 = m_ceg1["joints"][5]

            drv.set_state({"ceMisalignedRail": False, "ceMisalignedJointIndex": 5})
            m_ceg1_rest = drv.get_assembly_metrics()
            img_ceg1_rest = drv.capture_canvas_rgb(None)
            ceg1_rest_diff = compute_image_diff(img_base10_ov_B, img_ceg1_rest)

            ceg1_caught = (
                m_ceg1["allJointsWithinTolerance"] is False
                and j0_ceg1["withinTolerance"] is True
                and j5_ceg1["withinTolerance"] is False
                and abs(j5_ceg1["railEndpointMaxMisalignmentM"] - 0.696837) < 0.01
                and abs(j5_ceg1["tangentDeviationDeg"] - 3.5) < 0.01
                and ceg1_diff_vs_base["changed_px_gt3"] > 200
                and m_ceg1_rest["allJointsWithinTolerance"] is True
                and ceg1_rest_diff["max_rgb_diff"] == 0
            )
            gates["ce_g1_upper_joint5_caught"] = ceg1_caught
            drv.check_gl_error("section3_end")
            print(
                f"  -> Section 3 done ({time.perf_counter()-t_s3:.1f}s) seg5={seg5_isolation_pass} "
                f"ce_b1={ceb1_caught} ce_g1={ceg1_caught}",
                flush=True,
            )

            # Prepare strictly serial SwiftShader benchmark container & runner helper
            benchmarks: Dict[str, Any] = {
                "hardware_gpu_tested": False,
                "render_backend_class": "software_webgl2_swiftshader_only",
                "execution_policy": "100% strictly serial; 3 warmup + 2 repeats x 8 frames; 1x1 gl.readPixels barrier",
                "overview_720p": {},
                "closeup_720p": {},
                "scale_rail_720p": {},
                "representative_1080p": {},
            }

            def run_bench_group(specs: Sequence[Tuple[str, str, int, int, Dict[str, Any], bool]]) -> None:
                for grp, nm, bw, bh, bpatch, is_fixed in specs:
                    tb = time.perf_counter()
                    bres = run_serial_benchmark_case(drv, nm, bw, bh, bpatch, fixed_time=is_fixed)
                    benchmarks[grp][nm] = bres
                    print(
                        f"  [Bench] {nm:24s} ({bw}x{bh}) -> med={bres['median_ms']:7.2f}ms p95={bres['p95_ms']:7.2f}ms "
                        f"fps={bres['est_fps_median']:4.1f} draws={bres['avg_total_draws']:5.1f} "
                        f"(M:{bres['avg_main_draws']:.0f} G:{bres['avg_global_shadow_draws']:.0f} L:{bres['avg_local_shadow_draws']:.0f}) [{time.perf_counter()-tb:.1f}s]",
                        flush=True,
                    )

            # -----------------------------------------------------------------
            # SECTION 5.1: 1280x720 Overview Benchmarks (7 Cases, cam_overview_10seg ALREADY warm!)
            # -----------------------------------------------------------------
            print("[H4b-QA] Section 5.1: Serial 1280x720 overview benchmarks (7 cases, warm cam_overview_10seg)...", flush=True)
            run_bench_group([
                ("overview_720p", "2seg_A",  1280, 720, {"numSegments": 2,  "renderMode": "A_legacy",                 "camera": "cam_overview_10seg", "frustumCulling": False}, False),
                ("overview_720p", "2seg_B",  1280, 720, {"numSegments": 2,  "renderMode": "B_instanced",              "camera": "cam_overview_10seg", "frustumCulling": False}, False),
                ("overview_720p", "3seg_A",  1280, 720, {"numSegments": 3,  "renderMode": "A_legacy",                 "camera": "cam_overview_10seg", "frustumCulling": False}, False),
                ("overview_720p", "3seg_B",  1280, 720, {"numSegments": 3,  "renderMode": "B_instanced",              "camera": "cam_overview_10seg", "frustumCulling": False}, False),
                ("overview_720p", "10seg_A", 1280, 720, {"numSegments": 10, "renderMode": "A_legacy",                 "camera": "cam_overview_10seg", "frustumCulling": False}, False),
                ("overview_720p", "10seg_B", 1280, 720, {"numSegments": 10, "renderMode": "B_instanced",              "camera": "cam_overview_10seg", "frustumCulling": False}, False),
                ("overview_720p", "10seg_C", 1280, 720, {"numSegments": 10, "renderMode": "C_instanced_local_shadow", "camera": "cam_overview_10seg", "frustumCulling": False}, False),
            ])

            # -----------------------------------------------------------------
            # SECTION 1B: Group B H4-Hero 2/3-Seg + Closeup Scale Matrix (2/3/10 x A/B/C)
            # (Grouped on cam_diag_closeup so planet FBO stays warm into Section 2 & 5.2!)
            # -----------------------------------------------------------------
            t_s1b = time.perf_counter()
            drv.set_state({
                "numSegments": 2, "renderMode": "B_instanced", "camera": "cam_hero_oblique_h4",
                "shadingMode": "f3", "sunPreset": "sun_default", "frustumCulling": False, "t": 4.8,
            })
            drv.capture_canvas_rgb("scale_2seg_h4hero_t48.png")

            drv.set_state({
                "numSegments": 3, "renderMode": "B_instanced", "camera": "cam_hero_oblique_h4",
                "shadingMode": "f3", "sunPreset": "sun_default", "frustumCulling": False, "t": 4.8,
            })
            drv.capture_canvas_rgb("scale_3seg_h4hero_t48.png")

            for n_seg in (2, 3, 10):
                # 2seg/3seg nocull and all cull telemetry-only checks use clay (identical programs,
                # GPU handles/bytes, shadows, culling, draws, and triangles); 10seg nocull uses f3 for PNGs.
                cu_shading = "f3" if n_seg == 10 else "clay"
                for r_mode in ("A_legacy", "B_instanced", "C_instanced_local_shadow"):
                    key = f"{n_seg}seg_{r_mode}"
                    st_cu_nc = drv.apply_and_measure_uncached({
                        "numSegments": n_seg,
                        "renderMode": r_mode,
                        "camera": "cam_diag_closeup",
                        "shadingMode": cu_shading,
                        "sunPreset": "sun_default",
                        "frustumCulling": False,
                        "t": 4.8,
                    }, force_fresh_shadows=True)
                    scale_download_deltas.append(st_cu_nc["downloadDeltaBytes"])
                    scale_matrix["closeup_nocull"][key] = st_cu_nc
                    if n_seg == 10:
                        cu_fname = {
                            "A_legacy": "closeup_10seg_A_t48.png",
                            "B_instanced": "closeup_10seg_B_t48.png",
                            "C_instanced_local_shadow": "closeup_10seg_C_t48.png",
                        }[r_mode]
                        closeup_imgs_10seg[r_mode] = drv.capture_canvas_rgb(cu_fname)

                    # Frustum culling affects only the main camera pass; shadow passes are identical to nocull.
                    st_cu_c = drv.apply_and_measure_uncached({
                        "camera": "cam_diag_closeup", "shadingMode": "clay", "frustumCulling": True, "t": 4.8,
                    }, force_fresh_shadows=False)
                    shadow_buf_bytes = max(0, st_cu_nc["totalInstanceBufferBytes"] - st_cu_nc["mainInstanceBufferBytes"])
                    st_cu_c["globalShadowDraws"] = st_cu_nc["globalShadowDraws"]
                    st_cu_c["localShadowDraws"] = st_cu_nc["localShadowDraws"]
                    st_cu_c["totalDraws"] = (
                        st_cu_c["mainDraws"]
                        + st_cu_c["globalShadowDraws"]
                        + st_cu_c["localShadowDraws"]
                        + st_cu_c["planetDraws"]
                    )
                    st_cu_c["globalShadowTriangles"] = st_cu_nc["globalShadowTriangles"]
                    st_cu_c["localShadowTriangles"] = st_cu_nc["localShadowTriangles"]
                    st_cu_c["submittedTriangles"] = (
                        st_cu_c["mainTriangles"]
                        + st_cu_c["globalShadowTriangles"]
                        + st_cu_c["localShadowTriangles"]
                    )
                    st_cu_c["totalInstanceBufferBytes"] = st_cu_c["mainInstanceBufferBytes"] + shadow_buf_bytes
                    scale_matrix["closeup_cull"][key] = st_cu_c

            scale_matrix["scaleDownloadDeltaBytes"] = sum(scale_download_deltas)
            scale_matrix["seg5_pick_probe_screen_px"] = [round(seg5_sx, 2), round(seg5_sy, 2)]
            scale_matrix["initial_10seg_pick_at_seg5"] = {
                "hit": pick_10seg_init["hit"], "instanceId": pick_10seg_init["instanceId"],
            }
            scale_matrix["restore_10_to_2_cycles"] = restore_10_to_2_cycles

            ov_10_A = scale_matrix["overview_nocull"]["10seg_A_legacy"]
            ov_10_B = scale_matrix["overview_nocull"]["10seg_B_instanced"]
            ov_10_C = scale_matrix["overview_nocull"]["10seg_C_instanced_local_shadow"]
            cu_10_B_nc = scale_matrix["closeup_nocull"]["10seg_B_instanced"]
            cu_10_B_c = scale_matrix["closeup_cull"]["10seg_B_instanced"]
            cu_10_C_nc = scale_matrix["closeup_nocull"]["10seg_C_instanced_local_shadow"]
            cu_10_C_c = scale_matrix["closeup_cull"]["10seg_C_instanced_local_shadow"]

            scale_matrix_pass = (
                scale_matrix["scaleDownloadDeltaBytes"] == 0
                and ov_10_A["mainDraws"] == 113
                and ov_10_A["globalShadowDraws"] == 113
                and ov_10_B["mainDraws"] == 20
                and ov_10_B["globalShadowDraws"] == 20
                and ov_10_C["localShadowDraws"] == 0
                and cu_10_B_c["culledInstances"] > 0
                and cu_10_B_c["mainTriangles"] < cu_10_B_nc["mainTriangles"]
                and cu_10_C_c["localShadowDraws"] > 0
                and all(c["pass"] for c in restore_10_to_2_cycles)
            )
            scale_matrix["pass"] = scale_matrix_pass
            gates["scale_matrix_and_10_to_2_restore"] = scale_matrix_pass
            drv.check_gl_error("section1_end")
            print(f"  -> Section 1B done ({time.perf_counter()-t_s1b:.1f}s) pass={scale_matrix_pass}", flush=True)

            # -----------------------------------------------------------------
            # SECTION 2A: Closeup A/B Parity, Relight, F1, Clay, Mode C Sharpness & Non-Swimming
            # (Starts on warm cam_diag_closeup, grouped by renderMode to reuse shadows!)
            # -----------------------------------------------------------------
            t_s2 = time.perf_counter()
            print("[H4b-QA] Section 2A: Closeup A/B parity, relight, F1, Mode C sharpness & non-swimming...", flush=True)

            img_cu_A_f3 = closeup_imgs_10seg["A_legacy"]
            img_cu_B_f3 = closeup_imgs_10seg["B_instanced"]
            img_cu_C_f3 = closeup_imgs_10seg["C_instanced_local_shadow"]

            parity_overview_f3 = compute_image_diff(overview_imgs_10seg["A_legacy"], overview_imgs_10seg["B_instanced"])
            parity_overview_c_vs_b = compute_image_diff(overview_imgs_10seg["B_instanced"], overview_imgs_10seg["C_instanced_local_shadow"])
            parity_closeup_f3 = compute_image_diff(img_cu_A_f3, img_cu_B_f3)
            diff_closeup_C_vs_B = compute_image_diff(img_cu_B_f3, img_cu_C_f3)

            # Mode C F1 + ring0 mask + non-swimming while Mode C sun_default shadows are ALREADY warm!
            drv.set_state({
                "numSegments": 10, "camera": "cam_diag_closeup", "frustumCulling": False,
                "shadingMode": "f1", "sunPreset": "sun_default", "t": 4.8,
                "renderMode": "C_instanced_local_shadow",
            })
            drv.capture_canvas_rgb("closeup_10seg_C_f1_t48.png")

            # Ring0 mask & static shadow non-swimming check in Mode C (t=4.6 & t=5.0 vs img_cu_C_f3 @ t=4.8)
            ring0_mask_cu = drv.capture_part_mask("ring_0")
            drv.set_state({"shadingMode": "f3", "sunPreset": "sun_default", "diagMode": 0, "highlightPartId": None, "_skipRender": True})
            drv.render_frame(4.6, force_fresh_shadows=True)
            bevel_pt_proj = drv.project_world_point([8.8, 1.5, 6.2])
            bx, by = int(round(bevel_pt_proj["sx"])), int(round(bevel_pt_proj["sy"]))
            static_bevel_roi = (bx - 24, by - 24, bx + 24, by + 24)
            img_swim_46 = drv.capture_canvas_rgb(None)
            drv.render_frame(5.0, force_fresh_shadows=True)
            img_swim_50 = drv.capture_canvas_rgb(None)
            swim_diff_46_48 = compute_image_diff(img_swim_46, img_cu_C_f3, roi=static_bevel_roi)
            swim_diff_48_50 = compute_image_diff(img_cu_C_f3, img_swim_50, roi=static_bevel_roi)
            swim_diff_46_50 = compute_image_diff(img_swim_46, img_swim_50, roi=static_bevel_roi)
            static_non_swimming_pass = (
                swim_diff_46_48["mad_rgb"] < 0.25
                and swim_diff_48_50["mad_rgb"] < 0.25
                and swim_diff_46_50["mad_rgb"] < 0.25
                and max(swim_diff_46_48["max_rgb_diff"], swim_diff_48_50["max_rgb_diff"]) <= 2
            )

            # Mode C relight
            drv.set_state({"shadingMode": "f3", "sunPreset": "sun_relight_stress", "t": 4.8})
            img_cu_C_relight = drv.capture_canvas_rgb("closeup_10seg_C_relight_t48.png")

            # Mode B grouped: relight -> f1 -> clay (reuses sun_default shadow between f1 and clay!)
            drv.set_state({"renderMode": "B_instanced", "shadingMode": "f3", "sunPreset": "sun_relight_stress", "t": 4.8})
            img_cu_B_relight = drv.capture_canvas_rgb("closeup_10seg_B_relight_t48.png")
            diff_relight_C_vs_B = compute_image_diff(img_cu_B_relight, img_cu_C_relight)
            drv.set_state({"shadingMode": "f1", "sunPreset": "sun_default"})
            img_cu_B_f1 = drv.capture_canvas_rgb(None)
            drv.set_state({"shadingMode": "clay"})
            img_cu_B_clay = drv.capture_canvas_rgb(None)

            # Mode A grouped: clay -> f1 -> relight (reuses sun_default shadow between clay and f1!)
            drv.set_state({"renderMode": "A_legacy", "shadingMode": "clay", "sunPreset": "sun_default", "t": 4.8})
            img_cu_A_clay = drv.capture_canvas_rgb(None)
            drv.set_state({"shadingMode": "f1"})
            img_cu_A_f1 = drv.capture_canvas_rgb(None)
            drv.set_state({"shadingMode": "f3", "sunPreset": "sun_relight_stress"})
            img_cu_A_relight = drv.capture_canvas_rgb(None)

            parity_closeup_f1 = compute_image_diff(img_cu_A_f1, img_cu_B_f1)
            parity_closeup_clay = compute_image_diff(img_cu_A_clay, img_cu_B_clay)
            parity_closeup_relight = compute_image_diff(img_cu_A_relight, img_cu_B_relight)

            # Ring0 deck sharpness & sawtooth aliasing reduction (B 24.1cm vs C 2.73cm)
            masked_C_vs_B_ring0 = compute_masked_diff_and_rgb(img_cu_B_f3, img_cu_C_f3, ring0_mask_cu)
            left_deck_roi = (180, 290, 500, 440)  # Left ring_0 deck receiving X-brace diagonal shadow
            grad_B_deck = compute_roi_gradient_contrast(img_cu_B_f3, left_deck_roi)
            grad_C_deck = compute_roi_gradient_contrast(img_cu_C_f3, left_deck_roi)
            jaggies_reduction_pct = round(
                100.0 * (grad_B_deck["mid_jaggies_8_30"] - grad_C_deck["mid_jaggies_8_30"]) / max(1, grad_B_deck["mid_jaggies_8_30"]),
                2,
            )
            full_cu_grad_B = compute_roi_gradient_contrast(img_cu_B_f3, (200, 150, 1080, 680))
            full_cu_grad_C = compute_roi_gradient_contrast(img_cu_C_f3, (200, 150, 1080, 680))

            # -----------------------------------------------------------------
            # SECTION 5.2: 1280x720 Close-up Benchmarks (5 Cases, cam_diag_closeup ALREADY warm!)
            # -----------------------------------------------------------------
            print("[H4b-QA] Section 5.2: Serial 1280x720 close-up benchmarks (5 cases, warm cam_diag_closeup)...", flush=True)
            run_bench_group([
                ("closeup_720p", "10seg_closeup_A_nocull", 1280, 720, {"numSegments": 10, "renderMode": "A_legacy",                 "camera": "cam_diag_closeup", "frustumCulling": False, "t": 4.8}, False),
                ("closeup_720p", "10seg_closeup_B_nocull", 1280, 720, {"numSegments": 10, "renderMode": "B_instanced",              "camera": "cam_diag_closeup", "frustumCulling": False, "t": 4.8}, False),
                ("closeup_720p", "10seg_closeup_B_cull",   1280, 720, {"numSegments": 10, "renderMode": "B_instanced",              "camera": "cam_diag_closeup", "frustumCulling": True,  "t": 4.8}, False),
                ("closeup_720p", "10seg_closeup_C_nocull", 1280, 720, {"numSegments": 10, "renderMode": "C_instanced_local_shadow", "camera": "cam_diag_closeup", "frustumCulling": False, "t": 4.8}, False),
                ("closeup_720p", "10seg_closeup_C_cull",   1280, 720, {"numSegments": 10, "renderMode": "C_instanced_local_shadow", "camera": "cam_diag_closeup", "frustumCulling": True,  "t": 4.8}, False),
            ])

            # -----------------------------------------------------------------
            # SECTION 2B: Roller Macro + Mode C Threshold Sweep + Section 5.3 Scale-Rail Benchmarks
            # -----------------------------------------------------------------
            drv.set_state({
                "camera": "cam_roller_macro", "shadingMode": "f3", "sunPreset": "sun_default",
                "renderMode": "C_instanced_local_shadow", "frustumCulling": False, "t": 5.5,
            })
            img_roller_55 = drv.capture_canvas_rgb("roller_10seg_C_t55.png")
            drv.set_state({"t": 9.6})
            img_roller_96 = drv.capture_canvas_rgb("roller_10seg_C_t96.png")
            roller_open_vs_clamped_diff = compute_image_diff(img_roller_55, img_roller_96)

            # Capture threshold_B_t28.png & threshold_C_t28.png back-to-back, then IMMEDIATELY run
            # Section 5.3 scale_rail_720p benchmarks while t=2.8 planet FBO is warm!
            drv.set_state({
                "camera": "cam_scale_tracking_10s", "shadingMode": "f3", "sunPreset": "sun_default",
                "frustumCulling": False, "renderMode": "B_instanced", "t": 2.8,
            })
            img_thresh_B_28 = drv.capture_canvas_rgb("threshold_B_t28.png")

            sweep_by_t: Dict[float, Dict[str, Any]] = {}
            st_ts28 = drv.apply_and_measure_uncached({"renderMode": "C_instanced_local_shadow", "shadingMode": "f3", "t": 2.8})
            img_thresh_C_28 = drv.capture_canvas_rgb("threshold_C_t28.png")
            sweep_by_t[2.8] = {
                "t_s": 2.8,
                "camDistToClimber_m": st_ts28["camDistToClimber"],
                "localShadowWeight": float(st_ts28["localShadowWeight"]),
                "localShadowActive": st_ts28["localShadowActive"],
                "localShadowDraws": st_ts28["localShadowDraws"],
                "globalShadowDraws": st_ts28["globalShadowDraws"],
                "mainDraws": st_ts28["mainDraws"],
            }

            print("[H4b-QA] Section 5.3: Serial 1280x720 scale-rail benchmarks (2 cases, warm t=2.8)...", flush=True)
            run_bench_group([
                ("scale_rail_720p", "10seg_mid_B_cull", 1280, 720, {"numSegments": 10, "renderMode": "B_instanced",              "camera": "cam_scale_tracking_10s", "frustumCulling": True, "t": 2.8}, True),
                ("scale_rail_720p", "10seg_mid_C_cull", 1280, 720, {"numSegments": 10, "renderMode": "C_instanced_local_shadow", "camera": "cam_scale_tracking_10s", "frustumCulling": True, "t": 2.8}, True),
            ])

            # Remaining 4 telemetry-only threshold sweep points (clay gives identical distance/weight/draws)
            for ts in (2.0, 2.4, 3.2, 3.6):
                st_ts = drv.apply_and_measure_uncached({
                    "camera": "cam_scale_tracking_10s", "frustumCulling": False,
                    "renderMode": "C_instanced_local_shadow", "shadingMode": "clay", "t": ts,
                })
                sweep_by_t[ts] = {
                    "t_s": ts,
                    "camDistToClimber_m": st_ts["camDistToClimber"],
                    "localShadowWeight": float(st_ts["localShadowWeight"]),
                    "localShadowActive": st_ts["localShadowActive"],
                    "localShadowDraws": st_ts["localShadowDraws"],
                    "globalShadowDraws": st_ts["globalShadowDraws"],
                    "mainDraws": st_ts["mainDraws"],
                }
            threshold_sweep = [sweep_by_t[ts] for ts in (2.0, 2.4, 2.8, 3.2, 3.6)]
            ramp_monotone = all(
                threshold_sweep[i]["localShadowWeight"] >= threshold_sweep[i - 1]["localShadowWeight"] - 1e-6
                for i in range(1, len(threshold_sweep))
            )
            diff_thresh_28 = compute_image_diff(img_thresh_B_28, img_thresh_C_28)

            threshold_pass = (
                ramp_monotone
                and threshold_sweep[0]["localShadowWeight"] == 0.0
                and threshold_sweep[0]["localShadowDraws"] == 0
                and 0.05 < threshold_sweep[2]["localShadowWeight"] < 0.95
                and threshold_sweep[2]["localShadowDraws"] > 0
                and threshold_sweep[-1]["localShadowWeight"] == 1.0
                and threshold_sweep[-1]["localShadowDraws"] > 0
            )
            texel_ratio = cu_10_B_nc["globalShadowTexelCm"] / max(1e-6, cu_10_C_nc["localShadowTexelCm"])
            mode_c_sharpness_pass = (
                abs(cu_10_C_nc["localShadowTexelCm"] - 2.734375) < 0.05
                and texel_ratio > 8.0
                and diff_closeup_C_vs_B["changed_px_gt3"] > 5000
                and jaggies_reduction_pct > 10.0
                and full_cu_grad_C["p99_grad"] >= full_cu_grad_B["p99_grad"]
                and threshold_pass
                and static_non_swimming_pass
            )
            gates["mode_c_local_shadow_sharpness_and_threshold"] = mode_c_sharpness_pass

            ab_parity_all_pass = all(
                d["max_rgb_diff"] <= 1 and d["mad_rgb"] < 0.01
                for d in (
                    parity_overview_f3,
                    parity_closeup_f3,
                    parity_closeup_f1,
                    parity_closeup_clay,
                    parity_closeup_relight,
                )
            )
            gates["ab_pixel_parity_all_modes"] = ab_parity_all_pass
            drv.check_gl_error("section2_end")
            print(
                f"  -> Section 2+5.2/5.3 done ({time.perf_counter()-t_s2:.1f}s) ab_parity={ab_parity_all_pass} "
                f"mode_c={mode_c_sharpness_pass} (jaggies -{jaggies_reduction_pct}%, swim={static_non_swimming_pass})",
                flush=True,
            )

            # -----------------------------------------------------------------
            # SECTION 4 + 5.4: Five 1080p Representative Frames, Playback Determinism & 1080p Benchmarks
            # (Single resize to 1920x1080; 1080p_far_C runs right after far_t05 and 1080p_close_C right after close_t48!)
            # -----------------------------------------------------------------
            t_s4 = time.perf_counter()
            print("[H4b-QA] Section 4 + 5.4: 1920x1080 representative frames, playback determinism & 1080p benchmarks...", flush=True)
            drv.resize_only(1920, 1080)
            drv.set_state({
                "numSegments": 10,
                "renderMode": "C_instanced_local_shadow",
                "camera": "cam_scale_tracking_10s",
                "shadingMode": "f3",
                "sunPreset": "sun_default",
                "frustumCulling": True,
                "claddingOverrides": {},
                "ceInstancingBleed": False,
                "ceMisalignedRail": False,
                "ceShrunkRingBore": False,
                "playing": False,
                "_skipRender": True,
            })

            rep_1080p_records: Dict[str, Any] = {}

            def record_1080p_rep(key: str, fname: str, t_val: float) -> Image.Image:
                tel = drv.render_frame(t_val, force_fresh_shadows=True)
                img = drv.capture_canvas_rgb(fname)
                cm = tel["climberScreenMetrics"]
                rep_1080p_records[key] = {
                    "file": fname,
                    "t_s": t_val,
                    "camera_stage": tel["cameraStage"],
                    "climber_y_m": round(tel["y"], 4),
                    "climber_v_m_s": round(tel["v"], 4),
                    "brake_clamp": round(tel["brakeClamp"], 4),
                    "cam_dist_to_climber_m": tel["camDistToClimber"],
                    "local_shadow_weight": tel["localShadowWeight"],
                    "local_shadow_active": tel["localShadowActive"],
                    "climberScreenMetrics": {
                        "widthPx": round(cm["widthPx"], 2),
                        "heightPx": round(cm["heightPx"], 2),
                        "widthPct": round(cm["widthPct"], 2),
                        "heightPct": round(cm["heightPct"], 2),
                        "visible": cm["visible"],
                    },
                }
                return img

            # 1) Mid follow (t=2.90)
            record_1080p_rep("mid_t29", "rep_1080p_mid_t29.png", 2.90)

            # 2) Stop frame (t=9.60) + no end-frame teleport (t=9.2 vs t=10.0) + explicit resetTrip
            record_1080p_rep("stop_t96", "rep_1080p_stop_t96.png", 9.60)
            tel_92 = drv.scrub_to(9.2)
            img_92 = drv.capture_canvas_rgb(None)
            tel_100 = drv.scrub_to(10.0)
            img_100 = drv.capture_canvas_rgb(None)
            diff_92_100 = compute_image_diff(img_92, img_100)
            tel_play_at_10 = drv.play()
            tel_reset = drv.reset_trip(autoplay=False)

            # 3) Far overview (t=0.50) -> immediately benchmark 1080p_far_C on warm t=0.50 planet FBO!
            record_1080p_rep("far_t05", "rep_1080p_far_t05.png", 0.50)
            run_bench_group([
                ("representative_1080p", "1080p_far_C", 1920, 1080, {"numSegments": 10, "renderMode": "C_instanced_local_shadow", "camera": "cam_scale_tracking_10s", "frustumCulling": True, "t": 0.5}, True),
            ])

            # 4) Occlude (t=4.60), Close (t=4.80), deterministic reverse scrub -> immediately benchmark 1080p_close_C!
            record_1080p_rep("occlude_t46", "rep_1080p_occlude_t46.png", 4.60)
            img_1080p_direct_48 = record_1080p_rep("close_t48", "rep_1080p_close_t48.png", 4.80)

            drv.page.evaluate(
                """() => {
                    const r = window.__h4bElevator.renderer;
                    r.tripController.scrubTo(0.0); r.state.t = 0.0;
                    r.tripController.scrubTo(7.5); r.state.t = 7.5;
                    r.tripController.scrubTo(2.9); r.state.t = 2.9;
                    r._shadowDirty = true;
                    r._localShadowDirty = true;
                }"""
            )
            tel_scrub_48 = drv.scrub_to(4.8)
            img_scrub_48 = drv.capture_canvas_rgb(None)
            diff_scrub_48 = compute_image_diff(img_1080p_direct_48, img_scrub_48)

            # Reorder rep_1080p_records chronologically for clean JSON output
            rep_1080p_records = {
                k: rep_1080p_records[k]
                for k in ("far_t05", "mid_t29", "occlude_t46", "close_t48", "stop_t96")
            }

            playback_pass = (
                diff_92_100["max_rgb_diff"] == 0
                and abs(tel_92["y"] - 28.0) < 1e-6
                and abs(tel_100["y"] - 28.0) < 1e-6
                and tel_100["brakeClamp"] == 1.0
                and tel_play_at_10["playing"] is False
                and abs(tel_play_at_10["y"] - 28.0) < 1e-6
                and diff_scrub_48["max_rgb_diff"] == 0
                and abs(tel_scrub_48["y"] - rep_1080p_records["close_t48"]["climber_y_m"]) < 1e-3
                and tel_reset["t"] == 0.0
                and abs(tel_reset["y"] - (-28.0)) < 1e-6
                and tel_reset["brakeClamp"] == 1.0
                and all(r["climberScreenMetrics"]["visible"] for r in rep_1080p_records.values())
            )
            gates["representative_1080p_and_playback"] = playback_pass

            run_bench_group([
                ("representative_1080p", "1080p_close_C", 1920, 1080, {"numSegments": 10, "renderMode": "C_instanced_local_shadow", "camera": "cam_scale_tracking_10s", "frustumCulling": True, "t": 4.8}, True),
            ])
            drv.check_gl_error("section4_end")
            print(f"  -> Section 4 + 5.4 done ({time.perf_counter()-t_s4:.1f}s) pass={playback_pass}", flush=True)

            drv.check_gl_error("pre_dispose_headless")
            dispose_headless = drv.dispose_and_verify()
            page.close()

            # -----------------------------------------------------------------
            # SECTION 6: Live Interactive HUD Screenshot (ui_hud_h4b.png) & Zero-Leak Dispose
            # (New page in existing context reuses HTTP cache while creating a fresh WebGL2 context!)
            # -----------------------------------------------------------------
            print("[H4b-QA] Section 6: Live interactive HUD capture (ui_hud_h4b.png) & zero-leak dispose...", flush=True)
            hud_page = context.new_page()
            hud_page.set_viewport_size({"width": 1280, "height": 720})
            hud_drv = H4bPageDriver(hud_page, label="hud")
            hud_url = f"{base_url}?segments=10&mode=C_instanced_local_shadow&camera=cam_overview_10seg&shading=f3&t=0"
            hud_load_ms = hud_drv.goto_and_wait_ready(hud_url)
            hud_page.wait_for_timeout(150)
            hud_page.screenshot(path=str(QA_FRAMES_DIR / "ui_hud_h4b.png"))
            hud_drv.check_gl_error("pre_dispose_hud")
            dispose_hud = hud_drv.dispose_and_verify()
            hud_page.close()
            context.close()

            browser.close()

        # Verify all 25 curated PNGs exist with exact required dimensions
        required_pngs: List[Tuple[str, Tuple[int, int]]] = [
            # Group A (5 x 1920x1080)
            ("rep_1080p_far_t05.png", (1920, 1080)),
            ("rep_1080p_mid_t29.png", (1920, 1080)),
            ("rep_1080p_close_t48.png", (1920, 1080)),
            ("rep_1080p_occlude_t46.png", (1920, 1080)),
            ("rep_1080p_stop_t96.png", (1920, 1080)),
            # Group B (5 x 1280x720)
            ("scale_2seg_h4hero_t48.png", (1280, 720)),
            ("scale_3seg_h4hero_t48.png", (1280, 720)),
            ("scale_10seg_overview_A_t00.png", (1280, 720)),
            ("scale_10seg_overview_B_t00.png", (1280, 720)),
            ("scale_10seg_overview_C_t00.png", (1280, 720)),
            # Group C (10 x 1280x720)
            ("closeup_10seg_A_t48.png", (1280, 720)),
            ("closeup_10seg_B_t48.png", (1280, 720)),
            ("closeup_10seg_C_t48.png", (1280, 720)),
            ("closeup_10seg_B_relight_t48.png", (1280, 720)),
            ("closeup_10seg_C_relight_t48.png", (1280, 720)),
            ("closeup_10seg_C_f1_t48.png", (1280, 720)),
            ("roller_10seg_C_t55.png", (1280, 720)),
            ("roller_10seg_C_t96.png", (1280, 720)),
            ("threshold_B_t28.png", (1280, 720)),
            ("threshold_C_t28.png", (1280, 720)),
            # Group D (5 x 1280x720)
            ("seg5_swap_B_ochre.png", (1280, 720)),
            ("seg5_swap_B_restored.png", (1280, 720)),
            ("ce_b1_instancing_bleed.png", (1280, 720)),
            ("ce_g1_joint5_misaligned.png", (1280, 720)),
            ("ui_hud_h4b.png", (1280, 720)),
        ]

        frame_inventory: List[Dict[str, Any]] = []
        all_25_valid = True
        for fname, exp_sz in required_pngs:
            fp = QA_FRAMES_DIR / fname
            if not fp.exists():
                all_25_valid = False
                frame_inventory.append({"file": fname, "exists": False, "expected_size": list(exp_sz), "pass": False})
                continue
            with Image.open(fp) as im:
                sz = im.size
            ok = (sz == exp_sz and fp.stat().st_size > 1000)
            if not ok:
                all_25_valid = False
            frame_inventory.append({
                "file": fname, "exists": True, "size": list(sz),
                "expected_size": list(exp_sz), "bytes": fp.stat().st_size, "pass": ok,
            })

        gates["all_25_curated_pngs_verified"] = all_25_valid

        zero_errors = (
            len(drv.console_errors) == 0
            and len(drv.page_errors) == 0
            and len(drv.failed_requests) == 0
            and len(drv.http_errors) == 0
            and len(drv.gl_errors) == 0
            and len(hud_drv.console_errors) == 0
            and len(hud_drv.page_errors) == 0
            and len(hud_drv.failed_requests) == 0
            and len(hud_drv.http_errors) == 0
            and len(hud_drv.gl_errors) == 0
        )
        gates["zero_console_http_gl_errors"] = zero_errors

        zero_leak_pass = (
            dispose_headless["before"]["totalHandles"] > 0
            and dispose_headless["totalRemainingHandles"] == 0
            and dispose_headless["activeRafCount"] == 0
            and dispose_headless["zeroLeak"] is True
            and dispose_hud["before"]["totalHandles"] > 0
            and dispose_hud["totalRemainingHandles"] == 0
            and dispose_hud["activeRafCount"] == 0
            and dispose_hud["zeroLeak"] is True
        )
        gates["zero_leak_dispose_headless_and_hud"] = zero_leak_pass

        overall_pass = all(gates.values())
        elapsed_s = round(time.perf_counter() - t_suite_start, 2)

        report = sanitize_json({
            "schema_version": "1.0.0",
            "experiment_id": spec.get("experiment_id", "H4B_SPACE_ELEVATOR_SCALE"),
            "task_id": spec.get("task_id", "H4b"),
            "overall_pass": overall_pass,
            "elapsed_s": elapsed_s,
            "port": args.port,
            "gates": gates,
            "environment": environment_report,
            "errors_summary": {
                "headless_console_errors": drv.console_errors,
                "headless_page_errors": drv.page_errors,
                "headless_http_errors": drv.http_errors,
                "headless_gl_errors": drv.gl_errors,
                "hud_console_errors": hud_drv.console_errors,
                "hud_page_errors": hud_drv.page_errors,
                "hud_http_errors": hud_drv.http_errors,
                "hud_gl_errors": hud_drv.gl_errors,
                "pass": zero_errors,
            },
            "scale_matrix_2_3_10": scale_matrix,
            "ab_parity_and_seg5_isolation": {
                "mode_a_vs_b_parity": {
                    "overview_10seg_f3": parity_overview_f3,
                    "overview_10seg_c_vs_b_far": parity_overview_c_vs_b,
                    "closeup_10seg_f3": parity_closeup_f3,
                    "closeup_10seg_f1": parity_closeup_f1,
                    "closeup_10seg_clay": parity_closeup_clay,
                    "closeup_10seg_relight_f3": parity_closeup_relight,
                    "pass": ab_parity_all_pass,
                },
                "seg5_ochre_swap_cycles": seg5_swap_cycles,
                "seg5_isolation_pass": seg5_isolation_pass,
                "ce_b1_instancing_bleed": {
                    "seg1_cladding_roi_diff": ceb1_seg1_roi,
                    "seg8_cladding_roi_diff": ceb1_seg8_roi,
                    "isolation_check_passed": ceb1_isolation_passed,
                    "expected_isolation_check_passed": False,
                    "counterexample_caught": ceb1_caught,
                    "restored_gpu_handles_delta": ceb1_h_delta,
                    "restored_gpu_bytes_delta": ceb1_b_delta,
                    "restored_max_rgb_diff": ceb1_rest_diff["max_rgb_diff"],
                    "pass": ceb1_caught,
                },
                "ce_g1_upper_joint_misaligned": {
                    "joint_0_within_tolerance": j0_ceg1["withinTolerance"],
                    "joint_5_within_tolerance": j5_ceg1["withinTolerance"],
                    "joint_5_rail_max_misalignment_m": round(j5_ceg1["railEndpointMaxMisalignmentM"], 6),
                    "joint_5_tangent_deviation_deg": round(j5_ceg1["tangentDeviationDeg"], 6),
                    "overview_visual_diff_vs_baseline": ceg1_diff_vs_base,
                    "restored_all_joints_within_tolerance": m_ceg1_rest["allJointsWithinTolerance"],
                    "restored_max_rgb_diff": ceg1_rest_diff["max_rgb_diff"],
                    "counterexample_caught": ceg1_caught,
                    "pass": ceg1_caught,
                },
                "pass": ab_parity_all_pass and seg5_isolation_pass and ceb1_caught and ceg1_caught,
            },
            "mode_c_local_shadow_and_threshold": {
                "closeup_10seg_t48_comparison": {
                    "A_vs_B_parity": parity_closeup_f3,
                    "C_vs_B_full_diff": diff_closeup_C_vs_B,
                    "C_vs_B_ring0_masked_diff": masked_C_vs_B_ring0,
                    "C_vs_B_relight_diff": diff_relight_C_vs_B,
                    "global_shadow_texel_cm": cu_10_B_nc["globalShadowTexelCm"],
                    "local_shadow_texel_cm": cu_10_C_nc["localShadowTexelCm"],
                    "texel_sharpness_gain_x": round(texel_ratio, 2),
                    "ring0_left_deck_gradient_B": grad_B_deck,
                    "ring0_left_deck_gradient_C": grad_C_deck,
                    "ring0_left_deck_sawtooth_jaggies_reduction_pct": jaggies_reduction_pct,
                    "full_closeup_gradient_B": full_cu_grad_B,
                    "full_closeup_gradient_C": full_cu_grad_C,
                    "roller_macro_open_vs_clamped_diff": roller_open_vs_clamped_diff,
                },
                "threshold_smoothness_sweep": threshold_sweep,
                "threshold_t28_C_vs_B_diff": diff_thresh_28,
                "threshold_ramp_monotone": ramp_monotone,
                "static_shadow_non_swimming": {
                    "camera": "cam_diag_closeup",
                    "probe_world_pt": [8.8, 1.5, 6.2],
                    "static_bevel_roi": list(static_bevel_roi),
                    "diff_t46_vs_t48": swim_diff_46_48,
                    "diff_t48_vs_t50": swim_diff_48_50,
                    "diff_t46_vs_t50": swim_diff_46_50,
                    "pass": static_non_swimming_pass,
                },
                "pass": mode_c_sharpness_pass,
            },
            "representative_1080p_and_playback": {
                "frames_1920x1080": rep_1080p_records,
                "no_end_frame_teleport": {
                    "t92_vs_t100_diff": diff_92_100,
                    "t92_y_m": tel_92["y"],
                    "t100_y_m": tel_100["y"],
                    "t100_brake_clamp": tel_100["brakeClamp"],
                    "play_at_t100_playing": tel_play_at_10["playing"],
                    "play_at_t100_y_m": tel_play_at_10["y"],
                },
                "reverse_scrub_determinism": {
                    "sequence": "0.0 -> 7.5 -> 2.9 -> 4.8 vs direct 4.8",
                    "diff": diff_scrub_48,
                },
                "explicit_reset_trip": {
                    "t": tel_reset["t"],
                    "y_m": tel_reset["y"],
                    "brake_clamp": tel_reset["brakeClamp"],
                },
                "pass": playback_pass,
            },
            "strictly_serial_swiftshader_benchmarks": benchmarks,
            "zero_leak_dispose": {
                "headless": dispose_headless,
                "hud": {**dispose_hud, "hud_load_ms": hud_load_ms},
                "pass": zero_leak_pass,
            },
            "qa_frames_inventory": frame_inventory,
        })

        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

        print(f"\n=== Starfire H4b Automated QA & Serial Benchmark Summary ({elapsed_s:.2f}s) ===", flush=True)
        for gname, gok in gates.items():
            print(f"  [{'PASS' if gok else 'FAIL'}] {gname}", flush=True)
        print(f"  OVERALL H4b QA: {'PASS' if overall_pass else 'FAIL'} -> {REPORT_PATH}", flush=True)
        return 0 if overall_pass else 1
    finally:
        if server_proc.poll() is None:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server_proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
