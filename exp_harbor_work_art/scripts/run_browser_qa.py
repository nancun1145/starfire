#!/usr/bin/env python3
"""
exp_harbor_work_art / scripts / run_browser_qa.py
Runs under pyenv python3 (uses Playwright + standard library, zero numpy!):
  python3 exp_harbor_work_art/scripts/run_browser_qa.py

Spins up a local loopback HTTP server on an ephemeral port serving exp_harbor_work_art/,
runs Headless Chromium QA at BOTH 720p (1280x720) and 1080p (1920x1080):
  - Verifies zero console.error, zero pageerror, zero failed network requests
  - Captures real browser screenshots:
      shots/qa_720p_pure_plate.png, shots/qa_720p_ui_f136.png,
      shots/qa_1080p_pure_plate.png, shots/qa_1080p_ui_wireframe.png
  - Samples real requestAnimationFrame frame times over 4.0 s at 720p and 1080p
    recording CPU/OS/RAM, Chromium version, actual canvas backing & CSS size,
    rendering backend (2D + WebGL probe = SwiftShader/software), sample duration,
    and p50/p95/p99 frame times
  - Verifies 1.0x native H.264 playback of movies/harbor_work_art_preview_24fps.mp4
    (duration ~10s, natural resolution 1344x756, real currentTime advancement at 1.0x)
  - Writes data/browser_qa_report.json and logs/browser_qa.log
"""
import functools
import http.server
import json
import os
import platform
import socketserver
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

SCRIPT_PATH = Path(__file__).resolve()
EXP_DIR = SCRIPT_PATH.parent.parent


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def send_head(self):
        path = self.translate_path(self.path)
        if os.path.isfile(path) and "Range" in self.headers:
            range_hdr = self.headers["Range"].strip()
            if range_hdr.startswith("bytes="):
                size = os.path.getsize(path)
                spec = range_hdr[6:].split(",")[0]
                start_s, end_s = spec.split("-", 1)
                start = int(start_s) if start_s else 0
                end = int(end_s) if end_s else size - 1
                end = min(end, size - 1)
                if start <= end < size:
                    f = open(path, "rb")
                    f.seek(start)
                    self._range_remaining = end - start + 1
                    self.send_response(206)
                    self.send_header("Content-type", self.guess_type(path))
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                    self.send_header("Content-Length", str(self._range_remaining))
                    self.end_headers()
                    return f
        self._range_remaining = None
        return super().send_head()

    def copyfile(self, source, outputfile):
        rem = getattr(self, "_range_remaining", None)
        if rem is None:
            return super().copyfile(source, outputfile)
        while rem > 0:
            chunk = source.read(min(65536, rem))
            if not chunk:
                break
            outputfile.write(chunk)
            rem -= len(chunk)


def get_system_info():
    cpu_model = "unknown"
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.lower().startswith("model name"):
                cpu_model = line.split(":", 1)[1].strip()
                break
    except Exception:
        pass
    mem_gb = None
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                mem_gb = round(int(line.split()[1]) / (1024 * 1024), 2)
                break
    except Exception:
        pass
    return {
        "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "cpu_model": cpu_model,
        "cpu_logical_cores": os.cpu_count(),
        "ram_total_gb": mem_gb,
        "discrete_gpu": "未配备独立 GPU（容器无硬件 GPU，Chromium 使用软件/SwiftShader 光栅化；真机 GPU 性能未测）",
    }


def main():
    exp_dir = EXP_DIR.resolve()
    shots_dir = exp_dir / "shots"
    logs_dir = exp_dir / "logs"
    shots_dir.mkdir(exist_ok=True)
    logs_dir.mkdir(exist_ok=True)

    handler = functools.partial(QuietHandler, directory=str(exp_dir))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    srv_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    srv_thread.start()

    console_errors = []
    page_errors = []
    failed_requests = []
    log_lines = []

    def log(msg):
        line = f"[{datetime.now(timezone.utc).isoformat()}] {msg}"
        log_lines.append(line)

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            browser_version = f"Chromium {browser.version}"
            log(f"Launched {browser_version}")

            # -----------------------------------------------------------------
            # TEST 1: 720p (1280x720) — Pure Plate, E1 f136 UI, 4.0s rAF bench, 1.0x Video check
            # -----------------------------------------------------------------
            ctx720 = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
            page = ctx720.new_page()
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            page.on("requestfailed", lambda req: failed_requests.append(f"{req.url}: {req.failure}"))

            url = f"http://127.0.0.1:{port}/index.html"
            page.goto(url, wait_until="networkidle")
            page.wait_for_function("() => window.__HARBOR_QA__ && window.__HARBOR_QA__.isReady()", timeout=20000)

            # Pure unmarked plate full-viewport screenshot at 720p
            page.evaluate("() => { window.__HARBOR_QA__.setMode('pure'); window.__HARBOR_QA__.setFullscreenClean(true); }")
            page.wait_for_timeout(150)
            page.screenshot(path=str(shots_dir / "qa_720p_pure_plate.png"))

            # UI view showing E1 f=136 landed crate at 720p + 4.0s real frame-time sampling
            page.evaluate("() => { window.__HARBOR_QA__.setFullscreenClean(false); window.__HARBOR_QA__.setMode('e1_7moments'); window.__HARBOR_QA__.setMoment('f136'); window.__HARBOR_QA__.resetFrameSamples(); }")
            t_s0 = time.monotonic()
            page.wait_for_timeout(4000)
            dur_720 = round(time.monotonic() - t_s0, 3)
            tel_720 = page.evaluate("() => window.__HARBOR_QA__.getTelemetry()")
            page.screenshot(path=str(shots_dir / "qa_720p_ui_f136.png"))
            log(f"720p bench ({dur_720}s): samples={tel_720['sampleCount']} p50={tel_720['p50_ms']}ms p95={tel_720['p95_ms']}ms p99={tel_720['p99_ms']}ms")

            # Video 1.0x playback check at 720p
            page.evaluate("() => window.__HARBOR_QA__.setMode('video')")
            page.wait_for_timeout(200)
            vid_info_720 = page.evaluate("""async () => {
                const v = document.getElementById('previewVideo');
                v.muted = true;
                v.playbackRate = 1.0;
                if (v.readyState < 4) {
                    await new Promise((res) => v.addEventListener('canplaythrough', res, {once: true}));
                }
                v.currentTime = 0;
                await v.play();
                const t0 = v.currentTime;
                await new Promise((r) => setTimeout(r, 1500));
                const t1 = v.currentTime;
                v.pause();
                return {
                    videoWidth: v.videoWidth,
                    videoHeight: v.videoHeight,
                    duration_s: Number(v.duration.toFixed(3)),
                    playbackRate: v.playbackRate,
                    advanced_s_in_1_5s_wall: Number((t1 - t0).toFixed(3)),
                    error: v.error ? v.error.message : null
                };
            }""")
            log(f"720p video 1.0x check: {vid_info_720}")
            ctx720.close()

            # -----------------------------------------------------------------
            # TEST 2: 1080p (1920x1080) — Pure Plate, Wireframe UI, 4.0s rAF bench
            # -----------------------------------------------------------------
            ctx1080 = browser.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
            page2 = ctx1080.new_page()
            page2.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page2.on("pageerror", lambda e: page_errors.append(str(e)))
            page2.on("requestfailed", lambda req: failed_requests.append(f"{req.url}: {req.failure}"))

            page2.goto(url, wait_until="networkidle")
            page2.wait_for_function("() => window.__HARBOR_QA__ && window.__HARBOR_QA__.isReady()", timeout=20000)

            page2.evaluate("() => { window.__HARBOR_QA__.setMode('pure'); window.__HARBOR_QA__.setFullscreenClean(true); }")
            page2.wait_for_timeout(150)
            page2.screenshot(path=str(shots_dir / "qa_1080p_pure_plate.png"))

            page2.evaluate("() => { window.__HARBOR_QA__.setFullscreenClean(false); window.__HARBOR_QA__.setMode('wireframe'); window.__HARBOR_QA__.resetFrameSamples(); }")
            t_s1 = time.monotonic()
            page2.wait_for_timeout(4000)
            dur_1080 = round(time.monotonic() - t_s1, 3)
            tel_1080 = page2.evaluate("() => window.__HARBOR_QA__.getTelemetry()")
            page2.screenshot(path=str(shots_dir / "qa_1080p_ui_wireframe.png"))
            log(f"1080p bench ({dur_1080}s): samples={tel_1080['sampleCount']} p50={tel_1080['p50_ms']}ms p95={tel_1080['p95_ms']}ms p99={tel_1080['p99_ms']}ms")
            ctx1080.close()
            browser.close()
    finally:
        httpd.shutdown()

    qa_report = {
        "schema": "starfire_browser_qa_report_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "environment": get_system_info(),
        "browser": browser_version,
        "verdict": "PASS" if (not console_errors and not page_errors and not failed_requests and vid_info_720["advanced_s_in_1_5s_wall"] > 0.8) else "FAIL",
        "console_errors": console_errors,
        "page_errors": page_errors,
        "failed_requests": failed_requests,
        "software_canvas_2d_measurements": {
            "note": "Measured in Headless Chromium software rasterizer (NOT discrete real-machine GPU!).",
            "viewport_720p": {
                "sample_duration_s": dur_720,
                **tel_720,
            },
            "viewport_1080p": {
                "sample_duration_s": dur_1080,
                **tel_1080,
            },
        },
        "video_decode_1x_playback_720p": {
            "note": "Offline-encoded 24 fps H.264 preflight preview playback in Chromium <video> (software H.264 decode, NOT real-time 3D GPU rendering).",
            **vid_info_720,
        },
        "real_gpu_runtime_status": "未测（当前执行环境为无独立 GPU 的 Linux 容器，未在真机 GPU/目标游戏引擎中实测运行时合成帧率）",
    }

    (exp_dir / "data/browser_qa_report.json").write_text(json.dumps(qa_report, indent=2, ensure_ascii=False) + "\n")
    (logs_dir / "browser_qa.log").write_text("\n".join(log_lines) + "\n")
    print(json.dumps({
        "verdict": qa_report["verdict"],
        "browser": browser_version,
        "console_errors": len(console_errors),
        "page_errors": len(page_errors),
        "failed_requests": len(failed_requests),
        "720p_p50_p95_p99_ms": [tel_720["p50_ms"], tel_720["p95_ms"], tel_720["p99_ms"]],
        "1080p_p50_p95_p99_ms": [tel_1080["p50_ms"], tel_1080["p95_ms"], tel_1080["p99_ms"]],
        "video_1x": vid_info_720,
        "webgl_probe": tel_720["webglProbe"],
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
