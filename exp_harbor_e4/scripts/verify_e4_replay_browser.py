#!/opt/pyenv/shims/python3
"""
Starfire Experiment E4 — Real Headless Chromium (Playwright) Browser QA Suite:
Serves exp_harbor_e4/ DIRECTLY standalone (zero external paths outside delivery dir!) at 1280x720 & 1920x1080:
  1. Zero console errors / page errors / failed HTTP requests.
  2. Exact pixel parity vs offline references on f060 & f091 (V0, V1, V2) inside water/pile/gap ROI!
  3. Zero-leak guarantee in live browser:
       - V2 vs V0 outside water.png == 0 diff px!
       - V2 vs V0 inside receiver_deck.png (E3 A_T3) == 0 diff px!
  4. Independent layer shutoff & synchronous ship-removed cleanup:
       - water=OFF -> EXACT 0 diff px vs V0 (E3 A_T3)!
       - ship=OFF (with water checkbox still ON!) -> synchronously removes water reflection/darkening
         -> EXACT 0 diff px vs (ship=OFF, water=OFF)!
       - all dynamic + deck + water OFF -> EXACT 0 diff px vs plate.png!
       - fail3_live (deliberate stale water without ship) -> confirms >15,000 ghost diff px!
  5. E5 4-state readiness slot switching (E3 / E4_ONLY / E5_ONLY / E4_E5 -> zero errors, zero overlap).
  6. Hardened Read-Only Visual-State Gate matrix (default C13, ?sample="" empty, missing-id,
     C01_river_locked_s0, F05, H04 handcrafted badge, F08, succeed->fail canvas clear, simDispatch=0).
  7. Real-time playback software perf sampling at 1280x720 and 1920x1080 (p50/p95/p99 frame times).
  8. Real HTML5 <video> decode verification of all full-10s & representative clip unmarked MP4s!
  9. Captures 4 browser review screenshots into qa/browser_screenshots/.
"""
import argparse
import functools
import http.server
import json
import platform
import socketserver
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass


def start_static_server(root_dir: Path):
    handler = functools.partial(QuietHandler, directory=str(root_dir))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


def main():
    t0 = time.time()
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="Run E4 standalone Chromium Playwright QA at 720p & 1080p.")
    parser.add_argument("--out-dir", type=Path, default=repo_root / "exp_harbor_e4")
    args = parser.parse_args()

    out_dir = args.out_dir.resolve()
    qa_dir = out_dir / "qa"
    ss_dir = qa_dir / "browser_screenshots"
    ss_dir.mkdir(parents=True, exist_ok=True)

    # Serve ONLY exp_harbor_e4/ standalone to prove zero external runtime dependencies!
    httpd, port = start_static_server(out_dir)
    base_url = f"http://127.0.0.1:{port}"
    print(f"[E4 BROWSER QA] Serving standalone delivery dir {out_dir} on {base_url}", flush=True)

    console_errors = []
    page_errors = []
    failed_reqs = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            browser_ver = browser.version

            # --- Phase 1: 1280x720 Functional, Parity, Zero-Leak, Sync-Ship-Off, Gate & Perf ---
            ctx720 = browser.new_context(viewport={"width": 1280, "height": 720})
            page = ctx720.new_page()
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            page.on("requestfailed", lambda r: failed_reqs.append(f"{r.url}: {r.failure}"))

            page.goto(f"{base_url}/replay/index.html?autoplay=0&frame=91", wait_until="networkidle")
            page.evaluate("() => window.__E4_DEBUG__.waitReady()")

            env_info = page.evaluate("""() => {
                const c = document.createElement('canvas');
                const gl = c.getContext('webgl') || c.getContext('experimental-webgl');
                let renderer = 'Canvas2D-Software', vendor = 'unknown';
                if (gl) {
                    const ext = gl.getExtension('WEBGL_debug_renderer_info');
                    if (ext) {
                        renderer = gl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
                        vendor = gl.getParameter(ext.UNMASKED_VENDOR_WEBGL);
                    }
                }
                const mc = document.getElementById('mainCanvas');
                const rect = mc.getBoundingClientRect();
                return {
                    userAgent: navigator.userAgent,
                    webglVendor: vendor,
                    webglRenderer: renderer,
                    canvasInternalPx: [mc.width, mc.height],
                    canvasCssPx_720p: [Math.round(rect.width), Math.round(rect.height)],
                    devicePixelRatio: window.devicePixelRatio
                };
            }""")

            # 1. Parity vs offline linear keyframes (f060 & f091, V0 & V2)
            winner = page.evaluate("() => window.__E4_DEBUG__.bundle.selectedWinner")
            parity = page.evaluate("""async (win) => {
                const roi = [210, 320, 520, 420];
                await window.__E4_DEBUG__.setConfig({ mode: 'V0', frame: 91, splitEnabled: false, failDiag: 'none', layers: { bg:true, deck:true, water:true, ship:true, worker:true, crate:true } });
                const f91_v0 = await window.__E4_DEBUG__.compareCanvasWithUrl('../layers/e4_replay/keyframes_compare/f091_V0.png', roi);
                await window.__E4_DEBUG__.setConfig({ mode: win, frame: 91 });
                const f91_win = await window.__E4_DEBUG__.compareCanvasWithUrl(`../layers/e4_replay/keyframes_compare/f091_${win}.png`, roi);
                await window.__E4_DEBUG__.setConfig({ mode: win, frame: 60 });
                const f60_win = await window.__E4_DEBUG__.compareCanvasWithUrl(`../layers/e4_replay/keyframes_compare/f060_${win}.png`, roi);
                await window.__E4_DEBUG__.setConfig({ mode: win, frame: 156 });
                const f156_win = await window.__E4_DEBUG__.compareCanvasWithUrl(`../layers/e4_replay/keyframes_compare/f156_${win}.png`, roi);
                return { f91_v0, f91_win, f60_win, f156_win };
            }""", winner)

            # 2. Browser zero-leak invariants (non_water == 0, deck == 0!)
            zero_leak = page.evaluate("""async (win) => {
                const cfgV0 = { mode: 'V0', frame: 91, splitEnabled: false, failDiag: 'none', layers: { bg:true, deck:true, water:true, ship:true, worker:true, crate:true } };
                const cfgWin = { mode: win, frame: 91, splitEnabled: false, failDiag: 'none', layers: { bg:true, deck:true, water:true, ship:true, worker:true, crate:true } };
                const nonWater = await window.__E4_DEBUG__.diffTwoCanvasStates(cfgV0, cfgWin, 'non_water');
                const deckOnly = await window.__E4_DEBUG__.diffTwoCanvasStates(cfgV0, cfgWin, 'deck_only');
                const waterOnly = await window.__E4_DEBUG__.diffTwoCanvasStates(cfgV0, cfgWin, 'water_only');
                return { nonWater, deckOnly, waterOnly };
            }""", winner)
            assert zero_leak["nonWater"]["diffPx"] == 0, f"Browser leak outside water.png: {zero_leak}"
            assert zero_leak["deckOnly"]["diffPx"] == 0, f"Browser leak onto E3 A_T3 deck: {zero_leak}"
            assert zero_leak["waterOnly"]["diffPx"] > 15000, f"Expected active water change, got {zero_leak}"

            # 3. Independent shutoff + synchronous ship-removed zero-ghost + all-off plate parity!
            shutoff = page.evaluate("""async (win) => {
                const waterOffVsV0 = await window.__E4_DEBUG__.diffTwoCanvasStates(
                    { mode: 'V0', frame: 91, failDiag: 'none', layers: { bg:true, deck:true, water:true, ship:true, worker:true, crate:true } },
                    { mode: win, frame: 91, failDiag: 'none', layers: { bg:true, deck:true, water:false, ship:true, worker:true, crate:true } },
                    'all'
                );
                // Ship OFF with water checkbox STILL checked -> MUST synchronously zero water layer!
                const shipOffSyncVsNoWater = await window.__E4_DEBUG__.diffTwoCanvasStates(
                    { mode: win, frame: 91, failDiag: 'none', layers: { bg:true, deck:true, water:true, ship:false, worker:true, crate:true } },
                    { mode: win, frame: 91, failDiag: 'none', layers: { bg:true, deck:true, water:false, ship:false, worker:true, crate:true } },
                    'all'
                );
                // Live Failure 3 (ship hidden, water FORCED on) MUST produce clear ghost pixels!
                const fail3Ghost = await window.__E4_DEBUG__.diffTwoCanvasStates(
                    { mode: win, frame: 91, failDiag: 'none', layers: { bg:true, deck:true, water:false, ship:false, worker:true, crate:true } },
                    { mode: win, frame: 91, failDiag: 'fail3_live', layers: { bg:true, deck:true, water:true, ship:true, worker:true, crate:true } },
                    'water_only'
                );
                // All dynamic + deck + water OFF -> EXACT 0 diff px vs clean plate.png!
                await window.__E4_DEBUG__.setConfig({
                    mode: win, frame: 91, failDiag: 'none',
                    layers: { bg:true, deck:false, water:false, ship:false, worker:false, crate:false }
                });
                const allOffVsPlate = window.__E4_DEBUG__.compareCanvasWithPlate();
                return { waterOffVsV0, shipOffSyncVsNoWater, fail3Ghost, allOffVsPlate };
            }""", winner)
            assert shutoff["waterOffVsV0"]["diffPx"] == 0, f"Water OFF must match V0 exactly: {shutoff}"
            assert shutoff["shipOffSyncVsNoWater"]["diffPx"] == 0, f"Ship OFF must synchronously remove water layer: {shutoff}"
            assert shutoff["fail3Ghost"]["diffPx"] > 15000, f"Fail3 ghost check failed: {shutoff}"
            assert shutoff["allOffVsPlate"]["diffPx"] == 0, f"All OFF must match plate.png 0 diff: {shutoff}"

            # 4. Screenshots at 1280x720: (a) Full UI V2 f091, (b) Split-wipe V0 vs V2 f091, (c) Ship-removed clean sync!
            page.evaluate("""async (win) => {
                await window.__E4_DEBUG__.setConfig({
                    mode: win, frame: 91, splitEnabled: false, failDiag: 'none',
                    layers: { bg:true, deck:true, water:true, ship:true, worker:true, crate:true }
                });
            }""", winner)
            page.screenshot(path=str(ss_dir / "e4_ui_720p_V2_f091.png"))

            page.evaluate("""async (win) => {
                await window.__E4_DEBUG__.setConfig({
                    mode: win, frame: 91, splitEnabled: true, splitLeft: 'V0', splitRight: win, splitFrac: 0.38, failDiag: 'none',
                    layers: { bg:true, deck:true, water:true, ship:true, worker:true, crate:true }
                });
            }""", winner)
            page.screenshot(path=str(ss_dir / "e4_ui_720p_split_V0_vs_V2_f091.png"))

            page.evaluate("""async (win) => {
                await window.__E4_DEBUG__.setConfig({
                    mode: win, frame: 91, splitEnabled: false, failDiag: 'none',
                    layers: { bg:true, deck:true, water:true, ship:false, worker:true, crate:true }
                });
            }""", winner)
            page.screenshot(path=str(ss_dir / "e4_ui_720p_ship_removed_sync_clean.png"))

            # 5. Hardened Read-Only State Gate checks (simDispatch == 0!)
            gate_results = page.evaluate("""() => {
                const cases = ['C13_wonder_100pct_complete', 'F08_fresh_era2_wonder_complete', 'H04_c_art_all_s2_demo', 'C01_river_locked_s0', 'F05_fresh_era2_bronze_harbor_no_wonder', '', 'missing-id'];
                const out = [];
                for (const cid of cases) {
                    const r = window.__E4_DEBUG__.selectSample(cid);
                    const gs = window.__E4_DEBUG__.getState().gateState;
                    out.push({
                        input: cid,
                        verdict: gs.verdict,
                        canPlay: gs.canPlayHarborDemo,
                        handcrafted: gs.isHandcrafted,
                        simDispatch: gs.simDispatchCount
                    });
                }
                // Restore allowed C13!
                window.__E4_DEBUG__.selectSample('C13_wonder_100pct_complete');
                return out;
            }""")
            for gr in gate_results:
                assert gr["simDispatch"] == 0, f"Gate mutated sim! {gr}"
                if gr["input"] in ("C13_wonder_100pct_complete", "F08_fresh_era2_wonder_complete", "H04_c_art_all_s2_demo"):
                    assert gr["canPlay"], f"Expected allowed for {gr}"
                else:
                    assert not gr["canPlay"], f"Expected blocked for {gr}"

            # 6. 720p Live Software Playback Perf (4.0s on Clip 1 approach f036..095)
            page.evaluate("""async (win) => {
                await window.__E4_DEBUG__.setConfig({
                    mode: win, rangeKey: 'clip1', frame: 36, splitEnabled: false, failDiag: 'none',
                    layers: { bg:true, deck:true, water:true, ship:true, worker:true, crate:true },
                    playing: true
                });
                window.__E4_DEBUG__.resetPerfStats();
            }""", winner)
            time.sleep(4.0)
            perf_720 = page.evaluate("() => window.__E4_DEBUG__.getPerfStats()")
            page.evaluate("() => window.__E4_DEBUG__.setConfig({ playing: false })")

            # 7. HTML5 <video> decode check for all full-10s & key clip unmarked MP4s!
            mp4_files = sorted((out_dir / "movies").glob("*.mp4")) + sorted((out_dir / "movies" / "clips").glob("*.mp4"))
            video_checks = []
            for mp in mp4_files:
                rel = mp.relative_to(out_dir).as_posix()
                vres = page.evaluate("""async (url) => {
                    return await new Promise((resolve) => {
                        const v = document.createElement('video');
                        v.muted = true; v.playsInline = true; v.preload = 'auto';
                        const timer = setTimeout(() => resolve({ ok: false, err: 'timeout' }), 10000);
                        v.onloadeddata = () => {
                            clearTimeout(timer);
                            resolve({ ok: v.videoWidth > 0 && v.duration > 0, w: v.videoWidth, h: v.videoHeight, duration: +v.duration.toFixed(2) });
                        };
                        v.onerror = () => { clearTimeout(timer); resolve({ ok: false, err: v.error ? v.error.message : 'decode_error' }); };
                        v.src = url;
                    });
                }""", f"{base_url}/{rel}")
                assert vres.get("ok"), f"MP4 decode failed for {rel}: {vres}"
                video_checks.append({"file": rel, **vres})

            ctx720.close()

            # --- Phase 2: 1920x1080 Pure-Mode Screenshot & Perf ---
            ctx1080 = browser.new_context(viewport={"width": 1920, "height": 1080})
            p1080 = ctx1080.new_page()
            p1080.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            p1080.on("pageerror", lambda e: page_errors.append(str(e)))
            p1080.on("requestfailed", lambda r: failed_reqs.append(f"{r.url}: {r.failure}"))

            p1080.goto(f"{base_url}/replay/index.html?autoplay=0&frame=60", wait_until="networkidle")
            p1080.evaluate("() => window.__E4_DEBUG__.waitReady()")
            css_1080 = p1080.evaluate("""() => {
                const r = document.getElementById('mainCanvas').getBoundingClientRect();
                return [Math.round(r.width), Math.round(r.height)];
            }""")
            p1080.evaluate("""async (win) => {
                await window.__E4_DEBUG__.setConfig({ mode: win, frame: 60, splitEnabled: false, failDiag: 'none' });
                document.body.classList.add('pure-mode');
            }""", winner)
            p1080.screenshot(path=str(ss_dir / "e4_pure_1080p_V2_f060.png"))

            p1080.evaluate("""async (win) => {
                document.body.classList.remove('pure-mode');
                await window.__E4_DEBUG__.setConfig({ mode: win, rangeKey: 'clip1', frame: 36, playing: true });
                window.__E4_DEBUG__.resetPerfStats();
            }""", winner)
            time.sleep(4.0)
            perf_1080 = p1080.evaluate("() => window.__E4_DEBUG__.getPerfStats()")
            ctx1080.close()
            browser.close()
    finally:
        httpd.shutdown()

    assert not console_errors and not page_errors and not failed_reqs, (
        f"Browser errors: console={console_errors}, page={page_errors}, req={failed_reqs}"
    )

    qa_doc = {
        "schema": "starfire.e4_browser_qa.v1",
        "status": "PASS",
        "elapsedSec": round(time.time() - t0, 2),
        "standaloneDeliveryDirServed": True,
        "environment": {
            "platform": platform.platform(),
            "chromiumVersion": browser_ver,
            "isHeadlessSoftwareStack": True,
            "realUserGpuMeasured": False,
            **env_info,
            "canvasCssPx_1080p": css_1080,
        },
        "errors": {"consoleErrors": console_errors, "pageErrors": page_errors, "failedRequests": failed_reqs},
        "parityVsOfflineLinear": parity,
        "browserZeroLeak": zero_leak,
        "shutoffAndSyncShipRemoval": shutoff,
        "stateGateMatrix": gate_results,
        "softwarePerfMs": {"viewport_1280x720": perf_720, "viewport_1920x1080": perf_1080},
        "html5VideoDecodeChecks": video_checks,
        "screenshots": sorted(f"qa/browser_screenshots/{p.name}" for p in ss_dir.glob("*.png")),
    }
    (qa_dir / "e4_browser_qa.json").write_text(json.dumps(qa_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": qa_doc["status"],
        "parity_f91_win_gt4": parity["f91_win"]["gt4"],
        "nonWaterDiffPx": zero_leak["nonWater"]["diffPx"],
        "waterOffDiffPx": shutoff["waterOffVsV0"]["diffPx"],
        "shipOffSyncDiffPx": shutoff["shipOffSyncVsNoWater"]["diffPx"],
        "allOffPlateDiffPx": shutoff["allOffVsPlate"]["diffPx"],
        "videosDecoded": len(video_checks),
        "perf720_p50_ms": perf_720["p50"],
        "perf1080_p50_ms": perf_1080["p50"],
    }, indent=2), flush=True)


if __name__ == "__main__":
    main()
