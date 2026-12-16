#!/usr/bin/env python3
"""
T2 Clean-Dir Isolated Browser QA:
Copies ONLY exp_era_t2_growth/ into an isolated /tmp clean directory (zero parent repo,
zero "../" access), serves it over localhost, and executes headless Playwright Chromium checks
at 1280x720 and 1920x1080.

Outputs:
  - data/t2_browser_qa.json
  - Optional QA screenshots to --shot-dir (default /tmp/t2_qa_shots)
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


def run_qa(t2_dir: Path, shot_dir: Path) -> dict:
    t0 = time.perf_counter()
    shot_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="t2_clean_qa_") as td:
        clean_dir = Path(td) / "exp_era_t2_growth"
        shutil.copytree(
            t2_dir,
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
                    page.on("response", lambda r: http_errors.append({"vp": vp_name, "status": r.status, "url": r.url}) if r.status >= 400 else None)
                    page.on(
                        "request",
                        lambda req: external_requests.append(req.url)
                        if not req.url.startswith(f"http://127.0.0.1:{port}/") and not req.url.startswith("data:")
                        else None,
                    )

                    page.goto(url, wait_until="networkidle")
                    page.wait_for_function("() => window.__T2_WORKBENCH_READY__ === true", timeout=15000)
                    page.wait_for_timeout(120)

                    box = page.evaluate(
                        """() => {
                          const kpi = document.querySelector('.kpi-strip').getBoundingClientRect();
                          const ctrl = document.querySelector('.ctrl-col').getBoundingClientRect();
                          return {
                            innerW: window.innerWidth,
                            innerH: window.innerHeight,
                            scrollW: document.documentElement.scrollWidth,
                            kpiBottom: Math.round(kpi.bottom),
                            ctrlBottom: Math.round(ctrl.bottom),
                          };
                        }"""
                    )
                    checks[f"{vp_name}_layout_above_fold"] = {
                        "pass": box["scrollW"] <= box["innerW"] and box["kpiBottom"] <= box["innerH"] + 2 and box["ctrlBottom"] <= box["innerH"] + 2,
                        **box,
                    }

                    if vp_name == "1280x720":
                        page.screenshot(path=str(shot_dir / "qa_720p_t2_live.png"))

                        # C01: Default S1->S2 at p=50% in Mode B -> fire OFF, smelt=0.00, PASS
                        sha_b50 = canvas_sha16(page)
                        checks["c01_initial_t2_p50_zero_fire"] = {
                            "pass": (
                                "50%" in page.locator("#kpiProg").inner_text()
                                and "0.00 / OFF" == page.locator("#kpiFire").inner_text()
                                and "PASS" in page.locator("#kpiGate").inner_text()
                            ),
                            "sha16": sha_b50,
                        }

                        # C02: Switch to Mode A (Naive Alpha) at p=50% -> canvas differs from Mode B
                        page.click("#modeABtn")
                        page.wait_for_timeout(60)
                        sha_a50 = canvas_sha16(page)
                        checks["c02_mode_a_differs_from_b"] = {"pass": sha_a50 != sha_b50, "sha16": sha_a50}

                        # C03: Switch to Split A/B view
                        page.click("#modeSplitBtn")
                        page.wait_for_timeout(60)
                        page.screenshot(path=str(shot_dir / "qa_720p_t2_split.png"))
                        checks["c03_ab_split_view"] = {"pass": canvas_sha16(page) != sha_b50}

                        # Return to Mode B & C04: Bronze -> Iron retrofit to 100% -> foundry_s2_iron
                        page.click("#modeBBtn")
                        page.click("[data-seq='bronze_to_iron']")
                        page.click("#keyframeBtns button[data-p='100']")
                        page.wait_for_timeout(80)
                        sha_iron100 = canvas_sha16(page)
                        checks["c04_bronze_to_iron_100pct"] = {
                            "pass": (
                                page.locator("#kpiAsset").inner_text() == "foundry_s2_iron"
                                and "ON" in page.locator("#kpiFire").inner_text()
                            ),
                            "sha16": sha_iron100,
                        }

                        # C05: Static Era_Iron + S0 unbuilt -> MUST lock to foundry_s0_bare (zero spoiler!)
                        page.click("#eraIronBtn")
                        page.click("[data-static-stage='S0']")
                        page.wait_for_timeout(80)
                        sha_iron_s0 = canvas_sha16(page)
                        checks["c05_iron_era_unbuilt_s0_lock"] = {
                            "pass": (
                                page.locator("#kpiAsset").inner_text() == "foundry_s0_bare"
                                and "0.00 / OFF" == page.locator("#kpiFire").inner_text()
                                and "PASS" in page.locator("#kpiGate").inner_text()
                                and sha_iron_s0 != sha_iron100
                            ),
                            "sha16": sha_iron_s0,
                        }

                        # C06: Demolish S2->S1->S0 to 100% matches direct S0 SHA16 identically!
                        page.click("[data-seq='demolish_s2_s0']")
                        page.click("#keyframeBtns button[data-p='100']")
                        page.wait_for_timeout(80)
                        sha_demolish_s0 = canvas_sha16(page)
                        checks["c06_demolish_exact_s0_parity"] = {
                            "pass": sha_demolish_s0 == sha_iron_s0,
                            "direct_s0_sha16": sha_iron_s0,
                            "demolish_s0_sha16": sha_demolish_s0,
                        }

                        # C07: Fault 1 (era_iron_unbuilt_spoiler)
                        page.click("#fault1Btn")
                        page.wait_for_timeout(80)
                        page.screenshot(path=str(shot_dir / "qa_720p_fault1.png"))
                        checks["c07_fault1_iron_unbuilt_caught"] = {
                            "pass": (
                                "FAIL_CAUGHT ①" in page.locator("#kpiGate").inner_text()
                                and page.locator("#kpiAsset").inner_text() == "foundry_s2_iron"
                            ),
                        }

                        # C08: Fault 2 (t2_premature_fire_during_build)
                        page.click("#fault2Btn")
                        page.wait_for_timeout(80)
                        checks["c08_fault2_t2_midbuild_fire_caught"] = {
                            "pass": (
                                "FAIL_CAUGHT ②" in page.locator("#kpiGate").inner_text()
                                and "ON" in page.locator("#kpiFire").inner_text()
                            ),
                        }
                        page.click("#faultNoneBtn")

                        # C09: Tab 2 — Both text-free 720p24 MP4s load metadata & Resolver catches era_quantum_99 + null
                        page.click("#tabBtnVideo")
                        page.wait_for_timeout(350)
                        vid_info = page.evaluate(
                            """async () => {
                              const checkVid = (id) => new Promise((res) => {
                                const v = document.getElementById(id);
                                if (v.readyState >= 1) return res({ w: v.videoWidth, h: v.videoHeight, dur: Number(v.duration.toFixed(2)), err: v.error ? v.error.code : 0 });
                                v.addEventListener('loadedmetadata', () => res({ w: v.videoWidth, h: v.videoHeight, dur: Number(v.duration.toFixed(2)), err: 0 }), { once: true });
                                v.addEventListener('error', () => res({ w: 0, h: 0, dur: 0, err: v.error ? v.error.code : -1 }), { once: true });
                                v.load();
                              });
                              const [ab, era] = await Promise.all([checkVid('vidAB'), checkVid('vidEra')]);
                              return { ab, era };
                            }"""
                        )
                        page.locator("#sampleButtons button", has_text="ADV_ERA_QUANTUM_99").click()
                        page.wait_for_timeout(60)
                        q_status = page.locator("#resStatus").inner_text()
                        q_asset = page.locator("#resAsset").inner_text()
                        q_ro = page.locator("#resRo").inner_text()
                        page.screenshot(path=str(shot_dir / "qa_720p_tab2_video_resolver.png"))
                        page.click("#btnTestNull")
                        page.wait_for_timeout(60)
                        null_status = page.locator("#resStatus").inner_text()
                        checks["c09_tab2_videos_and_resolver"] = {
                            "pass": (
                                vid_info["ab"]["w"] == 1280 and vid_info["ab"]["h"] == 720 and vid_info["ab"]["err"] == 0
                                and vid_info["era"]["w"] == 1280 and vid_info["era"]["h"] == 720 and vid_info["era"]["err"] == 0
                                and q_status == "FALLBACK_S0_UNKNOWN_ERA"
                                and "foundry_s0_bare" in q_asset
                                and q_ro == "变异=0 / sim=0"
                                and null_status == "FALLBACK_S0_EMPTY_OR_NULL_INPUT"
                            ),
                            "videos": vid_info,
                            "q_status": q_status,
                            "null_status": null_status,
                        }

                        # C10: Tab 3 — All 3 boards & Cross-Era Cost Ledger loaded
                        page.click("#tabBtnBoards")
                        page.wait_for_timeout(200)
                        b_info = page.evaluate(
                            """() => {
                              const imgs = Array.from(document.querySelectorAll('#pane-boards img'));
                              const tbl = document.querySelector('#costLedgerWrap table');
                              return {
                                count: imgs.length,
                                allLoaded: imgs.every(i => i.complete && i.naturalWidth >= 1000),
                                widths: imgs.map(i => i.naturalWidth),
                                hasLedgerNums: tbl ? tbl.innerText.includes('12,312 B') && tbl.innerText.includes('119,572 B') && tbl.innerText.includes('113,837 B') : false,
                              };
                            }"""
                        )
                        checks["c10_tab3_boards_and_cost_ledger"] = {
                            "pass": b_info["count"] == 3 and b_info["allLoaded"] and b_info["hasLedgerNums"],
                            **b_info,
                        }
                    else:
                        page.screenshot(path=str(shot_dir / "qa_1080p_t2_live.png"))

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
        "schema": "starfire_t2_browser_qa_v1",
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
    (t2_dir / "data/t2_browser_qa.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--t2-dir", type=Path, default=Path("/home/antigravity/starfire_t2/exp_era_t2_growth"))
    ap.add_argument("--shot-dir", type=Path, default=Path("/tmp/t2_qa_shots"))
    args = ap.parse_args()
    res = run_qa(args.t2_dir, args.shot_dir)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    if not res["all_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
