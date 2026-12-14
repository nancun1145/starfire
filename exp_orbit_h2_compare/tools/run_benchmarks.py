#!/usr/bin/env python3
"""
Starfire 06 H2 Compare — Same-Machine Serial Warmup & Repeated Performance Benchmarks.

Strictly serial execution (1 browser instance, 1 measurement at a time) with explicit
1x1 gl.readPixels synchronous barrier so SwiftShader CPU software render times are honest.
Reports: actual canvas pixels (720p & 1080p), P50/P95/mean/min/max frame ms across 2 repeats,
draw calls, triangle counts, camera-switch planet-cache spike, candidate hot-swap latency,
resource footprint, and zero-leak dispose() verification.
"""

import argparse
import json
import os
import platform
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

COMPARE_ROOT = Path(__file__).resolve().parents[1]
OUT_PATH = COMPARE_ROOT / "deliverables" / "benchmark_report.json"


def wait_server(url, timeout=15.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(0.15)
    raise RuntimeError(f"Server failed to bind at {url}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8128)
    ap.add_argument("--h2a-dir", default="")
    ap.add_argument("--h2b-dir", default="")
    args = ap.parse_args()

    cmd = [sys.executable, str(COMPARE_ROOT / "web" / "serve.py"), "--port", str(args.port)]
    if args.h2a_dir:
        cmd += ["--h2a-dir", args.h2a_dir]
    if args.h2b_dir:
        cmd += ["--h2b-dir", args.h2b_dir]
    srv = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    base_host = f"http://127.0.0.1:{args.port}"

    out = {
        "methodology": "Same-machine strictly serial warmup (3 frames) + 2 repeated synced runs per configuration (1x1 gl.readPixels barrier).",
        "environment": {
            "os": platform.platform(),
            "cpu_arch": platform.machine(),
            "cpu_count": os.cpu_count(),
            "python": platform.python_version(),
            "hardware_gpu_tested": False,
            "render_backend_class": "software_webgl2_swiftshader_only",
        },
        "h1_baseline": {},
        "h2_compare": {},
        "camera_switch_peaks": {},
        "candidate_swap_latency": {},
        "resource_and_unload": {},
        "hardware_gpu_telemetry": "UNTESTED (cloud VM has no physical GPU)",
    }

    try:
        wait_server(f"{base_host}/exp_orbit_h2_compare/web/index.html")
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist", "--no-sandbox"],
            )

            # 1. Serial H1 baseline benchmark (720p & 1080p, 10 frames x 2 repeats)
            print("[Bench 1] Serial H1 baseline benchmark (720p & 1080p)...", flush=True)
            p1 = browser.new_page(viewport={"width": 1280, "height": 720})
            p1.goto(f"{base_host}/exp_orbit_station_h1/index.html", wait_until="domcontentloaded")
            p1.wait_for_function("window.__h1Lab && window.__h1Lab.isReady()", timeout=45000)
            p1.evaluate("() => window.__h1Lab.setState({ hudHidden: true, playing: false, viewMode: 'camA', relightMode: 'default', cargoMode: 'empty' })")
            for res_lbl, rw, rh, nf in (("720p", 1280, 720, 10), ("1080p", 1920, 1080, 8)):
                p1.set_viewport_size({"width": rw, "height": rh})
                p1.evaluate("({w,h}) => window.__h1Lab.setResolution(w,h)", {"w": rw, "h": rh})
                r1 = p1.evaluate("(n) => window.__h1Lab.measurePerf(n)", nf)
                r2 = p1.evaluate("(n) => window.__h1Lab.measurePerf(n)", nf)
                out["h1_baseline"][res_lbl] = {"repeat_1": r1, "repeat_2": r2}
                print(f"  H1 {res_lbl}: R1 P50={r1['p50Ms']}ms / R2 P50={r2['p50Ms']}ms (P95={r2['p95Ms']}ms)", flush=True)
            out["h1_baseline"]["unmount"] = p1.evaluate("() => window.__h1Lab.unmountAndVerifyCleanup()")
            p1.close()

            # 2. Serial H2 Compare benchmarks
            print("[Bench 2] Serial H2 Compare benchmarks (720p & 1080p)...", flush=True)
            p2 = browser.new_page(viewport={"width": 1280, "height": 720})
            p2.goto(f"{base_host}/exp_orbit_h2_compare/web/index.html?headless=1&w=1280&h=720", wait_until="domcontentloaded")
            p2.wait_for_function("window.__h2Compare && window.__h2Compare.ready === true", timeout=60000)
            out["environment"].update(p2.evaluate("() => window.__h2Compare.getTelemetryEnv()"))
            out["resource_and_unload"]["init_timing_ms"] = p2.evaluate("() => window.__h2Compare.initTimingMs")
            out["resource_and_unload"]["loaded_resources"] = p2.evaluate("() => window.__h2Compare.getResourceStats()")
            avail = p2.evaluate("() => window.__h2Compare.availability")

            configs_720 = [
                ("P_f3_lod0",          {"cowlCandidate": "P", "shaderMode": "f3", "ringMode": "full", "cargoInstalled": False}),
                ("P_f1_lod0",          {"cowlCandidate": "P", "shaderMode": "f1", "ringMode": "full", "cargoInstalled": False}),
                ("P_neutral_lod0",     {"cowlCandidate": "P", "shaderMode": "neutral", "ringMode": "full", "cargoInstalled": False}),
                ("P_f3_lod1",          {"cowlCandidate": "P", "shaderMode": "f3", "ringMode": "lod1", "cargoInstalled": False}),
                ("P_f3_lod0_cargoPod", {"cowlCandidate": "P", "shaderMode": "f3", "ringMode": "full", "cargoInstalled": True}),
            ]
            if avail.get("R_manual"):
                configs_720.append(("R_manual_f3_lod0", {"cowlCandidate": "R_manual", "shaderMode": "f3", "ringMode": "full", "cargoInstalled": False}))
            if avail.get("R_transfer"):
                configs_720.append(("R_transfer_f3_lod0", {"cowlCandidate": "R_transfer", "shaderMode": "f3", "ringMode": "full", "cargoInstalled": False}))
            if avail.get("G_cleaned"):
                configs_720.append(("G_cleaned_f3_lod0", {"cowlCandidate": "G_cleaned", "shaderMode": "f3", "ringMode": "full", "cargoInstalled": False}))

            out["h2_compare"]["720p"] = {}
            for cname, cpatch in configs_720:
                p2.evaluate("() => window.__h2Compare.resetBaseline()")
                p2.evaluate("(p) => window.__h2Compare.setState(p)", cpatch)
                r1 = p2.evaluate("() => window.__h2Compare.benchmarkSync(12, true)")
                r2 = p2.evaluate("() => window.__h2Compare.benchmarkSync(12, true)")
                out["h2_compare"]["720p"][cname] = {"repeat_1": r1, "repeat_2": r2}
                print(f"  H2 720p {cname:20s}: R1 P50={r1['p50Ms']}ms / R2 P50={r2['p50Ms']}ms | draws={r1['lastFrameStats']['draws']} tris={r1['lastFrameStats']['tris']}", flush=True)

            # Camera-switch planet-cache rebuild peak at 720p
            p2.evaluate("() => window.__h2Compare.resetBaseline()")
            peak_720 = p2.evaluate("""() => {
                const gl = window.__h2Compare.renderer.gl;
                const px = new Uint8Array(4);
                window.__h2Compare.setState({ cameraId: 'camera_A' });
                gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,px);
                const t0 = performance.now();
                window.__h2Compare.setState({ cameraId: 'camera_B' });
                gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,px);
                const tCamB = performance.now() - t0;
                const t1 = performance.now();
                window.__h2Compare.setState({ sunPreset: 'sun_relight_stress' });
                gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,px);
                const tSun = performance.now() - t1;
                return { camA_to_camB_first_frame_ms: Number(tCamB.toFixed(2)), sun_switch_first_frame_ms: Number(tSun.toFixed(2)) };
            }""")
            out["camera_switch_peaks"]["720p"] = peak_720

            # Candidate hot-swap latencies at 720p
            p2.evaluate("() => window.__h2Compare.resetBaseline()")
            swaps = {}
            if avail.get("R_manual"):
                swaps["P_to_R_manual"] = p2.evaluate("() => window.__h2Compare.measureSwapLatency('R_manual', 6)")
            if avail.get("G_cleaned"):
                swaps["P_to_G_cleaned"] = p2.evaluate("() => window.__h2Compare.measureSwapLatency('G_cleaned', 6)")
                p2.evaluate("() => window.__h2Compare.setState({ cowlCandidate: 'G_cleaned' })")
                swaps["G_cleaned_fallback_to_P"] = p2.evaluate("() => window.__h2Compare.measureSwapLatency('P', 6)")
            out["candidate_swap_latency"] = swaps

            # 1080p serial benchmark (P, R_manual, G_cleaned, P_lod1)
            p2.set_viewport_size({"width": 1920, "height": 1080})
            p2.evaluate("() => window.__h2Compare.resize(1920, 1080)")
            configs_1080 = [
                ("P_f3_lod0", {"cowlCandidate": "P", "shaderMode": "f3", "ringMode": "full"}),
                ("P_f3_lod1", {"cowlCandidate": "P", "shaderMode": "f3", "ringMode": "lod1"}),
            ]
            if avail.get("R_manual"):
                configs_1080.append(("R_manual_f3_lod0", {"cowlCandidate": "R_manual", "shaderMode": "f3", "ringMode": "full"}))
            if avail.get("G_cleaned"):
                configs_1080.append(("G_cleaned_f3_lod0", {"cowlCandidate": "G_cleaned", "shaderMode": "f3", "ringMode": "full"}))

            out["h2_compare"]["1080p"] = {}
            for cname, cpatch in configs_1080:
                p2.evaluate("() => window.__h2Compare.resetBaseline()")
                p2.evaluate("(p) => window.__h2Compare.setState(p)", cpatch)
                r1 = p2.evaluate("() => window.__h2Compare.benchmarkSync(8, true)")
                r2 = p2.evaluate("() => window.__h2Compare.benchmarkSync(8, true)")
                out["h2_compare"]["1080p"][cname] = {"repeat_1": r1, "repeat_2": r2}
                print(f"  H2 1080p {cname:20s}: R1 P50={r1['p50Ms']}ms / R2 P50={r2['p50Ms']}ms", flush=True)

            p2.evaluate("() => window.__h2Compare.resetBaseline()")
            peak_1080 = p2.evaluate("""() => {
                const gl = window.__h2Compare.renderer.gl;
                const px = new Uint8Array(4);
                window.__h2Compare.setState({ cameraId: 'camera_A' });
                gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,px);
                const t0 = performance.now();
                window.__h2Compare.setState({ cameraId: 'camera_B' });
                gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,px);
                return { camA_to_camB_first_frame_ms: Number((performance.now() - t0).toFixed(2)) };
            }""")
            out["camera_switch_peaks"]["1080p"] = peak_1080
            out["resource_and_unload"]["dispose"] = p2.evaluate("() => window.__h2Compare.disposeAndVerify()")
            p2.close()
            browser.close()

        OUT_PATH.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[DONE] Wrote {OUT_PATH}", flush=True)
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=3)
        except Exception:
            srv.kill()


if __name__ == "__main__":
    main()
