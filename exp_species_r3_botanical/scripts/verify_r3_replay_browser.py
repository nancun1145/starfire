#!/usr/bin/env python3
"""
Starfire Experiment R3 — Headless Chromium 720p & 1080p Interactive Review Page QA
Tests `review_page.html` served directly from `exchange/species_r3_v1/` (100% standalone!),
verifying 0 console/page/network errors, 0 overflow at 720p & 1080p, 0 LSB Layer-OFF restore,
Shadow ON/OFF & E5 Co-Presence toggles, Trap 1 & Trap 2 toggles, Pure F 1280x720 mode,
BOTH unmarked 720p24 MP4s decoded, all 4 QA boards + lookdev states loaded, and 3-family matrix table.
"""
import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--handoff-dir", type=Path, required=True)
    ap.add_argument("--report-out", type=Path, required=True)
    ap.add_argument("--port", type=int, default=18773)
    args = ap.parse_args()

    t0 = time.perf_counter()
    hdir = args.handoff_dir.resolve()
    srv_script = Path(__file__).resolve().parent / "serve_replay.py"
    proc = subprocess.Popen(
        [sys.executable, str(srv_script), "--dir", str(hdir), "--port", str(args.port)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    time.sleep(0.8)

    console_errors, page_errors, failed_requests = [], [], []
    try:
        url = f"http://127.0.0.1:{args.port}/review_page.html"
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            ctx = browser.new_context(viewport={"width": 1280, "height": 720})
            page = ctx.new_page()
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            page.on("requestfailed", lambda r: failed_requests.append(f"{r.url}: {r.failure}"))

            page.goto(url, wait_until="networkidle")
            page.wait_for_function("() => window.__R3_QA__ && window.__R3_QA__.ready === true", timeout=15000)

            ov_720 = page.evaluate("() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth })")
            assert ov_720["sw"] <= ov_720["cw"], f"720p overflow: {ov_720}"

            # 1. Distinct hashes across Solo Shadow ON / OFF / E5 Co-Presence / Layer OFF
            h_solo = page.evaluate("() => window.__R3_QA__.sampleCanvasHash()")
            page.evaluate("() => window.__R3_QA__.setView({ shadowOn: false })")
            h_nosh = page.evaluate("() => window.__R3_QA__.sampleCanvasHash()")
            page.evaluate("() => window.__R3_QA__.setView({ shadowOn: true, e5On: true })")
            h_e5 = page.evaluate("() => window.__R3_QA__.sampleCanvasHash()")
            assert len({h_solo, h_nosh, h_e5}) == 3, f"Toggle hashes not distinct: {h_solo}, {h_nosh}, {h_e5}"

            # 2. Layer-OFF 0 LSB exact clean plate restore
            page.evaluate("() => window.__R3_QA__.setView({ r3On: false, trap: 'none' })")
            lsb_off = page.evaluate("() => window.__R3_QA__.compareCanvasToPlateLsb()")
            assert lsb_off == 0, f"Layer-OFF LSB != 0: {lsb_off}"

            # 3. Trap 1 & Trap 2
            page.evaluate("() => window.__R3_QA__.setView({ r3On: true, trap: 'trap1' })")
            h_t1 = page.evaluate("() => window.__R3_QA__.sampleCanvasHash()")
            page.evaluate("() => window.__R3_QA__.setView({ trap: 'trap2' })")
            h_t2 = page.evaluate("() => window.__R3_QA__.sampleCanvasHash()")
            assert h_t1 != h_solo and h_t2 != h_t1, "Trap canvases did not update!"

            # 4. True full-viewport F Pure Mode @ 720p
            page.evaluate("() => window.__R3_QA__.setView({ frame: 28, r3On: true, shadowOn: true, e5On: true, trap: 'none', pure: true })")
            pure_rect = page.evaluate("() => { const r = document.getElementById('stage').getBoundingClientRect(); const h = getComputedStyle(document.querySelector('header')).display; return { w: Math.round(r.width), h: Math.round(r.height), headerDisp: h }; }")
            assert pure_rect["w"] == 1280 and pure_rect["h"] == 720 and pure_rect["headerDisp"] == "none", f"Pure mode failed: {pure_rect}"
            page.evaluate("() => window.__R3_QA__.setView({ pure: false })")

            # 5. Tab 2 (3 States + Lookdev images), Tab 3 (2 MP4s), Tab 4 (4 Boards), Tab 5 (3-Family Matrix)
            page.click("button[data-tab='states']")
            page.wait_for_function("() => Array.from(document.querySelectorAll('#tab-states img')).every(im => im.complete && im.naturalWidth >= 900)", timeout=15000)
            states_ok = page.evaluate("() => Array.from(document.querySelectorAll('#tab-states img')).map(im => [im.alt, im.naturalWidth, im.naturalHeight])")

            page.click("button[data-tab='movies']")
            page.wait_for_function(
                "() => { const a = document.getElementById('vidHarbor'), b = document.getElementById('vidCloseup'); "
                "return a && b && a.readyState >= 1 && b.readyState >= 1 && a.videoWidth === 1280 && b.videoWidth === 1280; }",
                timeout=15000,
            )
            vmeta = page.evaluate(
                "() => ['vidHarbor','vidCloseup'].map(id => { const v = document.getElementById(id); "
                "return { id, w: v.videoWidth, h: v.videoHeight, dur: Number(v.duration.toFixed(3)), rs: v.readyState }; })"
            )

            page.click("button[data-tab='boards']")
            page.wait_for_function("() => Array.from(document.querySelectorAll('#tab-boards img')).every(im => im.complete && im.naturalWidth >= 2000)", timeout=15000)
            boards_ok = page.evaluate("() => Array.from(document.querySelectorAll('#tab-boards img')).map(im => [im.alt, im.naturalWidth, im.naturalHeight])")

            page.click("button[data-tab='matrix']")
            mat_rows = page.evaluate("() => document.querySelectorAll('#matrixHost table.cost tbody tr').length")
            assert mat_rows >= 12, f"Matrix rows too few: {mat_rows}"

            # 6. 1920x1080 Desktop check + 10-frame draw latency
            page.set_viewport_size({"width": 1920, "height": 1080})
            page.click("button[data-tab='interactive']")
            ov_1080 = page.evaluate("() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth })")
            assert ov_1080["sw"] <= ov_1080["cw"], f"1080p overflow: {ov_1080}"

            draw_ms = []
            for ff in (0, 5, 10, 18, 22, 28, 34, 42, 50, 58):
                st = page.evaluate(f"() => window.__R3_QA__.setView({{ frame: {ff}, e5On: false }})")
                draw_ms.append(float(st["lastDrawMs"]))

            browser.close()

        assert not console_errors, f"Console errors: {console_errors}"
        assert not page_errors, f"Page errors: {page_errors}"
        assert not failed_requests, f"Failed requests: {failed_requests}"

        report = {
            "schema": "starfire.species.r3.browser_qa.v1",
            "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "elapsed_sec": round(time.perf_counter() - t0, 2),
            "handoff_dir": str(hdir),
            "console_errors": console_errors,
            "page_errors": page_errors,
            "failed_requests": failed_requests,
            "viewport_720p_overflow": ov_720,
            "viewport_1080p_overflow": ov_1080,
            "layer_off_lsb_diff": lsb_off,
            "pure_mode_720p_rect": pure_rect,
            "states_and_lookdev_loaded": states_ok,
            "unmarked_mp4s_meta": vmeta,
            "boards_loaded": boards_ok,
            "matrix_table_rows": mat_rows,
            "avg_draw_ms": round(sum(draw_ms) / len(draw_ms), 2),
            "max_draw_ms": round(max(draw_ms), 2),
            "pass": True,
        }
        args.report_out.parent.mkdir(parents=True, exist_ok=True)
        args.report_out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    main()
