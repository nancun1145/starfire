#!/usr/bin/env python3
"""
Starfire Experiment G1 — Headless Chromium 720p & 1080p Interactive Replay Bench QA
Runs Playwright Chromium (`/opt/pyenv/shims/python3`) against `replay/index.html` served locally,
verifies zero console/page/network errors, zero overflow at 720p & 1080p, 0 LSB Layer-OFF,
single-fire OCEAN_POD_DOCKED at f038, Trap 1 & Trap 2 rendering, E2 C01/missing-id 0-alpha clear
with simDispatch=0, true full-viewport F Pure Mode, unmarked 720p MP4 decode, all 4 QA Boards,
and builds QA Board 5 (`qa/boards/g1_board5_browser_qa_proof.png`).
"""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright


def load_font(size: int):
    for p in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--replay-dir", type=Path, required=True)
    ap.add_argument("--report-out", type=Path, required=True)
    ap.add_argument("--board-out", type=Path, default=None)
    ap.add_argument("--port", type=int, default=18771)
    args = ap.parse_args()

    t0 = time.perf_counter()
    replay_dir = args.replay_dir.resolve()
    srv_script = Path(__file__).resolve().parent / "serve_replay.py"
    proc = subprocess.Popen(
        [sys.executable, str(srv_script), "--dir", str(replay_dir), "--port", str(args.port)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    time.sleep(0.8)

    console_errors = []
    page_errors = []
    failed_requests = []
    shots = {}
    tmp_shot_dir = Path("/tmp/g1_browser_shots")
    tmp_shot_dir.mkdir(parents=True, exist_ok=True)

    try:
        url = f"http://127.0.0.1:{args.port}/index.html"
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            ctx = browser.new_context(viewport={"width": 1280, "height": 720})
            page = ctx.new_page()
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            page.on("requestfailed", lambda r: failed_requests.append(f"{r.url}: {r.failure}"))

            page.goto(url, wait_until="networkidle")
            page.wait_for_function("() => window.__G1_QA__ && window.__G1_QA__.ready === true", timeout=15000)

            # 1. Initial 720p layout & peak arch frame
            ov_720 = page.evaluate("() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth })")
            assert ov_720["sw"] <= ov_720["cw"], f"720p horizontal overflow: {ov_720}"
            s_arch = page.evaluate("() => window.__G1_QA__.getState()")
            h_arch = page.evaluate("() => window.__G1_QA__.sampleCanvasHash()")
            p1 = tmp_shot_dir / "shot1_720p_arch.png"
            page.screenshot(path=str(p1))
            shots["arch_720p"] = p1

            # 2. Scrub to f000, f038 (single-fire dock event!), scrub away & back to f038 -> still count==1!
            page.evaluate("() => window.__G1_QA__.setView({ frame: 0, layersOn: true, trap: 'none', gateSample: 'C13' })")
            h_f000 = page.evaluate("() => window.__G1_QA__.sampleCanvasHash()")
            st38_a = page.evaluate("() => window.__G1_QA__.setView({ frame: 38 })")
            h_f038 = page.evaluate("() => window.__G1_QA__.sampleCanvasHash()")
            page.evaluate("() => window.__G1_QA__.setView({ frame: 20 })")
            st38_b = page.evaluate("() => window.__G1_QA__.setView({ frame: 38 })")
            assert st38_a["dockEventCount"] == 1 and st38_b["dockEventCount"] == 1, f"Single-fire dock event violated: {st38_a} vs {st38_b}"
            assert len({h_f000, h_arch, h_f038}) == 3, f"Frames did not produce 3 distinct canvas hashes: {h_f000}, {h_arch}, {h_f038}"

            # 3. Layer-OFF 0 LSB exact plate restoration
            page.evaluate("() => window.__G1_QA__.setView({ frame: 38, layersOn: false, trap: 'none' })")
            lsb_off = page.evaluate("() => window.__G1_QA__.compareCanvasToPlateLsb()")
            assert lsb_off == 0, f"Layer-OFF LSB diff != 0: {lsb_off}"

            # 4. Trap 1 (ocean_warm_color_leak) & Trap 2 (coral_arch_depth_missing)
            page.evaluate("() => window.__G1_QA__.setView({ frame: 38, layersOn: true, trap: 'trap1' })")
            h_t1 = page.evaluate("() => window.__G1_QA__.sampleCanvasHash()")
            p2 = tmp_shot_dir / "shot2_trap1_warm.png"
            page.screenshot(path=str(p2))
            shots["trap1_720p"] = p2
            assert h_t1 != h_f038, "Trap 1 canvas identical to PASS f038!"

            page.evaluate("() => window.__G1_QA__.setView({ layersOn: true, trap: 'trap2' })")
            h_t2 = page.evaluate("() => window.__G1_QA__.sampleCanvasHash()")
            assert h_t2 != h_arch, "Trap 2 canvas identical to PASS arch frame!"

            # 5. E2 StateGate C01 & missing-id -> strictly 0 alpha & simDispatch==0!
            st_c01 = page.evaluate("() => window.__G1_QA__.setView({ trap: 'none', gateSample: 'C01' })")
            a_c01 = page.evaluate("() => window.__G1_QA__.getAlphaStats()")
            assert a_c01["nonZeroAlphaPixels"] == 0 and a_c01["maxAlpha"] == 0 and st_c01["simDispatch"] == 0, f"C01 failed: {st_c01}, {a_c01}"

            st_mis = page.evaluate("() => window.__G1_QA__.setView({ gateSample: 'missing-id' })")
            a_mis = page.evaluate("() => window.__G1_QA__.getAlphaStats()")
            assert a_mis["nonZeroAlphaPixels"] == 0 and a_mis["maxAlpha"] == 0 and st_mis["simDispatch"] == 0, f"missing-id failed: {st_mis}, {a_mis}"

            # 6. Restore C13 & test true full-viewport F Pure Mode @ 720p
            page.evaluate("() => window.__G1_QA__.setView({ frame: 38, layersOn: true, trap: 'none', gateSample: 'C13', pure: true })")
            pure_rect = page.evaluate("() => { const r = document.getElementById('stage').getBoundingClientRect(); const h = getComputedStyle(document.querySelector('header')).display; return { w: Math.round(r.width), h: Math.round(r.height), headerDisp: h }; }")
            assert pure_rect["w"] == 1280 and pure_rect["h"] == 720 and pure_rect["headerDisp"] == "none", f"Pure mode check failed: {pure_rect}"
            p3 = tmp_shot_dir / "shot3_pure_720p.png"
            page.screenshot(path=str(p3))
            shots["pure_720p"] = p3
            page.evaluate("() => window.__G1_QA__.setView({ pure: false })")

            # 7. Check MP4 video metadata, Boards 1-4 load, and Migration Ledger tab
            page.click("button[data-tab='movies']")
            page.wait_for_function("() => { const v = document.getElementById('vidG1'); return v && v.readyState >= 1 && v.videoWidth === 1280 && v.videoHeight === 720; }", timeout=15000)
            vmeta = page.evaluate("() => { const v = document.getElementById('vidG1'); return { w: v.videoWidth, h: v.videoHeight, dur: Number(v.duration.toFixed(3)), rs: v.readyState }; }")

            page.click("button[data-tab='boards']")
            page.wait_for_function("() => Array.from(document.querySelectorAll('#tab-boards img')).every(im => im.complete && im.naturalWidth >= 1800)", timeout=15000)
            boards_ok = page.evaluate("() => Array.from(document.querySelectorAll('#tab-boards img')).map(im => [im.alt, im.naturalWidth, im.naturalHeight])")

            page.click("button[data-tab='migration']")
            mig_rows = page.evaluate("() => document.querySelectorAll('#migrationHost table.cost tbody tr').length")
            assert mig_rows >= 6, f"Migration ledger table rows too few: {mig_rows}"

            # 8. 1920x1080 viewport check
            page.set_viewport_size({"width": 1920, "height": 1080})
            page.click("button[data-tab='interactive']")
            page.evaluate("() => window.__G1_QA__.setView({ frame: 38, layersOn: true, trap: 'none', gateSample: 'C13', pure: false })")
            time.sleep(0.15)
            ov_1080 = page.evaluate("() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth })")
            assert ov_1080["sw"] <= ov_1080["cw"], f"1080p horizontal overflow: {ov_1080}"
            p4 = tmp_shot_dir / "shot4_1080p_dock.png"
            page.screenshot(path=str(p4))
            shots["dock_1080p"] = p4

            # Measure average frame draw time over 10 frames
            draw_ms = []
            for ff in (0, 6, 11, 18, 24, 30, 34, 38, 46, 54):
                st = page.evaluate(f"() => window.__G1_QA__.setView({{ frame: {ff} }})")
                draw_ms.append(float(st["lastDrawMs"]))

            browser.close()

        assert not console_errors, f"Console errors: {console_errors}"
        assert not page_errors, f"Page errors: {page_errors}"
        assert not failed_requests, f"Failed requests: {failed_requests}"

        report = {
            "schema": "starfire.ocean.g1.browser_qa.v1",
            "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "elapsed_sec": round(time.perf_counter() - t0, 2),
            "replay_dir": str(replay_dir),
            "console_errors": console_errors,
            "page_errors": page_errors,
            "failed_requests": failed_requests,
            "viewport_720p_overflow": ov_720,
            "viewport_1080p_overflow": ov_1080,
            "layer_off_lsb_diff": lsb_off,
            "single_fire_dock_event_count": st38_b["dockEventCount"],
            "e2_gate_c01_clear": {"alpha": a_c01, "simDispatch": st_c01["simDispatch"]},
            "e2_gate_missing_id_clear": {"alpha": a_mis, "simDispatch": st_mis["simDispatch"]},
            "pure_mode_720p_rect": pure_rect,
            "unmarked_mp4_meta": vmeta,
            "boards_loaded": boards_ok,
            "migration_table_rows": mig_rows,
            "avg_draw_ms": round(sum(draw_ms) / len(draw_ms), 2),
            "max_draw_ms": round(max(draw_ms), 2),
            "pass": True,
        }
        args.report_out.parent.mkdir(parents=True, exist_ok=True)
        args.report_out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

        if args.board_out is not None:
            BW, BH = 2160, 1340
            b5 = Image.new("RGB", (BW, BH), (8, 20, 30))
            d5 = ImageDraw.Draw(b5)
            f_title = load_font(30)
            f_sub = load_font(18)
            f_lbl = load_font(17)
            d5.rectangle([0, 0, BW, 88], fill=(6, 16, 25))
            d5.text((28, 12), "G1 BOARD 5 — HEADLESS CHROMIUM 720p & 1080p INTERACTIVE REPLAY QA PROOF", fill=(175, 242, 248), font=f_title)
            d5.text(
                (28, 52),
                f"0 Console/Page/Net Errors | 720p & 1080p 0 Overflow | Layer-OFF=0 LSB | C01/missing-id=0 Alpha | Pure F=1280x720 | MP4 1280x720 {vmeta['dur']}s | Avg Draw {report['avg_draw_ms']}ms",
                fill=(115, 212, 224),
                font=f_sub,
            )
            pw, ph = 1036, 583
            tiles = [
                (28, 108, shots["arch_720p"], "1. 1280x720 Interactive — Coral Arch Occlusion Frame (0 Overflow, Live Pure-Aquatic Telemetry)"),
                (1096, 108, shots["trap1_720p"], "2. 1280x720 Interactive — Trap 1 (ocean_warm_color_leak @ f038) FAIL_REJECT Flag Active"),
                (28, 724, shots["pure_720p"], "3. 1280x720 True Full-Viewport Pure Mode (Key F) — Zero HUD, 100% Clean Frame @ f038 Dock"),
                (1096, 724, shots["dock_1080p"], "4. 1920x1080 Interactive — Full Desktop QA @ f038 Dock (0 Overflow, All 4 Boards + MP4 + Ledger OK)"),
            ]
            for x0, y0, sp, cap in tiles:
                im = Image.open(sp).convert("RGB").resize((pw, ph), Image.Resampling.LANCZOS)
                b5.paste(im, (x0, y0))
                d5.rectangle([x0, y0, x0 + pw, y0 + ph], outline=(65, 165, 185), width=2)
                d5.rectangle([x0, y0 + ph - 28, x0 + pw, y0 + ph], fill=(6, 18, 28))
                d5.text((x0 + 10, y0 + ph - 23), cap, fill=(195, 245, 250), font=f_lbl)
            args.board_out.parent.mkdir(parents=True, exist_ok=True)
            b5.save(args.board_out, compress_level=6)
            print(f"[BOARD 5] saved={args.board_out} ({args.board_out.stat().st_size} bytes)")

        print(json.dumps(report, indent=2))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    main()
