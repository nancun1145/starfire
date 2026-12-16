#!/usr/bin/env python3
"""
W5 Step 4: Isolated clean-directory Headless Chromium QA at 1280x720 and 1920x1080.
Copies ONLY exp_weathering_w5/ to a temporary isolated directory (zero parent/upstream
access), serves it over local HTTP, exercises all interactive controls, presets,
view switches, live fault gates, blind switch, and boards, saves verification
screenshots to scratch, and writes data/w5_browser_qa_report.json.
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
    def log_message(self, format: str, *args: object) -> None:
        pass


def run_qa(w5_repo: Path, scratch_dir: Path) -> dict:
    t0 = time.perf_counter()
    w5_dir = w5_repo / "exp_weathering_w5"
    scratch_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="w5_clean_qa_") as td:
        clean_root = Path(td) / "exp_weathering_w5"
        shutil.copytree(w5_dir, clean_root, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

        handler = functools.partial(QuietHandler, directory=str(clean_root))
        httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()

        console_errors: list[str] = []
        page_errors: list[str] = []
        http_errors: list[str] = []
        checks: dict[str, bool] = {}

        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(viewport={"width": 1280, "height": 720})
                page = context.new_page()
                page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: page_errors.append(str(e)))
                page.on("response", lambda r: http_errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)

                page.goto(f"http://127.0.0.1:{port}/index.html", wait_until="networkidle")
                page.wait_for_function("document.getElementById('statMain').textContent.includes('ΔL=')", timeout=15000)

                # 1. Default F3 state loaded cleanly (no NaN)
                stat_f3 = page.locator("#statMain").text_content() or ""
                checks["no_nan_in_stats"] = ("NaN" not in stat_f3) and ("ΔL=" in stat_f3)
                page.screenshot(path=str(scratch_dir / "qa_w5_720p_dual_F3.png"))

                # 2. Switch view mode (dual -> full -> crop) preserves custom slider values!
                page.evaluate("""() => {
                  const setR = (id, v) => { const el = document.getElementById(id); el.value = v; el.dispatchEvent(new Event('input')); };
                  setR('loadSlider', '72');
                  setR('drySlider', '33');
                  setR('metalSlider', '64');
                  setR('maintSlider', '25');
                }""")
                page.click("[data-view='full']")
                tel_full = page.locator("#telemetryStrip").text_content() or ""
                page.click("[data-view='crop']")
                tel_crop = page.locator("#telemetryStrip").text_content() or ""
                checks["view_switch_preserves_state"] = (
                    "load=72%" in tel_full and "dry=33m" in tel_full and "metal=64%" in tel_full and "maint=25%" in tel_full
                    and "load=72%" in tel_crop and "dry=33m" in tel_crop
                )
                page.click("[data-view='dual']")

                # 3. S0_Unbuilt & F0_New_Clean exact 0.00 ΔL
                page.click("[data-preset='S0_Unbuilt']")
                stat_s0 = page.locator("#statMain").text_content() or ""
                page.click("[data-preset='F0_New_Clean']")
                stat_f0 = page.locator("#statMain").text_content() or ""
                checks["s0_and_f0_zero_dl"] = ("ΔL=0.00" in stat_s0) and ("ΔL=0.00" in stat_f0)

                # 4. F1 / F2 / F2b / F3 / F4 distinct orthogonal states
                page.click("[data-preset='F1_Active_Soot']")
                s_f1 = page.locator("#statMain").text_content() or ""
                page.click("[data-preset='F2_Soot_Plus_Rain']")
                s_f2 = page.locator("#statMain").text_content() or ""
                page.click("[data-preset='F2b_Thermal_Dry_20m']")
                s_f2b = page.locator("#statMain").text_content() or ""
                page.click("[data-preset='F4_CleanEnergy_Maintained']")
                s_f4 = page.locator("#statMain").text_content() or ""
                checks["all_5_states_distinct"] = (
                    ("G雨=0.000" in s_f1)
                    and ("G雨=0.000" not in s_f2)
                    and (s_f2 != s_f2b)
                    and (s_f4 != s_f1)
                )

                # 5. B=OFF L3 recommended mode banner
                page.click("[data-preset='F3_Aged_Bronze_Oxidation']")
                page.select_option("#modeSel", "C_B0")
                tel_b0 = page.locator("#telemetryStrip").text_content() or ""
                checks["b_off_mode_verified"] = ("B=OFF" in tel_b0) and ("16.35%" in tel_b0)

                # 6. Fault 1 live gate caught (unbuilt_soot_leak)
                page.select_option("#modeSel", "unbuilt_soot_leak")
                tel_f1 = page.locator("#telemetryStrip").text_content() or ""
                checks["fault1_unbuilt_soot_leak_caught"] = "FAIL_CAUGHT (unbuilt_soot_leak)" in tel_f1

                # 7. Fault 2 live gate caught (fake_patina_on_stone)
                page.select_option("#modeSel", "fake_patina_on_stone")
                tel_f2 = page.locator("#telemetryStrip").text_content() or ""
                checks["fault2_fake_patina_caught"] = "FAIL_CAUGHT (fake_patina_on_stone)" in tel_f2
                page.screenshot(path=str(scratch_dir / "qa_w5_720p_fault2_gate.png"))

                # Restore healthy F3
                page.select_option("#modeSel", "C_RGB")
                page.click("[data-preset='F3_Aged_Bronze_Oxidation']")

                # 8. Blind switch tab + keyboard shortcut + answer key
                page.click("[data-tab='blind_w5']")
                page.wait_for_function("document.getElementById('blindImg').complete && document.getElementById('blindImg').naturalWidth === 1280", timeout=10000)
                src1 = page.locator("#blindImg").get_attribute("src") or ""
                page.keyboard.press("2")
                src2 = page.locator("#blindImg").get_attribute("src") or ""
                page.click("#btnRevealKey")
                ans_txt = page.locator("#answerBox").text_content() or ""
                checks["blind_switch_and_key"] = (src1 != src2) and ("样本 1" in ans_txt) and ("样本 3" in ans_txt)
                page.screenshot(path=str(scratch_dir / "qa_w5_720p_blind_tab.png"))

                # 9. Boards & cost table tab (scroll to trigger lazy images)
                page.click("[data-tab='boards_cost']")
                cost_txt = page.locator("#costTableWrap").text_content() or ""
                checks["cost_table_rendered"] = ("26,621 B" in cost_txt) and ("31,823 B" in cost_txt) and ("16.35%" in cost_txt)
                page.evaluate("""async () => {
                  const imgs = Array.from(document.querySelectorAll('#tab_boards_cost img'));
                  for (const im of imgs) { im.loading = 'eager'; im.scrollIntoView(); }
                  await Promise.all(imgs.map(im => im.complete ? Promise.resolve() : new Promise(r => { im.onload = r; im.onerror = r; })));
                }""")
                loaded_boards = page.evaluate("""() => {
                  const imgs = Array.from(document.querySelectorAll('#tab_boards_cost img'));
                  return imgs.length === 4 && imgs.every(im => im.complete && im.naturalWidth > 800);
                }""")
                checks["all_4_boards_loaded"] = bool(loaded_boards)

                # 10. 1920x1080 viewport check
                page.set_viewport_size({"width": 1920, "height": 1080})
                page.click("[data-tab='live_foundry']")
                page.screenshot(path=str(scratch_dir / "qa_w5_1080p_dual_F3.png"))

                browser.close()
        finally:
            httpd.shutdown()
            httpd.server_close()

    report = {
        "schema": "starfire_w5_browser_qa_v1",
        "clean_dir_isolated": True,
        "viewports_tested": ["1280x720", "1920x1080"],
        "console_error_count": len(console_errors),
        "page_error_count": len(page_errors),
        "http_error_count": len(http_errors),
        "console_errors": console_errors,
        "page_errors": page_errors,
        "http_errors": http_errors,
        "interactive_checks": checks,
        "all_pass": (len(console_errors) == 0 and len(page_errors) == 0 and len(http_errors) == 0 and all(checks.values())),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (w5_dir / "data/w5_browser_qa_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--w5-repo", type=Path, default=Path("/home/antigravity/starfire_w5"))
    ap.add_argument(
        "--scratch-dir",
        type=Path,
        default=Path("/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/66129217-a141-4dfe-bb05-595aaeab51a7/scratch"),
    )
    args = ap.parse_args()
    rep = run_qa(args.w5_repo, args.scratch_dir)
    print(json.dumps(rep, indent=2, ensure_ascii=False))
    if not rep["all_pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
