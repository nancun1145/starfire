#!/usr/bin/env python3
"""
Clean-directory standalone Playwright HeadlessChrome QA for exp_weathering_w4/index.html.
Copies ONLY exp_weathering_w4/ into an isolated /tmp directory and tests both 1280x720 and 1920x1080.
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


def run_qa(w4_dir: Path, shot_out_dir: Path) -> dict[str, Any]:
    t0 = time.perf_counter()
    shot_out_dir.mkdir(parents=True, exist_ok=True)
    tmp_root = Path(tempfile.mkdtemp(prefix="w4_clean_dir_qa_"))
    clean_w4 = tmp_root / "exp_weathering_w4"
    try:
        shutil.copytree(w4_dir, clean_w4)
        httpd, port = start_server(clean_w4)
        url = f"http://127.0.0.1:{port}/index.html"

        console_errors: list[str] = []
        page_errors: list[str] = []
        http_errors: list[str] = []
        checks: dict[str, Any] = {}

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)

            # 1. 1280x720 normal review viewport
            ctx720 = browser.new_context(viewport={"width": 1280, "height": 720})
            page = ctx720.new_page()
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            page.on("response", lambda r: http_errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)

            page.goto(url, wait_until="networkidle")
            page.wait_for_function("() => document.getElementById('telemetryStrip').textContent.includes('PASS')", timeout=15000)
            page.wait_for_timeout(300)
            page.screenshot(path=str(shot_out_dir / "qa_w4_720p_dual_T2.png"))

            stats_txt = " | ".join([
                page.locator("#statWork").text_content() or "",
                page.locator("#statLookback").text_content() or "",
                page.locator("#telemetryStrip").text_content() or "",
            ])
            checks["no_nan_in_stats"] = ("NaN" not in stats_txt and "B=0" in stats_txt)

            # Verify camera switch NEVER resets dry / age / maintenance (set custom 37m / 72% / 40%!)
            page.locator("#drySlider").fill("37"); page.locator("#drySlider").dispatch_event("input")
            page.locator("#ageSlider").fill("72"); page.locator("#ageSlider").dispatch_event("input")
            page.locator("#maintSlider").fill("40"); page.locator("#maintSlider").dispatch_event("input")
            page.wait_for_timeout(150)
            page.locator("[data-cam='work']").click()
            page.wait_for_timeout(150)
            page.screenshot(path=str(shot_out_dir / "qa_w4_720p_work_single.png"))
            page.locator("[data-cam='lookback']").click()
            page.wait_for_timeout(150)
            vals_after = (
                page.locator("#dryVal").text_content(),
                page.locator("#ageVal").text_content(),
                page.locator("#maintVal").text_content(),
            )
            page.locator("[data-cam='both']").click()
            page.wait_for_timeout(100)
            checks["camera_switch_preserves_dry_age_maint"] = (vals_after == ("37m", "72%", "40%"))

            # Verify paused action frame switch (f111 -> f161 -> f136) preserves state
            page.locator("[data-frame='111']").click(); page.wait_for_timeout(250)
            page.locator("[data-frame='161']").click(); page.wait_for_timeout(250)
            vals_f = (page.locator("#dryVal").text_content(), page.locator("#ageVal").text_content())
            page.locator("[data-frame='136']").click(); page.wait_for_timeout(200)
            checks["frame_switch_preserves_state"] = (vals_f == ("37m", "72%"))

            # Verify T0_Clean_Dry rollback shows ΔL=0.00
            page.locator("[data-preset='T0_Clean_Dry']").click(); page.wait_for_timeout(200)
            t0_w = page.locator("#statWork").text_content() or ""
            checks["t0_clean_dry_zero_dl"] = ("ΔL=0.00" in t0_w)

            # Verify T1, T2, T3 presets + live Fault 1 & Fault 2 gate alerts
            page.locator("[data-preset='T1_Fresh_Rain']").click(); page.wait_for_timeout(200)
            t1_w = page.locator("#statWork").text_content() or ""
            page.locator("[data-preset='T2_Aged_Dry']").click(); page.wait_for_timeout(200)
            t2_w = page.locator("#statWork").text_content() or ""
            page.locator("[data-preset='T3_Aged_Maintained']").click(); page.wait_for_timeout(200)
            t3_w = page.locator("#statWork").text_content() or ""
            checks["t1_t2_t3_distinct_decoupled"] = ("短期 W=0.5" in t1_w and "短期 W=0.00" in t2_w and "长期 L=0.1" in t2_w and "长期 L=0.0" in t3_w)

            page.locator("[data-preset='T2_Aged_Dry']").click(); page.wait_for_timeout(150)
            page.locator("#modeSel").select_option("uniform_mud_wash"); page.wait_for_timeout(200)
            f1_b = page.locator("#telemetryStrip").text_content() or ""
            checks["fault1_live_gate_caught"] = ("FAIL_CAUGHT" in f1_b and "uniform_mud_wash" in f1_b)

            page.locator("#modeSel").select_option("timescale_coupled_fault"); page.wait_for_timeout(200)
            f2_b = page.locator("#telemetryStrip").text_content() or ""
            checks["fault2_live_gate_caught"] = ("FAIL_CAUGHT" in f2_b and "timescale_coupled_fault" in f2_b)
            page.locator("#modeSel").select_option("C_struct"); page.wait_for_timeout(150)

            # Tab 2: 720p Unlabeled Blind Switch
            page.locator("[data-tab='blind_e0']").click(); page.wait_for_timeout(250)
            page.screenshot(path=str(shot_out_dir / "qa_w4_720p_blind_tab.png"))
            page.keyboard.press("2"); page.wait_for_timeout(150)
            bsrc = page.locator("#blindImg").get_attribute("src")
            page.locator("#btnRevealKey").click(); page.wait_for_timeout(150)
            ans_vis = "hidden" not in (page.locator("#answerBox").get_attribute("class") or "")
            checks["blind_switch_and_key"] = (bsrc == "shots/blind_w4_e0_T2_02.png" and ans_vis)

            # Tab 3: Boards & Cost Table
            page.locator("[data-tab='boards_cost']").click(); page.wait_for_timeout(300)
            ct = page.locator("#costTableWrap").text_content() or ""
            checks["cost_table_rendered"] = ("175,758 B" in ct and "65,897 B" in ct)
            page.evaluate("() => document.querySelectorAll('#tab_boards_cost img').forEach(im => { im.loading = 'eager'; })")
            page.wait_for_timeout(400)
            checks["all_5_boards_loaded"] = bool(page.evaluate("() => Array.from(document.querySelectorAll('#tab_boards_cost img')).every(im => im.complete && im.naturalWidth > 0)"))
            ctx720.close()

            # 2. 1920x1080 desktop viewport
            ctx1080 = browser.new_context(viewport={"width": 1920, "height": 1080})
            page2 = ctx1080.new_page()
            page2.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page2.on("pageerror", lambda e: page_errors.append(str(e)))
            page2.on("response", lambda r: http_errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
            page2.goto(url, wait_until="networkidle")
            page2.wait_for_function("() => document.getElementById('telemetryStrip').textContent.includes('PASS')", timeout=15000)
            page2.wait_for_timeout(300)
            page2.screenshot(path=str(shot_out_dir / "qa_w4_1080p_dual_T2.png"))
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
            "schema": "starfire_w4_browser_qa_v1",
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
        (w4_dir / "data/w4_browser_qa_report.json").write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        assert all_pass, f"Browser QA failed: {json.dumps(res, ensure_ascii=False)}"
        return res
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--w4-dir", type=Path, default=Path("/home/antigravity/starfire_w4/exp_weathering_w4"))
    ap.add_argument(
        "--shot-out-dir",
        type=Path,
        default=Path("/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/66129217-a141-4dfe-bb05-595aaeab51a7/scratch"),
    )
    args = ap.parse_args()
    print(json.dumps(run_qa(args.w4_dir, args.shot_out_dir), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
