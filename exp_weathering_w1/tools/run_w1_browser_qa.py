#!/usr/bin/env python3
"""
Headless Chromium Playwright QA for exp_weathering_w1/index.html.

Verifies:
  1. Zero console errors and zero uncaught page errors.
  2. Real browser rendering at 1280x720 (720p) and 1920x1080 (1080p):
     - Full-frame S2_rain (B vs C) & S3_drying (C) captures
     - Closeup 2x S3_drying (C), Mask G view, and Intentional Fault arch-leak view
  3. Live DOM & JS parity checks:
     - S0_off produces 0 delta, 0 protected px change
     - B vs C mean luminance error < 0.05 / 255 in browser JS
     - Order-independent preset jumping (S1->S4->S2->S3 vs S3->S1->S4->S2) yields exact canvas pixel parity
     - Fault mode in browser catches arch-void leak pixels (> 500 px)
     - Real JS ROI compositing frame time (ms)
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import socketserver
import threading
import time
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return


def start_static_server(root_dir: Path) -> tuple[socketserver.TCPServer, int]:
    handler = functools.partial(QuietHandler, directory=str(root_dir))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


def run_qa(repo_root: Path) -> dict[str, Any]:
    t0 = time.perf_counter()
    w1_dir = repo_root / "exp_weathering_w1"
    shots_dir = w1_dir / "shots"
    shots_dir.mkdir(parents=True, exist_ok=True)

    httpd, port = start_static_server(repo_root)
    url = f"http://127.0.0.1:{port}/exp_weathering_w1/index.html"

    console_errors: list[str] = []
    page_errors: list[str] = []
    captures: dict[str, Any] = {}
    telemetry: dict[str, Any] = {}

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
            page = context.new_page()
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            page.goto(url, wait_until="networkidle")
            page.wait_for_function("() => window.__W1_API__ && window.__W1_API__.ready === true", timeout=15000)

            # 1. Capture 720p full-frame workbench (S2_rain C & S3_drying C)
            t_s2_720 = page.evaluate("() => window.__W1_API__.setState({preset:'S2_rain', mode:'C', view:'full', uiHidden:false})")
            page.wait_for_timeout(120)
            p_720_s2 = shots_dir / "qa_720p_full_S2_rain_C.png"
            page.screenshot(path=str(p_720_s2))
            captures["qa_720p_full_S2_rain_C.png"] = {"viewport": [1280, 720], "bytes": p_720_s2.stat().st_size, "telemetry": t_s2_720}

            t_s3_720 = page.evaluate("() => window.__W1_API__.setState({preset:'S3_drying', mode:'C', view:'full', uiHidden:false})")
            page.wait_for_timeout(120)
            p_720_s3 = shots_dir / "qa_720p_full_S3_drying_C.png"
            page.screenshot(path=str(p_720_s3))
            captures["qa_720p_full_S3_drying_C.png"] = {"viewport": [1280, 720], "bytes": p_720_s3.stat().st_size, "telemetry": t_s3_720}

            # 2. Switch to 1080p viewport and capture full-frame (B vs C) + UI-free full-frame + closeup + fault view
            page.set_viewport_size({"width": 1920, "height": 1080})
            page.wait_for_timeout(120)

            t_s3_1080_b = page.evaluate("() => window.__W1_API__.setState({preset:'S3_drying', mode:'B', view:'full', uiHidden:false})")
            page.wait_for_timeout(120)
            p_1080_b = shots_dir / "qa_1080p_full_S3_drying_B.png"
            page.screenshot(path=str(p_1080_b))
            captures["qa_1080p_full_S3_drying_B.png"] = {"viewport": [1920, 1080], "bytes": p_1080_b.stat().st_size, "telemetry": t_s3_1080_b}

            t_s3_1080_c = page.evaluate("() => window.__W1_API__.setState({preset:'S3_drying', mode:'C', view:'full', uiHidden:false})")
            page.wait_for_timeout(120)
            p_1080_c = shots_dir / "qa_1080p_full_S3_drying_C.png"
            page.screenshot(path=str(p_1080_c))
            captures["qa_1080p_full_S3_drying_C.png"] = {"viewport": [1920, 1080], "bytes": p_1080_c.stat().st_size, "telemetry": t_s3_1080_c}

            t_close = page.evaluate("() => window.__W1_API__.setState({preset:'S3_drying', mode:'C', view:'closeup', zoom:2, uiHidden:false})")
            page.wait_for_timeout(120)
            p_close = shots_dir / "qa_1080p_closeup_S3_drying_C.png"
            page.screenshot(path=str(p_close))
            captures["qa_1080p_closeup_S3_drying_C.png"] = {"viewport": [1920, 1080], "bytes": p_close.stat().st_size, "telemetry": t_close}

            t_fault = page.evaluate("() => window.__W1_API__.setState({preset:'S2_rain', mode:'C', view:'diff', diffMode:'FAULT', uiHidden:false})")
            page.wait_for_timeout(120)
            p_fault = shots_dir / "qa_1080p_fault_arch_leak.png"
            page.screenshot(path=str(p_fault))
            captures["qa_1080p_fault_arch_leak.png"] = {"viewport": [1920, 1080], "bytes": p_fault.stat().st_size, "telemetry": t_fault}

            # 3. Browser-side order-independence & S0_off exactness check via canvas dataURL hash
            browser_checks = page.evaluate("""() => {
              const api = window.__W1_API__;
              const cvs = document.getElementById('viewport');
              const snap = (preset, mode='C') => {
                const t = api.setState({preset, mode, view:'closeup', zoom:1, uiHidden:false});
                return { data: cvs.toDataURL('image/png'), tel: t };
              };
              const seqA = {};
              for (const id of ['S0_off','S1_dry_aged','S2_rain','S3_drying','S4_maintained']) seqA[id] = snap(id, 'C');
              const seqB = {};
              for (const id of ['S4_maintained','S2_rain','S0_off','S3_drying','S1_dry_aged']) seqB[id] = snap(id, 'C');
              const orderIdentical = Object.keys(seqA).every(k => seqA[k].data === seqB[k].data);

              const origA = snap('S3_drying', 'A').data;
              const s0OffC = snap('S0_off', 'C').data;
              const s0ExactOriginal = (origA === s0OffC);

              const frameTimes = [];
              for (let i = 0; i < 15; i++) {
                const t = api.setState({preset:'S3_drying', mode:'C', view:'full', uiHidden:false});
                frameTimes.push(t.frameMs);
              }
              frameTimes.sort((a,b) => a - b);

              return {
                orderIdentical,
                s0ExactOriginal,
                medianFrameMs: Number(frameTimes[Math.floor(frameTimes.length/2)].toFixed(3)),
                maxFrameMs: Number(frameTimes[frameTimes.length-1].toFixed(3)),
                perStateTel: Object.fromEntries(Object.entries(seqA).map(([k, v]) => [k, v.tel])),
              };
            }""")
            telemetry = browser_checks
            browser.close()
    finally:
        httpd.shutdown()

    max_err_bc = max(v["errBC"] for v in telemetry["perStateTel"].values())
    max_prot = max(v["protChanged"] for v in telemetry["perStateTel"].values())
    max_arch = max(v["archLeaked"] for v in telemetry["perStateTel"].values())
    fault_arch = captures["qa_1080p_fault_arch_leak.png"]["telemetry"]["archLeaked"]

    qa_report = {
        "overall_pass": (
            len(console_errors) == 0
            and len(page_errors) == 0
            and telemetry["orderIdentical"] is True
            and telemetry["s0ExactOriginal"] is True
            and max_err_bc < 0.05
            and max_prot == 0
            and max_arch == 0
            and fault_arch > 500
        ),
        "console_errors": console_errors,
        "page_errors": page_errors,
        "order_identical_in_browser": telemetry["orderIdentical"],
        "s0_all_off_identical_in_browser": telemetry["s0ExactOriginal"],
        "max_b_vs_c_luma_err_255": round(float(max_err_bc), 4),
        "max_protected_changed_px": int(max_prot),
        "max_arch_void_leak_px": int(max_arch),
        "browser_fault_mode_arch_leak_caught_px": int(fault_arch),
        "browser_roi_compositing_ms": {
            "median": telemetry["medianFrameMs"],
            "max": telemetry["maxFrameMs"],
        },
        "captures": captures,
        "qa_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (w1_dir / "data" / "browser_qa_report.json").write_text(json.dumps(qa_report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return qa_report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Playwright 720p/1080p browser QA for W1 workbench.")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    rep = run_qa(args.repo_root)
    print(json.dumps(rep, indent=2, ensure_ascii=False))
    if not rep["overall_pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
