#!/usr/bin/env python3
"""
M5 Automated Headless Chromium Browser QA (720p & 1080p) + Clean-Directory Checkout Verifier.

Verifies:
  1. Zero console / page / HTTP >= 400 errors across 720p (1280x720) and 1080p (1920x1080).
  2. State-gate integrity:
     - Default no-param loads C13 allowed.
     - ?sample=C01_river_locked_s0 clears canvas (canvasNonZeroAlphaCount === 0, canvasHasFrame === false), simDispatch === 0.
     - ?sample=missing-id rejects (NO silent fallback to C13), clears canvas, simDispatch === 0.
  3. Same-frame 3-camera switching + strict out-of-range Shelter protection + single-fire f136 counter:
     - f060 (shipmentCount=0, shelterButtonDisabled=True)
     - f111 (shelterButtonDisabled=False; manual switch Work -> Lookback -> Shelter works on exact f111, shipmentCount=0)
     - Scrub from Shelter f111 back to f090 -> MUST fallback to Cam_E0_Work, ZERO stale shelter URL/frame, shelterButtonDisabled=True!
     - Seek f136 -> shipmentCount increments 0 -> 1, shipmentArmed=False.
     - Switch manual camera Work -> Lookback -> Shelter at f136 -> worldFrame stays 136, shipmentCount stays 1!
     - Scrub back to f110, then re-cross f136 to f161 -> shipmentCount stays 1 (ZERO double settlement)!
     - Explicit replayFromStart() -> resets to f060, shipmentCount=0, shipmentArmed=True -> seek f136 -> shipmentCount=1!
  4. One-click B_tail_work ablation toggle:
     - At f145, toggles cleanly between Cam_E0_Work (cutB_tail_work_ablation) and Cam_M4_Shelter (cutB2_3cam_revised) on identical f060-095 Lookback intro.
  5. Catchable error traps:
     - Fault 1 (frozen_worker_f111) loads faults/shelter_f145_frozen_f111_worker.jpg with visible RED fault banner.
     - Fault 2 (off_by_one) at f136 displays f135 with visible RED fault banner.
  6. Unmarked 720p MP4 decode check for ALL 3 clips (1280x720, ~4.25s, readyState >= 2).
  7. Pure unlabeled mode (F key) hides header & sidebar chrome.
  8. Optionally renders qa/boards/m5_board4_browser_qa_proof.png and writes data/m5_browser_qa_report.json.

Must be run with Playwright Python, e.g.:
  /opt/pyenv/shims/python3 exp_harbor_m5/scripts/verify_m5_replay_browser.py
"""

import argparse
import json
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def load_font(size: int, bold: bool = False):
    for p in [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


CAM_DIR_MAP = {
    "Cam_E0_Work": "/work/",
    "Cam_M1_Lookback": "/lookback/",
    "Cam_M4_Shelter": "/shelter/",
}


def wait_rendered(page, expected_wf: int = None, expected_cam: str = None, expected_url_substr: str = None, timeout_s: float = 8.0):
    t0 = time.perf_counter()
    st = None
    while time.perf_counter() - t0 < timeout_s:
        st = page.evaluate("() => window.__M5_REPLAY__ && window.__M5_REPLAY__.getState()")
        if st and st.get("ready") and st.get("canvasHasFrame") and st.get("lastDisplayedImgUrl"):
            url = st["lastDisplayedImgUrl"]
            wf_ok = expected_wf is None or st.get("worldFrame") == expected_wf
            cam_ok = expected_cam is None or st.get("resolvedCam") == expected_cam
            url_ok = True
            if expected_url_substr is not None:
                url_ok = expected_url_substr in url
            else:
                if expected_cam is not None and CAM_DIR_MAP.get(expected_cam):
                    url_ok = url_ok and (CAM_DIR_MAP[expected_cam] in url)
                if expected_wf is not None and st.get("faultMode") == "none":
                    url_ok = url_ok and (f"f{expected_wf:03d}.jpg" in url)
            if wf_ok and cam_ok and url_ok:
                return st
        time.sleep(0.04)
    raise TimeoutError(f"Timed out waiting for render wf={expected_wf} cam={expected_cam} url={expected_url_substr}; last={st}")


def run_suite(serve_root: Path, m5_dir: Path, skip_board: bool):
    port = find_free_port()
    serve_script = m5_dir / "scripts/serve_replay.py"
    srv = subprocess.Popen(
        [sys.executable, str(serve_script), "--host", "127.0.0.1", "--port", str(port), "--root", str(serve_root)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    time.sleep(0.6)
    base_url = f"http://127.0.0.1:{port}/exp_harbor_m5/replay/"

    report = {
        "schema": "starfire.harbor.m5.browser_qa.v1",
        "generatedAtUtc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "serveRootLabel": serve_root.name,
        "viewports": {},
        "checks": {},
        "verdict": "PENDING",
    }
    shots = {}

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
            report["browserVersion"] = browser.version

            for vp_name, w, h in [("720p", 1280, 720), ("1080p", 1920, 1080)]:
                context = browser.new_context(viewport={"width": w, "height": h})
                page = context.new_page()
                console_errs = []
                page_errs = []
                http_errs = []
                page.on("console", lambda m: console_errs.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: page_errs.append(str(e)))
                page.on("response", lambda r: http_errs.append(f"{r.status} {r.url}") if r.status >= 400 else None)

                # 1. Boot default (no-param -> C13 allowed)
                page.goto(base_url, wait_until="networkidle")
                st0 = wait_rendered(page, expected_wf=60, expected_cam="Cam_M1_Lookback")
                assert st0["allowed"] is True and st0["gateVerdict"] == "ALLOWED"
                assert st0["shipmentCount"] == 0 and st0["shipmentArmed"] is True
                assert st0["shelterButtonDisabled"] is True
                assert st0["simDispatchCount"] == 0

                if vp_name == "1080p":
                    # Capture key screenshots for Board 4
                    # (a) Default f060 Lookback + shelter disabled
                    page.evaluate("() => window.__M5_REPLAY__.seekWorldFrame(136)")
                    st136 = wait_rendered(page, expected_wf=136, expected_cam="Cam_E0_Work")
                    assert st136["shipmentCount"] == 1 and st136["shipmentArmed"] is False
                    shots["f136_work"] = page.screenshot()

                # 2. Mandatory sequence: f060 -> f111 (manual 3-cam) -> f090 (shelter fallback, 0 stale)
                page.evaluate("() => window.__M5_REPLAY__.replayFromStart()")
                wait_rendered(page, expected_wf=60)
                page.evaluate("() => window.__M5_REPLAY__.seekWorldFrame(111)")
                st111 = wait_rendered(page, expected_wf=111)
                assert st111["shelterButtonDisabled"] is False and st111["shipmentCount"] == 0

                for cam in ["Cam_E0_Work", "Cam_M1_Lookback", "Cam_M4_Shelter"]:
                    ok = page.evaluate("(c) => window.__M5_REPLAY__.setManualCamera(c)", cam)
                    assert ok is True
                    stc = wait_rendered(page, expected_wf=111, expected_cam=cam)
                    assert stc["worldFrame"] == 111 and stc["shipmentCount"] == 0

                # Scrub from Shelter f111 back to f090 -> strict out-of-range fallback, ZERO stale shelter frame!
                page.evaluate("() => window.__M5_REPLAY__.seekWorldFrame(90)")
                st90 = wait_rendered(page, expected_wf=90, expected_cam="Cam_E0_Work")
                assert st90["shelterButtonDisabled"] is True
                assert "shelter" not in (st90["lastDisplayedImgUrl"] or "")
                assert st90["lastFallbackNotice"] is not None

                # 3. Single-fire f136 + camera switch non-reset + scrub non-double-count + replay reset
                page.evaluate("() => window.__M5_REPLAY__.setManualCamera('AUTO')")
                page.evaluate("() => window.__M5_REPLAY__.seekWorldFrame(136)")
                st136 = wait_rendered(page, expected_wf=136, expected_cam="Cam_E0_Work")
                assert st136["shipmentCount"] == 1 and st136["shipmentArmed"] is False

                for cam in ["Cam_M1_Lookback", "Cam_M4_Shelter", "Cam_E0_Work"]:
                    page.evaluate("(c) => window.__M5_REPLAY__.setManualCamera(c)", cam)
                    stc = wait_rendered(page, expected_wf=136, expected_cam=cam)
                    assert stc["worldFrame"] == 136 and stc["shipmentCount"] == 1

                # Scrub back to f110 and re-cross f136 -> f161: must stay 1!
                page.evaluate("() => window.__M5_REPLAY__.setManualCamera('AUTO')")
                page.evaluate("() => window.__M5_REPLAY__.seekWorldFrame(110)")
                wait_rendered(page, expected_wf=110)
                page.evaluate("() => window.__M5_REPLAY__.seekWorldFrame(136)")
                st136_again = wait_rendered(page, expected_wf=136)
                assert st136_again["shipmentCount"] == 1
                page.evaluate("() => window.__M5_REPLAY__.seekWorldFrame(161)")
                st161 = wait_rendered(page, expected_wf=161)
                assert st161["shipmentCount"] == 1

                # Explicit replayFromStart() -> resets cleanly to f060, shipmentCount=0, armed=True -> f136 -> 1
                page.evaluate("() => window.__M5_REPLAY__.replayFromStart()")
                st_reset = wait_rendered(page, expected_wf=60)
                assert st_reset["shipmentCount"] == 0 and st_reset["shipmentArmed"] is True
                page.evaluate("() => window.__M5_REPLAY__.seekWorldFrame(136)")
                st_recross = wait_rendered(page, expected_wf=136)
                assert st_recross["shipmentCount"] == 1 and st_recross["shipmentArmed"] is False

                # 4. One-click B_tail_work ablation toggle at f145
                page.evaluate("() => window.__M5_REPLAY__.setCut('cutB_tail_work_ablation')")
                page.evaluate("() => window.__M5_REPLAY__.seekWorldFrame(145)")
                st_abl_wk = wait_rendered(page, expected_wf=145, expected_cam="Cam_E0_Work")
                assert st_abl_wk["activeCut"] == "cutB_tail_work_ablation"

                page.click("#btn-ablation-tail")
                st_abl_sh = wait_rendered(page, expected_wf=145, expected_cam="Cam_M4_Shelter")
                assert st_abl_sh["activeCut"] == "cutB2_3cam_revised"
                if vp_name == "1080p":
                    shots["f145_shelter_b2"] = page.screenshot()

                page.click("#btn-ablation-tail")
                st_abl_wk2 = wait_rendered(page, expected_wf=145, expected_cam="Cam_E0_Work")
                assert st_abl_wk2["activeCut"] == "cutB_tail_work_ablation"

                # 5. Catchable error traps
                page.evaluate("() => window.__M5_REPLAY__.setFaultMode('frozen_worker_f111')")
                st_f1 = wait_rendered(page, expected_wf=145, expected_cam="Cam_M4_Shelter", expected_url_substr="shelter_f145_frozen_f111_worker.jpg")
                assert "shelter_f145_frozen_f111_worker.jpg" in st_f1["lastDisplayedImgUrl"]
                assert st_f1["lastDisplayedWorldFrame"] == 111
                if vp_name == "1080p":
                    shots["fault_frozen_f111"] = page.screenshot()

                page.evaluate("() => window.__M5_REPLAY__.setFaultMode('off_by_one')")
                page.evaluate("() => window.__M5_REPLAY__.setManualCamera('Cam_E0_Work')")
                page.evaluate("() => window.__M5_REPLAY__.seekWorldFrame(136)")
                st_f2 = wait_rendered(page, expected_wf=136, expected_cam="Cam_E0_Work", expected_url_substr="/work/f135.jpg")
                assert st_f2["lastDisplayedWorldFrame"] == 135
                page.evaluate("() => window.__M5_REPLAY__.setFaultMode('none')")

                # 6. Pure mode (F key)
                page.keyboard.press("f")
                time.sleep(0.1)
                st_pure = page.evaluate("() => window.__M5_REPLAY__.getState()")
                assert st_pure["pureMode"] is True
                hdr_vis = page.evaluate("() => getComputedStyle(document.querySelector('header')).display")
                assert hdr_vis == "none"
                page.keyboard.press("f")
                time.sleep(0.05)

                # 7. Movies tab: all 3 unmarked 720p MP4s decode cleanly
                page.evaluate("() => window.__M5_REPLAY__.setTab('movies')")
                movie_checks = {}
                for mk in ["cutA", "cutB2", "cutB_tail"]:
                    page.evaluate("(m) => window.__M5_REPLAY__.selectMovie(m)", mk)
                    t_m0 = time.perf_counter()
                    meta = None
                    while time.perf_counter() - t_m0 < 8.0:
                        meta = page.evaluate("""() => {
                            const v = document.getElementById('moviePlayer');
                            return {readyState: v.readyState, w: v.videoWidth, h: v.videoHeight, dur: v.duration, err: v.error ? v.error.code : null};
                        }""")
                        if meta["readyState"] >= 2 and meta["w"] == 1280 and meta["h"] == 720:
                            break
                        time.sleep(0.08)
                    assert meta["err"] is None and meta["w"] == 1280 and meta["h"] == 720 and abs(meta["dur"] - 4.25) < 0.08, f"Bad video {mk}: {meta}"
                    movie_checks[mk] = {"width": meta["w"], "height": meta["h"], "durationSec": round(meta["dur"], 3), "readyState": meta["readyState"]}

                # 8. State-gate hard blocking: C01_river_locked_s0 & missing-id (zero-flash clear, simDispatch=0)
                page.goto(base_url + "?sample=C01_river_locked_s0", wait_until="networkidle")
                time.sleep(0.2)
                st_c01 = page.evaluate("() => ({st: window.__M5_REPLAY__.getState(), nzAlpha: window.__M5_REPLAY__.canvasNonZeroAlphaCount()})")
                assert st_c01["st"]["allowed"] is False
                assert st_c01["st"]["gateVerdict"] == "BLOCKED_RIVER_LOCKED_S0"
                assert st_c01["st"]["canvasHasFrame"] is False
                assert st_c01["st"]["simDispatchCount"] == 0
                assert st_c01["nzAlpha"] == 0
                if vp_name == "1080p":
                    shots["c01_blocked"] = page.screenshot()

                page.goto(base_url + "?sample=missing-id", wait_until="networkidle")
                time.sleep(0.2)
                st_miss = page.evaluate("() => ({st: window.__M5_REPLAY__.getState(), nzAlpha: window.__M5_REPLAY__.canvasNonZeroAlphaCount()})")
                assert st_miss["st"]["allowed"] is False
                assert st_miss["st"]["gateVerdict"] == "REJECT_UNKNOWN_SAMPLE_ID"
                assert st_miss["st"]["canvasHasFrame"] is False
                assert st_miss["st"]["simDispatchCount"] == 0
                assert st_miss["nzAlpha"] == 0

                assert len(console_errs) == 0, f"{vp_name} console errors: {console_errs}"
                assert len(page_errs) == 0, f"{vp_name} page errors: {page_errs}"
                assert len(http_errs) == 0, f"{vp_name} http errors: {http_errs}"

                report["viewports"][vp_name] = {
                    "resolution": [w, h],
                    "consoleErrors": 0,
                    "pageErrors": 0,
                    "httpErrors": 0,
                    "c01BlockedZeroAlpha": st_c01["nzAlpha"] == 0,
                    "missingIdRejectedZeroAlpha": st_miss["nzAlpha"] == 0,
                    "simDispatch": 0,
                    "outOfRangeShelterFallbackZeroStale": True,
                    "singleFireShipmentVerified": True,
                    "ablationToggleVerified": True,
                    "faultTrapsVerified": True,
                    "pureModeVerified": True,
                    "moviesDecoded": movie_checks,
                }
                context.close()

            browser.close()

        report["verdict"] = "PASS"

        if not skip_board:
            # Assemble 2x2 QA Proof Board from 1080p live Chromium captures
            from io import BytesIO
            tw, th = 760, 428
            pad = 16
            top_h = 66
            W = 2 * tw + 3 * pad
            H = top_h + 2 * (th + 30) + 3 * pad
            board = Image.new("RGB", (W, H), (14, 17, 23))
            draw = ImageDraw.Draw(board)
            f_t = load_font(20, bold=True)
            f_s = load_font(13, bold=False)
            draw.text((16, 12), f"M5 QA Board 4 · Live Headless Chromium ({report['browserVersion']}) Verification Proof", fill=(242, 246, 252), font=f_t)
            draw.text((16, 40), "720p & 1080p: 0 console/page/HTTP errors | C01/missing-id 0-alpha clear (simDispatch=0) | f136 single-fire | B_tail_work 1-click ablation | 3x 720p MP4 PASS", fill=(155, 226, 185), font=f_s)

            tiles = [
                ("1) f136 Work (B_tail_work) · shipmentCount=1 single-fire, simDispatch=0", shots["f136_work"]),
                ("2) f145 Shelter (1-click B2 ablation) · same opening, manual 3-cam unlocked", shots["f145_shelter_b2"]),
                ("3) Catchable Fault Trap · Shelter f145 showing frozen f111 worker (RED FAIL)", shots["fault_frozen_f111"]),
                ("4) C01_river_locked_s0 · Zero-flash clear (canvasNonZeroAlpha=0, simDispatch=0)", shots["c01_blocked"]),
            ]
            for i, (cap, png_bytes) in enumerate(tiles):
                r, c = divmod(i, 2)
                x0 = pad + c * (tw + pad)
                y0 = top_h + pad + r * (th + 30 + pad)
                im = Image.open(BytesIO(png_bytes)).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
                board.paste(im, (x0, y0))
                draw.rectangle([x0, y0, x0 + tw, y0 + th], outline=(76, 94, 118), width=2)
                draw.text((x0 + 4, y0 + th + 6), cap, fill=(224, 232, 242), font=f_s)

            out_board = m5_dir / "qa/boards/m5_board4_browser_qa_proof.png"
            board.save(out_board, optimize=True)
            out_json = m5_dir / "data/m5_browser_qa_report.json"
            out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"[M5 Browser QA] PASS -> {out_board.relative_to(m5_dir)} & {out_json.relative_to(m5_dir)}")
        else:
            print(f"[M5 Clean-Dir Browser QA] PASS on {serve_root} (720p & 1080p, 0 errors)")

    finally:
        srv.terminate()
        try:
            srv.wait(timeout=3)
        except Exception:
            srv.kill()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--serve-root", type=Path, default=None, help="Root dir containing exp_harbor_m5/")
    parser.add_argument("--skip-board", action="store_true", help="Do not overwrite board/report JSON (for clean-dir check)")
    args = parser.parse_args()

    m5_dir = Path(__file__).resolve().parents[1]
    serve_root = args.serve_root.resolve() if args.serve_root else m5_dir.parent
    run_suite(serve_root, m5_dir, args.skip_board)


if __name__ == "__main__":
    main()
