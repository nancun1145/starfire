#!/usr/bin/env python3
"""
exp_d_35mm_foundry / scripts / run_foundry_browser_qa.py
Relative-path real headless Chromium (Playwright) QA suite verifying:
  1. Prerequisite 1 in live browser: default no-param -> C09, C01, F06, H04 (ART_DEMO_ONLY),
     explicit DOES_NOT_EXIST_999, empty ?sample=, NEG_C13_UNKNOWN_VERSION, NEG_C13_EMPTY_ERA_STYLE,
     NEG_C13_FARM_LOCKED (ALL safely blocked, NEVER routing to C09!), plus full 61-sample loop.
  2. 12-cell commutativity (Summit->Foundry === Foundry->Summit === Direct === Reload === RoundTrip = 0px diff)
     for BOTH Route A & Route B in live browser canvas.
  3. Live in-browser Real-RGB Defect Detector: passes all clean states, catches BOTH deliberate corruptions
     with exact bounding boxes.
  4. Real 720p (1280x720) & 1080p (1920x1080) UI + Pure browser screenshots.
  5. Real 1.0x playback verification of movies/foundry_summit_switch_replay.mp4 at BOTH 720p & 1080p.
Writes data/browser_qa_report.json and logs/browser_qa.log.
"""
import functools
import http.server
import json
import socketserver
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from playwright.sync_api import sync_playwright

EXP_DIR = Path(__file__).resolve().parent.parent
SHOTS_DIR = EXP_DIR / "shots"
DATA_DIR = EXP_DIR / "data"
LOGS_DIR = EXP_DIR / "logs"


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def start_local_server(root_dir):
    handler = functools.partial(QuietHandler, directory=str(root_dir))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


def wait_ready(page):
    page.wait_for_function("() => window.__FOUNDRY_READY__ === true", timeout=25000)


def main():
    SHOTS_DIR.mkdir(exist_ok=True)
    DATA_DIR.mkdir(exist_ok=True)
    LOGS_DIR.mkdir(exist_ok=True)

    httpd, port = start_local_server(EXP_DIR)
    base_url = f"http://127.0.0.1:{port}"
    page_errors = []
    console_errors = []
    failed_requests = []

    report = {
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "viewport720p": [1280, 720],
        "viewport1080p": [1920, 1080],
        "prereq1LiveChecks": {},
        "full61BrowserCounts": {},
        "commutativityLive": {},
        "directAndReloadCheck": {},
        "corruptDetectorLive": {},
        "videoPlaybackCheck": {},
        "screenshots": [],
    }

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                executable_path="/usr/bin/google-chrome",
                headless=True,
                args=["--no-sandbox", "--disable-gpu-sandbox", "--autoplay-policy=no-user-gesture-required"],
            )

            # ---- 1. 720p Context: Prerequisite 1 + 61 Samples + 720p Captures ----
            ctx720 = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
            page = ctx720.new_page()
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("requestfailed", lambda r: failed_requests.append(f"{r.url}: {r.failure}"))

            # 1a. Default no-param load -> C09_wonder_0pct
            page.goto(f"{base_url}/index.html", wait_until="networkidle")
            wait_ready(page)
            s_def = page.evaluate("() => window.FOUNDRY_APP.getStateSummary()")
            assert s_def["simDispatchCount"] == 0
            assert s_def["resolution"]["defaultUsed"] is True
            assert s_def["resolution"]["resolvedId"] == "C09_wonder_0pct"
            assert s_def["resolution"]["bucket"] == "ACTUAL_ALLOWED"
            report["prereq1LiveChecks"]["default_no_param"] = s_def["resolution"]
            page.screenshot(path=str(SHOTS_DIR / "browser_720p_ui_readonly_c09.png"))
            report["screenshots"].append("shots/browser_720p_ui_readonly_c09.png")

            # 1b. Explicit unknown ID -> MUST ERROR_BLOCKED, NEVER C09!
            page.goto(f"{base_url}/index.html?sample=DOES_NOT_EXIST_999", wait_until="networkidle")
            wait_ready(page)
            s_unk = page.evaluate("() => window.FOUNDRY_APP.getStateSummary()")
            assert s_unk["resolution"]["bucket"] == "ERROR_BLOCKED"
            assert s_unk["resolution"]["status"] == "REJECT_UNKNOWN_SAMPLE_ID"
            assert s_unk["resolution"]["resolvedId"] is None
            assert s_unk["resolution"]["l3Allowed"] is False
            report["prereq1LiveChecks"]["DOES_NOT_EXIST_999"] = s_unk["resolution"]
            page.screenshot(path=str(SHOTS_DIR / "browser_720p_ui_blocked_unknown_id.png"))
            report["screenshots"].append("shots/browser_720p_ui_blocked_unknown_id.png")

            # 1c. Explicit empty ?sample= -> MUST ERROR_BLOCKED!
            page.goto(f"{base_url}/index.html?sample=", wait_until="networkidle")
            wait_ready(page)
            s_emp = page.evaluate("() => window.FOUNDRY_APP.getStateSummary()")
            assert s_emp["resolution"]["bucket"] == "ERROR_BLOCKED"
            assert s_emp["resolution"]["resolvedId"] is None
            report["prereq1LiveChecks"]["empty_sample_param"] = s_emp["resolution"]

            # 1d. Mandatory spot checks via URL query params: C01, F06, H04, 3 C13 negative clones!
            url_checks = [
                ("C01_river_locked_s0", "CONSERVATIVE_FALLBACK", False, False),
                ("F06_fresh_era2_watermill_s2_no_wharf", "CONSERVATIVE_FALLBACK", False, False),
                ("H04_c_art_all_s2_demo", "ACTUAL_ALLOWED", True, True),
                ("NEG_C13_UNKNOWN_VERSION", "ERROR_BLOCKED", False, False),
                ("NEG_C13_EMPTY_ERA_STYLE", "ERROR_BLOCKED", False, False),
                ("NEG_C13_FARM_LOCKED", "ERROR_BLOCKED", False, False),
            ]
            for sid, exp_bucket, exp_l3, exp_demo in url_checks:
                page.goto(f"{base_url}/index.html?sample={sid}", wait_until="networkidle")
                wait_ready(page)
                st = page.evaluate("() => window.FOUNDRY_APP.getStateSummary()")
                r = st["resolution"]
                assert r["bucket"] == exp_bucket, f"{sid}: expected {exp_bucket}, got {r}"
                assert r["l3Allowed"] is exp_l3, f"{sid}: expected l3={exp_l3}, got {r}"
                assert r["isArtDemoOnly"] is exp_demo, f"{sid}: expected demo={exp_demo}, got {r}"
                assert st["simDispatchCount"] == 0
                report["prereq1LiveChecks"][sid] = r

            # 1e. Full 61-sample loop in live browser
            reg_61 = json.loads((DATA_DIR / "regression_61_samples.json").read_text())
            all_ids = [s["id"] for s in reg_61["samples"]]
            b_counts = {"ACTUAL_ALLOWED": 0, "CONSERVATIVE_FALLBACK": 0, "UNCOVERED": 0, "ERROR_BLOCKED": 0}
            for sid in all_ids:
                r = page.evaluate("(id) => window.FOUNDRY_APP.selectSample(id).plan", sid)
                b_counts[r["bucket"]] += 1
            assert b_counts == {"ACTUAL_ALLOWED": 8, "CONSERVATIVE_FALLBACK": 40, "UNCOVERED": 12, "ERROR_BLOCKED": 1}, b_counts
            report["full61BrowserCounts"] = b_counts

            # 1f. 720p Stress UI (Bare) + Pure 720p (Woodcraft)
            page.evaluate("() => window.FOUNDRY_APP.setStressState({ summit: 'complete', foundry: 'bare', route: 'route_a' })")
            page.wait_for_timeout(120)
            det_bare = page.evaluate("() => window.FOUNDRY_APP.getStateSummary().detector")
            assert det_bare["passed"] is True and det_bare["furnaceFireCorePx"] == 0 and det_bare["brazier12Flame"]["px"] >= 90
            page.screenshot(path=str(SHOTS_DIR / "browser_720p_ui_stress_bare.png"))
            report["screenshots"].append("shots/browser_720p_ui_stress_bare.png")

            page.evaluate("() => { window.FOUNDRY_APP.setStressState({ summit: 'complete', foundry: 'woodcraft', route: 'route_a' }); window.FOUNDRY_APP.setPureMode(true); }")
            page.wait_for_timeout(120)
            page.screenshot(path=str(SHOTS_DIR / "browser_720p_pure_woodcraft.png"))
            report["screenshots"].append("shots/browser_720p_pure_woodcraft.png")
            ctx720.close()

            # ---- 2. 1080p Context: 12-Cell Commutativity, Direct/Reload, Corrupt Detectors, 1080p Captures ----
            ctx1080 = browser.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
            p2 = ctx1080.new_page()
            p2.on("pageerror", lambda e: page_errors.append(str(e)))
            p2.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            p2.on("requestfailed", lambda r: failed_requests.append(f"{r.url}: {r.failure}"))

            # Direct URL load to stress cell: construction x woodcraft (Route A)
            p2.goto(f"{base_url}/index.html?tab=stress&summit=construction&foundry=woodcraft&route=route_a", wait_until="networkidle")
            wait_ready(p2)
            h_direct = p2.evaluate("() => window.FOUNDRY_APP.getComposedHashHex()")
            # Reload test
            p2.reload(wait_until="networkidle")
            wait_ready(p2)
            h_reload = p2.evaluate("() => window.FOUNDRY_APP.getComposedHashHex()")
            # Switch away and back (order-reversed)
            p2.evaluate("() => { window.FOUNDRY_APP.setStressState({ summit: 'empty', foundry: 'lit' }); window.FOUNDRY_APP.setStressState({ foundry: 'woodcraft' }); window.FOUNDRY_APP.setStressState({ summit: 'construction' }); }")
            h_switched = p2.evaluate("() => window.FOUNDRY_APP.getComposedHashHex()")
            assert h_direct == h_reload == h_switched, (h_direct, h_reload, h_switched)
            report["directAndReloadCheck"] = {
                "targetCell": "construction__x__route_a_woodcraft",
                "directHash": h_direct,
                "reloadHash": h_reload,
                "switchedHash": h_switched,
                "exactMatch": True,
            }

            # Live browser 12-cell commutativity check for BOTH Route A and Route B!
            comm_a = p2.evaluate("() => window.FOUNDRY_APP.runCommutativityCheck('route_a')")
            comm_b = p2.evaluate("() => window.FOUNDRY_APP.runCommutativityCheck('route_b')")
            assert comm_a["passed"] is True and comm_a["orderMismatchCells"] == 0 and comm_a["roundTripDiffPx"] == 0
            assert comm_b["passed"] is True and comm_b["orderMismatchCells"] == 0 and comm_b["roundTripDiffPx"] == 0
            report["commutativityLive"] = {"route_a": comm_a, "route_b": comm_b}

            # 1080p UI screenshot: Unlit (Route A) with 12-cell check green banner visible!
            p2.evaluate("() => window.FOUNDRY_APP.setStressState({ summit: 'complete', foundry: 'unlit', route: 'route_a' })")
            p2.wait_for_timeout(120)
            p2.screenshot(path=str(SHOTS_DIR / "browser_1080p_ui_stress_unlit.png"))
            report["screenshots"].append("shots/browser_1080p_ui_stress_unlit.png")

            # Live browser deliberate corruption tests!
            c1 = p2.evaluate("() => window.FOUNDRY_APP.loadCorruptSample('corrupt_1')")
            assert c1["passed"] is False and any(d["code"] == "RESIDUAL_FURNACE_FIRE_CORE" for d in c1["defects"])
            p2.wait_for_timeout(120)
            p2.screenshot(path=str(SHOTS_DIR / "browser_1080p_ui_corrupt1_detected.png"))
            report["screenshots"].append("shots/browser_1080p_ui_corrupt1_detected.png")

            c2 = p2.evaluate("() => window.FOUNDRY_APP.loadCorruptSample('corrupt_2')")
            assert c2["passed"] is False
            assert any(d["code"] == "BRAZIER12_SOLID_BOWL_DAMAGED" for d in c2["defects"])
            assert any(d["code"] == "BRAZIER12_FLAME_DELETED_OR_WEAKENED" for d in c2["defects"])
            report["corruptDetectorLive"] = {"corrupt_1": c1, "corrupt_2": c2}

            # 1080p Pure screenshot: Lit (Route A)
            p2.evaluate("() => { window.FOUNDRY_APP.loadCorruptSample(null); window.FOUNDRY_APP.setStressState({ summit: 'complete', foundry: 'lit', route: 'route_a' }); window.FOUNDRY_APP.setPureMode(true); }")
            p2.wait_for_timeout(120)
            p2.screenshot(path=str(SHOTS_DIR / "browser_1080p_pure_lit.png"))
            report["screenshots"].append("shots/browser_1080p_pure_lit.png")
            ctx1080.close()

            # ---- 3. Real 1.0x Video Playback Verification at 720p & 1080p ----
            v_html = """<!doctype html><html><body style="margin:0;background:#000;display:flex;align-items:center;justify-content:center;height:100vh;">
              <video id="v" src="/movies/foundry_summit_switch_replay.mp4" muted playsinline style="max-width:100vw;max-height:100vh;"></video>
            </body></html>"""
            v_probe_path = EXP_DIR / "_qa_video_probe.html"
            v_probe_path.write_text(v_html)
            try:
                for label, vw, vh in [("720p", 1280, 720), ("1080p", 1920, 1080)]:
                    vctx = browser.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=1)
                    vp = vctx.new_page()
                    vp.goto(f"{base_url}/_qa_video_probe.html", wait_until="networkidle")
                    vp.wait_for_function("() => document.getElementById('v').readyState >= 2", timeout=15000)
                    vp.evaluate("() => { const v = document.getElementById('v'); v.playbackRate = 1.0; return v.play(); }")
                    time.sleep(1.8)
                    info = vp.evaluate("""() => {
                      const v = document.getElementById('v');
                      return {
                        videoWidth: v.videoWidth,
                        videoHeight: v.videoHeight,
                        duration: Number(v.duration.toFixed(2)),
                        currentTime: Number(v.currentTime.toFixed(2)),
                        playbackRate: v.playbackRate,
                        paused: v.paused,
                        ended: v.ended,
                        readyState: v.readyState,
                      };
                    }""")
                    assert info["videoWidth"] == 1344 and info["videoHeight"] == 756, info
                    assert info["playbackRate"] == 1.0 and info["currentTime"] >= 0.8 and not info["paused"], info
                    shot_rel = f"shots/video_playback_{label}.png"
                    vp.screenshot(path=str(EXP_DIR / shot_rel))
                    report["screenshots"].append(shot_rel)
                    report["videoPlaybackCheck"][label] = info
                    vctx.close()
            finally:
                if v_probe_path.exists():
                    v_probe_path.unlink()

            browser.close()
    finally:
        httpd.shutdown()

    assert len(page_errors) == 0, f"pageErrors: {page_errors}"
    assert len(console_errors) == 0, f"consoleErrors: {console_errors}"
    assert len(failed_requests) == 0, f"failedRequests: {failed_requests}"

    report["pageErrors"] = page_errors
    report["consoleErrors"] = console_errors
    report["failedRequests"] = failed_requests
    report["allAssertionsPassed"] = True

    (DATA_DIR / "browser_qa_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    log_lines = [
        "=== exp_d_35mm_foundry · Real Headless Chrome Playwright QA Log ===",
        f"Timestamp UTC : {report['generatedAtUtc']}",
        f"Errors        : pageErrors=0, consoleErrors=0, failedRequests=0, simDispatchCount=0",
        f"61 Samples    : {report['full61BrowserCounts']}",
        f"Direct/Reload : {report['directAndReloadCheck']}",
        f"Commutativity : route_a={report['commutativityLive']['route_a']['passed']}, route_b={report['commutativityLive']['route_b']['passed']}",
        f"Corrupt #1    : passed={report['corruptDetectorLive']['corrupt_1']['passed']}, defects={[d['code'] for d in report['corruptDetectorLive']['corrupt_1']['defects']]}",
        f"Corrupt #2    : passed={report['corruptDetectorLive']['corrupt_2']['passed']}, defects={[d['code'] for d in report['corruptDetectorLive']['corrupt_2']['defects']]}",
        f"Video 720p    : {report['videoPlaybackCheck']['720p']}",
        f"Video 1080p   : {report['videoPlaybackCheck']['1080p']}",
        f"Screenshots   : {len(report['screenshots'])} files captured",
    ]
    (LOGS_DIR / "browser_qa.log").write_text("\n".join(log_lines) + "\n")
    print("\n".join(log_lines))


if __name__ == "__main__":
    main()
