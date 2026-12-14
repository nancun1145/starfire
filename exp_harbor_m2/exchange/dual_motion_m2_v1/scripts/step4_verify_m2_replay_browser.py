#!/usr/bin/env python3
"""
exp_harbor_m2 / scripts / step4_verify_m2_replay_browser.py
Serves ONLY exp_harbor_m2/ via a local HTTP Range-capable server and executes real
headless Playwright Chromium end-to-end QA:
  1. 0 console errors, 0 page errors, 0 failed HTTP requests.
  2. Records actual canvas size (1344x756), Chromium version, and render backend.
  3. Runs exact spec state-machine test sequence:
       f119 -> f120 -> f130 -> f136 -> f136 camera switch (paused, frame MUST NOT advance)
       -> scrub back to f110 -> cross f136 again (shipmentCount MUST stay 1!) -> f161
       -> explicit Replay -> re-armed -> cross f136 -> shipmentCount == 1; simDispatch == 0.
  4. Full-frame pixel parity vs offline Python linear Rec.709 reference on BOTH cameras
     (Cam_E0_Work & Cam_M1_Lookback across f111, f120, f130, f136, f161).
  5. All-dynamic-off -> exact 0 diff px vs each camera's clean plate (zero shadow/worker residue).
  6. Ship-off clears water -> 0 water residue on both cameras.
  7. C01_river_locked_s0 gate -> blocked banner visible, canvas cleared, simDispatch == 0.
  8. Real <video> decode check across all unmarked MP4s (readyState, width, height, duration).
  9. Warm software render timings (p50/p95/max ms) + 720p & 1080p browser screenshots.
"""
import argparse
import base64
import functools
import http.server
import io
import json
import os
import re
import socketserver
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright


class RangeHTTPRequestHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def send_head(self):
        path = self.translate_path(self.path)
        if not os.path.isfile(path):
            return super().send_head()
        rng = self.headers.get("Range")
        if not rng:
            return super().send_head()
        m = re.match(r"bytes=(\d+)-(\d*)", rng)
        if not m:
            return super().send_head()
        size = os.path.getsize(path)
        start = int(m.group(1))
        end = int(m.group(2)) if m.group(2) else size - 1
        end = min(end, size - 1)
        if start > end or start >= size:
            self.send_error(416, "Requested Range Not Satisfiable")
            return None
        f = open(path, "rb")
        f.seek(start)
        length = end - start + 1
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(length))
        self.end_headers()
        self._range_remaining = length
        return f

    def copyfile(self, source, outputfile):
        rem = getattr(self, "_range_remaining", None)
        if rem is None:
            return super().copyfile(source, outputfile)
        self._range_remaining = None
        while rem > 0:
            chunk = source.read(min(65536, rem))
            if not chunk:
                break
            outputfile.write(chunk)
            rem -= len(chunk)


class ReusableTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True


def decode_data_url_rgb(data_url: str) -> np.ndarray:
    raw = base64.b64decode(data_url.split(",", 1)[1])
    return np.asarray(Image.open(io.BytesIO(raw)).convert("RGB"), dtype=np.uint8)


def main():
    t0 = time.time()
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()
    out_dir = args.out_dir.resolve()
    ss_dir = out_dir / "qa/browser_screenshots"
    ss_dir.mkdir(parents=True, exist_ok=True)

    # Serve ONLY exp_harbor_m2/!
    handler = functools.partial(RangeHTTPRequestHandler, directory=str(out_dir))
    httpd = ReusableTCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()

    console_errors = []
    page_errors = []
    failed_requests = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            browser_version = browser.version
            context = browser.new_context(viewport={"width": 1280, "height": 720})
            page = context.new_page()
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            page.on("requestfailed", lambda r: failed_requests.append({"url": r.url, "err": r.failure}))
            page.on("response", lambda r: failed_requests.append({"url": r.url, "status": r.status}) if r.status >= 400 else None)

            url = f"http://127.0.0.1:{port}/replay/index.html?sample=C13_wonder_100pct_complete&frame=111"
            page.goto(url, wait_until="networkidle")
            page.wait_for_function("() => window.__M2_REPLAY__ && window.__M2_REPLAY__.getState().ready === true", timeout=30000)

            init_st = page.evaluate("() => window.__M2_REPLAY__.getState()")
            user_agent = page.evaluate("() => navigator.userAgent")

            # 1. Mandatory spec deterministic test sequence:
            #    f119 -> f120 -> f130 -> f136 -> f136 camera switch -> f110 -> f136 -> f161 -> Replay -> f136
            seq_log = []
            async_eval = lambda expr: page.evaluate(f"async () => {{ {expr} return window.__M2_REPLAY__.getState(); }}")

            page.evaluate("async () => { await window.__M2_REPLAY__.replayFromStart(); await window.__M2_REPLAY__.setCamera('Cam_E0_Work'); }")
            for step_name, js in [
                ("step1_f119_work", "await window.__M2_REPLAY__.setWorldFrame(119);"),
                ("step2_f120_work", "await window.__M2_REPLAY__.setWorldFrame(120);"),
                ("step3_f130_work", "await window.__M2_REPLAY__.setWorldFrame(130);"),
                ("step4_f136_work_fires_once", "await window.__M2_REPLAY__.setWorldFrame(136);"),
                ("step5_f136_switch_to_lookback_paused", "await window.__M2_REPLAY__.setCamera('Cam_M1_Lookback');"),
                ("step6_scrub_back_to_f110", "await window.__M2_REPLAY__.setWorldFrame(110);"),
                ("step7_cross_f136_again_no_double_fire", "await window.__M2_REPLAY__.setWorldFrame(136);"),
                ("step8_f161_lookback", "await window.__M2_REPLAY__.setWorldFrame(161);"),
                ("step9_explicit_replay_resets", "await window.__M2_REPLAY__.replayFromStart();"),
                ("step10_cross_f136_after_replay_fires", "await window.__M2_REPLAY__.setWorldFrame(136);"),
            ]:
                st = async_eval(js)
                seq_log.append({
                    "step": step_name,
                    "camera": st["camera"],
                    "worldFrame": st["worldFrame"],
                    "shipmentCount": st["shipmentCount"],
                    "shipmentArmed": st["shipmentArmed"],
                    "simDispatch": st["simDispatch"],
                })

            # Strict assertions on the sequence!
            by_step = {x["step"]: x for x in seq_log}
            assert by_step["step1_f119_work"]["shipmentCount"] == 0
            assert by_step["step2_f120_work"]["shipmentCount"] == 0
            assert by_step["step3_f130_work"]["shipmentCount"] == 0
            assert by_step["step4_f136_work_fires_once"]["shipmentCount"] == 1
            assert by_step["step5_f136_switch_to_lookback_paused"]["worldFrame"] == 136
            assert by_step["step5_f136_switch_to_lookback_paused"]["camera"] == "Cam_M1_Lookback"
            assert by_step["step5_f136_switch_to_lookback_paused"]["shipmentCount"] == 1
            assert by_step["step6_scrub_back_to_f110"]["worldFrame"] == 110
            assert by_step["step6_scrub_back_to_f110"]["shipmentCount"] == 1
            assert by_step["step7_cross_f136_again_no_double_fire"]["shipmentCount"] == 1
            assert by_step["step8_f161_lookback"]["shipmentCount"] == 1
            assert by_step["step9_explicit_replay_resets"]["shipmentCount"] == 0
            assert by_step["step9_explicit_replay_resets"]["shipmentArmed"] is True
            assert by_step["step10_cross_f136_after_replay_fires"]["shipmentCount"] == 1
            assert all(x["simDispatch"] == 0 for x in seq_log)

            # 2. Paused camera switch clock-freeze checks across f111, f120, f136
            paused_switch_checks = []
            for f in (111, 120, 136):
                page.evaluate(f"async () => {{ await window.__M2_REPLAY__.setCamera('Cam_E0_Work'); await window.__M2_REPLAY__.setWorldFrame({f}); }}")
                before = page.evaluate("() => window.__M2_REPLAY__.getState()")
                after = page.evaluate("async () => { await window.__M2_REPLAY__.setCamera('Cam_M1_Lookback'); return window.__M2_REPLAY__.getState(); }")
                assert before["worldFrame"] == after["worldFrame"] == f
                assert before["shipmentCount"] == after["shipmentCount"]
                paused_switch_checks.append({"frame": f, "beforeFrame": before["worldFrame"], "afterFrame": after["worldFrame"], "clockFrozen": True})

            # 3. Full-frame pixel parity vs offline Python linear Rec.709 reference on BOTH cameras
            parity_results = {}
            for cam, ref_dir, ref_prefix in [
                ("Cam_E0_Work", out_dir / "data/_comp_e6_work", "work"),
                ("Cam_M1_Lookback", out_dir / "data/_comp_m2_lookback", "lookback"),
            ]:
                parity_results[cam] = {}
                for f in (111, 120, 130, 136, 161):
                    page.evaluate(f"async () => {{ await window.__M2_REPLAY__.setCamera('{cam}'); await window.__M2_REPLAY__.setWorldFrame({f}); }}")
                    got = decode_data_url_rgb(page.evaluate("() => window.__M2_REPLAY__.getCanvasDataURL()"))
                    ref_p = ref_dir / f"f{f:03d}.png"
                    if not ref_p.exists():
                        ref_p = out_dir / f"qa/parity_refs/{ref_prefix}_f{f:03d}.png"
                    ref = np.asarray(Image.open(ref_p).convert("RGB"), dtype=np.uint8)
                    diff = np.abs(got.astype(np.int16) - ref.astype(np.int16)).max(axis=-1)
                    parity_results[cam][f"f{f:03d}"] = {
                        "max_abs_lsb": int(diff.max()),
                        "gt2_px": int(np.sum(diff > 2)),
                        "gt1_px": int(np.sum(diff > 1)),
                    }
                    assert int(diff.max()) <= 2, f"Parity failed on {cam} f{f:03d}: max={int(diff.max())}"

            # 4. All-Dynamic-Off clean plate 0-px parity + Ship-Off clears water on BOTH cameras
            layer_off_checks = {}
            for cam, plate_p in [
                ("Cam_E0_Work", out_dir / "layers/replay_staged/work_e6_static/plate.png"),
                ("Cam_M1_Lookback", out_dir / "layers/replay_staged/m1_static/m1_plate.png"),
            ]:
                plate_ref = np.asarray(Image.open(plate_p).convert("RGB"), dtype=np.uint8)
                page.evaluate(f"async () => {{ await window.__M2_REPLAY__.setCamera('{cam}'); await window.__M2_REPLAY__.setWorldFrame(111); await window.__M2_REPLAY__.setLayers({{bg:true,shadow:false,water:false,ship:false,worker:false,crate:false}}); }}")
                got_off = decode_data_url_rgb(page.evaluate("() => window.__M2_REPLAY__.getCanvasDataURL()"))
                off_diff = int(np.sum(np.abs(got_off.astype(np.int16) - plate_ref.astype(np.int16)).max(axis=-1) > 0))

                # Ship OFF with water ON -> water MUST clear to 0 residue!
                page.evaluate("async () => { await window.__M2_REPLAY__.setLayers({bg:true,shadow:false,water:true,ship:false,worker:false,crate:false}); }")
                got_ship_off = decode_data_url_rgb(page.evaluate("() => window.__M2_REPLAY__.getCanvasDataURL()"))
                ship_off_water_diff = int(np.sum(np.abs(got_ship_off.astype(np.int16) - plate_ref.astype(np.int16)).max(axis=-1) > 0))

                assert off_diff == 0, f"All-dynamic-off residue on {cam}: {off_diff}"
                assert ship_off_water_diff == 0, f"Ship-off water residue on {cam}: {ship_off_water_diff}"
                layer_off_checks[cam] = {"all_dynamic_off_diff_px": off_diff, "ship_off_water_residue_px": ship_off_water_diff}

            # Restore all layers
            page.evaluate("async () => { await window.__M2_REPLAY__.setLayers({bg:true,shadow:true,water:true,ship:true,worker:true,crate:true}); }")

            # 5. Capture crisp 720p UI screenshots & 1080p Pure-Mode screenshots for visual audit!
            page.set_viewport_size({"width": 1280, "height": 720})
            page.evaluate("async () => { window.__M2_REPLAY__.setPureMode(false); await window.__M2_REPLAY__.setCamera('Cam_E0_Work'); await window.__M2_REPLAY__.setWorldFrame(111); }")
            page.screenshot(path=str(ss_dir / "m2_ui_720p_work_f111.png"))
            page.evaluate("async () => { await window.__M2_REPLAY__.setCamera('Cam_M1_Lookback'); }")
            page.screenshot(path=str(ss_dir / "m2_ui_720p_lookback_f111.png"))
            page.evaluate("async () => { await window.__M2_REPLAY__.setWorldFrame(136); }")
            page.screenshot(path=str(ss_dir / "m2_ui_720p_lookback_f136.png"))

            # 6. C01_river_locked_s0 gate block check + screenshot
            page.evaluate("async () => { await window.__M2_REPLAY__.setBuildState('C01_river_locked_s0'); }")
            banner_vis = page.locator("#blockedBanner").is_visible()
            c01_st = page.evaluate("() => window.__M2_REPLAY__.getState()")
            got_c01 = decode_data_url_rgb(page.evaluate("() => window.__M2_REPLAY__.getCanvasDataURL()"))
            c01_nonzero_px = int(np.sum(got_c01.max(axis=-1) > 0))
            assert banner_vis and c01_nonzero_px == 0 and c01_st["simDispatch"] == 0
            page.screenshot(path=str(ss_dir / "m2_ui_720p_blocked_C01.png"))

            # Restore C13 + 1080p pure mode screenshots
            page.set_viewport_size({"width": 1920, "height": 1080})
            page.evaluate("async () => { await window.__M2_REPLAY__.setBuildState('C13_wonder_100pct_complete'); window.__M2_REPLAY__.setPureMode(true); await window.__M2_REPLAY__.setCamera('Cam_M1_Lookback'); await window.__M2_REPLAY__.setWorldFrame(120); }")
            page.screenshot(path=str(ss_dir / "m2_pure_1080p_lookback_f120.png"))
            page.evaluate("async () => { await window.__M2_REPLAY__.setCamera('Cam_E0_Work'); }")
            page.screenshot(path=str(ss_dir / "m2_pure_1080p_work_f120.png"))
            page.evaluate("() => window.__M2_REPLAY__.setPureMode(false)")

            # 7. Warm software render benchmark across 20 cached frames on each camera
            warm_ms = {}
            for cam in ("Cam_E0_Work", "Cam_M1_Lookback"):
                times = page.evaluate(f"""async () => {{
                    await window.__M2_REPLAY__.setCamera('{cam}');
                    const fs = [110,111,112,113,114,115,116,117,118,119,120,121,122,123,124,125,126,127,128,129];
                    for (const f of fs) await window.__M2_REPLAY__.setWorldFrame(f);
                    const out = [];
                    for (const f of fs) {{
                        const t0 = performance.now();
                        await window.__M2_REPLAY__.setWorldFrame(f);
                        out.push(performance.now() - t0);
                    }}
                    return out;
                }}""")
                arr = np.array(times, dtype=np.float64)
                warm_ms[cam] = {
                    "samples": len(times),
                    "p50_ms": round(float(np.percentile(arr, 50)), 2),
                    "p95_ms": round(float(np.percentile(arr, 95)), 2),
                    "max_ms": round(float(arr.max()), 2),
                    "implied_software_fps_at_p50": round(1000.0 / max(0.1, float(np.percentile(arr, 50))), 1),
                }

            # 8. Real <video> decode check on all unmarked MP4s!
            movies_list = init_st["movies"]
            video_checks = []
            for m in movies_list:
                v_url = f"http://127.0.0.1:{port}/movies/" + Path(m["url"]).name
                v_res = page.evaluate(f"""async () => {{
                    const v = document.createElement('video');
                    v.muted = true; v.preload = 'auto'; v.src = '{v_url}';
                    const t0 = performance.now();
                    await new Promise((res, rej) => {{
                        v.onloadeddata = () => res();
                        v.onerror = () => rej(new Error('video decode error'));
                        setTimeout(() => rej(new Error('video timeout')), 10000);
                    }});
                    return {{
                        readyState: v.readyState,
                        videoWidth: v.videoWidth,
                        videoHeight: v.videoHeight,
                        duration: Number(v.duration.toFixed(3)),
                        decodeReadyMs: Number((performance.now() - t0).toFixed(1))
                    }};
                }}""")
                assert v_res["readyState"] >= 2 and v_res["videoWidth"] > 0
                video_checks.append({"id": m["id"], "file": Path(m["url"]).name, **v_res})

            browser.close()

        assert len(console_errors) == 0, f"Console errors: {console_errors}"
        assert len(page_errors) == 0, f"Page errors: {page_errors}"
        assert len(failed_requests) == 0, f"Failed requests: {failed_requests}"

        report = {
            "schema": "starfire_m2_browser_qa_v1",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "elapsed_s": round(time.time() - t0, 2),
            "verdict": "PASS",
            "environment": {
                "browser": f"Playwright Headless Chromium {browser_version}",
                "user_agent": user_agent,
                "canvas_size": init_st["canvasSize"],
                "render_backend": init_st["renderBackend"],
                "real_device_gpu_tested": False,
                "note": "All timings below are remote Linux VM software rendering & video decode only; real-device GPU FPS is untested.",
            },
            "errors": {
                "console_errors": console_errors,
                "page_errors": page_errors,
                "failed_http_requests": failed_requests,
            },
            "mandatory_sequence_test": seq_log,
            "paused_camera_switch_checks": paused_switch_checks,
            "full_frame_parity_vs_python_linear": parity_results,
            "layer_off_and_ship_off_checks": layer_off_checks,
            "c01_gate_block_check": {
                "blocked_banner_visible": banner_vis,
                "canvas_nonzero_px": c01_nonzero_px,
                "simDispatch": c01_st["simDispatch"],
            },
            "warm_software_render_ms": warm_ms,
            "video_decode_checks": video_checks,
        }
        (out_dir / "qa/m2_browser_qa.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
        print(json.dumps({
            "verdict": report["verdict"],
            "browser": report["environment"]["browser"],
            "render_backend": report["environment"]["render_backend"],
            "canvas_size": report["environment"]["canvas_size"],
            "parity": parity_results,
            "layer_off": layer_off_checks,
            "warm_software_render_ms": warm_ms,
            "videos_decoded": f"{len(video_checks)}/{len(movies_list)}",
        }, indent=2, ensure_ascii=False))
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    main()
