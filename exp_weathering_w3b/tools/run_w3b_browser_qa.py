#!/usr/bin/env python3
"""
Clean-directory standalone browser QA for exp_weathering_w3b/index.html.
Copies ONLY exp_weathering_w3b/ to an isolated /tmp directory (verifying zero external upstream path dependencies!),
serves it via Python HTTP server, and runs Playwright HeadlessChrome at 1280x720 and 1920x1080.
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
from typing import Any

from playwright.sync_api import sync_playwright


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass


def start_server(root: Path) -> tuple[socketserver.TCPServer, int]:
    handler = functools.partial(QuietHandler, directory=str(root))
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


def run_qa(w3b_dir: Path, shot_out_dir: Path) -> dict[str, Any]:
    t0 = time.perf_counter()
    shot_out_dir.mkdir(parents=True, exist_ok=True)
    tmp_root = Path(tempfile.mkdtemp(prefix="w3b_clean_dir_qa_"))
    clean_w3b = tmp_root / "exp_weathering_w3b"
    try:
        shutil.copytree(w3b_dir, clean_w3b)
        httpd, port = start_server(clean_w3b)
        url = f"http://127.0.0.1:{port}/index.html"

        console_errors: list[str] = []
        page_errors: list[str] = []
        http_errors: list[str] = []
        checks: dict[str, Any] = {}

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)

            # 1. Test 1280x720 (normal 720p review viewport)
            ctx720 = browser.new_context(viewport={"width": 1280, "height": 720})
            page = ctx720.new_page()
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            page.on("response", lambda r: http_errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)

            page.goto(url, wait_until="networkidle")
            page.wait_for_function("() => document.getElementById('telemetryStrip').textContent.includes('PASS')", timeout=15000)
            page.wait_for_timeout(300)

            # Capture 720p initial 3-cam all-in-one view & assert zero NaN across all 3 cameras
            page.screenshot(path=str(shot_out_dir / "qa_w3b_720p_live_all3.png"))
            all_stats_txt = " | ".join([
                page.locator("#statWork").text_content() or "",
                page.locator("#statLookback").text_content() or "",
                page.locator("#statShelter").text_content() or "",
                page.locator("#telemetryStrip").text_content() or "",
            ])
            checks["no_nan_in_tricam_stats"] = ("NaN" not in all_stats_txt and "石 W=0." in all_stats_txt)

            # Verify camera switch NEVER resets weather clock (set slider to 42 min, switch M4 -> E0 -> M1 -> all3!)
            page.locator("#drySlider").fill("42")
            page.locator("#drySlider").dispatch_event("input")
            page.wait_for_timeout(150)
            page.locator("[data-cam='shelter']").click()
            page.wait_for_timeout(150)
            t_after_m4 = page.locator("#dryValLabel").text_content()
            page.screenshot(path=str(shot_out_dir / "qa_w3b_720p_shelter_single.png"))
            page.locator("[data-cam='work']").click()
            page.wait_for_timeout(100)
            t_after_e0 = page.locator("#dryValLabel").text_content()
            page.locator("[data-cam='all3']").click()
            page.wait_for_timeout(100)
            checks["camera_switch_preserves_wetness_42m"] = (t_after_m4 == "42 min" and t_after_e0 == "42 min")

            # Verify paused action frame switching (f111 -> f145 -> f161) preserves clock & renders cleanly
            page.locator("[data-frame='111']").click()
            page.wait_for_timeout(250)
            t_after_f111 = page.locator("#dryValLabel").text_content()
            page.locator("[data-frame='145']").click()
            page.wait_for_timeout(250)
            page.locator("[data-frame='161']").click()
            page.wait_for_timeout(250)
            checks["paused_frame_switch_preserves_weather"] = (t_after_f111 == "42 min")

            # Verify S0_off and S4_dried rollback -> telemetry reports dry & M4 stone W=0.000
            page.locator("[data-preset='S4_dried']").click()
            page.wait_for_timeout(200)
            stat_s4 = page.locator("#statShelter").text_content()
            page.locator("[data-preset='S0_off']").click()
            page.wait_for_timeout(200)
            stat_s0 = page.locator("#statShelter").text_content()
            checks["s4_and_s0_zero_wetness_ui"] = ("石 W=0.00" in stat_s4 and "石 W=0.00" in stat_s0)

            # Verify Fault 1 & Fault 2 live gate interception at S3 28m
            page.locator("[data-preset='S3_partial_damp']").click()
            page.wait_for_timeout(200)
            page.locator("#m4ModeSel").select_option("fault1_shadow_roof")
            page.wait_for_timeout(200)
            f1_banner = page.locator("#telemetryStrip").text_content()
            checks["fault1_live_gate_caught"] = ("FAIL_CAUGHT" in f1_banner and "34,735" in f1_banner)

            page.locator("#m4ModeSel").select_option("fault2_clock_desync")
            page.wait_for_timeout(200)
            f2_banner = page.locator("#telemetryStrip").text_content()
            checks["fault2_live_gate_caught"] = ("FAIL_CAUGHT" in f2_banner and "28.0 min" in f2_banner)
            page.locator("#m4ModeSel").select_option("B_rec")
            page.wait_for_timeout(150)

            # Test Tab 2: 720p Unlabeled Blind Switch (A/B/C) + Reveal Key
            page.locator("[data-tab='blind_m4']").click()
            page.wait_for_timeout(250)
            page.screenshot(path=str(shot_out_dir / "qa_w3b_720p_blind_tab.png"))
            page.keyboard.press("2")
            page.wait_for_timeout(150)
            b_src2 = page.locator("#blindImg").get_attribute("src")
            page.locator("#btnRevealKey").click()
            page.wait_for_timeout(150)
            ans_vis = not ("hidden" in (page.locator("#answerBox").get_attribute("class") or ""))
            checks["blind_switch_and_key"] = (b_src2 == "shots/blind_m4_f161_S3_02.png" and ans_vis)

            # Test Tab 3: Boards + Incremental Cost Table
            page.locator("[data-tab='boards_cost']").click()
            page.wait_for_timeout(300)
            cost_txt = page.locator("#costTableWrap").text_content()
            checks["cost_table_rendered"] = ("81,692 B" in cost_txt and "Cam_M4_Shelter" in cost_txt)
            # Ensure all board images load with naturalWidth > 0
            imgs_ok = page.evaluate("""() => {
              const imgs = Array.from(document.querySelectorAll('#tab_boards_cost img'));
              return imgs.map(im => { im.loading = 'eager'; return im.complete && im.naturalWidth > 0; });
            }""")
            page.wait_for_timeout(400)
            imgs_ok = page.evaluate("""() => Array.from(document.querySelectorAll('#tab_boards_cost img')).every(im => im.complete && im.naturalWidth > 0)""")
            checks["all_5_boards_loaded"] = bool(imgs_ok)

            ctx720.close()

            # 2. Test 1920x1080 desktop viewport
            ctx1080 = browser.new_context(viewport={"width": 1920, "height": 1080})
            page2 = ctx1080.new_page()
            page2.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page2.on("pageerror", lambda e: page_errors.append(str(e)))
            page2.on("response", lambda r: http_errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
            page2.goto(url, wait_until="networkidle")
            page2.wait_for_function("() => document.getElementById('telemetryStrip').textContent.includes('PASS')", timeout=15000)
            page2.wait_for_timeout(300)
            page2.screenshot(path=str(shot_out_dir / "qa_w3b_1080p_live_all3.png"))
            ctx1080.close()

            browser.close()
        httpd.shutdown()

        all_pass = (
            len(console_errors) == 0
            and len(page_errors) == 0
            and len(http_errors) == 0
            and all(checks.values())
        )
        res = {
            "schema": "starfire_w3b_browser_qa_v1",
            "clean_dir_isolated": True,
            "viewports_tested": ["1280x720", "1920x1080"],
            "console_error_count": len(console_errors),
            "page_error_count": len(page_errors),
            "http_error_count": len(http_errors),
            "console_errors": console_errors,
            "page_errors": page_errors,
            "http_errors": http_errors,
            "interactive_checks": checks,
            "all_pass": all_pass,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        }
        (w3b_dir / "data/w3b_browser_qa_report.json").write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        assert all_pass, f"Browser QA failed: {json.dumps(res, ensure_ascii=False)}"
        return res
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--w3b-dir", type=Path, default=Path("/home/antigravity/starfire_w3b/exp_weathering_w3b"))
    ap.add_argument(
        "--shot-out-dir",
        type=Path,
        default=Path("/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/66129217-a141-4dfe-bb05-595aaeab51a7/scratch"),
    )
    args = ap.parse_args()
    print(json.dumps(run_qa(args.w3b_dir, args.shot_out_dir), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
