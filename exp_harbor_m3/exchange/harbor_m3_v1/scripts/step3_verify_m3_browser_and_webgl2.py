#!/usr/bin/env python3
"""
M3 Step 3: Real Headless Chromium (Playwright) QA for Dual-Camera Replay App,
WebGL2 vs Canvas2D Parity (5 keyframes first -> full 105 frames f060-164),
C01 Zero-Flash Gate, Mandatory Sequence Test, Lossless Fallback, Per-Camera
Cold/Warm/Switch Telemetry (Disk vs CPU vs GPU), and <video> Decode Audit.
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import os
import re
import socketserver
import threading
import time
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

KEY5 = [111, 120, 130, 136, 161]
LOADING_FRAMES = list(range(60, 165))
WARM_SAMPLE_FRAMES = list(range(110, 130))


class RangeHTTPHandler(SimpleHTTPRequestHandler):
    """RFC 7233 Byte-Range static handler so HTML5 <video> seeking works cleanly."""

    root_dir: str = "."
    range_206_count: int = 0

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=self.root_dir, **kwargs)

    def log_message(self, fmt, *args):
        pass

    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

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
        rng = self.headers.get("Range")
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)", rng)
            if m:
                s0 = int(m.group(1)) if m.group(1) else 0
                s1 = int(m.group(2)) if m.group(2) else size - 1
                s1 = min(s1, size - 1)
                if s0 <= s1 < size:
                    self.__class__.range_206_count += 1
                    self.send_response(206)
                    self.send_header("Content-type", ctype)
                    self.send_header("Content-Range", f"bytes {s0}-{s1}/{size}")
                    self.send_header("Content-Length", str(s1 - s0 + 1))
                    self.end_headers()
                    f.seek(s0)
                    return _BoundedFile(f, s1 - s0 + 1)
        self.send_response(200)
        self.send_header("Content-type", ctype)
        self.send_header("Content-Length", str(size))
        self.end_headers()
        return f


class _BoundedFile:
    def __init__(self, f, n):
        self._f = f
        self._rem = n

    def read(self, sz=-1):
        if self._rem <= 0:
            return b""
        n = self._rem if sz < 0 else min(sz, self._rem)
        d = self._f.read(n)
        self._rem -= len(d)
        return d

    def close(self):
        self._f.close()


class ThreadedTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_server(root_dir: Path):
    handler = type("M3RangeHandler", (RangeHTTPHandler,), {"root_dir": str(root_dir), "range_206_count": 0})
    httpd = ThreadedTCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()
    return httpd, handler, port


def decode_data_url_rgb(data_url: str) -> np.ndarray:
    raw = base64.b64decode(data_url.split(",", 1)[1])
    return np.asarray(Image.open(io.BytesIO(raw)).convert("RGB"), dtype=np.uint8)


def compare_rgb_arrays(a: np.ndarray, b: np.ndarray) -> dict:
    diff = np.abs(a.astype(np.int16) - b.astype(np.int16))
    mx_ch = [int(diff[..., c].max()) for c in range(3)]
    mean_ch = [round(float(diff[..., c].mean()), 6) for c in range(3)]
    dmax = diff.max(axis=-1)
    ys, xs = np.where(dmax > 1)
    samples = []
    for x, y in list(zip(xs.tolist(), ys.tolist()))[:20]:
        samples.append([int(x), int(y), int(diff[y, x, 0]), int(diff[y, x, 1]), int(diff[y, x, 2])])
    return {
        "total_px": int(dmax.size),
        "exact0_px": int((dmax == 0).sum()),
        "eq1_px": int((dmax == 1).sum()),
        "gt1_px": int((dmax > 1).sum()),
        "gt2_px": int((dmax > 2).sum()),
        "max_abs_rgb": mx_ch,
        "mean_abs_rgb": mean_ch,
        "sample_gt1_coords": samples,
    }


def wait_ready(page, timeout_ms: int = 30000):
    page.wait_for_function("() => window.__M3_REPLAY__ && window.__M3_REPLAY__.getState().ready === true", timeout=timeout_ms)


def get_font(sz: int):
    for p in [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, sz)
            except Exception:
                pass
    return ImageFont.load_default()


def build_webgl2_parity_board(rows_data: list[tuple[str, np.ndarray, np.ndarray, dict]], out_png: Path):
    """Build 3-column board: Canvas2D Baseline | WebGL2 Shader | 16x Amplified Abs Diff."""
    tw, th = 480, 270
    pad, hdr, cap_h = 12, 62, 26
    w = pad * 4 + tw * 3
    h = hdr + len(rows_data) * (th + cap_h + pad) + pad
    board = Image.new("RGB", (w, h), (15, 20, 18))
    draw = ImageDraw.Draw(board)
    f_title = get_font(20)
    f_sub = get_font(13)
    f_cap = get_font(12)
    draw.text((pad, 10), "M3 浏览器合成对照板：Canvas2D 基线 vs WebGL2 GPU 着色器（同源无损 PNG）", fill=(234, 185, 103), font=f_title)
    draw.text((pad, 37), "左 = Canvas2D 线性 Rec.709 基线  |  中 = WebGL2 片元着色器  |  右 = 绝对差值 ×16 放大（纯黑表示 ≤0 LSB）", fill=(160, 178, 168), font=f_sub)
    for r, (label, a, b, st) in enumerate(rows_data):
        y0 = hdr + r * (th + cap_h + pad)
        diff = np.abs(a.astype(np.int16) - b.astype(np.int16))
        amp = np.clip(diff * 16, 0, 255).astype(np.uint8)
        for ci, (arr, col_tag) in enumerate([(a, "Canvas2D"), (b, "WebGL2"), (amp, "AbsDiff x16")]):
            x0 = pad + ci * (tw + pad)
            im = Image.fromarray(arr).resize((tw, th), Image.Resampling.LANCZOS)
            board.paste(im, (x0, y0))
            draw.rectangle([x0, y0, x0 + tw - 1, y0 + th - 1], outline=(80, 110, 96), width=1)
        summary = (
            f"{label} | maxRGB={st['max_abs_rgb']} | meanRGB={st['mean_abs_rgb']} | "
            f"exact0={st['exact0_px']:,} | eq1={st['eq1_px']:,} | >1LSB={st['gt1_px']} | >2LSB={st['gt2_px']}"
        )
        draw.text((pad, y0 + th + 5), summary, fill=(224, 236, 228), font=f_cap)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    board.save(out_png, optimize=True)


def run_mandatory_sequence(page, engine: str) -> dict:
    """Exact M2 mandatory_sequence_test on given engine."""
    page.evaluate(f"() => window.__M3_REPLAY__.setRenderer('{engine}')")
    page.evaluate("() => window.__M3_REPLAY__.replayFromStart()")
    page.evaluate("() => window.__M3_REPLAY__.setCamera('Cam_E0_Work')")
    log = []

    def step(name, js):
        page.evaluate(js)
        st = page.evaluate("() => window.__M3_REPLAY__.getState()")
        log.append({
            "step": name,
            "camera": st["camera"],
            "renderer": st["renderer"],
            "worldFrame": st["worldFrame"],
            "playing": st["playing"],
            "shipmentCount": st["shipmentCount"],
            "shipmentArmed": st["shipmentArmed"],
            "simDispatch": st["simDispatch"],
        })
        return st

    s1 = step("f119_pre_release", "() => window.__M3_REPLAY__.setWorldFrame(119)")
    s2 = step("f120_release", "() => window.__M3_REPLAY__.setWorldFrame(120)")
    s3 = step("f130_mid_flight", "() => window.__M3_REPLAY__.setWorldFrame(130)")
    s4 = step("f136_landing_first_fire", "() => window.__M3_REPLAY__.setWorldFrame(136)")
    s5 = step("f136_paused_cut_to_lookback", "() => window.__M3_REPLAY__.setCamera('Cam_M1_Lookback')")
    s6 = step("f136_paused_cut_back_to_work", "() => window.__M3_REPLAY__.setCamera('Cam_E0_Work')")
    s7 = step("scrub_back_to_f110", "() => window.__M3_REPLAY__.setWorldFrame(110)")
    s8 = step("re_cross_f136_no_double_fire", "() => window.__M3_REPLAY__.setWorldFrame(136)")
    s9 = step("advance_to_f161", "() => window.__M3_REPLAY__.setWorldFrame(161)")
    s10 = step("explicit_replay_reset", "() => window.__M3_REPLAY__.replayFromStart()")
    s11 = step("f136_after_replay_fires_again", "() => window.__M3_REPLAY__.setWorldFrame(136)")

    ok = (
        s1["shipmentCount"] == 0 and s2["shipmentCount"] == 0 and s3["shipmentCount"] == 0
        and s4["shipmentCount"] == 1 and (not s4["shipmentArmed"])
        and s5["camera"] == "Cam_M1_Lookback" and s5["worldFrame"] == 136 and s5["shipmentCount"] == 1 and (not s5["playing"])
        and s6["camera"] == "Cam_E0_Work" and s6["worldFrame"] == 136 and s6["shipmentCount"] == 1
        and s7["worldFrame"] == 110 and s7["shipmentCount"] == 1
        and s8["worldFrame"] == 136 and s8["shipmentCount"] == 1
        and s9["worldFrame"] == 161 and s9["shipmentCount"] == 1
        and s10["worldFrame"] == 60 and s10["shipmentCount"] == 0 and s10["shipmentArmed"]
        and s11["worldFrame"] == 136 and s11["shipmentCount"] == 1 and (not s11["shipmentArmed"])
        and all(x["simDispatch"] == 0 for x in log)
    )
    return {"engine": engine, "pass": bool(ok), "steps": log}


def measure_fresh_engine_cam(browser, base_url: str, engine: str, start_cam: str, other_cam: str, do_warm_bench: bool) -> dict:
    """True fresh page load measuring cold load, required download, first switch latency & extra download, CPU/GPU bytes, and optional warm playback."""
    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)

    t0 = time.perf_counter()
    page.goto(f"{base_url}/replay/index.html?renderer={engine}&cam={start_cam}&frame=111", wait_until="domcontentloaded")
    wait_ready(page)
    wall_cold_ms = (time.perf_counter() - t0) * 1000.0
    st_cold = page.evaluate("() => window.__M3_REPLAY__.getState()")

    # Measure first camera switch from start_cam -> other_cam on exact same worldFrame=111 (including GPU sync fence!)
    t_sw = time.perf_counter()
    page.evaluate(f"async () => {{ await window.__M3_REPLAY__.setCamera('{other_cam}'); window.__M3_REPLAY__.syncGpuFence(); }}")
    first_switch_ms = (time.perf_counter() - t_sw) * 1000.0
    st_after_sw = page.evaluate("() => window.__M3_REPLAY__.getState()")

    extra_dl_bytes = st_after_sw["telemetry"]["networkBytesTotal"] - st_cold["telemetry"]["networkBytesTotal"]
    gpu_up_delta_ms = st_after_sw["telemetry"]["gpuUploadMsTotal"] - st_cold["telemetry"]["gpuUploadMsTotal"]
    gpu_up_delta_cnt = st_after_sw["telemetry"]["gpuUploadCount"] - st_cold["telemetry"]["gpuUploadCount"]

    out = {
        "engine_requested": engine,
        "engine_active": st_cold["renderer"],
        "webgl_vendor": st_cold["telemetry"]["webglVendor"],
        "webgl_renderer": st_cold["telemetry"]["webglRenderer"],
        "start_camera": start_cam,
        "switch_to_camera": other_cam,
        "cold_load_app_ms": round(st_cold["coldLoadMs"], 2),
        "cold_load_wall_ms": round(wall_cold_ms, 2),
        "initial_required_download_bytes": st_cold["telemetry"]["networkBytesTotal"],
        "initial_required_files": st_cold["telemetry"]["networkFilesFetched"],
        "initial_cpu_cache_bytes": st_cold["telemetry"]["cpuDecodedBytesCurrent"],
        "initial_gpu_texture_bytes": st_cold["telemetry"]["gpuTextureBytesCurrent"],
        "initial_gpu_upload_ms": round(st_cold["telemetry"]["gpuUploadMsTotal"], 2),
        "initial_gpu_upload_count": st_cold["telemetry"]["gpuUploadCount"],
        "first_camera_switch_ms": round(first_switch_ms, 2),
        "first_switch_extra_download_bytes": extra_dl_bytes,
        "after_switch_total_download_bytes": st_after_sw["telemetry"]["networkBytesTotal"],
        "after_switch_cpu_cache_bytes": st_after_sw["telemetry"]["cpuDecodedBytesCurrent"],
        "after_switch_gpu_texture_bytes": st_after_sw["telemetry"]["gpuTextureBytesCurrent"],
        "after_switch_gpu_upload_delta_ms": round(gpu_up_delta_ms, 2),
        "after_switch_gpu_upload_delta_count": gpu_up_delta_cnt,
        "console_errors": errors,
    }

    if do_warm_bench:
        # Warm playback across 20 frames (f110..f129) per camera, recording BOTH JS-submit AND GPU-synced (1x1 readPixels fence)!
        warm = {}
        for cam in ["Cam_E0_Work", "Cam_M1_Lookback"]:
            page.evaluate(f"() => window.__M3_REPLAY__.setCamera('{cam}')")
            page.evaluate(
                """async (frames) => {
                    for (const f of frames) { await window.__M3_REPLAY__.setWorldFrame(f); window.__M3_REPLAY__.syncGpuFence(); }
                }""",
                WARM_SAMPLE_FRAMES,
            )
            res_ms = page.evaluate(
                """async (frames) => {
                    const sub = [], sync = [];
                    for (const f of frames) {
                        const t0 = performance.now();
                        await window.__M3_REPLAY__.setWorldFrame(f);
                        const t1 = performance.now();
                        window.__M3_REPLAY__.syncGpuFence();
                        const t2 = performance.now();
                        sub.push(t1 - t0);
                        sync.push(t2 - t0);
                    }
                    return { sub, sync };
                }""",
                WARM_SAMPLE_FRAMES,
            )
            sub_s = sorted(res_ms["sub"])
            sync_s = sorted(res_ms["sync"])
            p50_sub = sub_s[len(sub_s) // 2]
            p50_sync = sync_s[len(sync_s) // 2]
            p95_sync = sync_s[min(len(sync_s) - 1, int(len(sync_s) * 0.95))]
            warm[cam] = {
                "frames_tested": len(WARM_SAMPLE_FRAMES),
                "js_submit_p50_ms": round(p50_sub, 2),
                "gpu_synced_p50_ms": round(p50_sync, 2),
                "gpu_synced_p95_ms": round(p95_sync, 2),
                "gpu_synced_max_ms": round(sync_s[-1], 2),
                "gpu_synced_mean_ms": round(sum(sync_s) / len(sync_s), 2),
                "implied_fps_gpu_synced_p50": round(1000.0 / max(0.1, p50_sync), 1),
            }
        out["warm_playback_20f"] = warm

        # Measure full 105-frame cumulative dual-camera download / CPU / GPU peaks
        peak_105f = {}
        for cam in ["Cam_E0_Work", "Cam_M1_Lookback"]:
            page.evaluate(f"() => window.__M3_REPLAY__.setCamera('{cam}')")
            t_sweep = time.perf_counter()
            page.evaluate(
                """async (frames) => {
                    for (const f of frames) await window.__M3_REPLAY__.setWorldFrame(f);
                    window.__M3_REPLAY__.syncGpuFence();
                }""",
                LOADING_FRAMES,
            )
            sweep_s = time.perf_counter() - t_sweep
            st_p = page.evaluate("() => window.__M3_REPLAY__.getState()")
            peak_105f[f"after_{cam}_105f"] = {
                "sweep_s": round(sweep_s, 2),
                "network_bytes_total": st_p["telemetry"]["networkBytesTotal"],
                "network_bytes_by_cam": st_p["telemetry"]["networkBytesByCam"],
                "network_files_fetched": st_p["telemetry"]["networkFilesFetched"],
                "cpu_decoded_bytes_peak": st_p["telemetry"]["cpuDecodedBytesPeak"],
                "cpu_decoded_mib_peak": round(st_p["telemetry"]["cpuDecodedBytesPeak"] / 1048576.0, 2),
                "gpu_texture_bytes_peak": st_p["telemetry"]["gpuTextureBytesPeak"],
                "gpu_texture_mib_peak": round(st_p["telemetry"]["gpuTextureBytesPeak"] / 1048576.0, 2),
                "gpu_upload_count_total": st_p["telemetry"]["gpuUploadCount"],
                "gpu_upload_ms_total": round(st_p["telemetry"]["gpuUploadMsTotal"], 2),
            }
        out["full_105f_memory_and_download"] = peak_105f

    ctx.close()
    return out


def measure_isolated_single_cam_105f(browser, base_url: str, engine: str, cam: str) -> dict:
    """Measure pure single-camera 105f download, CPU cache peak, and GPU texture peak on an untouched fresh page."""
    ctx = browser.new_context(viewport={"width": 1280, "height": 720})
    page = ctx.new_page()
    page.goto(f"{base_url}/replay/index.html?renderer={engine}&cam={cam}&frame=60", wait_until="domcontentloaded")
    wait_ready(page)
    t0 = time.perf_counter()
    page.evaluate(
        """async (frames) => {
            for (const f of frames) await window.__M3_REPLAY__.setWorldFrame(f);
            window.__M3_REPLAY__.syncGpuFence();
        }""",
        LOADING_FRAMES,
    )
    elapsed_s = time.perf_counter() - t0
    st = page.evaluate("() => window.__M3_REPLAY__.getState()")
    ctx.close()
    return {
        "engine": engine,
        "camera": cam,
        "sweep_s": round(elapsed_s, 2),
        "network_bytes_105f": st["telemetry"]["networkBytesTotal"],
        "network_mib_105f": round(st["telemetry"]["networkBytesTotal"] / 1048576.0, 2),
        "network_files_105f": st["telemetry"]["networkFilesFetched"],
        "cpu_decoded_bytes_peak": st["telemetry"]["cpuDecodedBytesPeak"],
        "cpu_decoded_mib_peak": round(st["telemetry"]["cpuDecodedBytesPeak"] / 1048576.0, 2),
        "gpu_texture_bytes_peak": st["telemetry"]["gpuTextureBytesPeak"],
        "gpu_texture_mib_peak": round(st["telemetry"]["gpuTextureBytesPeak"] / 1048576.0, 2),
        "gpu_upload_count": st["telemetry"]["gpuUploadCount"],
        "gpu_upload_ms_total": round(st["telemetry"]["gpuUploadMsTotal"], 2),
    }


def main():
    t_all = time.time()
    ap = argparse.ArgumentParser()
    ap.add_argument("--m3-dir", type=Path, required=True)
    ap.add_argument("--skip-full105-parity", action="store_true")
    ap.add_argument("--refresh-telemetry-only", action="store_true")
    args = ap.parse_args()

    m3_dir = args.m3_dir.resolve()
    qa_dir = m3_dir / "qa"
    shot_dir = qa_dir / "browser_screenshots"
    board_dir = qa_dir / "boards"
    shot_dir.mkdir(parents=True, exist_ok=True)
    board_dir.mkdir(parents=True, exist_ok=True)

    if args.refresh_telemetry_only:
        out_json = qa_dir / "m3_browser_and_webgl2_qa.json"
        report = json.loads(out_json.read_text(encoding="utf-8"))
        httpd, handler, port = start_server(m3_dir)
        base_url = f"http://127.0.0.1:{port}"
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    headless=True,
                    args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"],
                )
                perf = {
                    "canvas2d_start_work": measure_fresh_engine_cam(browser, base_url, "canvas2d", "Cam_E0_Work", "Cam_M1_Lookback", do_warm_bench=True),
                    "canvas2d_start_lookback": measure_fresh_engine_cam(browser, base_url, "canvas2d", "Cam_M1_Lookback", "Cam_E0_Work", do_warm_bench=False),
                    "software_webgl2_start_work": measure_fresh_engine_cam(browser, base_url, "webgl2", "Cam_E0_Work", "Cam_M1_Lookback", do_warm_bench=True),
                    "software_webgl2_start_lookback": measure_fresh_engine_cam(browser, base_url, "webgl2", "Cam_M1_Lookback", "Cam_E0_Work", do_warm_bench=False),
                    "isolated_single_cam_105f": {
                        "canvas2d_work": measure_isolated_single_cam_105f(browser, base_url, "canvas2d", "Cam_E0_Work"),
                        "canvas2d_lookback": measure_isolated_single_cam_105f(browser, base_url, "canvas2d", "Cam_M1_Lookback"),
                        "software_webgl2_work": measure_isolated_single_cam_105f(browser, base_url, "webgl2", "Cam_E0_Work"),
                        "software_webgl2_lookback": measure_isolated_single_cam_105f(browser, base_url, "webgl2", "Cam_M1_Lookback"),
                    },
                }
                browser.close()
        finally:
            httpd.shutdown()
        report["performance_and_memory_telemetry"] = perf
        report["telemetryRefreshedAtUtc"] = datetime.now(timezone.utc).isoformat()
        out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps({
            "status": "TELEMETRY_REFRESHED",
            "elapsed_s": round(time.time() - t_all, 2),
            "c2d_warm": perf["canvas2d_start_work"]["warm_playback_20f"],
            "swgl_warm": perf["software_webgl2_start_work"]["warm_playback_20f"],
            "isolated_105f": perf["isolated_single_cam_105f"],
        }, indent=2, ensure_ascii=False))
        return

    comp_work_dir = m3_dir / "data" / "_comp_work_m3"
    comp_lb_dir = m3_dir / "data" / "_comp_lookback_m3"
    parity_ref_dir = qa_dir / "parity_refs"
    has_full_comp = comp_work_dir.exists() and comp_lb_dir.exists()

    def ref_path_for(cam: str, f: int) -> Path:
        if has_full_comp:
            return (comp_work_dir if cam == "Cam_E0_Work" else comp_lb_dir) / f"f{f:03d}.png"
        tag = "work" if cam == "Cam_E0_Work" else "lookback"
        return parity_ref_dir / f"{tag}_f{f:03d}.png"

    def ref_url_for(cam: str, f: int) -> str:
        if has_full_comp:
            sub = "_comp_work_m3" if cam == "Cam_E0_Work" else "_comp_lookback_m3"
            return f"../data/{sub}/f{f:03d}.png"
        tag = "work" if cam == "Cam_E0_Work" else "lookback"
        return f"../qa/parity_refs/{tag}_f{f:03d}.png"

    httpd, handler, port = start_server(m3_dir)
    base_url = f"http://127.0.0.1:{port}"
    report = {
        "schema": "starfire.m3_browser_and_webgl2_qa.v1",
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "real_device_gpu_status": "未测（当前运行于无物理 GPU 的远程 Linux VM / SwiftShader 软件 WebGL2；入口已保留 ?renderer=webgl2&bench=1 与实机基准按钮供物理 GPU 设备直接复查）",
    }

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=[
                    "--use-gl=angle",
                    "--use-angle=swiftshader",
                    "--enable-webgl",
                    "--enable-unsafe-swiftshader",
                    "--ignore-gpu-blocklist",
                ],
            )

            # ------------------------------------------------------------------
            # CHECK 1: C01_river_locked_s0 ZERO-FLASH GATE
            # ------------------------------------------------------------------
            ctx_c01 = browser.new_context(viewport={"width": 1280, "height": 720})
            pg_c01 = ctx_c01.new_page()
            c01_errs = []
            pg_c01.on("pageerror", lambda e: c01_errs.append(str(e)))
            pg_c01.on("console", lambda m: c01_errs.append(m.text) if m.type == "error" else None)
            pg_c01.goto(f"{base_url}/replay/index.html?sample=C01_river_locked_s0", wait_until="domcontentloaded")
            wait_ready(pg_c01)
            c01_info = pg_c01.evaluate(
                """() => {
                    const st = window.__M3_REPLAY__.getState();
                    const banner = document.getElementById('blockedBanner');
                    const c2 = document.getElementById('canvas2d');
                    const px = c2.getContext('2d').getImageData(0, 0, c2.width, c2.height).data;
                    let nz = 0;
                    for (let i = 0; i < px.length; i++) if (px[i] !== 0) { nz++; break; }
                    return {
                        buildState: st.buildState,
                        bannerVisible: getComputedStyle(banner).display !== 'none',
                        canvasNonZeroByteCount: nz,
                        networkFilesFetched: st.telemetry.networkFilesFetched,
                        simDispatch: st.simDispatch,
                    };
                }"""
            )
            pg_c01.screenshot(path=str(shot_dir / "m3_browser_c01_blocked_720p.png"))
            c01_info["console_errors"] = c01_errs
            c01_info["pass"] = (
                c01_info["buildState"] == "C01_river_locked_s0"
                and c01_info["bannerVisible"]
                and c01_info["canvasNonZeroByteCount"] == 0
                and c01_info["networkFilesFetched"] == 0
                and c01_info["simDispatch"] == 0
                and len(c01_errs) == 0
            )
            report["c01_zero_flash_gate"] = c01_info
            ctx_c01.close()
            assert c01_info["pass"], f"C01 gate failed: {c01_info}"

            # ------------------------------------------------------------------
            # CHECK 2: LOSSLESS FALLBACK WHEN WEBGL2 UNAVAILABLE
            # ------------------------------------------------------------------
            ctx_fb = browser.new_context(viewport={"width": 1280, "height": 720})
            pg_fb = ctx_fb.new_page()
            fb_errs = []
            pg_fb.on("pageerror", lambda e: fb_errs.append(str(e)))
            pg_fb.goto(f"{base_url}/replay/index.html?renderer=webgl2&forceNoWebGL2=1&cam=Cam_E0_Work&frame=111", wait_until="domcontentloaded")
            wait_ready(pg_fb)
            st_fb = pg_fb.evaluate("() => window.__M3_REPLAY__.getState()")
            fb_cmp = pg_fb.evaluate(f"() => window.__M3_REPLAY__.compareActiveWithImageUrl('{ref_url_for('Cam_E0_Work', 111)}')")
            report["webgl2_lossless_fallback"] = {
                "requested_renderer": "webgl2",
                "webgl2Available": st_fb["webgl2Available"],
                "active_renderer": st_fb["renderer"],
                "fallback_reason": st_fb["telemetry"]["webglFallbackReason"],
                "work_f111_vs_python_ref": fb_cmp,
                "console_errors": fb_errs,
                "pass": (
                    (not st_fb["webgl2Available"])
                    and st_fb["renderer"] == "canvas2d"
                    and max(fb_cmp["max_abs_rgb"]) <= 1
                    and fb_cmp["gt1_px"] == 0
                    and len(fb_errs) == 0
                ),
            }
            ctx_fb.close()
            assert report["webgl2_lossless_fallback"]["pass"], f"Fallback failed: {report['webgl2_lossless_fallback']}"

            # ------------------------------------------------------------------
            # CHECK 3: MAIN QA PAGE — MANDATORY SEQUENCE, LAYER-OFF, SHIP-OFF,
            # ORIG_PLATE FALLBACK, 5-KEYFRAME PARITY, 105-FRAME PARITY, SCREENSHOTS
            # ------------------------------------------------------------------
            ctx_main = browser.new_context(viewport={"width": 1920, "height": 1080})
            pg = ctx_main.new_page()
            main_errs = []
            pg.on("pageerror", lambda e: main_errs.append(f"pageerror: {e}"))
            pg.on("console", lambda m: main_errs.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)
            pg.goto(f"{base_url}/replay/index.html?renderer=canvas2d&cam=Cam_E0_Work&frame=111", wait_until="domcontentloaded")
            wait_ready(pg)

            # 3A: Mandatory sequence test on BOTH engines
            seq_c2d = run_mandatory_sequence(pg, "canvas2d")
            seq_gl = run_mandatory_sequence(pg, "webgl2")
            report["mandatory_sequence_test"] = {
                "canvas2d": seq_c2d,
                "webgl2": seq_gl,
                "pass": bool(seq_c2d["pass"] and seq_gl["pass"]),
            }
            assert report["mandatory_sequence_test"]["pass"], "Mandatory sequence test failed!"

            # 3B: Layer-Off clean plate parity & Ship-Off water clear & orig_plate toggle
            layer_checks = {}
            for eng in ["canvas2d", "webgl2"]:
                pg.evaluate(f"() => window.__M3_REPLAY__.setRenderer('{eng}')")
                eng_chk = {}
                for cam, plate_url in [
                    ("Cam_E0_Work", "../layers/runtime/work_static/work_bridge_plate.png"),
                    ("Cam_M1_Lookback", "../layers/runtime/lookback_static/m1_plate.png"),
                ]:
                    pg.evaluate(f"() => window.__M3_REPLAY__.setCamera('{cam}')")
                    pg.evaluate("() => window.__M3_REPLAY__.setWorldFrame(111)")
                    pg.evaluate("() => window.__M3_REPLAY__.setLayers({bg:true,shadow:false,water:false,ship:false,worker:false,crate:false})")
                    off_cmp = pg.evaluate(f"() => window.__M3_REPLAY__.compareActiveWithImageUrl('{plate_url}')")
                    # Ship-off water clear test
                    pg.evaluate("() => window.__M3_REPLAY__.setLayers({bg:true,shadow:true,water:true,ship:false,worker:true,crate:true})")
                    u_ship_off = pg.evaluate("() => window.__M3_REPLAY__.getCanvasDataURL()")
                    pg.evaluate("() => window.__M3_REPLAY__.setLayers({bg:true,shadow:true,water:false,ship:false,worker:true,crate:true})")
                    u_both_off = pg.evaluate("() => window.__M3_REPLAY__.getCanvasDataURL()")
                    ship_off_cmp = compare_rgb_arrays(decode_data_url_rgb(u_ship_off), decode_data_url_rgb(u_both_off))
                    pg.evaluate("() => window.__M3_REPLAY__.setLayers({bg:true,shadow:true,water:true,ship:true,worker:true,crate:true})")
                    eng_chk[cam] = {
                        "layer_off_vs_clean_plate": off_cmp,
                        "ship_off_clears_water": ship_off_cmp,
                        "pass": (
                            max(off_cmp["max_abs_rgb"]) == 0
                            and max(ship_off_cmp["max_abs_rgb"]) == 0
                        ),
                    }
                layer_checks[eng] = eng_chk

            # Fallback orig_plate toggle test on Cam_E0_Work
            pg.evaluate("() => window.__M3_REPLAY__.setRenderer('webgl2')")
            pg.evaluate("() => window.__M3_REPLAY__.setCamera('Cam_E0_Work')")
            pg.evaluate("() => window.__M3_REPLAY__.setWorldFrame(111)")
            pg.evaluate("() => window.__M3_REPLAY__.setLayers({bg:true,shadow:false,water:false,ship:false,worker:false,crate:false})")
            pg.evaluate("() => window.__M3_REPLAY__.setUseOrigPlate(true)")
            orig_cmp = pg.evaluate("() => window.__M3_REPLAY__.compareActiveWithImageUrl('../layers/runtime/work_static/fallback_orig_plate.png')")
            pg.evaluate("() => window.__M3_REPLAY__.setUseOrigPlate(false)")
            pg.evaluate("() => window.__M3_REPLAY__.setLayers({bg:true,shadow:true,water:true,ship:true,worker:true,crate:true})")
            layer_checks["orig_plate_fallback_toggle"] = {
                "vs_fallback_orig_plate": orig_cmp,
                "pass": max(orig_cmp["max_abs_rgb"]) == 0,
            }
            report["layer_isolation_and_fallback_checks"] = layer_checks

            # 3C: 5-KEYFRAME PARITY FIRST (Canvas2D vs Python, WebGL2 vs Python, WebGL2 vs Canvas2D)
            key5_parity = {"Cam_E0_Work": {}, "Cam_M1_Lookback": {}}
            board_rows = []
            for cam in ["Cam_E0_Work", "Cam_M1_Lookback"]:
                pg.evaluate(f"() => window.__M3_REPLAY__.setCamera('{cam}')")
                for f in KEY5:
                    pg.evaluate(f"() => window.__M3_REPLAY__.setWorldFrame({f})")
                    ref_arr = np.asarray(Image.open(ref_path_for(cam, f)).convert("RGB"), dtype=np.uint8)

                    pg.evaluate("() => window.__M3_REPLAY__.setRenderer('canvas2d')")
                    c2d_arr = decode_data_url_rgb(pg.evaluate("() => window.__M3_REPLAY__.getCanvasDataURL()"))
                    c2d_vs_py = compare_rgb_arrays(c2d_arr, ref_arr)

                    pg.evaluate("() => window.__M3_REPLAY__.setRenderer('webgl2')")
                    gl_arr = decode_data_url_rgb(pg.evaluate("() => window.__M3_REPLAY__.getCanvasDataURL()"))
                    gl_vs_py = compare_rgb_arrays(gl_arr, ref_arr)
                    gl_vs_c2d = compare_rgb_arrays(c2d_arr, gl_arr)

                    key5_parity[cam][f"f{f:03d}"] = {
                        "canvas2d_vs_python": c2d_vs_py,
                        "webgl2_vs_python": gl_vs_py,
                        "webgl2_vs_canvas2d": gl_vs_c2d,
                        "pass_le1_lsb": (
                            max(c2d_vs_py["max_abs_rgb"]) <= 1
                            and max(gl_vs_py["max_abs_rgb"]) <= 1
                            and max(gl_vs_c2d["max_abs_rgb"]) <= 1
                        ),
                    }
                    if f in (111, 130, 136):
                        short_cam = "Work" if cam == "Cam_E0_Work" else "Lookback"
                        board_rows.append((f"{short_cam} f{f:03d}", c2d_arr, gl_arr, gl_vs_c2d))

            build_webgl2_parity_board(board_rows, board_dir / "m3_board_webgl2_vs_canvas2d_parity.png")
            key5_all_pass = all(
                v["pass_le1_lsb"] for cam_d in key5_parity.values() for v in cam_d.values()
            )
            report["key5_parity"] = {"all_pass_le1_lsb": key5_all_pass, "details": key5_parity}

            # 3D: EXPAND TO ALL 105 FRAMES (f060-164) ON BOTH CAMERAS!
            full105_summary = {}
            if not args.skip_full105_parity:
                for cam in ["Cam_E0_Work", "Cam_M1_Lookback"]:
                    pg.evaluate(f"() => window.__M3_REPLAY__.setCamera('{cam}')")
                    sub = "_comp_work_m3" if cam == "Cam_E0_Work" else "_comp_lookback_m3"
                    res_list = pg.evaluate(
                        """async ({frames, hasRef, sub}) => {
                            const out = [];
                            for (const f of frames) {
                                await window.__M3_REPLAY__.setWorldFrame(f);
                                const c2dVsGl = await window.__M3_REPLAY__.compareCanvas2DvsWebGL2CurrentFrame();
                                let glVsPy = null;
                                if (hasRef) {
                                    await window.__M3_REPLAY__.setRenderer('webgl2');
                                    const pad = String(f).padStart(3, '0');
                                    glVsPy = await window.__M3_REPLAY__.compareActiveWithImageUrl(`../data/${sub}/f${pad}.png`);
                                }
                                out.push({f, c2dVsGl, glVsPy});
                            }
                            return out;
                        }""",
                        {"frames": LOADING_FRAMES, "hasRef": has_full_comp, "sub": sub},
                    )
                    max_c2d_gl = [0, 0, 0]
                    max_gl_py = [0, 0, 0]
                    tot_gt1_c2d_gl = 0
                    tot_gt2_c2d_gl = 0
                    tot_eq1_c2d_gl = 0
                    tot_gt1_gl_py = 0
                    tot_gt2_gl_py = 0
                    mean_sum_c2d_gl = [0.0, 0.0, 0.0]
                    mean_sum_gl_py = [0.0, 0.0, 0.0]
                    worst_frame_c2d_gl = {"f": None, "max_lsb": -1, "gt1_px": 0, "sample_gt1_coords": []}
                    worst_frame_gl_py = {"f": None, "max_lsb": -1, "gt1_px": 0, "sample_gt1_coords": []}
                    per_frame_gt1 = []
                    for item in res_list:
                        f = item["f"]
                        cg = item["c2dVsGl"]
                        for c in range(3):
                            max_c2d_gl[c] = max(max_c2d_gl[c], cg["max_abs_rgb"][c])
                            mean_sum_c2d_gl[c] += cg["mean_abs_rgb"][c]
                        tot_eq1_c2d_gl += cg["eq1_px"]
                        tot_gt1_c2d_gl += cg["gt1_px"]
                        tot_gt2_c2d_gl += cg["gt2_px"]
                        m_cg = max(cg["max_abs_rgb"])
                        if (m_cg > worst_frame_c2d_gl["max_lsb"]) or (m_cg == worst_frame_c2d_gl["max_lsb"] and cg["gt1_px"] > worst_frame_c2d_gl["gt1_px"]):
                            worst_frame_c2d_gl = {
                                "f": f,
                                "max_lsb": m_cg,
                                "max_abs_rgb": cg["max_abs_rgb"],
                                "eq1_px": cg["eq1_px"],
                                "gt1_px": cg["gt1_px"],
                                "sample_eq1_coords": cg.get("sample_eq1_coords", [])[:5],
                                "sample_gt1_coords": cg["sample_gt1_coords"][:10],
                            }
                        if cg["gt1_px"] > 0:
                            per_frame_gt1.append({"f": f, "gt1_px": cg["gt1_px"], "max_abs_rgb": cg["max_abs_rgb"], "coords": cg["sample_gt1_coords"][:5]})
                        gp = item["glVsPy"]
                        if gp:
                            for c in range(3):
                                max_gl_py[c] = max(max_gl_py[c], gp["max_abs_rgb"][c])
                                mean_sum_gl_py[c] += gp["mean_abs_rgb"][c]
                            tot_gt1_gl_py += gp["gt1_px"]
                            tot_gt2_gl_py += gp["gt2_px"]
                            m_gp = max(gp["max_abs_rgb"])
                            if (m_gp > worst_frame_gl_py["max_lsb"]) or (m_gp == worst_frame_gl_py["max_lsb"] and gp["gt1_px"] > worst_frame_gl_py["gt1_px"]):
                                worst_frame_gl_py = {
                                    "f": f,
                                    "max_lsb": m_gp,
                                    "max_abs_rgb": gp["max_abs_rgb"],
                                    "eq1_px": gp["eq1_px"],
                                    "gt1_px": gp["gt1_px"],
                                    "sample_gt1_coords": gp["sample_gt1_coords"][:10],
                                }

                    nf = len(res_list)
                    full105_summary[cam] = {
                        "frames_verified": nf,
                        "webgl2_vs_canvas2d": {
                            "max_abs_rgb_all_105f": max_c2d_gl,
                            "mean_abs_rgb_all_105f": [round(s / nf, 6) for s in mean_sum_c2d_gl],
                            "total_eq1_px_all_105f": tot_eq1_c2d_gl,
                            "total_gt1_px_all_105f": tot_gt1_c2d_gl,
                            "total_gt2_px_all_105f": tot_gt2_c2d_gl,
                            "worst_frame": worst_frame_c2d_gl,
                            "frames_with_gt1": per_frame_gt1[:20],
                        },
                        "webgl2_vs_python_offline": {
                            "verified": has_full_comp,
                            "max_abs_rgb_all_105f": max_gl_py if has_full_comp else None,
                            "mean_abs_rgb_all_105f": [round(s / nf, 6) for s in mean_sum_gl_py] if has_full_comp else None,
                            "total_gt1_px_all_105f": tot_gt1_gl_py if has_full_comp else None,
                            "total_gt2_px_all_105f": tot_gt2_gl_py if has_full_comp else None,
                            "worst_frame": worst_frame_gl_py if has_full_comp else None,
                        },
                        "pass_le1_lsb_all_105f": (
                            max(max_c2d_gl) <= 1
                            and tot_gt1_c2d_gl == 0
                            and ((not has_full_comp) or (max(max_gl_py) <= 1 and tot_gt1_gl_py == 0))
                        ),
                    }
            report["full_105f_parity"] = full105_summary

            # 3E: Capture 1080p & 720p browser screenshots (Work, Lookback, WebGL2, and Video)
            pg.evaluate("() => window.__M3_REPLAY__.setRenderer('webgl2')")
            pg.evaluate("() => window.__M3_REPLAY__.setCamera('Cam_E0_Work')")
            pg.evaluate("() => window.__M3_REPLAY__.setWorldFrame(111)")
            pg.screenshot(path=str(shot_dir / "m3_browser_work_f111_1080p.png"))

            pg.evaluate("() => window.__M3_REPLAY__.setCamera('Cam_M1_Lookback')")
            pg.evaluate("() => window.__M3_REPLAY__.setWorldFrame(130)")
            pg.screenshot(path=str(shot_dir / "m3_browser_lookback_f130_1080p.png"))

            pg.set_viewport_size({"width": 1280, "height": 720})
            pg.evaluate("() => window.__M3_REPLAY__.setCamera('Cam_E0_Work')")
            pg.evaluate("() => window.__M3_REPLAY__.setWorldFrame(136)")
            pg.screenshot(path=str(shot_dir / "m3_browser_webgl2_work_f136_720p.png"))

            # 3F: Real <video> decode check (RFC 7233 206 Range requests)
            t_vid = time.perf_counter()
            pg.click("#btnModeVideo")
            pg.wait_for_function("() => { const v = document.getElementById('videoPlayer'); return v && v.readyState >= 3 && v.videoWidth === 1280; }", timeout=15000)
            vid_ready_ms = (time.perf_counter() - t_vid) * 1000.0
            pg.evaluate(
                """() => new Promise((res) => {
                    const v = document.getElementById('videoPlayer');
                    v.onseeked = () => res(true);
                    v.currentTime = 2.5;
                })"""
            )
            vid_meta = pg.evaluate(
                """() => {
                    const v = document.getElementById('videoPlayer');
                    return {
                        readyState: v.readyState,
                        videoWidth: v.videoWidth,
                        videoHeight: v.videoHeight,
                        duration: Number(v.duration.toFixed(4)),
                        currentTime: Number(v.currentTime.toFixed(3)),
                    };
                }"""
            )
            pg.screenshot(path=str(shot_dir / "m3_browser_video_720p.png"))
            report["video_decode_qa"] = {
                **vid_meta,
                "decode_ready_ms": round(vid_ready_ms, 2),
                "http_206_range_responses": handler.range_206_count,
                "pass": (
                    vid_meta["readyState"] >= 3
                    and vid_meta["videoWidth"] == 1280
                    and vid_meta["videoHeight"] == 720
                    and abs(vid_meta["duration"] - 4.375) < 0.02
                ),
            }
            report["main_page_console_errors"] = main_errs
            ctx_main.close()

            # ------------------------------------------------------------------
            # CHECK 4: FRESH-PAGE PER-CAMERA PERFORMANCE & MEMORY TELEMETRY
            # (4 fresh runs: Canvas2D Work/Lookback + Software WebGL2 Work/Lookback)
            # ------------------------------------------------------------------
            perf = {
                "canvas2d_start_work": measure_fresh_engine_cam(browser, base_url, "canvas2d", "Cam_E0_Work", "Cam_M1_Lookback", do_warm_bench=True),
                "canvas2d_start_lookback": measure_fresh_engine_cam(browser, base_url, "canvas2d", "Cam_M1_Lookback", "Cam_E0_Work", do_warm_bench=False),
                "software_webgl2_start_work": measure_fresh_engine_cam(browser, base_url, "webgl2", "Cam_E0_Work", "Cam_M1_Lookback", do_warm_bench=True),
                "software_webgl2_start_lookback": measure_fresh_engine_cam(browser, base_url, "webgl2", "Cam_M1_Lookback", "Cam_E0_Work", do_warm_bench=False),
                "isolated_single_cam_105f": {
                    "canvas2d_work": measure_isolated_single_cam_105f(browser, base_url, "canvas2d", "Cam_E0_Work"),
                    "canvas2d_lookback": measure_isolated_single_cam_105f(browser, base_url, "canvas2d", "Cam_M1_Lookback"),
                    "software_webgl2_work": measure_isolated_single_cam_105f(browser, base_url, "webgl2", "Cam_E0_Work"),
                    "software_webgl2_lookback": measure_isolated_single_cam_105f(browser, base_url, "webgl2", "Cam_M1_Lookback"),
                },
            }
            report["performance_and_memory_telemetry"] = perf
            browser.close()
    finally:
        httpd.shutdown()

    report["elapsed_s"] = round(time.time() - t_all, 2)
    report["all_checks_passed"] = (
        report["c01_zero_flash_gate"]["pass"]
        and report["webgl2_lossless_fallback"]["pass"]
        and report["mandatory_sequence_test"]["pass"]
        and report["key5_parity"]["all_pass_le1_lsb"]
        and report["video_decode_qa"]["pass"]
        and len(report["main_page_console_errors"]) == 0
        and all(v["pass"] for eng in ("canvas2d", "webgl2") for v in report["layer_isolation_and_fallback_checks"][eng].values())
        and report["layer_isolation_and_fallback_checks"]["orig_plate_fallback_toggle"]["pass"]
    )

    out_json = qa_dir / "m3_browser_and_webgl2_qa.json"
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Concise stdout summary
    print(json.dumps({
        "status": "OK" if report["all_checks_passed"] else "WARN",
        "elapsed_s": report["elapsed_s"],
        "c01_pass": report["c01_zero_flash_gate"]["pass"],
        "fallback_pass": report["webgl2_lossless_fallback"]["pass"],
        "seq_pass": report["mandatory_sequence_test"]["pass"],
        "key5_all_le1_lsb": report["key5_parity"]["all_pass_le1_lsb"],
        "full_105f_parity": {
            cam: {
                "pass_le1_lsb": d["pass_le1_lsb_all_105f"],
                "max_c2d_gl": d["webgl2_vs_canvas2d"]["max_abs_rgb_all_105f"],
                "gt1_c2d_gl": d["webgl2_vs_canvas2d"]["total_gt1_px_all_105f"],
                "max_gl_py": d["webgl2_vs_python_offline"]["max_abs_rgb_all_105f"],
                "gt1_gl_py": d["webgl2_vs_python_offline"]["total_gt1_px_all_105f"],
            }
            for cam, d in report["full_105f_parity"].items()
        },
        "video_pass": report["video_decode_qa"]["pass"],
        "webgl_renderer": report["performance_and_memory_telemetry"]["software_webgl2_start_work"]["webgl_renderer"],
        "c2d_warm_work_p50_ms": report["performance_and_memory_telemetry"]["canvas2d_start_work"]["warm_playback_20f"]["Cam_E0_Work"]["gpu_synced_p50_ms"],
        "c2d_warm_lb_p50_ms": report["performance_and_memory_telemetry"]["canvas2d_start_work"]["warm_playback_20f"]["Cam_M1_Lookback"]["gpu_synced_p50_ms"],
        "swgl_warm_work_synced_p50_ms": report["performance_and_memory_telemetry"]["software_webgl2_start_work"]["warm_playback_20f"]["Cam_E0_Work"]["gpu_synced_p50_ms"],
        "swgl_warm_lb_synced_p50_ms": report["performance_and_memory_telemetry"]["software_webgl2_start_work"]["warm_playback_20f"]["Cam_M1_Lookback"]["gpu_synced_p50_ms"],
        "out_json": str(out_json),
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
