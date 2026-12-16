#!/usr/bin/env python3
"""
S1 Clean-Dir Isolated Browser QA:
Copies ONLY exp_visual_states_s1/ into an isolated /tmp clean directory (zero parent repo,
zero "../" access), serves it over localhost, and executes headless Playwright Chromium checks
at 1280x720 and 1920x1080.

Outputs:
  - data/s1_browser_qa.json
  - Optional QA screenshots to --shot-dir (default /tmp/s1_qa_shots for visual audit)
"""

from __future__ import annotations

import argparse
import functools
import hashlib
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
    def log_message(self, format: str, *args) -> None:
        pass


def start_clean_server(serve_dir: Path):
    handler = functools.partial(QuietHandler, directory=str(serve_dir))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()
    return httpd, port


def canvas_sha16(page) -> str:
    data_url = page.evaluate("() => document.getElementById('stageCanvas').toDataURL('image/png')")
    return hashlib.sha256(data_url.encode("ascii")).hexdigest()[:16]


def run_qa(s1_dir: Path, shot_dir: Path) -> dict:
    t0 = time.perf_counter()
    shot_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="s1_clean_qa_") as td:
        clean_dir = Path(td) / "exp_visual_states_s1"
        shutil.copytree(
            s1_dir,
            clean_dir,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".git"),
        )
        httpd, port = start_clean_server(clean_dir)
        url = f"http://127.0.0.1:{port}/index.html"

        console_errors: list[str] = []
        page_errors: list[str] = []
        http_errors: list[dict] = []
        external_requests: list[str] = []
        checks: dict[str, dict] = {}

        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                for vp_name, vp in [("1280x720", {"width": 1280, "height": 720}), ("1920x1080", {"width": 1920, "height": 1080})]:
                    ctx = browser.new_context(viewport=vp, device_scale_factor=1)
                    page = ctx.new_page()
                    page.on("console", lambda m: console_errors.append(f"[{vp_name}] {m.text}") if m.type == "error" else None)
                    page.on("pageerror", lambda e: page_errors.append(f"[{vp_name}] {e}"))
                    page.on(
                        "response",
                        lambda r: http_errors.append({"vp": vp_name, "status": r.status, "url": r.url})
                        if r.status >= 400
                        else None,
                    )
                    page.on(
                        "request",
                        lambda req: external_requests.append(req.url)
                        if not req.url.startswith(f"http://127.0.0.1:{port}/") and not req.url.startswith("data:")
                        else None,
                    )

                    page.goto(url, wait_until="networkidle")
                    page.wait_for_function("() => window.__S1_WORKBENCH_READY__ === true", timeout=15000)
                    page.wait_for_timeout(150)

                    # Layout above-the-fold check
                    box_info = page.evaluate(
                        """() => {
                          const canvas = document.getElementById('stageCanvas').getBoundingClientRect();
                          const kpi = document.querySelector('.kpi-strip').getBoundingClientRect();
                          const ctrl = document.querySelector('.ctrl-col').getBoundingClientRect();
                          return {
                            innerW: window.innerWidth,
                            innerH: window.innerHeight,
                            scrollW: document.documentElement.scrollWidth,
                            canvasBottom: Math.round(canvas.bottom),
                            kpiBottom: Math.round(kpi.bottom),
                            ctrlBottom: Math.round(ctrl.bottom),
                          };
                        }"""
                    )
                    checks[f"{vp_name}_layout_above_fold"] = {
                        "pass": (
                            box_info["scrollW"] <= box_info["innerW"]
                            and box_info["kpiBottom"] <= box_info["innerH"] + 2
                            and box_info["ctrlBottom"] <= box_info["innerH"] + 2
                        ),
                        **box_info,
                    }

                    if vp_name == "1280x720":
                        page.screenshot(path=str(shot_dir / "qa_720p_live_s1x1.png"))

                        # Check 1: Default S1xS1 under smelt=0.85 -> smeltEffective=0, fire=0, PASS
                        c_s1_sha = canvas_sha16(page)
                        checks["c01_initial_s1_gate"] = {
                            "pass": (
                                page.locator("#kpiCombo").inner_text() == "S1 × S1"
                                and "0.00" in page.locator("#kpiSmeltEff").inner_text()
                                and "0 px / OFF" == page.locator("#kpiFireWater").inner_text()
                                and "PASS" in page.locator("#kpiGate").inner_text()
                            ),
                            "combo": page.locator("#kpiCombo").inner_text(),
                            "smelt": page.locator("#kpiSmeltEff").inner_text(),
                            "fire_water": page.locator("#kpiFireWater").inner_text(),
                            "sha16": c_s1_sha,
                        }

                        # Check 2: Preset S0 stress 0.85 -> S0xS0, 0 px, 0.00
                        page.click("#preS0Stress")
                        page.wait_for_timeout(80)
                        c_s0_direct_sha = canvas_sha16(page)
                        checks["c02_s0_stress_zero"] = {
                            "pass": (
                                page.locator("#kpiCombo").inner_text() == "S0 × S0"
                                and page.locator("#kpiId8").inner_text() == "0 px"
                                and page.locator("#kpiId6").inner_text() == "0 px"
                                and "0.00" in page.locator("#kpiSmeltEff").inner_text()
                            ),
                            "sha16": c_s0_direct_sha,
                        }

                        # Check 3: Preset S2 full + water bounce -> S2xS2, 0.85 W5, 43 px / ON (ID2)
                        page.click("#preS2Full")
                        page.wait_for_timeout(80)
                        c_s2_sha = canvas_sha16(page)
                        checks["c03_s2_full_w5_water"] = {
                            "pass": (
                                page.locator("#kpiCombo").inner_text() == "S2 × S2"
                                and "0.85" in page.locator("#kpiSmeltEff").inner_text()
                                and "43 px / ON (ID2)" == page.locator("#kpiFireWater").inner_text()
                                and c_s2_sha != c_s1_sha
                                and c_s2_sha != c_s0_direct_sha
                            ),
                            "sha16": c_s2_sha,
                        }

                        # Check 4: Split 1:1 focal view
                        page.click("#viewSplitBtn")
                        page.wait_for_timeout(80)
                        page.screenshot(path=str(shot_dir / "qa_720p_split_s2.png"))
                        checks["c04_split_1to1_view"] = {
                            "pass": canvas_sha16(page) != c_s2_sha,
                        }

                        # Check 5: Picking overlay view
                        page.click("#viewPickBtn")
                        page.wait_for_timeout(80)
                        checks["c05_picking_overlay_view"] = {
                            "pass": canvas_sha16(page) != c_s2_sha,
                        }

                        # Return to Full view & Check 6: Legal Rollback S2 -> S1 -> S0 matches direct S0 SHA!
                        page.click("#viewFullBtn")
                        page.click("#rollbackBtn")
                        page.wait_for_timeout(1600)
                        c_s0_after_rb_sha = canvas_sha16(page)
                        checks["c06_legal_rollback_exact_s0"] = {
                            "pass": (
                                page.locator("#kpiCombo").inner_text() == "S0 × S0"
                                and "完全可逆" in page.locator("#rollbackStatus").inner_text()
                                and c_s0_after_rb_sha == c_s0_direct_sha
                            ),
                            "direct_s0_sha16": c_s0_direct_sha,
                            "rollback_s0_sha16": c_s0_after_rb_sha,
                        }

                        # Check 7: Fault 1 (s1_premature_smoke_and_fire)
                        page.click("#fault1Btn")
                        page.wait_for_timeout(80)
                        page.screenshot(path=str(shot_dir / "qa_720p_fault1.png"))
                        checks["c07_fault1_caught"] = {
                            "pass": (
                                "FAIL_CAUGHT" in page.locator("#kpiGate").inner_text()
                                and "越界" in page.locator("#kpiSmeltEff").inner_text()
                                and "43 px" in page.locator("#kpiFireWater").inner_text()
                            ),
                            "gate": page.locator("#kpiGate").inner_text(),
                        }

                        # Check 8: Fault 2 (unknown_state_spoiler_leak)
                        page.click("#fault2Btn")
                        page.wait_for_timeout(80)
                        checks["c08_fault2_caught"] = {
                            "pass": (
                                "FAIL_CAUGHT ②" in page.locator("#kpiGate").inner_text()
                                and page.locator("#kpiCombo").inner_text() == "S2 × S2"
                            ),
                            "gate": page.locator("#kpiGate").inner_text(),
                        }

                        # Restore Healthy
                        page.click("#faultNoneBtn")
                        page.wait_for_timeout(60)

                        # Check 9: Tab 2 Snapshot Resolver zero-spoiler adversarial test
                        page.click("#tabBtnSnap")
                        page.wait_for_timeout(80)
                        page.locator("#sampleButtons button", has_text="ADV_S9_FUTURE_ORBITAL").click()
                        page.wait_for_timeout(60)
                        s9_status = page.locator("#resStatus").inner_text()
                        s9_stages = page.locator("#resStages").inner_text()
                        s9_ro = page.locator("#resRo").inner_text()
                        s9_spoiler = page.locator("#resSpoiler").inner_text()
                        page.screenshot(path=str(shot_dir / "qa_720p_tab2_resolver.png"))
                        page.click("#btnTestNull")
                        page.wait_for_timeout(60)
                        null_status = page.locator("#resStatus").inner_text()
                        checks["c09_tab2_resolver_zero_spoiler"] = {
                            "pass": (
                                s9_status == "FALLBACK_S0_UNKNOWN_STAGE_TOKEN"
                                and s9_stages == "S0 × S0"
                                and s9_ro == "变异=0 / sim=0"
                                and s9_spoiler == "false"
                                and null_status == "FALLBACK_S0_EMPTY_OR_NULL_INPUT"
                            ),
                            "s9_status": s9_status,
                            "null_status": null_status,
                        }

                        # Check 10: Tab 3 Boards & Cost Ledger
                        page.click("#tabBtnBoards")
                        page.wait_for_timeout(200)
                        board_info = page.evaluate(
                            """() => {
                              const imgs = Array.from(document.querySelectorAll('#pane-boards img'));
                              const tbl = document.querySelector('#costLedgerWrap table');
                              return {
                                count: imgs.length,
                                allLoaded: imgs.every(i => i.complete && i.naturalWidth >= 1000),
                                widths: imgs.map(i => i.naturalWidth),
                                hasCostText: tbl ? tbl.innerText.includes('113,837 B') && tbl.innerText.includes('111.2 KiB') : false,
                              };
                            }"""
                        )
                        checks["c10_tab3_boards_and_cost_ledger"] = {
                            "pass": board_info["count"] == 4 and board_info["allLoaded"] and board_info["hasCostText"],
                            **board_info,
                        }
                    else:
                        page.screenshot(path=str(shot_dir / "qa_1080p_live_s1x1.png"))

                    ctx.close()
                browser.close()
        finally:
            httpd.shutdown()
            httpd.server_close()

    all_passed = (
        len(console_errors) == 0
        and len(page_errors) == 0
        and len(http_errors) == 0
        and len(external_requests) == 0
        and all(v["pass"] for v in checks.values())
    )
    report = {
        "schema": "starfire_s1_browser_qa_v1",
        "clean_dir_isolated": True,
        "all_passed": all_passed,
        "console_errors": console_errors,
        "page_errors": page_errors,
        "http_errors": http_errors,
        "external_requests": external_requests,
        "checks_passed": sum(1 for v in checks.values() if v["pass"]),
        "checks_total": len(checks),
        "checks": checks,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (s1_dir / "data/s1_browser_qa.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--s1-dir", type=Path, default=Path("/home/antigravity/starfire_s1/exp_visual_states_s1"))
    ap.add_argument("--shot-dir", type=Path, default=Path("/tmp/s1_qa_shots"))
    args = ap.parse_args()
    res = run_qa(args.s1_dir, args.shot_dir)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    if not res["all_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
