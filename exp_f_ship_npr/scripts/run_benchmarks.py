#!/usr/bin/env python3
"""
Experiment F (exp_f_ship_npr) — 720p & 1080p 3-Round WebGL2 Performance Benchmark Runner.

Requirement (02-F-Ship-NPR.md):
  "720p、1080p 各预热后每档单跑三轮。记录浏览器、设备、硬件或软件渲染、船宽像素与离屏分辨率、
   载入字节、额外纹理及缓冲显存估算、绘制次数、帧间隔中位数和 P95。能取 GPU 计时再报着色耗时。
   离线视频帧率与实机表现分开写。"

Key measurement integrity guarantee:
  - On hardware GPUs (`rendering_backend == "hardware"`), uses `window.__EXP_F__.runBenchmark`
    directly with real rAF pacing (default: warmup=20, frames=60 x 3 rounds = 180 frames/mode).
  - On headless software WebGL2 (e.g., Chromium ANGLE Vulkan SwiftShader), Chromium's
    `requestAnimationFrame` ticks asynchronously at a synthetic 16.67 ms until the out-of-process
    GPU command buffer overflows and stalls, and `gl.finish()` does not block the JS thread —
    which also leaves `EXT_disjoint_timer_query_webgl2` queries unresolved. Therefore, on
    software backends (`--timing-mode auto` or `sync_readpixels`), each rendered frame is
    synchronized via a 1x1 `gl.readPixels` completion barrier + `pollGpuTimers()`, yielding
    true end-to-end frame completion times AND valid non-disjoint per-pass GPU shader timings
    (`ship_pass_ms`, `tensor_pass_ms`, `kuwahara_pass_ms`, `composite_pass_ms`).

Pure Python 3.12 stdlib + Playwright Chromium (no numpy dependency).
"""

import argparse
import functools
import http.server
import json
import math
import os
import platform
import re
import socketserver
import statistics
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from playwright.sync_api import sync_playwright

DEFAULT_MODES = ["f0_off", "f0_on", "f1", "f3"]
DEFAULT_RESOLUTIONS = [(1280, 720, "720p"), (1920, 1080, "1080p")]
DEFAULT_SCENE = "harbor_cruise"
DEFAULT_HW_WARMUP = 20
DEFAULT_HW_FRAMES = 60
DEFAULT_SW_WARMUP = 4
DEFAULT_SW_FRAMES_720P = 8
DEFAULT_SW_FRAMES_1080P = 6
DEFAULT_ROUNDS = 3
DEFAULT_SETTLE_MS = 150
DEFAULT_T_START = 1.0
DEFAULT_T_END = 9.0

CHROMIUM_LAUNCH_ARGS = [
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-unsafe-swiftshader",
    "--ignore-gpu-blocklist",
]

SOFTWARE_RENDERER_TOKENS = (
    "swiftshader",
    "llvmpipe",
    "softpipe",
    "swrast",
    "microsoft basic render",
    "warp",
    "mesa offscreen",
    "subzero",
    "software",
)


# ---------------------------------------------------------------------------
# Embedded local HTTP server (ephemeral localhost port, zero external deps)
# ---------------------------------------------------------------------------

class QuietStaticHandler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".glsl": "text/plain; charset=utf-8",
        ".glb": "model/gltf-binary",
        ".webp": "image/webp",
        ".js": "application/javascript; charset=utf-8",
        ".mjs": "application/javascript; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".html": "text/html; charset=utf-8",
        ".png": "image/png",
    }

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, format: str, *args: Any) -> None:
        if os.environ.get("EXP_F_VERBOSE_HTTP") == "1":
            super().log_message(format, *args)


class EphemeralTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


class LocalStaticServer:
    """Context manager that serves root_dir on a free 127.0.0.1 port."""

    def __init__(self, root_dir: str, host: str = "127.0.0.1") -> None:
        self.root_dir = os.path.abspath(root_dir)
        self.host = host
        self._httpd: Optional[EphemeralTCPServer] = None
        self._thread: Optional[threading.Thread] = None
        self.port: int = 0

    def __enter__(self) -> str:
        handler = functools.partial(QuietStaticHandler, directory=self.root_dir)
        self._httpd = EphemeralTCPServer((self.host, 0), handler)
        self.port = int(self._httpd.server_address[1])
        self._thread = threading.Thread(
            target=self._httpd.serve_forever,
            name="exp_f_bench_http",
            daemon=True,
        )
        self._thread.start()
        return f"http://{self.host}:{self.port}"

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self._httpd is not None:
            try:
                self._httpd.shutdown()
            finally:
                self._httpd.server_close()
                self._httpd = None
        if self._thread is not None:
            self._thread.join(timeout=3.0)
            self._thread = None


# ---------------------------------------------------------------------------
# Pure-Python math & statistics utilities (no numpy)
# ---------------------------------------------------------------------------

def is_num(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


def to_floats(values: Optional[Sequence[Any]]) -> List[float]:
    if not values:
        return []
    return [float(v) for v in values if is_num(v)]


def percentile(values: Sequence[Any], p: float) -> Optional[float]:
    """Exact linear-interpolation percentile (matches numpy.percentile linear)."""
    clean = sorted(to_floats(values))
    if not clean:
        return None
    if len(clean) == 1:
        return clean[0]
    k = (len(clean) - 1) * (p / 100.0)
    lo = math.floor(k)
    hi = math.ceil(k)
    if lo == hi:
        return clean[int(k)]
    return clean[lo] + (clean[hi] - clean[lo]) * (k - lo)


def r_opt(val: Any, digits: int = 3) -> Optional[float]:
    return round(float(val), digits) if is_num(val) else None


def fps_from_ms(ms: Any) -> Optional[float]:
    if not is_num(ms) or float(ms) <= 0.0:
        return None
    return round(1000.0 / float(ms), 2)


def bytes_to_mib(num_bytes: Any, digits: int = 3) -> Optional[float]:
    if not is_num(num_bytes):
        return None
    return round(float(num_bytes) / (1024.0 * 1024.0), digits)


def summarize_series(values: Sequence[Any], digits: int = 3, include_fps: bool = False) -> Optional[Dict[str, Any]]:
    clean = to_floats(values)
    if not clean:
        return None
    med = statistics.median(clean)
    p95 = percentile(clean, 95.0)
    mean_v = statistics.fmean(clean)
    stdev_v = statistics.stdev(clean) if len(clean) >= 2 else 0.0
    out: Dict[str, Any] = {
        "count": len(clean),
        "median": round(med, digits),
        "p95": round(p95, digits) if p95 is not None else None,
        "mean": round(mean_v, digits),
        "min": round(min(clean), digits),
        "max": round(max(clean), digits),
        "stdev": round(stdev_v, digits),
    }
    if include_fps:
        out["equivalent_realtime_fps"] = fps_from_ms(med)
    return out


# ---------------------------------------------------------------------------
# System / Hardware / Asset / Browser / WebGL2 Environment Collectors
# ---------------------------------------------------------------------------

def collect_system_info() -> Dict[str, Any]:
    cpu_model = None
    cpu_arch = platform.machine()
    cores_per_socket = None
    sockets = None
    threads_per_core = None
    hypervisor = None

    try:
        out = subprocess.check_output(["lscpu"], text=True, stderr=subprocess.DEVNULL, timeout=5)
        lscpu_map: Dict[str, str] = {}
        for line in out.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                lscpu_map[k.strip()] = v.strip()
        cpu_model = lscpu_map.get("Model name")
        cpu_arch = lscpu_map.get("Architecture", cpu_arch)
        hypervisor = lscpu_map.get("Hypervisor vendor")
        if lscpu_map.get("Core(s) per socket", "").isdigit():
            cores_per_socket = int(lscpu_map["Core(s) per socket"])
        if lscpu_map.get("Socket(s)", "").isdigit():
            sockets = int(lscpu_map["Socket(s)"])
        if lscpu_map.get("Thread(s) per core", "").isdigit():
            threads_per_core = int(lscpu_map["Thread(s) per core"])
    except Exception:
        pass

    if not cpu_model and os.path.isfile("/proc/cpuinfo"):
        try:
            with open("/proc/cpuinfo", "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if line.lower().startswith("model name"):
                        cpu_model = line.split(":", 1)[1].strip()
                        break
        except Exception:
            pass

    logical_cores = os.cpu_count() or 1
    physical_cores = (
        cores_per_socket * sockets
        if (cores_per_socket is not None and sockets is not None)
        else logical_cores
    )

    ram_total_kb = None
    ram_avail_kb = None
    if os.path.isfile("/proc/meminfo"):
        try:
            with open("/proc/meminfo", "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if line.startswith("MemTotal:"):
                        m = re.search(r"(\d+)", line)
                        if m:
                            ram_total_kb = int(m.group(1))
                    elif line.startswith("MemAvailable:"):
                        m = re.search(r"(\d+)", line)
                        if m:
                            ram_avail_kb = int(m.group(1))
        except Exception:
            pass

    ram_total_bytes = ram_total_kb * 1024 if ram_total_kb is not None else None
    ram_total_gib = round(ram_total_bytes / (1024.0 ** 3), 2) if ram_total_bytes is not None else None

    return {
        "os_platform": platform.platform(),
        "os_system": platform.system(),
        "os_release": platform.release(),
        "machine": platform.machine(),
        "python_version": platform.python_version(),
        "cpu_model": cpu_model or "Unknown CPU",
        "cpu_architecture": cpu_arch,
        "cpu_cores_logical": logical_cores,
        "cpu_cores_physical": physical_cores,
        "cpu_threads_per_core": threads_per_core,
        "hypervisor": hypervisor,
        "ram_total_kb": ram_total_kb,
        "ram_total_bytes": ram_total_bytes,
        "ram_total_gib": ram_total_gib,
        "ram_available_kb_at_start": ram_avail_kb,
    }


def classify_rendering_backend(vendor: str, renderer: str) -> Tuple[str, str]:
    combined = f"{vendor} {renderer}".lower()
    for token in SOFTWARE_RENDERER_TOKENS:
        if token in combined:
            return "software", f"matched software renderer token '{token}'"
    return "hardware", "hardware GPU renderer (no software token matched)"


def measure_disk_assets(root_dir: str) -> Dict[str, Any]:
    glb_path = os.path.join(root_dir, "assets", "hero_ship_lod.glb")
    bg_path = os.path.join(root_dir, "assets", "l3_river_clean_base.webp")
    manifest_path = os.path.join(root_dir, "inputs_manifest.json")

    glb_bytes = os.path.getsize(glb_path) if os.path.isfile(glb_path) else 0
    bg_bytes = os.path.getsize(bg_path) if os.path.isfile(bg_path) else 0
    pinned_commit = None
    if os.path.isfile(manifest_path):
        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                pinned_commit = json.load(f).get("pinned_commit")
        except Exception:
            pass

    return {
        "glb_path": "assets/hero_ship_lod.glb",
        "glb_bytes": glb_bytes,
        "background_webp_path": "assets/l3_river_clean_base.webp",
        "background_webp_bytes": bg_bytes,
        "total_bytes": glb_bytes + bg_bytes,
        "pinned_commit": pinned_commit,
    }


def collect_browser_and_webgl_info(page: Any, browser_version: str) -> Dict[str, Any]:
    raw = page.evaluate(
        """() => {
            const api = window.__EXP_F__ || {};
            const env = typeof api.getEnv === 'function' ? api.getEnv() : null;
            return {
                userAgent: navigator.userAgent,
                hardwareConcurrency: navigator.hardwareConcurrency || null,
                devicePixelRatio: window.devicePixelRatio || 1,
                env,
            };
        }"""
    )
    env = raw.get("env") or {}
    vendor = str(env.get("unmaskedVendor") or env.get("vendor") or env.get("glVendor") or "")
    renderer = str(env.get("unmaskedRenderer") or env.get("renderer") or env.get("glRenderer") or "")
    backend, backend_reason = classify_rendering_backend(vendor, renderer)

    webgl2_info = {
        "unmasked_vendor": vendor,
        "unmasked_renderer": renderer,
        "gl_vendor": env.get("glVendor"),
        "gl_renderer": env.get("glRenderer"),
        "webgl_version": env.get("glVersion"),
        "glsl_version": env.get("shadingLanguageVersion"),
        "rendering_backend": backend,
        "rendering_backend_reason": backend_reason,
        "renderer_is_software_flag": bool(env.get("isSoftwareRenderer", backend == "software")),
        "hasTimerQuery": bool(env.get("hasTimerQuery", False)),
        "maxSamples": int(env.get("maxSamples") or 0),
        "msaaSamples": int(env.get("msaaSamples") or 0),
        "maxTextureSize": int(env.get("maxTextureSize") or 0),
        "hasAniso": bool(env.get("hasAniso", False)),
        "anisotropyApplied": env.get("anisotropyApplied", 1.0),
    }

    return {
        "browser_name": "Chromium",
        "browser_version": browser_version,
        "user_agent": raw.get("userAgent") or env.get("userAgent"),
        "hardware_concurrency_js": raw.get("hardwareConcurrency"),
        "device_pixel_ratio": raw.get("devicePixelRatio"),
        "chromium_launch_args": list(CHROMIUM_LAUNCH_ARGS),
        "webgl2": webgl2_info,
        "asset_stats": env.get("assetStats"),
    }


# ---------------------------------------------------------------------------
# Exact VRAM Estimate Breakdown (aligned byte-for-byte with renderer.js)
# ---------------------------------------------------------------------------

def build_vram_breakdown(
    vram_br: Optional[Dict[str, Any]],
    width: int,
    height: int,
    mode: str,
    max_samples: int,
    scene: str,
) -> Dict[str, Any]:
    vb = vram_br if isinstance(vram_br, dict) else {}
    px = width * height
    samples = int(vb.get("msaaSamples") or min(4, max(1, max_samples or 4)))

    msaa_color_b = px * 4 * samples
    msaa_depth_b = px * 4 * samples
    resolve_fbo_b = px * 4
    common_ship_fbo_b = int(vb.get("commonShipFboBytes") or (msaa_color_b + msaa_depth_b + resolve_fbo_b))

    f0_on_extra_b = int(vb.get("f0OnExtraFboBytes") or (px * 4 * 2))
    tensor_pool_b = f0_on_extra_b // 2
    kuwahara_pool_b = f0_on_extra_b - tensor_pool_b

    brush_pool_b = int(vb.get("brushTextureVramBytes") or 1398100)  # 512x512 RGBA8 mipmapped
    glb_geom_b = int(vb.get("geometryVramBytes") or 1444358)
    glb_tex_b = int(vb.get("pbrTextureVramBytes") or 16777212)
    bg_tex_b = int(vb.get("bgTextureVramBytes") or ((1344 * 756 * 4) if scene.startswith("harbor") else 0))

    uses_kuwahara = mode == "f0_on"
    uses_f3_brush = mode in ("f3", "f3_stroke", "f3_screen", "f3_screen_stroke")

    tensor_active_b = tensor_pool_b if uses_kuwahara else 0
    kuwahara_active_b = kuwahara_pool_b if uses_kuwahara else 0
    brush_active_b = brush_pool_b if uses_f3_brush else 0

    mode_delta_extra_b = tensor_active_b + kuwahara_active_b + brush_active_b
    extra_offscreen_and_npr_b = common_ship_fbo_b + mode_delta_extra_b
    base_glb_total_b = glb_geom_b + glb_tex_b
    shared_base_b = int(vb.get("sharedBaseBytes") or (base_glb_total_b + bg_tex_b + common_ship_fbo_b))
    total_vram_b = shared_base_b + mode_delta_extra_b

    return {
        "source": "renderer_vramBreakdown" if vb else "analytical_webgl2_estimate",
        "msaa_samples": samples,
        "msaa_color_bytes": msaa_color_b,
        "msaa_depth_bytes": msaa_depth_b,
        "msaa_total_bytes": msaa_color_b + msaa_depth_b,
        "resolve_fbo_bytes": resolve_fbo_b,
        "common_ship_fbo_bytes": common_ship_fbo_b,
        "tensor_fbo_bytes_mode_active": tensor_active_b,
        "tensor_fbo_bytes_allocated_pool": tensor_pool_b,
        "kuwahara_fbo_bytes_mode_active": kuwahara_active_b,
        "kuwahara_fbo_bytes_allocated_pool": kuwahara_pool_b,
        "f3_brush_texture_bytes_mode_active": brush_active_b,
        "f3_brush_texture_bytes_allocated_pool": brush_pool_b,
        "base_glb_geometry_bytes": glb_geom_b,
        "base_glb_textures_bytes": glb_tex_b,
        "base_glb_total_bytes": base_glb_total_b,
        "background_texture_bytes": bg_tex_b,
        "mode_delta_extra_bytes": mode_delta_extra_b,
        "mode_delta_extra_mib": bytes_to_mib(mode_delta_extra_b),
        "extra_offscreen_and_npr_bytes": extra_offscreen_and_npr_b,
        "extra_offscreen_and_npr_mib": bytes_to_mib(extra_offscreen_and_npr_b),
        "shared_base_bytes": shared_base_b,
        "shared_base_mib": bytes_to_mib(shared_base_b),
        "total_estimated_vram_bytes": total_vram_b,
        "total_estimated_vram_mib": bytes_to_mib(total_vram_b),
    }


# ---------------------------------------------------------------------------
# Synchronized Mode Runner (true SwiftShader completion + per-pass GPU timer)
# ---------------------------------------------------------------------------

def run_pair_sync_readpixels(
    page: Any,
    width: int,
    height: int,
    res_label: str,
    scene: str,
    mode: str,
    warmup_frames: int,
    measure_frames: int,
    rounds: int,
    settle_ms: int,
    t_start: float,
    t_end: float,
    has_timer_query: bool,
    max_samples: int,
    disk_assets: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Execute warmup + 3 independent rounds using 1x1 gl.readPixels GPU completion barrier
    and EXT_disjoint_timer_query_webgl2 per-pass queries.
    """
    raw = page.evaluate(
        """async (opts) => {
            const api = window.__EXP_F__;
            const r = api && api.renderer;
            if (!r) throw new Error('window.__EXP_F__.renderer not available');

            if (typeof api.setState === 'function') {
                api.setState({
                    width: opts.width,
                    height: opts.height,
                    scene: opts.scene,
                    mode: opts.mode,
                    viewLayout: 'single',
                    playing: false,
                });
            }
            r.resize(opts.width, opts.height);

            const gl = r.gl;
            const ext = r.extTimerQuery;
            const syncPx = new Uint8Array(4);

            const baseOpts = {
                scene: opts.scene,
                mode: opts.mode,
                viewLayout: 'single',
                kuwRadius: 4.5,
                kuwMix: 0.80,
                strokeStrength: 1.0,
                strokeScale: [14.0, 38.0],
                normalStrength: 0.60,
                fixMat2SR: false,
                t7FixedCropDiag: false,
                straightAlphaDiag: false,
                t7OriginalDiag: false,
                shipOnly: false,
            };

            // Drain any stale GPU work or pending timer queries from prior runs
            gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, syncPx);
            if (ext) {
                r._gpuTimerCapture = null;
                r.pollGpuTimers();
                for (const bundle of r._pendingQueries) {
                    for (const item of bundle.queries) gl.deleteQuery(item.query);
                }
                r._pendingQueries.length = 0;
                gl.getParameter(ext.GPU_DISJOINT_EXT); // clear sticky disjoint flag
            }

            // Warmup frames (discard timings)
            for (let i = 0; i < opts.warmupFrames; i++) {
                const frac = opts.warmupFrames > 1 ? i / (opts.warmupFrames - 1) : 0.5;
                const t = opts.tStart + frac * (opts.tEnd - opts.tStart);
                r.renderFrame({ ...baseOpts, timeSec: t, enableGpuTimer: false });
                gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, syncPx);
            }

            if (opts.settleMs > 0) {
                await new Promise((resolve) => setTimeout(resolve, opts.settleMs));
            }

            const roundsOut = [];
            for (let rd = 0; rd < opts.rounds; rd++) {
                if (rd > 0 && opts.settleMs > 0) {
                    await new Promise((resolve) => setTimeout(resolve, Math.min(100, opts.settleMs)));
                }
                if (ext) {
                    gl.getParameter(ext.GPU_DISJOINT_EXT); // clear sticky flag before round
                }

                const frameIntervalsMs = [];
                const cpuSubmitMs = [];
                const drawCallsList = [];
                const shipWidthsPx = [];
                const shipHeightsPx = [];
                const scissorWidthsPx = [];
                const scissorHeightsPx = [];
                const scissorAreasPx = [];
                const gpuCaptured = [];
                let disjointEvents = 0;

                r._gpuTimerCapture = gpuCaptured;

                for (let f = 0; f < opts.measureFrames; f++) {
                    const frac = opts.measureFrames > 1 ? f / (opts.measureFrames - 1) : 0.5;
                    const t = opts.tStart + frac * (opts.tEnd - opts.tStart);

                    const t0 = performance.now();
                    const tel = r.renderFrame({ ...baseOpts, timeSec: t, enableGpuTimer: Boolean(ext) });
                    const tSubmit = performance.now();
                    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, syncPx);
                    const tDone = performance.now();

                    cpuSubmitMs.push(tSubmit - t0);
                    frameIntervalsMs.push(tDone - t0);

                    if (tel) {
                        if (Number.isFinite(tel.drawCalls)) drawCallsList.push(tel.drawCalls);
                        if (tel.shipBboxPx) {
                            if (Number.isFinite(tel.shipBboxPx.width)) shipWidthsPx.push(tel.shipBboxPx.width);
                            if (Number.isFinite(tel.shipBboxPx.height)) shipHeightsPx.push(tel.shipBboxPx.height);
                        }
                        if (tel.scissorRectGl && Number.isFinite(tel.scissorRectGl.width) && Number.isFinite(tel.scissorRectGl.height)) {
                            scissorWidthsPx.push(tel.scissorRectGl.width);
                            scissorHeightsPx.push(tel.scissorRectGl.height);
                            scissorAreasPx.push(tel.scissorRectGl.width * tel.scissorRectGl.height);
                        }
                    }

                    if (ext) {
                        const prevLen = r._pendingQueries.length;
                        const prevCap = gpuCaptured.length;
                        r.pollGpuTimers();
                        if (prevLen > 0 && r._pendingQueries.length === 0 && gpuCaptured.length === prevCap) {
                            disjointEvents += 1;
                        }
                    }
                }

                // Drain any remaining queries from the final frame of this round
                if (ext) {
                    gl.flush();
                    for (let w = 0; w < 6 && r._pendingQueries.length > 0; w++) {
                        await new Promise((resolve) => setTimeout(resolve, 10));
                        r.pollGpuTimers();
                    }
                    // Clean up anything still pending so it never leaks into the next round
                    for (const bundle of r._pendingQueries) {
                        for (const item of bundle.queries) gl.deleteQuery(item.query);
                    }
                    r._pendingQueries.length = 0;
                }
                r._gpuTimerCapture = null;

                const gpuTotalMs = [];
                const gpuPasses = { ship: [], tensor: [], kuwahara: [], composite: [] };
                for (const g of gpuCaptured) {
                    if (g.mode !== opts.mode) continue;
                    if (Number.isFinite(g.totalMs)) gpuTotalMs.push(g.totalMs);
                    for (const pk of Object.keys(gpuPasses)) {
                        if (g.passes && Number.isFinite(g.passes[pk])) {
                            gpuPasses[pk].push(g.passes[pk]);
                        }
                    }
                }

                roundsOut.push({
                    round: rd + 1,
                    frameIntervalsMs,
                    cpuSubmitMs,
                    drawCallsList,
                    shipWidthsPx,
                    shipHeightsPx,
                    scissorWidthsPx,
                    scissorHeightsPx,
                    scissorAreasPx,
                    gpuTotalMs,
                    gpuPasses,
                    disjointEvents,
                });
            }

            const env = r.getEnvironmentInfo();
            return {
                width: opts.width,
                height: opts.height,
                scene: opts.scene,
                mode: opts.mode,
                rounds: roundsOut,
                environment: env,
            };
        }""",
        {
            "width": width,
            "height": height,
            "scene": scene,
            "mode": mode,
            "warmupFrames": warmup_frames,
            "measureFrames": measure_frames,
            "rounds": rounds,
            "settleMs": settle_ms,
            "tStart": t_start,
            "tEnd": t_end,
        },
    )

    env = raw.get("environment") or {}
    vram_br = env.get("vramBreakdown")
    asset_stats = env.get("assetStats") or {}

    glb_bytes = int(asset_stats.get("glbFileBytes") or disk_assets["glb_bytes"])
    bg_bytes = int(
        asset_stats.get("bgFileBytes")
        if asset_stats.get("bgFileBytes") is not None
        else (disk_assets["background_webp_bytes"] if scene.startswith("harbor") else 0)
    )
    loaded_asset_bytes = {
        "glb_bytes": glb_bytes,
        "background_webp_bytes": bg_bytes,
        "total_bytes": glb_bytes + bg_bytes,
        "total_mib": bytes_to_mib(glb_bytes + bg_bytes),
    }

    vram_estimate = build_vram_breakdown(
        vram_br=vram_br,
        width=width,
        height=height,
        mode=mode,
        max_samples=max_samples,
        scene=scene,
    )

    frame_area_px = width * height
    pooled_frames: List[float] = []
    pooled_cpu_submit: List[float] = []
    pooled_gpu_total: List[float] = []
    pooled_gpu_passes: Dict[str, List[float]] = {
        "ship_pass_ms": [],
        "tensor_pass_ms": [],
        "kuwahara_pass_ms": [],
        "composite_pass_ms": [],
    }
    pooled_draws: List[float] = []
    pooled_ship_w: List[float] = []
    pooled_ship_h: List[float] = []
    pooled_sc_w: List[float] = []
    pooled_sc_h: List[float] = []
    pooled_sc_area: List[float] = []
    total_disjoint = 0

    round_medians: List[float] = []
    round_p95s: List[float] = []
    rounds_structured: List[Dict[str, Any]] = []

    pass_map = [
        ("ship_pass_ms", "ship"),
        ("tensor_pass_ms", "tensor"),
        ("kuwahara_pass_ms", "kuwahara"),
        ("composite_pass_ms", "composite"),
    ]

    for rr in raw.get("rounds") or []:
        f_ms = to_floats(rr.get("frameIntervalsMs"))
        c_ms = to_floats(rr.get("cpuSubmitMs"))
        g_tot = to_floats(rr.get("gpuTotalMs"))
        g_p = rr.get("gpuPasses") or {}
        d_list = to_floats(rr.get("drawCallsList"))
        sw_list = to_floats(rr.get("shipWidthsPx"))
        sh_list = to_floats(rr.get("shipHeightsPx"))
        scw_list = to_floats(rr.get("scissorWidthsPx"))
        sch_list = to_floats(rr.get("scissorHeightsPx"))
        sca_list = to_floats(rr.get("scissorAreasPx"))
        r_disj = int(rr.get("disjointEvents") or 0)

        pooled_frames.extend(f_ms)
        pooled_cpu_submit.extend(c_ms)
        pooled_gpu_total.extend(g_tot)
        pooled_draws.extend(d_list)
        pooled_ship_w.extend(sw_list)
        pooled_ship_h.extend(sh_list)
        pooled_sc_w.extend(scw_list)
        pooled_sc_h.extend(sch_list)
        pooled_sc_area.extend(sca_list)
        total_disjoint += r_disj

        r_frame_sum = summarize_series(f_ms, include_fps=True) or {}
        r_cpu_sum = summarize_series(c_ms, include_fps=False) or {}
        if is_num(r_frame_sum.get("median")):
            round_medians.append(float(r_frame_sum["median"]))
        if is_num(r_frame_sum.get("p95")):
            round_p95s.append(float(r_frame_sum["p95"]))

        r_pass_sums: Dict[str, Optional[Dict[str, Any]]] = {}
        for canonical, js_key in pass_map:
            pts = to_floats(g_p.get(js_key))
            pooled_gpu_passes[canonical].extend(pts)
            r_pass_sums[canonical] = summarize_series(pts) if pts else None

        if not has_timer_query:
            r_gpu_status = "unavailable"
            r_gpu_reason = "EXT_disjoint_timer_query_webgl2 not supported"
        elif g_tot:
            r_gpu_status = "ok"
            r_gpu_reason = f"{len(g_tot)} valid non-disjoint timer queries collected (disjoint={r_disj})"
        elif r_disj > 0:
            r_gpu_status = "disjoint"
            r_gpu_reason = f"GPU_DISJOINT_EXT invalidated queries (disjoint={r_disj})"
        else:
            r_gpu_status = "unavailable"
            r_gpu_reason = "no completed GPU timer queries returned"

        r_sc_area = statistics.median(sca_list) if sca_list else None
        r_scissor = {
            "active_for_kuwahara": mode == "f0_on",
            "median_width": round(statistics.median(scw_list), 1) if scw_list else None,
            "median_height": round(statistics.median(sch_list), 1) if sch_list else None,
            "median_area_px": round(r_sc_area, 1) if r_sc_area is not None else None,
            "frame_area_px": frame_area_px,
            "median_frame_pct": round((r_sc_area * 100.0) / frame_area_px, 2)
            if (r_sc_area is not None and frame_area_px > 0)
            else None,
        }

        rounds_structured.append(
            {
                "round": int(rr.get("round") or (len(rounds_structured) + 1)),
                "frame_interval_ms": r_frame_sum,
                "cpu_submit_ms": r_cpu_sum,
                "gpu_shader_ms": {
                    "status": r_gpu_status,
                    "reason": r_gpu_reason,
                    "valid_sample_count": len(g_tot),
                    "disjoint_count": r_disj,
                    "total": summarize_series(g_tot) if g_tot else None,
                    "passes": r_pass_sums,
                },
                "draw_calls_per_frame": int(round(statistics.median(d_list))) if d_list else None,
                "ship_width_px": {
                    "min": round(min(sw_list), 1) if sw_list else None,
                    "median": round(statistics.median(sw_list), 1) if sw_list else None,
                    "max": round(max(sw_list), 1) if sw_list else None,
                },
                "ship_height_px": {
                    "min": round(min(sh_list), 1) if sh_list else None,
                    "median": round(statistics.median(sh_list), 1) if sh_list else None,
                    "max": round(max(sh_list), 1) if sh_list else None,
                },
                "offscreen_fbo_resolution": [width, height],
                "scissor_roi_px": r_scissor,
                "loaded_asset_bytes": loaded_asset_bytes,
                "extra_vram_estimate_bytes": vram_estimate,
            }
        )

    agg_frame = summarize_series(pooled_frames, include_fps=True) or {}
    agg_frame["timing_method"] = "sync_readpixels_1x1"
    agg_frame["per_round_median_ms"] = [round(v, 3) for v in round_medians]
    agg_frame["per_round_p95_ms"] = [round(v, 3) for v in round_p95s]
    agg_frame["inter_round_median_cv_pct"] = (
        round((statistics.stdev(round_medians) / statistics.fmean(round_medians)) * 100.0, 2)
        if len(round_medians) >= 2 and statistics.fmean(round_medians) > 0
        else 0.0
    )

    agg_cpu = summarize_series(pooled_cpu_submit, include_fps=False) or {}

    agg_gpu_passes: Dict[str, Optional[Dict[str, Any]]] = {
        pk: (summarize_series(vals) if vals else None)
        for pk, vals in pooled_gpu_passes.items()
    }
    if not has_timer_query:
        agg_gpu_status = "unavailable"
        agg_gpu_reason = "EXT_disjoint_timer_query_webgl2 not supported"
    elif pooled_gpu_total:
        agg_gpu_status = "ok"
        agg_gpu_reason = (
            f"{len(pooled_gpu_total)} valid non-disjoint GPU timer samples across "
            f"{len(rounds_structured)} rounds (disjoint={total_disjoint})"
        )
    elif total_disjoint > 0:
        agg_gpu_status = "disjoint"
        agg_gpu_reason = f"GPU_DISJOINT_EXT invalidated all timer queries (disjoint={total_disjoint})"
    else:
        agg_gpu_status = "unavailable"
        agg_gpu_reason = "no valid GPU timer query samples returned"

    agg_sc_area = statistics.median(pooled_sc_area) if pooled_sc_area else None
    agg_scissor = {
        "active_for_kuwahara": mode == "f0_on",
        "median_width": round(statistics.median(pooled_sc_w), 1) if pooled_sc_w else None,
        "median_height": round(statistics.median(pooled_sc_h), 1) if pooled_sc_h else None,
        "median_area_px": round(agg_sc_area, 1) if agg_sc_area is not None else None,
        "frame_area_px": frame_area_px,
        "median_frame_pct": round((agg_sc_area * 100.0) / frame_area_px, 2)
        if (agg_sc_area is not None and frame_area_px > 0)
        else None,
    }

    return {
        "resolution_label": res_label,
        "resolution": [width, height],
        "scene": scene,
        "mode": mode,
        "timing_method": "sync_readpixels_1x1",
        "warmup_frames": warmup_frames,
        "measure_frames_per_round": measure_frames,
        "rounds_count": len(rounds_structured),
        "rounds": rounds_structured,
        "aggregated": {
            "frame_interval_ms": agg_frame,
            "cpu_submit_ms": agg_cpu,
            "gpu_shader_ms": {
                "status": agg_gpu_status,
                "reason": agg_gpu_reason,
                "valid_sample_count": len(pooled_gpu_total),
                "disjoint_count": total_disjoint,
                "total": summarize_series(pooled_gpu_total) if pooled_gpu_total else None,
                "passes": agg_gpu_passes,
            },
            "draw_calls_per_frame": int(round(statistics.median(pooled_draws))) if pooled_draws else None,
            "ship_width_px": {
                "min": round(min(pooled_ship_w), 1) if pooled_ship_w else None,
                "median": round(statistics.median(pooled_ship_w), 1) if pooled_ship_w else None,
                "max": round(max(pooled_ship_w), 1) if pooled_ship_w else None,
            },
            "ship_height_px": {
                "min": round(min(pooled_ship_h), 1) if pooled_ship_h else None,
                "median": round(statistics.median(pooled_ship_h), 1) if pooled_ship_h else None,
                "max": round(max(pooled_ship_h), 1) if pooled_ship_h else None,
            },
            "offscreen_fbo_resolution": [width, height],
            "scissor_roi_px": agg_scissor,
            "loaded_asset_bytes": loaded_asset_bytes,
            "extra_vram_estimate_bytes": vram_estimate,
        },
    }


# ---------------------------------------------------------------------------
# Hardware rAF Mode Runner (calls window.__EXP_F__.runBenchmark directly)
# ---------------------------------------------------------------------------

def run_pair_renderer_raf(
    page: Any,
    width: int,
    height: int,
    res_label: str,
    scene: str,
    mode: str,
    warmup_frames: int,
    measure_frames: int,
    rounds: int,
    settle_ms: int,
    has_timer_query: bool,
    max_samples: int,
    disk_assets: Dict[str, Any],
) -> Dict[str, Any]:
    """Direct window.__EXP_F__.runBenchmark driver (recommended for hardware GPUs)."""
    raw = page.evaluate(
        """async (opts) => {
            if (!window.__EXP_F__ || typeof window.__EXP_F__.runBenchmark !== 'function') {
                throw new Error('window.__EXP_F__.runBenchmark is not defined');
            }
            if (typeof window.__EXP_F__.setState === 'function') {
                window.__EXP_F__.setState({
                    width: opts.width,
                    height: opts.height,
                    scene: opts.scene,
                    mode: opts.mode,
                    viewLayout: 'single',
                    playing: false,
                });
            }
            if (opts.settleMs > 0) {
                await new Promise((resolve) => setTimeout(resolve, opts.settleMs));
            }
            const bench = await window.__EXP_F__.runBenchmark({
                width: opts.width,
                height: opts.height,
                scene: opts.scene,
                mode: opts.mode,
                warmupFrames: opts.warmupFrames,
                measureFrames: opts.measureFrames,
                rounds: opts.rounds,
                restoreSize: false,
            });
            // Grab one telemetry sample at t=5.0 for ship height & scissor WxH
            const tel = window.__EXP_F__.renderer
                ? window.__EXP_F__.renderer.renderFrame({
                    scene: opts.scene,
                    mode: opts.mode,
                    viewLayout: 'single',
                    timeSec: 5.0,
                    enableGpuTimer: false,
                })
                : null;
            return { bench, tel };
        }""",
        {
            "width": width,
            "height": height,
            "scene": scene,
            "mode": mode,
            "warmupFrames": warmup_frames,
            "measureFrames": measure_frames,
            "rounds": rounds,
            "settleMs": settle_ms,
        },
    )

    bench = raw["bench"]
    tel = raw.get("tel") or {}
    env = bench.get("environment") or {}
    asset_stats = env.get("assetStats") or {}
    vram_estimate = build_vram_breakdown(
        vram_br=env.get("vramBreakdown"),
        width=width,
        height=height,
        mode=mode,
        max_samples=max_samples,
        scene=scene,
    )

    glb_b = int(asset_stats.get("glbFileBytes") or disk_assets["glb_bytes"])
    bg_b = int(
        asset_stats.get("bgFileBytes")
        if asset_stats.get("bgFileBytes") is not None
        else (disk_assets["background_webp_bytes"] if scene.startswith("harbor") else 0)
    )
    loaded_asset_bytes = {
        "glb_bytes": glb_b,
        "background_webp_bytes": bg_b,
        "total_bytes": glb_b + bg_b,
        "total_mib": bytes_to_mib(glb_b + bg_b),
    }

    sw_stats = bench.get("shipWidthPxStats") or {}
    ship_width_px = {
        "min": r_opt(sw_stats.get("min"), 1),
        "median": r_opt(sw_stats.get("median") if is_num(sw_stats.get("median")) else bench.get("shipWidthPx"), 1),
        "max": r_opt(sw_stats.get("max"), 1),
    }
    tel_bbox = tel.get("shipBboxPx") or {}
    ship_h_val = r_opt(tel_bbox.get("height"), 1)
    ship_height_px = {"min": ship_h_val, "median": ship_h_val, "max": ship_h_val}

    sc_stats = bench.get("scissorAreaPxStats") or {}
    tel_sc = tel.get("scissorRectGl") or {}
    scissor_roi_px = {
        "active_for_kuwahara": mode == "f0_on",
        "median_width": r_opt(tel_sc.get("width"), 1),
        "median_height": r_opt(tel_sc.get("height"), 1),
        "median_area_px": r_opt(sc_stats.get("median"), 1),
        "frame_area_px": width * height,
        "median_frame_pct": r_opt(sc_stats.get("pctOfViewport"), 2),
    }

    draw_calls = int(bench["drawCalls"]) if is_num(bench.get("drawCalls")) else None
    rounds_structured: List[Dict[str, Any]] = []
    round_medians: List[float] = []
    round_p95s: List[float] = []
    total_gpu_valid = 0

    for idx, rr in enumerate(bench.get("roundsSummary") or []):
        raf = rr.get("raf") or {}
        cpu = rr.get("cpu") or {}
        gpu = rr.get("gpu") or {}
        med = r_opt(raf.get("median"))
        p95 = r_opt(raf.get("p95"))
        if is_num(med):
            round_medians.append(float(med))
        if is_num(p95):
            round_p95s.append(float(p95))
        g_cnt = int(gpu.get("count") or 0)
        total_gpu_valid += g_cnt

        rounds_structured.append(
            {
                "round": int(rr.get("round") or (idx + 1)),
                "frame_interval_ms": {
                    "count": int(raf.get("count") or 0),
                    "median": med,
                    "p95": p95,
                    "mean": r_opt(raf.get("mean")),
                    "min": r_opt(raf.get("min")),
                    "max": r_opt(raf.get("max")),
                    "equivalent_realtime_fps": fps_from_ms(med),
                },
                "cpu_submit_ms": {
                    "count": int(cpu.get("count") or 0),
                    "median": r_opt(cpu.get("median")),
                    "p95": r_opt(cpu.get("p95")),
                    "mean": r_opt(cpu.get("mean")),
                    "min": r_opt(cpu.get("min")),
                    "max": r_opt(cpu.get("max")),
                },
                "gpu_shader_ms": {
                    "status": "ok" if (has_timer_query and g_cnt > 0) else "unavailable",
                    "reason": f"{g_cnt} valid samples" if g_cnt > 0 else "no completed GPU timer queries",
                    "valid_sample_count": g_cnt,
                    "disjoint_count": 0,
                    "total": {
                        "count": g_cnt,
                        "median": r_opt(gpu.get("median")),
                        "p95": r_opt(gpu.get("p95")),
                        "mean": r_opt(gpu.get("mean")),
                        "min": r_opt(gpu.get("min")),
                        "max": r_opt(gpu.get("max")),
                    }
                    if g_cnt > 0
                    else None,
                },
                "draw_calls_per_frame": draw_calls,
                "ship_width_px": ship_width_px,
                "ship_height_px": ship_height_px,
                "offscreen_fbo_resolution": [width, height],
                "scissor_roi_px": scissor_roi_px,
                "loaded_asset_bytes": loaded_asset_bytes,
                "extra_vram_estimate_bytes": vram_estimate,
            }
        )

    gpu_p = bench.get("gpuPassesMedianMs") or {}
    agg_gpu_passes = {
        "ship_pass_ms": {"median": r_opt(gpu_p.get("ship"))} if is_num(gpu_p.get("ship")) else None,
        "tensor_pass_ms": {"median": r_opt(gpu_p.get("tensor"))} if is_num(gpu_p.get("tensor")) else None,
        "kuwahara_pass_ms": {"median": r_opt(gpu_p.get("kuwahara"))} if is_num(gpu_p.get("kuwahara")) else None,
        "composite_pass_ms": {"median": r_opt(gpu_p.get("composite"))} if is_num(gpu_p.get("composite")) else None,
    }
    gpu_ok = has_timer_query and total_gpu_valid > 0 and is_num(bench.get("gpuMedianMs"))

    return {
        "resolution_label": res_label,
        "resolution": [width, height],
        "scene": scene,
        "mode": mode,
        "timing_method": "renderer_runBenchmark_raf",
        "warmup_frames": warmup_frames,
        "measure_frames_per_round": measure_frames,
        "rounds_count": len(rounds_structured),
        "rounds": rounds_structured,
        "aggregated": {
            "frame_interval_ms": {
                "timing_method": "renderer_runBenchmark_raf",
                "count": measure_frames * len(rounds_structured),
                "median": r_opt(bench.get("medianMs")),
                "p95": r_opt(bench.get("p95Ms")),
                "mean": r_opt(bench.get("meanMs")),
                "min": r_opt(bench.get("minMs")),
                "max": r_opt(bench.get("maxMs")),
                "equivalent_realtime_fps": fps_from_ms(bench.get("medianMs")),
                "per_round_median_ms": [round(v, 3) for v in round_medians],
                "per_round_p95_ms": [round(v, 3) for v in round_p95s],
                "inter_round_median_cv_pct": (
                    round((statistics.stdev(round_medians) / statistics.fmean(round_medians)) * 100.0, 2)
                    if len(round_medians) >= 2 and statistics.fmean(round_medians) > 0
                    else 0.0
                ),
            },
            "cpu_submit_ms": {
                "median": r_opt(bench.get("cpuMedianMs")),
                "p95": r_opt(bench.get("cpuP95Ms")),
                "min": r_opt(bench.get("cpuMinMs")),
                "max": r_opt(bench.get("cpuMaxMs")),
            },
            "gpu_shader_ms": {
                "status": "ok" if gpu_ok else "unavailable",
                "reason": (
                    f"{total_gpu_valid} valid non-disjoint samples"
                    if gpu_ok
                    else "EXT_disjoint_timer_query_webgl2 unsupported or no completed samples"
                ),
                "valid_sample_count": total_gpu_valid,
                "disjoint_count": 0,
                "total": {
                    "count": total_gpu_valid,
                    "median": r_opt(bench.get("gpuMedianMs")),
                    "p95": r_opt(bench.get("gpuP95Ms")),
                    "min": r_opt(bench.get("gpuMinMs")),
                    "max": r_opt(bench.get("gpuMaxMs")),
                }
                if gpu_ok
                else None,
                "passes": agg_gpu_passes,
            },
            "draw_calls_per_frame": draw_calls,
            "ship_width_px": ship_width_px,
            "ship_height_px": ship_height_px,
            "offscreen_fbo_resolution": [width, height],
            "scissor_roi_px": scissor_roi_px,
            "loaded_asset_bytes": loaded_asset_bytes,
            "extra_vram_estimate_bytes": vram_estimate,
        },
    }


# ---------------------------------------------------------------------------
# Markdown Summary Formatter
# ---------------------------------------------------------------------------

def fmt(val: Any, digits: int = 2) -> str:
    if not is_num(val):
        return "N/A"
    return f"{float(val):.{digits}f}"


def format_markdown_report(payload: Dict[str, Any]) -> str:
    env = payload["environment"]
    sys_i = env["system"]
    br_i = env["browser"]
    gl_i = env["webgl2"]
    cfg = payload["benchmark_config"]
    results = payload["results"]

    lines: List[str] = []
    lines.append("# Experiment F — 720p & 1080p WebGL2 Performance Benchmark Report")
    lines.append("")
    lines.append("## 1. Environment & Rendering Backend")
    lines.append(f"- **Timestamp (UTC)**: `{payload['generated_utc']}`")
    lines.append(f"- **Browser**: `{br_i['browser_name']} {br_i['browser_version']}`")
    lines.append(f"- **User-Agent**: `{br_i['user_agent']}`")
    lines.append(
        f"- **Host Device / OS**: `{sys_i['cpu_model']}` "
        f"({sys_i['cpu_cores_logical']} logical / {sys_i['cpu_cores_physical']} physical cores), "
        f"`{sys_i['ram_total_gib']} GiB RAM`, `{sys_i['os_platform']}`"
    )
    lines.append(f"- **WebGL2 Vendor**: `{gl_i['unmasked_vendor']}`")
    lines.append(f"- **WebGL2 Renderer**: `{gl_i['unmasked_renderer']}`")
    lines.append(
        f"- **Rendering Backend**: **`{gl_i['rendering_backend'].upper()}`** "
        f"({gl_i['rendering_backend_reason']})"
    )
    lines.append(
        f"- **WebGL2 Caps**: `EXT_disjoint_timer_query_webgl2={gl_i['hasTimerQuery']}`, "
        f"`MAX_SAMPLES={gl_i['maxSamples']}` (active MSAA={gl_i['msaaSamples']}x), "
        f"`MAX_TEXTURE_SIZE={gl_i['maxTextureSize']}`, `hasAniso={gl_i['hasAniso']}`"
    )
    lines.append(
        f"- **Protocol**: scene=`{cfg['scene']}`, modes run individually (`{', '.join(cfg['modes'])}`), "
        f"`{cfg['rounds']}` independent rounds per mode per resolution, timeline `t ∈ [{cfg['t_start']}, {cfg['t_end']}] s`, "
        f"timing_method=`{cfg['effective_timing_method']}`."
    )
    lines.append(
        f"- **Offline Video FPS vs Live Real-Time Performance**: "
        f"{payload['offline_vs_realtime_separation']['statement']}"
    )
    lines.append("")

    lines.append("## 2. Aggregated 720p & 1080p Results (3 Rounds Combined)")
    lines.append(
        "| Res | Mode | Frames (W+M×R) | Frame P50 (ms) | Frame P95 (ms) | Live FPS | "
        "GPU P50 / P95 (ms) | GPU Passes Ship/Tens/Kuw/Comp (ms) | Draws | "
        "Ship W px (min/med/max) | Ship H med | Offscreen FBO | Scissor ROI (% frame) | "
        "Loaded (MiB) | Extra VRAM (MiB) |"
    )
    lines.append(
        "|---|---|---|---:|---:|---:|---:|---|---:|---|---:|---|---|---:|---:|"
    )

    for entry in results:
        agg = entry["aggregated"]
        fi = agg["frame_interval_ms"]
        gpu = agg["gpu_shader_ms"]
        if gpu["status"] == "ok" and gpu.get("total"):
            gpu_str = f"{fmt(gpu['total'].get('median'))} / {fmt(gpu['total'].get('p95'))}"
            p = gpu.get("passes") or {}
            pass_str = " / ".join(
                [
                    fmt((p.get("ship_pass_ms") or {}).get("median")),
                    fmt((p.get("tensor_pass_ms") or {}).get("median")),
                    fmt((p.get("kuwahara_pass_ms") or {}).get("median")),
                    fmt((p.get("composite_pass_ms") or {}).get("median")),
                ]
            )
        else:
            gpu_str = gpu["status"]
            pass_str = gpu["status"]

        sw = agg["ship_width_px"]
        sh = agg["ship_height_px"]
        ship_w_str = f"{fmt(sw.get('min'), 1)} / {fmt(sw.get('median'), 1)} / {fmt(sw.get('max'), 1)}"
        fbo = agg["offscreen_fbo_resolution"]
        sc = agg["scissor_roi_px"]
        if sc.get("active_for_kuwahara") and is_num(sc.get("median_width")) and is_num(sc.get("median_height")):
            sc_str = f"{sc['median_width']:.0f}×{sc['median_height']:.0f} ({fmt(sc.get('median_frame_pct'), 1)}%)"
        elif sc.get("active_for_kuwahara") and is_num(sc.get("median_frame_pct")):
            sc_str = f"{fmt(sc.get('median_frame_pct'), 1)}%"
        else:
            sc_str = "off (no Kuwahara)"

        loaded_mib = agg["loaded_asset_bytes"].get("total_mib")
        vram_extra_mib = agg["extra_vram_estimate_bytes"].get("extra_offscreen_and_npr_mib")
        plan_str = f"{entry['warmup_frames']}+{entry['measure_frames_per_round']}×{entry['rounds_count']}"

        lines.append(
            f"| {entry['resolution_label']} | `{entry['mode']}` | {plan_str} | "
            f"{fmt(fi.get('median'))} | {fmt(fi.get('p95'))} | "
            f"{fmt(fi.get('equivalent_realtime_fps'), 2)} | {gpu_str} | {pass_str} | "
            f"{agg.get('draw_calls_per_frame', 'N/A')} | {ship_w_str} | {fmt(sh.get('median'), 1)} | "
            f"{fbo[0]}×{fbo[1]} | {sc_str} | {fmt(loaded_mib, 2)} | {fmt(vram_extra_mib, 2)} |"
        )

    lines.append("")
    lines.append("## 3. Per-Round Breakdown (Median / P95 Frame Interval ms & GPU Total Median ms)")
    lines.append("| Res | Mode | Round 1 (P50 / P95 / GPU) | Round 2 (P50 / P95 / GPU) | Round 3 (P50 / P95 / GPU) | Inter-Round CV (%) |")
    lines.append("|---|---|---|---|---|---:|")
    for entry in results:
        cells = []
        for idx in range(3):
            if idx < len(entry["rounds"]):
                rr = entry["rounds"][idx]
                rfi = rr["frame_interval_ms"]
                rg = rr["gpu_shader_ms"].get("total") or {}
                cells.append(f"{fmt(rfi.get('median'))} / {fmt(rfi.get('p95'))} / {fmt(rg.get('median'))}")
            else:
                cells.append("N/A")
        cv = entry["aggregated"]["frame_interval_ms"].get("inter_round_median_cv_pct")
        lines.append(
            f"| {entry['resolution_label']} | `{entry['mode']}` | "
            f"{cells[0]} | {cells[1]} | {cells[2]} | {fmt(cv, 2)}% |"
        )

    lines.append("")
    lines.append("## 4. Loaded Asset Bytes & Extra VRAM Estimate Breakdown")
    lines.append(
        "| Res | Mode | MSAA C+D (MiB) | Resolve FBO (MiB) | Tensor FBO (MiB) | "
        "Kuwahara FBO (MiB) | F3 Brush Tex (MiB) | Mode Delta (MiB) | "
        "Extra Offscreen+NPR (MiB) | Base GLB Geom+Tex (MiB) | Total Est VRAM (MiB) |"
    )
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for entry in results:
        v = entry["aggregated"]["extra_vram_estimate_bytes"]
        lines.append(
            f"| {entry['resolution_label']} | `{entry['mode']}` | "
            f"{fmt(bytes_to_mib(v.get('msaa_total_bytes')), 2)} | "
            f"{fmt(bytes_to_mib(v.get('resolve_fbo_bytes')), 2)} | "
            f"{fmt(bytes_to_mib(v.get('tensor_fbo_bytes_mode_active')), 2)} | "
            f"{fmt(bytes_to_mib(v.get('kuwahara_fbo_bytes_mode_active')), 2)} | "
            f"{fmt(bytes_to_mib(v.get('f3_brush_texture_bytes_mode_active')), 2)} | "
            f"{fmt(v.get('mode_delta_extra_mib'), 2)} | "
            f"{fmt(v.get('extra_offscreen_and_npr_mib'), 2)} | "
            f"{fmt(bytes_to_mib(v.get('base_glb_total_bytes')), 2)} | "
            f"{fmt(v.get('total_estimated_vram_mib'), 2)} |"
        )
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI & Main Entry Point
# ---------------------------------------------------------------------------

def parse_resolutions(spec: str) -> List[Tuple[int, int, str]]:
    out: List[Tuple[int, int, str]] = []
    label_map = {(1280, 720): "720p", (1920, 1080): "1080p", (1344, 756): "756p"}
    for part in spec.split(","):
        part = part.strip().lower()
        if not part:
            continue
        if part == "720p":
            out.append((1280, 720, "720p"))
        elif part == "1080p":
            out.append((1920, 1080, "1080p"))
        elif "x" in part:
            ws, hs = part.split("x", 1)
            w, h = int(ws), int(hs)
            out.append((w, h, label_map.get((w, h), f"{w}x{h}")))
        else:
            raise ValueError(f"Invalid resolution specifier: {part}")
    if not out:
        raise ValueError("At least one resolution must be specified")
    return out


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    default_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    parser = argparse.ArgumentParser(
        description="Run 720p & 1080p 3-round WebGL2 performance benchmarks for Experiment F (exp_f_ship_npr)."
    )
    parser.add_argument("--root", default=default_root, help="Path to exp_f_ship_npr root directory")
    parser.add_argument("--scene", default=DEFAULT_SCENE, help="Benchmark scene (default: harbor_cruise)")
    parser.add_argument(
        "--modes",
        default=",".join(DEFAULT_MODES),
        help="Comma-separated modes to benchmark individually (default: f0_off,f0_on,f1,f3)",
    )
    parser.add_argument(
        "--resolutions",
        default="1280x720,1920x1080",
        help="Comma-separated resolutions (default: 1280x720,1920x1080)",
    )
    parser.add_argument(
        "--warmup",
        type=int,
        default=None,
        help="Warmup frames per mode/resolution (default: auto -> 20 on hardware GPU, 4 on software SwiftShader)",
    )
    parser.add_argument(
        "--frames",
        type=int,
        default=None,
        help="Measured frames per round (default: auto -> 60 on hardware GPU, 8@720p / 6@1080p on software SwiftShader)",
    )
    parser.add_argument(
        "--rounds",
        type=int,
        default=DEFAULT_ROUNDS,
        help="Independent rounds per mode/resolution (default: 3)",
    )
    parser.add_argument(
        "--settle-ms",
        type=int,
        default=DEFAULT_SETTLE_MS,
        help="Settle pause in ms after warmup / between modes (default: 150)",
    )
    parser.add_argument("--t-start", type=float, default=DEFAULT_T_START, help="Timeline start sec (default: 1.0)")
    parser.add_argument("--t-end", type=float, default=DEFAULT_T_END, help="Timeline end sec (default: 9.0)")
    parser.add_argument(
        "--timing-mode",
        choices=["auto", "sync_readpixels", "raf"],
        default="auto",
        help="Timing synchronization mode (default: auto -> sync_readpixels on software, raf on hardware)",
    )
    parser.add_argument(
        "--out",
        default=None,
        help="Output JSON path (default: <root>/logs/benchmark_720p_1080p.json)",
    )
    parser.add_argument(
        "--timeout-ms",
        type=int,
        default=300000,
        help="Playwright wait/evaluation timeout in ms (default: 300000)",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    root_dir = os.path.abspath(args.root)
    out_path = os.path.abspath(args.out) if args.out else os.path.join(root_dir, "logs", "benchmark_720p_1080p.json")
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    resolutions = parse_resolutions(args.resolutions)

    if not os.path.isfile(os.path.join(root_dir, "index.html")):
        print(f"[ERROR] index.html not found under {root_dir}", file=sys.stderr)
        return 1

    if out_path != "/dev/null":
        os.makedirs(os.path.dirname(out_path), exist_ok=True)

    system_info = collect_system_info()
    disk_assets = measure_disk_assets(root_dir)
    console_errors: List[str] = []
    page_errors: List[str] = []
    t_wall_start = time.perf_counter()

    with LocalStaticServer(root_dir) as base_url:
        init_w, init_h, _ = resolutions[0]
        target_url = f"{base_url}/index.html?headless=1&w={init_w}&h={init_h}"
        print(f"[bench] Serving {root_dir} at {base_url}", flush=True)
        print(f"[bench] Launching Playwright Chromium -> {target_url}", flush=True)

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=CHROMIUM_LAUNCH_ARGS)
            browser_version = browser.version
            context = browser.new_context(
                viewport={"width": init_w, "height": init_h},
                device_scale_factor=1,
            )
            page = context.new_page()
            page.set_default_timeout(args.timeout_ms)

            page.on(
                "console",
                lambda msg: console_errors.append(f"[{msg.type}] {msg.text}")
                if msg.type == "error"
                else None,
            )
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            try:
                page.goto(target_url, wait_until="domcontentloaded", timeout=args.timeout_ms)
                page.wait_for_function("() => window.__EXP_F_READY__ === true", timeout=args.timeout_ms)

                browser_env = collect_browser_and_webgl_info(page, browser_version)
                gl_info = browser_env["webgl2"]
                is_sw = gl_info["rendering_backend"] == "software"
                has_timer_query = bool(gl_info["hasTimerQuery"])
                max_samples = int(gl_info.get("maxSamples") or 4)

                effective_timing = (
                    ("sync_readpixels" if is_sw else "raf")
                    if args.timing_mode == "auto"
                    else args.timing_mode
                )

                print(
                    f"[bench] Ready | Chromium {browser_version} | "
                    f"Backend={gl_info['rendering_backend'].upper()} ({gl_info['unmasked_renderer']}) | "
                    f"TimerQuery={has_timer_query} | MaxSamples={max_samples} | "
                    f"TimingMethod={effective_timing}",
                    flush=True,
                )

                results: List[Dict[str, Any]] = []
                total_pairs = len(resolutions) * len(modes)
                pair_idx = 0

                for width, height, res_label in resolutions:
                    page.set_viewport_size({"width": width, "height": height})
                    eff_warmup = (
                        args.warmup
                        if args.warmup is not None
                        else (DEFAULT_SW_WARMUP if is_sw else DEFAULT_HW_WARMUP)
                    )
                    if args.frames is not None:
                        eff_frames = args.frames
                    elif is_sw:
                        eff_frames = DEFAULT_SW_FRAMES_1080P if (width * height >= 1920 * 1080) else DEFAULT_SW_FRAMES_720P
                    else:
                        eff_frames = DEFAULT_HW_FRAMES

                    for mode in modes:
                        pair_idx += 1
                        t_pair = time.perf_counter()
                        print(
                            f"[bench] ({pair_idx}/{total_pairs}) {res_label} ({width}x{height}) "
                            f"scene={args.scene} mode={mode} "
                            f"(warmup={eff_warmup}, frames={eff_frames} x {args.rounds} rounds, "
                            f"method={effective_timing})...",
                            flush=True,
                        )

                        if effective_timing == "sync_readpixels":
                            entry = run_pair_sync_readpixels(
                                page=page,
                                width=width,
                                height=height,
                                res_label=res_label,
                                scene=args.scene,
                                mode=mode,
                                warmup_frames=eff_warmup,
                                measure_frames=eff_frames,
                                rounds=args.rounds,
                                settle_ms=args.settle_ms,
                                t_start=args.t_start,
                                t_end=args.t_end,
                                has_timer_query=has_timer_query,
                                max_samples=max_samples,
                                disk_assets=disk_assets,
                            )
                        else:
                            entry = run_pair_renderer_raf(
                                page=page,
                                width=width,
                                height=height,
                                res_label=res_label,
                                scene=args.scene,
                                mode=mode,
                                warmup_frames=eff_warmup,
                                measure_frames=eff_frames,
                                rounds=args.rounds,
                                settle_ms=args.settle_ms,
                                has_timer_query=has_timer_query,
                                max_samples=max_samples,
                                disk_assets=disk_assets,
                            )

                        results.append(entry)

                        agg = entry["aggregated"]
                        fi = agg["frame_interval_ms"]
                        gpu = agg["gpu_shader_ms"]
                        if gpu["status"] == "ok" and gpu.get("total"):
                            p_med = gpu.get("passes") or {}
                            pass_bits = [
                                f"ship={fmt((p_med.get('ship_pass_ms') or {}).get('median'), 1)}",
                                f"comp={fmt((p_med.get('composite_pass_ms') or {}).get('median'), 1)}",
                            ]
                            if p_med.get("tensor_pass_ms"):
                                pass_bits.insert(1, f"tens={fmt(p_med['tensor_pass_ms'].get('median'), 1)}")
                            if p_med.get("kuwahara_pass_ms"):
                                pass_bits.insert(2, f"kuw={fmt(p_med['kuwahara_pass_ms'].get('median'), 1)}")
                            gpu_txt = f"gpu_p50={gpu['total']['median']}ms ({', '.join(pass_bits)})"
                        else:
                            gpu_txt = f"gpu={gpu['status']}"

                        dt_pair = time.perf_counter() - t_pair
                        print(
                            f"        -> {dt_pair:.1f}s | median={fi.get('median')}ms, "
                            f"p95={fi.get('p95')}ms, live_fps={fi.get('equivalent_realtime_fps')}, "
                            f"{gpu_txt}, draws={agg.get('draw_calls_per_frame')}, "
                            f"ship_w_med={agg['ship_width_px'].get('median')}px",
                            flush=True,
                        )
            finally:
                context.close()
                browser.close()

    wall_elapsed = round(time.perf_counter() - t_wall_start, 2)
    backend_str = browser_env["webgl2"]["rendering_backend"]

    payload: Dict[str, Any] = {
        "schema_version": "1.1",
        "experiment": "exp_f_ship_npr",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "wall_clock_seconds": wall_elapsed,
        "offline_vs_realtime_separation": {
            "offline_video_fps": 30.0,
            "offline_capture_note": (
                "Reference MP4 comparison videos (scripts/run_capture_and_qa.py) are captured offline "
                "frame-by-frame at fixed deterministic dt = 1/30 s (30 fps container playback rate) and "
                "must NOT be conflated with live interactive rendering throughput."
            ),
            "realtime_benchmark_note": (
                "Benchmark metrics below measure real-time live WebGL2 frame execution latency "
                "(frame_interval_ms median/P95 and equivalent_realtime_fps = 1000 / median_ms) on the active "
                f"{backend_str} rendering backend using timing method '{effective_timing}'."
            ),
            "statement": (
                "Offline captured reference MP4s use fixed deterministic 30.0 fps; live frame timings "
                f"below reflect real-time {backend_str.upper()} WebGL2 performance ({effective_timing}) "
                "and are reported separately."
            ),
        },
        "environment": {
            "system": system_info,
            "browser": {
                "browser_name": browser_env["browser_name"],
                "browser_version": browser_env["browser_version"],
                "user_agent": browser_env["user_agent"],
                "hardware_concurrency_js": browser_env["hardware_concurrency_js"],
                "device_pixel_ratio": browser_env["device_pixel_ratio"],
                "chromium_launch_args": browser_env["chromium_launch_args"],
            },
            "webgl2": browser_env["webgl2"],
            "asset_stats": browser_env["asset_stats"],
            "disk_assets_verified": disk_assets,
        },
        "benchmark_config": {
            "scene": args.scene,
            "resolutions": [[w, h, lbl] for w, h, lbl in resolutions],
            "modes": modes,
            "warmup_arg": args.warmup if args.warmup is not None else "auto",
            "frames_arg": args.frames if args.frames is not None else "auto",
            "rounds": args.rounds,
            "settle_ms": args.settle_ms,
            "t_start": args.t_start,
            "t_end": args.t_end,
            "timing_mode_arg": args.timing_mode,
            "effective_timing_method": effective_timing,
        },
        "results": results,
        "runtime_diagnostics": {
            "console_errors": console_errors,
            "page_errors": page_errors,
        },
    }

    if out_path != "/dev/null":
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        print(f"\n[bench] Saved structured benchmark report -> {out_path} ({wall_elapsed:.1f}s)\n", flush=True)
    else:
        print(f"\n[bench] Dry run completed ({wall_elapsed:.1f}s, output discarded to /dev/null)\n", flush=True)

    print(format_markdown_report(payload), flush=True)

    if page_errors:
        print(f"[WARN] {len(page_errors)} uncaught page error(s) observed during benchmark.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
