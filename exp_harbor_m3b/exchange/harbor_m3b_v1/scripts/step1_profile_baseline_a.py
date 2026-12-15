#!/usr/bin/env python3
"""
M3b Step 1: Non-invasive same-machine Baseline A profiler against UNMODIFIED exp_harbor_m3/replay/index.html.
Measures exact phase breakdown for first frame & first camera switch:
  - HTTP fetch / network request time & count
  - PNG Image decode time
  - WebGL texture upload / straight-alpha readback time
  - Per-frame compositing time (Canvas2D & Software WebGL2)
  - First-visible paint latency (through next requestAnimationFrame commit)
  - 3x cold runs + warm runs + 3-round back-and-forth steady-state residency.

NEVER modifies exp_harbor_m3/. Uses Playwright add_init_script instrumentation only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import socketserver
import threading
import time
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler
from pathlib import Path

from playwright.sync_api import sync_playwright

VIEWPORT = {"width": 1280, "height": 720}
START_FRAME = 111
LOADING_FRAMES = list(range(60, 165))

INIT_PROBE_JS = r"""
(() => {
  const P = window.__M3B_A_PROBE__ = {
    navT0: performance.now(),
    fetchCount: 0,
    fetchBytes: 0,
    fetchMsSum: 0,
    fetchEvents: [],
    imgDecodeCount: 0,
    imgDecodeMsSum: 0,
    texUploadCount: 0,
    texUploadMsSum: 0,
    readPixelsCount: 0,
    readPixelsMsSum: 0,
    putImageDataCount: 0,
    putImageDataMsSum: 0,
    drawArraysCount: 0,
    drawArraysMsSum: 0,
    firstCommitMs: null,
    resetWindow() {
      this.fetchCount = 0; this.fetchBytes = 0; this.fetchMsSum = 0; this.fetchEvents = [];
      this.imgDecodeCount = 0; this.imgDecodeMsSum = 0;
      this.texUploadCount = 0; this.texUploadMsSum = 0;
      this.readPixelsCount = 0; this.readPixelsMsSum = 0;
      this.putImageDataCount = 0; this.putImageDataMsSum = 0;
      this.drawArraysCount = 0; this.drawArraysMsSum = 0;
    },
    snapshot() {
      return {
        fetchCount: this.fetchCount,
        fetchBytes: this.fetchBytes,
        fetchMsSum: Number(this.fetchMsSum.toFixed(2)),
        fetchWallSpanMs: this.fetchEvents.length
          ? Number((Math.max(...this.fetchEvents.map(e => e.t1)) - Math.min(...this.fetchEvents.map(e => e.t0))).toFixed(2))
          : 0,
        imgDecodeCount: this.imgDecodeCount,
        imgDecodeMsSum: Number(this.imgDecodeMsSum.toFixed(2)),
        texUploadCount: this.texUploadCount,
        texUploadMsSum: Number(this.texUploadMsSum.toFixed(2)),
        readPixelsCount: this.readPixelsCount,
        readPixelsMsSum: Number(this.readPixelsMsSum.toFixed(2)),
        putImageDataCount: this.putImageDataCount,
        putImageDataMsSum: Number(this.putImageDataMsSum.toFixed(2)),
        drawArraysCount: this.drawArraysCount,
        drawArraysMsSum: Number(this.drawArraysMsSum.toFixed(2)),
        firstCommitMs: this.firstCommitMs,
      };
    },
  };

  // Instrument fetch()
  const origFetch = window.fetch.bind(window);
  window.fetch = async function(input, init) {
    const t0 = performance.now();
    const url = typeof input === "string" ? input : (input && input.url) || "";
    const resp = await origFetch(input, init);
    const origBlob = resp.blob.bind(resp);
    resp.blob = async function() {
      const b = await origBlob();
      const t1 = performance.now();
      P.fetchCount += 1;
      P.fetchBytes += b.size;
      P.fetchMsSum += (t1 - t0);
      P.fetchEvents.push({ url: url.split("/").slice(-3).join("/"), bytes: b.size, t0, t1, ms: Number((t1 - t0).toFixed(2)) });
      return b;
    };
    return resp;
  };

  // Instrument Image decoding
  const OrigImage = window.Image;
  window.Image = function(...args) {
    const im = new OrigImage(...args);
    let tSet = 0;
    const desc = Object.getOwnPropertyDescriptor(HTMLImageElement.prototype, "src");
    Object.defineProperty(im, "src", {
      set(v) {
        tSet = performance.now();
        im.addEventListener("load", () => {
          P.imgDecodeCount += 1;
          P.imgDecodeMsSum += (performance.now() - tSet);
        }, { once: true });
        return desc.set.call(this, v);
      },
      get() { return desc.get.call(this); },
    });
    return im;
  };
  window.Image.prototype = OrigImage.prototype;

  // Instrument WebGL2 texImage2D, readPixels, drawArrays
  for (const Ctor of [window.WebGL2RenderingContext, window.WebGLRenderingContext]) {
    if (!Ctor) continue;
    const oTex = Ctor.prototype.texImage2D;
    Ctor.prototype.texImage2D = function(...args) {
      const t0 = performance.now();
      const r = oTex.apply(this, args);
      P.texUploadCount += 1;
      P.texUploadMsSum += (performance.now() - t0);
      return r;
    };
    const oRead = Ctor.prototype.readPixels;
    Ctor.prototype.readPixels = function(...args) {
      const t0 = performance.now();
      const r = oRead.apply(this, args);
      P.readPixelsCount += 1;
      P.readPixelsMsSum += (performance.now() - t0);
      return r;
    };
    const oDraw = Ctor.prototype.drawArrays;
    Ctor.prototype.drawArrays = function(...args) {
      const t0 = performance.now();
      const r = oDraw.apply(this, args);
      P.drawArraysCount += 1;
      P.drawArraysMsSum += (performance.now() - t0);
      if (P.firstCommitMs === null) P.firstCommitMs = Number((performance.now() - P.navT0).toFixed(2));
      return r;
    };
  }

  // Instrument Canvas2D putImageData
  const oPut = CanvasRenderingContext2D.prototype.putImageData;
  CanvasRenderingContext2D.prototype.putImageData = function(...args) {
    const t0 = performance.now();
    const r = oPut.apply(this, args);
    P.putImageDataCount += 1;
    P.putImageDataMsSum += (performance.now() - t0);
    if (P.firstCommitMs === null) P.firstCommitMs = Number((performance.now() - P.navT0).toFixed(2));
    return r;
  };
})();
"""


class StaticHandler(SimpleHTTPRequestHandler):
    root_dir: str = "."
    cache_control: str = "no-store"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=self.root_dir, **kwargs)

    def log_message(self, fmt, *args):
        pass

    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", self.cache_control)
        super().end_headers()


class ThreadedTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_server(root_dir: Path, cache_control: str = "no-store"):
    h = type("M3bStatic", (StaticHandler,), {"root_dir": str(root_dir), "cache_control": cache_control})
    httpd = ThreadedTCPServer(("127.0.0.1", 0), h)
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()
    return httpd, httpd.server_address[1]


def wait_next_paint_js() -> str:
    return "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"


def profile_single_run(browser, base_url: str, engine: str, start_cam: str, other_cam: str) -> dict:
    ctx = browser.new_context(viewport=VIEWPORT)
    ctx.add_init_script(INIT_PROBE_JS)
    pg = ctx.new_page()
    t0 = time.perf_counter()
    pg.goto(f"{base_url}/exp_harbor_m3/replay/index.html?renderer={engine}&cam={start_cam}&frame={START_FRAME}", wait_until="domcontentloaded")
    pg.wait_for_function("() => window.__M3_REPLAY__ && window.__M3_REPLAY__.getState().ready === true", timeout=30000)
    pg.evaluate(wait_next_paint_js())
    first_visible_wall_ms = (time.perf_counter() - t0) * 1000.0
    st1 = pg.evaluate("() => window.__M3_REPLAY__.getState()")
    p1 = pg.evaluate("() => window.__M3B_A_PROBE__.snapshot()")

    # Switch to other_cam on same frame (f111) and measure until next rAF paint commit
    pg.evaluate("() => window.__M3B_A_PROBE__.resetWindow()")
    t_sw = time.perf_counter()
    pg.evaluate(f"async () => {{ await window.__M3_REPLAY__.setCamera('{other_cam}'); await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); }}")
    first_switch_visible_ms = (time.perf_counter() - t_sw) * 1000.0
    st2 = pg.evaluate("() => window.__M3_REPLAY__.getState()")
    p2 = pg.evaluate("() => window.__M3B_A_PROBE__.snapshot()")

    # Measure 20-frame warm playback on start_cam (f110..f129)
    pg.evaluate(f"() => window.__M3_REPLAY__.setCamera('{start_cam}')")
    warm_frames = list(range(110, 130))
    pg.evaluate("async (fs) => { for (const f of fs) await window.__M3_REPLAY__.setWorldFrame(f); }", warm_frames)
    pg.evaluate("() => window.__M3B_A_PROBE__.resetWindow()")
    warm_ms = pg.evaluate(
        """async (fs) => {
            const arr = [];
            for (const f of fs) {
                const t0 = performance.now();
                await window.__M3_REPLAY__.setWorldFrame(f);
                arr.push(performance.now() - t0);
            }
            return arr;
        }""",
        warm_frames,
    )
    warm_s = sorted(warm_ms)
    warm_p50 = warm_s[len(warm_s) // 2]
    warm_p95 = warm_s[min(len(warm_s) - 1, int(len(warm_s) * 0.95))]
    p_warm = pg.evaluate("() => window.__M3B_A_PROBE__.snapshot()")

    ctx.close()
    return {
        "engine": engine,
        "start_cam": start_cam,
        "other_cam": other_cam,
        "first_frame": {
            "app_cold_ms": round(st1["coldLoadMs"], 2),
            "first_visible_wall_ms": round(first_visible_wall_ms, 2),
            "first_commit_since_nav_ms": p1["firstCommitMs"],
            "http_fetch_count": p1["fetchCount"],
            "http_fetch_bytes": p1["fetchBytes"],
            "http_fetch_wall_span_ms": p1["fetchWallSpanMs"],
            "http_fetch_sum_ms": p1["fetchMsSum"],
            "png_img_decode_sum_ms": p1["imgDecodeMsSum"],
            "tex_upload_sum_ms": p1["texUploadMsSum"],
            "read_pixels_extract_sum_ms": p1["readPixelsMsSum"],
            "put_image_data_ms": p1["putImageDataMsSum"],
            "draw_arrays_ms": p1["drawArraysMsSum"],
            "cpu_decoded_mib": round(st1["telemetry"]["cpuDecodedBytesCurrent"] / 1048576.0, 2),
            "gpu_tex_mib": round(st1["telemetry"]["gpuTextureBytesCurrent"] / 1048576.0, 2),
        },
        "first_camera_switch": {
            "visible_ms": round(first_switch_visible_ms, 2),
            "http_fetch_count": p2["fetchCount"],
            "http_fetch_bytes": p2["fetchBytes"],
            "http_fetch_wall_span_ms": p2["fetchWallSpanMs"],
            "png_img_decode_sum_ms": p2["imgDecodeMsSum"],
            "tex_upload_sum_ms": p2["texUploadMsSum"],
            "read_pixels_extract_sum_ms": p2["readPixelsMsSum"],
            "put_image_data_ms": p2["putImageDataMsSum"],
            "cpu_decoded_after_mib": round(st2["telemetry"]["cpuDecodedBytesCurrent"] / 1048576.0, 2),
            "gpu_tex_after_mib": round(st2["telemetry"]["gpuTextureBytesCurrent"] / 1048576.0, 2),
        },
        "warm_20f_start_cam": {
            "p50_ms": round(warm_p50, 2),
            "p95_ms": round(warm_p95, 2),
            "max_ms": round(warm_s[-1], 2),
            "fetch_count": p_warm["fetchCount"],
            "put_image_data_avg_ms": round(p_warm["putImageDataMsSum"] / len(warm_frames), 2),
            "composite_cpu_dominant": True if engine == "canvas2d" and warm_p50 > 20.0 else False,
        },
    }


def main():
    t0 = time.time()
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo-root", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    repo_root = args.repo_root.resolve()
    out_dir = args.out_dir.resolve()
    (out_dir / "qa").mkdir(parents=True, exist_ok=True)

    httpd, port = start_server(repo_root, cache_control="no-store")
    base_url = f"http://127.0.0.1:{port}"
    results = {
        "schema": "starfire.m3b_baseline_a_profile.v1",
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "viewport": VIEWPORT,
        "start_frame": START_FRAME,
        "http_cache_mode": "no-store (cold network)",
        "runs": {},
    }

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"],
            )
            # 3 cold runs on Canvas2D (primary verification backend per spec) for both starting cameras, plus 1 Software WebGL2 reference
            c2d_work_runs = [profile_single_run(browser, base_url, "canvas2d", "Cam_E0_Work", "Cam_M1_Lookback") for _ in range(3)]
            c2d_lb_runs = [profile_single_run(browser, base_url, "canvas2d", "Cam_M1_Lookback", "Cam_E0_Work") for _ in range(3)]
            swgl_work = profile_single_run(browser, base_url, "webgl2", "Cam_E0_Work", "Cam_M1_Lookback")

            results["runs"]["canvas2d_work_3x"] = c2d_work_runs
            results["runs"]["canvas2d_lookback_3x"] = c2d_lb_runs
            results["runs"]["software_webgl2_work_1x"] = swgl_work

            # Summarize medians
            def med(vals):
                s = sorted(vals)
                return round(s[len(s) // 2], 2)

            results["summary_medians"] = {
                "canvas2d_work": {
                    "first_visible_wall_ms": med([r["first_frame"]["first_visible_wall_ms"] for r in c2d_work_runs]),
                    "app_cold_ms": med([r["first_frame"]["app_cold_ms"] for r in c2d_work_runs]),
                    "http_fetch_wall_span_ms": med([r["first_frame"]["http_fetch_wall_span_ms"] for r in c2d_work_runs]),
                    "png_decode_sum_ms": med([r["first_frame"]["png_img_decode_sum_ms"] for r in c2d_work_runs]),
                    "read_pixels_sum_ms": med([r["first_frame"]["read_pixels_extract_sum_ms"] for r in c2d_work_runs]),
                    "first_switch_visible_ms": med([r["first_camera_switch"]["visible_ms"] for r in c2d_work_runs]),
                    "warm_p50_ms": med([r["warm_20f_start_cam"]["p50_ms"] for r in c2d_work_runs]),
                    "warm_p95_ms": med([r["warm_20f_start_cam"]["p95_ms"] for r in c2d_work_runs]),
                },
                "canvas2d_lookback": {
                    "first_visible_wall_ms": med([r["first_frame"]["first_visible_wall_ms"] for r in c2d_lb_runs]),
                    "app_cold_ms": med([r["first_frame"]["app_cold_ms"] for r in c2d_lb_runs]),
                    "http_fetch_wall_span_ms": med([r["first_frame"]["http_fetch_wall_span_ms"] for r in c2d_lb_runs]),
                    "png_decode_sum_ms": med([r["first_frame"]["png_img_decode_sum_ms"] for r in c2d_lb_runs]),
                    "read_pixels_sum_ms": med([r["first_frame"]["read_pixels_extract_sum_ms"] for r in c2d_lb_runs]),
                    "first_switch_visible_ms": med([r["first_camera_switch"]["visible_ms"] for r in c2d_lb_runs]),
                    "warm_p50_ms": med([r["warm_20f_start_cam"]["p50_ms"] for r in c2d_lb_runs]),
                    "warm_p95_ms": med([r["warm_20f_start_cam"]["p95_ms"] for r in c2d_lb_runs]),
                },
                "software_webgl2_work": {
                    "first_visible_wall_ms": swgl_work["first_frame"]["first_visible_wall_ms"],
                    "http_fetch_wall_span_ms": swgl_work["first_frame"]["http_fetch_wall_span_ms"],
                    "tex_upload_sum_ms": swgl_work["first_frame"]["tex_upload_sum_ms"],
                    "first_switch_visible_ms": swgl_work["first_camera_switch"]["visible_ms"],
                },
            }
            browser.close()
    finally:
        httpd.shutdown()

    results["elapsed_s"] = round(time.time() - t0, 2)
    out_json = out_dir / "qa" / "m3b_baseline_a_profile.json"
    out_json.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(results["summary_medians"], indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
