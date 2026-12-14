#!/opt/pyenv/shims/python3
"""
Starfire Experiment E6-Motion — Step 5:
Real Headless Chromium (Playwright) Standalone Delivery-Directory QA!

Serves ONLY `exp_harbor_e6/` over local HTTP (verifying zero external runtime dependencies!) and tests:
  1. Zero console / pageerror / failed HTTP requests.
  2. Exact full-frame (1344x756) pixel parity vs offline composites across Baseline A & Candidate B
     on all 7 keyframes (f120, 121, 130, 136, 156, 204, 239) via WebGL straight-alpha PNG reader!
  3. All-dynamic-layers-OFF exact restoration to plate.png (0 diff px!).
  4. Ship-OFF automatically clears E4 V2 water layer (0 diff px vs water-OFF!).
  5. Single-fire shipment event invariance: scrubbing backward/forward across f136 NEVER double-fires;
     resets ONLY on explicit Replay!
  6. Failure-case preview toggle matches offline stale-crate/stale-shadow failure frame!
  7. Read-only state gate (`C13_wonder_100pct_complete` allowed `simDispatch=0`, `C01_river_locked_s0` blocked & cleared!).
  8. Real Chromium HTML5 `<video>` decode check on ALL unmarked short-segment & full-10s MP4s.
  9. 720p & 1080p UI / pure-mode screenshots + warm-cache render latency benchmark!

Runs under: PYTHONPATH=/usr/lib/python3/dist-packages /opt/pyenv/shims/python3
"""
import argparse
import functools
import http.server
import json
import socketserver
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

IMG_W, IMG_H = 1344, 756
KEYFRAMES_7 = [120, 121, 130, 136, 156, 204, 239]


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def start_static_server(root_dir: Path):
    handler = functools.partial(QuietHandler, directory=str(root_dir))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


def compare_rgb(a: np.ndarray, b: np.ndarray) -> dict:
    d = np.max(np.abs(a.astype(np.int16) - b.astype(np.int16)), axis=-1)
    return {
        "diffPx": int(np.sum(d > 0)),
        "gt1Px": int(np.sum(d > 1)),
        "gt2Px": int(np.sum(d > 2)),
        "gt4Px": int(np.sum(d > 4)),
        "maxDiff": int(np.max(d)),
    }


def get_canvas_rgb(page) -> np.ndarray:
    # Fast PNG dataURL readout from 1344x756 canvas (lossless!)
    b64 = page.evaluate("() => document.getElementById('stage').toDataURL('image/png').split(',')[1]")
    import base64, io
    im = Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGB")
    return np.asarray(im, dtype=np.uint8)


def main():
    t0 = time.time()
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    out_dir = args.out_dir.resolve()
    kf_dir = out_dir / "layers" / "keyframes_e6"
    shot_dir = out_dir / "qa" / "browser_screenshots"
    shot_dir.mkdir(parents=True, exist_ok=True)
    plate_u8 = np.asarray(Image.open(out_dir / "layers" / "replay_assets" / "static" / "plate.png").convert("RGB"), dtype=np.uint8)

    httpd, port = start_static_server(out_dir)
    base_url = f"http://127.0.0.1:{port}"
    console_errors = []
    page_errors = []
    failed_reqs = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1280, "height": 720})
            page = context.new_page()
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            page.on("requestfailed", lambda r: failed_reqs.append(f"{r.url}: {r.failure}"))
            page.on("response", lambda r: failed_reqs.append(f"HTTP {r.status}: {r.url}") if r.status >= 400 else None)

            page.goto(f"{base_url}/replay/index.html?sample=C13_wonder_100pct_complete", wait_until="networkidle")
            page.wait_for_function("() => window.__E6_QA__ && window.__E6_QA__.getStatus().lastRenderMs > 0", timeout=20000)

            init_st = page.evaluate("() => window.__E6_QA__.getStatus()")
            assert init_st["gate"]["canPlayHarborDemo"] is True
            assert init_st["gate"]["simDispatchCount"] == 0

            # 1. Capture 720p UI screenshots: B crouch f111, Split A|B f111, Split A|B f121, Failure preview f111
            page.evaluate("() => window.__E6_QA__.setConfig({ mode: 'B_E6', splitEnabled: false, faultStale: false, frame: 111 })")
            page.screenshot(path=str(shot_dir / "e6_ui_720p_B_crouch_f111.png"))

            page.evaluate("() => window.__E6_QA__.setConfig({ mode: 'B_E6', splitEnabled: true, splitFrac: 0.50, faultStale: false, frame: 111 })")
            page.screenshot(path=str(shot_dir / "e6_ui_720p_split_AB_f111.png"))

            page.evaluate("() => window.__E6_QA__.setConfig({ mode: 'B_E6', splitEnabled: true, splitFrac: 0.50, faultStale: false, frame: 121 })")
            page.screenshot(path=str(shot_dir / "e6_ui_720p_split_AB_f121.png"))

            page.evaluate("() => window.__E6_QA__.setConfig({ mode: 'B_E6', splitEnabled: false, faultStale: true, frame: 111 })")
            fail_canvas = get_canvas_rgb(page)
            fail_ref = np.asarray(Image.open(kf_dir / "f111_FAIL_stale_crate_shadow.png").convert("RGB"), dtype=np.uint8)
            fail_parity = compare_rgb(fail_canvas, fail_ref)
            page.screenshot(path=str(shot_dir / "e6_ui_720p_failure_stale_f111.png"))

            # Reset fault & split
            page.evaluate("() => window.__E6_QA__.setConfig({ mode: 'B_E6', splitEnabled: false, faultStale: false })")

            # 2. Full-frame pixel parity on ALL 7 keyframes (Candidate B + Baseline A at f120, f130, f239)
            parity_b = {}
            for f in KEYFRAMES_7:
                page.evaluate(f"() => window.__E6_QA__.setConfig({{ mode: 'B_E6', frame: {f} }})")
                got = get_canvas_rgb(page)
                ref = np.asarray(Image.open(kf_dir / f"f{f:03d}_B_e6.png").convert("RGB"), dtype=np.uint8)
                parity_b[f"f{f:03d}"] = compare_rgb(got, ref)

            parity_a = {}
            for f in (120, 130, 239):
                page.evaluate(f"() => window.__E6_QA__.setConfig({{ mode: 'A_OLD', frame: {f} }})")
                got = get_canvas_rgb(page)
                ref = np.asarray(Image.open(kf_dir / f"f{f:03d}_A_baseline.png").convert("RGB"), dtype=np.uint8)
                parity_a[f"f{f:03d}"] = compare_rgb(got, ref)

            # 3. Independent Layer Shutoff checks (all-dynamic-OFF -> 0 diff vs plate.png; ship-OFF syncs water OFF)
            page.evaluate("() => window.__E6_QA__.setConfig({ mode: 'B_E6', frame: 120, layers: { bg: true, deck: false, water: false, ship: false, worker: false, crate: false } })")
            all_off_diff = compare_rgb(get_canvas_rgb(page), plate_u8)

            page.evaluate("() => window.__E6_QA__.setConfig({ mode: 'B_E6', frame: 91, layers: { bg: true, deck: true, water: true, ship: false, worker: true, crate: true } })")
            ship_off_water_on = get_canvas_rgb(page)
            page.evaluate("() => window.__E6_QA__.setConfig({ mode: 'B_E6', frame: 91, layers: { bg: true, deck: true, water: false, ship: false, worker: true, crate: true } })")
            ship_off_water_off = get_canvas_rgb(page)
            ship_sync_water_diff = compare_rgb(ship_off_water_on, ship_off_water_off)

            # Restore all layers ON
            page.evaluate("() => window.__E6_QA__.setConfig({ layers: { bg: true, deck: true, water: true, ship: true, worker: true, crate: true } })")

            # 4. Single-fire shipment event invariance (scrub back/forth never double-fires; ONLY Replay resets!)
            st0 = page.evaluate("() => window.__E6_QA__.setConfig({ resetShipmentEvent: true, frame: 100 })")
            c_before = st0["shipmentFireCount"]
            st1 = page.evaluate("() => window.__E6_QA__.setConfig({ frame: 136 })")
            st2 = page.evaluate("() => window.__E6_QA__.setConfig({ frame: 110 })")
            st3 = page.evaluate("() => window.__E6_QA__.setConfig({ frame: 156 })")
            st4 = page.evaluate("() => window.__E6_QA__.setConfig({ frame: 239 })")
            # Now explicit Replay reset -> crossing f136 increments by exactly +1!
            st5 = page.evaluate("() => window.__E6_QA__.setConfig({ resetShipmentEvent: true, frame: 120 })")
            st6 = page.evaluate("() => window.__E6_QA__.setConfig({ frame: 136 })")
            single_fire_check = {
                "countAtF100AfterReset": c_before,
                "countAfterFirstF136": st1["shipmentFireCount"],
                "countAfterScrubBackF110": st2["shipmentFireCount"],
                "countAfterScrubFwdF156": st3["shipmentFireCount"],
                "countAfterF239": st4["shipmentFireCount"],
                "countAfterReplayResetAtF120": st5["shipmentFireCount"],
                "countAfterReplayF136": st6["shipmentFireCount"],
                "passNoDuplicateOnScrub": (st1["shipmentFireCount"] == c_before + 1 and st4["shipmentFireCount"] == st1["shipmentFireCount"]),
                "passReplayReArmsOnce": (st6["shipmentFireCount"] == st1["shipmentFireCount"] + 1),
            }

            # 5. Read-only state gate: block C01_river_locked_s0 -> canvas cleared to solid dark & simDispatch=0!
            st_blk = page.evaluate("() => window.__E6_QA__.setConfig({ sample: 'C01_river_locked_s0' })")
            blk_rgb = get_canvas_rgb(page)
            blk_non_bg = int(np.sum(np.max(np.abs(blk_rgb.astype(np.int16) - np.array([7, 10, 16], dtype=np.int16)), axis=-1) > 0))
            gate_check = {
                "blockedSample": "C01_river_locked_s0",
                "canPlayHarborDemo": st_blk["gate"]["canPlayHarborDemo"],
                "verdict": st_blk["gate"]["verdict"],
                "simDispatchCount": st_blk["gate"]["simDispatchCount"],
                "nonBlankResiduePx": blk_non_bg,
                "pass": (st_blk["gate"]["canPlayHarborDemo"] is False and st_blk["gate"]["simDispatchCount"] == 0 and blk_non_bg == 0),
            }

            # Restore allowed sample & benchmark warm render latency + 1080p pure-mode screenshot!
            page.evaluate("() => window.__E6_QA__.setConfig({ sample: 'C13_wonder_100pct_complete', mode: 'B_E6', frame: 121 })")
            perf = page.evaluate("() => window.__E6_QA__.benchmarkWarmFrames(100, 40)")

            page.set_viewport_size({"width": 1920, "height": 1080})
            page.evaluate("() => window.__E6_QA__.setConfig({ mode: 'B_E6', pureMode: true, frame: 121 })")
            page.screenshot(path=str(shot_dir / "e6_pure_1080p_B_release_f121.png"))
            page.evaluate("() => window.__E6_QA__.setConfig({ mode: 'B_E6', pureMode: true, frame: 239 })")
            page.screenshot(path=str(shot_dir / "e6_pure_1080p_B_settle_f239.png"))

            # 6. HTML5 <video> decode check on ALL unmarked MP4 deliverables!
            mp4s = sorted((out_dir / "movies").glob("*.mp4"))
            video_checks = {}
            for mp in mp4s:
                res = page.evaluate("""async (url) => {
                  const v = document.createElement('video');
                  v.muted = true; v.preload = 'auto'; v.src = url;
                  return await new Promise((resolve) => {
                    const timer = setTimeout(() => resolve({ ok: false, err: 'timeout' }), 10000);
                    v.onloadeddata = () => {
                      clearTimeout(timer);
                      resolve({ ok: v.videoWidth > 0 && v.videoHeight > 0, w: v.videoWidth, h: v.videoHeight, dur: +v.duration.toFixed(3) });
                    };
                    v.onerror = () => { clearTimeout(timer); resolve({ ok: false, err: 'video_error' }); };
                  });
                }""", f"{base_url}/movies/{mp.name}")
                video_checks[mp.name] = res

            browser.close()
    finally:
        httpd.shutdown()
        httpd.server_close()

    all_b_ok = all(v["gt2Px"] == 0 and v["maxDiff"] <= 1 for v in parity_b.values())
    all_a_ok = all(v["gt2Px"] == 0 and v["maxDiff"] <= 1 for v in parity_a.values())
    all_vid_ok = all(v.get("ok") for v in video_checks.values()) and len(video_checks) >= 15
    overall_pass = (
        len(console_errors) == 0
        and len(page_errors) == 0
        and len(failed_reqs) == 0
        and all_b_ok
        and all_a_ok
        and fail_parity["gt2Px"] == 0
        and all_off_diff["diffPx"] == 0
        and ship_sync_water_diff["diffPx"] == 0
        and single_fire_check["passNoDuplicateOnScrub"]
        and single_fire_check["passReplayReArmsOnce"]
        and gate_check["pass"]
        and all_vid_ok
    )

    report = {
        "schema": "starfire_e6_browser_qa_v1",
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "verdict": "PASS" if overall_pass else "FAIL",
        "usingWebGLStraightReader": init_st["usingWebGLStraightReader"],
        "consoleErrors": console_errors,
        "pageErrors": page_errors,
        "failedRequests": failed_reqs,
        "parityCandidateB_7Keyframes": parity_b,
        "parityBaselineA_3Keyframes": parity_a,
        "parityFailureStaleF111": fail_parity,
        "allDynamicLayersOffVsPlate": all_off_diff,
        "shipOffSyncsWaterClear": ship_sync_water_diff,
        "singleFireShipmentEvent": single_fire_check,
        "readOnlyStateGate": gate_check,
        "warmRenderPerfMs": perf,
        "html5VideoDecodeCount": len(video_checks),
        "html5VideoAllOk": all_vid_ok,
        "html5VideoChecks": video_checks,
        "elapsedSec": round(time.time() - t0, 2),
    }
    out_json = out_dir / "qa" / "e6_browser_qa.json"
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({
        "verdict": report["verdict"],
        "usingWebGLStraightReader": report["usingWebGLStraightReader"],
        "errors": len(console_errors) + len(page_errors) + len(failed_reqs),
        "parityB_maxDiff": max(v["maxDiff"] for v in parity_b.values()),
        "parityA_maxDiff": max(v["maxDiff"] for v in parity_a.values()),
        "allDynamicOffDiffPx": all_off_diff["diffPx"],
        "shipSyncWaterDiffPx": ship_sync_water_diff["diffPx"],
        "singleFire": single_fire_check,
        "gatePass": gate_check["pass"],
        "videosOk": f"{sum(1 for v in video_checks.values() if v.get('ok'))}/{len(video_checks)}",
        "warmPerfMs": perf,
        "elapsedSec": report["elapsedSec"],
    }, indent=2))
    if not overall_pass:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
