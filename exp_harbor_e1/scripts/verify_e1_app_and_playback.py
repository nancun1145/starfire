#!/usr/bin/env python3
"""
Experiment E0/E1 · Offline Review App & Original-Speed (1.0x) HTML5 Video Playback QA
Runs real headless Google Chrome (/usr/bin/google-chrome) via Playwright against a local
127.0.0.1 HTTP server rooted at exp_harbor_e1/.

Outputs:
  - shots/e1_ui_1280x720.png
  - shots/e1_pure_1280x720.png
  - shots/e1_ui_1920x1080.png
  - shots/e1_pure_1920x1080.png
  - shots/e1_gate_counterexample_1280x720.png
  - records/app_qa.json
  - records/playback_qa.json
  - logs/e1_app_browser.log
"""

from __future__ import annotations

import functools
import http.server
import json
import mimetypes
import os
import re
import socketserver
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

from playwright.sync_api import sync_playwright

EXP_ROOT = Path("/home/antigravity/nancun1145/starfire/exp_harbor_e1").resolve()
SHOTS_DIR = EXP_ROOT / "shots"
RECORDS_DIR = EXP_ROOT / "records"
LOGS_DIR = EXP_ROOT / "logs"
CHROME_BIN = "/usr/bin/google-chrome"

OFFLINE_PLAYBACK_DISCLAIMER_ZH = (
    "声明：本记录为浏览器 HTML5 <video> 在 1.0× 原速下解码播放 24 fps 离线 H.264 编码成片的实测结果，"
    "反映的是离线成片回放流畅度与解码完整性，绝对不代表游戏引擎实时渲染帧率（Real-time FPS）。"
    "Blender 离线渲染耗时与 PyAV 离线视频编码耗时已另行分列于 records/e0_metrics.json 与 records/e1_foot_metrics.json。"
)


class RangeHTTPRequestHandler(http.server.SimpleHTTPRequestHandler):
    """Static file handler with HTTP Byte-Range (206) support for smooth HTML5 <video> playback."""

    def __init__(self, *args, directory: str = str(EXP_ROOT), **kwargs):
        super().__init__(*args, directory=directory, **kwargs)

    def guess_type(self, path: str) -> str:
        ext = Path(path).suffix.lower()
        overrides = {
            ".webp": "image/webp",
            ".mp4": "video/mp4",
            ".json": "application/json; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".html": "text/html; charset=utf-8",
            ".png": "image/png",
            ".css": "text/css; charset=utf-8",
        }
        if ext in overrides:
            return overrides[ext]
        guessed, _ = mimetypes.guess_type(path)
        return guessed or "application/octet-stream"

    def log_message(self, format: str, *args: Any) -> None:
        # Silence noisy default stderr logging; requests are tracked via Playwright network listeners.
        pass

    def send_head(self):
        path = self.translate_path(self.path)
        if os.path.isdir(path):
            for idx in ("index.html", "index.htm"):
                cand = os.path.join(path, idx)
                if os.path.exists(cand):
                    path = cand
                    break
            else:
                return super().send_head()

        if not os.path.isfile(path):
            self.send_error(404, "File not found")
            return None

        ctype = self.guess_type(path)
        f = open(path, "rb")
        fs = os.fstat(f.fileno())
        file_len = fs.st_size
        range_hdr = self.headers.get("Range")

        if range_hdr:
            m = re.match(r"bytes=(\d*)-(\d*)", range_hdr)
            if m:
                start_s, end_s = m.group(1), m.group(2)
                if start_s == "" and end_s != "":
                    length = int(end_s)
                    start = max(0, file_len - length)
                    end = file_len - 1
                else:
                    start = int(start_s) if start_s else 0
                    end = int(end_s) if end_s else file_len - 1
                end = min(end, file_len - 1)
                if start > end or start >= file_len:
                    f.close()
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{file_len}")
                    self.end_headers()
                    return None
                chunk_len = end - start + 1
                self.send_response(206)
                self.send_header("Content-Type", ctype)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {start}-{end}/{file_len}")
                self.send_header("Content-Length", str(chunk_len))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                f.seek(start)
                self._range_remaining = chunk_len
                return f

        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(file_len))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self._range_remaining = None
        return f

    def copyfile(self, source, outputfile) -> None:
        rem = getattr(self, "_range_remaining", None)
        if rem is None:
            try:
                super().copyfile(source, outputfile)
            except (BrokenPipeError, ConnectionResetError):
                pass
            return
        bufsize = 64 * 1024
        try:
            while rem > 0:
                chunk = source.read(min(bufsize, rem))
                if not chunk:
                    break
                outputfile.write(chunk)
                rem -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass


class ThreadedTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_local_server(root_dir: Path) -> Tuple[ThreadedTCPServer, int]:
    handler = functools.partial(RangeHTTPRequestHandler, directory=str(root_dir))
    server = ThreadedTCPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, port


def run_qa() -> int:
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    log_lines: List[str] = []

    def log(msg: str) -> None:
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        line = f"[{ts}] {msg}"
        log_lines.append(line)
        print(line, flush=True)

    samples_json = json.loads((EXP_ROOT / "data/e1_samples.json").read_text(encoding="utf-8"))
    expected_hashes = {s["id"]: s["snapshotSha256"] for s in samples_json["samples"]}
    c13_expected_sha = expected_hashes["C13_wonder_100pct_complete"]
    f08_expected_sha = expected_hashes["F08_fresh_era2_wonder_complete"]

    server, port = start_local_server(EXP_ROOT)
    base_url = f"http://127.0.0.1:{port}"
    index_url = f"{base_url}/index.html"
    log(f"Started local Range-capable HTTP server at {base_url} serving {EXP_ROOT}")

    console_errors: List[Dict[str, Any]] = []
    console_warnings: List[Dict[str, Any]] = []
    page_errors: List[str] = []
    failed_requests: List[Dict[str, Any]] = []
    http_error_responses: List[Dict[str, Any]] = []
    external_requests: List[str] = []
    assertions: List[Dict[str, Any]] = []

    def check(name: str, condition: bool, detail: Any = None) -> None:
        rec = {"name": name, "passed": bool(condition), "detail": detail}
        assertions.append(rec)
        status = "PASS" if condition else "FAIL"
        log(f"ASSERT [{status}] {name} :: {detail}")

    def attach_page_listeners(page, tag: str) -> None:
        def on_console(msg):
            loc = msg.location or {}
            txt = msg.text
            if msg.type == "error":
                console_errors.append({"tag": tag, "text": txt, "location": loc})
                log(f"CONSOLE.ERROR ({tag}): {txt}")
            elif msg.type == "warning":
                console_warnings.append({"tag": tag, "text": txt, "location": loc})
                log(f"CONSOLE.WARN ({tag}): {txt}")

        def on_pageerror(err):
            s = str(err)
            page_errors.append(f"[{tag}] {s}")
            log(f"PAGEERROR ({tag}): {s}")

        def on_request(req):
            url = req.url
            if not (url.startswith(base_url) or url.startswith("data:") or url.startswith("blob:")):
                external_requests.append(f"[{tag}] {url}")
                log(f"EXTERNAL_REQUEST ({tag}): {url}")

        def on_requestfailed(req):
            failure = req.failure or "unknown"
            # Note: Chrome legitimately cancels an in-flight range fetch when video src is switched intentionally;
            # however we still inspect and expect zero failures in normal navigation & playback.
            failed_requests.append({"tag": tag, "url": req.url, "method": req.method, "failure": failure})
            log(f"REQUEST_FAILED ({tag}): {req.url} -> {failure}")

        def on_response(resp):
            if resp.status >= 400:
                http_error_responses.append({"tag": tag, "url": resp.url, "status": resp.status})
                log(f"HTTP_ERROR ({tag}): {resp.status} {resp.url}")

        page.on("console", on_console)
        page.on("pageerror", on_pageerror)
        page.on("request", on_request)
        page.on("requestfailed", on_requestfailed)
        page.on("response", on_response)

    sample_qa_results: List[Dict[str, Any]] = []
    hash_audit_stages: Dict[str, Any] = {}
    screenshots_captured: Dict[str, Dict[str, Any]] = {}
    playback_runs: List[Dict[str, Any]] = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                executable_path=CHROME_BIN,
                headless=True,
                args=[
                    "--no-sandbox",
                    "--disable-setuid-sandbox",
                    "--autoplay-policy=no-user-gesture-required",
                ],
            )
            chrome_version = browser.version
            log(f"Launched real headless Chrome: {CHROME_BIN} ({chrome_version})")

            # =========================================================================
            # PART 1: INTERACTIVE APP QA + SCREENSHOTS AT 1280x720 (DPR=1)
            # =========================================================================
            ctx_720 = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
            page = ctx_720.new_page()
            attach_page_listeners(page, "app_720p")

            page.goto(index_url, wait_until="networkidle")
            page.evaluate("() => window.E1_APP.waitReady()")
            init_state = page.evaluate("() => window.E1_APP.getState()")
            log(f"Initial boot state: sample={init_state['sampleKey']} verdict={init_state['gateVerdict']} tab={init_state['activeTab']}")
            check("app_boots_ready_on_C13", init_state["ready"] and init_state["sampleKey"] == "C13" and init_state["gateVerdict"] == "ALLOWED", init_state["gateVerdict"])

            # Verify initial hashes before any interaction
            h_before = page.evaluate("() => window.E1_APP.verifySnapshotHashes()")
            hash_audit_stages["initial_load"] = {
                "allUnchanged": h_before["allUnchanged"],
                "simDispatchCount": h_before["simDispatchCount"],
                "C13": h_before["samples"]["C13"]["after"],
                "F08": h_before["samples"]["F08"]["after"],
            }
            check("initial_C13_sha256_matches_locked", h_before["samples"]["C13"]["after"] == c13_expected_sha, h_before["samples"]["C13"]["after"])
            check("initial_F08_sha256_matches_locked", h_before["samples"]["F08"]["after"] == f08_expected_sha, h_before["samples"]["F08"]["after"])

            # Test ALL 7 locked samples + ALL 3 mutated C13 counterexamples via real button clicks in live UI!
            expected_matrix = [
                ("C13", "ALLOWED", True, True, False, True, False),
                ("F08", "ALLOWED", True, True, False, True, False),
                ("H04", "ALLOWED_HANDCRAFTED_DEMO_ONLY", True, True, True, False, False),
                ("F06", "L2_SAFE_FALLBACK", True, False, False, True, True),
                ("C07", "L2_SAFE_FALLBACK", True, False, False, True, True),
                ("F07", "L2_SAFE_FALLBACK", True, False, False, True, True),
                ("F05", "L2_SAFE_FALLBACK", True, False, False, True, True),
                ("CE1", "REJECT_UNSUPPORTED_SCHEMA", False, False, False, False, True),
                ("CE2", "REJECT_INVALID_ZONE_ERA_STYLE", False, False, False, False, True),
                ("CE3", "REJECT_CONTRADICTORY_SNAPSHOT", False, False, False, False, True),
            ]

            for (skey, exp_verdict, exp_l2, exp_demo, exp_hc, exp_eng, exp_lock_vis) in expected_matrix:
                page.click(f'.sample-btn[data-sample="{skey}"]')
                st = page.evaluate("() => window.E1_APP.getState()")
                hc_badge_vis = page.locator("#wdHandcrafted").is_visible()
                rec = {
                    "sampleKey": skey,
                    "sampleId": st["sampleId"],
                    "verdict": st["gateVerdict"],
                    "canRenderL2": st["canRenderL2"],
                    "canPlayHarborDemo": st["canPlayHarborDemo"],
                    "isHandcrafted": st["isHandcrafted"],
                    "engineVerified": st["engineVerified"],
                    "handcraftedBadgeVisible": hc_badge_vis,
                    "gateOverlayVisible": st["gateOverlayVisible"],
                    "snapshotSha256Before": st["snapshotSha256Before"],
                    "snapshotSha256After": st["snapshotSha256After"],
                    "snapshotUnchanged": st["snapshotUnchanged"],
                    "simDispatchCount": st["simDispatchCount"],
                }
                sample_qa_results.append(rec)
                ok = (
                    st["gateVerdict"] == exp_verdict
                    and st["canRenderL2"] == exp_l2
                    and st["canPlayHarborDemo"] == exp_demo
                    and st["isHandcrafted"] == exp_hc
                    and st["engineVerified"] == exp_eng
                    and st["gateOverlayVisible"] == exp_lock_vis
                    and st["snapshotUnchanged"] is True
                    and st["simDispatchCount"] == 0
                    and (not exp_hc or hc_badge_vis)
                )
                check(f"live_ui_gate_{skey}", ok, f"verdict={st['gateVerdict']} demo={st['canPlayHarborDemo']} lockOverlay={st['gateOverlayVisible']} hcBadge={hc_badge_vis}")

                # Capture Screenshot #5 when CE3 (C13 with farm removed from unlockedZones) is active!
                if skey == "CE3":
                    page.wait_for_timeout(120)
                    shot_ce3 = SHOTS_DIR / "e1_gate_counterexample_1280x720.png"
                    page.screenshot(path=str(shot_ce3), full_page=False)
                    screenshots_captured["e1_gate_counterexample_1280x720.png"] = {
                        "path": str(shot_ce3),
                        "viewport": [1280, 720],
                        "dpr": 1,
                        "sampleKey": skey,
                        "verdict": st["gateVerdict"],
                        "bytes": shot_ce3.stat().st_size,
                    }
                    log(f"Captured {shot_ce3.name} ({shot_ce3.stat().st_size} bytes)")

            # Return to C13 and verify Tab 3 (Boards Gallery: all 6 boards loaded) & Tab 4 (Metrics Audit)
            page.click('.sample-btn[data-sample="C13"]')
            page.click('.nav-tab[data-tab="boards"]')
            page.wait_for_timeout(300)
            boards_loaded = page.evaluate("""() => {
                const imgs = Array.from(document.querySelectorAll('#boardsGrid img'));
                return imgs.map(im => ({ src: im.getAttribute('src'), complete: im.complete, w: im.naturalWidth, h: im.naturalHeight }));
            }""")
            all_boards_ok = len(boards_loaded) == 6 and all(b["complete"] and b["w"] > 0 for b in boards_loaded)
            check("tab3_all_6_boards_loaded", all_boards_ok, f"{len(boards_loaded)} boards")

            page.click('.nav-tab[data-tab="metrics"]')
            page.wait_for_timeout(150)
            metrics_tables = page.evaluate("() => document.querySelectorAll('#metricsContainer table.data-table').length")
            check("tab4_metrics_audit_tables_rendered", metrics_tables >= 4, f"tables={metrics_tables}")

            # Switch to Tab 2 (Frame-by-Frame Foot-Lock Inspector) and exercise scrubbing, markers, Pure Mode
            page.click('.nav-tab[data-tab="inspector"]')
            page.wait_for_timeout(150)
            default_markers = page.evaluate("() => window.E1_APP.getState().markers")
            check("tab2_markers_default_off_clean", all(v is False for v in default_markers.values()), default_markers)

            # Scrub through all key jump frames & verify canvas draws non-blank pixels
            for jf in [0, 26, 30, 34, 35, 120, 136, 141, 147, 200, 239]:
                page.evaluate(f"(f) => window.E1_APP.setFrame(f)", jf)
            # Toggle markers ON/OFF
            page.evaluate("() => window.E1_APP.setMarkers({ controller: true, skeleton: true, sole: true, pin: true, loupe: true })")
            page.evaluate("() => window.E1_APP.setMarkers({ controller: false, skeleton: false, sole: true, pin: true, loupe: true })")
            page.evaluate("() => window.E1_APP.setFrame(34)")
            page.wait_for_timeout(180)

            # Verify canvas pixel diversity & loupe visibility at f=34
            canvas_check = page.evaluate("""() => {
                const c = document.getElementById('inspectorCanvas');
                const ctx = c.getContext('2d');
                const d = ctx.getImageData(920, 380, 40, 40).data;
                let minV = 255, maxV = 0;
                for (let i = 0; i < d.length; i += 4) {
                    if (d[i] < minV) minV = d[i];
                    if (d[i] > maxV) maxV = d[i];
                }
                const loupeVis = document.getElementById('loupeWrapper').classList.contains('visible');
                return { minV, maxV, loupeVis, frame: window.E1_APP.getState().frame };
            }""")
            check("tab2_canvas_and_loupe_rendered_f34", canvas_check["maxV"] > canvas_check["minV"] and canvas_check["loupeVis"], canvas_check)

            # Screenshot #1: e1_ui_1280x720.png (Tab 2 at f=34 with sole + pin + 4x loupe ON)
            shot_ui_720 = SHOTS_DIR / "e1_ui_1280x720.png"
            page.screenshot(path=str(shot_ui_720), full_page=False)
            screenshots_captured["e1_ui_1280x720.png"] = {
                "path": str(shot_ui_720),
                "viewport": [1280, 720],
                "dpr": 1,
                "tab": "inspector",
                "frame": 34,
                "markers": page.evaluate("() => window.E1_APP.getState().markers"),
                "pureMode": False,
                "bytes": shot_ui_720.stat().st_size,
            }
            log(f"Captured {shot_ui_720.name} ({shot_ui_720.stat().st_size} bytes)")

            # Screenshot #2: e1_pure_1280x720.png (Pure Mode via 'f' key with markers OFF at f=34)
            page.evaluate("() => window.E1_APP.setMarkers({ controller: false, skeleton: false, sole: false, pin: false, loupe: false })")
            page.keyboard.press("f")
            page.wait_for_timeout(150)
            pure_st = page.evaluate("() => window.E1_APP.getState()")
            check("pure_mode_key_F_activates", pure_st["pureMode"] is True, pure_st["pureMode"])

            shot_pure_720 = SHOTS_DIR / "e1_pure_1280x720.png"
            page.screenshot(path=str(shot_pure_720), full_page=False)
            screenshots_captured["e1_pure_1280x720.png"] = {
                "path": str(shot_pure_720),
                "viewport": [1280, 720],
                "dpr": 1,
                "tab": "inspector",
                "frame": 34,
                "markers": pure_st["markers"],
                "pureMode": True,
                "bytes": shot_pure_720.stat().st_size,
            }
            log(f"Captured {shot_pure_720.name} ({shot_pure_720.stat().st_size} bytes)")

            # Press Escape to exit Pure Mode
            page.keyboard.press("Escape")
            page.wait_for_timeout(100)
            check("pure_mode_key_Esc_exits", page.evaluate("() => window.E1_APP.getState().pureMode") is False, "Esc restored UI")

            # Verify all 10 D-Gate sample buttons fit inside 1280px viewport without horizontal clipping
            dgate_fit = page.evaluate("""() => {
                const row = document.querySelector('.dgate-samples-row');
                return { scrollWidth: row.scrollWidth, clientWidth: row.clientWidth, overflow: row.scrollWidth > row.clientWidth + 1 };
            }""")
            check("dgate_all_10_buttons_fit_1280px_no_clip", not dgate_fit["overflow"], dgate_fit)

            # Exercise video switching on Tab 1 (await clean Blob fetch & metadata for each video)
            page.click('.nav-tab[data-tab="videos"]')
            for vkey in ["e0_whitebox", "e1_compare", "expc_35mm", "expc_29mm", "e1_rebake"]:
                page.evaluate("(k) => window.E1_APP.selectVideo(k, 'fit')", vkey)
                page.wait_for_function("() => document.getElementById('mainVideo').readyState >= 1", timeout=10000)

            # Exercise F08 fresh playthrough sample as well
            page.click('.sample-btn[data-sample="F08"]')
            page.click('.nav-tab[data-tab="inspector"]')
            page.evaluate("() => window.E1_APP.setFrame(120)")
            page.evaluate("() => window.E1_APP.setFrame(34)")

            h_after_ops = page.evaluate("() => window.E1_APP.verifySnapshotHashes()")
            hash_audit_stages["after_scrub_markers_tabs_videos_counterexamples"] = {
                "allUnchanged": h_after_ops["allUnchanged"],
                "simDispatchCount": h_after_ops["simDispatchCount"],
                "C13": h_after_ops["samples"]["C13"]["after"],
                "F08": h_after_ops["samples"]["F08"]["after"],
            }
            check(
                "C13_F08_sha256_unchanged_after_full_ui_ops",
                h_after_ops["allUnchanged"]
                and h_after_ops["simDispatchCount"] == 0
                and h_after_ops["samples"]["C13"]["after"] == c13_expected_sha
                and h_after_ops["samples"]["F08"]["after"] == f08_expected_sha,
                hash_audit_stages["after_scrub_markers_tabs_videos_counterexamples"],
            )

            # Full page.reload() and re-verify C13 & F08 hashes + simDispatchCount === 0
            page.reload(wait_until="networkidle")
            page.evaluate("() => window.E1_APP.waitReady()")
            h_after_reload = page.evaluate("() => window.E1_APP.verifySnapshotHashes()")
            hash_audit_stages["after_full_page_reload"] = {
                "allUnchanged": h_after_reload["allUnchanged"],
                "simDispatchCount": h_after_reload["simDispatchCount"],
                "C13": h_after_reload["samples"]["C13"]["after"],
                "F08": h_after_reload["samples"]["F08"]["after"],
            }
            check(
                "C13_F08_sha256_unchanged_after_page_reload",
                h_after_reload["allUnchanged"]
                and h_after_reload["simDispatchCount"] == 0
                and h_after_reload["samples"]["C13"]["after"] == c13_expected_sha
                and h_after_reload["samples"]["F08"]["after"] == f08_expected_sha,
                hash_audit_stages["after_full_page_reload"],
            )

            ctx_720.close()

            # =========================================================================
            # PART 2: SCREENSHOTS AT 1920x1080 (DPR=1)
            # =========================================================================
            ctx_1080 = browser.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
            page_1080 = ctx_1080.new_page()
            attach_page_listeners(page_1080, "app_1080p")

            page_1080.goto(index_url, wait_until="networkidle")
            page_1080.evaluate("() => window.E1_APP.waitReady()")
            page_1080.click('.sample-btn[data-sample="C13"]')
            page_1080.click('.nav-tab[data-tab="inspector"]')
            page_1080.evaluate("() => { window.E1_APP.setFrame(34); window.E1_APP.setMarkers({ controller: false, skeleton: false, sole: true, pin: true, loupe: true }); }")
            page_1080.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
            page_1080.wait_for_timeout(150)

            # Screenshot #3: e1_ui_1920x1080.png
            shot_ui_1080 = SHOTS_DIR / "e1_ui_1920x1080.png"
            page_1080.screenshot(path=str(shot_ui_1080), full_page=False)
            screenshots_captured["e1_ui_1920x1080.png"] = {
                "path": str(shot_ui_1080),
                "viewport": [1920, 1080],
                "dpr": 1,
                "tab": "inspector",
                "frame": 34,
                "markers": page_1080.evaluate("() => window.E1_APP.getState().markers"),
                "pureMode": False,
                "bytes": shot_ui_1080.stat().st_size,
            }
            log(f"Captured {shot_ui_1080.name} ({shot_ui_1080.stat().st_size} bytes)")

            # Screenshot #4: e1_pure_1920x1080.png
            page_1080.evaluate("() => window.E1_APP.setMarkers({ controller: false, skeleton: false, sole: false, pin: false, loupe: false })")
            page_1080.keyboard.press("f")
            page_1080.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
            page_1080.wait_for_timeout(120)
            shot_pure_1080 = SHOTS_DIR / "e1_pure_1920x1080.png"
            page_1080.screenshot(path=str(shot_pure_1080), full_page=False)
            screenshots_captured["e1_pure_1920x1080.png"] = {
                "path": str(shot_pure_1080),
                "viewport": [1920, 1080],
                "dpr": 1,
                "tab": "inspector",
                "frame": 34,
                "markers": page_1080.evaluate("() => window.E1_APP.getState().markers"),
                "pureMode": True,
                "bytes": shot_pure_1080.stat().st_size,
            }
            log(f"Captured {shot_pure_1080.name} ({shot_pure_1080.stat().st_size} bytes)")

            ctx_1080.close()

            # =========================================================================
            # PART 3: ORIGINAL-SPEED (1.0x) HTML5 <video> PLAYBACK QA @ 1280x720 & 1920x1080
            # =========================================================================
            videos_to_test = [
                ("e0_whitebox", "movies/e0_whitebox_unmarked.mp4", "E0 白模候选机位无标记原速片"),
                ("e1_rebake", "movies/e1_rebake_unmarked.mp4", "E1 三维重烘焙无标记原速片"),
                ("e1_compare", "movies/e1_baseline_vs_contact_sync.mp4", "E1 旧基线 vs 接触同步并排对照"),
            ]
            viewports = [(1280, 720), (1920, 1080)]

            for vw, vh in viewports:
                vp_label = f"{vw}x{vh}"
                vctx = browser.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=1)
                vpage = vctx.new_page()
                attach_page_listeners(vpage, f"playback_{vp_label}")
                vpage.goto(index_url, wait_until="networkidle")
                vpage.evaluate("() => window.E1_APP.waitReady()")
                vpage.evaluate("() => { window.E1_APP.selectSample('C13'); window.E1_APP.switchTab('videos'); window.E1_APP.setPureMode(true); }")

                for vkey, vrel, vtitle in videos_to_test:
                    log(f"Playing 1.0x original-speed video [{vkey}] ({vrel}) @ {vp_label} ...")
                    res = vpage.evaluate(
                        """async ({ vkey }) => {
                            await window.E1_APP.selectVideo(vkey, 'fit');
                            const vid = document.getElementById('mainVideo');
                            vid.muted = true;
                            vid.loop = false;
                            vid.playbackRate = 1.0;

                            if (vid.readyState < 1) {
                                await new Promise((resolve, reject) => {
                                    const onMeta = () => { cleanup(); resolve(); };
                                    const onErr = () => { cleanup(); reject(new Error('video error code ' + (vid.error && vid.error.code))); };
                                    const cleanup = () => {
                                        vid.removeEventListener('loadedmetadata', onMeta);
                                        vid.removeEventListener('error', onErr);
                                    };
                                    vid.addEventListener('loadedmetadata', onMeta);
                                    vid.addEventListener('error', onErr);
                                });
                            }

                            vid.currentTime = 0;
                            vid.playbackRate = 1.0;

                            const t0 = performance.now();
                            const endedPromise = new Promise((resolve, reject) => {
                                const timer = setTimeout(() => {
                                    cleanup();
                                    reject(new Error('Playback timeout (>25s)'));
                                }, 25000);
                                const onEnded = () => { cleanup(); resolve(true); };
                                const onErr = () => { cleanup(); reject(new Error('video error code ' + (vid.error && vid.error.code))); };
                                const cleanup = () => {
                                    clearTimeout(timer);
                                    vid.removeEventListener('ended', onEnded);
                                    vid.removeEventListener('error', onErr);
                                };
                                vid.addEventListener('ended', onEnded);
                                vid.addEventListener('error', onErr);
                            });

                            await vid.play();
                            await endedPromise;
                            const wallElapsedSec = (performance.now() - t0) / 1000.0;
                            const q = typeof vid.getVideoPlaybackQuality === 'function'
                                ? vid.getVideoPlaybackQuality()
                                : { totalVideoFrames: null, droppedVideoFrames: null, corruptedVideoFrames: null };

                            return {
                                videoWidth: vid.videoWidth,
                                videoHeight: vid.videoHeight,
                                durationSec: Number(vid.duration.toFixed(4)),
                                wallElapsedSec: Number(wallElapsedSec.toFixed(4)),
                                playbackRate: vid.playbackRate,
                                currentTimeAtEndSec: Number(vid.currentTime.toFixed(4)),
                                ended: vid.ended,
                                totalVideoFrames: q.totalVideoFrames,
                                droppedVideoFrames: q.droppedVideoFrames,
                                corruptedVideoFrames: q.corruptedVideoFrames,
                                error: vid.error ? vid.error.code : null
                            };
                        }""",
                        {"vkey": vkey},
                    )
                    run_rec = {
                        "videoKey": vkey,
                        "videoTitle": vtitle,
                        "videoPath": vrel,
                        "viewport": [vw, vh],
                        "viewportLabel": vp_label,
                        "deviceScaleFactor": 1,
                        **res,
                        "disclaimerZh": OFFLINE_PLAYBACK_DISCLAIMER_ZH,
                    }
                    playback_runs.append(run_rec)
                    pb_ok = (
                        res["ended"] is True
                        and res["videoWidth"] == 1344
                        and res["videoHeight"] == 756
                        and abs(res["durationSec"] - 10.0) <= 0.1
                        and res["playbackRate"] == 1.0
                        and (res["corruptedVideoFrames"] or 0) == 0
                        and res["error"] is None
                    )
                    check(
                        f"playback_1x_{vkey}_{vp_label}",
                        pb_ok,
                        f"{res['videoWidth']}x{res['videoHeight']} dur={res['durationSec']}s wall={res['wallElapsedSec']}s frames={res['totalVideoFrames']} drop={res['droppedVideoFrames']} corr={res['corruptedVideoFrames']} ended={res['ended']}",
                    )

                vctx.close()

            browser.close()
    finally:
        server.shutdown()
        server.server_close()

    # Final browser cleanliness assertions
    check("zero_console_errors", len(console_errors) == 0, f"count={len(console_errors)}")
    check("zero_page_errors", len(page_errors) == 0, f"count={len(page_errors)}")
    check("zero_failed_http_requests", len(failed_requests) == 0 and len(http_error_responses) == 0, f"failed={len(failed_requests)}, http4xx5xx={len(http_error_responses)}")
    check("zero_external_network_requests_offline", len(external_requests) == 0, f"external={len(external_requests)}")

    passed_count = sum(1 for a in assertions if a["passed"])
    failed_count = sum(1 for a in assertions if not a["passed"])
    all_passed = failed_count == 0

    now_utc = datetime.now(timezone.utc).isoformat()

    app_qa_payload = {
        "schema": "starfire-e1-app-qa-1.0",
        "generatedAtUtc": now_utc,
        "chromeBinary": CHROME_BIN,
        "chromeVersion": chrome_version,
        "offlineZeroExternalRequests": len(external_requests) == 0,
        "summary": {
            "totalAssertions": len(assertions),
            "passedAssertions": passed_count,
            "failedAssertions": failed_count,
            "allPassed": all_passed,
            "consoleErrorsCount": len(console_errors),
            "consoleWarningsCount": len(console_warnings),
            "pageErrorsCount": len(page_errors),
            "failedRequestsCount": len(failed_requests),
            "httpErrorResponsesCount": len(http_error_responses),
            "externalRequestsCount": len(external_requests),
        },
        "dGateLiveUiMatrix": sample_qa_results,
        "snapshotImmutabilityAudit": hash_audit_stages,
        "screenshots": screenshots_captured,
        "consoleErrors": console_errors,
        "pageErrors": page_errors,
        "failedRequests": failed_requests,
        "httpErrorResponses": http_error_responses,
        "externalRequests": external_requests,
        "assertions": assertions,
    }

    playback_qa_payload = {
        "schema": "starfire-e1-playback-qa-1.0",
        "generatedAtUtc": now_utc,
        "chromeBinary": CHROME_BIN,
        "chromeVersion": chrome_version,
        "playbackPolicy": {
            "playbackRate": 1.0,
            "viewportsTested": [[1280, 720], [1920, 1080]],
            "deviceScaleFactor": 1,
            "videosTested": [
                "movies/e0_whitebox_unmarked.mp4",
                "movies/e1_rebake_unmarked.mp4",
                "movies/e1_baseline_vs_contact_sync.mp4",
            ],
            "offlinePlaybackVsRealtimeFpsDisclaimerZh": OFFLINE_PLAYBACK_DISCLAIMER_ZH,
        },
        "summary": {
            "totalRuns": len(playback_runs),
            "allEndedCleanly": all(r["ended"] is True and r["error"] is None for r in playback_runs),
            "totalCorruptedFrames": sum((r["corruptedVideoFrames"] or 0) for r in playback_runs),
            "maxDroppedFrames": max(((r["droppedVideoFrames"] or 0) for r in playback_runs), default=0),
            "allPassed": all(
                r["ended"] is True and r["videoWidth"] == 1344 and r["videoHeight"] == 756 and (r["corruptedVideoFrames"] or 0) == 0
                for r in playback_runs
            ),
        },
        "runs": playback_runs,
    }

    (RECORDS_DIR / "app_qa.json").write_text(json.dumps(app_qa_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (RECORDS_DIR / "playback_qa.json").write_text(json.dumps(playback_qa_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    log(f"Wrote records/app_qa.json, records/playback_qa.json, and logs/e1_app_browser.log | ALL_PASSED={all_passed} ({passed_count}/{len(assertions)})")
    (LOGS_DIR / "e1_app_browser.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")

    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(run_qa())
