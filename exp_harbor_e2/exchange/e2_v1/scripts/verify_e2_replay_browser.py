#!/opt/pyenv/shims/python3
"""
Starfire Experiment E2: Real Chrome Browser QA at 1280x720 and 1920x1080.
Tests:
  - Default no-param C13 load, F08, H04 (手填演示), blocked F05/C07/F06/F07/C01_river_locked_s0
  - 136 -> 239 -> 136 seek, reverse scrub (倒拖), explicit reload (刷新), single-fire completionEventCount === 1
  - Layer-off residual pixel identity (turning off worker/crate/ship/shadow -> 0 diff px vs bg_clean!)
  - Success -> Fail canvas wipe (0 stale pixels!) on null, "", missing-id, C01_river_locked_s0,
    missing-fields, bad-schema, bad-style, contradiction
  - Async out-of-order race (slow C13 overtaken by fast missing-id -> late C13 discarded, canvas stays wiped!)
  - 1x HTML5 <video> decode check on unmarked movies/e2_unloading_unmarked.mp4
  - Records device, browser, actual canvas size, render backend, sampling duration, frame-time P50/P95/P99
"""
import argparse
import functools
import http.server
import json
import math
import os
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


def pct(vals, p):
    if not vals:
        return None
    s = sorted(vals)
    idx = (p / 100.0) * (len(s) - 1)
    lo = int(math.floor(idx))
    hi = min(len(s) - 1, lo + 1)
    return round(float(s[lo] + (s[hi] - s[lo]) * (idx - lo)), 3)


def main():
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="Run real Chrome 720p/1080p QA on E2 replay page and unmarked MP4.")
    parser.add_argument("--e2-dir", type=Path, default=repo_root / "exp_harbor_e2")
    args = parser.parse_args()

    e2_dir = args.e2_dir.resolve()
    qa_dir = e2_dir / "qa"
    boards_dir = qa_dir / "boards"
    boards_dir.mkdir(parents=True, exist_ok=True)

    httpd, port = start_static_server(e2_dir)
    base_url = f"http://127.0.0.1:{port}"
    print(f"[BROWSER QA] Serving {e2_dir} on {base_url}", flush=True)

    report = {
        "schema": "starfire.e2_browser_qa.v1",
        "environment": {
            "os": platform.platform(),
            "cpuCount": os.cpu_count(),
            "architecture": platform.machine(),
            "realDeviceGpuTested": False,
            "realDeviceGpuStatus": "UNTESTED (remote Linux CPU VM with software SwiftShader only)",
        },
        "viewports": {},
        "videoDecodeQa": {},
        "summary": {},
    }

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=[
                    "--use-gl=angle",
                    "--use-angle=swiftshader",
                    "--enable-unsafe-swiftshader",
                    "--no-sandbox",
                ],
            )
            report["environment"]["browserName"] = "Chromium"
            report["environment"]["browserVersion"] = browser.version

            all_pass = True

            for vp_name, (vw, vh) in (("720p", (1280, 720)), ("1080p", (1920, 1080))):
                ctx = browser.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=1)
                page = ctx.new_page()

                console_errors = []
                page_errors = []
                http_errors = []
                external_requests = []

                page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
                page.on("pageerror", lambda err: page_errors.append(str(err)))
                page.on("response", lambda res: http_errors.append(f"{res.status} {res.url}") if res.status >= 400 else None)
                page.on("request", lambda req: external_requests.append(req.url) if not req.url.startswith(base_url) and not req.url.startswith("data:") else None)

                # 1. Boot with NO param -> explicit default C13 demo
                page.goto(f"{base_url}/replay/index.html", wait_until="networkidle")
                page.wait_for_timeout(300)

                gl_info = page.evaluate("""() => {
                    const c = document.createElement('canvas');
                    const gl = c.getContext('webgl2') || c.getContext('webgl');
                    if (!gl) return { webgl: false, renderer: 'Canvas2D only' };
                    const ext = gl.getExtension('WEBGL_debug_renderer_info');
                    return {
                        webgl: true,
                        vendor: ext ? gl.getParameter(ext.UNMASKED_VENDOR_WEBGL) : gl.getParameter(gl.VENDOR),
                        renderer: ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER)
                    };
                }""")

                boot_st = page.evaluate("() => window.__E2_DEBUG__.getState()")
                # Seek to f123 with contact overlay ON for clear inspection screenshot
                page.evaluate("async () => { await window.__E2_DEBUG__.seekFrame(123); await window.__E2_DEBUG__.setOverlays(true, true); }")
                page.wait_for_timeout(200)
                page.screenshot(path=str(boards_dir / f"e2_browser_{vp_name}_ui.png"))

                # Turn off overlays and sample 2.5 seconds of interactive scrubbing/layer rendering for real frame-time percentiles!
                page.evaluate("async () => { await window.__E2_DEBUG__.setOverlays(false, false); }")
                t_samp0 = time.monotonic()
                sample_frames = list(range(105, 165)) + list(range(164, 104, -2))  # forward + reverse scrub!
                raf_deltas = []
                for f_i in sample_frames:
                    t_f0 = time.monotonic()
                    page.evaluate(f"async () => {{ await window.__E2_DEBUG__.seekFrame({f_i}); }}")
                    raf_deltas.append((time.monotonic() - t_f0) * 1000.0)
                samp_dur = round(time.monotonic() - t_samp0, 3)

                canvas_stats_ok = page.evaluate("() => window.__E2_DEBUG__.getCanvasStats()")
                render_ms = canvas_stats_ok["frameTimesMs"]

                # 2. Test 136 -> 239 -> 136 seek + reverse scrub + single-fire completionEventCount === 1
                page.evaluate("""async () => {
                    await window.__E2_DEBUG__.resetDemo();
                    await window.__E2_DEBUG__.seekFrame(136);
                    await window.__E2_DEBUG__.seekFrame(239);
                    await window.__E2_DEBUG__.seekFrame(136);
                    await window.__E2_DEBUG__.seekFrame(100);
                    await window.__E2_DEBUG__.seekFrame(204);
                }""")
                scrub_st = page.evaluate("() => window.__E2_DEBUG__.getState()")

                # 3. Test Layer-Off Residual Identity step-by-step (worker -> crate -> ship -> shadow -> 0 diff px vs bg_clean!)
                step_layer_diffs = {}
                for step_name, layer_cfg in (
                    ("worker_off", {"bg": True, "shadow": True, "ship": True, "worker": False, "crate": True}),
                    ("worker_crate_off", {"bg": True, "shadow": True, "ship": True, "worker": False, "crate": False}),
                    ("worker_crate_ship_off", {"bg": True, "shadow": True, "ship": False, "worker": False, "crate": False}),
                    ("all_dynamic_off", {"bg": True, "shadow": False, "ship": False, "worker": False, "crate": False}),
                ):
                    page.evaluate(f"async () => {{ await window.__E2_DEBUG__.seekFrame(120); await window.__E2_DEBUG__.setLayers({json.dumps(layer_cfg)}); }}")
                    step_layer_diffs[step_name] = page.evaluate("async () => await window.__E2_DEBUG__.diffCanvasAgainstBgClean()")
                bg_diff = step_layer_diffs["all_dynamic_off"]
                page.wait_for_timeout(120)
                if vp_name == "720p":
                    page.screenshot(path=str(boards_dir / "e2_browser_layer_off_clean.png"))
                page.evaluate("async () => { await window.__E2_DEBUG__.setLayers({ bg: true, shadow: true, ship: true, worker: true, crate: true }); }")

                # 4. Test Page Reload (刷新) -> hash unchanged & zero errors
                page.reload(wait_until="networkidle")
                page.wait_for_timeout(200)
                reload_st = page.evaluate("() => window.__E2_DEBUG__.getState()")

                # 4b. Verify F08 (allowed), H04 (handcrafted demo badge), and blocked F05/C07/F06/F07
                sample_matrix = []
                for sid_check, exp_allow in (
                    ("F08_fresh_era2_wonder_complete", True),
                    ("H04_c_art_all_s2_demo", True),
                    ("F05_fresh_era2_bronze_harbor_no_wonder", False),
                    ("C07_case_B_wharf_s2_no_watermill", False),
                    ("F06_fresh_era2_watermill_s2_no_wharf", False),
                    ("F07_fresh_era2_wonder_25pct", False),
                ):
                    r_sm = page.evaluate(f"""async () => {{
                        window.__E2_DEBUG__.selectSync({{ hasParam: false }});
                        await window.__E2_DEBUG__.seekFrame(120);
                        window.__E2_DEBUG__.selectSync({{ hasParam: true, rawParam: '{sid_check}' }});
                        const st = window.__E2_DEBUG__.getState();
                        const cs = window.__E2_DEBUG__.getCanvasStats();
                        return {{ id: '{sid_check}', verdict: st.verdict, canPlay: Boolean(st.canPlayHarborDemo), handcrafted: (st.verdict === 'ALLOWED_HANDCRAFTED_DEMO_ONLY'), nonClearedPixels: cs.nonClearedPixels, overlay: cs.blockedOverlayVisible, simDispatch: st.simDispatchCount }};
                    }}""")
                    r_sm["expectedAllow"] = exp_allow
                    sample_matrix.append(r_sm)

                # 5. Test "先成功再失败" across failure inputs & URL ?sample= / ?sample=missing-id / ?sample=C01_river_locked_s0!
                s2f_results = []
                for fkind in ("null", "missing-id", "missing-fields", "bad-schema", "bad-style", "contradiction"):
                    res_f = page.evaluate(f"""async () => {{
                        window.__E2_DEBUG__.selectSync({{ hasParam: false }});
                        await window.__E2_DEBUG__.seekFrame(120);
                        window.__E2_DEBUG__.triggerFailCase('{fkind}');
                        const st = window.__E2_DEBUG__.getState();
                        const cs = window.__E2_DEBUG__.getCanvasStats();
                        return {{ verdict: st.verdict, playing: st.playing, canvasHasFrame: st.canvasHasFrame, nonClearedPixels: cs.nonClearedPixels, overlay: cs.blockedOverlayVisible, simDispatch: st.simDispatchCount }};
                    }}""")
                    s2f_results.append({"case": fkind, **res_f})

                # Also test blocked real sample C01_river_locked_s0
                c01_res = page.evaluate("""async () => {
                    window.__E2_DEBUG__.selectSync({ hasParam: false });
                    await window.__E2_DEBUG__.seekFrame(120);
                    window.__E2_DEBUG__.selectSync({ hasParam: true, rawParam: 'C01_river_locked_s0' });
                    const st = window.__E2_DEBUG__.getState();
                    const cs = window.__E2_DEBUG__.getCanvasStats();
                    return { verdict: st.verdict, playing: st.playing, canvasHasFrame: st.canvasHasFrame, nonClearedPixels: cs.nonClearedPixels, overlay: cs.blockedOverlayVisible, simDispatch: st.simDispatchCount };
                }""")
                s2f_results.append({"case": "C01_river_locked_s0", **c01_res})

                if vp_name == "720p":
                    page.screenshot(path=str(boards_dir / "e2_browser_fail_cleared.png"))

                # 6. Test Async Out-of-Order Race in real Chrome!
                race_res = page.evaluate("async () => await window.__E2_DEBUG__.runAsyncRaceDemo()")
                race_cs = page.evaluate("() => window.__E2_DEBUG__.getCanvasStats()")

                # 7. Test explicit URL `?sample=` (empty) and `?sample=missing-id` directly via navigation!
                page.goto(f"{base_url}/replay/index.html?sample=", wait_until="networkidle")
                url_empty = page.evaluate("() => ({ st: window.__E2_DEBUG__.getState(), cs: window.__E2_DEBUG__.getCanvasStats() })")
                page.goto(f"{base_url}/replay/index.html?sample=missing-id", wait_until="networkidle")
                url_missing = page.evaluate("() => ({ st: window.__E2_DEBUG__.getState(), cs: window.__E2_DEBUG__.getCanvasStats() })")

                matrix_ok = all(
                    (r["canPlay"] == r["expectedAllow"])
                    and (r["simDispatch"] == 0)
                    and ((r["expectedAllow"]) or (r["nonClearedPixels"] == 0 and r["overlay"]))
                    and (r["id"] != "H04_c_art_all_s2_demo" or r["handcrafted"] is True)
                    for r in sample_matrix
                )

                vp_ok = (
                    len(console_errors) == 0
                    and len(page_errors) == 0
                    and len(http_errors) == 0
                    and len(external_requests) == 0
                    and boot_st["resolutionKind"] == "DEFAULT_NO_PARAM_C13"
                    and scrub_st["completionEventCount"] == 1
                    and scrub_st["economicGain"] == 0
                    and scrub_st["simDispatchCount"] == 0
                    and bg_diff["diffPixels"] == 0
                    and step_layer_diffs["worker_off"]["diffPixels"] > step_layer_diffs["worker_crate_off"]["diffPixels"] > step_layer_diffs["worker_crate_ship_off"]["diffPixels"] >= 0
                    and reload_st["snapshotSha256Before"] == boot_st["snapshotSha256Before"]
                    and matrix_ok
                    and all((not r["playing"]) and (not r["canvasHasFrame"]) and r["nonClearedPixels"] == 0 and r["overlay"] for r in s2f_results)
                    and race_res["rFast"]["applied"] is True
                    and race_res["rSlow"]["stale"] is True
                    and race_cs["nonClearedPixels"] == 0
                    and url_empty["st"]["verdict"] == "REJECT_EXPLICIT_EMPTY_INPUT"
                    and url_empty["cs"]["nonClearedPixels"] == 0
                    and url_missing["st"]["verdict"] == "REJECT_UNKNOWN_SAMPLE_ID"
                    and url_missing["cs"]["nonClearedPixels"] == 0
                )
                if not vp_ok:
                    all_pass = False

                report["viewports"][vp_name] = {
                    "viewportPx": [vw, vh],
                    "pass": vp_ok,
                    "renderBackend": {
                        "stageCanvasContext": "CanvasRenderingContext2D (pre-baked multi-layer PNG compositor)",
                        "browserWebGLProbe": gl_info,
                    },
                    "actualCanvas": {
                        "intrinsicPx": [canvas_stats_ok["intrinsicWidth"], canvas_stats_ok["intrinsicHeight"]],
                        "renderedCssPx": [canvas_stats_ok["cssWidth"], canvas_stats_ok["cssHeight"]],
                    },
                    "samplingDurationSec": samp_dur,
                    "sampledFramesCount": len(sample_frames),
                    "softwareCanvasRenderTimeMs": {
                        "p50": pct(render_ms, 50),
                        "p95": pct(render_ms, 95),
                        "p99": pct(render_ms, 99),
                        "max": round(max(render_ms), 3) if render_ms else None,
                    },
                    "endToEndScrubStepTimeMs": {
                        "p50": pct(raf_deltas, 50),
                        "p95": pct(raf_deltas, 95),
                        "p99": pct(raf_deltas, 99),
                    },
                    "defaultNoParamBoot": {"kind": boot_st["resolutionKind"], "sampleId": boot_st["resolvedSampleId"], "sha256": boot_st["snapshotSha256Before"]},
                    "scrub136_239_136_andReverse": {"completionEventCount": scrub_st["completionEventCount"], "economicGain": scrub_st["economicGain"], "simDispatchCount": scrub_st["simDispatchCount"]},
                    "layerOffIdentityVsBgClean": bg_diff,
                    "sequentialLayerShutoffDiffs": step_layer_diffs,
                    "sampleMatrix": sample_matrix,
                    "reloadHashUnchanged": reload_st["snapshotSha256Before"] == boot_st["snapshotSha256Before"],
                    "successToFailCanvasCleared": s2f_results,
                    "asyncOutOfOrderRace": {"fastApplied": race_res["rFast"]["applied"], "slowStaleDiscarded": race_res["rSlow"]["stale"], "nonClearedPixels": race_cs["nonClearedPixels"]},
                    "urlExplicitEmptyRejected": url_empty["st"]["verdict"],
                    "urlMissingIdRejected": url_missing["st"]["verdict"],
                    "errors": {"console": console_errors, "page": page_errors, "http": http_errors, "externalRequests": external_requests},
                }

                # 8. Unmarked MP4 HTML5 <video> decode check at this viewport!
                page.set_content("""<!DOCTYPE html><html><body style="margin:0;background:#000;">
                    <video id="v" muted playsinline preload="auto" style="width:100vw;height:100vh;object-fit:contain;"></video>
                </body></html>""")
                vid_qa = page.evaluate("""async (srcUrl) => {
                    const v = document.getElementById('v');
                    await new Promise((res, rej) => {
                        const timer = setTimeout(() => rej('video metadata timeout'), 15000);
                        const done = () => { clearTimeout(timer); res(); };
                        v.onloadedmetadata = done;
                        v.onerror = () => { clearTimeout(timer); rej('video load error: ' + (v.error ? v.error.code : 'unknown')); };
                        v.src = srcUrl;
                        v.load();
                        if (v.readyState >= 1) done();
                    });
                    const t0 = performance.now();
                    await v.play();
                    await new Promise((res) => setTimeout(res, 2200));
                    v.pause();
                    const elapsedSec = (performance.now() - t0) / 1000.0;
                    const q = v.getVideoPlaybackQuality ? v.getVideoPlaybackQuality() : null;
                    return {
                        videoWidth: v.videoWidth,
                        videoHeight: v.videoHeight,
                        durationSec: Number(v.duration.toFixed(3)),
                        currentTimeAfterSampleSec: Number(v.currentTime.toFixed(3)),
                        wallSampleSec: Number(elapsedSec.toFixed(3)),
                        totalVideoFrames: q ? q.totalVideoFrames : null,
                        droppedVideoFrames: q ? q.droppedVideoFrames : null
                    };
                }""", f"{base_url}/movies/e2_unloading_unmarked.mp4")
                vid_pass = (vid_qa["videoWidth"] == 1344 and vid_qa["videoHeight"] == 756 and vid_qa["currentTimeAfterSampleSec"] > 1.0)
                if not vid_pass:
                    all_pass = False
                report["videoDecodeQa"][vp_name] = {"pass": vid_pass, **vid_qa}
                print(f"[BROWSER QA] Finished viewport {vp_name}: pass={vp_ok}, videoPass={vid_pass}, videoFrames={vid_qa['totalVideoFrames']}", flush=True)
                ctx.close()

            browser.close()

        report["summary"] = {"allViewportsAndVideoPass": all_pass, "status": "PASS" if all_pass else "FAIL"}
        out_json = qa_dir / "e2_browser_qa.json"
        out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"[BROWSER QA] status={report['summary']['status']} -> {out_json}", flush=True)
        for vp, d in report["viewports"].items():
            print(f"  {vp}: pass={d['pass']} canvas={d['actualCanvas']['renderedCssPx']} renderMs P50/P95/P99={d['softwareCanvasRenderTimeMs']['p50']}/{d['softwareCanvasRenderTimeMs']['p95']}/{d['softwareCanvasRenderTimeMs']['p99']} layerOffDiff={d['layerOffIdentityVsBgClean']['diffPixels']}px video={report['videoDecodeQa'][vp]['totalVideoFrames']}f", flush=True)
        if not all_pass:
            raise SystemExit(1)
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    main()
