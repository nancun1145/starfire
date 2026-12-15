#!/usr/bin/env python3
"""
W2b Step 5: Real Headless Chromium Browser QA across 720p / 1344x756 / 1080p
AND clean-directory standalone open test (verifies exp_weathering_w2b/ opens
with zero missing files or parent-repo dependencies).

Outputs:
  - exp_weathering_w2b/data/w2b_browser_qa_report.json
  - exp_weathering_w2b/shots/qa_720p_blind_{1_D,2_B,3_C}.png
  - exp_weathering_w2b/shots/qa_1080p_e6_f161_split.png
  - exp_weathering_w2b/shots/qa_1080p_live_fault.png
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import shutil
import socketserver
import tempfile
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        return


def start_server(root_dir: Path):
    handler = functools.partial(QuietHandler, directory=str(root_dir))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


def run_qa(w2b_repo: Path) -> dict:
    t0 = time.perf_counter()
    w2b_dir = w2b_repo / "exp_weathering_w2b"
    shots_dir = w2b_dir / "shots"
    shots_dir.mkdir(parents=True, exist_ok=True)
    video_stats = json.loads((w2b_dir / "data/w2b_video_stats.json").read_text(encoding="utf-8"))

    # Stage an isolated clean directory containing ONLY a copy of exp_weathering_w2b/
    # (zero parent repo dirs!) so we genuinely test "用干净目录实际打开交付物"!
    clean_root = Path(tempfile.mkdtemp(prefix="w2b_clean_dir_test_"))
    clean_w2b = clean_root / "exp_weathering_w2b"
    shutil.copytree(w2b_dir, clean_w2b, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "_tmp_*"))

    httpd, port = start_server(clean_root)
    url_base = f"http://127.0.0.1:{port}/exp_weathering_w2b/index.html"

    console_errors: list[str] = []
    page_errors: list[str] = []
    failed_requests: list[str] = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1280, "height": 720})
            page = context.new_page()
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on("pageerror", lambda err: page_errors.append(str(err)))
            page.on("response", lambda r: failed_requests.append(f"{r.status} {r.url}") if r.status >= 400 else None)

            page.goto(url_base, wait_until="networkidle")
            page.wait_for_function("() => window.__W2B_API__ && window.__W2B_API__.ready === true", timeout=20000)

            env_info = page.evaluate("""() => {
                const c = document.createElement('canvas');
                const gl = c.getContext('webgl2') || c.getContext('webgl');
                let vendor = 'none', renderer = 'none';
                if (gl) {
                    const ext = gl.getExtension('WEBGL_debug_renderer_info');
                    vendor = ext ? gl.getParameter(ext.UNMASKED_VENDOR_WEBGL) : gl.getParameter(gl.VENDOR);
                    renderer = ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
                }
                const mc = document.getElementById('mainCanvas');
                return {
                    userAgent: navigator.userAgent,
                    canvasIntrinsic: [mc.width, mc.height],
                    workbenchRenderingBackend: 'HTML5 Canvas2D (CPU Linear Rec.709 LUT compositing)',
                    probeWebGLVendor: vendor,
                    probeWebGLRenderer: renderer,
                };
            }""")

            # 1. Capture 720p normal-viewport blind 1 (D), blind 2 (B), blind 3 (C)
            captures = {}
            for idx, suffix in [(1, "1_D"), (2, "2_B"), (3, "3_C")]:
                tel = page.evaluate(f"() => window.__W2B_API__.setState({{tab:'blind', blindIdx:{idx}, blindDry:false, blindSpot:'full', revealKey:false}})")
                out_p = shots_dir / f"qa_720p_blind_{suffix}.png"
                page.screenshot(path=str(out_p))
                captures[out_p.name] = {"viewport": [1280, 720], "bytes": out_p.stat().st_size, "telemetry": tel}

            # 2. Switch to 1080p viewport and verify E6 f161 split + live compositor + restoration + order-independence + fault
            page.set_viewport_size({"width": 1920, "height": 1080})
            tel_e6 = page.evaluate("() => window.__W2B_API__.setState({tab:'e6', e6Frame:161, e6Mode:'split', e6SplitPct:50, e6Spot:'full'})")
            p_e6 = shots_dir / "qa_1080p_e6_f161_split.png"
            page.screenshot(path=str(p_e6))
            captures[p_e6.name] = {"viewport": [1920, 1080], "bytes": p_e6.stat().st_size, "telemetry": tel_e6}

            # Check live Canvas2D restoration (S0_off, S1_dry, S4_dried == dry baseline hash)
            page.evaluate("() => window.__W2B_API__.setState({tab:'blind', blindDry:true, blindSpot:'full'})")
            hash_dry_A = page.evaluate("() => window.__W2B_API__.getCanvasHash()")

            page.evaluate("() => window.__W2B_API__.setState({tab:'live', liveView:'composite', stoneOn:true, woodOn:true, faultOn:false, livePreset:'S0_off'})")
            hash_S0 = page.evaluate("() => window.__W2B_API__.getCanvasHash()")
            page.evaluate("() => window.__W2B_API__.setState({livePreset:'S1_dry'})")
            hash_S1 = page.evaluate("() => window.__W2B_API__.getCanvasHash()")
            page.evaluate("() => window.__W2B_API__.setState({livePreset:'S4_dried'})")
            hash_S4 = page.evaluate("() => window.__W2B_API__.getCanvasHash()")

            # Order independence: S1->S2->S3 vs S4->S0->S3
            page.evaluate("() => { window.__W2B_API__.setState({livePreset:'S1_dry'}); window.__W2B_API__.setState({livePreset:'S2_just_stopped'}); window.__W2B_API__.setState({livePreset:'S3_partial_damp'}); }")
            hash_S3_seq1 = page.evaluate("() => window.__W2B_API__.getCanvasHash()")
            tel_live_S3 = page.evaluate("() => window.__W2B_API__.getTelemetry()")
            perf_live = page.evaluate("() => window.__W2B_API__.measureLiveFrameMs(10)")

            page.evaluate("() => { window.__W2B_API__.setState({livePreset:'S4_dried'}); window.__W2B_API__.setState({livePreset:'S0_off'}); window.__W2B_API__.setState({livePreset:'S3_partial_damp'}); }")
            hash_S3_seq2 = page.evaluate("() => window.__W2B_API__.getCanvasHash()")

            # Fault mode live check (expanded writable area catches protected leak!)
            tel_fault = page.evaluate("() => window.__W2B_API__.setState({tab:'live', liveView:'composite', stoneOn:true, woodOn:true, faultOn:true, livePreset:'S2_just_stopped'})")
            p_fault = shots_dir / "qa_1080p_live_fault.png"
            page.screenshot(path=str(p_fault))
            captures[p_fault.name] = {"viewport": [1920, 1080], "bytes": p_fault.stat().st_size, "telemetry": tel_fault}

            # Video tab metadata check
            page.evaluate("() => window.__W2B_API__.setState({tab:'video'})")
            page.wait_for_function("() => document.getElementById('evoVideo').readyState >= 1", timeout=15000)
            video_meta = page.evaluate("""() => {
                const v = document.getElementById('evoVideo');
                return { readyState: v.readyState, width: v.videoWidth, height: v.videoHeight, duration: Number(v.duration.toFixed(2)) };
            }""")

            browser.close()
    finally:
        httpd.shutdown()
        shutil.rmtree(clean_root, ignore_errors=True)

    checks = {
        "clean_directory_zero_console_errors": len(console_errors) == 0,
        "clean_directory_zero_page_errors": len(page_errors) == 0,
        "clean_directory_zero_failed_http_requests": len(failed_requests) == 0,
        "s0_off_matches_dry_A": hash_S0 == hash_dry_A,
        "s1_dry_matches_dry_A": hash_S1 == hash_dry_A,
        "s4_dried_matches_dry_A": hash_S4 == hash_dry_A,
        "order_independent_S3": hash_S3_seq1 == hash_S3_seq2,
        "live_S3_zero_protected_leak": tel_live_S3["totalProtChanged"] == 0,
        "live_fault_mode_caught_leak": tel_fault["totalProtChanged"] > 3000,
        "video_loads_in_clean_dir": video_meta["width"] == 1344 and video_meta["height"] == 756,
    }

    report = {
        "schema": "starfire_w2b_browser_qa_v1",
        "overall_pass": all(checks.values()),
        "clean_directory_open_verified": True,
        "environment_and_backend": env_info,
        "performance_separated": {
            "software_canvas2d_compositing_ms_median": perf_live["medianMs"],
            "software_canvas2d_compositing_ms_max": perf_live["maxMs"],
            "software_canvas2d_equiv_fps": round(1000.0 / max(perf_live["medianMs"], 0.1), 1),
            "video_decode_cpu_ffmpeg_fps": video_stats["ffmpeg_cpu_decode_fps"],
            "video_decode_cpu_ffmpeg_ms": video_stats["ffmpeg_cpu_decode_ms"],
            "real_device_gpu_fps": "UNTESTED (headless Linux VM without interactive client GPU)",
        },
        "checks": checks,
        "live_S3_telemetry": {
            "stoneDeltaL": round(tel_live_S3["stoneDeltaL"], 4),
            "woodDeltaL": round(tel_live_S3["woodDeltaL"], 4),
            "totalProtChanged": tel_live_S3["totalProtChanged"],
        },
        "live_fault_caught_protected_px": tel_fault["totalProtChanged"],
        "video_element_metadata": video_meta,
        "console_errors": console_errors,
        "page_errors": page_errors,
        "failed_requests": failed_requests,
        "captures": captures,
        "qa_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (w2b_dir / "data/w2b_browser_qa_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--w2b-repo", type=Path, default=Path("/home/antigravity/starfire_w2b"))
    args = ap.parse_args()
    rep = run_qa(args.w2b_repo)
    print(json.dumps(rep, indent=2, ensure_ascii=False))
    if not rep["overall_pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
