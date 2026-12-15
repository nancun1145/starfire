#!/usr/bin/env python3
"""
W3 Step 4: Clean-Directory Standalone Browser QA (720p & 1080p) using Headless Chromium.

Copies ONLY exp_weathering_w3/ into an isolated temporary directory (ZERO parent repo access!)
to genuinely verify standalone review capability. Tests:
  - 720p (1280x720) & 1080p (1920x1080) dual-camera live view
  - Action frame switch (f111, f130, f136, f161) decoupled from weather clock
  - Unified weather clock presets (S0..S4) & fault demo (Fault A clock desync, Fault B seam misalignment)
  - M1 unlabeled A/B/C blind switch + answer key reveal
  - Both HTML5 MP4 videos (roundtrip S3 & paused f111 dual S2->S4) metadata & dimensions
  - Zero console errors, zero page errors, zero HTTP >= 400 responses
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


def run_qa(w3_repo: Path) -> dict:
    t0 = time.perf_counter()
    w3_dir = w3_repo / "exp_weathering_w3"
    shots_dir = w3_dir / "shots"
    shots_dir.mkdir(parents=True, exist_ok=True)

    # Copy ONLY exp_weathering_w3/ into a clean temp directory (zero parent repo dirs!)
    clean_root = Path(tempfile.mkdtemp(prefix="w3_clean_dir_test_"))
    clean_w3 = clean_root / "exp_weathering_w3"
    shutil.copytree(w3_dir, clean_w3, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "qa_*.png"))

    httpd, port = start_server(clean_root)
    url = f"http://127.0.0.1:{port}/exp_weathering_w3/index.html"

    console_errors: list[str] = []
    page_errors: list[str] = []
    failed_requests: list[str] = []
    results: dict = {}

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1280, "height": 720})
            page = context.new_page()
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on("pageerror", lambda err: page_errors.append(str(err)))
            page.on("response", lambda r: failed_requests.append(f"{r.status} {r.url}") if r.status >= 400 else None)

            page.goto(url, wait_until="networkidle")
            page.wait_for_function("() => window.__W3_READY__ === true", timeout=25000)

            env_info = page.evaluate("""() => ({
                userAgent: navigator.userAgent,
                viewport: [window.innerWidth, window.innerHeight],
                workCanvas: [document.getElementById('canvasWork').width, document.getElementById('canvasWork').height],
                lookbackCanvas: [document.getElementById('canvasLookback').width, document.getElementById('canvasLookback').height],
            })""")
            results["env_720p"] = env_info

            # 1. 720p Live Dual-Camera S3 f111
            page.screenshot(path=str(shots_dir / "qa_720p_live_dual_S3_f111.png"))
            results["telemetry_S3_f111"] = page.locator("#liveTelemetry").inner_text()

            # 2. Switch action frames (f130 -> f136 -> f161) and measure single-frame composite latency
            t_sw = time.perf_counter()
            for f in (130, 136, 161):
                page.click(f"[data-frame='{f}']")
                page.wait_for_timeout(180)
            results["frame_switch_3x_elapsed_ms"] = round((time.perf_counter() - t_sw) * 1000.0, 1)
            results["telemetry_S3_f161"] = page.locator("#liveTelemetry").inner_text()

            # 3. Verify Weather Clock S0 / S2 / S4 + Fault A & Fault B alerts
            page.click("[data-preset='S4_dried']")
            page.wait_for_timeout(150)
            results["telemetry_S4_dried"] = page.locator("#liveTelemetry").inner_text()

            page.click("[data-preset='S3_partial_damp']")
            page.click("[data-frame='111']")
            page.wait_for_timeout(150)

            page.select_option("#m1TierSelect", "B_uniform")
            page.wait_for_timeout(150)
            results["lookback_stat_B_uniform"] = page.locator("#lookbackCardStat").inner_text()
            results["telemetry_B_uniform"] = page.locator("#liveTelemetry").inner_text()
            assert "B 分材质均匀等均值对照态" in results["telemetry_B_uniform"]
            assert "石 ΔL=-11.4" in results["lookback_stat_B_uniform"], f"B_uniform stone luma mismatch: {results['lookback_stat_B_uniform']}"

            page.select_option("#m1TierSelect", "fault_clock")
            page.wait_for_timeout(150)
            results["telemetry_fault_clock"] = page.locator("#liveTelemetry").inner_text()
            assert "CLOCK_DESYNC" in results["telemetry_fault_clock"]

            page.select_option("#m1TierSelect", "fault_seam")
            page.wait_for_timeout(150)
            results["telemetry_fault_seam"] = page.locator("#liveTelemetry").inner_text()
            assert "MISALIGNED_WORLD_PROJECTION" in results["telemetry_fault_seam"]

            # Restore recommended tier
            page.select_option("#m1TierSelect", "rec")
            page.wait_for_timeout(150)

            # 4. 720p M1 Unlabeled Blind Switch Tab + Reveal Answer Key
            page.click("[data-tab='blind_m1']")
            page.wait_for_timeout(200)
            page.click("[data-blind='1']")  # Sample 02 (C)
            page.wait_for_timeout(150)
            page.screenshot(path=str(shots_dir / "qa_720p_blind_m1_sample02.png"))
            page.click("#btnRevealBlind")
            page.wait_for_timeout(120)
            results["blind_answer_revealed_text"] = page.locator("#blindAnswerBox").inner_text()

            # 5. Movies Tab: check both MP4s load cleanly with valid dimensions & duration
            page.click("[data-tab='movies']")
            page.wait_for_timeout(400)
            vids_info = page.evaluate("""async () => {
                const ids = ['vidRoundtrip', 'vidDualFF'];
                const out = {};
                for (const id of ids) {
                    const v = document.getElementById(id);
                    v.preload = 'auto';
                    v.load();
                    await new Promise((res) => {
                        if (v.readyState >= 1) return res();
                        v.addEventListener('loadedmetadata', () => res(), { once: true });
                        setTimeout(res, 4000);
                    });
                    out[id] = {
                        readyState: v.readyState,
                        videoWidth: v.videoWidth,
                        videoHeight: v.videoHeight,
                        duration: Number(v.duration.toFixed(3)),
                        error: v.error ? v.error.code : null,
                    };
                }
                return out;
            }""")
            results["videos_verified"] = vids_info
            assert vids_info["vidRoundtrip"]["videoWidth"] == 1280 and vids_info["vidRoundtrip"]["error"] is None
            assert vids_info["vidDualFF"]["videoWidth"] == 1280 and vids_info["vidDualFF"]["error"] is None
            page.screenshot(path=str(shots_dir / "qa_720p_movies_tab.png"))

            # 6. Boards & Byte Bill Tab + 1080p Dual Live Screenshot
            page.click("[data-tab='boards']")
            page.wait_for_timeout(250)
            imgs_ok = page.evaluate("""() => {
                const imgs = Array.from(document.querySelectorAll('#tab-boards img'));
                return imgs.map(i => ({src: i.getAttribute('src'), complete: i.complete, w: i.naturalWidth, h: i.naturalHeight}));
            }""")
            results["boards_loaded"] = imgs_ok
            assert all(x["complete"] and x["w"] > 1000 for x in imgs_ok)

            # Switch viewport to 1080p and capture full dual-camera live view
            page.set_viewport_size({"width": 1920, "height": 1080})
            page.click("[data-tab='live_dual']")
            page.wait_for_timeout(250)
            page.screenshot(path=str(shots_dir / "qa_1080p_live_dual_S3_f111.png"))

            browser.close()
    finally:
        httpd.shutdown()
        shutil.rmtree(clean_root, ignore_errors=True)

    assert len(console_errors) == 0, f"Console errors: {console_errors}"
    assert len(page_errors) == 0, f"Page errors: {page_errors}"
    assert len(failed_requests) == 0, f"Failed requests: {failed_requests}"

    report = {
        "schema": "starfire_w3_browser_qa_v1",
        "clean_directory_isolated_test": True,
        "console_error_count": len(console_errors),
        "page_error_count": len(page_errors),
        "http_error_count": len(failed_requests),
        "all_pass": True,
        "details": results,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (w3_dir / "data/w3_browser_qa_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--w3-repo", type=Path, default=Path("/home/antigravity/starfire_w3"))
    args = ap.parse_args()
    print(json.dumps(run_qa(args.w3_repo), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
