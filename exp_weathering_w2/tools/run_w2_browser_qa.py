#!/usr/bin/env python3
"""
Headless Chromium Playwright QA for exp_weathering_w2/index.html.

Verifies and records:
  1. Actual browser user-agent/version, canvas dimensions, and rendering backend
     (Canvas2D software compositing vs WebGL renderer string; real-device FPS marked UNTESTED).
  2. Real viewport screenshots at:
     - Native 1344x756 (UI-hidden full-frame S3 B & C)
     - 720p (1280x720) workbench S3_partial_damp B & C
     - 1080p (1920x1080) workbench S3_partial_damp B & C, stone closeup, wood closeup, and water-leak fault alarm
  3. Zero console errors & zero uncaught page errors.
  4. Separate browser-side exact restoration checks for S0_off, S1_dry, and S4_dried vs A (toDataURL bit-identical).
  5. Browser-side order-independence check across scrambled state transitions.
  6. Per-material B/C mean luma error < 0.05/255, 0 protected/water pixel change, and live water-leak fault detection.
  7. Independent ffmpeg video decode timing benchmark (separated from software rendering & real-device FPS).
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import socketserver
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return


def start_server(root_dir: Path) -> tuple[socketserver.TCPServer, int]:
    handler = functools.partial(QuietHandler, directory=str(root_dir))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, port


def bench_ffmpeg_decode(mp4_path: Path) -> dict[str, Any]:
    if not mp4_path.exists():
        return {"exists": False}
    t0 = time.perf_counter()
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp4_path), "-f", "null", "-"], capture_output=True, text=True)
    dt_ms = (time.perf_counter() - t0) * 1000.0
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name,width,height,nb_frames,duration", "-of", "json", str(mp4_path)],
        capture_output=True, text=True,
    )
    meta = json.loads(probe.stdout)["streams"][0] if probe.returncode == 0 else {}
    n_frames = int(meta.get("nb_frames", 384))
    return {
        "exists": True,
        "decode_ok": p.returncode == 0 and p.stderr.strip() == "",
        "width": meta.get("width"),
        "height": meta.get("height"),
        "frames": n_frames,
        "duration_s": float(meta.get("duration", 0.0)),
        "total_decode_ms": round(dt_ms, 2),
        "decode_fps_cpu": round(n_frames / max(dt_ms / 1000.0, 1e-6), 1),
    }


def run_qa(repo_root: Path) -> dict[str, Any]:
    t0 = time.perf_counter()
    w2_dir = repo_root / "exp_weathering_w2"
    shots_dir = w2_dir / "shots"
    shots_dir.mkdir(parents=True, exist_ok=True)

    httpd, port = start_server(repo_root)
    url = f"http://127.0.0.1:{port}/exp_weathering_w2/index.html"

    console_errors: list[str] = []
    page_errors: list[str] = []
    captures: dict[str, Any] = {}
    env_info: dict[str, Any] = {}
    checks: dict[str, Any] = {}

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
            page = context.new_page()
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errors.append(str(e)))

            page.goto(url, wait_until="networkidle")
            page.wait_for_function("() => window.__W2_API__ && window.__W2_API__.ready === true", timeout=15000)

            # Inspect browser, canvas, and WebGL renderer backend string
            env_info = page.evaluate("""() => {
              const cvs = document.getElementById('viewport');
              let glRenderer = 'unavailable', glVendor = 'unavailable';
              try {
                const tc = document.createElement('canvas');
                const gl = tc.getContext('webgl2') || tc.getContext('webgl');
                if (gl) {
                  const ext = gl.getExtension('WEBGL_debug_renderer_info');
                  glRenderer = ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
                  glVendor = ext ? gl.getParameter(ext.UNMASKED_VENDOR_WEBGL) : gl.getParameter(gl.VENDOR);
                }
              } catch (_) {}
              return {
                userAgent: navigator.userAgent,
                canvasIntrinsic: [cvs.width, cvs.height],
                workbenchRenderingBackend: 'HTML5 Canvas2D (CPU linear-light LUT compositing, headless SwiftShader/software display)',
                probeWebGLVendor: glVendor,
                probeWebGLRenderer: glRenderer,
                realDeviceGpuFps: 'UNTESTED (headless Linux VM without interactive client GPU)',
              };
            }""")
            env_info["browserVersion"] = browser.version

            # 1. 720p (1280x720) normal workbench captures (B & C in S3_partial_damp)
            for mode_lbl in ("B", "C"):
                tel = page.evaluate(f"() => window.__W2_API__.setState({{preset:'S3_partial_damp', mode:'{mode_lbl}', surfaceFilter:'both', view:'full', uiHidden:false}})")
                page.wait_for_timeout(120)
                fp = shots_dir / f"qa_720p_full_S3_{mode_lbl}.png"
                page.screenshot(path=str(fp))
                captures[fp.name] = {"viewport": [1280, 720], "bytes": fp.stat().st_size, "telemetry": tel}

            # 2. Native 1344x756 UI-free full-frame capture (C in S3_partial_damp)
            page.set_viewport_size({"width": 1344, "height": 756})
            page.wait_for_timeout(100)
            tel_nat = page.evaluate("() => window.__W2_API__.setState({preset:'S3_partial_damp', mode:'C', surfaceFilter:'both', view:'full', uiHidden:true})")
            page.wait_for_timeout(100)
            fp_nat = shots_dir / "qa_native_1344x756_S3_C.png"
            page.screenshot(path=str(fp_nat))
            captures[fp_nat.name] = {"viewport": [1344, 756], "bytes": fp_nat.stat().st_size, "telemetry": tel_nat}

            # 3. 1080p (1920x1080) workbench captures (B, C, stone closeup, wood closeup, water-leak fault alarm)
            page.set_viewport_size({"width": 1920, "height": 1080})
            page.wait_for_timeout(120)
            for mode_lbl in ("B", "C"):
                tel = page.evaluate(f"() => window.__W2_API__.setState({{preset:'S3_partial_damp', mode:'{mode_lbl}', surfaceFilter:'both', view:'full', uiHidden:false}})")
                page.wait_for_timeout(120)
                fp = shots_dir / f"qa_1080p_full_S3_{mode_lbl}.png"
                page.screenshot(path=str(fp))
                captures[fp.name] = {"viewport": [1920, 1080], "bytes": fp.stat().st_size, "telemetry": tel}

            tel_sz = page.evaluate("() => window.__W2_API__.setState({preset:'S3_partial_damp', mode:'C', surfaceFilter:'both', view:'stone_zoom', uiHidden:false})")
            page.wait_for_timeout(100)
            fp_sz = shots_dir / "qa_1080p_stone_zoom_S3_C.png"
            page.screenshot(path=str(fp_sz))
            captures[fp_sz.name] = {"viewport": [1920, 1080], "bytes": fp_sz.stat().st_size, "telemetry": tel_sz}

            tel_wz = page.evaluate("() => window.__W2_API__.setState({preset:'S3_partial_damp', mode:'C', surfaceFilter:'both', view:'wood_zoom', uiHidden:false})")
            page.wait_for_timeout(100)
            fp_wz = shots_dir / "qa_1080p_wood_zoom_S3_C.png"
            page.screenshot(path=str(fp_wz))
            captures[fp_wz.name] = {"viewport": [1920, 1080], "bytes": fp_wz.stat().st_size, "telemetry": tel_wz}

            tel_fl = page.evaluate("() => window.__W2_API__.setState({preset:'S2_just_stopped', mode:'C', surfaceFilter:'stone_quay', view:'mask', maskMode:'FAULT_WATER', uiHidden:false})")
            page.wait_for_timeout(100)
            fp_fl = shots_dir / "qa_1080p_fault_water_leak.png"
            page.screenshot(path=str(fp_fl))
            captures[fp_fl.name] = {"viewport": [1920, 1080], "bytes": fp_fl.stat().st_size, "telemetry": tel_fl}

            # 4. Browser-side order-independence, separate S0/S1/S4 == A checks, and software Canvas2D frame timing
            checks = page.evaluate("""() => {
              const api = window.__W2_API__;
              const cvs = document.getElementById('viewport');
              const snap = (preset, mode='C') => {
                const t = api.setState({preset, mode, surfaceFilter:'both', view:'full', uiHidden:true});
                return { data: cvs.toDataURL('image/png'), tel: t };
              };
              const refA = snap('S3_partial_damp', 'A').data;
              const seq1 = {};
              for (const id of ['S0_off','S1_dry','S2_just_stopped','S3_partial_damp','S4_dried']) seq1[id] = snap(id, 'C');
              const seq2 = {};
              for (const id of ['S4_dried','S2_just_stopped','S0_off','S3_partial_damp','S1_dry']) seq2[id] = snap(id, 'C');
              const orderIdentical = Object.keys(seq1).every(k => seq1[k].data === seq2[k].data);

              const times = [];
              for (let i = 0; i < 12; i++) {
                const t = api.setState({preset:'S3_partial_damp', mode:'C', surfaceFilter:'both', view:'full', uiHidden:false});
                times.push(t.frameMs);
              }
              times.sort((a,b) => a - b);
              const medMs = times[Math.floor(times.length / 2)];
              return {
                orderIdentical,
                s0OffIdenticalToA: seq1['S0_off'].data === refA,
                s1DryIdenticalToA: seq1['S1_dry'].data === refA,
                s4DriedIdenticalToA: seq1['S4_dried'].data === refA,
                softwareCanvas2dMedianMs: Number(medMs.toFixed(2)),
                softwareCanvas2dMaxMs: Number(times[times.length - 1].toFixed(2)),
                softwareEquivFpsUpperBound: Number((1000.0 / Math.max(medMs, 0.1)).toFixed(1)),
                perStateTel: Object.fromEntries(Object.entries(seq1).map(([k, v]) => [k, v.tel])),
              };
            }""")
            browser.close()
    finally:
        httpd.shutdown()

    video_decode = {
        "w2_four_moments_clean_full.mp4": bench_ffmpeg_decode(w2_dir / "movies" / "w2_four_moments_clean_full.mp4"),
        "w2_four_moments_BC_split.mp4": bench_ffmpeg_decode(w2_dir / "movies" / "w2_four_moments_BC_split.mp4"),
    }

    max_err_stone = max(v["stone"]["errBC"] for v in checks["perStateTel"].values())
    max_err_wood = max(v["wood"]["errBC"] for v in checks["perStateTel"].values())
    max_prot = max(v["totalProtChanged"] for v in checks["perStateTel"].values())
    max_water = max(v["totalWaterChanged"] for v in checks["perStateTel"].values())
    fault_water_px = captures["qa_1080p_fault_water_leak.png"]["telemetry"]["totalWaterChanged"]

    qa_report = {
        "overall_pass": (
            len(console_errors) == 0
            and len(page_errors) == 0
            and checks["orderIdentical"] is True
            and checks["s0OffIdenticalToA"] is True
            and checks["s1DryIdenticalToA"] is True
            and checks["s4DriedIdenticalToA"] is True
            and max_err_stone < 0.05
            and max_err_wood < 0.05
            and max_prot == 0
            and max_water == 0
            and fault_water_px > 500
            and all(v.get("decode_ok", False) for v in video_decode.values())
        ),
        "environment_and_backend": env_info,
        "performance_separated": {
            "software_canvas2d_compositing_ms_median": checks["softwareCanvas2dMedianMs"],
            "software_canvas2d_compositing_ms_max": checks["softwareCanvas2dMaxMs"],
            "software_canvas2d_equiv_fps": checks["softwareEquivFpsUpperBound"],
            "video_decode_cpu_ffmpeg": video_decode,
            "real_device_gpu_fps": "UNTESTED (no client GPU/mobile device attached)",
        },
        "console_errors": console_errors,
        "page_errors": page_errors,
        "browser_checks": {
            "order_identical": checks["orderIdentical"],
            "s0_off_identical_to_A": checks["s0OffIdenticalToA"],
            "s1_dry_identical_to_A": checks["s1DryIdenticalToA"],
            "s4_dried_identical_to_A": checks["s4DriedIdenticalToA"],
            "max_stone_b_vs_c_err_255": round(float(max_err_stone), 4),
            "max_wood_b_vs_c_err_255": round(float(max_err_wood), 4),
            "max_protected_changed_px": int(max_prot),
            "max_water_changed_px": int(max_water),
            "fault_mode_water_leak_caught_px": int(fault_water_px),
        },
        "captures": captures,
        "qa_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (w2_dir / "data" / "browser_qa_report.json").write_text(json.dumps(qa_report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return qa_report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Playwright native/720p/1080p browser QA for W2 workbench.")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    rep = run_qa(args.repo_root)
    print(json.dumps(rep, indent=2, ensure_ascii=False))
    if not rep["overall_pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
