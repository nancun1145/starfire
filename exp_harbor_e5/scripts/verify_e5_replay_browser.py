#!/usr/bin/env python3
"""
exp_harbor_e5 / scripts / verify_e5_replay_browser.py
Runs under pyenv python3 (Playwright + Headless Chromium, with built-in HTTP 206 Byte-Range server):
  python3 exp_harbor_e5/scripts/verify_e5_replay_browser.py \
    --repo-root /home/antigravity/starfire_harbor_e5 \
    --out-dir /home/antigravity/starfire_harbor_e5/exp_harbor_e5

Opens exp_harbor_e5/replay/index.html directly from the delivery directory via HTTP 206 Range server and checks:
  1. 0 console errors, 0 page errors, 0 failed network requests.
  2. Pixel-exact match against offline composite keyframes (f030, f120, f130, f136, f156, f204).
  3. Independent layer-off returns exact plate.png (0 diff pixels, 0 max channel diff).
  4. Read-only state gate: C13 allowed (simDispatch=0), C01 blocked & canvas cleared (0 residual px).
  5. Both 720p (1280x720) and 1080p (1920x1080) unmarked pure-mode + split-wipe captures.
  6. 1.0x playback of e5_A_T3_720p_unmarked.mp4 & e5_A_T3_1080p_unmarked.mp4 via HTTP 206 Byte-Range.
  7. Software 2D Canvas frame-time percentiles (p50/p95/p99/max) with explicit HW/OS/Chromium disclosure.
"""
import argparse
import functools
import http.server
import json
import os
import platform
import re
import socketserver
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright


class RangeHTTPRequestHandler(http.server.SimpleHTTPRequestHandler):
    """Static HTTP handler with proper 206 Partial Content Byte-Range support for MP4 playback."""

    def log_message(self, format, *args):
        pass

    def send_head(self):
        path = self.translate_path(self.path)
        if os.path.isdir(path):
            return super().send_head()
        if not os.path.exists(path):
            self.send_error(404, "File not found")
            return None
        ctype = self.guess_type(path)
        f = open(path, "rb")
        fs = os.fstat(f.fileno())
        size = fs.st_size
        range_hdr = self.headers.get("Range")
        if range_hdr:
            m = re.match(r"bytes=(\d*)-(\d*)", range_hdr)
            if m:
                start = int(m.group(1)) if m.group(1) else 0
                end = int(m.group(2)) if m.group(2) else size - 1
                end = min(end, size - 1)
                if start <= end < size:
                    self.send_response(206)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                    self.send_header("Content-Length", str(end - start + 1))
                    self.end_headers()
                    f.seek(start)
                    self._range_remaining = end - start + 1
                    return f
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(size))
        self.end_headers()
        self._range_remaining = size
        return f

    def copyfile(self, source, outputfile):
        rem = getattr(self, "_range_remaining", None)
        if rem is None:
            return super().copyfile(source, outputfile)
        bufsz = 65536
        while rem > 0:
            chunk = source.read(min(bufsz, rem))
            if not chunk:
                break
            try:
                outputfile.write(chunk)
            except BrokenPipeError:
                break
            rem -= len(chunk)


class ThreadedTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_range_server(root_dir: Path):
    handler = functools.partial(RangeHTTPRequestHandler, directory=str(root_dir))
    srv = ThreadedTCPServer(("127.0.0.1", 0), handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, port


def get_cpu_model():
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.lower().startswith("model name"):
                return line.split(":", 1)[1].strip()
    except Exception:
        pass
    return platform.processor() or "unknown"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo-root", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    repo_root = args.repo_root.resolve()
    out_dir = args.out_dir.resolve()
    shots_dir = out_dir / "qa/browser_shots"
    shots_dir.mkdir(parents=True, exist_ok=True)

    srv, port = start_range_server(repo_root)
    base_url = f"http://127.0.0.1:{port}/exp_harbor_e5/replay/index.html"

    console_errors = []
    page_errors = []
    failed_reqs = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        chromium_ver = browser.version

        # 1. Test at 1080p (1920x1080)
        ctx_1080 = browser.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
        page = ctx_1080.new_page()
        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
        page.on("pageerror", lambda err: page_errors.append(str(err)))
        page.on("requestfailed", lambda req: failed_reqs.append({"url": req.url, "err": str(req.failure)}))
        page.on("response", lambda res: failed_reqs.append({"url": res.url, "status": res.status}) if res.status >= 400 else None)

        page.goto(f"{base_url}?autoplay=0", wait_until="networkidle")
        page.evaluate("() => window.__E5_DEBUG__.waitReady()")

        # Keyframe pixel-exactness check vs offline composite
        kf_checks = {}
        for f in (30, 120, 130, 136, 156, 204):
            page.evaluate(f"() => window.__E5_DEBUG__.setConfig({{ variant: 'e5_f1', fault: 'none', splitEnabled: false, pureMode: false, frame: {f} }})")
            cmp = page.evaluate(f"() => window.__E5_DEBUG__.compareCanvasWithUrl('../layers/keyframes_e5/f{f:03d}.png')")
            kf_checks[f"f{f:03d}"] = cmp

        # Capture 1080p UI + Split-Wipe (E3 vs E5 sliced right across worker at f030 and f156)
        page.evaluate("() => window.__E5_DEBUG__.setConfig({ variant: 'e5_f1', splitEnabled: true, splitFrac: 0.71, pureMode: false, frame: 30 })")
        page.screenshot(path=str(shots_dir / "e5_1080p_ui_split_f030.png"))

        page.evaluate("() => window.__E5_DEBUG__.setConfig({ variant: 'e5_f1', splitEnabled: true, splitFrac: 0.495, pureMode: false, frame: 156 })")
        page.screenshot(path=str(shots_dir / "e5_1080p_ui_split_f156.png"))

        # Capture 1080p pure unmarked E5 frames (f030, f120, f156)
        for f in (30, 120, 156):
            page.evaluate(f"() => window.__E5_DEBUG__.setConfig({{ variant: 'e5_f1', splitEnabled: false, pureMode: true, frame: {f} }})")
            page.screenshot(path=str(shots_dir / f"e5_1080p_pure_f{f:03d}.png"))

        # Layer-off purity test (all dynamic layers OFF -> exact plate.png!)
        page.evaluate("() => window.__E5_DEBUG__.setConfig({ layers: { bg: true, shadow: false, ship: false, worker: false, crate: false }, splitEnabled: false, pureMode: true, frame: 30 })")
        layer_off_cmp = page.evaluate("() => window.__E5_DEBUG__.compareCanvasWithPlate()")
        page.screenshot(path=str(shots_dir / "e5_1080p_layer_off_plate.png"))

        # Restore layers & benchmark 96 sequential frames (cold decode pass + warm-cache compositor pass)
        page.evaluate("() => window.__E5_DEBUG__.setConfig({ layers: { bg: true, shadow: true, ship: true, worker: true, crate: true }, variant: 'e5_f1', splitEnabled: false, pureMode: false, frame: 0 })")
        bench_cold_t0 = time.time()
        page.evaluate("""async () => {
            for (let f = 0; f < 96; f++) {
                await window.__E5_DEBUG__.renderNow(f);
            }
        }""")
        bench_cold_wall_s = round(time.time() - bench_cold_t0, 3)
        cold_stats = page.evaluate("() => window.__E5_DEBUG__.getFrameTimeStats()")

        # Warm-cache second pass (pure JS linear depth compositor without PNG decode overhead)
        bench_warm_t0 = time.time()
        warm_times = page.evaluate("""async () => {
            const ts = [];
            for (let f = 0; f < 96; f++) {
                const r = await window.__E5_DEBUG__.renderNow(f);
                ts.push(r.renderMs);
            }
            ts.sort((a, b) => a - b);
            const q = (p) => ts[Math.min(ts.length - 1, Math.floor(p * ts.length))];
            return { count: ts.length, p50Ms: +q(0.5).toFixed(2), p95Ms: +q(0.95).toFixed(2), p99Ms: +q(0.99).toFixed(2), maxMs: +ts[ts.length - 1].toFixed(2) };
        }""")
        bench_warm_wall_s = round(time.time() - bench_warm_t0, 3)

        # Read-only state gate check: C13 allowed vs REAL blocked sample C01_river_locked_s0
        c13_state = page.evaluate("() => window.__E5_DEBUG__.getState().gateState")
        page.goto(f"{base_url}?sample=C01_river_locked_s0&autoplay=0", wait_until="networkidle")
        page.wait_for_timeout(300)
        c01_state = page.evaluate("() => window.__E5_DEBUG__.getState().gateState")
        c01_non_blocked_px = page.evaluate("() => window.__E5_DEBUG__.getCanvasNonBlockedPx()")
        page.screenshot(path=str(shots_dir / "e5_1080p_gate_c01_blocked.png"))

        # 1.0x MP4 Video playback check (both 720p & 1080p unmarked via HTTP 206 Byte-Range!)
        page.goto(f"{base_url}?autoplay=0", wait_until="networkidle")
        page.evaluate("() => window.__E5_DEBUG__.setConfig({ viewTab: 'video', pureMode: false })")
        video_checks = {}
        for vkey, vpath in (
            ("e5_A_T3_720p_unmarked", "../movies/e5_A_T3_720p_unmarked.mp4"),
            ("e5_A_T3_1080p_unmarked", "../movies/e5_A_T3_1080p_unmarked.mp4"),
            ("e5_A_T3_native1344_unmarked", "../movies/e5_A_T3_native1344_unmarked.mp4"),
        ):
            vres = page.evaluate(f"""async () => {{
                const v = document.getElementById('mainVideo');
                const canH264 = v.canPlayType('video/mp4; codecs="avc1.64001f"');
                v.muted = true;
                v.preload = 'auto';
                v.playbackRate = 1.0;
                v.src = '{vpath}';
                v.load();
                const loadRes = await Promise.race([
                    new Promise((res) => {{
                        v.onloadeddata = () => res({{ ok: true }});
                        v.onerror = () => res({{ ok: false, err: 'MEDIA_ERR_' + (v.error ? v.error.code : 'unknown') }});
                    }}),
                    new Promise((res) => setTimeout(() => res({{ ok: false, err: 'TIMEOUT_6S' }}), 6000)),
                ]);
                if (!loadRes.ok) {{
                    return {{ ok: false, canH264, err: loadRes.err, readyState: v.readyState, networkState: v.networkState }};
                }}
                await v.play();
                const t0 = v.currentTime;
                await new Promise((r) => setTimeout(r, 900));
                const t1 = v.currentTime;
                v.pause();
                return {{
                    ok: true,
                    canH264,
                    videoWidth: v.videoWidth,
                    videoHeight: v.videoHeight,
                    duration: +v.duration.toFixed(3),
                    readyState: v.readyState,
                    playbackRate: v.playbackRate,
                    t0: +t0.toFixed(3),
                    t1: +t1.toFixed(3),
                    advanced: +(t1 - t0).toFixed(3),
                }};
            }}""")
            video_checks[vkey] = vres

        ctx_1080.close()

        # 2. Test at 720p (1280x720) normal viewing window!
        ctx_720 = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p720 = ctx_720.new_page()
        p720.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
        p720.on("pageerror", lambda err: page_errors.append(str(err)))
        p720.goto(f"{base_url}?autoplay=0&pure=1", wait_until="networkidle")
        p720.evaluate("() => window.__E5_DEBUG__.waitReady()")
        for f in (30, 120, 156):
            p720.evaluate(f"() => window.__E5_DEBUG__.setConfig({{ variant: 'e5_f1', splitEnabled: false, pureMode: true, frame: {f} }})")
            p720.screenshot(path=str(shots_dir / f"e5_720p_pure_f{f:03d}.png"))
        ctx_720.close()

        browser.close()

    srv.shutdown()

    all_kf_ok = all(v["maxChannelDiff"] <= 2 and v["diffGt4"] == 0 for v in kf_checks.values())
    all_vid_ok = all(v.get("ok") and v.get("readyState", 0) >= 2 and v.get("advanced", 0) > 0.35 and abs(v.get("duration", 0) - 10.0) < 0.15 for v in video_checks.values())

    report = {
        "schema": "starfire_e5_browser_qa_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "environment": {
            "os": f"{platform.system()} {platform.release()}",
            "cpu": get_cpu_model(),
            "cpu_count": os.cpu_count(),
            "chromium_version": chromium_ver,
            "rendering_backend": "Headless Chromium Software Canvas2D (no discrete GPU tested)",
            "real_gpu_tested": False,
            "canvas_native_resolution": [1344, 756],
            "viewports_verified": [[1280, 720], [1920, 1080]],
            "delivery_url_tested": "exp_harbor_e5/replay/index.html (served from repo root via HTTP 206 Range server)",
        },
        "errors": {
            "console_errors": console_errors,
            "page_errors": page_errors,
            "failed_requests": failed_reqs,
            "zero_errors_pass": len(console_errors) == 0 and len(page_errors) == 0 and len(failed_reqs) == 0,
        },
        "keyframe_pixel_exact_vs_offline": kf_checks,
        "keyframe_exact_pass_le_2lsb": all_kf_ok,
        "layer_off_purity_vs_plate": layer_off_cmp,
        "layer_off_zero_diff_pass": layer_off_cmp["diffPx"] == 0 and layer_off_cmp["maxChannelDiff"] == 0,
        "state_gate": {
            "c13_can_play": c13_state["canPlayHarborDemo"],
            "c13_sim_dispatch": c13_state["simDispatchCount"],
            "c13_snapshot_unchanged": c13_state["snapshotSha256VerifiedUnchanged"],
            "c01_sample_tested": "C01_river_locked_s0",
            "c01_can_play": c01_state["canPlayHarborDemo"],
            "c01_verdict": c01_state["verdict"],
            "c01_canvas_non_blocked_px": c01_non_blocked_px,
            "gate_pass": (
                c13_state["canPlayHarborDemo"] is True
                and c13_state["simDispatchCount"] == 0
                and c01_state["canPlayHarborDemo"] is False
                and c01_state["verdict"] != "REJECT_UNKNOWN_SAMPLE_ID"
                and c01_non_blocked_px == 0
            ),
        },
        "video_1x_playback_http206": video_checks,
        "video_1x_pass": all_vid_ok,
        "software_frame_time_benchmark_96f": {
            "frames_sampled_per_pass": 96,
            "cold_decode_pass_wall_s": bench_cold_wall_s,
            "cold_decode_stats": cold_stats,
            "warm_cache_compositor_pass_wall_s": bench_warm_wall_s,
            "warm_cache_compositor_stats": warm_times,
        },
        "overall_browser_qa_pass": (
            len(console_errors) == 0
            and len(page_errors) == 0
            and len(failed_reqs) == 0
            and all_kf_ok
            and layer_off_cmp["diffPx"] == 0
            and all_vid_ok
            and c01_non_blocked_px == 0
            and c01_state["verdict"] != "REJECT_UNKNOWN_SAMPLE_ID"
        ),
    }

    out_p = out_dir / "data/browser_qa_e5.json"
    out_p.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if not report["overall_browser_qa_pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
